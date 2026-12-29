"""Public facts about design and verification, separate from streamed model output."""
import re
from pathlib import Path

BOOK=Path(__file__).with_name('design_kit')/'milestones.md'
WRITING=BOOK.read_text(encoding='utf-8').split('## 给设计者的写法')[-1].split('## 由工作台核实的事项')[0].strip()
KINDS={'direction','interface','part','problem','change','checked','file','resume','drawing','scope'}
PRIVATE=re.compile(r'(?i)traceback|(?:[a-z]:[\\/]|\\\\|/(?:home|users|tmp|var)/)|\bsk-[a-z0-9\-_]{8,}|authorization|api[_ -]?key|(?:access[_ -]?)?token\s*[:=]|<think|reasoning_content|\x60{3}|\bscad\.|https?://')
def phrase(value,limit=92):
    s=' '.join(str(value or '').split()).strip('。；， ')
    if not s or PRIVATE.search(s):return ''
    if len(s)>limit:
        p=max(s.rfind(k,0,limit) for k in '。；，')
        s=s[:p] if p>=14 else s[:limit-1]+'…'
    return s.rstrip('。；， ')
def publish(watch,kind,text):
    sink=getattr(watch,'publish',None)
    if sink and text:sink(kind,text)
def line(kind,text):
    if kind not in KINDS or not isinstance(text,str) or PRIVATE.search(text):return ''
    s=' '.join(text.split()).strip()
    if len(s)>158:s=s[:156].rstrip('。 ，、')+'…'
    return s
def direction(watch,d):
    if d.get('questions') or d.get('intent')=='diagnose':return
    s=phrase(re.split(r'[。！？\n]',d.get('summary',''))[0],80)
    if re.search('已通过|通过了|通过(?:试建|验证|核验|检查)|已完成|已生成|已验|实测|[a-z]+_[a-z]+',s):s=''
    if s:publish(watch,'direction','初步方案，'+s+'。' if not re.match('我|先|准备|计划|拟|暂',s) else s+'。')
    elif d.get('title'):publish(watch,'direction','我先做「'+phrase(d['title'],40)+'」，再核对实际尺寸。')
def delivered(origin,entry):
    """Only summarize the final build. A repair patch is not the user's whole result."""
    receipt=entry.get('receipt') or {}
    visible=receipt.get('evidence') or {}
    groups=visible.get('groups') or []
    if not groups or origin.get('goal') in ('modify','trial') or not receipt.get('step'):return ''
    title=phrase(entry.get('title'),40)
    if not title:return ''
    prefix='已生成「'+title+'」。'
    motion=visible.get('motions') or []
    travel=next((m for m in motion if m['kind']=='travel_mm' and m['carried']),None)
    if not travel:travel=next((m for m in motion if m['kind']=='travel_mm'),None)
    if travel:
        prefix+=phrase(travel['label'],24)+'的行程为 '+format(abs(travel['extent']),'g')+' mm'
        if travel['carried']:prefix+='，已连同安装在它上面的部件一起核对'
        return prefix+'。'
    if motion:
        part=max(motion,key=lambda m:(len(m['carried']),abs(m['extent'])))
        return prefix+'已检查'+phrase(part['label'],24)+'的转动配合。'
    if len(groups)>1:
        names='、'.join(phrase(g['name'],18) for g in groups[:3])
        prefix+=names+('等' if len(groups)>3 else '')+'已装到一起。'
    elif len(groups)==1 and not groups[0]['members']:
        prefix+='可以在模型下方直接调尺寸。'
    return prefix

def issue(watch,d,r,group=''):
    detail=r.get('detail') or {}
    title=phrase(detail.get('part') or '')
    raw=r.get('error','')
    for v in sorted(d.get('components',[])+d.get('features',[])+d.get('parameters',[]),key=lambda x:-len(x['id'])):
        raw=re.sub(r'(?<![a-zA-Z0-9_])'+re.escape(v['id'])+r'(?![a-zA-Z0-9_])',lambda _:v['label'],raw)
    raw=raw.replace('参数或构造条件不成立。','')
    off=r.get('wrong_extents') or {}
    if off and set(off)<=set('xyz') and all('target' in v and 'measured' in v for v in off.values()):
        dims='、'.join('XYZ'['xyz'.index(axis)]+' 向 '+format(off[axis]['measured'],'.6g')+
                      ' mm（'+('初估 ' if axis in r.get('editable',[]) else '核对值 ')+format(off[axis]['target'],'.6g')+' mm）' for axis in 'xyz' if axis in off)
        return publish(watch,'problem','外形尺寸没有对上。试建结果为 '+dims+'，正在核查原因。')
    if detail.get('code')=='part_test':
        labels=[c['label'] for c in d.get('components',[]) if c['id'] in detail.get('components',[])]
        subject=phrase('、'.join(labels[:2]) or (detail.get('test') or {}).get('label'),32) or '这组部件'
        test=(detail.get('test') or {}).get('kind','')
        if test.startswith('bore'):
            return publish(watch,'problem',subject+'的孔壁与预定尺寸没对上，正在重新检查孔径和深度。')
        if test.startswith('clear_'):
            return publish(watch,'problem',subject+'预留的位置还有材料挡着，正在调整这处空间。')
        if test.startswith('solid_'):
            return publish(watch,'problem',subject+'有一处需要保留的区域被切掉了，正在检查切除范围。')
    raw=raw.replace('。这里无法同时放下','的接合处放不下')
    raw=re.sub('。+','。',raw)
    if '工具运行超时' in raw:
        parts='、'.join(dict.fromkeys(c['label'] for c in d.get('components',[])[:3])) if detail.get('scope')=='group' else ''
        return publish(watch,'problem',(phrase(parts,32) or '这次')+'试算超时，还没有得到可核对的结果。')
    if detail.get('method')=='hardware' and len(detail.get('labels') or [])==2:
        joined='和'.join(phrase(label,25) for label in detail['labels'])
        if '放不下' in raw or '无法同时放下' in raw:
            fit=re.search(r'(?:[A-Za-z]?M\d+|\d+ 颗紧固件)',raw)
            return publish(watch,'problem',joined+'的连接处放不下'+(fit.group(0) if fit else '原定的紧固件')+'，正在核对安装空间。')
    if '单位不一致' in raw:
        part=raw.split('」')[0]+'」' if raw.startswith('「') else ''
        return publish(watch,'problem',part+'的尺寸单位没对上，我会改好计算方式再试。' if part else '有一处尺寸单位没对上，我会改好计算方式再试。')
    if '没有用到任何部件' in raw:
        which=phrase(group,30) or '这组部件'
        return publish(watch,'problem',which+'有一处造型没有接到成品上，正在检查连接和切除的位置。')
    if '最终实体安排实例' in raw or '最终特征 ID' in raw:
        return publish(watch,'problem','这组部件和原先的分件方案对不上，我会逐件核对。')
    if '标识符重复' in raw:
        return publish(watch,'problem','有两处构造用了同一个名字，我会把它们分开再试。')
    raw=re.split(r'。请|请(?:检查|核对|先|改|用|重新|给|在)',raw)[0]
    shown=phrase(raw,65)
    if not shown or re.search(r'_[a-z]|\bError\b|Exception|[(){}]{2}',shown):
        shown=('「'+title+'」' if title else '这版模型')+'没通过试建'
    publish(watch,'problem','试建时发现，'+shown+'。')
def component(watch,title,reply,done,repaired,detail):
    summary=phrase(re.split('[。！？\n]',reply.get('summary',''))[0],65)
    if summary and not re.search('已通过|已完成|实测|[a-z]+_[a-z]+|成功|确保|保证',summary):
        action='修正后已通过单件试建' if repaired else '已通过单件试建'
        publish(watch,'part',phrase(title,28)+action+'。'+summary+'。')
    else:publish(watch,'part',phrase(done,44)+('已修正并通过单件试建' if repaired else '已通过单件试建')+detail+'。')

def fitting(watch,d):
    parts=d.get('components') or []
    if not parts:return
    by={p['id']:p['label'] for p in parts}
    moved=next((c for c in parts if c.get('axis') not in (None,'fixed')),None)
    pivot=next((c for c in parts if c.get('rotation_axis') not in (None,'none')),None)
    focus=moved or pivot
    if focus:
        verb='移动' if moved else '转动'
        msg='正在试装'+focus['label']+'和'+by.get(focus.get('parent'),'相邻部件')+'，检查'+verb+'时会不会碰到其他零件。'
    else:msg='正在合装这 '+str(len(parts))+' 件，逐处检查接合面和连接位置。'
    publish(watch,'interface',msg)

def checked(watch,d,attempts):
    report=attempts[-1]['check']
    if not report.get('ok'):return
    pieces=d.get('components') or []
    names={p['id']:p['label'] for p in pieces}
    prefix=('整套装配' if pieces else '模型')+('已通过复测。' if len(attempts)>1 else '已通过试建。')
    motions=report.get('motions') or []
    turns=report.get('spins') or []
    if motions:
        m=motions[0]
        if m.get('id') in names:
            prefix+=names[m['id']]+'按 '+format(m.get('travel',0),'g')+' mm 行程检查过了。'
    elif turns and turns[0].get('degrees') and turns[0]['id'] in names:
        turn=turns[0]
        prefix+='已抽查'+names[turn['id']]+'转动到 '+format(abs(turn['degrees']),'g')+'° 之间的多个位置。'
    publish(watch,'checked',prefix)

def modified(watch,d,patch):
    ids=[v['id'] for k in ('positions','mounts','values','features','additions') for v in patch.get(k,[])]
    names=list(dict.fromkeys(v['label'] for k in ('components','features','parameters') for v in d.get(k,[]) if v['id'] in ids))
    description=phrase(re.split(r'[。！？]',patch.get('summary',''))[0],66)
    if description and not re.search(r'_[a-z]|刀体|已通过|已完成|实测|成功|确保|保证|建议|试试|打算|尝试|需要|计划|消除|不再|不会|解决了|避免了',description):
        publish(watch,'change',description+'。正在重新试建。')
    elif names:
        owners=[]
        try:
            import assembly
            deps,_=assembly.dependencies(d)
            owners=list(dict.fromkeys(p['label'] for p in d.get('components',[]) if p['id'] in ids or set(ids).intersection(deps.get(p['body'],()))))
        except (ArithmeticError,KeyError,SyntaxError,TypeError,ValueError):pass
        clean=owners or [v for v in names if len(v)<=18 and not re.search('刀体|毛坯|辅助体|截面|布尔|_[a-z]',v)]
        loc='、'.join(clean[:2])+('等处' if len(clean)>2 else '') if clean else '出问题的部位'
        publish(watch,'change','改了'+loc+'，正在重新试建。')
    elif patch.get('extents'):publish(watch,'change','已更正外形尺寸的计算，正在重新测量。')
