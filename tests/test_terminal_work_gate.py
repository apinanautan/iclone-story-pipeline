import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location("server",Path(__file__).resolve().parents[1]/"mcp_server/server.py")
server=importlib.util.module_from_spec(spec);spec.loader.exec_module(server)

class Gate(unittest.TestCase):
    def test_central_required_and_exact_scope(self):
        w={"story":"Story","part":1,"shot":"C1"}
        e={"op":"pose_adjust_keys","actor":"A","scope":[20,30]}
        r={"story":"Story","part":1,"scope":{"shot":"C1"},"native_ready_for_work":True,"requested_step_allowed":True,"allowed_step":4,
           "live":{"title":"iClone 8 - Part.iProject *","missing_planned_actors":[]},"storyboard":{"ready":True,"cards":[{"id":"C1","frames":[10,40],"execution":{"actors":[{"actor":"A"}],"camera":{"name":"C1"}}}]}}
        with patch.object(server,"central_work_standard",return_value=json.dumps(r)) as central:
            with self.assertRaisesRegex(ValueError,"require workflow"):server._terminal_work_gate(None,"iClone 8 - Part.iProject",[e])
            central.assert_not_called()
            result=server._terminal_work_gate(w,"iClone 8 - Part.iProject",[e])
            self.assertFalse(result["qa_pass"])
            self.assertEqual(result["next_review"]["args"]["action"],"repair_check")
            central.assert_called_once_with("Story",1,step=4,action="resume",shot="C1",detail=True)
            for bad in (dict(e,scope=[0,30]),dict(e,actor="B")):
                with self.assertRaises(ValueError):server._terminal_work_gate(w,"iClone 8 - Part.iProject",[bad])
            with self.assertRaises(RuntimeError):server._terminal_work_gate(w,"Wrong",[e])
            with self.assertRaises(ValueError):server._terminal_work_gate(w,"iClone 8 - Part.iProject",[e,{"op":"camera_set_keys","camera":"C1","scope":[20,30]}])
            r["storyboard"]["ready"]=False;central.return_value=json.dumps(r)
            with self.assertRaisesRegex(RuntimeError,"Central worksheet blocked"):server._terminal_work_gate(w,"iClone 8 - Part.iProject",[e])
    def test_manual_camera_and_pose_need_no_board_or_step(self):
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        bs=importlib.util.spec_from_file_location("actual_manual_bridge",Path(server.ROOT)/"mcp_server/openplugin/story_command_bridge.py")
        b=importlib.util.module_from_spec(bs);bs.loader.exec_module(b)
        title="iClone 8 - Part5.3.iProject *"
        requests=[
            {"op":"camera_create","camera":"Camera_1","scope":[1370,1400],
             "keys":[{"frame":1370,"position_cm":[0,-250,160],"look_at_cm":[0,0,150],"focal_mm":50}]},
            {"op":"camera_set_keys","camera":"Camera_1","object_id":"13","scope":[1370,1430],
             "keys":[{"frame":1370,"focal_mm":50},{"frame":1430,"focal_mm":60}]},
            {"op":"pose_set_keys","actor":"Sunee","object_id":"42","clip_index":0,"clip_frames":[1300,1500],"scope":[1370,1430],
             "keys":[{"frame":1370,"bone":"CC_Base_Head","rotation_deg":{"Z":8}}]},
        ]
        for e in requests:
            with self.subTest(op=e["op"]):
                probe={"status":"ok","data":{"key_spacing_guard":{"seconds":b.KEY_GAP_SECONDS,"minimum_frames":6}}}
                exchange=Mock(side_effect=[probe,{"status":"ok","dry_run":False,"applied":[{"op":e["op"]}]}])
                fake=NS(VERSION=b.VERSION,KEY_GAP_SECONDS=b.KEY_GAP_SECONDS,validate=b.validate,
                        validate_edit_spacing=b.validate_edit_spacing,KeyframeSpacingError=b.KeyframeSpacingError,exchange=exchange)
                dummy=NS(loader=NS(exec_module=Mock()))
                with patch.object(server,"_manual_goal_status",return_value={"status":"no_goal"}), \
                     patch.object(server,"central_work_standard") as central, \
                     patch("importlib.util.spec_from_file_location",return_value=dummy), \
                     patch("importlib.util.module_from_spec",return_value=fake):
                    result=json.loads(server.scene_command(title,edits=[e],dry_run=False,workflow={"mode":"manual"}))
                self.assertEqual(result["status"],"ok")
                self.assertFalse(result["qa_pass"])
                self.assertFalse(result["manual_edit"]["worksheet_step_required"])
                self.assertFalse(result["manual_edit"]["production_advanced"])
                self.assertNotIn("central_worksheet",result)
                central.assert_not_called()
                self.assertEqual(exchange.call_args.args,(title,[],3000,[e],False))

    def test_manual_preserves_existing_single_writer_and_native_guard(self):
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        with patch.object(server,"_manual_goal_status",return_value={"status":"in_flight","lease":{"round":1}}):
            with self.assertRaisesRegex(RuntimeError,"owns execution"):
                server._manual_edit_scope({"mode":"manual"},"Part5.3.iProject")
        with self.assertRaises(ValueError):
            server._manual_edit_scope({"mode":"manual","owner_approved":True},"Part5.3.iProject")
        fake=NS(VERSION=1,KEY_GAP_SECONDS=.10,validate=Mock(),exchange=Mock(return_value={"status":"unresolved"}),
                KeyframeSpacingError=type("Spacing",(ValueError,),{}))
        dummy=NS(loader=NS(exec_module=Mock()))
        with patch.object(server,"_manual_goal_status",return_value={"status":"no_goal"}), \
             patch.object(server,"central_work_standard") as central, \
             patch("importlib.util.spec_from_file_location",return_value=dummy), \
             patch("importlib.util.module_from_spec",return_value=fake):
            result=json.loads(server.scene_command("Part5.3.iProject",edits=[{"op":"camera_set_keys"}],dry_run=False,workflow={"mode":"manual"}))
        self.assertEqual(result["status"],"blocked")
        self.assertEqual(result["applied"],[])
        central.assert_not_called()
        fake.exchange.assert_called_once_with("Part5.3.iProject",["key_spacing_guard"],3000)

    def test_mcp_write_without_workflow_blocked_before_exchange(self):
        e={"op":"camera_create","camera":"C1","scope":[0,30],"keys":[{"frame":0,"position_cm":[0,-250,160],"look_at_cm":[0,0,150],"focal_mm":50}]}
        with self.assertRaisesRegex(ValueError,"require workflow"):server.scene_command("iClone 8 - Test.iProject",edits=[e],dry_run=False)
    def test_bad_spacing_blocked_before_authorization_and_exchange(self):
        e={"op":"camera_set_keys","camera":"C1","object_id":"13","scope":[0,30],
           "keys":[{"frame":0,"focal_mm":24},{"frame":1,"focal_mm":50}]}
        with patch.object(server,"_terminal_work_gate") as gate:
            r=json.loads(server.scene_command("iClone 8 - Test.iProject",edits=[e],dry_run=False))
        gate.assert_not_called()
        self.assertEqual(r["status"],"blocked")
        self.assertEqual(r["applied"],[])
        self.assertIn("KEYFRAME_SPACING",r["error"])

    def test_old_panel_dirty_never_receives_native_write(self):
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        exchange=Mock(return_value={"status":"unresolved"})
        fake=NS(VERSION=1,KEY_GAP_SECONDS=.10,validate=Mock(),exchange=exchange,
                KeyframeSpacingError=type("Spacing", (ValueError,), {}))
        spec=NS(loader=NS(exec_module=Mock()))
        live={"live":{"status":"blocked","issues":["Save progress before panel reload"]}}
        w={"story":"Story","part":1,"shot":"C1"}
        e={"op":"camera_set_keys","camera":"C1","object_id":"13","scope":[0,30],
           "keys":[{"frame":10,"focal_mm":24}]}
        with patch.object(server,"_terminal_work_gate",return_value={"step":7}), \
             patch.object(server,"central_work_standard",return_value=json.dumps(live)) as reload, \
             patch("importlib.util.spec_from_file_location",return_value=spec), \
             patch("importlib.util.module_from_spec",return_value=fake):
            r=json.loads(server.scene_command("iClone 8 - Test.iProject *",edits=[e],dry_run=False,workflow=w))
        self.assertEqual(r["status"],"blocked")
        self.assertEqual(r["applied"],[])
        exchange.assert_called_once_with("iClone 8 - Test.iProject *",["key_spacing_guard"],3000)
        reload.assert_called_once_with("Story",1,action="reload_story_tools")

