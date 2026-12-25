"""AC9 must call one typed post-fit route, never a guessed tool or approval."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from scripts import AC9
from scripts import ac9_partfit_contact as pf


class HandoffTest(unittest.TestCase):
    def test_exact_scope_revision_and_producer(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"fit.py").write_text("# test")
            (p/"fit.blend").write_bytes(b"verified test geometry")
            scope=dict(story="s",actor="a",label="r")
            job=dict(scope,run_dir=tmp,next_step=5,steps=[dict(number=5,key="ai_3d",record_status="start")])
            pf.declare(p,**scope, producer="fit.py",blend="fit.blend",top="Top",bottom="Bottom",protected=["Collar"])
            self.assertIsNone(pf.pending(job,"review.py"))
            self.assertEqual(pf.pending(job,"fit.py")[2],p/"fit.blend")
            with self.assertRaisesRegex(ValueError,"scope"):
                pf.pending(dict(job,actor="wrong"),"fit.py")
            (p/"fit.blend").write_bytes(b"new revision")
            with self.assertRaisesRegex(ValueError,"revision"):
                pf.pending(job,"fit.py")

    def test_no_handoff_is_not_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=dict(run_dir=tmp,next_step=5,steps=[dict(number=5,key="ai_3d",record_status="start")])
            self.assertIsNone(pf.pending(j,"fit.py"))
            with self.assertRaisesRegex(ValueError,"no partfit_handoff"):
                pf.pending(j,mandatory=True)

    def test_anglo_then_fit_only_on_success_of_current_stage(self):
        for status in (0,1):
            j=dict(story="s",actor="a",label="r",registered=True,next_step=5,
                   steps=[dict(number=5,key="ai_3d",title="fit",record_status="start")])
            order=[]
            def native(*args,**kwargs):
                order.append("angelo")
                return MagicMock(returncode=status)
            with patch.object(AC9,"current",return_value=j),patch.object(AC9,"dispatch",return_value=(["mock"],".")),                    patch.object(AC9.subprocess,"run",side_effect=native),patch.object(AC9.activity,"_event"),                    patch.object(AC9.partfit,"run",side_effect=lambda j,producer:order.append(producer)):
                self.assertEqual(AC9.main(["--label","r","angelo","fit.py"]),status)
            self.assertEqual(order,["angelo","fit.py"] if status==0 else ["angelo"])

    def test_failure_does_not_approve_or_advance(self):
        j=dict(story="s",actor="a",label="r",registered=True,next_step=5,
               steps=[dict(number=5,key="ai_3d",title="fit",record_status="start")])
        with patch.object(AC9,"current",return_value=j),patch.object(AC9,"dispatch",return_value=(["mock"],".")),                patch.object(AC9.activity,"_event"),patch.object(AC9.subprocess,"run") as child,                patch.object(AC9.partfit,"run",side_effect=ValueError("blocked")):
            with self.assertRaisesRegex(ValueError,"blocked"):
                AC9.main(["--label","r","done","5","--note","reviewed"])
            child.assert_not_called()
