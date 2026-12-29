'use strict';
const workshop=(()=>{
 let methodKeys=[],plan=false,tools=null,targets=[],editing=null,matrix=null,oldPoint=null,noteId=null;
 const fallback={repeat:'重复结构与例外',path:'动作全程避让',interface:'配合面与间隙',drawing:'图纸和尺寸表'};
 const methods=()=>tools?.methods||{};
 const methodName=k=>methods()[k]?.label||fallback[k]||k;
 const note=(value,kind='')=>'<div class="panel '+kind+'">'+value+'</div>';
 const keyAttr=k=>'data-key="'+E(k)+'"';
 const indexAttr=i=>'data-idx="'+i+'"';
 const one=(name,text,action)=>'<div class="sub"><div class="line"><b>'+E(name)+'</b>'+action+'</div><div class="text">'+E(text)+'</div></div>';
 const field=(title,id,value='',extra='')=>'<label class="entry"><span>'+E(title)+'</span><input id="'+id+'" value="'+E(value)+'" '+extra+'></label>';
 const pick=(id,items,selected)=>'<select id="'+id+'">'+items.map(([v,t])=>'<option value="'+E(v)+'" '+(v===selected?'selected':'')+'>'+E(t)+'</option>').join('')+'</select>';
 const actRow=(...x)=>'<div class="wk-buttons">'+x.join('')+'</div>';
 function roomy(title,contents){modal(title,contents);overlay.classList.add('roomy')}
 function resetMethods(){methodKeys=[];plan=false}
 function methodButton(){
   return btn('methods','方法'+(plan||methodKeys.length?' · '+(methodKeys.length+Number(plan)):''),plan||methodKeys.length?'active':'','title="选用经验或比较两种结构"')
 }
 function settings(){return {methods:methodKeys.slice(),plan}}
 function methodDialog(){
   roomy('本次建模方法','<p>默认直接生成。手动勾选的经验只用于下一次提案，同一次请求里完成，不额外调用模型。</p>'+
     '<label class="choice method"><input id="planFlag" type="checkbox" '+(plan?'checked':'')+'><span><b>先比较两种结构</b><br>说明各自取舍，再选择一种建模。</span></label>'+
     '<h3>按需参考</h3>'+Object.entries(methods()).map(([key,m])=>
      '<label class="choice method"><input type="checkbox" data-method="'+key+'" '+(methodKeys.includes(key)?'checked':'')+'><span><b>'+E(m.label)+'</b><br>'+E(m.body)+'</span></label>').join('')+
     '<details><summary>实际可用操作 · '+tools.operations.length+' 个 · SCA '+E(tools.sdk)+'</summary>'+source(tools.operations.join('\n'))+'</details>'+
     actRow(btn('defaultMethods','恢复默认','link'),btn('setMethods','使用所选方法','primary')))
 }
 function pins(){
   const items=state.active_decisions||[];
   return items.length?'<details class="pin-summary" open><summary>项目长期决定 · '+items.length+'</summary>'+items.map(p=>'<div class="text"><b>'+E(p.label)+'</b>　'+E(p.text)+'</div>').join('')+btn('knowledge','管理决定与资料','link')+'</details>':''
 }
 function context(a){
   const d=a.design,trace=a.trace;
   const branches=(d.strategies||[]).map(item=>one(item.name,item.tradeoff,item.chosen?'<span class="pill">本次采用</span>':'')).join('');
   const updates=(d.updates||[]).map((s,i)=>{
     const prior=state.active_decisions.find(n=>n.id===s.id);
     return !prior||!state.draft||trial()||prior.text===s.text||!trace?.basis?.includes(prior.event)?'':one('拟更新 · '+prior.label,(s.text||'撤回原决定')+'\n'+s.reason,
       btn('updateNote','核对改口','outline',indexAttr(i)));
   }).join('');
   const traceHtml=trace?.model_context?'<details><summary>本轮引用</summary><p>长期决定 '+trace.basis.length+' 条 · 历史片段 '+trace.excerpt_refs.length+' 处</p>'+
    (trace.planned?'<p>已要求比较两种结构</p>':'')+(trace.skills||[]).map(s=>'<p>选用经验 · '+E(s.label)+'</p>').join('')+
    trace.excerpt_refs.map(r=>'<p>'+E((r.version?version(r.version):'本轮')+' · '+(r.source||'需求原文')+' · 第 '+(r.offset+1)+' 字起')+'</p>').join('')+'</details>':'';
   return pins()+updates+(branches?'<details open><summary>结构与取舍</summary>'+branches+'</details>':'')+traceHtml
 }
 function knowledge(){
    const decisions=(state.active_decisions||[]).map(x=>one(x.label,x.text+(x.binding?'\n关联 · '+x.binding.label+' ('+x.binding.subject+')':'')+(x.datum?'\n基准或摘录 · '+x.datum:'')+(x.source_info?'\n依据 · '+x.source_info.name+' · '+x.source_info.sha.slice(0,8):''),btn('editDecision','修改','link',keyAttr(x.id)))).join('');
    const refs=(state.sources||[]).map(r=>one(r.name,(r.version?version(r.version):r.status==='reference'?'留存附件':'本轮')+' · '+(r.status==='stopped'?'已停止 · ':'')+r.sha.slice(0,10)+' · '+Math.ceil(r.size/1024)+' KB',btn('lookSource','查看与引用','link',keyAttr(r.id)))).join('');
    const log=(state.decisions||[]).slice().reverse().map(o=>'<p>'+E(o.at.replace('T',' ')+' · '+(o.kind==='remove'?'撤回':o.previous?'更新':'保留')+' · '+o.label+'　'+o.text)+'</p>').join('');
    roomy('资料与决定','<div class="line"><h3>项目长期决定</h3>'+btn('addDecision','新增决定','outline')+'</div><p>只有你明确保留的条目会长期沿用。修改仅影响以后的提案，不会改动已经保存的几何。</p>'+
    (decisions||'<div class="blank-line">还没有长期决定。也可以在需求旁点“保留”。</div>')+
    (log?'<details><summary>查看改口记录</summary>'+log+'</details>':'')+
    '<h3>本项目的资料版本</h3><p>文本会按需摘取关联段落。旧图需再次选用才发送给模型。</p>'+
    (refs||'<div class="blank-line">新版提交的附件会在这里保留可引用的版本。</div>')+
    '<h3>本地试用</h3><p>新开一份设计体验参数联动与核对，不调用模型。</p>'+
    actRow(btn('sampleList','选择本地样件','outline')))
 }
 function editDecision(item,text,removing=false,ref='',datum='',seed={}){
   noteId=item?.id||null;
   const refs=[['','不关联附件'],...(state.sources||[]).map(s=>[s.id,s.name+' · '+s.sha.slice(0,8)])];
   const d=active()?.design;
   const choices=[['','适用于整个设计'],
      ...['x','y','z'].map(k=>['metric/'+k,'整件 '+k.toUpperCase()+' 尺寸 · STEP 外形']),
      ...(d?.parameters||[]).map(k=>['parameter/'+k.id,'参数 · '+k.label+' ('+k.id+')']),
      ...(d?.features||[]).map(f=>['feature/'+f.id,'特征 · '+f.label+' ('+f.id+')'])];
   if(item?.binding&&!choices.some(c=>c[0]===item.binding.key))choices.push([item.binding.key,'原关联 · '+item.binding.label+'（当前版缺失）']);
   modal(item?'编辑长期决定':'新增长期决定',
    (removing?note('本轮建议撤回这一条。确认后将不再作为当前决定发送。','warning'):'')+
    field('对应的部位或属性','decisionKey',item?.label||seed.label||'','maxlength="55" placeholder="安装孔的定位基准"')+
    '<label class="entry"><span>关联对象</span>'+pick('bindRef',choices,item?.binding?.key||seed.key||'')+'</label>'+
    '<label class="entry"><span>要持续保留的要求</span><textarea id="decisionText" rows="2" maxlength="550" placeholder="选好对象后可写“不超过 40 mm”。指定数值时文字可留空。">'+E(text??item?.text??'')+'</textarea></label>'+
    '<div class="condition-line">'+pick('conditionMode',[['auto','从原话识别'],['le','上限 ≤'],['ge','下限 ≥'],['eq','等于 ='],['note','只保留文字'],['unverified','必须核实，暂无法测量']],seed.op||item?.condition?.op||'auto')+
    '<input type="number" step="any" id="boundValue" aria-label="限制数值" value="'+E(seed.value??item?.condition?.value??'')+'"><span id="boundUnit"></span></div>'+
    '<p id="boundSummary" aria-live="polite"></p><details '+(ref||datum||item?.source||item?.datum?'open':'')+'><summary>来源与定位（选填）</summary><label class="entry"><span>来源</span>'+pick('sourceRef',refs,item?.source||ref)+'</label>'+
    field('图纸位置、定位基准或原句（选填）','datumRef',datum||item?.datum||'','maxlength="180" placeholder="如 B 视图，距安装面 12 mm"')+
    '</details><p>修改数值条件后，当前候选要按新要求重新核对，已保存的版本保持原样。</p>'+
    actRow(btn('knowledge','返回','link'),item?btn('revoke','撤回决定','outline danger'):'',btn('note','保存决定','primary')))
    tuner.decisionForm(item,seed)
 }
 function design(a){
    return actRow(btn('table','设计表','outline'),btn('targets','核对条件 · '+(a.rules?.targets?.length||0),'outline'))+
      (a.graph?.unused?.length?note('<b>有参数未关联到最终实体</b><p>'+E(a.graph.unused.join('、'))+'</p>','warning'):'')
 }
 function usedBy(a,k){
    const count=a.graph?.uses?.[k]?.length;
    return count===undefined?'':btn('dependencies',count?'影响 '+count+' 步':'未关联','link bound dependency',keyAttr(k))
 }
 function dependency(k){
    const a=active(),p=a.design.parameters.find(p=>p.id===k),ids=a.graph.uses[k];
    const relevant=[...(a.rules?.targets||[]),...(a.design.probes||[])].filter(v=>v.values?.some(x=>x.match(/[A-Za-z][A-Za-z0-9_]*/g)?.includes(k)));
    modal(p.label+' · '+k,'<p>这里列出公式直接使用这个参数或依赖前一步结果的特征。</p>'+
     (a.design.features.filter(f=>ids.includes(f.id)).map(f=>'<h3>'+E(f.label)+'</h3>'+source(f.id+' = '+f.expr)).join('')||'<p>该参数没有进入最终构造。</p>')+
      '<h3>相关核对项</h3>'+list([...new Set(relevant.map(r=>r.label))]))
 }
 function borrowButton(v){
   return v.number===last().number?'':btn('borrow','借用一个值','link',indexAttr(v.number)+(state.draft||working()||changed()?' disabled':''))
 }
 function borrow(n){
   const old=state.history[n-1];oldPoint=old;
   const current=last();
   const fields=old.design.parameters.map(p=>[p,current.design.parameters.find(x=>x.id===p.id&&x.unit===p.unit)])
     .filter(([p,x])=>x&&x.value!==p.value).map(([p,x])=>[p.id,p.label+' ('+p.id+')　'+fmt(x.value)+' → '+fmt(p.value)+' '+p.unit]);
   modal('借用 '+version(n)+' 的一个值','<p>沿用 '+version(current.number)+' 的其他参数、特征和保护条件。只借用同名同单位的独立参数，先作为试调候选。</p>'+
     (fields.length?'<label class="entry">要恢复的尺寸'+pick('borrowField',fields,fields[0][0])+'</label>'+btn('useValue','试调这个数值','primary wide'):'<p>没有同名同单位且数值不同的参数。</p>'))
 }
 function failure(s){
   return '<div id="failureState">'+(roadmap.notice()||failureNote(s))+'</div>'
 }
 function failureNote(s){
   const h=s.issue,limit=s.repair_limit||2,local=(s.retries||0)<limit;
    if(['uncertain','geometry'].includes(h?.code)&&active())return note('<b>'+E(h.name)+'</b><p>'+E(s.error)+'</p>'+
      actRow(btn('params','检查试调','outline'),btn('road-fix','写好修正请求','link')),'warning');
   return note('<b>'+E(h?.name||'本轮未完成')+'</b><div class="text">'+E(s.error)+'</div>'+(h?'<p>'+E(h.hint)+'</p>':'')+
     actRow(local&&h?.retry==='export'&&active()?btn('retryLocal','重试导出','outline'):'',
            h?.code==='requirement'?btn('targets','核对条件','outline'):'',
            local&&(['kernel','runtime'].includes(h?.code)||h?.retry==='export')?btn('restartBuild','重新构建','outline'):'',
            (s.repairs||0)<limit?btn('repair','请助手修正 · 剩 '+(limit-(s.repairs||0))+' 次','link'):'<p>本轮修正已达上限。请手动调整或补充新的明确条件。</p>'),'warning')
 }
 function blocked(a){
    return !!a?.design.deferred?.some(x=>x.before_adoption)||['fail','unknown','pending'].includes(a?.report?.criteria?.required?.state)
 }
 const verdict={pass:'通过',fail:'未通过',unknown:'未核实',none:'未指定',pending:'等待建模'};
 function proofRows(q,label){
    if(!q||q.state==='none')return '';
    return '<details class="criteria-list" '+(q.state!=='pass'||q.rows.length<6?'open':'')+'><summary>'+E(label)+' · '+q.rows.length+' 项 · '+verdict[q.state]+'</summary>'+
     (Object.keys(q.options||{}).length?'<p>备选组需至少一组完整通过。已满足 '+E(q.matched.join('、')||'无')+'</p>':'')+
     q.rows.map(x=>'<div class="proof-row '+x.state+'"><div class="line"><b>'+E((x.option?'['+x.option+'] ':'')+x.label)+'</b><span>'+verdict[x.state]+'</span></div><p>'+E(x.message)+'</p></div>').join('')+'</details>'
 }
 function wallReport(a){
    const b=a.report?.bores;if(!b||(!b.runs.length&&!b.unknown.length))return '';
    const ends={open_both:'两端邻近处为空',open_at_min:'负向开口',open_at_max:'正向开口',enclosed:'两端有材料',unknown:'开口未核实'};
    const entries=b.runs.map((r,i)=>{
      const axis=axisName(r),title='轴线 '+(axis||'('+r.axis.map(fmt).join(', ')+')')+' · 过点 ('+r.point.map(fmt).join(', ')+')';
      return '<div class="sub"><b>'+E(title)+'</b><p>'+E(ends[r.ends])+'</p>'+r.segments.map((q,j)=>
        '<div class="span-info"><span>Ø'+fmt(q.diameter)+'　'+fmt(q.start)+' 至 '+fmt(q.end)+' mm</span>'+
        btn('showSegment','定位','link',keyAttr(i)+' '+indexAttr(j))+
        (axis&&r.ends!=='unknown'?btn('requireSegment','核对此段','link',keyAttr(i)+' '+indexAttr(j)):'')+'</div>').join('')+'</div>'
    }).join('');
    return '<details><summary>孔壁测量 · '+b.axes+' 条轴线 · '+b.spans+' 段完整孔壁</summary><p>数值是沿轴线投影的起止位置。同轴的两段孔壁可能属于一个台阶孔，也可能中间仍有材料。开口只采样轴端附近。</p>'+
      entries+(b.unknown.length?'<p>另有 '+b.unknown.length+' 处未归类。'+E([...new Set(b.unknown.map(x=>x.why))].join('、'))+'。</p>':'')+'</details>'
 }
 function axisName(run){
    const n=run.axis.findIndex(x=>Math.abs(x-1)<1e-7);
    return n!==-1&&run.axis.every((x,i)=>i===n||Math.abs(x)<=1e-6)?'XYZ'[n]:''
 }
 function locate(a,key,idx){
    const run=active().report.bores.runs[+key],q=run.segments[+idx];
    if(a==='showSegment'){
       if(model?.build!==active().build||!model?._faces)return notify('模型仍在载入，请稍后再定位。');
       viewer?.highlight([q.face]);sel=model._faces.find(f=>f.id===q.face)||null;scope='仅用作定位';drawPick();
       return
    }
    const axis=axisName(run),base=[...run.point];base['XYZ'.indexOf(axis)]=q.start;
    targets=structuredClone(active().rules?.targets||[]);const r={label:axis+' 向孔段 · Ø'+fmt(q.diameter)+' · ('+base.map(fmt).join(', ')+')',
      kind:'bore_span',axis,option:'',values:[...base,q.diameter,+((q.end-q.start).toFixed(7))].map(String)};
    const exists=targets.findIndex(t=>t.kind===r.kind&&t.axis===axis&&t.values.join()===r.values.join());
    if(exists!==-1)return editRule(exists);
    targets.push(r);editRule(targets.length-1)
 }
 function checks(a){
    const r=a.report,proof=r?.criteria,expected=a.rules?.targets||[],suggestions=(a.design.probes||[]).length;
    const snap=r?.execution;
    const jump=working()||a.design.questions?.length?'':actRow(btn('targets','管理核对项','outline'),btn('table','打开设计表','link'));
    if(!r)return '<p>已指定 '+expected.length+' 条核对条件，提案附 '+suggestions+' 条测量建议。建模后独立读取实体。</p>'+jump;
    if(!proof)return note('<b>旧版 STEP 基础检查</b><p>已有尺寸和文件记录。重新建模后可以查看新增的实体比对。</p>')+jump;
    const status=proof.required.state;
    return note('<b>'+(r.pair?.ok?'设计包与 STEP 一致':'需要重新核验')+'</b><p>1 个有效实体 · '+Object.keys(r.expected).length+' 个基础目标 · 双向材料差 '+fmt(r.pair.removed_mm3)+' / '+fmt(r.pair.added_mm3)+' mm³</p>','green')+
     '<h3>按要求核对</h3>'+(status==='none'?'<p>暂未指定强制条件。可从建议中选入，也可以自行定义。</p>':'')+
     proofRows(proof.required,'已指定条件')+proofRows(proof.suggested,'建议测量')+
     (proof.suggested.state!=='none'?'<p>建议来自提案，加入已指定条件后才会阻止不符的候选保存。</p>':'')+
     wallReport(a)+jump+'<p>没有测量的功能、手感和强度仍需另行判断。</p>'+
     (snap?'<details><summary>本次执行 · '+fmt(snap.elapsed)+' 秒</summary><p>'+({none:'本次重新构建。',package:'复用已核实的设计包，重新导出。',step:'复用同一源码的 STEP，按当前条件重新核验。'}[snap.reused]||'')+'</p>'+
     Object.entries(snap.stages).map(([k,v])=>'<div class="diff"><span>'+E(({building:'建模',exporting:'导出',checking:'回读与核验'})[k]||k)+'</span><b>'+fmt(v)+' 秒</b></div>').join('')+'<p>总用时含进程准备，不含排队和模型等待。</p></details>':'')
 }
 function desc(r){
   const kind=tools.kinds[r.kind]?.[0]||r.kind;
   return (r.option?'备选 '+r.option+' · ':'')+kind+(/cylinder|ring|bore_span/.test(r.kind)?' '+r.axis:'')+' · '+(r.values||[]).join('，')
 }
 function showTargets(){
   const rows=active().design.probes||[],pending=rows.map((r,i)=>[r,i]).filter(([r])=>!targets.some(t=>t.label===r.label&&desc(t)===desc(r)));
   roomy('当前版的核对条件','<p>指定后会随下一版保留，不通过的候选不能保存。清单外的测量建议只供参考。</p>'+
    '<div class="line"><h3>已指定 · '+targets.length+'</h3>'+btn('addTarget','新增条件','outline')+'</div>'+
    (targets.map((r,i)=>one(r.label,desc(r),actRow(btn('editRule','编辑','link',indexAttr(i)),btn('removeRule','移除','link danger',indexAttr(i))))).join('')||'<p>可自行输入参数关系、净空或需要保留的实体区域。</p>')+
    (pending.length?'<div class="line"><h3>可选的提案建议</h3>'+btn('allRules','全部加入','link')+'</div>'+pending.map(([r,i])=>one(r.label,desc(r),btn('useRule','加入','outline',indexAttr(i)))).join(''):'')+
    '<p>修改清单后需再核验一次。几何未变时可以复用构建结果。</p>'+
    actRow(btn('close','取消','link'),btn('commitRules','应用核对条件','primary')))
 }
 function inputRules(kind,rule=null){
    const fields=tools.kinds[kind][1];
    $('#ruleAxisRow').hidden=!/cylinder|ring|bore_span/.test(kind);
    $('#ruleFields').innerHTML=fields.map((f,i)=>field(f,'rule'+i,rule?.values?.[i]??'','maxlength="220"')).join('');
    const explain=/box/.test(kind)?'输入世界坐标的两个对角点。':/arc/.test(kind)?'从正 X 向正 Y 旋转，沿 Z 向上，包含圆形端部。':kind==='bore_span'?'从底心沿选中轴的正向核对整段内壁的位置、直径和起止面。保留数值会固定尺寸，允许联动时请改填公式。':/cylinder|ring/.test(kind)?'从给出的底心沿选中轴的正方向延伸。':'算术公式可以直接引用参数名，例如 width - pitch。';
    $('#ruleHelp').textContent=explain+' 几何单位 mm，角度用度。';
 }
 function editRule(idx=null){
    editing=idx;const r=idx===null?null:targets[idx],kind=tools.kinds[r?.kind]?r.kind:'ge';
    roomy(idx===null?'新增核对条件':'编辑核对条件',
      field('条件名称','ruleTitle',r?.label||'','placeholder="如：隔筋至少 4 mm" maxlength="120"')+
      '<div class="wk-grid"><label class="entry"><span>核对方式</span>'+pick('ruleKind',Object.entries(tools.kinds).map(([k,v])=>[k,v[0]]),kind)+'</label>'+
      '<label class="entry" id="ruleAxisRow"><span>轴线</span>'+pick('ruleAxis',['X','Y','Z'].map(v=>[v,v]),r?.axis||'Z')+'</label></div>'+
      '<p id="ruleHelp"></p><div id="ruleFields" class="wk-grid"></div>'+
      '<div class="symbols">'+active().design.parameters.map(p=>'<span>'+E(p.label)+' · <b>'+E(p.id)+'</b> = '+fmt(p.value)+'</span>').join('')+'</div>'+
      field('备选组名称（选填）','ruleOption',r?.option||'','maxlength="32" placeholder="留空表示所有方案都需满足"')+
      '<p>同名组内的条件要全部成立，不同组之间选一整组。普通单一方案保持留空。</p>'+
      actRow(btn('returnToRules','返回清单','link'),btn('writeRule','加入清单','primary')));
    inputRules(kind,r);$('#ruleKind').onchange=e=>inputRules(e.target.value)
 }
 function writeRule(){
    const one={label:$('#ruleTitle').value.trim(),kind:$('#ruleKind').value,axis:$('#ruleAxis').value,option:$('#ruleOption').value.trim(),values:$$('#ruleFields input').map(t=>t.value.trim())};
    if(!one.label||one.values.some(v=>!v))return notify('请填写名称和所有数值或公式。');
    if(editing===null)targets.push(one);else targets[editing]=one;
    showTargets()
 }
 function table(){
    const d=active().design;matrix=null;
    const sample=d.parameters.slice(0,2).map(p=>p.id+'='+p.value).join(', ');
    roomy('设计表 · 多规格试算','<p>每行一个规格，格式为「规格名, 参数=值, 参数=值」。省略的尺寸沿用当前版。先检查组合和保护条件，选择一行后才实际建模。</p>'+
     '<p>同一参数有多个可选值时，用竖线分开。'+(d.parameters.length?'如 <b>'+E(d.parameters[0].id)+'='+fmt(d.parameters[0].value)+'|'+fmt(d.parameters[0].value+1)+'</b>。':'')+'各列会交叉组合，最多 48 种。</p>'+
     '<div class="symbols">'+d.parameters.map(p=>'<span>'+E(p.label)+' · <b>'+E(p.id)+'</b> = '+fmt(p.value)+'</span>').join('')+'</div>'+
     '<textarea id="sheetInput" rows="5" spellcheck="false" aria-label="规格表" placeholder="标准, '+E(sample)+'">'+E(state.table||('当前规格, '+sample))+'</textarea>'+
     actRow(btn('saveTable','保留这张表','link'),btn('testTable','试算全部规格','primary'))+
     '<div id="sheetResults" aria-live="polite"></div>');
    $('#sheetInput').oninput=()=>{matrix=null;$('#sheetResults').replaceChildren()}
 }
 async function inspectTable(){
    const input=$('#sheetInput'),src=input.value,id=state.id;
    const result=await api('matrix',{id,revision:state.revision,text:src});
    if(!input.isConnected||input.value!==src||state.id!==id)return;
    matrix=result;
    $('#sheetResults').innerHTML='<h3>可送建模 '+matrix.viable+' / '+matrix.rows.length+'</h3>'+matrix.rows.map((r,i)=>one(r.name,
      Object.entries(r.values).map(([k,v])=>k+'='+fmt(v)).join('，')+'\n'+
      (r.ok?'预计外形 '+Object.entries(r.dimensions).map(([key,v])=>key.toUpperCase()+' '+fmt(v)).join('　')+' mm\n':'')+r.note,
      r.ok?btn('useSpec','试调此行','outline',indexAttr(i)):'<span class="denied">需调整</span>')).join('')+
      '<p>仅比较表内列出的组合。试调会以当前版为基础，不自动保存。表格内容需要单独点击“保留这张表”。</p>'
 }
 function showSamples(){
    const catalog=[['fittings','四种孔型的装配板','拆开看螺杆、垫圈和螺母'],['joined','圆榫扶手椅','分开看圆榫和孔，再合起来'],['armchair','可拆扶手椅','先拔销，再取扶手'],['roller','快拆导向轮','转动轮子，拆出轮轴'],
      ['drawer','分格抽屉','拉开内盒，改变外宽'],['phone','充电支架','试调倾角和前挡'],['clip','理线扣','看收口和线径的关系'],
      ['tray','双格托','用设计表切换规格'],['seat','定位座','核对孔壁和间隙']];
    roomy('本地样件','<p>每份样件都会在本机重新建模。试用不消耗模型额度。</p><div class="sample-grid">'+catalog.map(([key,title,note])=>
      btn('newSample','<img src="sample-'+key+'.png" alt=""><span><b>'+title+'</b><small>'+note+'</small></span>','example-item',keyAttr(key))).join('')+'</div>')
 }
 const commands=new Set(('sampleList showSegment requireSegment methods defaultMethods setMethods sample newSample knowledge editDecision addDecision pin revoke note updateNote dependencies borrow useValue targets addTarget editRule removeRule useRule allRules returnToRules writeRule commitRules table saveTable testTable useSpec retryLocal restartBuild').split(' '));
 const has=a=>commands.has(a);
 async function run(a,key,idx){
    if(!state)return;
    const n=+idx,id=state.id;
    if(a==='dependencies')return dependency(key);
    if(working())return notify('当前设计正在运行，请完成或停止本轮后再操作。');
    if(omitted.size||changed()&&['useValue','useSpec','restartBuild','retryLocal'].includes(a))return notify('请先保留或还原手上的调整。');
    if(oldView&&!['knowledge','newSample'].includes(a)){oldView=false;await stage();return notify('已回到当前候选，请核对后再操作。')}
    if(!tools&&['methods','targets','requireSegment'].includes(a)){
       tools=await api('tools');if(id!==state.id||working())return
    }
    switch(a){
      case 'showSegment':
      case 'requireSegment':return locate(a,key,n);
      case 'sampleList':return showSamples();
      case 'sample':
      case 'newSample':
        if(pendingImport||docHub.count()||typing.trim())return notify('请先处理输入区中的内容，然后再打开试用件。');
        if(a==='newSample')closeDialog();
        if(a==='newSample'&&(active()||state.turns.length||state.decisions?.length))await openProject(null);
        return act('sample',{key});
      case 'methods':return methodDialog();
      case 'defaultMethods':resetMethods();methodDialog();bottom();return;
      case 'setMethods':
        methodKeys=$$('[data-method]:checked').map(v=>v.dataset.method);plan=$('#planFlag').checked;
        closeDialog();bottom();return;
      case 'knowledge':return knowledge();
      case 'addDecision':return editDecision(null,'');
      case 'editDecision':return editDecision(state.active_decisions.find(r=>r.id===key));
      case 'pin':return editDecision(null,active().design.requirements[n]);
      case 'updateNote':{
        const u=active().design.updates[n],item=state.active_decisions.find(r=>r.id===u.id);
        if(!item)return notify('这条决定已经失效。');
        return editDecision(item,u.text,!u.text)
      }
      case 'revoke':
      case 'note':{
        const removing=a==='revoke';
        const details=removing?{}:tuner.formValue();
        await act('decision',{key:noteId,label:$('#decisionKey').value,text:$('#decisionText').value,source:$('#sourceRef').value,bind:$('#bindRef').value,datum:$('#datumRef').value,remove:removing,...details});
        notify(removing?'已撤回这条决定。':'已保留，下次提案会带上这条决定。');return
      }
      case 'borrow':return borrow(n);
      case 'useValue':return act('single',{key:$('#borrowField').value,number:oldPoint.number,build:oldPoint.build});
      case 'targets':targets=structuredClone(active().rules?.targets||[]);return showTargets();
      case 'addTarget':return editRule();
      case 'editRule':return editRule(n);
      case 'writeRule':return writeRule();
      case 'returnToRules':return showTargets();
      case 'removeRule':targets.splice(n,1);return showTargets();
      case 'allRules':
      case 'useRule':
        for(const [i,r] of (active().design.probes||[]).entries()){
          if((a==='allRules'||n===i)&&!targets.some(t=>t.label===r.label&&desc(t)===desc(r)))targets.push(structuredClone(r))
        }
        return showTargets();
      case 'commitRules':return act('targets',{targets});
      case 'table':return table();
      case 'saveTable':await act('table',{text:$('#sheetInput').value});notify('已为这组特征保留设计表。');return;
      case 'testTable':return inspectTable();
      case 'useSpec':{
        const r=matrix?.rows[n];if(!r?.ok)return notify('请先重新试算这张表。');
        return act('build',{mode:'compare',values:r.values,spec:r.name})
      }
      case 'retryLocal':
      case 'restartBuild':return act('build',{mode:trial()?'compare':'revise',force:a==='restartBuild',retry:true})
    }
 }
 return {has,run,editDecision,blocked,pins,design,checks,methodButton,settings,resetMethods,context,usedBy,borrowButton,failure}
})();
