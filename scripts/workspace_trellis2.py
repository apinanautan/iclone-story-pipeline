"""Run the existing free, local StableGen TRELLIS.2 ComfyUI graph and report real progress."""
from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

if __package__:
    from . import workspace_angelo_activity as observations
else:
    import workspace_angelo_activity as observations

ROOT = Path(__file__).resolve().parents[1]
PORT = 8188
HTTP = f"http://127.0.0.1:{PORT}"
DEFAULT_COMFY = Path(os.environ.get("STUDIO_HUB_COMFY_ROOT") or "E:/StableGen/ComfyUI")
STAGES = {"1":"อ่านรูป","5":"โหลดโมเดลตัดพื้นหลัง","6":"ตัดพื้นหลัง","7":"จัดขอบภาพ",
          "8":"อ่านรูปอ้างอิง","13":"ขึ้นโครงหัวและผม","14":"ถอดรูปทรง",
          "18":"เก็บรายละเอียดเมช","19":"สร้างเมช","22":"สร้างสีและวัสดุ",
          "23":"ถอดรายละเอียดวัสดุ","28":"ลดจำนวนหน้าเมช","24":"จัด UV","25":"อบเทกซ์เจอร์",
          "26":"ใส่วัสดุ","27":"ส่งออก GLB"}
TEXT_PROGRESS = re.compile(r'(?im)^(unwrap: [^:\r\n]+(?:\([^)]+\))?|Bake texture):[ \t]*(\d{1,3})%')


def percent(value, maximum):
    if type(value) not in (int,float) or type(maximum) not in (int,float):return None
    if not math.isfinite(value) or not math.isfinite(maximum) or maximum <= 0 or not 0 <= value <= maximum:return None
    return min(100,max(0,int(value*100/maximum)))


def text_progress(node, data):
    prefixes = ("unwrap:",) if node == "24" else ("bake texture",) if node == "25" else ()
    for stage, amount in reversed(TEXT_PROGRESS.findall(data.replace("\r","\n"))):
        if stage.lower().startswith(prefixes) and int(amount)<=100:
            name=("แพ็ก UV" if "pack" in stage.lower() else "คลี่ UV") if node=="24" else "อบเทกซ์เจอร์"
            return name,int(amount)
    return None


def native_progress(event, payload, expected_id, node):
    if payload.get("prompt_id") not in (None, expected_id):return None
    if event == "progress":
        actual_node = str(payload.get("node") or node or "")
        if actual_node!=node:return None
        return percent(payload.get("value"),payload.get("max"))
    if event == "progress_state":
        row=(payload.get("nodes") or {}).get(node) or {}
        if row.get("state")!="running":return None
        return percent(row.get("value"),row.get("max"))
    return None


def to_display(node, value=None, name=None):
    stage=name or STAGES.get(node,"กำลังประมวลผล")
    return (stage, value if type(value) is int and 0<=value<=100 else None)


def write_json(path, obj):
    tmp=path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf8")
    tmp.replace(path)


class Signal:
    def __init__(self, folder):
        self.folder=folder; self.last=None; self.checked=0
        self.f=dict(source="trellis_cli",call_id=uuid.uuid4().hex,tool_id="stablegen-trellis2",
                    tool="TRELLIS.2",operation="generate-local",activity_mode="edit",**observations.identity())
    def publish(self, stage, pct=None, status=None):
        value=(stage,pct,status)
        if value==self.last and time.monotonic()-self.checked<3:return
        self.last=value;self.checked=time.monotonic()
        label=f"TRELLIS.2 · {stage}"+(f" {pct}%" if pct is not None else "")
        msg=dict(self.f,scope={"label":label},trellis_stage=stage,trellis_percent=pct)
        if status is not None:msg["status"]=status
        observations._event(ROOT,"workspace_tool_finished" if status else "workspace_tool_started",**msg)
        print(label,flush=True)


async def handle_job(args, signal, run_dir):
    import aiohttp
    input_file=args.image.resolve()
    if not input_file.is_file() or input_file.suffix.lower() not in {".png",".jpg",".jpeg",".webp"} or input_file.stat().st_size>20*1024**2:
        raise ValueError("เลือกรูป PNG/JPG/WebP ที่มีอยู่ ขนาดไม่เกิน 20 MB")
    comfy=args.comfy_root.resolve()
    workflow=json.loads((ROOT/"data"/"stablegen_trellis2_api.json").read_text(encoding="utf8"))
    if not all((comfy/"models"/rel).is_file() for rel in (
        "diffusion_models/trellis_2_bf16.safetensors","clip_vision/dino_v3_vit_l.safetensors",
        "vae/trellis_2_shape_vae_bf16.safetensors","vae/trellis_2_texture_vae_bf16.safetensors",
        "background_removal/birefnet.safetensors")):
        raise RuntimeError("ไม่พบโมเดล TRELLIS.2 ชุดเดิมในโฟลเดอร์ StableGen ที่เลือก")
    timeout=aiohttp.ClientTimeout(total=12)
    async with aiohttp.ClientSession(timeout=timeout,trust_env=False) as api:
        async def get(path):
            async with api.get(HTTP+path) as resp:
                resp.raise_for_status();return await resp.json()
        async def post(path, payload, multipart=False):
            async with api.post(HTTP+path,**({"data":payload} if multipart else {"json":payload})) as resp:
                data=await resp.json(content_type=None)
                if resp.status>=400:
                    raise RuntimeError(f"StableGen HTTP {resp.status}: {str(data)[:800]}")
                return data
        launched_log=args.local_run_log.resolve() if args.local_run_log else None
        if launched_log is not None:
            runs_root=Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local")).resolve()/"Studio Hub"/"Tools"/"StableGen-TRELLIS2"
            if not launched_log.is_relative_to(runs_root) or not launched_log.is_file() or not launched_log.name.endswith("stderr.log"):
                raise ValueError("อ่านเปอร์เซ็นต์ได้เฉพาะจาก log งาน StableGen ใน Studio Hub")
        try:await get("/system_stats")
        except (aiohttp.ClientError,TimeoutError):
            if not args.start_local:raise RuntimeError("เปิด StableGen เดิมก่อน หรือใช้ --start-local")
            if not (comfy/"main.py").is_file():raise RuntimeError("ไม่พบทางเปิด ComfyUI ของ StableGen")
            out=run_dir/"comfy.stdout.log";launched_log=run_dir/"comfy.stderr.log"
            with out.open("ab") as o,launched_log.open("ab") as e:
                proc=subprocess.Popen([sys.executable,"main.py","--listen","127.0.0.1","--port",str(PORT),"--lowvram","--disable-auto-launch"],
                    cwd=comfy,stdin=subprocess.DEVNULL,stdout=o,stderr=e,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            write_json(run_dir/"server.json",{"pid":proc.pid,"loopback":HTTP})
            for _ in range(65):
                if proc.poll() is not None:raise RuntimeError("StableGen เปิดไม่สำเร็จ")
                try:
                    await get("/system_stats")
                    break
                except (aiohttp.ClientError,TimeoutError):
                    await asyncio.sleep(2)
            else:raise RuntimeError("รอ StableGen เปิดเกินเวลาที่กำหนด")
        queue=await get("/queue")
        if queue.get("queue_running") or queue.get("queue_pending"):raise RuntimeError("StableGen ยังมีงานอื่นในคิว ไม่สั่งทับ")
        for name in {v["class_type"] for v in workflow.values()}:
            if name not in await get("/object_info/"+name):raise RuntimeError("ไม่มีโหนดใน StableGen: "+name)
        workflow["28"]={"class_type":"DecimateMesh","inputs":{"mesh":["19",0],"target_face_count":args.faces,"placement_mode":"midpoint"}}
        workflow["24"]["inputs"]["mesh"]=["28",0]
        # Weld shared positions before packing, preserve the original high-res mesh in node 25 for texture projection.
        workflow["24"]["inputs"]["weld_distance"]=0.00065
        group="studio-trellis2-"+run_dir.name
        form=aiohttp.FormData()
        form.add_field("subfolder",group)
        form.add_field("image",input_file.read_bytes(),filename="reference"+input_file.suffix.lower(),content_type="application/octet-stream")
        uploaded=await post("/upload/image",form,True)
        if uploaded.get("subfolder")!=group:raise RuntimeError("ยืนยันตำแหน่งรูปใน StableGen ไม่ได้")
        workflow["1"]["inputs"]["image"]=group+"/"+uploaded["name"]
        workflow["27"]["inputs"]["filename_prefix"]=group+"/Head-and-Hair-TRELLIS2"
        ident=uuid.uuid4().hex
        async with api.ws_connect(HTTP.replace("http:","ws:")+"/ws?clientId="+ident,heartbeat=25,timeout=10) as ws:
            submitted=await post("/prompt",{"prompt":workflow,"client_id":ident})
            prompt_id=submitted["prompt_id"]
            write_json(run_dir/"receipt.json",{"status":"queued","prompt_id":prompt_id,"backend":HTTP})
            # When reusing a server, logs are optional; only monitor the live job's
            # WebSocket, never assume someone else's server log belongs to it.
            node=""; value=None; stage=None; last_poll=0; log_mark=0
            deadline=time.monotonic()+1200
            while time.monotonic()<deadline:
                msg=None
                try:msg=await ws.receive(timeout=.7)
                except asyncio.TimeoutError:pass
                if msg is not None and msg.type==aiohttp.WSMsgType.TEXT:
                    ev=json.loads(msg.data); typ=ev.get("type"); data=ev.get("data") or {}
                    if data.get("prompt_id") in (None,prompt_id):
                        if typ=="executing":
                            node=str(data.get("node") or "")
                            value=None;stage=None
                            if launched_log and launched_log.is_file():log_mark=launched_log.stat().st_size
                        elif typ in ("progress","progress_state"):
                            nxt=native_progress(typ,data,prompt_id,node)
                            if nxt is not None:value=nxt
                if node in ("24","25") and launched_log and launched_log.is_file():
                    with launched_log.open("rb") as f:
                        size=launched_log.stat().st_size
                        f.seek(max(min(log_mark,size),size-32768))
                        found=text_progress(node,f.read(32768).decode("utf8","replace"))
                    if found:stage,value=found
                pretty,pct=to_display(node,value,stage)
                signal.publish(pretty,pct)
                if time.monotonic()-last_poll>=2:
                    last_poll=time.monotonic()
                    history=(await get("/history/"+prompt_id)).get(prompt_id)
                    if not history:continue
                    state=history.get("status",{}).get("status_str")
                    if state!="success":
                        write_json(run_dir/"receipt.json",{"status":"failed","prompt_id":prompt_id,"error":history.get("status")})
                        raise RuntimeError("TRELLIS.2 จบด้วยข้อผิดพลาด ตรวจ receipt.json")
                    items=[v for arrays in (history.get("outputs",{}).get("27") or {}).values() if isinstance(arrays,list)
                             for v in arrays if isinstance(v,dict) and str(v.get("filename","")).lower().endswith(".glb")]
                    if len(items)!=1:raise RuntimeError("ไม่พบ GLB ที่ตรงกับงานนี้")
                    item=items[0];out=(comfy/"output").resolve()
                    file=(out/item.get("subfolder","")/item["filename"]).resolve()
                    if not file.is_relative_to(out) or not file.is_file() or file.stat().st_size<1024 or file.parent.name!=group:
                        raise RuntimeError("ยืนยันไฟล์ GLB จากงานนี้ไม่ได้")
                    with file.open("rb") as f:
                        if f.read(4)!=b"glTF":raise RuntimeError("ไฟล์ผลไม่ใช่ GLB")
                    write_json(run_dir/"receipt.json",{"status":"generated","prompt_id":prompt_id,"glb_path":str(file),"bytes":file.stat().st_size})
                    signal.publish("ได้ไฟล์ GLB แล้ว",100,"completed")
                    print(str(file),flush=True);return
            raise RuntimeError("ยังไม่ได้ผลจากงานเดิม ไม่ส่งซ้ำอัตโนมัติ")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--image",required=True,type=Path)
    p.add_argument("--comfy-root",type=Path,default=DEFAULT_COMFY)
    p.add_argument("--faces",type=int,default=120000)
    p.add_argument("--start-local",action="store_true")
    p.add_argument("--local-run-log",type=Path,help="Known log belonging to this same local StableGen backend")
    args=p.parse_args(argv)
    if not 15000<=args.faces<=250000:p.error("--faces must be between 15000 and 250000")
    # No package reinstall: use the already-installed StableGen venv if invoked from Studio Hub.
    python=args.comfy_root/".venv"/"Scripts"/"python.exe"
    from importlib.util import find_spec
    if (python.is_file() and Path(sys.executable).resolve()!=python.resolve()) or find_spec("aiohttp") is None:
        if not python.is_file() or Path(sys.executable).resolve()==python.resolve():p.error("StableGen's aiohttp runtime is unavailable")
        return subprocess.call([str(python),"-u",str(Path(__file__).resolve()),*(argv if argv is not None else sys.argv[1:])])
    run_dir=Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))/"Studio Hub"/"Tools"/"StableGen-TRELLIS2"/"runs"/(datetime.datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:7])
    run_dir.mkdir(parents=True,exist_ok=False)
    print(f"receipt: {run_dir/'receipt.json'}",flush=True)
    signal=Signal(run_dir);signal.publish("เช็ก StableGen")
    try:
        asyncio.run(handle_job(args,signal,run_dir))
    except (Exception,KeyboardInterrupt) as e:
        signal.publish("หยุดก่อนมีผลยืนยัน",None,"failed")
        print(str(e),file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":raise SystemExit(main())

