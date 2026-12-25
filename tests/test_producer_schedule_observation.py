"""External schedule observation is not a scheduler or worker identity proof."""
import tempfile,time,json
from pathlib import Path
from unittest.mock import patch
import unittest
from mcp_server.openplugin import producer_runtime as g
class ObservationTests(unittest.TestCase):
    def test_exact_scope_fresh_model_compatible_only(self):
        with tempfile.TemporaryDirectory() as td,patch.object(g,"state_dir",return_value=Path(td)):
            p=Path(td)/"schedule-observation.json";now=time.time();run="a"*32
            s={"source":g.SCHEDULE_SOURCE,"run_id":run,"checked_at":now-5,"visible_task_count":4,
                "matched_tasks":[{"exact_goal_marker":True,"task_ref_hash":"b"*64,"status":"active","model_compatible":True,"next_at":now+60}]}
            p.write_text(json.dumps(s),encoding="utf-8")
            v=g.schedule_observation(td,run,now=now)
            self.assertEqual(v["status"],"scheduled_snapshot")
            self.assertFalse(v["live"]);self.assertFalse(v["scheduler_wake_verified"])
            self.assertEqual(g.schedule_observation(td,"c"*32,now=now)["status"],"unverified")
            self.assertEqual(g.schedule_observation(td,run,now=now+901)["status"],"snapshot_expired")
            s["matched_tasks"][0]["model_compatible"]=False
            p.write_text(json.dumps(s),encoding="utf-8")
            self.assertEqual(g.schedule_observation(td,run,now=now)["status"],"no_active_linked_task")
            s["matched_tasks"]=[]
            p.write_text(json.dumps(s),encoding="utf-8")
            self.assertEqual(g.schedule_observation(td,run,now=now)["status"],"not_linked_in_visible_snapshot")
