'use strict';
const motion=(function(){
 // Never infer coordinates from the object's name or a difference in triangle indices.
 const near=(a,b)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=.015;
 const center=b=>b.slice(0,3).map((x,i)=>(x+b[i+3])/2);
 const length=(b,i)=>b[i+3]-b[i];
 const number=n=>Number(n.toFixed(4)).toString();
 const mm=n=>number(Math.abs(n))+' mm';
 const diameter=p=>/diameter|(?:直|孔|外|内)径|[⌀Ø]/i.test(p.id+p.label)&&p.unit==='mm';
 const direct=(p,d)=>'xyz'.indexOf((d.checks||[]).find(c=>['x','y','z'].includes(c.metric)&&String(c.target).trim()===p.id)?.metric||'-');
 const fix=(b,k,t)=>{const c=center(b);c[k]=t;return c};
 function linked(p,data,a){
   const boxes=data?.boxes||{},uses=a?.graph?.uses?.[p.id]||[];
   const valid=uses.map(t=>boxes[t]).filter(b=>Array.isArray(b)&&b.length===6);
   if(!valid.length)return null;
   return valid[0]
 }
 function roundFaces(p,data,a,value){
   if(!data||!diameter(p))return [];
   const candidates=(data.faces||[]).filter(f=>near(f.diameter,value)&&f.axis?.some(x=>Math.abs(x)>.99998));
   const same=a.design.parameters.filter(q=>diameter(q)&&near(q.value,p.value));
   if(same.length===1)return candidates;
   const region=linked(p,data,a);
   return region?candidates.filter(f=>[0,1,2].every(i=>f.bbox[i]>=region[i]-.02&&f.bbox[i+3]<=region[i+3]+.02)):[]
 }
 function forFace(f,data,a,read){
    if(!f||!data||!a)return [];
    const group=f.component&&state.controls?.parts?.find(g=>g.component===f.component);
    const candidates=editableParameters().filter(p=>!group||group.ids.includes(p.id)).map(p=>{
      const v=read(p.id),k=direct(p,a.design);
      if(f.diameter&&roundFaces(p,data,a,v).some(g=>g.id===f.id))return [p,5];
      if(k>=0&&data.bounds&&near(v,length(data.bounds,k))&&near(length(f.bbox,k),0)&&
         [data.bounds[k],data.bounds[k+3]].some(x=>near(x,f.bbox[k])))return [p,4];
      const b=linked(p,data,a);
      if(b&&f.bbox.every((x,i)=>near(x,b[i])))return [p,3];
      return [p,0]
    }).filter(([,n])=>n).sort((x,y)=>y[1]-x[1]);
    return candidates.map(([p])=>p)
 }
 function followCircle(mark,faces){
   if(!mark?.diameter||!mark.axis||!mark.bbox)return null;
   const axis=mark.axis.findIndex(n=>Math.abs(n)>.99998);
   if(axis<0)return null;
   const c=center(mark.bbox);
   const hit=faces.filter(f=>f.type===mark.type&&Math.abs(f.axis?.[axis])>.99998&&
      center(f.bbox).every((v,i)=>near(v,c[i])));
   return hit.length===1?hit[0]:null
 }
 function shapeHandles(p,data,a,value,sel){
   const b=data?.bounds;if(!b||!p||data.conflict)return null;
   const i=direct(p,a.design);
   if(i>=0&&near(length(b,i),value)){
     // Prefer a broad face spanning the full dimension to an empty point in the volume.
     const across=(data.faces||[]).filter(f=>f.type==='平面'&&f.bbox&&near(f.bbox[i],b[i])&&near(f.bbox[i+3],b[i+3]));
     const weight=f=>[0,1,2].filter(k=>k!==i).reduce((n,k)=>n+length(f.bbox,k)*(k===2?1:1.08),0);
     const anchor=across.sort((l,r)=>weight(r)-weight(l)||r.bbox[5]-l.bbox[5])[0]?.bbox||b;
     const pts=[fix(anchor,i,b[i]),fix(anchor,i,b[i+3])];
     const faceIDs=(data.faces||[]).filter(f=>near(length(f.bbox,i),0)&&
         (near(f.bbox[i],b[i])||near(f.bbox[i],b[i+3]))).map(f=>f.id);
     return {type:'extent',i,pts,faceIDs};
   }
   const circles=roundFaces(p,data,a,value);
   if(circles.length){
     const face=followCircle(sel,circles)||circles[0],axis=face.axis.findIndex(x=>Math.abs(x)>.99998);
     const k=axis?0:1,centerPoint=center(face.bbox);
     const endpoint=t=>{const point=[...centerPoint];point[axis]=face.bbox[axis+3];point[k]+=value*t;return point};
     return {type:'diameter',i:k,pts:[endpoint(-.5),endpoint(.5)],faceIDs:circles.map(f=>f.id)}
   }
   return null
 }
 function motionText(p,handle,r,prev,before,after){
   if(!r||!p||!prev||near(before,after))return '';
   if(handle?.type==='extent'&&prev.bounds&&r.bounds){
     const i=handle.i,lo=r.bounds[i]-prev.bounds[i],hi=r.bounds[i+3]-prev.bounds[i+3];
     if(near(lo,-hi)&&Math.abs(lo)>.000001)return (i===0?'左右':i===1?'前后':'上下')+'各'+(hi<0?'收进 ':'向外加 ')+mm(hi);
     if(near(lo,0)||near(hi,0))return '一端不动，另一端移动 '+mm(Math.abs(hi)>Math.abs(lo)?hi:lo);
     return '两端分别移动 '+mm(lo)+'、'+mm(hi)
   }
   if(handle?.type==='diameter')return (handle.faceIDs.length>1?handle.faceIDs.length+' 处同径，':'')+'半径'+(after>before?'增加 ':'减少 ')+mm((after-before)/2);
   return ''
 }
 function evidence(p,before,after,a,values,handle){
    if(!before?.actual||!after?.actual||after.conflict)return '';
    const changed=Object.keys(values);
    if(changed.length===1&&changed[0]===p?.id){
       const delta=motionText(p,handle,after,before,p.value,values[p.id]);
       if(delta)return delta;
    }
    const candidates=Array.from('xyz',(k,i)=>[k,i,after.actual[k]-before.actual[k]]).filter(x=>Math.abs(x[2])>.0001).sort((a,b)=>Math.abs(b[2])-Math.abs(a[2]));
    const [k,i,n]=candidates[0]||[];
    if(k){
      const hint=a.design.parameters.find(p=>direct(p,a.design)===i);
      return (hint?.label||['横向尺寸','纵向尺寸','总高度'][i])+(n>0?'增加 ':'减少 ')+mm(n)
    }
    if(before.actual.hole_count!==after.actual.hole_count)return '内圆柱面从 '+before.actual.hole_count+' 个变为 '+after.actual.hole_count+' 个';
    if(changed.length===1&&p){
       const uses=a.graph?.uses?.[p.id]||[];
       for(const key of uses){
          const q=before.boxes?.[key],s=after.boxes?.[key];
          if(!q||!s)continue;
          const dist=Math.hypot(...center(s).map((x,i)=>x-center(q)[i]));
          if(dist>.0001)return '关联部位的中心移动 '+mm(dist)
       }
    }
    const delta=after.actual.volume-before.actual.volume;
    if(Math.abs(delta)>.001)return '外形尺寸不变，材料体积'+(delta>0?'增加 ':'减少 ')+number(Math.abs(delta))+' mm³';
    return '外形尺寸和体积未见明显变化'
 }
 const snap=v=>Math.round(v*10)/10;
 const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
 const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
 const pt=p=>p.map(snap).join(' ');
 let datum=null,drag=null,raf=0;
 const id=i=>document.getElementById(i);
 function resize(){
   cancelAnimationFrame(raf);
   raf=requestAnimationFrame(draw)
 }
 function hide(){
    datum=null;id('dials').hidden=true;id('magnify').hidden=true;id('measureLine').innerHTML='';
    if(!drag)id('handles').replaceChildren()
 }
 function draw(){
   if(!viewer||!datum||tab==='design'||$('#stage').hidden||!$('#view').clientWidth)return;
   const {p,handle,measured,value,prior,previous,base,ready,locked}=datum;
   if(!handle)return;
   const panel=id('dials'),holder=id('handles'),plot=id('measureLine'),zoom=id('magnify');
   const width=panel.clientWidth,h=panel.clientHeight;
   if(!width||!h)return;
   const [A,B]=handle.pts.map(viewer.project);
   const dist=distance(A,B),dx=(B[0]-A[0])/Math.max(1,dist),dy=(B[1]-A[1])/Math.max(1,dist);
   const s=dx<0?-1:1,off=handle.type==='diameter'?-17:14;
   const vec=[dx,dy],norm=[-dy*s,dx*s];
   const step=(a,t,r)=>a.map((x,i)=>x+t*vec[i]+r*norm[i]);
   const mid=A.map((x,i)=>(x+B[i])/2),edgeL=step(A,0,off),edgeR=step(B,0,off);
   const tiny=dist<32;
   const of=handle.type==='diameter'?-50:50,tag=step(mid,0,of);
   tag[0]=clamp(tag[0],64,width-64);tag[1]=clamp(tag[1],48,h-33);
   const line=(a,b)=>`M${pt(a)}L${pt(b)}`;
   let spans='';
   if(!tiny){
      for(const [a,n] of [[edgeL,1],[edgeR,-1]]){
        spans+=line(step(a,0,6),step(a,0,-6))+line(step(a,n*6,3),a)+line(a,step(a,n*6,-3));
      }
      plot.innerHTML=`<path d="${line(A,edgeL)+line(B,edgeR)}" class="dim-guides"/><path d="${line(edgeL,edgeR)+spans}" class="dim-main"/>`;
   }else plot.innerHTML='';
   if(!holder.firstChild)holder.innerHTML='<button type="button" class="grab" data-edge="0" aria-label="拖动一端调整尺寸"></button><button type="button" class="grab" data-edge="1" aria-label="拖动另一端调整尺寸"></button><button class="floating-read" type="button"></button>';
   for(let k=0;k<2;k++){
      const b=holder.children[k],a=k?edgeR:edgeL;
      b.hidden=tiny||locked||a[0]<10||a[0]>width-10||a[1]<10||a[1]>h-10;
      b.style.left=snap(a[0])+'px';b.style.top=snap(a[1])+'px';
      b.style.cursor=Math.abs(dx)>Math.abs(dy)?'ew-resize':'ns-resize';
      b.title='拖动调整'+p.label+'，双击输入';
   }
   const tip=holder.children[2];tip.style.left=snap(tag[0])+'px';tip.style.top=snap(tag[1])+'px';
   tip.textContent=tiny?'换个角度看':(ready?'':'试 ')+number(value)+' '+p.unit;tip.title=tiny?'沿尺寸方向查看':p.label+' · 点击输入尺寸';
   tip.dataset.a=tiny?'faceOn':'keyIn';tip.dataset.key=handle.i===2?'front':'top';
   datum.dragVector=vec;datum.pixels=dist;zoom.hidden=true;
   if(ready&&prior&&previous&&base&&handle.type===prior.type&&handle.i===prior.i&&!tiny&&p.unit==='mm'){
     // Only label an actual movement of one of the observed endpoints. This inset is not a model.
     const parts=handle.pts.map((a,k)=>a[handle.i]-prior.pts[k][handle.i]);
     const i=Math.abs(parts[0])>Math.abs(parts[1])?0:1,n=parts[i];
     const pixels=Math.abs(n)*dist/Math.max(.001,measured);
     if(Math.abs(n)>.005&&pixels<10&&pixels>.0001){
        const scale=[2,3,4,5,8,10,15,20,25,40,50,80,100,150,200,500,1000].filter(k=>k*pixels<=62).at(-1)||2;
        const shift=+(scale*pixels).toFixed(2);
        zoom.hidden=false;
        zoom.innerHTML='<span>边缘位移 · 放大 '+scale+' 倍</span><div class="zoom-ruler '+(n<0?'inward':'')+'"><b style="width:'+shift+'px"></b></div><strong>'+((i?1:-1)*n>0?'向外 ':'向内 ')+mm(n)+'</strong>';
     }
   }
 }
 function update(opts){
    if(!opts?.handle||!viewer||tab==='design'){hide();return}
    datum=opts;id('dials').hidden=false;draw()
 }
 function setup(change,finish,typeIn){
   viewer?.listen(resize);
   const holder=id('handles');
   holder.onpointerdown=e=>{
     const el=e.target.closest('[data-edge]');if(!datum||!el||e.button||datum.locked||working())return;
     const parity=+el.dataset.edge?1:-1;
     drag={el,pointer:e.pointerId,x:e.clientX,y:e.clientY,value:datum.value,vector:datum.dragVector,
         key:datum.p.id,scale:parity*Math.abs(datum.measured)/Math.max(30,datum.pixels)};
     el.setPointerCapture(e.pointerId);e.preventDefault()
   };
   holder.onpointermove=e=>{
      if(!drag||drag.pointer!==e.pointerId)return;
      const d=drag.vector[0]*(e.clientX-drag.x)+drag.vector[1]*(e.clientY-drag.y);
      if(Math.abs(d)<2&&!drag.moved)return;
      drag.moved=true;change(drag.key,drag.value+d*drag.scale,e.shiftKey)
   };
   holder.addEventListener('lostpointercapture',e=>{if(!drag||e.pointerId!==drag.pointer)return;drag=null;finish()});
   holder.ondblclick=e=>{if(e.target.closest('[data-edge]'))typeIn()};
   holder.onkeydown=e=>{
      if(!datum||!e.target.closest('[data-edge]'))return;
      if(e.key==='Enter'){e.preventDefault();typeIn()}
      else if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){
         e.preventDefault();
         change(datum.p.id,datum.value+(['ArrowUp','ArrowRight'].includes(e.key)?1:-1)*datum.step,false);finish()
      }
   }
 }
 return {followCircle,setup,hide,resize,update,forFace,shapeHandles,evidence,direct,linked}
})();

