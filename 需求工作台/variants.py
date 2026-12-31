"""Local design table. Enumeration is over the supplied specifications only."""
from copy import deepcopy
from itertools import product
import json,math
import criteria,geometry
from geometry import demand

def key(d):
    return criteria.identity(dict(fields=[(p['id'],p['unit']) for p in d['parameters']],features=d['features'],
        **({'components':d['components'],'retained':d.get('retained',[])} if d.get('components') else {})))
def decode(d,source):
    demand(isinstance(source,str) and len(source)<=18000,'请缩短规格表。')
    fields={p['id']:p for p in d['parameters']}
    rows=[];used=set();expanded=set()
    for line in source.splitlines():
        line=line.strip()
        if not line:continue
        chunks=[s.strip() for s in line.replace('，',',').replace('＝','=').split(',')]
        title=chunks[0]
        demand(title and len(title)<=42 and title not in used,'每行开头需要一个不重复的规格名。')
        used.add(title)
        changes={}
        for cell in chunks[1:]:
            label,mark,number=cell.partition('=')
            label=label.strip()
            names=[k for k,p in fields.items() if p['label']==label]
            k=label if label in fields else names[0] if len(names)==1 else None
            demand(mark and k is not None and k not in changes,'「'+title+'」请核对参数名和等号，不能重名。')
            try:
                values=[geometry.numeric(float(v)) for v in number.replace('｜','|').split('|')]
            except (ValueError,OverflowError) as exc:raise ValueError('「'+title+'」的 '+label+' 需要有效数值。') from exc
            changes[k]=list(dict.fromkeys(values))
        demand(changes,'规格名后请填写参数，例如 宽度=60。')
        size=math.prod(len(v) for v in changes.values())
        demand(len(rows)+size<=48,'展开后每张表最多试算 48 种组合，请减少选值。')
        for index,values in enumerate(product(*changes.values()),1):
            name=title if size==1 else title+' · '+str(index)
            demand(name not in expanded,'展开后的规格名有重复，请更换名称。')
            expanded.add(name)
            rows.append(dict(name=name,values=dict(zip(changes,values))))
    return rows

def inspect(design,source,locks,rules,check_locks):
    results=[]
    for row in decode(design,source):
        d=deepcopy(design)
        for item in d['parameters']:
            item['value']=row['values'].get(item['id'],item['value'])
        try:
            check_locks(d,locks,rules)
            graph={};_,checks=geometry.compile_design(d,graph)
            needs=criteria.precheck(d,rules)
            soft=criteria.evaluate(d.get('probes',[]),criteria.parameters(d))
            unused=[k for k in graph['unused'] if k in row['values']]
            note='参数未影响最终实体 · '+'、'.join(unused) if unused else ''
            if soft['state'] in ('fail','unknown'):note=(note+' '+criteria.explanation(soft)).strip()
            result=dict(ok=True,limits=needs['state'],dimensions={k:round(v,5) for k,v in checks.items() if k in 'xyz'},
                        note=note or '可送建模，仍需回读')
        except Exception as exc:result=dict(ok=False,note=str(exc)[:350])
        results.append({**row,**result})
    return dict(key=key(design),text=source,rows=results,viable=sum(x['ok'] for x in results))

def explain_failure(exc,stage):
    from execution import BuildFailure
    from capabilities import PreflightError
    stage=getattr(exc,'stage',stage)
    why=str(exc)
    kind=getattr(exc,'kind','')
    meta=getattr(exc,'meta',{}) or {}
    failure=getattr(exc,'failure',None)
    if isinstance(failure,dict) and failure.get('schema_version')==1 and not failure.get('model_repair_allowed'):
        category=failure.get('category')
        return dict(code='uncertain' if category=='validation' else 'runtime',name=failure['title'],
                    hint=failure['next_action'],retry='build' if category in ('timeout','execution') else 'inspect',
                    failure=failure)
    if meta.get('code')=='motion':
        return dict(code='geometry',name=meta['title'],part=meta.get('part'),
                    hint='请确认是绕轴转动还是沿直线移动。直线移动还需要行程。',retry='adjust')
    if getattr(exc,'code','') in ('output','requirement','unchanged'):
        code=exc.code
        name={'output':'模型文件还没准备好','requirement':'未满足已确认条件','unchanged':'未看到实际变化'}[code]
        return dict(code=code,name=name,hint=why[:270],retry='build' if code=='output' else 'adjust')
    if any(t in why for t in ('连接还没对上','圆榫','配合孔','止退位置','要求能转动','要求可以抽拉','转动 1°','与孔的中心线','没有找到相配','缺少配合结构','没有测到同轴','没有装到一起','的材料重叠','移动时会碰到')):
        return dict(code='geometry',name='零件没有配合好',hint='请检查接口位置和间隙。可以直接让助手调整这两件。',retry='adjust')
    if '尺寸公式的单位' in why or 'UnitValidationError' in why:
        return dict(code='geometry',name='尺寸公式的单位不一致',hint='需要修正公式里的长度、角度或比例。',retry='adjust')
    if kind=='ShapeConflict' or not kind and '表面发生自相交' in why:
        return dict(code='geometry',name='造型冲突',hint='先检查构造和尺寸。仅重新导出无法改变实体。',retry='adjust')
    if kind=='FeatureFailure':
        return dict(code='geometry',name='构造未完成',hint='检查未成功的建模步骤，先调整尺寸或构造。',retry='adjust')
    if kind=='UncertainGeometry' or '几何差值与体积变化不一致' in why:
        return dict(code='uncertain',name='几何核验没有得出结论',hint='先检查当前造型。暂时不能判断是原设计还是导出文件的问题。',retry='inspect')
    if kind in ('timeout','interrupted'):
        return dict(code='runtime',name='本机计算中断',hint='当前数据不足以判断造型有误，可以重启本次计算。',retry='build')
    if isinstance(exc,PreflightError):
        return dict(code='call',name='操作或参数类型',hint='先修正这一项操作的参数或输入类型。',retry='build')
    if '锁定' in why or '允许范围' in why or '已确认的条件' in why or '保护' in why:
        return dict(code='constraints',name='约束或保护条件冲突',hint='优先调整仍可变化的尺寸。此处只说明当前组合不可用。',retry='build')
    if stage=='modeling':
        return dict(code='model',name='模型请求未完成',hint='检查本机账号或连接。原版本仍保留。',retry='generate')
    if stage=='exporting' or kind=='GeometryMismatch':
        return dict(code='export',name='文件导出或版本不匹配',hint='优先从本次设计包重新导出，核对提案与文件。',retry='export')
    if stage=='checking':
        return dict(code='result',name='成品与目标不符',hint='检查目标、实际几何和需要保留的部位。',retry='inspect')
    if stage=='building':
        return dict(code='kernel',name='实体构造未完成',hint='检查相交、轮廓和薄壁，必要时调整构造方法。',retry='build')
    return dict(code='proposal',name='提案需要调整',hint='先核对参数、特征依赖和检查公式。',retry='build')
