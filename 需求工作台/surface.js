'use strict';
const surface=(()=>{
 const client=crypto.randomUUID(), cache=new Map();
 let pickedCircle=null,returning=null,pins=[],partPins={},key='',chosen='',rack=false,epoch=0,serial=0,sig='',base=null,live=null,lastMesh=null,current={},posted=null,painted=null;
 let activeHold=false,stepTag='',calculation=null,problem=null,error='',pending=false,request=null,queued=null,editTimer=0,formulaTimer=0;
 let priorPose=null,persistTimer=0,history=[],redo=[],gesture='',dragging=false,record='',cameraKey='',wantExport='',storageNotice=false;
 const params=()=>editableParameters();
 const parameter=k=>params().find(p=>p.id===k);
 const read=k=>edits[k]??parameter(k)?.value;
 const isLocked=k=>Object.hasOwn(state.locks,k);
 const attr=k=>'data-key="'+E(k)+'"';
 const fixed=n=>Number.isFinite(n)?String(+n.toFixed(6)):'';

 const mark=o=>JSON.stringify(Object.entries(o).sort());
 const valid=()=>Object.values(edits).every(Number.isFinite);
 const editable=()=>!!active()?.design?.features?.length&&!active().design.questions?.length&&!!state.controls;
 const here=()=>!working()&&editable()&&!oldView&&tab!=='design'&&!$('#stage').hidden;
 const lockedOut=()=>oldView||working()||!editable();
 const baseline=()=>active()?.design?.questions?.length?active()?.before_question:active()?.design;
 const baseStamp=()=>JSON.stringify([state.id,baseline()?.parameters?.map(p=>[p.id,p.value,p.unit]),baseline()?.features?.map(p=>[p.id,p.expr]),...(baseline()?.components?.length?[baseline().components]:[])]);

 const keyName=()=>!isReplay&&state?.id?'sca-surface-15-'+state.id:'';
 const span=k=>state.controls?.spans?.[k]||{lo:0,hi:100,step:1,source:'试调'};
 const pinSet=()=>partBar.name()?(Object.hasOwn(partPins,partBar.name())?partPins[partBar.name()]:[]):pins;
 const isCount=p=>['个','件','处'].includes(p?.unit)||p?.id?.endsWith('count');
 const deltaList=()=>params().filter(p=>p.id in edits).map(p=>`${p.label} ${fixed(p.value)} → ${fixed(read(p.id))} ${p.unit}`);
 const canSave=()=>state.stage==='preview'&&!!active()?.report?.pair?.ok&&!workshop.blocked(active())&&!state.error&&!changed();
 const liveProblem=()=>problem?.level==='stop'||problem?.level==='estimate';
 const toKey=k=>k===chosen?'active':'';
 const showFiles=()=>!$('#libraryPanel').hidden;
 function saveLocal(camera=false){
   if(!state||!key||!sig||!valid()||key!==keyName()||working()||oldView||!editable())return;
   if(camera&&viewer&&painted&&$('#view').clientWidth)priorPose=viewer.workspaceFrame()||priorPose;
   try{
     localStorage.setItem(key,JSON.stringify({signature:sig,edits,chosen,part:partBar.name(),history:history.slice(-14),view:priorPose}))
   }catch{
     if(!storageNotice){storageNotice=true;notify('本地草稿空间不足，关闭前请先保存版本。')}
   }
 }
 function cameraChanged(){
    assemblyPlayer.reposition();motion.resize();
    if(!state||working()||oldView||assemblyPlayer.open()||!lastMesh)return;
    clearTimeout(persistTimer);persistTimer=setTimeout(()=>saveLocal(true),260)
 }
 function keepEdits(values){
   const out={};
   for(const [id,v] of Object.entries(values||{})){
      const p=parameter(id);
      if(p&&Number.isFinite(v)&&Math.abs(v)<=1e5&&!isLocked(id)&&p.value!==v)out[id]=v
   }
   return out
 }
 function transition(op){
   if(!key)return;
   const k=key+'-before-agent';
   try{
     if(op==='discard'&&trial())returning=JSON.parse(localStorage.getItem(k));
     if(['discard','save','restore','adopt','sample'].includes(op))localStorage.removeItem(k);
     if((op==='generate'||op==='build')&&!trial()&&editable()){
        saveLocal(true);
        if(changed()&&valid())localStorage.setItem(k,localStorage.getItem(key));
        else localStorage.removeItem(k)
     }
   }catch{}
 }
 function restore(){
   let saved;try{saved=returning?.signature===sig?returning:JSON.parse(localStorage.getItem(key))}catch{}
   if(saved?.signature!==sig)return;
   chosen=parameter(saved.chosen)?saved.chosen:'';
   partBar.select(saved.part);partBar.resolve(chosen);
    edits=keepEdits(saved.edits);
   history=(Array.isArray(saved.history)?saved.history:[]).filter(h=>h?.values&&parameter(h.id)).map(h=>({values:keepEdits(h.values),id:h.id}));
   priorPose=saved.view||priorPose
 }
 function halt(){
   epoch++;clearTimeout(formulaTimer);clearTimeout(editTimer);queued=null;
   calculation=problem=null;pending=false;error='';dragging=false;gesture='';
 }
 function leave(){
    finish();saveLocal(true);speechBar.cancel();clearTimeout(persistTimer);halt();
    sig=key=record=cameraKey=chosen=stepTag='';rack=activeHold=false;
    cache.clear();pickedCircle=null;returning=null;pins=[];partPins={};partBar.reset(true);history=[];redo=[];edits={};live=base=lastMesh=painted=priorPose=posted=null;current={};motion.hide();
    $('#catalog').hidden=true;$('#catalog').replaceChildren();
 }
 function accept(s){
    if(!s)return;
    const item=baseStamp(),newProject=key!==keyName();
    if(working()){
      if(wantExport){
         if(newProject||wantExport.id!==s.id||wantExport.job&&wantExport.job!==s.job)wantExport='';
         else wantExport.job=s.job
      }
      halt();rack=false;activeHold=false;
      return
    }
    const shapeChanged=sig!==item||!!returning;
    if(shapeChanged){
       const sameProject=!newProject&&!!sig&&!!painted;
       if(sameProject)priorPose=viewer?.workspaceFrame()||priorPose;
       key=keyName();sig=item;history=[];redo=[];edits={};
       chosen=!newProject&&parameter(chosen)?chosen:'';
       if(newProject){
          rack=false;priorPose=null;partBar.reset(true);
          try{const saved=JSON.parse(localStorage.getItem(key+'-pins'));pins=Array.isArray(saved)?saved.slice(0,3):[]}catch{pins=[]}
          try{const saved=JSON.parse(localStorage.getItem(key+'-by-part'));partPins=Object.fromEntries(Object.entries(saved||{}).filter(([,v])=>Array.isArray(v)))}catch{partPins={}}
       }
       if(editable()&&!isReplay)restore();
       oldView=false;
    }else if(editable())edits=keepEdits(edits);
    if(!editable()){chosen='';rack=false;edits={}}
    else partBar.resolve(chosen);
    if(returning){returning=null;saveLocal()}
    if(state.stage==='saved'&&key){try{localStorage.removeItem(key+'-before-agent')}catch{}}
    if(newProject)wantExport='';
    const next=state.id+'/'+state.revision;
    if(record!==next){
       halt();pickedCircle=null;record=next;cache.clear();base=live=null;posted=null;
       current={};stepTag='';activeHold=false;
       if(!editable()||shapeChanged){$('#catalog').hidden=true;rack=false}
    }
    if(!active())requestMode='revise';
    if(wantExport&&s.id===wantExport.id){
       const req=wantExport;wantExport='';
       if(!s.error&&s.stage==='saved'&&last()?.number===req.next){
          const build=last().build;
          queueMicrotask(()=>{if(state.id===req.id&&last()?.build===build)exportsDialog(req.next)})
       }
    }
 }
 function context(){
    if(!editable()||oldView)return null;
    const frame={focus:chosen,values:valid()?{...edits}:{}};
    if(partBar.name())frame.part=partBar.name();
    if(sel&&!isStep())frame.hit={type:sel.type,bbox:sel.bbox,scope};
    return frame
 }
 const isStep=()=>!!model?.build&&!!painted?.step&&!changed()&&!oldView;
 function problemText(p){
    if(!p)return '';
    let line=[p.title,p.text].filter(Boolean).join('。').replace(/。+/g,'。');
    if(line.length>150)line=line.slice(0,148)+'…';
    return line
 }
 function observation(){
    return [deltaList().join('，'),problemText(problem)||error].filter(Boolean).join('。').slice(0,510)
 }
 function cacheSet(k,r){
   cache.set(k,r);let n=0;
   for(const [id,num] of [...cache.entries()].reverse()){
     n+=num.meshes?Object.values(num.meshes).reduce((sum,m)=>sum+(m?.length||0),0):(num.bytes||'').length;
     if(k!==id&&(cache.size>11||n>18500000))cache.delete(id)
   }
 }
 const matching=v=>mark(v)===mark(edits);
 function frame(r){
    if(!r)return;
    if(!viewer)throw Error('当前窗口不能显示三维模型。可以重新打开工作台，模型文件仍保留。');
    if(painted!==r){
       assemblyPlayer.hide();
       const body=r.meshes?.sketch||r.bytes;
       if(!body)throw Error('没有收到三维预览。');
       const stable=!!painted&&!oldView&&cameraKey===state.id;
       viewer.paint({...r,bytes:body,stable,readOnly:working()||oldView||!!r.conflict||!!active()?.design?.questions?.length},stable);
       if(!painted&&priorPose) viewer.resume(priorPose);
       cameraKey=state.id;painted=r;
    }
    $('#empty').hidden=true;$('#firstLook').hidden=true;
    $('#toolbar').hidden=false;
    if(r.step&&model)model._faces=r.faces;
    $('#view').dataset.build=r.step?r.build||'':'';
    assemblyPlayer.offer(r,here()&&!oldView&&!working());
    decorate()
 }
 function decorate(){
   if(assemblyPlayer.open()||!viewer||!painted||!here()||activeHold||painted.conflict){
      motion.hide();return
   }
   if(!pending)partBar.locate(painted,decorate);
   partBar.illustrate(painted);
   const p=parameter(chosen),nowValue=chosen?current[chosen]??p?.value:null;
   const target=sel||(pickedCircle?.key===chosen?pickedCircle.face:null);
   const handle=p&&motion.shapeHandles(p,painted,active(),nowValue,target);
   if(sel&&painted.faces?.some(f=>f.id===sel.id))viewer.highlight([sel.id]);
   else if(handle?.type==='diameter'&&handle.faceIDs.length<=8)viewer.highlight(handle.faceIDs,true);
   else viewer.highlightPart(partBar.highlight(painted));
   if(!p||!handle){motion.hide();return}
   const prior=base&&motion.shapeHandles(p,base,active(),p.value,target);
   motion.update({p,handle,prior,previous:p.value,base,measured:nowValue,value:read(chosen),
       ready:!pending&&matching(current)&&!!live&&!error,step:span(chosen).step,locked:isLocked(chosen)})
 }
 function describe(){
    if(!live||!changed()||!base||pending||error||!matching(current))return '';
    const p=parameter(chosen)||(!partBar.name()?parameter(Object.keys(edits)[0]):null);
    const ref=p&&motion.shapeHandles(p,live,active(),read(p.id),sel);
    if(partBar.name()){
       if(!p||!Object.hasOwn(edits,p.id))return '';
       if(active().graph?.unused?.includes(p.id))return '这个数值没有连接到最终形状。';
       if(active()?.design.components?.length&&Object.keys(edits).length===1){
          const linked=partBar.all().filter(g=>g.component&&g.ids.includes(p.id));
          const n=read(p.id)-p.value;
          if(linked.length===2&&n!==0&&p.unit==='mm'){
             return linked.map(g=>g.label).join('和')+'一起调整，'+p.label+(n>0?'增加 ':'减少 ')+fixed(Math.abs(n))+' mm'
          }
       }
       if(!ref||Object.keys(edits).length>1){
         const v=read(p.id),n=v-p.value,label=p.label;
         const amount=fixed(Math.abs(n))+(p.unit==='°'?'°':' '+p.unit);
         const change=label+(n>0?'增加 ':'减少 ')+amount;
         if(!live.actual||!base.actual)return change;
         if(live.actual.volume===base.actual.volume&&['x','y','z'].every(k=>live.actual[k]===base.actual[k]))
           return change+'，外形尺寸和体积未见明显变化';
         if(Object.keys(edits).length===1&&p.unit==='mm'){
           for(const axis of ['x','y','z']){
             const delta=live.actual[axis]-base.actual[axis];
             if(Math.abs(delta)>.001&&Math.abs(delta-n)<.01)
               return change+'，'+({x:'总宽',y:'总深',z:'总高'})[axis]+'随之变为 '+fixed(+live.actual[axis].toFixed(2))+' mm'
           }
         }
         return change
       }
    }
    return motion.evidence(p,base,live,active(),edits,ref)
 }
 function noGeometry(head,detail){
    motion.hide();painted=lastMesh=null;viewer?.clear();$('#view').dataset.build='';
    $('#empty').hidden=false;$('#toolbar').hidden=true;
    $('#empty').innerHTML='<div class="waiting"><span>'+icon('cube')+'</span><h2>'+E(head)+'</h2>'+(detail?'<p>'+E(detail)+'</p>':'')+'</div>'
 }
 function put(r,values,final){
    if(!r)return;
    if(final){
      pending=false;live=r;error='';
      problem=findings.compare(r,base,changed());
    }
    if(r.meshes?.sketch||r.bytes){
      if(final)partBar.remember(r,values);
      current=values;lastMesh=r;
      if(final&&pickedCircle?.key===chosen&&!r.conflict){
         const f=motion.followCircle(pickedCircle.face,r.faces||[]);
         if(f&&Math.abs(read(chosen)-f.diameter)<.015){
            sel=f;scope=pickedCircle.scope;drawPick()
         }
      }
      if(!activeHold)frame(r)
    }else if(!lastMesh){
      noGeometry(r.conflict?.title||'还没得到可显示的模型',r.conflict?.message||state.error?.split('。')[0]||'已保留输入，可以继续修改。')
    }
    feedback();
 }
 async function sketch(values,id=state.id,revision=state.revision){
    const sequence=++serial;
    if(isReplay&&!Object.keys(values).length)return {...structuredClone(await window.replayDesk.original()),sequence,revision};
    const r=await api('sketch',{id,revision,client,sequence,values,layer:null,difference:false});
    if(!r||r.skipped||r.sequence!==sequence||r.revision!==revision)throw Error('模型已经更新，请再试一次。');
    return r
 }
 async function pump(){
    if(request||!queued||!base)return;
    const item=request=queued;queued=null;
    try{
       const r=await sketch(item.values);
       if(item.epoch!==epoch||!here())return;
       cacheSet(mark(item.values),r);
       if(matching(item.values))put(r,item.values,true);
       else if(dragging&&item.focus===chosen&&!r.conflict&&r.meshes?.sketch&&changed()&&pending)put(r,item.values,false)
    }catch(e){
       if(item.epoch===epoch&&matching(item.values)){error=e.message;pending=false;feedback()}
    }finally{
       request=null;if(queued)pump()
    }
 }
 function compute(delay=0){
    clearTimeout(editTimer);clearTimeout(formulaTimer);queued=null;
    if(!here()||!valid())return;
    const values={...edits},id=state.id,revision=state.revision,focus=chosen,token=epoch;
    const k=mark(values),found=changed()?cache.get(k):base;
    calculation=problem=null;error='';pending=true;
    if(!changed()&&base){put(base,{},true);return}
    if(found)put(found,values,true);
    else{live=null;feedback()}
    if(!changed())return;
    formulaTimer=setTimeout(async()=>{
        try{
           const result=await api('forecast',{id,revision,values,focus});
           if(epoch!==token||!matching(values)||focus!==chosen||!here())return;
           calculation=result;
           if(!live)problem=findings.compare(calculation,base,true);
           feedback()
        }catch(e){if(epoch===token&&matching(values)&&!live)feedback()}
    },Math.min(delay,65));
    if(!found&&dragging){
       // Stream the most recent drag target even when pointer events arrive every frame.
       queued={epoch:token,values,focus};pump()
    }else if(!found)editTimer=setTimeout(()=>{
       if(epoch!==token||!matching(values)||!here())return;
       queued={epoch:token,values,focus};pump()
    },delay)
 }
 function stepData(row,mesh){
    const shape={...row.report,...mesh,step:true,build:row.build};
    // Early versions only kept the bounding boxes of individual STEP faces.
    if(!shape.bounds&&shape.faces?.length&&shape.faces.every(f=>f.bbox?.length===6&&f.bbox.every(Number.isFinite))){
       shape.bounds=shape.faces.reduce((b,f)=>b.map((x,i)=>i<3?Math.min(x,f.bbox[i]):Math.max(x,f.bbox[i])),shape.faces[0].bbox.slice())
    }
    return shape
 }
 function originalModel(){
    if(oldView)return reference();
    const a=active();return a?.build?a:null
 }
 function clearMode(){
   assemblyPlayer.hide();
   partBar.hide();
   $('#quickEdit').hidden=$('#catalog').hidden=$('#surfaceNote').hidden=$('#toolbar').hidden=$('#firstLook').hidden=$('#guide').hidden=true;
   $('#artActions').innerHTML='';$('#viewActions').innerHTML='';$('#status').innerHTML='';
   motion.hide();
 }
 function intro(){
    const newHere=!active()&&!working()&&!state.dialogue?.length&&!state.error&&!showFiles();
    document.body.classList.toggle('beginning',newHere);
    $('#startingPoints').innerHTML=newHere?
       '<div class="sample-row"><span>或先动手试试</span>'+[['fittings','拆开看连接'],['roller','换导向轮']].map(([k,label])=>
       btn('sample','<img alt="" src="sample-'+k+'.png"><span>'+label+'</span>'+icon('corner'),'take-sample',attr(k))).join('')+btn('sampleList','更多样件'+icon('right'),'quiet sample-more')+'</div>':'';
    return newHere
 }
 async function present(){
    if(!state)return;
    const local=++sequence,id=state.id;
    const a=active(),d=a?.design;
    $('#knowledge').disabled=working();$('#history').disabled=!last();
     $('#export').disabled=working()||!last()&&!editable();
    $('#artActions').hidden=showFiles();
    const ref=reference();if(!ref)oldView=false;
    if(!isReplay)docHub.refresh();
    $('#roadPanel').hidden=true;$('#guide').hidden=true;
    if(tab==='design'){clearMode();return}
    if(intro()){clearMode();return}
    $('#empty').hidden=$('#firstLook').hidden=true;
    if(working()){
      assemblyPlayer.hide();
      partBar.hide();$('#pick').hidden=true;motion.hide();$('#quickEdit').hidden=$('#surfaceNote').hidden=$('#catalog').hidden=true;
      $('#artActions').innerHTML='';$('#viewActions').innerHTML='';
      $('#status').innerHTML=painted?'<b>正在处理 · 保留当前画面</b>':'';
      const picked=state.pending_action?.context?.chosen_direction;
      const idea=picked&&state.dialogue.find(r=>r.id===picked.source)?.milestones?.[picked.index];
      if(!painted&&!a?.build&&idea?.sketch){
         $('#empty').hidden=true;$('#firstLook').hidden=false;
         $('#firstLook').innerHTML='<section class="constructing">'+ideaDrawing(idea.sketch)+'<h3><span class="spin"></span> 正在构建'+E(idea.title)+'</h3></section>'
      }else if(!painted&&!a?.build)noGeometry(state.pending_action?.goal==='reference'?'正在画参考图':state.pending_action?.kind==='ideas'?'在构思两种做法':state.pending_action?.op==='build'?'在构建实体':'在整理你的想法','');
      if(!painted&&a?.build)try{
          const data=await api('mesh',{id,build:a.build});
          if(sequence===local&&working())frame(stepData(a,data))
      }catch{}
      return
    }
    if(!d&&!oldView){
       clearMode();viewer?.clear();painted=null;
       if(state.next_plan?.kind==='ideas'){
          $('#empty').hidden=true;$('#firstLook').hidden=false;
          $('#firstLook').innerHTML=ideas(state.next_plan)
       }else if(state.error)noGeometry('这次还没有模型',oneLine(state.error,104))
       else if(state.dialogue?.at(-1)?.status==='plan_error')noGeometry('尚未生成'+(state.dialogue.at(-1).goal==='reference'?'参考图':'方案'),oneLine(state.dialogue.at(-1).answer,104))
       else if(state.inspection)noGeometry('这轮只讨论设计','需要模型时，可以直接说“按这个思路做一版”。')
       else noGeometry('想做什么？','说说用途，或者加一张图纸。')
       return
    }
    if(d?.questions?.length&&!a.before_question&&!oldView){
       clearMode();noGeometry('先弄清这一点',d.summary||d.questions[0]);return
    }
    const item=originalModel();
    model=item;$('#viewActions').innerHTML='';
    if(oldView){
       clearMode();stepTag='';$('#artActions').innerHTML=btn('compare',icon('back')+'回到当前设计','outline');
       $('#status').innerHTML='<b>对照 · '+(item?.number?version(item.number):'改动前')+'</b>';
       if(item?.build){
         const mesh=await api('mesh',{id,build:item.build});
         if(local===sequence)frame(stepData(item,mesh))
       }
       return
    }
    const expected=record;
    if(base){
       if(posted===record&&lastMesh)frame(lastMesh);
       if(!lastMesh&&!base.bytes&&!base.meshes?.sketch&&!pending)noGeometry(base.conflict?.title||'这版暂时没有形状',base.conflict?.message||'已保留输入，可以继续修改。');
       controls();if(changed()&&!matching(current)||!live&&!pending)compute();else feedback();
       return
    }
    if(posted===record&&pending)return;
    posted=record;pending=true;
    if(!painted)noGeometry(d?.questions?.length?'上一次的形状':'正在生成预览','');
    controls();feedback();
    try{
       let mesh;
       if(item){
          try{mesh=await api('mesh',{id,build:item.build})}
          catch(first){
             if(id!==state.id||expected!==record||working()||oldView)return;
             mesh=await api('mesh',{id,build:item.build})
          }
       }else mesh=await sketch({});
       if(id!==state.id||expected!==record||working()||oldView)return;
       base=item?stepData(item,mesh):mesh;
       if(!isReplay&&!item&&editable())gallery.onCanvas(mesh);
       if(item)model._faces=mesh.faces;
       if(changed()&&editable()){
          if(!lastMesh&&base&&(base.bytes||base.meshes?.sketch)){lastMesh=base;frame(base)}
          compute()
       }else put(base,{},true);
    }catch(e){
       if(state.id!==id||expected!==record||working())return;
       pending=false;error=e.message;posted=null;
       if(!painted)noGeometry(item?'模型已构建，预览没能打开':'暂时不能显示形状',oneLine(e.message,100));
       if(item){
          base=null;
          if(!painted)$('#empty .waiting')?.insertAdjacentHTML('beforeend',
              btn('refreshFrame','重新打开','primary')+btn('rebuildView','本机重建','outline'))
       }
       feedback()
    }
 }
 function suggest(){
    const d=active().design,first=sel?motion.forFace(sel,painted,active(),read):[];
    if(partBar.name()){
       const ids=partBar.focused(),main=[...new Set([...pinSet(),...ids])].filter(id=>ids.includes(id)).slice(0,3);
       if(chosen&&ids.includes(chosen)&&!main.includes(chosen))main[2]=chosen;
       return main.map(parameter).filter(Boolean)
    }
    const primary=params().filter(p=>motion.direct(p,d)>=0);
    const ordered=[...pins.map(parameter),parameter(chosen),...first,...primary,...params().filter(p=>!isLocked(p.id)),...params()];
    return [...new Set(ordered.filter(p=>p&&parameter(p.id)))].slice(0,3)
 }
 function picker(p,short=false){
    const k=p.id,part=partBar.name(),label=part&&p.label.startsWith(part)&&p.label.length>part.length+1?
        p.label.slice(part.length):p.label;
    return btn('dial','<span>'+E(short===true?label:p.label)+'</span><strong data-number="'+E(k)+'">'+fixed(read(k))+'<small>'+E(p.unit)+'</small></strong>'+ (isLocked(k)?icon('lock'):''),
       'quick-knob '+toKey(k),attr(k)+' aria-pressed="'+(chosen===k)+'" title="调整'+E(p.label)+'"')
 }
 function single(p){
    const k=p.id,v=read(k),s=span(k),fixedValue=isLocked(k)||s.lo===s.hi;
    const ref=s.source==='指定范围'?'指定范围':s.source==='模型建议'?'建议试调':'试调范围';
    const step=isCount(p)?1:s.step;
    return '<div class="edit-name"><button class="back-dial" data-a="closeDial" title="返回常用尺寸" aria-label="返回常用尺寸">'+icon('back')+'</button>'+
        '<button class="dial-menu" data-a="'+(partBar.name()?'moreDials':'catalog')+'" title="选择别的尺寸">'+E(p.label)+icon('down')+'</button>'+
        '<span class="basis-note">'+(isLocked(k)?'已锁定':ref+' '+fixed(s.lo)+' – '+fixed(s.hi)+' '+E(p.unit))+'</span>'+
        btn('dialReset','恢复 '+fixed(p.value),'link','title="回到试调前的数值" '+(v===p.value?'hidden':''))+
        btn('closeDial',icon('x'),'quiet small-close','aria-label="收起尺寸编辑"')+'</div>'+
        '<div class="edit-dimension">'+
        (fixedValue?'<span class="fixed-note">'+(isLocked(k)?isReplay?'这版锁定了此尺寸。':'要改变这项，先解除锁定。':'保留的范围只有一个数值。')+'</span>':
        '<input id="directRange" type="range" aria-label="'+E(p.label)+'的试调范围" min="'+s.lo+'" max="'+s.hi+'" step="'+step+'" value="'+v+'">')+
        '<div class="numeric-entry"><input id="directValue" type="number" inputmode="decimal" step="'+step+'" value="'+fixed(v)+'" aria-label="'+E(p.label)+'" '+(fixedValue?'disabled':'')+'><span>'+E(p.unit)+'</span></div>'+
        btn('dialMore',icon('tune'),'quiet dial-more','aria-label="尺寸选项" title="'+(isReplay?'查看尺寸依据':'设定范围、锁定或查看依据')+'"')+'</div>'
 }
 function controls(){
   const holder=$('#quickEdit');
   holder.hidden=!here();
   partBar.render(!holder.hidden);
   if(holder.hidden)return;
   const p=parameter(chosen);
   holder.classList.toggle('one',!!p);
   const more=partBar.focused().length>3;
   const browse=more?btn('moreDials',icon('sliders')+'更多尺寸','browse','title="查看'+E(partBar.name())+'的全部尺寸"'):
          btn('catalog',icon('sliders')+'全部尺寸','browse');
   holder.innerHTML=(p?'<div class="part-adjust">'+single(p)+'</div>':'')+
      '<div class="common-keys">'+(partBar.name()&&!partBar.focused().length?
         '<span class="fixed-note">'+(partBar.current()?.retained?'本次沿用原件，尺寸保持不变。':'这件没有可单独调整的尺寸。')+'</span>':
         suggest().map(p=>picker(p)).join(''))+browse+'</div>';
   if(rack)listDials();
   drawPick();updateReadings()
 }
 function updateReadings(){
   partBar.update();
   const p=parameter(chosen),input=$('#directValue'),slider=$('#directRange');
   if(p&&input){
      const value=read(chosen);
      if(document.activeElement!==input)input.value=fixed(value);
      const b=$('#quickEdit [data-a="dialReset"]');if(b)b.hidden=value===p.value;
      if(slider){
         if(+slider.value!==value)slider.value=value;
         const s=span(chosen);
         slider.style.setProperty('--progress',Math.max(0,Math.min(100,100*(value-s.lo)/(s.hi-s.lo)))+'%')
      }
   }
   for(const n of $$('[data-number]')){
      const k=n.dataset.number,q=parameter(k);
      if(q)n.innerHTML=fixed(read(k))+'<small>'+E(q.unit)+'</small>'
   }
 }
 function listDials(){
   const el=$('#catalog'),oldY=$('#catalogList')?.scrollTop||0;
   el.hidden=!rack;if(!rack)return;
   const areas=new Map();
   for(const p of params()){
      const name=p.area||'尺寸';
      if(!areas.has(name))areas.set(name,[]);
      areas.get(name).push(p)
   }
   const sections=[...areas].map(([name,ps])=>
      `<section>${areas.size>1?'<h4>'+E(name)+'</h4>':''}${ps.map(picker).join('')}</section>`).join('');
   const fixed=(active()?.design?.parameters||[]).filter(p=>state.controls?.reference_only?.includes(p.id));
   const linked=changed()?(matching(current)?lastMesh?.readouts:[]):state.readouts;
   const linkedRows=(linked||[]).map(p=>{
     const names=p.depends.map(k=>parameter(k)?.label).filter(Boolean).join('、');
     return '<div class="linked-reading"><div><span>'+E(p.label)+'</span><b>'+E(fmt(p.value))+' '+E(p.unit)+'</b></div><small>随'+E(names)+'变化</small></div>'
   }).join('');
   const references=fixed.length?'<details class="reference-dimensions"><summary>仅作参考的尺寸 · '+fixed.length+'</summary><p>用于核对条件或保留原件。要改变这些要求，可以在对话里说。</p>'+
      fixed.map(p=>'<p>'+E(p.label)+'　'+E(p.value)+' '+E(p.unit)+'</p>').join('')+'</details>':'';
   el.innerHTML='<div class="line"><b>选择要改的尺寸</b>'+btn('catalog',icon('x'),'quiet','aria-label="收起尺寸列表"')+'</div>'+
       (params().length>7?'<input type="search" aria-label="查找尺寸" placeholder="搜索部位或尺寸" id="findDial">':'')+
       '<div id="catalogList">'+sections+linkedRows+references+'</div>';
   $('#catalogList').scrollTop=oldY;
   const q=$('#findDial');
   if(q)q.oninput=()=>{
      const value=q.value.trim().toLowerCase();
      const names=[['间距','中心距','spacing','pitch'],['直径','孔径','diameter','φ','⌀'],['半径','radius'],['厚度','壁厚','thickness'],['角度','倾角','angle'],['宽度','width'],['高度','height']];
      const terms=names.find(g=>g.includes(value))||[value];
      for(const group of $$('#catalogList section')){
        for(const button of group.querySelectorAll('button')){
           const p=parameter(button.dataset.key);
           const local=partBar.all().filter(g=>g.ids.includes(p.id)).map(g=>g.label).join(' ');
           button.hidden=!terms.some(t=>((p.area||'')+p.label+p.id+local).toLowerCase().includes(t))
        }
        group.hidden=!group.querySelector('button:not([hidden])')
      }
      const list=$('#catalogList');
      list.querySelector('.empty-match')?.remove();
      for(const linked of list.querySelectorAll('.linked-reading'))linked.hidden=!terms.some(t=>linked.textContent.toLowerCase().includes(t));
      if(!list.querySelector('button:not([hidden]),.linked-reading:not([hidden])'))list.insertAdjacentHTML('beforeend','<p class="empty-match">没找到这个名字。可以直接点模型，或告诉助手想改哪里。</p>')
   }
 }
 function nav(){
    const container=$('#artActions');
    if(!active()||working()||oldView||tab==='design'){return}
    const readyToKeep=canSave();
    const keep=editable()&&(changed()||!!state.draft);
    const localBusy=changed()&&pending;
    const tag=!editable()?'ask':[!!history.length,!!redo.length,!!reference(),keep,readyToKeep,!!liveProblem(),localBusy,changed(),state.stage,!!error,!!state.draft,!!state.error].join('|');
    if(stepTag===tag&&container.childElementCount)return;
    stepTag=tag;
    if(!editable()){
       container.innerHTML=state.draft?btn('discard','返回上一步','link'):'';
       return
    }
    if(isReplay){
       container.innerHTML=btn('backOne',icon('undo'),'quiet','aria-label="撤销手调" title="撤销手调" '+(history.length?'':'disabled'))+
          (redo.length?btn('again',icon('redo'),'quiet','title="重做" aria-label="重做"'):'')+
          (changed()?btn('holdView',icon('compare')+'按住对比','quiet hold')+btn('restoreDials','还原','link'):'');
       return
    }
    const options=btn('moreSurface',icon('more'),'quiet','title="对比版本、剖切与设计记录" aria-label="更多设计工具"');
    let call='';
    if(keep){
       if(liveProblem())call=btn('resolveIt','一起找改法','outline');
       else if(!changed()&&state.error)call=btn('checks','查看原因','outline');
       else if(readyToKeep)call=btn('keep','保存这版','primary');
       else call=btn('keep',localBusy?'正在预览':'核验并保存','primary',localBusy?'disabled':'')
    }
    const revertAgent=!history.length&&trial()&&(state.trial_reference||last());
    container.innerHTML=(revertAgent?btn('discard',icon('undo'),'quiet','title="回到交给 AI 或试建之前" aria-label="回到试调前"'):btn('backOne',icon('undo'),'quiet','title="撤销上次手调 · Ctrl + Z" aria-label="撤销上次手调" '+(!history.length?'disabled':'')))+
      (redo.length?btn('again',icon('redo'),'quiet','title="重做手调 · Ctrl + Y" aria-label="重做手调"'):'')+
      (changed()?btn('holdView',icon('compare')+'按住对比','quiet hold','title="按住看改动前，松手回到当前预览"'):'')+
      options+call
 }
 function oneLine(s,max=100){return String(s||'').replace(/\s+/g,' ').slice(0,max)}
 function feedback(){
   if(!state||oldView||working()||tab==='design'||!active())return;
   assemblyPlayer.offer(painted,!!painted&&here()&&!activeHold&&!pending&&!error&&!problem?.level?.startsWith('stop')&&!painted.conflict,here()&&pending&&!activeHold&&!error);
   nav();updateReadings();decorate();
   const a=active(),p=parameter(chosen),r=live;
   const solid=a.report?.pair?.ok&&!!a.build;
   const lastReport=(state.stage==='saved'||!state.draft)&&!!a.report;
   const ghost=!!error||!!(r?.conflict&&!r?.meshes?.sketch);
   const display=$('[data-result]');
   if(display&&display.dataset.result===a.build){
      display.textContent=error?'预览未能打开，模型文件仍保留。':pending?'正在打开三维预览…':
         !changed()&&painted?.step&&painted.build===a.build&&!state.error?
            (trial()?'试稿已打开，原版本未改动。':'三维模型已打开，可直接调整。'):'';
   }
   const text=activeHold?'改动前':a.design.questions?.length?'上次的形状':pending?'正在更新':ghost?(painted?'保留上次画面':'没有可用预览'):
     r?.conflict?'问题位置示意':changed()?'手调预览':state.trial_only?'试建稿 · 未通过核对':!solid&&!lastReport?'预览':lastReport?version(a.number)+' · 已保存':state.error?(state.stage==='failed'?'上次核验的模型':'待复核'):painted?.assembly?'已核对几何':'已核验';
   $('#status').innerHTML=(pending?'<span class="spin"></span>':'<span class="spot"></span>')+'<span>'+E(text)+'</span>';
   const box=$('#surfaceNote');
   let msg='',cta='',level='';
   if(activeHold){
      msg='松开回到刚才的试调。'
   }else if(ghost&&error){
      msg=(solid?'预览未打开。':'没有算出新形状。')+oneLine(error,64);level='warn';cta=btn('refreshFrame',solid?'重新打开':'再算一次','link')+
          (solid?btn('rebuildView','本机重建','link'):'')
   }else if(problem&&(problem.level!=='review'||!!problem.key?.startsWith('cylinders')||changed()&&!problem.prior)){
      const p=problem;
      level=p.level==='unknown'||p.level==='review'?'review':'warn';
      let word=p.prior?'原来就有的情况':p.level==='estimate'?'可能冲突':p.title;
      const explain=(p.text||'').replace(/\s*·\s*/g,'，');
      msg=p.row?.kind==='range'?p.row.label+'超出允许范围，请调回 '+String(p.row.message).replace(/^.*?允许范围\s*/,'')+'。':word+'。'+oneLine(explain,86);
      if(r?.conflict?.labels?.length===2){
        const [a,b]=r.conflict.labels;
        if(r.conflict.overlap&&r.meshes?.obstacle){
           const distance=r.conflict.distance;
           msg=Number.isFinite(distance)?a+' 移动 '+fixed(distance)+' mm 时碰到'+b+'。':
             a+'和'+b+'重叠了 '+Number(r.conflict.overlap.volume.toPrecision(5))+' mm³。';
           msg+='橙色标出重叠位置。'
        }else if(r.conflict.points?.length===2)msg=explain.split('。')[0]+'。橙线标出两件之间的距离。';
        else msg=oneLine(explain,86)
      }
      if(p.code==='crossing')msg=(p.part?'「'+p.part+'」':'这里')+'的表面相互穿过，橙色标出了问题位置。';
      if(p.code==='pieces')msg='这次改动让实体分离了，试试缩小切除量或加厚连接处。';
      if(explain.length>86)cta=btn('whySurface','详情','link');
      if(changed()&&history.length)cta+=btn('backOne','撤销这步','link');
      if(!changed()&&state.error)cta+=btn('checks','查看核对','link')
   }else if(!changed()&&state.error){
      msg=state.trial_only?oneLine(state.trial_note,98):state.issue?.code==='uncertain'?'预览已保留，导出的形状还没核实。':(state.issue?.name||'这版还没完成')+'。'+oneLine(state.issue?.hint||state.error,72);
      level='warn';cta=btn('resolveIt',state.issue?.code==='uncertain'?'试试其他构造':'请 AI 帮忙','link')
   }else if(changed()){
      msg=pending?'正在按新尺寸重算…':describe()||'已更新试调形状。';
      if(!pending&&ghost)msg='这组数值没有生成新形状。';
      if(!pending&&!ghost&&partBar.name()&&(!p||!Object.hasOwn(edits,p.id)))msg='已保留 '+Object.keys(edits).length+' 处手调';
      else if(!pending&&p&&Object.keys(edits).length>1)msg=Object.keys(edits).length+' 处调整 · '+msg;
   }else if(p){
      const delta=motion.shapeHandles(p,painted,active(),p.value,sel);
      if(!isReplay&&delta?.type==='diameter'&&delta.faceIDs.length>1)msg='有 '+delta.faceIDs.length+' 处直径相同，手调可能联动。'+(sel?'想单独改这个孔，直接告诉助手。':'想单独改，点一个孔告诉助手。');
      else if(delta?.type==='diameter'&&lastMesh?.step&&state.draft&&a.preserve?.length&&
              !a.preserve.some(f=>f.diameter===p.value))msg='STEP 实测直径 '+fixed(p.value)+' mm，另外 '+a.preserve.length+' 段孔壁的直径和位置保持不变。';
      else if(a.graph?.unused?.includes(p.id))msg='这个数值没有连接到最终形状。';
      else if(a.design.components?.length){
        const peers=partBar.all().filter(g=>g.component&&g.ids.includes(p.id));
        if(peers.length>1)msg='一起调整'+peers.slice(0,3).map(g=>g.label).join('、')+(peers.length>3?'等 '+peers.length+' 件':'')+'。';
      }else if(!delta&&!partBar.name())msg='改动后会在这里显示试算结果。'
   }else if(!partBar.name()&&lastMesh?.actual&&!a.design.questions?.length){
      const actual=lastMesh.actual;
      msg=(lastMesh.step?'STEP 实测  ':'外形预览  ')+['x','y','z'].map(x=>fmt(actual[x])).join(' × ')+' mm';
   }
   if(!changed()&&state.error&&painted?.step&&state.stage==='failed')msg='本次改动没通过，画面仍是上一次核验的模型。';

   box.hidden=!msg||!editable()||!!(solid&&error&&!painted&&!$('#empty').hidden);
   box.className=level;
   const html='<span>'+E(msg)+'</span>'+cta;
   if(box.innerHTML!==html)box.innerHTML=html;
   $('#export').disabled=working()||!last()&&!editable();
   describeContext()
 }
 function openPart(label){
    if(!here())return;
    assemblyPlayer.close(false,true);
    finish();rack=false;listDials();pickedCircle=null;sel=null;scope='';chosen='';
    partBar.select(label);controls();feedback();saveLocal()
 }
 function pickKey(id,keepFace=false,fromBar=false){
    if(!parameter(id)||lockedOut())return;
    finish();rack=false;listDials();
    if(!keepFace&&sel){sel=null;scope='';drawPick()}
    partBar.dismiss();
    if(!fromBar||partBar.name())partBar.resolve(id);
    pickedCircle=null;chosen=id;controls();feedback();saveLocal();
 }
 function closeDial(){
    finish();partBar.dismiss();pickedCircle=null;sel=null;scope='';rack=false;chosen='';listDials();controls();feedback();saveLocal()
 }
 function setValue(k,v,method='field'){
    if(!here()||!parameter(k)||isLocked(k)||!Number.isFinite(v)||Math.abs(v)>100000)return;
    const p=parameter(k);
    if(isCount(p)&&(v<1||v>150||!Number.isInteger(v)))return;
    v=+v.toFixed(7);
    if(v===read(k))return;
    const block=method+'/'+k;
    if(block!==gesture){
       history.push({id:k,values:{...edits}});if(history.length>48)history.shift();
       gesture=block;redo=[]
    }
    if(sel){
       const ref=motion.shapeHandles(p,painted,active(),read(k),sel);
       if(ref?.type==='diameter'&&ref.faceIDs.includes(sel.id))pickedCircle={face:sel,scope,key:k};
       sel=null;scope='';drawPick()
    }
    chosen=k;
    if(v===p.value)delete edits[k];else edits[k]=v;
    dragging=method!=='field';
    saveLocal();compute(method==='field'?220:22)
 }
 function finish(){
    if(!gesture)return;
    const lastChange=history.at(-1);
    if(lastChange&&matching(lastChange.values))history.pop();
    gesture='';dragging=false;saveLocal();
    if(here()&&pending&&!request&&!queued)compute();
    if(here())nav()
 }
 function undo(again){
    const from=again?redo:history,to=again?history:redo;
    if(!from.length||!here())return;
    finish();const x=from.pop();if(!x)return;
    to.push({id:x.id,values:{...edits}});edits=keepEdits(x.values);chosen=x.id;
    partBar.resolve(chosen);pickedCircle=null;sel=null;scope='';controls();saveLocal();compute()
 }
 function resetAll(){
    if(!here())return;
    if(changed()){history.push({id:chosen||Object.keys(edits)[0],values:{...edits}});redo=[]}
    edits={};gesture='';pickedCircle=null;sel=null;scope='';controls();compute();saveLocal()
 }
 function typeIn(){
    const input=$('#directValue');
    if(input&&!input.disabled){input.focus({preventScroll:true});input.select()}
 }
 function faceName(f){
    return f?.type==='内圆柱面'?'孔壁 · ⌀'+fixed(f.diameter)+' mm':f?.type==='平面'?'选中的面':f?.type==='圆柱面'?'弧面':'选中的部位'
 }
 function clearPick(){pickedCircle=null;sel=null;scope='';drawPick()}
 function picked(f,point){
    if(!here()||pending)return;
    if(assemblyPlayer.inspectHardware(f?.component))return;
    assemblyPlayer.close(false,true);
    pickedCircle=null;
    if(!f){
       sel=null;scope='';closeDial();drawPick();return
    }
    const owner=partBar.partFor(f,painted,point);
    if(owner&&!partBar.partFor(f,painted))return openPart(owner);
    const keys=motion.forFace(f,painted,active(),read);
    sel=f;scope=f.type==='内圆柱面'?'仅此孔段':'仅用作定位';
    partBar.select(owner);
    chosen=keys[0]?.id||'';
    partBar.resolve(chosen,owner);rack=false;listDials();controls();feedback();
    if(tab!=='talk'){tab='talk';side()}
    saveLocal()
 }
 function selection(){
    if(isReplay||!sel||!here()){ $('#pick').hidden=true;return }
    const locations=sel.type==='内圆柱面'?['仅此孔段','相关孔组']:[];
    const part=isStep()&&sel.component&&partBar.all().find(g=>g.component===sel.component);
    if(part)locations.push('只改所选零件');
    locations.push('仅用作定位');
    const names={'仅此孔段':'让 AI 只改这里','相关孔组':'让 AI 改同组','只改所选零件':'只改这一件','仅用作定位':'只作参考'};
    $('#pick').hidden=false;
    $('#pick').innerHTML='<span>'+E(part?(part.label+(sel.type==='内圆柱面'?' · '+faceName(sel):'')):faceName(sel))+'</span>'+
      (locations.length>1?'<select id="selectedScope" aria-label="交给 AI 的修改范围">'+locations.map((x,i)=>`<option ${x===scope?'selected':''} value="${E(x)}">${names[x]}</option>`).join('')+'</select>':'')+
      btn('refer',icon('msg')+'说说这里','link')+btn('unpick',icon('x'),'quiet','aria-label="取消选择"');
 }
 function ideaDrawing(sketch){
    if(!sketch?.paths?.length)return '';
    const paths=sketch.paths.map(s=>{
       if(!['body','void','context','line'].includes(s.kind)||!Array.isArray(s.points)||!s.points.every(Number.isFinite))return '';
       const pairs=[];
       for(let i=0;i+1<s.points.length;i+=2)pairs.push(s.points[i]+','+s.points[i+1]);
       return '<path class="idea-'+s.kind+'" d="M'+pairs.join('L')+(['line','context'].includes(s.kind)?'':'Z')+'"/>'
    }).join('');
    return '<div class="idea-diagram"><svg aria-label="构思示意图" viewBox="-4 -4 108 108">'+paths+'</svg><small>'+E(sketch.view)+' · 示意</small></div>'
 }
 function ideas(plan,inChat=false){
   if(!plan?.milestones)return '';
   const items=plan.milestones.map((t,i)=>'<article>'+(inChat&&t.sketch?btn('ideaPreview',ideaDrawing(t.sketch),'idea-open','data-idx="'+i+'" aria-label="放大'+E(t.title)+'"'):ideaDrawing(t.sketch))+'<h3>'+E(t.title)+'</h3><p>'+E(t.reason)+'</p>'+
        btn('chooseIdea','用这个方向 '+icon('arrow'),'outline','data-idx="'+i+'"')+(t.sketch?btn('downloadIdea','保存线稿','link','data-idx="'+i+'"'):'')+'</article>').join('');
   return '<div class="idea-compare '+(inChat?'slim':'')+'">'+(inChat?'':plan.goal==='reference'?'<h2>参考线稿</h2>':'<h2>哪种更接近你的想法？</h2>')+'<div>'+items+'</div></div>'
 }
 function selected(){
    if(!state?.id||working())return null;
    let ref;try{ref=JSON.parse(sessionStorage.getItem('idea-'+state.id)||'null')}catch{}
    const row=ref&&state.dialogue.find(x=>x.id===ref.id&&x.kind==='ideas');
    const option=row?.milestones?.[ref?.index];
    return option?{ref,option,row}:null
 }
 function inspiration(){
    return selected()?.ref||null
 }
 function banner(){
   const item=selected();if(!item)return '';
   return '<div class="idea-choice">'+btn('readIdea',icon('spark')+E(item.option.title),'link','title="查看选中的方向"')+btn('noIdea',icon('x'),'quiet','title="移除方向" aria-label="移除方向"')+'</div>'
 }
 function clearChoice(){
    if(state)sessionStorage.removeItem('idea-'+state.id)
 }
 function chooseIdea(plan,i){
   if(working())return;
   const row=plan?.id?plan:state.dialogue.findLast(x=>x.kind==='ideas'&&x.status==='plan');
   if(!row?.milestones?.[i])return notify('这份构思已经变动，请重新选择。');
   if(state.awaiting)return notify('请先回答当前的问题，再使用其他构思。');
   const ref={id:row.id,index:i};
   sessionStorage.setItem('idea-'+state.id,JSON.stringify(ref));
   for(const f of row.sources||[]){
      if(!docHub.items().some(x=>x.source===f.id))try{docHub.reuse(f.id)}catch(e){notify('有一份原始资料需要重新添加。')}
   }
   requestMode='revise';delivery='build';
   closeDialog();if(tab!=='talk')switchTab('talk');else bottom();
   harness.fill(typing);
   for(const el of $$('.idea-compare button[data-idx]')){
     const same=el.closest('[data-round]')?.dataset.round||state.dialogue.findLast(r=>r.kind==='ideas')?.id;
     el.classList.toggle('selected',same===ref.id&&+el.dataset.idx===i)
   }
 }
 function showChosen(){
   const item=selected()?.option;
   if(item)modal(item.title,ideaDrawing(item.sketch)+'<p>'+E(item.request)+'</p>'+btn('close','继续补充','primary wide'))
 }
 function dialMore(){
    const p=parameter(chosen);if(!p)return;
    const provenance=harness.origin(p),info=p.evidence||'';
    const lock=isLocked(chosen);
    if(isReplay)return modal(p.label,'<h3>'+fixed(read(chosen))+' '+E(p.unit)+' '+provenance+'</h3>'+
        '<p>'+E(info)+'</p>'+workshop.usedBy(active(),p.id));
    modal(p.label,'<div class="sub"><h3>'+fixed(read(chosen))+' '+E(p.unit)+' '+provenance+'</h3>'+
       (info?'<p>'+E(info)+'</p>':'')+
       (p.id in edits?'<p>手调前 '+fixed(p.value)+' '+E(p.unit)+'。保存后可以锁定新值。</p>':'')+
       workshop.usedBy(active(),p.id)+'</div><div class="surface-menu">'+
       btn('fixedKey',icon('target')+(pinSet().includes(chosen)?'从常用尺寸移除':'固定到'+E(partBar.name())+'常用尺寸'))+
       btn('range',icon('sliders')+'设置允许范围','',attr(p.id))+
       btn('lock',icon(lock?'unlock':'lock')+(lock?'解除锁定':'锁定 '+fixed(p.value)+' '+E(p.unit)),'',attr(p.id)+(p.id in edits?' disabled':''))+
       btn('designDetails',icon('book')+'查看设计记录')+'</div>')
 }
 function tools(){
    const hasDraft=!!state.draft;
    modal('设计工具','<div class="surface-menu">'+
       (changed()?btn('restoreDials',icon('undo')+'还原这次手调'):'')+
       (reference()?.build?btn('compare',icon('compare')+(state.trial_reference?'查看试调前':'查看上一版')):'')+
       btn('designDetails',icon('book')+'要求、参数与建模步骤')+
       (tuner.available()?btn('advanced',icon('layers')+'剖切与联动检查'):'')+
       btn('table',icon('sliders')+'设计表')+btn('checks',icon('verify')+'核对尺寸与结构')+
       ((hasDraft||changed())?btn('validateOnly',icon('cube')+'只核验，暂不保存'):'')+
       (hasDraft?btn('discard',icon('back')+(state.trial_reference?'回到试调前':'放弃这版草稿'),'danger'):'')+'</div>')
 }
 function options(){
   const way='<select id="delivery" aria-label="本次做到哪一步">'+[['auto','按请求'],['proposal','先看方案'],['build','直接建模']].map(([v,n])=>'<option value="'+v+'" '+(delivery===v?'selected':'')+'>'+n+'</option>').join('')+'</select>';
   modal('和设计助手一起做',modeBar()+'<div class="surface-menu">'+
     (requestMode!=='diagnose'?'<label class="line">本次做到哪一步'+way+'</label>':'')+
     (!state.awaiting&&!!active()?btn('ideas',icon('spark')+'帮我想两个方向'):'')+
     btn('currentContext',icon('layers')+'查看本轮上下文')+workshop.methodButton()+
     '<label class="line speak-pref"><input type="checkbox" id="sendVoice" '+(speechBar.direct()?'checked':'')+'><span>说完直接发给助手<small>本次打开有效。已有文字、附件或待回答的问题时，只听写。</small></span></label>'+
     btn('flowSettings',icon('tune')+'回复与过程显示')+'</div>'+btn('close','完成','primary wide'))
 }
 function startHold(){
    if(!here()||!changed()||!base||activeHold||!base.meshes?.sketch&&!base.bytes)return;
    activeHold=true;frame(base);feedback()
 }
 function stopHold(){
    if(!activeHold)return;activeHold=false;
    if(lastMesh&&here()){frame(lastMesh);feedback()}
 }
 function exportDialog(){
    if(gallery.reviewing())return gallery.beforeExport();
    if(oldView&&originalModel()?.number)return exportsDialog(originalModel().number);
    if(last()&&!state.draft&&!changed())return exportsDialog(last().number);
    const saved=last();
    if(!editable()&&saved)return exportsDialog(saved.number);
    modal('导出哪个版本？','<p>先保留当前形状，导出的 STEP 和源文件就能对应同一版。</p>'+
       '<div class="surface-menu">'+(!liveProblem()?btn('verifyAndExport',icon('export')+(canSave()?'保存当前版本并导出':'核验并保存后导出')):btn('resolveIt','先处理当前冲突'))+
       (saved?btn('exports',icon('file')+'导出已保存的 '+version(saved.number),'','data-idx="'+saved.number+'"'):'')+'</div>')
 }
 async function verify(keep,exportIt=false){
    if(working()||!editable())return;
    finish();closeDialog();
    if(keep&&active().design.deferred?.some(q=>q.before_adoption)){
       return modal('保存前还要确定一件事',list(active().design.deferred.filter(q=>q.before_adoption).map(q=>q.question))+btn('refer','在对话中回答','primary wide'))
    }
    if(!valid()||liveProblem())return notify('先调回可用的值，或告诉助手想保留什么。');
    if(keep&&exportIt)wantExport={id:state.id,next:state.history.length+1};
    try{
       if(keep&&canSave())return await act('save',{keep_trial:true});
       return await act('build',{values:{...edits},mode:changed()||trial()?'compare':'revise',save_verified:keep})
    }catch(e){wantExport='';throw e}
 }
 function describeContext(){
   const note=$('#surfaceContext');if(!note)return;
   const p=parameter(chosen);
   const single=sel?.component&&scope==='只改所选零件'&&isStep();
   const parts=single?['只改'+(partBar.all().find(g=>g.component===sel.component)?.label||'所选零件'),'其余零件保留']:
     [!p?partBar.name():'',sel?faceName(sel):'',!sel&&p?p.label+' '+fixed(read(p.id))+' '+p.unit:'',changed()?Object.keys(edits).length+' 处手调':''].filter(Boolean);
   note.hidden=working()||oldView||!parts.length;note.textContent=parts.join(' · ');note.title=deltaList().join('，')
 }
 function focusAgent(){
    closeDialog();if(tab!=='talk')switchTab('talk');
    harness.fill(typing);describeContext()
 }
 function resolve(){
    focusAgent();
    if(typing.trim())return;
    const crossing=problem?.code==='crossing',uncertain=state.issue?.code==='uncertain';
    requestMode='compare';delivery='build';bottom();
    const text=crossing?'请修好相交的表面，保留其他部位和我确认过的尺寸。':
        uncertain?'保留主要尺寸和已确认的要求，换个更稳的构造再建模。如果需要改变外形，先问我。':
        '请尽量保留我现在的调整，帮我解决这个冲突。如果必须放弃原来的要求，先问我。';
    harness.fill(text)
 }
 const commands=new Set('choosePart foldParts toggleParts moreDials fixedKey readIdea noIdea backOne again holdView moreSurface keep resolveIt refreshFrame rebuildView whySurface catalog dial dialMore dialReset closeDial faceOn keyIn refer ideas chooseIdea say export verifyAndExport requestOptions advanced validateOnly designDetails restoreDials road-plan'.split(' '));
 async function run(b){
    const {a,key:k,idx}=b.dataset;
    switch(a){
      case 'readIdea':return showChosen();
      case 'noIdea':clearChoice();delivery='auto';bottom();for(const el of document.querySelectorAll('.idea-compare .selected'))el.classList.remove('selected');return focusAgent();
      case 'choosePart':return openPart(partBar.all()[+idx]?.label);
      case 'foldParts':partBar.fold();return decorate();
      case 'toggleParts':return partBar.toggle();
      case 'moreDials':rack=false;listDials();return partBar.more(picker);
      case 'fixedKey':{
        const part=partBar.name(),items=pinSet();
        const next=items.includes(chosen)?items.filter(v=>v!==chosen):[chosen,...items].slice(0,3);
        if(part)partPins={...partPins,[part]:next};else pins=next;
        if(!isReplay)localStorage.setItem(key+(part?'-by-part':'-pins'),JSON.stringify(part?partPins:pins));
        closeDialog();closeDial();return;
      }
      case 'moreSurface':return tools();
      case 'requestOptions':return options();
      case 'export':return exportDialog();
      case 'verifyAndExport':return verify(true,true);
      case 'keep':return verify(true);
      case 'validateOnly':return verify(false);
      case 'restoreDials':closeDialog();return resetAll();
      case 'advanced':closeDialog();return switchTab('design');
      case 'designDetails':return modal('设计记录',harness.currentCard()||'还没有记录。');
      case 'holdView':return;
      case 'backOne':return undo(false);
      case 'again':return undo(true);
      case 'dial':return pickKey(k,false,!!b.closest('#quickEdit'));
      case 'dialMore':return dialMore();
      case 'dialReset':setValue(chosen,parameter(chosen).value);finish();return;
      case 'closeDial':return closeDial();
      case 'catalog':partBar.dismiss();rack=!rack;listDials();if(rack)$('#findDial')?.focus({preventScroll:true});return;
      case 'keyIn':return typeIn();
      case 'faceOn':$('#orientation').value=k;return viewer?.orient(k);
      case 'resolveIt':return resolve();
      case 'whySurface':return modal('这次调整',list([problem?.title,problem?.text].filter(Boolean))+(isReplay?'':btn('resolveIt','请助手帮忙','primary wide')));
      case 'rebuildView':return act('build',{mode:trial()?'compare':'revise',force:true});
      case 'refreshFrame':if(!base){posted=null;error='';return stage()}cache.delete(mark(edits));return compute();
      case 'refer':return focusAgent();
      case 'say':return speechBar.start();
      case 'ideas':closeDialog();requestMode='revise';return send(false,true);
      case 'chooseIdea':{
        const r=b.closest('[data-round]')?.dataset.round;
        return chooseIdea(r?state.dialogue.find(x=>x.id===r):state.next_plan,+idx)
      }
      case 'road-plan':
        if(working()||state.awaiting||omitted.size)return;
        closeDialog();const includeHistory=harness.level();harness.afterSend();return act('plan',{history:includeHistory,surface:context(),observation:observation()})
    }
 }
 function setup(){
    motion.setup((k,v,precise)=>{
       const s=span(k),p=parameter(k);
       const step=isCount(p)?1:precise ? 0.1 : s.step;
       if(!step||!p)return;
       setValue(k,Math.max(s.lo,Math.min(s.hi,Math.round(v/step)*step)),'edge')
    },finish,typeIn);
    viewer?.listen(cameraChanged);
    partBar.setup(decorate);
    viewer?.hover((f,point)=>{
       if(!here()||pending||activeHold||!painted)return '';
       const part=partBar.partFor(f,painted,point);
       if(part&&!partBar.partFor(f,painted))return {label:'调整'+part,noTint:true};
       const p=motion.forFace(f,painted,active(),read)[0];
       if(part&&partBar.all().some(g=>g.label===part&&g.retained))return part+' · 保留原件';
       return p?'点选调整'+p.label+' · '+fixed(read(p.id))+' '+p.unit:part?'调整'+part:isReplay?'点选部位':'点选后，告诉助手这里怎么改'
    });
    if(!isReplay)speechBar.setup();
    document.addEventListener('change',ev=>{if(ev.target.id==='sendVoice')speechBar.setDirect(ev.target.checked)});
    const quick=$('#quickEdit');
    quick.addEventListener('input',e=>{
       const t=e.target;
       if(t.id==='directRange'||t.id==='directValue')setValue(chosen,t.valueAsNumber,t.id==='directRange'?'range':'field')
    });
    quick.addEventListener('change',finish);
    quick.addEventListener('focusout',e=>{
       const t=e.target;
       if(t.id==='directValue'&&parameter(chosen)){
           if(t.value===''||t.valueAsNumber!==read(chosen)){
              t.value=fixed(read(chosen));notify('已恢复到上一个可用值。')
           }
           finish()
       }
    });
    quick.addEventListener('keydown',e=>{
       if(e.target.id==='directValue'&&e.key==='Enter'){e.preventDefault();e.target.blur()}
    });
    $('#pick').addEventListener('change',e=>{if(e.target.id==='selectedScope'){scope=e.target.value;describeContext()}});
    document.addEventListener('pointerdown',e=>{
       const hold=e.target.closest('[data-a="holdView"]');
       if(hold&&e.button===0){hold.setPointerCapture(e.pointerId);startHold();e.preventDefault()}
       if(partBar.open()&&!e.target.closest('#partNav,#partGrid,[data-a="moreDials"]'))partBar.dismiss();
       if(rack&&!e.target.closest('#catalog,[data-a="catalog"]')){rack=false;listDials()}
    });
    for(const event of ['pointerup','pointercancel','lostpointercapture','blur'])window.addEventListener(event,stopHold);
    document.addEventListener('keydown',e=>{
       if(!state||!here()||!overlay.hidden||e.isComposing)return;
       const t=e.target;
       if(e.key==='Escape'&&partBar.open()){e.stopImmediatePropagation();partBar.dismiss();return}
       if(e.key==='Escape'&&(rack||chosen||sel)){
         e.stopImmediatePropagation();if(rack){rack=false;listDials()}else{sel=null;scope='';closeDial()}
         return
       }
       if(t.matches('textarea,input,select,[contenteditable]'))return;
       if(t.dataset.a==='holdView'&&[' ','Enter'].includes(e.key)){e.preventDefault();startHold();return}
       if((e.ctrlKey||e.metaKey)&&['y','z'].includes(e.key.toLowerCase())){
         e.preventDefault();undo(e.shiftKey||e.key.toLowerCase()==='y')
       }
    },true);
    document.addEventListener('keyup',ev=>{if([' ','Enter'].includes(ev.key))stopHold()});
    window.addEventListener('pagehide',()=>saveLocal(true));
    document.addEventListener('visibilitychange',()=>{if(document.hidden)saveLocal(true)});
 }
 function replayIssue(){
   if(!valid())return '请先补全尺寸。';
   if(pending||!base&&!error)return '预览正在更新，请等新形状出现后再继续。';
   // A visible intersection is useful evidence for a repair conversation.
   // Refuse a stale frame, but allow the exact unverified shape as a new proposal.
   if(error||!live?.meshes?.sketch||!matching(current)||live?.scope_error||!painted)return '当前画面还没有对应上这组尺寸，请调整或还原后再试。';
   return ''
 }
 return {ideaDrawing,exportDialog,replayIssue,needsRepair:()=>!!live?.conflict,clearPick,transition,inspiration,selected,banner,clearChoice,setup,present,accept,leave,context,observation,isStep,selection,picked,has:a=>commands.has(a),run,intro,saveLocal,compute,ideas,describeContext,options,feedback,finish}
})();
