'use strict';
// A failed measurement is different from a measured violation. Only confirmed constraints
// and failures that would stop the formal build can stop a local trial.
const findings=(()=>{
 const signed=row=>[row.id||'',row.kind||'',row.label,row.option||''].join('/');
 const term=k=>({x:'整件 X',y:'整件 Y',z:'整件 Z',volume:'体积',hole_count:'完整内圆柱面数'}[k]||k);
 const unit=k=>k==='volume'?' mm³':k==='hole_count'?'':' mm';
 function broken(group){
    return (group?.rows||[]).filter(r=>['fail','unknown'].includes(r.state)&&
        (!r.option||(!group.matched?.length&&!Object.values(group.options||{}).includes('pending'))))
 }
 function rule(r,estimate=false){
    const local=r.id==='local_probe',unknown=r.state==='unknown';
    const text=[r.label,r.message].filter(Boolean).join(' · ');
    const title=unknown?'条件尚未核实':local?'超出假设条件':r.kind==='range'?'超出指定范围':estimate?'预计与要求冲突':'与已确认的条件冲突';
    return {level:local?'probe':unknown?'unknown':estimate?'estimate':'stop',key:'rule/'+signed(r),title,text,row:r}
 }
 function raw(r,prior){
    if(!r)return null;
    const fault=r.conflict;
    if(fault){
       const blocked=!['unchecked','construction'].includes(fault.code);
       return {level:blocked?'stop':'unknown',key:fault.code+'/'+(fault.feature||''),
         title:fault.title,text:(fault.part&&!fault.components?'「'+fault.part+'」':'')+fault.message,part:fault.part,
         faces:fault.faces||[],code:fault.code}
    }
    const req=broken(r.criteria?.required);
    const issue=req.find(f=>f.state==='fail'&&f.id!=='local_probe');
    if(issue)return rule(issue);
    const limit=r.limits?.find(f=>f.kind==='range');
    if(limit)return rule(limit);
    if(r.scope_error)return {level:'stop',key:'scope',title:'受保护的部位改变了',text:r.scope_error};
    const mismatch=r.discrepancies?.[0];
    if(mismatch){
       const k=mismatch.metric,u=unit(k);
       return {level:'stop',key:'check/'+k,title:'核对公式与造型不符',
           text:term(k)+' 的公式值为 '+fmt(mismatch.target)+u+'，几何试算为 '+fmt(mismatch.measured)+u+'。需核对公式或构造。'}
    }
    if(req.length)return rule(req[0]);
    if(r.issues?.length)return rule(r.issues[0],true);
    const was=prior?.actual?.hole_count,n=r.actual?.hole_count;
    if(Number.isFinite(was)&&Number.isFinite(n)&&was!==n&&!prior.conflict){
       return {level:'review',key:'cylinders',title:'孔壁形态有变化',
         text:'完整内圆柱面从 '+was+' 个变为 '+n+' 个。请查看孔是否开边、合并或改变了台阶。'}
    }
    const note=r.notices?.[0];
    if(note)return {level:'review',key:note.code+'/'+note.feature,title:note.title,text:'「'+note.part+'」'+note.message};
    const hint=broken(r.criteria?.suggested)[0];
    if(hint)return {level:'review',key:'hint/'+signed(hint),title:hint.state==='fail'?'未满足建议项':'建议项尚未核实',text:[hint.label,hint.message].join(' · ')};
    return null
 }
 function compare(r,prior,edited=false){
    let issue=raw(r,prior);
    if(!issue)return null;
    const earlier=r?.prior_issues?raw({issues:r.prior_issues}):raw(prior);
    let prefix='';
    if(edited&&issue.level!=='probe'&&issue.level!=='unknown'){
       if(earlier?.key===issue.key)prefix='原稿已有';
       else if((prior||r?.prior_issues)&&!earlier&&!prior?.conflict)prefix='本次调整后';
    }else if(!edited&&issue.level==='stop')prefix='原稿';
    return {...issue,heading:[prefix,issue.title].filter(Boolean).join(' · '),prior:prefix==='原稿已有'}
 }
 function paintFaces(data,g){
    const ids=data?.conflict?.faces;
    if(!ids?.length||data.conflict.curves?.length)return;
    const colors=new Float32Array(g.attributes.position.count*3);
    let offset=0;
    for(const f of data.faces){
        const c=new THREE.Color(ids.includes(f.id)?0xea976a:0x91a9ce);
        for(let j=0;j<f.count*3;j++)c.toArray(colors,offset++*3)
    }
    g.setAttribute('color',new THREE.BufferAttribute(colors,3))
 }
 function mark(group,data,size,center=new THREE.Vector3()){
    const raw=data?.conflict?.overlap&&data?.meshes?.obstacle;
    if(raw){
       const tri=new Float32Array(Uint8Array.from(atob(raw),c=>c.charCodeAt(0)).buffer);
       const geom=new THREE.BufferGeometry();
       geom.setAttribute('position',new THREE.BufferAttribute(tri,3));
       geom.translate(-center.x,-center.y,-center.z);
       const common=new THREE.Mesh(geom,new THREE.MeshBasicMaterial({color:0xf28439,transparent:true,opacity:.46,depthTest:false,depthWrite:false,side:THREE.DoubleSide}));
       const rim=new THREE.LineSegments(new THREE.EdgesGeometry(geom,25),new THREE.LineBasicMaterial({color:0xc84d0e,transparent:true,opacity:.92,depthTest:false,depthWrite:false}));
       common.userData.mark=rim.userData.mark=true;
       common.renderOrder=7;rim.renderOrder=8;group.add(common,rim)
    }
    const lines=data?.conflict?.curves;
    if(!lines?.length)return;
    for(const line of lines){
       const points=line.map(v=>new THREE.Vector3(...v).sub(center));
       const path=new THREE.CurvePath();
       for(let i=1;i<points.length;i++){
          if(points[i-1].distanceTo(points[i])>1e-8)path.add(new THREE.LineCurve3(points[i-1],points[i]))
       }
       if(!path.curves.length)continue;
       const m=new THREE.MeshBasicMaterial({color:0xe36417,depthTest:false,depthWrite:false});
       const tube=new THREE.Mesh(new THREE.TubeGeometry(path,64,size*.002,6,false),m);
       tube.userData.mark=true;tube.renderOrder=9;group.add(tube)
    }
 }
 return {raw,compare,paintFaces,mark}
})();

