'use strict';
// A view of proven relationships on this mesh only. Keys deliberately match the
// existing player. Product names, component order and prompt terms aren't capabilities.
function jointActions(mesh,zones,added=[]){
  const a=mesh.assembly||{},solids=new Set((mesh.faces||[]).map(f=>f.component));
  const parts=new Map((a.parts||[]).filter(p=>solids.has(p.id)).map(p=>[p.id,p]));
  const xyz=point=>Array.isArray(point)&&point.length===3&&point.every(Number.isFinite);
  const labels=k=>parts.get(k)?.label||'零件';
  const links=a.interfaces||[],actions=[];
  const center=points=>points?.length?points[0].map((_,i)=>points.reduce((s,p)=>s+p[i],0)/points.length):null;
  const fresh=new Set(added);
  function add(key,kind,verb,title,sentence,ids,point,rel=null){
    const members=[...new Set(ids.filter(id=>parts.has(id)))];
    if(members.length===0&&kind!=='zone')return;
    const anchor=xyz(point)?point:null;
    const recent=members.filter(k=>fresh.has(k)).length;
    const priority=recent?(recent<members.length?2:1):0;
    actions.push({key,kind,verb,title,sentence,members,anchor,priority,rel})
  }
  for(const spin of a.spins||[]){
    const {id,around}=spin,other=links.find(x=>x.a===id);
    if(!parts.has(id)||!parts.has(around)||!xyz(spin.center)||!/^[XYZ]$/.test(spin.axis))continue;
    add('turn:'+id,'spin','试转',labels(id)+'的转动',labels(id)+'绕'+labels(around)+'转动。',[id,around,other?.b,...(spin.carried||[])],spin.center)
  }
  for(const m of a.motions||[]){
    if(!parts.has(m.id)||!m.sequence?.length||!m.sequence.every(s=>parts.has(s.id)&&xyz(s.vector)))continue;
    const link=links.find(x=>x.a===m.id),guide=link?.kind==='guide';
    const many=m.sequence.length>1;
    const lift=m.axis?.endsWith('Z')&&!m.beyond_parent&&m.carried?.length&&['guide','coaxial'].includes(link?.kind);
    const mounts=links.filter(q=>q.kind==='external_support'&&q.driver===m.id);
    const text=many&&lift?'先移开'+labels(m.sequence[0].id)+'，再调节'+labels(m.id)+'的高度。':
        many?'先移动'+labels(m.sequence[0].id)+'，再移动'+labels(m.id)+'。':
        labels(m.id)+(guide?'沿导向移动':'沿装配方向移动')+' '+Number(Math.abs(m.travel).toFixed(2))+' mm。'+
        (mounts.length?'各固定座通过安装孔分别固定，安装面未建模。':'');
    const target=parts.get(m.id);
    add(m.id,'move',lift?'试升降':many?'看拆装':guide?'试拉':'试移',labels(m.id)+(lift?'的升降':many?'的拆装':'的移动'),text,
        [m.id,link?.b,...mounts.flatMap(q=>[q.a,q.b]),...m.sequence.flatMap(x=>[x.id,...(x.carried||[])])],target?.interface,link)
  }
  for(const [index,q] of links.entries()){
    const {a:x,b:y}=q;
    if(!parts.has(x)||!parts.has(y))continue;
    const subject=labels(x),target=labels(y),title=subject+' ↔ '+target;
    if(q.hardware||q.kind==='key'){
      const ids=Object.values(q.hardware||{});
      if(!q.at?.length||!q.at.every(xyz)||!['X','Y','Z'].includes(q.axis)||!ids.every(k=>parts.has(k))||
          ![1,-1].includes(q.sign)||!(q.depth_mm>0)||![x,y].includes(q.entry)||![x,y].includes(q.receiver))continue;
      const verb=q.hardware?'拆开看':'看榫槽';
      add('pair:'+index,'pair',verb,title,title+' · '+q.summary+'。',[x,y,...ids],center(q.at),q);
    }else if(q.kind==='pegs'){
      if(!q.at?.length||!q.at.every(xyz)||!['X','Y','Z'].includes(q.axis)||![x,y].includes(q.peg)||
         ![1,-1].includes(q.sign)||!(q.depth_mm>0&&q.diameter_mm>0&&q.radial_mm>=0)||q.count!==q.at.length)continue;
      const male=q.peg===y?target:subject,female=q.peg===y?subject:target;
      add('pair:'+index,'pair','拆开看',title,male+'上的 '+q.count+' 根圆榫插入'+female+'，用于定位。',[x,y],center(q.at),q);
    }else if(q.kind==='snap_stop'){
      add('joint:'+index,'snap','看卡扣',title,subject+'沿拔出方向会被挡住。',[x,y],parts.get(x)?.interface,q)
    }
  }
  // If the relationship already has a motion, the motion is its primary entry.
  for(const [index,q] of links.entries()){
    if(!parts.has(q.a)||!parts.has(q.b)||q.by&&!parts.has(q.by))continue;
    if(!['guide','coaxial','shared_pin','nested','rest'].includes(q.kind))continue;
    if(actions.some(t=>t.members.includes(q.a)&&t.members.includes(q.b)))continue;
    const title=labels(q.a)+' ↔ '+labels(q.b);
    add('joint:'+index,'contact','看配合',title,title+' · '+q.summary,[q.a,q.b,q.by],parts.get(q.a)?.interface,q)
  }
  zones.forEach((q,i)=>add('zone:'+i,'zone',q.source==='nominal'?'试放':'看净空',q.label,q.label,[],null,q));
  // Keep an explicitly added part first. Otherwise surface the movement of
  // the supported assembly before incidental rotations of small subparts.
  const drivers=new Map();
  for(const m of a.motions||[])if(!m.beyond_parent&&m.carried?.length)drivers.set(m.id,2+m.carried.length/(m.carried.length+1));
  for(const m of a.spins||[])if(m.carried?.length)drivers.set('turn:'+m.id,1+m.carried.length/(m.carried.length+1));
  actions.sort((x,y)=>y.priority-x.priority||(drivers.get(y.key)||0)-(drivers.get(x.key)||0));
  return actions
}

// No per-part actions stored on the model. Project into screen space after camera,
// selection or layout changes. On a crowded canvas the part list remains usable.
function jointNavigation(play){
  const node=id=>document.getElementById(id),stage=node('stage'),canvas=node('view'),start=node('tryAssembly');
  const layer=node('jointHints'),menu=node('jointMenu'),rows=node('jointRows');
  const rail=document.createElement('button');
  rail.type='button';rail.id='relatedJoints';rail.hidden=true;
  const short=s=>s.length>9?s.slice(0,8)+'…':s;
  function groupName(items){
    if(items.length===1)return items[0].verb;
    if(items.every(t=>t.kind==='zone'))return items.every(t=>t.verb===items[0].verb)?items[0].verb:'试放与净空';
    if(items.every(t=>['move','spin'].includes(t.kind)))return '全部动作';
    return items.some(t=>t.kind==='zone')?'查看与试装':'全部连接';
  }
  let source=null,all=[],focus='',related=[],raf=0,choices=[],origin=null,quiet=false,hook=null;
  const showAll=()=>!menu.hidden;
  const current=()=>sel?.component||(partBar.name()?partBar.current()?.component:'')||'';
  const label=k=>source?.assembly?.parts?.find(x=>x.id===k)?.label||'';
  const shown=()=>!node('testFit').hidden;
  const iconFor=t=>t.kind==='spin'?'undo':t.kind==='move'?'arrow':t.kind==='zone'?'target':'layers';
  function button(t,local=false){
    const b=document.createElement('button');
    b.type='button';b.dataset.connection=t.key;
    const counterpart=focus&&t.members.find(k=>k!==focus);
    const detail=local&&counterpart&&t.kind==='pair'?'与'+short(label(counterpart))+'的连接':
      local&&['move','spin'].includes(t.kind)?t.verb+short(label(t.members[0])):t.verb;
    b.innerHTML=icon(iconFor(t))+'<span>'+E(detail)+'</span>';
    b.setAttribute('aria-label',t.verb+' · '+t.title);
    b.title=t.verb+' · '+t.title;
    b.onclick=e=>{e.stopPropagation();invoke(t,b)};
    return b
  }
  function invoke(t,from){
    if(!all.includes(t)||!source)return;
    const viaMenu=menu.contains(from),viaChat=!!from?.closest('.chat-joint');
    const previous=viaMenu?origin:from;
    const local=previous===rail||layer.contains(previous)&&!!focus;
    dismiss();partBar.dismiss();
    if(viaChat){
      if(!node('libraryPanel').hidden)return;
      document.body.classList.toggle('see-work',innerWidth<=850);
      document.body.classList.remove('chat-focus');
    }
    quiet=true;if(!focus)layer.hidden=true;play(t,previous,local?related:null);
  }
  function dismiss(back=false){
    menu.hidden=true;rows.replaceChildren();rail.setAttribute('aria-expanded','false');
    start.setAttribute('aria-expanded',String(shown()));
    if(back&&origin?.isConnected)origin.focus({preventScroll:true});
    origin=null
  }
  function menuFor(from,local){
    const items=local?related:all;
    if(!items.length)return;
    if(items.length===1)return invoke(items[0],from);
    if(!menu.hidden&&origin===from)return dismiss(true);
    origin=from;
    node('jointHeading').textContent=local?label(focus)+'的连接':groupName(items);
    const ordered=local||!focus?items:[...related,...all.filter(t=>!related.includes(t))];
    rows.replaceChildren();
    for(const t of ordered){
      const b=button(t);b.className='joint-row';
      const name=document.createElement('strong');name.textContent=t.title;b.prepend(name);
      if(t.rel?.hardware)b.querySelector('span').textContent=t.rel.summary.split(' · ')[0];
      if(related.includes(t))b.classList.add('relevant');
      if(shown()&&node('fitPart').value===t.key)b.setAttribute('aria-current','true');
      rows.append(b)
    }
    menu.hidden=false;menu.classList.toggle('by-part',local);
    origin.setAttribute('aria-expanded','true');
    rows.scrollTop=0;rows.firstChild.focus({preventScroll:true})
  }
  function syncReply(){
    const slots=[...document.querySelectorAll('.chat-joint')];
    const primary=all[0];
    const offer=primary&&(primary.kind!=='zone'||source?.criteria?.required?.rows?.includes(primary.rel));
    const slot=source?.step&&offer?slots.findLast(b=>b.dataset.fitBuild===active()?.build):null;
    if(hook===slot&&slot?.childElementCount)return;
    for(const old of slots){old.hidden=true;old.replaceChildren()}
    hook=slot;
    if(!slot)return;
    const scroller=slot.closest('.is-chat');
    const pinned=scroller&&scroller.scrollHeight-scroller.scrollTop-scroller.clientHeight<52;
    const t=all[0],msg=document.createElement('span');
    msg.textContent=t.sentence;
    slot.append(msg,button(t));slot.hidden=false;
    if(pinned)scroller.scrollTop=scroller.scrollHeight
  }
  function pick(){
    focus=current();
    related=focus?all.filter(t=>t.members.includes(focus)):[];
    const list=node('partList');
    if(list){
      const selected=list.querySelector('[aria-pressed=true].part-entry');
      if(selected&&rail.previousElementSibling!==selected)selected.after(rail);
      rail.hidden=!focus||!related.length;
      if(!rail.hidden){
        const detail=related.length===1?related[0].verb:'相关连接';
        rail.innerHTML=icon(related.length===1?iconFor(related[0]):'layers')+'<span>'+E(detail)+'</span>';
        rail.setAttribute('aria-label',label(focus)+' · '+detail);
        if(list.clientHeight&&rail.offsetTop+rail.offsetHeight>list.scrollTop+list.clientHeight)
          list.scrollTop=rail.offsetTop+rail.offsetHeight-list.clientHeight
      }
    }
    const targets=focus?related.slice(0,2):quiet?[]:all.slice(0,1);
    layer.replaceChildren();choices=[];
    for(const t of targets){
      if(!t.anchor)continue;
      const mark=document.createElement('div');mark.className='joint-point';
      const track=document.createElement('i');
      const b=button(t,targets.length>1);
      mark.append(track,b);layer.append(mark);choices.push({mark,track,b,t});
    }
    layer.hidden=!choices.length;schedule();
  }
  function refresh(){
    if(!source)return;
    if(focus!==current()||!rail.isConnected&&node('partList')){
      dismiss();pick()
    }
    syncReply();schedule()
  }
  function layout(){
    raf=0;
    if(!choices.length||!source||shown()||!viewer||!canvas.clientWidth)return;
    const W=canvas.clientWidth,H=canvas.clientHeight,dx=canvas.offsetLeft,dy=canvas.offsetTop;
    const taken=[];
    const rc=canvas.getBoundingClientRect();
    for(const el of stage.querySelectorAll('#handles button,#magnify,#quickEdit,#pick,#surfaceNote,#partNav,#toolbar,#status')){
      if(!el.offsetWidth||!el.offsetHeight)continue;
      const r=el.getBoundingClientRect();
      taken.push([r.left-rc.left,r.top-rc.top,r.right-rc.left,r.bottom-rc.top])
    }
    const collides=(x,y,w,h)=>taken.some(([l,t,r,b])=>l<x+w+7&&x<r+7&&t<y+h+7&&y<b+7);
    for(const {mark,b,track,t} of choices){
      const [x,y]=viewer.project(t.anchor);
      const other=choices.length===2&&choices.find(c=>c.t!==t);
      const lower=other&&y>viewer.project(other.t.anchor)[1];
      mark.hidden=true;
      if(!Number.isFinite(x+y)||x<7||x>W-7||y<7||y>H-7||collides(x-3,y-3,6,6))continue;
      mark.hidden=false;
      const w=b.offsetWidth,h=b.offsetHeight;
      if(!w||!h)continue;
      let placed=false;
      const side=x<W/2?-1:1;
      for(const sign of [side,-side]){
        const offset=Math.max(28,Math.min(W*.14,118,(sign<0?x:W-x)-w-14));
        const end=x+sign*offset,left=sign>0?end:end-w;
        if(left<7||left+w>W-7)continue;
        for(const delta of lower?[29,73,0,-25,-69]:[-25,-69,0,29,73]){
          const top=y+delta-h/2;
          if(top<8||top+h>H-9||collides(left,top,w,h))continue;
          const a=Math.atan2(delta,sign*offset);
          mark.style.transform='translate('+(dx+x)+'px,'+(dy+y)+'px)';
          track.style.width=Math.hypot(offset,delta)+'px';
          track.style.transform='rotate('+a+'rad)';
          b.style.transform='translate('+(left-x)+'px,'+(top-y)+'px)';
          taken.push([left,top,left+w,top+h]);placed=true;break
        }
        if(placed)break
      }
      mark.hidden=!placed
    }
  }
  function schedule(){if(!raf&&choices.length)raf=requestAnimationFrame(layout)}
  function hide(){
    source=null;choices=[];related=[];all=[];focus='';
    dismiss();rail.remove();layer.replaceChildren();layer.hidden=true;
    if(hook){hook.hidden=true;hook.replaceChildren();hook=null}
  }
  function show(mesh,items){
    hide();source=mesh;all=items;
    quiet=changed();
    if(all.length){
      start.textContent=groupName(all);
      start.title=all.length===1?all[0].title:all.every(t=>t.kind==='zone')?'选择要查看的范围':'按部件查看连接与可用动作';
      start.setAttribute('aria-label',start.textContent+' · '+start.title);
    }else start.removeAttribute('aria-label');
    pick();syncReply()
  }
  function quieter(){
    if(focus||quiet||!choices.length)return;
    quiet=true;layer.hidden=true;choices=[]
  }
  rail.onclick=e=>{e.stopPropagation();menuFor(rail,true)};
  node('jointClose').onclick=()=>dismiss(true);
  menu.onclick=e=>e.stopPropagation();
  node('view').addEventListener('wheel',quieter,{capture:true,passive:true});
  node('view').addEventListener('pointermove',e=>{if(e.buttons)quieter()});
  document.addEventListener('pointerdown',e=>{
    if(!menu.hidden&&!menu.contains(e.target)&&!start.contains(e.target)&&!rail.contains(e.target))dismiss();
  },true);
  menu.addEventListener('keydown',e=>{
    if(!['ArrowUp','ArrowDown','Home','End'].includes(e.key))return;
    const list=[...rows.children],i=list.indexOf(document.activeElement);
    const j=e.key==='Home'?0:e.key==='End'?list.length-1:(i+(e.key==='ArrowUp'?-1:1)+list.length)%list.length;
    e.preventDefault();list[j]?.focus()
  });
  return {show,hide,refresh,schedule,quieter,showAll,dismiss,
    browse:()=>menuFor(start,false),get items(){return all}}
}
