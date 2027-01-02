"""Authorized single-call V2 engineering drawing observation. Reviewer answers never enter model inputs."""
import argparse,base64
from copy import deepcopy
from datetime import datetime,timezone
import hashlib,json,os
from pathlib import Path
import shutil,subprocess,sys,time
from unittest.mock import patch
from run_vis01_real import finalize_records

ROOT=Path(__file__).resolve().parents[2]
CASE=Path(__file__).with_name('v2_drawing_case.json')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settings-home',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    import verification
    case=verification.read(CASE);out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    for name in ('input','evidence','review'):(out/name).mkdir()
    item=case['input']['images'][0];image=CASE.parent/item['path'];raw=image.read_bytes()
    if verification.digest(image)!=item['sha256']:raise ValueError('Frozen engineering image digest mismatch')
    shutil.copyfile(image,out/'input/reference.png')
    verification.write(out/'review/frozen-case.json',case)
    (out/'input/prompt.txt').write_text(case['input']['text'],encoding='utf-8')
    os.environ.update(SCA_TEAM_BATCH='1',SCA_API_HOME=str(args.settings_home.resolve()),SCA_PROJECTS_DIR=str(out/'projects'))
    sys.path.insert(0,str(ROOT/'需求工作台'))
    import provider_settings as providers
    profile=None;project=None;requests=[]
    report=dict(case=case['id'],status='running',actual_send_attempts=0,completed_model_calls=0,plaintext_key_file_read=False)
    def safe(value):
        text=json.dumps(value,ensure_ascii=False,indent=2,default=str)
        return text.replace(profile.key,'[REDACTED]') if profile and profile.key else text
    def write(path,value):path.write_text(safe(value)+'\n',encoding='utf-8')
    def save():write(out/'execution-report.json',report)
    try:
        save();config=providers.path();config_sha=verification.digest(config);profile=providers.selected()
        os.environ['SCA_API_HOME']=str(out/'isolated-home')
        import workflow as wf,model_api,execution,foresight,visual_input
        from importlib.metadata import version
        project=wf.new();report.update(project_id=project.s['id'],model=profile.model)
        configuration=dict(application_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip(),
                           provider=profile.id,requested_model=profile.model,format=profile.format,reasoning=profile.effort,
                           output_limit=profile.limit,sdk_version=version('simplecadapi'),
                           binding=visual_input.identity([profile.id,profile.base,profile.path,profile.format,profile.model,profile.effort,profile.limit]))
        doc=dict(case=case['id'],case_sha256=verification.digest(CASE),session_id=project.s['id'],configuration=configuration,
                 observed_at=datetime.now(timezone.utc).isoformat(),
                 inputs=[dict(path='input/reference.png',sha256=item['sha256'],role=item['role'])],artifacts={},
                 observations={name:dict(value=None,evidence=[],note='') for name in case['checks']})
        write(out/'review/measurements.json',doc)
        real_infer=model_api.infer;real_send=model_api.Request.send
        def send(request,*a,**kw):
            if report['actual_send_attempts']>=1:raise RuntimeError('Single authorized request exhausted; no automatic format retry sent')
            report['actual_send_attempts']+=1;save()
            return real_send(request,*a,**kw)
        def infer(data,image=None,watch=lambda _:None):
            answer,metrics=real_infer(data,image,watch)
            requests.append(dict(task=data.get('task'),answer=deepcopy(answer),metrics=deepcopy(metrics)))
            report['completed_model_calls']+=1;save();write(out/'evidence/requests.json',requests)
            return answer,metrics
        files=[dict(filename=item['upload_name'],role=item['role'],image='data:image/png;base64,'+base64.b64encode(raw).decode())]
        with patch.object(providers,'selected',return_value=profile),patch.object(model_api,'infer',infer),patch.object(model_api.Request,'send',send):
            project.action(dict(op='generate',text=case['input']['text'],mode='diagnose',delivery='proposal',revision=project.s['revision'],files=files))
            until=time.monotonic()+1800
            while project.s['stage'] in wf.ACTIVE:
                if time.monotonic()>until:
                    project.action(dict(op='stop',job=project.s['job']));raise RuntimeError('Drawing observation exceeded task budget')
                time.sleep(.3)
        if project.s.get('error') or project.s['stage']=='failed':raise RuntimeError(project.s.get('error') or 'Drawing observation failed')
        last,audit=finalize_records(doc,case,project.s,requests,out,write,verification)
        public=project.public();notes=public.get('visual_evidence') or {}
        if not notes.get('rows') or notes.get('status')!='linked_unverified':
            raise AssertionError('Diagnostic evidence is missing, rejected or not linked to the actual request')
        if project.s['draft'] or project.s['history']:raise AssertionError('Observation-only task unexpectedly created geometry')
        write(out/'evidence/public-state.json',public)
        if verification.digest(config)!=config_sha:raise AssertionError('Original model configuration changed')
        if profile.key:
            for path in out.rglob('*'):
                if path.is_file() and path.suffix in ('.json','.md','.txt','.log','.py','.sca') and profile.key.encode() in path.read_bytes():
                    raise AssertionError('Plaintext key detected in evidence')
        report.update(status='awaiting_independent_drawing_review',configuration=configuration,
                      reported_model=last['metrics'].get('model'),usage=last['metrics'].get('usage'),
                      evidence_rows=len(notes['rows']),original_configuration_unchanged=True,plaintext_key_scan='passed')
        save();print(safe(dict(status=report['status'],model=profile.model,actual_send_attempts=report['actual_send_attempts'],
                              evidence_rows=len(notes['rows']),summary=last['answer'].get('summary'))),flush=True)
        return 0
    except Exception as exc:
        if project is not None and project.s['stage'] in wf.ACTIVE:project.action(dict(op='stop',job=project.s['job']))
        report.update(status='stopped_on_problem',error_type=type(exc).__name__,error=str(exc));save()
        print(safe(dict(status=report['status'],error_type=type(exc).__name__,error=str(exc))),flush=True)
        return 1
    finally:
        if 'execution' in locals():execution.runner.close();foresight.runner.close()


if __name__=='__main__':raise SystemExit(main())
