r"""Angelo AI motion -> Mixamo skeleton -> iClone rlMotion -> (optional) apply to one actor in one shot.

One command, no thinking, no clicks:

  # 1) generate from a prompt, convert, put it on the actor
  python -B -X utf8 scripts/angelo_to_iclone.py --name yai_c04 --seconds 7.6 \
      --prompt "An old woman stands upright with a straight back, head held level, ..." \
      --story ดำตับเป็ด --part 3 --shot T3_C04 --actor ยายน้อย --run-id <workspace run_id>

  # 2) reuse an Angelo take you already have
  python -B -X utf8 scripts/angelo_to_iclone.py --name yai_c04 --blend "<take>/motion.blend" ...

  # offline only (no iClone): stop after the Mixamo FBX and the upright check
  python -B -X utf8 scripts/angelo_to_iclone.py --name test --blend "<take>/motion.blend" --stop-after fbx

Why the Mixamo step: Angelo motions imported straight onto CC characters come in bent (iClone amplifies the
hip tilt). Retargeted onto the Mixamo skeleton they import upright, like any Mixamo download.
Prompt tip: write "stands upright with a straight back, head held level"; "elderly" or "looks down at her
hands" makes the whole body crouch. The script refuses a take whose head is not above the hips.

After apply, iClone keeps the actor where the motion put it: run central sync_actor_location for the shot
(move the actor at least 7 cm or the sync skips it), then capture_review_stills. Nothing here saves the project.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
RIG = ROOT / "assets" / "angelo_motion" / "Mixamo_Rig.fbx"
BLENDER_SCRIPT = ROOT / "tools" / "motion_ai" / "angelo_to_mixamo_blender.py"
IMPORTER = ROOT / "tools" / "motion_ai" / "ic_imp2.ps1"
WORK = Path("C:/MotionAI/out")  # ASCII path: the converter dialog chokes on Thai paths
ANIM = Path(r"C:\Users\Public\Documents\Reallusion\Reallusion Custom\Animation")
CONVERTED = ANIM / "Motion" / "External Motion"
LIBRARY = ANIM / "Mixamo_Story"
ANGELO = Path(os.environ.get("ANGELO_EXE", Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Angelo" / "Angelo.exe"))


def step(msg):
    print(f"== {msg}", flush=True)


def run(cmd, timeout, **kw):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, **kw)


def central(story, part, action, run_id, task, reason, shot=""):
    arg = {"story": story, "part": part, "action": action,
           "workspace": {"run_id": run_id, "task_id": task, "reason": reason}}
    if shot:
        arg["shot"] = shot
    r = run([sys.executable, "-B", "-X", "utf8", "mcp_server/server.py", "--cli", "central_work_standard",
             json.dumps(arg, ensure_ascii=False)], 400)
    try:
        return json.loads(r.stdout)
    except ValueError:
        raise SystemExit(f"central {action} failed:\n{(r.stdout + r.stderr)[-1500:]}")


def generate(a):
    out = ROOT / "deliverables" / "Angelo Motion" / a.name
    if out.exists():
        raise SystemExit(f"{out} already exists; pick a new --name or pass --blend {out / 'motion.blend'}")
    step(f"Angelo: generating '{a.name}' ({a.seconds}s, seed {a.seed}) ~2 min")
    cmd = [sys.executable, "-B", "-X", "utf8", "scripts/angelo_motion.py", a.prompt, "--seconds", str(a.seconds),
           "--hand-mode", a.hand_mode, "--out", str(out)]
    for seconds, text in a.then:
        cmd += ["--then", seconds, text]
    if a.seed is not None:
        cmd += ["--seed", str(a.seed)]
    r = run(cmd, 900 + 300 * len(a.then))
    blend = out / "motion.blend"
    if r.returncode or not blend.exists():
        raise SystemExit("Angelo generation failed:\n" + (r.stdout + r.stderr)[-1500:])
    return blend


def to_mixamo(blend: Path, name: str) -> Path:
    if not RIG.is_file():
        raise SystemExit(f"ไม่มีโครง Mixamo: {RIG}\nโหลดตัวละครใดก็ได้จาก mixamo.com เป็น FBX (T-pose, With Skin) แล้ววางเป็นชื่อนี้ ดู assets/angelo_motion/README.md")
    WORK.mkdir(parents=True, exist_ok=True)
    fbx = WORK / f"{name}.fbx"
    step("Blender: retarget onto the Mixamo skeleton")
    r = run([str(ANGELO), "-b", "--factory-startup", "--python", str(BLENDER_SCRIPT), "--",
             str(blend), str(RIG), str(fbx)], 900)
    chk = [[float(x) for x in l.split()[2:]] for l in r.stdout.splitlines() if l.startswith("CHK ")]
    if "EXPORTED" not in r.stdout or not chk or not fbx.exists():
        raise SystemExit("Mixamo retarget failed:\n" + (r.stdout + r.stderr)[-1500:])
    worst = None
    for hx, hy, hz, ex, ey, ez in chk:
        up, lean = ez - hz, ((ex - hx) ** 2 + (ey - hy) ** 2) ** 0.5
        if worst is None or up - lean < worst[0] - worst[1]:
            worst = (up, lean)
    print(f"   upright check: head {worst[0]*100:.0f} cm above hips, {worst[1]*100:.0f} cm off-centre (worst frame)")
    if worst[0] < 0.40 or worst[1] > 0.35:
        raise SystemExit("Take is bent or crouched. Regenerate with 'stands upright with a straight back, head held level'.")
    return fbx


def convert(fbx: Path, a) -> Path:
    target = CONVERTED / f"{fbx.stem}.rlMotion"
    old = target.stat().st_mtime if target.exists() else 0
    for attempt in (1, 2):
        step(f"iClone: convert FBX to rlMotion (try {attempt})")
        central(a.story, a.part, "open_external_motion_converter", a.run_id, "unblock", "แปลงท่า Angelo ผ่าน Mixamo")
        ps = (f"$j=Start-Job {{ & '{IMPORTER}' -Fbx '{fbx}' -DialogOnly 2>&1 | Out-String }}; "
              "if(Wait-Job $j -Timeout 90){Receive-Job $j}else{'TIMEOUT';Stop-Job $j}; Remove-Job $j -Force")
        run(["powershell", "-NoProfile", "-Command", ps], 120)
        for _ in range(20):  # Convert All is clicked by the popup guard; wait for the file, not the window
            if target.exists() and target.stat().st_mtime > old:
                return target
            time.sleep(1)
    raise SystemExit(f"No {target.name} after two tries; check that iClone is open and the popup guard is running.")


def apply(rl: Path, a):
    LIBRARY.mkdir(parents=True, exist_ok=True)
    dst = LIBRARY / f"{a.name}.rlMotion"
    shutil.copyfile(rl, dst)
    print(f"   library copy: {dst}")
    if not (a.shot and a.actor):
        return
    part_file = ROOT / "parts" / f"{a.story}_{a.part}.json"
    orig = part_file.read_bytes()

    def repair(plan, reason):
        d = json.loads(orig.decode("utf-8"))
        d["native_motion_repair"] = plan
        part_file.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            r = central(a.story, a.part, "prepare_pose_base", a.run_id, "camera", reason)
        finally:
            part_file.write_bytes(orig)
        return r.get("live") or {}

    step(f"iClone: check the clip for {a.actor} in {a.shot}")
    live = repair({"shot": a.shot, "actor": a.actor, "mode": "inspect", "candidates": [str(dst)]}, "ตรวจท่า Angelo")
    c = (live.get("candidates") or [{}])[0]
    if live.get("status") != "motion_preflight" or c.get("issue") or not c.get("raw_frames"):
        raise SystemExit(f"Clip refused: {live.get('issues') or c.get('issue')}  (must cover 85-100% of the shot)")
    step(f"iClone: put the clip on {a.actor}")
    plan = {"shot": a.shot, "actor": a.actor, "mode": "apply", "path": str(dst),
            "sha256": hashlib.sha256(dst.read_bytes()).hexdigest(), "expected_raw_frames": c["raw_frames"],
            "expected_before": live["before"], "preflight_receipt": os.path.basename(live.get("receipt", ""))}
    res = repair(plan, "ใส่ท่า Angelo ผ่าน Mixamo")
    issues = " ".join(map(str, res.get("issues") or []))
    # the cut frame before the shot always shows as "protected frame changed": the clip is in, do not retry
    if res.get("verified") or re.search(r"Protected frames changed: \['\d+'\]; walk check: None", issues):
        print(f"   applied. Next: sync_actor_location {a.shot} (move >= 7 cm), then capture_review_stills. Not saved.")
    else:
        raise SystemExit("Apply failed (do not retry blindly):\n" + issues[-1500:])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", required=True, help="ASCII tag for files, e.g. yai_c04")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--prompt", help="English motion prompt for Angelo")
    src.add_argument("--blend", help="existing Angelo motion.blend")
    p.add_argument("--seconds", type=float, default=6.0)
    p.add_argument("--then", nargs=2, action="append", default=[], metavar=("SECONDS", "TEXT"),
                   help="next part of the same continuous motion; repeatable")
    p.add_argument("--seed", type=int)
    p.add_argument("--hand-mode", default="idle-relaxed")
    p.add_argument("--stop-after", choices=["fbx", "convert"], help="fbx = offline only, no iClone")
    p.add_argument("--story"); p.add_argument("--part", type=int); p.add_argument("--run-id")
    p.add_argument("--shot"); p.add_argument("--actor")
    a = p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_]+", a.name):
        p.error("--name must be ASCII letters, digits or _")
    if a.stop_after != "fbx" and not (a.story and a.part and a.run_id):
        p.error("--story, --part and --run-id are needed to convert in iClone (or use --stop-after fbx)")
    if bool(a.shot) != bool(a.actor):
        p.error("--shot and --actor go together")
    blend = Path(a.blend) if a.blend else generate(a)
    fbx = to_mixamo(blend, a.name)
    print(f"   FBX: {fbx}")
    if a.stop_after == "fbx":
        return
    rl = convert(fbx, a)
    print(f"   rlMotion: {rl}")
    if a.stop_after == "convert":
        return
    apply(rl, a)


if __name__ == "__main__":
    main()
