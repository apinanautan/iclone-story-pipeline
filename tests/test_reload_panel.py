from pathlib import Path
import tempfile,json,unittest
from mcp_server.openplugin.reload_panel import panel_directory

class ReloadSourceTests(unittest.TestCase):
    def test_actual_checkout_wins_over_stale_config(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);own=root/"actual/mcp_server/openplugin";own.mkdir(parents=True)
            (own/"story_panel.py").write_text("# source")
            (root/"paths.json").write_text(json.dumps({"REPO":str(root/"old")}))
            self.assertEqual(panel_directory(root,own/"reload_panel.py"),own)
    def test_installed_helper_uses_configured_repo(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);repo=root/"project"
            (root/"paths.json").write_text(json.dumps({"REPO":str(repo)}))
            self.assertEqual(panel_directory(root,root/"installed/reload_panel.py"),repo/"mcp_server/openplugin")
    def test_own_directory_without_panel_uses_config(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);own=root/"actual/mcp_server/openplugin";own.mkdir(parents=True)
            (root/"paths.json").write_text(json.dumps({"REPO":str(root/"fallback")}))
            self.assertEqual(panel_directory(root,own/"reload_panel.py"),root/"fallback/mcp_server/openplugin")
