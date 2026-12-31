"""Actual Windows CAD cancellation and checkpoint recovery, without model access."""
import argparse
from copy import deepcopy
import hashlib,json,os
from pathlib import Path
import shutil,sys,threading,time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    original=args.state.read_bytes();source_sha=hashlib.sha256(original).hexdigest()
    d=deepcopy(json.loads(original)['draft']['design'])
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    os.environ.update(SCA_TEAM_BATCH='1',SCA_API_HOME=str(out/'unused-settings'),SCA_PROJECTS_DIR=str(out/'projects'))
    sys.path.insert(0,str(ROOT/'需求工作台'))
    import workflow as wf,execution,geometry,model_api,provider_settings,foresight
    from design_kit import task_control
    from measure_t3 import verify
    project=wf.new();project.update(stage='proposed',draft=wf.entry(d,{},{}),title=d['title'])
    report=dict(status='running',fault_injection=True,model_calls=0,credentials_read=False,
                source_state_sha256=source_sha,project_id=project.s['id'],checks=[])
    threads=[];processes=[]
    real_build=geometry.build

    class TrackedThread(threading.Thread):
        def start(self):threads.append(self);super().start()

    def forbidden(*args,**kwargs):raise AssertionError('Provider/model access is forbidden in this test')

    def save():
        (out/'recovery-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')

    def check(name,**detail):
        report['checks'].append(dict(name=name,passed=True,**detail));save()
        print(json.dumps(dict(check=name,passed=True)),flush=True)

    def build():project.action(dict(op='build',revision=project.s['revision'],force=True))

    def join():
        until=time.monotonic()+500
        for thread in list(threads):
            while thread.is_alive():
                if time.monotonic()>until:
                    if project.s['stage'] in wf.ACTIVE:project.action(dict(op='stop',job=project.s['job']))
                    raise AssertionError('CAD task exceeded test time budget')
                thread.join(.2)

    def capture(name):
        if project.s['stage']!='preview' or project.s.get('error'):
            raise AssertionError('Expected valid preview: '+project.s.get('error',''))
        candidate=wf.current(project.s)
        stage=out/'evidence'/name;stage.mkdir(parents=True)
        shutil.copytree(project.dir/candidate['build'],stage/'build')
        if not verify(stage,'grip_opening')['comparison_passed']:
            raise AssertionError('Independent T3 STEP verification failed')
        return candidate

    try:
        save()
        with patch.object(wf,'Thread',TrackedThread),patch.object(model_api,'infer',forbidden),patch.object(provider_settings,'selected',forbidden):
            build();join();capture('baseline')
            project.action(dict(op='save',revision=project.s['revision']))
            saved=deepcopy(project.s['history'])
            prior=saved[-1]
            check('baseline-built-measured-and-saved')

            def protect():
                if project.s['history']!=saved:raise AssertionError('Saved history changed')
                wf.verify_files(project.dir/prior['build'],prior)
                for name,sha in prior['hashes'].items():
                    if execution.digest(project.dir/prior['build']/name)!=sha:
                        raise AssertionError('Previously saved artifact changed')

            for target in ('building','exporting','checking'):
                injected=dict(target=target,cancelled=False,worker_started=False,job='',files=[])
                def cancel(folder):
                    if injected['cancelled']:return
                    injected.update(cancelled=True,job=project.s['job'],
                                    files=sorted(p.name for p in folder.iterdir() if p.is_file()))
                    if target=='exporting' and 'model.scadpkg' not in injected['files']:
                        raise AssertionError('Export cancellation did not reach completed CAD package')
                    if target=='checking' and 'model.step' not in injected['files']:
                        raise AssertionError('Checking cancellation did not reach STEP output')
                    project.action(dict(op='stop',job=project.s['job']))

                def injected_build(design,folder,progress=lambda _:None,watch=lambda _:None,**kwargs):
                    # Reserve a test budget slot without issuing any provider request.
                    watch.before_send()
                    class Watch:
                        def __getattr__(self,name):return getattr(watch,name)
                        def __call__(self,process):
                            watch(process)
                            if process is not None:
                                processes.append(process);injected['worker_started']=True
                                if target=='building':cancel(folder)
                                task_control.active(watch)
                    def on_stage(stage):
                        progress(stage)
                        if stage==target and target!='building':cancel(folder)
                    return real_build(design,folder,on_stage,Watch(),**kwargs)

                with patch.object(geometry,'build',injected_build):build();join()
                if not injected['cancelled'] or not injected['worker_started']:
                    raise AssertionError('Expected actual worker cancellation was not exercised')
                if project.s['stage']!='failed' or project.s['job'] or project.s['draft'].get('build'):
                    raise AssertionError('Cancelled candidate was adopted')
                if any(p.poll() is None for p in processes):
                    raise AssertionError('Cancelled worker is still running')
                protect()
                disk=json.loads((project.dir/'project.json').read_text(encoding='utf-8'))
                point=disk['task_checkpoint']
                if point['stage']!=target or point['budget']['count']!=1:
                    raise AssertionError('Cancellation checkpoint lost stage or consumed budget')
                check('cancel-'+target,**injected,checkpoint=point)

                # Reload persisted project state; the original job and its handles are gone.
                project=wf.Project(disk)
                build();join()
                result=capture('resume-'+target)
                if project.control_budget.count!=1:
                    raise AssertionError('Restart reset the prior task budget')
                if result['report']['execution']['restarts']!=0:
                    raise AssertionError('User cancellation caused an automatic worker restart')
                protect()
                check('reload-and-resume-'+target,build=result['build'],budget_count=project.control_budget.count,
                      execution=result['report']['execution'])
            if hashlib.sha256(args.state.read_bytes()).hexdigest()!=source_sha:
                raise AssertionError('Original source project was modified')
            check('original-source-state-preserved')
            report['status']='passed';save()
            print(json.dumps(dict(status='passed',checks=len(report['checks']),model_calls=0)),flush=True)
            return 0
    except Exception as exc:
        report.update(status='failed',error_type=type(exc).__name__,error=str(exc));save()
        print(json.dumps(dict(status='failed',error_type=type(exc).__name__,error=str(exc))),flush=True)
        return 1
    finally:
        if project.s['stage'] in wf.ACTIVE:
            project.action(dict(op='stop',job=project.s['job']))
        for process in processes:
            if process.poll() is None:process.kill()
        for thread in threads:thread.join(timeout=5)
        execution.runner.close();foresight.runner.close()


if __name__=='__main__':raise SystemExit(main())
