"""Read-only preview on validated design data. Nothing returned here is a save token."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import ast
import atexit
import base64
import json
import math
import threading
import re

import partmap
import criteria
import commitments
import geometry
import execution
from geometry import demand

# Preview requests never enter the formal build queue or its geometry reuse directory.
runner=execution.Runner()
atexit.register(runner.close)
_queue=threading.Lock()
_gate=threading.Lock()
_latest={}


def count(p):
    return p['unit'] in ('个','件','处') or p['id'].endswith('count')


def span(p,limits):
    v=p['value']
    if count(p):
        low=max(1,v-max(3,round(v*.4)));high=min(150,v+max(3,round(v*.4)))
        step=1
    else:
        mag=abs(v) or (10 if p['unit'] in ('°','度','deg') else 1)
        scale=10**math.floor(math.log10(mag))
        step=scale/100 if scale>=10 else scale/500
        diff=max(step*10,math.ceil(mag*.3/step)*step)
        low,high=v-diff,v+diff
    source='按原值试调'
    suggestion=p.get('trial_range')
    if (isinstance(suggestion,list) and len(suggestion)==3 and all(type(x) in (int,float) and abs(x)<=1e5 for x in suggestion)
            and suggestion[0]<=v<=suggestion[1] and 0<suggestion[2]<=suggestion[1]-suggestion[0]
            and (not count(p) or all(int(n)==n for n in suggestion))):
        low,high,step=suggestion;source='模型建议'
    rule=limits.get(p['id'])
    if rule:
        low,high=rule['min'],rule['max'];source='指定范围'
        if high>low and not count(p):step=min(step,(high-low)/100)
    low=max(1 if count(p) else -1e5,low);high=min(150 if count(p) else 1e5,high)
    step=max(1 if count(p) else 1e-7,step)
    return dict(lo=round(low,8),hi=round(high,8),step=round(step,8),source=source)


def controls(d,rules):
    """Prefer live part labels. Derive small groups for projects without that annotation."""
    params=d.get('parameters',[])
    references=set();rows=[]
    if d.get('features') and not d.get('questions'):
        import assembly
        try:rows,references=assembly.dimension_roles(d)
        except (KeyError,ValueError,TypeError,ArithmeticError,SyntaxError):pass
        params=[p for p in params if p['id'] not in references]
    clusters={}
    pairs={}
    for f in d.get('features',[]):
        tokens=set(re.findall('[A-Za-z][A-Za-z_0-9]*',f['expr']))
        for p in params:
            if p['id'] in tokens:pairs.setdefault(p['id'],f['label'])
    legacy=not any(p.get('area') for p in params)
    for i,p in enumerate(params):
        label=p['label'];name=str(p.get('area','')).strip()[:24]
        if not name:
            repeated=next((label[:n] for n in (2,3,4) if len(label)>n and
                           any(q is not p and q['label'].startswith(label[:n]) for q in params)),None)
            name='主要尺寸' if len(params)<=4 or legacy and len(params)>7 and i<3 else repeated or pairs.get(p['id'],'其他尺寸')[:12]
        clusters.setdefault(name,[]).append(p['id'])
    buckets=[];remaining=[]
    for name,ids in clusters.items():
        if len(ids)==1 and len(clusters)>4 and not any(p.get('area')==name for p in params):remaining+=ids;continue
        buckets.append((name,ids))
    if remaining:buckets.append(('其他尺寸' if buckets else '设计尺寸',remaining))
    areas=[]
    for name,ids in buckets:
        for i in range(0,len(ids),4):
            areas.append(dict(label=name+(' '+str(i//4+1) if len(ids)>4 else ''),ids=ids[i:i+4]))
    order={p['id']:i for i,p in enumerate(params)}
    areas.sort(key=lambda group:min(order[k] for k in group['ids']))
    if rows:
        from design_kit import joinery
        hardware=joinery.hardware_ids(d)
        rows=[p for p in rows if p['id'] not in hardware]
        # The same id on two instances is one shared edit. Actual face ids come from SCA.
        order={p['id']:i for i,p in enumerate(params)}
        owners={k:[r['id'] for r in rows if k in r['inputs']] for k in order}
        general=[p['id'] for p in params if p['id'] in [t.get('target') for t in d.get('checks',[])] or
                 p.get('area','') in ('整体','整体尺寸','总体','外形','外形尺寸')]
        parts=[dict(label='整体',ids=list(dict.fromkeys([*general,*order]))[:3],features=[])]
        names={'整体'}
        for row in rows:
            tag=row['label']
            if tag in names:tag+=' · '+row['id']
            names.add(tag)
            # The current part's dimensions should come before assembly-wide inputs.
            # A left/right pair can share every dimension and still have local controls.
            def priority(key):
                p=params[order[key]]
                area=str(p.get('area') or '').strip().casefold()
                label=tag.casefold()
                local=bool(area and len(area)>1 and area in label)
                direct=key in row['geometry_inputs']
                family=row['id'].casefold().split('_')
                specific=key.split('_',1)[0].casefold() in family
                return (not local,not direct,not specific,key in general,len(owners[key]),order[key])
            keys=sorted(row['inputs'],key=priority)
            parts.append(dict(label=tag,ids=keys,features=[row['body']],component=row['id'],
                              retained=row['id'] in d.get('retained',[])))
    else:parts=partmap.parts(dict(d,parameters=params))
    return dict(areas=areas,parts=parts,reference_only=sorted(references),spans={p['id']:span(p,rules.get('limits',{})) for p in params})


def with_edits(d,edits,locks):
    d=deepcopy(d)
    ids={p['id'] for p in d['parameters']}
    demand(isinstance(edits,dict) and set(edits)<=ids,'试稿参数与当前提案不一致。')
    if edits:
        import assembly
        assembly.guard_edits(d,edits)
    for p in d['parameters']:
        k=p['id']
        if k not in edits:continue
        v=geometry.numeric(edits[k])
        demand(abs(v)<=1e5,'参数绝对值最大为 100000。')
        demand(k not in locks or v==locks[k],'已锁定的参数要先解除锁定，才可调整。')
        demand(not count(p) or 1<=v<=150 and int(v)==v,'数量须为 1 到 150 之间的整数。')
        p['value']=v
    return d


def formulas(d,rules,locks):
    params=criteria.parameters(d);dims={};deps={}
    for field in d['checks']:
        try:
            _,names,v=geometry.parse(field['target'],set(params),params)
            dims[field['metric']]=geometry.numeric(v);deps[field['metric']]=names
        except (SyntaxError,TypeError,ArithmeticError,ValueError):pass
    findings=criteria.required(d,rules)
    for f in findings['rows']:
        if f.get('kind')=='obligation' and f['state']=='pending':
            metric=f['key'].split('/')[1]
            if metric in dims:
                r=next(x for x in rules['obligations'] if x['id']==f['id'])
                outcome=commitments.result(r,d,dims);outcome['parameters']=deps[metric]
                outcome['message']=outcome['message'].replace('整件实测','公式预计')
                f.update(outcome)
    for k,limit in rules.get('limits',{}).items():
        if k in params and not limit['min']<=params[k]<=limit['max']:
            findings['rows'].insert(0,dict(state='fail',kind='range',label=limit['label'],parameters=[k],
               message=f"超出允许范围 {limit['min']:g}–{limit['max']:g} {limit['unit']}"))
    for k,v in locks.items():
        if params.get(k)!=v:findings['rows'].insert(0,dict(state='fail',label=k,parameters=[k],message='与锁定值不符'))
    issues=[f for f in findings['rows'] if f.get('state') in ('fail','unknown') and
            (not f.get('option') or not findings.get('matched') and 'pending' not in findings.get('options',{}).values())]
    return dict(metrics=dims,rows=findings['rows'],issues=issues)


def forecast(original,d,rules,locks,focus):
    params={p['id']:p for p in d['parameters']}
    baseline={p['id']:p for p in original['parameters']}
    result=formulas(d,rules,locks)
    result['prior_issues']=formulas(original,rules,locks)['issues']
    result['options']=[]
    if focus not in params or focus in locks:return result
    cur=params[focus];limits=rules.get('limits',{})
    def attempt(k,v):
        try:
            x=with_edits(d,{k:v},locks)
            return formulas(x,rules,locks)
        except ValueError:return None
    def add(k,v,info):
        if not info or abs(v-params[k]['value'])<1e-9 or any(opt['key']==k and opt['value']==v for opt in result['options']):return
        result['options'].append(dict(key=k,value=v,metrics=info['metrics'],issues=info['issues'][:1],
                     rows=[t for t in info['rows'] if k in t.get('parameters',[]) and t['state']!='pending'][:4]))
    # Probe for *examples* on either side. Never infer continuous feasibility from the probes.
    if result['issues']:
        touched=[focus]+[k for issue in result['issues'] for k in issue.get('parameters',[]) if k!=focus]
        for k in list(dict.fromkeys(touched))[:5]:
            if k not in params or k in locks:continue
            band=span(baseline[k],limits);x=params[k]['value']
            step=band['step'];lo,hi=band['lo'],band['hi']
            if hi-lo<step*.5:continue
            close=[]
            for edge in (lo,hi):
                trial=attempt(k,edge)
                if not trial or trial['issues']:continue
                start=0;end=max(0,int((abs(edge-x)+step*1e-6)/step))
                direction=-1 if edge<x else 1
                best=edge;info=trial
                for _ in range(18):
                    if start>end:break
                    mid=(start+end)//2;v=round(x+mid*step*direction,8)
                    report=attempt(k,v)
                    if report and not report['issues']:
                        best=v;info=report;end=mid-1
                    else:start=mid+1
                close.append((best,info))
            if close:
                y,info=min(close,key=lambda t:abs(t[0]-x))
                add(k,y,info)
            if len(result['options'])==2:break
    band=span(baseline[focus],limits)
    x=cur['value'];step=band['step']
    inc=max(1,round((band['hi']-band['lo'])/(step*6)))*step
    for v in (x-inc,x+inc,band['lo'],band['hi']):
        if len(result['options'])==2:break
        v=round(min(band['hi'],max(band['lo'],v)),8)
        add(focus,v,attempt(focus,v))
    return result


def draft_job(s,b,rules):
    a=s['draft'] or (s['history'][-1] if s['history'] else {})
    from design_kit import trial_view
    d=trial_view.shown(a)
    if d and d.get('questions') and a.get('before_question') and not b.get('values'):
        d=a['before_question']
    demand(d and d.get('features') and not d.get('questions'),'还没有可预览的完整提案。')
    base=deepcopy(d)
    candidate=with_edits(base,b.get('values',{}),s['locks'])
    probe=b.get('probe')
    if probe:
        # A comparison is private to the currently displayed scratch model.
        ref=commitments.subject(base,probe.get('key'))
        cond=commitments.choice(ref,'',probe)
        rules=deepcopy(rules)
        rules.setdefault('obligations',[]).append(dict(id='local_probe',origin='hypothesis',binding=ref,
                    text=commitments.describe(ref,cond),**cond))
    # A saved selection is evidence for that version. Permanent bore locks live in rules.
    return dict(id=s['id'],revision=s['revision'],design=candidate,original=base,
                locks=deepcopy(s['locks']),rules=rules,focus=b.get('focus'),
                preserve=a.get('preserve',[]) if s['draft'] else [])


def render(job,b):
    layer=b.get('layer')
    demand(layer is None or type(layer)==int and -1<=layer<=100,'核对区域编号无效。')
    sequence=b.get('sequence')
    client=b.get('client','')
    demand(type(sequence)==int and type(client)==str and 1<=len(client)<=80,'缺少预览请求编号。')
    key=(job['id'],client)
    with _gate:
        demand(sequence>_latest.get(key,-1),'较早的预览已失效。')
        if len(_latest)>=96:_latest.pop(next(iter(_latest)))
        _latest[key]=sequence
    with _queue:
        with _gate:
            if sequence!=_latest.get(key):return dict(skipped=True)
        with TemporaryDirectory(prefix='sca_trial_') as tmp:
            folder=Path(tmp)
            data=dict(job,path=tmp,preview=True,reuse='none',layer=layer,difference=b.get('difference') is True)
            runner.run(data,lambda _:None,lambda _:None)
            result=json.loads((folder/'result.json').read_bytes())
            with _gate:
                if sequence!=_latest.get(key):return dict(skipped=True)
            result.update(sequence=sequence,revision=job['revision'])
            result['limits']=formulas(job['design'],job['rules'],job['locks'])['issues']
            if job['design'].get('readouts'):
                from design_kit.repair_checks import readings
                result['readouts']=readings(job['design'])
            if b.get('regions_only') is True:
                return result
            meshes={}
            for f in folder.glob('*.bin'):
                demand(f.stat().st_size<=36*1024*1024,'预览网格较大，请按当前参数正式试建。')
                meshes[f.stem]=base64.b64encode(f.read_bytes()).decode('ascii')
            result['meshes']=meshes
            return result
