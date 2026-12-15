"""Mirror an already-started external Angelo render into Studio Hub. Never launches rendering."""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import uuid
from pathlib import Path

from workspace_angelo_activity import process_stamp

def progress(folder, started):
    state = json.loads((folder / "Render state.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder / "Frames manifest.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, list) or not 1 <= len(manifest) <= 50000:
        raise ValueError("invalid frame manifest")
    entries = [item["image"] for item in manifest]
    total = len(entries)
    if (len(set(entries)) != total or state["expected_frames"] != total
            or abs(float(state["date_unix"]) - started) > 5
            or any(not re.fullmatch(r"Shot \d{2,4}/f\d{4,8}\.jpg", n) for n in entries)):
        raise ValueError("receipt does not match this render")
    existing = set()
    for directory in {n.split("/")[0] for n in entries}:
        try:
            with os.scandir(folder / directory) as files:
                existing.update(directory + "/" + f.name for f in files
                                if f.is_file(follow_symlinks=False) and f.name.endswith(".jpg") and f.stat().st_size > 0)
        except FileNotFoundError:
            pass
    count = sum(n in existing for n in entries)
    stage = state["stage"]
    phase = {"rendering direct per scene with approved grade": "rendering",
             "frames complete": "encoding", "verified MP4": "done"}[stage]
    if phase == "done" and (count != total or state.get("decoded_frames") != total or state.get("bytes", 0) <= 0):
        raise ValueError("unverified completion")
    return phase, count, total

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--pid", required=True, type=int)
    p.add_argument("--birth", required=True)
    p.add_argument("--started", required=True, type=float)
    p.add_argument("--story", required=True)
    p.add_argument("--part", required=True, type=int)
    a = p.parse_args()
    if not re.fullmatch(r"[0-9a-f]{16}", a.birth) or not (0 < a.started <= time.time()):
        p.error("invalid render identity")
    parent = Path(os.environ["LOCALAPPDATA"]) / "Studio Hub" / "Angelo"
    parent.mkdir(parents=True, exist_ok=True)
    path = parent / "observed-manifest.json"
    job = uuid.uuid5(uuid.NAMESPACE_URL, f"{a.folder.resolve()}:{a.started}").hex
    pid, birth = os.getpid(), process_stamp(os.getpid())
    if not birth:
        raise RuntimeError("unable to verify local monitor process")
    # Do not displace a different live manifest monitor; this is separate from native current.json.
    if path.is_file():
        old = json.loads(path.read_text(encoding="utf-8"))
        if (old["state"] in ("rendering", "encoding") and old.get("worker_birth")
                and process_stamp(old.get("worker_pid")) == old["worker_birth"]):
            return
    deadline = time.monotonic() + 6 * 3600
    last_seen = time.monotonic()
    last = None
    while time.monotonic() < deadline:
        try:
            phase, count, total = progress(a.folder, a.started)
        except (OSError, ValueError, KeyError, TypeError):
            if time.monotonic() - last_seen > 20:
                break
            time.sleep(2)
            continue
        if phase == "rendering":
            render_live = process_stamp(a.pid) == a.birth
            if render_live:
                last_seen = time.monotonic()
            elif time.monotonic() - last_seen > 20:
                break
        elif phase == "encoding":
            # The render worker exits before mux. Wait briefly for its independent verified receipt.
            if last is None or last[0] != "encoding":
                last_seen = time.monotonic()
            if time.monotonic() - last_seen > 210:
                break
        next_value = (phase, count, total)
        if next_value != last:
            def publish():
                data = dict(job_id=job, state=phase, updated=time.time(), started_at=a.started,
                            story=a.story, part=a.part, completed=count, total=total,
                            percent=100 * count // total, worker_pid=pid, worker_birth=birth)
                tmp = path.with_suffix(f".{pid}.tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, path)
            try:
                publish()
            except PermissionError:
                time.sleep(1)
                continue
            last = next_value
        if phase == "done":
            return
        time.sleep(3)

if __name__ == "__main__":
    main()
