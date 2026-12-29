'use strict';
// Orthographic cameras. Keep OrbitControls' normal pan, touch gestures and up axis.
// A drag stores one 3D point, not the hit on each frame (which would jump across edges).
function cursorOrbit(camera,canvas,controls,meshes,visible=()=>true){
  const T=THREE, ray=new T.Raycaster(), active=new Set();
  let anchor=null,dragged=false,marker=null;
  const vector=()=>new T.Vector3();
  function ndc(event){
    const b=canvas.getBoundingClientRect();
    if(!b.width||!b.height)return null;
    return new T.Vector2(2*(event.clientX-b.left)/b.width-1,1-2*(event.clientY-b.top)/b.height);
  }
  function locate(screen){
    camera.updateMatrixWorld();
    ray.setFromCamera(screen,camera);
    ray.near=camera.near;ray.far=camera.far;
    const shapes=meshes().filter(x=>x?.visible&&x.isMesh);
    const hit=ray.intersectObjects(shapes,false).find(e=>visible(e.point));
    if(hit)return hit.point.clone();
    // In empty space keep the cursor at the depth of the working plane.
    const z=controls.target.clone().project(camera).z;
    return vector().set(screen.x,screen.y,z).unproject(camera);
  }
  function pin(point,screen){
    camera.updateMatrixWorld();
    const depth=point.clone().project(camera).z;
    const world=vector().set(screen.x,screen.y,depth).unproject(camera);
    const offset=point.clone().sub(world);
    camera.position.add(offset);controls.target.add(offset);
    camera.updateMatrixWorld();
  }
  function hide(){
    anchor=null;
    if(marker)marker.hidden=true;
    canvas.classList.remove('orbit-active');
  }
  function mark(){
    if(!canvas.parentElement)return;
    if(!marker){
      marker=document.createElement('span');marker.className='orbit-pivot';
      marker.setAttribute('aria-hidden','true');
      marker.style.cssText='position:absolute;width:10px;height:10px;box-sizing:border-box;border:2px solid white;background:#375ae8;border-radius:50%;box-shadow:0 0 0 1px #304da2a6;pointer-events:none;transform:translate(-50%,-50%);z-index:4';
      canvas.parentElement.append(marker);
    }
    marker.style.left=canvas.offsetLeft+(anchor.screen.x+1)*canvas.clientWidth/2+'px';
    marker.style.top=canvas.offsetTop+(1-anchor.screen.y)*canvas.clientHeight/2+'px';
    marker.hidden=false;canvas.classList.add('orbit-active');
  }
  canvas.addEventListener('pointerdown',e=>{
    if(!controls.enabled)return;
    active.add(e.pointerId);
    if(active.size!==1){dragged=true;hide();return}
    dragged=false;
    const alt=e.shiftKey||e.metaKey||e.ctrlKey;
    const rotate=e.pointerType==='touch'||(e.button===0&&!alt)||(e.button===2&&alt);
    if(!(rotate&&controls.enableRotate||e.button===1&&controls.enableZoom))return;
    const screen=ndc(e);
    if(screen)anchor={screen,x:e.clientX,y:e.clientY,id:e.pointerId,point:null};
  },true);
  canvas.addEventListener('pointermove',e=>{
    if(!anchor||e.pointerId!==anchor.id||anchor.point)return;
    if(Math.hypot(e.clientX-anchor.x,e.clientY-anchor.y)<=4){
      e.stopImmediatePropagation();return
    }
    dragged=true;anchor.point=locate(anchor.screen);mark()
  },true);
  const finish=e=>{
    active.delete(e.pointerId);
    if(!active.size||anchor?.id===e.pointerId)hide();
  };
  for(const event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,finish,true);
  // Installed before render listeners; update both camera and orbit target in the
  // same frame so that pointer-up, redraw and restoring a saved view cannot jump.
  controls.addEventListener('change',()=>{if(anchor?.point)pin(anchor.point,anchor.screen)});
  canvas.addEventListener('wheel',e=>{
    if(!controls.enabled||!controls.enableZoom||!e.deltaY)return;
    const screen=ndc(e);if(!screen)return;
    e.preventDefault();e.stopImmediatePropagation();
    if(active.size)return;
    const pixels=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?canvas.clientHeight:1);
    const zoom=T.MathUtils.clamp(camera.zoom*Math.exp(-T.MathUtils.clamp(pixels,-140,140)*.00165),controls.minZoom,controls.maxZoom);
    if(camera.zoom===zoom)return;
    // In orthographic projection the in-plane correction does not depend on depth.
    camera.updateMatrixWorld();
    const point=vector().set(screen.x,screen.y,0).unproject(camera);
    controls.dispatchEvent({type:'start'});
    camera.zoom=zoom;camera.updateProjectionMatrix();pin(point,screen);
    controls.dispatchEvent({type:'change'});controls.dispatchEvent({type:'end'});
  },{capture:true,passive:false});
  return {dragged:()=>dragged,cancel:()=>{active.clear();hide();dragged=true}}
}
