"""Prepare timed storyboard cards from the existing cut WAV and transcript."""
from pathlib import Path
import copy, hashlib, html, json, math, re, wave

DIRECTION_VERSION=2

def read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))

def expand(root, value):
    p=root/"paths.local.json"
    paths=read_json(p) if p.is_file() else {}
    paths.setdefault("DESKTOP",str(Path.home()/"Desktop"))
    for k,v in paths.items():
        if isinstance(v,str): value=value.replace("{"+k+"}",v)
    if re.search(r"\{[^}]+\}",value): raise ValueError("Unresolved part path")
    p=Path(value)
    return p if p.is_absolute() else root/p

def source(root,spec):
    wav=expand(root,spec["wav"]); transcript=wav.with_suffix(".json")
    if not wav.is_file() or not transcript.is_file(): raise ValueError("Matching cut WAV + transcript JSON required: "+", ".join(str(x) for x in (wav,transcript) if not x.is_file()))
    data=read_json(transcript)
    with wave.open(str(wav),"rb") as a: duration=a.getnframes()/a.getframerate()
    if not math.isfinite(duration) or duration<=0 or abs(duration-float(data["len"]))>.06: raise ValueError("Transcript duration differs from WAV")
    seg=data.get("segments")
    if not isinstance(seg,list) or not seg: raise ValueError("Missing timed transcript")
    prev=0.
    for x in seg:
        a,b=x["t"]
        if not all(isinstance(t,(int,float)) and math.isfinite(t) for t in (a,b)) or a<prev-.02 or not 0<=a<b<=duration+.06 or not str(x["text"]).strip():
            raise ValueError("Invalid transcript segment")
        prev=b
    return transcript,duration,data,seg

def speech_requirements(spec,segments,source_valid=False):
    """One derived timed speech schedule; never assume narration is dialogue."""
    rows=[];issues=[];assigned=set();complete=bool(spec.get("shots"))
    fps=spec.get("fps") or 60
    if type(fps) not in (int,float) or not math.isfinite(fps) or fps<=0:
        return {"status":"unknown","windows":[],"issues":["Invalid FPS"],"source_validated":False}
    def span(v):
        return isinstance(v,list) and len(v)==2 and all(type(x) is int for x in v) and 0<=v[0]<=v[1]
    for shot in spec.get("shots") or []:
        sid=shot.get("id");actors=shot.get("acting");sf=shot.get("frames")
        if not isinstance(sid,str) or not span(sf) or not isinstance(actors,list):
            complete=False;continue
        if not actors and not shot.get("no_cast_reason"):complete=False
        for actor in actors:
            if not isinstance(actor,dict) or not isinstance(actor.get("actor"),str) or not actor["actor"].strip():
                complete=False;continue
            beats=actor.get("beats")
            if not isinstance(beats,list) or not beats:complete=False;continue
            prev=sf[0]
            for beat in beats:
                if not isinstance(beat,dict) or not span(beat.get("frames")):complete=False;continue
                lo,hi=beat["frames"]
                if lo!=prev or hi>sf[1]:complete=False
                prev=hi+1
                sp=beat.get("speech")
                if not isinstance(sp,dict) or sp.get("mode") not in ("silent","listen","narration_only","dialogue"):
                    complete=False;continue
                if sp["mode"]!="dialogue":continue
                ids=sp.get("segment_ids")
                entry={"shot":sid,"actor":actor["actor"],"frames":[lo,hi],
                       "seconds":[round(lo/fps,4),round((hi+1)/fps,4)],"segment_ids":[],
                       "audio_windows":[],"speaker_check_required":True}
                if not isinstance(ids,list) or not ids or any(type(i) is not int or i<1 for i in ids):
                    issues.append(sid+": dialogue has no valid segment IDs")
                else:
                    entry["segment_ids"]=list(dict.fromkeys(ids))
                    for idx in entry["segment_ids"]:
                        if not source_valid or idx>len(segments):
                            issues.append(sid+": dialogue source not validated");continue
                        seg=segments[idx-1];start,end=seg["t"]
                        a=max(lo,math.floor(start*fps+1e-7));b=min(hi,math.ceil(end*fps-1e-7)-1)
                        if a>b:
                            issues.append(sid+": segment "+str(idx)+" outside beat");continue
                        assigned.add(idx)
                        who=seg.get("who")
                        entry["audio_windows"].append({"segment_id":idx,"frames":[a,b],
                            "seconds":[round(max(start,a/fps),4),round(min(end,(b+1)/fps),4)],
                            "recorded_who":who if isinstance(who,str) else "unverified"})
                    if len(entry["audio_windows"])==len(entry["segment_ids"]):
                        entry["speaker_check_required"]=any(x["recorded_who"]!=actor["actor"] for x in entry["audio_windows"])
                rows.append(entry)
            if prev!=sf[1]+1:complete=False
    narrator={"narrator","narration","narration_only","\u0e1c\u0e39\u0e49\u0e1a\u0e23\u0e23\u0e22\u0e32\u0e22","\u0e1a\u0e23\u0e23\u0e22\u0e32\u0e22"}
    unknown={"","unverified","unknown","none","unspecified"}
    who=[str(x.get("who") or "").strip().casefold() for x in segments] if source_valid else []
    unassigned=[i+1 for i,v in enumerate(who) if v not in narrator|unknown and i+1 not in assigned]
    if unassigned:issues.append("Recorded dialogue needs actor/shot mapping: "+",".join(map(str,unassigned)))
    if rows:status="required"
    elif unassigned:status="required_unmapped"
    elif complete and source_valid and who and all(v in narrator for v in who):status="not_required"
    else:status="unknown"
    return {"status":status,"windows":rows,"unmapped_segment_ids":unassigned,
            "issues":list(dict.fromkeys(issues)),"plan_complete":complete,"source_validated":bool(source_valid),
            "speaker_metadata_is_not_audio_listening":True}


def speech_review_fingerprint(root,spec,transcript):
    """Saved revision change detector for existing playback proof, not live QA."""
    if not transcript or not spec.get("project") or not spec.get("wav"):return None
    try:
        project=expand(root,spec["project"]).resolve();wav=expand(root,spec["wav"]).resolve()
        if not project.is_file() or not wav.is_file():return None
        def stamp(p):
            st=p.stat();return [str(p),st.st_size,st.st_mtime_ns]
        value={"spec":spec,"transcript_sha256":hashlib.sha256(Path(transcript).read_bytes()).hexdigest(),
               "wav":stamp(wav),"saved_project":stamp(project)}
        return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode("utf-8")).hexdigest()
    except (OSError,ValueError,KeyError,TypeError):return None


def bootstrap(root,story,part,path):
    """Only on start/resume; no overwrite and no invented scene or speaker."""
    if path.exists(): return
    wav="{DESKTOP}/"+story+"/\u0e40\u0e2a\u0e35\u0e22\u0e07\u0e17\u0e35\u0e48\u0e15\u0e31\u0e14\u0e41\u0e25\u0e49\u0e27/\u0e17\u0e48\u0e2d\u0e19"+str(part)+".wav"
    spec={"story":story,"part":part,"wav":wav,"fps":60,"direction_version":DIRECTION_VERSION,"board_state":"draft_needs_direction",
          "project":"{SAVE}/"+story+"/ท่อน"+str(part)+".iProject",
          "video":"{VIDEO}/"+story+"/"+str(part)+".mp4"}
    _,dur,_,seg=source(root,spec)
    spec["length_seconds"]=round(dur,6)
    spec["lines"]=[{"t":x["t"],"text":x["text"],"who":x.get("who","unverified")} for x in seg]
    spec["shots"]=[]
    for i,x in enumerate(seg):
        a=0 if i==0 else round(x["t"][0]*60)
        b=round((seg[i+1]["t"][0] if i+1<len(seg) else dur)*60)
        if b<=a: raise ValueError("Invalid draft shot duration")
        spec["shots"].append({"id":f"T{part}_C{i+1:02d}_DRAFT","t":[a/60,b/60],"frames":[a,b-1],"subject":x["text"],"kind":"transcript_draft"})
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8") as f: json.dump(spec,f,ensure_ascii=False,indent=2)

def boards(root,spec):
    raw=spec.get("board") or spec.get("storyboard") or []
    if isinstance(raw,str): raw=[raw]
    found=[]
    for v in raw:
        if not isinstance(v,str): continue
        p=(root/v).resolve()
        if p != root and root not in p.parents: raise ValueError("Board outside project")
        if p.is_file() and p.suffix.lower() in (".png",".jpg",".jpeg",".webp"): found.append(p)
        elif p.is_dir():
            found.extend(x for x in sorted(p.iterdir()) if x.suffix.lower() in (".png",".jpg",".jpeg",".webp") and re.search(r"storyboard|\u0e1a\u0e2d\u0e23\u0e4c\u0e14\u0e01\u0e33\u0e01\u0e31\u0e1a|\u0e14\u0e23\u0e32\u0e1f\u0e15\u0e4c",x.name,re.I))
    return list(dict.fromkeys(found))

def direction_issues(s,default_scene,segments,fps):
    """Structural plan checks, not actual performance/rig/visual approval.
    Frames are inclusive absolute part frames; missing design is never inferred."""
    errors=[]
    a,b=s["frames"]
    text=lambda x:isinstance(x,str) and bool(x.strip())
    def need(ok,label):
        if not ok:errors.append(label)
    def within(f):return type(f) is int and a<=f<=b
    def span(v):return isinstance(v,list) and len(v)==2 and all(within(f) for f in v) and v[0]<=v[1]
    def keylist(name,field,required=False,endpoints=False,numeric=False):
        items=s.get(name)
        if items is None and not required:return
        if not isinstance(items,list) or (required and not items):
            errors.append(name+" must be an ordered key list");return
        last=a-1
        for k in items:
            v=k.get(field) if isinstance(k,dict) else None
            ok=isinstance(k,dict) and within(k.get("frame")) and k["frame"]>last
            ok=ok and ((type(v) in (int,float) and math.isfinite(v) and v>0) if numeric else text(v))
            if not ok:errors.append(name+" contains invalid/out-of-range key");return
            last=k["frame"]
        if endpoints and (not items or items[0]["frame"]!=a or items[-1]["frame"]!=b):
            errors.append(name+" needs actual shot start/end intents")
    need(text(s.get("scene") or default_scene),"scene missing")
    need(text(s.get("framing")),"explicit framing missing")
    need(type(s.get("show_feet")) is bool,"show_feet must be explicit")
    lens=s.get("focal")
    need(type(lens) in (int,float) and math.isfinite(lens) and lens>0,"positive focal mm required")
    move=s.get("move")
    moving=type(move) in (int,float) and math.isfinite(move) and move>0
    if moving:need(text(s.get("camera_move_note")),"moving camera needs direction/path reason")
    keylist("camera_path","intent",required=moving,endpoints=moving)
    keylist("focal_keys","mm",numeric=True)
    keylist("focus_keys","focus")
    need(text(s.get("lighting_note")),"lighting direction missing")
    continuity=s.get("continuity")
    need(isinstance(continuity,dict) and all(text(continuity.get(k)) for k in ("start","end","cut_reason")),"continuity.start/end/cut_reason required")
    tools=s.get("tool_routes")
    need(isinstance(tools,list) and bool(tools) and all(isinstance(t,dict) and text(t.get("tool")) and text(t.get("purpose")) for t in tools),"tool_routes needs existing tool and purpose")
    qa=s.get("qa")
    need(isinstance(qa,list) and bool(qa) and all(text(v) for v in qa),"shot QA checks required")
    actors=s.get("acting")
    names=set()
    visible=0
    if isinstance(actors,list):
        for actor in actors:
            if not isinstance(actor,dict) or not text(actor.get("actor")):continue
            name=actor["actor"];names.add(name)
            prefix=name+": "
            need(type(actor.get("visible")) is bool,prefix+"visible must be explicit")
            if actor.get("visible") is not True:
                need(text(actor.get("face_exclusion_reason")),prefix+"offscreen reason required")
                continue
            visible+=1
            for k in ("screen_position","start_position","end_position","start_pose","end_pose","motion_source"):
                need(text(actor.get(k)),prefix+k+" required")
            need(actor.get("body_mode") in ("pose","motion"),prefix+"body_mode pose or motion required")
            need(type(actor.get("face_required")) is bool,prefix+"face_required must be explicit")
            if actor.get("face_required") is False:need(text(actor.get("face_exclusion_reason")),prefix+"face exclusion reason required")
            beats=actor.get("beats")
            if not isinstance(beats,list) or not beats:
                errors.append(prefix+"timed beats missing");continue
            prev=a
            for beat in beats:
                if not isinstance(beat,dict) or not span(beat.get("frames")) or beat["frames"][0]!=prev:
                    errors.append(prefix+"beats must cover shot once in chronological inclusive frames");break
                lo,hi=beat["frames"];prev=hi+1
                for k in ("action","gaze","expression","hands","feet"):
                    need(text(beat.get(k)),prefix+"beat "+k+" required (explicit none if not applicable)")
                speech=beat.get("speech")
                if not isinstance(speech,dict) or speech.get("mode") not in ("silent","listen","narration_only","dialogue"):
                    errors.append(prefix+"beat speech mode required");continue
                ids=speech.get("segment_ids",[])
                if speech["mode"]=="dialogue":
                    if not isinstance(ids,list) or not ids or any(type(i) is not int or i<1 for i in ids):
                        errors.append(prefix+"dialogue needs real transcript segment IDs");continue
                    if segments is not None and any(i>len(segments) or not (segments[i-1]["t"][0]<(hi+1)/fps and segments[i-1]["t"][1]>lo/fps) for i in ids):
                        errors.append(prefix+"dialogue segment outside beat/source")
                elif ids:errors.append(prefix+"non-dialogue beat must not assign spoken segments")
            if prev!=b+1:errors.append(prefix+"beats do not cover end frame")
    if not visible:need(text(s.get("no_cast_reason")),"no visible cast requires explicit no_cast_reason")
    props=s.get("props");actions=s.get("prop_actions")
    if not isinstance(props,list) or not all(text(v) for v in props) or len(set(props))!=len(props):
        errors.append("props must list exact assets or []")
    elif not isinstance(actions,list):
        errors.append("prop_actions must be explicit list")
    else:
        represented=set()
        for v in actions:
            if not isinstance(v,dict) or not text(v.get("prop")) or v["prop"] not in props or not span(v.get("frames")) or not text(v.get("action")) or not text(v.get("contact")) or (v.get("actor") is not None and (not isinstance(v["actor"],str) or v["actor"] not in names)):
                errors.append("prop action needs declared prop, frames, action, contact and actor/null")
            else:represented.add(v["prop"])
        if set(props)!=represented:errors.append("each planned prop requires static or interaction direction")
    return errors


def shot_execution(shot, art=None, board_images=(), panel_number=None):
    """One executable direction card from the canonical shot, not a second storyboard.
    Planning data only: never claims that a camera, motion or image has passed live QA.
    """
    size=str(shot.get("size") or "").strip()
    token=size.upper()
    framing={
        "CU":"face and shoulders", "MCU":"chest up", "MS":"waist up",
        "MED":"waist up", "MS TWO-SHOT":"both actors waist up",
        "MW":"knees up", "MWS TWO-SHOT":"both actors knees up",
        "TWO":"both actors waist up", "OTS":"over shoulder, subject face readable",
        "ECU INSERT":"only the specified detail", "INSERT":"only the specified detail",
        "EST":"establishing view of the location",
    }.get(token)
    close=token in ("CU","MCU","MS","MED","MS TWO-SHOT","MW","MWS TWO-SHOT","TWO","OTS","ECU INSERT","INSERT")
    feet=shot.get("show_feet")
    if type(feet) is not bool:
        feet=False if close else None
    actors=[]
    for a in shot.get("acting") or []:
        if not isinstance(a,dict) or not a.get("actor"):continue
        mode=a.get("body_mode")
        source=a.get("motion_source")
        if not source:
            source=("hold_or_existing_pose" if mode=="pose" and not a.get("travel")
                    else "reuse_suitable_motion_or_generate_reference" if mode=="motion"
                    else "decide_from_board")
        actors.append({**copy.deepcopy(a),"actor":a["actor"],"action":a.get("action"),"body_mode":mode,
                       "travel":a.get("travel"),"motion_source":source,
                       "face_required":a.get("face_required"),"look_at":a.get("look_at"),
                       "face_exclusion_reason":a.get("face_exclusion_reason"),
                       "screen_position":a.get("screen_position")})
    return {"shot":shot.get("id"),"frames":shot.get("frames"),"seconds":shot.get("t"),
            "image":art,"board_images":list(board_images) if not art else [],
            "panel_number":panel_number,"reference_is_plan":True,
            "scene":shot.get("scene"),"subject":shot.get("subject"),
            "no_cast_reason":shot.get("no_cast_reason"),
            "props":copy.deepcopy(shot.get("props")),
            "prop_actions":copy.deepcopy(shot.get("prop_actions")),
            "lighting":{"note":shot.get("lighting_note"),"keys":copy.deepcopy(shot.get("lighting_keys"))},
            "continuity":copy.deepcopy(shot.get("continuity")),
            "tool_routes":copy.deepcopy(shot.get("tool_routes")),"qa":copy.deepcopy(shot.get("qa")),
            "camera":{"name":shot.get("native_camera_name") or shot.get("id"),"size":size,"framing":shot.get("framing") or framing,
                      "show_feet":feet,"focal_mm":shot.get("focal"),"angle":shot.get("angle"),
                      "move_cm":shot.get("move"),"dof":copy.deepcopy(shot.get("dof")),
                      "move_note":shot.get("camera_move_note"),"path":copy.deepcopy(shot.get("camera_path")),
                      "keys":copy.deepcopy(shot.get("camera_keys")),"focal_keys":copy.deepcopy(shot.get("focal_keys")),
                      "focus_keys":copy.deepcopy(shot.get("focus_keys"))},
            "actors":actors,
            "execution_order":["place_existing_cast_and_props","frame_camera_from_board",
                               "reuse_pose_or_motion","generate_and_capture_only_missing_required_motion",
                               "apply_face_and_real_dialogue","verify_affected_shot"],
            "preserve_other_shots":True}


def write_cards(path,cards,title,src):
    e=lambda x:html.escape(str(x if x is not None else ""))
    panels=[]
    for x in cards:
        c=x["camera"]
        image='<img src="'+e(x["image"])+'" alt="Draft panel">' if x["image"] else '<div class="missing">DRAFT - visual panel not supplied</div>'
        text=" / ".join(q["text"] for q in x["transcript"])
        times=", ".join(f'{q["t"][0]:.2f}-{q["t"][1]:.2f}s' for q in x["transcript"])
        plan=x.get("execution",{})
        camera=plan.get("camera",{})
        actors=plan.get("actors",[])
        acting="; ".join(f'{a["actor"]}: {a.get("action")} | {a.get("body_mode")} | travel={a.get("travel")} | motion={a.get("motion_source")} | face={a.get("face_required")} | gaze={a.get("look_at") or "-"}' for a in actors)
        framing=camera.get("framing") or "PENDING: specify framing"
        feet={True:"show feet",False:"feet out of frame",None:"decide only if needed by story"}.get(camera.get("show_feet"))
        details=[("Camera",f'{c["size"] or "PENDING"} / {c["focal"] or "PENDING"} mm / {c["angle"] or "PENDING"}'),
                 ("Framing",framing+" / "+feet),("Visible cast / acting",acting or "PENDING"),
                 ("Movement",c["move"]),("DOF / focus",c["dof"]),("Narration / dialogue",text),("Audio reference",times),
                 ("Detailed camera direction",json.dumps(camera,ensure_ascii=False,indent=2)),
                 ("Timed actor direction",json.dumps(actors,ensure_ascii=False,indent=2)),
                 ("Scene / props / contact",json.dumps({k:plan.get(k) for k in ("scene","props","prop_actions")},ensure_ascii=False,indent=2)),
                 ("Lighting / continuity / tool routes / QA",json.dumps({k:plan.get(k) for k in ("lighting","continuity","tool_routes","qa")},ensure_ascii=False,indent=2)),
                 ("Direction checks","; ".join(x.get("direction_issues",[])) or "Structural planning only — native QA still required")]
        panels.append(f'<article><h2>#{x["number"]:02d} {e(x["id"])} | {x["t"][0]:.2f}-{x["t"][1]:.2f}s | F{x["frames"][0]}-{x["frames"][1]}</h2>{image}<p>{e(x["subject"])}</p><dl>'+''.join(f'<dt>{e(k)}</dt><dd>{e(v)}</dd>' for k,v in details)+'</dl></article>')
    doc='<!doctype html><html lang="th"><meta charset="utf-8"><title>'+e(title)+'</title><style>body{margin:24px auto;max-width:920px;background:#171a24;color:#f5efdf;font:16px system-ui,sans-serif}article{margin:14px 0;background:#26303c;padding:12px;break-inside:avoid}h2{font-size:17px;color:#f5d67b}img,.missing{width:100%;aspect-ratio:16/9;object-fit:contain;background:#111722}.missing{display:grid;place-items:center;color:#b8c4cf}dl{display:grid;grid-template-columns:155px 1fr;gap:5px}dd{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}@media print{article:nth-of-type(2n){break-after:page}}</style><h1>'+e(title)+'</h1><p>Timed draft cards; source: '+e(src)+'. Missing art is not approved storyboard.</p>'+''.join(panels)+'</html>'
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8") as f:f.write(doc)

def inspect(root,spec,prepare=False,legacy_recorded=False,legacy_revision_matches=False):
    root=Path(root).resolve()
    source_error=None
    try:transcript,duration,data,seg=source(root,spec)
    except (OSError,ValueError,KeyError,TypeError,wave.Error,EOFError) as err:
        transcript,duration,data,seg=None,None,{},[]
        source_error=str(err)
    # Compatibility is supplied only by central_work_standard's existing recorded plan row.
    # It is NOT a new approval and does not excuse invalid audio, frames, or missing art.
    version=spec.get("direction_version")
    legacy=version is None and legacy_recorded is True
    direction_state=("legacy_revision_matched" if legacy_revision_matches else "legacy_recorded_unbound") if legacy else "v2_required"
    fps=float(spec.get("fps") or 60)
    if not math.isfinite(fps) or fps<=0: raise ValueError("Invalid FPS")
    lines=spec.get("lines") or []
    exact=source_error is None and len(lines)==len(seg) and all(x.get("t")==y.get("t") and x.get("text")==y.get("text") for x,y in zip(lines,seg))
    issues=([source_error] if source_error else [] if exact else ["Part lines differ from cut transcript; do not invent or overwrite"])
    direction_errors=[]
    if not legacy and (type(version) is not int or version!=DIRECTION_VERSION):
        direction_errors.append("New/revised storyboard must use direction_version="+str(DIRECTION_VERSION))
    cards=[];prev=0;seen=set();boundaries=[t for x in seg for t in x["t"]]
    part_name="\u0e17\u0e48\u0e2d\u0e19"+str(spec["part"])
    folder=root/"deliverables"/spec["story"]/(part_name+"_\u0e2a\u0e15\u0e2d\u0e23\u0e35\u0e48\u0e1a\u0e2d\u0e23\u0e4c\u0e14")
    images=boards(root,spec)
    for i,s in enumerate(spec.get("shots") or []):
        sid=s.get("id")
        try:
            a,b=s["frames"];t0,t1=s["t"]
            if type(a) is not int or type(b) is not int or a!=prev or b<a or abs(a/fps-t0)>1.1/fps or abs((b+1)/fps-t1)>1.1/fps or not sid or sid in seen: raise ValueError()
            prev=b+1;seen.add(sid)
        except (KeyError,ValueError,TypeError):
            issues.append(f"Shot {i+1}: invalid time/frame/ID");continue
        refs=[dict(segment=j+1,t=x["t"],text=x["text"],**({"who":x["who"]} if "who" in x else {})) for j,x in enumerate(seg) if x["t"][0]<t1 and x["t"][1]>t0]
        cam={k:s.get(k) for k in ("size","focal","angle","move","dof")}
        missing=[k for k in ("size","focal","angle","move") if cam[k] is None or cam[k]==""]
        dof=cam["dof"]
        if not isinstance(dof,dict) or type(dof.get("enabled")) is not bool or not str(dof.get("reason","")).strip() or (dof["enabled"] and not str(dof.get("focus","")).strip()): missing.append("dof (enabled, focus when on, reason)")
        if missing:issues.append(f"{sid}: missing camera direction: "+", ".join(missing))
        if s.get("kind")=="transcript_draft" or not s.get("subject"):issues.append(f"{sid}: timing only; action needs direction")
        if isinstance(cam["move"],bool) or not isinstance(cam["move"],(int,float)) or not math.isfinite(cam["move"]) or cam["move"]<0:
            issues.append(f"{sid}: camera move must be planned in cm (0 = locked)")
        acting=s.get("acting")
        if not isinstance(acting,list) or (not acting and not str(s.get("no_cast_reason") or "").strip()):
            issues.append(f"{sid}: missing visible cast and storyboard action plan")
        else:
            names=set()
            for entry in acting:
                if (not isinstance(entry,dict) or not str(entry.get("actor","")).strip() or entry.get("actor") in names
                        or not str(entry.get("action","")).strip() or type(entry.get("travel")) is not bool):
                    issues.append(f"{sid}: incomplete/duplicate storyboard actor action/travel")
                    continue
                names.add(entry["actor"])
                if entry["travel"] and entry.get("body_mode")!="motion":
                    issues.append(f"{sid}: {entry['actor']} must travel according to storyboard, not hold pose")
        art=None
        if s.get("board_image"):
            p=(root/s["board_image"]).resolve()
            if root in p.parents and p.is_file() and p.suffix.lower() in (".png",".jpg",".jpeg",".webp"): art=p.relative_to(folder).as_posix() if folder in p.parents else p.as_uri()
        checks=direction_issues(s,spec.get("scene"),seg if source_error is None else None,fps)
        if not legacy:direction_errors.extend(f"{sid}: {v}" for v in checks)
        if not legacy and not art:direction_errors.append(f"{sid}: exact illustrated board_image required")
        execution=shot_execution(s,art,[str(x.relative_to(root)) for x in images],i+1)
        execution["scene"]=s.get("scene") or spec.get("scene")
        cards.append({"direction_issues":checks,"id":sid,"number":i+1,"t":[t0,t1],"frames":[a,b],"subject":s.get("subject"),"transcript":refs,
                      "cut_source":"audio_boundary" if any(abs(t0-t)<.5/fps+.005 for t in boundaries) else ("part_start" if a==0 else "editorial_cut"),
                      "camera":cam,"image":art,
                      "execution":execution})
    if duration is not None and (not cards or abs(prev/fps-duration)>1.1/fps):issues.append("Storyboard does not cover cut WAV")
    if not images and not (cards and all(c["image"] for c in cards)):issues.append("Actual illustrated storyboard panels missing")
    if not legacy:issues.extend(direction_errors)
    direction_state=direction_state if legacy else ("blocked" if direction_errors else "structured_v2")
    # Report legacy recorded status honestly even where its old review was not hash-bound.
    if legacy:direction_errors=[f'{c["id"]}: {v}' for c in cards for v in c["direction_issues"]]
    draft=folder/(part_name+"_บอร์ดกำกับ_แผน.html")
    if not legacy and version==DIRECTION_VERSION:
        rev=hashlib.sha256(json.dumps({"spec":spec,"transcript":seg},sort_keys=True,ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
        draft=draft.with_name(draft.stem+"_"+rev+draft.suffix)
    if prepare and source_error is None and not draft.exists() and cards and (not legacy or not images):
        write_cards(draft,cards,f'{spec["story"]} | part {spec["part"]}',transcript.name)
    speech=speech_requirements(spec,seg,source_error is None)
    speech["review_fingerprint"]=speech_review_fingerprint(root,spec,transcript) if speech["status"]=="required" and source_error is None else None
    return {"ready":not issues,"speech_requirements":speech,"duration_seconds":duration,"transcript":str(transcript) if transcript else None,
            "source_sha256":hashlib.sha256(transcript.read_bytes()).hexdigest() if transcript else None,
            "audio_status":"blocked" if source_error else "validated","words_from":data.get("words_from"),
            "source_offset_seconds":data.get("start"),"lines_exact":exact,"cards":cards,
            "boards":[str(x.relative_to(root)) for x in images],"draft":str(draft.relative_to(root)) if draft.is_file() else None,
            "direction_validation":{"status":direction_state,"version":version,"issues":direction_errors,
                "legacy_record_is_not_current_qa":legacy,"native_qa":False},
            "issues":issues}