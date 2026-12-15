"""Runs inside Blender: import one motion FBX (iClone Data Link 'Send Motion' / Export FBX, or a library .fbx),
map the main bones automatically (CC_Base_*, RL_*, mixamorig:*, plain names), then run blender_motion_analyze.py.
args after --: <motion.fbx> <out.json> [limits.json]"""
import bpy,sys,json,runpy
from pathlib import Path
fbx,out=sys.argv[sys.argv.index("--")+1:][:2]
extra=sys.argv[sys.argv.index("--")+3:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=fbx)
rigs=[o for o in bpy.data.objects if o.type=="ARMATURE" and o.animation_data and o.animation_data.action]
if not rigs:raise SystemExit("no animated armature in "+fbx)
rig=max(rigs,key=lambda o:len(o.data.bones))
names={b.name.lower():b.name for b in rig.data.bones}
WANT={"root":["cc_base_boneroot","rl_boneroot","root"],"hips":["cc_base_hip","hips","hip","pelvis"],
      "spine":["cc_base_spine01","spine1","spine01","spine"],"neck":["cc_base_necktwist01","neck","neck_01","neck1"],"head":["cc_base_head","head"],
      "left_hand":["cc_base_l_hand","lefthand","hand_l","l_hand"],"right_hand":["cc_base_r_hand","righthand","hand_r","r_hand"],
      "left_foot":["cc_base_l_foot","leftfoot","foot_l","l_foot"],"right_foot":["cc_base_r_foot","rightfoot","foot_r","r_foot"]}
def find(keys):
    for k in keys:
        for low,real in names.items():
            if low==k or low.split(":")[-1]==k:return real
bones={k:find(v) for k,v in WANT.items()}
if not bones["root"]:bones["root"]=bones["hips"]          # many FBX motions have no separate root bone
miss=[k for k,v in bones.items() if not v]
if miss:raise SystemExit("cannot map bones %s; rig bones: %s"%(miss,list(names.values())[:30]))
a=rig.animation_data.action;f0,f1=int(round(a.frame_range[0])),int(round(a.frame_range[1]))
sc=bpy.context.scene
def at_rest(f):
    sc.frame_set(f);return all(pb.matrix_basis.is_identity or (pb.matrix_basis-pb.matrix_basis.Identity(4)).median_scale<1e-4 for pb in rig.pose.bones if pb.name in bones.values())
if f1>f0+1 and at_rest(f0) and not at_rest(f0+1):f0+=1   # iClone bind (rest) frame from retarget.py REST0: not a real jump (2026-11-29)
sc.frame_start,sc.frame_end=f0,f1
limits=json.loads(Path(extra[0]).read_text(encoding="utf-8")) if extra else {}
chest=find(["cc_base_spine02","spine2","spine02","chest","upperchest","spine1"])
tips=[x for x in (find([k]) for k in ("cc_base_l_mid3","cc_base_r_mid3","lefthandmiddle3","righthandmiddle3","middle_03_l","middle_03_r")) if x]
anatomy={"chest":chest,"head":bones["head"],"tips":tips} if chest else {}
if not chest:limits.pop("head.bend_from_chest_deg",None)
if not (chest and tips):limits.pop("hands.inside_head_cm",None)
cfg={"rig":rig.name,"frames":[f0,f1],"bones":bones,"limits":limits,"anatomy":anatomy}
cp=Path(out).with_suffix(".cfg.json");cp.parent.mkdir(parents=True,exist_ok=True)
cp.write_text(json.dumps(cfg,ensure_ascii=False),encoding="utf-8")
sys.argv=[sys.argv[0],"--",str(cp),out]
runpy.run_path(str(Path(__file__).with_name("blender_motion_analyze.py")),run_name="__main__")
