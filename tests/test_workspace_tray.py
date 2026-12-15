import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
import os,uuid,tempfile
from pathlib import Path
from scripts import workspace_tray as m

class TrayTests(unittest.TestCase):
    def test_instance_signal_and_release(self):
        if os.name!="nt":self.skipTest("Windows")
        name="Local\\StudioHub.Test."+uuid.uuid4().hex
        a=m.Instance(name);b=m.Instance(name)
        try:
            self.assertTrue(a.primary);self.assertFalse(b.primary)
            self.assertFalse(a.show_requested())
            b.signal()
            self.assertTrue(a.show_requested());self.assertFalse(a.show_requested())
        finally:b.close();a.close()
        c=m.Instance(name)
        try:self.assertTrue(c.primary)
        finally:c.close()

    def test_startup_shortcut_can_be_disabled_and_preserves_foreign_link(self):
        if os.name!="nt":self.skipTest("Windows")
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            s=m.StartupShortcut(root,folder=tmp,command=[str(m.pythonw()),str(root/"scripts/live_workspace.py"),"--tray"])
            self.assertFalse(s.enabled());s.enable()
            self.assertTrue(s.enabled())
            self.assertTrue(s._open().IconLocation.lower().endswith("studio_byte.ico,0"))
            s.disable();self.assertFalse(s.path.exists())
            s.path.write_bytes(b"foreign")
            with self.assertRaises(Exception):s.disable()
            self.assertEqual(s.path.read_bytes(),b"foreign")

    def test_hide_show_and_real_exit_guard(self):
        from PIL import Image
        import threading
        root=Path(__file__).resolve().parents[1]
        app=Mock()
        app.closed=False
        app.mascot_on_screen.get.return_value=True
        app.state.return_value="normal"
        instance=Mock();instance.show_requested.return_value=False
        icon=Mock();icon.visible=False
        icon.run_detached.side_effect=lambda setup:setup(icon)
        c=m.Controller(app,instance,root/"scripts"/m.ICON_NAME,icon_factory=lambda *a:icon)
        self.assertTrue(c.ready.is_set())
        c.hide()
        app.withdraw.assert_called_once()
        app.mascot_on_screen.set.assert_called_once_with(True)
        app.toggle_screen_mascot.assert_called_once()
        app.agent_presence.set_floating.assert_not_called()
        app.close.assert_not_called()
        c.show();app.deiconify.assert_called_once()
        app.toggle_screen_mascot.assert_called_once()
        c._exit(True)
        self.assertFalse(c.restart);self.assertFalse(c.stopped)
        app.close.side_effect=lambda:setattr(app,"closed",True)
        c._exit(True)
        self.assertTrue(c.restart);self.assertTrue(c.stopped);icon.stop.assert_called_once()

    def test_duplicate_launch_does_not_construct_new_gui(self):
        instance=Mock();instance.primary=False
        factory=Mock()
        with patch.object(m,"Instance",return_value=instance):
            m.run_workspace(factory,Path.cwd())
            m.run_workspace(factory,Path.cwd(),hidden=True)
        factory.assert_not_called();instance.signal.assert_called_once()

    def test_dismissing_floating_mascot_returns_to_hub_only_in_tray(self):
        from scripts.live_workspace import Workspace
        app=Mock();app.tray_controller.hidden=True
        Workspace.screen_mascot_closed(app)
        app.mascot_on_screen.set.assert_called_once_with(False)
        app.tray_controller.show.assert_called_once()
        app.tray_controller.hidden=False
        Workspace.screen_mascot_closed(app)
        app.tray_controller.show.assert_called_once()
