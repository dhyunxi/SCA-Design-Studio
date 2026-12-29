"""SCA operation inventory and preflight. Uses the very same SDK that will build the model."""
from functools import lru_cache
import ast
import inspect
import json
from pathlib import Path
from importlib.metadata import version
from time import perf_counter

# Supported operations stay deliberately separate from the rest of the SDK.
OPS=frozenset("""make_box_rsolid make_cylinder_rsolid make_cone_rsolid make_sphere_rsolid
cut_rsolid union_rsolid intersect_rsolid rotate_shape translate_shape radial_pattern_rsolidlist
linear_pattern_rsolidlist make_polyline_rwire make_face_from_wire_rface make_circle_rface
make_rectangle_rface make_ellipse_rface make_segment_redge make_three_point_arc_redge
make_wire_from_edges_rwire make_angle_arc_redge make_circle_rwire make_rectangle_rwire
make_line_redge make_interpolated_spline_redge extrude_rsolid revolve_rsolid loft_rsolid
sweep_rsolid fillet_rsolid chamfer_rsolid shell_rsolid extrude_taper_rsolid scale_rsolid
mirror_shape make_face_from_wires_rface""".split())
METHODS=json.loads(Path(__file__).with_name('methods.json').read_text(encoding='utf8'))
SDK=version('simplecadapi')

@lru_cache(maxsize=1)
def registry():
    import simplecadapi
    result={}
    for name in sorted(OPS):
        fn=getattr(simplecadapi,name,None)
        if not callable(fn):continue
        sig=inspect.signature(fn)
        trimmed=[p.replace(annotation=p.empty) for p in sig.parameters.values()
                 if p.kind!=p.KEYWORD_ONLY or 'tag' not in p.name]
        result[name]=(sig,'scad.'+name+str(inspect.Signature(trimmed)))
    return result

def signatures():
    return [s for _,s in registry().values()]

def advice(keys):
    if not isinstance(keys,list) or any(not isinstance(k,str) or k not in METHODS for k in keys):
        raise ValueError('选中的建模经验已变，请重新选择。')
    return [dict(id=k,**METHODS[k]) for k in dict.fromkeys(keys)]

POSITIVE={'make_box_rsolid':('width','height','depth'),'make_cylinder_rsolid':('radius','height'),
          'make_sphere_rsolid':('radius',),'make_circle_rface':('radius',),'make_circle_rwire':('radius',),
          'linear_pattern_rsolidlist':('spacing',),'radial_pattern_rsolidlist':('total_rotation_angle',)}
NONZERO={'make_cylinder_rsolid':'axis','linear_pattern_rsolidlist':'direction','radial_pattern_rsolidlist':'axis',
         'extrude_taper_rsolid':'vector','mirror_shape':'plane_normal'}
EXPECTED={'loft_rsolid':{'profiles':('wire','vertex')},'make_face_from_wire_rface':{'wire':('wire',)},
          'make_face_from_wires_rface':{'outer_wire':('wire',),'inner_wires':('wire',)},
          'extrude_taper_rsolid':{'profile':('face',)}}
TYPE={'face':'面','vertex':'点','wire':'线框','solid':'实体','edge':'边'}
class PreflightError(ValueError):pass

def examine(design,parse):
    """The compiler has already checked the expression grammar. Never execute arbitrary expressions."""
    params={x['id']:x['value'] for x in design['parameters']}
    types={};uses={k:[] for k in params};by_feature={};deps={k:{k} for k in params}
    def scalar(n):
        if n is None:return None
        if isinstance(n,(ast.Tuple,ast.List)):return [scalar(t) for t in n.elts]
        try:return parse(ast.unparse(n),set(params),params)[2]
        except (ValueError,TypeError,ArithmeticError):return None
    def visit(node):
        if isinstance(node,ast.Name):return types.get(node.id)
        if isinstance(node,(ast.List,ast.Tuple)):return [visit(v) for v in node.elts]
        if not isinstance(node,ast.Call):
            for ch in ast.iter_child_nodes(node):visit(ch)
            return None
        f=node.func
        if not (isinstance(f,ast.Attribute) and isinstance(f.value,ast.Name) and f.value.id=='scad'):
            for ch in ast.iter_child_nodes(node):visit(ch)
            return None
        op=f.attr
        prefix='特征「'+item['label']+'」 ('+item['id']+') '
        if op not in registry():raise PreflightError(prefix+'在当前 SDK 中不可用 '+op)
        sig,short=registry()[op]
        def invalid(reason):raise PreflightError(prefix+reason+'。可用写法为 '+short)
        try:bound=sig.bind(*node.args,**{kw.arg:kw.value for kw in node.keywords}).arguments
        except TypeError as exc:invalid('参数与操作不匹配 '+str(exc))
        if len(node.keywords)!=len({kw.arg for kw in node.keywords}):invalid('有重复的命名参数')
        kinds={k:([visit(i) for i in value] if isinstance(value,tuple) else visit(value)) for k,value in bound.items()}
        for name in POSITIVE.get(op,()):
            val=scalar(bound.get(name))
            if type(val) in (float,int) and val<=0:invalid(f'{name} 需要大于 0，当前为 {val:g}')
        if op in NONZERO:
            name=NONZERO[op];vec=scalar(bound.get(name))
            if isinstance(vec,list) and len(vec)==3 and all(v==0 for v in vec):invalid(name+' 不能是零向量')
        if op=='extrude_taper_rsolid':
            angle=scalar(bound.get('taper'))
            if type(angle) in (float,int) and not -90<angle<90:invalid('拔模角须在 -90° 和 90° 之间')
        for attr,needed in EXPECTED.get(op,{}).items():
            known=kinds.get(attr)
            for kind in (known if isinstance(known,list) else [known]):
                if isinstance(kind,str) and kind not in needed:
                    invalid(attr+' 需要'+'或'.join(TYPE[z] for z in needed)+'，当前传入的是'+TYPE[kind])
        if op in ('translate_shape','rotate_shape','mirror_shape'):return kinds.get('shape')
        return next((n for n in TYPE if op.endswith('_r'+n)),None)
    for item in design['features']:
        key=item['id'];node=ast.parse(item['expr'].strip(),mode='eval').body
        types[key]=visit(node)
        parents={n.id for n in ast.walk(node) if isinstance(n,ast.Name) and n.id in deps}
        deps[key]=set().union(*(deps[p] for p in parents))
        by_feature[key]=sorted(deps[key])
        for k in deps[key]:uses[k].append(key)
    return dict(uses=uses,inputs=by_feature,unused=sorted(set(params)-deps[design['features'][-1]['id']]))
