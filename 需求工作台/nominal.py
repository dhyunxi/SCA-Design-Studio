"""Bind a stated physical size to an in-place gauge independent of any modeled allowance.

Only a directly traceable length with a simple unit conversion is accepted.
The proposed pose is still an assumption. Neither loading nor elastic motion is inferred.
"""
import re,ast
from copy import deepcopy

DIAMETER=re.compile(r'直径|外径|线径|内径|轴径|杆径|管径|[Øφ⌀]|diameter|\bdiam\b',re.I)
INTERFERENCE=re.compile(r'过盈|压配|压紧量|预紧|预压|弹性夹紧|interference fit|press.fit|preload',re.I)
PARTIAL=re.compile(r'局部|抽查|取样|部分截面|余隙|缝隙|收口|间隙带|避开|倒角|局部截面|中心线|入口处|中央通道|探针|sample|partial',re.I)
def source(p):
    return (p.get('origin') in ('request','reference','manual','spec') or
            p.get('prior_origin') in ('request','reference','manual','spec')) and p.get('unit') in ('mm','毫米')

def coefficient(node,key):
    # Only accept + - * / by explicit constants. Do not infer shape intent from close numbers.
    if isinstance(node,ast.Constant) and type(node.value) in (float,int):return 0.,float(node.value)
    if isinstance(node,ast.Name):return (1.,0.) if node.id==key else (0.,None)
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
        scale=-1 if isinstance(node.op,ast.USub) else 1
        a,b=coefficient(node.operand,key)
        return scale*a,None if b is None else scale*b
    if not isinstance(node,ast.BinOp):raise ValueError('nonlinear')
    a,b=coefficient(node.left,key);c,d=coefficient(node.right,key)
    if isinstance(node.op,(ast.Add,ast.Sub)):
        k=-1 if isinstance(node.op,ast.Sub) else 1
        return a+c*k,None if b is None or d is None else b+d*k
    if isinstance(node.op,ast.Mult):
        if a and (c or d is None) or c and b is None:raise ValueError('nonlinear')
        return a*(d or 0)+c*(b or 0),None if b is None or d is None else b*d
    if isinstance(node.op,ast.Div) and not c and d:
        return a/d,None if b is None else b/d
    raise ValueError('nonlinear')

def fit_expression(expr,params,stated,factor=1.):
    from geometry import parse
    _,refs,value=parse(expr,set(params),params)
    tree=ast.parse(expr,mode='eval').body
    relevant=[]
    for k in set(refs)&stated.keys():
        c,_=coefficient(tree,k)
        if abs(c)>1e-9:relevant.append((k,c))
    if len(relevant)!=1:return None
    key,c=relevant[0]
    if abs(c-factor)>1e-9 or params[key]<=0:return None
    expected=params[key]*factor
    # A hand-picked local cylinder, rib or clearance strip is not an entire part.
    if not .75*expected<=value<=1.25*expected:return None
    return key

def derive(rule,params,stated):
    from criteria import normalized,numbers
    r=normalized(rule)
    if r['option'] or PARTIAL.search(r['label']):return
    kind=r['kind']
    if kind not in ('clear_cylinder','clear_box','clear_ring'):return
    nums,_=numbers(r,params);e=list(r['values']);keys=[];dist=[]
    if kind=='clear_cylinder':
        k=fit_expression(e[3],params,stated,.5)
        if not k or not DIAMETER.search(stated[k]['label']+' '+stated[k].get('evidence','')):return
        if re.search('孔径|孔直径|攻丝|螺纹|底孔|内径',stated[k]['label']):return
        keys=[k];dist=[2*nums[3]]
        e[3]=k+'/2'
    if kind=='clear_ring':
        a,b=[fit_expression(e[i],params,stated,.5) for i in (3,4)]
        width=fit_expression(e[5],params,stated)
        if not all([a,b,width]) or len({a,b,width})!=3:return
        if not re.search(r'内径|内孔|inner',stated[a]['label'],re.I) or not re.search(r'外径|外圆|outer',stated[b]['label'],re.I):return
        keys=[a,b,width];dist=[2*nums[3],2*nums[4],nums[5]]
        e[3:]=[a+'/2',b+'/2',width]
    if kind=='clear_box':
        for i in range(3):
            start,end=e[i],e[i+3]
            k=fit_expression('('+end+')-('+start+')',params,stated)
            if not k:continue
            keys.append(k);dist.append(nums[i+3]-nums[i])
            center='(('+start+')+('+end+'))/2'
            e[i]=center+'-'+k+'/2';e[i+3]=center+'+'+k+'/2'
        if len(set(keys))!=len(keys) or len(keys)<2:return
    # The independent rule has its own name and unshrunk sizes. Never overwrite a user rule.
    label=('按原尺寸试放 · '+r['label'])[:112]
    item=normalized(dict(r,label=label,values=e))
    return dict(rule=item,parameters=keys,source_mm=[params[k] for k in keys],
                proposed_mm=[round(x,6) for x in dist],pose='proposal',size_basis='stated',
                restored=any(abs(params[k]-q)>1e-6 for k,q in zip(keys,dist)))

def attach(d,ctx):
    from criteria import parameters
    stated={p['id']:p for p in d.get('parameters',[]) if source(p)}
    if not stated:return
    inputs=[ctx.get('request',''),(ctx.get('open_brief') or {}).get('request','')]
    if INTERFERENCE.search(' '.join(inputs)):return
    values=parameters(d);items=[]
    for probe in d.get('probes',[])[:40]:
        try:item=derive(probe,values,stated)
        except (ValueError,SyntaxError,TypeError,KeyError,ArithmeticError,RecursionError):continue
        if item and item not in items:items.append(item)
    if items:d['fit_checks']=items

def inspect(design,shape):
    import criteria
    params=criteria.parameters(design)
    rows=[]
    for item in design.get('fit_checks',[]):
        row=criteria.result(item['rule'],params,shape)
        row['source']='nominal'
        row['gauge_mm']=[params[k] for k in item['parameters'] if k in params]
        row['restored']=item['restored']
        row['pose']='proposal'
        if row['gauge_mm']:
            size=' × '.join('%g'%x for x in row['gauge_mm'])+' mm'
            row['message']='按 '+size+' 试放，'+row['message']
        rows.append(row)
    return rows

def candidates(design,ctx,rules,failed):
    """One fresh, unconfirmed offset within its own range. Never move a gauge to get a pass."""
    if not failed or ctx.get('confirmed') or ctx.get('pending') or ctx.get('on_canvas'):return
    import criteria
    frozen=set(ctx.get('locked') or {})|set(rules.get('limits',{}))
    for probe in design.get('fit_checks',[]):
        _,refs=criteria.numbers(probe['rule'],criteria.parameters(design))
        frozen.update(refs)
    for p in design['parameters']:
        k=p['id'];band=p.get('trial_range')
        if (k in frozen or p.get('origin')!='suggested' or p.get('unit')!='mm' or
            not band or len(band)!=3 or not re.search(r'余量|间隙|让位量|clearance',p['label']+' '+k,re.I)):continue
        old=p['value'];step=band[2]
        if step<=0 or old<0 or old>=band[1]:continue
        for i in range(1,4):
            change=round(old+step*i,8)
            if change>band[1]+1.e-8 or change-old>1.0:break
            test=deepcopy(design)
            item=next(x for x in test['parameters'] if x['id']==k)
            item.update(value=change,evidence='按原尺寸试放，局部增大预留空间。')
            yield test,dict(parameter=k,label=p['label'],previous=old,value=change)
        break

