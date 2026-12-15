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

def native_playback(G,S,C,app,window,title,T,fps,shots,objects,actors):
    """Real playback; never fill skipped frames with seek values or duplicate samples."""
    first=shots[0]["frames"][0];last=shots[-1]["frames"][1]
    if any(not isinstance(s.get("acting"),list) or not s["acting"] for s in shots):
        return {"complete":False,"reason":"Missing storyboard cast/action plan","samples":[]}
    old=G.GetTime();rows=[];state={"playing_seen":False,"error":None}
    loop=C.QEventLoop();timer=C.QTimer();timer.setTimerType(C.Qt.PreciseTimer);timer.setInterval(10)
    started=time.monotonic();limit=5*(last-first+1)/fps+25
    def quat(x):return [round(float(getattr(x,k)),6) for k in "xyzw"]
    def sample():
        try:
            if window.windowTitle()!=title or app.activeModalWidget():raise RuntimeError("Scene changed during actual playback")
            f=round(G.GetTime().ToFloat()*fps/6000)
            playing=bool(G.IsPlaying());state["playing_seen"] |= playing
            if first<=f<=last and (not rows or f!=rows[-1]["f"]):
                if rows and f<rows[-1]["f"]:raise RuntimeError("Playback moved backwards")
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
                rows.append({"f":f,"elapsed":round(time.monotonic()-started,4),"playing":playing,"camera":cam.GetName(),"camera_data":camera,"actors":cast})
            expired=time.monotonic()-started>limit
            if expired and f<last:
                state["error"]="Playback exceeded its time budget at frame "+str(f)
            if (state["playing_seen"] and not playing) or f>=last or expired:
                timer.stop();loop.quit()
        except Exception as e:
            state["error"]=str(e);timer.stop();loop.quit()
    try:
        G.SetTime(T(first));G.ForceViewportUpdate()
        # Start on an actual event-loop tick; render and sampling share the native UI thread.
        def begin():
            nonlocal started
            try:
                started=time.monotonic();sample();G.Play(T(first),T(last));timer.start();sample()
            except Exception as e:state["error"]=str(e);timer.stop();loop.quit()
        timer.timeout.connect(sample);C.QTimer.singleShot(300,begin)
        loop.exec_(C.QEventLoop.ExcludeUserInputEvents)
    finally:
        timer.stop()
        if G.IsPlaying():G.Stop()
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



def apply_import_fades(R,fps,component,imported,start,end,spec,shot,name):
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
        if neighbour:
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
    if spec.get("_workspace_segment") and len(spec["shots"])==1 and lo==0:
        protected=[f for f in protected if not lo<=f<end]
    if empty_gap:
        protected=sorted({f for f in protected if f<lo or any(a<=f<b for a,b,_ in before)})
    if preroll:
        # No neighboring camera, clip or visible performance exists in this
        # exact single-shot file before the planned cut. Native evaluation may
        # preview the imported pose on the empty lead-in without adding keys.
        protected=[f for f in protected if f>=cut_in]

    from PySide2 import QtCore as C
    def sample():
        out={}
        for f in protected:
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
        G.SetTime(T(lo));status=story_panel.import_body_motion(R,S,str(p),T(lo),actor,file_route)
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
        fades=apply_import_fades(R,fps,sk,clip,lo,end,spec,shot,name)
        actor.Update()
        after=rows()
        if outside(after)!=protected_rows or [(a,b) for a,b,n in after if a<end and b>lo]!=[(lo,end)]:
            raise RuntimeError("Final motion scope differs; inspect before save")
        new_pose=sample()
        intentionally_blended={f for x in fades for f in protected
                               if x["mode"]=="paired_x" and x["window"][0]<=f<=x["window"][1]}
        keep={f:new_pose[f] for f in new_pose if int(f) not in intentionally_blended}
        max_delta=delta({f:old_pose[f] for f in keep},keep)
        if max_delta>.1:raise RuntimeError("Protected poses changed; inspect before save")
        return {"status":"scoped_motion_applied","project":str(target),"actor":name,"shot":shot["id"],"scope":[lo,hi],"asset":m,"before":before,"after":after,"transition_handles":fades,"intentionally_blended_frames":sorted(intentionally_blended),"protected_frames":protected,"protected_bone_delta_cm":max_delta,"qa_pass":False}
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


def prepare_camera_sequence_native(root,spec,R,window):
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


def sync_actor_location_native(root,spec,R,window):
    """Place actors missing from a shot's planned location at shot start while preserving earlier shots and seated Z."""
    align=(spec.get("native_stage") or {}).get("align_repaired_pose_bones")
    if align is not None:return _align_repaired_pose_bones(root,spec,R,window,align)
    stand=(spec.get("native_stage") or {}).get("repair_native_standing_pose")
    if stand is not None:return _restore_native_standing_pose(root,spec,R,window,stand)
    arms=(spec.get("native_stage") or {}).get("match_archived_rest_arms")
    if arms is not None:return _match_archived_rest_arms(root,spec,R,window,arms)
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
        if not cc_transferred and math.hypot(cur_xyz[0]-pos[0],cur_xyz[1]-pos[1])<=5.0:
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
    if not isinstance(plan,dict) or set(plan) not in (keys,keys|{"existing_object_id"}):
        raise ValueError("Explicit static prop placement plan required")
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


def prepare_static_prop_native(root,spec,R,window):
    """Reuse the existing native FBX-prop path, with bounded staging and readback."""
    target=_exact_part(root,spec,R,window)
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
    if any(q["scene"]!=plan["location"] and any(a["actor"]==plan["seated_actor"] for a in q["acting"]) for q in spec["shots"] if q["frames"][0]>=start):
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
        for f in sorted({max(0,start-1),start,(start+last)//2,last}):
            seek(f);before[f]=xyz(actor.WorldTransform().T())
        existing={str(p.GetID()) for p in S.GetProps()}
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
            if any(math.dist(pos,expected)>.3 for pos in before.values()):
                raise RuntimeError("Seat actor staging differs; inspect before editing")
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
    try:
        for sh in shots:
            override=spec.get("native_review_frame")
            if override is not None and (not spec.get("_workspace_segment") or len(spec["shots"])!=1 or type(override) is not int or not sh["frames"][0]<=override<=sh["frames"][1]):
                raise ValueError("Requested still frame outside exact isolated shot")
            f=override if override is not None else sum(sh["frames"])//2
            c=cameras[(sh.get("native_camera_name") or sh["id"]) if selected else sh["id"]]
            suffix=f"_native_review_f{f}.png" if override is not None or selected else "_native_review.png"
            path=folder/(sh["id"]+suffix)
            tmp=path.with_name("."+path.stem+".tmp.png")
            if tmp.exists():raise RuntimeError("Pending QA capture; inspect before retry")
            G.SetTime(T(f));S.SetCurrentCamera(c);G.ForceViewportUpdate()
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
        if old_cam is not None:S.SetCurrentCamera(old_cam)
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
        todo.append((name,fc,names,plan["keys"]))
    # An explicit null light plan applies expressions only. Imported scenes can
    # contain duplicate light names, so never select lights ambiguously by name.
    light_plan=spec["native_lighting"]
    lights={}
    if light_plan is None:
        if lighting_only:raise ValueError("Lighting plan required")
    else:
        scene_lights=list(S.FindObjects(R.EObjectType_Light))
        lights={str(o.GetName()):o for o in scene_lights}
        if len(lights)!=len(scene_lights):raise RuntimeError("Duplicate light names; preserve existing lights")
        if set(light_plan["lights"])!=set(lights):raise RuntimeError("Scene lights differ from lighting plan")
        for name,v in light_plan["lights"].items():
            if not 0<=v["multiplier"]<=3 or len(v["color"])!=3 or any(not 0<=x<=1 for x in v["color"]):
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
                o.SetColor(T(f),R.RRgb(*v["color"]));o.SetMultiplier(T(f),v["multiplier"]);o.SetActive(T(f),True)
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
            "lights":[{"name":n,"multiplier":float(o.GetMultiplier())} for n,o in lights.items()],
            "lighting_preserved":light_plan is None and not scoped_fill,"qa_pass":False,"verified":False}


def prepare_lipsync_native(root,spec,R,window):
    """Install a silent viseme clip from local audio alignment; never load voice audio."""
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
    if mode not in MATERIAL_MODES + (RENDER_MODE, LOCATION_MODE, "export_location_cast", "export_location_props", LOCATION_MERGE_MODE, LOCATION_STAGE_MODE, "capture_selection_anchor","inspect_external_motion_converter","open_external_motion_converter","inspect_external_motion_dialog","inspect_angelo_room","export_angelo_room","summary","review","prepare_project","prepare_cast","prepare_sound","inspect_sound","audio_mix_probe","save_progress","save_as","prepare_pose_base","reload_story_tools","prepare_camera_sequence","sync_camera_switch","sync_actor_location","prepare_held_prop","prepare_static_prop","capture_review_stills","capture_projection_plate","refine_held_grip","prepare_expressions_lighting","prepare_lipsync","adjust_lighting"):raise ValueError("Invalid native audit mode")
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
    if mode in ("inspect_angelo_room","export_angelo_room"):
        root=Path(__file__).resolve().parents[2]
        project=_exact_part(root,spec,R,window)
        sheet=spec.get("native_angelo_room") or {}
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
        sh,=[x for x in spec["shots"] if x["id"]==sheet["shot"] and x.get("native_camera_name")==sheet["camera"]]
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
            if set(x)!={"id","name"} or not re.match(r"^(?:Wall|Floor|T5_C08|T5_Barami|Luxury_Glass_Display_Cabinet|Luxury_Side_sofa)",x["name"]):raise ValueError("Room asset scope required")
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
        return {"status":"angelo_room_exported","project":str(project),"objects":manifest,"scene_changed":False}
    if mode == "capture_selection_anchor":
        return capture_selection_anchor_native(Path(__file__).resolve().parents[2], spec, R, window)
    if mode in ("inspect_external_motion_converter","open_external_motion_converter"):
        target=_exact_part(Path(__file__).resolve().parents[2],spec,R,window)
        clean=lambda value:re.sub(r"[^a-z]","",str(value).lower().split("\t",1)[0])
        file_menus=[a.menu() for a in window.menuBar().actions() if a.menu() is not None and clean(a.text())=="file"]
        imp=[a.menu() for menu in file_menus for a in menu.actions() if a.menu() is not None and clean(a.text())=="import"]
        found=[a for menu in imp for a in menu.actions() if clean(a.text()) in ("convertexternalmotion","importexternalmotion")]
        if mode == "open_external_motion_converter":
            action,=[a for a in found if clean(a.text())=="convertexternalmotion" and a.isEnabled()]
            C.QTimer.singleShot(275,action.trigger)
            return {"status":"converter_dialog_requested","project":str(target),"scene_changed":False,"qa_pass":False}
        return {"status":"converter_inspected","project":str(target),"actions":[{"name":a.text(),"enabled":a.isEnabled()} for a in found],"qa_pass":False,"scene_changed":False}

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
        if not spec.get("_workspace_segment"):
            timing=_timed_audio_preflight(Path(__file__).resolve().parents[2],spec,R,window)
            if not timing.get("plan_compatible") or not timing.get("range_matches") or not timing.get("cut_alignment",{}).get("matches"):
                return {"status":"audio_timing_blocked","audio_timing":timing,"issues":timing.get("issues",[])+["Final Switcher and project range must match actual narration"],"verified":False,"qa_pass":False}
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
        if not isinstance(plan,list) or not plan:
            issues.append({"check":"shot_cast_plan","detail":"Need exact visible actor names, body mode, face requirements, emotion channels and Look At from storyboard"})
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
    if mode not in MATERIAL_MODES + (RENDER_MODE, LOCATION_MODE, "export_location_cast", "export_location_props", LOCATION_MERGE_MODE, LOCATION_STAGE_MODE, "capture_selection_anchor","inspect_external_motion_converter","open_external_motion_converter","inspect_external_motion_dialog","inspect_angelo_room","export_angelo_room","summary","review","prepare_project","prepare_cast","prepare_sound","inspect_sound","audio_mix_probe","save_progress","save_as","prepare_pose_base","reload_story_tools","prepare_camera_sequence","sync_camera_switch","sync_actor_location","prepare_held_prop","prepare_static_prop","capture_review_stills","capture_projection_plate","refine_held_grip","prepare_expressions_lighting","prepare_lipsync","adjust_lighting"):raise ValueError("Invalid native audit mode")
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
        timeout=(90 if spec.get("_check_audio_timing") else 15) if mode=="summary" else max(90,125+5*duration)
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
