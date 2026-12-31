"""Measure T3 STEP geometry, including five sampled pull-out positions. No model calls."""
import hashlib
import itertools
import json
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from measure_t2 import assembly_check, bounds, boolean, volume
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.BRepTools import BRepTools
from OCP.GeomAbs import GeomAbs_Plane
from OCP.TopAbs import TopAbs_FACE, TopAbs_WIRE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt, gp_Trsf, gp_Vec
import verification


def box(x, y, z, dx, dy, dz):
    return BRepPrimAPI_MakeBox(gp_Pnt(x, y, z), dx, dy, dz).Shape()


def reference(width, grip, grip_x=None):
    shell = boolean(BRepAlgoAPI_Cut, box(0, 0, 0, width, 80, 40), box(3, 0, 3, width - 6, 77, 34))
    tray = boolean(BRepAlgoAPI_Cut, box(3.5, 0, 3.5, width - 7, 76.5, 33), box(5.5, 2, 5.5, width - 11, 72.5, 31))
    tray = boolean(BRepAlgoAPI_Fuse, tray, box(5.5, 37.25, 5.5, width - 11, 2, 31))
    if grip:
        tray = boolean(BRepAlgoAPI_Cut, tray, box(width / 2 - 10 if grip_x is None else grip_x, 0, 20, 20, 2, 8))
    return dict(shell=shell, tray=tray)


def planar_faces(shape):
    rows = []
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face = TopoDS.Face_s(explorer.Current())
        surface = BRepAdaptor_Surface(face)
        if surface.GetType() == GeomAbs_Plane:
            normal = surface.Plane().Axis().Direction().Coord()
            axis = next((i for i in range(3) if abs(normal[i]) > .999999), None)
            if axis is not None:
                row = dict(axis=axis, bounds=bounds(face), holes=[])
                outer = BRepTools.OuterWire_s(face)
                wires = TopExp_Explorer(face, TopAbs_WIRE)
                while wires.More():
                    wire = wires.Current()
                    if not wire.IsSame(outer):
                        row['holes'].append(bounds(wire))
                    wires.Next()
                rows.append(row)
        explorer.Next()
    return rows


def analyze(bodies, names, width, grip, grip_x=None):
    if set(bodies) != {'shell', 'tray'}:
        raise ValueError('Expected STEP occurrence identities shell and tray; explicit mapping needs review')
    expected = reference(width, grip, grip_x)
    raw = {}
    for key, shape in bodies.items():
        raw[key] = dict(identity=names[key], bounds=bounds(shape), faces=planar_faces(shape),
                        valid=BRepCheck_Analyzer(shape).IsValid(),
                        extra_mm3=volume(boolean(BRepAlgoAPI_Cut, shape, expected[key])),
                        missing_mm3=volume(boolean(BRepAlgoAPI_Cut, expected[key], shape)))
    equivalent = all(max(r['extra_mm3'], r['missing_mm3']) <= .001 for r in raw.values())

    def levels(key, axis):
        return sorted({round(f['bounds'][axis], 8) for f in raw[key]['faces'] if f['axis'] == axis})

    sx, sy, sz = [levels('shell', i) for i in range(3)]
    tx, ty, tz = [levels('tray', i) for i in range(3)]
    if min(len(sx), len(sz), len(tx)) < 4 or len(sy) < 3 or len(ty) < 6 or len(tz) < 3:
        raise ValueError('Actual planar faces do not provide the required wall or divider boundaries')
    sb, tb = raw['shell']['bounds'], raw['tray']['bounds']
    divider_faces = [f for f in raw['tray']['faces'] if f['axis'] == 1 and abs(f['bounds'][1] - ty[2]) < 1e-6]
    if not divider_faces:
        raise ValueError('Cannot identify actual divider face')
    divider = divider_faces[0]['bounds']
    front = [f for f in raw['tray']['faces'] if f['axis'] == 1 and abs(f['bounds'][1] - tb[1]) < 1e-6]
    openings = [hole for f in front for hole in f['holes']]
    measured = dict(valid=all(r['valid'] for r in raw.values()), solid_count=len(bodies), identity=True,
                    shell_width=sb[3]-sb[0], shell_depth=sb[4]-sb[1], shell_height=sb[5]-sb[2],
                    shell_wall_error=max(abs(t-3) for t in [sx[1]-sx[0], sx[-1]-sx[-2], sy[-1]-sy[-2], sz[1]-sz[0], sz[-1]-sz[-2]]),
                    tray_width=tb[3]-tb[0], tray_depth=tb[4]-tb[1], tray_height=tb[5]-tb[2],
                    tray_wall_error=max(abs(t-2) for t in [tx[1]-tx[0], tx[-1]-tx[-2], ty[1]-ty[0], ty[-1]-ty[-2], tz[1]-tz[0]]),
                    tray_xmin=tb[0], tray_ymin=tb[1], tray_zmin=tb[2], inner_width=tx[-2]-tx[1],
                    front_room_length=ty[2]-ty[1], rear_room_length=ty[-2]-ty[3], divider_t=ty[3]-ty[2],
                    divider_ymin=ty[2], divider_zmin=divider[2], divider_zmax=divider[5],
                    openings=equivalent, connected_walls=equivalent, grip_count=len(openings), no_extra=equivalent,
                    left_gap=tb[0]-sx[1], right_gap=sx[-2]-tb[3], top_gap=sz[-2]-tb[5],
                    bottom_gap=tb[2]-sz[1], rear_gap=sy[-2]-tb[4])
    samples = []
    for distance in [0, 10, 20, 30, 40]:
        transform = gp_Trsf()
        transform.SetTranslation(gp_Vec(0, -distance, 0))
        moved = BRepBuilderAPI_Transform(bodies['tray'], transform, True).Shape()
        overlap = volume(boolean(BRepAlgoAPI_Common, bodies['shell'], moved))
        moved_bounds = bounds(moved)
        measured.update({f'overlap_{distance}':overlap, f'tray_ymin_{distance}':moved_bounds[1],
                         f'shell_fixed_{distance}':bounds(bodies['shell']) == sb})
        samples.append(dict(translation=[0, -distance, 0], tray_bounds=moved_bounds, overlap_mm3=overlap))
    if grip:
        hole = openings[0] if len(openings) == 1 else None
        measured.update(grip_width=hole[3]-hole[0] if hole else None, grip_height=hole[5]-hole[2] if hole else None,
                        grip_xmin=hole[0] if hole else None, grip_zmin=hole[2] if hole else None, grip_through=equivalent)
    return measured, dict(parts=raw, reference_equivalent=equivalent, pullout_samples=samples,
                          difference_tolerance_mm3=.001, scope='Five translated geometry samples; does not certify continuous travel or UI motion controls')


def verify(stage_dir, stage, parameters=None):
    stage_dir = Path(stage_dir).resolve()
    step = stage_dir / 'build/model.step'
    bodies, names = assembly_check.load(step)
    width = parameters['width'] if parameters else (100 if stage == 'baseline' else 110)
    measured, raw = analyze(bodies, names, width, stage == 'grip_opening', parameters.get('grip_x') if parameters else None)
    protocol = verification.validate(verification.read(verification.PROTOCOL))
    digest = verification.digest(verification.PROTOCOL)
    sha = hashlib.sha256(step.read_bytes()).hexdigest()
    raw['step_sha256'] = sha
    folder = stage_dir / 'observations'
    folder.mkdir(exist_ok=True)
    verification.write(folder / 'ocp-measurements.json', raw)
    if parameters:
        passed = raw['reference_equivalent'] and measured['valid'] and all(
            measured[f'overlap_{distance}'] <= .001 for distance in [0, 10, 20, 30, 40])
        result = dict(parameters=parameters, comparison_passed=passed, measurements=measured,
                      scope='Extra source-parameter experiment; fixed T3 protocol remains unchanged')
        verification.write(stage_dir / 'parameter-rebuild.json', result)
        return result
    document = verification.template(protocol, 'T3', stage, digest)
    document['artifact'] = dict(path='build/model.step', sha256=sha)
    document['provenance'] = dict(operator='Codex Windows test runner', tool_version='OCP '+version('cadquery-ocp-novtk'),
                                  observed_at=datetime.now(timezone.utc).isoformat(),
                                  method='Named STEP solids, actual planar boundaries, bidirectional solid differences and five translated overlap measurements')
    for key, row in document['observations'].items():
        row.update(value=measured[key], evidence=['observations/ocp-measurements.json'])
    verification.write(stage_dir / 'measurements.json', document)
    result = verification.evaluate(document, stage_dir, protocol, digest)
    verification.write(stage_dir / 'comparison.json', result)
    return result
