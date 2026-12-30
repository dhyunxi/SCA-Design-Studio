"""Select short, grounded modeling advice. This module knows actions and interfaces, not products."""
import ast, re,math
from copy import deepcopy
from design_kit import handbook as book,linkbook,skill_navigation
from geometry import demand,OPS

CUES=[
 ('repair',r'卡住了|卡死|返修|重新设计|偏差|报错|干涉|失败|干不动|collis|interfer|jammed|repair'),
 ('reference',r'现有|已有|已经有|原件|保留|别改|不改|不要动|不许动|沿用|图纸|锁住|照图|existing|keep (?:the |my )?(?:old|previous|original)'),
 ('snap',r'卡扣|卡接|弹片|掰开|压入|按进|按回|卡在|卡住(?!了)|扣上|扣住|回弹|snaps?\b|snap.?(?:fit|in|on)|latch'),
 ('slide',r'抽(?!纸|象|奖|检|风|样|测|水)|推上|推入|(?<![防打])滑(?!腻|爽)|导轨|轨道|平移|侧拉|插槽|slid[ei]|draw out'),
 ('bearing',r'轴承|转动|旋转|能转|铰|滚动|能滚|转轴|绕.{0,6}轴|bearing|pivot|rotat|hinge|rolling'),
 ('service',r'更换|可换|换(?!成|为|算|行|肤|颜色)|单独|拆|取下|拿起|拿下|提起|取出|开合|拔|收起|可移|remov|detach|replac|tool.less'),
 ('locating',r'销|补偿|定位|同轴|对中|装入方向|datum|coaxial|alignment'),
 ('opening',r'排出|排水|充电|进线|过线|走线|沥水|流出|穿过|通风|让位|开口|出线|净空|贯穿|掀开|打开|clearance|opening|ventilation|drain|cable route'),
 ('thread',r'螺纹|攻丝|攻牙|拧入|螺孔|螺母|thread|tap drill'),
 ('hole',r'孔|螺钉|螺栓|螺丝|螺柱|bore|hole|bolt|screw'),
 ('mount',r'安装|固定在|贴[于在个到上]|背胶|胶粘|双面胶|挂|夹紧|粘贴|mount|clamp|adhesive'),
 ('assembly',r'装配|零件|两件|配套|支承|连接|一起做|组合|分件|分开|接起来|接上|assembl|separate|parts'),
 ('fit',r'配合|能够放|间隙|容纳|放进|留缝|放在|必须能|套上|适配|穿行|外径|内径|贴合|防止|放置|\bfit|diameter'),
 ('datum',r'中心线|基准|垂直|端面|齐平|轴线|perpendicular|flush'),
 ('array',r'均布|阵列|对称|同款|等距|重复|分布|孔距|一对|pattern|array'),
 ('stiffness',r'刚度|变形|受力|承托|支撑|支承|靠在|加强|承重|受压|加载|背靠|支架|reinforc|load.bearing'),
 ('process',r'制造|注塑|成型|铣削|打印|加工|拔模|钣金|公差|cnc|mould|injection|machin'),
 ('surface',r'曲面|轮廓|圆润|曲线|比例|造型|外观|外形|弧形|曲率|流线|波浪|loft|silhouette|appearance')]
FORM=re.compile(r'(?:只|仅)(?:想|要|看|做|改|关注|考虑|调整|调节|先看|想看|需|要看){0,3}[^，。；,;]{0,6}(?:轮廓|外观|外形|造型|比例)|(?:appearance|silhouette) only',re.I)
NEG=re.compile(r'不(?:需要|想|必|得|要|用|做|装|准|许|打算|能|开|加|再|可以|钻|打|是|考虑|允许|存在|适用|采用)|无(?:需|须)|不要|别(?:用|装|加|开|做|按|钻|打)|避免|取消|去掉|免打|免钻|\b(?:not|no|without|avoid|never)\b',re.I)
BOUND=re.compile(r'[。！？?，,；;\n]|但是|而是|但|改用|改成|改为|同时|(?:\s+)(?:but|instead)\s+',re.I)
def affirmative(text,token):
    prefix=BOUND.split(text[:token.start()])[-1]
    return not NEG.search(prefix[-24:])

def methods(text):
    for key,pattern in CUES:
        for hit in re.finditer(pattern,text,re.I):
            if key in ('reference','repair') or affirmative(text,hit):
                yield dict(tag=key,quote=hit.group())
                break

ROLE={
    'clearance':r'通孔|过孔|穿过|光孔|间隙孔|CLEARANCE|THROUGH HOLE',
    'tap':r'攻丝|攻牙|螺纹(?:底)?孔|拧入|TAP(?:PED)? (?:DRILL|HOLE)',
    'socket_head':r'ISO\s*4762(?!\d)|圆柱头',
    'washer':r'ISO\s*7089(?!\d)|垫圈',
    'countersunk':r'沉头螺|COUNTERSUNK',
    'hex_nut':r'六角螺母|HEX NUT',
}
LEVELS={
    'clearance':{'Normal':r'\bNORMAL\b|普通间隙|一般间隙','Close':r'\bCLOSE\b|紧间隙|小间隙','Loose':r'\bLOOSE\b|松间隙|大间隙'},
    'tap':{'Hard':r'\bHARD\b|硬材料','Soft':r'\bSOFT\b|软材料'}
}
def table_refs(text):
    # Associate designations to their own local clause. Do not combine an old value with a new purpose.
    msg=book.norm(text)
    items=list(book.THREAD.finditer(msg))
    refs=[]
    def add(role,key,quote,variant=''):
        row=book.grounded(msg,dict(role=role,key=key,variant=variant,quote=quote))
        if row not in refs:refs.append(row)
    if re.search(r'作废|旧版|改成|改为|换成|替换为|原为|不再|不要再|REPLACE.+WITH',msg):
        if items: add('unspecified',items[-1].group(),msg)
        return refs
    if len(items)>1:
        # "M4 和 M6，分别……" cannot be paired safely by distance alone.
        if re.search(r'分别|一个.+一个|对应关系|RESPECTIVELY',msg):return []
        for a,b in zip(items,items[1:]):
            if not re.search(r'[,;。；、]|以及|和|另|加|并|\bAND\b',msg[a.end():b.start()]):return []
    cuts=[0]
    for a,b in zip(items,items[1:]):
        sep=list(re.finditer(r'[,;。；、]|以及|和|另|加|并|\bAND\b',msg[a.end():b.start()]))
        cuts.append(a.end()+sep[-1].end())
    cuts.append(len(msg))
    for i,m in enumerate(items[:4]):
        clip=msg[cuts[i]:cuts[i+1]]
        key=m.group()
        if not affirmative(msg,m):continue
        roles=[role for role,pattern in ROLE.items() if any(affirmative(clip,hit) for hit in re.finditer(pattern,clip))]
        if not roles or 'tap' in roles and 'clearance' in roles:
            add('unspecified',key,clip);continue
        for role in roles:
            levels=[v for v,p in LEVELS.get(role,{}).items() if re.search(p,clip)]
            add(role,key,clip,levels[0] if len(levels)==1 else '')
    for clause in re.split(r'[。;；\n]',msg):
        if not re.search('轴承|BEARING',clause):continue
        if re.search(r'(?<!\w)\d{3,6}[-/][A-Z0-9]+',clause):continue
        sizes=list(re.finditer(r'(?<![A-Z0-9./-])\d{3,6}(?![A-Z0-9./-]|\s*(?:MM|毫米))',clause))
        if len(sizes)==1 and affirmative(clause,sizes[0]):add('bearing',sizes[0].group(),clause)
    return refs[:4]

# Counts describe the deliverable only when the user's verb and noun make that explicit.
# "Three pens"/"two screw holes"/an existing assembly do not specify an output count.
PART_COUNT=re.compile(
    r'(?:一共(?:只)?(?:需要|要|做|有)?|合计|总共(?:只)?(?:要|做|有)?|总计|恰好|正好|只要|只做|只画|仅做|交付|做成|画成|拆分成|分成|建成|输出)\s*'
    r'(?P<count>[1-9]\d?|[一二两三四五六七八九十])\s*(?:个|件)?\s*(?:彼此|相互|可拆卸的|可拆的|独立的?|分开的?)?'
    r'(?:零件|部件|独立件|整体件|一体件|实体)(?![库图集组盒槽包])|'
    r'(?:exactly|deliver|output)\s+(?P<number>[1-9]\d?)\s+(?:separate\s+|independent\s+)?(?:parts?|bodies|solids?)\b',re.I)
def inventory(context):
    previous=context.get('open_brief') or {}
    phrases=[context.get('request','')]
    if context.get('open_questions') and previous:phrases.extend([*reversed(previous.get('answers',[])),previous.get('request','')])
    for text in phrases:
        hits=[]
        for h in PART_COUNT.finditer(text):
            if not re.match(r'[\s，。；、！,.!;]|$',text[h.end():]):continue
            left=BOUND.split(text[:h.start()])[-1]
            right=BOUND.split(text[h.end():])[0]
            if not affirmative(text,h) or re.search(r'最多|至少|至多|可以|或许|如果|之前|本来|原来|目前|已有|原图|比如|例如|假如|原先|旧版',left):continue
            if re.match(r'\s*(?:左右|以上|以下|之内|以内|之一|是不是|吗|或|之[中间]|里|中|[？?])',text[h.end():]) or re.search(r'还是|或者|其余|其他|另外|除外',right):continue
            raw=h.group('count') or h.group('number')
            n=int(raw) if raw.isdigit() else '零一二三四五六七八九十'.index(raw.replace('两','二'))
            hits.append((n,h.group()))
        if hits:
            if len(hits)!=1 or re.search(r'还是|或者|至少|至多|最多|另(?:做|加|外)|再加|只画其中|其中只|的话|可行吗|好不好|行不行|[?？]',text):return
            return dict(count=hits[0][0],quote=hits[0][1])
        if re.search(r'改为|改成|算了|取消|不再|不用|不限制|改主意',text):return

def inventory_error(design,context):
    spec=context.get('part_requirement')
    if not spec or design.get('questions') or design.get('intent')=='diagnose':return ''
    n=len(design.get('components') or []) or int(bool(design.get('features')))
    if n!=spec['count']:
        return f"要求「{spec['quote']}」，提案中有 {n} 件。请核对要交付的独立实体。"
    return ''

def select(context):
    text=str(context.get('request') or '')
    former=context.get('pending') or context.get('confirmed') or context.get('proposal_before_question') or {}
    existing=former.get('components') or []
    tagged=list(methods(text))
    if context.get('build_issue') or context.get('repair_note'):
        tagged=[dict(tag='repair',quote=text[:42])]+[k for k in tagged if k['tag']!='repair']
    if not existing and linkbook.LOCAL.search(text):
        # Referencing a larger product for orientation does not request its motion.
        tagged=[a for a in tagged if a['tag'] not in ('slide','bearing') or a['quote'] not in ('抽','滑','转轴')]
    mode='existing' if existing else 'part'
    if not existing and FORM.search(text) and not re.search('取下|装上|分别|拆卸|留着|换掉|必须能|还要能',text):mode='form'
    refs=[] if mode=='form' else table_refs(text)
    # A short answer can finish one specification from the active question. Never mix projects
    # or infer a mapping when different unbound designations remain in the same brief.
    prior=(context.get('open_brief') or {}).get('request','')
    if (mode!='form' and not refs and prior and context.get('open_questions')
            and not book.threads(text) and len(book.threads(prior))==1
            and not re.search(r'改成|另一个|改为|换成|其他型号|原来',text)):
        bound=table_refs(prior+'。'+text)
        if any(r['state'] in ('choices','reference') for r in bound):refs=bound
    if not tagged and not refs and not existing and not context.get('build_issue') and not text.strip():return {}
    packet=book.prepare(text,dict(mode=mode,actions=tagged,keep=[],requests=[]))
    tags=packet['methods']
    guide=linkbook.select(context,mode)
    if guide.get('metric',{}).get('rows'):
        named={r['request'].split('-')[0] for r in guide['metric']['rows'] if 'clearance' in r}
        refs=[r for r in refs if r.get('state')!='review' or r.get('role') not in ('countersunk','hex_nut') or r.get('key','').split('-')[0] not in named]
    if (existing or guide.get('route')=='separate') and 'assembly' not in tags:tags=['assembly',*tags[:2]]
    return dict(mode=mode,navigation=skill_navigation.navigation(dict(context,workshop={'connections':guide})),**({'connections':guide} if guide else {}),skills=[dict(key=k,path='skills/methods/'+k+'.json',name=book.METHODS[k]['title'],
                use=book.METHODS[k]['use'],verify=book.METHODS[k]['check']) for k in tags],
                references=refs,policy='图纸和明确原话优先于表值。choices 是备选，未定的用途或螺距不可静默补值。review 或 unresolved 不提供尺寸。连接库 metric 为独立核对的粗牙方案，未指定螺距时仅作可改建议。' if refs else '')

def advice(kit):
    if not kit:return {}
    return dict(navigation=kit.get('navigation'),skills=[dict(id=m['key'],label=m['name'],sources=book.METHODS[m['key']]['source']) for m in kit['skills']],
                references=kit['references'],**({'connections':linkbook.record(kit['connections'])} if kit.get('connections') else {}))

HELP="""用户只说出完整产品时，先考虑常见的部件和连接方式。通常要装起来或有相对运动的产品主动分件，单一零件保持简单。主要实物不要融合成一块再添几件装饰。也不要把一件够用的简单物品复杂化。用户明确的范围优先。workshop.connections 是当前选到的连接手册。route=separate 须有互配组件，existing 沿用部件，single 只做整体，single_default 优先一件，open 按用途判断。常见意图可以先做可试调的版本，不要让用户来指定每个连接办法。
按物品的典型使用方式选一套完整的常见结构，范围没指定时把可撤销的取舍列为假设，先交付可用的版本。考虑使用者真正会操作和接触的位置。承托身体的产品要体现贴合的截面和边缘过渡；人体工学办公座具优先用可升降旋转、带移动底座、靠背和扶手的常见构型。夹持、收纳、旋转类同样要补齐实际使其工作的部件。明确指定固定、简易、单件、局部或先确认时优先遵循用户。尺寸调整不代替运动。需要滚动的轮子须有独立轮体和水平轴孔，不能把支架与轮子并成一体。承托物的升降必须使相关件随动，不能把升降柱从承托面顶出。外形尺寸从装好后最外侧的实际端点计算，等角分布的零件不能用节圆直径代替外包尺寸。写在总结中的运动须在装配中用独立接口和真实配合表达，模型不能出现只在文字中存在的部件。简短日常委托在 delivery=auto 时默认 next_step=build，方案讨论与指定先问的除外。
对于固定件，若 autofit=true，优先按「对接」规则让程序量每处空间并成对开孔、生成紧固件或榫槽。两件原始形状要在有面积的 X/Y/Z 正交平面正好相贴，互不穿入，contact 三个公式在这个接触片的内部正中，parent 就是它接触的实物。留实料，通常写 joint="对接 · 部位"。某处明确采用一种方式时，在它自己的 joint 内写「对接 · 通栓 M6」「对接 · 沉头 M4」「对接 · 方榫」等。不要把一处型号推广到全机。每处可按用户要求写明 1 至 4 颗，如「对接 · 两颗 M6 螺栓」。给出其他孔阵或指定精确孔位时自行按要求构造。程序会添加紧固件和配套孔，勿在提案中重复画。明确限制总件数时优先用零件自身的榫槽。紧固件库仅支持 M3/4/5/6/8/10 粗牙，螺纹为简化包络。checks 默认只写外廓尺寸，不能凭空估内圆柱数或并集体积。不要用整块 keep_box 填死连接面，配合孔要留位置。自行做的转轴、滑轨、销、插槽等须有真实互配结构，勿写「对接」。叙述保持简短，不承诺锁紧效果。
当作一个可实际装入、能工作且改尺寸仍有关联的产品来设计。先想清楚用途涉及的独立物件、接触处、不得有材料的地方、实际安装和取出顺序。落实到共享尺寸以及真正的孔、槽、台肩、导向或配合特征。让实物有支承、必要间隙、能接近的开口。给卡合设计留进入斜面、收口和变形空间。别靠相切、悬空或穿插维持结构。仅看外观的委托不额外开孔或分件。不要为炫技添加无用零件。不承诺强度、手感或寿命。
试放已知尺寸的实物时，在 probes 中用明确的最终工作位置和完整标称尺寸验净空。圆杆用 clear_cylinder，半径为真实直径的一半，矩形物品用 clear_box，圆环用 clear_ring。不得缩小检具换取通过。卡合允许在入口暂时让位，就位后的容纳空间另验。用户明确要求预紧或过盈时注明变形假设。
允许单件和装配。使用功能要求决定分件。用户要可分开的多个实物时同一提案全部交付，无需逐件追问。配合对象如环境、被放入的物件不计入交付，除非用户也要建它。先在脑中定一个坐标系，按接触边界对齐。尽量采用成熟简单的机械做法。
- 单件 components=[]，最后一个 features 就是交付实体。多件在同一 features 列表里依次定义各件。components 数组写 2 到 24 个实例。每项 id=稳定英文标识，label=独立实物中文名，body=该件最终实体的特征 id；同款可共用 body。工具、孔、虚拟参照绝不列入 components。每个特征必须被某个交付件用到。同一件内部做并集、差集，独立件之间永不做并集。
- 每件 position 是把该 body 从原坐标平移到安装位置的 [X,Y,Z] 三个算式字符串。已经按装好位置画的用 ["0","0","0"]。parent 填所连接的前一个部件 id，根件第一项 parent=""。contact 是接口的公共世界坐标 [X,Y,Z] 三个算式字符串，选承托面、配合中心或基准，根件 []。joint 写一句装在哪里，靠什么支承或限位。固定附件随活动件一起走时，以活动件为 parent，axis=fixed，joint 写明「随动」。独立轴销、挡块不写随动。方向按世界坐标。根件、固定连接：axis="fixed",travel="0",rotation_axis="none"。直线移动/取出：axis 填有向 X/Y/Z 或 -X/-Y/-Z，travel 为正的行程表达式，rotation_axis="none"，完全取出要足够长。绕轴旋转：axis="fixed",travel="0",rotation_axis 填 X/Y/Z，contact 在实际转轴中心线上；子件和父件必须有共轴的轴和孔，留真实径向间隙及足够的嵌入长度，并且允许转动。旋转与滑动是不同连接，需要同时实现时拆成两个接口。功能中明确要升降（required 包含 lift）时，必须有沿 Z 或 -Z 的正行程、实际导向结构和随动组。只改高度参数无法验证运动。可用一体在基座上的中空导筒配滑柱，外筒和柱之间留正间隙，抬升后仍有导向重合。既要升降又要旋转时，滑柱接基座，转动件接滑柱，上部附件在 joint 中标记随动。轴与轮不要相切，轮体开轴孔，叉架或支座要有伸入孔内的轴。倾斜面贴平面只接触一条边时，补安装耳、托座或真实的插接结构。移动时验证随动件无穿插。贴合面允许接触。独立实物避免悬空和体积干涉。checks 写装好后所有件的总包围尺寸，至少一个确定的轴。算不准的轴不要乱填。
- 修改已有件沿用实例 id。component_scope 是用户从已测装配点选的范围，存在时只能改 target 对应零件，必须保留原清单和全部 id，keep 中所有原件连同位置、取出动作保持不变。若需要配套件跟着变就先问。retained 写用户明确不可改动的旧实物的实例 id，没要求时 []。变动范围在共享定义内的一件，要为它单独派生实体或独立尺寸。配合量应随驱动量计算，保留原件时使用原件的尺寸反推新件，不要因一个共用变量误改原件。
- 可用以下简写减少坐标换算错误，作为独立的特征表达式，程序会翻译为 SCA。box(x0,y0,z0,x1,y1,z1) 是从较小角点到较大对角点的长方体，六个标量，各轴严格递增。rod(x,y,z,diameter,height) 是从底心沿 +Z 的圆柱，传直径。cut(base,tool1,...) 为减，join(a,b,...) 为并，只合并相接连通块，hole 工具要确实碰到实体；move(s,dx,dy,dz) 平移。与底面中心写法的 scad.make_box_rsolid、接收半径的 scad.make_cylinder_rsolid 区分。算术中无需重复定义派生变量，表达式里只用参数和已经生成的特征。优先使用简单的算式，命名唯一。不要把乘号省略。只列可测的关键 probes，和附加尺寸建议分开。"""
SHORTCUTS={'box','rod','cut','join','move'}
def expand(expression):
    """Translate only the known shortcuts, including nested calls. geometry.parse validates the result."""
    node=ast.parse(expression.strip(),mode='eval').body
    demand(len(expression)<=3200 and sum(1 for _ in ast.walk(node))<=500,'请拆分过长的操作。')
    class Expand(ast.NodeTransformer):
        def visit_Call(self,root):
            self.generic_visit(root)
            if not isinstance(root.func,ast.Name):return root
            if root.func.id in SHORTCUTS:return shortcut(root)
            if root.func.id in OPS:
                root.func=ast.Attribute(value=ast.Name(id='scad',ctx=ast.Load()),attr=root.func.id,ctx=ast.Load())
            return root
    result=Expand().visit(node)
    return ast.unparse(result)

def shortcut(root):
    name=root.func.id
    a=['('+ast.unparse(x)+')' for x in root.args]
    count={'box':6,'rod':5,'move':4}
    demand(not root.keywords and (len(a)==count[name] if name in count else len(a)>=2),
           name+' 的参数个数不正确。')
    if name=='box':
        x,y,z,r,b,t=a
        raw=f'scad.make_box_rsolid({r}-{x},{b}-{y},{t}-{z},(({x}+{r})/2,({y}+{b})/2,{z}))'
    elif name=='rod':
        x,y,z,d,h=a
        raw=f'scad.make_cylinder_rsolid({d}/2,{h},({x},{y},{z}))'
    elif name=='move':
        item,x,y,z=a
        raw=f'scad.translate_shape({item},({x},{y},{z}))'
    else:raw='scad.'+('cut_rsolid' if name=='cut' else 'union_rsolid')+'('+','.join(a)+')'
    demand(len(raw)<=3200,'请拆分过长的操作。')
    return ast.parse(raw,mode='eval').body

def normalize(d):
    if d.get('questions') or d.get('intent')=='diagnose':return d
    for f in d.get('features',[]):
        instruction=f['expr'].strip()
        if any(token in SHORTCUTS or token in OPS for token in re.findall(r'(?<![.\w])([a-zA-Z]\w*)\s*\(',instruction)):
            try:f['expr']=expand(instruction)
            except (ValueError,SyntaxError,TypeError):pass
    if not d.get('components'):d.pop('components',None)
    if not d.get('retained'):d.pop('retained',None)
    return d
