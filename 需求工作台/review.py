"""Public CAD decisions and reproducible run receipts. No private model data or raw process output."""
import json,sys,re,math
from importlib.metadata import version
from copy import deepcopy
import provider_settings,execution,requirement_state

REPAIR_LIMIT=2

def normalize(d,ctx):
    """A model attribution is a claim. Require both an exact excerpt and a matching value for a direct label."""
    opts=d.get('clarifications',[])
    if len(opts)!=len(d['questions']):opts=[]
    valid=[]
    for item in opts:
        choices=list(dict.fromkeys(t.strip() for t in item.get('choices',[]) if t.strip() and len(t)<=90))[:5]
        pick=item.get('suggested','').strip()
        keep={k:item[k][:240] for k in ('category','needed_for','priority','subject','reason') if isinstance(item.get(k),str)}
        effects={c.strip():e.strip()[:110] for c,e in zip(item.get('choices',[]),item.get('effects',[])) if type(e)==str}
        if effects:keep['effects']=[effects.get(c,'') for c in choices]
        valid.append(dict(choices=choices,suggested=pick if pick in choices else '',**keep))
    d['clarifications']=valid
    past={p['id']:p for k in ('confirmed','pending') for p in ctx.get(k,{}).get('parameters',[])}
    for p in d['parameters']:
        if 'area' in p:p['area']=p['area'].strip()[:24]
        if 'trial_range' in p:
            span=p['trial_range']
            if not (len(span)==3 and all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=1e5 for x in span)
                    and span[0]<=p['value']<=span[1] and 0<span[2]<=span[1]-span[0]):p.pop('trial_range',None)
        src=p.get('origin','suggested');quote=p.get('evidence','').strip()[:160]
        old=past.get(p['id'])
        if src in ('request','reference'):
            text=ctx.get('request' if src=='request' else 'document','')
            nums=re.findall(r'(?<![\d.])[-+]?\d+(?:\.\d+)?',quote)
            if not quote or quote not in text or not any(float(x)==p['value'] for x in nums):
                src='unconfirmed';quote=''
        elif src=='inherited':
            if old and (old['unit'],old['value'])==(p['unit'],p['value']):
                quote=old.get('evidence','')
                if old.get('origin') in ('suggested','derived','unconfirmed'):src=old['origin']
                elif old.get('origin') in ('request','reference','manual','spec'):p['prior_origin']=old['origin']
            else:src='unconfirmed';quote=''
        elif src not in ('suggested','derived'):src='unconfirmed';quote=''
        p.update(origin=src,evidence=quote)
    return requirement_state.sync(d,ctx)

def deviations(report):
    result=[]
    for key,target in report.get('expected',{}).items():
        if key not in report.get('actual',{}):continue
        actual=report['actual'][key];tol={'hole_count':0,'volume':max(.1,abs(target)*1e-5)}.get(key,.05)
        result.append(dict(metric=key,target=target,measured=actual,delta=actual-target,tolerance=tol,
                           unit={'volume':'mm³','hole_count':'count'}.get(key,'mm'),ok=abs(actual-target)<=tol))
    return result

def software(model="local"):
    return dict(studio=provider_settings.RELEASE,model=model,python=sys.version.split()[0],simplecadapi=version('simplecadapi'),
                kernel_timeout_s=execution.TIMEOUT,model_timeout_s=330,repair_limit=REPAIR_LIMIT)

def receipt(state,saved):
    # Freeze the log at the exact save event. Exporting V01 may never carry a V02 conversation.
    rows=[]
    for row in state.get('dialogue',[]):
        rows.append(row)
        if row.get('status')=='saved' and row.get('number')==saved['number'] and row.get('build')==saved['build']:break
    else:rows=[]
    begin=1+max((i for i,r in enumerate(rows[:-1]) if r['status']=='saved'),default=-1)
    changes=rows[begin:]
    return dict(version=saved['number'],build=saved['build'],software=saved.get('software'),
        seconds=sum(r.get('seconds',0) for r in changes),model_repairs=sum(int(bool(r.get('repair') and not r.get('resumed_candidate')))+int(r.get('autoRepairs') or 0) for r in changes),
        format_retries=sum(int(r.get('formatRetries') or 0) for r in changes),
        local_retries=sum(bool(r.get('retry')) for r in changes)+int((saved.get('report',{}).get('execution') or {}).get('worker_retries') or 0),deviations=deviations(saved['report']),
        dialogue=deepcopy(rows))
