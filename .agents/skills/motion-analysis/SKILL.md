---
name: motion-analysis
description: Inspect actual evaluated Blender armature motion, choose and repair natural motions, and recheck real iClone staging. Candidate tool; DataLink transport needs validation.
---
# Motion Analysis
Use before choosing a difficult motion, for a suspect library clip, and after retargeting or modifying a staged actor. Read acting skill and Blender animation/rigging/export skills. Transfer an isolated copy using installed Auto Setup/DataLink or an authorized FBX workflow; do not export from a live project under another task. Verify armature, source clip, frame range, fps, and rest bone map. Preserve originals.
Run py -3 scripts/motion_analyze.py <transferred.blend> <bone-map.json>. JSON fields rig, frames [start,end], bones (explicit role->actual bone names for root, hips, spine, neck, head, left_hand, right_hand, left_foot, right_foot; add other joints), limits (metric->action-specific threshold), optional contacts (bone, target object, frames).
Inspect report's flagged frames and every relevant bone; analyze visual playback, contact, intentional action, root motion and joins. Rest-relative angle magnitude is not anatomical flexion; acceleration metric is change of scalar angular speed. Do not fix intended movement mechanically. Use actual iClone pose and prop context after transfer. Keep motion corrections versioned, test round-trip before automated application. Cache by source/settings/revision; new actor or retargeting requires new sample. Current tool only analyzes saved Blender files; native .iMotion decoding and automatic DataLink transport not implemented.
FBX shortcut (2026-11-28, verified): py -3 scripts/motion_blender.py check <motion.fbx> imports headless, auto-maps CC_Base/Mixamo/plain bones and prints a Thai verdict; FBX comes from iClone Blender Pipeline > Data Link Send Motion. Return path: Blender CC/iC Tools Data Link Send Animation Sequence. See docs/BLENDER.md.
Live iClone (2026-11-28, verified, no FBX Export License on this machine): py -3 scripts/motion_blender.py actor <actor> [fps] samples 16 CC_Base bones per frame through the watcher and Blender draws one stick-figure sheet of flagged frames.

## ตรวจท่า = Blender, แคปรูป = มุมกล้อง (ผู้ใช้ 2026-11-29)
ตรวจโมชั่นทุกครั้งด้วย `py -3 scripts/motion_blender.py actor <นักแสดง>` (ท่าใน iClone) หรือ `check <file.fbx>` (FBX/ท่าที่สร้างใน Blender) ห้ามแคปภาพ iClone ทีละรูปเพื่อดูท่า ภาพจาก iClone ใช้ตรวจมุมกล้องเท่านั้น
