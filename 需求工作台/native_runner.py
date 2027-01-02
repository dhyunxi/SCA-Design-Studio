"""Private line protocol for the desktop build service. One working directory per request."""
import contextlib,io,json,os,sys,time,traceback,hashlib
from pathlib import Path
from time import perf_counter
PREFIX='SCA-STUDIO:'

def send(**fields):
    sys.__stdout__.write('\n'+PREFIX+json.dumps(fields,ensure_ascii=True,allow_nan=False)+'\n')
    sys.__stdout__.flush()

def execute(data):
    if data.get('rehearse'):
        from prebuild import native
        return native(data)
    if data.get('preview'):
        from preview_native import run
        old=Path.cwd()
        try:
            os.chdir(data['path'])
            return run(data)
        finally:os.chdir(old)
    import geometry,criteria,solidproof
    from simplecadapi.cli import main
    def cli(args):
        log=io.StringIO()
        with contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
            try:code=main(args)
            except SystemExit as error:code=error.code
        if code:raise ValueError('SimpleCAD 未完成。'+log.getvalue().strip()[-960:])
    folder=Path(data['path']).resolve()
    if not folder.is_dir() or not (folder/'model.py').is_file():raise ValueError('候选目录不完整。')
    if solidproof.digest((folder/'model.py').read_bytes())!=data['source']:raise ValueError('候选源码已变化。')
    old=Path.cwd();cost={}
    def timed(stage,fn):
        send(stage=stage)
        tic=perf_counter()
        try:return fn()
        finally:cost[stage]=round(perf_counter()-tic,4)
    try:
        os.chdir(folder)
        multi=bool(data['design'].get('components'))
        part_events=None
        if multi:
            from design_kit import part_cache
            part_plan=data.get('part_plan')
            if part_plan is None:part_plan=part_cache.plan(data['design'],folder,force=True)
            part_events=part_cache.public_entries(part_plan,'included_in_whole_model_reuse')
        if data['reuse']=='none':
            def construct():
                try:
                    if multi:
                        from simplecadapi.runtime import run_notebook
                        import simplecadapi as scad
                        with part_cache.use_definitions(folder,part_plan) as events:
                            run=run_notebook(folder/'model.py',cache=False)
                            part_events[:]=events
                        scad.capture(run.definition,folder/'model.scadpkg')
                    else:cli(['run','model.py','--no-cache','--out','model.scadpkg'])
                except ValueError:
                    # Replay a failed operation with the same validated interpreter as the live view.
                    from preview_native import replay,FeatureFailure
                    try:replay(data['design'])
                    except FeatureFailure:raise
                    except Exception:pass
                    raise
            timed('building',construct)
        if multi and data['reuse']!='step':
            from simplecadapi.exporter import export_product_package_to_step
            timed('exporting',lambda:export_product_package_to_step(folder/'model.scadpkg',folder/'model.step'))
        elif data['reuse']!='step':
            # A broken native body cannot be fixed by repeatedly exporting the same package.
            solidproof.check_body(solidproof.source_body(folder)[0])
            timed('exporting',lambda:cli(['export','model.scadpkg','--format','step','--output-dir','out']))
            files=list((folder/'out').rglob('*.step'))
            if len(files)!=1:raise ValueError('导出的 STEP 文件数量异常，请重新导出。')
            files[0].replace(folder/'model.step')
        def inspect():
            if multi:
                import assembly_check
                began=perf_counter()
                def matched(count):
                    send(stage='fitting',parts=count,compare_seconds=round(perf_counter()-began,2))
                shape,report=assembly_check.inspect(folder,data['design'],data['expected'],on_match=matched)
            else:
                shape,pair=solidproof.verify_pair(folder)
                report=geometry.inspect_step(folder/'model.step',folder,data['expected'])
                report['pair']=pair
            report['criteria']=criteria.inspect(data['design'],{'targets':data['targets'],'obligations':data.get('obligations',[])},shape,report['bores'],report['actual'])
            return report
        report=timed('checking',inspect)
        report.update(execution=dict(stages=cost,reused=data['reuse'],sdk=geometry.SDK))
        if multi:report['execution']['part_cache']=dict(revision=part_cache.REV,entries=part_events)
        (folder/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    finally:os.chdir(old)

def mainloop():
    for raw in sys.stdin.buffer:
        try:
            obj=json.loads(raw)
            execute(obj)
            send(done=True,ok=True)
        except Exception as exc:
            from design_kit import failure_state
            send(done=True,ok=False,kind=type(exc).__name__,message=str(exc)[-1000:],failure=failure_state.exception(exc))
if __name__=='__main__':mainloop()
