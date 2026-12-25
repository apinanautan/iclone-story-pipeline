"""Reusable Story Pipeline route to the installed RGB MoCap workers.
No provider calls, model installs, iClone mutations or per-shot scripts.
"""
from pathlib import Path
import importlib.util
import json
import math
import os
import subprocess

RGB_ROOT=Path(r"C:\\RGBMoCap")
STAGES=("prepare","people","person","exmr_preprocess","exmr_features","exmr","correct","export","rig")

def installation(root=RGB_ROOT):
    root=Path(root).resolve()
    return {"root":str(root),"installed":all((root/n).is_file() for n in
            ("RGBMoCap.cmd","worker_boot.py","runtime/python.exe","runtime_exmr/python.exe","mocap/runtime_registry.py")),
            "models":str(root/"models"),"downloads":str(root/"models/downloads"),
            "projects":str(root/"projects"),"stages":list(STAGES),
            "model":"exmr","ready_means":"runtime files found, not inference verified",
            "import_route":"Export BVH; retarget to the exact CC skeleton; use verified native Import External Motion. Do not apply raw BVH as an iMotion.",
            "workflow":"prepare -> people -> select verified person -> exmr_preprocess -> exmr_features -> exmr -> optional correct -> rig; reuse completed native results."}

def project_path(root,value):
    base=(Path(root)/"projects").resolve()
    if not isinstance(value,str) or not value.strip():raise ValueError("Specify the RGB MoCap project name or exact prepared path")
    target=Path(value)
    target=(target if target.is_absolute() else base/target).resolve()
    if target==base or not target.is_relative_to(base):
        raise ValueError("Project must be inside RGB MoCap projects")
    return target

def worker_command(root,stage,args):
    spec=importlib.util.spec_from_file_location("story_rgb_runtime_registry",Path(root)/"mocap/runtime_registry.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod.command(root,stage,args,frozen=True)

def execute(action="status",project="",video="",start=0.0,end=None,person_id=None,
            first_frame=0,end_frame=None,result="initial",timeout=600,root=RGB_ROOT):
    root=Path(root).resolve();info=installation(root)
    if action=="status":
        if project:
            target=project_path(root,project)
            info["project"]=str(target)
            info["prepared"]=(target/"project.json").is_file()
            info["bvh"] = str(target/"motion.bvh") if (target/"motion.bvh").is_file() else None
        return info
    if not info["installed"]:raise RuntimeError("RGB MoCap installation or runtime missing")
    if action in ("open","models"):
        target=root/("RGBMoCap.cmd" if action=="open" else "models")
        if not target.exists():raise FileNotFoundError(target)
        os.startfile(str(target))
        return {"status":"open_requested","path":str(target)}
    if action not in STAGES:raise ValueError("Unknown RGB MoCap action")
    target=project_path(root,project)
    if result not in ("initial","corrected_initial"):raise ValueError("Use initial or corrected_initial")
    if not isinstance(timeout,int) or isinstance(timeout,bool) or not 1<=timeout<=1200:
        raise ValueError("Timeout must be 1-1200 seconds")
    args=["--project",str(target)]
    if action=="prepare":
        source=Path(video)
        if not source.is_absolute() or not source.is_file() or source.suffix.lower() not in (".mp4",".mov",".avi",".mkv",".webm"):
            raise ValueError("Select an existing local source video")
        if target.exists():raise ValueError("Project already exists; inspect it instead of preparing twice")
        if not math.isfinite(start) or start<0 or (end is not None and (not math.isfinite(end) or end<=start)):
            raise ValueError("Invalid video range")
        args+=["--video",str(source.resolve()),"--motion-tool","exmr","--start",str(start)]
        if end is not None:args+=["--end",str(end)]
    else:
        manifest=target/"project.json"
        if not manifest.is_file():raise FileNotFoundError("Use the actual prepared model/person project path returned by the preceding stage")
        data=json.loads(manifest.read_text(encoding="utf-8"))
        if data.get("pipeline",{}).get("model")!="exmr" or not (target/"input.mp4").is_file():
            raise ValueError("Select the actual ExMR model/person folder, not a workspace or another model")
        args+=["--result", "corrected_initial" if action=="correct" else result]
        if action=="person":
            if type(person_id) is not int or person_id<0:raise ValueError("Select a verified detected person ID")
            frames=int(data["frames"])
            stop=frames if end_frame is None else end_frame
            if type(first_frame) is not int or type(stop) is not int or not 0<=first_frame<stop<=frames:
                raise ValueError("Person range outside prepared clip")
            args+=["--person-id",str(person_id),"--first-frame",str(first_frame),"--end-frame",str(stop)]
    cmd=worker_command(root,action,args)
    # One worker at a time across independent AI sessions. Never force an existing stage.
    lock=root/"projects"/".story_pipeline_worker.lock"
    try: fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL)
    except FileExistsError:raise RuntimeError("A Story Pipeline RGB worker is already active or unresolved; inspect it, do not launch twice")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump({"pid":os.getpid(),"stage":action,"project":str(target)},f)
        env=dict(os.environ,RGB_MOCAP_MANAGED="1",RGB_MOCAP_DATA=str(root))
        cp=subprocess.run(cmd,cwd=root,env=env,stdin=subprocess.DEVNULL,capture_output=True,
                          encoding="utf-8",errors="replace",timeout=timeout,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        events=[]
        for line in cp.stdout.splitlines():
            if not line.startswith("@@MOCAP@@"):continue
            try:e=json.loads(line[len("@@MOCAP@@"):])
            except ValueError:continue
            if e.get("type") in ("prepared","complete","error","failed"):
                events.append({k:e[k] for k in ("type","stage","project","output","elapsed","cached","message","error") if k in e})
        if cp.returncode:
            return {"status":"failed","stage":action,"exit_code":cp.returncode,"events":events[-4:],
                    "error":(cp.stderr or cp.stdout)[-1800:],"retry":"inspect the failed native stage; no automatic retry"}
        out={"status":"worker_returned","stage":action,"project":str(target),"events":events[-4:]}
        if any(e.get("type") in ("prepared","complete") for e in events):out["status"]="stage_complete"
        if action=="rig":
            bvh=target/"motion.bvh"
            if not bvh.is_file() or bvh.stat().st_size<100:
                out.update(status="unverified",error="Native worker returned without a valid motion.bvh")
            else:out.update(bvh=str(bvh),bytes=bvh.stat().st_size)
        return out
    finally:lock.unlink(missing_ok=True)

# Studio Hub's explicit, local single-actor workflow; reuses RGB's native stages.
VIDEO_EXTENSIONS=(".mp4",".mov",".avi",".mkv",".webm")
CLIP_STAGES=("prepare","track","exmr_preprocess","exmr_features","exmr","rig","save_fbx")

def validate_clip_fbx(video,destination,root=RGB_ROOT):
    src=Path(video)
    out=Path(destination)
    if not src.is_absolute() or not src.is_file() or src.suffix.lower() not in VIDEO_EXTENSIONS:
        raise ValueError("เลือกไฟล์วิดีโอในเครื่องก่อน (.mp4 .mov .avi .mkv .webm)")
    if not out.is_absolute() or out.suffix.lower()!=".fbx" or not out.parent.is_dir():
        raise ValueError("เลือกชื่อไฟล์ .fbx ในโฟลเดอร์ที่มีอยู่")
    if out.exists():
        raise FileExistsError("ชื่อไฟล์ FBX มีอยู่แล้ว กรุณาเลือกชื่อใหม่")
    if not installation(root)["installed"]:
        raise RuntimeError("ไม่พบ RGB MoCap / ExMR ที่ติดตั้งไว้ ไม่ได้ดาวน์โหลดหรือสร้างงาน")
    return src.resolve(), out.resolve()

def _clip_stage(root,stage,args,budget):
    cmd=worker_command(root,stage,args)
    env={**os.environ,"RGB_MOCAP_MANAGED":"1","RGB_MOCAP_DATA":str(root),
         "HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1","HF_DATASETS_OFFLINE":"1",
         "RGB_MOCAP_EXMR_OPTIONS":'{"static_camera":true,"smoothing":"global"}',
         "RGB_MOCAP_RESOURCE_SAFETY":"1"}
    cp=subprocess.run(cmd,cwd=root,env=env,stdin=subprocess.DEVNULL,
                      capture_output=True,encoding="utf-8",errors="replace",timeout=budget,
                      creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    events=[]
    for line in cp.stdout.splitlines():
        if line.startswith("@@MOCAP@@"):
            try: events.append(json.loads(line[len("@@MOCAP@@"):]))
            except ValueError: pass
    final=next((e for e in reversed(events) if e.get("type") in ("complete","prepared","error","failed","blocked")), {})
    if cp.returncode or final.get("type") not in ("complete","prepared"):
        detail=final.get("message") or final.get("error") or cp.stderr.strip().splitlines()[-1:] or "ไม่พบการยืนยันจาก RGB MoCap"
        if isinstance(detail,list): detail="; ".join(detail)
        missing=final.get("models")
        if isinstance(missing,list) and missing:detail+=" · โมเดลที่ขาด: "+", ".join(map(str,missing[:8]))
        raise RuntimeError(stage+": "+str(detail)[:280])
    return final

def _clip_export(root,project,out,notify=lambda stage:None):
    record=json.loads((project/"initial_mixamo.json").read_text(encoding="utf-8"))
    source=project/record["bvh_file"]
    if not source.resolve().is_relative_to(project) or not source.is_file() or out.exists():
        raise RuntimeError("ไม่พบผลท่าที่เตรียมพร้อม หรือชื่อปลายทางมีอยู่แล้ว")
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w",prefix="hub-clip-fbx-",suffix=".json",
                                    dir=project,delete=False,encoding="utf-8") as f:
        request=Path(f.name)
        json.dump([dict(project=str(project),kind="initial",source=str(source),target=str(out),
                        fbx_profile="generic",fbx_rest_pose="t",prepend_tpose=False)],f)
    try:
        notify("save_fbx")
        _clip_stage(root,"save_fbx",["--project",str(project),"--output",str(request)],240)
    finally:
        request.unlink(missing_ok=True)
    with out.open("rb") as fb:
        if not fb.read(23).startswith(b"Kaydara FBX Binary"):
            raise RuntimeError("ไฟล์ที่ส่งออกไม่ใช่ Binary FBX")
    return {"status":"complete","output":str(out),"project":str(project),
            "frames":int(record["frames"]),"fps":record["fps"],"bytes":out.stat().st_size,
            "model":"ExMR","static_camera":True}

def run_clip_fbx(video,destination,notify=lambda stage:None,root=RGB_ROOT):
    """Single subject with a static camera; no auto-import, setup or cloud calls."""
    from contextlib import ExitStack
    import time,uuid
    root=Path(root).resolve()
    src,out=validate_clip_fbx(video,destination,root)
    app_lock_path=root/"tools/session_lock.py"
    spec=importlib.util.spec_from_file_location("hub_rgb_session_lock",app_lock_path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    project=project_path(root,"studiohub-exmr-"+uuid.uuid4().hex[:14])
    worker_lock=root/"projects"/".story_pipeline_worker.lock"
    with ExitStack() as stack:
        stack.enter_context(mod.app_lock(root))
        if any((root/".setup"/f).exists() for f in ("git-sync.pending","git-runtime.pending")):
            raise RuntimeError("RGB MoCap ยังอยู่ในขั้นติดตั้ง/อัปเดต ไม่ได้เริ่มโมชั่น")
        try:
            fd=os.open(worker_lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL)
        except FileExistsError as exc:
            raise RuntimeError("มีงาน RGB MoCap อยู่แล้ว ไม่เริ่มซ้ำ") from exc
        stack.callback(worker_lock.unlink,missing_ok=True)
        with os.fdopen(fd,"w",encoding="utf-8") as state:
            json.dump({"pid":os.getpid(),"project":str(project),"stage":"studiohub_exmr"},state)
        deadline=time.monotonic()+1200
        for stage in CLIP_STAGES[:-1]:
            notify(stage)
            args=["--project",str(project),"--result","initial"]
            if stage=="prepare":args+=["--video",str(src),"--motion-tool","exmr","--start","0"]
            remaining=deadline-time.monotonic()
            if remaining<1:raise TimeoutError("หมดเวลารอการแปลงโมชั่น รักษาไฟล์งานที่เตรียมแล้วไว้")
            receipt=_clip_stage(root,stage,args,min(600,remaining))
            if stage=="prepare":
                prepared=Path(receipt.get("project","")).resolve()
                if not prepared.is_relative_to(project) or not (prepared/"input.mp4").is_file():
                    raise RuntimeError("RGB MoCap ไม่คืนโฟลเดอร์ ExMR ของคลิปที่เลือก")
                actual=json.loads((prepared/"project.json").read_text(encoding="utf-8"))
                if actual.get("pipeline",{}).get("model")!="exmr" or not actual.get("exmr_options",{}).get("static_camera"):
                    raise RuntimeError("โหมดโปรเจกต์ที่เตรียมไว้ไม่ใช่ ExMR กล้องนิ่ง")
                project=prepared
        return _clip_export(root,project,out,notify)

if __name__=="__main__":
    import argparse
    cli=argparse.ArgumentParser(description="Studio Hub: local static-camera one-actor clip to motion FBX (ExMR)")
    cli.add_argument("--clip",required=True);cli.add_argument("--fbx",required=True)
    cli.add_argument("--dry-run",action="store_true",help="Validate paths and installation only; no GPU or files")
    a=cli.parse_args()
    if a.dry_run:
        validate_clip_fbx(a.clip,a.fbx)
        print(json.dumps({"dry_run":True,"model":"ExMR","stages":CLIP_STAGES}))
    else:
        print(json.dumps(run_clip_fbx(a.clip,a.fbx,lambda stage:print(stage,flush=True)),ensure_ascii=False))

