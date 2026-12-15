"""One-shot tabletop set on a known table, preserving surrounding shots."""
from pathlib import Path
import hashlib,math
def run(root,spec,R,window,target):
 from PySide2 import QtCore as C,QtWidgets as W
 plan=spec["native_tabletop_set"];sid=plan["shot"]
 if spec.get("_static_prop_shot")!=sid:raise ValueError("Exact scoped prop request required")
 sh,=[x for x in spec["shots"] if x["id"]==sid]
 lo,hi=sh["frames"]; G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
 old=G.GetTime();chosen=list(S.GetSelectedObjects());f=int(plan.get("frame",sum(sh["frames"])//2))
 if not lo<=f<=hi or fps.RoundFrameIndex(G.GetEndTime())!=spec["shots"][-1]["frames"][1]:
  raise ValueError("Native timeline does not match board")
 objs={str(p.GetName()):p for p in S.GetProps()}
 table=objs[plan["table"]];previous=objs[plan["previous"]]
 def pos(v):return [float(getattr(v,k)) for k in "xyz"]
 def bound(o):
  u,m,l=R.RVector3(),R.RVector3(),R.RVector3();o.GetBounds(u,m,l);return [pos(l),pos(u)]
 def seek(f):
  G.SetTime(T(f));G.ForceViewportUpdate()
  loop=C.QEventLoop();C.QTimer.singleShot(95,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
 def ok(status,why):
  if status is not None and status!=R.RStatus.Success:raise RuntimeError(why)
 def row(o):return {"id":str(o.GetID()),"name":str(o.GetName()),"bounds":bound(o),"origin":pos(o.WorldTransform().T()),"visible":bool(o.IsVisible(T(f)))}
 try:
  seek(f);cam=S.GetCurrentCamera()
  if not cam or str(cam.GetName())!=sid:raise RuntimeError("Switch does not show the requested camera")
  if plan["mode"]=="inspect":
   return {"status":"tabletop_measured","project":str(target),"shot":sid,"frame":f,"table":row(table),"existing_dishes":row(previous),
           "camera":{"xyz":pos(cam.WorldTransform().T()),"quaternion":[float(getattr(cam.WorldTransform().R(),a)) for a in "xyzw"]}}
  name=plan["name"]
  folder=(root/"deliverables"/spec["story"]).resolve()
  if plan["mode"]=="finish":
   if name not in sh["props"] or name not in objs:raise ValueError("Exact tabletop finish")
   ob=objs[name]
   if str(ob.GetID())!=plan["existing_id"]:raise ValueError("Tea service object changed")
   comp=ob.GetMaterialComponent(); meshes=list(ob.GetMeshNames()); values=plan["diffuse"]
   if len(meshes)!=1 or set(values)!={"Walnut_satin","Tangerine_peel"}:raise ValueError("Unexpected final palette scope")
   mesh=meshes[0]; matnames=list(comp.GetMaterialNames(mesh))
   if any(matnames.count(m)!=1 or len(rgb)!=3 or any(type(x) is not int or not 0<=x<=255 for x in rgb) for m,rgb in values.items()):
    raise ValueError("Exact finish materials required")
   def color(n):
    k=comp.GetDiffuseColor(mesh,n);return [int(k.Red()),int(k.Green()),int(k.Blue())]
   seek(0); result={}
   for n,rgb in values.items():
    prior=color(n);key=R.RKey();key.SetTime(T(0))
    ok(comp.AddDiffuseKey(key,mesh,n,R.RRgb(*(v/255 for v in rgb))),"Native texture tint not set")
    ob.Update();after=color(n)
    if any(abs(i-j)>1 for i,j in zip(rgb,after)):raise RuntimeError("Texture tint readback differs")
    result[n]={"before":prior,"after":after}
   path=(folder/plan["preview"]).resolve()
   if folder not in path.parents or path.suffix.lower()!=".png" or path.exists():raise ValueError("Fresh native still required")
   S.ClearSelectObjects();seek(f);G.RenderImage(str(path))
   if not path.is_file() or path.stat().st_size<100:raise RuntimeError("Native still was not written")
   return {"status":"tabletop_finish_verified","project":str(target),"shot":sid,"frame":f,"image":str(path),"native_prop":row(ob),"diffuse":result,"qa_pass":False}
  if plan["mode"]=="stills":
   path=(folder/plan["preview"]).resolve()
   if folder not in path.parents or path.suffix.lower()!=".png" or path.exists() or name not in objs or not objs[name].IsVisible(T(f)):raise ValueError("Verified set and a fresh preview path required")
   S.ClearSelectObjects();seek(f);G.RenderImage(str(path))
   if not path.is_file() or path.stat().st_size<100:raise RuntimeError("Native still was not written")
   return {"status":"tabletop_review_still","project":str(target),"shot":sid,"frame":f,"image":str(path),"native_prop":row(objs[name]),"qa_pass":False}
  if plan["mode"] not in ("place","adjust") or not name.startswith(sid+"_") or name not in sh["props"]:
   raise ValueError("Explicit planned table prop required")
  if str(table.GetID())!=plan["table_id"] or str(previous.GetID())!=plan["previous_id"]:
   raise RuntimeError("Table or existing plate identity changed")
  src=(root/plan["asset"]).resolve()
  if folder not in src.parents or src.suffix.lower()!=".fbx" or not src.is_file() or hashlib.sha256(src.read_bytes()).hexdigest()!=plan["sha256"]:
   raise ValueError("Explicit same-story FBX and checksum required")
  mn,mx=bound(table);center=plan["center_xy_cm"];dims=plan["dimensions_cm"]
  if len(center)!=2 or len(dims)!=3 or not all(math.isfinite(v) for v in center+dims) or not all(4<=d<=100 for d in dims):
   raise ValueError("Invalid tabletop assembly scale")
  if any(x-d/2<l+1.5 or x+d/2>h-1.5 for x,d,l,h in zip(center,dims,mn,mx)):
   raise ValueError("Tea set would overhang the tabletop")
  z=mx[2]+.025
  old_vis={i:bool(previous.IsVisible(T(i))) for i in (lo-1,lo,hi,hi+1)}
  before={str(x.GetID()) for x in S.GetProps()}
  new=[]; changed=False
  try:
   seek(0);S.ClearSelectObjects()
   if plan["mode"]=="place":
    if name in objs:raise RuntimeError("Tea service already present; inspect first")
    code=R.RFileIO.LoadFbxFile(str(src),R.EImportFbxOption_Prop,"","",True)
    W.QApplication.instance().processEvents()
    new=[x for x in S.GetProps() if str(x.GetID()) not in before]
    if len(new)!=1:raise RuntimeError("Expected one authored FBX mesh; got "+str(len(new)))
    a=new[0];a.SetName(name)
   else:
    a=objs[name]
    if str(a.GetID())!=plan["existing_id"]:raise RuntimeError("Existing exact set differs")
   ctrl=a.GetControl("Transform")
   if ctrl is None or str(a.GetName())!=name:raise RuntimeError("Native prop transform differs")
   def transform():
    t=R.RTransform();ctrl.GetValue(T(0),t);return t
   a.Update();G.ForceViewportUpdate()
   ql,qh=bound(a);actual=[y-x for x,y in zip(ql,qh)]
   if min(actual)<=0:raise RuntimeError("Imported FBX invalid size")
   ratio=max(dims)/max(actual)
   if not .005<ratio<150 or max(abs(u*ratio-v) for u,v in zip(actual,dims))>1.5:raise RuntimeError("Imported axes/scale differ "+str(actual))
   t=transform()
   for k in "xyz":setattr(t.S(),k,float(getattr(t.S(),k))*ratio)
   ctrl.SetValue(T(0),t);a.Update();G.ForceViewportUpdate()
   ql,qh=bound(a);origin=pos(t.T())
   delta=[center[0]-(ql[0]+qh[0])/2,center[1]-(ql[1]+qh[1])/2,z-ql[2]]
   t.T().x,t.T().y,t.T().z=[u+v for u,v in zip(origin,delta)]
   ctrl.SetValue(T(0),t);a.Update();G.ForceViewportUpdate()
   ql,qh=bound(a)
   if abs(ql[2]-z)>.25 or any(x<l or y>h for x,y,l,h in zip(ql[:2],qh[:2],mn[:2],mx[:2])):raise RuntimeError("Table contact or fit failed readback")
   if plan["mode"]=="place":
    changed=True
    for tick,show in [(0,False),(lo,True),(hi+1,False)]:
     ok(a.SetVisible(T(tick),show),"Tea service shot scope not set")
    ok(previous.SetVisible(T(lo),False),"Cannot hide empty plate for C05")
    ok(previous.SetVisible(T(hi+1),old_vis[hi+1]),"Cannot restore plate at next cut")
   v={str(i):{"tea":bool(a.IsVisible(T(i))),"old_plate":bool(previous.IsVisible(T(i)))} for i in (lo-1,lo,f,hi,hi+1)}
   if any(x["tea"]!=(lo<=int(i)<=hi) or x["old_plate"] for i,x in v.items() if lo<=int(i)<=hi):
    raise RuntimeError("In-shot placement or visibility not verified")
   if any(v[str(i)]!={"tea":False,"old_plate":old_vis[i]} for i in (lo-1,hi+1)):
    raise RuntimeError("Changed neighboring shot visibility")
   if not before<={str(x.GetID()) for x in S.GetProps()}:raise RuntimeError("Existing props missing")
   seek(f)
   return {"status":"tabletop_placed","project":str(target),"shot":sid,"frame":f,"table":row(table),"tea_service":row(a),"visibility":v,"contact_error_cm":round(bound(a)[0][2]-mx[2],4),"qa_pass":False}
  except Exception:
   if changed:
    for tick in (lo,hi+1):previous.SetVisible(T(tick),old_vis[tick])
   for a in new:
    if str(a.GetID()) not in before:S.RemoveObject(a)
   raise
 finally:
  G.SetTime(old);S.ClearSelectObjects()
  for o in chosen:S.SelectObject(o)
  G.ForceViewportUpdate()
