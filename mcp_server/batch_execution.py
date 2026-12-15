"""Bounded orchestration of existing Story Tools. No new scene authority.

Every action calls the existing registered owner. A plan is sequential, not
atomic; stop at the first blocked/unknown result and never replay a write.
"""
from __future__ import annotations
import importlib.util
import json
import re
import time
import uuid
from pathlib import Path, PureWindowsPath

NATIVE = {
    "prepare_cast": (2, {"cast_already_present","cast_staged"}),
    "prepare_sound": (3, {"already_imported_mix_verified","sound_imported_mix_verified"}),
    "prepare_pose_base": (4, {"pose_base_ready"}),
    "prepare_held_prop": (4, {"held_prop_staged"}),
    "refine_held_grip": (4, {"grip_refined"}),
    "prepare_lipsync": (5, {"silent_visemes_readback"}),
    "prepare_static_prop": (6, {"static_prop_staged"}),
    "prepare_expressions_lighting": (6, {"expressions_lighting_applied"}),
    "prepare_camera_sequence": (7, {"camera_sequence_ready"}),
    "adjust_lighting": (7, {"expressions_lighting_applied"}),
    "capture_review_stills": (8, {"stills_captured"}),
    "save_progress": (9, {"already_saved","saved_progress"}),
    "inspect_sound": (3, {"sound_inventory"}),
    "audio_mix_probe": (3, {"mix_measured"}),
    "inspect_location_sources": (2, {"location_sources_inspected"}),
}
READ_NATIVE={"inspect_sound","audio_mix_probe","inspect_location_sources"}
CENTRAL={"inspect","resume","repair_check","review","render_check"} | set(NATIVE)
ID=re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
MAX_STEPS=12
MAX_BYTES=192000

def _load_bridge(root):
    p=root/"mcp_server/openplugin/story_command_bridge.py"
    spec=importlib.util.spec_from_file_location("batch_bridge_validator",p)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def _object(value):
    if isinstance(value,str):value=json.loads(value)
    if not isinstance(value,dict):raise ValueError("Tool did not return an object")
    return value

def _validate(root,story,part,batch):
    if (not isinstance(story,str) or not story.strip() or story in (".","..") or
            any(c in story for c in "/\\:\x00") or type(part) is not int or part<1):
        raise ValueError("Exact story and positive part required")
    root=Path(root).resolve();p=(root/"parts"/f"{story}_{part}.json").resolve()
    if p.parent!=(root/"parts").resolve() or not p.is_file():
        raise ValueError("Batch requires an existing exact part spec; no bootstrap")
    spec=json.loads(p.read_text(encoding="utf-8-sig"))
    if spec.get("story")!=story or str(spec.get("part"))!=str(part):
        raise ValueError("Part identity mismatch")
    if not isinstance(batch,dict) or set(batch)-{"steps","dry_run","expected_scene"}:
        raise ValueError("batch allows only steps, dry_run, expected_scene")
    if type(batch.get("dry_run",True)) is not bool:raise ValueError("dry_run must be boolean")
    if len(json.dumps(batch,ensure_ascii=False).encode("utf-8"))>MAX_BYTES:raise ValueError("Batch too large")
    steps=batch.get("steps")
    if not isinstance(steps,list) or not 1<=len(steps)<=MAX_STEPS:
        raise ValueError("Provide 1..12 explicit ordered steps")
    scene=batch.get("expected_scene","")
    if not isinstance(scene,str) or len(scene)>512:raise ValueError("Invalid expected_scene")
    # The existing bridge additionally checks the exact live window title.
    target=PureWindowsPath(str(spec.get("project") or "")).name
    if scene and (not target or scene.strip().rstrip("*").strip().casefold() not in
                  {target.casefold(),("iClone 8 - "+target).casefold()}):
        raise ValueError("Expected scene title does not identify this part's project")
    shots=[x.get("id") for x in spec.get("shots",[]) if isinstance(x,dict)]
    ids=set();out=[];bridge=None
    for i,entry in enumerate(steps,1):
        if not isinstance(entry,dict):raise ValueError("Step must be an object")
        a=entry.get("action");sid=entry.get("id",f"step{i:02d}");shot=entry.get("shot","")
        if not isinstance(a,str) or a not in CENTRAL|{"scene_command"}:raise ValueError("Unsupported batch action (no render, arbitrary code or nested batch)")
        if not isinstance(sid,str) or not ID.fullmatch(sid) or sid in ids:raise ValueError("Invalid/duplicate step ID")
        ids.add(sid)
        if not isinstance(shot,str) or shot and shots.count(shot)!=1:raise ValueError("Unknown/ambiguous exact shot")
        allowed={"id","action","shot","step","detail"}
        st=entry.get("step",0)
        if type(st) is not int or not 0<=st<=9 or type(entry.get("detail",False)) is not bool:raise ValueError("Invalid step/detail")
        item={"id":sid,"action":a,"shot":shot,"step":st,"detail":entry.get("detail",False)}
        if a=="scene_command":
            allowed|={"ops","edits","dry_run","timeout_ms"}
            if st or item["detail"]:raise ValueError("Bridge step uses existing native gate, not an overridden step/detail")
            if not scene:raise ValueError("Bridge actions need batch.expected_scene")
            if bridge is None:bridge=_load_bridge(root)
            ops=entry.get("ops",[]);edits=entry.get("edits");dry=entry.get("dry_run",True)
            timeout=entry.get("timeout_ms",3000)
            if type(dry) is not bool or type(timeout) is not int or not 100<=timeout<=60000:raise ValueError("Invalid bridge dry_run/timeout")
            request={"version":bridge.VERSION,"id":uuid.uuid4().hex,"scene":scene,"ops":ops}
            if edits is not None:
                request.update(edits=edits,dry_run=dry)
                if not dry and not shot:raise ValueError("Actual edits require one exact shot")
                if not dry:
                    kinds={7 if e.get("op") in ("camera_create","camera_set_keys") else 4 for e in edits if isinstance(e,dict)}
                    if len(kinds)!=1:raise ValueError("One native edit step/shot per item")
                    if any(e.get("op")=="accupose_prepare" for e in edits if isinstance(e,dict)):
                        raise ValueError("Interactive AccuPOSE preparation must stay outside unattended batch")
            elif "dry_run" in entry:raise ValueError("Bridge dry_run requires edits")
            bridge.validate(request)
            item.update(ops=ops,edits=edits,dry_run=dry,timeout_ms=timeout,expected_scene=scene)
        elif a in NATIVE:
            required=NATIVE[a][0]
            if st not in (0,required):raise ValueError("Native action step mismatch")
            item["step"]=required
            if bool(shot)!=(a=="prepare_static_prop"):raise ValueError("Native scope mismatch")
            if a=="save_progress" and i!=len(steps):raise ValueError("Progress save must be last; no automatic render")
        else:
            if a=="repair_check" and not shot:raise ValueError("repair_check requires exact shot")
            if shot and a not in ("resume","repair_check"):raise ValueError("Unsupported scoped action")
        if set(entry)-allowed:raise ValueError("Unexpected step fields")
        out.append(item)
    return batch.get("dry_run",True),out

def _brief(report):
    """Keep full data where bounded; expose receipt and status even if larger."""
    if len(json.dumps(report,ensure_ascii=False).encode("utf-8"))<=64000:return report
    keys=("story","part","action","status","qa_pass","live_verified","scoped_verified","native_ready_for_work",
          "requested_step_allowed","allowed_step","next_required_step","preflight_blockers","record","error",
          "central_worksheet","roundtrip_ms","whole_part_continuation")
    out={k:report[k] for k in keys if k in report}
    live=report.get("live",{})
    if isinstance(live,dict):out["live"]={k:live[k] for k in ("status","receipt","verified","issues","title") if k in live}
    out["detail_omitted"]="Result exceeded 64 KiB; use existing receipt or targeted read, do not replay writes."
    return out

def _identity(report,story,part):
    return report.get("story")==story and report.get("part")==part

def _outcome(a,report,item):
    if report.get("preflight_blockers"):return "blocked"
    live=report.get("live") or {}
    if not isinstance(live,dict):return "unverified"
    if a=="scene_command":
        if report.get("status")!="ok":return "unverified" if report.get("status") in ("partial","unresolved") else "blocked"
        return "applied_pending_review" if item["edits"] is not None and not item["dry_run"] else "completed"
    if a=="inspect":return "completed"
    if a=="resume":
        return "completed" if report.get("native_ready_for_work") is True and (not item["step"] or report.get("requested_step_allowed") is True) else "blocked"
    if a=="repair_check":return "completed" if report.get("scoped_verified") is True else "review_required"
    if a=="review":return "completed" if report.get("live_verified") is True else "review_required"
    if a=="render_check":return "completed" if report.get("ready_to_request_render_approval") is True else "review_required"
    if a in NATIVE:
        if live.get("status") not in NATIVE[a][1]:return "blocked" if live.get("status") in ("blocked","preflight_blocked") else "unverified"
        if a=="save_progress":return "completed" if live.get("verified") is True else "unverified"
        return "completed" if a in READ_NATIVE or a=="capture_review_stills" else "applied_pending_review"
    return "unverified"

def run(root,story,part,batch,central,bridge_call,publish_plan,workspace=None):
    dry,steps=_validate(root,story,part,batch)
    # Keep the existing Goal owner visible to the round evidence reader. The
    # caller's IDs are for observation only and cannot change shot authority.
    meta=workspace if isinstance(workspace,dict) else {}
    parent=meta.get("run_id")
    linked=isinstance(parent,str) and ID.fullmatch(parent)
    run_id=parent if linked else uuid.uuid4().hex
    prefix=meta.get("task_id")
    prefix=prefix if linked and isinstance(prefix,str) and ID.fullmatch(prefix) else ""
    def task_id(sid):
        if not prefix or sid==prefix or sid.startswith(prefix+"-"):return sid
        name=prefix+"-"+sid
        if len(name)<=80:return name
        import hashlib
        return name[:63]+"-"+hashlib.sha256(name.encode()).hexdigest()[:16]
    if len({task_id(x["id"]) for x in steps})!=len(steps):
        raise ValueError("Duplicate batch task IDs after workspace prefix")

    result={"story":story,"part":part,"action":"execute_batch","run_id":run_id,"dry_run":dry,
            "qa_pass":False,"render_authorized":False,"atomic":False,"requested":len(steps),"steps":[]}
    if dry:
        result.update(status="validated",executed=0,steps=[{"id":x["id"],"action":x["action"],"step":x["step"],"shot":x["shot"],"status":"planned"} for x in steps],
                      notice="Structure validated only; no native execution, live verification or approval.")
        return result
    public={"run_id":run_id,"tasks":[{"id":task_id(x["id"]),"label":x["action"],"shot":x["shot"],"tool":"scene_command" if x["action"]=="scene_command" else "central_work_standard","pass_when":"Existing guard and returned result; no inferred QA"} for x in steps]}
    try:publish_plan(story,part,public);result["plan_recorded"]=True
    except (OSError,ValueError,RuntimeError,TypeError):result["plan_recorded"]=False
    for i,item in enumerate(steps):
        a=item["action"];start=time.monotonic()
        row={"id":item["id"],"action":a,"step":item["step"],"shot":item["shot"],"status":"started"}
        row["workspace_task_id"]=task_id(item["id"])
        result["steps"].append(row)
        labels={"run_id":run_id,"task_id":task_id(item["id"]),"reason":"Ordered batch item"}
        try:
            # Whole-part preparation must not cross earlier unfinished
            # worksheet steps. Save of explicit progress and capture/read
            # operations retain their existing meaning and permissions.
            if a in NATIVE and a not in READ_NATIVE|{"save_progress","capture_review_stills"}:
                check=_object(central(story,part,action="inspect",workspace=labels))
                if not _identity(check,story,part):raise RuntimeError("Worksheet identity mismatch")
                earlier=[x["step"] for x in check.get("steps",[]) if x["step"]<item["step"] and x.get("status")!="pass_recorded"]
                if len(check.get("steps",[]))!=9 or earlier:
                    row.update(status="blocked",reason="Earlier worksheet steps not passed",blocked_steps=earlier)
                    break
            if a=="scene_command":
                report=_object(bridge_call(item["expected_scene"],ops=item["ops"],timeout_ms=item["timeout_ms"],
                    edits=item["edits"],dry_run=item["dry_run"],
                    workflow={"story":story,"part":part,"shot":item["shot"]},workspace=labels))
            else:
                report=_object(central(story,part,step=item["step"],action=a,shot=item["shot"],detail=item["detail"],workspace=labels))
                if not _identity(report,story,part):raise RuntimeError("Returned part identity mismatch")
            row["result"]=_brief(report)
            row["status"]=_outcome(a,report,item)
            if a=="scene_command" and row["status"]=="applied_pending_review":
                gate=report.get("central_worksheet") or {}
                if gate.get("story")!=story or gate.get("part")!=part or gate.get("shot")!=item["shot"]:
                    row.update(status="unverified",reason="Missing exact native gate receipt")
                else:
                    review=_object(central(story,part,action="repair_check",step=gate.get("step",0),shot=item["shot"],workspace=labels))
                    row["repair_check"]=_brief(review)
                    row["status"]="completed" if _identity(review,story,part) and review.get("scoped_verified") is True else "review_required"
            if row["status"] not in ("completed","applied_pending_review"):break
        except Exception as err:
            # A failed response may follow a real mutation. No retry/rollback
            # is implied; inspect actual state before any subsequent attempt.
            row.update(status="unverified",error_type=type(err).__name__,
                       reason="Tool raised; inspect original call receipt and live state before retry")
            break
        finally:row["duration_ms"]=round((time.monotonic()-start)*1000)
    attempted=len(result["steps"])
    result["executed"]=attempted
    stopped=attempted<len(steps) or result["steps"][-1]["status"] not in ("completed","applied_pending_review")
    if stopped:
        result["status"]="blocked"
        result["stopped_at"]=result["steps"][-1]["id"]
        result["steps"].extend({"id":x["id"],"action":x["action"],"status":"not_run"} for x in steps[attempted:])
    else:
        result["status"]="completed"
        last=result["steps"][-1]
        checked=last.get("repair_check") or last.get("result") or {}
        if last["status"]=="completed" and checked.get("scoped_verified") is True and checked.get("whole_part_continuation"):
            result["whole_part_continuation"]=checked["whole_part_continuation"]
    result["notice"]="Sequential results only; no implicit QA, render, rollback or retry. Applied pending review is not a pass."
    return result
