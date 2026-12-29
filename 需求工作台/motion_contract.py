"""Declare and validate motion before generating connectors.

'axis' is a linear stroke. 'rotation_axis' is a world-axis direction through
the contact datum. Only the latter creates a revolute constraint.
"""
from copy import deepcopy
import re

DIRECTIONS=('X','Y','Z','-X','-Y','-Z')
ROTATION=('X','Y','Z')
TURN=re.compile(r'绕.{0,10}(?:旋转|转动|回转|摆动)|可旋转|可转动|可回转|作旋转|铰接|转动副|revolute|rotat|pivot|hinge',re.I)
LINEAR=re.compile(r'拉出|抽出|移动|取出|滑出|插入|滑移|滑动|直线|平移|升降|伸缩|行程|抽拉|滑轨|脱出|拔出|slide|stroke|extract|travel|translat|prismatic',re.I)
NEG=re.compile(r'(?:不|无|禁止|不可|不能|未|防止).{0,7}(?:旋转|转动|转轴|回转|绕|移动)|(?:no|not|anti)[ -]?(?:pivot|rotat)',re.I)

class MotionError(ValueError):
    def __init__(self,row,why,title='需要核对运动方式'):
        label=str(row.get('label') or row.get('id') or '部件')[:84]
        message=label+'：'+why
        super().__init__(message)
        self.meta=dict(code='motion',title=title,part=label,feature=row.get('body'),
                       components=[row.get('id')],labels=[label],message=message,
                       direction=row.get('axis','fixed'),travel=str(row.get('travel','0'))[:80],
                       rotation_axis=row.get('rotation_axis','none'))

def validate(row,root,travel):
    axis=row.get('axis','fixed')
    rotation=row.get('rotation_axis','none')
    if axis not in ('fixed',*DIRECTIONS) or rotation not in ('none',*ROTATION):
        raise MotionError(row,'无法识别运动方向，请核对直线方向或转轴。')
    if root and (axis!='fixed' or rotation!='none' or abs(travel)>=1e-8):
        raise MotionError(row,'装配基准不能同时是相对运动件。')
    if rotation!='none' and axis!='fixed':
        raise MotionError(row,'转动和直线移动需要不同的连接关系，请分成两处接口。')
    if axis=='fixed' and abs(travel)>=1.e-8:
        raise MotionError(row,'给出了直线行程，但没有移动方向。')
    if axis!='fixed' and travel<=0:
        if travel==0 and TURN.search(str(row.get('joint',''))):
            raise MotionError(row,'转轴写进了直线方向，不能按零距离移动检查。','转动和直线行程混在了一起')
        raise MotionError(row,'沿 '+axis+' 移动的行程需要大于 0，已保留原值。','直线行程不成立')
    if rotation!='none' and not row.get('contact'):
        raise MotionError(row,'需要给出转轴经过的接口位置。')
    return rotation

def classify(row):
    """Recognize only a literal zero, not a parameter that currently happens to equal zero."""
    axis=row.get('axis','fixed')
    if axis not in DIRECTIONS or not row.get('parent') or not row.get('contact'):return
    if not re.fullmatch(r'[+-]?(?:0+(?:\.0*)?|\.0+)',str(row.get('travel','')).strip()):return
    turn=row.get('rotation_axis','none')
    joint=str(row.get('joint',''))
    if turn not in ('none',axis[-1]) or NEG.search(joint) or LINEAR.search(joint):return
    if turn=='none' and not TURN.search(joint):return
    stated={v.upper() for v in re.findall(r'(?:绕|沿|around)\s*[-+＋－]?\s*([xyz])(?:\s*轴|\b)',joint,re.I)}
    if re.search(r'竖轴|垂直轴|竖直轴|vertical axis',joint,re.I):stated.add('Z')
    if stated and stated!={axis[-1]}:return
    return axis[-1]

def correct(design,context):
    if not design.get('components') or design.get('manual_override') or design.get('joinery'):return None
    policy=design.get('interface_policy',{})
    if policy.get('locked'):return None
    scope=context.get('component_scope') or {}
    keep=set(design.get('retained',[]))|set(scope.get('keep',[]))
    for source in ('confirmed','pending','proposal_before_question'):
        keep.update(row.get('id') for row in (context.get(source) or {}).get('components',[])
                    if row.get('axis','fixed')!='fixed' and not classify(row))
    changed=[]
    out=deepcopy(design)
    for row in out['components'][1:]:
        turn=classify(row)
        if not turn or row['id'] in keep or (scope and row['id']!=scope.get('target')):continue
        changed.append(dict(id=row['id'],label=row['label'],axis=row['axis'],rotation_axis=turn))
        row.update(axis='fixed',rotation_axis=turn)
    if not changed:return None
    return out,changed

def connector_axis(direction):
    # Connector Z is the cross product of its two unit basis vectors.
    if direction in ('none','fixed','Z'):return ''
    i='XYZ'.index(direction[-1])
    x=tuple(int(j==(i+1)%3) for j in range(3))
    y=tuple((-1 if direction.startswith('-') else 1)*int(j==(i+2)%3) for j in range(3))
    return ', x_axis='+repr(x)+', y_axis='+repr(y)

def repair_hint(problem):
    if (problem.get('detail') or {}).get('code')!='motion':return ''
    return '先区分直线行程与转轴。正行程和已确认运动必须保留。旋转需实物轴孔与同轴间隙，不能用取出方向、相切或平贴代替。'

def describe(parts,bodies):
    """Collect context for one bounded repair request. These observations never grant a pass."""
    import solidproof as sp,fit_geometry as fg
    from design_kit import linkfit
    faces={k:linkfit.planes(b) for k,b in bodies.items()}
    fits=fg.coaxial({k:fg.sections(b) for k,b in bodies.items()})
    rows=[]
    for item in parts:
        key=item['id'];parent=item['parent']
        row=dict(id=key,body=item['body'],bounds=[round(v,4) for v in sp.bounds(bodies[key])])
        if parent:
            shared=linkfit.patches(faces[key],faces[parent],item['interface'])
            row['flat_candidate']=bool(shared)
            row['coaxial']=[dict(axis=v['axis'],depth=v['overlap_mm'],gap=v['radial_mm']) for v in fits
                            if {v['shaft'],v['bore']}=={key,parent}][:3]
            if not shared and not row['coaxial']:row['inspect']='没有找到可对接的正交平面或插入的轴孔，请检查支承和配合'
        rows.append(row)
    return rows

ROLLER=re.compile(r'脚轮|滚轮|车轮|万向轮|走轮|滑轮|导向轮|滑动轮|轮体|轮子|\b(?:casters?|wheels?|rollers?)\b',re.I)
HOLDER=re.compile(r'轴|杆|架|罩|轮套|支撑|支承|安装|轮座|盖|叉|螺|挡片|垫片|轮帽|shaft|bracket|fork|mount|cover|axle',re.I)

def rolling_parts(d,request):
    """Only named functional rollers, never an isolated part, axle or visual study."""
    if re.search('不(?:必|用|需要|要求).{0,6}(?:转|滚|动)|固定不动|不转动|静态|外观|一体打印|示意|只做.{0,5}轮|简模|不考虑运动',request):return []
    return [c['id'] for c in d.get('components',[])[1:]
            if ROLLER.search(c['label']) and not HOLDER.search(c['label'])]

def require_rolling(stats,ids):
    if not ids:return
    import assembly_check as ac
    rows={r['id']:r for r in stats['parts']}
    missing=[]
    for key in ids:
        if key not in rows:continue
        # A caster may be a wheel on a stationary axle, or the wheel can be a child of a fork.
        # Turning a fork about the vertical axis does not demonstrate rolling.
        wheel=rows[key];vertical=bool(re.search('脚轮|车轮|万向轮|走轮|caster',wheel['label'],re.I))
        def driven(p):
            k=p['id']
            if vertical and p['axis']=='Z':return False
            # The occurrence chain and measured rotation are decisive. A separate rolling
            # body might be labelled with a functional name or just a drawing number.
            parent=rows[k].get('parent')
            if not (k==key or parent==key or (parent in rows and rows[parent].get('parent')==key)):return False
            if vertical:
                low=min(row['bounds'][2] for row in stats['parts'])
                return rows[k]['bounds'][2]<=low+.05
            return k==key or not HOLDER.search(rows[k]['label'])
        if not any(driven(s) for s in stats['spins']):missing.append(key)
    if not missing:return
    first=rows[missing[0]]
    names=[rows[k]['label'] for k in missing]
    note='、'.join(names[:3])+('等' if len(names)>3 else '')+'没有测到轮体绕轴转动。请检查轮叉、独立轮体和轴孔，不能把轮子与支架合成一体。'
    raise ac.Clash(note,dict(code='missing_rotation',title='轮体不能独立转动',method='pivot',
                  components=missing,labels=names,feature=first['body'],part=first['label'],message=note))
