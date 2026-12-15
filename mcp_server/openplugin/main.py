"""iClone 8 OpenPlugin auto-loader for the existing project watcher.

On every iClone start, load the watcher ONLY if the run queue is empty.
Reallusion calls initialize_plugin() from OpenPlugin/<name>/main.py.
Then it adds the Story Pipeline menu/toolbar/panel (story_panel.py), read from the
project folder each start, so panel updates need no reinstall (user 2026-11-30).
"""
import glob
import os
import runpy
import traceback

rl_plugin_info = {"ap": "iClone", "ap_version": "8.0"}
_REPO = ""


def initialize_plugin():
    local = os.environ.get("LOCALAPPDATA", "")
    jobs = os.path.join(local, "Tidmunz Studio", "snapgen_data", "ic8_jobs")
    run = os.path.join(jobs, "run")
    try:   # the project folder of THIS PC, written by scripts/paths.py (never a fixed path)
        import json
        repo = json.load(open(os.path.join(jobs, "paths.json"), encoding="utf-8"))["REPO"]
    except Exception:
        repo = os.environ.get("IC_REPO", "")
    global _REPO
    _REPO = repo
    watcher = os.path.join(repo, "scripts", "ic8_watch.py")
    status = ""
    try:
        pending = glob.glob(os.path.join(run, "*.py"))
        if pending:
            status = "BLOCKED: existing pending .py jobs: " + ", ".join(os.path.basename(p) for p in pending[:10])
        elif not os.path.isfile(watcher):
            status = "BLOCKED: watcher source not found"
        else:
            runpy.run_path(watcher, run_name="__main__")
            status = "STARTED: ic8_watch.py loaded by OpenPlugin"
    except Exception:
        status = "ERROR: " + traceback.format_exc()
    try:
        os.makedirs(jobs, exist_ok=True)
        with open(os.path.join(jobs, "mcp_autostart_status.txt"), "w", encoding="utf-8") as f:
            f.write(status + "\n")
    except Exception:
        pass
    print("iCloneStoryBridge: " + status[:1000])

    load_panel()


def load_panel():
    """Story Pipeline menu + toolbar + panel from <repo>/mcp_server/openplugin/story_panel.py."""
    import importlib, sys
    folder = os.path.join(_REPO, "mcp_server", "openplugin")
    try:
        if folder not in sys.path:
            sys.path.insert(0, folder)
        import story_panel
        old = getattr(story_panel, "_PANEL", None)
        if old is not None and any(getattr(old, n, None) for n in (
                "proc", "_thai_job", "_importing_sound", "_sound_verify_pending", "_rendering_video", "_quick_running")):
            print("Story Pipeline: finish the current operation before reloading.")
            return
        story_panel.uninstall()
        story_panel = importlib.reload(story_panel)
        story_panel.install(reload_fn=load_panel)
        print("iCloneStoryBridge: Story Pipeline panel ready")
    except Exception:
        print("iCloneStoryBridge: panel ERROR " + traceback.format_exc()[:1500])


def run_script():
    initialize_plugin()
