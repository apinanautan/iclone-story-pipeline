"""Bounded two-keyframe playback using only existing decorative mascot frames."""
from __future__ import annotations
try:
    from .workspace_mascot_rig import validate_program, program_pose
except ImportError:
    from workspace_mascot_rig import validate_program, program_pose

# Atlas frames 64-95 are reserved for observed work, never selected by Luna.
# Each clip starts and ends seated, with two verified gesture anchor windows.
CLIPS = {
    "idle": (0, 63, (8, 24), (32, 52)),
    "sip": (96, 191, (124, 140), (145, 164)),
    "ball": (192, 351, (224, 248), (272, 304)),
}


def validate_motion(value):
    """Return a small immutable-by-convention data copy, or no gesture."""
    if isinstance(value,dict) and value.get("type")=="rig":return validate_program(value)
    if not isinstance(value, dict) or set(value) != {"clip", "keys"}:
        return None
    clip = value["clip"]
    if not isinstance(clip, str) or clip not in CLIPS:
        return None
    keys = value["keys"]
    if not isinstance(keys, list) or len(keys) != 2:
        return None
    _, _, first, second = CLIPS[clip]
    for key, window in zip(keys, (first, second)):
        if not isinstance(key, dict) or set(key) != {"frame", "ms"}:
            return None
        if type(key["frame"]) is not int or type(key["ms"]) is not int:
            return None
        if not window[0] <= key["frame"] <= window[1]:
            return None
    k1, k2 = keys
    if not 500 <= k1["ms"] <= 3000:
        return None
    if not k1["ms"] + 400 <= k2["ms"] <= 6200:
        return None
    return {"clip": clip, "keys": [dict(k1), dict(k2)]}


def motion_frame(plan, elapsed_ms):
    """Sample two model-authored keys and a deterministic return to the base pose."""
    start, end, _, _ = CLIPS[plan["clip"]]
    k1, k2 = plan["keys"]
    tail = max(600, min(2400, (end - k2["frame"]) * 45))
    timeline = ((0, start), (k1["ms"], k1["frame"]),
                (k2["ms"], k2["frame"]), (k2["ms"] + tail, end))
    if elapsed_ms < 0 or elapsed_ms > timeline[-1][0]:
        return None
    for (ta, fa), (tb, fb) in zip(timeline, timeline[1:]):
        if elapsed_ms <= tb:
            return round(fa + (fb - fa) * (elapsed_ms - ta) / (tb - ta))
    return None


class MotionPlayer:
    """One decorative gesture, shared by embedded and floating mascot."""
    def __init__(self):
        self.plan = None
        self.requested_at = 0.0
        self.started_at = None

    def request(self, value, now):
        plan = validate_motion(value)
        if plan is None:
            return False
        self.plan = plan
        self.requested_at = now
        self.started_at = None
        return True

    def clear(self):
        self.plan = None
        self.started_at = None

    def frame(self, now, working=False):
        if self.plan is None:
            return None
        # Never replace evidence-driven working frames with decorative ones.
        procedural=self.plan.get("type")=="rig"
        # Explicitly requested, brief rig gestures are decorative only.
        # Keep the real working state and status; do not simulate typing.
        if working and not procedural:
            if self.started_at is not None or now-self.requested_at > 18:
                self.clear()
            return None
        if self.started_at is None:
            if now-self.requested_at > 18:
                self.clear()
                return None
            self.started_at = now
        elapsed=(now-self.started_at)*1000
        frame=program_pose(self.plan,elapsed) if procedural else motion_frame(self.plan,elapsed)
        if frame is None:
            self.clear()
        return frame
