"""Producer decision and bounded host-side continuation, using the existing worksheet.

No provider launch, scene write, parallel queue, approval grant, or QA record write.
The production host must bind an explicitly authorized worker and an independent
fresh reader of the canonical worksheet. Native Goals may own the actual agent loop.
"""
from __future__ import annotations
import hashlib
import json
import re

# Concrete routes exposed only for the current gate, not another checklist.
GATE_ACTIONS={
 1: ("central_work_standard:prepare_prompt", "central_work_standard:start", "existing storyboard/review owner"),
 2: ("central_work_standard:resume", "central_work_standard:inspect_location_sources", "central_work_standard:prepare_cast", "central_work_standard:prepare_project"),
 3: ("central_work_standard:inspect_sound", "central_work_standard:audio_mix_probe", "central_work_standard:prepare_sound"),
 4: ("central_work_standard:resume", "scene_command", "central_work_standard:prepare_pose_base", "central_work_standard:prepare_held_prop", "central_work_standard:refine_held_grip", "central_work_standard:repair_check"),
 5: ("central_work_standard:resume", "central_work_standard:prepare_lipsync", "central_work_standard:repair_check"),
 6: ("central_work_standard:resume", "central_work_standard:inspect_materials", "central_work_standard:prepare_static_prop", "central_work_standard:prepare_expressions_lighting", "central_work_standard:repair_check"),
 7: ("central_work_standard:resume", "central_work_standard:prepare_camera_sequence", "central_work_standard:sync_camera_switch", "scene_command", "central_work_standard:repair_check"),
 8: ("central_work_standard:review", "central_work_standard:capture_review_stills"),
 9: ("central_work_standard:save_progress", "central_work_standard:render_check", "central_work_standard:render_approved"),
}

def _scope(story,part):
    if not isinstance(story,str) or not story.strip() or story in (".","..") or any(c in story for c in "/\\:*?<>|"+chr(0)) or type(part) is not int or part<1:
        raise ValueError("Exact story and positive part required")
    return story,part

def _digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest()

def _first_arg(story,part,action,step=None):
    out={"story":story,"part":part,"action":action}
    if step is not None:out["step"]=step
    return {"tool":"central_work_standard","arguments":out}

def advise_live_scope(story, part, board, live, *, step, review_step, blocked_shots):
    """Read-only next scoped inspection. Do not grant edits or pass final review."""
    story,part=_scope(story,part)
    if (step not in (4,5,6,7) or not board.get("ready") or not board.get("lines_exact")
            or live.get("status")!="scene_ready" or live.get("issues")
            or type(live.get("frame")) is not int or not live.get("camera")):
        return None
    frame=live["frame"]
    cards=[c for c in board.get("cards",[]) if len(c.get("frames") or [])==2
           and c["frames"][0]<=frame<=c["frames"][1]]
    if len(cards)!=1:
        return None
    card=cards[0]
    shot=card.get("id")
    if not isinstance(shot,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",shot) or shot in blocked_shots:
        return None
    cuts=live.get("cuts") or []
    if any(not isinstance(c,(tuple,list)) or len(c)!=2 or type(c[1]) is not int for c in cuts):
        return None
    before=[c for c in cuts if c[1]<=frame]
    if not before:
        return None
    last=max(c[1] for c in before)
    active=[c[0] for c in before if c[1]==last]
    if active!=[live["camera"]] or card.get("native_camera_name")!=live["camera"]:
        return None
    call=_first_arg(story,part,"resume",step)
    call["arguments"]["shot"]=shot
    return {"scope":"active_shot_advice","mode":"inspect_unblocked_active_shot","step":step,"shot":shot,
            "frames":card["frames"],"next_call":call,"review_step_still_pending":review_step,
            "blocked_shots":blocked_shots,"qa_pass":False,"render_authorized":False,
            "instruction":"Continue authorized work via this exact scoped preflight. Unrelated shot issues and missing QA records are review notices, not a stop for this route. Preserve native guards and final review."}


def part_continuation(story,part,gate,cards,rows,groups,*,after=None,verified=False):
    """Read-only cursor for an already authorized whole part. No persisted shot ledger."""
    result={"scope":"whole_part_only","step":gate,"qa_pass":False,"render_authorized":False,
            "candidate_routes":list(GATE_ACTIONS[gate]),"round_unit":"worksheet_gate"}
    refresh=_first_arg(story,part,"producer_next")
    if after and not verified:
        return dict(result,mode="resolve_current_shot",shot=after,next_call=None)
    if gate not in (4,7):
        return dict(result,mode="refresh_gate" if after else "use_gate_owner",
                    next_call=refresh if after else None)
    ids=[c.get("id") for c in cards if isinstance(c,dict)]
    if (not ids or len(ids)!=len(cards) or any(not isinstance(x,str) or not x for x in ids)
            or len(set(ids))!=len(ids) or (after and after not in ids)):
        return dict(result,mode="inspect_board",next_call=None)
    start=ids.index(after)+1 if after else 0
    for index,card in enumerate(cards[start:],start):
        frames=card.get("frames")
        if not (isinstance(frames,list) and len(frames)==2 and all(type(f) is int for f in frames)
                and 0<=frames[0]<=frames[1]):
            return dict(result,mode="inspect_board",next_call=None)
        # Only recorded passes covering the entire card may guide a skip.
        # Unscoped placeholders never prove a shot. Always inspect live state before edits.
        needed=[]
        for group in groups:
            related=[r for r in rows if r.get("group")==group and
                     (not r.get("frames") or (r["frames"][0]<=frames[1] and r["frames"][1]>=frames[0]))]
            covered=any(r.get("check")=="pass_" and r.get("state")=="applied" and
                        r.get("review") and r.get("evidence") and r.get("revision") and
                        r.get("frames") and r["frames"][0]<=frames[0] and r["frames"][1]>=frames[1]
                        for r in related)
            if not covered or any(r.get("check")=="fail" or
                                  (r.get("frames") and r.get("check")!="pass_") for r in related):
                needed.append(group)
        if not needed:continue
        call=_first_arg(story,part,"resume",gate)
        call["arguments"]["shot"]=ids[index]
        return dict(result,mode="inspect_next_shot",shot=ids[index],frames=frames,
                    ordinal=index+1,total=len(ids),groups_to_inspect=needed,next_call=call,
                    instruction="Stay in this gate and lease. Inspect the card and live tracks first. Preserve completed work. After scoped checks and evidence continue without waiting for a new message.")
    return dict(result,mode="review_gate_evidence",next_call=refresh,
                instruction="Reconcile coverage in the existing part review before refreshing. Never infer a gate pass from the last shot or loop back to rewrite shot one.")

def decide(story,part,worksheet,record=None,spec=None,render_issue=None):
    """Pure decision from canonical inspect; never mistake recorded evidence for live QA."""
    story,part=_scope(story,part)
    if not isinstance(worksheet,dict) or (worksheet.get("story"),worksheet.get("part"))!=(story,part):
        raise ValueError("Worksheet identity mismatch")
    rows=worksheet.get("steps")
    if not isinstance(rows,list) or [s.get("step") for s in rows if isinstance(s,dict)]!=list(range(1,10)):
        raise ValueError("Complete canonical nine-step inspection required")
    if any(s.get("status") not in ("pass_recorded","pending","fail") for s in rows):
        raise ValueError("Unknown worksheet status")
    if record is not None and (record.get("story"),str(record.get("part")))!=(story,str(part)):
        raise ValueError("Review record identity mismatch")
    if spec is not None and (spec.get("story"),str(spec.get("part")))!=(story,str(part)):
        raise ValueError("Part spec identity mismatch")
    board=worksheet.get("storyboard") or {}
    recorded=list((record or {}).get("rows") or [])
    saved=[r for r in recorded if r.get("group")=="save"]
    render=[r for r in recorded if r.get("group")=="render"]
    save_pass=bool(saved and all(r.get("check")=="pass_" for r in saved))
    render_recorded=bool(render and all(r.get("check")=="pass_" for r in render))
    # An independently read, validated canonical row counts as progress; model
    # prose, arbitrary activity count, time, and changed pending revision do not.
    units=sorted([[str(r.get("group")),str(r.get("id"))] for r in recorded if
                  r.get("check")=="pass_" and r.get("state")=="applied" and r.get("evidence") and r.get("revision") and r.get("review")])
    passes=[s["step"] for s in rows if s["status"]=="pass_recorded"]
    first=next((s["step"] for s in rows if s["status"]!="pass_recorded"),None)
    board_ready=board.get("ready") is True and board.get("lines_exact") is True
    if not board_ready:first=1
    gate=first or 9
    shots=[s.get("id") for s in (spec or {}).get("shots",[]) if isinstance(s,dict)]
    if not shots:shots=[s.get("id") for s in board.get("cards",[]) if isinstance(s,dict)]
    if any(not isinstance(s,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",s) for s in shots) or len(set(shots))!=len(shots):
        raise ValueError("Invalid or ambiguous shot IDs in canonical source")
    blockers=[str(x)[:400] for x in board.get("issues",[])[:12]] if not board_ready else []
    future=[str(render_issue)[:400]] if render_issue else []
    if gate==1:
        status="work_required"
        next_call=_first_arg(story,part,"resume" if board_ready else "prepare_prompt")
        instruction=("The storyboard is already valid. Inspect current live scope instead of rebuilding it only because a review row is missing. Use scoped advice if it returns a route; keep final review pending."
                     if board_ready else "Complete the actual transcript-grounded illustrated board using the canonical source; inspect again. No native scene edit.")
    elif gate==9 and render_issue and save_pass:
        status="delivery_blocked"
        next_call=None
        instruction="Resolve the actual configured destination/target issue before any render; do not invent or overwrite a path."
    elif gate==9 and save_pass:
        # A recorded render pass is historical, not proof that the file exists
        # and is current. The automatic supervisor stops at this boundary.
        status="delivery_verify_required" if render_recorded else "render_approval_required"
        next_call=_first_arg(story,part,"render_check")
        instruction="Independently verify current saved scene and exact output metadata/approval with the existing owner. Never auto-render or declare delivery from recorded rows alone."
    elif gate==9:
        status="work_required"
        next_call=_first_arg(story,part,"resume")
        instruction="Verify current canonical project; use save_progress only within existing authorization, then re-read. Do not render automatically."
    else:
        status="work_required"
        next_call=_first_arg(story,part,"resume")
        instruction="Run canonical resume first; use its actual allowed step and exact execution card. Work on only the first unresolved gate; read back current result and repair only the affected shot."
    primary=list(GATE_ACTIONS[gate])
    if gate==9 and status!="work_required":
        primary=["central_work_standard:render_check","central_work_standard:render_approved (explicit user authorization only)"]
    continuation=worksheet.get("whole_part_continuation") or {}
    if status=="work_required" and continuation.get("step")==gate and continuation.get("mode")=="inspect_next_shot":
        next_call=continuation["next_call"]
        instruction=continuation["instruction"]
    return {"schema":1,"story":story,"part":part,"action":"producer_next","status":status,
            "whole_part_continuation":continuation,"round_unit":"worksheet_gate",
            "step":gate,"next_required_step":first,"recorded_pass_steps":passes,
            "recorded_pass_units":units,"board_ready":board_ready,"save_recorded":save_pass,"render_recorded":render_recorded,
            "progress_key":_digest({"steps":passes,"units":units,"board":board_ready,"saved":save_pass,"render":render_recorded}),
            "exact_shots":shots,"next_call":next_call,"candidate_routes":primary,
            "canonical_route":(worksheet.get("next_action") or {}).get("route"),
            "current_blockers":blockers,"delivery_preflight_issues":future,
            "instruction":instruction,"live_verified":False,"render_authorized":False,"qa_pass":False,
            "worker_dispatched":False,"scene_changed":False,
            "completion_rule":"Only existing owner readback/current visual-audio QA and verified final artifact with required approval can prove delivery. This is a read-only next-work packet."}

def goal_objective(packet):
    """An explicit, scoped native Goal; creating this text never starts a Goal."""
    story,part=_scope(packet["story"],packet["part"])
    ident=json.dumps({"story":story,"part":part,"action":"producer_next"},ensure_ascii=False)
    return ("Finish the authorized existing iClone production scope "+ident+". "
            "Start by calling central_work_standard(action=producer_next) with the exact story/part, then use the canonical resume and allowed shot/card. "
            "Read the existing full brief once if not already received. Do not recreate passed gates or a new queue. "
            "One round covers the current worksheet gate across all its shots. Never settle or ask the owner to continue after one camera. "
            "After each scoped repair_check inspect the real evidence, then use whole_part_continuation.next_call within the same lease. "
            "At the gate boundary record evidence in the existing review and refresh producer_next. "
            "A chat message, plan, exit 0, job count, or historical PASS is not delivery. "
            "Choose suitable specialized registered tools for the current gate, with actual run/task/shot evidence and readback; justify a safe alternative if not applicable. "
            "Do not dispatch other production workers for this same scene concurrently. "
            "If progress stalls, diagnose and use a genuinely different allowed approach; do not repeat an uncertain write. "
            "Continue until all authorized work is verified. If final render is not explicitly authorized, stop at the existing render approval boundary; otherwise use the exact existing approval owner and verify the canonical MP4 metadata. "
            "Stop for a real missing authorization, budget, dependency, ambiguous state, or unresolved failure. Never invent approval or weaken existing guards. "
            "Do not modify tools, policies, other scenes, credits, or source assets to make this task pass.")

def supervise(read_next, worker, *, max_rounds=12, max_stagnant=2):
    """Reusable bounded continuation loop for a host with an authorized worker.

    read_next is a trusted fresh canonical reader, not worker output. worker
    returns a settled acknowledgement (returned/blocked/approval_required/
    uncertain). Only returned can re-enter after a new read, and it must
    explicitly report that no operation is unresolved. No retry on exceptions.
    No implicit render or independent write route. This prototype is synchronous;
    the host owns exclusive scope, persistence, provider and interruption.
    """
    if type(max_rounds) is not int or not 1<=max_rounds<=40 or type(max_stagnant) is not int or not 1<=max_stagnant<=5:
        raise ValueError("Explicit bounded limits required")
    history=[];seen=set();scope=None;stagnant=0
    def result(state,packet=None,reason=""):
        return {"status":state,"rounds":len(history),"history":history,"next":packet,
                "reason":reason,"production_complete":False,"render_authorized":False}
    try:packet=read_next()
    except Exception as e:return result("readback_failed",reason=type(e).__name__)
    for i in range(max_rounds+1):
        try:
            current=_scope(packet["story"],packet["part"])
            key=packet["progress_key"]
            if not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{64}",key):raise ValueError("Bad progress identity")
            if scope is None:scope=current
            if current!=scope:raise ValueError("Changed scope")
            if packet.get("action")!="producer_next":raise ValueError("Not canonical producer packet")
        except (AttributeError,KeyError,TypeError,ValueError) as e:return result("invalid_readback",reason=type(e).__name__)
        if packet.get("status")!="work_required":
            return result(packet.get("status","blocked"),packet)
        if i==max_rounds:return result("round_budget_reached",packet)
        if key in seen:stagnant+=1
        else:seen.add(key);stagnant=0
        if stagnant>=max_stagnant:return result("no_verified_progress",packet,"No new canonical recorded pass or board readiness; do not loop blindly.")
        # Fresh packet, never resend last command automatically.
        row={"round":i+1,"step":packet["step"],"progress_key":key}
        history.append(row)
        try:ack=worker(packet)
        except Exception as e:
            row["worker_status"]="uncertain"
            return result("worker_uncertain",packet,type(e).__name__)
        if not isinstance(ack,dict):return result("worker_uncertain",packet,"Invalid acknowledgement; reconcile before retry")
        row["worker_status"]=ack.get("status")
        if ack.get("status")!="returned" or ack.get("settled") is not True:
            return result("worker_paused" if ack.get("status") in ("blocked","approval_required") else "worker_uncertain",packet)
        try:packet=read_next()
        except Exception as e:return result("readback_failed",reason=type(e).__name__)
    raise AssertionError("Unreachable")
