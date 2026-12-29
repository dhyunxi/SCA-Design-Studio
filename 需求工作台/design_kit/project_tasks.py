"""A short, model-driven work loop for explicitly requested file work.
A successful tool reply is evidence, a filename is not. No free-form shell.
"""
from pathlib import PurePosixPath
import re,shlex
from geometry import demand
from design_kit import local_work

def requested(desk,request):
    names=[k for k in desk.external if k[5:].casefold() in request.casefold()]
    if re.search(r'工作区|目录|参考资料',request):
        for name in local_work.named(request):
            if local_work.usable(name) and not any(k[5:].casefold()==name.casefold() for k in names) and not re.search('写出|保存|生成文件|创建|新建',request):
                raise ValueError('没有在本地工作区找到《'+name+'》。把文件放进「参考资料」，或直接拖入对话。')
    if not names and len(desk.external)==1 and re.search('工作区.{0,8}(?:资料|图纸|文档|文件|说明)|参考资料[里中]',request):
        names=list(desk.external)
    tasks=[]
    if re.search(r'(?i)(?:使用|请用|执行|运行|写|跑|用).{0,16}python|python.{0,16}(?:核对|算|脚本|运行)|脚本.{0,8}(?:跑|运行|计算)|(?:跑|运行).{0,8}脚本',request) and not re.search(r'(?i)(?:不用|无需|不必|不要|别).{0,6}(?:python|脚本)',request):
        tasks.append('python')
        if re.search('保存|写出|留下|存下|生成脚本|脚本文件',request):tasks.append('script')
    for match in re.finditer(r'(?i)(?:运行|执行|帮我跑|请跑|用一下|跑一下|再跑|试试).{0,16}?sca\s+(check|run|--version)',request):
        if not re.search('不用|无需|不必|不要|别',request[max(0,match.start()-6):match.start()]):tasks.append('sca '+match[1].lower())
    if not tasks and re.search('(?:请|帮我)?(?:列出|搜索|找一下|看看|查找|打开|读一下|读一读|读取).{0,16}(?:工作区|项目目录|项目文件|源码|建模代码|规则清单|返修手册)',request):
        tasks.append('inspect')
    return names,tasks

def words(action):
    args=action['ids']
    try:return shlex.split(args[0]) if len(args)==1 else args
    except ValueError:return []

def prepare(ctx,watch,invoke,trace,calls,now):
    desk=getattr(watch,'desk',None)
    if not desk or getattr(watch,'prepared_local',False):return
    watch.prepared_local=True
    names,tasks=requested(desk,ctx['request'])
    if not names and not tasks:return
    import milestones
    demand(len(names)<=6,'一次可读取六份指定资料。')
    view=getattr(watch,'partial',{}) or {}
    from design_kit import rulebook
    linked=rulebook.linked(view)
    rules=ctx.get('protections') or {}
    need=set(tasks);unread=set(names);history=[];docs={};outputs=[]
    for n in range(4):
        if unread:
            milestones.publish(watch,'scope','正在读取工作区里的'+ '、'.join('《'+k[5:]+'》' for k in sorted(unread))+'。')
        elif tasks and not history:
            milestones.publish(watch,'scope','正在检查本地项目文件和可运行的命令。')
        data=dict(task='project_work',request=ctx['request'],workspace=desk.index(),
            unread=sorted(unread),required=sorted(need),previous=history,
            context={k:ctx[k] for k in ('locked','open_brief','document','decisions') if ctx.get(k)})
        if linked:data['linked_dimensions']=linked
        reply,meta=invoke(data,None,watch)
        calls.append(dict(meta,at=now(),task='project_work'))
        actions=reply.get('work') or []
        if not 1<=len(actions)<=4:
            history.append(dict(error='仅提交还缺少的 1 至 4 个操作，不能用回复文本代替运行。'))
            continue
        for action in actions:
            tool=action['tool'];args=action['ids']
            cmd=words(action) if tool=='command' else []
            read=(args or [''])[0] if tool=='read_file' else cmd[1] if len(cmd)>1 and cmd[0] in ('cat','type') else ''
            if tool=='command' and cmd and cmd[0] in ('python','python3','sca'):
                note=('正在检查建模代码和参数。' if cmd[1:2]==['check'] else '正在核对 SimpleCAD 版本。' if cmd[1:2]==['--version'] else '正在用 SimpleCAD 试建。')
                milestones.publish(watch,'scope','正在用 Python 核对计算结果。' if cmd[0]!='sca' else note)
            result=desk.execute(action,view,rules,watch)
            history.append(dict(action=action,result=result))
            if result.get('error') or result.get('exit_code',0)!=0:continue
            if tool in ('list_files','read_file','search_files','rules','project') or cmd and cmd[0] in ('ls','dir','cat','type','rg','grep','rules','diff'):need.discard('inspect')
            if read and local_work.relative(read) in desk.external:
                name=local_work.relative(read)
                if name in names or not names:
                    txt=result.get('stdout','')
                    if txt:
                        docs[(name,result.get('first',1))]=txt
                        unread.discard(name)
            if cmd and cmd[0] in ('python','python3','sca') and (cmd[1:]!=['--version'] or cmd[0]=='sca'):
                if cmd[0]=='sca':need.discard(' '.join(cmd[:2]))
                elif not unread:
                    need.discard('python')
                    if len(cmd)==2 and cmd[1].startswith('scratch/') and cmd[1].endswith('.py'):need.discard('script')
                outputs.append(dict(command=' '.join(cmd)[:200],result=result))
        if not unread and not need:break
    desk.store('run/work.json',local_work.serial(history))
    trace['project_work']=dict(operations=len(history),files=sorted(set(k for k,_ in docs)),remaining=sorted(need|unread))
    if unread or need:
        reason=next((q['result']['error'] for q in reversed(history) if q.get('result',{}).get('error')),'')
        raise ValueError('还没完成'+('读取'+ '、'.join(k[5:] for k in sorted(unread)) if unread else '指定的本地操作')+'。'+reason[:155])
    if docs:
        evidence='\n\n'.join(f'【{key[5:]} · 从第 {first} 行起】\n{s}' for (key,first),s in sorted(docs.items()))
        demand(len(ctx.get('document',''))+len(evidence)<=40000,'所读资料超过四万字，请指明需要的章节。')
        ctx['document']=(ctx.get('document','')+'\n\n'+evidence).strip()
        ctx['has_reference']=True
        turn=getattr(watch,'local_turn',None)
        if turn is not None:turn['document']=ctx['document']
        desk.store('inputs/workspace-reference.txt',evidence)
        milestones.publish(watch,'scope','已读取'+ '、'.join('《'+f[5:]+'》' for f in trace['project_work']['files'])+'，会保留这次使用的原文。')
    # Propagate what was executed in this turn. Keep the reference text in document only.
    visible=[];room=13500
    for row in history:
        action=row.get('action',{});args=action.get('ids') or []
        if not args:continue
        code=words(action) if action.get('tool')=='command' else []
        if code and code[0] in ('sca','python','python3'):continue
        res=row['result']
        detail={k:v for k,v in res.items() if k!='tool'}
        if action.get('tool') in ('write_file','edit_file'):args=args[:1]
        if (args[0].startswith('refs/') or code and len(code)>=2 and code[1].startswith('refs/')) and docs:
            detail=dict(source='本轮 document 附原文')
        size=len(local_work.serial(detail))
        if size>room:detail=dict(source='内容较长，按目录重新分段读取')
        else:room-=size
        visible.append(dict(tool=action.get('tool'),ids=args,result=detail))
    ctx['local_results']=dict(source='本轮刚执行',commands=outputs,operations=visible)
    for result in outputs[-2:]:
        cmd=result['command'];data=result['result']
        if cmd.startswith('sca check'):
            message='建模代码和参数检查通过。'
        elif cmd.startswith('sca run'):
            message='试建通过，这次检查没有改动原模型。'
        elif cmd.startswith('sca --version'):
            message='已核对 SimpleCAD 版本。'
        else:
            printed=data.get('stdout','').strip()
            message=('计算结果为 '+printed+'。') if printed and len(printed)<24 and '\n' not in printed else '计算脚本已运行，正在核对结果。'
        milestones.publish(watch,'scope',message)
    return history
