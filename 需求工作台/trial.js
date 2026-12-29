'use strict';
// Local trials never mutate the proposal. Only the ordinary build action can materialise one.
const tuner=(()=>{
 const client=crypto.randomUUID(),axis=['x','y','z'],signs={le:'≤',ge:'≥',eq:'='};
 let rev='',current='',page=0,mode='new',hypothesis=null,layer=null,difference=false,clip='',pos=.5,progress=.5;
 let base=null,now=null,lastGood=null,calc=null,view=null,hover=-1,choices=[],fault='',versionId=0,serial=0;
 let safeValues=null;
 const drawable=r=>r?.meshes?.sketch?r:null;
 function remember(r,values){
    const p=findings.raw(r,base);
    if(drawable(r)&&!['stop','unknown'].includes(p?.level)){
       lastGood=r;safeValues={...values}
    }
 }
 function problem(){
    if(!open()||!valid())return null;
    return findings.compare(now||calc,base,changed())
 }
 function recoveryHint(p){
    if(!p)return '';
    const restore=p.level==='stop'&&changed()&&safeValues!==null;
    const labels=Object.keys(edits).map(k=>get(k)).filter(Boolean).map(v=>v.label+' '+num(v.value)+' → '+num(field(v.id))+' '+v.unit);
    const why=p.prior&&!restore?'原稿也有同类问题，单独撤销这次调整可能无效。':p.level==='probe'?'这条假设不参与正式核对。':
      p.level==='review'?'请确认这是否符合意图，可以继续试建。':p.level==='unknown'?'可正式试建以核实。':p.level==='estimate'?'正等待几何试算。':'';
    const action=restore?btn('pv-safe','恢复上次可用值','link'):
       p.level==='stop'?btn('pv-explain','带到对话','link'):'';
    return '<section id="pv-conflict" class="level-'+p.level+'" role="status"><div><b>'+E(p.heading)+'</b>'+action+'</div>'+
        '<p>'+E(p.text)+'</p>'+(why?'<small>'+E(why)+'</small>':'')+(labels.length?'<small>'+E(labels.join('，'))+'</small>':'')+'</section>'
 }
 let peekDisabled=false,waitFormula=0,waitMesh=0,gest='',stamp='',preloaded=false,activeView='',requestSeed=null,formId=0,hold=false;
 const history=[],cache=new Map(),keyAttr=k=>'data-key="'+E(k)+'"',get=k=>params().find(p=>p.id===k);
 const params=()=>editableParameters(),areas=()=>state.controls?.areas||[];
 const num=v=>Number.isFinite(v)?String(Math.abs(v)<.001?+v.toPrecision(4):+v.toFixed(4)):'—';
 const inc=v=>(v>0?'+':'')+num(v);
 const field=k=>edits[k]??get(k)?.value;
 const available=()=>!!(active()?.design?.features?.length&&!active()?.design?.questions?.length&&!working()&&state.controls);
 const open=()=>tab==='design'&&available();
 const valid=()=>Object.values(edits).every(Number.isFinite);
 const locked=k=>Object.hasOwn(state.locks,k);
 const probeName=o=>o.binding?.label||ref(o.key)?.label||'待确认对象';
 const describe=o=>probeName(o)+(signs[o.op]?' '+signs[o.op]+' '+num(o.value)+' '+(o.binding?.unit??o.unit):' · 尚未核实');
 const byId=id=>(state.effective_rules?.obligations||[]).find(o=>o.id===id);
 function ref(key){
    const [kind,name]=String(key).split('/');
    if(kind==='metric'&&axis.includes(name))return {label:'整件 '+name.toUpperCase()+' 尺寸',unit:'mm',key};
    const p=kind==='parameter'&&get(name);return p?{label:p.label,unit:p.unit,key}:null
 }
 function limits(){
    const rows=state.effective_rules?.obligations||[];
    if(!rows.length)return '';
    return '<details class="pv-rules" '+(rows.some(o=>o.suggestion)?'open':'')+'><summary>已纳入核对的要求 · '+rows.length+'</summary>'+rows.map(o=>{
      const request=o.origin==='request';
      return '<div class="pv-rule"><b>'+E(describe(o))+'</b><small>'+E((request?'本版要求':'长期决定')+' · '+o.text)+'</small>'+
        (request?(o.suggestion?btn('pv-assign','明确测量对象','link',keyAttr(o.id)):btn('pv-promote','转为长期决定','link',keyAttr(o.id)))+btn('pv-release','撤回这条','link',keyAttr(o.id)):btn('editDecision','编辑决定','link',keyAttr(o.id)))+'</div>'
    }).join('')+'</details>'
 }
 function decisionForm(item,seed){
    const mode=$('#conditionMode'),binding=$('#bindRef'),value=$('#boundValue'),text=$('#decisionText');
    requestSeed=seed;let autoText=!text.value.trim()||!!seed.generated;
    const refresh=()=>{
       const code=++formId,op=mode.value,field=ref(binding.value),numeric=Object.hasOwn(signs,op);
       const msg=$('#boundSummary'),u=$('#boundUnit');
       value.hidden=!numeric;u.textContent=numeric&&field?field.unit:'';
       if(numeric){
          msg.textContent=!field?'请选择具体参数或整件尺寸。':!Number.isFinite(value.valueAsNumber)?'填入限制后，会在保存前自动核对。':
           describe({...field,op,value:value.valueAsNumber})+(field.key.startsWith('metric/')?' · 按 STEP 外形核对。':' · 按参数值核对。');
          if(autoText&&field&&Number.isFinite(value.valueAsNumber))text.value=describe({...field,op,value:value.valueAsNumber});
          return
       }
       if(op==='note'){msg.textContent='供后续设计参考，保存时不作自动判定。';return}
       if(op==='unverified'){msg.textContent='采用与保存会暂停，直到补上可核对的条件或调整这条决定。';return}
       if(!field||!text.value.trim()){msg.textContent='选定具体参数或整件尺寸后，可识别原话中的单个数值限制。';return}
       msg.textContent='正在核对原话…';
       setTimeout(async()=>{
          if(code!==formId||!msg.isConnected)return;
          try{
             const out=await api('interpret',{id:state.id,revision:state.revision,bind:binding.value,text:text.value});
             if(msg.isConnected&&code===formId)msg.textContent=out.description?'将自动核对 '+out.description+'。':
               item?.condition?'原条件已参与核对，请指定新限制或改为只保留文字。':'未识别出唯一的限制，将只保留文字。也可选上限、下限或等于。'
          }catch(e){if(msg.isConnected&&code===formId)msg.textContent=e.message}
       },180)
    };
    value.oninput=mode.onchange=refresh;
    text.oninput=()=>{autoText=!text.value.trim();if(item?.condition&&Object.hasOwn(signs,mode.value))mode.value='auto';refresh()};
    binding.onchange=()=>{const next=ref(binding.value);if(next&&!$('#decisionKey').value.trim())$('#decisionKey').value=next.label;refresh()};
    if(item?.condition&&Object.hasOwn(signs,item.condition.op)&&text.value===describe({...item.condition,binding:item.binding}))autoText=true;
    refresh()
 }
 function formValue(){
    const key=$('#bindRef').value,f=ref(key),op=$('#conditionMode').value;
    let text=$('#decisionText').value.trim(),condition=op,label=$('#decisionKey').value.trim()||f?.label||'';
    if(Object.hasOwn(signs,op)){
       if(!f)throw Error('请关联一个具体参数或整件尺寸。');
       const value=$('#boundValue').valueAsNumber;if(!Number.isFinite(value))throw Error('请填写有效数值。');
       condition={key,unit:f.unit,op,value};
       const exact=describe(condition);
       if(!text)text=exact
    }
    return {condition,label,text,replace_condition:requestSeed?.replace}
 }
 function chooseProbe(){
    const key=hypothesis?.key||(current?'parameter/'+current:'metric/x');
    const keys=[...axis.map(a=>'metric/'+a),...params().map(p=>'parameter/'+p.id)];
    modal('临时比较条件','<p>先假设一个限制，看看不同改法的余量。它只用于这次预览，试建和保存都不会带上。</p>'+
       '<label class="entry"><span>比较对象</span><select id="pv-probe-key">'+keys.map(k=>'<option value="'+E(k)+'" '+(k===key?'selected':'')+'>'+E((k.startsWith('metric/')?'':'参数 · ')+ref(k).label)+'</option>').join('')+'</select></label>'+
       '<div class="condition-line"><select id="pv-probe-op" aria-label="比较方式">'+Object.entries(signs).map(([k,s])=>'<option value="'+k+'" '+(k===hypothesis?.op?'selected':'')+'>'+({le:'上限',ge:'下限',eq:'等于'}[k])+' '+s+'</option>').join('')+'</select>'+
       '<input type="number" id="pv-probe-value" step="any" aria-label="比较值"><span id="pv-probe-unit"></span></div><p id="pv-probe-origin"></p>'+
       '<div class="line">'+(hypothesis?btn('pv-drop','取消假设','link'):btn('close','取消','link'))+btn('pv-use','只在试稿比较','primary')+'</div>');
    const change=()=>{
       const k=$('#pv-probe-key').value,[kind,name]=k.split('/'),v=kind==='metric'?(now?.actual?.[name]??calc?.metrics?.[name]):field(name);
       $('#pv-probe-value').value=hypothesis?.key===k?hypothesis.value:Number.isFinite(v)?v:'';
       $('#pv-probe-unit').textContent=ref(k).unit;
       $('#pv-probe-origin').textContent=kind==='metric'?'按当前方向比较整件两端之间的距离。':'按单项参数值比较，整件外形可能还受其他部位影响。'
    };
    $('#pv-probe-key').onchange=change;change()
 }
 function initiate(){
    const key=state.id+'/'+state.revision;
    if(rev===key)return;
    const prior=rev.split('/')[0]===state.id?current:'';
    rev=key;stop();cache.clear();view?.clear();history.length=0;safeValues=null;
    base=now=lastGood=calc=hypothesis=layer=null;choices=[];fault=gest=stamp='';preloaded=difference=hold=false;mode='new';clip='';pos=progress=.5;hover=-1;
    current=get(prior)?prior:areas()[0]?.ids[0]||'';page=Math.max(0,areas().findIndex(g=>g.ids.includes(current)));
    $('#pv-camera').value='iso';$('#pv-plane').value='';$('#pv-cut').value=50;$('#pv-arc').value=50
 }
 function groupTabs(){
    const groups=areas(),wide=groups.length>4||groups.reduce((n,g)=>n+g.label.length,0)>17;
    if(groups.length<2)return '';
    if(wide)return '<div class="pv-switch">'+btn('pv-page','‹','',keyAttr((page+groups.length-1)%groups.length)+' aria-label="上一部位"')+
      '<select id="pv-area" aria-label="按部位选择">'+groups.map((g,i)=>'<option value="'+i+'" '+(i===page?'selected':'')+'>'+E(g.label)+'　'+(i+1)+' / '+groups.length+'</option>').join('')+'</select>'+
      btn('pv-page','›','',keyAttr((page+1)%groups.length)+' aria-label="下一部位"')+'</div>';
    return '<div class="pv-tabs">'+groups.map((g,i)=>btn('pv-page',E(g.label),i===page?'on':'',keyAttr(i))).join('')+'</div>'
 }
 function inputRow(k){
    const p=get(k),v=field(k),n=Number.isFinite(v),disable=locked(k);
    return '<div class="pv-param" data-row="'+E(k)+'">'+btn('pv-focus',E(p.label)+(disable?icon('lock'):''),'',keyAttr(k)+' title="'+E(p.label)+'"')+
     '<input type="number" step="any" inputmode="decimal" data-value="'+E(k)+'" aria-label="'+E(p.label)+'" value="'+(n?E(v):'')+'" '+(disable?'disabled':'')+'><small>'+E(p.unit)+'</small></div>'
 }
 function panel(){
    initiate();
    const a=active(),d=a.design;
    return '<div class="pv-panel"><div class="line"><h2>'+(current?'按部位试调':'查看模型')+'</h2><small id="pv-count"></small></div>'+
       groupTabs()+'<div class="pv-list">'+(areas()[page]?.ids||[]).map(inputRow).join('')+'</div>'+
       '<div id="pv-range"></div><div id="pv-examples"></div>'+
       '<div id="pv-probe"></div>'+limits()+
       '<details id="pv-all"><summary>全部尺寸 · '+params().length+'</summary><div id="pv-index"></div></details>'+
       '<details><summary>建模记录 · '+d.features.length+'</summary>'+d.features.map((f,i)=>'<details><summary>'+(i+1)+'　'+E(f.label)+'</summary>'+source(f.id+' = '+f.expr)+'</details>').join('')+'</details>'+
       '<details><summary>约束、设计表与依据</summary>'+workshop.design(a)+
       (a.report?.actual?.hole_count?btn('holes',a.rules?.holes?.length?'解除内圆柱面保护':'保护原有内圆柱面','outline'):'')+
       '<p>'+E(d.summary)+'</p>'+list(d.assumptions)+requests()+'</details></div>'
 }
 function footer(){
    const save=state.stage==='preview',ready=save&&!changed(),invalid=!valid(),done=state.stage==='saved'&&!changed();
    const action=ready?'checks':done?'talk':'build';
    const label=ready?trial()?'核对并决定是否采用':state.error?'查看未通过项':'查看实体核对':done?'回到对话':'按这组试建';
    const issue=problem(),pending=!invalid&&!now&&!fault&&action==='build',stop=issue?.level==='stop'&&action==='build';
    return recoveryHint(issue)+'<div class="pv-actions">'+btn('pv-undo',icon('back')+'撤销','quiet',history.length||invalid?'':'disabled')+
       btn('pv-reset','还原全部','link',changed()?'':'disabled')+'<div class="grow"></div>'+btn(action,(stop?'先解决冲突':pending?'正在检查…':label)+icon('arrow'),'primary',invalid||pending||stop?'disabled':'')+'</div>'
 }
 function index(){
    if(!$('#pv-index'))return;
    $('#pv-index').innerHTML=params().map(p=>btn('pv-focus','<span>'+E(p.label)+'</span><b>'+E(num(field(p.id))+' '+p.unit)+'</b>',p.id===current?'on':'',keyAttr(p.id))).join('')
 }
 function probeRow(){
    const summary=hypothesis?'假设 '+describe(hypothesis):'加一个假设条件';
    $('#pv-probe').innerHTML=btn('pv-probe',icon(hypothesis?'target':'plus')+E(summary),'link')+
      (hypothesis?btn('pv-drop',icon('x'),'quiet','aria-label="取消假设"'):btn('pv-remember','添加长期要求','link'))
 }
 function range(){
    const p=get(current);if(!p){$('#pv-range').innerHTML='';return}
    const a=active(),s=state.controls.spans[current],fixed=locked(current),attrs=keyAttr(current);
    $('#pv-range').innerHTML='<div class="pv-range-name"><b>'+E(p.label)+'</b><small>'+E(fixed?'数值已锁定':s.source+' · '+num(s.lo)+' – '+num(s.hi)+' '+p.unit)+'</small></div>'+
        '<input id="pv-slider" aria-label="'+E(p.label+' 试调')+'" type="range" min="'+s.lo+'" max="'+s.hi+'" step="'+s.step+'" '+(fixed||s.lo>=s.hi?'disabled':'')+'>'+
        '<div class="pv-ops">'+btn('pv-one','原值 '+num(p.value)+' '+E(p.unit),'link','title="恢复这一项的原值"')+
        '<div class="grow"></div>'+btn('range',a.rules?.limits?.[current]?'改范围':'设范围','quiet',attrs)+
        btn('lock',icon(fixed?'lock':'unlock'),'quiet',attrs+' title="'+(fixed?'解除锁定':'锁定原值')+'" aria-label="'+(fixed?'解除锁定':'锁定原值')+'"')+
        workshop.usedBy(a,current)+'</div><p id="pv-invalid"></p>';
    $('#pv-slider').title='滑动跨度用于探索，只有单独设定的范围参与核对。可直接输入精确值。'
 }
 function fields(){
    for(const row of $$('.pv-param')){
       const k=row.dataset.row,x=row.querySelector('input');
       row.classList.toggle('chosen',k===current);row.classList.toggle('adjusted',Object.hasOwn(edits,k));
       row.classList.toggle('incomplete',!Number.isFinite(field(k)));
       if(x!==document.activeElement)x.value=Number.isFinite(field(k))?field(k):''
    }
    $('#pv-count').textContent=changed()?'试改了 '+Object.keys(edits).length+' 项':'尚未修改';
    $('#export').disabled=!last()||changed();
    const el=$('#pv-slider');
    if(el){
       const v=field(current),s=state.controls.spans[current],bad=params().find(p=>!Number.isFinite(field(p.id)));
       el.value=Number.isFinite(v)?v:get(current).value;
       const pct=100*(+el.value-s.lo)/(s.hi-s.lo||1);el.style.setProperty('--ratio',pct+'%');
       $('#pv-invalid').innerHTML=bad?'“'+E(bad.label)+'”还没填完。'+btn('pv-fill','恢复 '+num(bad.value)+' '+E(bad.unit),'link',keyAttr(bad.id)):
         (v<s.lo||v>s.hi)?s.source==='指定范围'?'当前值已超出指定范围。':'已超出滑块试调跨度，按输入值计算。':'';
       $('#pv-invalid').hidden=!$('#pv-invalid').innerHTML
    }
    if($('#pv-all')?.open)index();
    foot.innerHTML=footer()
 }
 function direct(k){
    return active().design.features.filter(f=>(f.expr.match(/[A-Za-z][A-Za-z0-9_]*/g)||[]).includes(k))
 }
 function locate(row,k){
    const features=direct(k);
    const obj=features.find(f=>row?.boxes?.[f.id]);
    return obj?{bounds:row.boxes[obj.id],label:obj.label}:null
 }
 function discrepancy(row){
    const first=row?.discrepancies?.[0];if(!first)return '';
    const key=first.metric,name={x:'整件 X',y:'整件 Y',z:'整件 Z',volume:'体积',hole_count:'内圆柱面数'}[key]||key;
    return name+' 公式为 '+num(first.target)+'，几何试算为 '+num(first.measured)+'，需先核对提案'
 }
 function hard(row){
    if(row?.conflict)return {message:row.conflict.title};
    if(row?.scope_error)return {message:row.scope_error};
    const set=row?.criteria?.required;
    if(set)return set.rows.find(r=>['fail','unknown'].includes(r.state)&&(!r.option||!set.matched?.length));
    return row?.issues?.[0]
 }
 function issueText(r){
    if(!r)return '';
    if(r.kind==='obligation'&&r.margin<0){
       const o=r.id==='local_probe'?hypothesis:byId(r.id);
       if(o)return (r.id==='local_probe'?'假设 · ':'')+probeName(o)+({le:' 超出 ',ge:' 还差 ',eq:' 相差 '}[o.op])+num(-r.margin)+' '+r.unit
    }
    return (r.label?r.label+' · ':'')+(r.message||'需进一步核对')
 }
 function topDelta(a,b){
    if(!a||!b)return '';
    const changes=axis.map(k=>[k,a[k]-b[k]]).filter(x=>Math.abs(x[1])>1e-7).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1]));
    if(changes.length){
       const [k,d]=changes[0];return '整件 '+k.toUpperCase()+' '+inc(d)+' mm'
    }
    if(a.hole_count!==undefined&&b.hole_count!==undefined&&a.hole_count!==b.hole_count)return '完整内圆柱面 '+inc(a.hole_count-b.hole_count);
    if(a.volume&&b.volume&&Math.abs(a.volume-b.volume)>1e-6){
       const n=100*(a.volume/b.volume-1);
       return '体积 '+(Math.abs(n)<.01?(n>0?'增加不足':'减少不足')+' 0.01':inc(+n.toFixed(2)))+'%'
    }
    return ''
 }
 function relevant(row,k){
    const r=row?.criteria?.required?.rows||row?.rows||[];
    return r.find(f=>f.id==='local_probe'&&f.state==='pass')||
       r.find(f=>f.state==='pass'&&f.margin!==undefined&&(f.key?.startsWith('metric/')||f.parameters?.includes(k)))||
       r.find(f=>f.state==='pass'&&f.parameters?.includes(k))
 }
 function readout(r){
    if(!r)return '';
    const o=r.id==='local_probe'?hypothesis:byId(r.id);
    if(o&&r.margin!==undefined){
       const note=r.id==='local_probe'?'假设 · ':'';
       return note+probeName(o)+(o.op==='eq'?' 等于 '+num(r.value):' 余量 '+num(Math.max(0,r.margin)))+' '+(r.unit||o.binding?.unit||o.unit||'')
    }
    return r.label+' · '+r.message
 }
 function consequence(row,target,key){
    const issue=hard(row);if(issue)return issueText(issue);
    if(row?.discrepancies?.length)return discrepancy(row);
    const a=row?.actual||row?.metrics,b=target?.actual||target?.metrics;
    const fit=row?.layers?.find(z=>z.scope==='required'&&z.fit&&(z.parameters?.includes(key)||row.layer===row.layers.indexOf(z)));
    if(fit)return fit.fit.text;
    const r=relevant(row,key);
    if(r?.margin!==undefined&&r.margin<=.000001)return readout(r);
    const change=topDelta(a,b);
    if(change)return change;
    if(r)return readout(r);
    const feature=locate(row,key),before=feature&&locate(target,key);
    if(feature&&before){
       const delta=feature.bounds.map((n,i)=>n-before.bounds[i]);
       const biggest=delta.reduce((x,y)=>Math.abs(x)>Math.abs(y)?x:y,0);
       if(Math.abs(biggest)>.000001){
          const i=delta.indexOf(biggest);return feature.label+' '+axis[i%3].toUpperCase()+(i<3?' 下界 ':' 上界 ')+inc(biggest)+' mm'
       }
    }
    return row?.actual?'外形尺寸不变，查看局部':direct(key)[0]?.label?'牵动 '+direct(key)[0].label:'需看几何试算'
 }
 function cards(){
    const root=$('#pv-examples');if(!root)return;
    if(!current||locked(current)){root.innerHTML='';return}
    if(!choices.length){
       root.innerHTML=!valid()?'<p>已保留上一次的有效图。恢复或填完数值后继续。</p>':
         fault?'<p>可直接改数值，或按这组在本机试建。</p>':
         '<div class="pv-card-label">两种改法 <small>'+(calc?'可直接输入数值':'正在算影响…')+'</small></div>';return
    }
    const conflict=problem();
    if(base?.conflict&&now?.conflict&&conflict?.prior||!changed()&&now?.conflict){
       root.innerHTML='<p class="pv-wait">原稿的构造还未通过检查。可以直接输入尺寸试调，或把问题带到对话。</p>';
       return
    }
    const title=conflict?'比较其他数值':'改之前先看看';
    if(root.dataset.draw!==String(versionId)||!root.querySelector('[data-a="pv-try"]')){
       root.dataset.draw=String(versionId);
       root.innerHTML='<div class="pv-card-label"><span>'+title+'</span><small>移入预览 · 点选试调</small></div>'+
        '<div class="pv-options">'+choices.map((o,i)=>btn('pv-try','<b></b><span></span><small></small>','',keyAttr(i))).join('')+'</div>'
    }
    root.querySelector('.pv-card-label span').textContent=title;
    for(const [i,o] of choices.entries()){
       const p=get(o.key),b=root.querySelector('[data-key="'+i+'"]');if(!b)continue;
       const result=o.shape||o,warn=findings.raw(result,base);
       const resolved=o.shape&&!warn&&(conflict?.level==='stop'||conflict?.key==='cylinders');
       const out=o.error?'该组合暂不可预览':warn?.title||(
          resolved?(conflict.key==='cylinders'?'完整内圆柱面数恢复':'未再检出这项冲突'):consequence(result,o.shape?now:calc,o.key));
       const preview=o.key===current?'试 '+num(o.value)+' '+p.unit:p.label+' '+num(o.value)+' '+p.unit;
       b.querySelector('b').textContent=preview;b.querySelector('span').textContent=out;
       b.querySelector('small').textContent=o.error?'可调整数值':warn?.level==='stop'?'有冲突 · 仅供比较':o.shape?'几何试算':'公式预计';
       b.classList.toggle('warn',!!(o.error||warn));
       b.classList.toggle('restored',!!resolved);
       b.classList.toggle('seeing',hover===i);b.title=preview+' · '+(o.error||out);
       b.setAttribute('aria-label',b.title)
    }
 }
 function paint(){
    if(!open()||!$('#pv-panel-title'))return;
    const o=choices[hover],candidate=o?.shape||now,original=mode==='base'&&drawable(base)&&!o;
    const shown=original?base:drawable(candidate)||lastGood||drawable(base),before=drawable(base);
    const focus=o?.key||current,p=get(focus),v=o?.value??field(focus),ghost=mode==='both'&&before&&shown!==before;
    const complete=!!drawable(candidate)&&!o?.error,confirmed=!o&&!changed()&&!!active()?.report?.pair?.ok&&!hypothesis;
    const finding=findings.compare(o?.shape||o||now||calc,base,!!o||changed());
    const problems=hard(candidate||o||calc),disagreement=discrepancy(candidate);
    const setText=(id,v)=>{$(id).textContent=v};
    setText('#pv-panel-title',active().design.title);
    setText('#pv-tag',!valid()?'输入未完成':o?'假如 '+p.label+' 改为 '+num(o.value)+' '+p.unit:original?'原稿':candidate?changed()?'试稿 · 未写入':active().number?version(active().number)+' · 试算':'原稿 · 试算':fault?'试算未完成':'本机试算中…');
    const stale=!!shown&&!complete&&!original;
    $('#pv-hint').hidden=!!shown;
    setText('#pv-hint',fault||candidate?.conflict?.title||'正在用当前提案生成临时几何…');
    const sub=active()?.report?.actual;
    const measures=shown&&((original||confirmed)&&sub?sub:shown.actual);
    let origin=original?'原稿':stale?'上次有效图':confirmed?'同版 STEP 尺寸':o?.shape?'假如这样改':changed()?'试稿尺寸':'外形试算';
    if(!shown)origin='尚无当前几何';
    if(stale&&shown===base)origin='仍为原稿';
    if(shown?.conflict)origin='异常示意';
    const axes=axis.map(k=>{
       if(measures?.[k]===undefined)return '';
       const delta=complete&&!original&&before?measures[k]-before.actual[k]:0;
       return '<span>'+k.toUpperCase()+' <b>'+num(measures[k])+'</b>'+(Math.abs(delta)>1e-6?'<em>'+inc(delta)+'</em>':'')+'</span>'
    }).join('');
    $('#pv-dims').innerHTML='<small>'+E(origin)+'</small>'+axes+(axes?'<small>mm</small>':'');
    let message='',extra='',warn=false;
    const compare=!!o||changed(),region=shown?.layers?.[shown?.layer];
    if(!valid())message='当前数值还没填完，图形保留上一次有效结果。';
    else if(o?.error||fault){message=(o?.error||fault);warn=true}
    else if(!candidate){
       const estimate=o||calc;
       message=estimate?'公式预计 · '+(hard(estimate)?issueText(hard(estimate)):compare?consequence(estimate,o?calc:base,focus):'正在核对外形'):'正在计算当前组合…';
       warn=!!hard(estimate);extra=shown?'图形尚未更新':''
    }else if(original){
       message='正在看原稿，切回叠图或试稿查看当前改动。'
    }else if(problems){
       message=issueText(problems);warn=true;extra=problems.id==='local_probe'?'假设条件，不参与正式核对':'核对前请调整数值或要求'
    }else if(disagreement){message=disagreement;warn=true}
    else if(candidate.visual_error){message=candidate.visual_error;warn=true}
    else if(candidate.delta){
       const d=candidate.delta;message='新增 '+num(+d.added.toPrecision(7))+' mm³　移除 '+num(+d.removed.toPrecision(7))+' mm³';extra='蓝色新增 · 橙色移除'
    }else if(region){
       message=(region.scope==='suggested'?'建议项 · ':'')+region.label+' · '+region.message;
       warn=region.state!=='pass';extra=region.kind.endsWith('_arc')?'核对整段扫掠区域':'绿色为核对区域'
    }else{
       const limit=relevant(candidate,focus);
       const linked=direct(focus),detail=linked.map(x=>x.label).slice(0,2).join('、');
       const affected=active().graph?.uses?.[focus]||[];
       const where=detail?'关联 '+detail+(linked.length>2?'等':''):focus&&affected.length?'关联 '+affected.length+' 个特征':'';
       message=compare&&base?consequence(candidate,base,focus):limit?readout(limit):where||'拖动旋转，滚轮缩放';
       extra=limit&&message!==readout(limit)?readout(limit):where!==message?where:'';
       if(!extra&&compare&&ghost)extra='橙色虚线为原稿';
       if(!extra&&!compare)extra='滑动或输入尺寸，查看变化'
    }
    if(complete&&candidate?.example&&!original)extra=candidate.example.text+' · 已核对整段扫掠区域';
    if(valid()&&!original&&!o?.error&&finding){
       if(candidate?.conflict||finding.level==='review'||finding.level==='unknown'||finding.row?.kind==='range'){
          message=finding.heading;extra=finding.text
       }
       if(candidate?.conflict?.curves?.length)extra='橙线标出相交处，可旋转或剖切查看。';
       else if(candidate?.conflict?.faces?.length)extra='橙色为相关表面，标示整张面。';
       if(candidate?.conflict?.points){
          message='橙线连接两个部件上距离最近的点';
          extra='图中分别显示合并前的部件，不能当作一个实体。'
       }
       if(candidate?.conflict?.curves?.length)message='已定位 '+candidate.conflict.curves.length+' 段表面交线';
       if(candidate&&!drawable(candidate)){
          extra=shown?'这组数值没有生成新图，仍显示'+origin+'。':finding.text;
          setText('#pv-tag','当前组合无图')
       }
       warn=true
    }else if(complete&&!original&&base?.conflict&&!finding&&changed()){
       extra='原稿的造型问题未再检出，仍需正式试建。'
    }
    const footerNext=footer();
    if(foot.__trialHTML!==footerNext||foot.__trialStart!==foot.firstElementChild){
       foot.innerHTML=footerNext;foot.__trialHTML=footerNext;foot.__trialStart=foot.firstElementChild
    }
    setText('#pv-main',message);setText('#pv-sub',extra);$('#pv-main').title=message;$('#pv-sub').title=extra;
    $('#pv-result').classList.toggle('warning',warn);
    $('#pv-chip').textContent=(stale||!valid())?origin:shown?.delta&&!original?'蓝色新增 · 橙色移除':region&&!original?'绿色为核对区'+(shown.obstacle?' · 橙色为偏差':''):ghost?'橙色虚线为原稿':'拖动旋转 · 滚轮缩放';
    for(const b of $$('#pv-switch [data-key]'))b.classList.toggle('on',b.dataset.key===mode);
    $('#pv-material').classList.toggle('on',difference);
    $('#pv-material').disabled=!changed()||!valid()||!!base?.conflict||!!now?.conflict;
    const layers=now?.layers||base?.layers||[],select=$('#pv-layer');
    const menu='<option value="">自动定位</option><option value="-1">不显示核对区</option>'+layers.map((z,i)=>'<option value="'+i+'">'+E((z.state==='fail'?'! ':'')+(z.scope==='suggested'?'建议 · ':'')+z.label)+'</option>').join('');
    if(menu!==stamp){stamp=menu;select.innerHTML=menu}
    select.hidden=!layers.length;select.value=layer??'';
    $('#pv-progress').hidden=!(region?.kind.endsWith('_arc')&&!original&&!shown.delta);
    $('#pv-cut').hidden=!clip;
    if(shown?.example&&region&&!original&&activeView?.item!==shown){
       progress=shown.example.progress;$('#pv-arc').value=100*progress;$('#pv-pose').value=num(progress*100)+'%'
    }
    const rr=locate(shown,focus);
    const activeLabel=rr&&complete&&!original&&!stale&&p?p.label+' '+num(v)+' '+p.unit:'';
    $('#pv-local').disabled=!rr&&!shown?.zone&&!shown?.delta&&!shown?.conflict?.points;
    const boxKey=[current,mode,clip,activeLabel,stale].join('|');
    if(shown&&view&&(activeView?.item!==shown||boxKey!==activeView?.k||activeView?.base!==base)){
       view.draw(before,shown,{mode:o?'both':original?'base':mode==='base'?'new':mode,axis:clip,cut:pos,progress,region:rr?.bounds,label:activeLabel});
       activeView={item:shown,k:boxKey,base}
    }
    if(!shown&&activeView){view?.clear();activeView=null}
    const details=finding?['<p>'+E(finding.heading+'。'+finding.text)+'</p>']:[];
    for(const set of ['required','suggested']){
       for(const r of (candidate?.criteria?.[set]?.rows||[])){
          const prefix=r.id==='local_probe'?'假设':set==='required'?'要求':'建议';
          details.push('<div class="pv-proof '+E(r.state)+'"><b>'+prefix+' · '+E((r.option?'['+r.option+'] ':'')+r.label)+'</b><p>'+E(r.message)+'</p></div>')
       }
    }
    if(candidate?.scope_error)details.unshift('<p>'+E(candidate.scope_error)+'</p>');
    if(candidate?.visual_error)details.push('<p>'+E(candidate.visual_error)+'</p>');
    $('#pv-details').innerHTML=(disagreement?'<p>'+E(disagreement)+'</p>':'')+details.join('')+
       '<p>几何试算使用提案的构造步骤。STEP 实测以正式试建的“核对”页为准。没有指定的功能、配合与使用感受仍需另行判断。</p>'
 }
 function stop(){
    versionId++;clearTimeout(waitFormula);clearTimeout(waitMesh)
 }
 const live=n=>n===versionId&&open();
 const payload=values=>({id:state.id,revision:state.revision,values,focus:current,probe:hypothesis});
 async function geometry(values,selected,diff,n){
    if(!live(n))return null;
    const key=JSON.stringify([Object.entries(values).sort(),selected,diff,hypothesis]);
    if(cache.has(key))return cache.get(key);
    if(!Object.keys(values).length&&selected==null&&!diff&&!hypothesis){
       const inline=await roadmap.original();
       if(!live(n))return null;
       if(inline&&!inline.failure&&inline.revision===state.revision){cache.set(key,inline);return inline}
    }
    const ticket=++serial;
    const r=await api('sketch',{...payload(values),layer:selected,difference:diff,sequence:ticket,client});
    if(!live(n)||r.skipped||r.sequence!==ticket||r.revision!==state.revision)return null;
    cache.set(key,r);
    let bytes=0;
    for(const k of [...cache.keys()].reverse()){
       const item=cache.get(k);
       bytes+=Object.values(item.meshes).reduce((sum,x)=>sum+x.length,0);
       if(k!==key&&(cache.size>17||bytes>27000000))cache.delete(k)
    }
    return r
 }
 async function prepare(n){
    if(!live(n)||preloaded||!choices.length||(!now&&!fault)||hold||!!base?.conflict&&!!now?.conflict)return;
    preloaded=true;
    for(const o of choices){
       if(!live(n))break;
       const values={...edits,[o.key]:o.value};
       if(o.value===get(o.key).value)delete values[o.key];
       try{
          const shape=await geometry(values,layer,false,n);
          if(!live(n)||!shape)break;
          o.shape=shape
       }catch(e){if(!live(n))break;o.error=e.message}
       cards();if(hover>=0)paint()
    }
 }
 function schedule(delay=0){
    stop();
    const n=versionId;
    hover=-1;choices=[];fault='';now=null;calc=null;preloaded=false;
    cards();paint();
    if(!valid())return;
    const values={...edits};
    waitFormula=setTimeout(async()=>{
       try{
          const prediction=await api('forecast',payload(values));
          if(!live(n))return;
          calc=prediction;choices=prediction.options;
          cards();paint();prepare(n)
       }catch(e){if(live(n)){calc={metrics:{},issues:[]};cards();if(!now)$('#pv-sub').textContent='无法从公式预计，等待本机试算。'}}
    },Math.min(delay,75));
    if(hold)delay=Math.max(delay,420);
    waitMesh=setTimeout(async()=>{
       try{
          if(!base){
             try{
                const shape=await geometry({},null,false,n);
                if(!shape||!live(n))return;
                base=shape;remember(shape,{})
             }catch(e){if(!live(n))return;if(!changed())throw e}
          }
          const result=await geometry(values,layer,difference&&changed(),n);
          if(!result||!live(n))return;
          now=result;remember(result,values);fault=''
       }catch(e){if(!live(n))return;fault=e.message}
       if(live(n)){paint();cards();prepare(n)}
    },delay)
 }
 function focus(k,enter=false){
    if(!get(k))return;
    const next=areas().findIndex(g=>g.ids.includes(k)),other=next!==page;
    if(k===current&&!enter)return;
    current=k;page=next;gest='';
    if(other||enter){side();return}
    range();fields();schedule()
 }
 function change(k,v,group='',delay=0){
    if(!get(k)||locked(k))return;
    if(gest!==group||!group){
       if(valid()){history.push({key:k,values:{...edits}});if(history.length>60)history.shift()}
       gest=group
    }
    if(v===get(k).value)delete edits[k];else edits[k]=v;
    if(!changed())difference=false;
    if(mode==='base')mode='new';
    fields();schedule(delay)
 }
 function sync(){
    const enabled=open();
    document.body.classList.toggle('tuning',enabled);$('#trial-space').hidden=!enabled;
    if(!enabled){
       stop();hold=false;hover=-1;
       if(state&&rev&&rev!==state.id+'/'+state.revision){view?.clear();base=lastGood=now=activeView=null;cache.clear()}
       return
    }
    if(!view){
       try{view=makePreviewView($('#pv-view'),$('#pv-marker'),()=>{$('#pv-camera').value='custom'})}
       catch(e){$('#pv-canvas-error').hidden=false;$('#pv-canvas-error').textContent='此设备暂时无法显示 WebGL 图形。可以继续查看读数。'}
    }
    range();probeRow();fields();index();schedule();view?.resize()
 }
 function setup(){
    $('#trial-space').innerHTML=
     '<div id="pv-details" hidden></div><div class="pv-header"><b id="pv-panel-title"></b><span id="pv-tag"></span></div>'+
     '<div id="pv-scene"><canvas id="pv-view" aria-label="原稿与临时几何对比"></canvas>'+
        '<div id="pv-marker" hidden><span></span></div><p id="pv-hint"></p><p id="pv-canvas-error" hidden></p>'+
        '<div id="pv-viewbar"><div id="pv-switch">'+[['base','原稿'],['both','叠图'],['new','试稿']].map(x=>btn('pv-mode',x[1],'',keyAttr(x[0]))).join('')+'</div>'+
        '<div class="grow"></div><select id="pv-camera" aria-label="观察方向"><option value="iso">立体</option><option value="front">正面</option><option value="right">侧面</option><option value="top">顶面</option><option value="custom" disabled>自由</option></select>'+
        btn('pv-fit',icon('fit'),'','title="显示整个模型" aria-label="显示整个模型"')+'</div>'+
        '<div class="pv-tools"><small id="pv-chip"></small><div class="pv-toolrow">'+
          btn('pv-local',icon('target')+'<span>看局部</span>','','id="pv-local" title="定位当前特征或核对区域" aria-label="定位当前特征或核对区域"')+
          btn('pv-material','材料差','','id="pv-material" title="蓝色为新增体积，橙色为移除体积"')+
          '<select id="pv-plane" aria-label="选择剖面"><option value="">剖切</option><option value="x">剖 X</option><option value="y">剖 Y</option><option value="z">剖 Z</option></select>'+
          '<input id="pv-cut" type="range" value="50" min="0" max="100" step=".1" aria-label="剖切位置" hidden>'+
          '<select id="pv-layer" aria-label="定位核对区域" hidden></select></div>'+
          '<label id="pv-progress" hidden>沿弧线观察<input id="pv-arc" type="range" min="0" max="100" value="50" step=".1"><output id="pv-pose">50%</output></label></div></div>'+
     '<section id="pv-result"><div class="line"><div id="pv-dims"></div>'+btn('pv-why','核对依据 '+icon('open'),'link')+'</div>'+
     '<div id="pv-main" role="status"></div><small id="pv-sub"></small></section>';
    $('#pv-camera').onchange=e=>view?.orient(e.target.value);
    $('#pv-plane').onchange=e=>{clip=e.target.value;$('#pv-cut').hidden=!clip;view?.section(clip,pos)};
    $('#pv-cut').oninput=e=>{pos=e.target.valueAsNumber/100;view?.section(clip,pos)};
    $('#pv-arc').oninput=e=>{progress=e.target.valueAsNumber/100;$('#pv-pose').value=num(progress*100)+'%';view?.pose(progress)};
    $('#pv-layer').onchange=e=>{layer=e.target.value===''?null:+e.target.value;difference=false;mode='new';schedule()};
    document.addEventListener('focusin',e=>{
       const k=e.target.dataset.value;
       if(k&&open())focus(k);
       const button=e.target.closest('[data-a="pv-try"]');
       if(button&&e.target.matches(':focus-visible'))peek(+button.dataset.key)
    });
    document.addEventListener('focusout',e=>{
       if(e.target.matches('[data-value],#pv-slider'))gest='';
       if(e.target.matches('[data-a="pv-try"]'))peek(-1)
    });
    document.addEventListener('pointerover',e=>{
       const b=e.target.closest('[data-a="pv-try"]');
       if(b&&!peekDisabled&&e.pointerType!=='touch')peek(+b.dataset.key)
    });
    document.addEventListener('pointermove',e=>{
       if(!open())return;
       const b=e.target.closest('[data-a="pv-try"]');
       if(!b){peekDisabled=false;peek(-1)}else if(!peekDisabled&&e.pointerType!=='touch')peek(+b.dataset.key)
    });
    document.addEventListener('pointerout',e=>{
       const b=e.target.closest('[data-a="pv-try"]');
       if(b&&!b.contains(e.relatedTarget))peek(-1)
    });
    document.addEventListener('pointerdown',e=>{if(e.target.id==='pv-slider')hold=true});
    const released=()=>{if(hold&&open()){hold=false;gest='';schedule(35)}};
    document.addEventListener('pointerup',released);document.addEventListener('pointercancel',released);
    window.addEventListener('blur',released);
    document.addEventListener('change',e=>{
       if(e.target.id==='pv-area')focus(areas()[+e.target.value].ids[0],true);
       if(e.target.id==='pv-slider')gest=''
    });
    document.addEventListener('input',e=>{
       if(!open())return;
       const t=e.target;
       if(t.id==='pv-slider')change(current,t.valueAsNumber,'slider',155);
       else if(t.dataset.value)change(t.dataset.value,t.valueAsNumber,'edit/'+t.dataset.value,235)
    });
    document.addEventListener('keydown',e=>{
       if(!open()||!overlay.hidden)return;
       if(e.key==='Enter'&&e.target.dataset.value){e.target.blur();schedule(0)}
       if(e.key==='Escape'&&e.target.dataset.value){const k=e.target.dataset.value;e.target.blur();change(k,get(k).value)}
       if(e.ctrlKey&&e.key.toLowerCase()==='z'&&!e.target.matches('input,textarea')){e.preventDefault();run('pv-undo')}
    })
 }
 function peek(i){
    if(!open()||hover===i||i>=choices.length)return;
    hover=i;cards();paint()
 }
 function run(a,key){
    if(a==='pv-assign'||a==='pv-assigned'||a==='pv-release'||a==='pv-promote'||a==='pv-released'||a==='pv-remember'){
       if(changed())return notify('试调中的假设可随时调整。要改长期要求，请先试建或还原改动。');
       const o=byId(key);
       if(a==='pv-remember'){
          const k=current?'parameter/'+current:'metric/x';return workshop.editDecision(null,'',false,'','',ref(k))
       }
       if(!o)return notify('这条要求已更新。');
       if(a==='pv-assigned')return act('assign_condition',{key,bind:$('#pv-object-key').value});
       if(a==='pv-assign'){
          const binding=o.suggestion;
          const groups=[...axis.map(a=>'metric/'+a),...params().map(p=>'parameter/'+p.id)];
          const unit=s=>({deg:'°','度':'°','毫米':'mm','件':'个','处':'个'}[s]||s);
          const fields=groups.map(ref).filter(f=>unit(f.unit)===unit(binding.unit));
          return modal('这条要求指的是哪里？','<p>'+E(o.text)+'</p><p>整件按固定方向上的外形核对。参数只核对指定数值，两者可能不同。</p>'+
             '<label class="entry"><span>测量对象</span><select id="pv-object-key"><option value="">请选择…</option>'+fields.map(f=>'<option value="'+E(f.key)+'">'+E((f.key.startsWith('metric/')?'':'参数 · ')+f.label+(binding.key===f.key?'（模型建议）':''))+'</option>').join('')+'</select></label>'+
             '<div class="line">'+btn('pv-release','撤回这条','link',keyAttr(key))+btn('pv-assigned','按所选对象核对','primary',keyAttr(key))+'</div>')
       }
       if(a==='pv-release')return modal('撤回本版的数值要求？','<p>'+E(describe(o))+'</p><p>原输入仍可查阅，下一次试建不再检查这一条。</p>'+btn('pv-released','撤回这条','outline danger',keyAttr(key)));
       if(a==='pv-released')return act('release_condition',{key});
       return workshop.editDecision(null,o.text,false,'','',{...o.binding,op:o.op,value:o.value,replace:key})
    }
    if(!open())return;
    switch(a){
       case 'pv-safe':
          if(!safeValues)return;
          history.push({key:current,values:{...edits}});
          edits={...safeValues};gest='';mode='new';difference=false;side(true);return;
       case 'pv-explain':return roadmap.askAbout(problem(),{...edits});
       case 'pv-page':return focus(areas()[+key].ids[0],true);
       case 'pv-focus':return focus(key,!!$('#pv-all').open);
       case 'pv-mode':mode=key;paint();return;
       case 'pv-fit':return view?.orient('fit');
       case 'pv-local':return view?.fitLocal();
       case 'pv-material':difference=!difference;mode='both';return schedule();
       case 'pv-one':case 'pv-fill':{const k=key||current;return change(k,get(k).value)}
       case 'pv-try':{
          const option=choices[+key];if(!option)return;
          hover=-1;
          peekDisabled=true;const old=option.key!==current;
          change(option.key,option.value);if(old)focus(option.key);return
       }
       case 'pv-undo':{
          const prev=history.pop();
          if(!prev){if(!valid()){edits={};side(true)}return}
          edits=prev.values;gest='';current=prev.key;page=Math.max(0,areas().findIndex(g=>g.ids.includes(current)));
          if(!changed())difference=false;side(true);return
       }
       case 'pv-reset':
          if(valid()&&changed())history.push({key:current,values:{...edits}});
          edits={};difference=false;gest='';mode='new';side(true);return;
       case 'pv-probe':return chooseProbe();
       case 'pv-use':{
          const key=$('#pv-probe-key').value,value=$('#pv-probe-value').valueAsNumber,op=$('#pv-probe-op').value;
          if(!Number.isFinite(value)||Math.abs(value)>1e5||key.startsWith('metric/')&&value<0)return notify('请填写可用于比较的限制值。');
          hypothesis={key,op,value,unit:ref(key).unit};break
       }
       case 'pv-drop':hypothesis=null;break;
       case 'pv-why':{
          const html=$('#pv-details').innerHTML;
          const p=get(current);
          const basis=p?'<h3>'+E(p.label)+'</h3><p>原值 '+num(p.value)+' '+E(p.unit)+'　'+harness.origin(p)+' '+E(p.evidence||'')+'</p>'+
            '<p>直接关联 '+E(direct(current).map(f=>f.label).join('、')||'暂无')+'</p>':'';
          return modal('本次试算依据',basis+html+(active().report&&!changed()?btn('checks','查看 STEP 核对','outline'):''))
       }
       default:return
    }
    closeDialog();base=null;probeRow();schedule()
 }
  return {setup,available,sync,panel,footer,limits,decisionForm,formValue,problem,has:a=>a?.startsWith('pv-'),run}
})();
