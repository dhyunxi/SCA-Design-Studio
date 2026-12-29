"""Read-only debugging tools for a validated SCA program. No path or shell argument from model input."""
import ast,json,math,re,tempfile
from pathlib import Path

def exception_text(exc):
    s=re.sub(r'(?i)(?:[a-z]:[/\\]|/users/|/home/|/tmp/)[^,;\n]*','[path]',str(exc))
    if 'What happened:' in s:
        s=s.split('What happened:',1)[-1]
    return type(exc).__name__+': '+' '.join(s.split())[:670]

def refs(f,valid):
    try:
        return list(dict.fromkeys(x.id for x in ast.walk(ast.parse(f['expr'].strip(),mode='eval'))
                                  if isinstance(x,ast.Name) and x.id in valid))
    except (SyntaxError,ValueError):return []

def source(d,ids):
    """Include the actual expression and its connections. Editing is through the canonical feature definition."""
    features={x['id']:x for x in d['features']}
    ps={x['id']:x['value'] for x in d['parameters']}
    parts={x['id']:x for x in d.get('components',[])}
    links={k:refs(v,features.keys()|ps.keys()) for k,v in features.items()}
    result=[]
    for name in ids[:5]:
        key=parts[name]['body'] if name in parts else name
        if key not in features:
            result.append(dict(id=name,value=ps.get(key),found=key in ps));continue
        f=features[key]
        result.append(dict(id=key,code=key+' = '+f['expr'],name=f['label'],inputs=links[key],
                           values={v:ps[v] for v in links[key] if v in ps},
                           consumers=[n for n,dep in links.items() if key in dep][:12],
                           parts=[k for k,p in parts.items() if p['body']==key]))
    return result

def rounded(values):
    return [round(float(x),5) for x in values]

def describe(shape,query):
    import solidproof as sp
    from OCP.TopAbs import TopAbs_EDGE
    top=dict(bounds=rounded(sp.bounds(shape)),mm3=round(sp.volume(shape),6))
    if query=='edges':
        from OCP.TopoDS import TopoDS
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        edges=[];known=set()
        for item in sp.children(shape,TopAbs_EDGE):
            e=TopoDS.Edge_s(item)
            if any(e.IsSame(v) for v in known):continue
            known.add(e)
            curve=BRepAdaptor_Curve(e)
            center=curve.Value(.5*(curve.FirstParameter()+curve.LastParameter())).Coord()
            edges.append(dict(type=curve.GetType().name.split('_')[-1],midpoint=rounded(center),bounds=rounded(sp.bounds(e))))
            if len(edges)>=40:break
        top['edges']=edges
        if len(edges)>=40:top['limited']=True
    if query in ('cylinders','fit'):
        import fit_geometry
        top['cylinders']=[dict(axis=s['axis'],center=rounded(s['center']),inside=s['inside'],
                                diameter=rounded([2*k for k in s['r']]),span=rounded([s['lo'],s['hi']]))
                           for s in fit_geometry.sections(shape)[:14]]
    return top

def pair(a,b,objects,extra=False):
    import assembly_check as ac,solidproof as sp
    x=objects[a];y=objects[b]
    box=ac.overlaps(sp.bounds(x),sp.bounds(y))
    data=dict(objects=[a,b],distance_mm=round(ac.clearance(x,y),6),intersection_mm3=0.)
    if box:
        solid=sp.boolean(ac.BRepAlgoAPI_Common,x,y)
        volume=sp.volume(solid)
        data['intersection_mm3']=round(volume,6)
        if volume>sp.EPS:data['intersection_bounds']=rounded(sp.bounds(solid))
    if extra:
        import fit_geometry as fg
        data['coaxial']=fg.coaxial({k:fg.sections(objects[k]) for k in (a,b)})[:8]
    return data

def gather(d,report,observed,assembled):
    """Evidence at failure, before another attempt. Never grants acceptance."""
    info=report.get('detail') or {};warn=(report.get('warnings') or [{}])[0]
    feature=info.get('feature') or warn.get('feature')
    by={f['id']:f for f in d['features']}
    proofs=[]
    if feature in by:
        inputs=[v for v in refs(by[feature],observed) if hasattr(observed[v],'wrapped')]
        src={k:observed[k].wrapped for k in inputs[:4]}
        proofs.append(dict(feature=feature,inputs_local={k:describe(v,'bounds') for k,v in src.items()}))
        if len(src)>1:
            for key in list(src)[1:3]:
                try:proofs.append(pair(inputs[0],key,src))
                except Exception:continue
    objs=assembled.get('bodies') or {}
    ids=[k for k in info.get('components',[]) if k in objs]
    if len(ids)>=2:
        proofs.append(dict(world={k:describe(objs[k],'fit') for k in ids[:2]}))
        proofs.append(pair(ids[0],ids[1],objs,True))
    if (report.get('actual') or info.get('code')=='collision') and objs:
        # Show which instance actually controls each external extreme.
        import solidproof as sp
        boxes={k:rounded(sp.bounds(v)) for k,v in objs.items()}
        proofs.append(dict(limits=[(axis,(max if i>=3 else min)((box[i],k) for k,box in boxes.items()))
                                   for i,axis in enumerate(('xmin','ymin','zmin','xmax','ymax','zmax'))]))
    return proofs

def run(d,queries):
    """Worker-only measured observations. Recompute just the selected feature branches with typed parameters."""
    import assembly,assembly_check as ac,preview_native
    rows={x['id']:x for x in assembly.layout(d)[0]} if d.get('components') else {}
    links=assembly.dependencies(d)[0]
    reports=[]
    for q in queries[:3]:
        op,ids=q['tool'],q['ids'][:5]
        world=op in ('fit','placement','travel')
        names={i:rows[i]['body'] if world and i in rows else i for i in ids}
        bad=[i for i,key in names.items() if key not in links or world and i not in rows]
        item=dict(tool=op,ids=ids,space='world' if world else 'local')
        reports.append(item)
        if not ids or bad:
            item.update(unknown=bad,available=list(rows if world else links)[:40]);continue
        branch=set().union(*(links[k] for k in names.values()))
        observed={};notices=[]
        try:
            preview_native.replay(d,notices,typed=True,observe=observed,branch=branch)
            item.update(replayed=len(observed),warnings=notices[:3])
        except Exception as exc:
            item.update(failed=getattr(exc,'problem',None) or exception_text(exc),replayed=len(observed))
        try:
            objects={}
            for i,key in names.items():
                obj=getattr(observed.get(key),'wrapped',None)
                if obj is not None:objects[i]=ac.move(obj,rows[i]['origin']) if world else obj
            item['measured']={k:describe(v,op) for k,v in objects.items()}
            if len(objects)>=2 and op in ('fit','overlap','travel'):
                a,b=list(objects)[:2]
                item['pair']=pair(a,b,objects,op=='fit')
                if op=='travel':
                    row=rows[a]
                    if row['axis']!='fixed':
                        vec=[0.]*3
                        vec['XYZ'.index(row['axis'][-1])]=row['travel']*(-1 if row['axis'].startswith('-') else 1)
                        item['samples']=[dict(fraction=f,**pair(a,b,{a:ac.move(objects[a],[v*f for v in vec]),b:objects[b]}))
                                         for f in (.25,.5,.75,1.)]
                    else:item['note']='首件没有直线行程。转动由完整装配检查处理。'
        except Exception as exc:item['measurement_error']=exception_text(exc)
    return reports

def request(d,items,watch):
    """Only submit whitelisted ids to the native worker. It never runs model-provided Python."""
    from design_kit import repair_book
    import execution,geometry
    measured=[];results=[]
    for item in items[:3]:
        op=item.get('tool');ids=list(dict.fromkeys(str(x)[:64] for x in item.get('ids',[])[:5]))
        if op=='manual':
            results.extend(repair_book.read(key,1200) for key in ids[:2])
        elif op=='source':results.append(dict(tool=op,selection=source(d,ids)))
        elif op in ('placement','fit','edges','cylinders','replay','overlap','travel'):
            measured.append(dict(tool=op,ids=ids))
    if measured:
        try:
            geometry.compile_design(d)
            with tempfile.TemporaryDirectory(prefix='sca_inspect_') as temp:
                job=dict(path=temp,rehearse=True,diagnose=measured,design=d,rules={},reuse='none')
                execution.runner.run(job,lambda stage:None,watch)
                results.extend(json.loads((Path(temp)/'prebuild.json').read_text(encoding='utf8')))
        except Exception as exc:
            results.append(dict(tool='replay',failure=exception_text(exc),action='先修正建模程序中无法编译的表达式或装配关系。'))
    return results
