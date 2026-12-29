'use strict';
// The model area always reflects the current project. Preview meshes have no STEP selection or save token.
const roadmap=(()=>{
 const client=crypto.randomUUID();
 let seq=0,cache=null,stamp='',issue=null,stash=null,expanded=false,planKey='',choice=0;
 const draft=()=>!!(state.draft?.design?.features?.length&&!state.draft.build&&!state.draft.design.questions.length);
 const key=()=>JSON.stringify([state.id,active()?.design,state.locks,state.effective_rules,active()?.preserve]);
 const canPreview=()=>draft()&&(!working()||cache?.key===key());
 function original(){
    return draft()&&cache?.revision===state.revision&&cache?.key===key()?cache.task:null
 }
 const actual=a=>['x','y','z'].map(k=>fmt(a[k])).join(' × ')+' mm';
 const observation=()=>issue?[issue.heading,issue.text].filter(Boolean).join('。'):'';
 function reset(){
    seq++;cache=issue=stash=null;stamp=planKey='';choice=0;expanded=false
 }
 function panel(){$('#roadPanel').hidden=true}
 function planBlock(plan){
    const m=plan.milestones;choice=Math.min(choice,m.length-1);
    return '<div class="road-plan"><div class="road-list">'+m.map((v,i)=>btn('road-item','<span>'+(i+1)+'</span>'+E(v.title),
      i===choice?'active':'','data-idx="'+i+'" aria-pressed="'+(i===choice)+'"')).join('')+'</div>'+
      '<div class="road-choice"><p>'+E(m[choice].reason)+'</p><div>'+btn('road-plan','重新规划','link')+btn('road-fill','填入对话'+icon('arrow'),'outline')+'</div></div></div>'
 }
 function updateFailure(){
    const area=$('#failureState');
    if(area){const y=$body.scrollHeight-$body.scrollTop-$body.clientHeight<54;area.outerHTML=workshop.failure(state);if(y)$body.scrollTop=$body.scrollHeight}
 }
 function notice(){
    if(!draft()||!issue)return '';
    const text=issue.code==='crossing'?'已保留当前参数。重新导出不会改变相交的表面，请先检查标出的部位，或让 AI 调整构造。':issue.text;
    if(issue.level==='stop')return '<div class="live-problem"><b>'+E(issue.heading)+'</b><p>'+E(text)+'</p>'+
         btn('road-fix','写好修正请求','link')+btn('params','按部位试调','link')+'</div>';
    return ''
 }
 function sync(){
    if(!state)return;
    if(!draft()){issue=null;stamp=''}
    panel()
 }
 function put(r,keep){
    const diagnostic=r.conflict;
    $('#empty').hidden=true;$('#toolbar').hidden=$('#guide').hidden=false;
    $('#guide').textContent=diagnostic?.curves?.length?'橙线标出表面相交处 · 可旋转查看':diagnostic?.faces?.length?'橙色为相关表面 · 可旋转查看':diagnostic?.diagram?'合并前的部件 · 橙线为最近间距':'拖动旋转 · 滚轮缩放 · 临时图不可选面';
    $('#status').innerHTML='<b class="road-state '+(diagnostic?'bad':'')+'"><span class="dot"></span>'+
       (diagnostic?'异常示意 · 未通过核验':working()?'上次试算 · 正在处理':'当前提案 · 临时预览')+'</b>'+
       '<p>'+(diagnostic?.diagram?'合并前外形　':'外形试算　')+actual(r.actual)+'</p>';
    const marker='draft/'+cache.tag;
    if(shown!==marker){viewer?.paint({...r,bytes:r.meshes.sketch,readOnly:true},keep);shown=marker}
 }
 async function preview(){
    const current=key(),keep=!!shown&&!!cache&&cache.id===state.id;
    const local=++sequence;
    if(sel)unpick();
    if(cache?.key!==current||cache?.revision!==state.revision&&(!cache?.result||cache?.result?.failure)){
       const revision=state.revision,project=state.id,n=++seq;
       cache={id:project,key:current,tag:n,revision};
       cache.task=api('sketch',{id:project,revision,values:{},sequence:n,client,layer:null,difference:false}).then(data=>{
          if(data.skipped||data.sequence!==n||data.revision!==revision)throw Error('预览已更新。');
          return data
       }).catch(e=>({failure:e.message}))
    }
    const item=cache;
    if(!item.result){
       stamp='loading';issue=null;
       $('#status').innerHTML='';$('#guide').hidden=$('#toolbar').hidden=true;
       if(shown){viewer?.clear();shown=''}
       $('#empty').hidden=false;
       $('#empty').innerHTML='<div class="road-plain"><span class="spin"></span>正在生成当前提案的三维预览…</div>';
       panel();item.result=await item.task
    }
    if(cache!==item||local!==sequence||!draft()||oldView)return;
    const r=item.result;
    stamp='ready';
    issue=r.failure?{heading:'临时图尚未生成',level:'unknown',text:r.failure}:findings.compare(r,null,false);
    if(issue?.level==='stop')issue.heading='当前稿 · '+issue.title;
    if(r.meshes?.sketch&&r.actual)put(r,keep);
    else{
       viewer?.clear();shown='';$('#status').innerHTML='';$('#toolbar').hidden=$('#guide').hidden=true;
       $('#empty').hidden=false;
       $('#empty').innerHTML='<div class="road-plain"><b>'+E(r.conflict?.part||'当前提案没有可用的图形')+'</b><p>'+E(issue?.text||'请查看下方的检查结果。')+'</p>'+
           (last()?btn('compare','查看上次保存的模型','outline'):'')+btn('road-refresh','重新试算','link')+'</div>'
    }
    panel();updateFailure();
    if(tab==='check'&&!working())bottom();
    if(tab==='talk'&&!working()){
       const main=$('#foot .next [data-a="build"]');
       if(main){main.outerHTML=hint()||btn('build','试建这版'+icon('arrow'),'outline')}
    }
 }
 function hint(){
    return issue?.level==='stop'?btn('road-fix','写好修正请求','outline'):draft()&&stamp==='loading'?btn('build','正在检查…','outline','disabled'):null
 }
 function options(s){
    if(!s?.length)return '';
    const row=(x,i)=>'<div><b>'+E(x.title)+'</b><p>'+E(x.reason)+'</p>'+
          btn('road-repeat','沿这个方向继续','link','data-idx="'+i+'"')+'</div>';
    return '<div class="road-history">'+row(s[0],0)+'</div>'+
       (s.length>1?'<details class="earlier"><summary>其他建议</summary><div class="road-history">'+s.slice(1).map((x,i)=>row(x,i+1)).join('')+'</div></details>':'')
 }
 function fill(text,mode){
    if(working()||pendingImport||omitted.size||state.awaiting)return notify('先处理当前问题或附件。');
    requestMode=mode||'revise';delivery='proposal';
    const note=[typing.trim(),text].filter(Boolean).join('\n');
    if(note.length>12000)return notify('输入框内容过长，请先整理。');
    if(tab!=='talk')switchTab('talk');else bottom();
    harness.fill(note);document.body.classList.remove('see-work')
 }
 function askAbout(p,values={}){
    if(working()||state.awaiting||pendingImport||omitted.size)return notify('先处理当前问题。');
    const changes=Object.entries(values).map(([k,v])=>{
       const prm=active().design.parameters.find(q=>q.id===k);return prm.label+' '+v+' '+prm.unit
    }).join('，');
    const reason=p?[p.heading,p.text].join('。'):state.error||'当前构造无法完成核验';
    const note=(changes?'我的未提交试调值是'+changes+'。':'')+'当前检查发现'+reason+
      '请结合当前设计，保留已确认要求和锁定值，修正导致问题的构造或核对公式。如需改变已有要求，请先说明取舍。先给出修改提案。';
    if(typing.length+note.length+2>12000)return notify('输入框内容过长，请先整理。');
    if(changes){stash={id:state.id,rev:state.revision,values};edits={}}
    fill(note,trial()?'compare':'revise')
 }
 function unstash(){
    if(stash&&stash.id===state.id&&stash.rev===state.revision&&!changed()){edits=stash.values;stash=null}
 }
 const has=a=>a?.startsWith('road-');
 async function run(a,idx,button){
    if(a==='road-refresh'){cache=null;return stage()}
    if(a==='road-toggle'){expanded=!expanded;return panel()}
    if(a==='road-item'){choice=Number(idx);return panel()}
    if(a==='road-fix')return askAbout(issue);
    if(a==='road-repeat'){
       const item=state.dialogue.find(x=>x.id===button.closest('[data-round]')?.dataset.round)?.milestones?.[+idx];
       if(item)return fill(item.request)
    }
    if(a==='road-fill')return fill(state.next_plan.milestones[choice].request);
    if(a==='road-plan'){
       if(working()||state.awaiting||changed()||omitted.size)return notify('先处理当前问题或修改。');
       expanded=true;choice=0;const use=harness.level();harness.afterSend();
       return act('plan',{history:use,observation:observation()})
    }
 }
 return {panel,canPreview,preview,draft,original,reset,sync,run,has,notice,askAbout,unstash,options,observation,hint,problem:()=>issue}
})();

