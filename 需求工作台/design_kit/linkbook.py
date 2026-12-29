"""A small, local, read-only catalogue. Only the application can name a card or a check.
A process restart picks up versioned edits. No CAD code or file paths come from a model.
"""
from functools import lru_cache
from pathlib import Path
import hashlib,json,re
from . import fasteners
ROOT=Path(__file__).parent/'connections'
INDEX=json.loads((ROOT/'index.json').read_bytes())
CARDS={row['id']:row for row in INDEX['cards'] if row['status']=='active'}
PATTERNS={k:re.compile(row['pattern'],re.I) for k,row in CARDS.items()}
ONE=re.compile(r'一体(?:成[型形]|式|打印|件|结构|实体)|(?:做|画|设计|建|给我|要|用)(?:一?[个件块])?(?:简单|小巧|普通|完整|轻便|紧凑|小|大|的){0,5}一体(?!机|化)|做成一体|连成一体|一整[件块体]|整体件|只(?:要|做|画)(?:一个|一件)?(?:零件|实体|整体|单件)|只用一[件块]|(?:不|无|免)(?:需要|要|用|需|想|必)?(?:分件|分体|装配|拼装|拆分)|单[个一](?:实体|零件)|\b(?:one[ -]piece|monolithic|single (?:solid|part))\b',re.I)
LOCAL=re.compile(r'(?:只(?!有)|单独|仅)(?:需要|想|要)?(?:做|设计|建|画|出|给我)?[^。，,；;]{0,16}(?:扶手|支脚|椅脚|椅腿|支撑板|靠背|背板|面板|侧板|座面|坐面|椅面|把手|导轨|抽屉面|支架|配件|桌腿|桌板|滑轨|门板|销|轴|内盒|外壳|单件)|(?:用[于来]|配|装在|放在|挂在|适配|放到|安装在).{0,10}(?:桌|椅|柜|架).{0,12}(?:支架|挂钩|挂架|托盘|手机架|扣|走线|挡板|杯架|盒|垫)|(?:椅|凳|柜|桌|抽屉|滑盖|滚轮|转轴)(?:子)?(?:的)?(?:扶手|椅腿|脚垫|坐垫|靠背|面板|腿|垫|脚|套|把手|拉手|拉环|面板|导轨|铰链|门板|搁板)|(?:滑轮|滚轮|旋转|折叠)(?:的)?(?:轴|支架|部件|销|底座)单件')
LOCKED=re.compile(r'(?:不|禁|别|免|无)(?:允许|可|准|要|能|用|许|止)?(?:再|另外|额外)?(?:新增|添加|增加|新开|改动|新|加|开|打|钻|做|加装|使用)?(?:任何|新的|额外的)?(?:孔|洞|榫|销|槽|连接件|紧固件)|保留原(?:有)?孔|照图|照着图|原样复制|不得修改|胶粘|焊接|焊死|粘合|双面胶|背胶|磁吸|粘接|粘住|粘贴|no holes',re.I)
PART_ONLY=re.compile(r'^(?:的)?(?:座背|靠背|座面|背板|坐面|外壳|扶手|底座|支架|框架|面板|托板)')
SINGLE_NEG=re.compile(r'(?:不|无|免)(?:需要|要|用|需|想|必)?(?:分件|分体|装配|拼装|拆分)')
GLIDE=re.compile(r'滑盖|推拉|抽拉|抽出|滑动|升降滑轨|滑移|沿.+轨道|带抽屉|sliding|slide out',re.I)
PIVOT=re.compile(r'铰链|折叠|折起来|转轴|翻盖|合页|(?:能|可以|可|绕).{0,5}(?:转|折)|hinge|foldable|pivot',re.I)
LIFT=re.compile(r'可(?:以)?(?:旋转|转动)?(?:和|并|及|、)?升降|升降(?:机构|行程|立柱|套筒|滑台|装置|平台|导轨)|上下(?:滑动|伸缩|移动)|(?:lift|rise) mechanism|telescoping column',re.I)
MOTION={'glide','pivot','adjust'}
GROUPS={'frame','case'}|MOTION
@lru_cache(maxsize=None)
def read(key):
    row=CARDS[key]
    if not re.fullmatch('[a-z]+',key):raise ValueError('连接方法编号无效。')
    blob=(ROOT/(key+'.json')).read_bytes()
    entry=json.loads(blob)
    if entry['id']!=key or entry['version']!=row['version'] or any(s not in INDEX['sources'] for s in row['refs']):
        raise ValueError('连接知识的版本或出处与索引不一致。')
    return entry,hashlib.sha256(blob).hexdigest()[:16]
def receipt(key):
    row=CARDS[key]
    return dict(id=key,name=row['name'],revision=row['version'],digest=read(key)[1],sources=row['refs'])
def record(guide):
    if not guide:return {}
    return dict(revision=INDEX['revision'],route=guide['route'],cards=[receipt(row['id']) for row in guide['cards']],
        **({'metric':guide['metric']} if guide.get('metric') else {}))
def select(ctx,mode):
    from design_brief import affirmative
    if mode=='form' or ctx.get('mode')=='diagnose':return {}
    text=str(ctx.get('request') or '')
    opened=ctx.get('open_brief') or {}
    current='。'.join(q for q in [opened.get('request'),*opened.get('answers',[]),text] if q)
    old=next((c for k in ('pending','proposal_before_question','confirmed') if (c:=ctx.get(k)) and c.get('features')), {})
    existing=old.get('components') or []
    count=(ctx.get('part_requirement') or {}).get('count')
    def keys(phrase):
        # Negating an accessory does not negate the main object that follows it.
        def wanted(k,m):
            return affirmative(phrase,m) or (k in {'frame','case'} and re.search(r'的[^，。；,;的]{0,9}$',phrase[:m.start()]))
        return [k for k,p in PATTERNS.items() if any(wanted(k,m) for m in p.finditer(phrase))]
    tags=keys(current)
    lift=any(affirmative(current,m) for m in LIFT.finditer(current))
    if re.search(r'不(?:需要|用|要|必).{0,6}升降|(?:取消|去掉)升降|只(?:需|用|做).{0,6}(?:调参|调高度|高度参数)',text):
        lift=False
    elif 'lift' in (ctx.get('measured') or {}).get('required_motion',[]):lift=True
    if lift and 'glide' not in tags:tags.insert(0,'glide')
    if 'hardware' in CARDS and fasteners.gauges(current) and 'hardware' not in tags:tags.append('hardware')
    prior_motion=set((ctx.get('measured') or {}).get('required_motion',[])).intersection({'glide','pivot'})
    if existing:
        for k in sorted(prior_motion):
            if k not in CARDS or re.search('改成固定|改为固定|改成一体|改成一个整体|不动了|(?:去掉|取消|不要|不用|无需|不需要|别).{0,5}(?:移动|抽|推拉|滑|转|折|铰|翻|动)',current):
                prior_motion.discard(k);continue
            if k not in tags:tags.append(k)
    latch='snap' in tags and bool(re.search('带.{0,4}卡扣|扣合|有.{0,4}卡扣|卡扣.{0,6}(?:盖|盒|箱|套|壳|装配)|snap.on',current,re.I))
    active=bool(MOTION.intersection(tags)) or latch
    narrow=bool(LOCAL.search(current) or re.search(r'(?:一根|单根|一个|做根|做个|只做)(?:[小大短长的圆]*)(?:转轴|铰链销|销轴|滑轨|滚轮轴)(?:$|[，,。；;])',current))
    def whole(m):
        return not (PART_ONLY.match(current[m.end():]) and set(tags)&{'frame','case'} and not narrow)
    one=bool(count==1 or (not count and any(affirmative(current,m) and whole(m) for m in ONE.finditer(current))))
    if not count and any(affirmative(current,m) for m in SINGLE_NEG.finditer(current)):one=True
    multi='hardware' in tags and bool(re.search(r'装配|组装|固定到|装在|连接到|固定在|装到|接合|紧固|连接两|两[块片件].{0,24}(?:螺栓|螺钉|螺丝|铆接|连接|拧紧|固定)|bolt.+together',current,re.I))
    simple='simple' in tags and not active and not multi
    prior=keys(old.get('title','')) if old else []
    if existing and not one:
        route='existing'
    elif one:
        route='single'
    elif count and count>1:
        route='separate'
    elif multi or ('hardware' in tags and len(fasteners.gauges(current))>1 and re.search('左.{0,28}右|前.{0,28}后|支[座脚架]|立柱|部件|配件',current) and
            re.search('螺栓|螺钉|螺母|螺丝|铆接',current) and not re.search('过孔|只开|只钻|[开钻]孔|沉孔',current)):route='separate'
    elif not narrow and (active or (set(tags)&GROUPS and not simple) or
                 (old and set(prior)&{'frame','case'} and 'mate' in tags)):
        route='separate'
    elif simple and not existing and 'mate' not in tags:
        route='single_default'
    else:route='open'
    if route in ('single','single_default'):
        ids=['simple'] if 'simple' in CARDS else []
    else:
        relevant=[k for k in tags if k in ('glide','pivot','adjust','fit','snap','rest') and not (narrow and k in MOTION and not existing)]
        if route in ('separate','existing') and not narrow:
            relevant.extend(k for k in tags+prior if k in ('frame','case'))
        ids=list(dict.fromkeys(relevant))[:2]
        if (route in ('separate','existing') or 'mate' in tags) and 'mate' in CARDS and 'mate' not in ids:
            ids.append('mate')
    if 'hardware' in tags:
        ids=['hardware',*ids[:1]]+(['mate'] if 'mate' in ids[1:] else [])
        if route=='open' and 'mate' not in ids and fasteners.intents(current) and not re.search('只开|只钻|只打|仅开|沉孔|通孔|底孔|过孔',current):
            ids.append('mate')
    if not ids and route=='open':return {}
    guard=bool(LOCKED.search(current) or ctx.get('component_scope') or
               ctx.get('preserve_holes') or (ctx.get('protections') or {}).get('holes'))
    required=[] if narrow or route not in ('separate','existing') else [k for k,p in (('glide',GLIDE),('pivot',PIVOT))
        if k in tags and any(affirmative(current,m) for m in p.finditer(current))]
    if latch and not narrow and route in ('separate','existing'):required.append('snap')
    if lift and not narrow and route in ('separate','existing'):required.append('lift')
    if route=='existing':required=sorted(set(required)|prior_motion)
    return dict(route=route,required=required,autofit=not guard and 'mate' in ids and route not in ('single','single_default'),
                **({'metric':fasteners.guide(current)} if 'hardware' in tags else {}),
                cards=[dict(id=k,name=CARDS[k]['name'],use=read(k)[0]['build']) for k in ids])
def mismatch(d,ctx):
    if d.get('questions') or d.get('intent')=='diagnose' or ctx.get('mode')=='diagnose':return ''
    book=ctx.get('workshop',{}).get('connections',{})
    route=book.get('route')
    parts=d.get('components') or []
    if route=='single' and parts:return '用户指定一体件，请在同一实体内完成。'
    if route=='separate' and not parts:
        return '这件产品有需要相互配合的主要部件。请独立定义各自的实体与 components，主要件之间需要相配的几何。勿将整机并作一块。'
    if route=='existing' and not parts:
        return '原设计是装配，请保留独立组件和接口。'
    return ''
def attach(d,ctx):
    if not d.get('components'):return
    from design_brief import affirmative
    guide=ctx.get('workshop',{}).get('connections',{})
    raw=ctx.get('request','')
    document=ctx.get('document','') or ''
    no_auto=bool(LOCKED.search(raw+'。'+document+'。'+str((ctx.get('open_brief') or {}).get('request',''))) or ctx.get('component_scope') or
        ctx.get('preserve_holes') or (ctx.get('protections') or {}).get('holes') or d.get('retained'))
    ids=[c['id'] for c in guide.get('cards',[])]
    allows_surface=any(affirmative(raw,m) for m in re.finditer('胶粘|焊接|焊死|粘合|双面胶|背胶|磁吸|粘接|粘住|粘贴',raw))
    opened=ctx.get('open_brief') or {}
    current='。'.join(s for s in [opened.get('request'),*opened.get('answers',[]),raw] if s)
    request=fasteners.requested(current)
    previous=(ctx.get('measured') or {}).get('joint_preferences',{})
    if previous.get('locked') and not re.search('可以开孔|允许开孔|允许加|允许新增|取消保护|准许开孔|解除保护',current):
        no_auto=True
    if previous and not request and not re.search('去掉|换成|不要|改用|拆掉|重新选择',current):
        request=previous.get('selection',{})
    if guide.get('route')=='existing' and not request and previous.get('integral'):request['integral']=True
    # Keep previous preferences only when the user is changing an unrelated dimension.
    uniform=bool(re.search('统一|全部|所有|都[用采改选]|每处|一律|全用',current))
    if not uniform and len(d['components'])>2:request.pop('count',None)
    if not uniform and len(d['components'])>2 and re.search(r'其中|仅.{0,12}(?:用|换)|其[他余]|一处|分别|另[一个]|这[个处]',current):
        request={k:v for k,v in request.items() if k in ('integral','one_side')}
    manual=[r for r in previous.get('manual',[]) if isinstance(r,dict) and r.get('kind') in (*fasteners.HARDWARE,'pegs','key','auto')]
    # An explicit new joint request takes precedence over a retained local choice.
    if fasteners.requested(raw) and (uniform or len(d['components'])==2):manual=[]
    motion_required=set(guide.get('required',[]))
    promised='。'.join(str(z) for z in d.get('requirements',[]))+'。'+str(d.get('summary',''))
    # If a new proposal promises lifting, it must actually have a guided, positive stroke.
    for hit in re.finditer(LIFT.pattern+r'|(?:一起|共同|整体|能够|可以|带动|可|同步|支持|独立|能)升降|升降(?:时|柱|转柱|旋转|调节)',promised,re.I):
        if affirmative(promised,hit) and not re.search('暂不|预留|计划|后续|不含|仅示意|可选',promised[max(0,hit.start()-10):hit.start()]):
            motion_required.add('lift')
    for hit in re.finditer(r'(?:可|能够|可以|一起|同步|独立|允许|支持)(?:自由)?(?:转动|转向|旋转|翻开|翻转)|绕.{1,9}(?:旋转|转动|翻转|翻开)',promised):
        if affirmative(promised,hit) and not re.search('暂不|预留|计划|后续|不含|仅示意|可选|不模拟',promised[max(0,hit.start()-10):hit.start()]):
            motion_required.add('pivot')
    d['interface_policy']=dict(version=INDEX['revision'],methods=ids,manual=manual,
        selection=request,uniform=uniform,exact_parts=bool((ctx.get('part_requirement') or {}).get('count') or previous.get('exact_parts') and not re.search('增加|加上|加一|再加|拆分|取消件数',current)),
        locked=bool(LOCKED.search(current) or (previous.get('locked') and no_auto)),
        required=sorted(motion_required),
        auto=not no_auto and guide.get('autofit',True),
        explicit_surface=allows_surface)
    from . import mounting
    import motion_contract
    rolling=motion_contract.rolling_parts(d,current)
    if rolling:d['interface_policy']['rolling_parts']=rolling
    if mounting.applicable(current) or previous.get('external_support') and not re.search('不再|取消|去掉|免打孔',current):
        d['interface_policy']['external_support']=True
def repair(report):
    detail=report.get('detail') or {}
    key=detail.get('method') or {'collision':'mate','blocked':'glide','detached':'mate'}.get(detail.get('code'))
    if detail.get('code')=='units':return '改正量纲不匹配的原公式，保持设计尺寸与联动。长度之比须和长度相乘再与长度相加。'
    return read(key)[0]['repair'] if key in CARDS else ''
