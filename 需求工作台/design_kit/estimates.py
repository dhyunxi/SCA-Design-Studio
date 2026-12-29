"""Allow a correction to a self-proposed envelope calculation only with independent perturbation evidence.
Nothing here can change geometric features, a user's measurements, a locked design, or product requirements.
"""
from copy import deepcopy
import re
import criteria,geometry
from geometry import demand
from design_kit import rulebook

TOTAL=re.compile(r'总[长宽高深厚径]|整体[大小长宽高厚深]|整[体件机台套][^，。,；;]{0,6}[长宽高深径厚]|外[廓形包]|包围|占地|尺寸不变|保留原|限定|控制在|不超过|至少|最大|最小|全长|总尺寸|overall|maximum|envelope',re.I)
NUMBER=re.compile(r'[-+]?\d+(?:\.\d+)?|[一二三四五六七八九十百千两半]+[寸米尺]|厘米|毫米|公分|英寸|mm\b|cm\b|inch',re.I)

def only_local(d,words):
    """Remove exactly quoted, component-specific dimensions; never infer scope from a number alone."""
    if TOTAL.search(words):return False
    left=words
    for p in d['parameters']:
        if p['origin']=='suggested':continue
        if p['origin']!='request' or p['unit']!='mm':return False
        phrase=str(p.get('evidence','')).strip()
        label=str(p['label']).strip()
        if not phrase or phrase not in words or TOTAL.search(label) or not d.get('components'):return False
        nums=re.findall(r'[-+]?\d+(?:\.\d+)?',phrase)
        if len(nums)!=1 or float(nums[0])!=p['value']:return False
        scope=re.sub(r'(?:安装|横向|纵向|外|内)?(?:长|高|宽|深|厚|外径|内径|厚度|高度|直径|半径|宽度|长度|深度|孔距|间距|孔径)$','',label)
        if len(scope)<2 or label==scope or scope not in phrase:return False
        if not any(scope in c['label'] or c['label'] in scope for c in d['components']):return False
        left=left.replace(phrase,' ',1)
    return not NUMBER.search(left)

def eligible(d,ctx,rules,report):
    issues=report.get('wrong_extents',{})
    if not issues or not set(issues)<=set('xyz'):return []
    if any(rules.values()) or any(ctx.get(k) for k in ('locked','measured','component_scope','document','decisions',
            'confirmed','has_reference','attached_now','preserve_holes','chosen_direction','selected_source','on_canvas','source_versions','attachments','image')):return []
    if any(d.get(k) for k in ('retained','manual_override','limits','fit_checks','base_parts','estimate_history')):return []
    if (d.get('interface_policy') or {}).get('locked'):return []
    brief=ctx.get('open_brief') or {}
    text=' '.join(str(q) for q in (ctx.get('request'),brief.get('request'),*(brief.get('answers') or [])))
    if not d.get('parameters') or not only_local(d,text):return []
    params=criteria.parameters(d)
    for row in d['checks']:
        if row['metric'] in issues and not geometry.parse(row['target'],set(params),params)[1]:return []
    return sorted(issues)

def varied(d,terms):
    """Vary the dominant input, then other contributing inputs. Never fit constants to the current shape."""
    nominal=criteria.parameters(d)
    allowed={p['id'] for p in d['parameters'] if p.get('origin')=='suggested' and p.get('unit')=='mm'}
    ranked={}
    for name,expr in terms.items():
        _,refs,original=geometry.parse(expr,set(nominal),nominal)
        for k in refs:
            if k not in allowed:continue
            sample=dict(nominal);sample[k]*=1.06
            delta=abs(original-geometry.parse(expr,set(sample),sample)[2])
            ranked[k]=max(delta,ranked.get(k,0))
    keys=sorted((k for k in ranked if ranked[k]>.12),key=lambda k:(-ranked[k],k))
    demand(keys,'外形公式必须随有效的尺寸变化。')
    for trial_no in (0,1):
        changed=deepcopy(d);values={}
        choose=keys[:1] if not trial_no else (keys[1:] or keys)
        for i,row in enumerate(changed['parameters']):
            k=row['id']
            if k not in choose or row.get('unit')!='mm':continue
            v=row['value']
            factor=.046 if not trial_no else (-.071 if len(keys)==1 or i%2 else .081)
            limits=row.get('trial_range',[])
            v2=v*(1+factor)
            if len(limits)>=2 and not limits[0]<=v2<=limits[1]:v2=v*(1-factor)
            if len(limits)>=2 and not limits[0]<=v2<=limits[1]:continue
            row['value']=values[k]=round(v2,5)
        demand(values,'没有可在建议范围内独立变更的尺寸。')
        yield changed,values

def prove(d,patch,eligible_axes,report,rules,guard,watch,audit):
    from prebuild import rehearse
    demand(eligible_axes,'当前外形验收项不可更改。请对照原目标修正几何。')
    demand(not any(patch.get(k) for k in ('features','positions','values','mounts','obsolete','tools','additions')),
           '更正暂估公式时不能同时改动实物。')
    edits=patch.get('extents',[])
    terms={t['metric']:geometry.text(t['target'],rulebook.SPAN) for t in edits}
    demand(set(terms)==set(eligible_axes) and len(terms)==len(edits),'只可重算当前不符的全部外形方向。')
    params=criteria.parameters(d);out=deepcopy(d);original={}
    for row in out['checks']:
        axis=row['metric']
        if axis not in terms:continue
        original[axis]=row['target']
        _,deps,_=geometry.parse(row['target'],set(params),params)
        expr=terms[axis];_,uses,value=geometry.parse(expr,set(params),params)
        demand(set(uses)&set(deps) and abs(value-report['actual'][axis])<=rulebook.TOL,
               axis+' 外形公式应从原参数及两侧的最外端推导，且与实测相符。')
        row['target']=expr
    guard(out)
    if hasattr(watch,'announce'):watch.announce('checking_formula')
    for candidate,values in varied(out,terms):
        guard(candidate)
        trial=rehearse(candidate,rules,watch,review_suggestions=True)
        audit.append(dict(values=values,actual=trial.get('actual'),passed=trial['ok'],issue=trial.get('error','')[:220]))
        demand(trial['ok'],'变参后外形预测未能通过。'+str(values)+' '+trial.get('error','')[:170])
    out['estimate_history']=[dict(original=original,terms=terms,evidence=audit)]
    return out
