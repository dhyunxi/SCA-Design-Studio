"""Build a local, single-file, x64 Windows trial. API-only edition, no user data or account-backed client."""
import os,sys,hashlib,zipfile,subprocess,shutil
from pathlib import Path
D=Path(__file__).resolve().parent
APP=D.parent; ROOT=APP.parent; BUILD=D/'build';BUILD.mkdir(exist_ok=True)
PY=Path(sys.base_prefix)
LIB=PY/'Lib'
SITE=Path(sys.prefix)/'Lib/site-packages'
assert sys.version_info[:2]==(3,13) and SITE.is_dir() and (SITE/'simplecadapi').is_dir()
def tree(z,src,dst,ignore=()):
    for sub,dirs,files in os.walk(src):
        dirs[:]=sorted(d for d in dirs if d not in ('__pycache__','.git','.pytest_cache','.ipynb_checkpoints','__marimo__') and d not in ignore)
        for n in sorted(files):
            if n in ('direct_url.json','uv_cache.json','uv_build.json','RECORD') or n.endswith(('.pyc','.pyo','.log','.bak')):continue
            p=Path(sub)/n
            if p.is_symlink():raise ValueError(p)
            z.write(p,Path(dst)/p.relative_to(src))
def runtime():
    target=BUILD/'runtime.zip'
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for name in ('python.exe','python313.dll','python3.dll','vcruntime140.dll','vcruntime140_1.dll','LICENSE.txt'):
            z.write(PY/name,name)
        tree(z,PY/'DLLs','DLLs')
        tree(z,LIB,'Lib',('site-packages','test','idlelib','turtledemo','tkinter','ensurepip'))
        tree(z,SITE,'Lib/site-packages',tuple(p.name for p in SITE.iterdir() if p.name=='pip' or (p.name.startswith('pip-') and p.name.endswith('.dist-info'))))
        if not (SITE/'pypdf').exists():
            for p in (LIB/'site-packages').glob('pypdf*'):
                if p.is_dir() and (p.name=='pypdf' or p.name.startswith('pypdf-')):tree(z,p,'Lib/site-packages/'+p.name)
    print('Runtime size',target.stat().st_size,flush=True)
def application():
    with zipfile.ZipFile(BUILD/'application-api.zip','w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for name in ('assembly.py','assembly_check.py','motion_contract.py','outcome.py','fit_geometry.py','nominal.py','design_brief.py','prebuild.py','cad_debug.py','cad_probe.py','model_contract.py','agent_loop.py','context_pack.py','edit_action.py','milestones.py','model_api.py','proposal_io.py','provider_settings.py','provider.js','provider.css','cursor-orbit.js','explode.js','joint-actions.js','assembly.js','assembly.css','previews.py','gallery.js','gallery.css','conversations.py','conversations.js','conversations.css','partmap.py','partbar.js','partbar.css','companion.py','surface.js','surface.css','speech.js','motion.js','planning.py','findings.js','roadmap.js','roadmap.css','commitments.py','decision_flow.py','foresight.py','preview_native.py','trial.js','trial.css','preview-view.js',
                     'cad.py','geometry.py','visual_input.py','visual_evidence.py','requirement_state.py','workflow.py','server.py','studio.py','capabilities.py','methods.json','variants.py','samples.py','sample_catalog.json','native_runner.py','execution.py','solidproof.py','bores.py','criteria.py','memory.py','workbench.js','workbench.css','harness.css','sample-tray.png','sample-seat.png','sample-armchair.png','sample-joined.png','sample-fittings.png','sample-roller.png','sample-drawer.png','sample-clip.png','sample-phone.png','harness.js','files.js','timeline.py','review.py','assets.py','viewer.js','studio.html','studio.css','studio.js','index.html','ui.css','engine.js','app.js','scene.js','logo.svg','stand.template'):
            z.write(APP/name,'app/'+name)
        tree(z,APP/'design_kit','app/design_kit')
        tree(z,APP/'vendor','app/vendor')
        for name in ('项目研究/验证/measure_plate.py','SimpleCADAPI/examples/flange_plate/flange_plate.py','SimpleCADAPI/docs/skill/references/domains/requirement-refinement.md','SimpleCADAPI/LICENSE'):
            z.write(ROOT/name,name)
        for n in ('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll'):
            z.write(BUILD/n,n)
        if (BUILD/'WebView2License.txt').is_file():z.write(BUILD/'WebView2License.txt','WebView2License.txt')
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def build():
    application()
    runtime_file=(ROOT/'environment/runtime.zip') if '--app-only' in sys.argv else BUILD/'runtime.zip';app_file=BUILD/'application-api.zip'
    hashes=(digest(runtime_file),digest(app_file))
    version=BUILD/'version-api.cs'
    version.write_text('internal static class Payload {public const string Runtime="%s", App="%s";}'%hashes,encoding='ascii')
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    release=ROOT/'dist';release.mkdir(exist_ok=True)
    target=release/'SCA设计工作台-自配版.exe'
    result=BUILD/'SCAStudio-API.exe'
    args=[str(csc),'/nologo','/target:winexe','/platform:x64','/optimize+','/codepage:65001',
        '/reference:'+str(next((Path(os.environ['WINDIR'])/'Microsoft.NET/assembly/GAC_MSIL/System.Speech').glob('*/System.Speech.dll'))),
        '/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll','/reference:System.Windows.Forms.dll','/reference:System.Drawing.dll',
        '/reference:Microsoft.Web.WebView2.WinForms.dll','/reference:Microsoft.Web.WebView2.Core.dll',
        '/resource:application-api.zip,app','/resource:'+str(runtime_file)+',python','/win32manifest:'+str(D/'app.manifest'),'/win32icon:studio.ico',
        '/out:'+str(result),str(version),str(D/'Desktop.cs'),str(D/'VoiceInput.cs')]
    subprocess.run(args,cwd=BUILD,check=True)
    if '--candidate' in sys.argv:
        target=result
    else:
        result.replace(target)
    print(target,target.stat().st_size,digest(target))
if __name__=='__main__':
    if '--app-only' not in sys.argv:runtime()
    if '--runtime-only' not in sys.argv:build()
