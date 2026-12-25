
"""Test the native panel's orientation view without loading iClone or Qt."""
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("story_panel_orientation", ROOT / "mcp_server/openplugin/story_panel.py")
PANEL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PANEL)

class StoryPanelOrientationTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        (self.repo / "parts").mkdir()
        self.add_part("เมื่อกรรมตามทัน", "1", "ในหมูบ้าน+บ้านยายติ๋ม.iProject", "ท่อน1.iProject")

    def add_part(self, story, part, source, target):
        path = self.repo / "parts" / f"{story}_{part}.json"
        path.write_text(json.dumps({
            "story": story,
            "part": part,
            "from": "{DRIVE}/เมื่อกรรมตามทัน/ฉาก/" + source,
            "project": "{SAVE}/เมื่อกรรมตามทัน/" + target,
        }, ensure_ascii=False), encoding="utf-8-sig")

    def test_live_source_is_not_mistaken_for_saved_part(self):
        status = PANEL.native_scene_context(
            self.repo, "iClone 8 - ในหมูบ้าน+บ้านยายติ๋ม.iProject *")
        self.assertEqual(status["alignment"], "source_scene_only")
        self.assertTrue(status["scene_modified"])
        self.assertEqual(status["expected_project_name"], "ท่อน1.iProject")

    def test_part_total_comes_from_matching_story_manifest(self):
        (self.repo / "stories").mkdir()
        (self.repo / "stories" / "เมื่อกรรมตามทัน.json").write_text(
            json.dumps({"parts": [{"n": str(n)} for n in range(1, 9)]}), encoding="utf-8")
        status = PANEL.native_scene_context(self.repo, "iClone 8 - ท่อน1.iProject")
        self.assertEqual(status["part_number"], "1")
        self.assertEqual(status["planned_parts"], 8)
        unknown = PANEL.native_scene_context(self.repo, "iClone 8 - another.iProject")
        self.assertIsNone(unknown["planned_parts"])

    def test_standard_navigation_does_not_switch_or_change_work(self):
        obj = object.__new__(PANEL.Panel)
        obj.steps = Mock()
        obj.steps.currentRow.return_value = 0
        obj._browse_standard(-1)
        obj.steps.setCurrentRow.assert_not_called()
        obj._browse_standard(1)
        obj.steps.setCurrentRow.assert_called_once_with(1)

    def test_opened_part_title_is_not_a_completed_stage(self):
        status = PANEL.native_scene_context(self.repo, "iClone 8 - ท่อน1.iProject")
        self.assertEqual(status["alignment"], "part_title_matches")
        self.assertIn("ยังไม่ได้ยืนยัน", status["detail"])
        self.assertNotIn("preview_step", status)

    def test_duplicate_target_in_two_stories_remains_ambiguous(self):
        self.add_part("นิทานอีกเรื่อง", "1.1", "another.iProject", "ท่อน1.iProject")
        status = PANEL.native_scene_context(self.repo, "iClone 8 - ท่อน1.iProject")
        self.assertEqual(status["alignment"], "ambiguous")
        self.assertEqual(status["candidate_count"], 2)
        self.assertEqual(status["part_number"], "")

    def test_standards_are_ordered_read_only_and_no_legacy_tools_advertised(self):
        info = PANEL.capabilities_manifest(self.repo)
        rows = info["workflow_standard"]
        self.assertEqual([row["number"] for row in rows], list(range(1, 10)))
        self.assertEqual([row["id"] for row in rows],
                         ["plan", "cast", "sound", "motion", "lip", "props", "camera_light", "review", "delivery"])
        self.assertTrue(all(row["status"] == "not_verified" and row["evidence"] for row in rows))
        self.assertEqual(info["mcp_tools"], ["plugin_capabilities", "skill_info", "central_work_standard", "rgb_mocap", "scene_command", "snap_current"])
        self.assertFalse(hasattr(PANEL.Panel, "run_do"))
        self.assertFalse(hasattr(PANEL.Panel, "choose_part"))

    def test_open_and_refresh_only_read_native_snapshot(self):
        obj = object.__new__(PANEL.Panel)
        obj._publish_live_state, obj._set_status, obj.show_sidebar, obj.tabs = Mock(), Mock(), Mock(), Mock()
        obj.open_overview()
        obj.show_sidebar.assert_called_once()
        obj.tabs.setCurrentIndex.assert_called_once_with(0)
        obj._publish_live_state.assert_called_once_with(force=True)
        self.assertIn("ไม่ได้เปลี่ยนงานหรือคิว", obj._set_status.call_args[0][0])

    def test_render_standard_keeps_human_approval(self):
        render = PANEL.STANDARD_GROUPS[-1]
        self.assertIn("อนุมัติ", render["standard"])
        self.assertIn("1920×1080 / 60 fps", render["evidence"])

    def test_live_qt_menu_does_not_consult_stale_registry(self):
        class MenuBar:
            def actions(self):
                return [item]
        submenu = SimpleNamespace(actions=lambda: [])
        item = SimpleNamespace(text=lambda: "&Plugins", menu=lambda: submenu)
        main = SimpleNamespace(menuWidget=lambda: MenuBar())
        find = Mock(side_effect=RuntimeError("deleted action"))
        rlpy = SimpleNamespace(RUi=SimpleNamespace(GetMainWindow=lambda: 1, FindMenu=find))
        menu, old = PANEL._plugins_menu(rlpy, SimpleNamespace(QMenuBar=MenuBar, QMainWindow=object),
                                        lambda handle, kind: main)
        self.assertIs(menu, submenu)
        self.assertIsNone(old)
        find.assert_not_called()

    def test_plugin_has_one_flat_entry_and_preserves_other_plugins(self):
        class Action:
            def __init__(self, text, host=None):
                self.text = text
                self._name = ""
                self.triggered = SimpleNamespace(connect=lambda fn: setattr(self, "invoke", fn))

            def objectName(self):
                return self._name

            def setObjectName(self, value):
                self._name = value

            def deleteLater(self):
                pass

        class Host:
            def __init__(self, actions):
                self.items = actions

            def actions(self):
                return self.items.copy()

            def insertAction(self, before, action):
                self.items.insert(self.items.index(before), action)

            def removeAction(self, action):
                self.items.remove(action)

            def addAction(self, action):
                self.items.append(action)

        motion_live, legacy, other = Action("Motion LIVE"), Action("Story Pipeline"), Action("Other")
        host = Host([motion_live, legacy, other])
        on_open = Mock()
        first = PANEL._insert_plugin_entry(host, SimpleNamespace(QAction=Action), on_open, legacy)
        self.assertEqual(host.items, [motion_live, first, other])
        first.invoke()
        on_open.assert_called_once()
        second = PANEL._insert_plugin_entry(host, SimpleNamespace(QAction=Action), on_open)
        self.assertEqual(host.items, [motion_live, second, other])
        self.assertEqual(second.text, "Story Pipeline")

