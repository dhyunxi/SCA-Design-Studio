"""Evidence for a set of supports fastened to an external datum, guided by the same slider."""
import re
from itertools import product

TOL=.001
HOST=re.compile(r'门|窗|墙|壁挂|柜体|抽屉|机架|台面|工作台|机床|外部安装面|door|frame|wall|cabinet|bench|drawer',re.I)
FIX=re.compile(r'安装|固定|装到|装在|螺钉|螺丝|装于|锁在|固定座|紧固|墙面|底板|mount|fasten|screw|fix',re.I)

def applicable(request):
    return bool(HOST.search(request) and FIX.search(request) and not re.search('不(?:用|需|要|许).{0,4}(?:打孔|开孔|安装|固定)|免打孔',request))

def drilled_faces(name,profile,boxes,shapes):
    from .linkfit import planes
    # A pair of distinct circular inside walls must open at the same actual outer plane.
    result={}
    for axis,at,sign,_ in planes(shapes[name]):
        if abs(at-boxes[name][axis+(3 if sign>0 else 0)])>TOL:continue
        holes={tuple(round(n,4) for n in p['center']) for p in profile[name]
               if p['index']==axis and p['inside'] and not p['tapered'] and p['hi']-p['lo']>.1
               and abs(at-p['hi' if sign>0 else 'lo'])<=TOL}
        if len(holes)>=2:result[axis,sign,at]=len(holes)
    return result

def shared(a,b,by,bodies,boxes,profile,policy):
    """Missing external door/panel geometry is never counted as a joint between these parts."""
    if not policy.get('external_support') or policy.get('uniform') or policy.get('manual'):return
    if any(by[k]['axis']!='fixed' or by[k].get('rotation_axis','none')!='none' for k in (a,b)):return
    if any(not FIX.search(by[k]['meaning']) for k in (a,b)):return
    candidates=[p for p in by.values() if p['axis']!='fixed' and p['travel']>TOL]
    if not candidates:return
    from .linkfit import blocked_across
    from assembly_check import move
    from solidproof import bounds
    left,right=(drilled_faces(k,profile,boxes,bodies) for k in (a,b))
    for (axis,sign,at),(ax,sg,t) in product(left,right):
        if (ax,sg)!=(axis,sign) or abs(t-at)>TOL:continue
        for slider in candidates:
            i='XYZ'.index(slider['axis'][-1])
            if i==axis:continue
            vec=[0.]*3
            vec[i]=slider['travel']*(-1 if slider['axis'].startswith('-') else 1)
            source=bodies[slider['id']]
            for end,body in enumerate((source,move(source,vec))):
                bb=bounds(body)
                if not all(blocked_across(body,bodies[k],bb,boxes[k],i) for k in (a,b)):continue
                # Placement evidence only. The full motion checker below must still clear the
                # entire stroke (including any endpoint interference) against every support.
                holes=[left[axis,sign,at],right[ax,sg,t]]
                return dict(kind='external_support',axis='XYZ'[axis],plane_mm=at,mounts=holes,
                            driver=slider['id'],pose='end' if end else 'start',
                            summary=f"分开安装 · 两侧分别 {holes[0]}、{holes[1]} 孔 · {slider['label']}可穿入两座")
