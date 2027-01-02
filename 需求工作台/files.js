'use strict';
const visualNotes=(()=>{
 const kinds={explicit_dimension:'图中标注',visible_shape:'可见结构',inference:'推断',unknown:'未知'};
 const statuses={stale_source:'图片已变更，需重新核对',stale_model:'模型已变更，需重新核对',cross_model:'不属于当前项目',unbound_model:'项目关联未确认',unresolved_target:'建模对象尚未关联',incomplete:'部分依据不可用',missing_observations:'尚无区域依据'};
 const region=r=>Array.isArray(r)&&r.length===4&&r.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=1)&&r[0]<r[2]&&r[1]<r[3];
 function targets(data){
   const targetKinds={parameters:'参数',features:'特征',components:'部件'};
   const geometryLabels={recorded_build:'已关联当前构建，图文符合性待验证',not_built:'已关联构造对象，尚未构建',stale_evidence:'依据已过期，需重新核对',unresolved_geometry:'尚未关联到构造对象'};
   return '<details class="visual-targets"><summary>按建模对象查依据</summary>'+((data.target_index||[]).map(target=>
     '<section class="visual-note"><b>'+E((targetKinds[target.kind]||'对象')+' · '+target.label)+'</b> <small>'+E(target.id)+'</small>'+
     (target.geometry?'<p>'+E(geometryLabels[target.geometry.status]||'构建关联待核对')+
       (target.geometry.occurrence_ids?.length?' · 部件 '+E(target.geometry.occurrence_ids.join('、')):'')+'</p>':'')+
     (!target.present?'<p>对象已不存在，需重新关联。</p>':'')+target.observations.map(ref=>{
       const row=data.rows?.[ref.row_index];if(!row)return '';
       return '<p>'+E((ref.row_index+1)+' · '+(kinds[row.kind]||'观察')+' · '+row.text)+' <small>'+E(statuses[ref.status]||'待核对')+'</small></p>'+
         (row.source?.attachment_id?btn('lookSource','查看原图','outline','data-key="'+E(row.source.attachment_id)+'"'):'');
     }).join('')+'</section>').join('')||'<p>当前观察尚未关联参数、特征或部件。</p>')+'</details>';
 }
 function summary(data){
   if(!data)return '';
   const rows=data.rows||[],note=statuses[data.status]||'图像观察尚待核对';
   const uncertain=row=>['inference','unknown'].includes(row.kind),count=rows.filter(uncertain).length;
   const render=(row,i)=>
     '<section class="visual-note"><b>'+E((i+1)+' · '+(kinds[row.kind]||'观察'))+'</b><p>'+E(row.text)+'</p>'+
     (row.quote?'<blockquote>'+E(row.quote)+'</blockquote>':'')+
     '<small>'+E(statuses[row.status]||'待核对')+' · 图片版本 '+E(row.source?.source_revision??'未知')+'</small>'+
     (row.source?.attachment_id?btn('lookSource',region(row.region)?'查看原图与区域':'查看原图','outline','data-key="'+E(row.source.attachment_id)+'"'):'')+'</section>';
   return '<details class="visual-notes panel"><summary>图像依据 · '+rows.length+' 条'+(count?' · '+count+' 项推断或未知':'')+'</summary><p>'+E(note)+'。来源可追溯不代表尺寸或几何已验证。</p>'+
     (count?'<section class="visual-uncertainties"><h4>推断与未知</h4><p>以下内容尚未确认，不能直接作为精确尺寸或新增结构。</p>'+rows.map((row,i)=>uncertain(row)?render(row,i):'').join('')+'</section>':'')+
     rows.map((row,i)=>uncertain(row)?'':render(row,i)).join('')+
     (data.rejected?.length?'<p>另有 '+data.rejected.length+' 条依据未能关联，请重新核对。</p>':'')+targets(data)+'</details>';
 }
 function figure(pic,file,key,data){
   const rows=(data?.rows||[]).map((row,i)=>({row,n:i+1})).filter(({row})=>key&&row.source?.attachment_id===key&&row.source.sha256===file.sha&&region(row.region));
   const boxes=rows.map(({row,n})=>{const [x,y,a,b]=row.region;return '<rect x="'+x*1000+'" y="'+y*1000+'" width="'+(a-x)*1000+'" height="'+(b-y)*1000+'"/><text x="'+x*1000+'" y="'+Math.max(20,y*1000-5)+'">'+n+'</text>'}).join('');
   return '<span class="visual-figure"><img src="'+E(pic)+'" alt="'+E(file.name)+'">'+(boxes?'<svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-label="模型报告的图像区域，尚待核对">'+boxes+'</svg>':'')+'</span>';
 }
 return {summary,figure,region};
})();
const docHub=(()=>{
 const stash=new Map(),limit=12*1024**2,ext=n=>String(n).split('.').pop().toLowerCase(),safeName=n=>n.replace(/[\\/:*?"<>|\u0000-\u001f]/g,'-').slice(0,164);
 let page='model',selected=null,refView=null,token=0,importId=0,previewURL=null,prevMode='model';
 const maxCat=6;
 const attr=v=>' data-key="'+E(v)+'"',ix=n=>' data-idx="'+Number(n)+'"';
 function items(id=state?.id){return stash.get(id)||[]}
 function count(){return items().length}
 function cuts(n){return n>=1048576?(n/1048576).toFixed(1)+' MB':n>=1024?Math.ceil(n/1024)+' KB':n+' B'}
 const small=(f)=>f.kind==='step'?'本机测量摘要':f.kind?.startsWith('image/')?'图片':ext(f.name)==='pdf'||ext(f.name)==='docx'?'提取的正文':cuts(f.size||0);
 const group=f=>['step','stp','scadpkg'].includes(ext(f))?'solid':['png','jpg','jpeg','webp'].includes(ext(f))?'picture':['csv','json','py'].includes(ext(f))?'data':'text';
 const badge=name=>'<span class="file-tag '+group(name)+'">'+E(ext(name).toUpperCase().slice(0,5)||'FILE')+'</span>';
 function chip(action,file,detail,attrs='',small=false){
   return btn(action,badge(file)+'<span><strong>'+E(file)+'</strong>'+(detail?'<small>'+E(detail)+'</small>':'')+'</span>'+icon('corner'),
          'file-chip'+(small?' compact':''),attrs+' title="'+E(file)+'"')
 }
 const imageRoles=[['unspecified','未指定视图'],['drawing','工程图'],['sketch','草图'],['photo','照片'],['front','正视图'],['top','俯视图'],['side','侧视图'],['section','剖面图'],['detail','局部图']];
 const roleInput=(f,n)=>f.kind?.startsWith('image/')?'<select data-image-role="'+n+'" aria-label="'+E(f.name)+'的视图类型">'+imageRoles.map(([v,label])=>'<option value="'+v+'"'+((f.role||'unspecified')===v?' selected':'')+'>'+label+'</option>').join('')+'</select>':'';
 const refById=id=>state.sources?.find(v=>v.id===id);
 const sourceCard=(f,small=false)=>chip('lookSource',f.name,f.type==='step'?'STEP · 已测量':cuts(f.size),attr(f.id),small);
 const attachmentCards=files=>files?.length?'<div class="file-strip">'+files.map(f=>sourceCard(f,true)).join('')+'</div>':'';
 function draftStrip(){
    if(!count()&&!pendingImport)return '';
    return '<div class="attachment-strip">'+items().map((f,n)=>'<div class="attachment">'+
      btn('inspect',f.image?'<img alt="" src="'+E(f.image)+'">':badge(f.name),'open-att',ix(n)+' title="预览 '+E(f.name)+'"')+
      btn('inspect','<span>'+E(f.name)+'</span><small>'+E(small(f))+'</small>','att-label',ix(n))+
      roleInput(f,n)+btn('remove',icon('x'),'quiet',ix(n)+' aria-label="移除 '+E(f.name)+'"')+'</div>').join('')+
      (pendingImport?'<div class="reading"><span class="spin"></span>正在本机读取</div>':'')+'</div>'
 }
 const contentFiles=()=>items().map(f=>f.source?{source:f.source,role:f.role||'unspecified'}:
    {filename:f.name,document:f.text||'',image:f.image||'',original:f.original||'',role:f.role||'unspecified'});
 function clear(id=state?.id){
    stash.delete(id);if(selected?.type==='local')modelView()
 }
 function switchProject(){
    importId++;pendingImport=false;modelView(false);if(refView)refView.clear()
 }
 function drawAttachments(){
   if(tab!=='design'){
     const old=$('#message'),pos=[old?.selectionStart,old?.selectionEnd],focused=old===document.activeElement;
     bottom();if(focused&&$('#message')){$('#message').focus();$('#message').setSelectionRange(...pos)}
   }
   refresh()
 }
 function queue(f){
    const list=items();
    if(list.length>=maxCat)throw Error('每次最多带 6 份资料。');
    if(list.reduce((n,o)=>n+o.size,f.size)>limit)throw Error('本轮附件合计最多 12 MB。');
    if(list.reduce((n,o)=>n+(o.text?.length||0),f.text?.length||0)>40000)throw Error('本轮资料正文合计最多 4 万字。');
    if(list.some(r=>r.sha&&r.sha===f.sha||r.source&&r.source===f.source||f.original&&r.original===f.original||f.image&&f.image===r.image))throw Error('这份资料已经在输入区。');
    stash.set(state.id,list.concat([f]))
 }
 function bytesURL(file){
   return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result));r.onerror=()=>reject(Error('无法读取文件。'));r.readAsDataURL(file)})
 }
 async function readRaw(file){
   if(!file.size||file.size>limit)throw Error('需要 1 B 至 12 MB 的文件。');
   const type=ext(file.name),f={name:file.name,size:file.size,kind:'text'};
   if(['jpg','jpeg','png','webp'].includes(type)){
     if(file.size>6*1024**2)throw Error('单张图片最多 6 MB。');
     f.kind='image/'+(type==='jpg'?'jpeg':type);f.image='data:'+f.kind+';base64,'+(await bytesURL(file)).split(',')[1];
     const image=new Image();image.src=f.image;
     try{await image.decode()}catch(e){throw Error('无法解码这张图片。')}
   }else{
     if(['txt','md','csv','json'].includes(type))f.text=await file.text();
     else if(['pdf','docx','step','stp'].includes(type)){
       const step=['step','stp'].includes(type);
       const res=await fetch(step?'/studio/intake-step':'/read/'+type,{method:'POST',headers:{'X-Workspace':'sca'},body:file});
       const r=await res.json();if(!res.ok)throw Error(r.error);
       f.text=r.text;f.kind=step?'step':'document';f.sha=r.sha;
       if(step)f.mesh=r.mesh
     }else throw Error('可用 PNG、JPEG、WebP、TXT、MD、CSV、JSON、文字 PDF、DOCX、STEP 或 STP。');
     if(!f.text?.trim()||f.text.length>40000)throw Error('正文需要 1 至 40,000 字。扫描图请转成图片。');
     f.original=(await bytesURL(file)).split(',')[1]
   }
   return f
 }
 async function addFiles(files){
   if(!files.length||!state)return;
   if(omitted.size)return notify('先处理未应用的参数或需求，再添加资料。');
   if(pendingImport)return notify('上一批资料仍在读取。');
   const id=state.id,seq=++importId,good=[],bad=[];
   if(tab!=='talk')switchTab('talk');pendingImport=true;drawAttachments();
   try{
     for(const file of files){
       if(importId!==seq||state.id!==id)return;
       if(items().length>=maxCat){bad.push('本轮最多 6 份，其余未加入。');break}
       try{
          const item=await readRaw(file);if(importId!==seq||state.id!==id)return;
          queue(item);good.push(item.name)
       }catch(e){bad.push(file.name+' · '+e.message)}
     }
   }finally{
     if(importId===seq&&state.id===id){
       pendingImport=false;drawAttachments();
       if(bad.length)modal('部分资料未能加入','<p>已加入 '+good.length+' 份。其余原因如下。</p>'+list(bad)+btn('close','知道了','primary wide'));
       else if(good.length)notify('已加入 '+good.length+' 份资料。点击文件可预览，尚未发送。')
     }
   }
 }
 function remove(n){
    const a=items();if(!a[n])return;
    if(selected?.local===a[n])modelView();
    a.splice(n,1);drawAttachments()
 }
 function saveFile(out,name){
    const a=document.createElement('a');a.href=URL.createObjectURL(out);a.download=safeName(name);document.body.append(a);a.click();
    a.remove();const u=a.href;setTimeout(()=>URL.revokeObjectURL(u),10000)
 }
 function fromBase64(base64,type='application/octet-stream'){
    return new Blob([Uint8Array.from(atob(base64),v=>v.charCodeAt(0))],{type})
 }
 function reset(){
   token++;selected=null;gallery.close();
   if(previewURL){URL.revokeObjectURL(previewURL);previewURL=null}
   if(refView)refView.clear();
   $('#reference3d').hidden=true;$('#fileContainer').replaceChildren()
 }
 function setPage(value,focus=true){
    reset();page=value;
    $('#libraryPanel').hidden=page==='model';$('#stage').hidden=page!=='model';if(state){
       $('#artActions').hidden=page!=='model';surface.intro();
       if(page==='model'&&focus)stage().catch(e=>notify(e.message))
    }
    $('#modelView').innerHTML=icon('cube')+(page==='model'?'模型':'当前模型');
    $('#modelView').classList.toggle('active',page==='model');$('#library').classList.toggle('active',page!=='model');
    $('#fileContainer').scrollTop=0;$('#libraryPanel').scrollTop=0;
    if(focus){document.body.classList.remove('chat-focus');if(innerWidth<=850)document.body.classList.add('see-work')}
    refresh()
 }
 function modelView(focus=true){setPage('model',focus)}
 function refresh(){
   if(!state)return;
   $('#fileTotal').textContent=gallery.count()+state.history.length*6+count()||'';
   $('#workLabel').textContent=page==='model'?oldView?'对照版本':state.draft?.build?'待核对':roadmap.draft()?'临时预览':last()?version(last().number):'':page==='list'?'当前项目':'预览 · 只读';
   if(page==='list')drawList()
 }
 function card(v,kind,short=false){
   const map={
     step:['model.step','三维实体 · 可旋转'],report:['verification.json','核对结果'],code:['model.py','参数化源码'],
     proposal:['design.json','参数与特征'],session:['session.json','对话与工具记录'],package:['model.scadpkg','SimpleCAD 设计包']
   };
   const [name,explain]=map[kind];return chip('openFile',name,version(v.number)+' · '+explain,ix(v.number)+attr(kind),short)
 }
 function savedCards(v){
    return '<div class="file-strip results">'+card(v,'step',true)+card(v,'report',true)+'</div>'+
      btn('versionFiles','完整设计包与其他文件 '+icon('corner'),'link',ix(v.number))
 }
 function section(v){
   return '<details class="file-group" '+(!state.previews?.length&&v.number===last().number?'open':'')+' data-version="'+v.number+'"><summary>'+E(version(v.number)+'　'+v.design.title)+'</summary>'+
     '<div class="file-grid">'+['step','report','code','proposal','session','package'].map(k=>card(v,k)).join('')+'</div>'+
     btn('exports','导出这一版或打开原生编辑器','link',ix(v.number))+'</details>'
 }
 function drawList(){
    const opened=$$('#fileContainer details[open]').map(n=>n.dataset.version);
    const sources=state.sources||[];
    const all=state.history.slice().reverse();
    const files=(count()?'<h3>等待发送</h3><div class="file-grid">'+items().map((f,i)=>chip('inspect',f.name,small(f),ix(i))).join('')+'</div>':'')+
      (sources.length?'<h3>参考资料</h3><div class="file-grid">'+sources.map(r=>sourceCard(r)).join('')+'</div>':'')+
      (state.draft?.build?'<h3>本轮模型</h3>'+btn('openCurrent',icon('cube')+'查看候选和实测结果','outline'):'')+
      (all.length?'<h3>已保存的模型与记录</h3>'+all.map(section).join(''):'');
    gallery.draw(files);
    for(const v of opened){const e=$('#fileContainer [data-version="'+v+'"]');if(e)e.open=true}
 }
 function showList(n){
    if(n||page==='model')gallery.start();
    closeDialog();setPage('list');
    if(n){const e=$('#fileContainer [data-version="'+Number(n)+'"]');if(e){e.open=true;e.scrollIntoView({block:'start'})}}
 }
 function header(name,label,buttons=''){
   return '<div class="file-header"><div class="line">'+btn('library',icon('back')+'文件','link')+
      '<div class="preview-actions">'+buttons+btn('closePreview',icon('x'),'quiet','title="关闭预览" aria-label="关闭预览"')+'</div></div>'+
      '<div class="file-name">'+badge(name)+'<div><b>'+E(name)+'</b><small>'+E(label)+'</small></div></div></div>'
 }
 function loading(name){
    closeDialog();prevMode=page==='list'?'list':'model';setPage('detail');const req=token;
    $('#fileContainer').innerHTML=header(name,'正在准备预览')+'<p class="spin-note"><span class="spin"></span> 读取文件…</p>';
    return req
 }
 function failure(req,e){
    if(req!==token)return;
    $('#fileContainer').innerHTML=header('无法预览','文件未改动')+'<div class="panel warning">'+E(e.message)+'</div>';
 }
 function showMesh(mesh){
    const cv=$('#reference3d');cv.hidden=false;
    if(!refView)refView=makeViewer(face=>{$('#refLabel').textContent=face?'面 '+face.id+' · '+face.type+(face.diameter?' · Ø'+fmt(face.diameter):''):'只读预览'},$('#readView'),$('#readAngle'));
    $('#refLabel').textContent='只读预览';refView.paint(mesh,false)
 }
 function csvView(src){
    const rows=[];let row=[],cell='',quoted=false;
    for(let i=0;i<=src.length&&rows.length<101;i++){
       const c=src[i]??'\n';
       if(c==='"'&&quoted&&src[i+1]==='"'){cell+='"';i++;continue}
       if(c==='"'&&(quoted||!cell)){quoted=!quoted;continue}
       if(!quoted&&(c===','||c==='\n')){
          row.push(cell.replace(/\r$/,''));cell='';
          if(c==='\n'){if(row.some(x=>x))rows.push(row);row=[]}
       }else cell+=c
    }
    return '<div class="sheet"><table>'+rows.slice(0,100).map((r,n)=>'<tr>'+r.slice(0,24).map(x=>n?'<td>'+E(x)+'</td>':'<th>'+E(x)+'</th>').join('')+'</tr>').join('')+'</table></div>'+
      (rows.length>100||rows.some(r=>r.length>24)?'<p>表格预览限前 100 行和 24 列。</p>':'')
 }
 function stepSummary(t){
    const [line,...rest]=t.split('\n');
    try{
      const m=JSON.parse(rest.join('\n'));
      return '<p class="step-summary">'+['x','y','z'].map(k=>fmt(m.actual[k])).join(' × ')+' mm　·　'+fmt(m.actual.volume)+' mm³</p>'+
        '<details><summary>模型会收到哪些测量值</summary><p>'+E(line)+'</p><pre>'+E(JSON.stringify(m,null,2))+'</pre></details>'
    }catch{return source(t)}
 }
 async function showSource(key,n){
    const local=!key?items()[n]:null,ref=key?refById(key):local;
    if(!ref)throw Error('这份资料已不在项目里。');
    const req=loading(ref.name);
    try{
      const o=key?await api('source',{id:state.id,source:key}):local;if(req!==token)return;
      selected={type:key?'source':'local',o,key,ref,local};
      const pic=o.image||(o.kind.startsWith('image/')?'data:'+o.kind+';base64,'+o.original:'');
      const label=(key?'原件已校验 · '+o.sha.slice(0,10):'尚未提交')+' · '+cuts(ref.size)+(o.source_revision?' · 图片版本 '+o.source_revision:'')+(o.role&&o.role!=='unspecified'?' · '+(imageRoles.find(([v])=>v===o.role)?.[1]||o.role):'');
      const kind=ext(o.name);
      const actions=key?btn('pinSource','据此保留决定','outline')+btn('reuseSource','引用到输入区','primary'):btn('remove','从输入区移除','outline',ix(n));
      let body=pic?'<div class="image-wrap">'+btn('zoomImage',visualNotes.figure(pic,o,key,state.visual_evidence),'','title="点击切换原图大小"')+'</div>':
        o.kind==='step'?stepSummary(o.text):(kind==='csv'?csvView(o.text):'')+
        (['pdf','docx'].includes(kind)?'<p>以下是送给模型的正文，不含原文件的排版和插图。</p>':'')+
        (key?'<p>选中原句后，可点“据此保留决定”。</p>':'')+
        (kind==='csv'?'<details><summary>查看原文</summary>':'')+'<pre class="file-text">'+E(o.text)+'</pre>'+(kind==='csv'?'</details>':'');
      $('#fileContainer').innerHTML=header(o.name,label,btn('saveSource',icon('export')+'下载','outline'))+
        '<div class="source-actions">'+actions+'</div><div class="preview-content">'+body+'</div>';
      if(o.kind==='step'){
        const data=o.mesh|| (await api('source-mesh',{id:state.id,source:key})).mesh;
        if(req===token)showMesh(data)
      }
    }catch(e){failure(req,e)}
 }
 function reportView(d){
    const metrics={x:'X 长度',y:'Y 宽度',z:'Z 高度',volume:'体积',hole_count:'完整内圆柱面'};
    const r=d.criteria?.required||{};
    return '<h3>STEP 回读结果</h3><p>'+E(d.valid?'实体有效':'有效性未确认')+' · '+E(d.solids)+' 个实体 · '+E(r.rows?.length||0)+' 项指定核对条件</p>'+
    '<div class="sheet"><table><tr><th>量（mm / mm³ / 段）</th><th>目标</th><th>实测</th><th>偏差</th></tr>'+
    Object.entries(d.actual).map(([k,v])=>'<tr><td>'+E(metrics[k]||k)+'</td><td>'+(k in d.expected?fmt(d.expected[k]):'—')+'</td><td>'+fmt(v)+'</td><td>'+(k in d.expected?fmt(v-d.expected[k]):'—')+'</td></tr>').join('')+'</table></div>'
 }
 async function openFile(versionId,kind){
    const v=state.history.find(x=>x.number===versionId),name={step:'model.step',report:'verification.json',code:'model.py',proposal:'design.json',package:'model.scadpkg',session:'session.json',evidence:'evidence.json'}[kind];
    if(!v||!name)throw Error('已保存版本不存在。');
    const req=loading(name),params={id:state.id,number:v.number,build:v.build,name};
    try{
       selected={type:'file',params};
       const head=header(name,version(v.number)+' · '+v.design.title,btn('download',icon('export')+'下载','primary'));
       if(kind==='step'){
         const mesh=await api('mesh',params);if(req!==token)return;
         const dims=['x','y','z'].map(k=>fmt(v.report.actual[k])).join(' × ');
         $('#fileContainer').innerHTML=head+'<p class="step-summary">'+dims+' mm · 已保存版本的回读网格</p>';showMesh(mesh);return
       }
       if(kind==='package'){
         $('#fileContainer').innerHTML=head+'<div class="preview-content"><h3>SimpleCAD 原生设计包</h3><p>包含 '+v.design.parameters.length+' 个参数、'+v.design.features.length+' 个特征。可在原生编辑器中打开此版本的工作副本。</p>'+
          btn('exports','打开导出与编辑器选项','outline',ix(v.number))+'</div>';return
       }
       const raw=await api('file',params,true),body=await raw.text();if(req!==token)return;
       const isReport=kind==='report',obj=kind==='code'?null:JSON.parse(body);
       $('#fileContainer').innerHTML=head+'<div class="preview-content">'+(isReport?reportView(obj)+'<details><summary>完整核对记录</summary>':'')+
          '<pre class="code">'+E(obj?JSON.stringify(obj,null,2):body)+'</pre>'+(isReport?'</details>':'')+'</div>'
    }catch(e){failure(req,e)}
 }
 function reuse(key){
    if(omitted.size||pendingImport)throw Error('先处理未应用的修改或正在读取的资料。');
    const ref=refById(key);if(!ref)throw Error('引用已不可用。');
    queue({source:key,size:ref.size,sha:ref.sha,name:ref.name,kind:ref.type,text:'',role:ref.role||'unspecified'})
 }
 function setup(){
    document.addEventListener('change',e=>{
      const n=e.target.dataset?.imageRole;if(n===undefined)return;
      const list=items(),f=list[Number(n)];
      if(f&&imageRoles.some(([v])=>v===e.target.value)){f.role=e.target.value;stash.set(state.id,list)}
    });
    $('#file').onchange=e=>{const files=Array.from(e.target.files);e.target.value='';addFiles(files).catch(e=>notify(e.message))};
    const zone=$('#dropZone');
    window.addEventListener('dragover',ev=>{
      ev.preventDefault();if(!Array.from(ev.dataTransfer.types).includes('Files'))return;
      const allowed=overlay.hidden&&!$('#providerDialog').open;ev.dataTransfer.dropEffect=allowed?'copy':'none';zone.hidden=!allowed
    });
    window.addEventListener('dragleave',e=>{if(!e.relatedTarget)zone.hidden=true});
    window.addEventListener('blur',()=>zone.hidden=true);
    window.addEventListener('drop',ev=>{
      ev.preventDefault();zone.hidden=true;
      if(overlay.hidden&&!$('#providerDialog').open)addFiles(Array.from(ev.dataTransfer.files)).catch(e=>notify(e.message))
    });
    document.addEventListener('selectionchange',()=>{
      if(!selected?.key||!selected.o?.text)return;
      const selection=window.getSelection();
      const start=selection?.anchorNode;
      if(!start||!$('#fileContainer').contains(start))return;
      const text=String(selection).trim().replace(/\t/g,',');
      selected.excerpt=text&&selected.o.text.includes(text)?text.slice(0,180):''
    });
    window.addEventListener('paste',ev=>{
      if(!overlay.hidden||tab!=='talk'||!ev.clipboardData?.files.length)return;
      const files=Array.from(ev.clipboardData.files);ev.preventDefault();
      addFiles(files).catch(e=>notify(e.message))
    })
 }
 const commands=new Set('openLocal modelView library versionFiles closePreview attach inspect lookSource remove openFile openCurrent fitRef saveSource pinSource reuseSource zoomImage download'.split(' '));
 async function run(a,key,idx,b){
   const n=Number(idx),o=selected?.o;
   switch(a){
     case 'modelView':closeDialog();return modelView();
     case 'library':return showList();
     case 'openLocal':return api('open-local',{group:shelf.group(),id:state.id,target:key});
     case 'versionFiles':return showList(n);
     case 'closePreview':return prevMode==='list'?showList():modelView();
     case 'attach':return $('#file').click();
     case 'remove':return remove(n);
     case 'inspect':return items()[n]?.source?showSource(items()[n].source):showSource('',n);
     case 'lookSource':return showSource(key);
     case 'openFile':return openFile(n,key);
     case 'openCurrent':
       if(oldView){oldView=false;await stage()}modelView();switchTab('check');return;
     case 'fitRef':return refView?.action('fit');
     case 'zoomImage':b.classList.toggle('actual');return;
     case 'saveSource':return saveFile(fromBase64(o.original||o.image.split(',')[1]),o.name);
     case 'pinSource':{
       if(working()||omitted.size||changed())return notify('请先完成当前操作。');
       const text=String(window.getSelection()||'').trim().replace(/\t/g,',')||selected.excerpt||'';
       workshop.editDecision(null,'',false,selected.key,o.text&&o.text.includes(text)?text.slice(0,180):'');return
     }
     case 'reuseSource':
       reuse(selected.key);switchTab('talk');drawAttachments();document.body.classList.remove('see-work');$('#message')?.focus();return notify('已引用该版本，尚未发送。');
     case 'download':{
       const p=selected.params;
       const out=await api('file',p,true);saveFile(out,version(p.number)+'-'+p.name);return
     }
   }
 }
 return {items,count,contentFiles,draftStrip,clear,switchProject,refresh,attachmentCards,savedCards,chip,
     modelView,showList,beginPreview:()=>{closeDialog();setPage('detail')},setup,run,has:a=>commands.has(a),reuse,drawAttachments,saveFile,showSource}
})();
