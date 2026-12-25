import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts import AC9

class WearEntry(unittest.TestCase):
    def test_wear_entry_inspects_then_waits_then_binds(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            cfg=dict(story="s",actor="a",label="r",pattern=True)
            step=dict(number=8,key="wear",title="wear",record_status="start")
            job=dict(cfg,registered=True,next_step=8,run_dir=temp,steps=[step])
            (p/"flow_config.json").write_text(json.dumps(cfg))
            f=p/"wear_request.json"
            with self.assertRaisesRegex(ValueError,"wear_request.json missing"):
                AC9.wear_request(job,step)
            f.write_text(json.dumps(dict(cfg,piece="shirt-r1",avatar_id="1",accessory_id="2",kind="top",fit_pose="T-Pose",pose_reason="fitted",name="shirt")))
            req=AC9.wear_request(job,step)
            out=Path(req["out"])
            self.assertEqual(req["action"],"inspect_accessory")
            out.mkdir(parents=True)
            (out/"checked_accessory.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"Review actual"):
                AC9.wear_request(job,step)
            (out/"wear_review.json").write_text("{}")
            self.assertEqual(AC9.wear_request(job,step)["action"],"bind_checked_accessory")
            with patch.object(AC9,"current",return_value=job), patch.object(AC9,"run_wear",return_value=0) as runner, patch.object(AC9.activity,"_event"):
                self.assertEqual(AC9.main(["--label","r","run"]),0)
                runner.assert_called_once_with(job,step)
            with self.assertRaisesRegex(ValueError,"without a native bind result"):
                AC9.wear_request(job,step,require_bound=True)
            evidence=dict(status="bound_pending_review",avatar_id="1",kind="top",cloth_id="3")
            (out/"bound_result.json").write_text(json.dumps(evidence))
            self.assertEqual(AC9.wear_request(job,step,require_bound=True),evidence)
            (out/"bound_result.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"Already bound"):
                AC9.wear_request(job,step)
            doc=json.loads(f.read_text()); doc["actor"]="other"; f.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError,"different Preview run"):
                AC9.wear_request(job,step)
