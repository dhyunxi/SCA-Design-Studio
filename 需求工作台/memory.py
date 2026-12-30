"""Project-local references. Confirmations are explicit actions, never values inferred from a mesh."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime
import base64,hashlib,json,os,re,uuid
from geometry import demand
import criteria,commitments,requirement_state

def digest(blob):return hashlib.sha256(blob).hexdigest()
def token():return uuid.uuid4().hex
def stamp():return datetime.now().isoformat(timespec='seconds')
def keep(directory,blob):
    key=digest(blob);root=directory/'sources'
    root.mkdir(exist_ok=True)
    path=root/key
    if not path.exists():
        tmp=root/(token()+'.part')
        tmp.write_bytes(blob);os.replace(tmp,path)
    demand(digest(path.read_bytes())==key,'资料版本与记录不符。')
    return key
def attach(directory,request,attachment,image):
    if not (attachment or image):return None
    given=request.get('filename') or ('参考图.'+image[0] if image else '文字资料.txt')
    name=str(given).replace('\\','/').rsplit('/',1)[-1].strip()[:180]
    if image:
        raw=image[1];kind='image/'+image[0]
    elif request.get('original'):
        raw=base64.b64decode(request['original'],validate=True)
        demand(0<len(raw)<=12*1024**2,'资料最多 12 MB。')
        kind='document'
    else:raw=attachment.encode();kind='text'
    return dict(id=token(),name=name,sha=keep(directory,raw),type=kind,size=len(raw),
         text_sha=keep(directory,attachment.encode()) if attachment else '',at=stamp())
def all_turns(s):
    for record in s['history']:
        for t in record.get('requests',[]):yield record['number'],t
    for t in s['turns']:yield 0,t
def sources(s):
    result={v['id']:v for v in s.get('attachments',[])}
    for record in s.get('decisions',[]):
        ref=record.get('source_info')
        if ref:result.setdefault(ref['id'],ref)
    for n,t in all_turns(s):
        for item in t.get('files') or ([t['source']] if t.get('source') else []):
            result[item['id']]=dict(item,version=n,mode=t.get('mode'),status=t.get('outcome','recorded'),adopted=bool(t.get('adopted')))
    return list(result.values())[::-1]
def fetch(directory,s,key):
    item=next((o for o in sources(s) if o['id']==key),None)
    demand(item,'找不到当前设计的这份资料。')
    def blob(ref):
        demand(re.fullmatch('[0-9a-f]{64}',ref),'资料编号无效。')
        f=directory/'sources'/ref
        demand(f.is_file(),'找不到原始资料文件。')
        raw=f.read_bytes();demand(digest(raw)==ref,'资料内容与当时采用的版本不符。')
        return raw
    raw=blob(item['sha'])
    text=blob(item['text_sha']).decode('utf8') if item.get('text_sha') else ''
    return dict(name=item['name'],kind=item['type'],original=base64.b64encode(raw).decode('ascii'),text=text,sha=item['sha'],
                **{k:item[k] for k in ('source_id','source_revision','role','original_sha256') if k in item})

def active(s):
    current={}
    for e in s.get('decisions',[]):
        if e['kind']=='remove':current.pop(e['id'],None)
        else:current[e['id']]=e
    return list(current.values())
def design_view(design):
    from design_kit import joinery
    design=joinery.base_layout(design)
    # A suggested change that was never applied is not part of the next design brief.
    view=deepcopy({k:v for k,v in design.items() if k not in ('updates','strategies','base_parts','withdrawn_suggestions','fit_checks','interface_policy')})
    return requirement_state.sync(view)

def bind(s,key,prior):
    if not key:return None
    a=s.get('draft') or (s['history'][-1] if s['history'] else None)
    metric=commitments.subject({},key)
    if metric:return dict(metric,build=a.get('build') if a else None)
    if a:
        for field,kind in (('parameters','parameter'),('features','feature')):
            for x in a['design'][field]:
                if key==kind+'/'+x['id']:
                    return dict(key=key,subject=x['id'],label=x['label'],kind=kind,unit=x.get('unit',''),
                                build=a.get('build') or None,proposal=criteria.identity(a['design']['features']))
    if prior and prior.get('binding',{}).get('key')==key:return prior['binding']
    raise ValueError('当前版找不到对应的参数或特征。')

def event(s,b):
    current=active(s);key=b.get('key')
    prior=next((x for x in current if x['id']==key),None)
    if key:demand(prior,'这条决定已失效。')
    label=str(b.get('label','')).strip();text=str(b.get('text','')).strip()
    remove=b.get('remove') is True
    ref=b.get('source','')
    if remove:
        demand(prior,'当前没有这条决定。')
        label=prior['label'];text='';ref=''
    else:
        demand(0<len(label)<=55 and 0<len(text)<=550,'请填写条目名称和具体决定。')
        demand(all(c['label']!=label or c['id']==key for c in current),'有同名决定，请打开原记录修改。')
        demand(prior or len(current)<24,'已达到 24 条长期决定，请合并同类要求。')
        demand(not ref or any(a['id']==ref for a in sources(s)),'该资料不属于当前项目。')
    row=dict(id=key or token(),label=label,text=text,kind='remove' if remove else 'set',
        event=token(),previous=prior['event'] if prior else None,at=stamp(),
        version=len(s['history']),project=s['id'],source=ref)
    if not remove:
        attachment=bind(s,b.get('bind',(prior or {}).get('binding',{}).get('key')),prior)
        if attachment:row['binding']=attachment
        condition=commitments.choice(attachment,text,b.get('condition','auto'),prior)
        if condition:row['condition']=condition
        if prior and prior.get('replaces') and attachment and prior.get('binding',{}).get('key')==attachment['key']:
            row['replaces']=prior['replaces']
        datum=str(b.get('datum','')).strip()
        demand(len(datum)<=180,'图号、基准或摘录不超过 180 字。')
        if datum:row['datum']=datum
    if ref:
        row['source_info']=next(deepcopy(r) for r in sources(s) if r['id']==ref)
    return s.get('decisions',[])+[row]
def terms(s):
    s=str(s).lower()
    words=re.findall(r'[a-z_][a-z_0-9]+|\d+(?:\.\d+)?',s)
    for t in re.findall(r'[\u3400-\u9fff]+',s):
        words.extend(t[i:i+2] for i in range(len(t)-1))
    return set(words)-{'要求','这个','一个','就是','其他','修改','保持','当前','需要','改为'}
def relevant(s,query,active_ids):
    query=terms(query)
    if not query:return []
    candidate=[];seen=set()
    for n,t in reversed(list(all_turns(s))):
        if t.get('mode')=='diagnose' or t.get('outcome') in ('stopped','superseded','failed'):continue
        if t.get('mode')=='compare' and not t.get('adopted'):continue
        # A user's words are not a quote from their first attachment.
        sources_by_id={k['id']:k for k in t.get('files',[])}
        portions=[('request',t.get('request',''),{})]
        if t.get('parts'):
            portions.extend(('document',v['text'],sources_by_id.get(v['id'],{})) for v in t['parts'])
        elif t.get('document'):portions.append(('document',t.get('document',''),t.get('source') or {}))
        for field,message,source in portions:
            if not message or message=='手动改参':continue
            # Fixed-size overlapping excerpts allow retrieval from the end of an uploaded file.
            for i in range(0,len(message),400):
                block=message[i:i+480]
                if block in seen:continue
                seen.add(block)
                match=query & terms(block)
                usable=[v for v in match if not v.isnumeric()]
                if not usable:continue
                value=len(match)+2*int(source.get('id') in active_ids)+min(n,99)/1000
                candidate.append((value,dict(version=n,origin=field,source=source.get('name',''),
                    attachment=source.get('id',''),offset=i,excerpt=block,turn=t.get('id',''))))
        if len(seen)>1500:break
    return [v[1] for v in sorted(candidate,key=lambda v:-v[0])[:4]]
def context(s,draft,ctx,history=True):
    chosen=active(s)
    ctx['decisions']=[{k:item[k] for k in ('id','label','text','event','source','binding','datum','condition') if k in item} for item in chosen]
    ctx['retired_decisions']=[dict(id=r['id'],label=r['label']) for r in s.get('decisions',[]) if r['kind']=='remove'][-16:]
    ctx['history_context']=relevant(s,ctx['request'],{r['source'] for r in chosen if r.get('source')}) if history else []
    if s['history']:
        v=s['history'][-1]
        ctx['baseline']=dict(number=v['number'],build=v['build'])
        ctx['last_edits']=[e for t in v.get('requests',[]) if t.get('outcome')!='stopped' for e in t.get('edits',[])][-20:]
    if draft:ctx['candidate_status']=dict(purpose=draft.get('mode','revise'),built=bool(draft.get('build')),
                    build=draft.get('build') or None,saved=False,previous_stage=s['stage'])
    rows=[]
    for r in s['turns']:
        if r.get('outcome')=='stopped' and r.get('mode')=='compare':continue
        row={k:r[k] for k in ('id','edits','scope','selection','mode','outcome','adopted') if k in r}
        if r.get('outcome')=='stopped':
            row.pop('edits',None)
            row['interrupted_request']=r.get('request','')[:250]
            rows.append(row);continue
        for k in ('request','document'):
            if k in r:row[k]=r[k][:2000]
        if r.get('source'):row['source']=r['source']['id']
        rows.append(row)
    ctx['prior_turns']=rows[-5:] if history else []
    ctx['source_versions']=[{k:r[k] for k in ('name','id','type','version','source_id','source_revision','role') if k in r} for r in sources(s)
          if r.get('status') not in ('stopped','failed','reference') and (r.get('mode')!='compare' or r.get('adopted'))][:12] if history else []
    if not history:ctx.pop('last_edits',None)
    base=(draft or {}).get('design') or (s['history'][-1]['design'] if s['history'] else {})
    ctx['requirement_context']=requirement_state.context(dict(ctx,pending=base))
    return ctx
def record_input(ctx):
    return dict(model_context=criteria.identity(ctx),requested_mode=ctx['mode'],basis=[r['event'] for r in ctx['decisions']],
         excerpt_refs=[{k:r[k] for k in ('version','origin','source','attachment','offset','turn')} for r in ctx['history_context']],
         skills=ctx.get('methods',[]),planned=ctx.get('plan_requested',False),
         requirements=criteria.identity(requirement_state.context(ctx)))
def restore_value(s,req):
    demand(not s['draft'] and s['history'],'请先处理当前候选，再从历史借用数值。')
    v=next((v for v in s['history'] if v['number']==req.get('number') and v['build']==req.get('build')),None)
    demand(v,'未找到同一项目的指定版本及构建。')
    key=req.get('key')
    def find(row):
        found=[p for p in row['design']['parameters'] if p['id']==key]
        demand(len(found)==1,'两版需要有同名的独立参数。')
        return found[0]
    point=find(v);current=find(s['history'][-1])
    demand(point['unit']==current['unit'],'参数单位已变，无法直接借用。')
    return {key:point['value']}

def update_turns(s,job,outcome):
    rows=deepcopy(s['turns'])
    for t in rows:
        if t.get('job')==job and t.get('outcome')=='running':t['outcome']=outcome
    return rows
