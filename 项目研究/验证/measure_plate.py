"""Independent read-back for the two-hole plate. The STEP file is the only input."""
import math
from pathlib import Path

from OCP.Bnd import Bnd_Box
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS


def children(shape, kind):
    explorer = TopExp_Explorer(shape, kind)
    while explorer.More():
        yield explorer.Current()
        explorer.Next()


def bounds(shape):
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    return box.Get()


def measure(step: Path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(step)) != IFSelect_RetDone or not reader.TransferRoots():
        raise ValueError(f"STEP load failed: {step}")
    body = reader.OneShape()
    xmin, ymin, zmin, xmax, ymax, zmax = bounds(body)
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(body, props)
    holes = []
    for face in children(body, TopAbs_FACE):
        surface = BRepAdaptor_Surface(TopoDS.Face_s(face))
        if surface.GetType() != GeomAbs_Cylinder:
            continue
        cylinder = surface.Cylinder()
        center = cylinder.Location()
        fb = bounds(face)
        holes.append((center.X(), center.Y(), 2 * cylinder.Radius(),
                      fb[2], fb[5], abs(cylinder.Axis().Direction().Z())))
    holes.sort()
    result = {
        "valid": BRepCheck_Analyzer(body).IsValid(),
        "solids": len(list(children(body, TopAbs_SOLID))),
        "size_mm": [round(d, 6) for d in (xmax-xmin, ymax-ymin, zmax-zmin)],
        "volume_mm3": round(props.Mass(), 6),
        "cylindrical_walls": len(holes),
        "holes_xy_d_mm": [[round(k, 6) for k in h[:3]] for h in holes],
    }
    if len(holes) == 2:
        result.update(
            pitch_mm=round(holes[1][0]-holes[0][0], 6),
            edge_mm=[round(holes[0][0]-xmin, 6), round(xmax-holes[1][0], 6)],
            vertical_through=all(abs(h[3]-zmin)<1e-5 and abs(h[4]-zmax)<1e-5
                                 and h[5]>0.999999 for h in holes),
        )
    return result


def check(row, width, diameter, rule, tolerance=0.05):
    # Fixed external oracle, independent of the notebook's parameter expressions.
    pitch = 60 if rule == "pitch" else width-40
    edge = (width-pitch)/2
    def near(x, y):
        return abs(x-y) <= tolerance
    target = near(row["size_mm"][0], width)
    valid = row["valid"] and row["solids"] == 1
    geometry = (
        row.get("vertical_through", False)
        and near(row["size_mm"][1], 40) and near(row["size_mm"][2], 6)
        and near(row["pitch_mm"], pitch) and all(near(e, edge) for e in row["edge_mm"])
        and all(near(x, sign*pitch/2) and near(y, 0) and near(d, diameter)
                for sign, (x,y,d) in zip((-1,1), row["holes_xy_d_mm"]))
        and math.isclose(row["volume_mm3"], (width*40-2*math.pi*(diameter/2)**2)*6,
                         abs_tol=0.01)
    )
    return {"width_ok": target, "valid_solid": valid, "geometry_ok": geometry,
            "passed": target and valid and geometry}
