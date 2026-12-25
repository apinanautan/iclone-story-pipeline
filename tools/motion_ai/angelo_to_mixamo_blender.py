# Run inside Angelo/Blender (background):
#   Angelo.exe -b --factory-startup --python angelo_to_mixamo_blender.py -- <angelo motion.blend> <Mixamo_Rig.fbx> <out.fbx>
# Retargets an Angelo motion (CC_Base bones) onto the Mixamo skeleton and exports FBX with mesh, so iClone's
# Convert All auto-detects the Mixamo profile. Imported straight onto CC, Angelo motions come in bent.
# Prints CHK <frame> <hip xyz> <head xyz> (metres, world) for the caller's upright check.
import bpy,sys,mathutils
src,mx,out=sys.argv[sys.argv.index("--")+1:][:3]
bpy.ops.wm.open_mainfile(filepath=src)
sc=bpy.context.scene;up=bpy.context.view_layer.update
S=[o for o in sc.objects if o.type=="ARMATURE"][0]
act=S.animation_data.action;f0,f1=[int(x) for x in act.frame_range]
before=set(sc.objects);bpy.ops.import_scene.fbx(filepath=mx)
T=[o for o in sc.objects if o not in before and o.type=="ARMATURE"][0]
if T.animation_data:T.animation_data.action=None
M=[("Hip","Hips"),("Waist","Spine"),("Spine01","Spine1"),("Spine02","Spine2"),("NeckTwist01","Neck"),("Head","Head")]
for s,c in (("L","Left"),("R","Right")):
    M+=[(s+"_Clavicle",c+"Shoulder"),(s+"_Upperarm",c+"Arm"),(s+"_Forearm",c+"ForeArm"),(s+"_Hand",c+"Hand"),
        (s+"_Thigh",c+"UpLeg"),(s+"_Calf",c+"Leg"),(s+"_Foot",c+"Foot"),(s+"_ToeBase",c+"ToeBase")]
M=[("CC_Base_"+a,"mixamorig:"+b) for a,b in M if "CC_Base_"+a in S.pose.bones and "mixamorig:"+b in T.pose.bones]
order=[b.name for b in T.data.bones];M.sort(key=lambda m:order.index(m[1]))
if len(M)<20:raise SystemExit("MAPPED only %d bones"%len(M))
print("MAPPED",len(M))
TWi=T.matrix_world.to_quaternion().inverted()
def wq(o,n):return o.matrix_world.to_quaternion()@o.pose.bones[n].matrix.to_quaternion()
def wdir(o,n):b=o.pose.bones[n];return (o.matrix_world.to_3x3()@(b.tail-b.head)).normalized()
S.animation_data.action=None
for o in (S,T):
    for pb in o.pose.bones:pb.matrix_basis.identity()
up()
Rs0={a:wq(S,a) for a,_ in M};Ds0={a:wdir(S,a) for a,_ in M}
hipS0=(S.matrix_world@S.pose.bones["CC_Base_Hip"].head).copy()
# swing the Mixamo T-pose onto the CC rest directions (parents first); hips stay upright
for a,b in M:
    if b=="mixamorig:Hips":continue
    pb=T.pose.bones[b];sw=wdir(T,b).rotation_difference(Ds0[a])
    pb.matrix=mathutils.Matrix.LocRotScale(pb.matrix.to_translation(),TWi@sw@wq(T,b),None);up()
Rt0={b:wq(T,b) for _,b in M}
hipT0=(T.matrix_world@T.pose.bones["mixamorig:Hips"].head).copy();k=hipT0.z/hipS0.z
S.animation_data.action=act
for f in range(f0,f1+1):
    sc.frame_set(f)
    for a,b in M:
        pb=T.pose.bones[b];q=wq(S,a)@Rs0[a].inverted()@Rt0[b];loc=pb.matrix.to_translation()
        if b=="mixamorig:Hips":loc=T.matrix_world.inverted()@(hipT0+(S.matrix_world@S.pose.bones[a].head-hipS0)*k)
        pb.matrix=mathutils.Matrix.LocRotScale(loc,TWi@q,None);up()
    for a,b in M:
        pb=T.pose.bones[b];pb.rotation_mode="QUATERNION";pb.keyframe_insert("rotation_quaternion",frame=f-f0+1)
        if b=="mixamorig:Hips":pb.keyframe_insert("location",frame=f-f0+1)
    if (f-f0)%30==0 or f==f1:
        g=lambda n:T.matrix_world@T.pose.bones[n].head
        print("CHK",f-f0+1,*[round(x,3) for x in g("mixamorig:Hips")],*[round(x,3) for x in g("mixamorig:Head")])
bpy.ops.object.select_all(action="DESELECT");T.select_set(True)
for o in sc.objects:
    if o.type=="MESH" and o.parent==T:o.select_set(True)
sc.frame_start,sc.frame_end=1,f1-f0+1;sc.render.fps=60
bpy.ops.export_scene.fbx(filepath=out,use_selection=True,bake_anim=True,bake_anim_use_nla_strips=False,
    bake_anim_use_all_actions=False,add_leaf_bones=False,bake_anim_step=1,bake_anim_simplify_factor=0)
print("EXPORTED",out,f1-f0+1)
