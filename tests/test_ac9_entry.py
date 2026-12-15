from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch
from scripts import AC9, live_workspace as hub, workspace_tool_catalog as catalog
from scripts import workspace_agent_presence as mascot


class AC9Tests(unittest.TestCase):
    def test_entry_and_alias(self):
        rows=catalog.index(hub.ROOT,{},[{"tool":"example"}],hub.ROOT/".catalog-no-history")
        for term in ("A2","AC9","ac9-cloth"):
            self.assertEqual([r["title"] for r in catalog.filtered(rows,term)],["AC9"])
        self.assertFalse({"cc5-create","shirt-finish","collar-pull","underarm-fit"} & {r["id"] for r in rows})

    def test_mascot_scoped_event(self):
        data=dict(source="ac9_cli",tool_id="ac9-cloth",call_id="test123",
                  at=100,worker_pid=1234,worker_birth="a"*16,activity_mode="edit",
                  scope=dict(workflow="cc5",story="story",actor="actor",step="top",label="AC9 · เย็บ"))
        start=hub._parse_workspace_event(json.dumps(dict(data,event="workspace_tool_started")).encode())
        end=dict(data,event="workspace_tool_finished",at=101,status="returned")
        def view(events,birth):
            with patch.object(hub.angelo_activity,"process_stamp",return_value=birth):
                rows,_=hub.merge_activity(events,[],now=102)
            return mascot.presence(dict(at=102,activity=rows),now=102,cc5=("story","actor"))
        v=view([start],"a"*16)
        self.assertTrue(v["animated"] and v["scope_match"])
        self.assertEqual(mascot.mascot_status_card(v)[:3],("กำลังทำงาน · AC9","AC9 · เย็บ","cloth"))
        self.assertFalse(view([start],"b"*16)["animated"])
        self.assertEqual(view([start,end],"a"*16)["state"],"returned")
        self.assertEqual(view([start,dict(end,status="failed")],"a"*16)["state"],"blocked")

    def test_current_round_only(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=dict(pattern=True,story="story",actor="actor",label="a")
            job=dict(cfg,registered=True,run_dir=d,next_step=3,steps=[dict(number=3,key="prep_body")])
            (Path(d)/"flow_config.json").write_text(json.dumps(cfg))
            self.assertEqual(AC9.dispatch(["next"],job)[0][-1],"next")
            for args in (["done","4"],["run","--continue"],["capture","1","2","stand"],["init"]):
                with self.assertRaises(ValueError):
                    AC9.dispatch(args,job)
            with self.assertRaises(ValueError):
                AC9.dispatch(["run"],dict(job,label="wrong"))
            with patch.object(AC9,"current",return_value=job):
                with self.assertRaises(ValueError):
                    AC9.main(["--label","wrong","run"])
