import json,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from scripts import workspace_angelo_activity as a
from scripts import live_workspace as w
from scripts import workspace_agent_presence as p

class AngeloObservationTests(unittest.TestCase):
    def test_existing_event_sink_and_no_raw_data(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"progress").mkdir()
            with patch.dict(os.environ,{"ICLONE_WORKSPACE_OBSERVATION":"1"}),patch.object(a,"identity",return_value={"worker_pid":7,"worker_birth":"a"*16}):
                with a.observe(root,"kimodo_generate"):pass
                with self.assertRaises(ValueError):
                    with a.observe(root,"retarget_export"):raise ValueError("private payload")
            events=w.tail_events(root/"progress/now_log.txt",b"@workspace ")
            self.assertEqual(len(events),4)
            self.assertEqual(events[1]["status"],"returned")
            self.assertEqual(events[3]["status"],"failed")
            self.assertNotIn("private payload",json.dumps(events))
            self.assertEqual(events[0]["operation"],"kimodo_generate")
    def test_direct_quality_results_are_observed_not_assumed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"progress").mkdir()
            ctx={"story":"Story","part":7,"shot":"T7_C04"}
            with a.observe(root,"anatomy_check",scope=ctx) as outcome:outcome.update(passed=True,frames=581)
            with a.observe(root,"camera_check",scope=ctx) as outcome:outcome.update(passed=False,frames=581)
            rows,_=w.merge_activity(w.tail_events(root/"progress/now_log.txt",b"@workspace "),[])
            out={r["tool_id"]:r for r in rows}
            self.assertEqual(out["angelo-anatomy-check"]["status"],"completed")
            self.assertEqual(out["angelo-camera-check"]["status"],"failed")
            self.assertEqual(out["angelo-camera-check"]["scope"]["shot"],"T7_C04")
            self.assertEqual(out["angelo-camera-check"]["summary"]["passed"],False)
    def test_stage_liveness_not_claimed_for_old_or_wrong_pid(self):
        row={"source":a.SOURCE,"tool_id":"angelo-motion","operation":"kimodo_generate","at":100,"worker_pid":7,"worker_birth":"a"*16,"status":"started"}
        a.mark_stage(row,110,stamp=lambda pid:"a"*16)
        self.assertTrue(row["angelo_live_verified"]);self.assertEqual(row["status"],"running")
        a.mark_stage(row,120,stamp=lambda pid:"b"*16)
        self.assertNotIn("angelo_live_verified",row);self.assertEqual(row["status"],"result not observed")
    def test_cc5_stuby_stage_and_evidence_gates(self):
        now=time.time()
        row={"source":a.SOURCE,"tool_id":"cc5-garment","operation":"cc5_sleeve_fit",
             "at":now-1,"call_id":"test_cc5_stage","worker_pid":7,"worker_birth":"a"*16,"status":"started",
             "scope":{"workflow":"cc5","story":"dam_tap_pet","actor":"brother","step":"fit"}}
        view=lambda q:p.presence({"at":now,"activity":[q]},now=now)
        a.mark_stage(row,now,stamp=lambda pid:"a"*16)
        self.assertTrue(p.confirmed_working(view(row)))
        self.assertIn("ปลายแขน",p.mascot_status_card(view(row))[1])
        row.update(operation="cc5_fit_review",finished_at=now,status="completed",
                   summary={"passed":True,"checked_poses":4})
        a.mark_stage(row,now)
        self.assertNotEqual(p.mascot_status_card(view(row))[0],"ผ่าน")
        row["summary"]["evidence_sha256"]="b"*64
        a.mark_stage(row,now)
        self.assertEqual(p.mascot_status_card(view(row))[0],"ผ่าน")
        # Replacing a result must not retain an earlier pass.
        row["summary"]["passed"]=False;row["status"]="failed"
        a.mark_stage(row,now)
        self.assertEqual(p.mascot_status_card(view(row))[0],"ยังไม่ผ่าน")
        self.assertFalse(p.confirmed_working(view(row)))

    def test_render_observation_and_mascot(self):
        with tempfile.TemporaryDirectory() as d:
            file=Path(d)/"current.json";data={"job_id":"1"*32,"state":"rendering","updated":100,
                "started_at":90,"story":"test","part":1,"worker_pid":7,"worker_birth":"a"*16,
                "completed":40,"total":100,"percent":40,"source":"private path","error":"private"}
            file.write_text(json.dumps(data),encoding="utf8")
            row=a.render_row(file,now=101,stamp=lambda pid:"a"*16)
            self.assertEqual(row["status"],"running");self.assertEqual(row["progress"]["completed"],40)
            self.assertNotIn("private",json.dumps(row))
            view=p.presence({"at":101,"activity":[row]},now=101)
            self.assertTrue(p.confirmed_working(view))
            self.assertIn("Angelo",p.mascot_caption(view))
            self.assertIn("40%",p.mascot_caption(view))
            row=a.render_row(file,now=130,stamp=lambda pid:None)
            self.assertEqual(row["status"],"result not observed")
            self.assertFalse(p.confirmed_working(p.presence({"at":130,"activity":[row]},now=130)))
            data["state"]="done";data["percent"]=100
            file.write_text(json.dumps(data),encoding="utf8")
            row=a.render_row(file,now=131)
            self.assertEqual(row["status"],"completed")
            self.assertFalse(row["angelo_live_verified"])

    def test_fractional_direct_render_percent_reaches_mascot(self):
        with tempfile.TemporaryDirectory() as d:
            file=Path(d)/"observed-manifest.json"
            data={"job_id":"2"*32,"state":"rendering","updated":100,
                  "story":"test","part":4,"worker_pid":7,"worker_birth":"a"*16,
                  "completed":316,"total":1792,"percent":17.63}
            file.write_text(json.dumps(data),encoding="utf8")
            row=a.render_row(file,now=101,stamp=lambda pid:"a"*16)
            self.assertEqual(row["progress"]["percent"],17)
            self.assertIn("17%",p.mascot_caption(p.presence({"at":101,"activity":[row]},now=101)))
            for invalid in (True, float("nan"), -1.5, 100.2):
                bad={k:v for k,v in data.items() if k not in ("completed","total")}
                bad["percent"]=invalid
                file.write_text(json.dumps(bad),encoding="utf8")
                self.assertNotIn("percent",a.render_row(file,now=101)["progress"])
            data["completed"]=1800
            file.write_text(json.dumps(data),encoding="utf8")
            self.assertNotIn("percent",a.render_row(file,now=101)["progress"])

    def test_render_owner_receipt_survives_bounded_recent_history(self):
        recent=[{"id":str(i),"at":1000+i} for i in range(160)]
        render={"id":"angelo:render:test","at":10,"finished_at":20,"status":"completed"}
        rows=a.include_render_row(recent,render)
        self.assertEqual(len(rows),160)
        self.assertEqual(rows[-1],render)
        self.assertEqual(rows[-1]["finished_at"],20)

