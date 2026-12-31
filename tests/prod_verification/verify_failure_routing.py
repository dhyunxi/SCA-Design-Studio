"""Explicit local CAD fault injection. No provider access or model calls."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    d=deepcopy(json.loads(args.state.read_text(encoding='utf-8'))['draft']['design'])
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    os.environ.update(SCA_TEAM_BATCH='1',SCA_API_HOME=str(out/'unused-settings'),SCA_PROJECTS_DIR=str(out/'projects'))
    sys.path.insert(0,str(ROOT/'需求工作台'))
    import assembly,execution,geometry,prebuild
    from measure_t3 import verify
    report=dict(status='running',fault_injection=True,model_calls=0,credentials_read=False,checks=[])
    workers=[]

    def save():
        (out/'failure-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')

    def check(name,**details):
        report['checks'].append(dict(name=name,passed=True,**details));save()
        print(json.dumps(dict(check=name,passed=True)),flush=True)

    def worker():
        run=execution.Runner();workers.append(run)
        return run

    def fixture(name):
        folder=out/'evidence'/name/'build';folder.mkdir(parents=True)
        source,expected=geometry.compile_design(d)
        (folder/'model.py').write_text(source,encoding='utf-8')
        assembly.write_children(d,folder,source)
        return folder,dict(path=str(folder),reuse='none',source=execution.digest(folder/'model.py'),
                           design=d,expected=expected,targets=[],obligations=[],part_plan=None)

    def expect_failure(run,job,category,kind):
        try:run.run(job,lambda _:None,lambda _:None)
        except execution.BuildFailure as exc:
            if exc.kind!=kind or exc.failure['category']!=category or exc.failure['model_repair_allowed']:
                raise AssertionError('Unexpected failure classification') from exc
            if run.p is not None:raise AssertionError('Failed worker was not closed')
            return exc
        raise AssertionError('Expected injected fault was not observed')

    try:
        save()
        baseline=out/'evidence'/'baseline'
        with patch.object(execution,'runner',worker()):
            geometry.build(d,baseline/'build',force=True)
        if not verify(baseline,'grip_opening')['comparison_passed']:
            raise AssertionError('Baseline independent geometry check failed')
        hashes={name:execution.digest(baseline/'build'/name) for name in ('model.py','model.step','model.scadpkg','verification.json')}
        check('baseline-independent-step')

        folder,job=fixture('missing-unit')
        missing=next(folder.glob('unit[0-9]*.py'));missing.unlink()
        error=expect_failure(worker(),job,'environment','FileNotFoundError')
        check('actual-missing-unit-keeps-worker-type',failure=error.failure,removed=missing.name)
        def forbidden(*args,**kwargs):raise AssertionError('Unexpected model invocation')
        _,run,calls=prebuild.resolve(d,dict(request='按当前T3方案复核',mode='revise',locked={}),{},lambda _:None,
                                    forbidden,lambda _:None,known_issue=dict(ok=False,kind='BuildFailure',
                                    error_kind=error.kind,error='injected missing unit',failure=error.failure))
        if run['success'] or run['requests'] or calls:
            raise AssertionError('Environment failure entered model repair')
        check('actual-environment-failure-stops-before-model')

        folder,job=fixture('timeout')
        with patch.object(execution,'TIMEOUT',.001):
            error=expect_failure(worker(),job,'timeout','timeout')
        check('actual-deadline-closes-worker',failure=error.failure)

        restarted=worker()
        class InterruptOnce:
            def __init__(self):self.killed=False;self.events=[]
            def __call__(self,process):
                if process is not None and not self.killed:
                    self.killed=True;process.kill();process.wait(timeout=5)
            def announce(self,event):self.events.append(event)
        watch=InterruptOnce()
        stage=out/'evidence'/'interrupted-restart'
        with patch.object(execution,'runner',restarted):
            result=geometry.build(d,stage/'build',watch=watch,force=True)
        if result['execution']['restarts']!=1 or watch.events!=['restarting_worker']:
            raise AssertionError('Expected exactly one bounded worker restart')
        if result['execution']['build_report']['reason']!='worker_restart_requires_full_build':
            raise AssertionError('Restart did not invalidate old build reuse')
        if not verify(stage,'grip_opening')['comparison_passed']:
            raise AssertionError('Recovered geometry independent check failed')
        check('actual-worker-interruption-restarts-once',execution=result['execution'])
        if any(execution.digest(baseline/'build'/name)!=sha for name,sha in hashes.items()):
            raise AssertionError('Earlier successful artifacts changed')
        check('previous-successful-artifacts-preserved',hashes=hashes)
        report['status']='passed';save()
        print(json.dumps(dict(status='passed',checks=len(report['checks']),model_calls=0)),flush=True)
        return 0
    except Exception as exc:
        report.update(status='failed',error_type=type(exc).__name__,error=str(exc));save()
        print(json.dumps(dict(status='failed',error_type=type(exc).__name__,error=str(exc))),flush=True)
        return 1
    finally:
        for run in workers:run.close()
        execution.runner.close()


if __name__=='__main__':raise SystemExit(main())
