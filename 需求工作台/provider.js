'use strict';
// The saved key is loaded only for an explicit reveal and never submitted as a field value.
const providerUI=(()=>{
 let root,profile,pending,session=0,busy='',removing=false;
 let revealTicket=0,concealTimer=0,savedVisible=false,replacing=false,restoreScroll=0;
 const launch=location.hash.match(/^#sca-window=([A-Za-z0-9_-]{32,})$/);
 if(launch){
   history.replaceState(null,'',location.pathname);
   sessionStorage.setItem('sca-window',launch[1])
 }
 const el=id=>root.querySelector('#'+id), val=id=>el(id).value.trim();
 const paths={chat:'/chat/completions',messages:'/messages',responses:'/responses'};
 const formats={chat:'Chat Completions',responses:'Responses',messages:'Messages'};
 const custom={id:'',name:'',base:'',path:'/v1/chat/completions',auth:'bearer',format:'chat',model:'',stream:true,json_mode:false,limit:8192};
 const when=at=>String(at||'').replace('T',' ').slice(5,16);
 function receiptText(r,short=false){
   if(!r)return short?'已保存':'已保存，尚未测试连接';
   const status={ok:'测试通过',reply:'已收到回复',accepted:'服务已响应',incomplete:'回复不完整',
     network:'未连到服务',unconfirmed:'未收到响应',http:'请求失败',stopped:'已停止',timeout:'请求超时'};
   if(short)return r.outcome==='stopped'?'上次已停止':status[r.outcome]||'已保存';
   const result={ok:'连接测试通过',reply:'已收到模型回复',accepted:'已收到服务响应',incomplete:'服务已响应，回复未收完整',
     network:'未连到服务',unconfirmed:'已发送，未收到响应',http:'请求失败 · HTTP '+r.http,
     stopped:r.http===200?'服务已响应，本轮已停止':'本轮已停止',timeout:r.http===200?'服务已响应，等待回复超时':'连接超时'}[r.outcome];
   return (r.purpose==='test'&&r.outcome!=='ok'?'连接测试 · ':'')+result+' · '+when(r.at)
 }
 function apply(status){
   info=status;
   const selected=info.profiles.find(p=>p.id===info.active);
   const title=displayModel(selected.model);
   const b=$('#providerTrigger');
   b.querySelector('b').textContent=title;
   b.querySelector('.dot').classList.toggle('wait',!info.configured);
   b.dataset.ready=String(info.configured);
   b.dataset.result=selected.receipt?.outcome||'';
   $('#account').textContent=info.configured?receiptText(selected.receipt,true):'设置密钥';
   b.title='模型设置 · '+selected.name+' / '+title+' · '+formats[selected.format]+(info.configured?'\n'+receiptText(selected.receipt):'');
   b.setAttribute('aria-label',title+'，'+$('#account').textContent+'，模型设置');
   $('#compactProvider span').textContent=info.configured?'模型设置':'设置密钥';
   $('#compactProvider').title=b.title;
 }
 let loading;
 async function refresh(){
   if(!loading)loading=api('status').then(apply).finally(()=>{loading=null});
   return loading
 }
 function message(text,kind=''){
   const n=el('providerNote');n.textContent=text;n.className=kind;n.hidden=!text
 }
 function pathFor(fmt,base){
   return (/\/v\d+(?:[a-z]+)?$/i.test(base.replace(/\/+$/,''))?'':'/v1')+paths[fmt]
 }
 function formatField(){
   return '<div class="ps-field"><div class="ps-lab"><label for="psformat">请求格式</label><small id="psCompat"></small></div><select id="psformat"><option value="chat">Chat Completions</option><option value="responses">Responses</option><option value="messages">Messages</option></select></div>'
 }
 const routeView='<div class="ps-endpoint"><span>POST</span><code id="psurl"></code><small id="psProtocol"></small></div>';
 function endpointFields(p){
   const field=(key,label,placeholder,len)=>'<label class="ps-field">'+label+'<input type="text" maxlength="'+len+'" id="ps'+key+'" value="'+E(p[key])+'" placeholder="'+E(placeholder)+'" spellcheck="false" autocomplete="off"></label>';
   return '<div class="ps-pair">'+field('name','供应商名称','如 实验室模型',48)+field('model','模型 ID','按供应商文档填写',180)+'</div>'+
     formatField()+
     '<div class="ps-pair ps-route">'+field('base','服务地址','https://api.example.com',400)+field('path','请求路径','/v1/chat/completions',400)+'</div>'+
     routeView+
     '<label class="ps-field ps-auth">认证方式<select id="psauth"><option value="bearer">Authorization · Bearer</option><option value="x-api-key">x-api-key</option><option value="api-key">api-key</option><option value="none">无需密钥 · 仅限本机</option></select></label>'
 }
 function advanced(p){
   return '<details id="psAdvanced"><summary>请求选项</summary><div class="ps-options">'+
     '<label><input type="checkbox" id="psstream" '+(p.stream?'checked':'')+'>流式接收</label>'+
     '<label id="psJsonOpt"><input type="checkbox" id="psjson" '+(p.json_mode?'checked':'')+'>请求 JSON 模式</label>'+
     '<label class="ps-limit">输出上限 <input id="pslimit" type="number" min="512" max="262144" step="1" value="'+Number(p.limit)+'"> tokens</label></div>'+
     '<p>按模型支持的范围设置。若服务不支持流式或 JSON 参数，可关闭对应选项。工作台仍会检查提案结构。</p></details>'
 }
 function render(id){
   conceal();
   session++;
   profile=info.profiles.find(p=>p.id===id)||custom;
   const p=profile,official=p.id==='deepseek';
   removing=false;replacing=false;
   const known=info.profiles.map(item=>'<option value="'+E(item.id)+'">'+E(item.name)+(info.active===item.id&&info.configured?'　· 当前':'')+'</option>').join('');
   const choose='<div class="ps-field"><div class="ps-lab"><label for="psprofile">供应商</label>'+
     (p.id?'<button type="button" id="psNew">＋ 添加供应商</button>':'')+'</div><select id="psprofile">'+known+'<option value="">自定义供应商</option></select></div>';
   const deep='<div class="ps-field"><div class="ps-lab"><label for="psmodel">模型</label><small id="psVision"></small></div><select id="psmodel"><option value="deepseek-flash">DeepSeek Flash</option><option value="deepseek-v4-pro">DeepSeek Pro</option></select></div>';
   const protocol='<div class="ps-request"><div class="ps-pair">'+formatField()+
     '<label class="ps-field">思考强度<select id="pseffort"><option value="none">关闭</option><option value="low">低 · 较快</option><option value="high">高 · 深入</option></select></label></div>'+routeView+'</div>';
   const canRemove=official?p.has_key:!!p.id;
   root.innerHTML='<div class="ps-head"><h2 id="providerTitle">模型设置</h2><button type="button" id="psUsage">调用与用量</button><button type="button" id="psClose" aria-label="关闭模型设置">'+icon('x')+'</button></div>'+
     '<div id="psScroll"><section id="psHistory" hidden></section><fieldset id="psFields">'+
     (pending?'<p class="ps-start">你的输入和附件已保留。保存后继续发送。</p>':'')+
     (official?'<div class="ps-pair ps-main">'+choose+deep+'</div>':choose+endpointFields(p))+
     '<div id="psSecret"><div class="ps-lab"><div><label for="pskey">API 密钥</label><span id="psStored"></span></div>'+
     (official?'<a href="https://platform.deepseek.com/api_keys" target="_blank" rel="noopener noreferrer">获取官方密钥 ↗</a>':'')+'</div>'+
     '<div class="ps-key"><input id="pskey" type="password" autocomplete="new-password" autocapitalize="off" autocorrect="off" spellcheck="false" maxlength="4096" aria-describedby="psHint">'+
     '<textarea id="psFull" hidden autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" maxlength="4096" rows="1" aria-label="完整密钥" wrap="soft"></textarea>'+
     '<button id="psReveal" type="button" aria-pressed="false">显示</button><button type="button" id="psReplace" hidden>更换</button></div></div>'+
     '<small id="psHint" aria-live="polite"></small>'+
     (official?protocol:advanced(p))+
     '<p class="ps-trust">密钥由 Windows 在本机加密保存。测试只发一条短消息，可能产生少量费用，仅验证文本连接。视觉识别需要另外附图验证。</p>'+
     '</fieldset></div>'+
     '<div id="psBottom" class="ps-bottom"><div id="providerNote" role="status" aria-live="polite" hidden></div>'+
     '<div class="ps-buttons"><button type="button" id="psRemove" '+(canRemove?'':'hidden')+'>'+(official?'清除密钥':'删除配置')+'</button><div class="grow"></div>'+
     '<button type="button" id="psTest" class="outline">测试连接</button><button type="button" id="psSave" class="primary">保存并使用</button></div></div>';
   el('psprofile').value=p.id;
   el('psmodel').value=p.model;
   el('psformat').value=p.format;
   if(official)el('pseffort').value=p.effort;
   else el('psauth').value=p.auth;
   update();
   if(info.notice)message(info.notice,'bad');
   el('psScroll').scrollTop=0
 }
 function splitURL(){
   const base=val('psbase').replace(/\/+$/,'');
   const exact=base.match(/^(https?:\/\/[^/?#]+)(\/[^?#]*\/(?:chat\/completions|messages|responses)|\/(?:chat\/completions|messages|responses))(\?api-version=[a-z0-9._-]+)?$/i);
   if(exact){
     const fmt=exact[2].endsWith('/messages')?'messages':exact[2].endsWith('/responses')?'responses':'chat';
     el('psbase').value=exact[1];el('pspath').value=exact[2]+(exact[3]||'');
     if(val('psformat')!==fmt){
       el('psformat').value=fmt;el('psauth').value=fmt==='messages'?'x-api-key':'bearer'
     }
   }else if(!val('pspath')||[paths[val('psformat')],'/v1'+paths[val('psformat')]].includes(val('pspath'))){
     el('pspath').value=pathFor(val('psformat'),base)
   }
 }
 function canKeep(){
   const p=profile;
   return p.has_key&&(p.id==='deepseek'||(val('psbase').replace(/\/+$/,'')===p.base&&val('pspath')===p.path&&val('psformat')===p.format&&val('psauth')===p.auth))
 }
 function read(){
   const data={id:profile.id,model:val('psmodel'),format:val('psformat'),key:savedVisible?'':val('pskey')};
   if(data.id==='deepseek')data.effort=val('pseffort');
   else Object.assign(data,{base:val('psbase').replace(/\/+$/,''),path:val('pspath'),name:val('psname'),
       auth:val('psauth'),json_mode:data.format!=='messages'&&el('psjson').checked,stream:el('psstream').checked,limit:el('pslimit').valueAsNumber});
   return data
 }
 function edited(){
   const data=read();
   return !!data.key||Object.keys(data).some(k=>k!=='key'&&data[k]!==profile[k])
 }
 function update(){
   const p=profile,official=p.id==='deepseek',fmt=val('psformat'),key=el('pskey');
   const auth=official?info.official_formats[fmt].auth:val('psauth');
   el('psCompat').textContent=fmt==='messages'?'Anthropic 兼容':'OpenAI 兼容';
   if(official){
     const flash=val('psmodel')==='deepseek-flash',route=info.official_formats[fmt];
     el('psVision').textContent=flash?'文字与图片':'仅文字';
     el('psmodel').title=val('psmodel');
     el('psurl').textContent=p.base+route.path;
     el('psProtocol').textContent=route.auth==='bearer'?'Bearer':route.auth
   }else{
     const base=val('psbase').replace(/\/+$/,''),path=val('pspath');
     el('psSecret').hidden=auth==='none';
     if(el('psSecret').hidden){conceal();key.value=''}
     el('psurl').textContent=base?(base+path):'粘贴服务地址或完整接口网址，可识别常用路径。';
     el('psJsonOpt').hidden=fmt==='messages';
   }
   const keep=canKeep(),draft=!savedVisible&&!!val('pskey'),saved=keep&&!draft&&!replacing;
   const isChanged=edited(),hint=el('psHint'),hasKey=auth!=='none';
   key.placeholder=saved?'••••  ••••  ••••  '+p.suffix:keep?'粘贴新密钥':official?'粘贴 DeepSeek 官方密钥':'粘贴供应商密钥';
   key.classList.toggle('ps-masked',saved&&!savedVisible);
   el('psStored').textContent=saved?'已保存':draft?'尚未保存':'';
   el('psStored').className=saved?'saved':'';
   const change=el('psReplace');
   change.hidden=!keep;change.textContent=saved?'更换':'取消更换';
   const show=el('psReveal');
   show.disabled=!(saved||draft);
   show.title=saved?'查看已保存在本机的密钥':'查看刚输入的密钥';
   show.setAttribute('aria-label',key.type==='text'?'隐藏密钥':show.title);
   let note='';
   if(replacing&&!draft)note='粘贴新密钥后再保存。原密钥已保留。';
   else if(draft)note=keep?'保存后替换原密钥。':'保存后可在这里查看或更换。';
   else if(p.has_key&&!keep&&hasKey)note='接口已变，请填写新地址使用的密钥。';
   else if(!p.configured&&hasKey)note=official?'只需填写密钥，其他选项已设好。':'只粘贴密钥本身，无需加 Bearer 前缀。';
   else if(isChanged)note='有未保存的更改，测试会使用当前填写的设置。';
   else if(p.receipt)note=receiptText(p.receipt);
   else if(!p.configured)note='本机服务可不填写密钥。';
   else note='此配置还没有测试记录。可以直接发送。';
   hint.textContent=note;
   hint.dataset.result=!isChanged&&!replacing?p.receipt?.outcome||'':'';
   const unchanged=p.configured&&!isChanged&&p.id===info.active;
   el('psSave').textContent=pending?'保存并发送':unchanged?'完成':p.configured&&!isChanged?'切换并使用':'保存并使用';
   el('psTest').title=(saved?'使用已保存的密钥':'使用当前设置')+'发送一条短测试，不含设计资料';
 }
 function conceal(){
   clearTimeout(concealTimer);revealTicket++;
   const key=root&&el('pskey');
   if(!key)return;
   const full=el('psFull');
   full.value='';full.hidden=true;full.readOnly=false;
   key.hidden=false;
   if(savedVisible)key.value='';
   key.readOnly=false;savedVisible=false;
   key.type='password';
   const btn=el('psReveal');
   btn.textContent='显示';btn.setAttribute('aria-pressed','false');btn.setAttribute('aria-label',btn.title);
 }
 function hideAndUpdate(){
   if(!root?.open||!el('pskey'))return;
   conceal();update()
 }
 async function toggleKey(){
   const key=el('pskey'),btn=el('psReveal');
   if(key.type==='text')return hideAndUpdate();
   if(!val('pskey')){
     if(!canKeep()||replacing)return;
     const ticket=++revealTicket;
     btn.textContent='读取中';btn.disabled=true;
     try{
       const headers={'Content-Type':'application/json','X-Workspace':'sca'};
       if(!window.chrome?.webview&&sessionStorage.getItem('sca-window'))headers['X-SCA-Window']=sessionStorage.getItem('sca-window');
       const res=await fetch('/studio/provider-key',{method:'POST',headers,cache:'no-store',redirect:'error',
         body:JSON.stringify({id:profile.id,revision:info.revision})});
       const data=await res.json();
       if(ticket!==revealTicket||!root.open||document.hidden||val('pskey')||!canKeep())return;
       if(!res.ok||!data.key)throw Error(data.error||'暂时无法读取已保存的密钥。');
       key.value=data.key;key.readOnly=true;savedVisible=true
     }catch(e){
       if(ticket===revealTicket){hideAndUpdate();message(e.message,'bad')}
       return
     }
   }
   key.type='text';btn.textContent='隐藏';btn.disabled=false;
   btn.setAttribute('aria-pressed','true');btn.setAttribute('aria-label','隐藏密钥');
   key.focus({preventScroll:true});key.scrollLeft=0;
   wrapKey();
   clearTimeout(concealTimer);concealTimer=setTimeout(hideAndUpdate,20000)
 }
 function wrapKey(){
   const key=el('pskey'),full=el('psFull');
   if(key.type!=='text'||(!key.hidden&&key.scrollWidth<=key.clientWidth+1))return;
   if(full.hidden){
     full.value=key.value;full.readOnly=key.readOnly;
     key.hidden=true;full.hidden=false;full.focus({preventScroll:true})
   }
   full.style.height='auto';full.style.height=Math.min(134,full.scrollHeight+2)+'px'
 }
 function replaceKey(){
   const cancel=replacing||(!savedVisible&&!!val('pskey'));
   conceal();el('pskey').value='';replacing=!cancel;
   message('');update();el('pskey').focus()
 }
 const drafts=new Map();
 function chooseProfile(id){
   const old=profile.id;
   if(edited()||replacing)drafts.set(old,{fields:read(),replacing,more:el('psAdvanced')?.open});
   else drafts.delete(old);
   render(id);
   const draft=drafts.get(id);
   if(draft){
     for(const [field,value] of Object.entries(draft.fields)){
       const node=el(field==='json_mode'?'psjson':'ps'+field);
       if(!node)continue;
       if(node.type==='checkbox')node.checked=value;
       else node.value=value
     }
     replacing=draft.replacing;
     if(el('psAdvanced'))el('psAdvanced').open=!!draft.more;
     update()
   }
   el(id?'pskey':'psname').focus()
 }
 function done(){
   conceal();session++;busy='';pending=null;drafts.clear();
   if(root.open)root.close();
   root.replaceChildren()
 }
 function usagePanel(){
   hideAndUpdate();
   const box=el('psHistory'),open=box.hidden;
   if(open)restoreScroll=el('psScroll').scrollTop;
   el('psFields').hidden=el('psBottom').hidden=open;
   el('psUsage').textContent=open?'返回设置':'调用与用量';
   el('providerTitle').textContent=open?'调用与用量':'模型设置';
   box.hidden=!open;box.innerHTML=open?usageContent():'';
   el('psScroll').scrollTop=open?0:restoreScroll
 }
 function spin(what){
   busy=what;
   el('psFields').disabled=!!busy;
   for(const id of ['psSave','psTest','psRemove','psUsage'])el(id).disabled=!!busy;
   el('psClose').disabled=!!busy&&busy!=='test';
   el('psTest').textContent=busy==='test'?'测试中…':'测试连接'
 }
 async function submit(action){
   if(busy)return;
   const turn=session,remove=action==='remove';
   hideAndUpdate();
   if(remove&&!removing){
     removing=true;el('psRemove').textContent=profile.id==='deepseek'?'确认清除':'确认删除';
     return message(profile.id==='deepseek'?'将清除这台电脑保存的官方密钥。已有设计会保留。':'将删除这份配置和密钥。已有设计会保留。','bad')
   }
   if(!remove&&!profile.id&&!val('psname')){el('psname').focus();return message('请填写供应商名称。','bad')}
   if(!remove&&!val('psmodel')){el('psmodel').focus();return message('请填写模型 ID。','bad')}
   if(!remove&&!el('psSecret').hidden&&!val('pskey')&&(!canKeep()||replacing)){
     el('pskey').focus();return message(replacing?'请填写新密钥，或点“取消更换”保留原密钥。':'请先填写 API 密钥。','bad')
   }
   const dirty=edited();
   if(action==='save'&&!dirty&&profile.configured&&profile.id===info.active&&!pending)return done();
   spin(action);
   message(action==='test'?'正在向 '+displayModel(val('psmodel'))+' 发送一条短测试…':'');
   let answer;
   try{
     answer=await api('provider',{action,revision:info.revision,profile:remove?{id:profile.id}:read()})
   }catch(e){
     if(turn!==session)return;
     spin('');
     if(action==='test'&&!dirty&&profile.configured){
       try{
         const latest=await api('status');
         if(turn!==session)return;
         if(latest.revision===info.revision){
           apply(latest);profile=info.profiles.find(p=>p.id===profile.id);update()
         }
       }catch(_){}
     }
     if(turn!==session)return;
     if(action==='test'&&dirty)message(e.message+' 未保存更改。','bad');
     else message(e.message,'bad');
     return
   }
   if(turn!==session)return;
   spin('');
   if(action==='test'){
     if(!dirty&&profile.configured){
       profile.receipt=answer.receipt;apply(info);update()
     }
     if(dirty)message('测试通过 · '+answer.seconds+' 秒。点“'+el('psSave').textContent+'”保留这份设置。','good');
     else message('');
     return
   }
   apply(answer);
   const resume=pending;
   done();
   if(remove)return notify((profile.id==='deepseek'?'已清除官方密钥。':'已删除供应商配置。')+(info.configured?'当前使用 '+info.account+'。':'发送前请先设置密钥。'));
   if(resume){await resume();return}
   const chosen=info.profiles.find(p=>p.id===info.active);
   notify('已保存 · '+displayModel(info.model)+(chosen.receipt?.outcome==='ok'?' · 测试通过':'')+'。')
 }
 function setup(){
   root=$('#providerDialog');
   window.addEventListener('blur',hideAndUpdate);
   window.addEventListener('resize',()=>{if(root.open&&!el('psHistory')?.hidden)return;if(root.open)wrapKey()});
   document.addEventListener('visibilitychange',()=>{if(document.hidden)hideAndUpdate()});
   root.addEventListener('cancel',e=>{
     e.preventDefault();
     if(!el('psHistory').hidden)return usagePanel();
     if(!busy||busy==='test')done()
   });
   root.addEventListener('keydown',e=>{
     e.stopPropagation();
     if(e.key==='Enter'&&!e.isComposing&&['pskey','psFull'].includes(e.target.id)){
       e.preventDefault();if(!pending)submit('save').catch(err=>notify(err.message))
     }
   });
   root.addEventListener('paste',e=>e.stopPropagation());
   root.addEventListener('input',ev=>{
     ev.stopPropagation();
     if(removing){removing=false;el('psRemove').textContent=profile.id==='deepseek'?'清除密钥':'删除配置'}
     const editingKey=['pskey','psFull'].includes(ev.target.id);
     if(ev.target.id==='psFull')el('pskey').value=ev.target.value.trim();
     if(!editingKey||el('psReveal').disabled)conceal();
     else if(!ev.target.value){conceal();el('pskey').focus()}
     else wrapKey();
     if(ev.target.id==='psbase')splitURL();
     if(ev.target.id==='psformat'&&profile.id!=='deepseek'){
       const fmt=val('psformat');el('pspath').value=pathFor(fmt,val('psbase'));
       if(val('psauth')!=='none')el('psauth').value=fmt==='messages'?'x-api-key':'bearer'
     }
     if(ev.target.id!=='psprofile')update();
     message(info.notice,'bad')
   });
   root.addEventListener('change',ev=>{
     ev.stopPropagation();
     if(ev.target.id==='psprofile')chooseProfile(val('psprofile'))
   });
   root.addEventListener('click',ev=>{
     ev.stopPropagation();
     const target=ev.target.closest('button');
     if(!target||target.disabled)return;
     switch(target.id){
       case 'psUsage':usagePanel();break;
       case 'psClose':done();break;
       case 'psReveal':toggleKey();break;
       case 'psReplace':replaceKey();break;
       case 'psNew':chooseProfile('');break;
       case 'psSave':case 'psTest':case 'psRemove':submit(target.id.slice(2).toLowerCase()).catch(e=>notify(e.message));break
     }
   })
 }
 async function open(resume=null){
   if(!root)setup();
   if(root.open)return;
   await refresh();
   if(root.open)return;
   session++;pending=resume;busy='';
   render(info.active);
   root.showModal();
   el(info.configured?'psprofile':'pskey').focus({preventScroll:true})
 }
 return {refresh,open,receiptText}
})();
