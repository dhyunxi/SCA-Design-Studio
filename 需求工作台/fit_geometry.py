"""Observations about nominal coaxial fits. No part names, templates, force or material model."""
import math
import solidproof as sp
from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common,BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.TopAbs import TopAbs_FACE
from bores import inward
from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Cone
from OCP.TopoDS import TopoDS

# Length and volume tolerances are measured in mm and mm^3, respectively.
TOL=.001
VOL=.0001

def sections(shape):
    """Full circular surfaces parallel to a principal axis. Split/oblique seams are left unclassified."""
    result=[]
    for face in sp.children(shape,TopAbs_FACE):
        surface=BRepAdaptor_Surface(TopoDS.Face_s(face))
        kind=surface.GetType()
        if kind not in (GeomAbs_Cylinder,GeomAbs_Cone):continue
        if surface.LastUParameter()-surface.FirstUParameter()<2*math.pi-1.e-6:continue
        tapered=kind==GeomAbs_Cone
        primitive=surface.Cone() if tapered else surface.Cylinder()
        axis=primitive.Axis()
        direction=axis.Direction().Coord()
        index=next((i for i,n in enumerate(direction) if abs(n)>1-1.e-12),None)
        if index is None:continue
        bb=sp.bounds(face);lo,hi=bb[index],bb[index+3]
        if hi-lo<TOL:continue
        center=list(axis.Location().Coord())
        at=center[index];center[index]=0.
        if tapered:
            rate=math.tan(primitive.SemiAngle())*direction[index]
            radii=[primitive.RefRadius()+rate*(z-at) for z in (lo,hi)]
        else:radii=[primitive.Radius()]*2
        if min(radii)<1.e-5:continue
        result.append(dict(index=index,axis='XYZ'[index],center=center,lo=lo,hi=hi,
                        inside=inward(face,primitive),tapered=tapered,r=radii))
    return result

def coaxial(profile):
    """Measure only overlapping axial spans. A common infinite center line is insufficient."""
    out=[]
    for hole,holes in profile.items():
        for h in holes:
            if h['tapered'] or not h['inside']:continue
            for shaft,rods in profile.items():
                if shaft==hole:continue
                for s in rods:
                    if s['inside'] or s['tapered'] or h['axis']!=s['axis']:continue
                    offset=math.dist(h['center'],s['center'])
                    overlap=min(s['hi'],h['hi'])-max(s['lo'],h['lo'])
                    gap=h['r'][0]-s['r'][0]-offset
                    if offset>TOL or overlap<=TOL or gap<-TOL:continue
                    out.append(dict(bore=hole,shaft=shaft,axis=h['axis'],center=h['center'],
                        shaft_diameter=round(2*s['r'][0],6),bore_diameter=round(2*h['r'][0],6),
                        overlap_mm=round(overlap,6),radial_mm=round(gap,6),offset_mm=round(offset,6)))
    return out

def base(row,x):
    p=list(row['center']);p[row['index']]=x
    return p

def annulus(bodies,profile,links):
    """A full-turn envelope is exact only after a bidirectional material comparison."""
    possible=[];done=set()
    for link in links:
        k=link['bore']
        if k in done or link['radial_mm']<=TOL:continue
        bb=sp.bounds(bodies[k])
        for row in profile[k]:
            if row['tapered'] or row['inside'] or row['axis']!=link['axis']:continue
            i=row['index']
            if abs(bb[i]-row['lo'])>TOL or abs(bb[i+3]-row['hi'])>TOL:continue
            if math.dist(row['center'],link['center'])>TOL:continue
            ri,ro=link['bore_diameter']/2,row['r'][0]
            if ro-ri<TOL:continue
            length=row['hi']-row['lo']
            try:
                ring=sp.region('keep_ring',row['axis'],base(row,row['lo'])+[ri,ro,length])
                diff=sp.difference(bodies[k],ring)
                if not diff['ok']:continue
                if any(sp.volume(sp.boolean(BRepAlgoAPI_Common,ring,x))>VOL for other,x in bodies.items() if other!=k):continue
            except Exception:continue
            possible.append(dict(id=k,around=link['shaft'],axis=row['axis'],center=base(row,(row['lo']+row['hi'])/2),
                    bore_radius_mm=ri,span_mm=round(length,6),radius_mm=round(ro,6),radial_mm=link['radial_mm'],
                    degrees=360,method='annular_envelope',equivalence=diff))
            done.add(k);break
    return possible

def turn_probe(bodies,profiles,target,link,blocked=None):
    """Return either a proven annular envelope or the angles actually checked on a rigid hinge."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf,gp_Ax1
    moving=bodies[target]
    key=link['shaft'] if target!=link['shaft'] else link['bore']
    i='XYZ'.index(link['axis'])
    bb=sp.bounds(moving)
    ri=link['bore_diameter']/2
    origin=list(link['center']);origin[i]=(bb[i]+bb[i+3])/2
    length=bb[i+3]-bb[i]
    others=[b for k,b in bodies.items() if k!=target]
    seed=dict(id=target,around=key,axis=link['axis'],center=origin,bore_radius_mm=ri,
              span_mm=round(length,6),radial_mm=link['radial_mm'])
    # A rounded wheel need not equal its bounding ring. Containment and an empty swept
    # envelope suffice. Never infer a full turn from the axis alone.
    for row in profiles[target] if target==link['bore'] else []:
        if row['inside'] or row['tapered'] or row['index']!=i:continue
        ro=row['r'][0]
        if ro-ri<TOL or math.dist(row['center'],link['center'])>TOL:continue
        try:
            ring=sp.region('keep_ring',row['axis'],base(row,bb[i])+[ri,ro,length])
            outside=sp.volume(sp.boolean(BRepAlgoAPI_Cut,moving,ring))
            if outside>VOL:continue
            if any(sp.volume(sp.boolean(BRepAlgoAPI_Common,ring,x))>VOL for x in others):continue
        except ValueError:continue
        return dict(seed,radius_mm=ro,degrees=360,method='enclosing_ring',outside_mm3=outside)
    direction=[float(j==i) for j in range(3)]
    axis=gp_Ax1(gp_Pnt(*origin),gp_Dir(*direction))
    # Broad phase only. The transformed, enlarged AABB encloses the entire
    # body, including carried parts. Test every possible overlap with OCC.
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    def enclosing(s):
        box=Bnd_Box()
        BRepBndLib.Add_s(s,box,False)
        box.Enlarge(TOL)
        return box
    sweep=enclosing(moving)
    neighbours=[(k,x,enclosing(x)) for k,x in bodies.items() if k!=target]
    angles=[];stops=[]
    for sign in (1,-1):
        tested=[]
        for deg in (1,5,10,15,20,25,30,35,40,45,60,75,90):
            tr=gp_Trsf();tr.SetRotation(axis,math.radians(deg*sign))
            box=sweep.Transformed(tr)
            targets=[(k,x) for k,x,bound in neighbours if not box.IsOut(bound)]
            posed=BRepBuilderAPI_Transform(moving,tr,True).Shape() if targets else None
            hit=next((k for k,x in targets if
                      sp.volume(sp.boolean(BRepAlgoAPI_Common,posed,x))>VOL),None)
            if hit:
                stops.append(dict(degrees=deg*sign,other=hit));break
            tested.append(deg*sign)
        if len(tested)>len(angles):angles=tested
        if len(angles)==13:break
    if angles:
        return dict(seed,degrees=angles[-1],sampled=True,method='angular_samples',
                    angles=angles,collisions=stops)
    if blocked is not None:blocked.extend(stops)
    return None

def axial_cover(moving,fixed,vector,rows):
    """Sufficient certificates only. Failure to bound a shape falls back to the ordinary sweep.

    A covering cylinder may include extra material but must contain every point
    of the original solid. It is enlarged by the entire travel, not sampled.
    A plain taper extracted large-end-first adds only the extension at that end.
    """
    i=next(k for k,n in enumerate(vector) if n)
    travel=vector[i]
    candidates=[r for r in rows if not r['inside'] and r['index']==i]
    if not candidates or len(candidates)>16:return None
    def clear(part):return sp.volume(sp.boolean(BRepAlgoAPI_Common,part,fixed))<=VOL
    remaining=moving
    for row in candidates:
        r1,r2=row['r'];r=max(r1,r2);span=row['hi']-row['lo']
        if row['tapered'] and (r2-r1)*travel>0:
            v=[0.,0.,0.];v[i]=1.
            taper=BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(*base(row,row['lo'])),gp_Dir(*v)),r1,r2,span).Shape()
            loc=row['hi'] if travel>0 else row['lo']+travel
            if (sp.difference(moving,taper)['ok'] and clear(taper) and
                    clear(sp.cylinder(*base(row,loc),r,abs(travel),row['axis']))):
                return 'taper_envelope'
        if not clear(sp.cylinder(*base(row,row['lo']+min(0,travel)),r,span+abs(travel),row['axis'])):continue
        remaining=sp.boolean(BRepAlgoAPI_Cut,remaining,sp.cylinder(*base(row,row['lo']),r,span,row['axis']))
        if sp.volume(remaining)<=VOL:return 'axial_envelope'
    return None

