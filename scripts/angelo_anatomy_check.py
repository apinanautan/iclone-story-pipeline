"""Read-only CC character pose preflight for Angelo/Studio Hub."""
import argparse
import json
import math
import sys
from pathlib import Path

# Conservative warning thresholds, not a medical or artistic verdict.
FINGERS = ("Thumb", "Index", "Mid", "Ring", "Pinky")

def check_scene(bpy, scene, start, end, actor=None):
    old_frame, old_sub = scene.frame_current, scene.frame_subframe
    old_scene = bpy.context.window.scene
    bpy.context.window.scene = scene
    try:
        layer = bpy.context.view_layer
        rigs = [o for o in layer.objects if o.type == "ARMATURE" and not o.hide_render
                and (actor is None or o.name == actor)
                and any(b.name.startswith("CC_Base_") for b in o.data.bones)]
        checks, missing, issues, peaks, active = [], [], [], {}, {}
        for rig in rigs:
            for side in ("R", "L"):
                specs = [
                    ("wrist", ("Forearm","Hand","Mid1"), 55),
                    ("elbow_fold", ("Upperarm","Forearm","Hand"), 160),
                    ("knee_fold", ("Thigh","Calf","Foot"), 165),
                ]
                specs.extend(("finger_"+f, (f+"1",f+"2",f+"3"), 112) for f in FINGERS)
                for label, names, limit in specs:
                    keys = tuple("CC_Base_"+side+"_"+n for n in names)
                    tag = (rig.name, side, label)
                    if all(n in rig.pose.bones for n in keys):
                        checks.append((rig, keys, tag, limit))
                    else:
                        missing.append(dict(actor=rig.name, side=side, check=label))
        foot_tracks={}
        for rig in rigs:
            for side in ("L","R"):
                k0,k1=(f"CC_Base_{side}_{n}" for n in ("Foot","ToeBase"))
                if all(k in rig.pose.bones for k in (k0,k1)):
                    foot_tracks[rig.name,side]=(k0,k1)
        counts={};foot_previous={};counts_plant={};foot_active={}
        if checks:
            for frame in range(start, end+1):
                scene.frame_set(frame)
                dg = bpy.context.evaluated_depsgraph_get()
                evaluated = {rig.name:rig.evaluated_get(dg) for rig in rigs}
                for _, keys, tag, limit in checks:
                    rig = evaluated[tag[0]]
                    a,b,c = [rig.matrix_world @ rig.pose.bones[n].head for n in keys]
                    u,v = b-a,c-b
                    if min(u.length,v.length) < 1e-7:
                        counts[tag] = counts.get(tag,0)+1
                        active.pop(tag,None)
                        continue
                    value = round(math.degrees(u.angle(v)), 2)
                    peaks[tag]=max(value,peaks.get(tag,0))
                    if value <= limit:
                        active.pop(tag,None)
                        continue
                    if tag not in active:
                        row=dict(actor=tag[0], side=tag[1], check=tag[2],
                                 first=frame, last=frame, peak_frame=frame,
                                 peak_deg=value, limit_deg=limit)
                        issues.append(row)
                        active[tag]=row
                    else:
                        row=active[tag]
                        row["last"]=frame
                        if value>row["peak_deg"]:
                            row.update(peak_frame=frame,peak_deg=value)
                # Signed roll on a held foot. Do not flag travelling, jumping or pointing the toes.
                from mathutils import Vector
                up=Vector((0,0,1))
                for (name,side),(k0,k1) in foot_tracks.items():
                    r=evaluated[name];b0,b1=(r.pose.bones[k] for k in (k0,k1))
                    p0,p1=r.matrix_world@b0.head,r.matrix_world@b1.head
                    prev=foot_previous.get((name,side));foot_previous[name,side]=(p0.copy(),p1.copy())
                    seg=p1-p0
                    stable=bool(prev and seg.length>1e-6 and max((p0-prev[0]).length,(p1-prev[1]).length)<seg.length*.04 and abs(seg.normalized().z)<.68)
                    k=name,side;counts_plant[k]=counts_plant.get(k,0)+1 if stable else 0
                    if counts_plant[k]<max(4,round(scene.render.fps*.15)):
                        foot_active.pop(k,None);continue
                    # CC rest X is actor lateral; remove any component along the foot.
                    rot=(r.matrix_world@b0.matrix).to_quaternion() @ b0.bone.matrix_local.to_quaternion().inverted()
                    v=rot@Vector((1,0,0));forward=seg.normalized();v-=forward*v.dot(forward)
                    if v.length<1e-6:continue
                    vertical=up-forward*up.dot(forward)
                    signed=math.degrees(math.asin(max(-1,min(1,v.normalized().dot(vertical.normalized())))))
                    mag=round(abs(signed),2);tag=(name,side,"held_ankle_roll")
                    peaks[tag]=max(mag,peaks.get(tag,0))
                    if mag<=24:foot_active.pop(k,None);continue
                    if k not in foot_active:
                        row=dict(actor=name,side=side,check="held_ankle_roll",first=frame,last=frame,peak_frame=frame,peak_deg=mag,signed_peak_deg=round(signed,2),limit_deg=24)
                        issues.append(row);foot_active[k]=row
                    else:
                        row=foot_active[k];row["last"]=frame
                        if mag>row["peak_deg"]:row.update(peak_frame=frame,peak_deg=mag,signed_peak_deg=round(signed,2))
        return {"scene":scene.name,"first":start,"last":end,
                "frames_scanned":end-start+1 if checks else 0,
                "status":"warn" if issues else "incomplete" if missing or not checks or counts else "no_flags",
                "supported_rigs":[r.name for r in rigs], "checks":len(checks),
                "missing":missing, "degenerate":[dict(actor=a,side=b,check=c,frames=n) for (a,b,c),n in counts.items()],
                "issues":issues,
                "peaks":[dict(actor=a,side=b,check=c,angle=d) for (a,b,c),d in peaks.items()]}
    finally:
        scene.frame_set(old_frame, subframe=old_sub)
        bpy.context.window.scene = old_scene

def _contact(bpy,scene,first,last,actor):
    # One public Anatomy entry point; no second operator or hidden geometry assumptions.
    import importlib.util
    spec=importlib.util.spec_from_file_location("angelo_limb_support_qa",Path(__file__).with_name("angelo_limb_support_qa.py"))
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod.audit_scene(bpy,scene,first,last,actor)

def _audit(bpy, scene=None, *, first=None,last=None,actor=None, use_strips=True):
    scene=scene or bpy.context.scene
    first=scene.frame_start if first is None else first
    last=scene.frame_end if last is None else last
    if first>last or last-first>=36000:
        raise ValueError("Invalid scan range (maximum 36000 frames)")
    ed=scene.sequence_editor
    strips=[t for t in ed.strips if t.type=="SCENE" and not t.mute and t.scene] if use_strips and ed else []
    rows=[]
    if strips:
        for t in sorted(strips,key=lambda t:t.frame_final_start):
            lo=max(first,t.frame_final_start);hi=min(last,t.frame_final_end-1)
            if lo>hi: continue
            delta=t.scene.frame_start-int(t.frame_start)+int(t.animation_offset_start)
            row=check_scene(bpy,t.scene,lo+delta,hi+delta,actor)
            row["contact"]=_contact(bpy,t.scene,lo+delta,hi+delta,actor)
            row.update(shot=t.name,timeline_first=lo,timeline_last=hi)
            for issue in row["issues"]:
                issue.update(timeline_first=issue["first"]-delta,timeline_last=issue["last"]-delta)
            rows.append(row)
    else:
        row=check_scene(bpy,scene,first,last,actor)
        row["contact"]=_contact(bpy,scene,first,last,actor)
        rows=[row]
    contact_status=("warn" if any(r["contact"]["status"]=="warn" for r in rows) else
                    "incomplete" if any(r["contact"]["status"]=="incomplete" for r in rows) else
                    "no_flags" if any(r["contact"]["status"]=="no_flags" for r in rows) else "not_applicable")
    return {"schema":2, "contact_status":contact_status, "status":"warn" if contact_status=="warn" or any(r["status"]=="warn" for r in rows) else
            "incomplete" if contact_status=="incomplete" or not rows or any(r["status"]=="incomplete" for r in rows) else "no_flags",
            "scope":"CC rig geometry plus optional declared limb support checks; unconfigured props are not verified",
            "shots":rows}

def audit(bpy, scene=None, *, first=None,last=None,actor=None, use_strips=True):
    import importlib.util
    here=Path(__file__).resolve().parent
    spec=importlib.util.spec_from_file_location("angelo_activity",here/"workspace_angelo_activity.py")
    obs=importlib.util.module_from_spec(spec);spec.loader.exec_module(obs)
    scene=scene or bpy.context.scene
    with obs.observe(here.parent,"anatomy_check",scope=obs.scene_scope(bpy,scene)) as event:
        result=_audit(bpy,scene,first=first,last=last,actor=actor,use_strips=use_strips)
        event.update(status=result["status"],passed=result["status"]=="no_flags",
                     frames=sum(x.get("timeline_last",x.get("last",0))-x.get("timeline_first",x.get("first",0))+1 for x in result["shots"]) if use_strips and any("timeline_first" in x for x in result["shots"]) else
                     (last if last is not None else scene.frame_end)-(first if first is not None else scene.frame_start)+1,
                     contact_status=result["contact_status"])
        return result

def main():
    import bpy
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene");p.add_argument("--actor")
    p.add_argument("--start",type=int);p.add_argument("--end",type=int)
    p.add_argument("--report",type=Path)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    result=audit(bpy,bpy.data.scenes[a.scene] if a.scene else None,
                 first=a.start,last=a.end,actor=a.actor)
    raw=json.dumps(result,ensure_ascii=True,indent=2)
    if a.report:
        with a.report.open("x",encoding="utf-8") as f:f.write(raw)
    print(raw,flush=True)

if __name__=="__main__":main()

