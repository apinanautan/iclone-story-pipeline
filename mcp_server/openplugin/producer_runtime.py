"""Persistent single-goal control for Dino Dot. No model, provider, or browser calls.

The existing central worksheet remains the only production/QA authority.
This file stores *execution ownership and continuation* only, not work items,
production passes, render approvals or another checklist.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
import uuid

from mcp_server.openplugin import producer_supervision as supervisor

ROOT=Path(__file__).resolve().parents[2]
HEX=re.compile(r"^[a-f0-9]{32}$")
STATUSES={"ready","in_flight","pause_requested","paused","blocked",
          "reconcile_required","no_verified_progress","round_budget_reached",
          "render_approval_required","delivery_verify_required","delivery_blocked","cancelled"}
LEASE_STATES={"in_flight","pause_requested","reconcile_required"}
STARTABLE={"cancelled","render_approval_required","delivery_verify_required","delivery_blocked"}
OUTCOMES={"returned","blocked","approval_required","uncertain"}

def state_dir(root=ROOT):
    root=Path(root).resolve()
    key=hashlib.sha256(os.path.normcase(str(root)).encode("utf-8")).hexdigest()[:16]
    # Local host state, not a production scene or a second review record.
    return Path(os.environ.get("LOCALAPPDATA",str(Path.home()/".local")))/"MyComp Bot"/"studio-hub-goals"/key

SCHEDULE_SOURCE="official Scheduled tool observation"
SCHEDULE_TTL=900

def schedule_observation(root,run_id,*,now=None):
    """Read an externally collected snapshot only; never contact/launch a Dot.

    A snapshot is not cloud authentication, ownership, or proof of causal wake.
    Unlinked, expired, malformed, or absent observations are unverified.
    """
    result={"status":"unverified","source":"none","dot_identity_verified":False,
            "scheduler_wake_verified":False,"live":False}
    if not isinstance(run_id,str) or not HEX.fullmatch(run_id):return result
    now=time.time() if now is None else now
    path=state_dir(root)/"schedule-observation.json"
    try:
        if not path.is_file() or path.stat().st_size>65536:return result
        s=json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(s,dict) or s.get("source")!=SCHEDULE_SOURCE or s.get("run_id")!=run_id:return result
        checked=s.get("checked_at")
        if type(checked) not in (int,float) or not 0<checked<=now+5:return result
        result.update(source=SCHEDULE_SOURCE,checked_at=checked)
        if now-checked>SCHEDULE_TTL:
            return {**result,"status":"snapshot_expired"}
        count=s.get("visible_task_count")
        if type(count) is int and 0<=count<=10000:result["visible_task_count"]=count
        tasks=s.get("matched_tasks")
        if not isinstance(tasks,list) or len(tasks)>20:return result
        valid=[]
        for t in tasks:
            if not isinstance(t,dict) or t.get("exact_goal_marker") is not True:continue
            key=t.get("task_ref_hash")
            if not isinstance(key,str) or not re.fullmatch(r"[0-9a-f]{64}",key):continue
            status=t.get("status")
            if status not in ("active","paused","finished"):continue
            row={"task_ref_hash":key,"status":status,
                 "model_compatible":t.get("model_compatible") is True}
            for k in ("next_at","last_at","last_started_at","last_completed_at"):
                v=t.get(k)
                if type(v) in (int,float) and 0<v<1e15:row[k]=v
            valid.append(row)
        result["linked_count"]=len(valid)
        active=[t for t in valid if t["status"]=="active" and t["model_compatible"] and t.get("next_at",0)>now]
        if active:
            t=min(active,key=lambda x:x["next_at"])
            result.update(status="scheduled_snapshot",next_at=t["next_at"],task_ref_hash=t["task_ref_hash"])
        else:result["status"]="no_active_linked_task" if valid else "not_linked_in_visible_snapshot"
        return result
    except (OSError,ValueError,TypeError,KeyError):
        return result

def canonical(root,story,part):
    from mcp_server.central_work_standard import central_standard
    return central_standard(root,story,part,action="producer_next")

def _atomic(path,value):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".goal-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(value,f,ensure_ascii=False,indent=2)
            f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)

@contextmanager
def _lock(directory):
    directory.mkdir(parents=True,exist_ok=True)
    p=directory/"goal.lock"
    with p.open("a+b") as f:
        if f.tell()==0:f.write(b"0");f.flush()
        f.seek(0)
        if os.name=="nt":
            import msvcrt
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:raise RuntimeError("Goal state busy; inspect once before retrying") from None
        else:
            import fcntl
            try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError:raise RuntimeError("Goal state busy; inspect once before retrying") from None
        try:yield
        finally:
            f.seek(0)
            if os.name=="nt":msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(f,fcntl.LOCK_UN)

def _progress_units(packet):
    units=packet.get("recorded_pass_units")
    steps=packet.get("recorded_pass_steps")
    if not isinstance(units,list) or not isinstance(steps,list):
        raise ValueError("Canonical progress units missing")
    keys=["step:"+str(x) for x in steps if type(x) is int and 1<=x<=9]
    for x in units:
        if not isinstance(x,list) or len(x)!=2 or any(not isinstance(y,str) for y in x):
            raise ValueError("Invalid recorded progress unit")
        keys.append("row:"+hashlib.sha256(json.dumps(x,ensure_ascii=True).encode()).hexdigest())
    if packet.get("board_ready") is True:keys.append("board-ready")
    return set(keys)

def _next_view(packet):
    """Small snapshot of the canonical gate, not another task list."""
    call=packet.get("next_call") or {}
    args=call.get("arguments") or {}
    return {"whole_part_continuation":packet.get("whole_part_continuation",{}),
            "step":packet["step"],"canonical_status":packet["status"],
            "recorded_pass_steps":list(packet.get("recorded_pass_steps") or []),
            "next_tool":str(call.get("tool") or "")[:100],
            "next_action":str(args.get("action") or packet.get("trial_next_operation") or "")[:100],
            "candidate_routes":[str(x)[:180] for x in (packet.get("candidate_routes") or [])[:12]],
            "exact_shots":list((packet.get("exact_shots") or [])[:100]),
            "current_blockers":[str(x)[:250] for x in (packet.get("current_blockers") or [])[:8]],
            "delivery_preflight_issues":[str(x)[:250] for x in (packet.get("delivery_preflight_issues") or [])[:4]],
            "instruction":str(packet.get("instruction") or "")[:600]}

def _local_round_evidence(root,goal,lease):
    # Existing read-only log/SQLite owners, wider bounded sample at settlement.
    # No native action or cloud dispatch; no raw commands copied to Goal state.
    from scripts import live_workspace as w
    from scripts import workspace_tool_catalog as c
    events=[];errors=[]
    for p,marker in ((w.DINO/"runtime/engine.log",None),(Path(root)/"progress/now_log.txt",b"@workspace ")):
        try:
            if not p.is_file():raise FileNotFoundError(p.name)
            events.extend(w.tail_events(p,marker,cap=4*1048576,max_events=2400))
        except (OSError,ValueError) as e:errors.append(type(e).__name__)
    jobs,err=w.read_jobs(w.DINO/"state.sqlite3",limit=1000,root=root)
    if err:errors.append(err)
    rows,plans=w.merge_activity(events,jobs,limit=2500)
    return c.goal_round_evidence(rows,goal,lease,plans,errors)

def _validate(s):
    if not isinstance(s,dict) or s.get("schema")!=1 or s.get("worker")!="Dino Dot":
        raise ValueError("Invalid Goal state; do not replace")
    supervisor._scope(s.get("story"),s.get("part"))
    if not isinstance(s.get("run_id"),str) or not HEX.fullmatch(s["run_id"]) or s.get("status") not in STATUSES:
        raise ValueError("Invalid Goal identity/status")
    if type(s.get("rounds")) is not int or type(s.get("max_rounds")) is not int or not 0<=s["rounds"]<=s["max_rounds"]<=40 or s["max_rounds"]<1:
        raise ValueError("Invalid Goal round limit")
    if type(s.get("stagnant")) is not int or not 0<=s["stagnant"]<=2:
        raise ValueError("Invalid Goal progress state")
    if not isinstance(s.get("seen"),list) or len(s["seen"])>81 or any(not isinstance(x,str) or not re.fullmatch(r"[a-f0-9]{64}",x) for x in s["seen"]):
        raise ValueError("Invalid Goal evidence identity")
    if not isinstance(s.get("observed"),list) or len(s["observed"])>10000 or any(not isinstance(x,str) or len(x)>80 for x in s["observed"]):
        raise ValueError("Invalid observed progress units")
    history=s.get("round_history",[])
    if not isinstance(history,list) or len(history)>40 or any(not isinstance(x,dict) or type(x.get("round")) is not int or not 1<=x["round"]<=s["rounds"] for x in history):
        raise ValueError("Invalid Goal round history")
    if len({x["round"] for x in history})!=len(history):
        raise ValueError("Duplicate settled round history")
    lease=s.get("lease")
    if (s["status"] in LEASE_STATES)!=bool(lease):raise ValueError("Unresolved Goal lease; reconcile")
    if lease and (not isinstance(lease,dict) or not isinstance(lease.get("id"),str) or not HEX.fullmatch(lease["id"]) or lease.get("round")!=s["rounds"]):
        raise ValueError("Invalid Goal lease")
    return s

class Goal:
    def __init__(self,root=ROOT,directory=None,reader=None,evidence_reader=None):
        self.root=Path(root).resolve()
        self.directory=Path(directory) if directory is not None else state_dir(self.root)
        self.path=self.directory/"active-goal.json"
        self.reader=reader or (lambda story,part:canonical(self.root,story,part))
        # Isolated acceptance/tests inject their own canonical fixture. Never
        # attribute production log activity to those fixtures.
        self.evidence_reader=evidence_reader if evidence_reader is not None else (
            (lambda g,l:_local_round_evidence(self.root,g,l)) if reader is None else None)

    def _read(self):
        if not self.path.is_file():return None
        return _validate(json.loads(self.path.read_text(encoding="utf-8-sig")))

    def status(self):
        # Atomic replacement gives a complete old/new state even across processes.
        s=self._read()
        if s is None:return {"status":"no_goal","worker":"Dino Dot","worker_dispatched":False,
                             "scene_changed":False,"render_authorized":False}
        return self._view(s)

    def _view(self,s):
        out={k:s[k] for k in ("schema","run_id","story","part","worker","status","rounds","max_rounds","stagnant","started_at","updated_at","step","reason","lease","last_receipt","round_history","next_work","objective","pending_tool_evidence") if k in s}
        out.update(qa_authority="central_work_standard",scene_changed=False,render_authorized=False,
                   production_complete=False,worker_dispatched=False,
                   dispatch_mode="Dot pulls through existing authorized computer connection; no push",
                   worker_identity_verified=False,scheduler_wake_verified=False,
                   recorded_rounds=len(s.get("round_history",[])))
        return out

    def _write(self,s):
        s["updated_at"]=time.time()
        _validate(s);_atomic(self.path,s)
        return self._view(s)

    def _packet(self,s):
        p=self.reader(s["story"],s["part"])
        if not isinstance(p,dict) or (p.get("story"),p.get("part"),p.get("action"))!=(s["story"],s["part"],"producer_next"):
            raise ValueError("Canonical Goal scope mismatch")
        if not isinstance(p.get("progress_key"),str) or not re.fullmatch(r"[a-f0-9]{64}",p["progress_key"]):
            raise ValueError("Invalid canonical progress key")
        if p.get("status") not in {"work_required","render_approval_required","delivery_verify_required","delivery_blocked"}:
            raise ValueError("Unknown canonical continuation state")
        _progress_units(p)
        s["next_work"]=_next_view(p)
        return p

    def _observe_round(self,s,lease):
        if self.evidence_reader is None:
            return {"status":"isolated_reader","matched_calls":0,"work_or_check_returned":0,
                    "unresolved_count":0,"dot_identity_verified":False,"qa_pass":False}
        try:
            e=self.evidence_reader(s,lease)
            if not isinstance(e,dict):raise ValueError("Invalid evidence packet")
            return e
        except Exception as exc:
            return {"status":"unavailable","error_type":type(exc).__name__,"matched_calls":0,
                    "work_or_check_returned":0,"unresolved_count":0,"dot_identity_verified":False,"qa_pass":False}

    def _record_round(self,s,lease,outcome,added,evidence):
        row={"round":lease["round"],"step":lease["step"],"outcome":outcome,
             "claimed_at":lease.get("claimed_at"),"settled_at":time.time(),
             "task_prefix":lease.get("task_prefix") or "r%02d"%lease["round"],
             "next_step":s["next_work"]["step"],"canonical_progress_changed":bool(added),
             "new_recorded_units":len(added),"tool_evidence":evidence,
             "dot_identity_verified":False,"qa_pass":False}
        s.setdefault("round_history",[]).append(row)
        s["last_receipt"]=row

    def _need(self,run_id):
        s=self._read()
        if s is None or s["run_id"]!=run_id:raise ValueError("Exact current Goal ID required")
        return s

    def start(self,story,part,*,explicit=False,max_rounds=12):
        supervisor._scope(story,part)
        if explicit is not True:raise PermissionError("Owner must explicitly set the scoped Dot Goal")
        if type(max_rounds) is not int or not 1<=max_rounds<=40:raise ValueError("Goal round limit 1..40")
        with _lock(self.directory):
            old=self._read()
            if old and old["status"] not in STARTABLE:
                raise RuntimeError("An existing Goal is active, paused, blocked or unresolved; inspect it instead of replacing it")
            s={"schema":1,"run_id":uuid.uuid4().hex,"story":story,"part":part,"worker":"Dino Dot",
               "status":"ready","rounds":0,"max_rounds":max_rounds,"stagnant":0,"seen":[],"observed":[],
               "started_at":time.time(),"updated_at":time.time(),"step":None,"reason":"","lease":None,"last_receipt":None,
               "round_history":[],"objective":"Complete the exact authorized part through existing central QA and delivery boundary"}
            p=self._packet(s);s["step"]=p["step"];s["observed"]=sorted(_progress_units(p))
            if p["status"]!="work_required":s["status"]=p["status"];s["reason"]=p["instruction"]
            result=self._write(s)
            result["next"]=p
            return result

    def claim(self,run_id):
        """No lease may be stolen, replayed, or expired automatically."""
        with _lock(self.directory):
            s=self._need(run_id)
            if s["status"]!="ready":return self._view(s)
            p=self._packet(s);s["step"]=p["step"]
            if p["status"]!="work_required":
                s["status"]=p["status"];s["reason"]=p["instruction"]
                return {**self._write(s),"next":p}
            if s["rounds"]>=s["max_rounds"]:
                s["status"]="round_budget_reached";s["reason"]="Round budget reached; no new work"
                return self._write(s)
            s["rounds"]+=1
            key=p["progress_key"]
            if key not in s["seen"]:s["seen"].append(key)
            observed=set(s["observed"]);current=_progress_units(p)
            if current-observed:s["stagnant"]=0
            s["observed"]=sorted(observed|current)
            s["lease"]={"id":uuid.uuid4().hex,"round":s["rounds"],"step":p["step"],
                        "progress_key":key,"claimed_at":time.time(),"task_prefix":"r%02d"%s["rounds"],
                        "previous_settled_round":(s.get("last_receipt") or {}).get("round")}
            s["status"]="in_flight";s["reason"]="Dino claimed one bounded round; settle only after all actual operations resolve"
            return {**self._write(s),"claim_granted":True,"next":p,
                    "round_unit":"worksheet_gate",
                    "after_gate":["-m","mcp_server.openplugin.producer_runtime","settle","--run-id",run_id,
                                  "--lease-id",s["lease"]["id"],"--outcome","returned","--settled","--claim-next","--compact"],
                    "instruction":"Keep the same lease for all shots of this gate. Follow whole_part_continuation after each verified repair. Use after_gate only after operations settle and review evidence is recorded. Use only actual central owner allowed scope and specialized routes. Do not change other scenes or use paid services. Use the exact lease.task_prefix as task ID or prefix (e.g. r01-motion); link run_id and exact shot in actual work/QA metadata. Do not label Goal control commands as work. Settle when operations have resolved; if uncertain, stop, do not retry."}

    def settle(self,run_id,lease_id,outcome,*,settled=False,reason=""):
        if outcome not in OUTCOMES or type(settled) is not bool:raise ValueError("Invalid round outcome")
        if not isinstance(reason,str) or len(reason)>400:raise ValueError("Use one short non-sensitive reason")
        # Never persist provider transcripts or arbitrary command results.
        if re.search(r"(?i)bearer\s|api[_ -]?key|password|secret|authorization\s*:|https?://",reason):
            raise ValueError("Do not put sensitive details or URLs in Goal reason")
        with _lock(self.directory):
            s=self._need(run_id);lease=s.get("lease")
            if s["status"] not in ("in_flight","pause_requested") or not lease or lease["id"]!=lease_id:
                raise ValueError("Exact active unsettled lease required; inspect previous result, never replay")
            if outcome=="uncertain" or not settled:
                s["status"]="reconcile_required";s["reason"]=reason or "Operation may have applied; no replay"
                return self._write(s)
            evidence=self._observe_round(s,lease)
            if evidence.get("unresolved_count",0)>0:
                s["status"]="reconcile_required";s["reason"]="Actual linked operation is unresolved; retain lease and inspect native owner before retry"
                s["pending_tool_evidence"]=evidence
                return self._write(s)
            # Read the authoritative worksheet ourselves after the actual tool
            # operations, not the worker's claimed status/progress count.
            try:p=self._packet(s)
            except Exception:
                s["status"]="reconcile_required";s["reason"]="Canonical readback failed after work; reconcile before another round"
                return self._write(s)
            old=s["status"];key=p["progress_key"]
            observed=set(s["observed"]);current=_progress_units(p)
            added=current-observed
            advanced=bool(added)
            s["observed"]=sorted(observed|current)
            if key not in s["seen"]:s["seen"].append(key)
            s["stagnant"]=0 if advanced else min(2,s["stagnant"]+1)
            self._record_round(s,lease,outcome,added,evidence)
            s.pop("pending_tool_evidence",None)
            s["step"]=p["step"];s["lease"]=None
            if old=="pause_requested":
                s["status"]="paused";s["reason"]="Owner requested pause; last operation settled"
            elif outcome!="returned":
                s["status"]="blocked";s["reason"]=reason or "Worker requires real dependency or approval"
            elif p["status"]!="work_required":
                s["status"]=p["status"];s["reason"]=p["instruction"]
            elif s["stagnant"]>=2:
                s["status"]="no_verified_progress";s["reason"]="Two rounds without new recorded evidence; diagnose, do not repeat blindly"
            elif s["rounds"]>=s["max_rounds"]:
                s["status"]="round_budget_reached";s["reason"]="Round budget reached"
            else:
                s["status"]="ready";s["reason"]="Canonical readback complete; claim next round"
            return {**self._write(s),"next":p,"continue_without_user_message":s["status"]=="ready"}

    def settle_and_claim(self,run_id,lease_id,*,settled=False,reason=""):
        """Opt-in handoff for the active worker. Never renew a blocked/paused lease."""
        result=self.settle(run_id,lease_id,"returned",settled=settled,reason=reason)
        if not result.get("continue_without_user_message"):
            return result
        evidence=result["last_receipt"]["tool_evidence"]
        gaps=[{"task_id":x.get("task_id"),"expected_tool_id":x.get("expected_tool_id"),
               "state":x.get("state")} for x in evidence.get("plan_tasks",[])
              if x.get("state")!="matching_work_call_observed"]
        # claim() takes the lock again and rechecks pause, ownership, budget and fresh gate.
        following=self.claim(run_id)
        following["continue_without_user_message"]=following.get("claim_granted") is True
        following["previous_tool_gaps"]=gaps
        if gaps or not evidence.get("work_or_check_returned"):
            following["tool_followup"]="Check the linked tool IDs and actual evidence. Use the relevant registered tool or explain the alternative. Never replay a write for telemetry."
        return following

    def pause(self,run_id):
        with _lock(self.directory):
            s=self._need(run_id)
            if s["status"]=="in_flight":
                s["status"]="pause_requested";s["reason"]="No new round; wait for existing operation to settle"
            elif s["status"]=="ready":
                s["status"]="paused";s["reason"]="Owner paused"
            return self._write(s)

    def resume(self,run_id,*,explicit=False):
        if explicit is not True:raise PermissionError("Explicit owner resume required")
        with _lock(self.directory):
            s=self._need(run_id)
            if s["status"] not in ("paused","blocked"):
                raise RuntimeError("Only settled paused/blocked Goal can resume; do not reset an uncertain lease or exhausted budget")
            p=self._packet(s);s["step"]=p["step"]
            if p["status"]!="work_required":s["status"]=p["status"];s["reason"]=p["instruction"]
            elif s["rounds"]>=s["max_rounds"]:s["status"]="round_budget_reached";s["reason"]="Round budget reached"
            elif s["stagnant"]>=2:s["status"]="no_verified_progress";s["reason"]="Investigate repeated no-progress rounds"
            else:s["status"]="ready";s["reason"]="Owner resumed existing Goal; no completed work reset"
            return {**self._write(s),"next":p}

    def reconcile(self,run_id,lease_id,*,explicit=False,reason=""):
        # Recovery is never inferred from timeouts or absence of a process.
        # The operator confirms that actual commands have settled and checks
        # the existing native owner; only then may this lease become paused.
        if explicit is not True:
            raise PermissionError("Explicit owner reconciliation required")
        if not isinstance(reason,str) or not reason.strip() or len(reason)>400 or re.search(r"(?i)bearer|api[_ -]?key|password|secret|https?://",reason):
            raise ValueError("Provide a short non-sensitive reason for confirmed native readback")
        with _lock(self.directory):
            s=self._need(run_id);lease=s.get("lease")
            if s["status"] not in LEASE_STATES or not lease or lease.get("id")!=lease_id:
                raise ValueError("Exact unresolved lease required")
            p=self._packet(s)
            observed=set(s["observed"]);current=_progress_units(p)
            s["observed"]=sorted(observed|current)
            evidence=self._observe_round(s,lease)
            if evidence.get("active_unresolved_count",evidence.get("unresolved_count",0))>0:
                raise RuntimeError("Actual linked operations still active; inspect them before reconciliation")
            self._record_round(s,lease,"owner_reconciled",current-observed,evidence)
            s["last_receipt"]["owner_reconciliation_reason"]=reason
            s.pop("pending_tool_evidence",None)
            if current-observed:s["stagnant"]=0
            s["step"]=p["step"];s["lease"]=None;s["status"]="paused"
            s["reason"]="Owner reconciled actual operation; explicit resume required: "+reason
            return {**self._write(s),"next":p}

    def cancel(self,run_id,*,explicit=False):
        if explicit is not True:raise PermissionError("Explicit owner cancellation required")
        with _lock(self.directory):
            s=self._need(run_id)
            if s.get("lease"):raise RuntimeError("Unresolved round must be reconciled before cancellation; no automatic replay")
            s["status"]="cancelled";s["reason"]="Owner cancelled the Goal; production files untouched"
            return self._write(s)

def worker_view(result):
    """Cut repeated history from agent responses. Full state stays available in status."""
    out={k:v for k,v in result.items() if k not in ("round_history","last_receipt","objective")}
    if "next" in out:
        out.pop("next_work",None)
        out["next"]={k:v for k,v in out["next"].items() if k not in
                    ("goal_objective","recorded_pass_units","progress_key")}
    receipt=result.get("last_receipt")
    if receipt:
        out["last_receipt"]={k:receipt.get(k) for k in ("round","step","next_step","outcome","new_recorded_units")}
        evidence=receipt.get("tool_evidence") or {}
        out["last_receipt"]["tool_evidence"]={k:evidence[k] for k in
            ("status","matched_calls","work_or_check_returned","failed_calls","unresolved_count") if k in evidence}
    return out

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=("status","start","claim","settle","pause","resume","reconcile","cancel"))
    ap.add_argument("--story");ap.add_argument("--part",type=int)
    ap.add_argument("--run-id");ap.add_argument("--lease-id")
    ap.add_argument("--outcome",choices=sorted(OUTCOMES));ap.add_argument("--settled",action="store_true")
    ap.add_argument("--reason",default="");ap.add_argument("--max-rounds",type=int,default=12)
    ap.add_argument("--compact",action="store_true",help="Omit repeated round history and objectives in worker responses")
    ap.add_argument("--claim-next",action="store_true",help="After a settled returned gate, claim the next allowed round")
    ap.add_argument("--owner-confirmed",action="store_true",help="Use only for an actual explicit owner request")
    a=ap.parse_args(argv)
    g=Goal()
    try:
        if a.claim_next:
            if a.action!="settle" or a.outcome!="returned" or not a.settled:
                raise ValueError("--claim-next requires settle --outcome returned --settled")
            result=g.settle_and_claim(a.run_id,a.lease_id,settled=True,reason=a.reason)
        elif a.action=="status":result=g.status()
        elif a.action=="start":result=g.start(a.story,a.part,explicit=a.owner_confirmed,max_rounds=a.max_rounds)
        elif a.action=="claim":result=g.claim(a.run_id)
        elif a.action=="settle":result=g.settle(a.run_id,a.lease_id,a.outcome,settled=a.settled,reason=a.reason)
        elif a.action=="pause":result=g.pause(a.run_id)
        elif a.action=="resume":result=g.resume(a.run_id,explicit=a.owner_confirmed)
        elif a.action=="reconcile":result=g.reconcile(a.run_id,a.lease_id,explicit=a.owner_confirmed,reason=a.reason)
        else:result=g.cancel(a.run_id,explicit=a.owner_confirmed)
        if a.compact:result=worker_view(result)
        print(json.dumps(result,ensure_ascii=True,indent=None if a.compact else 2));return 0
    except (OSError,ValueError,RuntimeError,PermissionError,KeyError,TypeError) as e:
        print(json.dumps({"status":"blocked","error":str(e)[:300],"scene_changed":False,"render_authorized":False},ensure_ascii=True))
        return 1

if __name__=="__main__":raise SystemExit(main())
