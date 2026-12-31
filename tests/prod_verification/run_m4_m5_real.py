"""Explicitly authorized paid-model repair with marked fault injection, then M5 delivery acceptance."""
import argparse
from copy import deepcopy
import hashlib,json,os
from pathlib import Path
import subprocess,sys,time,zipfile

ROOT=Path(__file__).resolve().parents[2]
REQUEST=('修复这块定位板的构造，单位mm，Z向上。底板X从0到140、Y从0到80、Z从0到12。'
         '顶面中央50×20、深5的矩形盲槽，中心(70,40)，朝上开口。'
         '四个直径6的Z向通孔，中心(20,15)、(120,15)、(20,65)、(120,65)。'
         '顶面(70,65)另有直径8、深3的Z向盲孔。全部尺寸和检查保持，不增加结构或倒角圆角。')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path,required=True)
    parser.add_argument('--settings-home',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    original=args.state.read_bytes();source_sha=hashlib.sha256(original).hexdigest()
    raw=deepcopy(json.loads(original)['draft']['design'])
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    os.environ.update(SCA_TEAM_BATCH='1',SCA_API_HOME=str(args.settings_home.resolve()),SCA_PROJECTS_DIR=str(out/'projects'))
    sys.path.insert(0,str(ROOT/'需求工作台'))
    import provider_settings
    profile=provider_settings.selected()
    # Keep the selected profile in memory; all subsequent local writes use the isolated home.
    os.environ['SCA_API_HOME']=str(out/'isolated-home')
    import workflow as wf,geometry,execution,foresight,prebuild,model_api,criteria
    from measure_t1 import verify
    project=wf.new()
    report=dict(status='running',model=profile.model,project_id=project.s['id'],fault_injection=True,
                original_state_sha256=source_sha,plaintext_key_file_read=False,configuration_modified=False,
                checks=[],model_attempts=0,completed_model_calls=0)
    replies=[]

    def safe_json(value):
        text=json.dumps(value,ensure_ascii=False,indent=2,default=str)
        return text.replace(profile.key,'[REDACTED]') if profile.key else text

    def save():
        (out/'acceptance-report.json').write_text(safe_json(report),encoding='utf-8')

    def check(name,**details):
        report['checks'].append(dict(name=name,passed=True,**details));save()
        print(json.dumps(dict(check=name,passed=True)),flush=True)

    try:
        save()
        baseline=out/'evidence'/'baseline'
        geometry.build(raw,baseline/'build',force=True)
        if not verify(baseline)['comparison_passed']:raise AssertionError('Historical source baseline failed independent T1 geometry')
        check('baseline-current-cad-independent-geometry')
        bad=deepcopy(raw);last=bad['features'][-1];expr=last['expr']
        last['expr']='scad.cut_rsolid(('+expr+'), ('+expr+'))'
        (out/'injected-design.json').write_text(safe_json(bad),encoding='utf-8')
        observed=prebuild.rehearse(bad,{})
        (out/'injected-failure.json').write_text(safe_json(observed),encoding='utf-8')
        if observed.get('ok') or not observed.get('failure',{}).get('model_repair_allowed'):
            raise AssertionError('Expected injected geometric failure was not classified as repairable')
        check('marked-empty-body-fault-reproduced',failure=observed['failure'])
        locks={p['id']:p['value'] for p in raw['parameters']}
        frozen={k:deepcopy(raw.get(k)) for k in ('checks','probes','requirements')}
        context=dict(request=REQUEST,mode='revise',locked=locks)
        def guard(candidate):
            wf.check_locks(candidate,locks,{})
            for key,value in frozen.items():
                if candidate.get(key)!=value:raise ValueError('Original protected '+key+' changed')
        def invoke(query,image,watch):
            report['model_attempts']+=1;save()
            try:answer,metrics=model_api.infer(query,image,watch)
            except Exception as exc:
                replies.append(dict(task=query.get('task'),error_type=type(exc).__name__))
                (out/'model-replies.json').write_text(safe_json(replies),encoding='utf-8')
                raise
            replies.append(dict(task=query.get('task'),answer=answer,metrics=metrics))
            report['completed_model_calls']+=1;save()
            (out/'model-replies.json').write_text(safe_json(replies),encoding='utf-8')
            return answer,metrics
        def repair(progress,watch):
            fixed,run,calls=prebuild.resolve(bad,context,{},watch,invoke,guard,known_issue=observed)
            (out/'repair-run.json').write_text(safe_json(run),encoding='utf-8')
            if not run['success']:raise prebuild.failure(run)
            if not run['requests'] or prebuild.geometry_key(fixed)==prebuild.geometry_key(bad):
                raise AssertionError('Expected real-model geometric repair was not performed')
            guard(fixed)
            draft=wf.entry(fixed,locks,{})
            draft['trace']=dict(rehearsal=run,source_model=profile.model,marked_fault_injection=True)
            return dict(stage='proposed',draft=draft,calls=calls,error='')
        project.update(stage='proposed',draft=wf.entry(bad,locks,{}),locks=locks,title=raw['title'])
        project.launch('modeling',repair,dict(op='generate',request=REQUEST),provider=profile)
        until=time.monotonic()+1800;last=None
        while project.s['stage'] in wf.ACTIVE:
            activity=project.stream.snapshot() if project.stream else {}
            phase=(activity.get('phase') or project.s['stage'],report['model_attempts'])
            if phase!=last:
                print(json.dumps(dict(event='repair_progress',stage=project.s['stage'],model_attempts=report['model_attempts'])),flush=True);last=phase
            if time.monotonic()>until:
                project.action(dict(op='stop',job=project.s['job']))
                raise AssertionError('Repair exceeded the existing task time budget')
            time.sleep(.3)
        if project.s['stage']!='proposed' or project.s.get('error'):
            raise RuntimeError(project.s.get('error') or 'Real-model repair did not return an accepted proposal')
        guard(project.s['draft']['design'])
        check('real-model-repair-original-conditions-preserved',requests=report['completed_model_calls'])
        child_out=out/'m5-delivery'
        child=subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'tests/prod_verification/verify_delivery_package.py'),
                              '--case','T1','--state',str(project.dir/'project.json'),'--out',str(child_out)],
                             cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=1500)
        (out/'m5-delivery.log').write_bytes(child.stdout)
        if child.returncode:raise AssertionError('M5 delivery of real-model repair failed; inspect isolated delivery report')
        delivery=json.loads((child_out/'delivery-report.json').read_text(encoding='utf-8'))
        if delivery['status']!='passed':raise AssertionError('M5 delivery acceptance incomplete')
        check('repaired-source-actual-delivery-and-independent-rebuild',delivery_checks=len(delivery['checks']))
        if hashlib.sha256(args.state.read_bytes()).hexdigest()!=source_sha:raise AssertionError('Original project changed')
        scanned=0
        if profile.key:
            needle=profile.key.encode('utf8')
            for path in out.rglob('*'):
                if not path.is_file():continue
                if path.suffix in ('.json','.md','.py','.txt','.log','.sca'):
                    if needle in path.read_bytes():raise AssertionError('Plaintext credential detected in isolated evidence')
                    scanned+=1
                elif path.suffix=='.zip':
                    with zipfile.ZipFile(path) as archive:
                        if any(needle in archive.read(name) for name in archive.namelist()):
                            raise AssertionError('Plaintext credential detected in delivery package')
                    scanned+=1
        check('original-project-and-credential-protection',scanned_files=scanned)
        report['status']='passed';save()
        print(json.dumps(dict(status='passed',model_attempts=report['model_attempts'],completed_model_calls=report['completed_model_calls'])),flush=True)
        return 0
    except Exception as exc:
        if project.s['stage'] in wf.ACTIVE:project.action(dict(op='stop',job=project.s['job']))
        report.update(status='stopped_on_problem',error_type=type(exc).__name__,error=str(exc));save()
        print(safe_json(dict(status=report['status'],error_type=type(exc).__name__,error=str(exc))),flush=True)
        return 1
    finally:
        execution.runner.close();foresight.runner.close()


if __name__=='__main__':raise SystemExit(main())
