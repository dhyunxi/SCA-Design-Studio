"""Suggest parametric spans for an uncommitted assembly, without fitting measurements.

Project each occurrence on the requested world axes. Parameters are symbols,
never substitutes for measured lengths. A cut/round can shorten the stock, so
the result is only a candidate. It must pass estimates.prove and real builds.
"""
import ast, math
from functools import lru_cache
import geometry, criteria
from design_kit import rulebook

def add(*items):
    out={}
    for item in items:
        for k,v in item.items():out[k]=out.get(k,0.)+v
    return {k:geometry.numeric(v) for k,v in out.items() if abs(v)>1e-11}

def mul(x,m):return {k:v*m for k,v in x.items() if v*m}
def constant(x):
    if set(x)-{''}:raise ValueError('nonconstant')
    return x.get('',0.)
def vec(x):return tuple(0. if abs(i)<1e-12 else round(i,13) for i in x)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def project(a,b):return add(*(mul(x,y) for x,y in zip(a,b)))
def unit(a):
    n=math.sqrt(dot(a,a))
    return vec(x/n for x in a)
def fmt(x):
    terms=[]
    for k,v in sorted(x.items(),key=lambda item:(item[1]<0,not item[0],item[0])):
        mag=format(abs(v),'.12g')
        factor=(('' if mag=='1' else mag+'*')+k) if k else mag
        terms.append(('-' if v<0 else '+' if terms else '')+factor)
    return ''.join(terms) or '0'

def candidates(d,axes):
    """Unsupported SCA operations, curved formulae and long envelopes go to the repair agent."""
    values=criteria.parameters(d)
    features={f['id']:ast.parse(f['expr'],mode='eval').body for f in d['features']}
    def scalar(n):
        if isinstance(n,ast.Name) and n.id in values:return {n.id:1.}
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.USub,ast.UAdd)):
            return mul(scalar(n.operand),-1 if isinstance(n.op,ast.USub) else 1)
        if isinstance(n,ast.BinOp):
            a,b=scalar(n.left),scalar(n.right)
            if isinstance(n.op,ast.Add):return add(a,b)
            if isinstance(n.op,ast.Sub):return add(a,mul(b,-1))
            if isinstance(n.op,ast.Mult):
                return mul(b,constant(a)) if not set(a)-{''} else mul(a,constant(b))
            if isinstance(n.op,ast.Div):return mul(a,1/constant(b))
        return {'':geometry.parse(ast.unparse(n),set(),{})[2]}
    def xyz(n):
        if not isinstance(n,(ast.Tuple,ast.List)) or len(n.elts)!=3:raise ValueError('vector')
        return tuple(map(scalar,n.elts))
    def direction(n):return unit(tuple(map(constant,xyz(n))))
    origin=ast.parse('(0,0,0)',mode='eval').body
    up=ast.parse('(0,0,1)',mode='eval').body
    budget=4096
    @lru_cache(maxsize=1024)
    def support(key,u):
        nonlocal budget
        budget-=1
        if budget<0:raise ValueError('complexity')
        n=features[key]
        if isinstance(n,ast.Name):return support(n.id,u)
        if not isinstance(n,ast.Call) or not isinstance(n.func,ast.Attribute):raise ValueError('primitive')
        fn=n.func.attr;args=n.args;kw={k.arg:k.value for k in n.keywords}
        def arg(i,k,default=None):
            if i<len(args):return args[i]
            if k in kw:return kw[k]
            if default is not None:return default
            raise ValueError('missing argument')
        if fn=='union_rsolid':
            out=[]
            for item in args:
                out.extend(support(item.id,u))
                if len(out)>256:raise ValueError('too many bounds')
            return out
        if fn in ('fillet_rsolid','cut_rsolid','chamfer_rsolid'):
            return support(arg(0,'solid').id,u)
        if fn=='make_box_rsolid':
            p=xyz(arg(3,'bottom_face_center',origin))
            return [add(project(p,u),mul(scalar(arg(0,'width')),abs(u[0])/2),
                        mul(scalar(arg(1,'height')),abs(u[1])/2),mul(scalar(arg(2,'depth')),max(u[2],0)))]
        if fn=='make_sphere_rsolid':
            return [add(project(xyz(arg(1,'center',origin)),u),scalar(arg(0,'radius')))]
        if fn=='make_cylinder_rsolid':
            v=dot(u,direction(arg(3,'axis',up)))
            return [add(project(xyz(arg(2,'bottom_face_center',origin)),u),
                        mul(scalar(arg(0,'radius')),math.sqrt(max(0,1-v*v))),
                        mul(scalar(arg(1,'height')),max(v,0)))]
        if fn=='translate_shape':
            offset=project(xyz(arg(1,'vector')),u)
            return [add(q,offset) for q in support(arg(0,'shape').id,u)]
        if fn=='mirror_shape':
            pivot=xyz(arg(1,'plane_origin'));axis=direction(arg(2,'plane_normal'))
            local=vec(x-2*dot(u,axis)*y for x,y in zip(u,axis))
        elif fn=='rotate_shape':
            pivot=xyz(arg(3,'origin',origin));axis=direction(arg(2,'axis',up))
            angle=math.radians(constant(scalar(arg(1,'angle'))))
            c,s=math.cos(angle),math.sin(angle)
            local=vec(c*u[i]+s*(u[i-2]*axis[i-1]-u[i-1]*axis[i-2])+
                      (1-c)*dot(u,axis)*axis[i] for i in range(3))
        else:raise ValueError('unhandled SCA operation')
        offset=project(pivot,[x-y for x,y in zip(u,local)])
        return [add(q,offset) for q in support(arg(0,'shape').id,local)]

    def side(u):
        choices={}
        for occ in d['components']:
            pos=project([scalar(ast.parse(x,mode='eval').body) for x in occ['position']],u)
            for item in support(occ['body'],u):
                row=add(item,pos)
                choices[fmt(row)]=row
        # Retain competing extrema as max(...) so another part can become
        # limiting after an edit. Prune only when dominated over the entire
        # +/- 10% parameter box. Actual verification still runs on each edit.
        def value(q):return sum(v*values.get(k,1.) for k,v in q.items())
        def dominated(q,other):
            diff=add(q,mul(other,-1))
            radius=sum(abs(v*values[k])*.10 for k,v in diff.items() if k)
            return value(diff)+radius<-1e-8
        keep=[]
        for expr in sorted(choices,key=lambda k:-value(choices[k])):
            if not any(dominated(choices[expr],choices[k]) for k in keep):keep.append(expr)
            if len(keep)>32:raise ValueError('large envelope')
        return keep[0] if len(keep)==1 else 'max('+','.join(sorted(keep))+')'

    out=[]
    for axis in axes:
        u=tuple(int(i==axis) for i in 'xyz')
        high=side(u);low=side(tuple(-x for x in u))
        target='2*('+high+')' if high==low else '('+high+')+('+low+')'
        geometry.text(target,rulebook.SPAN)
        out.append(dict(metric=axis,target=target))
    return out

def propose(d,axes,report):
    if not axes or len(d.get('components',[]))<2:return
    wrong=report['wrong_extents']
    if any(abs(q['target']-q['measured'])>.10*abs(q['measured']) for q in wrong.values()):return
    try:
        terms=candidates(d,axes)
        return dict(action='derive',extents=terms)
    except (AttributeError,ArithmeticError,KeyError,TypeError,ValueError,IndexError,SyntaxError,RecursionError):
        return
