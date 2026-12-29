'use strict';
const Design=(()=>{
 const start={
  flange:{od:100,pcd:84.5,bore:30,holes:Array(8).fill(11),fixed:false},
  stand:{width:80,height:110,depth:95,angle:67,thick:11,gap:22,charge:true}
 };
 const F={
  od:['法兰外径',90,140],pcd:['分布圆直径',68,116],bore:['中心孔径',12,46],holes:['螺栓孔径',4,18],fixed:['锁定孔位'],
  width:['支架宽度',50,170],height:['支架高度',75,150],depth:['底座深度',75,150],angle:['靠背倾角',50,85],
  thick:['手机含壳厚度',5,22],gap:['充电槽宽度',12,36],charge:['底部充电槽']
 };
 const clone=x=>JSON.parse(JSON.stringify(x));
 const rnd=x=>Math.round(1000*x)/1000;
 const number=n=>String(rnd(n));
 const holeName=i=>'孔 '+String(i+1).padStart(2,'0');
 const name=k=>k[0]==='#'?holeName(+k.slice(1))+' 直径':F[k][0];
 const val=(k,n)=>typeof n==='boolean'?(n?'开启':'关闭'):number(n)+(k==='angle'?'°':' mm');
 function get(p,k){return k[0]==='#'?p.holes[+k.slice(1)]:p[k]}
 function set(p,k,n){if(k==='holes')p.holes.fill(n);else if(k[0]==='#')p.holes[+k.slice(1)]=n;else p[k]=n}
 function diff(old,p){
   let a=[];
   for(const key in p){
     if(key==='holes'){
       const ids=p.holes.map((v,i)=>v===old.holes[i]?-1:i).filter(i=>i>=0);
       if(ids.length===8&&new Set(old.holes).size===1&&new Set(p.holes).size===1)
         a.push({key,title:'全部 8 孔直径',from:old.holes[0],to:p.holes[0]});
       else for(const i of ids)a.push({key:'#'+i,title:name('#'+i),from:old.holes[i],to:p.holes[i]});
     }else if(old[key]!==p[key])a.push({key,title:name(key),from:old[key],to:p[key]});
   }
   return a
 }
 function check(p,old){
   let issues=[];
   for(const k in p){
     if(F[k].length===1)continue;
     const [label,min,max]=F[k];
     if([p[k]].flat().some(n=>!Number.isFinite(n)||n<min||n>max))
       issues.push({key:k,msg:label+'需在 '+min+'–'+max+(k==='angle'?'°':' mm')+' 之间',fix:[]})
   }
   if(issues.length)return issues;
   const issue=(key,msg,fix=[])=>issues.push({key,msg,fix});
   if(p.holes){
     const d=Math.max(...p.holes),web=rnd((p.od-p.pcd-d)/2);
     if(old&&p.fixed&&old.pcd!==p.pcd)issue('fixed','孔位已锁定。移动孔心会改变装配位置。',[['恢复原孔位','pcd',old.pcd],['允许移动','fixed',false]]);
     if(web<=2){
       const od=rnd(p.pcd+d+4.5),pcd=rnd(p.od-d-4.5);
       let fixes=[];
       if(od<=140)fixes.push(['外径改为 '+od,'od',od]);
       if(!p.fixed&&pcd>61+d)fixes.push(['分布圆改为 '+pcd,'pcd',pcd]);
       issue('holes','最小外缘余宽 '+web+' mm，需大于 2 mm。'+(p.fixed?'已保留孔位锁定。':'缩小分布圆会移动全部孔心。'),fixes)
     }
     if(p.pcd-d<=61)issue('pcd','孔会进入凸台根部圆角，需要增加分布圆直径或缩小孔径。');
   }else{
     const end=rnd(p.thick+12.5+(p.height-22)/Math.tan(p.angle*Math.PI/180));
     if(end>p.depth)issue('depth','靠背超出底座。底座深度至少需要 '+Math.ceil(end)+' mm。',end<=150?[['加深底座','depth',Math.ceil(end)]]:[]);
     if(p.charge&&p.width-p.gap<20)issue('gap','托唇太窄。开槽后两侧各需至少留 10 mm。',[['缩小槽宽','gap',p.width-20]])
   }
   return issues
 }
 const patterns={
  flange:{bore:'中心(?:通)?孔(?:径|直径)?|内孔(?:径|直径)?|bore_d|bore',pcd:'分布圆(?:直径)?|节圆(?:直径)?|bolt_pcd|pcd',od:'法兰(?:盘)?外径|外径|flange_od|\\bod\\b',holes:'(?:螺栓|安装)?孔(?:的)?(?:径|直径)|(?:螺栓|安装)孔(?:直径)?|通孔直径|bolt_d|(?:这个|所选|当前|全部|所有|八个|8个|整组)孔(?:的?直径|径)?|孔\\s*0?[1-8]\\s*(?:直径|孔径)|第\\s*0?[1-8一二三四五六七八]\\s*个?孔(?:的?直径|径)?|\\b8\\s*[×x*]'},
  stand:{width:'支架宽度|支架宽|底座宽度|\\bwidth\\b|总宽|^宽度?',height:'支架高度|支架高|高度|总高|\\bheight\\b|^高',depth:'底座深度|深度|底座深|\\bdepth\\b|^深',angle:'倾角|支撑角度|角度|\\bangle\\b',thick:'含壳厚度|手机厚度|手机厚|设备厚度|\\bthick\\b|^厚度?',gap:'充电槽宽度|(?:槽|缺口|开口)宽度?|\\bgap\\b'}
 };
 function parse(text,part,pick=0){
   const groups={},notes=[];
   const push=(key,n,source,line)=>{const g=groups[key]??={key,choices:[]};if(!g.choices.some(x=>x.n===n))g.choices.push({n,source,line})};
   const parts=text.normalize('NFKC')
     .replace(/^"?([\u4e00-\u9fa5a-z_]{1,24})"?,[ \t]*"?(?=[ØΦøφ⌀]?\d)/gim,'$1 ')
     .split(/[\n,，。;；]+/);
   parts.forEach((piece,ix)=>{
     const s=piece.trim().replace(/\s+/g,' ');if(!s)return;
     let hits=0;
     const add=(k,v)=>{push(k,v,s,ix+1);hits++};
     if(part==='stand'){
       if(/(?:不要|不需要|不用|去掉|移除|关闭|取消|无需|不留|不|不开)(?:再|预留|保留|使用|开|底部|任何|留|这个|的|支持|边看边){0,4}(?:充电|槽|开口|缺口)|"charge"\s*:\s*false/i.test(s))add('charge',false);
       else if(/充电|走线|预留插线|"charge"\s*:\s*true/i.test(s))add('charge',true)
     }else{
       if(!/不锁定|不要锁定|取消锁定/.test(s)&&/孔位不动|孔位不变|锁定孔位|孔位保持|保持(?:原有|原)?孔位|对准旧底座|孔位固定|"fixed"\s*:\s*true/.test(s))add('fixed',true);
       if(/不要锁定|不锁定|取消锁定|允许移动孔位|解锁孔位|"fixed"\s*:\s*false/.test(s))add('fixed',false);
     }
     for(const [key,pt] of Object.entries(patterns[part])){
       const re=new RegExp('(?:'+pt+')"?\\s?(?:(?:由|从)\\s*\\d+(?:\\.\\d+)?\\s*(?:mm)?)?(?:都|一起|全部|设|改|调整|变|调|增大|扩大|缩小|扩|缩|加大|减小|取|是|定|开|做到|至|到|成|为|为准|[约:=→ØøΦφ⌀D\\s]){0,26}([-+]?\\d+(?:\\.\\d+)?)\\s*(mm|cm|毫米|厘米|英寸|in\\b|m\\b|米|°|度)?','gi');
       for(const m of s.matchAll(re)){
         if(key==='holes'&&/(中心|中心通|内|中心孔)$/.test(s.slice(0,m.index)))continue;
         if(/(?:不改|不用|不要|别把|不要改|取消|避免|原为|不采用|别改|无需|不调整|不要把)(?:全部|所有|整组|这组|8 个|所选的)?\s*$/.test(s.slice(0,m.index)))continue;
         if(/^[\s]*[~～±至到\-]/.test(s.slice(m.index+m[0].length)))continue;
         const unit=(m[2]||'').toLowerCase();
         if(unit&&!['度','°'].includes(unit)&&key==='angle')continue;
         if(['度','°'].includes(unit)&&key!=='angle')continue;
         const n=rnd(Number(m[1])*({cm:10,'厘米':10,'英寸':25.4,in:25.4,m:1000,'米':1000}[unit]||1));
         if(!Number.isFinite(n))continue;
         let k=key;
         if(key==='holes'){
           const scope=s.slice(0,m.index+m[0].length).split(/和|以及|然后|同时|并且/).at(-1);
           const idx=m[0].match(/第\s*0?([1-8一二三四五六七八])\s*个?孔/)||m[0].match(/孔\s*0?([1-8])\s*(?:直径|孔径)/);
           if(idx) k='#'+(Number(idx[1])?Number(idx[1])-1:'一二三四五六七八'.indexOf(idx[1]));
           else if(/(?:第\s*0*\d{1,3}\s*个?孔|(?:\b(?!8\b)\d+|[一二三四五六七九十])\s*个\s*(?:螺栓|安装)?孔)/.test(scope))continue;
           else if(/整组|一圈|全部|所有|八个|8\s*个|8\s*[×x*]|8\s*孔|bolt_d/i.test(scope))k='holes';
           else if(/这个|仅此|只改这|所选|选中|当前孔/.test(scope))k='#'+pick;
           else k='?'
         }
         add(k,n)
       }
     }
     if(!hits)notes.push(s)
   });
   return {groups:Object.values(groups),notes}
 }
 return {start,F,clone,rnd,holeName,name,val,get,set,check,diff,parse}
})();
if(typeof module!=='undefined')module.exports=Design;
