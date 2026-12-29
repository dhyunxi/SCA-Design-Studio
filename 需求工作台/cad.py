"""The server instantiates two fixed SCA templates from checked numeric fields."""
from pathlib import Path
import sys, math, hashlib, json, io, tempfile, zipfile, re, time, os, subprocess
from importlib.metadata import version

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
V = WORK / '项目研究' / '验证'
ORIGINAL = WORK / 'SimpleCADAPI/examples/flange_plate/flange_plate.py'
CLI = Path(sys.executable).with_name('sca.exe' if os.name == 'nt' else 'sca')
def sca_command(*arguments):
    """The embedded Python distribution has no venv-specific console launcher."""
    if CLI.is_file():
        return [str(CLI), *arguments]
    return [sys.executable, '-B', '-c', 'from simplecadapi.cli import main;raise SystemExit(main())', *arguments]
TOL = 0.05


def derive(req):
    p = req['params']
    def num(x, lo, hi):
        if type(x) not in [int, float] or not lo <= x <= hi:
            raise ValueError(f'参数需要介于 {lo} 和 {hi} 之间')
        return round(float(x), 3)
    if req['part'] == 'flange':
        if not isinstance(p['holes'], list) or len(p['holes']) != 8:
            raise ValueError('只支持八孔法兰')
        ds = [num(x,4,18) for x in p['holes']]
        od, pcd, bore = num(p['od'],90,140),num(p['pcd'],68,116),num(p['bore'],12,46)
        if (od-pcd-max(ds))/2 <= 2:
            raise ValueError('孔到外缘的余宽必须大于 2 mm')
        if pcd-max(ds) <= 61:
            raise ValueError('孔与凸台根部圆角相交')
        src = ORIGINAL.read_text(encoding='utf8')
        for key, v in [('flange_od',od), ('bolt_pcd',pcd), ('bore_d',bore), ('bolt_d',max(ds))]:
            src, n = re.subn(r'(scad.var\("'+key+r'", )[\d.]+',rf'\g<1>{v}',src)
            if n != 1:
                raise ValueError('法兰模板参数发生变化')
        pos = src.index('    BOLT_PCD =')
        src = src[:pos] + f'    BOLT_PCD = scad.var("bolt_pcd", {pcd}, comment="分布圆直径", unit="mm")\n' + src[src.index('    BOLT_COUNT =',pos):]
        if len(set(ds)) != 1:
            a,b = src.index('    BOLT_D ='),src.index('    BOLT_PCD =')
            lines = [f'    HOLE_{i+1} = scad.var("diameter_{i+1}", {d}, comment="孔 {i+1}", unit="mm")' for i,d in enumerate(ds)]
            names = ', '.join('HOLE_'+str(i+1) for i in range(8))
            src = src[:a]+'\n'.join(lines)+f'\n    DIAMETERS = [{names}]\n    BOLT_D = max(float(_d) for _d in DIAMETERS)\n'+src[b:]
            src = src.replace('return BOLT_COUNT, BOLT_D, BOLT_PCD','return BOLT_COUNT, BOLT_D, BOLT_PCD, DIAMETERS')
            a,b = src.index('def _(BOLT_COUNT, BOLT_D,'),src.index('    bolt_holes =')
            src = src[:a]+'''def _(BOLT_PCD, DIAMETERS, FLANGE_T, center_bore):
    # ---- feature: bolt-holes (subtract) ----
    _tools = []
    for _i, _diameter in enumerate(DIAMETERS):
        _angle = math.pi * _i / 4
        _tools.append(scad.make_cylinder_rsolid(
            radius=_diameter/2, height=FLANGE_T + 2*OVERSHOOT,
            bottom_face_center=(BOLT_PCD/2*math.cos(_angle), BOLT_PCD/2*math.sin(_angle), -OVERSHOOT)))
'''+src[b:]
        return src,dict(holes=ds,od=od,pcd=pcd,bore=bore)
    if req['part'] != 'stand':
        raise ValueError('未支持的模型')
    v = {k:num(p[k],a,b) for k,a,b in [('width',50,170),('depth',75,150),('height',75,150),('angle',50,85),('thick',5,22),('gap',12,36)]}
    if type(p['charge']) is not bool:
        raise ValueError('需指定充电避让')
    v['charge']=p['charge']
    if v['width']-v['gap'] < 20 and v['charge']:
        raise ValueError('托唇两边各需至少 10 mm')
    y = v['thick']+6.5
    if y+6+(v['height']-22)/math.tan(math.radians(v['angle']))>v['depth']:
        raise ValueError('靠背超出底座，需要调整倾角或深度')
    code=(HERE/'stand.template').read_text(encoding='utf8')
    for k,x in v.items():
        code=code.replace('<<'+k+'>>',str(x) if k!='charge' else str(int(x)))
    return code,v


def verify(step, part, p):
    if str(V) not in sys.path:
        sys.path.insert(0,str(V))
    from measure_plate import measure, children, bounds
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopoDS import TopoDS
    m = measure(step)
    if m['solids']!=1 or not m['valid']:
        raise ValueError('回读后不是有效的单实体')
    def close(a,b):
        if abs(a-b) > TOL:
            raise ValueError(f'回读尺寸不符，目标 {b:.3f}，实测 {a:.3f}')
    dims = [p['od'],p['od'],30] if part=='flange' else [p['width'],p['depth'],p['height']]
    for x,y in zip(m['size_mm'],dims):
        close(x,y)
    data=dict(size=m['size_mm'],solids=1,volume=m['volume_mm3'],tolerance_mm=TOL)
    if part=='stand':
        y=p['thick']+6.5
        expected = p['width']*(5*p['depth']+17*y+5*10+6*(p['height']-5))
        if p['charge']:
            expected-=p['gap']*(17*y+50)
        if abs(expected-m['volume_mm3'])>0.1:
            raise ValueError(f'支架实体体积不符，目标 {expected:.2f}，实测 {m["volume_mm3"]:.2f}')
        data['expected_volume']=expected
    else:
        r=STEPControl_Reader()
        if r.ReadFile(str(step))!=IFSelect_RetDone or not r.TransferRoots():
            raise ValueError('STEP 回读失败')
        bolts,center=[],[]
        for raw in children(r.OneShape(),TopAbs_FACE):
            f=TopoDS.Face_s(raw)
            s=BRepAdaptor_Surface(f)
            if s.GetType()!=GeomAbs_Cylinder:
                continue
            cylinder=s.Cylinder()
            if abs(cylinder.Axis().Direction().Z())<.999999:
                continue
            pt=cylinder.Location()
            x,y,d=pt.X(),pt.Y(),2*cylinder.Radius()
            low, high=bounds(f)[2::3]
            if abs(low)>TOL:continue
            if math.hypot(x,y)<TOL and abs(high-30)<TOL: center.append(d)
            if math.hypot(x,y)>TOL and abs(high-10)<TOL: bolts.append((x,y,d))
        if len(center)!=1 or len(bolts)!=8:
            raise ValueError('孔数或贯穿范围不符')
        close(center[0],p['bore'])
        bolts.sort(key=lambda h:round(math.degrees(math.atan2(h[1],h[0])),5)%360)
        for i,(x,y,d) in enumerate(bolts):
            close(d,p['holes'][i])
            a=i*math.pi/4
            close(math.hypot(x-math.cos(a)*p['pcd']/2,y-math.sin(a)*p['pcd']/2),0)
        data.update(bore=center[0], holes=[[round(x,5) for x in h] for h in bolts])
    return data


def build(req):
    src, p=derive(req)
    name='flange_plate' if req['part']=='flange' else 'phone_stand'
    log=[]
    with tempfile.TemporaryDirectory(prefix='sca_review_') as tmp:
        work=Path(tmp)
        (work/(name+'.py')).write_text(src,encoding='utf8')
        for args in [['run',name+'.py','--no-cache','--out','part.scadpkg'],['export','part.scadpkg','--format','step','--output-dir','out']]:
            start=time.perf_counter()
            res=subprocess.run(sca_command(*args),cwd=tmp,capture_output=True,timeout=90,encoding='utf8',errors='replace',env={**os.environ,'PYTHONUTF8':'1'},creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            log.append(dict(args=args,exit=res.returncode,seconds=round(time.perf_counter()-start,3),stdout=res.stdout[-8000:]))
            if res.returncode:
                raise ValueError((res.stderr or res.stdout)[-420:])
        step,=(work/'out').rglob('*.step')
        measured=verify(step,req['part'],p)
        result=dict(part=req['part'],params=p,measured=measured,sha256=hashlib.sha256(step.read_bytes()).hexdigest(),sca=version('simplecadapi'),calls=log)
        if req.get('format')=='zip':
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED) as z:
                z.write(step,name+'.step')
                z.write(work/(name+'.py'),name+'.py')
                z.writestr('verification.json',json.dumps(result,ensure_ascii=False,indent=2))
                z.writestr('decisions.json',json.dumps(req.get('decisions',{}),ensure_ascii=False,indent=2))
            return stream.getvalue(),result
        return step.read_bytes(),result
