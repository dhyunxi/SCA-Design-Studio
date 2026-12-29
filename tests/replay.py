"""Re-execute a two-turn historical job locally. No account, API call or stored session."""
import json,sys,os,time,tempfile
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[1]
EXAMPLE=ROOT/'examples/打孔模板'
sys.path.insert(0,str(ROOT/'需求工作台'))

def require(ok,why):
    if not ok:raise RuntimeError(why)

def main():
    turns=json.loads((EXAMPLE/'固定回复.json').read_bytes())
    with tempfile.TemporaryDirectory(prefix='sca-replay-')as tmp:
        os.environ.update(SCA_API_HOME=tmp,SCA_PROJECTS_DIR=str(Path(tmp)/'designs'))
        os.chdir(tmp)
        import workflow as wf,execution,model_api,provider_settings,conversations
        from design_kit import local_work
        profile=SimpleNamespace(model='local-playback',name='固定回复',check_media=lambda images:None)
        provider_settings.selected=lambda revision=None:profile
        def disabled(*aa,**kw):raise RuntimeError('离线回放禁止发送请求')
        model_api.Request.send=disabled
        def reply(data,image=None,watch=None):
            require(queue and data['request']==turn['instruction'],'请求与预录任务不再匹配。请查看本轮流程变化。')
            frame=queue.pop(0)
            require(data.get('task')==frame['task'],'阶段已改变，请核对工具或流程。')
            return deepcopy(frame['response']),dict(model=profile.model,transport='playback',seconds=0)
        model_api.infer=reply
        project=wf.new()
        base,_=local_work.home_for(conversations.read_index(),project.s['id'])
        local_work.write(base,'参考资料/底板尺寸.txt',(EXAMPLE/'底板尺寸.txt').read_bytes())
        print('固定历史回复，实际执行工具和 CAD。无需密钥。')
        try:
            for turn in turns:
                queue=list(turn['replies'])
                print(turn['instruction'])
                project.action(dict(op='generate',text=turn['instruction'],mode='revise',revision=project.s['revision'],delivery='auto'))
                start=time.monotonic()
                while project.s['stage'] in wf.ACTIVE:
                    require(time.monotonic()-start<380,'试建超时')
                    time.sleep(0.15)
                s=project.s
                require(s['stage']=='preview' and not queue,s.get('error') or s['stage'])
                result=wf.current(s)
                wf.verify_files(project.dir/result['build'],result)
                rp=result['report']
                require(rp['valid'] and rp['pair']['ok'] and result['receipt']['step'],'没有得到通过复测的 STEP')
                runs=rp['bores']['runs']
                require(sorted(q['point'][0] for q in runs)==turn['centres'],'四孔坐标变化')
                require(all(q['point'][1]==27 and q['ends']=='open_both' and q['segments'][0]['diameter']==6 for q in runs),'孔径、方向或贯穿性改变')
                require(abs(rp['actual']['x']-turn['centres'][-1]-16)<.01,'端距改变')
                print('板长',rp['actual']['x'],'mm，四孔 X 坐标',turn['centres'],'mm')
            print('回放通过。验证了文件读取、脚本复用和改长后孔位，不评价模型自主设计。')
        finally:
            execution.runner.close()
            wf.foresight.runner.close()
            os.chdir(ROOT)
if __name__=='__main__':main()

