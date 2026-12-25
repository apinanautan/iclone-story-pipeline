"""Offline tests for the Ai-iclone MCP server (no iClone, no real step runs)."""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "mcp_server" / "server.py"
spec = importlib.util.spec_from_file_location("icmcp", SCRIPT)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class McpTests(unittest.TestCase):
    def call(self, fn, *a, **k):
        with patch.object(m, "_run", side_effect=lambda *x: list(x)) as r:
            return fn(*a, **k)

    def test_tools_map_to_ai_iclone(self):
        self.assertEqual(self.call(m.status), ["status"])
        self.assertEqual(self.call(m.set_range, "1:05-2:10"), ["range", "1:05-2:10"])

    def test_legacy_execution_stays_retired(self):
        with patch.object(m, "_run") as old_runner, patch.object(m, "central_work_standard", return_value="worksheet") as central:
            for options in ({}, {"dry":True}, {"retry":True}):
                self.assertTrue(m.do_next_step(**options).startswith("STOP:"))
            self.assertTrue(m.approve("owner words").startswith("STOP:"))
            self.assertTrue(m.use_part("Film").startswith("STOP:"))
            self.assertEqual(m.use_part("Film", "3"), "worksheet")
            central.assert_called_once_with("Film", 3, action="start")
            old_runner.assert_not_called()

    def test_approve_needs_user_words(self):
        for bad in ("", "   "):
            with self.assertRaises(ValueError):
                self.call(m.approve, bad)

    def test_no_part_specific_or_code_tools(self):
        names = [t.__name__ for t in m.TOOLS]
        self.assertFalse([n for n in names if "part2" in n or "python" in n or "script" in n])
        self.assertEqual(len(names),len(set(names)))
        self.assertEqual(set(names),{"log","status","steps","rules","do_next_step","use_part","new_story","set_range","approve","clean_temp_files","version","plugin_capabilities","central_work_standard","rgb_mocap","scene_command","skill_info","snap_current","studio_tool_select","studio_tool_pick","studio_shortcuts","angelo_render","storyboard_sketch_generate"})
        self.assertIn("central_work_standard", names)
        self.assertIn("snap_current", names)

    def test_real_status_runs(self):   # read-only: really runs scripts/ai_iclone.py status
        out = m.status()
        self.assertIn("[Ai-iclone exit", out)
        self.assertNotIn("Traceback", out)

    def test_plugin_capabilities_returns_manifest_json(self):
        import json
        data = json.loads(m.plugin_capabilities())
        self.assertEqual(data["plugin"]["bridge_name"], "iCloneStoryBridge")
        self.assertTrue(data["capabilities"])
        self.assertIn("plugin_capabilities", data["mcp_tools"])
        self.assertTrue(data["guardrails"])


if __name__ == "__main__":
    unittest.main()
