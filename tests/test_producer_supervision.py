"""Host-side continuation tests; no provider, production scene or approval."""
import copy
import json
import unittest
from mcp_server.openplugin import producer_supervision as p

GROUPS=(("plan",),("cast",),("sound",),("body","motion_face"),("lipsync","expression"),
        ("props",),("camera","lighting"),("playback",),("save","render"))

def fixture(done=0,board_ready=True,saved=False,rendered=False,issue=None,story="Demo",part=1):
    groups={g for gs in GROUPS[:done] for g in gs}
    if saved:groups.add("save")
    if rendered:groups.add("render")
    w={"story":story,"part":part,"steps":[{"step":i+1,"status":"pass_recorded" if set(gs)<=groups else "pending"} for i,gs in enumerate(GROUPS)],
       "storyboard":{"ready":board_ready,"lines_exact":board_ready,"issues":[] if board_ready else ["Illustrations missing"],"cards":[{"id":"T1_C01"},{"id":"T1_C02"}]},
       "next_action":{"route":"existing canonical owner"}}
    record={"story":story,"part":part,"rows":[{"id":g,"group":g,"check":"pass_" if g in groups else "pending",
        "state":"applied" if g in groups else "planned","evidence":"fixture only" if g in groups else "",
        "revision":"a"*64 if g in groups else "","review":"fixture QA" if g in groups else ""} for gs in GROUPS for g in gs]}
    return p.decide(story,part,w,record,render_issue=issue)

class ProducerSupervisionTests(unittest.TestCase):
    def test_nine_cameras_same_gate_skip_only_covered_rows(self):
        cards=[{"id":"C%02d"%i,"frames":[(i-1)*10,i*10-1]} for i in range(1,10)]
        def cursor(rows,after=None,verified=True):
            return p.part_continuation("Demo",1,7,cards,rows,GROUPS[6],after=after,verified=verified)
        rows=[dict(group=g,check="pass_",state="applied",evidence="shot",revision="v1",
                   review="reviewed",frames=[0,9]) for g in GROUPS[6]]
        self.assertEqual(cursor(rows)["shot"],"C02")
        self.assertEqual(cursor(rows[:1])["groups_to_inspect"],["lighting"])
        self.assertEqual(cursor(rows+[dict(group="camera",check="fail",frames=[4,6])])["shot"],"C01")
        self.assertIsNone(cursor(rows,"C02",False)["next_call"])
        self.assertEqual(cursor(rows,"absent")["mode"],"inspect_board")
        guide=cursor([])
        visited=[]
        while guide["mode"]=="inspect_next_shot":
            call=guide["next_call"]["arguments"]
            self.assertEqual((call["story"],call["part"],call["step"],call["action"]),("Demo",1,7,"resume"))
            visited.append(call["shot"])
            guide=cursor([],call["shot"])
            self.assertLessEqual(len(visited),9)
        self.assertEqual(visited,[x["id"] for x in cards])
        self.assertEqual(guide["mode"],"review_gate_evidence")
        self.assertFalse(guide["qa_pass"])
        self.assertEqual(guide["next_call"]["arguments"]["action"],"producer_next")

    def test_exact_next_gate_and_shots(self):
        d=fixture(2,issue="Invalid destination")
        self.assertEqual(d["step"],3)
        self.assertEqual(d["recorded_pass_steps"],[1,2])
        self.assertEqual(d["exact_shots"],["T1_C01","T1_C02"])
        self.assertIn("central_work_standard:inspect_sound",d["candidate_routes"])
        self.assertEqual(d["next_call"]["arguments"],{"story":"Demo","part":1,"action":"resume"})
        self.assertEqual(d["delivery_preflight_issues"],["Invalid destination"])
        self.assertFalse(d["worker_dispatched"])
        self.assertFalse(d["qa_pass"])
        self.assertFalse(d["render_authorized"])
    def test_board_blocks_recorded_pass(self):
        d=fixture(4,False)
        self.assertEqual(d["step"],1)
        self.assertEqual(d["next_call"]["arguments"]["action"],"prepare_prompt")
    def test_ready_board_without_review_row_resumes_instead_of_rebuilding(self):
        d=fixture(0,True)
        self.assertTrue(d["board_ready"])
        self.assertEqual(d["next_call"]["arguments"]["action"],"resume")
        self.assertFalse(d["qa_pass"])

    def test_unrelated_missing_actor_does_not_hide_scoped_route(self):
        board={"ready":True,"lines_exact":True,"cards":[
            {"id":"C08","frames":[100,199],"native_camera_name":"Parents"},
            {"id":"C10","frames":[200,299],"native_camera_name":"Holding"}]}
        live={"status":"scene_ready","issues":[],"frame":100,"camera":"Parents",
              "cuts":[["Parents",100],["Holding",200]]}
        def advice(**overrides):
            options=dict(step=4,review_step=1,blocked_shots={"C10":["MissingMother"]})
            options.update(overrides)
            return p.advise_live_scope("Demo",5,board,live,**options)
        d=advice()
        self.assertEqual(d["next_call"]["arguments"],{"story":"Demo","part":5,"action":"resume","step":4,"shot":"C08"})
        self.assertIn("C10",d["blocked_shots"])
        self.assertFalse(d["qa_pass"])
        self.assertFalse(d["render_authorized"])
        self.assertIsNone(advice(step=9))
        self.assertIsNone(advice(blocked_shots={"C08":["MissingParent"]}))
        live["status"]="audio_timing_blocked"
        self.assertIsNone(advice())
        live["status"]="scene_ready"
        live["camera"]="UnrelatedPreview"
        self.assertIsNone(advice())
        live.update(frame=200,camera="Holding")
        self.assertIsNone(advice())

    def test_goal_does_not_grant_permission(self):
        d=fixture(2)
        s=p.goal_objective(d)
        self.assertIn("producer_next",s)
        self.assertIn("Never invent approval",s)
        self.assertIn('"story": "Demo"',s)
    def test_return_is_not_completion_and_automatically_dispatches_next(self):
        # Simulate a worker ending every individual turn. The independent
        # worksheet advances; the controller dispatches 7 rounds without user input.
        state={"done":2,"saved":False};calls=[]
        def read():return fixture(state["done"],saved=state["saved"])
        def worker(packet):
            calls.append(packet["step"])
            if packet["step"]==9:state["saved"]=True
            else:state["done"]+=1
            return {"status":"returned","settled":True,"message":"I am done!"}
        r=p.supervise(read,worker)
        self.assertEqual(calls,[3,4,5,6,7,8,9])
        self.assertEqual(r["rounds"],7)
        self.assertEqual(r["status"],"render_approval_required")
        self.assertFalse(r["production_complete"])
        self.assertFalse(r["render_authorized"])
    def test_worker_claims_finished_but_evidence_is_unchanged(self):
        r=p.supervise(lambda:fixture(2),lambda packet:{"status":"returned","settled":True,"done":True})
        self.assertEqual(r["status"],"no_verified_progress")
        self.assertEqual(r["rounds"],2)
    def test_unknown_write_is_not_replayed(self):
        calls=[]
        def worker(packet):
            calls.append(packet["step"])
            raise TimeoutError("unknown side effect")
        r=p.supervise(lambda:fixture(2),worker)
        self.assertEqual(calls,[3])
        self.assertEqual(r["status"],"worker_uncertain")
    def test_unsettled_result_stops(self):
        r=p.supervise(lambda:fixture(2),lambda packet:{"status":"returned","settled":False})
        self.assertEqual(r["rounds"],1)
        self.assertEqual(r["status"],"worker_uncertain")
    def test_approval_pause(self):
        r=p.supervise(lambda:fixture(2),lambda packet:{"status":"approval_required","settled":True})
        self.assertEqual(r["rounds"],1)
        self.assertEqual(r["status"],"worker_paused")
    def test_scope_changed_stops(self):
        packets=iter([fixture(2),fixture(3,story="Other")])
        r=p.supervise(lambda:next(packets),lambda packet:{"status":"returned","settled":True})
        self.assertEqual(r["rounds"],1)
        self.assertEqual(r["status"],"invalid_readback")
    def test_recorded_final_not_delivery(self):
        d=fixture(9)
        self.assertEqual(d["status"],"delivery_verify_required")
        r=p.supervise(lambda:d,lambda packet:self.fail("unexpected dispatch"))
        self.assertEqual(r["rounds"],0)
        self.assertFalse(r["production_complete"])
    def test_invalid_render_target_not_ignored(self):
        d=fixture(8,saved=True,issue="MP4 outside Video")
        self.assertEqual(d["status"],"delivery_blocked")
        self.assertIsNone(d["next_call"])
    def test_budget_bound(self):
        r=p.supervise(lambda:fixture(2),lambda packet:{"status":"returned","settled":True},max_rounds=1)
        self.assertEqual(r["rounds"],1)
        self.assertEqual(r["status"],"round_budget_reached")
    def test_invalid_identity(self):
        with self.assertRaises(ValueError):
            p.decide("Demo",1,{"story":"Other","part":1})
