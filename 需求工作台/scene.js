'use strict';
function makeScene(select,move){
 const T=window.THREE,view=document.querySelector('#render'),canvas=document.querySelector('#cad'),flat=document.querySelector('#flat'),labels=document.querySelector('#labels'),lines=document.querySelector('#connectors'),axis=document.querySelector('#axis');
 const V=(...a)=>new T.Vector3(...a),pi=Math.PI, full=pi*2;
 let part,p,key,idx,scope,visible=true,w=0,h=0,unit=1,labelsSpec=[],objects=[],camera,control,renderer,scene,content,zoom2=1;
 const svgLine=(x,y,u,v,color,sw=1)=>'<line x1="'+x+'" y1="'+y+'" x2="'+u+'" y2="'+v+'" stroke="'+color+'" stroke-width="'+sw+'"/>';
 const circle=(x,y,r,color)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+color+'"/>';
 try{
  renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true,preserveDrawingBuffer:true});
 }catch(e){flat.hidden=false;canvas.hidden=true;document.querySelector('#hintText').textContent='平面预览 · 点选部位 · 滚轮缩放';document.querySelector('#viewTitle').textContent='平面';document.querySelector('.camera').disabled=true}
 const mat=(color,metalness=.22,roughness=.45)=>new T.MeshStandardMaterial({color,metalness,roughness,envMapIntensity:.42,side:T.DoubleSide});
 const metal=mat(0x8897ae,.58,.4),wall=mat(0x75869e,.52,.42),edge=mat(0xa9b6c8,.52,.38),dark=mat(0x465469,.22,.57),bright=mat(0x2252d8,.23,.44),blue=new T.MeshBasicMaterial({color:0x3364fa,side:T.DoubleSide}),pale=new T.MeshBasicMaterial({color:0x81abff,side:T.DoubleSide});
 function texture(n,paint){
   const can=document.createElement('canvas');can.width=n;can.height=n;const c=can.getContext('2d');paint(c,n);return new T.CanvasTexture(can)
 }
 const shadow=texture(512,(c,n)=>{const g=c.createRadialGradient(n/2,n/2,0,n/2,n/2,n/2);for(const [a,v] of [[0,.4],[.62,.36],[.78,.23],[.9,.06],[1,0]])g.addColorStop(a,'rgba(29,46,81,'+v+')');c.fillStyle=g;c.fillRect(0,0,n,n)});
 const shmat=new T.MeshBasicMaterial({map:shadow,transparent:true,depthWrite:false});
 if(renderer){
  scene=new T.Scene();camera=new T.OrthographicCamera(-1,1,1,-1,.1,2000);camera.up.set(0,0,1);
  renderer.outputEncoding=T.sRGBEncoding;renderer.setPixelRatio(Math.min(2,window.devicePixelRatio||1));
  const env=texture(512,(c,n)=>{const g=c.createLinearGradient(0,0,0,n);for(const [a,v] of [[0,'#edf1fa'],[.28,'#e6edfc'],[.42,'#9eacc0'],[.5,'#4c5873'],[.65,'#727e95'],[1,'#ffffff']])g.addColorStop(a,v);c.fillStyle=g;c.fillRect(0,0,n,n);for(const [x,b] of [[25,70],[175,37],[315,64],[444,22]]){c.fillStyle='#ffffff';c.fillRect(x,26,b,240);c.fillStyle='#263143';c.fillRect(x+b+16,140,15,192)}});
  env.mapping=T.EquirectangularReflectionMapping;env.encoding=T.sRGBEncoding;scene.environment=env;
  const light=(a,b,c,color,intensity)=>{let l=new T.DirectionalLight(color,intensity);l.position.set(a,b,c);scene.add(l)};
  scene.add(new T.HemisphereLight(0xeef4ff,0x8994b2,.41));
  light(-3,-4,7,0xffffff,1.28);light(4,4,3,0xe2edff,.88);light(-2,3,1,0xe2edff,.88);
  control=new T.OrbitControls(camera,canvas);control.enablePan=false;control.minZoom=.62;control.maxZoom=3.4;control.rotateSpeed=.68;control.maxPolarAngle=pi-.012;
  cursorOrbit(camera,canvas,control,()=>objects);
  control.addEventListener('change',draw);control.addEventListener('start',()=>{});
  content=new T.Group();scene.add(content)
 }
 function mesh(g,m,k,position=[0,0,0],id=-1){
  const o=new T.Mesh(g,m);o.position.set(...position);o.userData={k,id};content.add(o);if(k)objects.push(o);return o
 }
 function spin(profile,m,k,x=0,y=0,id=-1){
   const g=new T.LatheGeometry(profile.map(([a,b])=>new T.Vector2(a,b)),id<0?144:64);
   g.rotateX(pi/2);return mesh(g,m,k,[x,y,0],id)
 }
 const ring=(x,y,z,r,t,m)=>mesh(new T.RingGeometry(r,r+t,96),m,null,[x,y,z]);
 const bolt=(r,i)=>[Math.cos(i*pi/4)*r,Math.sin(i*pi/4)*r];
 const metalFace=mat(0x8493a8,.46,.47);
 const faceFinish=texture(512,(c,n)=>{
   const g=c.createRadialGradient(256,256,91,256,256,163);
   [[0,'#657180'],[.13,'#afbacb'],[.31,'#d6dce4'],[.75,'#f9fbff'],[1,'#ffffff']].forEach(([a,k])=>g.addColorStop(a,k));c.fillStyle=g;c.fillRect(0,0,n,n);
   const wash=c.createLinearGradient(20,456,506,115);wash.addColorStop(0,'rgba(68,80,102,.22)');wash.addColorStop(.58,'rgba(68,80,102,0)');wash.addColorStop(1,'rgba(68,80,102,.24)');
   c.fillStyle=wash;c.fillRect(0,0,n,n)
 });
 faceFinish.offset.set(.5,.5);faceFinish.repeat.set(1/152,1/152);metalFace.map=faceFinish;
 function disc(R,z,reversed=false){
   const shape=new T.Shape();shape.absarc(0,0,R,0,full,false);
   const cut=(x,y,r)=>{const a=new T.Path();a.absarc(x,y,r,0,full,true);shape.holes.push(a)};
   cut(0,0,p.bore/2);
   for(let i=0;i<8;i++)if((p.pcd+p.holes[i])/2<R)cut(...bolt(p.pcd/2,i),p.holes[i]/2);
   const g=new T.ShapeGeometry(shape,72);
   mesh(g,z?metalFace:metal,'od',[0,0,z])
 }
 function flange(){
   const R=p.od/2,B=p.bore/2,P=p.pcd/2;
   const fr=Math.min(2,Math.max(.05,R-P-Math.max(...p.holes)/2-.04));
   const sh=mesh(new T.PlaneGeometry(R*2.54,R*2.44),shmat,null,[1,-2,-.9]);sh.renderOrder=-1;
   let q=[];
   for(let i=0;i<=12;i++){let a=(i/12-1)*pi/2;q.push([R-fr+fr*Math.cos(a),fr+fr*Math.sin(a)])}
   spin(q,wall,'od');spin([[R,fr],[R,10-fr]],wall,'od');q=[];
   for(let i=0;i<=12;i++){let a=i*pi/24;q.push([R-fr+fr*Math.cos(a),10-fr+fr*Math.sin(a)])}
   spin(q,edge,'od');disc(R-fr,10);disc(R-fr,0,true);
   q=[];for(let i=0;i<=16;i++){let a=i*pi/32;q.push([30.5-3*Math.sin(a),13-3*Math.cos(a)])}
   spin(q,wall,'bore');spin([[27.5,13],[27.5,29.72]],metal,'bore');
   spin([[27.5,29.72],[27.22,30]],edge,'bore');
   ring(0,0,30,B+.24,27.22-B-.24,metal);spin([[B+.24,30],[B,29.76]],edge,'bore');spin([[B,29.76],[B,0]],key==='bore'?bright:dark,'bore');
   if(key==='bore')ring(0,0,30.09,B-.05,.6,blue);
   if(key==='od')ring(0,0,10.09,R-2.6,.5,blue);
   function dashes(z){
     const curve=new T.EllipseCurve(0,0,P,P,0,full);
     const g=new T.BufferGeometry().setFromPoints(curve.getPoints(288));
     const ob=new T.Line(g,new T.LineDashedMaterial({color:key==='pcd'?0x2058f7:0x5f83dc,dashSize:1.9,gapSize:1.2,transparent:true,opacity:key==='pcd'?.97:.65}));
     ob.computeLineDistances();ob.position.z=z;content.add(ob)
   }
   if(['holes','pcd'].includes(key)&&visible)dashes(10.12);
   for(let i=0;i<8;i++){
     const [x,y]=bolt(P,i),r=p.holes[i]/2;
     const selected=key==='holes'&&i===idx;
     const linked=(key==='holes'&&scope==='all')||key==='pcd';
     spin([[r,10],[r,0]],selected||linked?bright:dark,'holes',x,y,i);
     const hit=mesh(new T.CircleGeometry(r+.7,56),new T.MeshBasicMaterial({visible:false,side:T.DoubleSide}),'holes',[x,y,10.04],i);
     hit.userData.proxy=true;
     ring(x,y,10.07,r-.03,selected?.58:linked?.39:.17,selected?blue:linked?pale:edge);
     if(selected)ring(x,y,10.1,r+.64,.26,blue)
   }
   const center=mesh(new T.CircleGeometry(B,72),new T.MeshBasicMaterial({visible:false,side:T.DoubleSide}),'bore',[0,0,30.03]);center.userData.proxy=true
 }
 function profile(points,x,l,k,m){
   const s=new T.Shape();points.forEach(([y,z],i)=>i?s.lineTo(y,z):s.moveTo(y,z));s.closePath();
   const g=new T.ExtrudeGeometry(s,{depth:l,bevelEnabled:false});
   g.applyMatrix4(new T.Matrix4().set(0,0,1,0,1,0,0,0,0,1,0,0,0,0,0,1));
   const o=mesh(g,m,k,[x,-p.depth/2,0]);
   const wire=new T.LineSegments(new T.EdgesGeometry(g,20),new T.LineBasicMaterial({color:0x465875,transparent:true,opacity:.35}));o.add(wire)
 }
 function stand(){
   const {width:W,height:H,depth:D,angle,thick,gap,charge}=p;
   const f=thick+6.5,t=f+(H-22)/Math.tan(angle*pi/180);
   mesh(new T.PlaneGeometry(W*1.72,D*1.76),shmat,null,[0,0,-1.5]);
   const highlighted=matStand[0],base=matStand[1];
   profile([[0,0],[D,0],[D,5],[0,5]],-W/2,W,'depth',['depth','width'].includes(key)?highlighted:base);
   profile([[f,5],[f+6,5],[f+6,22],[t+6,H],[t,H],[f,22]],-W/2,W,'angle',['height','angle'].includes(key)?highlighted:base);
   for(const [x,len] of charge?[[-W/2,(W-gap)/2],[gap/2,(W-gap)/2]]:[[-W/2,W]])
      if(len>0)profile([[0,5],[f,5],[f,22],[5,22],[5,32],[0,32]],x,len,'gap',['thick','gap','charge'].includes(key)?highlighted:base)
 }
 const matStand=[mat(0x5574c5,.29,.47),mat(0x8b9bb1,.47,.37)];
 function setCam(type='iso'){
   if(!renderer){zoom2=1;draw();return}
   const [x,y,z]=({iso:part==='flange'?[86,-145,223]:[124,-175,97],front:[0,-1,.0001],top:[0,-.001,1],side:[1,0,0.0001]})[type];
   camera.position.copy(V(x,y,z).normalize().multiplyScalar(460));camera.zoom=1;camera.updateProjectionMatrix();
   control.target.set(0,0,0);control.update();draw()
 }
 function rebuild(){
   if(!p)return;
   if(renderer){
    content.traverse(o=>{if(o.geometry)o.geometry.dispose();if(o.isLine||o.userData.proxy)o.material.dispose()});content.clear();objects=[];
    content.position.z=part==='flange'?-12:-p.height*.45;
    if(part==='flange')flange();else stand()
   }
   resize()
 }
 function resize(){
   w=view.clientWidth;h=view.clientHeight;if(!p||!w||!h)return;
   const dim=part==='flange'?p.od:Math.max(p.width*1.12,p.depth,p.height*1.13);
   unit=Math.min(w*(w<600?.72:.665), h*(h<470?.64:.73))/dim*(part==="stand"?.845:1);
   if(renderer){
     camera.left=-w/2/unit;camera.right=-camera.left;
     camera.top=(h*.5-(h<470?0:18))/unit;camera.bottom=camera.top-h/unit;
     camera.updateProjectionMatrix();renderer.setSize(w,h,false)
   }else{flat.width=w*2;flat.height=h*2}
   draw()
 }
 function flatDraw(){
   const g=flat.getContext('2d'),u=unit*zoom2;
   g.setTransform(2,0,0,2,0,0);g.clearRect(0,0,w,h);g.translate(w/2,h/2-(h<470?0:18));g.scale(u,-u);
   const c=(x,y,r,fill,border='#546782',sw=.24)=>{g.beginPath();g.arc(x,y,r,0,full);g.fillStyle=fill;g.fill();g.strokeStyle=border;g.lineWidth=sw;g.stroke()};
   if(part==='flange'){
    const a=g.createLinearGradient(-48,-36,42,48);['#8494ac','#eef2f8','#aabace','#eceff7'].forEach((k,i)=>a.addColorStop(i/3,k));
    c(0,0,p.od/2,a);c(0,0,p.od/2-2,a);c(0,0,27.5,a);c(0,0,p.bore/2,'#edf2fa',key==='bore'?'#295eea':'#637690',.6);
    for(let i=0;i<8;i++){const on=key==='pcd'||key==='holes'&&(scope==='all'||idx===i);c(...bolt(p.pcd/2,i),p.holes[i]/2,on?'#ccdbff':'#edf2fa',on?'#315be9':'#64758d',on?.85:.4)}
   }else{
    let Y=-p.height*.45;
    g.fillStyle='#aebdd7';g.fillRect(-p.width/2,Y,p.width,p.height);g.fillStyle='#7588a5';g.fillRect(-p.width/2,Y,p.width,5);g.fillStyle='#587beb';
    g.fillRect(-p.width/2,Y+5,p.width,27);if(p.charge){g.fillStyle='#adc1dd';g.fillRect(-p.gap/2,Y+5,p.gap,27)}
   }
 }
 function proj(pt){
    if(renderer){const v=V(...pt);v.z+=content.position.z;v.project(camera);return [(v.x+1)*w/2,(1-v.y)*h/2]}
    return [w/2+pt[0]*unit*zoom2,h/2-(h<470?0:18)-(part==='flange'?pt[1]:pt[2]-p.height*.45)*unit*zoom2]
 }
 function draw(){
   if(!w||!h||!p)return;
   if(renderer){renderer.render(scene,camera);let a='';const q=camera.quaternion.clone().invert();
     for(const [name,col,dir] of [['X','#cb5265',V(1,0,0)],['Y','#34946e',V(0,1,0)],['Z','#3d66d9',V(0,0,1)]]){
       let v=dir.applyQuaternion(q),x=v.x*29,y=-v.y*29;
       if(Math.hypot(x,y)<4)continue;
       a+=svgLine(0,0,x,y,col,1.6)+circle(x,y,3,col)+'<text x="'+x*1.36+'" y="'+(y*1.36+4)+'" fill="'+col+'" font-family="Arial" text-anchor="middle" font-size="11" font-weight="bold">'+name+'</text>'
     }axis.innerHTML=a+circle(0,0,3,'#697c9b');
   }else{flatDraw();axis.innerHTML=''}
   if(!visible){lines.innerHTML='';labels.innerHTML='';return}
   const frac=(r,x,y)=>[r*x,r*y,10];
   const configs=part==='flange'?
    [['holes','孔径','Ø'+p.holes[idx],[...bolt(p.pcd/2,idx),10]],['bore','中心孔','Ø'+p.bore,[0,0,30]],['pcd','PCD',p.pcd,[...bolt(p.pcd/2,3.54),10]],['od','外径','Ø'+p.od,frac(p.od/2,-.707,-.707)]]:
    [['width','宽度',p.width,[-p.width/2,-p.depth/2,3]],['angle','倾角',p.angle+'°',[p.width/2,p.thick+6.5+(p.height-22)/Math.tan(p.angle*pi/180)-p.depth/2,p.height]],['height','高度',p.height,[-p.width/2,p.thick+6.5+(p.height-22)/Math.tan(p.angle*pi/180)-p.depth/2,p.height]],['gap','槽宽',p.charge?p.gap:'未开槽',[0,-p.depth/2,22]]];
   let items=configs.map(([k,label,value,pt])=>({k,label,value,xy:proj(pt)}));
   items.sort((a,b)=>a.xy[0]-b.xy[0]);
   let path='',tags='';
   for(const side of [0,1]){
     const list=items.slice(2*side,2*side+2).sort((a,b)=>a.xy[1]-b.xy[1]);
     for(let j=0;j<list.length;j++){
       const {k,label,value,xy:[x,y]}=list[j],on=key===k;
       let tx=side?w-Math.max(w<590?42:68,w*.111):Math.max(w<590?42:68,w*.111);
       const ty=j?Math.min(h-(h<470?65:125),Math.max(h*.64,y+30)):Math.max(h<470?77:111,Math.min(h*.325,y-33));
       const color=on?'#345fe5':'#899ab5',elbow=tx+(side?-1:1)*Math.min(w*.074,55);
       path+='<path d="M'+x+' '+y+' L'+elbow+' '+ty+' L'+tx+' '+ty+'" fill="none" stroke="'+color+'" stroke-width="'+(on?1.8:1.2)+'"/>'+circle(x,y,4.4,'#fff')+circle(x,y,3.1,color);
       tags+='<button class="callout '+(on?'hi':'')+'" style="left:'+tx+'px;top:'+ty+'px" data-focus="'+k+'" aria-label="'+label+' '+value+'"><small>'+label+'</small>'+(k==='pcd'&&w<590?'PCD ':'')+value+'</button>'
     }
   }
   lines.innerHTML=path;labels.innerHTML=tags
 }
 let down;
 const el=renderer?canvas:flat;
 el.addEventListener('pointerdown',e=>down=[e.clientX,e.clientY]);
 el.addEventListener('pointermove',e=>{if(e.buttons&&down&&Math.hypot(e.clientX-down[0],e.clientY-down[1])>5&&renderer)move()});
 el.addEventListener('pointerup',e=>{
   if(!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>5)return;
   const r=el.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;
   if(renderer){
     const ray=new T.Raycaster();ray.setFromCamera({x:2*x/w-1,y:1-2*y/h},camera);
     const hit=ray.intersectObjects(objects,false)[0];if(hit){const {k,id}=hit.object.userData;select(k,id)}
   }else if(part==='flange'){
     for(let i=0;i<8;i++){let [a,b]=proj([...bolt(p.pcd/2,i),0]);if(Math.hypot(a-x,b-y)<p.holes[i]/2*unit*zoom2+4){select('holes',i);return}}
     select(Math.hypot(x-w/2,y-h/2)<unit*zoom2*27?'bore':'od',-1)
   }else select(y>h*.55?'gap':'angle',-1)
 });
 if(!renderer)flat.onwheel=e=>{e.preventDefault();zoom(e.deltaY<0?1.1:.91)};
 const zoom=f=>{if(renderer){camera.zoom=f?Math.min(3.4,Math.max(.62,camera.zoom*f)):1;camera.updateProjectionMatrix()}else zoom2=f?Math.max(.6,Math.min(2.5,zoom2*f)):1;draw()};
 new ResizeObserver(resize).observe(view);
 return {update(model,data,field,i,target,dims){const reset=part!==model;part=model;p=data;key=field;idx=i;scope=target;visible=dims;if(reset)setCam();rebuild()},zoom,setCam,renderer:!!renderer}
}
