"""Versioned T1 gauge from the original Windows verifier; fixed geometry plus explicit diameter experiment."""
import hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'项目研究/验证'))
import measure_plate as gauge
from OCP.STEPControl import STEPControl_Reader
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps


def volume(shape):
    props=GProp_GProps();BRepGProp.VolumeProperties_s(shape,props)
    return abs(props.Mass())


def reference(stage,through_diameter=6):
    length=120 if stage=='baseline' else 140
    expected=BRepPrimAPI_MakeBox(length,80,12).Shape()
    slot=BRepPrimAPI_MakeBox(gp_Pnt(length/2-25,30,7),50,20,5).Shape()
    expected=BRepAlgoAPI_Cut(expected,slot).Shape()
    for x,y in [(20,15),(length-20,15),(20,65),(length-20,65)]:
        hole=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,y,0),gp_Dir(0,0,1)),through_diameter/2,12).Shape()
        expected=BRepAlgoAPI_Cut(expected,hole).Shape()
    if stage=='blind_hole':
        hole=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(70,65,9),gp_Dir(0,0,1)),4,3).Shape()
        expected=BRepAlgoAPI_Cut(expected,hole).Shape()
    return expected


def verify(stage_dir,stage='blind_hole',parameters=None):
    if stage not in ('baseline','length_change','blind_hole'):raise ValueError('Unknown T1 stage')
    step=Path(stage_dir)/'build/model.step'
    diameter=6 if parameters is None else parameters['through_diameter']
    length=120 if stage=='baseline' else 140
    reader=STEPControl_Reader()
    if reader.ReadFile(str(step))!=gauge.IFSelect_RetDone or not reader.TransferRoots():
        raise ValueError('Independent STEP read failed')
    actual=reader.OneShape();measured=gauge.measure(step);measured['bounds']=gauge.bounds(actual)
    expected=reference(stage,diameter)
    extra_op=BRepAlgoAPI_Cut(actual,expected);missing_op=BRepAlgoAPI_Cut(expected,actual)
    extra=volume(extra_op.Shape());missing=volume(missing_op.Shape())
    passed=(measured['valid'] and measured['solids']==1 and
            all(abs(a-b)<=.05 for a,b in zip(measured['bounds'],[0,0,0,length,80,12])) and
            extra_op.IsDone() and missing_op.IsDone() and extra<=.001 and missing<=.001)
    result=dict(stage=stage,parameters=parameters,step_sha256=hashlib.sha256(step.read_bytes()).hexdigest(),
                measurements=measured,extra_material_mm3=extra,missing_material_mm3=missing,
                difference_tolerance_mm3=.001,comparison_passed=passed,
                scope='Independent OCP STEP read, validity, bounds, cylindrical surfaces and bidirectional reference difference. Diameter override is a separate source-edit experiment.')
    (Path(stage_dir)/'independent-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result
