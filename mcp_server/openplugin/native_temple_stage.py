"""Stage shot-specific Buddhist temple plate and real standing-wai avatars."""
from pathlib import Path
import json,hashlib,math
def apply_home_fill(root,spec,plan,R,window,target):
 from PySide2 import QtCore as C, QtWidgets as W
 G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
 shots={s["id"]:s for s in spec["shots"]}
 home=[s for s in shots.values() if s["scene"]=="บ้านนายบุญธรรม (ภายใน)"]
 if [s["id"] for s in home]!=["T1_C02","T1_C03","T1_C05","T1_C06","T1_C09"]:raise ValueError("Home cut scope changed")
 expected=[[s["id"],s["frames"][0]] for s in shots.values()]
 if [[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]!=expected:raise ValueError("Switch cuts changed")
 old=G.GetTime(); selected=list(S.GetSelectedObjects())
 def seek(f):
  G.SetTime(T(f));G.ForceViewportUpdate()
  loop=C.QEventLoop();C.QTimer.singleShot(105,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def xyz(v):return [float(getattr(v,k)) for k in "xyz"]
 def good(r,m):
  if r is not None and r!=R.RStatus.Success:raise RuntimeError(m)
 def all_lights():return {str(l.GetID()):l for l in S.FindObjects(R.EObjectType_Light)}
 live_lights=all_lights()
 if len(live_lights)!=4:raise RuntimeError("Expected three original lights plus the new native Point Light")
 matches=[o for o in selected if str(o.GetID()) in live_lights and hasattr(o,"SetRange") and str(o.GetName()).casefold().startswith("point")]
 if len(matches)!=1:raise RuntimeError("Select the new native Point Light")
 light=matches[0]
 existing={i:o for i,o in live_lights.items() if i!=str(light.GetID())}
 if {str(l.GetName()) for l in existing.values()}!={"Dir. Light","Dir. Light_0","T1_C08_Window_Light"}:raise RuntimeError("Original light set differs")
 light_name="T1_Home_Window_Fill"
 if any(o.GetName()==light_name for o in existing.values()):raise RuntimeError("Home fill already exists; inspect before retry")
 baseline=[]
 check=[0,631,632,1045,1470,1471,1810,1811,2128,2505,2506,2736,3019,3020,3616]
 def light_values(lights):
  return {i:[bool(o.GetActive()),round(float(o.GetMultiplier()),5),[int(getattr(o.GetColor(),k)()) for k in ("Red","Green","Blue")]] for i,o in lights.items()}
 for k in (0,632,1811,2736,3020):
  seek(k);baseline.append((k,light_values(existing)))
 folder=(root/"deliverables"/spec["story"]/("ท่อน"+str(spec["part"])+"_สตอรี่บอร์ด")).resolve()
 if not folder.is_dir():raise ValueError("Project evidence directory missing")
 name_set={"นายบุญธรรม · 40 ปี","นางสุนีย์ · 40 ปี"}
 actors=[a for a in S.GetAvatars() if str(a.GetName()) in name_set]
 if {str(a.GetName()) for a in actors}!=name_set:raise RuntimeError("Original C02 cast not verified")
 switches=[box for box in window.findChildren(W.QComboBox) if box.objectName()=="qtCameraSwitchAction" and box.isVisible()]
 if len(switches)!=1 or switches[0].findText("Switch")<0:raise RuntimeError("Native camera Switch selector unavailable")
 switches[0].setCurrentIndex(switches[0].findText("Switch"))
 W.QApplication.instance().processEvents()
 seek(838); cam=S.GetCurrentCamera()
 if str(cam.GetName())!="T1_C02":raise RuntimeError("Camera Switch must be active")
 cp=xyz(cam.WorldTransform().T())
 anchors=[xyz(next(b for b in a.GetSkeletonComponent().GetSkinBones() if str(b.GetName())=="CC_Base_Head").WorldTransform().T()) for a in actors]
 x,y,z=[sum(p[i] for p in anchors)/2 for i in range(3)]
 dx,dy=cp[0]-x,cp[1]-y; size=math.hypot(dx,dy)
 if not 25<size<1300:raise RuntimeError("Seated cast anchor out of expected camera space")
 dx/=size;dy/=size
 pos=[x+190*dx-65*dy,y+190*dy+65*dx,z+110]
 if not 0<z<250:raise RuntimeError("Invalid home fill elevation")
 created=[light]
 try:
  seek(0);S.ClearSelectObjects()
  light.SetName(light_name)
  ctrl=light.GetControl("Transform"); tr=R.RTransform(); ctrl.GetValue(T(0),tr)
  tr.T().x,tr.T().y,tr.T().z=pos;ctrl.SetValue(T(0),tr);ctrl.SetValue(old,tr);light.Update()
  good(light.SetColor(T(0),R.RRgb(1.,.96,.89)),"Fill color")
  good(light.SetMultiplier(T(0),1.45),"Fill multiplier")
  good(light.SetRange(T(0),695.),"Fill range")
  light.SetCastShadow(False)
  if hasattr(light,"SetInverseSquare"):light.SetInverseSquare(False)
  for k,v in ((0,False),(632,True),(1471,False),(1811,True),(2506,False),(2736,False),(3020,True)):
   good(light.SetActive(T(k),v),"Scope key")
  for k,values in baseline:
   seek(k)
   if light_values(existing)!=values:raise RuntimeError("Existing lighting changed at "+str(k))
  samples={}
  for k in check:
   seek(k); samples[str(k)]=bool(light.GetActive())
   if samples[str(k)]!=any(s["frames"][0]<=k<=s["frames"][1] for s in home):raise RuntimeError("Home light leaked at "+str(k))
  frames=[(s["id"],sum(s["frames"])//2) for s in home]+[("T1_C08",2736),("T1_C08",2877),("T1_C08",3019)]
  result=[]
  for s,k in frames:
   seek(k); camera=S.GetCurrentCamera()
   if str(camera.GetName())!=s:raise RuntimeError("Wrong live camera: "+str(k))
   p=folder/("ท่อน1 ตรวจแสงและซูม "+s+" เฟรม "+str(k)+".png")
   if p.exists():raise RuntimeError("Existing verified image, do not overwrite")
   S.ClearSelectObjects();G.RenderImage(str(p))
   if not p.is_file() or p.stat().st_size<1024:raise RuntimeError("No review image")
   result.append({"shot":s,"frame":k,"path":str(p),"focal_mm":float(camera.GetFocalLength(T(k))),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
  zoom=[i["focal_mm"] for i in result if i["shot"]=="T1_C08"]
  if not 34.9<zoom[0]<35.1 or not zoom[0]<zoom[1]<zoom[2] or not 37.2<zoom[2]<37.4:raise RuntimeError("Effective zoom is not monotonic: "+str(zoom))
  return {"status":"home_fill_applied","project":str(target),"point_light":light_name,"object_id":str(light.GetID()),"position_cm":pos,"active_samples":samples,"images":result,"cuts":expected,"qa_pass":False}
 except Exception:
  for o in created:S.RemoveObject(o)
  raise
 finally:
  G.SetTime(old);S.ClearSelectObjects()
  for o in selected:S.SelectObject(o)
  G.ForceViewportUpdate()

def dim_and_probe_traffic(root,spec,R,window,target):
 from PySide2 import QtCore as C
 G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
 old=G.GetTime()
 def seek(f):
  G.SetTime(T(f));G.ForceViewportUpdate()
  loop=C.QEventLoop();C.QTimer.singleShot(90,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def tf(o):
  v=o.WorldTransform();return {"pos":[float(getattr(v.T(),i)) for i in "xyz"],"q":[float(getattr(v.R(),i)) for i in "xyzw"],"scale":[float(getattr(v.S(),i)) for i in "xyz"]}
 def invoke(o,k,*a):
  try:return getattr(o,k)(*a)
  except (AttributeError,TypeError,RuntimeError):return None
 pre={str(x.GetName()):x for x in S.FindObjects(R.EObjectType_Light)}
 li=pre["T1_Home_Window_Fill"]
 cars={str(p.GetName()):p for p in S.GetProps() if str(p.GetName()) in {"C01_Coupe_Polished","C01_Return_Silver_Coupe"}}
 if len(cars)!=2:raise RuntimeError("Expected both production cars")
 frames=(0,90,130,170,185,192,210,250,305,348,448,455,491,498,576,631,632)
 sounds=[]; logs={}
 def bone_pack(p):
  sk=invoke(p,"GetSkeletonComponent")
  results={}
  if sk:
   results["methods"]=[q for q in dir(sk) if any(k in q for k in ("Bone","Clip")) and not q.startswith("_")]
   for method in ("GetSkinBones","GetMotionBones","GetPropBones"):
    bs=invoke(sk,method)
    if bs is not None:
     try:results[method]=[[str(b.GetName()),tf(b)] for b in bs]
     except (RuntimeError,TypeError):pass
  ch=invoke(p,"GetChildren")
  results["children"]=[] if ch is None else [[str(c.GetName()),type(c).__name__] for c in ch]
  results["methods"]=[q for q in dir(p) if any(k in q for k in ("Skeleton","Bone","Mesh","Clip","Child","Transform","Parent","Link")) and not q.startswith("_")]
  results["meshes"]=list(p.GetMeshNames())
  return results
 dst=(root/"deliverables"/spec["story"]/"ท่อน1_สตอรี่บอร์ด").resolve()
 if not dst.is_dir():raise ValueError("Evidence folder missing")
 try:
  seek(838)
  if not li.GetActive():raise RuntimeError("Fill is not active in the home shot")
  before=float(li.GetMultiplier())
  if not 1.44<before<1.46:raise RuntimeError("Unexpected prior intensity; preserve user change")
  li.SetMultiplier(T(0),.86)
  pics=[]
  for f in (838,1257,1969,2316,3318):
   seek(f)
   if not li.GetActive() or abs(float(li.GetMultiplier())-.86)>.005:raise RuntimeError("No scoped dimming at "+str(f))
   p=dst/("แสงบ้านลดลง เฟรม "+str(f)+".png")
   if p.exists():raise ValueError("Fresh QA file required")
   G.RenderImage(str(p))
   if not p.is_file():raise RuntimeError("No dimming evidence")
   pics.append(str(p))
  seek(185)
  if li.GetActive():raise RuntimeError("House light leaked outside")
  inventory={n:bone_pack(o) for n,o in cars.items()}
  sks={n:invoke(o,"GetSkeletonComponent") for n,o in cars.items()}
  for f in frames:
   seek(f);sample={}
   for n,p in cars.items():
    bs=invoke(sks[n],"GetSkinBones")
    sample[n]={"root":tf(p),"visible":bool(p.IsVisible(T(f))),"bones":{str(b.GetName()):tf(b) for b in bs} if bs is not None else {}}
   logs[str(f)]=sample
  return {"status":"home_light_dimmed_and_traffic_probed","project":str(target),"old_light":before,"new_light":.86,"images":pics,"traffic_shapes":inventory,"traffic_frames":logs,"qa_pass":False}
 except Exception:
  if "before" in locals():li.SetMultiplier(T(0),before)
  raise
 finally:
  G.SetTime(old);G.ForceViewportUpdate()

def apply_clinic_fill(root,spec,R,window,target):
 from PySide2 import QtCore as C
 G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
 old=G.GetTime();selected=list(S.GetSelectedObjects())
 lights={str(x.GetID()):x for x in S.FindObjects(R.EObjectType_PointLight)}
 candidates=[o for o in selected if str(o.GetID()) in lights and str(o.GetName()).lower().startswith("point")]
 if len(candidates)!=1:raise RuntimeError("Expected new selected point light")
 l=candidates[0]
 shots={s["id"]:s for s in spec["shots"]}; shot=shots["T1_C07"]; lo,hi=shot["frames"]
 if (lo,hi)!=(2506,2735) or "ห้องตรวจ" not in shot["scene"]:raise ValueError("Clinic scope changed")
 def seek(f):
  G.SetTime(T(f));G.ForceViewportUpdate();loop=C.QEventLoop();C.QTimer.singleShot(100,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def vec(v):return [float(getattr(v,k)) for k in "xyz"]
 try:
  seek(2620);cam=S.GetCurrentCamera()
  if str(cam.GetName())!="T1_C07":raise RuntimeError("Clinic not selected by Switch")
  live={str(o.GetName()):o for o in S.GetAvatars()};names=list(dict.fromkeys(e["actor"] for e in shot["acting"]))
  heads=[vec(next(b for b in live[n].GetSkeletonComponent().GetSkinBones() if str(b.GetName())=="CC_Base_Head").WorldTransform().T()) for n in names]
  cx,cy,cz=vec(cam.WorldTransform().T())
  mx,my,mz=[sum(p[i] for p in heads)/len(heads) for i in range(3)]
  if abs(cx-mx)>600 or abs(cy-my)>600:raise RuntimeError("Clinic actors not at expected position")
  x=.78*cx+.22*mx-58;y=.78*cy+.22*my;z=max(cz,mz)+119
  ctrl=l.GetControl("Transform");tr=R.RTransform();ctrl.GetValue(T(0),tr);tr.T().x,tr.T().y,tr.T().z=x,y,z
  l.SetName("T1_C07_Clinic_Fill");ctrl.SetValue(T(0),tr);ctrl.SetValue(old,tr);l.Update()
  l.SetColor(T(0),R.RRgb(.95,.97,1.))
  l.SetRange(T(0),560.);l.SetMultiplier(T(0),.73);l.SetCastShadow(False)
  if hasattr(l,"SetInverseSquare"):l.SetInverseSquare(False)
  oldf=fps.RoundFrameIndex(old)
  keys={0:False,lo-1:False,lo:True,hi+1:False,oldf:lo<=oldf<=hi}
  for f,v in sorted(keys.items()): l.SetActive(T(f),v)
  out=[];checked={}
  for f in (lo-1,lo,2620,hi,hi+1):
   seek(f);checked[str(f)]=bool(l.GetActive())
   if checked[str(f)]!=(lo<=f<=hi):raise RuntimeError("Light scope mismatch "+str(f))
   if not lo<=f<=hi:continue
   cur=S.GetCurrentCamera()
   fpath=root/"deliverables"/spec["story"]/"ท่อน1_สตอรี่บอร์ด"/("C07 แสงห้องตรวจและมุมซูม "+str(f)+".png")
   if fpath.exists() or str(cur.GetName())!="T1_C07":raise RuntimeError("Wrong camera or prior capture")
   S.ClearSelectObjects();G.RenderImage(str(fpath))
   out.append({"f":f,"path":str(fpath),"focal":float(cur.GetFocalLength(T(f))),"sha256":hashlib.sha256(fpath.read_bytes()).hexdigest()})
  if not out[0]["focal"]<out[1]["focal"]<out[2]["focal"]:raise RuntimeError("Lens does not move during clinic shot")
  return {"status":"clinic_fill_and_zoom_verified","project":str(target),"active":checked,"pictures":out,"light":str(l.GetName()),"qa_pass":False}
 except Exception:
  S.RemoveObject(l)
  raise
 finally:
  G.SetTime(old);S.ClearSelectObjects();G.ForceViewportUpdate()

def animate_c01_rolling_wheels(root,spec,R,window,target):
 from PySide2 import QtCore as C, QtWidgets as W
 G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
 old=G.GetTime()
 def seek(f):
  G.SetTime(T(f)); G.ForceViewportUpdate()
  loop=C.QEventLoop(); C.QTimer.singleShot(80,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def vec(v):return [float(getattr(v,x)) for x in "xyz"]
 def quat(v):return [float(getattr(v,x)) for x in "xyzw"]
 def mul(u,v):
  x,y,z,w=u;a,b,c,d=v
  return [w*a+x*d+y*c-z*b,w*b-x*c+y*d+z*a,w*c+x*b-y*a+z*d,w*d-x*a-y*b-z*c]
 def inv(q):return [-q[0],-q[1],-q[2],q[3]]
 def rot(q,v):return mul(mul(q,[*v,0.]),inv(q))[:3]
 def good(rc,m):
  if rc is not None and rc!=R.RStatus.Success:raise RuntimeError(m)
 folder=(root/"deliverables"/spec["story"]/"ท่อน1_สตอรี่บอร์ด"/"C01 car").resolve()
 source=json.loads((folder/"C01 Motion Tires.json").read_text(encoding="utf-8"))
 actual={str(p.GetName()):p for p in S.GetProps()}
 targets=[("C01_Coupe_Polished",90,306,"Blue",185),("C01_Return_Silver_Coupe",348,576,"Silver",491)]
 shot=spec["shots"][0]
 if shot["id"]!="T1_C01" or shot["frames"]!=[0,631] or int(6000/fps.TickPerFrame())!=60:raise RuntimeError("C01 timing differs")
 if any(k.startswith("T1_C01_Spin_") for k in actual):raise RuntimeError("Existing rolling setup; inspect, do not duplicate")
 for k,v in source.items():
  if k not in ("Tire1","Tire2","Tire3","Tire4") or not 32<v["radius_cm"]<36:raise ValueError("Unexpected wheel geometry")
  f=(folder/v["filename"]).resolve()
  if f.parent!=folder or f.suffix.lower()!=".fbx" or hashlib.sha256(f.read_bytes()).hexdigest()!=v["sha256"]:raise ValueError("Wheel geometry changed")
 setups=[]
 for name,beg,end,tag,middle in targets:
  car=actual[name]
  m=car.GetMaterialComponent()
  if not set(source)<=set(car.GetMeshNames()):raise ValueError("Wheel mesh identities changed")
  do={}
  for t in (beg,beg+((end-beg)//2),end):
   seek(t);a=car.WorldTransform();do[t]=(vec(a.T()),quat(a.R()))
  p0,q=do[beg];p1,qe=do[end];delta=[b-a for a,b in zip(p0,p1)];dist=math.dist(p0,p1)
  pred=[a+(b-a)*((end-beg)//2)/(end-beg) for a,b in zip(p0,p1)]
  if not 2400<dist<2700 or math.dist(pred,do[beg+(end-beg)//2][0])>2 or abs(sum(a*b for a,b in zip(q,qe)))<.9999:raise RuntimeError("Car route is no longer the measured linear native motion")
  along=rot(inv(q),delta)
  if along[1]>-.99*dist or abs(along[2])>2:raise RuntimeError("Wheel axle does not align with native heading")
  materials={k:[(m,v) for v in m.GetMaterialNames(k)] for k in source}
  setups.append((car,beg,end,tag,middle,p0,p1,q,dist,materials))
 created=[];hidden=[];read=[]
 def pose(root_pos,q,ofs,angle):
  return [a+b for a,b in zip(root_pos,rot(q,ofs))],mul(q,[math.sin(angle*.5),0.,0.,math.cos(angle*.5)])
 try:
  seek(0);S.ClearSelectObjects()
  for car,beg,end,tag,middle,p0,p1,q,dist,materials in setups:
   new_wheels=[]
   for k,v in source.items():
    known={str(p.GetID()) for p in S.GetProps()}
    R.RFileIO.LoadFbxFile(str(folder/v["filename"]),R.EImportFbxOption_Prop,"","",True)
    W.QApplication.instance().processEvents()
    fresh=[p for p in S.GetProps() if str(p.GetID()) not in known];created.extend(fresh)
    if len(fresh)!=1:raise RuntimeError("Expected one independently animatable wheel")
    w,=fresh;w.SetName("T1_C01_Spin_"+tag+"_"+k)
    hi,ce,lo=R.RVector3(),R.RVector3(),R.RVector3();w.GetBounds(hi,ce,lo)
    observed=[b-a for a,b in zip(vec(lo),vec(hi))]
    if any(abs(a-b)>3 for a,b in zip(observed,v["size_cm"])):raise RuntimeError("Wheel import size/axes changed: "+str(observed))
    x=w.GetControl("Transform");r=R.RTransform();x.GetValue(T(0),r)
    positions=sorted({0,beg,*range(beg,end+1,3),end,631})
    for f in positions:
     u=min(1.,max(0.,(f-beg)/(end-beg)))
     p,qr=pose([a+(b-a)*u for a,b in zip(p0,p1)],q,v["offset_cm"],dist*u/v["radius_cm"])
     r.T().x,r.T().y,r.T().z=p;r.R().x,r.R().y,r.R().z,r.R().w=qr
     x.SetValue(T(f),r);x.SetKeyTransition(T(f),R.ETransitionType_Linear,0.)
    good(w.SetVisible(T(0),True),"Wheel visibility start")
    good(w.SetVisible(T(632),False),"Wheel visibility end")
    w.Update();new_wheels.append((w,k,v,len(positions)))
   samples=[]
   for f in (middle,middle+1,middle+2,middle+3,middle+4,middle+5,middle+6,631,632):
    seek(f);ct=car.WorldTransform();observed=[]
    for w,k,v,keycount in new_wheels:
     wt=w.WorldTransform()
     if bool(w.IsVisible(T(f)))!=(f<632):raise RuntimeError("Wheel outside C01")
     pp,rq=pose(vec(ct.T()),quat(ct.R()),v["offset_cm"],dist*min(1.,max(0.,(f-beg)/(end-beg)))/v["radius_cm"])
     error=math.dist(pp,vec(wt.T()));qerr=abs(sum(a*b for a,b in zip(rq,quat(wt.R()))))
     if error>1.6 or qerr<.997:raise RuntimeError("Wheel position/spin mismatch "+k+" "+str((f,error,qerr)))
     local=mul(inv(quat(ct.R())),quat(wt.R()))
     observed.append({"name":k,"hub_error_cm":round(error,4),"local_quat":local,"keys":keycount})
    samples.append({"frame":f,"root_cm":vec(ct.T()),"wheels":observed})
   for j in range(1,7):
    s0,s1=samples[j-1],samples[j]
    d=math.dist(s0["root_cm"],s1["root_cm"])
    for w0,w1 in zip(s0["wheels"],s1["wheels"]):
     dr=mul(inv(w0["local_quat"]),w1["local_quat"]);a=math.degrees(2*math.atan2(dr[0],dr[3]));a=((a+180)%360)-180
     expected=math.degrees(d/source[w0["name"]]["radius_cm"])
     if abs(a-expected)>.9:raise RuntimeError("Native signed wheel step differs: "+str([a,expected]))
     w1["roll_degrees_in_frame"]=round(a,4)
   read.append({"car":str(car.GetName()),"path_frames":[beg,end],"distance_cm":dist,"samples":samples})
  seek(0)
  for car,_,_,_,_,_,_,_,_,materials in setups:
   for k,entries in materials.items():
    for m,n in entries:
     key=R.RKey();key.SetTime(T(0)); val=float(m.GetOpacity(k,n))
     hidden.append((m,k,n,val))
     good(m.AddOpacityKey(key,k,n,0.),"Cannot hide static wheel surface")
   car.Update()
  images=[]
  for f in (185,188,191,448,451,491):
   seek(f)
   if str(S.GetCurrentCamera().GetName())!="T1_C01":raise RuntimeError("Actual shot C01 required")
   dst=folder/("C01 ล้อหมุนจริง "+str(f)+".png")
   if dst.exists():raise RuntimeError("Capture file already exists")
   S.ClearSelectObjects();G.RenderImage(str(dst))
   if not dst.exists():raise RuntimeError("Actual C01 proof missing")
   images.append(str(dst))
  return {"status":"two_cars_verified_rolling","project":str(target),"checks":read,"images":images,"qa_pass":False}
 except Exception:
  for m,k,n,opacity in hidden:
   key=R.RKey();key.SetTime(T(0));m.AddOpacityKey(key,k,n,opacity)
  for p in created:S.RemoveObject(p)
  raise
 finally:
  G.SetTime(old);S.ClearSelectObjects();G.ForceViewportUpdate()

def apply_t2_house_block(root,spec,R,window,target):
 from PySide2 import QtCore as C, QtWidgets as W
 G,S=R.RGlobal,R.RScene; f=G.GetFps(); T=f.IndexedFrameTime
 old=G.GetTime(); last=f.RoundFrameIndex(G.GetEndTime())
 cams={str(c.GetName()):c for c in S.GetCameras()}
 expected=[("T2_C01",0),("T2_C03",856),("T2_C04",1486)]
 if spec["part"]!=2 or last!=3826 or not set(n for n,t in expected)<=set(cams):raise RuntimeError("Exact house scope only")
 if [[str(c.GetName()),int(i)] for c,i in S.GetSwitchCameraFrameIndexs(f)] not in ([],[list(v) for v in expected]):raise RuntimeError("Unrelated cut exists")
 a={str(x.GetName()):x for x in S.GetAvatars()}
 names=("นายบุญธรรม · 40 ปี","นางสุนีย์ · 40 ปี","เพื่อนบ้าน หญิง")
 paths=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"));base=Path(paths["MOTION"]).resolve()
 clips=["SitC01.iMotion","SitC02.iMotion","MSitC01.iMotion"]
 if any(n not in a for n in names) or not all((base/n).is_file() for n in clips):raise RuntimeError("Verified chair pose sources missing")
 def seek(n):
  G.SetTime(T(n));G.ForceViewportUpdate();loop=C.QEventLoop();C.QTimer.singleShot(100,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def rows(sk):
  return [(i,sk.GetClip(i),f.RoundFrameIndex(sk.GetClip(i).ClipTimeToSceneTime(T(0))),f.RoundFrameIndex(sk.GetClip(i).GetClipLength())) for i in range(sk.GetClipCount())]
 def verify_pose(obj):
  bone={str(x.GetName()):x for x in obj.GetSkeletonComponent().GetSkinBones()}
  def pos(k):
   t=bone["CC_Base_"+k].WorldTransform()
   return float(t.T().z)
  h,lf,rf=pos("Hip"),pos("L_Foot"),pos("R_Foot")
  dz=h-min(lf,rf)
  if not 29<dz<75:raise RuntimeError("Actual clip is not chair seated: "+str(dz))
  return {"hip_height_above_feet_cm":round(dz,2),"ankle_height_cm":[round(lf,2),round(rf,2)]}
 read=[]
 folder=(root/"deliverables"/spec["story"]/"ท่อน2_สตอรี่บอร์ด").resolve()
 try:
  for i,(name,fn) in enumerate(zip(names,clips)):
   actor=a[name];sk=actor.GetSkeletonComponent();before=rows(sk)
   known_source_load=(i==0 and len(before)==1 and before[0][2:]==(0,163))
   if not known_source_load:
    if len(before)!=1 or before[0][2:]!=(0,1):raise RuntimeError("Do not replace an existing body motion for "+name)
    seek(0);S.ClearSelectObjects();S.SelectObject(actor)
    status=R.RFileIO.LoadFile(str(base/fn));W.QApplication.instance().processEvents()
    if status!=R.RStatus.Success:raise RuntimeError("Chair source import failed: "+fn)
   selected=sk.GetClipByTime(T(0))
   if not selected:raise RuntimeError("No live chair pose")
   start=f.RoundFrameIndex(selected.ClipTimeToSceneTime(T(0)))
   if start!=0:raise RuntimeError("Chair pose start differs")
   seek(0);actor.Update()
   test=verify_pose(actor)
   selected.SetLength(T(1828))
   check=[]
   for tick in (0,150,1050,1700):
    seek(tick);actor.Update()
    current=sk.GetClipByTime(T(tick))
    if not current or f.RoundFrameIndex(current.ClipTimeToSceneTime(T(0)))!=0:raise RuntimeError("Pose does not span house block")
    check.append([tick,verify_pose(actor)])
   read.append({"actor":name,"source":fn,"frame0":test,"poses":check})
  G.SetEndTime(T(last));G.SetPreviewEndTime(T(last))
  for name,pos in expected:
   if not S.GetSwitchCameraFrameIndexs(f) or not any(c.GetName()==name and int(i)==pos for c,i in S.GetSwitchCameraFrameIndexs(f)):
    S.AddSwitchCameraKey(T(pos),cams[name])
  actual=[(str(c.GetName()),int(i)) for c,i in S.GetSwitchCameraFrameIndexs(f)]
  if actual!=expected:raise RuntimeError("House-only Switch differs")
  combo=[x for x in window.findChildren(W.QComboBox) if x.objectName()=="qtCameraSwitchAction" and x.isVisible()]
  if len(combo)!=1 or combo[0].findText("Switch")<0:raise RuntimeError("Switch selector unavailable")
  combo[0].setCurrentIndex(combo[0].findText("Switch"))
  images=[]
  for name,p in (("T2_C01",150),("T2_C03",1100),("T2_C04",1630)):
   S.ClearSelectObjects();seek(p)
   if str(S.GetCurrentCamera().GetName())!=name:raise RuntimeError("Selected live camera differs")
   img=folder/(name+" ฉากบ้าน iClone.png")
   if img.exists():raise RuntimeError("Fresh visual capture required")
   G.RenderImage(str(img));images.append(str(img))
  return {"status":"house_blocked_in","project":str(target),"act":read,"cuts":actual,"images":images,"qa_pass":False}
 finally:
  G.SetTime(old);S.ClearSelectObjects();G.ForceViewportUpdate()

def inspect_t2_house_seats(root,spec,R,window,target):
 from PySide2 import QtCore as C
 G,S=R.RGlobal,R.RScene;T=G.GetFps().IndexedFrameTime;old=G.GetTime()
 def seek(k):
  G.SetTime(T(k));G.ForceViewportUpdate();q=C.QEventLoop();C.QTimer.singleShot(110,q.quit);q.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def xyz(v):return [float(getattr(v,k)) for k in "xyz"]
 def bounds(o):
  hi,mid,lo=R.RVector3(),R.RVector3(),R.RVector3();o.GetBounds(hi,mid,lo)
  w=o.WorldTransform();return {"lo":xyz(lo),"mid":xyz(mid),"hi":xyz(hi),"pivot":xyz(w.T())}
 try:
  if G.IsPlaying():raise RuntimeError("Stop playback before measuring")
  rows=[]
  actors=[a for a in S.GetAvatars() if a.GetName() in ("นายบุญธรรม · 40 ปี","นางสุนีย์ · 40 ปี")]
  sofa,=[p for p in S.GetProps() if p.GetName()=="Luxury_Main_sofa"]
  if len(actors)!=2:raise RuntimeError("Expected both seated actors")
  for f in (0,150,310,856,1100,1485,1486,1630,1827):
   seek(f)
   props=bounds(sofa)
   row={"frame":f,"camera":S.GetCurrentCamera().GetName(),"sofa":props,"actors":{}}
   for a in actors:
    bones={o.GetName():o for o in a.GetSkeletonComponent().GetSkinBones()}
    row["actors"][a.GetName()]={k:[round(v,3) for v in xyz(bones["CC_Base_"+k].WorldTransform().T())] for k in ("Hip","L_Thigh","R_Thigh","L_Calf","R_Calf","L_Foot","R_Foot","L_ToeBase","R_ToeBase")}
   rows.append(row)
  return {"status":"house_leg_bounds_measured","samples":rows,"project":str(target),"measurement":"world-space bone centers and whole-sofa bounds in cm; no mesh intersection claim","qa_pass":False}

 finally:G.SetTime(old);G.ForceViewportUpdate()

def align_t2_house_seats(root,spec,R,window,target):
 from PySide2 import QtCore as C
 G,S=R.RGlobal,R.RScene;T=G.GetFps().IndexedFrameTime;old=G.GetTime()
 def seek(k):
  G.SetTime(T(k));G.ForceViewportUpdate();q=C.QEventLoop();C.QTimer.singleShot(100,q.quit);q.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def xyz(v):return [float(getattr(v,k)) for k in "xyz"]
 def size(o):
  hi,mid,lo=R.RVector3(),R.RVector3(),R.RVector3();o.GetBounds(hi,mid,lo)
  return [v-u for u,v in zip(xyz(lo),xyz(hi))]
 def hip(a):
  el=next(b for b in a.GetSkeletonComponent().GetSkinBones() if b.GetName()=="CC_Base_Hip")
  t=el.WorldTransform();return xyz(t.T())
 def ctrl(o):
  c=o.GetControl("Transform");t=R.RTransform();c.GetValue(T(0),t);return c,t
 props={p.GetName():p for p in S.GetProps()}
 a={p.GetName():p for p in S.GetAvatars()}
 need={"นายบุญธรรม · 40 ปี":[-125.,527.],"นางสุนีย์ · 40 ปี":[-64.,532.],"เพื่อนบ้าน หญิง":[-171.,331.]}
 expected={"นายบุญธรรม · 40 ปี":[-145.,559.],"นางสุนีย์ · 40 ปี":[-69.,548.],"เพื่อนบ้าน หญิง":[-198.,340.]}
 sofa=props["Luxury_Main_sofa"];chair=props["Luxury_Guest_armchair"]
 saved=[];results={}
 folder=root/"deliverables"/spec["story"]/"ท่อน2_สตอรี่บอร์ด"
 try:
  seek(150);base_width=size(sofa)[0]
  if not 180<base_width<186:raise RuntimeError("Sofa differs; do not rescale")
  for n in need:
   if math.dist(hip(a[n])[:2],expected[n])>.8:raise RuntimeError("Seat origin changed for "+n)
  c,t=ctrl(chair);before=xyz(t.T());saved.append((c,"position",before));t.T().x=-171.;t.T().y=331.;c.SetValue(T(0),t);chair.Update()
  for n,(x,y) in need.items():
   o=a[n];p=hip(o);c,t=ctrl(o);before=xyz(t.T()); saved.append((c,"position",before))
   t.T().x+=x-p[0];t.T().y+=y-p[1];c.SetValue(T(0),t);o.Update()
  seek(150);after=size(sofa)[0]
  if after<176:raise RuntimeError("Sofa did not widen: "+str(after))
  for n,xy in need.items():
   p=hip(a[n]);results[n]=p
   if math.dist(p[:2],xy)>2.:raise RuntimeError("Hip position differs: "+n)
  imgs=[]
  for n,k in (("T2_C01",150),("T2_C03",1100),("T2_C04",1630)):
   seek(k)
   if S.GetCurrentCamera().GetName()!=n:raise RuntimeError("Switch camera differs")
   S.ClearSelectObjects();p=folder/(n+" ฉากบ้านปรับสัมผัสเบาะ.png")
   if p.exists():raise RuntimeError("Fresh seat evidence required")
   G.RenderImage(str(p));imgs.append(str(p))
  return {"status":"house_seats_aligned","project":str(target),"width_cm":[base_width,after],"hips":results,"images":imgs,"qa_pass":False}
 except Exception:
  for c,m,v in reversed(saved):
   t=R.RTransform();c.GetValue(T(0),t);out=t.S() if m=="scale" else t.T()
   out.x,out.y,out.z=v;c.SetValue(T(0),t)
  raise
 finally:G.SetTime(old);G.ForceViewportUpdate()

def slim_t2_house(root,spec,R,window,target):
 G,S=R.RGlobal,R.RScene; f=G.GetFps();T=f.IndexedFrameTime
 a={str(x.GetName()):x for x in S.GetAvatars()}
 house=next(p for p in spec["work_segments"] if p["id"]=="2.1")
 keep={e["actor"] for sh in spec["shots"] if sh["id"] in house["shots"] for e in sh["acting"]}
 expected={"นางอุไร วัย 70","นายสมจิต วัย 40","นายสมจิต วัย 70 ซูบผอม"}
 if spec["part"]!=2 or set(a)-keep!=expected or len(keep)!=3:raise RuntimeError("House membership differs")
 cuts=[(str(c.GetName()),int(k)) for c,k in S.GetSwitchCameraFrameIndexs(f)]
 if cuts!=[("T2_C01",0),("T2_C03",856),("T2_C04",1486)]:raise RuntimeError("Preserve existing house Switch")
 for n in expected:
  o=a[n];sk=o.GetSkeletonComponent();t=o.WorldTransform()
  if t.T().x<30000 or sk.GetClipCount()!=1 or f.RoundFrameIndex(sk.GetClip(0).GetClipLength())!=1:raise RuntimeError("Unrelated changes on parked cast: "+n)
 for n in expected:S.RemoveObject(a[n])
 if {str(o.GetName()) for o in S.GetAvatars()}!=keep:raise RuntimeError("House cast slimming readback differs")
 return {"status":"house_only_cast","project":str(target),"house_cast":sorted(keep),"held_for_independent_hermitage":sorted(expected),"cuts":cuts,"qa_pass":False}


def apply_t2_road(root,spec,R,window,target):
 from PySide2 import QtCore as C,QtWidgets as W
 import story_command_bridge as bridge
 G,S=R.RGlobal,R.RScene; fps=G.GetFps();T=fps.IndexedFrameTime
 sh,=[x for x in spec["shots"] if x["id"]=="T2_C05"]
 segment,=[x for x in spec["work_segments"] if x["id"]=="2.2"]
 if spec["part"]!=2 or sh["frames"]!=[1828,2134] or segment["source_frames"]!=[0,306] or "ถนน" not in sh["scene"] or sh["acting"]:
  raise RuntimeError("Exact no-cast road worksheet required")
 observed={p.GetName() for p in S.GetProps()}
 expected={"Shadow Catcher","T2_C05_Road_Environment","T2_C05_Blue_Coupe",*["T2_C05_Roll_Tire"+str(i) for i in range(1,5)]}
 if not S.GetAvatars() and observed==expected and [(c.GetName(),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]==[("T2_C05",0)]:
  return repair_t2_road_body(root,spec,R,window,target)
 static=expected-{"T2_C05_Blue_Coupe"}|{"T2_C05_Static_Coupe"}
 cuts=[(c.GetName(),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]
 if not S.GetAvatars() and observed==static and cuts==[("T2_C05",0)]:
  return install_t2_road_surface(root,spec,R,window,target)
 if not S.GetAvatars() and observed==(static-{"T2_C05_Road_Environment"}|{"T2_C05_Road_Textured"}) and cuts==[("T2_C05",0)]:
  return install_t2_road_surface(root,spec,R,window,target,True)
 if not S.GetAvatars() and observed==(static-{"T2_C05_Road_Environment"}|{"T2_C05_Road_CC0_Trees"}) and cuts==[("T2_C05",0)]:
  return install_t2_road_surface(root,spec,R,window,target,"grove")
 if not S.GetAvatars() and observed==(static-{"T2_C05_Road_Environment"}|{"T2_C05_Road_Forest_Grove"}) and cuts==[("T2_C05",0)]:
  return install_t2_road_surface(root,spec,R,window,target,"plate4k")
 if not S.GetAvatars() and observed in ((static-{"T2_C05_Road_Environment"}|{"T2_C05_Road_Reference4K"}),(static-{"T2_C05_Road_Environment"}|{"T2_C05_Road_Reference4K","T2_C05_Distant_Forest_Wrap"})) and cuts==[("T2_C05",0)]:
  return finish_t2_road_look(root,spec,R,window,target)
 if S.GetAvatars() or any(p.GetName()!="Shadow Catcher" for p in S.GetProps()) or S.GetSwitchCameraFrameIndexs(fps) or G.IsPlaying():
  raise RuntimeError("Road project is not the blank isolated template")
 if abs(6000./fps.TickPerFrame()-60)>.001:raise RuntimeError("Road timeline must be 60 fps")
 folder=root/"deliverables"/spec["story"]/"ท่อน2_สตอรี่บอร์ด"/"2.2 ถนน"
 carfolder=root/"deliverables"/spec["story"]/"ท่อน1_สตอรี่บอร์ด"/"C01 car"
 wheels=json.loads((carfolder/"C01 Motion Tires.json").read_text(encoding="utf-8"))
 for name,w in wheels.items():
  file=carfolder/w["filename"]
  if name not in ("Tire1","Tire2","Tire3","Tire4") or not 32<w["radius_cm"]<36 or hashlib.sha256(file.read_bytes()).hexdigest()!=w["sha256"]:raise RuntimeError("Published wheel topology differs")
 if not (folder/"ถนนลูกเทวดา.fbx").is_file() or not (carfolder/"C01 Coupe Polished.fbx").is_file() or not bridge.camera_template().is_file():
  raise RuntimeError("Prepared road/car/camera assets are missing")
 def vec(v):return [float(getattr(v,k)) for k in "xyz"]
 def quat(v):return [float(getattr(v,k)) for k in "xyzw"]
 def qmul(a,b):return bridge.qmul(a,b)
 def rotate(q,v):return qmul(qmul(q,[*v,0.]),[-q[0],-q[1],-q[2],q[3]])[:3]
 def ok(v,m):
  if v is not None and v!=R.RStatus.Success:raise RuntimeError(m+": "+str(v))
 def wait(n=100):
  loop=C.QEventLoop();C.QTimer.singleShot(n,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def seek(f):G.SetTime(T(f));G.ForceViewportUpdate();wait()
 def load_prop(file,name):
  ids={str(p.GetID()) for p in S.GetProps()}
  R.RFileIO.LoadFbxFile(str(file),R.EImportFbxOption_Prop,"","",True)
  W.QApplication.instance().processEvents()
  new=[p for p in S.GetProps() if str(p.GetID()) not in ids]
  if len(new)!=1:raise RuntimeError("Expected one FBX prop for "+name+"; got "+str(len(new)))
  p,=new;p.SetName(name);return p
 def bounds(o):
  hi,ce,lo=R.RVector3(),R.RVector3(),R.RVector3();o.GetBounds(hi,ce,lo);return [vec(lo),vec(hi)]
 def key(o,f,pos,q):
  c=o.GetControl("Transform");tr=R.RTransform();c.GetValue(T(f),tr)
  tr.T().x,tr.T().y,tr.T().z=pos;tr.R().x,tr.R().y,tr.R().z,tr.R().w=q
  c.SetValue(T(f),tr);c.SetKeyTransition(T(f),R.ETransitionType_Linear,0.);o.Update()
 last=306; G.SetProjectLength(T(last+1));G.SetStartTime(T(0));G.SetEndTime(T(last));G.SetPreviewEndTime(T(last))
 seek(0);S.ClearSelectObjects()
 road=load_prop(folder/"ถนนลูกเทวดา.fbx","T2_C05_Road_Environment")
 rb=bounds(road)
 if rb[1][0]-rb[0][0]<14000:raise RuntimeError("Road FBX cm scale did not round-trip: "+str(rb))
 car=load_prop(carfolder/"C01 Coupe Polished.fbx","T2_C05_Blue_Coupe")
 if not set(wheels)<=set(car.GetMeshNames()):raise RuntimeError("Car wheel mesh identities changed")
 x0,x1,y=-750.,750.,-150.; distance=x1-x0; root_q=[0.,0.,math.sqrt(.5),math.sqrt(.5)]
 def xyz(f):return [x0+distance*(f/last),y,0.1]
 for f in (0,last):key(car,f,xyz(f),root_q)
 material=car.GetMaterialComponent(); actual={}
 for name,w in wheels.items():
  tire=load_prop(carfolder/w["filename"],"T2_C05_Roll_"+name)
  tb=bounds(tire)
  if any(abs((b-a)-v)>3 for a,b,v in zip(tb[0],tb[1],w["size_cm"])):raise RuntimeError("Wheel imported with wrong scale")
  offset=rotate(root_q,w["offset_cm"])
  for f in sorted({*range(0,last+1,3),last}):
   p=[a+b for a,b in zip(xyz(f),offset)];a=distance*(f/last)/w["radius_cm"]*.5
   key(tire,f,p,qmul(root_q,[math.sin(a),0.,0.,math.cos(a)]))
  for m in material.GetMaterialNames(name):
   k=R.RKey();k.SetTime(T(0));ok(material.AddOpacityKey(k,name,m,0.),"Hide static tire")
  actual[name]=tire
 car.Update()
 ids={str(x.GetID()) for x in S.GetCameras()};R.RFileIO.LoadFile(str(bridge.camera_template()));W.QApplication.instance().processEvents()
 new=[c for c in S.GetCameras() if str(c.GetID()) not in ids]
 if len(new)!=1:raise RuntimeError("Native camera import not unique")
 cam,=new;cam.SetName(sh["id"])
 read=bridge.set_camera_keys(R,cam,[{"frame":0,"position_cm":[-1170,-1140,205],"look_at_cm":[-640,-48,142],"focal_mm":35,"linear":True},{"frame":306,"position_cm":[-20,-1140,200],"look_at_cm":[665,-48,135],"focal_mm":35,"linear":True}],fps)
 S.AddSwitchCameraKey(T(0),cam)
 selector=[x for x in window.findChildren(W.QComboBox) if x.objectName()=="qtCameraSwitchAction" and x.isVisible()]
 if len(selector)!=1 or selector[0].findText("Switch")<0:raise RuntimeError("Native camera Switch unavailable")
 selector[0].setCurrentIndex(selector[0].findText("Switch"))
 samples=[];images=[]
 for f in (0,153,154,306):
  seek(f);ct=car.WorldTransform();got=vec(ct.T())
  if math.dist(xyz(f),got)>1.5 or str(S.GetCurrentCamera().GetName())!=sh["id"]:raise RuntimeError("Car or camera sampling mismatch "+str(f))
  row={"frame":f,"car_world_cm":got,"wheels":{}}
  for name,obj in actual.items():
   w=wheels[name];p=vec(obj.WorldTransform().T());q=quat(obj.WorldTransform().R())
   exp=[a+b for a,b in zip(got,rotate(root_q,w["offset_cm"]))]
   rad=distance*(f/last)/w["radius_cm"]*.5;rot=qmul(root_q,[math.sin(rad),0,0,math.cos(rad)])
   if math.dist(exp,p)>1.7 or abs(sum(a*b for a,b in zip(q,rot)))<.997:raise RuntimeError("Wheel motion readback mismatch: "+name)
   row["wheels"][name]={"hub_cm":p,"angle_deg":round(2*math.degrees(rad),3),"ground_clearance_cm":round(p[2]-w["radius_cm"],3)}
  samples.append(row)
  if f!=154:
   shot=folder/("C05 "+str(f)+".png")
   S.ClearSelectObjects();G.RenderImage(str(shot))
   if not shot.is_file():raise RuntimeError("Native visual frame not saved")
   images.append(str(shot))
 seek(153)
 return {"status":"road_c05_staged","project":str(target),"timeline":[0,306],"master_frames":[1828,2134],"camera":read,"samples":samples,"road_bounds_cm":rb,"images":images,"qa_pass":False}



def repair_t2_road_body(root,spec,R,window,target):
 from PySide2 import QtCore as C,QtWidgets as W
 G,S=R.RGlobal,R.RScene;T=G.GetFps().IndexedFrameTime
 folder=root/"deliverables"/spec["story"]/"ท่อน2_สตอรี่บอร์ด"/"2.2 ถนน"
 body=folder/"C05 Static Coupe Body.fbx"
 sky=Path(r"C:\Users\Public\Documents\Reallusion\Reallusion Templates\Set\Sky\Cloudy.iSky")
 if not body.is_file() or not sky.is_file():raise RuntimeError("Road body or day sky source absent")
 def seek(f):
  G.SetTime(T(f));G.ForceViewportUpdate()
  loop=C.QEventLoop();C.QTimer.singleShot(130,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def v(t):return [float(getattr(t,k)) for k in "xyz"]
 before={str(p.GetID()):p for p in S.GetProps()}
 bad,=[p for p in before.values() if p.GetName()=="T2_C05_Blue_Coupe"]
 seek(1);seek(0);check=R.RTransform();bc=bad.GetControl("Transform");bc.GetValue(T(0),check)
 if math.dist(v(check.T()),[-750,-150,.1])>.1 or math.dist(v(bad.WorldTransform().T()),v(check.T()))<100:
  raise RuntimeError("Do not replace a different existing car")
 S.ClearSelectObjects()
 R.RFileIO.LoadFbxFile(str(body),R.EImportFbxOption_Prop,"","",True)
 W.QApplication.instance().processEvents()
 new,=[p for p in S.GetProps() if str(p.GetID()) not in before]
 new.SetName("T2_C05_Static_Coupe")
 nc=new.GetControl("Transform");r=R.RTransform()
 for f,x in ((0,-750.),(306,750.)):
  nc.GetValue(T(f),r);r.T().x,r.T().y,r.T().z=x,-150.,.1;r.R().x,r.R().y,r.R().z,r.R().w=0.,0.,math.sqrt(.5),math.sqrt(.5)
  nc.SetValue(T(f),r);nc.SetKeyTransition(T(f),R.ETransitionType_Linear,0.)
 for f,x in ((1,-750.+1500/306),(153,0.),(306,750.)):
  seek(f)
  if math.dist(v(new.WorldTransform().T()),[x,-150.,.1])>1.5:raise RuntimeError("Static body root did not match tire path "+str(v(new.WorldTransform().T())))
 old_id=str(bad.GetID());S.RemoveObject(bad)
 if any(str(x.GetID())==old_id for x in S.GetProps()):raise RuntimeError("Defective imported car still remains")
 R.RFileIO.LoadFile(str(sky));W.QApplication.instance().processEvents()
 return review_t2_road(root,spec,R,window,target)


def install_t2_road_surface(root,spec,R,window,target,cc0=False):
 from PySide2 import QtWidgets as W
 G,S=R.RGlobal,R.RScene;T=G.GetFps().IndexedFrameTime
 folder=root/"deliverables"/spec["story"]/"ท่อน2_สตอรี่บอร์ด"/"2.2 ถนน"
 asset=folder/("ถนนลูกเทวดา - เซ็ตตามเรฟ.fbx" if cc0=="plate4k" else "ถนนลูกเทวดา - ป่าริมทาง.fbx" if cc0=="grove" else "ถนนลูกเทวดา - ต้นไม้ CC0.fbx" if cc0 else "ถนนลูกเทวดา - ผิวจริง.fbx")
 base=folder/("Textures 4K" if cc0=="plate4k" else "Textures"); refs=json.loads((base/"textures.json").read_text(encoding="utf-8"))
 want={"C05 road aggregate":"asphalt_02","C05 mottled roadside ground":"grass_ground","C05 gritty edge gravel":"grass_path_2","C05 scrub hills":"grass_ground"}
 for key in want.values():
  if not (base/refs[key]["Diffuse"]).is_file():raise RuntimeError("Verified photo texture missing")
 before={str(p.GetID()):p for p in S.GetProps()}
 old,=[p for p in before.values() if p.GetName()==("T2_C05_Road_Forest_Grove" if cc0=="plate4k" else "T2_C05_Road_CC0_Trees" if cc0=="grove" else "T2_C05_Road_Textured" if cc0 else "T2_C05_Road_Environment")]
 S.ClearSelectObjects();G.SetTime(T(0))
 R.RFileIO.LoadFbxFile(str(asset),R.EImportFbxOption_Prop,"","",True);W.QApplication.instance().processEvents()
 new,=[p for p in S.GetProps() if str(p.GetID()) not in before]
 new.SetName("T2_C05_Road_Reference4K" if cc0=="plate4k" else "T2_C05_Road_Forest_Grove" if cc0=="grove" else "T2_C05_Road_CC0_Trees" if cc0 else "T2_C05_Road_Textured")
 m=new.GetMaterialComponent();done=[];far=False
 for mesh in new.GetMeshNames():
  for mat in m.GetMaterialNames(mesh):
   ident=str(mat).lower().replace(" ","_")
   if cc0=="plate4k" and "c05_distant_woods_plate" in ident:
    k=R.RKey();k.SetTime(T(0));m.LoadImageToTexture(mesh,mat,R.EMaterialTextureChannel_Diffuse,str(folder/"C05 Forest Distant Plate.png"))
    m.AddSelfIlluminationKey(k,mesh,mat,76.);far=True
    continue
   hit=next((k for k in want if k.lower().replace(" ","_") in ident),None)
   if not hit:continue
   file=base/refs[want[hit]]["Diffuse"]
   if cc0 in ("grove","plate4k") and hit=="C05 scrub hills":
    k=R.RKey();k.SetTime(T(0));m.AddDiffuseKey(k,mesh,mat,R.RRgb(.12,.19,.098))
    done.append(hit);continue
   c=m.LoadImageToTexture(mesh,mat,R.EMaterialTextureChannel_Diffuse,str(file))
   if c is not None and c!=R.RStatus.Success:raise RuntimeError("Photographic diffuse not installed "+str(mat))
   k=R.RKey();k.SetTime(T(0))
   m.AddSpecularKey(k,mesh,mat,R.RRgb(.025,.025,.025))
   m.AddGlossinessKey(k,mesh,mat,3.)
   m.AddReflectionKey(k,mesh,mat,0.)
   for g,enum in (("Rough","EMaterialTextureChannel_Roughness"),):
    if g not in refs[want[hit]] or not hasattr(R,enum):continue
    ch=getattr(R,enum);c=m.LoadImageToTexture(mesh,mat,ch,str(base/refs[want[hit]][g]))
    if c is not None and c!=R.RStatus.Success:raise RuntimeError("Surface map not installed "+str(mat)+" "+g)
    if g=="nor_dx":
     k=R.RKey();k.SetTime(T(0));m.AddTextureWeightKey(k,mesh,mat,ch,23.)
   done.append(hit)
 if set(done)!=set(want):raise RuntimeError("Road material identities missing: "+str(done)+" "+str([(msh,list(m.GetMaterialNames(msh))) for msh in new.GetMeshNames()]))
 if cc0=="plate4k":
  if not far:raise RuntimeError("The scoped far plate was not applied")
  lights=[x for x in S.FindObjects(R.EObjectType_DirectionalLight)]
  lights.sort(key=lambda x:float(x.GetMultiplier()),reverse=True)
  for index,light in enumerate(lights):
   light.SetColor(T(0),R.RRgb(1.0,.94,.82) if index==0 else R.RRgb(.84,.87,.83))
   light.SetMultiplier(T(0),1.08 if index==0 else .23)
 old_id=str(old.GetID());S.RemoveObject(old)
 if any(str(p.GetID())==old_id for p in S.GetProps()):raise RuntimeError("Rejected block-in is still visible")
 new.Update()
 result=review_t2_road(root,spec,R,window,target)
 return {**result,"photo_texture_materials":done,"road_replaced":True}


def finish_t2_road_look(root,spec,R,window,target):
 import story_command_bridge as bridge
 from PySide2 import QtWidgets as W
 G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
 env,=[x for x in S.GetProps() if x.GetName()=="T2_C05_Road_Reference4K"]
 car,=[x for x in S.GetProps() if x.GetName()=="T2_C05_Static_Coupe"]
 cams=[c for c in S.GetCameras() if c.GetName()=="T2_C05"]
 if len(cams)!=1 or fps.RoundFrameIndex(G.GetEndTime())!=306:raise RuntimeError("Expected road timeline and Switch")
 k=R.RKey();k.SetTime(T(0))
 folder=root/"deliverables"/spec["story"]/"ท่อน2_สตอรี่บอร์ด"/"2.2 ถนน"
 known={str(p.GetID()):p for p in S.GetProps()}
 w=[p for p in known.values() if p.GetName()=="T2_C05_Distant_Forest_Wrap"]
 if not w:
  S.ClearSelectObjects();G.SetTime(T(0))
  R.RFileIO.LoadFbxFile(str(folder/"C05 Forest Wrap.fbx"),R.EImportFbxOption_Prop,"","",True);W.QApplication.instance().processEvents()
  w=[p for p in S.GetProps() if str(p.GetID()) not in known]
  if len(w)!=1:raise RuntimeError("One curved distant forest surround required")
  w[0].SetName("T2_C05_Distant_Forest_Wrap")
 wp,=w;wm=wp.GetMaterialComponent()
 for msh in wp.GetMeshNames():
  for mt in wm.GetMaterialNames(msh):
   status=wm.LoadImageToTexture(msh,mt,R.EMaterialTextureChannel_Diffuse,str(folder/"C05 Forest Distant Plate.png"))
   if status is not None and status!=R.RStatus.Success:raise RuntimeError("Distant forest texture load failed")
   wm.AddSelfIlluminationKey(k,msh,mt,88.);wm.AddSpecularKey(k,msh,mt,R.RRgb(0,0,0))
 wp.Update()
 m=env.GetMaterialComponent()
 for mesh in env.GetMeshNames():
  for mat in m.GetMaterialNames(mesh):
   ident=str(mat).lower().replace(" ","_")
   if "c05_scrub_hills" in ident:
    # The far extension replaces this exact base ridge; hide the old ridge's cutoff strip.
    m.AddOpacityKey(k,mesh,mat,0.)
   elif "c05_distant_woods_plate" in ident:
    m.AddOpacityKey(k,mesh,mat,0.)
   elif "c05_gritty_edge_gravel" in ident:
    m.AddDiffuseKey(k,mesh,mat,R.RRgb(.42,.36,.29))
   elif "c05_mottled_roadside_ground" in ident:
    m.AddDiffuseKey(k,mesh,mat,R.RRgb(.29,.37,.21))
 # A woodland HDR makes body/glass reflections share the actual scene palette.
 vis=G.GetVisualSettingComponent()
 hdr=Path(r"C:\\Users\\Public\\Documents\\Reallusion\\Reallusion Templates\\Media\\Texture\\HDRI\\Birchwood.hdr")
 if not hdr.is_file():raise RuntimeError("Woodland reflection asset unavailable")
 vis.SetIBLSyncSkyImage(False);vis.SetIBLSyncSkyOrientation(False)
 rc=vis.LoadIBLImage(str(hdr))
 if rc is not None and rc!=R.RStatus.Success:raise RuntimeError("Woodland reflection map did not load")
 vis.SetIBLEnable(True);vis.SetAmbientColor(R.RRgb(.12,.13,.11))
 lights=[l for l in S.FindObjects(R.EObjectType_Light) if "Directional" in type(l).__name__]
 if not lights:
  sun=Path(r"C:\\Users\\Public\\Documents\\Reallusion\\Reallusion Templates\\Stage\\Light\\Light_Directional 1.iLight")
  S.ClearSelectObjects();R.RFileIO.LoadFile(str(sun));W.QApplication.instance().processEvents()
  lights=[l for l in S.FindObjects(R.EObjectType_Light) if "Directional" in type(l).__name__]
 if not lights:raise RuntimeError("Native sun light is absent")
 lights.sort(key=lambda x:float(x.GetMultiplier()),reverse=True)
 for j,l in enumerate(lights):
  l.SetActive(T(0),True)
  l.SetColor(T(0),R.RRgb(1.,.95,.85) if j==0 else R.RRgb(.84,.87,.87))
  l.SetMultiplier(T(0),1.4 if j==0 else .19)
  l.SetCastShadow(j==0)
  if j==0:
   c=l.GetControl("Transform");tr=R.RTransform();c.GetValue(T(0),tr)
   tr.R().x,tr.R().y,tr.R().z,tr.R().w=bridge.look_rotation([-800,-300,1300],[0,0,0])
   c.SetValue(T(0),tr);l.Update()
 cm=car.GetMaterialComponent(); read_materials=[]
 for mesh in car.GetMeshNames():
  for mat in cm.GetMaterialNames(mesh):
   name=str(mat).lower()
   if name=="glass":
    cm.AddDiffuseKey(k,mesh,mat,R.RRgb(.033,.044,.045))
    cm.AddSpecularKey(k,mesh,mat,R.RRgb(.43,.48,.48));cm.AddGlossinessKey(k,mesh,mat,53.)
    cm.AddReflectionKey(k,mesh,mat,13.)
   if "carshellnew" in name:
    cm.AddDiffuseKey(k,mesh,mat,R.RRgb(.055,.105,.123))
    cm.AddSpecularKey(k,mesh,mat,R.RRgb(.32,.35,.34));cm.AddGlossinessKey(k,mesh,mat,44.)
    cm.AddReflectionKey(k,mesh,mat,11.)
   read_materials.append({"mesh":str(mesh),"material":str(mat)})
 # A lower, tighter camera suppresses the empty near shoulder, with mild distance separation.
 keys=[{"frame":0,"position_cm":[-1500,-1100,154],"look_at_cm":[-607,-130,113],"focal_mm":43,"linear":True},{"frame":306,"position_cm":[-38,-1100,156],"look_at_cm":[889,-127,113],"focal_mm":43,"linear":True}]
 reads=bridge.set_camera_keys(R,cams[0],keys,fps)
 dofs=[]
 for point,x in zip(keys,(-750.,750.)):
  q=R.RKey();q.SetTime(T(point["frame"]));q.SetTransitionType(R.ETransitionType_Linear)
  d=cams[0].GetDOFData();d.SetEnable(True);d.SetFocus(math.dist(point["position_cm"],[x,-150,80]));d.SetRange(550.)
  d.SetFarTransitionRegion(5200.);d.SetFarBlurScale(.11);d.SetNearTransitionRegion(900.);d.SetNearBlurScale(.06)
  rc=cams[0].AddDofKey(q,d)
  if rc is not None and rc!=R.RStatus.Success:raise RuntimeError("Camera DOF not applied")
  dofs.append([point["frame"],float(d.GetFocus())])
 env.Update();car.Update();G.ForceViewportUpdate()
 return {**review_t2_road(root,spec,R,window,target),"finish":"43mm 3D car, subdued teal paint, matching daylight and light background focus","camera_keys":reads,"depth_focus":dofs,"car_materials":read_materials}

def review_t2_road(root,spec,R,window,target):
 from PySide2 import QtCore as C
 import story_command_bridge as bridge
 G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
 folder=root/"deliverables"/spec["story"]/"ท่อน2_สตอรี่บอร์ด"/"2.2 ถนน"
 carfolder=root/"deliverables"/spec["story"]/"ท่อน1_สตอรี่บอร์ด"/"C01 car"
 refs=json.loads((carfolder/"C01 Motion Tires.json").read_text(encoding="utf-8"))
 props={p.GetName():p for p in S.GetProps()};car=props.get("T2_C05_Static_Coupe") or props["T2_C05_Blue_Coupe"]
 def v(t):return [float(getattr(t,k)) for k in "xyz"]
 def q(t):return [float(getattr(t,k)) for k in "xyzw"]
 def seek(f):
  G.SetTime(T(f));G.ForceViewportUpdate()
  loop=C.QEventLoop();C.QTimer.singleShot(125,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
 samples=[];shots=[]
 seek(12)
 for f in (0,153,154,306):
  seek(f)
  t=car.WorldTransform();ct=R.RTransform();car.GetControl("Transform").GetValue(T(f),ct)
  row={"frame":f,"camera":str(S.GetCurrentCamera().GetName()),"car_cm":v(t.T()),"car_control_cm":v(ct.T()),"wheels":{}}
  for name,w in refs.items():
   obj=props["T2_C05_Roll_"+name];t=obj.WorldTransform()
   row["wheels"][name]={"world_cm":v(t.T()),"q":q(t.R()),"ground_cm":v(t.T())[2]-w["radius_cm"]}
  samples.append(row)
  if f!=154:
   dst=folder/f"C05 {f}.png"
   S.ClearSelectObjects();G.RenderImage(str(dst))
   if dst.is_file():shots.append(str(dst))
 seek(153)
 return {"status":"road_native_review","project":str(target),"samples":samples,"images":shots,"qa_pass":False}

def run(root,spec,R,window,exact_part,fade):
 from PySide2 import QtCore as C,QtWidgets as W
 target=exact_part(root,spec,R,window)
 plan=spec["native_temple_stage"]
 if plan["mode"]=="dim_probe_traffic":return dim_and_probe_traffic(root,spec,R,window,target)
 if plan["mode"]=="clinic_fill":return apply_clinic_fill(root,spec,R,window,target)
 if plan["mode"]=="roll_c01":return animate_c01_rolling_wheels(root,spec,R,window,target)
 if plan["mode"]=="t2_house_block":return apply_t2_house_block(root,spec,R,window,target)
 if plan["mode"]=="t2_house_measure":return inspect_t2_house_seats(root,spec,R,window,target)
 if plan["mode"]=="t2_house_align":return align_t2_house_seats(root,spec,R,window,target)
 if plan["mode"]=="t2_house_slim":return slim_t2_house(root,spec,R,window,target)
 if plan["mode"]=="home_fill":return apply_home_fill(root,spec,plan,R,window,target)
 sid=plan["shot"]
 shot,=[s for s in spec["shots"] if s["id"]==sid]
 if sid!="T1_C08" or "โบสถ์" not in shot["scene"]:raise ValueError("Exact temple shot required")
 lo,hi=shot["frames"];G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
 if (lo,hi)!=(2736,3019) or fps.RoundFrameIndex(G.GetEndTime())!=spec["shots"][-1]["frames"][1]:raise ValueError("Timeline mismatch")
 old=G.GetTime();select=list(S.GetSelectedObjects())
 def xyz(v):return [float(getattr(v,k)) for k in "xyz"]
 def seek(f,obj=None):
  G.SetTime(T(f))
  if obj:obj.Update()
  G.ForceViewportUpdate()
  loop=C.QEventLoop();C.QTimer.singleShot(65,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def good(c,msg):
  if c is not None and c!=R.RStatus.Success:raise RuntimeError(msg)
 def move(o,p,yaw=None):
  ctl=o.GetControl("Transform");t=R.RTransform();ctl.GetValue(T(0),t)
  t.T().x,t.T().y,t.T().z=p
  if yaw is not None:
   theta=math.radians(yaw)*.5;t.R().x,t.R().y,t.R().z,t.R().w=0.,0.,math.sin(theta),math.cos(theta)
  ctl.SetValue(T(0),t);o.Update();G.ForceViewportUpdate()
  read=R.RTransform();ctl.GetValue(T(0),read)
  if math.dist(xyz(read.T()),p)>.1:raise RuntimeError("World placement readback differs")
 def scoped(o):
  for f,v in [(0,False),(lo,True),(hi+1,False)]:good(o.SetVisible(T(f),v),"Visibility key failed")
  out={str(f):bool(o.IsVisible(T(f))) for f in (lo-1,lo,(lo+hi)//2,hi,hi+1)}
  if any(v!=(lo<=int(f)<=hi) for f,v in out.items()):raise RuntimeError("Visibility leaks outside temple shot")
  return out
 filebase=(root/"deliverables"/spec["story"]).resolve()
 def asset(key,suffix):
  p=(root/plan[key]).resolve()
  if filebase not in p.parents or p.suffix.lower()!=suffix or not p.is_file():raise ValueError("Asset must come from the project")
  return p
 name=plan["prop"]
 if name not in shot["props"]:raise ValueError("Set is not declared in this shot")
 actors=lambda:{str(a.GetName()):a for a in S.GetAvatars()}
 props=lambda:{str(p.GetName()):p for p in S.GetProps()}
 if plan["mode"]=="contact":
  if name!="T1_C08_Contact_Shade" or name in props():raise ValueError("Unexpected contact decal")
  fbx=asset("fbx",".fbx");mask=asset("mask",".png")
  for item,field in ((fbx,"fbx_sha256"),(mask,"mask_sha256")):
   if hashlib.sha256(item.read_bytes()).hexdigest()!=plan[field]:raise ValueError("Asset checksum changed")
  images=[(f,(filebase/rel).resolve()) for f,rel in plan["previews"]]
  if [f for f,p in images]!=[lo,2877,hi] or any(filebase not in p.parents or p.exists() or p.suffix.lower()!=".png" for f,p in images):raise ValueError("Fresh scoped images only")
  created=[]
  try:
   seek(0);S.ClearSelectObjects();previous={str(o.GetID()) for o in S.GetProps()}
   R.RFileIO.LoadFbxFile(str(fbx),R.EImportFbxOption_Prop,"","",True);W.QApplication.instance().processEvents()
   created=[o for o in S.GetProps() if str(o.GetID()) not in previous]
   decal,=created;decal.SetName(name);move(decal,[31000.,0.,0.]);v=scoped(decal)
   u,c,l=R.RVector3(),R.RVector3(),R.RVector3();decal.GetBounds(u,c,l)
   if abs(u.x-l.x-647.)>3 or abs(u.y-l.y-267.)>3 or abs(u.z-.4)>.2:raise RuntimeError("Contact mesh scale/position differs: "+str([xyz(u),xyz(l)]))
   mc=decal.GetMaterialComponent();mn,=list(decal.GetMeshNames());mt,=list(mc.GetMaterialNames(mn));k=R.RKey();k.SetTime(T(0))
   good(mc.LoadImageToTexture(mn,mt,R.EMaterialTextureChannel_Opacity,str(mask)),"Contact opacity failed")
   good(mc.AddDiffuseKey(k,mn,mt,R.RRgb(.115,.073,.048)),"Contact tint failed")
   good(mc.AddSpecularKey(k,mn,mt,R.RRgb(0.,0.,0.)),"Contact matte failed")
   good(mc.AddSelfIlluminationKey(k,mn,mt,60.),"Contact intensity failed")
   decal.Update();S.ClearSelectObjects()
   for f,p in images:
    seek(f)
    if str(S.GetCurrentCamera().GetName())!=sid:raise RuntimeError("Actual Switch differs")
    G.RenderImage(str(p))
    if not p.is_file() or p.stat().st_size<1024:raise RuntimeError("No final preview")
   return {"status":"temple_contact_applied","project":str(target),"shot":sid,"decal":name,"object_id":str(decal.GetID()),"visible":v,"images":[[f,str(p)] for f,p in images],"qa_pass":False}
  except Exception:
   for o in created:S.RemoveObject(o)
   raise
  finally:
   G.SetTime(old);S.ClearSelectObjects()
   for o in select:S.SelectObject(o)
   G.ForceViewportUpdate()
 if plan["mode"]=="grade":
  people=[actors()[e["name"]] for e in plan["people"]]
  if [str(a.GetID()) for a in people]!=["2483424613376","2479035702784"]:raise ValueError("Only C08 duplicate cast")
  dep=props()["T1_C08_Temple_Depth"]; table=props()["T1_C08_Temple_Side_Table"]
  lights=[x for x in S.FindObjects(R.EObjectType_PointLight) if str(x.GetName())=="T1_C08_Window_Light" and str(x.GetID())=="2478326236416"]
  if str(dep.GetID())!="2479044425984" or str(table.GetID())!="2479044424448" or len(lights)!=1:raise ValueError("C08 set identity differs")
  light=lights[0]; active={}; samples=(lo-1,lo,2877,hi,hi+1)
  for f in samples:
   seek(f);active[str(f)]=bool(light.GetActive())
   if active[str(f)]!=(lo<=f<=hi) or any(bool(x.IsVisible(T(f)))!=(lo<=f<=hi) for x in people+[dep,table]):raise RuntimeError("Scope differs at "+str(f))
  fp=(filebase/plan["preview"]).resolve()
  if filebase not in fp.parents or fp.exists() or fp.suffix.lower()!=".png":raise ValueError("Fresh preview required")
  seek(2877)
  if str(S.GetCurrentCamera().GetName())!=sid:raise RuntimeError("C08 not selected by Switch")
  anchors=[xyz(a.WorldTransform().T()) for a in people]
  m=dep.GetMaterialComponent();mesh,=list(dep.GetMeshNames())
  if set(m.GetMaterialNames(mesh))!={"Temple_Back_Projected","Temple_Floor_Projected"}:raise ValueError("Projection materials changed")
  key=R.RKey();key.SetTime(T(0))
  def rgb(c):return [int(c.Red()),int(c.Green()),int(c.Blue())]
  materials=[]
  for a,factors in zip(people,[(1.,.98,.88),(.88,.96,.87)]):
   for c in a.GetClothes():
    ct=int(c.GetClotheType()); cname=str(c.GetName())
    if ct==int(R.EClotheType_Shoes) or not hasattr(c,"GetMaterialComponent"):continue
    cm=c.GetMaterialComponent()
    for mn in c.GetMeshNames():
     for mt in cm.GetMaterialNames(mn):
      before=rgb(cm.GetDiffuseColor(mn,mt))
      dest=[round(v*s) for v,s in zip(before,factors)]
      materials.append((a,cm,mn,mt,before,dest,cname))
  changed=[]
  old_pos=xyz(light.WorldTransform().T()); old_color=rgb(light.GetColor()); old_power=float(light.GetMultiplier()); old_range=float(light.GetRange())
  old_si={n:float(m.GetSelfIlluminationWeight(mesh,n)) for n in ("Temple_Back_Projected","Temple_Floor_Projected")}
  new_pos=[max(30465.,min(p[0] for p in anchors)-121.),min(p[1] for p in anchors)-107.,221.]
  try:
   seek(0)
   move(light,new_pos);good(light.SetRange(T(0),615.),"Window falloff")
   good(light.SetMultiplier(T(0),1.03),"Window strength")
   good(light.SetColor(T(0),R.RRgb(1.,.89,.76)),"Window tone")
   good(m.AddSelfIlluminationKey(key,mesh,"Temple_Back_Projected",max(0.,old_si["Temple_Back_Projected"]-4.)),"Back projection balance")
   good(m.AddSelfIlluminationKey(key,mesh,"Temple_Floor_Projected",max(0.,old_si["Temple_Floor_Projected"]-8.)),"Floor shadow balance")
   for a,cm,mn,mt,before,dest,cname in materials:
    changed.append((cm,mn,mt,before))
    good(cm.AddDiffuseKey(key,mn,mt,R.RRgb(*(v/255 for v in dest))),"Could not tint "+mt)
    a.Update()
   dep.Update();seek(2877);S.ClearSelectObjects();G.ForceViewportUpdate()
   G.RenderImage(str(fp))
   if not fp.is_file() or fp.stat().st_size<1024:raise RuntimeError("No grade preview")
   final_si={n:float(m.GetSelfIlluminationWeight(mesh,n)) for n in old_si}
   color_info=[{"cloth":cname,"material":mt,"before":before,"after":rgb(cm.GetDiffuseColor(mn,mt))} for a,cm,mn,mt,before,dest,cname in materials]
   observed={"position":xyz(light.WorldTransform().T()),"range":float(light.GetRange()),"strength":float(light.GetMultiplier()),"color":rgb(light.GetColor())}
   for f in samples:
    seek(f)
    if bool(light.GetActive())!=active[str(f)]:raise RuntimeError("Light activation changed")
   return {"status":"temple_grade_applied","project":str(target),"shot":sid,"frame":2877,"image":str(fp),"light":observed,"old_light":{"position":old_pos,"range":old_range,"strength":old_power,"color":old_color},"light_active":active,"projection_before":old_si,"projection_after":final_si,"materials":color_info,"qa_pass":False}
  except Exception:
   seek(0);move(light,old_pos);light.SetRange(T(0),old_range);light.SetMultiplier(T(0),old_power)
   light.SetColor(T(0),R.RRgb(*(v/255 for v in old_color)))
   for n,v in old_si.items():m.AddSelfIlluminationKey(key,mesh,n,v)
   for cm,mn,mt,before in reversed(changed):cm.AddDiffuseKey(key,mn,mt,R.RRgb(*(v/255 for v in before)))
   raise
  finally:
   G.SetTime(old);S.ClearSelectObjects()
   for o in select:S.SelectObject(o)
   G.ForceViewportUpdate()
 if plan["mode"]=="window_finish":
  lights=list(S.FindObjects(R.EObjectType_PointLight))
  cand=[l for l in select if str(l.GetID()) in {str(i.GetID()) for i in lights} and "Point" in str(l.GetName())]
  if len(cand)!=1:
   raise RuntimeError("Expected the newly created Point Light selection: "+str([[str(l.GetName()),str(l.GetID())] for l in lights])+" selected "+str([str(l.GetName()) for l in select]))
  light=cand[0]; light.SetName("T1_C08_Window_Light")
  seek(0);move(light,[30604.,555.,217.])
  light.SetRange(T(0),775.);light.SetMultiplier(T(0),.81);light.SetColor(T(0),R.RRgb(1.,.88,.73))
  light.SetCastShadow(True)
  if hasattr(light,"SetInverseSquare"):light.SetInverseSquare(False)
  for f,k in ((0,False),(lo,True),(hi+1,False)):good(light.SetActive(T(f),k),"Window light activation")
  active={}
  for f in (lo-1,lo,hi,hi+1):
   seek(f);active[str(f)]=bool(light.GetActive())
   if active[str(f)]!=(lo<=f<=hi):raise RuntimeError("Window light leaked beyond C08")
  dep=props()[plan["prop_update_names"][0]]
  if str(dep.GetID())!=plan["depth_expected_id"]:raise ValueError("Depth shell changed")
  seek(0);mc=dep.GetMaterialComponent();mesh,=list(dep.GetMeshNames());fmat,=[m for m in mc.GetMaterialNames(mesh) if "Floor" in m]
  k=R.RKey();k.SetTime(T(0));good(mc.AddSelfIlluminationKey(k,mesh,fmat,66.),"Adjust floor light response")
  female=plan["people"][1];a=actors()[female["name"]]
  if str(a.GetID())!=female["id"]:raise ValueError("Only the separated C08 duplicate may be adjusted")
  move(a,female["revised_position"],143.)
  sk=a.GetSkeletonComponent();clip=sk.GetClipByTime(T(lo))
  if not clip:raise RuntimeError("No seated clip")
  start=fps.RoundFrameIndex(clip.ClipTimeToSceneTime(T(0)))
  def end(c):return fps.RoundFrameIndex(c.ClipTimeToSceneTime(T(0)))+fps.RoundFrameIndex(c.GetClipLength())
  if end(clip)>hi+1:
   good(sk.BreakClip(T(hi+1)),"Cannot isolate seated hold tail")
   tail=sk.GetClipByTime(T(hi+1))
   if tail and fps.RoundFrameIndex(tail.ClipTimeToSceneTime(T(0)))==hi+1:sk.DeleteClip(tail)
   clip=sk.GetClipByTime(T(lo))
  if not clip or abs(end(clip)-(hi+1))>2:raise RuntimeError("Seated hold boundary differs")
  frame=2877
  seek(frame);S.ClearSelectObjects()
  fp=(filebase/plan["finished_preview"]).resolve()
  if filebase not in fp.parents or fp.exists():raise ValueError("Fresh measured preview required")
  G.RenderImage(str(fp))
  if not fp.is_file() or fp.stat().st_size<100:raise RuntimeError("Final preview missing")
  seek(lo)
  return {"status":"temple_window_proof","project":str(target),"shot":sid,"image":str(fp),"light":{"name":str(light.GetName()),"id":str(light.GetID()),"active":active,"range_cm":float(light.GetRange())},"female_clip_span":[start,end(clip)],"qa_pass":False}
 if plan["mode"]=="revise":
  return revise_stage(root,spec,plan,shot,R,window,target,G,S,fps,T,seek,move,scoped,good,asset,xyz)
 if plan["mode"]=="probe_sit":
  wanted={"นั่งไหว้พระ.rlMotion","นั่งไหว้.rlMotion","นั่งสมาธิไหว้.rlMotion"}
  base=Path(json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))["MOTION"]).resolve()
  result=[]
  actlist=[]
  for q in window.findChildren(W.QAction):
   txt=q.text().replace("&","").strip()
   if "light" in txt.lower() and q.isEnabled() and (len(txt)<35):actlist.append(txt)
  try:
   for entry in plan["people"]:
    a=actors()[entry["name"]]
    if str(a.GetID())!=entry["id"]:raise RuntimeError("Temple actor identity differs")
    sk=a.GetSkeletonComponent();original=sk.GetClipCount()
    bones={str(b.GetName())[8:]:b for b in sk.GetSkinBones() if str(b.GetName()).startswith("CC_Base_")}
    keys=("Hip","L_Hand","R_Hand","L_Foot","R_Foot","L_Calf","R_Calf")
    side=(math.cos(math.radians(entry["yaw_deg"])),math.sin(math.radians(entry["yaw_deg"])))
    for file in entry["candidates"]:
     path=(base/file).resolve()
     if file not in wanted or base not in path.parents or not path.is_file():raise ValueError("Existing seated wai motion file required")
     f=400;seek(f,a);S.ClearSelectObjects();S.SelectObject(a)
     if sk.GetClipByTime(T(f)) is not None:raise RuntimeError("Probe range already has a clip")
     good(R.RFileIO.LoadFile(str(path)),"Seated File Import failed")
     cl=sk.GetClipByTime(T(f))
     if not cl or fps.RoundFrameIndex(cl.ClipTimeToSceneTime(T(0)))!=f:raise RuntimeError("Seated probe did not start at selected frame")
     try:
      raw=fps.RoundFrameIndex(cl.GetClipLength());rows=[]
      for proportion in (.04,.16,.30,.45,.62,.78,.91):
       offset=max(3,min(raw-3,round(proportion*raw)));seek(f+offset,a);k={n:xyz(bones[n].WorldTransform().T()) for n in keys}
       hip=k["Hip"]; feet=[k["L_Foot"],k["R_Foot"]]
       scored={"offset":offset,"hip_cm":round(hip[2]-min(p[2] for p in feet),2),"feet_z_cm":[round(p[2],2) for p in feet],
          "wrist_gap_cm":round(math.dist(k["L_Hand"],k["R_Hand"]),2),
          "wrist_height":round((k["L_Hand"][2]+k["R_Hand"][2])*.5-hip[2],2),
          "ankles_side_cm":[round((p[0]-hip[0])*side[0]+(p[1]-hip[1])*side[1],2) for p in feet],
          "knees_side_cm":[round((k[n][0]-hip[0])*side[0]+(k[n][1]-hip[1])*side[1],2) for n in ("L_Calf","R_Calf")]}
       rows.append(scored)
      result.append({"actor":entry["name"],"file":file,"duration":raw,"samples":rows})
     finally:
      sk.DeleteClip(cl)
      if any(fps.RoundFrameIndex(sk.GetClip(i).ClipTimeToSceneTime(T(0)))==f for i in range(sk.GetClipCount())):
       raise RuntimeError("Test clip did not clear from the isolated character")
   return {"status":"temple_seated_probe","project":str(target),"results":result,"light_actions":sorted(set(actlist)),
      "clothes":[{"actor":e["name"],"items":[[str(c.GetName()),int(c.GetClotheType())] for c in actors()[e["name"]].GetClothes()]} for e in plan["people"]]}
  finally:
   G.SetTime(old);S.ClearSelectObjects()
   for o in select:S.SelectObject(o)
   G.ForceViewportUpdate()
 if plan["mode"]=="stills":
  if name not in props() or any(x["name"] not in actors() for x in plan["people"]):raise ValueError("Stage incomplete")
  out=[]
  try:
   S.ClearSelectObjects()
   for frame,rel in plan["previews"]:
    p=(filebase/rel).resolve()
    if not lo<=frame<=hi or filebase not in p.parents or p.suffix.lower()!=".png" or p.exists():raise ValueError("Exact stage still only")
    seek(frame)
    if str(S.GetCurrentCamera().GetName())!=sid:raise RuntimeError("Switch is not on temple")
    G.RenderImage(str(p))
    if not p.is_file() or p.stat().st_size<100:raise RuntimeError("Temple still not written")
    out.append(str(p))
   return {"status":"temple_stills","project":str(target),"shot":sid,"images":out,"qa_pass":False}
  finally:
   G.SetTime(old);G.ForceViewportUpdate()
 if plan["mode"]!="stage" or name in props():raise ValueError("Plan or stage identity changed")
 fbx=asset("fbx",".fbx");plate=asset("plate",".png");mask=asset("shadow",".png")
 if hashlib.sha256(fbx.read_bytes()).hexdigest()!=plan["fbx_sha256"]:raise ValueError("FBX checksum differs")
 cfg=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"));drive=Path(cfg["DRIVE"]).resolve()
 motion_root=Path(cfg["MOTION"]).resolve();mot=(motion_root/plan["motion"]).resolve()
 if motion_root not in mot.parents or mot.suffix.lower()!=".rlmotion" or not mot.is_file():raise ValueError("Existing standing-wai clip required")
 declared={x["actor"] for x in shot["acting"]}
 prepared=[]
 for entry in plan["people"]:
  orig,n=entry["source_actor"],entry["name"]
  value=spec["cast_delivery_sources"][orig]
  path=(drive/value[8:]).resolve()
  if n not in declared or n in actors() or (drive/spec["story"]).resolve() not in path.parents or not path.is_file() or path.suffix.lower()!=".iavatar":
   raise ValueError("Use the exact local variants, as separate temple cast")
  prepared.append((entry,path))
 created=[];placed=[]
 try:
  seek(0);S.ClearSelectObjects()
  before={str(p.GetID()) for p in S.GetProps()}
  ok=R.RFileIO.LoadFbxFile(str(fbx),R.EImportFbxOption_Prop,"","",True);W.QApplication.instance().processEvents()
  new=[p for p in S.GetProps() if str(p.GetID()) not in before];created.extend(new)
  if len(new)!=1:raise RuntimeError("Expected one temple plane prop")
  prop=new[0];prop.SetName(name);move(prop,[31000.,0.,0.]);v= scoped(prop)
  u,c,l=R.RVector3(),R.RVector3(),R.RVector3();prop.GetBounds(u,c,l);box=[xyz(l),xyz(u)]
  if abs(box[1][1]-1000)>3 or abs((box[1][0]-box[0][0])-1031.65)>6:raise RuntimeError("Temple plate scale/axes differ "+str(box))
  mc=prop.GetMaterialComponent();mn,=list(prop.GetMeshNames());material=list(mc.GetMaterialNames(mn))
  bg,=[x for x in material if "Temple" in x]
  shadow,=[x for x in material if "Shadow" in x]
  key=R.RKey();key.SetTime(T(0))
  good(mc.LoadImageToTexture(mn,bg,R.EMaterialTextureChannel_Diffuse,str(plate)),"Cannot load clean temple plate")
  good(mc.AddSelfIlluminationKey(key,mn,bg,100.),"Cannot preserve the plate's light")
  good(mc.LoadImageToTexture(mn,shadow,R.EMaterialTextureChannel_Opacity,str(mask)),"Cannot load contact shade")
  good(mc.AddSpecularKey(key,mn,shadow,R.RRgb(0.,0.,0.)),"Cannot mute contact decal reflection")
  prop.Update()
  for entry,path in prepared:
   seek(0);S.ClearSelectObjects();before={str(x.GetID()) for x in S.GetAvatars()}
   status=R.RFileIO.LoadFile(str(path));W.QApplication.instance().processEvents()
   new=[x for x in S.GetAvatars() if str(x.GetID()) not in before];created.extend(new)
   if len(new)!=1:raise RuntimeError("Exact temple avatar did not load")
   a=new[0];a.SetName(entry["name"])
   move(a,entry["position_cm"],entry["yaw_deg"]);vis=scoped(a)
   sk=a.GetSkeletonComponent()
   bones={str(b.GetName())[8:]:b for b in sk.GetSkinBones() if str(b.GetName()).startswith("CC_Base_")}
   req=("Hip","L_Hand","R_Hand","L_Foot","R_Foot")
   if any(x not in bones for x in req):raise RuntimeError("Standing/wai contact bones missing")
   def import_at(frame):
    seek(frame,a);S.ClearSelectObjects();S.SelectObject(a)
    good(R.RFileIO.LoadFile(str(mot)),"Standing wai File Import failed")
    cl=sk.GetClipByTime(T(frame))
    if not cl or fps.RoundFrameIndex(cl.ClipTimeToSceneTime(T(0)))!=frame:raise RuntimeError("Standing wai clip start differs")
    return cl,fps.RoundFrameIndex(cl.GetClipLength())
   def score(f):
    seek(f,a);b={k:xyz(bones[k].WorldTransform().T()) for k in req}
    dz=(b["L_Hand"][2]+b["R_Hand"][2])*.5-b["Hip"][2]
    w=math.dist(b["L_Hand"],b["R_Hand"]);z=min(b["L_Foot"][2],b["R_Foot"][2]);hip=b["Hip"][2]-z
    return {"wrist_gap_cm":round(w,2),"wrist_above_hip_cm":round(dz,2),"standing_height_cm":round(hip,2),"ankle_delta_cm":round(abs(b["L_Foot"][2]-b["R_Foot"][2]),2)}
   test=580;cl,duration=import_at(test)
   if duration<100:raise RuntimeError("Standing clip too short")
   # Read at most fifteen poses, favor the longest stable hold rather than cuff/face guesses.
   usable=min(duration-4,840); stride=max(12,usable//15)
   metrics={f:score(test+f) for f in range(4,usable,stride)}
   def valid(q):return q["wrist_gap_cm"]<25 and q["wrist_above_hip_cm"]>17 and q["standing_height_cm"]>68 and q["ankle_delta_cm"]<14
   streak=[];runs=[]
   for f,m in metrics.items():
    if valid(m):streak.append(f)
    elif streak:runs.append(streak);streak=[]
   if streak:runs.append(streak)
   sk.DeleteClip(cl)
   if not runs:raise RuntimeError("Standing wai file did not produce palms-up standing: "+str(metrics))
   segment=max(runs,key=len);offset=max(0,segment[0]-2)
   usable_clip=min(duration-offset,segment[-1]-offset+stride//2)
   if usable_clip<45:raise RuntimeError("Standing wai hold too short")
   frames=hi-lo+1; pace=min(1.,usable_clip/(frames+15))
   t0=lo-round(offset/pace)-2; cl,duration=import_at(t0)
   cl.SetSpeed(pace)
   # Artist requested quiet wai. Author only style handles, never overlap with an animation on other avatars.
   tail=t0+fps.RoundFrameIndex(cl.GetClipLength())
   if tail<hi+1:raise RuntimeError("Pose won't cover the shot")
   checked={str(f):score(f) for f in (lo+8,(lo+hi)//2,hi-8)}
   if not all(valid(m) for m in checked.values()):raise RuntimeError("Standing wai failed at requested frames: "+str(checked))
   placed.append({"name":entry["name"],"object_id":str(a.GetID()),"clip_span":[t0,tail],"pace":pace,"standing_wai":checked,"visibility":vis})
  seek(lo)
  return {"status":"temple_staged","project":str(target),"shot":sid,"plate":name,"plate_bounds_cm":box,"plate_visibility":v,"actors":placed,"qa_pass":False}
 except Exception:
  for o in reversed(created):
   S.RemoveObject(o)
  raise
 finally:
  G.SetTime(old);S.ClearSelectObjects()
  for o in select:S.SelectObject(o)
  G.ForceViewportUpdate()


def revise_stage(root,spec,plan,shot,R,window,target,G,S,fps,T,seek,move,scoped,good,asset,xyz):
 from PySide2 import QtWidgets as W
 from pathlib import Path
 lo,hi=shot["frames"];orig_time=G.GetTime();orig_len=G.GetProjectLength();orig_end=G.GetEndTime()
 S.ClearSelectObjects();props=lambda:{str(o.GetName()):o for o in S.GetProps()}
 faces={str(a.GetName()):a for a in S.GetAvatars()}
 before_lights={str(x.GetID()) for x in S.FindObjects(R.EObjectType_Light)}
 old_name=plan["prop"];old_plate=props()[old_name]
 depth_name,table_name=plan["prop_update_names"];keys=set(shot["props"])
 if old_name not in keys or set((depth_name,table_name))-keys or depth_name in props() or table_name in props():raise ValueError("Unique declared C08 relief set needed")
 validated=[]
 for kind,name in (("depth",depth_name),("table",table_name)):
  p=asset(kind,".fbx");expected=plan[kind+"_sha256"]
  if hashlib.sha256(p.read_bytes()).hexdigest()!=expected:raise ValueError("Changed C08 geometry")
  validated.append((kind,name,p))
 normal=asset("normal",".png");plate=asset("plate",".png")
 cfg=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"));motionroot=Path(cfg["MOTION"]).resolve()
 for entry in plan["people"]:
  actor=faces[entry["name"]];source=(motionroot/entry["sit"]).resolve()
  if str(actor.GetID())!=entry["id"] or motionroot not in source.parents or not source.is_file():raise ValueError("Only the established C08 copies and checked poses")
 created=[];cast_readout=[];stage_result=[]
 def capture(path,frame):
  fp=(root/"deliverables"/spec["story"]/path).resolve()
  if not lo<=frame<=hi or (root/"deliverables"/spec["story"]).resolve() not in fp.parents or fp.exists():raise ValueError("Fresh shot review only")
  S.ClearSelectObjects();seek(frame)
  if str(S.GetCurrentCamera().GetName())!=shot["id"]:raise RuntimeError("Actual Switch camera differs")
  G.RenderImage(str(fp))
  if not fp.is_file() or fp.stat().st_size<100:raise RuntimeError("No C08 preview")
  return str(fp)
 try:
  for kind,name,path in validated:
   seek(0);S.ClearSelectObjects();existing={str(o.GetID()) for o in S.GetProps()}
   R.RFileIO.LoadFbxFile(str(path),R.EImportFbxOption_Prop,"","",True)
   W.QApplication.instance().processEvents()
   new=[o for o in S.GetProps() if str(o.GetID()) not in existing];created.extend(new)
   if len(new)!=1:raise RuntimeError("Expected one native "+kind)
   ob=new[0];ob.SetName(name);move(ob,[31000.,0.,0.] if kind=="depth" else [31247.,752.,0.],None if kind=="depth" else 0.)
   show=scoped(ob)
   m=ob.GetMaterialComponent();mesh,=list(ob.GetMeshNames())
   if kind=="depth":
    for n in m.GetMaterialNames(mesh):
     if "Projected" not in n:continue
     key=R.RKey();key.SetTime(T(0))
     good(m.LoadImageToTexture(mesh,n,R.EMaterialTextureChannel_Diffuse,str(plate)),"Cannot project the approved temple image")
     good(m.LoadImageToTexture(mesh,n,R.EMaterialTextureChannel_Normal,str(normal)),"Cannot load floor/wall normal map")
     good(m.AddTextureWeightKey(key,mesh,n,R.EMaterialTextureChannel_Normal,33.),"Cannot set relief strength")
     good(m.AddSelfIlluminationKey(key,mesh,n,88. if "Back" in n else 76.),"Projection tone protection failed")
     good(m.AddSpecularKey(key,mesh,n,R.RRgb(.095,.083,.065)),"Projection specular failed")
   if kind=="table":
    for n in m.GetMaterialNames(mesh):
     if "grain" in n:
      k=R.RKey();k.SetTime(T(0));good(m.AddDiffuseKey(k,mesh,n,R.RRgb(.85,.76,.65)),"Teak tone failed")
   ob.Update()
   stage_result.append({"name":name,"id":str(ob.GetID()),"visible":show,"materials":list(m.GetMaterialNames(mesh))})
  for e in plan["people"]:
   a=faces[e["name"]];sk=a.GetSkeletonComponent();seek(0,a)
   move(a,e["revised_position"],e["revised_yaw"])
   shoe_scope=[]
   for c in a.GetClothes():
    if int(c.GetClotheType())!=int(R.EClotheType_Shoes):continue
    mc=c.GetMaterialComponent()
    for mesh in c.GetMeshNames():
     for mt in mc.GetMaterialNames(mesh):
      k=R.RKey();k.SetTime(T(0));good(mc.AddOpacityKey(k,mesh,mt,0.),"Hide only the C08 copy's shoes")
      shoe_scope.append(str(c.GetName()))
   for i in range(sk.GetClipCount()-1,-1,-1):
    c=sk.GetClip(i)
    if fps.RoundFrameIndex(c.ClipTimeToSceneTime(T(0)))!=0:sk.DeleteClip(c)
   start=e["start"];seek(start,a);S.ClearSelectObjects();S.SelectObject(a)
   good(R.RFileIO.LoadFile(str(motionroot/e["sit"])),"Seated Wai File Import failed")
   clip=sk.GetClipByTime(T(start))
   if not clip or fps.RoundFrameIndex(clip.ClipTimeToSceneTime(T(0)))!=start:raise RuntimeError("Seated clip start differed")
   n=fps.RoundFrameIndex(clip.GetClipLength())
   if n<hi+1-start:raise RuntimeError("Clip does not cover this short temple insert")
   good(clip.SetLength(T(hi+1-start)),"Could not trim the seated clip to its shot")
   for f in (lo+10,lo+100,hi-8):
    seek(f,a)
    if not a.IsVisible(T(f)):raise RuntimeError("Unexpected actor visibility")
   cast_readout.append({"name":e["name"],"id":e["id"],"source":e["sit"],"frames":[start,hi],
                       "tracked_clip_end":start+fps.RoundFrameIndex(clip.GetClipLength()),"hidden_shoe_materials":sorted(set(shoe_scope))})
  if fps.RoundFrameIndex(G.GetEndTime())!=fps.RoundFrameIndex(orig_end):
   G.SetProjectLength(orig_len);G.SetEndTime(orig_end)
  light_detail={"status":"native_action_not_found"}
  actions=[]
  for q in window.findChildren(W.QAction):
   t=q.text().replace("&","").strip().lower()
   if t in ("point light","pointlight","point","spot light","spotlight") and q.isEnabled() and not q.isCheckable():actions.append(q)
  if len(actions)==1:
   try:
    seek(lo);actions[0].trigger();W.QApplication.instance().processEvents()
    lights=list(S.FindObjects(R.EObjectType_Light));unique=[x for x in lights if str(x.GetID()) not in before_lights]
    if len(unique)==1 and before_lights<={str(x.GetID()) for x in lights} and hasattr(unique[0],"SetRange"):
     l=unique[0];l.SetName("T1_C08_Window_Sun");move(l,[30580.,576.,228.])
     l.SetRange(T(0),750.)
     l.SetColor(T(0),R.RRgb(1.,.87,.70))
     l.SetMultiplier(T(0),.64)
     if hasattr(l,"SetCastShadow"):l.SetCastShadow(True)
     for f,v in [(0,False),(lo,True),(hi+1,False)]:l.SetActive(T(f),v)
     seek(lo)
     light_detail={"status":"window_light_staged","name":str(l.GetName()),"active":bool(l.GetActive()),"range_cm":float(l.GetRange())}
   except Exception as e: light_detail={"status":"light_not_verified","issue":str(e)}
  ok=old_plate.SetVisible(T(lo),False);good(ok,"Cannot hide former flat plate")
  img=capture(plan["revision_preview"],2877)
  return {"status":"temple_revised","project":str(target),"shot":shot["id"],"objects":stage_result,"cast":cast_readout,
          "native_light":light_detail,"image":img,"qa_pass":False}
 except Exception:
  for o in reversed(created):S.RemoveObject(o)
  old_plate.SetVisible(T(lo),True)
  raise
 finally:
  G.SetTime(orig_time);G.ForceViewportUpdate()
