"""Runtime CAD rule index. Every topic names an enforcement point and a recovery path.
Rules summarize the running edition. They never grant a model permission to change a check.
"""
from copy import deepcopy
import ast, math, re

MAX_PARAMS=80
MAX_FEATURES=96
MAX_PARTS=24
EXPR=3200
SPAN=720
NODES=500
TOL=.05
MAX_REPAIRS=5
MAX_CALLS=16
REV="2.2"
# title, owner, test, correction, evidence to collect
TOPICS={
 'intent':('原始要求和修改范围','workflow.check_locks / criteria.required / outcome.verify_targets',
           '锁定、图纸、已确认决定、指明的尺寸与关系、未授权修改的部件都保留。局部尺寸和整机尺寸分开。',
           '只修改本轮许可的内容。硬条件确实互斥才请用户选择。','按原单位、部位、基准和容差实测，复查未改项。'),
 'syntax':('允许的表达式','geometry.parse / capabilities.examine',
           f'特征表达式最多 {EXPR} 字符、{NODES} 个语法节点。只用已定义 ID 与开放签名，幂只支持 2、3。禁止导入、任意函数或脚本。',
           'max(a,b) 和 min(a,b) 不加 math。三角函数用 math.sin(math.radians(angle))。关键字参数按签名填写。','重跑原表达式并检查正值、方向和类型。'),
 'limits':('规模与结构','geometry.compile_design / assembly.layout',
           f'最多 {MAX_PARAMS} 参数、{MAX_FEATURES} 特征、{MAX_PARTS} 装配实例，ID 以英文字母开头，最多 56 位。尺寸单位 mm，角度为度。',
           '重复件共用 body，先定义再引用。单件 components 为空。只设一个根，父件在前，位置和接触点是世界坐标。','编译每个实际使用的实体。'),
 'extent':('整件外形与局部标称','prebuild.native / estimates / commitments',
           f'外形是当前姿态各实例世界坐标最大值减最小值，误差限 {TOL:g} mm。派生估算每轴最多 {SPAN} 字符。板宽、节圆和轴距不能直接当总宽。',
           '先查最外端和安放位置。程序会尝试按几何推导估计值。只可修标为可重估的方向，不照抄实测常数。','复核原稿和独立变参，检查轴向和两端是否换件。'),
 'driver':('驱动关系与参数联动','repair_checks / assembly.dimension_roles',
           '接口两端共享同一基准。改结构后不能使原控制量失效。试调范围只是建议，组合试验须先分清哪些尺寸独立。',
           '先修负责的表达式。重复定义同一距离时，保留一个独立驱动。仅未确认且已不参与构造的旧建议量可显式给出由现有量推导的关系。不能用乘零或抵消项。','重放新旧尺寸、联动、曾失败的值，并单独检查改过的驱动。'),
 'joint':('安装与连接','assembly_check.fit / design_kit.linkfit',
           '贴面不能替代承力连接。独立件保留，接合处不得重叠或悬空。自动连接只用平整真实接触面，不能重复加孔。',
           '对照装配稿和布局稿。固定件可留出对接面；转动件需要能插入的同轴轴、孔及正间隙。','查 fit、placement、接触范围和实际插入深度。'),
 'motion':('运动、支撑与碰撞','motion_contract / assembly_check.fit',
           '直线和旋转用独立接口。方向、既有转轴和行程不能取消或缩短，移动件要带动其子件，检查运动行程中的干涉。',
           '先确认谁动谁固定，根基准不移动。核对坐标正负、安装面、插入和全程间隙。','重测初态、终点和中间姿态，复查其他运动。'),
 'cut':('孔、槽和切除','design_kit.cut_checks / criteria.check_parts',
        '必须真正去除材料。通孔贯穿，盲孔留底，原要求中的孔数、位置和孔壁不变。',
        '重放切前实体与刀具的交叠。装配后被轴占据的孔在所属零件上用局部检查。','原零件实测孔和深度，再装配验证。'),
 'edit':('允许的补丁','prebuild.apply_patch / context_pack.check_patch',
         '保留部件 ID、交付 body、父件、原检查项和运动。局部上下文只改已读取对象。受保护参数不能写。',
         '同一次 patch 可改相关构造、位置、无约束建议值和联动估算。需扩大范围时先读完整设计。','先试建工作副本。失败不覆盖已核验版本。'),
 'hardware':('紧固件选型和安装条件','joint_plan.locate / linkfit.audit',
             '核对规格的来源和可用零件数、接触面、厚度、孔边、装入方向。自动连接必须实际切孔或形成榫槽。不能以平贴替代。',
             '先读 issue.detail.hardware_fit 的实测原因。自拟双面紧固件若无背面通道，可改用单面内六角螺钉、沉头螺钉，或固定对接交由装配器按实测选型。指定要求只允许改支座等许可构造。',
             '核对孔、净空、原运动、转轴及整机尺寸；改同构件要一致。'),
 'delivery':('交付与停止','outcome.check / workflow.produce_verified',
             '代码生成、试装、文件导出和回读是不同状态。直到原检查、装配和 STEP 回读通过才交付。',
             '同一原因两次未改善先查新证据或换关联构造。不得删要求或改测量器。','校验正式文件、可用预览和需要保留的功能。')
}

def card(key):
    if key not in TOPICS:return dict(available=list(TOPICS))
    name,owner,test,fix,verify=TOPICS[key]
    result=dict(id=key,title=name,verified_by=owner,rule=test,repair=fix,retest=verify)
    if key=='syntax':
        import geometry
        result.update(functions=sorted(geometry.FUN),math=['math.'+x for x in sorted(geometry.MATH|{'pi'})],ql=sorted(geometry.QL))
    return result

def digest(stage):
    keys=['intent','driver','extent']
    if stage!='blueprint':keys+=['syntax','joint','cut']
    return dict(revision=REV,mandatory='原要求、锁定、部件测试、保留项、安装关系和运动。参考与试值不自动变硬要求。',
                limits=TOPICS['limits'][2],focus=[TOPICS[k][2] for k in keys[1:]],
                lookup='rules '+','.join(TOPICS))

def active(d):
    import assembly
    _,refs=assembly.dimension_roles(d)
    return set(assembly.parameters(d))-refs

def manifest(d,ctx,rules,observed,eligible,remaining):
    import geometry
    policy=d.get('interface_policy') or {}
    issue=observed.get('detail') or {}
    code=issue.get('code')
    important=['intent','edit','syntax']
    if observed.get('wrong_extents'):important+=['extent']
    if code in ('missing_feature','part_test') or observed.get('warnings'):important+=['cut']
    if d.get('components'):important+=['joint','motion']
    if issue.get('method')=='hardware':important+=['hardware']
    important+=['driver','delivery']
    protected={p['id'] for p in d.get('parameters',[]) if p.get('origin')!='suggested'}
    protected.update(ctx.get('locked') or {})
    protected.update(re.findall(r'\b[A-Za-z]\w*',str([rules,ctx.get('decisions'),ctx.get('edit_targets'),d.get('limits'),d.get('fit_checks')])) )
    ids={p['id'] for p in d.get('parameters',[])}
    matrix=[dict(metric=c['metric'],source='初稿预测，可重算' if c['metric'] in eligible else '保持原检查',
                 target=c['target']) for c in d.get('checks',[])]
    limits=dict(features=MAX_FEATURES,parameters=MAX_PARAMS,parts=MAX_PARTS,expr=EXPR,span=SPAN,nodes=NODES,
                extent_tolerance_mm=TOL,repair_requests=MAX_REPAIRS,turn_requests=MAX_CALLS)
    return dict(revision=REV,topics=list(TOPICS),limits=limits,active=[TOPICS[k][2] for k in important],
        authoritative=['request/open_brief','locked','protections','decisions','design.requirements','design.part_tests','design.fit_checks','design.interface_policy'],
        frozen=sorted(protected&ids),suggestions=sorted(ids-protected),axes=matrix,retained=d.get('retained',[]),
        protected_motion=policy.get('required',[]),exact_parts=bool(policy.get('exact_parts') or policy.get('locked')),
        controls=observed.get('control') or {},functions=sorted(geometry.FUN),math=sorted(geometry.MATH),
        readouts=d.get('readouts',[]),remaining=remaining,
        checks=dict(parameters='src/parameters.json',goals='inputs/requirements.json',design='src/design.json',
                    enforce='inputs/checks.json',dimensions='inputs/dimensions.json',compiled='generated/model.py',test='run/check.json'))

def eligibility(d,ctx,rules):
    """Allow only the initial estimated envelope. A digit from a previous brief stays protected."""
    from design_kit import estimates
    axes={c['metric']:{} for c in d.get('checks',[]) if c['metric'] in 'xyz' and len(c['metric'])==1}
    if not axes:return []
    if ctx.get('edit_targets'):return []
    try:return estimates.eligible(d,ctx,rules,{'wrong_extents':axes})
    except (ValueError,KeyError,TypeError,ArithmeticError,SyntaxError):return []

def linked(d,trial=None):
    """Include the exact datum and input values before asking the model to calculate a derived quantity."""
    if not d.get('readouts'):return []
    from . import repair_checks
    records=repair_checks.readings(d)
    values={p['id']:p['value'] for p in d['parameters']}
    after={q['id']:q['value'] for q in repair_checks.readings(trial)} if trial is not None else {}
    rows=[]
    for q in records:
        row={key:q[key] for key in ('id','label','unit','target','value') if key in q}
        if trial is None:
            row['inputs']={key:values[key] for key in q.get('depends',[]) if key in values}
        else:
            row['trial']=after[q['id']]
        rows.append(row)
    return rows

def dimensions(d,ctx,contract,report):
    """Keep the evidence for each number separate from the permission to change it."""
    from . import repair_checks
    import assembly
    def tokens(item):
        return set(re.findall(r'\b[A-Za-z]\w*',str(item)))
    try:
        rows,unused=assembly.dimension_roles(d)
    except (TypeError,ValueError,KeyError,ArithmeticError,IndexError,SyntaxError):
        rows,unused=[],None
    params=[]
    for p in d.get('parameters',[]):
        k=p['id']
        role='unresolved' if unused is None else ('reference' if k in unused else 'driver')
        q={name:p[name] for name in ('id','label','unit','value','origin','evidence','trial_range','area') if p.get(name) not in (None,'')}
        q.update(role=role,locked=k in (ctx.get('locked') or {}),protected=k in contract['frozen'],
                 affected_bodies=[row['id'] for row in rows if k in row['geometry_inputs']],
                 placements=[row['id'] for row in d.get('components',[]) if k in tokens(row.get('position'))],
                 datums_or_motion=[row['id'] for row in d.get('components',[]) if k in tokens((row.get('contact'),row.get('travel')))],
                 checks=[c['metric'] for c in d.get('checks',[]) if k in tokens(c.get('target'))])
        params.append(q)
    metrics=[]
    for q in contract['axes']:
        key=q['metric']
        metrics.append(dict(**q,applies_to='整件，当前装配姿态' if key in 'xyz' else '整件',
                    unit='mm' if key in 'xyz' else 'mm³' if key=='volume' else '个',
                    measured=(report.get('actual') or {}).get(key),drivers=sorted(tokens(q['target'])&{p['id'] for p in params})))
    return dict(readouts=repair_checks.readings(d) if d.get('readouts') else [],parameters=params,metrics=metrics,
        note='作用范围来自当前构造的引用关系，不代表已实测。用户的上限、下限、锁定和原条件另见 inputs/checks.json。')

def joint_scope(d,part,ctx,rules):
    """Hardware in the draft is not necessarily an instruction from the user."""
    from . import fasteners as fs
    policy=d.get('interface_policy') or {}
    component=next((c for c in d.get('components',[]) if c['id']==part),{})
    requested=fs.requested(component.get('joint',''))
    manual=next((v for v in policy.get('manual',[]) if v.get('a')==part and v.get('b')==component.get('parent')),None)
    opened=ctx.get('open_brief') or {}
    evidence=[opened.get('request'),opened.get('answers'),ctx.get('request'),ctx.get('document'),ctx.get('decisions'),
              ctx.get('edit_targets'),ctx.get('attachments'),ctx.get('locked'),rules,d.get('part_tests'),d.get('fit_checks')]
    text='。'.join(str(z) for z in evidence if z)
    specified=bool(fs.intents(text) or fs.gauges(text) or fs.requested(text) or
                   re.search(r'紧固件|连接方式|[螺铆][钉栓丝母]|连接件|免钉|免打孔|保持原[有来]?连接',text))
    if policy.get('locked') or part in d.get('retained',[]) or d.get('manual_override'):why='用户锁定或沿用的构造'
    elif manual:why='用户对这个接头的选择'
    elif policy.get('selection') or specified:why='原始要求或测试中涉及紧固件，保护原规格'
    elif (ctx.get('measured') or {}).get('joint_preferences') or ctx.get('attachments'):why='已有连接或附图，需要保留规格'
    else:why=''
    return dict(id=part,origin=why or '本次方案自选',can_reselect=not why,proposed=requested,
                mandatory=manual or policy.get('selection') or {})

def permitted_values(d,ctx,rules):
    return set(manifest(d,ctx,rules,{},[],0)['suggestions'])
