"""Select evidence for one action. Never truncate or overwrite the project itself."""
from copy import deepcopy
import re
import assembly,requirement_state
from design_kit import skill_navigation

# The same keys are serialized in the same order across consecutive actions.
BASIS=('goal','mode','delivery','use_history','open_brief','request','chosen_direction','decisions',
       'retired_decisions','locked','protections','preserve_holes','component_scope','part_requirement',
       'selected_face','scope','on_canvas','open_questions','plan_requested','document','attached_now',
       'source_versions','methods','workshop','local_results','requirement_context','skill_navigation','visual_input')
def pick(obj,keys):
    return {k:obj[k] for k in keys if k in obj and obj[k] not in (None,{},[],'')}
def basis(ctx):
    packet=pick(ctx,BASIS)
    packet['requirement_context']=requirement_state.context(ctx)
    packet['skill_navigation']=skill_navigation.navigation(ctx)
    from design_kit import rulebook
    if ctx.get('goal') not in ('answer','ideas','reference','plan') and ctx.get('mode')!='diagnose':packet['cad_rules']=rulebook.digest('blueprint')
    if not ctx.get('use_history',True):packet.pop('source_versions',None)
    return packet

def prepare(ctx):
    packet=basis(ctx)
    packet.update({k:v for k,v in ctx.items() if k not in BASIS and v not in (None,{},[],'')})
    packet.pop('file_basis',None)
    if not ctx.get('use_history',True):
        for k in ('prior_turns','history_context','last_edits','source_versions','previous_diagnosis'):packet.pop(k,None)
    if packet.get('prior_turns'):
        recent=[]
        for row in packet['prior_turns']:
            if row.get('outcome') in ('failed','stopped'):
                if row.get('outcome')=='failed' and ctx.get('repair_attempt'):recent.append(pick(row,('request','outcome','id')))
                continue
            if row.get('mode')=='compare' and not row.get('adopted') and not ctx.get('on_canvas'):continue
            recent.append({k:v for k,v in row.items() if v not in (None,{},[],'') and not (k=='document' and v==ctx.get('document'))})
        if recent:packet['prior_turns']=recent
        else:packet.pop('prior_turns')
    if packet.get('confirmed') and packet.get('pending')==packet['confirmed']:
        packet.pop('confirmed')
    if packet.get('measured'):
        actual=packet['measured']
        packet['measurement_basis']=('current' if (ctx.get('candidate_status') or ctx.get('baseline') or {}).get('build')==actual.get('build')
                                      and actual.get('build') and not (ctx.get('on_canvas') or {}).get('changes') else 'previous_only')
    return packet

def compact_params(rows):
    return [pick(row,('id','label','value','unit','origin','evidence')) for row in rows]

def read_set(d,bodies):
    deps,owners=assembly.dependencies(d)
    features=set().union(*(deps[x] for x in bodies if x in deps))
    params=set().union(*(owners[x] for x in bodies if x in owners))
    return features,params

def segment(ctx,plan,partial,group,boxes,requested):
    packet=basis(ctx)
    # No old turns here. Only the selected plan, measurements and the specific interface are relevant.
    from design_kit import rulebook
    packet['cad_rules']=rulebook.digest('segment')
    packet.update(task='segment',plan=pick(plan,('title','summary','kind','requirements','assumptions','groups','checks','function_notes','function_updates')),
                  parameters=compact_params(partial['parameters']))
    parts=partial['components']
    existing={c['body'] for c in parts}
    wanted=set(group.get('needs',[]))|set(requested)
    wanted|={x['body'] for x in parts if x['id'] in wanted}
    wanted.update(b for b in existing if b in group['interface'] or b in group['layout'])
    if not wanted.intersection(existing) and parts:wanted.update((parts[-1]['body'],parts[0]['body']))
    keys,_=read_set(partial,wanted)
    # Retain every instance ID, parent, position and motion. Defer unrelated
    # contact/joint prose until the model asks to inspect that body.
    packet['placed']=[p if p['body'] in wanted or p['id'] in requested else
                      pick(p,('id','body','parent','label','position','axis','travel','rotation_axis')) for p in parts]
    packet['local_bounds_mm']=boxes
    if requested:
        packet['read_back']={'requested':sorted(requested),'features':sorted(keys)}
    packet['available_ids']=[f['id'] for f in partial['features']]
    packet['needed_features']=[f for f in partial['features'] if f['id'] in keys]
    from design_kit.repair_book import prevention
    material=dict(ctx,request='。'.join([ctx['request'],group['name'],group['layout'],group['interface']]))
    packet['current']=group
    packet['skill_navigation']=skill_navigation.navigation(packet)
    packet['relevant_manuals']=prevention(material)
    return packet

def repair_evidence(query):
    """Keep every feature, frozen rule and failure. Index verbose *passed* checks on disk."""
    issue=query.get('issue') or {}
    if not (issue.get('control') or issue.get('wrong_extents')) or not issue.get('actual'):return
    if issue.get('detail') or issue.get('required') in ('fail','unknown'):return
    # Saved run/check.json always has the original measurements. Do not shrink the trace.
    result=issue.copy()
    if issue.get('motions'):
        result['motions']=[pick(x,('id','axis','travel','vector','beyond_parent','carried','sampled','before')) for x in issue['motions']]
    if issue.get('spins'):
        result['spins']=[pick(x,('id','around','axis','center','radial_mm','degrees','sampled')) for x in issue['spins']]
    if issue.get('interfaces'):
        result['interfaces']=[pick(x,('a','b','kind','summary','at','axis','radial_mm','count')) for x in issue['interfaces']]
    if issue.get('part_tests'):
        result['part_tests']=[pick(x,('label','state','resolved','axis')) if x.get('state')=='pass' else x for x in issue['part_tests']]
    result['full_report']='run/check.json'
    if issue.get('auto_spans') and issue.get('control'):
        result['auto_spans']=[q['metric'] for q in issue['auto_spans']]
        result['priority']='先看 driver_changes，解决 control.lost。当前预测可由工作台在修后从几何重新推导和验证。无需重写这些外形公式，extents=[]。'
        if (issue.get('driver_changes') and (not query.get('strategy') or query.get('change',{}).get('state')=='different_issue')
                and all(k in query['contract']['suggestions'] for k in issue['control']['lost'])):
            query['focus']='driver'
    query['issue']=result

def repair(query,d,ctx,history):
    query['requirement_context']=requirement_state.context(dict(ctx,pending=d))
    query['skill_navigation']=skill_navigation.navigation(dict(ctx,task='repair_structure'))
    if ctx.get('visual_input'):query['visual_input']=deepcopy(ctx['visual_input'])
    query.update(pick(ctx,('decisions','retired_decisions','component_scope','preserve_holes','selected_face','scope',
                          'part_requirement','on_canvas','failed_request','attached_now','local_results')))
    partial=query['design']
    for p in partial.get('parameters',[]):
        if p.get('origin') in ('request','reference'):
            p.update(pick(next((v for v in d['parameters'] if v['id']==p['id']),{}),('evidence',)))
    parts=partial.get('components') or []
    if not parts or len(partial['features'])<12:return query
    if any(t['tool']=='project' or t['tool']=='read_file' and t['ids'][0]=='src/design.json' for r in history[-2:] for t in r.get('tools',[])):return query
    if query['issue'].get('control') or query['issue'].get('failed_sample') or query.get('strategy'):return query
    issue=query['issue'];detail=issue.get('detail') or {}
    if issue.get('wrong_extents') or query.get('change',{}).get('state')=='stalled' or query.get('remaining',2)<=1:return query
    hits=set(detail.get('components') or [])
    source_ids={detail.get(k) for k in ('feature','stock','tool') if detail.get(k)}
    source_ids.update(r.get('feature') for r in issue.get('warnings',[]) if r.get('feature'))
    try:deps,_=assembly.dependencies(d)
    except (ValueError,KeyError,SyntaxError):return query
    lookup={c['id']:c for c in parts}
    hits&=lookup.keys()
    if not hits and source_ids:
        hits={c['id'] for c in parts if source_ids.intersection(deps.get(c['body'],()))}
    if not hits:return query
    seeds=set(hits)
    # Include adjacent mates. A root with many unrelated children contributes its placement, not every branch.
    for c in parts:
        if c['parent'] in seeds:hits.add(c['id'])
        if c['id'] in seeds and c['parent'] and (len(seeds)==1 or detail.get('code') in ('blocked','joint','motion','detached')):
            hits.add(c['parent'])
    for row in history[-2:]:
        if row.get('rejected') and ('范围' in row['rejected'] or '整机' in row['rejected']):return query
        for t in row.get('tools',[]):
            if t['tool']=='source':
                for key in t['ids']:
                    if key in lookup:hits.add(key)
                    elif key in deps:source_ids.add(key)
                    else:return query
    bodies={lookup[k]['body'] for k in hits if k in lookup}
    if not bodies.issubset(deps):return query
    feats,params=read_set(d,bodies|source_ids)
    if len(feats)>=.85*len(deps):return query
    shared={c['id'] for c in parts if c['body'] in bodies}
    rows=[c for c in parts if c['id'] in hits]
    # A shared feature can drive several different final bodies, including unshown instances.
    owners={b:[c['id'] for c in parts if c['body']==b] for b in sorted(bodies)}
    affected={c['id'] for c in parts if feats.intersection(deps.get(c['body'],()))}
    for c in rows:
        params.update(re.findall(r'\b[A-Za-z]\w*',str([c.get(k) for k in ('contact','position','travel')])))
    # The original checks never change. Supply local gauges verbatim and an index of deferred ones.
    fixtures=partial.get('part_tests',[])
    relevant=[x for x in fixtures if hits.intersection(x.get('instances',[]))]
    if fixtures:partial['part_tests']=relevant
    deferred=[]
    if partial.get('probes') and not issue.get('feature_mismatch'):
        deferred=[p.get('label') for p in partial.pop('probes')]
    params.update(re.findall(r'\b[A-Za-z]\w*',str([partial.get(k) for k in ('checks','fit_checks','probes','part_tests')])))
    params.update(query['locked'])
    index=[pick(c,('id','body','parent','label')) for c in parts if c['id'] not in hits and c['id'] not in shared]
    selected=ctx.get('component_scope') or {}
    query['read_scope']=dict(partial=True,issue_ids=sorted(seeds),shared=owners,also_affected=sorted(affected-shared),
        outside=index,additional_checks=deferred,read_more='inspect/source，给出实例或特征 ID。需要更多范围时查原件，禁止在局部视图中 rebuild。',
        write_target=selected.get('target') or '仅修故障及必要依赖，原保护条件不变',verify='所有实例、完整装配及原验收条件')
    partial['components']=rows
    partial['features']=[f for f in partial['features'] if f['id'] in feats]
    partial['parameters']=[p for p in partial['parameters'] if p['id'] in params]
    query.pop('source',None) # The transitive feature slice already contains this definition.
    reduced=deepcopy(issue)
    if reduced.get('interfaces_to_review'):
        reduced['interfaces_to_review']=[i for i in reduced['interfaces_to_review'] if any(k in str(i) for k in hits)]
    for obs in reduced.get('observations',[]):
        if isinstance(obs.get('world'),dict):obs['world']=pick(obs['world'],sorted(hits))
    query['issue']=reduced
    return query

def check_patch(query,patch,original):
    if not query.get('read_scope'):return
    if patch['action']=='rebuild':raise ValueError('当前只读了局部。下一次返回整机资料后再重建。')
    if patch['action']!='patch':return
    d=query['design']
    hidden={f['id'] for f in original['features']}-{f['id'] for f in d['features']}
    hidden.update({p['id'] for p in original['parameters']}-{p['id'] for p in d['parameters']})
    if any(f.get('id') in hidden or f.get('after') in hidden or hidden.intersection(re.findall(r'\b[A-Za-z]\w*',f.get('expr',''))) for f in patch.get('features',[])):
        raise ValueError('补丁引用未读取的构造，先扩大读取范围。')
    if not set(patch.get('obsolete',[]))<={p['label'] for p in d.get('probes',[])}:
        raise ValueError('旧核对条件未全部读取，扩大读取范围后再改。')
    known_parts={p['id'] for p in d.get('components',[])}
    for child in patch.get('additions',[]):
        if child.get('parent') not in known_parts or child.get('body') in hidden:
            raise ValueError('新增部件需要读取相邻安装对象，扩大读取范围后再改。')
        known_parts.add(child['id'])
    if hidden.intersection(re.findall(r'\b[A-Za-z]\w*',str([patch.get(k,[]) for k in ('positions','mounts','additions','checks','extents','bindings')]))):
        raise ValueError('改动涉及未读取的尺寸或构造，扩大读取范围后再改。')
    for field,src in (('positions','components'),('mounts','components'),('values','parameters')):
        known={v['id'] for v in d.get(src,[])}
        if any(v['id'] not in known for v in patch.get(field,[])):
            raise ValueError('补丁涉及未读取的对象，扩大读取范围后再改。')
