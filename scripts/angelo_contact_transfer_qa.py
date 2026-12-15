"""Compare native iClone sampled landmarks with an Angelo solved scene on an authored prop.
Run inside Angelo/Blender background. Read-only source assets and native evidence.
Reports measured discrepancies, not a native mesh collision certification.
"""
import argparse,json,sys,math
from pathlib import Path
import bpy
from mathutils import Matrix,Vector
BONES={'head':'CC_Base_Head','spine_1':'CC_Base_Spine01','spine_2':'CC_Base_Spine02','left_wrist':'CC_Base_L_Hand','right_wrist':'CC_Base_R_Hand'}
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for n in ('blend','native-receipt','chair-proxy','chair-stage','output'):
  p.add_argument('--'+n,type=Path,required=True)
 p.add_argument('--actor',required=True)
 p.add_argument('--clip-start',type=int,required=True)
 p.add_argument('--position-tolerance-cm',type=float,default=1.)
 a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
 assert bpy.app.background and 0<a.position_tolerance_cm<=10 and not a.output.exists()
 native=json.loads(a.native_receipt.read_text(encoding='utf-8'))
 proxy=json.loads(a.chair_proxy.read_text(encoding='utf-8'))
 staged=json.loads(a.chair_stage.read_text(encoding='utf-8'))
 assert native['import_confirmed'] and native['protected_tracks'] and staged['new_prop_count']==1
 stage=staged['native'];plan=staged['plan']
 assert stage['name']==proxy['asset']==plan['name']
 bpy.ops.wm.open_mainfile(filepath=str(a.blend))
 s=bpy.context.scene;rig=s.objects.get(a.actor);chair=s.objects.get(stage['name'])
 assert rig and rig.type=='ARMATURE' and chair and chair.type=='MESH'
 # Exact authored seat-local transform (no reconstruction from protected assets).
 t=Matrix.Translation(Vector((plan['center_xy_cm'][0]/100,plan['center_xy_cm'][1]/100,plan['bottom_cm']/100)))@Matrix.Translation(-Vector(proxy['pivot_recenter_m']))@Matrix.Rotation(math.radians(proxy['baked_yaw_deg']),4,'Z')
 def xyz(v):return [float(q*100) for q in v]
 cv=[xyz(t@chair.matrix_world@v.co) for v in chair.data.vertices]
 box=[[min(v[i] for v in cv) for i in range(3)],[max(v[i] for v in cv) for i in range(3)]]
 bounds_error=max(abs(x-y) for q,w in zip(box,stage['bounds_cm']) for x,y in zip(q,w))
 assert bounds_error<.05,('Authored chair mapping does not match native placement',bounds_error)
 rows=[]
 for n in native['sampled_native_pose']:
  f=n['frame'];source=f-a.clip_start+s.frame_start
  assert s.frame_start<=source<=s.frame_end
  s.frame_set(source);bpy.context.view_layer.update()
  targets={k:xyz(t@rig.matrix_world@rig.pose.bones[b].head) for k,b in BONES.items()}
  observations={'head':n['head_z_cm'],'spine_1':n['spine1_z_cm']}
  errs={k:observations[k]-targets[k][2] for k in observations}
  full={}
  if f==native['scene']['frame']:
   for k,p0 in native['pose_cm'].items():
    if k in targets:full[k]=math.dist(p0,targets[k])
  rows.append({'native_frame':f,'angelo_frame':source,'expected_spine_head_z_cm':{k:targets[k][2] for k in observations},'native_spine_head_z_cm':observations,'vertical_error_cm':errs,'landmark_position_error_cm':full})
 maximum=max(abs(e) for row in rows for e in list(row['vertical_error_cm'].values())+list(row['landmark_position_error_cm'].values()))
 report={'status':'pass' if maximum<=a.position_tolerance_cm else 'destination_pose_mismatch','authored_chair_bounds_max_error_cm':bounds_error,'threshold_cm':a.position_tolerance_cm,'max_sampled_landmark_error_cm':maximum,'frames':rows,'native_mesh_collision_verified':False,'scope':'sampled native joints only; not proof of native surface contact or full animation','native_scene_changed':False}
 a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print('TRANSFER_QA',json.dumps(report,ensure_ascii=False),flush=True)
if __name__=='__main__':main()
