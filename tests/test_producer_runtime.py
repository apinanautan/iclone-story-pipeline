"""Synthetic runtime acceptance: no production access or model calls."""
import tempfile
import unittest
from pathlib import Path
from mcp_server.openplugin.producer_runtime import Goal
from mcp_server.openplugin.producer_supervision import decide

GROUPS=(("plan",),("cast",),("sound",),("body","motion_face"),("lipsync","expression"),("props",),("camera","lighting"),("playback",),("save","render"))
class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.n=2;self.saved=False;self.issue=None
        self.calls=0
        self.g=self.reopen()
    def read(self,story,part):
        self.calls+=1
        groups={g for gs in GROUPS[:self.n] for g in gs}
        if self.saved:groups.add("save")
        w={"story":story,"part":part,"steps":[{"step":i+1,"status":"pass_recorded" if set(gs)<=groups else "pending"} for i,gs in enumerate(GROUPS)],
            "storyboard":{"ready":True,"lines_exact":True,"issues":[],"cards":[{"id":"T1_C01"}]}}
        rows=[{"id":g,"group":g,"check":"pass_" if g in groups else "pending","state":"applied" if g in groups else "planned",
               "evidence":"fixture" if g in groups else "","revision":"fixture" if g in groups else "","review":"fixture" if g in groups else ""} for gs in GROUPS for g in gs]
        return decide(story,part,w,{"story":story,"part":part,"rows":rows},render_issue=self.issue)
    def reopen(self):return Goal(self.root,self.root/"goal",self.read)
    def start(self,**kw):return self.g.start("Demo",1,explicit=True,**kw)["run_id"]
    def claim(self,r):return self.g.claim(r)
    def settle(self,r,c,**kw):return self.g.settle(r,c["lease"]["id"],kw.pop("outcome","returned"),settled=kw.pop("settled",True),**kw)
    def test_no_goal_read_is_read_only(self):
        self.assertEqual(self.g.status()["status"],"no_goal")
        self.assertFalse((self.root/"goal").exists())
    def test_explicit_start(self):
        with self.assertRaises(PermissionError):self.g.start("Demo",1)
    def test_restart_and_two_rounds(self):
        r=self.start()
        c=self.claim(r);self.assertTrue(c["claim_granted"]);self.assertEqual(c["step"],3)
        self.n=3
        self.g=self.reopen()
        s=self.settle(r,c);self.assertEqual(s["status"],"ready");self.assertTrue(s["continue_without_user_message"])
        self.g=self.reopen();c2=self.claim(r);self.assertEqual(c2["step"],4)
        self.n=4;self.assertEqual(self.settle(r,c2)["status"],"ready")
        self.assertEqual(self.reopen().status()["rounds"],2)
    def test_duplicate_and_stale_claim(self):
        r=self.start();c=self.claim(r)
        again=self.reopen().claim(r);self.assertFalse(again.get("claim_granted",False))
        self.assertEqual(again["lease"],c["lease"])
        with self.assertRaises(RuntimeError):self.g.start("Other",1,explicit=True)
        with self.assertRaises(ValueError):self.g.settle(r,"a"*32,"returned",settled=True)
    def test_uncertain_never_replayed(self):
        r=self.start();c=self.claim(r);s=self.settle(r,c,outcome="uncertain",settled=False)
        self.assertEqual(s["status"],"reconcile_required")
        self.assertEqual(self.reopen().claim(r)["lease"],c["lease"])
        with self.assertRaises(RuntimeError):self.g.resume(r,explicit=True)
        with self.assertRaises(RuntimeError):self.g.cancel(r,explicit=True)
    def test_pause_settle_resume(self):
        r=self.start();c=self.claim(r);self.assertEqual(self.g.pause(r)["status"],"pause_requested")
        self.n=3;self.assertEqual(self.settle(r,c)["status"],"paused")
        self.assertFalse(self.g.claim(r).get("claim_granted",False))
        self.assertEqual(self.g.resume(r,explicit=True)["status"],"ready")
        self.assertEqual(self.g.claim(r)["step"],4)
    def test_stagnation_and_regression_not_progress(self):
        r=self.start();c=self.claim(r)
        self.n=1;s=self.settle(r,c);self.assertFalse(s["last_receipt"]["canonical_progress_changed"])
        self.n=2;c=self.claim(r);s=self.settle(r,c)
        self.assertEqual(s["status"],"no_verified_progress")
    def test_two_unchanged_rounds(self):
        r=self.start()
        for i in range(2):s=self.settle(r,self.claim(r))
        self.assertEqual(s["status"],"no_verified_progress")
        self.assertFalse(self.g.claim(r).get("claim_granted",False))
    def test_round_budget(self):
        r=self.start(max_rounds=1);c=self.claim(r);self.n=3
        self.assertEqual(self.settle(r,c)["status"],"round_budget_reached")
    def test_approval_boundary(self):
        self.n=8;r=self.start();c=self.claim(r);self.saved=True
        s=self.settle(r,c);self.assertEqual(s["status"],"render_approval_required")
        self.assertFalse(s["render_authorized"]);self.assertFalse(s["production_complete"])
    def test_bad_destination(self):
        self.n=8;r=self.start();c=self.claim(r);self.saved=True;self.issue="wrong destination"
        self.assertEqual(self.settle(r,c)["status"],"delivery_blocked")
    def test_blocked_resume(self):
        r=self.start();c=self.claim(r);self.assertEqual(self.settle(r,c,outcome="blocked",reason="missing local file")["status"],"blocked")
        self.assertEqual(self.g.resume(r,explicit=True)["status"],"ready")
    def test_readback_error_no_new_round(self):
        r=self.start();c=self.claim(r)
        self.g.reader=lambda *args: (_ for _ in ()).throw(OSError("missing owner"))
        self.assertEqual(self.settle(r,c)["status"],"reconcile_required")
    def test_replayed_settle_rejected(self):
        r=self.start();c=self.claim(r);self.n=3;self.settle(r,c)
        with self.assertRaises(ValueError):self.settle(r,c)
    def test_reconcile_requires_explicit_owner_and_real_scope(self):
        r=self.start();c=self.claim(r);self.settle(r,c,outcome="uncertain",settled=False)
        with self.assertRaises(PermissionError):self.g.reconcile(r,c["lease"]["id"],reason="checked")
        with self.assertRaises(ValueError):self.g.reconcile(r,"0"*32,explicit=True,reason="checked")
        self.n=3
        s=self.g.reconcile(r,c["lease"]["id"],explicit=True,reason="native operation settled")
        self.assertEqual(s["status"],"paused")
        self.assertFalse(self.g.claim(r).get("claim_granted",False))
        self.assertEqual(self.g.resume(r,explicit=True)["step"],4)
    def test_compact_handoff_preserves_lease_not_full_history(self):
        from mcp_server.openplugin.producer_runtime import worker_view
        r=self.start()
        c=self.claim(r);self.n=3
        raw=self.g.settle_and_claim(r,c["lease"]["id"],settled=True)
        brief=worker_view(raw)
        self.assertEqual(brief["lease"],raw["lease"])
        self.assertEqual(brief["next"]["next_call"],raw["next"]["next_call"])
        self.assertNotIn("round_history",brief)
        self.assertNotIn("recorded_pass_units",brief["next"])
        self.assertEqual(len(self.reopen().status()["round_history"]),1)
        self.assertIn("--compact",brief["after_gate"])

    def test_one_assignment_covers_nine_gates_and_stops_before_render(self):
        self.n=0
        r=self.start()
        c=self.claim(r)
        visited=[]
        while c.get("claim_granted"):
            visited.append(c["step"])
            self.assertEqual(c["after_gate"][4],r)
            self.assertEqual(c["after_gate"][6],c["lease"]["id"])
            self.assertEqual(c["round_unit"],"worksheet_gate")
            self.assertLessEqual(len(visited),9)
            self.n=min(8,c["step"])
            self.saved=c["step"]==9
            c=self.reopen().settle_and_claim(r,c["lease"]["id"],settled=True)
        self.assertEqual(visited,list(range(1,10)))
        self.assertEqual(c["status"],"render_approval_required")
        self.assertFalse(c["render_authorized"])
        self.assertFalse(c["production_complete"])
        self.assertIsNone(c["lease"])

    def test_auto_claim_honours_pause_uncertainty_and_tool_gaps(self):
        self.g.evidence_reader=lambda g,l:{"unresolved_count":0,"work_or_check_returned":1,
            "plan_tasks":[{"task_id":"r01-pose","state":"different_tool_observed"},
                          {"task_id":"r01-verified","state":"matching_work_call_observed"}]}
        r=self.start()
        c=self.claim(r)
        self.n=3
        nxt=self.g.settle_and_claim(r,c["lease"]["id"],settled=True)
        self.assertEqual([t["task_id"] for t in nxt["previous_tool_gaps"]],["r01-pose"])
        self.assertNotEqual(nxt["lease"]["id"],c["lease"]["id"])
        self.g.pause(r)
        stopped=self.g.settle_and_claim(r,nxt["lease"]["id"],settled=True)
        self.assertEqual(stopped["status"],"paused")
        self.assertFalse(stopped.get("claim_granted"))
        self.g.resume(r,explicit=True)
        c=self.claim(r)
        self.assertEqual(self.g.settle_and_claim(r,c["lease"]["id"])["status"],"reconcile_required")

    def test_wrong_run_rejected(self):
        r=self.start()
        with self.assertRaises(ValueError):self.claim("0"*32)

    def test_history_persisted(self):
        r=self.start();c=self.claim(r)
        self.assertEqual(c["lease"]["task_prefix"],"r01")
        self.n=3
        a=self.settle(r,c)
        self.assertEqual(a["round_history"][0]["next_step"],4)
        self.assertGreater(a["round_history"][0]["new_recorded_units"],0)
        self.g=self.reopen();c=self.claim(r)
        self.assertEqual(c["lease"]["previous_settled_round"],1)
        self.assertEqual(c["lease"]["task_prefix"],"r02")
        self.n=4;self.settle(r,c)
        h=self.reopen().status()["round_history"]
        self.assertEqual([x["round"] for x in h],[1,2])
        self.assertEqual([x["next_step"] for x in h],[4,5])
        self.assertFalse(h[-1]["qa_pass"])
        self.assertFalse(h[-1]["dot_identity_verified"])
    def test_actual_unresolved_retains_lease(self):
        self.g.evidence_reader=lambda g,l:{"status":"linked_calls_only","unresolved_count":1,"active_unresolved_count":1}
        r=self.start();c=self.claim(r)
        s=self.settle(r,c)
        self.assertEqual(s["status"],"reconcile_required")
        self.assertEqual(s["lease"],c["lease"])
        self.assertEqual(s["round_history"],[])
        self.assertFalse(self.g.claim(r).get("claim_granted",False))
        with self.assertRaises(RuntimeError):self.g.reconcile(r,c["lease"]["id"],explicit=True,reason="checked")
        self.g.evidence_reader=lambda g,l:{"status":"linked_calls_only","unresolved_count":1,"active_unresolved_count":0,"uncertain_history_count":1}
        out=self.g.reconcile(r,c["lease"]["id"],explicit=True,reason="native readback confirms settled")
        self.assertEqual(out["status"],"paused")
        self.assertEqual(out["round_history"][0]["outcome"],"owner_reconciled")
    def test_unlinked_progress_not_worker_proof(self):
        self.g.evidence_reader=lambda g,l:{"status":"no_linked_calls","matched_calls":0,"unresolved_count":0}
        r=self.start();c=self.claim(r);self.n=3
        v=self.settle(r,c)
        self.assertTrue(v["last_receipt"]["canonical_progress_changed"])
        self.assertEqual(v["last_receipt"]["tool_evidence"]["status"],"no_linked_calls")
        self.assertFalse(v["worker_identity_verified"])
