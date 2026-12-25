"""Read-only Blender/Angelo camera cut, framing, and continuity QA."""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
sp=importlib.util.spec_from_file_location("angelo_qa_activity",HERE/"workspace_angelo_activity.py")
activity=importlib.util.module_from_spec(sp);sp.loader.exec_module(activity)

def audit(bpy,scene=None,*,actor=None,max_lens=100.,camera_count=None,first=None,last=None):
    from bpy_extras.object_utils import world_to_camera_view
    sc=scene or bpy.context.scene
    first=sc.frame_start if first is None else int(first)
    last=sc.frame_end if last is None else int(last)
    if last<first or last-first>=36000 or not 0<max_lens<=1000:
        raise ValueError("Invalid scan range or lens limit")
    with activity.observe(HERE.parent,"camera_check",scope=activity.scene_scope(bpy,sc)) as event:
        issues={};used=[];lens_values=[];cuts=[]
        def flag(code,f):
            r=issues.setdefault(code,{"check":code,"first":f,"last":f,"count":0});r["last"]=f;r["count"]+=1
        possible=sc.objects.get(actor) if actor else None
        if actor and (not possible or possible.type!="ARMATURE" or not possible.pose.bones.get("CC_Base_Head")):
            flag("subject_missing",first)
            possible=None
        win=bpy.context.window;prior=win.scene;prior_frame=sc.frame_current;prior_sub=sc.frame_subframe
        try:
            win.scene=sc;past=None
            for f in range(first,last+1):
                sc.frame_set(f)
                cam=sc.camera
                if not cam or cam.type!="CAMERA":
                    flag("camera_missing",f);past=None;continue
                if cam.name not in used:used.append(cam.name)
                l=float(cam.data.lens);lens_values.append(l)
                if not math.isfinite(l) or l>max_lens+1e-3:flag("lens_limit",f)
                co=cam.matrix_world.translation.copy();orientation=cam.matrix_world.to_quaternion()
                if past and past[0]==cam.name:
                    if (co-past[1]).length>.07 or orientation.rotation_difference(past[2]).angle>math.radians(2.0) or abs(l-past[3])>1.1:
                        flag("camera_jump",f)
                else:cuts.append({"frame":f,"camera":cam.name})
                past=(cam.name,co,orientation,l)
                if possible:
                    h=possible.matrix_world@possible.pose.bones["CC_Base_Head"].head
                    # Check the head anchor with margin, not visibility through occluders.
                    p=world_to_camera_view(sc,cam,h)
                    if not all(math.isfinite(v) for v in p) or p.z<=0 or not (.040<=p.x<=.960 and .080<=p.y<=.900):
                        flag("subject_head_out_of_frame",f)
            if camera_count is not None and len(used)!=camera_count:flag("unexpected_camera_count",first)
        finally:
            sc.frame_set(prior_frame,subframe=prior_sub);win.scene=prior
        res={"passed":not issues,"frames":last-first+1,"camera_count":len(used),
             "max_observed_lens":round(max(lens_values),2) if lens_values else None,
             "cuts":cuts,"issues":list(issues.values()),"scope":"Camera transforms, active cuts, focal length and optional head-anchor framing; visual review remains separate."}
        event.update(passed=res["passed"],frames=res["frames"],camera_count=res["camera_count"],issue_count=len(issues),max_observed_lens=res["max_observed_lens"])
        return res

def audit_configured(bpy,scene,*,first=None,last=None,follow_strips=True):
    """Share one preflight between the headless preview and final render."""
    low=scene.frame_start if first is None else int(first)
    high=scene.frame_end if last is None else int(last)
    ed=scene.sequence_editor
    strips=[t for t in ed.strips if t.type=="SCENE" and not t.mute and t.scene] if ed and follow_strips else []
    windows=[]
    if strips:
        for t in sorted(strips,key=lambda x:x.frame_final_start):
            a=max(low,t.frame_final_start);z=min(high,t.frame_final_end-1)
            delta=t.scene.frame_start-int(t.frame_start)+int(t.animation_offset_start)
            if a<=z:windows.append((t.scene,a+delta,z+delta))
    else:windows=[(scene,low,high)]
    outcomes=[]
    for sc,a,z in windows:
        profile=sc.get("Studio Hub camera QA")
        if profile is None:continue
        opts=json.loads(profile)
        if not isinstance(opts,dict) or set(opts)-{"actor","max_lens","camera_count"}:
            raise ValueError("Invalid Studio Hub camera QA profile")
        if (a,z)!=(sc.frame_start,sc.frame_end):opts.pop("camera_count",None)
        outcomes.append(audit(bpy,sc,first=a,last=z,**opts))
    return outcomes


def main():
    import bpy
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene");p.add_argument("--actor");p.add_argument("--max-lens",type=float,default=100.)
    p.add_argument("--camera-count",type=int);p.add_argument("--start",type=int);p.add_argument("--end",type=int)
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    r=audit(bpy,bpy.data.scenes[args.scene] if args.scene else None,actor=args.actor,max_lens=args.max_lens,camera_count=args.camera_count,first=args.start,last=args.end)
    print(json.dumps(r,ensure_ascii=True,indent=2),flush=True)
    if not r["passed"]:raise RuntimeError("Camera QA flagged an issue; see the report")

if __name__=="__main__":main()

