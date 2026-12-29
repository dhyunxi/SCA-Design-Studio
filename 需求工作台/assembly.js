'use strict';
// Playback is a view of the measured geometry. It never writes trial parameters or transforms.
const assemblyPlayer=(()=>{
  const node=id=>document.getElementById(id);
  const start=node('tryAssembly'),box=node('testFit'),part=node('fitPart'),play=node('fitPlay'),
        slider=node('fitRange'),caption=node('fitText'),position=node('fitPosition');
  const toggleGauge=node('toggleGauge'),focusJoint=node('fitFocus');
  let current=null,route=null,frame=0,at=0,plugin=null,zones=[],returnTo=null,refitting=null;
  const nav=jointNavigation(show);
  // Prioritise full stated dimensions, not small diagnostic probes or alternative branches.
  // Only show the zones evaluated on this mesh. Never reuse a stale location from a prior turn.
  function gauges(mesh,hasParts){
    const tested=r=>r?.state==='pass'&&!r.option&&['clear_box','clear_cylinder','clear_ring'].includes(r.kind)&&
      /^[XYZ]$/.test(r.axis)&&Array.isArray(r.resolved)&&r.resolved.length===(r.kind==='clear_cylinder'?5:6)&&r.resolved.every(Number.isFinite);
    const required=(mesh?.criteria?.required?.rows||[]).filter(tested);
    const original=required.filter(r=>r.source==='nominal');
    if(original.length)return original;
    if(required.length)return required;
    if(hasParts)return [];
    return (mesh?.criteria?.suggested?.rows||[]).filter(tested).slice(0,4)
  }
  function regionSize(row){
    const a=row.resolved,fmt=n=>String(Number(n.toFixed(3)));
    if(row.kind==='clear_box')return [0,1,2].map(i=>fmt(a[i+3]-a[i])).join(' × ')+' mm';
    if(row.kind==='clear_ring')return '内外径 '+fmt(2*a[3])+' / '+fmt(2*a[4])+' mm，宽 '+fmt(a[5])+' mm';
    return 'Ø'+fmt(2*a[3])+' × '+fmt(a[4])+' mm'
  }
  function gaugeVisible(show){
    toggleGauge.setAttribute('aria-pressed',String(show));
    toggleGauge.textContent=show?'隐藏范围':'显示范围';
    plugin?.showGauge(show)
  }
  toggleGauge.onclick=()=>gaugeVisible(toggleGauge.getAttribute('aria-pressed')!=='true');
  function name(k){return current?.assembly.parts.find(p=>p.id===k)?.label||'零件'}
  function icon(running){
    const label=running?'暂停':route?.inspection?(at>.98?'合拢查看':'分开查看'):'播放装配动作';
    play.setAttribute('aria-label',label);play.title=label;
    play.classList.toggle('paused',running);
    play.innerHTML=running?'<svg viewBox="0 0 16 16"><path d="M5 3v10m6-10v10" stroke="currentColor" stroke-width="3"/></svg>':'<svg viewBox="0 0 16 16"><path d="M4 2 L14 8 L4 14 Z" fill="currentColor"/></svg>';
  }
  function stop(){cancelAnimationFrame(frame);frame=0;icon(false)}
  function seek(t){
    if(!route||box.hidden)return;
    at=Math.max(0,Math.min(1,t));
    slider.value=Math.round(at*1000);
    plugin.seekTravel(at);
    const path=route.sequence,n=path.length,i=Math.min(n-1,Math.floor(at*n)),step=path[i],progress=at*n-i;
    if(route.inspection){
      position.textContent=at===0?'已合拢':at===1?'已分开':Math.round(at*100)+'%';
      if(!frame)icon(false);
      return
    }
    const followers=(step.carried||[]).map(name);
    const withParts=followers.length>3?followers.length+' 个部件':followers.join('、');
    caption.title=followers.length>3?'随动部件　'+followers.join('、'):'';
    if(step.spin){
      const limit=Math.abs(step.spin.degrees??360);
      position.textContent=Math.round(progress*limit)+' / '+limit+'°';
      if(step.spin.sampled){
        const together=followers.length?'带着'+withParts+'，':'';
        caption.textContent=together+'绕'+name(step.spin.around)+'转动 · 抽查 '+step.spin.angles.length+' 个角度，未验证全程';
        caption.title=[caption.title,'已查角度 '+step.spin.angles.map(x=>Math.abs(x)+'°').join('、')].filter(Boolean).join('　');
        return
      }
      caption.textContent='与'+name(step.spin.around)+'的径向间隙 '+step.spin.radial_mm+' mm · 白线为角度标记';
      return
    }
    const length=Math.hypot(...step.vector);
    position.textContent=Number((progress*length).toFixed(1))+' / '+Number(length.toFixed(1))+' mm';
    const clearance=(current.assembly.coaxial||[]).filter(q=>q.shaft===step.id||q.bore===step.id);
    const gap=clearance.length?' · 最小径向间隙 '+Math.min(...clearance.map(q=>q.radial_mm))+' mm':'';
    const guide=path.map(x=>name(x.id)).join(' → ');
    const stage=n>1?(i+1)+'/'+n+'  '+name(step.id)+'　':'';
    const status=!current.step?'临时试算':route.sampled?'分段抽查，未验证全部位置':route.beyond_parent?'全程未发现干涉':'所示行程未发现干涉';
    const carried=followers.length?'与'+withParts+'一起移动 · ':'';
    const message=carried+(n===1?status+gap:stage+(at>=1?status+gap:guide));
    if(caption.textContent!==message)caption.textContent=message;
  }
  const reduced=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
  function separate(target,done){
    stop();
    const from=at,begin=performance.now(),duration=(target?410:270)*Math.abs(target-from);
    if(reduced()||duration<15){seek(target);done?.();return}
    icon(true);
    const tick=now=>{
      if(box.hidden||!route?.inspection||!plugin){stop();return}
      const r=Math.min(1,Math.max(0,(now-begin)/duration));
      seek(from+(target-from)*r*r*(3-2*r));
      if(r>=1){stop();done?.()}else frame=requestAnimationFrame(tick)
    };
    frame=requestAnimationFrame(tick)
  }
  function toggle(){
    if(!route)return;
    if(frame){stop();return}
    if(route.inspection)return separate(at>.98?0:1);
    if(at>=.999)seek(0);
    const begin=performance.now(),origin=at,duration=1800*route.sequence.length;
    icon(true);
    const tick=now=>{
      if(box.hidden||!route||!plugin){stop();return}
      seek(origin+(now-begin)/duration);
      if(at>=1)stop();else frame=requestAnimationFrame(tick)
    };
    frame=requestAnimationFrame(tick)
  }
  function finish(){
    if(route?.inspection&&at>0)return separate(0,()=>close(true));
    close(true)
  }
  function close(focus=false,keepView=false){
    stop();
    if(box.hidden)return;
    box.hidden=true;toggleGauge.hidden=true;node('jointDetail').hidden=true;node('stage').classList.remove('fit-open');
    start.setAttribute('aria-expanded','false');
    plugin?.endTravel(false,keepView);route=null;plugin=null;
    const back=returnTo;returnTo=null;
    if(focus){
      surface.feedback();
      (back?.isConnected&&back.offsetWidth?back:start).focus({preventScroll:true})
    }
  }
  function hide(){node('stage').classList.remove('fit-pending');close();nav.hide();start.hidden=true;current=null;zones=[]}
  function offer(mesh,allowed,waiting=false){
    if(waiting&&current&&mesh===current&&box.hidden){
      nav.dismiss();node('stage').classList.add('fit-pending');
      return
    }
    node('stage').classList.remove('fit-pending');
    if(!allowed||!mesh||mesh.conflict){hide();return}
    if(current===mesh){nav.refresh();return}
    close();
    const assembled=mesh.assembly?.parts?.length>1&&mesh.faces?.length&&mesh.faces.every(f=>f.component);
    zones=gauges(mesh,assembled);
    if(!assembled&&!zones.length){hide();return}
    current=mesh;start.hidden=false;
    start.textContent='看部件';start.title='单独查看每个部件';
    const added=state?.added_components||state?.previews?.find(x=>x.current)?.added_components||[];
    nav.show(mesh,jointActions(assembled?mesh:{},zones,added));
    // A local swap belongs to this project and this pair. Reopen it on the verified candidate.
    if(refitting&&state?.id!==refitting.project)refitting=null;
    if(refitting&&mesh.step&&!working()&&!oldView){
      const {basis,a,b}=refitting;
      if(state.error||active()?.build!==basis){
        const item=nav.items.find(t=>t.rel?.a===a&&t.rel?.b===b);
        const related=active()?.trace?.joint_change?.prior===basis;
        refitting=null;
        if(item&&(related||state.error))requestAnimationFrame(()=>{
          if(current===mesh&&!working()&&box.hidden){
            show(item);
            if(state.error){
              const note=document.createElement("div");note.id="jointError";note.setAttribute("role","status");
              note.textContent=state.error;box.append(note)
            }
          }
        })
      }
    }
  }
  function connectionPicker(pair){
    const d=active()?.design,policy=d?.interface_policy;
    if(!current?.step||oldView||!policy?.auto||policy.locked||d.retained?.length||Object.keys(edits).length||
       !d.joinery?.pairs?.some(q=>q.a===pair.a&&q.b===pair.b))return;
    const basis=active().build;
    const details=document.createElement('section'),change=document.createElement('button');
    const standard={bolt:'螺栓和螺母',cap:'内六角螺钉',flat:'沉头螺钉',flatbolt:'沉头螺栓和螺母',slot:'长圆孔和螺栓',rivet:'铆接'};
    const opts={auto:'按空间选择',...(!(policy.exact_parts||policy.selection?.integral)?standard:{}),pegs:'圆榫和孔',key:'方榫和槽'};
    change.id='changeJoint';change.type='button';change.textContent='换接头';
    change.setAttribute('aria-controls','jointChoice');change.setAttribute('aria-expanded','false');
    details.id='jointChoice';details.hidden=true;
    const make=(name,rows,value)=>{
      const item=document.createElement('label'),input=document.createElement('select');
      item.textContent=name;input.setAttribute('aria-label',name);
      for(const [k,label] of Object.entries(rows))input.add(new Option(label,k));
      if(Object.hasOwn(rows,value))input.value=value;
      item.append(input);details.append(item);return input
    };
    const mode=make('连接方式',opts,pair.kind);
    const gauge=make('直径',{'':'自动',...Object.fromEntries([3,4,5,6,8,10].map(n=>['M'+n,'M'+n]))},pair.metric?.replace('Ø','M'));
    const grade=make('过孔间隙',{Normal:'普通',Close:'较紧',Loose:'较宽'},pair.grade);
    const submit=document.createElement('button');
    submit.type='button';submit.textContent='试装';details.append(submit);
    const local=document.createElement('span');
    local.textContent=pair.hardware&&pair.count>1?'同时试换这 '+pair.count+' 组，试装后可撤回。':'只试换这一处。其他接头保持原样，试装后可撤回。';details.append(local);
    function fields(){
      const plain=!Object.hasOwn(standard,mode.value);
      gauge.parentElement.hidden=grade.parentElement.hidden=plain;
      for(const option of gauge.options)option.textContent=option.value?option.value.replace('M',mode.value==='rivet'?'Ø':'M'):'自动';
    }
    mode.onchange=fields;fields();
    change.onclick=()=>{
      node('jointError')?.remove();
      if(node('jointSpec')&&!node('jointSpec').hidden)caption.querySelector('.spec-trigger')?.click();
      details.hidden=!details.hidden;change.setAttribute('aria-expanded',String(!details.hidden));
      if(!details.hidden)mode.focus({preventScroll:true})
    };
    submit.onclick=async()=>{
      if(submit.disabled||basis!==active()?.build||working())return;
      submit.disabled=true;
      refitting={project:state.id,basis,a:pair.a,b:pair.b};
      try{
        await act('build',{basis,mode:'compare',joint_change:{a:pair.a,b:pair.b,kind:mode.value,metric:gauge.value,fit:grade.value}})
      }catch(e){refitting=null;notify(e.message)}finally{submit.disabled=false}
    };
    node('closeFit').before(change);box.append(details)
  }
  function explainJoint(pair,move){
    const context=(current.step?'':'试算 · ')+(move.offset?'错开示意':'分解示意')+' · ';
    if(!pair.hardware){
      caption.textContent=context+(pair.kind==='key'?pair.summary:pair.count+' 处圆榫定位 · 插入 '+pair.depth_mm+' mm · 未验证防脱');
      return
    }
    const trigger=document.createElement('button'),info=document.createElement('div');
    info.className='joint-spec';info.id='jointSpec';info.hidden=true;
    const n=x=>Number(x.toFixed(3)),t=pair;
    const lines=[];
    if(t.slot_mm){
      const length=n(t.recess_mm+t.slot_mm-t.hole_mm);
      lines.push([name(t.entry),t.slot_axis+' 向'+(t.seat_mm>0?
        '长圆沉槽 '+t.recess_mm+' × '+length+'，深 '+t.seat_mm+' mm':
        '长圆通孔 '+t.hole_mm+' × '+n(t.slot_mm)+' mm')]);
    }else if(t.seat_mm>0)lines.push([name(t.entry),t.entrance+' Ø'+t.recess_mm+'，深 '+t.seat_mm+' mm']);
    else lines.push([name(t.entry),'从外侧装入 · 通孔 Ø'+t.hole_mm+' mm']);
    if(t.nut_mm){
      lines.push([name(t.receiver),'通孔 Ø'+t.hole_mm+(t.exit_depth_mm?'，背面沉窝 Ø'+t.exit_mm+'，深 '+t.exit_depth_mm+' mm':' mm')]);
      lines.push(['紧固件','螺母对边 '+t.nut_mm+' mm · '+(t.hardware.front_washer?'两片':'一片')+' Ø'+t.washer_mm+' 垫圈'])
    }else if(t.pilot_mm){
      lines.push([name(t.receiver),'螺纹孔 '+t.metric+' × '+t.pitch_mm+'，底孔 Ø'+t.pilot_mm+'，总深 '+n(t.bore_depth_mm)+' mm'])
    }else lines.push([name(t.receiver),'过孔 Ø'+t.hole_mm+' mm · 两端为成形后的铆头']);
    lines.push(['说明',t.thread?'螺纹简化 · 分解距离仅作示意':'铆接为永久连接，这里仅展示零件关系']);
    for(const [k,v] of lines){
      const label=document.createElement('b'),value=document.createElement('span');
      label.textContent=k;value.textContent=v;info.append(label,value)
    }
    trigger.type='button';trigger.className='spec-trigger';trigger.textContent='看孔型';
    trigger.setAttribute('aria-controls','jointSpec');trigger.setAttribute('aria-expanded','false');
    trigger.onclick=()=>{
      if(node('jointChoice')&&!node('jointChoice').hidden)node('changeJoint')?.click();
      info.hidden=!info.hidden;
      trigger.setAttribute('aria-expanded',String(!info.hidden));
      trigger.textContent=info.hidden?'看孔型':'收起孔型'
    };
    caption.append((current.step?'':'试算 · ')+pair.summary+' ',trigger);
    box.append(info)
  }
  function choose(auto=false){
    node('jointError')?.remove();node('jointSpec')?.remove();node('jointChoice')?.remove();node('changeJoint')?.remove();
    stop();if(!plugin||!current)return;caption.title="";caption.replaceChildren();
    toggleGauge.hidden=true;focusJoint.hidden=true;
    box.classList.remove('exploded','fit-tight');position.title='';slider.removeAttribute('aria-description');
    node('closeFit').textContent='回到设计';
    slider.setAttribute('aria-label','移动进度');
    if(part.value.startsWith('pair:')){
      const pair=current.assembly.interfaces[Number(part.value.slice(5))];
      const canvas=node('view');
      const move=planExplosion(current.assembly,pair,plugin.project,canvas.clientWidth,canvas.clientHeight,node('stage').clientHeight);
      route={inspection:pair,sequence:[move]};
      if(!plugin.beginTravel(route.sequence,pair)){close();return}
      box.classList.remove('stationary');box.classList.add('exploded');
      box.classList.toggle('fit-tight',!!move.tight);
      focusJoint.hidden=false;focusJoint.setAttribute('aria-pressed','false');
      focusJoint.textContent='放大接口';
      node('closeFit').textContent='收回';
      slider.setAttribute('aria-label','局部分解程度');
      explainJoint(pair,move);connectionPicker(pair);
      caption.title=pair.summary+'。分解图只表示相对位置，未验证拆卸行程。';
      position.title=move.offset?'为了看清接口，已错开展示':'分解示意';
      const moved=[move.id,...move.carried,...Object.keys(move.hardware||{})].map(name).join('、');
      slider.setAttribute('aria-description','仅分开'+moved+'。'+position.title);
      seek(0);separate(1);return
    }
    if(part.value.startsWith('zone:')){
      route=null;box.classList.add('stationary');
      const row=zones[Number(part.value.slice(5))];
      if(!row||!plugin.beginGauge(row)){
        caption.textContent='这个检查范围无法放进视图，请在核对中查看数值。';return
      }
      toggleGauge.hidden=false;gaugeVisible(true);
      const proof=current.step?'STEP 已核对':'当前试算';
      caption.textContent=regionSize(row)+' · '+proof+'。青色为净空检查范围，不参与导出。';
      return
    }
    const assembly=current.assembly;
    if(part.value.startsWith('joint:')){
      const q=assembly.interfaces[Number(part.value.slice(6))];
      if(!q)return close(true);
      route={contact:q,sequence:[{id:q.a,vector:[0,0,0]}]};
      if(!plugin.beginTravel(route.sequence,null,q))return close(true);
      box.classList.add('stationary');at=0;
      focusJoint.hidden=false;
      focusJoint.setAttribute('aria-pressed','true');focusJoint.textContent='恢复实色';
      caption.textContent=(current.step?'':'试算 · ')+q.summary;
      return
    }
    const spin=(assembly.spins||[]).find(p=>'turn:'+p.id===part.value);
    const m=spin?{sequence:[{id:spin.id,spin,carried:spin.carried||[],vector:[0,0,0]}]}:(assembly.motions||[]).find(p=>p.id===part.value);
    route=m||{sequence:[{id:part.value,vector:[0,0,0]}]};
    if(!plugin.beginTravel(route.sequence)){close();return}
    box.classList.toggle('stationary',!m);
    if(m){
      seek(0);
      if(auto&&!matchMedia('(prefers-reduced-motion: reduce)').matches)toggle();
    }else{
      const p=assembly.parts.find(x=>x.id===part.value);
      const joint=(assembly.connections||[]).find(x=>x.a===part.value);
      const actual=(assembly.interfaces||[]).find(x=>x.a===part.value);
      caption.textContent=actual&&actual.kind!=='unverified'?name(actual.b)+' · '+actual.summary:(p?.joint||p?.meaning||name(part.value))+
        (joint?' · '+(joint.touching?'与'+name(joint.b)+'接触':'最近相距 '+Number(joint.distance_mm.toFixed(3))+' mm'):'');
      at=0;plugin.seekTravel(0)
    }
  }
  function show(target=null,from=start,scope=null){
    if(!current||!viewer)return;
    if(!box.hidden&&target?.key===part.value)return (part.hidden?node('closeFit'):part).focus({preventScroll:true});
    if(box.hidden)returnTo=from;
    plugin=viewer;
    const items=scope?.length?scope:nav.items.length?nav.items:(current.assembly?.parts||[]).map(p=>({key:p.id,title:p.label}));
    if(!items.length)return;
    const choice=target||items.find(t=>t.key===partBar.current()?.component)||items[0];
    part.replaceChildren(...items.map(t=>new Option(t.title+(t.rel?.hardware?' · '+t.rel.summary.split(' · ')[0]:''),t.key)));
    part.value=choice.key;
    part.hidden=items.length<2;
    const title=node('fitName');
    title.hidden=!part.hidden;title.textContent=choice.title;
    box.hidden=false;node('stage').classList.add('fit-open');
    start.setAttribute('aria-expanded','true');
    choose(true);nav.schedule();
    if(!box.hidden)(part.hidden?node('closeFit'):part).focus({preventScroll:true})
  }
  // A user examining a moving surface takes over the view at the displayed frame.
  const pauseForView=e=>{if(frame&&e.target===node('view'))stop()};
  for(const event of ['pointerdown','wheel'])node('stage').addEventListener(event,pauseForView,{capture:true,passive:true});
  box.addEventListener('click',e=>e.stopPropagation());
  start.addEventListener('click',e=>{
    e.stopPropagation();
    if(!box.hidden&&nav.items.length<2)return finish();
    if(nav.items.length)nav.browse();else if(box.hidden)show();else close(true)
  });
  node('closeFit').onclick=finish;
  node('closeDetail').onclick=e=>{e.stopPropagation();focusJoint.click();focusJoint.focus({preventScroll:true})};
  focusJoint.onclick=()=>{
    const whole=focusJoint.getAttribute('aria-pressed')!=='true';
    focusJoint.setAttribute('aria-pressed',String(whole));
    if(route?.contact){
      focusJoint.textContent=whole?'恢复实色':'透视内部';
      plugin?.showContact(whole);return
    }
    focusJoint.textContent=whole?'收起放大':'放大接口';
    plugin?.jointDetail(whole)
  };
  play.onclick=toggle;
  part.onchange=()=>choose(true);
  slider.onpointerdown=stop;
  slider.oninput=()=>{stop();seek(Number(slider.value)/1000)};
  window.addEventListener('keydown',e=>{
    if(e.key!=='Escape'||e.isComposing||!node('overlay').hidden||(!nav.showAll()&&box.hidden))return;
    e.preventDefault();e.stopPropagation();
    if(nav.showAll())nav.dismiss(true);else finish()
  },true);
  function inspectHardware(id){
    if(!id||!current||!viewer)return false;
    const item=nav.items.find(t=>t.rel?.hardware&&Object.values(t.rel.hardware).includes(id));
    if(!item)return false;
    show(item);
    if(node('jointSpec')?.hidden)caption.querySelector('.spec-trigger')?.click();
    return true
  }
  return {hide,offer,close,inspectHardware,refresh:nav.refresh,reposition:nav.schedule,open:()=>!box.hidden};
})();
