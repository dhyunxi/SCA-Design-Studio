'use strict';
const isReplay=window.parent!==window&&location.search==='?replay';
const $=q=>document.querySelector(q), $$=q=>Array.from(document.querySelectorAll(q)), E=s=>String(s??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const glyphs={
 plus:'M5 12h14M12 5v14',minus:'M5 12h14',down:'m6 9 6 6 6-6',clock:'M3 4v6h6M3 10a9 9 0 1 1 1 8M12 7v5l3 2',
 export:'M4 15v5h16v-5M12 3v12m-5-5 5 5 5-5',fit:'M9 4H4v5M15 4h5v5M4 15v5h5M20 15v5h-5',
 cube:'M12 2 2.8 7v10l9.2 5 9.2-5V7L12 2ZM3 7l9 5 9-5M12 12v10',
 msg:'M21 14a4 4 0 0 1-4 4H9l-6 4V6a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3zM8 9h8M8 13h4',
 sliders:'M3 6h5m4 0h9M3 12h10m4 0h4M3 18h5m4 0h9M8 4h4v4H8zm5 6h4v4h-4zm-5 6h4v4H8z',
 verify:'m4 12 5 5L20 6',arrow:'M4 12h16m-6-6 6 6-6 6',send:'M12 20V4l-7 7M12 4l7 7',
 clip:'M20 11 11 20a6 6 0 0 1-8-8l10-10a4 4 0 0 1 6 6L9 18a2 2 0 0 1-3-3l9-9',
 unlock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0',lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3',
 x:'M5 5l14 14M19 5 5 19',compare:'M12 2v20M9 5H3v14h6M15 5h6v14h-6',
 open:'M13 4h7v7M20 4 9 15M9 5H4v15h15v-5',file:'M5 3h9l5 5v13H5zM14 3v6h5M8 13h8M8 17h5',
 target:'M5 12a7 7 0 1 0 14 0 7 7 0 1 0-14 0M12 2v5m0 10v5M2 12h5m10 0h5'
};
Object.assign(glyphs,{
  panel:'M3 6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM9 4v16',
  right:'m9 6 6 6-6 6',edit:'m15 5 4 4m-16 12 5-1 13-13-4-4L4 16z',
  compose:'M12 4H6a3 3 0 0 0-3 3v11a3 3 0 0 0 3 3h11a3 3 0 0 0 3-3v-6M9 15l1-4L19 2l3 3-9 9z',
  folderPlus:'M21 11V8a1 1 0 0 0-1-1h-9L9 4H4a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h8m3-2h7m-3.5-3.5v7',
  archive:'M3 4h18v4H3zM5 8v12h14V8M10 12h4',
  pin:'m14 3 7 7m-6-6-7 7-4 1 8 8 1-4 7-7M8 16l-5 5',
  move:'M3 6v13a1 1 0 0 0 1 1h9M3 6a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v1M12 15h10m-4-4 4 4-4 4',
  mic:'M9 5a3 3 0 1 1 6 0v7a3 3 0 0 1-6 0V5ZM5 11v1a7 7 0 0 0 14 0v-1M12 19v3',
  undo:'M9 5 4 10l5 5m-5-5h10a6 6 0 0 1 6 6v2',redo:'m15 5 5 5-5 5m5-5H10a6 6 0 0 0-6 6v2',
  more:'M5 11.4a.6.6 0 1 0 0 1.2.6.6 0 0 0 0-1.2M12 11.4a.6.6 0 1 0 0 1.2.6.6 0 0 0 0-1.2M19 11.4a.6.6 0 1 0 0 1.2.6.6 0 0 0 0-1.2',
  search:'M16 16l5 5M18 10.5a7.5 7.5 0 1 0-15 0 7.5 7.5 0 1 0 15 0',
  layers:'m2 8 10-5 10 5-10 5L2 8Zm0 4 10 5 10-5M2 16l10 5 10-5',
  folder:'M3 6v13a1 1 0 0 0 1 1h16a1 1 0 0 0 1-1V8a1 1 0 0 0-1-1h-8L9 4H4a1 1 0 0 0-1 1v1M3 10h18',
  layout:'M3 5h18v14H3zM10 5v14',corner:'M6 18 18 6M6 6h12v12',
  back:'M20 12H4m6-6-6 6 6 6',stop:'M6 6h12v12H6z',
  tune:'M3 7h9m5 0h4M3 17h4m5 0h9M12 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M7 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0',
  book:'M12 6Q6 3 3 5v14q4-2 9 0 5-2 9 0V5q-4-2-9 1v13',
  copy:'M9 9h11v11H9zM5 15H4V4h11v1',
  spark:'m11 4 2.8 7L21 14l-7.2 2.4L11 23l-2.9-6.6L1 14l7.1-3L11 4Zm8-3v6m-3-3h6',
  question:'M22 12a10 10 0 1 0-20 0 10 10 0 0 0 20 0M9 9a3 3 0 1 1 4 2.9q-1 .5-1 2M12 17h.01'
});
const icon=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" aria-hidden="true"><path d="'+glyphs[k]+'"/></svg>';
$$('[data-i]').forEach(el=>el.innerHTML=icon(el.dataset.i));
const btn=(a,t,c='',attrs='')=>'<button data-a="'+a+'" class="'+c+'" '+attrs+'>'+t+'</button>';
const version=n=>'V'+String(n).padStart(2,'0'),fmt=n=>Number(n.toFixed(3)).toLocaleString('zh-CN',{maximumFractionDigits:3}),list=items=>items.map(s=>'<div class="item">'+E(s)+'</div>').join('');
const source=t=>'<div class="source">'+E(t)+'</div>';
const actions={modeling:'正在分析需求',building:'SimpleCAD 正在建模',exporting:'正在导出 STEP',checking:'正在回读几何'};
const stages={...actions,empty:'新设计',proposed:'待核对提案',clarify:'需要补充',failed:'本轮未通过',saved:'已保存',preview:'已建模 · 待核对'};
const examples=[
 ['桌面收纳','设计一个放回形针和橡皮的小托盘，两格并排，外形 120 × 70 × 25 mm，侧壁和底部厚 3 mm，隔断居中。'],
 ['机械安装件','做一个 L 形安装支架，宽 60 mm，水平臂长 80 mm，竖直臂高 50 mm，厚度 6 mm。水平面开两个直径 6 mm 的通孔，距前端 16 mm，左右对称，孔距 40 mm。'],
 ['旋转体','设计一个轴套，外径 32 mm，内径 20 mm，总长 42 mm。一端带直径 48 mm、厚 5 mm 的圆形凸缘。']
];
const $body=$('#body'),foot=$('#foot'),overlay=$('#overlay');
const omitted=new Set();
let requestMode='revise',delivery='auto';
const trial=()=>state?.draft?.mode==='compare';
const modes={diagnose:'只诊断',compare:'仅试调',revise:'修改提案'};
function modeBar(){
 if(!active()&&!last())return '';
 const mode=trial()&&requestMode==='revise'?'compare':requestMode;
 return '<div class="permissions" role="group" aria-label="本次处理方式">'+Object.entries(modes).map(([k,t])=>
  btn('mode',t,mode===k?'active':'','data-key="'+k+'" aria-pressed="'+(mode===k)+'" '+(trial()&&k==='revise'?'disabled title="先采用或放弃当前试调"':''))).join('')+'</div>'
}
function protections(a){
 const r=state.effective_rules||a?.rules||{},lines=[];
 for(const l of Object.values(r.limits||{}))lines.push(l.label+'　'+fmt(l.min)+' – '+fmt(l.max)+' '+l.unit);
 if(r.holes?.length)lines.push('保护原有 '+r.holes.length+' 段内圆柱面的直径和位置');
 for(const [k,v] of Object.entries(state.locks||{}))lines.push('锁定 '+(a.design.parameters.find(p=>p.id===k)?.label||k)+'　'+fmt(v));
 return tuner.limits()+(lines.length?'<details><summary>当前保护条件 · '+lines.length+'</summary>'+list(lines)+'</details>':'')
}
function rangeDialog(key){
 const a=active(),p=a.design.parameters.find(x=>x.id===key),r=a.rules?.limits?.[key];
 const field=(id,label,v)=>'<label>'+label+'<input type="number" step="any" id="'+id+'" value="'+E(v??'')+'"></label>';
 modal('可调范围 · '+p.label,'<p>当前值 '+fmt(p.value)+' '+E(p.unit)+'。模型提案和手动调整都需要在范围内。数值锁仍优先。</p><div class="bounds">'+field('rangeLow','下限',r?.min)+field('rangeHigh','上限',r?.max)+'</div><div class="line">'+
 (r?btn('clearRange','移除范围','link','data-key="'+E(key)+'"'):'')+btn('setRange','应用范围','primary','data-key="'+E(key)+'"')+'</div>')
}
let state=null,tab='talk',info=null,sel=null,scope='',model=null,oldView=false,shown='',sequence=0,toastTimer,selectedVersion=null,typing='',edits={},sending=false,pendingImport=false;
const last=()=>state?.history?.at(-1),active=()=>state?.draft||last(),working=()=>!!actions[state?.stage],changed=()=>Object.keys(edits).length>0;
function notify(t){clearTimeout(toastTimer);$('#toast').innerText=t;$('#toast').hidden=false;toastTimer=setTimeout(()=>$('#toast').hidden=true,4300)}
function modal(title,body){overlay.classList.remove('roomy');overlay.hidden=false;$('#overlay section').innerHTML='<div class="line"><h2>'+E(title)+'</h2>'+btn('close',icon('x'),'','aria-label="关闭"')+'</div>'+body;$('#overlay section').scrollTop=0}
function closeDialog(){overlay.hidden=true;overlay.classList.remove('roomy')}
async function api(path,payload={},binary=false){
 if(!isReplay&&payload.id===state?.id&&state?.model_reference&&
    ['act','local-build','matrix','forecast','sketch','interpret'].includes(path)&&!('model_reference' in payload)){
   payload={...payload,model_reference:{...state.model_reference}}
 }
 if(isReplay){
    if(!state?.previewKey||!['forecast','sketch'].includes(path))throw Error('这里仅供试调。要接着做，请另开对话。');
    payload={...payload,id:state.id,revision:0,previewKey:state.previewKey}
 }
 const response=await fetch('/studio/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-Workspace':'sca'},body:JSON.stringify(payload)});
 if(!response.ok)throw Error((await response.json()).error||'请求失败');
 return binary?response.blob():response.json()
}
function pick(f,point){surface.picked(f,point)}
let viewer;
try{viewer=makeViewer(pick)}catch(err){notify('三维视图不可用，请在支持 WebGL 的浏览器打开。')}
function drawPick(){surface.selection()}
function unpick(){surface.clearPick();viewer?.highlight([])}
function candidate(){return state.draft?.build?state.draft:last()}
function reference(){return state.draft?.build||roadmap.canPreview()?state.trial_reference?.build?state.trial_reference:last():state.history.at(-2)}
async function stage(){return surface.present()}
function blocks(){
 const d=active()?.design,s=state;
 if(working())return '<div class="panel"><div class="row"><span class="spin"></span><b>'+actions[s.stage]+'</b></div><p>'+(s.stage==='modeling'?'请稍候，可以在对话中查看进度。':'正在处理候选副本，已确认版本保持不变。')+'</p></div>';
 let err=s.error?workshop.failure(s):'';
 if(d?.questions.length)err+='<div class="panel warning"><b>需要你决定</b>'+list(d.questions)+'</div>';
 const i=s.inspection;
 if(i)err+='<div class="panel"><b>诊断结果 · 设计未改动</b><p>'+E(i.request)+'</p><div class="text">'+E(i.summary)+'</div>'+list(i.questions)+'</div>';
 if(s.visual_evidence)err+=visualNotes.summary(s.visual_evidence);
 if(trial())err+='<div class="panel"><b>仅试调</b><p>原版本保持不变。核对试调结果后，可以采用或放弃。</p></div>';
 return err
}
function requests(){
 const a=active(),turns=state.turns.length?state.turns:a?.requests||[];
 const sources=turns.map(x=>[x.outcome==='stopped'?(x.mode==='compare'?'试调已停止 · 未带入下轮':'操作中断 · 未确认'):x.mode==='compare'?(x.adopted?'试调 · 已采用':'仅试调'):'',x.request,x.document,x.image?'附有参考图':'',x.selection?'已选面 '+x.selection.id+' · '+x.scope:'',...(x.edits||[]).map(p=>p.label+' '+p.old+' → '+p.value)].filter(Boolean).join('\n')).filter(Boolean);
 return sources.length?'<details><summary>本轮原始输入 · '+sources.length+'</summary>'+sources.map(source).join('')+'</details>':''
}
function requirements(d){
 if(!d.requirements.length)return '';
 if(working()||d.questions.length)return '<h3>设计要求</h3>'+list(d.requirements);
 return '<h3>'+(d.manual_override?'原需求记录 · 最新值见参数表':'设计要求')+'</h3><p>取消不需要的项，再提交修改。已确认的版本保持不变。</p>'+
   d.requirements.map((q,i)=>'<div class="req-row"><label class="choice"><input type="checkbox" data-requirement="'+i+'" '+(omitted.has(i)?'':'checked')+'><span>'+E(q)+'</span></label>'+btn('pin','保留','link','data-idx="'+i+'" title="作为本项目长期决定"')+'</div>').join('');
}
function params(){
 if(tuner.available())return tuner.panel();
 const d=active()?.design;
 if(!d||d.questions.length)return '<h2>设计参数</h2><p>需求明确后，助手会提出可调参数和建模步骤。</p>';
 const prev=state.draft?last():state.history.at(-2);
 const a=active(),r=a.rules||{},n=r.holes?.length||0;
 return '<div class="line"><h2>设计参数</h2><span class="pill">共 '+editableParameters().length+' 项</span></div><p>锁只固定参数值。要保留原孔的直径和位置，请单独保护孔。</p>'+
 workshop.design(a)+(a.report?.actual?.hole_count?btn('holes',n?'解除 '+n+' 段孔壁的保护':'保护全部内圆柱面 · '+a.report.actual.hole_count+' 段','outline '+(n?'active':''),working()?'disabled':''):'')+
 editableParameters().map(p=>{
    const k=p.id,lock=k in state.locks,was=prev?.design.parameters.find(o=>o.id===k)?.value,v=edits[k]??p.value;
    const l=r.limits?.[k],bounds=btn('range',l?fmt(l.min)+' – '+fmt(l.max):'设置范围','link bound','data-key="'+E(k)+'" '+(working()?'disabled':''));
    return '<div class="param"><span>'+E(p.label)+harness.origin(p)+(was!==undefined&&was!==p.value?'<br><small>原值 '+fmt(was)+'</small>':'')+'<br>'+bounds+workshop.usedBy(a,k)+'</span><input type="number" step="any" data-param="'+E(k)+'" aria-label="'+E(p.label)+'" value="'+E(v)+'" '+(lock||working()?'disabled':'')+'><small>'+E(p.unit)+'</small>'+btn('lock',icon(lock?'lock':'unlock'),lock?'active':'','data-key="'+E(k)+'" title="'+(lock?'解除锁定':'锁定当前值')+'" '+(working()?'disabled':''))+'</div>'
 }).join('')+'<h3>建模特征 · '+d.features.length+'</h3>'+d.features.map((f,i)=>'<details><summary>'+(i+1)+'. '+E(f.label)+'</summary>'+source(f.id+' = '+f.expr)+'</details>').join('')
}
function diff(d,old){
 if(!old)return '<p>首次建模，共 '+d.parameters.length+' 个参数和 '+d.features.length+' 个建模步骤。</p>';
 const before=Object.fromEntries(old.parameters.map(p=>[p.id,p]));
 const rows=[];
 for(const p of d.parameters){
   const a=before[p.id];delete before[p.id];
   if(!a||p.value!==a.value)rows.push('<div class="diff"><span>'+E(p.label)+'</span><b><del>'+(a?fmt(a.value):'新增')+'</del> → '+fmt(p.value)+' '+E(p.unit)+'</b></div>')
 }
 for(const p of Object.values(before))rows.push('<div class="diff"><span>'+E(p.label)+'</span><small>不再单独控制</small></div>');
 const f=d.features.filter(x=>!old.features.some(t=>t.id===x.id&&t.expr===x.expr));
 if(f.length)rows.push('<p>新增或改写的特征　'+E(f.map(q=>q.label).join('、'))+'</p>');
 return rows.join('')||'<p>尺寸与建模表达式保持不变。</p>'
}
function checks(){
 const a=active();if(!a)return '<h2>核对设计</h2><p>提案生成后可查看与已保存版本的差异。</p>';
 const r=a.report,d=a.design,ref=state.draft?(state.trial_reference||last()):state.history.at(-2);
 const labels={x:'X 长度',y:'Y 宽度',z:'Z 高度',volume:'体积',hole_count:'完整内圆柱面'};
 return '<h2>'+(!r?'待构建提案':state.draft?'核对候选模型':'已保存 · '+version(a.number))+'</h2>'+
 workshop.checks(a)+
 protections(a)+'<h3>'+(ref?'与 '+(ref.number?version(ref.number):'试调前')+' 的差异':'初次设计')+'</h3>'+diff(d,ref?.design)+
 (r?'<h3>几何实测</h3>'+Object.entries(r.actual).map(([k,n])=>'<div class="diff"><span>'+labels[k]+'</span><b>'+(k in r.expected?'<del>目标 '+fmt(r.expected[k])+'　</del>':'')+fmt(n)+(k==='volume'?' mm³':k==='hole_count'?'':' mm')+'</b></div>').join('')+(a.preserve?.length?'<p>另有 '+a.preserve.length+' 段保留孔壁通过直径和位置核对。</p>':''):'')+
 '<details open><summary>原提案说明</summary><p>'+E(d.summary)+'</p>'+list(d.assumptions)+'</details>'+requests()
}

function bottom(){
 if(tab==='design'&&tuner.available()){foot.innerHTML=tuner.footer();return}
 foot.innerHTML=harness.composer();
 harness.grow();surface.describeContext();speechBar.refresh()
}
function side(keep=false){
 const y=$body.scrollTop;
 $$('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab===tab));
 $body.classList.toggle('is-chat',tab==='talk');
 $body.innerHTML=tab==='talk'?harness.talk():tab==='design'&&tuner.available()?params():
    (changed()?'<div class="unsaved-note">这里是手调前的核验结果。'+btn('validateOnly','核验手调后的形状','link')+'</div>':'')+blocks()+checks();
 tuner.sync();bottom();assemblyPlayer.refresh();harness.afterSide(keep,y)
}
function switchTab(k){
 if(omitted.size&&k!=='talk')return notify('请先提交修改或恢复勾选。');
 if(k==='design'&&!tuner.available())k='talk';
 const advanced=tab==='design'||k==='design';
 if(advanced){surface.finish();surface.saveLocal(true);oldView=false;docHub.modelView(false)}
 tab=k;
 if(k==='design')document.body.classList.remove('chat-focus');
 document.body.classList.remove('see-work');side();
 if(advanced)stage().catch(e=>notify(e.message))
}
function display(s,keep=false){
 const refreshProvider=working()&&state.id===s.id&&(!actions[s.stage]||state.job!==s.job)&&state.pending_action?.model;
 state=s;
 if(refreshProvider&&!$('#providerDialog').open)providerUI.refresh().catch(()=>{});
 surface.accept(s);localStorage.setItem('sca-project',s.id);shelf.sync(s);
 stage().catch(e=>notify(e.message));side(keep);harness.connect()
}
const draftText=()=>{if(!state)return;sessionStorage.setItem('sca-text-'+state.id,typing)};
let openTicket=0,creating=false;
async function openProject(id,group=shelf.group()){
 if(pendingImport)return notify('请等本批资料读取完毕。');
 if(creating||sending)return;
 const ticket=++openTicket;
 let s;
 creating=!id;
 try{s=await api(id?'get':'new',id?{id}:{group})}finally{if(!id)creating=false}
 if(ticket!==openTicket)return;
 if(!id)shelf.created(s,group);
 if(pendingImport)return notify('请等本批资料读取完毕。');
 draftText();closeDialog();surface.leave();harness.switchProject();roadmap.reset();docHub.switchProject();
 clearTimeout(toastTimer);$('#toast').hidden=true;
 requestMode='revise';delivery='auto';workshop.resetMethods();
 omitted.clear();typing=sessionStorage.getItem('sca-text-'+s.id)||'';edits={};oldView=false;tab='talk';unpick();viewer?.clear();shown='';sequence++;display(s)
}
async function act(op,extra={}){
 if(sending)return;
 const id=state.id;
 if(op==='amend'){extra={...extra,job:state.job,provider_revision:info?.revision}}
 if(op==='generate'||op==='plan'){
   if(!info)await providerUI.refresh();
   if(id!==state.id||sending)return;
   const revision=state.revision;
   const local=!info.configured&&op==='generate'&&active()&&!docHub.count()&&
        (await api('local-build',{id,revision,...extra})).allowed;
   if(id!==state.id||revision!==state.revision||sending)return;
   if(!info.configured&&!local){
     return providerUI.open(async()=>{
       if(id!==state.id||revision!==state.revision)return notify('当前设计已变化，请检查后重新发送。');
       await act(op,extra)
     })
   }
   extra={...extra,provider_revision:info.revision}
 }
 sending=true;
 try{
   const s=await api('act',{id,revision:state.revision,op,...extra});if(state.id!==id)return;
   if(op==='progress'||s.dialogue?.at(-1)?.local_status&&op==='generate'&&s.revision===state.revision){
     state=s;typing='';draftText();harness.afterSend();side();harness.connect();return
   }
   surface.transition(op);closeDialog();oldView=false;
       omitted.clear();if(op==='amend'){typing='';draftText();harness.afterSend()}
    if(op==='generate'){delivery='auto';surface.clearChoice();typing='';draftText();docHub.clear();harness.afterSend()}
   if(op!=='lock')unpick();
   if(['build','adopt','restore','single','save','sample','generate'].includes(op)){tab='talk';docHub.modelView(false)}
   if(op==='generate')workshop.resetMethods();
   if(['save','discard','adopt'].includes(op))requestMode='revise';
   if(op==='adopt')notify('已采用候选，尚未保存。');
   if(['discard','stop','generate','plan'].includes(op))tab='talk';
   if(op==='save')notify('已保存 '+version(s.history.length));
   display(s,['lock','decision','table'].includes(op))
 }catch(e){
   if(e.message.includes('模型设置已更新'))await providerUI.refresh();
   throw e
 }finally{sending=false}
}
async function send(repair=false,ideas=false){
 if(gallery.reviewing())return gallery.beforeSend();
 if(pendingImport)return notify('正在读取附件。');
 if(speechBar.live())return speechBar.start();
 surface.finish();surface.saveLocal(true);
 if(working()){
   if(!docHub.count()&&/^(请问|现在|目前)?(进度|怎么样了|进展如何|修到哪了|做到哪了|好了没|修好了吗|补了吗|完成了吗)[呢吗?？！!。]*$/.test(typing.trim())){
      return act('progress',{text:typing.trim()})
   }
   if(!state.can_amend||!typing.trim())return;
   if(docHub.count()||pendingImport)return notify('本次只能补充文字。附件留在这里，完成后可以一起发。');
   return act('amend',{text:typing.trim()})
 }
 let text=harness.outgoing();
 const picked=!repair&&!ideas&&surface.selected();
 if(picked)text=['按「'+picked.option.title+'」做一版。',text].filter(Boolean).join('\n');
 if(ideas&&!text)text=active()?'沿着现在这版，帮我想两种不同的改法。':'我还没有想法，帮我想两个适合做的日常小物。';
 if(repair)text=text||'根据失败原因修正提案。保留已确认的要求和锁定参数，改动确实导致冲突的构造或核对公式。若需要取舍请先提问。';
 if(omitted.size){
   const d=active().design;
   text='请取消下列要求，保留其余要求。若涉及已锁定项，请先提出冲突。\n'+Array.from(omitted,i=>'· '+d.requirements[i]).join('\n')+'\n'+text
 }
 if(!text&&!docHub.count())return notify('请先输入需求或添加资料。');
 // Direct file requests use the selected version. A model response cannot deliver a file.
 if(!repair&&!ideas&&!picked&&!omitted.size&&!docHub.count()&&!state.awaiting&&requestMode!=='diagnose'){
   const file=text.match(/^(?:请|麻烦)?(?:帮我|给我)?(?:重新)?(?:导出|下载|打包)(?:一下)?\s*(?:这版|当前版本|当前模型|这个模型|模型)?(?:的|为|成)?\s*(STEP|STP|ZIP|完整设计包|设计包|源文件|源码包)?(?:\s*文件)?[。！! ]*$/i);
   if(file){
     if(!last()&&!state.controls)return notify('还没有可导出的模型。先建好并核对实体，再导出。');
     if(state.error&&!last())return notify('这版还没有通过核验。先修复模型，再导出。');
     const kind=file[1]&&(/^(step|stp)$/i.test(file[1])?'step':'zip'),id=state.id,original=typing;
     if(kind&&last()&&!state.draft&&!changed()&&!oldView&&!state.error){
        selectedVersion=last();await exportFile(kind)
     }else surface.exportDialog();
     if(state.id===id&&typing===original){typing='';draftText();bottom()}
     return
   }
 }
 if(oldView&&sel)return notify('请回到当前模型再选择要修改的面。');
 const data={text,ideas,repair_current:repair&&!typing.trim()&&!docHub.count(),inspiration:picked?.ref,surface:surface.context(),mode:repair?(trial()?'compare':'revise'):requestMode,repair,delivery,reply_to:state.awaiting,files:docHub.contentFiles(),history:harness.level(),
    face:surface.isStep()?sel?.id:null,scope,build:model?.build,observation:surface.observation(),...workshop.settings()};
 await act('generate',data)
}
function editableParameters(){
 const skip=state?.controls?.reference_only;
 const ps=active()?.design?.parameters||[];
 return skip?.length?ps.filter(p=>!skip.includes(p.id)):ps
}
function modelName(model=info?.model){
 return model==='deepseek-flash'||model?.startsWith('deepseek-')?'DeepSeek':model||'设计助手'
}
function displayModel(id){
 return id==='deepseek-flash'?'DeepSeek Flash':id==='deepseek-v4-pro'?'DeepSeek Pro':id||'模型设置'
}
function latestModelRequest(){
 const live=state?.pending_action&&state.activity?{...state.pending_action,steps:state.activity.steps,status:'running'}:null;
 const row=[live,...(state?.dialogue||[]).slice().reverse()].find(r=>r?.steps?.some(s=>s.phase==='connecting'||s.phase==='submitted'));
 if(!row)return null;
 const rows=row.steps,attempt=rows.slice(Math.max(0,rows.map(s=>s.phase).lastIndexOf('submitted')));
 const seen=name=>attempt.some(s=>s.phase===name),protocol=attempt.find(s=>s.phase==='submitted')?.transport;
 const responded=seen('accepted'),body=seen('answer');
 const done=body&&(['plan','proposal','diagnosis','clarify','unchanged'].includes(row.status)||seen('validating'));
 let outcome=done?'已收到模型回复':body?'已开始接收正文':seen('thinking')?'模型正在思考':responded?'服务已响应，等待正文':seen('submitted')?'请求已发出':'正在连接服务';
 if(row.status==='stopped'){
   outcome=body?'已开始接收正文，随后停止':responded?'服务已响应，停止前未收到正文':seen('submitted')?'已发送，收到响应前停止':'已停止，未记录发送成功'
 }else if(row.status!=='running'&&!body){
   outcome=responded?'服务已响应，未收到正文':seen('submitted')?'已发送，未记录成功响应':'未记录发送成功'
 }
 return {row,outcome,protocol,responded}
}
function usageContent(){
 const calls=state?.calls||[],formats={chat:'Chat Completions',responses:'Responses',messages:'Messages'};
 const current=info?.profiles.find(p=>p.id===info.active);
 const recent=latestModelRequest();
 let transport='';
 if(recent){
   const {row,outcome,protocol,responded}=recent;
   const when=String(row.at||'').replace('T',' ').slice(5,16);
   const duration=row.status==='running'?'进行中':row.seconds!=null?'本轮共 '+Number(row.seconds).toFixed(1)+' 秒':'';
   transport='<div class="ps-recent"><b>本设计最近一次请求</b><p>'+E([displayModel(row.model),formats[protocol],when].filter(Boolean).join(' · '))+'</p><p>'+E([outcome,responded?'HTTP 200':'',duration].filter(Boolean).join(' · '))+'</p></div>'
 }
 return transport+'<h3>本设计的模型用量</h3>'+(
   calls.slice().reverse().map((c,i)=>'<div class="sub"><b>第 '+(calls.length-i)+' 次 · '+E([c.provider,c.model].filter(Boolean).join(' / '))+(c.task==='repair_structure'?' · 结构修正':'')+' · 调用 '+Number(c.seconds||0)+' 秒</b><p>'+(c.usage?.input_tokens==null&&c.usage?.output_tokens==null?'供应商未提供用量':'输入 '+(c.usage.input_tokens==null?'—':fmt(c.usage.input_tokens))+'　输出 '+(c.usage.output_tokens==null?'—':fmt(c.usage.output_tokens))+' tokens')+'</p></div>').join('')||'<p>'+(recent?'这次请求还没有可用的用量数据。':'本设计还没有用量记录。')+'</p>')+
   '<h3>当前设置</h3><p>'+E([info?.account,info?.model,formats[current?.format]].filter(Boolean).join(' · '))+'</p>'+
   '<p>'+E(info?.configured?providerUI.receiptText(current.receipt):'尚未设置密钥')+'</p>'+
   '<h3>哪些操作会调用模型？</h3><p>对话、规划和自动修正会把相关需求、附件和设计信息发给所选供应商。直接改参数、构建和导出在本机完成。</p>'+
   '<p>这里只统计供应商返回的用量。连接测试、已停止或中断的请求也可能计费，以供应商账单为准。</p><p>工作台 1.17.0 · SimpleCADAPI '+E(info?.sca||'')+'</p>'
}
function usage(){
 modal('模型与用量',btn('providers','模型与供应商设置','outline')+usageContent())
}
function history(){
 modal('版本记录',state.history.slice().reverse().map(v=>'<div class="sub"><div class="line"><b>'+version(v.number)+'</b><small>'+v.at+'</small></div><p>'+E(v.design.summary)+'</p><div class="row">'+btn('exports','导出或在 SimpleCAD 打开','link','data-idx="'+v.number+'"')+workshop.borrowButton(v)+btn('restore','载入为候选','outline','data-idx="'+v.number+'" '+(working()||changed()?'disabled':''))+'</div></div>').join(''))
}
function exportsDialog(n){
 selectedVersion=state.history[n-1];
 if(!selectedVersion)return;
 modal('导出 '+version(n),'<p>'+E(selectedVersion.design.title)+' · 仅使用这一版已通过核验的文件。</p>'+
 [['step','export','STEP 实体','用于继续建模与交换'],['zip','file','完整设计包','STEP、源码、SCADPKG、实测、对话与执行记录'],['native','open','在 SimpleCAD 原生编辑器打开','打开本机独立工作副本，编辑不会自动写回这里']].map(([a,i,k,s])=>btn(a,icon(i)+'<span><b>'+k+'</b><small>'+s+'</small></span>','block')).join(''))
}
async function exportFile(a){
 const v=selectedVersion,payload={id:state.id,build:v.build,number:v.number,model_reference:v.model_reference};
 if(a==='native'){
   modal('打开本机编辑器','<p>正在启动 SimpleCAD…</p>');
   const r=await api(a,payload);
   modal('原生编辑器已就绪','<p>工作副本的修改独立保留。可在编辑器里继续调参、检查和导出。</p><a class="primary wide" target="_blank" rel="noopener" href="'+E(r.url)+'">进入 SimpleCAD '+icon('open')+'</a>');
   return
 }
 const b=await api(a,payload,true);
 if(state.id!==payload.id||selectedVersion?.build!==payload.build||!b.size)return notify('没有下载文件。请重新打开要导出的版本。');
 const anchor=document.createElement('a');
 anchor.href=URL.createObjectURL(b);anchor.download=v.design.title.replace(/[\\/:*?"<>|]/g,'-')+'-'+version(v.number)+'.'+a;document.body.append(anchor);anchor.click();anchor.remove();setTimeout(()=>URL.revokeObjectURL(anchor.href),12000);closeDialog()
}
async function action(b){
 if(gallery.has(b.dataset.a))return gallery.run(b);
 if(b.dataset.shelf)return shelf.run(b);
 if(b.dataset.tab)return switchTab(b.dataset.tab);
 const {a,key,idx}=b.dataset;
 if(surface.has(a))return surface.run(b);
 if(roadmap.has(a))return roadmap.run(a,idx,b);
 if(tuner.has(a))return tuner.run(a,key,b);
 if(docHub.has(a))return docHub.run(a,key,idx,b);
 if(harness.has(a))return harness.run(a,key,idx,b);
 if(workshop.has(a))return workshop.run(a,key,idx,b);
 if(['plus','minus','fit','edges'].includes(a)){const v=viewer?.action(a);if(a==='edges')b.classList.toggle('active',v);return}
 if(a==='close')return closeDialog();
 if(a==='new')return shelf.createThread(key);
 if(a==='example')return harness.fill([typing,examples[+idx][1]].filter(Boolean).join('\n'));
 if(a==='history')return history();
 if(a==='compare'){closeDialog();oldView=!oldView;unpick();surface.describeContext();return stage()}
 if(a==='unpick'){unpick();surface.feedback();return}
 if(a==='scope'){scope=key;drawPick();if(tab==='talk')bottom();return}
 if(a==='providers'){closeDialog();return providerUI.open()}
 if(a==='usage')return usage();
 if(a==='export'||a==='exports')return exportsDialog(+idx||last().number);
 if(['native','zip','step'].includes(a))return exportFile(a);
 if(a==='checks'||a==='talk'||a==='params'){closeDialog();return switchTab(({checks:'check',params:'design',talk:'talk'})[a])}
 if(a==='keepItems'){omitted.clear();side(true);return}
 if(a==='resume-parts')return act('generate',{text:'继续',mode:'revise',delivery:'auto',history:harness.level()});
 if(a==='amend')return send();
 if(a==='send'||a==='repair')return send(a==='repair');
 if(a==='mode'){requestMode=key;bottom();if(!overlay.hidden)surface.options();return}
 if(a==='adopt'){if(oldView){oldView=false;await stage();return notify('已回到试调版本，请核对后采用。')}return act(a)}
 if(a==='range'||a==='holes'){
   if(oldView)return notify('请先回到当前设计。');
   if(a==='range')return rangeDialog(key);
   return act('holes')
 }
 if(a==='clearRange')return act('range',{key,clear:true});
 if(a==='setRange'){
   const min=$('#rangeLow').valueAsNumber,max=$('#rangeHigh').valueAsNumber;
   if(!Number.isFinite(min)||!Number.isFinite(max))return notify('请填写范围的上下限。');
   return act('range',{key,min,max})
 }
 if(a==='lock'){
   if(key in edits)return notify('先保存这次手调，再锁定新的尺寸。');
   return act('lock',{key})
 }
 if(a==='reset'){edits={};side(true);$('#export').disabled=!last();return}
 if(a==='discard'&&trial()&&(state.trial_reference||last()))return modal('返回试调前的提案？','<p>结束本次试调，恢复进入试调前的模型和参数。单独修改过的长期决定仍会生效。</p>'+btn('confirmDiscard','返回试调前','primary wide'));
 if(a==='discard')return modal('放弃本轮提案？','<p>恢复上次保存的模型。已保存的版本全部保留。</p>'+btn('confirmDiscard','放弃本轮','wide outline danger'));
 if(a==='confirmDiscard')return act('discard');
 if((a==='restore'||a==='replace')&&changed())return notify('请先按这组试建或还原改动。');
 if(a==='restore'){
   if(state.draft)return modal('载入 '+version(+idx)+'？','<p>这将替换当前未保存的提案。已保存的版本全部保留。</p>'+btn('replace','载入为候选','primary wide','data-idx="'+idx+'"'));
   return act('restore',{build:state.history[idx-1].build,number:+idx})
 }
 if(a==='replace')return act('restore',{build:state.history[idx-1].build,number:+idx});
 if(a==='stop')return act(a,{job:state.job});
 if(a==='save'){if(oldView){oldView=false;await stage();return notify('已回到候选，请核对后保存。')}return act(a)}
 if(a==='build'){
    if(oldView){oldView=false;await stage();return notify('已回到当前稿，请检查后再试建。')}
    const issue=tab==='design'?tuner.problem():roadmap.problem();
    if(issue?.level==='stop')return notify(issue.title+'。请先调整或修正提案。');
    if(Object.values(edits).some(n=>!Number.isFinite(n)))return notify('请填写所有修改的数值。');
    return act('build',{values:edits,mode:changed()||requestMode==='compare'?'compare':'revise'})
 }
}
document.addEventListener('click',ev=>{
 if(ev.target===overlay)return closeDialog();
 const b=ev.target.closest('button');if(!b||sending)return;action(b).catch(e=>{if(b.dataset.a==='native')closeDialog();notify(e.message)})
});
document.addEventListener('input',e=>{
 const t=e.target;
 if(t.dataset.requirement!==undefined){
   const i=+t.dataset.requirement;
   if(t.checked)omitted.delete(i);else omitted.add(i);
   bottom();return
 }
 if(t.id==='message'){typing=t.value;draftText();const amend=$('[data-a="amend"]');if(amend)amend.disabled=!typing.trim()}
 if(t.id==='delivery')delivery=t.value;
 if(t.dataset.param){
   const k=t.dataset.param,n=t.valueAsNumber,p=active().design.parameters.find(p=>p.id===k);
   if(n===p.value)delete edits[k];else edits[k]=n;
   $('#export').disabled=!last()||changed();bottom()
 }
});
document.addEventListener('keydown',ev=>{
 if(ev.key==='Escape'){if(!overlay.hidden)closeDialog();else unpick()}
 if(ev.key==='Enter'&&!ev.isComposing&&ev.target.id==='message'&&(ev.ctrlKey||ev.metaKey)){ev.preventDefault();send().catch(e=>notify(e.message))}
});
if(isReplay){
 document.body.classList.add('replay-only');
 surface.setup();
 window.replayDesk={
   async mount(s,title,stamp,original){
      if(!s.previewKey||state)throw Error('请重新打开这份预览。');
      state=s;this.original=original;
      $('.work-tabs').innerHTML='<span class="review-title" title="'+E(title)+'">'+E(title)+'</span><small>'+E(stamp)+'</small>';
      $('#view').setAttribute('aria-label','历史模型，可旋转和试调');
      surface.accept(s);await stage()
   },
   read(){surface.finish();return {values:{...edits},issue:surface.replayIssue(),needsRepair:surface.needsRepair()}}
 };
 document.addEventListener('keydown',e=>{
   if(e.key==='Escape'&&overlay.hidden&&!e.isComposing)window.parent.galleryBack?.()
 },true);
 document.addEventListener('dragover',e=>e.preventDefault());
 document.addEventListener('drop',e=>e.preventDefault());
}else{
shelf.setup();docHub.setup();harness.setup();tuner.setup();surface.setup();
(async()=>{
 providerUI.refresh().catch(e=>notify(e.message));
 await openProject(await shelf.start())
})().catch(e=>notify('无法载入工作区。'+e.message));
}
