'use strict';
// All objects, including the reference and every check volume, share SCA world coordinates.
function makePreviewView(canvas,anchor,onRotate){
 const T=THREE,V=(...x)=>new T.Vector3(...x),scene=new T.Scene(),cam=new T.OrthographicCamera(-1,1,1,-1,.001,1e6);
 cam.up.set(0,0,1);
 const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true});
 renderer.outputEncoding=T.sRGBEncoding;renderer.setPixelRatio(Math.min(devicePixelRatio,2));
 const controls=new T.OrbitControls(cam,canvas);
 controls.minZoom=.025;controls.maxZoom=1500;controls.screenSpacePanning=true;
 const light=(x,y,z,c,i)=>{const l=new T.DirectionalLight(c,i);l.position.set(x,y,z);scene.add(l)};
 const sky=new T.HemisphereLight(0xffffff,0xb3c7ee,.65);sky.position.set(0,0,1);scene.add(sky);
 light(-4,-6,9,0xffffff,.74);light(6,-2,3,0xf4f7ff,.38);light(0,3,4,0xbacfff,.52);
 let data=null,source=null,view='iso',span=1,box=null,hot=null,stage=null,grid=null,cut=null,tool=null,where=null;
 const objects=new T.Group();scene.add(objects);
 const dirs={iso:[.84,-1.6,.92],right:[1,0,0],front:[0,-1,0],top:[0,-.00001,1]};
 const size=b=>V(...b.slice(3)).sub(V(...b)).length()||1;
 const center=b=>V(...b.slice(3)).add(V(...b)).multiplyScalar(.5);
 const union=(a,b)=>a&&b?a.map((n,i)=>i<3?Math.min(n,b[i]):Math.max(n,b[i])):a||b;
 const dispose=obj=>{if(!obj)return;obj.parent?.remove(obj);obj.geometry?.dispose();obj.material?.dispose()};
 function wipe(){
    objects.children.slice().forEach(dispose);dispose(cut);cut=null;tool=null;
    renderer.clippingPlanes=[];where=null;anchor.hidden=true
 }
 function redraw(){
    if(!data||!canvas.clientHeight)return;
    renderer.render(scene,cam);
    if(!where)return;
    const xy=where.clone().project(cam),w=canvas.clientWidth,h=canvas.clientHeight;
    let x=(1+xy.x)*w/2,y=(1-xy.y)*h/2;
    anchor.hidden=x<12||y<12||x>w-12||y>h-12;
    anchor.style.transform='translate('+Math.round(x+canvas.offsetLeft)+'px,'+Math.round(y+canvas.offsetTop)+'px)';
    anchor.classList.toggle('pv-left',x>w/2);anchor.classList.toggle('pv-down',y<h*.26)
 }
 function resize(){
    const w=canvas.clientWidth,h=canvas.clientHeight;if(!w||!h)return;
    renderer.setSize(w,h,false);
    const ratio=w/h,s=span*.562/Math.min(1,ratio);
    Object.assign(cam,{left:-s*ratio,right:s*ratio,top:s,bottom:-s,near:span*.00001,far:span*100});
    cam.updateProjectionMatrix();redraw()
 }
 function aim(b,orient){
    if(!b)return;
    const direction=dirs[orient]?V(...dirs[orient]).normalize():cam.position.clone().sub(controls.target).normalize();
    view=orient||view;
    const at=center(b);controls.target.copy(at);cam.position.copy(at).addScaledVector(direction,span*6);
    cam.zoom=Math.max(.025,Math.min(1500,span/size(b)));controls.update();resize()
 }
 function orient(k){if(!data)return;aim(box,k==='fit'?null:k)}
 function read(bytes){
    const raw=atob(bytes),u=new Uint8Array(raw.length);
    for(let i=0;i<u.length;i++)u[i]=raw.charCodeAt(i);
    const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(new Float32Array(u.buffer),3));
    g.computeVertexNormals();return g
 }
 function solid(bytes,color,alpha,line,opacity=.7,diagnostic=null){
    if(!bytes)return null;
    const g=read(bytes);
    if(alpha>0){
       if(diagnostic)findings.paintFaces(diagnostic,g);
       const m=new T.MeshStandardMaterial({color:g.attributes.color?0xffffff:color,vertexColors:!!g.attributes.color,metalness:.16,roughness:.64,side:T.DoubleSide,
         transparent:alpha<1,opacity:alpha,depthWrite:alpha===1,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1});
       const mesh=new T.Mesh(g,m);objects.add(mesh)
    }
    if(line!==null&&g.attributes.position.count<480000){
       const ghost=alpha===0,edge=new T.EdgesGeometry(g,20);
       const opts={color:line,transparent:true,opacity,depthTest:!ghost,depthWrite:false};
       const pen=ghost?new T.LineDashedMaterial({...opts,dashSize:span*.009,gapSize:span*.006}):new T.LineBasicMaterial(opts);
       const obj=new T.LineSegments(edge,pen);if(ghost){obj.computeLineDistances();obj.renderOrder=6}objects.add(obj)
    }
    if(!alpha)g.dispose();
    return g
 }
 function clear(){
    wipe();dispose(grid);grid=null;source=data=box=stage=null;
    renderer.clear()
 }
 // Triangle/plane intersections outline the visible slice. They do not supply any of the measurements.
 function section(axis,fraction){
    dispose(cut);cut=null;renderer.clippingPlanes=[];
    if(axis&&box){
       const n='xyz'.indexOf(axis),val=box[n]+(box[n+3]-box[n])*fraction,normal=V();normal.setComponent(n,-1);
       renderer.clippingPlanes=[new T.Plane(normal,val)];
       const a=stage?.getAttribute('position')?.array||[],lines=[];
       for(let i=0;i<a.length;i+=9){
          const start=lines.length;
          for(let j=0;j<3;j++){
             const k=i+j*3,h=i+(j+1)%3*3,t=a[k+n],u=a[h+n];
             if((t<=val)===(u<=val))continue;
             const f=(val-t)/(u-t);
             for(let q=0;q<3;q++)lines.push(q===n?val-span*1e-6:a[k+q]+(a[h+q]-a[k+q])*f)
          }
          if(lines.length-start!==6)lines.length=start
       }
       if(lines.length){
          const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(lines,3));
          cut=new T.LineSegments(g,new T.LineBasicMaterial({color:0x3052ee,depthTest:false,transparent:true}));
          cut.renderOrder=9;scene.add(cut)
       }
    }
    redraw()
 }
 function pose(f){
    const r=data?.layers?.[data.layer];if(!r||!r.kind.endsWith('_arc'))return;
    const [x,y,z,radius,width,h,start,sweep]=r.resolved;
    if(!tool){
      tool=new T.Mesh(new T.CylinderGeometry(width,width,h,64),new T.MeshStandardMaterial({color:0x0c8879,transparent:true,opacity:.78}));
      tool.rotation.x=Math.PI/2;objects.add(tool)
    }
    const a=(start+f*sweep)*Math.PI/180;tool.position.set(x+radius*Math.cos(a),y+radius*Math.sin(a),z+h/2);
    redraw()
 }
 function draw(base,model,opts){
    if(!model)return;
    const fresh=!source||source!==base;
    wipe();source=base;data=model;
    box=union(base?.bounds,model.bounds);
    const only=opts.mode==='base'&&base,overlay=opts.mode==='both'&&base&&model!==base;
    const current=only?base:model,mesh=current.meshes,change=!only&&model.delta,zone=!only&&model.zone;
    if(fresh){
       span=size((base||model).bounds);
       dispose(grid);
       grid=new T.GridHelper(span*1.16,22,0x839cbf,0xa7bbd6);
       grid.rotation.x=Math.PI/2;grid.position.copy(center((base||model).bounds));grid.position.z=(base||model).bounds[2]-span*.003;
       grid.material.transparent=true;grid.material.opacity=.35;grid.material.depthWrite=false;scene.add(grid)
    }
    stage=solid(mesh.sketch,change||zone?0xaabbda:0x6c8dbc,(change||zone) ? .28:1,0x27456c,(change||zone) ? .35:.76,current);
    findings.mark(objects,current,span);
    if(current.conflict?.points){
       const endpoints=current.conflict.points.map(n=>V(...n));
       const gap=new T.Line(new T.BufferGeometry().setFromPoints(endpoints),new T.LineBasicMaterial({color:0xe0550e,depthTest:false}));
       gap.renderOrder=8;objects.add(gap);
       for(const p of endpoints){
          const node=new T.Mesh(new T.SphereGeometry(span*.008,12,8),new T.MeshBasicMaterial({color:0xd4561a,depthTest:false}));
          node.position.copy(p);node.renderOrder=9;objects.add(node)
       }
    }
    if(change){
       solid(mesh.gain,0x476bfc,.9,0x1748c6);solid(mesh.loss,0xf4a952,.8,0xac570a)
    }else if(zone){
       solid(mesh.zone,0x40c9b2,.24,0x0b8d7b);solid(mesh.obstacle,0xf07336,1,0xc14418);
       pose(opts.progress)
    }else if(overlay)solid(base.meshes.sketch,0,0,0xb56613,.82);
    hot=zone?(model.obstacle||zone).bounds:change?(model.delta.gain||model.delta.loss)?.bounds:opts.region;
    if(current.conflict?.points){
       const [a,b]=current.conflict.points;
       const pad=span*.06;
       hot=[...a.map((v,i)=>Math.min(v,b[i])-pad),...a.map((v,i)=>Math.max(v,b[i])+pad)]
    }
    if(hot&&opts.label&&!zone&&!change&&!only){
       // A leader indicates the linked construction's bounds, never an inferred end point of a measurement.
       where=center(hot);anchor.querySelector('span').textContent=opts.label;anchor.hidden=false
    }
    if(fresh)aim(box,view==='custom'?'iso':view);
    section(opts.axis,opts.cut)
 }
 cursorOrbit(cam,canvas,controls,()=>objects.children,point=>renderer.clippingPlanes.every(p=>p.distanceToPoint(point)>=-.0001));
 controls.addEventListener('change',redraw);
 controls.addEventListener('start',()=>{view='custom';onRotate()});
 new ResizeObserver(resize).observe(canvas);
 return {draw,orient,section,pose,clear,fitLocal:()=>{if(hot)aim(hot,null);else orient('fit')},resize}
}
