'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const context=vm.createContext({
 E:s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),
 btn:(a,t,c,attrs)=>'<button data-a="'+a+'" '+(attrs||'')+'>'+t+'</button>'
});
vm.runInContext(fs.readFileSync(path.join(__dirname,'../需求工作台/files.js'),'utf8')+'\nglobalThis.notes=visualNotes;',context);
const notes=context.notes;
function row(){return {text:'孔径说明',quote:'D6',kind:'explicit_dimension',region:[.1,.2,.4,.5],source:{attachment_id:'image',sha256:'sha',source_revision:1},status:'linked_unverified'}}
test('observation content and source keys are escaped',()=>{
 const claim=row();claim.text='<img src=x onerror=alert(1)>';claim.source.attachment_id='" onclick="alert(1)';
 const html=notes.summary({rows:[claim],status:'linked_unverified'});
 assert.ok(html.includes('&lt;img'));assert.ok(!html.includes('<img src=x'));assert.ok(html.includes('&quot; onclick=&quot;'));
 assert.ok(html.includes('尚待核对'));
});
test('regions render only on their original image',()=>{
 const data={rows:[row()]};const file={name:'reference.png',sha:'sha'};
 const html=notes.figure('data:image/png;base64,AA==',file,'image',data);
 assert.ok(html.includes('<rect x="100" y="200"'));assert.ok(html.includes('viewBox="0 0 1000 1000"'));
 assert.ok(!notes.figure('data:image/png;base64,AA==',{...file,sha:'changed'},'image',data).includes('<svg'));
});
test('invalid or unlocalizable regions never create boxes',()=>{
 for(const region of [[],[0,0,Infinity,1],[.8,.2,.1,.3],[-.1,0,1,1]]){
   assert.equal(notes.region(region),false);
   assert.ok(!notes.figure('data:image/png;base64,AA==',{name:'x',sha:'sha'},'image',{rows:[{...row(),region}]}).includes('<svg'));
 }
});

test('target lookup uses observation positions and exposes stale and missing links',()=>{
 const first={...row(),id:'same',text:'第一次观察'},second={...row(),id:'same',text:'第二次观察'};
 const html=notes.summary({rows:[first,second],target_index:[{kind:'parameters',id:'diameter',label:'<孔径>',present:false,
   observations:[{row_index:1,id:'same',request_id:'second',status:'stale_model'}]}]});
 const target=html.split('按建模对象查依据')[1];
 assert.ok(target.includes('&lt;孔径&gt;'));assert.ok(target.includes('对象已不存在'));
 assert.ok(target.includes('第二次观察'));assert.ok(!target.includes('第一次观察'));
 assert.ok(target.includes('模型已变更，需重新核对'));assert.ok(target.includes('data-a="lookSource"'));
});

test('unbound diagnosis shows no invented targets',()=>{
 assert.ok(notes.summary({rows:[row()],target_index:[]}).includes('当前观察尚未关联参数、特征或部件'));
});

test('uncertainties appear before dimensions without changing original row numbers',()=>{
 const claims=[row(),{...row(),kind:'unknown',text:'<隐藏结构未知>',quote:'',region:[],status:'stale_source'},
   {...row(),kind:'inference',text:'仅估计厚度',quote:''}];
 const html=notes.summary({rows:claims});
 assert.ok(html.includes('2 项推断或未知'));assert.ok(html.includes('不能直接作为精确尺寸或新增结构'));
 assert.ok(html.indexOf('2 · 未知')<html.indexOf('1 · 图中标注'));
 assert.ok(html.includes('&lt;隐藏结构未知&gt;'));assert.ok(html.includes('图片已变更，需重新核对'));
 assert.equal(html.split('仅估计厚度').length-1,1);
 assert.ok(!notes.summary({rows:[row()]}).includes('class="visual-uncertainties"'));
});

test('target lookup retains the distinction between estimates and explicit annotations',()=>{
 const claim={...row(),kind:'inference'};
 const html=notes.summary({rows:[claim],target_index:[{kind:'parameters',id:'d',label:'孔径',present:true,
   observations:[{row_index:0,status:'linked_unverified'}]}]});
 assert.ok(html.split('按建模对象查依据')[1].includes('1 · 推断 · 孔径说明'));
});

test('construction links show instance and unverified build state',()=>{
 const target={kind:'features',id:'block',label:'板体',present:true,observations:[],
   geometry:{status:'recorded_build',occurrence_ids:['right<instance>']}};
 const html=notes.summary({rows:[row()],target_index:[target]});
 assert.ok(html.includes('已关联当前构建，图文符合性待验证'));
 assert.ok(html.includes('right&lt;instance&gt;'));
 target.geometry.status='not_built';
 assert.ok(notes.summary({rows:[],target_index:[target]}).includes('尚未构建'));
});
