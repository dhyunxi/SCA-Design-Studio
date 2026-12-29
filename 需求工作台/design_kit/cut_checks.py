"""Independent checks on a program's own feature declarations, even with no separate clearance probes.
Only inspect known SCA solids in the bounded rehearsal worker. No tool is allowed to execute a model string.
"""
import ast, re

_COUNT=re.compile(r'(双|两|二|三|四|五|六|七|八|九|十|(?<![.\dØøM])(?:[2-9]|1\d|2[0-4]))\s*(?:个|处)?(?:安装|定位|固定|连接|螺栓|螺钉)?(?:圆|通|盲|沉头|沉台|阶梯)?孔')
_NUM=dict(zip('双两二三四五六七八九十',(2,2,2,3,4,5,6,7,8,9,10)))
_BLIND=re.compile(r'盲孔|不贯穿的?孔|blind[ _-]?(?:bore|hole)',re.I)
_CAVITY=re.compile(r'(?:腔|沉孔|盲孔|沉台|凹槽|插槽|凹口|卡槽|槽口)(?:体|切削|有效)?深(?:度)?|(?:pocket|cavity|slot|counterbore|blind_hole)[ _-]?depth',re.I)
_IGNORE=re.compile(r'允许|备用|可选|余量|限制|最大|最小|公差|验收|参考|检具|目标|试放|间隙|标准件|仅校验|校核|maximum|minimum|gauge|clearance',re.I)

class MissingFeature(ValueError):
    def __init__(self,message,feature,**data):
        super().__init__(message)
        self.problem=dict(code='missing_feature',feature=feature,message=message,**data)

def cuts(d):
    for row in d['features']:
        if 'cut_rsolid' not in row['expr']:continue
        try:node=ast.parse(row['expr'].strip(),mode='eval').body
        except (ValueError,SyntaxError):continue
        if not (isinstance(node,ast.Call) and ast.unparse(node.func)=='scad.cut_rsolid' and
                len(node.args)>1 and isinstance(node.args[0],ast.Name)):continue
        tools=[]
        for item in node.args[1:]:
            for sub in item.elts if isinstance(item,(ast.Tuple,ast.List)) else [item]:
                if isinstance(sub,ast.Name):tools.append(sub.id)
        if tools:yield row,node.args[0].id,tools

def declarations(d):
    labels={f['id']:f['label'] for f in d.get('features',[])}
    promises={}
    for row,stock,tools in cuts(d):
        label=row['label']
        # A thread designation or drill diameter is not a count.
        match=None if re.search(r'直径|孔径|斜孔|方孔|长圆孔|腰孔|半孔|异形孔|(?:mm|毫米)\s*孔',label,re.I) else _COUNT.search(label)
        count=0
        if match and not re.search(r'(?:第|直径|[ØøΦφ⌀Mm.\d]|[一二三四五六七八九十])\s*$',label[:match.start()]) and not label[match.end():].startswith('径'):
            token=match[1];count=_NUM.get(token) or int(token)
        blind=[t for t in tools if _BLIND.search(labels.get(t,''))]
        if _BLIND.search(label) and len(tools)==1:blind=tools
        if count or blind:promises[row['id']]=dict(count=count,blind=blind,label=label)
    return promises

def measure(d,observed):
    import fit_geometry as fg,solidproof as sp, assembly
    from design_kit.joinery import base_layout
    if d.get('manual_override'):return []
    d=base_layout(d)
    features={q['id']:q for q in d['features']}
    expected={**declarations(d),**d.get('_cut_declarations',{})}
    notes=[]
    depths=[p for p in d['parameters'] if p.get('unit')=='mm' and _CAVITY.search(p['label']+' '+p['id'])
            and not _IGNORE.search(p['label']+' '+p['id']) and p['value']>0]
    if depths:
        unused=assembly.dimension_roles(d)[1]
        for p in depths:
            if p['id'] in unused:
                raise MissingFeature('「'+p['label']+'」没有参与任何实体或安装位置。核对是否漏了开口或切除，并保留原外形和壁厚。',
                                     p['id'],reason='unused_depth',value_mm=p['value'])
    def body(key):
        return getattr(observed.get(key),'wrapped',None)
    extra=0
    for row,stock,tools in cuts(d):
        k=row['id'];blank=body(stock);finished=body(k)
        if blank is None or finished is None:continue
        label=row['label']
        base=sp.bounds(blank)
        # A decrease in total volume can hide a second cutter missing the stock.
        if len(tools)>1:
            for tool in tools:
                shape=body(tool)
                if shape is None or _IGNORE.search(features[tool]['label']):continue
                bb=sp.bounds(shape)
                disjoint=any(min(base[i+3],bb[i+3])<=max(base[i],bb[i]) for i in range(3))
                if not disjoint and extra<16:
                    extra+=1
                    try:disjoint=sp.volume(sp.boolean(sp.BRepAlgoAPI_Common,blank,shape))<1.e-8
                    except (ValueError,RuntimeError):continue
                if disjoint:
                    raise MissingFeature('「'+label+'」整体切除了材料，但「'+features[tool]['label']+'」单独未碰到基体。检查该刀具位置和方向。',
                                         k,reason='missed_tool',tool=tool,stock=stock,stock_bounds=base,tool_bounds=bb)
        promise=expected.pop(k,None)
        if not promise:continue
        label=promise['label']
        inside=[s for s in fg.sections(finished) if s['inside'] and not s['tapered']]
        if promise['count']:
            # A counterbore has more than one inner face on the same axis.
            axes={(s['axis'],*(round(v,5) for v in s['center'])) for s in inside}
            if len(axes)<promise['count'] and (inside or any('make_cylinder' in features[t]['expr'] for t in tools)):
                raise MissingFeature(f"「{label}」声明 {promise['count']} 个孔，切后仅测到 {len(axes)} 条独立圆孔轴线。核对漏孔或重合，不要更改孔数。",
                                     k,reason='bore_count',expected=promise['count'],measured=len(axes),axes=sorted(axes))
            if axes:notes.append(dict(feature=k,bore_axes=len(axes)))
        for tool in promise['blind']:
            if tool not in tools or body(tool) is None:
                raise MissingFeature('原盲孔刀具已被移除，无法复查是否留底。请保留原标识并修正刀具。',k,reason='missing_blind_tool',tool=tool)
            profiles=[s for s in fg.sections(body(tool)) if not s['inside'] and not s['tapered']]
            if len(profiles)!=1:continue
            cyl=profiles[0];i=cyl['index']
            matching=[s for s in inside if s['index']==i and abs(s['r'][0]-cyl['r'][0])<.001
                      and max(abs(a-b) for a,b in zip(cyl['center'],s['center']))<.001]
            for s in matching:
                if s['lo']<=base[i]+1.e-5 and s['hi']>=base[i+3]-1.e-5:
                    raise MissingFeature('「'+features[tool]['label']+'」应为盲孔，但实测孔壁贯穿基体两端。请保留孔底材料和原配合深度。',
                                         k,reason='blind_through',tool=tool,axis=s['axis'],span=[s['lo'],s['hi']],stock_span=[base[i],base[i+3]])
            if matching:notes.append(dict(feature=k,tool=tool,through_full_envelope=False))
    if expected:
        k=next(iter(expected))
        raise MissingFeature('原来的「'+expected[k]['label']+'」无法复查。请保留原切除步骤及实体标识。',k,reason='lost_check')
    return notes
