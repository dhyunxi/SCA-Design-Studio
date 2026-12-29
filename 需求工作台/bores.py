"""Axial measurements of complete cylindrical walls. Keep face IDs and contiguous spans distinct.
Adapted from the metrology comparison in T24. This never assigns an assembly or fastening role.
"""
from collections import defaultdict
from math import pi,hypot

def inward(face,primitive):
    """Reflection reverses the local frame as well as the face orientation.
    STEP may reparameterize the same wall in a right-handed frame."""
    from OCP.TopAbs import TopAbs_REVERSED
    return (face.Orientation()==TopAbs_REVERSED)==primitive.Direct()

def read(shape):
    from cad import V
    import sys
    if str(V) not in sys.path:sys.path.insert(0,str(V))
    from measure_plate import children
    from OCP.TopAbs import TopAbs_FACE,TopAbs_OUT,TopAbs_IN
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Cone
    from OCP.TopoDS import TopoDS
    from OCP.GProp import GProp_GProps
    from OCP.gp import gp_Pnt
    groups=defaultdict(list)
    omitted=[]
    def norm(values):return tuple(round(x,7)+0. for x in values)
    for ix,raw in enumerate(children(shape,TopAbs_FACE),1):
        f=TopoDS.Face_s(raw);s=BRepAdaptor_Surface(f)
        if s.GetType()==GeomAbs_Cone:
            if inward(f,s.Cone()):omitted.append(dict(face=ix,why='锥面'))
            continue
        if s.GetType()!=GeomAbs_Cylinder:continue
        c=s.Cylinder()
        if not inward(f,c):continue
        if s.LastUParameter()-s.FirstUParameter()<2*pi-1e-5:
            omitted.append(dict(face=ix,why='局部圆柱面'));continue
        axis=c.Axis().Direction().Coord()
        if next(x for x in axis if abs(x)>1e-6)<0:axis=tuple(-x for x in axis)
        dot=lambda point:sum(a*b for a,b in zip(axis,point))
        point=c.Location().Coord()
        origin=tuple(x-dot(point)*a for x,a in zip(point,axis))
        lo,hi=sorted(dot(s.Value(s.FirstUParameter(),v).Coord()) for v in (s.FirstVParameter(),s.LastVParameter()))
        area=GProp_GProps();BRepGProp.SurfaceProperties_s(f,area)
        if abs(area.Mass()-2*pi*c.Radius()*(hi-lo))>1e-4 or hi-lo<1e-5:
            omitted.append(dict(face=ix,why='侧壁被截断或过短'));continue
        groups[norm(axis)+norm(origin)].append((*norm([lo,hi,2*c.Radius()]),ix))
    runs=[]
    if groups:
        probe=BRepClass3d_SolidClassifier(shape)
        def state(axis,origin,v):
            probe.Perform(gp_Pnt(*[x+a*v for x,a in zip(origin,axis)]),1e-7)
            return {TopAbs_OUT:'void',TopAbs_IN:'solid'}.get(probe.State(),'uncertain')
        for line,entries in sorted(groups.items()):
            axis,origin=line[:3],line[3:]
            batches=[]
            for lo,hi,d,ix in sorted(entries):
                if not batches or abs(lo-batches[-1][-1]['end'])>1e-5:batches.append([])
                batches[-1].append(dict(start=lo,end=hi,diameter=d,face=ix))
            for group in batches:
                a,b=group[0]['start'],group[-1]['end']
                clear=all(state(axis,origin,(g['start']+g['end'])/2)=='void' for g in group)
                # Report material immediately beyond each end. This does not prove a swept path.
                ends=tuple(state(axis,origin,x) for x in (a-.0001,b+.0001))
                label={('void','void'):'open_both',('void','solid'):'open_at_min',
                    ('solid','void'):'open_at_max',('solid','solid'):'enclosed'}.get(ends,'unknown') if clear else 'unknown'
                runs.append(dict(axis=axis,point=origin,segments=group,ends=label))
    return dict(axes=len(groups),spans=sum(map(len,groups.values())),runs=runs,unknown=omitted)

def inspect(shape):
    try:return read(shape)
    except Exception as e:
        return dict(axes=0,spans=0,runs=[],unknown=[dict(why='轴向测量未完成')],error=str(e)[:140])

def check(report,axis,values):
    """Compare a full contiguous wall to the required position, diameter and start/end planes."""
    x,y,z,d,h=values
    if min(d,h)<=0:raise ValueError('直径和长度需大于 0。')
    index='XYZ'.index(axis)
    base=[x,y,z];lo=base[index];base[index]=0.
    tol=.002
    for path in report['runs']:
        if abs(path['axis'][index]-1)>1e-7 or any(abs(a)>1e-6 for i,a in enumerate(path['axis']) if i!=index):continue
        if any(abs(a-b)>tol for a,b in zip(path['point'],base)):continue
        for item in path['segments']:
            if max(abs(item['start']-lo),abs(item['end']-lo-h),abs(item['diameter']-d))<=tol:
                if path['ends']=='unknown':raise ValueError('孔轴附近存在未核实的阻挡。')
                return True,dict(message=f"{axis} 向 Ø{item['diameter']:g}，轴向 {item['start']:g} 至 {item['end']:g} mm",face=item['face'])
    if report.get('unknown'):raise ValueError('未找到对应完整孔段，另有局部或复杂曲面未能归类。')
    return False,dict(message=f'未找到指定轴位、直径 Ø{d:g}、沿 {axis} 从 {lo:g} 至 {lo+h:g} mm 的完整孔壁。')

def radial_clearance(layer,bores):
    """Only state a wall margin when a unique straight inner cylinder spans the whole specified interval."""
    if layer['kind']!='clear_cylinder' or layer['state'] not in ('pass','fail'):return
    i='XYZ'.index(layer['axis'])
    x,y,z,r,h=layer['resolved'];p=[x,y,z];lo=p[i];hi=lo+h
    matches=[]
    for run in bores.get('runs',[]):
        if run['ends']=='unknown' or abs(run['axis'][i]-1)>1e-8 or any(abs(t)>1e-7 for j,t in enumerate(run['axis']) if j!=i):continue
        off=hypot(*(run['point'][j]-p[j] for j in range(3) if j!=i))
        for seg in run['segments']:
            radius=seg['diameter']/2
            if seg['start']<=lo+1e-6 and seg['end']>=hi-1e-6 and off<radius:
                matches.append(dict(margin=round(radius-r-off,7),offset=off,diameter=seg['diameter']))
    if len(matches)!=1:return
    m=matches[0]['margin']
    if m<-1e-6 and layer['state']=='pass' or m>=0 and layer['state']=='fail':return
    return dict(**matches[0],text=('径向余量 ' if m>=0 else '径向干涉 ')+f'{abs(m):.6g} mm')
