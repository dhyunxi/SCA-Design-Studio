"""Classify actual joint geometry, never award a connection for text or a coincident face.
Runs only in the SCA worker. All calculations use assembled coordinates and millimetres.
"""
import math,re
from functools import lru_cache
from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.TopoDS import TopoDS
from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
from OCP.GeomAbs import GeomAbs_Plane
import solidproof as sp
import assembly_check as ac
from . import linkbook
AX='XYZ'
TOL=.001
EPS=.0001
MECHANISM=re.compile(r'铰链|转轴|铰接|转动|插销|螺钉|螺栓|卡扣|卡接|滑动|滑轨|枢轴|穿销|铆接|焊接|胶粘|粘合|磁吸|pivot|pin\b|slide|screw|hinge',re.I)
REST=re.compile(r'搁置|搁放|自由放置|直接拿起|提起|掀开|松放|取下盖|上取|搭放|resting|lift.off',re.I)
def unit(axis,sign=1):
    return [sign if i==axis else 0 for i in range(3)]

def planes(shape):
    found=[]
    for f in sp.children(shape,TopAbs_FACE):
        face=TopoDS.Face_s(f)
        s=BRepAdaptor_Surface(face)
        if s.GetType()!=GeomAbs_Plane:continue
        plane=s.Plane()
        normal=plane.Axis().Direction().Coord()
        axis=max(range(3),key=lambda i:abs(normal[i]))
        if abs(normal[axis])<1.-1.e-12:continue
        direction=1 if normal[axis]>0 else -1
        # A mirrored plane has an indirect trihedron. Its U × V normal is opposite to Axis().
        if not plane.Position().Direct():direction*=-1
        if face.Orientation()==TopAbs_REVERSED:direction*=-1
        found.append((axis,round(plane.Location().Coord()[axis],7),direction,list(sp.bounds(face))))
    return found

def patches(child,parent,anchor):
    out=[]
    for axis,z,sign,aa in child:
        for other,pos,dr,bb in parent:
            if axis!=other or sign==dr or abs(z-pos)>1.e-5:continue
            low=[max(aa[i],bb[i]) for i in range(3)]
            high=[min(aa[i+3],bb[i+3]) for i in range(3)]
            dims=sorted((i for i in range(3) if i!=axis),key=lambda i:high[i]-low[i])
            if min(high[i]-low[i] for i in dims)<.05:continue
            low[axis]=high[axis]=z
            dist=sum(max(0,low[i]-anchor[i],anchor[i]-high[i])**2 for i in range(3))
            area=math.prod(high[i]-low[i] for i in dims)
            out.append(((round(dist,5),-area),axis,sign,low,high,dims))
    return sorted(out)

def rod(center,axis,sign,r,h):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*center),gp_Dir(*unit(axis,sign))),r,h).Shape()

def filled(part,shape):
    target=sp.volume(shape)
    return abs(ac.common(part,shape)-target)<=max(EPS,target*1.e-7)

def reserved_zones(d,rules):
    import criteria
    for q in [*rules.get('targets',[]),*d.get('probes',[])]:
        if q.get('kind','').startswith('keep_') and not q.get('option'):
            try:
                values=criteria.numbers(q,criteria.parameters(d))[0]
                solid=sp.region(q['kind'],q.get('axis','Z'),values)
            except (ValueError,TypeError,ArithmeticError,IndexError):
                continue # The criteria checker is responsible for reporting invalid probes.
            yield list(sp.bounds(solid)),solid

class Zones(list):
    """Keep global stock masks, and the named parts whose *own* tests limit a cut or a new tongue."""
    def __init__(self,d,rules):
        import criteria
        super().__init__(reserved_zones(d,rules))
        self.local={}
        for item in d.get('part_tests',[]):
            test=item['test']
            if not test['kind'].startswith(('clear_','keep_')) or test.get('option'):continue
            try:
                mask=sp.region(test['kind'],test.get('axis','Z'),criteria.numbers(test,criteria.parameters(d))[0])
                box=list(sp.bounds(mask))
            except (ValueError,TypeError,ArithmeticError,IndexError):continue
            for part in item['instances']:
                action='add' if test['kind'].startswith('clear_') else 'remove'
                self.local.setdefault((part,action),[]).append((box,mask))

def clashes_with_test(zones,part,action,change):
    masks=getattr(zones,'local',{}).get((part,action),[])
    if not masks:return False
    extent=sp.bounds(change)
    return any(ac.overlaps(extent,box) and ac.common(change,mask)>EPS for box,mask in masks)

def locate(row,planes_a,planes_b,bodies,occupied,protected,reverse=False):
    """Find up to two centres inside a true shared patch. Check solid depth on both sides.
    Offsets are relative to the design's own parametric contact, never saved as a mesh.
    """
    a,b=row['id'],row['parent']
    anchor=row['interface']
    for _,axis,sign,lo,hi,(narrow,long) in patches(planes_a,planes_b,anchor)[:6]:
        if reverse:sign=-sign
        width=hi[narrow]-lo[narrow]
        span=hi[long]-lo[long]
        if width<2.8:continue
        # These are visual modelling defaults. They are not fit tolerances or hardware standards.
        # Leave room for two different centres on a square contact; a single pin can swivel.
        r0=round(min(6.0,width*.165,span*.135),2)
        rlist=[r0,round(r0*.64,2),round(r0*.38,2)]
        for radius in dict.fromkeys(rlist):
            if radius<.45:break
            gap=round(min(.25,max(.08,radius*.055)),2)
            wall=max(.35,radius*.22)
            pad=radius+gap+wall
            if width<pad*2:continue
            for length in dict.fromkeys(round(radius*f,2) for f in (2.45,1.5,.9)):
                found=[]
                for u,v in ((.27,.5),(.73,.5),(.5,.5),(.35,.3),(.65,.7),(.15,.5),(.85,.5)):
                    c=lo.copy();c[long]+=u*span;c[narrow]+=v*width
                    if any(min(c[i]-lo[i],hi[i]-c[i])<pad for i in (narrow,long)):continue
                    if any(math.dist(c,o)<2.5*pad for o in found):continue
                    cutter=rod(c,axis,sign,pad,length+.35+wall)
                    foot=rod(c,axis,-sign,pad,.25+wall)
                    if any(set((a,b)) & pair and ac.overlaps(sp.bounds(tool),bounds) and ac.common(tool,old)>EPS
                           for pair,bounds,old in occupied for tool in (cutter,foot)):continue
                    if protected:
                        void=rod(c,axis,sign,radius+gap,length+.35)
                        if any(ac.overlaps(sp.bounds(void),bounds) and ac.common(void,reserved)>EPS
                               for bounds,reserved in protected):continue
                    if getattr(protected,'local',{}):
                        if clashes_with_test(protected,b if reverse else a,'add',rod(c,axis,sign,radius,length)):continue
                        if clashes_with_test(protected,a if reverse else b,'remove',rod(c,axis,sign,radius+gap,length+.35)):continue
                    if not filled(bodies[a if reverse else b],cutter) or not filled(bodies[b if reverse else a],foot):continue
                    found.append(c)
                    if len(found)==2:break
                if found:
                    offsets=[[round(x-y,6) for x,y in zip(c,anchor)] for c in found]
                    for c in found:
                        for v,h in ((sign,length+.35+wall),(-sign,.25+wall)):
                            o=rod(c,axis,v,pad,h);occupied.append(({a,b},sp.bounds(o),o))
                    return dict(a=a,b=b,axis=axis,sign=-sign if reverse else sign,reverse=reverse,
                                radius=radius,length=length,gap=gap,offsets=offsets)
    if not reverse:
        return locate(row,planes_a,planes_b,bodies,occupied,protected,True)

def blocked_across(first,second,bb1,bb2,exclude=None):
    """An inserted rectangular part has opposed material on at least one transverse axis.
    Use actual Boolean intersections. Overlapping bounding boxes alone are not evidence.
    """
    spans=[min(bb1[i+3],bb2[i+3])-max(bb1[i],bb2[i]) for i in range(3)]
    if min(spans)<=TOL:return None
    for i in range(3):
        if i==exclude:continue
        delta=round(min(4.,max(.5,spans[i]*.10)),4)
        if all(ac.common(ac.move(first,unit(i,d)),second)>EPS for d in [delta,-delta]):
            return dict(axis=AX[i],probe_mm=delta)
    return None

def sliding_guide(first,second,bb1,bb2,axis):
    """Evidence of an enclosed prismatic guide, independent of a declared joint.

    Require real opposing stock on both transverse axes using the same bounded
    probes as blocked_across. Loose stock in a cavity or a single nearby wall
    is insufficient. This only establishes the initial guide; fit() must still
    check collisions and the complete declared travel.
    """
    spans=[min(bb1[i+3],bb2[i+3])-max(bb1[i],bb2[i]) for i in range(3)]
    if min(spans)<=TOL:return None
    transverse=[]
    for i in range(3):
        if i==axis:continue
        delta=round(min(4.,max(.5,spans[i]*.10)),4)
        hits=[ac.common(ac.move(first,unit(i,d)),second) for d in [-delta,delta]]
        if any(hit<=EPS for hit in hits):return None
        transverse.append(dict(axis=AX[i],probe_mm=delta,
                               material_mm3=[round(hit,6) for hit in hits]))
    return dict(kind='sliding_guide',axis=AX[axis],transverse=transverse)

def stop_test(body,body2,meaning):
    # Check only rigid material blocking the stated pull. A real release would require deflection.
    choice=re.search(r'([+-]?)([XYZ])',meaning,re.I)
    if choice:
        axis=AX.index(choice[2].upper());direction=-1 if choice[1]=='-' else 1
    elif re.search('向上|上提|上拔|往上',meaning):axis=2;direction=1
    elif re.search('向下|下拔|往下',meaning):axis=2;direction=-1
    else:return None
    for delta in (.05,.1,.25,.5,1.,2.,3.,5.,8.):
        n=ac.common(ac.move(body,unit(axis,direction*delta)),body2)
        if n<=EPS:continue
        name=('+' if direction>0 else '-')+AX[axis]
        return dict(kind='snap_stop',axis=name,probe_mm=delta,material_mm3=round(n,6),
                    summary=f'沿 {name} 拔出 {delta:g} mm 时受阻 · 未模拟弹性')
    return None

def fail(row,other,reason,key='mate',**data):
    where=row['label']+'与'+other['label']
    msg=where+'。'+reason
    raise ac.Clash(msg,dict(code='joint',title='两件的连接还没对上',message=msg,method=key,
        components=[row['id'],other['id']],labels=[row['label'],other['label']],
        feature=row['body'],part=row['label'],**data))

def mirror(row,spec,rows,design):
    """A shelf spanning identical uprights needs the opposite end too.
    Derive its second datum by translation or reflection of the first, never by part name.
    """
    import assembly
    parts={c['id']:c for c in design['components']}
    a,b=spec['a'],spec['b']
    left=rows[b]
    if not left['parent']:return
    def formulas(k):return parts[k]['contact'] or parts[k]['position']
    for c,peer in rows.items():
        if c in (a,b) or peer['parent']!=left['parent'] or peer['axis']!='fixed':continue
        if peer['definition']!=left['definition']:continue
        i=spec['axis']
        bb1,bb2=row['bounds'],peer['bounds']
        if any(max(bb1[j],bb2[j])-min(bb1[j+3],bb2[j+3])>TOL for j in range(3)):continue
        shift=peer['interface'][i]-left['interface'][i]
        side=abs(shift)>TOL
        anchor=[]
        for j,(x,y,z) in enumerate(zip(formulas(a),formulas(b),formulas(c))):
            anchor.append(f'({y})+({z})-({x})' if j==i and side else f'({x})+({z})-({y})')
        point=[c1[2] for c1 in assembly.coordinates(anchor,assembly.parameters(design))]
        if not all(max(bb1[j],bb2[j])-TOL<=point[j]<=min(bb1[j+3],bb2[j+3])+TOL for j in range(3)):continue
        yield dict(row,parent=c,interface=point),anchor

def eccentric(profile,a,b):
    """A rod surrounded by a near-size bore cannot use the fallback for a rectangular slide.
    Check every overlapping span, even if a second pair is correctly centred.
    """
    for outer,inner in ((a,b),(b,a)):
        for h in profile.get(outer,[]):
            if not h['inside'] or h['tapered']:continue
            for s in profile.get(inner,[]):
                if s['inside'] or s['tapered'] or s['axis']!=h['axis']:continue
                if min(s['hi'],h['hi'])-max(s['lo'],h['lo'])<=TOL:continue
                gap=h['r'][0]-s['r'][0]
                if gap<=TOL or gap>max(.5,.36*s['r'][0]):continue
                offset=math.dist(s['center'],h['center'])
                if TOL<offset<=gap+TOL:return offset

def matched(rows,plan,observations,design,profile,bodies,fast):
    a,b=plan['a'],plan['b']
    child=rows[a];parent=rows[b]
    axis=plan['axis']
    centroids=[]
    male,female=(b,a) if plan.get('reverse') else (a,b)
    base=child['interface']
    if plan.get('anchor'):
        import assembly
        base=[c[2] for c in assembly.coordinates(plan['anchor'],assembly.parameters(design))]
    for off in plan['offsets']:
        p=[x+y for x,y in zip(base,off)]
        q=p.copy();q[axis]=0
        hit=next((o for o in observations if o['shaft']==male and o['bore']==female and
            o['axis']==AX[axis] and math.dist(o['center'],q)<TOL and
            abs(o['shaft_diameter']-2*plan['radius'])<TOL and
            abs(o['radial_mm']-plan['gap'])<TOL and abs(o['overlap_mm']-plan['length'])<TOL),None)
        if not hit:fail(child,parent,'圆榫没有完整进入对应的孔。请检查孔位、插入深度和周围是否还有足够空间。','fit')
        direction=-plan['sign'] if plan.get('reverse') else plan['sign']
        end=p.copy();end[axis]+=direction*(plan['length']+.35)
        lo,hi=sorted((p[axis],end[axis]))
        bore=any(f['inside'] and not f['tapered'] and f['index']==axis and math.dist(f['center'],q)<TOL and
            abs(f['r'][0]-plan['radius']-plan['gap'])<TOL and abs(f['lo']-lo)<TOL and abs(f['hi']-hi)<TOL
            for f in profile[female])
        if not bore or (not fast and not filled(bodies[female],rod(end,axis,direction,plan['radius'],.05))):
            fail(child,parent,'配合孔的深度或孔底已改变，请增加接收件的厚度或缩短圆榫。','fit')
        centroids.append([round(v,6) for v in p])
    return dict(kind='pegs',peg=male,count=len(centroids),axis=AX[axis],sign=plan['sign'],at=centroids,
        depth_mm=hit['overlap_mm'],bore_depth_mm=round(hi-lo,6),diameter_mm=hit['shaft_diameter'],radial_mm=hit['radial_mm'],
        summary=f"{len(centroids)} 处圆榫 · 插入 {hit['overlap_mm']:g} mm · 单边留隙 {hit['radial_mm']:g} mm")

def audit(design,stats,bodies,planning=False,rules=None,profile=None,*,fast=False):
    """Either produce a construction plan or verify the actual finished interfaces, never both."""
    rows={p['id']:p for p in stats['parts']}
    policy=design.get('interface_policy',{})
    pairs=design.get('joinery',{}).get('pairs',[])
    recipes={(p['a'],p['b']):p for p in pairs}
    from . import fasteners as fs
    hardware={k for p in pairs for k in p.get('hardware',{}).values()}
    if hardware:
        stats['spins']=[q for q in stats['spins'] if q['id'] not in hardware]
    raw=planning and not pairs
    modern='selection' in policy
    def check(p):
        if p.get('kind') and p['kind']!='pegs':
            from .joint_check import inspect
            return inspect(rows,p,design,profile,bodies,fast)
        return matched(rows,p,observations,design,profile,bodies,fast)
    def select(row):
        if not modern:return locate(row,faces(row['id']),faces(row['parent']),bodies,occupied,protected)
        from . import joint_plan
        selection=dict(policy['selection'])
        named=fs.requested(row['meaning'])
        if len(rows)>2 and not policy.get('uniform'):
            selection.update(named)
        else:selection={**named,**selection}
        manual=next((v for v in policy.get('manual',[]) if v.get('a')==row['id'] and v.get('b')==row['parent']),None)
        if manual:
            selection={k:v for k,v in selection.items() if k in ('one_side','integral','flush','proud')}
            selection.update({k:v for k,v in manual.items() if k in ('kind','metric','fit','count') and v!='auto'})
        return joint_plan.locate(design,row,rows,faces,bodies,occupied,protected,plan,selection)
    strict=bool(policy or pairs)
    observations=[o for o in stats['coaxial'] if o['radial_mm']<=max(.5,.18*o['shaft_diameter']) and o['overlap_mm']>.01]
    @lru_cache(None)
    def faces(k):return planes(bodies[k])
    plan=[];occupied=[];verified=[];methods=set();pivots={}
    protected=Zones(design,rules or {}) if raw else []
    for link in stats['connections']:
        a,b=link['a'],link['b']
        if a in hardware:continue
        child,parent=rows[a],rows[b]
        word=child['meaning']
        axis=child['axis']
        moving=axis!='fixed'
        direct=[o for o in observations if {o['bore'],o['shaft']}=={a,b}]
        shafts=lambda k:{o['shaft'] for o in observations if o['bore']==k}
        through=shafts(a)&shafts(b)
        # A transverse removable pin locks both pieces but does not describe their sliding guide.
        # Measure guide stock on the motion axis, then let the travel check enforce removal order.
        if moving:
            direct=[o for o in direct if o['axis']==axis[-1]]
            through=set()
        method='mate'
        turn=child.get('rotation_axis','none')
        if turn!='none':
            # A hinge needs a real shaft at the declared datum. A screw elsewhere
            # or a different pin on the same two plates cannot certify it.
            index=AX.index(turn)
            def aligned(o):
                return (o['axis']==turn and o['radial_mm']>TOL and
                        math.dist([v if j!=index else 0. for j,v in enumerate(child['interface'])],o['center'])<=TOL)
            direct=[o for o in direct if aligned(o)]
            shared=[o for o in observations if o['bore']==a and o['shaft'] in through and aligned(o)]
            if not direct and not shared:
                fail(child,parent,'需要绕 '+turn+' 轴转动，接口处没有测到同轴、插入且留有间隙的轴与孔。请补齐两侧结构。','pivot')
            pivots[a]=max(direct or shared,key=lambda o:o['overlap_mm'])
            if shared:through={pivots[a]['shaft']}
        detail=None
        offset=eccentric(profile or {},a,b)
        if strict and offset:
            fail(child,parent,f'圆榫与孔的中心线错开 {offset:.5g} mm。请让两边共用定位尺寸。','fit')
        planning_joint=modern and raw and policy.get('auto') and not moving and (
            word.startswith('对接') or 'pegs' in fs.intents(word))
        # “通道同轴” can describe two rectangular guides on the same external datum.
        shaft_claim=re.search(r'圆榫|圆柱销|销轴|轴孔|铰链轴',word) or ('同轴' in word and not link.get('external_support'))
        if strict and not direct and not through and (a,b) not in recipes and not planning_joint and shaft_claim:
            fail(child,parent,'没有测到同轴且有插入长度的轴孔配合。','fit')
        snap='snap' in policy.get('required',[]) and re.search('卡扣|钩|扣合|扣住|扣臂|snap',word,re.I)
        # A centering shaft alone does not fulfil a separate mounting request.
        # Only automatic, explicitly named hardware on a stationary butt joint
        # is handled here. A hand-modelled pin, pivot or sliding pair stays intact.
        named_fix=fs.requested(word) if planning_joint and turn=='none' and word.startswith('对接') else {}
        if (named_fix.get('kind') in fs.HARDWARE|{'screw'} and named_fix.get('count')
                and link['touching'] and not policy.get('explicit_surface') and not through):
            spec=select(child)
            if spec:
                plan.append(spec)
                continue
        if snap and not moving:
            method='snap'
            detail=stop_test(bodies[a],bodies[b],word)
            if not detail:fail(child,parent,'卡扣缺少可核对的止退位置。请检查钩头、台肩和直接拔出方向。','snap')
        elif link.get('external_support') and (a,b) not in recipes:
            method='external_support'
            detail=dict(link['external_support'])
        elif (a,b) in recipes:
            detail=check(recipes[a,b])
            if detail.get('hardware'):method='hardware'
        elif direct:
            o=max(direct,key=lambda q:q['overlap_mm'])
            method='glide' if moving else 'pivot' if turn!='none' or 'pivot' in policy.get('methods',[]) else 'fit'
            detail=dict(kind='coaxial',count=len(direct),axis=o['axis'],depth_mm=o['overlap_mm'],
                radial_mm=o['radial_mm'],summary=f"轴孔配合 · 重合 {o['overlap_mm']:g} mm · 单边留隙 {o['radial_mm']:g} mm")
        elif through:
            method='fit'
            key=sorted(through)[0]
            detail=dict(kind='shared_pin',by=key,summary=rows[key]['label']+'同时穿入两件')
        else:
            blocked=blocked_across(bodies[a],bodies[b],child['bounds'],parent['bounds'],AX.index(axis[-1]) if moving else None)
            if blocked:
                method='glide' if moving else 'fit'
                detail=dict(kind='guide' if moving else 'nested',**blocked,
                    summary=blocked['axis']+' 向两侧有导向' if moving else blocked['axis']+' 向有双侧限位')
            elif moving and axis=='Z' and REST.search(word) and link['touching'] and any(
                    s[1:3]==(2,-1) for s in patches(faces(a),faces(b),child['interface'])):
                method='rest';detail=dict(kind='rest',summary='下方承托，可向上提起')
            elif link['touching'] and policy.get('explicit_surface') and not moving:
                detail=dict(kind='surface',summary='按要求贴面，仅检查接触')
            elif raw and policy.get('auto') and not moving and link['touching'] and (
                    word.startswith('对接') or not MECHANISM.search(word) or modern and fs.intents(word)):
                spec=select(child)
                if spec:
                    plan.append(spec)
                    for twin,anchor in mirror(child,spec,rows,design):
                        c=twin['parent']
                        if any({p['a'],p['b']}=={a,c} for p in plan):continue
                        paired=select(twin)
                        if paired and paired['axis']==spec['axis']:
                            plan.append(dict(paired,mirror_of=b,anchor=anchor))
                    continue
        if not detail:
            if strict:
                if moving:fail(child,parent,'有移动方向，但没有找到相配的导向、插口或轴孔。','glide')
                fail(child,parent,'只看到接触或相邻，缺少配合结构。请对齐平整接合面，或做出实际插入的榫孔、轴孔或槽。')
            detail=dict(kind='unverified',summary='只核对了相对位置')
        # A fixed two-body layout can have a valid fit and still lack the requested fastener.
        if modern and policy.get('auto') and not moving and not policy.get('manual') and len(rows)==2 and not recipes:
            expected=policy['selection'].get('kind')
            fastener_part=any(re.search(r'螺丝|螺钉|螺栓|螺母|铆钉|bolt|rivet|screw|nut\b',k['label'],re.I) for k in (child,parent))
            if not fastener_part and (expected in fs.HARDWARE or expected=='screw'):
                fail(child,parent,'已找到配合，但没有测到要求的'+fs.NAMES[expected]+'。请预留平整的接合面和装入空间，再生成对应孔和紧固件。','hardware')
        detail.update(a=a,b=b)
        verified.append(detail)
        methods.add(method)
    if plan:return plan
    for (a,b),p in recipes.items():
        if p.get('mirror_of'):
            detail=check(p)
            if detail.get('hardware'):methods.add('hardware')
            verified.append(dict(detail,a=a,b=b))
    if len(recipes)!=len(pairs) or set(recipes)-{(item['a'],item['b']) for item in verified}:
        raise ValueError('配接关系已改变，请按新的部件清单重新定位。')
    for requirement in policy.get('required',[]):
        if requirement=='snap' and not any(q['kind']=='snap_stop' for q in verified):
            fail(stats['parts'][1],stats['parts'][0],'未找到卡扣与对件之间的止退位置。','snap')
        if requirement=='lift':
            def lift_pair(item):
                moving=rows[item['a']]
                if moving['axis'] not in ('Z','-Z') or moving['travel']<=0:return False
                if item['kind']=='guide':
                    if item['axis'] not in ('X','Y'):return False
                    distance=moving['travel']*(-1 if moving['axis']=='-Z' else 1)
                    end=ac.move(bodies[item['a']],unit(2,distance))
                    edge=blocked_across(end,bodies[item['b']],sp.bounds(end),rows[item['b']]['bounds'],2)
                    if not edge:return False
                    item['end_probe_mm']=edge['probe_mm']
                    return True
                return item['kind']=='coaxial' and item['axis']=='Z' and item['radial_mm']>TOL and item['depth_mm']>moving['travel']+.01
            if not any(lift_pair(i) for i in verified):
                candidate=next((p for p in stats['parts'][1:] if re.search('升降|滑柱|滑块|伸缩|移动台|滑套|lift|slider',p['label']+p['meaning'],re.I)),None)
                why='升降还没有可检查的直线行程和导向。请补齐沿竖轴的滑动接口，移动后仍要有导向重合，相关部件随动。'
                if candidate:fail(candidate,rows[candidate['parent']],why,'glide')
                raise ac.Clash(why,dict(code='joint',title='缺少升降结构',message=why,method='glide'))
        if requirement=='glide' and not any(i['kind'] in ('guide','coaxial') and rows[i['a']]['axis']!='fixed' for i in verified):
            fail(stats['parts'][1],stats['parts'][0],'要求可以抽拉，但没有找到能沿导向实际移动的部件。','glide')
        if requirement=='pivot' and not any(i['kind'] in ('coaxial','shared_pin') for i in verified):
            fail(stats['parts'][1],stats['parts'][0],'要求能转动，但没有测到进入配套孔的转轴。','pivot')
    hinge=any(o['kind']=='shared_pin' and re.search('转动|转轴|旋转|俯仰|绕|铰|折|hinge|pivot',rows[o['a']]['meaning'],re.I) for o in verified)
    if not fast and pivots:
        from fit_geometry import turn_probe
        for p,link in pivots.items():
            children=ac.carried(stats['parts'],p)
            q=link['shaft'] if p!=link['shaft'] else link['bore']
            if not children and any(x['id']==p and x['axis']==link['axis'] and x['around']==q and x.get('method')=='enclosing_ring' for x in stats['spins']):continue
            stats['spins']=[x for x in stats['spins'] if x['id']!=p]
            group=bodies
            if children:
                group={k:v for k,v in bodies.items() if k not in children}
                group[p]=ac.together({k:bodies[k] for k in [p,*children]})
            blocked=[]
            trial=turn_probe(group,profile,p,link,blocked)
            if not trial:
                obstacle='、'.join(dict.fromkeys(rows[item['other']]['label'] for item in blocked))
                fail(rows[p],rows[q],'转轴已对正，带着相连部件向两边转动 1° 都碰到了'+(obstacle or '相邻部件')+'。','pivot')
            if children:trial.update(carried=children)
            stats['spins'].append(trial)
    if not fast and not pivots and ('pivot' in policy.get('required',[]) or (hinge and strict)):
        from fit_geometry import turn_probe
        # Prefer the moving leaf on a shared pin, never a cap or the pin itself.
        candidates=[o for o in verified if o['kind']=='shared_pin']
        if not candidates:
            candidates=[o for o in verified if o['kind']=='coaxial' and
                        re.search('转动|转轴|旋转|绕|铰|折|pivot|rotat',rows[o['a']]['meaning'],re.I)]
        if not candidates:candidates=[o for o in verified if o['kind']=='coaxial'][:1]
        for joint in candidates[:2]:
            p=joint['a'];q=joint.get('by') or joint['b']
            if any(x['id']==p for x in stats['spins']):continue
            link=next((v for v in observations if {v['bore'],v['shaft']}=={p,q} and v['radial_mm']>TOL),None)
            if link is None:continue
            children=ac.carried(stats['parts'],p)
            assembly=bodies
            if children:
                assembly={k:v for k,v in bodies.items() if k not in children}
                assembly[p]=ac.together({k:bodies[k] for k in [p,*children]})
            trial=turn_probe(assembly,profile,p,link)
            if not trial:fail(rows[p],rows[q],'轴孔对正，但两边转动 1° 都会发生干涉。请检查挡块和轴旁空间。','pivot')
            if children:trial.update(carried=children)
            stats['spins'].append(trial)
    if not fast and 'pivot' in policy.get('required',[]) and not stats['spins']:
        fail(stats['parts'][1],stats['parts'][0],'没有确认可转动的轴孔间隙和活动范围。','pivot')
    if not fast and policy.get('rolling_parts'):
        from motion_contract import require_rolling
        require_rolling(stats,policy['rolling_parts'])
    stats['interfaces']=verified
    stats['interface_methods']=[dict(**linkbook.receipt(k),check=linkbook.read(k)[0]['measure']) for k in sorted(methods) if k in linkbook.CARDS]
    return []
