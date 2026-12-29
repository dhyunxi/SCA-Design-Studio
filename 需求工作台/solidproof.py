"""Read both the single-solid body stored by SCA and the exported STEP. Units are mm."""
from pathlib import Path
import hashlib,json,io,zipfile,sys,math
from cad import V
if str(V) not in sys.path:sys.path.insert(0,str(V))
from measure_plate import bounds,children
from OCP.BinTools import BinTools
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut,BRepAlgoAPI_Common,BRepAlgoAPI_Fuse
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
from OCP.STEPControl import STEPControl_Reader
from OCP.TopoDS import TopoDS_Shape
from OCP.IFSelect import IFSelect_RetDone
from OCP.TopAbs import TopAbs_SOLID,TopAbs_FACE
from OCP.BOPAlgo import BOPAlgo_ArgumentAnalyzer,BOPAlgo_CheckStatus,BOPAlgo_PaveFiller
from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir

EPS=0.001
class GeometryMismatch(ValueError):pass
class ShapeConflict(GeometryMismatch):pass
class UncertainGeometry(GeometryMismatch):pass


def integrity(shape):
    """A topologically valid shell may still have crossing faces. Never infer validity from mesh display."""
    if shape.IsNull():
        return dict(code='empty',title='没有剩余实体',message='检查切除量，或减小最后一次调整。')
    count=len(list(children(shape,TopAbs_SOLID)))
    if count!=1:
        return dict(code='pieces',title='没有形成单一实体',
                    message=f'当前得到 {count} 个实体。检查连接处是否断开，或切除是否贯穿。')
    if not BRepCheck_Analyzer(shape).IsValid():
        return dict(code='invalid',title='实体边界无效',message='检查轮廓闭合、厚度和相邻表面的连接。')
    checker=BOPAlgo_ArgumentAnalyzer()
    checker.SetShape1(shape)
    checker.SelfInterMode=True
    checker.StopOnFirstFaulty=True
    checker.Perform()
    faults=[f for f in checker.GetCheckResult() if f.GetCheckStatus()==BOPAlgo_CheckStatus.BOPAlgo_SelfIntersect]
    if faults:
        involved=[item for item in faults[0].GetFaultyShapes1()]
        ids=[i for i,face in enumerate(children(shape,TopAbs_FACE),1) if any(face.IsSame(o) for o in involved)]
        return dict(code='crossing',title='表面发生自相交',faces=ids,
                    message='同一实体的表面相互穿过。请检查局部厚度、截面方向和过渡。')
    if checker.HasErrors() or checker.HasFaulty():
        raise UncertainGeometry('内核未能完成自相交检查，暂时无法确认实体有效。')


def check_body(shape):
    problem=integrity(shape)
    if problem:raise ShapeConflict(problem['title']+'。'+problem['message'])
    return shape

def digest(data):return hashlib.sha256(data).hexdigest()
def demand(ok,message):
    if not ok:raise GeometryMismatch(message)
def require_solid(shape):
    demand(not shape.IsNull() and BRepCheck_Analyzer(shape).IsValid() and len(list(children(shape,TopAbs_SOLID)))==1,
           '未读到恰好一个有效实体。')
    return shape

def read_step(path):
    r=STEPControl_Reader()
    demand(r.ReadFile(str(path))==IFSelect_RetDone and r.TransferRoots(),'无法读取 STEP。')
    return require_solid(r.OneShape())

def source_body(folder):
    """Only use the package's part definition and referenced body. Never execute embedded source."""
    src=(folder/'model.py').read_bytes()
    with zipfile.ZipFile(folder/'model.scadpkg') as pkg:
        members=[n for n in pkg.namelist() if n.startswith('definitions/part/') and n.endswith('.json')]
        demand(len(members)==1,'设计包缺少唯一的单件定义。')
        part=json.loads(pkg.read(members[0]))
        demand(part.get('definition_kind')=='single_solid','需要单实体设计包。')
        src_key='blobs/'+digest(src)
        demand(src_key in pkg.namelist() and pkg.read(src_key)==src,'设计包内的源码与本次提案不一致。请重新构建。')
        ref=part['solid_cache']['body_ref']
        sha=ref['sha256'].removeprefix('sha256:')
        binary=pkg.read('blobs/'+sha)
        demand(digest(binary)==sha and ref.get('byte_length')==len(binary),'设计包内的几何数据与引用不符。')
    body=TopoDS_Shape()
    BinTools.Read_s(body,io.BytesIO(binary))
    try:require_solid(body)
    except GeometryMismatch as exc:
        raise ShapeConflict('设计包没有形成有效的单一实体，请检查边界、连接和切除。') from exc
    return body,sha

def volume(shape):
    props=GProp_GProps()
    BRepGProp.VolumeProperties_s(shape,props)
    n=abs(props.Mass())
    demand(math.isfinite(n),'几何体积不可用。')
    return n

def boolean(operation,x,y):
    op=operation(x,y)
    if not op.IsDone() or op.Shape().IsNull():raise ValueError('实体区域运算无法给出可靠结果。')
    return op.Shape()

def converged_volume(shape,tolerance):
    # STEP can change the surface representation. Fixed-order integration can
    # then report different masses for exactly coincident trimmed surfaces.
    values=[]
    for accuracy in (1e-10,1e-12):
        props=GProp_GProps()
        err=BRepGProp.VolumeProperties_s(shape,props,accuracy)
        v=abs(props.Mass())
        if not math.isfinite(v) or not math.isfinite(err) or err<0:
            raise UncertainGeometry('高精度体积测量没有得到有效读数。')
        values.append(v)
    if abs(values[0]-values[1])>tolerance/2:
        raise UncertainGeometry('两次高精度体积测量仍有差异，暂不能确认几何一致。')
    return values[1]

def directed_cuts(a,b):
    """Find interference curves once, then construct both directed solids independently."""
    if not a.IsSame(b):
        filler=BOPAlgo_PaveFiller()
        filler.SetNonDestructive(True)
        filler.AddArgument(a);filler.AddArgument(b)
        filler.Perform()
        if not filler.HasErrors():
            left=BRepAlgoAPI_Cut(a,b,filler,True)
            right=BRepAlgoAPI_Cut(a,b,filler,False)
            if all(c.IsDone() and not c.Shape().IsNull() for c in (left,right)):
                return left.Shape(),right.Shape()
    return boolean(BRepAlgoAPI_Cut,a,b),boolean(BRepAlgoAPI_Cut,b,a)

def _boundary_witness(a,b):
    """Confirm a one-to-one face match, checking trims and interior points in both directions."""
    from OCP.TopoDS import TopoDS,TopoDS_Compound
    from OCP.BRep import BRep_Tool,BRep_Builder
    from OCP.BRepTools import BRepTools
    from OCP.BRepAdaptor import BRepAdaptor_Surface,BRepAdaptor_Curve
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.TopAbs import TopAbs_VERTEX,TopAbs_WIRE,TopAbs_EDGE,TopAbs_IN
    from OCP.gp import gp_Pnt2d
    from OCP.Precision import Precision
    eps=Precision.Confusion_s()
    trim_limit=.0001   # Twenty times smaller than the whole-model bounds gate.
    def stop():
        raise UncertainGeometry('曲面、边界或顶点无法相互核对，暂不能确认两个实体一致。')
    def record(s):
        f=TopoDS.Face_s(s)
        z=BRepAdaptor_Surface(f)
        vertices=[BRep_Tool.Pnt_s(TopoDS.Vertex_s(k)) for k in children(f,TopAbs_VERTEX)]
        edges=[TopoDS.Edge_s(k) for k in children(f,TopAbs_EDGE)]
        signature=(z.GetType(),len(list(children(f,TopAbs_WIRE))),len(vertices),len(edges))
        rim=TopoDS_Compound();builder=BRep_Builder();builder.MakeCompound(rim)
        for edge in edges:builder.Add(rim,edge)
        return f,z,vertices,edges,signature,bounds(f),rim
    def near(f,g):
        if f[4]!=g[4] or any(abs(x-y)>trim_limit for x,y in zip(f[5],g[5])):return False
        rest=g[2].copy()
        for point in f[2]:
            n=min(range(len(rest)),key=lambda i:rest[i].Distance(point))
            if rest.pop(n).Distance(point)>eps:return False
        return True
    def distance(pt,item):
        calc=BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(pt).Vertex(),item)
        if not calc.IsDone() or not math.isfinite(calc.Value()):stop()
        return calc.Value()
    def measure(f,g):
        nonlocal trim,interior,samples
        for edge in f[3]:
            if BRep_Tool.Degenerated_s(edge):continue
            c=BRepAdaptor_Curve(edge);lo=c.FirstParameter();hi=c.LastParameter()
            for i in range(5):
                trim=max(trim,distance(c.Value(lo+(hi-lo)*i/4),g[6]))
                if trim>trim_limit:stop()
        u0,u1,v0,v1=BRepTools.UVBounds_s(f[0])
        checked=0
        for i in (1,2,3):
            for j in (1,2,3):
                u=u0+(u1-u0)*i/4;v=v0+(v1-v0)*j/4
                if BRepClass_FaceClassifier(f[0],gp_Pnt2d(u,v),eps).State()!=TopAbs_IN:continue
                interior=max(interior,distance(f[1].Value(u,v),g[0]))
                if interior>eps:stop()
                checked+=1
        if not checked:stop()
        samples+=checked
    left=list(children(a,TopAbs_FACE));right=list(children(b,TopAbs_FACE))
    if not left or len(left)!=len(right) or len(left)>160:stop()
    rest=[record(q) for q in right]
    trim=interior=0.;samples=0
    for q in left:
        f=record(q)
        indices=[i for i,g in enumerate(rest) if near(f,g)]
        if len(indices)!=1:stop()
        g=rest.pop(indices[0])
        measure(f,g);measure(g,f)
    return dict(faces=len(left),samples=samples,trim_gap_mm=trim,interior_gap_mm=interior)

def _checked_readback(a,b,left,right,tolerance):
    """An unstable mass integral is not evidence of missing material. Never clear a non-empty cut."""
    from OCP.Precision import Precision
    def stop():
        raise UncertainGeometry('曲面复核未得到一致结果，暂不能确认两个实体一致。')
    if any(any(True for _ in children(s,kind)) for s in (left,right) for kind in (TopAbs_SOLID,TopAbs_FACE)):stop()
    eps=Precision.Confusion_s()
    if any(abs(x-y)>eps for x,y in zip(bounds(a),bounds(b))):stop()
    amounts=[];areas=[];deltas=[]
    for shape in (a,b):
        check_body(shape)
        values=[]
        for accuracy in (1e-10,1e-12):
            props=GProp_GProps()
            err=BRepGProp.VolumePropertiesGK_s(shape,props,accuracy,True,True)
            volume_gk=abs(props.Mass())
            if not math.isfinite(err) or err<0 or not math.isfinite(volume_gk) or volume_gk<=0:stop()
            values.append(volume_gk)
        spread=abs(values[0]-values[1])
        if spread>tolerance/2 or err*values[1]>tolerance/2:stop()
        amounts.append(values[1]);deltas.append(spread)
        props=GProp_GProps();err=BRepGProp.SurfaceProperties_s(shape,props,1e-9)
        area=abs(props.Mass())
        if not math.isfinite(err) or err<0 or not math.isfinite(area) or not area:stop()
        areas.append(area)
    # Bound disagreement of two integrations, not the material allowed to change.
    # Never use the file's own (potentially large) edge tolerances as the budget.
    residual=abs(amounts[0]-amounts[1]);bound=max(2*tolerance,sum(areas)*eps)
    if residual>bound:stop()
    detail=_boundary_witness(a,b)
    return dict(integration='gauss-kronrod',residual_mm3=residual,consistency_limit_mm3=bound,
                spread_mm3=deltas,boundary=detail)

def difference(a,b):
    # Two directed differences prevent equal but relocated volumes from cancelling out.
    av,bv=volume(a),volume(b)
    left,right=directed_cuts(a,b)
    lost,gained=volume(left),volume(right)
    tolerance=max(EPS,1e-9*max(av,bv))
    extra={}
    residual=abs((av-bv)-(lost-gained))
    if residual>tolerance*2:
        try:
            av,bv,lost,gained=[converged_volume(s,tolerance) for s in (a,b,left,right)]
            if abs((av-bv)-(lost-gained))>tolerance*2:
                raise UncertainGeometry('双向几何差与体积读数无法互相印证，暂不能确认两个实体一致。')
            extra=dict(integration='adaptive',residual_mm3=round(abs((av-bv)-(lost-gained)),9))
        except UncertainGeometry:
            # No recovery by changing the model or widening the directed-cut tolerance.
            extra=_checked_readback(a,b,left,right,tolerance)
        extra['initial_residual_mm3']=round(residual,9)
    gap=max(abs(x-y) for x,y in zip(bounds(a),bounds(b)))
    return dict(ok=max(lost,gained)<=tolerance and gap<=.002,removed_mm3=round(lost,8),
                added_mm3=round(gained,8),edge_gap_mm=round(gap,7),tolerance_mm3=tolerance,**extra)

def compare_files(folder,step=None):
    actual=read_step(step or folder/'model.step')
    native,key=source_body(folder)
    check_body(native)
    try:check_body(actual)
    except ShapeConflict as exc:
        raise GeometryMismatch('设计包通过了检查，回读的 STEP 实体未通过。'+str(exc)) from exc
    measure=difference(native,actual)
    measure.update(body=key,source=digest((folder/'model.py').read_bytes()),intersection_check='passed')
    return actual,measure

def verify_pair(folder):
    actual,r=compare_files(folder)
    demand(r['ok'],f"STEP 与当前设计包的实体不一致。缺料 {r['removed_mm3']:.5g} mm³，多料 {r['added_mm3']:.5g} mm³。请从当前设计包重新导出。")
    return actual,r

def cylinder(x,y,z,r,h,axis='Z'):
    direction={'X':(1,0,0),'Y':(0,1,0),'Z':(0,0,1)}[axis]
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,y,z),gp_Dir(*direction)),r,h).Shape()

def region(kind,axis,nums):
    shape=kind.split('_',1)[1]
    if shape=='box':
        x0,y0,z0,x1,y1,z1=nums
        if min(x1-x0,y1-y0,z1-z0)<=1e-6:raise ValueError('区域的最大坐标应大于最小坐标。')
        return BRepPrimAPI_MakeBox(gp_Pnt(x0,y0,z0),gp_Pnt(x1,y1,z1)).Shape()
    if shape=='cylinder':
        x,y,z,r,h=nums
        if min(r,h)<=1e-6:raise ValueError('圆柱半径和长度都要大于零。')
        return cylinder(x,y,z,r,h,axis)
    if shape=='ring':
        x,y,z,inside,outside,h=nums
        if min(inside,outside-inside,h)<=1e-6:raise ValueError('需要 0 < 内半径 < 外半径，且长度大于零。')
        return boolean(BRepAlgoAPI_Cut,cylinder(x,y,z,outside,h,axis),cylinder(x,y,z,inside,h,axis))
    if shape=='arc':
        x,y,z,r,w,h,start,angle=nums
        if min(r-w,w,h,angle)<=1e-6 or angle>360:raise ValueError('轨迹半径须大于让位半径。角度须大于 0 且不超过 360°。')
        a=math.radians(start);t=math.radians(angle)
        ax=gp_Ax2(gp_Pnt(x,y,z),gp_Dir(0,0,1),gp_Dir(math.cos(a),math.sin(a),0))
        sector=BRepPrimAPI_MakeCylinder(ax,r+w,h,t).Shape()
        result=boolean(BRepAlgoAPI_Cut,sector,cylinder(x,y,z,r-w,h))
        if angle<360:
            for v in [a,a+t]:
                cap=cylinder(x+r*math.cos(v),y+r*math.sin(v),z,w,h)
                result=boolean(BRepAlgoAPI_Fuse,result,cap)
        return result
    raise ValueError('不支持的几何区域。')

def measure_region(actual,kind,axis,nums):
    mask=region(kind,axis,nums)
    size=volume(mask)
    if size<=EPS:raise ValueError('区域太小，无法按当前计算精度核验。')
    is_clear=kind.startswith('clear_')
    parts=list(children(actual,TopAbs_SOLID))
    if len(parts)>1:
        # A compound of touching, non-overlapping parts is a valid assembly, but
        # not a single Boolean tool. Intersect each part or subtract in sequence.
        if is_clear:
            error=sum(volume(boolean(BRepAlgoAPI_Common,part,mask)) for part in parts)
        else:
            left=mask
            for part in parts:
                left=boolean(BRepAlgoAPI_Cut,left,part)
                if volume(left)<=EPS:break
            error=volume(left)
    else:error=volume(boolean(BRepAlgoAPI_Common,actual,mask) if is_clear else boolean(BRepAlgoAPI_Cut,mask,actual))
    if error>size+max(.001,size*1e-7):raise UncertainGeometry('区域的体积读数不可靠，请复核零件边界。')
    return error<=EPS,dict(deviation=round(error,7),zone_volume=round(size,7),unit='mm³',
       message=('通道被占用 ' if is_clear else '保留区缺料 ')+f'{error:.5g} mm³' if error>EPS else ('净空满足' if is_clear else '所需材料完整'))
