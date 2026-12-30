"""Decisions and their checks share a single source. Never infer a constraint from a trial."""
import math
import re
from copy import deepcopy

# The distinction is intentional: a parameter is NOT the overall STEP dimension.
METRICS = {'x': '整件 X 尺寸', 'y': '整件 Y 尺寸', 'z': '整件 Z 尺寸'}
SIGNS = {'le': '≤', 'ge': '≥', 'eq': '='}
UNITS = {'度':'°','deg':'°','毫米':'mm','件':'个','处':'个','1':''}
TERMS = {
    'le':r'不得超过|不超过|不能超过|不得大于|不能大于|不大于|至多|最多|上限(?:为|是)?|小于等于|<=|≤',
    'ge':r'不得低于|不低于|不得小于|不能小于|不少于|不小于|至少|下限(?:为|是)?|大于等于|>=|≥',
    'eq':r'固定(?:在|为)?|始终(?:为|是|保持)?|必须(?:等于|为|是)|保持(?:为|在)?|恒为|等于|锁定(?:为)?|(?<![<>])='
}
OPS = re.compile('|'.join('(?P<'+name+'>'+rx+')' for name,rx in TERMS.items()),re.I)
NUMBER = re.compile(r'(?<![\d.])([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(毫米|mm|度|°|deg|件|处|个)?',re.I)
BAD = re.compile(r'例如|比如|试试|试一下|试调|如果|假如|假设|可以吗|是否|建议|大约|左右|约为|预计|不要求|不需要|不用|不必|撤销|取消|撤回|[?？]')
REPLACE = re.compile(r'改为|改成|调整为|改到|改至|更改为|更新为|上限改|下限改|本版起|从现在起')
def unit(u):
    return UNITS.get(u,u)

def subject(d,key):
    kind,_,name=str(key).partition('/')
    if kind=='metric' and name in METRICS:
        return dict(key=key,kind=kind,subject=name,label=METRICS[name],unit='mm')
    if kind=='parameter':
        p=next((p for p in d.get('parameters',[]) if p['id']==name),None)
        if p:return dict(key=key,subject=name,kind=kind,label=p['label'],unit=p['unit'])
    return None

def read_number(text,binding):
    """Conservative parsing of a single bound in an explicitly selected field."""
    if not binding or binding.get('kind') not in ('parameter','metric') or BAD.search(text):return None
    named=re.search(r'(?:整件|整体|外形)\s*([XYZxyz])',text)
    if named and binding.get('key')!='metric/'+named[1].lower():return None
    matches=list(OPS.finditer(text))
    numbers=list(NUMBER.finditer(text))
    if len(matches)!=1 or len(numbers)!=1:return None
    op=matches[0];n=numbers[0]
    if n.start()<op.end() or not re.fullmatch(r'[\s：:为是=]*(?:改为|改成|调整为|改至|改到)?[\s：:]*',text[op.end():n.start()]):return None
    if re.search(r'[\dA-Za-z/%×±*]|厘米|英寸|公分|米|倍|余量',text[n.end():]):return None
    given=unit((n[2] or '').lower())
    if given and given!=unit(binding['unit']):return None
    if not given and re.match(r'\s*(cm|in|m\b|公厘|公尺|寸|弧度)',text[n.end():],re.I):return None
    v=float(n[1])
    if not math.isfinite(v) or abs(v)>1e5:return None
    return dict(op=op.lastgroup,value=v)

def describe(binding,condition):
    if condition.get('op')=='unverified':return binding['label']+' · 尚无自动测量方式'
    return f"{binding['label']} {SIGNS[condition['op']]} {condition['value']:g} {binding['unit']}".strip()

def choice(binding,text,mode='auto',prior=None):
    if mode=='note':return None
    if mode=='unverified':
        return {'op':'unverified'}
    if mode=='auto':
        result=read_number(text,binding)
        if prior and prior.get('condition') and not result:
            raise ValueError('原决定正在参与核对。请指定新限制，或明确改为只记录文字。')
        return result
    if not isinstance(mode,dict) or mode.get('op') not in SIGNS:raise ValueError('请选择有效的核对方式。')
    if not binding or binding['kind'] not in ('parameter','metric'):raise ValueError('请选择具体参数或整件 X、Y、Z 尺寸。')
    value=mode.get('value')
    if type(value) not in (float,int) or not -1e5<=value<=1e5:raise ValueError('请填写有效的限制值。')
    if unit(mode.get('unit'))!=unit(binding['unit']):raise ValueError('单位已变化，请重新指定限制。')
    if mode.get('key')!=binding['key']:raise ValueError('关联对象已变化，请重新选择。')
    literal=read_number(text,binding)
    if literal and literal!=dict(op=mode['op'],value=value):
        raise ValueError('文字与限制值不同，请统一这条决定的数值和比较方向。')
    if binding['kind']=='metric' and value<0:raise ValueError('整件尺寸不能是负数。')
    parsed=read_number(text,binding)
    if parsed and (parsed['op']!=mode['op'] or parsed['value']!=value):
        raise ValueError('文字和数值条件不一致，请核对对应的限制。')
    return dict(op=mode['op'],value=value)

def linked(decisions):
    rows=[]
    for item in decisions:
        c=item.get('condition')
        if not c:continue
        ref=item.get('binding') or dict(label=item['label'],kind='other',key='',subject='',unit='')
        rows.append(dict(id=item['id'],origin='decision',event=item['event'],text=item['text'],
                         binding={k:ref[k] for k in ('key','kind','subject','label','unit')},**c))
    return rows

def merge(rules,decisions):
    """Reconcile only the active ledger. Historical rule snapshots are never modified."""
    rules=deepcopy(rules or {})
    live=linked(decisions)
    promoted={x['replaces'] for x in decisions if x.get('replaces') and x.get('condition')}
    rows=[r for r in rules.get('obligations',[]) if r.get('origin')!='decision' and r['id'] not in promoted]
    rows+=live
    if rows:rules['obligations']=rows
    else:rules.pop('obligations',None)
    return rules

def result(row,design,actual=None):
    b=row['binding'];name=b['subject']
    base=dict(label=describe(b,row),kind='obligation',option='',key=b['key'],
              parameters=[name] if b['kind']=='parameter' else [],origin=row['origin'],id=row['id'])
    def wait(msg):return dict(**base,state='unknown',message=msg)
    if row['op']=='unverified':return wait('已记录，尚未验证。'+row['text'][:120])
    if b['kind']=='metric':
        if actual is None:return dict(**base,state='pending',message='需回读 STEP 的整件尺寸')
        if name not in actual:return wait('当前结果没有这项整件读数')
        value=actual[name];evidence='整件实测'
    else:
        p=subject(design,b['key'])
        if not p or unit(b['unit'])!=unit(p['unit']):return wait('参数或单位已改变，请重新关联')
        if p['label']!=b['label']:return wait('参数名称已变化，请核实是否仍指同一对象')
        value=next(v['value'] for v in design['parameters'] if v['id']==name)
        evidence='参数值'
    delta=value-row['value']
    spare={'le':-delta,'ge':delta,'eq':-abs(delta)}[row['op']]
    ok=spare>=-1e-8
    message=f"{evidence} {value:g} {b['unit']}"
    if not ok:message+=f" · 相差 {abs(delta):.6g} {b['unit']}"
    return dict(**base,state='pass' if ok else 'fail',value=value,margin=spare,unit=b['unit'],message=message)

def rows(design,rules,actual=None):
    return [result(r,design,actual) for r in rules.get('obligations',[])]

def require_current(a,decisions):
    deferred=next((r for r in a['design'].get('deferred',[]) if r.get('before_adoption')),None)
    if deferred:raise ValueError('采用前需先明确。'+deferred['question'])
    expected=merge(a.get('rules'),decisions)
    if expected.get('obligations',[])!=a.get('rules',{}).get('obligations',[]):
        raise ValueError('决定已更新，请按当前条件重新核对。')
    for r in rows(a['design'],expected,(a.get('report') or {}).get('actual')):
        if r['state']!='pass':raise ValueError('当前决定尚未满足。'+r['label']+'，'+r['message'])

WHOLE=re.compile(r'整件|整体|整机|整台|整套|总[宽长深高厚]|外形|(?<!调)整[\u4e00-\u9fff]{1,4}(?:的|最大|最小)?(?:[XYZxyz]|宽度?|深度?|高度?|长度?|厚度?)')

def matching_subject(d,text):
    """Only literal, unambiguous names in the user's own statement qualify for an automatic link."""
    def compact(s):return re.sub(r'([xyz])向',r'\1',re.sub(r'\s+','',s).lower())
    found=[]
    axis=re.search(r'(?:整件|整体|整机|外形|(?<!调)整[\u4e00-\u9fff]{1,3}?)\s*(?:的|沿)?\s*([XYZxyz])(?=\s|向|轴|方向|尺寸|[^\w]|不|上|下|最|必|长|宽|高)',text)
    if axis and len(re.findall(r'(?<![A-Za-z])[XYZxyz](?![A-Za-z])',text))==1:
        return subject(d,'metric/'+axis[1].lower())
    for key in ['parameter/'+p['id'] for p in d.get('parameters',[])]+['metric/'+x for x in METRICS]:
        b=subject(d,key);name=compact(b['label'])
        aliases=[name] if len(name)>1 else []
        if b['kind']=='metric':
            aliases.extend(['整件'+b['subject'],'整体'+b['subject'],'外形'+b['subject'],'整件的'+b['subject']])
        if b['kind']=='parameter' and WHOLE.search(text) and not re.search(r'整件|整体|总|外形',name):continue
        if any(alias in compact(text) for alias in aliases):found.append(b)
    if len(found)!=1:return None
    return found[0]

def retire(rules,rows,quote,turn_id):
    """Keep the old requirement and the explicit withdrawal together for audit."""
    if not rows:return
    archived=rules.setdefault('retired_obligations',[])
    for row in rows:
        if not any(r['id']==row['id'] for r in archived):
            archived.append(dict(deepcopy(row),withdrawal=dict(quote=quote,turn=turn_id)))


def withdraw(d,request,rules,turn_id):
    """Only current, literal user withdrawals of request bounds; decisions stay protected."""
    for clause in re.split(r'(?<=[；;。！？!?\n])|[，,]',request):
        if not re.search(r'作废|撤销|撤回|取消|不再要求|解除',clause):continue
        if re.search(r'例如|比如|如果|假如|是否|不要|不能|不得|不许|无需|不用|不必|不需要|吗|么|[?？]',clause):continue
        ref=matching_subject(d,clause)
        if not ref:continue
        if re.search(r'厘米|公分|英寸|弧度|(?i:cm|inch|\bin\b)',clause):continue
        numbers=list(NUMBER.finditer(clause))
        rows=[r for r in rules.get('obligations',[]) if r.get('origin')=='request'
              and r['binding']['key']==ref['key'] and r.get('op') in SIGNS
              and (not numbers or any(float(m[1])==r['value'] and
                   (not m[2] or unit(m[2].lower())==unit(r['binding']['unit'])) for m in numbers))]
        if rows:
            retire(rules,rows,clause.strip(),turn_id)
            rules['obligations']=[r for r in rules['obligations'] if r not in rows]


def extract(d,request,rules,turn_id,prior=False):
    """Explicit bounds belong to this proposal. Neither a probe nor a predicted value is a user decision."""
    hints=[] if prior else d.pop('limits',[])
    if not prior:withdraw(d,request,rules,turn_id)
    obligations=list(rules.get('obligations',[]))
    parts=re.split(r'[；;。！？!?，,\n]',request)
    for i,clause in enumerate(parts):
        sentence=clause.strip()
        if not sentence or len(sentence)>220 or sentence.startswith(('问题 ','· ')):continue
        if BAD.search(sentence):continue
        if prior and any(r['text']==sentence for r in rules.get('retired_obligations',[])):continue
        b=matching_subject(d,sentence)
        # Source annotations can veto an ambiguous mapping, never invent a missing number.
        claims=[h for h in hints if h.get('quote') and h['quote'] in sentence]
        bound=read_number(sentence,b)
        if b and bound and claims and any(h.get('target')!=b['key'] or h.get('op')!=bound['op'] or h.get('value')!=bound['value'] for h in claims):
            b=None
        if not b or not bound:
            # A limit with a verifiable quote but uncertain subject must not silently pass as measured.
            guess=next((subject(d,h['target']) for h in claims if subject(d,h.get('target'))),None)
            if not guess and WHOLE.search(sentence) and re.search(r'mm|毫米',sentence,re.I):
                guess=dict(unit='mm',key='',kind='metric')
            possible=read_number(sentence,guess)
            if not possible or any(o['text']==sentence for o in obligations):continue
            if len(obligations)>=48:raise ValueError('本提案的数值限制过多，请合并重复条件。')
            obligations.append(dict(id=turn_id+'-'+str(i),text=sentence,origin='request',op='unverified',
                binding=dict(key='',subject='',label='待确认测量对象',unit=guess['unit'],kind='other'),
                suggestion=dict(**possible,unit=guess['unit'],key=guess['key'])))
            continue
        same=[o for o in obligations if o['binding']['key']==b['key'] and o['op']==bound['op']]
        if any(o.get('value')==bound['value'] for o in same):continue
        if REPLACE.search(sentence):
            retired=[o for o in same if o['origin']=='request']
            retire(rules,retired,sentence,turn_id)
            obligations=[o for o in obligations if o not in retired]
        if len(obligations)>=48:raise ValueError('本提案的数值限制过多，请合并重复条件。')
        obligations.append(dict(id=turn_id+'-'+str(i),text=sentence,origin='request',binding=b,**bound))
    if obligations:rules['obligations']=obligations
    else:rules.pop('obligations',None)
    return rules


def conflicts(rules):
    """Find incompatible numeric bounds for the same explicitly bound quantity."""
    groups={}
    for row in rules.get('obligations',[]):
        key=row.get('binding',{}).get('key')
        if not key or row.get('op') not in SIGNS:continue
        groups.setdefault((key,unit(row['binding']['unit'])),[]).append(row)
    out=[]
    for (key,units),rows in groups.items():
        low=max((r['value'] for r in rows if r['op'] in ('ge','eq')),default=-math.inf)
        high=min((r['value'] for r in rows if r['op'] in ('le','eq')),default=math.inf)
        if low>high+1e-8:
            out.append(dict(key=key,unit=units,label=rows[0]['binding']['label'],
                            requirements=[r['id'] for r in rows],texts=[r['text'] for r in rows]))
    return out
