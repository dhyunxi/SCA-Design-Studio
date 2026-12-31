"""Project-scoped reuse of generated part definitions from verified product packages."""
from contextlib import contextmanager
import hashlib,json,platform,shutil,sys
from importlib.metadata import version
from pathlib import Path

REV=1

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def environment():
    app=Path(__file__).resolve().parents[1]
    return dict(revision=REV,sdk=version('simplecadapi'),ocp=version('cadquery-ocp-novtk'),
                python=platform.python_version(),platform=sys.platform,machine=platform.machine(),
                generator={name:digest(app/name) for name in ('assembly.py','geometry.py','motion_contract.py')})

def signature(source,inputs,env):
    payload=dict(source_sha256=hashlib.sha256(source).hexdigest(),inputs=inputs,environment=env)
    payload['key']=hashlib.sha256(json.dumps(payload,sort_keys=True,allow_nan=False).encode()).hexdigest()
    return payload

def changes(old,new):
    return [name+'_changed' for name in ('environment','source_sha256','inputs') if old.get(name)!=new[name]]

def plan(design,folder,references=(),force=False):
    import assembly
    folder=Path(folder)
    _,definitions=assembly.layout(design)
    values=assembly.parameters(design);env=environment()
    entries=[]
    candidates=[]
    for old,meta in references:
        old=Path(old);hashes=meta.get('hashes',{})
        if meta.get('sdk')!=env['sdk']:continue
        if any(not (old/name).is_file() or digest(old/name)!=hashes.get(name)
               for name in ('model.scadpkg','verification.json')):continue
        previous=json.loads((old/'verification.json').read_text('utf-8'))
        for item in previous.get('execution',{}).get('part_cache',{}).get('entries',[]):
            candidates.append((old,hashes,item))
    copied={}
    for body,spec in definitions.items():
        filename=spec['key']+'.py'
        current=signature((folder/filename).read_bytes(),{k:values[k] for k in sorted(spec['params'])},env)
        entry=dict(body=body,definition=spec['key'],file=filename,**current,
                   reason='forced_rebuild' if force else 'no_verified_definition',invalidations=[])
        if not force:
            for old,hashes,prior in candidates:
                if prior.get('body')!=body or prior.get('definition')!=spec['key']:continue
                invalid=changes(prior,current)
                if prior.get('key')!=current['key'] or invalid:
                    entry['invalidations'].append(dict(build=old.name,reasons=invalid or ['key_changed']))
                    continue
                sha=hashes['model.scadpkg']
                if sha not in copied:
                    destination=folder/'.part-inputs'/(sha+'.scadpkg')
                    destination.parent.mkdir(exist_ok=True)
                    shutil.copyfile(old/'model.scadpkg',destination)
                    if digest(destination)!=sha:raise ValueError('部件缓存引用在复制时变化，已停止。')
                    copied[sha]=str(destination.resolve())
                entry.update(package=copied[sha],package_sha256=sha,from_build=old.name,reason='verified_definition')
                break
        entries.append(entry)
    return dict(revision=REV,entries=entries)

def public_entries(plan,status):
    return [{**{k:v for k,v in row.items() if k not in ('package','package_sha256')},'action':status}
            for row in plan['entries']]

@contextmanager
def use_definitions(folder,plan):
    """Only intercept the known generated children during this serial worker job."""
    import simplecadapi as scad
    from simplecadapi.runtime import run_notebook
    from simplecadapi.artifacts.assembly_io import attached_definition,materialize_definition
    folder=Path(folder).resolve()
    entries={row['file']:row for row in plan['entries']}
    original=scad.use;events=[];products={};packages={}
    def use(path,/,*,id=None,**overrides):
        target=Path(path).resolve()
        row=entries.get(target.name)
        if target.parent!=folder or row is None or id is not None:
            raise ValueError('部件复用只接受本次生成的独立件。')
        if overrides!=row['inputs'] or digest(target)!=row['source_sha256']:
            raise ValueError('部件参数或源码与缓存计划不同。')
        if row['definition'] in products:return products[row['definition']]
        if row.get('package'):
            cache=Path(row['package'])
            if digest(cache)!=row['package_sha256']:raise ValueError('部件缓存包摘要变化。')
            if str(cache) not in packages:packages[str(cache)]=scad.read_product_package(cache)
            package=packages[str(cache)]
            if package.objects.get('blobs/'+row['source_sha256'])!=target.read_bytes():
                raise ValueError('部件缓存包缺少对应源码。')
            definition=package.root_definition.resolved_definitions[row['definition']]
            product=materialize_definition(definition)
            action='reused_definition'
        else:
            child=run_notebook(target,overrides=overrides,cache=False)
            product=child.product
            if product is None or attached_definition(product) is None:
                raise ValueError('独立件没有完整构建结果。')
            action='rebuilt_definition'
        products[row['definition']]=product
        events.append({**{k:v for k,v in row.items() if k not in ('package','package_sha256')},'action':action})
        return product
    scad.use=use
    try:yield events
    finally:scad.use=original
