"""Single central worksheet, timed storyboard preparation and live evidence gate."""
from pathlib import Path
import importlib.util
import json
import re

def _inside(root, path):
    path = Path(path).resolve()
    if path != root and root not in path.parents:
        raise ValueError("Path outside project")
    return path

def _read(root, path):
    return _inside(root, path).read_text(encoding="utf-8-sig")

def _review_module(root):
    spec = importlib.util.spec_from_file_location("central_part_review", _inside(root, root / "mcp_server/openplugin/part_review.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

GROUPS = (("plan",), ("cast",), ("sound",), ("body","motion_face"), ("lipsync","expression"), ("props",), ("camera","lighting"), ("playback",), ("save","render"))
ROUTES = (
    "Existing story/part JSON and storyboard; do not invent missing script.",
    "Existing Dino Bot live scene inspection / watcher; confirm project, actors and variants.",
    "Existing Project Sound inspection; import only if absent and authorized.",
    "Existing AccuPOSE via Dino Bot accessibility (Pose Presets, Control Panel, Pose Alignment, Transform); Motion Face via native UI. When the storyboard specifies gaze, use native Look At > Look at Target (or Look at Camera only when intended); release with Modify > Look At > Set Free. Read the Look At workflow in step 4. Verify actual target, key range, poses and playback; do not clear unrelated tracks.",
    "Existing Motion Face, lip-sync and expression UI; narration alone does not require character lip-sync.",
    "Existing scene/prop controls and actual viewport review.",
    "Existing camera/transform controls, actual camera Switch, lighting and image review.",
    "Existing iClone playback and real image/audio checks.",
    "Explicit save_progress saves the canonical part through native RLPy; render only with explicit user approval. No automatic save/render."
)

def _load_helper(root, name):
    spec = importlib.util.spec_from_file_location("central_" + name, _inside(root, root / "mcp_server/openplugin" / (name + ".py")))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def standard_cards(standard):
    cards = {}
    for line in standard.splitlines():
        m = re.match(r"^\|\s*([1-9])\s+([^|]+)\|([^|]+)\|([^|]+)\|", line)
        if m:
            cards[int(m[1])] = {"title":m[2].strip(), "task":m[3].strip(), "pass_when":m[4].strip()}
    if set(cards) != set(range(1,10)):
        raise ValueError("Central standard must contain nine numbered rows")
    return cards

def standard_outline(root):
    """Canonical standard without a selected part: never imply reviewed evidence."""
    root=Path(root).resolve()
    ref=root/"plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references"
    cards=standard_cards(_read(root,ref/"work-standard.md"))
    return {"steps":[{"step":n,**cards[n],"status":"not_checked","existing_tool_route":ROUTES[n-1]} for n in range(1,10)],
            "notice":"มาตรฐานครบ 9 ขั้น · ยังไม่ได้เลือกงาน/ยังไม่ตรวจหลักฐาน",
            "standard_only":True,"live_verified":False,"render_authorized":False}

def central_standard(root, story, part, step=0, action="inspect", window=None, shot="", material=None, user_said="", location="", project_copy=None):
    # The library's inspect action is non-mutating; the MCP production entry uses resume by default.
    root = Path(root).resolve()
    if not isinstance(story, str) or not story.strip() or story in (".","..") or any(c in story for c in "/\\:\x00"):
        raise ValueError("Invalid story name")
    if type(part) is not int or part < 1 or type(step) is not int or not 0 <= step <= 9:
        raise ValueError("part must be positive; step must be 0..9")
    if action=="save_as":
        if step or window is not None or shot or material is not None or user_said or location:
            raise ValueError("Save As is one explicit project-copy request, separate from production and render approval")
        data=json.loads(_read(root,root/"parts"/f"{story}_{part}.json"))
        if data.get("story")!=story or data.get("part")!=part:
            raise ValueError("Part identity mismatch")
        live=_load_helper(root,"live_standard")
        copy_plan=live.project_copy_plan(root,data,project_copy)
        report={"story":story,"part":part,"action":"save_as","project_copy":copy_plan,
                "live_verified":False,"render_authorized":False,"evidence_ready":False,
                "canonical_record_changed":False,"native_ready_for_work":False}
        if copy_plan["dry_run"]:
            report["live"]={"status":"copy_preflight","verified":False,"scene_changed":False}
            report["notice"]="Disk-only preflight; exact native source and SaveProject result are not verified. No native call."
            return report
        # The existing production lease remains authoritative. A file operation
        # cannot seize another producer's native session.
        import sys
        added=str(root) not in sys.path
        if added:sys.path.insert(0,str(root))
        try:
            owner=_load_helper(root,"producer_runtime")
            goal=owner.Goal(root).status()
        finally:
            if added:sys.path.remove(str(root))
        if goal.get("lease") or goal.get("status") in ("in_flight","pause_requested","reconcile_required"):
            raise RuntimeError("Another producer round owns native execution; no Save As")
        detailed=_read(root,root/"plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references/workflow-checklists.md")
        result,receipt=live.request_live(root,{**data,"_project_copy_plan":copy_plan},live.policy_from(detailed),mode="save_as")
        report["live"]={**result,"receipt":receipt}
        report["notice"]="Separate project save only; do not inherit canonical QA or automatically adopt the copy."
        return report
    if project_copy is not None:
        raise ValueError("project_copy is only valid for save_as")
    if action == "producer_next":
        if step or window is not None or shot or material is not None or user_said or location:
            raise ValueError("producer_next is read-only for one exact whole part")
        # Never bootstrap or invoke native watcher in this action. Reuse the
        # existing inspect owner and validated review record.
        inspected=central_standard(root,story,part,action="inspect")
        record=_review_module(root).read(_inside(root,Path(inspected["record"]))) if inspected.get("record") else None
        spec=json.loads(_read(root,root/"parts"/f"{story}_{part}.json"))
        try:render_target(root,story,part);render_issue=None
        except (OSError,ValueError,KeyError,TypeError,RuntimeError) as e:render_issue=str(e)
        owner=_load_helper(root,"producer_supervision")
        packet=owner.decide(story,part,inspected,record,spec,render_issue)
        packet["speech_requirements"]=inspected.get("speech_requirements",{})
        packet["goal_objective"]=owner.goal_objective(packet)
        return packet
    material_actions = ("inspect_materials", "adjust_material_color")
    if action not in material_actions + ("capture_selection_anchor", "inspect_external_motion_converter","open_external_motion_converter","inspect_external_motion_dialog","inspect_angelo_room","export_angelo_room","export_angelo_cast", "export_location_cast","export_location_props", "inspect_location_sources", "open_location_merge", "stage_location", "render_approved", "render_dialogue_preview", "inspect", "start", "resume", "repair_check", "review", "render_check", "prepare_project", "prepare_cast", "prepare_sound", "inspect_sound", "audio_mix_probe", "save_progress", "prepare_pose_base", "reload_story_tools", "prepare_camera_sequence", "sync_camera_switch", "sync_actor_location", "prepare_held_prop", "prepare_static_prop", "capture_review_stills", "capture_projection_plate", "refine_held_grip", "prepare_expressions_lighting", "prepare_lipsync", "adjust_lighting"):
        raise ValueError("Invalid central worksheet action")
    if action in ("open_location_merge", "stage_location"):
        if not isinstance(location, str) or not location.strip() or len(location) > 128:
            raise ValueError("Provide an exact planned location name")
    elif location and (action not in ("render_approved","prepare_project","prepare_pose_base","prepare_sound","save_progress","export_location_cast","export_location_props","inspect_location_sources","prepare_cast","inspect_sound","audio_mix_probe","sync_camera_switch","sync_actor_location","prepare_camera_sequence","capture_review_stills","prepare_static_prop","prepare_held_prop","refine_held_grip","prepare_expressions_lighting") or not isinstance(location,str)):
        raise ValueError("Location is only valid for location setup or an approved segment export")
    if action in ("export_location_cast","export_location_props") and not location:raise ValueError("Exact registered segment required")
    if user_said and action not in ("render_approved","render_dialogue_preview"):
        raise ValueError("Approval requires an exact export action")
    if action=="render_dialogue_preview" and (location or not isinstance(user_said,str)
        or len(user_said)>1000 or not re.search(r"(?:ส่ง|ขอ|ดู|ทำ).*(?:วิดีโอ|คลิป)",user_said,re.I)):
        raise ValueError("Dialogue preview requires the explicit request for a video")
    if action == "render_approved" and (
        not isinstance(user_said, str) or len(user_said.strip()) > 1000
        or not re.search(r"เรนเดอร์|render|เลนเดอร์|export|ส่งออก", user_said, re.I)
    ):
        raise ValueError("Supply the user's explicit render instruction")
    if action in material_actions:
        if not isinstance(material, dict) or material.get("kind") not in ("avatar", "prop"):
            raise ValueError("Specify one material target with kind avatar or prop")
    elif action == "prepare_static_prop" and material is not None:
        if location or not isinstance(material,dict) or set(material)!={"name","object_id","mesh","materials","maps","dry_run"}:
            raise ValueError("Exact same-story existing static prop texture preparation only")
    elif action == "export_angelo_room" and material is not None:
        if not isinstance(material,dict) or set(material)!={"shot","camera","cut","objects","folder"}:
            raise ValueError("Exact prop-only Angelo transfer scope required")
    elif action=="export_angelo_cast":
        if not isinstance(material,dict) or set(material)!={"actors","folder"}:raise ValueError("Exact Angelo cast transfer packet required")
    elif material is not None:
        raise ValueError("Material target is only valid for material actions")
    if (not isinstance(shot,str) or action in ("repair_check","capture_projection_plate","prepare_static_prop","sync_actor_location") and not shot
            or shot and action not in ("start","resume","repair_check","capture_projection_plate","capture_review_stills","prepare_static_prop","sync_actor_location")):
        raise ValueError("Use one exact shot for scoped start/resume/repair_check; full review/render cannot use a scope")
    ref = root / "plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references"
    standard = _read(root, ref / "work-standard.md")
    detailed = _read(root, ref / "workflow-checklists.md")
    reporting = _read(root, ref / "part-review.md")
    cards = standard_cards(standard)
    spec_path = root / "parts" / f"{story}_{part}.json"
    board_module = _load_helper(root, "storyboard_plan")
    if not spec_path.is_file() and action in ("start", "resume"):
        board_module.bootstrap(root, story, part, spec_path)
    data = json.loads(_read(root, spec_path))
    if data.get("story") != story or str(data.get("part")) != str(part):
        raise ValueError("Part identity mismatch")
    audit_data=data
    if shot:
        selected=[x for x in data.get("shots",[]) if x.get("id")==shot]
        if len(selected)!=1:raise ValueError("Unknown or ambiguous storyboard shot: "+shot)
        audit_data={**data,"shots":selected}
    folder = _inside(root, root / "deliverables" / story)
    candidates = list(folder.glob(f"ท่อน{part}_*/ท่อน{part}_บันทึกตรวจงาน.json")) if folder.is_dir() else []
    if len(candidates) > 1:
        raise ValueError("Multiple review records; resolve explicitly")
    reviewer = _review_module(root)
    record = reviewer.read(_inside(root,candidates[0])) if candidates else None
    if record and (record["story"] != story or str(record["part"]) != str(part)):
        raise ValueError("Review identity mismatch")
    rows = record["rows"] if record else []
    summary = []
    for n in range(1,10):
        groups = GROUPS[n-1]
        found = [r for r in rows if r["group"] in groups]
        missing = sorted(set(groups) - {r["group"] for r in found})
        state = "fail" if any(r["check"] == "fail" for r in found) else "pass_recorded" if found and not missing and all(r["check"] == "pass_" for r in found) else "pending"
        summary.append({"step":n, **cards[n], "status":state, "missing_groups":missing, "rows":len(found), "pending":sum(r["check"]!="pass_" for r in found)})
    missing, pending = reviewer.readiness(record) if record else (list(reviewer.GROUPS), [])
    result = {"standard":"existing Story Pipeline central delivery standard", "story":story,"part":part,"steps":summary,
              "record":str(candidates[0]) if candidates else None,
              "evidence_ready":bool(record and not missing and not pending),
              "missing_groups":missing, "pending_rows":pending,
              "live_verified":False, "render_authorized":False,
              "notice":"Recorded evidence is not current live verification or permission. Read-only; no scene change, save, render or legacy Preview."}
    if step:
        sections = re.split(r"(?m)^## ([1-9])\.\s+", detailed)
        section = next((sections[i+1].split("\n## ",1)[0] for i in range(1,len(sections)-1,2) if int(sections[i])==step), "")
        if not section: raise ValueError("Missing detailed standard section")
        fields = {1:("lines","board","length_seconds","fps","shots"),2:("cast","scene","project","from","optional_asset_roles"),
                  3:("wav","lines","fps","length_seconds"),4:("cast","shots","lines","board"),
                  5:("lines","cast"),6:("shots","scene"),7:("shots","board","fps"),8:("shots","wav","length_seconds"),9:("project","video","approval")}[step]
        result["selected"] = {"step":step,"rules":section,"existing_tool_route":ROUTES[step-1],
                              "part_data":{k:data[k] for k in fields if k in data},
                              "evidence":[r for r in rows if r["group"] in GROUPS[step-1]]}
    try:
        import hashlib
        old_plan_rows=[r for r in rows if r["group"]=="plan"]
        old_plan_pass=bool(old_plan_rows and all(r["check"]=="pass_" for r in old_plan_rows))
        spec_digest=hashlib.sha256(spec_path.read_bytes()).hexdigest()
        old_plan_match=bool(old_plan_pass and all(isinstance(r.get("revision"),str) and
            re.fullmatch(r"[0-9a-f]{16,64}",r["revision"]) and spec_digest.startswith(r["revision"]) for r in old_plan_rows))
        board = board_module.inspect(root, data, prepare=action in ("start", "resume"),
                                      legacy_recorded=old_plan_pass,legacy_revision_matches=old_plan_match)
    except (OSError, ValueError, KeyError, TypeError) as err:
        board = {"ready":False, "issues":[str(err)], "cards":[]}
    if not board["ready"]:
        summary[0]["status"]="fail"
        summary[0]["live_issues"]=board["issues"]
    result["storyboard"] = board
    result["speech_requirements"] = board.get("speech_requirements",{})
    result["action"] = action
    result["ready_to_request_render_approval"] = False
    if action in ("capture_selection_anchor","inspect_external_motion_converter","open_external_motion_converter","inspect_external_motion_dialog","inspect_angelo_room","export_angelo_room","export_angelo_cast"):
        if step or window is not None:
            raise ValueError("Selection capture uses the exact story and part without a production step")
        try:
            live = _load_helper(root, "live_standard")
            if action=="export_angelo_room" and material is not None:
                data={**data,"_scoped_angelo_props":material}
            if action=="export_angelo_cast":data={**data,"_scoped_angelo_cast":material}
            anchor, receipt = live.request_live(root, data, live.policy_from(detailed),
                                                timeout=150 if action=="export_angelo_cast" else 120 if action=="export_angelo_room" and material is not None else 10, mode=action)
            result["live"] = {**anchor, "receipt": receipt}
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as err:
            result["live"] = {"status":"blocked", "verified":False, "issues":[str(err)]}
        result["notice"] = "Measured selection only; no scene edit or worksheet pass."
        return result
    setup_steps={"prepare_project":2,"prepare_cast":2,"prepare_sound":3,"inspect_sound":3,"audio_mix_probe":3,"save_progress":9,"prepare_pose_base":4,"reload_story_tools":4,"prepare_camera_sequence":7,"sync_camera_switch":7,"sync_actor_location":4,"prepare_held_prop":4,"prepare_static_prop":6,"capture_review_stills":8,"capture_projection_plate":8,"refine_held_grip":4,"prepare_expressions_lighting":6,"prepare_lipsync":5,"adjust_lighting":7}
    if action in material_actions:
        setup_steps[action] = 2 if material["kind"] == "avatar" else 6
    if action in ("export_location_cast","export_location_props","inspect_location_sources", "open_location_merge", "stage_location"):
        setup_steps[action] = 2
    if action in ("render_approved","render_dialogue_preview"):
        setup_steps[action] = 9
    if action in setup_steps:
        # Explicit whole-part preparation or save of progress, never a QA/advance/render pass.
        if (shot and action not in ("capture_projection_plate","capture_review_stills","prepare_static_prop","sync_actor_location")) or window is not None or step not in (0,setup_steps[action]):
            raise ValueError("Native setup must match its central whole-part step")
        result["native_ready_for_work"]=False
        result["next_required_step"]=next((x["step"] for x in summary if x["status"]!="pass_recorded"),None)
        result["allowed_step"]=result["next_required_step"]
        result["preflight_blockers"]=[]
        if action != "render_approved" and (not board.get("ready") or not board.get("lines_exact")):
            result["preflight_blockers"]=["Finish the transcript-grounded illustrated storyboard first"]
            result["live"]={"status":"preflight_blocked","verified":False,"issues":result["preflight_blockers"]}
            return result
        if action in ("adjust_material_color", "open_location_merge", "stage_location") and any(row["status"] != "pass_recorded" for row in summary[:setup_steps[action]-1]):
            result["preflight_blockers"] = ["Complete earlier worksheet steps before changing this material"]
            result["live"] = {"status": "preflight_blocked", "verified": False, "issues": result["preflight_blockers"]}
            return result
        try:
            live=_load_helper(root,"live_standard")
            native_data = {**data, "_material_request": material} if action in material_actions else data
            if location and action in ("prepare_project","prepare_pose_base","prepare_sound","save_progress","export_location_cast","export_location_props","inspect_location_sources","prepare_cast","inspect_sound","audio_mix_probe","sync_camera_switch","sync_actor_location","prepare_camera_sequence","capture_review_stills","prepare_static_prop","prepare_held_prop","refine_held_grip","prepare_expressions_lighting"):
                native_data={**native_data,"_workspace_segment":location}
                if action in ("export_location_cast","export_location_props","inspect_location_sources","prepare_cast","inspect_sound","audio_mix_probe","prepare_sound","prepare_pose_base","sync_camera_switch","sync_actor_location","prepare_camera_sequence","capture_review_stills","prepare_static_prop","prepare_held_prop","refine_held_grip","prepare_expressions_lighting"):
                    seg,=[g for g in data["work_segments"] if g["id"]==location]
                    if seg.get("source_kind")=="story_scene":
                        if action=="prepare_expressions_lighting" and (len(seg["shots"])!=1 or data.get("native_expression_shot")!=seg["shots"][0] or data.get("native_lighting") is not None):
                            raise ValueError("Scoped expressions require one isolated storyboard shot without lighting changes")
                        if action in ("prepare_held_prop","refine_held_grip") and (len(seg["shots"])!=1 or (data.get("native_hold") or {}).get("name","").split("_Newborn")[0]!=seg["shots"][0]):
                            raise ValueError("Held newborn must belong to the exact isolated shot")
                        if action=="prepare_static_prop" and shot not in seg["shots"]:
                            raise ValueError("Exact prop shot must belong to the registered segment")
                        live.project_paths(root,native_data)
                        native_data={**native_data,"scene":seg["location"],"shots":[sh for sh in data["shots"] if sh["id"] in seg["shots"]],"native_stage":seg.get("native_stage")}
                    elif action not in ("prepare_sound","inspect_sound","audio_mix_probe"):
                        raise ValueError("Registered story scene required")
            if action=="prepare_project":
                result["project_preparation"]=live.prepare_project_file(root,native_data)
            if action == "capture_review_stills" and shot:
                native_data={**native_data,"_review_still_shot":shot}
            if action == "capture_projection_plate":
                native_data = {**data, "_projection_shot": shot}
            if action == "prepare_static_prop":
                native_data = {**native_data, "_static_prop_shot": shot}
                if material is not None:
                    if any(row["status"]!="pass_recorded" for row in summary[:3]):
                        raise ValueError("Complete source, project/cast, and sound before staging this prop material")
                    native_data={**native_data,"native_existing_static_prop_pbr":material}
            if action == "sync_actor_location":
                native_data = {**native_data, "_location_shot": shot}
            if action in ("render_approved","render_dialogue_preview"):
                preview="dialogue" if action=="render_dialogue_preview" else ""
                native_data = {**data, "_render_approval": {"user_said": user_said, "target": render_target(root, story, part, segment=location, preview=preview)}}
                if location:
                    native_data["_workspace_segment"]=location
            if action in ("open_location_merge", "stage_location"):
                native_data = {**data, "_merge_location": location}
            opened,receipt=live.request_live(root,native_data,live.policy_from(detailed),mode="render_approved" if action=="render_dialogue_preview" else action)
            result["live"]={**opened,"receipt":receipt}
        except (OSError,ValueError,RuntimeError,KeyError,TypeError) as err:
            result["live"]={"status":"blocked","verified":False,"issues":[str(err)]}
        if action in ("render_approved","render_dialogue_preview"):
            result["notice"] = "Explicit user review for this export. Automatic QA results remain unchanged."
            result["render_authorized"] = result["live"].get("review_source") == "user"
        else:
            result["notice"] = "Explicit native preparation or progress save only. Resume the central worksheet to inspect the scene."
        return result
    result["live"] = {"verified":False,"status":"not_checked","issues":["Live scene not checked in inspect mode"]}
    # Fail fast when a known prerequisite blocks the requested action.
    preflight=[]
    if action=="render_check":
        if not board["ready"]:preflight.append("Storyboard incomplete: "+"; ".join(board["issues"][:3]))
        if not result["evidence_ready"]:
            preflight.append("Pending review rows: "+", ".join(pending[:12]) if pending else "Required review groups missing: "+", ".join(missing))
        try:
            if not data.get("project") or not board_module.expand(root,data["project"]).is_file():
                preflight.append("Target saved project missing")
        except (OSError,ValueError,TypeError) as err:
            preflight.append(str(err))
        if window is not None and window.windowTitle().rstrip().endswith("*"):
            preflight.append("Current scene modified; verified save required")
    elif action in ("start","resume") and not board["ready"]:
        preflight=["Finish the transcript-grounded storyboard first: "+"; ".join(board["issues"][:3])]
    result["preflight_blockers"]=preflight
    result["scope"]={"kind":"shot" if shot else "whole_part","shot":shot or None}
    result["scoped_verified"]=False
    result["native_ready_for_work"]=False
    if preflight:
        result["live"]={"verified":False,"status":"preflight_blocked","issues":preflight}
    if action != "inspect" and not preflight:
        try:
            if not data.get("project"):
                raise RuntimeError("Storyboard draft has no confirmed target iClone project; no native scene touched")
            live = _load_helper(root, "live_standard")
            if shot:
                segments=[g for g in data.get("work_segments",[]) if shot in g.get("shots",[]) and g.get("source_kind")=="story_scene"]
                if segments:
                    if len(segments)!=1:raise ValueError("Ambiguous storyboard segment")
                    seg=segments[0]
                    _,dst=live.project_paths(root,{**data,"_workspace_segment":seg["id"]})
                    if not dst.is_file():raise ValueError("Prepare declared segment project first")
                    audit_data={**audit_data,"project":seg["project"],"scene":seg["location"]}
            policy = live.policy_from(detailed)
            result["acting_policy"] = policy
            if action in ("start","resume"):
                # Automated timing writes use actual audible-source alignment.
                # Ordinary resume and isolated segments retain existing scope.
                check_audio=step in (4,5,6,7,8) and not data.get("work_segments")
                if check_audio:
                    import time
                    audit_data={**audit_data,"_check_audio_timing":True,"_prepare_expires":time.time()+150}
                if window is None:
                    snapshot, receipt = live.request_live(root,audit_data,policy,mode="summary")
                else:
                    snapshot, receipt = live.collect(audit_data,policy,window=window,mode="summary"),None
                scoped_cards=[card for card in board.get("cards",[]) if not shot or card.get("id")==shot]
                planned={a["actor"] for card in scoped_cards for a in card.get("execution",{}).get("actors",[]) if a.get("actor")}
                for card in scoped_cards:
                    if not card.get("frames"):continue
                    lo,hi=card["frames"]
                    for actor in card.get("execution",{}).get("actors",[]):
                        tracks=snapshot["actors"].get(actor["actor"],{})
                        actor["existing_body_clips"]=[c for c in tracks.get("body",[]) if c["end"]>lo and c["start"]<=hi]
                        actor["existing_face_clips"]=[c for c in tracks.get("face",[]) if c["end"]>lo and c["start"]<=hi]
                        actor["existing_motion_is_not_qa_pass"]=True
                        actor["preserve_existing_motion_unless_change_requested"]=True
                actual=set(snapshot["actors"])
                missing_by_shot={}
                for card in scoped_cards:
                    required={a["actor"] for a in card.get("execution",{}).get("actors",[]) if a.get("actor")}
                    if required-actual:
                        missing_by_shot[card["id"]]=sorted(required-actual)
                result["live"]={"verified":False,"status":"scene_ready","title":snapshot["title"],
                                "reported_project_path":snapshot.get("reported_project_path"),
                                "actors_present":sorted(actual),"missing_planned_actors":sorted(planned-actual),
                                "missing_actors_by_shot":missing_by_shot,
                                "actual_tracks":snapshot["actors"],"cuts":snapshot["cuts"],
                                "timeline":snapshot["timeline"],"frame":snapshot["frame"],
                                "camera":snapshot["camera"],"playback_performed":False,
                                "issues":[]}
                result["native_ready_for_work"]=True
                if check_audio:
                    timing=snapshot.get("audio_timing") or {"status":"unverified","plan_compatible":False,"issues":["Missing native audio timing measurement"]}
                    result["live"]["audio_timing"]=timing
                    if not timing.get("plan_compatible"):
                        result["native_ready_for_work"]=False
                        result["live"]["status"]="audio_timing_blocked"
                        result["live"]["issues"]=timing["issues"]
                        result["preflight_blockers"]=timing["issues"]
                        summary[2]["status"]="fail"
                        summary[2]["live_issues"]=timing["issues"]
                if planned-actual:
                    summary[1]["status"]="fail"
                    summary[1]["live_issues"]=["Missing planned actors: "+", ".join(sorted(planned-actual))]
            else:
                if window is None:
                    # No native seek until project identity is established by the fixed watcher.
                    snapshot, receipt = live.request_live(root, audit_data, policy)
                else:
                    snapshot, receipt = live.collect(audit_data, policy, window=window), None
                audit = live.evaluate(audit_data, policy, snapshot, record, root)
                result["live"] = {**audit, "status":"pass" if audit["verified"] else "fail", "receipt":receipt,
                                  "title":snapshot["title"]}
                result["scoped_verified"] = bool(shot and audit["verified"])
                result["live_verified"] = bool(not shot and audit["verified"])
                if not audit["verified"]:
                    summary[3]["status"]="fail"
                    summary[3]["live_issues"]=[{"shot":s["shot"],"issues":s["issues"]} for s in audit["shots"] if s["status"]!="pass"]
                continuity=[{"shot":s["shot"],"issues":s["continuity_issues"]} for s in audit["shots"] if s["continuity_issues"]]
                if continuity:
                    summary[7]["status"]="fail"
                    summary[7]["live_issues"]=continuity
                    if any(str(i["check"]).startswith("camera_") for s in continuity for i in s["issues"]):
                        summary[6]["status"]="fail"
                        summary[6]["live_issues"]=continuity
                saved = bool(snapshot["title"] and not snapshot["title"].rstrip().endswith("*") and data.get("project") and board_module.expand(root, data["project"]).is_file())
                result["saved_project_exists"] = saved
                result["ready_to_request_render_approval"] = bool(not shot and board["ready"] and audit["verified"] and result["evidence_ready"] and saved)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as err:
            result["live"]={"verified":False,"status":"blocked","issues":[str(err)]}
    next_row = next((r for r in summary if r["status"] != "pass_recorded"), None)
    if next_row is None and not result["live_verified"]:
        # Recorded work does not need to be rebuilt just because final playback has not run.
        next_row=summary[7]
    result["next_required_step"] = next_row["step"] if next_row else None
    result["allowed_step"] = result["next_required_step"]
    result["blocked_steps"] = [i for i in range(1,10) if next_row and i>next_row["step"]]
    result["requested_step_allowed"] = bool(step and next_row and step<=next_row["step"])
    result["may_advance"] = bool(result["live_verified"] and board["ready"] and not next_row)
    targeted=bool(shot and action in ("start","resume") and result["native_ready_for_work"]
                  and 2<=step<=7 and (step in (2,3) or not result["live"].get("missing_planned_actors")))
    if shot and action in ("start","resume") and 2<=step<=7:
        result["requested_step_allowed"]=targeted
    if targeted:
        # A targeted edit is not final delivery approval. Do not repeat unrelated recorded work.
        result["requested_step_allowed"]=True
        result["allowed_step"]=step
    work_step=step if targeted else result["next_required_step"]
    result["next_action"]={"step":work_step,"shot":shot or None,
                           "route":ROUTES[work_step-1] if work_step else None,
                           "mode":"work_from_existing_board" if result["native_ready_for_work"] else "review_or_resolve_blocker",
                           "use_existing_shot_cards":True,
                           "repeat_completed_steps":False}
    result["notice"]="Measured native data plus current visual/audio evidence required; pending/failed work cannot pass. No approval granted. No automatic save/render."
    if result["native_ready_for_work"]:
        result["notice"]="Live project and tracks inspected without playback. Use the existing shot execution cards; do only the requested or next pending work. This is not final QA. Use repair_check for one changed shot, review for deliberate whole-part QA, or render_check for the approved final export."
    if action in ("inspect","resume","start","repair_check") and work_step and board["ready"]:
        owner=_load_helper(root,"producer_supervision")
        guide=owner.part_continuation(story,part,work_step,data.get("shots",[]),rows,GROUPS[work_step-1],
             after=shot if action=="repair_check" else None, verified=result["scoped_verified"])
        if action in ("start","resume") and (not result["native_ready_for_work"] or
                result["live"].get("missing_planned_actors") or preflight):
            guide.update(mode="resolve_live_blocker",next_call=None)
            guide.pop("instruction",None)
        elif shot and action in ("start","resume"):
            guide={"scope":"whole_part_only","step":work_step,"mode":"inspect_current_shot",
                   "shot":shot,"candidate_routes":guide["candidate_routes"],"next_call":None,
                   "qa_pass":False,"render_authorized":False,
                   "instruction":"Inspect this card and its live tracks. After an edit run scoped repair_check with this step and shot."}
        elif action=="repair_check" and step and step!=work_step and result["scoped_verified"]:
            guide={"scope":"whole_part_only","step":work_step,"mode":"refresh_gate",
                   "next_call":{"tool":"central_work_standard","arguments":{"story":story,"part":part,"action":"producer_next"}},
                   "qa_pass":False,"render_authorized":False}
        if action in ("start","resume") and not shot and result["native_ready_for_work"]:
            # Keep checklist status for final review; a separate read-only route
            # can continue an exact unaffected shot without doing old paperwork.
            native_names={s.get("id"):s.get("native_camera_name") for s in data.get("shots",[])}
            advice_board={**board,"cards":[{**card,"native_camera_name":native_names.get(card.get("id"))}
                                            for card in board.get("cards",[])]}
            advice=owner.advise_live_scope(story,part,advice_board,result["live"],
                step=step or (4 if result["next_required_step"] in (1,2,3) else result["next_required_step"]),
                review_step=result["next_required_step"],
                blocked_shots=result["live"].get("missing_actors_by_shot",{}))
            if advice and (result["next_required_step"] in (1,2,3) or result["live"].get("missing_planned_actors")):
                guide=advice
        result["whole_part_continuation"]=guide
    if preflight:result["notice"] += " Preflight blocked; no native playback started. Resolve the listed blockers before retrying."
    if shot:result["notice"] += " Scoped shot work/check only; cannot pass the whole part or authorize render."
    if record:
        result["chat_report"] = reviewer.chat_compact(record, standards_loaded=True)
        if result["native_ready_for_work"]:
            result["chat_report"] += "\n\nตรวจสถานะฉากจริงแล้ว ไม่เล่นทั้งท่อนซ้ำ; ดำเนินงานตามบอร์ดเดิม"
        elif not result["live_verified"]:
            result["chat_report"] += "\n\nผลตรวจสดยังไม่ผ่านหรือยังไม่ครบ"
            for shot in result["live"].get("shots",[]):
                ci=shot.get("continuity_issues",[])
                if ci:
                    result["chat_report"] += "\n- " + shot["shot"] + ": " + "; ".join(
                        f'{i["check"]} {i.get("actor","")} {i.get("frames","")}' for i in ci)
    return result


def render_target(root,story,part,segment="",preview=""):
    """Existing part spec owns the whole-part export target."""
    root=Path(root).resolve()
    if not isinstance(story,str) or not story.strip() or story in (".","..") or any(c in story for c in "/\\\\:\\x00"):
        raise ValueError("Invalid story name")
    if type(part) is not int or part<1:raise ValueError("Invalid part")
    spec=json.loads(_read(root,root/"parts"/f"{story}_{part}.json"))
    if spec.get("story")!=story or str(spec.get("part"))!=str(part):raise ValueError("Part identity mismatch")
    board=_load_helper(root,"storyboard_plan")
    config=json.loads(_read(root,root/"paths.local.json"))
    video_root=Path(config["VIDEO"]).resolve(strict=True)
    dst=board.expand(root,spec["video"]).resolve()
    if dst.suffix.lower()!=".mp4" or video_root not in dst.parents or not dst.parent.is_dir():
        raise ValueError("Part video must be an MP4 in the configured Video folder")
    cuts=[];end=-1
    for item in spec.get("shots") or []:
        fs=item.get("frames")
        if not isinstance(fs,list) or len(fs)!=2 or any(type(f) is not int for f in fs) or fs[0]!=end+1 or fs[1]<fs[0] or not item.get("id"):
            raise ValueError("Storyboard frame ranges must be contiguous from zero")
        cuts.append((item["id"],fs[0]));end=fs[1]
    if not cuts or len({x[0] for x in cuts})!=len(cuts):raise ValueError("Missing or duplicate storyboard camera")
    project=board.expand(root,spec["project"]).resolve(strict=True)
    if not project.is_file():raise ValueError("Target project missing")
    # The configured SAVE folder, not a handoff/scratch folder, owns final production.
    if config.get("SAVE"):
        save_root=Path(config["SAVE"]).resolve(strict=True)
        if save_root not in project.parents:
            raise ValueError("Final project must be inside the configured SAVE folder: "+str(save_root))
    fps=spec.get("fps")
    if isinstance(fps,bool) or not isinstance(fps,(int,float)) or fps<=0:raise ValueError("Invalid storyboard fps")
    first=0; last=end; extra={}
    if segment:
        if not re.fullmatch(r"[1-9][0-9]*\.[1-9][0-9]*",segment) or not segment.startswith(f"{part}."):
            raise ValueError("Exact existing segment ID required")
        match=[x for x in spec.get("work_segments",[]) if x.get("id")==segment]
        if len(match)!=1:raise ValueError("Unknown or duplicate render segment")
        group=match[0]; chosen=group.get("shots",[])
        declared=f"{{SAVE}}/{story}/ท่อน{segment}.iProject"
        if group.get("project") != declared or group.get("source_kind") not in ("installed_default","story_scene"):
            raise ValueError("Segment is not the exact registered production project")
        base_project=project
        project=board.expand(root,group["project"]).resolve(strict=True)
        if not project.is_file() or project.parent!=base_project.parent or project.name!=f"ท่อน{segment}.iProject":
            raise ValueError("Segment project is outside the canonical story folder")
        ranges=[x["frames"] for x in spec["shots"] if x["id"] in chosen]
        mapped=[x for x in cuts if x[0] in chosen]
        if not mapped or [x[0] for x in mapped]!=chosen:raise ValueError("Segment shot order differs")
        first,last=ranges[0][0],ranges[-1][1]
        gaps=[x["id"] for x in spec["shots"] if first <= x["frames"][0] <= last and x["id"] not in chosen]
        other_ids={k for x in spec["work_segments"] if x.get("id")!=segment for k in x.get("shots",[])}
        if any(k not in other_ids for k in gaps):raise ValueError("Gap must be a declared insert in another project")
        dst=dst.with_name(segment+".mp4");cuts=mapped
        extra={"segment":segment,"project_last":last,"held_insert_ids":gaps}
        revision=spec.get("native_render_revision")
        if isinstance(revision,dict) and revision.get("segment")==segment:
            import hashlib
            digest=revision.get("old_sha256","")
            if set(revision)!={"segment","old_sha256"} or not re.fullmatch(r"[a-f0-9]{64}",digest) or not dst.is_file() or hashlib.sha256(dst.read_bytes()).hexdigest()!=digest:
                raise ValueError("Current delivery changed; revision refused")
            extra["replace_after_verification"]=str(dst)
            extra["old_sha256"]=digest
            dst=dst.with_name("."+segment+"-revision.mp4")
    if preview:
        if preview!="dialogue" or segment:raise ValueError("Exact dialogue preview requires the full, canonical project")
        cards={x["id"]:x for x in spec["shots"]}
        plan=spec.get("native_dialogue_face") or []
        ranges=[]
        for p in plan:
            card=cards.get(p["shot"],{})
            if card.get("frames")!=p["frames"] or not any(a["actor"]==p["actor"] and any(b.get("speech",{}).get("mode")=="dialogue" for b in a.get("beats",[])) for a in card.get("acting",[])):
                raise ValueError("Exact storyboard dialogue windows required")
            ranges.append(tuple(p["frames"]))
        if not 1<=len(ranges)<=6 or any(b[0]!=a[1]+1 for a,b in zip(ranges,ranges[1:])) or ranges[-1][1]-ranges[0][0]+1>fps*20:
            raise ValueError("Dialogue preview must be contiguous and no longer than 20 seconds")
        first,last=ranges[0][0],ranges[-1][1]
        dst=dst.with_name(f"ท่อน{part} - ตรวจปากและสีหน้า.mp4")
        extra={"preview":"dialogue","project_last":end}
    if dst.exists():raise ValueError("Output exists; do not overwrite: "+str(dst))
    return {"output":str(dst),"project":str(project),"first":first,"last":last,"cuts":cuts,"timeline_fps":fps,**extra}


def require_render_ready(root, story, part, window, user_approved=False, segment="", preview=""):
    if user_approved:
        import RLPy
        target = render_target(root, story, part, segment=segment, preview=preview)
        live = _load_helper(Path(root).resolve(), "live_standard")
        title = window.windowTitle()
        if title.rstrip().endswith("*") or live._reported_project_path(RLPy, title) != Path(target["project"]):
            raise RuntimeError("Save the exact open canonical part before rendering")
        return {"review_source": "user", "target": target}
    report=central_standard(root,story,part,action="render_check",window=window)
    if not report["ready_to_request_render_approval"]:
        details=report["storyboard"].get("issues",[])[:2] + report["live"].get("issues",[])[:2]
        if not report["live_verified"] and not report.get("preflight_blockers"): details.append("Live acting evidence incomplete or failed")
        if not report["evidence_ready"]: details.append("Pending review rows: "+", ".join(report["pending_rows"][:8]))
        if not report.get("saved_project_exists"): details.append("Verified saved project required")
        raise RuntimeError("Central worksheet blocked render: " + "; ".join(str(x) for x in details))
    return report

# Exact-part pre-production briefing: use the same worksheet and existing tools.
# This read-only operation never selects a project, bootstraps a part or sends a chat.
REF_ROOT=Path("plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools")
STANDARD_REFS=("work-standard.md","workflow-checklists.md","part-review.md")
def _prompt_clean(v):
    if isinstance(v,dict):return {k:_prompt_clean(x) for k,x in v.items() if not re.search(r"password|secret|token|api.?key|relay.?key|credential|authorization",k,re.I)}
    if isinstance(v,list):return [_prompt_clean(x) for x in v]
    return v

def _prompt_reference_paths(base):
    import ast
    tree=ast.parse((base/"mcp_server/server.py").read_text(encoding="utf-8-sig"))
    owner=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="skill_info")
    sections=next(n for n in owner.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="sections" for t in n.targets))
    values=ast.literal_eval(sections.value)
    if not isinstance(values,dict):raise ValueError("Invalid skill_info reference registry")
    return list(dict.fromkeys(values.values()))

def _prompt_module(base,rel,name):
    import importlib.util
    p=(base/rel).resolve()
    if base not in p.parents or not p.is_file():raise ValueError("Missing local owner: "+rel)
    spec=importlib.util.spec_from_file_location(name,p)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod

def _prompt_json(p):
    j=json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(j,dict):raise ValueError("Expected JSON object: "+str(p))
    return j

def _prompt_tools(base):
    import ast
    tree=ast.parse((base/"mcp_server/server.py").read_text(encoding="utf-8-sig"))
    owner=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="TOOLS" for t in n.targets))
    defs={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    legacy={"log","status","steps","rules","do_next_step","use_part","new_story","set_range","approve","clean_temp_files"}
    return [{"tool":n.id,"signature":n.id+"("+ast.unparse(defs[n.id].args)+")",
             "description":ast.get_docstring(defs[n.id]) or "",
             "route":"legacy compatibility; not a production write route" if n.id in legacy else "registered; verify loaded runtime before using"}
            for n in owner.value.elts]

def _prompt_standard_sections(base):
    import hashlib
    base=Path(base).resolve()
    sections=[]
    def add(path,required=False,label=None):
        if not path.is_file():
            if required:raise ValueError("Required briefing source unavailable: "+str(path))
            return
        raw=path.read_bytes()
        text=raw.decode("utf-8-sig")
        # Designated project docs only, not auth/config files. Drop literal secret assignments.
        text="\n".join(l for l in text.splitlines() if not re.search(r"(?i)^\s*(?:[A-Z_]*(?:API_KEY|PASSWORD|ACCESS_TOKEN|REFRESH_TOKEN|CLIENT_SECRET|RELAY_KEY)[A-Z_]*\s*[:=]|Authorization:\s*Bearer\s+\S+)",l))
        sections.append((label or str(path.relative_to(base)),text,hashlib.sha256(raw).hexdigest()))
    for name in STANDARD_REFS:add(base/REF_ROOT/"references"/name,True)
    if sorted(re.findall(r"(?m)^\|\s*([1-9])\s+",sections[0][1]))!=list("123456789"):
        raise ValueError("Central worksheet must contain all nine rows")
    for rel in _prompt_reference_paths(base):
        if rel in {"references/"+n for n in STANDARD_REFS}:continue
        rp=(base/REF_ROOT/rel).resolve()
        if (base/REF_ROOT).resolve() not in rp.parents:raise ValueError("Reference outside registered skill")
        add(rp,True)
    catalog=base/REF_ROOT/"references"/"script-catalog.md"
    if not any(title==str(catalog.relative_to(base)) for title,_,_ in sections):add(catalog)
    add(base/"AGENTS.md");add(base/"docs/BLENDER.md")
    if base==Path(__file__).resolve().parents[1]:
        d=Path.home()/".agents/skills/mcp-dino"
        add(d/"SKILL.md",label="Installed MCP Dino / SKILL.md")
        add(d/"references/3d-cad-material.md",label="Installed MCP Dino / 3D CAD Material")
    return sections

def portable_prompt_text(base,text):
    """Render reusable instructions against symbolic local roots, not this PC's drive.
    Never use this for native execution, stored receipts or actual filesystem paths."""
    import os
    base=Path(base).resolve()
    roots={}
    try:cfg=_prompt_json(base/"paths.local.json")
    except (OSError,ValueError,TypeError):cfg={}
    for key in ("DRIVE","SAVE","VIDEO","DESKTOP","MOTION","RL_ANIMATION"):
        value=cfg.get(key)
        if isinstance(value,str) and value.strip():roots[value.rstrip("/\\")]="{"+key+"}"
    roots[str(base)]="{STORY_ROOT}"
    roots[str(base.parent/"CC5 Characters")]="{CC5_ROOT}"
    for key,default in (("APPDATA",Path.home()/"AppData/Roaming"),("LOCALAPPDATA",Path.home()/"AppData/Local"),("USERPROFILE",Path.home())):
        roots[str(os.environ.get(key,default))]="{"+key+"}"
    # Documented runtime examples are location hints only. Discover actual installation.
    roots["C:/RGBMoCap"]="{RGBMOCAP_ROOT}"
    roots["C:/Windows"]="{SYSTEMROOT}"
    for raw,alias in sorted(roots.items(),key=lambda x:len(x[0]),reverse=True):
        if not raw or re.fullmatch(r"[A-Za-z]:",raw):continue
        pattern=r"[/\\]+".join(re.escape(x) for x in re.split(r"[/\\]+",raw))
        text=re.sub(pattern,lambda _:alias,text,flags=re.I)
    # Old source examples may have been authored under a different Windows profile.
    text=re.sub(r"(?i)\b[A-Z]:[/\\]+Users[/\\]+[^/\\\r\n\"<>]+(?=[/\\])","{USERPROFILE}",text)
    return text


def _drive_intake_guidance(base):
    """Use current project path settings, not a guessed or copied drive."""
    return """## รับโจทย์และค้นต้นฉบับจาก Drive
ถ้าขอบเขตยังไม่ชัด ให้ AI ถามผู้ใช้เพียงข้อมูลที่ยังขาด:
1. บท/ชื่อเรื่อง หรือช่วงบทที่จะทำคืออะไร?
2. ความยาวที่ต้องการเท่าไร (นาที:วินาที หรือช่วงเวลาเริ่ม–จบจากเสียงต้นฉบับ)?
ถ้าคำสั่งล่าสุดหรือข้อมูลจริงระบุชัดแล้ว ห้ามถามซ้ำ. ไม่ใช้ฉากเปิดค้างหรือเรื่องเก่าเดาแทนคำตอบ.
หลังผู้ใช้ตอบ ให้ AI ค้นเองผ่าน filesystem/Batch Read หรือ CLI ที่มีสิทธิ์อยู่แล้ว ไม่ให้ผู้ใช้หาไฟล์หรือพาธ/เลขท่อนเองหากข้อมูลชี้ได้แน่นอน. อ่านเฉพาะค่า DRIVE จาก paths.local.json ของโปรเจกต์ปัจจุบัน; ใช้ {DRIVE} ที่ resolve จากค่าของเครื่องที่กำลังทำงาน ไม่ใส่เลขไดรฟ์หรือ path ของเครื่องอื่นลงใน Prompt. หากไม่มีค่า DRIVE ให้ค้นตำแหน่งที่เชื่อมต่อจริงก่อนดำเนินการ. ตรวจเส้นทางจริงก่อนใช้. ถ้าชื่อเรื่องตรงทะเบียน stories/*.json ให้อ่านเฉพาะเรื่องนั้น ตรวจ name, folder, script_docx, master_audio, audio_dir, parts และช่วง master/transcript; resolve {DRIVE} จากค่าจริง. ค้นโฟลเดอร์และชื่อไฟล์บท/เสียงที่ตรงโจทย์ใน Drive ที่ตั้งไว้แบบอ่านอย่างเดียว หากตำแหน่งเดิมหายให้ค้นภายในโฟลเดอร์เรื่องนั้นก่อน ไม่ไล่เปิดข้อมูลเรื่องอื่น ไม่เดาจากชื่อคล้ายหรือเลือกไฟล์แรกที่เจอ.
ตรวจบทจริงและเสียงจริงว่าเป็นฉบับเดียวกัน. ความยาวเป้าหมายของผู้ใช้ไม่ใช่ระยะเวลา WAV ที่วัดแล้ว: ตรวจ duration, ช่วงเวลา และ transcript JSON คู่กับ WAV ที่ตัดแล้วจริง. ถ้าเป็นช่วงของ master audio ให้ตรวจช่วงเริ่ม–จบและขอบเขตบทก่อนวางแผนตัดด้วยเครื่องมือเดิม; ยังไม่เขียนทับไฟล์หรือเปลี่ยนทะเบียนงานโดยพลการ. ห้ามสมมุติ transcript หรือใช้ master WAV แทน cut WAV. ถ้าจับคู่เรื่อง/ท่อน/ช่วงได้เพียงหนึ่งชุด ให้ใช้ scope จริงและเรียก central_work_standard(action="prepare_prompt", story=<exact story>, part=<exact integer>) ตาม schema จริง; หากไม่มีทะเบียนเรื่อง ให้ตรวจขั้นเตรียมเรื่องตามคู่มือเดิมก่อนเริ่มเขียน. ถ้ามีหลายฉบับหรือช่วงที่ไม่ชัด ให้แสดงเฉพาะตัวเลือกที่พบและถามจุดกำกวมเท่านั้น. หาก Drive หรือไฟล์จำเป็นเข้าไม่ได้ ให้แจ้งสิ่งที่ค้นแล้วและจุดติดจริง ไม่อ้างว่าอ่านแล้ว.
เมื่อผู้ใช้สั่งให้เตรียมและแบ่งท่อนจริง ให้ใช้ทะเบียนเรื่อง stories/<ชื่อเรื่องจริง>.json และ schema/เส้นทางเตรียมเรื่องเดิมที่ตรวจแล้ว บันทึกแผนท่อนทุกท่อนที่ได้รับอนุญาตพร้อม n (จำนวนเต็ม), master (เวลาเริ่ม-จบจริง), บท/เนื้อหา, cast, scenes และข้อมูลต้นฉบับที่ยืนยันแล้ว เพื่อให้ Studio Hub อ่านรายการใหม่และสร้าง Prompt ฉบับเต็มรายท่อนได้ทันที; ไม่หยุดที่รายชื่อท่อนในแชต ไม่ทำแผนซ้ำหรือสร้างทะเบียนซ้อน. ถ้ายังขาดต้นฉบับ/สิทธิ์ ให้ระบุสิ่งที่ขาด ไม่สมมุติข้อมูล. เลือกท่อนที่มีอยู่แล้วให้ใช้ exact part plan ไม่ถามชื่อเรื่อง/ความยาวซ้ำ. การรับข้อมูลและค้นหาเป็น read-only pre-production. การคัดลอก Prompt ไม่ใช่อนุญาตให้เปิดฉาก เปลี่ยนไทม์ไลน์ ใช้เครดิต เซฟ หรือเรนเดอร์. หลังตรวจต้นฉบับแล้ว ใช้มาตรฐานกลางและสิทธิ์เดิมต่อจนถึงขอบเขตที่สั่ง.
"""

def production_contract():
    return """## คำสั่งปฏิบัติงานจนจบตามขอบเขตที่ผู้ใช้อนุญาต
เมื่อผู้ใช้สั่งผลิตงานจริง ให้ AI เป็นผู้ลงมือทำเอง ไม่หยุดที่แผนหรือรายงานว่าพร้อม: รับเฉพาะข้อมูลที่ขาด ค้นต้นฉบับเอง ตรวจขอบเขตและสิทธิ์จริง อ่านมาตรฐานทุกขั้น วางแผนและเรียกเครื่องมือเดิมที่ตรงงาน ดำเนินทุกขั้นที่เกี่ยวข้องซึ่งยังไม่ผ่าน ตรวจหลักฐาน แก้ไขเฉพาะจุด แล้วเดินต่อจนถึงผลส่งมอบตามคำสั่งล่าสุดหรือข้อจำกัดจริง. ไม่ทำซ้ำขั้นที่ผ่านแล้ว ไม่ให้ผู้ใช้คอยกดหรือเลือกเครื่องมือแทน. เมื่อเริ่มเรื่องใหม่ให้ถามบทและความยาวที่ยังขาดแล้วค้นจาก DRIVE ของเครื่องนั้นเอง; หากข้อมูลครบให้ลงมือโดยไม่ถามซ้ำ. หากเป็นงานเฉพาะจุดให้จำกัดตามงานที่สั่ง. หากขอเพียงพรอมป์ให้ส่งคำสั่งฉบับเต็ม ไม่เริ่มผลิตเอง. ใช้ central_work_standard(action="producer_next") แบบอ่านอย่างเดียวเพื่ออ่านขั้นถัดไป/ชื่อช็อตจริงและจุดติดจากใบตรวจเดิมหลังผลงานแต่ละรอบ; Dino Dot เป็น Worker ที่ผู้ใช้เลือก ไม่ใช้ Codex/Luna สำหรับเส้นทาง Goal นี้; ใช้ python -m mcp_server.openplugin.producer_runtime status / claim / settle ตาม docs/LIVE_WORKSPACE.md เมื่อผู้ใช้มอบ Goal จริง ตรวจหลักฐานจาก owner หลังแต่ละรอบ ไม่ถือข้อความจบว่าเสร็จ. อย่าสร้างหรือรีเซ็ต Goal แทนผู้ใช้ และอย่าเขียนงานซ้ำเมื่อ lease ค้าง. การคัดลอกพรอมป์ไม่ใช่การรัน AI หรืออนุมัติการเซฟ เรนเดอร์ ใช้เครดิต หรือข้าม gate. หยุดเมื่อสิทธิ์ หลักฐาน หรือข้อมูลจำเป็นไม่พร้อมจริง และระบุสิ่งที่ต้องแก้ให้ชัด. ห้ามอ้างว่าทำเสร็จจาก exit code หรือผลทดลองแทนงานจริง.
"""


def build_intake(base):
    """Full source-backed starting prompt when no story/part is selected."""
    base=Path(base).resolve()
    sections=_prompt_standard_sections(base)
    registry=_prompt_tools(base)
    blocks=["# STUDIO HUB — เริ่มงาน iClone (ยังไม่ได้เลือกงาน)\n"
            "หน้าที่แรกคือถามบทและความยาวที่ยังขาดตามหัวข้อถัดไป แล้วค้นต้นฉบับเอง. "
            "ยังไม่มีข้อมูลเฉพาะท่อน จึงไม่อนุญาตให้เลือกงานเก่าหรือเริ่มผลิตโดยเดา. "
            "กฎรับโจทย์นี้ใช้ก่อนคำแนะนำทั่วไปของ Catalog เมื่อยังไม่ได้เลือกงาน.",
            production_contract(),_drive_intake_guidance(base),
            "## เครื่องมือ Story MCP ที่ลงทะเบียนจริง\n"+json.dumps(registry,ensure_ascii=False,indent=2),
            "## มาตรฐานกลางและคู่มือเครื่องมือฉบับเต็ม"]
    blocks.extend("### SOURCE: "+title+"\nSHA-256: "+digest+"\n"+text for title,text,digest in sections)
    return portable_prompt_text(base,"\n\n".join(blocks))


def build_part(base,story,part):
    """Full exact-part briefing from authoritative sources; no scene/state mutation."""
    import hashlib,wave
    base=Path(base).resolve()
    if not isinstance(story,str) or not story.strip() or story.startswith("_") or story in (".","..") or any(c in story for c in '/\\:*?"<>|\x00') or type(part) is not int or part<1:
        raise ValueError("Explicit safe story and positive integer part required")
    story_path=(base/"stories"/(story+".json")).resolve()
    if story_path.parent!=(base/"stories").resolve():raise ValueError("Story path outside owner")
    data=_prompt_json(story_path)
    if data.get("name")!=story:raise ValueError("Story identity mismatch")
    parts=data.get("parts",[])
    found=[(i,x) for i,x in enumerate(parts) if isinstance(x,dict) and str(x.get("n"))==str(part)]
    if len(found)!=1:raise ValueError("Exact part missing or ambiguous in story plan")
    index,plan=found[0]
    sections=_prompt_standard_sections(base)
    registry=_prompt_tools(base)
    board=_prompt_module(base,"mcp_server/openplugin/storyboard_plan.py","prompt_board_owner")
    spec_path=base/"parts"/f"{story}_{part}.json"
    spec=_prompt_json(spec_path) if spec_path.is_file() else None
    if spec is not None and (spec.get("story")!=story or str(spec.get("part"))!=str(part)):
        raise ValueError("Part spec identity mismatch")
    blockers=[]
    wav=(spec or {}).get("wav") or str(data.get("audio_dir") or ("{DESKTOP}/"+story+"/เสียงที่ตัดแล้ว")).rstrip("/\\")+"/ท่อน"+str(part)+".wav"
    project=(spec or {}).get("project") or "{SAVE}/"+story+"/ท่อน"+str(part)+".iProject"
    video=(spec or {}).get("video") or "{VIDEO}/"+story+"/"+str(part)+".mp4"
    audio={"declared_wav":wav,"status":"unverified"}
    try:
        transcript,duration,_,segments=board.source(base,{"wav":wav})
        wp=board.expand(base,wav)
        with wave.open(str(wp),"rb") as a:
            audio.update(sample_rate=a.getframerate(),channels=a.getnchannels(),sample_width=a.getsampwidth())
        audio.update(status="cut_duration_and_transcript_validated",wav=str(wp),wav_bytes=wp.stat().st_size,
                     wav_sha256=hashlib.sha256(wp.read_bytes()).hexdigest(),transcript_file=str(transcript),
                     duration_seconds=duration,segments=segments,segment_count=len(segments),
                     speaker_validation="Listen to actual audio; timed text alone does not verify exact speaker boundaries.")
    except (OSError,ValueError,KeyError,TypeError,wave.Error,EOFError) as e:
        blockers.append("Cut WAV/transcript: "+str(e));audio["status"]="blocked"
    worksheet={"status":"part_spec_not_created","live_verified":False,"render_authorized":False,
               "steps":[{"step":n,"status":"pending"} for n in range(1,10)]}
    record=None
    if spec is not None:
        worksheet=central_standard(base,story,part,action="inspect")
        worksheet["status"]="recorded_inspection_only"
        if not worksheet.get("storyboard",{}).get("ready"):
            blockers.extend("Storyboard: "+str(x) for x in worksheet.get("storyboard",{}).get("issues",[]))
        if worksheet.get("record"):
            rp=Path(worksheet["record"]).resolve()
            if (base/"deliverables").resolve() not in rp.parents:raise ValueError("Review path outside deliverables")
            record=_prompt_json(rp)
            if record.get("story")!=story or str(record.get("part"))!=str(part):raise ValueError("Review identity mismatch")
    elif list((base/"deliverables"/story).glob(f"ท่อน{part}_*/ท่อน{part}_บันทึกตรวจงาน.json")):
        blockers.append("Existing review without part spec; inspect before rebuilding")
    def file_evidence(value):
        if not isinstance(value,str) or not value:return None
        try:
            q=board.expand(base,value).resolve()
            return {"declared":value,"path":str(q),"exists":q.is_file(),"bytes":q.stat().st_size if q.is_file() else None}
        except (OSError,ValueError,TypeError) as e:return {"declared":value,"status":"unresolved","reason":str(e)}
    cast={x for x in plan.get("cast",[]) if isinstance(x,str)}
    scenes={x for x in plan.get("scenes",[]) if isinstance(x,str)}
    for shot in (spec or {}).get("shots",[]):
        for a in shot.get("acting",[]):
            if isinstance(a,dict) and isinstance(a.get("actor"),str):cast.add(a["actor"])
    if isinstance((spec or {}).get("scene"),str):scenes.add(spec["scene"])
    sources=(spec or {}).get("location_sources",{})
    if isinstance(sources,dict):scenes.update(sources)
    defs={k:v for k,v in data.get("characters",{}).items() if k in cast or any(k.startswith(n+" (") or k.startswith(n+" —") or n.startswith(k+" (") or n.startswith(k+" —") for n in cast)}
    locations={k:v for k,v in data.get("scenes",{}).items() if k in scenes}
    def adjacent(i,last):
        if not 0<=i<len(parts):return None
        x=parts[i];n=str(x.get("n",""))
        a={k:x[k] for k in ("n","master","content","scenes","cast","plan","status") if k in x}
        a["boundary_transcript"]=x.get("transcript",[])[-2:] if last else x.get("transcript",[])[:2]
        if re.fullmatch(r"\d+(?:\.\d+)?",n):
            pp=base/"parts"/f"{story}_{n}.json"
            if pp.is_file():
                z=_prompt_json(pp)
                if z.get("story")==story and str(z.get("part"))==n:
                    a["boundary_shots"]=z.get("shots",[])[-2:] if last else z.get("shots",[])[:2]
                    a["project_evidence"]=file_evidence(z.get("project"));a["video_evidence"]=file_evidence(z.get("video"))
        return a
    context={"story":story,"part":part,"source_story_file":str(story_path),
      "story_metadata":{k:data[k] for k in ("folder","script_docx","script_split","master_audio","audio_dir","save_dir","video_dir","teacher_range","story_plan_ok","teacher_range_confirmed","reference_clips") if k in data},
      "exact_story_plan":plan,"cut_audio_and_timed_transcript":audio,
      "speech_requirements":worksheet.get("speech_requirements") or board.speech_requirements(spec or {},audio.get("segments",[]),audio["status"]=="cut_duration_and_transcript_validated"),
      "cast_and_variants":defs,"scene_sources":locations,
      "scene_file_evidence":{k:file_evidence(v.get("file")) for k,v in locations.items() if isinstance(v,dict)},
      "existing_part_spec":spec,"previous_part_read_only":adjacent(index-1,True),"next_part_read_only":adjacent(index+1,False),
      "canonical_project":file_evidence(project),"canonical_video":file_evidence(video),
      "central_worksheet_inspection":worksheet,"existing_review_record":record,"source_blockers":blockers,
      "live_scene_status":"Read-only briefing does not inspect live scene. Verify exact live state before writes."}
    intro=f"""# คำสั่งผลิตงานฉบับเต็ม — {story} ท่อน {part}
เป้าหมายเดียวคือเรื่องและท่อนที่ระบุ ทำตามบทและเสียงจริงด้านล่างจนถึงจุดส่งมอบตามมาตรฐานกลาง ไม่ย้อนผลิตท่อนเก่า ไม่เปลี่ยนเป้าหมายเอง ข้อมูลนี้เป็น Pre-production brief แบบอ่านอย่างเดียว ไม่ใช่การอนุมัติเรนเดอร์ ถ้าผู้ใช้ขอเพียง Prompt ให้ส่งข้อความนี้กลับโดยไม่เริ่มผลิต ถ้าได้รับคำสั่งผลิตแล้วให้ทำต่อจากขั้นที่อนุญาต
## ก่อนเริ่มงาน
1. ตรวจ Dino diagnostics, MCP, plugin_capabilities และ central_work_standard ของเรื่อง/ท่อนจริง ตรวจสถานะที่ผ่าน/ค้าง/ผิดจากใบตรวจ ห้ามแย่งแก้ฉากกับ AI อื่น ห้ามใช้สถานะเก่าแทนเป้าหมาย
2. อ่านบทและฟัง WAV จริง เทียบเวลา ความยาว ผู้พูด/ผู้บรรยาย และความต่อเนื่อง ตรวจตัวละครรุ่น ชุด ใบหน้า ฉาก พร็อพ ตำแหน่งและทรัพยากรจริง ห้ามแต่งข้อมูลที่ขาด
3. วิเคราะห์ beat และอารมณ์ก่อนสร้างภาพ: เหตุการณ์ การแสดง ท่าทาง ทิศสายตา การเดิน มือ จุดสัมผัส ช่วงพูด การตอบสนอง แสง สี เวลาและพื้นที่จริง คิดแผนเฉพาะท่อนละเอียดพร้อมเหตุผลเลือกเครื่องมือ
4. สร้างภาพร่าง storyboard ให้เห็นในแชตก่อนเขียนฉาก ตรวจความตรงบทและความต่อเนื่อง ระบุ shot ID, เวลาและ inclusive frames, subject, ขนาดภาพ/เลนส์/มุม/ระยะเคลื่อนกล้อง cm, 180-degree axis, eyeline, blocking, foreground/background, DOF เปิดหรือปิด/จุด focus/เหตุผล, acting per actor, travel, motion/face/gaze/blink/lip sync, prop contact, lighting, cut motivation และหลักฐานที่จะตรวจ
5. ไม่ตัดกล้องทุกบรรทัดเสียง ไม่สลับมุมใกล้คล้ายกันซ้ำ ไม่ข้ามแกน ใช้มุมกว้างเมื่อจำเป็นต้องสื่อพื้นที่ ใช้มุมใกล้เมื่อมีน้ำหนักอารมณ์ กล้องล็อกหรือเคลื่อนตามเหตุผลจริง ไม่ใช้ท่านิ่งแทนการเดิน
6. เมื่อบอร์ดพร้อมให้ทำงานตามเกณฑ์ตรวจฉบับเต็มทั้ง 9 ขั้นที่แนบ ใช้ central start/resume และ scope จริง ตรวจ schema และ dry-run ก่อน write ทุก batch ที่ต้องใช้ guard ทำ repair_check เฉพาะส่วนแก้และรอยต่อ ใช้ใบตรวจงานเดิม ไม่สร้างระบบ checklist/queue/อนุมัติใหม่
7. ตรวจภาพจริง native readback, timeline playback และเสียงจริง แก้เฉพาะข้อผิดพลาดที่พบ ไม่ถือภาพ generated เป็นหลักฐานฉาก ไม่อ้างผ่านจาก key/readback อย่างเดียว ทำ full review และ save_progress ไฟล์เดียวตาม canonical path เรนเดอร์เฉพาะเมื่อผู้ใช้อนุมัติจริงสำหรับท่อนนี้ เก็บ automatic QA ตามจริง
8. ทำงานต่อในขอบเขตที่ได้รับจนถึงผลจริง ไม่หยุดเพียงรายงานแผน บันทึกเริ่ม/ติด/เสร็จและหลักฐานในระบบเดิม ส่งคำสั่งกำกับงานฉบับละเอียดในแชตที่ผู้ใช้สั่งโดยตรงเป็นขั้นบังคับ ไม่ใช้ส่วนขยาย Relay การผูกห้อง หรือการยิงข้อความอัตโนมัติ ผู้ใช้คัดลอกไป AI อื่นได้เอง
เมื่อสั่งผลิตทั้งท่อน ให้เรียก producer_next เลือก candidate_routes ตามงานและลงมือด้วยเครื่องมือที่ลงทะเบียนไว้ จบกล้องเป็นจุดตรวจภายในขั้นเดิม ตรวจหลักฐานจริงและใช้ whole_part_continuation.next_call หลัง repair_check ที่ผ่านเพื่อไปกล้องถัดไปทันที ห้ามรอผู้ใช้พิมพ์ต่อทีละกล้อง เมื่อถึง review_gate_evidence ให้ตรวจความครบทุกการ์ด ลงหลักฐานในใบตรวจเดิมแล้วอ่าน producer_next ใหม่ ถ้าตรวจไม่ผ่านให้ซ่อมเฉพาะจุด ไม่ข้ามขั้น ไม่ย้อนทำงานที่ผ่านแล้ว ไม่ขยายขอบเขตคำสั่งเฉพาะช็อต
## คำสั่งเฉพาะท่อนก่อนส่งต่อ
AI ผู้รับคำสั่งสั้นเป็นผู้รับผิดชอบวิเคราะห์ข้อมูลจริงด้านล่างและเขียนคำสั่งกำกับงานเฉพาะท่อน (production direction) ให้ครบก่อนส่งต่อ: แยกเหตุการณ์ตามเวลาจริง, เลือกรุ่นตัวละคร, กำหนด beat/shot, เหตุผลของมุมและจุดตัด, ท่าทาง/เสียง/สายตา, ฉาก/พร็อพ, วิธีเลือกเครื่องมือหลักและสำรอง, จุดตรวจและหลักฐานที่ต้องได้ ระบุสิ่งที่ต้องยืนยันหน้างาน ห้ามแต่งข้อมูลที่ยังไม่มี ส่งคำสั่งกำกับนี้พร้อม briefing ฉบับเต็มและเอกสารอ้างอิง ไม่ส่งแค่คำสั่งทั่วไปหรือรายการเครื่องมือ ทุกคำสั่งเริ่มท่อนใหม่ เช่น ทำท่อนที่ 8 ต้องส่งคำสั่งกำกับฉบับพร้อมคัดลอกกลับในแชตนี้เองก่อนสร้าง storyboard โดยไม่ต้องให้ผู้ใช้สั่ง prepare_prompt ซ้ำ แนบเกณฑ์ตรวจครบทุกขั้นและวิธีเลือก/เรียกเครื่องมือที่เกี่ยวข้องจากข้อมูลจริง ไม่ส่งเพียงรายงานว่าอ่านแล้วหรือหัวข้อสั้น ๆ ถ้าผู้ใช้สั่งผลิตอยู่แล้ว ให้ดำเนินขั้นต่อไปตาม gate เดิมหลังแสดงคำสั่ง ไม่ต้องรอการคัดลอกกลับ ถ้าขอเฉพาะคำสั่ง ให้จบที่ข้อความเท่านั้น
## เลือกเครื่องมือให้ตรงงาน
- iClone Story: central_work_standard, scene_command, skill_info, plugin_capabilities, snap_current และ native tool ที่รองรับจริง อ่าน signature, allowed step, shot execution card และ guard ตามคู่มือ ไม่ใช้ Preview/Python Live ที่เลิกใช้
- Motion/pose/face/lipsync: native RLPy/Command Bridge, AccuPOSE ที่รองรับ, RGB MoCap เมื่อมีวิดีโอ motion จริง ตรวจ motion clip, rig, gaze, expression, blink, lip timing และการสัมผัสจริง
- ภาพ/Storyboard: ใช้เครื่องมือสร้างภาพที่ AI รับงานเข้าถึงจริง รักษา reference ตัวละครและบท แยกภาพร่างออกจาก native capture ไม่สมมุติว่ามี Image MCP หรือ image_gen ภายนอกที่ยังไม่ได้เชื่อม
- CC5: ใช้ workflow ของ CC5 Studio/material/UV ที่มีจริง ตรวจ character, texture maps, face, hair, clothing, normals และ UV ไม่สร้างภาพแทนการแก้ embedded textures
- พร็อพ/CAD: Forma/Sculta ก่อน Blender สำหรับ hard-surface mesh ที่เหมาะสม SolidCraft สำหรับ B-rep/STEP ที่ต้องแม่นยำ Blender สำหรับ geometry/rig/UV/export และ PickWalk เมื่อเหมาะกับ bone/mesh selection
- วัสดุ: ambientCG/Poly Haven สำหรับ PBR, Material Maker MCP หรือ Blender native procedural/bake เมื่อจำเป็น ตรวจ license, normal GL/DX, color space, scale, roughness/metallic, UV และภาพจริง
- 2.5D/PlayBanana-style projection ยังเป็นทางเลือกทดลองฉากไกล ต้องตรวจ parallax, contact shadows, occlusion, actor scale, FOV และสิทธิ์ export จริงก่อนเปลี่ยนระบบผลิต ไม่แทนพื้นที่ interaction ด้วยภาพแบน
- Dino: diagnostics แล้วเลือก specialized MCP/native API ก่อน shell/filesystem/API/DOM/accessibility/mouse ตามงาน Batch งานอิสระ ใช้ Codex เฉพาะเมื่อผู้ใช้อนุญาตในงานนี้ ให้ผู้เขียนฉากจริงคนเดียว ไม่เดา endpoint หรือข้าม permission
- คู่มือด้านล่างคือ snapshot จาก source ปัจจุบัน ไม่ใช่หลักฐานว่าเครื่องมือทุกตัวเชื่อมต่อใน AI ที่รับงาน ตรวจ installed/loaded/connected และ readiness จริงก่อนใช้ หากคู่มือเก่าขัดกับมาตรฐานกลางล่าสุด ให้ยึดมาตรฐานกลางและ native guard ห้ามคัดลอกคำสั่ง Preview เก่ามาใช้ผลิตงาน
"""
    speech_rule=("## Timed speech / Lip Sync contract\n"
        "When planning, listen to the exact cut WAV; assign each actor beat speech.mode (silent, listen, narration_only, dialogue). "
        "Dialogue must reference actual 1-based cut transcript speech.segment_ids and inclusive frames in the existing Part Spec. "
        "The speech_requirements in prepare_prompt, resume and producer_next derives from the same plan and audio timestamps. "
        "Resolve uncertain speakers from actual audio; never lip-sync listeners or invent dialogue. Required/unmapped means work or verification remains; unknown is not not_required. "
        "Check actual viseme tracks and same-camera audiovisual playback for all required actor/shot windows. Key readback and a generic recorded PASS do not prove lip sync. "
        "When finished, perform one whole-part review using central_work_standard(action=review), watch/listen to the actual part and record scoped evidence. "
        "Preserve existing internal gates, single-writer and save/render approvals. Studio Hub source dots are not replacement production gates.")
    blocks=[intro,speech_rule,production_contract(),_drive_intake_guidance(base),"## ข้อมูลจริงเฉพาะท่อนและใบตรวจงาน\n"+json.dumps(_prompt_clean(context),ensure_ascii=False,indent=2)]
    blocks.append("## เครื่องมือ Story MCP ที่ลงทะเบียนจริงใน server.py\n"+json.dumps(registry,ensure_ascii=False,indent=2))
    blocks.append("## มาตรฐานกลางฉบับเต็ม และคู่มือเครื่องมือจากต้นทาง")
    blocks.extend("### SOURCE: "+title+"\nSHA-256: "+digest+"\n"+text for title,text,digest in sections)
    blocks.append("ตรวจ source_blockers และใบตรวจก่อนเสมอ หากยังไม่มี spec ให้สร้างบอร์ดตามเสียงจริงในขั้น 1 หลังได้รับคำสั่งผลิต ไม่เปิดฉากก่อนบอร์ดพร้อม หากมีงานผ่านแล้วให้นำกลับมาใช้ ไม่ผลิตซ้ำ ไม่อ้างว่า briefing เป็น live QA.")
    return portable_prompt_text(base,"\n\n".join(blocks))
