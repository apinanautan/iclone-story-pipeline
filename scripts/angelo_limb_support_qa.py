"""Scene-scoped hand and foot contact preflight; framewise, read-only.

A planar-top contract deliberately supports known flat props only, never arbitrary collision mesh guesses.
The module is called by Anatomy Check, motion QA, and scene preview/master; it has no UI of its own.
"""
import json
import math
import re

SWITCH = "Angelo contact QA enabled"
PROFILE = "Angelo limb support profile"

def configured(scene):
    return scene.get(SWITCH) is True or scene.get(SWITCH)==1

def direction_degrees(u,v,n):
    u=u-n*u.dot(n);v=v-n*v.dot(n)
    if min(u.length,v.length)<1.e-7:raise ValueError("degenerate planar direction")
    return math.degrees(math.atan2(n.dot(v.cross(u)),v.dot(u)))

def ribbon(report):
    return {k:round(v,4) if isinstance(v,float) else v for k,v in report.items()}

def audit_scene(bpy,scene,first,last,actor=None):
    from mathutils import Vector
    if not configured(scene):return {"status":"not_configured","checked_frames":0,"issues":[]}
    raw=scene.get(PROFILE)
    if not isinstance(raw,str) or len(raw)>100000:return {"status":"incomplete","reason":"missing profile","issues":[]}
    try:
        profile=json.loads(raw)
        if not isinstance(profile,list) or not 1<=len(profile)<=32:raise ValueError("expected bounded contact list")
        jobs=[];checks=[];meshes={}
        for row in profile:
            if actor and row["actor"]!=actor:continue
            rig=scene.objects.get(row["actor"])
            mesh=scene.objects.get(row["mesh"])
            mode=row["mode"]
            if not rig or rig.type!="ARMATURE" or not mesh or mesh.type!="MESH":raise ValueError("actor or mesh not found")
            if not any(x.type=="ARMATURE" and x.object==rig for x in mesh.modifiers):raise ValueError("pose mesh not bound to actor")
            if mode not in ("foot_plant","hand_clearance","free_hand"):raise ValueError("unknown support contract")
            lo=max(first,int(row["start"]));hi=min(last,int(row["end"]))
            if hi<lo:continue
            support=scene.objects.get(row.get("support",""))
            forward=Vector(row.get("forward_world",(0,-1,0)))
            if mode!="free_hand" and (not support or support.type!="MESH" or row.get("surface")!="planar_top_box"):
                raise ValueError("declare the exact planar support mesh")
            if not isinstance(row.get("sides"),list) or not row["sides"] or any(a not in ("L","R") for a in row["sides"]):raise ValueError("invalid limb selection")
            for side in dict.fromkeys(row["sides"]):
                pattern="Foot|ToeBase|ToeBaseShare|Toe[0-9A-Za-z_]*" if mode=="foot_plant" else "Hand|Thumb[123]|Index[123]|Mid[123]|Ring[123]|Pinky[123]"
                groups={g.index for g in mesh.vertex_groups if re.fullmatch(r"CC_Base_"+side+"_(?:"+pattern+")",g.name)}
                ids=[(v.index) for v in mesh.data.vertices if sum(g.weight for g in v.groups if g.group in groups)>.48]
                if len(ids)<30:raise ValueError("insufficient weighted surface points")
                joints=("Calf","Foot","ToeBase") if mode=="foot_plant" else tuple(f"{d}{i}" for d in ("Index","Mid","Ring","Pinky") for i in (1,2,3)) if mode=="free_hand" else ()
                ns=[f"CC_Base_{side}_{n}" for n in joints]
                if not all(n in rig.pose.bones for n in ns):raise ValueError("missing anatomy bones")
                jobs.append((mode,rig,mesh,support,forward,lo,hi,side,ids,ns))
                checks.append(dict(mode=mode,actor=rig.name,side=side,support=support.name if support else None,frames=[lo,hi]))
        if not jobs:return {"status":"not_applicable","checked_frames":0,"issues":[]}
        issues=[];active={};metrics={};tested=set()
        def warn(key,f,label,value,limit):
            tag=(*key,label)
            q=active.get(tag)
            if q and q["last"]==f-1:
                q["last"]=f
                if abs(value)>abs(q["value"]):q["value"]=round(value,4);q["peak_frame"]=f
            else:
                q=dict(actor=key[1],side=key[2],mode=key[0],check=label,first=f,last=f,peak_frame=f,value=round(value,4),threshold=limit)
                active[tag]=q;issues.append(q)
        old,sub=scene.frame_current,scene.frame_subframe
        try:
            for f in range(first,last+1):
                subset=[j for j in jobs if j[5]<=f<=j[6]]
                if not subset:continue
                scene.frame_set(f);tested.add(f);dg=bpy.context.evaluated_depsgraph_get();ev_mesh={};surfaces={}
                for mode,rig,mesh,support,forward,lo,hi,a,ids,ns in subset:
                    key=(mode,rig.name,a,support.name if support else "")
                    row=metrics.setdefault(key,dict(mode=mode,actor=rig.name,side=a,support=key[3],inside_samples=0,frames=0,peak_penetration_m=0.,peak_toe_yaw_deg=0.,peak_knee_side_deg=0.,lowest_support_ratio=1.));row["frames"]+=1
                    if mode=="free_hand":
                        ar=rig.evaluated_get(dg);ps=[ar.matrix_world@ar.pose.bones[n].head for n in ns]
                        turns=[math.degrees((ps[i+1]-ps[i]).angle(ps[i+2]-ps[i+1],0.0)) for i in range(0,len(ps),3)]
                        if sum(v<7 for v in turns)>=3:warn(key,f,"straight_idle_fingers",4-sum(v<7 for v in turns),1)
                        continue
                    if mesh.name not in ev_mesh:ev_mesh[mesh.name]=mesh.evaluated_get(dg)
                    me=ev_mesh[mesh.name]
                    if support.name not in surfaces:
                        surf=support.evaluated_get(dg);W=surf.matrix_world.copy();I=W.inverted()
                        bb=[Vector(v) for v in surf.bound_box];mn,mx=[Vector([fn(v[k] for v in bb) for k in range(3)]) for fn in (min,max)]
                        normal=(I.transposed().to_3x3()@Vector((0,0,1))).normalized()
                        origin=W@Vector((0,0,mx.z))
                        surfaces[support.name]=(I,normal,origin,mn,mx)
                    I,n,origin,mn,mx=surfaces[support.name]
                    pts=[me.matrix_world@me.data.vertices[v].co for v in ids if v<len(me.data.vertices)]
                    if len(pts)<30:raise ValueError("evaluated contact mesh changed topology")
                    pairs=[(v,I@v) for v in pts]
                    inside=[(v,(v-origin).dot(n)) for v,p0 in pairs if mn.x+.003<=p0.x<=mx.x-.003 and mn.y+.003<=p0.y<=mx.y-.003]
                    row["inside_samples"]+=len(inside)
                    depth=max((max(0.,-h) for v,h in inside),default=0.)
                    row["peak_penetration_m"]=max(row["peak_penetration_m"],depth)
                    if depth>.003:warn(key,f,"surface_penetration_m",depth,.003)
                    if mode=="hand_clearance":continue
                    ar=rig.evaluated_get(dg);knee,ank,toe=[ar.matrix_world@ar.pose.bones[x].head for x in ns]
                    ref=(forward-n*forward.dot(n)).normalized()
                    if ref.length<.5:raise ValueError("forward must lie along support plane")
                    lateral=ref.cross(n).normalized();shin=ank-knee
                    side_angle=abs(math.degrees(math.atan2(shin.dot(lateral),abs(shin.dot(n)))))
                    yaw=abs(direction_degrees(toe-ank,ref,n))
                    row["peak_toe_yaw_deg"]=max(row["peak_toe_yaw_deg"],yaw);row["peak_knee_side_deg"]=max(row["peak_knee_side_deg"],side_angle)
                    if yaw>12:warn(key,f,"toe_yaw_deg",yaw,12)
                    if side_angle>7:warn(key,f,"knee_ankle_side_deg",side_angle,7)
                    good=[v for v,h in inside if -.003<=h<=.012]
                    def span(arr,axis):
                        xs=[v.dot(axis) for v in arr];return max(xs)-min(xs) if len(xs)>1 else 0.
                    fwd=(toe-ank);fwd=(fwd-n*fwd.dot(n)).normalized();across=fwd.cross(n).normalized()
                    shape=min(span(good,fwd)/max(.0001,span(pts,fwd)),span(good,across)/max(.0001,span(pts,across)))
                    row["lowest_support_ratio"]=min(row["lowest_support_ratio"],shape)
                    if len(good)<8 or shape<.38:warn(key,f,"heel_forefoot_support_ratio",shape,.38)
        finally:scene.frame_set(old,subframe=sub)
        return dict(status="warn" if issues else "no_flags",checked_frames=len(tested),checks=checks,metrics=[ribbon(m) for m in metrics.values()],issues=issues)
    except (KeyError,TypeError,ValueError,AttributeError,IndexError) as exc:
        return {"status":"incomplete","reason":str(exc),"issues":[]}


