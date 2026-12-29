"""Read-only, bounded knowledge selection. Python stdlib. No CAD or model calls."""
from pathlib import Path
from decimal import Decimal as D, InvalidOperation
import csv, hashlib, io, json, re, unicodedata
from functools import lru_cache
BASE = Path(__file__).resolve().parent

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

METHODS = read(BASE/'methods.json')
MANIFEST = read(BASE/'sources.json')
SCA = read(BASE/'sca-sources.json')
TABLES = {
    'clearance': ('clearance_hole_sizes', ('Close','Normal','Loose')),
    'tap': ('tap_hole_sizes', ('Soft','Hard')),
    'socket_head': ('socket_head_cap_parameters', ('iso4762:dk','iso4762:k')),
    'washer': ('plain_washer_parameters', ('iso7089:d1','iso7089:d2','iso7089:h')),
    'bearing': ('single_row_deep_groove_ball_bearing_parameters', ('SKT:d','SKT:D','SKT:B'))
}
REVIEW = {'countersunk':'countersunk_head_parameters', 'hex_nut':'hex_nut_parameters'}
VERSION = 'bd_warehouse 0.4.0'
def source_path(s):
    if s.startswith('https://'):
        return s
    pack,name=s.split(':',1)
    if pack=='sca':
        return BASE.parents[1]/SCA['location']/'references'/(name+'.md')
    return BASE/'sources'/pack/name/'guide.md'

def norm(s):
    return unicodedata.normalize('NFKC',s).upper().replace('Ø','⌀')

def number(v):
    d=D(v)
    if not d.is_finite() or d<=0: raise ValueError(v)
    return format(d.normalize(),'f')

THREAD = re.compile(r'(?<![A-Z0-9])M\s*(\d+(?:\.\d+)?)(?:\s*[-×X*]\s*(\d+(?:\.\d+)?))?(?![A-Z0-9.]|\s*[-×X*]\s*\d)')
def threads(s):
    return ['M'+number(m[1])+('-'+number(m[2]) if m[2] else '') for m in THREAD.finditer(norm(s)) if D(m[1])>0 and (not m[2] or D(m[2])>0)]

def canonical(role,key):
    if role=='bearing':
        return norm(key.strip()) if re.fullmatch('[0-9]{3,6}',norm(key.strip())) else ''
    key=norm(key.strip())
    return next(iter(threads(key)),'') if THREAD.fullmatch(key) else ''

@lru_cache(maxsize=5)
def table(role):
    filename='sources/bd/'+TABLES[role][0]+'.csv'
    raw=(BASE/filename).read_bytes()
    pin=hashlib.sha256(raw).hexdigest()
    if pin!=MANIFEST['files'][filename]['sha256']:
        raise ValueError('表文件与固定版本不符，停止取值 '+filename)
    data=csv.reader(io.StringIO(raw.decode('utf-8-sig')))
    columns=[s.strip() for s in next(data)]
    out={}
    for n,vals in enumerate(data,2):
        if not vals or not vals[0].startswith('M'):continue  # no imperial interpretation
        r=dict(zip(columns,map(str.strip,vals)))
        key=r['SKT:Designation'].lstrip('* ') if role=='bearing' else canonical(role,r['Size'])
        if not key:continue
        if key in out:raise ValueError('同一规格不唯一 '+key)
        out[key]=(n,r)
    return filename,pin,out

def lookup(role,key,variant='',standard=''):
    """Explicit technical query. Ambiguous alternatives never become selected values."""
    ident=canonical(role,key)
    reply={'role':role,'key':key}
    def wait(reason,state='unresolved'):
        return dict(reply,state=state,reason=reason)
    if role in REVIEW:
        return wait('发布版与开发快照不一致。先指定适用资料并复核。见 release-diff.json','review')
    if role not in TABLES:
        return wait('需先区分穿过、攻丝或定位等用途。')
    if not ident:
        return wait('缺少本库支持的完整规格，保留原代号。')
    family={'socket_head':'ISO4762','washer':'ISO7089'}.get(role)
    if family and norm(standard).replace(' ','')!=family:
        return wait('此读取器只支持 '+family+'，需要明确系列。')
    size=ident.partition('-')[0] if role in ('clearance','washer') else ident
    if role in ('socket_head','tap') and '-' not in ident:
        return wait('需要明确螺距，不自动套用粗牙。')
    file,pin,rows=table(role)
    if size not in rows:
        return wait('无精确匹配，不用邻近规格。')
    n,row=rows[size]
    cols=TABLES[role][1]
    select=role in ('clearance','tap')
    if variant and (not select or variant not in cols):
        return wait('此用途没有该分级。')
    selected=(variant,) if variant else cols
    try:
        values={k:number(row[k]) for k in selected}
    except (InvalidOperation,KeyError,ValueError):
        return wait('资料未给出该系列可用的公制数值。')
    return dict(reply,state='choices' if select and not variant else 'reference',
                version=VERSION,file=file,line=n,sha256=pin,row=row['Size'],mm=values)

def excerpt(text,q):
    return isinstance(q,str) and bool(q.strip()) and q in text

def grounded(text,req):
    role,key,variant=(req.get(s,'') for s in ('role','key','variant'))
    quote=req.get('quote','')
    def wait(reason):
        return dict(role=role,key=key,state='unresolved',reason=reason)
    if not excerpt(text,quote):
        return wait('请求所附原句在输入中不存在。')
    if role=='unspecified':
        return lookup(role,key)
    if role not in TABLES and role not in REVIEW:
        return wait('未开放此资料。')
    ident=canonical(role,key)
    msg=norm(text)
    if role=='bearing':
        hit=ident and re.search(r'(?<![A-Z0-9-])'+re.escape(ident)+r'(?![A-Z0-9-])',msg)
    else:
        full=threads(text)
        shortlist=threads(quote) or full
        if role in ('washer','clearance'):
            shortlist=[k.split('-')[0] for k in shortlist]
            ident=ident.split('-')[0]
        hit=ident and ident in shortlist and len(set(shortlist))==1
    if not hit:
        return wait('型号未能唯一对应到原文。')
    if role in REVIEW:
        return lookup(role,key)
    # This is evidence screening for the Chinese prototype, not a full language parser.
    cues={'clearance':r'光孔|过孔|间隙孔|通孔|穿过|CLEARANCE|THROUGH HOLE',
          'tap':r'攻丝|攻牙|螺纹(?:底)?孔|拧入|TAP(?:PED)? (?:DRILL|HOLE)','socket_head':r'圆柱头|ISO\s*4762(?!\d)',
          'washer':r'垫圈|ISO\s*7089(?!\d)','bearing':r'轴承|BEARING'}
    # A local excerpt is required when there are multiple designations, even when
    # the designation is repeated. A mistaken lookup is worse than deferring one.
    focus=msg
    if role!='bearing' and len(full)>1:
        focus=norm(quote)
        if len(threads(quote))!=1:
            return wait('原句中有多处规格，请把用途、型号、分级对应到同一处。')
    if role=='bearing' and len(re.findall(r'(?<![A-Z0-9-])[0-9]{3,6}(?![A-Z0-9-])',msg))>1:
        focus=norm(quote)
        if not re.search(r'(?<![A-Z0-9-])'+re.escape(ident)+r'(?![A-Z0-9-])',focus):
            return wait('候选型号多于一个。')
    if re.search(r'(?:不是|并非|不用|不要|不做|不再|取消|去掉|非).{0,8}(?:'+cues[role]+r')',focus) or re.search(r'改成|改为|替换为|原为|旧版|作废',msg):
        return wait('原文有否定或变更，先核对当前生效的要求。')
    if not re.search(cues[role],focus):
        return wait('用途没有对应的原文依据。')
    if variant:
        levels={'Close':r'\bCLOSE\b|紧间隙|小间隙','Normal':r'\bNORMAL\b|普通间隙|一般间隙',
                'Loose':r'\bLOOSE\b|松间隙|大间隙','Soft':r'\bSOFT\b|软材料','Hard':r'\bHARD\b|硬材料'}
        if variant not in levels or not re.search(levels[variant],focus):
            return wait('用户未指定此档，保留选择。')
    series='ISO4762' if role=='socket_head' else 'ISO7089'
    standard=series if re.search(r'ISO\s*'+series[3:]+r'(?!\d)',focus) else ''
    versions=set(re.findall(r'BD[_ -]WAREHOUSE\s*V?(\d+(?:\.\d+)+)',msg))
    if versions and versions!={'0.4.0'}:
        return wait('来源版本与本地快照不符。')
    return lookup(role,key,variant,standard)

def prepare(text,brief):
    """A route is a proposal. Only verbatim quotes and allowlisted retrievals enter the packet."""
    mode=brief.get('mode')
    actions=[a for a in brief.get('actions',[]) if a.get('tag') in METHODS and excerpt(text,a.get('quote'))][:3]
    tags=list(dict.fromkeys(a['tag'] for a in actions))
    keep=[q for q in brief.get('keep',[]) if excerpt(text,q)]
    form=mode=='form' or (tags==['surface'] and mode=='concept')
    if form:
        tags=['surface']
    elif mode=='assembly':
        tags=['assembly']+tags
    elif mode=='part' and not tags:
        tags=['build']
    elif 'datum' in tags and 'fit' in tags:
        tags=['locating' if x=='datum' else x for x in tags]
    methods=list(dict.fromkeys(tags))[:3]
    refs=[] if form else [grounded(text,q) for q in brief.get('requests',[])[:4] if q.get('role')!='none']
    if form:
        step='只出轮廓与比例。'
    elif mode=='concept':
        step='先讨论结构思路。暂时不影响选型的尺寸留到建模时。'
    elif mode=='existing':
        step='先辨认保留件，原件接口缺证据时只索取决定能否配套的资料。'
    elif mode=='lookup':
        step='回答查询。分清零件外形、派生尺寸和尚未决定的配合。'
    elif mode=='clarify':
        step='只确认会改变做法的关键分歧。'
    else:
        step='区分明示要求、查表参考和自行推导。'
    context={'本轮':step,'优先保留的原话':keep,'备选方法':[
        [METHODS[k][p] for p in ('title','use','avoid','check')] for k in methods],
        '本地查阅':[ {k:v for k,v in e.items() if k!='sha256'} for e in refs],
        '边界':'原话和明确图纸优先。查表不等于已采纳。choices 是多档候选。没有选定的值勿自行落实。'}
    return dict(mode=mode,actions=actions,keep=keep,methods=methods,references=refs,context=context,
                basis={k:METHODS[k]['source'] for k in methods},
                task_sha256=hashlib.sha256(text.encode()).hexdigest())

