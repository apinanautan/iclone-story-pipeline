import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts import workspace_portable_tools as portable
from scripts import workspace_tool_catalog as catalog

ROOT = Path(__file__).resolve().parents[1]


class PortableTools(unittest.TestCase):
    def test_snapshot_is_portable_and_complete(self):
        routes = portable.manifest(ROOT)["tools"]
        self.assertEqual(200, len({r["id"] for r in routes}))
        self.assertTrue(all(dep in portable.PROVIDERS for r in routes for dep in r["requires"]))
        for r in routes:
            self.assertNotIn("\\", r.get("relative", ""))
            self.assertNotIn("..", Path(r.get("relative", "")).parts)
            self.assertNotIn("Apinan", json.dumps(r))
            if r["provider"] == "hub":
                self.assertTrue((ROOT / r["relative"]).is_file(), r["id"])

    def test_clean_machine_lists_even_missing_tools_and_links(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.dict(os.environ, {"LOCALAPPDATA": str(root/"local"), "APPDATA": str(root/"app"),
                "STUDIO_HUB_CC5_ROOT": str(root/"missing-kit"),
                "STUDIO_HUB_FORMFRAME_ROOT": str(root/"missing-form"), "ANGELO_EXE": str(root/"no.exe")}):
                rows = {r["id"]: r for r in catalog.index(ROOT, {}, None, root/"no-dino")}
        self.assertEqual(200, sum("installation" in r for r in rows.values()))
        self.assertIn("https://openfashion-labs", portable.setup_text(rows["ac9-cloth"]))
        self.assertTrue(rows["ac9-cloth"]["installation"]["install_url"].endswith("/install/"))
        self.assertNotIn("RGBMoCap", rows["mcp:story:central_work_standard"]["command"])
        self.assertIn("ต้องมีแพ็ก", portable.setup_text(rows["cc5-repair"]))
        self.assertIn("not-found", [d["status"] for d in rows["formframe"]["installation"]["dependencies"]])
        self.assertEqual("", rows["cc5-repair"]["command"])
        self.assertIn("/blob/065849f", rows["cc5-preview"]["installation"]["source_url"])
        self.assertIn("rgb-mocap", [d["id"] for d in rows["mcp:story:rgb_mocap"]["installation"]["dependencies"]])

    def test_paths_and_availability_refresh_without_running_tools(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            mock_app = root/"test app"
            mock_app.mkdir()
            with patch.dict(os.environ, {"ANGELO_EXE": str(mock_app/"Angelo.exe"),
                    "STUDIO_HUB_CC5_ROOT": str(root/"other kit"), "APPDATA": str(root/"roaming")}):
                live = dict(id="ac9-cloth", command="py -3 scripts/AC9.py --help")
                rows = {r["id"]: r for r in portable.augment([live], ROOT, root)}
                self.assertEqual(rows["ac9-cloth"]["command"], live["command"])
                deps = {d["id"]: d for d in rows["ac9-cloth"]["installation"]["dependencies"]}
                self.assertEqual(deps["angelo"]["status"], "not-found")
                (mock_app/"Angelo.exe").write_bytes(b"placeholder, not executable")
                rows = {r["id"]: r for r in portable.augment([live], ROOT, root)}
                deps = {d["id"]: d for d in rows["ac9-cloth"]["installation"]["dependencies"]}
                self.assertEqual(deps["angelo"]["status"], "file-found")
                self.assertEqual(deps["ac9"]["status"], "not-found")
                self.assertEqual(Path(rows["cc5-preview"]["source"]).parent, root/"other kit")

    def test_ac9_setup_is_read_only_and_missing_kit_explained(self):
        import subprocess
        import sys
        env = dict(os.environ, PYTHONUTF8="1", STUDIO_HUB_CC5_ROOT=str(ROOT / ".not-installed"))
        command = [sys.executable, str(ROOT / "scripts/AC9.py")]
        setup = subprocess.run(command + ["setup"], capture_output=True, encoding="utf-8", env=env)
        self.assertEqual(setup.returncode, 0)
        self.assertIn("Install Runtime", setup.stdout)
        self.assertIn("T-pose", setup.stdout)
        missing = subprocess.run(command + ["checklist"], capture_output=True, encoding="utf-8", env=env)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("ไม่พบ Ai-CC5 Preview", missing.stdout + missing.stderr)
        self.assertNotIn("WinError", missing.stdout + missing.stderr)

    def test_catalog_does_not_guess_source_for_unpublished_files(self):
        rows = portable.augment([], ROOT, ROOT/".no-dino")
        blocked = [r for r in rows if r["installation"]["source_note"]]
        self.assertEqual(len(blocked),39)
        self.assertTrue(all(not r["installation"]["source_url"] and not r["command"] for r in blocked))


if __name__ == "__main__":
    unittest.main()
