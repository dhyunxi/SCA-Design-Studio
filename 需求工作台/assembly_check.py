"""Read AP242 occurrence identities, not a sort by volume, position or STEP record order."""
from pathlib import Path
import hashlib,json,math,io,zipfile,itertools,re
import solidproof as sp,fit_geometry as fg
from geometry import demand
from assembly import layout
from OCP.gp import gp_Vec,gp_Trsf
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.TopAbs import TopAbs_FACE
from OCP.GeomAbs import GeomAbs_Plane,GeomAbs_Cylinder
from OCP.TopoDS import TopoDS,TopoDS_Shape,TopoDS_Compound
from OCP.BRep import BRep_Builder
from OCP.XCAFDoc import XCAFDoc_DocumentTool as Doc, XCAFDoc_ShapeTool as Shapes
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TDF import TDF_LabelSequence,TDF_Label
from OCP.TDataStd import TDataStd_Name
from OCP.TCollection import TCollection_ExtendedString
from OCP.IFSelect import IFSelect_RetDone
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.TopAbs import TopAbs_SOLID

def name(n):
    a=TDataStd_Name()
    if not n.FindAttribute(a.GetID_s(),a): raise ValueError('导出的部件缺少实例标识。')
    return a.Get().ToExtString()

def load(file):
    """Only flat assemblies with one named occurrence per part. Reject ambiguous files."""
    doc=TDocStd_Document(TCollection_ExtendedString('MDTV-XCAF'))
    rd=STEPCAFControl_Reader()
    rd.SetNameMode(True)
    if rd.ReadFile(str(file.resolve()))!=IFSelect_RetDone or not rd.Transfer(doc):raise ValueError('STEP 装配无法打开。')
    roots=TDF_LabelSequence()
    tool=Doc.ShapeTool_s(doc.Main())
    tool.GetFreeShapes(roots)
    if roots.Length()!=1:raise ValueError('需要一个完整的总装。')
    labels=TDF_LabelSequence()
    if not Shapes.GetComponents_s(roots.Value(1),labels): raise ValueError('没有读到具名装配。')
    bodies={};info={};defs=[]
    for i in range(1,labels.Length()+1):
        occ=labels.Value(i);target=TDF_Label()
        if not Shapes.GetReferredShape_s(occ,target):raise ValueError('找不到引用的部件。')
        pid=name(occ)
        if not pid or pid in bodies or Shapes.IsAssembly_s(target):raise ValueError('目前只支持名称唯一的单层装配。')
        if not any(target.IsEqual(old) for old in defs):defs.append(target)
        mat=Shapes.GetLocation_s(occ).Transformation()
        meta={'occurrence':pid,'label':name(target),'file_definition':next(i for i,t in enumerate(defs) if target.IsEqual(t)),
              'pose':[[round(mat.Value(row,col),8) for col in range(1,5)] for row in range(1,4)]}
        sh=Shapes.GetShape_s(occ)
        solids=list(sp.children(sh,TopAbs_SOLID))
        if len(solids)!=1:raise ValueError('零件没有形成连续实体。'+pid)
        bodies[pid]=solids[0];info[pid]=meta
    return bodies,info


EPS=.0001
class Clash(ValueError):
    def __init__(self,message,meta=None):
        super().__init__(message)
        self.meta=meta or {}

def move(s,vec):
    if not any(vec):return s
    tr=gp_Trsf()
    tr.SetTranslation(gp_Vec(*vec))
    return BRepBuilderAPI_Transform(s,tr,True).Shape()

def together(bodies):
    compound=TopoDS_Compound();builder=BRep_Builder()
    builder.MakeCompound(compound)
    for obj in bodies.values():builder.Add(compound,obj)
    return compound

def overlaps(a,b):
    return all(a[i+3]-b[i]>1e-7 and b[i+3]-a[i]>1e-7 for i in range(3))

def common(a,b):
    return sp.volume(sp.boolean(BRepAlgoAPI_Common,a,b))

def swept(box,vec):
    return [box[i]+min(0,vec[i]) for i in range(3)]+[box[i+3]+max(0,vec[i]) for i in range(3)]

def clearance(a,b):
    m=BRepExtrema_DistShapeShape(a,b)
    if not m.IsDone():raise ValueError('无法核对安装处的距离。')
    return m.Value()

def movement(moving,fixed,vec,fast=False,profile=None,witness=None):
    """Swept bounding box is sufficient if clear. If needed, sweep planar faces.
    Parallel cylindrical walls add no swept volume. Unknown surfaces use sampled checks,
    whose positive result is explicitly weaker. A collision always identifies the pair.
    """
    b=sp.bounds(fixed);a=sp.bounds(moving)
    area=swept(a,vec)
    if not overlaps(area,b):return 'bounds',0.0
    solid=sp.region('keep_box','Z',area)
    if common(solid,fixed)<=EPS:return 'envelope',0.0
    direction=gp_Vec(*vec)
    use_samples=False
    if not fast:
        try:certificate=fg.axial_cover(moving,fixed,vec,profile if profile is not None else fg.sections(moving))
        except Exception:certificate=None
        if certificate:return certificate,0.0
        for face in sp.children(moving,TopAbs_FACE):
            if not overlaps(swept(sp.bounds(face),vec),b):continue
            f=TopoDS.Face_s(face)
            surf=BRepAdaptor_Surface(f)
            if surf.GetType()==GeomAbs_Cylinder:
                axis=surf.Cylinder().Axis().Direction().Coord()
                if abs(sum(x*y for x,y in zip(axis,vec)))>direction.Magnitude()*(1-1e-10):continue
            if surf.GetType()!=GeomAbs_Plane:
                if common(sp.region('keep_box','Z',swept(sp.bounds(f),vec)),fixed)<=EPS:continue
                use_samples=True
                continue
            if abs(sum(x*y for x,y in zip(surf.Plane().Axis().Direction().Coord(),vec)))<1e-9:continue
            try:
                prism=BRepPrimAPI_MakePrism(f,direction,True).Shape()
                if not BRepCheck_Analyzer(prism).IsValid():raise ValueError('prism')
                hit=common(prism,fixed)
            except Exception:
                use_samples=True;continue
            if hit>EPS:return 'swept_faces',hit
        if not use_samples:return 'swept_faces',0.0
    count=5 if fast else 24
    for j in range(1,count+1):
        offset=[x*j/count for x in vec]
        translated=[a[i]+offset[i%3] for i in range(6)]
        if not overlaps(translated,b):continue
        hit=common(move(moving,offset),fixed)
        if hit>EPS:
            if witness is not None:witness['offset']=offset
            return 'sampled',hit
    return 'sampled',0.0

def carried(parts,key):
    """Freeze descendant joints during a pivot test. Check their own strokes independently."""
    drive=next(p for p in parts if p['id']==key)
    rotating=drive.get('rotation_axis','none')!='none'
    # A height-adjusting member carries the assemblies attached to it. A removable pin does not.
    description=drive.get('label','')+' '+drive.get('meaning','')
    vertical=drive.get('axis') in ('Z','-Z')
    extraction=re.search(r'拆下|拔出|取出|脱出|拆卸|移除|不可升降|不升降|remove|extract',description,re.I)
    lifting=vertical and not extraction and re.search(r'升降|调高|调节高度|抬升|lift|telescop',description,re.I)
    # A guided slide may declare the shared stroke at the driven mounting
    # interface only. Propagate that link down its rigid branch, never to a
    # sibling or to an independent pin. Touch and coaxiality alone do not count.
    lifted={key} if lifting else set()
    group=[key]
    for row in parts:
        if row['parent'] not in group:continue
        word=row['meaning']
        if rotating:
            # An installed child can slide or be pulled out relative to its parent.
            # At zero relative displacement it moves with the parent, not the world.
            if not re.search(r'不(?:随|跟随|与).{0,12}(?:一起|同步|联动|旋转|转动)|固定于外部|fixed to ground',word,re.I):
                group.append(row['id'])
            continue
        if row['axis']!='fixed':continue
        if re.search(r'(?:不|不能|禁止|不可)(?:跟随|随|一起|移动|转动|升降)|固定于外部|fixed to ground|does not (?:move|rise) with',word,re.I):continue
        if row['parent'] in lifted or (vertical and not extraction and
                re.search(r'(?:跟随|随|与).{0,14}(?:升降|上升|下降|上下移动|抬升)|(?:rise|lift)s? with',word,re.I)):
            lifted.add(row['id'])
        elif not re.search(r'随动|(?:跟随|随|与).{0,14}(?:一起|同步|联动|移动|转动|旋转|取出|转出|抽出|俯仰)|固定在父件|moves? with',word,re.I):
            continue
        group.append(row['id'])
    return group[1:]

def fit(parts,bodies,fast=False,*,design=None,planning=False,rules=None):
    by={s['id']:s for s in parts}
    demand(set(by)==set(bodies),'零件名与方案不一致，请核对分件。')
    if not fast:
        for key,shape in bodies.items():
            try:sp.check_body(shape)
            except Exception as err:raise ValueError(by[key]['label']+'。'+str(err)) from err
    bb={key:list(sp.bounds(body)) for key,body in bodies.items()}
    pairs=[];linked=[];routes=[]
    profile={k:fg.sections(b) for k,b in bodies.items()}
    coaxial=fg.coaxial(profile)
    contacts={k:set() for k in by}
    def connect(a,b):contacts[a].add(b);contacts[b].add(a)
    for line in coaxial:connect(line['shaft'],line['bore'])
    def bad(a,b,n,kind,pose=None,driver=None):
        pair=by[a]['label']+'与'+by[b]['label']
        if kind=='collision':
            message=f'{pair}的材料重叠 {n:.5g} mm³。请核对安装位置、凹槽或插入深度。'
        elif kind=='detached':
            message=f'{pair}相隔 {n:.5g} mm，没有装到一起。请检查连接处。'
        else:
            message=f"{by[a]['label']}沿 {by[driver or a]['axis']} 移动时会碰到{by[b]['label']}。请检查入口、止挡和让位。"
        raise Clash(message,dict(code=kind,components=[a,b],labels=[by[a]['label'],by[b]['label']],
                         feature=by[a]['body'],part=by[a]['label'],message=message,pose=pose or {},
                         title='移动路径被挡住' if kind=='blocked' else '零件没有接上' if kind=='detached' else '两个零件穿在一起'))
    for key,other in itertools.combinations(by,2):
        volume=common(bodies[key],bodies[other]) if overlaps(bb[key],bb[other]) else 0.
        if volume>EPS:bad(key,other,volume,'collision')
        pairs.append(dict(a=key,b=other,overlap=round(volume,7)))
    paths={};tested={}
    for row in parts[1:]:
        key,other=row['id'],row['parent']
        distance=clearance(bodies[key],bodies[other])
        separated=any(min(bb[key][i+3],bb[other][i+3])<max(bb[key][i],bb[other][i])-.001 for i in range(3))
        guide=None
        if (distance>.001 and row['axis']!='fixed' and row['travel']>.001
                and row.get('rotation_axis','none')=='none'):
            from design_kit import linkfit
            guide=linkfit.sliding_guide(bodies[key],bodies[other],bb[key],bb[other],
                                      'XYZ'.index(row['axis'][-1]))
        external=None
        if distance>.001 and separated:
            from design_kit import mounting
            external=mounting.shared(key,other,by,bodies,bb,profile,(design or {}).get('interface_policy',{}))
            if not external:bad(key,other,distance,'detached')
        if distance<=.001 or external or guide:connect(key,other)
        linked.append(dict(a=key,b=other,distance_mm=round(distance,6),touching=distance<=.001))
        if external:linked[-1]['external_support']=external
        if guide:linked[-1]['sliding_guide']=guide
        axis=row['axis']
        if axis=='fixed':continue
        vec=[0.,0.,0.]
        index='XYZ'.index(axis[-1])
        vec[index]=row['travel']*(-1 if axis.startswith('-') else 1)
        finish=(bb[key][index]+vec[index]-bb[other][index+3]) if vec[index]>0 else (
                bb[other][index]-bb[key][index+3]-vec[index])
        paths[key]=dict(id=key,axis=axis,travel=row['travel'],vector=vec,beyond_parent=finish>=-.0001)
    # A piece in an empty cavity can have an overlapping box while floating in air.
    # Indirect contact through another part and a measured shaft fit are both possible.
    def attached():
        todo=[parts[0]['id']];seen=set(todo)
        while todo:
            for other in contacts[todo.pop()]-seen:seen.add(other);todo.append(other)
        return seen
    if len(attached())<len(by):
        for a,b in itertools.combinations(by,2):
            if b not in contacts[a] and all(max(bb[a][i],bb[b][i])-min(bb[a][i+3],bb[b][i+3])<=.001 for i in range(3)):
                if clearance(bodies[a],bodies[b])<=.001:connect(a,b)
        connected=attached()
        for link in linked:
            if link['a'] not in connected and link['b'] in connected:
                bad(link['a'],link['b'],link['distance_mm'],'detached')
    spins=[] if fast else fg.annulus(bodies,profile,coaxial)
    if (design or {}).get('interface_policy'):
        spins=[x for x in spins if not carried(parts,x['id'])]
    # A fastener obstructing a slide is a prerequisite if it has its own verified
    # withdrawal. The fastener stays at its final pose throughout the next check.
    groups={k:[k,*carried(parts,k)] if (design or {}).get('interface_policy') else [k] for k in paths}
    owner={part:k for k,group in groups.items() for part in group}
    for k,group in groups.items():
        if len(group)==1:continue
        row=paths[k];row['carried']=group[1:]
        i='XYZ'.index(row['axis'][-1])
        end=bb[by[k]['parent']]
        if row['vector'][i]>0:
            row['beyond_parent']=min(bb[x][i] for x in group)+row['vector'][i]>=end[i+3]-.0001
        else:row['beyond_parent']=max(bb[x][i+3] for x in group)+row['vector'][i]<=end[i]+.0001
    parked={k:move(bodies[k],paths[pid]['vector']) for k,pid in owner.items()}
    # Building exact bounds of a curved STEP part can be costly. Reuse the
    # boxes measured on these *same* occurrences, translated by the actual
    # stroke for parked parts. Only disjoint swept boxes skip the solid test.
    parked_bounds={k:[q+paths[pid]['vector'][i%3] for i,q in enumerate(bb[k])] for k,pid in owner.items()}
    sweep_bounds={k:swept(bb[k],paths[pid]['vector']) for k,pid in owner.items()}
    def route(key,done,active):
        active=active|{key}
        while True:
            methods={}
            blocker=None
            for moving,target in itertools.product(groups[key],by):
                if target in groups[key]:continue
                root=owner.get(target,target)
                ref=(moving,target,root in done)
                if ref not in tested:
                    target_body=parked[target] if root in done else bodies[target]
                    witness={}
                    limit=parked_bounds[target] if root in done else bb[target]
                    if not overlaps(sweep_bounds[moving],limit):
                        mode,hit='bounds',0.
                    else:
                        mode,hit=movement(bodies[moving],target_body,paths[key]['vector'],fast,profile[moving],witness)
                    tested[ref]=(mode,hit,witness.get('offset'))
                mode,hit,offset=tested[ref]
                if hit>EPS:
                    if root in active or root in done or root not in paths:
                        pose={p:paths[k]['vector'] for k in done for p in groups[k]} if offset else {}
                        if offset:pose.update({p:offset for p in groups[key]})
                        bad(moving,target,hit,'blocked',pose,key)
                    blocker=root
                    break
                methods[target if moving==key else moving+' → '+target]=mode
            if blocker is None:
                done[key]=methods
                return
            route(blocker,done,active)
    for key,r in paths.items():
        sequence={}
        route(key,sequence,set())
        stages=[dict(id=pid,vector=paths[pid]['vector'],methods=methods,carried=groups[pid][1:]) for pid,methods in sequence.items()]
        routes.append(dict(r,methods=sequence[key],sequence=stages,
                      sampled=any('sampled' in modes.values() for modes in sequence.values()),
                      before=list(sequence)[:-1]))
    stats=dict(parts=[dict(p,bounds=bb[p['id']],volume_mm3=round(sp.volume(bodies[p['id']]),5)) for p in parts],
                overlaps=pairs,connections=linked,motions=routes,coaxial=coaxial,spins=spins,count=len(parts),
                definitions=len(set(p['definition'] for p in parts)))
    from design_kit import linkfit
    plans=linkfit.audit(design if design is not None else {'interface_policy':{'auto':False}},stats,bodies,planning,rules,profile,fast=fast)
    if plans:stats['join_plan']=plans
    return stats

def package(folder,parts):
    """Resolve SCA's *solved* placements. Unsolved occurrence transforms may be identities."""
    with zipfile.ZipFile(folder/'model.scadpkg') as pkg:
        def obj(key):return json.loads(pkg.read(key))
        for name in ['model']+sorted({s['definition'] for s in parts}):
            src=(folder/(name+'.py')).read_bytes()
            key='blobs/'+sp.digest(src)
            demand(key in pkg.namelist() and pkg.read(key)==src,'设计包内的源文件与 '+name+'.py 不一致。')
        defs={}
        for key in pkg.namelist():
            if not key.startswith('definitions/part/') or not key.endswith('.json'):continue
            data=obj(key)
            demand(data['definition_kind']=='single_solid','装配中有零件未形成单一实体。')
            item=data['solid_cache']['body_ref'];sha=item['sha256'].removeprefix('sha256:')
            buffer=pkg.read('blobs/'+sha)
            demand(sp.digest(buffer)==sha and len(buffer)==item['byte_length'],'零件几何和包内引用不相符。')
            shape=TopoDS_Shape();sp.BinTools.Read_s(shape,io.BytesIO(buffer))
            defs[data['definition_id']]=sp.check_body(shape)
        names=[n for n in pkg.namelist() if n.startswith('definitions/assembly/') and n.endswith('.json')]
        demand(len(names)==1,'目前仅支持单层装配。')
        data=obj(names[0]);solved=data['solved_snapshot']
        report=solved['constraint_report']
        demand(report['solved'] and all(r['within_tolerance'] for r in report['residuals']),'装配接口没有全部对齐。')
        placements={r['instance_id']:r['placement'] for r in solved['component_placements']}
        lookup={item['instance_id']:item['definition_id'] for item in data['instances']}
        demand(lookup=={item['id']:item['definition'] for item in parts} and len(defs)==len(set(lookup.values())),
               '包内零件和提案不同。')
        bodies={}
        for item in parts:
            key=item['id'];mat=placements[key]
            coords=[q/1.e9 for q in mat['origin']]
            for j,field in enumerate(['x_axis','y_axis','z_axis']):
                demand(all(abs(q/1.e9-float(i==j))<1e-7 for i,q in enumerate(mat[field])),'安装方向与定义不一致。')
            demand(max(abs(a-b) for a,b in zip(coords,item['origin']))<=.001,'部件落位偏离了指定基准。')
            bodies[key]=move(defs[lookup[key]],coords)
    return bodies,report

def protect(d,delivered):
    if not d.get('retained'):return {}
    import preview_native
    previous=d.get('base_parts')
    demand(previous and previous.get('components'),'找不到应保留的原件版本，请先提供准确的接口。')
    old={}
    preview_native.replay(previous,assembly_data=old)
    compare={}
    for k in d['retained']:
        demand(k in old['bodies'] and k in delivered,'要保留的实例没有在新旧方案中对应。')
        diff=sp.difference(old['bodies'][k],delivered[k])
        label=next(o['label'] for o in previous['components'] if o['id']==k)
        demand(diff['ok'],f'{label}需要保留，实测少了 {diff["removed_mm3"]:g} mm³、多了 {diff["added_mm3"]:g} mm³。请仅调整配套件。')
        compare[k]=diff
    return compare

def inspect(folder,d,expected,on_match=None):
    import geometry
    parts=layout(d)[0]
    native,solved=package(folder,parts)
    read,meta=load(folder/'model.step')
    demand(set(native)==set(read),'STEP 回读的零件清单不一致。')
    check={};classes={}
    ordered={}
    for p in parts:
        key=p['id']
        a=classes.setdefault(p['definition'],meta[key]['file_definition'])
        demand(a==meta[key]['file_definition'] and len(set(classes.values()))==len(classes),'STEP 中同款和独立部件的关系变化。')
        diff=sp.difference(native[key],read[key])
        demand(diff['ok'],p['label']+' 的几何与设计包不一致，请重新核对导出。')
        check[key]=diff
        ordered[key]=read[key]
    if on_match:on_match(len(ordered))
    stats=fit(parts,ordered,design=d)
    if d.get('part_tests'):
        import criteria
        stats['part_tests']=criteria.check_parts(d,ordered)
    stats.update(solved=solved,occurrences=meta,retained=protect(d,ordered))
    shape=together(ordered)
    pair=dict(ok=True,source=sp.digest((folder/'model.py').read_bytes()),intersection_check='passed',
              parts=check,removed_mm3=sum(r['removed_mm3'] for r in check.values()),added_mm3=sum(r['added_mm3'] for r in check.values()),
              edge_gap_mm=max(r['edge_gap_mm'] for r in check.values()),tolerance_mm3=sum(r['tolerance_mm3'] for r in check.values()))
    report=geometry.mesh_shape(shape,folder/'mesh.bin',expected,components=ordered)
    report.update(assembly=stats,sha256=sp.digest((folder/'model.step').read_bytes()),pair=pair)
    return shape,report

