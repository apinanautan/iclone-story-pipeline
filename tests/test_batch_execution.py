import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from mcp_server import server
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("batch_test",ROOT/"mcp_server/batch_execution.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        (self.root/"parts").mkdir()
        (self.root/"parts/Film_7.json").write_text(json.dumps({"story":"Film","part":7,"project":"X:/part7.iProject","shots":[{"id":"C01"}]}))
        self.central=Mock();self.bridge=Mock();self.plan=Mock()
    def tearDown(self):self.tmp.cleanup()
    def report(self,**fields):return {"story":"Film","part":7,**fields}
    def run_batch(self,steps,dry=True,**extra):
        return m.run(self.root,"Film",7,{"steps":steps,"dry_run":dry,**extra},self.central,self.bridge,self.plan)
    def test_dry_run_and_invalid_later_step_do_not_execute(self):
        r=self.run_batch([{"action":"inspect"},{"action":"save_progress"}])
        self.assertEqual(r["status"],"validated");self.assertEqual(r["executed"],0)
        with self.assertRaises(ValueError):self.run_batch([{"action":"save_progress"},{"action":"render_approved"}],False)
        self.central.assert_not_called();self.bridge.assert_not_called();self.plan.assert_not_called()
    def test_compact_repair_keeps_whole_part_guide_only_on_verified_result(self):
        guide={"mode":"review_gate_evidence","qa_pass":False}
        for verified in (True,False):
            self.central.return_value=self.report(scoped_verified=verified,whole_part_continuation=guide,details="x"*66000)
            r=self.run_batch([{"action":"repair_check","shot":"C01"}],False)
            self.assertEqual(r.get("whole_part_continuation"),guide if verified else None)

    def test_batch_uses_parent_round_for_nested_calls_and_plan(self):
        self.central.return_value=self.report()
        meta={"run_id":"a"*32,"task_id":"r03-C01"}
        batch={"steps":[{"action":"inspect","id":"board"}],"dry_run":False}
        result=m.run(self.root,"Film",7,batch,self.central,self.bridge,self.plan,workspace=meta)
        self.assertEqual(result["run_id"],meta["run_id"])
        self.assertEqual(result["steps"][0]["id"],"board")
        self.assertEqual(result["steps"][0]["workspace_task_id"],"r03-C01-board")
        self.assertEqual(self.plan.call_args.args[2]["tasks"][0]["id"],"r03-C01-board")
        self.assertEqual(self.central.call_args.kwargs["workspace"]["task_id"],"r03-C01-board")
        self.assertEqual(self.central.call_args.kwargs["workspace"]["run_id"],meta["run_id"])
        self.assertEqual(server._workspace_scope({"workspace":meta}),meta)
        self.assertFalse(result["qa_pass"])

    def test_order_and_explicit_save(self):
        self.central.side_effect=[self.report(),self.report(native_ready_for_work=True,requested_step_allowed=True),self.report(live={"status":"saved_progress","verified":True})]
        r=self.run_batch([{"action":"inspect"},{"action":"resume","step":2},{"action":"save_progress"}],False)
        self.assertEqual(r["status"],"completed");self.assertEqual(r["executed"],3)
        self.assertEqual([x.kwargs["action"] for x in self.central.call_args_list],["inspect","resume","save_progress"])
        self.assertFalse(r["qa_pass"]);self.assertFalse(r["render_authorized"])
    def test_fail_stops_without_replay(self):
        self.central.return_value=self.report(preflight_blockers=["blocked"])
        r=self.run_batch([{"action":"resume"},{"action":"save_progress"}],False)
        self.assertEqual(r["status"],"blocked");self.assertEqual(r["steps"][1]["status"],"not_run");self.assertEqual(self.central.call_count,1)
    def test_native_prerequisite_and_pending_are_not_qa(self):
        self.central.return_value=self.report(steps=[{"step":i,"status":"pending"} for i in range(1,10)])
        r=self.run_batch([{"action":"prepare_camera_sequence"},{"action":"save_progress"}],False)
        self.assertEqual(r["status"],"blocked");self.assertEqual(self.central.call_count,1)
        self.central.reset_mock()
        self.central.side_effect=[self.report(steps=[{"step":i,"status":"pass_recorded"} for i in range(1,10)]),self.report(live={"status":"camera_sequence_ready","verified":False}),self.report(live={"status":"already_saved","verified":True})]
        r=self.run_batch([{"action":"prepare_camera_sequence"},{"action":"save_progress"}],False)
        self.assertEqual(r["steps"][0]["status"],"applied_pending_review");self.assertFalse(r["qa_pass"])
    def test_review_failure_prevents_save(self):
        self.central.return_value=self.report(scoped_verified=False)
        r=self.run_batch([{"action":"repair_check","shot":"C01"},{"action":"save_progress"}],False)
        self.assertEqual(r["steps"][0]["status"],"review_required");self.assertEqual(self.central.call_count,1)
    def test_unknown_result_and_raised_stop(self):
        self.central.return_value=self.report(live={"status":"save_issued_unverified","verified":False})
        r=self.run_batch([{"action":"save_progress"}],False);self.assertEqual(r["status"],"blocked")
        self.central.reset_mock();self.central.side_effect=RuntimeError("uncertain")
        r=self.run_batch([{"action":"inspect"},{"action":"save_progress"}],False)
        self.assertEqual(r["steps"][0]["status"],"unverified");self.assertEqual(self.central.call_count,1)
    def test_bridge_auto_review_stops_before_save(self):
        validator=Mock(VERSION=1)
        edit={"op":"camera_set_keys"}
        self.bridge.return_value={"status":"ok","central_worksheet":{"story":"Film","part":7,"shot":"C01"}}
        self.central.return_value=self.report(scoped_verified=False)
        with patch.object(m,"_load_bridge",return_value=validator):
            r=self.run_batch([{"action":"scene_command","shot":"C01","edits":[edit],"dry_run":False},{"action":"save_progress"}],False,expected_scene="iClone 8 - part7.iProject")
        self.assertEqual(r["steps"][0]["status"],"review_required")
        self.assertEqual(self.central.call_count,1);self.assertEqual(self.central.call_args.kwargs["action"],"repair_check")
        self.assertEqual(self.bridge.call_count,1);self.assertEqual(r["steps"][1]["status"],"not_run")
    def test_all_bridge_shapes_prevalidated_and_no_cross_part(self):
        v=Mock(VERSION=1);v.validate.side_effect=ValueError("bad op")
        with patch.object(m,"_load_bridge",return_value=v):
            with self.assertRaises(ValueError):self.run_batch([{"action":"inspect"},{"action":"scene_command","ops":["bad"]}],False,expected_scene="iClone 8 - part7.iProject")
            with self.assertRaises(ValueError):self.run_batch([{"action":"scene_command","ops":["scene"]}],False,expected_scene="iClone 8 - other.iProject")
        self.central.assert_not_called();self.bridge.assert_not_called()
    def test_actual_registered_entrypoint_schema(self):
        import inspect
        self.assertIn("batch",inspect.signature(server.central_work_standard).parameters)
        self.assertIn(server.central_work_standard,server.TOOLS)
        with self.assertRaises(ValueError):server.central_work_standard("Film",7,action="inspect",batch={})

if __name__=="__main__":unittest.main()
