"""Apply a verified local joint recipe to distinct SCA parts and create its hardware.
The choice of contact is made in the isolated geometry worker. This layer only composes
existing, whitelisted, parameterised SCA operations. No meshes and no hidden CAD geometry.
"""
from copy import deepcopy
from geometry import demand
import ast

def base_layout(design):
    """Offer the editable layout to the next turn, without double-drilling generated joins."""
    spec=design.get('joinery')
    if not spec:return design
    d=deepcopy(design)
    original=spec['bodies']
    if 'generated' in spec:
        names=set(spec['generated'])
        d['features']=[f for f in d['features'] if f['id'] not in names]
    else:d['features']=d['features'][:spec['before']]
    hardware=hardware_ids(design)
    d['components']=[c for c in d['components'] if c['id'] not in hardware]
    d['retained']=[k for k in d.get('retained',[]) if k not in hardware]
    for c in d['components']:c['body']=original[c['id']]
    d.pop('joinery')
    return d

def hardware_ids(d):
    return {k for p in d.get('joinery',{}).get('pairs',[]) for k in p.get('hardware',{}).values()}

def relative(expr,origin,delta):
    lhs=ast.parse(expr,mode='eval').body
    rhs=ast.parse(origin,mode='eval').body
    def number(node):
        return isinstance(node,ast.Constant) and type(node.value) in (int,float)
    if ast.dump(lhs)==ast.dump(rhs):return repr(round(delta,7))
    if number(lhs) and number(rhs):return repr(round(lhs.value-rhs.value+delta,7))
    if not number(rhs) or rhs.value:
        lhs=ast.BinOp(lhs,ast.Sub(),rhs)
    if abs(delta)>.00000001:
        lhs=ast.BinOp(lhs,ast.Add(),ast.Constant(round(delta,7)))
    return ast.unparse(lhs)

def apply(design,plan):
    if not plan:return design
    demand(not design.get('joinery'),'该装配已经配接，不能重复开孔。')
    d=deepcopy(design)
    parts={o['id']:o for o in d['components']}
    existing={s['id'] for s in d['features']+d['parameters']}
    plan=deepcopy(plan)
    d['joinery']=dict(before=len(d['features']),bodies={k:o['body'] for k,o in parts.items()},pairs=plan)
    for idx,item in enumerate(plan,1):
        a,b=item['a'],item['b']
        demand(a!=b and a in parts and b in parts and parts[a]['parent']==item.get('mirror_of',b),'接口两端已变化，请重新定位。')
        demand(not set(d.get('retained',[])).intersection([a,b]),'不能对已保留的实物自动开孔。')
        anchor=item.get('anchor') or parts[a]['contact'] or parts[a]['position']
        axis,sign=item['axis'],item['sign']
        male,female=(b,a) if item.get('reverse') else (a,b)
        if male==b:sign=-sign
        vector=tuple(sign if i==axis else 0 for i in range(3))
        key='fit_joint_'+str(idx)
        if item.get('kind') and item['kind']!='pegs':
            from .joint_tools import construct
            if len(item['offsets'])==1:construct(d,parts,existing,item,key,anchor,relative)
            else:
                # A repeated fixing is one user action but separate, named SCA solids.
                hardware={}
                for site,offset in enumerate(item['offsets']):
                    suffix='@'+str(site+1) if site else ''
                    ref=dict(item,offsets=[offset],hardware={})
                    construct(d,parts,existing,ref,key+('_p'+str(site+1) if site else ''),anchor,relative)
                    hardware.update({role+suffix:pid for role,pid in ref['hardware'].items()})
                item['hardware']=hardware
            continue
        for k,op,suffix in [(male,'union','peg'),(female,'cut','socket')]:
            c=parts[k]
            name=key+'_'+suffix
            while name in existing:name+='x'
            existing.add(name)
            socket=k==female
            length=round(item['length']+.25+(.35 if socket else 0),6)
            radius=round(item['radius']+(item['gap'] if socket else 0),6)
            rods=[]
            for offset in item['offsets']:
                pos=[relative(anchor[i],c['position'][i],offset[i]-.25*vector[i]) for i in range(3)]
                rods.append('scad.make_cylinder_rsolid('+str(radius)+','+str(length)+',('+','.join(pos)+'),'+str(vector)+')')
            expr='scad.'+op+'_rsolid('+c['body']+','+','.join(rods)+')'
            label=(parts[female]['label']+'配合孔') if socket else (parts[male]['label']+'定位圆榫')
            d['features'].append(dict(id=name,label=label[:85],expr=expr))
            c['body']=name
    d['joinery']['generated']=[f['id'] for f in d['features'][d['joinery']['before']:]]
    return d

def reuse(original,candidate):
    """A conversation sees the editable layout. Recreate the target's side of old pairs;
    bind_kept then replaces every protected body by the exact original geometry."""
    previous=original.get('joinery')
    if not previous or candidate.get('joinery'):return candidate
    present={p['id'] for p in candidate['components']}
    retained=candidate.get('retained',[])
    plan=[p for p in previous['pairs'] if {p['a'],p['b']}<=present]
    if not plan:return candidate
    fresh=apply(dict(candidate,retained=[]),plan)
    fresh['retained']=retained
    return fresh

def rebind(original,current,keys,renames):
    """After the compiler freezes selected parts, keep the original/raw map addressable."""
    prior=original.get('joinery')
    spec=current.get('joinery')
    if not (prior and spec):return
    for k in keys:
        if k not in prior['bodies']:continue
        spec['bodies'][k]=renames[prior['bodies'][k]]
    derived=set(prior.get('generated',[f['id'] for f in original['features'][prior['before']:]]))
    names=set(spec['generated'])|{new for old,new in renames.items() if old in derived}
    spec['generated']=[q['id'] for q in current['features'] if q['id'] in names]
    spec['before']=len(current['features'])-len(spec['generated'])

def change_request(d,request):
    """Validate a local what-if. The only input from the UI is an existing pair and an allowlisted choice."""
    from . import fasteners as fs
    demand(isinstance(request,dict),'请重新选择一个连接。')
    a,b=request.get('a'),request.get('b')
    pair=next((p for p in d.get('joinery',{}).get('pairs',[]) if (p['a'],p['b'])==(a,b)),None)
    demand(pair is not None,'当前模型上没有这个自动接头。')
    mode=d.get('interface_policy',{})
    demand(mode.get('auto') and not mode.get('locked') and not d.get('retained'),'原有部件或孔位受保护，不能自动改这个接头。')
    kind=request.get('kind')
    demand(kind in (*fs.HARDWARE,'pegs','key','auto'),'请选择当前支持的接头。')
    args=dict(a=a,b=b,kind=kind)
    if kind in fs.HARDWARE:
        if pair.get('hardware') and len(pair['offsets'])>1:args['count']=len(pair['offsets'])
        demand(not mode.get('exact_parts') and not mode.get('selection',{}).get('integral'),'原条件限制了件数或五金，不能另加紧固件。')
        metric=request.get('metric') or ''
        demand(metric in ['']+['M'+str(k) for k in fs.GAUGES],'请选择支持的螺钉直径。')
        if metric:args['metric']=metric
        fit=request.get('fit','Normal')
        demand(fit in ('Close','Normal','Loose'),'请选择过孔间隙。')
        args['fit']=fit
    labels={o['id']:o['label'] for o in d['components']}
    title=fs.NAMES.get(kind,'按空间选择')
    return args,labels[a]+'与'+labels[b]+' · 试换'+title+(' '+args['metric'] if args.get('metric') else '')

def changed(d,change,plan):
    """Persist the selected interface, without regenerating its neighbours."""
    from . import linkbook
    base=base_layout(d)
    policy=base['interface_policy']
    prior=[v for v in policy.get('manual',[]) if (v['a'],v['b'])!=(change['a'],change['b'])]
    policy.update(version=linkbook.INDEX['revision'],manual=prior+[change],selection=policy.get('selection',{}))
    return apply(base,plan)
