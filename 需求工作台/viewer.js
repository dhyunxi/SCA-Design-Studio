'use strict';
function makeViewer(onPick,canvas=document.querySelector('#view'),orientation=document.querySelector('#orientation')){
 const T=THREE,cam=new T.OrthographicCamera(-1,1,1,-1,.01,10000),v=(...n)=>new T.Vector3(...n),world=new T.Scene();
 const renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true});
 renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.outputEncoding=T.sRGBEncoding;
 cam.up.set(0,0,1);
 const controls=new T.OrbitControls(cam,canvas);controls.rotateSpeed=.78;
 controls.minZoom=.15;controls.maxZoom=28;controls.enableDamping=false;
 const ambient=new T.HemisphereLight(0xffffff,0x97abc8,.52);ambient.position.set(0,0,1);world.add(ambient)
 const light=(color,amount,x,y,z)=>{const d=new T.DirectionalLight(color,amount);d.position.set(x,y,z);world.add(d)};
 light(0xffffff,0.74,-2,-3,6);light(0xf3f8ff,.2,3,-5,2);light(0xdfeaff,.22,2,3,2);
 const mat=new T.MeshStandardMaterial({color:0x677eaa,roughness:.65,metalness:.18,side:T.DoubleSide,flatShading:false,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1});
 const selected=new T.MeshStandardMaterial({color:0x1e43ee,roughness:.5,metalness:.16,side:T.DoubleSide,emissive:0x112255});
 const edgeMat=new T.LineBasicMaterial({color:0x30486e,transparent:true,opacity:.63});
 const gapMaterial=new T.LineBasicMaterial({color:0xd4561a,depthTest:false}),dotMaterial=new T.MeshBasicMaterial({color:0xd4561a,depthTest:false});
 const group=new T.Group();world.add(group);
 const diagnostic=mat.clone();diagnostic.color.setHex(0xffffff);diagnostic.vertexColors=true;
 let solid=null,edges=null,faces=[],size=1,focus=0,showLines=true,view='iso',old=null,readOnly=false;
 let origin=v(), redrawNote=null, tint='', overFace=null,hoverFrame=0;
 const partTint=new T.MeshStandardMaterial({color:0x3859d8,roughness:.63,metalness:.11,side:T.DoubleSide});
 const alternate=new T.MeshStandardMaterial({color:0x536fc6,roughness:.63,metalness:.13,side:T.DoubleSide});
 let hovering=-1;
 const gestureHint='从这里拖动，围绕这里旋转。滚轮缩放，右键平移。';
 canvas.title=gestureHint;
 canvas.setAttribute('aria-description',gestureHint);
 function removeHover(){
    if(hovering<0)return;
    const item=solid?.geometry.groups[hovering];
    if(item?.materialIndex===3){item.materialIndex=0;renderer.render(world,cam)}
    hovering=-1;canvas.style.cursor='';canvas.title=gestureHint
 }
 const shade=new T.MeshStandardMaterial({color:0x355cff,roughness:.5,metalness:.13,side:T.DoubleSide});
 const redraw=()=>{renderer.render(world,cam);redrawNote?.()};
 const project=p=>{
   const q=v(...p).sub(origin).project(cam);
   return [(q.x+1)*canvas.clientWidth/2,(1-q.y)*canvas.clientHeight/2]
 };
 function framing(){
   if(!solid)return null;
   return {camera:cam.position.toArray(),target:controls.target.toArray(),zoom:cam.zoom,view,size,origin:origin.toArray()}
 }
 function resume(r){
   if(!solid||!r||![r.camera,r.target,r.origin].every(a=>Array.isArray(a)&&a.length===3&&a.every(Number.isFinite))||
    !Number.isFinite(r.zoom)||r.zoom<.15||r.zoom>28||!(r.size>0))return;
   const shift=v(...r.origin).sub(origin);
   cam.position.fromArray(r.camera).add(shift);
   controls.target.fromArray(r.target).add(shift);
   cam.zoom=r.zoom*size/r.size;view=orientation.value=r.view||'custom';
   controls.update();resize()
 }
 let playback=null;
 const orbit=cursorOrbit(cam,canvas,controls,()=>{
   if(!playback||!playback.layer.visible)return [solid];
   if(playback.probe)return playback.layer.children;
   return [...playback.pieces.values()].map(p=>p.solid);
 });
 function endTravel(switching=false,keepView=false){
   if(!playback)return;
   orbit.cancel();old=null;
   const oldView=playback.previous;
   if(playback.detail){jointDetail(false);playback.detail.target.dispose()}
   for(const x of playback.layer.children){
      if(!x.userData.borrowed)x.geometry.dispose();
      if(x.userData.angleMark||x.userData.probe)x.material.dispose()
    }
   world.remove(playback.layer);group.visible=true;playback=null;
   if(keepView)redraw();else if(!switching)resume(oldView);
 }
 // Use the resolved world coordinates of the same check that ran against the shape.
 // Keep the model translucent only inside this isolated view. No new exportable faces.
 function beginGauge(row){
   const previous=playback?.previous||framing();
   endTravel(true);
   if(!solid||!row||!Array.isArray(row.resolved)||!row.resolved.every(Number.isFinite))return false;
   const a=row.resolved,box=row.kind==='clear_box',ring=row.kind==='clear_ring';
   if(!box&&!ring&&row.kind!=='clear_cylinder')return false;
   if(a.length!==(box||ring?6:5))return false;
   const at=v(...a.slice(0,3)),axis='XYZ'.indexOf(row.axis);
   let geom;
   if(box){
     const d=v(a[3]-a[0],a[4]-a[1],a[5]-a[2]);
     if(Math.min(...d.toArray())<=0)return false;
     geom=new T.BoxGeometry(d.x,d.y,d.z);at.addScaledVector(d,.5)
   }else{
     const length=a.at(-1);
     if(axis<0||row.axis?.length!==1||length<=0||a[3]<=0||ring&&a[3]>=a[4])return false;
     if(ring){
       const profile=[[a[3],0],[a[4],0],[a[4],length],[a[3],length],[a[3],0]].map(p=>new T.Vector2(...p));
       geom=new T.LatheGeometry(profile,96)
     }else{
       geom=new T.CylinderGeometry(a[3],a[3],length,96);
       geom.translate(0,length/2,0)
     }
     if(axis===0)geom.rotateZ(-Math.PI/2);
     if(axis===2)geom.rotateX(Math.PI/2);
   }
   at.sub(origin);geom.translate(...at.toArray());geom.computeBoundingBox();geom.computeBoundingSphere();
   const padding=solid.geometry.boundingBox.clone().union(geom.boundingBox);
   // A wildly displaced helper must never make the model vanish or clip the camera.
   if(padding.getSize(v()).length()>size*8){geom.dispose();return false}
   const layer=new T.Group();
   const shell=new T.Mesh(solid.geometry,new T.MeshPhongMaterial({color:0x8aa0ce,transparent:true,opacity:.23,side:T.DoubleSide,depthWrite:false}));
   const wire=new T.LineSegments(edges.geometry,new T.LineBasicMaterial({color:0x406193,transparent:true,opacity:.54,depthWrite:false}));
   shell.userData.borrowed=wire.userData.borrowed=true;
   const probe=new T.Mesh(geom,new T.MeshPhongMaterial({color:0x18ad96,transparent:true,opacity:.84,shininess:24}));
   const border=new T.LineSegments(new T.EdgesGeometry(geom,32),new T.LineBasicMaterial({color:0x096e60,transparent:true,opacity:.92}));
   for(const [i,object] of [shell,probe,border,wire].entries()){
     object.userData.probe=true;object.renderOrder=i+1;layer.add(object)
   }
   wire.visible=showLines;removeHover();world.add(layer);group.visible=false;
   playback={layer,pieces:new Map(),previous,path:[],padding,wire,probe};
   redraw();
   return true
 }
 function showGauge(on){
   if(!playback?.probe)return;
   playback.layer.visible=on;group.visible=!on;
   redraw()
 }
 // Show the real STEP triangles of the two related parts. The separation slider is
 // a viewing aid only; it is deliberately distinct from a verified travel path.
 const tenonMat=new T.MeshStandardMaterial({color:0x0b918a,roughness:.55,side:T.DoubleSide});
 const hardwareMat=new T.MeshStandardMaterial({color:0xc87731,roughness:.46,metalness:.22,side:T.DoubleSide});
 const washerMat=new T.MeshStandardMaterial({color:0x11998f,roughness:.42,metalness:.24,side:T.DoubleSide});
 const socketMat=new T.MeshStandardMaterial({color:0x045c65,roughness:.64,side:T.DoubleSide});
 // Keep the bodies in the verified position when there is no known motion.
 // Expose the inside of the contact without inventing a path through solid material.
 const seeThrough=new T.MeshPhongMaterial({color:0x9aafd6,transparent:true,opacity:.19,side:T.DoubleSide,depthWrite:false});
 const faintEdges=new T.LineBasicMaterial({color:0x456390,transparent:true,opacity:.46,depthWrite:false});
 function showContact(inside){
   if(!playback?.contact)return;
   const {a,b,by}=playback.contact;
   for(const [id,p] of playback.pieces){
     if(!p.solid||![a,b,by].includes(id))continue;
     const principal=id===(by||a);
     p.solid.material=principal?partTint:inside?seeThrough:mat;
     p.edges.material=principal||!inside?edgeMat:faintEdges
   }
   redraw()
 }
 function beginTravel(path,inspection=null,contact=null){
   const previous=playback?.previous||framing();
   endTravel(true);
   if(!solid||!faces.length||faces.some(f=>!f.component))return false;
   const layer=new T.Group(),pieces=new Map();
   const positions=solid.geometry.attributes.position.array;
   let start=0;
   for(const f of faces){
     if(!pieces.has(f.component))pieces.set(f.component,{start,count:0});
     const item=pieces.get(f.component);
     if(item.start+item.count!==start)return false;
     item.count+=f.count*9;start+=f.count*9
   }
   if(path.some(s=>[s.id,...(s.carried||[]),...Object.keys(s.hardware||{})].some(k=>!pieces.has(k))))return false;
   if(contact&&[contact.a,contact.b,contact.by].filter(Boolean).some(k=>!pieces.has(k)))return false;
   const padding=solid.geometry.boundingBox.clone(),moving=new Set([path[0].id,...(path[0].carried||[])]);
   for(const [key,p] of pieces){
     const g=new T.BufferGeometry();
     g.setAttribute('position',new T.BufferAttribute(positions.slice(p.start,p.start+p.count),3));g.computeVertexNormals();g.computeBoundingBox();
     let material=inspection&&moving.has(key)?partTint:mat;
     if(path[0].hardware?.[key])material=Object.entries(inspection.hardware).some(([role,id])=>role.includes('washer')&&id===key)?washerMat:hardwareMat;
     const contactSurface=[];
     if(inspection&&(key===inspection.a||key===inspection.b)){
       const axis='XYZ'.indexOf(inspection.axis),male=key===inspection.peg;
       const diameter=(inspection.diameter_mm||inspection.widths?.[0]||1)+(male?0:2*(inspection.radial_mm||0));
       const spans=inspection.widths?.map(w=>w+(male?0:2*inspection.radial_mm));
       const custom=inspection.hardware||spans;
       let offset=0;
       for(const f of faces){
         if(f.component!==key)continue;
         const local=f.bbox&&custom&&inspection.at.some(pt=>pt.every((x,i)=>{
           const b=f.bbox,limit=spans?spans[1]:Math.max(inspection.recess_mm,inspection.exit_mm||0)+(inspection.slot_mm||0);
           if(i===axis)return b[i]<=x+inspection.depth_mm+.5&&b[i+3]>=x-inspection.depth_mm-.5;
           return Math.max(Math.abs(b[i]-x),Math.abs(b[i+3]-x))<limit*.501+.003
         }));
         const hit=local||!custom&&f.bbox&&Math.abs(f.diameter-diameter)<.002&&Math.abs(f.axis?.[axis])>.999&&
           inspection.at.some(pt=>pt.every((x,i)=>i===axis?f.bbox[i]-.002<=x&&x<=f.bbox[i+3]+.002:Math.abs(x-(f.bbox[i]+f.bbox[i+3])/2)<.01));
         const end=!custom&&f.bbox&&Math.abs(f.bbox[axis+3]-f.bbox[axis])<.002&&inspection.at.some(pt=>pt.every((x,i)=>i===axis?
           Math.abs(Math.abs(f.bbox[i]-x)-(male?inspection.depth_mm:inspection.bore_depth_mm??inspection.depth_mm+.35))<.002:
           Math.abs(x-(f.bbox[i]+f.bbox[i+3])/2)<.002&&Math.abs(f.bbox[i+3]-f.bbox[i]-diameter)<.002));
         if(hit||end)contactSurface.push(g.attributes.position.array.subarray(offset*3,(offset+f.count*3)*3));
         g.addGroup(offset,f.count*3,hit||end?1:0);offset+=f.count*3
       }
       material=[material,male?tenonMat:socketMat];
     }
     p.solid=new T.Mesh(g,material);p.solid.name=key;p.edges=new T.LineSegments(new T.EdgesGeometry(g,22),edgeMat);
     p.edges.visible=showLines;layer.add(p.solid,p.edges);
     if(inspection&&path[0].hardware?.[key]){
       // Only the occluded pixels of this fitting show through the surrounding part.
       // Reuse its exact triangles; this overlay never participates in picking or export.
       const hidden=new T.MeshPhongMaterial({color:material.color,transparent:true,opacity:.62,
         depthFunc:T.GreaterDepth,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1});
       p.hidden=new T.Mesh(g,hidden);p.hidden.renderOrder=4;
       p.hidden.userData.borrowed=p.hidden.userData.probe=true;layer.add(p.hidden)
     }
     if(contactSurface.length){
       const coords=new Float32Array(contactSurface.reduce((sum,x)=>sum+x.length,0));
       let cursor=0;for(const x of contactSurface){coords.set(x,cursor);cursor+=x.length}
       const detail=new T.BufferGeometry();detail.setAttribute('position',new T.BufferAttribute(coords,3));
       p.ghost=new T.Mesh(detail,new T.MeshBasicMaterial({color:0x0ad3b8,transparent:true,opacity:.19,side:T.DoubleSide,depthTest:false,depthWrite:false}));
       p.ghost.userData.probe=true;p.ghost.renderOrder=3;layer.add(p.ghost);
     }
     const move=path.find(s=>s.id===key||s.carried?.includes(key)||s.hardware?.[key]);
     if(move)padding.union(g.boundingBox.clone().translate(v(...(move.hardware?.[key]||move.vector))))
   }
   for(const step of path){
     const spin=step.spin;if(!spin)continue;
     const p=pieces.get(step.id);
     p.pivot=v(...spin.center).sub(origin);
     const axis='XYZ'.indexOf(spin.axis);
     p.axis=v().setComponent(axis,1);
     for(const id of [step.id,...(step.carried||[])]){
       const follower=pieces.get(id);follower.axis=p.axis;follower.pivot=p.pivot;
       if(spin.sampled)for(const angle of spin.angles){
         const rot=new T.Matrix4().makeRotationAxis(p.axis,angle*Math.PI/180);
         padding.union(follower.solid.geometry.boundingBox.clone().translate(p.pivot.clone().negate()).applyMatrix4(rot).translate(p.pivot))
       }
     }
     if(spin.sampled)continue
     const radial=v().setComponent((axis+1)%3,1);
     const a=spin.bore_radius_mm+.12*(spin.radius_mm-spin.bore_radius_mm),b=spin.radius_mm*1.004;
     const half=spin.span_mm*.503;
     const point=(q,t)=>p.pivot.clone().addScaledVector(radial,q).addScaledVector(p.axis,t);
     // This guide is only a drawing on the viewer layer. It is never written to the model.
     const line=[point(a,half),point(b,half),point(b,-half),point(a,-half)];
     const side=v().crossVectors(p.axis,radial).multiplyScalar(.034*spin.radius_mm);
     const ribbon=[];
     for(let i=1;i<line.length;i++){
       const u=line[i-1],w=line[i];
       ribbon.push(u.clone().sub(side),u.clone().add(side),w.clone().add(side),
         w.clone().add(side),w.clone().sub(side),u.clone().sub(side))
     }
     const pathGeometry=new T.BufferGeometry().setFromPoints(ribbon);
     p.marker=new T.Mesh(pathGeometry,new T.MeshBasicMaterial({color:0xffffff,side:T.DoubleSide}));
     p.marker.userData.angleMark=true;
     layer.add(p.marker)
   }
   removeHover();world.add(layer);group.visible=false;
   playback={layer,pieces,previous,path,padding,inspection,contact};
   if(inspection){
     const align=new T.BufferGeometry(),pairs=inspection.at.flatMap(p=>[v(...p).sub(origin),v(...p).sub(origin)]);
     align.setFromPoints(pairs);
     const guide=new T.LineSegments(align,new T.LineBasicMaterial({color:0x078a85,transparent:true,opacity:.74,depthWrite:false,depthTest:false}));
     guide.renderOrder=2;
     guide.userData.probe=true;layer.add(guide);playback.align=guide;
   }
   // Preserve the canvas rectangle, camera and zoom even when switching interfaces.
   if(contact)showContact(true);else seekTravel(0);
   return true
 }
 // Render the selected pair into a small optional detail, without moving the work camera.
 // Read only the existing part meshes. The full assembly stays on the primary canvas.
 function jointDetail(show){
   const box=canvas.parentElement?.querySelector('#jointDetail');
   if(!box||!playback?.inspection)return;
   box.hidden=!show;
   if(!show)return;
   const slot=box.querySelector('canvas'),p=playback,rel=p.inspection;
   const points=rel.at.map(at=>v(...at).sub(origin));
   const middle=points.reduce((q,x)=>q.add(x),v()).multiplyScalar(1/points.length);
   const normal=v().setComponent('XYZ'.indexOf(rel.axis),rel.sign*((rel.entry||rel.peg)===rel.a?1:-1));
   const side=v();
   if(points.length>1)side.crossVectors(points[1].clone().sub(points[0]),normal);
   if(!side.lengthSq())side.setComponent(('XYZ'.indexOf(rel.axis)+1)%3,1);
   side.normalize();
   if(side.dot(middle)<0)side.negate();
   const eye=side.clone().addScaledVector(normal,-.38).addScaledVector(v().crossVectors(side,normal),.23).normalize();
   const camera=new T.OrthographicCamera(-1,1,1,-1,size/2000,size*35);
   camera.up.set(0,0,1);
   const dim=384,ctx=slot.getContext('2d');
   // In the detail illustration keep the two machined ends close enough to read.
   // Distant repetitions share one size, so magnify the first instead of the empty span.
   const diameter=rel.diameter_mm||rel.widths?.[0]||1;
   const samples=rel.hardware||points.some(p=>p.distanceTo(middle)>3*diameter)?points.slice(0,1):points;
   const focus=samples.length===1?samples[0]:middle;
   const scene=new T.Scene(),motion=new T.Group(),target=p.path[0].id;
   for(const item of world.children)if(item.isLight)scene.add(item.clone());
   scene.add(motion);
   const extras=new Map();
   for(const id of [rel.a,rel.b,...Object.entries(rel.hardware||{}).filter(([role])=>!role.includes('@')).map(([,key])=>key)]){
     const group=rel.hardware&&id!==rel.a&&id!==rel.b?new T.Group():null;
     if(group){extras.set(id,group);scene.add(group)}
     const obj=p.pieces.get(id);
     for(const x of [obj.solid,obj.edges,obj.ghost])if(x){
       const copy=x.clone();
       copy.position.set(0,0,0);
       (group||(id===target?motion:scene)).add(copy)
     }
   }
   const dir=v().setComponent('XYZ'.indexOf(rel.axis),rel.sign*(target===rel.a?-1:1));
   const offset=rel.hardware?diameter*2.4:Math.max(rel.depth_mm*3,diameter*3.8);
   const shifts=new Map();
   if(rel.hardware){
     const useHead=target===rel.entry;
     for(const [role,id] of Object.entries(rel.hardware)){
       if(!extras.has(id))continue;
       const n=role==='nut'?diameter*4.6+(rel.exit_depth_mm||0):role==='washer'?diameter*2.75+(rel.exit_depth_mm||0):
         role==='front_washer'?-(diameter+rel.seat_mm):-(rel.depth_mm+diameter*(rel.hardware.front_washer?2.6:1.4));
       shifts.set(id,normal.clone().multiplyScalar(n).addScaledVector(dir,(n<0)===useHead?offset:0))
     }
   }
   slot.width=slot.height=dim;
   const detail=p.detail??={target:new T.WebGLRenderTarget(dim,dim,{stencilBuffer:false}),buffer:new Uint8Array(dim*dim*4),image:ctx.createImageData(dim,dim)};
   detail.draw=()=>{
     if(box.hidden||p!==playback)return;
     const progress=p.pieces.get(target).solid.position.length()/Math.max(.001,Math.hypot(...p.path[0].vector));
     const move=motion.position.copy(dir).multiplyScalar(progress*offset);
     const center=focus.clone().addScaledVector(move,.5);
     for(const [id,group] of extras)group.position.copy(shifts.get(id)).multiplyScalar(progress);
     if(rel.hardware){
       // Centre only the optional loupe on the spread stack, never the main camera.
       const envelope=new T.Box3().setFromPoints([focus,focus.clone().add(move)]);
       for(const [id,group] of extras)envelope.union(p.pieces.get(id).solid.geometry.boundingBox.clone().translate(group.position));
       envelope.getCenter(center)
     }
     camera.position.copy(center).addScaledVector(eye,size*4);
     camera.lookAt(center);camera.updateMatrixWorld();camera.zoom=1;camera.updateProjectionMatrix();
     let half=0;
     for(const point of samples)for(const raw of [point,point.clone().add(move)]){
       const q=raw.clone().project(camera);half=Math.max(half,Math.abs(q.x),Math.abs(q.y))
     }
     for(const [id,group] of extras){
       const b=p.pieces.get(id).solid.geometry.boundingBox;
       for(const x of [b.min.x,b.max.x])for(const y of [b.min.y,b.max.y])for(const z of [b.min.z,b.max.z]){
         const pt=v(x,y,z).add(group.position).project(camera);half=Math.max(half,Math.abs(pt.x),Math.abs(pt.y));
       }
     }
     camera.zoom=1/(half+diameter*(rel.hardware ? .76:1.95));
     camera.updateProjectionMatrix();
     const previous=renderer.getRenderTarget();
     try{
       scene.traverse(obj=>{if(obj.isLineSegments)obj.visible=showLines});
       renderer.setRenderTarget(detail.target);renderer.render(scene,camera);
       renderer.readRenderTargetPixels(detail.target,0,0,dim,dim,detail.buffer);
       const stride=dim*4;
       for(let j=0;j<dim;j++)detail.image.data.set(detail.buffer.subarray(j*stride,(j+1)*stride),(dim-1-j)*stride);
       ctx.putImageData(detail.image,0,0);
     }finally{
       renderer.setRenderTarget(previous);
     }
   };
   const [x]=project(rel.at[0]);
   box.classList.toggle('on-left',x>canvas.clientWidth*.5);
   box.style.setProperty('--inset-left',(canvas.offsetLeft+13)+'px');
   detail.draw()
 }
 function seekTravel(progress){
   if(!playback)return;
   if(playback.align){
     const pos=playback.align.geometry.attributes.position,d=v(...playback.path[0].vector).multiplyScalar(progress);
     playback.inspection.at.forEach((_,i)=>{
       const a=2*i,guide=playback.path[0].guide;
       if(guide){
         const center=v(...playback.inspection.at[i]).sub(origin);
         guide.forEach((q,index)=>{const pt=center.clone().addScaledVector(v(...q),progress);pos.setXYZ(a+index,pt.x,pt.y,pt.z)})
       }else pos.setXYZ(a+1,pos.getX(a)+d.x,pos.getY(a)+d.y,pos.getZ(a)+d.z)
     });
     pos.needsUpdate=true;playback.align.frustumCulled=false;
   }
   const {pieces,path}=playback,phase=Math.min(path.length-1,Math.floor(progress*path.length));
   for(const [key,p] of pieces){
     const i=path.findIndex(s=>s.id===key||s.carried?.includes(key)||s.hardware?.[key]);
     if(i<0)continue;
     const portion=Math.max(0,Math.min(1,progress*path.length-i));
     if(path[i].spin){
       p.solid.quaternion.setFromAxisAngle(p.axis,portion*(path[i].spin.degrees??360)*Math.PI/180);
       p.solid.position.copy(p.pivot).sub(p.pivot.clone().applyQuaternion(p.solid.quaternion));
       for(const item of [p.edges,p.marker].filter(Boolean)){
         item.quaternion.copy(p.solid.quaternion);item.position.copy(p.solid.position)
       }
     }else p.solid.position.fromArray(path[i].hardware?.[key]||path[i].vector).multiplyScalar(portion);
     if(!playback.inspection)p.solid.material=i===phase?partTint:i<phase?alternate:mat;
     p.edges.position.copy(p.solid.position);
     if(p.ghost)p.ghost.position.copy(p.solid.position);
     if(p.hidden){p.hidden.visible=portion>.01;p.hidden.position.copy(p.solid.position)}
   }
   redraw();playback.detail?.draw()
 }
 function fitBox(){
   if(!solid||!canvas.clientWidth||!canvas.clientHeight)return;
   cam.updateMatrixWorld();
   const {min,max}=playback?.padding||solid.geometry.boundingBox,corners=[];
   for(let x of [min.x,max.x])for(let y of [min.y,max.y])for(let z of [min.z,max.z])corners.push(v(x,y,z).project(cam));
   const length=k=>Math.max(...corners.map(p=>p[k]))-Math.min(...corners.map(p=>p[k]));
   cam.zoom=Math.min(7,Math.max(.18,1.52/Math.max(.05,length('x'),length('y'))));
   cam.updateProjectionMatrix();redraw()
 }
 function resize(){
   const w=canvas.clientWidth,h=canvas.clientHeight;if(!w||!h)return;
   renderer.setSize(w,h,false);
   const ratio=w/h,span=size*.647/Math.min(1,ratio);
   Object.assign(cam,{left:-span*ratio,right:span*ratio,top:span,bottom:-span,near:size/2000,far:size*35});
   cam.updateProjectionMatrix();redraw()
 }
 function orient(k){
   view=k;
   cam.position.copy(({iso:v(.65,-1.35,1.22),front:v(0,-1,0),top:v(0,-.00001,1),right:v(1,0,0)})[k].normalize().multiplyScalar(size*4));
   const center=solid?(playback?.padding||solid.geometry.boundingBox).getCenter(v()):v();
   cam.position.add(center);controls.target.copy(center);cam.zoom=1;controls.update();orientation.value=view;resize();fitBox()
 }
 const clear=()=>{orbit.cancel();old=null;endTravel();cancelAnimationFrame(hoverFrame);removeHover();for(const m of group.children.slice()){m.geometry.dispose();if(m.userData.mark)m.material.dispose();group.remove(m)}solid=edges=null;focus=0;redraw()};
 function paint(data,keep){
   if(renderer.getContext().isContextLost())throw Error('三维显示暂不可用，请重新打开预览。');
   const pos=new Float32Array(Uint8Array.from(atob(data.bytes),c=>c.charCodeAt(0)).buffer);
   if(!pos.length||pos.length%9||!data.faces?.length||pos.length!==data.faces.reduce((n,f)=>n+f.count*9,0)||!pos.every(Number.isFinite))
      throw Error('预览网格不完整，请重新构建。');
   endTravel();
   const stable=keep&&solid&&data.stable;
   const prior=framing();
   const ratio=cam.position.clone().multiplyScalar(1/size);
   clear();patch=null;tint='';faces=data.faces;readOnly=!!data.readOnly;
   const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(pos,3));g.computeVertexNormals();
   g.computeBoundingBox();const center=g.boundingBox.getCenter(v());origin.copy(center);g.translate(-center.x,-center.y,-center.z);
   if(!stable)size=Math.max(.1,g.boundingBox.getSize(v()).length());
   let offset=0;for(const f of faces){g.addGroup(offset,f.count*3,0);offset+=f.count*3}
   if(data.conflict)findings.paintFaces(data,g);
   solid=new T.Mesh(g,[g.attributes.color?diagnostic:mat,selected,shade,alternate,partTint]);group.add(solid);
   edges=new T.LineSegments(new T.EdgesGeometry(g,22),edgeMat);edges.visible=showLines;group.add(edges);
   findings.mark(group,data,size,center);
   if(data.conflict?.points){
      const points=data.conflict.points.map(p=>v(...p).sub(center));
      const gap=new T.Line(new T.BufferGeometry().setFromPoints(points),gapMaterial);
      gap.renderOrder=4;group.add(gap);
      for(const p of points){
         const node=new T.Mesh(new T.SphereGeometry(size*.009,12,8),dotMaterial);
         node.position.copy(p);node.renderOrder=5;group.add(node)
      }
   }
   if(stable){resume(prior);return}
   if(keep){cam.position.copy(ratio.multiplyScalar(size));controls.target.set(0,0,0);controls.update();resize()}else orient('iso');
 }
 // Clip a temporary colour overlay to the original triangles. A planar STEP
 // face can cover multiple fused parts. Never tint the entire plane on a
 // partial match, and never split or renumber the actual selectable faces.
 let patch=null;
 function fragments(panels,material){
   if(!panels?.size||!solid)return null;
   const vertices=solid.geometry.attributes.position,coords=[],offset=origin.toArray();
   function clip(poly,i,cut,sign){
     const out=[];
     let prev=poly.at(-1);
     for(const point of poly){
       const a=sign*(prev[i]-cut),b=sign*(point[i]-cut);
       if((a<0)!==(b<0)){
         const t=a/(a-b);
         out.push(prev.map((x,k)=>x+t*(point[k]-x)))
       }
       if(b>=0)out.push(point);
       prev=point
     }
     return out
   }
   solid.geometry.groups.forEach((g,i)=>{
     const boxes=panels.get(faces[i].id);if(!boxes||boxes.length>24)return;
     for(let start=g.start;start<g.start+g.count;start+=3){
       const points=[0,1,2].map(n=>v().fromBufferAttribute(vertices,start+n).toArray());
       for(const b of boxes){
         let poly=points;
         for(let j=0;j<3&&poly.length>2;j++){
           poly=clip(poly,j,b[j]-offset[j]-.002,1);
           poly=clip(poly,j,b[j+3]-offset[j]+.002,-1)
         }
         for(let k=1;k+1<poly.length;k++)coords.push(...poly[0],...poly[k],...poly[k+1])
       }
     }
   });
   if(!coords.length)return null;
   const geo=new T.BufferGeometry();
   geo.setAttribute('position',new T.Float32BufferAttribute(coords,3));geo.computeVertexNormals();
   return new T.Mesh(geo,material)
 }
 function highlightPart(part){highlight(part?.ids||[],'part',part)}
 function highlight(ids=[],soft=false,part=null){
   if(!solid)return;
   removeHover();const next=ids.length?(soft==='part'?'p':soft?'s':'h')+ids.join(','):'';
   if(tint===next)return;
   tint=next;
   if(patch){group.remove(patch);patch.geometry.dispose();patch=null}
   if(part?.panels){patch=fragments(part.panels,partTint);if(patch)group.add(patch)}
   const include=new Set(ids);
   solid.geometry.groups.forEach((g,i)=>g.materialIndex=include.has(faces[i]?.id)?(soft==='part'?4:soft?2:1):0);redraw()
 }
 // Reuse the model's face groups to draw the part buttons once per draft.
 // The view camera, the user's framing and the on-screen framebuffer are untouched.
 function partImages(parts,dim=108){
   if(!solid||(dim===108&&solid.geometry.attributes.position.count>180000)||renderer.getContext().isContextLost())return null;
   const geometry=solid.geometry,groups=geometry.groups;
   const old=groups.map(g=>g.materialIndex),previous=renderer.getRenderTarget();
   const target=new T.WebGLRenderTarget(dim,dim,{depthBuffer:true,stencilBuffer:false});
   const pale=mat.clone(),blue=mat.clone(),neutral=mat.clone();
   pale.color.setHex(0xd0d9e7);blue.color.setHex(0x3053ea);neutral.color.setHex(0x7889a9);
   const scene=new T.Scene(),model=new T.Mesh(geometry,[pale,blue,neutral]);
   scene.add(model);
   for(const item of world.children)if(item.isLight)scene.add(item.clone());
   const camera=new T.OrthographicCamera(-1,1,1,-1,.001*size,10*size);
   camera.up.set(0,0,1);camera.position.set(.78,-1.25,.83).normalize().multiplyScalar(3*size);
   camera.lookAt(0,0,0);camera.updateMatrixWorld();
   const {min,max}=geometry.boundingBox;
   let half=.001;
   for(let x of [min.x,max.x])for(let y of [min.y,max.y])for(let z of [min.z,max.z]){
      const point=v(x,y,z).project(camera);half=Math.max(half,Math.abs(point.x),Math.abs(point.y))
   }
   camera.zoom=.98/half;camera.updateProjectionMatrix();
   const thumb=document.createElement('canvas');thumb.height=thumb.width=dim;
   const ctx=thumb.getContext('2d'),buffer=new Uint8Array(dim*dim*4);
   try{
      renderer.setRenderTarget(target);
      return parts.map(part=>{
         const ids=part?.ids,extra=fragments(part?.panels,blue);
         if(extra)scene.add(extra);
         const colored=new Set(ids||[]);
         groups.forEach((g,i)=>g.materialIndex=!ids?2:colored.has(faces[i].id)?1:0);
         try{renderer.render(scene,camera)}
         finally{if(extra){scene.remove(extra);extra.geometry.dispose()}}
         renderer.readRenderTargetPixels(target,0,0,dim,dim,buffer);
         const pixels=ctx.createImageData(dim,dim);
         for(let j=0;j<dim;j++)pixels.data.set(buffer.subarray(j*dim*4,(j+1)*dim*4),(dim-1-j)*dim*4);
         ctx.putImageData(pixels,0,0);
         return thumb.toDataURL('image/png')
      })
   }catch{return null}
   finally{
     groups.forEach((g,i)=>g.materialIndex=old[i]);renderer.setRenderTarget(previous);
     target.dispose();pale.dispose();blue.dispose();neutral.dispose()
   }
 }
 function hitAt(e){
   if(!solid||playback?.probe||readOnly)return {idx:-1};
   const rect=canvas.getBoundingClientRect(),ray=new T.Raycaster();
   ray.setFromCamera({x:2*(e.clientX-rect.x)/rect.width-1,y:1-2*(e.clientY-rect.y)/rect.height},cam);
   const hit=playback?ray.intersectObjects([...playback.pieces.values()].map(x=>x.solid),false)[0]:ray.intersectObject(solid)[0];
   if(!hit)return {idx:-1};
   // A click on a displaced part must refer to the original face and position.
   const vertex=hit.faceIndex*3+(playback?playback.pieces.get(hit.object.name).start/3:0);
   const idx=solid.geometry.groups.findIndex(o=>vertex>=o.start&&vertex<o.start+o.count);
   return {idx,point:hit.object.worldToLocal(hit.point.clone()).add(origin).toArray()}
 }
 canvas.addEventListener('pointermove',e=>{
    if(!overFace||!solid||e.pointerType==='touch'||e.buttons||readOnly)return;
    cancelAnimationFrame(hoverFrame);
    hoverFrame=requestAnimationFrame(()=>{
       const {idx,point}=hitAt(e);
       const hint=idx>=0&&solid?overFace(faces[idx],point):null;
       const text=hint?.label||hint||'';
       if(idx===hovering&&text===canvas.title)return;
       removeHover();
       if(!text)return;
       hovering=idx;canvas.title=text;canvas.style.cursor='pointer';
       if(hint.noTint||playback)return;
       const group=solid.geometry.groups[idx];
       if(!group.materialIndex){group.materialIndex=3;renderer.render(world,cam)}
    })
 });
 const stopHover=()=>{cancelAnimationFrame(hoverFrame);removeHover()};
 canvas.addEventListener('pointerleave',stopHover);
 canvas.addEventListener('pointercancel',stopHover);
 // Empty space beside the part list and below the frame belongs to the model too.
 // Forward only a gesture started on bare stage. Native pointer capture takes over.
 const stage=canvas.closest('#stage');
 if(stage){
   for(const type of ['pointerdown','wheel','contextmenu'])stage.addEventListener(type,e=>{
     if(e.target!==stage||!solid||!canvas.clientWidth)return;
     if(type==='pointerdown'){
       canvas.dispatchEvent(new PointerEvent(type,e));old=null
     }else if(type==='wheel')canvas.dispatchEvent(new WheelEvent(type,e));
     e.preventDefault()
   },{passive:false})
 }
 canvas.addEventListener('pointerdown',e=>{stopHover();old=[e.clientX,e.clientY]});
 canvas.addEventListener('pointerup',e=>{
   if(orbit.dragged()||playback?.probe||readOnly||!old||!solid||Math.hypot(e.clientX-old[0],e.clientY-old[1])>4||e.button)return;
   const {idx,point}=hitAt(e),face=faces[idx]||null;
   if(playback&&!face)return;
   focus=face?face.id:0;onPick(face,point)
 });
 controls.addEventListener('change',stopHover);
 let handling=false;
 controls.addEventListener('start',()=>{handling=true});
 controls.addEventListener('end',()=>{handling=false});
 controls.addEventListener('change',()=>{if(handling)orientation.value=view='custom';redraw()});
 new ResizeObserver(resize).observe(canvas);orientation.onchange=()=>orient(orientation.value);
 return {paint,clear,beginTravel,seekTravel,endTravel,jointDetail,showContact,beginGauge,showGauge,highlight,highlightPart,partImages,framing,workspaceFrame:()=>playback?.previous||framing(),resume,project,orient,listen(fn){redrawNote=fn},hover(fn){overFace=fn},action(k){
   if(k==='fit'){orient('iso');return}
   if(k==='edges'){showLines=!showLines;if(edges)edges.visible=showLines;if(playback?.wire)playback.wire.visible=showLines;if(playback)for(const p of playback.pieces.values())p.edges.visible=showLines;redraw();playback?.detail?.draw();return showLines}
   cam.zoom=Math.min(28,Math.max(.15,cam.zoom*(k==='plus'?1.22:1/1.22)));cam.updateProjectionMatrix();redraw()
 }}
}
