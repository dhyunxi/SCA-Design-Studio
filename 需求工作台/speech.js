'use strict';
// The desktop sends only a transcript. Dictation has a single destination: the existing composer.
const speechBar=(()=>{
 let ticket=null,stream=null,timer=0;
 const native=window.chrome?.webview;
 const api=window.SpeechRecognition||window.webkitSpeechRecognition;
 // Sending every utterance is an explicit choice for this window only.
 let direct=false;
 function setDirect(on){direct=!!on;status('')}
 function status(text){
   const item=$('#hearing');if(!item)return;
   item.hidden=!text;item.textContent=text||'';
   const mic=$('[data-a="say"]');if(!mic)return;
   const listening=!!ticket;
   mic.classList.toggle('listening',listening);
   mic.setAttribute('aria-pressed',String(listening));
   mic.title=listening?'结束听写':direct?'语音指令 · 说完发送，Esc 取消':'语音输入 · 说完可修改，再发送';
   mic.classList.toggle('voice-send',direct);
   mic.setAttribute('aria-label',listening?'结束听写':direct?'说完发送':'语音输入');
   mic.innerHTML=icon(listening?'stop':'mic');
 }
 function post(action,id,tail=''){native?.postMessage('voice|'+action+'|'+id+tail)}
 function cancel(){
   if(ticket){
     const id=ticket.id;ticket=null;
     if(native)post('cancel',id);
     const rec=stream;stream=null;if(rec)try{rec.abort()}catch{}
   }
   clearTimeout(timer);status('')
 }
 function arrive(id,kind,text){
   if(!ticket||id!==ticket.id||state?.id!==ticket.project)return;
   if(kind==='partial'||kind==='ready'){status((ticket.send?'说完发送 · Esc 取消　':'')+(text||'在听…'));return}
   const shouldSend=ticket.send&&ticket.revision===state.revision&&ticket.mode===requestMode&&
       !typing.trim()&&!working()&&!pendingImport&&!omitted.size&&overlay.hidden&&tab==='talk'&&
       ticket.context===JSON.stringify([surface.context(),sel?.id,scope,delivery,surface.inspiration(),docHub.items().map(x=>[x.name,x.size])]);
   ticket=null;stream=null;clearTimeout(timer);status('');
   if(kind!=='text'||!text.trim())return notify(text||'没听清，点麦克风再说一次。');
   const el=$('#message');if(!el||el.disabled)return;
   if(typing.length+text.length>12000)return notify('内容较长，请先整理输入框。');
   const space=typing&&!/[，。！？\s]$/.test(typing)?'，':'';
   typing=typing+space+text.trim();el.value=typing;draftText();harness.grow();
   el.focus({preventScroll:true});el.setSelectionRange(typing.length,typing.length);
   if(shouldSend)send().catch(e=>notify(e.message));
 }
 function start(){
   if(ticket){
      if(native)post('finish',ticket.id);else try{stream?.stop()}catch{cancel()}
      if(ticket)status('正在整理这句话…');return
   }
   const el=$('#message');if(!el)return;el.focus({preventScroll:true});
   const id=crypto.randomUUID();
   if(!native&&!api)return notify('可以按 Win + H 在输入框听写。');
   ticket={id,project:state.id,revision:state.revision,mode:requestMode,
       send:direct&&!working()&&!typing.trim()&&!pendingImport&&!omitted.size&&!oldView&&tab==='talk'&&
           !docHub.count()&&!state.awaiting&&!surface.inspiration(),
       context:JSON.stringify([surface.context(),sel?.id,scope,delivery,surface.inspiration(),docHub.items().map(x=>[x.name,x.size])])};
   status(ticket.send?'打开麦克风 · 说完发送，Esc 取消':'正在打开麦克风…');
   timer=setTimeout(()=>{cancel();notify('听写已结束。可以点麦克风再试。')},36000);
   try{
     if(native){
        const labels=(active()?.design?.parameters||[]).flatMap(p=>[p.label,p.area]).filter(Boolean);
        post('start',id,'|'+[...new Set(labels)].slice(0,48).map(x=>x.replace(/[|\r\n]/g,'').slice(0,24)).join('|'));
        return
     }
     // Standalone browser fallback. The desktop always uses Windows dictation.
     const rec=stream=new api();rec.lang='zh-CN';rec.interimResults=true;rec.continuous=false;
     rec.onstart=()=>arrive(id,'ready','');
     rec.onerror=()=>arrive(id,'error','浏览器听写不可用。可以在输入框按 Win + H。');
     rec.onresult=e=>{const item=e.results[e.resultIndex];arrive(id,item.isFinal?'text':'partial',item[0].transcript)};
     rec.onend=()=>arrive(id,'empty','');rec.start()
   }catch{cancel();notify('无法打开语音输入，可以按 Win + H。')}
 }
 function setup(){
   native?.addEventListener('message',e=>{
     if(typeof e.data!=='string'||!e.data.startsWith('voice|'))return;
     const [,id,status,...text]=e.data.split('|');arrive(id,status,text.join('|'))
   });
   window.addEventListener('blur',cancel);window.addEventListener('pagehide',cancel);
   document.addEventListener('keydown',e=>{if(e.key==='Escape'&&ticket){cancel();e.stopImmediatePropagation()}},true)
 }
 return {start,setup,cancel,direct:()=>direct,setDirect,live:()=>!!ticket,refresh:()=>status(ticket?'在听…':'')}
})();
