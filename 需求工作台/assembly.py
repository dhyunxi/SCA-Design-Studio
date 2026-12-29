"""Named assembly occurrences over the ordinary whitelisted SCA feature graph.

The template layer is limited to writing SCA definitions, coordinates and
connectors. It has no product-specific paths or model-provided Python cells.
"""
import ast, hashlib, json
from copy import deepcopy
from pathlib import Path

from geometry import demand,parse,numeric,text,valid_id
from capabilities import SDK
import motion_contract as motion

from design_kit import rulebook
AXES=motion.DIRECTIONS
def parameters(d):
    return {p['id']:float(p['value']) for p in d['parameters']}
def scalar(expr,values):
    code,refs,x=parse(expr,set(values),values)
    x=numeric(x)
    demand(abs(x)<=100000,'装配位置或行程超过支持范围。')
    return code,refs,float(x)
def coordinates(seq,values):
    demand(isinstance(seq,list) and len(seq)==3,'装配位置要给出 X、Y、Z。')
    return [scalar(expr,values) for expr in seq]

def dependencies(d):
    params=parameters(d)
    deps={};owners={};all_ids=set(params)
    for f in d['features']:
        key=f['id']
        valid_id(key,all_ids)
        _,refs,_=parse(f['expr'],all_ids)
        deps[key]={key}.union(*(deps[n] for n in refs if n in deps))
        owners[key]=set(refs).intersection(params).union(*(owners[n] for n in refs if n in owners))
        all_ids.add(key)
    return deps,owners

def layout(d,graph=None):
    items=d.get('components') or []
    demand(not d.get('retained') or d.get('base_parts'),'没有找到要保留的原部件版本。')
    demand(2<=len(items)<=rulebook.MAX_PARTS,'每个装配需要 2 到 24 个独立零件。单体直接按零件建模。')
    values=parameters(d);deps,owners=dependencies(d)
    by_id={};defs={};parts=[];used=set();referenced=set()
    for i,o in enumerate(items):
        key=text(o['id'],56);valid_id(key,set(by_id))
        pid=text(o['body'],56)
        demand(pid in deps,key+' 没有对应的实体特征 '+pid+'。')
        parent=o['parent'].strip()
        demand((not parent and i==0) or (parent and parent in by_id),key+' 需要引用前面已经放好的零件，首件留空。')
        pos=coordinates(o['position'],values)
        refs={k for x in pos for k in x[1]}
        axis=o.get('axis','fixed')
        distance,travel_refs,travel=scalar(o.get('travel','0'),values)
        rotation=motion.validate(o,i==0,travel)
        label=text(o['label'],84)
        spec=defs.setdefault(pid,dict(key='unit'+str(len(defs)),body=pid,label=label,
                features=deps[pid],geom=set(owners[pid]),params=set(owners[pid]),ports=[]))
        anchor=coordinates(o.get('contact') or o['position'],values)
        contacts={k for x in anchor for k in x[1]}
        row=dict(id=key,label=label,body=pid,definition=spec['key'],parent=parent,
            formula=[x[0] for x in pos],origin=[x[2] for x in pos],
            interface=[x[2] for x in anchor],axis=axis,travel=travel,rotation_axis=rotation,
            meaning=str(o.get('joint',''))[:144],inputs=sorted(owners[pid]|refs),geometry_inputs=sorted(owners[pid]))
        if i:
            owner=by_id[parent]
            # Each port is expressed in part-local coordinates. The two definitions share
            # the declared contact datum, not two unrelated absolute transforms.
            for idx,target in enumerate([owner,row]):
                connector='j'+str(i)+('a' if idx==0 else 'b')
                formula=[]
                for xyz,q in zip(target['formula'],anchor):
                    term,include,_=scalar('('+q[0]+')-('+xyz+')',values)
                    formula.append(term)
                    defs[target['body']]['params'].update(include)
                defs[target['body']]['ports'].append((connector,formula,rotation if rotation!='none' else axis))
        by_id[key]=row;parts.append(row)
        used|=owners[pid]|refs|contacts|set(travel_refs)
        referenced|=deps[pid]
    unused=set(deps)-referenced
    demand(not unused,'这些建模结果没有用到任何部件上，请核对切除和连接对象。'+'、'.join(sorted(unused)[:4]))
    if graph is not None:
        graph['unused']=sorted(set(values)-used)
        graph['components']=parts
    return parts,defs

def dimension_roles(d):
    """Shape and placement inputs move visible material. Datum/travel-only inputs do not."""
    if not d.get('components'):
        if not d.get('features') or d.get('questions'):return [],set()
        _,owners=dependencies(d)
        return [],set(parameters(d))-owners[d['features'][-1]['id']]
    rows=layout(d)[0]
    active=set().union(*(set(row['inputs']) for row in rows))
    return rows,set(parameters(d))-active

def guard_edits(d,edits):
    if not edits:return
    _,read_only=dimension_roles(d)
    for p in d['parameters']:
        k=p['id']
        if k in read_only and edits.get(k,p['value'])!=p['value']:
            raise ValueError(p['label']+' 在这版只用作参考，调整它不会改变实体。请说明要改哪个部件。')

def triplet(values):
    return '('+', '.join('float('+v+')' for v in values)+')'

def sources(d,graph=None):
    """Build separate parametric parts and a master file driving every occurrence."""
    import geometry
    parts,defs=layout(d,graph)
    values=parameters(d)
    children={}
    base=dict(d)
    for k in ('components','retained','base_parts'):base.pop(k,None)
    # Parent variable cells are compiled through the same typed validator as a single part.
    original,_=geometry.compile_design(base)
    head=original.split('# ---- feature:',1)[0].rsplit('@app.cell',1)[0]
    head=head.replace('# id = "studio-part"','# id = "workspace-layout"').replace('["simplecadapi"]','["simplecadapi=='+SDK+'"]')
    ids=[];args=set()
    for name,spec in defs.items():
        key=spec['key']
        pars=[p for p in d['parameters'] if p['id'] in spec['params']]
        child=dict(title=spec['label'],questions=[],parameters=pars,
                   features=[row for row in d['features'] if row['id'] in spec['features']],
                   checks=[],probes=[])
        body,_=geometry.compile_design(child,_leaf=True)
        leaf=body.rsplit('@app.cell',1)[0].replace('# id = "studio-part"','# id = "'+key+'"')
        leaf=leaf.replace('["simplecadapi"]','["simplecadapi=='+SDK+'"]')
        port_vars=sorted(set(k for _,v,_direction in spec['ports'] for expr in v for k in parse(expr,set(values),values)[1]))
        lines=[leaf,'@app.cell','def _('+', '.join([name]+port_vars)+'):',
                '    _p = scad.make_part_rpart('+repr(key)+', '+name+', '+repr(spec['label'])+')']
        for connector,coordinates_,direction in spec['ports']:
            lines.append('    _p = scad.add_connector_rpart(_p, scad.make_placement_connector_rconnector('+
                         repr(connector)+', scad.make_placement_rplacement('+triplet(coordinates_)+motion.connector_axis(direction)+')))')
        lines+=['    product_item = _p','    return (product_item,)','','if __name__ == "__main__":','    app.run()','']
        children[key+'.py']='\n'.join(lines)
        args.update(spec['params'])
        ids.append(key)
    root=parts[0]
    for term in root['formula']:args.update(parse(term,set(values),values)[1])
    # Include the digests in the parent so a change in a child cannot hit a previous geometry cache.
    result=[head]+['# '+fn+' '+hashlib.sha256(b.encode('utf8')).hexdigest() for fn,b in sorted(children.items())]
    result+=['','@app.cell','def _('+', '.join(sorted(args))+'):']
    for spec in defs.values():
        keys=sorted(spec['params'])
        overrides=''.join(', '+x+'=float('+x+')' for x in keys)
        key=spec['key']
        result.append("    _"+key+" = scad.use('"+key+".py'"+overrides+")")
    result+=['    _a = scad.make_assembly_rassembly("workspace-layout")',
             '    _ref = scad.identity_placement_rplacement()']
    for i,s in enumerate(parts):
        place='_ref' if i else 'scad.make_placement_rplacement('+triplet(s['formula'])+')'
        result.append('    _a = scad.add_component_rassembly(_a, _'+s['definition']+', '+repr(s['id'])+', '+place+')')
    result.append('    _a = scad.ground_component_rassembly(_a, '+repr(root['id'])+')')
    for i,s in enumerate(parts[1:],1):
        kind,drive='fixed',''
        if s['rotation_axis']!='none':kind,drive='revolute',', drive_angle_degrees=0.0'
        elif s['axis']!='fixed':kind,drive='prismatic',', drive_distance=0.0'
        result.append("    _a = scad.add_"+kind+"_constraint_rassembly(_a, 'join"+str(i)+
            "', scad.make_connector_ref_rconnectorref("+repr(s['parent'])+", 'j"+str(i)+"a'), "+
            "scad.make_connector_ref_rconnectorref("+repr(s['id'])+", 'j"+str(i)+"b')"+drive+")")
    result+=['    product_item = scad.solve_assembly_constraints_rassembly(_a)','    return (product_item,)','','if __name__ == "__main__":','    app.run()','']
    return '\n'.join(result),children

def write_children(d,folder,src):
    body,files=sources(d)
    demand(body==src,'装配项目与当前设计不一致。')
    for key,code in files.items():(folder/key).write_bytes(code.encode('utf8'))
    return sorted(files)

def revision(d):
    """Strip everything except executable geometry for comparing retained parts."""
    return {k:deepcopy(d[k]) for k in ('title','parameters','features','checks','components','questions') if k in d}

def selection_scope(design,face):
    """Only resolved STEP occurrences can authorize a one-component edit."""
    key=face.get('component')
    from design_kit import joinery
    hardware=joinery.hardware_ids(design)
    demand(key not in hardware,'这是自动生成的紧固件。要更换规格，请选择它连接的部件，说明要换哪一处。')
    items={o['id']:o['label'] for o in design.get('components',[]) if o['id'] not in hardware}
    demand(key in items and len(items)>1,'请选择当前装配中要修改的零件。')
    return dict(target=key,label=items[key],keep=[k for k in items if k!=key])

def bind_kept(candidate,context,selected_source=None):
    """Retained instances get immutable source geometry, not a promise in the chat text.

    Copy the dependency closure of the previous definition using its own values.
    Reconnecting a new part must not edit an existing part as a side effect. The
    check compares material in world coordinates again after solving and STEP export.
    """
    from design_kit import joinery
    scope=context.get('component_scope')
    keys=list(dict.fromkeys(candidate.get('retained',[])))
    if scope:
        expected={scope['target'],*scope['keep']}
        ids=[o['id'] for o in candidate.get('components',[]) if o['id'] not in joinery.hardware_ids(candidate)]
        demand(set(ids)==expected and len(ids)==len(expected),
               '已选择只改「'+scope['label']+'」。这版增加、遗漏或改名了零件，已保留原装配。')
        demand(selected_source and {o['id'] for o in selected_source.get('components',[]) if o['id'] not in joinery.hardware_ids(selected_source)}==expected,
               '所选零件的原装配已经变化，请重新选择。')
        keys=list(scope['keep'])
    if not keys:return candidate
    original=selected_source or next((context.get(name) for name in ('pending','proposal_before_question','confirmed')
                   if (context.get(name) or {}).get('components')),None)
    demand(original and candidate.get('components'),'保留件缺少可以核对的原始装配，不能把此次估值当成原件。')
    base=revision(original)
    original_rows={r['id']:r for r in layout(base)[0]}
    d=joinery.reuse(original,deepcopy(candidate))
    new_rows={r['id']:r for r in d['components']}
    demand(set(keys)<=set(original_rows)&set(new_rows),'需要保留的部件与当前装配没有唯一对应关系。')
    deps,_=dependencies(base)
    values=parameters(base)
    names={x['id'] for x in d['parameters']+d['features']}
    renames={}
    copies=[]
    class Snapshot(ast.NodeTransformer):
        def visit_Name(self,node):
            if node.id in values:return ast.Constant(value=values[node.id])
            if node.id in renames:return ast.Name(id=renames[node.id],ctx=ast.Load())
            return node
    wanted=set().union(*(deps[original_rows[k]['body']] for k in keys))
    number=0
    for step in base['features']:
        if step['id'] not in wanted:continue
        while 'fixed_part_'+str(number) in names:number+=1
        alias='fixed_part_'+str(number);names.add(alias)
        expr=Snapshot().visit(ast.parse(step['expr'].strip(),mode='eval'))
        copies.append(dict(id=alias,label=step['label'],expr=ast.unparse(ast.fix_missing_locations(expr))))
        renames[step['id']]=alias
    for key in keys:
        prev=original_rows[key]
        row=new_rows[key]
        if scope:
            row.update(label=prev['label'],parent=prev['parent'],joint=prev['meaning'],axis=prev['axis'],rotation_axis=prev['rotation_axis'],
                       travel=str(prev['travel']),contact=[str(x) for x in prev['interface']] if prev['parent'] else [])
        row.update(body=renames[prev['body']],position=[str(x) for x in prev['origin']])
    d['features']=copies+d['features']
    deps,_=dependencies(d)
    wanted=set()
    for c in d['components']:
        demand(c['body'] in deps,'缺少 '+str(c['label'])+' 的最终几何。')
        wanted.update(deps[c['body']])
    d['features']=[f for f in d['features'] if f['id'] in wanted]
    joinery.rebind(original,d,keys,renames)
    d.update(retained=keys,base_parts=base)
    return d
