"""ภาพพรีวิวฉากขาว กล้องตามตัว: -P preview.py -- โฟลเดอร์ [เฟรม,เฟรม | step] """
import bpy,sys,math
from mathutils import Vector
a=sys.argv[sys.argv.index('--')+1:]; s=bpy.context.scene; r=s.render
arm=next(o for o in bpy.data.objects if o.type=='ARMATURE' and o.animation_data and o.animation_data.action)
for o in list(bpy.data.objects):
    if o.type in('LIGHT','CAMERA') or (o.type=='MESH' and o.parent!=arm and not any(m.type=='ARMATURE' for m in o.modifiers)): o.hide_render=True
s.timeline_markers.clear()
def mat(n,c,ro=.6):
    m=bpy.data.materials.new(n); m.use_nodes=True; b=next(x for x in m.node_tree.nodes if x.type=='BSDF_PRINCIPLED'); b.inputs['Base Color'].default_value=(*c,1); b.inputs['Roughness'].default_value=ro; return m
bpy.ops.mesh.primitive_plane_add(size=80); bpy.context.object.data.materials.append(mat('พื้น',(.82,.82,.82)))
w=bpy.data.worlds.new('w'); s.world=w; w.use_nodes=True; w.node_tree.nodes['Background'].inputs[0].default_value=(.9,.92,.95,1); w.node_tree.nodes['Background'].inputs[1].default_value=.75
l=bpy.data.lights.new('sun','SUN'); l.energy=2.6; l.angle=.15; lo=bpy.data.objects.new('sun',l); s.collection.objects.link(lo); lo.rotation_euler=(.7,.35,.4)
if 'เก้าอี้' in arm:
    x,y,yaw,h=arm['เก้าอี้']; e=bpy.data.objects.new('ch',None); s.collection.objects.link(e); e.location=(x,y,0); e.rotation_euler[2]=yaw; M=mat('ไม้',(.32,.15,.06))
    for p,z in [((0,.0,h-.02),(.44,.44,.04))]+[((i*.19,j*.19,(h-.04)/2),(.04,.04,h-.04)) for i in(1,-1) for j in(1,-1)]+[((i*.19,.20,h+.24),(.04,.035,.48)) for i in(1,-1)]+[((0,.20,h+.44),(.42,.03,.09)),((0,.20,h+.24),(.36,.02,.05))]:
        bpy.ops.mesh.primitive_cube_add(size=1,location=p); o=bpy.context.object; o.scale=z; o.parent=e; o.data.materials.append(M)
c=bpy.data.cameras.new('c'); c.lens=50; co=bpy.data.objects.new('c',c); s.collection.objects.link(co); s.camera=co
hip=arm.pose.bones['CC_Base_Hip']; P=[]
for f in range(s.frame_start,s.frame_end+1): s.frame_set(f); P.append((arm.matrix_world@hip.head).xy.copy())
n=len(P)
def cam(f):
    i=f-s.frame_start; q=[P[min(max(j,0),n-1)] for j in range(i-20,i+21)]; m=sum(q,Vector((0,0)))/len(q)
    co.location=(m.x-4.9,m.y-1.9,1.25); co.rotation_euler=(Vector((m.x,m.y,.86))-co.location).to_track_quat('-Z','Y').to_euler()
r.engine=next(e for e in ('BLENDER_EEVEE','BLENDER_EEVEE_NEXT') if e in [i.identifier for i in r.bl_rna.properties['engine'].enum_items] or e=='BLENDER_EEVEE')
s.eevee.taa_render_samples=12; r.resolution_x,r.resolution_y,r.resolution_percentage=960,540,100; r.image_settings.file_format='JPEG'; r.use_sequencer=False; s.render.use_compositing=False
s.view_settings.view_transform='AgX'
F=[int(v) for v in a[1].split(',')] if len(a)>1 and ',' in a[1] else range(s.frame_start,s.frame_end+1,int(a[1]) if len(a)>1 else 1)
for f in F: s.frame_set(f); cam(f); r.filepath=f'{a[0]}/{f:04d}.jpg'; bpy.ops.render.render(write_still=True)
