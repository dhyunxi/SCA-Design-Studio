"""Local project UI, real SCA workspace and original two-case workbench."""
import json,sys,shutil,threading,os,time,webbrowser,zipfile,io,subprocess,urllib.request,re
from pathlib import Path
import server,workflow as wf,model_api,provider_settings,geometry,capabilities,criteria,memory,variants,execution,timeline,assets
import commitments,foresight,conversations,previews
import secrets

# Only the local desktop window (or a tab explicitly launched by Start.cmd) can
# request a saved secret. The capability is never in status, projects or child jobs.
WINDOW_ACCESS=os.environ.pop('SCA_WINDOW_ACCESS','')
if not WINDOW_ACCESS and '--open' in sys.argv:WINDOW_ACCESS=secrets.token_urlsafe(32)
from geometry import demand
HOST='127.0.0.1'
PORT=int(os.environ.get('SCA_STUDIO_PORT',provider_settings.PORT))
URL=f'http://{HOST}:{PORT}'
server.URL=URL
server.STATIC+=['studio.html','studio.js','studio.css','provider.js','provider.css','viewer.js','workbench.js','workbench.css','harness.js','files.js','harness.css','sample-tray.png','sample-seat.png','sample-armchair.png','sample-joined.png','sample-fittings.png','sample-roller.png','sample-drawer.png','sample-clip.png','sample-phone.png']
server.STATIC+=['explode.js','joint-actions.js','assembly.js','assembly.css','gallery.js','gallery.css','conversations.js','conversations.css','partbar.js','partbar.css','surface.js','surface.css','motion.js','speech.js','trial.css','trial.js','preview-view.js','roadmap.js','findings.js','roadmap.css']
editors={}
def native(base):
    if base in editors:
        proc,url=editors[base]
        if proc.poll() is None:return url
    d=base/'editor';d.mkdir(exist_ok=True)
    for unit in [base/'model.py',*sorted(base.glob('unit[0-9]*.py'))]:
        if not (d/unit.name).is_file():shutil.copy2(unit,d/unit.name)
    log=d/'startup.log'
    with log.open('wb') as f:
        p=subprocess.Popen(geometry.sca_command('edit',str(d),'--no-browser','--host',HOST),cwd=d,stdout=f,stderr=subprocess.STDOUT,creationflags=model_api.FLAGS,env={**model_api.env(),'PYTHONUTF8':'1'})
    for _ in range(160):
        output=log.read_text(encoding='utf8',errors='replace')
        for line in output.splitlines():
            if line.startswith('SCA_EDITOR_READY '):
                try:url=json.loads(line.split(' ',1)[1])['url']
                except ValueError:continue
                if re.match(r'^http://127\.0\.0\.1:\d+',url):
                    editors[base]=(p,url);return url
        if p.poll()!=None:break
        time.sleep(.15)
    if p.poll() is None:p.terminate()
    raise RuntimeError('未能启动 SimpleCAD 原生编辑器。'+output[-300:])

class Studio(server.Local):
    def do_GET(self):
        if self.headers.get('Host')!=URL[7:]:return self.answer({},status=403)
        if self.path.split('?')[0]=='/':self.path='/studio.html'
        if self.path=='/studio/status':return self.answer(dict(studio=True,repair_permissions=1,studio_release=1170,edition='api'))
        return super().do_GET()
    def do_POST(self):
        if not self.path.startswith('/studio/'):return super().do_POST()
        if self.headers.get('Origin')!=URL or self.headers.get('Host')!=URL[7:] or self.headers.get('X-Workspace')!='sca':
            return self.answer({},status=403)
        try:
            n=int(self.headers.get('Content-Length','0'));demand(0<n<=20*1024**2,'请求过大')
            op=self.path[8:]
            if op in ('provider','provider-key'):demand(n<=32*1024,'配置内容过长。')
            if op=='provider-key':
                supplied=self.headers.get('X-SCA-Window','')
                if not WINDOW_ACCESS or not supplied.isascii() or not secrets.compare_digest(supplied,WINDOW_ACCESS):
                    return self.answer(dict(error='请在自配版应用窗口中查看已保存的密钥。'),status=403)
                data=json.loads(self.rfile.read(n))
                return self.answer(dict(key=provider_settings.reveal(data.get('id'),data.get('revision'))))
            if op=='intake-step':return self.answer(assets.reference(self.rfile.read(n),True))
            b=json.loads(self.rfile.read(n))
            if op=='live':
                with wf.GUARD:
                    p=wf.projects.get(b.get('id'))
                    demand(p,'无法加载本次工作。')
                    stream=p.stream if p.live(b.get('job')) else None
                return timeline.deliver(self,stream,int(b.get('after',-1)))
            if op=='source-mesh':
                with wf.GUARD:
                    p=wf.projects.get(b.get('id'));demand(p,'请重新选择项目。')
                    item=memory.fetch(p.dir,p.s,b.get('source'))
                    demand(item.get('kind')=='step','请选择 STEP 参考件。')
                return self.answer(assets.reference(assets.unpack(item['original']),True))
            if op=='file':
                with wf.GUARD:
                    p=wf.projects.get(b.get('id'));demand(p,'请先选择已保存的版本。')
                    data=assets.saved_asset(p,b)
                return self.answer(data,'application/octet-stream')
            if op=='source':
                with wf.GUARD:
                    p=wf.projects.get(b.get('id'));demand(p,'项目不存在。')
                    item=memory.fetch(p.dir,p.s,b.get('source'))
                return self.answer(item)
            if op=='tools':
                return self.answer(dict(release=provider_settings.RELEASE,operations=capabilities.signatures(),
                           methods=capabilities.METHODS,kinds=criteria.KINDS,sdk=capabilities.SDK))
            if op in ('status','provider'):
                from importlib.metadata import version
                if op=='status':result=provider_settings.status()
                else:
                    action=b.get('action')
                    result=provider_settings.configure(action,b)
                    if action=='test':
                        return self.answer(model_api.probe(result))
                return self.answer(dict(result,sca=version('simplecadapi')))
            if op in ('forecast','sketch','interpret'):
                with wf.GUARD:
                    p=wf.projects.get(b.get('id'))
                    demand(p,'请先选择对话。')
                    archived='previewKey' in b
                    if archived:
                        demand(op in ('forecast','sketch'),'回看时只能试调。')
                        source=previews.replay(p.s,b['previewKey'])
                        rules=source['effective_rules']
                    else:
                        source=p.s
                        from design_kit import model_state
                        model_state.validate_edit(source,b)
                        demand(source['stage'] not in wf.ACTIVE,'请等本轮工作完成。')
                        rules=wf.effective(source)
                    demand(b.get('revision')==source['revision'],'当前设计已变化，请重新打开试调。')
                    if op=='interpret':
                        binding=commitments.subject((wf.current(p.s) or {}).get('design',{}),b.get('bind'))
                        condition=commitments.read_number(str(b.get('text',''))[:1200],binding)
                        return self.answer(dict(condition=condition,description=commitments.describe(binding,condition) if condition else ''))
                    job=foresight.draft_job(source,b,rules)
                if op=='forecast':
                    result=foresight.forecast(job['original'],job['design'],job['rules'],job['locks'],job['focus'])
                else:
                    result=foresight.render(job,b)
                    if not result.get('skipped'):
                        try:wf.verify_scope(job,result)
                        except ValueError as exc:result['scope_error']=str(exc)
                with wf.GUARD:
                    demand(archived or p.s['revision']==job['revision'],'预览对应的提案已变化，请重新试调。')
                if op=='sketch' and b.get('regions_only') is True:
                    return self.answer({k:result[k] for k in ('boxes','bounds','actual','conflict') if k in result})
                return self.answer(result)
            with wf.GUARD:
                if op=='list':
                    items=[dict(id=p.s['id'],title=p.s['title'],stage=p.s['stage'],modified=p.s['modified'],versions=len(p.s['history']),notes=len(p.s.get('dialogue',[]))) for p in wf.projects.values()]
                    return self.answer(sorted(items,key=lambda x:x['modified'],reverse=True))
                if op=='shelf':return self.answer(conversations.listing())
                if op=='open-local':return self.answer(conversations.open_local(b))
                if op=='search-threads':return self.answer(conversations.search(b.get('q')))
                if op=='organize':return self.answer(conversations.change(b))
                if op=='new':return self.answer(conversations.new(b.get('group',conversations.HOME)).public())
                demand(b.get('id') in wf.projects,'项目不存在，请切换到其他设计。')
                p=wf.projects[b['id']]
                if op=='replay':return self.answer(previews.replay(p.s,b.get('previewKey'),controls=True))
                if op=='fork':return self.answer(previews.fork(p.s,b.get('previewKey'),b.get('values',{})))
                demand('previewKey' not in b,'历史预览只能试调，请另开对话继续。')
                if op=='local-build':
                    from design_kit import model_state
                    model_state.validate_edit(p.s,b)
                    return self.answer(dict(allowed=p.s['revision']==b.get('revision') and wf.local_rebuild(p.s,b)))
                if op=='context':return self.answer(timeline.describe(p.s,b))
                if op=='matrix':
                    from design_kit import model_state
                    model_state.validate_edit(p.s,b)
                    demand(b.get('revision')==p.s['revision'],'当前版本已变，请重新打开设计表。')
                    a=wf.current(p.s)
                    demand(a and not a['design'].get('questions'),'请先完成提案。')
                    return self.answer(variants.inspect(a['design'],b.get('text',''),p.s['locks'],wf.effective(p.s),wf.check_locks))
                if op=='act':p.action(b)
                if op in ('get','act'):return self.answer(p.public())
                v=wf.artifact(p.s,b.get('build',''));base=p.dir/v['build']
                if op=='mesh':
                    if 'mesh.bin' in v.get('hashes',{}):demand(execution.verified(base,'mesh.bin',v['hashes']),'显示网格与当前版本不符，请重新建模。')
                    return self.answer(dict(faces=v['report']['faces'],bytes=wf.base64.b64encode((base/'mesh.bin').read_bytes()).decode()))
                saved=wf.export_entry(p,b)
                base=p.dir/saved['build']
                if op=='zip':receipt=wf.review.receipt(p.s,saved)
            if op=='native':return self.answer(dict(url=native(base)))
            if op=='step':return self.answer((base/'model.step').read_bytes(),'application/octet-stream')
            if op=='zip':
                buf=io.BytesIO()
                with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED) as z:
                    for f in ('model.step','model.py','model.scadpkg','verification.json'):z.write(base/f,f)
                    if saved['design'].get('components'):
                        for name in sorted(saved['hashes']):
                            if re.fullmatch(r'unit[0-9]+\.py',name):z.write(base/name,name)
                    multi=bool(saved['design'].get('components'))
                    sdk=(saved['report'].get('execution') or {}).get('sdk') or capabilities.SDK
                    notes=['# 从交付源码重建','',f'原构建使用 SimpleCADAPI {sdk}。先解压到一个新目录，在已安装对应版本的环境里运行。','',
                           '保留 model.py 和全部 unit 文件在同一目录。改动总装 model.py 顶部的参数即可联动各件。' if multi else
                           'model.py 包含参数和完整建模步骤。修改顶部 scad.var 的默认值即可改尺寸。','',
                           '```powershell','sca run model.py --no-cache --out rebuilt.scadpkg',
                           'sca export rebuilt.scadpkg --format step --output-dir result','```','',
                           '原始 STEP 和 verification.json 对应交付时的参数。更改尺寸后请核对 result 里的新实体和连接处。']
                    notes+=['','requirements.txt固定原构建的SimpleCADAPI版本；delivery-manifest.json记录文件摘要和保存版本。',
                            '源码改变后，包内旧摘要和检查结论仍只对应原交付版本，不代表新模型已经验证。']
                    if multi:
                        notes+=['','## 装配清单','']+[f"- {part['label']}（{part['id']}）" for part in saved['design']['components']]
                        links=saved['report'].get('assembly',{}).get('interfaces',[])
                        if links:
                            names={p['id']:p['label'] for p in saved['design']['components']}
                            notes+=['','## STEP 中的配合','']+[f"- {names[row['a']]} ↔ {names[row['b']]}　{row['summary']}" for row in links]
                            from design_kit.fasteners import installation_notes
                            notes+=installation_notes(links,names)
                        for spin in saved['report'].get('assembly',{}).get('spins',[]):
                            if spin.get('sampled'):
                                note='分角度检查，未证明连续可转。已查 '+ '、'.join(f"{a}°" for a in spin['angles'])
                            else:note='360° 旋转包络没有发现干涉。'
                            notes.append(f"- {names[spin['id']]}　{note}")
                        for motion in saved['report'].get('assembly',{}).get('motions',[]):
                            carried='、'.join(names[k] for k in motion.get('carried',[]) if k in names)
                            note='抽查了若干位置，未验证全程' if motion.get('sampled') else '所示行程未发现干涉'
                            notes.append(f"- {names[motion['id']]}　沿 {motion['axis']} 试移 {motion['travel']:g} mm，{note}。"+('随动部件有'+carried+'。' if carried else ''))
                        notes+=['','源文件保存初始位置。运动检查对应简化的刚体几何，不包含驱动、承载或锁紧验证。']
                    if (saved['report'].get('criteria') or {}).get('physical_limit'):
                        notes+=['',saved['report']['criteria']['physical_limit']]
                    z.writestr('装配重建.md' if multi else '零件重建.md','\n'.join(notes)+'\n')
                    z.writestr('session.json',json.dumps(receipt,ensure_ascii=False,indent=2))
                    z.writestr('design.json',json.dumps(saved,ensure_ascii=False,indent=2))
                    from design_kit import model_state
                    z.writestr('model-reference.json',json.dumps(model_state.reference(p.s,saved),ensure_ascii=False,indent=2))
                    z.writestr('evidence.json',json.dumps(dict(build=saved['build'],version=saved['number'],
                           decisions=saved.get('decisions',[]),rules=saved.get('rules',{}),
                           criteria=saved['report'].get('criteria'),pair=saved['report'].get('pair'),
                           interfaces=saved['report'].get('assembly',{}).get('interfaces',[]),
                           spins=saved['report'].get('assembly',{}).get('spins',[]),
                            motions=saved['report'].get('assembly',{}).get('motions',[]),delivery=saved.get('receipt',{}),
                           interface_methods=saved['report'].get('assembly',{}).get('interface_methods',[]),
                           workflow=saved.get('trace',{})),ensure_ascii=False,indent=2))
                from design_kit import delivery,model_state
                package=delivery.add_manifest(buf.getvalue(),saved,model_state.reference(p.s,saved))
                return self.answer(package,'application/zip')
            raise ValueError('不支持的请求')
        except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError):pass
        except Exception as e:self.answer(dict(error=timeline.public_error(e)),status=422)
    def log_message(self,*args):pass

def main():
    show='--open' in sys.argv
    try:svc=server.ThreadingHTTPServer((HOST,PORT),Studio)
    except OSError:
        if json.load(urllib.request.urlopen(URL+'/studio/status',timeout=3)).get('studio_release')!=1170:raise
        if show:webbrowser.open(URL)
        return
    wf.load()
    if show:threading.Timer(.35,webbrowser.open,args=(URL+'/#sca-window='+WINDOW_ACCESS,)).start()
    print('SCA Studio',URL,flush=True)
    try:svc.serve_forever()
    finally:
        foresight.runner.close()
        execution.runner.close()
        for p,_ in editors.values():
            if p.poll() is None:p.terminate()
if __name__=='__main__':main()
