"""Read-only Dino activity mascot; animation follows observed tool evidence.

Not a model-thought indicator, Dot identity verifier, cloud scheduler, or
production runner. Uses the existing Studio Hub Monitor snapshot.
"""
from __future__ import annotations
from pathlib import Path
import math
import re
import time
import tkinter as tk
from tkinter import ttk
import concurrent.futures
try:
    from .workspace_mascot_motion import MotionPlayer
    from .workspace_mascot_rig import render_pose, room_festival, room_garland, stepped_wall
except ImportError:
    from workspace_mascot_motion import MotionPlayer
    from workspace_mascot_rig import render_pose, room_festival, room_garland, stepped_wall
try:
    from .workspace_tool_catalog import observed_activity_kind, observed_activity_mode
except ImportError:
    from workspace_tool_catalog import observed_activity_kind, observed_activity_mode

SCREEN_MASCOT_LABEL='\u0e15\u0e31\u0e27\u0e01\u0e32\u0e23\u0e4c\u0e15\u0e39\u0e19\u0e1a\u0e19\u0e2b\u0e19\u0e49\u0e32\u0e08\u0e2d'
FLOATING_KEY="#01fe02"
SPRITE_H=152
BADGE_H=60
MASCOT_H=SPRITE_H+BADGE_H
FRESH_SECONDS=8
LONG_SECONDS=300
ACTIVE={"running","starting","started","queued","pending","approval_required"}
FAIL={"failed","raised","blocked","timed_out","interrupted","result not observed"}
SOURCE={"trellis_cli","memory_cli","ac9_cli","dino_mcp","dino_job","dino_mcp + job","story_mcp","colab_cli","angelo_python","angelo_render_receipt"}
READ_TOOLS={"diagnostics","workspace_plan","status","skill_info","plugin_capabilities"}
READ_ACTIONS={"status","inspect","inspect_sound","inspect_materials","prepare_prompt","producer_next","render_check","health","list","get","read","describe","template","discover","resume"}
GOAL_BLOCKED={"blocked","delivery_blocked","reconcile_required","no_verified_progress","round_budget_reached","unreadable"}
PALETTE={"working":"#087c66","checking":"#287ac1","waiting":"#b47518","blocked":"#bb4f42",
         "quiet":"#64748b","stale":"#64748b","ready":"#8262ad","paused":"#64748b","returned":"#287ac1","scheduled":"#8262ad","resumed":"#087c66","completed":"#087c66"}
TEXT={"working":"WORKING","checking":"CHECKING","waiting":"WAITING","blocked":"BLOCKED",
      "quiet":"NO LIVE SIGNAL","stale":"STALE DATA","ready":"READY","paused":"PAUSED","returned":"RESULT RECEIVED","scheduled":"SCHEDULED","resumed":"RESUMED","completed":"COMPLETED"}

def _n(x):
    return float(x) if type(x) in (int,float) and math.isfinite(x) and 0<x<1e15 else 0.
def _stamp(x):
    return time.strftime("%H:%M:%S",time.localtime(x)) if _n(x) else "—"
def _text(value,maxlen=100):
    # Snapshots have already passed the canonical safe_object redactor.
    return str(value or "").replace("\n"," ").replace("\r"," ")[:maxlen]
def _time(row):
    return _n(row.get("finished_at")) or _n(row.get("at"))
def _scope(row):
    s=row.get("scope")
    return s if isinstance(s,dict) else {}
def _matches(row,target,cc5):
    s=_scope(row)
    if cc5:
        return bool(cc5[0] and cc5[1] and (s.get("workflow"),s.get("story"),s.get("actor"))==("cc5",cc5[0],cc5[1]))
    return bool(target and s.get("workflow")!="cc5" and (s.get("story"),s.get("part"))==tuple(target))
def _name(row):
    name=_text(row.get("tool_id") or row.get("tool") or "tool",65)
    p=row.get("parameters") or {}
    action=row.get("operation") or (p.get("action") if isinstance(p,dict) else "")
    return name+(" / "+_text(action,45) if action and action!=name else "")
SHORT_TOOLS={
    "angelo-motion":"Angelo","motionbricks":"MotionBricks","motionbricks-motion":"MotionBricks",
    "formframe":"FormFrame","forma-mesh":"Forma","bda-anchor":"BDA","rigfit-cpu":"RigFit",
    "stablegen-trellis2":"TRELLIS.2","studio-shot-memory":"Memory","ac9-cloth":"AC9","ac9-partfit-contact":"PartFit","mesh-quality":"Mesh QA","scene_command":"iClone","rgb_mocap":"MoCap","snap_current":"iClone","storyboard_sketch_generate":"Board",
    "central_work_standard":"Story","iclone_native":"iClone","iclone-pose-views":"iClone QA",
    "CC5 Python Bridge":"CC5","blender_mcp":"Blender","portable_worker":"Worker",
    "gen_image":"Image","safe_hair":"Hair","rustwtm":"System","batch_execute":"Batch",
    "batch_read":"Files","filesystem":"Files","dom_cdp":"Browser","windows_automation":"Windows",
    "accessibility":"UI","diagnostics":"Check","keyboard":"Keyboard","mouse":"Mouse",
    "vision":"Vision","api":"API","shell":"Shell","call_tool":"Tool",
}
def short_tool(row):
    """Only canonical observed tool identities or the actual executable basename."""
    raw=str(row.get("tool_id") or row.get("tool") or "")
    if raw.startswith(("mcp:dino:","mcp:story:")):raw=raw.rsplit(":",1)[-1]
    if raw.startswith("source:"):return "CC5" if row.get("scope",{}).get("workflow")=="cc5" else "Tool"
    if raw=="shell":
        p=row.get("parameters") or {}
        exe=str(p.get("executable") or "").replace("\\","/").rsplit("/",1)[-1].lower() if isinstance(p,dict) else ""
        exe=exe.removesuffix(".exe")
        if exe in ("py","pyw") or re.fullmatch(r"python(?:w|[0-9.]+)?",exe):return "Python"
        return {"powershell":"PS","pwsh":"PS","blender":"Blender","uv":"uv","git":"Git","cmd":"CMD"}.get(exe,"Shell")
    if raw in SHORT_TOOLS:return SHORT_TOOLS[raw]
    return raw[:10]+("..." if len(raw)>10 else "") if re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,79}",raw) else ""


def _read(row):
    p=row.get("parameters") or {}
    if not isinstance(p,dict):p={}
    return (row.get("usage_kind") in ("discovery","dry_run") or
            row.get("tool") in READ_TOOLS or
            str(row.get("operation") or "") in READ_ACTIONS or str(p.get("action") or "") in READ_ACTIONS or
            p.get("dry_run") is True)

def presence(data,*,now=None,target=None,cc5=None):
    """Derive a status from current reported evidence, never extrapolate AI thought."""
    now=time.time() if now is None else now
    snap=_n(data.get("at"))
    base={"state":"quiet","label":TEXT["quiet"],"detail":"ยังไม่พบงานที่กำลังรันในข้อมูลเครื่อง",
          "scope":"ไม่ยืนยันตัวตน Dot จาก log เครื่อง","progress":"","last":"—",
          "evidence":"","snapshot_at":snap,"animated":False,"age":None,"scope_match":False,
          "cloud_thinking":"unobservable","scheduler":"unverified","followup":"",
          "worker_identity_verified":False,"scheduler_wake_verified":False,"goal_linked":False,"tool_short":"","activity_kind":"","activity_mode":""}
    rows=[r for r in (data.get("activity") or []) if isinstance(r,dict) and r.get("source") in SOURCE and
          r.get("event")!="workspace_plan" and _time(r) and _time(r)<=now+5 and _n(r.get("at"))<=now+5]
    rows.sort(key=_time,reverse=True)
    local=[r for r in rows if _matches(r,target,cc5)]
    selected=bool(target or cc5)
    latest=(local[0] if local else None) if selected else (rows[0] if rows else None)
    if latest:
        base["last"]=_stamp(_time(latest))+" · "+_name(latest)+" · "+_text(latest.get("status"),35)
    if target and not cc5 and data.get("target")==target:
        steps=(data.get("worksheet") or {}).get("steps") or []
        if steps:
            passed=sum(x.get("status")=="pass_recorded" for x in steps if isinstance(x,dict))
            first=next((x for x in steps if isinstance(x,dict) and x.get("status")!="pass_recorded"),{})
            base["progress"]=f"ใบตรวจ {passed}/{len(steps)} ตามบันทึก"+(f" · ค้างขั้น {first.get('step')}" if first else " · ต้องตรวจสด")
    goal=data.get("producer_goal") or {}
    goal_matches=not cc5 and (not selected or (goal.get("story"),goal.get("part"))==tuple(target or ()))
    gs=goal.get("status") if goal_matches else None
    if gs and gs!="no_goal":
        base["scope"]="Goal "+_text(goal.get("story"),40)+" ท่อน "+_text(goal.get("part"),8)+" · ยังไม่ยืนยันตัวตน Worker"
        gtext=f"Goal {gs} · รอบ {goal.get('rounds',0)}/{goal.get('max_rounds','?')}"
        base["progress"]=(base["progress"]+" · " if base["progress"] else "")+gtext

    lease=goal.get("lease") or {}
    history=goal.get("round_history") or []
    previous=next((r for r in reversed(history) if isinstance(r,dict) and r.get("round")==lease.get("previous_settled_round")),None)
    next_work=goal.get("next_work") or {}
    if gs and gs!="no_goal" and next_work.get("next_action"):
        base["followup"]="ถัดไป: "+_text(next_work.get("next_action"),45)
    trial=data.get("producer_trial") or {}
    tr=trial.get("state") or {}
    trial_fresh=bool(_n(trial.get("observed_at")) and 0<=now-_n(trial["observed_at"])<=20)
    if not cc5 and trial_fresh and tr:
        n=sum(v is True for v in (trial.get("actual_tool_receipts_verified") or {}).values())
        base["followup"]+=((" · " if base["followup"] else "")+
             (f"Trial COMPLETED {n}/2 (ไม่ใช่งานผลิต)" if trial.get("trial_complete") is True else
              f"Trial {tr.get('rounds',0)}/{tr.get('max_rounds',2)} · {n}/2 ผลตรวจ"))
    schedule=data.get("producer_schedule") or {}
    checked=_n(schedule.get("checked_at"))
    if checked and now-checked<=900 and checked<=now+5 and schedule.get("source")=="official Scheduled tool observation":
        base["scheduler"]=str(schedule.get("status","unverified"))
        if base["scheduler"]=="scheduled_snapshot" and _n(schedule.get("next_at"))>now:
            base["followup"]+=(" · " if base["followup"] else "")+"นัดตาม snapshot "+_stamp(schedule["next_at"])
        elif base["scheduler"]=="scheduled_snapshot":
            base["scheduler"]="due_unverified"
        else:base["followup"]+=(" · " if base["followup"] else "")+"ยังไม่พบงานนัดที่ผูก Goal"
    elif checked:
        base["scheduler"]="snapshot_expired"
        base["followup"]+=(" · " if base["followup"] else "")+"ข้อมูลนัดหมายเก่า"

    def linked(row):
        sc=_scope(row);task=sc.get("task_id");prefix=lease.get("task_prefix")
        return bool(gs in ("in_flight","pause_requested") and lease and _matches(row,target,cc5)
                    and sc.get("run_id")==goal.get("run_id") and isinstance(prefix,str) and
                    isinstance(task,str) and (task==prefix or task.startswith(prefix+"-"))
                    and _n(lease.get("claimed_at")) and _n(row.get("at"))>=_n(lease["claimed_at"])
                    and row.get("tool_id")!="producer-goal-control")

    def result(state,detail,row=None,animated=False):
        out={**base,"state":state,"label":TEXT[state],"detail":detail,"animated":animated}
        if row:
            sc=_scope(row)
            match=_matches(row,target,cc5)
            # Public action supplied on the actual call, not a plan, raw log,
            # private reasoning or inferred production step. Scope is redacted
            # by Monitor before reaching the presentation.
            label=sc.get("label")
            out["action_label"]=_text(label,120).strip() if isinstance(label,str) else ""
            if not out["action_label"] and sc.get("workflow")=="cc5" and sc.get("step"):
                out["action_label"]="ขั้น CC5: "+_text(sc["step"],65)
            out["other_scope"]=bool(selected and not match)
            out["reported_status"]=row.get("status")
            out["observed_tool"]=short_tool(row)
            if sc.get("workflow")=="cc5":
                loc="CC5 "+_text(sc.get("story"),32)+" / "+_text(sc.get("actor"),24)
            elif sc.get("story"):
                loc=_text(sc["story"],40)+" ท่อน "+_text(sc.get("part"),8)
                if sc.get("shot"):loc+=" / "+_text(sc["shot"],16)
            else:loc="ไม่ระบุเรื่อง/ท่อน"
            out["scope"]=("ตรงงานที่เลือก · " if match else "งานอื่น/ไม่ยืนยันขอบเขต · " if selected else "")+loc
            out["scope_match"]=match
            out["goal_linked"]=linked(row)
            if not out["goal_linked"] and state in ("working","checking"):
                out["label"]="LOCAL "+TEXT[state]
                out["scope"]+=" · ไม่ยืนยันว่าเป็น Dino"
            out["evidence"]=_text(row.get("job_id") or row.get("call_id") or row.get("id"),100)
            if row.get("cc5_stage_label"):
                out["cc5_stage_label"]=_text(row["cc5_stage_label"],56)
                out["cc5_quality"]=row.get("cc5_quality","")
            out["age"]=max(0,int(now-_n(row.get("at")))) if _n(row.get("at")) else None
            if animated:
                out["tool_short"]=short_tool(row)
                out["activity_kind"]=observed_activity_kind(row)
                out["activity_mode"]=observed_activity_mode(row)
                if row.get("source") in ("angelo_python","angelo_render_receipt") and row.get("angelo_live_verified") is True:
                    out["angelo_operation"]=row.get("operation")
                    out["activity_kind"]=row.get("activity_kind") or "code"
                    out["activity_mode"]=row.get("activity_mode") or "unknown"
                    out["angelo_progress"]=row.get("progress") or {}
        return out

    if not snap or now-snap>FRESH_SECONDS or snap>now+5:
        return result("stale","ยังไม่ได้อ่านข้อมูลใหม่ หรือข้อมูลเก่าเกิน 8 วินาที")
    if data.get("errors"):
        return result("stale","อ่านหลักฐานเครื่องไม่ครบ · ไม่แสดงว่ากำลังทำงาน")
    active=[r for r in rows if r.get("status") in ACTIVE and not _n(r.get("finished_at"))]
    # Prioritize selected scope, but don't conceal observed work elsewhere.
    matching=[r for r in active if _matches(r,target,cc5)]
    pool=matching or active
    def sketch_running(row):
        return (row.get("source")=="story_mcp" and row.get("tool")=="storyboard_sketch_generate"
                and row.get("sketch_process_verified") is True and row.get("status")=="running"
                and bool(row.get("call_id")))
    def angelo_running(row):
        return row.get("source") in ("angelo_python","angelo_render_receipt") and row.get("angelo_live_verified") is True and row.get("status")=="running"
    def ac9_running(row):
        return (row.get("source")=="ac9_cli" and row.get("ac9_verified") is True
                and (row.get("tool_id")=="ac9-cloth" or (row.get("tool_id")=="ac9-partfit-contact" and row.get("operation")=="fit-contact")) and row.get("status")=="running")
    def memory_running(row):
        return (row.get("source")=="memory_cli" and row.get("tool_id")=="studio-shot-memory"
                and row.get("memory_verified") is True and row.get("status")=="running")
    def trellis_running(row):
        return (row.get("source")=="trellis_cli" and row.get("tool_id")=="stablegen-trellis2"
                and row.get("trellis_verified") is True and row.get("status")=="running")
    def priority(row):
        return (bool(trellis_running(row) or memory_running(row) or ac9_running(row) or angelo_running(row) or sketch_running(row) or (row.get("job_state")=="running" and row.get("job_id"))),
                row.get("status")=="approval_required",_time(row))
    if pool:
        row=max(pool,key=priority);age=now-_n(row.get("at"))
        output=row.get("output") or {}
        last_output=_n(output.get("updated_at")) if isinstance(output,dict) else 0.
        recent_output=bool(last_output and 0<=now-last_output<=30)
        name=_name(row);since=_stamp(row.get("at"))
        if row.get("status")=="approval_required":
            return result("waiting",name+" · รออนุมัติ",row)
        if trellis_running(row):
            view=result("working",_text(row.get("trellis_stage"),65) or "TRELLIS.2",row,True)
            v=row.get("trellis_percent")
            view.update(activity_kind="image",trellis_stage=_text(row.get("trellis_stage"),65),
                        trellis_percent=v if type(v) is int and 0<=v<=100 else None)
            return view
        if memory_running(row):
            return result("working","กำลังใช้ Memory",row,True)
        if ac9_running(row):
            view=result("checking" if row.get("activity_mode")=="check" else "working",name, row,True)
            view.update(activity_kind="cloth",activity_mode=row.get("activity_mode"))
            return view
        if age>LONG_SECONDS and not recent_output and not angelo_running(row):
            return result("waiting",name+" · รายงานค้างนาน ยังไม่ยืนยันว่ารันอยู่",row)
        if angelo_running(row):
            return result("checking" if _read(row) or row.get("activity_mode")=="check" else "working",name+" · Angelo worker identity verified",row,True)
        if sketch_running(row):
            return result("checking" if _read(row) else "working",name+" / verified local storyboard CLI process",row,True)
        if row.get("job_state")=="running" and row.get("job_id") and row.get("status")=="running":
            if previous and previous.get("outcome")=="returned" and linked(row) and not _read(row):
                return result("resumed",name+" · รับรอบถัดไปแล้ว มี Job running · ไม่ยืนยันการปลุกตามเวลา",row,True)
            return result("checking" if _read(row) else "working",name+" · Job DB รายงาน running ตั้งแต่ "+since,row,True)
        return result("waiting",name+" · ส่งคำสั่งแล้ว รอผล/ยังไม่พบ Job running",row)
    if gs in GOAL_BLOCKED:
        return result("blocked","Goal ติดเงื่อนไข: "+_text(goal.get("reason") or gs,125))
    if gs in ("pause_requested","paused","cancelled"):
        return result("paused","Goal "+gs+" · ไม่ได้จ่ายงานรอบใหม่")
    if gs in ("render_approval_required","delivery_verify_required"):
        return result("waiting","Goal ถึงขอบเขตตรวจส่งมอบ/อนุมัติ · ยังไม่เรนเดอร์")
    if gs in ("in_flight",):
        return result("waiting","จองรอบงานแล้ว · ยังไม่พบเครื่องมือที่กำลังรัน")
    if gs=="ready":
        if base["scheduler"]=="scheduled_snapshot":
            return result("scheduled","พบเวลานัดจาก snapshot · ยังไม่ยืนยันเจ้าของหรือการกลับมารัน")
        if history:
            return result("ready","รอบก่อนคืนผลแล้ว · รอรับรอบถัดไป")
        return result("ready","มี Goal พร้อมรับ · ยังไม่มีหลักฐานว่า Dot รับงาน")
    if not cc5 and not selected and gs in (None,"no_goal"):
        if trial_fresh and trial.get("trial_complete") is True:
            return result("completed","ผลทดลองสองรอบผ่าน receipt · ไม่ใช่การส่งมอบงานผลิต")
        if trial_fresh and tr.get("status")=="ready" and base["scheduler"]=="scheduled_snapshot":
            return result("scheduled","พบเวลานัดจาก snapshot สำหรับ Goal ทดลอง · ยังไม่ยืนยันการกลับมารัน")
    cc5_verified=next((r for r in (local if selected else rows) if r.get("cc5_quality") in ("passed","failed")
                       and 0<=now-_n(r.get("finished_at"))<=120),None)
    if cc5_verified and (not latest or cc5_verified is latest or _time(cc5_verified)>=_time(latest)):
        return result("completed" if cc5_verified["cc5_quality"]=="passed" else "blocked",
                      cc5_verified["cc5_stage_label"],cc5_verified)
    if latest and latest.get("status") in FAIL:
        return result("blocked",_name(latest)+" · ผลล่าสุด "+_text(latest.get("status"),40),latest)
    if latest and latest.get("status") in ("cancelled","canceled"):
        return result("paused",_name(latest)+" · ยกเลิกแล้ว",latest)
    if (latest and latest.get("status") in ("completed","returned","finished")
            and _n(latest.get("finished_at")) and 0<=now-_time(latest)<=20):
        return result("returned",_name(latest)+" · ได้ผลกลับ ไม่ใช่ QA ผ่าน",latest)
    return result("quiet","ไม่พบเครื่องมือกำลังรัน · ไม่ทราบว่า Dot กำลังคิดหรือไม่")

def work_bubble(view):
    """Only a fresh, scoped, running job may drive the work indicator."""
    if not (view["animated"] and view["scope_match"] and view["evidence"]):
        return ""
    return {"checking":"กำลังตรวจ","working":"กำลังทำงาน","resumed":"กำลังทำงาน"}.get(view["state"],"")


def display_bubble(view):
    """Show observed local activity even with no selected story; never infer Dot identity."""
    scoped=work_bubble(view)
    if scoped:
        return scoped
    state=view["state"]
    if view["animated"] and view["evidence"]:
        return "\u0e01\u0e33\u0e25\u0e31\u0e07\u0e15\u0e23\u0e27\u0e08" if state=="checking" else "\u0e07\u0e32\u0e19\u0e1a\u0e19\u0e40\u0e04\u0e23\u0e37\u0e48\u0e2d\u0e07"
    # The label is not a work-animation signal. Waiting/returned/blocked must
    # stay visually distinct from a verified running job.
    return {
        "waiting":"\u0e23\u0e2d\u0e1c\u0e25",
        "returned":"\u0e44\u0e14\u0e49\u0e1c\u0e25\u0e41\u0e25\u0e49\u0e27",
        "blocked":"\u0e15\u0e34\u0e14\u0e40\u0e07\u0e37\u0e48\u0e2d\u0e19\u0e44\u0e02",
        "paused":"\u0e1e\u0e31\u0e01\u0e07\u0e32\u0e19",
        "ready":"\u0e23\u0e2d\u0e23\u0e31\u0e1a\u0e07\u0e32\u0e19",
        "scheduled":"\u0e23\u0e2d\u0e23\u0e2d\u0e1a",
        "stale":"\u0e02\u0e49\u0e2d\u0e21\u0e39\u0e25\u0e40\u0e01\u0e48\u0e32",
    }.get(state,"")


def recent_receipt(data,now=None):
    """Actual completed calls missed between polls; never synthesize running work."""
    now=time.time() if now is None else now
    snap=_n(data.get("at"))
    if not snap or not -5<=now-snap<=FRESH_SECONDS or data.get("errors"):
        return None
    candidates=[]
    for row in data.get("activity") or []:
        if (not isinstance(row,dict) or row.get("source") not in SOURCE
                or row.get("event")=="workspace_plan" or row.get("tool") in ("diagnostics","workspace_plan")
                or row.get("status") not in ("completed","returned","finished")
                or row.get("job_state")=="running"):
            continue
        stamp=_n(row.get("finished_at"))
        ident=row.get("job_id") or row.get("call_id") or row.get("id")
        if isinstance(ident,str) and ident and stamp and 0<=now-stamp<=FRESH_SECONDS:
            candidates.append((stamp,ident))
    return max(candidates,default=None)


def receipt_feedback(view,until,now):
    """A short receipt notification, separate from confirmed running state."""
    return (now<until and not view["animated"]
            and view["state"] in ("quiet","returned","ready"))


def next_animation_frame(frame,state,animated,next_break):
    """Real activity interrupts the decorative break; captions do not drive typing."""
    idle=state in ("quiet","returned","ready","completed","scheduled","paused")
    if animated and (frame<64 or frame>=96):
        frame=64
    elif frame<64:
        if frame==63:
            frame=next_break if idle else 0
            if idle:next_break=192 if frame==96 else 96
        else:frame+=1
    elif frame<96:
        if animated and frame==88:frame=73
        elif not animated and 70<=frame<89:frame=89
        else:frame=0 if frame==95 else frame+1
    else:
        frame=0 if frame in (191,351) else frame+1
    return frame,next_break



def visible_activity_data(data):
    """Project the job badge without changing diagnostics or history."""
    g=data.get("producer_goal") or {}
    preserve=bool(g.get("lease") or g.get("status") in ("in_flight","pause_requested","reconcile_required","unreadable"))
    def balance_probe(row):
        if not isinstance(row,dict) or row.get("source")!="colab_cli" or row.get("tool")!="colab_l4":
            return False
        params=row.get("parameters")
        return isinstance(params,dict) and params.get("action")=="hourly_balance"
    rows=[row for row in (data.get("activity") or []) if not balance_probe(row)]
    return {**data,"activity":rows,"producer_goal":g if preserve else {"status":"no_goal"},
            "producer_trial":{},"producer_schedule":{}}


def confirmed_working(view):
    """Only fresh observed running jobs drive the visible mascot."""
    return bool(view.get("animated") is True and view.get("evidence")
                and view.get("state") in ("working","checking","resumed"))


ACTIVITY_LABELS={'camera': '\u0e01\u0e25\u0e49\u0e2d\u0e07', 'light': '\u0e41\u0e2a\u0e07', 'audio': '\u0e40\u0e2a\u0e35\u0e22\u0e07', 'face_light': '\u0e2b\u0e19\u0e49\u0e32/\u0e41\u0e2a\u0e07', 'lip': '\u0e25\u0e34\u0e1b\u0e0b\u0e34\u0e07\u0e01\u0e4c', 'motion': '\u0e42\u0e21\u0e0a\u0e31\u0e48\u0e19', 'actor': '\u0e15\u0e31\u0e27\u0e25\u0e30\u0e04\u0e23', 'prop': '\u0e1e\u0e23\u0e47\u0e2d\u0e1e', 'material': '\u0e27\u0e31\u0e2a\u0e14\u0e38', 'timeline': '\u0e44\u0e17\u0e21\u0e4c\u0e44\u0e25\u0e19\u0e4c', 'scene': '\u0e09\u0e32\u0e01', 'export': '\u0e2a\u0e48\u0e07\u0e2d\u0e2d\u0e01', 'preview': '\u0e14\u0e39\u0e20\u0e32\u0e1e', 'save': '\u0e1a\u0e31\u0e19\u0e17\u0e36\u0e01', 'render': '\u0e40\u0e23\u0e19\u0e40\u0e14\u0e2d\u0e23\u0e4c', 'qa': '\u0e15\u0e23\u0e27\u0e08\u0e07\u0e32\u0e19', 'batch': '\u0e0a\u0e38\u0e14\u0e07\u0e32\u0e19', 'cloth': '\u0e0a\u0e38\u0e14', 'mesh': 'Mesh', 'image': '\u0e20\u0e32\u0e1e', 'files': '\u0e44\u0e1f\u0e25\u0e4c', 'browser': 'Web'}

ACTIVITY_LABELS["storyboard"]="\u0e2a\u0e15\u0e2d\u0e23\u0e35\u0e48\u0e1a\u0e2d\u0e23\u0e4c\u0e14"

# Small vector symbols, independent of emoji/font availability. Coordinates
# fit a 16px icon and use the existing white-on-purple caption.
ICON_PATHS={
    "storyboard":((1,2,15,2,15,14,1,14,1,2),(8,2,8,14),(1,8,15,8),(3,6,5,4,6,6),(10,12,12,10,14,12)),
    "camera":((1,4,10,4,10,13,1,13,1,4),(10,7,15,4,15,13,10,10)),
    "light":((5,5,8,3,11,5,11,9,9,11,7,11,5,9,5,5),(6,13,10,13),(7,15,9,15),(8,0,8,1),(0,7,2,7),(14,7,16,7),(2,2,3,3),(13,2,12,3)),
    "audio":((1,6,5,6,9,2,9,14,5,10,1,10,1,6),(11,5,13,8,11,11),(13,2,16,8,13,14)),
    "face_light":((2,2,11,2,14,5,14,12,11,15,2,15,0,12,0,5,2,2),(4,6,4,7),(10,6,10,7),(4,10,7,12,10,10),(15,0,15,2)),
    "lip":((1,8,5,5,8,6,11,5,15,8,11,11,5,11,1,8),(1,8,15,8)),
    "motion":((8,1,10,3,8,5,6,3,8,1),(8,5,6,9,10,11,13,15),(6,9,3,14),(7,7,2,6),(7,7,12,8,15,5)),
    "actor":((8,1,11,4,8,7,5,4,8,1),(3,15,3,11,5,9,11,9,13,11,13,15,3,15)),
    "prop":((8,1,15,5,15,12,8,16,1,12,1,5,8,1),(1,5,8,9,15,5),(8,9,8,16)),
    "material":((1,5,8,1,15,5,8,9,1,5),(1,9,8,13,15,9),(1,12,8,16,15,12)),
    "timeline":((1,3,15,3,15,14,1,14,1,3),(1,7,15,7),(5,7,5,14),(11,7,11,14),(8,0,8,5)),
    "scene":((1,15,1,1,15,1,15,15,1,15),(2,12,6,7,9,10,12,5,15,9)),
    "export":((8,11,8,1,4,5),(8,1,12,5),(2,9,2,15,14,15,14,9)),
    "preview":((0,8,4,3,12,3,16,8,12,13,4,13,0,8),(8,5,11,8,8,11,5,8,8,5)),
    "save":((1,1,13,1,15,3,15,15,1,15,1,1),(4,1,4,6,11,6,11,1),(4,15,4,9,12,9,12,15)),
    "render":((1,2,15,2,15,14,1,14,1,2),(4,2,4,14),(12,2,12,14),(6,5,10,8,6,11,6,5),(1,6,4,6),(1,10,4,10),(12,6,15,6),(12,10,15,10)),
    "qa":((7,1,12,4,12,9,8,13,3,12,1,7,3,3,7,1),(11,11,15,15),(4,7,6,9,9,5)),
    "batch":((2,1,14,1,14,5,2,5,2,1),(2,7,14,7,14,11,2,11,2,7),(2,13,14,13,14,16,2,16,2,13)),
    "cloth":((5,1,1,3,0,8,4,9,4,15,12,15,12,9,16,8,15,3,11,1,8,4,5,1),),
    "mesh":((1,2,15,2,15,14,1,14,1,2,15,14),(15,2,1,14),(8,2,8,14),(1,8,15,8)),
    "image":((1,1,15,1,15,15,1,15,1,1),(1,12,6,7,9,10,12,5,15,8),(4,4,5,4,5,5,4,5,4,4)),
    "files":((1,3,6,3,8,5,15,5,15,14,1,14,1,3),),
    "browser":((1,2,15,2,15,14,1,14,1,2),(1,6,15,6),(3,4,4,4)),
    "code":((1,2,15,2,15,14,1,14,1,2),(4,5,7,8,4,11),(9,11,12,11)),
}

def draw_activity_icon(canvas,kind,x,y):
    for path in ICON_PATHS.get(kind,ICON_PATHS["code"]):
        coords=[(x if i%2==0 else y)+v for i,v in enumerate(path)]
        canvas.create_line(*coords,fill="white",width=1.4,capstyle="round",joinstyle="round",tags="activity_icon")


ACTIVITY_ACTIONS={"camera":"\u0e08\u0e31\u0e14\u0e01\u0e25\u0e49\u0e2d\u0e07","light":"\u0e08\u0e31\u0e14\u0e41\u0e2a\u0e07","audio":"\u0e08\u0e31\u0e14\u0e40\u0e2a\u0e35\u0e22\u0e07","face_light":"\u0e1b\u0e23\u0e31\u0e1a\u0e2b\u0e19\u0e49\u0e32/\u0e41\u0e2a\u0e07","lip":"\u0e17\u0e33\u0e25\u0e34\u0e1b\u0e0b\u0e34\u0e07\u0e01\u0e4c","motion":"\u0e17\u0e33\u0e42\u0e21\u0e0a\u0e31\u0e48\u0e19","actor":"\u0e08\u0e31\u0e14\u0e15\u0e31\u0e27\u0e25\u0e30\u0e04\u0e23","prop":"\u0e08\u0e31\u0e14\u0e1e\u0e23\u0e47\u0e2d\u0e1e","material":"\u0e1b\u0e23\u0e31\u0e1a\u0e27\u0e31\u0e2a\u0e14\u0e38","timeline":"\u0e08\u0e31\u0e14\u0e44\u0e17\u0e21\u0e4c\u0e44\u0e25\u0e19\u0e4c","scene":"\u0e08\u0e31\u0e14\u0e09\u0e32\u0e01","export":"\u0e2a\u0e48\u0e07\u0e2d\u0e2d\u0e01","preview":"\u0e08\u0e31\u0e1a\u0e20\u0e32\u0e1e","save":"\u0e1a\u0e31\u0e19\u0e17\u0e36\u0e01","render":"\u0e40\u0e23\u0e19\u0e40\u0e14\u0e2d\u0e23\u0e4c","batch":"\u0e23\u0e31\u0e19\u0e0a\u0e38\u0e14\u0e07\u0e32\u0e19"}
ACTIVITY_ACTIONS["motion"]="\u0e17\u0e33\u0e42\u0e21\u0e0a\u0e31\u0e48\u0e19"
ACTIVITY_ACTIONS["storyboard"]="\u0e17\u0e33"+ACTIVITY_LABELS["storyboard"]
RUNNING_PREFIX="\u0e01\u0e33\u0e25\u0e31\u0e07"
CHECK_PREFIX="\u0e01\u0e33\u0e25\u0e31\u0e07\u0e15\u0e23\u0e27\u0e08"
def supervisor_caption(data,now=None):
    """Fresh aggregate browser observer status, not a production QA claim."""
    now=time.time() if now is None else now
    rows=[r for r in data.get("supervisor_presence",[]) if isinstance(r,dict) and type(r.get("at")) in (int,float) and 0<=now-r["at"]<=95]
    active=[r for r in rows if r.get("active") is True]
    phases={r.get("phase") for r in active}
    for phase,label in (("thinking","AI: กำลังวิเคราะห์"),("gpt_busy","GPT: กำลังทำงาน"),("advice","AI: พร้อมติดตาม"),("draft","AI: รอข้อความร่าง"),("unconfirmed","AI: รอยืนยัน"),("blocked","AI: ต้องตรวจสอบ"),("waiting","AI: กำลังรอ"),("watching","AI: กำลังเฝ้าดู")):
        if phase in phases:return label+(" ("+str(len(active))+")" if len(active)>1 else "")
    if not active and any(r.get("phase") in ("blocked","unconfirmed") and now-r["at"]<=30 for r in rows):return "AI: ต้องตรวจสอบ"
    return ""

def mascot_caption(view,idle_seconds=None):
    """Idle caption is periodic and never substitutes for an unknown/waiting state."""
    if confirmed_working(view):
        op=view.get("angelo_operation")
        if op:
            label={"kimodo_generate":"Angelo: Kimodo","rig_prepare":"Angelo: Rig","retarget_export":"Angelo: Retarget","iclone_motion":"Angelo: iClone","fbx_verify":"Angelo: FBX QA","prepare":"Angelo: เตรียมเรนเดอร์","render_frames":"Angelo: Render","encode_video":"Angelo: Encode"}.get(op,"Angelo")
            live=view.get("angelo_progress") or {};percent=live.get("percent")
            if type(live.get("step")) is int and type(live.get("steps")) is int:
                label=f"ขั้น {live['step']}/{live['steps']}"+(" · "+_text(live.get("name"),24) if live.get("name") else "")
            if type(percent) is int and 0<=percent<=100:label+=f" {percent}%"
            return label
        name=view.get("tool_short") or ""
        kind=view.get("activity_kind")
        noun=ACTIVITY_LABELS.get(kind,"")
        mode=view.get("activity_mode")
        if name=="Memory":return "กำลังใช้ Memory"
        if name=="TRELLIS.2":
            pct=view.get("trellis_percent")
            return f"TRELLIS.2 · {pct}%" if type(pct) is int else "กำลังใช้ TRELLIS.2"
        if kind=="storyboard":
            # The dedicated icon already identifies Board; prioritize the full Thai phrase.
            if mode=="check" or view.get("state")=="checking":return CHECK_PREFIX+noun
            if mode=="edit":return RUNNING_PREFIX+ACTIVITY_ACTIONS[kind]
            return noun+" / Board"
        if mode=="check" or view.get("state")=="checking":
            label=CHECK_PREFIX+(noun if kind not in ("qa","code") else "")
        elif mode=="edit" and kind in ACTIVITY_ACTIONS:
            label=RUNNING_PREFIX+ACTIVITY_ACTIONS[kind]
        elif noun:
            label=RUNNING_PREFIX+"\u0e17\u0e33\u0e07\u0e32\u0e19 "+noun
        else:label=RUNNING_PREFIX+"\u0e17\u0e33\u0e07\u0e32\u0e19"
        return label+(" \u00b7 "+name if name else "")
    if view.get("state") in ("quiet","returned") and idle_seconds is not None and idle_seconds>=0 and idle_seconds%40<1.5:
        return "\u0e27\u0e48\u0e32\u0e07"
    return ""


def mascot_status_card(view,data=None,idle_seconds=None):
    """Visible title, public action, icon, color; never creates a running state."""
    state=view.get("state","stale")
    action=view.get("action_label","")
    tool=view.get("observed_tool","")
    other=view.get("other_scope",False)
    color=PALETTE.get(state,PALETTE["quiet"])
    stage=view.get("cc5_stage_label")
    if stage:
        quality=view.get("cc5_quality")
        if quality in ("passed","failed"):
            return ("ผ่าน" if quality=="passed" else "ยังไม่ผ่าน"),stage,"qa",color
        if confirmed_working(view):
            return ("กำลังตรวจ" if state=="checking" else "กำลังทำงาน"),stage,"cloth",color
        if state=="returned":
            return "เสร็จขั้นนี้ · รอตรวจ",stage,"cloth",color
    if confirmed_working(view):
        kind=view.get("activity_kind") or "code"
        title=("กำลังตรวจ" if state=="checking" else "กำลังทำงาน")
        if other:title="งานอื่น · "+("ตรวจ" if state=="checking" else "กำลังรัน")
        if tool=="TRELLIS.2":
            pct=view.get("trellis_percent")
            title=f"TRELLIS.2 · {pct}%" if type(pct) is int else "กำลังใช้ TRELLIS.2"
            return title,view.get("trellis_stage",""),"image",color
        if tool=="Memory":title="กำลังใช้ Memory"
        elif tool=="PartFit":title="PartFit · ฟิตจุดชน"
        elif tool:title+=" · "+tool
        detail=action or mascot_caption(view)
        return title,("" if detail==title else detail),kind,color
    if state=="waiting":
        title="รออนุมัติ" if view.get("reported_status")=="approval_required" else "รอผล / ยังไม่ยืนยันว่ารัน"
    elif state=="returned":title="ได้ผลแล้ว · ยังไม่ QA"
    elif state=="blocked":title="ติดปัญหา"
    elif state=="stale":title="ข้อมูลไม่อัปเดต"
    elif state=="paused":title="พัก / หยุดงาน"
    elif state=="ready":title="รอรับงาน"
    elif state=="scheduled":title="รอรอบงาน"
    elif state=="completed":title="ได้รับผล"
    else:
        # Keep the existing idle styling stable. Browser presence is not a job.
        return ("ว่าง" if idle_seconds is None or 0<=idle_seconds and idle_seconds%40<1.5 else ""),"","","#593780"
    if other:title="งานอื่น · "+title
    if tool=="AC9":title+=" · AC9"
    if tool=="Memory" and state=="returned":title="ใช้ Memory แล้ว"
    if tool=="TRELLIS.2" and state=="returned":title="TRELLIS.2 · ได้ GLB แล้ว"
    if not action and tool:action=tool
    return title,action,"",color


def busiest_gpu(rows):
    """Sum per-process percentages on each adapter/engine, then take the busiest."""
    totals={}
    for name,value in rows:
        match=re.search(r"(luid_.*?_phys_\d+_eng_\d+)(?:_|$)",name,re.I)
        if match and math.isfinite(value) and value>=0:
            key=match[1].lower()
            totals[key]=totals.get(key,0)+value
    return min(100,round(max(totals.values()))) if totals else None


def cpu_counter_paths(build,revision=0):
    """Prefer the Task Manager metric for this Windows generation (KB5053656)."""
    utility=r"\Processor Information(_Total)\% Processor Utility"
    elapsed=r"\Processor Information(_Total)\% Processor Time"
    modern=(build,revision)>=(26100,3624)
    preferred=(elapsed,utility) if modern else (utility,elapsed)
    return preferred+(r"\Processor(_Total)\% Processor Time",)


class HostUsage:
    """One Windows PDH query, sampled off Tk. No process launch or network."""
    def __init__(self):
        import threading
        self.stop=threading.Event()
        self.latest=(0,None,None)
        self.active=threading.Event()
        self.thread=None

    def read(self,now):
        if not self.active.is_set():
            self.latest=(0,None,None)
            self.active.set()
        if self.thread is None:
            import threading
            self.thread=threading.Thread(target=self._sample,name="studio-host-usage",daemon=True)
            self.thread.start()
        at,cpu,gpu=self.latest
        return (cpu,gpu) if now-at<2.5 else (None,None)

    def idle(self):
        self.active.clear()

    def close(self):
        self.stop.set()
        self.active.set()  # wake a parked worker so it can release the query

    def _sample(self):
        import ctypes as c
        from sys import platform
        if platform!="win32":return
        import sys,winreg
        build=sys.getwindowsversion().build
        revision=0
        if build==26100:
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
                    revision=winreg.QueryValueEx(key,"UBR")[0]
            except OSError:pass
        class Value(c.Structure):
            _fields_=[("status",c.c_uint32),("value",c.c_double)]
        class Item(c.Structure):
            _fields_=[("name",c.c_wchar_p),("data",Value)]
        dword=c.c_uint32
        ref=c.byref
        pdh=c.WinDLL("pdh")
        def gpu_load(counter):
            size,count=dword(),dword()
            get=pdh.PdhGetFormattedCounterArrayW
            for _ in range(3):
                buf=c.create_string_buffer(size.value) if size.value else None
                rc=get(counter,0x200,ref(size),ref(count),buf)
                if rc==0 and buf is not None:
                    if count.value*c.sizeof(Item)>len(buf):return None
                    items=c.cast(buf,c.POINTER(Item))
                    return busiest_gpu((items[i].name or "",items[i].data.value)
                                       for i in range(count.value) if items[i].data.status in (0,1))
                if rc & 0xffffffff != 0x800007d2 or size.value>16*1024*1024:return None
            return None
        while not self.stop.is_set():
            self.active.wait()
            if self.stop.is_set():return
            query=c.c_void_p()
            if pdh.PdhOpenQueryW(None,0,ref(query)):
                self.stop.wait(30)
                continue
            try:
                def add(path):
                    handle=c.c_void_p()
                    if not pdh.PdhAddEnglishCounterW(query,path,0,ref(handle)):return handle
                cpu=None
                for path in cpu_counter_paths(build,revision):
                    cpu=add(path)
                    if cpu:break
                gpu=add(r"\GPU Engine(*)\Utilization Percentage")
                if not cpu and not gpu:
                    self.stop.wait(30)
                    continue
                pdh.PdhCollectQueryData(query)
                for _ in range(300):
                    if self.stop.wait(1):return
                    if not self.active.is_set():
                        # Keep the handles warm, but do no sampling during idle.
                        self.active.wait()
                        if self.stop.is_set():return
                        pdh.PdhCollectQueryData(query)
                        continue
                    if pdh.PdhCollectQueryData(query):break
                    load=None
                    v=Value()
                    if cpu and not pdh.PdhGetFormattedCounterValue(cpu,0x200,None,ref(v)):
                        if v.status in (0,1) and math.isfinite(v.value) and v.value>=0:
                            load=min(100,round(v.value))
                    self.latest=(time.monotonic(),load,gpu_load(gpu) if gpu else None)
            finally:
                pdh.PdhCloseQuery(query)


def usage_pixels(cpu,gpu):
    """Two rows of pixel lettering inside the original 22 by 14 pixel monitor."""
    from PIL import Image,ImageDraw
    glyphs={
        "C":(14,17,16,16,16,17,14),"P":(30,17,17,30,16,16,16),
        "U":(17,17,17,17,17,17,14),"G":(14,17,16,23,17,17,14),
        "0":(14,17,19,21,25,17,14),"1":(4,12,4,4,4,4,14),
        "2":(14,17,1,2,4,8,31),"3":(30,1,1,14,1,1,30),
        "4":(2,6,10,18,31,2,2),"5":(31,16,16,30,1,1,30),
        "6":(6,8,16,30,17,17,14),"7":(31,1,2,4,8,8,8),
        "8":(14,17,17,14,17,17,14),"9":(14,17,17,15,1,2,12),
        "%":(25,25,2,4,8,19,19),"-":(0,0,0,14,0,0,0)}
    img=Image.new("RGB",(44,28),(48,37,76))
    d=ImageDraw.Draw(img)
    for label,value,y,color in (("CPU",cpu,3,"#80f6d7"),("GPU",gpu,17,"#ffabc2")):
        number="--" if value is None else str(value)
        for word,left,ink in ((label,1,color),(number+"%",44-6*(len(number)+1),"#fff5df")):
            for i,ch in enumerate(word):
                for j,row in enumerate(glyphs[ch]):
                    for k in range(5):
                        if row&(16>>k):d.point((left+i*6+k,y+j),fill=ink)
    return img


class FacePlayer:
    """Play Luna's timed expressions on the seated sprite, without a model call per frame."""
    durations={"blink":150,"wink":600,"curious":1500,"focus":2100,"happy":1300,"rest":900}

    def __init__(self):
        self.beats=()
        self.started=0.
        self.clicked_until=0.
        self.until=0.

    def start(self,beats,seconds=60):
        self.beats=tuple(beats)
        self.started=time.monotonic()
        self.until=self.started+seconds
        self.clicked_until=0.

    def sample(self,now):
        if now<self.clicked_until:return "wink"
        if now>=self.until:return None
        ms=(now-self.started)*1000
        for at,face in reversed(self.beats):
            if ms>=at:
                return face if ms-at<self.durations[face] else None
        return None


def eye_patch(face):
    """16x5 original-scale pixels between helmet and cheeks."""
    from PIL import Image,ImageDraw
    patch=Image.new("RGB",(16,5),(255,242,217))
    pen=ImageDraw.Draw(patch)
    ink=(48,37,76)
    for x in (1,11):
        if face=="happy" or (face=="wink" and x==1):
            pen.line([(x,3),(x+1,2),(x+2,2),(x+3,3)],fill=ink,width=1)
            pen.line((x+1,1,x+2,1),fill=ink)
        elif face in ("blink","rest"):
            y=3 if face=="blink" else 2
            pen.line((x,y,x+3,y),fill=ink)
            if face=="rest":pen.line((x+1,3,x+2,3),fill=ink)
        else:
            x+={"focus":1,"curious":-1}.get(face,0)
            pen.rectangle((x,1,x+3,3),fill=ink)
            pen.rectangle((x+1,0,x+2,4),fill=ink)
            pen.point((x+1,1),fill="white")
    return patch


def eye_positions(atlas,width):
    # Follow the original one-pixel breathing offsets in both atlases.
    for n in range(96):
        x=n%16*width+width-63
        y=n//16*76
        yield next((j-5 for j in (37,38,39)
                    if atlas.getpixel((x,y+j))[:3]==(255,132,149)
                    and atlas.getpixel((x+17,y+j))[:3]==(255,132,149)),None)


class PresencePanel(ttk.Frame):
    """Byte pixel mascot; redraw only small Canvas, no network or tool calls."""
    def __init__(self,master,*,compact=True,background="white",usage=None):
        super().__init__(master,padding=(5,3))
        self.compact=compact;self.snapshot={};self.target=None;self.cc5=None
        self._phase=0;self.view=presence({})
        self.configure(padding=0)
        self._hosts=();self._floating=None
        self._wake_callback=None;self._invent_callback=None
        self._click_job=None;self._click_at=None
        self._companion_text="";self._companion_until=0.0
        self._background=background
        self._motion_player=MotionPlayer()
        self._width=104 if compact else 180
        self.canvas=tk.Canvas(self,width=self._width*2,height=MASCOT_H,bg=background,highlightthickness=0,borderwidth=0)
        self.canvas.pack(fill="both",expand=True)
        from PIL import Image,ImageTk
        self._usage=usage or HostUsage()
        self._owns_usage=usage is None
        self._usage_values=None
        self._screen_visible=False
        self._faces=FacePlayer()
        self._eyes={face:ImageTk.PhotoImage(eye_patch(face),master=self.canvas)
                    for face in FacePlayer.durations}
        self._eye_y={}
        self._sheets={}
        for width,name in ((180,"byte_steps.png"),(104,"byte_compact.png")):
            with Image.open(Path(__file__).with_name(name)) as atlas:
                if width==104:
                    atlas=atlas.convert("RGBA")
                    stepped_wall(atlas)
                backdrop=Image.new("RGB",atlas.size,background)
                backdrop.paste(atlas,mask=atlas.getchannel("A"))
                self._eye_y[width]=tuple(eye_positions(backdrop,width))
                self._sheets[width]=ImageTk.PhotoImage(backdrop,master=self.canvas)
        self._sprite=tk.PhotoImage(master=self.canvas,width=self._width*2,height=SPRITE_H)
        self._scale=2
        self.canvas.create_image(0,BADGE_H,anchor="nw",image=self._sprite,tags="mascot_sprite")
        self._screen=self.canvas.create_image(0,0,anchor="nw",state="hidden")
        self._garland=self.canvas.create_image(0,BADGE_H,anchor="nw")
        self._room_key=None
        self._room_check=0.
        color="#593780"
        self._pointer=self.canvas.create_polygon(86,51,100,51,93,59,fill=color,tags="bubble",state="hidden")
        self._pill=self.canvas.create_polygon(30,3,150,3,150,27,30,27,fill=color,outline="",smooth=True,splinesteps=12,tags="bubble",state="hidden")
        self._caption=self.canvas.create_text(98,15,font=("Tahoma",-12,"bold"),fill="white",
                                              tags="bubble",state="hidden")
        self._action_caption=self.canvas.create_text(94,22,anchor="n",width=166,justify="center",
                font=("Tahoma",-12),fill="white",tags="bubble",state="hidden")
        self._bubble="";self._activity_icon="";self._action="";self._bubble_color=color
        self._idle_since=None;self._was_working=False
        self._next_break=96
        self._job=None;self._tick()

    def attach(self,*hosts):
        # Reserve the same right gutter in every text tab. Its requested size
        # must not propagate into the notebook or change the window geometry.
        self._hosts=hosts
        self._width=104
        self._sprite.configure(width=208,height=SPRITE_H)
        self.canvas.configure(width=208,height=MASCOT_H)
        self._pages={str(host.master.master):host for host in hosts}
        for host in hosts:
            host.tag_configure("byte_gutter",rmargin=236)
            host.tag_add("byte_gutter","1.0","end")
        self.master.bind("<<NotebookTabChanged>>",self._fit_room,add="+")
        self.master.bind("<Configure>",self._fit_room,add="+")
        self.canvas.bind("<MouseWheel>",self._scroll)
        self.canvas.bind("<ButtonRelease-1>",self._click_character)
        self._fit_room()

    def set_wake_callback(self,callback,invent=None):
        self._wake_callback=callback;self._invent_callback=invent
        if self._floating is not None:self._floating.panel.set_wake_callback(callback,invent)

    def _cancel_click(self):
        if self._click_job is not None:
            try:self.after_cancel(self._click_job)
            except tk.TclError:pass
        self._click_job=None;self._click_at=None

    def _single_click(self):
        self._click_job=None;self._click_at=None
        if self._wake_callback is not None:self._wake_callback()

    def _click_character(self,event):
        if event.y<BADGE_H or self._wake_callback is None:return
        self._faces.clicked_until=time.monotonic()+.42
        if self._invent_callback is None:
            self._wake_callback();return
        now=time.monotonic()
        # Delay single-click dispatch just long enough to distinguish a real
        # double-click. Two clicks never consume two model requests.
        if self._click_job is not None and now-self._click_at<=.45:
            self._cancel_click();self._invent_callback();return
        self._cancel_click()
        self._click_at=now;self._click_job=self.after(450,self._single_click)

    def show_companion_caption(self,text,seconds=18):
        self._companion_text=str(text or "").replace("\n"," ").replace("\r"," ")[:40]
        self._companion_until=time.monotonic()+max(0,min(40,seconds))
        if self._floating is not None:
            self._floating.panel.show_companion_caption(self._companion_text,seconds)

    def play_faces(self,beats,seconds):
        self._faces.start(beats,seconds)

    def play_companion_motion(self,plan):
        # Both presentations share one player; switching windows never replays.
        accepted=self._motion_player.request(plan,time.monotonic())
        if accepted:self.show_companion_caption("",0)
        return accepted

    def _scroll(self,event):
        host=self._pages.get(self.master.select())
        if host is not None:
            host.event_generate("<MouseWheel>",delta=event.delta)

    def _fit_room(self,event=None):
        if not self._hosts:return
        if self._floating is not None:
            self.place_forget();return
        host=self._pages.get(self.master.select())
        if host is None or self.master.winfo_height()<MASCOT_H+18 or self.master.winfo_width()<365:
            self.place_forget()
            return
        # Anchor to the shared notebook, independent of each tab's banners.
        self.place(relx=1,rely=1,x=-40,y=-12,anchor="se",width=208,height=MASCOT_H)
        self.lift()

    def update_snapshot(self,data,target=None,cc5=None):
        self.snapshot=data;self.target=target;self.cc5=cc5
        if self._floating is not None:self._floating.panel.update_snapshot(data,target,cc5)

    def set_floating(self,enabled,on_close=None):
        """Move the visual indicator to a separate topmost window, same snapshot."""
        if enabled and self._floating is None:
            self._floating=FloatingMascot(self.winfo_toplevel(),self.snapshot,self._usage,
                on_close=lambda:self._close_floating(on_close))
            self._cancel_click()
            self._floating.panel.update_snapshot(self.snapshot,self.target,self.cc5)
            self._floating.panel.set_wake_callback(self._wake_callback,self._invent_callback)
            self._floating.panel._motion_player=self._motion_player
            self._floating.panel._faces=self._faces
            remaining=max(0,self._companion_until-time.monotonic())
            if remaining:self._floating.panel.show_companion_caption(self._companion_text,remaining)
            for host in self._hosts:host.tag_configure("byte_gutter",rmargin=0)
            self.place_forget()
        elif not enabled and self._floating is not None:
            self._close_floating(None)

    def _close_floating(self,on_close):
        floating=self._floating;self._floating=None
        if floating is not None:floating.destroy()
        for host in self._hosts:host.tag_configure("byte_gutter",rmargin=236)
        self._fit_room()
        if on_close:on_close()

    def _tick(self):
        if self._floating is not None:
            self._job=self.after(60,self._tick);return
        self.view=presence(visible_activity_data(self.snapshot),
                target=self.target,cc5=self.cc5 if self.cc5 and all(self.cc5) else None)
        working=confirmed_working(self.view)
        now=time.monotonic()
        idle=not working and self.view.get("state")=="quiet"
        if idle:
            if self._idle_since is None:self._idle_since=now
        else:self._idle_since=None
        caption,action,icon,color=mascot_status_card(self.view,self.snapshot,
                now-self._idle_since if self._idle_since is not None else None)
        if self._was_working and not working:self._phase=0
        self._was_working=working
        # Decorative speech cannot cover actual work, receipt, wait, failure,
        # stale data, or a public browser-presence signal.
        decorative=idle and not supervisor_caption(self.snapshot)
        if decorative and self._companion_text and now<self._companion_until:
            caption=self._companion_text;action="";icon="";color="#593780"
        if (caption,action,icon,color)!=(self._bubble,self._action,self._activity_icon,self._bubble_color):
            self._bubble,self._action,self._activity_icon,self._bubble_color=caption,action,icon,color
            self._layout_caption(caption,icon,action,color)
        # The observed work frames always win over a decorative gesture.
        self._draw("working" if working else "quiet" if decorative else "waiting",working)
        self._job=self.after(60,self._tick)

    def _layout_caption(self,caption,icon,action="",color="#593780"):
        import unicodedata
        self.canvas.delete("activity_icon")
        self.canvas.itemconfigure("bubble",state="normal" if caption else "hidden")
        if not caption:return
        # Preserve the original Dino bubble paint; status supplies text only.
        self.canvas.itemconfigure(self._pill,fill="#593780")
        self.canvas.itemconfigure(self._pointer,fill="#593780")
        center=94
        extra=19 if icon else 0
        head_y=12 if action else BADGE_H-18
        self.canvas.coords(self._caption,center+extra/2,head_y)
        self.canvas.coords(self._action_caption,center,22)
        def fit(item,value,maxwidth,maxheight,sizes):
            def measure(text,size):
                self.canvas.itemconfigure(item,text=text,font=("Tahoma",-size,"bold" if item==self._caption else "normal"))
                box=self.canvas.bbox(item)
                return ((box[2]-box[0],box[3]-box[1]) if box else (0,0))
            for size in sizes:
                w,h=measure(value,size)
                if w<=maxwidth and h<=maxheight:return w,h
            shown=value
            while shown:
                shown=shown[:-1]
                while shown and unicodedata.combining(shown[-1]):shown=shown[:-1]
                w,h=measure(shown.rstrip()+"…",sizes[-1])
                if w<=maxwidth and h<=maxheight:return w,h
            return measure("",sizes[-1])
        w,_=fit(self._caption,caption,174-extra,20,(12,11,10))
        self.canvas.itemconfigure(self._action_caption,state="normal" if action else "hidden")
        if action:
            fit(self._action_caption,action,174,32,(12,11,10))
        else:self.canvas.itemconfigure(self._action_caption,text="")
        half=90 if action else min(90,max(22,(w+extra)/2+10))
        x0,x1=center-half,center+half
        y0,y1=(2,55) if action else (BADGE_H-31,BADGE_H-5)
        r=12
        self.canvas.coords(self._pill,x0+r,y0,x0+r,y0,x1-r,y0,x1-r,y0,x1,y0,x1,y0+r,x1,y0+r,x1,y1,x1-r,y1,x1-r,y1,x0+r,y1,x0+r,y1,x0,y1,x0,y1-r,x0,y1-r,x0,y0)
        self.canvas.coords(self._pointer,center-7,y1-2,center+7,y1-2,center,BADGE_H)
        if icon:draw_activity_icon(self.canvas,icon,center-(w+extra)/2,head_y-8)

    def _draw(self,state,animated):
        now=time.monotonic()
        if self._room_key is None or now>=self._room_check or self._room_key[0]!=self._width:
            from PIL import Image,ImageTk
            key=(self._width,room_festival())
            if key!=self._room_key:
                art=room_garland(key[1],self._width)
                self._decor=ImageTk.PhotoImage(art.resize((self._width*2,36),Image.Resampling.NEAREST),master=self.canvas)
                self.canvas.itemconfigure(self._garland,image=self._decor)
                self._room_key=key
            self._room_check=now+60
        face=self._faces.sample(now)
        if animated:
            self._motion_player.clear()
            frame=None
        elif state=="quiet":
            frame=self._motion_player.frame(now,working=False)
        else:
            frame=None
            if self._phase>=96:self._phase=0
        if frame is None:
            # Finish any break already in progress. While Luna directs the
            # character, only her selected clips can start a new break.
            directed=now<self._faces.until or face
            frame,self._next_break=next_animation_frame(self._phase,"listening" if directed else state,animated,self._next_break)
            self._phase=frame
        else:
            self._phase=0  # Resume existing idle sequence after the gesture.
        show_usage=animated and self.winfo_ismapped()
        if show_usage!=self._screen_visible:
            self.canvas.itemconfigure(self._screen,state="normal" if show_usage else "hidden")
            self._screen_visible=show_usage
        if not show_usage and self._usage.active.is_set():self._usage.idle()
        if show_usage:
            values=self._usage.read(now)
            if values!=self._usage_values:
                from PIL import ImageTk
                self._screen_image=ImageTk.PhotoImage(usage_pixels(*values),master=self.canvas)
                self.canvas.itemconfigure(self._screen,image=self._screen_image)
                self._usage_values=values
            offset=(self._width-104)//2 if isinstance(frame,dict) else self._width-104
            self.canvas.coords(self._screen,2*(77+offset),BADGE_H+50)
        if isinstance(frame,dict):
            from PIL import Image,ImageTk
            rgb=render_pose(frame,self._width,self._background).resize((self._width*2,SPRITE_H),Image.Resampling.NEAREST)
            # Keep the original PhotoImage object used by the canvas and
            # copy the newly rendered procedural pixels into it.
            temp=ImageTk.PhotoImage(rgb,master=self.canvas)
            self._sprite.tk.call(str(self._sprite),"copy",str(temp),"-compositingrule","set")
            return
        x,y=frame%16*self._width,frame//16*76
        self._sprite.tk.call(str(self._sprite),"copy",str(self._sheets[self._width]),
                             "-from",x,y,x+self._width,y+76,"-zoom",self._scale,self._scale,"-compositingrule","set")

        if face and frame<96:
            top=self._eye_y[self._width][frame]
            if top is not None:
                self._sprite.tk.call(str(self._sprite),"copy",str(self._eyes[face]),
                    "-to",(self._width-62)*self._scale,top*self._scale,
                    "-zoom",self._scale,self._scale,"-compositingrule","set")

    def destroy(self):
        if self._owns_usage:self._usage.close()
        self._cancel_click()
        if self._floating is not None:
            floating=self._floating;self._floating=None;floating.destroy()
        if self._job:
            try:self.after_cancel(self._job)
            except tk.TclError:pass
            self._job=None
        super().destroy()


class FloatingMascot:
    """Opt-in, independent non-transient topmost mini window, no new Monitor."""
    def __init__(self,master,snapshot,usage,on_close):
        self.win=tk.Toplevel(master);self.win.withdraw()
        self.win.title("Dino");self.win.overrideredirect(True)
        self.win.attributes("-topmost",True)
        self.win.resizable(False,False)
        background="white"
        if self.win.tk.call("tk","windowingsystem")=="win32":
            self.win.attributes("-transparentcolor",FLOATING_KEY)
            background=FLOATING_KEY
        self.win.configure(bg=background)
        w,h=208,MASCOT_H
        self.win.geometry(f"{w}x{h}+{max(0,self.win.winfo_screenwidth()-w-18)}+{max(0,self.win.winfo_screenheight()-h-60)}")
        self.panel=PresencePanel(self.win,compact=True,background=background,usage=usage);self.panel.pack()
        self.panel.update_snapshot(snapshot)
        self._on_close=on_close;self._drag=None;self._press_point=None;self._moved=False;self._closed=False
        canvas=self.panel.canvas
        self._close_item=canvas.create_text(202,2,anchor="ne",text="\u00d7",fill="#677382",font=("Tahoma",-13,"bold"))
        canvas.bind("<ButtonPress-1>",self._press)
        canvas.bind("<B1-Motion>",self._move)
        canvas.bind("<ButtonRelease-1>",self._release)
        canvas.bind("<Button-3>",lambda e:self._on_close())
        self.win.protocol("WM_DELETE_WINDOW",on_close)
        self.win.deiconify()

    def _press(self,event):
        if event.x>=188 and event.y<17:
            self._on_close();return "break"
        self._drag=(event.x_root-self.win.winfo_x(),event.y_root-self.win.winfo_y())
        self._press_point=(event.x_root,event.y_root)
        self._moved=False

    def _release(self,event):
        click=self._drag is not None and not self._moved and self._press_point is not None
        if click:
            x,y=self._press_point
            click=abs(event.x_root-x)<=5 and abs(event.y_root-y)<=5
        self._drag=None;self._press_point=None
        if click:self.panel._click_character(event)

    def _move(self,event):
        if self._drag is None:return
        if self._press_point:
            x,y=self._press_point
            if abs(event.x_root-x)>5 or abs(event.y_root-y)>5:self._moved=True
        if not self._moved:return
        x=max(0,min(self.win.winfo_screenwidth()-208,event.x_root-self._drag[0]))
        y=max(0,min(self.win.winfo_screenheight()-MASCOT_H,event.y_root-self._drag[1]))
        self.win.geometry(f"+{x}+{y}")

    def destroy(self):
        if self._closed:return
        self._closed=True;self.panel.destroy();self.win.destroy()


def preview(monitor,target=None,*,smoke=False):
    """Same read-only monitor, standalone optional live view; never dispatches."""
    win=tk.Tk();win.title("Dino Live - Studio Hub")
    win.configure(bg="#f5f7fa");win.resizable(True,False)
    # A live production app may be using pointer automation. Do not force
    # ourselves above other applications. The user can pin this view explicitly.
    win.geometry(f"520x268+{max(0,win.winfo_screenwidth()-550)}+{max(0,win.winfo_screenheight()-325)}")
    win.minsize(450,263)
    pinned=tk.BooleanVar(value=False)
    panel=PresencePanel(win,compact=False);panel.pack(fill="both",expand=True,padx=7,pady=5)
    footer=ttk.Frame(win);footer.pack(fill="x",padx=8,pady=(0,5))
    ttk.Checkbutton(footer,text="ลอยบนจอ",variable=pinned,command=lambda:win.attributes("-topmost",pinned.get())).pack(side="right")
    ttk.Label(footer,text="ข้อมูลเครื่องจริง · ไม่ยืนยัน cloud thinking / เวลาปลุก",font=("Tahoma",8)).pack(side="left")
    pool=concurrent.futures.ThreadPoolExecutor(max_workers=1,thread_name_prefix="dino-live-read")
    future=None;last=0.;closed=False;start=time.monotonic()
    def close():
        nonlocal closed
        closed=True;panel.destroy();pool.shutdown(wait=False,cancel_futures=True);win.destroy()
    def poll():
        nonlocal future,last
        if closed:return
        if future is not None and future.done():
            try:panel.update_snapshot(future.result(),target=target)
            except Exception:panel.update_snapshot({"at":time.time(),"errors":["snapshot failed"]},target=target)
            future=None
            if smoke:
                view=presence(panel.snapshot,target=target)
                win.update_idletasks();print("DINO_PREVIEW_OK",view["label"],view["evidence"][:28],flush=True)
                close();return
        if smoke and time.monotonic()-start>20:
            print("DINO_PREVIEW_TIMEOUT",flush=True);close();return
        if future is None and time.monotonic()-last>1.5:
            future=pool.submit(monitor.snapshot,target,None,False);last=time.monotonic()
        win.after(250,poll)
    win.protocol("WM_DELETE_WINDOW",close);poll();win.mainloop()
