"""Small workflow controller. Intent/constraints come from the host, never from the answer being graded."""
from copy import deepcopy
from decimal import Decimal as D
import hashlib,json
from .handbook import lookup,VERSION

class Hold(ValueError):
    """No mutation. Present a reason, ask for one decision or change route."""

def mark(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def choose(brief,plan,capabilities):
    """The caller owns brief. Detect violations before asking a question or writing geometry."""
    if brief.get('conflict'):
        return 'clarify',brief['conflict']
    if brief['intent']=='form':
        return ('revise','外观委托中夹带了内部结构。') if plan.get('mechanisms') else ('preview','只看外形。')
    if brief.get('retain') and not set(brief['retain']).issubset(plan.get('retain',[])):
        return 'revise','有需要保留的对象未在方案中保留。'
    if set(brief.get('retain',[])) & set(plan.get('remove',[])):
        return 'revise','拆除动作与保留对象冲突。'
    if brief['intent'] in ('concept','lookup'):
        return 'explain','先给做法或查阅结果。未定条件随文说明。'
    if brief.get('missing_interface'):
        return 'clarify','能提供带尺度的接口照片、图纸或现有模型吗？'
    if brief.get('unknown_role'):
        return 'clarify','这里需要让螺钉穿过、拧入，还是作定位？'
    missing=set(brief.get('needs',[]))-set(capabilities)
    if missing:
        return 'unsupported','当前构建器缺少 '+', '.join(sorted(missing))+'。只保留方案。'
    if not brief.get('tests') or set(brief['tests'])-set(plan.get('tests',[])):
        return 'revise','缺少原目标对应的检验。'
    return 'bind','可以核对资料和直接尺寸。'

def bind(design,locked,fields):
    """Bind canonical quantities, never user edits. fields: id -> (query, column, selected version).
    Each query and mapping is selected by the caller, not inferred by this function.
    """
    edited=deepcopy(design)
    ids=[p['id'] for p in edited['parameters']]
    if len(ids)!=len(set(ids)):raise Hold('参数重复。')
    byid={p['id']:p for p in edited['parameters']}
    evidence={}
    for key,(value,unit) in locked.items():
        p=byid.get(key)
        if not p or p['unit']!=unit or D(str(p['value']))!=D(str(value)):
            raise Hold('给定尺寸与提案不符 '+key)
        evidence[key]=dict(source='given',value=value,unit=unit)
    for key,(query,col,selected) in fields.items():
        if key in locked:raise Hold('用户给定值与表值不能同时驱动同一参数 '+key)
        p=byid.get(key)
        if not p or p['unit']!='mm' or p['origin'] in ('request','manual','spec','inherited'):
            raise Hold('不可自动重写 '+key)
        if selected!=VERSION:raise Hold('未指定或未核准资料版本 '+key)
        result=lookup(**query)
        if result['state']!='reference' or result['version']!=selected or col not in result['mm']:
            raise Hold('缺少可核实的表项 '+key)
        v=result['mm'][col]
        evidence[key]=dict(source='catalog',value=v,unit='mm',previous=p['value'],query=query,column=col,
                           changed=D(str(p['value']))!=D(v),record=result)
        p.update(value=float(v),origin='reference',evidence=f"{selected} {result['row']} {col}={v} mm @ {result['file']}#{result['line']}")
    return edited,evidence

def ticket(brief,plan,capabilities,bound,links):
    stage,note=choose(brief,plan,capabilities)
    if stage!='bind':raise Hold(stage+' '+note)
    # Only trusted host-selected lookups and locked values can drive a build.
    meta=brief.get('sources',{})
    for name,query_info in meta.items():
        rec=links.get(name,{})
        query,col,version=query_info
        if rec.get('source')!='catalog' or rec.get('query')!=query or rec.get('column')!=col or version!=VERSION:
            raise Hold('资料角色或指定来源不符 '+name)
        truth=lookup(**query)
        if truth['state']!='reference' or truth!=rec.get('record') or rec['value']!=truth['mm'].get(col):
            raise Hold('来源与表项不符 '+name)
    for name,(v,u) in brief.get('locked',{}).items():
        if links.get(name)!={'source':'given','value':v,'unit':u}:
            raise Hold('缺少明示条件 '+name)
    if set(links)!=set(meta)|set(brief.get('locked',{})):raise Hold('存在未授权的参数依据。')
    params={p['id']:p for p in bound['parameters']}
    if len(params)!=len(bound['parameters']):raise Hold('重复参数。')
    for key,r in links.items():
        p=params.get(key)
        if not p or p['unit']!=r['unit'] or D(str(p['value']))!=D(str(r['value'])):
            raise Hold('输入与来源脱节 '+key)
    return dict(id=mark([brief,plan,bound,links]),tests=sorted(set(brief['tests'])),target=mark(brief))

def assess(job,step_hash,observation,history=()):
    """Caller supplies its independent reader's result. Model-proposed pass flags are never receipts."""
    if not step_hash or observation.get('reader')!='independent-step' or observation.get('job')!=job['id'] or observation.get('step')!=step_hash:
        return 'measure','需从本次 STEP 重新测量。'
    flags=observation.get('checks',{})
    if not job['tests'] or set(job['tests'])-set(flags) or any(type(x)!=bool for x in flags.values()):
        return 'measure','缺少可判定的检查结果。'
    failed=sorted(k for k,v in flags.items() if not v)
    if not failed:return 'accept','本次登记的几何目标通过。'
    reason=dict(target=job['target'],failed=failed)
    if history and history[-1]==reason:
        return 'replan','同一目标再次失败，停止重复构建并检查方案。'
    return 'repair',reason

def intersect_conditions(rows):
    """Bounds are on one scalar in one unit for one object and one state. Host supplies the meanings."""
    groups={}
    for x in rows:
        key=(x['object'],x['quantity'],x['state'])
        group=groups.setdefault(key,{'unit':x['unit'],'rules':[]})
        if group['unit']!=x['unit']:raise Hold('先统一单位。')
        group['rules'].append(x)
    conflicts=[]
    for (obj,q,state),g in groups.items():
        lo=max((D(str(x['min'])) for x in g['rules'] if x.get('min') is not None),default=D('-Infinity'))
        hi=min((D(str(x['max'])) for x in g['rules'] if x.get('max') is not None),default=D('Infinity'))
        if lo>hi:
            conflicts.append(dict(object=obj,quantity=q,state=state,unit=g['unit'],required_min=str(lo),
                                  allowed_max=str(hi),sources=[x['source'] for x in g['rules']]))
    return conflicts

