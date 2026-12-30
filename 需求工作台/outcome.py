"""The request defines the deliverable. A model response is one input, never evidence of delivery."""
import math
import re
import struct

SHAPES=('model','modify','trial')
MAKE=re.compile(r'(?:帮我|给我|我想|我要|我需要|请|麻烦|能否|可以|试着|尝试|直接|继续|先|再|现在|开始|立刻|接着|顺便|并|然后|^)[，, ]*(?:来|把|将|设计|做|制作|建|出个|生成|画|搭|复刻|还原|改|调|加|添|去掉|删|修|换|开|挖|扩大|放大|缩|重建|拉伸|验证并)|(?:我想要|需要|给我|来)(?:一[个件把张款套]|个)|(?:改成|改到|设为|换成|调成|调到|加上|加个|加一|增大到|移到|试一下|做出来|做一[个版]|建一[个版]|给我.{0,12}(?:模型|实体)|我要.{0,20}(?:模型|装配体))|^(?:build|make|create|model|add|modify|change|design|fix)\b',re.I)
QUERY=re.compile(r'^(?:请问|想问|问一下|你好|谢谢|你是谁|聊聊|讲讲|解释|说说|介绍|分析|诊断|告诉我|比较|评价|查一下|算一下|检查一下|测量|有没有|能否介绍|如何|怎么|为什么|什么|hi\b|hello\b|why\b|what\b|how\b)|[?？]|(?:是怎么|是什么|区别|为什么|有何|还有哪些|是多少|有多[高宽厚长大]|原理|怎么看|怎么样|如何|怎么做|是否|合适吗|对吗|可行吗|有什么建议)',re.I)
FOR_INFO=re.compile(r'(?:怎么|如何|为什么|能不能|能否|是否|问一下|请问|是不是|可不可以).{0,16}(?:建模|制作|设计|修改|调整|做到|实现|做出)|(?:先|只|不用改[，, ]*|帮我|请|给我)(?:帮我|给我)?(?:分析|解释|诊断|说说|讲讲|看看|检查|算一下|测量|讨论|建议|介绍|回答|比较)')
CHANGE=re.compile(r'改成|改到|改为|换成|设为|调到|调成|移到|调整|变成|换个|加(?:大|宽|厚|高|一|个|上|[0-9])|减小|缩小|增加|删|去掉|补上|切掉|开(?:孔|个|一)|倒角|修复|修好|修正|扩大|变[大长高小短宽窄厚薄]|修改|替换|(?:change|modify|remove|add|replace)\b',re.I)
RECHECK=re.compile(r'^(?:请|帮我|再|重新|直接|继续|就这样|就按这版|用当前(?:设计|方案)|[，, ])*(?:重建|核验|重新建模|试建|生成模型|出模型|继续建模|继续构建|建模|做出来)[。！!\s]*$')
IMAGE=re.compile(r'(?:给|来|出|画|生成|提供|看看|要|做|想看|设计|绘制|用|找|搜).{0,32}(?:参考图|概念图|草图|示意图|概念线稿|效果图|渲染图)|^(?:参考图|概念图|草图|示意图)[。！!\s]*$')
PHOTO=re.compile(r'(?:写实|实拍|照片|渲染图|逼真|摄影|联网|网上找|搜索|搜一|找一张|找张|效果图|检索|真实图片)')
TWO=re.compile(r'(?:两|二|2|多|几)[个张种幅套款份版]')
GEOM_GOAL=re.compile(r'按(?:照)?(?:这[个张份幅])?.{0,15}(?:参考图|草图|工程图|示意图).{0,20}(?:建模|做|建|复刻|生成|设计|还原|修改)|(?:用|参照|参考).{0,15}图.{0,18}(?:建模|模型|实体|建一个|做一个)')

def draw_then_model(text):
    if re.search(r'不要|先不|仅|不必|别|等我|确认|让我选|先问|如何|怎么',text):return False
    return bool(re.search(r'(?:画|出|生成|提供|给我|做).{0,36}(?:草图|示意图|概念图|参考图|线稿).{0,12}(?:然后|接着|再|并|之后).{0,18}(?:建模|模型|构建实体|制作实体|做出来)',text))

def image_request(text):
    if IMAGE.search(text) and re.search(r'(?:参考图|草图|概念图|示意图).{0,12}(?:等我|我确认|由我选择|先看看|先让我选)',text):return True
    material=re.sub(r'(?:先不|暂不|不要|不用|别|勿|无需)(?:做|生成)?(?:建模|实体|模型)','',text)
    return bool(IMAGE.search(text) and not GEOM_GOAL.search(material) and not draw_then_model(text)
                and not re.search(r'不要.{0,4}(?:画|生成)?(?:参考图|草图)|(?:如何|怎么).{0,10}(?:生成|画)|(?:画|生成).{0,14}(?:图).{0,10}(?:再|然后|并).{0,10}(?:建模|建一个|生成模型)',text))

def asks_only(text):
    if re.match(r'^(?:请问|想问|我想知道|怎么|怎样|如何|为什么|什么|讲讲|分析一下|解释一下|how |what |why )',text,re.I) and not re.search(r'[,，。；;].{0,8}(?:请|然后|帮我|再|直接|并)(?:做|建|修|改|加|画|生成)',text):return True
    if re.search(r'先.{0,10}(?:分析|检查|解释).{0,20}(?:然后|并|再).{0,8}(?:改|修|做|建|加)|帮我(?:做|建|画|改|加|设计|生成)',text):return False
    return bool(FOR_INFO.search(text) or (QUERY.search(text) and not MAKE.search(text)))

def goal(request,mode,delivery,a,*,ideas=False,repair=False,selected=False):
    if ideas:return 'reference' if image_request(request) else 'ideas'
    if mode=='diagnose':return 'answer'
    if delivery=='proposal':return 'proposal'
    if mode=='compare':return 'trial'
    if a and a.get('ask_id') and a.get('goal') in SHAPES and a.get('continue_after_answer'):
        return a['goal']
    if selected:return 'model'
    if a and a.get('design',{}).get('features') and (CHANGE.search(request) or repair):return 'modify'
    if delivery=='build' or MAKE.search(request) or GEOM_GOAL.search(request):return 'model'
    # A name such as "手机支架" needs a proposal or a question. Leave genuine conversation open.
    return 'auto'

# A requested local dimension is a check for this edit, never a permanent lock.
# Bind a short name only when there is exactly one candidate with that unit.
ASSIGN=re.compile(r'(?:改为|改成|调整为|修改为|改到|改至|设为|设置为|调成|调到|加(?:厚|长|宽|高)到|增大到|缩小到|变成)\s*([0-9]+(?:\.[0-9]+)?)\s*(mm|毫米|cm|厘米|度|°|deg)?\s*(?=$|其余|其他|别的|就好|即可|吧$)',re.I)
DIMENSIONS={'厚度':'厚','宽度':'宽','长度':'长','高度':'高','深度':'深','直径':'直径','孔径':'孔径','半径':'半径','孔距':'孔距','角度':'角'}

def edit_targets(base,text,focus=None):
    """Use the earlier schema and direct STEP check bindings, never the new model's proposed target."""
    if not base:return []
    import commitments
    targets=[]
    for clause in re.split('[，,；;。！!？?、\\n]',text):
        change=ASSIGN.search(clause)
        if not change or re.search(r'不要|不用|不改|取消|保持|如果|假设|是否|比如|可否|举例|大约|约为',clause):continue
        before=clause[:change.start()].strip()
        unit=commitments.unit((change[2] or '').lower())
        factor=10 if unit in ('cm','厘米') else 1
        if factor==10:unit='mm'
        possible=[p for p in base.get('parameters',[]) if not unit or commitments.unit(p['unit'])==unit]
        matches=[p for p in possible if len(p['label'])>1 and before.endswith(p['label'])]
        if not matches and focus and re.fullmatch(r'(?:请|帮我|把|将|这个|这里|这处|它|的|数值|参数|尺寸|\s)*',before):
            matches=[p for p in possible if p['id']==focus]
        if not matches:
            key=next((word for word in DIMENSIONS if before.endswith(word)),None)
            if key and re.fullmatch(r'(?:请|帮我|把|将|这个|这里|这处|它|的|整体|整件|总|外形|\s)*',before[:-len(key)]):
                matches=[p for p in possible if p['label'].endswith((key,DIMENSIONS[key]))]
        if len(matches)!=1:continue
        part=matches[0];target=float(change[1])*factor
        if not math.isfinite(target) or target>1.e5:continue
        metric=next((c['metric'] for c in base.get('checks',[]) if c['metric'] in ('x','y','z')
                    and c['target'].strip()==part['id']),None)
        targets.append(dict(id=part['id'],unit=part['unit'],label=part['label'],before=part['value'],target=target,metric=metric))
    return targets

def verify_targets(targets,d,actual=None):
    values={p['id']:p for p in d.get('parameters',[])}
    for target in targets:
        p=values.get(target['id'])
        prefix=f"要求把{target['label']}调到 {target['target']:g} {target['unit']}。"
        if not p or p['unit']!=target['unit'] or abs(p['value']-target['target'])>1e-6:
            return prefix+'本次提案没有落实这个尺寸，请保留原参数并按要求修改。'
        axis=target['metric']
        if actual is not None and axis and abs(actual[axis]-target['target'])>.05:
            return prefix+f"STEP 实测 {actual[axis]:g} mm，尚未达到要求。"
    return ''

def missing(goal,d,base=None,opened=None):
    """One directed retry, sharing the same budget as parts and geometry repair."""
    questions=[q for q in d.get('questions',[]) if isinstance(q,str) and q.strip()]
    if questions:
        if goal in SHAPES and opened and all(q in opened.get('questions',[]) for q in questions):
            return '刚才已回答这组问题。请使用本次答案继续构建，仍有冲突时只指出具体冲突和需要选择的地方。'
        choices=d.get('clarifications',[])
        if (goal in SHAPES and not d.get('features') and len(choices)==len(questions)
                and all(i.get('priority')!='user' and (i.get('category')=='optional' or i.get('needed_for')=='later') for i in choices)):
            return '这些问题都可以稍后决定。先用可逆的建议值构建，并标出暂定值。'
        return ''
    if goal=='answer' or (goal in ('auto','proposal') and d.get('intent')=='diagnose'):
        return '' if d.get('summary','').strip() else '缺少对本次问题的回答。请在 summary 里直接回答，不改设计。'
    if not d.get('features') or not d.get('checks') or (goal in SHAPES and d.get('intent')=='diagnose'):
        return '还没有可构建的模型。请返回完整构造、尺寸核对项和必要的装配关系。若缺少决定造型的条件，只问缺的那一项。'
    if goal=='modify' and base:
        from prebuild import geometry_key
        if geometry_key(d)==geometry_key(base):
            return '这份回复没有改动构造或参数。请真正落实用户指定的变化，并保留原来已确认的要求。'
    return ''

class DeliveryError(ValueError):
    def __init__(self,message,code='output'):
        self.code=code
        super().__init__(message)

def evidence(entry):
    """Tie a staged plan to current STEP occurrences, not to equally named old checks."""
    design=entry['design']
    report=entry['report']
    assembly=report.get('assembly') or {}
    parts={p['id']:p for p in assembly.get('parts',[])}
    by_id=set(report.get('pair',{}).get('parts') or {})
    if parts and (set(parts)!=by_id or len(parts)!=report['solids']):
        raise DeliveryError('回读的部件和安装位置未能逐一对应。')
    track=(entry.get('trace') or {}).get('journey') or {}
    groups=[]
    verified=set()
    for row in track.get('proofs',[]):
        ids=set(row.get('instances') or [])
        if ids-by_id:
            raise DeliveryError('导出后找不到「'+row['group']+'」中的部件，请按分件方案逐一核对。','requirement')
        if not ids and parts:continue  # Old saved builds have no per-group instance IDs.
        verified.update(ids)
        groups.append(dict(name=row['group'],members=sorted(ids),check='step' if ids else 'solid',
                           tests=[t['label'] for t in assembly.get('part_tests',[]) if set(t['instances'])<=ids and t['state']=='pass']))
    movements=[]
    for kind,rows,field in [('travel_mm',assembly.get('motions',[]),'travel'),('turn_deg',assembly.get('spins',[]),'degrees')]:
        for row in rows:
            if row['id'] not in parts or not row.get(field):continue
            movements.append(dict(id=row['id'],label=parts[row['id']]['label'],kind=kind,extent=row[field],
                                  carried=row.get('carried',[]),sampled=bool(row.get('sampled'))))
    # Only the above measurable facts can be asserted. An ergonomic or aesthetic aim is never certified by a STEP readback.
    return dict(build=entry.get('build'),groups=groups,other_parts=sorted(by_id-verified),motions=movements,
                interfaces=[{k:i[k] for k in ('a','b','kind','metric','count') if k in i}
                            for i in assembly.get('interfaces',[]) if i['kind'] not in ('surface','unverified')],
                design_intent=[dict(text=r,proof='intent_only') for r in design.get('requirements',[])],
                functions=design.get('requirement_state',{}).get('functions',[]))

def check(folder,entry,previous_mesh=None,targets=()):
    report=entry['report'];hashes=entry['hashes']
    if report.get('valid') is not True or not report.get('solids') or report.get('pair',{}).get('ok') is not True:
        raise DeliveryError('还没有得到通过实体和 STEP 回读核对的模型。')
    if report.get('sha256')!=hashes['model.step'] or report['pair'].get('source')!=hashes['model.py']:
        raise DeliveryError('核验记录和本次模型的文件不一致。')
    if not all((folder/name).stat().st_size for name in hashes):
        raise DeliveryError('生成的文件有空内容，尚不能交付。')
    mesh=folder/'mesh.bin'
    faces=report.get('faces') or []
    triangles=sum(face.get('count',0) for face in faces)
    if triangles<1 or mesh.stat().st_size!=triangles*36:
        raise DeliveryError('三维预览不完整，尚不能打开这份模型。')
    with mesh.open('rb') as stream:
        for block in iter(lambda:stream.read(65536),b''):
            if not all(math.isfinite(x) for x in struct.unpack('<%df'%(len(block)//4),block)):
                raise DeliveryError('预览中有无效坐标。')
    issue=verify_targets(targets,entry['design'],report['actual'])
    if issue:raise DeliveryError(issue,'requirement')
    if previous_mesh and previous_mesh==hashes['mesh.bin']:
        raise DeliveryError('新旧模型的实际形状相同，未验证到要求的修改。','unchanged')
    return dict(valid=True,step=True,triangles=triangles,solids=report['solids'],dimensions=list(targets),
                changed=True if previous_mesh else None,required=report['criteria']['required']['state'],evidence=evidence(entry))
