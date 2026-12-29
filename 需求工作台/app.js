'use strict';
const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s));
const D=Design, clone=D.clone;
const paths={
 flange:'M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20 M12 8a4 4 0 1 0 0 8 4 4 0 1 0 0-8 M12 5v.1 M12 19v.1 M5 12h.1 M19 12h.1',
 phone:'M6 20h15 M9 17l3 3 M8 16h7l4-13H9l-4 13h3 M11 13h1',
 undo:'M9 5l-6 6 6 6M3 11h11a6 6 0 0 1 6 6v2',
 redo:'M15 5l6 6-6 6M21 11H10a6 6 0 0 0-6 6v2',
 history:'M3 4v6h6 M3 10a9 9 0 1 1 1.8 7 M12 7v5l3 2',
 download:'M12 3v12m-5-5 5 5 5-5 M4 15v5h16v-5',
 compare:'M12 2v20M8 5H3v14h5M16 5h5v14h-5',
 cube:'M12 2 2.8 7v10L12 22l9.2-5V7L12 2 M3 7l9 5 9-5 M12 12v10',
 down:'M6 9l6 6 6-6',plus:'M5 12h14 M12 5v14',minus:'M5 12h14',
 fit:'M3 8V4h5 M16 4h5v4 M21 16v4h-5M8 20H3v-4 M8 12h8M12 8v8',
 ruler:'M3 15 15 3l6 6L9 21l-6-6 M6 12l3 3M10 8l3 3M14 4l3 3',
 mouse:'M5 9a7 7 0 0 1 14 0v6a7 7 0 0 1-14 0V9M12 6v4',
 sliders:'M3 6h4m4 0h10 M3 12h11m4 0h3M3 18h5m4 0h9 M7 4v4h4V4zM14 10v4h4v-4zM8 16v4h4v-4z',
 file:'M6 2h8l5 5v15H5V2h1M14 2v6h5M9 12h6M9 16h6',
 message:'M8 18H3V4h18v14h-8l-5 4v-4M7 9h10M7 13h6',
 lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
 check:'M5 12l4 4L19 6', good:'M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20 M7.8 12l3 3 5.5-6',
 alert:'M12 3 2 21h20L12 3M12 10v4m0 3v.1',
 center:'M12 4a8 8 0 1 1 0 16 8 8 0 1 1 0-16M12 1v6m0 10v6M1 12h6m10 0h6',
 hole:'M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18M4 20 20 4',
 ring:'M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18 M12 7a5 5 0 1 1 0 10 5 5 0 1 1 0-10',
 next:'M4 12h16 M14 6l6 6-6 6',back:'M20 12H4 M10 6l-6 6 6 6',
 info:'M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20 M12 11v5M12 7v.2',
 x:'M5 5l14 14M19 5 5 19',upload:'M12 17V3M7 8l5-5 5 5 M3 15v6h18v-6',
 save:'M4 3h13l4 4v14H3V3zM7 3v6h9V3M8 21v-7h8v7',width:'M2 5v14m20-14v14M5 12h14M9 8l-4 4 4 4M15 8l4 4-4 4',
 angle:'M2 19h20M2 19 17 4M13 19a11 11 0 0 0-3-8',
 bolt:'M12 2 21 7v10l-9 5-9-5V7zM12 8a4 4 0 1 1 0 8 4 4 0 1 1 0-8',
 reset:'M3 5v5h5M3 10a9 9 0 1 1 2 8',copy:'M8 8h12v13H8zM4 16H3V3h12v1',eye:'M2 12Q12 -4 22 12Q12 28 2 12 M12 9a3 3 0 1 1 0 6 3 3 0 1 1 0-6'
};
const glyph=n=>'<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[n]+'"/></svg>';
const icon=n=>'<span class="glyph">'+glyph(n)+'</span>';
$$('[data-i]').forEach(x=>x.innerHTML=glyph(x.dataset.i));
const html=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const storeKey='sca-intent-v1.2',title={flange:'八孔法兰',stand:'桌面手机支架'};
const partName=()=>title[part];
const initial=part=>({p:clone(D.start[part]),notes:[],versions:[{p:clone(D.start[part]),notes:[],at:'初始尺寸'}],id:0,tab:part==='stand'?'idea':'model',pick:0,focus:part==='stand'?'angle':'holes',scope:'one',inputs:{idea:'',docs:''},filename:'',review:null});
let state={flange:initial('flange'),stand:initial('stand'),part:'flange'},localOK=true;
try{const raw=JSON.parse(localStorage.getItem(storeKey));if(raw&&raw[raw.part]?.versions?.length)state=raw}catch{localOK=false}
let part=state.part,s=state[part],undo=[],redo=[],previous=false,comparing=false,dims=true,cam='iso',isReview=false,up=false,timer,reading=false,busy=false;
const panel=$('#panel'),foot=$('#foot'),overlay=$('#overlay'),last=()=>s.versions.at(-1);
function save(){try{localStorage.setItem(storeKey,JSON.stringify(state))}catch{localOK=false}}
function note(msg){clearTimeout(timer);$('#toast').textContent=msg;$('#toast').hidden=false;timer=setTimeout(()=>$('#toast').hidden=true,3200)}
function delta(){return D.diff(last().p,s.p)}
function problems(){return D.check(s.p,last().p)}
function dirty(){return !!delta().length||JSON.stringify(s.notes)!==JSON.stringify(last().notes)}
function snapshot(){return clone({p:s.p,tab:s.tab,notes:s.notes,pick:s.pick,focus:s.focus,scope:s.scope,review:s.review})}
function mark(){undo.push(snapshot());if(undo.length>60)undo.shift();redo=[];previous=false}
function revert(src,dst){if(!src.length)return;dst.push(snapshot());Object.assign(s,src.pop());previous=false;isReview=false;if(s.review)s.tab=s.review.mode;paint()}
const scene=makeScene(focus,()=>{if(cam!=='custom'){cam='custom';$('#viewTitle').textContent='自由'}})
const format=i=>'V'+String(i).padStart(2,'0');
function showScene(){
 const errors=problems(),d=dirty();
 const before=dirty()?last():s.versions.at(-2)||last();
 const model=previous?before.p:s.p;
 $('#status').textContent=previous?'对比原版 '+format(s.versions.indexOf(before)):errors.length?'待处理的尺寸':d?'修改预览':partName()+' · '+format(s.versions.length-1);
 $('.tiny-dot').className='tiny-dot '+(previous?'':errors.length?'stop':d?'edit':'');
 $('#detail').textContent=previous?'只读对照':part==='flange'?'8 孔均布 · 一体式法兰':'固定式支架 · '+(s.p.charge?'充电避让':'连续托唇');
 $('[data-do="compare"]').classList.toggle('on',comparing);
 $('#compare').hidden=!comparing;
 $('#compare').innerHTML='<button data-do="before" class="'+(previous?'active':'')+'">原版</button><button data-do="after" class="'+(!previous?'active':'')+'">'+(d?'预览':'当前版')+'</button>';
 $('[data-do="dims"]').classList.toggle('active',dims);
 scene.update(part,model,s.focus,s.pick,s.scope,dims);
}
function focus(field,i=-1){
 if(previous){previous=false;note('已回到当前设计')}
 if(i>=0){s.pick=i;s.scope='one'}
 s.focus=field;
 if(field==='gap'&&!s.p.charge)s.focus='charge';
 if(!s.review||s.tab==='model'){s.tab='model';isReview=false}
 paint(false);
 if(!s.review)panel.querySelector('[data-row="'+s.focus+'"]')?.scrollIntoView({block:'nearest',behavior:'smooth'})
}
const btn=(key,text,cls='outlined',extra='')=>'<button class="'+cls+'" data-do="'+key+'" '+extra+'>'+text+'</button>';
const icoBtn=(action,n,label)=>btn(action,icon(n),'icon','title="'+label+'" aria-label="'+label+'"');
const info=text=>'<div class="info">'+icon('info')+'<div>'+text+'</div></div>';
const head=(str,right='')=>'<div class="title"><h2>'+str+'</h2>'+right+'</div>';
const subhead=(str,right='')=>'<div class="subhead"><h3>'+str+'</h3>'+right+'</div>';
function field(k,ic){
 const selected=s.focus===k,f=D.F[k],toggle=k==='pcd'&&s.p.fixed;
 const val=k==='holes'?s.p.holes[s.pick]:s.p[k];
 const label=k==='pcd'?'分布圆直径':f[0];
 const unit=k==='angle'?'°':'mm';
 return `<div class="row ${selected?'current':''}" data-row="${k}"><button class="label" data-focus="${k}">${icon(ic)}${label}</button><label class="number"><input type="number" aria-label="${label}" data-num="${k}" min="${f[1]}" max="${f[2]}" step="0.5" value="${val}" ${toggle?'disabled':''}><span>${unit}</span></label></div>`
}
function toggle(k,label){return `<label class="checkline"><input type="checkbox" data-toggle="${k}" ${s.p[k]?'checked':''}>${label}</label>`}
function quality(){
 const bad=problems(),p=s.p;
 if(!bad.length)return `<div class="quality">${icon('good')}<div><b class="state">尺寸预检通过</b><div class="small">${p.holes?'最小外缘余宽 '+D.rnd((p.od-p.pcd-Math.max(...p.holes))/2)+' mm · 要求大于 2 mm':'托槽净深 '+D.rnd(p.thick+1.5)+' mm · 预留 1.5 mm 间隙'}</div></div></div>`
 return bad.map((x,i)=>`<div class="quality issue">${icon('alert')}<div><b>需处理 · ${D.name(x.key)}</b><div class="small">${html(x.msg)}</div><div class="actions">${x.fix.map(([t],j)=>btn('repair',t,'outlined','data-id="'+i+':'+j+'"')).join('')}${btn('resetkey','还原该项','outlined','data-key="'+x.key+'"')}</div></div></div>`).join('')
}
function model(){
 const p=s.p;
 if(part==='flange')return `<section class="sect">
 ${head('螺栓孔组','<span class="tag">'+icon('center')+' 已选 '+D.holeName(s.pick)+'</span>')}
 <div class="sub">点选模型上的孔，选择要修改的范围。</div>
 <div class="segment"><button data-scope="one" class="${s.scope==='one'?'active':''}">仅所选孔</button><button data-scope="all" class="${s.scope==='all'?'active':''}">全部 8 个孔</button></div>
 ${field('holes','hole')}
 <div class="small" id="scopehint">${s.scope==='one'?D.holeName(s.pick)+' 单独控制，其余 7 孔不变。':(new Set(p.holes).size===1?'修改孔径将同步到全部 8 个孔。':'孔径存在差异。输入新值将统一整组尺寸。')}</div>
 </section>
 <section class="sect">${subhead('装配位置','<span class="badge">整组生效</span>')}${field('pcd','flange')}
 ${toggle('fixed','锁定已保存孔位，保持装配关系')}</section>
 <section class="sect">${subhead('法兰主体')}${field('bore','ring')}${field('od','width')}</section>${quality()}`;
 return `<section class="sect">${head('支架尺寸','<span class="tag">一体成型</span>')}
 <p class="sub">按设备含壳厚度调整底部托槽。</p>
 ${field('thick','phone')}${field('angle','angle')}${field('width','width')}${field('height','ruler')}${field('depth','cube')}</section>
 <section class="sect">${subhead('充电避让')}${toggle('charge','托唇中央预留充电开口')}${p.charge?field('gap','width')+'<p class="small">槽宽需结合实际插头核对。</p>':'<p class="small">托唇将连续支撑整个底边。</p>'}</section>${quality()}`
}
const examples={
 flange:['只把选中的孔径改为 10 mm，孔位不动','8 个螺栓孔直径改为 12，保持原孔位','中心孔径改到 32，外径改到 110 mm'],
 stand:['桌上竖放看视频，需要边看边充电，手机含壳厚度 13 mm','横放看电影，支架宽 120，倾角 60 度，不需要充电','支架高 105 mm，开充电槽，槽宽 24 mm']
};
const docs={flange:'法兰外径 100 mm\n中心孔 Ø30 mm\n8 × Ø12 mm\nPCD 84.5 mm\n孔位固定',stand:'支架宽度 88 mm\n高度 115 mm\n底座深度 100 mm\n手机含壳厚度 13 mm\n倾角 66°\n充电槽宽度 26 mm'};
function intake(){
 const type=s.tab,file=type==='docs';
 if(s.review&&s.review.mode===type)return proposal();
 return head(file?'核对技术资料':'描述你的需求')+`<p class="sub">${file?'从文字中提取当前零件的尺寸，逐项对照原文。':'围绕'+partName()+'说说用途或想改的地方。'}</p>
 ${file?btn('load',icon('upload')+'<strong>选择文件或拖放到这里</strong><span>'+html(s.filename||'PDF 文字版、DOCX、TXT、MD、CSV')+'</span>','drop'):''}
 <textarea id="input" aria-label="${file?'资料内容':'设计需求'}" placeholder="${file?'也可以直接粘贴规格说明…':html(examples[part][0])}" rows="${file?7:5}" maxlength="60000">${html(s.inputs[type])}</textarea>
 <div class="line">${btn('clear','清空','link')}${file?btn('example','填入示例资料','link'):''}</div>
 ${file?'':`<div class="sect"><div class="subhead"><h3>试试这样说</h3></div>${examples[part].map((t,i)=>btn('example',icon('message')+html(t),'suggest','data-id="'+i+'"')).join('')}</div>`}
 ${info('本地规则识别'+(part==='stand'?'支架尺寸、倾角和充电开口。':'孔径、修改范围、分布圆和外径。')+'未识别的内容可保留为设计备注。')}`
}
function options(p=s.p){
 return part==='stand'?[
   ['charge',p.charge?'底部连续承托 · 关闭充电槽':'边看边充 · 打开底部充电槽',!p.charge],
   ['width','横放观看 · 支架宽 120 mm',120],
   ['depth','节省桌面空间 · 底座深 80 mm',80],
   ['angle','调整观看角度 · 靠背倾角 65°',65]
 ]:[['fixed','保持已保存的孔位',true],['bore','中心孔径 30 mm',30]]
}
function suggest(r){
 return (r.options||options()).filter(([key,,value])=>s.p[key]!==value&&!r.groups.some(g=>g.key===key)&&
   !(key==='width'&&/竖放|竖屏|竖着|纵向/.test(r.text)))
}
function proposal(){
 const r=s.review;
 return head('核对提取结果',btn('backinput','编辑原文','link'))+`<div class="quote">${html(r.text)}</div>
 <div class="sect">${subhead('识别到的要求','<span class="small">仅勾选项进入预览</span>')}
 ${r.groups.map((g,i)=>{
   const k=g.key,q=k==='?',v=g.choices[g.at],label=q?'螺栓孔径':D.name(k);
   const old=k==='holes'?(new Set(s.p.holes).size>1?'多种直径':D.val(k,s.p.holes[0])):q?'':D.val(k,D.get(s.p,k));
   return '<div class="diff"><div class="line"><label class="checkline"><input type="checkbox" data-use="'+i+'" '+(g.use?'checked':'')+'><b>'+label+'</b></label><strong>'+(old&&v?'<span class="small">'+old+' → </span>':'')+(v?D.val(k,v.n):'存在冲突')+'</strong></div>'+
   (g.choices.length>1?g.choices.map((c,j)=>'<label class="opt"><input type="radio" name="ch'+i+'" data-at="'+i+'" value="'+j+'" '+(g.at===j?'checked':'')+'>'+html(c.source)+' · '+D.val(k,c.n)+'</label>').join(''):'<div class="source">原文 · '+html(g.choices[0].source)+'</div>')+
   (q&&g.use?'<p class="help">修改范围尚未说明，请选择。</p><div class="actions">'+['one','all'].map((t,j)=>btn('range',j?'全部 8 孔':D.holeName(r.pick),r.scope===t?'primary':'outlined','data-key="'+t+'"')).join('')+'</div>':'')+'</div>'
  }).join('')||'<p class="help">暂未找到可直接填写的参数。可以保存原话为备注，再到模型页手动设置。</p>'}</div>
 <div class="sect">${subhead('可选建议','<span class="small">不自动采用</span>')}
 ${suggest(r).map(([k,t])=>'<label class="checkline"><input type="checkbox" data-extra="'+k+'" '+(r.extra[k]?'checked':'')+'>'+t+'</label>').join('')||'<span class="small">当前没有其他建议</span>'}
 </div>
 ${r.notes.length?info('保留为备注，需自行核对 · '+html(r.notes.join('，'))):''}
 <p class="small" style="margin-top:9px">原文随本次记录保存。备注不会改变几何。</p>`
}
function reason(c){
 const records=s.notes.slice().reverse();
 for(const rec of records){
   const src=rec.accepted?.find(a=>a.key===c.key||(a.key==='holes'&&c.key.startsWith('#')));
   if(!src)continue;
   const value=src.value===c.to?'':'本次改动覆盖了 '+D.val(c.key,src.value)+' · ';
   return '<div class="source">'+value+html(rec.source)+' · '+html(src.evidence)+'</div>'
 }
 return ''
}
function review(){
 const changes=delta();
 return head('核对本次设计',btn('closeReview',icon('back')+' 继续编辑','link'))+`<p class="sub">${partName()} · 与 ${format(s.versions.length-1)} 对比</p>
 ${quality()}
 <div class="sect">${subhead('本次变更','<span class="badge">'+changes.length+' 项</span>')}
 ${changes.map(c=>'<div class="diff"><div class="line"><b class="label">'+c.title+'</b>'+btn('resetkey','保留原值','link','data-key="'+c.key+'"')+'</div><div class="pair"><span class="from">'+D.val(c.key,c.from)+'</span>'+icon('next')+'<span class="to">'+D.val(c.key,c.to)+'</span></div>'+reason(c)+'</div>').join('')||'<p class="small">尺寸与设置未变化。</p>'}
 ${s.p.holes&&s.p.pcd!==last().p.pcd?info('全部 8 个孔心将向'+(s.p.pcd>last().p.pcd?'外':'内')+'移动 '+D.rnd(Math.abs(s.p.pcd-last().p.pcd)/2)+' mm，请核对装配位置。'):''}
 </div>
 <div class="sect"><details ${changes.length?'':'open'}><summary>完整设计参数</summary>
 ${Object.keys(s.p).map(k=>'<div class="line help"><span>'+D.name(k)+'</span><b>'+(k==='holes'?'见下方孔号':D.val(k,s.p[k]))+'</b></div>').join('')}
 ${s.p.holes?s.p.holes.map((d,i)=>'<div class="line help">'+D.holeName(i)+'<b>Ø'+d+'</b></div>').join(''):''}</details></div>
 <div class="sect">${subhead('需求依据与备注')}
 ${s.notes.slice().reverse().map((n,i)=>'<div class="line"><span class="small">'+html(n.source)+'</span>'+btn('removeNote','移除备注','link','data-id="'+(s.notes.length-1-i)+'"')+'</div><div class="quote">'+html(n.text)+'</div>').join('')||'<span class="small">当前使用示例参数或手动输入。</span>'}</div>
 <p class="small">保存后可从版本记录恢复。导出时再用 SCA 重建并回读 STEP。</p>`
}
function paint(top=true){
 save();const scroll=panel.scrollTop;
 const reviewing=s.review?.mode===s.tab&&!isReview;
 $$('[data-tab]').forEach(b=>{b.classList.toggle('active',s.tab===b.dataset.tab&&!isReview);b.setAttribute('aria-pressed',String(b.classList.contains('active')))});
 $$('[data-part]').forEach(b=>{b.classList.toggle('active',part===b.dataset.part);b.setAttribute('aria-pressed',String(b.classList.contains('active')))});
 $('[data-do=undo]').disabled=!undo.length;$('[data-do=redo]').disabled=!redo.length;
 panel.innerHTML=isReview?review():s.tab==='model'?model():intake();
 const count=delta().length,err=problems().length;
 const msg=err?err+' 处需要处理':dirty()?(count?count+' 项待确认':'有新备注'):'未修改 · '+format(s.versions.length-1);
 const label=isReview?(dirty()?'确认并保存版本':'返回设计'):s.tab==='model'?'核对本次设计':reviewing?'应用到预览':s.tab==='idea'?'整理需求':'提取尺寸';
 foot.innerHTML='<div class="line"><span class="small">'+msg+'</span>'+(dirty()?btn('discard','撤回本轮','link'):'<span class="small">'+(localOK?'本机自动暂存':'本次会话')+'</span>')+'</div>'+btn('primary',label+icon(isReview&&dirty()?'check':'next'),'primary',isReview&&err?'disabled':'');
 panel.scrollTop=top?0:scroll;
 showScene()
}
function readProposals(){
 const type=s.tab,text=s.inputs[type].trim();
 if(!text){note('输入一段描述，或点击下方示例试用。');$('#input').focus();return}
 const parsed=D.parse(text,part,s.pick);
 s.review={mode:type,text,pick:s.pick,groups:parsed.groups.map(g=>({...g,use:true,at:g.choices.length===1?0:-1})),scope:'',notes:parsed.notes,extra:{},options:options()};
 paint()
}
function apply(){
 const r=s.review,tmp=clone(s.p),updates={},accepted=[];
 for(const g of r.groups.filter(x=>x.use)){
   if(g.at===-1)return note('同一参数有多个值，请选用一个或取消勾选。');
   if(g.key==='?'&&!r.scope)return note('请选择只修改一个孔还是全部 8 孔。');
   const k=g.key==='?'?(r.scope==='all'?'holes':'#'+r.pick):g.key;
   const n=g.choices[g.at].n;
   const list=k==='holes'?Array.from({length:8},(_,i)=>'#'+i):[k];
   for(const j of list){
     if(j in updates&&updates[j]!==n)return note('同一孔有矛盾的尺寸，请取消其中一项。');
     updates[j]=n;
   }
   accepted.push({key:k,value:n,evidence:g.choices[g.at].source});
   D.set(tmp,k,n)
 }
 for(const [k,title,n] of suggest(r))if(r.extra[k]){D.set(tmp,k,n);accepted.push({key:k,value:n,evidence:'选用建议 · '+title})}
 const out=Object.keys(tmp).find(k=>D.F[k].length>1&&[tmp[k]].flat().some(v=>v<D.F[k][1]||v>D.F[k][2]));
 if(out)return note(D.name(out)+'超出示例范围 '+D.F[out].slice(1).join('–')+'，请编辑原文或取消勾选。');
 mark();s.p=tmp;s.notes.push({source:r.mode==='idea'?'用户描述':s.filename||'资料摘录',text:r.text,accepted});
 const h=accepted.find(a=>a.key.startsWith('#')||a.key==='holes');
 if(h){s.scope=h.key==='holes'?'all':'one';if(s.scope==='one')s.pick=+h.key.slice(1);s.focus='holes'}
 else if(accepted.length)s.focus=accepted[0].key;
 s.review=null;s.tab='model';paint();
 note(problems().length?'参数已预览，请处理尺寸冲突。':accepted.length?'已应用到预览，可继续核对。':'已保留为设计备注，几何未变。')
}
function setField(k,n){
 if(n===undefined||!Number.isFinite(n)&&typeof n!=='boolean')return;
 mark();
 if(k==='holes'&&s.scope==='one')s.p.holes[s.pick]=n;
 else D.set(s.p,k,n);
 if(k!=='fixed')s.focus=k;
 paint(false)
}
function resetKey(k){mark();if(k==='holes')s.p.holes=clone(last().p.holes);else D.set(s.p,k,clone(D.get(last().p,k)));paint(false)}
function capture(){
 if(problems().length)return;
 if(!dirty()){isReview=false;s.tab='model';paint();return}
 s.versions.push({at:new Date().toLocaleString('zh-CN',{hour12:false}),p:clone(s.p),notes:clone(s.notes)});
 undo=[];redo=[];previous=false;comparing=false;isReview=false;s.tab='model';paint();note('已保存 '+format(s.versions.length-1)+' · 可在版本中回看')
}
function dialog(name,body){
 overlay.innerHTML='<div class="dialog" role="dialog" aria-modal="true" aria-label="'+html(name)+'">'+head(name,busy?'':icoBtn('close','x','关闭'))+body+'</div>';
 overlay.hidden=false;overlay.querySelector('button')?.focus()
}
function close(){if(busy)return;overlay.hidden=true;overlay.innerHTML=''}
function historyDialog(){
 dialog('本机版本','<p class="sub">'+partName()+' · 恢复后将进入预览，不覆盖已保存的版本。</p>'+s.versions.map((v,i)=>{
  let diff=i?D.diff(s.versions[i-1].p,v.p).map(d=>d.title+' '+D.val(d.key,d.to)).join('、')||'更新需求备注':'原始设计';
  return '<div class="diff"><div class="line"><b>'+format(i)+' · '+v.at+'</b>'+btn('restore','恢复到预览','link','data-id="'+i+'"')+'</div><div class="small">'+html(diff)+'</div></div>'
 }).reverse().join('')+'<div class="modal-actions">'+btn('reset','重置此案例','outlined danger')+btn('close','完成','primary')+'</div>')
}
function exportDialog(){
 const bad=problems().length,pending=dirty()||!!s.review;
 let options=btn('json',icon('file')+'<span><b>需求与参数记录</b><small>JSON · 含原话、变更、版本与待处理项</small></span>'+icon('download'),'export');
 if(!bad&&!pending&&up)options=btn('zip',icon('cube')+'<span><b>完整建模包</b><small>STEP、参数化 Python 源码、核对记录和实测报告</small></span>'+icon('download'),'export')+btn('step',icon('download')+'<span><b>STEP 模型</b><small>本机 SCA 重建，并用 OCP 回读核验</small></span>','export')+options;
 let msg=pending||bad?info('还有未处理的预览或提案。先核对当前设计，再导出模型。')+'<div class="actions">'+btn('gotoReview','前往核对','primary')+'</div>':'';
 if(!up)msg+=info('当前为离线预览。运行同目录的 Start.cmd 可启用 SCA 和文档解析。本页可先导出 JSON 记录。');
 dialog('导出 · '+partName(),msg+options)
}
function download(b,ext){const link=document.createElement('a');link.href=URL.createObjectURL(b);link.download=part+'-'+format(s.versions.length-1)+'.'+ext;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),12000)}
async function send(url,body){
 const res=await fetch(url,{method:'POST',body,headers:{'X-Workspace':'sca'}});
 if(!res.ok)throw Error((await res.json()).error||'操作失败');
 return res
}
async function generate(formatType){
 if(busy||dirty()||s.review||problems().length)return;
 busy=true;dialog('正在生成 '+partName(),'<p class="sub">SCA 重建 → 导出 STEP → 独立检查</p><div class="progress"></div><p class="small">正在处理已确认的 '+format(s.versions.length-1)+'，通常需要几秒。</p>');
 try{
   const req={part,params:s.p,decisions:last(),format:formatType};
   const res=await send('/build',JSON.stringify(req));
   const m=JSON.parse(res.headers.get('X-Measured')),blob=await res.blob();
   busy=false;download(blob,formatType);
   dialog('导出检查通过','<div class="quality">'+icon('good')+'<div><b>有效单实体 · '+m.size.map(D.rnd).join(' × ')+' mm</b><div class="small">'+(m.holes?'8 个孔的位置与直径、中心孔径均通过回读。':'已核对外形尺寸和体积。未验证实物装配。')+'</div></div></div><p class="help">已请求下载 '+formatType.toUpperCase()+' 文件。线性尺寸容差 ±0.05 mm。</p><div class="modal-actions">'+btn('close','完成','primary')+'</div>')
 }catch(e){busy=false;dialog('未导出模型','<div class="quote">'+html(e.message)+'</div><p class="small">已保存的设计不受影响。请确认本机服务仍在运行。</p>')}
}
async function loadFile(f){
 if(!f||reading)return;
 if(s.review)return note('请先核对已有提案，或返回原文。');
 if(f.size>12*1024*1024){note('文件需小于 12 MB');return}
 const ext=f.name.split('.').pop().toLowerCase(),target=s;
 reading=true;
 try{
   let t;
   if(['pdf','docx'].includes(ext)){
     if(!up)throw Error('请运行 Start.cmd 开启文档解析，或直接粘贴文字。');
     note('正在本机读取文档…');
     t=(await (await send('/read/'+ext,f)).json()).text;
   }else if(['txt','csv','md','json'].includes(ext))t=await f.text();
   else throw Error('请使用 TXT、MD、CSV、JSON、PDF 或 DOCX 文件。');
   if(!t.trim()||t.length>60000)throw Error('请提供 1 至 60000 个字符的资料。');
   if(target!==s||s.tab!=='docs')return;
   target.inputs.docs=t;target.filename=f.name;target.review=null;paint();note('已读取 '+f.name)
 }catch(e){note(e.message)}finally{reading=false}
}
function changePart(k){
 if(k===part)return;
 part=state.part=k;s=state[k];undo=[];redo=[];isReview=false;comparing=false;previous=false;cam='iso';
 $('#viewTitle').textContent=scene.renderer?'轴测':'平面';paint()
}
function goTab(t){s.tab=t;isReview=false;previous=false;paint()}
function compare(){
 if(!comparing&&!dirty()&&s.versions.length<2){note('调整一个尺寸后，即可切换原版与预览。');return}
 comparing=!comparing;previous=comparing;showScene()
}
const viewnames={iso:'轴测',top:'俯视',front:'正视',side:'右视'};
function camera(k){scene.setCam(k);cam=k;$('#viewTitle').textContent=viewnames[k]}
document.addEventListener('click',async ev=>{
 const b=ev.target.closest('button'),a=b?.dataset.do,d=b?.dataset||{},k=d.key;
 if(a!=='orient')$('#views').hidden=true;
 if(ev.target===overlay){close();return}
 if(!b||b.disabled||busy)return;
 if(d.part)return changePart(d.part);
 if(d.tab)return goTab(d.tab);
 if(d.focus)return focus(d.focus);
 if(d.scope){s.scope=d.scope;s.focus='holes';previous=false;paint(false);return}
 if(d.view)return camera(d.view);
 switch(a){
   case 'undo':revert(undo,redo);break;case 'redo':revert(redo,undo);break;
   case 'compare':compare();break;case 'before':case 'after':previous=a==='before';showScene();break;
   case 'dims':dims=!dims;showScene();break;case 'plus':scene.zoom(1.18);break;case 'minus':scene.zoom(1/1.18);break;
   case 'fit':if(scene.renderer)camera('iso');else scene.zoom(0);break;
   case 'orient':$('#views').hidden=!$('#views').hidden;$('#views').innerHTML=Object.entries(viewnames).map(([id,text])=>'<button data-view="'+id+'">'+text+(cam===id?icon('check'):'')+'</button>').join('');break;
   case 'repair':{const [i,j]=d.id.split(':');const [,fieldK,v]=problems()[i].fix[j];setField(fieldK,v);break}
   case 'resetkey':resetKey(k);break;
   case 'removeNote':mark();s.notes.splice(+d.id,1);paint(false);break;
   case 'history':historyDialog();break;case 'close':close();break;
   case 'restore':{mark();const ver=s.versions[+d.id];s.p=clone(ver.p);s.notes=clone(ver.notes);s.review=null;close();goTab('model');note('已载入 '+format(+d.id)+' 的尺寸和记录');break}
   case 'reset':dialog('重置'+partName()+'？','<p class="sub">清除本机保存的此案例历史、预览和原文。另一个案例不受影响。</p><div class="modal-actions">'+btn('close','取消')+btn('doreset','确认重置','primary')+'</div>');break;
   case 'doreset':s=state[part]=initial(part);undo=[];redo=[];isReview=false;previous=false;comparing=false;close();paint();break;
   case 'discard':mark();s.p=clone(last().p);s.notes=clone(last().notes);s.review=null;isReview=false;previous=comparing=false;paint();break;
   case 'load':$('#upload').click();break;
   case 'example':s.inputs[s.tab]=s.tab==='docs'?docs[part]:examples[part][+d.id];if(s.tab==='docs')s.filename='示例规格';paint();break;
   case 'clear':s.inputs[s.tab]='';if(s.tab==='docs')s.filename='';paint();break;
   case 'backinput':s.review=null;paint();break;
   case 'range':s.review.scope=k;paint(false);break;
   case 'primary':
    if(isReview){capture();break}
    if(s.tab==='model'){if(s.review){s.tab=s.review.mode;note('先处理提取结果，或返回原文撤回提案。')}else isReview=true;previous=false;paint()}
    else if(s.review?.mode===s.tab)apply();else if(s.review){s.tab=s.review.mode;paint();note('请先核对此前提取的内容。')}else readProposals();
    break;
   case 'closeReview':isReview=false;goTab('model');break;
   case 'export':exportDialog();break;
   case 'gotoReview':close();s.tab=s.review?.mode||'model';isReview=!s.review;previous=false;paint();break;
   case 'json':download(new Blob([JSON.stringify({part,...s,changes:delta(),issues:problems()},null,2)],{type:'application/json'}),'json');close();break;
   case 'step':case 'zip':await generate(a);break;
 }
});
document.addEventListener('input',e=>{if(e.target.id==='input'){s.inputs[s.tab]=e.target.value;save()}});
document.addEventListener('change',e=>{
 const t=e.target,d=t.dataset;
 if(t.id==='upload'){loadFile(t.files[0]);t.value='';return}
 if(d.toggle){setField(d.toggle,t.checked);return}
 if(d.num){
   const [,lo,hi]=D.F[d.num],n=t.valueAsNumber;
   if(!Number.isFinite(n)||n<lo||n>hi){note('可填写的范围为 '+lo+'–'+hi);t.value=t.defaultValue;return}
   const k=d.num;
   mark();D.set(s.p,k==='holes'&&s.scope==='one'?'#'+s.pick:k,D.rnd(n));s.focus=k;
   t.value=t.defaultValue=D.rnd(n);save();
   for(const b of document.querySelectorAll('.row'))b.classList.toggle('current',b.dataset.row===k);
   document.querySelectorAll('.quality').forEach(x=>x.remove());panel.insertAdjacentHTML('beforeend',quality());
   const count=delta().length,err=problems().length;
   const msg=err?err+' 处需要处理':dirty()?(count?count+' 项待确认':'有新备注'):'未修改';
   foot.querySelector('.line').innerHTML='<span class="small">'+msg+'</span>'+(dirty()?btn('discard','撤回本轮','link'):'');
   if(k==='holes'&&s.scope==='all')$('#scopehint').textContent='修改孔径将同步到全部 8 个孔。';
   $('[data-do=undo]').disabled=false;$('[data-do=redo]').disabled=true;showScene();return
 }
 if(d.use!==undefined){s.review.groups[+d.use].use=t.checked;paint(false)}
 if(d.at!==undefined){s.review.groups[+d.at].at=+t.value;paint(false)}
 if(d.extra){s.review.extra[d.extra]=t.checked;save()}
});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&!busy){if(!overlay.hidden)close();else if(isReview){isReview=false;paint()}else{$('#views').hidden=true;previous=comparing=false;showScene()}return}
 if(e.target.dataset.num&&e.key==='Enter'){e.target.blur();return}
 if(e.target.closest('input,textarea')||!overlay.hidden||!(e.ctrlKey||e.metaKey))return;
 const k=e.key.toLowerCase();if(['z','y'].includes(k)){e.preventDefault();if(k==='z'&&!e.shiftKey)revert(undo,redo);else revert(redo,undo)}
});
document.addEventListener('dragover',e=>{e.preventDefault()});
document.addEventListener('drop',e=>{e.preventDefault();if(!overlay.hidden)return;if(s.review)return note('请先核对已有提案。');goTab('docs');loadFile(e.dataTransfer.files[0])});
paint();
if(location.protocol==='http:')fetch('/api/status').then(r=>r.json()).then(j=>up=j.app==='sca-alignment').catch(()=>{});
