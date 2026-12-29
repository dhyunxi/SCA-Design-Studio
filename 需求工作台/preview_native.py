"""Temporary geometry only. No notebook, STEP, history or adoption result is produced here."""
from pathlib import Path
from time import perf_counter
import ast
import json
import math
import operator
import re

import simplecadapi as scad
from simplecadapi import ql

import criteria
import geometry
import solidproof as sp
from geometry import demand


class FeatureFailure(ValueError):
    """Expose a measurement if SCA supplied one. Keep CLI internals and local paths private."""
    def __init__(self,f,exc):
        raw=str(exc)
        gap=re.search(r'(?:min_gap:\s*|nearest detected gap is )([0-9.eE+-]+)\s*mm',raw)
        title='这一步未能生成实体'
        detail='请检查这一处的尺寸和引用对象。'
        code='construction'
        if isinstance(exc,scad.UnitValidationError):
            code='units';title='尺寸公式的单位不一致'
            detail='请检查相加减的量是否同为长度或同为角度。两个长度相除是比例，不能直接作为长度。'
        elif 'separated solids' in raw:
            title='需要相接的部位分开了';code='separated'
            detail=('最近相距 '+gap[1]+' mm。' if gap else '')+'检查两部分的位置和连接尺寸。'
        elif 'cut_rsolid' in f['expr']:
            detail='检查切除范围，确认切除后仍有连在一起的材料。'
        elif 'union_rsolid' in f['expr']:
            detail='检查两部分是否相连，能否合成一个实体。'
        elif 'loft_rsolid' in f['expr']:
            detail='检查截面的顺序、方向和过渡，必要时分段连接。'
        elif 'fillet_rsolid' in f['expr'] or 'chamfer_rsolid' in f['expr']:
            detail='检查所选边和相邻空间，尝试更小的过渡尺寸。'
        self.problem=dict(code=code,title=title,feature=f['id'],part=f['label'],message=detail)
        if code=='units':self.problem['reason']=raw[:200]
        self.diagram=None
        if code=='separated':
            points=re.findall(r'closest_point_[ab]:\s*\(([0-9.eE+, \-]+)\)\s*mm',raw)
            if len(points)==2:
                try:
                    pair=[[float(v) for v in point.split(',')] for point in points]
                    if all(len(x)==3 and all(math.isfinite(n) for n in x) for x in pair):self.problem['points']=pair
                except ValueError:pass
        super().__init__('「'+f['label']+'」'+title+'。'+detail)


def replay(d,notices=None,assembly_data=None,*,typed=False,observe=None,branch=None,part_only=False):
    """Rehearsal uses SCA's dimensioned variables, just like the exported notebook."""
    _,expected=geometry.compile_design(d,_leaf=part_only)
    env={p['id']:float(p['value']) for p in d['parameters']}
    if typed:
        env={p['id']:scad.var(p['id'],float(p['value']),unit=geometry.parameter_unit(p)) for p in d['parameters']}
    def checked(v):
        if typed and isinstance(v,(scad.Var,scad.Expr)):
            geometry.numeric(float(v))
            return v
        return geometry.numeric(v)
    boxes={}
    def value(node):
        if isinstance(node,ast.Name):return env[node.id]
        if isinstance(node,ast.Constant):return node.value
        if isinstance(node,(ast.Tuple,ast.List)):
            return (tuple if isinstance(node,ast.Tuple) else list)(map(value,node.elts))
        if isinstance(node,ast.Attribute) and node.attr=='pi':return math.pi
        if isinstance(node,ast.UnaryOp):
            x=value(node.operand)
            return -x if isinstance(node.op,ast.USub) else x
        if isinstance(node,ast.BinOp):
            fn=geometry.BIN.get(type(node.op),operator.pow)
            x=checked(value(node.left));y=checked(value(node.right))
            return checked(fn(x,y))
        demand(isinstance(node,ast.Call),'该构造暂时不能直接预览。')
        f=node.func
        if isinstance(f,ast.Name):
            fn=geometry.FUN[f.id]
        elif isinstance(f.value,ast.Name):
            lib,allow={'scad':(scad,geometry.OPS),'math':(math,geometry.MATH),'ql':(ql,geometry.QL)}[f.value.id]
            demand(f.attr in allow,'预览无法识别该建模操作。')
            fn=getattr(lib,f.attr)
        else:
            demand(f.attr in ('where','exactly','at_least','take'),'仅支持选择几何的查询。')
            fn=getattr(value(f.value),f.attr)
        return fn(*(value(x) for x in node.args),**{k.arg:value(k.value) for k in node.keywords})
    for f in d['features']:
        if branch is not None and f['id'] not in branch:continue
        try:
            node=ast.parse(f['expr'].strip(),mode='eval').body
            shape=value(node)
            if (notices is not None and isinstance(node,ast.Call) and ast.unparse(node.func)=='scad.cut_rsolid'
                    and node.args and isinstance(node.args[0],ast.Name) and isinstance(shape,scad.Solid)):
                stock=env[node.args[0].id]
                if isinstance(stock,scad.Solid):
                    before=sp.volume(stock.wrapped)
                    if before>sp.EPS and abs(before-sp.volume(shape.wrapped))<=max(sp.EPS,before*1e-9):
                        notices.append(dict(code='unchanged_cut',part=f['label'],feature=f['id'],
                            title='切除前后体积没有明显变化',message='检查切除工具是否落在材料内。'))
            env[f['id']]=shape
            if observe is not None:observe[f['id']]=shape
        except Exception as exc:
            failed=FeatureFailure(f,exc)
            if observe is not None:
                from cad_probe import exception_text
                failed.problem['kernel']=exception_text(exc)
            if failed.problem['code']=='separated' and isinstance(node,ast.Call):
                operands=[env[n.id] for n in node.args if isinstance(n,ast.Name) and isinstance(env.get(n.id),scad.Solid)]
                if len(operands)==len(node.args) and len(operands)>1:
                    from OCP.TopoDS import TopoDS_Compound
                    from OCP.BRep import BRep_Builder
                    builder=BRep_Builder();shape=TopoDS_Compound();builder.MakeCompound(shape)
                    for operand in operands:builder.Add(shape,operand.wrapped)
                    failed.diagram=shape
                    failed.problem['diagram']='operands'
            raise failed from None
        try:
            raw=shape.wrapped
            boxes[f['id']]=[round(x,6) for x in sp.bounds(raw)]
        except Exception:
            # Sets of selected edges and pattern lists have no single geometric extent.
            pass
    if branch is not None:return None,boxes,expected
    if d.get('components'):
        import assembly,assembly_check as ac
        rows=assembly.layout(d)[0]
        installed={}
        for row in rows:
            part=env.get(row['body'])
            demand(isinstance(part,scad.Solid),row['label']+' 的最后一步尚未得到独立实体。')
            installed[row['id']]=ac.move(part.wrapped,row['origin'])
        if assembly_data is not None:assembly_data.update(rows=rows,bodies=installed)
        return ac.together(installed),boxes,expected
    demand(isinstance(shape,scad.Solid),'最后一步还不是独立实体。')
    return shape.wrapped,boxes,expected


def failures(checks,actual):
    diffs=[]
    for k,target in checks.items():
        tolerance={'volume':max(.1,abs(target)*1e-5),'hole_count':0}.get(k,.05)
        if abs(actual[k]-target)>tolerance:
            diffs.append(dict(metric=k,target=target,measured=actual[k]))
    return diffs


def auxiliary(shape,folder,name):
    r=geometry.mesh_shape(shape,folder/(name+'.bin'),preview=True,auxiliary=True)
    return dict(bounds=r['bounds'],volume=r['actual']['volume'])


def path_sample(layer,body,obstacle):
    # Continuous swept geometry decides the check. Isolated poses only help locate an example.
    x,y,z,r,w,h,start,angle=layer['resolved']
    b=sp.bounds(obstacle)
    theta=math.degrees(math.atan2((b[1]+b[4])/2-y,(b[0]+b[3])/2-x))
    candidates=[min(1,((theta-start)%360)/angle),.5,.25,.75,0.,1.,.125,.375,.625,.875]
    for u in candidates:
        a=math.radians(start+angle*u)
        tool=sp.cylinder(x+r*math.cos(a),y+r*math.sin(a),z,w,h)
        vol=sp.volume(sp.boolean(sp.BRepAlgoAPI_Common,body,tool))
        if vol>sp.EPS:
            return dict(progress=u,deviation=vol,text=f'例如在行程 {100*u:.2f}% 处发生干涉')


def region(layer,body,folder):
    kind=layer['kind'];nums=list(layer['resolved']);axis=layer['axis']
    if kind=='bore_span':
        kind='clear_cylinder';nums[3]/=2
    mask=sp.region(kind,axis,nums)
    result={'zone':auxiliary(mask,folder,'zone')}
    if layer['state']=='fail' and layer['kind']!='bore_span':
        trouble=sp.boolean(sp.BRepAlgoAPI_Common,body,mask) if kind.startswith('clear_') else sp.boolean(sp.BRepAlgoAPI_Cut,mask,body)
        if sp.volume(trouble)>sp.EPS:
            result['obstacle']=auxiliary(trouble,folder,'obstacle')
            if layer['kind']=='clear_arc':result['example']=path_sample(layer,body,trouble)
    return result


def comparison_volume(shape):
    # Subdividing a B-spline face during a cut changes default quadrature.
    # Integrate both originals and both cut results over the spline spans.
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    if sp.volume(shape)==0:return 0.
    props=GProp_GProps()
    err=BRepGProp.VolumePropertiesGK_s(shape,props,1e-10,True,True)
    size=abs(props.Mass())
    demand(0<=err<=1e-7 and math.isfinite(size) and size>0,'当前曲面无法稳定估算材料体积。')
    return size


def difference(base,body,folder):
    old,now=comparison_volume(base),comparison_volume(body)
    gained=sp.boolean(sp.BRepAlgoAPI_Cut,body,base)
    lost=sp.boolean(sp.BRepAlgoAPI_Cut,base,body)
    a,b=comparison_volume(gained),comparison_volume(lost)
    tol=max(sp.EPS,max(now,old)*1e-9)
    demand(abs(a-b-now+old)<=tol*2,'双向材料差未能闭合，请查看叠图。')
    out=dict(added=round(a,7),removed=round(b,7),tolerance=tol,
             closure=abs(a-b-now+old),volume_before=old,volume_after=now)
    for obj,n,v in ((gained,'gain',a),(lost,'loss',b)):
        if v>tol:out[n]=auxiliary(obj,folder,n)
    return out


def intersection_lines(body,problem):
    """Localisation only. An intersection test, never tessellation, decides the error."""
    ids=problem.get('faces',[])
    if len(ids)!=2:return
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.TopAbs import TopAbs_FACE,TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    faces=list(sp.children(body,TopAbs_FACE))
    a,b=(faces[i-1] for i in ids)
    # A shared topological boundary would be indistinguishable from a crossing in this picture.
    if any(e.IsSame(f) for e in sp.children(a,TopAbs_EDGE) for f in sp.children(b,TopAbs_EDGE)):return
    section=BRepAlgoAPI_Section(a,b,False)
    section.Approximation(True);section.Build()
    if not section.IsDone():return
    lines=[]
    for edge in sp.children(section.Shape(),TopAbs_EDGE):
        c=BRepAdaptor_Curve(TopoDS.Edge_s(edge));u=c.FirstParameter();v=c.LastParameter()
        if not math.isfinite(v-u) or v<=u:continue
        line=[c.Value(u+(v-u)*i/48).Coord() for i in range(49)]
        if all(math.isfinite(n) for point in line for n in point):lines.append(line)
        if len(lines)>=12:break
    if lines:problem['curves']=lines


def explain_pair(problem,bodies,folder):
    """Show only a measured intersection or minimum distance, in the same world frame as the model."""
    import assembly_check as ac
    a,b=problem['components']
    if problem['code']=='detached':
        measure=ac.BRepExtrema_DistShapeShape(bodies[a],bodies[b])
        if measure.IsDone() and measure.NbSolution()>0:
            problem['points']=[measure.PointOnShape1(1).Coord(),measure.PointOnShape2(1).Coord()]
        return
    pose=problem.get('pose',{})
    if problem['code']=='blocked' and a not in pose:return
    placed={k:ac.move(obj,pose[k]) if k in pose else obj for k,obj in bodies.items()}
    intersection=sp.boolean(sp.BRepAlgoAPI_Common,placed[a],placed[b])
    if sp.volume(intersection)<=ac.EPS:return
    diagram=ac.together(placed)
    problem['overlap']=auxiliary(intersection,folder,'obstacle')
    if pose:problem['distance']=round(math.hypot(*pose[a]),4)
    return diagram


def run(job):
    start=perf_counter()
    folder=Path(job['path']);d=job['design'];rules=job['rules']
    boxes={}
    def report_problem(problem,body=None):
        report=dict(conflict=problem,seconds=round(perf_counter()-start,4),layers=[],layer=-1,faces=[])
        if body is not None:
            problem.setdefault('feature',d['features'][-1]['id'])
            problem.setdefault('part',d['features'][-1]['label'])
            if problem.get('components') and assembled.get('bodies'):
                try:
                    diagram=explain_pair(problem,assembled['bodies'],folder)
                    if diagram is not None:body=diagram
                except Exception:
                    (folder/'obstacle.bin').unlink(missing_ok=True)
                    problem.pop('overlap',None)  # A diagnostic must never hide the original rejection.
            if problem.get('faces'):
                try:intersection_lines(body,problem)
                except Exception:pass  # keep the identified faces if the optional section fails
            try:
                r=geometry.mesh_shape(body,folder/'sketch.bin',preview=True,diagnostic=True)
                report.update(bounds=r['bounds'],actual=r['actual'],faces=r['faces'],boxes=boxes)
            except Exception:
                (folder/'sketch.bin').unlink(missing_ok=True)
        report['seconds']=round(perf_counter()-start,4)
        (folder/'result.json').write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding='utf8')
    notices=[];assembled={};assembly_stats=None
    try:
        body,boxes,expected=replay(d,notices,assembled)
    except FeatureFailure as exc:
        return report_problem(exc.problem,exc.diagram)
    except (ValueError,ArithmeticError,SyntaxError) as exc:
        return report_problem(getattr(exc,'meta',None) or dict(code='expression',title='参数或构造条件不成立',message=str(exc).split('。可用写法')[0][:165]))
    try:
        if assembled:
            import assembly_check as ac
            problem=None
            for row in assembled['rows']:
                problem=sp.integrity(assembled['bodies'][row['id']])
                if problem:
                    problem.update(part=row['label'],feature=row['body'])
                    break
            if not problem:
                try:
                    assembly_stats=ac.fit(assembled['rows'],assembled['bodies'],fast=True,design=d)
                    assembly_stats['retained']=ac.protect(d,assembled['bodies'])
                except ac.Clash as exc:problem=exc.meta
                except ValueError as exc:problem=dict(code='scope',title='原件没有保留',message=str(exc)[:210])
        else:problem=sp.integrity(body)
    except sp.UncertainGeometry as exc:
        problem=dict(code='unchecked',title='暂未核实',message=str(exc))
    if problem:
        return report_problem(problem,body)
    r=geometry.mesh_shape(body,folder/'sketch.bin',preview=True,components=assembled.get('bodies'))
    outcome=criteria.inspect(d,rules,body,r['bores'],r['actual'])
    # Include the position of an unverified/failed region, never treat a trial shape as a STEP reading.
    layers=[]
    probes=[p for p in d.get('probes',[]) if p not in rules.get('targets',[])]
    required=[m['rule'] for m in d.get('fit_checks',[])]+rules.get('targets',[])
    for group,ruleset in (('required',required),('suggested',probes)):
        rows=[x for x in outcome[group]['rows'] if x.get('kind')!='obligation']
        for target,f in zip(ruleset,rows):
            if f.get('resolved') and f['kind'] not in criteria.REL:
                item=dict(f,scope=group,axis=target.get('axis','Z'))
                layers.append(item)
        for f in outcome[group]['rows']:
            if f.get('kind')=='obligation':f['message']=f['message'].replace('整件实测','试稿外形')
    overlay=job.get('layer')
    if overlay is None:
        overlay=next((i for i,z in enumerate(layers) if z['state']=='fail' and z['scope']=='required' and
                      (not z.get('option') or not outcome['required']['matched'])),-1)
    report=dict(bounds=r['bounds'],actual=r['actual'],faces=r['faces'],boxes=boxes,formula=expected,notices=notices,
                discrepancies=failures(expected,r['actual']),criteria=outcome,layers=layers,layer=overlay)
    if assembly_stats:report['assembly']=assembly_stats
    try:
        if job.get('difference'):
            base,_,_=replay(job['original'])
            if not job['original'].get('components'):sp.check_body(base)
            report['delta']=difference(base,body,folder)
        elif 0<=overlay<len(layers):
            report.update(region(layers[overlay],body,folder))
    except Exception as exc:report['visual_error']='附加比较暂不可用。'+str(exc)[:160]
    report['seconds']=round(perf_counter()-start,4)
    (folder/'result.json').write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding='utf8')
