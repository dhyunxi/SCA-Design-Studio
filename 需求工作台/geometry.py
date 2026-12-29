"""Compile a typed proposal to a SimpleCAD marimo notebook. Only whitelisted expressions enter cells."""
import ast,keyword,hashlib,json,math,re,subprocess,sys,os,time,operator,struct
from pathlib import Path
from design_kit import rulebook
from cad import HERE,sca_command,V
from capabilities import OPS,examine,PreflightError,SDK
QL={'edges','faces','prop','and_','or_','not_'}
FUN=dict(abs=abs,int=int,float=float,min=min,max=max)
MATH={'radians','sqrt','sin','cos','tan','degrees','atan2'}
BIN={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}
RESERVED=set(FUN)|{'app','scad','ql','math','marimo','product_item','print','__name__'}
def demand(ok,msg):
    if not ok:raise ValueError(msg)

def text(s,n=500):
    demand(isinstance(s,str) and 0<len(s.strip())<=n,'表达式或字段长度不符合要求')
    return s.strip()

def valid_id(s,known):
    demand(re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,55}',s) and s not in RESERVED|known and not keyword.iskeyword(s),'标识符重复或无效 '+s[:60])

def numeric(x):
    demand(type(x) in (int,float) and -1e12<=x<=1e12,'数值无效或超出范围')
    return x

def parse(expr,known,values=None):
    """Validate calls and dependencies. For measurements, compute scalars without eval."""
    node=ast.parse(text(expr,rulebook.EXPR),mode='eval').body
    demand(sum(1 for _ in ast.walk(node))<=rulebook.NODES,'请将过长的操作拆为多个特征')
    deps=set()
    calc=values is not None
    def read(t):
        if isinstance(t,ast.Name) and t.id in known:
            deps.add(t.id)
            return values[t.id] if calc else None
        if isinstance(t,ast.Constant):
            if not calc and (type(t.value)==bool or (type(t.value)==str and len(t.value)<160)):return
            return numeric(t.value)
        if isinstance(t,ast.UnaryOp) and type(t.op) in (ast.USub,ast.UAdd):
            v=read(t.operand)
            if calc:return -v if type(t.op)==ast.USub else v
            return
        if isinstance(t,ast.BinOp) and type(t.op) in (*BIN,ast.Pow):
            if isinstance(t.op,ast.Pow):
                demand(isinstance(t.right,ast.Constant) and t.right.value in (2,3),'只支持二次、三次方')
            demand(not any(isinstance(v,(ast.List,ast.Tuple)) or isinstance(v,ast.Constant) and isinstance(v.value,str) for v in (t.left,t.right)),'不支持字符串或列表运算')
            a,b=read(t.left),read(t.right)
            if calc:return numeric(BIN.get(type(t.op),operator.pow)(a,b))
            return
        if isinstance(t,ast.Attribute) and isinstance(t.value,ast.Name) and t.value.id=='math' and t.attr=='pi':
            return math.pi
        if isinstance(t,(ast.Tuple,ast.List)) and not calc:
            for q in t.elts:read(q)
            return
        if isinstance(t,ast.Call):
            f=t.func
            fn=None
            if isinstance(f,ast.Name) and f.id in FUN:fn=FUN[f.id]
            elif isinstance(f,ast.Attribute) and isinstance(f.value,ast.Name) and f.value.id=='math' and f.attr in MATH:
                fn=getattr(math,f.attr)
            elif not calc and isinstance(f,ast.Attribute):
                if isinstance(f.value,ast.Name) and (f.value.id=='scad' and f.attr in OPS or f.value.id=='ql' and f.attr in QL):pass
                elif isinstance(f.value,ast.Call) and f.attr in ('where','exactly','at_least','take'):read(f.value)
                else:raise ValueError('未开放的 SDK 操作 '+ast.unparse(f)[:100])
            else:raise ValueError('仅接受 SCA 操作与尺寸公式。未识别 '+ast.unparse(f)[:68]+'，请检查嵌套操作与函数名。')
            for k in t.keywords:
                demand(not calc and k.arg and not k.arg.startswith('_'),'无效参数名')
                read(k.value)
            args=[read(q) for q in t.args]
            if calc:return numeric(fn(*args))
            if isinstance(f,ast.Attribute) and 'pattern_rsolidlist' in f.attr:
                count=next((k.value for k in t.keywords if k.arg=='count'),None)
                if count is None:
                    pos=3 if f.attr.startswith('radial') else 2
                    demand(len(t.args)>pos,'阵列缺少数量 count')
                    count=t.args[pos]
                demand(not any(isinstance(n,ast.Attribute) and getattr(n.value,'id','') in ('scad','ql') for n in ast.walk(count)),'阵列数量必须为数值')
            return
        raise ValueError('不支持的表达式或未知引用 '+ast.unparse(t)[:100])
    out=read(node)
    return ast.unparse(node),sorted(deps),out

def parameter_unit(p):
    unit={'mm':'mm','°':'deg','deg':'deg','度':'deg','毫米':'mm','个':'1','件':'1','处':'1','':'1','1':'1'}.get(p['unit'])
    demand(unit,'尺寸必须转换为 mm、度或数量')
    return unit

def compile_design(d, graph=None, *, _leaf=False):
    demand(not d['questions'],'请先回答尚未确定的要求')
    params=d['parameters'];features=d['features']
    demand(0<len(features)<=rulebook.MAX_FEATURES and len(params)<=rulebook.MAX_PARAMS,'要求 1–96 个建模特征，最多 80 个参数')
    known=set();values={};rows=[]
    for a in params:
        k=text(a['id']);valid_id(k,known)
        v=numeric(a['value']);demand(abs(v)<=100000,'参数绝对值最大为 100000')
        if a['unit'] in ('个','件','处') or k.endswith('count'):demand(1<=v<=150 and v==int(v),'数量必须为 1 至 150 之间的整数')
        known.add(k);values[k]=v
        u=parameter_unit(a)
        unit=f', unit="{u}"'
        rows.append(f"    {k} = scad.var({k!r}, {float(v)!r}, comment={text(a['label'],100)!r}{unit})")
    src=['# /// script','# requires-python = ">=3.10"','# dependencies = ["simplecadapi"]','#','# [tool.simplecadapi]','# id = "studio-part"','# revision = "1.0.0"','# ///','import marimo','app = marimo.App()','','with app.setup:','    import math','    import simplecadapi as scad','    from simplecadapi import ql','']
    # SCA overrides a whole parameter cell. Keep every public dimension addressable on its own.
    for key,line in zip(values,rows):
        src+=['@app.cell','def _():',f'    # ---- params: {key} ----',line,f'    return ({key},)','']
    for i,item in enumerate(features):
        k=text(item['id']);valid_id(k,known)
        try:expr,dependencies,_=parse(item['expr'],known)
        except (ValueError,SyntaxError,ArithmeticError) as problem:
            error=ValueError('「'+str(item.get('label',k))[:84]+'」'+str(problem)[:250])
            error.problem=dict(code='expression',feature=k,part=item.get('label',k),message=str(error))
            raise error from problem
        for n in ast.walk(ast.parse(expr,mode='eval')):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and 'pattern_rsolidlist' in n.func.attr:
                cnt=next((kw.value for kw in n.keywords if kw.arg=='count'),None)
                if cnt is None:cnt=n.args[3 if n.func.attr.startswith('radial') else 2]
                val=parse(ast.unparse(cnt),set(values),values)[2]
                demand(1<=val<=150 and int(val)==val,'阵列数量必须为 1 至 150 之间的整数')
        op=('subtract' if 'cut_rsolid' in expr else 'add' if 'union_rsolid' in expr else 'modify' if i else 'build')
        src+=['@app.cell','def _('+', '.join(dependencies)+'):',f'    # ---- feature: {k} ({op}) ----',f'    {k} = {expr}',f'    return ({k},)','']
        known.add(k)
    src+=['@app.cell',f'def _({k}):',f'    product_item = scad.Part(part_id="studio-part", body={k}, name={text(d["title"],120)!r})','    return (product_item,)','','if __name__ == "__main__":','    app.run()','']
    expected={}
    for a in d['checks']:
        metric=a['metric'];demand(metric in ('x','y','z','volume','hole_count') and metric not in expected,'检查项无效或重复')
        expected[metric]=numeric(parse(a['target'],set(values),values)[2])
    demand(_leaf or any(x in expected for x in 'xyz'),'缺少外形验收尺寸，请补充尺寸后重新生成')
    details=examine(d,parse)
    if graph is not None:graph.update(details)
    if d.get('components'):
        import assembly
        demand('id' not in values,'请不要将装配的尺寸命名为 id。')
        return assembly.sources(d,graph)[0],expected
    return '\n'.join(src),expected

def inspect_step(path,folder,expect):
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    reader=STEPControl_Reader()
    demand(reader.ReadFile(str(path))==IFSelect_RetDone and reader.TransferRoots(),'STEP 无法读取')
    shape=reader.OneShape()
    report=mesh_shape(shape,folder/'mesh.bin',expect)
    report['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    return report

def mesh_shape(shape,path,expect=None,*,preview=False,auxiliary=False,diagnostic=False,components=None):
    if str(V) not in sys.path:sys.path.insert(0,str(V))
    from measure_plate import bounds,children
    import bores
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRep import BRep_Tool
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE,TopAbs_SOLID,TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from OCP.TopLoc import TopLoc_Location
    expect=expect or {}
    if not auxiliary and not diagnostic:
        demand(BRepCheck_Analyzer(shape).IsValid() and len(list(children(shape,TopAbs_SOLID)))==(len(components) if components else 1),
               '装配件数量或有效性异常。' if components else '没有得到一个有效的连续实体')
    bbox=bounds(shape)
    p=GProp_GProps();BRepGProp.VolumeProperties_s(shape,p)
    actual={key:round(bbox[i+3]-bbox[i],6) for i,key in enumerate('xyz')}
    actual.update(volume=round(p.Mass(),6),hole_count=0)
    if diagnostic:
        demand(preview,'异常图只可用于临时预览')
        del actual['volume']
    else:demand(actual['volume']>0,'实体体积必须大于 0')
    mesh=BRepMesh_IncrementalMesh(shape,0.14 if preview else 0.07,False,0.24 if preview else 0.18,True)
    demand(mesh.IsDone(),'STEP 三角化失败')
    faces=[];buf=bytearray()
    ownership=iter(k for k,body in (components or {}).items() for _ in children(body,TopAbs_FACE))
    for raw in children(shape,TopAbs_FACE):
        f=TopoDS.Face_s(raw);s=BRepAdaptor_Surface(f);rev=f.Orientation()==TopAbs_REVERSED
        loc=TopLoc_Location();t=BRep_Tool.Triangulation_s(f,loc)
        demand(t is not None,'几何面无法显示')
        r={'id':len(faces)+1,'type':str(s.GetType()).split('_')[-1],'bbox':[round(x,4) for x in bounds(f)],'count':t.NbTriangles()}
        if components:r['component']=next(ownership)
        if s.GetType()==GeomAbs_Cylinder:
            c=s.Cylinder()
            inner=bores.inward(f,c) and s.LastUParameter()-s.FirstUParameter()>=2*math.pi-1.e-5
            if inner:actual['hole_count']+=1
            r.update(type='内圆柱面' if inner else '圆柱面',diameter=round(2*c.Radius(),5),
                     axis=[round(x,5) for x in c.Axis().Direction().Coord()])
        elif s.GetType()==GeomAbs_Plane:r.update(type='平面')
        transform=loc.Transformation()
        points=[None]+[struct.pack('<fff',*t.Node(i).Transformed(transform).Coord()) for i in range(1,t.NbNodes()+1)]
        for i in range(1,t.NbTriangles()+1):
            a,b,c=t.Triangle(i).Get()
            buf.extend(points[a]+points[c if rev else b]+points[b if rev else c])
        demand(len(buf)<90000000,'模型显示网格过大，请简化重复特征')
        faces.append(r)
    for k,v in expect.items():
        tol={'hole_count':0,'volume':max(0.1,abs(v)*1e-5)}.get(k,.05)
        demand(abs(actual[k]-v)<=tol,f'{k} 核对失败，目标 {v:g}，STEP 实测 {actual[k]:g}')
    path.write_bytes(buf)
    return dict(solids=(len(components) if components else 1) if not diagnostic else None,valid=not diagnostic,actual=actual,expected=expect,bores={} if auxiliary or diagnostic else bores.inspect(shape),faces=faces,
                bounds=[round(float(x),7) for x in bbox])

def build(d,folder,progress=lambda _:None,watch=lambda p:None,*,rules=None,references=(),force=False):
    import execution,criteria
    graph={}
    src,expected=compile_design(d,graph)
    criteria.precheck(d,rules or {})
    return execution.produce(d,folder,progress,watch,src,expected,(rules or {}).get('targets',[]),references,force,(rules or {}).get('obligations',[]))
