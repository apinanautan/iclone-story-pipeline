(()=>{
 const version=chrome.runtime.getManifest().version;
 const key="__icPreviewObserver";
 if(globalThis[key]?.version===version)return;
 globalThis[key]?.dispose();
 const selector='[data-message-author-role="user"],[data-message-author-role="assistant"],[data-turn="user"],[data-turn="assistant"],article[data-role="user"],article[data-role="assistant"]';
 const conversation=()=>location.origin==="https://chatgpt.com"&&/\/c\/[a-zA-Z0-9-]+\/?$/.test(location.pathname);
 function scan(id){
  const url=location.href;
  if(!conversation())return {version,found:false,messages:0,url};
  const extra='main article,main [role="article"],[data-testid^="conversation-turn-"],[data-turn-id],[data-message-id]';
  const interactive='form,[contenteditable],textarea,input,#prompt-textarea,[data-testid="composer"],[data-type="unified-composer"],[role="textbox"],nav,aside,header,footer,[role="dialog"],#cc5-goal-floating-panel';
  const clean=e=>{
   if(e.matches(interactive)||e.closest(interactive))return "";
   const clone=e.cloneNode(true);
   clone.querySelectorAll(interactive+',button,[role="button"],script,style,[hidden],[aria-hidden="true"]').forEach(n=>n.remove());
   return String(clone.textContent||"").replace(/[\u200B-\u200D\uFEFF]/g,"");
  };
  const marker=new RegExp("\\[iClone\\s+Handoff\\s+"+id+"\\s*\\]");
  const turns=Array.from(document.querySelectorAll(selector+','+extra));
  const messages=turns.filter(e=>!e.matches(interactive)&&!e.closest(interactive));
  let found=messages.some(e=>marker.test(clean(e)));
  if(!found){
   const main=Array.from(document.querySelectorAll('main,[role="main"]'));
   found=main.some(e=>marker.test(clean(e)));
  }
  return {version,found,messages:messages.length,url};
 }
 function onMessage(m,_sender,reply){
  if(m?.type==="iclone-handoff-probe"&&/^[a-f0-9]{32}$/.test(m.id))reply(scan(m.id));
 }
 chrome.runtime.onMessage.addListener(onMessage);
 function dispose(){
  clearInterval(timer);
  try{chrome.runtime.onMessage.removeListener(onMessage)}catch(e){console.debug("[iClone preview] observer disposed",e)}
  if(globalThis[key]?.version===version)delete globalThis[key];
 }
 async function wake(){
  if(!conversation())return;
  try{
   if(!chrome.runtime?.id){dispose();return}
   await chrome.runtime.sendMessage({type:"iclone-goal-ready"});
  }catch(e){
   console.warn("[iClone preview] content → service worker",e);
   if(/context invalidated/i.test(String(e)))dispose();
  }
 }
 const timer=setInterval(wake,2000);
 globalThis[key]={version,dispose};
 wake();
})();
