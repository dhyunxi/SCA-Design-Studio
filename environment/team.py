"""Entry point for the Windows team build. No credentials in this distribution."""
from pathlib import Path
import argparse,hashlib,importlib.metadata,json,os,platform,runpy,socket,subprocess,sys,time,zipfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
APP=ROOT/'需求工作台'
TEST=ROOT/'tests'
INFO=json.loads((HERE/'baseline.json').read_bytes())
HOME=Path(os.environ.get('SCA_TEAM_HOME') or Path(os.environ['LOCALAPPDATA'])/'SCAStudio-Team').resolve()
PROJECT=HOME/'dev'/hashlib.sha256(str(ROOT).casefold().encode()).hexdigest()[:10]
INTERPRETER=Path(sys.executable)
VENV=Path(sys.prefix).resolve()==(ROOT/'.venv-sca').resolve()

def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def digest(path):
    with path.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*args,timeout=1200,**kwargs):
    subprocess.run(list(map(str,args)),check=True,timeout=timeout,**kwargs)
def paths():
    return '开发虚拟环境' if VENV else '随包环境'
def env_setup():
    for k in list(os.environ):
        if k.endswith('_API_KEY') or k.startswith(('OPENAI_', 'DEEPSEEK_', 'CODEX_', 'ANTHROPIC_')) or k in ('SCA_WINDOW_ACCESS','SCA_STUDIO_MODEL','PYTHONPATH','PYTHONHOME','VIRTUAL_ENV','SCA_TEST_APP'):
            os.environ.pop(k,None)
    os.environ.update(SCA_API_HOME=str(PROJECT/'settings-home'),SCA_PROJECTS_DIR=str(PROJECT/'designs'),PYTHONNOUSERSITE='1',PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    if VENV:
        marker=ROOT/'.venv-sca'/'team.ready'
        if marker.is_file():
            lines=marker.read_text('utf8').splitlines()
            need(len(lines)==2 and lines[0]==INFO['sha256_runtime'] and Path(lines[1])==ROOT,'源码路径或运行包已变。请用 -Portable 启动，或将 .venv-sca 改名后重新初始化。')
    print('SCA 1.17.0   |   '+paths()+'   |   Python '+platform.python_version(),flush=True)
def check():
    need(sys.platform=='win32' and sys.maxsize>2**32 and sys.version_info[:2]==(3,13),'需要 64 位 Windows 和随包 Python 3.13。')
    print('当前解释器',INTERPRETER)
    print('开发数据目录',PROJECT)
    for f,d in [('runtime.zip','sha256_runtime'),('build/webview2.zip','sha256_sdk')]:
        need(digest(HERE/f)==INFO[d],f+' 校验失败，请从原包恢复。')
    tracked={**INFO['source_files'],**INFO.get('doc_links',{})}
    changed=[f for f,s in tracked.items()if not (ROOT/f).is_file()or digest(ROOT/f)!=s]
    if changed:
        print('与发布时不同的文件（开发过程中允许改动）',len(changed),', '.join(changed[:8]))
    else:print('工作台源码及配套文件与团队交接记录一致，共',len(INFO['source_files']),'项。')
    versions={}
    for line in (HERE/'requirements.txt').read_text('utf8').splitlines():
        name,pin=line.split('==')
        versions[name]=importlib.metadata.version(name)
        if versions[name]!=pin:print('本地依赖版本已改动',name,pin,'→',versions[name])
    print('已找到',len(versions),'个基础依赖。')
    sys.path.insert(0,str(APP))
    import simplecadapi, OCP, marimo, pypdf, studio
    from design_kit import repair_book
    from simplecadapi.cli import main
    sys.path.insert(0,str(ROOT/"项目研究/验证"))
    import measure_plate
    need(Path(studio.__file__).resolve().parent==APP,'导入来源错误。')
    need(any((p/'failure-and-repair.md').is_file() for p in repair_book.sources()),'没有找到 SCA 返修手册。')
    for name in ('simplecadapi','cadquery-ocp-novtk','marimo','pypdf'):
        print('  ',name,versions[name])
    print('引擎、PDF 读取、量具、知识库与工作台模块已载入。')
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    print('桌面编译器', '已找到' if csc.exists() else '未找到，需要 .NET Framework 4.x 才能打包')
    if VENV:run(INTERPRETER,'-m','pip','--isolated','check')
def launch(port,browser):
    # workflow.load creates its last directory only. The entire team tree starts empty.
    (PROJECT/'designs').mkdir(parents=True,exist_ok=True)
    (PROJECT/'settings-home').mkdir(parents=True,exist_ok=True)
    need(port==0 or 1024<=port<=65535,'开发端口应在 1024 至 65535 之间。')
    need(port not in (18760,18748),'请避开个人版和自配版端口。')
    with socket.socket()as gate:
        try:gate.bind(('127.0.0.1',port or 18771))
        except OSError:
            if port:raise RuntimeError('自选端口已占用，请关闭占用进程或省略 -Port。')
            gate.bind(('127.0.0.1',0))
        port=gate.getsockname()[1]
    os.environ['SCA_STUDIO_PORT']=str(port)
    print('当前源码',APP)
    print('独立数据',PROJECT)
    print('按 Ctrl+C 停止服务。修改 Python 后请重新启动，网页资源可用 Ctrl+F5 刷新。')
    os.chdir(APP)
    sys.path.insert(0,str(APP))
    sys.argv=['studio.py']+(['--open'] if browser else [])
    runpy.run_path(str(APP/'studio.py'),run_name='__main__')
def build(full):
    desktop=APP/'desktop'
    need((HERE/'build/webview2.zip').is_file(),'找不到桌面编译依赖。')
    need(not full or VENV,'完整打包需要先初始化独立开发环境。')
    need(digest(HERE/'runtime.zip')==INFO['sha256_runtime'],'随包环境改变，请恢复原始环境。')
    # Use the baseline runtime on the common path. -Full rebuilds with new packages.
    py=INTERPRETER if full else Path(sys.base_prefix)/'python.exe'
    need(py.is_file(),'找不到基础 Python。')
    print('正在编译桌面程序。'+('将重新收集虚拟环境中的依赖。' if full else '沿用发布版依赖，有新依赖时请使用 -Full。'))
    ps=Path(os.environ['WINDIR'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    env=dict(os.environ,SCA_TEAM_BUILD_PYTHON=str(py))
    env.pop('PSModulePath',None)
    run(ps,'-NoLogo','-NoProfile','-ExecutionPolicy','RemoteSigned','-File',desktop/'Build.ps1',*([]if full else['-AppOnly']),cwd=ROOT,env=env)
    with zipfile.ZipFile(desktop/'build/application-api.zip')as f:
        expected={'app/'+k.split('/',1)[1] if k.startswith('需求工作台/') else k for k in INFO['source_files']}
        missing=expected-set(f.namelist())
        if missing:print('提醒，发布清单中已有以下文件发生移除，请确认',sorted(missing))
        for name in f.namelist():
            if name.startswith('app/'):need(f.read(name)==(APP/name[4:]).read_bytes(),'打包内容与源码不一致 '+name)
    outfile=ROOT/'dist/SCA设计工作台-自配版.exe'
    need(outfile.is_file(),'未找到编译结果。')
    print('生成成功',outfile)
    print('SHA-256',digest(outfile))
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('task',choices=['start','check','test','replay','build'])
    parser.add_argument('--port',type=int,default=0)
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--full',action='store_true')
    args=parser.parse_args()
    env_setup()
    if args.task=='start':launch(args.port,not args.no_browser)
    elif args.task=='check':check()
    elif args.task=='build':build(args.full)
    else:
        test=TEST/('smoke.py' if args.task=='test' else 'replay.py')
        run(INTERPRETER,'-B','-s','-u',test,cwd=ROOT)
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('已停止开发服务。')
    except Exception as exc:
        print('操作未完成。',exc,file=sys.stderr)
        sys.exit(1)

