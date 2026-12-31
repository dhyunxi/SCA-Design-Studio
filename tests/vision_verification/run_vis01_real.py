"""Explicitly authorized VIS-01 stage; recognition is left pending for independent review."""
import argparse,base64
from copy import deepcopy
from datetime import datetime,timezone
import hashlib,json,os
from pathlib import Path
import shutil,subprocess,sys,time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]


def finalize_records(document,stage,state,requests,out,write,checker):
    """Use the actual response receipt in both diagnosis and modeling modes."""
    actual=[r for r in requests if r.get('metrics',{}).get('visual_input',{}).get('image_count')]
    if not actual:raise AssertionError('No actual image-bearing model response')
    last=actual[-1];audit=last['metrics']['visual_input']
    expected=document['inputs'][0]
    if (audit['status']!='response_received' or audit['image_count']!=1 or len(audit['images'])!=1
        or audit['images'][0]['sha256']!=expected['sha256'] or audit['images'][0]['slot']!=1
        or audit['images'][0]['role']!=expected['role']
        or audit['images'][0]['name']!=stage['input']['images'][0]['upload_name']
        or not any(a.get('http')==200 and a.get('submitted') for a in audit['attempts'])):
        raise AssertionError('Actual transport receipt does not match the frozen current image')
    if audit['model_binding']['model_id']!=state['id'] or audit['images'][0]['source_revision']!=1:
        raise AssertionError('Fresh-session image provenance mismatch')
    if last['answer'].get('questions'):raise AssertionError('Unexpected clarification; stopped without giving image answers')
    # Diagnostic answers deliberately preserve old turns; the receipt is authoritative.
    manifest=dict(schema='visual-input-1',**deepcopy(audit['model_binding']),images=deepcopy(audit['images']),
                  interpretation='unverified',origin='actual_model_request_receipt')
    document['configuration']['reported_model']=last['metrics'].get('model')
    write(out/'evidence/interaction.json',dict(prompt=stage['input']['text'],session_id=state['id'],
                                             answer=last['answer'],inspection=state.get('inspection')))
    write(out/'evidence/visual-evidence.json',dict(manifest=manifest,request_id=audit['id'],
                     observations=last['metrics'].get('visual_evidence'),interpretation='unverified',review_status='pending'))
    for name,path in [('interaction','evidence/interaction.json'),('requests','evidence/requests.json'),
                      ('visual_evidence','evidence/visual-evidence.json')]:
        document['artifacts'][name]=dict(path=path,sha256=checker.digest(out/path))
    for key in ('input.current_bytes','input.actual_response','input.provenance'):
        document['observations'][key].update(value=True,evidence=['evidence/requests.json','evidence/visual-evidence.json'],
                                              note='Validated actual receipt, frozen SHA, slot, source revision and project binding')
    write(out/'review/measurements.json',document)
    return last,audit


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=['a','b'],required=True)
    parser.add_argument('--settings-home',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--reuse',type=Path,help='Copy an existing response stage into a new output without another model request')
    parser.add_argument('--baseline',type=Path,help='Passed A stage required before a fresh B request')
    args=parser.parse_args()
    import verification as check_protocol
    protocol=check_protocol.validate(check_protocol.read(check_protocol.PROTOCOL))
    digest=check_protocol.digest(check_protocol.PROTOCOL)
    _,stage=check_protocol.find(protocol,'VIS-01',args.stage)
    out=args.out.resolve()
    if args.reuse:
        prior=args.reuse.resolve()
        shutil.copytree(prior,out)
        shutil.copyfile(out/'execution-report.json',out/'original-execution-report.json')
        document=check_protocol.read(out/'review/measurements.json')
        if document['case']!='VIS-01' or document['stage']!=args.stage or document['protocol_sha256']!=digest:
            raise ValueError('Existing response uses another stage or protocol')
    else:document=check_protocol.initialize(protocol,'VIS-01',args.stage,out,digest)
    os.environ.update(SCA_TEAM_BATCH='1',SCA_API_HOME=str(args.settings_home.resolve()),SCA_PROJECTS_DIR=str(out/'projects'))
    sys.path.insert(0,str(ROOT/'需求工作台'))
    import provider_settings as providers
    profile=None;project=None;requests=[]
    report=dict(case='VIS-01',stage=args.stage,status='running',model_entry_attempts=0,completed_model_calls=0,
                reused_response=bool(args.reuse),additional_model_calls=0,
                recognition='pending_independent_review',plaintext_key_file_read=False,original_configuration_unchanged=None)

    def safe(value):
        text=json.dumps(value,ensure_ascii=False,indent=2,default=str)
        return text.replace(profile.key,'[REDACTED]') if profile and profile.key else text

    def write(path,value):path.write_text(safe(value)+'\n',encoding='utf-8')
    def save():write(out/'execution-report.json',report)

    try:
        save()
        config=providers.path();config_sha=hashlib.sha256(config.read_bytes()).hexdigest()
        profile=providers.selected()
        os.environ['SCA_API_HOME']=str(out/'isolated-home')
        import visual_input
        from importlib.metadata import version
        configuration=dict(application_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip(),
                           platform=sys.platform,provider=profile.id,requested_model=profile.model,reported_model=None,
                           protocol=profile.format,sdk_version=version('simplecadapi'),reasoning=profile.effort,output_limit=profile.limit,
                           configuration_binding=visual_input.identity([profile.id,profile.base,profile.path,profile.format,
                                                                        profile.model,profile.stream,profile.json_mode,profile.effort,profile.limit]))
        if args.reuse:
            old=check_protocol.read(args.reuse/'execution-report.json')
            if config.stat().st_mtime_ns>(args.reuse/'review/run-plan.json').stat().st_mtime_ns:
                raise AssertionError('Configuration changed after the original response; cannot reconstruct A/B controls')
            requests=check_protocol.read(out/'evidence/requests.json')
            state=check_protocol.read(out/'projects'/old['project_id']/'project.json')
            audit=requests[-1]['metrics']['visual_input']
            if (audit['requested_model']!=profile.model or audit['provider_id']!=profile.id or audit['format']!=profile.format
                or requests[-1]['metrics'].get('effort',profile.effort)!=profile.effort):
                raise AssertionError('Reused response and unchanged configuration disagree')
            report.update(project_id=state['id'],model_entry_attempts=old['model_entry_attempts'],
                          completed_model_calls=old['completed_model_calls'],recovery_source=str(args.reuse),
                          original_requests_sha256=check_protocol.digest(args.reuse/'evidence/requests.json'),
                          configuration_recovery='Existing encrypted profile predates original run; actual receipt model/format/effort matched')
        else:
            if args.stage=='b':
                if not args.baseline:raise AssertionError('Passed A baseline required before sending B')
                baseline=check_protocol.read(args.baseline/'review/comparison.json')
                first=check_protocol.read(args.baseline/'review/measurements.json')
                if not baseline['comparison_passed'] or first['configuration']['configuration_binding']!=configuration['configuration_binding']:
                    raise AssertionError('A not passed or model configuration differs; B was not sent')
            import workflow as wf,model_api,execution,foresight
            project=wf.new();report['project_id']=project.s['id']
            state=project.s
        document.update(session_id=state['id'],configuration=configuration,
                        provenance=dict(operator='Codex Windows real VIS-01 runner',tool_version='run_vis01_real-1',
                                        observed_at=datetime.now(timezone.utc).isoformat(),
                                        method='Actual workflow attachment/request receipts; recognition reviewed separately from model output'))
        write(out/'review/measurements.json',document)
        report['configuration']=configuration;save()
        files=[]
        for row in stage['input']['images']:
            image=protocol['images'][row['id']];path=check_protocol.file(check_protocol.ROOT,image['path']);raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=image['sha256']:raise AssertionError('Frozen image digest mismatch')
            files.append(dict(filename=row['upload_name'],role=row['role'],image='data:image/png;base64,'+base64.b64encode(raw).decode()))
        real_infer=model_api.infer if not args.reuse else None
        def invoke(data,image=None,watch=lambda _:None):
            report['model_entry_attempts']+=1;save()
            try:answer,metrics=real_infer(data,image,watch)
            except Exception as exc:
                requests.append(dict(task=data.get('task'),error_type=type(exc).__name__))
                write(out/'evidence/requests.json',requests);raise
            requests.append(dict(task=data.get('task'),answer=deepcopy(answer),metrics=deepcopy(metrics)))
            report['completed_model_calls']+=1;save()
            report['additional_model_calls']+=1
            write(out/'evidence/requests.json',requests)
            return answer,metrics
        if not args.reuse:
            with patch.object(providers,'selected',return_value=profile),patch.object(model_api,'infer',invoke):
                project.action(dict(op='generate',text=stage['input']['text'],mode='diagnose',delivery='proposal',
                                    revision=project.s['revision'],files=files))
                until=time.monotonic()+1800
                while project.s['stage'] in wf.ACTIVE:
                    if time.monotonic()>until:
                        project.action(dict(op='stop',job=project.s['job']))
                        raise AssertionError('VIS-01 exceeded task budget')
                    time.sleep(.3)
            state=project.s
        if state.get('error') or state['stage']=='failed':raise RuntimeError(state.get('error') or 'VIS-01 workflow failed')
        last,audit=finalize_records(document,stage,state,requests,out,write,check_protocol)
        report.update(status='awaiting_recognition_review',model=profile.model,reported_model=last['metrics'].get('model'),
                      configuration=configuration,request_ids=[r['metrics']['visual_input']['id'] for r in requests if r.get('metrics',{}).get('visual_input',{}).get('image_count')],
                      original_configuration_unchanged=hashlib.sha256(config.read_bytes()).hexdigest()==config_sha)
        if not report['original_configuration_unchanged']:raise AssertionError('Original configuration changed')
        if profile.key:
            for path in out.rglob('*'):
                if path.is_file() and path.suffix in ('.json','.md','.txt','.log','.py','.sca') and profile.key.encode() in path.read_bytes():
                    raise AssertionError('Plaintext credential detected; evidence must not be shared')
        report['plaintext_key_scan']='passed';save()
        print(safe(dict(status=report['status'],stage=args.stage,model=profile.model,
                        completed_model_calls=report['completed_model_calls'],answer=last['answer'].get('summary'))),flush=True)
        return 0
    except Exception as exc:
        if project is not None and project.s['stage'] in wf.ACTIVE:project.action(dict(op='stop',job=project.s['job']))
        report.update(status='stopped_on_problem',error_type=type(exc).__name__,error=str(exc));save()
        print(safe(dict(status=report['status'],error_type=type(exc).__name__,error=str(exc))),flush=True)
        return 1
    finally:
        if 'execution' in locals():execution.runner.close();foresight.runner.close()


if __name__=='__main__':raise SystemExit(main())
