"""Replace one known failed external-motion trial using the standard iClone UI and existing importer.
Requires exact actor, clip topology, observed menu rectangle/point and timeline field.
Never remove Default clip; never replay an uncertain write; no saving or physical mouse.
"""
import argparse, ctypes as C, json, runpy, subprocess, sys, time, hashlib
from ctypes import wintypes as W
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ui=runpy.run_path(str(ROOT/'tools/motion_ai/ic_import_external.py'),run_name='ui_helpers')
def need(ok,msg):
 if not ok:raise RuntimeError(msg)
def read(a):
 return ui['cli']('scene_command',{'expected_scene':a.scene,'ops':['scene','props','cuts','actor_rig','camera_keys','accupose_ui','pose_controls']})
def check(a,d,clips):
 need(ui['normal'](d['scene']['title'])==ui['normal'](a.scene),'Wrong project')
 need(d['accupose_ui']['selected']==[{'name':a.actor,'object_id':a.object_id}],'Wrong selected actor')
 aa=[x for x in d['actor_rig'] if x['object_id']==a.object_id and x['name']==a.actor]
 need(len(aa)==1 and aa[0]['clips']==clips,'Actor clip topology differs')
 need([a.camera,a.frame] in d['cuts'],'Exact target cut not found')
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--scene',required=True);p.add_argument('--story',required=True);p.add_argument('--part',type=int,required=True)
 p.add_argument('--actor',required=True);p.add_argument('--object-id',required=True);p.add_argument('--camera',required=True);p.add_argument('--frame',type=int,required=True)
 p.add_argument('--base-clip',nargs=2,type=int,required=True);p.add_argument('--old-trial',nargs=2,type=int,required=True)
 p.add_argument('--fbx',type=Path,required=True);p.add_argument('--sha256',required=True)
 p.add_argument('--menu-rect',nargs=4,type=int,required=True);p.add_argument('--delete-point',nargs=2,type=int,required=True)
 p.add_argument('--frame-field',nargs=2,type=int,required=True);p.add_argument('--file-menu',nargs=2,type=int,required=True);p.add_argument('--review-frame',type=int,required=True);p.add_argument('--receipt',type=Path,required=True)
 a=p.parse_args();ui['check_writer']()
 fbx=a.fbx.resolve();need(fbx.is_file() and hashlib.sha256(fbx.read_bytes()).hexdigest()==a.sha256,'FBX missing or changed')
 need(a.old_trial[0]==a.frame and a.old_trial[1]>a.frame and a.base_clip[0]<a.frame,'Expected explicit trial inside original clip scope')
 old=[{'index':0,'frames':a.base_clip},{'index':1,'frames':a.old_trial}]
 d=read(a);check(a,d,old)
 mains=[h for h in ui['visible_windows']() if ui['normal'](ui['title'](h))==ui['normal'](a.scene)]
 need(len(mains)==1,'Ambiguous project window');main=mains[0];r=ui['rect'](main)
 menus=ui['popup_windows'](ui['pid'](main))
 need(len(menus)==1 and list(ui['rect'](menus[0]))==a.menu_rect,'Verified motion menu changed')
 x,y=a.delete_point;need(0<x<a.menu_rect[2]-a.menu_rect[0] and 0<y<a.menu_rect[3]-a.menu_rect[1],'Delete outside verified menu')
 ui['point_click'](menus[0],x,y);time.sleep(.3)
 after=read(a);check(a,after,old[:1])
 protected=lambda v: all(v[k]==d[k] for k in ('cuts','camera_keys','props')) and [x for x in v['actor_rig'] if x['object_id']!=a.object_id]==[x for x in d['actor_rig'] if x['object_id']!=a.object_id]
 need(protected(after),'Unrelated scene changed after deletion')
 print('OLD_TRIAL_REMOVED',a.old_trial,flush=True)
 # Use the observed native timeline frame field.
 u=C.windll.user32;u.SetProcessDPIAware();u.WindowFromPoint.argtypes=[W.POINT];u.WindowFromPoint.restype=W.HWND;u.PostMessageW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM]
 def seek(frame):
  ui['point_click'](main,*a.frame_field)
  p=W.POINT(r[0]+a.frame_field[0],r[1]+a.frame_field[1]);ch=u.WindowFromPoint(p);need(ui['pid'](ch)==ui['pid'](main),'Frame field obstructed')
  def key(k):
   sc=u.MapVirtualKeyW(k,0);u.PostMessageW(ch,0x100,k,1|(sc<<16));u.PostMessageW(ch,0x101,k,0xc0000001|(sc<<16));time.sleep(.02)
  key(35)
  for _ in range(7):key(8)
  for c in str(frame):u.PostMessageW(ch,0x102,ord(c),1);time.sleep(.02)
  key(13);time.sleep(.25)
  q=read(a);need(q['scene']['frame']==frame,'Native seek mismatch');return q
 before=seek(a.frame);check(a,before,old[:1])
 need(before['scene']['active_camera']==a.camera,'Camera differs at import cut')
 q=subprocess.run([sys.executable,'-I','-B',str(ROOT/'tools/motion_ai/ic_import_external.py'),'--scene',a.scene,'--story',a.story,'--part',str(a.part),'--actor',a.actor,'--object-id',a.object_id,'--camera',a.camera,'--frame',str(a.frame),'--fbx',str(fbx),'--sha256',a.sha256,'--stage','import','--point',*map(str,a.file_menu)],cwd=ROOT,capture_output=True,encoding='utf-8',errors='replace',timeout=24)
 print('IMPORT_EXIT',q.returncode,q.stdout[-1800:],q.stderr[-900:],flush=True)
 # Native import may succeed while helper observes a transient modal; no duplicate import.
 check_state=None
 for _ in range(4):
  try:
   check_state=read(a);break
  except Exception:time.sleep(.4)
 need(check_state is not None,'Import state uncertain; do not repeat')
 check(a,check_state,old);need(protected(check_state),'Unrelated scene changed after import')
 result=seek(a.review_frame);check(a,result,old);need(protected(result),'Protected scene differs')
 joints=next(x['joints'] for x in result['pose_controls']['actors'] if x['object_id']==a.object_id)
 row={'file':str(fbx),'sha256':a.sha256,'scene':result['scene'],'clips':next(x['clips'] for x in result['actor_rig'] if x['object_id']==a.object_id),'cuts':result['cuts'],'protected_camera_and_actor':True,'pose_cm':{k:joints[k]['world_cm'] for k in ('head','spine_1','spine_2','left_wrist','right_wrist')},'import_confirmed':True,'saved':False,'qa_pass':False}
 a.receipt.write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
 print('NATIVE_RETURN',json.dumps(row,ensure_ascii=False),flush=True)
if __name__=='__main__':
 try:main()
 except Exception as e:print('ABORT / RECONCILE',str(e),file=sys.stderr);sys.exit(2)
