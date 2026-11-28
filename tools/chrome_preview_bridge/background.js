importScripts("config.local.js");
const BASE="http://127.0.0.1:18764";
const KEY=LOCAL_PREVIEW_KEY;
const IDLE_SECONDS=15;
let running=false;
const req=(path,body)=>fetch(BASE+path,{cache:"no-store",headers:{"X-Preview-Key":KEY,"Content-Type":"application/json"},...(body?{method:"POST",body:JSON.stringify(body)}:{})});
async function request(path,body){
 const r=await req(path,body);
 if(!r.ok){
  const detail=(await r.text()).match(/"error"\s*:\s*"([^"]+)"/)?.[1];
  throw Error(path+" HTTP "+r.status+(detail?": "+detail:""));
 }
 return r;
}
async function change(j,phase){await request("/stage",{id:j.id,phase})}
async function note(j,result){await request("/diagnostic",{id:j.id,result})}
async function receipt(j,state,result){await request("/receipt",{id:j.id,state,result})}
const isChat=value=>!!chatURL(value);
const chatTabs=()=>chrome.tabs.query({url:"https://chatgpt.com/*"});
let lastDiagnostic="";
async function diagnostic(stage,detail){
 const message=String(detail).replace(/https?:\/\/[^\s"']+/g,"[URL]").slice(0,400);
 const key=stage+" "+message;
 if(lastDiagnostic===key)return;
 lastDiagnostic=key;
 console.info("[iClone preview]",stage,message);
 try{await request("/bridge/log",{stage,detail:message})}
 catch(e){lastDiagnostic="";console.warn("[iClone preview] diagnostic relay",e)}
}
async function idle(){return await chrome.idle.queryState(IDLE_SECONDS)==="idle"}
function tick(){selfUpdate();checkHandoff();deliver()}
function start(){chrome.alarms.create("iclone-preview",{periodInMinutes:0.5});tick()}
// The relay copies newer files into this folder; reload once per new version (no manual reload, no loop).
async function selfUpdate(){try{
 const own=chrome.runtime.getManifest().version,v=(await (await request("/ext/version?have="+encodeURIComponent(own))).json()).version;
 const cmp=(a,b)=>{a=String(a).split(".").map(Number);b=String(b).split(".").map(Number);for(let i=0;i<Math.max(a.length,b.length);i++){if((a[i]||0)!==(b[i]||0))return (a[i]||0)-(b[i]||0)}return 0},newer=cmp(v,own)>0;
 const k="icloneReloadedFor";if(!newer||(await chrome.storage.local.get(k))[k]===v)return;
 await chrome.storage.local.set({[k]:v});chrome.runtime.reload();
}catch(e){await diagnostic("extension-update",e)}}
chrome.runtime.onInstalled.addListener(start);
chrome.runtime.onStartup.addListener(start);
chrome.alarms.onAlarm.addListener(a=>{if(a.name==="iclone-preview")tick()});
chrome.idle.setDetectionInterval(IDLE_SECONDS);
chrome.idle.onStateChanged.addListener(s=>{if(s==="idle")deliver()});
chrome.runtime.onMessage.addListener((m,s,reply)=>{if(m?.type==="iclone-idle"){idle().then(ok=>reply({ok})).catch(()=>reply({ok:false}));return true}});
async function page(tab,j,op,bytes=[]){
 const r=await chrome.scripting.executeScript({target:{tabId:tab.id},args:[j.url,j.id,j.kind,op,bytes,!!j.sleep],func:async(url,id,kind,op,bytes,sleepMode)=>{
  const name="iclone-preview-"+id.slice(0,8)+".jpg", marker="[iClone Preview "+id.slice(0,8)+"]";
  const message=marker+(kind==="scene_review"?" สำรวจฉากจริงจากภาพนี้ อ่าน scene_manifest และตรวจภาพต้นฉบับทั้งหมด วิเคราะห์มุมฉาก พร็อพที่ขาด และ blocking ก่อนวางแผนกล้องรอบสอง รักษา approval ตามโหมด":sleepMode?" ตรวจภาพจริงตามขั้น Preview และ Sleep Mode ที่ได้รับอนุญาต แก้ข้อผิดพลาดและตรวจซ้ำก่อนใช้ sleep-approve ห้ามข้าม QA":kind==="snap"?" ภาพหน้าต่าง iClone ตอนนี้ (Ai-iclone snap) ใช้ดูงานที่กำลังทำในแชตนี้ ไม่ใช่หลักฐานตรวจท่อน ไม่ต้องส่งซ้ำ":kind==="test"?" ทดสอบระบบจับภาพ iClone และส่งเข้าแชตอัตโนมัติหนึ่งครั้ง ตรวจว่าภาพมาถึงแล้วเท่านั้น ไม่ต้องส่งซ้ำหรือเริ่มงานใหม่":kind==="screen_review"?" ตรวจภาพหน้าต่าง iClone จริงเพื่อวิเคราะห์งานหรือปัญหาปัจจุบัน แก้เฉพาะส่วนที่จำเป็น ห้ามเรนเดอร์ก่อนอนุมัติ":" ตรวจภาพพรีวิวของท่อนปัจจุบันตามบทและกฎงาน แก้ต่อถ้ายังไม่ผ่าน ห้ามเรนเดอร์ก่อนอนุมัติ");
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));
  if(!globalThis.__icPreviewInput){globalThis.__icPreviewInput={last:0};for(const t of ["pointermove","pointerdown","keydown","wheel","touchstart","beforeinput","compositionstart"]){document.addEventListener(t,e=>{if(e.isTrusted)globalThis.__icPreviewInput.last=Date.now()},{capture:true,passive:true})}}
  const visible=e=>e&&e.getClientRects().length>0;
  const messageArea='[data-message-author-role],[data-turn-id],[data-testid^="conversation-turn-"],article,[role="dialog"],nav,aside,#cc5-goal-floating-panel';
  const candidates=Array.from(document.querySelectorAll('#prompt-textarea,[data-testid="prompt-textarea"],[contenteditable="true"][role="textbox"],[role="textbox"][aria-label],textarea[placeholder],textarea[aria-label],div[contenteditable="true"][data-placeholder]')).filter(e=>visible(e)&&!e.closest(messageArea)&&!e.disabled);
  const scopedEditors=candidates.filter(e=>e.closest('form,[data-type="unified-composer"],[data-testid="composer"],[data-testid="composer-container"],[data-testid="chat-input"]'));
  const c=candidates.find(e=>e.id==="prompt-textarea")||candidates.find(e=>e.getAttribute("data-testid")==="prompt-textarea")||(scopedEditors.length===1?scopedEditors[0]:null)||(candidates.length===1?candidates[0]:null);
  const controls='input[type="file"],#composer-submit-button,[data-testid="send-button"],[data-testid="stop-button"],[data-testid="composer-plus-btn"],button[aria-label*="dictation" i],button[aria-label*="voice" i],button[aria-label*="เสียง"]';
  let composer=c?.closest('form,[data-type="unified-composer"],[data-testid="composer"],[data-testid="composer-container"],[data-testid="chat-input"]');
  if(c&&!composer){for(let p=c.parentElement,i=0;p&&i<12&&p.tagName!=="MAIN"&&p.tagName!=="BODY";p=p.parentElement,i++){if(p.querySelector(controls)){composer=p;break}}}
  const chatId=x=>{try{const u=new URL(x);return u.origin==="https://chatgpt.com"&&/\/c\/[a-zA-Z0-9-]+\/?$/.test(u.pathname)?u.pathname.replace(/\/$/,"").split("/").at(-1).toLowerCase():null}catch{return null}};
  const here=()=>!!chatId(url)&&chatId(location.href)===chatId(url);
  const draft=()=>String(c?.value??c?.innerText??"").trim();
  const seen=()=>{
   const norm=t=>String(t||"").replace(/\s+/g," ").trim();
   const want=norm(message);
   const bad='form,[contenteditable],[data-testid="composer"],[data-message-author-role="assistant"],[data-turn="assistant"],article[data-role="assistant"],aside,nav,[role="dialog"]';
   const hasImage=e=>Array.from(e.querySelectorAll("img")).some(img=>{
    const label=[img.alt,img.getAttribute("aria-label"),img.closest("button")?.getAttribute("aria-label")].filter(Boolean).join(" ");
    return visible(img)&&img.complete&&img.naturalWidth>=48&&img.naturalHeight>=48&&
      (img.naturalWidth>=200&&img.naturalHeight>=200||/ไฟล์แนบของผู้ใช้|user attachment|uploaded image|iclone-preview/i.test(label));
   });
   const known=document.querySelectorAll('[data-message-author-role="user"],[data-turn="user"],article[data-role="user"]');
   if(Array.from(known).some(e=>!e.closest(bad)&&norm(e.innerText||e.textContent).includes(want)&&hasImage(e)))return true;
   const main=document.querySelector('main,[role="main"]');
   if(!main)return false;
   const walker=document.createTreeWalker(main,NodeFilter.SHOW_TEXT);
   for(let t=walker.nextNode();t;t=walker.nextNode()){
    if(!String(t.nodeValue).includes(marker))continue;
    for(let e=t.parentElement,i=0;e&&e!==main&&i<10;e=e.parentElement,i++){
     if(e.closest(bad))break;
     if(visible(e)&&norm(e.innerText||e.textContent).includes(want)&&hasImage(e)){
      const h=Array.from(e.querySelectorAll("h2,h3,[role='heading']")).map(x=>norm(x.textContent));
      if(h.some(x=>/^(ChatGPT พูดว่า:?|ChatGPT said:?)$/i.test(x)))break;
      return true;
     }
    }
   }
   return false;
  };
  const named=e=>[e.title,e.getAttribute("aria-label"),e.getAttribute("alt"),e.childElementCount===0?e.textContent.trim():""].some(v=>v?.includes(name));
  const own=()=>Array.from(composer?.querySelectorAll("[title],[aria-label],img,span")||[]).some(e=>visible(e)&&named(e));
  const removeSelector='[data-testid="remove-attachment"],button[aria-label*="Remove file"],button[aria-label*="Remove attachment"],button[aria-label^="ลบ "]';
  const foreign=()=>{
   const removes=Array.from(composer?.querySelectorAll(removeSelector)||[]).filter(visible);
   if(removes.length>1)return true;
   const thumbnails=Array.from(composer?.querySelectorAll('img[src^="blob:"]')||[]).filter(visible);
   if(thumbnails.length>1)return true;
   return removes.concat(thumbnails).some(e=>{
   if(!visible(e))return false;
   for(let parent=e,i=0;parent&&parent!==composer&&i<4;parent=parent.parentElement,i++){
    if(named(parent)||Array.from(parent.querySelectorAll("img,[title],[aria-label]")).some(named))return false;
   }
   return true;
   });
  };
  const busy=()=>Array.from(document.querySelectorAll('[data-testid="stop-button"],button[aria-label="หยุด"],button[aria-label="Stop"],button[aria-label="Stop generating"],button[title="หยุด"],button[aria-label*="End voice"],button[aria-label*="Stop recording"],button[aria-label*="หยุดบันทึก"],button[aria-label*="จบการสนทนาด้วยเสียง"]')).some(visible);
  const safe=async()=>!!(await chrome.runtime.sendMessage({type:"iclone-idle"}))?.ok&&here()&&c?.isConnected&&composer?.isConnected&&!busy()&&!foreign()&&Date.now()-globalThis.__icPreviewInput.last>3000;
  if(!here())return "wrong_chat";
  if(seen())return "sent";
  if(!c||!composer){
   const ed=Array.from(document.querySelectorAll('textarea,[contenteditable],[role="textbox"]')).filter(visible);
   const describe=e=>[e.tagName,e.id==="prompt-textarea"?"prompt-id":"-",e.hasAttribute("contenteditable")?"ce":"-",e.getAttribute("role")==="textbox"?"textbox":"-",e.closest("main")?"main":"-",e.closest(messageArea)?"turn":"-",e.closest("form")?"form":"-"].join(":");
   return "composer_missing c="+!!c+" wrap="+!!composer+" candidates="+candidates.length+" editors="+ed.slice(0,7).map(describe).join(",")+" main="+document.querySelectorAll('main,[role="main"]').length;
  }
  if(op==="probe"){
   if(busy())return "busy";
   if(foreign())return "other_attachment";
   if(own()&&draft()===message)return "drafted";
   if(own()&&!draft())return "attached";
   if(!own()&&!draft())return "empty";
   return "user_draft";
  }
  if(!await safe())return "wait";
  if(op==="attach"){
   if(draft()||own())return "wait";
   const accepts=e=>!e.disabled&&(!e.accept||/(image|\.jpe?g|\*)/i.test(e.accept));
   const scoped=Array.from(composer.querySelectorAll("input[type=file]")).filter(accepts);
   const inputs=scoped.length?scoped:Array.from(document.querySelectorAll("input[type=file]")).filter(accepts);
   const input=inputs.length===1?inputs[0]:null;
   const dt=new DataTransfer();dt.items.add(new File([new Uint8Array(bytes)],name,{type:"image/jpeg"}));
   if(input){input.files=dt.files;input.dispatchEvent(new Event("change",{bubbles:true}))}else c.dispatchEvent(new ClipboardEvent("paste",{clipboardData:dt,bubbles:true,cancelable:true}));
   for(let k=0;k<40;k++){await sleep(500);if(!here())return "wrong_chat";if(seen())return "sent";if(own()&&!foreign())return "attached"}
   return "attachment_unknown";
  }
  if(op==="draft"){
   if(!own()||draft())return "wait";
   c.focus({preventScroll:true});
   if("value" in c){Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,"value").set.call(c,message);c.dispatchEvent(new Event("input",{bubbles:true}))}
   else document.execCommand("insertText",false,message);
   return draft()===message?"drafted":"draft_unknown";
  }
  if(op==="send"){
   if(!own()||draft()!==message)return "wait";
   const selector='button#composer-submit-button,button[data-testid="send-button"],button[aria-label="ส่ง"],button[aria-label="Send"],button[aria-label="Send prompt"],button[aria-label="Send message"],button[title="ส่ง"],button[title="Send"]';
   const buttons=Array.from(composer.querySelectorAll(selector)).filter(e=>visible(e)&&!e.disabled&&e.getAttribute("aria-disabled")!=="true"&&!/หยุด|stop/i.test((e.getAttribute("aria-label")||"")+" "+(e.getAttribute("title")||"")));
   if(buttons.length!==1)return "button_wait";
   if(!await safe()||draft()!==message||!own()||!buttons[0].isConnected||buttons[0].disabled||buttons[0].getAttribute("aria-disabled")==="true")return "wait";
   buttons[0].click();
   for(let k=0;k<30;k++){await sleep(500);if(!here())return "wrong_chat";if(seen())return "sent"}
   return "send_unknown";
  }
  return "unknown";
 }});
 return r[0]?.result||"unknown";
}
async function deliver(){
 if(running)return;running=true;
 let j;
 try{
  const r=await request("/pending");j=await r.json();
  if(!j.id){
   const st=await (await request("/status")).json();
   if(st.job?.state!=="needs_review"&&!(st.job?.state==="claimed"&&st.job?.phase==="sending"))return;
   const recover=st.job;
   const ts=(await chatTabs()).filter(t=>sameGoalChat(t.url,recover.url));
   if(ts.length===1&&await page(ts[0],recover,"probe")==="sent")await receipt(recover,"sent","posted preview marker and image verified");
   return;
  }
  if(!await idle()){await note(j,"waiting: mouse or keyboard active");return}
  const tabs=(await chatTabs()).filter(t=>sameGoalChat(t.url,j.url));
  if(tabs.length!==1){await note(j,"waiting: bound chat not unique");return}
  const tab=tabs[0];
  let p=await page(tab,j,"probe");
  if(p==="sent"){if(j.state==="claimed")await receipt(j,"sent","posted preview marker and image verified");return}
  if(j.phase==="recover"){
   if(p==="drafted"||p==="attached"){await change(j,p);j.phase=p}
   else if(p==="empty"){await change(j,"pending");return}
   else {await note(j,"waiting: "+p);return}
  }
  if(j.state==="pending"){
   if(p!=="empty"){await note(j,"waiting: "+p);return}
   if(!await idle())return;
   await request("/claim",{id:j.id});j.state="claimed";j.phase="attach";
   const im=await request("/image/"+j.id);
   p=await page(tab,j,"attach",Array.from(new Uint8Array(await im.arrayBuffer())));
   if(p==="wait"){await change(j,"pending");return}
   if(p==="sent"){await receipt(j,"sent","posted preview marker and image verified");return}
   if(p!=="attached"){await receipt(j,"needs_review",p);return}
   await change(j,"attached");j.phase="attached";
  }
  if(j.phase==="attached"){
   if(!await idle()){await note(j,"waiting: user active after attachment");return}
   p=await page(tab,j,"probe");
   if(p==="sent"){await receipt(j,"sent","posted preview marker and image verified");return}
   if(p==="drafted"){await change(j,"drafted");j.phase="drafted"}
   else if(p==="attached"){
    p=await page(tab,j,"draft");
    if(p==="wait"){await note(j,"waiting: user active");return}
    if(p!=="drafted"){await receipt(j,"needs_review",p);return}
    await change(j,"drafted");j.phase="drafted";
   }else{await note(j,"waiting: "+p);return}
  }
  if(j.phase==="drafted"){
   if(!await idle()){await note(j,"waiting: user active before send");return}
   p=await page(tab,j,"probe");
   if(p==="sent"){await receipt(j,"sent","posted preview marker and image verified");return}
   if(p!=="drafted"){await note(j,"waiting: "+p);return}
   await change(j,"sending");j.phase="sending";
   p=await page(tab,j,"send");
   if(p==="wait"||p==="button_wait"){await change(j,"drafted");await note(j,"waiting: "+p);return}
   if(p==="sent"){await receipt(j,"sent","posted preview marker and image verified");return}
   await receipt(j,"needs_review",p);
  }
 }catch(e){
  await diagnostic("delivery",e);
  if(j?.id){
   try{if(j.phase==="sending"||j.phase==="attach")await receipt(j,"needs_review",String(e));else await note(j,String(e))}
   catch(reportError){await diagnostic("delivery-report",reportError)}
  }
 }
 finally{running=false}
}

importScripts("goal_tracker.js");

importScripts("sleep_mode.js");


let checkingHandoff=false,lastHandoffCheck=0;
async function checkHandoff(){
 if(checkingHandoff||Date.now()-lastHandoffCheck<5000)return;
 checkingHandoff=true;lastHandoffCheck=Date.now();
 let stage="handoff-pending";
 try{
  const {id}=await (await request("/handoff/pending")).json();
  const tabs=(await chatTabs()).filter(t=>!t.discarded&&isChat(t.url));
  const version=chrome.runtime.getManifest().version;
  stage="content-script";
  const probes=await Promise.allSettled(tabs.map(async tab=>{
   // Probe the current isolated world, re-injecting if a reload invalidated it.
   const probeId=id||"0".repeat(32);
   const probe=()=>chrome.tabs.sendMessage(tab.id,{type:"iclone-handoff-probe",id:probeId},{frameId:0});
   let result;
   try{result=await probe()}catch(e){console.debug("[iClone preview] reinjecting observer",e)}
   if(result?.version!==version){
    await chrome.scripting.executeScript({target:{tabId:tab.id},files:["achievement_observer.js","goal_panel.js"]});
    result=await probe();
   }
   if(result?.version!==version)throw Error("observer version did not match after injection");
   if(!sameGoalChat(result.url,tab.url))throw Error("tab navigated during observer probe");
   return {...result,tabId:tab.id};
  }));
  const failures=probes.filter(r=>r.status==="rejected");
  const scans=probes.filter(r=>r.status==="fulfilled").map(r=>r.value);
  const matches=id?scans.filter(scan=>scan.found):[];
  const summary=`version=${version} tabs=${tabs.length} responding=${scans.length} messages=${scans.reduce((n,s)=>n+s.messages,0)} matching=${matches.length}`;
  if(failures.length){await diagnostic(stage,summary+" error="+failures[0].reason);return}
  if(matches.length!==1){await diagnostic(id?"handoff-scan":stage,summary);return}
  stage="handoff-bind";
  const url=chatURL(matches[0].url);
  const current=(await chatTabs()).filter(t=>sameGoalChat(t.url,url));
  if(current.length!==1||current[0].id!==matches[0].tabId){await diagnostic(stage,"waiting: target tab changed or is open more than once");return}
  await request("/handoff/bind",{id,url});
  await diagnostic(stage,"bound after matching a posted handoff marker in one conversation");
  deliver();
 }catch(e){await diagnostic(stage,e)}
 finally{checkingHandoff=false}
}
chrome.runtime.onMessage.addListener((m,sender)=>{
 if(m?.type==="iclone-goal-ready"&&sender.frameId===0&&isChat(sender.url))checkHandoff();
});
