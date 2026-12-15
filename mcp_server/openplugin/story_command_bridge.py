"""Bounded local Named Pipe RPC for the existing Story Pipeline panel.
No TCP listener, pickle, arbitrary Python execution, filesystem operations,
save/render approval or arbitrary operations. Typed scoped native key edits only.
"""
import builtins
import ctypes
import json
import math
import os
import time
import uuid
from pathlib import Path

VERSION=1
MAX_REQUEST=8192
MAX_RESPONSE=262144
OPS=("scene","actors","cameras","props","cuts","camera_lens","actor_rig","camera_keys","accupose_catalog","accupose_ui","pose_controls","key_spacing_guard")
PREFIX="iCloneStoryPipeline-"

def normalized(title):
    return str(title).strip().rstrip("*").strip()

def validate(request):
    if not isinstance(request,dict) or not {"version","id","scene","ops"}<=set(request) or set(request)-{"version","id","scene","ops","edits","dry_run"}:
        raise ValueError("Unexpected request fields")
    if type(request["version"]) is not int or request["version"]!=VERSION:
        raise ValueError("Protocol version mismatch")
    if not isinstance(request["id"],str) or len(request["id"])!=32 or any(c not in "0123456789abcdef" for c in request["id"]):
        raise ValueError("Invalid request id")
    title=request["scene"]
    if not isinstance(title,str) or not title.strip() or len(title)>512:
        raise ValueError("Expected exact live scene title")
    ops=request["ops"]
    if not isinstance(ops,list) or (not ops and not request.get("edits")) or len(ops)>len(OPS) or any(not isinstance(o,str) or o not in OPS for o in ops) or len(set(ops))!=len(ops):
        raise ValueError("Allowed distinct operations: "+", ".join(OPS))
    if "edits" in request:
        validate_edits(request["edits"],request.get("dry_run",True))
        request.setdefault("dry_run",True)
    elif "dry_run" in request:raise ValueError("dry_run requires edits")
    return request


def exact_fields(obj,required,optional=()):
    if not isinstance(obj,dict) or not set(required)<=set(obj) or set(obj)-set(required)-set(optional):
        raise ValueError("Unexpected/missing fields: "+str(sorted(required)))
    return obj

def scalar(value,lo,hi):
    if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:
        raise ValueError("Numeric value outside permitted range")
    return float(value)

def vector(value,n,lo,hi):
    if not isinstance(value,list) or len(value)!=n:raise ValueError("Invalid vector length")
    return [scalar(x,lo,hi) for x in value]

def name_value(value):
    if not isinstance(value,str) or not value.strip() or value!=value.strip() or len(value)>96 or any(ord(c)<32 for c in value):
        raise ValueError("Use exact nonempty object/bone name")
    return value

def frame_value(value):
    if type(value) is not int or not 0<=value<=1000000:raise ValueError("Invalid integer scene frame")
    return value

def bounds(value):
    if not isinstance(value,list) or len(value)!=2:raise ValueError("scope must be [first,last] inclusive")
    lo,hi=map(frame_value,value)
    if lo>hi:raise ValueError("Invalid frame scope")
    return lo,hi

def object_id(value):
    if not isinstance(value,str) or not value.isdigit() or not 1<=len(value)<=24:raise ValueError("Use exact live object_id string")
    return value


def accupose_catalog(root=None):
    """Enumerate installed preset names only; never load or parse proprietary pose files."""
    root=Path(root) if root is not None else Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Reallusion"/"iClone 8"/"Resource"/"ICMotion"/"RLDeepIK"/"Style"
    packs=[]
    if root.is_dir():
        for d in sorted(root.iterdir(),key=lambda x:x.name.casefold()):
            if not d.is_dir():continue
            folder=d/"Dikpreset"
            if not folder.is_dir():continue
            names=sorted([f.stem.strip() for f in folder.iterdir() if f.is_file() and f.suffix.lower()==".rldikpreset"],key=str.casefold)
            if names:packs.append({"pack":d.name,"presets":names,"count":len(names),"license":"core" if d.name=="Core" else "requires_entitlement_check"})
    return {"installed":bool(packs),"total":sum(x["count"] for x in packs),"packs":packs,
            "note":"Installed names do not prove INFINITY entitlement. Never load .rlDikPreset through RFileIO."}

def accu_dialog(W):
    rows=[w for w in W.QApplication.topLevelWidgets() if w.metaObject().className()=="IC::CAiPosingDialog" and w.objectName()==":/plugin/ICMotion/AiPosingDialog.ui"]
    if len(rows)>1:raise RuntimeError("Ambiguous AccuPOSE dialog")
    return rows[0] if rows else None

def accu_label(W,dlg,name):
    if dlg is None:return None
    rows=[w for w in dlg.findChildren(W.QLabel) if w.objectName()==name]
    return rows[0].text() if len(rows)==1 else None

def accu_action(W,window):
    rows=[]
    for a in window.findChildren(W.QAction):
        parent=a.parent()
        if isinstance(parent,W.QMenu) and parent.objectName()=="qtAiPosingMenu" and a.text().replace("&","").strip()=="AccuPOSE" and a.isEnabled():
            rows.append(a)
    if len(rows)!=1:raise RuntimeError("Verified native AccuPOSE menu action not uniquely available")
    return rows[0]

def accu_selection(api):
    return [{"name":o.GetName(),"object_id":str(o.GetID())} for o in api.RScene.GetSelectedObjects()]

def accupose_ui(api,widgets=None):
    if widgets is None:
        from PySide2 import QtWidgets as widgets
    dlg=accu_dialog(widgets)
    g=api.RGlobal
    edition=accu_label(widgets,dlg,"qtMemberStatusImageLabel")
    model=accu_label(widgets,dlg,"qtCurrentStyleApLabel")
    return {"panel_exists":dlg is not None,"visible":bool(dlg and dlg.isVisible()),
            "edition_label":edition,"current_model":model,"frame":g.GetFps().RoundFrameIndex(g.GetTime()),
            "selected":accu_selection(api),"automatic_apply_supported":False,
            "route":"native menu / Pose Presets / choose exact preset / Apply Pose",
            "note":"QML preset and Apply Pose controls not yet verified for automatic activation. Edition label may be stale when hidden."}

def validate_accupose_prepare(e):
    exact_fields(e,("op","actor","object_id","scope","frame","pack","preset","expected_frame","expected_selection"))
    name_value(e["actor"]);object_id(e["object_id"])
    lo,hi=bounds(e["scope"]);f=frame_value(e["frame"]);frame_value(e["expected_frame"])
    if not lo<=f<=hi:raise ValueError("AccuPOSE frame outside authorized scope")
    for k in ("pack","preset"):
        name_value(e[k])
        if any(c in e[k] for c in "/\\:") or e[k] in (".",".."):raise ValueError("Use installed catalog names, not paths")
    ids=e["expected_selection"]
    if not isinstance(ids,list) or len(ids)>8:raise ValueError("expected_selection must be a bounded list of live object IDs")
    for i in ids:object_id(i)
    if len(set(ids))!=len(ids):raise ValueError("Duplicate selection ID")

def accu_context(api,actor):
    g=api.RGlobal;fps=g.GetFps()
    sk=actor.GetSkeletonComponent()
    bones={b.GetName() for b in sk.GetSkinBones()}
    if not {"CC_Base_Head","CC_Base_L_Upperarm","CC_Base_R_Upperarm"}<=bones:
        raise RuntimeError("Standard compatible CC body rig not confirmed")
    return {"frame":fps.RoundFrameIndex(g.GetTime()),
            "selected":accu_selection(api),
            "clips":[clip_frames(api,fps,sk.GetClip(i)) for i in range(sk.GetClipCount())]}

def prepare_accupose(req,api,panel):
    """Prepare only: choose actual avatar/time and open the existing native dialog.
    Never click Apply Pose, invoke private solver methods, clear clips or load presets.
    """
    e=req["edits"][0];validate_accupose_prepare(e)
    title=panel.main_window.windowTitle()
    if normalized(title)!=normalized(req["scene"]):raise ValueError("Scene changed or does not match expected title")
    W=panel.QtWidgets;g=api.RGlobal;fps=g.GetFps();s=api.RScene
    actor=exact_object(s.GetAvatars(),e["actor"],e["object_id"])
    before=accu_context(api,actor)
    if before["frame"]!=e["expected_frame"] or sorted(x["object_id"] for x in before["selected"])!=sorted(e["expected_selection"]):
        raise ValueError("Live frame or selection changed; inspect again")
    if e["scope"][0]<fps.RoundFrameIndex(g.GetStartTime()) or e["scope"][1]>fps.RoundFrameIndex(g.GetEndTime()):
        raise ValueError("Scope outside current timeline")
    catalog=accupose_catalog()
    matches=[(p,n) for p in catalog["packs"] if p["pack"]==e["pack"] for n in p["presets"] if n==e["preset"]]
    if len(matches)!=1:raise ValueError("Preset name not uniquely installed in exact pack")
    dlg=accu_dialog(W);ui=accupose_ui(api,W)
    # Currently only the free, installed Core route is enabled. Do not assume
    # premium file presence, hidden UI labels or old licenses establish access.
    permitted=e["pack"]=="Core"
    selected=[x["object_id"] for x in before["selected"]]
    already=selected==[e["object_id"]] and before["frame"]==e["frame"]
    if dlg is not None and dlg.isVisible() and not already:
        raise RuntimeError("AccuPOSE already open in another selection/frame; finish or close that panel first")
    action=accu_action(W,panel.main_window) if not ui["visible"] else None
    plan={"op":"accupose_prepare","actor":e["actor"],"object_id":e["object_id"],"frame":e["frame"],"scope":e["scope"],
          "pack":e["pack"],"preset":e["preset"],"before":before,"ui":ui,"core_prepare_permitted":permitted,
          "automatic_apply_supported":False,"manual_next_step":"Select "+e["pack"]+" / "+e["preset"]+" in Pose Presets; inspect alignment and apply only to the authorized shot.",
          "warning":"Existing motion preserved by preparation; applying a preset may add/change Motion Layer and affect neighboring interpolation."}
    if req["dry_run"]:return {"status":"ok","dry_run":True,"plans":[plan],"applied":[],"pose_applied":False}
    if not permitted:raise RuntimeError("Non-Core preset requires separate live entitlement and route verification")
    if dlg is not None and dlg.isVisible() and not already:raise RuntimeError("Panel open with different context")
    started=False
    try:
        if not already:
            started=True
            s.ClearSelectObjects();s.SelectObject(actor);g.SetTime(fps.IndexedFrameTime(e["frame"]))
            W.QApplication.processEvents()
        if normalized(panel.main_window.windowTitle())!=normalized(title) or g.IsPlaying() or W.QApplication.activeModalWidget():
            raise RuntimeError("Scene busy or changed during preparation")
        now=accu_context(api,actor)
        if now["frame"]!=e["frame"] or [x["object_id"] for x in now["selected"]]!=[e["object_id"]] or now["clips"]!=before["clips"]:
            raise RuntimeError("Selection/frame/clip readback mismatch before opening panel")
        if action is not None:
            started=True
            # Resolve again after selection changed; do not use a stale QAction.
            accu_action(W,panel.main_window).trigger()
            W.QApplication.processEvents()
        dlg=accu_dialog(W)
        if dlg is None or not dlg.isVisible():
            raise RuntimeError("Native AccuPOSE panel not yet visibly confirmed")
        tabs=[b for b in dlg.findChildren(W.QAbstractButton) if b.objectName()=="qtBasicTabButton" and b.text()=="Pose Presets" and b.isEnabled() and b.isVisible()]
        if len(tabs)!=1:raise RuntimeError("Pose Presets tab not uniquely available")
        started=True
        tabs[0].click()
        W.QApplication.processEvents()
        after=accu_context(api,actor)
        if normalized(panel.main_window.windowTitle())!=normalized(title) or after["frame"]!=e["frame"] or [x["object_id"] for x in after["selected"]]!=[e["object_id"]] or after["clips"]!=before["clips"]:
            raise RuntimeError("Unexpected scene/selection/clip change; inspect before proceeding")
        return {"status":"ok","dry_run":False,"prepared":True,"pose_applied":False,"applied":[],
                "plan":plan,"after":after,"ui":accupose_ui(api,W),
                "note":"Native panel prepared only. Choose the verified preset manually and inspect resulting pose/adjacent keys. No automatic Apply Pose."}
    except Exception as err:
        return {"status":"partial" if started else "blocked","dry_run":False,"prepared":False,"pose_applied":False,
                "applied":[],"attempted":{"op":"accupose_prepare","actor":e["actor"],"frame":e["frame"]},
                "error":str(err)[:500],"retry":"Inspect actual scene, selection, time and native panel; never repeat blindly."}


# Stable aliases for standard CC body joints. All rotations are local layer axes.
POSE_JOINTS={"head":"CC_Base_Head","neck_1":"CC_Base_NeckTwist01","neck_2":"CC_Base_NeckTwist02",
             "spine_1":"CC_Base_Spine01","spine_2":"CC_Base_Spine02"}
for side,letter in (("left","L"),("right","R")):
    for alias,bone in (("clavicle","Clavicle"),("shoulder","Upperarm"),("elbow","Forearm"),("wrist","Hand"),
                       ("upperarm_twist_1","UpperarmTwist01"),("upperarm_twist_2","UpperarmTwist02"),
                       ("forearm_twist_1","ForearmTwist01"),("forearm_twist_2","ForearmTwist02")):
        POSE_JOINTS[side+"_"+alias]="CC_Base_"+letter+"_"+bone
    for alias,bone in (("thumb","Thumb"),("index","Index"),("middle","Mid"),("ring","Ring"),("pinky","Pinky")):
        for i in (1,2,3):
            POSE_JOINTS[side+"_"+alias+"_"+str(i)]="CC_Base_"+letter+"_"+bone+str(i)

def pose_joint(name):
    name_value(name)
    if name in POSE_JOINTS:return POSE_JOINTS[name]
    if name in POSE_JOINTS.values():return name
    raise ValueError("Unknown standard joint; read pose_controls")

def validate_pose_adjust(e,dry_run):
    exact_fields(e,("op","actor","object_id","clip_index","clip_frames","scope","keys"),("preserve_edges","plan_token"))
    name_value(e["actor"]);object_id(e["object_id"])
    if type(e["clip_index"]) is not int or not 0<=e["clip_index"]<=10000:raise ValueError("Invalid clip index")
    c0,c1=bounds(e["clip_frames"]);lo,hi=bounds(e["scope"])
    if not c0<=lo<=hi<c1:raise ValueError("Scope outside exact clip")
    edges=e.get("preserve_edges",True)
    if type(edges) is not bool:raise ValueError("preserve_edges must be boolean")
    token=e.get("plan_token")
    if token is not None and (not isinstance(token,str) or len(token)!=64 or any(c not in "0123456789abcdef" for c in token)):
        raise ValueError("Invalid plan_token")
    if not dry_run and token is None:raise ValueError("Dry-run and supply exact plan_token")
    keys=e["keys"]
    if not isinstance(keys,list) or not 1<=len(keys)<=48:raise ValueError("Supply 1-48 joint/frame rows")
    seen=set();channels=set();cost=0
    for k in keys:
        exact_fields(k,("frame","joint"),("delta_deg","rotation_deg"))
        f=frame_value(k["frame"]);bone=pose_joint(k["joint"])
        if (f,bone) in seen:raise ValueError("Duplicate joint/frame")
        seen.add((f,bone))
        if not lo<=f<=hi or (edges and not lo<f<hi):raise ValueError("Interior key required with edge preservation")
        if ("delta_deg" in k)==("rotation_deg" in k):raise ValueError("Specify delta_deg OR rotation_deg")
        axes=k.get("delta_deg",k.get("rotation_deg"))
        if not isinstance(axes,dict) or not axes or set(axes)-set("XYZ"):raise ValueError("Explicit X/Y/Z map required")
        for axis,v in axes.items():
            scalar(v,-180,180);channels.add((bone,axis));cost+=1
    return cost+(2*len(channels) if edges else 0)

def pose_controls(api):
    """Current evaluated joints, no seek. Coordinates are observations, not IK targets."""
    data=[]
    for a in api.RScene.GetAvatars():
        bones={}
        for b in a.GetSkeletonComponent().GetSkinBones():bones.setdefault(b.GetName(),[]).append(b)
        joints={}
        for alias,name in POSE_JOINTS.items():
            if len(bones.get(name,[]))!=1:continue
            row={"bone":name}
            try:
                pos,q=trans_values(bones[name][0].WorldTransform())
                if all(math.isfinite(v) for v in pos+q):row.update(world_cm=[round(v,4) for v in pos],world_rotation_xyzw=[round(v,6) for v in q])
            except Exception as err:row["read_error"]=str(err)[:100]
            joints[alias]=row
        data.append({"name":a.GetName(),"object_id":str(a.GetID()),"joints":joints})
    return {"frame":api.RGlobal.GetFps().RoundFrameIndex(api.RGlobal.GetTime()),"actors":data,
            "axes":"Local Motion Layer X/Y/Z, not anatomical axes; world coordinates are read-only.",
            "native_accupose_solver":False}

def pose_adjust_plan(req,e,api,title):
    import hashlib
    validate_pose_adjust(e,req["dry_run"])
    s,g=api.RScene,api.RGlobal;fps=g.GetFps();lo,hi=e["scope"]
    if lo<fps.RoundFrameIndex(g.GetStartTime()) or hi>fps.RoundFrameIndex(g.GetEndTime()):raise ValueError("Scope outside timeline")
    actor=exact_object(s.GetAvatars(),e["actor"],e["object_id"]);sk=actor.GetSkeletonComponent()
    if e["clip_index"]>=sk.GetClipCount():raise ValueError("Clip no longer exists")
    clip=sk.GetClip(e["clip_index"]);spans=[clip_frames(api,fps,sk.GetClip(i)) for i in range(sk.GetClipCount())]
    if spans[e["clip_index"]]!=e["clip_frames"]:raise ValueError("Clip range changed")
    if any(i!=e["clip_index"] and x<=hi and lo<y for i,(x,y) in enumerate(spans)):raise ValueError("Scope intersects another motion clip")
    bones={}
    for b in sk.GetSkinBones():bones.setdefault(b.GetName(),[]).append(b)
    channels={};rows=[];writes=[];checks=[];native_seen=set()
    def sample(bone,axis,f,value=None,relative=False,anchor=False):
        key=(bone,axis)
        if key not in channels:
            if len(bones.get(bone,[]))!=1:raise ValueError("Missing or ambiguous bone: "+bone)
            layer=clip.GetControl("Layer",bones[bone][0])
            if layer is None:raise RuntimeError("Motion Layer unavailable")
            ctrl=layer.GetDataBlock().GetControl("Rotation/Rotation"+axis)
            if ctrl is None:raise RuntimeError("Axis unavailable: "+bone+" "+axis)
            channels[key]=(ctrl,key_ticks(api,ctrl,limit=4096))
        ctrl,ticks=channels[key]
        tick=clip.SceneTimeToClipTime(fps.IndexedFrameTime(f));tv=tick.ToFloat()
        if not 0<=tv<=clip.GetClipLength().ToFloat():raise ValueError("Clip-local time outside clip")
        native=(bone,axis,round(tv,4))
        if native in native_seen:raise ValueError("Scene frames map to same native key")
        native_seen.add(native)
        old=float_value(ctrl,tick);before=math.degrees(old)
        after=before if anchor else before+value if relative else value
        if not math.isfinite(after) or abs(after)>180.00001:raise ValueError("Result angle outside [-180,180]")
        exists=any(abs(x-tv)<.5 for x in ticks);write=not(anchor and exists)
        rows.append({"frame":f,"bone":bone,"axis":axis,"before_deg":round(before,6),"after_deg":round(after,6),
                     "anchor":anchor,"key_exists":exists,"write":write,"clip_tick":float(tv)})
        check=(ctrl,tick,bone,axis,f,after,old);checks.append(check)
        if write:writes.append(check)
    for k in sorted(e["keys"],key=lambda k:(k["frame"],pose_joint(k["joint"]))):
        for axis,value in sorted(k.get("delta_deg",k.get("rotation_deg")).items()):
            sample(pose_joint(k["joint"]),axis,k["frame"],float(value),"delta_deg" in k)
    if e.get("preserve_edges",True):
        for bone,axis in sorted(channels):
            for f in (lo,hi):sample(bone,axis,f,anchor=True)
    if len(rows)>128:raise ValueError("Too many channel keys including anchors")
    identity={"scene":normalized(title),"edit":{k:v for k,v in e.items() if k!="plan_token"},"samples":rows,
              "channel_ticks":[[b,a,ticks] for (b,a),(_,ticks) in sorted(channels.items())],"spans":spans}
    token=hashlib.sha256(json.dumps(identity,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode("utf8")).hexdigest()
    if not req["dry_run"] and e.get("plan_token")!=token:raise ValueError("Pose baseline changed; dry-run again, never replay delta")
    return {"edit":e,"object":actor,"keys":sorted(writes,key=lambda x:(x[4],x[2],x[3])),
            "checks":checks,"samples":rows,"plan_token":token}

def validate_edits(edits,dry_run):
    if type(dry_run) is not bool:raise ValueError("dry_run must be boolean")
    if not isinstance(edits,list) or not 1<=len(edits)<=8:raise ValueError("Supply 1-8 edit operations")
    cost=0
    names=set()
    for e in edits:
        if not isinstance(e,dict):raise ValueError("Each edit must be an object")
        op=e.get("op")
        if op=="accupose_prepare":
            if len(edits)!=1:raise ValueError("AccuPOSE preparation must be a standalone command")
            validate_accupose_prepare(e)
            identity=("accupose_prepare",e["actor"])
        elif op in ("camera_create","camera_set_keys"):
            required=("op","camera","scope","keys") if op=="camera_create" else ("op","camera","object_id","scope","keys")
            exact_fields(e,required)
            name_value(e["camera"])
            if e["camera"] in ("Preview Camera","Switch"):raise ValueError("Cannot edit virtual camera")
            if op=="camera_set_keys":object_id(e["object_id"])
            identity=("camera",e["camera"])
            lo,hi=bounds(e["scope"]);seen=set()
            keys=e["keys"]
            if not isinstance(keys,list) or not 1<=len(keys)<=64:raise ValueError("Supply 1-64 camera keys")
            for k in keys:
                exact_fields(k,("frame",),("position_cm","look_at_cm","rotation_xyzw","focal_mm","linear"))
                f=frame_value(k["frame"])
                if f in seen or not lo<=f<=hi:raise ValueError("Duplicate or out-of-scope camera frame")
                seen.add(f)
                if not set(k)&{"position_cm","look_at_cm","rotation_xyzw","focal_mm"}:raise ValueError("Empty camera key")
                if "position_cm" in k:vector(k["position_cm"],3,-1000000,1000000)
                if "look_at_cm" in k:vector(k["look_at_cm"],3,-1000000,1000000)
                if "rotation_xyzw" in k:
                    q=vector(k["rotation_xyzw"],4,-1,1)
                    if "look_at_cm" in k or abs(sum(x*x for x in q)-1)>.002:raise ValueError("Use one normalized rotation or look_at")
                if "focal_mm" in k:scalar(k["focal_mm"],12,200)
                if "linear" in k and type(k["linear"]) is not bool:raise ValueError("linear must be boolean")
                if op=="camera_create" and not ("position_cm" in k and ("look_at_cm" in k or "rotation_xyzw" in k) and "focal_mm" in k):
                    raise ValueError("New camera keys need position, orientation and lens")
                cost+=1
        elif op=="pose_adjust_keys":
            cost+=validate_pose_adjust(e,dry_run)
            identity=("actor",e["actor"],e["clip_index"])
        elif op=="pose_set_keys":
            exact_fields(e,("op","actor","object_id","clip_index","clip_frames","scope","keys"))
            name_value(e["actor"]);object_id(e["object_id"])
            if type(e["clip_index"]) is not int or not 0<=e["clip_index"]<=10000:raise ValueError("Invalid clip_index")
            c0,c1=bounds(e["clip_frames"]);lo,hi=bounds(e["scope"])
            if not c0<=lo<=hi<c1:raise ValueError("Pose scope must lie inside the exact existing clip (end exclusive)")
            identity=("actor",e["actor"],e["clip_index"])
            keys=e["keys"];seen=set()
            if not isinstance(keys,list) or not 1<=len(keys)<=48:raise ValueError("Supply 1-48 pose keys")
            for k in keys:
                exact_fields(k,("frame","bone","rotation_deg"))
                f=frame_value(k["frame"]);bone=name_value(k["bone"])
                if (f,bone) in seen or not lo<=f<=hi:raise ValueError("Duplicate or out-of-scope bone key")
                seen.add((f,bone))
                axes=k["rotation_deg"]
                if not isinstance(axes,dict) or not axes or set(axes)-set("XYZ"):raise ValueError("rotation_deg needs explicit X/Y/Z axes")
                for a,v in axes.items():scalar(v,-180,180)
                cost+=len(axes)
        else:raise ValueError("Allowed edits: camera_create, camera_set_keys, pose_set_keys, pose_adjust_keys, accupose_prepare")
        if identity in names:raise ValueError("Combine keys for each camera or actor/clip in one edit")
        names.add(identity)
    if cost>128:raise ValueError("Batch exceeds 128 key operations")
    validate_edit_spacing(edits,2)

def clip_frames(api,fps,clip):
    return [fps.RoundFrameIndex(clip.ClipTimeToSceneTime(api.RTime.FromValue(0))),
            fps.RoundFrameIndex(clip.ClipTimeToSceneTime(clip.GetClipLength()))]

def key_ticks(api,ctrl,limit=20000):
    n=ctrl.GetKeyCount()
    if n>limit:raise RuntimeError("Key count exceeds bounded inspection")
    out=[]
    for i in range(n):
        t=api.RTime()
        ctrl.GetKeyTimeAt(i,t)
        out.append(float(t.ToFloat()))
    return out

def has_tick(api,ctrl,t):
    return any(abs(x-t.ToFloat())<.5 for x in key_ticks(api,ctrl))

def exact_object(objects,name,id_):
    matches=[o for o in objects if o.GetName()==name and str(o.GetID())==id_]
    if len(matches)!=1 or sum(o.GetName()==name for o in objects)!=1:
        raise ValueError("Object identity/name is missing, changed or ambiguous: "+name)
    return matches[0]

def camera_template():
    return Path(os.environ.get("PUBLIC",r"C:\Users\Public"))/"Documents"/"Reallusion"/"Reallusion Templates"/"Stage"/"Camera"/"IC Camera"/"Long Shot"/"Long Shot01.iCam"

def qmul(a,b):
    x,y,z,w=a;X,Y,Z,W=b
    return [w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W,w*W-x*X-y*Y-z*Z]

def look_rotation(pos,target):
    dx,dy,dz=(target[i]-pos[i] for i in range(3))
    if dx*dx+dy*dy+dz*dz<.0001:raise ValueError("Camera position equals target")
    yaw=math.atan2(-dx,dy);pitch=math.atan2(dz,math.hypot(dx,dy))
    return qmul([0,0,math.sin(yaw/2),math.cos(yaw/2)],qmul([math.sin(pitch/2),0,0,math.cos(pitch/2)],[math.sqrt(.5),0,0,math.sqrt(.5)]))

def trans_values(tr):
    return [float(getattr(tr.T(),x)) for x in "xyz"],[float(getattr(tr.R(),x)) for x in "xyzw"]

def float_value(ctrl,t):
    result=ctrl.GetValue(t,0.0)
    value=float(result[1])
    if not math.isfinite(value):raise RuntimeError("Nonfinite pose control readback")
    return value


class KeyframeSpacingError(ValueError):
    pass

KEY_GAP_SECONDS=0.10
CAMERA_TRANSFORM_FIELDS=frozenset(("position_cm","look_at_cm","rotation_xyzw"))

def minimum_key_frames(fps):
    # Native iClone clock is 6000 ticks/sec. The board uses scene frames,
    # never raw clip ticks, so retimed clips get the same time threshold.
    return max(2,math.ceil(6000.0*KEY_GAP_SECONDS/fps.TickPerFrame()-1e-9))

def guard_key_spacing(label, planned, minimum, existing=()):
    """Reject only pairs touched by this request. Never delete or move keys."""
    proposed=set(planned)
    if not proposed:return
    ordered=sorted(proposed|set(existing))
    for a,b in zip(ordered,ordered[1:]):
        if b-a<minimum and (a in proposed or b in proposed):
            raise KeyframeSpacingError(f"KEYFRAME_SPACING: {label}, frames {a} and {b} "
                             f"are {b-a} frames apart; minimum {minimum}. "
                             "Edit the intended key or widen the transition; no keys written.")

def validate_edit_spacing(edits,minimum):
    """Client-side guard works before any exchange, including on older panels."""
    for e in edits:
        op=e["op"]; channels={}
        if op in ("camera_create","camera_set_keys"):
            for k in e["keys"]:
                if CAMERA_TRANSFORM_FIELDS.intersection(k):
                    channels.setdefault("Transform",[]).append(k["frame"])
                if "focal_mm" in k:
                    channels.setdefault("Focal Length",[]).append(k["frame"])
        elif op in ("pose_set_keys","pose_adjust_keys"):
            for k in e["keys"]:
                bone=k["bone"] if op=="pose_set_keys" else pose_joint(k["joint"])
                channels.setdefault(f"{bone}/Rotation",[]).append(k["frame"])
        for label,frames in channels.items():
            guard_key_spacing(f'{e.get("camera",e.get("actor"))}/{label}',frames,minimum)

def guard_existing_pose_keys(api,fps,clip,e,keys):
    # Read old neighbors, including outside the edit scope; never touch other clips.
    groups={}
    for ctrl,tick,bone,axis,frame,*_ in keys:
        channel=groups.setdefault((bone,axis),[ctrl,[],set()])
        if tick.ToFloat() in channel[2]:
            raise KeyframeSpacingError(f"KEYFRAME_SPACING: {e['actor']}/{bone}/{axis} "
                             f"multiple scene frames map to the same native key at {frame}")
        channel[1].append(frame)
        channel[2].add(tick.ToFloat())
    for (bone,axis),(ctrl,frames,written_ticks) in groups.items():
        ticks=key_ticks(api,ctrl,limit=4096)
        old=[fps.RoundFrameIndex(clip.ClipTimeToSceneTime(api.RTime.FromValue(round(t))))
             for t in ticks if not any(abs(t-written)<0.5 for written in written_ticks)]
        guard_key_spacing(f"{e['actor']}/{bone}/Rotation{axis}",frames,minimum_key_frames(fps),old)

def plan_edits(req,api,title):
    validate(req)
    if normalized(title)!=normalized(req["scene"]):raise ValueError("Scene changed or does not match expected title")
    scene,g=api.RScene,api.RGlobal;fps=g.GetFps()
    last=fps.RoundFrameIndex(g.GetEndTime());plans=[]
    minimum=minimum_key_frames(fps)
    validate_edit_spacing(req.get("edits",[]),minimum)
    for e in req.get("edits",[]):
        op=e["op"];lo,hi=e["scope"]
        if hi>last:raise ValueError("Scope exceeds current project end frame")
        plan={"edit":e,"keys":[]}
        if op=="camera_create":
            if any(c.GetName()==e["camera"] for c in scene.GetCameras()):raise ValueError("Camera name already exists")
            if not camera_template().is_file():raise RuntimeError("Installed iClone camera template unavailable")
            for k in e["keys"]:
                if "look_at_cm" in k:look_rotation(k["position_cm"],k["look_at_cm"])
            plan["keys"]=e["keys"]
        elif op=="camera_set_keys":
            c=exact_object(scene.GetCameras(),e["camera"],e["object_id"])
            ctrl=c.GetControl("Transform")
            if ctrl is None:raise RuntimeError("Camera transform control missing")
            plan["object"]=c;plan["control"]=ctrl
            pending=[k["frame"] for k in e["keys"] if CAMERA_TRANSFORM_FIELDS.intersection(k)]
            if pending:
                previous=[fps.RoundFrameIndex(api.RTime.FromValue(round(t))) for t in key_ticks(api,ctrl)]
                guard_key_spacing(f"{e['camera']}/Transform",pending,minimum,previous)
            for k in e["keys"]:
                t=fps.IndexedFrameTime(k["frame"]);tr=api.RTransform();ctrl.GetValue(t,tr)
                pos,q=trans_values(tr)
                if "look_at_cm" in k:look_rotation(k.get("position_cm",pos),k["look_at_cm"])
                plan["keys"].append((k,t))
        elif op=="pose_adjust_keys":
            plan=pose_adjust_plan(req,e,api,title)
            clip=plan["object"].GetSkeletonComponent().GetClip(e["clip_index"])
            guard_existing_pose_keys(api,fps,clip,e,plan["keys"])
            plans.append(plan)
            continue
        else:
            a=exact_object(scene.GetAvatars(),e["actor"],e["object_id"])
            sk=a.GetSkeletonComponent()
            if e["clip_index"]>=sk.GetClipCount():raise ValueError("Clip no longer exists")
            clip=sk.GetClip(e["clip_index"])
            if clip_frames(api,fps,clip)!=e["clip_frames"]:raise ValueError("Clip range changed")
            bones={}
            for b in sk.GetSkinBones():bones.setdefault(b.GetName(),[]).append(b)
            spans=[clip_frames(api,fps,sk.GetClip(i)) for i in range(sk.GetClipCount())]
            plan["object"]=a
            for k in e["keys"]:
                f=k["frame"]
                if sum(x<=f<y for x,y in spans)!=1:raise ValueError("Pose frame overlaps multiple clips or is outside clip")
                if len(bones.get(k["bone"],[]))!=1:raise ValueError("Bone missing or ambiguous: "+k["bone"])
                layer=clip.GetControl("Layer",bones[k["bone"]][0])
                if layer is None:raise RuntimeError("Motion Layer unavailable")
                db=layer.GetDataBlock()
                tick=clip.SceneTimeToClipTime(fps.IndexedFrameTime(f))
                if not 0<=tick.ToFloat()<=clip.GetClipLength().ToFloat():raise ValueError("Clip-local time outside clip")
                for axis,deg in k["rotation_deg"].items():
                    ctrl=db.GetControl("Rotation/Rotation"+axis)
                    if ctrl is None:raise RuntimeError("Bone axis control unavailable")
                    previous=float_value(ctrl,tick)
                    plan["keys"].append((ctrl,tick,k["bone"],axis,f,float(deg),previous))
            guard_existing_pose_keys(api,fps,clip,e,plan["keys"])
        plans.append(plan)
    return plans

def plan_summary(plan):
    e=plan["edit"];r={"op":e["op"],"target":e.get("camera",e.get("actor")),"scope":e["scope"],"key_operations":len(plan["keys"])}
    if e["op"]=="pose_adjust_keys":
        r.update(clip_index=e["clip_index"],clip_frames=e["clip_frames"],samples=plan["samples"],plan_token=plan["plan_token"],preserve_edges=e.get("preserve_edges",True))
    if e["op"]=="pose_set_keys":
        r["clip_index"]=e["clip_index"];r["clip_frames"]=e["clip_frames"]
        r["before"]=[{"bone":b,"axis":a,"frame":f,"degrees":round(math.degrees(v),4)} for _,_,b,a,f,_,v in plan["keys"]]
    return r

def set_camera_keys(api,cam,keys,fps):
    ctrl=cam.GetControl("Transform");out=[]
    if ctrl is None:raise RuntimeError("Camera transform control unavailable")
    for k in sorted(keys,key=lambda x:x["frame"]):
        f=k["frame"];t=fps.IndexedFrameTime(f)
        tr=api.RTransform();ctrl.GetValue(t,tr)
        pos,q=trans_values(tr)
        before={"position_cm":pos,"rotation_xyzw":q,"focal_mm":float(cam.GetFocalLength(t))}
        change=bool(set(k)&{"position_cm","look_at_cm","rotation_xyzw"})
        if change:
            pos=k.get("position_cm",pos)
            q=look_rotation(pos,k["look_at_cm"]) if "look_at_cm" in k else k.get("rotation_xyzw",q)
            tr.T().x,tr.T().y,tr.T().z=pos
            tr.R().x,tr.R().y,tr.R().z,tr.R().w=q
            ctrl.SetValue(t,tr)
            if k.get("linear") is True:ctrl.SetKeyTransition(t,api.ETransitionType_Linear,0.0)
        if "focal_mm" in k:cam.SetFocalLength(t,float(k["focal_mm"]))
        tr2=api.RTransform();ctrl.GetValue(t,tr2);p2,q2=trans_values(tr2)
        if change and (not has_tick(api,ctrl,t) or math.dist(pos,p2)>.05 or abs(sum(x*y for x,y in zip(q,q2)))<.999):
            raise RuntimeError("Camera transform key readback mismatch at "+str(f))
        focal=float(cam.GetFocalLength(t))
        if "focal_mm" in k and abs(focal-k["focal_mm"])>.1:raise RuntimeError("Camera lens readback mismatch at "+str(f))
        out.append({"frame":f,"position_cm":p2,"rotation_xyzw":q2,"focal_mm":focal,"before":before})
    return out

def apply_edits(req,api,panel):
    """Preflight entire typed batch before changing anything. Report partial writes honestly."""
    validate(req)
    if req.get("edits") and req["edits"][0]["op"]=="accupose_prepare":
        return prepare_accupose(req,api,panel)
    title=panel.main_window.windowTitle()
    if not req["dry_run"] and any(e["op"]=="pose_adjust_keys" for e in req.get("edits",[])):
        dlg=accu_dialog(panel.QtWidgets)
        if dlg is not None and dlg.isVisible():raise RuntimeError("Finish/close AccuPOSE panel before Motion Layer edits")
    plans=plan_edits(req,api,title)
    if req["dry_run"]:
        return {"status":"ok","dry_run":True,"plans":[plan_summary(x) for x in plans],"applied":[]}
    scene,g=api.RScene,api.RGlobal;fps=g.GetFps()
    old_time=g.GetTime();old_cam=scene.GetCurrentCamera()
    old_cuts=[(str(c.GetID()),int(f)) for c,f in scene.GetSwitchCameraFrameIndexs(fps)]
    applied=[];started=None
    try:
        for plan in plans:
            if normalized(panel.main_window.windowTitle())!=normalized(title):raise RuntimeError("Scene changed during edit batch")
            e=plan["edit"];op=e["op"];started=plan_summary(plan)
            if op=="camera_create":
                before={str(c.GetID()) for c in scene.GetCameras()}
                api.RFileIO.LoadFile(str(camera_template()))
                panel.QtWidgets.QApplication.processEvents()
                new=[c for c in scene.GetCameras() if str(c.GetID()) not in before]
                if len(new)!=1:raise RuntimeError("Camera creation not uniquely confirmed; inspect scene")
                cam=new[0];started["created_object_id"]=str(cam.GetID())
                cam.SetName(e["camera"])
                if cam.GetName()!=e["camera"]:raise RuntimeError("New camera name mismatch")
                api.RGlobal.RemoveAllAnimations(cam)
                result=set_camera_keys(api,cam,e["keys"],fps)
                applied.append(dict(started,object_id=str(cam.GetID()),keys=result))
            elif op=="camera_set_keys":
                cam=exact_object(scene.GetCameras(),e["camera"],e["object_id"])
                result=set_camera_keys(api,cam,e["keys"],fps)
                applied.append(dict(started,object_id=e["object_id"],keys=result))
            else:
                a=exact_object(scene.GetAvatars(),e["actor"],e["object_id"])
                rows=[]
                for ctrl,t,bone,axis,f,deg,old in plan["keys"]:
                    ctrl.SetValue(t,math.radians(deg))
                    value=float_value(ctrl,t)
                    if not has_tick(api,ctrl,t) or abs(math.degrees(value)-deg)>.05:
                        raise RuntimeError("Pose key readback mismatch: "+bone+" "+axis+" "+str(f))
                    rows.append({"frame":f,"bone":bone,"axis":axis,"degrees":round(math.degrees(value),4)})
                a.Update()
                for ctrl,t,bone,axis,f,deg,old in plan.get("checks",[]):
                    if not has_tick(api,ctrl,t) or abs(math.degrees(float_value(ctrl,t))-deg)>.05:
                        raise RuntimeError("Final layer/anchor readback mismatch: "+bone+" "+axis+" "+str(f))
                applied.append(dict(started,object_id=e["object_id"],keys=rows))
            started=None
        if old_cuts!=[(str(c.GetID()),int(f)) for c,f in scene.GetSwitchCameraFrameIndexs(fps)]:
            raise RuntimeError("Switch cuts changed unexpectedly")
        result={"status":"ok","dry_run":False,"applied":applied,"neighbor_review_required":True,
                "note":"Native key readback only; verify affected shot, adjacent interpolation, acting and framing. Not QA approval."}
    except Exception as err:
        result={"status":"partial" if applied or started else "blocked","dry_run":False,"applied":applied,"attempted":started,
                "error":str(err)[:500],"retry":"Inspect actual scene and affected keys before retrying; no automatic rollback or repeat."}
    try:
        if normalized(panel.main_window.windowTitle())!=normalized(title):
            raise RuntimeError("Scene changed; do not restore old scene handles")
        active=scene.GetCurrentCamera()
        if old_cam is not None and (active is None or str(active.GetID())!=str(old_cam.GetID())):
            scene.SetCurrentCamera(old_cam)
        if abs(g.GetTime().ToFloat()-old_time.ToFloat())>.1:g.SetTime(old_time)
        if applied or started:g.ForceViewportUpdate()
    except Exception as err:
        result["status"]="partial" if applied or started else "blocked"
        result["restore_error"]=str(err)[:500]
    return result

def inspect_scene(request,api,title):
    validate(request)
    if normalized(title)!=normalized(request["scene"]):
        raise ValueError("Scene changed or does not match expected title")
    s,g=api.RScene,api.RGlobal
    fps=g.GetFps();now=g.GetTime()
    data={}
    for op in request["ops"]:
        if op=="scene":
            cam=s.GetCurrentCamera()
            data[op]={"title":title,"frame":fps.RoundFrameIndex(now),
                      "start":fps.RoundFrameIndex(g.GetStartTime()),
                      "end":fps.RoundFrameIndex(g.GetEndTime()),
                      "active_camera":cam.GetName() if cam is not None else None}
        elif op=="actors":data[op]=[a.GetName() for a in s.GetAvatars()]
        elif op=="cameras":data[op]=[a.GetName() for a in s.GetCameras()]
        elif op=="props":data[op]=[a.GetName() for a in s.GetProps()]
        elif op=="cuts":data[op]=[[c.GetName(),int(f)] for c,f in s.GetSwitchCameraFrameIndexs(fps)]
        elif op=="camera_lens":
            data[op]=[{"name":c.GetName(),"mm":float(c.GetFocalLength(now))} for c in s.GetCameras()]
        elif op=="actor_rig":
            data[op]=[]
            for a in s.GetAvatars():
                sk=a.GetSkeletonComponent()
                data[op].append({"name":a.GetName(),"object_id":str(a.GetID()),"bones":[b.GetName() for b in sk.GetSkinBones()],
                    "clips":[{"index":i,"frames":clip_frames(api,fps,sk.GetClip(i))} for i in range(sk.GetClipCount())]})
        elif op=="pose_controls":
            data[op]=pose_controls(api)
        elif op=="key_spacing_guard":
            data[op]={"seconds":KEY_GAP_SECONDS,"minimum_frames":minimum_key_frames(fps),
                      "existing_neighbors":["camera_transform","motion_layer"]}
        elif op=="accupose_catalog":
            data[op]=accupose_catalog()
        elif op=="accupose_ui":
            data[op]=accupose_ui(api)
        elif op=="camera_keys":
            data[op]=[]
            for c in s.GetCameras():
                ctrl=c.GetControl("Transform")
                ticks=key_ticks(api,ctrl)
                data[op].append({"name":c.GetName(),"object_id":str(c.GetID()),"key_count":len(ticks),
                    "transform_frames":[fps.RoundFrameIndex(api.RTime.FromValue(int(t))) for t in ticks[:512]],"truncated":len(ticks)>512})
    return data

def local_session_peer(handle,client=True,expected_pid=None):
    """Fail closed unless Windows reports a process in the same local session."""
    from ctypes import wintypes as W
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    query=k.GetNamedPipeClientProcessId if client else k.GetNamedPipeServerProcessId
    query.argtypes=[W.HANDLE,ctypes.POINTER(W.ULONG)];query.restype=W.BOOL
    pid=W.ULONG()
    if not query(W.HANDLE(int(handle)),ctypes.byref(pid)) or not pid.value:
        return False
    if expected_pid is not None and pid.value!=expected_pid:return False
    fn=k.ProcessIdToSessionId
    fn.argtypes=[W.DWORD,ctypes.POINTER(W.DWORD)];fn.restype=W.BOOL
    a,b=W.DWORD(),W.DWORD()
    return bool(fn(os.getpid(),ctypes.byref(a)) and fn(pid.value,ctypes.byref(b)) and a.value==b.value)

class NativeBridge:
    key_spacing_guard_seconds=KEY_GAP_SECONDS
    def __init__(self,panel):
        from PySide2 import QtNetwork,QtCore
        self.panel=panel;self.qt=QtCore;self.clients={}
        self.server=QtNetwork.QLocalServer(panel.dock)
        self.server.setSocketOptions(QtNetwork.QLocalServer.UserAccessOption)
        self.server.setMaxPendingConnections(4)
        self.server.newConnection.connect(self.accept)
        self.name=PREFIX+str(os.getpid())
        if not self.server.listen(self.name):
            self.server.deleteLater()
            raise RuntimeError("Named Pipe unavailable: "+self.server.errorString())
    def close(self):
        self.server.close()
        for sock in list(self.clients):
            sock.abort()
        self.clients.clear()
        self.server.deleteLater()
    def accept(self):
        while self.server.hasPendingConnections():
            sock=self.server.nextPendingConnection()
            if sock is None:return
            try:
                allowed=len(self.clients)<4 and local_session_peer(sock.socketDescriptor())
            except Exception:allowed=False
            if not allowed:
                sock.abort();sock.deleteLater();continue
            self.clients[sock]=bytearray()
            sock.setReadBufferSize(MAX_REQUEST+1)
            sock.disconnected.connect(lambda s=sock:self.drop(s))
            sock.readyRead.connect(lambda s=sock:self.receive(s))
            self.qt.QTimer.singleShot(2500,lambda s=sock:self.expire(s))
            if sock.bytesAvailable():self.receive(sock)
    def drop(self,sock):
        self.clients.pop(sock,None)
        sock.deleteLater()
    def expire(self,sock):
        if sock in self.clients:
            sock.abort()
    def receive(self,sock):
        if sock not in self.clients:return
        buf=self.clients[sock]
        buf.extend(bytes(sock.readAll()))
        if len(buf)>MAX_REQUEST:
            sock.abort();return
        if b"\n" not in buf:return
        start=time.perf_counter()
        req=None
        response=None
        try:
            line,rest=bytes(buf).split(b"\n",1)
            if rest:raise ValueError("One request per connection")
            req=validate(json.loads(line.decode("utf-8")))
            import RLPy
            p=self.panel
            p._quick_busy()
            if getattr(builtins,"_ic8_job_running",False):
                raise RuntimeError("Watcher is executing")
            run=Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio"/"snapgen_data"/"ic8_jobs"/"run"
            if any(run.glob("*.py")):raise RuntimeError("Watcher command pending")
            app=p.QtWidgets.QApplication.instance()
            for w in app.topLevelWidgets():
                if w.isVisible() and (isinstance(w,p.QtWidgets.QProgressDialog) or "progressdlg" in w.metaObject().className().lower()):
                    raise RuntimeError("Native operation in progress")
            p._quick_running=True;builtins._ic8_job_running=True
            try:
                before=p.main_window.windowTitle()
                if req.get("edits"):
                    response=apply_edits(req,RLPy,p)
                    if response["status"]=="ok" and req["ops"]:
                        response["data"]=inspect_scene(req,RLPy,p.main_window.windowTitle())
                else:
                    data=inspect_scene(req,RLPy,before)
                    if before!=p.main_window.windowTitle():raise RuntimeError("Scene changed during inspection")
                    response={"status":"ok","data":data}
            finally:
                p._quick_running=False;builtins._ic8_job_running=False
        except Exception as err:
            if isinstance(response,dict) and (response.get("applied") or response.get("prepared") or response.get("attempted")) and not response.get("dry_run"):
                response.update(status="partial",readback_error=str(err)[:500],
                                retry="Edits already applied; inspect actual scene, do not repeat.")
            else:
                response={"status":"blocked","error":str(err)[:500]}
        response["version"]=VERSION
        response["id"]=req["id"] if req else None
        response["native_ms"]=round((time.perf_counter()-start)*1000,3)
        body=(json.dumps(response,ensure_ascii=False,separators=(",",":"))+"\n").encode("utf8")
        if len(body)>MAX_RESPONSE:
            response.pop("data",None)
            response.update(status="partial" if response.get("applied") or response.get("attempted") or response.get("prepared") else "blocked",
                            error="Optional response exceeds limit; inspect actual state, never retry edits blindly.")
            body=(json.dumps(response,ensure_ascii=False,separators=(",",":"))+"\n").encode("utf8")
            if len(body)>MAX_RESPONSE:
                body=(json.dumps({"version":VERSION,"id":response["id"],"status":"unresolved" if response.get("applied") or response.get("attempted") or response.get("prepared") else "blocked","error":"Response exceeds limit; inspect state before any retry"})+"\n").encode("utf8")
        sock.write(body);sock.flush();sock.disconnectFromServer()

def watcher_pid():
    path=Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio"/"snapgen_data"/"ic8_jobs"/"run"/"watcher.alive"
    marker=path.read_text(encoding="utf8").strip()
    if not marker.startswith("guard-v2:") or not marker[9:].isdigit():raise RuntimeError("Existing watcher identity unavailable")
    pid=int(marker[9:])
    if pid<=0:raise RuntimeError("Invalid watcher identity")
    return pid

def exchange(expected_scene,ops,timeout_ms=3000,edits=None,dry_run=True):
    """Same-user local Windows client, bounded I/O; never retry a submitted request."""
    import _winapi as w
    if type(timeout_ms) is not int or not 100<=timeout_ms<=10000:raise ValueError("timeout_ms must be 100–10000")
    req={"version":VERSION,"id":uuid.uuid4().hex,"scene":expected_scene,"ops":ops}
    if edits is not None:req.update(edits=edits,dry_run=dry_run)
    req=validate(req)
    msg=(json.dumps(req,ensure_ascii=False,separators=(",",":"))+"\n").encode("utf8")
    if len(msg)>MAX_REQUEST:raise ValueError("Request exceeds limit")
    pid=watcher_pid();name=r"\\.\pipe"+"\\"+PREFIX+str(pid)
    start=time.perf_counter();deadline=start+timeout_ms/1000;h=None;sent=False
    def remaining():return max(0,int((deadline-time.perf_counter())*1000))
    def finish(ov,err):
        try:
            if err==w.ERROR_IO_PENDING:
                if w.WaitForSingleObject(ov.event,remaining())!=w.WAIT_OBJECT_0:
                    ov.cancel();ov.GetOverlappedResult(True)
                    raise TimeoutError("Named Pipe I/O timeout")
            return ov.GetOverlappedResult(True)
        except BaseException:
            try:ov.cancel()
            except OSError:pass
            raise
    try:
        w.WaitNamedPipe(name,remaining())
        h=w.CreateFile(name,w.GENERIC_READ|w.GENERIC_WRITE,0,w.NULL,w.OPEN_EXISTING,w.FILE_FLAG_OVERLAPPED,w.NULL)
        if not local_session_peer(h,client=False,expected_pid=pid):raise RuntimeError("Pipe server identity/session mismatch")
        ov,err=w.WriteFile(h,msg,overlapped=True)
        sent=True
        count,err=finish(ov,err)
        if err or count!=len(msg):raise RuntimeError("Incomplete request write")
        chunks=bytearray()
        while len(chunks)<=MAX_RESPONSE:
            if not remaining():raise TimeoutError("Named Pipe read deadline")
            ov,err=w.ReadFile(h,65536,overlapped=True)
            count,err=finish(ov,err)
            if err not in (0,w.ERROR_MORE_DATA):raise RuntimeError("Pipe read error "+str(err))
            if count==0:raise RuntimeError("Empty pipe response")
            chunks.extend(ov.getbuffer()[:count])
            if len(chunks)>MAX_RESPONSE:raise ValueError("Response exceeds limit")
            if b"\n" in chunks:
                line,rest=bytes(chunks).split(b"\n",1)
                if rest:raise RuntimeError("Unexpected extra response")
                result=json.loads(line.decode("utf8"))
                if result.get("version")!=VERSION or result.get("id")!=req["id"]:raise RuntimeError("Response identity mismatch")
                result["roundtrip_ms"]=round((time.perf_counter()-start)*1000,3)
                return result
        raise RuntimeError("Response exceeds limit")
    except (OSError,RuntimeError,ValueError) as err:
        return {"status":"unresolved" if sent else "blocked","error":str(err),"roundtrip_ms":round((time.perf_counter()-start)*1000,3),"retry":"Inspect bridge and live scene; never automatically resubmit."}
    finally:
        if h is not None:w.CloseHandle(h)
