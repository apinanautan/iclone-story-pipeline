"""Reload the existing iClone Story Pipeline panel without restarting the watcher."""
import importlib
import json
import os
import sys
from pathlib import Path

rl_plugin_info = {"ap": "iClone", "ap_version": "8.0"}

def panel_directory(jobs, source_file=None):
    # A reload invoked from the actual checkout must not depend on a stale
    # watcher paths.json. Keep the loaded module origin guard in run_script.
    own = Path(source_file or __file__).resolve().parent
    if own.name == "openplugin" and own.parent.name == "mcp_server" and (own / "story_panel.py").is_file():
        return own
    repo = Path(json.loads((Path(jobs) / "paths.json").read_text(encoding="utf-8-sig"))["REPO"])
    return repo / "mcp_server" / "openplugin"


def run_script():
    jobs = Path(os.environ["LOCALAPPDATA"]) / "Tidmunz Studio" / "snapgen_data" / "ic8_jobs"
    panel_dir = panel_directory(jobs)
    if not (panel_dir / "story_panel.py").is_file():
        raise RuntimeError("Story Pipeline project panel not found.")
    if str(panel_dir) not in sys.path:
        sys.path.insert(0, str(panel_dir))
    import story_panel
    origin = Path(story_panel.__file__).resolve()
    if origin != (panel_dir / "story_panel.py").resolve():
        raise RuntimeError("Unexpected Story Pipeline module location.")
    old = getattr(story_panel, "_PANEL", None)
    if old is not None and any(getattr(old, n, None) for n in (
            "proc", "_thai_job", "_importing_sound", "_sound_verify_pending", "_rendering_video", "_quick_running")):
        raise RuntimeError("Story Pipeline is running a command; reload after it finishes.")
    story_panel.uninstall()
    panel = importlib.reload(story_panel)
    panel.install(reload_fn=run_script)
    print("Story Pipeline: project panel reloaded (watcher untouched).")

if __name__ == "__main__":
    run_script()
