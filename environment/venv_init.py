"""Create a normal pip-enabled venv without a global Python or network access."""
from pathlib import Path
import base64,csv,hashlib,io,json,os,subprocess,sys,tempfile,venv,zipfile
ENV=Path(__file__).resolve().parent
ROOT=ENV.parent
DEST=ROOT/'.venv-sca'
SEED=ENV/'build'
PY=DEST/'Scripts/python.exe'

def digest(f):
    with f.open('rb') as fd:return hashlib.file_digest(fd,'sha256').hexdigest()

def wheels(out):
    # Reconstruct local install images from the exact distributed files. These
    # wheels exist only inside this installation run, never for publication.
    owners=json.loads((ENV/'distribution-files.json').read_bytes())
    prefix='Lib/site-packages/'
    with zipfile.ZipFile(ENV/'runtime.zip') as src:
        for dist, entries in sorted(owners.items()):
            tags=[t[5:].strip() for t in src.read(prefix+dist+'/WHEEL').decode().splitlines() if t.startswith('Tag: ')]
            tag=next((t for t in tags if t.startswith(('cp313-','py3-'))),tags[0])
            name=dist.removesuffix('.dist-info')+'-'+tag+'.whl'
            records=io.StringIO(newline='')
            table=csv.writer(records,lineterminator='\n')
            with zipfile.ZipFile(out/name,'w',zipfile.ZIP_STORED) as dest:
                for entry in entries:
                    if entry in [dist+'/'+n for n in ('INSTALLER','REQUESTED','RECORD','direct_url.json','uv_cache.json','uv_build.json')]:continue
                    data=src.read(prefix+entry)
                    dest.writestr(entry,data)
                    h=base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode()
                    table.writerow((entry,'sha256='+h,str(len(data))))
                table.writerow((dist+'/RECORD','',''))
                dest.writestr(dist+'/RECORD',records.getvalue().encode())
    print('离线依赖准备完毕，共',len(owners),'项。',flush=True)

def run(*args):
    subprocess.run([str(PY),'-s','-B',*map(str,args)],cwd=ROOT,check=True,timeout=900)
def main():
    if DEST.exists():
        if not (DEST/'team.ready').is_file():
            raise SystemExit('已有 .venv-sca，程序不会覆盖。请先将它改名，或直接启动便携模式。')
        run('-m','pip','--isolated','check')
        print('开发环境已经就绪。要改用原版依赖，可运行 启动开发版.cmd -Portable。')
        return
    if len(str(ROOT))>99:raise SystemExit('解压路径较长，请移到更短的本机路径，例如 D:\\CAD\\SCA-Team。')
    snapshot=json.loads((ENV/'baseline.json').read_bytes())
    if digest(ENV/'runtime.zip')!=snapshot['sha256_runtime']:raise SystemExit('runtime.zip 与本版记录不符。')
    seed_hash,seed_name=(SEED/'seed.sha256').read_text('ascii').strip().split('  ')
    wheel=SEED/seed_name
    if digest(wheel)!=seed_hash:raise SystemExit('pip 种子包校验失败。')
    print('正在为这份源码建立独立的 Python 开发环境。首次初始化需要约 1.2 GB 临时空间。',flush=True)
    venv.EnvBuilder(with_pip=False,symlinks=False).create(DEST)
    os.environ.update(PIP_CONFIG_FILE=os.devnull,PIP_DISABLE_PIP_VERSION_CHECK='1',PIP_NO_INDEX='1',PIP_NO_CACHE_DIR='1')
    main="import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('pip',run_name='__main__')"
    install=['--isolated','--disable-pip-version-check','install','--no-index','--no-cache-dir','--no-compile','--quiet','--no-deps']
    run('-c',main,wheel,*install,wheel)
    with tempfile.TemporaryDirectory(prefix='scaw-') as tmp:
        wheels(Path(tmp))
        run('-m','pip',*install,'--find-links',tmp,'-r',ENV/'requirements.txt')
    run('-m','pip','--isolated','check')
    run('-c','import simplecadapi,OCP,pypdf,marimo,numpy;from simplecadapi.cli import main')
    (DEST/'team.ready').write_text(snapshot['sha256_runtime']+'\n'+str(ROOT),encoding='utf8')
    print('初始化完成。启动、测试和调试会自动使用 .venv-sca。')
    print('IDE 解释器',PY)

if __name__=='__main__':main()

