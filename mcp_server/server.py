"""Ai-iclone MCP server: lets ChatGPT (via MyComp Bot on any of the user's PCs) or any MCP client run the same step 1..N flow as every AI.

Each tool runs one Ai-iclone command (scripts/ai_iclone.py) and returns its text. There are no part-specific
tools and no free Python: Ai-iclone decides the next step, stops at user steps, and needs the user's own words
to approve. Rebuilt 2026-11-22 (the old version had ~20 fixed tools, many only for part 2).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.getenv("ICLONE_PROJECT_ROOT", Path(__file__).resolve().parent.parent)).resolve()
APP = ROOT / "scripts" / "ai_iclone.py"
TIMEOUT = 3600  # one step (render is the longest); Ai-iclone's own steps have their own hard timeouts
EXIT = {0: "OK", 1: "FAIL", 2: "STOP: tell the user and wait", 3: "AI WORK: do what the card says, then call do_next_step"}

GUIDE = """For user-authorized direct Angelo rendering use angelo_render(inspect, bind if needed, start, status until done) without manual Studio Hub steps. Use skill_info(section="index"), plugin_capabilities and the local canonical skill references. For autonomous production start/resume through central_work_standard. For explicit owner-requested edits use scene_command with workflow={"mode":"manual"} and actual scene and typed target; no planned-name or worksheet-step prerequisite. Existing access and native safety checks apply. Retired Preview is not production. Use typed scene_command and scoped native tools, preserve actual scene/shot and user approval boundaries. Never infer availability from staged source. No arbitrary remote Python. Use Forma for suitable procedural hard-surface geometry and Blender when required. Before any task call studio_tool_pick(task): it returns ONE tool to use (numbered list: docs/TOOL_LIST.md). Use studio_tool_select(task,app,limit) only when you need the ranked candidates. Reuse known routes without redundant discovery; verify actual schema and runtime for selected tools. For fast UI/native route discovery use studio_shortcuts(app,query,context); defaults only, no key execution or bypass. For drawn storyboard plans use storyboard_sketch_generate after the canonical timed shot plan exists; no image credits or live scene changes. Review the draft before choosing canonical board images. """



# Local observation of the actual existing MCP/CLI entrypoints. It is not a
# production gate, a second queue, or an arbitrary Python execution endpoint.
import functools
import inspect
import re
import time
import uuid

_WORKSPACE_MASK="[withheld: possible sensitive content]"
_WORKSPACE_SECRET=re.compile(r"(?i)password|passwd|credential|authorization|bearer\s|cookie|api.?key|access.?token|refresh.?token|id.?token|client.?secret|relay.?key|tunnel.?secret|auth\.json|\.env\b|private.?key|secret|-----BEGIN|[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}|[?&](?:key|token|code|sig)=")
_WORKSPACE_ID=re.compile(r"^[A-Za-z0-9_.-]{1,80}$")

def _workspace_safe(value,depth=0):
    if depth>7:return "[nested detail omitted]"
    if isinstance(value,str):
        if _WORKSPACE_SECRET.search(value):return _WORKSPACE_MASK
        value="".join(c for c in value if c in "\n\r\t" or ord(c)>=32)
        return value[:4000]+("[display truncated]" if len(value)>4000 else "")
    if value is None or type(value) in (bool,int,float):return value
    if isinstance(value,list):return [_workspace_safe(v,depth+1) for v in value[:120]]
    if isinstance(value,dict):
        return {str(k)[:100]:(_WORKSPACE_MASK if _WORKSPACE_SECRET.search(str(k)) or str(k)=="plan_token" else _workspace_safe(v,depth+1)) for k,v in list(value.items())[:80]}
    return "[unsupported display type]"

def _workspace_scope(args):
    w=args.get("workflow") if isinstance(args.get("workflow"),dict) else args
    out={}
    st,pt=w.get("story"),w.get("part")
    if (isinstance(st,str) and 0<len(st)<=128 and not any(c in st for c in '/\\:*?"<>|\x00')
            and not _WORKSPACE_SECRET.search(st) and type(pt) is int and pt>0):
        out.update(story=st,part=pt)
    shot=w.get("shot")
    if isinstance(shot,str) and _WORKSPACE_ID.fullmatch(shot):out["shot"]=shot
    meta=args.get("workspace")
    if isinstance(meta,dict):
        for key in ("run_id","task_id"):
            v=meta.get(key)
            if isinstance(v,str) and _WORKSPACE_ID.fullmatch(v) and not _WORKSPACE_SECRET.search(v):out[key]=v
        for key in ("label","reason"):
            v=meta.get(key)
            if isinstance(v,str):out[key]=_workspace_safe(v)[:300]
    return out

def _workspace_record(event,**data):
    # Reuse the existing progress log. Tagged JSON is separate from legacy
    # human lines; only this observer's events are interpreted by the workspace.
    if os.environ.get("ICLONE_WORKSPACE_OBSERVATION")=="0":return False
    path=ROOT/"progress/now_log.txt"
    try:
        if not path.parent.is_dir():return False
        line=("@workspace "+json.dumps({"event":event,"source":"story_mcp","at":time.time(),**data},
                                      ensure_ascii=False,separators=(",",":"))+"\n").encode("utf-8")
        if len(line)>65536:return False
        with path.open("ab",buffering=0) as f:
            return f.write(line)==len(line)
    except (OSError,TypeError,ValueError):
        # Never turn a successful production write into a failure or retry it.
        return False

def _workspace_observed(fn):
    sig=inspect.signature(fn)
    @functools.wraps(fn)
    def run(*args,**kwargs):
        if os.environ.get("ICLONE_WORKSPACE_OBSERVATION")=="0":return fn(*args,**kwargs)
        bound=sig.bind(*args,**kwargs);bound.apply_defaults()
        values=dict(bound.arguments)
        scope=_workspace_scope(values)
        params={k:v for k,v in values.items() if k not in ("user_said","handoff_id","plan","workspace","batch")}
        if "user_said" in values:params["user_approval_supplied"]=bool(values["user_said"])
        if isinstance(values.get("batch"),dict):
            b=values["batch"];items=b.get("steps")
            params["batch_count"]=len(items) if isinstance(items,list) else 0
            params["batch_dry_run"]=b.get("dry_run",True) is not False
        safe=_workspace_safe(params)
        cid=uuid.uuid4().hex
        before=time.monotonic()
        # Exact public call, not the model's private reasoning or invented RLPy.
        command=json.dumps(safe,ensure_ascii=False,indent=2)
        fingerprint=""
        if _WORKSPACE_MASK not in command and "[display truncated]" not in command and "[nested detail omitted]" not in command:
            import hashlib
            fingerprint=hashlib.sha256((fn.__name__+json.dumps(safe,sort_keys=True,ensure_ascii=False)).encode()).hexdigest()
        extra={}
        # A dedicated local CLI process is observable even without a Dino job.
        # Do not treat a persistent MCP server's PID as a running individual call.
        if fn.__name__=="storyboard_sketch_generate" and sys.argv[1:3]==["--cli","storyboard_sketch_generate"]:
            try:
                try:from mcp_server.openplugin.storyboard_sketch import running_process_stamp
                except ImportError:from openplugin.storyboard_sketch import running_process_stamp
                stamp=running_process_stamp(os.getpid())
                if stamp:extra={"sketch_cli_pid":os.getpid(),"sketch_cli_birth":stamp}
            except Exception:pass
        _workspace_record("workspace_tool_started",call_id=cid,tool=fn.__name__,scope=scope,
                          parameters=safe,command=command,command_language="JSON",fingerprint=fingerprint,**extra)
        try:
            result=fn(*args,**kwargs)
        except BaseException as err:
            _workspace_record("workspace_tool_finished",call_id=cid,tool=fn.__name__,scope=scope,
                              status="raised",error_type=type(err).__name__,error=_workspace_safe(str(err)),
                              duration_ms=round((time.monotonic()-before)*1000))
            raise
        # Observability is best effort and must not change the actual return value.
        try:
            value=json.loads(result) if isinstance(result,str) else result
            summary={}
            status="returned"
            if isinstance(value,dict):
                for k in ("action","status","qa_pass","live_verified","scoped_verified","native_ready_for_work",
                          "requested_step_allowed","allowed_step","next_required_step","render_authorized",
                          "scene_changed","dry_run","ok","verified","receipt","record","run_id"):
                    if k in value:summary[k]=_workspace_safe(value[k])
                live=value.get("live")
                if isinstance(live,dict):
                    for k in ("status","title","reported_project_path","frame","camera","verified"):
                        if k in live:summary["live_"+k]=_workspace_safe(live[k])
                    if live.get("status") == "selection_anchor_captured":
                        summary["anchor"] = _workspace_safe(live.get("anchor"))
                        summary["receipt"] = _workspace_safe(live.get("receipt"))
                    if value.get("action") in ("prepare_cast", "sync_actor_location"):
                        rows = (live.get("loaded") or []) + (live.get("location_keys") or []) + (live.get("updated") or [])
                        summary["coordinates"] = _workspace_safe(rows[:12])
                        summary["coordinate_sample_count"] = len(rows)
                if fn.__name__ == "scene_command" and value.get("applied"):
                    rows = [
                        {"camera":item.get("target"), "object_id":item.get("object_id"), **key}
                        for item in value["applied"] if item.get("op") in ("camera_create","camera_set_keys")
                        for key in item.get("keys", []) if "before" in key
                    ]
                    if rows:
                        summary["coordinates"] = _workspace_safe(rows[:12])
                        summary["coordinate_sample_count"] = len(rows)
                if value.get("preflight_blockers"):
                    summary["blockers"]=_workspace_safe(value["preflight_blockers"][:10])
                    status="blocked"
                elif value.get("error") or value.get("ok") is False or value.get("status") in ("failed","error"):
                    status="failed"
                elif isinstance(live,dict) and live.get("status") in ("blocked","preflight_blocked"):
                    status="blocked"
                if fn.__name__=="plugin_capabilities":
                    summary["capabilities"]=_workspace_safe(value.get("capabilities"))
                    summary["plugin"]=_workspace_safe(value.get("plugin"))
            _workspace_record("workspace_tool_finished",call_id=cid,tool=fn.__name__,scope=scope,
                              status=status,summary=summary,duration_ms=round((time.monotonic()-before)*1000))
        except (ValueError,TypeError,AttributeError):
            _workspace_record("workspace_tool_finished",call_id=cid,tool=fn.__name__,scope=scope,status="returned",
                              duration_ms=round((time.monotonic()-before)*1000))
        return result
    return run

def _workspace_plan(story,part,plan):
    """An explicitly submitted public execution plan, never a second worksheet."""
    scope=_workspace_scope({"story":story,"part":part})
    if set(scope)!={"story","part"}:raise ValueError("Exact story and part required")
    path=(ROOT/"stories"/(story+".json")).resolve()
    if path.parent!=(ROOT/"stories").resolve() or not path.is_file():raise ValueError("Unknown story")
    source=json.loads(path.read_text(encoding="utf-8-sig"))
    if source.get("name")!=story or sum(str(x.get("n"))==str(part) for x in source.get("parts",[]) if isinstance(x,dict))!=1:
        raise ValueError("Exact part missing or ambiguous")
    if not isinstance(plan,dict) or set(plan)-{"tasks","run_id"}:
        raise ValueError("Plan must contain tasks and optional run_id")
    run_id=plan.get("run_id") or uuid.uuid4().hex
    if not isinstance(run_id,str) or not _WORKSPACE_ID.fullmatch(run_id):raise ValueError("Invalid run_id")
    tasks=plan.get("tasks")
    if not isinstance(tasks,list) or not 1<=len(tasks)<=40:raise ValueError("Supply 1..40 plan tasks")
    ids=set();out=[]
    for i,t in enumerate(tasks,1):
        if not isinstance(t,dict) or set(t)-{"id","label","tool","pass_when","reason","shot"}:
            raise ValueError("Invalid plan task fields")
        tid=t.get("id") or ("task%02d"%i)
        if not isinstance(tid,str) or not _WORKSPACE_ID.fullmatch(tid) or tid in ids:raise ValueError("Invalid or duplicate task ID")
        ids.add(tid)
        row={"id":tid}
        for key in ("label","tool","pass_when","reason","shot"):
            val=t.get(key,"")
            if not isinstance(val,str) or len(val)>1500 or key in ("label","tool","pass_when") and not val.strip():
                raise ValueError("Plan task requires label, tool, pass_when")
            if _WORKSPACE_SECRET.search(val):raise ValueError("Do not include sensitive content in public plan")
            if key=="shot" and val and not _WORKSPACE_ID.fullmatch(val):raise ValueError("Invalid shot label")
            row[key]=val
        out.append(row)
    # Explicit plan publication must report failure if no receipt was written.
    if not _workspace_record("workspace_plan",call_id=uuid.uuid4().hex,tool="central_work_standard",
                             scope={**scope,"run_id":run_id},tasks=out):
        raise RuntimeError("Workspace plan log unavailable")
    return {"action":"workspace_plan","story":story,"part":part,"run_id":run_id,
            "task_count":len(out),"status":"plan_recorded","scene_changed":False,"render_authorized":False,
            "notice":"Public plan only; use the existing central worksheet for actual QA and authorization."}


def _run(*args: str) -> str:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        cp = subprocess.run([sys.executable, str(APP), *args], cwd=ROOT, env=env, capture_output=True, stdin=subprocess.DEVNULL,  # never share the MCP stdio pipe
                            text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return "FAIL: Ai-iclone %s took over %d s (stopped). Tell the user.\n\n%s" % (" ".join(args), TIMEOUT, _run("log"))
    text = (cp.stdout + ("\n" + cp.stderr if cp.stderr.strip() else "")).strip()
    return text + "\n\n[Ai-iclone exit %d = %s]" % (cp.returncode, EXIT.get(cp.returncode, "FAIL"))


def _need(value: str, what: str) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError(what + " is required")
    return value.strip()


def status() -> str:
    """Where the work is now (story, part, step) and the next command. Call this first."""
    return _run("status")


def steps() -> str:
    """All steps 1..N of the current story and part, with done / todo."""
    return _run("steps")


def rules(step: str) -> str:
    """The rules card for one step (what to do and what not to do)."""
    return _run("rules", _need(step, "step"))


def do_next_step(dry: bool = False, retry: bool = False) -> str:
    """Do the NEXT step only (one per call). dry=True shows what would run. retry=True only after the user said to try again."""
    return "STOP: Legacy Preview execution retired. Use central_work_standard(story, part, action='resume'); no legacy do or force."


def use_part(story: str, part: str = "") -> str:
    """Switch to a story (and part number) the user named."""
    story = _need(story, "story")
    if not str(part).strip().isdigit() or int(part)<1:
        return "STOP: specify the actual story and positive part number for central_work_standard."
    return central_work_standard(story, int(part), action="start")


def new_story(story: str) -> str:
    """Start a new story the user asked for."""
    return _run("new-story", _need(story, "story"))


def set_range(time_range: str) -> str:
    """The time range of this part that the user typed, e.g. '1:05-2:10'."""
    return _run("range", _need(time_range, "time_range"))


def approve(user_said: str) -> str:
    """Record the user's approval. user_said = the user's own words, copied exactly. Never invent it."""
    _need(user_said, "user_said")
    return "STOP: Legacy approval retired. Use the existing native confirmation only after central readiness passes."


def clean_temp_files() -> str:
    """Delete old iClone temp files (older than 2 days) and backups. Only when the user asks or status warns."""
    return _run("clean")


def version() -> str:
    """Ai-iclone version."""
    return _run("version")


@_workspace_observed
def plugin_capabilities() -> str:
    """List what the iClone Story Pipeline plugin (panel, watcher, MCP) can do and its live state."""
    import importlib.util
    panel_path = ROOT / "mcp_server" / "openplugin" / "story_panel.py"
    spec = importlib.util.spec_from_file_location("story_panel_introspect", panel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return json.dumps(mod.capabilities_manifest(ROOT), ensure_ascii=False, indent=2)


def log() -> str:
    """What runs now with its real %, the log (clock + seconds in the step) and the last FAIL report
    (step, how long, text on screen read by UI Automation + OCR, picture path). Read it before fixing: fix the real cause."""
    return _run("log")


@_workspace_observed
def central_work_standard(story: str, part: int, step: int = 0, action: str = "resume", shot: str = "", detail: bool = False, material: dict | None = None, user_said: str = "", location: str = "", plan: dict | None = None, workspace: dict | None = None, batch: dict | None = None, compact: bool = False, project_copy: dict | None = None) -> str:
    """Central worksheet. compact=true ONLY for unscoped resume. For hidden Project Sound use inspect_sound and audio_mix_probe. A silent mix does not prove an empty track. execute_batch accepts batch={steps:[{action,id?,step?,shot?,ops?,edits?,dry_run?}],dry_run?:true,expected_scene?:exact title}; up to 12 ordered guarded actions, dry-run by default, stops on blocker; no render or arbitrary code. workspace_plan publishes an explicit public execution plan to the local workspace log only; supply plan={tasks:[{label,tool,pass_when,reason?,shot?,id?}],run_id?}. No scene change, approval, or new QA state. For whole-part orders keep working across shots within each gate. Follow whole_part_continuation after scoped checks. producer_next returns a compact read-only exact-part continuation packet, exact shot IDs, current gate, future delivery preflight issues and goal objective; no dispatch, native edit or approval. prepare_prompt returns the full read-only exact-part briefing: current standards, timed source, tool catalogue; no scene write/send/approval. render_approved exports the exact part when user_said explicitly authorizes it. Start/resume checks the live part; repair_check checks one changed shot; review checks the whole part; render_check gates export. Objects & Materials: inspect_materials accepts material={kind,name}; adjust_material_color also requires object_id, mesh, material, frame and rgb (three 0–255 integers). capture_projection_plate requires one exact shot and captures clean color/depth/normal on an isolated saved-project copy, restores canonical scene; experimental, not QA/render approval. Native preparation, sound, pose, camera, lighting, stills and save_progress use the existing guarded RLPy watcher. Explicit save_as uses project_copy={source:absolute saved .iProject path,title:exact current window title,name:new distinct .iProject filename,dry_run:true}; false only for an authorized Save As, checks native path and never overwrites or adopts canonical QA."""
    if type(compact) is not bool or (compact and (action != "resume" or shot or detail)):
        raise ValueError("compact is available only for unscoped resume without detail. Omit compact for other actions.")
    if project_copy is not None and action!="save_as":
        raise ValueError("project_copy is only valid for save_as")
    if action=="save_as" and (plan is not None or batch is not None):
        raise ValueError("Save As cannot be batched or combined with a workspace plan")
    if action == "execute_batch":
        if step!=0 or shot or material is not None or user_said or location or plan is not None:
            raise ValueError("Batch uses one exact part and explicit per-item scope; no approval")
        import importlib.util
        bs=importlib.util.spec_from_file_location("story_batch_owner",ROOT/"mcp_server/batch_execution.py")
        bm=importlib.util.module_from_spec(bs);bs.loader.exec_module(bm)
        return json.dumps(bm.run(ROOT,story,part,batch,central_work_standard,scene_command,_workspace_plan,workspace=_workspace_scope({"workspace":workspace})),ensure_ascii=False)
    if batch is not None:raise ValueError("batch is only valid for execute_batch")
    if action == "workspace_plan":
        if step!=0 or shot or material is not None or user_said or location:
            raise ValueError("workspace_plan cannot carry production scope or approval")
        return json.dumps(_workspace_plan(story,part,plan),ensure_ascii=False)
    if plan is not None:raise ValueError("plan is only valid for workspace_plan")
    if action == "prepare_prompt":
        if step!=0 or shot or material is not None or user_said or location:
            raise ValueError("prepare_prompt requires exact story and part only; no production scope or approval")
        import importlib.util
        ps=importlib.util.spec_from_file_location("central_prompt_owner",ROOT/"mcp_server/central_work_standard.py")
        pm=importlib.util.module_from_spec(ps);ps.loader.exec_module(pm)
        prompt=pm.build_part(ROOT,story,part)
        return json.dumps({"story":story,"part":part,"action":action,
                           "live_verified":False,"render_authorized":False,"scene_changed":False,
                           "prompt_characters":len(prompt),"prompt":prompt},ensure_ascii=False)
    import importlib.util
    spec = importlib.util.spec_from_file_location("central_work_standard_impl", ROOT / "mcp_server" / "central_work_standard.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    report=mod.central_standard(ROOT,story,part,step,action=action,shot=shot,material=material,user_said=user_said,location=location,**({"project_copy":project_copy} if project_copy is not None or action=="save_as" else {}))
    if compact:
        live = report.get("live",{})
        keys=("story","part","action","allowed_step","next_required_step","requested_step_allowed",
              "native_ready_for_work","live_verified","render_authorized","preflight_blockers","next_action","whole_part_continuation","speech_requirements")
        return json.dumps({**{k:report[k] for k in keys if k in report},
            "steps":[{k:r[k] for k in ("step","title","status") if k in r} for r in report["steps"]],
            "live":{k:live[k] for k in ("status","title","frame","camera","timeline","actors_present",
                                      "missing_planned_actors","issues") if k in live}},ensure_ascii=False)
    if not detail and not shot:
        live=report.get("live",{})
        live.pop("actual_tracks",None)
        for item in live.get("shots",[]):
            item.pop("unmapped_tracks",None)
            for actor in item.get("actors",[]):
                for key in ("body_clips","face_clips"):actor.pop(key,None)
        for item in report.get("steps",[]):
            item.pop("live_issues",None)
    return json.dumps(report,ensure_ascii=False)

@_workspace_observed
def rgb_mocap(action: str = "status", project: str = "", video: str = "", start: float = 0.0,
              end: float | None = None, person_id: int | None = None, first_frame: int = 0,
              end_frame: int | None = None, result: str = "initial", timeout: int = 600) -> str:
    """Existing RGB MoCap: status/open/models or native ExMR prepare, people, person, exmr_preprocess, exmr_features, exmr, correct, export, rig. Use returned exact project paths. Local only, no iClone edits or external generation; never repeat a running worker."""
    import importlib.util
    spec=importlib.util.spec_from_file_location("story_rgb_tools",ROOT/"mcp_server/rgb_mocap_tools.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return json.dumps(mod.execute(action,project,video,start,end,person_id,first_frame,end_frame,result,timeout),ensure_ascii=False)



def _manual_goal_status():
    path=str(ROOT)
    added=path not in sys.path
    if added:sys.path.insert(0,path)
    try:
        from mcp_server.openplugin.producer_runtime import Goal
        return Goal(ROOT).status()
    finally:
        if added:sys.path.remove(path)


def _manual_edit_scope(workflow,expected_scene):
    """Select the supported interactive editing workflow, not permissions."""
    fields=set(workflow)
    if fields not in ({"mode"},{"mode","story","part","shot"}) or workflow.get("mode")!="manual":
        raise ValueError("Manual workflow accepts mode and optional exact story/part/shot observation labels")
    if fields!={"mode"}:
        story,part,shot=(workflow[k] for k in ("story","part","shot"))
        if (not isinstance(story,str) or not 0<len(story)<=128 or any(c in story for c in '/\\:*?"<>|\x00')
                or type(part) is not int or part<1 or not isinstance(shot,str) or not _WORKSPACE_ID.fullmatch(shot)):
            raise ValueError("Invalid observation scope")
    goal=_manual_goal_status()
    if goal.get("lease") or goal.get("status") in ("in_flight","pause_requested","reconcile_required"):
        raise RuntimeError("Another producer round owns execution; finish/pause it before a direct edit")
    return {"mode":"manual","expected_scene":expected_scene,"worksheet_step_required":False,
            "scope_labels_only":True,"qa_pass":False,"review_required":True,
            "production_advanced":False,"render_authorized":False}


def _terminal_work_gate(workflow,expected_scene,edits):
    """Use only the existing central worksheet; no new approval or checklist."""
    if not isinstance(workflow,dict) or set(workflow)!={"story","part","shot"}:
        raise ValueError("Actual terminal edits require workflow={story,part,shot}; follow the central worksheet")
    story,part,shot=(workflow[k] for k in ("story","part","shot"))
    if not isinstance(story,str) or not story.strip() or type(part) is not int or part<1 or not isinstance(shot,str) or not shot.strip():
        raise ValueError("Exact central story, positive part and shot ID required")
    kinds={7 if e["op"] in ("camera_create","camera_set_keys") else 4 for e in edits}
    if len(kinds)!=1:raise ValueError("Batch one central worksheet step (4 motion or 7 camera) at a time")
    step=next(iter(kinds))
    report=json.loads(central_work_standard(story,part,step=step,action="resume",shot=shot,detail=True))
    if report.get("story")!=story or report.get("part")!=part or report.get("scope",{}).get("shot")!=shot:
        raise RuntimeError("Central worksheet identity mismatch")
    if (not report.get("storyboard",{}).get("ready") or report.get("preflight_blockers")
            or not report.get("native_ready_for_work") or not report.get("requested_step_allowed")
            or report.get("allowed_step")!=step):
        issues=report.get("preflight_blockers") or report.get("live",{}).get("issues") or report.get("storyboard",{}).get("issues") or ["Requested step not allowed by central worksheet"]
        raise RuntimeError("Central worksheet blocked edit: "+"; ".join(str(i) for i in issues[:3]))
    live=report.get("live",{})
    norm=lambda x:str(x).strip().rstrip("*").strip()
    if norm(live.get("title",""))!=norm(expected_scene) or live.get("missing_planned_actors"):
        raise RuntimeError("Central live scene identity or cast mismatch")
    cards=[c for c in report["storyboard"].get("cards",[]) if c.get("id")==shot]
    if len(cards)!=1:raise RuntimeError("Missing or ambiguous central shot card")
    card=cards[0];lo,hi=card["frames"];execution=card["execution"]
    actors={x["actor"] for x in execution.get("actors",[]) if x.get("actor")}
    cam=execution.get("camera",{}).get("name")
    for e in edits:
        a,b=e["scope"]
        if not lo<=a<=b<=hi:raise ValueError("Edit scope outside central storyboard shot")
        if step==4 and e.get("actor") not in actors:raise ValueError("Actor not in central execution card")
        if step==7 and e.get("camera")!=cam:raise ValueError("Camera not the central execution-card camera")
    return {"authority":"central_work_standard","story":story,"part":part,"shot":shot,"step":step,
            "shot_frames":[lo,hi],"entry_status":"scene_ready","qa_pass":False,
            "next_review":{"tool":"central_work_standard","args":{"story":story,"part":part,"action":"repair_check","step":step,"shot":shot}}}

@_workspace_observed
def scene_command(expected_scene: str, ops: list[str] = [], timeout_ms: int = 3000, edits: list[dict] | None = None, dry_run: bool = True, workflow: dict | None = None, workspace: dict | None = None) -> str:
    """Batch actual iClone scene reads and typed scoped edits over the existing local Named Pipe. Reads scene, actors, cameras, props, cuts, camera_lens, actor_rig, camera_keys, accupose_catalog, accupose_ui, pose_controls. Edits camera_create, camera_set_keys, pose_set_keys, pose_adjust_keys (relative/absolute local joint keys with plan_token); standalone accupose_prepare prepares native panel only (no automatic Apply Pose); dry_run defaults true. For explicit owner-requested edits use workflow={"mode":"manual"} (optional story/part/shot observation labels); no central step, board or planned camera/actor names required. Existing access, exact scene/ID/frame, busy and key-spacing validation remain. Automated production uses workflow={story,part,shot} and central resume. Verify affected keys and framing; no QA approval, arbitrary code, save or render."""
    import importlib.util
    spec=importlib.util.spec_from_file_location("story_command_bridge_client",ROOT/"mcp_server/openplugin/story_command_bridge.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    gate=None;manual=None
    if edits is not None and dry_run is False:
        # Validate the existing typed native request first. Interactive edits
        # do not depend on production-plan readiness.
        import uuid
        try:
            mod.validate({"version":mod.VERSION,"id":uuid.uuid4().hex,"scene":expected_scene,"ops":ops,"edits":edits,"dry_run":False})
        except mod.KeyframeSpacingError as err:
            return json.dumps({"status":"blocked","error":str(err),"applied":[]},ensure_ascii=False)
        if isinstance(workflow,dict) and workflow.get("mode")=="manual":
            manual=_manual_edit_scope(workflow,expected_scene)
        else:
            gate=_terminal_work_gate(workflow,expected_scene,edits)
        if any(e["op"]!="accupose_prepare" for e in edits):
            # Never send a write to an older, unguarded instance. The existing
            # canonical reload refuses a dirty or busy project; it never saves.
            probe=mod.exchange(expected_scene,["key_spacing_guard"],timeout_ms)
            spacing=probe.get("data",{}).get("key_spacing_guard",{})
            if spacing.get("seconds")!=mod.KEY_GAP_SECONDS:
                if manual is not None:
                    return json.dumps({"status":"blocked","error":"Native key-spacing guard not loaded; no keys written. Safely reload existing Story Tools separately.","applied":[]},ensure_ascii=False)
                live=json.loads(central_work_standard(workflow["story"],workflow["part"],
                                                       action="reload_story_tools")).get("live",{})
                if live.get("status") not in ("reloaded","already_current"):
                    return json.dumps({"status":"blocked","error":"KEYFRAME_SPACING guard not loaded; "
                        "no keys written. "+str(live.get("issues",[]))[:500],"applied":[]},ensure_ascii=False)
                probe=mod.exchange(expected_scene,["key_spacing_guard"],timeout_ms)
                spacing=probe.get("data",{}).get("key_spacing_guard",{})
            if spacing.get("seconds")!=mod.KEY_GAP_SECONDS or type(spacing.get("minimum_frames")) is not int:
                return json.dumps({"status":"blocked","error":"KEYFRAME_SPACING guard not verified; no keys written.",
                                   "applied":[]},ensure_ascii=False)
            try:
                mod.validate_edit_spacing(edits,spacing["minimum_frames"])
            except mod.KeyframeSpacingError as err:
                return json.dumps({"status":"blocked","error":str(err),"applied":[]},ensure_ascii=False)
    try:
        result=mod.exchange(expected_scene,ops,timeout_ms,edits,dry_run)
    except mod.KeyframeSpacingError as err:
        return json.dumps({"status":"blocked","error":str(err),"applied":[]},ensure_ascii=False)
    if gate:
        result["central_worksheet"]=gate
        result["qa_pass"]=False
    if manual is not None:
        result["manual_edit"]=manual
        result["qa_pass"]=False
    return json.dumps(result,ensure_ascii=False)


def skill_info(section: str = "index") -> str:
    """Discover the existing plugin's local skill, tool signatures and scoped reference sections. Read-only; no arbitrary file paths or remote code."""
    import hashlib
    import inspect
    base=ROOT/"plugin/chatgpt/iclone-story-tools"
    skill=base/"skills/iclone-story-tools"
    sections={
        "main":"SKILL.md","bridge":"references/command-bridge.md","pose":"references/pose-controls.md",
        "accupose":"references/accupose.md","terminal":"references/terminal-tools.md",
        "forma":"references/forma.md","workflow":"references/workflow-checklists.md",
        "work_standard":"references/work-standard.md","review":"references/part-review.md",
        "rgb_mocap":"references/rgb-mocap.md","blender":"references/blender-guide.md",
        "capabilities":"references/native-capabilities.json"
    }
    if not isinstance(section,str) or (section!="index" and section not in sections):
        raise ValueError("Choose index or one of: "+", ".join(sections))
    manifest=json.loads((base/"plugin.json").read_text(encoding="utf-8-sig"))
    result={"plugin":manifest["name"],"local_plugin_version":manifest.get("version"),"section":section}
    if section=="index":
        live=json.loads(plugin_capabilities())
        state=live.get("live_state") or {}
        result.update(source_native_version=live.get("plugin",{}).get("version"),
                      last_reported_live_native_version=state.get("plugin_version"),
                      live_command_bridge=state.get("command_bridge"),
                      sections=[{"section":k,"available":(skill/rel).is_file()} for k,rel in sections.items()],
                      tools=[{"name":f.__name__,"signature":str(inspect.signature(f)),"help":(inspect.getdoc(f) or "")[:500]} for f in TOOLS],
                      note="Source/plugin versions are not live proof. Read actual capability status before execution. Use only established tools and permissions.")
    else:
        path=skill/sections[section]
        if not path.is_file():raise RuntimeError("Local skill reference missing: "+section)
        raw=path.read_bytes()
        if len(raw)>512000:raise RuntimeError("Reference exceeds bounded read")
        result.update(content=raw.decode("utf-8-sig"),sha256=hashlib.sha256(raw).hexdigest())
    return json.dumps(result,ensure_ascii=False,indent=2)


@_workspace_observed
def snap_current(story: str, part: int, handoff_id: str = "") -> str:
    """Send one actual iClone screenshot through the existing Chrome Extension. No implicit old chat; first call holds until handoff is posted. Not QA proof."""
    from pathlib import PureWindowsPath
    if not isinstance(story,str) or not story.strip() or any(c in story for c in "/\\\\:\\x00") or story in (".","..") or type(part) is not int or part<1:
        raise ValueError("Invalid story/part")
    data=json.loads((ROOT/"parts"/f"{story}_{part}.json").read_text(encoding="utf-8-sig"))
    if data.get("story")!=story or str(data.get("part"))!=str(part):raise ValueError("Part identity mismatch")
    expected=PureWindowsPath(str(data.get("project",""))).name
    bridge=str(ROOT/"tools/chrome_preview_bridge")
    if bridge not in sys.path:sys.path.insert(0,bridge)
    from queue_preview import snap_for_chat
    return snap_for_chat(expected,handoff_id)



@_workspace_observed
def storyboard_sketch_generate(story: str, part: int, shot: str = "", action: str = "generate", workspace: dict | None = None) -> str:
    """Local abstract storyboard diagrams from the exact existing Part Spec. After prepare_prompt and planning, use action=inspect (read-only) or generate (PNG panels, 6-shot sheets, HTML, manifest). All shots by default, or one exact shot ID. Reuses matching revision; no AI image credits, native scene writes, automatic plan changes, approval or QA. Review illustrative blocking before using any panel in the canonical storyboard."""
    import importlib.util
    path=ROOT/"mcp_server/openplugin/storyboard_sketch.py"
    spec=importlib.util.spec_from_file_location("storyboard_sketch_owner",path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return json.dumps(mod.run(ROOT,story,part,shot,action),ensure_ascii=False)


def angelo_render(story: str, part: int, action: str = "inspect", source: str = "",
                  job_id: str = "", user_said: str = "", frames: int = 0, preset: str = "") -> str:
    """Local Angelo 1080p30. presets lists options. bind remembers preset (ashram_warm Cycles OptiX 4 or eevee_v4); omit on start to use saved choice. inspect resolves saved .blend or returns candidates. bind stores a verified source for this story/part on this PC. start only after explicit direct Angelo render approval (user_said verbatim), frames=0 full or positive preview. Poll status with job_id until done. cancel requires exact job_id. No iClone approval or QA is granted."""
    sys.path.insert(0,str(ROOT))
    try:
        from scripts.angelo_render import control
        result=control(ROOT,story,part,action,source,job_id,user_said,frames,preset)
    except (ValueError,RuntimeError,OSError) as exc:
        result={"state":"error","error":str(exc)}
    finally:
        sys.path.pop(0)
    return json.dumps(result,ensure_ascii=False)


@_workspace_observed
def studio_shortcuts(app: str = "both", query: str = "", context: str = "", limit: int = 30, offset: int = 0, workspace: dict | None = None) -> str:
    """Read-only fast lookup of documented iClone 8 / CC5 default shortcuts, Thai/English task names, exact app and panel context, conflicts and native-first routes. Use before unfamiliar UI work or when a native operation is missing. Never sends keys, grants permission, bypasses blocked operations or changes a scene. Empty query lists entries; limit/offset paginate."""
    import importlib.util
    path=ROOT/"mcp_server/openplugin/studio_shortcuts.py"
    spec=importlib.util.spec_from_file_location("studio_shortcuts_owner",path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return json.dumps(mod.lookup(ROOT,app,query,context,limit,offset),ensure_ascii=False)


@_workspace_observed
def studio_tool_select(task: str, app: str = "both", limit: int = 5, workspace: dict | None = None) -> str:
    """Find relevant current Studio Hub tools for a concrete task (Thai/English) before unfamiliar work or when tools change. Fresh local source registry and catalogue, ranked iClone/CC5 candidates, signatures and evidence, not a new workflow gate. Does not execute any discovered tool, verify client connectivity, grant permission or change scenes. app=iclone/cc5/both; limit=1..12."""
    added=str(ROOT) not in sys.path
    if added:sys.path.insert(0,str(ROOT))
    try:
        from scripts import workspace_tool_catalog as catalog
        return json.dumps(catalog.select_tools(ROOT,task,app,limit),ensure_ascii=False)
    finally:
        if added:sys.path.remove(str(ROOT))


@_workspace_observed
def studio_tool_pick(task: str, workspace: dict | None = None) -> str:
    """Pick ONE Studio Hub tool for a task (Thai/English), with its numbered category, how to use it, a one-line reason and up to 2 alternates. Call this first before any work; use the pick. Read-only: runs nothing, changes no scene. Full numbered list: docs/TOOL_LIST.md."""
    added=str(ROOT) not in sys.path
    if added:sys.path.insert(0,str(ROOT))
    try:
        from scripts import tool_pick
        return json.dumps(tool_pick.pick(task),ensure_ascii=False)
    finally:
        if added:sys.path.remove(str(ROOT))


TOOLS = [studio_tool_pick, studio_tool_select, studio_shortcuts, angelo_render, log, status, steps, rules, do_next_step, use_part, new_story, set_range, approve, clean_temp_files, version, plugin_capabilities, central_work_standard, rgb_mocap, scene_command, skill_info, snap_current, storyboard_sketch_generate]


def main() -> None:
    p = argparse.ArgumentParser(description="Ai-iclone MCP server (stdio). --cli runs one tool from a shell (e.g. MyComp Bot on any PC).")
    p.add_argument("--cli", action="store_true", help='one tool, e.g. --cli status  or  --cli do_next_step "{\\"dry\\": true}"')
    p.add_argument("--http", action="store_true", help="loopback HTTP 127.0.0.1:8766 (no auth: never expose)")
    p.add_argument("name", nargs="?")
    p.add_argument("args", nargs="?", default="{}")
    a = p.parse_args()
    if a.cli:
        f = {t.__name__: t for t in TOOLS}.get(a.name)
        if f is None:
            print("tools: " + ", ".join(t.__name__ for t in TOOLS)); sys.exit(1)
        opts = json.loads(Path(a.args[1:]).read_text(encoding="utf-8") if a.args.startswith("@") else a.args)
        sys.stdout.reconfigure(encoding="utf-8")
        print(f(**opts))
        return
    from mcp.server.fastmcp import FastMCP
    mcp = FastMCP("Ai-iclone", instructions=GUIDE, host="127.0.0.1", port=8766)
    for t in TOOLS:
        mcp.add_tool(t)
    mcp.run(transport="streamable-http" if a.http else "stdio")


if __name__ == "__main__":
    main()
