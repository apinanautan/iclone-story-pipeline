"""Registered AC9 post-fit handoff; PartFit edits a copy, never the source."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid
try:
    from . import workspace_angelo_activity as eventlog
except ImportError:
    import workspace_angelo_activity as eventlog

HANDOFF = "partfit_handoff.json"
RECEIPT = "partfit_contact_receipt.json"
PIN = "ca414f72081ddab1896b6ee3d477614252a30b66"
TERMINAL = {"candidate_written", "clean_no_change"}
SCOPE = ("story", "actor", "label")


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def scoped(folder, name, suffix):
    if not isinstance(name, str) or Path(name).name != name or Path(name).suffix.lower() != suffix:
        raise ValueError(f"PartFit: expected plain {suffix} filename in the current run")
    p=(folder/name).resolve()
    if p.parent != folder.resolve() or not p.is_file():
        raise ValueError(f"PartFit: missing or out-of-scope file: {name}")
    return p


def declare(folder, *, story, actor, label, producer, blend, top, bottom, protected):
    """Call at the end of an approved AC9 fitting script, after saving the source."""
    folder=Path(folder).resolve()
    p=scoped(folder,blend,".blend")
    scoped(folder,producer,".py")
    data=dict(schema=1,story=story,actor=actor,label=label,stage="ai_3d",
              producer=producer,blend=blend,sha256=digest(p),top=top,bottom=bottom,protected=list(protected))
    target=folder/HANDOFF
    tmp=target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(target)
    return data


def pending(job, producer=None, *, mandatory=False):
    folder=Path(job["run_dir"]).resolve()
    path=folder/HANDOFF
    step=next((s for s in job.get("steps",[]) if s["number"]==job.get("next_step")),{})
    if step.get("key")!="ai_3d":
        if mandatory: raise ValueError("PartFit: only the current ai_3d AC9 fitting step may run contact fitting")
        return None
    if not path.is_file():
        if mandatory: raise ValueError(f"PartFit: no {HANDOFF} for this round; the AC9 fitting output must declare exact meshes")
        return None
    cfg=json.loads(path.read_text(encoding="utf-8-sig"))
    if producer is not None and Path(producer).name!=cfg.get("producer"):
        return None
    if step.get("record_status")!="start": raise ValueError("PartFit: start the current ai_3d step first")
    if cfg.get("schema")!=1 or cfg.get("stage")!="ai_3d" or any(cfg.get(k)!=job.get(k) for k in SCOPE):
        raise ValueError("PartFit: handoff scope/schema mismatch")
    scoped(folder,cfg.get("producer"),".py")
    source=scoped(folder,cfg.get("blend"),".blend")
    if digest(source)!=cfg.get("sha256"):
        raise ValueError("PartFit: source revision changed; regenerate the handoff from the AC9 fitting script")
    protective=cfg.get("protected")
    if not isinstance(protective,list) or len(protective)>64:
        raise ValueError("PartFit: declare the protected trim objects (use [] only when there is no trim)")
    names=[cfg.get("top"),cfg.get("bottom"),*protective]
    if any(not isinstance(x,str) or not x.strip() or len(x)>260 for x in names) or len(set(names))!=len(names):
        raise ValueError("PartFit: provide distinct exact object names for top, bottom and trim")
    signature=hashlib.sha256(json.dumps(cfg,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return folder,cfg,source,signature


def runtime():
    root=Path(os.environ.get("STUDIO_HUB_PARTFIT_ROOT") or
              Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))/"Studio Hub/PartFit")
    python=Path(os.environ.get("STUDIO_HUB_PARTFIT_PYTHON") or "C:/RGBMoCap/runtime/python.exe")
    receipt=root/"install.json"
    if not (receipt.is_file() and python.is_file() and (root/"source/src/partfit/__init__.py").is_file()
            and (root/"deps/warp").is_dir()):
        raise ValueError("PartFit: local CUDA runtime not installed; use the Studio Hub Tools setup guide")
    if json.loads(receipt.read_text(encoding="utf-8-sig")).get("commit")!=PIN:
        raise ValueError("PartFit: runtime build not pinned to the verified upstream commit")
    env=dict(os.environ)
    for k in ("GEMINI_API_KEY","AI_GATEWAY_API_KEY","FAL_KEY","OPENROUTER_API_KEY","PYTHONHOME"):
        env.pop(k,None)
    env.update(PYTHONPATH=os.pathsep.join(str(root/s) for s in ("source/src","deps")),
               PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",PYTHONNOUSERSITE="1",WARP_CACHE_PATH=str(root/"cache"))
    return str(python),env


def solve_child(argv, *, cwd, env, cfg):
    """Expose only the lifetime of the actual PartFit subprocess to the job badge."""
    root=Path(__file__).resolve().parents[1]
    with subprocess.Popen(argv,cwd=cwd,env=env) as child:
        fields=dict(source="ac9_cli",call_id=uuid.uuid4().hex,tool_id="ac9-partfit-contact",tool="PartFit",
                    operation="fit-contact",activity_mode="edit",worker_pid=child.pid,
                    worker_birth=eventlog.process_stamp(child.pid),
                    scope=dict(workflow="cc5",story=cfg["story"],actor=cfg["actor"],run_id=cfg["label"],
                               step="ai_3d",label="ฟิตจุดชนเฉพาะที่"))
        eventlog._event(root,"workspace_tool_started",**fields)
        code=None
        try:
            code=child.wait(timeout=150)
            if code:raise subprocess.CalledProcessError(code,argv)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            raise
        finally:
            eventlog._event(root,"workspace_tool_finished",**fields,status="returned" if code==0 else "failed")


def run(job, producer=None, *, mandatory=False):
    p=pending(job,producer,mandatory=mandatory)
    if p is None:return None
    folder,cfg,source,signature=p
    out=folder/(source.stem+"-partfit-contact.blend")
    receipt=folder/RECEIPT
    if receipt.is_file():
        old=json.loads(receipt.read_text(encoding="utf-8-sig"))
        if old.get("input_fingerprint")==signature and old.get("status") in TERMINAL:
            if old["status"]=="clean_no_change" or (out.is_file() and digest(out)==old.get("candidate_sha256")):
                print("PartFit: reused current verified receipt — "+old["status"],flush=True)
                return old
    python,env=runtime()
    if out.exists():raise ValueError("PartFit: previous candidate is for a different input or has changed; preserve it before rerunning")
    exe=os.environ.get("ANGELO_EXE") or str(Path(os.environ["LOCALAPPDATA"])/"Programs/Angelo/Angelo.exe")
    tools=Path(__file__).resolve().parent
    native=[exe,"-b","--disable-autoexec","--python-exit-code","1","-P",str(tools/"ac9_partfit_native.py"),"--"]
    print("AC9 → PartFit · fixing only a local layer-contact patch · no production save",flush=True)
    with tempfile.TemporaryDirectory(prefix=".partfit-",dir=folder) as tmp:
        w=Path(tmp); lock=folder/".partfit_contact.lock"
        try:
            fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
        except FileExistsError as e:
            raise ValueError("PartFit: contact fitting is already active or its lock needs inspection") from e
        os.close(fd)
        try:
            contract=w/"manifest.json";contract.write_text(json.dumps(cfg,ensure_ascii=False),encoding="utf-8")
            raw=w/"input.npz"; result=w/"result.npz"; stats=w/"audit.json"; candidate=w/"candidate.blend"
            subprocess.run([*native,"extract",str(source),str(contract),str(raw)],cwd=folder,check=True,timeout=75)
            solve_child([python,str(tools/"ac9_partfit_solver.py"),str(raw),str(result),str(stats)],cwd=folder,env=env,cfg=cfg)
            res=json.loads(stats.read_text(encoding="utf-8"))
            if res.get("status") not in ("clean_no_change","candidate_ready"):
                res.update(input_fingerprint=signature,source_file=source.name)
                receipt.write_text(json.dumps(res,indent=2),encoding="utf-8")
                raise ValueError("PartFit: no safe improvement; input kept, see contact receipt")
            if res["status"]=="candidate_ready":
                subprocess.run([*native,"apply",str(source),str(contract),str(raw),str(result),str(candidate)],
                               cwd=folder,check=True,timeout=90)
                if digest(source)!=cfg["sha256"]:raise ValueError("PartFit: source changed while running")
                if out.exists():raise ValueError("PartFit: output exists; not overwriting")
                candidate.rename(out)
                res.update(status="candidate_written",candidate_file=out.name,candidate_sha256=digest(out))
            res.update(input_fingerprint=signature,source_file=source.name,
                       upstream_commit=PIN,production_approved=False,cc5_imported=False)
            receipt.write_text(json.dumps(res,indent=2),encoding="utf-8")
        finally:
            lock.unlink(missing_ok=True)
    print("PartFit:",res["status"],receipt.name,flush=True)
    return res


def catalog(root):
    try:
        runtime(); status="พบ runtime ที่ตรวจเวอร์ชันแล้ว · รอผลจาก AC9"
    except (ValueError,OSError):
        status="ต้องตั้งค่า PartFit CUDA (ดูคู่มือ)"
    return dict(id="ac9-partfit-contact",category="เสื้อผ้า / Rig / Mesh",title="PartFit · ฟิตเฉพาะจุดชน (ต่อจาก AC9 ได้)",
        source=str(Path(root)/"scripts/ac9_partfit_contact.py"),cwd=str(root),
        command="py -3 scripts/PartFit.py --label <current-AC9-label>",
        purpose="AC9 เรียกหลังสคริปต์ฟิตที่ลงทะเบียนส่ง handoff ตรงงาน เก็บจุดชนเฉพาะที่โดยล็อกกางเกง ปก สาบ และร่าง สร้างไฟล์ลองแยกเมื่อผ่าน ไม่อนุมัติหรือส่งเข้า CC5 อัตโนมัติ",
        status=status,mode="template",receipt=None,official_url="https://github.com/weilueluo/rigfit")
