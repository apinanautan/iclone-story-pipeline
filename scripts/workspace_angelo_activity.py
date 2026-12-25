"""Read-only Angelo observations and best-effort stage events.

No tool execution, scene writes, new queue, raw scripts or prompts in events.
Use the existing tagged Workspace log and the existing render worker receipt.
"""
from __future__ import annotations
import contextlib
import json
import os
import re
import time
import uuid
from pathlib import Path

STAGES={
    "kimodo_generate":("Kimodo","motion","edit",3600),
    "rig_prepare":("CC Rig","motion","edit",270),
    "retarget_export":("Retarget/FBX","motion","edit",3600),
    "iclone_motion":("ใส่ท่าใน iClone","motion","edit",1800),
    "fbx_verify":("FBX QA","qa","check",270),
    "anatomy_check":("ตรวจข้อมือ นิ้ว และเท้า","qa","check",600),
    "camera_check":("ตรวจกล้องและจุดตัด","qa","check",420),
    "hand_contact_check":("ตรวจมือทะลุพร็อพ","qa","check",600),
    "cc5_collar_fit":("Angelo · ฟิตคอเสื้อ","cloth","edit",600),
    "cc5_sleeve_fit":("Angelo · ฟิตปลายแขน/รักแร้","cloth","edit",600),
    "cc5_press_cloth":("Angelo · เก็บรอยยับผ้า","cloth","edit",600),
    "cc5_fit_review":("Angelo · ตรวจชุด 4 ท่า","qa","check",600),
    "cc5_prefit_review":("Angelo · ตรวจจุดทะลุ","cloth","check",600),
}
RENDER_PHASES={"starting":"prepare","rendering":"render_frames","encoding":"encode_video"}
TERMINAL={"done":"completed","failed":"failed","cancelled":"cancelled"}
SOURCE="angelo_python"
TOOLS={"anatomy_check":"angelo-anatomy-check","camera_check":"angelo-camera-check","hand_contact_check":"angelo-hand-contact"}

CC5_STEPS={k:v[0] for k,v in STAGES.items() if k.startswith("cc5_")}
TOOLS.update({k:"cc5-garment" for k in CC5_STEPS})

def process_stamp(pid):
    """Read-only Windows creation time and liveness; PID reuse is rejected."""
    if os.name!="nt" or type(pid) is not int or not 0<pid<2**32:return None
    import ctypes
    from ctypes import wintypes as w
    try:
        k=ctypes.WinDLL("kernel32",use_last_error=True)
        k.OpenProcess.argtypes=(w.DWORD,w.BOOL,w.DWORD);k.OpenProcess.restype=w.HANDLE
        k.CloseHandle.argtypes=(w.HANDLE,);k.CloseHandle.restype=w.BOOL
        k.WaitForSingleObject.argtypes=(w.HANDLE,w.DWORD);k.WaitForSingleObject.restype=w.DWORD
        k.GetProcessTimes.argtypes=(w.HANDLE,ctypes.POINTER(w.FILETIME),ctypes.POINTER(w.FILETIME),ctypes.POINTER(w.FILETIME),ctypes.POINTER(w.FILETIME));k.GetProcessTimes.restype=w.BOOL
        h=k.OpenProcess(0x1000|0x100000,False,pid)
        if not h:return None
        try:
            if k.WaitForSingleObject(h,0)!=258:return None
            a,b,c,d=(w.FILETIME() for _ in range(4))
            if not k.GetProcessTimes(h,ctypes.byref(a),ctypes.byref(b),ctypes.byref(c),ctypes.byref(d)):return None
            if k.WaitForSingleObject(h,0)!=258:return None
            return f"{a.dwHighDateTime:08x}{a.dwLowDateTime:08x}"
        finally:k.CloseHandle(h)
    except (OSError,ValueError,AttributeError):return None

def identity():
    return {"worker_pid":os.getpid(),"worker_birth":process_stamp(os.getpid())}

def verified_process(row,stamp=None):
    stamp=stamp or process_stamp
    birth=row.get("worker_birth")
    return bool(isinstance(birth,str) and re.fullmatch(r"[0-9a-f]{16}",birth)
                and stamp(row.get("worker_pid"))==birth)

def _event(root,event,**fields):
    if os.environ.get("ICLONE_WORKSPACE_OBSERVATION")=="0":return False
    path=Path(root)/"progress/now_log.txt"
    try:
        if not path.parent.is_dir():return False
        line=("@workspace "+json.dumps({"event":event,"source":SOURCE,"at":time.time(),**fields},
                                      ensure_ascii=True,separators=(",",":"))+"\n").encode("utf-8")
        with path.open("ab",buffering=0) as f:return f.write(line)==len(line)
    except (OSError,ValueError,TypeError):return False

class Outcome(dict):
    """Result summary plus tick(): report real progress of the same running call."""
    def __init__(self,send):
        super().__init__();self._send=send;self._last=None;self._at=0.
    def tick(self,label=None,**progress):
        value=(label,tuple(sorted(progress.items())));now=time.monotonic()
        same_label=self._last is not None and self._last[0]==label
        if value==self._last or (same_label and now-self._at<1):return
        self._last=value;self._at=now
        self._send(label,progress)

@contextlib.contextmanager
def observe(root,stage,*,scope=None):
    """Wrap an existing synchronous stage; do not alter its return or exception."""
    name,kind,mode,_=STAGES[stage]
    fields={"call_id":uuid.uuid4().hex,"tool":name if stage in TOOLS else "Angelo Python","tool_id":TOOLS.get(stage,"angelo-motion"),
            "operation":stage,"scope":scope or {},"activity_kind":kind,"activity_mode":mode,
            "parameters":{"action":stage},**identity()}
    t=time.monotonic()
    _event(root,"workspace_tool_started",**fields)
    def send(label,progress):
        if label:fields["scope"]={**fields["scope"],"label":label}
        _event(root,"workspace_tool_started",**fields,progress=progress)
    result=Outcome(send)
    try:
        yield result
    except BaseException as exc:
        _event(root,"workspace_tool_finished",**fields,status="failed",error_type=type(exc).__name__,
               duration_ms=round((time.monotonic()-t)*1000))
        raise
    else:
        _event(root,"workspace_tool_finished",**fields,status=("completed" if result.get("passed") is True else "failed" if result.get("passed") is False else "returned"),summary=result,duration_ms=round((time.monotonic()-t)*1000))

def scene_scope(bpy, scene):
    """Use exact saved story/part names; leave unknown projects unassigned."""
    m=re.match(r"^T(\d+)_C(\d+) \|",scene.name)
    if not m or not bpy.data.filepath:return {}
    path=Path(bpy.data.filepath);part=int(m.group(1));stem=re.fullmatch(r"ท่อน\s*(\d+)",path.stem)
    if not stem or int(stem.group(1))!=part or not path.parent.name:return {}
    return {"story":path.parent.name,"part":part,"shot":f"T{part}_C{int(m.group(2)):02d}"}

def mark_stage(row,now,stamp=None):
    """Only current exact stage and matching live PID can be displayed as active."""
    row.pop("angelo_live_verified",None)
    if row.get("source")!=SOURCE:return
    stage=row.get("operation")
    if not isinstance(stage,str) or stage not in STAGES or row.get("tool_id")!=TOOLS.get(stage,"angelo-motion"):return
    if stage in CC5_STEPS:
        ctx=row.get("scope") or {}
        if ctx.get("workflow")!="cc5" or not all(ctx.get(k) for k in ("story","actor","step")):return
        row["cc5_stage_label"]=CC5_STEPS[stage]
        val=row.get("summary") or {}
        verified=(stage=="cc5_fit_review" and bool(row.get("finished_at"))
                  and type(val.get("checked_poses")) is int and val["checked_poses"]==4
                  and isinstance(val.get("evidence_sha256"),str)
                  and re.fullmatch(r"[a-f0-9]{64}",val["evidence_sha256"]))
        if verified and val.get("passed") is True and row.get("status")=="completed":
            row["cc5_quality"]="passed"
        elif verified and val.get("passed") is False and row.get("status")=="failed":
            row["cc5_quality"]="failed"
    if row.get("finished_at"):return
    start=row.get("at")
    if type(start) not in (int,float) or not 0<=now-start<=STAGES[stage][3]:
        row["status"]="result not observed";return
    if verified_process(row,stamp):
        row["status"]="running";row["angelo_live_verified"]=True
    else:
        row["status"]="result not observed" if now-start>15 else "started"

def render_row(path,*,now=None,stamp=None):
    """Project only the known worker's existing current receipt, never raw output."""
    now=time.time() if now is None else now
    try:
        p=Path(path)
        if not p.is_file() or p.stat().st_size>65536:return None
        data=json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data,dict):return None
        job=data.get("job_id");state=data.get("state");updated=data.get("updated")
        if not isinstance(job,str) or not re.fullmatch(r"[0-9a-f]{32}",job):return None
        if type(updated) not in (int,float) or not 0<updated<=now+5:return None
        if state not in RENDER_PHASES and state not in TERMINAL:return None
        start=data.get("started_at",updated)
        if type(start) not in (int,float) or not 0<start<=updated:start=updated
        story=data.get("story");part=data.get("part")
        sc={"story":story,"part":part} if isinstance(story,str) and 0<len(story)<=128 and type(part) is int and part>0 else {}
        running=state in RENDER_PHASES and verified_process(data,stamp)
        phase=RENDER_PHASES.get(state,"render_"+state)
        status=TERMINAL.get(state,"running" if running else "started" if now-updated<=15 else "result not observed")
        progress={}
        for key in ("completed","total","percent","eta_seconds"):
            v=data.get(key)
            if type(v) is int and 0<=v<=10**9 and (key!="percent" or v<=100):progress[key]=v
        if "completed" in progress and "total" in progress and progress["completed"]>progress["total"]:
            progress.pop("completed");progress.pop("percent",None)
        elif "percent" not in progress:
            # Direct workers may emit fractional percentages. Keep the UI's
            # integer contract and prefer verified frame counts as fallback.
            done,total=progress.get("completed"),progress.get("total")
            value=data.get("percent")
            if type(done) is int and type(total) is int and total>0:
                progress["percent"]=100*done//total
            elif type(value) is float and 0<=value<=100:
                progress["percent"]=int(value)
        return {"id":"angelo:render:"+job,"call_id":job,"source":"angelo_render_receipt",
                "tool":"Angelo Render","tool_id":"angelo-render","operation":phase,
                "status":status,"at":start,"finished_at":updated if state in TERMINAL else None,
                "scope":sc,"parameters":{"action":phase},"activity_kind":"render","activity_mode":"edit",
                "angelo_live_verified":running,"progress":progress,"summary":{"state":state,**progress},
                "output":{"updated_at":updated},"legacy":False}
    except (OSError,ValueError,TypeError,OverflowError):return None

def include_render_row(rows,render,limit=160):
    """Keep the single existing render owner's receipt even if it is older
    than the recent Dino history. Preserve its actual timestamp and state."""
    if not render:return rows[:limit]
    if limit<=0:return []
    def stamp(row):
        x=row.get("finished_at") or row.get("at")
        return x if type(x) in (int,float) else 0
    return sorted([render,*[x for x in rows if x.get("id")!=render.get("id")][:limit-1]],
                  key=stamp,reverse=True)


def render_receipts(folder):
    """Only the native worker and the verified project manifest reader."""
    return [row for name in ("current.json", "observed-manifest.json")
            if (row := render_row(Path(folder) / name)) is not None]
