"""Choose a local, buildable detail from raw solids. No product or component name templates."""
import ast,math,re
from functools import lru_cache
import assembly,assembly_check as ac,solidproof as sp
from . import linkfit as lf,fasteners as fs,rulebook

def thickness_expr(design,row,axis,value):
    """Bind a measured wall only to an unambiguous generating dimension of that solid."""
    values=assembly.parameters(design)
    steps={o['id']:o['expr'] for o in design['features']}
    seen=set()
    candidates=set()
    def probe(node):
        try:expr,refs,v=assembly.scalar(ast.unparse(node),values)
        except Exception:return
        if refs and abs(v-value)<1.e-5:candidates.add(expr)
    def visit(n):
        if isinstance(n,ast.Name) and n.id in steps and n.id not in seen:
            seen.add(n.id)
            visit(ast.parse(steps[n.id],mode='eval').body)
        if not isinstance(n,ast.Call):return
        args=n.args
        op=getattr(n.func,'attr','')
        if op=='make_box_rsolid' and len(args)>=3:probe(args[axis])
        if op in ('extrude_rsolid','make_cylinder_rsolid','make_cone_rsolid'):
            index={'extrude_rsolid':1,'make_cylinder_rsolid':3,'make_cone_rsolid':4}[op]
            direction=next((q.value for q in n.keywords if q.arg in ('axis','direction')),None)
            if len(args)>index:direction=args[index]
            try:
                v=[0,0,1] if direction is None else ast.literal_eval(direction)
                if len(v)==3 and abs(v[axis])>0 and all(not v[i] for i in range(3) if i!=axis):
                    probe(args[2 if op=='extrude_rsolid' else 1])
            except Exception:pass
        if op in ('cut_rsolid','fillet_rsolid','chamfer_rsolid','translate_shape','shell_rsolid') and args:visit(args[0])
        elif op=='union_rsolid':
            for v in args:visit(v)
    visit(ast.Name(id=row['body']))
    if len(candidates)==1:return candidates.pop()
    # An extruded sectional profile can also be built from several explicit edges.
    matches=[p['id'] for p in design['parameters'] if p['id'] in row['geometry_inputs'] and
        re.search(r'thick|厚',p['id']+p['label'],re.I) and abs(p['value']-value)<1.e-6]
    return matches[0] if len(matches)==1 else str(round(value,6))

def plus(p,axis,delta):
    q=p.copy();q[axis]+=delta;return q

def centres(lo,hi,dims,pad):
    i,j=dims
    for uv in ((.5,.5),(.5,.27),(.5,.73),(.32,.5),(.68,.5)):
        c=lo.copy()
        for k,u in zip(dims,uv):c[k]+=u*(hi[k]-lo[k])
        if all(min(c[k]-lo[k],hi[k]-c[k])+lf.TOL>=pad for k in dims):yield [round(x,7) for x in c]

def candidates(patch,anchor,pad):
    _,axis,_,lo,hi,dims=patch
    used=set()
    # On rings and separate pads the centre of a face box can be in empty air.
    # Include the declared joint, then try its reflected positions on this plane.
    for c in centres(lo,hi,dims,pad):
        used.add(tuple(c))
        yield c
    for i in [None,*dims]:
        c=list(anchor)
        if abs(c[axis]-lo[axis])>lf.TOL:continue
        c[axis]=lo[axis]
        if i is not None:c[i]=lo[i]+hi[i]-c[i]
        if tuple(c) not in used and all(min(c[j]-lo[j],hi[j]-c[j])+lf.TOL>=pad for j in dims):
            used.add(tuple(c))
            yield c

def face_depth(faces,axis,dr,c):
    """Distances to candidate exit faces. A solid-probe and an approach test still have to pass."""
    return sorted({round((z-c[axis])*dr,6) for i,z,s,bb in faces if i==axis and s==dr and (z-c[axis])*dr>.05
                   and all(bb[k]-.001<=c[k]<=bb[k+3]+.001 for k in range(3) if k!=axis)})

def free(shape,zones):
    if not zones:return True
    bb=sp.bounds(shape)
    return not any(ac.overlaps(bb,b) and ac.common(shape,s)>lf.EPS for b,s in zones)

def available(item,components,occupied,protected):
    return free(item,protected) and free(item,[(b,s) for ids,b,s in occupied if ids&components])

def reserve(occupied,pair,*shapes):
    for solid in shapes:occupied.append((pair,sp.bounds(solid),solid))

def key(row,patch,bodies,occupied,protected):
    """Rectangular tongue entering a matching blind mortise. Leave material below and at both sides."""
    _,axis,sign,lo,hi,dims=patch
    i,j=dims
    width,span=hi[i]-lo[i],hi[j]-lo[j]
    if width<4 or span<6:return
    a,b=row['id'],row['parent']
    small=round(min(14.,width*.36),3)
    large=round(min(72.,span*.49,small*5),3)
    gap=round(min(.25,max(.08,small*.025)),3)
    for rev in (False,True):
        male,female=(b,a) if rev else (a,b)
        u=-sign if rev else sign
        for ratio in (1.35,.68,.38):
            length=round(small*ratio,3);wall=max(.45,small*.16)
            for c in centres(lo,hi,dims,small*.5+gap+wall):
                x=[0.,0.,0.];x[i]=small;x[j]=large
                v=tool_box(c,x,axis,u,-(.25+wall),length+.35+wall,gap+wall)
                if not available(v,{a,b},occupied,protected):continue
                if getattr(protected,'local',{}):
                    if lf.clashes_with_test(protected,male,'add',tool_box(c,x,axis,u,0,length,0)):continue
                    if lf.clashes_with_test(protected,female,'remove',tool_box(c,x,axis,u,0,length+.35,gap)):continue
                if not lf.filled(bodies[male],tool_box(c,x,axis,u,-(.25+wall),0,wall)):continue
                if not lf.filled(bodies[female],tool_box(c,x,axis,u,0,length+.35+wall,gap+wall)):continue
                reserve(occupied,{a,b},v)
                return dict(kind='key',a=a,b=b,axis=axis,sign=sign,reverse=rev,widths=x,length=length,gap=gap,
                            offsets=[[round(t-y,6) for t,y in zip(c,row['interface'])]])

def tool_box(c,widths,axis,u,start,stop,extra=0):
    lo=[x-s/2-extra for x,s in zip(c,widths)]
    hi=[x+s/2+extra for x,s in zip(c,widths)]
    lo[axis],hi[axis]=sorted([c[axis]+u*start,c[axis]+u*stop])
    return sp.region('keep_box','Z',lo+hi)

def needed(kind):
    return {'bolt':3,'flatbolt':3,'slot':4,'flat':1,'cap':1,'rivet':1}.get(kind,0)

def targets(kind,head,tail,width,span,gauge):
    if kind=='screw':return ['cap','flat']
    if kind:return [kind]
    if head is None:return []
    # Two short, accessible plates take a through fastener. A thick base takes a blind socket.
    if tail and max(head,tail)<=3.8*gauge:
        return ['bolt','flatbolt','cap','flat']
    return ['flat','cap'] if head<1.55*gauge else ['cap','flat']

def bolt_patterns(patch,others,anchor,count):
    """Offer the declared site and its mate on a ring or a second mounting pad."""
    _,axis,sign,lo,hi,(i,j)=patch
    if count==2 and abs(lo[axis]-anchor[axis])<lf.TOL and all(lo[k]<=anchor[k]<=hi[k] for k in (i,j)):
        plane=[q for q in others if q[1]==axis and q[2]==sign and abs(q[3][axis]-lo[axis])<lf.TOL]
        for k in (i,j):
            other=list(anchor)
            other[k]=min(q[3][k] for q in plane)+max(q[4][k] for q in plane)-anchor[k]
            if abs(other[k]-anchor[k])<lf.TOL:continue
            for q in plane:
                if all(q[3][v]<=other[v]<=q[4][v] for v in (i,j)):
                    yield [(patch,list(anchor)),(q,other)]
                    break
    for margin in (.25,.195,.31):
        pattern=[(.5,margin+t*(1-2*margin)/(count-1)) for t in range(count)]
        if count==4:pattern=[(u,v) for u in (margin,1-margin) for v in (margin,1-margin)]
        positions=[]
        for x,y in pattern:
            c=lo.copy();c[i]+=x*(hi[i]-lo[i]);c[j]+=y*(hi[j]-lo[j])
            positions.append((patch,c))
        yield positions

class FitAudit:
    """Record why actual candidate locations were rejected. Never infer failure from the bounding box alone."""
    def __init__(self,spec):
        self.request={k:v for k,v in spec.items() if not k.startswith('_')}
        self.blocks={};self.samples={};self.space={}
    def reject(self,reason,**facts):
        self.blocks[reason]=self.blocks.get(reason,0)+1
        if len(self.samples)<16 and reason not in self.samples:
            self.samples[reason]={k:round(v,4) if isinstance(v,float) else v for k,v in facts.items()}
        return False
    def result(self,patches):
        dims=[dict(axis=lf.AX[i],width=round(hi[k]-lo[k],4),length=round(hi[j]-lo[j],4)) for _,i,_,lo,hi,(k,j) in patches[:5]]
        if not dims:self.reject('没有可用的共面安装区')
        return dict(requested=self.request,capacity=self.space,contact_mm=dims,
                    rejected=[dict(reason=key,sites=n,example=self.samples.get(key)) for key,n in
                              sorted(self.blocks.items(),key=lambda item:-item[1])[:7]])

def repeated(design,row,rows,faces,bodies,occupied,protected,plan,spec):
    """A line or four corners. Validate the full pattern as a unit before reserving material."""
    a,b=row['id'],row['parent'];count=spec['count']
    if count not in (2,3,4):
        lf.fail(row,rows[b],'自动布置支持每处 1 至 4 颗。更多紧固件请明确孔位并单独建模。','hardware')
    patches=lf.patches(faces(a),faces(b),row['interface'])
    audit=FitAudit(spec)
    for patch in patches[:5]:
        _,axis,sign,lo,hi,(i,j)=patch
        width=hi[i]-lo[i]
        for gauge in fs.choices(spec,width):
            for pattern in bolt_patterns(patch,patches,row['interface'],count):
                work=list(occupied);cohort=[];clean=dict(spec,count=1,metric='M'+str(gauge),_auto_size=not spec.get('metric'))
                for site in pattern:
                    try:
                        item=locate(design,row,rows,faces,bodies,work,protected,plan+cohort,dict(clean,_site=site,_audit=audit))
                    except ac.Clash as err:
                        audit.reject('局部试装未通过',message=str(err)[:170]);break
                    if not item or item.get('kind') not in fs.HARDWARE:break
                    if cohort:
                        if any(item[k]!=cohort[0][k] for k in ('kind','axis','sign','reverse','head_wall','tail_wall','recess')):
                            audit.reject('同一组的孔向或支承厚度不一致');break
                    cohort.append(item)
                if len(cohort)==count:
                    occupied[:]=work
                    merged=dict(cohort[0],offsets=[p['offsets'][0] for p in cohort])
                    before=list(dict.fromkeys(k for item in cohort for k in item.get('install_before',[])))
                    if before:merged['install_before']=before
                    return merged
    fit=audit.result(patches)
    reason=fit['rejected'][0]['reason'] if fit['rejected'] else '未找到满足全部孔位的安装方向'
    lf.fail(row,rows[b],f'这里无法同时放下 {count} 颗紧固件。候选孔位中，{reason}。','hardware',hardware_fit=fit)

def locate(design,row,rows,faces,bodies,occupied,protected,plan,spec):
    a,b=row['id'],row['parent']
    pair={a,b}
    policy=design['interface_policy']
    if spec.get('count',1)>1 and spec.get('kind') not in ('pegs','key'):
        return repeated(design,row,rows,faces,bodies,occupied,protected,plan,spec)
    remaining=rulebook.MAX_PARTS-len(rows)-sum(needed(p.get('kind'))*len(p['offsets']) for p in plan)
    budget=rulebook.MAX_FEATURES-len(design['features'])-sum((2+needed(p.get('kind')))*(len(p['offsets']) if p.get('kind') in fs.HARDWARE else 1) for p in plan)
    if policy.get('exact_parts') or spec.get('integral'):remaining=0
    if budget<2:lf.fail(row,rows[b],'接头超出当前特征数量，请简化部件的建模步骤。')
    requested=spec.get('kind')
    forced=bool(requested or spec.get('metric'))
    site=spec.get('_site')
    audit=spec.get('_audit') or FitAudit(spec)
    if not audit.space:audit.space=dict(parts=remaining,features=budget)
    zones=[(sp.bounds(s),s) for s in bodies.values()]
    # Definitions are topologically ordered. A flush blind fixing on an
    # interior joint may be fitted before a later cover on the same assembly.
    # Never remove a parent, earlier part or unrelated obstruction for access.
    later=set()
    for k in list(rows)[list(rows).index(a)+1:]:
        if rows[k]['parent'] in pair or rows[k]['parent'] in later:later.add(k)
    deferred={}
    constrained={test['metric'] for test in design.get('checks',[])}
    def space(axis,dr,c,reach):
        if lf.AX[axis].lower() not in constrained:return True
        return max((box[axis+3 if dr>0 else axis]-c[axis])*dr for box,_ in zones)>=reach-.001
    @lru_cache(None)
    def depth(k,i,d,c):
        options=face_depth(faces(k),i,d,list(c))
        return options[0] if options else None
    @lru_cache(None)
    def clear(k,c,axis,dr,r,h,outer):
        # Probe access out to the edge of the assembly, including remote obstructions.
        solid=lf.rod(list(c),axis,dr,r,h)
        if not available(solid,pair,occupied,protected) or lf.clashes_with_test(protected,k,'remove',solid):
            return audit.reject('孔位进入已有连接或保护区域',part=k,axis=lf.AX[axis],center=c)
        if outer:
            end=max((box[axis+3 if dr>0 else axis]-c[axis])*dr for box,_ in zones)
            check=lf.rod(plus(list(c),axis,dr*(h+.002)),axis,dr,r-.12,max(.15,end-h+.02))
            if not free(check,zones):
                blocked=[idx for idx,zone in zip(bodies,zones) if not free(check,[zone])]
                if not (requested=='flat' and later and not spec.get('proud')):
                    return audit.reject('装入通道被其他材料挡住',part=k,blocked_by=blocked,axis=lf.AX[axis],sign=dr,center=c,radius=r,depth=h)
                if not blocked or not set(blocked)<=later:return False
                if not free(check,[(box,body) for _,box,body in occupied]):return False
                deferred[(k,c,axis,dr,r,h)]=blocked
        return lf.filled(bodies[k],solid) or audit.reject('安装区没有连续的支承材料',part=k,axis=lf.AX[axis],sign=dr,center=c,radius=r,depth=h)
    patches=lf.patches(faces(a),faces(b),row['interface'])[:6]
    if site:patches=[site[0]]
    if requested=='pegs':return lf.locate(row,faces(a),faces(b),bodies,occupied,protected)
    if spec.get('metric'):fs.decode(spec['metric'])
    for patch in patches:
        _,axis,sign,lo,hi,dims=patch
        width,span=[hi[k]-lo[k] for k in dims]
        if requested=='key' or (not forced and (span>=3.4*width or remaining<1) and width>=5.):
            result=key(row,patch,bodies,occupied,protected)
            if result:return result
        if requested=='key':continue
        if remaining<1:
            audit.reject('装配没有可增设的零件名额',remaining=remaining);continue
        # Prefer a short path and a central datum. A requested size is never shrunk to make it fit.
        for gauge in fs.choices(spec,width):
            r=fs.size(gauge,spec.get('fit','Normal'))
            wall=round(max(.6,gauge*.24),4)
            for c in ([site[1]] if site else candidates(patch,row['interface'],.8*gauge+wall)):
                paths=[]
                for rev in (False,True):
                    u=-sign if rev else sign
                    h,t=(b,a) if rev else (a,b)
                    ht=depth(h,axis,-u,tuple(c));tt=depth(t,axis,u,tuple(c))
                    if not ht or ht>10*gauge:
                        audit.reject('找不到可操作的平整外侧面' if not ht else '螺钉头一侧的材料过深',part=h,axis=lf.AX[axis],depth=ht,maximum=10*gauge,center=c);continue
                    paths.append((ht,rev,h,t,u,tt))
                for ht,rev,h,t,u,tt in sorted(paths):
                    # Wide sheet joints should not inherit a large diameter from the area alone.
                    if (not spec.get('metric') or spec.get('_auto_size')) and gauge>max(3,2*min(ht,tt or ht)):continue
                    options=targets(requested,ht,tt,width,span,gauge)
                    modes=[True] if spec.get('proud') else [False] if spec.get('flush') else [False,True]
                    for proud,kind in ((m,k) for m in modes for k in options):
                        count=needed(kind)
                        if not count or count>remaining or count+2>budget:
                            audit.reject('所需零件数或特征数超过余量',required_parts=count,available_parts=remaining,required_features=count+2,available_features=budget);continue
                        recess=fs.seats(kind,r,proud)
                        through=recess['through']
                        if proud:
                            if kind=='flat':continue
                            hr=gauge*.42 if kind=='rivet' else r['height']+(r['washer'] if kind=='slot' else 0)
                            tr=gauge*.42 if kind=='rivet' else r['nut']+r['washer']+r['pitch']
                            if recess['exposed'] and not space(axis,-u,c,ht+hr):continue
                            if through and (not tt or not space(axis,u,c,tt+tr)):continue
                        if through and (spec.get('one_side') or not tt or ht+tt>16*gauge):
                            audit.reject('穿透两侧所需长度过大' if tt and not spec.get('one_side') else '螺母端没有可用外侧面',head=h,tail=t,head_wall=ht,tail_wall=tt,maximum=16*gauge);continue
                        if ht<recess['seat']+wall or through and tt<recess['back']+wall:
                            audit.reject('孔座余厚不足',head=h,tail=t,head_wall=ht,tail_wall=tt,head_need=recess['seat']+wall,tail_need=recess['back']+wall);continue
                        if kind in ('flat','flatbolt') and ht<(r['sink']-gauge)/2+wall:continue
                        slot=round(gauge*.8,4) if kind=='slot' else 0
                        pad=round(recess['entrance']/2+wall+slot,5)
                        backpad=round(recess['exit']/2+wall,5)
                        available_edge=min(min(c[k]-lo[k],hi[k]-c[k]) for k in dims)
                        if available_edge<max(pad,backpad):
                            audit.reject('孔中心距边缘太近',available=available_edge,need=max(pad,backpad),center=c);continue
                        depth_mm=tt if through else min(1.45*gauge,(tt if tt else 1.e4)-1.25*r['pitch']-wall)
                        if depth_mm<(wall if through else .85*gauge):
                            audit.reject('安装深度不足',part=t,depth=depth_mm,minimum=wall if through else .85*gauge);continue
                        extra=0. if through else round(1.25*r['pitch'],5)
                        depth_mm=round(depth_mm,6)
                        tail_h=round(depth_mm+extra+(0 if through else wall),6)
                        if not clear(h,tuple(c),axis,-u,pad,ht,True):continue
                        if not clear(t,tuple(c),axis,u,backpad,tail_h,through):continue
                        reserve(occupied,pair,lf.rod(c,axis,-u,pad,ht),lf.rod(c,axis,u,backpad,tail_h))
                        before=deferred.get((h,tuple(c),axis,-u,pad,ht))
                        return dict(kind=kind,a=a,b=b,reverse=rev,axis=axis,sign=sign,
                            **(dict(install_before=before) if before else {}),
                            offsets=[[round(x-y,6) for x,y in zip(c,row['interface'])]],size=r,recess=recess,
                            head_wall=thickness_expr(design,rows[h],axis,ht),
                            tail_wall=thickness_expr(design,rows[t],axis,tt) if through else str(depth_mm),
                            pilot_extra=extra,slot=slot,slot_axis=dims[1],source='specified' if forced else 'geometry')
    if site:return
    if forced:
        name=fs.NAMES.get(requested,'连接')+' '+spec.get('metric','')
        why='限定的件数不允许另加紧固件。' if remaining<1 and requested not in ('pegs','key') else '需要有足够的孔边、板厚和装入空间。'
        if patches and requested in fs.HARDWARE and spec.get('metric'):
            radius=fs.decode(spec['metric'])
            r=fs.size(radius,spec.get('fit','Normal'))
            seat=fs.seats(requested,r)
            width=max(hi[dims[0]]-lo[dims[0]] for _,_,_,lo,hi,dims in patches)
            minimum=max(seat['entrance']+(1.6*radius if requested=='slot' else 0),seat['exit'])+2*max(.6,radius*.24)
            if minimum>width:why=f'接触面宽 {width:g} mm，按当前孔边留量需 {minimum:g} mm。'
        lf.fail(row,rows[b],name+' 放不下。'+why,'hardware',hardware_fit=audit.result(patches))
    for patch in patches:
        result=key(row,patch,bodies,occupied,protected)
        if result:return result
    return lf.locate(row,faces(a),faces(b),bodies,occupied,protected)

def replace_one(original,base,assembled,request,rules):
    """Re-plan just one pair in the original, uncut material. The subsequent full audit is authoritative."""
    from .joint_check import center
    from copy import deepcopy
    from geometry import demand
    pairs=deepcopy(original['joinery']['pairs'])
    index=next(i for i,p in enumerate(pairs) if p['a']==request['a'] and p['b']==request['b'])
    source=pairs[index];a=source['a'];b=source['b']
    rows={row['id']:row for row in assembled['rows']}
    child=dict(rows[a],parent=b)
    if source.get('anchor'):child['interface']=[q[2] for q in assembly.coordinates(source['anchor'],assembly.parameters(base))]
    bodies=assembled['bodies']
    other=pairs[:index]+pairs[index+1:]
    occupied=[]
    for p in other:
        pair={p['a'],p['b']}
        if not pair & {a,b}:continue
        axis=p['axis'];u=-p['sign'] if p.get('reverse') else p['sign']
        for off in p['offsets']:
            c=center(rows,dict(p,offsets=[off]),base)
            if p.get('hardware'):
                vals=assembly.parameters(base)
                ht=assembly.scalar(p['head_wall'],vals)[2];tt=assembly.scalar(p['tail_wall'],vals)[2]+p.get('pilot_extra',0)
                reserve(occupied,pair,lf.rod(c,axis,-u,p['recess']['entrance']/2+p.get('slot',0),ht),
                        lf.rod(c,axis,u,p['recess']['exit']/2,tt))
            elif p.get('kind')=='key':
                reserve(occupied,pair,tool_box(c,p['widths'],axis,u,-.25,p['length']+.35,p['gap']))
            else:reserve(occupied,pair,lf.rod(c,axis,u,p['radius']+p['gap'],p['length']+.35))
    protections=base['interface_policy'].get('selection',{})
    spec={k:v for k,v in protections.items() if k in ('integral','one_side','flush','proud')}
    spec.update({k:v for k,v in request.items() if k in ('kind','metric','fit','count') and v!='auto'})
    @lru_cache(None)
    def faces(k):return lf.planes(bodies[k])
    chosen=locate(base,child,rows,faces,bodies,occupied,lf.Zones(base,rules),other,spec)
    demand(chosen,'这里没有足够的接合面，请尝试其他位置。')
    for key in ('mirror_of','anchor'):
        if key in source:chosen[key]=source[key]
    pairs[index]=chosen
    return pairs
