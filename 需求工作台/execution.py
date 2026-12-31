"""Bounded, cancellable SCA worker. Geometry and usage data are never shared between project folders."""
from pathlib import Path
from time import perf_counter
from threading import Lock,Thread
from queue import Queue,Empty
import atexit,hashlib,json,os,shutil,subprocess,sys,tempfile
from capabilities import SDK
from native_runner import PREFIX

LIMIT=36
TIMEOUT=120
STAGES=('building','exporting','checking','fitting')

class StageDeadline:
    """Give each formal operation one time slice. Repeated notices never extend it."""
    def __init__(self,job,start,stage):
        self.stage=stage
        self.end=start+TIMEOUT
        self.formal=not (job.get('preview') or job.get('rehearse'))
        # Comparison and final assembly are separate operations. The formal
        # build keeps its original total cap, even after a worker restart.
        self.cutoff=start+TIMEOUT*(3 if self.formal else 1)
    def advance(self,stage):
        if not self.formal or stage not in STAGES or STAGES.index(stage)!=STAGES.index(self.stage)+1:return False
        current=perf_counter()
        if current>=self.end:return False
        self.stage=stage
        self.end=min(self.cutoff,current+TIMEOUT)
        return True
    def left(self):return max(0,self.end-perf_counter())

class BuildFailure(ValueError):
    def __init__(self,stage,message,kind='',failure=None):
        self.stage=stage;self.kind=kind
        from design_kit import failure_state
        self.failure=dict(failure,stage=stage) if failure else failure_state.classify(kind,stage)
        super().__init__(message)
def digest(f):
    with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

class Runner:
    def __init__(self):
        self.mutex=Lock();self.p=None;self.counter=0;self.q=None
    def close(self):
        p=self.p
        self.p=None
        if p:
            try:
                if p.stdin:p.stdin.close()
                if p.poll() is None:p.wait(timeout=.8)
            except Exception:
                if p.poll() is None:p.kill()
                try:p.wait(timeout=2)
                except Exception:pass
    def start(self):
        self.close()
        runner=Path(__file__).with_name('native_runner.py').resolve()
        p=subprocess.Popen([sys.executable,'-B','-u',str(runner)],cwd=runner.parent,
             stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
             env={**{k:v for k,v in os.environ.items() if not k.upper().endswith('_API_KEY')},'PYTHONUTF8':'1','PYTHONNOUSERSITE':'1','SCA_JOBS':'1'})
        self.p=p;self.counter=0;q=Queue();self.q=q
        def read():
            logs=[]
            try:
                for line in p.stdout:
                    v=line.decode('utf8','replace').strip()
                    if v.startswith(PREFIX):
                        q.put(json.loads(v[len(PREFIX):]))
                    elif v:logs=(logs+[v[-300:]])[-3:]
            finally:
                p.stdout.close()
                q.put(dict(ended=True,message=' '.join(logs)[-430:]))
        Thread(target=read,daemon=True).start()
    def run(self,job,progress,watch):
        begin=perf_counter()
        with self.mutex:
            queued=perf_counter()-begin
            start=perf_counter()
            try:
                stats=self._attempt(job,progress,watch,start)
            except BuildFailure as error:
                if error.kind!='interrupted':raise
                # The controller refuses this event if Stop has already cancelled the job.
                if hasattr(watch,'announce'):watch.announce('restarting_worker')
                folder=Path(job['path'])
                with tempfile.TemporaryDirectory(prefix='sca_retry_') as tmp:
                    clean=Path(tmp)
                    if not (job.get('preview') or job.get('rehearse')):
                        for item in [folder/'model.py',*folder.glob('unit[0-9]*.py')]:
                            shutil.copyfile(item,clean/item.name)
                    # No half-written STEP or partially captured package from the interrupted run.
                    try:stats=self._attempt(dict(job,path=tmp,reuse='none',part_plan=None),progress,watch,start)
                    finally:self.close()  # Release runner-owned working-directory handles on Windows.
                    if job.get('preview'):names=['sketch.bin','zone.bin','obstacle.bin','gain.bin','loss.bin','result.json']
                    elif job.get('rehearse'):names=['prebuild.json']
                    else:names=['model.scadpkg','model.step','mesh.bin','verification.json']
                    for name in names:
                        if (clean/name).is_file():shutil.copyfile(clean/name,folder/name)
                        elif name.endswith('.bin') and job.get('preview'):(folder/name).unlink(missing_ok=True)
                stats.update(restarts=1,interrupted_at=error.stage)
            return dict(stats,queue=round(queued,4),elapsed=round(perf_counter()-start,4))
    def _attempt(self,job,progress,watch,start):
        stage='checking' if job['reuse']=='step' else 'exporting' if job['reuse']=='package' else 'building'
        deadline=StageDeadline(job,start,stage)
        progress(stage)
        if self.p is None or self.p.poll() is not None or self.counter>=LIMIT:self.start()
        self.counter+=1
        p=self.p
        try:
            watch(p)
            try:
                p.stdin.write((json.dumps(job,ensure_ascii=False,allow_nan=False)+'\n').encode('utf8'));p.stdin.flush()
            except OSError as err:
                if p.poll() is None and not isinstance(err,BrokenPipeError):raise
                raise BuildFailure(stage,'建模进程已中断。','interrupted') from err
            while True:
                try:
                    left=deadline.left()
                    if not left:raise Empty
                    info=self.q.get(timeout=left)
                except Empty:raise BuildFailure(stage,'本轮工具运行超时，已结束本次处理。可以在新进程中重试。','timeout')
                if info.get('ended'):raise BuildFailure(stage,'建模进程已退出。'+info['message'],'interrupted')
                if info.get('stage'):
                    if deadline.advance(info['stage']):
                        if info['stage']=='fitting':
                            # The public project stays in 'checking'. A slow comparison
                            # can now report a real finding before the motion audit.
                            if info.get('compare_seconds',0)>=12 and hasattr(watch,'publish'):
                                watch.publish('file',f"STEP 中的 {info['parts']} 个实体已逐件对上，正在复核装配关系。")
                        else:stage=info['stage'];progress(stage)
                if info.get('done'):
                    # Cancellation may race with the final worker message.
                    watch(p)
                    if not info.get('ok'):raise BuildFailure(stage,info.get('message') or '建模未完成。',info.get('kind',''),info.get('failure'))
                    return dict(sequence=self.counter,restarts=0)
        except Exception:
            # A cancelled operation, timeout or kernel error must never poison a following job.
            self.close()
            raise
        finally:watch(None)
runner=Runner()
atexit.register(runner.close)

def verified(folder,name,hashes):
    f=folder/name
    return f.is_file() and name in hashes and digest(f)==hashes[name]
def reuse(folder,references,force=False,decision=None):
    decision={} if decision is None else decision
    decision.update(reason='forced_rebuild' if force else 'no_verified_reference',candidates=[])
    if force:return 'none',None
    best=None;source=digest(folder/'model.py')
    for old,meta in references:
        hashes=meta.get('hashes',{})
        reason=('sdk_changed' if meta.get('sdk')!=SDK else
                'source_changed' if source!=hashes.get('model.py') else
                'source_integrity_failed' if not verified(old,'model.py',hashes) else
                'package_integrity_failed' if not verified(old,'model.scadpkg',hashes) else '')
        if reason:
            decision['candidates'].append(dict(build=old.name,reason=reason))
            continue
        if not best:best=(old,meta)
        if (meta.get('pair_ok') and verified(old,'model.step',hashes)
                and verified(old,'verification.json',hashes)):
            for f in ('model.scadpkg','model.step'):shutil.copyfile(old/f,folder/f)
            decision.update(reason='verified_step_and_package')
            return 'step',old.name
        decision['candidates'].append(dict(build=old.name,reason='step_not_verified'))
    if best:
        shutil.copyfile(best[0]/'model.scadpkg',folder/'model.scadpkg')
        decision.update(reason='verified_package_needs_export')
        return 'package',best[0].name
    return 'none',None

def build_report(d,folder,mode,ref,decision,restarted=False):
    """Describe current whole-model execution; do not claim per-body cache hits."""
    import assembly
    values=assembly.parameters(d)
    if d.get('components'):
        parts,defs=assembly.layout(d)
        definitions=[dict(body=body,definition=row['key'],source=row['key']+'.py',
                          geometry_inputs=sorted(row['geom']),
                          parameter_inputs={key:values[key] for key in sorted(row['params'])})
                     for body,row in defs.items()]
        occurrences=[]
        for row,original in zip(parts,d['components']):
            position_inputs=set().union(*(x[1] for x in assembly.coordinates(original['position'],values)))
            interface_inputs=set().union(*(x[1] for x in assembly.coordinates(original.get('contact') or original['position'],values)))
            travel_inputs=assembly.scalar(original.get('travel','0'),values)[1]
            occurrences.append({**{key:row[key] for key in ('id','body','definition','parent','axis','travel')},
                                'position':row['origin'],'position_inputs':sorted(position_inputs),
                                'interface_inputs':sorted(interface_inputs),'travel_inputs':sorted(travel_inputs)})
    else:
        definitions=[dict(body='studio-part',definition='studio-part',source='model.py',
                          geometry_inputs=sorted(values),parameter_inputs=values)]
        occurrences=[dict(id='studio-part',body='studio-part',definition='studio-part',parent='',
                          axis='fixed',travel=0,position=[0,0,0],position_inputs=[],interface_inputs=[],travel_inputs=[])]
    actual='none' if restarted else mode
    action='included_in_full_build' if actual=='none' else 'included_in_reused_assembly'
    for definition in definitions:
        definition.update(source_sha256=digest(folder/definition['source']),action=action)
    return dict(schema_version=1,cache_granularity='whole_model',mode=actual,
                reason='worker_restart_requires_full_build' if restarted else decision['reason'],
                from_build=None if restarted else ref,definitions=definitions,occurrences=occurrences,
                rejected_references=decision['candidates'],verification='performed_for_current_request',
                limitation='Definition entries describe membership in the whole-model operation; per-definition kernel/cache execution is not traced.')

def produce(d,folder,progress,watch,src,expected,targets,references=(),force=False,obligations=None):
    folder.mkdir(exist_ok=True,parents=True)
    script=folder/'model.py'
    script.write_text(src,encoding='utf8')
    if d.get('components'):
        import assembly
        assembly.write_children(d,folder,src)
    decision={}
    used,ref=reuse(folder,references,force,decision)
    data={k:d[k] for k in ('title','questions','assumptions','parameters','features','checks','probes','components','retained','base_parts','fit_checks','part_tests','interface_policy','joinery') if k in d}
    job=dict(path=str(folder.resolve()),reuse=used,source=digest(script),expected=expected,design=data,targets=targets,obligations=obligations or [])
    if d.get('components'):
        from design_kit import part_cache
        job['part_plan']=part_cache.plan(d,folder,references,force)
    stats=runner.run(job,progress,watch)
    path=folder/'verification.json'
    result=json.loads(path.read_text('utf8'))
    if result['sha256']!=digest(folder/'model.step') or result['pair']['source']!=job['source']:
        raise BuildFailure('checking','回读记录与构建产物不一致，请重新建模。')
    result['execution'].update(**stats,from_build=None if stats.get('restarts') else ref)
    result['execution']['build_report']=build_report(d,folder,used,ref,decision,bool(stats.get('restarts')))
    if d.get('components'):
        summary=result['execution']['build_report']
        summary['cache_granularity']='whole_model_and_definition'
        summary['limitation']='Definition snapshots may be reused; feature-level kernel operations are not traced.'
        records={r['definition']:r for r in result['execution']['part_cache']['entries']}
        for row in summary['definitions']:
            event=records[row['definition']]
            row.update(action=event['action'],reason=event['reason'],invalidations=event['invalidations'],
                       from_build=event.get('from_build'),cache_key=event['key'])
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    return result
