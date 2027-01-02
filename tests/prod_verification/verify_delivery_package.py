"""Actual saved ZIP export, source-only CLI rebuild and parameter edit. No model access."""
import argparse
from copy import deepcopy
import hashlib,http.client,io,json,os
from pathlib import Path
import re,shutil,subprocess,sys,threading,time,zipfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--case',choices=['T1','T2','T3'],default='T3')
    args=parser.parse_args()
    original=args.state.read_bytes();original_sha=hashlib.sha256(original).hexdigest()
    d=deepcopy(json.loads(original)['draft']['design'])
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    os.environ.update(SCA_TEAM_BATCH='1',SCA_API_HOME=str(out/'unused-settings'),SCA_PROJECTS_DIR=str(out/'projects'))
    sys.path.insert(0,str(ROOT/'需求工作台'))
    import workflow as wf,studio,model_api,provider_settings,execution,foresight
    from design_kit import delivery,model_state
    def verify(stage,edited=False):
        if args.case=='T1':
            from measure_t1 import verify as measure
            return measure(stage,'blind_hole',parameters={'through_diameter':7} if edited else None)
        if args.case=='T2':
            from measure_t2 import verify as measure
            return measure(stage,'wheel_width_change',parameters=(14,28) if edited else None)
        from measure_t3 import verify as measure
        return measure(stage,'grip_opening',parameters=dict(width=120,grip_x=45.0) if edited else None)
    overrides={'T1':{'hole_dia':7},'T2':{'d':14,'w':28},'T3':{'outer_width':120.0}}[args.case]
    project=wf.new();project.update(stage='proposed',draft=wf.entry(d,{},{}),title=d['title'])
    service=studio.server.ThreadingHTTPServer(('127.0.0.1',0),studio.Studio)
    host,port=service.server_address;url='http://127.0.0.1:'+str(port)
    studio.URL=studio.server.URL=url
    thread=threading.Thread(target=service.serve_forever,daemon=True);thread.start()
    report=dict(status='running',case=args.case,model_calls=0,credentials_read=False,project_id=project.s['id'],checks=[])

    def save():
        (out/'delivery-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')

    def check(name,**details):
        report['checks'].append(dict(name=name,passed=True,**details));save()
        print(json.dumps(dict(check=name,passed=True)),flush=True)

    def request(op,payload):
        connection=http.client.HTTPConnection(host,port,timeout=30)
        try:
            connection.request('POST','/studio/'+op,json.dumps(dict(id=project.s['id'],**payload)),
                               headers={'Origin':url,'X-Workspace':'sca','Content-Type':'application/json'})
            response=connection.getresponse();data=response.read()
            if response.status!=200:raise AssertionError('Unexpected HTTP '+str(response.status)+': '+data.decode('utf8','replace')[:400])
            return data
        finally:connection.close()

    def action(op):
        request('act',dict(op=op,revision=project.s['revision'],model_reference=model_state.reference(project.s),force=True))

    def forbidden(*args,**kwargs):raise AssertionError('Unexpected provider/model access')

    def cli(folder,arguments,name):
        env={k:v for k,v in os.environ.items() if not k.upper().endswith('_API_KEY') and k.upper()!='PYTHONPATH'}
        env.update(PYTHONUTF8='1',PYTHONNOUSERSITE='1')
        command=[sys.executable,'-B','-c','from simplecadapi.cli import main;raise SystemExit(main())',*arguments]
        result=subprocess.run(command,cwd=folder,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=500)
        (folder.parent/(name+'.log')).write_bytes(result.stdout)
        if result.returncode:raise AssertionError('Independent CLI '+name+' failed with exit '+str(result.returncode))

    def rebuild(name,files,manifest,changes=None):
        stage=out/'evidence'/name;folder=stage/'build';folder.mkdir(parents=True)
        for source in manifest['source_files']:(folder/source).write_bytes(files[source])
        if changes:
            path=folder/'model.py';text=path.read_text(encoding='utf-8')
            for key,value in changes.items():
                text,count=re.subn(r"(scad\.var\(['\"]"+re.escape(key)+r"['\"],\s*)[-+0-9.eE]+",lambda m:m[1]+repr(value),text)
                if count!=1:raise AssertionError('Expected one authoritative source parameter: '+key)
            path.write_text(text,encoding='utf-8')
        cli(folder,['run','model.py','--no-cache','--out','rebuilt.scadpkg'],'sca-run')
        cli(folder,['export','rebuilt.scadpkg','--format','step','--output-dir','result'],'sca-export')
        steps=list((folder/'result').rglob('*.step'))
        if len(steps)!=1:raise AssertionError('Expected one independently rebuilt STEP')
        shutil.copyfile(steps[0],folder/'model.step')
        result=verify(stage,edited=bool(changes))
        if not result['comparison_passed']:raise AssertionError('Independent delivery geometry mismatch')
        check(name,parameters=changes,source_files=manifest['source_files'])

    try:
        save()
        with patch.object(model_api,'infer',forbidden),patch.object(provider_settings,'selected',forbidden):
            action('build')
            until=time.monotonic()+500
            while project.s['stage'] in wf.ACTIVE:
                if time.monotonic()>until:raise AssertionError('Delivery baseline build exceeded test budget')
                time.sleep(.2)
            if project.s['stage']!='preview' or project.s.get('error'):
                raise AssertionError('Delivery baseline did not produce a valid preview')
            action('save');saved=deepcopy(project.s['history'][-1]);token=model_state.reference(project.s,saved)
            check('actual-http-build-and-save')
            package=request('zip',dict(build=saved['build'],number=saved['number'],model_reference=token))
            (out/'delivery.zip').write_bytes(package)
            manifest=delivery.verify(package,token)
            with zipfile.ZipFile(io.BytesIO(package)) as archive:files={n:archive.read(n) for n in archive.namelist()}
            extracted=out/'exported';extracted.mkdir()
            for name,data in files.items():(extracted/name).write_bytes(data)
            check('actual-zip-inventory-and-version',manifest=manifest)
            stage=out/'evidence'/'exported-step';(stage/'build').mkdir(parents=True)
            (stage/'build'/'model.step').write_bytes(files['model.step'])
            if not verify(stage)['comparison_passed']:raise AssertionError('Exported STEP independent check failed')
            check('exported-step-independent-geometry')
            rebuild('source-only-cli-rebuild',files,manifest)
            rebuild('source-only-width-120' if args.case=='T3' else 'source-only-parameter-edit',files,manifest,changes=overrides)
            for name,change in [('tampered-source',lambda f:f.update({'model.py':f['model.py']+b'\n# modified\n'})),
                                ('missing-source',lambda f:f.pop(manifest['source_files'][-1]))]:
                changed=dict(files);change(changed);buffer=io.BytesIO()
                with zipfile.ZipFile(buffer,'w') as archive:
                    for member,data in changed.items():archive.writestr(member,data)
                try:delivery.verify(buffer.getvalue(),token)
                except ValueError:pass
                else:raise AssertionError('Expected delivery integrity rejection')
                check(name+'-rejected')
            wf.verify_files(project.dir/saved['build'],saved)
            if hashlib.sha256(args.state.read_bytes()).hexdigest()!=original_sha:
                raise AssertionError('Original source project was modified')
            if (out/'delivery.zip').read_bytes()!=package:raise AssertionError('Original delivery changed during parameter edit')
            check('original-project-and-delivery-preserved')
        report['status']='passed';save()
        print(json.dumps(dict(status='passed',checks=len(report['checks']),model_calls=0)),flush=True)
        return 0
    except Exception as exc:
        report.update(status='stopped_on_problem',error_type=type(exc).__name__,error=str(exc));save()
        print(json.dumps(dict(status=report['status'],error_type=type(exc).__name__,error=str(exc))),flush=True)
        return 1
    finally:
        if project.s['stage'] in wf.ACTIVE:project.action(dict(op='stop',job=project.s['job']))
        service.shutdown();service.server_close();thread.join(timeout=5)
        execution.runner.close();foresight.runner.close()


if __name__=='__main__':raise SystemExit(main())
