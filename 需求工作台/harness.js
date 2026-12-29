'use strict';
// Render an allowlisted view of the proposal and the public operation log. Never display raw CLI events.
const harness=(()=>{
 const phases={editing_part:'核对改动和关联部件',designing:'构思结构和尺寸',making_part:'生成部件',reading_parts:'查看相邻零件',checking_part:'试建部件',fixing_part:'修正当前部件',replanning:'重新安排构造',context:'整理本轮需求与资料',connecting:'检查模型连接',prepared:'已整理建模上下文',
    compatibility:'客户端兼容模式 · 等待完整回复',submitted:'已发送，等待响应',accepted:'服务已响应，等待正文',thinking:'正在思考',answer:'正在接收模型回复',
    drawing_reference:'绘制参考线稿',building_from_reference:'线稿已保留，正在按图建模',correcting_motion:'区分直线行程和转轴，重新检查连接',resuming_geometry:'接着上次的修正，重新试建并核对',missing_delivery:'补齐本轮需要的结果',repairing_sketch:'线稿不完整，正在重新画',verifying_output:'检查模型文件和三维预览',recreating_output:'文件核对未通过，正在重新生成',correcting_result:'按最终实测偏差修正构造',correcting_parts:'核对交付件数并重新分件',adjusting_clearance:'保持实物尺寸不变，试配可调间隙',restarting_worker:'重启本机建模进程并复查',validating:'核对提案与参数约束',checking_formula:'更换两组尺寸，复核外形公式',rehearsing:'试建并检查零件能否装配',repairing_shape:'根据实测结果排查构造',inspecting_shape:'查阅建模手册，测量相关部位',reply_limited:'回复超出长度限制，已舍弃不完整内容',reply_interrupted:'供应商中断了这次生成',shorter_reply:'本次改用低思考强度，留出完整输出空间',repairing_format:'请模型补全提案格式',reconnecting:'模型连接恢复中',queued:'已排队，等待本机构建',preflight:'检查表达式与保护条件',
    waiting_kernel:'等待 SimpleCAD 内核',building:'SimpleCAD 构建实体',exporting:'导出 STEP',checking:'回读 STEP 并测量',scope_check:'核对几何与允许的改动'};
 const methodNames={repeat:'重复结构与例外',path:'动作全程避让',interface:'配合面与间隙',drawing:'图纸和尺寸表'};
 const reuseText=r=>({step:'复用已核验的 STEP',package:'复用已有设计包'}[r]||'');
 const labels={proposal:'提案已生成',clarify:'需要你回答',built:'实体已核验',saved:'已保存',blocked:'未通过核对',failed:'未通过记录',stopped:'已停止',diagnosis:'诊断结果',plan:'下一步建议',plan_error:'规划未完成',unchanged:'跳过相同构造'};
 const views={full:['跟随回复','逐段显示设计进展，同时查看尚未核对的回复草稿。'],brief:['看关键进展','方案、试建、修正和核对结果会随进度逐段写进对话。'],final:['等完成再看','运行时只看状态和计时，结束后一次读完进展和结果。']};
 const ix=i=>'data-idx="'+Number(i)+'"',key=k=>'data-key="'+E(k)+'"';
 const inFlight=()=>state?.pending_action;
 const rows=()=>state?.dialogue||[];
 const byId=id=>rows().find(r=>r.id===id)||(inFlight()?.id===id?inFlight():null);
 const titleMode=()=>working()?'继续写下一条，当前工作完成后发送…':active()?.design?.questions.length?'补充你的选择、尺寸或其他要求…':roadmap.draft()?'说说想怎么改，或发“继续”先看计划…':active()?'描述要修改的部位，或点选模型上的面…':'描述想做的物件，或拖入图纸、尺寸表、STEP…';
 const fmtSec=n=>Number(n||0)<60?Number(n||0).toFixed(n<10?1:0)+' 秒':Math.floor(n/60)+' 分 '+Math.floor(n%60)+' 秒';
 const stamp=s=>String(s||'').replace('T',' ').slice(5,16);
 const flow=()=>views[localStorage.getItem('sca-flow')]?localStorage.getItem('sca-flow'):'brief';
 const props=new Map(),responses=new Map();
 let auto=true,channel=null,clock=null,visible=36,chooser=0,queuedFrame=0;
 function level(){return props.get(state?.id)??true}
 function afterSend(){props.delete(state.id);auto=true}
 function origin(p){
    const tags={request:'用户原文',reference:'资料原文',manual:'手动修改',spec:'选定规格',suggested:'模型建议',derived:'推导值',unconfirmed:'待确认',inherited:'沿用已有值'};
    const name=tags[p.origin];if(!name)return '';
    return '<span class="basis '+(['manual','request','reference','spec'].includes(p.origin)?'given':'')+'" title="'+E(p.evidence||name)+'">'+name+'</span>'
 }
 function parameterList(d){
    return d.parameters.length?'<details><summary>参数与来由 · '+d.parameters.length+'</summary><p>原文标记表示在此次输入中找到引文和数值，参数对应关系仍可在建模前核对。</p>'+
      d.parameters.map(p=>'<div class="basis-row"><span>'+E(p.label)+'　<b>'+fmt(p.value)+' '+E(p.unit)+'</b>'+origin(p)+'</span>'+
      (p.evidence?'<small>'+E(p.evidence)+'</small>':'')+'</div>').join('')+'</details>':''
 }
 function detailBody(r,live=false){
    const steps=r.steps||[],c=r.context||{};
    const methods=(c.methods||[]).concat(c.plan?['比较结构方案']:[]);
    const tools=r.tools||[];
    const repairStats=[r.autoEstimates?'已变参复核外形公式':'',r.autoInspections?Number(r.autoInspections)+' 次查证':'',r.autoRepairs?Number(r.autoRepairs)+' 次修改':''].filter(Boolean).join('、');
    const extra=f=>[({chat:'Chat Completions',responses:'Responses',messages:'Messages'})[f.transport],f.phase==='accepted'?'HTTP 200':'',f.images?f.images+' 张图':'',f.features?f.features+' 个特征':'',reuseText(f.reused),(f.transport==='exec'||f.transport?.endsWith('-json'))?'整段返回':''].filter(Boolean).join(' · ');
    return (methods.length?'<div class="step"><b>建模方法</b><span>'+E(methods.join('、'))+'</span></div>':'')+
      steps.map(t=>'<div class="step"><time>+'+Number(t.seconds).toFixed(1)+'s</time><span>'+E(phases[t.phase]||'更新状态')+(extra(t)?' · '+E(extra(t)):'')+'</span></div>').join('')+
      (r.corrections?.length?'<details><summary>结构复查 · '+(repairStats||'本机核对')+(r.repaired?' · 试建通过':'')+'</summary>'+
       r.corrections.map(t=>(t.issue?'<p>'+E(t.issue)+'</p>':'')+(t.change?'<p><b>'+E(t.kind||'处理')+'</b>　'+E(t.change)+'</p>':'')).join('')+'</details>':'')+
      (r.manuals?.length?'<details><summary>参考的 SimpleCAD 手册</summary>'+r.manuals.map(t=>'<p>'+E(t.replace(/^.*\//,'').replace('.md#',' · '))+'</p>').join('')+'</details>':'')+
      (r.op==='build'&&tools.length?'<details><summary>提交给 SCA 的建模步骤 · '+tools.length+'</summary>'+tools.map((f,i)=>'<p>'+(i+1)+'. '+E(f.label)+'</p><code>'+E(f.id+' = '+f.expr)+'</code>').join('')+'</details>':'')+
      (r.tests?.length?'<details><summary>按实物尺寸试放 · '+r.tests.length+' 处</summary><small>尺寸来自明确的输入，位置采用本次提案。</small>'+r.tests.map(q=>'<p>'+E(q.label)+'　'+E(q.message)+'</p>').join('')+'</details>':'')+
      (r.deviations?.length?'<details><summary>实测与容差</summary>'+r.deviations.map(x=>'<p>'+E(x.metric)+'　'+fmt(x.measured)+' / 目标 '+fmt(x.target)+'　偏差 '+fmt(x.delta)+'　允许 ±'+fmt(x.tolerance)+' '+E(x.unit)+'</p>').join('')+'</details>':'')+
      (r.receipt?.evidence?.groups?.length?'<details><summary>导出后复查的部件</summary>'+r.receipt.evidence.groups.map(g=>'<p>'+E(g.name)+(g.members.length?' · '+g.members.length+' 件':'')+' · 已回读'+(g.tests.length?'，已核对'+E(g.tests.join('、')):'')+'</p>').join('')+'</details>':'')
 }
 function process(r){
    if(!r.context&&!r.steps?.length)return '';
    return '<div class="process"><details><summary>'+icon('clock')+(r.op==='build'?'执行记录':'本轮过程')+(r.seconds?' · '+fmtSec(r.seconds):'')+'</summary>'+detailBody(r)+'</details>'+
       (r.context?btn('turnContext',icon('layers')+'本轮上下文','link',key(r.id)):'')+'</div>'
 }
 function inputRow(r){
    if(r.automatic||r.reference_id)return '';
    const manual=(r.edits||[]).map(x=>x.label+' '+fmt(x.old)+' → '+fmt(x.value)).join('，');
    const brief=r.request||(r.op==='build'?(manual?'按新参数建模　'+manual:'确认并建模 · '+r.entity):'');
    const files=r.sources?.length||0;
    if(!brief&&!files)return '';
    const mode=r.repair?'修正 '+r.repair+' / '+(state.repair_limit||2):r.retry?'本机重试 '+r.retry:r.op==='plan'?'':r.mode==='diagnose'?'只分析':'';
    return '<section class="user-line">'+(mode?'<small>'+E(mode)+'</small>':'')+(brief?'<div class="bubble">'+E(brief)+'</div>':'')+
       docHub.attachmentCards(r.sources)+(r.context?.face?'<small>面 '+E(r.context.face)+' · '+E(r.context.scope)+'</small>':'')+'</section>'
 }
 function questions(r,latest){
    if(!r.questions?.length)return '';
    if(!latest)return '<details class="earlier"><summary>当时的问题</summary>'+list(r.questions)+'</details>';
    const answers=responses.get(r.id)||[];
    return '<section class="ask" data-ask="'+E(r.id)+'">'+r.questions.map((q,i)=>{
        const item=r.clarifications?.[i]||{},choices=item.choices||[];
        const effect=item.effects?.[choices.indexOf(answers[i])]||'';
        return '<div class="ask-one"><label for="response'+i+'">'+E(q)+'</label>'+
          (item.reason?'<p class="ask-why">'+E(item.reason)+'</p>':'')+
          (choices.length?'<div class="choice-row">'+choices.map((o,j)=>btn('option','<span>'+E(o)+(o===item.suggested?'<em>建议</em>':'')+'</span>',answers[i]===o?'active':'',ix(i)+' data-choice="'+j+'" title="'+E(item.effects?.[j]||o)+'" aria-pressed="'+(answers[i]===o)+'"')).join('')+'</div>':'')+
          '<small class="answer-effect" id="effect'+i+'">'+E(effect)+'</small>'+
          '<input id="response'+i+'" data-answer="'+i+'" maxlength="900" autocomplete="off" value="'+E(answers[i]||'')+'" '+(choices.length||r.questions.length===1?'hidden':'')+' placeholder="填写这一项"></div>'
      }).join('')+'</section>'
 }
 function answerText(r){
    if(r.amended)return '已按后面的补充调整方向。';
    if(r.status==='stopped'&&r.steps?.some(s=>s.phase==='accepted')){
      if(r.notes?.length)return '已停止。'+(r.notes.some(n=>n.kind==='part')?'之前的试建记录已保留。':'原来的设计已保留。');
      const phases=r.steps.map(s=>s.phase).slice(r.steps.map(s=>s.phase).lastIndexOf('accepted'));
      if(!phases.includes('answer'))return '服务已响应，停止前还没有收到正文。原来的设计已保留。'
    }
    if(r.status==='saved'&&r.op!=='legacy')return version(r.number)+' · '+r.title;
    if(['built','blocked'].includes(r.status)){
      const a=r.actual,m=r.assembly;
      const fit=m&&r.status==='built'?
        (m.supports?m.supports+' 个固定座分开安装，已核对安装孔与滑动路径。':m.hardware?m.hardware+' 处紧固连接，已核对 '+m.sizes.join('、')+' 的孔位和配合。':m.latch?'卡扣有止挡，未模拟弹性。':m.pegs?m.count+' 件，'+m.pegs+' 处圆榫定位，未验证防脱。':
         m.sampled?'运动范围按位置抽查。':m.joints?m.count+' 件，已核对配合几何。':m.count+' 件，静止时未发现穿插。')+
        (m.spins?' 核对了 '+m.spins+' 处转动配合。':'')+(m.kept?'保留了 '+m.kept+' 件原件。':''):'';
      const items=r.status==='built'&&r.receipt?.dimensions||[];
      const checked=items.length?items.map(p=>p.label+' '+fmt(p.before)+' → '+fmt(p.target)+' '+p.unit+
        (p.metric?'（STEP 已核对）':'（参数已核对）')).join('，')+'。\n':
        r.status==='built'&&r.receipt?.changed?'已核对形状变化。':'';
      return checked+'STEP 实测 '+['x','y','z'].map(k=>fmt(a[k])).join(' × ')+' mm'+
          (r.verified?'，已核对 '+r.verified+' 项条件。':'。')+(fit?'\n'+fit:'')+(r.answer?'\n'+r.answer:'')
    }
    return r.answer||''
 }
 // Published explanations belong to the conversation. Tool timings, inputs
 // and diagnostics stay in the expandable process. Drafts are never persisted here.
 const publicNotes=r=>(r.notes||[]).filter(n=>n&&typeof n.text==='string'&&n.text.trim());
 const paragraph=n=>'<p class="story-'+E(n.kind)+'" data-seq="'+E(String(n.seq??''))+'">'+E(n.text)+'</p>';
 function story(r){
    const items=publicNotes(r);
    return items.length?'<div class="work-story">'+items.map(paragraph).join('')+'</div>':''
 }
 function appendStory(feed,notes){
    // Snapshots contain the whole turn. Keep already-read paragraphs in the DOM
    // for selection and scrolling, even across retries and repeated snapshots.
    let count=feed.childElementCount;
    if(count>notes.length||count&&feed.lastElementChild.dataset.seq!==String(notes[count-1].seq??'')){
       feed.replaceChildren();count=0
    }
    if(notes.length>count)feed.insertAdjacentHTML('beforeend',notes.slice(count).map(paragraph).join(''));
    feed.dataset.marker=String(notes.at(-1)?.seq??'');
    feed.hidden=!notes.length
 }
 const brand=name=>'<span class="identity"><img src="logo.svg" alt="">'+E(name)+'</span>';
 function message(r,important,openQ){
    if(r.status==='action')return '<div class="action-note">'+icon('verify')+E(r.answer)+gallery.shortcut(r)+'</div>';
    const answer=answerText(r),saved=r.status==='saved'?state.history.find(v=>v.number===r.number&&v.build===r.build):null;
    const badge=['generate','plan'].includes(r.op)?(r.model?displayModel(r.model):modelName(r.model)):r.op==='legacy'?'早期记录':r.op==='fork'?'从预览继续':'SimpleCAD';
    const trouble=['failed','blocked','plan_error','stopped'].includes(r.status);
    const isIdeas=r.kind==='ideas'&&r.milestones?.length;
    const tag=trouble?({failed:'遇到问题',blocked:'需要调整',plan_error:r.goal==='reference'?'参考图未生成':'建议未完成',stopped:'已停止'})[r.status]:'';
    const stampLine='<div class="chat-meta">'+brand(badge)+(tag?'<span class="outcome '+E(r.status)+'">'+tag+'</span>':'')+'<time>'+E(stamp(r.at))+'</time></div>';
    if(saved&&!r.request)return '<div class="action-note saved-in-line" data-round="'+E(r.id)+'">'+icon('verify')+'已保存 '+version(saved.number)+gallery.shortcut(r)+btn('exports',icon('folder')+'查看文件','link',ix(saved.number))+'</div>';
    const explore=r.status==='built'&&r.build===active()?.build?'<div class="chat-joint" data-fit-build="'+E(r.build)+'" hidden></div>':'';
    const detail=answer&&answer!==publicNotes(r).at(-1)?.text?'<div class="reply-body">'+E(answer)+'</div>':'';
    const canResume=important&&!working()&&state.can_resume&&trouble;
    const simpleError=!canResume&&['failed','blocked'].includes(r.status)&&important&&state.error&&active();
    const canRepair=simpleError&&!working()&&!state.awaiting&&(state.repairs||0)<(state.repair_limit||2)&&
         !['model','runtime','output','constraints'].includes(state.issue?.code);
    const mainError=answer||state.issue?.name||'未能完成这版。';
    const fallback=active()?.report?.pair?.ok?'当前仍是上次核验的模型。':'';
    const renderState=r.status==='built'&&r.build===active()?.build&&important?
      '<div class="display-evidence" data-result="'+E(r.build)+'"></div>':'';
    return '<article class="round" data-round="'+E(r.id)+'">'+inputRow(r)+stampLine+story(r)+
       (simpleError?'<div class="reply-body" id="currentFault">'+E([mainError,fallback].filter(Boolean).join('\n'))+'</div><div class="fault-actions">'+(canRepair?btn('repair','修正并重新建模','link'):'')+btn('checks','查看原因','link')+'</div>':detail)+(canResume?btn('resume-parts','从上次试建处继续','link'):'')+renderState+explore+questions(r,openQ)+
       (isIdeas?(!important?'<details class="earlier"><summary>'+(r.goal==='reference'?'查看当时的参考图':'查看当时的构思')+'</summary>'+surface.ideas(r,true)+'</details>':active()?surface.ideas(r,true):''):roadmap.options(r.milestones))+
       (saved?btn('exports',icon('folder')+'查看 '+version(saved.number)+' 的文件','link',ix(saved.number)):'')+
       '<div class="reply-tools">'+gallery.shortcut(r)+process(r)+
          (answer?btn('copyAnswer',icon('copy'),'quiet',key(r.id)+' title="复制回复" aria-label="复制回复"'):'')+
          (r.op==='generate'&&(r.request||r.sources?.length)?btn('retype',icon('back'),'quiet',key(r.id)+' aria-label="再次引用输入" title="再次引用输入"'):'')+
       '</div></article>'
 }
 function currentCard(){
    const a=active(),d=a?.design;
    if(working())return '';
    const fail=state.error&&rows().at(-1)?.status!=='stopped'?workshop.failure(state):'';
    if(!a||d.questions.length)return fail+(a&&d.requirements.length?'<details><summary>已知要求</summary>'+list(d.requirements)+'</details>':'');
    const notes=workshop.context(a);
    const deferred=d.deferred||[],necessary=deferred.filter(x=>x.before_adoption);
    const pendingLink=(state.effective_rules?.obligations||[]).find(x=>x.suggestion);
    const card='<section class="brief-card">'+(pendingLink?'<div class="pv-rule"><b>'+E(pendingLink.text)+'</b>'+btn('pv-assign','明确测量对象','link',key(pendingLink.id))+'</div>':'')+(trial()?'<p>点击保存后会保留这版手调。</p>':'')+
      (necessary.length?'<p class="before-adopt"><b>采用前还需要你决定</b><br>'+necessary.map(x=>E(x.question)).join('<br>')+'</p>':'')+
      (d.assumptions.length?'<details><summary>暂用的假设与待核实项 · '+d.assumptions.length+'</summary>'+list(d.assumptions)+'</details>':'')+
      (d.requirements.length?'<details '+(omitted.size?'open':'')+'><summary>核对需求 · '+d.requirements.length+'</summary>'+requirements(d)+'</details>':'')+
      parameterList(d)+'<details><summary>建模步骤</summary>'+d.features.map((f,i)=>'<details><summary>'+(i+1)+'　'+E(f.label)+'</summary>'+source(f.id+' = '+f.expr)+'</details>').join('')+'</details>'+(notes?'<details '+(d.updates?.length?'open':'')+'><summary>决定与建模方法'+(d.updates?.length?' · 有更新建议':'')+'</summary>'+notes+'</details>':'')+
      '<details><summary>当前约束和原始输入</summary>'+protections(a)+requests()+'</details></section>';
    return fail+card
 }
 function talk(){
    const history=rows(),pending=inFlight(),latestQuestion=history.findLast(r=>r.questions?.length&&['generate','legacy'].includes(r.op)&&(!state.awaiting||r.ask_id===state.awaiting));
    const welcome=!history.length&&!pending?'<div class="welcome"><h2>今天想做点什么？</h2><p>先说用途就好，形状和尺寸可以边看边改。</p></div>':'';
    const showQuestion=!!(state.draft?.design?.questions.length||state.inspection?.questions?.length);
    return '<div id="messageLog">'+welcome+(history.length>visible?btn('older','前面还有 '+(history.length-visible)+' 条记录','link wide'):'')+
      history.slice(-visible).map(r=>message(r,history.at(-1)===r,showQuestion&&latestQuestion===r&&!pending)).join('')+
      (pending?inputRow(pending)+'<div id="activity"></div>':companionNote())+'</div>'
 }
 function companionNote(){
    const a=active(),d=a?.design;
    if(!a)return state.error&&!rows().length?workshop.failure(state):'';
    if(state.awaiting||d.questions?.length)return '';
    const questions=d.deferred?.filter(x=>x.before_adoption).map(x=>x.question)||[];
    if(questions.length)return '<div class="need-answer"><b>保存之前需要确认</b>'+list(questions)+'</div>';
    if(state.error&&!rows().length)return workshop.failure(state);
    return ''
 }
 function composer(){
    const busy=working(),asking=state.awaiting||active()?.design.questions.length;
    const prompt=omitted.size?'更新':requestMode==='diagnose'?'分析':asking?'继续':delivery==='build'?'建模':'发送';
    const first=!active()&&!state.dialogue?.length;
    const hint=surface.inspiration()?'点建模先看一版，也可以补充想改的地方…':busy?(state.can_amend?'还想改哪里？可以直接补充到这次设计…':'可以先写下一个想法…'):asking?'选上面的答案，或直接告诉我…':first?'比如，想做一个放在床头的眼镜架…':active()?'想改哪里？也可以先点一下模型…':'说说你的想法…';
    const within=omitted.size?'<div class="line">将移除 '+omitted.size+' 条要求'+btn('keepItems','恢复勾选','link')+'</div>':'';
    const canPlan=!busy&&!asking&&!omitted.size&&!surface.inspiration();
    const extras=(!canPlan?'':active()?btn('road-plan',icon('spark')+'下一步','quiet plan-in-context','title="让助手根据当前设计建议下一步"'):
       btn('ideas',icon('spark')+'帮我想两个方向','quiet ideas-action','title="可以先写用途，我会根据它提供两种不同的做法"'));
    const opts=!busy?btn('requestOptions',icon('more'),'quiet','title="本轮设置、建模方法与上下文" aria-label="本轮设置"'):'';
    return within+'<div class="composer new-composer"><div id="surfaceContext" hidden></div><div id="hearing" role="status" hidden></div>'+
       surface.banner()+docHub.draftStrip()+'<textarea rows="2" id="message" aria-label="建模需求" maxlength="12000" placeholder="'+E(hint)+'">'+E(typing)+'</textarea>'+
       '<div class="input-actions">'+btn('attach',icon('clip'),'quiet','title="添加文件，也可以直接拖进来" aria-label="添加附件"')+
       opts+extras+'<div class="grow"></div>'+
       btn('say',icon('mic'),'quiet voice','title="语音输入" aria-label="语音输入"')+
       (busy&&state.can_amend?btn('amend','补充要求','link','title="按新要求继续，复查可沿用的部件" '+(!typing.trim()?'disabled':'')):'')+
       (busy?btn('stop',icon('stop')+'停止','outline danger','title="停止本轮，保留之前保存的版本"'):
       btn('send',prompt+icon('send'),'primary send','title="Ctrl + Enter 发送，Enter 换行" '+(pendingImport?'disabled':'')))+'</div></div>'
 }
 function grow(){
    const field=$('#message');if(!field)return;
    field.style.height='auto';field.style.height=Math.max(54,Math.min(innerHeight*.18,field.scrollHeight))+'px'
 }
 function empty(){
    if(working())return '<div class="center-load"><div class="pulse-cube">'+icon('cube')+'</div><h2>'+(state.stage==='modeling'?'准备设计提案':'生成候选模型')+'</h2><p id="centerPhase"></p></div>';
    const d=active()?.design;
    if(d){
       const ask=!!d.questions.length;
       return '<div class="plan-empty"><div class="spark">'+icon(ask?'question':'cube')+'</div><small>'+(ask?'等待补充条件':state.error?'需要检查':'待确认的设计')+'</small><h1>'+E(d.title)+'</h1>'+
        '<p>'+(ask?'回答对话里的问题后，继续生成方案。':E(d.summary.slice(0,160))+(d.summary.length>160?'…':''))+'</p>'+
        btn(ask?'talk':'params',ask?'回到问题':'先看模型与试调','primary')+'</div>'
    }
    const sample=(k,label,desc)=>btn('sample','<img src="sample-'+k+'.png" alt=""><span><b>'+label+icon('corner')+'</b><small>'+desc+'</small></span>','demo-tile',key(k));
    return '<div class="studio-home"><span class="eyebrow">'+icon('cube')+'本地样件</span><h1>先试试改一个尺寸</h1><p>选择一个样件，调整参数，再查看实体和实测结果。</p>'+
      '<div class="demos">'+sample('tray','双格托','联动尺寸 · 设计表')+sample('seat','定位座','孔壁定位 · 间隙核对')+'</div><small>样件在本机运行，不消耗模型额度</small></div>'
 }
 function counter(){
    const el=$('#elapsed');if(!el||!working())return;
    const a=state.activity;
    el.textContent=fmtSec(Math.max((Date.now()/1000-(a?.started||Date.now()/1000)),a?.elapsed||0))
 }
 function newer(){
    if(tab!=='talk')return;
    $body.scrollTop=$body.scrollHeight;auto=true;$('#jumpNewest').hidden=true
 }
 function moved(){
    auto=$body.scrollHeight-$body.scrollTop-$body.clientHeight<52;
    $('#jumpNewest').hidden=auto||tab!=='talk'
 }
 function paint(a=state?.activity){
    if(!a||!working()||a.job!==state.job)return;
    const mode=flow(),quiet=mode==='final';
    const draft=a.preview||{},work=a.work||{},notes=quiet?[]:publicNotes(a);
    const status=['connecting','prepared','submitted','accepted','thinking','answer','receiving','compatibility','streaming'].includes(a.phase);
    const line=quiet?'运行中':status&&work.text?work.text:phases[a.phase]||'正在处理';
    if($('#centerPhase'))$('#centerPhase').textContent=line;
    const blank=$('#empty:not([hidden]) .waiting h2');
    if(blank&&inFlight()?.op!=='plan'&&a.work)blank.textContent=line;
    const box=$('#activity');if(!box)return;
    if(!box.querySelector('.chat-meta')){
      box.innerHTML='<div class="chat-meta">'+brand(inFlight()?.op==='build'?'SimpleCAD':displayModel(inFlight()?.model||info?.model))+
       '</div><div id="workStory" class="work-story" aria-live="polite" aria-atomic="false" aria-relevant="additions"></div>'+
       '<div id="draftStrip"></div><div id="connecting"></div><div class="live-status"><span class="spin"></span><span id="phase" aria-live="polite"></span><time id="elapsed"></time></div>'+
       '<div class="process" id="runInfo"><details><summary>'+icon('clock')+'查看过程</summary><div id="runSteps"></div></details>'+
       (inFlight()?.context?btn('turnContext',icon('layers')+'本轮上下文','link',key(inFlight().id)):'')+'</div>'
    }
    if($('#phase').textContent!==line)$('#phase').textContent=line;
    $('#connecting').textContent=channel?.retry?'正在重新连接进度，不会重复发送需求。':'';
    const last=notes.at(-1);
    appendStory($('#workStory'),notes);
    $('#runInfo').hidden=quiet;
    if(!quiet){
      const steps=detailBody({...a,context:inFlight()?.context},true);
      const stamp=a.steps.at(-1)?.seconds+'-'+a.steps.at(-1)?.phase+'-'+(last?.seq||0);
       if($('#runSteps').dataset.step!==stamp){$('#runSteps').innerHTML=steps;$('#runSteps').dataset.step=stamp}
    }
    const counts=[['parameters','个参数'],['features','个特征'],['questions','个问题'],['probes','项核对建议']].filter(([k])=>draft[k]>0).map(([k,t])=>draft[k]+' '+t);
    const show=mode==='full'&&status&&(draft.summary||draft.title||counts.length);
    const strip=$('#draftStrip'),draftKey=show?JSON.stringify(draft):'';
    if(strip.dataset.key!==draftKey){
      strip.dataset.key=draftKey;
      strip.innerHTML=show?'<div class="live-draft"><small>回复草稿 · 还未核对</small>'+
        (draft.title?'<b>'+E(draft.title)+'</b>':'')+(draft.summary?'<div class="reply-body">'+E(draft.summary)+'</div>':'')+
        (counts.length?'<small>'+counts.join(' · ')+'</small>':'')+'</div>':''
    }
    counter();if(auto)newer()
 }
 function signal(item,data){
    if(item!==channel||!working()||state.job!==item.job||item.id!==state.id||data.job!==item.job||data.seq<item.seq)return;
    item.seq=data.seq;item.retry=false;state.activity=data;
    if(!queuedFrame)queuedFrame=requestAnimationFrame(()=>{queuedFrame=0;paint()})
 }
 async function follow(item){
    const {id,job}=item,valid=()=>item===channel&&state?.id===id&&job===state?.job&&working();
    while(valid()){
       let reader;
       try{
         const response=await fetch('/studio/live',{method:'POST',signal:item.abort.signal,headers:{'Content-Type':'application/json','X-Workspace':'sca'},
             body:JSON.stringify({id,job,after:item.seq})});
         if(!response.ok||!response.body)throw Error('进度连接中断');
         reader=response.body.getReader();
         const decoder=new TextDecoder();let buffer='';
         read:while(valid()){
           const packet=await reader.read();if(packet.done)break;
           buffer+=decoder.decode(packet.value,{stream:true});
           let end;
           while((end=buffer.indexOf('\n'))>=0){
              const raw=buffer.slice(0,end);buffer=buffer.slice(end+1);if(!raw)continue;
              const data=JSON.parse(raw);if(data.done)break read;
              signal(item,data)
           }
         }
       }catch{item.retry=true}
       finally{if(reader)reader.cancel().catch(()=>{})}
       if(!valid())return;
       try{
          const s=await api('get',{id});if(!valid())return;
          if(!actions[s.stage]||s.job!==job){
                           if(s.job!==job&&actions[s.stage]){
                 const focused=document.activeElement?.id==='message',pos=$('#message')?.selectionStart;
                 display(s,tab==='talk'&&!auto);
                 if(focused&&$('#message')){$('#message').focus({preventScroll:true});$('#message').setSelectionRange(pos,pos)}
                 return
              }
             const reading=tab==='talk'&&!auto;
             if(!reading)tab=s.stage==='preview'&&!s.error&&tab!=='talk'?'check':'talk';
             const was=document.activeElement?.id==='message',pos=$('#message')?.selectionStart;
             display(s,reading);
             if(was&&$('#message')){$('#message').focus({preventScroll:true});$('#message').setSelectionRange(pos,pos)}
             return
          }
          if(s.activity)signal(item,s.activity)
       }catch{}
       if(!valid())return;
       item.retry=true;paint();await new Promise(resolve=>setTimeout(resolve,1200))
    }
 }
 function disconnect(){
    if(channel){channel.abort.abort();channel=null}clearInterval(clock);clock=null
 }
 function connect(){
   if(working()&&channel&&channel.job===state.job&&channel.id===state.id)return paint();
   disconnect();if(!working())return;
   channel={id:state.id,job:state.job,seq:state.activity?.seq??-1,abort:new AbortController(),retry:false};
   clock=setInterval(counter,500);paint();follow(channel)
 }
 function afterSide(keep,y){
    $('#jumpNewest').hidden=true;
    $('#flowLabel').textContent=views[flow()][0];
    grow();if(tab!=='talk'){$body.scrollTop=keep?y:0;return}
    if(working())paint();
    if(keep){$body.scrollTop=y;moved()}
    else if($('.ask')){$body.scrollTop=Math.max(0,$body.scrollTop+$('.ask').getBoundingClientRect().top-$body.getBoundingClientRect().top-16);moved()}
    else newer()
 }
 function seek(hit,word){
    if(!hit?.round||(!word&&hit.field!=='entry'))return;
    const at=rows().findIndex(r=>r.id===hit.round);
    if(at<0)return;
    if(tab!=='talk')switchTab('talk');
    if(tab!=='talk')return;
    if(rows().length-at>visible){visible=rows().length-at;side(true)}
    for(const el of $$('#messageLog mark.thread-match')){
      const parent=el.parentNode;el.replaceWith(el.textContent);parent.normalize()
    }
    const article=$$('#messageLog [data-round]').find(node=>node.dataset.round===hit.round);
    if(article&&hit.field==='entry'){
       $body.scrollTop+=article.getBoundingClientRect().top-$body.getBoundingClientRect().top-20;
       article.animate([{background:'#edf1ff'},{background:'transparent'}],{duration:1300});
       moved();return
    }
    const target=hit.field==='notes'?[...(article?.querySelectorAll('.work-story p')||[])].find(p=>p.textContent.toLowerCase().includes(word)):
        article?.querySelector(hit.field==='request'?'.bubble':'.reply-body');
    if(!target)return;
    const text=target.textContent,pos=text.toLowerCase().indexOf(word);
    if(pos<0||target.childElementCount)return;
    const mark=document.createElement('mark');mark.className='thread-match';
    mark.textContent=text.slice(pos,pos+word.length);
    target.replaceChildren(text.slice(0,pos),mark,text.slice(pos+word.length));
    $body.scrollTop+=mark.getBoundingClientRect().top-$body.getBoundingClientRect().top-44;
    moved()
 }
 function lookedUp(rows){
    if(!rows?.length)return '';
    const names={tap:'攻丝底孔',clearance:'螺钉过孔',bearing:'轴承',washer:'垫圈',socket_head:'内六角圆柱头',countersunk:'沉头螺钉',hex_nut:'六角螺母'};
    const cols={Normal:'普通',Close:'小间隙',Loose:'大间隙',Hard:'硬材料',Soft:'软材料','SKT:d':'内径','SKT:D':'外径','SKT:B':'宽度'};
    return '<details><summary>查过的规格 · '+rows.length+'</summary>'+rows.map(x=>{
      const values=Object.entries(x.mm||{}).map(([k,v])=>(cols[k]||k)+' '+v+' mm').join('、');
      return '<div class="sub"><b>'+E(x.key+' '+(names[x.role]||'用途待确认'))+'</b><p>'+E(values||x.reason)+'</p>'+
          (x.file?'<small>'+E(x.version+' · '+x.file.split('/').at(-1)+' 第 '+x.line+' 行')+'</small>':'')+'</div>'
    }).join('')+'<small>表值供参考，实际选择以你的要求和图纸为准。</small></details>'
 }
 function contextInfo(c,refs,stored){
    const controls=c.controls||{};
    const numbers=[['locks','锁定'],['targets','核对'],['limits','范围'],['walls','孔壁']].filter(([k])=>controls[k]).map(([k,v])=>v+' '+controls[k]+' 项');
    const baseline=[c.version?'已保存 '+version(c.version):'',c.candidate?'当前候选':'',c.measured?'几何实测':'',c.face?'面 '+c.face+' · '+c.scope:''].filter(Boolean);
    const link=id=>id?btn('lookSource','查看来源 '+icon('corner'),'link',key(id)):'';
    const history=c.excerpts||[];
    return '<div class="ctx"><h3>本轮建模依据</h3><p>'+E(baseline.join('、')||'新建项目，尚未提供实体')+'</p>'+
       (c.chosen_direction?'<h3>采用的构思 · '+E(c.chosen_direction.title)+'</h3><p>'+E(c.chosen_direction.proposal)+'</p>':'')+
       (c.on_canvas?'<h3>画布上的选择与试调</h3>'+list([c.on_canvas.part?.label?'当前部件 · '+c.on_canvas.part.label:'',c.on_canvas.focus?.label,...(c.on_canvas.changes||[]).map(x=>x.label+'　'+x.before+' → '+x.value+' '+x.unit),c.on_canvas.preview_target?'已选预览部位，位置仅供参考':''].filter(Boolean))+(c.on_canvas.changes?.length?'<p>发送时会带上手调值，保存后才会创建版本。</p>':''):'')+
       (numbers.length?'<small>'+E(numbers.join(' · '))+'</small>':'')+
       (c.feedback?'<details><summary>上次未通过的反馈</summary><p>'+E(c.feedback)+'</p></details>':'')+
       (c.plan||c.methods?.length?'<p>方法　'+E([...(c.methods||[]),c.plan?'先比较两种结构':''].filter(Boolean).join('、'))+'</p>':'')+
       lookedUp(c.lookups)+'<h3>本轮资料</h3>'+(refs||'<p>没有附件</p>')+
       '<p>图片发送图像，PDF 与 DOCX 发送提取的文字，STEP 只发送本机测量摘要。过往原图不会自动重发。</p>'+
       '<h3>长期决定 · '+c.decisions.length+'</h3>'+
       (c.decisions.map(x=>'<div class="sub"><b>'+E(x.label)+'</b><p>'+E(x.text)+'</p>'+link(x.source)+'</div>').join('')||'<p>可从“资料与决定”添加需要持续保留的要求。</p>')+
       '<h3>历史参考</h3>'+
       (stored?'<p>'+(c.include_history?'已带入最近 '+c.recent+' 条记录、'+history.length+' 条相关摘录':'这一轮没有检索旧对话')+'</p>':
       '<label class="choice"><input id="includeHistory" type="checkbox" '+(level()?'checked':'')+'><span>本次使用近期记录和相关摘录</span></label>'+
       '<p>当前匹配 '+c.recent+' 条近期记录、'+history.length+' 条摘录。关闭后仍保留现有设计、决定、保护条件和检查反馈。只对下一次提交生效。</p>')+
       history.map(o=>'<details><summary>'+E((o.version?version(o.version):'本轮前文')+' · '+(o.source||'用户输入'))+'</summary>'+source(o.excerpt)+link(o.attachment)+'</details>').join('')+
       '<div class="ctx-bottom">'+(!stored&&!working()?btn('knowledge','管理资料与决定','link'):'')+btn('close','完成','primary')+'</div></div>'
 }
 async function context(id){
    const mark=++chooser,pid=state.id,old=byId(id);
    const original=old?.context,settings=workshop.settings();
    let c=original||await api('context',{id:pid,text:outgoing(),inspiration:surface.inspiration(),surface:surface.context(),history:level()});
    if(pid!==state.id||mark!==chooser)return;
    if(!original)c={...c,methods:[...new Set([...settings.methods.map(x=>methodNames[x]||x),...(c.methods||[])])],plan:settings.plan,face:sel?.id,scope};
    const refs=original?docHub.attachmentCards(old.sources):docHub.items().map((f,i)=>docHub.chip('inspect',f.name,'本轮附件',ix(i),true)).join('');
    modal(original?'本轮使用的上下文':working()?'下一条消息的上下文':'发送前检查上下文',contextInfo(c,refs,!!original));
    overlay.classList.add('roomy')
 }
 function flowSettings(){
    modal('回复与进度显示','<p>可以随时切换。显示偏好保存在本机，运行中的任务会继续。</p>'+
     Object.entries(views).map(([k,[t,b]])=>btn('setFlow','<span><b>'+E(t)+'</b><small>'+E(b)+'</small></span>'+(flow()===k?icon('verify'):''),'block flow-choice '+(flow()===k?'active':''),key(k))).join('')+
     '<p>草稿只摘取公开提案的标题、摘要和计数。未收到完整提案前不会执行其中的步骤。停止会结束当前请求，不会自动重发。</p>')
 }
 function fill(text){
    if(omitted.size)return notify('先处理当前未应用的修改。');
    typing=text;draftText();document.body.classList.remove('see-work');
    if(tab!=='talk')switchTab('talk');
    const t=$('#message');if(!t)return;t.value=typing;grow();t.focus();t.setSelectionRange(typing.length,typing.length)
 }
 function setSplit(width){
    const val=Math.min(Math.max(340,width),Math.max(355,Math.min($('main').clientWidth*.54,760)));
    document.documentElement.style.setProperty('--thread',Math.round(val)+'px');
    $('#divider').setAttribute('aria-valuenow',String(Math.round(val)))
 }
 function resize(){
    const saved=Number(localStorage.getItem('sca-15-right-width'));if(saved&&innerWidth>850)setSplit(saved);
    if(innerWidth>850)document.body.classList.remove('see-work');else document.body.classList.remove('chat-focus')
 }
 function answerTextFor(r){
    return (responses.get(r?.id)||[]).map((v,i)=>v?.trim()?'问题 '+(i+1)+'　'+r.questions[i]+'\n我的回答　'+v.trim():'').filter(Boolean).join('\n')
 }
 function outgoing(){
    const ask=$('.ask')?.dataset.ask;
    const note=ask?answerTextFor(byId(ask)):'';
    return note&&!typing.includes(note)?[typing.trim(),note].filter(Boolean).join('\n'):typing.trim()
 }
 function answerInput(i,v){
    const id=$('.ask')?.dataset.ask;if(!id)return;
    const a=responses.get(id)||[];a[i]=v;responses.set(id,a);
    const options=byId(id).clarifications?.[i]?.choices||[];
    const effect=$('#effect'+i);if(effect)effect.textContent=byId(id).clarifications?.[i]?.effects?.[options.indexOf(v)]||'';
    $$('.ask [data-choice][data-idx="'+i+'"]').forEach(b=>{const on=options[+b.dataset.choice]===v;b.classList.toggle('active',on);b.setAttribute('aria-pressed',String(on))})
 }
 function setup(){
    const div=$('#divider');let pressed=null;
    div.addEventListener('pointerdown',ev=>{if(ev.button!==0)return;pressed=ev.pointerId;div.setPointerCapture(pressed);document.body.classList.add('sizing');ev.preventDefault()});
    div.addEventListener('pointermove',ev=>{if(ev.pointerId===pressed)setSplit(innerWidth-ev.clientX)});
    div.addEventListener('lostpointercapture',()=>{pressed=null;document.body.classList.remove('sizing');localStorage.setItem('sca-15-right-width',div.getAttribute('aria-valuenow'))});
    div.addEventListener('keydown',e=>{if(!['ArrowLeft','ArrowRight'].includes(e.key))return;e.preventDefault();setSplit(innerWidth-div.offsetLeft+(e.key==='ArrowLeft'?18:-18));localStorage.setItem('sca-15-right-width',div.getAttribute('aria-valuenow'))});
    div.addEventListener('dblclick',()=>{localStorage.removeItem('sca-15-right-width');document.documentElement.style.removeProperty('--thread')});
    addEventListener('resize',resize);resize();
    const jump=new ResizeObserver(()=>$('#thread').style.setProperty('--jump',($('#foot').offsetHeight+$('#engine').offsetHeight+9)+'px'));
    jump.observe($('#foot'));jump.observe($('#engine'));
    $body.addEventListener('scroll',moved,{passive:true});
    document.addEventListener('change',ev=>{
       if(ev.target.id==='includeHistory'){
         props.set(state.id,ev.target.checked);bottom();
         context().catch(e=>notify(e.message))
       }
    });
    document.addEventListener('input',ev=>{
       const t=ev.target;
       if(t.id==='message')grow();
       if(t.dataset.answer!=null)answerInput(+t.dataset.answer,t.value);
    });
    document.addEventListener('keydown',e=>{if(e.key==='Escape'&&overlay.hidden)document.body.classList.remove('see-work','chat-focus')})
 }
 const commands=new Set('flowSettings setFlow currentContext turnContext newest older layout option fillAnswer copyAnswer retype'.split(' '));
 async function run(a,k,index,b){
    const r=byId(k),n=+index;
    switch(a){
      case 'flowSettings':return flowSettings();
      case 'setFlow':if(views[k])localStorage.setItem('sca-flow',k);$('#flowLabel').textContent=views[flow()][0];closeDialog();paint();return;
      case 'currentContext':return context();
      case 'turnContext':return context(k);
      case 'newest':return newer();
      case 'older':{
          const y=$body.scrollHeight-$body.scrollTop;visible+=36;side(true);$body.scrollTop=$body.scrollHeight-y;moved();return
      }
      case 'layout':document.body.classList.toggle(innerWidth<=850?'see-work':'chat-focus');return;
      case 'option':{
          const choice=byId($('.ask').dataset.ask).clarifications[n].choices[+b.dataset.choice];
          const value=$('#response'+n).value===choice?'':choice;$('#response'+n).value=value;answerInput(n,value);return
      }
      case 'fillAnswer':{
         if(!answerTextFor(r))return notify('请选择或填写至少一项。');
         const next=outgoing();responses.delete(k);
         for(const input of $$('.ask [data-answer]'))input.value='';
         for(const item of $$('.ask [data-choice]'))item.classList.remove('active');
         return fill(next)
      }
      case 'copyAnswer':{
         const notes=publicNotes(r).map(n=>n.text),answer=answerText(r);
         const text=[r.title,...notes,answer!==notes.at(-1)?answer:'',...(r.questions||[])].filter(Boolean).join('\n\n');
         try{await navigator.clipboard.writeText(text);notify('已复制回复。')}
         catch{modal('复制回复',source(text))}return
      }
      case 'retype':{
         if(omitted.size||pendingImport)return notify('先完成当前修改或附件读取。');
         if(typing.trim()||docHub.count())return notify('输入区已有内容，先保存或清空再引用。');
         if(!working())requestMode=r.mode||'revise';
         try{for(const f of r.sources||[])docHub.reuse(f.id)}catch(e){docHub.clear();throw e}
         bottom();docHub.drawAttachments();fill(r.request||'');
         if(r.context?.face)notify('请在当前模型上重新选择要修改的面。');return
      }
    }
 }
 function switchProject(){disconnect();chooser++;visible=36;auto=true;document.body.classList.remove('see-work')}
 return {run,has:a=>commands.has(a),seek,outgoing,origin,level,setup,empty,afterSide,afterSend,composer,talk,connect,switchProject,grow,fill,currentCard}
})();
