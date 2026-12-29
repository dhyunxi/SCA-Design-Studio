'use strict';
const shelf=(()=>{
 const home='home',desktop=matchMedia('(min-width:1240px)');
 let groups=[],items=[],folded=new Set(),showArchived=false,selected='',popupAnchor=null;
 let rail,query,tree,popup,loaded=false,busy=false,epoch=0,poll=0,dragID='';
 let hits={},lookup=0,pendingQuery=null;
 const item=id=>items.find(it=>it.id===id);
 const space=key=>groups.find(g=>g.id===key);
 const current=()=>item(state?.id);
 const group=()=>current()?.group||home;
 const phrase=()=>query.value.trim().toLowerCase();
 const small=()=>!desktop.matches;
 const stash=()=>localStorage.setItem('sca-folded-spaces',JSON.stringify([...folded]));
 const closeDrawer=()=>{if(small())toggle(false)};
 const recent=(x,date)=>x.modified.slice(0,10)===date?x.modified.slice(11,16):x.modified.slice(5,10).replace('-','/');
 const button=(cmd,label,glyph='',id='',extra='')=>'<button data-shelf="'+cmd+'" data-key="'+E(id)+'" '+extra+'>'+(glyph?icon(glyph):'')+'<span>'+E(label)+'</span></button>';
 const actionIcon=(cmd,tip,glyph,key)=>'<button class="shelf-icon" data-shelf="'+cmd+'" data-key="'+E(key)+'" title="'+E(tip)+'" aria-label="'+E(tip)+'">'+icon(glyph)+'</button>';
 function titleBar(){
   const row=current(),name=space(group())?.name||'我的设计',label=row?.title||state?.pending_action?.request||'新对话';
   $('#groupCrumb').textContent=name;$('#groupCrumb').title='定位到「'+name+'」';
   $('#title').textContent=label;$('#projects').title=label+' · 重命名对话';
   $('#projects').setAttribute('aria-label','重命名对话 '+label);
   document.title=label+' · SCA 设计工作台';
   for(const b of $$('[data-a="new"]:not([data-key])'))b.title='在「'+name+'」中新建对话'
 }
 function reveal(){
   tree.querySelector('[aria-current="page"]')?.scrollIntoView({block:'nearest'})
 }
 function snippet(text,word){
   const at=text.toLowerCase().indexOf(word);
   return !word||at<0?E(text):E(text.slice(0,at))+'<mark>'+E(text.slice(at,at+word.length))+'</mark>'+E(text.slice(at+word.length))
 }
 function threadRow(row,same,date){
   const id=row.id,running=!!actions[row.stage],active=id===state?.id;
   const name=row.title,model=row.design,archived=row.archived;
   const word=phrase(),match=word&&hits[id],matchedModel=word&&model.toLowerCase().includes(word);
   let note=same?(model&&model!==name?model.split(/[｜|]/).at(-1).trim():row.modified.slice(5,16)):'';
   if(word&&!name.toLowerCase().includes(word))note=match?.excerpt||(matchedModel?model:note);
   const details=[name,model&&model!==name?model:'',[(stages[row.stage]||''),row.versions?row.versions+' 个版本':'',row.modified].filter(Boolean).join(' · ')].filter(Boolean).join('\n');
   const mark=running?'<i class="spin"></i>':row.pinned&&!archived?icon('pin'):'';
   return '<div class="thread-row'+(active?' selected':'')+'" data-id="'+E(id)+'"'+(archived?'':' draggable="true"')+'>'+
     '<button class="thread-open" data-shelf="'+(archived?'restore':'open')+'" data-key="'+E(id)+'" title="'+E((archived?'恢复并打开\n':'')+details)+'" '+
     (active?'aria-current="page" ':'')+(archived?'aria-label="恢复并打开 '+E(name)+'"':'')+'>'+
     mark+'<span class="thread-copy"><span>'+snippet(name,word)+'</span>'+(note?'<small>'+snippet(note,word)+'</small>':'')+'</span>'+
     (archived?'<span class="unarchive">恢复</span>':'<time>'+E(recent(row,date))+'</time>')+'</button>'+
     (archived?'':actionIcon('options','管理对话 '+name,'more',id))+'</div>'
 }
 function draw(scroll=false){
   titleBar();
   const word=phrase(),archiveCount=items.filter(r=>r.archived).length;
   if(!archiveCount)showArchived=false;
   const archive=$('#archivedThreads');
   archive.hidden=!archiveCount;
   archive.innerHTML=showArchived?icon('back')+'返回对话':icon('archive')+'已归档<span>'+archiveCount+'</span>';
   $('#shelfHeading').textContent=showArchived?'已归档':word?'搜索结果':'工作区';
   $('#addGroup').hidden=showArchived;
   const matches=r=>!!(word&&hits[r.id])||[r.title,r.first,r.design,space(r.group)?.name].some(t=>t&&t.toLowerCase().includes(word));
   const rows=items.filter(r=>r.archived===showArchived&&matches(r)),counts=new Map();
   for(const r of rows)counts.set(r.title,(counts.get(r.title)||0)+1);
   const date=new Date().toLocaleDateString('sv-SE');
   const html=groups.map(g=>{
     const list=rows.filter(r=>r.group===g.id);
     if((word||showArchived)&&!list.length)return '';
     const expanded=!!word||showArchived||!folded.has(g.id);
     const head='<div class="space-head">'+
       button('fold',g.name,'folder',g.id,'class="space-name" title="'+E(g.name)+'" aria-expanded="'+expanded+'" '+
         (word||showArchived?'disabled':''))+
       (showArchived?'':'<button class="shelf-icon" data-a="new" data-key="'+g.id+'" aria-label="在'+E(g.name)+'中新建对话" title="在此工作区新建对话">'+icon('plus')+'</button>'+
         actionIcon('spaceOptions','管理工作区 '+g.name,'more',g.id))+'</div>';
     const content=list.sort((a,b)=>Number(b.pinned)-Number(a.pinned)).map(r=>threadRow(r,counts.get(r.title)>1,date)).join('');
     return '<div class="space" data-space="'+g.id+'">'+head+(expanded?(content||
       '<button class="space-empty" data-a="new" data-key="'+g.id+'">'+icon('plus')+'新对话</button>'):'')+'</div>'
   }).join('');
   const scrollTop=tree.scrollTop;
   tree.innerHTML=html||'<div class="shelf-none">'+(pendingQuery?'正在查找…':'没有找到对话')+'</div>';
   tree.scrollTop=scrollTop;
   if(scroll)reveal()
 }
 function find(){
   const word=phrase(),tag=++lookup;
   hits={};pendingQuery=null;
   if(word){
     pendingQuery=api('search-threads',{q:word}).then(found=>{
       if(tag===lookup&&word===phrase())hits=found
     }).catch(e=>{if(tag===lookup)notify(e.message)}).finally(()=>{
       if(tag===lookup){pendingQuery=null;if(word===phrase())draw()}
     })
   }
   draw();tree.scrollTop=0;
   return pendingQuery
 }
 function apply(data,scroll=false){
   const different=JSON.stringify([groups,items])!==JSON.stringify([data.groups,data.items]);
   items=data.items;groups=data.groups;
   if(different||scroll)draw(scroll);
   if(data.warning)notify(data.warning);
   clearTimeout(poll);
   if(items.some(x=>x.id!==state?.id&&actions[x.stage]))poll=setTimeout(()=>refresh(),2400)
 }
 async function refresh(scroll=false){
   if(!loaded||busy)return;
   const tag=++epoch;
   try{
     const data=await api('shelf');
     if(tag===epoch)apply(data,scroll)
   }catch(e){if(tag===epoch)notify(e.message)}
 }
 async function start(){
   const data=await api('shelf');loaded=true;apply(data);
   const available=items.filter(x=>!x.archived),last=localStorage.getItem('sca-project');
   return available.find(x=>x.id===last)?.id||available[0]?.id||null
 }
 function created(s,target){
   if(!item(s.id))items.unshift({id:s.id,group:target,title:'新对话',first:'',design:'',pinned:false,archived:false,
     stage:s.stage,revision:s.revision,modified:s.modified,versions:0})
 }
 function sync(s){
   const switched=selected!==s.id;
   selected=s.id;
   if(switched){
     dismiss();showArchived=false;query.value='';
     if(current()&&folded.delete(group()))stash();
     draw(true)
   }
   if(current()?.revision!==s.revision||items.some(x=>x.id!==s.id&&actions[x.stage]))refresh(switched)
 }
 function toggle(show,remember=false){
   if(!show)dismiss();
   rail.hidden=!show;
   document.body.classList.toggle('shelf-wide',show&&!small());
   const drawer=show&&small();
   $('#shelfShade').hidden=!drawer;
   $('header').inert=$('main').inert=drawer;
   $('#showShelf').setAttribute('aria-expanded',String(show));
   if(!small()&&remember)localStorage.setItem('sca-shelf-visible',show?'yes':'no');
   if(show){reveal();$('#shelfDivider').setAttribute('aria-valuenow',rail.offsetWidth)}
 }
 function locate(search=false){
   if(rail.hidden)toggle(true,true);
   folded.delete(group());stash();showArchived=false;query.value='';draw(true);
   if(search)query.focus();else tree.querySelector('[aria-current]')?.focus({preventScroll:true})
 }
 async function select(id){
   if(creating)return;
   const word=phrase(),hit=word&&hits[id];
   dismiss();closeDrawer();
   if(id!==state?.id)await openProject(id);
   else{++openTicket;query.value='';draw(true)}
   if(id===state?.id&&hit)harness.seek(hit,word)
 }
 async function createThread(key){
   if(!loaded||busy||pendingImport||!state){if(pendingImport)notify('正在读取附件，请稍候。');return}
   const target=key||group();
   dismiss();folded.delete(target);stash();query.value='';showArchived=false;
   const clean=state.stage==='empty'&&!state.dialogue?.length&&!typing&&!docHub.count()&&!current()?.custom&&!current()?.archived;
   closeDrawer();
   if(!clean||group()!==target)await openProject(null,target);
   else draw(true);
   $('#message')?.focus({preventScroll:true})
 }
 function dismiss(focus=false){
   if(!popup||popup.hidden)return;
   popup.hidden=true;popup.replaceChildren();
   if(focus&&popupAnchor?.isConnected)popupAnchor.focus({preventScroll:true});
   popupAnchor=null
 }
 function panel(anchor,label,body){
   if(!popup.contains(anchor))popupAnchor=anchor;
   popup.setAttribute('aria-label',label);popup.hidden=false;
   popup.innerHTML=body;
   const rect=popupAnchor.getBoundingClientRect(),fromRail=rail.contains(popupAnchor);
   const left=fromRail?Math.min(rect.right-10,rail.offsetWidth-18):rect.left;
   const top=fromRail?rect.top:rect.bottom+6;
   popup.style.left=Math.max(8,Math.min(left,innerWidth-popup.offsetWidth-12))+'px';
   popup.style.top=Math.max(8,Math.min(top,innerHeight-popup.offsetHeight-12))+'px';
   const edit=popup.querySelector('input');
   if(edit){edit.focus({preventScroll:true});edit.select()}
   else popup.querySelector('button:not(:disabled)')?.focus({preventScroll:true})
 }
 function directoryField(path=''){
  const native=!!window.chrome?.webview?.postMessage;
  return '<label class="shelf-local" for="shelfLocation">本地文件夹</label>'+
     '<div class="shelf-location"><input autocomplete="off" id="shelfLocation" placeholder="默认存入文档下的 SCA 工作区" value="'+E(path)+'">'+
     (native?button('browse','选择…'):'')+'</div>'
 }
 function configure(anchor,id){
  panel(anchor,'工作区位置','<div class="shelf-form"><b>'+E(space(id).name)+'</b>'+directoryField(space(id).directory)+
     '<p>之后的任务使用新位置，之前的文件留在原处。每条对话里的模型和记录都保留。</p>'+
     '<div class="shelf-error" role="alert" hidden></div><div class="shelf-confirm">'+
     button('cancel','取消')+button('commit','使用此文件夹','',id,'class="primary" data-op="folder"')+'</div></div>')
 }
 function nameBox(anchor,op,id){
   const thread=op==='rename',newSpace=op==='create';
   const row=item(id),name=thread?row.title:newSpace?'':space(id).name;
   const heading=thread?'重命名对话':newSpace?'新建工作区':'重命名工作区';
   const hint=newSpace?(id?'新建后将这条对话移入，保留原来的模型和记录。':'每条对话单独存放。把文本放进「参考资料」，建模时可直接引用。'):'';
   panel(anchor,heading,'<div class="shelf-form"><label for="shelfName">'+heading+'</label>'+
     '<input id="shelfName" value="'+E(name)+'" maxlength="'+(thread?120:40)+'" placeholder="'+(thread?'对话名称':'例如 家具设计')+'" autocomplete="off">'+
     (newSpace?directoryField():'')+(hint?'<p>'+hint+'</p>':'')+'<div class="shelf-error" role="alert" hidden></div><div class="shelf-confirm">'+
     (thread&&row.custom?button('reset',row.first?'恢复首句':'恢复原名','',id,'class="auto-name"'):'')+
     button('cancel','取消')+button('commit',newSpace?(id?'创建并移入':'创建'):'保存','',id,'class="primary" data-op="'+op+'"')+'</div></div>')
 }
 function options(b,id){
   const row=item(id);
   panel(b,'管理对话',button('rename','重命名','edit',id)+
     button('pinned',row.pinned?'取消置顶':'置顶','pin',id)+button('destinations','移到工作区','move',id)+
     '<hr>'+button('archive','归档','archive',id,actions[row.stage]?'disabled title="等本轮完成后再归档"':''))
 }
 function destination(b,id){
   const from=item(id).group;
   panel(b,'移到工作区','<div class="shelf-menu-title">移到工作区</div>'+groups.map(g=>
      button('move',g.name,from===g.id?'verify':'folder',id,'data-group="'+g.id+'"'+(from===g.id?' disabled':''))).join('')+
      '<hr>'+button('create','新建工作区','folderPlus',id))
 }
 function manage(b,id){
   panel(b,'管理工作区','<div class="shelf-menu-title local-overview">'+E(space(id).directory||'本地工作区')+'</div>'+
     button('folderOpen','打开工作区文件夹','folder',id)+button('refsOpen','打开参考资料','file',id)+button('folderChange','更改本地位置…','move',id)+'<hr>'+button('renameGroup','重命名','edit',id)+(id===home?'':button('dissolve','解散工作区','folder',id)))
 }
 function confirmRemoval(b,id){
   panel(b,'解散工作区','<div class="shelf-form"><b>解散「'+E(space(id).name)+'」？</b><p>所有对话都会回到「'+E(space(home).name)+'」，保留模型、文件和记录。</p>'+
      '<div class="shelf-confirm">'+button('cancel','取消')+button('remove','解散工作区','',id,'class="primary"')+'</div></div>')
 }
 async function change(data){
   if(busy)return;
   if(pendingImport&&data.op==='archived')return notify('正在读取附件，请稍候。');
   busy=true;epoch++;
   try{
     const res=await api('organize',data);
     const was=group();
     dismiss();
     if(['create','move','dissolve'].includes(data.op)){
       folded.delete(res.target);stash();query.value='';showArchived=false
     }
     if(data.op==='archived')query.value='';
     if(data.op==='archived'&&!data.value){showArchived=false;folded.delete(item(data.id)?.group);stash()}
     apply(res,true);
     if($('#previewShelf')&&typeof docHub!=='undefined')docHub.refresh();
     if(data.op==='create'||data.op==='move'){
       tree.querySelector('[data-space="'+res.target+'"]')?.scrollIntoView({block:'nearest'});
       if(data.id)tree.querySelector('[data-id="'+data.id+'"]')?.scrollIntoView({block:'nearest'})
     }
     if(data.op==='archived'){
       if(!data.value)await select(data.id);
       else if(state.id===data.id){
         const visible=items.filter(x=>!x.archived);
         await openProject(visible.find(x=>x.group===was)?.id||visible[0]?.id||null,was)
       }
     }
   }catch(e){
     const issue=popup.querySelector('.shelf-error');
     if(issue){issue.hidden=false;issue.textContent=e.message;popup.style.top=Math.max(8,Math.min(popup.offsetTop,innerHeight-popup.offsetHeight-12))+'px';$('#shelfName')?.focus()}
     else notify(e.message)
   }finally{
     busy=false;
     if(current()?.revision!==state?.revision)refresh(true)
   }
 }
 async function run(b){
   const cmd=b.dataset.shelf,id=b.dataset.key||'';
   switch(cmd){
     case 'toggle':{
       const opening=rail.hidden;toggle(opening,true);
       if(opening){refresh();if(small())$('#shelfNew').focus()}
       else $('#showShelf').focus();
       return
     }
     case 'search':return locate(true);
     case 'reveal':return locate();
     case 'renameCurrent':if(current())return nameBox(b,'rename',state.id);return;
     case 'fold':
       if(folded.has(id))folded.delete(id);else folded.add(id);
       stash();draw();tree.querySelector('[data-key="'+id+'"]')?.focus({preventScroll:true});return;
     case 'open':return select(id);
     case 'archiveView':
       query.value='';showArchived=!showArchived;draw(!showArchived);if(showArchived)tree.scrollTop=0;return;
     case 'options':return options(b,id);
     case 'spaceOptions':return manage(b,id);
     case 'folderOpen':case 'refsOpen':
       dismiss();
       return api('open-local',{group:id,target:cmd==='refsOpen'?'refs':'workspace'});
     case 'folderChange':return configure(b,id);
     case 'browse':window.chrome?.webview?.postMessage('sca:choose-folder');return;
     case 'rename':case 'renameGroup':case 'create':return nameBox(b,cmd,id);
     case 'cancel':return dismiss(true);
     case 'commit':{
       const name=$('#shelfName')?.value,op=b.dataset.op,directory=$('#shelfLocation')?.value.trim();
       return change(op==='folder'?{op,group:id,directory}:op==='renameGroup'?{op,group:id,name}:{op,id,name,directory})
     }
     case 'reset':return change({op:'reset',id});
     case 'dissolve':return confirmRemoval(b,id);
     case 'remove':return change({op:'dissolve',group:id});
     case 'pinned':return change({op:'pinned',id,value:!item(id).pinned});
     case 'archive':case 'restore':return change({op:'archived',id,value:cmd==='archive'});
     case 'destinations':return destination(b,id);
     case 'move':return change({op:'move',id,group:b.dataset.group})
   }
 }
 function keydown(ev){
   if(ev.isComposing||!overlay.hidden||$('#providerDialog')?.open)return;
   const key=ev.key.toLowerCase(),mod=ev.ctrlKey||ev.metaKey;
   if(!popup.hidden){
     if(key==='escape'){ev.preventDefault();ev.stopImmediatePropagation();dismiss(true);return}
     if(key==='enter'&&['shelfName','shelfLocation'].includes(ev.target.id)){ev.preventDefault();popup.querySelector('[data-shelf="commit"]').click();return}
     if(['arrowdown','arrowup','tab'].includes(key)){
       const controls=[...popup.querySelectorAll('input,button:not(:disabled)')];
       const step=key==='arrowup'||(key==='tab'&&ev.shiftKey)?-1:1;
       ev.preventDefault();controls.at((controls.indexOf(ev.target)+step)%controls.length)?.focus()
     }
     return
   }
   if(mod&&!ev.altKey&&['k','b'].includes(key)){
     ev.preventDefault();ev.stopImmediatePropagation();
     if(key==='k'){locate(true);query.select()}else toggle(rail.hidden,true);return
   }
   if(rail.hidden)return;
   if(ev.target===query&&['enter','arrowdown'].includes(key)){
     ev.preventDefault();
     const word=phrase();
     Promise.resolve(pendingQuery).then(()=>{
       if(document.activeElement!==query||word!==phrase())return;
       const top=tree.querySelector('.thread-open');
       if(key==='arrowdown')top?.focus();else top?.click()
     });
     return
   }
   if(key==='escape'){
     if(query.value&&rail.contains(ev.target)){query.value='';draw(true)}
     else if(showArchived&&rail.contains(ev.target)){showArchived=false;draw(true)}
     else if(small()){closeDrawer();$('#showShelf').focus()}
     else if(ev.target===query)query.blur();
     else return;
     ev.preventDefault();ev.stopImmediatePropagation();return
   }
   if(tree.contains(ev.target)&&ev.target.matches('.thread-open')){
     const choices=[...tree.querySelectorAll('.thread-open')],pos=choices.indexOf(ev.target);
     if(key==='arrowdown'||key==='arrowup'){ev.preventDefault();(key==='arrowdown'?choices[pos+1]:pos?choices[pos-1]:query)?.focus()}
     if(key==='f2'&&!showArchived){ev.preventDefault();nameBox(ev.target,'rename',ev.target.dataset.key)}
   }
 }
 function dragging(){
   const clear=()=>tree.querySelector('.receiving')?.classList.remove('receiving');
   tree.addEventListener('dragstart',e=>{
     const row=e.target.closest('.thread-row');if(!row||showArchived)return;
     dragID=row.dataset.id;e.dataTransfer.effectAllowed='move';
     e.dataTransfer.setData('application/x-sca-conversation',dragID);
     row.classList.add('moving');dismiss()
   });
   tree.addEventListener('dragover',e=>{
     if(!dragID||!Array.from(e.dataTransfer.types).includes('application/x-sca-conversation'))return;
     e.preventDefault();e.stopPropagation();
     const target=e.target.closest('.space');
     clear();
     if(!target||item(dragID)?.group===target.dataset.space){e.dataTransfer.dropEffect='none';return}
     e.dataTransfer.dropEffect='move';target.classList.add('receiving')
   });
   tree.addEventListener('dragleave',e=>{if(!tree.contains(e.relatedTarget))clear()});
   tree.addEventListener('drop',e=>{
     if(!dragID||!Array.from(e.dataTransfer.types).includes('application/x-sca-conversation'))return;
     e.preventDefault();e.stopPropagation();clear();
     const group=e.target.closest('.space')?.dataset.space;
     if(group&&item(dragID)?.group!==group)change({op:'move',id:dragID,group});
     dragID='';tree.querySelector('.moving')?.classList.remove('moving')
   });
   document.addEventListener('dragend',()=>{dragID='';clear();tree.querySelector('.moving')?.classList.remove('moving')})
 }
 function split(){
   const handle=$('#shelfDivider'),key='sca-shelf-width',style=document.documentElement.style;
   const max=()=>Math.min(420,Math.max(264,innerWidth-970));
   function size(n){
     if(n)style.setProperty('--wide-shelf',Math.min(max(),Math.max(220,Math.round(n)))+'px');
     else style.removeProperty('--wide-shelf');
     handle.setAttribute('aria-valuemin',220);
     handle.setAttribute('aria-valuemax',max());
     handle.setAttribute('aria-valuenow',rail.offsetWidth);
   }
   const fit=()=>size(Number(localStorage.getItem(key)));
   fit();window.addEventListener('resize',fit);
   handle.addEventListener('pointerdown',e=>{
     if(e.button!==0)return;
     e.preventDefault();handle.setPointerCapture(e.pointerId);document.body.classList.add('sizing')
   });
   handle.addEventListener('pointermove',e=>{if(handle.hasPointerCapture(e.pointerId))size(e.clientX)});
   handle.addEventListener('lostpointercapture',()=>{
     document.body.classList.remove('sizing');
     if(!rail.hidden)localStorage.setItem(key,rail.offsetWidth)
   });
   handle.addEventListener('keydown',e=>{
     if(!['ArrowLeft','ArrowRight'].includes(e.key))return;
     e.preventDefault();size(rail.offsetWidth+(e.key==='ArrowLeft'?-15:15));localStorage.setItem(key,rail.offsetWidth)
   });
   handle.addEventListener('dblclick',()=>{localStorage.removeItem(key);size(0)})
 }
 function setup(){
   rail=$('#designShelf');query=$('#searchProject');tree=$('#shelfGroups');popup=$('#shelfPopup');
   try{folded=new Set(JSON.parse(localStorage.getItem('sca-folded-spaces')||'[]'))}catch{}
   const responsive=()=>toggle(!small()&&localStorage.getItem('sca-shelf-visible')!=='no');
   responsive();desktop.addEventListener('change',responsive);
   query.addEventListener('input',e=>{if(!e.isComposing)find()});
   query.addEventListener('compositionend',find);
   $('#shelfShade').addEventListener('click',()=>{closeDrawer();$('#showShelf').focus()});
   tree.addEventListener('contextmenu',e=>{
     const b=e.target.closest('.thread-row,.space-head')?.querySelector('[data-shelf="options"],[data-shelf="spaceOptions"]');
     if(b){e.preventDefault();b.click()}
   });
   document.addEventListener('pointerdown',e=>{if(!popup.hidden&&!popup.contains(e.target))dismiss()},true);
   document.addEventListener('keydown',keydown,true);
   tree.addEventListener('scroll',()=>{if(popupAnchor&&tree.contains(popupAnchor)&&!popup.querySelector('input'))dismiss()});
   window.addEventListener('resize',()=>dismiss());
   window.addEventListener('focus',()=>refresh());
   window.chrome?.webview?.addEventListener('message',e=>{
     const input=$('#shelfLocation');
     if(input&&!popup.hidden&&typeof e.data==='string'&&e.data.startsWith('sca:folder:')&&e.data.length>11){
       input.value=e.data.slice(11);input.focus();input.setSelectionRange(input.value.length,input.value.length)
     }
   });
   dragging();split()
 }
 function localFiles(){
  const g=space(group());
  if(!g||!state?.id)return '';
  const d=state.draft||state.history.at(-1),has=d?.receipt?.valid&&d?.report?.pair?.ok;
  const action=(target,label)=>btn('openLocal',label,'link','data-key="'+target+'"');
  return '<section class="local-files"><div>'+icon('folder')+'<strong>'+E(g.name)+'</strong>'+
    '<span title="'+E(g.directory||'')+'">'+E(g.directory||'本地文件夹')+'</span></div>'+
    '<div>'+action('project','打开本对话文件夹')+action('refs','打开参考资料')+
    (state.latest_local_run||d?.trace?.local_run?action('run','本轮代码与检查'):'')+(has?action('delivery','已核对的模型'):'')+'</div>'+
    '<p>可直接说“按《尺寸表.txt》建模”，或“只在副本里试算，不改原件”。把文件放在工作区或「参考资料」里。</p></section>'
 }
 return {setup,start,group,sync,run,createThread,created,refresh,localFiles}
})();

