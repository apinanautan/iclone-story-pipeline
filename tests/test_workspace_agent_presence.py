"""Presence classifier is based on actual source state, not plans or model prose."""
import unittest
from scripts.workspace_agent_presence import presence, work_bubble, display_bubble, next_animation_frame, recent_receipt, receipt_feedback, confirmed_working, mascot_caption, short_tool, visible_activity_data, SCREEN_MASCOT_LABEL, FLOATING_KEY
NOW=1797006000.0
SCOPE={"story":"Film","part":1}
def row(**kw):
    return {"source":"dino_mcp + job","tool":"shell","job_id":"job1","id":"job:job1","at":NOW-10,"status":"running","job_state":"running","scope":SCOPE,**kw}
def snapshot(rows=(),**kw):
    return {"at":NOW,"activity":list(rows),"target":("Film",1),"errors":[],"producer_goal":{"status":"no_goal"},**kw}
class UsageTests(unittest.TestCase):
    def test_compact_wall_only_trims_original_masonry(self):
        from scripts import workspace_mascot_rig as rig
        from PIL import Image
        from pathlib import Path
        with Image.open(Path(rig.__file__).with_name("byte_compact.png")) as sheet:
            old=sheet.convert("RGBA")
        new=old.copy()
        rig.stepped_wall(new)
        for y in range(old.height):
            for x in range(11):
                base=old.getpixel((x,y%76))
                for left in range(0,old.width,104):
                    pos=(x+left,y)
                    if new.getpixel(pos)!=old.getpixel(pos):
                        self.assertEqual(old.getpixel(pos),base)
                        self.assertEqual(new.getpixel(pos)[3],0)
        for row,start in ((39,14),(45,10),(51,6),(57,5),(67,1),(72,3)):
            self.assertEqual(next(i for i in range(30) if new.getpixel((i,row))[3]),start)

    def test_gpu_engine_grouping(self):
        from scripts.workspace_agent_presence import busiest_gpu
        def engine(pid,adapter,index):
            return f"pid_{pid}_luid_0x00000000_0x{adapter:08x}_phys_0_eng_{index}_engtype_3D"
        rows=[(engine(1,1,0),30),(engine(2,1,0),32),(engine(3,1,1),47),(engine(4,2,0),56)]
        self.assertEqual(busiest_gpu(rows),62)
        self.assertEqual(busiest_gpu(rows+[(engine(5,2,0),52)]),100)
        self.assertEqual(busiest_gpu([(engine(5,2,0),0)]),0)
        self.assertIsNone(busiest_gpu([("unknown",50),(engine(1,1,0),float("nan"))]))
        self.assertIsNone(busiest_gpu([]))

    def test_cpu_metric_follows_windows_generation(self):
        from scripts.workspace_agent_presence import cpu_counter_paths
        for build,revision in [(19045,5000),(22631,4037),(26100,3623)]:
            self.assertTrue(cpu_counter_paths(build,revision)[0].endswith("Processor Utility"))
        for build,revision in [(26100,3624),(26200,1)]:
            self.assertTrue(cpu_counter_paths(build,revision)[0].endswith("Processor Time"))

    def test_missing_and_stale_usage(self):
        from scripts.workspace_agent_presence import HostUsage,usage_pixels
        sample=HostUsage()
        import threading
        sample.thread=threading.current_thread()
        sample.active.set()
        sample.latest=(100,37,None)
        self.assertEqual(sample.read(102),(37,None))
        self.assertEqual(sample.read(107),(None,None))
        self.assertNotEqual(usage_pixels(37,None).tobytes(),usage_pixels(37,0).tobytes())
        self.assertEqual(usage_pixels(100,100).size,(44,28))

class PresenceTests(unittest.TestCase):
    def view(self,d,**kw):return presence(d,now=NOW,target=("Film",1),**kw)
    def test_bubble_tracks_only_confirmed_selected_job(self):
        self.assertEqual(work_bubble(self.view(snapshot([row()]))),"กำลังทำงาน")
        self.assertEqual(work_bubble(self.view(snapshot([row(usage_kind="dry_run")]))),"กำลังตรวจ")
        for data in [snapshot(),snapshot([row(scope={})]),snapshot([row(scope={"story":"Film","part":2})]),
                     snapshot([row(status="approval_required")]),snapshot([row(status="started",job_id=None)]),
                     snapshot([row(finished_at=NOW)]),snapshot([row()],at=NOW-9),
                     snapshot([row()],errors=["offline"]),snapshot([row(status="completed")])]:
            with self.subTest(data=data):
                self.assertEqual(work_bubble(self.view(data)),"")

    def test_real_unscoped_and_other_scope_activity_drives_mascot(self):
        for data in [snapshot([row(scope={})]), snapshot([row(scope={"story":"Other","part":2})])]:
            v=presence(data,now=NOW)
            self.assertTrue(v["animated"])
            self.assertFalse(v["scope_match"])
            self.assertEqual(display_bubble(v),"\u0e07\u0e32\u0e19\u0e1a\u0e19\u0e40\u0e04\u0e23\u0e37\u0e48\u0e2d\u0e07")
            self.assertEqual(next_animation_frame(200,v["state"],v["animated"],96)[0],64)
            self.assertFalse(v["worker_identity_verified"])

    def test_mcp_pending_returned_and_blocked_are_not_typing(self):
        for r,state in [(row(source="story_mcp",status="started",job_id=None,job_state=None),"waiting"),
                        (row(status="completed",job_state="finished",finished_at=NOW-2),"returned"),
                        (row(status="failed",finished_at=NOW-2),"blocked")]:
            v=self.view(snapshot([r]))
            self.assertEqual(v["state"],state)
            self.assertTrue(display_bubble(v))
            self.assertFalse(v["animated"])
            self.assertEqual(next_animation_frame(75,state,False,96)[0],89)

    def test_fast_receipt_has_feedback_without_claiming_running(self):
        r=row(source="story_mcp",status="returned",job_state=None,job_id=None,
              call_id="fast_call",finished_at=NOW-0.1,scope={},duration_ms=47)
        d=snapshot([r])
        v=self.view(d)
        self.assertFalse(v["animated"])
        self.assertEqual(recent_receipt(d,NOW),(NOW-0.1,"fast_call"))
        self.assertTrue(receipt_feedback(v,103.,100.))
        self.assertFalse(receipt_feedback(v,103.,103.))
        for bad in [{**r,"status":"failed"},{**r,"job_state":"running"},
                    {**r,"tool":"diagnostics"},{**r,"source":"invented"},
                    {**r,"finished_at":NOW-9},{**r,"finished_at":None}]:
            self.assertIsNone(recent_receipt(snapshot([bad]),NOW))
        self.assertIsNone(recent_receipt(snapshot([r],at=NOW-9),NOW))
        self.assertIsNone(recent_receipt(snapshot([r],errors=["offline"]),NOW))

    def test_periodic_idle_caption_only_with_fresh_idle_evidence(self):
        quiet=presence(snapshot(),now=NOW)
        for seconds in (0,1.49,40,41.49,80):
            self.assertEqual(mascot_caption(quiet,seconds),"\u0e27\u0e48\u0e32\u0e07")
        for seconds in (None,1.5,12,39.99,41.5):
            self.assertEqual(mascot_caption(quiet,seconds),"")
        for r in (row(status="approval_required"),row(status="queued"),row(status="started",job_id=None),row(status="failed")):
            self.assertEqual(mascot_caption(presence(snapshot([r]),now=NOW),0),"")
        self.assertEqual(mascot_caption(presence({**snapshot(),"at":NOW-9},now=NOW),0),"")
        self.assertEqual(mascot_caption(presence({**snapshot(),"errors":["offline"]},now=NOW),0),"")
        self.assertEqual(mascot_caption(presence(snapshot([row()]),now=NOW),0),"\u0e01\u0e33\u0e25\u0e31\u0e07\u0e17\u0e33\u0e07\u0e32\u0e19 \u00b7 Shell")
        returned=presence(snapshot([row(status="completed",job_state="finished",finished_at=NOW)]),now=NOW)
        self.assertEqual(mascot_caption(returned,0),"\u0e27\u0e48\u0e32\u0e07")

    def test_floating_mascot_label_and_color_key(self):
        self.assertEqual(SCREEN_MASCOT_LABEL,'\u0e15\u0e31\u0e27\u0e01\u0e32\u0e23\u0e4c\u0e15\u0e39\u0e19\u0e1a\u0e19\u0e2b\u0e19\u0e49\u0e32\u0e08\u0e2d')
        self.assertNotIn("?",SCREEN_MASCOT_LABEL)
        from PIL import Image
        from pathlib import Path
        key=tuple(bytes.fromhex(FLOATING_KEY[1:]))+(255,)
        for filename in ("byte_compact.png","byte_steps.png"):
            with Image.open(Path(__file__).resolve().parents[1]/"scripts"/filename) as atlas:
                self.assertEqual(atlas.mode,"RGBA")
                colors=atlas.getcolors(maxcolors=65536)
                self.assertIsNotNone(colors)
                self.assertNotIn(key,{color for count,color in colors})
                self.assertEqual(atlas.getchannel("A").getextrema(),(0,255))

    def test_short_tool_from_current_evidence_only(self):
        for r,expected in [(row(parameters={"executable":"python.exe"}),"Python"),
                (row(tool_id="angelo-motion",parameters={"executable":"python.exe"}),"Angelo"),
                (row(tool_id="mcp:story:central_work_standard"),"Story"),
                (row(tool="blender_mcp"),"Blender"),
                (row(parameters={"executable":"powershell.exe","arguments":["python"]}),"PS")]:
            v=presence(snapshot([r]),now=NOW)
            self.assertEqual(v["tool_short"],expected)
            self.assertTrue(mascot_caption(v).endswith(expected))
            done=presence(snapshot([{**r,"finished_at":NOW,"status":"completed","job_state":"finished"}]),now=NOW)
            self.assertFalse(done["tool_short"])
        self.assertEqual(short_tool(row(tool="unknown_really_long_tool")),"unknown_re...")
        self.assertEqual(short_tool(row(tool="secret path value")),"")
        self.assertEqual(short_tool(row(tool_id="source:cc5/path",scope={"workflow":"cc5"})),"CC5")

    def test_iclone_activity_icons_cover_typed_operations(self):
        from scripts.workspace_tool_catalog import ICLONE_ACTIVITY_GROUPS,ACTIVITY_KINDS
        from scripts.workspace_agent_presence import ICON_PATHS
        for kind,actions in ICLONE_ACTIVITY_GROUPS.items():
            for action in actions:
                v=presence(snapshot([row(tool_id="mcp:story:central_work_standard",operation=action)]),now=NOW)
                self.assertEqual(v["activity_kind"],kind,action)
                self.assertTrue(mascot_caption(v))
        self.assertTrue(ACTIVITY_KINDS<=set(ICON_PATHS))
        for op,kind in [("camera_create","camera"),("camera_set_keys","camera"),("pose_set_keys","motion"),("accupose_prepare","motion")]:
            v=presence(snapshot([row(tool="scene_command",parameters={"edits":[{"op":op}],"ops":["scene"]})]),now=NOW)
            self.assertEqual(v["activity_kind"],kind)
        v=presence(snapshot([row(tool="scene_command",parameters={"edits":[{"op":"camera_create"},{"op":"pose_set_keys"}]})]),now=NOW)
        self.assertEqual(v["activity_kind"],"batch")
        v=presence(snapshot([row(scope={"label":"camera_create adjust_lighting"},parameters={"executable":"python.exe"})]),now=NOW)
        self.assertEqual(v["activity_kind"],"code")
        for kwargs in ({"status":"queued"},{"status":"completed","finished_at":NOW},{"status":"approval_required"}):
            v=presence(snapshot([row(tool_id="mcp:story:central_work_standard",operation="adjust_lighting",**kwargs)]),now=NOW)
            self.assertFalse(v["activity_kind"])

    def test_badge_action_is_distinct_from_read_or_dry_run(self):
        from scripts.workspace_tool_catalog import observed_activity_mode
        from scripts.workspace_agent_presence import RUNNING_PREFIX,CHECK_PREFIX
        base=row(tool_id="mcp:story:central_work_standard")
        for op in ("prepare_camera_sequence","adjust_lighting","prepare_sound","save_progress","render_approved"):
            v=presence(snapshot([{**base,"operation":op}]),now=NOW)
            self.assertEqual(v["activity_mode"],"edit",op)
            self.assertTrue(mascot_caption(v).startswith(RUNNING_PREFIX))
        for op in ("camera_keys","inspect_sound","render_check","inspect_materials"):
            v=presence(snapshot([{**base,"operation":op}]),now=NOW)
            self.assertEqual(v["activity_mode"],"check",op)
            self.assertTrue(mascot_caption(v).startswith(CHECK_PREFIX))
        for dry in (True,False,None):
            p={"edits":[{"op":"camera_set_keys"}]}
            if dry is not None:p["dry_run"]=dry
            self.assertEqual(observed_activity_mode(row(tool="scene_command",parameters=p)),"edit" if dry is False else "check")
        self.assertEqual(observed_activity_mode(row(tool="scene_command",scope={"label":"camera_create"})),"unknown")
        v=presence(snapshot([row(tool_id="mcp:story:central_work_standard",operation="adjust_lighting",usage_kind="dry_run")]),now=NOW)
        self.assertTrue(mascot_caption(v).startswith(CHECK_PREFIX))

    def test_iclone_cli_icon_exact_route_and_no_file_guess(self):
        import json
        from pathlib import Path
        from scripts.workspace_tool_catalog import classify_shell_job
        root=Path(__file__).resolve().parents[1]
        exe=str(root/"python.exe")
        cli=str(root/"mcp_server/server.py")
        args=["-B","-X","utf8",cli,"--cli","central_work_standard",json.dumps({"action":"prepare_sound"})]
        observed=classify_shell_job(root,root/"fixture_dino",exe,args,str(root))
        self.assertEqual(observed["tool_id"],"mcp:story:central_work_standard")
        self.assertEqual(observed["activity_kind"],"audio")
        args[-2:]=["scene_command",json.dumps({"edits":[{"op":"camera_set_keys"}],"dry_run":True})]
        observed=classify_shell_job(root,root/"fixture_dino",exe,args,str(root))
        self.assertEqual(observed["activity_kind"],"camera")
        self.assertEqual(observed["usage_kind"],"dry_run")
        args[-1]="@camera.json"
        self.assertEqual(classify_shell_job(root,root/"fixture_dino",exe,args,str(root))["activity_kind"],"scene")
        args[3]=str(root/"other/server.py")
        self.assertFalse(classify_shell_job(root,root/"fixture_dino",exe,args,str(root)))

    def test_storyboard_badge_requires_observed_running_and_correct_action(self):
        from scripts.workspace_agent_presence import ACTIVITY_ACTIONS,ACTIVITY_LABELS,RUNNING_PREFIX,CHECK_PREFIX,ICON_PATHS
        from scripts.workspace_tool_catalog import classify_shell_job
        from pathlib import Path
        import json
        root=Path(__file__).resolve().parents[1]
        tool="storyboard_sketch_generate"
        for action in ("generate","inspect"):
            args=["-B","-X","utf8",str(root/"mcp_server/server.py"),"--cli",tool,json.dumps({"story":"Film","part":1,"action":action})]
            route=classify_shell_job(root,root/"fixture_dino",str(root/"python.exe"),args,str(root))
            self.assertEqual(route["activity_kind"],"storyboard")
            caption=(RUNNING_PREFIX+ACTIVITY_ACTIONS["storyboard"] if action=="generate" else CHECK_PREFIX+ACTIVITY_LABELS["storyboard"])
            for r in (row(**route),row(tool=tool,source="story_mcp",job_id=None,job_state=None,call_id="fixture",sketch_process_verified=True,parameters={"action":action})):
                v=self.view(snapshot([r]))
                self.assertTrue(confirmed_working(v))
                self.assertEqual(mascot_caption(v),caption)
                self.assertEqual(v["activity_kind"],"storyboard")
                for bad in ({**r,"status":"completed","finished_at":NOW},{**r,"status":"approval_required"},{**r,"status":"started","job_id":None,"job_state":None,"sketch_process_verified":False}):
                    self.assertFalse(confirmed_working(self.view(snapshot([bad]))))
                self.assertFalse(confirmed_working(self.view(snapshot([r],at=NOW-9))))
        self.assertIn("storyboard",ICON_PATHS)
        self.assertFalse(confirmed_working(self.view(snapshot([row(tool=tool,source="story_mcp",status="started",job_id=None,job_state=None,call_id="pending",parameters={"action":"generate"})]))))

    def test_simple_mascot_only_active_confirmed_jobs(self):
        for r in [row(),row(scope={}),row(scope={"story":"Other","part":2}),row(usage_kind="dry_run")]:
            self.assertTrue(confirmed_working(presence(visible_activity_data(snapshot([r])),now=NOW)))
        for r in [row(status="completed",job_state="finished",finished_at=NOW),
                  row(status="approval_required"),row(status="queued"),row(status="started",job_id=None),
                  row(status="failed"),row(at=NOW-301),row(source="invented")]:
            self.assertFalse(confirmed_working(presence(visible_activity_data(snapshot([r])),now=NOW)))
        for d in [snapshot(),snapshot([row()],at=NOW-9),snapshot([row()],errors=["offline"])]:
            self.assertFalse(confirmed_working(presence(visible_activity_data(d),now=NOW)))

    def test_retired_trial_does_not_override_real_activity_card(self):
        d=snapshot();d["producer_trial"]={"state":{"status":"ready"},"trial_complete":True,"observed_at":NOW}
        self.assertEqual(presence(visible_activity_data(d),now=NOW)["state"],"quiet")
        self.assertEqual(presence(visible_activity_data(d),now=NOW)["cloud_thinking"],"unobservable")

    def test_running_actual_job_animates(self):
        v=self.view(snapshot([row()]))
        self.assertEqual(v["state"],"working");self.assertTrue(v["animated"]);self.assertEqual(v["evidence"],"job1");self.assertTrue(v["scope_match"])
    def test_actual_read_check_distinct(self):
        v=self.view(snapshot([row(operation="inspect")]))
        self.assertEqual(v["state"],"checking");self.assertTrue(v["animated"])
    def test_dry_run_not_working(self):
        self.assertEqual(self.view(snapshot([row(usage_kind="dry_run")]))["state"],"checking")
    def test_other_scope_not_attributed(self):
        v=self.view(snapshot([row(scope={"story":"Other","part":4})]))
        self.assertEqual(v["state"],"working");self.assertFalse(v["scope_match"]);self.assertIn("งานอื่น",v["scope"])
    def test_unscoped_job_not_claimed_as_dot(self):
        v=self.view(snapshot([row(scope={})]))
        self.assertEqual(v["state"],"working");self.assertFalse(v["scope_match"]);self.assertIn("ไม่ระบุเรื่อง",v["scope"]);self.assertEqual(v["cloud_thinking"],"unobservable")
    def test_new_call_without_job_is_waiting(self):
        v=self.view(snapshot([row(source="story_mcp",job_id=None,job_state=None,status="started")]))
        self.assertEqual(v["state"],"waiting");self.assertFalse(v["animated"])
    def test_job_timeout_is_waiting(self):
        v=self.view(snapshot([row(at=NOW-301)]))
        self.assertEqual(v["state"],"waiting");self.assertFalse(v["animated"])
    def test_long_job_recent_output_animates(self):
        v=self.view(snapshot([row(at=NOW-800,output={"updated_at":NOW-2})]))
        self.assertEqual(v["state"],"working");self.assertTrue(v["animated"])
    def test_stale_snapshot_stops_animation(self):
        d=snapshot([row()]);d["at"]=NOW-9
        v=self.view(d);self.assertEqual(v["state"],"stale");self.assertFalse(v["animated"])
    def test_read_errors_fail_closed(self):
        d=snapshot([row()]);d["errors"]=["DB missing"]
        self.assertEqual(self.view(d)["state"],"stale")
    def test_no_signal_does_not_claim_idle(self):
        v=self.view(snapshot());self.assertEqual(v["state"],"quiet");self.assertEqual(v["scheduler"],"unverified")
    def test_goal_ready_not_working(self):
        d=snapshot();d["producer_goal"]={"status":"ready","story":"Film","part":1,"rounds":0,"max_rounds":2}
        v=self.view(d);self.assertEqual(v["state"],"ready");self.assertFalse(v["animated"])
    def test_lease_without_job_not_working(self):
        d=snapshot();d["producer_goal"]={"status":"in_flight","story":"Film","part":1}
        self.assertEqual(self.view(d)["state"],"waiting")
    def test_returned_not_qa_pass(self):
        v=self.view(snapshot([row(status="completed",job_state="finished",finished_at=NOW-2)]))
        self.assertEqual(v["state"],"returned");self.assertFalse(v["animated"]);self.assertIn("ไม่ใช่ QA",v["detail"])
    def test_failure_not_working(self):
        self.assertEqual(self.view(snapshot([row(status="failed",finished_at=NOW-2)]))["state"],"blocked")
    def test_approval_wait(self):
        self.assertEqual(self.view(snapshot([row(status="approval_required")]))["state"],"waiting")
    def test_plan_is_not_activity(self):
        self.assertEqual(self.view(snapshot([row(event="workspace_plan")]))["state"],"quiet")
    def test_only_real_sources(self):
        self.assertEqual(self.view(snapshot([row(source="invented")]))["state"],"quiet")
    def test_cc5_scope(self):
        v=presence(snapshot([row(scope={"workflow":"cc5","story":"s","actor":"a","step":"fit"})]),now=NOW,cc5=("s","a"))
        self.assertEqual(v["state"],"working");self.assertTrue(v["scope_match"])
    def test_public_action_cards_follow_observed_state(self):
        from scripts.workspace_agent_presence import mascot_status_card
        sc={"workflow":"cc5","story":"Film","actor":"a","step":"headshot","label":"ตรวจสอบทรงผมและแค็ตตาล็อก CC5"}
        base=row(scope=sc,parameters={"executable":"py.exe"})
        for kwargs,state,expected in (
            ({},"working","กำลังทำงาน · Python"),
            ({"usage_kind":"dry_run"},"checking","กำลังตรวจ · Python"),
            ({"status":"started","job_id":None,"job_state":None},"waiting","รอผล"),
            ({"status":"approval_required"},"waiting","รออนุมัติ"),
            ({"status":"completed","job_state":"finished","finished_at":NOW},"returned","ได้ผลแล้ว"),
            ({"status":"failed","finished_at":NOW},"blocked","ติดปัญหา")):
            with self.subTest(state=state):
                v=presence(snapshot([{**base,**kwargs}]),now=NOW,cc5=("Film","a"))
                title,action,icon,color=mascot_status_card(v)
                self.assertEqual(v["state"],state)
                self.assertTrue(title.startswith(expected),title)
                self.assertEqual(action,sc["label"])
                self.assertEqual(bool(icon),state in ("working","checking"))
        other=presence(snapshot([base]),now=NOW,cc5=("Film","b"))
        self.assertTrue(mascot_status_card(other)[0].startswith("งานอื่น"))
        stale=presence(snapshot([base],at=NOW-9),now=NOW,cc5=("Film","a"))
        self.assertEqual(mascot_status_card(stale)[0],"ข้อมูลไม่อัปเดต")
        self.assertEqual(mascot_status_card(stale)[1],"")
        fake=presence(snapshot([{**base,"event":"workspace_plan"}]),now=NOW)
        self.assertFalse(confirmed_working(fake))
        self.assertEqual(mascot_status_card(fake)[1],"")
        v=presence(snapshot([{**base,"scope":{k:x for k,x in sc.items() if k!="label"}}]),now=NOW)
        self.assertEqual(mascot_status_card(v)[1],"ขั้น CC5: headshot")

    def test_returned_caption_requires_actual_terminal_receipt(self):
        from scripts.workspace_agent_presence import mascot_status_card
        for status in ("unknown","cancelled","completed"):
            v=presence(snapshot([row(status=status,job_state="finished",finished_at=None)]),now=NOW)
            self.assertNotEqual(v["state"],"returned")
            self.assertFalse(confirmed_working(v))
        v=presence(snapshot([row(status="completed",job_state="finished",finished_at=NOW)]),now=NOW)
        self.assertIn("ยังไม่ QA",mascot_status_card(v)[0])

    def test_selected_scope_prioritized(self):
        d=snapshot([row(job_id="other",scope={},at=NOW-1),row(job_id="selected",at=NOW-20)])
        self.assertEqual(self.view(d)["evidence"],"selected")
    def test_progress_does_not_claim_live_pass(self):
        d=snapshot(worksheet={"steps":[{"step":1,"status":"pass_recorded"},{"step":2,"status":"pending"}]})
        self.assertIn("1/2 ตามบันทึก",self.view(d)["progress"])
    def test_finished_job_cannot_animate(self):
        v=self.view(snapshot([row(finished_at=NOW-1)]));self.assertFalse(v["animated"])

    def test_resumed_needs_linked_round(self):
        sc={"story":"Film","part":1,"run_id":"a"*32,"task_id":"r02-work"}
        d=snapshot([row(scope=sc)])
        d["producer_goal"]={"status":"in_flight","story":"Film","part":1,"run_id":"a"*32,
            "round_history":[{"round":1,"outcome":"returned"}],
            "lease":{"round":2,"task_prefix":"r02","claimed_at":NOW-30,"previous_settled_round":1}}
        v=self.view(d);self.assertEqual(v["state"],"resumed");self.assertTrue(v["goal_linked"])
        self.assertFalse(v["scheduler_wake_verified"]);self.assertFalse(v["worker_identity_verified"])
        d["activity"]=[row(scope={**sc,"task_id":"r01-work"})]
        self.assertEqual(self.view(d)["label"],"LOCAL WORKING")
    def test_scheduled_requires_fresh_external_snapshot(self):
        d=snapshot();d["producer_goal"]={"status":"ready","story":"Film","part":1}
        d["producer_schedule"]={"status":"scheduled_snapshot","source":"official Scheduled tool observation","checked_at":NOW-10,"next_at":NOW+100}
        v=self.view(d);self.assertEqual(v["state"],"scheduled");self.assertFalse(v["animated"])
        self.assertFalse(v["scheduler_wake_verified"])
        d["producer_schedule"]["checked_at"]=NOW-901
        self.assertEqual(self.view(d)["state"],"ready")
    def test_trial_completion_separate_from_production(self):
        d=snapshot();d["producer_trial"]={"observed_at":NOW-2,"state":{"rounds":2,"max_rounds":2,"status":"render_approval_required"},
            "actual_tool_receipts_verified":{"inspect":True,"mesh-qa":True},"trial_complete":True}
        self.assertEqual(presence(d,now=NOW)["state"],"completed")
        self.assertNotEqual(self.view(d)["state"],"completed")
        self.assertIn("ไม่ใช่งานผลิต",self.view(d)["followup"])
        d["producer_trial"]["observed_at"]=NOW-21
        self.assertNotEqual(presence(d,now=NOW)["state"],"completed")


class IdleBadgeRegression(unittest.TestCase):
    def test_colab_balance_is_history_only_and_idle_badge_is_stable(self):
        from scripts.workspace_agent_presence import mascot_status_card
        probe = row(source="colab_cli", tool="colab_l4", status="blocked",
                    parameters={"action":"hourly_balance"}, finished_at=NOW-1)
        obs = snapshot([probe], supervisor_presence=[{"active":True,"phase":"gpt_busy","at":NOW}])
        self.assertEqual(presence(obs,now=NOW)["state"],"blocked")
        current = presence(visible_activity_data(obs),now=NOW)
        self.assertEqual(current["state"],"quiet")
        self.assertEqual(obs["activity"],[probe])
        for secs in (None,0,1.4,40):
            self.assertEqual(mascot_status_card(current,obs,secs),("ว่าง","","","#593780"))
        for secs in (1.5,5,12,24,39.9):
            self.assertEqual(mascot_status_card(current,obs,secs),("","","","#593780"))

    def test_render_and_foreground_wait_still_reach_badge(self):
        probe = row(source="colab_cli", tool="colab_l4", status="blocked",
                    parameters={"action":"hourly_balance"}, finished_at=NOW-1)
        running = presence(visible_activity_data(snapshot([probe,row()])),now=NOW)
        self.assertTrue(confirmed_working(running))
        render = row(source="colab_cli",tool="colab_l4",status="blocked",
                     parameters={"action":"render_start"},finished_at=NOW-1)
        self.assertEqual(presence(visible_activity_data(snapshot([render])),now=NOW)["state"],"blocked")
