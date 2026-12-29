"""Evidence carried across one repair session. The initial user contract is not editable."""
from copy import deepcopy
import re,ast,math
from geometry import demand
import geometry,criteria
from design_kit import rulebook,estimates,envelope

def loss(before,now):
    try:
        bound={r['id'] for r in now.get('readouts',[])}
        return sorted(rulebook.active(before)-rulebook.active(now)-bound)
    except (ArithmeticError,KeyError,ValueError,TypeError,SyntaxError):return []

def substitute(expr,key,value):
    class Replace(ast.NodeTransformer):
        def visit_Name(self,node):
            if node.id==key:return ast.parse(value,mode='eval').body
            return node
    return ast.unparse(Replace().visit(ast.parse(expr,mode='eval')))

def bind(d,bindings,initial,ctx,rules,axes):
    """Only turn genuinely redundant, uncommitted estimates into computed observations.
    Nothing in a part test, user request, feature, datum or position can be discarded.
    """
    if not bindings:return d
    demand(len(bindings)<=4,'一次最多处理四个联动量。')
    result=deepcopy(d)
    for b in bindings:
        k=b['id']
        demand(k in loss(initial,result) and k in rulebook.permitted_values(initial,ctx,rules) and axes
               and not ctx.get('confirmed') and not ctx.get('measured') and not initial.get('manual_override'),
               '只允许把原先驱动实体、修后不再独立的未确认估计量改为联动读数。原要求和原控制量不能丢。')
        p=next(v for v in result['parameters'] if v['id']==k)
        keys=set(axes)
        for field in ('components','features','limits','probes','part_tests','fit_checks','readouts','retained'):
            demand(k not in re.findall(r'\b[A-Za-z]\w*',str(result.get(field,''))),f'{k} 仍参与 {field}，不能改成读数。')
        formula=geometry.text(b['target'],rulebook.SPAN)
        ps=criteria.parameters(result)
        _,deps,value=geometry.parse(formula,rulebook.active(result),ps)
        demand(deps and abs(value-ps[k])<=1e-5,'联动公式必须来自有效驱动量，且能还原原有尺寸。')
        demand(any(abs(geometry.parse(formula,set(ps),dict(ps,**{name:ps[name]+.1}))[2]-value)>1e-7 for name in deps),
               '联动公式必须随其他驱动量变化。')
        for row in result['checks']:
            if k in geometry.parse(row['target'],set(ps),ps)[1]:
                demand(row['metric'] in keys,'原验收目标不得自动改写。')
                row['target']=substitute(row['target'],k,formula)
        result['parameters'].remove(p)
        result.setdefault('readouts',[]).append(dict(id=k,label=p['label'],unit=p['unit'],target=formula,
                  reason=geometry.text(b['reason'],220),depends=deps,original=p['value']))
    return result

def readings(d):
    ps=criteria.parameters(d)
    result=[]
    for r in d.get('readouts',[]):
        value=geometry.parse(r['target'],set(ps),ps)[2]
        result.append(dict(r,value=round(value,6)))
    return result

def proposal(d,extents,axes):
    """Only provisional model estimates; no user targets, real measurements or protected axes."""
    demand(axes,'不能自动改变已有外形约束。')
    terms={}
    for v in extents:
        k=v['metric'];expr=v['target'].strip()
        demand(k in axes and k not in terms,'只能重算约定的暂估方向，每个方向最多一次。')
        demand(0<len(expr)<=rulebook.SPAN,f'{k} 的公式有 {len(expr)} 字符，上限 {rulebook.SPAN}，请保留能决定两端的构造。')
        if 'math.max(' in expr or 'math.min(' in expr:
            raise ValueError(f'{k} 用 max(a,b) 或 min(a,b)，不加 math 前缀。')
        ps=criteria.parameters(d)
        _,deps,val=geometry.parse(expr,set(ps),ps)
        demand(val>0 and deps and set(deps)<=rulebook.active(d),f'{k} 的尺寸需要引用实际驱动实体的参数，不能直接填入测得的常数。')
        terms[k]=expr
    draft=deepcopy(d)
    for row in draft['checks']:
        if row['metric'] in terms:row['target']=terms[row['metric']]
    return draft

def version_context(d,initial,observed,ctx,rules,previous):
    report=deepcopy(observed)
    axes=rulebook.eligibility(d,ctx,rules)
    detail=report.get('detail') or {}
    if detail.get('hardware_fit') and detail.get('components'):
        detail['hardware_fit']['choice']=rulebook.joint_scope(d,detail['components'][0],ctx,rules)
    lost=loss(initial,d)
    if lost:
        names={q['id']:q['label'] for q in initial['parameters']}
        report['control']=dict(lost=lost,previous={k:names[k] for k in lost},
            reason='原来驱动实体，修后只剩检查公式或不再使用。恢复联动，或在许可范围内明确声明派生读数。')
        # Show the change which severed each dependency, even on a legacy checkpoint.
        rendered={q['id']:q['expr'] for q in d.get('features',[])}
        former=[dict(id=f['id'],before=f['expr'],now=rendered.get(f['id'])) for f in initial.get('features',[])
                if set(lost)&set(re.findall(r'\b[A-Za-z]\w*',f['expr'])) and rendered.get(f['id'])!=f['expr']]
        report['driver_changes']=former[:8]
        if report.get('actual'):
            report.update(ok=False,kind='control',error='、'.join(names[k] for k in lost)+'不再驱动实体。需要恢复联动或说明由哪些独立尺寸计算。')
    if previous:
        report['previous_failures']=previous
    return report,axes

def trace_values(result):
    """Read exact failures from both the automatic and model-proposed variation trials."""
    out=[]
    if not result:return out
    for step in result.get('attempts',[]):
        for q in [*step.get('evidence',[]),*step.get('span_trial',{}).get('evidence',[])]:
            if q.get('passed') or not q.get('values'):continue
            item=dict(values=q['values'],issue=q.get('issue','')[:300])
            if item not in out:out.append(item)
    for item in result.get('failed_retests',[]):
        if item not in out:out.append(item)
    return out[-3:]

def trial_from(d,values):
    variant=deepcopy(d);p={x['id']:x for x in variant['parameters']}
    for k,v in values.items():
        if k not in p:continue
        p[k]['value']=geometry.numeric(v)
    return variant

def variants(d,terms,previous):
    """Repeat the original witness first, including its exact values, then test the projected bounds."""
    seen=set()
    for origin in previous:
        values=origin.get('values',{})
        if values and criteria.identity(values) not in seen:
            seen.add(criteria.identity(values))
            yield 'prior',trial_from(d,values),values
    if terms:
        for test,values in estimates.varied(d,terms):
            if criteria.identity(values) not in seen:
                seen.add(criteria.identity(values))
                yield 'spans',test,values

def compact(trial,values,kind):
    evidence=dict(sample=kind,values=values,actual=trial.get('actual'),passed=trial['ok'],issue=trial.get('error','')[:360])
    if trial.get('detail'):evidence['detail']=trial['detail']
    if trial.get('wrong_extents'):evidence['wrong_extents']=trial['wrong_extents']
    return evidence

def isolate(d,trial,values,guard,recheck):
    """Try a small number of independent variables upstream of the failing components."""
    import assembly
    bad=set((trial.get('detail') or {}).get('components',[]))
    if len(values)<2 or not bad:return None
    try:rows=assembly.layout(d)[0]
    except (ValueError,KeyError,SyntaxError,ArithmeticError,TypeError):return None
    active=set().union(*(set(row['inputs']) for row in rows if row['id'] in bad))
    changed=[k for k in values if k in active]
    if not changed:return None
    for k in changed[:3]:
        subset={k:values[k]};probe=trial_from(d,subset)
        try:guard(probe)
        except ValueError:continue
        t=recheck(probe);issue=t.get('detail') or {}
        if (issue.get('code')==(trial.get('detail') or {}).get('code') and set(issue.get('components',[]))==bad):
            return compact(t,subset,'isolated')
    return None

def normalize_span(d,axes,r,force=False):
    """An independent support computation, not a rewrite of dimensions from measured numbers."""
    if not axes or not r.get('wrong_extents') or not d.get('components'):return None
    wrong=r['wrong_extents']
    if not set(wrong)<=set(axes):return None
    wanted=[x for x in axes if x in wrong or force]
    if not force and any(abs(y['target']-y['measured'])>.10*abs(y['measured']) for y in wrong.values()):return None
    try:
        expr=envelope.candidates(d,wanted)
        ps=criteria.parameters(d)
        candidates=[]
        for q in expr:
            k=q['metric']
            norm,refs,v=geometry.parse(q['target'],set(ps),ps)
            if abs(v-r['actual'][k])>rulebook.TOL or not refs:
                if k in wrong:return None
                continue
            if k in wrong or force:candidates.append(q)
        return candidates
    except (ArithmeticError,TypeError,AttributeError,KeyError,SyntaxError,ValueError,IndexError,RecursionError):return None

def reaction(d,keys,previous):
    """Exercise one independent input per repaired control. Never vary the former display value."""
    params={p['id']:p for p in d.get('parameters',[])}
    dependent={v['id']:v for v in readings(d)}
    by_id=criteria.parameters(d)
    for k in sorted(keys):
        reading=dependent.get(k)
        possible=reading['depends'] if reading else [k]
        options=[]
        for name in possible:
            p=params.get(name,{})
            if p.get('origin')!='suggested' or p.get('unit') not in ('mm','deg','°'):continue
            initial=by_id[name]
            for sign in (1,-1):
                v=round(initial+sign*max(.1,abs(initial)*.02),5)
                limits=p.get('trial_range') or []
                if initial>0 and v<=0 or limits and not limits[0]<=v<=limits[1]:continue
                value=geometry.parse(reading['target'],set(by_id),dict(by_id,**{name:v}))[2] if reading else v
                before=reading['value'] if reading else initial
                if abs(value-before)>.0001:
                    options.append((any(name in x['values'] for x in previous),abs(value-before),name,v,before,value))
        if not options:continue
        _,_,name,v,before,value=max(options)
        yield k,trial_from(d,{name:v}),{name:v},dict(id=k,source=name,before=before,after=round(value,6),dependent=bool(reading))

def prove_controls(d,keys,previous,original,guard,recheck,evidence):
    for k,variant,values,change in reaction(d,keys,previous):
        guard(variant)
        trial=recheck(variant)
        row=compact(trial,values,'control')
        evidence.append(row)
        row['control']=change
        if trial.get('ok') and trial.get('material') and trial['material']==original.get('material'):
            row.update(passed=False,issue='单独改变 '+change['source']+'，各实体的外形、体积和重心都未变化。检查是否只在公式里引用。')
        if not row['passed']:return False
    return True

def verify(d,initial,axes,original,terms,previous,guard,recheck,evidence,watch,controls=()):
    """A provisional formula or linked-control change must work with real, independent geometry."""
    import milestones
    ps=criteria.parameters(d)
    for k,expr in terms.items():
        _,names,value=geometry.parse(expr,set(ps),ps)
        demand(set(names)&rulebook.active(d),k+' 公式没有使用实体参数。')
        if original.get('actual') and k in original['actual']:
            m=original['actual'][k]
            demand(abs(value-m)<=rulebook.TOL,f'{k} 公式算得 {value:g} mm，实际 {m:g} mm。核对最小端与最大端，max/min 不加 math。')
    if hasattr(watch,'announce'):watch.announce('checking_formula')
    if controls and not prove_controls(d,controls,previous,original,guard,recheck,evidence):return False
    for kind,proposal,values in variants(d,terms,previous):
        guard(proposal)
        trial=recheck(proposal)
        item=compact(trial,values,kind)
        evidence.append(item)
        if not trial['ok']:
            smaller=isolate(d,trial,values,guard,recheck)
            if smaller:evidence.append(smaller)
            return False
    return True
