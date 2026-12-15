r"""Run installed Angelo/Kimodo motion generation and CC retargeting, without a GUI.

  python scripts/angelo_motion.py "A slow seated nod" --seconds 6
  python scripts/angelo_motion.py --base-from c:\path\to\CC-rig.blend
  python scripts/angelo_motion.py --reuse c:\path\to\generated.npz --out c:\path\to\take

Leaves one motion-only .blend, .fbx and receipt in a new folder.
No iClone project, network service, or credentials are used; use the existing
iClone external-motion importer for the FBX until a native bridge is verified.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parent.parent
BASE = ROOT / "assets" / "angelo_motion" / "Sunee_CC_Base.blend"
OUT = ROOT / "deliverables" / "Angelo Motion"
ROLE_KEYS = {"Hips","Head","LeftFoot","RightFoot","LeftHand","RightHand","LeftUpperLeg","RightUpperLeg"}
CC_CORE = {"CC_Base_Hip","CC_Base_Pelvis"} | {
    f"CC_Base_{side}_{part}" for side in "LR" for part in ("Thigh","Calf","Upperarm","Forearm")
}
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PREFIX = "ANGELO_MOTION_JSON:"


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def clipstem(path):
    path = Path(path)
    return path.with_suffix("") if path.suffix.lower() in (".json", ".npz") else path


def pair(stem, extension):
    return Path(str(stem) + extension)


def locations():
    require(os.name == "nt", "This launcher is configured for the installed Windows Angelo.")
    local, roaming = Path(os.environ["LOCALAPPDATA"]), Path(os.environ["APPDATA"])
    exe = Path(os.environ.get("ANGELO_EXE", local / "Programs/Angelo/Angelo.exe")).resolve()
    motion = Path(os.environ.get("ANGELO_MOTION_ROOT", roaming / "Angelo/motion")).resolve()
    candidates = sorted(motion.glob("runtime/kimodo*/python/python.exe"), reverse=True)
    versions = sorted(exe.parent.glob("*/scripts/addons_core/angelo_agent/motion_worker/kimodo_worker.py"),
                      key=lambda p: tuple(map(int,p.parents[4].name.split("."))), reverse=True)
    require(exe.is_file() and bool(candidates) and bool(versions), "Installed Angelo/Kimodo runtime not found. No download started.")
    return exe, motion, candidates[0], versions[0]


def parse(args):
    p = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prompt", nargs="?", help="One motion description. Prefer a short English prompt, 400 characters max.")
    p.add_argument("--seconds",type=float,default=5.0)
    p.add_argument("--seed",type=int,default=19)
    p.add_argument("--steps",type=int,default=70)
    p.add_argument("--rig",type=Path,default=BASE,help="A .blend with one identifiable CC rig; no mesh is exported.")
    p.add_argument("--base-from",type=Path,help="One-time: make the permanent bone-only base from an existing Sunee .blend.")
    p.add_argument("--actor",help="Exact source armature name when the source has more than one CC rig.")
    p.add_argument("--constraints",type=Path,help="Optional existing Kimodo constraints JSON; no Python evaluated.")
    p.add_argument("--reuse",type=Path,help="Retarget a previously generated Angelo NPZ/JSON pair; no inference rerun.")
    p.add_argument("--out",type=Path,help="New empty output folder. Defaults to the project deliverables.")
    p.add_argument("--keep-root",action="store_true",help="Keep AI root travel; default locks horizontal root for seated/standing shots.")
    p.add_argument("--hand-mode",choices=("preserve","idle-relaxed"),default="preserve",help="Idle-relaxed only for clips explicitly free of hand contact; preserve purposeful finger action.")
    o=p.parse_args(args)
    if o.base_from:
        require(not (o.prompt or o.reuse or o.constraints), "--base-from is a separate setup operation.")
    else:
        require(bool(o.prompt) != bool(o.reuse), "Supply one prompt or --reuse, not both.")
        require(o.reuse is None or o.constraints is None, "--constraints only applies to generation.")
        if o.prompt is not None:
            require(1 <= len(o.prompt.strip()) <= 400, "Prompt must be 1–400 characters.")
            require(math.isfinite(o.seconds) and .5 <= o.seconds <= 10, "Seconds must be 0.5–10.")
        require(10 <= o.steps <= 150 and 0 <= o.seed <= 2**31-1, "Invalid steps or seed.")
    return o


def run_kimodo(prompt, seconds, seed, steps, constraints, exe, motion, worker, directory):
    env=os.environ | dict(HF_HUB_CACHE=str(motion/"models"),HF_HOME=str(motion),HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",LOCAL_CACHE="true",TEXT_ENCODER_DEVICE="cpu",
        TOKENIZERS_PARALLELISM="false",TQDM_DISABLE="1",PYTHONUTF8="1")
    payload={"op":"generate","id":"angelo-motion", "seed":seed,"steps":steps,
             "segments":[{"text":prompt,"seconds":seconds}],"constraints":constraints,"out":str(directory/"source_motion")}
    dump(directory/"request.json",payload)
    print("1/3  Angelo Kimodo: generating motion locally...",flush=True)
    r=subprocess.run([str(exe),"-I","-s",str(worker)],input=json.dumps(payload,ensure_ascii=False).encode("utf8"),
                     capture_output=True,env=env,timeout=360,creationflags=HIDDEN)
    (directory/"angelo.log").write_bytes(r.stderr)
    results=[]
    for line in r.stdout.decode("utf-8","replace").splitlines():
        try: obj=json.loads(line)
        except ValueError: continue
        if isinstance(obj,dict) and obj.get("op")=="generate" and obj.get("id")==payload["id"]:
            results.append(obj)
    require(r.returncode==0 and len(results)==1 and results[0].get("ok") is True,
            f"Angelo worker did not produce motion: {results[-1].get('detail','unknown error') if results else 'see angelo.log'}")
    return directory/"source_motion",results[0]


def call_angelo(exe, command, logfile):
    env=os.environ | {"PYTHONUTF8":"1","HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1"}
    r=subprocess.run([str(exe),"-b","--factory-startup","--python-exit-code","61","-P",str(SCRIPT),"--",command[0],
                      *(str(x) for x in command[1:])],capture_output=True,timeout=240,env=env,creationflags=HIDDEN)
    text=r.stdout.decode("utf-8","replace")
    logfile.write_text(text+"\n"+r.stderr.decode("utf-8","replace"),encoding="utf-8")
    if r.returncode!=0:
        raise RuntimeError(f"Angelo background pass failed ({r.returncode}); see {logfile}.")
    results=[json.loads(line[len(PREFIX):]) for line in text.splitlines() if line.startswith(PREFIX)]
    require(len(results)==1,"No unique verified Angelo background receipt.")
    return results[0]


def emit(obj):
    print(PREFIX+json.dumps(obj,ensure_ascii=True,allow_nan=False),flush=True)


def bones_only(bpy, source, actor):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(str(source),link=False) as (all_,new):
        require(actor is None or actor in all_.objects,"Exact base actor not found.")
        new.objects=[actor] if actor else list(all_.objects)
    candidates=[o for o in new.objects if o and o.type=="ARMATURE" and CC_CORE<=set(o.data.bones.keys())]
    require(len(candidates)==1,"Base file must identify exactly one Character Creator armature (or pass --actor).")
    rig=candidates[0]
    for ob in list(bpy.data.objects):
        if ob!=rig:bpy.data.objects.remove(ob,do_unlink=True)
    s=bpy.context.scene
    if rig not in s.objects[:]:s.collection.objects.link(rig)
    rig.animation_data_clear()
    rig.parent=None
    for b in rig.pose.bones:b.matrix_basis.identity()
    for a in list(bpy.data.actions):bpy.data.actions.remove(a)
    for sc in list(bpy.data.scenes):
        if sc!=s:bpy.data.scenes.remove(sc)
    bpy.context.view_layer.objects.active=rig;rig.select_set(True)
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    require(len(s.objects)==1 and not len(bpy.data.meshes) and not any(i.packed_file for i in bpy.data.images),
            "Unexpected mesh, scene object or packed image in reusable base.")
    return s,rig


def run_blender(args):
    import bpy
    import numpy as np
    from mathutils import Vector
    if args[0]=="__base__":
        source, dest=map(Path,args[1:3])
        _,rig=bones_only(bpy,source,args[3] or None)
        rig.name="Sunee - reusable CC motion rig"
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(dest),compress=True)
        emit({"bones":len(rig.data.bones),"size_bytes":dest.stat().st_size})
        return
    _, raw, rigfile, out, actor, keep=args[:6]
    hand_mode=args[6] if len(args)>6 else "preserve"
    stem, source, out=map(Path,(raw,rigfile,out))
    from angelo_agent import motion_clip,motion_plant,game_rig
    h=read(pair(stem,".json"))
    require(h.get("format")=="angelo-motion-clip" and "Kimodo" in h.get("source",""),"Input is not a verified Angelo/Kimodo motion.")
    arrays=np.load(pair(stem,".npz"),allow_pickle=False)
    checked=motion_clip.from_data(h,{n:arrays[n] for n in arrays.files})
    require(1 < checked.frames <= 300,"Generated source frame count outside the local worker contract.")
    s,rig=bones_only(bpy,source,actor or None)
    s.render.fps=60
    bpy.ops.object.mode_set(mode="EDIT")
    rig.data.edit_bones["CC_Base_Hip"].use_connect=False
    bpy.ops.object.mode_set(mode="OBJECT")
    collection=bpy.data.collections.new("AI motion source");s.collection.children.link(collection)
    src=motion_clip.build_source(checked,"Angelo AI motion source",collection,s,1)
    mapper=game_rig.map_roles
    def compatible(model):
        ids={n:i for i,n in enumerate(model.names)}
        if not CC_CORE<=ids.keys():return mapper(model)
        before=model.deform.copy()
        try:
            for n in CC_CORE:model.deform[ids[n]]=n!="CC_Base_Pelvis"
            return mapper(model)
        finally:model.deform[:]=before
    game_rig.map_roles=compatible
    try:
        role=game_rig.role_map(rig)[0]
        require(ROLE_KEYS<=set(role),"Base rig role mapping is incomplete.")
        # KEEP preserves source movement; IN_PLACE is validated below against stationary deltas.
        motion_plant.retarget_planted(src,rig,"KEEP",True)
    finally:game_rig.map_roles=mapper
    act=rig.animation_data.action
    require(act is not None,"Angelo retarget produced no action.")
    start=int(round(act.frame_range[0])); total=round(checked.frames*60/checked.fps)
    end=start+total-1;s.frame_start=start;s.frame_end=end
    hip=rig.pose.bones[role["Hips"]]
    if keep!="yes":
        # Retime/retarget only: strip horizontal world translation using existing channels,
        # not hand/body animation. Keep bobbing and the full generated pose.
        s.frame_set(start); origin=rig.matrix_world@hip.head
        locs=[]
        for f in range(start,end+1):
            s.frame_set(f); world=rig.matrix_world@hip.head
            delta_world=Vector((origin.x-world.x,origin.y-world.y,0))
            # Translate the rig object in world coordinates, preserving bone transforms.
            baseline=rig.matrix_world.translation.copy()
            locs.append((f,baseline+delta_world))
        for f,newpos in locs:
            rig.location=newpos;rig.keyframe_insert("location",frame=f,group="Angelo in-place root")
    import importlib.util
    def job_tool(name):
        spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+".py"))
        tool=importlib.util.module_from_spec(spec);spec.loader.exec_module(tool);return tool
    hand_finish={"status":"preserved_for_contact_or_authored_action"}
    if hand_mode=="idle-relaxed":
        try:
            hand_finish=job_tool("angelo_hand_finish").apply_idle_hands(bpy,s,rig,start,end,allow_flat=True)
            hand_finish["status"]="applied"
        except ValueError as exc:
            # Preflight refusals leave existing action intact instead of overwriting a grip.
            if str(exc) not in ("authored finger curves exist; leave them intact and review the contact mode",
                                "missing CC finger chains; do not guess a joint map",
                                "active NLA; preserve authored gestures and resolve the final layer before idle finish",
                                "shared rig action must be made single-user before a scoped edit"):
                raise
            hand_finish={"status":"needs_review","reason":str(exc)}
    anatomy=job_tool("angelo_anatomy_check").audit(bpy,s,first=start,last=end,use_strips=False)
    dump(out/"Anatomy report.json",dict(anatomy=anatomy,hand_finish=hand_finish))
    pts=["Hips","Head","LeftHand","RightHand","LeftFoot","RightFoot"]
    digits=[f"CC_Base_{side}_{digit}{i}" for side in ("L","R")
            for digit in ("Thumb","Index","Mid","Ring","Pinky")
            for i in (1,2,3) if f"CC_Base_{side}_{digit}{i}" in rig.pose.bones]
    point_bones=[role[k] for k in pts]+digits
    orient_bones=[role[k] for k in ("LeftHand","RightHand","LeftFoot","RightFoot")]
    def track():
        result=[];orient=[]
        for f in range(start,end+1):
            s.frame_set(f)
            result.append([(rig.matrix_world@rig.pose.bones[k].head)[:] for k in point_bones])
            orient.append([(rig.matrix_world@rig.pose.bones[k].matrix).to_quaternion().normalized()[:] for k in orient_bones])
        return np.array(result),np.array(orient)
    expected,expected_orient=track()
    require(np.isfinite(expected).all(),"Non-finite pose coordinate.")
    hip_span=np.linalg.norm(expected[:,0,:2]-expected[0,0,:2],axis=1).max()
    require(keep=="yes" or hip_span<.012, "In-place root validation failed.")
    bpy.data.objects.remove(src,do_unlink=True)
    for old in list(bpy.data.actions):
        if old!=act:bpy.data.actions.remove(old)
    bpy.ops.outliner.orphans_purge(do_local_ids=True,do_linked_ids=True,do_recursive=True)
    require(len(s.objects)==1 and not len(bpy.data.meshes),"Exports must contain only the target skeleton.")
    rig.show_in_front=True;rig.data.display_type="STICK";s.frame_set(start)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=="VIEW_3D":
                sp=area.spaces.active
                sp.region_3d.view_location=(*expected[0,0,:2],.7)
                sp.region_3d.view_distance=2.7
                sp.region_3d.view_rotation=Vector((2.4,4.6,-1.15)).to_track_quat("-Z","Y")
                sp.region_3d.view_perspective="ORTHO"
    s["motion_source"]=h.get("source","")
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"motion.blend"),compress=True)
    bpy.context.view_layer.objects.active=rig;rig.select_set(True)
    export=bpy.ops.export_scene.fbx(filepath=str(out/"motion.fbx"),use_selection=True,object_types={"ARMATURE"},
        add_leaf_bones=False,bake_anim=True,bake_anim_use_all_bones=True,bake_anim_use_nla_strips=False,
        bake_anim_use_all_actions=False,bake_anim_force_startend_keying=True,bake_anim_step=1,bake_anim_simplify_factor=0.)
    require("FINISHED" in export,"FBX export failed.")
    target_names=set(rig.data.bones.keys())
    bpy.ops.wm.read_factory_settings(use_empty=True);s=bpy.context.scene;s.render.fps=60
    require("FINISHED" in bpy.ops.import_scene.fbx(filepath=str(out/"motion.fbx"),use_anim=True),
            "FBX round-trip open failed.")
    rig,=[o for o in s.objects if o.type=="ARMATURE"]
    require(len(s.objects)==1 and set(rig.data.bones.keys())==target_names,"FBX skeleton changed.")
    f0,f1=map(round,rig.animation_data.action.frame_range)
    require(f1-f0+1==total,f"FBX frame count differs: {f1-f0+1} vs {total}.")
    worst=0.;orientation_error=0.
    for i in range(total):
        s.frame_set(f0+i)
        real=np.array([(rig.matrix_world@rig.pose.bones[k].head)[:] for k in point_bones])
        worst=max(worst,float(np.linalg.norm(real-expected[i],axis=1).max()))
        qq=np.array([(rig.matrix_world@rig.pose.bones[k].matrix).to_quaternion().normalized()[:] for k in orient_bones])
        cosine=np.clip(np.abs(np.sum(qq*expected_orient[i],axis=1)),0.,1.)
        orientation_error=max(orientation_error,float(np.degrees(2*np.arccos(cosine)).max()))
    require(orientation_error<3.,f"FBX changed hand/foot orientation by {orientation_error:.2f} degrees.")
    require(worst<.008,f"FBX round-trip changed pose landmarks by {worst:.4f} m.")
    emit({"native_ai_frames":checked.frames,"native_ai_fps":checked.fps,"frames":total,"fps":60,
          "duration_seconds":total/60,"armature_bones":len(target_names),
          "anatomy_status":anatomy["status"],"hand_finish":hand_finish,
          "pose_review":("needs_review" if anatomy["status"]!="no_flags" or hand_finish["status"]=="needs_review" else "geometry_checked"),"root_drift_m":float(hip_span),
          "roundtrip_max_joint_error_m":worst,"roundtrip_finger_joints":len(digits),
          "roundtrip_max_hand_foot_orientation_deg":orientation_error,
          "max_frame_joint_step_m":float(np.linalg.norm(np.diff(expected,axis=0),axis=2).max())})


def run_cli(argv):
    try:
        from scripts.workspace_angelo_activity import observe
    except ImportError:
        from workspace_angelo_activity import observe
    opts=parse(argv)
    exe,motion,python,worker=locations()
    if opts.base_from:
        require(opts.base_from.is_file(),"Source rig file missing.")
        require(not opts.rig.exists(),"Base already exists. Use it or choose a new --rig path.")
        opts.rig.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="angelo-base-") as temp:
            tmp=Path(temp)
            with observe(ROOT,"rig_prepare"):
                info=call_angelo(exe,["__base__",opts.base_from.resolve(),tmp/"base.blend",opts.actor or ""],tmp/"base.log")
            opts.rig.write_bytes((tmp/"base.blend").read_bytes())
        print(f"Reusable rig: {opts.rig.resolve()} ({info['bones']} bones)")
        return
    require(opts.rig.is_file(),f"Reusable rig missing: {opts.rig}. Run --base-from once.")
    constraints=read(opts.constraints) if opts.constraints else []
    if isinstance(constraints,dict): constraints=constraints.get("constraints")
    require(isinstance(constraints,list),"Constraints JSON must contain a list.")
    if opts.reuse:
        source=clipstem(opts.reuse.resolve())
        require(all(pair(source,x).is_file() for x in (".json",".npz")),"Existing source NPZ/JSON pair not found.")
        generation=None
    q=opts.out or OUT/dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    q=q.resolve()
    require(not q.exists() or (q.is_dir() and not any(q.iterdir())),"Output folder already contains files; use a new folder.")
    q.mkdir(parents=True,exist_ok=True)
    t=time.perf_counter()
    try:
        if not opts.reuse:
            with observe(ROOT,"kimodo_generate"):
                source,generation=run_kimodo(opts.prompt.strip(),opts.seconds,opts.seed,opts.steps,constraints,python,motion,worker,q)
        else:
            print("1/3  Reusing an existing verified AI take; no generation rerun.",flush=True)
            # Internal Angelo clip reader assumes no extra dot in the basename.
            internal=q/"source_motion"
            for ext in (".json",".npz"):pair(internal,ext).write_bytes(pair(source,ext).read_bytes())
            source=internal
        print("2/3  Angelo: retargeting to the reusable CC rig...",flush=True)
        with observe(ROOT,"retarget_export"):
            verified=call_angelo(exe,["__retarget__",source,opts.rig.resolve(),q,opts.actor or "",
                                     "yes" if opts.keep_root else "no",opts.hand_mode],q/"retarget.log")
        print("3/3  Motion-only export verified by reopening FBX...",flush=True)
        result={"status":"ready_to_import","source_type":"reused_ai" if opts.reuse else "generated_ai",
                "generation":generation,"qa":verified,"elapsed_seconds":round(time.perf_counter()-t,2),
                "fbx":str(q/"motion.fbx"),"blend":str(q/"motion.blend"),"base_rig_sha256":sha(opts.rig),
                "fbx_sha256":sha(q/"motion.fbx"),"anatomy_report":str(q/"Anatomy report.json"),
                "anatomy_status":verified.get("anatomy_status"),"pose_review":verified.get("pose_review"),
                "iclone":{"applied":False,"reason":"No unverified or unscoped FBX injection into an open iClone project."}}
        dump(q/"receipt.json",result)
        print(str(q/"motion.fbx"))
    except Exception as ex:
        dump(q/"receipt.json",{"status":"failed","reason":str(ex),"iclone":{"applied":False}})
        raise


if __name__=="__main__":
    if "--" in sys.argv and sys.argv[sys.argv.index("--")+1:][:1] in (["__retarget__"],["__base__"]):
        run_blender(sys.argv[sys.argv.index("--")+1:])
    else:
        try:run_cli(sys.argv[1:])
        except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as e:
            print(f"Angelo Motion: {e}",file=sys.stderr)
            sys.exit(2)
