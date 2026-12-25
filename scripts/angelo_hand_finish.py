"""CC hand finish for explicitly free, resting hands. Never touches grip/contact tracks."""
from __future__ import annotations
import math
from pathlib import Path

DIGITS=("Index","Mid","Ring","Pinky")
REQUIRED=("Forearm","Hand","Thumb1","Thumb2","Thumb3",*(f"{d}{i}" for d in DIGITS for i in (1,2,3)))
# Rest curl by digit, joints MCP/PIP/DIP, degrees. Ring and pinky naturally curve more.
CURL={"Index":(8,14,7),"Mid":(11,21,10),"Ring":(15,26,12),"Pinky":(18,31,14),"Thumb":(4,8,6)}

def idle_mix(f,first,last,accent=None,side="R"):
    t=(f-first)/max(1,last-first)
    beat=0.0 if accent is None else math.exp(-((f-accent)/max(6,(last-first)*.046))**2)
    return .87+.082*math.sin(2*math.pi*(1.23*t+(.08 if side=="L" else .36)))+beat*(.18 if side=="R" else .10)

def apply_idle_hands(bpy,scene,rig,first,last,*,sides=("L","R"),accent=None,step=6,allow_flat=False):
    """Animate relaxed non-contact hands only, refusing existing finger animation."""
    from mathutils import Quaternion,Vector
    if rig.type!="ARMATURE" or rig.library or first>last or not 1<=step<=24 or last-first>=36000:
        raise ValueError("an exact local CC armature and bounded frame span are required")
    sides=tuple(dict.fromkeys(sides))
    if any(a not in ("L","R") for a in sides) or not sides:raise ValueError("invalid sides")
    def bone(a,k):return rig.pose.bones["CC_Base_"+a+"_"+k]
    if not all("CC_Base_"+a+"_"+n in rig.pose.bones for a in sides for n in REQUIRED):
        raise ValueError("missing CC finger chains; do not guess a joint map")
    if rig.animation_data and rig.animation_data.nla_tracks and any(not t.mute for t in rig.animation_data.nla_tracks):
        raise ValueError("active NLA; preserve authored gestures and resolve the final layer before idle finish")
    if rig.animation_data and rig.animation_data.action and rig.animation_data.action.users>1:
        raise ValueError("shared rig action must be made single-user before a scoped edit")
    def curves():
        ad=rig.animation_data
        return [c for l in ad.action.layers for st in l.strips for cb in st.channelbags for c in cb.fcurves] if ad and ad.action else []
    digits={bone(a,n).name for a in sides for n in REQUIRED if n not in ("Forearm","Hand")}
    watched={rig.pose.bones[n].path_from_id(t) for n in digits for t in ("rotation_quaternion","rotation_euler","rotation_axis_angle")}
    existing=[c for c in curves() if c.data_path in watched and len(c.keyframe_points)]
    flat=all(max(k.co.y for k in c.keyframe_points)-min(k.co.y for k in c.keyframe_points)<.008
             and all(first-1e-4<=k.co.x<=last+1e-4 for k in c.keyframe_points)
             and c.data_path.endswith("rotation_quaternion") for c in existing)
    if existing and not (allow_flat and flat):
        raise ValueError("authored finger curves exist; leave them intact and review the contact mode")
    def mw(a,k):return rig.matrix_world@bone(a,k).matrix
    def at(a,k):return mw(a,k).translation
    def U():bpy.context.view_layer.update()
    def turn(a,k,q):
        p=bone(a,k);m=mw(a,k);out=q.to_matrix().to_4x4()@m;out.translation=m.translation
        loc,scale=p.location.copy(),p.scale.copy()
        p.matrix=rig.matrix_world.inverted()@out;p.location=loc;p.scale=scale;U()
    here=scene.frame_current
    scene.frame_set(first);U()
    base={n:rig.pose.bones[n].matrix_basis.copy() for n in digits}
    if existing:
        for c in existing:
            for k in reversed(list(c.keyframe_points)):c.keyframe_points.remove(k,fast=True)
            c.update()
    frames=sorted(set(range(first,last+1,step))|{last})
    previous={}
    for f in frames:
        scene.frame_set(f)
        for n,v in base.items():
            b=rig.pose.bones[n];loc=b.location.copy();sc=b.scale.copy()
            b.matrix_basis=v.copy();b.location=loc;b.scale=sc
        U()
        for a in sides:
            center=(at(a,"Mid1")-at(a,"Hand")).normalized()
            row=(at(a,"Pinky1")-at(a,"Index1")).normalized()
            palm=row.cross(center).normalized()
            # The thumb lies on the palm side in CC rest geometry.
            if (at(a,"Thumb3")-at(a,"Index1")).dot(palm)<0:palm.negate()
            gain=idle_mix(f,first,last,accent,a)
            for idx,d in enumerate((*DIGITS,"Thumb")):
                base_dir=(at(a,d+"2")-at(a,d+"1")).normalized()
                axis=base_dir.cross(palm)
                if axis.length<1e-5:raise ValueError("degenerate finger flex plane")
                axis.normalize()
                phase=1+.055*math.sin((f-first)*.043+idx*.65)
                for i,value in enumerate(CURL[d],1):
                    k=f"{d}{i}"; turn(a,k,Quaternion(axis,math.radians(value*gain*phase)))
                    b=bone(a,k);q=b.matrix_basis.to_quaternion()
                    if b.name in previous:q.make_compatible(previous[b.name])
                    previous[b.name]=q.copy();b.rotation_mode="QUATERNION";b.rotation_quaternion=q
                    b.keyframe_insert("rotation_quaternion",frame=f,group="Idle hand finish")
    for c in curves():
        if c.data_path in watched:
            for k in c.keyframe_points:k.interpolation="BEZIER";k.handle_left_type=k.handle_right_type="AUTO_CLAMPED"
            c.update()
    scene.frame_set(here)
    return {"preset":"free idle / graded finger curl","actor":rig.name,"sides":sides,"frames":[first,last],"keys_per_digit":len(frames),"untouched":"wrist, arm, feet, props and contact gestures"}

