"""Version-local SCA troubleshooting. Only named public manual sections are retrievable."""
from pathlib import Path
from functools import lru_cache
from importlib.util import find_spec
from importlib.metadata import version
import re

# Key -> SCA chapter, heading and a diagnosis prompt. "check" is guidance, never an answer.
TOPICS={
    'boolean':('failure-and-repair','Boolean failure','先测两个操作数相交体积、最短距和各轴范围，分辨工具落空、相切和切断基体。'),
    'union':('failure-and-repair','Union returns multiple bodies','检查构成单件的实体能否接成一个有效实体。独立装配件不能用并集消失。'),
    'cut':('failure-and-repair','Missing feature','测基体、刀具和切后体积，核对孔槽开口方向、贯穿或留底。'),
    'edge':('failure-and-repair','Fillet/chamfer failure','按目标位置复查选中的边和局部空间。保留指定半径，必要时换操作顺序。'),
    'selector':('geometric-validation','Selection evidence gate','先看候选边数量和位置，改用与设计基准关联的条件，不能猜序号。'),
    'loft':('failure-and-repair','Loft/sweep/complex-surface failure','检查相邻截面、顺序、闭合和方向。必要时分段构造。'),
    'extent':('failure-and-repair','Wrong scale or bounding box','对照各件的世界包围盒和参数，找出决定总尺寸的那一侧。先分清原要求和提案自定的计算式。'),
    'assembly':('failure-and-repair','Assembly solve failure','核对父子关系、连接基准和可动方向。修正来源，不能用手移结果掩盖装配错误。'),
    'motion':('assembly-positioning','When a check fails','测实际运动件、父件和阻挡件，检查轴孔、导向、行程及随动件。不能为通过而缩短原行程。'),
    'position':('assembly-positioning','Positioning validation checklist','先换算到世界坐标，再核对端面、同轴、配合和相邻件。'),
    'order':('feature-ordering','Recommended first-pass order','先把必要结构做实，再处理局部过渡。'),
    'tool':('feature-ordering','Boolean tool geometry','通孔工具越过两端，盲孔保留底面。'),
    'verify':('geometric-validation','Spec-driven measurement','测量实际几何，保留用户给的基准、单位和容差。'),
    'compare':('failure-and-repair','Reconstruction comparison failure','先隔离建模、重建和回读的差异，不因导出问题重写造型。'),
    'wire':('../docs/api/make_face_from_wire_rface','Description','逐一比较相邻边的终点与起点，最后一边应回到第一边的起点。检查实际端点差值和共面性。'),
    'debug':('failure-and-repair','The loop','找到最早失败的步骤，修上游原因，执行并重测下游。'),
}
@lru_cache(maxsize=1)
def sources():
    spec=find_spec('simplecadapi')
    roots=[]
    if spec and spec.origin:
        roots.append(Path(spec.origin).parent/'skill'/'resources'/'docs'/'skill')
    roots.append(Path(__file__).resolve().parents[2]/'SimpleCADAPI'/'docs'/'skill')
    return [r/'references'/'discipline' for r in roots]

@lru_cache(maxsize=32)
def section(key):
    chapter,heading,_=TOPICS[key]
    for base in sources():
        p=base/(chapter+'.md')
        if not p.is_file():continue
        text=p.read_text(encoding='utf-8-sig')
        for item in re.split(r'(?m)^#{2,4} +',text)[1:]:
            title,_,body=item.partition('\n')
            if title.strip().casefold().startswith(heading.casefold()) and body.strip():
                return title.strip(),re.sub(r'\s+',' ',body.strip())
    return heading,''

def read(key,size=640):
    if key not in TOPICS:return dict(available=list(TOPICS))
    chapter,_,guide=TOPICS[key];heading,body=section(key)
    result=dict(topic=key,source=chapter+'.md#'+heading,sdk=version('simplecadapi'),check=guide)
    if body:
        excerpt=body[:size]
        if len(body)>size:
            cut=excerpt.rfind('. ')
            excerpt=excerpt[:cut+1] if cut>size//3 else excerpt.rsplit(' ',1)[0]+'…'
        result['excerpt']=excerpt
    return result

def prevention(ctx):
    """A short, relevant instruction per request; no network and no manual dump."""
    if ctx.get('mode')=='diagnose' or ctx.get('goal') in ('ideas','reference','answer','plan'):return []
    brief=ctx.get('open_brief') or {}
    words=' '.join([str(brief.get('request','')),str(ctx.get('request','')),*map(str,brief.get('answers',[]))])
    skills=(ctx.get('workshop') or {}).get('skills',[])
    join=any(x.get('key')=='assembly' for x in skills)
    keys=[]
    if re.search('滑动|转动|旋转|升降|翻折|开合|铰|旋钮|摇|折叠|滚|翻转|抽拉|可调|pivot|hinge|slide',words,re.I):keys.append('motion')
    elif join:keys.append('position')
    if re.search('开孔|槽|盲孔|通孔|穿过|镂空|内腔|开口|挖空|切除',words):keys.append('tool')
    if re.search('倒角|圆角|倒圆|圆润',words):keys.append('edge')
    if re.search('截面|曲面|放样|扫掠',words):keys.append('loft')
    if not keys:keys=['order']
    return [read(k,280) for k in keys[:2]]

def classify(report,d):
    meta=report.get('detail') or {}
    if meta.get('method')=='hardware':return 'assembly'
    if meta.get('code')=='part_test':
        kind=(meta.get('test') or {}).get('kind','')
        return 'cut' if kind.startswith(('clear_','bore')) else 'verify'
    if '超时' in report.get('error',''):
        expr=' '.join(str(f.get('expr','')) for f in d.get('features',[]))
        if re.search(r'loft_|sweep_',expr):return 'loft'
        if re.search(r'fillet_|chamfer_',expr):return 'edge'
    if meta.get('code')=='missing_feature':return 'cut'
    if report.get('feature_mismatch'):
        kinds={r.get('kind') for r in report['feature_mismatch']}
        if any(str(k).startswith('clear_') or k=='bore_span' for k in kinds):return 'cut'
        return 'verify'
    feat=meta.get('feature','')
    source=next((f['expr'] for f in d.get('features',[]) if f['id']==feat),'')
    code=str(meta.get('code',''))
    if 'wire' in source or 'wire is not closed' in str(meta.get('kernel','')):return 'wire'
    reason=' '.join(map(str,[code,report.get('kind',''),report.get('error',''),source]))
    for key,pattern in (
        ('cut','切除未触及|开孔|孔壁|贯穿'),('motion','motion|轴线|行程|转轴|旋转|转动|被挡|卡住|随动|blocked|导向'),
        ('position','collision|detached|穿插|重合|重叠|分离|连接|配合|安装|干涉|错位|间隙|偏心'),
        ('edge','fillet|chamfer|倒角|倒圆'),('selector','exactly|selector|匹配.*边|选边'),
        ('cut','cut_rsolid|切除|开孔|孔壁|贯穿'),('union','union_rsolid|并集|separated'),
        ('loft','loft|sweep|扫掠|放样'),('extent','外形|量纲|units|包围|长宽高|单位'),
        ('compare','STEP|导出|重建|回读'),('boolean','布尔|boolean|相切'),('assembly','装配|约束|组件|部件|parent')):
        if re.search(pattern,reason,re.I):return key
    return 'debug'
