'use strict';
// Keep the strip, the part selector and the 3D surface on the same parameter IDs.
const partBar=(()=>{
  let activeName='',hoverName='',folded=false,thumbs=null,thumbSource=null,lastParts=null;
  let areas=new WeakMap();
  const lookups=new WeakSet();
  const measuredBoxes=new WeakMap(),recent=new Map(),client=crypto.randomUUID();
  let serial=0;
  const all=()=>state?.controls?.parts||[];
  const current=()=>all().find(g=>g.label===activeName)||all()[0];
  const name=()=>current()===all()[0]?'':current()?.label||'';
  const available=()=>all().length>1;
  const focused=()=>name()?current().ids:[];
  const has=(g,id)=>!!id&&g?.ids.includes(id);

  function select(label){
    const g=all().find(g=>g.label===label);
    activeName=g&&g!==all()[0]?g.label:'';
    hoverName='';dismiss()
  }
  function resolve(id,prefer=''){
    if(!id)return;
    const preferred=all().find(g=>g.label===prefer);
    if(has(preferred,id))select(prefer);
    else if(!has(current(),id)){
      const containing=all().find(g=>has(g,id));
      select(containing?.label||'')
    }
  }
  function reset(project=false){
    hoverName='';thumbs=thumbSource=lastParts=null;areas=new WeakMap();
    if(project){activeName='';folded=false}
    hide()
  }
  function hide(){
    $('#partNav').hidden=true;
    $('#stage').classList.remove('parts-visible');hoverName='';dismiss()
  }
  function dismiss(){
    $('#partGrid').hidden=true;
    $('#partNav').classList.remove('opened');
    $('#partNav [data-a="toggleParts"]')?.setAttribute('aria-expanded','false')
  }

  // STEP has its own measured mesh. Keep the optional part hints separate
  // so they cannot drive validation, dimensions or saved geometry.
  function cache(key,hint){
    recent.set(key,hint);
    if(recent.size>12)recent.delete(recent.keys().next().value)
  }
  function remember(data,values){
    if(data?.step||data?.conflict||!data?.boxes||!available())return;
    const key=stamp(values);
    cache(key,{boxes:data.boxes,bounds:data.bounds,actual:data.actual})
  }
  function stamp(values){
    const d=active().design;
    return JSON.stringify([state.id,d.parameters.map(p=>[p.id,values[p.id]??p.value,p.unit]),d.features.map(f=>[f.id,f.expr]),d.components])
  }
  function attach(data,hint){
    if(!hint?.boxes||hint.conflict||!data.bounds||!hint.bounds||
       !data.bounds.every((v,i)=>Math.abs(v-hint.bounds[i])<.01)||
       !(Math.abs(data.actual?.volume-hint.actual?.volume)<=Math.max(.001,Math.abs(data.actual?.volume)*.00001)))return false;
    measuredBoxes.set(data,hint.boxes);areas.delete(data);return true
  }
  function locate(data,done){
    if(!data?.step||data.conflict||!available()||measuredBoxes.has(data)||lookups.has(data)||!active()?.report?.pair?.ok)return;
    const key=stamp({});
    if(attach(data,recent.get(key)))return;
    // A cold STEP only needs an extra local lookup when a part is requested
    // and it cannot already be identified from a measured bore.
    if(!(name()||hoverName)||all().slice(1).every(g=>map(data)?.groups.has(g.label)))return;
    const {id,revision}=state;
    lookups.add(data);
    api('sketch',{id,revision,client,sequence:++serial,values:{},regions_only:true}).then(hint=>{
      if(state?.id!==id||state.revision!==revision||!attach(data,hint))return;
      cache(key,hint);
      done()
    }).catch(()=>{ /* The measured model stays fully usable with text labels. */ })
  }

  // Feature bounds come from the native preview. Only accept a face fully
  // contained by a solid-sized, local region of exactly one part.
  function map(data){
    if(!data||data.conflict||!available())return null;
    if(areas.has(data))return areas.get(data);
    const regions=[],out={index:new Map(),groups:new Map(),panels:new Map(),regions},tol=.002;
    if(data.assembly&&data.faces?.every(f=>f.component)){
      const known=new Map(all().filter(g=>g.component).map(g=>[g.component,g.label]));
      for(const face of data.faces){
        const label=known.get(face.component);
        if(!label)continue;
        out.index.set(face.id,label);
        if(!out.groups.has(label))out.groups.set(label,[]);
        out.groups.get(label).push(face.id)
      }
      if(out.groups.size){areas.set(data,out);return out}
    }
    const featureBoxes=data.boxes||measuredBoxes.get(data);
    for(const group of all().slice(1)){
      const boxes=group.features.map(k=>featureBoxes?.[k]).filter(b=>b?.length===6&&
        [0,1,2].every(i=>b[i+3]-b[i]>tol)&&data.bounds?.some((x,i)=>Math.abs(x-b[i])>tol));
      if(boxes.length)regions.push([group,boxes])
    }
    if(regions.length){
      for(const face of data.faces||[]){
        const b=face.bbox;if(!b)continue;
        const hits=regions.filter(([,boxes])=>boxes.some(r=>[0,1,2].every(i=>b[i]>=r[i]-tol&&b[i+3]<=r[i+3]+tol)));
        if(!hits.length&&face.type==='平面'&&face.count<600){
          const axis=[0,1,2].find(i=>b[i+3]-b[i]<tol);
          if(axis==null)continue;
          const patches=regions.map(([g,bs])=>[g.label,bs.filter(r=>
            (Math.abs(r[axis]-b[axis])<tol||Math.abs(r[axis+3]-b[axis])<tol)&&
            [0,1,2].every(i=>i===axis||Math.min(r[i+3],b[i+3])-Math.max(r[i],b[i])>tol))]).filter(([,bs])=>bs.length);
          if(patches.length>1)for(const [label,bs] of patches){
            if(!out.panels.has(label))out.panels.set(label,new Map());
            out.panels.get(label).set(face.id,bs)
          }
        }
        if(hits.length!==1)continue;
        const label=hits[0][0].label;
        out.index.set(face.id,label);
        if(!out.groups.has(label))out.groups.set(label,[]);
        out.groups.get(label).push(face.id)
      }
    }
    if(!regions.length&&data.step){
      // Older saved projects often have verified bores but no feature bounds.
      const params=active()?.design?.parameters||[];
      for(const face of data.faces||[]){
        if(face.type!=='内圆柱面'||!face.diameter)continue;
        const ids=params.filter(p=>p.unit==='mm'&&/diameter|直径|孔径|内径|⌀|Ø/i.test(p.id+p.label)&&Math.abs(p.value-face.diameter)<.002).map(p=>p.id);
        const owners=all().slice(1).filter(g=>ids.some(k=>g.ids.includes(k)));
        if(owners.length!==1)continue;
        const label=owners[0].label;
        out.index.set(face.id,label);
        if(!out.groups.has(label))out.groups.set(label,[]);
        out.groups.get(label).push(face.id)
      }
    }
    areas.set(data,out);return out
  }
  function partFor(face,data,point){
    const links=face&&map(data);
    if(!links)return '';
    const label=links.index.get(face.id);
    if(label||!point||face.type!=='平面')return label||'';
    // One planar face may span several fused components. Prefer the local part
    // only for a unique hit on its boundary. Never pass that as a face lock.
    const hits=links.regions.filter(([,boxes])=>boxes.some(b=>
      point.every((v,i)=>v>=b[i]-.002&&v<=b[i+3]+.002)&&
      point.some((v,i)=>Math.abs(v-b[i])<.002||Math.abs(v-b[i+3])<.002)));
    return hits.length===1?hits[0][0].label:''
  }
  function highlight(data,label=hoverName||name()){
    if(!label||label===all()[0]?.label)return null;
    const links=map(data),ids=links?.groups.get(label);
    return ids?.length?{ids,panels:links.panels.get(label),label}:null
  }
  function render(enabled){
    const nav=$('#partNav');
    if(!enabled||!available()){hide();return}
    if(lastParts!==all()){
      lastParts=all();areas=new WeakMap();thumbs=thumbSource=null;
      nav.innerHTML='<div class="part-title"><span>部件</span>'+
        btn('foldParts',icon('layout'),'quiet','title="收起部件" aria-label="收起部件"')+'</div>'+
        btn('toggleParts',icon('layers')+'<span></span>'+icon('down'),'part-toggle','aria-expanded="false" aria-controls="partList"')+
        '<div id="partList">'+all().map((g,i)=>btn('choosePart',
          '<span class="part-label">'+E(g.label)+(g.retained?' · 保留':'')+'</span><i class="part-dot" hidden></i>',
          'part-entry','data-idx="'+i+'" aria-pressed="false" title="'+E(g.label)+'"')).join('')+'</div>'
    }
    nav.hidden=false;
    nav.classList.toggle('folded',folded);
    $('#stage').classList.toggle('parts-visible',!folded);
    const label=current()?.label;
    $('#partNav .part-toggle span').textContent=label;
    for(const b of $$('#partList .part-entry')){
      const g=all()[+b.dataset.idx],selected=g.label===label;
      b.setAttribute('aria-pressed',String(selected));
      if(selected){
        const list=b.parentElement;
        if(b.offsetTop<list.scrollTop||b.offsetTop+b.offsetHeight>list.scrollTop+list.clientHeight)
          list.scrollTop=b.offsetTop-(list.clientHeight-b.offsetHeight)/2
      }
    }
    update()
  }
  function update(){
    if($('#partNav').hidden)return;
    for(const dot of $$('#partList .part-dot')){
      const g=all()[+dot.parentElement.dataset.idx];
      const changed=g?.ids.some(k=>Object.hasOwn(edits,k));
      dot.hidden=!changed;
      dot.parentElement.setAttribute('aria-label',g.label+(changed?'，已手调':''))
    }
  }
  function illustrate(data){
    if(thumbSource||!available()||!data||data.conflict||$('#partNav').hidden)return;
    const links=map(data)?.groups;
    if(!links||all().length>8||!all().slice(1).every(g=>links.get(g.label)?.length))return;
    thumbSource=data;
    thumbs=viewer?.partImages?.(all().map((g,i)=>i?highlight(data,g.label):null));
    if(!thumbs)return;
    for(const b of $$('#partList .part-entry')){
      const img=new Image();img.alt='';img.src=thumbs[+b.dataset.idx];b.prepend(img)
    }
  }
  function toggle(){
    const nav=$('#partNav');
    if(folded){folded=false;render(true)}
    if(getComputedStyle($('#partNav .part-toggle')).display!=='none'){
      const open=nav.classList.toggle('opened');
      $('#partNav .part-toggle').setAttribute('aria-expanded',String(open))
    }
  }
  function fold(){folded=true;dismiss();render(true)}
  function more(picker){
    const el=$('#partGrid'),g=current();
    if(!g)return;
    if(!el.hidden){dismiss();return}
    dismiss();
    el.innerHTML='<div class="part-grid-heading"><b>'+E(g.label)+'尺寸</b>'+
        btn('catalog',icon('search')+'全部尺寸','link')+btn('moreDials',icon('x'),'quiet','aria-label="收起部件尺寸"')+'</div>'+
        '<div class="part-grid-items">'+g.ids.map(k=>active().design.parameters.find(p=>p.id===k)).filter(Boolean).map(p=>picker(p,true)).join('')+'</div>';
    el.hidden=false
  }
  function setup(changed){
    const nav=$('#partNav');
    const preview=(target)=>{
      const zone=target?.closest?.('.part-entry');
      const next=zone?all()[+zone.dataset.idx]?.label||'':'';
      if(hoverName===next)return;
      hoverName=next;changed()
    };
    nav.addEventListener('pointerover',e=>{if(e.pointerType!=='touch')preview(e.target)});
    nav.addEventListener('pointerleave',()=>preview(null));
    nav.addEventListener('focusin',e=>{if(e.target.matches(':focus-visible'))preview(e.target)});
    nav.addEventListener('focusout',()=>preview(null));
    nav.addEventListener('keydown',e=>{
      if(!e.target.matches('.part-entry')||!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;
      const buttons=$$('#partList .part-entry'),i=buttons.indexOf(e.target);
      const j=e.key==='Home'?0:e.key==='End'?buttons.length-1:(i+(/Up|Left/.test(e.key)?-1:1)+buttons.length)%buttons.length;
      e.preventDefault();buttons[j].focus()
    })
  }
  const open=()=>!$('#partGrid').hidden||$('#partNav').classList.contains('opened');
  return {remember,locate,all,current,name,focused,select,resolve,hide,reset,render,update,illustrate,partFor,highlight,setup,dismiss,toggle,fold,open,more}
})();
