"""M1 owns transitions. M2 persists the active proposal separately from accepted revisions."""
from pathlib import Path
from copy import deepcopy
from threading import Thread,RLock
import os,json,uuid,re,time,hashlib,base64
import model_api,provider_settings,geometry,criteria,capabilities,memory,variants,samples,execution,assets,timeline,review,visual_input,visual_evidence
from design_kit import trial_view,task_control
import outcome,decision_flow,commitments,foresight,planning,companion,previews,agent_loop,context_pack,milestones,requirement_state
from geometry import demand
ROOT=Path(os.environ.get('SCA_PROJECTS_DIR') or provider_settings.home()/'designs').resolve()
GUARD=RLock()
ACTIVE={'modeling','building','exporting','checking'}
def uid():return uuid.uuid4().hex
def read(p):return json.loads(p.read_text(encoding='utf8'))
def write(p,value):
    # Windows can briefly deny replacement while a reader or search index holds the old file.
    # Keep the previous revision intact, retry the local rename only, never the model request.
    tmp=p.with_name('.'+p.name+'.'+uid()+'.tmp')
    body=json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)
    try:
        tmp.write_text(body,encoding='utf8')
        for delay in (.018,.045,.095,.18,.38,.65,0):
            try:
                os.replace(tmp,p)
                return
            except PermissionError as exc:
                if not delay or getattr(exc,'winerror',None) not in (5,32,33):raise
                time.sleep(delay)
    finally:
        try:tmp.unlink(missing_ok=True)
        except OSError:pass
def now():return time.strftime('%Y-%m-%d %H:%M:%S')
def blank():
    return dict(id=uid(),title='新设计',stage='empty',revision=0,modified=now(),history=[],draft=None,locks={},turns=[],error='',calls=[],job='')
def latest(s):return s['history'][-1] if s['history'] else None
def current(s):return s['draft'] or latest(s)
def plain_followup(s,b):
    """Never consume added files, edits or answers as a shortcut."""
    if (not current(s) or decision_flow.prompt_id(s) or b.get('mode','revise')!='revise'
            or b.get('delivery','auto')=='proposal' or (b.get('surface') or {}).get('values')
            or any(b.get(k) for k in ('files','image','document','face','inspiration','ideas','repair','methods','release'))):
        return ''
    return str(b.get('text','')).strip()

def local_rebuild(s,b):
    if s.get('error'):return False
    text=plain_followup(s,b)
    return bool(outcome.RECHECK.fullmatch(text) or
                s.get('stage')=='proposed' and re.fullmatch(r'(?:确认|按这个方案|就按这版|继续|请继续|接着做)[吧。！! ]*',text))

def starting_point(s):
    """One return point for the entire temporary branch, including an unsaved proposal."""
    if s.get('trial_origin'):return s['trial_origin']
    if not s.get('draft') or s['draft'].get('mode')=='compare':return None
    return deepcopy({k:s.get(k) for k in ('draft','locks','turns','title','stage','error','issue','inspection','recovery')})
def effective(s):
    return commitments.merge((current(s) or {}).get('rules'),memory.active(s))
def invalidated(s,a,rules):
    copy=deepcopy(a)
    copy.update(rules=rules,build='',report=None,mode=a.get('mode','revise') if s['draft'] else 'revise')
    copy.pop('hashes',None);copy.pop('number',None)
    if not s['draft']:copy['preserve']=[]
    rec=s.get('recovery')
    if a.get('build') and a.get('hashes') and (a.get('report') or {}).get('pair',{}).get('ok'):
        rec=dict(hashes=a['hashes'],sdk=a['report']['execution']['sdk'],pair_ok=True,build=a['build'])
    return dict(draft=copy,stage='clarify' if a['design'].get('questions') else 'proposed',
                error='',issue=None,inspection=None,recovery=rec)
def artifact(s,build):
    origin=(s.get('trial_origin') or {}).get('draft')
    for a in s['history']+([s['draft']] if s['draft'] else [])+([origin] if origin else []):
        if build and a.get('build')==build:return a
    raise ValueError('没有找到该版本。')
def values(d):return {a['id']:a['value'] for a in d['parameters']}
def check_locks(d,locks,rules=None):
    params=values(d)
    for k,v in locks.items():demand(k in params and params[k]==v,'提案改动了锁定参数 '+k+'。请先恢复其值，或在原方案中解除锁定。')
    for k,limit in (rules or {}).get('limits',{}).items():
        label,unit=limit['label'],limit['unit']
        demand(k in params and any(p['id']==k and p['unit']==unit for p in d['parameters']),
               label+' 的参数或单位发生变化。请保留原参数，或先调整范围。')
        lo,hi=limit['min'],limit['max']
        demand(lo<=params[k]<=hi,f"{label} 提议值 {params[k]:g} 超出允许范围 {lo:g} 至 {hi:g} {unit}。请在范围内调整。")
def entry(design,locks,rules=None,mode='revise'):
    requirement_state.sync(design,rules=rules)
    return dict(design=design,build='',report=None,at=now(),locks=deepcopy(locks),rules=deepcopy(rules or {}),mode=mode)
def verify_scope(candidate,report):
    protected=candidate.get('rules',{}).get('holes',[])
    if protected:
        try:face_guard(protected,report)
        except ValueError:
            raise ValueError('保护的原孔发生变化。请保留原孔直径和位置，或返回原版本调整保护范围。') from None
    face_guard(candidate.get('preserve',[]),report)
def compressed(report):
    return {k:v for k,v in report.items() if k!='faces'} if report else None
def face_guard(before,report):
    for f in before:
        demand(any(g['type']==f['type'] and abs(g.get('diameter',0)-f['diameter'])<0.05 and max(abs(x-y) for x,y in zip(f['bbox'],g['bbox']))<0.05 for g in report['faces']),'保留项核对失败。除所选孔段以外的内圆柱面有变化，请调整提案。')
def verify_files(folder,a):
    demand(a['build'] and a.get('report') and a['report']['valid'],'请先重建并核验此设计。')
    criteria.guard(a)
    if a['design'].get('interface_policy'):
        proofs=a['report'].get('assembly',{}).get('interfaces',[])
        from design_kit import joinery
        aux=joinery.hardware_ids(a['design'])
        measured={k for q in proofs for k in q.get('hardware',{}).values()}
        demand(aux==measured and {(p['id'],p['parent']) for p in a['design']['components'][1:] if p['id'] not in aux} <= {(p['a'],p['b']) for p in proofs} and all(p.get('kind') not in ('unverified',None) for p in proofs),
               '连接检查记录不完整，请重新试建后再导出。')
    for name,digest in a['hashes'].items():
        demand(hashlib.sha256((folder/name).read_bytes()).hexdigest()==digest,'构建文件已改变，请重新生成后再导出。')

def export_entry(project,request):
    from design_kit import model_state
    state=project.s
    saved=next((entry for entry in reversed(state['history'])
                if entry['build']==request.get('build') and entry['number']==request.get('number')),None)
    demand(saved is not None,'只可导出已核验并保存的版本。')
    if 'model_reference' in request:model_state.validate(state,request['model_reference'],saved)
    verify_files(project.dir/saved['build'],saved)
    return saved

def preflight(d,rules):
    graph={}
    geometry.compile_design(d,graph)
    criteria.precheck(d,rules)
    return graph

def refs(directory,state):
    result=[]
    for a in ([state['draft']] if state['draft'] else [])+list(reversed(state['history'])):
        rep=a.get('report') or {};exe=rep.get('execution',{})
        if a.get('build') and a.get('hashes'):
            result.append((directory/a['build'],dict(hashes=a['hashes'],sdk=exe.get('sdk'),
                          pair_ok=(rep.get('pair') or {}).get('ok'))))
    rec=state.get('recovery')
    if rec:result.insert(0,(directory/rec['build'],rec))
    return result

def produce_verified(directory,draft,base,refs,force,watch,progress,continuation,log):
    """Only a fresh assistant candidate may be revised; manual builds can regenerate failed files once."""
    import prebuild
    design=draft['design'];rules=draft.get('rules',{})
    previous=continuation.get('previous') or (base.get('hashes',{}).get('mesh.bin') if base else None)
    remaining=continuation.get('remaining',0)
    regenerated=False
    seen=set()
    while True:
        target=uid();folder=directory/target
        try:
            graph=preflight(design,rules)
            watch.announce('waiting_kernel')
            r=geometry.build(design,folder,progress,watch,rules=rules,references=refs,force=force)
            watch.announce('scope_check',reused=r['execution']['reused'])
            verify_scope(draft,r)
            names=['model.py','model.scadpkg','model.step','verification.json','mesh.bin']
            if design.get('components'):
                names.extend(p.name for p in sorted(folder.glob('unit[0-9]*.py')))
            if not all((folder/name).is_file() for name in names):
                raise outcome.DeliveryError('这次构建缺少模型文件或预览。')
            hashes={n:execution.digest(folder/n) for n in names}
            requirement_state.observe(design,r,target,hashes)
            entry=dict(draft,design=design,build=target,report=r,hashes=hashes,graph=graph)
            watch.announce('verifying_output')
            entry['receipt']=outcome.check(folder,entry,previous,continuation.get('targets',[]))
            hard=r['criteria']['required']
            if hard['state'] not in ('pass','none'):
                error='已确认的要求尚未通过。'+criteria.explanation(hard)
                if not remaining or error in seen:
                    return entry,error,dict(code='requirement',name='实物与要求不符',hint='可以查看候选，暂时不能保存。',retry='inspect')
                raise outcome.DeliveryError(error,'requirement')
            verify_files(folder,entry)
            task_control.observe(watch,'checking',prebuild.geometry_key(design),dict(ok=True))
            milestones.publish(watch,'file','已重新打开 STEP，核对了模型文件和预览。')
            return entry,'',None
        except (ValueError,ArithmeticError) as exc:
            task_control.active(watch)
            task_control.observe(watch,getattr(exc,'stage','checking'),prebuild.geometry_key(design),
                                 dict(ok=False,kind=getattr(exc,'kind','') or type(exc).__name__,
                                      detail=getattr(exc,'meta',None) or getattr(exc,'problem',None)))
            message=str(exc)[:640]
            issue=variants.explain_failure(exc,getattr(exc,'stage','checking'))
            reason=issue['code']
            if (folder/'model.scadpkg').is_file() and (folder/'model.py').is_file():
                exc.recovery=dict(hashes={nm:execution.digest(folder/nm) for nm in ('model.py','model.scadpkg')},
                                  sdk=geometry.SDK,build=target,pair_ok=False)
            if message in seen:raise
            seen.add(message)
            if reason in ('output','export','uncertain') and not regenerated:
                milestones.publish(watch,'problem','导出结果还不能确认，正在用原构造重新生成文件。')
                watch.announce('recreating_output')
                log['steps'].append(dict(action='regenerate',issue=message))
                regenerated=True;force=True
                continue
            if not remaining or reason not in ('kernel','result','geometry','call','unchanged','requirement'):raise
            if design.get('manual_override') or (design.get('interface_policy') or {}).get('locked'):raise
            from design_kit import joinery
            import prebuild
            raw=joinery.base_layout(design)
            context=continuation['context']
            if (context.get('on_canvas') or {}).get('changes'):raise
            failed=dict(ok=False,error=message,kind='final_check',stage=getattr(exc,'stage','checking'))
            def guard(candidate):
                check_locks(candidate,draft['locks'],rules)
                problem=outcome.verify_targets(continuation.get('targets',[]),candidate)
                if problem:raise ValueError(problem)
            watch.announce('correcting_result')
            improved,reviewed,extra=prebuild.resolve(raw,context,rules,watch,model_api.infer,guard,limit=remaining,known_issue=failed)
            log['calls'].extend({**c,'at':now(),'task':'repair_result'} for c in extra)
            log['steps'].append(dict(action='repair_result',issue=message,review=reviewed))
            remaining-=max(1,reviewed['requests'])
            if not reviewed['success']:raise prebuild.failure(reviewed) from exc
            if prebuild.geometry_key(improved)==prebuild.geometry_key(design):raise
            guard(improved)
            design=improved;force=True

class Project:
    def __init__(self,state):
        self.control_budget=None
        self.s=state;self.dir=ROOT/state['id'];self.proc=None;self.stream=None;self.command=None;self.amend_input=None;self.resume_input=None
        if 'dialogue' not in state:state['dialogue']=timeline.initial(state)
        self.dir.mkdir(parents=True,exist_ok=True)
        a=state.get('draft')
        if state['stage']=='preview' and a and not (a.get('report') or {}).get('pair',{}).get('ok'):
            # Re-check an unsaved pre-1.1 candidate on the next build. Do not rewrite a user's file just by opening it.
            a.update(build='',report=None);a.pop('hashes',None);state['stage']='proposed'
        if state['stage'] in ACTIVE:
            self.update(stage='failed',job='',draft=state.get('before_trial',state['draft']),turns=memory.update_turns(state,state.get('job'),'stopped'),
                        error='上一次运行中断，可以从已试建的部件继续。' if state.get('workpoint') else '上一次运行中断，保留了原有版本。请重新提交。',issue=None)
    def update(self,**args):
        s=self.s
        payload=dict(s,**args,revision=s['revision']+1,modified=now())
        if s.get('plan_resume') and payload['stage'] not in ACTIVE:
            # Cancellation, restart, and network errors in a read-only plan must leave the design usable.
            problem=payload.get('error','')
            payload.update(s['plan_resume'],plan_resume=None,plan_error=problem)
        if payload['stage'] not in ACTIVE and (payload.get('draft') or {}).get('mode')!='compare':
            payload['trial_origin']=None
        if self.command and self.command.get('op') in ('save','discard','restore','sample'):
            payload.update(repairs=0,retries=0,workpoint=None,blocked_draft=None,task_checkpoint=None,repairpoint=None)
        if payload['stage'] in ('preview','clarify','proposed','saved') and not payload.get('error'):payload['blocked_draft']=None
        if payload['stage'] not in ACTIVE and 'before_trial' in s:
            payload.pop('before_trial',None)
        from design_kit import model_state
        payload['model_state']=model_state.project(payload)
        timeline.change(s,payload,self.command,self.stream,ACTIVE)
        previews.capture(s,payload,ACTIVE)
        write(self.dir/'project.json',payload)
        if 'before_trial' not in payload:s.pop('before_trial',None)
        ended=s['stage'] in ACTIVE and payload['stage'] not in ACTIVE
        s.update(payload)
        if ended:
            if self.stream:self.stream.finish()
            self.proc=None
    def public(self):
        s=deepcopy({k:v for k,v in self.s.items() if k not in ('preview_book','workpoint','blocked_draft','task_checkpoint','repairpoint')})
        from design_kit import model_state
        s['model_state']=model_state.project(self.s)
        s['model_reference']=model_state.reference(self.s)
        candidate=current(s)
        inspected=(s.get('inspection') or {}).get('visual_evidence')
        bundle=inspected or ((candidate or {}).get('trace') or {}).get('visual_evidence')
        if bundle:
            manifest={'images':bundle['images']} if inspected else visual_evidence.latest_manifest(self.s)
            observations=visual_evidence.view(bundle,(candidate or {}).get('design',{}),manifest,self.s['id'])
            s['visual_evidence']=visual_evidence.realization(observations,s['model_state'],model_state.artifact(candidate))
        if self.s.get('workpoint') and s['stage']=='failed':s['can_resume']=True
        if self.amend_input and s['stage']=='modeling':s['can_amend']=True
        s['previews']=previews.listing(self.s)
        s["repair_limit"]=review.REPAIR_LIMIT
        if self.stream and s['stage'] in ACTIVE:s['activity']=self.stream.snapshot()
        if s.get('error'):s['error']=timeline.public_error(s['error'])
        if '几何差值与体积变化不一致' in s.get('error',''):
            s['issue']=variants.explain_failure(ValueError(s['error']),'checking')
            s['error']='上次核验时，几何差与体积读数不一致。尚不能确定是导出问题。'
        for item in s['history']:
            item['model_reference']=model_state.reference(self.s,item)
            item['report']=compressed(item['report'])
        s['active_decisions']=memory.active(s)
        s['effective_rules']=effective(s)
        origin=s.pop('trial_origin',None)
        if origin and (s.get('draft') or {}).get('mode')=='compare':
            old=origin['draft']
            s['trial_reference']=dict(build=old.get('build'),design=old['design'],report=compressed(old.get('report')))
        s['awaiting']=decision_flow.prompt_id(s)
        s['sources']=memory.sources(s)
        s['table']=''
        a=current(s)
        if s.get('next_plan') and s['next_plan'].get('basis')!=planning.basis(s,a):s.pop('next_plan')
        s.pop('plan_resume',None)
        s.pop('plan_error',None)
        if a and not a['design'].get('questions') and a['design'].get('features'):
            shown=trial_view.shown(a)
            if shown is not a['design']:
                a['design']=deepcopy(shown)
                a['graph']={}
                s['trial_only']=True
                s['trial_note']=trial_view.status(self.s)
            if a['design'].get('readouts'):
                from design_kit.repair_checks import readings
                try:s['readouts']=readings(a['design'])
                except (KeyError,ValueError,TypeError,ArithmeticError,SyntaxError):pass
            s['controls']=foresight.controls(a['design'],s['effective_rules'])
            s['table']=s.get('tables',{}).get(variants.key(a['design']),'')
            if not a.get('graph'):
                try:
                    graph={};geometry.compile_design(a['design'],graph);a['graph']=graph
                except Exception:pass
        s.pop('tables',None);s.pop('attachments',None);s.pop('before_trial',None)
        return s
    def live(self,job):return self.s['job']==job and self.s['stage'] in ACTIVE
    def run(self,job,work,provider=None,budget=None):
        def ensure_active():
            if not self.live(job):raise task_control.Cancelled()
        def save_control():
            with GUARD:
                ensure_active()
                old=self.s.get('task_checkpoint')
                if old:self.s['task_checkpoint']=task_control.checkpoint(old['basis'],self.s['stage'],watch.budget)
                write(self.dir/'project.json',self.s)
        def progress(stage):
            with GUARD:
                ensure_active()
                if self.stream:self.stream.add(stage)
                if stage!=self.s['stage']:
                    self.update(stage=stage)
                    save_control()
                    if stage=='exporting':publish('file','实体已建好，正在导出 STEP。')
                    elif stage=='checking':publish('file','正在重新打开导出的 STEP，核对形状和尺寸。')
        def watch(proc):
            with GUARD:
                if self.live(job):self.proc=proc
                else:
                    if proc is not None and proc.poll() is None:proc.kill()
                    raise task_control.Cancelled()
        def announce(phase,**info):
            with GUARD:
                ensure_active()
                if self.stream:self.stream.add(phase,**info)
        def reference(row,receipts,context):
            # A real drawing survives cancellation or an unsuccessful build in this dialogue.
            with GUARD:
                ensure_active()
                if self.resume_input is not None:
                    self.resume_input.update(inspiration=dict(id=row['id'],index=0))
                pending=dict(self.s['pending_action'],reference_id=row['id'],context=timeline.info_for_context(context),
                             prior_calls=len(receipts))
                self.update(pending_action=pending,calls=list(receipts),dialogue=self.s['dialogue']+[row])
        def publish(kind,text):
            with GUARD:
                ensure_active()
                if self.stream and self.stream.publish(kind,text):
                    self.s['pending_action']['notes']=self.stream.snapshot()['notes']
                    write(self.dir/'project.json',self.s)
        def checkpoint(state):
            with GUARD:
                ensure_active()
                self.s['workpoint']=dict(deepcopy(state),request=(self.resume_input or {}).get('text') or self.s['pending_action']['request'],
                                        inputs=deepcopy(self.resume_input or {}),
                                        guard=criteria.identity([self.s['locks'],effective(self.s),memory.active(self.s)]))
                save_control()
        def repair_checkpoint(point):
            with GUARD:
                ensure_active()
                self.s['repairpoint']=deepcopy(point)
                save_control()
        def before_send(wait=330):
            with GUARD:
                ensure_active()
                try:return watch.budget.spend(wait)
                finally:save_control()
        watch.budget=budget or agent_loop.Budget()
        watch.before_send=before_send
        watch.publish=publish
        watch.checkpoint=checkpoint
        watch.ensure_active=ensure_active
        watch.save_control=save_control
        watch.repair_checkpoint=repair_checkpoint
        watch.repair_point=deepcopy(self.s.get('repairpoint'))
        watch.reference=reference
        watch.announce=announce
        # Never put credentials in job state, the prompt, a receipt, or a project file.
        watch.provider=provider
        from design_kit import local_work
        watch.desk=getattr(watch.budget,'desk',None)
        watch.desk_problem=''
        if watch.desk is None:
            try:watch.budget.desk=watch.desk=local_work.begin(self.s,job)
            except (OSError,ValueError,KeyError) as err:watch.desk_problem='本地工作区不可写。'+str(err)[:146]
        try:
            result=work(progress,watch)
            task_control.active(watch)
            if watch.desk:
                candidate=result.get('blocked_draft') or result.get('draft') or {}
                try:
                    with GUARD:
                        ensure_active()
                        local_work.archive(watch.desk,{} if result.get('error') else candidate,self.dir,(candidate.get('trace') or {}).get('rehearsal'))
                except (OSError,ValueError,KeyError,TypeError) as exc:
                    watch.desk_problem='本机对话已保留，但未能同步到工作区。'+str(exc)[:126]
                if candidate and (not candidate.get('build') or not result.get('error')):
                    candidate.setdefault('trace',{})['local_run']=watch.desk.directory.name
                if watch.desk.actions or candidate and candidate.get('design'):
                    result['latest_local_run']=watch.desk.directory.name
                if candidate and watch.desk.actions:
                    candidate.setdefault('trace',{})['workspace_tools']=deepcopy(watch.desk.actions)
            if watch.desk_problem:publish('scope',watch.desk_problem)
            with GUARD:
                if self.live(job):
                    save_control()
                    result.setdefault('turns',memory.update_turns(self.s,job,'returned'))
                    proceed=result.pop('continue_build',False)
                    keep_after_check=result.pop('keep_after_check',False)
                    self.update(**result)
                    if keep_after_check:
                        # Only an explicit "核验并保存" can ask to keep this exact build.
                        try:
                            self.action(dict(op='save',revision=self.s['revision'],keep_trial=True))
                        except Exception as exc:
                            self.update(error='这版还没有保存。'+str(exc)[:340])
                    if proceed:
                        try:
                            self.action(dict(op='build',revision=self.s['revision'],mode=current(self.s)['mode'],automatic=True),
                                        continuation=(watch.provider,proceed,watch.budget))
                        except Exception as exc:
                            # The proposal job already ended. Do not lose a failed hand-off behind live(job).
                            message='没能开始实体构建。'+str(exc)[:320]
                            rows=deepcopy(self.s['dialogue'])
                            if rows and rows[-1].get('id')==job:rows[-1].update(status='failed',answer=message,outcome='blocked',building=False)
                            self.update(stage='failed',error=message,issue=variants.explain_failure(exc,'building'),
                                        dialogue=rows,turns=memory.update_turns(self.s,job,'failed'))
        except Exception as exc:
            with GUARD:
                if self.live(job):
                    save_control()
                    issue=variants.explain_failure(exc,self.s['stage'])
                    self.update(stage='failed',error=str(exc)[:1250],issue=issue,
                        turns=memory.update_turns(self.s,job,'failed'),recovery=getattr(exc,'recovery',None))
    def launch(self,stage,work,entry,provider=None,budget=None,amend_input=None,resume_input=None,resume_control=False,**kw):
        state=dict(self.s,**kw)
        basis=criteria.identity([{k:entry.get(k) for k in ('op','request','mode','delivery','sources','answer_to')},
                                 (current(state) or {}).get('design'),state['locks'],effective(state),memory.active(state),geometry.SDK])
        old=self.s.get('task_checkpoint')
        recovered=task_control.restore(old,basis) if resume_control and old else None
        budget=budget or agent_loop.Budget(recovered)
        self.control_budget=budget
        job=uid()
        self.amend_input=amend_input
        self.resume_input=deepcopy(resume_input or amend_input)
        entry=dict(entry,id=job,prior_calls=len(self.s['calls']))
        if provider:entry.update(model=provider.model,provider=provider.name)
        self.stream=timeline.Live(job,'queued' if stage=='building' else 'context')
        if kw.get('turns') and kw['turns'][-1].get('outcome')=='running':kw['turns'][-1]['job']=job
        self.update(stage=stage,error='',issue=None,job=job,pending_action=entry,
                    task_checkpoint=task_control.checkpoint(basis,stage,budget),repairpoint=self.s.get('repairpoint') if recovered else None,**kw)
        Thread(target=self.run,args=(job,work,provider,budget),daemon=True).start()
    def action(self,b,*,continuation=None):
        with GUARD:
            self.command={k:b.get(k) for k in ('op','number','key')}
            try:return self._act(b,continuation)
            finally:self.command=None
    def _act(self,b,continuation=None,previous_parts=None):
        s=self.s;op=b['op'];a=current(s)
        if continuation is None and op!='stop':
            from design_kit import model_state
            model_state.validate_edit(s,b)
        if op in ('generate','amend','progress') and (a or s['stage'] in ACTIVE or s.get('error')) and trial_view.question(b) and not decision_flow.prompt_id(s):
            message=trial_view.status(s,self.stream)
            if s['stage'] in ACTIVE:
                if self.stream:self.stream.publish('scope',message)
            else:
                demand(s['revision']==b.get('revision'),'这份设计已经更新，请刷新页面。')
                at=now()
                row=dict(id=uid(),request=b.get('text',''),op='generate',status='diagnosis',mode='diagnose',goal='answer',
                         at=at,ended=at,model='工作台',answer=message,local_status=True)
                # A read-only answer must not invalidate an in-flight preview or any parameter edits.
                payload=dict(s,dialogue=s.get('dialogue',[])+[row],modified=at)
                write(self.dir/'project.json',payload);s.update(payload)
            return
        if op=='progress':raise ValueError('请先处理当前的确认问题。')
        if op=='amend':
            demand(self.amend_input and s['stage']=='modeling' and s['job']==b.get('job'),'本轮已转到下一步，补充内容仍在输入框。')
            new=str(b.get('text','')).strip()
            demand(new and len(new)<=3000,'请简要说明对当前设计的补充。')
            provider_settings.selected(b.get('provider_revision'))
            merged=self.amend_input['text']+'\n用户补充（与上文冲突时以这条为准）\n'+new
            demand(len(merged)<=12000,'补充后超过了输入上限。')
            restart=dict(self.amend_input,op='generate',text=merged,provider_revision=b.get('provider_revision'))
            old=self.s.get('workpoint')
            self.s['pending_action']['amended']=True
            self._act(dict(op='stop',job=s['job']))
            self.command={'op':'generate'}
            return self._act(dict(restart,revision=s['revision']),previous_parts=old)
        if op=='stop':
            demand(s['stage'] in ACTIVE and b.get('job')==s['job'],'任务已结束。')
            if self.control_budget and s.get('task_checkpoint'):
                s['task_checkpoint']=task_control.checkpoint(s['task_checkpoint']['basis'],s['stage'],self.control_budget)
            if self.proc is not None and self.proc.poll() is None:self.proc.kill()
            self.proc=None
            self.update(stage='failed',job='',issue=None,draft=s.get('before_trial',s['draft']),turns=memory.update_turns(s,s['job'],'stopped'),
                        error='本次操作已停止，已保存版本未改变。');return
        demand(s['stage'] not in ACTIVE,'本设计正在运行。可先停止本轮。')
        demand(s['revision']==b.get('revision'),'这份设计已经更新，请刷新页面。')
        rules=effective(s)
        trial=bool(s['draft'] and s['draft'].get('mode')=='compare')
        checkpoint=previous_parts
        if (op=='generate' and s.get('workpoint') and s['stage']=='failed' and b.get('mode','revise')=='revise'
            and b.get('delivery','auto')!='proposal' and not any(b.get(k) for k in ('files','face','methods','release','image','document','inspiration','surface','reply_to','repair'))
            and re.fullmatch(r'(?:请)?(?:继续|接着做|重试)[吧。！! ]*',str(b.get('text','')).strip())):
            point=s['workpoint']
            demand(point['guard']==criteria.identity([s['locks'],rules,memory.active(s)]),'当前要求已更改，请按新的条件重新建模。')
            checkpoint=point
            b={**b,**point.get('inputs',{}),'text':point['request'],'history':b.get('history',True) and point.get('inputs',{}).get('history',True)}
        if op=='generate' and local_rebuild(s,b):
            return self._act(dict(op='build',mode='compare' if trial else 'revise',revision=s['revision'],force=True))
        if op=='generate' and s.get('error') and re.fullmatch(r'(?:继续|接着|请继续|继续修正|修好再继续)[吧。！! ]*',plain_followup(s,b)):
            b=dict(b,repair=True,repair_current=True)
        if op in ('generate','plan'):
            provider=provider_settings.selected(b.get('provider_revision'))
        if planning.wants_plan(s,b,a):
            demand(a and not decision_flow.prompt_id(s),'请先回答当前问题。')
            ctx=planning.context(s,b,a,rules)
            companion.capture(s,a,b,ctx)
            basis=planning.basis(s,a);calls=list(s['calls'])
            resume={k:deepcopy(s.get(k)) for k in ('stage','error','issue','recovery','turns','inspection')}
            def plan(progress,watch):
                result,info=planning.answer(ctx,watch,basis)
                return dict(stage=resume['stage'],next_plan=result,calls=calls+[{**info,'at':now(),'task':'next_plan'}])
            entry_info=dict(op='plan',mode='diagnose',request=ctx['request'],at=now(),context=timeline.info_for_context(ctx))
            self.launch('modeling',plan,entry_info,provider=provider,plan_resume=resume,plan_error='');return
        if op=='decision':
            decisions=memory.event(s,b)
            fresh=commitments.merge(rules,memory.active(dict(s,decisions=decisions)))
            if b.get('replace_condition'):
                prior=next((x for x in rules.get('obligations',[]) if x['id']==b['replace_condition'] and x['origin']=='request'),None)
                demand(prior and decisions[-1].get('binding',{}).get('key')==prior['binding']['key']
                       and decisions[-1].get('condition'),'原要求或核对对象已变化，请重新选择。')
                fresh['obligations'].remove(prior)
                decisions[-1]['replaces']=prior['id']
            refresh=invalidated(s,a,fresh) if a and fresh!=rules else {}
            self.update(decisions=decisions,**refresh);return
        if op in ('assign_condition','release_condition'):
            demand(a and not a['design']['questions'],'请先完成提案。')
            rule=next((x for x in rules.get('obligations',[]) if x['id']==b.get('key') and x['origin']=='request'),None)
            demand(rule,'这条要求已经更新，请查看当前条件。')
            if op=='assign_condition':
                suggestion=rule.get('suggestion')
                ref=commitments.subject(a['design'],b.get('bind'))
                demand(suggestion and ref,'请选择这条要求对应的参数或整件尺寸。')
                cond=commitments.choice(ref,rule['text'],dict(suggestion,key=ref['key']))
                rule.pop('suggestion');rule.update(binding=ref,**cond)
                action='已明确核对对象 · '+commitments.describe(ref,cond)
            else:
                rules['obligations'].remove(rule)
                action='撤回本版数值条件 · '+rule['text']
            log=dict(id=uid(),request=action,at=now(),mode=a.get('mode','revise'))
            self.update(**invalidated(s,a,rules),turns=s['turns']+[log]);return
        if op=='sample':
            demand(a is None and b.get('key') in samples.SAMPLES,'请在空白设计中选择样件。')
            d,sheet=samples.SAMPLES[b['key']]()
            instant=b['key'] in samples.OFFLINE
            if not instant:rules.update(targets=deepcopy(d['probes']))
            draft=entry(d,{},rules)
            draft['graph']=preflight(d,rules)
            self.update(stage='proposed',draft=draft,title=d['title'],error='',issue=None,inspection=None,
                  tables={variants.key(d):sheet},turns=[dict(id=uid(),request='本地试用样件 · '+d['title'],at=now(),mode='revise')])
            if instant:self.action(dict(op='build',revision=s['revision'],automatic=True))
            return
        if op=='table':
            demand(a and not a['design']['questions'],'请先完成建模提案。')
            result=variants.inspect(a['design'],b.get('text',''),s['locks'],rules,check_locks)
            tables={**s.get('tables',{}),result['key']:result['text']}
            self.update(tables=tables);return
        if op=='targets':
            demand(a and not a['design']['questions'],'请先完成建模提案。')
            items=criteria.clean(b.get('targets',[]))
            for item in items:criteria.numbers(item,values(a['design']))
            if items==rules.get('targets',[]):return
            rules['targets']=items
            turn=dict(request='更新独立核对项，共 '+str(len(items))+' 条。',at=now(),mode='compare' if trial else 'revise',id=uid())
            self.update(**invalidated(s,a,rules),turns=s['turns']+[turn]);return
        if op=='single':
            change=memory.restore_value(s,b)
            b=dict(b,values=change,mode='compare',borrowed=dict(version=b['number'],build=b['build'],key=b['key']))
            op='build'
        if op=='discard':
            if trial and s.get('trial_origin'):
                saved=deepcopy(s['trial_origin'])
                prior=saved['draft'];fresh=commitments.merge(prior.get('rules'),memory.active(s))
                if fresh!=prior.get('rules',{}):
                    saved.update(invalidated(s,prior,fresh))
                self.command['returning']=True
                self.update(**saved,trial_origin=None);return
            old=latest(s);self.update(stage='saved' if old else 'empty',draft=None,error='',issue=None,recovery=None,inspection=None,locks=old['locks'] if old else {},turns=[],title=old['design']['title'] if old else '新设计');return
        if op=='restore':
            a=deepcopy(next((v for v in s['history'] if v['number']==b.get('number') and v['build']==b['build']),None))
            demand(a is not None,'未找到对应的已保存版本。')
            # A historical model is a candidate under today's protections.
            a.update(locks=deepcopy(s['locks']),rules=rules,mode='compare' if trial else 'revise',
                     preserve=deepcopy((s['draft'] or {}).get('preserve',[])))
            check_locks(a['design'],s['locks'],rules);verify_scope(a,a['report'])
            proof=a['report'].get('criteria') or {}
            if not a['report'].get('pair',{}).get('ok') or proof.get('basis')!=criteria.basis(a['design'],rules):
                a.update(build='',report=None);a.pop('hashes',None)
            self.update(draft=a,stage='preview' if a['build'] else 'proposed',inspection=None,issue=None,recovery=None,
                    turns=[{'request':'从历史版本恢复 '+a['at'],'mode':a['mode'],'id':uid()}],error='');return
        if op in ('lock','range','holes'):
            demand(a and not a['design']['questions'],'请先补全提案。')
            locks=dict(s['locks']);k=b.get('key')
            if op=='holes':
                demand(a.get('report') and a.get('build'),'请先建模，再保护当前孔。')
                if rules.get('holes'):rules.pop('holes')
                else:
                    holes=[f for f in a['report']['faces'] if f['type']=='内圆柱面']
                    demand(holes,'尚未识别到完整内圆柱面。')
                    rules['holes']=deepcopy(holes)
            else:
                p=next((v for v in a['design']['parameters'] if v['id']==k),None)
                demand(p,'参数已改变，请检查当前提案。')
                if op=='lock':
                    if k in locks:del locks[k]
                    else:locks[k]=p['value']
                elif b.get('clear') is True:rules.get('limits',{}).pop(k,None)
                else:
                    lo,hi=geometry.numeric(b.get('min')),geometry.numeric(b.get('max'))
                    demand(lo<=p['value']<=hi,'可调范围需包含当前值。')
                    rules.setdefault('limits',{})[k]=dict(min=lo,max=hi,unit=p['unit'],label=p['label'])
            d=deepcopy(a);d.update(locks=locks,rules=rules)
            if not s['draft']:d['preserve']=[]
            check_locks(d['design'],locks,rules)
            if d.get('build') and (not (d.get('report') or {}).get('pair',{}).get('ok') or
                  (d.get('report') or {}).get('criteria',{}).get('basis')!=criteria.basis(d['design'],rules)):
                d.update(build='',report=None);d.pop('hashes',None)
            failed=(d.get('report') or {}).get('criteria',{}).get('required',{}).get('state') in ('fail','unknown')
            self.update(draft=d,locks=locks,stage='preview' if d['build'] else 'proposed',
                        error=s['error'] if failed else '',issue=s.get('issue') if failed else None);return
        if op=='adopt':
            demand(trial and s['stage']=='preview','请先完成试调和核验。')
            commitments.require_current(a,memory.active(s))
            check_locks(a['design'],s['locks'],rules);verify_scope(a,a['report']);verify_files(self.dir/a['build'],a)
            turns=deepcopy(s['turns'])
            for t in turns:
                if t.get('mode')=='compare' and t.get('outcome') not in ('stopped','failed'):t['adopted']=True
            self.update(draft=dict(a,mode='revise'),trial_origin=None,turns=turns+[dict(request='采用当前试调为待保存候选',build=a['build'])]);return
        if op=='save':
            demand(s['stage']=='preview' and s['draft'],'请先验证待保存的版本。')
            demand(not trial or b.get('keep_trial') is True,'这份试稿还没保留，请选择保存这版。')
            demand(not any(x.get('before_adoption') for x in a['design'].get('deferred',[])), '还有会改变结果的条件需要确认。')
            commitments.require_current(a,memory.active(s))
            demand((a.get('report') or {}).get('pair',{}).get('ok'),'该候选来自旧版，请重新建模完成实体核验。')
            check_locks(a['design'],s['locks'],rules);verify_scope(a,a['report']);verify_files(self.dir/a['build'],a)
            v=deepcopy(a);v.update(at=now(),requests=deepcopy(s['turns']),number=len(s['history'])+1,
                    decisions=deepcopy(memory.active(s)),saved_project=s['id'],software=review.software((a.get('trace') or {}).get('source_model','local')))
            if trial:
                v['mode']='revise'
                for turn in v['requests']:
                    if turn.get('mode')=='compare' and turn.get('outcome') not in ('failed','stopped'):
                        turn['adopted']=True
            self.update(stage='saved',history=s['history']+[v],draft=None,turns=[],title=v['design']['title'],inspection=None,issue=None,recovery=None,error='');return
        if op=='generate':
            request=str(b.get('text','')).strip()
            demand(len(request)<=12000,'描述限 1.2 万字。')
            repairing=b.get('repair') is True
            repairs=s.get('repairs',0)+1 if repairing else s.get('repairs',0) if b.get('mode')=='diagnose' else 0
            if repairing:
                demand(s.get('error') and b.get('mode')!='diagnose','当前没有可修正的失败。')
                demand(repairs<=review.REPAIR_LIMIT,'本次修正已达上限，请调整参数或补充具体要求后重新提案。')
            tickets,parts,attachment,image=assets.gather(self.dir,s,b)
            provider.check_media(image)
            ticket=tickets[0] if tickets else None
            demand(request or attachment or image,'请先描述目标或导入资料。')
            mode,delivery,answer_to=decision_flow.inbound(s,b,request,a)
            demand(mode in ('diagnose','compare','revise'),'无效的处理方式。')
            if trial and mode=='revise':mode='compare'
            bundled=(not answer_to and not repairing and not b.get('inspiration') and not b.get('ideas')
                     and mode!='diagnose' and delivery!='proposal' and outcome.draw_then_model(request))
            make_ideas=not bundled and companion.wants_ideas(b,request,answer_to)
            words=decision_flow.user_words(request) if answer_to else request
            goal=outcome.goal(words,mode,delivery,a,ideas=make_ideas,repair=repairing,selected=b.get('inspiration') or bundled)
            resume=s['stage'];resume_error=s['error'];resume_issue=s.get('issue')
            chosen=capabilities.advice(b.get('methods',[]))
            turn=dict(id=uid(),request=request,document=attachment,image=bool(image),at=now(),mode=mode,files=tickets,parts=parts,
                  delivery=delivery,answer_to=answer_to,goal=goal,repair=repairing,
                  methods=[item['id'] for item in chosen],plan_requested=b.get('plan') is True,source=ticket,outcome='running')
            context=dict(request=request,document=attachment,locked=deepcopy(s['locks']),delivery=delivery,goal=goal,
                         methods=chosen,plan_requested=b.get('plan') is True)
            if image:
                context['visual_input']=visual_input.manifest(s,tickets,image)
                turn['visual_input']=deepcopy(context['visual_input'])
            selected=companion.selection(s,b)
            if selected:
                context['chosen_direction']=selected
                turn['chosen_direction']=selected
            if image or attachment or any(t.get('image') or t.get('document') or t.get('files') for t in s['turns']):
                context['has_reference']=True
            if tickets:
                context['attached_now']=[{k:v[k] for k in ('name','id','type')} for v in tickets]
                context['file_basis']=[(t['sha'],t.get('text_sha','')) for t in tickets]
            context['use_history']=b.get('history',True) is not False
            memory.context(s,s.get('draft'),context,context['use_history'])
            decision_flow.ask_context(context,a)
            prev=latest(s)
            if prev:
                context['confirmed']=memory.design_view(prev['design'])
                context['confirmed_values']=values(prev['design'])
                context['priority']='参数表描述当前设计值。试调不是用户承诺。明确的锁定、有效决定和独立数值条件优先，除非用户明确修改了对应决定。'
            if a and s['draft']:
                context['pending']=memory.design_view(a['design'])
                if a.get('before_question'):
                    context['proposal_before_question']=memory.design_view(a['before_question'])
                    if a.get('previous_surface'):context['on_canvas']=a['previous_surface']
            if repairing:context['repair_attempt']=repairs
            context.update(mode=mode,protections=deepcopy(rules))
            blocked=s.get('blocked_draft') or {}
            if blocked and blocked.get('guard')!=criteria.identity([(a or {}).get('build'),s['locks'],rules,memory.active(s)]):blocked={}
            source=blocked or s.get('draft') or {}
            reuse_failed=bool(repairing and b.get('repair_current') is True and source and not source.get('build')
                              and not source['design'].get('questions') and source['design'].get('features') and not tickets
                              and not source['design'].get('manual_override') and not b.get('face')
                              and (source.get('trace') or {}).get('rehearsal',{}).get('success') is False)
            if repairing:
                context['failed_request']=next((decision_flow.user_words(t['request']) for t in reversed(s['turns'])
                    if t.get('request') and not t.get('repair') and t.get('outcome') not in ('stopped','running')),None)
            if reuse_failed and s.get('turns'):
                context['open_brief']=dict(request=s['turns'][0]['request'],answers=[
                    decision_flow.user_words(t['request']) for t in s['turns'][1:] if t.get('answer_to')][-8:])
            if context['use_history'] and s.get('inspection'):context['previous_diagnosis']=s['inspection']
            measured=next((v for v in (a,prev) if v and v.get('report')),None)
            if measured:
                report=measured['report']
                context['measured']={'build':measured['build'],'actual':report['actual'],
                    'holes':[f for f in report['faces'] if f['type']=='内圆柱面'][:40]}
                if report.get('assembly'):
                    assembly_info=report['assembly']
                    context['measured']['components']=[{k:p[k] for k in ('id','label','bounds','volume_mm3')} for p in assembly_info['parts']]
                    actual_links=assembly_info.get('interfaces',[])
                    if actual_links:
                        context['measured']['interfaces']=[dict(a=o['a'],b=o['b'],kind=o['kind'],note=o['summary']) for o in actual_links]
                        prior_policy=measured['design'].get('interface_policy',{})
                        if prior_policy.get('required'):
                            context['measured']['required_motion']=prior_policy['required']
                        if measured['design'].get('joinery'):
                            from design_kit import joinery
                            hardware=joinery.hardware_ids(measured['design'])
                            context['measured']['components']=[p for p in context['measured']['components'] if p['id'] not in hardware]
                            context['measured']['joint_preferences']={k:prior_policy[k] for k in ('selection','uniform','exact_parts','locked','manual') if k in prior_policy}
                            context['measured']['autofit_note']='上版有程序生成的接头。给你的特征是开孔前布局，保留原 id、连接方式、对接位置和基准，不要重复画已自动生成的紧固件、榫或孔。改连接时直接更新那一件的 joint。'
                    context['measured']['movement']=[{k:m[k] for k in ('id','axis','travel','before','sampled')} for m in assembly_info['motions']]
            if measured and measured['report'].get('bores'):
                profile=measured['report']['bores']
                context['measured']['bore_axes']=dict(total=profile['axes'],runs=profile['runs'][:16],unclassified=len(profile['unknown']))
            if s['error']:context['build_issue']=timeline.public_error(s['error'])
            if s.get('issue'):context['failure_class']=s['issue']
            if '几何差值与体积变化不一致' in s.get('error',''):
                context['failure_class']=variants.explain_failure(ValueError(s['error']),'checking')
            if b.get('observation'):context['local_preview']=str(b['observation'])[:520]
            if measured and measured.get('report',{}).get('criteria'):
                context['measured']['criteria']=measured['report']['criteria']
            keep=a.get('preserve',[]) if a and s['draft'] else []
            if b.get('release'):keep=[]
            selected_source=None
            if answer_to and a and a.get('component_scope') and not b.get('face'):
                context['component_scope']=deepcopy(a['component_scope'])
                selected_source=a.get('before_question')
            if b.get('face'):
                ref=artifact(s,b['build'])
                demand(measured and ref['build']==measured['build'],'请回到当前模型，再选择要处理的部位。')
                faces=ref['report']['faces']
                face=next(i for i in faces if i['id']==int(b['face']))
                turn['selection']=context['selected_face']=face
                turn['scope']=context['scope']=b.get('scope','仅用作定位')
                if b.get('scope')=='只改所选零件':
                    import assembly
                    selected_source=ref['design']
                    context['component_scope']=assembly.selection_scope(selected_source,face)
                if b.get('scope') in ('仅此孔','仅此孔段') and face['type']=='内圆柱面':
                    keep=[f for f in faces if f['type']=='内圆柱面' and f['id']!=face['id']]
                else:keep=[]
            if keep:context['preserve_holes']=keep
            companion.capture(s,a,b,context)
            if context.get('on_canvas'):turn['on_canvas']=context['on_canvas']
            if make_ideas:
                stamp=planning.basis(s,a)
                resume_plan={k:deepcopy(s.get(k)) for k in ('stage','error','issue','recovery','turns','inspection')}
                def ideas(progress,watch):
                    receipts=[]
                    try:
                        proposal,_=companion.ideas(context,image,watch,stamp,receipts=receipts)
                        return dict(stage=resume,next_plan=proposal,calls=s['calls']+receipts)
                    except ValueError as exc:
                        return dict(stage=resume,error=str(exc)[:480],calls=s['calls']+receipts)
                record=timeline.request_entry(turn,context)
                record.update(op='plan',kind='ideas',mode='diagnose')
                refs_for_plan=s.get('attachments',[])+[dict(t,version=0,mode='diagnose',status='reference') for t in tickets]
                self.launch('modeling',ideas,record,provider=provider,plan_resume=resume_plan,plan_error='',attachments=refs_for_plan)
                return
            import design_brief
            instruction=dict(context,request=words)
            required_parts=design_brief.inventory(instruction)
            if required_parts:context['part_requirement']=required_parts
            kit_text='。'.join([selected['title'],selected['proposal'],words]) if selected else words
            kit=design_brief.select(dict(context,request=kit_text))
            if kit:context['workshop']=kit
            if previous_parts:
                context['reconsider']=dict(previous=previous_parts['plan'],finished=[v['group']['name'] for v in previous_parts.get('finished',[])],
                    reason='接续同一委托，最新补充优先。保留已试建且完全无关的组。已有尺寸仅代表上次暂定的设计。')
            trace=memory.record_input(context)
            from design_kit.repair_book import prevention
            if not reuse_failed:trace['manuals']=[item['source'] for item in prevention(context)]
            if kit:trace['workshop']=design_brief.advice(kit)
            if context.get('component_scope'):trace['component_scope']=context['component_scope']
            original=starting_point(s)
            locks=deepcopy(s['locks']);calls=list(s['calls'])
            visual_call_start=len(calls)
            def propose(progress,watch):
                watch.rules=rules
                if getattr(watch,'desk',None):
                    docs=parts or ([p for t in s['turns'] for p in t.get('parts',[]) if p.get('text')] if context.get('use_history') and reuse_failed else [])
                    watch.local_turn=turn
                    watch.desk.start(context,docs)
                    if a and a.get('design',{}).get('features'):
                        watch.desk.constraints(a['design'],context,rules,dict(actual=(a.get('report') or {}).get('actual'),
                                           build=a.get('build'),source='本轮开始时的版本'),[],0)
                        watch.partial=a['design']
                if bundled:
                    watch.announce('drawing_reference')
                    page=dict(context,goal='reference',single_for_build=True)
                    receipts=[]
                    try:
                        sketch,stamp=companion.ideas(page,image,watch,None,receipts=receipts)
                    except ValueError as exc:
                        return dict(stage='failed',error=str(exc)[:460],issue=None,calls=calls+receipts,
                                    turns=deepcopy(old_turns)+[dict(turn,outcome='failed')])
                    ref=dict(id=uid(),op='plan',kind='ideas',goal='reference',status='plan',outcome='delivered',
                             mode='diagnose',request=request,at=turn['at'],ended=now(),answer=sketch['summary'],
                             milestones=sketch['milestones'],model=stamp.get('model',provider.model),
                             usage=stamp.get('usage',{}),sources=assets.brief(tickets))
                    direction=companion.selection(dict(dialogue=[ref]),dict(inspiration=dict(id=ref['id'],index=0)))
                    context['chosen_direction']=turn['chosen_direction']=direction
                    trace['reference_id']=ref['id']
                    calls.extend(receipts)
                    watch.reference(ref,calls,context)
                    milestones.publish(watch,'drawing','参考草图已经画好，接下来按这份轮廓建模。')
                    watch.announce('building_from_reference')
                resume_candidate=reuse_failed and not (context.get('on_canvas') or {}).get('changes')
                if resume_candidate:
                    d=deepcopy(source['design'])
                    if blocked:context['last_verified']=memory.design_view(a['design'])
                    d.update(intent='revise',next_step='build')
                    trace['source_model']=(source.get('trace') or {}).get('source_model') or provider.model
                    trace['retry_from_candidate']=True
                    context['failed_request']=context.get('open_brief',{}).get('request') or context.get('failed_request')
                    prior_journey=(source.get('trace') or {}).get('journey') or next((rec.get('trace',{}).get('journey') for rec in reversed(calls) if rec.get('trace',{}).get('journey')),None)
                    if prior_journey:trace['journey']=deepcopy(prior_journey)
                else:
                    d,info=agent_loop.generate(context,image,watch,model_api.infer,trace,calls,now,checkpoint)
                    trace['source_model']=info.get('model',provider.model)
                    d=design_brief.normalize(review.normalize(d,context))
                    if checkpoint:trace['continued_from_parts']=True
                watch.announce('validating')
                err='';issue=None;graph={}
                corrected_count=0
                prior_design=((a or {}).get('before_question') or (a or {}).get('design')) if a else None
                text=words
                if answer_to and context.get('open_brief'):
                    text=context['open_brief']['request']+'。'+words
                targets=outcome.edit_targets(prior_design,text,(context.get('on_canvas') or {}).get('focus',{}).get('id')) if goal in ('modify','trial') and not repairing else []
                if targets:trace['edit_targets']=targets
                require_change=(goal=='modify' or goal=='trial' and bool(targets or outcome.CHANGE.search(text))) and not repairing
                validation_goal='modify' if require_change else goal
                def incomplete(candidate):
                    missing=outcome.missing(validation_goal,candidate,prior_design,context.get('open_questions'))
                    if missing or mode=='diagnose' or candidate.get('questions') or candidate.get('intent')=='diagnose':return missing
                    return outcome.verify_targets(targets,candidate) or design_brief.inventory_error(candidate,context) or design_brief.linkbook.mismatch(candidate,context)
                mismatch='' if resume_candidate else incomplete(d)
                if mismatch and (delivery in ('auto','build') or goal=='answer') and not decision_flow.PLAN_ONLY.search(request):
                    absent=bool(outcome.missing(validation_goal,d,prior_design,context.get('open_questions')) or outcome.verify_targets(targets,d))
                    phase='missing_delivery' if absent else 'correcting_parts'
                    watch.announce(phase)
                    trace['missing_delivery' if absent else 'inventory_mismatch']=mismatch
                    extra=dict(context,missing_delivery=mismatch) if absent else dict(context,inventory_issue=mismatch+' 请按原话重新分件并返回完整提案。不要捏造凑数的零件。如与其他要求冲突请只问必要问题。')
                    milestones.publish(watch,'problem','还缺少原要求中的内容，正在补全后再检查。')
                    d,meta=model_api.infer(context_pack.prepare(extra),image,watch)
                    d=design_brief.normalize(review.normalize(d,context))
                    corrected_count=1
                    calls.append({**meta,'at':now(),'task':phase})
                    mismatch=incomplete(d)
                if mismatch:
                    if goal=='answer':raise ValueError('没有收到对问题的有效回答。原设计未改动。')
                    return dict(stage='failed',error=mismatch.split('。请返回')[0]+'。' if '。请返回' in mismatch else mismatch,issue=None,calls=calls,
                        turns=deepcopy(old_turns)+[dict(turn,outcome='failed')],recovery=None)
                intent=d.pop('intent','revise')
                demand(intent in ('diagnose','compare','revise'),'无法识别提案的修改权限。')
                if mode=='diagnose' or (intent=='diagnose' and goal not in outcome.SHAPES):
                    inspection=dict(request=request,summary=d['summary'],questions=d['questions'],clarifications=d.get('clarifications',[]),
                                    ask_id=turn['id'] if d['questions'] else None,build=measured['build'] if measured else '')
                    observed=visual_evidence.assemble(calls[visual_call_start:],(a or {}).get('design',{}),context.get('visual_input'),s['id'])
                    if observed:inspection['visual_evidence']=observed
                    return dict(stage=resume,inspection=inspection,calls=calls,turns=old_turns,error=resume_error,issue=resume_issue)
                turn_mode='compare' if (mode=='compare' or intent=='compare' or
                      (context.get('on_canvas') or {}).get('changes')) else 'revise'
                frame=decision_flow.resolve(d,dict(context,mode=turn_mode),turn)
                if frame['step']=='build' and frame['goal']=='auto':frame['goal']='model'
                if frame['step']=='build' and turn_mode=='compare':frame['goal']='trial'
                next_rules=deepcopy(source['rules'] if resume_candidate and blocked else rules)
                if resume_candidate and blocked:targets=deepcopy(source['trace'].get('edit_targets',[]))
                if not d['questions']:
                    # Preserve an instruction across an intervening clarification, even without chat excerpts.
                    if a and not resume_candidate and a.get('open_brief'):
                        for n,prior in enumerate([a['open_brief'].get('request',''),*a['open_brief'].get('answers',[])]):
                            commitments.extract(d,prior,next_rules,turn['id']+'-prior'+str(n),prior=True)
                    if not resume_candidate:commitments.extract(d,words,next_rules,turn['id'])
                    try:
                        import assembly,prebuild
                        if frame['step']=='build':milestones.fitting(watch,d)
                        full_source=selected_source
                        if d.get('retained') and not full_source:
                            full_source=next((prior for prior in [(a or {}).get('design'),(a or {}).get('before_question'),
                                (prev or {}).get('design')] if prior and prior.get('components')),None)
                        d=assembly.bind_kept(d,context,full_source)
                        import nominal
                        nominal.attach(d,context)
                        before_policy=deepcopy(d.get('interface_policy')) if resume_candidate else None
                        design_brief.linkbook.attach(d,dict(context,request=words))
                        if before_policy:
                            current_policy=d['interface_policy']
                            # A failed document may predate a rule. Reconstruct requirements from the user answers
                            # as well as the stored interface policy. "Continue" never cancels either set.
                            current_policy['required']=sorted(set(current_policy['required'])|set(before_policy.get('required',[])))
                            for key in ('selection','manual','locked','uniform','external_support','exact_parts','explicit_surface'):
                                if before_policy.get(key):current_policy[key]=before_policy[key]
                            if before_policy.get('auto') is False:current_policy['auto']=False
                        def guard(candidate):
                            check_locks(candidate,locks,next_rules)
                            problem=outcome.verify_targets(targets,candidate)
                            if problem:raise ValueError(problem)
                        guard(d)
                        # An automatic request can return a preview first. Check the candidate
                        # before its geometry reaches the canvas. Preserve all confirmation steps.
                        if frame['step']=='build' or (delivery=='auto' and turn_mode=='revise' and
                                not decision_flow.ASK_FIRST.search(request) and not decision_flow.PLAN_ONLY.search(request)):
                            context['edit_targets']=targets or (source.get('trace',{}).get('edit_targets',[]) if resume_candidate else [])
                            if trace.get('journey'):context['groups']=trace['journey'].get('groups',[])
                            prior_run=(source.get('trace') or {}).get('rehearsal') if resume_candidate else None
                            d,runinfo,extra=prebuild.resolve(d,context,next_rules,watch,model_api.infer,guard,
                                limit=prebuild.LIMIT-corrected_count,previous=prior_run)
                            trace['rehearsal']=runinfo
                            for n,subcall in enumerate(extra,1):
                                calls.append({**subcall,'at':now(),'task':'repair_structure','pass':n})
                            if agent_loop.alternate_on_timeout(runinfo,context,watch,prior_design):
                                # One new construction only for an unaccepted first draft. Keep all original rules.
                                watch.replanned=True
                                milestones.publish(watch,'scope','整机试算超时。我会保留功能和连接，换一种更简洁的构造。')
                                watch.announce('replanning')
                                previous_run=runinfo
                                failed=runinfo['attempts'][-1]['check']
                                old=watch.point
                                alternate=dict(context,reconsider=agent_loop.reconsider(old,failed['error']))
                                trace['earlier_build']=dict(journey=trace.get('journey'),rehearsal=runinfo)
                                next_trace={}
                                redo,_=agent_loop.generate(alternate,image,watch,model_api.infer,next_trace,calls,now,old)
                                redo=design_brief.normalize(review.normalize(redo,context))
                                demand(not redo.get('questions') and not incomplete(redo),'换用其他构造仍未补齐原设计目标。')
                                agent_loop.maintain_motion(d,redo)
                                redo.pop('intent',None);redo.pop('next_step',None)
                                commitments.extract(redo,words,next_rules,turn['id'])
                                nominal.attach(redo,context);design_brief.linkbook.attach(redo,dict(context,request=words))
                                guard(redo)
                                trace['journey']=next_trace['journey']
                                corrected_count+=previous_run['requests']
                                d,runinfo,extra=prebuild.resolve(redo,context,next_rules,watch,model_api.infer,guard,
                                    limit=max(0,prebuild.LIMIT-corrected_count))
                                trace['rehearsal']=runinfo
                                calls.extend({**v,'at':now(),'task':'repair_structure'} for v in extra)
                            if not runinfo['success']:
                                last_check=runinfo['attempts'][-1]
                                if last_check.get('action')!='need_choice':raise prebuild.failure(runinfo)
                                detail=last_check['check'].get('detail') or {}
                                choice=last_check.get('result','').strip()
                                if detail.get('code')=='motion':
                                    choice='「'+detail['part']+'」需要绕轴转动，还是沿直线移动？如果是直线移动，请给出行程。'
                                if not choice or choice in context.get('open_questions',{}).get('questions',[]):raise prebuild.failure(runinfo)
                                d.update(questions=[choice],clarifications=[dict(category='scope',needed_for='geometry',
                                    priority='user',choices=[],suggested='',subject=detail.get('part',''),
                                    reason=last_check['check']['error'][:180])])
                                frame=decision_flow.resolve(d,dict(context,mode=turn_mode),turn)
                        if not d['questions']:
                            guard(d)
                            graph=preflight(d,next_rules)
                    except Exception as exc:
                        err=str(exc)[:850];issue=variants.explain_failure(exc,'proposal')
                        if context.get('component_scope') and not d.get('base_parts'):
                            # An unbound proposal must never become a preview or a manual fallback.
                            return dict(stage='failed',error=err,issue=issue,calls=calls,
                                turns=deepcopy(old_turns)+[dict(turn,outcome='failed')],recovery=None)
                if frame['step']=='build' and err:
                    # Keep the last usable version available while a new candidate is blocked.
                    if a and a.get('build'):
                        failed_copy=None
                        if trace.get('rehearsal',{}).get('success') is False:
                            failed_copy=dict(design=d,locks=locks,rules=next_rules,trace=trace,
                                 guard=criteria.identity([a['build'],locks,rules,memory.active(s)]))
                        return dict(stage='failed',blocked_draft=failed_copy,error=err,issue=issue,calls=calls,
                            turns=deepcopy(old_turns)+[dict(turn,outcome='failed')],recovery=None)
                draft=entry(d,locks,next_rules,turn_mode)
                evidence=visual_evidence.assemble(calls[visual_call_start:],d,context.get('visual_input'),s['id'])
                if evidence:trace['visual_evidence']=evidence
                elif a and (a.get('trace') or {}).get('visual_evidence'):
                    trace['visual_evidence']=deepcopy(a['trace']['visual_evidence'])
                draft.update(preserve=keep,graph=graph,trace=trace,**frame)
                if (a and resume_error and not d['questions'] and not resume_candidate and
                    ((resume_issue or {}).get('code') in ('geometry','constraints','result','requirement','uncertain')
                        or '几何差值与体积变化不一致' in resume_error) and
                    next_rules==rules and planning.signature(d)==planning.signature(a['design'])):
                    return dict(stage=resume,error=resume_error,issue=resume_issue,turns=old_turns,calls=calls,
                                unchanged_job=self.s['job'])
                if d['questions'] and a:
                    if context.get('component_scope'):draft['component_scope']=context['component_scope']
                    former=selected_source or a.get('before_question') or a['design']
                    if former.get('features') and not former.get('questions'):
                        draft['before_question']=former
                        draft['previous_surface']=context.get('on_canvas') or a.get('previous_surface')
                rows=deepcopy(old_turns)+[dict(turn,outcome='failed' if err else 'returned',mode=draft['mode'])]
                continuation=None
                if frame['step']=='build' and not err:
                    continuation=dict(context=context,targets=targets,remaining=max(0,prebuild.LIMIT-corrected_count-trace['rehearsal']['requests']),
                        previous=(measured or {}).get('hashes',{}).get('mesh.bin') if require_change else None,
                        fallback=a if a and a.get('build') else None)
                return dict(stage='clarify' if d['questions'] else 'failed' if err else 'proposed',title=d['title'],draft=draft,error=err,calls=calls,inspection=None,
                            turns=rows,issue=issue,recovery=None,continue_build=continuation,workpoint=None,
                            trial_origin=original if turn_mode=='compare' else None)
            old_turns=s['turns']
            extra=dict(repairs=repairs,retries=0 if mode!='diagnose' else s.get('retries',0))
            if not reuse_failed and mode!='diagnose':extra['blocked_draft']=None
            if mode!='diagnose':extra['workpoint']=checkpoint
            if ticket:
                extra['attachments']=s.get('attachments',[])+[dict(t,version=0,mode=mode,status='reference') for t in tickets]
            resume_input=restart=None
            if agent_loop.fresh(context):
                resume_input=dict(text=request,mode=mode,delivery=delivery,history=context['use_history'],
                                  methods=turn['methods'],files=[dict(source=t['id'],**({'role':t['role']} if 'role' in t else {})) for t in tickets])
                if selected:resume_input['inspiration']=deepcopy(b['inspiration'])
                if answer_to:resume_input['reply_to']=answer_to
                if not (answer_to or bundled or selected):restart=resume_input
            self.launch('modeling',propose,timeline.request_entry(turn,context),provider=provider,amend_input=restart,
                        resume_input=resume_input,resume_control=bool(checkpoint),turns=old_turns if mode=='diagnose' else old_turns+[turn],**extra);return
        if op=='build':
            demand(a and not a['design']['questions'],'需要先补充要求。')
            demand(b.get('mode','revise') in ('compare','revise'),'诊断不建模，请先选择试调或修改提案。')
            retrying=b.get('retry') is True
            retries=s.get('retries',0)+1 if retrying else 0
            if retrying:
                demand(s.get('error') and retries<=review.REPAIR_LIMIT,'已达到本次重试上限，请查看错误并调整设计。')
            displayed=trial_view.shown(a);d=deepcopy(displayed);changes=b.get('values',{})
            if displayed is not a['design'] and not any(v!=values(d).get(k) for k,v in changes.items()):
                raise ValueError('当前是未通过复测的试建稿。请继续修正，或调整尺寸后再核对。')
            refit=None
            if b.get('joint_change') is not None:
                from design_kit import joinery
                demand(not changes and a.get('build') and a['build']==b.get('basis') and a.get('report',{}).get('valid'),
                       '当前模型已更新，重新选择要换的连接。')
                demand(b.get('mode')=='compare' and not b.get('save_verified'),'请先试装，再决定是否采用。')
                refit,description=joinery.change_request(d,b['joint_change'])
                previous_stage=s['stage'];previous_draft=s['draft']
                previous_turns=s['turns']
            demand(isinstance(changes,dict) and set(changes)<=set(values(d)),'参数已改变，请核对后重新提交。')
            if changes:
                import assembly
                assembly.guard_edits(d,changes)
            edits=[]
            for p in d['parameters']:
                v=changes.get(p['id'],p['value']);geometry.numeric(v)
                if v!=p['value']:
                    edits.append(dict(id=p['id'],label=p['label'],old=p['value'],value=v));p.update(value=v,origin='spec' if b.get('spec') or b.get('borrowed') else 'manual',evidence='原值 '+str(p['value']))
                    p.pop('prior_origin',None)
            check_locks(d,s['locks'],rules)
            if not edits and not refit and (s.get('issue') or {}).get('code')=='geometry' and not b.get('force'):
                raise ValueError('当前构造仍有冲突。请调整参数或修改构造后再试建。')
            turn=deepcopy(s['turns'])
            if edits:
                turn.append(dict(id=uid(),request='手动改参',edits=edits,at=now(),borrowed=b.get('borrowed'),
                                 spec=b.get('spec'),outcome='running',mode='compare' if trial or b.get('mode')=='compare' else 'revise'))
                d.setdefault('initial_summary',d['summary'])
                d['summary']='手动修改了'+ '、'.join(f"{e['label']}（{e['old']:g} → {e['value']:g}）" for e in edits)+'。原提案的尺寸描述可能已过时，当前值见参数表。'
                d['manual_override']=values(d)
            draft=entry(d,s['locks'],rules,'compare' if trial or b.get('mode')=='compare' else 'revise')
            draft['preserve']=a.get('preserve',[]) if s['draft'] else []
            if a['design'].get('deferred'):
                d['deferred']=deepcopy(a['design']['deferred'])
            draft['trace']=deepcopy(a.get('trace',{}))
            draft['graph']=deepcopy(a.get('graph',{}))
            draft['automatic']=bool(continuation)
            draft['goal']=a.get('goal','model') if continuation else 'trial' if draft['mode']=='compare' else 'modify' if edits else 'model'
            candidates=refs(self.dir,s)
            policy=continuation[1] if continuation else {}
            prior=a if edits and a.get('build') else None
            prior_calls=list(s['calls'])
            def rebuild(progress,watch,design=d,candidate=draft):
                draft=deepcopy(candidate)
                d=draft['design']
                log=dict(steps=[],calls=[])
                try:
                    if continuation:milestones.publish(watch,'scope','正在生成可打开的模型，并独立核对导出结果。')
                    watch.announce('preflight',parameters=len(d['parameters']),features=len(d['features']))
                    if refit:
                        import prebuild
                        from design_kit import joinery
                        check=prebuild.rehearse(d,rules,watch,joint_change=refit)
                        demand(check['ok'],check.get('error','当前部位无法使用这个接头。'))
                        replaced=joinery.changed(d,refit,check['join_plan'])
                        replaced['summary']=description+'。其余接头沿用原方案。'
                        d=replaced
                        draft['design']=d
                        draft['trace']['joint_change']=dict(choice=refit,prior=a['build'])
                    elif d.get('interface_policy') and not d.get('joinery') and not a.get('report') and not draft['trace'].get('rehearsal',{}).get('success'):
                        import prebuild
                        from design_kit import joinery
                        check=prebuild.rehearse(d,rules,watch)
                        demand(check['ok'],check.get('error','缺少有效连接，请先核对。'))
                        if check.get('join_plan'):
                            expanded=joinery.apply(d,check['join_plan'])
                            d.update(expanded)
                    v,error,issue=produce_verified(self.dir,draft,prior,candidates,b.get('force') is True,
                                                   watch,progress,policy,log)
                except Exception as exc:
                    if refit:
                        return dict(stage=previous_stage,draft=previous_draft,turns=previous_turns,
                            error='没有换掉原接头。'+str(exc)[:460],issue=None,recovery=None)
                    failed=dict(stage='failed',error=str(exc)[:1250],issue=variants.explain_failure(exc,'checking'),
                                calls=prior_calls+log['calls'],recovery=getattr(exc,'recovery',None),
                                build_attempts=log['steps'],turns=memory.update_turns(self.s,self.s['job'],'failed'))
                    if policy.get('fallback'):
                        failed.update(draft=policy['fallback'],title=policy['fallback']['design']['title'],recovery=None)
                    return failed
                return dict(stage='preview',draft=v,error=error,issue=issue,recovery=None,
                         calls=prior_calls+log['calls'],build_attempts=log['steps'],
                         keep_after_check=b.get('save_verified') is True and not error)
            rollback={'before_trial':s['draft'],'trial_origin':starting_point(s)} if draft['mode']=='compare' else {}
            if refit:
                turn.append(dict(id=uid(),request=description,mode='compare',at=now(),outcome='running',joint_change=refit))
            elif draft['mode']=='compare' and not edits:
                turn.append(dict(id=uid(),request='按当前参数试调',mode='compare',at=now(),outcome='running',spec=b.get('spec')))
            self.launch('building',rebuild,timeline.build_entry(turn[-1] if turn else {},draft,changes),provider=continuation[0] if continuation else None,budget=continuation[2] if continuation and len(continuation)>2 else None,resume_control=not continuation and not edits and not refit and s['stage']=='failed',build_attempts=[],draft=draft,turns=turn,inspection=None,retries=retries,repairs=0 if edits else s.get('repairs',0),**rollback);return
        raise ValueError('未知操作')

projects={}
def load():
    ROOT.mkdir(exist_ok=True)
    for p in ROOT.glob('*/project.json'):
        if re.fullmatch('[0-9a-f]{32}',p.parent.name):
            s=read(p)
            if s['id']==p.parent.name:projects[s['id']]=Project(s)
def new():
    obj=Project(blank());obj.update();projects[obj.s['id']]=obj;return obj
