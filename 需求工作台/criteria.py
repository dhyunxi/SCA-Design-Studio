"""User-confirmed requirements and separate, advisory observations suggested by the model."""
import json,hashlib,math,re
import commitments
from copy import deepcopy
from collections import defaultdict

REV='regions-1.1'
KINDS={
 'ge':('不小于',['左式','右式']),
 'le':('不大于',['左式','右式']),
 'eq':('相等',['左式','右式']),
 'clear_box':('长方体净空',['X 最小','Y 最小','Z 最小','X 最大','Y 最大','Z 最大']),
 'keep_box':('长方体保留',['X 最小','Y 最小','Z 最小','X 最大','Y 最大','Z 最大']),
 'bore_span':('完整直孔段',['底心 X','底心 Y','底心 Z','直径','轴向长度']),
 'clear_cylinder':('圆柱净空',['底心 X','底心 Y','底心 Z','半径','轴向长度']),
 'keep_cylinder':('圆柱保留',['底心 X','底心 Y','底心 Z','半径','轴向长度']),
 'clear_ring':('圆环净空',['底心 X','底心 Y','底心 Z','内半径','外半径','轴向长度']),
 'keep_ring':('圆环保留',['底心 X','底心 Y','底心 Z','内半径','外半径','轴向长度']),
 'clear_arc':('弧形运动净空',['圆心 X','圆心 Y','底部 Z','轨迹半径','让位半径','高度','起始角 °','扫过角 °']),
 'keep_arc':('弧形区域保留',['圆心 X','圆心 Y','底部 Z','轨迹半径','截面半径','高度','起始角 °','扫过角 °'])}
REL={'eq','le','ge'}
def identity(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def normalized(one):
    if not isinstance(one,dict):raise ValueError('需要一条具体验收要求。')
    k=one.get('kind')
    if k not in KINDS:raise ValueError('无法识别验收方式。')
    title=one.get('label','');branch=one.get('option','');axis=one.get('axis','Z');v=one.get('values')
    if not all(type(x)==str for x in (title,branch,axis)) or not title.strip() or len(title)>120 or len(branch)>32:
        raise ValueError('请填写核对项名称。备选组名称最多 32 字。')
    if axis not in ('X','Y','Z'):raise ValueError('轴线应为 X、Y 或 Z。')
    if not isinstance(v,list) or len(v)!=len(KINDS[k][1]) or any(type(n)!=str or len(n)>220 or not n.strip() for n in v):
        raise ValueError('「'+title+'」需要填写 '+str(len(KINDS[k][1]))+' 个数值或公式。')
    return dict(label=title.strip(),kind=k,axis=axis if k.endswith(('ring','cylinder','span')) else 'Z',
                values=[s.strip() for s in v],option=branch.strip())
def clean(items):
    if not isinstance(items,list) or len(items)>40:raise ValueError('一次可设置至多 40 条核对项。')
    output=[normalized(a) for a in items]
    if len({identity(a) for a in output})<len(output):raise ValueError('有重复的核对项。')
    return output
def basis(d,rules):
    return identity(dict(revision=REV,parameters=d['parameters'],features=d['features'],checks=d['checks'],
             targets=rules.get('targets',[]),suggested=d.get('probes',[]),
             **({k:d[k] for k in ('joinery','interface_policy') if k in d}),
             **({'fit_checks':d['fit_checks']} if d.get('fit_checks') else {}),
             **({'part_tests':d['part_tests']} if d.get('part_tests') else {}),
             **({'components':d['components'],'retained':d.get('retained',[]),'base_parts':d.get('base_parts')} if d.get('components') else {}),
             **({'obligations':rules['obligations']} if rules.get('obligations') else {})))
def numbers(rule,params):
    from geometry import parse,numeric
    values=[];used=set()
    for expr in rule['values']:
        _,keys,x=parse(expr,set(params),params)
        if abs(numeric(x))>1e8:raise ValueError('计算的尺寸超出可核对范围。')
        used.update(keys);values.append(x)
    return values,sorted(used)
def result(rule,params,body=None,profile=None):
    try:
        rule=normalized(rule);k=rule['kind']
        nums,uses=numbers(rule,params)
        values=dict(label=rule['label'],kind=k,option=rule['option'],resolved=nums,parameters=uses)
        if k in REL:
            a,b=nums;delta=a-b
            ok={'le':delta<=1e-8,'ge':delta>=-1e-8,'eq':abs(delta)<=1e-8}[k]
            note=f'{a:g} '+dict(eq='=',le='≤',ge='≥')[k]+f' {b:g}'
            return dict(**values,state='pass' if ok else 'fail',message=note+('' if ok else ' 不成立'))
        if body is None:return dict(**values,state='pending',message='等待实体回读')
        if k=='bore_span':
            import bores
            ok,data=bores.check(profile or bores.inspect(body),rule['axis'],nums)
        else:
            import solidproof
            ok,data=solidproof.measure_region(body,k,rule['axis'],nums)
            if k=='clear_cylinder' and profile:
                import bores
                gap=bores.radial_clearance(dict(**values,axis=rule['axis'],state='pass' if ok else 'fail'),profile)
                if gap:
                    data['fit']=gap
                    data['message']+=' · '+gap['text']
        return dict(**values,axis=rule['axis'],state='pass' if ok else 'fail',**data)
    except Exception as exc:
        label=rule.get('label') if isinstance(rule,dict) else None
        option=rule.get('option') if isinstance(rule,dict) else None
        return dict(label=label if isinstance(label,str) else '未识别的要求',state='unknown',
             option=option if isinstance(option,str) else '',message='未核实 · '+str(exc)[:200])
def together(rows):
    if any(z['state']=='fail' for z in rows):return 'fail'
    if any(z['state']=='unknown' for z in rows):return 'unknown'
    if any(z['state']=='pending' for z in rows):return 'pending'
    return 'pass'
def evaluate(targets,params,body=None,profile=None):
    if not targets:return dict(state='none',rows=[],options={},matched=[])
    if len(targets)>40:return dict(state='unknown',rows=[dict(label='核对项',state='unknown',message='超过 40 项，需拆分。')],options={},matched=[])
    rows=[result(r,params,body,profile) for r in targets]
    groups=defaultdict(list)
    for r in rows:groups[r['option']].append(r)
    common=together(groups.pop('',[]))
    options={k:together(records) for k,records in groups.items()}
    matched=[k for k,v in options.items() if v=='pass']
    best='pass' if not options or matched else next((v for v in ('pending','unknown','fail') if v in options.values()),'unknown')
    return dict(state=together([{'state':common},{'state':best}]),rows=rows,options=options,matched=matched)

def parameters(design):return {v['id']:v['value'] for v in design['parameters']}
def check_parts(design,bodies):
    """Test only the named stock in world coordinates. Installed hardware is intentionally separate."""
    import assembly_check
    params=parameters(design);rows=[]
    for item in design.get('part_tests',[]):
        ids=item['instances']
        if not ids or set(ids)-bodies.keys():raise ValueError('局部核对缺少对应的实物。')
        obj=bodies[ids[0]] if len(ids)==1 else assembly_check.together({i:bodies[i] for i in ids})
        row=result(item['test'],params,obj)
        if row['state']!='pass':
            exc=ValueError('单独检查「'+row['label']+'」时，'+row['message'][:150])
            exc.meta=dict(code='part_test',components=ids,test=item['test'],result=row)
            raise exc
        rows.append(dict(row,instances=ids))
    return rows

def required(design,rules,shape=None,profile=None,actual=None):
    group=evaluate(rules.get('targets',[]),parameters(design),shape,profile)
    extra=commitments.rows(design,rules,actual)
    if design.get('fit_checks'):
        import nominal
        extra=extra+nominal.inspect(design,shape)
    if extra:
        group['state']=together([group,*extra])
        group['rows']=extra+group['rows']
    return group
def precheck(design,rules):
    # A promise with no automatic test must block adoption, not the ability to inspect a candidate.
    known=[r for r in rules.get('obligations',[]) if r['op']!='unverified']
    cells=required(design,dict(rules,obligations=known))
    if cells['state'] in ('fail','unknown'):
        raise ValueError('当前组合未通过已确认的条件。'+explanation(cells))
    return cells

def explanation(set_):
    issues=[r['label']+' '+r['message'] for r in set_.get('rows',[]) if r['state'] in ('unknown','fail') and
            (not r.get('option') or not set_.get('matched'))]
    return '。'.join(issues[:4]) or '存在尚未核实的条件。'

def inspect(design,rules,shape,profile=None,actual=None):
    targets=rules.get('targets',[]);params=parameters(design)
    suggestions=[r for r in design.get('probes',[]) if r not in targets]
    out=dict(revision=REV,basis=basis(design,rules),required=required(design,rules,shape,profile,actual),
             suggested=evaluate(suggestions,params,shape,profile))
    notes=' '.join(str(t) for t in design.get('assumptions',[]))
    if re.search('过盈|弹性|回弹|夹持力|预紧|press.fit|elastic|deflection',notes,re.I):
        out['physical_limit']='这版依赖材料变形，实际夹持和回弹还需试装。'
    return out
def guard(entry):
    report=entry.get('report') or {};proof=report.get('criteria')
    if not proof:
        if any(entry.get('rules',{}).get(k) for k in ('targets','obligations')):raise ValueError('这版尚未检查当前要求，请重新核验。')
        return
    if proof['basis']!=basis(entry['design'],entry.get('rules',{})):
        raise ValueError('参数或验收条件有变化，请先重新核验。')
    if proof['required']['state'] not in ('none','pass'):
        raise ValueError('已确认的要求尚未通过。'+explanation(proof['required']))
    if report.get('pair',{}).get('ok') is not True:raise ValueError('需要核对设计包与 STEP。')
