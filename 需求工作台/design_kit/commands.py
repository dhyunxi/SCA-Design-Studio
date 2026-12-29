"""Commands for a CAD job. No shell. SCA runs in the same bounded worker as a preview."""
import ast, os, re, shlex, subprocess, sys
from copy import deepcopy
import geometry
from geometry import demand

HELP="""pwd | ls [prefix] | cat path [first-line count] | rg word [prefix] | diff | rules [id] | sca --version | sca check | sca run [parameter=value ...] | sca run scratch/file.sca | python scratch/file.py | python -c "print(2+3)".
Python 仅数值赋值与 print，直接使用参数名、min/max/abs 和 math.sqrt/sin/cos/radians 等，不 import。SCA 文件为逐行 name = scad.... 赋值，使用项目已有参数，最后一个赋值为单体。运行副本不交付。"""

def numeric_script(code,d,validate=False):
    """Reconstruct a bounded program from numerical statements only; no raw source reaches the interpreter."""
    names={}
    for row in d.get('parameters',[]):
        key=row['id'];geometry.valid_id(key,set(names));names[key]=geometry.numeric(row['value'])
    program=['import math']+[k+' = '+repr(v) for k,v in names.items()]
    demand(len(code)<=6000,'一次最多 6000 个字符。')
    ops=ast.parse(code).body
    demand(1<=len(ops)<=48,'一次最多 48 条数值语句。')
    for node in ops:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
            key=node.targets[0].id;geometry.valid_id(key,set())
            expr,_,num=geometry.parse(ast.unparse(node.value),set(names),names)
            names[key]=geometry.numeric(num)
            program.append(key+' = '+expr)
        else:
            demand(isinstance(node,ast.Expr) and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name)
                   and node.value.func.id=='print' and 1<=len(node.value.args)<=16 and not node.value.keywords,
                   '只允许运算赋值和打印数值，不能导入模块、调用系统或访问文件。')
            args=[]
            for item in node.value.args:
                expr,_,num=geometry.parse(ast.unparse(item),set(names),names)
                geometry.numeric(num);args.append(expr)
            program.append('print('+','.join(args)+')')
    return '\n'.join(program)

def run_numeric(desk,code,d,watch):
    script=numeric_script(code,d)
    env={k:v for k,v in os.environ.items() if k.upper() in {'SYSTEMROOT','WINDIR','TMP','TEMP'}}
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',script],cwd=desk.directory,env=env,
                 shell=False,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        watch(proc)
        try:
            try:out,err=proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill();proc.communicate()
                return dict(exit_code=124,error='数值计算超时。')
        finally:watch(None)
    result=dict(exit_code=proc.returncode,stdout=out.decode('utf8','replace')[:6000])
    if err:result['error']=err.decode('utf8','replace')[-440:]
    return result

def scratch(code,d):
    demand(len(code)<=16000,'请拆成较小的 SCA 试验。')
    trial=dict(title='临时核对',questions=[],components=[],features=[],parameters=deepcopy(d.get('parameters',[])),probes=[],checks=[])
    known={p['id'] for p in trial['parameters']}
    for st in ast.parse(code).body:
        demand(isinstance(st,ast.Assign) and len(st.targets)==1 and isinstance(st.targets[0],ast.Name),'只可用 SCA 特征赋值。')
        k=st.targets[0].id;geometry.valid_id(k,known)
        expr,_,_=geometry.parse(ast.unparse(st.value),known)
        trial['features'].append(dict(id=k,expr=expr,label=k));known.add(k)
    demand(1<=len(trial['features'])<=32,'单次临时试建最多 32 个特征。')
    geometry.compile_design(trial,_leaf=True)
    return trial

def execute(desk,args,d,rules,watch):
    from design_kit import rulebook
    import prebuild,criteria
    demand(sum(map(len,args))<=9000,'请缩短命令。')
    if len(args)>1:words=args
    elif args[0].strip().startswith('python -c '):
        script=args[0].strip()[10:].strip()
        if script and script[0] in ('"',"'") and script[-1]==script[0]:script=script[1:-1]
        words=['python','-c',script]
    else:words=shlex.split(args[0])
    demand(words,'请给出项目命令。')
    tool=words[0];args=words[1:]
    if tool in ('python','python3'):
        if args==['--version']:return dict(exit_code=0,stdout='Python '+sys.version.split()[0])
        if len(args)==2 and args[0]=='-c':return run_numeric(desk,args[1],d,watch)
        demand(len(args)==1 and args[0].endswith('.py'),'只能运行数值脚本。')
        return run_numeric(desk,desk.read(args[0]),d,watch)
    if tool=='help':return dict(exit_code=0,stdout=HELP)
    if tool=='pwd':return dict(exit_code=0,stdout='./')
    if tool=='diff':
        return dict(exit_code=0,stdout=desk.read('run/latest.diff')[:9000] if 'run/latest.diff' in desk.paths else '尚无已应用的修改。')
    lookup=dict(ls='list_files',dir='list_files',cat='read_file',type='read_file',rg='search_files',grep='search_files',rules='rules')
    if tool in lookup:
        result=desk.execute(dict(tool=lookup[tool],ids=args or (['all'] if tool=='rules' else [''])),d,rules,watch)
        result.pop('tool',None)
        if not result.get('error'):result.update(exit_code=0)
        return result
    demand(tool in ('sca','simplecad') and args,'不支持此命令。'+HELP)
    if args==['--version']:return dict(exit_code=0,stdout=geometry.SDK)
    demand(args[0] in ('run','check','build','measure'),'可用 sca check 或 sca run。')
    demand(getattr(desk,'trial_count',0)<6,'当前任务的命令试建次数已用尽，请提交修正。')
    desk.trial_count=getattr(desk,'trial_count',0)+1
    if len(args)==2 and args[1].startswith('scratch/') and args[1].endswith('.sca'):
        trial=scratch(desk.read(args[1]),d)
        name=trial['features'][-1]['id']
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory(prefix='sca_tool_') as tmp:
            import execution
            job=dict(path=tmp,rehearse=True,unit_bodies=[name],placements=[],reuse='none',design=trial,rules={})
            execution.runner.run(job,lambda x:None,watch)
            result=json.loads((Path(tmp)/'prebuild.json').read_bytes())
        return dict(exit_code=0 if result.get('ok') else 1,trial=result)
    demand(d.get('features') and d.get('checks'),'当前还没有整件构造。可先写 scratch/part.sca 再 sca run scratch/part.sca。')
    trial=deepcopy(d)
    for arg in args[1:]:
        if arg in ('src/design.json','src/features.sca','generated/model.py'):continue
        name,eq,value=arg.partition('=')
        part=next((q for q in trial['parameters'] if q['id']==name),None)
        demand(eq and part,'参数应为已有参数名=数值。')
        part['value']=geometry.numeric(float(value))
    if args[0]=='check':
        _,expected=geometry.compile_design(trial);criteria.precheck(trial,rules)
        return dict(exit_code=0,checks=expected,stdout='源码和参数语法通过，实体需另行试建。')
    result=prebuild.rehearse(trial,rules,watch,review_suggestions=True)
    from design_kit.local_work import serial
    if result.get('ok') and d.get('readouts'):
        result=dict(result,linked_dimensions=rulebook.linked(d,trial))
    record='run/command-trial-%02d.json'%desk.trial_count
    desk.store(record,serial(result))
    return dict(exit_code=0 if result.get('ok') else 1,report={k:result[k] for k in
       ('actual','ok','error','detail','wrong_extents','seconds','linked_dimensions') if k in result},record=record)
