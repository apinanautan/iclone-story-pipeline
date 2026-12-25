import math, unittest
from mcp_server.openplugin.native_insert_walk import gait_metrics, choose_import, choose_import

def samples(mode):
    rows=[]
    for i in range(28):
        a=i*math.pi/5
        yd=i*4
        rows.append({"Hip":[0,yd,100],"L_Foot":[-7,yd+(22*math.sin(a) if mode=="walk" else 0),7+(12*max(0,math.cos(a)) if mode=="walk" else 1.5*math.sin(a))],
                     "R_Foot":[7,yd+(-22*math.sin(a) if mode=="walk" else 0),7+(12*max(0,-math.cos(a)) if mode=="walk" else 1.5*math.sin(a))]})
    return rows

class GaitTests(unittest.TestCase):
    def test_root_slide_does_not_qualify(self):
        result=gait_metrics(samples("slide"))
        self.assertGreater(result["hip_travel_cm"],80)
        self.assertFalse(result["qualified"])
    def test_alternating_steps_qualify(self):
        result=gait_metrics(samples("walk"))
        self.assertTrue(result["qualified"])
        self.assertLess(result["forward_gap_cm"][0],-20)
        self.assertGreater(result["forward_gap_cm"][1],20)
    def test_same_direction_shuffle_is_not_a_step(self):
        rows=samples("walk")
        for r in rows: r["R_Foot"][1:]=r["L_Foot"][1:]
        self.assertFalse(gait_metrics(rows)["qualified"])


    def test_rejects_walk_that_loses_gait_after_retime(self):
        failed={"actor":"extra","route":"File import","raw":{"qualified":True},"retimed":{"qualified":False}}
        with self.assertRaises(ValueError):
            choose_import([failed],"extra")

    def test_prefers_direct_import_when_both_preserve_gait(self):
        good={"actor":"extra","route":"LoadMotion","raw":{"qualified":True},"retimed":{"qualified":True}}
        direct=dict(good,route="File import")
        self.assertIs(choose_import([good,direct],"extra"),direct)

    def test_direct_route_only_for_planned_travel(self):
        from mcp_server.openplugin.story_panel import body_motion_file_route, import_body_motion
        from types import SimpleNamespace
        from unittest.mock import Mock
        shot={"acting":[{"actor":"A","body_mode":"motion","travel":True},{"actor":"B","body_mode":"pose","travel":False}]}
        self.assertTrue(body_motion_file_route(shot,"A"))
        self.assertFalse(body_motion_file_route(shot,"B"))
        actor=SimpleNamespace(GetID=lambda: 5)
        other=SimpleNamespace(GetID=lambda: 7)
        selected=[other]
        scene=SimpleNamespace(GetSelectedObjects=lambda: list(selected),ClearSelectObjects=selected.clear,SelectObject=selected.append)
        files=Mock()
        files.LoadFile.side_effect=lambda path: self.assertEqual(selected,[actor])
        import_body_motion(SimpleNamespace(RFileIO=files),scene,"walk.rlmotion",0,actor,True)
        self.assertEqual(selected,[other])
        files.LoadFile.assert_called_once_with("walk.rlmotion")
        files.LoadMotion.assert_not_called()
