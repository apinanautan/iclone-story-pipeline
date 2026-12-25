"""Read-only live acting measurements and evidence checks for the existing worksheet."""
from pathlib import Path, PureWindowsPath
import hashlib, json, math, os, re, time, uuid

def digest(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")).hexdigest()

def policy_from(text):
    m=re.search(r"<!-- CENTRAL_ACTING_POLICY_V1\s+(\{[^\n]+\})\s*-->",text)
    if not m:raise ValueError("Central acting policy missing")
    p=json.loads(m[1])
    for k in ("body_speed","face_speed","gap_bounds_seconds","head_period_seconds","head_pose_weight","blink_period_seconds"):
        lo,hi=p[k]
        if not 0<lo<=hi:raise ValueError("Invalid central policy: "+k)
    for k in ("body_gap_seconds","face_gap_seconds"):
        if not p["gap_bounds_seconds"][0]<=p[k]<=p["gap_bounds_seconds"][1]:raise ValueError("Invalid gap policy")
    if p.get("join_mode")!="paired_handles_no_body_overlap":
        raise ValueError("Central transition policy must allow paired handles without overlapping bodies")
    for k in ("entry_preroll_seconds","entry_late_watch_seconds"):
        v=p.get(k)
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<v<=1:
            raise ValueError("Invalid camera entry motion policy: "+k)
    c=p["continuity"]
    required=("minimum_sample_fps","head_deg_s_review","root_cm_s_review","local_hip_cm_s_review","local_hand_cm_s_review","local_foot_cm_s_review","camera_cm_s_review","camera_deg_s_review","view_deg_s_review","min_travel_cm","camera_move_tolerance_cm","camera_move_tolerance_ratio")
    if any(not isinstance(c.get(k),(int,float)) or not math.isfinite(c[k]) or c[k]<=0 for k in required):raise ValueError("Invalid continuity policy")
    return p


def xyz(v):
    return [round(float(getattr(v,k)),3) for k in "xyz"]

def has_cast_plan(shot):
    plan=shot.get("acting")
    return isinstance(plan,list) and (bool(plan) or bool(str(shot.get("no_cast_reason") or "").strip()))

def native_playback(G,S,C,app,window,title,T,fps,shots,objects,actors):
    """Real playback; never fill skipped frames with seek values or duplicate samples."""
    first=shots[0]["frames"][0];last=shots[-1]["frames"][1]
    if any(not has_cast_plan(s) for s in shots):
        return {"complete":False,"reason":"Missing storyboard cast/action plan","samples":[]}
    import RLPy as R
    import gc
    old=G.GetTime();rows=[];state={"playing_seen":False,"error":None,"busy":False,"caught":False,"seg_playing":False,"end":last}
    gc_was_on=gc.isenabled();gc.disable()
    timer=None;loop=None;active={"on":False};cb=None;cid=None
    started=time.perf_counter();limit=5*(last-first+1)/fps+25
    allowed=max(1,math.ceil(fps/30.));win_span=round(fps*2);overlap=max(8,allowed+6)
    def quat(x):return [round(float(getattr(x,k)),6) for k in "xyzw"]
    def append_row(f,playing):
        work_started=time.perf_counter()
        shot=next(s for s in shots if s["frames"][0]<=f<=s["frames"][1])
        cam=S.GetCurrentCamera();ct=cam.WorldTransform()
        camera={"position":xyz(ct.T()),"q":quat(ct.R()),"focal_mm":round(float(cam.GetFocalLength(T(f))),4),"dof":bool(cam.GetDOFData().GetEnable())}
        cast={}
        for e in shot["acting"]:
            name=e.get("actor")
            if name not in objects:continue
            a,fc,bones,ns=objects[name];xf=a.WorldTransform();h=bones["Head"].WorldTransform()
            cast[name]={"id":int(a.GetID()),"root":xyz(xf.T()),"root_q":quat(xf.R()),"head":xyz(h.T()),"q":quat(h.R()),"visible_flag":bool(a.IsVisible(T(f)))}
            for k in ("Hip","L_Hand","R_Hand","L_Foot","R_Foot"):
                if k in bones:cast[name][k]=xyz(bones[k].WorldTransform().T())
        rows.append({"f":f,"elapsed":round(work_started-started,4),"playing":playing,"camera":cam.GetName(),"camera_data":camera,"actors":cast})
    def mini_play(target):
        G.SetTime(T(target-1));G.Play(T(target-1),T(target))
        deadline=time.perf_counter()+2.5;floor=time.perf_counter()+0.08
        while (time.perf_counter()<floor or G.IsPlaying()) and time.perf_counter()<deadline:
            C.QCoreApplication.processEvents();time.sleep(.002)
        if G.IsPlaying():G.Stop()
        f=round(G.GetTime().ToFloat()*fps/6000)
        if f!=target:raise RuntimeError("Short play did not reach frame "+str(target)+" (got "+str(f)+")")
        if not rows or target>rows[-1]["f"]:append_row(target,False)
    def sample():
        if state["busy"]:return
        state["busy"]=True
        try:
            if window.windowTitle()!=title or app.activeModalWidget():raise RuntimeError("Scene changed during actual playback")
            f=round(G.GetTime().ToFloat()*fps/6000)
            playing=bool(G.IsPlaying());state["playing_seen"] |= playing
            if first<=f<=last:
                lastf=rows[-1]["f"] if rows else first-1
                if f>lastf:append_row(f,playing);state["caught"]=True
                elif f<lastf and state["caught"]:raise RuntimeError("Playback moved backwards")
            if playing:state["seg_playing"]=True
            expired=time.perf_counter()-started>limit
            if expired and f<last:
                state["error"]="Playback exceeded its time budget at frame "+str(f)
            if (state["seg_playing"] and not playing) or f>=state["end"] or expired:
                timer.stop();loop.quit()
        except Exception as e:
            state["error"]=str(e);timer.stop();loop.quit()
        finally:
            state["busy"]=False
    class NativeTimer(R.REventCallback):
        def __init__(self):R.REventCallback.__init__(self)
        def tick(self):
            if active["on"] and timer.isActive():sample()
        def OnTimerUpdated(self,fTime):self.tick()
        def OnCurrentTimeChanged(self,fTime):self.tick()
        def OnSceneUpdated(self,fTime):self.tick()
    # ponytail: minimized playback avoids viewport stalls; restore the window after the real play.
    was_minimized=bool(window.isMinimized())
    try:
        G.SetTime(T(first));G.ForceViewportUpdate()
        if not was_minimized:
            window.showMinimized()
            C.QCoreApplication.processEvents()
        # Real short Play windows capture the two startup-skipped frames; later windows overlap
        # already-sampled frames, so their real play catches up before adding new frames.
        mini_play(first+1);mini_play(first+2)
        cb=NativeTimer();cid=R.REventHandler.RegisterCallback(cb)
        def play_range(start,end):
            nonlocal timer,loop
            old_n=len(rows)
            for _attempt in range(8):
                del rows[old_n:]
                state.update(caught=False,seg_playing=False,error=None,end=end)
                loop=C.QEventLoop();timer=C.QTimer();timer.setTimerType(C.Qt.PreciseTimer);timer.setInterval(1)
                timer.timeout.connect(sample)
                G.SetTime(T(start));active["on"]=True;sample()
                timer.start();G.Play(T(start),T(end));sample()
                loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
                active["on"]=False;timer.stop()
                if G.IsPlaying():G.Stop()
                if state["error"]:return False
                new=[r["f"] for r in rows[old_n:]]
                if not new:continue
                seq=([rows[old_n-1]["f"]] if old_n else [])+new
                if seq[-1]>=end-1 and all(0<b-a<=allowed for a,b in zip(seq,seq[1:])):return True
            state["error"]=f"Could not sample a gap-free play window {start}-{end}"
            return False
        C.QCoreApplication.processEvents();time.sleep(.2)
        while rows[-1]["f"]<last:
            start=first if rows[-1]["f"]==first+2 else max(first,rows[-1]["f"]-overlap)
            if not play_range(start,min(last,start+win_span)):break
    finally:
        active["on"]=False
        if timer is not None:timer.stop()
        if cid is not None:
            try:R.REventHandler.UnregisterCallback(cid)
            except Exception:pass
        if G.IsPlaying():G.Stop()
        if gc_was_on:gc.enable()
        if not was_minimized and window.windowTitle()==title:
            window.showNormal();window.raise_();window.activateWindow()
        if window.windowTitle()==title:G.SetTime(old);G.ForceViewportUpdate()
    return {"schema":"native_playback_v1","complete":bool(state["playing_seen"] and rows and rows[0]["f"]<=first+1 and rows[-1]["f"]>=last-1 and not state["error"]),
            "actual_play":state["playing_seen"],"error":state["error"],"first":first,"last":last,"samples":rows}

R_PROGRAM_DEFAULT=r"C:\Program Files\Reallusion\iClone 8\Program\Default\DefProject.iProject"

def project_paths(root,spec):
    """Resolve only the existing story's declared scene and canonical part path."""
    root=Path(root).resolve()
    story,part=spec["story"],spec["part"]
    if not isinstance(story,str) or not story.strip() or story in (".","..") or any(c in story for c in "/\\:\\x00") or type(part) is not int or part<1:
        raise ValueError("Invalid project identity")
    part_name="ท่อน"+str(part)+".iProject"
    if spec.get("project")!="{SAVE}/"+story+"/"+part_name:
        raise ValueError("Part project is not the declared canonical SAVE path")
    paths=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
    saved=Path(paths["SAVE"]).resolve()
    drive=Path(paths["DRIVE"]).resolve()
    data=json.loads((root/"stories"/(story+".json")).read_text(encoding="utf-8-sig"))
    if data.get("name")!=story:
        raise ValueError("Story identity mismatch")
    scope=spec.get("_workspace_segment")
    if scope:
        if not re.fullmatch(rf"{part}\.[1-9][0-9]*",scope):raise ValueError("Invalid segment identity")
        rows=[v for v in spec.get("work_segments",[]) if v.get("id")==scope]
        if len(rows)!=1:raise ValueError("Exact declared segment required")
        segment=rows[0]
        dst_name=f"ท่อน{scope}.iProject"
        if segment.get("project")!=f"{{SAVE}}/{story}/{dst_name}" or segment.get("source_kind") not in ("installed_default","story_scene"):
            raise ValueError("Canonical isolated project or supported template missing")
        if segment["source_kind"]=="story_scene":
            scene=segment.get("location")
            ids=segment.get("shots") or []
            shots=[sh for sh in spec["shots"] if sh["id"] in ids]
            if not ids or [sh["id"] for sh in shots]!=ids or any(sh.get("scene")!=scene for sh in shots):
                raise ValueError("Segment shots must match the registered location in storyboard order")
            if any(set(ids).intersection(other["shots"]) for other in spec["work_segments"] if other is not segment):
                raise ValueError("Ambiguous segment shot ownership")
            source,_=project_paths(root,{**spec,"scene":scene,"_workspace_segment":None})
        else:
            source=Path(R_PROGRAM_DEFAULT).resolve(strict=True)
        folder=(saved/story).resolve(strict=True); target=folder/dst_name
        if source==target or folder.parent!=saved or target.is_symlink() or source.stat().st_size<=0 or (target.exists() and (target.resolve()!=target or not target.is_file() or target.stat().st_size<=0)):
            raise ValueError("Invalid isolated project target")
        return source,target
    raw=data["scenes"][spec["scene"]]["file"]
    if not isinstance(raw,str) or not raw.startswith("{DRIVE}/"+story+"/"):
        raise ValueError("Scene must come from this story's configured DRIVE")
    source=(drive/raw[len("{DRIVE}/"):]).resolve()
    folder=(saved/story).resolve()
    target=folder/part_name
    if folder.parent!=saved or not folder.is_dir() or drive/story not in source.parents or source.suffix.lower()!=".iproject":
        raise ValueError("Scene or SAVE path outside the declared story")
    if not source.is_file() or source.stat().st_size<=0 or source==target:
        raise ValueError("Scene template unavailable")
    if target.is_symlink() or (target.exists() and (target.resolve()!=target or not target.is_file() or target.stat().st_size<=0)):
        raise ValueError("Invalid existing canonical project")
    return source,target


def prepare_project_file(root,spec):
    """Prepare exactly one initial part file; never replace an existing part."""
    import tempfile
    source,target=project_paths(root,spec)
    if target.exists():
        return {"created":False,"path":str(target),"bytes":target.stat().st_size,"source":str(source),"status":"existing_preserved"}
    before=source.stat()
    temp=None
    try:
        sha=hashlib.sha256()
        total=0
        with tempfile.NamedTemporaryFile(dir=target.parent,prefix=".part-prepare-",suffix=".tmp",delete=False) as out:
            temp=Path(out.name)
            with source.open("rb") as f:
                while True:
                    block=f.read(4*1024*1024)
                    if not block:break
                    out.write(block);sha.update(block);total+=len(block)
            out.flush();os.fsync(out.fileno())
        after=source.stat()
        if total!=before.st_size or after.st_size!=before.st_size or after.st_mtime_ns!=before.st_mtime_ns:
            raise RuntimeError("Template changed during copy")
        verify=hashlib.sha256()
        with temp.open("rb") as f:
            while True:
                block=f.read(4*1024*1024)
                if not block:break
                verify.update(block)
        if verify.hexdigest()!=sha.hexdigest():
            raise RuntimeError("Template copy verification failed")
        if os.name=="nt":
            # On Windows rename refuses to replace an existing destination.
            temp.rename(target)
        else:
            os.link(str(temp),str(target));temp.unlink()
        temp=None
        return {"created":True,"path":str(target),"bytes":total,"source":str(source),"sha256":sha.hexdigest(),"status":"template_copy_verified"}
    finally:
        if temp is not None and temp.exists():temp.unlink()


def _reported_project_path(R,title):
    raw=R.RApplication.GetCurrentProjectPath()
    if not isinstance(raw,str) or not raw.strip():
        raise RuntimeError("Native project path unavailable")
    path=Path(raw)
    if not path.is_absolute():
        raise RuntimeError("Native project path is not absolute")
    name=re.sub(r"^iClone(?:\s+\d+)?\s*[-\u2013\u2014]\s*","",title.rstrip(" *"),flags=re.I)
    if path.is_dir():
        path=path/PureWindowsPath(name).name
    path=path.resolve()
    if path.name.casefold()!=PureWindowsPath(name).name.casefold() or not path.is_file():
        raise RuntimeError("Native project path/title mismatch: reported="+repr(raw)+"; resolved="+repr(str(path))+"; title="+repr(title)+"; file="+str(path.is_file()))
    return path


def open_prepared_project(root,spec,R,window):
    """Fixed existing watcher operation, not an arbitrary Python console."""
    expiry=spec.get("_prepare_expires",0)
    if type(expiry) not in (int,float) or not time.time()<=expiry<=time.time()+180:
        raise RuntimeError("Expired or invalid project preparation request")
    source,target=project_paths(root,spec)
    if not target.is_file():raise RuntimeError("Prepare canonical file first")
    title=window.windowTitle()
    if title.rstrip().endswith("*"):
        raise RuntimeError("Current project modified; save before switching")
    current=_reported_project_path(R,title)
    previous=target.parent/("ท่อน"+str(spec["part"]-1)+".iProject")
    if current==target and not spec.get("reopen_if_same"):
        return {"status":"already_open","project":str(target),"title":title,"verified":True}
    paths_cfg=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
    drive_root=Path(paths_cfg["DRIVE"]).resolve()
    story_data=json.loads((root/"stories"/(spec["story"]+".json")).read_text(encoding="utf-8-sig"))
    story_scenes={(drive_root/v["file"][len("{DRIVE}/"):]).resolve() for v in (story_data.get("scenes") or {}).values() if isinstance(v,dict) and isinstance(v.get("file"),str) and v["file"].startswith("{DRIVE}/"+spec["story"]+"/")}
    sibling=(target.parent/f'ท่อน{spec["part"]}.iProject').resolve() if spec.get("_workspace_segment") else None
    siblings=set()
    if spec.get("_workspace_segment"):
        for seg in spec.get("work_segments",[]):
            ident=seg.get("id","")
            if re.fullmatch(rf'{spec["part"]}\.[1-9][0-9]*',ident) and seg.get("project")==f'{{SAVE}}/{spec["story"]}/ท่อน{ident}.iProject':
                sibling_path=target.parent/f"ท่อน{ident}.iProject"
                if sibling_path.is_file() and not sibling_path.is_symlink():
                    siblings.add(sibling_path)
    exact_sibling=current in siblings and (current!=target or spec.get("reopen_if_same"))
    if (spec["part"]<2 or current!=previous.resolve()) and current!=sibling and not exact_sibling and current not in story_scenes and not (current==target and spec.get("reopen_if_same")):
        raise RuntimeError("Only switch from this story's saved preceding part or exact registered segment")
    previous_before=current.stat()
    status=R.RFileIO.LoadProject(str(target))
    new_title=window.windowTitle()
    try:
        observed=_reported_project_path(R,new_title)
        loaded=observed==target and not new_title.rstrip().endswith("*")
    except (OSError,ValueError,RuntimeError):
        loaded=False
    previous_after=current.stat()
    if (previous_before.st_size,previous_before.st_mtime_ns)!=(previous_after.st_size,previous_after.st_mtime_ns):
        raise RuntimeError("Previous project changed during load; inspect immediately")
    return {"status":"opened" if loaded else "load_issued_unverified","project":str(target),
            "title":new_title,"native_status":str(status),"verified":loaded,
            "previous_project_unchanged":True,"qa_pass":False}


def _exact_part(root,spec,R,window):
    expiry=spec.get("_prepare_expires",0)
    if type(expiry) not in (int,float) or not time.time()<=expiry<=time.time()+180:
        raise RuntimeError("Expired native setup request")
    _,target=project_paths(root,spec)
    if _reported_project_path(R,window.windowTitle())!=target:
        raise RuntimeError("Native setup requires the exact canonical open part")
    return target


def capture_selection_anchor_native(root, spec, R, window):
    """Read one selected native object's evaluated world origin at the current frame."""
    target = _exact_part(root, spec, R, window)
    selected = list(R.RScene.GetSelectedObjects())
    if len(selected) != 1:
        raise ValueError("เลือกวัตถุใน iClone เพียงหนึ่งชิ้น แล้วจับจุดใหม่")
    obj = selected[0]
    transform = obj.WorldTransform()
    position = xyz(transform.T())
    rotation = [float(getattr(transform.R(), key)) for key in "xyzw"]
    object_id = str(obj.GetID())
    frame = R.RGlobal.GetFps().RoundFrameIndex(R.RGlobal.GetTime())
    if not object_id or not all(math.isfinite(v) for v in position + rotation):
        raise RuntimeError("Selected object has no valid native identity or transform")
    shot = next((s["id"] for s in spec.get("shots", []) if s["frames"][0] <= frame <= s["frames"][1]), None)
    parent_method = getattr(obj, "GetParent", None)
    parent = parent_method() if callable(parent_method) else None
    return {"status":"selection_anchor_captured", "scene_changed":False, "verified":False,
            "anchor":{"project":str(target), "session_pid":os.getpid(), "frame":frame,
                      "shot":shot, "object_id":object_id, "name":str(obj.GetName()),
                      "kind":type(obj).__name__, "parent_id":str(parent.GetID()) if parent is not None else None,
                      "point":"object_origin", "space":"world", "position_cm":position, "rotation_xyzw":rotation}}


def _planned_cast_assets(root,spec):
    paths=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
    drive=Path(paths["DRIVE"]).resolve()
    folder=(drive/spec["story"]).resolve()
    if folder.parent!=drive:raise ValueError("Invalid story asset root")
    planned={a["actor"] for shot in spec["shots"] for a in shot["acting"] if a.get("visible",True)}
    declared_library = None
    assets = {}
    for value in spec["cast_delivery_sources"].values():
        if not isinstance(value, str) or not value.startswith("{DRIVE}/"):
            raise ValueError("Invalid declared cast source")
        p = (drive / value[len("{DRIVE}/"):]).resolve()
        if p.stem not in planned:
            continue
        if folder not in p.parents and declared_library is None:
            story = json.loads((root / "stories" / (spec["story"] + ".json")).read_text(encoding="utf-8-sig"))
            declared_library = {entry.get("avatar") for entry in story.get("characters", {}).values()}
        allowed_source = folder in p.parents or value in declared_library
        if not allowed_source or drive not in p.parents or p.suffix.lower() != ".iavatar" or not p.is_file() or p.stem in assets:
            raise ValueError("Missing, duplicate or undeclared cast asset: " + str(p))
        assets[p.stem] = p
    if set(assets)!=planned:raise ValueError("No exact iAvatar source for planned cast: "+str(sorted(planned-set(assets))))
    return assets


def _stage_layout(spec,assets):
    stage=spec.get("native_stage")
    if not isinstance(stage,dict) or set(stage)-{"replace_template_actor","placements","evidence","source_native_names","location_placements"} or not {"replace_template_actor","placements","evidence"}<=set(stage):
        raise ValueError("Initial cast placement must be in the existing part plan")
    replace=stage["replace_template_actor"]
    if replace is not None and (not isinstance(replace,str) or not replace or replace in assets):
        raise ValueError("Invalid template-only actor replacement")
    places=stage["placements"]
    if not isinstance(places,dict) or set(places)!=set(assets):raise ValueError("Stage placement must match planned cast")
    def validate_place(place):
        if not isinstance(place,dict) or set(place)!={"position_cm","yaw_deg"}:raise ValueError("Invalid actor placement")
        pos,yaw=place["position_cm"],place["yaw_deg"]
        if not isinstance(pos,list) or len(pos)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100000 for x in pos) or type(yaw) not in (int,float) or not math.isfinite(yaw) or abs(yaw)>360:
            raise ValueError("Invalid bounded stage transform")

    for place in places.values():
        validate_place(place)
    locations = stage.get("location_placements", {})
    known = {shot["scene"] for shot in spec["shots"] if shot.get("scene")}
    if not isinstance(locations, dict) or set(locations) - known:
        raise ValueError("Unknown cast placement location")
    changes = {name: {} for name in assets}
    for location, cast in locations.items():
        expected = {entry["actor"] for shot in spec["shots"] if shot.get("scene") == location
                    for entry in shot["acting"] if entry.get("visible", True)}
        if not isinstance(cast, dict) or set(cast) != expected:
            raise ValueError("Location placement must match the visible storyboard cast")
        for place in cast.values():
            validate_place(place)
    previous = dict(places)
    for shot in spec["shots"]:
        for name, place in locations.get(shot.get("scene"), {}).items():
            frame = shot["frames"][0]
            if previous[name] == place:
                continue
            if frame > 0:
                changes[name][frame - 1] = previous[name]
            changes[name][frame] = place
            previous[name] = place
    aliases=stage.get("source_native_names",{})
    if not isinstance(aliases,dict) or set(aliases)-set(assets) or any(not isinstance(v,str) or not v or v in assets or v==replace for v in aliases.values()) or len(set(aliases.values()))!=len(aliases):
        raise ValueError("Invalid explicit source-native actor names")
    return replace,places,aliases,changes


def prepare_cast_native(root,spec,R,window):
    target=_exact_part(root,spec,R,window)
    assets=_planned_cast_assets(root,spec)
    replace,places,aliases,changes=_stage_layout(spec,assets)
    G,S=R.RGlobal,R.RScene
    def actors():
        result={}
        for a in S.GetAvatars():
            name=str(a.GetName())
            if name in result:raise RuntimeError("Duplicate live actor name")
            result[name]=a
        return result
    actual=actors()
    allowed_extra=({replace} if replace else set())|set(aliases.values())
    if set(actual)-set(assets)-allowed_extra:raise RuntimeError("Unexpected actor in target; preserve existing work")
    if any(n in actual and a in actual for n,a in aliases.items()):raise RuntimeError("Both planned and source-native actor names exist")
    if replace is not None and replace not in actual and set(actual)!=set(assets):raise RuntimeError("Template actor not present; inspect partial setup first")
    fps=G.GetFps()
    rate=6000./int(fps.TickPerFrame())
    if abs(rate-float(spec["fps"]))>.05:raise RuntimeError("Target FPS mismatch")
    last=spec["shots"][-1]["frames"][1]
    T=fps.IndexedFrameTime
    if type(last) is not int or last<0 or last>1000000:raise ValueError("Invalid timeline end")
    if set(actual)==set(assets):
        if fps.RoundFrameIndex(G.GetEndTime())!=last:
            raise RuntimeError("Existing cast present; inspect timeline without resetting")
        return {"status":"cast_already_present","project":str(target),"actors":sorted(actual),
                "timeline":[0,last],"qa_pass":False,"verified":False}
    # Only this explicitly identified target's initial timeline is extended.
    G.Stop();G.SetProjectLength(T(last+1));G.SetStartTime(T(0));G.SetEndTime(T(last));G.SetPreviewEndTime(T(last));G.SetTime(T(0))
    if fps.RoundFrameIndex(G.GetEndTime())!=last:raise RuntimeError("Timeline end readback differs")
    loaded=[]
    for name,path in assets.items():
        actual=actors()
        if name in actual:continue
        alias=aliases.get(name)
        if alias and alias in actual:
            # Resume an explicitly reconciled native identity, not a second import.
            a=actual[alias]
        else:
            before={str(a.GetID()) for a in actual.values()}
            S.ClearSelectObjects()
            R.RFileIO.LoadFile(str(path))
            actual=actors()
            new=[a for a in actual.values() if str(a.GetID()) not in before]
            if len(new)!=1 or str(new[0].GetName()) not in ({name,alias} if alias else {name}):
                raise RuntimeError("Avatar import identity differs; inspect before retry: "+name)
            a=new[0]
        if str(a.GetName())!=name:
            if not alias or str(a.GetName())!=alias:raise RuntimeError("Unexpected source-native identity")
            a.SetName(name)
            if str(a.GetName())!=name:raise RuntimeError("Actor rename readback differs")
        ctl=a.GetControl("Transform")
        if not ctl:raise RuntimeError("Avatar Transform unavailable: "+name)
        t=R.RTransform();ctl.GetValue(T(0),t)
        before_cm=xyz(t.T())
        place=places[name];x,y,z=place["position_cm"]
        t.T().x,t.T().y,t.T().z=x,y,z
        angle=math.radians(place["yaw_deg"])/2
        t.R().x,t.R().y,t.R().z,t.R().w=0,0,math.sin(angle),math.cos(angle)
        ctl.SetValue(T(0),t)
        verify=R.RTransform();ctl.GetValue(T(0),verify)
        pos=[float(verify.T().x),float(verify.T().y),float(verify.T().z)]
        if any(abs(u-v)>.1 for u,v in zip(pos,(x,y,z))):raise RuntimeError("Avatar transform readback differs: "+name)
        loaded.append({"name":name,"id":str(a.GetID()),"frame":0,"before_cm":before_cm,"position_cm":pos})
    actual=actors()
    if not set(assets)<=set(actual):raise RuntimeError("Missing planned cast after import")
    location_keys=[]
    for name, keys in changes.items():
        if not keys:
            continue
        avatar = actual[name]
        control = avatar.GetControl("Transform")
        if control is None:
            raise RuntimeError("Avatar location keys unavailable: " + name)
        for frame, place in sorted(keys.items()):
            time_at_key = T(frame)
            value = R.RTransform()
            control.GetValue(time_at_key, value)
            before_cm = xyz(value.T())
            value.T().x, value.T().y, value.T().z = place["position_cm"]
            angle = math.radians(place["yaw_deg"]) / 2
            value.R().x, value.R().y, value.R().z, value.R().w = 0, 0, math.sin(angle), math.cos(angle)
            control.SetValue(time_at_key, value)
            readback = R.RTransform()
            control.GetValue(time_at_key, readback)
            if any(abs(a-b) > .1 for a,b in zip(xyz(readback.T()), place["position_cm"])):
                raise RuntimeError("Location key readback differs: " + name)
            location_keys.append({"name":name,"id":str(avatar.GetID()),"frame":frame,
                                  "before_cm":before_cm,"position_cm":xyz(readback.T())})
    removed=False
    if replace and replace in actual:
        S.RemoveObject(actual[replace])
        removed=True
    actual=actors()
    if set(actual)!=set(assets):raise RuntimeError("Cast replacement readback differs")
    S.ClearSelectObjects();G.SetTime(T(0))
    return {"status":"cast_staged","project":str(target),"actors":sorted(actual),
            "loaded":loaded,"location_keys":location_keys,"template_actor_removed":removed,
            "timeline":[0,last],"qa_pass":False,"verified":False}


def audio_mix_probe_native(root,spec,R,window,reference=None):
    """Audio-only diagnostic, not delivery render; no source or scene writes."""
    import tempfile,wave
    target=_exact_part(root,spec,R,window)
    timing_probe=reference is None
    if timing_probe:
        reference,original=_declared_timing_wav(root,spec)
    G=R.RGlobal
    params=G.GetRenderExportAudioParameter()
    original_format=str(params.strFormat)
    original_type=G.GetRenderExportType()
    start,end=G.GetStartTime(),G.GetEndTime()
    old=G.GetTime()
    with tempfile.TemporaryDirectory(prefix="story-audio-probe-") as folder:
        path=Path(folder)/"mix.wav"
        try:
            params.strFormat="wav"
            G.SetRenderExportParameter(params)
            # RenderAudio has an explicit destination and WAV format. Some
            # SDK versions expose the last image format until audio export.
            # Trust only the actual temporary PCM WAV header and native result.
            reported_format=str(G.GetRenderExportAudioParameter().strFormat)
            fmt="wav"
            status=G.RenderAudio(start,end,str(path))
            ok=status==R.RStatus.Success
            if not path.is_file():
                return {"status":"mix_export_unavailable","native_success":ok,"format":fmt,"qa_pass":False,"verified":False}
            with wave.open(str(path),"rb") as f:
                width,channels,rate=f.getsampwidth(),f.getnchannels(),f.getframerate()
                frames=f.getnframes();nonzero=0;peak=0
                if width!=2:raise RuntimeError("Audio probe expects PCM16")
                import array
                while True:
                    raw=f.readframes(48000)
                    if not raw:break
                    samples=array.array("h",raw)
                    nonzero+=sum(1 for x in samples if x)
                    peak=max(peak,max(abs(x) for x in samples))
            result={"status":"mix_measured","project":str(target),"native_success":ok,"format":fmt,
                    "channels":channels,"rate":rate,"frames":frames,"duration":frames/float(rate),"parameter_format":reported_format,
                    "nonzero_samples":nonzero,"peak_pcm16":peak,"qa_pass":False,"verified":False}
            if reference is not None and nonzero:
                result["reference_comparison"]=_compare_audio_mix(path,reference)
                if result["reference_comparison"].get("waveform_matches"):
                    import audioop
                    sample=Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio"/"snapgen_data"/"ic8_jobs"/"project_sound_review.wav"
                    with wave.open(str(path),"rb") as src,wave.open(str(sample),"wb") as dst:
                        dst.setparams((1,2,16000,0,"NONE",""))
                        points=[0,max(0,int(float(spec["lines"][0]["t"][0])*rate)-rate//2) if spec.get("lines") else 0,max(0,frames//2-rate),max(0,frames-3*rate)]
                        for i in points:
                            src.setpos(min(i,frames))
                            raw=src.readframes(rate*3)
                            if channels==2:raw=audioop.tomono(raw,2,.5,.5)
                            dst.writeframes(audioop.ratecv(raw,2,1,rate,16000,None)[0])
                    result["listening_sample"]={"path":str(sample),"seconds":[i/float(rate) for i in points]}
            if timing_probe and ok:
                inventory=inspect_sound_native(root,spec,R,window)["sound"]
                fps=G.GetFps()
                result["timeline_alignment"]=_audio_timing_alignment(
                    root,spec,path,reference,original,inventory,6000./int(fps.TickPerFrame()),
                    [fps.RoundFrameIndex(start),fps.RoundFrameIndex(end)])
                cuts=[[str(c.GetName()),int(f)] for c,f in R.RScene.GetSwitchCameraFrameIndexs(fps)]
                result["timeline_alignment"]["cut_alignment"]=_native_cut_alignment(spec,cuts)
            return result
        finally:
            params.strFormat=original_format
            G.SetRenderExportParameter(params)
            G.SetRenderExportType(original_type)
            if G.GetTime().ToFloat()!=old.ToFloat():G.SetTime(old)
            if str(G.GetRenderExportAudioParameter().strFormat)!=original_format:
                raise RuntimeError("Original audio export format not restored")


def _compare_audio_mix(actual,reference,allow_silent_tail=False):
    """Compare the audible mix to the exact cut source, allowing subframe trim."""
    import wave,audioop
    def mono(path):
        with wave.open(str(path),"rb") as f:
            rate,channels,width=f.getframerate(),f.getnchannels(),f.getsampwidth()
            duration=f.getnframes()/float(rate)
            if channels not in (1,2) or width!=2 or duration>3600:
                raise ValueError("Unsupported PCM comparison format")
            raw=f.readframes(f.getnframes())
            if channels==2:raw=audioop.tomono(raw,2,.5,.5)
            if rate!=2000:raw,_=audioop.ratecv(raw,2,1,rate,2000,None)
            return raw,duration
    a,ad=mono(actual);b,bd=mono(reference)
    if abs(ad-bd)>.08:
        if not allow_silent_tail or ad<bd:
            return {"matches":False,"duration_difference":ad-bd}
        # Ignore only a silent pad for timing, never an audible extra clip.
        tail=a[len(b)+160:]
        if tail and audioop.rms(tail,2)>max(8,audioop.rms(b,2)*.015):
            return {"matches":False,"duration_difference":ad-bd,"reason":"Audible extra tail"}
        a=a[:len(b)]
    best=None
    # Search at most +/- 40 ms, not arbitrary time warping. A mix of two
    # audible identical tracks would produce roughly double the gain.
    for shift in range(-80,81,2):
        x=a[max(shift,0)*2:];y=b[max(-shift,0)*2:]
        n=min(len(x),len(y))//2*2
        if n<1000:continue
        x=x[:n];y=y[:n]
        if audioop.rms(y,2)<10 or audioop.rms(x,2)<10:continue
        gain=audioop.findfactor(x,y)
        residual=audioop.add(x,audioop.mul(y,2,-gain),2)
        error=audioop.rms(residual,2)/float(max(1,audioop.rms(x,2)))
        row=(error,shift,gain)
        if best is None or row<best:best=row
    if best is None:return {"matches":False,"reason":"No measurable speech"}
    error,shift,gain=best
    return {"matches":bool(error<.15 and .8<=gain<=1.2),"waveform_matches":bool(error<.15 and gain>0),"relative_residual":round(error,5),
            "gain":round(gain,5),"shift_ms":shift/2.0,"duration_difference":round(ad-bd,6)}


def _pcm_window(original,active):
    """Exact unique contiguous sample match, never infer a trim from its name."""
    import wave
    with wave.open(str(original),"rb") as a,wave.open(str(active),"rb") as b:
        if a.getparams()[:3]!=b.getparams()[:3] or a.getsampwidth()!=2 or a.getnchannels() not in (1,2):
            raise ValueError("Audio trim format differs from original PCM16")
        rate=a.getframerate();stride=a.getsampwidth()*a.getnchannels()
        total=a.readframes(a.getnframes());cut=b.readframes(b.getnframes())
    if not cut or len(cut)>len(total):raise ValueError("Invalid audio trim length")
    pos=total.find(cut)
    if pos<0 or pos%stride or total.find(cut,pos+stride)>=0:
        raise ValueError("Audio is not one unique exact PCM slice of original")
    return {"offset_samples":pos//stride,"samples":len(cut)//stride,"rate":rate}


def _timing_beats(original,window,fps):
    transcript=json.loads(Path(original).with_suffix(".json").read_text(encoding="utf-8-sig"))
    start=window["offset_samples"]/window["rate"]
    end=start+window["samples"]/window["rate"]
    beats=[]
    for seg in transcript["segments"]:
        a,b=seg["t"];lo=max(a,start);hi=min(b,end)
        if hi<=lo:continue
        beats.append({**seg,"t":[round(lo-start,6),round(hi-start,6)],
                      "native_frames":[round((lo-start)*fps),round((hi-start)*fps)-1]})
    return beats


def _declared_timing_wav(root,spec):
    """Preserve canonical source. Intentional trims require exact PCM and
    a transcript rebased to the same actual audio."""
    paths=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
    raw="{DESKTOP}/"+spec["story"]+"/เสียงที่ตัดแล้ว/ท่อน"+str(spec["part"])+".wav"
    desktop=Path(paths.get("DESKTOP",str(Path.home()/"Desktop"))).resolve()
    original=(desktop/raw[len("{DESKTOP}/"):]).resolve()
    if desktop/spec["story"] not in original.parents or not original.is_file():
        raise ValueError("Missing declared original cut WAV")
    if spec["wav"]==raw:return original,original
    dec=spec.get("native_audio_alignment") or {}
    if spec.get("_workspace_segment") or dec.get("original_wav")!=raw:
        raise ValueError("Noncanonical audio requires a verified explicit whole-part trim")
    folder=(root/"deliverables"/spec["story"]/("ท่อน"+str(spec["part"])+"_สตอรี่บอร์ด")).resolve()
    rel=Path(spec["wav"]);active=(root/rel).resolve()
    if rel.is_absolute() or active.parent!=folder or active.suffix.lower()!=".wav" or not active.is_file():
        raise ValueError("Active audio must be a WAV in the exact part deliverables")
    info=_pcm_window(original,active)
    if dec.get("source_offset_samples")!=info["offset_samples"]:
        raise ValueError("Declared trim offset differs from actual PCM")
    expected=[{k:v for k,v in x.items() if k!="native_frames"} for x in _timing_beats(original,info,float(spec["fps"]))]
    transcript=json.loads(active.with_suffix(".json").read_text(encoding="utf-8-sig"))
    def timings(rows):return [(x["t"],x["text"]) for x in rows]
    if timings(transcript.get("segments",[]))!=timings(expected) or timings(spec.get("lines",[]))!=timings(expected):
        raise ValueError("Active transcript/plan must be rebased from exact original audio")
    if abs(float(transcript["len"])-info["samples"]/info["rate"])>.001:
        raise ValueError("Active transcript duration differs from exact PCM")
    return active,original


def _audio_timing_alignment(root,spec,actual,reference,original,inventory,fps,timeline):
    """Measure audible source and expose the real native frame domain."""
    import wave
    clips=inventory.get("clips",[])
    names=[x.get("name") for x in clips]
    base={"status":"unverified","plan_compatible":False,"native_fps":fps,"project_range":timeline,
          "declared_wav":str(reference),"native_sound_names":names,"issues":[]}
    if abs(fps-float(spec["fps"]))>.05 or timeline[0]!=0:
        base["issues"].append("Live FPS or start differs from planned audio timeline")
        return base
    if inventory.get("uncertain") or len(clips)>1 or any(abs(float(x.get("speed",0))-100)>.01 or abs(float(x.get("x",0)))>.01 for x in clips):
        base["issues"].append("Ambiguous, moved, or speed-changed sound clip; verify exact audio track")
        return base
    candidates=[Path(reference)]
    if Path(original)!=Path(reference):candidates.append(Path(original))
    if len(clips)==1:
        name=clips[0].get("name") or ""
        if name and PureWindowsPath(name).name==name and Path(name).name==name:
            folder=(root/"deliverables"/spec["story"]/("ท่อน"+str(spec["part"])+"_สตอรี่บอร์ด")).resolve()
            candidate=(folder/(name+".wav")).resolve()
            if candidate.parent==folder and candidate.is_file() and candidate not in candidates:candidates.append(candidate)
    for candidate in candidates:
        try:info=_pcm_window(original,candidate)
        except (OSError,ValueError,wave.Error):continue
        comparison=_compare_audio_mix(actual,candidate,allow_silent_tail=True)
        if not comparison.get("waveform_matches"):continue
        length=info["samples"]/info["rate"];frames=round(length*fps)
        plan_end=max((x["frames"][1] for x in spec.get("shots",[])),default=-1)
        declared_length=float(spec.get("length_seconds",length))
        compatible=(candidate==Path(reference) and abs(declared_length-length)<=1/fps and plan_end<frames and timeline[1]>=frames-1)
        issues=[]
        if candidate!=Path(reference):issues.append("AUDIO_SOURCE_MISMATCH: actual narration is a different verified slice; rebase storyboard and motions to this audio")
        if abs(declared_length-length)>1/fps or plan_end>=frames:issues.append("AUDIO_PLAN_RANGE: storyboard uses a different narration duration")
        if timeline[1]<frames-1:issues.append("AUDIO_PROJECT_RANGE: project ends before narration")
        range_matches=abs(timeline[1]-(frames-1))<=1
        if not range_matches:issues.append("AUDIO_PROJECT_RANGE: project end differs from narration; correct before final review/export")
        if not comparison.get("matches"):issues.append("Audio mix gain needs review; timing waveform matched")
        return {**base,"status":"aligned" if compatible else "source_or_plan_mismatch","plan_compatible":compatible,
                "range_matches":range_matches,"actual_wav":str(candidate),"waveform":comparison,
                "source_offset_samples":info["offset_samples"],"source_offset_frames":round(info["offset_samples"]/info["rate"]*fps,6),
                "audible_seconds":length,"audio_frames":frames,"native_last_frame":frames-1,
                "beats":_timing_beats(original,info,fps),"issues":issues}
    base["issues"].append("AUDIO_SOURCE_UNVERIFIED: audible mix did not match the declared WAV or an exact known original slice")
    return base


def _native_cut_alignment(spec,cuts):
    """Actual Switcher readback against the currently declared shot timeline.
    Missing cuts do not block creation; they must be fixed before final review."""
    expected=[[s.get("native_camera_name") or s["id"],int(s["frames"][0])] for s in spec.get("shots",[])]
    actual=[[str(n),int(f)] for n,f in cuts]
    remaining=list(actual);rows=[]
    for name,f in expected:
        matches=[(i,v) for i,v in enumerate(remaining) if v[0]==name]
        if not matches:
            rows.append({"camera":name,"expected_frame":f,"actual_frame":None,"delta_frames":None,"status":"missing"})
            continue
        i,v=min(matches,key=lambda a:abs(a[1][1]-f))
        remaining.pop(i);delta=v[1]-f
        rows.append({"camera":name,"expected_frame":f,"actual_frame":v[1],"delta_frames":delta,
                     "status":"aligned" if abs(delta)<=1 else "retime"})
    # A scoped shot read may legitimately contain other cuts.
    scoped=bool(spec.get("_check_audio_timing")) and expected and expected[0][1]!=0
    return {"matches":all(x["status"]=="aligned" for x in rows) and (scoped or not remaining),
            "tolerance_frames":1,"rows":rows,"extra_cuts":[] if scoped else remaining}


def _timed_audio_preflight(root,spec,R,window):
    probe=audio_mix_probe_native(root,spec,R,window)
    return probe.get("timeline_alignment",{"status":"unverified","plan_compatible":False,"issues":["Native audio mix could not be measured"]})


def inspect_sound_native(root,spec,R,window):
    import runpy
    target=_exact_part(root,spec,R,window)
    report=runpy.run_path(str(root/"scripts/ic8_sound_tracks.py"))["run"]("observe")
    hidden=report["project_sound"] is None
    return {"status":"sound_inventory","project":str(target),"sound":report,
            "project_sound_visible":not hidden,
            "notice":("Project Sound not visible. Check Timeline > Track Menu List > Project > Sound, then inspect_sound again. A silent mix cannot prove the track is empty. Do not import while hidden." if hidden else "Check existing clips and embedded audio before import."),
            "verified":False,"qa_pass":False}


def _sound_track_menu(project_visible):
    from PySide2 import QtCore,QtWidgets
    from shiboken2 import isValid
    app=QtWidgets.QApplication.instance()
    buttons=[b for b in app.allWidgets() if isValid(b) and b.objectName()=="qtTrackListToolButton" and b.isVisible() and b.isEnabled()]
    if len(buttons)!=1 or app.activePopupWidget():raise RuntimeError("Timeline menu unavailable")
    found=[]
    def read_menu():
        menu=app.activePopupWidget()
        if not menu:return
        try:
            found.append((menu.objectName(),menu.metaObject().className()))
            if isinstance(menu,QtWidgets.QMenu):
                if project_visible:
                    choices=menu.findChildren(QtWidgets.QCheckBox)
                    boxes=[b for b in choices if b.text()=="Sound" and b.isEnabled()]
                    if len(boxes)==1 and {"Project","Switcher"}.issubset({b.text() for b in choices}):
                        found.append(("sound_visible_before",boxes[0].isChecked()))
                        if not boxes[0].isChecked():boxes[0].click()
                    return
                boxes=[b for b in menu.findChildren(QtWidgets.QCheckBox) if b.text()=="Project" and b.toolTip()=="Project" and b.isEnabled()]
                if len(boxes)==1:
                    found.append(("project_visible_before",boxes[0].isChecked()))
                    if not boxes[0].isChecked():boxes[0].click()
        finally:menu.close()
    timer=QtCore.QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(read_menu)
    timer.start(350)
    if project_visible:
        from PySide2.QtTest import QTest
        views=[w for w in app.allWidgets() if isValid(w) and w.objectName()=="qtLeftGraphicsView" and w.isVisible()]
        if len(views)!=1:raise RuntimeError("Expected one Timeline")
        v=views[0]
        item=v.itemAt(30,11)
        if not item or item.toolTip()!="Project":raise RuntimeError("Project is not first in timeline")
        QTest.mouseClick(v.viewport(),QtCore.Qt.LeftButton,QtCore.Qt.NoModifier,QtCore.QPoint(v.viewport().width()-35,11))
    else:buttons[0].click()
    if not found:
        timer.stop()
        read_menu()
    return {"status":"sound_track_menu","entries":found,"qa_pass":False,"verified":False}


def prepare_sound_native(root,spec,R,window):
    import runpy,wave
    target=_exact_part(root,spec,R,window)
    if spec.get("_workspace_segment")=="2.2":
        sh,=[x for x in spec["shots"] if x["id"]=="T2_C05"]
        if sh["frames"]!=[1828,2134] or sh["acting"] or R.RScene.GetAvatars():
            raise RuntimeError("Exact road shot without an on-screen cast required")
        G=R.RGlobal;fps=G.GetFps()
        if [fps.RoundFrameIndex(G.GetStartTime()),fps.RoundFrameIndex(G.GetEndTime())]!=[0,306]:
            raise RuntimeError("Road local timeline does not match C05")
        wav=(root/"deliverables"/spec["story"]/"ท่อน2_สตอรี่บอร์ด"/"เสียงแยกสถานที่"/"2.2 ถนน.wav").resolve(strict=True)
        with wave.open(str(wav),"rb") as f:
            if (f.getframerate(),f.getnframes(),f.getnchannels())!=(48000,245280,2):
                raise RuntimeError("Road audio cut does not match checked master allocation")
            duration=f.getnframes()/float(f.getframerate())
    else:
        planned=set(_planned_cast_assets(root,spec))
        if {str(a.GetName()) for a in R.RScene.GetAvatars()}!=planned:
            raise RuntimeError("Prepare exact planned cast before audio")
        wav,_original=_declared_timing_wav(root,spec)
        with wave.open(str(wav),"rb") as f:duration=f.getnframes()/float(f.getframerate())
        if abs(duration-float(spec["length_seconds"]))>.06:raise ValueError("Cut WAV duration differs from plan")
        segment=spec.get("_workspace_segment")
        if segment:
            segment_row,=[row for row in spec["work_segments"] if row["id"]==segment]
            first,last=spec["shots"][0]["frames"][0],spec["shots"][-1]["frames"][1]
            cursor=first
            for shot in spec["shots"]:
                lo,hi=shot["frames"]
                if lo!=cursor or hi<lo:raise ValueError("Segment audio needs contiguous shot frames")
                cursor=hi+1
            G=R.RGlobal; fps=G.GetFps()
            if [fps.RoundFrameIndex(G.GetStartTime()),fps.RoundFrameIndex(G.GetEndTime())]!=[0,last]:
                raise ValueError("Segment audio needs exact local timeline")
            assets=(root/"deliverables"/spec["story"]/("ท่อน"+str(spec["part"])+"_สตอรี่บอร์ด")/"assets").resolve(strict=True)
            rel=Path(segment_row["cut_wav"])
            if rel.parent!=Path("assets") or rel.suffix.lower()!=".wav":
                raise ValueError("Declare the local segment WAV in story assets")
            segment_wav=(assets/rel.name).resolve(strict=True)
            if segment_wav.parent!=assets:
                raise ValueError("Invalid segment audio path")
            with wave.open(str(wav),"rb") as master, wave.open(str(segment_wav),"rb") as cut:
                rate=master.getframerate()
                start=round(first*rate/float(spec["fps"]))
                stop=round((last+1)*rate/float(spec["fps"]))
                total=master.getnframes()
                # The last visible frame may straddle EOF. Keep the original
                # sample tail as-is, only for the actual final storyboard frame.
                declared_last=round(float(spec["length_seconds"])*float(spec["fps"]))-1
                if last==declared_last and 0<stop-total<rate/float(spec["fps"]):
                    stop=total
                n=stop-start
                if n<1 or stop>master.getnframes() or cut.getnframes()!=stop or cut.getparams()[:3]!=master.getparams()[:3]:
                    raise ValueError("Segment WAV does not match master range or format")
                if first and (master.getsampwidth()<2 or any(cut.readframes(start))):
                    raise ValueError("Segment WAV must have silence before its first global frame")
                master.setpos(start)
                if cut.readframes(n)!=master.readframes(n):
                    raise ValueError("Segment WAV differs from the original audio samples")
            wav=segment_wav
            duration=stop/rate
    inv=runpy.run_path(str(root/"scripts/ic8_sound_tracks.py"))
    probe,correct=inv["run"],inv["single_correct"]
    before=probe("observe")
    if before["project_sound"] is None:
        return _sound_track_menu(any(r["name"]=="Project" and r["visible"] for r in before["rows"]))
    cc_placeholder={}
    if not before["uncertain"] and any(before["visemes"].values()) and not before["clips"] and spec.get("_workspace_segment") and len(spec["shots"])==1 and spec["shots"][0]["frames"][0]>1:
        who=(spec.get("native_stage") or {}).get("initial_native_cc_handoff")
        if who and {n:c for n,c in before["visemes"].items() if c}=={who:1}:
            actor,=[a for a in R.RScene.GetAvatars() if a.GetName()==who]
            v=actor.GetVisemeComponent()
            if v.GetClipCount()==1:
                c=v.GetClip(0);tick=R.RGlobal.GetFps().TickPerFrame()
                start=c.ClipTimeToSceneTime(R.RTime.FromValue(0)).ToFloat();length=c.GetClipLength().ToFloat()
                if start==0 and 0<=length<=tick:
                    prior=audio_mix_probe_native(root,spec,R,window,reference=wav)
                    if prior.get("native_success") and prior.get("nonzero_samples")==0:
                        cc_placeholder={who:1}
    if before["uncertain"] or (any(before["visemes"].values()) and not cc_placeholder):
        return {"status":"blocked","issues":["Ambiguous audio or embedded viseme audio; no duplicate import"],"sound":before,"qa_pass":False,"verified":False}
    if correct(before,wav.stem):
        return {"status":"already_imported","project":str(target),"sound":before,"duration":duration,"qa_pass":False,"verified":False}
    if before["clips"]:
        return {"status":"blocked","issues":["Existing audio clips; preserve them"],"sound":before,"qa_pass":False,"verified":False}
    # No UI toggle is needed. If the Timeline hides Project Sound, measure
    # the actual complete project mix through the public SDK. This is only
    # an audible-mix check; hidden/muted track inventory remains unverified.
    mix_before=None
    if before["project_sound"] is None:
        mix_before=audio_mix_probe_native(root,spec,R,window,reference=wav)
        comparison=mix_before.get("reference_comparison",{})
        if mix_before.get("native_success") and comparison.get("waveform_matches"):
            return {"status":"already_imported_mix_verified" if comparison.get("matches") else "existing_source_mix_gain_review",
                    "project":str(target),"mix":mix_before,"track_inventory_verified":False,"qa_pass":False,"verified":False}
        # A silent mix cannot prove the absence of muted or hidden clips.
        return {"status":"blocked","issues":["Hidden Project Sound inventory is unverified; do not duplicate audio"],"mix":mix_before,"qa_pass":False,"verified":False}
    R.RGlobal.Stop()
    R.RGlobal.SetTime(R.RGlobal.GetFps().IndexedFrameTime(0))
    R.RScene.ClearSelectObjects()
    if R.RScene.GetSelectedObjects():raise RuntimeError("Selection not cleared before Project Sound import")
    status=R.RFileIO.LoadFile(str(wav))
    from PySide2 import QtWidgets
    QtWidgets.QApplication.instance().processEvents()
    after=probe("observe")
    good=correct(after,wav.stem) and {n:c for n,c in after["visemes"].items() if c}==cc_placeholder
    mix_after=audio_mix_probe_native(root,spec,R,window,reference=wav)
    match=bool(mix_after.get("native_success") and mix_after.get("reference_comparison",{}).get("matches"))
    return {"status":"sound_imported_mix_verified" if match else "import_issued_unverified","project":str(target),
            "native_load_success":status==R.RStatus.Success,"track_inventory_verified":bool(good),
            "sound":{k:after[k] for k in ("project_sound","clips","uncertain","visemes")},
            "mix_before":mix_before,"mix":mix_after,"duration":duration,"qa_pass":False,"verified":False}


def save_progress_native(root,spec,R,window):
    target=_exact_part(root,spec,R,window)
    old=target.stat()
    # A clean caption is insufficient: loading a motion for inspection can clear
    # the modified flag without persisting earlier native edits. Explicit save
    # requests must verify a fresh write to the exact canonical project.
    if _reported_project_path(R,window.windowTitle())!=target:
        raise RuntimeError("Canonical project path changed before save")
    # A blend triangle affects animation, not on/off visibility. Never save
    # a scoped background walker that switches visibility in a camera take.
    if any("background_visibility_scope" in a for sh in spec["shots"] for a in sh["acting"]):
        avatars={str(a.GetName()):a for a in R.RScene.GetAvatars()}
        T=R.RGlobal.GetFps().IndexedFrameTime
        for sh in spec["shots"]:
            lo,hi=sh["frames"]
            for entry in sh["acting"]:
                limits=entry.get("background_visibility_scope")
                if limits is None:continue
                first,last=limits
                if not 0<=first<=lo<=hi==last or lo-first>120:raise ValueError("Invalid background-cast lead")
                actor=avatars.get(entry["actor"])
                if actor is None or (first>0 and actor.IsVisible(T(first-1))) or actor.IsVisible(T(last+1)):
                    raise RuntimeError("Background presence outside planned shot: "+entry["actor"])
                bad=[f for f in range(first,last+1) if not actor.IsVisible(T(f))]
                if bad:raise RuntimeError("Hard background visibility cut at "+str(bad[0])+": "+entry["actor"])
    R.RFileIO.SaveProject(str(target))
    after=target.stat()
    verified=(_reported_project_path(R,window.windowTitle())==target and not window.windowTitle().rstrip().endswith("*") and after.st_size>0 and after.st_mtime_ns!=old.st_mtime_ns)
    return {"status":"saved_progress" if verified else "save_issued_unverified","project":str(target),
            "bytes":after.st_size,"qa_pass":False,"verified":verified}


def project_copy_plan(root,spec,request):
    """Resolve an explicit new Save As target. Never adopt a different file as canonical."""
    root=Path(root).resolve()
    story,part=spec.get("story"),spec.get("part")
    if not isinstance(story,str) or not story.strip() or story in (".","..") or any(c in story for c in "/\\:\x00") or type(part) is not int or part<1:
        raise ValueError("Invalid story/part")
    if not isinstance(request,dict) or set(request)-{"source","title","name","dry_run"} or not {"source","title","name"}.issubset(request):
        raise ValueError("project_copy requires source (absolute saved .iProject), title (exact current title), name (new .iProject filename), optional dry_run")
    dry=request.get("dry_run",True)
    raw,title,name=(request[k] for k in ("source","title","name"))
    if type(dry) is not bool or any(not isinstance(x,str) or not x.strip() or len(x)>2048 or "\x00" in x for x in (raw,title,name)):
        raise ValueError("Invalid project_copy values")
    if len(name)>180 or name!=name.strip() or any(c in name for c in '/\\:*?"<>|') or any(ord(c)<32 for c in name) or name.endswith((".", " ")):
        raise ValueError("Destination must be one safe new filename")
    if Path(name).suffix.casefold()!=".iproject" or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?",name):
        raise ValueError("Invalid new .iProject filename")
    if re.fullmatch(r"\u0e17\u0e48\u0e2d\u0e19[0-9]+(?:\.[0-9]+)?\.iproject",name,re.I):
        raise ValueError("Save As must not use an existing or reserved canonical part/segment name")
    reg=json.loads((root/"stories"/(story+".json")).read_text(encoding="utf-8-sig"))
    if reg.get("name")!=story or sum(isinstance(p,dict) and str(p.get("n"))==str(part) for p in reg.get("parts",[]))!=1:
        raise ValueError("Exact registered story and part required")
    cfg=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
    saved=Path(cfg["SAVE"]).resolve(strict=True)
    folder=(saved/story).resolve(strict=True)
    if not folder.is_dir() or folder.parent!=saved:raise ValueError("Invalid configured story SAVE folder")
    declared={PureWindowsPath(str(spec.get("project",""))).name.casefold()}
    declared.update(PureWindowsPath(str(x.get("project",""))).name.casefold() for x in spec.get("work_segments",[]) if isinstance(x,dict))
    if name.casefold() in declared:raise ValueError("Destination reserved by existing part/segment")
    source0=Path(raw)
    if not source0.is_absolute() or source0.suffix.casefold()!=".iproject" or source0.is_symlink():
        raise ValueError("Source must be an absolute saved .iProject file")
    source=source0.resolve(strict=True)
    roots=[root]+[Path(cfg[k]).resolve() for k in ("SAVE","DRIVE","DESKTOP") if isinstance(cfg.get(k),str) and cfg[k]]
    if not any(p in source.parents for p in roots) or not source.is_file() or source.stat().st_size<=0:
        raise ValueError("Source is not an existing project in a configured project folder")
    actual=re.sub(r"^iClone(?:\s+\d+)?\s*[-\u2013\u2014]\s*","",title.rstrip(" *"),flags=re.I)
    if not re.match(r"^iClone(?:\s+\d+)?\s*[-\u2013\u2014]\s*",title,flags=re.I) or PureWindowsPath(actual).name.casefold()!=source.name.casefold():
        raise ValueError("Expected current title does not match source project filename")
    target=folder/name
    if target.is_symlink() or target.exists() or any(p.name.casefold()==name.casefold() for p in folder.iterdir()):
        raise FileExistsError("Save As destination exists; do not overwrite: "+str(target))
    if source==target or target.parent!=folder:raise ValueError("Source and destination must be distinct")
    st=source.stat()
    return {"source":str(source),"title":title,"name":name,"target":str(target),"dry_run":dry,
            "source_stamp":[st.st_size,st.st_mtime_ns],"story":story,"part":part}

def save_as_native(root,spec,R,window):
    """One explicit save of the actual open project to a NEW file; never switch/reload."""
    expiry=spec.get("_prepare_expires",0)
    if type(expiry) not in (int,float) or not time.time()<=expiry<=time.time()+180:
        raise RuntimeError("Expired native Save As request")
    planned=spec.get("_project_copy_plan")
    if not isinstance(planned,dict) or planned.get("dry_run") is not False:raise ValueError("Explicit non-dry-run Save As request required")
    current=project_copy_plan(root,spec,{k:planned[k] for k in ("source","title","name","dry_run")})
    if current!=planned:raise RuntimeError("Source or target changed since Save As planning; no save")
    source=Path(current["source"]);target=Path(current["target"])
    if window.windowTitle()!=current["title"] or _reported_project_path(R,window.windowTitle())!=source:
        raise RuntimeError("Actual native current project differs from explicitly identified source; no save")
    if R.RGlobal.IsPlaying():raise RuntimeError("Timeline playing; no save")
    # Existing watcher serializes this native request. Never silently overwrite.
    if target.exists() or target.is_symlink():raise FileExistsError("Destination appeared; no save")
    issued=False
    status=None
    error=None
    try:
        issued=True
        status=R.RFileIO.SaveProject(str(target))
    except Exception as e:
        error=str(e)
    st=source.stat()
    source_unchanged=[st.st_size,st.st_mtime_ns]==current["source_stamp"]
    present=target.is_file() and not target.is_symlink() and target.stat().st_size>0
    try:
        exact_path=present and _reported_project_path(R,window.windowTitle())==target
    except (OSError,ValueError,RuntimeError):
        exact_path=False
    success=bool(error is None and status==R.RStatus.Success and present and exact_path and source_unchanged and not window.windowTitle().rstrip().endswith("*"))
    return {"status":"saved_copy" if success else "save_issued_unverified",
            "source":str(source),"project":str(target),"title":window.windowTitle(),
            "native_status":str(status),"error":error,"issued":issued,"file_present":bool(present),
            "bytes":target.stat().st_size if present else 0,"source_size_mtime_unchanged":source_unchanged,
            "verified":success,"scene_changed":False,"project_identity_changed":bool(exact_path),
            "qa_pass":False,"render_authorized":False,"canonical_record_changed":False,
            "note":"A separate saved project is not automatically the canonical part or a passed production target. Inspect any unverified result before retry."}


def motion_scope_rows(rows, lo, end):
    """Predict only the two scoped clip breaks; reject ambiguous topology."""
    hits=[r for r in rows if r[0]<end and r[1]>lo]
    if len(hits)!=1 or hits[0][0]>lo or hits[0][1]<end:
        raise ValueError("One covering motion clip required; preserve existing clips")
    a,b,n=hits[0]
    if any(x[0]<y[1] and y[0]<x[1] for i,x in enumerate(rows) for y in rows[i+1:]):
        raise ValueError("Overlapping motion clips; preserve existing clips")
    split=[]
    for x,y,label in rows:
        boundaries=[x]+[k for k in (lo,end) if x<k<y]+[y]
        split.extend((l,h,label) for l,h in zip(boundaries,boundaries[1:]))
    return sorted(split)



def apply_import_fades(R,fps,component,imported,start,end,spec,shot,name,*,isolated=False):
    """Author only handle data, never move/resize a neighbor or change Switch."""
    tick_ms=float(fps.TickPerFrame())
    rate=6000.0/tick_ms
    T=fps.IndexedFrameTime
    frames=lambda v:(v.ToFloat() if hasattr(v,"ToFloat") else float(v))/tick_ms
    def span(c):
        a=fps.RoundFrameIndex(c.ClipTimeToSceneTime(T(0)))
        return a,a+fps.RoundFrameIndex(c.GetClipLength())
    def get(c):
        raw=list(c.GetTransitionData())
        if len(raw)!=4:raise RuntimeError("Missing native fade handles")
        return raw,[frames(v) for v in raw]
    def put(c,raw,new):
        value=[R.RTime.FromValue(round(v*tick_ms)) if hasattr(a,"ToFloat") else type(a)(round(v*tick_ms))
               for a,v in zip(raw,new)]
        vector_type=getattr(R,"TimeVector",None)
        if vector_type is not None:
            native=vector_type()
            for item in value:native.append(item)
            value=native
        status=c.SetTransitionData(value)
        if status is not None and status!=R.RStatus.Success:raise RuntimeError("Native SetTransitionData failed")
        if any(abs(a-b)>.51 for a,b in zip(get(c)[1],new)):
            raise RuntimeError("Fade handles changed during native readback")
    def room_compatible(a,b):
        stage=(spec.get("native_stage") or {}).get("shot_placements") or {}
        covers=[q for q in spec["shots"] if q["frames"][0]<b and a<=q["frames"][1]]
        return bool(covers) and all(q.get("scene")==shot.get("scene")
            and any(x.get("actor")==name and x.get("visible",True) for x in q.get("acting") or [])
            and (stage.get(q["id"]) or {}).get(name)==(stage.get(shot["id"]) or {}).get(name)
            for q in covers)
    all_clips=[(span(c),c) for c in (component.GetClip(i) for i in range(component.GetClipCount()))]
    peers=[(x,c) for x,c in all_clips if x!=(start,end)]
    if any(a<end and start<b for (a,b),_ in peers):
        raise RuntimeError("Clip bodies overlap; did not author fades")
    base=get(imported)
    work=[[imported,base[0],base[1][:],base[1]]]
    receipts=[]
    nominal=max(2,math.ceil(.25*rate))
    length=end-start
    for side in ("in","out"):
        if side=="in":
            options=sorted([(x,c) for x,c in peers if x[1]<=start],key=lambda v:v[0][1],reverse=True)
        else:
            options=sorted([(x,c) for x,c in peers if x[0]>=end],key=lambda v:v[0][0])
        neighbour=options[0] if options else None
        handle=min(nominal,max(0,length//3))
        if handle<2:continue
        if neighbour and not isolated:
            (a,b),other=neighbour
            prev_end,next_start=(b,start) if side=="in" else (end,a)
            gap=next_start-prev_end
            width=min(nominal,max(0,(b-a)//3),max(0,length//3))
            first,last=prev_end-width,next_start
            if 0<=gap<=round(.35*rate) and width>=2 and first>=0 and room_compatible(first,last+1):
                raw,old=get(other)
                vals=old[:]
                if side=="in":
                    vals[2:]=[last-first,-width]; work[0][2][:2]=[last-first,0]
                else:
                    vals[:2]=[last-first,0]; work[0][2][2:]=[last-first,-width]
                work.append([other,raw,vals,old])
                receipts.append({"edge":side,"mode":"paired_x","window":[first,last],"neighbour":[a,b]})
                continue
        if side=="in":
            work[0][2][:2]=[handle,handle]
            window=[start,start+handle]
        else:
            work[0][2][2:]=[handle,-handle]
            window=[end-handle,end]
        receipts.append({"edge":side,"mode":"single_triangle","window":window})
    attempted=[]
    try:
        for c,raw,new,old in work:
            if new==old:continue
            attempted.append((c,raw,old))
            put(c,raw,new)
        observed=[span(component.GetClip(i)) for i in range(component.GetClipCount())]
        if sorted(observed)!=sorted(s for s,_ in all_clips):
            raise RuntimeError("Fade operation changed clip spans")
    except Exception:
        for c,raw,old in reversed(attempted):put(c,raw,old)
        raise
    return receipts


def angelo_walk_check(samples):
    """World Z, independent of actor height, heading and root travel."""
    ratios={}
    for frame,joints in samples.items():
        hip,head=(joints.get(n) for n in ("Hip","Head"))
        if not hip or not head or len(hip)!=3 or len(head)!=3:
            raise RuntimeError("Missing CC Hip/Head at frame "+str(frame))
        length=math.dist(hip,head)
        if not math.isfinite(length) or length<1e-5:
            raise RuntimeError("Invalid torso at frame "+str(frame))
        ratios[str(frame)]=round((head[2]-hip[2])/length,4)
    if not ratios:raise RuntimeError("No walk samples")
    return {"vertical_fraction":ratios,"folded_frames":[int(f) for f,r in ratios.items() if r<.5]}


def scoped_body_motion_native(root,spec,R,window,plan):
    """Use installed PreLoadMotion/BreakClip/LoadMotion, limited to one board shot."""
    import story_panel
    target=_exact_part(root,spec,R,window)
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    shots=[x for x in spec["shots"] if x["id"]==plan["shot"]]
    if len(shots)!=1:raise ValueError("Exact storyboard shot required")
    shot=shots[0];lo,hi=shot["frames"];end=hi+1
    cut_in=lo
    action_frames=plan.get("action_frames")
    if action_frames is not None:
        if (not isinstance(action_frames,(list,tuple)) or len(action_frames)!=2
            or any(type(f) is not int for f in action_frames)
            or not (lo+6<=action_frames[0]<action_frames[1]<=hi-6
                    or (plan.get("mode")=="remove_exact_trial"
                        and lo-30<=action_frames[0]<=lo-15 and action_frames[1]==hi))
            or action_frames[1]-action_frames[0]<30
            or not spec.get("_workspace_segment") or len(spec["shots"])!=1
            or not plan.get("allow_empty_gap") or plan.get("preroll_frames")
            or plan.get("mode") not in ("inspect","apply","remove_exact_trial")):
            raise ValueError("Action interval requires a bounded isolated shot with empty body coverage")
        lo,hi=action_frames
        end=hi+1
    preroll=plan.get("preroll_frames",0)
    if preroll:
        if (type(preroll) is not int or not 15<=preroll<=30 or lo<preroll+1
            or not spec.get("_workspace_segment") or len(spec["shots"])!=1
            or not plan.get("allow_empty_gap") or plan.get("mode") not in ("inspect","apply")):
            raise ValueError("Pre-roll requires an otherwise empty isolated shot project")
        lo-=preroll
    name=plan["actor"]
    angelo_walk=any(a.get("actor")==name and a.get("travel") and
                    "angelo" in str(a.get("motion_source","")).casefold() and
                    re.search(r"เดิน|\bwalk(?:ing)?\b",str(a.get("action","")),re.I)
                    for a in shot["acting"])
    if not any(x["actor"]==name and (x.get("body_mode")=="motion" or
        (plan["mode"] in ("inspect","remove_exact_trial") and x.get("body_mode")=="pose")) for x in shot["acting"]):
        raise ValueError("Actor/required motion not in this shot")
    matches=[a for a in S.GetAvatars() if a.GetName()==name]
    if len(matches)!=1 or name not in _planned_cast_assets(root,spec):raise ValueError("Exact planned cast required")
    actor=matches[0];sk=actor.GetSkeletonComponent();ticks=float(fps.TickPerFrame())
    file_route=story_panel.body_motion_file_route(shot,name)
    def row(c):
        a=fps.RoundFrameIndex(c.ClipTimeToSceneTime(R.RTime.FromValue(0)))
        b=a+fps.RoundFrameIndex(c.GetClipLength())
        return (a,b,str(c.GetRtsLayerControlName()))
    def rows():return sorted(row(sk.GetClip(i)) for i in range(sk.GetClipCount()))
    before=rows()
    if plan["mode"]=="normal_library_walk":
        import native_insert_walk
        from PySide2 import QtCore as C, QtWidgets as W
        if G.IsPlaying() or W.QApplication.instance().activeModalWidget():
            raise RuntimeError("Scene currently busy")
        expected=[tuple(x) for x in plan["expected_before"]]
        original_left,previous,original_right=expected
        names={"walking(11)_mixamo","female_walk_mixamo","standard_walk_mixamo","unarmed_walk_forward_mixamo"}
        residual=[(353,425,"female_walk_mixamo(0)"),(497,569,"female_walk_mixamo(2)")]
        if before!=residual:
            raise RuntimeError("Unrecognized remaining short trials; no edits: "+str(before))
        lib=Path(json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))["MOTION"]).resolve()
        allowed=("female_walk_mixamo.rlMotion","standard_walk_mixamo.rlMotion","unarmed_walk_forward_mixamo.rlMotion")
        candidates={}
        for item in plan["paths"]:
            src=Path(item).resolve()
            if lib not in src.parents or src.name not in allowed or not src.is_file():raise RuntimeError("Unexpected motion library entry")
            candidates[src.name]=src
        if set(candidates)!=set(allowed):raise RuntimeError("Require named arms-down candidates")
        joints={str(b.GetName())[8:]:b for b in sk.GetSkinBones() if str(b.GetName()).startswith("CC_Base_")}
        selection=list(S.GetSelectedObjects())
        oldtime=G.GetTime();results=[];winner=None
        camera,=[c for c in S.GetCameras() if c.GetName()==shot["id"]]
        def seek(f,wait=33):
            G.SetTime(T(f));actor.Update();G.ForceViewportUpdate()
            loop=C.QEventLoop();C.QTimer.singleShot(wait,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
            return {n:xyz(joints[n].WorldTransform().T()) for n in ("Hip","Head","L_Foot","R_Foot","L_Hand","R_Hand","L_Forearm","R_Forearm")}
        def inside():
            return [sk.GetClip(i) for i in range(sk.GetClipCount()) if lo<=row(sk.GetClip(i))[0]<end]
        def cleanup():
            for _ in range(9):
                fresh=inside()
                if not fresh:break
                sk.DeleteClip(fresh[-1])
            if len(rows())>1 or any(r[0]!=0 for r in rows()):
                raise RuntimeError("Unexpected changes outside C02; do not save: "+str(rows()))
        former_settings=G.GetMotionSettingOptions()
        G.SetMotionSettingOptions(R.EMotionSettingOption_AlignActorMotion)
        cleanup()
        if rows():raise RuntimeError("Expected only the two trial clips before restoring neutral")
        base=sk.AddClip(T(0))
        if not base:raise RuntimeError("Could not restore expected leading body base")
        base.SetLength(T(lo))
        original_left=row(base)
        def load(src,f):
            seek(f)
            status=R.RFileIO.LoadFile(str(src))
            c=sk.GetClipByTime(T(f))
            if status!=R.RStatus.Success or not c or row(c)[0]!=f:raise RuntimeError("Library motion failed to insert")
            return c
        def assess(lo0,hi0):
            data=[seek(f) for f in range(lo0+3,hi0,5)]
            gait=native_insert_walk.gait_metrics(data)
            hands=sum(all(p[s+"_Hand"][2]<p[s+"_Forearm"][2]-4 and p[s+"_Hand"][2]<p["Hip"][2]+14 for s in "LR") for p in data)
            return gait,hands,len(data)
        try:
            tail=[sk.GetClip(i) for i in range(sk.GetClipCount()) if row(sk.GetClip(i))==original_right]
            if tail:sk.DeleteClip(tail[0])
            cleanup();S.ClearSelectObjects();S.SelectObject(actor)
            short_walk=None
            for name in allowed:
                try:
                    c=load(candidates[name],lo)
                    raw=row(c)[1]-lo
                    if not 58<=raw<=110:raise RuntimeError("Expected normal single-cycle source")
                    gait,hands,count=assess(lo,min(lo+raw-2,end))
                    item={"file":name,"frames":raw,"gait":gait,"hands_down":[hands,count]}
                    results.append(item)
                    if hands<count-1 or not (gait["qualified"] or min(gait["ankle_lift_cm"].values())>2.5):continue
                    if short_walk is None:short_walk=(name,raw,item)
                    c.SetLength(T(end-lo))
                    if row(c)[1]==end:
                        g,h,n=assess(end-72,end-1)
                        item.update(late_gait=g,late_hands=[h,n],loop_count=c.GetLoopCount())
                        if g["qualified"] and h>=n-1 and rows()[0]==original_left and rows()[-1][1]==end:
                            winner=item
                            break
                    cleanup()
                    p=lo;clips=[];seams=[]
                    while end-p>=raw:
                        next_clip=load(candidates[name],p)
                        if row(next_clip)[1]!=p+raw:raise RuntimeError("Cycle length changed")
                        clips.append(next_clip);p+=raw
                    if end>p:
                        tail=clips[-1]
                        tail.SetLength(T(end-row(tail)[0]))
                    if rows()[0]!=original_left or rows()[-1][1]!=end:raise RuntimeError("Native repeat touched an adjacent shot")
                    for seam in range(lo+raw,p,raw):
                        s0=seek(seam-1);s1=seek(seam)
                        seams.append(round(math.dist(s0["Hip"],s1["Hip"]),2))
                    g,h,n=assess(end-72,end-1)
                    item.update(repeat_gait=g,repeat_hands=[h,n],root_seam_jumps_cm=seams)
                    if max(seams,default=0)<12 and g["qualified"] and h>=n-1:
                        winner=item
                        break
                except RuntimeError as e:
                    results.append({"file":name,"issue":str(e)})
                finally:
                    if winner is None:cleanup()
            if winner is None and short_walk is not None:
                name,raw,item=short_walk
                start=end-raw
                base.SetLength(T(start))
                c=load(candidates[name],start)
                if row(c)[:2]!=(start,end):raise RuntimeError("Short natural walk fell outside the exact card")
                winner={**item,"short_variant":[start,end-1]}
            if winner is None:
                # Roll back only the rejected shot, holding its original relaxed lead-in
                # rather than leaving any armed walk or experimental keys on the actor.
                base.SetLength(T(spec["shots"][-1]["frames"][1]+1))
                return {"status":"rejected_arm_motion_removed","shot":shot["id"],"trials":results,"spans":rows(),"qa_pass":False}
            next_neutral=sk.AddClip(T(end))
            if not next_neutral:raise RuntimeError("Could not restore the next neutral range")
            next_neutral.SetLength(T(spec["shots"][-1]["frames"][1]+1-end))
            if rows()[-1][:2]!=original_right[:2]:raise RuntimeError("Next range does not match the original boundary")
            S.SetCurrentCamera(camera)
            frames=[lo+24,lo+48,(lo+hi)//2,hi-25] if "short_variant" not in winner else [start+6,start+15,start+26,hi-12]
            out=Path(os.environ["TEMP"])/"DamTapPet-C02-Ordinary-Library-Walk"
            out.mkdir(exist_ok=True); images=[]
            for f in frames:
                seek(f,95)
                if S.GetCurrentCamera().GetID()!=camera.GetID():break
                x=out/(str(f)+".png")
                if not x.exists():G.RenderImage(str(x))
                if x.is_file() and x.stat().st_size>100:images.append(str(x))
            seek(frames[1],95)
            return {"status":"ordinary_library_walk_ready","shot":shot["id"],"trials":results,"winner":winner,"spans":rows(),"images":images,"qa_pass":False}
        finally:
            G.SetMotionSettingOptions(former_settings)
            S.ClearSelectObjects()
            for o in selection:S.SelectObject(o)
            actor.Update();G.ForceViewportUpdate()
    if plan["mode"]=="ordinary_walk_hands":
        from PySide2 import QtCore as C, QtWidgets as W
        if G.IsPlaying() or W.QApplication.instance().activeModalWidget():
            raise RuntimeError("Wait for the active shot to be idle")
        if [list(x) for x in before]!=plan["expected_before"] or (lo,end,"walking(11)_mixamo") not in before:
            raise RuntimeError("The exact rejected arm pose is not in this shot")
        clip,=[sk.GetClip(i) for i in range(sk.GetClipCount()) if row(sk.GetClip(i))==(lo,end,"walking(11)_mixamo")]
        if abs(clip.GetSpeed()-1)>1e-5:raise RuntimeError("Preserve exact leg motion")
        pattern=re.compile(r"CC_Base_[LR]_(?:Clavicle|Upperarm|Forearm|Hand|(?:Thumb|Index|Mid|Ring|Pinky)[123])$")
        arms={str(b.GetName()):b for b in sk.GetSkinBones() if pattern.fullmatch(str(b.GetName()))}
        anatomical={str(b.GetName())[8:]:b for b in sk.GetSkinBones() if str(b.GetName()).startswith("CC_Base_")}
        if len(arms)!=38:raise RuntimeError("Wrong upper limb skeleton")
        camera,=[c for c in S.GetCameras() if c.GetName()==shot["id"]]
        oldtime=G.GetTime();oldcamera=S.GetCurrentCamera()
        def seek(f,wait=34):
            G.SetTime(T(f));actor.Update();G.ForceViewportUpdate()
            loop=C.QEventLoop();C.QTimer.singleShot(wait,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
        def world(k):return xyz(anatomical[k].WorldTransform().T())
        def diff(a,b):return [x-y for x,y in zip(a,b)]
        def dot(a,b):return sum(x*y for x,y in zip(a,b))
        def norm(a):return [x/max(.0001,math.sqrt(dot(a,a))) for x in a]
        def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
        def rotate(v,q):
            u=[float(q.X()),float(q.Y()),float(q.Z())];w=float(q.W())
            r=cross(u,v);s=cross(u,r)
            return [x+2*w*y+2*z for x,y,z in zip(v,r,s)]
        def angles(want,native):
            return [float(x) for x in want.Multiply(native.Inverse()).ToRotationMatrix().ToEulerAngle(R.EEulerOrder_XYZ,0.,0.,0.)[:3]]
        def pose():
            hip=world("Hip");side=norm(diff(world("L_Upperarm"),world("R_Upperarm")));ahead=norm(cross(side,[0.,0.,1.]))
            arms_now={s:{"hand_z_from_hip":round(world(s+"_Hand")[2]-hip[2],2),
                         "hand_z_from_elbow":round(world(s+"_Hand")[2]-world(s+"_Forearm")[2],2),
                         "hand_side_cm":round(dot(diff(world(s+"_Hand"),hip),side),2),
                         "hand_forward_cm":round(dot(diff(world(s+"_Hand"),hip),ahead),2)}
                      for s in "LR"}
            return arms_now,[world(k) for k in ("Hip","L_Foot","R_Foot")]
        keys=sorted(set(range(lo,hi+1,6))|{hi})
        probe=[lo+11,lo+26,lo+44,lo+65,lo+90,(hi+lo)//2,hi-16]
        controls={}
        try:
            seek(lo-1)
            relaxed={k:n.LocalTransform().R() for k,n in arms.items()}
            neutral_values,_=pose()
            if not all(p["hand_z_from_elbow"]<-5 and abs(p["hand_side_cm"])>7 for p in neutral_values.values()):
                raise RuntimeError("Adjacent original frame is not a usable relaxed hands-down reference")
            for k,n in arms.items():
                db=clip.GetControl("Layer",n).GetDataBlock()
                ctrls=[db.GetControl("Rotation/Rotation"+ax) for ax in "XYZ"]
                if any(c is None for c in ctrls):raise RuntimeError("Missing native arm-only motion control")
                controls[k]=ctrls
            refs={};oldlegs={};beforearms={}
            for f in probe:
                seek(f)
                beforearms[f],oldlegs[f]=pose()
            for f in keys:
                seek(f)
                side=norm(diff(world("L_Upperarm"),world("R_Upperarm")))
                ahead=norm(cross(side,[0.,0.,1.]))
                phase=max(-1.,min(1.,dot(diff(world("L_Foot"),world("R_Foot")),ahead)/24.))
                changes={}
                for k,n in arms.items():
                    want=relaxed[k]
                    if k.endswith("_Upperarm"):
                        axis=rotate(side,n.GetParent().WorldTransform().R().Inverse())
                        swing=R.RQuaternion();swing.FromAxisAngle(R.RVector3(*axis),math.radians((1 if "_L_" in k else -1)*phase*7.5))
                        want=swing.Multiply(want)
                    changes[k]=angles(want,n.LocalTransform().R())
                refs[f]=changes
            for f in keys:
                t=clip.SceneTimeToClipTime(T(f))
                for k,v in refs[f].items():
                    for c,x in zip(controls[k],v):c.SetValue(t,x)
            rows=[];good=0;max_leg_change=0.
            for f in probe:
                seek(f)
                aa,leg=pose()
                for p in aa.values():
                    good+=int(p["hand_z_from_elbow"]<-6 and p["hand_z_from_hip"]<13)
                max_leg_change=max(max_leg_change,*[math.dist(x,y) for x,y in zip(leg,oldlegs[f])])
                rows.append({"frame":f,"arms":aa})
            ok=good==2*len(probe) and max_leg_change<.2
            if not ok:
                return {"status":"arm_review_incomplete","shot":shot["id"],"before":beforearms,"after":rows,"legs_delta_cm":max_leg_change,"qa_pass":False}
            S.SetCurrentCamera(camera)
            folder=Path(os.environ["TEMP"])/"DamTapPet-C02-HandsDown-Review"
            folder.mkdir(exist_ok=True)
            images=[]
            for f in (lo+26,lo+65,(hi+lo)//2):
                seek(f,110)
                if S.GetCurrentCamera().GetID()!=camera.GetID():break
                p=folder/(str(f)+".png")
                if not p.exists():G.RenderImage(str(p))
                if p.is_file() and p.stat().st_size>100:images.append(str(p))
            seek(lo+26,100)
            return {"status":"ordinary_walk_arms_verified","shot":shot["id"],"arms":rows,"legs_delta_cm":max_leg_change,"images":images,"qa_pass":False}
        finally:
            actor.Update();G.ForceViewportUpdate()
    if plan["mode"]=="play_unit_walk":
        from PySide2 import QtCore as C, QtWidgets as W
        if G.IsPlaying() or W.QApplication.instance().activeModalWidget():
            raise RuntimeError("Need the live shot idle for review")
        if [list(x) for x in before]!=plan["expected_before"] or (lo,end,"walking(11)_mixamo") not in before:
            raise RuntimeError("Verified walk track changed before playback")
        camera,=[c for c in S.GetCameras() if c.GetName()==shot["id"]]
        G.SetTime(T(lo));S.SetCurrentCamera(camera);G.ForceViewportUpdate()
        if S.GetCurrentCamera().GetID()!=camera.GetID():raise RuntimeError("Exact review camera could not be selected")
        loop=C.QEventLoop();timer=C.QTimer();timer.setInterval(24)
        state={"samples":[],"broke":False}; started=time.perf_counter()
        joints={str(b.GetName())[8:]:b for b in sk.GetSkinBones() if str(b.GetName()).startswith("CC_Base_")}
        def sample():
            f=fps.RoundFrameIndex(G.GetTime())
            if S.GetCurrentCamera().GetID()!=camera.GetID() or W.QApplication.instance().activeModalWidget():
                state["broke"]=True;loop.quit();return
            if G.IsPlaying() and lo<=f<end and (not state["samples"] or f>state["samples"][-1][0]):
                h,l,r=[xyz(joints[k].WorldTransform().T()) for k in ("Hip","L_Foot","R_Foot")]
                state["samples"].append([f,h,l,r])
            if f>=hi or (time.perf_counter()-started>1.0 and not G.IsPlaying()) or time.perf_counter()-started>15:
                loop.quit()
        timer.timeout.connect(sample)
        timer.start()
        try:
            G.Play(T(lo),T(hi));loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
        finally:
            timer.stop()
            if G.IsPlaying():G.Stop()
        rows=state["samples"]
        measured=None
        if len(rows)>=6:
            import native_insert_walk
            steady=[{"Hip":h,"L_Foot":l,"R_Foot":r} for f,h,l,r in rows if lo+10<=f<=lo+126]
            if len(steady)>=6:measured=native_insert_walk.gait_metrics(steady)
        played=not state["broke"] and len(rows)>30 and rows[0][0]<=lo+12 and rows[-1][0]>=hi-12
        return {"status":"normal_walk_played" if played else "review_incomplete","project":str(target),"shot":shot["id"],"camera":camera.GetName(),"frame_samples":len(rows),"started":rows[0][0] if rows else None,"end_observed":rows[-1][0] if rows else None,"gait":measured,"qa_pass":False}
    if plan["mode"]=="qualify_neutral_native_walk":
        import native_insert_walk
        from PySide2 import QtCore as C, QtWidgets as W
        if G.IsPlaying() or W.QApplication.instance().activeModalWidget():
            raise RuntimeError("Need the live scene idle for this exact correction")
        if [list(x) for x in before]!=plan["expected_before"] or len(before)!=2 or before[0][:2]!=(0,327) or before[1]!=(327,end,"walking_mixamo.rlMotion"):
            raise RuntimeError("No edit: rejected trial track no longer matches")
        rid=plan["receipt"]
        if not re.fullmatch(r"central_live_[a-f0-9]{32}\.json",rid):raise ValueError("Invalid candidate receipt")
        proof=json.loads((Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio/snapgen_data/ic8_jobs"/rid).read_text(encoding="utf-8-sig"))["snapshot"]
        if (proof["status"],proof["project"],proof["actor"],proof["shot"])!=("motion_preflight",str(target),name,shot["id"]):
            raise RuntimeError("Unrelated candidate receipt")
        expected_source={"walking(11)_mixamo.rlMotion":420,"walking_mixamo.rlMotion":242}
        paths={}
        for info in proof["candidates"]:
            q=Path(info["path"]).resolve()
            if q.name in expected_source and info["raw_frames"]==expected_source[q.name] and q.is_file() and q.stat().st_size==info["bytes"]:
                if hashlib.sha256(q.read_bytes()).hexdigest()==plan["sha256"][q.name]:
                    paths[q.name]=q
        if set(paths)!=set(expected_source):raise RuntimeError("Exact candidate library asset not found")
        joints={str(b.GetName())[8:]:b for b in sk.GetSkinBones() if str(b.GetName()).startswith("CC_Base_")}
        names=("Hip","Head","L_Foot","R_Foot","L_Hand","R_Hand")
        if any(k not in joints for k in names):raise RuntimeError("Exact original acting rig is incomplete")
        oldtime=G.GetTime();selection=list(S.GetSelectedObjects());results=[];winner=None
        base,=[sk.GetClip(i) for i in range(sk.GetClipCount()) if row(sk.GetClip(i))==before[0]]
        reject,=[sk.GetClip(i) for i in range(sk.GetClipCount()) if row(sk.GetClip(i))==before[1]]
        def seek(f):
            G.SetTime(T(f));actor.Update();G.ForceViewportUpdate()
            loop=C.QEventLoop();C.QTimer.singleShot(42,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
            return {k:xyz(joints[k].WorldTransform().T()) for k in names}
        def single_other():
            found=[sk.GetClip(i) for i in range(sk.GetClipCount()) if row(sk.GetClip(i))[0]>0]
            return found[0] if len(found)==1 else None
        original=seek(lo-1)
        try:
            sk.DeleteClip(reject)
            if rows()!=[before[0]]:raise RuntimeError("Unexpected clip topology after removing rejected test")
            S.ClearSelectObjects();S.SelectObject(actor)
            for route,label in (("file","walking(11)_mixamo.rlMotion"),("file","walking_mixamo.rlMotion"),("motion","walking(11)_mixamo.rlMotion")):
                q=paths[label];raw=expected_source[label];start=max(lo,end-raw)
                base.SetLength(T(start));seek(start)
                status=R.RFileIO.LoadFile(str(q)) if route=="file" else R.RFileIO.LoadMotion(str(q),T(start),actor)
                clip=single_other()
                if clip is None: 
                    if len(rows())!=1:raise RuntimeError("Unexpected clip changes; do not save")
                    results.append({"file":label,"route":route,"issue":"no clip created"});continue
                if row(clip)[0]!=start:raise RuntimeError("Unexpected native insertion frame")
                try:
                    if status is not None and status!=R.RStatus.Success:
                        results.append({"file":label,"route":route,"issue":"native import refused"});continue
                    clip.SetSpeed(1.)
                    clip.SetLength(T(end-start))
                    if row(clip)[:2]!=(start,end):raise RuntimeError("Motion cannot be precisely trimmed")
                    ss=[seek(f) for f in range(start+8,min(end-12,start+125),5)]
                    gait=native_insert_walk.gait_metrics(ss)
                    upright=min((p["Head"][2]-p["Hip"][2])/max(.001,math.dist(p["Head"],p["Hip"])) for p in ss)
                    item={"file":label,"route":route,"span":[start,end-1],"gait":gait,"vertical_fraction":round(upright,3),"speed":clip.GetSpeed()}
                    results.append(item)
                    if gait["qualified"] and upright>.82 and 22<gait["hip_travel_cm"]<280:
                        winner=item
                        break
                finally:
                    if winner is None:sk.DeleteClip(clip)
            if winner is None:
                if sk.GetClipCount()!=1:raise RuntimeError("Base restored only after rejected imports have been removed")
                base.SetLength(T(spec["shots"][-1]["frames"][1]+1))
                outcome="removed_skating_trials"
                compare=seek(end)
            else:
                n=sk.AddClip(T(end))
                if not n:raise RuntimeError("Could not restore the following neutral pose range")
                n.SetLength(T(spec["shots"][-1]["frames"][1]+1-end))
                compare=seek(end+1)
                outcome="native_walk_qualified"
            pose_deltas={k:round(math.dist(original[k],compare[k]),3) for k in names}
            return {"status":outcome,"project":str(target),"shot":shot["id"],"actor":name,"before":before,"after":rows(),"candidates":results,"winner":winner,"neutral_readback_delta_cm":pose_deltas,"qa_pass":False}
        finally:
            G.SetTime(oldtime);S.ClearSelectObjects()
            for o in selection:S.SelectObject(o)
            actor.Update();G.ForceViewportUpdate()
    if plan["mode"]=="inspect_unit_walk":
        import native_insert_walk
        from PySide2 import QtCore as C, QtWidgets as W
        if G.IsPlaying() or W.QApplication.instance().activeModalWidget():
            raise RuntimeError("Need the live scene idle to check motion")
        sk=actor.GetSkeletonComponent()
        clips=[sk.GetClip(i) for i in range(sk.GetClipCount())]
        spans=[{"native":row(c),"effective_end":fps.RoundFrameIndex(c.ClipTimeToSceneTime(c.GetClipLength())),
                "speed":c.GetSpeed(),"transition":[fps.RoundFrameIndex(v) for v in c.GetTransitionData()]} for c in clips]
        old_time=G.GetTime()
        joints={str(b.GetName())[8:]:b for b in sk.GetSkinBones() if str(b.GetName()).startswith("CC_Base_")}
        wanted=("Hip","L_Foot","R_Foot","Head","L_Hand","R_Hand")
        if any(k not in joints for k in wanted):raise RuntimeError("Missing original actor anatomy")
        start=plan["start"]
        if not lo<=start<=lo+70:raise ValueError("Checked takeoff must be on this card")
        frames=sorted(set([lo-1,lo,start-1,start,end-1,end,end+1]+list(range(start+8,min(start+123,end-12),6))))
        samples={}
        try:
            for f in frames:
                G.SetTime(T(f));actor.Update();G.ForceViewportUpdate()
                loop=C.QEventLoop();C.QTimer.singleShot(45,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
                samples[f]={k:xyz(joints[k].WorldTransform().T()) for k in wanted}
        finally:
            G.SetTime(old_time);actor.Update();G.ForceViewportUpdate()
        gait=native_insert_walk.gait_metrics([samples[f] for f in frames if start+6<=f<end-10])
        return {"status":"unit_walk_inspected","actor":name,"shot":shot["id"],"spans":spans,"gait":gait,"samples":samples,"verified":False}
    if plan["mode"]=="replace_with_unit_walk":
        import native_insert_walk
        from PySide2 import QtCore as C, QtWidgets as W
        if G.IsPlaying() or W.QApplication.instance().activeModalWidget():
            raise RuntimeError("Wait for the live project to be idle; no edits")
        if [list(x) for x in before]!=plan["expected_before"] or len(before)!=3:
            raise RuntimeError("Exact rejected motion and existing neighboring poses required")
        left,old,right=before
        if left[1]!=lo or right[0]!=end or old[:2]!=(lo,end) or old[2]!=plan["expected_rejected"]:
            raise RuntimeError("Refusing to replace an unrecognized motion")
        src=Path(plan["path"]).resolve()
        cfg=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
        if Path(cfg["MOTION"]).resolve() not in src.parents or not src.is_file() or src.suffix.lower()!=".rlmotion" or hashlib.sha256(src.read_bytes()).hexdigest()!=plan["sha256"]:
            raise ValueError("Exact preflighted native Mixamo asset required")
        rid=plan["preflight_receipt"]
        if not re.fullmatch(r"central_live_[a-f0-9]{32}\.json",rid):raise ValueError("Invalid preflight receipt")
        proof=json.loads((Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio/snapgen_data/ic8_jobs"/rid).read_text(encoding="utf-8-sig"))["snapshot"]
        if (proof["status"],proof["project"],proof["actor"],proof["shot"],proof["before"])!=("motion_preflight",str(target),name,shot["id"],plan["expected_before"]):
            raise RuntimeError("Live motion differs from preflight")
        info,=[x for x in proof["candidates"] if Path(x["path"]).resolve()==src and x["bytes"]==src.stat().st_size]
        raw=info["raw_frames"]
        if not 210<=raw<end-lo or raw!=int(raw):raise ValueError("Expected nearly full-shot native motion at 1x")
        start=end-int(raw)
        base,=[sk.GetClip(i) for i in range(sk.GetClipCount()) if row(sk.GetClip(i))==left]
        rejected,=[sk.GetClip(i) for i in range(sk.GetClipCount()) if row(sk.GetClip(i))==old]
        if abs(float(base.GetSpeed())-1.)>.00001:raise RuntimeError("Leading original pose is not at unit speed")
        old_time=G.GetTime()
        joints={str(b.GetName())[8:]:b for b in sk.GetSkinBones() if str(b.GetName()).startswith("CC_Base_")}
        wanted=("Hip","L_Foot","R_Foot","Head","L_Hand","R_Hand")
        if any(k not in joints for k in wanted):raise RuntimeError("Missing original actor anatomy")
        def sample(f):
            G.SetTime(T(f));actor.Update();G.ForceViewportUpdate()
            loop=C.QEventLoop();C.QTimer.singleShot(62,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
            return {k:xyz(joints[k].WorldTransform().T()) for k in wanted}
        protected=[lo-3,lo-1,end,end+3]
        try:
            old_samples={f:sample(f) for f in protected}
            sk.DeleteClip(rejected)
            if rows()!=[left,right]:raise RuntimeError("Rejected clip removal changed its neighbors")
            base.SetLength(T(start-left[0]))
            base_after=(left[0],start,left[2])
            if rows()!=[base_after,right]:raise RuntimeError("Stationary lead-in did not extend")
            G.SetTime(T(start))
            status=R.RFileIO.LoadMotion(str(src),T(start),actor)
            inserted=sk.GetClipByTime(T(start))
            if status is not None and status!=R.RStatus.Success or not inserted or row(inserted)[:2]!=(start,end):
                raise RuntimeError("Normal-speed raw clip did not land in the exact shot; do not save")
            inserted.SetSpeed(1.0);actor.Update()
            after=rows()
            if [v[:2] for v in after]!=[(left[0],start),(start,end),right[:2]] or after[-1]!=right:
                raise RuntimeError("New walk did not preserve the following shot; do not save")
            effective=fps.RoundFrameIndex(inserted.ClipTimeToSceneTime(inserted.GetClipLength()))
            if effective!=end:raise RuntimeError("Native walk overflow; do not save")
            frames=list(range(start+8,min(start+123,end-12),6))
            gait=native_insert_walk.gait_metrics([sample(f) for f in frames])
            new_samples={f:sample(f) for f in protected}
            guard={f:round(max(math.dist(old_samples[f][k],new_samples[f][k]) for k in wanted),3) for f in protected}
            return {"status":"normal_speed_walk_installed","project":str(target),"actor":name,"shot":shot["id"],"file":str(src),"span":[start,end-1],"speed":float(inserted.GetSpeed()),"after":after,"gait":gait,"neighbor_delta_cm":guard,"qa_pass":False}
        finally:
            G.SetTime(old_time);actor.Update();G.ForceViewportUpdate()
    if action_frames is not None and plan["mode"]=="remove_exact_trial":
        want=plan.get("expected_trial")
        if (type(want) is not str or Path(want).name!=want or
            sorted(before)!=[(0,1,"Default"),(lo,end,want)]):
            raise RuntimeError("Refuse to remove a clip that differs from the exact known trial")
        trial,=[sk.GetClip(i) for i in range(sk.GetClipCount()) if row(sk.GetClip(i))==(lo,end,want)]
        sk.DeleteClip(trial);actor.Update();G.ForceViewportUpdate()
        if rows()!=[(0,1,"Default")]:raise RuntimeError("Trial removal topology differed")
        return {"status":"exact_trial_removed","actor":name,"shot":shot["id"],"before":before,"after":rows(),"qa_pass":False}
    if (preroll or action_frames is not None) and any([a,b]!=[0,1] for a,b,_ in before):
        raise RuntimeError("Empty-gap isolated import refused: this actor already has body clips")
    empty_gap=bool(plan.get("allow_empty_gap")) and not any(r[0]<end and r[1]>lo for r in before)
    split=sorted(before) if empty_gap else motion_scope_rows(before,lo,end)
    outside=lambda r:[x for x in r if x[1]<=lo or x[0]>=end]
    if plan["mode"]=="inspect_pose":
        from PySide2 import QtCore as C
        if [list(x) for x in before]!=plan["expected_before"]:
            raise RuntimeError("Motion track changed since preflight")
        check_frames=plan["frames"]
        if not isinstance(check_frames,list) or not 1<=len(check_frames)<=12 or any(type(f) is not int or not lo-1<=f<=end for f in check_frames):
            raise ValueError("Check only bounded shot joints and its adjacent edge frames")
        names=("Hip","Pelvis","Waist","Spine01","Spine02","NeckTwist01","NeckTwist02","Head","L_Thigh","L_Calf","L_Foot","R_Thigh","R_Calf","R_Foot")
        joints={str(b.GetName())[8:]:b for b in sk.GetSkinBones() if str(b.GetName()).startswith("CC_Base_")}
        old_time=G.GetTime(); samples=[]
        try:
            for f in check_frames:
                G.SetTime(T(f));actor.Update();G.ForceViewportUpdate()
                loop=C.QEventLoop();C.QTimer.singleShot(120,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
                samples.append({"frame":f,"joints":{n:xyz(joints[n].WorldTransform().T()) for n in names if n in joints}})
        finally:
            G.SetTime(old_time);actor.Update();G.ForceViewportUpdate()
        audit=angelo_walk_check({s["frame"]:s["joints"] for s in samples if lo<=s["frame"]<end}) if angelo_walk and any(lo<=f<end for f in check_frames) else None
        return {"status":"scoped_import_pose_inspected","project":str(target),"actor":name,"shot":shot["id"],"samples":samples,"walk_check":audit,"scene_changed":False,"qa_pass":False}
    if plan["mode"]=="align":
        if [list(x) for x in before]!=plan["expected_before"]:
            raise RuntimeError("Existing motion track changed")
        if len([x for x in before if x[0]==lo and x[1]==end and x[2]==plan["clip_name"]])!=1:
            raise RuntimeError("Exact existing walking clip required")
        from PySide2 import QtCore as C
        ctl=actor.GetControl("Transform");old_time=G.GetTime()
        if ctl is None or lo<=0 or end>spec["shots"][-1]["frames"][1]:
            raise RuntimeError("Scoped transform anchors unavailable")
        def sample(f):
            G.SetTime(T(f));actor.Update();G.ForceViewportUpdate()
            loop=C.QEventLoop();C.QTimer.singleShot(100,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
            return xyz(actor.WorldTransform().T())
        def read(f):
            v=R.RTransform();ctl.GetValue(T(f),v);return v
        try:
            frames=[lo-1,lo,(lo+hi)//2,hi,end]
            before_pos={f:sample(f) for f in frames}
            target_pos=plan["target_root_end_cm"]
            if math.dist(before_pos[hi],plan["expected_root_end_cm"])>.5:
                raise RuntimeError("Walk endpoint changed since audit")
            delta=[u-v for u,v in zip(target_pos,before_pos[hi])]
            if math.sqrt(sum(v*v for v in delta))>500 or abs(delta[2])>.2:
                raise RuntimeError("Walk alignment outside safe horizontal scope")
            anchors={f:read(f) for f in (lo-1,lo,hi,end)}
            original={f:xyz(v.T()) for f,v in anchors.items()}
            for f,v in anchors.items():
                if lo<=f<=hi:
                    v.T().x,v.T().y,v.T().z=[u+w for u,w in zip(original[f],delta)]
                ctl.SetValue(T(f),v)
            after_pos={f:sample(f) for f in frames}
            max_error=max(math.dist(after_pos[f],[u+w for u,w in zip(before_pos[f],delta)] if lo<=f<=hi else before_pos[f]) for f in frames)
            if max_error>2 or rows()!=before:
                for f,v in anchors.items():
                    v.T().x,v.T().y,v.T().z=original[f];ctl.SetValue(T(f),v)
                raise RuntimeError("Alignment readback differed; restored original control values")
            return {"status":"walk_aligned","project":str(target),"actor":name,"shot":shot["id"],"scope":[lo,hi],"offset_cm":delta,"before_root":before_pos,"after_root":after_pos,"max_error_cm":max_error,"clip_spans":before,"qa_pass":False}
        finally:G.SetTime(old_time);actor.Update();G.ForceViewportUpdate()
    cfg=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
    roots=[Path(cfg["MOTION"]).resolve(),Path(r"C:\\Users\\Public\\Documents\\Reallusion\\Reallusion Templates\\Animation").resolve(),Path(r"C:\\Users\\Public\\Documents\\Reallusion\\Reallusion Custom\\Animation").resolve()]
    def preload(path):
        p=Path(path).resolve()
        if not any(r in p.parents for r in roots) or p.suffix.lower() not in (".imotion",".rlmotion") or not p.is_file():
            raise ValueError("Existing motion library asset required")
        size=R.RTime();status=R.RFileIO.PreLoadMotion(str(p),actor,size)
        if status!=R.RStatus.Success:raise RuntimeError("Motion preload failed: "+p.name)
        raw=size.ToFloat()/ticks
        try:
            speed=story_panel.quick_motion_plan(split,lo,hi,raw);issue=None
            if file_route:story_panel.quick_motion_plan(split,lo,hi,raw+1)
        except ValueError as e:speed=None;issue=str(e)
        return {"path":str(p),"raw_frames":raw,"speed":speed,"issue":issue,"bytes":p.stat().st_size}
    if plan["mode"]=="inspect":
        candidates=[preload(p) for p in plan["candidates"]]
        if rows()!=before:raise RuntimeError("PreLoadMotion changed clip topology")
        return {"status":"motion_preflight","project":str(target),"actor":name,"shot":shot["id"],"scope":[lo,hi],"before":before,"predicted_split":split,"candidates":candidates,"qa_pass":False}
    if plan["mode"]!="apply":raise ValueError("Explicit inspect/apply required")
    if [list(x) for x in before]!=plan["expected_before"]:raise RuntimeError("Motion track changed since preflight")
    m=preload(plan["path"]);p=Path(m["path"])
    if hashlib.sha256(p.read_bytes()).hexdigest()!=plan["sha256"]:
        raise RuntimeError("Motion asset bytes changed")
    if m["raw_frames"]==0:
        # PreLoadMotion can return Success with zero length for an already
        # cached asset. Reuse only an exact earlier native receipt and bytes.
        rid=plan.get("preflight_receipt","")
        if not re.fullmatch(r"central_live_[a-f0-9]{32}\.json",rid):
            raise RuntimeError("Cached motion needs its native preflight receipt")
        saved=json.loads((Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio/snapgen_data/ic8_jobs"/rid).read_text(encoding="utf-8-sig"))["snapshot"]
        if (saved.get("status"),saved.get("project"),saved.get("actor"),saved.get("shot"),saved.get("scope"))!=("motion_preflight",str(target),name,shot["id"],[lo,hi]):
            raise RuntimeError("Preflight receipt identity differs")
        candidates=[x for x in saved["candidates"] if x.get("issue") is None and abs(x["raw_frames"]-plan["expected_raw_frames"])<.01 and x["bytes"]==m["bytes"]]
        candidates=[x for x in candidates if Path(x["path"]).is_file() and hashlib.sha256(Path(x["path"]).read_bytes()).hexdigest()==plan["sha256"]]
        if len(candidates)!=1:raise RuntimeError("No unique exact-byte native preflight")
        m["raw_frames"]=candidates[0]["raw_frames"];m["speed"]=story_panel.quick_motion_plan(split,lo,hi,m["raw_frames"]);m["issue"]=None;m["cached_preflight"]=rid
    if file_route:story_panel.quick_motion_plan(split,lo,hi,m["raw_frames"]+1)
    if m["issue"] or abs(m["raw_frames"]-plan["expected_raw_frames"])>.01:
        raise RuntimeError("Motion no longer matches safe preflight")
    old_time=G.GetTime()
    protected=sorted({max(0,lo-1),min(spec["shots"][-1]["frames"][1],end)} | {sum(x["frames"])//2 for x in spec["shots"] if x["id"]!=shot["id"] and any(a["actor"]==name for a in x["acting"])})
    protected=[f for f in protected if not lo<=f<end]
    if empty_gap:
        protected=sorted({f for f in protected if f<lo or any(a<=f<b for a,b,_ in before)})
    if preroll:
        # No neighboring camera, clip or visible performance exists in this
        # exact single-shot file before the planned cut. Native evaluation may
        # preview the imported pose on the empty lead-in without adding keys.
        protected=[f for f in protected if f>=cut_in]

    from PySide2 import QtCore as C
    def sample(frames=protected):
        out={}
        for f in frames:
            G.SetTime(T(f));actor.Update();G.ForceViewportUpdate()
            loop=C.QEventLoop();C.QTimer.singleShot(85,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
            items=[]
            for bone in actor.GetSkeletonComponent().GetSkinBones():
                bn=str(bone.GetName())
                # Face, secondary deformation and simulation are separate from
                # the body clip; protect actual principal body and hand joints.
                if not re.fullmatch(r"CC_Base_(?:Hip|Pelvis|Waist|Spine0[12]|NeckTwist0[12]|Head|[LR]_(?:Thigh|Calf|Foot|ToeBase|Clavicle|Upperarm|Forearm|Hand|(?:Thumb|Index|Mid|Ring|Pinky)[123]))",bn):continue
                v=bone.WorldTransform().T()
                items.append([bn,[round(float(getattr(v,k)),3) for k in "xyz"]])
            if len(items)<20 or len({x[0] for x in items})!=len(items):raise RuntimeError("Body skeleton sample incomplete/ambiguous")
            out[str(f)]=sorted(items,key=lambda x:x[0])
        return out
    def delta(a,b):
        result=0.
        for f in a:
            if [x[0] for x in a[f]]!=[x[0] for x in b[f]]:raise RuntimeError("Protected bone list changed")
            result=max(result,max(math.dist(x[1],y[1]) for x,y in zip(a[f],b[f])))
        return result
    try:
        old_pose=sample()
        for f in (end,lo):
            current=rows()
            if any(a<f<b for a,b,n in current):
                status=sk.BreakClip(T(f))
                if status is not None and status!=R.RStatus.Success:raise RuntimeError("BreakClip failed at "+str(f))
                want=sorted((a,b) for x,y,n in current for a,b in ([(x,f),(f,y)] if x<f<y else [(x,y)]))
                if [(a,b) for a,b,n in rows()]!=want:raise RuntimeError("BreakClip span differs; inspect before retry")
        split_delta=delta(old_pose,sample())
        if [(a,b) for a,b,n in rows()]!=[(a,b) for a,b,n in split] or split_delta>.1:
            raise RuntimeError("Scoped split changed protected body poses by "+str(split_delta)+" cm; inspect before retry")
        protected_rows=outside(rows())
        native_route=plan.get("native_route","planned")
        if native_route not in ("planned","load_motion"):
            raise ValueError("Use the planned route or explicit native LoadMotion")
        G.SetTime(T(lo));status=story_panel.import_body_motion(R,S,str(p),T(lo),actor,file_route and native_route=="planned")
        if status is not None and status!=R.RStatus.Success:raise RuntimeError("LoadMotion failed")
        clip=sk.GetClipByTime(T(lo))
        if not clip or row(clip)[0]!=lo or abs(row(clip)[1]-lo-m["raw_frames"])>1.1:
            raise RuntimeError("Loaded clip does not match preflight")
        if outside(rows())!=protected_rows:raise RuntimeError("LoadMotion changed protected clip topology")
        for i in range(sk.GetClipCount()-1,-1,-1):
            q=sk.GetClip(i);a,b,n=row(q)
            if lo<a<end:
                if b>end:raise RuntimeError("Residual clip crosses scope")
                sk.DeleteClip(q)
        clip.SetSpeed(1.0);clip.SetLength(R.RTime.FromValue(round(min(m["raw_frames"],end-lo)*ticks)))
        clip.SetSpeed(m["speed"])
        fades=apply_import_fades(R,fps,sk,clip,lo,end,spec,shot,name,isolated=True)
        actor.Update()
        after=rows()
        if outside(after)!=protected_rows or [(a,b) for a,b,n in after if a<end and b>lo]!=[(lo,end)]:
            raise RuntimeError("Final motion scope differs; inspect before save")
        new_pose=sample()
        max_delta=delta(old_pose,new_pose)
        changed=[f for f in old_pose if delta({f:old_pose[f]},new_pose)>.1]
        audit=None
        if angelo_walk:
            frames=sorted({lo+round((hi-lo)*i/8) for i in range(1,8)})
            audit=angelo_walk_check({f:{n[8:]:v for n,v in joints}
                                     for f,joints in sample(frames).items()})
        if changed or (audit and audit["folded_frames"]):
            raise RuntimeError("Motion already written; do not retry or save. Protected frames changed: "
                               +str(changed)+"; walk check: "+str(audit))
        return {"status":"scoped_motion_applied","project":str(target),"actor":name,"shot":shot["id"],"scope":[lo,hi],"asset":m,"before":before,"after":after,"transition_handles":fades,"intentionally_blended_frames":[],"walk_check":audit,"protected_frames":protected,"protected_bone_delta_cm":max_delta,"qa_pass":False}
    finally:G.SetTime(old_time);actor.Update();G.ForceViewportUpdate()


def _prepare_face_pose(root,spec,R,window,plan):
    """Step 4. Load only the exact card's silent library expression, never replace a clip."""
    target=_exact_part(root,spec,R,window)
    sh,=[x for x in spec["shots"] if x["id"]==plan["shot"]]
    lo,hi=sh["frames"]
    name=plan["actor"]
    if not any(x["actor"]==name and x.get("face_required") for x in sh["acting"]):
        raise ValueError("No face cue on this actor/card")
    G,S=R.RGlobal,R.RScene
    actor,=[a for a in S.GetAvatars() if a.GetName()==name]
    fc=actor.GetFaceComponent();vc=actor.GetVisemeComponent()
    if vc.GetClipCount():raise ValueError("Preserve existing speech")
    fps=G.GetFps();T=fps.IndexedFrameTime
    path=Path(plan["path"]).resolve()
    library=Path(json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))["MOTION"]).resolve()
    if library not in path.parents or path.suffix.lower()!=".italk" or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=plan["sha256"]:
        raise ValueError("Exact existing facial library asset required")
    start=plan["start"];duration=plan["duration"];speed=plan["speed"]
    if not (lo<=start and 0<duration<=hi-start+1 and .65<=speed<=.75):raise ValueError("Face outside card")
    def clip_row(c):
        first=fps.RoundFrameIndex(c.ClipTimeToSceneTime(T(0)))
        return [first,first+round(c.GetClipLength().ToFloat()/fps.TickPerFrame()),round(c.GetSpeed(),5)]
    def tracks():return sorted(clip_row(fc.GetClip(i)) for i in range(fc.GetClipCount()))
    before=tracks()
    if any(b+18>start for a,b,v in before):raise ValueError("Existing face clips overlap or follow this cue")
    old=G.GetTime();selected=S.GetSelectedObjects()
    try:
        G.SetTime(T(start));S.ClearSelectObjects();S.SelectObject(actor)
        R.RFileIO.LoadFile(str(path))
        if fc.GetClipCount()!=len(before)+1 or vc.GetClipCount():raise RuntimeError("Face-only load not verified")
        clip,=[fc.GetClip(i) for i in range(fc.GetClipCount()) if clip_row(fc.GetClip(i))[0]==start]
        raw=fps.RoundFrameIndex(clip.GetClipLength())
        if raw>int(duration*speed):clip.SetLength(T(int(duration*speed)))
        clip.SetSpeed(speed)
        fades=apply_import_fades(R,fps,fc,clip,start,clip_row(clip)[1],spec,sh,name)
        actor.Update()
        after=tracks()
        if after[:-1]!=before or after[-1][1]>hi+1 or abs(after[-1][2]-speed)>.001:
            raise RuntimeError("Face spans changed unexpectedly: "+str(after))
        return {"status":"face_pose_applied","shot":sh["id"],"actor":name,"source":path.name,"raw_frames":raw,"before":before,"after":after,"transition_handles":fades,"qa_pass":False,"verified":False}
    finally:
        S.ClearSelectObjects()
        for obj in selected:S.SelectObject(obj)
        G.SetTime(old);G.ForceViewportUpdate()


def prepare_pose_base_native(root,spec,R,window):
    """Extend only the initial single-frame imported pose; preserve existing clips."""
    if spec.get("native_cc_validate_kinematic"):
        target=_exact_part(root,spec,R,window)
        who=spec.get("native_stage",{}).get("initial_native_cc_handoff")
        if not who or len(spec["shots"])!=1 or not spec.get("_workspace_segment"):
            raise ValueError("Exact isolated transfer required")
        a,=[v for v in R.RScene.GetAvatars() if v.GetName()==who]
        G=R.RGlobal;fps=G.GetFps(); f0=fps.IndexedFrameTime(0)
        link=a.GetLinkedObject(f0)
        if not link or not link.GetName().endswith("_Seat_Anchor"):
            raise RuntimeError("Preserve avatar without the exact shot anchor")
        static=bool(a.IsStatic())
        if static:a.SetStatic(False)
        a.Update();G.ForceViewportUpdate()
        return {"status":"cc_kinematic_checked","project":str(target),"actor":who,"static_before":static,"static_after":bool(a.IsStatic()),"qa_pass":False}
    if spec.get("_workspace_segment")=="2.2":
        import importlib.util
        src=Path(__file__).with_name("native_temple_stage.py")
        loader=importlib.util.spec_from_file_location("story_road_stage",src)
        mod=importlib.util.module_from_spec(loader);loader.loader.exec_module(mod)
        return mod.apply_t2_road(root,spec,R,window,_exact_part(root,spec,R,window))
    if spec.get("native_temple_stage") is not None:
        import importlib.util
        source=Path(__file__).with_name("native_temple_stage.py")
        descriptor=importlib.util.spec_from_file_location("story_native_temple_stage",source)
        mod=importlib.util.module_from_spec(descriptor);descriptor.loader.exec_module(mod)
        return mod.run(root,spec,R,window,_exact_part,apply_import_fades)
    if spec.get("native_insert_walk") is not None:
        import importlib.util
        source = Path(__file__).with_name("native_insert_walk.py")
        descriptor = importlib.util.spec_from_file_location("story_native_insert_walk", source)
        mod = importlib.util.module_from_spec(descriptor)
        descriptor.loader.exec_module(mod)
        return mod.run(root,spec,R,window,_exact_part,apply_import_fades)
    if spec.get("native_face_pose") is not None:
        return _prepare_face_pose(root,spec,R,window,spec["native_face_pose"])
    if spec.get("native_motion_repair") is not None:
        return scoped_body_motion_native(root,spec,R,window,spec["native_motion_repair"])
    target=_exact_part(root,spec,R,window)
    planned=set(_planned_cast_assets(root,spec))
    G=R.RGlobal;fps=G.GetFps()
    last=spec["shots"][-1]["frames"][1]
    if fps.RoundFrameIndex(G.GetEndTime())!=last:
        raise RuntimeError("Timeline differs from the current shot plan")
    actors={str(a.GetName()):a for a in R.RScene.GetAvatars()}
    only=(spec.get("native_stage") or {}).get("extend_exact_pose_actor")
    if only is not None:
        if (not spec.get("_workspace_segment") or len(spec["shots"])!=1 or planned!={only}
            or only not in actors or not any(a["actor"]==only and a.get("visible",True)
                and a.get("body_mode")=="pose" for a in spec["shots"][0]["acting"])):
            raise RuntimeError("Exact isolated visible pose actor required")
        actors={only:actors[only]}
    elif set(actors)!=planned:raise RuntimeError("Planned cast differs")
    def span(c):
        return [fps.RoundFrameIndex(c.ClipTimeToSceneTime(R.RTime.FromValue(0))),
                fps.RoundFrameIndex(c.ClipTimeToSceneTime(c.GetClipLength()))]
    plans=[]
    for name,a in actors.items():
        sk=a.GetSkeletonComponent()
        if sk.GetClipCount()!=1:raise RuntimeError("Preserve existing motion: "+name)
        c=sk.GetClip(0);before=span(c)
        is_empty_cc_transfer=(before==[0,0] and len(spec["shots"])==1 and bool(spec.get("_workspace_segment"))
            and spec.get("native_stage",{}).get("initial_native_cc_handoff")==name
            and name in spec.get("native_stage",{}).get("source_native_names",{}) and abs(float(c.GetSpeed())-1)<.00001)
        if before not in ([0,1],[0,last+1]) and not is_empty_cc_transfer:
            declared=spec.get("native_stage",{}).get("extend_held_pose_from",{}).get(name)
            if (before!=[0,declared] or type(declared) is not int or not 1<declared<last
                or str(c.GetRtsLayerControlName())!="Default" or abs(float(c.GetSpeed())-1)>.00001
                or not any(sh["frames"][1]==declared for sh in spec["shots"])
                or any(a.get("body_mode")!="pose" for sh in spec["shots"] if sh["frames"][1]>=declared for a in sh.get("acting",[]) if a.get("actor")==name)):
                raise RuntimeError("Preserve noninitial motion: "+name)
        plans.append((name,c,before))
    rows=[]
    for name,c,before in plans:
        if before[1]<last+1:
            c.SetLength(fps.IndexedFrameTime(last+1))
        after=span(c)
        if after!=[0,last+1]:
            raise RuntimeError("Pose base length readback differs: "+name+" "+str(after))
        rows.append({"actor":name,"before":before,"after":after})
    G.ForceViewportUpdate()
    return {"status":"pose_base_ready","project":str(target),"clips":rows,"qa_pass":False,"verified":False}


def reload_story_tools_native(root,spec,R,window):
    """Existing guarded panel reload, only in the saved canonical project."""
    import importlib.util
    target=_exact_part(root,spec,R,window)
    if window.windowTitle().rstrip().endswith("*"):raise RuntimeError("Save progress before panel reload")
    import story_panel
    source=root/"mcp_server/openplugin/story_panel.py"
    if Path(story_panel.__file__).resolve()!=source.resolve():raise RuntimeError("Unexpected panel origin")
    before=story_panel.PLUGIN_VERSION
    expected="2.3.6"
    desired_guard=0.10
    active=getattr(getattr(story_panel,"_PANEL",None),"_command_bridge",None)
    if (before==expected and getattr(active,"key_spacing_guard_seconds",None)==desired_guard
            and getattr(story_panel,"MOTION_IMPORT_FADES_REVISION",0)==1 and getattr(story_panel,"BODY_FILE_IMPORT_REVISION",0)==1):
        return {"status":"already_current","version":before,"key_spacing_guard_seconds":desired_guard,"qa_pass":False}
    loader=importlib.util.spec_from_file_location("story_fixed_reload",str(source.parent/"reload_panel.py"))
    module=importlib.util.module_from_spec(loader);loader.loader.exec_module(module)
    module.run_script()
    import story_panel as after
    active=getattr(after._PANEL,"_command_bridge",None)
    if (after.PLUGIN_VERSION!=expected or getattr(active,"key_spacing_guard_seconds",None)!=desired_guard
            or getattr(after,"MOTION_IMPORT_FADES_REVISION",0)!=1 or getattr(after,"BODY_FILE_IMPORT_REVISION",0)!=1):
        raise RuntimeError("Reload/key spacing guard not verified; inspect panel before retry")
    if _reported_project_path(R,window.windowTitle())!=target:raise RuntimeError("Project changed during reload")
    return {"status":"reloaded","before":before,"version":after.PLUGIN_VERSION,
            "key_spacing_guard_seconds":desired_guard,"motion_import_fades_revision":1,"body_file_import_revision":1,"qa_pass":False}


def _reframe_travel_camera(root,spec,R,window,req):
    """Measure movement and clear foreground on one existing storyboard camera."""
    import story_command_bridge as bridge
    from PySide2 import QtCore as C, QtWidgets as W
    target=_exact_part(root,spec,R,window)
    G,S=R.RGlobal,R.RScene; fps=G.GetFps();T=fps.IndexedFrameTime
    if G.IsPlaying() or W.QApplication.instance().activeModalWidget():
        raise RuntimeError("Camera adjustment requires the exact scene idle")
    sh,=[a for a in spec["shots"] if a["id"]==req["shot"]]
    lo,hi=sh["frames"]
    cam,=[c for c in S.GetCameras() if c.GetName()==sh["id"]]
    actor,=[a for a in S.GetAvatars() if a.GetName()==req["actor"]]
    if not any(a["actor"]==req["actor"] and a.get("travel") for a in sh["acting"]):
        raise RuntimeError("Exact walking actor must already be on the card")
    op=cam.GetControl("Transform")
    cuts=[(str(c.GetID()),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]
    old=G.GetTime();oldcam=S.GetCurrentCamera()
    def seek(f,ms=42):
        G.SetTime(T(f));G.ForceViewportUpdate()
        loop=C.QEventLoop();C.QTimer.singleShot(ms,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
        if fps.RoundFrameIndex(G.GetTime())!=f:raise RuntimeError("Live scene changed during camera check")
    actors=list(S.GetAvatars())
    rig={a.GetName():{b.GetName()[8:]:b for b in a.GetSkeletonComponent().GetSkinBones() if b.GetName().startswith("CC_Base_")} for a in actors}
    def measure(a,k):
        return xyz(rig[a.GetName()][k].WorldTransform().T())
    fs=sorted({lo,lo+22,lo+72,(lo+hi)//2,hi-50,hi-14,hi})
    samples=[]
    try:
        for f in fs:
            seek(f);actor.Update()
            h=measure(actor,"Head");hip=measure(actor,"Hip");feet=[measure(actor,s+"_Foot") for s in "LR"]
            peers=[]
            for other in actors:
                if other.GetID()==actor.GetID() or not other.IsVisible(T(f)):continue
                other.Update()
                if "Head" in rig[other.GetName()] and "Hip" in rig[other.GetName()]:
                    peers.append([other.GetName(),measure(other,"Head"),measure(other,"Hip")])
            samples.append(dict(f=f,head=h,hip=hip,feet=feet,peers=peers))
        first,last=samples[0]["hip"],samples[-1]["hip"]
        distance=math.hypot(last[0]-first[0],last[1]-first[1])
        if not 90<distance<750:
            raise RuntimeError("Walking distance changed; no camera moved: "+str(distance))
        direction=[(last[i]-first[i])/distance for i in range(2)]
        side=[-direction[1],direction[0]]
        oldtr=R.RTransform();op.GetValue(T(lo),oldtr)
        if sum((xyz(oldtr.T())[i]-first[i])*side[i] for i in range(2))<0:side=[-v for v in side]
        side=[-v for v in side]
        def lerp(a,b,t):return [x+(y-x)*t for x,y in zip(a,b)]
        def calc(u,lateral,lead,base,focal0):
            progress=(distance-18)*u+8
            anchor=[first[i]+direction[i]*progress for i in range(2)]
            pos=[anchor[i]+side[i]*lateral+direction[i]*(lead-8*u) for i in range(2)]+[base]
            look=anchor+[58.0]
            return pos,bridge.look_rotation(pos,look),focal0+3*u,look
        def projected(world,data):
            pos,q,lens,_=data
            xx,yy,zz=_view(world,{"position":pos,"q":q})
            z=-zz
            if z<=15:return None
            return [xx*lens/(18*z), yy*lens/(10.125*z), z]
        trials=[]
        for lateral in (150,190,225):
            for lead in (100,145):
                for focal in (35,39,43):
                    for elevation in (88,101):
                        params=(lateral,lead,elevation,focal);cost=0.;bad=False
                        for r in samples:
                            u=(r["f"]-lo)/(hi-lo); pose=calc(u,*params)
                            h=projected(r["head"],pose);hip=projected(r["hip"],pose)
                            if h is None or hip is None:bad=True;break
                            if abs(h[0])>.82 or h[1]>.88 or hip[1]<-.84:bad=True;break
                            cost+=1.6*abs(h[0])+.65*abs(h[1]-.52)+.8*abs(hip[1]-.0)
                            for on,oh,og in r["peers"]:
                                px=projected(oh,pose);gx=projected(og,pose)
                                if px is None or gx is None or px[2]>=hip[2]-16:continue
                                rad=24*pose[2]/(18*px[2])
                                dy=min(px[1],px[1]+.35)
                                if abs(px[0]-h[0])<rad+.28 and dy>-.82 and gx[1]<.88:
                                    cost+=27*max(.2,rad)+max(0.,.75-abs(px[0]-h[0]))*18
                                if abs(px[0])<1.1+rad:cost+=3.5*rad
                        if not bad:
                            # Keep a three-quarter view with room for the action, not a head-on close-up.
                            cost+=abs(math.atan2(lateral,lead)-math.radians(57))*.75
                            trials.append((cost,params))
        if not trials:raise RuntimeError("Could not verify a clear camera framing")
        score,params=min(trials)
        keys=[]
        for f in (lo,hi):
            pos,q,focal,aim=calc((f-lo)/(hi-lo),*params)
            keys.append(dict(frame=f,position_cm=pos,rotation_xyzw=q,focal_mm=focal,linear=True))
        after=bridge.set_camera_keys(R,cam,keys,fps)
        # Keep the walker and village readable; do not keep the old foreground focus.
        d=R.RCameraDofData();d.SetEnable(False)
        for f in (lo,hi):
            key=R.RKey();key.SetTime(T(f));cam.AddDofKey(key,d)
        if [(str(c.GetID()),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]!=cuts:
            raise RuntimeError("Unexpected switch edit")
        S.SetCurrentCamera(cam);G.ForceViewportUpdate()
        folder=Path(os.environ["TEMP"])/"DamTapPet-C02-Clear-Reframe-Opposite"
        folder.mkdir(exist_ok=True);images=[]
        for f in (lo,lo+22,(lo+hi)//2,hi-14):
            seek(f,130)
            if S.GetCurrentCamera().GetID()!=cam.GetID():raise RuntimeError("Unexpected active review camera")
            path=folder/(str(f)+".png")
            if not path.exists():G.RenderImage(str(path))
            if path.is_file() and path.stat().st_size>100:images.append(str(path))
        seek((lo+hi)//2,70)
        return {"status":"walking_camera_placed","shot":sh["id"],"actor":actor.GetName(),"camera":cam.GetName(),
            "keys":after,"basis_cm":[first,last],"candidate":params,"score":score,"images":images,"qa_pass":False}
    except Exception:
        G.SetTime(old)
        if oldcam is not None:S.SetCurrentCamera(oldcam)
        G.ForceViewportUpdate()
        raise


def _restore_part_camera_board(root,spec,R,window,req):
    """Restore exact approved track positions and capture the real five-shot board."""
    import story_command_bridge as bridge
    from PySide2 import QtCore as C,QtWidgets as W
    target=_exact_part(root,spec,R,window)
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    if G.IsPlaying() or W.QApplication.instance().activeModalWidget():raise RuntimeError("Need the live project idle")
    shots=spec["shots"];ids=[q["id"] for q in shots]
    if ids!=[f"T2_C{i:02}" for i in range(1,6)] or set(req["cameras"])!=set(ids)-{"T2_C02"}:
        raise ValueError("Expected the exact revised five-shot storyboard")
    library=bridge.camera_template()
    if not library.is_file():raise RuntimeError("Existing native camera template is missing")
    cameras={c.GetName():c for c in S.GetCameras()}
    if "T2_C02" not in cameras:raise RuntimeError("Keep the new walking angle")
    desired=[[q["id"],q["frames"][0]] for q in shots]
    existing=[[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]
    if any(c not in desired for c in existing):raise RuntimeError("Do not overwrite existing camera choices")
    oldcam=S.GetCurrentCamera();oldtime=G.GetTime()
    def seek(f,ms=75):
        G.SetTime(T(f));G.ForceViewportUpdate()
        e=C.QEventLoop();C.QTimer.singleShot(ms,e.quit);e.exec_(C.QEventLoop.ExcludeUserInputEvents)
        if fps.RoundFrameIndex(G.GetTime())!=f:raise RuntimeError("Actual frame changed")
    for q in shots:
        if q["id"]=="T2_C02":continue
        k=req["cameras"][q["id"]]
        if [x["frame"] for x in k]!=q["frames"] or any(not 30<=x["focal_mm"]<=100 for x in k):
            raise RuntimeError("Archived camera key scope differs")
    staged=[];imgs=[]
    if req.get("fix_adult_only"):
        adult,=[a for a in S.GetAvatars() if a.GetName()=="ฟ้าใส วัยสาว"]
        rig={x.GetName():x for x in adult.GetSkeletonComponent().GetSkinBones()}
        if not {"CC_Base_Hip","CC_Base_Head"}<=set(rig):raise RuntimeError("Exact adult face or body unavailable")
        prior_folder=(Path(os.environ["TEMP"])/"DamTapPet-P2-Review-5-Cameras-Live")
        if req.get("use_board_adult_placement"):
            ctl=adult.GetControl("Transform")
            places=spec["native_stage"]["shot_placements"]
            a,b=shots[0]["frames"];c,d=shots[-1]["frames"]
            cached={}
            for f in (a,b,b+1,c-1,c,d):
                q=R.RTransform();ctl.GetValue(T(f),q);cached[f]=q
            for card,frames in (("T2_C01",(a,b)),("T2_C05",(c,d))):
                requested=places[card][adult.GetName()]["position_cm"]
                if any(abs(v)>10000 for v in requested):raise ValueError("Invalid planned adult mark")
                for f in frames:
                    tr=cached[f]
                    tr.T().x,tr.T().y,tr.T().z=requested
            for f,tr in cached.items():
                ctl.SetValue(T(f),tr)
                ctl.SetKeyTransition(T(f),R.ETransitionType_Linear,0.)
            for f in (a,b,c,d):
                seek(f);adult.Update()
                card="T2_C01" if f<=b else "T2_C05"
                if math.dist(xyz(adult.WorldTransform().T()),places[card][adult.GetName()]["position_cm"])>1:
                    raise RuntimeError("Adult did not reach the storyboard blocking mark")
        folder=Path(os.environ["TEMP"])/("DamTapPet-P2-Review-5-Cameras-BoardMark" if req.get("use_board_adult_placement") else "DamTapPet-P2-Review-5-Cameras-Ready")
        folder.mkdir(exist_ok=True)
        for q,f in zip(shots,[140,424,665,1030,1910]):
            n=q["id"];path=folder/(n+".png")
            if n in ("T2_C01","T2_C05"):
                cam=cameras[n];keys=[]
                for frame,u in zip(q["frames"],(0,1)):
                    seek(frame);adult.Update()
                    h=xyz(rig["CC_Base_Head"].WorldTransform().T())
                    p=xyz(rig["CC_Base_Hip"].WorldTransform().T())
                    aim=[h[0],h[1],.68*h[2]+.32*p[2]]
                    pos=[aim[0]-54-u*3,aim[1]-175+(6 if n=="T2_C01" else -16)*u,aim[2]+10]
                    keys.append(dict(frame=frame,position_cm=pos,look_at_cm=aim,focal_mm=(56 if n=="T2_C01" else 51)-u*(0 if n=="T2_C01" else 3),linear=True))
                staged.append({"camera":n,"keys":bridge.set_camera_keys(R,cam,keys,fps)})
                seek(f);S.SetCurrentCamera(cam);seek(f,150)
                if S.GetCurrentCamera().GetID()!=cam.GetID():raise RuntimeError("Unexpected review camera")
                if path.exists():raise RuntimeError("Refuse to reuse existing adult camera review")
                G.RenderImage(str(path))
            else:
                source=prior_folder/(n+".png")
                if not source.is_file() or source.stat().st_size<100:raise RuntimeError("Original live shot still went missing")
                path.write_bytes(source.read_bytes())
            if not path.is_file() or path.stat().st_size<100:raise RuntimeError("Missing rechecked camera still "+n)
            imgs.append({"shot":n,"frame":f,"path":str(path)})
        S.SetCurrentCamera(cameras["T2_C02"]);seek(424)
        return {"status":"five_live_camera_images","project":str(target),"cuts":existing,"staged":staged,"images":imgs,"qa_pass":False}
    try:
        for q in shots:
            cid=q["id"]
            if cid=="T2_C02":continue
            if cid not in cameras:
                seen={str(c.GetID()) for c in S.GetCameras()}
                status=R.RFileIO.LoadFile(str(library))
                new=[c for c in S.GetCameras() if str(c.GetID()) not in seen]
                if len(new)!=1 or status!=R.RStatus.Success:raise RuntimeError("Camera creation did not uniquely resolve "+cid)
                cam=new[0];cam.SetName(cid);G.RemoveAllAnimations(cam)
                if cam.GetName()!=cid:raise RuntimeError("Unexpected camera name")
                cameras[cid]=cam
            else:cam=cameras[cid]
            changes=bridge.set_camera_keys(R,cam,req["cameras"][cid],fps)
            # Depth of field off only for the multi-character review shots.
            if cid in ("T2_C03","T2_C04"):
                d=R.RCameraDofData();d.SetEnable(False)
                for f in q["frames"]:
                    k=R.RKey();k.SetTime(T(f));cam.AddDofKey(k,d)
            staged.append({"camera":cid,"keys":changes})
        for n,f in desired:
            if [n,f] not in existing:S.AddSwitchCameraKey(T(f),cameras[n])
        found=[[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]
        if found!=desired:raise RuntimeError("The camera switch is not exactly the five-shot board")
        if req.get("fix_live_framing"):
            actors={a.GetName():a for a in S.GetAvatars()}
            adult=actors["ฟ้าใส วัยสาว"]
            peers=[actors["เพื่อนๆ ตอนเด็ก "+str(i)] for i in (1,2)]
            child=actors["ฟ้าใส วัยเด็ก"]
            def bone(a,n):
                return next(b for b in a.GetSkeletonComponent().GetSkinBones() if b.GetName()=="CC_Base_"+n)
            def points(a,f):
                seek(f,65);a.Update()
                return xyz(bone(a,"Head").WorldTransform().T()),xyz(bone(a,"Hip").WorldTransform().T()),bool(a.IsVisible(T(f)))
            for sh in shots:
                n=sh["id"];a,b=sh["frames"];cam=cameras[n];keys=[]
                if n in ("T2_C01","T2_C05"):
                    for f,u in ((a,0),(b,1)):
                        head,hip,vis=points(adult,f)
                        if not vis:raise RuntimeError("Adult was not visible during captured storyboard shot "+n)
                        aim=[head[0],head[1],.61*head[2]+.39*hip[2]+1]
                        d=6*u if n=="T2_C01" else -20*u
                        loc=[aim[0]+115-d*.43,aim[1]-240+d*.91,aim[2]+10]
                        keys.append(dict(frame=f,position_cm=loc,look_at_cm=aim,focal_mm=(67 if n=="T2_C01" else 62)-u*(0 if n=="T2_C01" else 4),linear=True))
                elif n in ("T2_C03","T2_C04"):
                    for f,u in ((a,0),(b,1)):
                        hp=[points(g,f)[0] for g in peers]
                        aim=[sum(x[i] for x in hp)/2 for i in range(3)];aim[2]-=15
                        y=(min(x[1] for x in hp)+148)-(8 if n=="T2_C04" else 5)*u
                        loc=[aim[0]+(13 if n=="T2_C03" else -12),y,aim[2]+2]
                        keys.append(dict(frame=f,position_cm=loc,look_at_cm=aim,focal_mm=(24.5 if n=="T2_C03" else 25.0)+u*.6,linear=True))
                else:
                    for f,u in ((a,0),(b,1)):
                        h,hip,vis=points(child,f)
                        aim=[hip[0],hip[1]+(12*u-2),58]
                        loc=[aim[0]-245,aim[1]-130+5*u,102]
                        keys.append(dict(frame=f,position_cm=loc,look_at_cm=aim,focal_mm=35+1.5*u,linear=True))
                staged.append({"camera":n,"live_position":bridge.set_camera_keys(R,cam,keys,fps)})
        folder=Path(os.environ["TEMP"])/("DamTapPet-P2-Review-5-Cameras-Live" if req.get("fix_live_framing") else "DamTapPet-P2-Review-5-Cameras")
        folder.mkdir(exist_ok=True)
        frames=[140,424,665,1030,1910] if req.get("fix_live_framing") else [140,380,665,1030,1910]
        for q,f in zip(shots,frames):
            cid=q["id"];cam=cameras[cid];seek(f);S.SetCurrentCamera(cam);seek(f,145)
            if S.GetCurrentCamera().GetID()!=cam.GetID():raise RuntimeError("Preview was not on "+cid)
            png=folder/(cid+".png")
            if png.exists():raise RuntimeError("Do not reuse an old still")
            G.RenderImage(str(png))
            if not png.is_file() or png.stat().st_size<100:raise RuntimeError("No live image for "+cid)
            imgs.append({"shot":cid,"frame":f,"path":str(png)})
        S.SetCurrentCamera(cameras["T2_C02"]);seek(380)
        return {"status":"five_live_camera_images","project":str(target),"cuts":found,"staged":staged,"images":imgs,"qa_pass":False}
    except Exception:
        G.SetTime(oldtime)
        if oldcam is not None:S.SetCurrentCamera(oldcam)
        G.ForceViewportUpdate()
        raise


def prepare_camera_sequence_native(root,spec,R,window):
    if spec.get("native_walk_reframe") is not None:
        if spec["native_walk_reframe"].get("mode")=="restore_five_camera_board":
            return _restore_part_camera_board(root,spec,R,window,spec["native_walk_reframe"])
        req=spec["native_walk_reframe"]
        if req.get("mode")=="part2_native_review_mp4":
            import story_panel
            from PySide2 import QtCore as C,QtWidgets as W
            target=_exact_part(root,spec,R,window)
            G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
            panel=story_panel._PANEL
            if G.IsPlaying() or W.QApplication.instance().activeModalWidget() or panel is None or getattr(panel,"_rendering_video",False):
                raise RuntimeError("Native render is busy or timeline is playing")
            shotlist=[(q["id"],q["frames"][0]) for q in spec["shots"]]
            accepted=[("T2_C01",0),("T2_C02",281),("T2_C03",569),("T2_C04",762),("T2_C05",1298)]
            cuts=[(str(c.GetName()),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]
            if shotlist!=accepted or cuts!=accepted or int(fps.TickPerFrame())!=100 or spec["shots"][-1]["frames"][-1]!=2597:
                raise RuntimeError("Preview requires the exact live five-camera switch and 60fps source")
            if fps.RoundFrameIndex(G.GetStartTime())!=0 or fps.RoundFrameIndex(G.GetEndTime()) not in (2597,2598):
                raise RuntimeError("Preview requires the full live 43.3-second timeline")
            select=[c for c in window.findChildren(W.QComboBox) if c.objectName()=="qtCameraSwitchAction" and c.isVisible()]
            if len(select)!=1 or select[0].findText("Switch")<0:raise RuntimeError("Native camera switching is unavailable")
            select=select[0];before_combo=select.currentIndex()
            start=G.GetStartTime();end=G.GetEndTime();old=G.GetTime();oldcam=S.GetCurrentCamera();title=window.windowTitle()
            actual_file_timestamp=target.stat().st_mtime_ns
            original_selection=list(S.GetSelectedObjects())
            base=(Path(os.environ["TEMP"])/"DamTapPet-P2-Native-Review-CleanExport").resolve()
            base.mkdir(exist_ok=True)
            video=base/"DamTapPet-Part2-Preview.mp4";result_file=base/"result.json";running=base/"running.json"
            if video.exists() or result_file.exists() or running.exists():
                raise RuntimeError("This preview request has already been started")
            running.write_text(json.dumps({"status":"queued","project":str(target),"cuts":cuts,"output":str(video)},ensure_ascii=False),encoding="utf8")
            panel._rendering_video=True
            def run_preview():
                report={}
                original=None
                try:
                    if G.IsPlaying() or window.windowTitle()!=title or W.QApplication.instance().activeModalWidget():
                        raise RuntimeError("Active scene changed before preview started")
                    if cuts!=[(str(c.GetName()),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]:
                        raise RuntimeError("Live switch changed before preview started")
                    select.setCurrentIndex(select.findText("Switch"))
                    W.QApplication.processEvents()
                    S.ClearSelectObjects()
                    G.SetTime(T(0));G.ForceViewportUpdate()
                    if select.currentText()!="Switch":raise RuntimeError("Switch view did not activate")
                    original=G.GetRenderExportVideoParameter()
                    params=G.GetRenderExportVideoParameter()
                    cm=params.kCommon
                    cm.nOutputSizeWidth=1920;cm.nOutputSizeHeight=1080
                    cm.kFps="30"
                    cm.bFinalRender=True; cm.bHighQualityDof=False
                    params.kCommon=cm
                    params.strFormat="MP4";params.bAlphaOnly=False
                    G.SetRenderExportParameter(params)
                    got=G.GetRenderExportVideoParameter();actual=got.kCommon
                    dim=[int(actual.nOutputSizeWidth),int(actual.nOutputSizeHeight)]
                    rate=float(actual.kFps.ToFloat()) if hasattr(actual.kFps,"ToFloat") else float(str(actual.kFps).strip().lower().replace("fps","").strip())
                    if dim!=[1920,1080] or abs(rate-30)>.01 or got.bAlphaOnly or not actual.bFinalRender:
                        raise RuntimeError("iClone did not apply 480p / 30fps preview: "+str([dim,rate]))
                    panel._set_status("กำลังเรนเดอร์พรีวิวท่อน 2 ครบ 5 กล้อง")
                    running.write_text(json.dumps({"status":"rendering","output":str(video),"camera_cuts":cuts},ensure_ascii=False),encoding="utf8")
                    status=G.RenderVideo(T(0),T(2597),str(video))
                    if status.IsError():raise RuntimeError("Native render failed (status "+str(status.GetStatusCode())+")")
                    if not video.is_file() or video.stat().st_size<1024:raise RuntimeError("No preview file from iClone")
                    if target.stat().st_mtime_ns!=actual_file_timestamp:raise RuntimeError("The canonical file changed during render")
                    report={"status":"preview_rendered","file":str(video),"cuts":cuts,"dimensions":dim,"fps":rate,"bytes":video.stat().st_size,"source_saved":False}
                except Exception as exc:
                    report={"status":"preview_failed","error":repr(exc),"file":str(video)}
                finally:
                    try:
                        if original is not None:G.SetRenderExportParameter(original)
                        if window.windowTitle()==title:
                            G.SetStartTime(start);G.SetEndTime(end)
                            if before_combo>=0 and before_combo<select.count():select.setCurrentIndex(before_combo)
                            if oldcam is not None and select.currentText()!="Switch":S.SetCurrentCamera(oldcam)
                            S.ClearSelectObjects()
                            for obj in original_selection:S.SelectObject(obj)
                            G.SetTime(old);G.ForceViewportUpdate()
                    except Exception as exc:
                        report["settings_restore_warning"]=repr(exc)
                    panel._rendering_video=False
                    result_file.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
                    panel._set_status("พรีวิวท่อน 2 เสร็จ รอตรวจไฟล์" if report.get("status")=="preview_rendered" else "พรีวิวท่อน 2 ไม่สำเร็จ")
            C.QTimer.singleShot(1100,run_preview)
            return {"status":"native_preview_queued","project":str(target),"output":str(video),"receipt_file":str(result_file),"cuts":cuts,"qa_pass":False}
        if req.get("mode")=="peer_reaction_bolder":
            from PySide2 import QtCore as C,QtWidgets as W
            target=_exact_part(root,spec,R,window)
            G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
            if G.IsPlaying() or W.QApplication.instance().activeModalWidget():raise RuntimeError("Scene currently busy")
            shot3,=[q for q in spec["shots"] if q["id"]=="T2_C03"]
            shot4,=[q for q in spec["shots"] if q["id"]=="T2_C04"]
            if shot3["frames"]!=[569,761] or shot4["frames"]!=[762,1297]:raise RuntimeError("Reaction range changed")
            cams={str(c.GetName()):c for c in S.GetCameras()}
            cuts=[[str(c.GetName()),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]
            if ["T2_C03",569] not in cuts or ["T2_C04",762] not in cuts:raise RuntimeError("Wrong story switches")
            cast={a.GetName():a for a in S.GetAvatars()}
            def seek(f,ms=55):
                G.SetTime(T(f));G.ForceViewportUpdate()
                e=C.QEventLoop();C.QTimer.singleShot(ms,e.quit);e.exec_(C.QEventLoop.ExcludeUserInputEvents)
                if fps.RoundFrameIndex(G.GetTime())!=f:raise RuntimeError("The review timeline changed")
            history=[];plans=[]
            for i in (1,2):
                a=cast["เพื่อนๆ ตอนเด็ก "+str(i)];fc=a.GetFaceComponent();available=set(fc.GetExpressionNames(""))
                names=list(("Brow_Drop_Left","Brow_Drop_Right") if i==1 else ("Brow_Drop_L","Brow_Drop_R"))
                names+=["Eye_Squint_L","Eye_Squint_R","Mouth_Frown_L","Mouth_Frown_R"]
                if not set(names)<=available:raise RuntimeError("Missing exact marks for "+a.GetName())
                residual=list(fc.GetExpressionWeights(T(1297),names));entry=list(fc.GetExpressionWeights(T(569),names))
                if i==1:
                    peak=[.97,.82,.60,.46,.90,.96]
                    alt=[.94,.80,.54,.44,.90,.94]
                    fs=[(569,entry),(589,.26),(628,.72),(665,1.),(711,.81),(753,.66),(782,.73),
                        (860,.88),(949,1.),(1029,.94),(1105,.84),(1181,.72),(1257,.42),(1297,residual)]
                else:
                    peak=[.87,.98,.47,.72,.66,.96]
                    alt=[.83,.93,.44,.67,.63,.91]
                    fs=[(569,entry),(602,.26),(639,.79),(676,1.),(722,.78),(761,.68),(794,.74),
                        (879,.87),(982,1.),(1029,.97),(1120,.85),(1191,.77),(1264,.37),(1297,residual)]
                keys=[]
                for f,k in fs:
                    vv=[round(float(y),4) for y in k] if isinstance(k,list) else [round(v*k,4) for v in (peak if f<762 else alt)]
                    keys.append((f,vv))
                baseline=[]
                for f in (568,665,1029,1298):
                    seek(f);a.Update()
                    baseline.append([f,[round(float(v),3) for v in fc.GetExpressionWeights(T(f),names)]])
                plans.append((a,fc,names,keys,baseline))
            for a,fc,names,keys,baseline in plans:
                fc.BeginKeyEditing()
                try:
                    for f,v in keys:fc.AddExpressionKeys(T(f),names,v,T(8))
                finally:fc.EndKeyEditing()
                verify=[]
                for f,expected in keys:
                    seek(f);a.Update()
                    got=[round(float(k),4) for k in fc.GetExpressionWeights(T(f),names)]
                    verify.append([f,got,round(max(abs(x-y) for x,y in zip(got,expected)),5)])
                out_guard=[]
                for f in (568,1298):
                    seek(f);a.Update()
                    out_guard.append([f,[round(float(v),3) for v in fc.GetExpressionWeights(T(f),names)]])
                history.append({"actor":a.GetName(),"channels":names,"baseline":baseline,"readback":verify,"outside":out_guard})
            folder=Path(os.environ["TEMP"])/"DamTapPet-P2-Bolder-Peer-Reactions"
            folder.mkdir(exist_ok=True);images=[]
            for cname,f in (("T2_C03",665),("T2_C04",1029)):
                cam=cams[cname];seek(f);S.SetCurrentCamera(cam);seek(f,125)
                if S.GetCurrentCamera().GetID()!=cam.GetID():raise RuntimeError("Wrong camera in reaction review")
                out=folder/(cname+".png")
                if out.exists():raise RuntimeError("Do not reuse reaction review still")
                G.RenderImage(str(out))
                if not out.is_file() or out.stat().st_size<100:raise RuntimeError("Missing native reaction image")
                images.append({"shot":cname,"frame":f,"path":str(out)})
            return {"status":"stronger_two_peer_reactions","project":str(target),"evidence":history,"images":images,"qa_pass":False}
        if req.get("mode")=="peer_two_shots_no_ground":
            import story_command_bridge as bridge
            from PySide2 import QtCore as C,QtWidgets as W
            target=_exact_part(root,spec,R,window)
            G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
            if G.IsPlaying() or W.QApplication.instance().activeModalWidget():raise RuntimeError("Scene currently busy")
            shots=[q for q in spec["shots"] if q["id"] in ("T2_C03","T2_C04")]
            allcuts=[(str(cam.GetName()),int(f)) for cam,f in S.GetSwitchCameraFrameIndexs(fps)]
            if len(shots)!=2 or any((q["id"],q["frames"][0]) not in allcuts for q in shots):
                raise RuntimeError("Missing exact two reaction camera cuts")
            cams={c.GetName():c for c in S.GetCameras()}
            av={c.GetName():c for c in S.GetAvatars()}
            actors=[av["เพื่อนๆ ตอนเด็ก "+str(i)] for i in (1,2)]
            heads=[next(k for k in a.GetSkeletonComponent().GetSkinBones() if k.GetName()=="CC_Base_Head") for a in actors]
            hips=[next(k for k in a.GetSkeletonComponent().GetSkinBones() if k.GetName()=="CC_Base_Hip") for a in actors]
            folder=Path(os.environ["TEMP"])/"DamTapPet-P2-C03-C04-Upper-Without-Floor"
            folder.mkdir(exist_ok=True)
            def seek(f,ms=82):
                G.SetTime(T(f));G.ForceViewportUpdate()
                e=C.QEventLoop();C.QTimer.singleShot(ms,e.quit);e.exec_(C.QEventLoop.ExcludeUserInputEvents)
                if fps.RoundFrameIndex(G.GetTime())!=f:raise RuntimeError("The review timeline changed")
            results=[];images=[]
            for i,sh in enumerate(shots):
                cid=sh["id"];cam=cams[cid];lo,hi=sh["frames"];ks=[]
                for f,u in ((lo,0),(hi,1)):
                    seek(f)
                    for actor in actors:actor.Update()
                    if not all(actor.IsVisible(T(f)) for actor in actors):raise RuntimeError("Both peers must be present")
                    h=[xyz(k.WorldTransform().T()) for k in heads];hip=[xyz(k.WorldTransform().T()) for k in hips]
                    z=max(v[2] for v in h)-35
                    at=[sum(v[0] for v in h)/2,sum(v[1] for v in h)/2,z]
                    shift=-16 if i==0 else 18
                    loc=[at[0]+shift,min(v[1] for v in h)+148-4*u,z-67]
                    kv=dict(frame=f,position_cm=loc,look_at_cm=at,focal_mm=(26.5 if i==0 else 28.0)+.9*u,linear=True)
                    ks.append(kv)
                keys=bridge.set_camera_keys(R,cam,ks,fps)
                results.append({"camera":cid,"keys":keys})
                S.SetCurrentCamera(cam)
                for f in (lo,(lo+hi)//2,hi):
                    seek(f,110)
                    if S.GetCurrentCamera().GetID()!=cam.GetID():raise RuntimeError("Unexpected active camera")
                    j=folder/(cid+"-"+str(f)+".png")
                    if j.exists():raise RuntimeError("Refuse reuse of an older still")
                    G.RenderImage(str(j))
                    if not j.is_file() or j.stat().st_size<100:raise RuntimeError("Native review still missing")
                    images.append({"shot":cid,"frame":f,"path":str(j)})
            if allcuts!=[(str(cam.GetName()),int(f)) for cam,f in S.GetSwitchCameraFrameIndexs(fps)]:
                raise RuntimeError("Cut list was changed by framing")
            S.SetCurrentCamera(cams["T2_C03"]);seek(sum(shots[0]["frames"])//2)
            return {"status":"peer_angles_reframed","project":str(target),"keys":results,"images":images,"cuts":allcuts,"qa_pass":False}
        if req.get("mode")=="c02_easy_eyeline_keys":
            from PySide2 import QtCore as C, QtWidgets as W
            target=_exact_part(root,spec,R,window)
            G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
            if G.IsPlaying() or W.QApplication.instance().activeModalWidget():raise RuntimeError("Scene currently busy")
            sh,=[q for q in spec["shots"] if q["id"]=="T2_C02"]
            lo,hi=sh["frames"]
            cam,=[c for c in S.GetCameras() if c.GetName()==sh["id"]]
            actors={a.GetName():a for a in S.GetAvatars()}
            child=actors["ฟ้าใส วัยเด็ก"]
            peers=[actors["เพื่อนๆ ตอนเด็ก "+str(i)] for i in (1,2)]
            sk=child.GetSkeletonComponent()
            if len([sk.GetClip(i) for i in range(sk.GetClipCount()) if "female_walk_mixamo" in sk.GetClip(i).GetRtsLayerControlName() and abs(sk.GetClip(i).GetSpeed()-.75)<.001])!=3:
                raise RuntimeError("Keep the verified three slow C02 body clips")
            def seek(f,wait=42):
                G.SetTime(T(f));child.Update()
                for p in peers:p.Update()
                G.ForceViewportUpdate()
                e=C.QEventLoop();C.QTimer.singleShot(wait,e.quit);e.exec_(C.QEventLoop.ExcludeUserInputEvents)
                if fps.RoundFrameIndex(G.GetTime())!=f:raise RuntimeError("Live scene time changed")
            def bones(a):
                return {str(k.GetName())[8:]:k for k in a.GetSkeletonComponent().GetSkinBones() if str(k.GetName()).startswith("CC_Base_")}
            cb=bones(child);rigs=[bones(p) for p in peers]
            def world(n):return xyz(n.WorldTransform().T())
            def ori(n):
                q=n.WorldTransform().R()
                return [float(getattr(q,k)) for k in "xyzw"]
            def deg(a,b):
                return math.degrees(2*math.acos(min(1,abs(sum(u*v for u,v in zip(a,b))))))
            def limit(v,a,b):return max(a,min(v,b))
            def rotation_axis(parent):
                q=ori(parent);x,y,z,w=-q[0],-q[1],-q[2],q[3]
                return R.RVector3(2*(x*z+y*w),2*(y*z-x*w),1-2*(x*x+y*y))
            def direction(n,eyes,t):
                h=world(n);e=[world(z) for z in eyes]
                f=[(e[0][k]+e[1][k])*.5-h[k] for k in range(2)]
                d=[t[k]-h[k] for k in range(2)]
                if math.hypot(*f)<1 or math.hypot(*d)<5:return 0.
                return math.degrees(math.atan2(f[0]*d[1]-f[1]*d[0],f[0]*d[0]+f[1]*d[1]))
            checks=[lo,lo+30,lo+55,lo+84,lo+113,lo+142,lo+173,lo+199,lo+228,hi]
            eyes_only=bool(req.get("eyes_only"))
            results=[]
            for i,(actor,bs) in enumerate(zip(peers,rigs)):
                h=bs["Head"];eyes=[bs[k] for k in ("L_Eye","R_Eye")]
                sk=actor.GetSkeletonComponent();cl=sk.GetClipByTime(T(lo+30))
                if cl is None or cl.GetClipLength().ToFloat()<T(hi-lo+1).ToFloat():
                    raise RuntimeError("Peer already has incompatible body coverage")
                layer=cl.GetControl("Layer",h).GetDataBlock()
                dof=[layer.GetControl("Rotation/Rotation"+a) for a in "XYZ"]
                if any(q is None for q in dof):raise RuntimeError("Head-only controls not present")
                fc=actor.GetFaceComponent();names=fc.GetExpressionNames("")
                expr_names=[n for n in ("Eye_Look_Left_L","Eye_Look_Left_R","Eye_Look_Right_L","Eye_Look_Right_R") if n in names]
                if len(expr_names)!=4:expr_names=[]
                eye_layer=[]
                if not expr_names and eyes_only:
                    for eyebone in eyes:
                        block=cl.GetControl("Layer",eyebone)
                        if block is None:raise RuntimeError("This peer profile has no separate eyeball animation layer: "+actor.GetName())
                        db=block.GetDataBlock()
                        controls=[db.GetControl("Rotation/Rotation"+v) for v in "XYZ"]
                        if any(c is None for c in controls):raise RuntimeError("No safe eye-bone rotation controls: "+actor.GetName())
                        eye_layer.append(controls)
                delay=i*7
                keyframes=sorted({lo,lo+17+delay,lo+34+delay,lo+56+delay,lo+81+delay,lo+107+delay,
                                  lo+132+delay,lo+157+delay,lo+181+delay,lo+206+delay,lo+229+delay,hi})
                plans=[];original=[]
                for f in checks:
                    seek(f)
                    original.append([ori(bs[k]) for k in ("Head","Spine02","Pelvis")])
                prev=0.
                for f in keyframes:
                    seek(f)
                    t=cl.SceneTimeToClipTime(T(f))
                    initial=[float(c.GetValue(t,0.)[1]) for c in dof]
                    yaw=direction(h,eyes,world(cb["Head"]))
                    u=f-lo-delay
                    env=limit(u/35.,0,1)*limit((234-u)/49.,0,1)
                    turn=limit(yaw*.42,-16.5,16.5)*env
                    if f!=hi:turn=limit(turn,prev-6.5,prev+6.5)
                    if eyes_only:turn=0.
                    prev=turn
                    q=R.RQuaternion();q.FromAxisAngle(rotation_axis(h.GetParent()),math.radians(turn))
                    d=[float(v) for v in q.ToRotationMatrix().ToEulerAngle(R.EEulerOrder_XYZ,0.,0.,0.)[:3]]
                    values=[x+y for x,y in zip(initial,d)]
                    # CC directional eye channels; choose a small opposite-side correction before the head catches up.
                    eye=limit((yaw-turn)*.004,-.23,.23)*env
                    ww=[round(max(0,eye if "_Left_" in n else -eye),4) for n in expr_names]
                    sockets=[]
                    for eyebone,controls in zip(eyes,eye_layer):
                        rate=limit(yaw*.35,-12,12)*env
                        delta=R.RQuaternion();delta.FromAxisAngle(rotation_axis(eyebone.GetParent()),math.radians(rate))
                        vv=delta.ToRotationMatrix().ToEulerAngle(R.EEulerOrder_XYZ,0.,0.,0.)[:3]
                        sockets.append([float(c.GetValue(t,0.)[1])+w for c,w in zip(controls,vv)])
                    plans.append((f,t,values,round(yaw,2),round(turn,2),ww,sockets))
                for f,t,values,yaw,turn,ww,sockets in plans:
                    if not eyes_only:
                        for c,v in zip(dof,values):c.SetValue(t,v)
                    if expr_names:fc.AddExpressionKeys(T(f),expr_names,ww,T(0))
                    for controls,vv in zip(eye_layer,sockets):
                        for c,v in zip(controls,vv):c.SetValue(t,v)
                eye_receipt=[]
                for f,t,values,yaw,turn,ww,sockets in plans:
                    seek(f)
                    if expr_names:
                        got=[float(v) for v in fc.GetExpressionWeights(T(f),expr_names)]
                        eye_receipt.append([f,ww,[round(v,4) for v in got]])
                    else:
                        got=[[float(k.GetValue(t,0.)[1]) for k in c] for c in eye_layer]
                        diff=max((abs(v-w) for z,q in zip(got,sockets) for v,w in zip(z,q)),default=0)
                        if diff>.004:raise RuntimeError("Eyeball key differed on readback")
                        eye_receipt.append([f,sockets,got])
                measurements=[]
                for f,base in zip(checks,original):
                    seek(f)
                    d=[round(deg(q,ori(bs[k])),2) for q,k in zip(base,("Head","Spine02","Pelvis"))]
                    measurements.append({"frame":f,"head_delta":d[0],"spine_delta":d[1],"pelvis_delta":d[2],
                                         "relative_target_yaw":round(direction(h,eyes,world(cb["Head"])),2)})
                results.append({"actor":actor.GetName(),"eye_channels":expr_names or ["L_Eye","R_Eye"],
                                "head_keys":[[q[0],q[3],q[4],q[5]] for q in plans],
                                "measured":measurements,"eye_readback":eye_receipt,
                                "max_head_deg":max(q["head_delta"] for q in measurements),
                                "max_body_deg":max(max(q["spine_delta"],q["pelvis_delta"]) for q in measurements)})
            S.SetCurrentCamera(cam);seek(449,85)
            return {"status":"peer_head_eye_keys_checked","shot":sh["id"],"actors":results,"qa_pass":False}
        if req.get("mode")=="c02_slow_walk_peer_gaze":
            import story_command_bridge as bridge
            import native_insert_walk
            from PySide2 import QtCore as C, QtWidgets as W
            target=_exact_part(root,spec,R,window)
            G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
            if G.IsPlaying() or W.QApplication.instance().activeModalWidget():raise RuntimeError("Scene currently busy")
            sh,=[q for q in spec["shots"] if q["id"]=="T2_C02"]
            lo,hi=sh["frames"];end=hi+1
            if end-lo!=288:raise RuntimeError("Expected the exact four-cycle working shot")
            cam,=[c for c in S.GetCameras() if c.GetName()==sh["id"]]
            actors={a.GetName():a for a in S.GetAvatars()}
            actor=actors[req["actor"]]
            peers=[actors["เพื่อนๆ ตอนเด็ก "+str(i)] for i in (1,2)]
            sk=actor.GetSkeletonComponent()
            cs=[(str(c.GetName()),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]
            if ("T2_C02",lo) not in cs:raise RuntimeError("Wrong camera timeline")
            def row(c):
                f=fps.RoundFrameIndex(c.ClipTimeToSceneTime(T(0)))
                return (f,f+fps.RoundFrameIndex(c.GetClipLength()),str(c.GetRtsLayerControlName()))
            def clips():return [sk.GetClip(i) for i in range(sk.GetClipCount())]
            def spans():return sorted(row(c) for c in clips())
            gaze_only=bool(req.get("gaze_only"))
            before=spans()
            if [list(x) for x in before]!=req["expected_before"] or any("female_walk_mixamo" not in n for a,b,n in before if lo<=a<end):
                raise RuntimeError("Working walk topology changed; no writes: "+str(before))
            src=Path(req["path"]).resolve()
            lib=Path(json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))["MOTION"]).resolve()
            if lib not in src.parents or src.name!="female_walk_mixamo.rlMotion" or not src.is_file() or hashlib.sha256(src.read_bytes()).hexdigest()!=req["sha256"]:
                raise RuntimeError("Use only the same verified unarmed walk")
            def bones(a):
                return {str(k.GetName())[8:]:k for k in a.GetSkeletonComponent().GetSkinBones() if str(k.GetName()).startswith("CC_Base_")}
            child=bones(actor); people=[bones(p) for p in peers]
            wanted=("Hip","Head","L_Foot","R_Foot","L_Hand","R_Hand","L_Forearm","R_Forearm")
            if set(wanted)-set(child):raise RuntimeError("The actor gait rig is missing")
            settings=G.GetMotionSettingOptions()
            selection=list(S.GetSelectedObjects())
            old=G.GetTime();camera0=S.GetCurrentCamera()
            def seek(f,ms=46):
                G.SetTime(T(f));actor.Update()
                for p in peers:p.Update()
                G.ForceViewportUpdate()
                e=C.QEventLoop();C.QTimer.singleShot(ms,e.quit);e.exec_(C.QEventLoop.ExcludeUserInputEvents)
                if fps.RoundFrameIndex(G.GetTime())!=f:raise RuntimeError("Scene time changed")
            def grab(f):
                seek(f)
                return {n:xyz(child[n].WorldTransform().T()) for n in wanted}
            def orient(n):
                q=n.WorldTransform().R()
                return [float(getattr(q,k)) for k in "xyzw"]
            def deg(a,b):
                return math.degrees(2*math.acos(min(1,abs(sum(u*v for u,v in zip(a,b))))))
            baseline=[grab(f)["Hip"] for f in (lo,hi)]
            lookframes=[lo,lo+28,lo+66,lo+105,lo+142,lo+174,lo+200,lo+228,hi]
            pre=[]
            for f in lookframes:
                seek(f)
                pre.append([(orient(q["Head"]),orient(q["Spine02"]),orient(q["Pelvis"])) for q in people])
            try:
                if not gaze_only:
                    G.SetMotionSettingOptions(R.EMotionSettingOption_AlignActorMotion)
                    for i in range(4):
                        remaining=[c for c in clips() if lo<=row(c)[0]<end]
                        if not remaining:break
                        sk.DeleteClip(remaining[-1])
                    if any(lo<=v[0]<end for v in spans()):raise RuntimeError("Failed to clear exactly the old walking beats")
                    S.ClearSelectObjects();S.SelectObject(actor)
                    for a in (lo,lo+96,lo+192):
                        seek(a)
                        st=R.RFileIO.LoadFile(str(src));c=sk.GetClipByTime(T(a))
                        if st!=R.RStatus.Success or not c or row(c)[:2]!=(a,a+72):raise RuntimeError("Raw walk cycle expected 72 frames")
                        c.SetSpeed(.75)
                        if row(c)[:2]!=(a,a+96):raise RuntimeError("Expected a 96-frame slow cycle")
                    actual=spans()
                    if [(a,b) for a,b,n in actual if lo<=a<end]!=[(lo,lo+96),(lo+96,lo+192),(lo+192,end)]:
                        raise RuntimeError("Slow blocks did not fill the camera card")
                    if actual[0]!=before[0]:raise RuntimeError("A preceding clip changed")
                    if not any(a==end and b==before[-1][1] for a,b,n in actual):
                        q=sk.AddClip(T(end))
                        if not q:raise RuntimeError("Could not restore the following existing neutral range")
                        q.SetLength(T(before[-1][1]-end))
                seams=[round(math.dist(grab(f-1)["Hip"],grab(f)["Hip"]),3) for f in (lo+96,lo+192)]
                samples=[grab(f) for f in range(lo+10,end-8,6)]
                gait=native_insert_walk.gait_metrics(samples[:15])
                head_motion=sum(1 for p in samples if all(p[s+"_Hand"][2]<p[s+"_Forearm"][2] for s in ("L","R")))
                newpath=[grab(f) for f in (lo,lo+72,lo+144,lo+216,hi)]
                if not gait["qualified"] or max(seams)>12 or head_motion<len(samples)-2:
                    raise RuntimeError("Slow natural gait did not verify: "+str([seams,gait,head_motion,len(samples)]))
                names=[];gaze_errors=[]
                for i,p in enumerate(peers):
                    try:
                        la=p.GetSkeletonComponent().GetLookAtComponent()
                        st=la.AddLookAtKey(T(lo),T(lo),child["Head"],0.,0.)
                        if st is not None and st!=R.RStatus.Success:raise RuntimeError("Native Look At target was not accepted: "+str(st))
                        seek(lo+1)
                        controls=[]
                        for body in (False,True):
                            db=la.GetLookAtWeightDataBlock(body)
                            if db is None:raise RuntimeError("Native Look At "+("Body" if body else "Head")+" weight channel did not materialize")
                            aa=[str(a.GetName()) for a in db.GetAttributes()]
                            c=next((db.GetControl(k) for k in aa if "weight" in k.casefold() and db.GetControl(k)),None)
                            if c is None and len(aa)==1:c=db.GetControl(aa[0])
                            if c is None:raise RuntimeError("No supported Head/Body Weight animation control: "+str(aa))
                            controls.append(c)
                        delay=8*i
                        weights=[(lo,0),(lo+20+delay,.10),(lo+50+delay,.27),(lo+98+delay,.37),
                                 (lo+136+delay,.27),(lo+173+delay,.10),(lo+206+delay,0),(hi,0)]
                        for f,w in weights:
                            controls[0].SetValue(T(f),w);controls[1].SetValue(T(f),0.)
                        obs=[(f,round(float(controls[0].GetValue(T(f),0.)[1]),3),round(float(controls[1].GetValue(T(f),0.)[1]),3)) for f,w in weights]
                        if any(abs(w-h)>.02 or abs(b)>.001 for (_,w),(_,h,b) in zip(weights,obs)):
                            raise RuntimeError("Native head/body look-at weights did not read back")
                        names.append({"name":p.GetName(),"weights":obs})
                    except Exception as e:gaze_errors.append([p.GetName(),str(e)])
                gaze=[]
                angles=[]
                for f,bb in zip(lookframes,pre):
                    seek(f)
                    angles.append([f,[(round(deg(pr[0],orient(n["Head"])),2),round(deg(pr[1],orient(n["Spine02"])),2),round(deg(pr[2],orient(n["Pelvis"])),2)) for n,pr in zip(people,bb)]])
                for i,p in enumerate(peers):
                    v=[r[1][i] for r in angles]
                    gaze.append({"actor":p.GetName(),"head_delta_deg":max(x[0] for x in v),"spine_delta_deg":max(x[1] for x in v),"pelvis_delta_deg":max(x[2] for x in v)})
                # Recenter the already accepted no-ground angle on the now shorter path.
                start,stop=newpath[0]["Head"],newpath[-1]["Head"];z=sum(r["Head"][2] for r in newpath)/len(newpath)
                keys=[]
                for f,u in ((lo,0),(hi,1)):
                    h=[start[i]+(stop[i]-start[i])*u for i in range(3)]
                    keys.append(dict(frame=f,position_cm=[h[0]-22,h[1]-206+5*u,z-29],
                                     look_at_cm=[h[0],h[1]+4-8*u,z-1],focal_mm=67+1.8*u,linear=True))
                bridge.set_camera_keys(R,cam,keys,fps)
                if cs!=[(str(c.GetName()),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]:raise RuntimeError("Camera cuts changed")
                folder=Path(os.environ["TEMP"])/"DamTapPet-P2-C02-Slow-And-Gaze-Active"
                folder.mkdir(exist_ok=True);images=[]
                S.SetCurrentCamera(cam)
                for f in (lo+32,lo+108,lo+168,hi):
                    seek(f,92)
                    if S.GetCurrentCamera().GetID()!=cam.GetID():break
                    file=folder/(str(f)+".png")
                    if not file.exists():G.RenderImage(str(file))
                    if file.is_file() and file.stat().st_size>100:images.append(str(file))
                seek(lo+168,70)
                return {"status":"slow_walk_and_gaze_review","shot":sh["id"],"speed":.75,"before":before,"after":spans(),"seams_cm":seams,"gait":gait,
                        "travel_cm":[math.dist(*baseline),math.dist(newpath[0]["Hip"],newpath[-1]["Hip"])],"target_weights":names,"gaze_errors":gaze_errors,
                        "angles":angles,"gaze_measurement":gaze,"images":images,"qa_pass":False}
            finally:
                G.SetMotionSettingOptions(settings)
                S.ClearSelectObjects()
                for o in selection:S.SelectObject(o)
                G.ForceViewportUpdate()
        if req.get("mode")=="c02_walking_no_floor":
            import story_command_bridge as bridge
            from PySide2 import QtCore as C, QtWidgets as W
            target=_exact_part(root,spec,R,window)
            G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
            if G.IsPlaying() or W.QApplication.instance().activeModalWidget():raise RuntimeError("Scene currently busy")
            sh,=[q for q in spec["shots"] if q["id"]=="T2_C02"]
            lo,hi=sh["frames"]
            cs=[(str(c.GetName()),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]
            if ("T2_C02",lo) not in cs:raise RuntimeError("Exact walking camera switch is not active")
            cam,=[c for c in S.GetCameras() if c.GetName()==sh["id"]]
            actor,=[a for a in S.GetAvatars() if a.GetName()==req["actor"]]
            sk=actor.GetSkeletonComponent()
            clips=[str(sk.GetClip(i).GetRtsLayerControlName()) for i in range(sk.GetClipCount())]
            if not any("female_walk_mixamo" in v for v in clips):raise RuntimeError("Expected the approved walking asset")
            head,=[x for x in sk.GetSkinBones() if x.GetName()=="CC_Base_Head"]
            def seek(f,wait=65):
                G.SetTime(T(f));G.ForceViewportUpdate()
                e=C.QEventLoop();C.QTimer.singleShot(wait,e.quit);e.exec_(C.QEventLoop.ExcludeUserInputEvents)
                if fps.RoundFrameIndex(G.GetTime())!=f:raise RuntimeError("Unexpected live frame")
            sampled=[]
            for f in (lo,lo+72,lo+144,lo+216,hi):
                seek(f);actor.Update()
                if not actor.IsVisible(T(f)):raise RuntimeError("Expected the real child on this card")
                sampled.append(xyz(head.WorldTransform().T()))
            start,stop=sampled[0],sampled[-1]
            if math.dist(start,stop)<150:raise RuntimeError("The expected walk across the set is not present")
            z=sum(a[2] for a in sampled)/len(sampled)
            anchors=[]
            for f,u in ((lo,0),(hi,1)):
                h=[start[i]+(stop[i]-start[i])*u for i in range(3)]
                aim=[h[0],h[1]+4-8*u,z-1]
                loc=[h[0]-22,h[1]-206+5*u,z-29]
                anchors.append(dict(frame=f,position_cm=loc,look_at_cm=aim,focal_mm=67+1.8*u,linear=True))
            keys=bridge.set_camera_keys(R,cam,anchors,fps)
            if cs!=[(str(c.GetName()),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]:
                raise RuntimeError("Cut list changed unexpectedly")
            folder=Path(os.environ["TEMP"])/"DamTapPet-P2-C02-Walking-Clear"
            folder.mkdir(exist_ok=True);captures=[]
            S.SetCurrentCamera(cam)
            for f in (lo,307,380,424,500,hi):
                seek(f,100)
                if S.GetCurrentCamera().GetID()!=cam.GetID():raise RuntimeError("Wrong camera in native review")
                out=folder/(str(f)+".png")
                if out.exists():raise RuntimeError("Existing still not reused")
                G.RenderImage(str(out))
                if not out.is_file() or out.stat().st_size<100:raise RuntimeError("Missing camera still")
                captures.append({"frame":f,"path":str(out)})
            seek(424)
            return {"status":"walking_camera_above_floor","project":str(target),"shot":sh["id"],"keys":keys,"images":captures,"cuts":cs,"qa_pass":False}
        if req.get("mode")=="c01_full_head_no_floor":
            import story_command_bridge as bridge
            from PySide2 import QtCore as C, QtWidgets as W
            target=_exact_part(root,spec,R,window)
            G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
            if G.IsPlaying() or W.QApplication.instance().activeModalWidget():raise RuntimeError("Scene currently busy")
            sh,=[q for q in spec["shots"] if q["id"]=="T2_C01"]
            lo,hi=sh["frames"]
            cs=[(str(c.GetName()),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]
            if not cs or cs[0]!=("T2_C01",lo):raise RuntimeError("Exact opening camera switch is not active")
            cam,=[c for c in S.GetCameras() if c.GetName()==sh["id"]]
            adult,=[a for a in S.GetAvatars() if a.GetName()==req["actor"]]
            b,=[x for x in adult.GetSkeletonComponent().GetSkinBones() if x.GetName()=="CC_Base_Head"]
            def seek(f,wait=85):
                G.SetTime(T(f));G.ForceViewportUpdate()
                e=C.QEventLoop();C.QTimer.singleShot(wait,e.quit);e.exec_(C.QEventLoop.ExcludeUserInputEvents)
                if fps.RoundFrameIndex(G.GetTime())!=f:raise RuntimeError("Live frame changed during check")
            kk=[]; heads=[]
            for f,u in ((lo,0),(hi,1)):
                seek(f);adult.Update()
                if not adult.IsVisible(T(f)):raise RuntimeError("Adult is not visible in opening")
                hd=xyz(b.WorldTransform().T());heads.append(hd)
                loc=[hd[0]-52,hd[1]-173+5*u,hd[2]-15.]
                aim=[hd[0],hd[1],hd[2]+4.]
                kk.append(dict(frame=f,position_cm=loc,look_at_cm=aim,focal_mm=85+1.3*u,linear=True))
            keys=bridge.set_camera_keys(R,cam,kk,fps)
            if cs!=[(str(c.GetName()),int(f)) for c,f in S.GetSwitchCameraFrameIndexs(fps)]:
                raise RuntimeError("Cut list changed unexpectedly")
            folder=Path(os.environ["TEMP"])/"DamTapPet-P2-C01-Headroom-Close"
            folder.mkdir(exist_ok=True); captures=[]
            S.SetCurrentCamera(cam)
            for f in (lo,(lo+hi)//2,hi):
                seek(f,115)
                if S.GetCurrentCamera().GetID()!=cam.GetID():raise RuntimeError("Off-camera review blocked")
                file=folder/(str(f)+".png")
                if file.exists():raise RuntimeError("Existing image must not be reused")
                G.RenderImage(str(file))
                if not file.is_file() or file.stat().st_size<100:raise RuntimeError("Missing opening still")
                captures.append({"frame":f,"path":str(file)})
            seek((lo+hi)//2)
            return {"status":"opening_camera_headroom_adjusted","project":str(target),"shot":sh["id"],
                    "keys":keys,"head_samples":heads,"images":captures,"cuts":cs,"qa_pass":False}
        if req.get("mode")=="widen_verified_camera":
            import story_command_bridge as bridge
            from PySide2 import QtCore as C, QtWidgets as W
            target=_exact_part(root,spec,R,window)
            G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
            if G.IsPlaying() or W.QApplication.instance().activeModalWidget():raise RuntimeError("Scene busy")
            shot,=[x for x in spec["shots"] if x["id"]==req["shot"]]
            cam,=[c for c in S.GetCameras() if c.GetName()==shot["id"]]
            ctrl=cam.GetControl("Transform")
            a,b=shot["frames"]
            keys=req["anchors"]
            if [k["frame"] for k in keys]!=[a,b]:raise RuntimeError("Expected exact verified camera range")
            for k in keys:
                time=T(k["frame"]);tr=R.RTransform();ctrl.GetValue(time,tr);p0,q0=bridge.trans_values(tr)
                if math.dist(p0,k["position_cm"])>.08 or abs(sum(x*y for x,y in zip(q0,k["rotation_xyzw"])))<.999:
                    raise RuntimeError("Camera is being adjusted elsewhere; no edits")
            after=bridge.set_camera_keys(R,cam,[{"frame":a,"focal_mm":28.5},{"frame":b,"focal_mm":30.0}],fps)
            S.SetCurrentCamera(cam)
            folder=Path(os.environ["TEMP"])/"DamTapPet-C02-Clear-Reframe-Final"
            folder.mkdir(exist_ok=True);images=[]
            def seek(f):
                G.SetTime(T(f));G.ForceViewportUpdate()
                event=C.QEventLoop();C.QTimer.singleShot(95,event.quit);event.exec_(C.QEventLoop.ExcludeUserInputEvents)
            for f in (a,a+22,(a+b)//2,b-14,b):
                seek(f)
                if S.GetCurrentCamera().GetID()!=cam.GetID():raise RuntimeError("Unexpected active camera")
                file=folder/(str(f)+".png")
                if not file.exists():G.RenderImage(str(file))
                if file.is_file() and file.stat().st_size>100:images.append(str(file))
            seek((a+b)//2)
            return {"status":"wider_clear_camera_review","shot":shot["id"],"project":str(target),"keys":after,"images":images,"qa_pass":False}
        return _reframe_travel_camera(root,spec,R,window,req)
    target=_exact_part(root,spec,R,window)
    G,S=R.RGlobal,R.RScene
    fps=G.GetFps();T=fps.IndexedFrameTime
    cameras={str(c.GetName()):c for c in S.GetCameras()}
    actors={str(a.GetName()):a for a in S.GetAvatars()}
    shots=spec["shots"]
    names=[x["id"] for x in shots]
    if len(set(names))!=len(names) or not set(names)<=set(cameras):
        raise RuntimeError("Missing or ambiguous planned camera")
    desired=[[x["id"],x["frames"][0]] for x in shots]
    existing=[[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]
    if existing and existing!=desired:raise RuntimeError("Preserve existing switch edits")
    # Reuse the exact native camera-mode selector already used by
    # story_panel._quick_switch. Direct Qt API, not simulated input.
    from PySide2 import QtWidgets as W,QtCore as C
    combos=[c for c in window.findChildren(W.QComboBox) if c.objectName()=="qtCameraSwitchAction" and c.isVisible()]
    if len(combos)!=1 or combos[0].findText("Switch")<0:raise RuntimeError("Native Camera Switch selector unavailable")
    combo=combos[0]
    # Sample the actual evaluated actor at each endpoint before writing any keys.
    old_time=G.GetTime()
    pending=[];focus_samples=[]
    try:
        for sh in shots:
            c=cameras[sh["id"]];a,b=sh["frames"]
            ctrl=c.GetControl("Transform")
            if abs(float(c.GetFocalLength(T(a)))-float(sh["focal"]))>.1:
                raise RuntimeError("Lens mismatch at planned shot: "+sh["id"])
            d=sh["dof"];enabled=bool(d["enabled"])
            for f in sorted({a,b}):
                tr=R.RTransform();ctrl.GetValue(T(f),tr)
                data=R.RCameraDofData();data.SetEnable(enabled)
                if enabled:
                    focus_prop=(spec.get("native_stage") or {}).get("dof_focus_prop",{}).get(sh["id"])
                    if focus_prop:
                        if not spec.get("_workspace_segment") or len(shots)!=1 or not focus_prop.startswith(sh["id"]+"_") or d["focus"] in actors:
                            raise ValueError("Prop focus requires the exact isolated insert")
                        prop,=[p for p in S.GetProps() if p.GetName()==focus_prop]
                        G.SetTime(T(f));prop.Update();G.ForceViewportUpdate()
                        if not prop.IsVisible(T(f)):raise RuntimeError("Focus prop invisible")
                        high,mid,low=R.RVector3(),R.RVector3(),R.RVector3()
                        prop.GetBounds(high,mid,low)
                        v=tr.T(); h=R.RVector3(mid.x,mid.y,.25*mid.z+.75*high.z)
                        distance=math.dist(xyz(h),xyz(v))
                        if not math.isfinite(distance) or distance<=0:raise RuntimeError("Invalid prop focus")
                        data.SetFocus(distance);data.SetRange(32);data.SetNearTransitionRegion(72);data.SetFarTransitionRegion(110)
                        data.SetNearBlurScale(.55);data.SetFarBlurScale(.63)
                        focus_samples.append({"shot":sh["id"],"frame":f,"prop":focus_prop,"target_cm":xyz(h),"camera_cm":xyz(v),"focus_cm":round(distance,3)})
                        key=R.RKey();key.SetTime(T(f));pending.append((c,key,data))
                        continue
                    actor=actors[d["focus"]]
                    G.SetTime(T(f));actor.Update();G.ForceViewportUpdate()
                    loop=C.QEventLoop();C.QTimer.singleShot(90,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
                    if fps.RoundFrameIndex(G.GetTime())!=f:
                        raise RuntimeError("DOF sample frame mismatch: "+sh["id"])
                    head=next(x for x in actor.GetSkeletonComponent().GetSkinBones() if x.GetName()=="CC_Base_Head")
                    h=head.WorldTransform().T();v=tr.T()
                    distance=math.sqrt((h.x-v.x)**2+(h.y-v.y)**2+(h.z-v.z)**2)
                    if not math.isfinite(distance) or distance<=0:
                        raise RuntimeError("Invalid DOF focus distance: "+sh["id"])
                    data.SetFocus(distance)
                    data.SetRange(85 if sh["size"] in ("MS","OTS") else 48)
                    data.SetFarTransitionRegion(150);data.SetNearTransitionRegion(90)
                    data.SetNearBlurScale(.6);data.SetFarBlurScale(.65)
                    focus_samples.append({"shot":sh["id"],"frame":f,"actor":d["focus"],
                                          "head_cm":xyz(h),"camera_cm":xyz(v),"focus_cm":round(distance,3)})
                key=R.RKey();key.SetTime(T(f));pending.append((c,key,data))
    finally:
        G.SetTime(old_time);G.ForceViewportUpdate()
    for c,key,data in pending:
        c.AddDofKey(key,data)
    if not existing:
        for name,f in desired:S.AddSwitchCameraKey(T(f),cameras[name])
    actual=[[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]
    if actual!=desired:raise RuntimeError("Camera sequence readback differs: "+str(actual))
    if combo.currentText()!="Switch":combo.setCurrentIndex(combo.findText("Switch"))
    if combo.currentText()!="Switch":raise RuntimeError("Native Camera Switch selection failed")
    checks=[]
    try:
        for sh in shots:
            f=sum(sh["frames"])//2
            G.SetTime(T(f));G.ForceViewportUpdate()
            loop=C.QEventLoop();C.QTimer.singleShot(90,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
            cam=S.GetCurrentCamera()
            checks.append({"frame":f,"expected":sh["id"],"camera":cam.GetName() if cam else None,
                           "lens":float(cam.GetFocalLength(T(f))) if cam else None,"dof":bool(cam.GetDOFData().GetEnable()) if cam else None})
    finally:
        G.SetTime(T(0));G.ForceViewportUpdate()
    play_range=None
    if (spec.get("native_stage") or {}).get("play_only_segment") is True:
        if not spec.get("_workspace_segment") or len(shots)!=1 or G.IsPlaying():
            raise RuntimeError("Exact idle isolated shot required for playback range")
        first,last=shots[0]["frames"]
        if fps.RoundFrameIndex(G.GetEndTime()) not in (last,last+1):
            raise RuntimeError("Preserve unexpected project end")
        G.SetEndTime(T(last))
        G.SetStartTime(T(first))
        preview_start=getattr(G,"SetPreviewStartTime",None)
        if callable(preview_start):preview_start(T(first))
        G.SetPreviewEndTime(T(last))
        G.SetTime(T(first));G.ForceViewportUpdate()
        loop=C.QEventLoop();C.QTimer.singleShot(120,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
        play_range=[fps.RoundFrameIndex(v) for v in (G.GetStartTime(),G.GetEndTime(),G.GetTime())]
        if play_range!=[first,last,first]:
            raise RuntimeError("Playback range read-back differs: "+str(play_range))
    return {"status":"camera_sequence_ready","project":str(target),"cuts":actual,"view_mode":combo.currentText(),
            "switch_readback":checks,"dof_focus_samples":focus_samples,"dof_planned":True,"play_range":play_range,"qa_pass":False,"verified":False}


def sync_camera_switch_native(root,spec,R,window):
    """Sync Switch camera cuts to match the current storyboard shots exactly."""
    target=_exact_part(root,spec,R,window)
    G,S=R.RGlobal,R.RScene
    fps=G.GetFps();T=fps.IndexedFrameTime
    cameras={str(c.GetName()):c for c in S.GetCameras()}
    shots=spec["shots"]
    names=[x["id"] for x in shots]
    if len(set(names))!=len(names) or not set(names)<=set(cameras):
        raise RuntimeError("Missing or ambiguous planned camera")
    desired=[[x["id"],int(x["frames"][0])] for x in shots]
    before=[[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]
    if before!=desired:
        S.ClearSwitchCameraKeys()
        for name,f in desired:S.AddSwitchCameraKey(T(f),cameras[name])
    actual=[[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]
    if actual!=desired:raise RuntimeError("Camera sequence readback differs: "+str(actual))
    from PySide2 import QtWidgets as W
    combos=[c for c in window.findChildren(W.QComboBox) if c.objectName()=="qtCameraSwitchAction" and c.isVisible()]
    if len(combos)!=1 or combos[0].findText("Switch")<0:raise RuntimeError("Native Camera Switch selector unavailable")
    combo=combos[0]
    if combo.currentText()!="Switch":combo.setCurrentIndex(combo.findText("Switch"))
    if combo.currentText()!="Switch":raise RuntimeError("Native Camera Switch selection failed")
    G.ForceViewportUpdate()
    return {"status":"camera_switch_synced","project":str(target),"before":before,"cuts":actual,
            "view_mode":combo.currentText(),"qa_pass":False,"verified":False}


def _stage_imported_wardrobe_variant(root,spec,R,window,plan):
    """Use a verified user-imported wardrobe variant, preserving the old avatar and all other tracks."""
    target=_exact_part(root,spec,R,window)
    if len(spec["shots"])!=1 or not spec.get("_workspace_segment") or set(plan)!={"actor","donor","old_id","donor_id","garment","archive"}:
        raise ValueError("Exact isolated wardrobe variant required")
    sh=spec["shots"][0]
    if sh["id"]!=spec.get("_location_shot") or not any(a["actor"]==plan["actor"] and a.get("visible",True) for a in sh["acting"]):
        raise ValueError("Wardrobe actor must be on the exact storyboard card")
    G,S=R.RGlobal,R.RScene; fps=G.GetFps();T=fps.IndexedFrameTime
    lo,hi=sh["frames"]; a_by_name={a.GetName():a for a in S.GetAvatars()}
    old,new=a_by_name[plan["actor"]],a_by_name[plan["donor"]]
    if str(old.GetID())!=plan["old_id"] or str(new.GetID())!=plan["donor_id"] or plan["archive"] in a_by_name:
        raise RuntimeError("Wardrobe avatar identity changed; no edits")
    garment_lists=[]
    for a in (old,new):
        cloths=list(a.GetClothes())
        chosen,=[c for c in cloths if c.GetName()==plan["garment"]]
        mesh,=list(chosen.GetMeshes())
        garment_lists.append((sorted(c.GetName() for c in cloths),mesh))
    def geom(m):
        v=m.GetVertices(False)
        return tuple(tuple(round(float(getattr(p,k)),4) for k in "xyz") for p in v)
    g0,g1=[x[1] for x in garment_lists]
    if (garment_lists[0][0]!=garment_lists[1][0] or
        (g0.GetVerticesCount(),g0.GetFacesCount())!=(g1.GetVerticesCount(),g1.GetFacesCount())):
        raise RuntimeError("Missing exact same-topology alternate blouse")
    if geom(g0)==geom(g1):
        raise RuntimeError("Imported blouse geometry is identical to the scene's old blouse")
    cut=[[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]
    if cut!=[[sh["id"],lo]] or G.IsPlaying():raise RuntimeError("Exact idle camera switch required")
    sk=new.GetSkeletonComponent()
    def rows():
        return sorted((fps.RoundFrameIndex(sk.GetClip(i).ClipTimeToSceneTime(R.RTime.FromValue(0))),
                       fps.RoundFrameIndex(sk.GetClip(i).GetClipLength())) for i in range(sk.GetClipCount()))
    before=rows()
    if len(before)!=1 or before[0][0]!=0 or before[0][1]>lo-30:
        raise RuntimeError("Preserve existing live donor motion outside the proven setup")
    ac,nc=old.GetControl("Transform"),new.GetControl("Transform")
    if ac is None or nc is None or nc.GetKeyCount()>1:raise RuntimeError("Do not overwrite authored donor transforms")
    old_time=G.GetTime()
    anchors={}
    for f in (0,lo,hi):
        t=R.RTransform();ac.GetValue(T(f),t);anchors[f]=t
    neutral=sk.AddClip(T(lo))
    if not neutral:raise RuntimeError("No native stationary base was created")
    neutral.SetLength(T(hi-lo+1))
    if rows()!=before+[(lo,hi-lo+1)]:raise RuntimeError("Stationary donor base length differs")
    for f,t in anchors.items():nc.SetValue(T(f),t)
    new.Update()
    G.SetTime(T(lo));G.ForceViewportUpdate()
    p0,p1=xyz(old.WorldTransform().T()),xyz(new.WorldTransform().T())
    if math.dist(p0,p1)>.2:raise RuntimeError("Repaired actor is not in the original position")
    for f in (0,lo,hi):
        old.SetVisible(T(f),False);new.SetVisible(T(f),True)
    old.SetName(plan["archive"]);new.SetName(plan["actor"]);old.Update();new.Update()
    for f in (lo,hi):
        if old.IsVisible(T(f)) or not new.IsVisible(T(f)):raise RuntimeError("Unequal visibility readback")
    G.SetTime(T(lo));G.ForceViewportUpdate()
    return {"status":"wardrobe_variant_staged","actor":new.GetName(),"actor_id":str(new.GetID()),
            "old_actor_kept":old.GetName(),"geometry_distinct":True,"pose_clip":[lo,hi+1],
            "position":[p0,p1],"cuts":cut,"qa_pass":False}


def _match_archived_rest_arms(root,spec,R,window,plan):
    """Copy only the original actor's resting arms onto the staged repaired actor."""
    target=_exact_part(root,spec,R,window)
    if not spec.get("_workspace_segment") or len(spec["shots"])!=1 or set(plan)!={"actor","archive","actor_id","archive_id"}:
        raise ValueError("Exact isolated original arm pose required")
    sh=spec["shots"][0]; lo,hi=sh["frames"]
    if sh["id"]!=spec.get("_location_shot") or not any(a["actor"]==plan["actor"] and a.get("visible",True) for a in sh["acting"]):
        raise ValueError("Exact visible storyboard arm actor required")
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    aa={a.GetName():a for a in S.GetAvatars()};a=aa[plan["actor"]];old=aa[plan["archive"]]
    if (str(a.GetID()),str(old.GetID()))!=(plan["actor_id"],plan["archive_id"]) or old.IsVisible(T(lo)):
        raise RuntimeError("Expected actor and retained hidden original")
    sk=a.GetSkeletonComponent();clip=sk.GetClipByTime(T(lo))
    if not clip or fps.RoundFrameIndex(clip.ClipTimeToSceneTime(R.RTime.FromValue(0)))!=lo or fps.RoundFrameIndex(clip.GetClipLength())!=hi-lo+1:
        raise RuntimeError("Exact new single-shot pose clip required")
    pattern=re.compile(r"CC_Base_[LR]_(?:Clavicle|Upperarm|Forearm|Hand|(?:Thumb|Index|Mid|Ring|Pinky)[123])$")
    def bones(obj):
        return {b.GetName():b for b in obj.GetSkeletonComponent().GetSkinBones() if pattern.fullmatch(b.GetName())}
    before=G.GetTime()
    def seek(f):
        G.SetTime(T(f));old.Update();a.Update();G.ForceViewportUpdate()
    try:
        seek(lo)
        bn,bo=bones(a),bones(old)
        if set(bn)!=set(bo) or len(bn)!=38:raise RuntimeError("Matched native upper-body controls required")
        todo=[]
        for name,n in bn.items():
            db=clip.GetControl("Layer",n).GetDataBlock()
            ctrls=[db.GetControl("Rotation/Rotation"+axis) for axis in "XYZ"]
            if any(c is None for c in ctrls):raise RuntimeError("Missing exact motion layer control")
            n0=n.LocalTransform().R();o0=bo[name].LocalTransform().R()
            angles=o0.Multiply(n0.Inverse()).ToRotationMatrix().ToEulerAngle(R.EEulerOrder_XYZ,0.,0.,0.)
            todo.append((ctrls,[float(v) for v in angles[:3]]))
        for f in (lo,hi):
            t=clip.SceneTimeToClipTime(T(f))
            for ctrls,angles in todo:
                for c,v in zip(ctrls,angles):c.SetValue(t,v)
        measures=[]
        for f in (lo,(lo+hi)//2,hi):
            seek(f)
            measures.append([f,[round(math.dist(xyz(bn["CC_Base_"+s+"_Hand"].WorldTransform().T()),
                                                  xyz(bo["CC_Base_"+s+"_Hand"].WorldTransform().T())),3) for s in "LR"]])
        corrections={}
        for row,side in enumerate("LR"):
            if max(m[1][row] for m in measures)<2.:continue
            n0,n1,n2=[bn["CC_Base_"+side+"_"+k] for k in ("Upperarm","Forearm","Hand")]
            b0,b1,b2=[bo["CC_Base_"+side+"_"+k] for k in ("Upperarm","Forearm","Hand")]
            seek(lo);goal=xyz(b2.WorldTransform().T())+xyz(b1.WorldTransform().T())
            controls=[]
            for node in (n0,n1):
                db=clip.GetControl("Layer",node).GetDataBlock()
                controls.extend(db.GetControl("Rotation/Rotation"+ax) for ax in "XYZ")
            first=clip.SceneTimeToClipTime(T(lo))
            start=[float(c.GetValue(first,0.)[1]) for c in controls]
            def sample(v):
                for c,x in zip(controls,v):c.SetValue(first,x)
                seek(lo+1);seek(lo)
                return xyz(n2.WorldTransform().T())+xyz(n1.WorldTransform().T())
            def solve(A,B):
                m=[list(row)+[rhs] for row,rhs in zip(A,B)]; n=len(B)
                for i in range(n):
                    k=max(range(i,n),key=lambda j:abs(m[j][i]));m[i],m[k]=m[k],m[i]
                    div=m[i][i]
                    if abs(div)<1.e-10:raise RuntimeError("Singular arm solve")
                    m[i]=[v/div for v in m[i]]
                    for j in range(n):
                        if j!=i:m[j]=[v-m[j][i]*w for v,w in zip(m[j],m[i])]
                return [row[-1] for row in m]
            q=start[:];v=sample(q)
            for _ in range(15):
                if math.dist(v,goal)<1.4:break
                columns=[]
                for i in range(6):
                    a_=q[:];a_[i]+=.035
                    columns.append([(x-y)/.035 for x,y in zip(sample(a_),v)])
                normal=[[sum(x*y for x,y in zip(c,d))+(1.5 if i==j else 0.) for j,d in enumerate(columns)] for i,c in enumerate(columns)]
                rhs=[sum(x*(g-y) for x,g,y in zip(c,goal,v)) for c in columns]
                change=[max(-.30,min(.30,x)) for x in solve(normal,rhs)]
                tryq=[x+y for x,y in zip(q,change)];tryv=sample(tryq)
                if math.dist(tryv,goal)>=math.dist(v,goal):
                    tryq=[x+y*.4 for x,y in zip(q,change)];tryv=sample(tryq)
                    if math.dist(tryv,goal)>=math.dist(v,goal):break
                q,v=tryq,tryv
            if math.dist(sample(q),goal)>3.5:
                sample(start);raise RuntimeError("Rest arm did not reach its original stance: "+side)
            final=clip.SceneTimeToClipTime(T(hi))
            for c,x in zip(controls,q):c.SetValue(final,x)
            corrections[side]=round(math.dist(v,goal),3)
        measures=[]
        for f in (lo,(lo+hi)//2,hi):
            seek(f)
            measures.append([f,[round(math.dist(xyz(bn["CC_Base_"+s+"_Hand"].WorldTransform().T()),
                                                  xyz(bo["CC_Base_"+s+"_Hand"].WorldTransform().T())),3) for s in "LR"]])
        if max(x for _,s in measures for x in s)>3.5:raise RuntimeError("Arm pose did not stay in tolerance")
        return {"status":"rest_arms_matched","actor":a.GetName(),"bones":len(todo),"hand_residual_cm":measures,
                "corrections":corrections,"qa_pass":False}
    finally:G.SetTime(before);G.ForceViewportUpdate()


def _restore_native_standing_pose(root,spec,R,window,plan):
    target=_exact_part(root,spec,R,window)
    if not spec.get("_workspace_segment") or len(spec["shots"])!=1 or set(plan)!={"actor","actor_id"}:
        raise ValueError("Exact isolated standing pose required")
    sh=spec["shots"][0];lo,hi=sh["frames"]
    if sh["id"]!=spec.get("_location_shot") or not any(i["actor"]==plan["actor"] and i.get("visible",True) for i in sh["acting"]):
        raise ValueError("Exact storyboard standing actor required")
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    a,=[x for x in S.GetAvatars() if x.GetName()==plan["actor"] and str(x.GetID())==plan["actor_id"]]
    if G.IsPlaying():raise RuntimeError("Stop playback before reset")
    sk=a.GetSkeletonComponent()
    def row(c):
        return (fps.RoundFrameIndex(c.ClipTimeToSceneTime(R.RTime.FromValue(0))),fps.RoundFrameIndex(c.GetClipLength()),str(c.GetRtsLayerControlName()))
    def rows():return sorted(row(sk.GetClip(i)) for i in range(sk.GetClipCount()))
    before=rows()
    if len(before)==1 and before[0][:2]==(0,lo):
        current=sk.GetClip(0)
        current.SetLength(T(hi+1))
        if row(current)[:2]!=(0,hi+1):raise RuntimeError("Extended native pose range differs")
        G.SetTime(T(lo));a.Update();G.ForceViewportUpdate()
        return {"status":"native_standing_pose_ready","actor":a.GetName(),"object_id":str(a.GetID()),"before":before,"after":rows(),"qa_pass":False}
    if len(before)!=2 or before[0][0]!=0 or before[0][1]>lo-30 or before[1][:2]!=(lo,hi-lo+1):
        raise RuntimeError("Preserve unknown pose clips")
    path=Path(r"C:/Users/Public/Documents/Reallusion/Reallusion Templates/Animation/Pose/Calibration/Stand Pose_F.rlPose")
    if not path.is_file():raise RuntimeError("Verified installed female standing pose missing")
    test,=[sk.GetClip(i) for i in range(sk.GetClipCount()) if row(sk.GetClip(i))==before[1]]
    G.SetTime(T(lo));S.SelectObject(a);sk.DeleteClip(test)
    if rows()!=[before[0]]:raise RuntimeError("Protected motion topology changed")
    status=R.RFileIO.LoadFile(str(path))
    if status!=R.RStatus.Success:raise RuntimeError("Native standing pose import failed")
    new=sk.GetClipByTime(T(lo))
    if sk.GetClipCount()!=2 or not new or row(new)[0]!=lo or rows()[0]!=before[0]:
        raise RuntimeError("Native standing pose did not localize to current shot")
    new.SetLength(T(hi-lo+1))
    if row(new)[:2]!=(lo,hi-lo+1):raise RuntimeError("Native standing pose length differs")
    a.Update();G.ForceViewportUpdate()
    return {"status":"native_standing_pose_ready","actor":a.GetName(),"object_id":str(a.GetID()),"before":before,"after":rows(),"qa_pass":False}


def _align_repaired_pose_bones(root,spec,R,window,q):
    target=_exact_part(root,spec,R,window)
    if len(spec["shots"])!=1 or not spec.get("_workspace_segment") or set(q)!={"actor","archive","actor_id","archive_id"}:
        raise ValueError("Exact isolated alignment required")
    sh=spec["shots"][0];lo,hi=sh["frames"]
    if sh["id"]!=spec.get("_location_shot"):raise ValueError("Exact card required")
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    ob={a.GetName():a for a in S.GetAvatars()};a,old=ob[q["actor"]],ob[q["archive"]]
    if (str(a.GetID()),str(old.GetID()))!=(q["actor_id"],q["archive_id"]) or old.IsVisible(T(lo)) or G.IsPlaying():
        raise RuntimeError("Exact visible and hidden actor states required")
    an={n.GetName():n for n in a.GetSkeletonComponent().GetSkinBones()}
    on={n.GetName():n for n in old.GetSkeletonComponent().GetSkinBones()}
    ctl=a.GetControl("Transform")
    f=lo+12
    def settle(x):
        G.SetTime(T(x));a.Update();old.Update();G.ForceViewportUpdate()
    def p(nodes,key):return xyz(nodes["CC_Base_"+key].WorldTransform().T())
    def angle(nodes):
        l,r=p(nodes,"L_Upperarm"),p(nodes,"R_Upperarm")
        return math.atan2(l[1]-r[1],l[0]-r[0])
    def matrixpos(frame,v):
        ctl.SetValue(T(frame),v)
    settle(f)
    base={}
    for k in (0,lo,hi):
        t=R.RTransform();ctl.GetValue(T(k),t);base[k]=t
    targetp=p(on,"Hip"); yaw=math.atan2(math.sin(angle(on)-angle(an)),math.cos(angle(on)-angle(an)))
    rotation=R.RQuaternion();rotation.FromAxisAngle(R.RVector3(0.,0.,1.),yaw)
    vals={}
    for k,t in base.items():
        v=R.RTransform();v.From(t.Matrix());v.R().x,v.R().y,v.R().z,v.R().w=xyzquat=tuple(getattr(rotation.Multiply(t.R()),z) for z in "xyzw"); vals[k]=v
    def put():
        for k,v in vals.items():matrixpos(k,v)
        settle(f+1);settle(f)
    def rollback():
        for k,v in base.items():matrixpos(k,v)
        settle(lo)
    try:
        put()
        delta=[x-y for x,y in zip(targetp,p(an,"Hip"))]
        if math.sqrt(sum(x*x for x in delta))>650:raise RuntimeError("Excessive skeleton alignment")
        for v in vals.values():v.T().x+=delta[0];v.T().y+=delta[1];v.T().z+=delta[2]
        put()
        hips=math.dist(targetp,p(an,"Hip")); mis=abs(math.sin(angle(on)-angle(an)))
        if hips>3 or mis>.08 or math.cos(angle(on)-angle(an))<.98:
            raise RuntimeError("After alignment hip %.2f cm, shoulder mismatch %.4f, yaw %.3f"%(hips,mis,yaw))
        residuals=[]
        for k in (lo,f,(hi+lo)//2,hi):
            settle(k)
            residuals.append([k,round(math.dist(p(an,"Head"),p(on,"Head")),3),[round(math.dist(p(an,s+"_Hand"),p(on,s+"_Hand")),3) for s in "LR"]])
        settle(lo)
        return {"status":"standing_bones_aligned","actor":a.GetName(),"skeleton_samples":residuals,"qa_pass":False}
    except Exception:
        rollback();raise


def _copy_actor_for_location(root,spec,R,window,plan):
    """2026-12-18 ครู: an actor that shows up at another location is a second copy (ยายน้อย_02), never the first one moved across the cut.
    Loads the cast avatar file once more, names it, places it, and swaps visibility at the cut. Nothing is deleted."""
    target=_exact_part(root,spec,R,window)
    if set(plan)-{"source","name","shot","until_shot"} or not {"source","name","shot"}<=set(plan):raise ValueError("actor_copy needs source, name, shot[, until_shot]")
    src_name,name=plan["source"],plan["name"]
    if not re.fullmatch(re.escape(src_name)+r"_0[2-9]",name):raise ValueError("Copy name must be source + _02.._09")
    shots={x["id"]:x for x in spec["shots"]}
    first=shots[plan["shot"]];lo=int(first["frames"][0]);hi=int(shots[plan.get("until_shot",plan["shot"])]["frames"][1])
    if hi<lo:raise ValueError("until_shot before shot")
    stage=spec.get("native_stage") or {}
    place=(stage.get("shot_placements",{}).get(plan["shot"]) or stage.get("location_placements",{}).get(first.get("scene")) or {}).get(src_name)
    if not place:raise ValueError("No planned placement for source in that shot's location")
    paths=json.loads((root/"paths.local.json").read_text(encoding="utf-8-sig"))
    raw=(spec.get("cast_delivery_sources") or {}).get(src_name) or (spec.get("cast",{}).get(src_name) or {}).get("avatar")
    if not isinstance(raw,str) or not raw.startswith("{DRIVE}/"):raise ValueError("Source avatar file unknown")
    path=Path(paths["DRIVE"])/raw[len("{DRIVE}/"):]
    if not path.is_file():raise RuntimeError("Source avatar file missing: "+str(path))
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    if G.IsPlaying():raise RuntimeError("Stop playback first")
    last=int(spec["shots"][-1]["frames"][1])
    avatars=lambda:list(S.GetAvatars())
    src=[a for a in avatars() if a.GetName()==src_name]
    if len(src)!=1:raise RuntimeError("Exactly one source actor required")
    src=src[0]
    have=[a for a in avatars() if a.GetName()==name]
    if len(have)>1:raise RuntimeError("Copy name not unique")
    loaded=False
    if have:copy=have[0]
    else:
        before={str(a.GetID()) for a in avatars()}
        S.ClearSelectObjects()
        R.RFileIO.LoadFile(str(path))
        new=[a for a in avatars() if str(a.GetID()) not in before]
        if len(new)!=1:raise RuntimeError("Avatar copy import did not add exactly one actor; inspect before retry")
        copy=new[0];copy.SetName(name);loaded=True
        if copy.GetName()!=name:raise RuntimeError("Copy rename readback differs")
    ctl=copy.GetControl("Transform")
    val=R.RTransform();ctl.GetValue(T(lo),val)
    x,y,z=place["position_cm"];val.T().x,val.T().y,val.T().z=x,y,z
    ang=math.radians(place["yaw_deg"])/2;val.R().x,val.R().y,val.R().z,val.R().w=0,0,math.sin(ang),math.cos(ang)
    for f in sorted({0,lo,hi}):ctl.SetValue(T(f),val)
    copy.SetVisible(T(0),False);copy.SetVisible(T(lo),True)
    if hi<last:copy.SetVisible(T(hi+1),False)
    src.SetVisible(T(lo),False)
    G.ForceViewportUpdate()
    chk=lambda a,f:bool(a.IsVisible(T(f)))
    vis={"copy":{str(f):chk(copy,f) for f in (0,max(0,lo-1),lo,hi,min(last,hi+1))},"source":{str(f):chk(src,f) for f in (max(0,lo-1),lo,hi)}}
    if vis["copy"][str(lo)] is not True or vis["source"][str(lo)] is not False or vis["copy"][str(max(0,lo-1))] is not False:
        raise RuntimeError("Visibility swap readback differs: "+json.dumps(vis))
    r=R.RTransform();ctl.GetValue(T((lo+hi)//2),r)
    return {"status":"actor_copied","project":str(target),"source":src_name,"copy":name,"object_id":str(copy.GetID()),
            "loaded":loaded,"frames":[lo,hi],"position_cm":[float(r.T().x),float(r.T().y),float(r.T().z)],
            "visibility":vis,"qa_pass":False,"verified":False}


def sync_actor_location_native(root,spec,R,window):
    """Place actors missing from a shot's planned location at shot start while preserving earlier shots and seated Z."""
    align=(spec.get("native_stage") or {}).get("align_repaired_pose_bones")
    if align is not None:return _align_repaired_pose_bones(root,spec,R,window,align)
    stand=(spec.get("native_stage") or {}).get("repair_native_standing_pose")
    if stand is not None:return _restore_native_standing_pose(root,spec,R,window,stand)
    arms=(spec.get("native_stage") or {}).get("match_archived_rest_arms")
    if arms is not None:return _match_archived_rest_arms(root,spec,R,window,arms)
    copy_plan=(spec.get("native_stage") or {}).get("actor_copy")
    if copy_plan is not None:return _copy_actor_for_location(root,spec,R,window,copy_plan)
    variant=(spec.get("native_stage") or {}).get("visible_wardrobe_variant")
    if variant is not None:return _stage_imported_wardrobe_variant(root,spec,R,window,variant)
    target=_exact_part(root,spec,R,window)
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    shot_id=spec.get("_location_shot")
    matches=[x for x in spec["shots"] if x["id"]==shot_id]
    if len(matches)!=1:raise ValueError("Exact storyboard shot required")
    sh=matches[0];scene_name=sh.get("scene")
    stage=spec.get("native_stage") or {}
    scoped=stage.get("shot_placements",{}).get(shot_id)
    cast_places=scoped or stage.get("location_placements",{}).get(scene_name)
    if scoped:
        if set(scoped)!={x["actor"] for x in sh["acting"]}:raise ValueError("Placement cast must match card")
        for place in scoped.values():
            p=place["position_cm"]
            if len(p)!=3 or any(not math.isfinite(v) or abs(v)>100000 for v in p) or not -180<=place["yaw_deg"]<=180:raise ValueError("Invalid shot placement")
    if not isinstance(cast_places,dict) or not cast_places:
        raise ValueError("Planned location placements unavailable for scene")
    frame=int(sh["frames"][0])
    if stage.get("isolated_placement_before_motion"):
        if not spec.get("_workspace_segment") or len(spec["shots"])!=1 or not scoped:
            raise ValueError("Early placement requires an isolated scoped shot")
        frame=0
    actors={str(a.GetName()):a for a in S.GetAvatars()}
    updated=[];preserved=[]
    for name,place in cast_places.items():
        if name not in actors:raise RuntimeError("Missing planned actor: "+name)
        avatar=actors[name];ctl=avatar.GetControl("Transform")
        if ctl is None:raise RuntimeError("Avatar Transform unavailable: "+name)
        cur=R.RTransform();ctl.GetValue(T(frame),cur)
        pos=place["position_cm"];yaw=place["yaw_deg"]
        cur_xyz=[float(cur.T().x),float(cur.T().y),float(cur.T().z)]
        cc_transferred=bool(spec.get("_workspace_segment") and len(spec["shots"])==1 and stage.get("initial_native_cc_handoff")==name)
        if scoped and place.get("hold") is True:
            # keep the actor exactly where it is at shot start for the whole shot (no slide toward a later location key)
            end=int(sh["frames"][1])
            following=R.RTransform();ctl.GetValue(T(end+1),following);ctl.SetValue(T(end+1),following)
            ctl.SetValue(T(frame),cur);ctl.SetValue(T(end),cur)
            chk=R.RTransform();ctl.GetValue(T((frame+end)//2),chk)
            mid=[float(chk.T().x),float(chk.T().y),float(chk.T().z)]
            if math.dist(mid,cur_xyz)>.5:raise RuntimeError("Hold did not stay put: "+name)
            updated.append({"actor":name,"held_cm":cur_xyz,"frames":[frame,end],"mid_cm":mid,
                            "yaw_deg":round(math.degrees(2*math.atan2(float(cur.R().z),float(cur.R().w))),2)})
            continue
        if not cc_transferred and math.hypot(cur_xyz[0]-pos[0],cur_xyz[1]-pos[1])<=5.0 and (not scoped or abs(cur_xyz[2]-pos[2])<=2.0) and abs((math.degrees(2*math.atan2(float(cur.R().z),float(cur.R().w)))-yaw+180)%360-180)<=3.0:
            preserved.append({"actor":name,"position_cm":cur_xyz})
            continue
        end=int(sh["frames"][1])
        if scoped and end<spec["shots"][-1]["frames"][1]:
            following=R.RTransform();ctl.GetValue(T(end+1),following)
            ctl.SetValue(T(end+1),following)
        if frame>0:
            prev=R.RTransform();ctl.GetValue(T(frame-1),prev)
            ctl.SetValue(T(frame-1),prev)
        val=R.RTransform();ctl.GetValue(T(frame),val)
        val.T().x,val.T().y,val.T().z=pos[0],pos[1],pos[2]
        angle=math.radians(yaw)/2
        val.R().x,val.R().y,val.R().z,val.R().w=0,0,math.sin(angle),math.cos(angle)
        ctl.SetValue(T(frame),val)
        if scoped:
            ctl.SetValue(T(end),val)
        native=None
        if cc_transferred:
            # Fresh CC transfer can have a pending SDK transform until the keyed
            # frame is selected. Read both the root control and evaluated mesh.
            saved=G.GetTime()
            G.SetTime(T(frame));avatar.Update();G.ForceViewportUpdate()
            lo,mid,hi=R.RVector3(),R.RVector3(),R.RVector3()
            avatar.GetBounds(hi,mid,lo)
            hd=next((x for x in avatar.GetSkeletonComponent().GetSkinBones() if x.GetName()=="CC_Base_Head"),None)
            native={"world":xyz(avatar.WorldTransform().T()),"bounds":[xyz(lo),xyz(hi)],"head":xyz(hd.WorldTransform().T()) if hd else None,"transform_api":[n for n in dir(avatar) if any(k in n for k in ("Transform","Link","Constrain","Translate","Update"))],"sdk_visemes":[[v.GetClip(i).GetClipLength().ToFloat(),v.GetClip(i).ClipTimeToSceneTime(R.RTime.FromValue(0)).ToFloat()] for v in [avatar.GetVisemeComponent()] for i in range(v.GetClipCount())]}
            G.SetTime(saved)
        verify=R.RTransform();ctl.GetValue(T(frame),verify)
        readback=[float(verify.T().x),float(verify.T().y),float(verify.T().z)]
        if any(abs(u-v)>.1 for u,v in zip(readback,pos)):
            raise RuntimeError("Avatar transform readback differs: "+name)
        updated.append({"actor":name,"before_cm":cur_xyz,"position_cm":readback,"yaw_deg":yaw,**({"evaluated":native} if native else {})})
    G.ForceViewportUpdate()
    return {"status":"actor_location_synced","project":str(target),"shot":shot_id,"scene":scene_name,
            "frame":frame,"updated":updated,"preserved":preserved,"qa_pass":False,"verified":False}


def static_prop_spec(root,spec):
    """Validate one explicit same-story static prop and its storyboard scope."""
    plan=spec.get("native_static_prop")
    keys={"asset","sha256","name","location","shot","center_xy_cm","bottom_cm","dimensions_cm","seated_actor","actor_expected_cm"}
    if not isinstance(plan,dict) or not keys<=set(plan)<=keys|{"existing_object_id","preserve_actor_root","independent_set","hide_prior"}:
        raise ValueError("Explicit static prop placement plan required")
    if "independent_set" in plan and (plan["independent_set"] is not True or
            plan.get("preserve_actor_root") is not True or "existing_object_id" in plan):
        raise ValueError("Independent scenery requires a new prop and immutable actor root")
    if "hide_prior" in plan and (plan.get("independent_set") is not True or not isinstance(plan["hide_prior"],str)
            or not plan["hide_prior"].startswith("T") or plan["hide_prior"]==plan.get("name")):
        raise ValueError("hide_prior supersedes one named earlier scenery prop of an independent set")
    if "preserve_actor_root" in plan and type(plan["preserve_actor_root"]) is not bool:
        raise ValueError("preserve_actor_root must be boolean")
    if "existing_object_id" in plan and not re.fullmatch(r"[0-9]+",str(plan["existing_object_id"])):
        raise ValueError("Exact existing prop identity required")
    shots=[q for q in spec["shots"] if q["id"]==plan["shot"]]
    if len(shots)!=1 or spec.get("_static_prop_shot")!=plan["shot"] or shots[0]["scene"]!=plan["location"]:
        raise ValueError("Exact storyboard location and shot required")
    if not any(q["actor"]==plan["seated_actor"] for q in shots[0]["acting"]):
        raise ValueError("Seat actor must be visible in the declared shot")
    folder=(root/"deliverables"/spec["story"]).resolve()
    path=(root/plan["asset"]).resolve()
    if folder not in path.parents or path.suffix.lower()!=".fbx" or not path.is_file():
        raise ValueError("Existing same-story FBX prop required")
    if hashlib.sha256(path.read_bytes()).hexdigest()!=plan["sha256"]:
        raise ValueError("Static prop asset hash differs")
    if not isinstance(plan["name"],str) or not plan["name"].startswith("T") or len(plan["name"])>100:
        raise ValueError("Explicit unique prop name required")
    for val,n in ((plan["center_xy_cm"],2),(plan["dimensions_cm"],3),(plan["actor_expected_cm"],3)):
        if not isinstance(val,list) or len(val)!=n or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100000 for x in val):
            raise ValueError("Invalid static prop dimensions or position")
    if not all(10<=x<=1000 for x in plan["dimensions_cm"]) or type(plan["bottom_cm"]) not in (int,float) or not math.isfinite(plan["bottom_cm"]):
        raise ValueError("Invalid platform size or bottom")
    if any(abs(x-y)>d/2-10 for x,y,d in zip(plan["actor_expected_cm"][:2],plan["center_xy_cm"],plan["dimensions_cm"][:2])):
        raise ValueError("Seat actor is outside the platform footprint")
    if abs(plan["actor_expected_cm"][2]-plan["bottom_cm"])>.2:
        raise ValueError("Initial seated actor is not at platform ground")
    return plan,path,shots[0]



def prepare_existing_static_prop_pbr(root, spec, R, target):
    """Stage only texture slots on an existing exact planned static prop; never overwrite a map."""
    import hashlib
    packet = spec["native_existing_static_prop_pbr"]
    plan=spec.get("native_static_prop") or {}
    shot=spec.get("_static_prop_shot")
    matches=[q for q in spec.get("shots",[]) if q["id"]==shot]
    if (set(packet)!={"name","object_id","mesh","materials","maps","dry_run"} or
        type(packet["dry_run"]) is not bool or spec.get("_workspace_segment") or
        plan.get("name")!=packet["name"] or plan.get("shot")!=shot or len(matches)!=1 or
        matches[0].get("scene")!=plan.get("location") or not plan.get("preserve_actor_root")):
        raise ValueError("Exact canonical existing static prop preparation only")
    objects=[a for a in R.RScene.GetProps() if a.GetName()==packet["name"] and str(a.GetID())==packet["object_id"]]
    if len(objects)!=1: raise ValueError("Existing prop name and live ID do not match")
    prop=objects[0]; mc=prop.GetMaterialComponent(); mesh=packet["mesh"]
    mats=packet["materials"]
    if (mc is None or list(prop.GetMeshNames()).count(mesh)!=1 or type(mats) is not list or not 1<=len(mats)<=8 or
        any(type(m) is not str or not m for m in mats) or len(set(mats))!=len(mats) or
        not set(mats)<=set(mc.GetMaterialNames(mesh))):
        raise ValueError("Existing prop, mesh, or material names differ")
    if not all(callable(getattr(mc,k,None)) for k in ("HasImage","LoadImageToTexture","RemoveMaterialTexture")):
        raise RuntimeError("Required native material inspection/apply/rollback methods unavailable")
    if callable(getattr(mc,"IsUnique",None)):
        if not all(mc.IsUnique(mesh,m) for m in mats):
            raise RuntimeError("Material may be shared; existing materials were not changed")
    else:
        for obj in list(R.RScene.GetProps())+list(R.RScene.GetAvatars()):
            if not callable(getattr(obj,"GetMaterialComponent",None)) or not callable(getattr(obj,"GetMeshNames",None)): continue
            other=obj.GetMaterialComponent()
            if other is None: continue
            for mn in obj.GetMeshNames():
                if str(obj.GetID())==packet["object_id"] and mn==mesh:continue
                if set(mats)&set(other.GetMaterialNames(mn)):
                    raise RuntimeError("Same material name exists outside the exact prop mesh; no changes applied")
    # Resolve every input before applying any map. Missing enums and already assigned
    # channels are a blocker, not a reason to overwrite user work.
    allowed={"Diffuse","Normal","Roughness"}
    maps=packet["maps"]
    if type(maps) is not dict or "Diffuse" not in maps or not set(maps)<=allowed:
        raise ValueError("Explicit Diffuse, optional Normal/Roughness only")
    base=(root/"deliverables"/spec["story"]).resolve(); jobs=[]
    for kind,entry in maps.items():
        if set(entry)!={"asset","sha256"}: raise ValueError("Expected exact texture path and hash")
        p=(root/entry["asset"]).resolve()
        if base not in p.parents or p.suffix.lower() not in (".jpg",".png") or not p.is_file():
            raise ValueError("Only local same-story PNG/JPG maps may be used")
        if not 1000<=p.stat().st_size<=20_000_000 or hashlib.sha256(p.read_bytes()).hexdigest()!=entry["sha256"]:
            raise ValueError("Texture bytes or hash differ")
        enum=getattr(R,"EMaterialTextureChannel_"+kind,None)
        if enum is None: raise RuntimeError("iClone does not expose "+kind+" through its texture API")
        for mat in mats:
            if mc.HasImage(mesh,mat,enum):
                raise RuntimeError("Preserving existing texture: "+mat+" / "+kind)
            jobs.append((mat,kind,enum,p,entry["sha256"]))
    rows=[{"material":m,"map":k,"sha256":h} for m,k,e,p,h in jobs]
    result={"status":"static_prop_pbr_preflight","project":str(target),"object_id":packet["object_id"],
            "name":packet["name"],"mesh":mesh,"maps":rows,"qa_pass":False,"verified":False,"scene_changed":False}
    if packet["dry_run"]: return result
    attempted=[]
    try:
        for mat,kind,enum,p,h in jobs:
            attempted.append((mat,enum))
            status=mc.LoadImageToTexture(mesh,mat,enum,str(p))
            if not mc.HasImage(mesh,mat,enum):
                raise RuntimeError("Native map load failed: "+mat+" / "+kind+" / "+str(status))
        prop.Update();R.RGlobal.ForceViewportUpdate()
    except Exception:
        failures=[]
        for mat,enum in reversed(attempted):
            try:
                if mc.HasImage(mesh,mat,enum):mc.RemoveMaterialTexture(mesh,mat,enum)
                if mc.HasImage(mesh,mat,enum):failures.append(mat)
            except Exception:failures.append(mat)
        prop.Update();R.RGlobal.ForceViewportUpdate()
        if failures:raise RuntimeError("Texture rollback incomplete; inspect current scene before retry: "+str(failures))
        raise
    result.update(status="static_prop_pbr_applied",scene_changed=True)
    return result



def _shot_visibility(spec,R,target):
    """Show/hide exactly named actors or props for one shot, or for the whole part. Visibility keys only;
    nothing is deleted. With "list_near_cm":[x,y,z,r] it only lists objects near a point (no change)."""
    q=spec["native_shot_visibility"]
    if not isinstance(q,dict) or not set(q)<={"shot","hide","list_near_cm","select","accessories_of","show_accessory","accessory_visible","import_prop"} or "shot" not in q:raise ValueError("Exact visibility plan required")
    sh=[x for x in spec["shots"] if x["id"]==q["shot"]]
    if len(sh)!=1 or spec.get("_static_prop_shot")!=q["shot"]:raise ValueError("Exact storyboard shot required")
    lo,hi=sh[0]["frames"];last=spec["shots"][-1]["frames"][1]
    G,S=R.RGlobal,R.RScene;T=G.GetFps().IndexedFrameTime
    objs=[("avatar",o) for o in S.GetAvatars()]+[("prop",o) for o in S.GetProps()]
    def box(o):
        a,b,c=R.RVector3(),R.RVector3(),R.RVector3();o.GetBounds(a,b,c);return [float(c.x),float(c.y),float(c.z)],[float(a.x),float(a.y),float(a.z)]
    if "list_near_cm" in q:
        x,y,z,r=q["list_near_cm"];rows=[]
        for k,o in objs:
            l,h=box(o);cx,cy,cz=[(u+v)/2 for u,v in zip(l,h)]
            if math.dist([cx,cy,cz],[x,y,z])<=r:
                rows.append({"kind":k,"name":o.GetName(),"object_id":str(o.GetID()),"center_cm":[round(cx),round(cy),round(cz)],"size_cm":[round(v-u) for u,v in zip(l,h)],"visible_at_shot":bool(o.IsVisible(T(lo)))})
        return {"status":"visibility_listed","project":str(target),"shot":q["shot"],"objects":sorted(rows,key=lambda r:r["name"]),"qa_pass":False}
    if "import_prop" in q:
        # plain prop import (like File > Import), placed at the actor's right hand mid-shot, visible, selected; no animation keys
        ip=q["import_prop"]
        if set(ip)!={"asset","name","near_actor"}:raise ValueError("import_prop needs asset, name, near_actor")
        path=(Path(__file__).resolve().parents[2]/ip["asset"]).resolve()
        if not path.is_file() or path.suffix.lower()!=".fbx":raise ValueError("FBX asset required")
        from PySide2 import QtWidgets
        app=QtWidgets.QApplication.instance()
        av=[o for k,o in objs if k=="avatar" and o.GetName()==ip["near_actor"]]
        if len(av)!=1:raise RuntimeError("Exactly one actor required")
        mid=(lo+hi)//2;G.SetTime(T(mid));av[0].Update();app.processEvents();G.ForceViewportUpdate()
        hw=[b for b in av[0].GetSkeletonComponent().GetSkinBones() if b.GetName()=="CC_Base_R_Hand"][0].WorldTransform()
        hv=hw.T();hxyz=[float(hv.x),float(hv.y),float(hv.z)]
        class _H:pass
        hand=_H();hand.x,hand.y,hand.z=hxyz
        have=[o for o in S.GetProps() if o.GetName()==ip["name"]]
        if len(have)>1:raise RuntimeError("Name not unique: "+ip["name"])
        if have:pr=have[0]
        else:
            ids={str(o.GetID()) for o in S.GetProps()};S.ClearSelectObjects()
            st=R.RFileIO.LoadFbxFile(str(path),R.EImportFbxOption_Prop,"","",True)
            new=[o for o in S.GetProps() if str(o.GetID()) not in ids]
            if len(new)!=1:raise RuntimeError("Import identity unconfirmed: "+str(st))
            pr=new[0];pr.SetName(ip["name"])
        if abs(float(hand.x))+abs(float(hand.y))+abs(float(hand.z))<1:raise RuntimeError("Hand position not read")
        ctl=pr.GetControl("Transform");tr=R.RTransform();ctl.GetValue(T(0),tr)
        tr.T().x,tr.T().y,tr.T().z=float(hand.x),float(hand.y),float(hand.z);ctl.SetValue(T(0),tr)
        pr.SetVisible(T(0),True);S.ClearSelectObjects();S.SelectObject(pr);G.ForceViewportUpdate()
        l,h=box(pr)
        return {"status":"prop_imported","project":str(target),"name":pr.GetName(),"object_id":str(pr.GetID()),"frame":mid,
                "hand_cm":[round(float(hand.x)),round(float(hand.y)),round(float(hand.z))],"center_cm":[round((u+v)/2) for u,v in zip(l,h)],
                "size_cm":[round(v-u) for u,v in zip(l,h)],"visible":{str(f):bool(pr.IsVisible(T(f))) for f in (0,lo,mid,hi,last)},
                "selected":[o.GetName() for o in S.GetSelectedObjects()],"qa_pass":False}
    if "accessories_of" in q:
        # read-only: what is attached to one actor (accessories and linked children) and where it is mid-shot
        av=[o for k,o in objs if k=="avatar" and o.GetName()==q["accessories_of"]]
        if len(av)!=1:raise RuntimeError("Exactly one actor required")
        G.SetTime(T((lo+hi)//2));av[0].Update();rows=[]
        for o in list(av[0].GetAccessories() if hasattr(av[0],"GetAccessories") else [])+list(av[0].GetChildren() if hasattr(av[0],"GetChildren") else []):
            try:l,h=box(o)
            except Exception:l=h=[0,0,0]
            rows.append({"name":o.GetName(),"object_id":str(o.GetID()),"type":type(o).__name__,"center_cm":[round((u+v)/2) for u,v in zip(l,h)],"size_cm":[round(v-u) for u,v in zip(l,h)],"visible":bool(o.IsVisible(T((lo+hi)//2))) if hasattr(o,"IsVisible") else None})
        if q.get("show_accessory"):
            acc=[o for o in av[0].GetAccessories() if o.GetName()==q["show_accessory"]]
            if len(acc)!=1:raise RuntimeError("Exactly one accessory with that name required")
            a=acc[0];a.SetVisible(T(lo),q.get("accessory_visible",True) is not False)
            if hi<last:a.SetVisible(T(hi+1),False)
            S.ClearSelectObjects();S.SelectObject(a);G.ForceViewportUpdate()
            al,ah=box(a)
            return {"status":"accessory_shown","project":str(target),"actor":q["accessories_of"],"accessory":a.GetName(),"object_id":str(a.GetID()),
                    "visible":{str(f):bool(a.IsVisible(T(f))) for f in (lo,(lo+hi)//2,hi,min(last,hi+1))},
                    "center_cm":[round((u+v)/2) for u,v in zip(al,ah)],"selected":[o.GetName() for o in S.GetSelectedObjects()],"frame":(lo+hi)//2,"qa_pass":False}
        l,h=box(av[0])
        return {"status":"accessories_listed","project":str(target),"actor":q["accessories_of"],"frame":(lo+hi)//2,"actor_box":[l,h],"attached":rows,"qa_pass":False}
    if "select" in q:
        # select one named object and park the timeline mid-shot so ครู can open it (selection only, no edit)
        found=[o for k,o in objs if o.GetName()==q["select"]]
        if len(found)!=1:raise RuntimeError("Exactly one object named "+str(q["select"])+" required, found "+str(len(found)))
        G.SetTime(T((lo+hi)//2));S.ClearSelectObjects();S.SelectObject(found[0]);G.ForceViewportUpdate()
        return {"status":"object_selected","project":str(target),"shot":q["shot"],"name":found[0].GetName(),"object_id":str(found[0].GetID()),
                "frame":(lo+hi)//2,"selected":[o.GetName() for o in S.GetSelectedObjects()],"qa_pass":False}
    hide=q.get("hide")
    if not isinstance(hide,list) or not 1<=len(hide)<=12:raise ValueError("Explicit hide list required")
    done=[]
    for item in hide:
        if not isinstance(item,dict) or set(item)!={"name","scope"} or item["scope"] not in ("shot","part"):raise ValueError("Each hide needs name and scope shot|part")
        found=[o for k,o in objs if o.GetName()==item["name"]]
        if len(found)!=1:raise RuntimeError("Exactly one object named "+str(item["name"])+" required, found "+str(len(found)))
        o=found[0]
        if item["scope"]=="part":
            o.SetVisible(T(0),False);check=[0,lo,hi,last]
            ok=not any(o.IsVisible(T(f)) for f in check)
        else:
            after=hi+1<=last and o.IsVisible(T(hi+1))
            o.SetVisible(T(lo),False)
            if hi+1<=last:o.SetVisible(T(hi+1),True if after else bool(o.IsVisible(T(hi+1))))
            ok=not o.IsVisible(T(lo)) and not o.IsVisible(T(hi)) and (hi+1>last or o.IsVisible(T(hi+1))==after)
        o.Update()
        if not ok:raise RuntimeError("Visibility readback failed for "+item["name"])
        done.append({"name":item["name"],"object_id":str(o.GetID()),"scope":item["scope"],"frames":[0,last] if item["scope"]=="part" else [lo,hi]})
    G.ForceViewportUpdate()
    return {"status":"visibility_set","project":str(target),"shot":q["shot"],"hidden":done,"qa_pass":False,"verified":False}


def _shot_hand_prop(root,spec,R,target):
    """One same-story FBX held in one hand for one storyboard shot of the open part.
    The prop is posed once at the anchor frame (grip on the palm, spout along the actor's facing,
    tilted to pour), then baked as world keys that follow the hand bone; visible only inside the shot."""
    q=spec["native_hand_prop"]
    keys={"shot","asset","sha256","name","actor","bone","length_cm","anchor","grip_offset_cm","yaw_offset_deg","tilt_deg","step"}
    if not isinstance(q,dict) or set(q)!=keys:raise ValueError("Exact hand-prop plan required")
    sh=[x for x in spec["shots"] if x["id"]==q["shot"]]
    if len(sh)!=1 or spec.get("_static_prop_shot")!=q["shot"]:raise ValueError("Exact storyboard shot required")
    lo,hi=sh[0]["frames"]
    if q["actor"] not in {a["actor"] for a in sh[0]["acting"]}:raise ValueError("Hand-prop actor must act in the shot")
    if q["bone"] not in ("CC_Base_L_Hand","CC_Base_R_Hand"):raise ValueError("Hand bone required")
    if not isinstance(q["name"],str) or not q["name"].startswith(q["shot"]+"_"):raise ValueError("Prop name must start with the shot id")
    if type(q["anchor"]) is not int or not lo<=q["anchor"]<=hi or type(q["step"]) is not int or not 1<=q["step"]<=6:
        raise ValueError("Bounded anchor and key step required")
    nums=[q["length_cm"],q["yaw_offset_deg"],q["tilt_deg"],*q["grip_offset_cm"]]
    if len(q["grip_offset_cm"])!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in nums):raise ValueError("Invalid numbers")
    if not 5<=q["length_cm"]<=150 or max(abs(x) for x in q["grip_offset_cm"])>30 or abs(q["tilt_deg"])>90 or abs(q["yaw_offset_deg"])>180:
        raise ValueError("Out-of-bounds hand prop")
    folder=(root/"deliverables"/spec["story"]).resolve();path=(root/q["asset"]).resolve()
    if folder not in path.parents or path.suffix.lower()!=".fbx" or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=q["sha256"]:
        raise ValueError("Same-story FBX with exact hash required")
    from PySide2 import QtWidgets
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime;old=G.GetTime();app=QtWidgets.QApplication.instance()
    actor,=[a for a in S.GetAvatars() if a.GetName()==q["actor"]]
    bones={b.GetName():b for b in actor.GetSkeletonComponent().GetSkinBones()}
    hand=bones[q["bone"]];side=q["bone"][8]
    mids=[bones[n] for n in ("CC_Base_%s_Mid1"%side,"CC_Base_%s_Index1"%side,"CC_Base_%s_Ring1"%side) if n in bones]
    if len(mids)!=3:raise RuntimeError("Palm landmarks unavailable")
    def seek(f):G.SetTime(T(f));actor.Update();app.processEvents();G.ForceViewportUpdate()
    def size(o):
        a,b,c=R.RVector3(),R.RVector3(),R.RVector3();o.GetBounds(a,b,c);return [float(a.x-c.x),float(a.y-c.y),float(a.z-c.z)]
    props=[p for p in S.GetProps() if p.GetName()==q["name"]]
    if len(props)>1:raise RuntimeError("Duplicate hand prop")
    reused=bool(props)
    try:
        seek(q["anchor"])
        if props:prop=props[0]
        else:
            ids={str(p.GetID()) for p in S.GetProps()};S.ClearSelectObjects()
            status=R.RFileIO.LoadFbxFile(str(path),R.EImportFbxOption_Prop,"","",True);app.processEvents()
            new=[p for p in S.GetProps() if str(p.GetID()) not in ids]
            if len(new)!=1:raise RuntimeError("Hand prop import identity unconfirmed: "+str(status))
            prop=new[0];prop.SetName(q["name"])
        ctrl=prop.GetControl("Transform")
        if ctrl is None or prop.GetLinkedObject(T(lo)) is not None:raise RuntimeError("Hand prop must be unlinked with a Transform")
        # pose at the anchor: identity rotation first to read the model's own length
        tr=R.RTransform();ctrl.GetValue(T(q["anchor"]),tr)
        tr.R().x,tr.R().y,tr.R().z,tr.R().w=0.,0.,0.,1.
        ctrl.SetValue(T(q["anchor"]),tr);prop.Update();G.ForceViewportUpdate()
        base=float(tr.S().x);ratio=q["length_cm"]/max(size(prop))
        if not .005<ratio*base<150:raise RuntimeError("Unsupported hand prop scale")
        for ax in "xyz":setattr(tr.S(),ax,base*ratio)
        ar=actor.WorldTransform().R();yaw=2*math.atan2(float(ar.z),float(ar.w))+math.radians(q["yaw_offset_deg"])
        tilt=math.radians(q["tilt_deg"])
        qz=(0.,0.,math.sin(yaw/2),math.cos(yaw/2));qx=(math.sin(tilt/2),0.,0.,math.cos(tilt/2))
        x1,y1,z1,w1=qz;x2,y2,z2,w2=qx
        tr.R().x=w1*x2+x1*w2+y1*z2-z1*y2;tr.R().y=w1*y2-x1*z2+y1*w2+z1*x2;tr.R().z=w1*z2+x1*y2-y1*x2+z1*w2;tr.R().w=w1*w2-x1*x2-y1*y2-z1*z2
        palm=[sum(float(getattr(b.WorldTransform().T(),a)) for b in [hand,*mids])/4 for a in "xyz"]
        tr.T().x,tr.T().y,tr.T().z=[p+o for p,o in zip(palm,q["grip_offset_cm"])]
        ctrl.SetValue(T(q["anchor"]),tr);prop.Update();G.ForceViewportUpdate()
        relative=prop.WorldTransform().Matrix()*hand.WorldTransform().Matrix().Inverse()
        frames=sorted({*range(lo,hi+1,q["step"]),hi})
        for f in frames:
            seek(f);w=R.RTransform();w.From(relative*hand.WorldTransform().Matrix())
            ctrl.SetValue(T(f),w)
        prop.SetVisible(T(0),False);prop.SetVisible(T(lo),True);prop.SetVisible(T(hi+1),False);prop.Update()
        vis={f:bool(prop.IsVisible(T(f))) for f in (max(0,lo-1),lo,hi,hi+1)}
        if vis!={max(0,lo-1):False,lo:True,hi:True,hi+1:False}:raise RuntimeError("Hand prop visibility readback: "+str(vis))
        drift=[]
        for f in (lo,(lo+hi)//2,hi):
            seek(f);drift.append(round(math.dist([float(getattr(prop.WorldTransform().T(),a)) for a in "xyz"],[float(getattr(hand.WorldTransform().T(),a)) for a in "xyz"]),2))
        return {"status":"hand_prop_baked","project":str(target),"prop":q["name"],"object_id":str(prop.GetID()),"keys":len(frames),"frames":[lo,hi],
                "dimensions_cm":[round(x,1) for x in size(prop)],"prop_to_wrist_cm":drift,"reused_prop":reused,"visibility":vis,"qa_pass":False,"verified":False}
    finally:
        G.SetTime(old);G.ForceViewportUpdate()


def prepare_static_prop_native(root,spec,R,window):
    """Reuse the existing native FBX-prop path, with bounded staging and readback."""
    target=_exact_part(root,spec,R,window)
    if spec.get("native_existing_static_prop_pbr"):
        return prepare_existing_static_prop_pbr(root,spec,R,target)
    if spec.get("native_tabletop_set"):
        import importlib.util
        src=Path(__file__).with_name("native_tabletop_set.py")
        ls=importlib.util.spec_from_file_location("story_native_tabletop",src)
        mod=importlib.util.module_from_spec(ls);ls.loader.exec_module(mod)
        return mod.run(root,spec,R,window,target)
    if spec.get("native_held_pair_idle"):
        return _isolated_held_pair_idle(spec,R,target)
    if spec.get("native_prop_follow_hand"):
        return _isolated_prop_follow_hand(spec,R,target)
    if spec.get("native_prop_follow_axis"):
        return _isolated_prop_slide(spec,R,target)
    if spec.get("native_isolated_diffuse"):
        sh=spec.get("_static_prop_shot")
        plan=spec["native_isolated_diffuse"]
        fields={"shot","prop","asset","sha256"}
        explicit=set(plan)==fields|{"material"}
        exact_prop=plan.get("prop","")
        if set(plan) not in (fields, fields|{"material"}) or plan["shot"]!=sh or [x["id"] for x in spec["shots"]]!=[sh] or not spec.get("_workspace_segment") or not (exact_prop.startswith(sh+"_") or (explicit and exact_prop==sh)):
            raise ValueError("Exact isolated storyboard prop required for texturing")
        if explicit and (not isinstance(plan["material"],str) or not plan["material"].strip() or len(plan["material"])>96):
            raise ValueError("Exact imported material name required")
        image=(root/plan["asset"]).resolve()
        if (root/"deliverables"/spec["story"]).resolve() not in image.parents or image.suffix.lower() not in (".png",".jpg") or hashlib.sha256(image.read_bytes()).hexdigest()!=plan["sha256"]:
            raise ValueError("Same-story exact texture required")
        prop,=[p for p in R.RScene.GetProps() if p.GetName()==plan["prop"]]
        mc=prop.GetMaterialComponent()
        materials=[(mesh,mat) for mesh in prop.GetMeshNames() for mat in mc.GetMaterialNames(mesh)]
        rows=[(mesh,mat) for mesh,mat in materials if (mat==plan["material"] if explicit else mat=="Material_0" or mat.startswith("Material_0 ("))]
        if len(rows)!=1:raise RuntimeError("Exact isolated diffuse material not resolved: "+str(materials))
        mesh,mat=rows[0]
        status=mc.LoadImageToTexture(mesh,mat,R.EMaterialTextureChannel_Diffuse,str(image))
        R.RGlobal.ForceViewportUpdate()
        if not mc.HasImage(mesh,mat,R.EMaterialTextureChannel_Diffuse):
            raise RuntimeError("Diffuse texture readback failed: "+str(status))
        return {"status":"isolated_diffuse_applied","project":str(target),"name":plan["prop"],"mesh":mesh,"material":mat,"sha256":plan["sha256"],"qa_pass":False}
    if spec.get("native_shot_visibility"):
        return _shot_visibility(spec,R,target)
    if spec.get("native_hand_prop"):
        return _shot_hand_prop(root,spec,R,target)
    if spec.get("native_isolated_setpiece"):
        return _stage_isolated_setpiece(root,spec,R,target)
    plan,path,shot=static_prop_spec(root,spec)
    from PySide2 import QtCore as C, QtWidgets as W
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    actors=[a for a in S.GetAvatars() if a.GetName()==plan["seated_actor"]]
    if len(actors)!=1 or plan["seated_actor"] not in _planned_cast_assets(root,spec):
        raise RuntimeError("Exact planned seat actor required")
    actor=actors[0];ctrl=actor.GetControl("Transform")
    if ctrl is None:raise RuntimeError("Seat actor Transform unavailable")
    start=shot["frames"][0];last=spec["shots"][-1]["frames"][1]
    if start<0 or last<=start:raise ValueError("Invalid location scope")
    independent=plan.get("independent_set",False)
    if not independent and any(q["scene"]!=plan["location"] and any(a["actor"]==plan["seated_actor"] for a in q["acting"]) for q in spec["shots"] if q["frames"][0]>=start):
        raise ValueError("Platform actor cannot be raised across another location")
    old_time=G.GetTime()
    def seek(f):
        G.SetTime(T(f));actor.Update();G.ForceViewportUpdate()
        loop=C.QEventLoop();C.QTimer.singleShot(85,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
    def bounds(o):
        hi,mid,lo=R.RVector3(),R.RVector3(),R.RVector3()
        o.GetBounds(hi,mid,lo)
        return xyz(lo),xyz(hi)
    def read(control,f):
        tr=R.RTransform();control.GetValue(T(f),tr);return tr
    dims=plan["dimensions_cm"];center=plan["center_xy_cm"];bottom=plan["bottom_cm"];expected=plan["actor_expected_cm"]
    before={};raised=False
    try:
        anchor_frames={max(0,start-1),start,(start+last)//2,last}
        verify_frames=set(anchor_frames)
        if independent:
            end=shot["frames"][1]
            anchor_frames={start,(start+end)//2,end}
            verify_frames.update(anchor_frames)
            verify_frames.update(f for q in spec["shots"] for f in q["frames"])
        for f in sorted(verify_frames):
            seek(f);before[f]=xyz(actor.WorldTransform().T())
        existing={str(p.GetID()) for p in S.GetProps()}
        prior=None
        if plan.get("hide_prior"):
            # Supersede earlier scenery by visibility only; nothing is deleted.
            priors=[p for p in S.GetProps() if p.GetName()==plan["hide_prior"]]
            if len(priors)!=1:raise RuntimeError("Exactly one prior scenery prop required")
            prior=priors[0]
            if not prior.IsVisible(T(0)):raise RuntimeError("Prior scenery already hidden; inspect before replacing")
            plo,phi=bounds(prior)
            if math.dist([(plo[0]+phi[0])/2,(plo[1]+phi[1])/2],center)>300:
                raise RuntimeError("Prior scenery is not where the replacement goes")
        props=[p for p in S.GetProps() if p.GetName()==plan["name"]]
        resume=plan.get("existing_object_id")
        if resume:
            if len(props)!=1 or str(props[0].GetID())!=str(resume):
                raise RuntimeError("Exact already-imported platform identity differs")
            if any(math.dist(pos[:2],expected[:2])>.3 for pos in before.values()) or (start>0 and abs(before[start-1][2]-expected[2])>.3):
                raise RuntimeError("Seat actor horizontal or pre-cut staging differs")
            if any(not bottom-.5<=pos[2]<=bottom+2*dims[2]+.5 for f,pos in before.items() if f>=start):
                raise RuntimeError("Existing seat height outside bounded recovery")
            prop=props[0]
            seek(0)
        else:
            if any(math.dist(before[f],expected)>.3 for f in anchor_frames) and not (plan.get("independent_set") is True and plan.get("preserve_actor_root") is True
                    and all(abs(before[f][2]-expected[2])<=2 and math.dist(before[f][:2],center)<=min(dims[:2])/2 for f in anchor_frames)):
                # an independent set that keeps the actor root only needs the actor on its floor and inside its footprint
                raise RuntimeError("Seat actor staging differs; inspect before editing: "+json.dumps({str(f):[round(v,1) for v in before[f]] for f in sorted(anchor_frames)}))
            if props:raise RuntimeError("Named static prop already exists; inspect before retry")
            seek(0);S.ClearSelectObjects()
            status=R.RFileIO.LoadFbxFile(str(path),R.EImportFbxOption_Prop,"","",True)
            W.QApplication.instance().processEvents()
            new=[p for p in S.GetProps() if str(p.GetID()) not in existing]
            if len(new)!=1:raise RuntimeError("Static FBX import identity unconfirmed: "+str(status))
            prop=new[0];prop.SetName(plan["name"])
            pc=prop.GetControl("Transform")
            if pc is None or prop.GetName()!=plan["name"]:raise RuntimeError("Imported prop control or name differs")
            G.ForceViewportUpdate();lo,hi=bounds(prop);observed=[y-x for x,y in zip(lo,hi)]
            if min(observed)<=.001:raise RuntimeError("Imported prop bounds invalid")
            ratio=max(dims)/max(observed)
            if not .005<ratio<150 or max(abs(x*ratio-y) for x,y in zip(observed,dims))>max(dims)*.03:
                raise RuntimeError("Static FBX axes or dimensions differ: "+str(observed))
            tr=read(pc,0)
            for ax in "xyz":setattr(tr.S(),ax,float(getattr(tr.S(),ax))*ratio)
            pc.SetValue(T(0),tr);prop.Update();G.ForceViewportUpdate()
            lo,hi=bounds(prop);pos=xyz(tr.T())
            delta=[center[0]-(lo[0]+hi[0])/2,center[1]-(lo[1]+hi[1])/2,bottom-lo[2]]
            tr.T().x,tr.T().y,tr.T().z=[x+y for x,y in zip(pos,delta)]
            pc.SetValue(T(0),tr);prop.SetVisible(T(0),True);prop.Update();G.ForceViewportUpdate()
        lo,hi=bounds(prop)
        measured=[y-x for x,y in zip(lo,hi)]
        if max(abs(x-y) for x,y in zip(measured,dims))>max(dims)*.03 or abs(lo[2]-bottom)>.5 or math.dist([(lo[0]+hi[0])/2,(lo[1]+hi[1])/2],center)>.5:
            raise RuntimeError("Platform placement readback differs")
        if not existing<={str(p.GetID()) for p in S.GetProps()}:
            raise RuntimeError("Existing props missing after import")
        hidden={}
        if prior is not None:
            prior.SetVisible(T(0),False);prior.Update();G.ForceViewportUpdate()
            if any(prior.IsVisible(T(f)) or not prop.IsVisible(T(f)) for f in (0,start,last)):
                raise RuntimeError("Prior scenery visibility readback failed")
            hidden={"hidden_previous":{"name":prior.GetName(),"object_id":str(prior.GetID())}}
        if plan.get("preserve_actor_root"):
            # A chair supports an already posed actor. Its backrest top is not a seat height.
            hip=next((b for b in actor.GetSkeletonComponent().GetSkinBones() if b.GetName()=="CC_Base_Hip"),None)
            samples=[]
            for f,was in sorted(before.items()):
                seek(f)
                now=xyz(actor.WorldTransform().T())
                if math.dist(now,was)>.3:raise RuntimeError("Chair import changed actor placement")
                samples.append({"frame":f,"root_cm":now,"hip_cm":xyz(hip.WorldTransform().T()) if hip else None})
            return {"status":"static_prop_staged","project":str(target),"prop":plan["name"],"object_id":str(prop.GetID()),"asset_sha256":plan["sha256"],"bounds_cm":[lo,hi],"dimensions_cm":measured,"actor_root_preserved":True,"samples":samples,"reused_prop":bool(resume),"qa_pass":False,"verified":False,**hidden}
        # Read every affected native Transform key before writing. Seat height
        # is absolute, never an increment to a newly interpolated key.
        key_frames=({start-1} if start>0 else set())|{start,last}
        for i in range(ctrl.GetKeyCount()):
            tick=R.RTime();ctrl.GetKeyTimeAt(i,tick);f=fps.RoundFrameIndex(tick)
            if start<=f<=last:key_frames.add(f)
        values=[(f,read(ctrl,f)) for f in sorted(key_frames)]
        for f,value in values:
            if f>=start:value.T().z=hi[2]
            ctrl.SetValue(T(f),value)
        raised=True;after={}
        samples=sorted(set(before)|{round(start+i*(last-start)/8) for i in range(9)})
        for f in samples:
            seek(f);after[f]=xyz(actor.WorldTransform().T())
            want=[expected[0],expected[1],hi[2] if f>=start else expected[2]]
            if math.dist(after[f],want)>.5:raise RuntimeError("Actor elevation readback differs at "+str(f)+": "+str(after[f]))
        return {"status":"static_prop_staged","project":str(target),"prop":plan["name"],"object_id":str(prop.GetID()),"asset_sha256":plan["sha256"],"bounds_cm":[lo,hi],"dimensions_cm":measured,"seat_actor":plan["seated_actor"],"root_before":before,"root_after":after,"reused_prop":bool(resume),"height_keys":sorted(key_frames),"qa_pass":False,"verified":False}
    finally:
        G.SetTime(old_time);actor.Update();G.ForceViewportUpdate()


def _isolated_held_pair_idle(spec,R,target):
    """Give the already supported swaddled infant and cloth a tiny shared rise."""
    from PySide2 import QtWidgets
    q=spec["native_held_pair_idle"];sh,=spec["shots"];sid=spec.get("_static_prop_shot")
    if sid!=sh["id"] or not spec.get("_workspace_segment") or len(q)!=2 or len(set(q))!=2 or not all(n.startswith(sid+"_") for n in q):
        raise ValueError("Exact two-asset cradle required")
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime;old=G.GetTime()
    props=[next(p for p in S.GetProps() if p.GetName()==name) for name in q]
    ctrls=[p.GetControl("Transform") for p in props]
    if any(c is None or c.GetKeyCount()>1 for c in ctrls):raise RuntimeError("Do not replace previous cradle movement")
    lo,hi=sh["frames"];duration=hi-lo
    # Locked start/end in the shot with restrained cycles, no one-frame keys.
    schedule=[(lo,0)]+[(lo+round(duration*x),z) for x,z in ((.14,.36),(.28,.04),(.41,.44),(.54,.04),(.68,.4),(.81,.05),(.92,.19))]+[(hi,0)]
    anchors=[]
    for p,c in zip(props,ctrls):
        if not p.IsVisible(T(lo)) or not p.IsVisible(T(hi)):raise RuntimeError("Cradle props not visible in both shot endpoints")
        v=R.RTransform();c.GetValue(T(0),v);anchors.append(xyz(v.T()))
    observed=[]
    try:
        for f,dz in schedule:
            for c,a in zip(ctrls,anchors):
                v=R.RTransform();c.GetValue(T(0),v);v.T().x,v.T().y,v.T().z=a[0],a[1],a[2]+dz;c.SetValue(T(f),v)
        for f,dz in schedule:
            G.SetTime(T(f))
            for p in props:p.Update()
            G.ForceViewportUpdate();QtWidgets.QApplication.instance().processEvents()
            positions=[xyz(p.WorldTransform().T()) for p in props]
            if any(math.dist(z,[a[0],a[1],a[2]+dz])>.125 for z,a in zip(positions,anchors)):
                raise RuntimeError("Native shared rise readback failed")
            observed.append([f,round(dz,3),positions])
        return {"status":"held_pair_idle_staged","project":str(target),"objects":q,"observed":observed,"peak_rise_cm":.44,"independent_rig":False,"qa_pass":False}
    finally:G.SetTime(old);G.ForceViewportUpdate()


def _isolated_prop_follow_hand(spec,R,target):
    """Bake a constant wrist-relative prop transform on one approved shot."""
    q=spec["native_prop_follow_hand"]
    sid=spec["_static_prop_shot"]
    shots=spec["shots"]
    fields={"shot","prop","actor","bone","anchor","dry_run"}
    palm_mode=set(q)==fields|{"repair_mode"} and q.get("repair_mode")=="upright_palms"
    if (set(q)!=fields and not palm_mode) or len(shots)!=1 or sid!=q["shot"] or sid!=shots[0]["id"] or not spec.get("_workspace_segment"):
        raise ValueError("Exact isolated hand-follow shot required")
    sh=shots[0]; lo,hi=sh["frames"]; anchor=q["anchor"]
    if not (q["prop"]==sid or q["prop"].startswith(sid+"_")) or q["bone"] not in ("CC_Base_L_Hand","CC_Base_R_Hand") or q["actor"] not in {a["actor"] for a in sh["acting"] if a["visible"]}:
        raise ValueError("Exact planned prop, actor and hand required")
    if type(anchor) is not int or type(q["dry_run"]) is not bool or not lo<=anchor<=hi or not 24<=hi-lo<=1200:
        raise ValueError("Bounded hand-follow range required")
    G,S=R.RGlobal,R.RScene; fps=G.GetFps(); T=fps.IndexedFrameTime; old=G.GetTime()
    prop,=[p for p in S.GetProps() if p.GetName()==q["prop"]]
    actor,=[a for a in S.GetAvatars() if a.GetName()==q["actor"]]
    bone,=[b for b in actor.GetSkeletonComponent().GetSkinBones() if b.GetName()==q["bone"]]
    ctrl=prop.GetControl("Transform")
    if ctrl is None or prop.GetLinkedObject(T(lo)) is not None:
        raise RuntimeError("Existing prop link or transform requires inspection")
    existing=[]
    for i in range(ctrl.GetKeyCount()):
        t=R.RTime();ctrl.GetKeyTimeAt(i,t);existing.append(fps.RoundFrameIndex(t))
    def seek(f):
        G.SetTime(T(f));actor.Update();prop.Update();G.ForceViewportUpdate()
    def tr(m):
        v=R.RTransform();v.From(m);return v
    def angle(a,b):
        x,y=a.R(),b.R()
        dot=abs(x.x*y.x+x.y*y.y+x.z*y.z+x.w*y.w)
        return math.degrees(2*math.acos(max(0.,min(1.,dot))))
    # Even sampling never creates adjacent-frame keys, including at the shot edges.
    intervals=max(1,(hi-lo)//6)
    frames=[lo+round((hi-lo)*i/intervals) for i in range(intervals+1)]
    review=sorted({lo,hi,anchor,*(lo+round((hi-lo)*i/16) for i in range(17))})
    present=sorted(f for f in existing if lo<=f<=hi)
    outside=[f for f in existing if not lo<=f<=hi]
    if (palm_mode and present!=frames) or (not palm_mode and present) or len(outside)>3:
        raise RuntimeError("Preserve authored prop motion: "+str(existing))
    if palm_mode:
        names={f"CC_Base_{side}_{finger}1" for side in ("L","R") for finger in ("Index","Mid","Ring")}
        palms=[b for b in actor.GetSkeletonComponent().GetSkinBones() if b.GetName() in names]
        if len(palms)!=6:raise RuntimeError("Exact palm landmarks unavailable")
        def palms_mid():
            pts=[xyz(b.WorldTransform().T()) for b in palms]
            return [sum(v[i] for v in pts)/len(pts) for i in range(3)]
    try:
        seek(anchor)
        if not prop.IsVisible(T(anchor)):raise RuntimeError("Hand-follow prop is invisible")
        ref=prop.WorldTransform(); origin=xyz(ref.T())
        refbone=bone.WorldTransform().Matrix()
        relative=ref.Matrix()*refbone.Inverse()
        if math.dist(origin,xyz(bone.WorldTransform().T()))>30:
            raise RuntimeError("Reference grip is too far from its wrist")
        expected={}
        grip_ref=palms_mid() if palm_mode else None
        for f in sorted(set(frames+review)):
            seek(f)
            if palm_mode:
                hand=palms_mid()
                w=tr(ref.Matrix());v=w.T()
                v.x,v.y,v.z=[o+h-g for o,h,g in zip(origin,hand,grip_ref)]
            else:
                w=tr(relative*bone.WorldTransform().Matrix())
            if math.dist(origin,xyz(w.T()))>35 or angle(w,ref)>40:
                raise RuntimeError("Bounded grip tracking refused at frame "+str(f))
            expected[f]=w
        drift=max(math.dist(xyz(w.T()),origin) for w in expected.values())
        result={"status":"hand_follow_preflight","project":str(target),"prop":q["prop"],"bone":q["bone"],"frames":[lo,hi],"anchor":anchor,"native_keys":len(frames),"min_key_gap":min(b-a for a,b in zip(frames,frames[1:])),"prop_travel_from_anchor_cm":round(drift,3),"qa_pass":False,"verified":False}
        if q["dry_run"]:return result
        for f in frames:
            ctrl.SetValue(T(f),expected[f]);ctrl.SetKeyTransition(T(f),R.ETransitionType_Linear,0.0)
        errors=[];angles=[]
        for f in review:
            seek(f); actual=prop.WorldTransform();errors.append(math.dist(xyz(actual.T()),xyz(expected[f].T())));angles.append(angle(actual,expected[f]))
        err=max(errors); deg=max(angles)
        return {**result,"status":"hand_follow_baked" if err<1 and deg<4 else "hand_follow_review_required","sampled_frames":len(review),"worst_wrist_relative_error_cm":round(err,3),"worst_rotation_error_deg":round(deg,3)}
    finally:G.SetTime(old);G.ForceViewportUpdate()


def _isolated_prop_slide(spec,R,target):
    """Track a verified hand's retreat along a countertop without changing prop Z."""
    from PySide2 import QtWidgets
    q=spec["native_prop_follow_axis"];sh,=spec["shots"]
    sid=spec.get("_static_prop_shot")
    if sid!=sh["id"] or not spec.get("_workspace_segment") or set(q)!={"prop","actor","bone","first","end","table","axis","max_cm"} or not q["prop"].startswith(sid+"_") or not q["table"].startswith(sid+"_"):
        raise ValueError("Exact isolated slide plan required")
    if q["axis"] not in ("x","y") or q["bone"] not in ("CC_Base_L_Hand","CC_Base_R_Hand") or not 3<=q["max_cm"]<=18:
        raise ValueError("Bounded hand-slide operation required")
    lo,hi=sh["frames"];start,stop=q["first"],q["end"]
    if not lo+12<=start<stop<=hi-12 or not 30<=stop-start<=120:raise ValueError("Slide window outside shot")
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime;old=G.GetTime()
    app=QtWidgets.QApplication.instance();obs={x.GetName():x for x in S.GetProps()}
    prop,table=obs[q["prop"]],obs[q["table"]]
    actor,=[a for a in S.GetAvatars() if a.GetName()==q["actor"]]
    wrist,=[b for b in actor.GetSkeletonComponent().GetSkinBones() if b.GetName()==q["bone"]]
    ctl=prop.GetControl("Transform")
    if ctl.GetKeyCount()>1:raise RuntimeError("Preserve prior prop motion")
    axis=q["axis"];idx="xy".index(axis)
    def seek(f):
        G.SetTime(T(f));actor.Update();prop.Update();G.ForceViewportUpdate();app.processEvents()
    def bounds(obj):
        h,m,l=R.RVector3(),R.RVector3(),R.RVector3();obj.GetBounds(h,m,l);return xyz(l),xyz(h)
    try:
        seek(start);base=R.RTransform();ctl.GetValue(T(start),base);base_pos=xyz(base.T())
        pl,ph=bounds(prop);tl,th=bounds(table);prev=xyz(wrist.WorldTransform().T())
        names={q["bone"][:-4]+x for x in ("Index3","Mid3","Thumb3","Ring3")}
        digits=[xyz(n.WorldTransform().T()) for n in actor.GetSkeletonComponent().GetSkinBones() if n.GetName() in names]
        midx=(pl[0]+ph[0])*.5;midy=(pl[1]+ph[1])*.5
        # Upper segment of the measured near-side paper cord. Compare distal
        # fingers, not the wrist, which is naturally displaced from contact.
        near_y=midy+(-5.2 if prev[1]<midy else 5.2)
        grip_dist=min((math.dist(v,[max(midx-3.5,min(midx+3.5,v[0])),near_y,max(ph[2]-4,min(ph[2],v[2]))]) for v in digits),default=999.)
        if abs(pl[2]-th[2])>.15 or grip_dist>4.0:
            raise RuntimeError("Grip check: distal finger gap "+str(round(grip_dist,3))+" cm; digits "+str(digits)+" wrist "+str(prev))
        # Nudge the retreat by measuring the native two-arm layer rather than
        # sliding a bag under a stationary hand. Do not alter the grip anchor.
        seek(stop); existing_end=xyz(wrist.WorldTransform().T())
        if existing_end[idx]-prev[idx]>-2:
            sk=actor.GetSkeletonComponent()
            c=sk.GetClipByTime(T(stop))
            if not c:raise RuntimeError("No native body pose for the handoff")
            prefix=q["bone"][:-4]; layer_nodes=[n for n in sk.GetSkinBones() if n.GetName() in (prefix+"Upperarm",prefix+"Forearm")]
            if len(layer_nodes)!=2:raise RuntimeError("Exact shoulder and elbow required")
            fields=[]
            for n in layer_nodes:
                db=c.GetControl("Layer",n).GetDataBlock()
                fields.extend(db.GetControl("Rotation/Rotation"+ax) for ax in "XYZ")
            if any(not t for t in fields):raise RuntimeError("Hand motion layer controls missing")
            stamp=c.SceneTimeToClipTime(T(stop)); original=[float(t.GetValue(stamp,0.)[1]) for t in fields]
            wrist_target=list(prev);wrist_target[idx]-=min(9.,q["max_cm"])
            def apply(angles):
                for t,v in zip(fields,angles):t.SetValue(stamp,v)
                seek(stop+1);seek(stop)
                return xyz(wrist.WorldTransform().T())
            def solve3(A,b):
                a=[list(row)+[v] for row,v in zip(A,b)]
                for k in range(3):
                    z=max(range(k,3),key=lambda j:abs(a[j][k]));a[k],a[z]=a[z],a[k]
                    d=a[k][k]
                    if abs(d)<1e-10:raise RuntimeError("Degenerate IK pose")
                    a[k]=[x/d for x in a[k]]
                    for j in range(3):
                        if j!=k:
                            d=a[j][k];a[j]=[x-d*y for x,y in zip(a[j],a[k])]
                return [r[-1] for r in a]
            angles=original[:]; now=apply(angles)
            for _ in range(11):
                if math.dist(now,wrist_target)<1.2:break
                jac=[]
                for i in range(6):
                    trial=angles[:];trial[i]+=.055
                    pos=apply(trial);jac.append([(x-y)/.055 for x,y in zip(pos,now)])
                M=[[sum(c[i]*c[j] for c in jac)+(.2 if i==j else 0.) for j in range(3)] for i in range(3)]
                step=solve3(M,[x-y for x,y in zip(wrist_target,now)])
                delta=[max(-.23,min(.23,sum(v*x for v,x in zip(col,step)))) for col in jac]
                trial=[max(o-.75,min(o+.75,x+d)) for o,x,d in zip(original,angles,delta)]
                pos=apply(trial)
                if math.dist(pos,wrist_target)>math.dist(now,wrist_target)-.025:break
                angles,now=trial,pos
            if math.dist(apply(angles),wrist_target)>2.5:
                apply(original);raise RuntimeError("Hand reach could not be aligned before moving the bag")
        samples=[(start,0.)];last=0.
        for f in range(start+10,stop+1,10):
            seek(f);u=xyz(wrist.WorldTransform().T())
            delta=u[idx]-prev[idx]; delta=min(last, max(-q["max_cm"],delta))
            delta=max(last-3.0,delta)
            if pl[idx]+delta<tl[idx]+1.0 or ph[idx]+delta>th[idx]-1.0:raise RuntimeError("Slide would exceed table")
            samples.append((f,delta));last=delta
        if len(samples)<4 or last>-2:raise RuntimeError("No measured hand retreat along the planned direction")
        if hi-samples[-1][0]>=10:samples.append((hi,last))
        for f,d in samples:
            key=R.RTransform();ctl.GetValue(T(0),key)
            setattr(key.T(),axis,base_pos[idx]+d);ctl.SetValue(T(f),key)
        observed=[]
        for f,d in samples:
            seek(f);l,h=bounds(prop);actual=xyz(prop.WorldTransform().T())
            if abs(actual[idx]-(base_pos[idx]+d))>.15 or abs(l[2]-th[2])>.15:
                raise RuntimeError("Native slide or tabletop contact differs; inspect before save")
            observed.append([f,d,actual])
        return {"status":"hand_axis_slide_staged","project":str(target),"actor":actor.GetName(),"prop":prop.GetName(),"keys":observed,"max_slide_cm":abs(last),"qa_pass":False}
    finally:
        seek(fps.RoundFrameIndex(old))


def _stage_isolated_setpiece(root,spec,R,target):
    """Import one verified FBX scenic set into an isolated shot without touching cast."""
    from PySide2 import QtWidgets
    plan=spec["native_isolated_setpiece"]
    keys={"shot","asset","sha256","name","dimensions_cm","center_xy_cm","bottom_cm"}
    if set(plan) not in (keys,keys|{"link_transferred_actor"},keys|{"hide_prior"}):
        raise ValueError("Exact isolated setpiece plan required")
    shot=plan["shot"]
    if not spec.get("_workspace_segment") or [q["id"] for q in spec["shots"]]!=[shot] or spec.get("_static_prop_shot")!=shot:
        raise ValueError("Setpiece import is restricted to the exact one-shot project")
    name=plan["name"]
    if not re.fullmatch(re.escape(shot)+r"_[A-Za-z0-9_]{1,50}",name):
        raise ValueError("Setpiece identity must match the card")
    src=(root/plan["asset"]).resolve()
    if (root/"deliverables"/spec["story"]).resolve() not in src.parents or src.suffix.lower()!=".fbx" or not src.is_file():
        raise ValueError("Verified same-story FBX required")
    if hashlib.sha256(src.read_bytes()).hexdigest()!=plan["sha256"]:
        raise ValueError("Setpiece asset hash changed")
    dims,xy,z=plan["dimensions_cm"],plan["center_xy_cm"],plan["bottom_cm"]
    if len(dims)!=3 or len(xy)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) for x in [*dims,*xy,z]):
        raise ValueError("Invalid setpiece stage dimensions")
    if not all(3<=x<=3000 for x in dims) or max(abs(x) for x in [*xy,z])>10000:
        raise ValueError("Out-of-bounds setpiece")
    G,S=R.RGlobal,R.RScene; f0=G.GetFps().IndexedFrameTime(0); old=G.GetTime()
    if any(p.GetName()==name for p in S.GetProps()):
        raise RuntimeError("Existing setpiece; inspect before retry")
    prev={str(p.GetID()) for p in S.GetProps()}
    prior=None
    if "hide_prior" in plan:
        prior_name=plan["hide_prior"]
        if not re.fullmatch(re.escape(shot)+r"_[A-Za-z0-9_]{1,50}",prior_name) or prior_name==name:
            raise ValueError("Only supersede a prop produced specifically for this shot")
        prior,=[p for p in S.GetProps() if p.GetName()==prior_name]
        if not prior.IsVisible(f0):raise RuntimeError("Prior version already hidden; inspect before replacing")
    def bounds(p):
        hi,mid,lo=R.RVector3(),R.RVector3(),R.RVector3()
        p.GetBounds(hi,mid,lo)
        return xyz(lo),xyz(hi)
    try:
        G.SetTime(f0);S.ClearSelectObjects()
        status=R.RFileIO.LoadFbxFile(str(src),R.EImportFbxOption_Prop,"","",True)
        QtWidgets.QApplication.instance().processEvents()
        imported=[p for p in S.GetProps() if str(p.GetID()) not in prev]
        if len(imported)!=1:raise RuntimeError("Native import did not report one new prop: "+str(status))
        prop=imported[0]; pc=prop.GetControl("Transform")
        if pc is None:raise RuntimeError("Imported setpiece lacks native Transform")
        lo,hi=bounds(prop); size=[h-l for l,h in zip(lo,hi)]
        if min(size)<.0001:raise RuntimeError("Native setpiece bounds empty")
        scale=max(dims)/max(size)
        if not .005<scale<150 or any(abs(v*scale-d)>max(1.,d*.025) for v,d in zip(size,dims)):
            raise RuntimeError("Native setpiece axes or proportions differ: "+str(size))
        tr=R.RTransform();pc.GetValue(f0,tr)
        for ax in "xyz":setattr(tr.S(),ax,float(getattr(tr.S(),ax))*scale)
        pc.SetValue(f0,tr);prop.Update();G.ForceViewportUpdate();lo,hi=bounds(prop)
        delta=[xy[0]-(lo[0]+hi[0])*.5,xy[1]-(lo[1]+hi[1])*.5,z-lo[2]]
        tr.T().x+=delta[0];tr.T().y+=delta[1];tr.T().z+=delta[2]
        pc.SetValue(f0,tr);prop.SetName(name);prop.Update();G.ForceViewportUpdate()
        lo,hi=bounds(prop); measured=[h-l for l,h in zip(lo,hi)]
        if prop.GetName()!=name or math.dist([.5*(lo[0]+hi[0]),.5*(lo[1]+hi[1]),lo[2]], [*xy,z])>.5 or not prev<={str(p.GetID()) for p in S.GetProps()}:
            raise RuntimeError("Native setpiece placement not verified")
        link=plan.get("link_transferred_actor")
        extra={}
        if prior is not None:
            old_lo,old_hi=bounds(prior)
            if math.dist([.5*(old_lo[0]+old_hi[0]),.5*(old_lo[1]+old_hi[1]),old_lo[2]], [*xy,z])>6:
                raise RuntimeError("Prior staged asset is not near the replacement")
            prior.SetVisible(f0,False);prior.Update()
            G.ForceViewportUpdate()
            if prior.IsVisible(f0) or not prop.IsVisible(f0):
                raise RuntimeError("Scoped prop visibility verification failed")
            extra["hidden_previous"]=prior.GetName()
        if link:
            if link!=spec.get("native_stage",{}).get("initial_native_cc_handoff") or shot not in (q["id"] for q in spec["shots"]):
                raise ValueError("Anchor only the isolated live CC transfer")
            avatar,=[a for a in S.GetAvatars() if a.GetName()==link]
            if avatar.GetLinkedObject(f0):
                raise RuntimeError("Preserve existing native avatar link")
            if math.dist(xyz(avatar.WorldTransform().T()),[0,0,0])>.5:
                raise RuntimeError("Anchor only the confirmed origin-stuck transfer")
            ac=avatar.GetControl("Transform")
            if not ac:raise RuntimeError("Missing native root control")
            a0=R.RTransform(); ac.GetValue(f0,a0)
            a0.T().x=a0.T().y=a0.T().z=0
            affected=[f0,*[G.GetFps().IndexedFrameTime(f) for f in spec["shots"][0]["frames"]]]
            for at in affected:ac.SetValue(at,a0)
            tr.T().x,tr.T().y,tr.T().z=[*xy,z]
            pc.SetValue(f0,tr);prop.SetVisible(f0,False);prop.Update();G.ForceViewportUpdate()
            status=avatar.LinkTo(prop,R.ELinkObjectAlignType_Position_And_Rotation,f0)
            G.SetTime(affected[1]);avatar.Update();G.ForceViewportUpdate()
            origin=xyz(avatar.WorldTransform().T())
            if math.dist(origin,[*xy,z])>2:
                raise RuntimeError("Anchor did not move evaluated avatar: "+str(origin)+" "+str(status))
            extra={"actor_origin":origin}
        return {"status":"isolated_setpiece_staged","project":str(target),"name":name,"object_id":str(prop.GetID()),"bounds_cm":[lo,hi],"dimensions_cm":measured,"qa_pass":False,"verified":False,**extra}
    finally:
        G.SetTime(old);G.ForceViewportUpdate()


def prepare_held_prop_native(root,spec,R,window):
    """Reuse a declared same-story FBX asset and the existing two-link arm solver."""
    from PySide2 import QtWidgets
    target=_exact_part(root,spec,R,window)
    plan=spec.get("native_hold")
    if not isinstance(plan,dict) or set(plan)!={"asset","actor","name","center_cm","dimensions_cm","wrist_offsets_cm"}:
        raise ValueError("Explicit held-prop plan required")
    folder=(root/"deliverables"/spec["story"]).resolve()
    path=(root/plan["asset"]).resolve()
    if folder not in path.parents or path.suffix.lower()!=".fbx" or not path.is_file():
        raise ValueError("Held prop must be an existing same-story FBX asset")
    dims=plan["dimensions_cm"];center=plan["center_cm"]
    if any(not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100000 for x in v) for v in (dims,center)):
        raise ValueError("Invalid bounded dimensions or center")
    if not all(1<x<300 for x in dims):raise ValueError("Invalid held-prop size")
    actor_name=plan["actor"]
    if actor_name not in _planned_cast_assets(root,spec):raise ValueError("Held prop actor not in plan")
    a=next(x for x in R.RScene.GetAvatars() if x.GetName()==actor_name)
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    last=spec["shots"][-1]["frames"][1];sk=a.GetSkeletonComponent()
    if sk.GetClipCount()!=1:raise RuntimeError("Held-prop base requires one initial pose clip")
    c=sk.GetClip(0)
    if [fps.RoundFrameIndex(c.ClipTimeToSceneTime(R.RTime.FromValue(0))),fps.RoundFrameIndex(c.ClipTimeToSceneTime(c.GetClipLength()))]!=[0,last+1]:
        raise RuntimeError("Pose base span differs")
    app=QtWidgets.QApplication.instance()
    def xyz(v):return [float(v.x),float(v.y),float(v.z)]
    def pos(b):return xyz(b.WorldTransform().T())
    def sub(a,b):return [x-y for x,y in zip(a,b)]
    def add(a,b):return [x+y for x,y in zip(a,b)]
    def mul(a,k):return [x*k for x in a]
    def dot(a,b):return sum(x*y for x,y in zip(a,b))
    def unit(a):
        d=math.sqrt(dot(a,a))
        if d<1e-8:raise RuntimeError("Degenerate arm target")
        return mul(a,1/d)
    def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    def swing(x,y):
        x,y=unit(x),unit(y);axis=cross(x,y);q=R.RQuaternion()
        angle=math.acos(max(-1.,min(1.,dot(x,y))))
        if dot(axis,axis)<1e-10:
            if angle>.001:raise RuntimeError("Opposite arm direction")
            return q
        q.FromAxisAngle(R.RVector3(*unit(axis)),angle);return q
    def seek(f):
        G.SetTime(T(f));a.Update();app.processEvents();G.ForceViewportUpdate()
    def size(o):
        hi,mid,lo=R.RVector3(),R.RVector3(),R.RVector3()
        o.GetBounds(hi,mid,lo);return sub(xyz(hi),xyz(lo))
    bones={b.GetName():b for b in sk.GetSkinBones()}
    offsets=plan["wrist_offsets_cm"]
    if set(offsets)!={"L","R"} or any(not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100 for x in v) for v in offsets.values()):
        raise ValueError("Invalid wrist offsets")
    seek(0)
    # Validate reach and controllers before the first import or key.
    arms=[]
    for side in ("L","R"):
        shoulder,elbow,hand=[bones["CC_Base_"+side+"_"+n] for n in ("Upperarm","Forearm","Hand")]
        goal=add(center,offsets[side]);start,mid,end=map(pos,(shoulder,elbow,hand))
        l1,l2=math.dist(start,mid),math.dist(mid,end);distance=math.dist(start,goal)
        if not abs(l1-l2)<distance<l1+l2-.1:raise RuntimeError("Hand target out of reach: "+side)
        n=unit(sub(goal,start));projection=(l1*l1-l2*l2+distance*distance)/(2*distance)
        pole=[0,0,-1];p=unit(sub(pole,mul(n,dot(pole,n))))
        bend=math.sqrt(max(0,l1*l1-projection*projection))
        target_elbow=add(start,add(mul(n,projection),mul(p,bend)))
        arms.append((side,shoulder,elbow,hand,goal,target_elbow))
        for joint in (shoulder,elbow):
            layer=c.GetControl("Layer",joint)
            if layer is None or any(layer.GetDataBlock().GetControl("Rotation/Rotation"+ax) is None for ax in "XYZ"):
                raise RuntimeError("Motion Layer control missing")
    props=[x for x in S.GetProps() if x.GetName()==plan["name"]]
    if len(props)>1:raise RuntimeError("Duplicate held prop")
    if not props:
        ids={str(x.GetID()) for x in S.GetProps()};S.ClearSelectObjects()
        # Explicit SDK FBX prop mode; no simulated input, dialog polling or clicks.
        status=R.RFileIO.LoadFbxFile(str(path),R.EImportFbxOption_Prop,"","",True)
        app.processEvents()
        created=[x for x in S.GetProps() if str(x.GetID()) not in ids]
        if len(created)!=1:raise RuntimeError("FBX import identity not confirmed: "+str(status))
        prop=created[0];prop.SetName(plan["name"])
    else:
        prop=props[0]
    if prop.GetName()!=plan["name"]:raise RuntimeError("Held prop name differs")
    G.ForceViewportUpdate()
    ctl=prop.GetControl("Transform");tr=R.RTransform();ctl.GetValue(T(0),tr)
    observed=size(prop)
    if min(observed)<=.0001:raise RuntimeError("Invalid imported dimensions")
    ratio=max(dims)/max(observed)
    if not .005<ratio<150:raise RuntimeError("Unsupported FBX scale")
    scale=mul(xyz(tr.S()),ratio)
    tr.T().x,tr.T().y,tr.T().z=center
    tr.R().x,tr.R().y,tr.R().z,tr.R().w=0.,0.,0.,1.
    tr.S().x,tr.S().y,tr.S().z=scale
    ctl.SetValue(T(0),tr);prop.SetVisible(T(0),True);prop.Update();seek(0)
    measured=size(prop)
    if max(abs(x-y) for x,y in zip(measured,dims))>max(dims)*.05:
        raise RuntimeError("Held prop scale readback differs: "+str(measured))
    materials=[];mc=prop.GetMaterialComponent()
    for mesh in prop.GetMeshNames():
        for mat in mc.GetMaterialNames(mesh):
            if "PLASTIC_CLEAR" in mat:
                k=R.RKey();k.SetTime(T(0));mc.AddOpacityKey(k,mesh,mat,.29);mc.SetTwoSidedMaterial(mesh,mat,True)
                materials.append({"material":mat,"opacity":float(mc.GetOpacity(mesh,mat))})
            elif "Painted_vintage" in mat:
                image=path.parent/"floral_enamel.png"
                if image.is_file() and not mc.HasImage(mesh,mat,R.EMaterialTextureChannel_Diffuse):
                    mc.LoadImageToTexture(mesh,mat,R.EMaterialTextureChannel_Diffuse,str(image))
                materials.append({"material":mat,"diffuse":bool(mc.HasImage(mesh,mat,R.EMaterialTextureChannel_Diffuse))})
    # Measured damped least-squares method adapted from the existing
    # scripts/ic8_pose_place.py reach_actor. Solve in the actual evaluated
    # layer axes, rather than assuming SWIG Euler convention.
    def solve3(M,b):
        z=[list(row)+[v] for row,v in zip(M,b)]
        for k in range(3):
            q=max(range(k,3),key=lambda i:abs(z[i][k]))
            z[k],z[q]=z[q],z[k];v=z[k][k]
            if abs(v)<1e-12:raise RuntimeError("Singular pose fit")
            z[k]=[x/v for x in z[k]]
            for j in range(3):
                if j!=k:
                    v=z[j][k];z[j]=[x-v*y for x,y in zip(z[j],z[k])]
        return [row[3] for row in z]
    rows=[]
    # Keep both full-span constant anchors identical. Seeking to frame 1
    # then back to 0 forces the native layer to evaluate the changed key.
    for side,shoulder,elbow,hand,goal,target_elbow in arms:
        controls=[]
        for joint in (shoulder,elbow):
            db=c.GetControl("Layer",joint).GetDataBlock()
            controls.extend(db.GetControl("Rotation/Rotation"+ax) for ax in "XYZ")
        t0=c.SceneTimeToClipTime(T(0));t1=c.SceneTimeToClipTime(T(last))
        def apply(q):
            for ctrl,deg in zip(controls,q):
                ctrl.SetValue(t0,math.radians(deg));ctrl.SetValue(t1,math.radians(deg))
            G.SetTime(T(1));a.Update();G.SetTime(T(0));a.Update()
            return pos(hand)
        angles=[0.]*6;current=apply(angles);initial=math.dist(current,goal)
        for iteration in range(16):
            err=math.dist(current,goal)
            if err<.8:break
            jac=[]
            for k in range(6):
                trial=angles[:];trial[k]+=4.;observed=apply(trial)
                jac.append([(observed[j]-current[j])/4. for j in range(3)])
            M=[[sum(col[j]*col[k] for col in jac)+(.035 if j==k else 0) for k in range(3)] for j in range(3)]
            delta=solve3(M,[goal[j]-current[j] for j in range(3)])
            step=[max(-24.,min(24.,sum(col[j]*delta[j] for j in range(3)))) for col in jac]
            best=None
            for gain in (1.,.5,.25):
                trial=[max(-150.,min(150.,x+gain*d)) for x,d in zip(angles,step)]
                v=apply(trial)
                if math.dist(v,goal)<err-.03:
                    best=(trial,v);break
            if best is None:break
            angles,current=best
        final=apply(angles)
        rows.append({"side":side,"target":goal,"actual":final,"initial_error_cm":initial,
                     "residual_cm":math.dist(final,goal),"rotation_deg":angles})
    contact_samples=[]
    for f in (0,last//2,last):
        seek(f)
        contact_samples.append({"frame":f,"hands":[{"side":side,"residual_cm":math.dist(pos(hand),goal)} for side,shoulder,elbow,hand,goal,target_elbow in arms]})

    seek(0)
    return {"status":"held_prop_staged" if max(x["residual_cm"] for row in contact_samples for x in row["hands"])<2 else "grip_review_required",
            "project":str(target),"prop":plan["name"],"dimensions_cm":measured,
            "center_cm":pos(prop),"materials":materials,"hands":rows,"contact_samples":contact_samples,
            "qa_pass":False,"verified":False}


def capture_review_stills_native(root,spec,R,window):
    """One representative native QA still per existing shot, not delivery video."""
    from PySide2 import QtWidgets,QtCore
    target=_exact_part(root,spec,R,window)
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    cameras={str(c.GetName()):c for c in S.GetCameras()}
    selected=spec.get("_review_still_shot")
    shots=[x for x in spec["shots"] if not selected or x["id"]==selected]
    cuts=[[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]
    if selected:
        if len(shots)!=1 or G.IsPlaying() or QtWidgets.QApplication.instance().activeModalWidget():
            raise RuntimeError("Exact idle storyboard shot required for scoped still")
        sh=shots[0];mid=sum(sh["frames"])//2
        expected=sh.get("native_camera_name") or sh["id"]
        active=[(f,n) for n,f in cuts if f<=mid]
        if not active or max(active)[1]!=expected or expected not in cameras:
            raise RuntimeError("Expected storyboard camera is not the actual switch at review frame")
    else:
        expected=[[x["id"],x["frames"][0]] for x in shots]
        if cuts!=expected:raise RuntimeError("Camera switch does not match worksheet")
    folder=(root/"deliverables"/spec["story"]/("ท่อน"+str(spec["part"])+"_สตอรี่บอร์ด")).resolve()
    if not folder.is_dir() or (root/"deliverables"/spec["story"]).resolve() not in folder.parents:
        raise RuntimeError("Existing canonical review directory required")
    app=QtWidgets.QApplication.instance()
    old_time=G.GetTime();old_cam=S.GetCurrentCamera();images=[]
    selectors=[c for c in window.findChildren(QtWidgets.QComboBox)
               if c.objectName()=="qtCameraSwitchAction" and c.isVisible()]
    follow_switch=len(selectors)==1 and selectors[0].currentText()=="Switch"
    samples=[(sh,None) for sh in shots]
    if selected and "review_frames" in shots[0]:
        frames=shots[0]["review_frames"]
        lo,hi=shots[0]["frames"]
        if (not isinstance(frames,list) or not 1<=len(frames)<=24
                or any(type(f) is not int or not lo<=f<=hi for f in frames)
                or frames!=sorted(set(frames)) or "native_review_frame" in spec):
            raise ValueError("Expected 1–24 ordered unique review frames in the selected shot")
        for f in frames:
            active=[(at,n) for n,at in cuts if at<=f]
            if not active or max(active)[1]!=expected:
                raise RuntimeError("Switch differs at review frame "+str(f))
        samples=[(shots[0],f) for f in frames]
    try:
        for sh,sample_frame in samples:
            override=spec.get("native_review_frame")
            if override is not None and (not spec.get("_workspace_segment") or len(spec["shots"])!=1 or type(override) is not int or not sh["frames"][0]<=override<=sh["frames"][1]):
                raise ValueError("Requested still frame outside exact isolated shot")
            f=sample_frame if sample_frame is not None else (override if override is not None else sum(sh["frames"])//2)
            c=cameras[(sh.get("native_camera_name") or sh["id"]) if selected else sh["id"]]
            suffix=f"_native_review_f{f}.png" if override is not None or selected else "_native_review.png"
            path=folder/(sh["id"]+suffix)
            tmp=path.with_name("."+path.stem+".tmp.png")
            if tmp.exists():raise RuntimeError("Pending QA capture; inspect before retry")
            G.SetTime(T(f))
            if not follow_switch:S.SetCurrentCamera(c)
            G.ForceViewportUpdate()
            loop=QtCore.QEventLoop();QtCore.QTimer.singleShot(150,loop.quit);loop.exec_(QtCore.QEventLoop.ExcludeUserInputEvents)
            if fps.RoundFrameIndex(G.GetTime())!=f or str(S.GetCurrentCamera().GetID())!=str(c.GetID()):
                raise RuntimeError("QA still frame or camera mismatch")
            try:
                G.RenderImage(str(tmp))
                if not tmp.is_file() or tmp.stat().st_size<100:raise RuntimeError("Native QA still not created")
                with tmp.open("rb") as fobj:
                    if fobj.read(8)!=b"\x89PNG\r\n\x1a\n":raise RuntimeError("Native review image format differs")
                os.replace(tmp,path)
            finally:
                if tmp.exists():tmp.unlink()
            item={"shot":sh["id"],"frame":f,"path":str(path),"bytes":path.stat().st_size,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
            if selected:
                tr=R.RTransform();c.GetControl("Transform").GetValue(T(f),tr)
                item["camera"]={"name":str(c.GetName()),"object_id":str(c.GetID()),"position":xyz(tr.T()),
                                "q":[float(getattr(tr.R(),k)) for k in "xyzw"],"focal_mm":float(c.GetFocalLength(T(f)))}
            images.append(item)
    finally:
        G.SetTime(old_time)
        if old_cam is not None and not follow_switch:S.SetCurrentCamera(old_cam)
        G.ForceViewportUpdate()
    lights=[{"name":o.GetName(),"type":type(o).__name__,"multiplier":float(o.GetMultiplier())}
            for o in S.FindObjects(R.EObjectType_Light)]
    channels={}
    for a in S.GetAvatars():
        fc=a.GetFaceComponent()
        channels[a.GetName()]={"names":[n for n in fc.GetExpressionNames("") if any(k in n for k in ("Brow","Squint","Eye_Look","Mouth_Corner","Mouth_Frown","Cheek","Eye_Blink"))],
                               "viseme_clips":a.GetVisemeComponent().GetClipCount(),"face_clips":fc.GetClipCount()}
    return {"status":"stills_captured","project":str(target),"images":images,"lights":lights,
            "face_channels":channels,"qa_pass":False,"verified":False}



def projection_shot(spec):
    """Fixed representative frame, no user-supplied file or arbitrary render range."""
    sid=spec.get("_projection_shot")
    if not isinstance(sid,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",sid):
        raise ValueError("Exact safe storyboard shot ID required")
    shots=[x for x in spec.get("shots",[]) if x.get("id")==sid]
    if len(shots)!=1:raise ValueError("Unknown or ambiguous projection shot")
    a,b=shots[0]["frames"]
    if type(a) is not int or type(b) is not int or not 0<=a<=b:
        raise ValueError("Invalid projection frame range")
    return sid,(a+b)//2


def capture_projection_plate_native(root,spec,R,window):
    """Experimental shot map export. Work only on a disposable exact saved-project copy.
    Never change/save the canonical project, never export an unlicensed avatar.
    """
    import shutil,tempfile,struct
    from PySide2 import QtWidgets as W,QtCore as C
    target=_exact_part(root,spec,R,window)
    G,S=R.RGlobal,R.RScene
    sid,frame=projection_shot(spec)
    if window.windowTitle().rstrip().endswith("*"):
        raise RuntimeError("Save or close owner edits before projection experiment")
    if G.IsPlaying() or W.QApplication.instance().activeModalWidget():
        raise RuntimeError("Project busy")
    def switch_combo():
        found=[x for x in window.findChildren(W.QComboBox) if x.objectName()=="qtCameraSwitchAction" and x.isVisible()]
        if len(found)!=1:raise RuntimeError("Native switch selector unavailable")
        return found[0]
    oldmode=switch_combo().currentText()
    oldframe=G.GetFps().RoundFrameIndex(G.GetTime())
    oldcamera=S.GetCurrentCamera().GetName() if S.GetCurrentCamera() else ""
    oldselection=[(type(o).__name__,str(o.GetName())) for o in S.GetSelectedObjects()]
    oldtype=G.GetRenderExportType()
    oldimage=G.GetRenderExportImageParameter()
    before=target.stat()
    stamp=(before.st_size,before.st_mtime_ns)
    review=(root/"deliverables"/spec["story"]/("ท่อน"+str(spec["part"])+"_สตอรี่บอร์ด")).resolve()
    if not review.is_dir() or (root/"deliverables"/spec["story"]).resolve() not in review.parents:
        raise RuntimeError("Canonical review folder missing")
    folder=review/(sid+"_projection")
    if folder.exists():raise RuntimeError("Existing projection evidence; inspect rather than overwrite")
    jobs=Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio/snapgen_data/ic8_jobs"
    scratch_dir=Path(tempfile.mkdtemp(prefix="projection-test-",dir=str(jobs)))
    scratch=scratch_dir/"ProjectionTest.iProject"
    folder.mkdir()
    info={"schema":"story_projection_plate_v1","story":spec["story"],"part":spec["part"],"shot":sid,
          "frame":frame,"canonical":str(target),"scratch":str(scratch),"experimental":True,
          "qa_pass":False,"verified":False,"images":{},"restore_verified":False,"errors":[]}
    def settle(ms=120):
        G.ForceViewportUpdate()
        loop=C.QEventLoop();C.QTimer.singleShot(ms,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
    def exact_switch(frame):
        combo=switch_combo();idx=combo.findText("Switch")
        if idx<0:raise RuntimeError("Switch mode missing")
        if combo.currentText()!="Switch":combo.setCurrentIndex(idx)
        fps=G.GetFps();G.SetTime(fps.IndexedFrameTime(int(frame)));settle()
        cam=S.GetCurrentCamera()
        if fps.RoundFrameIndex(G.GetTime())!=frame or cam is None or cam.GetName()!=sid:
            raise RuntimeError("Projection camera/frame mismatch")
        return fps.IndexedFrameTime(frame),cam
    def check_status(status,label):
        if status is False or (hasattr(status,"IsError") and status.IsError()):
            raise RuntimeError(label+" failed: "+str(status))
    def capture(name,fn,*args):
        path=folder/(name+".png")
        check_status(fn(*args,str(path)),name)
        if not path.is_file() or path.stat().st_size<32:raise RuntimeError(name+" image missing")
        with path.open("rb") as f:
            header=f.read(29)
        if header[:8]!=b"\x89PNG\r\n\x1a\n" or header[12:16]!=b"IHDR":
            raise RuntimeError(name+" not PNG")
        w,h,depth,color=struct.unpack(">IIBB",header[16:26])
        if not w or not h:raise RuntimeError("Invalid image dimensions")
        info["images"][name]={"path":str(path),"width":w,"height":h,"bit_depth":depth,"png_color_type":color,"bytes":path.stat().st_size,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
    switched=False
    try:
        shutil.copy2(target,scratch)
        if scratch.stat().st_size!=stamp[0] or (target.stat().st_size,target.stat().st_mtime_ns)!=stamp:
            raise RuntimeError("Canonical project changed during copy")
        if window.windowTitle().rstrip().endswith("*") or _reported_project_path(R,window.windowTitle())!=target:
            raise RuntimeError("Current project changed before isolated test")
        switched=True
        check_status(R.RFileIO.LoadProject(str(scratch)),"load isolated project")
        if _reported_project_path(R,window.windowTitle())!=scratch.resolve():
            raise RuntimeError("Isolated copy not loaded; no visibility change allowed")
        now,cam=exact_switch(frame)
        tr=cam.WorldTransform();q=tr.R()
        ap=cam.GetAperture(0.,0.)
        info["camera"]={"name":str(cam.GetName()),"position_cm":xyz(tr.T()),"q_xyzw":[float(getattr(q,k)) for k in "xyzw"],
                        "focal_mm":float(cam.GetFocalLength(now)),"aov_deg":float(cam.GetAngleOfView(now)),
                        "aperture":[float(ap[1]),float(ap[2])],"fit_fov":int(cam.GetFitFovType()),
                        "fit_render_region":int(cam.GetFitRenderRegionType()),
                        "near_cm":float(cam.GetNearClippingPlaneF()),"far_cm":float(cam.GetFarClippingPlaneF())}
        cast=list(S.GetAvatars());props=list(S.GetProps())
        expected={x["actor"] for sh in spec["shots"] for x in sh["acting"] if x.get("visible",True)}
        if not expected<=set(str(a.GetName()) for a in cast):
            raise RuntimeError("Isolated cast mismatch")
        info["actor_export_license"]={}
        for a in cast:
            try:
                result=R.RFileIO.CheckExportFbxHasLicense(a)
                info["actor_export_license"][a.GetName()]=result if type(result) is bool else {"native_type":type(result).__name__,"native_status":str(result)}
            except Exception as e:info["actor_export_license"][a.GetName()]={"error":str(e)}
        image=G.GetRenderExportImageParameter();image.strFormat="PNG"
        image.kCommon.nOutputSizeWidth=960;image.kCommon.nOutputSizeHeight=540
        image.kCommon.bFinalRender=True
        G.SetRenderExportType(0);check_status(G.SetRenderExportParameter(image),"projection image settings")
        settle()
        dp=R.RDepthParam();dp.bEnhanced=False;dp.b16BitPng=True
        capture("full_color",G.RenderPreview)
        capture("full_depth",G.RenderPreviewDepth,dp)
        held_name=spec.get("native_hold",{}).get("name")
        held=[p for p in props if p.GetName()==held_name] if held_name else []
        if held_name and len(held)!=1:raise RuntimeError("Held prop identity mismatch")
        visible=[o for o in cast+held if o.IsVisible(now)]
        info["excluded_foreground"]=[str(o.GetName()) for o in visible]
        for o in visible:
            check_status(o.SetVisible(now,False),"isolated hide "+o.GetName())
        settle()
        if any(o.IsVisible(now) for o in visible):raise RuntimeError("Foreground hide readback failed")
        capture("color",G.RenderPreview)
        capture("depth",G.RenderPreviewDepth,dp)
        capture("normal",G.RenderPreviewNormal)
        # Actor-only reference; no promise of actual alpha channel or relightable export.
        for o in visible:check_status(o.SetVisible(now,True),"isolated actor show")
        for p in props:
            if p not in held and p.IsVisible(now):check_status(p.SetVisible(now,False),"isolated background hide")
        settle()
        capture("actor_only",G.RenderPreview)
        dims={(x["width"],x["height"]) for x in info["images"].values()}
        if len(dims)!=1:raise RuntimeError("Projection passes differ in resolution")
        if info["images"]["depth"]["bit_depth"]!=16:raise RuntimeError("16-bit depth output not verified")
        info["status"]="maps_captured"
    except Exception as e:
        info["status"]="capture_failed";info["errors"].append(str(e))
    finally:
        if switched:
            try:
                # Only discard the explicitly created scratch session, never an owner project.
                current=_reported_project_path(R,window.windowTitle())
                if current==scratch.resolve():
                    check_status(R.RFileIO.LoadProject(str(target)),"restore canonical project")
                elif current!=target:
                    raise RuntimeError("Another project is open; do not discard it")
                if _reported_project_path(R,window.windowTitle())!=target or window.windowTitle().rstrip().endswith("*"):
                    raise RuntimeError("Canonical restore path/title mismatch")
                G.SetRenderExportType(0);check_status(G.SetRenderExportParameter(oldimage),"restore image settings")
                G.SetRenderExportType(oldtype)
                combo=switch_combo()
                idx=combo.findText(oldmode)
                if idx<0:raise RuntimeError("Original camera mode no longer available")
                combo.setCurrentIndex(idx)
                G.SetTime(G.GetFps().IndexedFrameTime(oldframe));settle()
                if oldcamera and (S.GetCurrentCamera() is None or S.GetCurrentCamera().GetName()!=oldcamera):
                    raise RuntimeError("Original camera not restored")
                if G.GetFps().RoundFrameIndex(G.GetTime())!=oldframe:
                    raise RuntimeError("Original frame not restored")
                if oldselection:
                    objects=list(S.GetAvatars())+list(S.GetProps())+list(S.GetCameras())+list(S.FindObjects(R.EObjectType_Light))
                    selected=[]
                    for typ,name in oldselection:
                        matches=[o for o in objects if type(o).__name__==typ and o.GetName()==name]
                        if len(matches)!=1:raise RuntimeError("Original selection ambiguous: "+name)
                        selected.append(matches[0])
                    S.SelectObjects(selected)
                else:S.ClearSelectObjects()
                if (target.stat().st_size,target.stat().st_mtime_ns)!=stamp:
                    raise RuntimeError("Canonical saved file changed")
                info["restore_verified"]=True
                info["restored_camera"]=oldcamera;info["restored_frame"]=oldframe
            except Exception as e:
                info["errors"].append("RESTORE: "+str(e));info["status"]="restore_failed"
        else:
            info["restore_verified"]=(_reported_project_path(R,window.windowTitle())==target and (target.stat().st_size,target.stat().st_mtime_ns)==stamp)
        if info["restore_verified"]:
            try:shutil.rmtree(scratch_dir)
            except OSError as e:info["errors"].append("Scratch cleanup: "+str(e))
        info["manifest"]=str(folder/"manifest.json")
        (folder/"manifest.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf-8")
    return info


def refine_held_grip_native(root,spec,R,window):
    """Refine the already staged grip using measured finger-bone targets."""
    target=_exact_part(root,spec,R,window);plan=spec["native_hold"]
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    a=next(x for x in S.GetAvatars() if x.GetName()==plan["actor"])
    prop=next(x for x in S.GetProps() if x.GetName()==plan["name"])
    sk=a.GetSkeletonComponent();last=spec["shots"][-1]["frames"][1]
    if sk.GetClipCount()!=1:raise RuntimeError("Existing pose clip changed")
    c=sk.GetClip(0)
    if fps.RoundFrameIndex(c.ClipTimeToSceneTime(c.GetClipLength()))!=last+1:
        raise RuntimeError("Grip clip span changed")
    bones={b.GetName():b for b in sk.GetSkinBones()}
    def pos(b):
        v=b.WorldTransform().T();return [float(v.x),float(v.y),float(v.z)]
    def distance(x,y):return math.sqrt(sum((u-v)**2 for u,v in zip(x,y)))
    def solve(M,b):
        n=len(b);z=[list(row)+[v] for row,v in zip(M,b)]
        for k in range(n):
            q=max(range(k,n),key=lambda i:abs(z[i][k]))
            z[k],z[q]=z[q],z[k];v=z[k][k]
            if abs(v)<1e-12:raise RuntimeError("Singular grip fit")
            z[k]=[x/v for x in z[k]]
            for j in range(n):
                if j!=k:
                    v=z[j][k];z[j]=[x-v*y for x,y in zip(z[j],z[k])]
        return [r[-1] for r in z]
    G.SetTime(T(0));a.Update();center=pos(prop)
    if distance(center,plan["center_cm"])>.1:raise RuntimeError("Held prop moved; inspect first")
    t0=c.SceneTimeToClipTime(T(0));t1=c.SceneTimeToClipTime(T(last))
    rows=[]
    for side,sign in (("L",1),("R",-1)):
        prefix="CC_Base_"+side+"_"
        names=("Mid1","Mid2","Thumb2","Hand")
        goals=[
            [center[0]+sign*18.5,center[1]+3.5,center[2]+.3],
            [center[0]+sign*16.5,center[1],center[2]+.4],
            [center[0]+sign*21.,center[1]+7.5,center[2]+.5],
            [center[i]+plan["wrist_offsets_cm"][side][i] for i in range(3)]]
        scoped=spec.get("native_grip_contacts")
        if scoped:
            if not spec.get("_workspace_segment") or len(spec["shots"])!=1 or set(scoped)!={"L","R"}:
                raise ValueError("Explicit grip targets require isolated shot")
            values=scoped[side]
            if len(values)!=3 or any(len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>35 for x in v) for v in values):
                raise ValueError("Grip targets must be near the supported prop")
            goals[:3]=[[u+x for u,x in zip(center,v)] for v in values]
        weights=[1.,1.,.8,.24]
        controls=[]
        for name in ("Upperarm","Forearm","Hand","Thumb1","Thumb2"):
            db=c.GetControl("Layer",bones[prefix+name]).GetDataBlock()
            controls.extend(db.GetControl("Rotation/Rotation"+ax) for ax in "XYZ")
        if any(x is None for x in controls):raise RuntimeError("Missing grip control")
        base=[math.degrees(float(x.GetValue(t0,0.)[1])) for x in controls]
        limits=[35.]*6+[145.]*3+[45.]*6
        target_vec=[q*w for v,w in zip(goals,weights) for q in v]
        def sample():return [pos(bones[prefix+n]) for n in names]
        def apply(q):
            for ctrl,deg in zip(controls,q):
                ctrl.SetValue(t0,math.radians(deg));ctrl.SetValue(t1,math.radians(deg))
            G.SetTime(T(1));a.Update();G.SetTime(T(0));a.Update()
            return [q*w for v,w in zip(sample(),weights) for q in v]
        q=base[:];current=apply(q);initial=distance(current,target_vec)
        for iteration in range(21):
            err=distance(current,target_vec)
            if err<1.25:break
            jac=[]
            for k in range(len(q)):
                probe=q[:];probe[k]+=3.
                v=apply(probe);jac.append([(x-y)/3. for x,y in zip(v,current)])
            m=len(target_vec)
            M=[[sum(col[j]*col[k] for col in jac)+(.015 if j==k else 0.) for k in range(m)] for j in range(m)]
            d=solve(M,[x-y for x,y in zip(target_vec,current)])
            dq=[max(-22.,min(22.,sum(col[j]*d[j] for j in range(m)))) for col in jac]
            best=None
            for gain in (1.,.5,.25):
                trial=[max(b-lim,min(b+lim,x+gain*y)) for x,y,b,lim in zip(q,dq,base,limits)]
                value=apply(trial)
                if distance(value,target_vec)<err-.025:
                    best=(trial,value);break
            if best is None:break
            q,current=best
        apply(q);observed=sample()
        rows.append({"side":side,"initial_weighted_error":initial,
                     "contacts":[{"bone":n,"target":goal,"actual":v,"residual_cm":distance(goal,v)} for n,goal,v in zip(names,goals,observed)],
                     "rotation_deg":q})
    G.SetTime(T(0));G.ForceViewportUpdate()
    return {"status":"grip_refined","project":str(target),"hands":rows,"qa_pass":False,"verified":False}


def prepare_expressions_lighting_native(root,spec,R,window,lighting_only=False):
    """Apply explicit expression and light plans to the exact canonical part."""
    target=_exact_part(root,spec,R,window)
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    last=spec["shots"][-1]["frames"][1]
    actors={str(a.GetName()):a for a in S.GetAvatars()}
    plans=spec["native_expressions"]
    if set(plans)!=set(actors):raise ValueError("Expression plan differs from cast")
    # Validate all channels/weights/frames before any mutation.
    todo=[]
    for name,plan in plans.items():
        fc=actors[name].GetFaceComponent();names=plan["channels"]
        if not names or len(set(names))!=len(names) or not set(names)<=set(fc.GetExpressionNames("")):
            raise ValueError("Unknown face channel: "+name)
        for f,weights in plan["keys"]:
            if type(f) is not int or not 0<=f<=last or len(weights)!=len(names) or any(type(v) not in (int,float) or not 0<=v<=1 for v in weights):
                raise ValueError("Invalid expression key")
        # An empty channel schedule must not enable actor-wide auto-blink
        # or open an editing session on an unrelated cast member.
        if plan["keys"]:
            todo.append((name,fc,names,plan["keys"]))
    if not lighting_only and not todo and spec.get("native_lighting") is None:
        raise ValueError("No expression keys or lighting changes requested")
    # An explicit null light plan applies expressions only. Imported scenes can
    # contain duplicate light names, so never select lights ambiguously by name.
    light_plan=spec["native_lighting"]
    lights={};renamed=[]
    if light_plan is None:
        if lighting_only:raise ValueError("Lighting plan required")
    else:
        scene_lights=list(S.FindObjects(R.EObjectType_Light))
        # Optional explicit rename of duplicate-named lights (kept, never deleted):
        # extra copies, ordered by object ID, become "<name>_2", "<name>_3"...
        if light_plan.get("rename_duplicates") is True:
            taken={str(o.GetName()) for o in scene_lights};groups={}
            for o in sorted(scene_lights,key=lambda o:int(o.GetID())):groups.setdefault(str(o.GetName()),[]).append(o)
            for name,group in groups.items():
                n=2
                for o in group[1:]:
                    while name+"_"+str(n) in taken:n+=1
                    new=name+"_"+str(n);taken.add(new);o.SetName(new)
                    if str(o.GetName())!=new:raise RuntimeError("Light rename readback mismatch")
                    renamed.append({"object_id":str(o.GetID()),"from":name,"to":new})
        lights={str(o.GetName()):o for o in scene_lights}
        if len(lights)!=len(scene_lights):raise RuntimeError("Duplicate light names; preserve existing lights")
        if set(light_plan["lights"])!=set(lights):raise RuntimeError("Scene lights differ from lighting plan: "+json.dumps(sorted(lights),ensure_ascii=False))
        for name,v in light_plan["lights"].items():
            if not 0<=v["multiplier"]<=3 or ("color" in v and (len(v["color"])!=3 or any(not 0<=x<=1 for x in v["color"]))):
                raise ValueError("Invalid lighting values")
    results=[]
    if lighting_only:todo=[]
    for name,fc,names,keys in todo:
        fc.BeginKeyEditing()
        try:
            for f,weights in keys:fc.AddExpressionKeys(T(f),names,weights,T(8))
        finally:fc.EndKeyEditing()
        if "Normal" in fc.GetAutoBlinkNames():fc.SetAutoBlinkName("Normal")
        samples=[]
        for f,_ in keys[::max(1,len(keys)//4)]:
            G.SetTime(T(f));actors[name].Update()
            values=list(fc.GetExpressionWeights(T(f),names))
            samples.append({"frame":f,"weights":[float(x) for x in values]})
        results.append({"actor":name,"channels":names,"key_count":len(keys)*len(names),"samples":samples})
    if light_plan is not None:
        for name,v in light_plan["lights"].items():
            o=lights[name]
            for f in (0,last):
                if "color" in v:o.SetColor(T(f),R.RRgb(*v["color"]))
                o.SetMultiplier(T(f),v["multiplier"]);o.SetActive(T(f),True)
                if "position_cm" in v:
                    ctl=o.GetControl("Transform");tr=R.RTransform();ctl.GetValue(T(f),tr)
                    tr.T().x,tr.T().y,tr.T().z=v["position_cm"];ctl.SetValue(T(f),tr)
                    o.SetRange(T(f),v["range_cm"])
        visual=G.GetVisualSettingComponent()
        visual.SetAmbientColor(R.RRgb(*light_plan["ambient"]))
    scoped_fill=spec.get("native_expression_fill")
    fill_result=None
    G.SetTime(T(0))
    if scoped_fill:
        if lighting_only or light_plan is not None or not spec.get("_workspace_segment") or len(spec["shots"])!=1 or spec["shots"][0]["id"]!=scoped_fill["shot"]:
            raise ValueError("Face fill must belong to the exact isolated camera")
        choices=[l for l in S.FindObjects(R.EObjectType_Light) if l.GetName()==scoped_fill["name"] and abs(float(l.GetMultiplier())-scoped_fill["previous_multiplier"])<.001]
        light,=choices
        ambient=scoped_fill["ambient"]
        if len(ambient)!=3 or any(type(v) not in (int,float) or not .05<=v<=.42 for v in ambient):
            raise ValueError("Invalid bounded bounce fill")
        for k in (0,last):light.SetMultiplier(T(k),scoped_fill["multiplier"])
        visual=G.GetVisualSettingComponent()
        before=visual.GetAmbientColor() if hasattr(visual,"GetAmbientColor") else None
        visual.SetAmbientColor(R.RRgb(*ambient))
        G.ForceViewportUpdate()
        after=visual.GetAmbientColor() if hasattr(visual,"GetAmbientColor") else None
        rgb=lambda c:[int(c.Red()),int(c.Green()),int(c.Blue())] if c else None
        fill_result={"native_light":light.GetName(),"multiplier":float(light.GetMultiplier()),"ambient_before":rgb(before),"ambient_after":rgb(after)}
    G.SetTime(T(0));G.ForceViewportUpdate()
    return {"status":"expressions_lighting_applied","project":str(target),"expressions":results,"scoped_fill":fill_result,
            "lights":[{"name":n,"object_id":str(o.GetID()),"multiplier":float(o.GetMultiplier())} for n,o in lights.items()],"renamed_lights":renamed,
            "lighting_preserved":light_plan is None and not scoped_fill,"qa_pass":False,"verified":False}


def _audio_aligned_dialogue_face(root,spec,R,window):
    """Drive visible mouth morphs in spoken cards only, leaving Project Sound untouched."""
    target=_exact_part(root,spec,R,window)
    G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    cards={x["id"]:x for x in spec["shots"]}
    folder=root/"deliverables"/spec["story"]/("ท่อน"+str(spec["part"])+"_สตอรี่บอร์ด")
    cast={a.GetName():a for a in S.GetAvatars()}
    prepared=[]; previous=-1
    vowels={"EE":(.32,.0,.27),"ER":(.43,.11,.03),"IH":(.30,.0,.18),"AH":(.73,.0,.04),"OH":(.53,.32,.0),
             "W_OO":(.32,.51,.0),"AE":(.55,.0,.23),"R":(.38,.15,.0),"T_L_D_N":(.28,.0,.07),
             "B_M_P":(.055,.0,.0),"K_G_H_NG":(.39,.02,.02),"F_V":(.15,.0,.07),"CH_J":(.23,.15,.04),"S_Z":(.16,.0,.07),"TH":(.22,.0,.05),"NONE":(0.,0.,0.)}
    for packet in spec["native_dialogue_face"]:
        if set(packet)!={"shot","actor","frames","alignment_sha256"}:raise ValueError("Invalid dialogue packet")
        sid,who=packet["shot"],packet["actor"];card=cards[sid];lo,hi=packet["frames"]
        if card["frames"]!=[lo,hi] or lo<=previous or who not in cast:raise ValueError("Dialogue scope differs from exact shot")
        previous=hi
        entry=[a for a in card["acting"] if a["actor"]==who]
        if len(entry)!=1 or not any(b.get("speech",{}).get("mode")=="dialogue" for b in entry[0].get("beats",[])):
            raise ValueError("Only native storyboard dialogue actors are eligible")
        paths=[folder/(sid+"_audio_alignment.json")]
        if sid==spec["shots"][1]["id"]: paths.append(folder/("T"+str(spec["part"])+"_audio_alignment.json"))
        matches=[p for p in paths if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==packet["alignment_sha256"]]
        if len(matches)!=1:raise ValueError("Exact dialogue alignment unavailable")
        alignment=json.loads(matches[0].read_text(encoding="utf-8-sig"))
        if alignment["shot"]!=sid or alignment.get("actor",who)!=who or alignment.get("frames",[lo,hi])!=[lo,hi] or abs(float(alignment["fps"])-6000/fps.TickPerFrame())>.01:
            raise ValueError("Audio cues do not match the scoped actor/timeline")
        a=cast[who];fc=a.GetFaceComponent();available=list(fc.GetExpressionNames(""))
        def channel(suffixes):
            normalized=lambda t:re.sub(r"[^a-z0-9]","",t.lower())
            key=[normalized(x) for x in suffixes]
            return next((n for k in key for n in available if normalized(n)==k),None) or next((n for k in key for n in available if normalized(n).endswith(k)),None)
        jaw=channel(["Jaw_Open","Mouth_Open","Open_Jaw"])
        if not jaw:raise RuntimeError("Jaw morph missing for "+who+"; "+repr([n for n in available if "jaw" in n.lower() or "open" in n.lower()])[:1200])
        opt=[(channel(["Mouth_Pucker","Mouth_Funnel"]),1),(channel(["Mouth_Stretch_L","Mouth_Stretch_Left"]),2),(channel(["Mouth_Stretch_R","Mouth_Stretch_Right"]),2)]
        channels=[jaw]+[n for n,_ in opt if n and n!=jaw]
        if len(channels)!=len(set(channels)):raise RuntimeError("Ambiguous face channels")
        def weights(kind,strength):
            shape=vowels[kind]; gain=max(0.,min(1.,float(strength)/82.))
            # Calibrate to visibly natural speech: previewed full gains looked like a shout.
            gain*=0.61 if re.sub(r"[^a-z]","",jaw.lower()).endswith("mouthopen") else 0.70
            return [round(float(v)*gain,4) for v in [shape[0]]+[shape[i] for n,i in opt if n and n!=jaw]]
        keys=[]; pf=lo-1
        for fr,kind,amount in alignment["keys"]:
            if type(fr) is not int or not lo<=fr<=hi or fr<=pf or kind not in vowels or not 0<=amount<=100:raise ValueError("Invalid aligned mouth key")
            keys.append((fr,weights(kind,amount)));pf=fr
        if len(keys)<8 or keys[0][0]!=lo or not any(k[1][0]>=.33 for k in keys):raise ValueError("Dialogue has no usable articulation")
        if keys[-1][0]<hi:keys.append((hi,[0.]*len(channels)))
        # Use asymmetric expression, only with a separate named morph from speech.
        mood=[]
        if spec.get("_render_approval",{}).get("target",{}).get("preview")=="dialogue":
            side="Left" if sid.endswith("03") else "Right"
            short=side[0]
            groups=(
                (channel(["Mouth_Smile_"+short,"Mouth_Smile_"+side,"Mouth_Corner_Pull_"+short,"Mouth_Corner_Pull_"+side]),.31),
                (channel(["Mouth_Dimple_"+short,"Mouth_Dimple_"+side]),.14),
                (channel(["Eye_Squint_"+short,"Eye_Squint_"+side]),.18),
                (channel(["Brow_Raise_Outer_"+side,"Brow_Outer_Up_"+short]),.21),
            )
            chosen=[(n,z) for n,z in groups if n and n not in channels]
            if chosen:
                left=hi-lo
                marks=[(lo,0.),(lo+round(left*.12),.56),(lo+round(left*.27),1.),(lo+round(left*.52),.5),
                       (lo+round(left*.74),.87),(hi-round(left*.10),.5),(hi,0.)]
                mood=([n for n,z in chosen],[(fr,[round(z*gain,4) for n,z in chosen]) for fr,gain in marks])
        prepared.append((sid,a,fc,channels,keys,mood))
    if not prepared:raise ValueError("No dialogue keys requested")
    old=G.GetTime(); results=[]
    try:
        for sid,a,fc,channels,keys,mood in prepared:
            fc.BeginKeyEditing()
            try:
                for fr,weights in keys:fc.AddExpressionKeys(T(fr),channels,weights,T(0))
                if mood:
                    for fr,weights in mood[1]:fc.AddExpressionKeys(T(fr),mood[0],weights,T(0))
            finally:fc.EndKeyEditing()
            check=[keys[0],*sorted(keys,key=lambda v:-v[1][0])[:4],keys[-1]]
            rows=[]
            for fr,expected in check:
                G.SetTime(T(fr));a.Update();G.ForceViewportUpdate()
                got=list(fc.GetExpressionWeights(T(fr),channels))
                rows.append({"frame":fr,"desired":expected,"measured":[round(float(x),4) for x in got]})
            results.append({"shot":sid,"actor":a.GetName(),"channels":channels,"keys":len(keys),"samples":rows,
                            "mood_channels":mood[0] if mood else [],
                            "mouth_motion_readback":any(r["measured"] and r["measured"][0]>.25 for r in rows)})
    finally:G.SetTime(old);G.ForceViewportUpdate()
    verified=all(x["mouth_motion_readback"] for x in results)
    return {"status":"dialogue_face_applied" if verified else "dialogue_face_readback_incomplete",
            "project":str(target),"shots":results,"audio_imported":False,"qa_pass":False,"verified":False}


def prepare_lipsync_native(root,spec,R,window):
    """Install a silent viseme clip from local audio alignment; never load voice audio."""
    if spec.get("native_dialogue_face"):
        return _audio_aligned_dialogue_face(root,spec,R,window)
    target=_exact_part(root,spec,R,window)
    plan=spec["native_lipsync"];G,S=R.RGlobal,R.RScene;fps=G.GetFps();T=fps.IndexedFrameTime
    a=next(x for x in S.GetAvatars() if x.GetName()==plan["actor"])
    if plan["actor"] not in _planned_cast_assets(root,spec):raise ValueError("Viseme actor outside cast")
    align=root/"deliverables"/spec["story"]/("ท่อน"+str(spec["part"])+"_สตอรี่บอร์ด")/("T"+str(spec["part"])+"_audio_alignment.json")
    if hashlib.sha256(align.read_bytes()).hexdigest()!=plan["alignment_sha256"]:raise RuntimeError("Audio alignment changed")
    lo,hi=plan["frames"];last=spec["shots"][-1]["frames"][1]
    if type(lo) is not int or type(hi) is not int or not 0<=lo<hi<=last:
        raise ValueError("Invalid speech frame span")
    keys=plan["keys"]
    allowed={"NONE","EE","ER","IH","AH","OH","W_OO","S_Z","CH_J","F_V","TH","T_L_D_N","B_M_P","K_G_H_NG","AE","R"}
    if not keys or len(keys)>3000:raise ValueError("Invalid viseme key count")
    previous=-1
    planned=[]
    for f,vid,w in keys:
        if type(f) is not int or not lo<=f<hi or f<=previous or vid not in allowed or type(w) not in (int,float) or not 0<=w<=100:
            raise ValueError("Invalid bounded viseme key")
        previous=f;planned.append((f,getattr(R,"EVisemeID_"+vid),float(w)))
    vc=a.GetVisemeComponent()
    for other in S.GetAvatars():
        if other.GetName()!=plan["actor"] and other.GetVisemeComponent().GetClipCount():
            raise RuntimeError("Unexpected listener viseme clip")
    existing_count=vc.GetClipCount()
    existing_keys=len(vc.GetVisemeKeys())
    successes=0
    if existing_count==0 and existing_keys==0:
        status=vc.AddVisemesClip(T(lo),plan["clip_name"],T(hi-lo))
        if status!=R.RStatus.Success or vc.GetClipCount()!=1:
            raise RuntimeError("Empty native viseme clip not confirmed")
        for f,vid,w in planned:
            k=R.RVisemeKey();k.SetTime(T(f));k.SetID(vid);k.SetWeight(w)
            status=vc.AddVisemeKey(k)
            if status!=R.RStatus.Success:
                raise RuntimeError("Viseme write stopped at frame "+str(f)+"; inspect existing clip")
            successes+=1
    elif existing_count!=1:
        raise RuntimeError("Unexpected existing viseme clips; preserve them")
    # The vector iterator returns an untyped SWIG pointer on this iClone
    # version. Use the documented typed output argument, never pointer casts.
    actual_count=len(vc.GetVisemeKeys())
    matched=0;rows=[];read_errors=[]
    for f,vid,w in planned:
        try:
            k=R.RVisemeKey()
            status=vc.GetVisemeKey(T(f),k)
            if status!=R.RStatus.Success:continue
            row=(fps.RoundFrameIndex(k.GetTime()),int(k.GetID()),float(k.GetWeight()))
            rows.append(row)
            if row[:2]==(f,int(vid)) and abs(row[2]-w)<.15:matched+=1
        except (AttributeError,TypeError,RuntimeError,ValueError) as err:
            read_errors.append(str(err));break
    nonneutral=[r for r in rows if r[1]!=int(R.EVisemeID_NONE)]
    clip=vc.GetClip(0)
    tick=float(fps.TickPerFrame())
    span=[round(clip.ClipTimeToSceneTime(T(0)).ToFloat()/tick,4),round(clip.GetClipLength().ToFloat()/tick,4)]
    return {"status":"silent_visemes_readback" if matched==len(planned) and actual_count==len(planned) else "viseme_readback_review",
            "project":str(target),"actor":plan["actor"],"clip_count":vc.GetClipCount(),"clip_start_length":span,
            "speech_seconds":plan["speech_seconds"],"written_keys":successes,
            "readback_keys":actual_count,"matched_keys":matched,"expected_keys":len(planned),
            "nonneutral_span":[min(r[0] for r in nonneutral),max(r[0] for r in nonneutral)] if nonneutral else None,
            "read_errors":read_errors,"method":plan["method"],"audio_imported":False,"qa_pass":False,"verified":False}


def adjust_lighting_native(root,spec,R,window):
    return prepare_expressions_lighting_native(root,spec,R,window,lighting_only=True)


MATERIAL_MODES = ("inspect_materials", "adjust_material_color")
RENDER_MODE = "render_approved"
LOCATION_MODE = "inspect_location_sources"
LOCATION_MERGE_MODE = "open_location_merge"
LOCATION_STAGE_MODE = "stage_location"


def merge_project_actions(window):
    def walk(items):
        for item in items:
            if item.objectName() == "qtMergeProjectAction":
                yield item
            if item.menu() is not None:
                yield from walk(item.menu().actions())

    menu = window.menuWidget()
    return list(walk(menu.actions())) if menu is not None else []


def schedule_location_merge(window, action, names, C, W):
    """Filter the native Merge Project tree to the exact, declared source objects."""
    import story_panel
    scheduled = time.monotonic()
    timer = C.QTimer(window)
    timer.setInterval(250)

    def commit():
        if time.monotonic() - scheduled > 180:
            timer.stop()
            timer.deleteLater()
            return
        candidates = [(dialog, button) for dialog in W.QApplication.topLevelWidgets()
                      if dialog.isVisible()
                      for button in dialog.findChildren(W.QAbstractButton, "qtButtonMerge")]
        if len(candidates) != 1:
            return
        timer.stop()
        try:
            dialog, button = candidates[0]
            trees = dialog.findChildren(W.QTreeView)
            if len(trees) != 1:
                raise RuntimeError("Native merge tree is ambiguous")
            model = trees[0].model()
            role = C.Qt.CheckStateRole

            def rows(parent=C.QModelIndex()):
                for row in range(model.rowCount(parent)):
                    primary = model.index(row, 0, parent)
                    columns = [model.index(row, col, parent) for col in range(model.columnCount(parent))]
                    label = next((str(model.data(idx, C.Qt.DisplayRole)).strip() for idx in columns
                                  if model.data(idx, C.Qt.DisplayRole)), "")
                    checked = [idx for idx in columns if model.data(idx, role) is not None]
                    if label and len(checked) == 1 and not model.hasChildren(primary):
                        yield label, checked[0]
                    yield from rows(primary)

            entries = list(rows())
            found = [name for name, _ in entries]
            if any(found.count(name) != 1 for name in names):
                raise RuntimeError("Planned merge items were not found uniquely in the source: " + str(found[:30]))
            related = dialog.findChildren(W.QCheckBox, "qtCheckboxAutoAddRelated")
            if len(related) != 1:
                raise RuntimeError("Native related-object option is unavailable")
            related[0].setChecked(False)
            for name, idx in entries:
                state = C.Qt.Checked if name in names else C.Qt.Unchecked
                if model.data(idx, role) != state:
                    model.setData(idx, state, role)
            selected = [name for name, idx in entries if model.data(idx, role) == C.Qt.Checked]
            if sorted(selected) != sorted(names) or related[0].isChecked() or not button.isEnabled():
                raise RuntimeError("Native merge selection did not match the approved objects")
            button.click()
        except Exception as error:
            story_panel._PANEL._set_status("รวมฉากยังไม่สำเร็จ: " + str(error))
            story_panel._PANEL.log.appendPlainText(str(error))
        finally:
            timer.deleteLater()

    timer.timeout.connect(commit)
    timer.start()
    C.QTimer.singleShot(250, action.trigger)


def export_location_props_native(root,spec,R,window,*,cast=False):
    """Export licensed segment props or exact storyboard cast, with an exact segment and no project mutation."""
    import tempfile
    target=_exact_part(root,spec,R,window)
    loc=spec.get("_workspace_segment")
    if not loc or window.windowTitle().rstrip().endswith("*"):
        raise RuntimeError("Saved segment required")
    if cast:
        planned=_planned_cast_assets(root,spec)
        props=list(R.RScene.GetAvatars())
        only=(spec.get("native_stage") or {}).get("export_exact_actor")
        if only is not None:
            if len(spec["shots"])!=1 or only not in planned or not any(
                    a["actor"]==only and a.get("visible",True) for a in spec["shots"][0]["acting"]):
                raise RuntimeError("Exact visible storyboard actor required for isolated cast export")
            props=[o for o in props if o.GetName()==only]
            if len(props)!=1:raise RuntimeError("Exact visible live actor must be unique")
        elif len(props)!=len(planned) or {o.GetName() for o in props}!=set(planned):
            raise RuntimeError("Exact segment cast required")
    else:
        props=[o for o in R.RScene.GetProps() if o.GetName()!="Shadow Catcher"]
    allowed=[]; skipped=[]
    for obj in props:
        if re.search(r"tree|foliage|ต้นไม้",obj.GetName(),re.I) or R.RFileIO.CheckExportFbxHasLicense(obj) is not True:
            skipped.append(obj.GetName())
        else:allowed.append(obj)
    if not allowed:raise RuntimeError("Missing FBX export license")
    folder=Path(tempfile.mkdtemp(prefix="story_cast_" if cast else "story_props_"))
    files=[]
    opts=R.EExportFbxOptions_EmbedTexture | R.EExportFbxOptions_ExportPbrTextureAsImageInDiffuseLayer
    opts2=R.EExportFbxOptions2__None
    if cast:
        opts|=R.EExportFbxOptions_AutoSkinRigidMesh | R.EExportFbxOptions_RemoveAllUnused | R.EExportFbxOptions_RemoveHiddenMesh
        opts2=R.EExportFbxOptions2_ResetBoneScale | R.EExportFbxOptions2_RenameDuplicateMaterialName | R.EExportFbxOptions2_ResetSkinPose
    for index,obj in enumerate(allowed):
        dst=folder/(("actor" if cast else "prop")+f"_{index:02d}.fbx")
        rc=R.RFileIO.ExportFbxFile(obj,str(dst),opts,opts2,R.EExportFbxOptions3__None,R.EExportTextureSize_Original,R.EExportTextureFormat_Default,"")
        if rc!=R.RStatus.Success or not dst.is_file() or not dst.stat().st_size:
            raise RuntimeError("Native FBX failed for "+obj.GetName()+": "+str(rc)+" at "+str(dst))
        files.append({"name":obj.GetName(),"path":str(dst),"bytes":dst.stat().st_size,"position_cm":xyz(obj.WorldTransform().T())})
    return {"status":("cast_partial" if skipped else "cast_exported") if cast else "props_exported","project":str(target),"files":files,"skipped":skipped,"qa_pass":False,"verified":False}


def inspect_location_sources_native(root, spec, R, window):
    """Inspect planned scene files and the actual native merge capability without changing the project."""
    project = _exact_part(root, spec, R, window)
    story = json.loads((root / "stories" / (spec["story"] + ".json")).read_text(encoding="utf-8-sig"))
    paths = json.loads((root / "paths.local.json").read_text(encoding="utf-8-sig"))
    drive = Path(paths["DRIVE"]).resolve()
    folder = (drive / spec["story"]).resolve()
    if folder.parent != drive:
        raise ValueError("Invalid story location root")
    sources = []
    for name in dict.fromkeys(shot.get("scene") or spec["scene"] for shot in spec["shots"]):
        raw = story["scenes"][name]["file"]
        if not isinstance(raw, str) or not raw.startswith("{DRIVE}/"):
            raise ValueError("Location source must be declared under DRIVE")
        path = (drive / raw[len("{DRIVE}/"):]).resolve()
        if folder not in path.parents or path.suffix.lower() != ".iproject" or not path.is_file():
            raise ValueError("Invalid declared location source: " + name)
        sources.append({"name": name, "path": str(path), "bytes": path.stat().st_size})

    def positions(items):
        result = []
        for obj in items:
            read_parent = getattr(obj, "GetParent", None)
            parent = read_parent() if callable(read_parent) else None
            geometry={}
            if spec.get("_workspace_segment") and hasattr(obj,"GetBounds"):
                hi,mid,lo=R.RVector3(),R.RVector3(),R.RVector3()
                obj.GetBounds(hi,mid,lo)
                geometry={"bounds_cm":[xyz(lo),xyz(hi)],"meshes":list(obj.GetMeshNames()) if hasattr(obj,"GetMeshNames") else []}
                if obj.GetName()!="Shadow Catcher" and hasattr(R.RFileIO,"CheckExportFbxHasLicense"):
                    try:
                        flag=R.RFileIO.CheckExportFbxHasLicense(obj)
                        geometry["fbx_license"]=flag if type(flag) is bool else str(flag)
                    except Exception as err:geometry["fbx_license"]=str(err)[:150]
            result.append({**geometry,"name": obj.GetName(), "object_id": str(obj.GetID()),
                           "position_cm": xyz(obj.WorldTransform().T()),
                           "parent_id": str(parent.GetID()) if parent is not None else None,
                           "parent_readable": callable(read_parent)})
        return result

    merge_actions = [{"name": item.text().replace("&", "").split("\t")[0].strip(), "id": item.objectName(), "enabled": item.isEnabled()}
                     for item in merge_project_actions(window)]
    still=None
    view={}
    if spec.get("_workspace_segment") and not R.RGlobal.IsPlaying():
        cam=R.RScene.GetCurrentCamera()
        if cam is not None:
            tf=cam.WorldTransform()
            view={"position_cm":xyz(tf.T()),"xyzw":[float(getattr(tf.R(),k)) for k in "xyzw"],"lens":float(cam.GetFocalLength(R.RGlobal.GetTime()))}
            view["scene_nodes"]=[(o.GetName(),xyz(o.WorldTransform().T())) for o in R.RScene.FindObjects(R.EObjectType_Object) if o and hasattr(o,"WorldTransform")][:120]
        folder=root/"deliverables"/spec["story"]/f"ท่อน{spec['part']}_สตอรี่บอร์ด"
        if folder.is_dir() and folder.resolve().parent==(root/"deliverables"/spec["story"]).resolve():
            dst=folder/f"{spec['_workspace_segment']} ตรวจฉากปัจจุบัน.png"
            if not dst.is_symlink():
                R.RGlobal.RenderImage(str(dst))
                if dst.is_file():still=str(dst)
    return {"status": "location_sources_inspected", "project": str(project), "sources": sources,"still":still,"view":view,
            "merge_actions": merge_actions,
            "sdk_merge_project": callable(getattr(R.RFileIO, "MergeProject", None)),
            "actors": positions(R.RScene.GetAvatars()), "props": positions(R.RScene.GetProps()),
            "verified": False, "qa_pass": False}


def stage_location_native(root, spec, R, window):
    survey = inspect_location_sources_native(root, spec, R, window)
    location = spec["_merge_location"]
    if location == spec["scene"] or location not in {item["name"] for item in survey["sources"]}:
        raise ValueError("Only a merged planned location can be offset")
    plan = spec["native_location_layout"][location]
    offset = plan["offset_cm"]
    members = plan["members"]
    if len(offset) != 3 or any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 50000 for v in offset):
        raise ValueError("Invalid location offset")
    if not isinstance(members, list) or not members or len(members) > 1200:
        raise ValueError("Supply exact merged location prop identities")
    expected = {row["object_id"]: row for row in members}
    if len(expected) != len(members):
        raise ValueError("Duplicate location identities")
    props = {str(obj.GetID()): obj for obj in R.RScene.GetProps()}
    inventory = {row["object_id"]: row for row in survey["props"]}
    roots = []
    G = R.RGlobal
    time_zero = G.GetFps().IndexedFrameTime(0)
    for object_id, row in expected.items():
        current = inventory.get(object_id)
        if current is None or current["name"] != row["name"] or not current["parent_readable"]:
            raise RuntimeError("Location member changed: " + row["name"])
        if len(row["position_cm"]) != 3 or any(
            not math.isfinite(v) or abs(v - actual) > .1
            for v, actual in zip(row["position_cm"], current["position_cm"])
        ):
            raise RuntimeError("Location was already moved or changed: " + row["name"])
        if current["parent_id"]:
            if current["parent_id"] not in expected:
                raise RuntimeError("Location depends on an unrelated parent: " + row["name"])
            continue
        obj = props[object_id]
        control = obj.GetControl("Transform")
        if control is None:
            raise RuntimeError("Missing native location transform: " + row["name"])
        old = R.RTransform()
        shifted = R.RTransform()
        control.GetValue(time_zero, old)
        control.GetValue(time_zero, shifted)
        shifted.T().x += offset[0]
        shifted.T().y += offset[1]
        shifted.T().z += offset[2]
        roots.append((obj, control, old, shifted))
    if not roots:
        raise RuntimeError("No independent location roots")
    old_time = G.GetTime()
    changed = []
    try:
        G.SetTime(time_zero)
        for obj, control, old, shifted in roots:
            changed.append((obj, control, old))
            control.SetValue(time_zero, shifted)
            obj.Update()
        G.ForceViewportUpdate()
        for object_id, row in expected.items():
            position = xyz(props[object_id].WorldTransform().T())
            if any(abs(a - (b + d)) > .2 for a, b, d in zip(position, row["position_cm"], offset)):
                raise RuntimeError("Location transform readback differs: " + row["name"])
    except Exception:
        for obj, control, old in reversed(changed):
            control.SetValue(time_zero, old)
            obj.Update()
        raise
    finally:
        G.SetTime(old_time)
        G.ForceViewportUpdate()
    return {"status": "location_staged", "location": location, "project": survey["project"],
            "offset_cm": offset, "objects": len(expected), "roots": len(roots),
            "verified": False, "qa_pass": False}


def material_color_native(root, spec, R, window, mode):
    target = _exact_part(root, spec, R, window)
    request = spec["_material_request"]
    writing = mode == "adjust_material_color"
    fields = {"kind", "name"}
    if writing:
        fields.update(("object_id", "mesh", "material", "frame", "rgb"))
    if set(request) != fields or request["kind"] not in ("avatar", "prop"):
        raise ValueError("Invalid material request fields")
    for field in fields - {"frame", "rgb"}:
        value = request[field]
        if not isinstance(value, str) or not value.strip() or len(value) > 256:
            raise ValueError("Invalid material selector: " + field)
    scene = R.RScene
    if request["kind"] == "avatar":
        planned = {entry["actor"] for shot in spec["shots"] for entry in shot["acting"]}
        if request["name"] not in planned:
            raise ValueError("Avatar is outside the part's storyboard")
        objects = scene.GetAvatars()
    else:
        objects = scene.GetProps()
    matches = [obj for obj in objects if obj.GetName() == request["name"]]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous material object")
    obj = matches[0]
    object_id = str(obj.GetID())
    component = obj.GetMaterialComponent()
    meshes = list(obj.GetMeshNames())
    if component is None:
        raise RuntimeError("Object has no native material component")
    result = {"project": str(target), "kind": request["kind"], "name": request["name"],
              "object_id": object_id, "qa_pass": False, "verified": False}

    def color_at(mesh, material):
        color = component.GetDiffuseColor(mesh, material)
        return [int(color.Red()), int(color.Green()), int(color.Blue())]

    if not writing:
        result["status"] = "materials_inspected"
        def material_info(mesh,material):
            row={"mesh":mesh,"material":material,"rgb":color_at(mesh,material)}
            for key,method in (("opacity","GetOpacity"),("glossiness","GetGlossinessWeight"),
                               ("shader","GetShader"),("shader_parameters","GetShaderParameterNames")):
                func=getattr(component,method,None)
                if callable(func):
                    try:
                        val=func(mesh,material)
                        if key=="shader_parameters":val=list(val)
                        elif not isinstance(val,(float,int,str,bool,list,type(None))):val=str(val)
                        row[key]=val
                    except (TypeError,RuntimeError,ValueError):pass
            return row
        result["materials"]=[material_info(mesh,material) for mesh in meshes
                             for material in component.GetMaterialNames(mesh)]
        return result

    frame, rgb = request["frame"], request["rgb"]
    if type(frame) is not int or not spec["shots"][0]["frames"][0] <= frame <= spec["shots"][-1]["frames"][1]:
        raise ValueError("Material frame must be within the part")
    if not isinstance(rgb, list) or len(rgb) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in rgb):
        raise ValueError("Material RGB must contain three integers from 0 to 255")
    mesh, material = request["mesh"], request["material"]
    if object_id != request["object_id"] or meshes.count(mesh) != 1 or list(component.GetMaterialNames(mesh)).count(material) != 1:
        raise ValueError("Material target changed or is ambiguous")
    g = R.RGlobal
    old_time = g.GetTime()
    time_at_key = g.GetFps().IndexedFrameTime(frame)
    try:
        g.SetTime(time_at_key)
        before = color_at(mesh, material)
        key = R.RKey()
        key.SetTime(time_at_key)
        status = component.AddDiffuseKey(key, mesh, material, R.RRgb(*(v / 255 for v in rgb)))
        obj.Update()
        g.ForceViewportUpdate()
        after = color_at(mesh, material)
        success = status == R.RStatus.Success and all(abs(a - b) <= 1 for a, b in zip(after, rgb))
        result.update(status="material_color_applied" if success else "material_color_unverified",
                      mesh=mesh, material=material, frame=frame, before_rgb=before, after_rgb=after)
        return result
    finally:
        g.SetTime(old_time)
        g.ForceViewportUpdate()


def collect(spec,policy,window=None,mode="review"):
    """Native UI thread; summary is read-only; prepare_project explicitly opens a canonical part."""
    if mode not in MATERIAL_MODES + (RENDER_MODE, LOCATION_MODE, "export_location_cast", "export_location_props", LOCATION_MERGE_MODE, LOCATION_STAGE_MODE, "capture_selection_anchor","inspect_external_motion_converter","open_external_motion_converter","inspect_external_motion_dialog","inspect_angelo_room","export_angelo_room","export_angelo_cast","summary","review","prepare_project","prepare_cast","prepare_sound","inspect_sound","audio_mix_probe","save_progress","save_as","prepare_pose_base","reload_story_tools","prepare_camera_sequence","sync_camera_switch","sync_actor_location","prepare_held_prop","prepare_static_prop","capture_review_stills","capture_projection_plate","refine_held_grip","prepare_expressions_lighting","prepare_lipsync","adjust_lighting"):raise ValueError("Invalid native audit mode")
    import RLPy as R
    from PySide2 import QtCore as C, QtWidgets as W
    G,S=R.RGlobal,R.RScene
    app=W.QApplication.instance()
    if mode=="inspect_external_motion_dialog":
        if not app or G.IsPlaying():raise RuntimeError("Project not idle")
        main=[w for w in app.topLevelWidgets() if w.isVisible() and w.windowTitle().startswith("iClone ")]
        if len(main)!=1:raise RuntimeError("Exact iClone window unavailable")
        target=_exact_part(Path(__file__).resolve().parents[2],spec,R,main[0])
        def name(q):
            return [(k.text(),k.isEnabled()) for k in q.findChildren(W.QAbstractButton) if k.isVisible()]
        dialogs=[w for w in app.allWidgets() if w.isVisible() and isinstance(w,W.QDialog)]
        return {"status":"converter_dialog_inspected","project":str(target),
                "dialogs":[{"title":w.windowTitle(),"buttons":name(w),
                            "profiles":[(c.objectName(),c.currentText()) for c in w.findChildren(W.QComboBox) if c.isVisible()]}
                           for w in dialogs if any(x in w.windowTitle().lower() for x in ("import","motion","convert")) or any("convert" in t.lower() for t,_ in name(w))],
                "active_modal":app.activeModalWidget().windowTitle() if app.activeModalWidget() else "",
                "qa_pass":False,"scene_changed":False}
    if not app or G.IsPlaying() or app.activeModalWidget():raise RuntimeError("Stop timeline/close modal before audit")
    if window is None:
        window=next((w for w in app.topLevelWidgets() if w.isVisible() and w.windowTitle().startswith("iClone ")),None)
    if window is None:raise RuntimeError("No live iClone window")
    if mode=="export_angelo_cast":
        from btp import exporter
        root=Path(__file__).resolve().parents[2]
        project=_exact_part(root,spec,R,window)
        packet=spec["_scoped_angelo_cast"]
        base=(root/"deliverables"/spec["story"]).resolve()
        dst=(root/packet["folder"]).resolve()
        if base not in dst.parents or not dst.is_dir():raise ValueError("Exact existing same-story folder required")
        names=set(spec["cast"])
        if type(packet["actors"]) is not list or not 1<=len(packet["actors"])<=4:raise ValueError("Select 1–4 planned characters")
        native=list(S.GetAvatars());working=[]
        for i,row in enumerate(packet["actors"]):
            if set(row)!={"name","id"} or row["name"] not in names:raise ValueError("Unplanned actor")
            matches=[a for a in native if a.GetName()==row["name"] and str(a.GetID())==row["id"]]
            if len(matches)!=1:raise RuntimeError("Named live actor/ID changed")
            folder=dst/("actor_%02d"%i)
            if folder.exists():raise RuntimeError("Existing actor export preserved")
            working.append((row,matches[0],folder))
        if len({row["id"] for row,_,_ in working})!=len(working):raise ValueError("Duplicate actor")
        report=[]
        for row,avatar,folder in working:
            flag=R.RFileIO.CheckExportFbxHasLicense(avatar)
            if flag is not True:
                report.append({**row,"status":"not_export_licensed","native_license":str(flag)})
                continue
            folder.mkdir();p=folder/(row["name"]+".fbx")
            exp=exporter.Exporter(avatar,no_window=True)
            exp.set_avatar(avatar); exp.set_paths(str(p))
            exp.option_profile_data=True
            exp.option_hik_data=True
            exp.option_current_pose=False
            exp.option_current_animation=True
            exp.option_fps=R.RFps.Fps60
            exp.option_animation_only=False
            exp.option_t_pose=False
            exp.export_fbx()
            report.append({**row,"status":"exported" if p.is_file() and p.stat().st_size else "native_export_failed",
                "file":str(p),"files":[x.name for x in folder.iterdir()],"source":str(project)})
        return {"status":"cast_transfer_readback","project":str(project),"actors":report,"scene_changed":False}
    if mode in ("inspect_angelo_room","export_angelo_room"):
        root=Path(__file__).resolve().parents[2]
        project=_exact_part(root,spec,R,window)
        scoped_props=mode=="export_angelo_room" and "_scoped_angelo_props" in spec
        sheet=(spec["_scoped_angelo_props"] if scoped_props else spec.get("native_angelo_room")) or {}
        props=list(S.GetProps())
        if mode=="inspect_angelo_room":
            fps=G.GetFps()
            cams=[]
            for c in S.GetCameras():
                if c.GetName() not in ("Camera_6_Parents_Crib","Camera_4_Barami_Crib","Camera_7_Mother_Holding"):continue
                t=fps.IndexedFrameTime(2094 if c.GetName()=="Camera_6_Parents_Crib" else (1721 if c.GetName()=="Camera_4_Barami_Crib" else 2979))
                tr=R.RTransform();c.GetControl("Transform").GetValue(t,tr)
                cams.append({"name":c.GetName(),"position_cm":xyz(tr.T()),"q_xyzw":[float(getattr(tr.R(),n)) for n in "xyzw"],"focal_mm":float(c.GetFocalLength(t))})
            assets=[]
            for o in props:
                n=str(o.GetName())
                if not re.match(r"^(?:Wall|Floor|T5_C08|T5_Barami|Luxury_Glass_Display_Cabinet|Luxury_Side_sofa)",n):continue
                h,m,l=R.RVector3(),R.RVector3(),R.RVector3();o.GetBounds(h,m,l)
                assets.append({"name":n,"id":str(o.GetID()),"min_cm":xyz(l),"max_cm":xyz(h),"licensed":R.RFileIO.CheckExportFbxHasLicense(o) is True})
            return {"status":"angelo_room_inspected","project":str(project),"cameras":cams,"props":assets,"scene_changed":False}
        if set(sheet)!={"shot","camera","cut","objects","folder"}:raise ValueError("Exact Angelo room export plan required")
        sh,=[x for x in spec["shots"] if x["id"]==sheet["shot"] and (x.get("camera") if scoped_props else x.get("native_camera_name"))==sheet["camera"]]
        fps=G.GetFps()
        if [sheet["camera"],sheet["cut"]] not in [[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)]:
            raise RuntimeError("Live camera cut changed; no export")
        dest=(root/sheet["folder"]).resolve()
        base=(root/"deliverables"/spec["story"]).resolve()
        if base not in dest.parents or not dest.is_dir():raise ValueError("An exact existing same-story delivery folder is required")
        manifest=[]
        entries=sheet["objects"]
        if not isinstance(entries,list) or not 1<=len(entries)<=14 or len({x.get("id") for x in entries})!=len(entries):
            raise ValueError("Bounded distinct room asset identities are required")
        checks=[]
        for idx,x in enumerate(entries):
            if not isinstance(x,dict) or set(x)!={"id","name"} or not isinstance(x["name"],str) or not x["name"] or x["name"]=="Shadow Catcher":raise ValueError("Exact live prop identity required")
            if not scoped_props and not re.match(r"^(?:Wall|Floor|T5_C08|T5_Barami|Luxury_Glass_Display_Cabinet|Luxury_Side_sofa)",x["name"]):raise ValueError("Room asset scope required")
            matching=[o for o in props if str(o.GetID())==x["id"] and o.GetName()==x["name"]]
            if len(matching)!=1:raise RuntimeError("Room asset identity changed")
            o=matching[0]
            if R.RFileIO.CheckExportFbxHasLicense(o) is not True:
                manifest.append({"name":x["name"],"id":x["id"],"status":"not_export_licensed"})
                continue
            path=dest/("room_%02d.fbx"%idx)
            if path.exists():raise RuntimeError("Preserve existing room export")
            checks.append((x,o,path))
        opts=R.EExportFbxOptions_EmbedTexture|R.EExportFbxOptions_ExportPbrTextureAsImageInDiffuseLayer
        for x,o,path in checks:
            rc=R.RFileIO.ExportFbxFile(o,str(path),opts,R.EExportFbxOptions2__None,R.EExportFbxOptions3__None,
                                   R.EExportTextureSize_Original,R.EExportTextureFormat_Default,"")
            if rc!=R.RStatus.Success or not path.is_file() or not path.stat().st_size:
                manifest.append({"name":x["name"],"id":x["id"],"status":"native_export_failed","native_status":str(rc)})
                continue
            manifest.append({"name":x["name"],"id":x["id"],"status":"exported","file":str(path),"bytes":path.stat().st_size,"position_cm":xyz(o.WorldTransform().T())})
        cameras=[]
        if scoped_props:
            all_cams={cam.GetName():cam for cam in S.GetCameras()}
            for card in spec["shots"]:
                cam=all_cams.get(card.get("camera"))
                if cam is None:continue
                frames=card["frames"]
                if isinstance(frames,str):frames=[int(x) for x in frames.split()]
                samples=[]
                for frame in frames:
                    tm=fps.IndexedFrameTime(frame);tf=R.RTransform()
                    cam.GetControl("Transform").GetValue(tm,tf)
                    samples.append({"frame":frame,"position_cm":xyz(tf.T()),"quaternion_xyzw":[float(getattr(tf.R(),k)) for k in "xyzw"],"focal_mm":float(cam.GetFocalLength(tm))})
                cameras.append({"name":card["camera"],"samples":samples})
        return {"status":("angelo_props_exported" if scoped_props else "angelo_room_exported"),"project":str(project),"objects":manifest,"cameras":cameras,"scene_changed":False}
    if mode == "capture_selection_anchor":
        return capture_selection_anchor_native(Path(__file__).resolve().parents[2], spec, R, window)
    if mode in ("inspect_external_motion_converter","open_external_motion_converter"):
        target=_exact_part(Path(__file__).resolve().parents[2],spec,R,window)
        from shiboken2 import isValid, wrapInstance
        native_main=wrapInstance(int(R.RUi.GetMainWindow()), W.QMainWindow)
        if native_main is None or native_main.windowTitle()!=window.windowTitle():
            raise RuntimeError("Native main menu does not belong to the exact open project")
        window=native_main
        clean=lambda value:re.sub(r"[^a-z]","",str(value).lower().split("\\t",1)[0])
        menubar=window.menuBar()
        if app.activeModalWidget() or app.activePopupWidget():
            raise RuntimeError("Close the existing menu or dialog before inspecting the converter")
        # Keep each QAction/menu wrapper alive and resolve it only once. A stale
        # wrapper may still exist after iClone rebuilds its dynamically populated menus.
        def named_actions(container, names):
            return [a for a in container.actions() if isValid(a) and clean(a.text()) in names]
        def named_menus(owner, keys):
            rows=[]
            for a in named_actions(owner,keys):
                menu=a.menu()
                if menu is not None and isValid(menu) and menu not in rows:
                    rows.append(menu)
            return rows
        def unique(items, description):
            if len(items)!=1:
                raise RuntimeError("Expected one live %s; found %d" % (description,len(items)))
            return items[0]
        tops=[m for m in window.findChildren(W.QMenu) if isValid(m) and clean(m.title())=="file"]
        file_menu=unique(tops or named_menus(menubar,{"file"}),"File menu")
        file_action=unique(named_actions(menubar,{"file"}),"File menu bar action")
        anchor=menubar.actionGeometry(file_action).bottomLeft()
        file_menu.popup(menubar.mapToGlobal(anchor))
        opened=None
        try:
            imports=named_actions(file_menu,{"import"})
            import_action=unique(imports,"File > Import action")
            opened=import_action.menu()
            if opened is None or not isValid(opened):
                candidates=[m for m in file_menu.findChildren(W.QMenu)
                            if isValid(m) and clean(m.title())=="import"]
                opened=unique(candidates,"File > Import submenu")
            sub_anchor=file_menu.actionGeometry(import_action).topRight()
            opened.popup(file_menu.mapToGlobal(sub_anchor))
            found=named_actions(opened,{"convertexternalmotion","importexternalmotion"})
            actions=[{"name":a.text(),"enabled":a.isEnabled()} for a in found]
            if mode == "open_external_motion_converter":
                exact=unique([a for a in found if clean(a.text())=="convertexternalmotion" and a.isEnabled()],
                             "enabled Convert External Motion action")
                def trigger_converter():
                    # The callback runs after the registered watcher has returned.
                    # Never trigger a stale action, a moved scene or a newly opened modal.
                    if isValid(exact) and exact.isEnabled() and not G.IsPlaying() and not app.activeModalWidget():
                        try:
                            _exact_part(Path(__file__).resolve().parents[2],spec,R,window)
                        except RuntimeError:
                            return
                        exact.trigger()
                C.QTimer.singleShot(275,trigger_converter)
                return {"status":"converter_dialog_requested","project":str(target),"scene_changed":False,"qa_pass":False}
            return {"status":"converter_inspected","project":str(target),"actions":actions,"qa_pass":False,"scene_changed":False}
        finally:
            if opened is not None and isValid(opened):
                opened.hide()
            if isValid(file_menu):
                file_menu.hide()

    if mode in ("export_location_props","export_location_cast"):
        return export_location_props_native(Path(__file__).resolve().parents[2],spec,R,window,cast=mode=="export_location_cast")
    if mode == LOCATION_MODE:
        return inspect_location_sources_native(Path(__file__).resolve().parents[2], spec, R, window)
    if mode == LOCATION_STAGE_MODE:
        return stage_location_native(Path(__file__).resolve().parents[2], spec, R, window)
    if mode == LOCATION_MERGE_MODE:
        root = Path(__file__).resolve().parents[2]
        report = inspect_location_sources_native(root, spec, R, window)
        source = next((item for item in report["sources"] if item["name"] == spec["_merge_location"]), None)
        if source is None or source["name"] == spec["scene"]:
            raise ValueError("Select one planned location other than the current base location")
        actions = [item for item in merge_project_actions(window) if item.isEnabled()]
        if len(actions) != 1 or window.windowTitle().rstrip().endswith("*"):
            raise RuntimeError("Save the canonical part and verify the native Merge Project action first")
        names = (spec.get("native_location_objects") or {}).get(source["name"])
        if names is None:
            C.QTimer.singleShot(250, actions[0].trigger)
        else:
            if not isinstance(names, list) or not names or any(not isinstance(n, str) or not n.strip() for n in names) or len(set(names)) != len(names):
                raise ValueError("Location merge requires distinct exact source object names")
            schedule_location_merge(window, actions[0], names, C, W)
        return {"status": "merge_dialog_requested", "project": report["project"], "source": source,
                "planned_objects": names or [], "verified": False, "qa_pass": False}
    if mode == RENDER_MODE:
        import importlib.util
        import story_panel
        root = Path(__file__).resolve().parents[2]
        _exact_part(root, spec, R, window)
        source = root / "mcp_server/openplugin/story_panel.py"
        if Path(story_panel.__file__).resolve() != source or story_panel._PANEL is None:
            raise RuntimeError("Existing Story Pipeline panel unavailable")
        loader = importlib.util.spec_from_file_location("story_approved_render", source)
        module = importlib.util.module_from_spec(loader)
        loader.loader.exec_module(module)
        approval = spec["_render_approval"]
        from pathlib import Path as ProjectPath
        exact=_exact_part(root,spec,R,window)
        if str(exact)!=str(ProjectPath(approval["target"]["project"]).resolve(strict=True)):
            raise RuntimeError("Export target no longer matches the exact open part")
        render_target=approval["target"]
        # iClone changes the active playback markers when RenderVideo exports
        # a subset. Recover only the known dialogue subset of this exact part.
        if not render_target.get("preview") and not render_target.get("segment"):
            fps=G.GetFps(); T=fps.IndexedFrameTime
            actual=tuple(fps.RoundFrameIndex(t) for t in (G.GetStartTime(),G.GetEndTime()))
            dialogue=spec.get("native_dialogue_face") or []
            planned=(int(render_target["first"]),int(render_target["last"]))
            if dialogue and actual==(dialogue[0]["frames"][0],dialogue[-1]["frames"][1]) and actual!=planned:
                cuts=[(c.GetName(),int(i)) for c,i in S.GetSwitchCameraFrameIndexs(fps)]
                if G.IsPlaying() or cuts!=[tuple(x) for x in render_target["cuts"]]:
                    raise RuntimeError("Cannot restore full playback with mismatched live Switch cuts")
                G.SetStartTime(T(planned[0]));G.SetEndTime(T(planned[1]))
                preview_start=getattr(G,"SetPreviewStartTime",None)
                if callable(preview_start):preview_start(T(planned[0]))
                G.SetPreviewEndTime(T(planned[1]))
                G.SetTime(T(planned[0]));G.ForceViewportUpdate()
                if tuple(fps.RoundFrameIndex(t) for t in (G.GetStartTime(),G.GetEndTime()))!=planned:
                    raise RuntimeError("Full playback range did not read back")
        if not spec.get("_workspace_segment"):
            timing=_timed_audio_preflight(root,spec,R,window)
            if not timing.get("plan_compatible") or not timing.get("range_matches") or not timing.get("cut_alignment",{}).get("matches"):
                return {"status":"audio_timing_blocked","audio_timing":timing,"issues":timing.get("issues",[])+["Final Switcher and project range must match actual narration"],"verified":False,"qa_pass":False}
        if not render_target.get("preview") and not render_target.get("segment") and spec.get("native_stage",{}).get("reviewed_dialogue_expression_render") is True:
            applied=prepare_expressions_lighting_native(root,spec,R,window)
            if not all(any(max(row["weights"],default=0)>.40 for row in a["samples"]) for a in applied.get("expressions",[])) or not applied.get("expressions"):
                raise RuntimeError("Stronger dialogue expression keys did not read back")
        if approval["target"].get("preview")=="dialogue":
            result=_audio_aligned_dialogue_face(root,spec,R,window)
            if result["status"]!="dialogue_face_applied" or any(not x["mood_channels"] for x in result["shots"]):
                raise RuntimeError("Dialogue face key readback or expression channels unavailable")
        # Native WAV probing and choosing MP4 can dirty the project's render settings.
        # Apply the final preset before saving, not between the clean and final checks.
        module.prepare_render_preset(G,window,W)
        if window.windowTitle().rstrip().endswith("*"):
            saved=save_progress_native(root,spec,R,window)
            if not saved.get("verified"):raise RuntimeError("Could not save the canonical MP4 settings")
        return module.Panel.render_live_video(story_panel._PANEL, approval=approval)
    if mode in MATERIAL_MODES:
        return material_color_native(Path(__file__).resolve().parents[2], spec, R, window, mode)
    native_setup={"prepare_project":open_prepared_project,"prepare_cast":prepare_cast_native,
                  "prepare_sound":prepare_sound_native,"inspect_sound":inspect_sound_native,"audio_mix_probe":audio_mix_probe_native,"save_progress":save_progress_native,"save_as":save_as_native,"prepare_pose_base":prepare_pose_base_native,"reload_story_tools":reload_story_tools_native,"prepare_camera_sequence":prepare_camera_sequence_native,"sync_camera_switch":sync_camera_switch_native,"sync_actor_location":sync_actor_location_native,"prepare_held_prop":prepare_held_prop_native,"prepare_static_prop":prepare_static_prop_native,"capture_review_stills":capture_review_stills_native,"capture_projection_plate":capture_projection_plate_native,"refine_held_grip":refine_held_grip_native,"prepare_expressions_lighting":prepare_expressions_lighting_native,"prepare_lipsync":prepare_lipsync_native,"adjust_lighting":adjust_lighting_native}
    if mode in native_setup:
        root=Path(__file__).resolve().parents[2]
        # Existing isolated-segment audio contracts are unchanged.
        timed=("prepare_pose_base","sync_actor_location","prepare_camera_sequence","sync_camera_switch",
               "prepare_lipsync","prepare_held_prop","refine_held_grip","prepare_static_prop","prepare_expressions_lighting")
        if mode in timed and not spec.get("_workspace_segment"):
            timing=_timed_audio_preflight(root,spec,R,window)
            if not timing.get("plan_compatible"):
                return {"status":"audio_timing_blocked","audio_timing":timing,"issues":timing["issues"],
                        "verified":False,"qa_pass":False}
            return {**native_setup[mode](root,spec,R,window),"audio_timing":timing}
        return native_setup[mode](root,spec,R,window)
    title=window.windowTitle()
    expected=PureWindowsPath(str(spec.get("project",""))).name
    actual=re.sub(r"^iClone(?:\s+\d+)?\s*[-\u2013\u2014]\s*","",title.rstrip(" *"),flags=re.I)
    if not expected or PureWindowsPath(actual).name.casefold()!=expected.casefold():raise RuntimeError("Live project title does not match requested part")
    fps=G.GetFps(); tick=int(fps.TickPerFrame());rate=6000./tick
    if abs(rate-float(spec.get("fps") or 60))>.05:raise RuntimeError("Timeline FPS differs")
    T=lambda f:fps.IndexedFrameTime(int(f))
    fr=lambda t:round(t.ToFloat()/tick,4)
    shots=spec.get("shots") or []
    if not shots:raise ValueError("No storyboard shots")
    if mode=="review" and max(s["frames"][1] for s in shots)>fps.RoundFrameIndex(G.GetEndTime()):raise RuntimeError("Storyboard exceeds live timeline")
    def clips(c):
        rows=[]
        for i in range(c.GetClipCount()):
            cl=c.GetClip(i);start=fr(cl.ClipTimeToSceneTime(T(0)));length=fr(cl.GetClipLength())
            if length<=.01:continue
            rows.append(dict(name=str(cl.GetRtsLayerControlName() or cl.GetRtsClipControlName() or ""),start=start,end=round(start+length,4),speed=round(float(cl.GetSpeed()),6),transition=fr(cl.GetTransitionRange()),transition_data=[fr(x) for x in cl.GetTransitionData()]))
        return sorted(rows,key=lambda x:x["start"])
    actors={};objects={}
    for a in S.GetAvatars():
        name=a.GetName()
        if name in actors:raise RuntimeError("Duplicate avatar name: "+name)
        sk,fc=a.GetSkeletonComponent(),a.GetFaceComponent()
        if not sk or not fc:actors[name]={"id":a.GetID(),"error":"Skeleton/Face unavailable"};continue
        ns=list(fc.GetExpressionNames(""))
        names=sorted(n for n in ns if n.startswith(("Head_Turn_","Eye_Blink_","Eye_Look_","Brow_","Mouth_Smile_","Mouth_Corner_Pull_","Mouth_Press_","Mouth_Mouth_Press_","Eye_Squint_")))
        bones={b.GetName().replace("CC_Base_",""):b for b in sk.GetSkinBones()}
        actors[name]={"id":a.GetID(),"body":clips(sk),"face":clips(fc),"blink":fc.GetAutoBlinkName(),"channels":names}
        objects[name]=(a,fc,bones,names)
    if mode=="summary":
        cam=S.GetCurrentCamera()
        timing=_timed_audio_preflight(Path(__file__).resolve().parents[2],spec,R,window) if spec.get("_check_audio_timing") else None
        return {"story":spec["story"],"part":spec["part"],"title":title,"fps":rate,"audio_timing":timing,
                "reported_project_path":str(R.RApplication.GetCurrentProjectPath()),
                "mode":"summary","actors":actors,
                "cuts":[[c.GetName(),int(f)] for c,f in S.GetSwitchCameraFrameIndexs(fps)],
                "camera":cam.GetName() if cam else None,
                "timeline":[fps.RoundFrameIndex(G.GetStartTime()),fps.RoundFrameIndex(G.GetEndTime())],
                "frame":fps.RoundFrameIndex(G.GetTime()),"read_only":True,
                "playback_performed":False}
    if not actors:raise RuntimeError("No avatars")
    old=G.GetTime();samples={};fs=set()
    for s in shots:
        a,b=s["frames"]
        fs.update(round(a+(b-a)*i/8) for i in range(9))
        # All actors are still observed at the sampled frames.
        # Extra boundary seeks follow the planned visible cast, not unrelated clips.
        planned={e.get("actor") for e in (s.get("acting") or []) if isinstance(e,dict)}
        for name,actor in actors.items():
            if planned and name not in planned:continue
            for kind in ("body","face"):
                for c in actor.get(kind,[]):
                    for v in (round(c["start"]),round(c["end"])):
                        if a<=v<=b:fs.update(f for f in (v-1,v,v+1) if a<=f<=b)
    if len(fs)>1200:raise RuntimeError("Audit range too large; inspect smaller part")
    try:
        for f in sorted(fs):
            if G.IsPlaying() or app.activeModalWidget() or window.windowTitle()!=title:raise RuntimeError("Scene changed during audit")
            G.SetTime(T(f));G.ForceViewportUpdate()
            loop=C.QEventLoop();C.QTimer.singleShot(65,loop.quit);loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
            if G.IsPlaying() or app.activeModalWidget() or window.windowTitle()!=title or fps.RoundFrameIndex(G.GetTime())!=f:raise RuntimeError("Timeline changed during audit")
            row={}
            for name,(a,fc,bones,ns) in objects.items():
                try:
                    h=bones["Head"].WorldTransform();q=h.R()
                    w=list(fc.GetExpressionWeights(T(f),ns))
                    if len(w)!=len(ns):raise ValueError("Incomplete weight readback")
                    row[name]={"root":xyz(a.WorldTransform().T()),"head":xyz(h.T()),"q":[round(float(getattr(q,k)),5) for k in "xyzw"],"weights":dict(zip(ns,(round(float(x),4) for x in w))),"visible_flag":bool(a.IsVisible(T(f)))}
                    for k in ("Hip","L_Hand","R_Hand","L_Foot","R_Foot"):
                        if k in bones:row[name][k]=xyz(bones[k].WorldTransform().T())
                except Exception as err:row[name]={"error":str(err)}
            cam=S.GetCurrentCamera()
            cam_data={}
            if cam:
                ct=cam.WorldTransform();q=ct.R()
                cam_data={"position":xyz(ct.T()),"q":[round(float(getattr(q,k)),6) for k in "xyzw"],"focal_mm":round(float(cam.GetFocalLength(T(f))),4),"dof":bool(cam.GetDOFData().GetEnable())}
            samples[str(f)]={"camera":cam.GetName() if cam else None,"camera_data":cam_data,"actors":row}
            if cam and any(f==round(sum(sh["frames"])/2) and sh["id"]==cam.GetName() for sh in shots):
                folder=Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio"/"snapgen_data"/"ic8_jobs"
                still=folder/("review_"+uuid.uuid4().hex+".png")
                G.RenderImage(str(still))
                if still.is_file() and still.stat().st_size>100:
                    samples[str(f)]["inspection_still"]=str(still)
    finally:
        if not G.IsPlaying() and window.windowTitle()==title:G.SetTime(old);G.ForceViewportUpdate()
    playback=native_playback(G,S,C,app,window,title,T,rate,shots,objects,actors)
    return {"story":spec["story"],"part":spec["part"],"title":title,"fps":rate,"policy_hash":digest(policy),"actors":actors,"samples":samples,"playback":playback,"read_only":True}

def clip_checks(clips,a,b,fps,kind,policy,pose=False):
    ordered=sorted(clips,key=lambda c:c["start"])
    chosen=[c for c in ordered if c["end"]>a and c["start"]<=b]
    errors=[];joins=[];lo,hi=policy[kind+"_speed"];bridges=[]
    max_gap=policy["gap_bounds_seconds"][1]*fps
    for c in chosen:
        if kind=="body" and pose and c["name"]=="Default":continue
        if not lo-.001<=c["speed"]<=hi+.001:
            errors.append({"check":kind+"_speed","clip":c["name"],"frame":c["start"],"actual":c["speed"],"expected":[lo,hi]})
    for prev,nxt in zip(ordered,ordered[1:]):
        gap=nxt["start"]-prev["end"]
        # Clip boundaries and transitions can intersect the shot even when
        # neither endpoint equals the evaluated camera cut.
        td=prev.get("transition_data") or [];nd=nxt.get("transition_data") or []
        # RLPy transition data: outgoing duration/offset at [2:4],
        # incoming duration/offset at [0:2]. Reject intersecting envelopes
        # rather than requiring both of them to be explicitly present.
        out_start=prev["end"]+(td[3] if len(td)==4 else 0.0)
        out_end=out_start+max(0.0,td[2] if len(td)==4 else 0.0)
        in_duration=max(0.0,nd[0] if len(nd)==4 else nxt["transition"])
        in_end=nxt["start"]+(nd[1] if len(nd)==4 else 0.0)
        in_start=in_end-in_duration
        join_start=min(prev["end"],nxt["start"],out_start,in_start)
        join_end=max(prev["end"],nxt["start"],out_end,in_end)
        if join_start>b+1 or join_end<a-1 or (gap>max_gap+1 and prev not in chosen and nxt not in chosen):
            continue
        clip_overlap=max(0.0,-gap)
        fade_overlap=max(0.0,min(out_end,in_end)-max(out_start,in_start))
        out_into_next=max(0.0,out_end-nxt["start"]) if out_end>out_start else 0.0
        paired=(clip_overlap<=.01 and fade_overlap>.01
                and abs(out_start-in_start)<=1.01 and abs(out_end-in_end)<=1.01)
        competing=clip_overlap>.01 or (not paired and max(fade_overlap,out_into_next)>.01)
        # An incoming transition covering the actual gap, without a competing
        # explicit tail and without extending into the preceding clip, is valid.
        bridge=(gap>.01 and not competing and (paired or abs(in_start-prev["end"])<=1.01)
                and abs(in_end-nxt["start"])<=1.01 and in_duration>0)
        join={"previous":prev["name"],"next":nxt["name"],"frame":nxt["start"],
              "gap_frames":round(gap,4),"transition_frames":nxt["transition"],
              "front_transition_data":td,"back_transition_data":nd,
              "clip_overlap_frames":round(clip_overlap,4),"fade_overlap_frames":round(fade_overlap,4),
              "outgoing_into_next_frames":round(out_into_next,4),"competing_overlap":competing,
              "paired_x":paired,"one_sided_bridge":bridge and not paired}
        joins.append(join)
        if competing:errors.append({"check":kind+"_transition_conflict","actual":join})
        elif bridge:bridges.append((prev["end"],nxt["start"]))
        elif gap>1.01:errors.append({"check":kind+"_transition_gap","actual":join})
    if chosen:
        # Also catch nested overlaps where the conflicting clips are not
        # adjacent in start-time order.
        longest=chosen[0]
        seen_pairs={(j["previous"],j["next"],j["frame"]) for j in joins if j["competing_overlap"]}
        for cur in chosen[1:]:
            overlap=min(longest["end"],cur["end"],b+1)-max(longest["start"],cur["start"],a)
            if overlap>.01 and (longest["name"],cur["name"],cur["start"]) not in seen_pairs:
                errors.append({"check":kind+"_transition_conflict","actual":{"previous":longest["name"],
                    "next":cur["name"],"frame":cur["start"],"overlap_in_shot_frames":round(overlap,4)}})
            if cur["end"]>longest["end"]:longest=cur
        # A validated bridge, not a naked gap, can cover the edge of a shot.
        spans=sorted([(c["start"],c["end"]) for c in chosen]+bridges)
        end=float(a)
        for start,stop in spans:
            if stop<a:continue
            if start>end+1.01:break
            end=max(end,stop)
        if end<b-.01:
            errors.append({"check":kind+"_coverage","actual_until":end,"expected":[a,b]})
    return chosen,joins,errors


def entry_motion_checks(clips,shot,actor_plan,fps,kind,policy):
    """A cut must open on established motion. Don't move actual shot/clip data."""
    cut=shot["frames"][0]
    if cut==0 or actor_plan.get("visible") is False:return []
    # Deliberate movement after a cut is distinct from preparing an entrance
    # pose. Require a documented absolute frame and script reason.
    beats=actor_plan.get("intentional_on_camera_motion",[]) or []
    intentional={b.get("frame") for b in beats if isinstance(b,dict)
                 and type(b.get("frame")) is int and isinstance(b.get("reason"),str)
                 and b["reason"].strip() and b.get("kind")==kind}
    preroll=math.ceil(policy["entry_preroll_seconds"]*fps-1e-9)
    watch=math.ceil(policy["entry_late_watch_seconds"]*fps-1e-9)
    earliest=max(0,cut-preroll)
    result=[]
    for c in clips:
        start=c["start"]
        if (kind=="body" and c.get("name")=="Default") or c["end"]<=cut:
            continue
        if earliest+.01<start<=cut+watch+.01 and not any(abs(start-f)<.51 for f in intentional):
            _,joins,_=clip_checks(clips,max(0,earliest-1),cut+watch,fps,kind,policy) if c.get("transition_data") else ([],[],[])
            td=c.get("transition_data") or []
            if len(td)==4 and any(q["paired_x"] and abs(q["frame"]-start)<.51 for q in joins) and start+td[1]-td[0]<=earliest+.51 and start+td[1]<=cut+.51:
                continue
            result.append({"check":kind+"_entry_needs_preroll","cut_frame":cut,
                           "clip":c.get("name"),"clip_start_frame":start,"start_by_frame":earliest,
                           "detail":"Establish the arriving pose before the cut, or document a deliberate on-camera beat. "
                                    "Never move the Switch or begin competing fades. Inspect the previous and first visible frames."})
    return result


def angle(a,b):
    na=math.sqrt(sum(x*x for x in a));nb=math.sqrt(sum(x*x for x in b))
    if not na or not nb:return 0.
    return math.degrees(2*math.acos(min(1.,abs(sum(x*y for x,y in zip(a,b))/(na*nb)))))

def _local(p,root):
    return [a-b for a,b in zip(p,root)]

def _view(p,camera):
    # Unit camera-relative bearing; works independently of camera axis convention.
    v=_local(p,camera["position"]);q=camera["q"]
    n=math.sqrt(sum(x*x for x in q))
    if not n:raise ValueError("Invalid camera quaternion")
    x,y,z,w=[x/n for x in q]
    # Inverse quaternion rotation.
    u=(-x,-y,-z)
    cross=lambda a,b:[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    t=[2*x for x in cross(u,v)];a=cross(u,t)
    return [v[i]+w*t[i]+a[i] for i in range(3)]

def _bearing(a,b):
    n=math.sqrt(sum(x*x for x in a)*sum(x*x for x in b))
    if not n:raise ValueError("Invalid camera-relative position")
    return math.degrees(math.acos(max(-1.,min(1.,sum(x*y for x,y in zip(a,b))/n))))

def continuity_checks(shot,fps,policy,playback,actors):
    """Mandatory measured continuity check; visual review remains separate."""
    a,b=shot["frames"];sid=shot["id"];c=policy["continuity"]
    issues=[];metrics={};worst={}
    def issue(check,**detail):issues.append({"check":check,**detail})
    rows=[x for x in playback.get("samples",[]) if a<=x.get("f",-1)<=b]
    if playback.get("schema")!="native_playback_v1" or not playback.get("actual_play") or not playback.get("complete") or not rows:
        issue("playback_evidence_missing",detail="Current actual playback receipt incomplete; no PASS")
    fs=[x["f"] for x in rows]
    minfps=min(fps,c["minimum_sample_fps"]);allowed=max(1,math.ceil(fps/minfps))
    gaps=[y-x for x,y in zip(fs,fs[1:])]
    observed=(len(fs)-1)*fps/max(1,fs[-1]-fs[0]) if len(fs)>1 else 0.
    metrics["sample_fps"]=round(observed,2);metrics["max_frame_gap"]=max(gaps,default=None);metrics["samples"]=len(rows)
    actual=[x for x in rows if x.get("playing") is True]
    elapsed=[x.get("elapsed") for x in rows]
    if (not fs or fs[0]>a+allowed or fs[-1]<b-allowed or any(d<=0 or d>allowed for d in gaps)
            or len(rows)>1 and observed<minfps-.25 or not actual or any(not isinstance(t,(int,float)) or not math.isfinite(t) for t in elapsed)
            or any(y<=x for x,y in zip(elapsed,elapsed[1:]))):
        issue("playback_sampling_insufficient",frames=[a,b],actual_range=[fs[0],fs[-1]] if fs else None,actual_fps=round(observed,2),required_fps=minfps,max_frame_gap=max(gaps,default=None))
    if not rows:return issues,metrics
    camera_name=shot.get("native_camera_name") or sid
    if any(x.get("camera")!=camera_name for x in rows):issue("playback_camera_switch",expected=camera_name)
    def rate(key,actor,frame_pair,value,limit):
        if not math.isfinite(value):raise ValueError("Nonfinite trajectory")
        k=(actor,key)
        if k not in worst or value>worst[k]["actual"]:
            worst[k]={"check":key,"actor":actor,"frames":list(frame_pair),"actual":round(value,3),"review_threshold":limit}
    camera_data=[x.get("camera_data") or {} for x in rows]
    valid_camera=all(all(k in x for k in ("position","q","focal_mm","dof")) for x in camera_data)
    if not valid_camera:issue("camera_motion_readback_missing")
    else:
        try:
            move=shot.get("move")
            actual_move=math.dist(camera_data[0]["position"],camera_data[-1]["position"])
            path_len=sum(math.dist(x["position"],y["position"]) for x,y in zip(camera_data,camera_data[1:]))
            metrics.update(camera_move_cm=round(actual_move,3),camera_path_cm=round(path_len,3))
            if isinstance(move,bool) or not isinstance(move,(int,float)) or move<0 or not math.isfinite(move):
                issue("camera_motion_plan",detail="Specify intended move distance in cm, 0 for locked shot")
            elif abs(actual_move-move)>max(c["camera_move_tolerance_cm"],move*c["camera_move_tolerance_ratio"]) or (move==0 and path_len>c["camera_move_tolerance_cm"]):
                issue("camera_motion_distance",expected_cm=move,actual_cm=round(actual_move,3),path_cm=round(path_len,3))
            dof=shot.get("dof")
            if not isinstance(dof,dict) or type(dof.get("enabled")) is not bool or any(x["dof"]!=dof["enabled"] for x in camera_data):issue("camera_dof_playback")
            focal_keys=shot.get("focal_keys")
            focal_samples=[(f,data["focal_mm"]) for f,data in zip(fs,camera_data)]
            if focal_keys is None:
                if shot.get("focal") is None or any(not math.isfinite(mm) or abs(mm-float(shot["focal"]))>.25 for _,mm in focal_samples):
                    issue("camera_focal_playback")
            else:
                keys=[(key["frame"],float(key["mm"])) for key in focal_keys]
                if (len(keys)<2 or keys[0][0]!=a or keys[-1][0]!=b
                        or any(type(f) is not int or not math.isfinite(mm) or mm<=0 for f,mm in keys)
                        or any(right[0]<=left[0] for left,right in zip(keys,keys[1:]))):
                    issue("camera_focal_plan",detail="Focal keys must be ordered and cover the whole shot")
                else:
                    for f,mm in keys:
                        if not fs[0]<=f<=fs[-1] and not (abs(f-fs[0])<=allowed or abs(f-fs[-1])<=allowed):
                            continue  # Missing playback is already reported above.
                        nearest=min(focal_samples,key=lambda sample:abs(sample[0]-f))
                        if abs(nearest[0]-f)<=allowed and (not math.isfinite(nearest[1]) or abs(nearest[1]-mm)>.25):
                            issue("camera_focal_playback",frame=f,expected_mm=mm,actual_mm=nearest[1])
                    for (start,left),(end,right) in zip(keys,keys[1:]):
                        segment=[(f,mm) for f,mm in focal_samples if start<=f<=end]
                        direction=1 if right>=left else -1
                        if (any(not math.isfinite(mm) or mm<min(left,right)-.25 or mm>max(left,right)+.25 for _,mm in segment)
                                or any(direction*(m2-m1)<-.25 for (_,m1),(_,m2) in zip(segment,segment[1:]))):
                            issue("camera_focal_playback",frames=[start,end],expected_mm=[left,right])
            for x,y,ca,cb in zip(rows,rows[1:],camera_data,camera_data[1:]):
                dt=(y["f"]-x["f"])/fps
                if dt<=0:continue
                f=(x["f"],y["f"])
                rate("camera_position_pop","camera",f,math.dist(ca["position"],cb["position"])/dt,c["camera_cm_s_review"])
                rate("camera_rotation_pop","camera",f,angle(ca["q"],cb["q"])/dt,c["camera_deg_s_review"])
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as e:issue("camera_motion_invalid",detail=str(e))
    for e in shot.get("acting") or []:
        if not isinstance(e,dict):continue
        name=e.get("actor");planned=actors.get(name,{})
        if not str(e.get("action","")).strip() or type(e.get("travel")) is not bool:
            issue("storyboard_action_plan",actor=name,detail="Describe actual storyboard action and travel true/false; pose is not a substitute for walking")
        elif e["travel"] and e.get("body_mode")!="motion":issue("storyboard_action_mode",actor=name,expected="travel motion",actual=e.get("body_mode"))
        ss=[x.get("actors",{}).get(name,{}) for x in rows]
        keys=("id","root","root_q","head","q","Hip","L_Hand","R_Hand","L_Foot","R_Foot")
        if not all(all(k in x for k in keys) for x in ss):
            issue("actor_motion_readback_missing",actor=name);continue
        if any(x["id"]!=planned.get("id") for x in ss):issue("actor_identity_switch",actor=name)
        if any(x.get("visible_flag")!=ss[0].get("visible_flag") for x in ss) and not e.get("planned_visibility_change"):
            issue("actor_visibility_switch",actor=name)
        travel=max(math.dist(ss[0]["root"],x["root"]) for x in ss)
        # Some clips move the hip without changing the object transform.
        travel=max(travel,max(math.dist(ss[0]["Hip"],x["Hip"]) for x in ss))
        metrics.setdefault("actors",{})[name]={"travel_cm":round(travel,3)}
        if e.get("travel") is True and travel<c["min_travel_cm"]:issue("storyboard_action_frozen",actor=name,actual_cm=round(travel,3),minimum_cm=c["min_travel_cm"])
        for i,(x,y) in enumerate(zip(ss,ss[1:])):
            f=(fs[i],fs[i+1]);dt=(f[1]-f[0])/fps
            if dt<=0:continue
            try:
                rate("head_motion_pop",name,f,angle(x["q"],y["q"])/dt,c["head_deg_s_review"])
                rate("root_motion_pop",name,f,math.dist(x["root"],y["root"])/dt,c["root_cm_s_review"])
                for k,limit in (("Hip","local_hip_cm_s_review"),("L_Hand","local_hand_cm_s_review"),("R_Hand","local_hand_cm_s_review"),("L_Foot","local_foot_cm_s_review"),("R_Foot","local_foot_cm_s_review")):
                    rate(k+"_motion_pop",name,f,math.dist(_local(x[k],x["root"]),_local(y[k],y["root"]))/dt,c[limit])
                if valid_camera:rate("camera_relative_pop",name,f,_bearing(_view(x["head"],camera_data[i]),_view(y["head"],camera_data[i+1]))/dt,c["view_deg_s_review"])
            except (ValueError,KeyError,TypeError,ZeroDivisionError) as err:issue("actor_motion_invalid",actor=name,frames=list(f),detail=str(err));break
    # These are review flags, not a claim that every fast deliberate gesture is a defect.
    for v in worst.values():
        if v["actual"]>v["review_threshold"]:issues.append(v)
    metrics["peaks"]=list(worst.values())
    return issues,metrics


def proof(record,root,shot,actor,check,revision):
    """Use the existing review record, not a parallel approval database."""
    allowed=[Path(root).resolve()]
    if os.getenv("LOCALAPPDATA"):allowed.append((Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio/snapgen_data/ic8_jobs").resolve())
    for row in (record or {}).get("live_checks",[]) + [p for r in (record or {}).get("rows",[]) for p in r.get("live_checks",[])]:
        if not isinstance(row,dict) or (row.get("shot"),row.get("actor"),row.get("check"),row.get("fingerprint"),row.get("result"))!=(shot,actor,check,revision,"pass"):continue
        if not str(row.get("observation","")).strip():continue
        try:
            p=Path(row["evidence"]);p=(p if p.is_absolute() else Path(root)/p).resolve(strict=True)
            if any(r in p.parents for r in allowed) and p.is_file() and p.stat().st_size>0 and hashlib.sha256(p.read_bytes()).hexdigest()==row.get("evidence_sha256"):return True
        except (KeyError,ValueError,TypeError,OSError):pass
    return False

def evaluate(spec,policy,snapshot,record,root):
    if snapshot.get("story")!=spec.get("story") or str(snapshot.get("part"))!=str(spec.get("part")) or snapshot.get("policy_hash")!=digest(policy):raise ValueError("Audit identity/policy mismatch")
    fps=float(snapshot["fps"]);actors=snapshot["actors"];results=[]
    for shot in spec.get("shots") or []:
        sid=shot["id"];a,b=shot["frames"]
        samples={k:v for k,v in snapshot["samples"].items() if a<=int(k)<=b}
        # Independent shot fingerprint: only tracks intersecting this shot and its actual samples.
        scoped={n:{**{k:v for k,v in x.items() if k not in ("body","face")} ,**{kind:[c for c in x.get(kind,[]) if c["end"]>a-policy["gap_bounds_seconds"][1]*fps and c["start"]<=b+policy["gap_bounds_seconds"][1]*fps+1] for kind in ("body","face")}} for n,x in actors.items()}
        rev=digest({"shot":shot,"policy":policy,"tracks":scoped,"samples":samples})
        issues=[];measured=[]
        plan=shot.get("acting")
        if not has_cast_plan(shot):
            issues.append({"check":"shot_cast_plan","detail":"Need exact visible actor names, body mode, face requirements, emotion channels and Look At from storyboard, or an empty cast with no_cast_reason"})
            plan=[]
        seen=set()
        for entry in plan:
            name=entry.get("actor") if isinstance(entry,dict) else None
            if not isinstance(name,str) or not name or name in seen:issues.append({"check":"shot_cast_plan","detail":"Invalid or duplicate actor"});continue
            seen.add(name);actor=actors.get(name,{})
            if not actor or actor.get("error"):issues.append({"actor":name,"check":"actor_missing"});continue
            errs=[];m={"actor":name}
            mode=entry.get("body_mode");face=entry.get("face_required")
            if mode not in ("pose","motion"):errs.append({"check":"body_mode"})
            for kind in ("body","face"):
                chosen,joins,fail=clip_checks(actor.get(kind,[]),a,b,fps,kind,policy,pose=mode=="pose")
                m[kind+"_clips"]=chosen;m[kind+"_joins"]=joins
                required=mode=="motion" if kind=="body" else face is True
                if required and not chosen:errs.append({"check":kind+"_missing"})
                if required or chosen:errs.extend(fail)
                errs.extend(entry_motion_checks(actor.get(kind,[]),shot,entry,fps,kind,policy))
                if joins and not proof(record,root,sid,name,kind+"_transition_playback",rev):errs.append({"check":kind+"_transition_playback","detail":"Need native timeline and same-camera playback without a pose jump or competing overlap"})
            if mode=="pose" and not proof(record,root,sid,name,"pose",rev):errs.append({"check":"pose_review"})
            good=[v["actors"].get(name,{}) for v in samples.values()]
            good=[v for v in good if "q" in v and "weights" in v]
            if len(good)!=len(samples) or len(good)<2:errs.append({"check":"native_samples"})
            if face is True:
                m["blink"]=actor.get("blink")
                if m["blink"]!=policy["blink"]:errs.append({"check":"blink","actual":m["blink"],"expected":policy["blink"]})
                m["head_degrees"]=round(max((angle(good[0]["q"],x["q"]) for x in good),default=0),3)
                if m["head_degrees"]<.25:errs.append({"check":"head_motion","actual_degrees":m["head_degrees"]})
                m["blink_peak"]=max((max(x["weights"].get("Eye_Blink_L",0),x["weights"].get("Eye_Blink_R",0)) for x in good),default=0)
                m["head_weights"]={k:max((x["weights"].get(k,0) for x in good),default=0) for k in ("Head_Turn_Down","Head_Turn_Up")}
                channels=entry.get("emotion_channels")
                if not isinstance(channels,list) or not channels or any(k not in actor.get("channels",[]) for k in channels):errs.append({"check":"emotion_plan"})
                else:
                    m["emotion_peaks"]={k:max((abs(x["weights"].get(k,0)) for x in good),default=0) for k in channels}
                    if max(m["emotion_peaks"].values(),default=0)<.01:errs.append({"check":"emotion_weights"})
                for check in ("motion_face_source","face_key_layer","head_nod_timing","blink_keys"):
                    if not proof(record,root,sid,name,check,rev):errs.append({"check":check,"detail":"Need native Timeline evidence; combined expression weights are not proof of separate layer/timing"})
            elif face is not False or not entry.get("face_exclusion_reason"):errs.append({"check":"face_visibility"})
            if "look_at" not in entry:errs.append({"check":"look_at_plan"})
            elif entry["look_at"] is not None:
                if not isinstance(entry["look_at"],str) or not entry["look_at"].strip():errs.append({"check":"look_at_plan"})
                if not proof(record,root,sid,name,"look_at_target_and_release",rev):errs.append({"check":"look_at","expected":entry["look_at"],"detail":"Native UI target/range/weight/Set Free required; RLPy target getter unavailable"})
            elif not entry.get("look_at_exclusion_reason"):errs.append({"check":"look_at_plan"})
            if not proof(record,root,sid,name,"shot_playback",rev):errs.append({"check":"shot_playback"})
            m["issues"]=errs;m["status"]="fail" if errs else "pass";measured.append(m)
            issues.extend(dict(x,actor=name) for x in errs)
        candidates=[]
        # Show actual observations even if actor plan is incomplete; do not label off-camera actors as definite failures.
        for name,actor in actors.items():
            if name in seen:continue
            for kind in ("body","face"):
                c,j,e=clip_checks(actor.get(kind,[]),a,b,fps,kind,policy)
                if c:candidates.append({"actor":name,"kind":kind,"clips":c,"joins":j,"potential_issues":e})
        if not proof(record,root,sid,"*","cast_visual",rev):issues.append({"check":"cast_visual","detail":"Verify all visible actors against storyboard; visibility flag alone is not proof"})
        camera_name=shot.get("native_camera_name") or sid
        if not samples or any(v.get("camera")!=camera_name for v in samples.values()):issues.append({"check":"camera_switch","expected":camera_name,"actual":sorted({str(v.get("camera")) for v in samples.values()})})
        continuity,continuity_metrics=continuity_checks(shot,fps,policy,snapshot.get("playback") or {},actors)
        issues.extend(continuity)
        results.append({"shot":sid,"frames":[a,b],"fingerprint":rev,"status":"fail" if issues else "pass","actors":measured,"unmapped_tracks":candidates,"issues":issues,"continuity_issues":continuity,"continuity_metrics":continuity_metrics,"sample_count":len(samples)})
    return {"verified":bool(results) and all(x["status"]=="pass" for x in results),"shots":results,"sample_count":len(snapshot["samples"]),"snapshot_fingerprint":digest(snapshot),"actual_tracks":actors,"limitations":["Native Face Key layer, source clip name, blink timing, Look At target and visual playback require evidence from actual UI. Samples do not prove continuous motion/audio."]}

def request_live(root,spec,policy,timeout=None,mode="review"):
    """Run one fixed existing watcher job; project preparation is explicit, review alone plays the timeline."""
    if mode not in MATERIAL_MODES + (RENDER_MODE, LOCATION_MODE, "export_location_cast", "export_location_props", LOCATION_MERGE_MODE, LOCATION_STAGE_MODE, "capture_selection_anchor","inspect_external_motion_converter","open_external_motion_converter","inspect_external_motion_dialog","inspect_angelo_room","export_angelo_room","export_angelo_cast","summary","review","prepare_project","prepare_cast","prepare_sound","inspect_sound","audio_mix_probe","save_progress","save_as","prepare_pose_base","reload_story_tools","prepare_camera_sequence","sync_camera_switch","sync_actor_location","prepare_held_prop","prepare_static_prop","capture_review_stills","capture_projection_plate","refine_held_grip","prepare_expressions_lighting","prepare_lipsync","adjust_lighting"):raise ValueError("Invalid native audit mode")
    if mode not in ("summary", "review") or (mode=="summary" and spec.get("_check_audio_timing")):
        spec={**spec,"_prepare_expires":time.time()+(10 if mode=="capture_selection_anchor" else 150)}
        limit = 1800 if mode == RENDER_MODE else (600 if mode == "export_location_cast" else 360 if mode == "capture_projection_plate" else 150)
        timeout = limit if timeout is None else min(timeout, limit)
    root=Path(root).resolve()
    jobs=Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio/snapgen_data/ic8_jobs";run=jobs/"run"
    if not run.is_dir() or not (run/"watcher.alive").is_file():raise RuntimeError("Existing iClone watcher unavailable")
    if list(run.glob("*.py")):raise RuntimeError("Existing watcher queue busy")
    tag="central_live_"+uuid.uuid4().hex
    request=jobs/(tag+"_request.json");receipt=jobs/(tag+".json")
    request.write_text(json.dumps({"spec":spec,"policy":policy,"mode":mode},ensure_ascii=False),encoding="utf-8")
    source=str(root/"mcp_server/openplugin/live_standard.py")
    code=("import importlib.util,json,traceback\nfrom pathlib import Path\n"
          "p=Path("+repr(str(request))+")\no=Path("+repr(str(receipt))+")\n"
          "try:\n s=importlib.util.spec_from_file_location('central_native_audit',"+repr(source)+")\n m=importlib.util.module_from_spec(s);s.loader.exec_module(m)\n d=json.loads(p.read_text(encoding='utf-8'));result={'snapshot':m.collect(d['spec'],d['policy'],mode=d['mode'])}\n"
          "except Exception:\n result={'error':traceback.format_exc()}\n"
          "tmp=o.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8');tmp.replace(o)\n")
    tmp=jobs/(tag+".tmp");tmp.write_text(code,encoding="utf-8");tmp.replace(run/(tag+".py"))
    if timeout is None:
        first,last=spec["shots"][0]["frames"][0],spec["shots"][-1]["frames"][1]
        duration=(last-first+1)/float(spec["fps"])
        timeout=(90 if spec.get("_check_audio_timing") else 240) if mode=="summary" else max(90,125+5*duration)
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if receipt.is_file():
            d=json.loads(receipt.read_text(encoding="utf-8"))
            if mode=="summary":
                # A quick status is transient, not QA evidence. Keep only the returned result.
                for item in (request,receipt,run/(tag+".done")):
                    try:item.unlink(missing_ok=True)
                    except OSError:pass
            if d.get("error"):raise RuntimeError(d["error"])
            return d["snapshot"],None if mode=="summary" else str(receipt)
        time.sleep(.25)
    # Cancel only this unstarted unique job if still queued; never re-run blindly.
    job=run/(tag+".py")
    if mode=="capture_selection_anchor" and job.is_file():
        # The single-use native request also expires; this operation cannot edit the scene.
        job.unlink(missing_ok=True)
        raise RuntimeError("จับจุดไม่ได้ในเวลาที่กำหนด ตรวจหน้าต่างค้างและสถานะ watcher ก่อนลองใหม่")
    if job.is_file() and not (run/(tag+".done")).exists():raise RuntimeError("Native audit timed out; inspect existing receipt/queue before retry: "+tag)
    raise RuntimeError("Native audit receipt missing: "+tag)
