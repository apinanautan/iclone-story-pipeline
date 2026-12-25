import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("openplugin_panel", ROOT / "mcp_server/openplugin/story_panel.py")
panel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(panel)


class StoryPanelTest(unittest.TestCase):
    def options(self, ticks=100, width=1920, height=1080):
        return NS(kCommon=NS(nOutputSizeWidth=width, nOutputSizeHeight=height,
                             kFps=NS(TickPerFrame=lambda: ticks)))

    def test_retired_python_live_is_not_exposed(self):
        self.assertFalse(hasattr(panel, "live_python_result"))
        self.assertFalse(hasattr(panel.Panel, "run_live_python"))
        self.assertFalse(any(x["id"]=="python_live_console" for x in panel.CAPABILITY_SPECS))
        self.assertIn("skill_info",panel.capabilities_manifest()["mcp_tools"])


    def test_quick_spans_and_projected_focus(self):
        self.assertEqual(panel.quick_cut_spans([("C1",0),("C2",100)],199),[("C1",0,99),("C2",100,199)])
        for cuts in ([("C1",1)],[("C1",0),("C2",0)]):
            with self.assertRaises(ValueError):panel.quick_cut_spans(cuts,199)
        self.assertAlmostEqual(panel.quick_depth([0,0,0],[0,0,0,1],[3,4,-80]),80)
        self.assertEqual(panel.quick_focus_values([80,86],False),(83,24))
        self.assertEqual(panel.quick_focus_values([180,220],True),(200,76))
        with self.assertRaises(ValueError):panel.quick_focus_values([-10])

    def test_rgb_mocap_status_path_and_no_implicit_inference(self):
        import tempfile
        from unittest.mock import patch
        spec=importlib.util.spec_from_file_location("rgb_tools_test",ROOT/"mcp_server/rgb_mocap_tools.py")
        rgb=importlib.util.module_from_spec(spec);spec.loader.exec_module(rgb)
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);(base/"projects").mkdir()
            with patch.object(rgb.subprocess,"run") as worker:
                info=rgb.execute(root=base)
                self.assertFalse(info["installed"])
                worker.assert_not_called()
                with self.assertRaises(ValueError):rgb.project_path(base,"../outside")
                self.assertEqual(rgb.project_path(base,"test"),base/"projects"/"test")
                with self.assertRaises(RuntimeError):rgb.execute("prepare",root=base)
            self.assertTrue(any(x["id"]=="rgb_mocap" for x in panel.CAPABILITY_SPECS))

    def test_motion_plan_does_not_touch_neighbour_shots(self):
        rows=[(0,100,"before"),(100,200,"old"),(200,300,"after")]
        self.assertEqual(panel.quick_motion_plan(rows,100,199,90),.9)
        self.assertEqual(panel.quick_motion_plan([(0,100,"before")],100,199,130),1.0)
        pos,q=panel.quick_light_pose([200,0,150],[0,0,140])
        self.assertAlmostEqual(sum(x*x for x in q),1)
        self.assertGreater(pos[0],100)
        for raw in (101,40):
            with self.assertRaises(ValueError):panel.quick_motion_plan(rows,100,199,raw)
        with self.assertRaises(ValueError):panel.quick_motion_plan([(90,180,"cross")],100,199,95)

    def test_render_profile_blocks_30fps_and_wrong_resolution(self):
        self.assertEqual(panel.render_profile(self.options()), (1920, 1080, 60))
        for opts in (self.options(ticks=200), self.options(width=1280, height=720)):
            with self.assertRaisesRegex(ValueError, "60 fps"):
                panel.render_profile(opts)

    def test_native_numeric_fps_and_preset_without_downgrading(self):
        for raw in ("60", "60.0", "60 FPS",60):
            opt=self.options();opt.kCommon.kFps=raw
            self.assertEqual(panel.render_profile(opt),(1920,1080,60))
        opts=self.options(ticks=200,width=1280,height=720)
        opts.strFormat="mp4";opts.bAlphaOnly=False
        class Combo:
            def __init__(self,name,values,update):
                self.name=name;self.values=values;self.index=0;self.update=update
            def objectName(self):return self.name
            def isVisible(self):return True
            def findText(self,v):return self.values.index(v) if v in self.values else -1
            def currentIndex(self):return self.index
            def setCurrentIndex(self,i):self.index=i;self.update(self.values[i])
        controls=[
            Combo("qtVideoFormatComboBox",["MP4"],lambda v:None),
            Combo("qtFrameSizeComboBox",["HD 720p (1280x720)","HD 1080p (1920x1080)"],
                  lambda v:(setattr(opts.kCommon,"nOutputSizeWidth",1920),setattr(opts.kCommon,"nOutputSizeHeight",1080))),
            Combo("qtFpsComboBox",["30","60"],lambda v:setattr(opts.kCommon,"kFps",v))]
        gl=Mock();gl.GetRenderExportVideoParameter.return_value=opts
        window=NS(findChildren=lambda t:controls)
        W=NS(QComboBox=object,QApplication=NS(processEvents=lambda:None))
        out=panel.prepare_render_preset(gl,window,W)
        self.assertEqual(panel.render_profile(out),(1920,1080,60))
        gl.RenderVideo.assert_not_called()

    def test_render_button_does_not_begin_on_30fps(self):
        p = object.__new__(panel.Panel)
        p.proc = None
        p.b_render, p.state, p.log = Mock(), Mock(), Mock()
        p.QtWidgets = NS(QMessageBox=Mock())
        p.dock = Mock()
        gl = Mock()
        gl.IsPlaying.return_value = False
        gl.GetRenderExportVideoParameter.return_value = self.options(ticks=200)
        gl.GetRenderExportVideoParameter.return_value.strFormat = "MP4"
        gl.GetRenderExportVideoParameter.return_value.bAlphaOnly = False
        with patch.dict(sys.modules, {"RLPy": NS(RGlobal=gl)}):
            p.render_live_video()
        gl.RenderVideo.assert_not_called()
        self.assertIn("30 fps", p.state.setText.call_args[0][0])

    def test_export_validation(self):
        def data(**custom):
            return {"streams": [dict({"codec_type":"video", "width":1920, "height":1080,
                                      "nb_frames":"1675", "avg_frame_rate":"60/1"}, **custom),
                                {"codec_type":"audio", "duration":"27.904"}]}
        panel.check_render_metadata(data(), 1920, 1080, 60, 1675)
        bad = [data(avg_frame_rate="30/1"), data(nb_frames="838"), data(width=1280),
               {"streams": data()["streams"][:1]},
               {"streams":[data()["streams"][0], {"codec_type":"audio","duration":"13"}]}]
        for item in bad:
            with self.assertRaises(ValueError):
                panel.check_render_metadata(item, 1920, 1080, 60, 1675)

    def test_dialogue_form_refreshes_and_drops_old_scene_inputs(self):
        p = object.__new__(panel.Panel)
        p.main_window, p.lip_actor, p.lip_audio, p.lip_text = (Mock(), Mock(), Mock(), Mock())
        p.main_window.windowTitle.side_effect = ["5.3.iProject", "5.3.iProject *", "6.iProject"]
        p.lip_actor.currentText.return_value = "ขุนเสียม"
        def avatars(*names):
            return [NS(GetName=lambda name=name: name) for name in names]
        scene = Mock()
        scene.GetAvatars.side_effect = [avatars("ขุนเสียม"), avatars("ขุนเสียม"), avatars("พ่อ", "เด็ก")]
        with patch.dict(sys.modules, {"RLPy": NS(RScene=scene)}):
            for _ in range(3):
                p.refresh_lip_scene()
        self.assertEqual(p.lip_actor.addItems.call_count, 2)
        self.assertEqual(p.lip_actor.addItems.call_args[0][0], ("พ่อ", "เด็ก"))
        p.lip_audio.clear.assert_called_once()
        p.lip_text.clear.assert_called_once()

    def test_capabilities_manifest_exposes_features_and_formats_cleanly(self):
        manifest = panel.capabilities_manifest(ROOT)
        self.assertEqual(manifest["plugin"]["name"], "Story Pipeline")
        self.assertEqual(manifest["plugin"]["version"], panel.PLUGIN_VERSION)
        cap_ids = {c["id"] for c in manifest["capabilities"]}
        for required in (
            "pipeline_do", "sound_inspect", "sound_import", "camera_switch",
            "object_transform", "camera_home_offset", "lip_sync_thai",
            "render_mp4", "ai_capabilities_bridge",
        ):
            self.assertIn(required, cap_ids)
        self.assertIn("plugin_capabilities", manifest["mcp_tools"])
        text = panel.format_capabilities_text(manifest)
        self.assertIn("สิ่งที่ปลั๊กอินทำได้", text)
        self.assertIn("MCP Tools", text)

    def test_watcher_status_rejects_stale_non_iclone_pid(self):
        with patch.object(panel, "_pid_running", return_value=False):
            st = panel.watcher_status()
            self.assertFalse(st["watcher_ready"])

if __name__ == "__main__":
    unittest.main()

