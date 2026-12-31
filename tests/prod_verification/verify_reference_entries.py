"""Actual local HTTP edit/export and CAD checks, without provider access."""
import argparse
from copy import deepcopy
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time
import zipfile

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    original=json.loads(args.state.read_text(encoding='utf-8'))
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    os.environ.update(SCA_API_HOME=str(out/'unused-settings'),SCA_PROJECTS_DIR=str(out/'projects'))
    (out/'projects').mkdir()
    sys.path.insert(0,str(ROOT/'需求工作台'))
    import workflow as wf,studio,execution,foresight
    from design_kit import model_state
    from measure_t3 import verify
    project=wf.new()
    d=deepcopy(original['draft']['design'])
    project.update(stage='proposed',title=d['title'],draft=wf.entry(d,{},{}))
    service=studio.server.ThreadingHTTPServer(('127.0.0.1',0),studio.Studio)
    host,port=service.server_address
    url='http://127.0.0.1:'+str(port)
    studio.URL=studio.server.URL=url
    thread=threading.Thread(target=service.serve_forever,daemon=True);thread.start()
    report=dict(status='running',model_calls=0,credentials_read=False,checks=[],project_id=project.s['id'])

    def save():
        (out/'entry-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')

    def request(op,payload,expected=200):
        connection=http.client.HTTPConnection(host,port,timeout=30)
        try:
            connection.request('POST','/studio/'+op,json.dumps(dict(id=project.s['id'],**payload)),
                               headers={'Origin':url,'X-Workspace':'sca','Content-Type':'application/json'})
            response=connection.getresponse();data=response.read()
            if response.status!=expected:
                detail=json.loads(data).get('error','') if 'application/json' in response.getheader('Content-Type','') else ''
                raise ValueError('Unexpected HTTP '+str(response.status)+' at '+op+' '+detail)
            return data
        finally:connection.close()

    def check(name):
        report['checks'].append(dict(name=name,passed=True));save()
        print(json.dumps(dict(check=name,passed=True)),flush=True)

    def action(op,reference=None,**extra):
        return request('act',dict(op=op,revision=project.s['revision'],model_reference=reference or model_state.reference(project.s),**extra))

    def wait_and_capture(name):
        started=time.monotonic()
        while project.s['stage'] in wf.ACTIVE:
            if time.monotonic()-started>500:
                project.action(dict(op='stop',job=project.s['job']))
                raise ValueError('CAD entry test exceeded its time budget')
            time.sleep(.2)
        if project.s['stage']!='preview' or project.s.get('error'):
            raise ValueError(project.s.get('error') or 'Expected built preview')
        candidate=wf.current(project.s)
        stage=out/'evidence'/name;stage.mkdir(parents=True)
        shutil.copytree(project.dir/candidate['build'],stage/'build')
        result=verify(stage,'grip_opening')
        if not result['comparison_passed']:raise ValueError('Independent STEP check failed')
        check(name)

    try:
        save()
        action('build',mode='revise',force=True)
        wait_and_capture('http-build')
        action('save')
        saved=project.public()['history'][-1]
        token=saved['model_reference']
        payload=dict(build=saved['build'],number=saved['number'],model_reference=token)
        step=request('step',payload)
        if hashlib.sha256(step).hexdigest()!=saved['hashes']['model.step']:
            raise ValueError('Exported STEP digest mismatch')
        check('saved-step-export')
        package=request('zip',payload)
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            if archive.testzip() or json.loads(archive.read('model-reference.json'))!=token:
                raise ValueError('ZIP reference manifest mismatch')
            if hashlib.sha256(archive.read('model.step')).hexdigest()!=saved['hashes']['model.step']:
                raise ValueError('ZIP STEP digest mismatch')
        check('saved-zip-reference-manifest')
        action('build',mode='revise',force=True)
        wait_and_capture('http-rebuild')
        if model_state.reference(project.s)['build']==token['build']:
            raise ValueError('Rebuild did not create a distinct build identity')
        before=project.s['revision']
        request('act',dict(op='lock',key='outer_width',revision=before,model_reference=token),expected=422)
        if project.s['revision']!=before:raise ValueError('Stale edit changed project state')
        check('old-build-reference-rejected-before-edit')
        wrong=dict(model_state.reference(project.s),model_id='other-project')
        request('act',dict(op='lock',key='outer_width',revision=before,model_reference=wrong),expected=422)
        check('cross-project-edit-rejected')
        wrong=dict(model_state.reference(project.s),occurrence_id='missing',feature_id='missing')
        request('act',dict(op='lock',key='outer_width',revision=before,model_reference=wrong),expected=422)
        check('unknown-feature-reference-rejected')
        request('step',dict(payload,model_reference=model_state.reference(project.s)),expected=422)
        check('current-token-cannot-export-another-saved-build')
        if hashlib.sha256(request('step',payload)).hexdigest()!=saved['hashes']['model.step']:
            raise ValueError('Historical STEP export changed after rebuild')
        check('historical-export-still-allowed')
        action('lock',key='outer_width')
        if project.s['locks'].get('outer_width')!=110:
            raise ValueError('Valid current edit was not applied')
        check('current-reference-edit-accepted')
        path=project.dir/saved['build']/'model.step';original_step=path.read_bytes()
        try:
            path.write_bytes(original_step+b'\nTAMPERED TEST COPY\n')
            request('step',payload,expected=422)
        finally:path.write_bytes(original_step)
        check('file-integrity-check-still-enforced')
        report['status']='passed';save()
        print(json.dumps(dict(status='passed',checks=len(report['checks']),model_calls=0)),flush=True)
        return 0
    except Exception as exc:
        report.update(status='stopped_on_problem',error=str(exc));save()
        print(json.dumps(dict(status=report['status'],error=str(exc)),ensure_ascii=False),flush=True)
        return 1
    finally:
        service.shutdown();service.server_close();thread.join(timeout=5)
        execution.runner.close();foresight.runner.close()


if __name__=='__main__':raise SystemExit(main())
