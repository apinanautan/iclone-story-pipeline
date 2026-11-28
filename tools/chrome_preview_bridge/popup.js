const PREVIEW_KEY=LOCAL_PREVIEW_KEY;
const roomId=x=>{try{const u=new URL(x);return u.origin==="https://chatgpt.com"&&/\/c\/[a-zA-Z0-9-]+\/?$/.test(u.pathname)?u.pathname.replace(/\/$/,"").split("/").at(-1).toLowerCase():null}catch{return null}};
const sameRoom=(a,b)=>!!roomId(a)&&roomId(a)===roomId(b);
// Plain Thai for every error (user 2026-11-28: raw "TypeError: Failed to fetch" means nothing to the user)
const thai=e=>{const m=String(e?.message||e);return /fetch|NetworkError/i.test(m)?"ต่อโปรแกรมในเครื่องไม่ได้: เปิดหน้าต่าง Ai-iclone (ตัวเชื่อมเปิดเอง) แล้วลองใหม่":m.replace(/^(Type)?Error:\s*/,"")};
const STEP={pending:"รอส่ง",claimed:"กำลังส่ง",sent:"ส่งแล้ว",needs_review:"ต้องตรวจในแชต"};
async function showTop(){
 const el=document.querySelector("#top");
 try{
  const r=await fetch("http://127.0.0.1:18764/status",{headers:{"X-Preview-Key":PREVIEW_KEY},cache:"no-store",signal:AbortSignal.timeout(2000)});
  if(!r.ok)throw Error(r.status===403?"คีย์ไม่ตรงกับโปรแกรมในเครื่อง":"โปรแกรมในเครื่องตอบ "+r.status);
  const d=await r.json(),[tab]=await chrome.tabs.query({active:true,currentWindow:true});
  const here=sameRoom(d.bound?.url,tab?.url);
  el.innerHTML="";const line=(t,c)=>{const s=document.createElement("div");s.textContent=t;if(c)s.className=c;el.append(s)};
  line("✓ เชื่อมโปรแกรมในเครื่องแล้ว","ok");
  line("งานตอนนี้: "+(d.now?.story?d.now.story+" ท่อน "+d.now.part:"ยังไม่ได้เลือกเรื่อง"));
  line("แชตที่รับภาพ: "+(!d.bound?.url?"ยังไม่ผูก":here?"แชตนี้ ✓"+(d.bound.story?" ("+d.bound.story+")":""):"แชตอื่น"+(d.bound.story?" ("+d.bound.story+")":"")),d.bound?.url&&!here?"bad":"");
  if(/^https:\/\/chatgpt\.com\/(?:[^/?#]+\/)*c\/[a-zA-Z0-9-]+\/?$/.test(d.bound?.url||"")){
   const link=document.createElement("a");link.href=d.bound.url;link.target="_blank";link.rel="noopener";
   const tabs=await chrome.tabs.query({url:"https://chatgpt.com/*"}),target=tabs.find(t=>sameRoom(t.url,d.bound.url));
   link.textContent=(target?.title?"ห้องรับภาพ: "+target.title:"เปิดห้องรับภาพที่ผูกไว้")+" ↗";link.onclick=e=>{e.preventDefault();void openExactChat(d.bound.url).catch(()=>{})};el.append(link);
  }

  if(d.job?.state)line("ภาพล่าสุด: "+(STEP[d.job.state]||d.job.state)+(d.generating?" · กำลังทำภาพใหม่":""));
 }catch(e){el.innerHTML="";const s=document.createElement("div");s.className="bad";s.textContent="✗ "+thai(e);el.append(s)}
}
showTop();setInterval(showTop,2000);
async function goalControl(action){if(action==="resume")document.querySelector("#goalstatus").textContent="กำลังส่งข้อความแรกทันที...";const s=await chrome.runtime.sendMessage({type:"iclone-goal-control",action});document.querySelector("#goalstatus").textContent=(s?.enabled?"เปิด — ":"หยุด — ")+(s?.status||(s?.error?thai(s.error):"")||"ไม่ทราบสถานะ")+(s?.achievement?"\nStop key: "+s.achievement:"")}
document.querySelector("#goalpause").onclick=()=>goalControl("pause");
document.querySelector("#goalresume").onclick=()=>goalControl("resume");
goalControl("status").catch(()=>document.querySelector("#goalstatus").textContent="ตัวติดตามยังไม่พร้อม ลองปิดแล้วเปิด popup ใหม่");
setInterval(()=>goalControl("status").catch(()=>{}),1000);
async function copyPrompt(mode){
 const el=document.querySelector("#copystatus"),btn=document.querySelector("#copy-"+mode);
 btn.disabled=true;el.textContent="กำลังอ่านข้อมูลจากโปรเจกต์...";
 try{
  const res=await fetch("http://127.0.0.1:18764/handoff/create",{method:"POST",headers:{"X-Preview-Key":PREVIEW_KEY,"Content-Type":"application/json"},cache:"no-store",body:JSON.stringify({kind:mode})});
  if(!res.ok)throw Error("อ่านข้อมูลไม่ได้ ("+res.status+")");
  const data=await res.json();
  if(!data.prompt)throw Error("ไม่พบข้อมูล Prompt");
  await navigator.clipboard.writeText(data.prompt);
  el.textContent="คัดลอกแล้ว — วางและส่งในแชตใหม่ ภาพจาก iClone จะส่งเข้าแชตนั้นเอง";
 }catch(e){el.textContent="คัดลอกไม่สำเร็จ: "+thai(e)}
 finally{btn.disabled=false}
}
for(const mode of ["new","continue"])document.querySelector("#copy-"+mode).onclick=()=>copyPrompt(mode);

async function openExactChat(url){
 const clean=x=>String(x||"").split(/[?#]/)[0].replace(/\/$/,"");
 const matches=(await chrome.tabs.query({url:"https://chatgpt.com/*"})).filter(t=>sameRoom(t.url,url));
 if(matches.length){const t=matches[0];await chrome.tabs.update(t.id,{active:true});await chrome.windows.update(t.windowId,{focused:true});return}
 await chrome.tabs.create({url});
}
const device=typeof ICLONE_GOAL_DEVICE==="object"?ICLONE_GOAL_DEVICE:null;
document.querySelector("#goalmachine").textContent=device?"เครื่อง "+device.label+" · "+device.host:"เครื่องที่เปิด Chrome นี้";
let rosterPending=false;
async function pauseRoster(action,room){
 if(rosterPending)return;
 rosterPending=true;
 const el=document.querySelector("#goalaction");
 try{
  const result=await chrome.runtime.sendMessage({type:"iclone-goal-control",action,url:room?.url,session:room?.session});
  el.textContent=result?.error?thai(result.error):result?.paused?"หยุดติดตาม "+result.paused+" ห้องแล้ว":"ไม่มีห้องที่ต้องหยุด";
  await showGoalRooms();
 }catch(e){el.textContent=thai(e)}
 finally{rosterPending=false}
}
document.querySelector("#goalallpause").onclick=()=>void pauseRoster("pause-all");
async function showGoalRooms(){
 const el=document.querySelector("#goalrooms");
 try{
  const {rooms=[]}=await chrome.runtime.sendMessage({type:"iclone-goal-control",action:"list"});
  const [active]=await chrome.tabs.query({active:true,currentWindow:true});
  const here=String(active?.url||"").replace(/[?#].*$/,"").replace(/\/$/,"");
  const key=JSON.stringify([here,rooms]);if(el.dataset.key===key)return;el.dataset.key=key;
  document.querySelector("#goalallpause").hidden=!rooms.some(r=>r.mode!=="sleep");
  const title=document.createElement("p");title.textContent=rooms.length?"กำลังติดตาม "+rooms.length+" ห้อง (เฉพาะ Chrome โปรไฟล์นี้)":"ยังไม่มีห้องที่กำลังติดตาม";
  const rows=rooms.map(r=>{
   const btn=document.createElement("button");
   btn.textContent=(sameRoom(r.url,here)?"ห้องนี้ · ":"")+(r.title||"แชต "+r.url.split("/").at(-1).slice(0,12))+(r.mode==="sleep"?" · Sleep Mode":"")+(r.tabCount>1?" · เปิดซ้ำ รอให้เหลือแท็บเดียว":r.tabCount===0?" · รอเปิดห้อง":"");
   btn.title=r.url;
   btn.onclick=()=>void openExactChat(r.url).catch(()=>{});
   if(r.mode==="sleep")return btn;
   const row=document.createElement("div");row.className="row";
   const stop=document.createElement("button");stop.textContent="หยุด";stop.style.width="64px";
   stop.setAttribute("aria-label","หยุดติดตาม "+btn.textContent);
   stop.onclick=()=>void pauseRoster("pause-room",r);
   row.append(btn,stop);return row;
  });
  el.replaceChildren(title,...rows);
 }catch{}
}
showGoalRooms();setInterval(showGoalRooms,1500);
