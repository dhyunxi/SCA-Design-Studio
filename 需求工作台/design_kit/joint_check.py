"""Measure the paired holes and the installed hardware in assembled coordinates.
Use the very same witnesses in a draft, after editing and after re-opening a STEP assembly.
"""
import math
import assembly,assembly_check as ac,solidproof as sp
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Plane
from OCP.TopAbs import TopAbs_FACE
from OCP.TopoDS import TopoDS
from . import linkfit as lf,fasteners as fs
from .joint_plan import plus,tool_box

def center(rows,p,design):
    base=rows[p['a']]['interface']
    if p.get('anchor'):base=[x[2] for x in assembly.coordinates(p['anchor'],assembly.parameters(design))]
    return [round(x+y,6) for x,y in zip(base,p['offsets'][0])]

def hex_flats(shape,c,i,start,end,across):
    """Six axial plane normals spaced by 60 degrees at the specified apothem."""
    lo,hi=sorted((start,end))
    angles=set()
    for face in sp.children(shape,TopAbs_FACE):
        surf=BRepAdaptor_Surface(TopoDS.Face_s(face))
        if surf.GetType()!=GeomAbs_Plane:continue
        p=surf.Plane();n=p.Axis().Direction().Coord()
        if abs(n[i])>1.e-5:continue
        d=sum((x-y)*z for x,y,z in zip(p.Location().Coord(),c,n))
        if abs(2*abs(d)-across)>lf.TOL:continue
        bb=sp.bounds(face)
        if abs(bb[i]-lo)>lf.TOL or abs(bb[i+3]-hi)>lf.TOL:continue
        angles.add(round(math.atan2(d*n[(i+2)%3],d*n[(i+1)%3])%(2*math.pi),4))
    if len(angles)!=6:return False
    a=sorted(angles)
    return all(abs(y-x-math.pi/3)<.001 for x,y in zip(a,a[1:]+[a[0]+2*math.pi]))

def round_ends(shape,c,i,j,offset,start,end,r):
    lo,hi=sorted((start,end));ends=set()
    for face in sp.children(shape,TopAbs_FACE):
        s=BRepAdaptor_Surface(TopoDS.Face_s(face))
        if s.GetType()!=GeomAbs_Cylinder:continue
        p=s.Cylinder()
        if abs(p.Radius()-r)>.001 or abs(p.Axis().Direction().Coord()[i])<.999999:continue
        bb=sp.bounds(face)
        if abs(bb[i]-lo)>.001 or abs(bb[i+3]-hi)>.001:continue
        if abs(s.LastUParameter()-s.FirstUParameter()-math.pi)>.001:continue
        center=p.Location().Coord()
        for v in (-1,1):
            target=plus(c,j,v*offset)
            if all(abs(target[k]-center[k])<.001 for k in range(3) if k!=i):ends.add(v)
    return len(ends)==2

def inspect(rows,p,design,profile,bodies,fast):
    a,b=p['a'],p['b'];kind=p['kind']
    if len(p['offsets'])>1 and kind in fs.HARDWARE:
        sites=[]
        for j,off in enumerate(p['offsets'],1):
            hw={k.split('@')[0]:v for k,v in p['hardware'].items() if (k.split('@')[1] if '@' in k else '1')==str(j)}
            sites.append(inspect(rows,dict(p,offsets=[off],hardware=hw),design,profile,bodies,fast))
        if len(set(p['hardware'].values()))!=len(p['hardware']) or sum(len(o['hardware']) for o in sites)!=len(p['hardware']):
            lf.fail(rows[a],rows[b],'同一组的紧固件数量不一致。','hardware')
        return dict(sites[0],at=[q['at'][0] for q in sites],count=len(sites),hardware=p['hardware'],
            summary=str(len(sites))+' 组 '+sites[0]['summary'])
    h,t=(b,a) if p.get('reverse') else (a,b)
    u=-p['sign'] if p.get('reverse') else p['sign']
    i=p['axis'];c=center(rows,p,design)
    def bad(msg):lf.fail(rows[a],rows[b],msg,'hardware' if kind!='key' else 'fit')
    def at(z):return c[i]+u*z
    result=dict(kind=kind,count=1,axis=lf.AX[i],sign=p['sign'],at=[c],entry=h,receiver=t)
    if p.get('install_before'):
        if any(k not in rows or list(rows).index(k)<=list(rows).index(a) for k in p['install_before']):
            bad('装配顺序已变化，请重新检查紧固件的装入方向。')
        result['install_before']=p['install_before']
    if kind=='key':
        lengths=p['widths'];gap=p['gap'];dep=p['length']
        bottom=dep+.35
        box=lambda z0,z1,exp=0:tool_box(c,lengths,i,u,z0,z1,exp)
        if not lf.filled(bodies[h],box(.001,dep)) or ac.common(bodies[t],box(0,bottom,gap))>lf.EPS:
            bad('矩形榫头和槽没有完整配合。请检查截面和插入方向。')
        if not lf.filled(bodies[t],box(bottom,bottom+.05,gap)):
            bad('盲榫槽的槽底已被打穿。')
        # Check the four side walls and the end of the male tongue, not just an empty region.
        outer=box(.01,bottom-.01,gap+.025);inner=box(.01,bottom-.01,gap)
        if abs(ac.common(bodies[t],outer)-(sp.volume(outer)-sp.volume(inner)))>.001 or ac.common(bodies[h],box(dep,dep+.1))>lf.EPS:
            bad('榫槽侧壁或榫头长度与原来的配合不一致。')
        x,y=sorted(s for s in lengths if s)
        return dict(result,peg=h,depth_mm=dep,bore_depth_mm=round(bottom,5),widths=[x,y],radial_mm=gap,
            summary=f'方榫 {x:g} × {y:g} mm · 插入 {dep:g} mm · 单边留隙 {gap:g} mm')
    r=p['size'];rc=p['recess'];hw=p['hardware']
    thin=kind in ('flat','flatbolt');rivet=kind=='rivet';through=rc.get('through',bool(rc['back']))
    roles={'rivet'} if rivet else {'screw'} if not through else {'bolt','washer','nut'}
    if kind=='slot':roles.add('front_washer')
    if set(hw)!=roles or not set(hw.values())<=bodies.keys() or len(set(hw.values()))!=len(roles):
        bad('实际装配中缺少匹配的紧固件。')
    shaft=hw.get('screw') or hw.get('bolt') or hw.get('rivet')
    m=assembly.parameters(design)
    ht=assembly.scalar(p['head_wall'],m)[2]
    tt=assembly.scalar(p['tail_wall'],m)[2]
    d=r['d'];s=-ht+rc['seat'];e=tt-rc['back']
    if s>=-.001 or e<=.001:bad('沉孔超过了当前板厚。请换小一档的紧固件或加厚连接区。')
    # Input radii are ordered along the installation direction, also for -X/-Y/-Z.
    def measured(k,inside,z0,z1,diam,desc,end_diam=None):
        lo,hi=sorted((at(z0),at(z1)))
        radii=[diam/2,(end_diam or diam)/2][::u]
        for f in profile.get(k,[]):
            if f['inside']!=inside or f['tapered']!=(end_diam is not None) or f['index']!=i:continue
            if abs(f['lo']-lo)>lf.TOL or abs(f['hi']-hi)>lf.TOL:continue
            if any(abs(f['center'][j]-c[j])>lf.TOL for j in range(3) if i!=j):continue
            if all(abs(x-y)<lf.TOL for x,y in zip(radii,f['r'])):return
        bad(rows[k]['label']+'的'+desc+f'没有对上。请检查 Ø{diam:g}、轴线和深度。')
    def contact(x,y):
        if ac.clearance(bodies[x],bodies[y])>lf.TOL:bad(rows[x]['label']+' 没有贴合 '+rows[y]['label']+'。')
    if kind=='slot':
        for z0,z1,diam in [(-ht,s,rc['entrance']),(s,0,r['hole'])]:
            if z1-z0<.0001:continue
            if not round_ends(bodies[h],c,i,p['slot_axis'],p['slot'],at(z0),at(z1),diam/2):
                bad('长圆孔的两端、开口宽度或深度不一致。')
            widths=[diam-.005]*3;widths[p['slot_axis']]=p['slot']*2
            if ac.common(bodies[h],tool_box(c,widths,i,u,z0,z1))>lf.EPS:bad('长圆孔中部被挡住。')
    else:
        measured(h,True,s,0,r['hole'],'过孔')
        if rc['seat']:measured(h,True,-ht,s,rc['entrance'],'锥形沉孔' if thin else '柱形沉孔',r['hole'] if thin else None)
    if through:
        measured(t,True,0,e,r['hole'],'背板过孔')
        if rc['back']:measured(t,True,e,tt,rc['exit'],'背面沉窝')
    else:
        measured(t,True,0,tt,d,'螺纹包络')
        measured(t,True,tt,tt+p['pilot_extra'],r['pilot'],'攻丝底孔')
        bottom=plus(c,i,u*(tt+p['pilot_extra']))
        if not lf.filled(bodies[t],lf.rod(bottom,i,u,r['pilot']/2,.05)):bad('盲孔缺少孔底，检查接收件的实际厚度。')
    def washer(role,z):
        k=hw[role]
        measured(k,True,z,z+r['washer'],r['washer_id'],'垫圈内径')
        measured(k,False,z,z+r['washer'],r['washer_od'],'垫圈外径')
        return k
    if rivet:
        measured(shaft,False,s,e,d,'铆杆')
        measured(shaft,False,s-.42*d,s,d*1.7,'铆头')
        measured(shaft,False,e,e+.42*d,d*1.7,'铆尾')
        contact(h,shaft);contact(shaft,t)
    else:
        shoulder=s-r['washer'] if kind=='slot' else s
        top=-ht+(rc['entrance']-r['flat'])/2 if thin else shoulder-r['height']
        neck=-ht+(rc['entrance']-d)/2 if thin else shoulder
        end=e+r['nut']+r['washer']+r['pitch'] if through else tt
        measured(shaft,False,top,neck,r['flat'] if thin else r['head'],'螺钉头',d if thin else None)
        measured(shaft,False,neck,end,d,'螺杆')
        if not fast and not hex_flats(bodies[shaft],c,i,at(top),at(top+r['flat_depth' if thin else 'drive_depth']),r['flat_driver' if thin else 'driver']):
            bad('螺钉头没有匹配的内六角槽。')
        if kind=='slot':
            front=washer('front_washer',shoulder)
            contact(front,shaft);contact(h,front)
        else:contact(h,shaft)
        if through:
            ring=washer('washer',e);nut=hw['nut'];z=e+r['washer']
            measured(nut,True,z,z+r['nut'],d,'螺母内孔')
            if not hex_flats(bodies[nut],c,i,at(z),at(z+r['nut']),r['across']):bad('六角螺母的对边或厚度有误。')
            contact(t,ring);contact(ring,nut);contact(nut,shaft)
        else:contact(t,shaft)
        result.update(pitch_mm=r['pitch'],thread='nominal',thread_length_mm=r['nut'] if through else tt,
            length_mm=round(end-(top if thin else neck),5))
    code=('Ø'+str(d)) if rivet else r['code']
    desc='长圆孔' if kind=='slot' else '通孔' if through else '过孔'
    hole=f"{r['hole']:g} × {r['hole']+2*p['slot']:g}" if kind=='slot' else f"Ø{r['hole']:g}"
    seat='90° 锥形沉孔' if thin else '长圆沉槽' if kind=='slot' else '柱形沉孔'
    if rc.get('exposed'):seat='长圆通孔' if kind=='slot' else '直通孔'
    result.update(hardware=hw,metric=code,diameter_mm=d,hole_mm=r['hole'],grade=r['fit'],
        entrance=seat,recess_mm=rc['entrance'],seat_mm=rc['seat'],head_wall_mm=ht,
        tail_mm=tt,depth_mm=round(ht+tt,6),source=r['source'],
        summary=f'{code} {fs.NAMES[kind]} · {desc} {hole} mm')
    if not through:result.update(pilot_mm=r['pilot'],bore_depth_mm=round(tt+p['pilot_extra'],5))
    if 'nut' in hw:result.update(nut_mm=r['across'],washer_mm=r['washer_od'],exit_mm=rc['exit'],exit_depth_mm=rc['back'])
    if kind=='slot':result.update(slot_mm=2*p['slot']+r['hole'],slot_axis=lf.AX[p['slot_axis']])
    return result
