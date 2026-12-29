"""One offline check through the same SCA builder and STEP gauge as the workbench."""
from pathlib import Path
import os,sys,tempfile,zipfile,io
from contextlib import chdir

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
APP=ROOT/'需求工作台'
sys.path.insert(0,str(APP))

def check(condition,message):
    if not condition:raise RuntimeError(message)

def main():
    with tempfile.TemporaryDirectory(prefix='sca-local-') as folder, chdir(folder):
        os.environ.update(SCA_API_HOME=folder,SCA_PROJECTS_DIR=str(Path(folder)/'designs'))
        import cad
        spec={'part':'flange','params':dict(od=100,pcd=84.5,bore=30,holes=[10]*8),'format':'zip'}
        print('在临时目录建一件法兰并导出。无需密钥。')
        data,result=cad.build(spec)
        with zipfile.ZipFile(io.BytesIO(data))as z:
            check(z.testzip() is None and 'flange_plate.py' in z.namelist(),'交付文件不完整')
            step=z.read('flange_plate.step')
            check(step.startswith(b'ISO-10303-21') and b'END-ISO-10303-21' in step[-128:],'STEP 格式异常')
        m=result['measured']
        check(m['solids']==1 and len(m['holes'])==8 and abs(m['bore']-30)<0.05,'STEP 回读失败')
        print('通过。一个有效实体，外形尺寸（mm）',m['size'],'，中心孔与 8 个螺栓孔已核对。')
        print('仅检查本地构造、测量与导出。未调用模型。')
if __name__=='__main__':main()

