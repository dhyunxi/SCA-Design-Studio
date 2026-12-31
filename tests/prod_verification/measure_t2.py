"""Independent T2 geometry checks. Reads STEP and never calls a model.

Reuses the project's AP242 identity reader, but computes measurements and fixed
reference solids separately from the production assembly inspection.
"""
import hashlib
import itertools
import json
import math
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / '需求工作台'))
import assembly_check
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.Bnd import Bnd_Box
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
import verification

ROLES = ('base', 'shaft', 'wheel', 'cap')


def bounds(shape):
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    return list(box.Get())


def volume(shape):
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return abs(props.Mass())


def boolean(operation, left, right):
    op = operation(left, right)
    if not op.IsDone():
        raise ValueError('Independent Boolean operation failed')
    return op.Shape()


def cylinder(radius, bottom, height):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, bottom), gp_Dir(0, 0, 1)), radius, height).Shape()


def reference(d, w):
    """Frozen ACCEPTANCE.md equations, used only by the external reviewer."""
    return {
        'base': boolean(BRepAlgoAPI_Cut, cylinder(30, 0, 8), cylinder((d + .10) / 2, 4, 4)),
        'shaft': cylinder(d / 2, 4, w + 8),
        'wheel': boolean(BRepAlgoAPI_Cut, cylinder(20, 8.5, w), cylinder((d + .40) / 2, 8.5, w)),
        'cap': boolean(BRepAlgoAPI_Cut, cylinder(9, w + 9, 4), cylinder((d + .10) / 2, w + 9, 3)),
    }


def cylinders(shape):
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    rows = []
    while explorer.More():
        face = explorer.Current()
        surface = BRepAdaptor_Surface(TopoDS.Face_s(face))
        if surface.GetType() == GeomAbs_Cylinder:
            c = surface.Cylinder()
            rows.append(dict(diameter=2 * c.Radius(), axis=list(c.Axis().Direction().Coord()),
                             point=list(c.Location().Coord()), bounds=bounds(face)))
        explorer.Next()
    return rows


def analyze(bodies, names, d, w):
    if set(bodies) != set(ROLES):
        raise ValueError('STEP occurrence IDs must be base, shaft, wheel, cap; explicit identity mapping needs review')
    expected = reference(d, w)
    raw = {}
    for role in ROLES:
        shape = bodies[role]
        raw[role] = dict(identity=names[role], bounds=bounds(shape), cylinders=cylinders(shape),
                         valid=BRepCheck_Analyzer(shape).IsValid(), volume_mm3=volume(shape),
                         extra_mm3=volume(boolean(BRepAlgoAPI_Cut, shape, expected[role])),
                         missing_mm3=volume(boolean(BRepAlgoAPI_Cut, expected[role], shape)))
    equivalent = all(max(r['extra_mm3'], r['missing_mm3']) <= .001 for r in raw.values())

    def outer(role):
        rows = raw[role]['cylinders']
        if not rows:
            raise ValueError('Missing measured cylindrical face: ' + role)
        return max(rows, key=lambda r: r['diameter'])

    def inner(role):
        rows = [r for r in raw[role]['cylinders'] if r['diameter'] < outer(role)['diameter'] - 1e-6]
        if not rows:
            raise ValueError('Missing measured hole surface: ' + role)
        # Split cylindrical faces share a diameter, axis and axial extent.
        diameter = min(r['diameter'] for r in rows)
        selected = [r for r in rows if abs(r['diameter'] - diameter) < 1e-6]
        return dict(diameter=diameter, zmin=min(r['bounds'][2] for r in selected),
                    zmax=max(r['bounds'][5] for r in selected))

    b = {key: raw[key]['bounds'] for key in ROLES}
    seat, bore, socket = inner('base'), inner('wheel'), inner('cap')
    axes = [c for row in raw.values() for c in row['cylinders']]
    intersections = {a + '/' + c: volume(boolean(BRepAlgoAPI_Common, bodies[a], bodies[c]))
                     for a, c in itertools.combinations(ROLES, 2)}
    measured = dict(
        valid=all(r['valid'] for r in raw.values()), solid_count=len(bodies), identity=True,
        base_d=outer('base')['diameter'], base_h=b['base'][5] - b['base'][2],
        base_seat_d=seat['diameter'], base_seat_depth=seat['zmax'] - seat['zmin'],
        base_floor=seat['zmin'] - b['base'][2], shaft_d=outer('shaft')['diameter'],
        shaft_zmin=b['shaft'][2], shaft_zmax=b['shaft'][5], shaft_length=b['shaft'][5] - b['shaft'][2],
        wheel_d=outer('wheel')['diameter'], wheel_width=b['wheel'][5] - b['wheel'][2],
        wheel_bore=bore['diameter'], wheel_zmin=b['wheel'][2], cap_d=outer('cap')['diameter'],
        cap_h=b['cap'][5] - b['cap'][2], cap_zmin=b['cap'][2], cap_socket_d=socket['diameter'],
        cap_socket_depth=socket['zmax'] - socket['zmin'], cap_roof=b['cap'][5] - socket['zmax'],
        radial_gap=(bore['diameter'] - outer('shaft')['diameter']) / 2,
        lower_axial_gap=b['wheel'][2] - b['base'][5], upper_axial_gap=b['cap'][2] - b['wheel'][5],
        base_engagement=min(b['shaft'][5], seat['zmax']) - max(b['shaft'][2], seat['zmin']),
        cap_engagement=min(b['shaft'][5], socket['zmax']) - max(b['shaft'][2], socket['zmin']),
        axis_x_error=max(abs(c['point'][0]) for c in axes), axis_y_error=max(abs(c['point'][1]) for c in axes),
        coaxial_error=max(math.hypot(a['point'][0] - c['point'][0], a['point'][1] - c['point'][1])
                          for a, c in itertools.combinations(axes, 2)),
        intersection_volume=max(intersections.values()),
        axes_z=all(abs(c['axis'][2]) > .999999 for c in axes),
        holes_complete=equivalent, four_roles=equivalent, no_extra=equivalent,
    )
    return measured, dict(parts=raw, intersections_mm3=intersections, reference_equivalent=equivalent,
                          method='AP242 named occurrences, independent OCP surfaces/bounds, pair intersections and fixed-reference bidirectional difference',
                          difference_tolerance_mm3=.001)


def verify(stage_dir, stage, parameters=None):
    stage_dir = Path(stage_dir).resolve()
    step = stage_dir / 'build/model.step'
    d, w = parameters or {'baseline': (10, 20), 'diameter_change': (12, 20), 'wheel_width_change': (12, 24)}[stage]
    bodies, names = assembly_check.load(step)
    measured, raw = analyze(bodies, names, d, w)
    raw['step_sha256'] = hashlib.sha256(step.read_bytes()).hexdigest()
    folder = stage_dir / 'observations'
    folder.mkdir(exist_ok=True)
    (folder / 'ocp-measurements.json').write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding='utf-8')
    if parameters is not None:
        # Direct source parameter experiments use separately stated d/w, not the frozen stages.
        result = dict(parameters=dict(d=d, w=w), reference_equivalent=raw['reference_equivalent'], measurements=measured)
        (stage_dir / 'parameter-rebuild.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        return dict(comparison_passed=raw['reference_equivalent'] and measured['valid'])
    protocol = verification.validate(verification.read(verification.PROTOCOL))
    digest = verification.digest(verification.PROTOCOL)
    document = verification.template(protocol, 'T2', stage, digest)
    document['artifact'] = dict(path='build/model.step', sha256=raw['step_sha256'])
    document['provenance'] = dict(operator='Codex Windows test runner', tool_version='OCP ' + version('cadquery-ocp-novtk'),
                                  observed_at=datetime.now(timezone.utc).isoformat(), method=raw['method'])
    for key, row in document['observations'].items():
        row.update(value=measured[key], evidence=['observations/ocp-measurements.json'])
    verification.write(stage_dir / 'measurements.json', document)
    result = verification.evaluate(document, stage_dir, protocol, digest)
    verification.write(stage_dir / 'comparison.json', result)
    return result


if __name__ == '__main__':
    result = verify(sys.argv[1], sys.argv[2])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0 if result['comparison_passed'] else 1)
