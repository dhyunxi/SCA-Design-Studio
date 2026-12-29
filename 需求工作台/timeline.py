"""A compact public journal plus a replaceable, per-job stream. All transitions share the project lock."""
from copy import deepcopy
from time import monotonic,time
from threading import Condition
from datetime import datetime
import json,re,uuid
import memory,assets,review,commitments

def token():return uuid.uuid4().hex
def now():return datetime.now().isoformat(timespec='seconds')
def current(s):return s['draft'] or (s['history'][-1] if s['history'] else {})
def public_error(why):
    # Paths and the last lines from the CLI or native crash trace should not become chat content.
    v=str(why).strip()
    if 'Traceback' in v or re.search(r'(?:[a-zA-Z]:\\|authorization:|api[_ -]?key|token[=:])',v,re.I):
        return '当前操作未完成。可检查输入和保护条件后重试，已保存的版本仍可用。'
    return v[:680]

class Live:
    def __init__(self,job,phase):
        self.lock=Condition();self.begin=monotonic();self.last_message=0
        self.state=dict(job=job,seq=0,started=time(),phase='',steps=[],notes=[],preview={},done=False)
        self.add(phase)
    def add(self,phase,**info):
        with self.lock:
            state=self.state
            if state['done']:return
            if phase=='draft':
                # Deliberately project onto known public fields a second time at the network boundary.
                import milestones
                data=info.get('preview',{})
                item={k:v for k,v in data.items() if
                    (k in ('title','summary') and isinstance(v,str) and not milestones.PRIVATE.search(v)) or
                    (k in ('parameters','features','requirements','questions','assumptions','strategies','checks','probes') and type(v)==int)}
                if item==state['preview']:return
                state['preview']=item
            else:
                if phase in ('editing_part','designing','making_part','fixing_part','repairing_shape','replanning','missing_delivery','correcting_parts','drawing_reference','building_from_reference','repairing_format'):
                    state['preview']={}
                    caption={'editing_part':'核对改动和关联部件','designing':'构思结构和共用尺寸','making_part':'正在做'+str(info.get('part') or '部件')[:22],
                        'fixing_part':'正在修正'+str(info.get('part') or '部件')[:22],'repairing_shape':'根据试建结果检查修法',
                        'replanning':'调整结构和尺寸','correcting_parts':'核对部件','missing_delivery':'补齐原要求',
                        'drawing_reference':'绘制参考线稿','building_from_reference':'根据草图建模','repairing_format':'补全回复格式'}
                    import milestones
                    state['work']={'text':milestones.line('scope',caption[phase])}
                if state['phase']==phase:return
                stamp=round(monotonic()-self.begin,3)
                state['phase']=phase
                fact=dict(phase=phase,seconds=stamp)
                if phase in ('reply_limited','reply_interrupted','repairing_format'):state['preview']={}
                if info.get('finish') in ('length','max_tokens','max_output_tokens','aborted','insufficient_system_resource'):
                    fact['finish']=info['finish']
                for k in ('transport','images','chars','parameters','features','reused','probes','success'):
                    if k in info:fact[k]=info[k]
                state['steps']=(state['steps']+[fact])[-32:]
            state['seq']+=1;state['changed']=time();self.lock.notify_all()
    def publish(self,kind,text):
        import milestones
        line=milestones.line(kind,text)
        with self.lock:
            state=self.state
            if state['done'] or not line or any(n['text']==line for n in state['notes']):return False
            state['seq']+=1;state['changed']=time()
            state['notes'].append(dict(kind=kind,text=line,seconds=round(monotonic()-self.begin,2),seq=state['seq']))
            self.lock.notify_all()
            return True
    def snapshot(self,after=None):
        with self.lock:
            if after is not None:self.lock.wait_for(lambda:self.state['seq']>after or self.state['done'],timeout=7)
            return dict(deepcopy(self.state),elapsed=round(monotonic()-self.begin,3))
    def finish(self):
        with self.lock:
            self.state.update(done=True,seq=self.state['seq']+1,preview={})
            self.lock.notify_all()

def info_for_context(ctx):
    base=ctx.get('baseline') or {};candidate=ctx.get('candidate_status') or {}
    return dict(version=base.get('number'),candidate=candidate.get('purpose'),measured=bool(ctx.get('measured')),
        decisions=[dict(label=x['label'],text=x['text'],id=x['id'],source=x.get('source')) for x in ctx.get('decisions',[])],
        controls=dict(locks=len(ctx.get('locked',{})),targets=len(ctx.get('protections',{}).get('targets',[]))+len(ctx.get('protections',{}).get('obligations',[])),
             limits=len(ctx.get('protections',{}).get('limits',{})),walls=len(ctx.get('protections',{}).get('holes',[]))),
        recent=len(ctx.get('prior_turns',[])),excerpts=ctx.get('history_context',[]),
        methods=[a['label'] for a in ctx.get('methods',[])]+[q['name'] for q in (ctx.get('workshop') or {}).get('skills',[])]+
                [q['name'] for q in (ctx.get('workshop') or {}).get('connections',{}).get('cards',[])],plan=ctx.get('plan_requested',False),
        lookups=(ctx.get('workshop') or {}).get('references',[]),
        repair=ctx.get('repair_attempt'),feedback=public_error(ctx['build_issue']) if ctx.get('build_issue') else '',
        face=ctx.get('selected_face',{}).get('id'),scope=ctx.get('scope',''),
        chosen_direction=ctx.get('chosen_direction'),on_canvas=ctx.get('on_canvas'),include_history=ctx.get('use_history',True))

def describe(s,b):
    """Preview the same memory selection used by the next request, without a model call."""
    a=current(s);include=b.get('history',True) is not False
    ctx=dict(request=str(b.get('text',''))[:12000],protections=commitments.merge(a.get('rules'),memory.active(s)),locked=s.get('locks',{}),
        measured=bool(a.get('report') or s['history']),use_history=include)
    if s.get('error'):ctx['build_issue']=s['error']
    memory.context(s,s.get('draft'),ctx,include)
    if b.get('surface') or b.get('inspiration'):
        import companion
        ctx['chosen_direction']=companion.selection(s,b)
        companion.capture(s,a,b,ctx)
    import design_brief,decision_flow
    decision_flow.ask_context(ctx,a)
    if a:ctx['pending']=memory.design_view(a.get('design',{}))
    ctx['workshop']=design_brief.select(ctx)
    return info_for_context(ctx)

def request_entry(turn,ctx):
    return dict(op='generate',goal=turn.get('goal'),request=turn['request'].rsplit('\n用户补充（与上文冲突时以这条为准）\n',1)[-1],mode=turn['mode'],delivery=turn.get('delivery'),answer_to=turn.get('answer_to'),sources=assets.brief(turn.get('files') or []),
        context=info_for_context(ctx),repair=ctx.get('repair_attempt'),at=now())

def build_entry(turn,draft,changes):
    edits=turn.get('edits',[]) if turn.get('outcome')=='running' else []
    return dict(op='build',goal=draft.get('goal','model'),mode=draft.get('mode'),edits=edits,at=now(),
        **({'request':turn['request'],'joint_change':turn['joint_change']} if turn.get('joint_change') and turn.get('outcome')=='running' else {}),automatic=draft.get('automatic',False),spec=turn.get('spec') if edits else None,
        borrowed=turn.get('borrowed') if edits else None,entity=draft['design']['title'],
        controls=sum(len(draft.get('rules',{}).get(k,[])) for k in ('targets','obligations')),parameters=len(draft['design']['parameters']),
        features=len(draft['design']['features']))

def solution(entry,d):
    if d:
        entry.update(title=d.get('title','')[:160],answer=d.get('summary',''),
            parameters=len(d.get('parameters',[])),features=len(d.get('features',[])),
            questions=d.get('questions',[])[:10],clarifications=d.get('clarifications',[])[:10],
            tools=[{'label':v['label'],'id':v['id']} for v in d.get('features',[])],probes=len(d.get('probes',[])))
def finish(s,row,stream,stopped=False):
    entry=deepcopy(row);a=current(s)
    if stream:
        progress=stream.snapshot();entry.update(steps=progress['steps'],seconds=progress['elapsed'],notes=progress['notes'])
    entry['ended']=now()
    if entry['op']=='build':
        entry.update(retry=s.get('retries',0),tools=[dict(label=f['label'],id=f['id'],expr=f['expr']) for f in a.get('design',{}).get('features',[])])
    if stopped:
        entry.update(status='stopped',answer='收到补充，已停止原方案。' if row.get('amended') else '已停止本轮，原有版本已保留。')
    elif entry['op']=='plan':
        plan=s.get('next_plan') or {}
        if s.get('plan_error'):
            entry.update(status='plan_error',answer=public_error(s['plan_error']))
        else:
            entry.update(status='plan',goal=plan.get('goal','plan'),answer=plan.get('summary',''),milestones=deepcopy(plan.get('milestones',[])))
            if len(s.get('calls',[]))>entry.get('prior_calls',0):
                call=s['calls'][-1]
                entry.update(model=call.get('model',entry.get('model','')),usage=call.get('usage',{}),transport=call.get('transport'),segments=call.get('segments',0))
    elif entry['op']=='generate':
        inspect=s.get('inspection')
        if s.get('unchanged_job') and s['unchanged_job']==entry['id']:
            entry.update(status='unchanged',answer='这份回复没有改变构造、参数或核对公式。已保留当前稿，并跳过重复试建。请指定要调整的部位，或换一种构造。')
        elif inspect and entry['request']==inspect['request'] and len(s.get('calls',[]))>entry.get('prior_calls',-1):
            entry.update(status='diagnosis',goal='answer',mode='diagnose',answer=inspect['summary'],questions=inspect.get('questions',[]),clarifications=inspect.get('clarifications',[]),ask_id=inspect.get('ask_id'))
        elif s.get('error'):entry.update(status='failed',answer=public_error(s['error']))
        else:
            entry.update(status='clarify' if s['stage']=='clarify' else 'proposal',mode=a.get('mode',entry.get('mode')))
            solution(entry,a.get('design'))
            entry.update(ask_id=a.get('ask_id'),continuing=a.get('continue_after_answer',False),goal=a.get('goal',entry.get('goal')),building=a.get('step')=='build')
        if len(s.get('calls',[]))>entry.get('prior_calls',0):
            related=s['calls'][entry.get('prior_calls',0):];call=related[0]
            entry['usage']={k:sum(int((c.get('usage') or {}).get(k) or 0) for c in related) for k in
                            ('input_tokens','output_tokens','cached_input_tokens','cache_write_input_tokens','reasoning_output_tokens')}
            entry['model']=call.get('model','')
            entry['transport']=call.get('transport');entry['segments']=sum(x.get('segments',0) for x in related)
            entry['formatRetries']=sum(int(c.get('format_retries') or 0) for c in related)
            evidence=call.get('trace') or {}
            if not evidence and entry.get('repair') and a.get('trace',{}).get('retry_from_candidate'):
                evidence=a['trace'];entry['resumed_candidate']=True
            reviewed=evidence.get('rehearsal')
            entry['manuals']=list(dict.fromkeys(evidence.get('manuals',[])+(reviewed or {}).get('manuals',[])))
            if reviewed:
                entry['autoRepairs']=reviewed.get('edits',reviewed['requests'])+int(bool(evidence.get('inventory_mismatch') or evidence.get('missing_delivery')))
                entry['autoInspections']=reviewed.get('inspections',0)
                entry['autoEstimates']=reviewed.get('estimates',0)
                entry['localFits']=sum(len(c.get('trials',[])) for c in reviewed['attempts'])
                entry['repaired']=reviewed['success']
                entry['corrections']=[]
                for c in reviewed['attempts']:
                    if c['check'].get('ok'):continue
                    action=c.get('action','')
                    label=('未采用' if c.get('rejected') else dict(inspect='查证',derive='复核外形公式',patch='修改',rebuild='重建',
                           need_choice='待确认',local_fit='调间隙',local_motion='校正运动').get(action,'检查'))
                    entry['corrections'].append(dict(issue='' if c.get('reused') else public_error(c['check'].get('error','')),
                        kind=label,change=public_error(c.get('rejected') or c.get('result','')),
                        tools=[q['tool'] for q in c.get('tools',[])]))
                if evidence.get('missing_delivery'):
                    entry['corrections'].insert(0,dict(issue=evidence['missing_delivery'],change='补齐可执行的构造和检查项。',ok=True))
                if evidence.get('inventory_mismatch'):
                    entry['corrections'].insert(0,dict(issue=evidence['inventory_mismatch'],change='按原要求重新分件。',ok=True))
    elif a.get('report') and s['stage']=='preview':
        report=a['report'];actual=report.get('actual',{});e=report.get('execution',{})
        hard=report.get('criteria',{}).get('required',{});rows=hard.get('rows',[])
        if report.get('assembly'):
            made=report['assembly']
            verified=[p for p in made.get('interfaces',[]) if p['kind'] not in ('surface','unverified')]
            external=[p for p in verified if p['kind']=='external_support']
            entry['assembly']=dict(supports=len({p[k] for p in external for k in ('a','b')}),joints=len(verified)-len(external),hardware=sum(bool(p.get('hardware')) for p in verified),
                                   sizes=list(dict.fromkeys(p['metric'] for p in verified if p.get('metric'))),latch=any(p['kind']=='snap_stop' for p in verified),pegs=sum(p['count'] for p in verified if p['kind']=='pegs'),
                                   count=made['count'],definitions=made['definitions'],motions=len(made['motions']),
                                   spins=len(made.get('spins',[])),sampled=any(m['sampled'] for m in made['motions']),
                                   kept=len(made.get('retained',{})),waiting=sum(not a['touching'] and not a.get('external_support') for a in made['connections']))
        entry['tests']=[dict(label=q['label'],state=q['state'],message=q['message']) for q in rows if q.get('source')=='nominal']
        entry.update(status='blocked' if s.get('error') else 'built',build=a.get('build'),title=a.get('design',{}).get('title'),
            actual=actual,deviations=review.deviations(report),reuse=e.get('reused'),verified=len(rows),verdict=hard.get('state'),
            answer=public_error(s.get('error')) if s.get('error') else report.get('criteria',{}).get('physical_limit',''))
    else:entry.update(status='failed',answer=public_error(s['error']))
    if entry['status'] in ('failed','blocked') and s.get('issue'):
        entry['cause']=s['issue']['name'];entry['hint']=s['issue']['hint']
    if entry['op']=='build':
        if a.get('receipt') and entry.get('build')==a.get('build'):
            entry['receipt']=deepcopy(a['receipt'])
        corrections=s.get('build_attempts') or []
        if corrections:
            reviews=[c.get('review',{}) for c in corrections]
            entry['autoRepairs']=sum(r.get('edits',r.get('requests',0)) for r in reviews)
            entry['autoInspections']=sum(r.get('inspections',0) for r in reviews)
            entry['manuals']=list(dict.fromkeys(k for r in reviews for k in r.get('manuals',[])))
            entry['corrections']=[dict(issue=public_error(c['issue']),
                change='重新生成并回读文件。' if c['action']=='regenerate' else '按最终实测结果修正构造并复查。',
                ok=entry['status']=='built') for c in corrections]
            calls=s['calls'][entry.get('prior_calls',len(s['calls'])):]
            entry['usage']={k:sum(int((c.get('usage') or {}).get(k) or 0) for c in calls)
                            for k in ('input_tokens','output_tokens','cached_input_tokens','reasoning_output_tokens')}
    entry['outcome']=('stopped' if entry['status']=='stopped' else
                      'blocked' if entry['status'] in ('failed','blocked','plan_error','unchanged') else
                      'waiting' if entry.get('questions') else
                      'building' if entry.get('building') else
                      'verified' if entry['status']=='built' else 'delivered')
    entry.pop('prior_calls',None)
    return entry

def initial(s):
    """One-time conversion of existing records, without inferring undocumented intermediate steps."""
    rows=[]
    for v in s['history']+([s['draft']] if s.get('draft') else []):
        historical=v.get('number');turns=v.get('requests',[]) if historical else s.get('turns',[])
        user=[x for x in turns if x.get('request') and x.get('request')!='手动改参' and x.get('outcome')!='stopped']
        row=dict(op='legacy',id=token(),at=v.get('at') or s.get('modified'),status='saved' if historical else 'proposal',
            request=user[-1]['request'] if user else '',number=historical,build=v.get('build'),
            sources=assets.brief([f for t in turns for f in (t.get('files') or ([t['source']] if t.get('source') else []))]))
        solution(row,v.get('design'));rows.append(row)
    return rows

def note(s,b):
    op=b.get('op');a=current(s)
    row=dict(id=token(),op=op,status='action',at=now())
    if op=='save':row.update(number=a['number'],build=a['build'],title=a['design']['title'],status='saved')
    elif op=='sample':
        row.update(status='proposal',request='试用'+a['design']['title'],local_example=True)
        solution(row,a['design'])
    elif op=='decision':
        x=s['decisions'][-1];row.update(answer=('撤回决定' if x['kind']=='remove' else '更新决定' if x.get('previous') else '保留决定')+' · '+x['label'])
    elif op in ('assign_condition','release_condition'):row.update(answer=s['turns'][-1]['request'])
    elif op=='restore':row.update(answer='已将 V'+str(b.get('number')).zfill(2)+' 载入为候选，沿用当前保护条件。')
    elif op=='discard':row.update(answer='已返回试调前的提案。' if b.get('returning') else '已放弃本轮，恢复到上次保存的版本。' if a else '已放弃本轮。')
    elif op=='adopt':row.update(answer='已采用这份试调，等待确认保存。')
    elif op=='targets':row.update(answer='更新了核对清单 · '+str(len(a['rules'].get('targets',[])))+' 项，需重新核验。')
    elif op=='table':row.update(answer='已为当前特征保留设计表。')
    else:return None
    return row

def change(s,payload,command,stream,active):
    if s['stage'] in active and payload['stage'] not in active:
        pending=s.get('pending_action')
        if pending:
            entry=finish(payload,pending,stream,not payload.get('job'))
            payload['pending_action']=None
        else:return
    elif payload['stage'] not in active and command:
        entry=note(payload,command)
        if not entry:return
    else:return
    prior=s.get('dialogue',[])
    if entry.get('automatic') and entry['op']=='build' and prior and prior[-1].get('building'):
        # A proposal and its following kernel work belong to the same user request.
        origin=prior[-1]
        entry['request_id']=origin['id']
        if entry.get('outcome')=='verified':
            import milestones
            summary=milestones.delivered(origin,entry)
            if summary:origin=dict(origin,answer=summary)
        prior=prior[:-1]+[dict(origin,building=False,outcome=entry['outcome'],result_id=entry['id'])]
    payload['dialogue']=prior+[entry]

def deliver(handler,stream,after):
    """A snapshot includes all public steps so reloads can resume without a long event backlog."""
    handler.send_response(200)
    handler.send_header('Content-Type','application/x-ndjson; charset=utf-8')
    handler.send_header('Cache-Control','no-store, no-transform')
    handler.send_header('X-Content-Type-Options','nosniff')
    handler.send_header('Connection','close')
    handler.end_headers();handler.close_connection=True
    try:
        while True:
            state=stream.snapshot(after) if stream else dict(done=True)
            handler.wfile.write((json.dumps(state,ensure_ascii=False,separators=(',',':'))+'\n').encode())
            handler.wfile.flush()
            if state['done']:break
            after=state['seq']
    except (OSError,ValueError):pass
