import unittest
from unittest.mock import patch
from scripts import workspace_trellis2 as trellis, workspace_agent_presence as mascot, live_workspace as live

class TrellisProgressTests(unittest.TestCase):
    def test_exact_progress(self):
        self.assertEqual(trellis.native_progress("progress", {"prompt_id":"right","node":"18","value":6,"max":12},"right","18"),50)
        self.assertIsNone(trellis.native_progress("progress", {"prompt_id":"wrong","node":"18","value":6,"max":12},"right","18"))
        self.assertIsNone(trellis.native_progress("progress", {"node":"22","value":6,"max":12},"right","18"))
        self.assertEqual(trellis.text_progress("24","Bake texture: 97%\runwrap: pack: 33%"),("แพ็ก UV",33))
        self.assertIsNone(trellis.text_progress("23","unwrap: pack: 99%"))
    def test_badge_only_from_live_identity(self):
        event=dict(event="workspace_tool_started",source="trellis_cli",call_id="a2",tool_id="stablegen-trellis2",tool="TRELLIS.2",scope={},at=101,trellis_percent=58,trellis_stage="อบเทกซ์เจอร์")
        with patch.object(live.angelo_activity,"verified_process",return_value=True):
            rows,_=live.merge_activity([event],[],102)
            self.assertTrue(rows[0]["trellis_verified"])
            v=mascot.presence({"at":102,"activity":rows},now=102)
            self.assertEqual(mascot.mascot_status_card(v)[:2],("TRELLIS.2 · 58%","อบเทกซ์เจอร์"))
        with patch.object(live.angelo_activity,"verified_process",return_value=False):
            rows,_=live.merge_activity([event],[],102)
            self.assertNotIn("trellis_verified",rows[0])
    def test_idle_period(self):
        v={"state":"quiet"}
        self.assertEqual(mascot.mascot_status_card(v,idle_seconds=0)[0],"ว่าง")
        self.assertEqual(mascot.mascot_status_card(v,idle_seconds=2)[0],"")
        self.assertEqual(mascot.mascot_status_card(v,idle_seconds=35)[0],"")
        self.assertEqual(mascot.mascot_status_card(v,idle_seconds=40.6)[0],"ว่าง")

if __name__=="__main__":unittest.main()

