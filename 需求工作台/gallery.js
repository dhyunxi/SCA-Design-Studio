'use strict';
// The conversation owns the immutable recipes. The review pane owns only unsaved trial values.
const gallery=(()=>{
  let project='',mode='all',term='',scroll=0,watch=null,rendering=false,queue=[],reader=null;
  let detail=null,copying=false;
  const cache=new Map(),meshes=new Map(),inflight=new Map();
  // A displayed model or an in-flight thumbnail may also serve the first full-size frame.
  // Never reuse trial edits. Workbench checks and builds always go through the normal API.
  function remember(id,key,mesh){
    if(!key||!mesh?.meshes?.sketch||mesh.conflict||mesh.meshes.sketch.length>10*1024*1024)return;
    meshes.set(id+'-'+key,mesh);
    if(meshes.size>5)meshes.delete(meshes.keys().next().value)
  }
  async function original(id,key){
    const k=id+'-'+key;
    if(meshes.has(k))return meshes.get(k);
    if(inflight.has(k))return inflight.get(k);
    const job=api('sketch',{id,revision:0,previewKey:key,client:crypto.randomUUID(),sequence:1,values:{}});
    inflight.set(k,job);
    try{const result=await job;remember(id,key,result);return result}
    finally{inflight.delete(k)}
  }
  function onCanvas(mesh){
    const item=models().find(v=>v.current&&v.matches);
    if(item)remember(state.id,item.key,mesh)
  }
  // Small, disposable local thumbnails speed up subsequent visits. Recipes are authoritative.
  async function cachedPicture(key,src){
    if(!window.caches)return '';
    try{
       const album=await caches.open('sca-preview-images-v1'),url='/preview-image/'+key;
       if(!src)return (await (await album.match(url))?.text())||'';
       if(src.length<450000)await album.put(url,new Response(src))
    }catch{}
    return ''
  }
  const pad=key=>'data-key="'+E(key)+'"';
  const when=t=>String(t||'').replace('T',' ').slice(5,16);
  const time=t=>String(t||'').replace('T',' ');
  const models=()=>state.previews||[];
  const ideas=()=>state.dialogue.filter(r=>r.kind==='ideas'&&r.milestones?.length)
      .flatMap(r=>r.milestones.map((idea,i)=>({...idea,key:r.id+'-'+i,round:r.id,index:i,at:r.at,kind:'idea'})));
  const count=()=>models().length+ideas().length+(state.sources||[]).length;
  const reviewing=()=>!!detail?.model;
  const own=(r)=>models().find(m=>m.rounds.includes(r.id));
  const picture=r=>r.type?.startsWith('image/');
  const label=m=>m.number?'已保存 '+version(m.number):m.kind==='manual'?'手调稿':m.kind==='restored'?'按记录还原':
     m.current?'当前模型':m.kind==='built'?'试建稿':'预览稿';
  const photos=()=>[...new Map((state.sources||[]).filter(picture).map(f=>[f.sha,{key:f.id,kind:'image',title:f.name,sha:f.sha,at:f.at}])).values()];
  const entries=()=>[...models().slice().reverse(),...ideas(),...photos()].sort((a,b)=>time(b.at).localeCompare(time(a.at)));
  const history=()=>entries().filter(v=>v.rounds);
  const note=v=>[label(v),when(v.at)].join(' · ');
  function shortcut(r){
    const m=own(r);
    if(m)return btn('reviewModel',icon('cube')+'打开这版','link round-preview',pad(m.key)+' title="'+E(m.title)+' · 查看或试调"');
    const input=models().find(x=>x.submitted===r.id);
    if(input)return btn('reviewModel',icon('sliders')+'当时的手调稿','link round-preview',pad(input.key));
    return ''
  }

  function stop(){
    watch?.disconnect();watch=null;queue=[]
  }
  function close(){
    if($('#previewShelf'))scroll=$('#libraryPanel').scrollTop;
    stop();detail=null;
    $('#galleryNav').hidden=true;$('#galleryNav').replaceChildren();
    $('#libraryPanel').classList.remove('review-model');
    if($('#workspace').classList.contains('reviewing')){
      $('#library').innerHTML=icon('folder')+'文件<span id="fileTotal"></span>';
      $('#workspace').classList.remove('reviewing')
    }
    $('#fileContainer').classList.remove('gallery-content')
  }
  function start(){project=state.id;mode='all';term='';scroll=0}
  function card(v){
    const model=!!v.rounds,photo=v.kind==='image';
    const name=model?label(v):photo?'参考图':v.sketch?'构思图':'文字构思';
    const what=model?'查看并试调':photo?'查看原图':'查看构思';
    const todo=model?'reviewModel':photo?'lookSource':'ideaPreview';
    const attributes=pad(v.key)+' title="'+E(v.title+' · '+when(v.at)+(model&&v.request?' · '+v.request:''))+'" aria-label="'+E(what+' · '+v.title+' · '+noteFor(v))+'"';
    const picture=model||photo?'<span class="thumb" data-thumb="'+E(v.key)+'"><span class="loading-picture">'+icon(model?'cube':'file')+'</span></span>':
           v.sketch?surface.ideaDrawing(v.sketch):'<span class="words">'+E(v.reason||v.request)+'</span>';
    const timeText=when(v.at);
    return btn(todo,
      '<span class="card-picture">'+picture+'<span class="kind">'+E(name)+'</span></span>'+
      '<span class="card-label">'+E(v.title)+'</span><span class="card-meta"><time>'+E(v.detail||timeText)+'</time><span>'+
      (model?'试调 '+icon('sliders'):photo?'原图 '+icon('open'):'查看 '+icon('open'))+'</span></span>',
      'preview-card '+(model?'object-card':photo?'image-card':'idea-card'),attributes)
  }
  function noteFor(v){return v.rounds?note(v):when(v.at)}

  // One local, offscreen renderer for visible thumbnails. It never moves the live camera.
  function stash(key,src){
    if(!src||src.length>2400000)return;
    cache.set(key,src);
    if(cache.size>60)cache.delete(cache.keys().next().value)
  }
  async function thumbnail(id,v){
    if(!v.rounds){
       const o=await api('source',{id,source:v.key});
       if(!/^image\/(png|jpeg|jpg|webp)$/i.test(o.kind))throw Error('不支持的图片');
       return 'data:'+o.kind+';base64,'+o.original
    }
    const res=await original(id,v.key);
    if(!res.meshes?.sketch)return '';
    reader??=makeViewer(()=>{},document.createElement('canvas'),document.createElement('select'));
    try{
       reader.paint({...res,bytes:res.meshes.sketch,readOnly:true},false);
       return reader.partImages([null],336)?.[0]
    }finally{reader.clear()}
  }
  function put(node,src,model){
    if(!node.isConnected)return;
    if(src){
       const image=new Image();image.alt='';image.src=src;node.replaceChildren(image)
    }else node.innerHTML='<span class="missing-picture">'+icon(model?'cube':'file')+(model?'打开查看尺寸':'未能读取原图')+'</span>'
  }
  async function drain(){
    if(rendering)return;
    rendering=true;
    try{
      while(queue.length){
         const {node,id,v,key}=queue.shift();
         if(!node.isConnected||id!==state.id)continue;
         let src=cache.get(key);
         if(!src&&v.rounds)src=await cachedPicture(key);
         if(!node.isConnected||id!==state.id)continue;
         if(!src)try{
           src=await thumbnail(id,v);
           if(v.rounds&&src)cachedPicture(key,src)
         }catch{}
         stash(key,src);
         put(node,src,v.rounds)
      }
    }finally{rendering=false}
  }
  function loadImages(values){
     stop();
     const byKey=new Map(values.map(v=>[v.key,v]));
     const id=state.id;
     watch=new IntersectionObserver((batch,observer)=>{
        if(observer!==watch)return;
        for(const item of batch){
           const node=item.target,v=byKey.get(node.dataset.thumb);
           if(!v||!item.isIntersecting)continue;
           observer.unobserve(node);
           const key=id+'-'+(v.sha||v.key);
           if(cache.has(key))put(node,cache.get(key),v.rounds);
           else queue.push({node,v,key,id})
        }
        drain()
     },{root:$('#libraryPanel'),rootMargin:'90px'});
     for(const node of $$('#previewShelf [data-thumb]'))watch.observe(node)
  }
  function draw(files){
     if(state.id!==project)start();
     const values=entries();
     const missing=state.dialogue.filter(r=>r.status==='proposal'&&r.features&&!own(r)).reverse();
     const box=$('#fileContainer');
     if($('#previewShelf'))scroll=$('#libraryPanel').scrollTop;
     box.classList.add('gallery-content');
     const groups=[['all','全部']];
     if(values.some(v=>v.rounds))groups.push(['models','模型']);
     if(values.some(v=>!v.rounds))groups.push(['pictures','图片与构思']);
     if(files)groups.push(['files','其他文件']);
     if(!groups.some(([k])=>mode===k))mode='all';
     const toolbar=values.length&&groups.length>2?'<div class="gallery-modes" role="group" aria-label="筛选文件">'+groups.map(([k,t])=>btn('filterGallery',t,'',pad(k)+' aria-pressed="'+(k===mode)+'"')).join('')+'</div>':'';
     const search=values.length>=5?'<label class="gallery-search">'+icon('search')+'<input type="search" aria-label="搜索预览" id="previewSearch" placeholder="搜索预览" value="'+E(term)+'"></label>':'';
     const lost=missing.length?'<details id="oldPreviews"><summary>仅有文字记录的早期提案 · '+missing.length+'</summary>'+
         '<p>当时没有保存完整模型，可以查看原说明。</p>'+missing.map(r=>'<details><summary>'+E(r.title)+' · '+E(when(r.at))+'</summary><p>'+E(r.answer)+'</p></details>').join('')+'</details>':'';
     const empty=!values.length&&!files&&!missing.length?'<div class="file-empty">'+icon('folder')+'<h3>这里会留下每轮的模型和图片</h3><p>也可以把图纸、规格表或 STEP 拖到这里。</p>'+btn('attach','选择资料','primary')+'</div>':'';
     box.innerHTML='<div id="previewShelf" class="file-list"><div class="gallery-head"><h2>项目文件</h2>'+search+'</div>'+
       shelf.localFiles()+toolbar+'<div id="previewResults"></div>'+lost+'<div id="otherFiles">'+files+'</div>'+empty+'</div>';
     const searchBox=$('#previewSearch');
     if(searchBox)searchBox.oninput=()=>{term=searchBox.value;filter()};
     filter(values);$('#libraryPanel').scrollTop=scroll
  }
  function filter(all=entries()){
    const q=term.trim().toLowerCase();
    const shown=all.filter(v=>(mode==='all'||(mode==='models'&&v.rounds)||(mode==='pictures'&&!v.rounds))
          &&(!q||[v.title,v.request,v.reason,v.detail,noteFor(v)].join(' ').toLowerCase().includes(q)));
    for(const node of $$('.gallery-modes button'))node.setAttribute('aria-pressed',String(node.dataset.key===mode));
    $('#otherFiles').hidden=!!q||!['all','files'].includes(mode);
    if(mode==='files'&&$('#otherFiles .file-group'))$('#otherFiles .file-group').open=true;
    if($('#oldPreviews'))$('#oldPreviews').hidden=!!q||!['all','models'].includes(mode);
    const search=$('.gallery-search');if(search)search.hidden=mode==='files';
    $('#previewResults').innerHTML=shown.length?'<div class="preview-grid">'+shown.map(card).join('')+'</div>':
      q?'<p class="gallery-empty">没有找到这份预览。'+btn('filterGallery','显示全部','link',pad('all'))+'</p>':'';
    loadImages(shown)
  }
  function nav(m){
    const pane=$('#galleryNav'),all=history(),i=all.findIndex(t=>t.key===m.key);
    const step=(pos,action,title)=>btn('reviewModel',icon('right'),'quiet '+action,
       (all[pos]?pad(all[pos].key):'disabled')+' title="'+title+'" aria-label="'+title+'"');
    pane.hidden=false;
    pane.innerHTML=(all.length>1?'<span class="review-nav">'+step(i+1,'older-preview','上一版')+step(i-1,'newer-preview','下一版')+'</span>':'')+
        (m.rounds.length||m.submitted?btn('gallerySeek',icon('msg')+'<span>原对话</span>','quiet','title="定位到当时的对话" aria-label="定位原对话" '+pad(m.rounds[0]||m.submitted)):'')+
        btn('forkPreview',icon('compose')+'另开对话继续','primary','disabled title="保留现在的试调，在同一工作区新建副本"')
  }
  async function review(key){
    const m=models().find(m=>m.key===key);
    if(!m)throw Error('请重新打开这份预览。');
    if(detail?.model?.key===key)return;
    if(tab==='design')switchTab('talk');
    surface.finish();surface.saveLocal(true);
    docHub.beginPreview();
    const here=detail={model:m,id:state.id};
    $('#libraryPanel').classList.add('review-model');
    $('#workspace').classList.add('reviewing');
    $('#library').innerHTML=icon('back')+'全部文件<span id="fileTotal"></span>';
    const root=$('#fileContainer');nav(m);
    root.innerHTML='<div class="replay-info">'+icon('clock')+'<span>回看 · 试调不会改动当前模型，关闭后还原</span></div>';
    const frame=document.createElement('iframe');
    frame.title='试调历史模型 · '+m.title;
    const ready=new Promise((resolve,reject)=>{
       frame.onload=()=>resolve(frame.contentWindow.replayDesk);
       frame.onerror=()=>reject(Error('预览没有加载成功。'))
    });
    frame.src='/studio.html?replay';
    root.append(frame);
    try{
       const [desk,s]=await Promise.all([ready,api('replay',{id:here.id,previewKey:key})]);
       if(here!==detail)return;
       if(!desk)throw Error('没有载入试调工具。');
       await desk.mount({...s,added_components:m.added_components},m.title,note(m),()=>original(here.id,key));
       if(here!==detail)return;
       here.desk=desk;
       $('#galleryNav [data-a="forkPreview"]').disabled=false
    }catch(err){
       if(here!==detail)return;
       frame.remove();
       root.innerHTML='<div class="gallery-empty">'+E(err.message)+' '+btn('library','返回文件','link')+'</div>'
    }
  }
  function showIdea(key){
    const v=ideas().find(v=>v.key===key);if(!v)throw Error('没有找到当时的构思。');
    if(tab==='design')switchTab('talk');
    docHub.beginPreview();detail={idea:v};
    $('#fileContainer').innerHTML='<div class="idea-history" data-round="'+E(v.round)+'"><div class="line">'+
      btn('library',icon('back')+'全部文件','link')+'<time>'+E(when(v.at))+'</time></div>'+
      surface.ideaDrawing(v.sketch)+'<h2>'+E(v.title)+'</h2><p>'+E(v.reason||v.request)+'</p>'+
      (v.sketch?btn('downloadIdea','保存线稿','outline',pad(v.key)):'')+
      (state.awaiting||working()?btn('gallerySeek','回看这轮对话','outline',pad(v.round)):
         btn('chooseIdea','用这个方向 '+icon('arrow'),'primary','data-idx="'+v.index+'"'))+'</div>'
  }
  function beforeSend(){
    modal('要继续改哪一版？','<p>回到当前模型会保留原输入。另开对话会带上试调结果和输入的文字，等你确认后再发送。'+(docHub.count()?'附件仍留在原对话。':'')+'</p>'+
        '<div class="line">'+btn('modelView','回到当前模型','outline')+btn('forkPreview','另开对话继续','primary','data-carry="yes"')+'</div>')
  }
  function beforeExport(){
    const m=detail?.model;
    if(!m)return;
    modal('导出这版模型','<p>要导出试调后的形状，请先在副本中核验并保存。</p>'+
      '<div class="line">'+(m.number?btn('exports','导出原版 '+version(m.number),'outline','data-idx="'+m.number+'"'):btn('modelView','回到当前模型','outline'))+
      btn('forkPreview','另开对话继续','primary')+'</div>')
  }
  async function fork(carry){
    if(copying||sending)return;
    if(!detail?.desk||pendingImport)return notify('请等预览和资料加载完成。');
    const text=carry?typing:'';
    const here=detail,{values,issue,needsRepair}=here.desk.read();
    if(issue)return notify(issue);
    const action=$('#galleryNav [data-a="forkPreview"]');
    copying=true;action.disabled=true;closeDialog();
    try{
       const result=await api('fork',{id:here.id,previewKey:here.model.key,values});
       await shelf.refresh();
       if(here!==detail)return notify('副本已放在原工作区。');
       await openProject(result.id);
       if(state.id===result.id){
          if(text)harness.fill(text);
          notify(needsRepair?'已另开待修稿。可以继续调尺寸，或让 AI 帮忙修正。':'已在新对话中打开，原模型未变。')
       }
    }finally{copying=false;action.disabled=false}
  }
  function downloadIdea(v){
    if(!v?.sketch)throw Error('这条构思没有可保存的线稿。');
    const box=document.createElement('div');box.innerHTML=surface.ideaDrawing(v.sketch);
    const svg=box.querySelector('svg');
    if(!svg?.querySelector('path.idea-body'))throw Error('参考图缺少主体轮廓。');
    svg.setAttribute('width','1080');svg.setAttribute('height','1080');
    for(const path of svg.querySelectorAll('path')){
      const kind=path.getAttribute('class').slice(5);
      path.setAttribute('stroke',kind==='context'?'#90a0ba':'#273f94');
      path.setAttribute('stroke-width',kind==='line'?'.7':'1');
      path.setAttribute('stroke-linejoin','round');
      path.setAttribute('fill',kind==='body'?'#dce5fe':kind==='void'?'white':'none')
    }
    const file=new Blob([new XMLSerializer().serializeToString(svg)],{type:'image/svg+xml;charset=utf-8'});
    const url=URL.createObjectURL(file),link=document.createElement('a');
    link.download='参考线稿-'+String(v.title).replace(/[<>:"/\\|?*]/g,'-')+'.svg';
    link.href=url;link.click();setTimeout(()=>URL.revokeObjectURL(url),30000)
  }
  const commands=new Set(['downloadIdea','filterGallery','reviewModel','forkPreview','ideaPreview','gallerySeek']);
  async function run(button){
    const {a,key,idx}=button.dataset;
    switch(a){
      case 'filterGallery':
        mode=key;
        if(mode==='files'||mode==='all'){term='';if($('#previewSearch'))$('#previewSearch').value=''}
        filter();return;
      case 'reviewModel':return review(key);
      case 'forkPreview':return fork(button.dataset.carry==='yes');
      case 'downloadIdea':{
        const round=button.closest('[data-round]')?.dataset.round;
        const v=key||round?ideas().find(x=>x.key===(key||round+'-'+idx)):state.next_plan?.milestones?.[idx];
        return downloadIdea(v)
      }
      case 'ideaPreview':return showIdea(key||button.closest('[data-round]')?.dataset.round+'-'+idx);
      case 'gallerySeek':
        document.body.classList.remove('see-work');harness.seek({round:key,field:'entry'});return
    }
  }
  return {has:a=>commands.has(a),run,draw,shortcut,start,close,count,beforeSend,beforeExport,reviewing,onCanvas}
})();
if(window===window.parent){
  window.galleryBack=()=>{if(gallery.reviewing())docHub.showList()};
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&!e.isComposing&&overlay.hidden&&gallery.reviewing())window.galleryBack()
  },true)
}
