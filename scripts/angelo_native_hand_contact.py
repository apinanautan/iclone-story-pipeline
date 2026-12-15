"""Run Angelo's installed native Hand Grab surface solver on an isolated authored animation copy.
Exact object identity, explicit target list, per-frame rollback enforced by native solver.
Only writes a new .blend and JSON after a verified native return; never modifies iClone.
"""
import argparse, sys, json, time
from pathlib import Path
import bpy
def palm_direction(rig,side):
 # CC-family anatomical rest geometry: finger row and axis define palm plane;
 # thumb distal joint resolves the sign. Refuse if nearly coplanar.
 from mathutils import Vector
 b=rig.data.bones;w=rig.matrix_world
 def pt(n):return w@b['CC_Base_'+side+'_'+n].head_local
 axis=(pt('Mid1')-pt('Hand')).normalized()
 row=(pt('Pinky1')-pt('Index1')).normalized()
 n=row.cross(axis).normalized()
 d=(pt('Thumb3')-pt('Index1')).dot(n)
 span=(pt('Pinky1')-pt('Index1')).length
 assert span>0 and abs(d)>span*.1,'Rest geometry cannot establish palm side'
 return list(n if d>0 else -n)

def move_wrist_away(rig,side,surface,mm):
 # Geometric correction of the whole arm before native digit solving.
 # Only used in a separate frozen pose, no key insertion in source.
 from mathutils import Vector, Matrix
 from mathutils.bvhtree import BVHTree
 import math
 bpy.context.view_layer.update()
 def bone(n):return rig.pose.bones['CC_Base_'+side+'_'+n]
 def head(n):return rig.matrix_world@bone(n).head
 ev=surface.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh()
 try:
  tree=BVHTree.FromPolygons([ev.matrix_world@v.co for v in mesh.vertices],[tuple(f.vertices) for f in mesh.polygons],all_triangles=False)
  probe=head('Thumb3')
  hit,n,idx,d=tree.find_nearest(probe)
  assert hit is not None and d<.08,'Thumb is not near the declared contact surface'
  n=n.normalized()
 finally:ev.to_mesh_clear()
 # The declared outward clothing surface normal determines the correction,
 # not an arbitrary screen-space move.
 U,E,W=[head(nm) for nm in ('Upperarm','Forearm','Hand')]
 target=W+n*(mm/1000.)
 L1=(E-U).length;L2=(W-E).length
 axis=target-U;distance=axis.length
 assert abs(L1-L2)+1e-5<distance<L1+L2-1e-5,'Wrist contact target unreachable'
 axis.normalize();along=(L1*L1-L2*L2+distance*distance)/(2*distance)
 radial=E-U-axis*(E-U).dot(axis)
 assert radial.length>.001,'Ambiguous elbow pole'
 goal=U+axis*along+radial.normalized()*math.sqrt(max(0.,L1*L1-along*along))
 handmat=rig.matrix_world@bone('Hand').matrix
 def rotate(nm,v,w):
  pb=bone(nm);pivot=head(nm);q=v.normalized().rotation_difference(w.normalized())
  mat=Matrix.Translation(pivot)@q.to_matrix().to_4x4()@Matrix.Translation(-pivot)@rig.matrix_world@pb.matrix
  pb.matrix=rig.matrix_world.inverted()@mat
  bpy.context.view_layer.update()
 rotate('Upperarm',E-U,goal-U)
 E,W2=head('Forearm'),head('Hand')
 rotate('Forearm',W2-E,target-E)
 handmat.translation=head('Hand')
 bone('Hand').matrix=rig.matrix_world.inverted()@handmat
 bpy.context.view_layer.update()
 err=(head('Hand')-target).length
 assert err<.001,'Arm IK wrist target did not land'
 return {'outward_normal':list(n),'requested_mm':mm,'wrist_error_mm':err*1000.,'probe_distance_mm':d*1000.}

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--input',type=Path,required=True)
 p.add_argument('--output',type=Path,required=True)
 p.add_argument('--rig',required=True);p.add_argument('--body',required=True)
 p.add_argument('--prop',action='append',default=[])
 p.add_argument('--frame',type=int,required=True)
 p.add_argument('--side',choices=['LEFT','RIGHT','BOTH'],default='BOTH')
 p.add_argument('--mode',choices=['RESOLVE','WRAP'],default='RESOLVE')
 p.add_argument('--clearance-mm',type=float,default=1.)
 p.add_argument('--wrist-out-mm',type=float,default=0.)
 p.add_argument('--wrist-surface',default='')
 p.add_argument('--pose-only',action='store_true',help='Freeze one evaluated pose in a separate static work copy; no animation key insertion or removal in source.')
 a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
 assert bpy.app.background and a.input.is_file() and a.input.resolve()!=a.output.resolve() and not a.output.exists()
 assert 0<=a.clearance_mm<=10
 bpy.ops.wm.open_mainfile(filepath=str(a.input))
 s=bpy.context.scene;rig=s.objects.get(a.rig);body=s.objects.get(a.body)
 assert rig and rig.type=='ARMATURE' and body and body.type=='MESH' and any(m.type=='ARMATURE' and m.object==rig for m in body.modifiers)
 props=[s.objects.get(n) for n in a.prop] if a.prop else [body]
 assert all(o and o.type=='MESH' for o in props)
 s.frame_set(a.frame);bpy.context.view_layer.update()
 if a.pose_only:
  # Snapshot the current evaluated transform, including the rig's animated object transform.
  # A new, static output copy is explicitly NOT an edited animation.
  world=rig.matrix_world.copy()
  poses={b.name:b.matrix_basis.copy() for b in rig.pose.bones}
  rig.animation_data_clear()
  rig.matrix_world=world
  for b in rig.pose.bones:b.matrix_basis=poses[b.name]
  bpy.context.view_layer.update()

 correction=None
 if a.wrist_out_mm:
  assert a.pose_only and a.side!='BOTH' and 0<a.wrist_out_mm<=10 and a.wrist_surface in [o.name for o in props]
  correction=move_wrist_away(rig,'L' if a.side=='LEFT' else 'R',s.objects[a.wrist_surface],a.wrist_out_mm)
 from angelo_agent import hand_grab_ops as H
 params={'mode':a.mode,'grip_style':'SURFACE','side':a.side,'start_from':'CURRENT','clearance':.02,'clearance_mm':a.clearance_mm,'unit_scale':s.unit_settings.scale_length,'shell_thickness':.35,'spread_to_fit':True,'open_factor':1.,'keyframe':not a.pose_only,'frame_start':None,'frame_end':None,'frame_step':1}
 if a.side!='BOTH':
  side='L' if a.side=='LEFT' else 'R'
  params['hand']='CC_Base_'+side+'_Hand'
  params['side']=None
  params['palm_normal']=palm_direction(rig,side)
 report={'input':str(a.input),'rig':rig.name,'body':body.name,'props':[x.name for x in props],'frame':a.frame,'native_solver':'angelo_agent.hand_grab_ops.execute_grab','mode':a.mode,'clearance_mm':a.clearance_mm,'success':False,'iClone_changed':False,'pose_only':a.pose_only,'wrist_correction':correction,'palm_normal':params.get('palm_normal')}
 try:
  start=time.perf_counter()
  result=H.execute_grab(s,bpy.context.view_layer,rig,body,props,params)
  report.update(success=True,elapsed_seconds=round(time.perf_counter()-start,3),result=result)
  a.output.parent.mkdir(parents=True,exist_ok=True)
  bpy.ops.wm.save_as_mainfile(filepath=str(a.output))
 except Exception as e:
  report.update(error=str(e),error_type=type(e).__name__,error_details=getattr(e,'details',None))
 finally:
  a.output.with_suffix('.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
  print('CONTACT_RESULT',json.dumps(report,ensure_ascii=False,default=str),flush=True)
 if not report['success']:raise RuntimeError('Native solver refused; no result applied or saved')
if __name__=='__main__':main()
