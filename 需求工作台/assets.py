"""Project-owned references and allowlisted build files. No client-supplied paths."""
from pathlib import Path
import hashlib,base64,sys,subprocess,json,tempfile,threading,re,os
from collections import OrderedDict
import memory,execution,visual_input
from geometry import demand

MAX_FILES=6
MAX_BYTES=12*1024**2
MAX_CHARS=40000
_LOCK=threading.Lock()
_inspected=OrderedDict()
_workers=threading.BoundedSemaphore(2)

def _inspect(folder):
    from geometry import inspect_step
    report=inspect_step(folder/'reference.step',folder,{})
    volume=report['actual']['volume'];span=report['actual']
    profile=report.get('bores',{})
    metadata=dict(actual=span,solids=report['solids'],axes=profile.get('axes'),runs=profile.get('runs',[])[:16])
    demand((folder/'mesh.bin').stat().st_size<=40*1024**2,'网格太大，请使用简化的单个零件。')
    note='本机测量的 STEP 参考件。单位 mm。单个有效实体，以下是包围盒、体积和部分完整孔段。没有特征树，不可据此推定其余造型。\n'
    text=note+json.dumps(metadata,ensure_ascii=False,separators=(',',':'))
    (folder/'summary.json').write_text(json.dumps(dict(text=text,faces=report['faces']),ensure_ascii=False),encoding='utf8')

def reference(raw,with_mesh):
    demand(0<len(raw)<=MAX_BYTES,'STEP 文件限 12 MB。')
    demand(b'ISO-10303-21' in raw[:4096].upper(),'请选择 STEP 或 STP 实体文件。')
    key=memory.digest(raw)
    if not with_mesh:
        with _LOCK:
            if key in _inspected:return dict(text=_inspected[key],sha=key)
    demand(_workers.acquire(timeout=15),'参考件正在排队，稍后请重试。')
    try:
        with tempfile.TemporaryDirectory(prefix='sca_step_') as wd:
            folder=Path(wd)
            (folder/'reference.step').write_bytes(raw)
            script=Path(__file__).resolve()
            try:
                p=subprocess.run([sys.executable,'-B',str(script),'--step',str(folder)],cwd=script.parent,timeout=70,
                    env={**os.environ,'PYTHONUTF8':'1','PYTHONNOUSERSITE':'1'},creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                    stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:raise ValueError('读取 STEP 超时，请先简化模型。') from None
            demand(p.returncode==0 and (folder/'summary.json').exists(),'未读到单个可用实体，请使用有效的单件 STEP。')
            info=json.loads((folder/'summary.json').read_text('utf8'))
            with _LOCK:
                _inspected[key]=info['text']
                while len(_inspected)>24:_inspected.popitem(last=False)
            out=dict(text=info['text'],sha=key)
            if with_mesh:
                out['mesh']=dict(bytes=base64.b64encode((folder/'mesh.bin').read_bytes()).decode('ascii'),faces=info['faces'])
            return out
    finally:_workers.release()

def unpack(raw):
    demand(isinstance(raw,str) and 0<len(raw)<=MAX_BYTES*4//3+12,'资料内容为空或过大。')
    try:return base64.b64decode(raw,validate=True)
    except ValueError:raise ValueError('资料读取不完整，请重新添加。') from None

def gather(folder,state,b):
    """Split sources, preserving the exact document that each excerpt originated from."""
    rows=b.get('files',[])
    demand(isinstance(rows,list) and len(rows)<=MAX_FILES,'每次最多添加 6 份资料。')
    legacy=not rows
    if legacy and (b.get('image') or b.get('document')):rows=[b]
    total=letters=0;pending=[];images=[];seen=set()
    for v in rows:
        demand(isinstance(v,dict),'附件信息无效。')
        label=str(v.get('filename') or v.get('name') or '').replace('\\','/').split('/')[-1].strip()[:180]
        picture=v.get('image','');source=v.get('source')
        content=str(v.get('document',v.get('text','')) or '').strip()
        original=v.get('original','')
        previous=None;replacement=v.get('replaces');role=v.get('role')
        if source:
            obj=memory.fetch(folder,state,source);label=obj['name']
            previous=next(r for r in memory.sources(state) if r['id']==source)
            picture='';content=obj['text'];original=obj['original']
            if obj['kind'].startswith('image/'):picture='data:'+obj['kind']+';base64,'+original
        is_step=Path(label).suffix.lower() in ('.step','.stp')
        if picture:
            m=re.fullmatch(r'data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)',picture)
            demand(m,'图片支持 PNG、JPEG 或 WebP。')
            raw=unpack(m[2])
            demand(len(raw)<=6*1024**2,'单张图片不能超过 6 MB。')
            visual_input.image_info(m[1],raw)
            role=role or (previous or {}).get('role','unspecified')
            demand(isinstance(role,str) and role in visual_input.ROLES,'图片视图角色无效。')
            if replacement:
                demand(not source,'引用旧图与替换旧图不能同时指定。')
                previous=next((r for r in memory.sources(state) if r['id']==replacement),None)
                demand(previous and previous['type'].startswith('image/'),'未找到本项目要替换的原图。')
            elif not previous:
                previous=next((r for r in memory.sources(state) if r['name']==(label or '参考图.'+m[1])
                               and r['type'].startswith('image/') and r.get('role','unspecified')==role),None)
            images.append((m[1],raw));content=''
            label=label or '参考图.'+m[1];original=''
            image=images[-1]
        else:
            image=None
            raw=unpack(original) if original else content.encode()
            if is_step:
                with _LOCK:ready=_inspected.get(memory.digest(raw))
                demand(ready or source,'请先在本机读取这份 STEP 再发送。')
                content=ready or content
            demand(content,'没有读到可用的文字或图像。')
            label=label or '文字资料.txt'
        total+=len(raw);letters+=len(content)
        demand(total<=MAX_BYTES and letters<=MAX_CHARS,'附件合计最多 12 MB、4 万字。')
        sha=memory.digest(raw)
        demand(sha not in seen,'存在两份内容完全相同的资料，移除其中一份再提交。')
        seen.add(sha)
        pending.append((dict(filename=label,original=original),content,image,source,is_step,previous,role,replacement))
    refs=[];docs=[];chunks=[]
    for meta,content,image,source,is_step,previous,role,replacement in pending:
        ticket=memory.attach(folder,meta,content,image)
        if image:
            lineage=(previous or {}).get('source_id') or (previous or {}).get('id')
            newest=max((r.get('source_revision',1) for r in memory.sources(state)
                        if (r.get('source_id') or r['id'])==lineage),default=0)
            ticket=visual_input.ticket(ticket,previous,role,replacement,newest)
            ticket['image_info']=visual_input.image_info(*image)
        if source:ticket['origin']=source
        if is_step:ticket['type']='step'
        refs.append(ticket)
        if content:
            docs.append(dict(id=ticket['id'],text=content))
            chunks.append(content if len(pending)==1 else '【资料 '+str(len(refs))+' · '+ticket['name']+'】\n'+content)
    arg=images if len(images)>1 else images[0] if images else None
    return refs,docs,'\n\n'.join(chunks),arg

def brief(refs):
    return [{k:r[k] for k in ('id','name','type','sha','size','source_id','source_revision','role') if k in r} for r in refs]

def saved_asset(p,b):
    """Only allow downloads from the exact saved version; previews of current drafts cannot bypass saving."""
    import workflow
    saved=next((v for v in p.s['history'] if v['number']==b.get('number') and v['build']==b.get('build')),None)
    demand(saved,'未找到指定的保存版本。')
    folder=p.dir/saved['build'];workflow.verify_files(folder,saved)
    name=b.get('name')
    if name=='session.json':return json.dumps(workflow.review.receipt(p.s,saved),ensure_ascii=False,indent=2).encode('utf8')
    if name=='design.json':return json.dumps(saved['design'],indent=2,ensure_ascii=False).encode('utf8')
    if name=='evidence.json':
        record=dict(version=saved['number'],build=saved['build'],decisions=saved.get('decisions',[]),
             rules=saved.get('rules',{}),criteria=saved['report'].get('criteria'),pair=saved['report'].get('pair'),
             workflow=saved.get('trace',{}))
        return json.dumps(record,indent=2,ensure_ascii=False).encode('utf8')
    demand(name in ('model.py','model.scadpkg','model.step','verification.json'),'该文件未列入当前版本。')
    demand(execution.verified(folder,name,saved['hashes']),'文件已变更或该版本未保存此项。')
    return (folder/name).read_bytes()

if __name__=='__main__' and sys.argv[1:2]==['--step']:_inspect(Path(sys.argv[2]))
