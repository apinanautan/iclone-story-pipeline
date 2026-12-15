"""Existing Story Tools: scoped silent background pedestrians for an insert."""
import json, math
from pathlib import Path

def vec(v, keys="xyz"):
    return [float(getattr(v,k)) for k in keys]

def run(root,spec,R,window,exact_part,fade):
    target=exact_part(root,spec,R,window)
    plan=spec["native_insert_walk"]
    mode=plan["mode"]
    if mode not in ("inspect","apply","seek","retime","continuous","preload","lead","stills","compare_import","apply_verified_import"): raise ValueError("Unknown insert walk mode")
    shot,=[s for s in spec["shots"] if s["id"]==plan["shot"]]
    lo,hi=shot["frames"]
    G,S=R.RGlobal,R.RScene
    fps=G.GetFps(); T=fps.IndexedFrameTime
    if fps.RoundFrameIndex(G.GetEndTime())!=spec["shots"][-1]["frames"][1] or abs(6000/fps.TickPerFrame()-spec["fps"])>.01:
        raise ValueError("Timeline differs from board")
    if mode=="apply_verified_import":
        return apply_verified_import(root,spec,plan,shot,R,G,S,fps,T,target,fade)
    if mode=="compare_import":
        return compare_import(root,spec,plan,shot,R,G,S,fps,T,target)
    if not lo<=fps.RoundFrameIndex(G.GetTime())<=hi: raise ValueError("Select exact insert first")
    cam=S.GetCurrentCamera()
    if not cam or str(cam.GetName())!=plan["shot"]: raise ValueError("Switch must show the insert")
    ct=cam.WorldTransform(); ap=cam.GetAperture(0.,0.)
    oldtime=G.GetTime()
    if mode=="stills":
        from PySide2 import QtCore as C
        folder=root/"deliverables"/spec["story"]/("ท่อน"+str(spec["part"])+"_สตอรี่บอร์ด")
        fs=plan["frames"]
        if not folder.is_dir() or len(fs)>4 or any(type(f) is not int or not lo<=f<=hi for f in fs):
            raise ValueError("Invalid scoped visual evidence")
        output=[]
        try:
            S.ClearSelectObjects()
            for f in fs:
                path=folder/(shot["id"]+" pedestrians review "+str(f)+".png")
                if path.exists():raise ValueError("Do not replace a previous still")
                G.SetTime(T(f));G.ForceViewportUpdate()
                loop=C.QEventLoop();C.QTimer.singleShot(150,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
                if fps.RoundFrameIndex(G.GetTime())!=f or str(S.GetCurrentCamera().GetName())!=shot["id"]:
                    raise RuntimeError("Wrong audit frame or camera")
                G.RenderImage(str(path))
                if not path.exists() or path.stat().st_size<100:raise RuntimeError("No native review image")
                output.append(str(path))
            return {"status":"insert_stills","images":output,"qa_pass":False}
        finally:
            G.SetTime(oldtime);G.ForceViewportUpdate()
    if mode=="seek":
        f=plan["frame"]
        if type(f) is not int or not lo<=f<=hi:raise ValueError("Review frame outside card")
        G.SetTime(T(f));G.ForceViewportUpdate()
        return {"status":"insert_seek","frame":f,"project":str(target),"shot":shot["id"]}
    if mode=="inspect":
        return {"status":"insert_walk_view","project":str(target),"camera":{"position_cm":vec(ct.T()),"rotation":vec(ct.R(),"xyzw"),
            "aov":float(cam.GetAngleOfView(oldtime)),"aperture":[float(ap[1]),float(ap[2])],"fit":int(cam.GetFitFovType())},
            "props":[{"name":str(o.GetName()),"position_cm":vec(o.WorldTransform().T())} for o in S.GetProps() if math.dist(vec(o.WorldTransform().T()),vec(ct.T()))<3000]}
    if mode=="preload":
        cfg=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
        mr=Path(cfg["MOTION"]).resolve()
        objs={str(a.GetName()):a for a in S.GetAvatars()}
        results=[]
        for d in plan["people"]:
            a=objs[d["name"]]
            if str(a.GetID())!=d["expected_id"]:raise ValueError("Exact draft actor mismatch")
            for v in d["candidates"]:
                p=(mr/v).resolve()
                if mr not in p.parents or not p.is_file() or p.suffix.lower() not in (".rlmotion",".imotion"):raise ValueError("Invalid motion source")
                t=R.RTime();status=R.RFileIO.PreLoadMotion(str(p),a,t)
                results.append({"name":d["name"],"path":str(p),"frames":t.ToFloat()/fps.TickPerFrame(),"ok":status==R.RStatus.Success})
        return {"status":"insert_preload","candidates":results}
    if mode=="lead":
        return lead(root,spec,plan,shot,R,G,S,fps,T,oldtime,target,fade)
    if mode=="continuous":
        return continuous(plan,shot,R,G,S,fps,T,oldtime,target)
    names={x["actor"] for x in shot["acting"] if x.get("visible") and x.get("body_mode")=="motion" and not x.get("face_required")}
    rows=plan["people"]
    if len(rows) not in (2,3) or {x["name"] for x in rows}!=names or len(names)!=len(rows):
        raise ValueError("Exact silent insert cast must match board")
    if any(x["actor"] in names for s in spec["shots"] if s is not shot for x in s["acting"]):
        raise ValueError("Background actor may not be shared between shots")
    original={str(a.GetID()) for a in S.GetAvatars()}
    existing={str(a.GetName()):a for a in S.GetAvatars() if str(a.GetName()) in names}
    if mode=="apply" and existing:raise ValueError("Inspect existing extras; do not duplicate")
    if mode=="retime" and set(existing)!=names:raise ValueError("Exact insert actors missing")
    cfg=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
    drive=Path(cfg["DRIVE"]).resolve()
    actor_root=(drive/spec["story"]).resolve()
    motion_root=Path(cfg["MOTION"]).resolve()
    checked=[]
    for d in rows:
        name=d["name"]; decl=spec["cast_delivery_sources"][name]
        if not decl.startswith("{DRIVE}/"):raise ValueError("Declared Drive actor required")
        src=(drive/decl[8:]).resolve(); mot=Path(d["motion"]).resolve()
        if actor_root not in src.parents or src.stem!=name or src.suffix.lower()!=".iavatar" or not src.is_file():
            raise ValueError("Invalid existing background avatar "+name)
        if motion_root not in mot.parents or mot.suffix.lower() not in (".rlmotion",".imotion") or not mot.is_file():
            raise ValueError("Invalid existing motion "+name)
        start,limit=d["start"],d["max_end"]
        startp,to=d["start_cm"],d["toward_cm"]
        if type(start) is not int or type(limit) is not int or not lo<=start<limit<=hi+1 or limit-start<36:
            raise ValueError("Invalid insert clip timing")
        if any(len(p)!=3 or any(not math.isfinite(v) for v in p) or math.dist(p,vec(ct.T()))>4500 for p in (startp,to)) or math.hypot(to[0]-startp[0],to[1]-startp[1])<20:
            raise ValueError("Invalid measured insert placement")
        if mode=="retime":
            a=existing[name]; sk=a.GetSkeletonComponent(); prior=d["previous"]
            clip=sk.GetClipByTime(T(prior[0]))
            if str(a.GetID())!=d["expected_id"] or sk.GetClipCount()!=2:
                raise ValueError("Original draft actor no longer matches")
            settled=sk.GetClipByTime(T(start))
            if settled and [fps.RoundFrameIndex(settled.ClipTimeToSceneTime(T(0))),fps.RoundFrameIndex(settled.GetClipLength())]==[start,limit-start]:
                if not a.IsVisible(T(start)) or not a.IsVisible(T(limit-1)) or a.IsVisible(T(start-1)) or a.IsVisible(T(limit)):
                    raise ValueError("Previously retimed walk visibility differs")
                continue
            if not clip or [fps.RoundFrameIndex(clip.ClipTimeToSceneTime(T(0))),fps.RoundFrameIndex(clip.GetClipLength())]!=prior:
                raise ValueError("Original draft walk no longer matches")
            if not .65<=prior[1]/(limit-start)<=1.:raise ValueError("New pace must preserve natural walk cadence")
        checked.append((d,src,mot))
    from PySide2 import QtCore as C
    changed=[]; result=[]; selection=list(S.GetSelectedObjects())
    def seek(f,a):
        G.SetTime(T(f));a.Update();G.ForceViewportUpdate()
        loop=C.QEventLoop();C.QTimer.singleShot(45,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
    def good(status,what):
        if status is not None and status!=R.RStatus.Success:raise RuntimeError(what)
    try:
        for d,src,mot in checked:
            name=d["name"];start=d["start"]
            G.SetTime(T(0));S.ClearSelectObjects()
            if mode=="retime":
                a=existing[name]; sk=a.GetSkeletonComponent()
                sk.DeleteClip(sk.GetClipByTime(T(d["previous"][0])))
            else:
                before={str(a.GetID()) for a in S.GetAvatars()}
                good(R.RFileIO.LoadFile(str(src)),"Avatar load failed")
                new=[a for a in S.GetAvatars() if str(a.GetID()) not in before]
                changed.extend(new)
                if len(new)!=1:raise RuntimeError("Expected one imported extra")
                a=new[0];a.SetName(name)
                if str(a.GetName())!=name:raise RuntimeError("Extra name did not persist")
                sk=a.GetSkeletonComponent()
            hip,=[b for b in sk.GetSkinBones() if str(b.GetName())=="CC_Base_Hip"]
            trc=a.GetControl("Transform")
            if trc is None:raise RuntimeError("Extra transform missing")
            def place(pos,yaw):
                t=R.RTransform();trc.GetValue(T(0),t)
                t.T().x,t.T().y,t.T().z=pos
                t.R().x,t.R().y,t.R().z,t.R().w=0.,0.,math.sin(yaw/2),math.cos(yaw/2)
                trc.SetValue(T(0),t);a.Update()
            place(d["start_cm"],0.)
            good(a.SetVisible(T(0),False),"Extra hide not applied")
            G.SetTime(T(start));S.SelectObject(a); good(R.RFileIO.LoadMotion(str(mot),T(start),a),"Motion load failed")
            clip=sk.GetClipByTime(T(start))
            frame=lambda t:fps.RoundFrameIndex(t)
            actual=frame(clip.ClipTimeToSceneTime(T(0))) if clip else -1
            raw=frame(clip.GetClipLength()) if clip else 0
            if actual!=start or raw<35:raise RuntimeError("Natural walk unavailable at the assigned frame")
            stop=d["max_end"] if mode=="retime" else min(start+raw,d["max_end"])
            if stop<start+35:raise RuntimeError("Insufficient running frames")
            speed=raw/(stop-start) if mode=="retime" else 1.
            if not .65<=speed<=1.00001:raise RuntimeError("Unexpected native clip duration")
            good(clip.SetLength(T(min(raw,stop-start))),"Cannot trim walk")
            good(clip.SetSpeed(speed),"Cannot set walk pace")
            fades=fade(R,fps,sk,clip,start,stop,spec,shot,name)
            if any(x.get("mode")=="paired_x" for x in fades):raise RuntimeError("Unexpected adjacent clip on extra")
            if mode=="retime":
                prev, length=d["previous"]
                for f in (prev,prev+length):
                    good(a.SetVisible(T(f),start<=f<stop),"Old visibility key not reset")
            good(a.SetVisible(T(start),True),"Extra show not applied")
            good(a.SetVisible(T(stop),False),"Extra exit not applied")
            def pos(f):
                seek(f,a);return vec(hip.WorldTransform().T())
            # Measure the library clip's real displacement instead of sliding an actor's root by hand.
            mid=min(start+54,stop-2)
            p0,p1=pos(start+8),pos(mid)
            if math.hypot(p1[0]-p0[0],p1[1]-p0[1])<24:raise RuntimeError("Library walk is in-place; refuse sliding shortcut")
            aim=d["toward_cm"]; base=d["start_cm"]
            yaw=math.atan2(aim[1]-base[1],aim[0]-base[0])-math.atan2(p1[1]-p0[1],p1[0]-p0[0])
            place(base,yaw)
            samples={str(f):pos(f) for f in sorted({start+2,mid,(start+stop)//2,stop-2})}
            vis={str(f):bool(a.IsVisible(T(f))) for f in (0,lo-1,start-1,start,stop-1,stop,hi+1)}
            if any(v!=(start<=int(f)<stop) for f,v in vis.items()):
                raise RuntimeError("Extra visibility keys did not read back: "+str(vis))
            span=[frame(clip.ClipTimeToSceneTime(T(0))),frame(clip.GetClipLength())]
            if span!=[start,stop-start]:raise RuntimeError("Walk range changed unexpectedly")
            result.append({"name":name,"source":str(src),"motion":str(mot),"span":[start,stop-1],"speed":speed,"hip_cm":samples,"visibility":vis,"yaw_deg":round(math.degrees(yaw),3),"fade":fades})
        if not original<={str(a.GetID()) for a in S.GetAvatars()}:raise RuntimeError("Prior cast changed unexpectedly")
        return {"status":"insert_walk_applied","project":str(target),"shot":shot["id"],"people":result,"verified":False,"qa_pass":False}
    except Exception:
        for a in reversed(changed):
            if str(a.GetID()) not in original:S.RemoveObject(a)
        raise
    finally:
        G.SetTime(oldtime);S.ClearSelectObjects()
        for o in selection:S.SelectObject(o)
        G.ForceViewportUpdate()


def continuous(plan,shot,R,G,S,fps,T,oldtime,target):
    """Replace hard visibility entrances within an insert with real offscreen entrances."""
    from PySide2 import QtCore as C
    lo,hi=shot["frames"]
    actors={str(a.GetName()):a for a in S.GetAvatars()}
    people=plan["people"]
    card={x["actor"] for x in shot["acting"] if x.get("visible") and not x.get("face_required")}
    if len(people)!=2 or {x["name"] for x in people}!=card:raise ValueError("Exact two insert actors required")
    plans=[]
    for d in people:
        a=actors[d["name"]]
        if str(a.GetID())!=d["expected_id"]:raise ValueError("Actor identity changed")
        sk=a.GetSkeletonComponent(); ctrl=a.GetControl("Transform")
        start=d["start"]
        clip=sk.GetClipByTime(T(start))
        if not clip or sk.GetClipCount()!=2 or not ctrl or [
            fps.RoundFrameIndex(clip.ClipTimeToSceneTime(T(0))),fps.RoundFrameIndex(clip.GetClipLength())
        ]!=[start,hi+1-start]: raise ValueError("Existing insert walk scope changed")
        plans.append((d,a,ctrl))
    def check(code,msg):
        if code is not None and code!=R.RStatus.Success:raise RuntimeError(msg)
    def refresh(f):
        G.SetTime(T(f))
        for _,a,_ in plans:a.Update()
        G.ForceViewportUpdate()
        loop=C.QEventLoop();C.QTimer.singleShot(70,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
    def hip(a):
        h,=[b for b in a.GetSkeletonComponent().GetSkinBones() if str(b.GetName())=="CC_Base_Hip"]
        return vec(h.WorldTransform().T())
    output=[]
    try:
        # No show/hide changes between C04's first and last displayed frame.
        # Each affected key was created by this insert; other actors and tracks are untouched.
        for d,a,ctrl in plans:
            start=d["start"];prev,length=d["previous"]
            first=lo-18
            for f in sorted({first,lo,start,prev,prev+length}):
                check(a.SetVisible(T(f),True),"Cannot set continuous background visibility")
            check(a.SetVisible(T(hi+1),False),"Cannot limit actor to the insert")
            samples={}
            if start>lo:
                refresh(start-16)
                idle=hip(a)
                refresh(start+2)
                walking=hip(a)
                shift=[walking[i]-idle[i] for i in range(2)]
                if not 55<math.hypot(*shift)<220:raise RuntimeError("Measured offscreen start offset outside expected bounds")
                # Move only while behind the left edge of the camera, and give the approach
                # its full lead-in rather than snapping the actor's visible world location.
                for f in (lo-18,start+13,start+56):
                    v=R.RTransform();ctrl.GetValue(T(0),v)
                    if f!=start+56:
                        v.T().x+=shift[0];v.T().y+=shift[1]
                    ctrl.SetValue(T(f),v)
                for f in (start-16,start-2,start+2,start+16,start+40,start+56):
                    refresh(f);samples[str(f)]=hip(a)
            vis={str(f):bool(a.IsVisible(T(f))) for f in sorted({0,lo-19,lo,lo+1,start-1,start,hi,hi+1,hi+15})}
            if any(v!=(lo-18<=int(f)<=hi) for f,v in vis.items()):raise RuntimeError("Unexpected visibility within insert: "+str(vis))
            output.append({"name":d["name"],"visibility":vis,"entrance_hip_cm":samples})
        return {"status":"continuous_insert_applied","project":str(target),"shot":shot["id"],"people":output,"qa_pass":False}
    finally:
        S.ClearSelectObjects();refresh(fps.RoundFrameIndex(oldtime))


def lead(root,spec,plan,shot,R,G,S,fps,T,oldtime,target,fade):
    from PySide2 import QtCore as C
    lo,hi=shot["frames"]
    actors={str(a.GetName()):a for a in S.GetAvatars()}
    cfg=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
    mr=Path(cfg["MOTION"]).resolve()
    d=plan["people"][0]; a=actors[d["name"]]; sk=a.GetSkeletonComponent(); ctrl=a.GetControl("Transform")
    if str(a.GetID())!=d["expected_id"] or sk.GetClipCount()!=2 or not ctrl:raise ValueError("Original draft actor changed")
    if not any(x["actor"]==d["name"] and x.get("body_mode")=="motion" for x in shot["acting"]):raise ValueError("Source actor outside card")
    fps_i=fps.RoundFrameIndex
    original=sk.GetClipByTime(T(lo))
    if not original or (fps_i(original.ClipTimeToSceneTime(T(0))),fps_i(original.GetClipLength())) not in ((lo,hi+1-lo),(lo-15,hi+16-lo)):raise ValueError("Original walk changed")
    new_path=(mr/d["replacement"]).resolve()
    if mr not in new_path.parents or new_path.suffix.lower()!=".rlmotion" or not new_path.is_file():raise ValueError("Requires an inspected library clip")
    # A 15-frame lead precedes Switch. The start is in the exterior away from C03.
    pre=d.get("preroll",15);src=d.get("source_frames",238)
    if pre not in (6,15) or type(src) is not int:raise ValueError("Invalid bounded walking lead")
    start=lo-pre; span=hi+1-start; speed=src/span
    if not .65<=speed<=.7 or not a.IsVisible(T(start)):raise ValueError("Lead bounds or actor visibility changed")
    def refresh(f):
        G.SetTime(T(f));a.Update();G.ForceViewportUpdate()
        loop=C.QEventLoop();C.QTimer.singleShot(70,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
    try:
        sk.DeleteClip(original)
        refresh(start);S.ClearSelectObjects();S.SelectObject(a)
        status=R.RFileIO.LoadMotion(str(new_path),T(start),a)
        if status is not None and status!=R.RStatus.Success:raise RuntimeError("Lead walk load failed")
        clip=sk.GetClipByTime(T(start))
        if not clip or fps_i(clip.ClipTimeToSceneTime(T(0)))!=start or fps_i(clip.GetClipLength())<src:raise RuntimeError("Lead source duration changed")
        clip.SetLength(T(src));clip.SetSpeed(speed)
        stop=hi+1
        if fps_i(clip.GetClipLength())!=span:raise RuntimeError("Lead does not reach cut")
        handles=fade(R,fps,sk,clip,start,stop,spec,shot,d["name"])
        if pre<15:
            data=list(clip.GetTransitionData()); native=R.TimeVector()
            for v in [T(pre),T(pre),data[2],data[3]]:native.append(v)
            status=clip.SetTransitionData(native)
            if status is not None and status!=R.RStatus.Success or [fps_i(v) for v in list(clip.GetTransitionData())[:2]]!=[pre,pre]:
                raise RuntimeError("Short lead triangle readback failed")
            handles[0]["window"]=[start,lo]
        tr=R.RTransform();ctrl.GetValue(T(0),tr);a.Update()
        joint,=[b for b in sk.GetSkinBones() if str(b.GetName())=="CC_Base_Hip"]
        def pos(f):
            refresh(f);return vec(joint.WorldTransform().T())
        p=pos(lo); q=pos(lo+45)
        dx,dy=q[0]-p[0],q[1]-p[1]
        if math.hypot(dx,dy)<22:raise RuntimeError("Replacement starts in place instead of walking")
        z,w=tr.R().z,tr.R().w
        yaw=2*math.atan2(z,w)+math.atan2(-730,-120)-math.atan2(dy,dx)
        tr.R().x,tr.R().y,tr.R().z,tr.R().w=0.,0.,math.sin(yaw/2),math.cos(yaw/2)
        ctrl.SetValue(T(0),tr)
        p=pos(lo)
        tr.T().x+=-1670-p[0];tr.T().y+=7055-p[1];ctrl.SetValue(T(0),tr)
        tested={f:pos(f) for f in [lo,lo+45,lo+125,lo+225,hi-1]}
        return {"status":"lead_walk_applied","project":str(target),"name":d["name"],"span":[start,hi],"speed":speed,"hip_cm":tested,"handles":handles,"qa_pass":False}
    finally:
        S.ClearSelectObjects();refresh(fps_i(oldtime))


def gait_metrics(samples):
    """Measure genuine foot lift and fore/aft separation, independent of root drift."""
    if len(samples)<6:raise ValueError("Not enough leg samples")
    hip=[x["Hip"] for x in samples]
    vector=[hip[-1][i]-hip[0][i] for i in (0,1)]
    mag=math.hypot(*vector)
    direction=[x/mag for x in vector] if mag>8 else [0.,1.]
    feet={}
    front=[]; high=[]
    for n,b in enumerate(samples):
        pair=[b[x] for x in ("L_Foot","R_Foot")]
        front.append(sum((pair[0][i]-pair[1][i])*direction[i] for i in (0,1)))
        high.append(pair[0][2]-pair[1][2])
    for k in ("L_Foot","R_Foot"):
        zz=[x[k][2] for x in samples]
        feet[k]=round(max(zz)-min(zz),2)
    gap=[round(min(front),2),round(max(front),2)]
    lift=[round(min(high),2),round(max(high),2)]
    passed=gap[0]<-10 and gap[1]>10 and lift[0]<-3 and lift[1]>3 and min(feet.values())>4
    return {"qualified":passed,"forward_gap_cm":gap,"left_minus_right_height_cm":lift,"ankle_lift_cm":feet,
            "hip_travel_cm":round(mag,2)}

def compare_import(root,spec,plan,shot,R,G,S,fps,T,target):
    """Diagnose two native imports without writing or retaining a production clip."""
    from PySide2 import QtCore as C
    import hashlib
    lo,hi=shot["frames"]
    by={str(x.GetName()):x for x in S.GetAvatars()}
    cfg=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
    base=Path(cfg["MOTION"]).resolve()
    oldtime=G.GetTime();selection=list(S.GetSelectedObjects()); before={str(x.GetID()) for x in by.values()}
    start=2000; safe_end=2800
    def refresh(f,a):
        G.SetTime(T(f));a.Update();G.ForceViewportUpdate()
        loop=C.QEventLoop();C.QTimer.singleShot(46,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
    def track(sk):
        out=[]
        for i in range(sk.GetClipCount()):
            c=sk.GetClip(i); out.append([fps.RoundFrameIndex(c.ClipTimeToSceneTime(T(0))),fps.RoundFrameIndex(c.GetClipLength()),float(c.GetSpeed()),str(c.GetRtsLayerControlName())])
        return out
    declared={x["actor"] for x in shot["acting"] if x.get("background_visibility_scope")}
    cases=plan["people"]
    if {x["name"] for x in cases}!=declared:raise ValueError("Only declared background cast may be used for this probe")
    results=[]
    try:
        for d in cases:
            a=by[d["name"]];sk=a.GetSkeletonComponent(); baseline=track(sk)
            if str(a.GetID())!=d["id"] or any(p+l>start for p,l,_,_ in baseline) or any(a.IsVisible(T(f)) for f in range(start,safe_end)):
                raise RuntimeError("Probe window is not isolated")
            paths=[]
            for rel in d["paths"]:
                path=(base/rel).resolve()
                if base not in path.parents or path.suffix.lower() not in (".rlmotion",".imotion") or not path.is_file():raise ValueError("Only an existing motion file in the library is allowed")
                paths.append(path)
            bones={str(b.GetName()).removeprefix("CC_Base_") if hasattr(str,"removeprefix") else str(b.GetName())[8:]:b for b in sk.GetSkinBones()}
            if not all(k in bones for k in ("Hip","L_Foot","R_Foot")):raise RuntimeError("Need exact hip and ankle bones")
            def measure(length,begin):
                fs=range(begin+5,min(begin+125,begin+length-3),6)
                samples=[]
                for f in fs:
                    refresh(f,a)
                    samples.append({k:vec(bones[k].WorldTransform().T()) for k in ("Hip","L_Foot","R_Foot")})
                return gait_metrics(samples)
            results.append({"actor":d["name"],"route":"production_baseline","gait":measure(hi-lo-150,lo+205 if d.get("late") else lo+15)})
            for idx,path in enumerate(paths):
                for method in (("LoadMotion","File import") if idx==0 else ("File import",)):
                    refresh(start,a);S.ClearSelectObjects();S.SelectObject(a)
                    zero=len(baseline)
                    try:
                        status=R.RFileIO.LoadFile(str(path)) if method=="File import" else R.RFileIO.LoadMotion(str(path),T(start),a)
                        now=track(sk)
                        if status is not None and status!=R.RStatus.Success or len(now)!=zero+1 or now[:zero]!=baseline or now[-1][0]!=start:
                            raise RuntimeError("Native file did not import at isolated playhead")
                        raw=now[-1][1]
                        if not 58<=raw<=safe_end-start:raise RuntimeError("Probe clip range does not fit")
                        raw_m=measure(raw,start)
                        clip=sk.GetClipByTime(T(start));clip.SetLength(T(min(raw,225)));clip.SetSpeed(.67)
                        edited_m=measure(fps.RoundFrameIndex(clip.GetClipLength()),start)
                        results.append({"actor":d["name"],"route":method,"file":path.name,
                            "sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"raw_frames":raw,"raw":raw_m,"retimed":edited_m})
                    finally:
                        current=track(sk)
                        for i in range(len(current)-1,-1,-1):
                            if current[i][0]>=start:sk.DeleteClip(sk.GetClip(i))
                        if track(sk)!=baseline:raise RuntimeError("Probe changed a production clip; stop before any save")
            if {str(x.GetID()) for x in S.GetAvatars()}!=before:raise RuntimeError("Unexpected actor change")
        return {"status":"import_comparison","project":str(target),"shot":shot["id"],"discarded_probe_clips":True,"results":results}
    finally:
        G.SetTime(oldtime);S.ClearSelectObjects()
        for x in selection:S.SelectObject(x)
        G.ForceViewportUpdate()
def choose_import(results, actor):
    """Only a route with real alternating ankles may be selected for a walking insert."""
    candidates=[]
    for row in results:
        raw=row.get("raw",{});retimed=row.get("retimed",{})
        if (row.get("actor")==actor and row.get("route") in ("File import","LoadMotion") and
                raw.get("qualified") and retimed.get("qualified")):
            candidates.append(row)
    if not candidates:raise ValueError("No measured full-body walking file for "+actor)
    return next((x for x in candidates if x["route"]=="File import"),candidates[0])


def apply_verified_import(root,spec,plan,shot,R,G,S,fps,T,target,fade):
    """Apply only Drive files whose native import and retime both measured real steps."""
    from PySide2 import QtCore as C
    import hashlib,os,re
    receipt=plan["receipt"]
    if not re.fullmatch(r"central_live_[a-f0-9]{32}\.json",receipt):raise ValueError("Exact import comparison receipt required")
    report=json.loads((Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio/snapgen_data/ic8_jobs"/receipt).read_text(encoding="utf-8"))["snapshot"]
    if report["status"]!="import_comparison" or report["project"]!=str(target) or report["shot"]!=shot["id"] or not report["discarded_probe_clips"]:
        raise ValueError("Wrong or incomplete native probe")
    base=Path(json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))["MOTION"]).resolve()
    checked=[];lo,hi=shot["frames"]
    by={str(x.GetName()):x for x in S.GetAvatars()}
    old_time=G.GetTime(); selection=list(S.GetSelectedObjects())
    def refresh(f,a):
        G.SetTime(T(f));a.Update();G.ForceViewportUpdate()
        loop=C.QEventLoop();C.QTimer.singleShot(45,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
    declared={x["actor"] for x in shot["acting"] if x.get("background_visibility_scope")}
    if {x["name"] for x in plan["people"]}!=declared:raise ValueError("Exact background plan required")
    for d in plan["people"]:
        name=d["name"]; row=choose_import(report["results"],name)
        if "path" not in d:raise ValueError("Explicit library file required")
        src=(base/d["path"]).resolve()
        if base not in src.parents or src.name.lower()!=row["file"].lower() or hashlib.sha256(src.read_bytes()).hexdigest()!=row["sha256"]:
            raise ValueError("File differs from native probe")
        a=by[name];sk=a.GetSkeletonComponent(); oldstart=d["old_start"]; end=hi+1
        if str(a.GetID())!=d["id"] or sk.GetClipCount()!=2 or not lo-15<=oldstart<end:
            raise RuntimeError("Target background clip changed")
        prior=sk.GetClipByTime(T(oldstart))
        if not prior or fps.RoundFrameIndex(prior.ClipTimeToSceneTime(T(0)))!=oldstart or fps.RoundFrameIndex(prior.GetClipLength())!=end-oldstart:
            raise RuntimeError("Existing walking clip differs")
        start=d["start"]; size=end-start
        source_frames=min(row["raw_frames"],round(size*.67))
        speed=source_frames/size
        if not .65<=speed<=.70 or not lo-15<=start<=lo+200:raise ValueError("Candidate does not cover shot at a natural pace")
        checked.append((d,row,a,sk,prior,src,source_frames,speed))
    results=[]
    try:
        for d,row,a,sk,prior,src,length,speed in checked:
            start=d["start"];end=hi+1
            sk.DeleteClip(prior)
            refresh(start,a);S.ClearSelectObjects();S.SelectObject(a)
            code=R.RFileIO.LoadFile(str(src)) if row["route"]=="File import" else R.RFileIO.LoadMotion(str(src),T(start),a)
            clip=sk.GetClipByTime(T(start))
            if code is not None and code!=R.RStatus.Success or not clip or fps.RoundFrameIndex(clip.ClipTimeToSceneTime(T(0)))!=start or fps.RoundFrameIndex(clip.GetClipLength())<length:
                raise RuntimeError("Qualified file failed to apply; do not save")
            clip.SetLength(T(length));clip.SetSpeed(speed)
            if fps.RoundFrameIndex(clip.GetClipLength())!=end-start:raise RuntimeError("Qualified clip did not reach cut")
            handles=fade(R,fps,sk,clip,start,end,spec,shot,d["name"])
            if start<lo and lo-start<15:
                width=lo-start
                raw=list(clip.GetTransitionData());native=R.TimeVector()
                for item in (T(width),T(width),raw[2],raw[3]):native.append(item)
                code=clip.SetTransitionData(native)
                if code is not None and code!=R.RStatus.Success or [fps.RoundFrameIndex(x) for x in list(clip.GetTransitionData())[:2]]!=[width,width]:
                    raise RuntimeError("Lead fade did not finish before cut")
                handles[0]["window"]=[start,lo]
            bones={str(b.GetName())[8:]:b for b in sk.GetSkinBones()}
            fs=range(max(lo,start+30)+3,min(end-10,max(lo,start+30)+112),8)
            samples=[]
            for f in fs:
                refresh(f,a);samples.append({k:vec(bones[k].WorldTransform().T()) for k in ("Hip","L_Foot","R_Foot")})
            gait=gait_metrics(samples)
            if not gait["qualified"]:raise RuntimeError("Production footfall check failed; do not save: "+str(gait))
            results.append({"actor":d["name"],"file":src.name,"route":row["route"],"gait":gait,"span":[start,hi],"handles":handles})
        return {"status":"walking_import_verified","project":str(target),"shot":shot["id"],"results":results,"qa_pass":False}
    finally:
        G.SetTime(old_time);S.ClearSelectObjects()
        for x in selection:S.SelectObject(x)
        G.ForceViewportUpdate()
