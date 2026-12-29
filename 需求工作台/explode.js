'use strict';
// A local exploded diagram, never a constraint solver or a modification of the design.
// Return displacements in model coordinates. The camera is read once and never moved.
function planExplosion(assembly,joint,project,width,height,stageHeight=height){
  const rows=new Map(assembly.parts.map(p=>[p.id,p]));
  const edges=new Map(assembly.parts.map(p=>[p.id,new Set()]));
  function link(a,b){
    if(!edges.has(a)||!edges.has(b)||a===b)return;
    edges.get(a).add(b);edges.get(b).add(a)
  }
  const hardware=new Set(Object.values(joint.hardware||{}));
  for(const p of rows.values())if(!hardware.has(p.id))link(p.id,p.parent);
  for(const e of assembly.interfaces||[])link(e.a,e.b);
  // A cap attached only to a post follows it. A shelf supported on both sides
  // stays with the rest of the case, even if the part tree lists only one parent.
  function branch(id,other){
    const fixed=new Set([other]);
    for(const p of rows.values())if(!p.parent&&p.id!==id)fixed.add(p.id);
    for(const k of fixed)for(const n of edges.get(k))if(n!==id)fixed.add(n);
    const moving=new Set([id]);
    if(rows.get(id)?.parent)for(const k of moving)for(const n of edges.get(k))if(!fixed.has(n))moving.add(n);
    return moving
  }
  const axis='XYZ'.indexOf(joint.axis);
  const here=joint.at[0],origin=project(here),unit=i=>[0,1,2].map(j=>Number(i===j));
  const basis=[0,1,2].map(i=>project(here.map((q,j)=>q+Number(i===j))).map((q,j)=>q-origin[j]));
  const scale=Math.sqrt(basis.flat().reduce((s,q)=>s+q*q,0)/2)||1;
  const goal=Math.max(34,Math.min(90,.135*Math.min(width,height)));
  const diameter=joint.diameter_mm||joint.widths?.[0]||1;
  const minGap=(hardware.size?diameter:joint.depth_mm)+Math.max(1,diameter*.8);
  const length=Math.max(minGap,goal/scale);
  const area=b=>Array.isArray(b)&&b.length===6&&b.every(Number.isFinite);
  // Only a layout heuristic. Prefer showing the opposite half of an interface
  // if the first half would visibly slide into a neighbouring part.
  function candidate(id,other,sign){
    const members=branch(id,other);
    const boxes=[...members].map(k=>rows.get(k).bounds).filter(area);
    let blocked=false;
    for(const box of boxes)for(const next of rows.values()){
      if(hardware.has(next.id)||members.has(next.id)||next.id===other||!area(next.bounds))continue;
      const fixed=next.bounds;
      const ahead=sign>0?fixed[axis]-box[axis+3]:box[axis]-fixed[axis+3];
      if(ahead>=length||ahead< -joint.depth_mm-1)continue;
      const crosses=[0,1,2].every(i=>i===axis||Math.min(box[i+3],fixed[i+3])-Math.max(box[i],fixed[i])>.01);
      if(crosses)blocked=true
    }
    return {id,members,boxes,blocked,sign}
  }
  let side=candidate(joint.a,joint.b,-joint.sign);
  if(side.blocked){
    const opposite=candidate(joint.b,joint.a,joint.sign);
    if(!opposite.blocked&&opposite.members.size<=side.members.size)side=opposite
  }
  const {id,members,boxes,sign}=side;
  function footprint(boxes){
    const points=[];
    for(const b of boxes)for(const x of [b[0],b[3]])for(const y of [b[1],b[4]])for(const z of [b[2],b[5]])points.push(project([x,y,z]));
    return points.length?points:[origin]
  }
  const corners=footprint(boxes);
  const dx=basis[axis][0]*sign,dy=basis[axis][1]*sign;
  const room=(speed,j,max,lo,hi)=>Math.abs(speed)<1e-8?Infinity:
     Math.max(0,(speed>0?max-hi-Math.max(...corners.map(q=>q[j])):Math.min(...corners.map(q=>q[j]))-lo)/Math.abs(speed));
  const free=Math.min(room(dx,0,width,8,8),room(dy,1,height,47,10));
  const span=Math.max(minGap,Math.min(length,free));
  const vector=unit(axis).map(q=>sign*span*q);
  // Looking straight down the pin or starting near the edge still needs a visible gap.
  // Offset a diagram sideways in screen space, never turn the user's camera for them.
  const visible=span*Math.hypot(dx,dy);
  const offset=visible<goal*.43;
  if(offset){
    const fixed=footprint(assembly.parts.filter(p=>!members.has(p.id)&&area(p.bounds)).map(p=>p.bounds));
    const directions=[[1,0],[-1,0],[0,1],[0,-1]];
    const options=directions.map(([u,v])=>{
      const margin=Math.min(room(u,0,width,9,9),room(v,1,height,48,12));
      const dot=([x,y])=>x*u+y*v;
      const required=Math.max(goal,Math.max(...fixed.map(dot))-Math.min(...corners.map(dot))+14-span*dot([dx,dy]));
      const pixels=Math.min(required,margin,goal*2.5);
      return {u,v,pixels,score:Math.max(0,required-pixels)*4+pixels}
    });
    const {u,v,pixels}=options.sort((a,b)=>a.score-b.score)[0];
    for(let i=0;i<3;i++)vector[i]+=pixels*(basis[i][0]*u+basis[i][1]*v)/(scale*scale)
  }
  const plan={id,carried:[...members].filter(k=>k!==id),vector,offset};
  if(hardware.size){
    // Insertion direction is independent of the instance tree. Keep washers between their seats
    // and the end hardware. No part is resized, including in the axial, offset illustration.
    const dir=vector.map(q=>q/(Math.hypot(...vector)||1)*(id===joint.entry?1:-1));
    const zero=[0,0,0],front=id===joint.entry?vector:zero,back=id===joint.receiver?vector:zero;
    const gap=Math.max(diameter*1.12,Math.min(goal*.46/scale,diameter*6));
    const shift=(v,n)=>v.map((x,i)=>x+dir[i]*n);
    const head=joint.hardware.front_washer?2.05:1;
    const exit=joint.exit_depth_mm||0;
    // Reserve space for the hole description. Compress only the extra *display* spacing,
    // leaving the physical extraction distances, full assembly and camera unchanged.
    // The drawing canvas already excludes the parameter dock. Count controls from the whole stage.
    const bottom=Math.min(height-8,stageHeight-(stageHeight<=430?140:stageHeight<=680?235:292));
    const compactBottom=Math.min(height-8,stageHeight-(stageHeight<=430?140:226));
    const step=[0,1].map(i=>basis.reduce((s,b,j)=>s+b[i]*dir[j],0));
    function spacing(rear){
      const origin=rear?back:front;
      const speed=step.map(n=>rear?-n:n);
      let limit=Infinity,outerLimit=Infinity;
      const points=[];
      for(const [role,k] of Object.entries(joint.hardware)){
        if(/^(nut|washer)(@|$)/.test(role)!==rear)continue;
        const b=rows.get(k)?.bounds;if(!area(b))continue;
        for(const xy of footprint([b.map((v,j)=>v+origin[j%3])])){
          points.push(xy);
          for(let i=0;i<2;i++){
            const d=speed[i];if(Math.abs(d)<1e-6)continue;
            const edge=d<0?(i?54:9):(i?bottom:width-9);
            limit=Math.min(limit,(edge-xy[i])/d);
            outerLimit=Math.min(outerLimit,((i&&d>0?compactBottom:edge)-xy[i])/d);
          }
        }
      }
      const room=rear?(limit-exit)/3.9:(limit-joint.depth_mm)/head;
      const normal=Math.min(gap,Math.max(diameter*1.05,room));
      if(rear||offset||!points.length)return normal;
      // A screw entering from behind a broad face may still project entirely inside
      // the base. Extend its diagram along the same axis, as far as space permits.
      const support=rows.get(joint.entry)?.bounds;
      const rate=Math.hypot(...speed);
      if(!area(support)||rate<.25*scale)return normal;
      const j=(axis+1)%3,k=(axis+2)%3;
      const facing=dir[axis]*(basis[j][1]*basis[k][0]-basis[j][0]*basis[k][1])/(scale*scale);
      if(facing>-.12)return normal;
      const edge=footprint([support.map((x,i)=>x+front[i%3])]);
      const along=q=>(q[0]*speed[0]+q[1]*speed[1])/rate;
      const required=(Math.max(...edge.map(along))-Math.min(...points.map(along))+7)/rate;
      const space=(Math.min(outerLimit,required)-joint.depth_mm)/head;
      return Math.max(normal,Math.min(space,(goal*1.5/scale)/head));
    }
    const forward=spacing(false),tail=spacing(true);
    const shaft=joint.depth_mm+forward*head;
    const reveal=Math.min(tail*1.75,Math.max(diameter*2.7,tail*1.27));
    const distances={rivet:shaft,bolt:shaft,screw:shaft,front_washer:forward+joint.seat_mm,washer:-tail-reveal-exit,
      nut:-tail*2.15-reveal-exit};
    plan.hardware=Object.fromEntries(Object.entries(joint.hardware).map(([role,k])=>
      [k,shift(distances[role.split('@')[0]]>0?front:back,distances[role.split('@')[0]])]));
    plan.tight=Object.entries(plan.hardware).some(([k,delta])=>{
      const b=rows.get(k)?.bounds;
      return area(b)&&footprint([b.map((x,i)=>x+delta[i%3])]).some(q=>q[1]>bottom)
    });
    plan.guide=[shift(front,shaft),joint.hardware.nut?plan.hardware[joint.hardware.nut]:back];
  }
  return plan
}
