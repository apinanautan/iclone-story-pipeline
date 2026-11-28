# User's rules (add every new instruction here immediately)

## 2026-11-26 — render only through Preview; verify the requested output
- Ai-iclone Preview is the controller for every part. Before rendering, read `Ai-iclone status` and `Ai-iclone rules render`; render only when the current Preview step is `render` and its approval gate is satisfied. Advance with `Ai-iclone do` in order; never launch the renderer independently or skip Preview steps.
- Follow the live render card. The current card specifies 1920×1080 (1080p), 60 fps. Resolve `{VIDEO}` from the active project's `paths.local.json`; final path is `{VIDEO}\\<story>\\<part>.mp4`.
- Complete Preview `video_check` and verify exact path, resolution, frame rate, duration, and audio with ffprobe. A mismatch is a failed render; repair through Preview and never move or rename an incorrectly rendered file to disguise it.
- Incident: `1.1` was rendered outside the Preview gate at 1280×720 and first saved outside `{VIDEO}`; this was incorrect. Treat the existing `1.1.mp4` as noncompliant until Preview's render and video_check steps succeed.

## Current binding rule — iClone project save (2026-11-26)
Save only by manually clicking iClone `File > Save Project` / `File > Save Project As` in the live app. No script, watcher, CLI, PowerShell helper, Ctrl+S, or Ctrl+Shift+S may trigger saving. Keep the current project open; verify the save without reopening. This overrides every older save instruction below.

คีย์ลัดและข้อจำกัดเรื่องโฟกัสแผง: ดู [คู่มือคีย์ลัด iClone 8](iclone8_keyboard_shortcuts.md) ก่อนใช้ shortcut โดยเฉพาะคีย์ที่ความหมายต่างกันระหว่าง viewport, Timeline และ editor panels

## Part 7 REDO audit (2026-11-12, latest user instruction)
- Use gpt-6.1-sol, NOT astra. Independently audit and REDO the rejected extension; previous report is not proof. Keep the current open project; never reload Priya, load another project, delete scene objects, or render video.
- Six mandatory numbered steps and overwrite data/part7_progress.txt after EACH completed step: 1 audit scene, 2 keys nod/blink/smile, 3 cameras, 4 stills check, 5 save+verify, 6 docs. Re-key nod and explicit bilateral blink cleanly across 0–42.1s, events every 3–5.5s; report actual stored counts, not appended counts. Preserve body poses/audio, Thiphop smile16.4–37.1 and Priya31.5+.
- Rebuild Cam71_A/B from RemoveAllAnimations and ClearSwitchCameraKeys, 8+ single-person MCU shots with plan boundaries16.4/31.5/37.1,80/100mm,180–250cm,head aim,DOF,.25s Linear, varied3/4, Priya from+y, no second person/hands-only/cropped heads. Inspect new start/mid/end contact sheet and repair. Restore Switcher; Stop/ClearSelectObjects/SetTime(0), SaveProject ONLY existing7.1, verify file time/size/title without*/Responding. Append before/after proof to part7_event_plan.md.

## Part 7 extension (2026-11-12)
- Part7 handoff progress: show numbered checklist and maintain data/part7_progress.txt with one overwritten K/6 line after completed steps: load+place,pose,extend+face,cameras,save+verify,docs.
- Extend the open 7.1.iProject to 42.1s (37.1s narration + 5s tail), preserving full ท่อน7 at frame 0. Beats 0–16.4 / 16.4–31.5 / 31.5–37.1. Save ONLY {SAVE}/7.1.iProject; never render video or overwrite other parts.
- Add ปรียา beside ธีภพ at (-185,471,0), yaw180; hide Sunee. Natural still pose through AccuPOSE GUI or tested scripted arm-bone rotations with hand world-z verification; no body motion clips. All three receive nod and explicit blink keys through 42.1s; ธีภพ gentle smile16.4–37.1, ปรียา small smile31.5+.
- Extend Cam71_A/B with 4+ single-person MCU shots21.4–42.1, head targets,80/100mm,180–250cm,DOF,.25s Linear keys, Priya viewed from+y. Rebuild Switcher, inspect full contact sheet, verify save timestamp/size, title without*, process responding. Check both monitors for modal popups; one unique watcher job at a time.

## Part 5.3 user instruction (2026-11-12)
- 5.1 and 5.2 are DONE; never modify/overwrite their disk files. Current saved 5.2 source dated2026-11-12 00:35:25 (2,461,287,731 bytes); old motion/collision edits discarded after freeze. Build new5.3 only in same quiet house-yard scene, preserve full ท่อน5.wav on Project Sound at0. Start37.4, end87.6 (audio82.6+5tail). Navee plus local วินัยมัธยม_local.iAvatar namedวินัยวัยมัธยม; hide Niwat/Sunee.
- Slow small stationary conversation mocap from MixMoves Communication/Studio Mocap Conversation, local copies first; no walking, no prop collisions, smooth body/face blends. Friends within110cm but OWN SINGLE SHOTS only when sizes differ. No two-shot; MCU/half-body80/100mm at180–250cm, readable centred faces, alternating Cam53_A/B with Switcher ~5s/cut, speaker cuts, <=2degree constant-speed moves, dense.25s keys and evaluated head targets. Check start/mid/end EVERY shot and actual contact sheet; fix bad framing.
- Dialogue windows: Winai52.5–59.6 and77.4–80.6; Navee59.6–68.5 (approximate). GUI Create Script > Audio File required; worker must leave real lip-sync to main session and report windows, never fake mouth keys. Narrator otherwise. SaveONLY {SAVE}/5.3.iProject in separate Stop/time37.4/save job; verify disk size/time and Responding. Stop immediately if nonresponsive, no restart; no video. Persist scripts and append lessons/status. User requested Codex/GPT worker.

- **User (2026-11-07):** stop editing part 9; user finishes it themselves. Continue part 10 in a separate project, never save or alter 9.iProject. Minimize repeated probes and unnecessary waits.

- **User (2026-11-07, part 10):** overwrite 10.iProject approved. Oi sits on the ground in Thai side-sitting pose (พับเพียบ), with a tiffin carrier beside her. Monk stands and tilts his head down to look at her. Not standing Oi; do not substitute kneeling on both heels for side-sitting without checking.

- **User (2026-11-07):** part 10 is finished by the user; do not edit it further. Continue directly with part 11 and work quickly, avoiding unnecessary probes or repeated previews.

## Working style
- Do one step at a time as the user says. Don't render until told to.
- Every instruction the user gives → write it here right away.
- Script everything you can (watcher). Avoid screenshots/mouse; they waste credits.
- **Save often** to `{SAVE}\N.iProject` after each big step (iClone can crash).
- Ask before overwriting a file that already exists from another story. (User OK'd overwriting the old 1.iProject, 1.mp4, 2.iProject from 31/10 for มหาอกหัก.)
- After an iClone crash, on restart choose **OK** to restore unsaved data, then save it as `{SAVE}\N.iProject`.

## Files
- Project: `{SAVE}\N.iProject` only (N = audio number). Video: `{VIDEO}\N.mp4` only.
- Open scenes from `<story>\ฉาก\`; never save into the G: story folder.

## Audio & timeline
- **First step of every part:** import `N.mp3` into the Project **Sound** track (File > Import) and make the Sound row
  visible (Project row ⌄ → tick Sound). Never hide the audio on another object.
- Extend the timeline to audio + **5 s tail (≈300 frames)**: `RGlobal.SetProjectLength(T)` **and** `SetEndTime(T)`
  (SetEndTime alone doesn't extend it). Check End Frames in the Project panel = seconds × 60.
- Motions and cameras also run through the tail, so the edit has slack.

## Motion
- Prefer ONE clip slowed so it spans the whole length (speed = clip_len / total). If that needs < ~0.5,
  use ~0.5 and chain 2–3 copies (by context). Don't loop at speed 1.
- Standing still: body `Stand00.iMotion` + face `Digital Soul 100+\1.Watch\Look front.iTalk` (looks ahead, head moves a little).
- **Sitting: AccuPOSE pose** (see accupose_presets.md). Order: clear ALL animation → frame 0 → apply pose (panel only,
  never by script; that crashed iClone) → then add face clip / blink / lip sync.
- No busy motion; small head movement from the face clip is enough. Speakers move their mouths on their lines
  (cut that line from the audio, `RAudio.LoadAudioToObject(avatar, wav, start)`).
- Every character: auto blink `GetFaceComponent().SetAutoBlinkName('Normal')`.

## Workflow ใหม่: นำเข้าเสียงเต็มให้ตัวละคร แล้วตัดช่วงที่ไม่พูดใน iClone
- **ห้ามนำ WAV ที่ตัดภายนอกมาใส่ตัวละครเพื่อทำปากพูด** ให้เลือก Avatar ผู้พูดทีละคน นำเข้า **N.mp3 ฉบับเต็ม** จากต้นฉบับด้วยเครื่องมือ Voice/AccuLips ของ iClone เพื่อสร้าง Voice + Viseme ก่อน
- วิเคราะห์ว่าใครพูดเวลาใด แล้วใช้ **เครื่องมือตัด/Split/Trim ใน Timeline iClone** ตัด/ลบช่วงที่ Avatar นั้น **ไม่ได้พูด** ออกให้เหลือเฉพาะประโยคของเขา **ตรงเวลาไฟล์ต้นฉบับ** ทำซ้ำกับผู้พูดคนอื่นโดยเริ่มจากไฟล์เต็มใหม่ทุกตัว
- **Project > Sound** เก็บเสียงต้นฉบับครบและเป็นแหล่งเสียงหลัก ตรวจไม่ให้ Voice บนตัวละครเกิดเสียงซ้อน/ก้อง; ห้ามลบ Sound หลักและห้ามลบ Viseme ที่ต้องใช้
- ก่อนถือว่างานเสร็จ ต้องตรวจ Viseme Clip/Keys และตรวจปากอย่างน้อยสองเวลาขณะพูดและหนึ่งเวลาขณะเงียบ **ห้ามถือว่า Look front, Blink หรือ LoadAudioToObject เท่ากับมีบทพูด**
- รักษาท่า AccuPOSE เดิม ไม่ใช้ RemoveAllAnimations/.rlDikPreset ไม่เรนเดอร์ก่อนตรวจปากครบ. กฎนี้ **แทนที่วิธีตัด WAV ภายนอก** ที่ระบุไว้ก่อนหน้า. วิธีละเอียดอยู่ใน docs/iclone-key-SKILL.md

- **วิธีที่ใช้ได้จริง (ทดสอบ 2026-11-07):** เลือกผู้พูด (`scripts/ic8_select.ps1 <name>`) → Animation > Create Script > **Audio File** → เลือก N.mp3 เต็ม → Open (สร้าง viseme 652 keys ตลอด 81.5 s) → รัน `scripts/ic8_lip_trim.py` ลบ viseme key นอกช่วงพูดของคนนั้น. `RAudio.LoadAudioToObject` ใส่แค่เสียง **ไม่สร้าง viseme**. ตอนเรนเดอร์ใช้เสียงจาก mp3 ด้วย ffmpeg กันเสียงซ้อน.

## บทพูด / Lip Sync (บังคับสำหรับทุกท่อน)
- **ฉากที่ตัวละครมีบทพูด ตัวละครนั้นต้องพูดตรงเนื้อหาและเวลาจริง ห้ามนั่งนิ่งหรือปากไม่ขยับขณะมีบทพูด**. ก่อนทำฉาก ให้วิเคราะห์ N.mp3 และบทถอดเสียง สร้าง speaker | dialogue | start | end | full MP3 imported | in-iClone trimmed | viseme verified โดยแยกเสียงผู้บรรยายกับบทพูด.
- นำเข้า MP3 เต็มให้ Avatar ผ่าน iClone แล้วใช้เครื่องมือตัดใน iClone ให้เหลือเฉพาะช่วงที่พูด และสร้าง/รักษา lip sync หรือ viseme ตั้งแต่ต้นถึงท้ายประโยค ไม่ให้คนอื่นขยับปากผิดเวลา. ต้องตรวจทั้งคลิปเงียบและช่วงพูด.
- **Look front.iTalk/Auto Blink ไม่ได้แทนการขยับปาก** และผลลัพธ์ RAudio.LoadAudioToObject / watcher OK ยังไม่ใช่หลักฐานว่าพูดจริง. ตรวจ track viseme หรือผลภาพปากอย่างน้อยสองจังหวะขณะพูดพร้อมเทียบเสียง และตรวจหนึ่งจังหวะเงียบ; หากไม่มีหลักฐานให้รายงานว่า 'ยังไม่ตรวจผ่าน' ไม่ Render เป็นงานสำเร็จ.
- เก็บเสียงต้นฉบับบน Project Sound track. เมื่อใส่ WAV เพื่อสร้างปากพูด ตรวจว่าเสียงจาก Avatar ไม่ถูกเล่นซ้ำจนก้อง; แก้เฉพาะเสียงซ้ำโดยไม่ลบ Sound ต้นฉบับ.
- คงท่า AccuPOSE และ Body Motion เดิมทุกครั้ง ห้าม RemoveAllAnimations หรือโหลด .rlDikPreset ทางสคริปต์เพื่อแก้ปาก. ข้อกำหนดละเอียดอยู่ที่ docs/iclone-key-SKILL.md หัวข้อ บทพูดและลิปซิงก์.

## Look
- Faces must not be dark: one soft light per character, front-left a bit above the face, warm white
  `RRgb(255,236,214)`, **multiplier 0.04**, range 700, no shadow (cloned from the scene's light, as in parts 7 and 10).
  **scripts/ic8_cams.py now adds these lights automatically (FaceLight_<name>)**; do not skip the cams step. Judge
  darkness with the viewport Auxiliary Light OFF (see 2026-11-15 note). The 2.0/1500 values below were for a
  separate camera fill light (FillCam), not the per-character face light.
- Lens 80/100 mm and DOF on are enforced by ic8_part.py check + ic8_cams.py; view shots must say "wide": true.

## Camera
- Lens **80 or 100 mm only** (keep framing: distance = 270 cm × focal/50 for a half body).
- Character shots: **DOF on**, focus on the character, background blurred.
- Wide/establishing view shots of the scene: **no DOF** (except interior scenes where the user wants everything blurred:
  part 2 interior = blur front and back, characters and their poses readable).
- Half body / MCU / OTS; no full body unless it's a view shot.
- If an irrelevant object blocks a good angle: **hide it**, don't keep nudging the camera.
- Cut on pauses in the narration (`ffmpeg -af silencedetect=n=-30dB:d=0.25`).
- When finished: viewport camera → **Switcher** so the user can just press Play.
- Cameras are designed LAST, after audio, characters, poses.
- **กล้องห้ามนิ่ง (user 2026-11-07):** ทุกช็อตค่อยๆ ซูมเข้า/ออกช้าๆ + แพนช้าๆ (สลับเข้า/ออก, orbit ~5°). ใส่ช็อตกลุ่มชาวบ้านหลายคนอย่างน้อย 1 ช็อต มุมทแยงให้หัวซ้อนกัน หลบๆ โผล่ๆ ไม่เห็นเต็มตัว (`scripts/ic8_part2_cams.py`, shot 'GROUP').

- **Part 2 monk shots (7.0-13.45 s and 53.82-75.5 s): frame chest-up only (อกขึ้นไป); hide lower robes because the clothing is unattractive.**

- **Part 2 visual quality (user, 2026-11-07): NEVER use a wide shot or composition that reveals full bodies, seated legs, knees, or lower robes. Cinematic eye-level chest-up MCU/close-ups and carefully cropped OTS/reaction shots only. Reject previews showing full-body, large blank walls, or obstructing foreground.**

## AccuPOSE in the GUI (works, part 2)
- Per character: select it by script (`scripts/ic8_select.ps1 <name>`, also goes to frame 0) → Modify tab (1172,150) →
  Motion (1228,132) → AccuPOSE (1320,326) → wait 5 s → click the pose → Apply Pose (482,580). The panel closes when the
  selection changes, so repeat the whole sequence for each character. The scroll position is kept between openings.
- With the list scrolled to the "Sit Ground" row: Sit Ground Hands on Knees (290,228), Sit Ground Cross Legs (494,228).
- Part 2: men + monk = Sit Ground Cross Legs, women = Sit Ground Hands on Knees.

## Placement
- Meeting/discussion with a monk (user): villagers in **two rows facing each other**, monk at the **head of the table**
  (far end, centre) facing down the aisle. Script: `scripts/ic8_part2_layout.py`.
- The user drops a marker block where things should go. Read its position by script, place around it,
  record it in `scene_anchors.md`, then delete the marker (or keep it hidden, but never put audio on it).

- **User (2026-11-08):** all 11 projects are finished; do not rebuild scenes. Render whichever numbered videos are missing from `{DRIVE}\มหาอกหัก (นิทาน)\วีดีโอ\บีม`, keep the standard master at `{VIDEO}\N.mp4`, then copy each completed video into that `บีม` folder so it contains 1–11. Do not ask for repeated confirmations during this authorized batch; verify every file exists, is nonzero, and has a valid duration.

## Render
- Script render: `ic8_render2.py` (1920×1080, **60 fps**), then trim with ffmpeg to audio + 5 s, output `{VIDEO}\N.mp4`.


## GPT / MCP workflow (2026-11-07)
- ~~Prefer the typed tools in mcp_server/server.py via the existing authorized Dino Tunnel connection for project/status/job tasks. Do not bypass safeguards by injecting arbitrary scripts into the watcher.~~ **SUPERSEDED 2026-11-15:** Dino Tunnel belongs to the user's ChatGPT (Minecraft bot), not to Codex/Claude; drive iClone with the local watcher (see the Codex rule at the end).
- Queue read-only inspections freely when explicitly requested, but inspect watcher logs and the inner JSON result before claiming success.
- Stage/motion/camera changes require the user's instruction; do not render without direct instruction. The OpenPlugin auto-start is optional and requires the user's UAC approval; never restart iClone with potentially unsaved scene work.

- **User (2026-11-07):** every new rule/lesson also goes into Claude's own skill `~/.claude/skills/iclone-key/SKILL.md` (copy in docs/iclone-key-SKILL.md).

- **User (2026-11-07, after 2.mp4):** camera moves must be very slow (orbit ≤2°, never a fast sideways slide). Keep people in the CENTRE of frame. Two-shots: tight, no empty middle, BOTH people sharp (DOF range ~250, no pan; slow straight push-in only).

- **User (2026-11-07):** no lurch/speed-up at the start or end of a shot (กล้องบืด). Fix used: alternate two cameras (Camera / Camera_0) with a Switcher key at every cut, and key each shot densely (every 0.25 s) on a straight line with 2 extra keys continuing past both ends, so speed is constant.

- **User approved (2026-11-07): the final part 2 camera style is THE standard** — scripts/ic8_part2_cams.py as template for every part (constant-speed slow zoom, orbit ≤2°, two-camera Switcher cuts, centred chest-up, tight sharp two-shots).

- **iClone freeze (2026-11-07):** importing audio froze iClone 3× while Parsec was connected (Parsec virtual audio). Disconnect Parsec before File > Import of audio. Load the cast ONE avatar per watcher job (ic8_part3_build.py ONLY=...). After Save As, verify the file time on disk — a 'saved' report isn't proof (3.iProject was once an old project). If a version-update popup appears during the manual File-menu save, read it and respond to its exact text.

- **User (2026-11-07):** heads must not be still: every character slowly nods up/down, each with a different period/phase/amount (not in sync). Script: scripts/ic8_head_nod.py (face expression keys Head_Turn_Down/Up, period 4.5–7.5 s, monk calmer). Signature: fc.AddExpressionKeys(RTime, [names], [weights], RTime transition) inside BeginKeyEditing/EndKeyEditing.

- **User (2026-11-07):** a standing character facing someone must LOOK AT them (not stare into space): GetSkeletonComponent().GetLookAtComponent().AddLookAtKey(T(0), T(1), <target avatar's ...Head skin bone>, 1.0, 0.0). Part 3: monk looks at the kneeling woman. Also: test the face light / head keys after AccuPOSE, never before.

- **Review step (mandatory, every AI):** after placing characters/poses AND after every camera pass, render stills (cameras: MODE "stills" in the cams script = middle frame of each shot) and build ONE contact sheet: `python scripts/contact_sheet.py "<ic8_jobs>\c3_*.png" sheet.jpg`. Look at the sheet, fix any shot that shows backs only, blocked views, full bodies/legs, off-centre or empty framing, then re-render the sheet. Send the final sheet to the user before saving/rendering video. Also check mouths with scripts/ic8_mouth_check.py the same way.

- **User (2026-11-07):** keep the Timeline zoomed to show the WHOLE project (0 → end frame, e.g. 0–4600), never a 200–300 frame window. Statue/landmark view shots: show the WHOLE statue, big in frame (part 3 Naga: cam ~2700 cm away at 80mm), with the same slow camera move.

- **User (2026-11-07):** the user renders videos themselves; build each part, save, send the contact sheet, then STOP (no render unless asked). Full step list for any AI: docs/WORKFLOW.md; per-part data: data/parts_index.json, data/story_script.txt, data/assets.json; transcripts by GPU whisper: tools/transcribe.py.

- **User clarification (2026-11-07, lip-sync source of truth):** Do not synthesize mouth keys from loudness and do not place a pre-cut audio clip at the dialogue segment. Import the full original N.mp3 into the speaking avatar through Animation > Create Script > Audio File / Voice/AccuLips at its original timeline position, then split/trim/delete only the avatar's non-speaking sections in iClone Timeline. Keep Project > Sound as the complete original audio and prevent duplicate playback. The viseme clip and mouth QA must preserve the original timestamps. The previous loudness/random-key experiment is not an approved lip-sync workflow. RVisemeKey.SetWeight takes percent (0-100), but restoring keys is secondary to using the full imported AccuLips clip.

- **Lip-sync trimming in iClone (2026-11-07, part 4):** after Create Script > Audio File, the viseme clip spans the whole mp3, so the mouth is driven by all of it. Right-click the clip > Break > Normal at both ends of the dialogue (click the timeline at the pause so the frame box shows the cut frame), then delete the outer clips: by script v.RemoveVisemesClip(RTime inside the clip) (it takes a TIME, not a clip). Do not click the Frame box to type: it ignores typing. Keep Project > Sound full. Run mouth QA BEFORE cameras; scripts/ic8_mouth_check4.py keys Camera_0 and breaks shot 3 otherwise. The timeline view can look stale after scripted removal; trust GetClipCount.

- **User (2026-11-07, part 4 playback):** camera must be slow, smooth and still: no jerk, no odd-looking cut inside a shot (user saw a hitch near frame 1546 = 25.77 s, shot 3, Camera_0). Checks to run before telling the user a pass is done: (1) dump the camera transform keys per shot: spacing must be constant (~0.25 s) with no stray keys (mouth/QA scripts that key Camera_0 create them; re-run the cams script after any QA that touches a camera); (2) render stills every ~3 frames around the spot and look for jumps; (3) cuts only at the Switcher keys. Reading a Head skin bone with SetTime in a loop can return the spine position on some frames (fake 34 cm jumps): do not trust it, use stills. If keys and stills are smooth, the hitch is realtime playback load (DOF, heavy scene): render a short test clip instead of judging by viewport playback.

- **User (2026-11-07, jump cut):** two consecutive shots of the same person must differ clearly in SHAPE: change shot size (e.g. chest-up angled 40 deg -> close-up face front) and angle. Same size + slightly different angle looks like a jerk. Speech shots = close-up. Never go wider than chest-up for the monk. In iClone the Viseme clip must be trimmed by selecting the outer clips and pressing Delete in the timeline (Break then Delete), not only by script; script RemoveVisemesClip and the GUI can disagree, and a GUI Delete after it left 0 keys (reload the saved project to recover).

- **User (2026-11-07, clip joins):** chained clips (face Look front copies, body motion copies) must NOT butt together: the head snaps from down to up at the join. Every clip after the first needs a crossfade (X shape in the timeline) = SetTransitionRange. The user's own example had ~8.58 s on the face clip. Script scripts/ic8_blend_clips.py (face 8.58 s, body 3 s) runs after the cast is built; add it to every part's build. Check the join in the timeline for the X.

- **User (2026-11-07, part 5):** do not reuse the same camera angles: within a part every shot gets its own angle (left/right/low/high/diagonal, other statue node), and a part must not repeat the angles of the previous parts (part 5 used the other Naga node_1 diagonal, Wessuwan from low diagonal, monk from the opposite sides, group from left and from high right). Check the contact sheet for repeats.

- **User (2026-11-07, crowd):** the scene felt too empty: add extra villagers (different looks) kneeling in a back row and beside the group, mostly seen from behind or the side so the crowd looks bigger without many people. Part 6: +4 (กรรมการวัดชาย 60, ลูกศิษย์ชายหนุ่ม 22, ลูกศิษย์หญิง 35, กรรมการวัดชายแก่ 68) via scripts/ic8_part6_extras.py (ONLY=<key> one per job), AccuPOSE Kneel Seiza, scripts/ic8_part6_extras_nod.py. Fixed scripts/ic8_select.ps1 (BOM bug: it never selected anything).

- **User (2026-11-07):** the 4 extra villagers (p3_x1..x4) were also added to parts 3, 4, 5 (and 6). Recipe per part: open the project by script (RFileIO.LoadFile; click OK on the 'physics memory' warning), run ic8_part6_extras.py with ONLY=<key> and L=<part length> one avatar per job, ic8_blend_clips.py if L>40.8, AccuPOSE Kneel Seiza per avatar (wait 10 s after opening the panel, verify heads z 87-89 by script: a missed click can hit other buttons, e.g. an Insert Frame dialog), ic8_part6_extras_nod.py with the same L, re-run the part's cams script, pick Switch, then manually click iClone File > Save Project. Future parts 7-11: add the 4 extras from the start.

- **User (2026-11-07, part 7):** shots must not look empty/spread out: keep people close together and close to the camera, with something behind them (statue, crowd), never an empty yard. When moving avatars after cameras exist, re-run the cams script and check ALL shots (moved people can intrude into other shots). Lesson: LookAt keys turn heads sideways; set weight 0 with AddLookAtKey(T(0),T(1),bone,0.0,0.0) to remove.

- **User (2026-11-07, cut count):** too many camera cuts for a folk tale: reduce a little (not by half). Target about 6-7 shots per 30-35 s of audio (one cut every ~5 s, long holds with slow moves), merge neighbouring shots of the same subject instead of cutting. Applies from part 8 on.

- **iClone freeze on Save As (2026-11-07, part 8; historical):** Save As over a 6 GB project froze iClone ~5 min. Current rule: manual File-menu save only, then reopen and verify. The old Ctrl+S / scripted-dialog workaround is superseded by the user rule dated 2026-11-26.

- **User (2026-11-07, part 8):** Seeka Oi must look happy: gentle smile for the whole part (scripts/ic8_smile.py: Mouth_Corner_Up, Mouth_Corner_Pull, Eye_Cheek_Raise, Brow_Raise_Outer keys over the Look-front clip; expression names via fc.GetExpressionNames(group) with groups Brows/Cheeks/MouthBase/MouthMove/EyeLid). No shot may show a blurred standing character far in the background with an empty yard (shot 28.10-31.55 was redone from the south-east). Check close-ups of faces for mood: Look-front neutral looks grumpy.

- **User (2026-11-07, part 8 camera):** side-by-side two-shots look bad. Use cinematic coverage: over-the-shoulder (OTS) onto the person the narration is about, foreground shoulder soft/blurred at the frame edge, subject sharp and smiling. To get OTS the two actors must FACE EACH OTHER (yaw = atan2(dx,-dy) toward the other; facing vector = (sin yaw, -cos yaw)); put the camera behind the foreground actor, ~65 cm sideways and ~125 cm behind his head so the shoulder (not the head) enters the frame. Camera moves even slower: SLOW=0.5 keeps half of each shot's travel (scripts/ic8_part8_cams.py). Search of the plugin catalog found no iClone camera skill (only AI-video/film-planning plugins): use film grammar: shot sizes alternate, OTS/profile/close-up, ~1 cut per 5 s.

- Part 10 supplied props: 24a971ceded62fadcd4876b7f9827d41.fbx and ca7b1eaf7e0a2411ddd4a41decc40ae5.fbx from Downloads, beside Oi. User requires realistic scale, checked against body/hand size.

- Part 10 latest: use Reclining_Floor_02 pose selected by user; Oi looks at monk with facial expression, monk looks down at Oi. Avoid ground in camera framing; ground surface looks bad. Supplied FBX props must have plausible scale beside Oi.

- (ดวงเมียน้อย) ทำเรื่องใหม่ ดวงเมียน้อย เฉพาะ 8 นาทีแรกของเสียง (0:00-8:00.5) แบ่งเป็นท่อน 1-9 ไม่ยาวลวดเดียว ใช้ whisper large-v3 (Vulkan) ใน Tidmunz Studio ถอดเสียง ห้ามใช้ small เก็บแผนและสถานะ (จำนวนไฟล์เสียงที่ตัดแล้ว) ไว้ที่ Desktop\ดวงเมียน้อย_ดาต้าเสียง

- **ตัดเสียง + ถอดข้อความ (user 2026-11-17, แทนกฎ "Tidmunz เท่านั้น"):** ใช้คำสั่งเดียว `python scripts/cut_audio.py <ไฟล์เสียงเต็ม> <เริ่ม> <จบ> <Desktop\<เรื่อง>\เสียงที่ตัดแล้ว\ท่อนN.wav>` (เวลาเป็นวินาทีหรือ m:ss, ตัดตรงช่วงเงียบ, ถอดด้วย large-v3 ของ Tidmunz ที่มีในเครื่อง (ไม่ต้องเปิด Tidmunz, ไม่โหลดโมเดลซ้ำ), ได้ .wav + .json เวลาท้องถิ่น) ใช้ได้เลยไม่ต้องถาม ห้ามเขียนสคริปต์ ffmpeg/whisper เองแยก ห้ามติดขั้นนี้นาน (~1 นาที) Tidmunz Studio ใช้ได้ถ้าผู้ใช้สั่ง
- ผู้ใช้ไม่ได้ทำเต็มเรื่อง แบ่งกันทำกับคนอื่น ผู้ใช้จะบอกเองว่านาทีที่เท่าไหร่ ห้ามเดาช่วงเอง ตัดให้ตรงกับเรื่องรอบนั้น และดูข้อมูลเรื่องใน Google Drive ({DRIVE}\<เรื่อง>) ก่อนทุกครั้ง
- (แก้ไข) แผน 8 นาทีแรกของดวงเมียน้อยที่ทำไว้เป็นแค่ร่าง ยังไม่ใช่ช่วงที่ผู้ใช้สั่ง รอผู้ใช้บอกนาทีจริง

- Scene spot survey order (user, 2026-11-10): first render WIDE overview images of the whole scene, decide usable spots from those, mark the spots (A, B, C…) on the wide images, and only then find an MCU/OTS camera angle for each marked spot. Never pick spots from close per-spot renders alone. A scene loaded by script has no camera: create one via Create > Camera > Linear Camera after each load.
- Rental survey (2026-11-10): use the already loaded หน้าห้องเช่าเมียน้อย and existing Camera; NEVER load a scene, save the project, write G:, or use computer-use. One watcher job at a time, poll every 5–10 s. First 4–6 high wide views (height 400–600 cm, 10–15 m setback) and one roof-hidden overhead; inspect every image, then choose 4–8 ground spots and project labelled dots using actual camera/FOV. Only then inspect MCU at every spot (180–250 cm, eye height 150–160). Write Thai spot table and images under Desktop\ดวงเมียน้อย_ดาต้าเสียง\จุดในฉาก and part 1 plan v2 (38.8 s, 4–6 cuts, half-body/MCU/OTS, exact spot/camera coordinates). Do not render video or build/save the story in this survey task.
- **ดวงเมียน้อย (user, 2026-11-10):** save iClone project files under `{SAVE}\` (part 1 = `1.iProject`), not the older `{SAVE}\` path.
- **User (2026-11-10, ดวงเมียน้อย ท่อน 1 feedback):** (1) body idle must not twitch: mother jittered, and the two kids moved in sync -> every character gets a different motion/speed/start offset, with crossfaded joins; (2) side/profile camera angles were held too long and faces were barely visible -> prefer 3/4-front angles where the face reads, keep profile shots short.

## ดวงเมียน้อย lessons (2026-11-10, part 1; user said version 1 "ดีขึ้นมาก")
- Pipeline that worked (scripts/): load scene by `RFileIO.LoadFile` job -> GUI Create > Camera > Linear Camera (scene has 0 cameras) -> `ic8_story_cast.py` (ONLY=<key>, one avatar per watcher job) -> `ic8_varied_idle.py` (ONLY=<name>) -> `ic8_story_cams.py` (MODE stills = contact sheet) -> GUI File > Import wav, choose **Sound Track** in the Apply Audio popup -> Save As -> `ic8_render2.py` (render.json range = audio length). Hide the survey reference avatar "Sunee" after loading the scene.
- Idle: never loop one clip with butt joins and never give two characters the same motion+speed (they sync). Different motion and speed per character (e.g. 0.55 / 0.75 / 1.0), SetTransitionRange on every joined clip. Hands-on-hips/arms-crossed idles look cocky on sad kids; use neutral Stand00 for children.
- Camera: shot faces must read. Turn actors ~30 deg toward the camera (yaw 30 / 330 / 345 when the camera looks +Y) and place cameras in front / 3/4-front; never hold profile or back views. Check that another actor's shoulder/hand does not fill a third of the frame.
- Group spacing: put the three people within ~1 m of each other, otherwise wide shots have an empty middle.
- Emotion: face expression keys over the Look-front clip (`ic8_angry.py`). Names that exist: Brow_Down, Eye_Squint_Inner, Eye_Lid_Press, Nose_Wrinkle, Mouth_Corner_Depress, Mouth_Lips_Thin_U*, Mouth_Corner_Down, Jaw_Clench (L/R). Names like Brow_Drop/Mouth_Frown do NOT exist; list real names with fc.GetExpressionNames(group) for groups Brows, MouthBase, MouthMove, EyeLid, Nose, Jaw. Ramp up over the part (stern -> angry at the key moment).
- Before rendering, check that the output name does not overwrite another story's file ({VIDEO}\1.mp4 belongs to มหาอกหัก): render to `ดวงเมียน้อย_N.mp4` and ask. Save path for this story: {SAVE}\N.iProject.
- **User (2026-11-10, ดวงเมียน้อย ท่อน 2 planning-only):** while iClone is rendering part 1, prepare the Thai shot plan and scripts only. Do not interact with iClone, queue a job into `%LOCALAPPDATA%\Tidmunz Studio\snapgen_data\ic8_jobs\run\`, render, save a project, or write to G:. Do not treat transcript segment edges as verified audio pauses; confirm timing in Tidmunz Studio before a later build.

- **Part 2 lessons (2026-11-10, user said part 2 v1 had "many mistakes"):** (1) Actors with a Look-at key turn the HEAD ~50-80 deg toward the target no matter the body yaw; a weight-0 AddLookAtKey did NOT cancel it in my test. So put cameras on the side the actor is looking toward (mother looks +X at the mistress -> camera east/south-east of her), do not rely on body yaw. (2) Female Stand01 (and sometimes Stand00) contain a raised-hand gesture; Stand02 = hand on hip, Stand03/Stand04 are quiet. (3) Two people facing each other seen from the front camera are in profile; keep such two-shots short (<=5 s) and keep the two actors <=110 cm apart or the middle is empty. (4) Delete body/face clips with sk.DeleteClip(sk.GetClip(i)) (do NOT RemoveAllAnimations when visemes exist). (5) Another app window (OpenAI Codex/ChatGPT) can steal focus and block computer-use keys: bring iClone forward with the Win32 SetForegroundWindow call, then press ctrl+s and verify the file time.

- **Lip-sync speaker windows (2026-11-10, part 2):** never guess who speaks from a segment label. Read the Whisper transcript: in these recordings the character lines come first and the narrator follows (e.g. part 2: mother speaks local 0-2.6 and 3.2-19.9, the narrator 19.9-34, the mistress 34.1-48.7). My first windows (mother 0-2.6 + 7.3-11.4) left her mouth shut while she was talking, the user noticed 'mouth not matching'. Re-import with Animation > Create Script > Audio File re-creates all keys (no duplicates), then re-trim with the corrected windows.


- **User (2026-11-10): do NOT render until the user has checked.** Stop after building/saving and show stills or ask them to check in iClone; render only when told. (Earlier auto-renders of part 2 v1-v3 were not wanted.)


- **User (2026-11-10):** (1) relaxed hand pose for every character: with the avatar selected, RLPy.RFileIO.LoadFile(...\Gesture\Hold\Hold Gently.iHand) at t=0 (straight hands look bad, esp. in back/walking shots); (2) do not reuse the same motions every part: keep docs/motion_catalog.md up to date (what each clip looks like, good/avoid) and consult it before choosing; add new entries whenever a motion is tried.


- **Walk root-motion lesson (2026-11-10, part 3; user: motion not smooth, ending broken):** every Walk.iMotion clip carries ROOT motion and the root RESETS to the avatar transform at each clip boundary, so chaining several Walk clips makes the character jump back (looks like flicker / broken ending). Use ONE walk clip stretched to the walk time (load at speed 1, read length, speed = natural/(end-start): female Walk 5.37 s, male Walk 4.68 s at speed 1; mother speed 0.40 = 38 cm/s, dad 0.49 = 50 cm/s); keep the transform constant during the clip, and when a Stand clip follows add a transform key at the clip end = start + measured displacement (head sampled before/after). Use Transform.ClearKeys() to wipe stale keys and sk.DeleteClip to replace clips (RemoveAllAnimations deletes visemes). Script: scripts/ic8_p3_idle.py. Also aim cameras at the HEAD bone position read at t=0 (scripts/ic8_p3_cams.py 
esolve) so people are centred; and take lip-sync windows from token-gap times (e.g. dad starts at the 0.3 s gap ~102.9 s file time), not from segment edges.


- **User (2026-11-10):** for checking, render a 480p preview (854x480, 30fps; script copy of ic8_render2.py with those two values), then render the real 1080p60 only after the user passes it. Send the user a compressed copy via SendUserFile.


- **Camera-script lesson (2026-11-10, part 3 v3 'everything broke'):** adding ONE extra camera shot whose time range overlapped earlier shots (a tracking shot keyed over 59.1-72.4 by a second script) made the cameras of every shot wrong, because camera keys are one shared timeline: running ic8_p3_track13.py AFTER ic8_p3_cams.py must only touch 59.1+, and a mistaken SHOTS line (9.1, 72.4...) (typo for 59.1) overrode shots 1-12. After ANY camera edit: re-run the full cams script, then render the check stills for ALL shots and the contact sheet, and look at the whole sheet, not only the shot you edited. Never leave a shot start earlier than the previous shot end. Preview 480p: copy ic8_render2.py to ic8_render_preview480.py (854x480, 30 fps).

- **User feedback (2026-11-10, ดวงเมียน้อย part 3 preview):** the first dialogue coverage must visibly show the speaker's mouth moving at the actual start of speech; do not hold on a silent speaker and label it as dialogue. Turns and the mother/children movement near the end must be smooth, with no fast yaw change, root-motion reset, teleport or snap at a walk/stand join. Every character must keep relaxed hand poses during standing, turning and walking; straight rigid hands fail review.

- **กติกาตรวจงานใหม่ (2026-11-10, user):** หลังสร้าง/แก้ไขฉากและบันทึกโปรเจกต์แต่ละท่อนเสร็จ ก่อนเรนเดอร์ใด ๆ ให้ถามผู้ใช้เลือกชัดเจนว่า “ให้เรนเดอร์วิดีโอตรวจงาน 480p หรือจะเปิดเล่นใน iClone เพื่อตรวจเอง?” ห้ามเรนเดอร์อัตโนมัติเมื่อยังไม่ได้เลือก หากเลือก 480p ให้ใช้ 854×480, 30 fps, ชื่อไฟล์ Preview แยกไม่ทับวิดีโอต้นฉบับ และตรวจความยาว/เสียงก่อนส่ง ห้ามเรนเดอร์ 1080p60 จนกว่าผู้ใช้สั่งหลังตรวจผ่าน
- **NTFY notification (2026-11-10):** เมื่อเรนเดอร์วิดีโอตรวจงานเสร็จและตรวจสอบไฟล์ผ่านแล้ว ให้ส่งการแจ้งเตือนผ่าน NTFY โดยใช้ topic/endpoint ที่ผู้ใช้ระบุหรือช่องทางที่ตรวจพบว่าตั้งค่าแล้ว ห้ามเดา topic, ห้ามส่งชื่อไฟล์หรือรายละเอียดงานไปยัง topic ที่ไม่ยืนยัน และห้ามอ้างว่าส่งแล้วถ้าไม่มีผลตอบรับสำเร็จจากบริการ
- **NTFY topic confirmed (2026-11-10):** แจ้งเตือนงาน iClone หลังเรนเดอร์วิดีโอตรวจงานเสร็จและตรวจสอบผลสำเร็จผ่าน POST https://ntfy.sh/Pic-Gptz (ผู้ใช้ระบุ Topic โดยตรง). ส่งหนึ่งครั้งต่อชิ้นงานหลังตรวจไฟล์จริง ไม่ส่งเมื่อแค่งานเข้าคิว และตรวจ HTTP 2xx ก่อนรายงานว่าส่งแล้ว. หลีกเลี่ยงการส่งข้อมูลส่วนตัวหรือข้อมูลลับลง Topic สาธารณะ
- **การตรวจโมชั่นด้วยภาพเคลื่อนไหว (2026-11-10):** ห้ามรับงานจากภาพนิ่ง contact sheet เพียงอย่างเดียว; ก่อนให้ผู้ใช้ตรวจ ให้ตรวจภาพวิดีโอจริงแบบต่อเนื่องอย่างน้อย 30 fps ทุกช่วงเปลี่ยน Stand/Walk, หันตัว/หันหัว, ช่วงบทพูด และช่วงท้าย; ดูคลิปก่อน/หลังรอยต่อ 1–2 วินาทีวนซ้ำ. เช็ก root snap/teleport, foot slide, มือแข็ง, สายตา, หลุดเฟรม, แอ็กชันจบไม่ครบ. ตรวจภาพจริงควบคู่กับ Timeline/root/camera keys. การวัด frame difference แค่ชี้จุดน่าสงสัยซึ่งอาจเป็นคัตกล้อง ไม่ใช่หลักฐานว่าโมชั่นกระตุก. ห้ามคีย์ทับกล้องจริงเพื่อทำ still QA. ใช้ scripts/review_video_motion.py ตรวจ MP4; เมื่อแก้จุดผิดให้กลับมาดูภาพช็อตทั้งหมดและยืนยัน timestamp ก่อนถามเรนเดอร์ 480p.
- **Motion Direction 10-Pass QA (2026-11-10):** ตรวจข้อบกพร่องด้านการกำกับการแสดงและโมชั่น ไม่ใช่ข้อผิดพลาดการใช้โปรแกรม: แบ่งการกระทำเป็น dramatic beats และ cinematic coverage (CU/MCU/OTS/reaction/cutaway), ใช้ match-on-action และคง world position, gait phase, pose, eyeline, screen direction หากต้องแยกคลิป. ห้ามฝืนยืน-หัน-เดินยาวมุมกว้างช็อตเดียว. ทำ 10 รอบ detect/repair/recheck ครอบคลุม intent, anticipation, body mechanics, transition, root path, rhythm, gaze/speech, hands/contact, framing, continuity/ending ตาม docs/motion_direction_10pass.md. ตรวจวิดีโอจริงและไม่เรนเดอร์อัตโนมัติ.
- **15-minute production timebox (2026-11-10):** เมื่อลงมือทำท่อนใดให้เริ่มปฏิบัติทันทีเมื่อผู้ใช้สั่ง ไม่วนวางแผนแทนงาน. แบ่งงานเป็นรอบปฏิบัติไม่เกิน 15 นาทีต่อรอบ (รวมสำรวจโหลดโมเดล/ทำโมชั่น/QA ตามความเหมาะสม) พร้อม checkpoint ที่ตรวจจาก iClone จริง: สิ่งที่เปลี่ยน, ไฟล์/หลักฐาน, อุปสรรค, ความคืบหน้าจริง. หากยังไม่เสร็จหลัง 15 นาที ห้ามอ้างว่าเสร็จ, ห้ามปล่อยให้รอไม่มีกำหนด, ห้ามเรนเดอร์งานไม่ผ่าน; ให้สรุปความจริงและทำงานต่อในรอบใหม่เฉพาะเมื่อยังดำเนินการในเซสชันนั้นได้/ผู้ใช้สั่งต่อ. 15 นาทีเป็น **เพดานต่อรอบ** ไม่ใช่คำรับประกันว่างานภาพยนตร์ 72 วินาทีคุณภาพดีต้องเสร็จภายใน 15 นาที. ใช้จอ 2 โดยหลีกเลี่ยงการขโมยโฟกัสจอ 1. ความถูกต้องด้านโมชั่นและคุณภาพยังต้องผ่าน QA 10 รอบ; ไม่ลดคุณภาพเพราะใกล้ครบเวลา. กติกาเดิมขออนุญาตก่อนเรนเดอร์ยังใช้.
- **Mandatory iClone scene delivery gate (2026-11-11):** ก่อนใช้คำว่า "เสร็จ/พร้อมตรวจ" ต้องยืนยันในโปรแกรมจริง 1) Project Sound Track มีเสียงหลัก full part (นำเข้า Sound Track ผ่าน GUI), 2) Avatar ผู้พูดทุกคนมี Viseme Clip/Keys เฉพาะช่วงพูดจริง โดยนำไฟล์เต็มเข้า Create Script > Audio File แล้วแก้ที่ Timeline/iClone ไม่ใช่คีย์ปากเดาสุ่ม, 3) สร้างและยืนยัน expression keys และรีแอ็กชันตามบท, 4) Timeline แสดงช่วง 0–end และ playhead เล่นเดินได้, 5) ช็อตทั้งหมดโดยเฉพาะตอนจบไม่ติดกำแพง/หลุดเฟรม, 6) ตรวจโมชั่น/กล้องและเสียงจริงก่อนอนุมัติเรนเดอร์. ถ้ายังไม่ผ่านข้อใด ให้รายงาน "ยังไม่เสร็จ" กับหลักฐานและจุดค้าง. ต้องไม่ข้ามเสียง/ปาก/สีหน้าซ้ำอีก, ทำบนจอ 2 โดยไม่แย่งโฟกัสจอหลัก.
- **iClone dual-monitor startup popup preflight (2026-11-11):** เมื่อเปิดหรือรีสตาร์ต iClone ต้องตรวจหน้าต่างของ iClone ทุกหน้าต่างทั้งจอ 1 และจอ 2 ก่อนทำงาน ไม่ใช่ดูแค่ main window. เคยพบ connection error ชื่อ iClone 8 (ข้อความ Failed to establish a connection due to unknown error, ปุ่ม OK) และหน้าสมัคร SIGN UP NOW AND GET ชื่อ iClone (กด No, thank you.). หากกดปุ่มไม่ได้ หลังยืนยันชนิดหน้าต่างแล้วจึงส่ง WM_CLOSE เฉพาะ dialog HWND ห้ามปิดโปรแกรมหลัก/Save dialog; ตรวจว่าปิดจริงและหน้าต่างหลักยังอยู่. หลีกเลี่ยงการแย่งโฟกัสจอ 1; เช็ก watcher และชื่อโปรเจกต์จริงหลังเคลียร์ popup. ดู docs/iclone_startup_popup_recovery.md.
- **Action-based chapter splitting (2026-11-11):** **ผลลัพธ์สุดท้ายท่อน 3 คือวิดีโอเรื่องต่อเนื่องหนึ่งไฟล์** ไม่ตัดเป็น 3.1/3.2/3.3 โดยอัตโนมัติตามเวลา/เสียง และไม่แยกทุกช็อต. ให้แบ่งฉากย่อย 3.1, 3.2, ... เฉพาะเมื่อเกิด **action/movement beat** ที่ต้องเปลี่ยนท่าจริง เช่น ยืน→หัน→เดินออก→เข้าประตู, พาลูกลุกแล้วเดิน, หรือการเคลื่อนไหวที่ทำเทคเดียวดูไม่เนียน. ถ้ายืนพูด/ฟัง/แสดงสีหน้าต่อเนื่อง ให้เก็บเป็นช่วงเดียว ไม่สร้างไฟล์ย่อยหรือหั่นเสียงเพียงเพราะเปลี่ยนผู้พูด/กล้อง; การเปลี่ยนกล้องเป็น coverage ภายในช่วงเดียวได้. แยก working-takes เฉพาะจุดที่จำเป็นเพื่อกำกับโมชั่นและตัดต่อ match-on-action (foot phase, root, eyeline, screen direction) จากนั้นประกอบเป็นวิดีโอท่อน 3 ไฟล์เดียวพร้อมเสียงหลักไม่ขาด ไม่เหลือรอยต่อแข็ง. แผน 3.1=0–12.32, 3.2=12.32–40.48, 3.3=40.48–67.4 ที่ทำก่อนหน้าเป็น **การแบ่งผิดตามคำสั่งล่าสุด**: ห้ามใช้เป็นกรอบบังคับ; WAV เหล่านั้นเป็นเพียงไฟล์อ้างอิงที่สร้างไว้ ไม่ใช่ชิ้นงานที่ต้องส่ง. ใช้ชื่อไฟล์ย่อยโดยลำดับ action ที่เกิดจริงเท่านั้น; ก่อนผู้ใช้ได้ไฟล์ ต้องตรวจภาพเคลื่อนไหว, บทพูด/ปาก, สีหน้า, เสียง และทุกคัต. ยึดเวลาไม่เกิน 15 นาทีต่อรอบเพื่อลง checkpoint จริง ไม่อ้างว่า 15 นาทีพอสำหรับงานคุณภาพทั้งหมด.
- **iCloneStoryBridge startup compatibility warning (2026-11-11):** พบหน้าต่างบนจอ 2 ข้อความ iCloneStoryBridge Python plugin is not compatible with this version of iClone, ถาม Do you still want to proceed? ให้ตรวจว่าเป็นหน้าต่างนี้จริง, กักคิว Python .py ที่ค้างก่อน, คลิก OK แบบ accessibility โดยไม่แย่งโฟกัส แล้วตรวจ mcp_autostart_status.txt ใหม่ว่า STARTED และรัน read-only watcher job ให้ผ่าน. ตรวจ popup ทั้งสองจอทุกครั้ง ไม่คลิก dialog ไม่ทราบชนิด. ดู docs/iclone_startup_popup_recovery.md.

- **Event-clip workflow (2026-11-11, user — supersedes long-timeline approach):** หนึ่งเลขคลิป = หนึ่งเหตุการณ์/ก้อนการแสดงที่สมบูรณ์ (ปัจจุบันท่อน 3: 3.1=ยืนพูดโต้ตอบจนจบบท, 3.2=พ่อตัดสินใจ+เมียน้อยเดินหนี, 3.3=แม่กับลูกตอบสนอง/ปลอบกัน, 3.4=แม่พาลูกเดินกลับ ถ้าเป็น movement ใหม่จริง). ภายในคลิปเดียวเปลี่ยนกล้อง/แทรก reaction ได้ ไม่แตกไฟล์ใหม่เพราะกล้อง/ผู้พูดเปลี่ยน; **ห้ามแบ่งตามเวลาเสียง** เวลาเสียงใช้ sync เท่านั้น (แผนเดิม 3.1=0–12.32/3.2=12.32–40.48/3.3=40.48–67.4 ถือเป็นการแบ่งตามเสียง ใช้ไม่ได้). Workflow บังคับต่อคลิป: STEP1 เหตุการณ์เดียว → STEP2 ทำตัวละครคลิปนั้น (blocking/motion/face/eyeline/lip-sync/hands/reaction) → STEP3 กล้องภายในคลิป → STEP4 ตรวจโมชั่น+การแสดงคลิปนั้นจนผ่าน → STEP5 render ไฟล์ตรวจงาน (เช่น 3.1_preview480.mp4, 854x480 30fps; **ต้องถามผู้ใช้เลือกก่อนเรนเดอร์** ตามกติกาเดิม) → STEP6 ตรวจจากวิดีโอ render จริง (เสียง/ปาก/สีหน้า/เคลื่อนไหว/กล้อง/reaction/ต้น-จบ) → STEP7 save 3.1.iProject ก่อนเริ่ม 3.2.iProject. **ห้ามสะสมทุกเหตุการณ์ลง Timeline ยาวแล้วเรนเดอร์ทีเดียวตอนท้าย**; คลิปผ่านครบแล้วจึงประกอบเป็นท่อน3_final.mp4 พร้อมตรวจเสียงต่อเนื่อง (ไม่ซ้ำ/ไม่ขาด/ไม่เงียบแปลก/ไม่ lip-sync เหลื่อม). ขอบเขตเวลาของแต่ละเหตุการณ์ยืนยันจากบท/เสียงจริงก่อนล็อก ไม่เดาจาก segment edge.
- **Event-clip render-first workflow (2026-11-11, FINAL CLARIFICATION):** หนึ่งเลขคลิป = หนึ่งเหตุการณ์ที่จบสมบูรณ์ และต้องทำ/ตรวจ/Save/Render คลิปนั้นก่อนเริ่มเลขถัดไป. ห้ามทำ Part 3 เป็น Timeline ยาวทั้งท่อนแล้วค่อย render ทีเดียว; ห้ามแบ่งเลขใหม่เพราะเปลี่ยนกล้อง, reaction ภายในเหตุการณ์เดิม, เปลี่ยนผู้พูด หรือ arbitrary audio time. กล้อง/reaction เป็น coverage ภายในเลขเดิม. ปัจจุบัน 3.1=standing conversation จนเหตุการณ์พูดจบ; 3.2=father+mistress decision/turn/walk-away; 3.3=mother+children aftermath/comfort; 3.4=walk-home เฉพาะถ้าเป็น movement event ใหม่จริง. ต่อเลข: event-only build -> camera coverage -> moving QA -> save N.iProject -> ถามก่อน render ตาม policy -> render preview -> ดูไฟล์จริง -> ผ่านแล้วค่อยเริ่มเลขถัดไป. เวลาเสียงใช้ sync เท่านั้น; fixed splits 0–12.32/12.32–40.48/40.48–67.4 และ WAV ที่ตัดตามนั้นเป็น reference only. Canonical: docs/event_clip_workflow.md, docs/part3_event_clip_plan.md, data/part3_event_clips.json.

- **Audio reference file lesson (2026-11-11, part 3 lip-sync):** `ic8_jobs\3.wav` (72.8s) คือเสียงท่อน 3 ของเรื่องเก่า "มหาอกหัก" ตกค้างจากงาน 11/7 **ห้ามใช้เป็นตัวอ้างอิงเวลา/โครงบทของดวงเมียน้อยอีก** เพราะชื่อชนกันทำให้ trim ลิปซิงก์ผิดเรื่องทั้งรอบ (แก้ให้พ่อพูด 10.92-42.53 ตามโครงเสียงเรื่องเก่า = พักปากระหว่างที่ผู้บรรยายพูด). เสียงจริงท่อน 3 ดวงเมียน้อย = `{DESKTOP}\ดวงเมียน้อย_ดาต้าเสียง\เสียงที่ตัดแล้ว\ท่อน3.wav` (67.4s) ใช้ไฟล์นี้เท่านั้นสำหรับ silencedetect/โครงบท + transcript `ถอดเสียง_8นาทีแรก.json` (ท่อน 3 = ต้นฉบับ 87.8-155.2 วินาที). หน้าต่างปากปรีชาจริง = **15.11-40.02** ("เลิกกันเถอะ"→"ก็ยกให้เธอกับลูก"; ผู้บรรยายจบ 14.08, กลับมา 41.06) → trim viseme = 15.05-40.10. ทุกครั้งก่อน trim/align เสียง ต้องยืนยัน duration ของไฟล์อ้างอิงกับ Project Sound ก่อน (Project Sound ท่อน 3 = 67.4s; ic8_jobs 3.wav = 72.8s = เรื่องเก่า). Project Sound ของ 3.1.iProject ถูกต้องแล้ว (พรีวิว 01:36 ตรง tong3 lag 0, corr 0.9999).

- **วิธี/บทเรียนใหม่ (2026-11-11, user):** ทุกครั้งที่เจอเทคนิค/แนวทางที่ทำให้ AI ทำงานเก่งขึ้น/เร็วขึ้น ต้องเขียนลง project ทันที. ไฟล์รวม: **docs/rlpy_lessons.md** (สำคัญสุด 3 ข้อ: (1) ห้ามอ้างอิงเวลาจากไฟล์เสียงผิดเรื่อง — ตรวจ duration+FFT correlation ก่อน trim, (2) กล้อง "แว๊บ/ไถล" เกิดจาก key transition default เป็น linear → ตั้งเป็น ETransitionType_Step เพื่อ hard cut, (3) สรุป RLPy API ที่สำรวจแล้ว กันเสียเวลารอบหน้า). เปิดอ่านก่อนเริ่มงานทุกครั้ง.

- **กติกากล้อง/การส่งงานเพิ่มเติม (2026-11-11 ตอนดึก, user):** (1) **ทุกคลิปต้องตั้ง End Time ในโปรแกรมจริง** — `RGlobal.SetEndTime + SetPreviewEndTime` ตรงจุดจบเหตุการณ์ เพื่อให้ผู้ใช้กด Play แล้วหยุดเองตรงนั้น และต้อง**รายงานเวลา+เฟรมสุดท้าย**เสมอ (เช่น 3.1 = 43.00s = เฟรม 2580 @60fps) ห้ามปล่อยให้เล่นไหลถึงท้ายท่อน. (2) **จุดตัดกล้องต้องอยู่ในช่องหายใจจริงของเสียง** — หา gap จาก silencedetect (noise=-30dB d=0.15) ของเสียงจริง ห้ามตัดกลางคำพูด ("ยังพูดไม่ทันจบแล้วแว๊บ" = พัง). (3) **ตัวละครหลักต้องอยู่กลางเฟรม** — aim กล้องที่ head bone จริงของตัวหลัก ห้ามชิดขอบ/โดนเบียดโดยตัวอื่น. (4) **มุมกล้องต้องหลากหลาย** — low angle / slight high angle / OTS สองฝั่ง / CU-MCU-medium-tight สลับกัน ห้ามมุม MCU เฉียงเดิมทุกช็อต; **push-in ช้า ๆ** เฉพาะบีตอารมณ์สำคัญ (ใช้ key Linear กลางช็อต) และกล้องนิ่งช่วงตัวละครรับรู้/จบ; transition ทุกคีย์ตัด = Step. (5) **Workflow อนุมัติมุมก่อน:** มุมกล้องใหม่ต้องเรนเดอร์ still ตัวอย่างให้ผู้ใช้ดูก่อนลงคีย์จริงทั้งคลิป. (6) **ท่าสัมผัสสองตัว (กอด/จับไหล่/ปลอบ)** ต้องหาจากคลัง mocap ({DRIVE}\...\โมชั่น) หรือ AccuPOSE ก่อนเสมอ ห้ามคีย์มือเองถ้ามีคลิปจริง — ดูแผนใน docs/motion_catalog.md.
- **Dedicated multi-camera dialogue rule (2026-11-11):** สำหรับ dialogue/event coverage เช่น 3.1 ให้สร้าง custom camera object แยกตามหน้าที่ เช่น Mom CU, Dad CU, two-shot/depth, kids reaction, OTS/profile แล้วใช้ Project > Switcher / AddSwitchCameraKey ตัดระหว่างกล้อง. ห้ามใช้กล้องตัวเดียว teleport/hard-step ไปทุกมุมเป็นวิธีหลัก เพราะแก้ framing/DOF/continuity ยากและทำให้ coverage ดูซ้ำ/ง่อย. กล้องแต่ละตัวควรมีชื่อสื่อหน้าที่, transform/focal/DOF ของตัวเอง; ใช้กล้องเดิมซ้ำได้เมื่อกลับมาที่มุมเดิม. เปลี่ยนกล้องไม่ใช่ event boundary. ก่อน Save ต้องตรวจ camera count, switch-key sequence และ still framing ทุก beat; moving playback QA ยังต้องทำแยกต่างหาก.
- **Gaze-first camera and moving occlusion rule (2026-11-11):** ใน dialogue scene ให้ตั้ง eyeline ก่อนออกแบบกล้อง: ใช้ iClone Look At ผูกตัวละครกับ Head bone ของคู่สนทนาจริง เพื่อให้สายตายังถูกต้องเมื่อเปลี่ยนหรือแพนกล้อง. อย่าจัดกล้องโดยสมมติว่าตัวละครมองถูกอยู่แล้ว. หากใช้ OTS หรือ foreground shoulder/shirt ต้องตรวจทั้งช่วงโมชั่นหลายเฟรม อย่างน้อย start/mid/end และเพิ่มจุดเมื่อ motion มาก; ห้ามอนุมัติจาก still เฟรมเดียว. ถ้ามีโอกาส foreground/แขน/เสื้อบังหน้า subject ให้ย้ายกล้อง ลด foreground ให้เหลือ sliver ที่ปลอดภัย หรือเปลี่ยนเป็น clean 3/4/profile/dirty single. Face visibility สำคัญกว่า forcing OTS. หลังตั้ง Look At ต้อง re-QA ทุก dedicated camera เพราะ head orientation เปลี่ยน framing ได้.
- **Part 3 original-audio continuity + every-frame review (2026-11-11):** คลิปย่อย 3.1/3.2/3.3/3.4 เป็น visual event เท่านั้น; master ต้องยาว 67.40s = 2,022 frames ที่ 30fps และใช้ WAV ท่อน3.wav ฉบับเต็ม 3,235,200 sample frames @48kHz โดยไม่ตัด/ซ้ำ/ยืด/บีบ/กระโดดเสียง. ตอนประกอบตัดเสียงของ MP4 ย่อยทิ้งทั้งหมด แล้วใส่ original WAV เป็น audio track เดียว. ตรวจ EDL ให้ครบ [0,2022) ไม่มี hole/overlap; 3.1.mp4 ปัจจุบันยาว 72.433s จึงเลือก VIDEO เพียง 1290 เฟรมแรกและห้ามทับต้นฉบับ. 3.2 ต้องไม่ข้ามช่วง 43–52.94; ต้องมีภาพตามบทตลอดช่วง. QA ช็อตเสี่ยงที่ 30fps ทุกเฟรม (contact sheet 30 เฟรม/แผ่น), เช็กก่อน/หลังทุกคัต; re-QA ทุกเฟรมของช็อตหลังแก้. ห้ามเรนเดอร์คลิปใหม่ก่อนผู้ใช้ตรวจอนุมัติ. เอกสาร docs/part3_audio_continuity.md; EDL data/part3_frame_edl.json.
- **การแยกมอง/คุย/เดินแบบตัดจริง 3.2–3.3 (2026-11-11):** ต้องแยกไฟล์ iProject/iVideo ตาม ACTION จริง: คลิปมอง/ฟัง/คุยอยู่กับที่ให้การกระทำนั้นจบก่อน; ห้ามให้คนในคลิปเดียวมอง→หมุนตัวกลับ→เริ่มเดินเพราะ transition ไม่เนียน. เมื่อ action เดินเริ่ม ให้ขึ้นเลขคลิปใหม่โดย **เฟรมแรกของคลิปใหม่นั้นต้องเห็นตัวละครกำลังเดินอยู่แล้ว**, เดินต่อเนื่องตลอดคลิปจนจบ; ห้ามแทรก reaction ยืนมองกลับเข้ากลางคลิปเดิน. เปลี่ยนมุมกล้องระหว่างคลิปเดินได้โดยไม่เปลี่ยนเลข. การหมุน/เปลี่ยนทิศที่ทำไม่ได้สมูทต้องจัดให้อยู่นอกจอหรือแยก action ไม่สร้าง spinning/body teleport ในเทค. ล่าสุด 3.2=43.000–54.200s (ยืนมอง/ตอบสนอง), 3.3=54.200–59.133s (พ่อกับเมียน้อยเดินตั้งแต่ต้น). เสียงท่อน 3 WAV เดิม 67.40s **ไม่แบ่ง/ไม่ขาด/ไม่ซ้ำ**, master ใช้เสียงต้นฉบับครั้งเดียว. ห้ามเรนเดอร์คลิปใหม่ก่อนผู้ใช้ตรวจอนุมัติ. ตรวจจุดตัด global frame 1625→1626 @30fps. อ้างอิง data/part3_frame_edl.json.

- **User (2026-11-11, 3.4):** เมื่อผู้ใช้ขอ "วิดีโอ" ห้ามส่งภาพนิ่ง contact sheet แทน. ภาพนิ่งเป็นแค่ QA เสริม ต้องเรนเดอร์วิดีโอ 480p (854x480, 30fps) ของคลิปนั้น แล้วตรวจไฟล์วิดีโอจริงตามกติกาการตรวจโมชั่นก่อนรายงาน. ห้ามบอกว่า "ผ่าน/พร้อม" จากภาพนิ่งเพียงอย่างเดียว. ไม่บันทึก 3.4 ทับไฟล์เดิม.

- **User (2026-11-11, 3.4 เปลี่ยนแผน):** เลิกท่ากอดใน 3.4 ทั้งหมด (เสียเวลา/ทะลุ/กระตุก). ให้ **แม่นั่งข้างลูกสองคน** แล้วใส่ **motion เศร้า** ให้ลูกสองคนเท่านั้น. ห้ามใช้ Hug Kid mocap อีก. ยังไม่เรนเดอร์จนกว่าผู้ใช้สั่ง.

- **User (2026-11-11, 3.4):** ลบ Look At ออกจากตัวละครใน 3.4 เพราะทำให้ motion เพี้ยน (ข้อความผู้ใช้ขาดท้ายประโยค). ใน 3.4 ห้ามใส่ Look At ใหม่.

- **(2026-11-11, user, 3.5 ผ่านแล้ว):** หลังนำเสียงเข้า Project Sound ต้อง Save โปรเจกต์ทันที (ตรวจเวลาไฟล์บนดิสก์) ก่อนรายงานว่าใส่เสียงแล้ว; ใช้ RenderVideo(start,end,path) เพื่อเรนเดอร์เฉพาะช่วงของ event; เอา Look At ออกด้วย RemoveAllAnimations แล้วโหลด motion เดิมใหม่; มือใช้ Hold Gently ที่ต้นช่วง.

- **(2026-11-11, user, ท่อน 4) ห้ามรอให้สั่งเรื่องเสียง:** ทุกครั้งที่สร้างโปรเจกต์ของท่อนใดแล้ว Save สำเร็จ ให้ **นำเสียงท่อนนั้นเข้า Project > Sound ที่เฟรม 0 ทันทีโดยไม่ต้องถามหรือรอให้ผู้ใช้สั่ง** (Ctrl+I → พิมพ์ path ของ ท่อนN.wav ใน `Desktop\ดวงเมียน้อย_ดาต้าเสียง\เสียงที่ตัดแล้ว\` → Enter) แล้ว Save ซ้ำ ตรวจเวลา/ขนาดไฟล์ และเห็นแถว Sound ขึ้นชื่อคลิปที่เฟรม 0. ต้องตั้งหัวเล่นที่เฟรม 0 ก่อน import (ไม่งั้นเสียงเริ่มที่หัวเล่น). รายงานว่า "เสร็จ" ไม่ได้ถ้ายังไม่ทำข้อนี้.
- **(2026-11-11, user) โมชั่นช้าได้:** ไม่ต้องใช้โมชั่นที่ความเร็ว 100%; ยืดคลิปเดียวให้ช้าลง (เช่น 0.2–0.5) จนครบเวลา + หาง 5 วินาที; ผู้ใช้ไม่ต้องการให้ขยับเยอะ. โมชั่นงานอยู่ที่ `{MOTION}\ทำงาน\Motion\Studio Mocap\Motions For Construction\`; ตัวที่ยืนอยู่กับที่ (รากเลื่อนน้อย): Drill Floor, Chisel Wall, Sawing, Welding 01, Inspect Plans 01. ห้ามใช้ท่าที่เดิน/เลื่อนราก (Paint Wall, Plastering, Pick Up & Carry ฯลฯ). วัด root drift ก่อนเลือกเสมอ. ห้ามใช้โฟลเดอร์ Daily Life (เนื้อหาไม่เหมาะ).
- **(2026-11-11) กันพังตอนเซฟ:** iClone พัง (0xc0000005) 2 ครั้งตอน SaveProject ฉากโรงงานจากไฟล์ที่คัดลอกจาก {MOTION} Drive-stream. วิธีที่ผ่าน: โหลดฉากจากไฟล์ที่ผู้ใช้ดาวน์โหลดมา (Downloads) + คัดลอกไฟล์โมชั่นมาไว้ในเครื่อง (`{SAVE}\*_local.rlMotion`) ก่อนใช้. ถ้า iClone เด้งปิด ตรวจกระบวนการทันที (อย่าเฝ้ารอ) และลบไฟล์ .iProject ที่เขียนไม่จบก่อนลองใหม่. ห้ามสั่ง RScene.RemoveObject กล้องก่อนเซฟ.
- **(2026-11-11) เปิด iClone ใหม่:** ถ้าคิว run/*.py มีงานค้าง watcher จะ BLOCKED ไม่เริ่ม; ลบ .py ที่ค้างก่อนเปิด iClone เสมอ. อ่านข้อความหน้าเตือนผ่าน UIA (QMessageBox) ก่อนกดทีละอัน: connection OK, signup 'No, thank you.', plugin not compatible OK, unsaved project Cancel.

## ★ MANDATORY DELIVERY CHECKLIST (user, 2026-11-11) — read `docs/DELIVERY_CHECKLIST.md` BEFORE starting any part/clip and BEFORE saying "done"
The user has repeated every item below many times and is furious about repeating. **Show the checklist as a visible task list (update_plan) at the start of every clip, do every item without being asked, never offer an item as a follow-up, never ask "should I do X" for an item on the list.** Items (details in the file):
1. Audio: the part's `ท่อนN.wav` (already cut by the user in Tidmunz; never ask the time range again) → Project Sound at frame 0 right after the first save, save again, verify.
2. Cameras ALWAYS built: two cameras (Cam_A/Cam_B) alternated with the Switcher, 80/100 mm, DOF, very slow, keys every 0.25 s, ~6 shots per 35 s, **varied sides/angles at medium–MCU distance (3/4 left, 3/4 right, side, front); NEVER ping-pong between hand close-up and face close-up (user: 'ตลก'); at most ONE tighter shot per clip and only if the story needs it**; heads not cropped, hands visible; viewport set to Switcher; camera via iCam template (`RFileIO.LoadFile(Long Shot01.iCam)`), never `RScene.RemoveObject`.
3. **Use the REAL story character** (e.g. `สุนีย์.iAvatar` red floral blouse, bun, from `ดวงเมียน้อย ตัวละคร`). The factory scene contains a survey avatar named `Sunee` (short hair, white blouse) — **hide it, never animate it**.
4. Motion: stretched one-clip slow (speed 0.2–0.5), little movement, **no walking/stepping**, root drift ≤ ~20 cm measured every second; work motions from `โมชั่น\ทำงาน\...\Motions For Construction` (Drill Floor, Chisel Wall, Sawing, Welding 01, Inspect Plans 01 stand in place); never Paint Wall/Plastering/Pick Up & Carry; never the Daily Life folder. Copy motion/avatar files to `{SAVE}\*_local.*` first.
5. Props = working equipment (mixing bowl, cutting board with flour, rolling pin, tray), not finished sweets, placed near the hands and in camera view. Do not search the disk and do not ask: build them with Tidmunz Studio (user's method, no need to ask): `"%LOCALAPPDATA%\Tidmunz Studio\.venv312\Scripts\python.exe" "Documents\CC5 Characters	ools\prop_3d.py" <name> "<English description>"` (GPT image → Hunyuan 3D, result `CC5 Characters\data\props_3d\<name>\model.glb`; same as the Prop tab in the app; steps in `CC5 Characters\docs\GARMENT_PIPELINE.md` §2), then load the glb into iClone and check size from stills. Blender primitives (`docs/make_props_blender.py`) only as a fallback when Tidmunz is down.
6. Never render until the user checks. Save by manually clicking iClone File > Save Project and verify file time/size/title (no `*`).
7. Speed: no long silent blocking commands (use Monitor + check iClone is alive); report each step in one short Thai line; when something fails switch approach at once (use the user's file from Downloads, another motion, ...). The user said: "if it won't open, load the new one from the drive and key again". User says stop → TaskStop and delete queued jobs immediately.
8. Every new user instruction → docs/rules.md + this skill + docs/DELIVERY_CHECKLIST.md right away, then commit.

## Crash/startup lessons (2026-11-11)
- Historical crash note: `RFileIO.SaveProject` crashed twice on a factory scene. Current method (2026-11-26): save only by manually clicking iClone File > Save Project / Save Project As; no shortcut, script or helper. Preserve the last valid project after a crash.
- Launch popups, read each one's text with UIA (`QMessageBox`) before clicking: connection error → OK; signup → "No, thank you."; "iCloneStoryBridge ... not compatible" → OK (loads the watcher, check `mcp_autostart_status.txt` has a NEW time); "Unsaved project data found" → Cancel. Window is on monitor 1 (24V2W1G5); if the screenshot shows only wallpaper, `switch_display` / Win32 ShowWindow+SetForegroundWindow.
- File > Import audio puts the clip at the playhead: stop and `SetTime(0)` first (else it starts at the playhead frame; undo with Ctrl+Z).
- Part 4 (ดวงเมียน้อย): `ท่อน4.wav` = master 155.2–208.6 s (53.4 s). 4.1+4.2 merged = local 0–30.3 s (+5 s tail) at the factory (shot plan in docs/part4_event_plan.md). 4.3 (worry about money, last line "แม่ส่งลูกได้แค่มัธยมต้นนะนารี" spoken by Sunee) needs lip-sync.

## PART4_2_MERGE_AND_STATIC_COMFORT_20261111
- 4.1 + 4.2 is ONE continuous factory-working event in {SAVE}/4.1.iProject. Part4 local 0.0-30.3s, 35.3s iClone timeline including tail. 4.2 work is local 15.3-30.3s. DO NOT create duplicate 4.2.iProject or split merely at camera switches.
- Use the real สุนีย์ (red floral blouse, hair bun), not scene placeholder Sunee; keep placeholder hidden. Factory work: slow, small natural movement, no gratuitous turn/walk/drama.
- Latest user rule for 3.4 comfort: FAKE EMBRACE by camera composition; characters grouped and almost still, only very small head/breathing motion. NO exaggerated Hug Kid mocap, no required literal arm contact, no forced transitions, and NO Look At on 3.4. Existing 3.4 is NOT verified updated to this direction.
- Do not render 4.1/4.2 before user approval; contact-sheet QA is not a finished MP4. Story WAV must be continuous across 4.1+4.2 to 4.3.
- Live iClone 4.1 has two Cam41_A/B cameras, six switches, 28 props. Read-only QA checked 18 source frames during 15.3-30.2s: visible red-clad Sunee, mixing bowl and restrained work. See docs/part4_2_qa_20261111.md.

## 5.2 beauty pass (user, 2026-11-11)
- Work only on the OPEN responding `{SAVE}\5.2.iProject`; never load another save, touch Sound/audio or start/end (13.8–47.4 s), render video, restart iClone, or remove cameras. Narration only, housework at home, no walking or lip-sync.
- Singles 180–250 cm at 80/100 mm; two-shots ~480 cm at 80 mm with actors within ~110 cm; centred readable faces, clean 3/4 front angles, soft house background, very slow constant moves ≤2°. Hide obstructions rather than repeated camera nudges.
- Verify all five shots at start/mid/end (15 real stills), inspect contact sheet and repair; preserve Switcher keys; stop, set 13.8, save ONLY 5.2 in a separate watcher job, verify disk timestamp/size and process responding; append results to docs/part5_event_plan.md.
- Work as part of this repository; keep working job scripts under scripts/ (approved camera reference: scripts/ic8_part2_cams.py), not only in temporary watcher folders. Read project CLAUDE/AGENTS, rules, delivery checklist E/E+, part5 plan and iclone-key skill before changes. AGENTS.md was absent during this pass.
- 5.2 lessons: SetTime/staging may leave stale evaluated head/world data; process Qt events and ForceViewportUpdate before reading bones or rendering stills. Never append exploratory camera keys after the final camera pass (old p57 appended 33/38s keys). GetKeyTimeAt needs an output RTime; switch frame-index results here are tuples. Single-mesh/material tripod cannot hide wood separately: hide whole blocking prop and use a clean compact vessel; do not claim precise cooking hand contact from staging alone.
- 5.2 saved/verified 2026-11-11 23:55:40, 2,461,106,144 bytes, title no *, iClone responding; 15 start/mid/end stills + tail inspected, Switch viewport restored. Still QA is not continuous motion/audio QA or permission to render.
- User feedback after this save: nearly good but continuous motion jerks and characters pass through objects. Fix in the same 5.2; blend sequential body clips (scripts/ic8_blend_clips.py), match roots/poses, check Niwat end/loop and face keys. Sample pelvis/hands/feet every .25s, inspect 60fps join jumps (target ≤~3cm/frame), compare against actual prop bounds and move props/blocking rather than camera framing. Re-key evaluated head targets, recheck 15 stills including raised arm near face, save over 5.2 and verify disk/title/responding. Report before/after max pelvis/hand jump and collision table; no video render.
- Motion follow-up stopped on 2026-11-12: PID7520 Responding=False during g2_stage_clear_20261112.py; pending .py remains. No further job/save/restart/reload permitted by the stop rule. Blend/root/source-trim edits are UNSAVED; full AFTER collision/framing audit incomplete. Never treat the successful join-only trial as a full-range final pass. RIClip has no GetName on this installation; GetLength is source duration and GetClipLength is scene duration; GetExpressionWeights accepts RTime. RScene.Hide and IsVisible(time) are distinct, so visible-track state needs explicit checking.

## Audio import lessons (2026-11-11, 4.3)
- **Deselect everything first** (`RScene.ClearSelectObjects()` + `RGlobal.Stop()` + `SetTime(0)` by a watcher job). With an avatar selected File > Import opens an "Apply Audio" popup (Voice Track default) and the clip did NOT land on the Sound row even after choosing Sound Track + Apply (twice). With nothing selected the clip goes straight onto Project > Sound at frame 0.
- Make the Sound row visible: Project row ⌄ → tick Sound (menu opens upward).
- The Apply Audio / FBX Import Settings / other modal dialogs can open on the OTHER monitor: look at BOTH displays (switch_display twice) every time a job or import seems stuck. FBX Import Settings: Keep Original → Convert All.
- computer-use refuses keys when Chrome/Pythonw is "in front": force iClone foreground with Win32 (press Alt via keybd_event, then BringWindowToTop + SetForegroundWindow, verify GetForegroundWindow == iClone handle). iClone's main window may be on either display (check GetWindowRect: x≥1920 = ARZOPA).
- Event-clip trick for a later clip (4.3 = part-local 30.3–53.4 s): keep the full `ท่อนN.wav` imported at frame 0, load the motion at T(30.3), `SetStartTime/SetPreviewStartTime(30.3)`, end = 58.4 (+5 s tail). Before importing audio set start back to 0.
- FBX props from Blender: iClone splits the FBX into several props (…_Merged, …_Merged_0, _1), may duplicate scene props (Desk_LP_0, ConfRoom_0) and scale (S=0.014) is baked wrongly with global_scale=100. If it goes wrong reload the saved project instead of deleting objects. Use global_scale 1 and check size from stills.

- **User (2026-11-12, part 6.3):** "เอซีซียู" = AccuPOSE. Use AccuPOSE poses (GUI, Control Panel handles: click the wrist circle in the panel, then drag the gizmo arrow in small steps; check the hand bone position by script with settle()), NOT body motion clips, when a character holds/hands something. Characters stay almost still: only head nod + blink. Always show the delivery checklist as a task list (update_plan) at the start. Head nod (Head_Turn_Down/Up keys, amp 0.45-0.55, period ~6 s) AND explicit blink keys (Eye_Blink_L/R every 3-5.5 s) must exist before delivering; report the key counts. A prop linked to a hand ignores local transform keys; if the hand is static, UnLink(T(t)) + RemoveLinkKey and place the prop in world space instead. Paper_A.iProp bounds (scale 1): origin at bottom edge, ~48 cm wide x 67 cm tall; use scale 0.5. A dark window popup can hide behind; check both screens (24V2W1G5 and ARZOPA) after every iClone launch/load.

- **User (2026-11-12, part 7):** Do the iClone work YOURSELF; do not delegate to Codex/other agents (they were slow, invisible, and a wrong model was picked without asking). After part 7 is finished, part 8 starts in a NEW chat. From now on open a NEW chat every time the work item changes (part N -> part N+1); do not continue a different part in the same chat.

- **User (2026-11-12, part 8 hand-off):** part 8 (ดวงเมียน้อย ท่อน8, 47.1 s) built as 8.1.iProject by a side session working in a NEW chat, same method as part 7; no new rules beyond part 7 (do the work yourself, no render, new chat per part). Plan/log: docs/part8_event_plan.md.

- **User (2026-11-12, part 9):** mother must use a plain standing motion, not an arm-raising talking motion (Stand_Depressed_local.iMotion slowed .30 used). Part 9 plan/log: docs/part9_event_plan.md.
- **User (2026-11-12, part 9):** cameras must show the FACE (3/4 front), never profile/back of head; motion must be very slow (speed .15).
- **User (2026-11-12):** if a part is NOT split into several action clips, name the file just N.iProject (e.g. 9.iProject), never N.1. Only use N.1/N.2 when the part is really split.

- **User (2026-11-14, no per-story junk files):** the team does several stories per week (hundreds in total). Do NOT create a new doc/data/script file per story or per part (no `partN_event_plan.md`, `<story>_story.md`, `ic8_pN_*.py`, per-part status json). Keep ONE neutral set that is overwritten when the story/part changes: `docs/CURRENT_STORY.md` (story sheet + current part plan/log) and generic reusable scripts driven by parameters. Only lessons/rules that help EVERY story are kept permanently (rules.md, rlpy_lessons.md, skill). Contact sheets/QA images go to the scratch/jobs folder, not `deliverables/`.

- **User (2026-11-14, no heavy planning):** do not write long plans/shot plans before building; planning wastes time because the real work is choosing camera angles and staging inside iClone. Keep at most a few lines in docs/CURRENT_STORY.md (range, scene, cast, speakers), then go straight to building and pick angles in the scene.

- (superseded 2026-11-17) audio cutting: see `scripts/cut_audio.py` rule above.
- **(2026-11-14, learned) Driving iClone without asking the user:** launch `C:\Program Files\Reallusion\iClone 8\Bin64\iClone.exe` yourself; click startup popups via UIA InvokePattern (connection error OK, signup "No, thank you.", plugin-not-compatible OK → watcher STARTS; check mcp_autostart_status.txt time). See the screen with `PrintWindow` (flag 2) on the iClone hwnd or CopyFromScreen of monitor 2 (iClone is on DISPLAY2); menus via SetCursorPos+mouse_event. File dialog: Ctrl+V types "v" on the Thai keyboard — set the filename with UIA ValuePattern, then Invoke the "เปิด" button. Loading an .iAvatar with an avatar selected replaces it: ClearSelectObjects first. Verify audio with `RGlobal.RenderAudio(start,end,path)` and check the wav is not silent. Never ask the user to open iClone or load ic8_watch.py by hand.
- **(2026-11-14, historical; superseded 2026-11-26) NEVER save with `RFileIO.SaveProject` from a script. Script-saved projects failed to reopen and work was lost. Current method: click iClone File > Save Project / Save Project As manually; no helper or shortcut; reopen via File > Open.
- **(2026-11-14, user, Claude Code only) Chat length:** work at most TWO clips (parts) per chat; after the second clip is finished and saved, tell the user to open a NEW chat (saves limit). Supersedes the older "new chat every part" rule. Applies to Claude Code sessions only; keep CURRENT_STORY.md up to date so the next chat can resume.
- **(2026-11-14, user, found in ท่อน2) RENDER MUST USE THE SWITCHER.** Scripts that call `RScene.SetCurrentCamera(Cam_X)` (stills) leave the viewport on that camera, and RenderVideo then renders ONLY that camera (ท่อน1.mp4 and the first ท่อน2 previews were rendered like this = wrong). Before saving/rendering set the viewport camera dropdown (toolbar, ~x1213,y75 on DISPLAY2) to **Switch** and confirm it reads "Switch"; after the render extract frames at 3-4 times (ffmpeg -ss) and check different cameras appear at the shot cuts.
- **(2026-11-14, user: "ไม่ตรงบท บทให้นั่งก็ไม่นั่ง ชาวบ้านคนแรกต้องเป็นผู้หญิง") STAGE FROM THE SCRIPT, not from the cast list.** Before building a part, read its lines in the .docx and take from them: who sits/stands/walks, who speaks (and the speaker's sex — check the voice in the audio too), who reacts how (smile, blush, indifferent). If the story's avatar folder has the wrong sex for a speaker, use a matching villager avatar from another story's folder on G: and say which one. Sitting = library motions (MographMotion `SitC01B_L_*` listen, `SitC01A_T_*` talk, chairs = Reallusion `Chair_Wood.iProp`; chair 14 cm behind the hip bone). Read bone positions in a SEPARATE job after SetTime (same-job reads are stale/0).
- ~~(แทนที่แล้ว 2026-11-19: speed ขั้นต่ำ 0.65 ดูกฎท้ายไฟล์ ความช้าให้ได้จากการเลือกคลิปนิ่งๆ ไม่ใช่ยืด)~~ **(2026-11-14, user: "โมชันขยับไวไป ... ไม่ชอบอะไรไวๆ ยุกยิกยุกยิก") SLOW MOTION IS MANDATORY for folk/moral tales.** Every body clip: ONE clip stretched over its segment, speed = raw_len / segment_len clamped to **0.15–0.30** (talk clips max 0.30, listeners usually 0.15); never loop short clips at 0.7–1.0. No two characters on the same clip+speed. After rendering, measure with `python -I tools/motion_meter.py <mp4> <shot starts…>`: target overall mean ≈ 30 px/s at 480p (ท่อน2 fast version was 94, slowed 33.5; calm shots ~20). Bone WorldTransform reads from RLPy were garbage (0 / thousands) for most avatars, so measure from the video, not bones.
- **(2026-11-14, learned) Typing in file dialogs on the Thai keyboard:** digit keys type Thai characters ("3" → "-"); use numpad VKs (NumLock on). UIA on the Save As dialog can hang — edit the filename with End/Left/Backspace keystrokes instead.
- **(2026-11-15, user, รักลำเอียง ท่อน3) SHOW WHAT THE NARRATION SAYS.** When narration says where a character is or what they do (e.g. "สุดาได้ทำงานบริษัทใหญ่ในกรุงเทพฯ"), check `ฉาก\` for a matching scene and stage that beat there (Suda sits working at a computer in the office), พิชัย stands beside her smiling and looking at her — instead of keeping everyone in the dialogue location. Different scene inside one part = split into N.1 / N.2.
- **(2026-11-15, user) ONE FINAL FILE PER PART, no version clutter.** Keep only the final working project per part (`ท่อนN.iProject`, or `ท่อนN.1`/`N.2` when really split) and only the final video (`N.mp4`). No `_v2/_v3/_test/Restore` projects or old previews left in the save/video folders: overwrite the final name, or move superseded files to the Recycle Bin once the new one is verified. Previews go to the scratch folder or `preview\` and are removed after approval.

## Lessons from ท่อน3 (2026-11-15) — check these BEFORE showing the user anything
- **Contact check before any preview:** for every seated/leaning character render a SIDE still and a BACK (or top) still at mid-time and look for body-through-chair, hips floating, hands/arms inside the desk. Scene furniture is often one mesh (office = one prop `Plant_3`), so the avatar must be moved to the chair, not the chair to the avatar. Office desk + Office_Desk_Computer_Idle needed avatar z +17 cm so the hands land on the keyboard.
- **Viewport camera:** any job that calls `SetCurrentCamera` (stills) leaves the viewport on that camera. Re-select **Switch** in the toolbar dropdown after every stills job and confirm before every render; after rendering, check one frame per shot.
- **First render after loading a project ignores fps/range** (got 30 fps, full timeline). Always check the output with ffprobe (fps = 60, duration) and re-run once; trim with ffmpeg if the range is ignored.
- **Save early:** iClone can close with no warning; GUI Save As right after the build works, before preview renders. On restart accept "restore unsaved data" and Save As the restored scene under its real name.
- **Long Google-Drive motion paths fail silently** in `RFileIO.LoadMotion` (clip length 0). Copy the .iMotion to a local folder first and check the clip length > 0.
- **Thai filenames in the Save dialog:** click the filename box, End + Backspace, then type with SendInput KEYEVENTF_UNICODE (layout-independent). Make sure the dialog folder is right before pressing Enter.
- **Jobs run in alphabetical order** of file name: prefix q1_, q2_… when several jobs are queued.
- **Scripts written through bash heredocs:** never put `\5`, `\U`… in Python path strings (they become escape characters); use forward slashes.
- **Head motion + eyeline for every non-speaker:** Look front.iTalk + Look At on the person they watch + smile keys; never a full-body "happy" clip (fist-pump, clapping) for someone who is just watching.
- **(2026-11-15, user) No 480p preview while the user is at the PC.** Leave the project open in iClone with the viewport on **Switch** at frame 0 and tell the user to press Play. Render/send a 480p preview only when the user says they are on the phone.
- **(2026-11-15, user: "ทำไมไม่ดูจอ") When anything takes longer than expected, LOOK AT THE SCREEN first** (screenshot of DISPLAY2) instead of waiting. Known blockers: "Unsaved project data found" (Cancel unless restoring lost work), Save/Open dialogs, error popups, and the watcher refusing to start ("BLOCKED: existing pending .py jobs" in mcp_autostart_status.txt) when jobs were left in `run\` at launch → move them out, then Script > Load Python > scripts/ic8_watch.py.
- **(2026-11-15, learned) NEVER use `RGlobal.RenderAudio` to check sound.** It renders every scene frame; on the house scene it crawled at ~1%/min, ignored Cancel and iClone had to be killed (unsaved work lost). Check the Sound row clip name/start in the timeline instead, and verify audio from the final ffmpeg-muxed video.
- **(2026-11-15, user) SHOW THE SPEAKER WHILE THEY SPEAK.** During a character's line every shot shows that speaker's face (vary the angle: dirty single, close, high/low). Cut to a listener only in pauses or narration, never in the middle of a line.
- **(2026-11-15, user) No half-cut characters at the frame edge** (e.g. a slice of the mother's hair beside the father = unusable). Frame tighter or change the angle so every visible person is either fully readable or not in frame at all.
- **(2026-11-15, learned) Ctrl+I imports the sound at the PLAYHEAD.** Clicking the timeline row to select/delete the old clip moves the playhead; press the timeline "go to start" button (frame box = 0) right before Ctrl+I, then confirm the clip starts at 0. Side lights can leave half a face dark: shoot speakers from their lit side.

- (2026-11-15) Narration-only short parts (e.g. ท่อน6 wedding): keep it simple. Wedding = Suda + Pichai standing close, her head leaning on his shoulder, both smiling, slow camera push-in, plus a table with พานเงินพานทอง (dowry trays) as props. Scene with no exact match: pick the closest from ฉาก\ yourself (wedding → งานเลี้ยงเปิดกิจการ) instead of asking.
- (2026-11-15) User: props are made in Tidmunz Studio (Prop tab / Hunyuan), the method was already taught - it was lost because it was only written in the CC5 Characters project and this rules.md said Blender first. Never default to Blender props again.
- (2026-11-15) FBX import (RFileIO.LoadFile of .fbx) opens an "Import Settings / FBX Import Settings" dialog (Keep Original / Force fps, buttons Convert All / Cancel). It appears on the PRIMARY display (not the iClone screen) and the job blocks at "Please wait 0%". Right after queuing an FBX load, find the button by UIA Name "Convert All" (whole desktop) and click it with a DPI-AWARE mouse click (call user32 SetProcessDPIAware first, then SetCursorPos to the UIA rect centre + SetForegroundWindow on "Import Settings"); UIA Invoke and non-DPI-aware clicks do NOT work. Repeat once per FBX file. Screenshot both displays when stuck.
- (2026-11-15) ท่อน6 wedding update: everyone seated at the wedding table (round table); Suda+Pichai together (she leans toward him, smiling), parents สมหวัง/จีไล seated smiling at them, sister วารี seated with a slightly sad face. Camera shows the table group.
- (2026-11-15) ท่อน6 FINAL staging (user correction): the couple does NOT sit at the table. Suda+Pichai STAND somewhere apart, she leans her head on his shoulder, both smile LOOKING AT CAMERA, chest-up two-shot only them. Parents + Wari sit at the table, all Look At the same point (the couple); camera pans across the three (parents smiling, Wari slightly sad). Separate insert shot of พานเงิน/พานทอง. Shot order designed from the narration.
- (2026-11-15) Camera 'bouncing zoom in/out' = leftover FocalLength keys from earlier runs (ClearKeys on Transform does NOT clear focal keys). Fix: delete the cameras and create fresh ones (Create > Camera > Linear Camera) before keying a new camera plan; key only 2 linear keys per shot. Never key every 0.25 s (ease per key = stutter).
- (2026-11-15) Props on a table: measure the real surface (banquet tables here = 76 cm; GetBounds max includes chairs so it lies) with a low side still at table height for 2-3 candidate z values, pick the one where the base touches; group related props close together. Always check side stills for floating before showing the user.
- (2026-11-15) Face too dark in render: viewport Auxiliary Light (sun icon in toolbar) is viewport-only and hides it. Turn it OFF to judge real light. My fill light (FillCam) had range 165 cm so it lit nothing: SetRange(T(0),1500), SetMultiplier(T(0),2.0) (setters take time first). RenderImage stills flip the Render panel to Image: click Video radio (3663,251) before every video render, else render returns True with no file. Smile Eye_Cheek_Raise closes the eyes: keep 0. Look At must be keyed per shot to the camera in use.
- (2026-11-15) Camera knowledge lives in docs/CAMERA_GUIDE.md (film grammar + Kling camera vocabulary adapted to iClone). Read it before placing cameras; write a shot table first. Plugins video-shotcraft / Cinematic AI Video Maker were offered to the user but not installed.
- (2026-11-15) NO test renders. User asked 'why do you render so often'. Check audio (Sound row / clip) and camera speed from stills and key values; the user presses Play. Render only for the final (after the user says ผ่าน). Cancelled renders show a 'Reminder' dialog: click Discard.
- (2026-11-15) Play range: a render job shortens the Timeline play range (green markers). The Play tab must always cover the WHOLE part (0 to project end). After ANY render job restore: SetStartTime(0), SetEndTime(len), SetPreviewStartTime(0), SetPreviewEndTime(len) (ic8_render2.py now does it). Check the markers before telling the user to press Play.
- (2026-11-15) EVERY new/changed camera shot: take ONE still at the shot's middle and look at it BEFORE telling the user: face visible (not profile / not hair over eyes) and the expression readable. Stills are allowed (only TEST RENDERS of the video are banned). For an expression close-up put the camera ~25-45 degrees off the character's gaze direction on the side she faces, and use Look At camera.
- (2026-11-15) User liked ท่อน7 camera. The recipe is in docs/CAMERA_GUIDE.md (section สูตรที่ผู้ใช้ชม) - reuse for every part.
- (2026-11-15) Do not over-cut: cut on sentence/meaning changes (follow the audio), not on a timer. ท่อน7 (7 shots/61 s) is the reference the user approved; compare other parts with it. User: ท่อน7 ผ่าน, render it.
- (2026-11-15) Sit motions: do NOT default to the closed 'SitC01B_L_*' (arms-crossed) clips. Use open ones (e.g. SitC04A_L_Happy, SitC04B_L_agree01 for both sexes) and vary per person. Hair covering a face from the shot angle = change camera to the front/3-4 side (the camera must see the face), re-check with a still. Look At keys to the camera only via AddLookAtKey(T, camera) (2-arg).
- (2026-11-15) CRASH: RLPy.RAudio.LoadAudioToObject(<camera>, wav, time) crashed iClone (12:43). Never call it. Audio goes in via GUI Ctrl+I (needs focus in the viewport, an avatar selected so the 'Apply Audio' dialog (Voice Track / Sound Track) opens on the PRIMARY display -> pick Sound Track -> Apply). A scene with NO avatars (exterior shots) has no target: import the audio in a project that has an avatar, or just mux ท่อนN.wav with ffmpeg at render (audio is not needed inside .iProject for a render: the final mp4 is always muxed with the clean wav). Also never leave 'unsaved' work: save BEFORE risky API calls.

## ท่อน9 continuity (user 2026-11-15)
- ท่อน9 must continue from `{DRIVE}\รักลำเอียง (นิทาน 3D)\วีดีโอ\เว่น\1 เงินทองเป็นของนอกกายนะพ่อ.mp4` (92 s, same hospital set). Match it: father SITS UP on the bed (legs stretched out, back on the raised head end), mother + Suda stand on the open side of the bed, warm dim light, MCU/close-ups on faces, high wide corner shot of the bed; the video ends with Wari alone standing by the steel trolley near the wall.
- (user 2026-11-15) Match the teacher's reference clip's POSITION exactly: father sits up with his BACK TO THE WALL (head of the bed against the wall). Tell the story with camera angles (MCU/close-ups with the wall behind); do not frame the whole bed just to show it.
- (user 2026-11-15) Bed scenes: the character just needs to sit on the bed; hide pose problems with camera angles (MCU/close-ups, over-the-shoulder). Don't burn time chasing an exact pose or showing the whole bed.
- (user 2026-11-15, angry) NO SHOT may show the mattress/bed under a seated character if the body sinks. Frame chest-up (long lens) so the frame bottom stays above the mattress, and check start AND end of each moving shot.

- (user 2026-11-15) **Codex = Codex: do NOT use GPT/ChatGPT-side tools.** The ChatGPT tunnel = "MyComp Bot for Windows" (one per PC; the user has 3 PCs, each tunnel has its own name, e.g. Dino) (OpenAI Tunnel over Tailscale) is the user's ChatGPT tool (their Minecraft bot / PC control for GPT), not Codex's; also no ChatGPT connectors, Agent Desktop or subagents; Computer Use is allowed only to click iClone File > Save Project / Save Project As and reopen a saved project. They failed on ท่อน9 and burned ~80% of the limit with no result. Codex (and any AI) drives iClone ONLY with this project's local tools: write a .py into ic8_jobs/run/ (watcher), the generic scripts in scripts/ (ic8_pose_place.py, ic8_cams.py, ic8_render2.py), and scripts/ic8_ui.ps1 / PowerShell (DPI-aware screenshot + click on DISPLAY2) for non-save GUI steps (Ctrl+I sound, Switch dropdown); save only through the manually clicked File menu. If a route fails twice, stop and switch to the watcher; never cycle through other tool families.- (user 2026-11-15) Popups must be closed by SCRIPT, not by screenshot+click: the background guard scripts/ic8_startup_popup_guard.ps1 (logon task) does it. When a new popup type blocks work, add a row to its $RULES (text regex + button) and restart the task; never click it by hand repeatedly.
- (user 2026-11-15) Finished รักลำเอียง videos go to {DRIVE}\รักลำเอียง (นิทาน 3D)\วีดีโอ\บีม\ (1.mp4…10.mp4; ท่อน8 = 8.mp4 only, not 8.2.mp4). This is the one allowed write into G: (copy only, never edit other G: files).
- (2026-11-15) iClone 'Python plugin is not compatible' popup = the plugin's main.py lacks `rl_plugin_info = { "ap": "iClone", "ap_version": "8.0" }`. Fix with scripts/fix_ic8_plugin_compat.ps1 [-Plugin <folder>] (UAC). Never delete iCloneStoryBridge: it auto-loads the watcher.
- (2026-11-15, historical; superseded 2026-11-26) Use `scripts/ic8_gui.ps1` only for non-save chores (`open/reopen/switch/sound/lip/render/press/shot`). Save only by manually clicking iClone File > Save Project / Save Project As; helper save commands are disabled. `reopen` waits for iClone progress to finish.

## Part 1 rebuild from scratch (user 2026-11-16)
- Rebuild รักลำเอียง ท่อน 1 in a new blank iClone project. Do not use the existing ท่อน1.iProject or its rendered MP4 as a starting point, and do not carry over their scene, timeline, camera setup, poses, or motion. Import source characters and source assets afresh, then build and review the scene from zero. The old project/video may be inspected only to identify and avoid prior work; never copy or edit them for this rebuild.
- User approved 2026-11-16: discard the unsaved changes in the currently open old ท่อน1.iProject and create the rebuild from a blank iClone project. Do not save, copy, or use the old project as the rebuild base.

- **User 2026-11-16 (system, not per-chat thinking):** every story has `stories/<story>.json` (story name, folders, script docx, master audio, teacher range, characters + avatar files, scenes + files, parts with master time range/content/scenes/script block/cast/plan/status). Every part starts with `ic8_story.py <story> brief <N>`, then `new <N>`, then fill the spec and run `ic8_part.py` step by step. New facts go into the story file, not only into chat. Tooling/planning requests: do not open or drive iClone to test unless the user asks.
- **User 2026-11-16:** a finished story is finished: run `ic8_story.py <story> close` (story + part files → Recycle Bin). Keep only the central templates (`stories/_template.json`, `parts/_example.json`) and the generic scripts.
- **User 2026-11-16 (placement system):** never invent positions per part. Each scene is measured once (ic8_scene_scan.py + `ic8_story.py <story> scan <scene>`), named spots/cams live in the story file, the user approves each once (still image), parts use the names. User comments about a scene go into that scene's `notes_list`.

## Motion AI (Toyxyz/Kimodo) trial — status 2026-11-17
- **DEFAULT = library motions (G: โมชั่น folders, already good). Motion AI is only a tool to KNOW about: if a needed motion is really missing from the library, PROPOSE it to the user (which motion, why) and wait for a yes. Never generate on your own, never redo existing motions.**
- **Not installed on this PC? Install it yourself, do not ask the user to:** `powershell -ExecutionPolicy Bypass -File tools\motion_ai\install.ps1` (official GitHub releases, SHA256 checked, ~20 GB, needs NVIDIA GPU + Blender 5.2+; in its installer window pick Kimodo + the text encoder). Then generate with drive_gen.py, convert with retarget.py, import with ic_imp2.ps1. Still propose the motion to the user first.
- Scripts: tools/motion_ai/ (drive_gen.py = generate in Blender 5.3; retarget.py = SOMA -> CC_Base FBX; ic_imp2.ps1 = iClone Import External Motion).
- Prompts: "A person ..." + simple body posture (sits with legs stretched / stands with hands clasped). No scene objects (bed etc.).
- Works end to end (generate -> FBX -> on the character in iClone). FIXED 2026-11-17: the FBX must have CC3_Base_Plus.fbxkey + .3dxProfile copied next to it with the same base name, otherwise iClone hunches the body. retarget.py does this automatically.
- ic_imp2.ps1 runs the import with no mouse: it uses the keyboard only, and only while iClone is in front.
- Motion quality is NOT the focus; test it later on real parts.
- Never use screen coordinates or mouse clicks to drive iClone (other PCs have 1 or 2 monitors in any layout). Use keyboard (Alt+F menus) only when iClone is foreground, else abort; fill dialogs with window messages (WM_SETTEXT + BM_CLICK).
- iClone may crash on repeated imports; save nothing, reopen, reload the test character.

## กรงกตัญญู ท่อน 1 (2026-11-17)
- User request: ทำเฉพาะนาทีแรก (0–60 วินาที) ใช้ตัวละครสมจิตและอุไร ในฉากบ้าน จัดกล้องให้สวย แล้วส่งภาพนิ่งให้ผู้ใช้ตรวจดูก่อน ห้ามเรนเดอร์วิดีโอจนกว่าผู้ใช้สั่งภายหลัง.
- ภาพที่ส่งต้องเป็น contact sheet จากภาพนิ่งกลางช็อตของทุกกล้อง/ทุก beat ที่จัดจริง; แก้เฟรมที่บังหน้า/หลุดเฟรมก่อนส่ง.


- (2026-11-17, RLPy) RIAvatar.GetVisible() ไม่มีใน iClone นี้; ตอนกรอง Avatar ที่มองเห็นให้ใช้ IsVisible(RTime) เช่น IsVisible(T(0)) แทน. scripts/ic8_cams.py แก้ตามนี้แล้ว.


- (2026-11-17, RLPy lighting) RIDirectionalLight ไม่มี SetRange(); scripts/ic8_cams.py จะสร้าง FaceLight เฉพาะเมื่อพบไฟ Point/Spot ที่รองรับ SetRange() และจะแจ้งเตือนเมื่อไม่มี. ห้ามเรียก point-light API กับ Directional Light.


- (2026-11-17, lighting) การตั้ง RRgb(255,236,214) บน RIDirectionalLight ในฉากทดสอบทำให้ภาพล้นขาว; สำหรับ Directional Light ในฉากนี้ใช้ค่าสี normalized RRgb(1.0,0.92,0.84) และตรวจ still ก่อนบันทึก. ไฟ point/spot ตามกฎ FaceLight เดิมยังใช้ค่าตามคู่มือเดิม.


- **(2026-11-17, user) ห้ามเห็นเต็มตัว — บังคับในสคริปต์แล้ว:** `ic8_part.py check` จะ FAIL ถ้าช็อตตัวละครเห็นตัวเกิน 100 ซม. (ระยะกล้อง <= 333 ซม. ที่ 80 มม., <= 416 ซม. ที่ 100 มม.) ถ้าช็อต `"wide"` เล็งไปโดนตัวละคร หรือถ้ามีช็อต wide เกิน 1 ช็อตต่อท่อน ช็อตคู่ยืนข้างกันให้ใช้ OTS แทน ห้ามเขียนสคริปต์จัดฉากหรือกล้องเอง (เช่น `ic8_trial_*_stage.py`) เพื่อเลี่ยง `ic8_part.py` ต้องรัน `check` ให้ผ่านก่อนส่งภาพให้ผู้ใช้ ถ้าทำแค่บางช่วงของเสียง ให้ตัด wav ให้ยาวเท่าช่วงนั้นก่อน

- **(2026-11-17, user) ฉากหลังต้องไม่ว่าง:** ทุกช็อตด้านหลังตัวละครต้องมีองค์ประกอบ เช่น ต้นไม้ บ้าน รั้ว ของในฉาก ห้ามหันกล้องไปทางที่โล่ง ขอบฉากที่ไม่ได้จัด พื้นว่าง ท้องฟ้าเปล่า หรือจุดที่โมเดลบั๊ก/ทะลุ/ขาดหาย ถ้าเจอให้หมุนกล้องหรือย้ายจุดยืนจนด้านหลังมีของ ตรวจทุกภาพใน contact sheet ก่อนส่ง

- **(2026-11-17, user) มาตรฐานภาพตรวจ:** จับภาพประมาณ **1 ภาพต่อวินาที** ต่อช็อต (ขั้นต่ำ 3 สูงสุด 8: ช็อต 5 วิ = 6 ภาพ, 10 วิ = 8 ภาพ) เพื่อเห็นโมชั่นและการขยับกล้อง contact sheet = **หน้า 1920x1080 = 3x3 ภาพ 640x360** (หน้า 4K AI จะย่อจนภาพเล็กลง) ขอบเหลือง ป้ายใหญ่ `S03-02  12.4s` (ช็อต-ภาพที่-วินาที) ช็อตใหม่ขึ้นแถวใหม่ เกินหน้าขึ้น `_p2.jpg` ซูมดูได้ชัด ทำอัตโนมัติใน `ic8_part.py cams` (`"per_sec": 1`) + `contact_sheet.py`

- **(2026-11-17, user) โมชั่นตัวกับโมชั่นหน้าเป็นคนละไฟล์:** แผนที่โฟลเดอร์อยู่ในสกิล `.agents/skills/acting` (ตัว = .iMotion/.rlMotion ค้นจาก `โมชั่น\motions.csv`; หน้า = .iTalk ใน `Digital Soul 100+` แยกตามอารมณ์ Happy/Sad/Anger/Fear/Disgust/Surprise/Neutral ระดับ Lo-Max, Watch/Think/Feel_Like). ใน spec `lookfront` ใส่ `true` (Look front) หรือ path ของ .iTalk ที่ตรงกับบทได้ เลือกสีหน้าตามบทของแต่ละคน ใช้ Lo/Med ไม่เล่นเกิน

- **(2026-11-17, user) ห้ามเขียนไดรฟ์ตายตัว (G:, E:) เพราะแต่ละเครื่องไม่เหมือนกัน:** ใช้ตัวแทน `{MOTION}` `{DRIVE}` `{SAVE}` `{VIDEO}` `{DESKTOP}` ใน spec/story/สกิล แล้ว `scripts/paths.py` หาที่อยู่จริงในเครื่องนั้นเอง (สกิลกลาง `.agents/skills/paths`) หาไม่เจอให้ถามผู้ใช้ ห้ามเดาไดรฟ์ "ห้ามเขียนลง G:" = ห้ามเขียนลง `{DRIVE}`

- **(2026-11-19, user) รักลำเอียง: สุดากับวารีเป็นพี่น้องกัน และโมเดลสลับตัว:** ไฟล์ `1.สุดา/สุดา.iAvatar` คือวารี, `2.วารี/วารี.iAvatar` คือสุดา. `stories/รักลำเอียง.json` ชี้ไฟล์ที่ถูกแล้ว ใช้ชื่อตัวละครจาก story เสมอ อย่าเลือกโมเดลตามชื่อไฟล์/โฟลเดอร์

- **(2026-11-19, user) ความเร็วโมชั่นตัวห้ามต่ำกว่า 0.65 (65%):** ยืดช้า 0.15–0.30 ทำให้ท่าเปลี่ยนแค่ ~12 ครั้ง/วินาที ภาพกระตุกถี่ทุก 5 เฟรม (โดนบ่นทั้งเรื่องรักลำเอียง). ใช้ 0.65–1.0 ถ้าคลิปสั้นกว่าช่วง ให้ต่อคลิปซ้ำ/คลิปอื่นด้วย crossfade (`ic8_pose_place.py` ทำเอง) ห้ามยืด. ตรวจหลังเรนเดอร์ด้วยการวัดความต่างภาพทีละเฟรม ต้องไม่มีจังหวะกระโดดเป็นคาบ

- **(2026-11-19, user) กล้องตามคนพูด (สำคัญ):** บทพูดของใคร ช็อตช่วงนั้นต้องเป็นกล้องของคนนั้น (เห็นหน้าคนพูดชัด) ห้ามตัดไปคนอื่นกลางประโยค ช่วงบรรยายค่อยออกแบบแยก (ภาพบรรยากาศ/กลุ่ม/รีแอ็กชันตามเนื้อหา). ตอนวาง shots ให้เริ่มจาก lines: ทุก line ที่ who เป็นตัวละคร = ช็อตกล้องของคนนั้นตลอดช่วงเวลา t

- **(2026-11-19, วัดจริง) ทำไมภาพกระตุก:** iClone ไม่ interpolate คีย์ mocap (คลิป 60 คีย์/วิ) ตั้ง speed < 1.0 แล้วท่าจะค้างซ้ำบางเฟรมแบบไม่สม่ำเสมอ ที่ 60fps ใช้ speed 1.0 เท่านั้นถึงลื่นเป๊ะ (30fps: 0.5 หรือ 1.0). ความสงบให้ได้จากการเลือกคลิปนิ่ง (StandTKI/Stand03 _L_) แล้วต่อด้วย crossfade

- **(2026-11-19, user โกรธ) ภาพนิ่งไม่ผ่าน = หยุดทันที ห้ามเรนเดอร์:** เช็ก contact sheet ก่อนทุกครั้ง ถ้าแสง/เฟรมผิด (เช่นขาวจ้า) ให้แก้จากภาพนิ่งก่อน ห้ามปล่อยเรนเดอร์รอเพื่อ "ดูว่าเป็นไง". `ic8_render2.py` ช่วง start/end ไม่ทำงาน (เรนเดอร์ทั้งโปรเจกต์) อย่าใช้ทดสอบช่วงสั้น

- **(2026-11-19, user) ใบงานต้องมีบทถอดเสียงพร้อมเวลา:** ตอนวิเคราะห์เสียงแบ่งท่อน ให้ถอดเสียงทุกท่อนเก็บไว้ใน `stories/<เรื่อง>.json` ที่ `parts[N].transcript` = รายการ `{"t":[เริ่ม,จบ], "who":"ตัวละคร/บรรยาย", "text":"...", "about":[คนที่ถูกพูดถึง]}` (faster-whisper + silencedetect แล้วแก้คำผิดจากบท) `brief` ต้องแสดงตารางนี้ ใช้วางกล้อง: who=ตัวละคร → กล้องคนนั้น, บรรยาย → กล้องคนใน about

- **(2026-11-19, user) ห้ามตัดไปมุมเดิมแค่ใกล้/ไกลขึ้น:** ช็อตติดกันต้องเปลี่ยนมุมชัด (ทิศกล้อง ≥30° หรือเปลี่ยนคน) ถ้ามุมเดียวกัน ให้รวมเป็นช็อตเดียวแล้วค่อยๆ ซูม ภาพกว้างที่กลับมาซ้ำต้องมาจากมุมใหม่

- **(2026-11-19, user) ช็อตใกล้ต้องเห็นหัวเต็ม:** ห้ามหัวโดนตัด เว้นที่เหนือหัวเล็กน้อย เล็ง target ที่ระดับตา/หัว (ไม่ใช่คาง) ช็อตหน้าใช้ 80mm ระยะ ~220 ซม. ตรวจภาพนิ่งทุกภาพว่าหัวไม่ล้นขอบบนก่อนส่ง

- **(2026-11-19, user) ท้ายท่อนห้ามตัดไปคนใหม่:** หลังบรรทัดสุดท้าย ให้ค้างช็อตของคนที่บรรทัดสุดท้ายพูดถึงจนจบท่อน ห้ามตัดช็อตสั้น 2–3 วิไปคนอื่นตอนท้าย (ต่อท่อนแล้วดูเหมือนกระตุก/ค้าง) ดูช็อตแรกของท่อนถัดไปด้วยให้ต่อกันเนียน วิธีคิดเต็มอยู่ในสกิล plan-part "How to choose shots"; `ic8_part.py check` ไม่ผ่านถ้ามีช็อตเริ่มหลังบรรทัดสุดท้าย หรือช็อตสั้นกว่า 2.5 วิ

- (2026-11-19) Last shot of a part must be >= 6 s. If the person mentioned last would get under 6 s, do not cut: hold the shot before it to the part end. Enforced in ic8_part.py check.

- 2026-11-20: พร็อมป์คำสั่งแรกของทุกแชตอยู่ที่ docs/MASTER_PROMPT.md (สเต็ป 0–9) ทำตามลำดับนั้นเสมอ

- **(2026-11-20, user) ภาพนิ่งตรวจกล้องต้องตรงกับกล้องจริง:** ทำจาก `ic8_part.py cams` เท่านั้น (ห้ามสคริปต์ trial/RenderImage เอง). ic8_cams.py รอ iClone settle ก่อนถ่ายทุกภาพ + เทียบตำแหน่งกล้องกับแผน (STILL_MISMATCH = FAIL) แล้ว `scripts/still_check.py` ตรวจภาพในช็อตเดียวกันกระโดด/สลับ A-B-A (FAIL = ถ่ายใหม่ ห้ามส่ง). ลิสต์ช็อตเขียนจากสิ่งที่เห็นในภาพ ไม่ใช่จากแผน. วิธีเต็มในสกิล review-stills

- **(2026-11-20, offline still-QA safety):** scripts/still_check.py ต้อง FAIL ถ้าไม่มีภาพ ขาดช็อต ขาดจำนวนเฟรม หรือไฟล์เสีย; ic8_part.py ต้องส่ง expected-counts ต่อช็อต; ic8_cams.py หยุดก่อน RenderImage เมื่อกล้องคลาด >3 ซม. ตรวจ ID กล้องและไฟล์ภาพจริง. JUMP/FLIP เป็นสัญญาณให้ตรวจภาพ/โมชั่น/คีย์กล้อง ไม่ใช่หลักฐานว่าการจับภาพผิดแน่. ห้ามเปิด iClone เพื่อทดสอบเครื่องมือโดยไม่ได้รับคำสั่ง.
### 2026-11-20 - 480p trial video on NTFS
- User expressly authorized rendering Part 1 as a 480p test and saving the video on NTFS, not on Google Drive.
- E: is verified as NTFS. Keep the native iClone Switch camera, mux the clean WAV at frame 0, and trim the video to the 66.13-second audio.
- Check the encoded video and audio with ffprobe and an actual decode before claiming success.
- The 480p test is NOT a visually approved final story; keep source iProject separate from the original.

- **ntfy 480p delivery (2026-11-21):** เมื่อผู้ใช้สั่งให้ส่งวิดีโอที่ ntfy ต้องอัปโหลดไฟล์จริงและยืนยัน HTTP 2xx พร้อม id/attachment URL. ถ้าไฟล์เต็มใหญ่เกินลิมิต ntfy ให้ทำสำเนาย่อสำหรับมือถือ โดยเก็บไฟล์ต้นฉบับคุณภาพเดิมไว้และแจ้งความต่างด้าน fps/bitrate ให้ชัดเจน; ห้ามส่งซ้ำเมื่อมีใบตอบรับสำเร็จแล้ว.

### Color 480p ntfy preview 2026-11-21
- When user explicitly requests color 480p video, deliver actual H.264/YUV420p COLOR 854x480 with clean audio and check sample stills from the encoded video, not only the still QA frames.
- Confirm ntfy HTTP 2xx, topic, event id, and URL; if the ntfy attachment size limit requires smaller encode, keep a local color 480p 60fps master and clearly disclose lower FPS ntfy/mobile copy.
- Do not silently reuse the prior rejected opening shot. Correct main-house north-front entry stairs must show in exported MP4 itself.

- **กล้องห้ามนิ่ง (ผู้ใช้ 2026-11-21):** ทุกช็อตต้องเลื่อนช้า ๆ ตั้งแต่ต้นจนจบช็อต เข้าหรือออกเล็กน้อย สลับกัน ช็อตสุดท้ายเลื่อนเข้า ไม่เลื่อนแบบวืด ใช้ `move` = 6–10% ของระยะกล้องถึงเป้า (ต่ำกว่า 5% = ดูนิ่ง → `check` ไม่ผ่าน)
- **ตัวละครมาร์คจุดทำงาน (ผู้ใช้ 2026-11-21):** ทุกฉากจะมีตัวละคร 1 ตัวที่คนสร้างฉากวางไว้เป็นแลนด์มาร์ก บอกว่าท่อนนั้นใช้บริเวณนี้ ชื่อไม่แน่นอน เป็นตัวไหนก็ได้ที่ดึงมาวาง (เช่นในโรงทำอิฐมอญคือ `Kevin actorScan`) หาจาก scan ว่าเป็น avatar ที่มีอยู่ในไฟล์ฉากเดิมและไม่ใช่นักแสดงของเรื่อง วางนักแสดงรอบตำแหน่งตัวมาร์คนี้ แล้วถ่ายมุมใกล้หรือมุมรอบ ๆ ตัวมาร์ค ห้ามเลือกพื้นที่อื่นในฉากเอง ตัวมาร์คต้องซ่อน (`hide`) ตอนถ่ายจริง
- **ภาพนิ่งกล้องทีละกล้อง (ผู้ใช้ 2026-11-21):** `cams` รอบแรกถ่ายช็อตละ 1 ภาพ (กลางช็อต) ดูแล้วแก้เฉพาะกล้องที่ผิดด้วย `cams --shot N` ช็อตที่ถูกแล้วถือว่าจบ ไม่ต้องถ่ายซ้ำ ใช้ `cams --full` (~1 ภาพ/วินาที) แค่ครั้งเดียวตอนทุกกล้องถูกแล้ว
- **(2026-11-21, user) Place by the landmark, not by guessing:** take the scene's landmark/marker character's position as the origin. Put each cast member at a small offset from it (side by side, a step out), and measure distances to houses/props from the scene stills. Aim every camera from those cast positions (target = actor position, z from the actor's posture: standing ~150, squatting ~90, child ~75). Do not invent coordinates far from the marker.
- **(2026-11-21, user) Fidgety motion -> slow it down:** if a motion looks jittery/busy (ยุกยิก), lower its speed (about 0.75-0.85) so the work reads calm. Check this for every cast member before stills.
- **(2026-11-21, user) Frame like select + Home:** every character shot names its `subject`; ic8_cams reads that avatar's real bounds at the shot middle and aims at the face (top - face_drop), moving the camera by the same offset. No hand-guessed target heights.
- **(2026-11-21, user) 3-minute limit for loading work:** opening a scene, loading ONE character, importing sound and similar load steps must each finish in 3 min. If a step passes 3 min, do not keep waiting: look right away (screen, job queue, console log), stop whatever blocks it (stale pending job, dialog, stuck script), and run it again at once. Only planning work (cameras, motions, models) may take longer.
- **(2026-11-21, user) Preview window:** sits at the top-left of the screen and stays on top of every window until the user minimises it.
- **(2026-11-21, user) Wait for textures before motions:** after loading characters, wait until iClone finishes texture loading (idle) before the pose/motion job; ic8_part pose does this (wait_textures). One iClone job at a time, never overlap.
- **(2026-11-21, user) Switch view before the user checks:** after stills, set the iClone viewport camera dropdown to **Switch** (`ic8_gui.ps1 switch`, verify the toolbar reads Switch) BEFORE asking the user to check. Preview shows this as its own step "เปลี่ยนวิวเป็นกล้อง Switch" before "ผู้ใช้ตรวจ".
- **(2026-11-21, user) Check motion and light BEFORE the Switch view / asking the user:** (1) motion check: sample every character's root every 0.5 s over the whole part; no walking forward then snapping back (root-motion clips repeated), no jitter; fix by using in-place motions or one stretched clip. (2) light check: faces must not be half white / half black; the added fill comes from the camera side, soft, no hard side light. Preview shows both steps before "เปลี่ยนวิวเป็นกล้อง Switch". Only then ask the user.

- (2026-11-21, historical; superseded 2026-11-26) Keyboard shortcuts sent to iClone may fail in the Thai input layout. Do not use Ctrl+S or scripted keys for project saving; click the File menu manually.
- (2026-11-21) Face light = one weak SHADOWLESS spotlight per cast member, straight in front of the face, short range (~220), soft wide falloff, warm colour, linked to the head (ic8_cams.py face_lights; docs/lighting_notes.md). Added on top of scene lights, never replacing them.
- (2026-11-21) Preview shows every step to the checked video. It includes the motion plan (who gets which motion, at what speed) before loading, and live % + current item for cast loading, pose (which motion is loading) and cams (which shot). A new part starts all grey.
- 2026-11-21: Preview (progress_app.py) must move to the next part by itself - no manual step. A part shows as soon as story.json or parts/<story>_<n>.json has it; when all parts have videos, the next number shows (grey).
- 2026-11-21 (ชัยชนะ ท่อน 3): a line about what someone KNOWS/thinks -> show that person standing still and thinking (Digital Soul 2.Think face clip), not an unrelated scenery wide shot.
- 2026-11-21 (ชัยชนะ ท่อน 3): work shots = ONE camera per work action, calm in-place work motion (not fidgety). A short action line (e.g. serving food) = a separate copy of the character in a held POSE with the prop in the hand (food on a plate), no motion needed. Show adult Amphon making bricks in the brick-yard scene for brick lines; then cut to the grown-up siblings.
- 2026-11-21: ONE PART MUST TAKE <= 20 MINUTES end to end. Run the pipeline in order once (motion_plan --from), no single-step reruns that reset later steps, no blind trial loops; if a step fails twice, stop and ask the user with options instead of experimenting.

- (2026-11-21) User: "มันมีเครื่องมือทำโมชั่นอยู่ ทำไมไม่อ่านโปรเจ็ค" — before any new kind of work, read the project skills/tools first (e.g. .agents/skills/motion-ai) and use them; never reinvent.

- (2026-11-21) After ANY fix (cams --shot, pose, prop), re-run the later steps with `ic8_part.py <spec> <step> --from` up to switch BEFORE asking the user to check. Never hand over with Switch not done.

- (2026-11-21) "ไม่ให้เห็นโรงอิฐ" = MOVE the character/set to another spot of the scene whose background is not bricks (the scene is big). Never just add props in front of the same background.

- (2026-11-21) Waits must check the RESULT (file on disk newer + size stable, output file appeared), never a fixed wait or the window title. Save = done when the .iProject is rewritten.

- (2026-11-21) iClone popups are answered by scripts/ic8_watch.ps1 (UIA text, else screenshot+Windows OCR) using rules in scripts/ic8_dialogs.json; ic8_part.py starts it once. New popup = add a rule line (unknown ones are saved to ic8_jobs/dialogs/ as png+txt).
- (2026-11-21) Never start a render while iClone shows "Texture Loading": step_render first waits until OCR reads no "Texture Loading" 3 times in a row (wait_textures). Frames rendered before textures load stay white/untextured for good.
- (2026-11-21) Side characters the narration only mentions in passing (e.g. "ชัยยศมีพี่น้องหลายคน") are NOT staged: it wastes time. Focus the shots on the main pair (here อัมพร + ชัยยศ) doing something simple that fits the line.
- (2026-11-21) Chat_Relax_M.rlMotion (Studio Mocap - Conversation/Chat) does not load in iClone (0 clips): do not use it.
- (2026-11-21) Basic Move_M_Idle.rlMotion is only 2.2 s (pose loops it 40x and still ends at 29 s): use MographMotion StandTKI.iMotion for a calm standing man.
- (2026-11-21) Chat_Calm_F.rlMotion drifts 30-40 cm with jumps (motion_check FAIL): not in place. Also: a scene file can be shorter than the part; ic8_cams.py now lengthens the project before keying/stills.
- **(2026-11-21, ผู้ใช้โกรธ ท่อน 4 ชัยชนะ — บอกซ้ำหลายรอบแล้ว) นิทาน = ช้า นิ่ง อ่อนช้อย น่ารัก ธรรมดา:** ห้ามใช้โมชั่นที่ speed 1.0 (เต็มร้อย) ทุกตัวต้องสโลว์ ใช้ 0.65–0.7 (ต่ำสุดที่ยังไม่กระตุก) เสมอ เป็นค่าเริ่มต้นของทุก spec. ห้ามท่าดิ้น/โบกมือ/ยกแขนพูด (StandTKI_T_Happy*, Explain*) ห้ามท่าก้มโน้มตัวไปข้างหน้ามาก (Market_Sales_SortOut ฯลฯ) สำหรับนางเอก — ดูไม่สุภาพ. นางเอกใช้ท่ายืน/นั่งเรียบร้อย มือข้างลำตัว ขยับน้อย. ก่อนส่ง stills ให้ไล่ดูทุกตัวว่า "ขยับเยอะไหม / ท่าดูเรียบร้อยแบบนิทานไหม" ถ้าไม่ใช่ แก้ก่อนส่ง
- (2026-11-21) Spec cast `motion_start` (s): first clip starts there, so loop joins (jumps) fall outside the shots where the character is visible.
- **(2026-11-21, user) สีหน้าต้องชัดทุกตัว:** ห้ามหน้าเฉย คู่รัก/ช่วงมีความรักต้องยิ้มให้กัน. Spec cast: `smile` 0–1 (คีย์ยิ้มอ่อนทั้งท่อน, คู่รัก ~0.7, ทำงาน ~0.5, คิด/อ่าน ~0.3) และ/หรือ `lookfront` = .iTalk อารมณ์ (`Digital Soul 100+\Happy\01_Happy_Lo.italk` ฯลฯ). พรีวิวแสดงบรรทัด "หน้า:" ของทุกตัว และ `check` เตือน "blank face" ถ้าไม่ได้ตั้ง. ดูหน้าใน stills ก่อนส่งทุกครั้ง
- **(2026-11-21, user) ต่อโมชั่นห้ามทับกัน:** คลิปที่ต่อกันต้องวางชนกันพอดี (คลิปถัดไปเริ่มตรงจุดจบคลิปก่อน) แล้วใช้ transition ยาว ๆ (~2 วิ) ที่หัวคลิปถัดไปเป็นตัวไขว้ ห้ามเลื่อนคลิปไปซ้อนทับคลิปก่อน (ทับแล้วท่าดูเร็วและแปลก). `ic8_pose_place.py` ทำแบบนี้แล้ว (XF = 2.0, start = cur)
- (2026-11-21) Emotion .iTalk (Digital Soul Happy_Lo...) pops 'The iTalk file contains custom expressions... Traditional / ExPlus' and blocks the job: watcher rule in ic8_dialogs.json presses Traditional.
- (2026-11-21) Digital Soul 100+ emotion .iTalk (Happy/Sad...) do NOT fit our CC avatars (popup: custom expression keys not found, face distorted). For mood use `smile` keys (or `face` keys) on top of Look front; Digital Soul 2.Think/Considering_F worked without popups.
- (2026-11-22, user) หลังเปิด iClone/เปิดโปรเจกต์ใหม่ (รวมหลังโปรแกรมเด้ง) ต้องตรวจด้วย OCR วนจนกว่าข้อความเด้ง/Texture Loading จะหายหมด ก่อนสั่งงานต่อ. หน้าต่าง 'Unsaved project data found' หลังเด้ง = กด Cancel (ไฟล์ที่เซฟคือของจริง แล้วรันขั้นหลังเซฟล่าสุดใหม่).
- (2026-11-22, user) ทำงานผ่านพรีวิวเป็นหลัก: ทุกการแก้ต้องรันเป็นขั้นของ ic8_part.py (ไม่ใช่สคริปต์ลอย) เพื่อให้ progress_app.py แสดงสถานะจริงเสมอ; อัปเดต docs/CURRENT_STORY.md ให้เป็นล่าสุดทุกครั้งที่จบช่วงงาน
- (2026-11-22, user) เวลากลับมาทำต่อ ให้เริ่มจากโครงสร้างโปรแกรมและโปรเจกต์เวอร์ชันล่าสุด ตรวจเรื่อง แท็บ ท่อน และชื่อขั้นจากหน้าต่าง Preview ที่ใช้อยู่เทียบกับใบงานกลางและสถานะจริงก่อนลงมือ ห้ามใช้โปรเจกต์เก่าหรือความจำจากรอบก่อนเป็นตัวตั้ง
- (2026-11-22, user) จำนวนนาที/ท่อนที่ต้องทำ อยู่ในใบงานกลาง `stories/<เรื่อง>.json` -> `teacher_range` [เริ่ม, จบ] วินาที (`python scripts/ic8_story.py <เรื่อง> brief <N>` แสดงให้). ดูตรงนี้ก่อนเสมอ ห้ามเดาจำนวนท่อน. พรีวิวหัวข้อ = 'ท่อน N จาก <ท่อนในช่วงครู>  ครูสั่ง m:ss–m:ss' และเตือนถ้าท่อนเกินช่วง.
- **(2026-11-22, user) ท่อน4 ชัยชนะฯ — heroine watches TV:** add a shot of อัมพร sitting and watching an old TV, possibly inside the shop. Camera from behind: show her back and a little of the old (CRT) TV. The TV screen can be blank/static. Matches the line "ชอบดูข่าวสาร ทั้งจากโทรทัศน์ และอ่านจากหนังสือพิมพ์". The scene has no TV, so make the TV and a wooden stool with Tidmunz prop_3d.py.
- (2026-11-22) Story setup comes before any part, once per story, and is shown at the top of Preview: central sheet, script+master audio, teacher range typed/confirmed by the USER (teacher_range_confirmed), parts cover exactly that range, characters, scenes, plan of every part, user approves the story plan (story_plan_ok). ic8_part.py check refuses to run until the range is confirmed and the part is inside it.

- Preview has TWO pages, never mixed on one page (user 2026-11-22): tab ① เตรียมเรื่อง (story setup, once per story) and tab ② ทำทีละท่อน (one part's steps). Default: the story page until story setup is approved or parts have started, then the part page. Clicking a tab switches pages.

- (2026-11-22) HARD GATE: stage 1 (story setup, Preview tab ①, all 8 rows green) must be finished before ANY step of ANY part. `ic8_part.py` calls `story_gate()` before every step (check, pose, cams, render, ...) and FAILs with the list of unfinished rows. Rows: central sheet exists, script + master audio found, working time range (เวลาที่ทำงาน) confirmed by the USER, parts cover exactly that range, every part's audio cut + transcribed with times exactly = its range and every line's speaker set, characters, scenes, every part planned, user approved the story plan (story_plan_ok). Do not bypass it; finish the setup row instead.
- (2026-11-22) git = the PROGRAM only (scripts, docs, skills, rules, templates). Commit program changes after each finished piece of work. Story work data is NOT in git: stories/<story>.json, parts/<story>_*.json, progress/ (hundreds of stories; user: "git คืออัปเดตโปรแกรม ไม่เกี่ยวกับใบงาน").
- (2026-11-22) Story setup includes the transcript step: cut every part's audio from the master with scripts/cut_audio.py (snaps to silence, transcribes), part times in the sheet = the cut times exactly, every transcript line has `who` (narrator or character -> lip sync). Split parts on sentence/scene boundaries found in the transcript.
- (2026-11-22) Wording: in Preview and messages to the user say "เวลาที่ทำงาน" (working time range), not "ช่วงที่ครูสั่ง". The sheet field stays `teacher_range`.
- (2026-11-22) Story setup (tab ①) is the BIG picture only, 9 rows: sheet, script + full audio, working time, transcribe + split parts, all characters, all scenes, one-line content per part, output folders (save + video), user approves. Small details (lip-sync list, ages/costumes, props, motions, continuity) belong to each part's own steps, not to story setup.
- (2026-11-22) Part spec `props`: {name: {"fbx", "pos", "yaw", "scale" (default 100: glb2fbx fbx is in metres, iClone reads cm)}}. The `cast` step loads each prop once and re-places it every run (scripts/ic8_part.py step_props). Make the fbx with Tidmunz prop_3d.py, then `blender -b --python scripts/glb2fbx.py -- model.glb out.fbx <size_cm>`. Tidmunz Studio must be OPEN (kit.image_gen uses its chrome_relay.json); the old bridge on port 8000 is not used. Wait for "พร้อมใช้งาน ✓" in its console.log before sending jobs, and send one prop at a time.
- (2026-11-22, user) Characters had no auto blink: ic8_pose_place.py never set it. Now the pose step sets GetFaceComponent().SetAutoBlinkName(spec "blink", default 'Normal') for EVERY avatar and logs '<name> blink Normal'. Check that line in the pose log before showing stills.
- (2026-11-22, user) Blink must be added automatically AND verified: pipeline step `face_check` (Preview row "ตรวจหน้า") reads GetAutoBlinkName() back from iClone for every cast member and fails if any is not the wanted value (spec `blink`, default Normal).
- (2026-11-22, user) Thinking lines (คิด/เห็นว่า/สงสัย/ตัดสินใจ/วางแผน/นึก) need a thinking FACE on the person in that shot: spec `think`: true or [t0,t1] -> keys inner brows up, slight squint, lips pressed, eyes drifting up-left/up-right every 3 s, on top of 2.Think/Considering_F.iTalk. `check` warns and `face_check` fails when a thinking line's subject has no `think`.
- **(2026-11-22, user) FACE FLOW for EVERY character, in this order, chosen from that character's situation in the script (no random picks):** ① auto blink (`blink`, Normal) → ② face motion = Digital Soul 100+ .iTalk clips (`faces`: list; 1.Watch / 2.Think / 3.Read / 4.Feel_Like), chained over the whole part at `face_speed` 0.65–0.75 (default 0.7), back to back, never overlapping, each later clip linked by a transition range → ③ feeling keys (`smile` / `think` / `face`) added AFTER the clips (a clip loaded after the keys erases the smile). Preview shows the three on one "หน้า" line per character; `face_check` reads blink, clip coverage and the real smile/think weights back from iClone and fails if any is missing.
- (2026-11-22, user) Preview minimal: detail lines under a step (motion plan, face flow) are FOLDED; a +/− button beside the step opens/closes them. Only a running step shows its live detail by itself. Amber + = there is a warning inside.
- (2026-11-22, user) Smile is a SLOPE, not a constant: each visible window starts at ~10% and rises slowly to the peak (`smile`, capped at 0.8). Never 100%: a full smile looks like a Joker.
- (2026-11-22, user, said many times) Chained clips (body .iMotion AND face .iTalk) sit APART: a small empty gap (body 1.0 s, face 0.6 s) and the transition range = that gap, so iClone draws the crossed blend lines BETWEEN the clips. Never butt clips together with the transition inside the next clip. step_pose fails if a logged gap is not 0.3-2.0 s.
- (2026-11-22, user: 'ยาวติดกันเป็นพืด') Body and face clips go ONLY on the time the character is on screen (visible window +0.5 s, windows < 3 s apart merged), never one clip repeated across the whole part. Inside a window: clips apart with a gap + transition (rule above).
- (2026-11-22, user, 3rd picture) The transition must CROSS (an X): transition range = gap + 0.6 s, so it runs from the end of the front clip into the start of the back clip. A transition that only fills the gap (one '/' line touching the clip corner) is wrong.
- (2026-11-22) X size: the user's own drag = 2.48 s on a 1.0 s gap, so body transition = gap + 1.5 s, face = gap + 1.0 s. NOTE: iClone's timeline does not redraw transitions changed by script; save + reopen to see them.
- (2026-11-22) HOW the X is made (read from the user's hand-dragged join): back clip fade-in = SetTransitionRange(gap+1.5) AND front clip fade-out = TransitionData[2]=gap+1.7, [3]=-1.5 (starts 1.5 s before the front clip ends). Fade-in alone draws a box inside the front clip, not an X. Face: same with 1.0 instead of 1.5.
- (2026-11-22, user: "fix it so NEXT time is the same, not just this once") The clip-join method lives in the pipeline, not in one-off fixes: ic8_pose_place.py builds every part this way (on-screen windows, gap, back fade-in + front fade-out = X), and face_check reads every body/face join back from iClone and FAILS on a gap outside 0.3-2.0 s or a join without the X. Never hand-fix joins in a scratch job only; change the pipeline and run the step.
- (2026-11-22) Known: some .iTalk (Smile and blink_M, Comfortable_F) grow ~0.3-0.4 s AFTER the pose script ends (speed shows 1.0), so a planned 0.6 s face gap ends at 0.2-0.3 s. face_check catches it. Body clips do not do this.
- (2026-11-22, user chose) Face gap = 1.0 s (same as body), so the late-growing .iTalk still keep a real gap of ~0.6 s.
- (2026-11-22) Feeling keys (smile/think/face) must NEVER land in a gap between face clips: iClone stretches the front clip up to the key and resets its speed to 100%, eating the gap. ic8_pose_place KT() moves such keys just inside the nearest clip.
- (2026-11-22, user: camera looked static; "คำนวณจากเวลาต่อกล้อง", middle ground, not fast) Camera move is TIME based: 1.5% of the camera->face distance per second of the shot, total clamped 6-20% (ic8_cams.move_cm). Every shot then moves at the same steady ~4-5 cm/s at 320 cm, instead of a fixed 26 cm that crawled at 1.5 cm/s in long shots. Spec "move" sign = direction; "move_rate" overrides; "move_fixed": true keeps the old fixed cm. Applies from part 5 on (part 4 rendered with the old 26 cm).
- (2026-11-22, user, ท่อน 5 ชัยชนะฯ) Camera bounce found with a small read-back (no full re-run): iClone camera keys were smooth inside every shot, but the part 4 VIDEO showed a jump on the LAST frame before each cut (frame diff 0.3-3.2 vs 0.05 normal). Cause: ic8_cams keyed the shot end 1 frame before the cut, so the last frame showed the camera already travelling to its next shot. Fix in ic8_cams.py: end key on the first frame at/after the cut. Find causes like this with a small job/ffmpeg frame-diff first, never a full step re-run.
- (2026-11-22) Spec `think` may hold several moments: [[t0, t1], [t2, t3]] (e.g. hesitate early, agree with a smile later).
- **(2026-11-22, historical; superseded 2026-11-26)** If `open` fails because iClone has unsaved changes in the previous project, manually click iClone File > Save Project, then run the step again. Never use `ic8_gui.ps1 save`.
- (2026-11-22) Preview (topmost) covers iClone's top-left menu: ic8_gui.ps1 lip minimises it (PreviewWin) during menu clicks. Any new GUI menu click must do the same.
- (2026-11-22) pose: stale visibility keys from the previous part are overwritten even when the spec has ONE visible key (part 5 ชัยยศ vanished in 2 shots because part 4 hide keys stayed).
- **(2026-11-22, user, ท่อน 5 ชัยชนะฯ)** Lip sync: every spoken line must move the mouth, and the mouth must CLOSE when a line ends (no mouth left open after speaking). Read the viseme keys back before showing the user.
- **(2026-11-22, user)** Dialogue shots: keep the camera on whoever is SPEAKING. A short cut to the listener is OK, but never for long; most of the time is on the speaker.
- (2026-11-22) Lip fixes: ic8_lip_trim adds a closed 'None' viseme key after the last key of every spoken line (AccuLips often ends on an open shape). Re-running `pose` after `lip` covers the mouths with face clips: always use `pose --from`; face_check fails if pose is newer than lip.
- (2026-11-22) Speaker focus applied in part 5: Chaiyot reaction during Amphon's 24 s explanation cut to 3.4 s (32.0-35.4), rest on Amphon.
- (2026-11-22, user) ชัยชนะของคนไม่ยอมแพ้ ท่อน 6 ช็อตจบ ให้อัมพรมองตรงแบบผ่อนคลาย ใช้ Set Free ใน iClone ถอดเป้า Look At และตรวจว่าช่องเป้าหมายว่าง ห้ามใช้การลดน้ำหนักแทนการถอดเป้า ฉากหลังเบลอโดยโฟกัสที่อัมพร ตรวจว่าไฟเติมเห็นรายละเอียดบนใบหน้าจากภาพจริง แม้ตัวตรวจแสงจะขึ้นผ่านแล้วก็ตาม
- (2026-11-22, user) ไฟหน้าอัตโนมัติในขั้น `cams` ให้วัดพิกัดกระดูก Head ของแต่ละตัวจากเฟรมที่มองเห็น วางไฟเติมด้านหน้าห่างประมาณ 110 ซม. สูงกว่าจุดกระดูก 10 ซม. และผูกกับหัวให้ตามท่าทาง ใช้ `face_light_multiplier` กับ `face_light_overrides` ปรับความแรงจากภาพจริงโดยไม่ให้หน้าดำหรือขาวล้น

## Ai-iclone program (user 2026-11-22)
- The Preview window is now the **Ai-iclone** program. AI works ONLY through `Ai-iclone.cmd`: no arguments = manual + status + next; `do` = one step (script steps run by the program, AI steps give a rules card + a file to fill, user steps STOP).
- The AI reads state as text from the same files as the window; no screenshots of the window.
- User approvals typed in chat are recorded with `Ai-iclone approve --said "..."`; the working range with `Ai-iclone range m:ss-m:ss`. Never invent either.
- A step that FAILs twice stops the unchanged method, not the whole authorized task. AI must diagnose and repair independently, then retry once after a verified correction. No repeated user 'try again' message required.
- Ai-iclone.exe (user 2026-11-22): the program is an exe next to scripts/ (launcher/AiIclone.cs, build launcher/build.ps1). Terminal = text for AI; double-click = the window. Ai-iclone.cmd still works.
- Ai-iclone.exe self-installs and self-updates (user 2026-11-22): one exe, no unzip; downloads the latest GitHub Release to %LOCALAPPDATA%\Ai-iclone and copies newer releases over it (work data + paths.local.json kept). New version = bump VERSION + GitHub Release vX.Y.Z with Ai-iclone.exe attached.
- No hidden junk (user 2026-11-22, after deleting 90+ GB): never keep timestamped copies anywhere. Any necessary rollback copy goes in the single scratch directory, never next to the working project; retain at most one per active part, remove after verification. Raw renders are deleted (not Recycle Bin) once the final mp4 passes. Temp size of ic8_jobs is shown in Ai-iclone status and the window; files older than 2 days are deleted automatically after each part (video_check OK) or with `Ai-iclone clean`.

## Ai-iclone MCP for ChatGPT (user 2026-11-22)
- `mcp_server/server.py` is a thin wrapper: each tool runs ONE Ai-iclone command (status, steps, rules, do_next_step, use_part, new_story, set_range, approve, clean_temp_files, version). No part-specific tools, no free Python. New features go into Ai-iclone, never as new MCP tools.
- Child processes get stdin=DEVNULL (sharing the MCP stdio pipe hangs the call).
- Explain things to the user in plain everyday Thai: they are a normal user, not a programmer (user 2026-11-22).

## Vary standing poses (user 2026-11-22)
- User angry: one folded-arms standing clip (MographMotion 02_Female/Stand03) was used almost the whole story, 7 times in 4 parts. It looked boring and brainless. Pick with `Ai-iclone motions` (next rule). `ic8_part.py check` FAILs when 2 people in a part share a standing clip, when a standing clip is already in 2 other parts of the story, or when more than 1 person per part has folded arms. One person standing more than 40 s on one clip gets a WARN: chain 2-3 different calm clips. "Calm" (the 2026-11-21 rule) means slow speed and no big gestures. It does NOT mean the same clip every time.
- Motions per line from the WHOLE library (user 2026-11-23: "กูเจอแต่โมชั่นซ้ำๆ...ยืนกอดอกก็ยืนกอดอกทั้งเรื่อง", "ทำไมถึงมีแค่25 ท่า"): never pick from a short hand list. Put `mood` on lines, run `Ai-iclone motions --write` (scripts/motion_pool.py): speaker -> talk clip, listener -> listen clip, narrator -> idle clip, by sex / posture / mood, least used in the story first, no clip shared in a part, none in more than 2 parts.
- (user 2026-11-22, clarified) The problem is not that a clip looks odd. The SAME motion over and over makes the video look thoughtless, "made by AI with no brain", and viewers will ask why. Each character's body must follow what the story says they are doing and feeling, and change when that changes. Pick a motion for the moment, never a default standing clip.
- (user 2026-11-22) Poses MUST change: never one pose for ~1 min. At least a new pose each part, and a new pose when a person leaves the shot and comes back. Done by the program: `ic8_pose_place.py` ends each body clip at the first camera cut 8-20 s in (max 20 s), and the next clip in `motions` starts on the cut. `check` FAILs anyone on screen > 20 s with only one clip.

## GPT plugin folder (user 2026-11-23)
- `plugin/` holds everything to build a new GPT plugin for Ai-iclone 1.6+: `INSTRUCTIONS.md` (the prompt to paste), `README.md` (plain-Thai setup), `mcp.json`. A fresh PC needs only Ai-iclone.exe (in Downloads) + Python 3; the GPT runs it through MyComp Bot's `shell` tool. Keep the prompt short: the step rules live in Ai-iclone itself, so the prompt never needs a change per version.
- (user 2026-11-23) A fresh install (no story yet) must never show a blank Ai-iclone window: it says in Thai that there is no story yet and what to tell the AI. The window picks up a new story by itself.
- (user 2026-11-23) Auto-update every time the exe is opened by double-click (the window); terminal commands still check at most every 10 min (GitHub limit). An exe kept outside the program folder (e.g. Downloads) now replaces itself with the new launcher too, so it never stays old.
- (user 2026-11-23) Transcription must be fast on any PC: `cut_audio.py` uses Tidmunz whisper.cpp if present, else faster-whisper large-v3-turbo on an NVIDIA GPU or `small` on CPU (int8, all cores, beam 1). The text is only for timing (words come from the .docx). Download only with `--allow-download` after asking once. AIs must not test GPUs / benchmark / install Whisper versions themselves.
- (user 2026-11-23) Whisper words are fixed from the script: `cut_audio.py ... --script <docx>` replaces each segment's text with the exact script words (Thai sara-am normalized), times untouched, Whisper text kept in `heard`. Tidmunz whisper.cpp is searched anywhere in its install with any ggml model (another PC had it but Ai-iclone did not find it).

## Machine names (user 2026-11-23)
- The user has 3 PCs, each with its own MyComp Bot tunnel name (Dino is only one of them). Never write docs, prompts or code that assume one machine name: say "MyComp Bot on any PC". Paths use %USERPROFILE% / %LOCALAPPDATA%, never one PC's folder.

## Transcription never hangs (user 2026-11-23)
- On another PC Tidmunz's whisper hung even on 2-3 s audio and nothing fell back. cut_audio.py now gives Tidmunz whisper a hard limit (60 s + 2x audio), kills it, then uses faster-whisper, then Tidmunz on CPU (-ng). Step `audio` passes `--script` (words from the script docx, same times). If all fail it says TRANSCRIBE FAIL: tell the user, never test GPUs or install things yourself.
- (user 2026-11-23) Call Tidmunz's whisper-cli EXACTLY like Tidmunz does (snapgen_modules/snapgen_whisper_vulkan.py): `-np --vad -vm ggml-silero-*.bin`, threads = cores-1. Without VAD, large-v3 loops on silence and looks stuck. Tested: 66 s part in 16.5 s.

## cam_check: the AI must really check the cameras (user 2026-11-23)
- Before, `cams` only TOLD the AI to look at part_cams.jpg and passed by itself, so the AI skipped looking. New mandatory step `cam_check` after `cams` (scripts/cam_check.py): ALL shots in ONE image `ic8_jobs/part_cams_all.jpg` (label: shot, time, lens, who speaks) + `progress/<story>_<N>_camcheck.json`, where the AI writes per shot what it SEES and true/false for subject_face / framing / clean / differs. Blank = AI WORK (exit 3), any false = FAIL -> fix spec, `cams --shot N`. `ready` refuses to save until cam_check passed.

## Video to motion (user 2026-11-23)
- `Ai-iclone video2motion <clip.mp4> [name]`: a clip of one person -> `<clip folder>\<name>_motion\<name>_CC.fbx` (+ .fbxkey + .3dxProfile, keep together) on CC3_Base_Plus, plus `<name>.bvh` and `<name>_check.mp4`. Any PC (1.7.0+): RTMPose 2D + MotionBERT 3D, ONNX Runtime DirectML on any GPU or CPU (scripts/video_to_bvh.py) -> Blender in background (tools/motion_ai/bvh2blend.py, retarget.py with NOSWING_SPINE=1 so the body does not tip back). No iClone needed. About 1 min for a 10 s clip.
- Needs Blender 4+, and CC3_Base_Plus.fbx exported from Character Creator once under Documents\Reallusion (or env CC_BASE_FBX). One-time setup (Python 3.10-3.13 venv + rtmlib + onnxruntime-directml + MotionBERT ONNX from release models-1, ~250 MB, in %LOCALAPPDATA%\Ai-iclone-tools\mocap2) only with `--allow-install` after asking the user (exit 2 STOP until then).
- Clips that work: whole body with space under the feet, angled ~20 deg (not pure side view), plain background, static camera, 16:9; the video prompt says it is a motion-capture reference, no focus on the face. No fingers; deep bends come out softer. Always look at the check video before using the motion.
- (user 2026-11-23) MediaPipe result (1.6.9 video2motion) = NOT good enough ("too crappy"). MediaPipe guesses 3D from one view: depth, hands, neck and bends are weak. Next: a real video-to-3D-body model (GVHMR / WHAM on the NVIDIA GPU) or a cloud mocap service. Do not tune MediaPipe further.
- (user 2026-11-23) Video-to-motion must work on EVERY PC: only one of the user's PCs has an NVIDIA GPU. So no GPU-only local model as the main path; use a cloud service (or the GPU PC serving the others).
- (user 2026-11-23) The GPU may be used, but plan for a MID-RANGE PC: every PC can run iClone, some are not strong. Video-to-motion must fit that (not only the RTX 4060 Ti 16 GB PC).
- (user 2026-11-23) One PC has an AMD GPU. Video-to-motion must not need CUDA/NVIDIA: use models that run on any GPU (ONNX Runtime DirectML) or CPU, e.g. RTMPose (rtmlib) + MotionBERT. GVHMR/WHAM (NVIDIA-only, SMPL non-commercial) are out.
- (user 2026-11-23) video2motion in iClone: the sitting body came out leaning back with straight legs. Cause: the BVH kept the hips at standing height (sitting body floated), iClone foot contact pulled the feet down. video_to_bvh.py now puts the lowest foot on the floor every frame. RLPy RFileIO.LoadFile(<motion fbx>) imports it as a PROP "RootNode" (plays right, but is not on the character): the motion goes onto a character only by dragging the FBX onto it in iClone.
- (2026-11-23) Real cause of the lean-back on Kevin (ActorCore, HIK transfer): iClone drops the counter-rotation of the waist/spine when the CC_Base_Hip bone is TILTED, so the whole body tilts back (proved with test poses: same sit, hip bone tilted 30 deg -> lean back). Fix: retarget.py HIP_YAW_ONLY=1 (video2motion sets it) keeps only the heading on CC_Base_Hip; waist/thighs carry the tilt. Also: iClone plays a 24 fps FBX as 60 fps frames (240 frames = 4 s). Importing 4 motions in a row onto one avatar crashed iClone 8: test each motion on a fresh character/scene, never stack imports.

## FFmpeg on every PC (user 2026-11-23)
- Other PCs failed with ffmpeg/ffprobe: ic8_part.py, ic8_gui.ps1, progress_board.py, tools/transcribe.py had THIS PC's path (hermes	oolsfmpeg-9.0.1) hardcoded. Now all use `paths.ffmpeg("ffmpeg"|"ffprobe")`: env FFMPEG_DIR -> PATH -> Tidmunz Studio's own copy -> any <app>	oolsfmpeg*in -> imageio-ffmpeg. Never hardcode a tool path again.
- `Ai-iclone doctor` checks this PC's tools (ffmpeg, ffprobe, Python, Blender, iClone jobs folder). AIs on other PCs: run `Ai-iclone update` then `doctor`; do not install other ffmpeg copies or edit paths by hand.

## Progress, log and fail report (user 2026-11-23)
- "ทำทุกอันในเครื่องมือเป็นเปอร์เซ็นต์จริง": every step shows a REAL % (i of n done: characters, lip talkers, sub-steps, frames), never a fake spinner. While waiting for iClone, keep the real % and show what we wait for + seconds of the hard limit; a "NN%" read from the iClone screen counts as real.
- Every log line in progress/now_log.txt = clock + seconds since the step started. On any FAIL the program writes progress/last_fail.txt: command, step, seconds, the text on screen (UI Automation of iClone dialogs + OCR of the whole screen) and one picture. GPT reads it with `Ai-iclone log` (MCP tool `log`) and fixes the real cause, no blind waiting/guessing.
- "ไฟล์ OCR อย่าทำเป็นขยะ": the OCR screenshot is deleted right after it is read; each wait reads the screen fresh (every 30 s). Only one fail picture is kept (progress/fails/) and it is deleted, with last_fail.txt, as soon as that step passes.
- OCR = the OCR built into Windows (scripts/ocr.ps1, no download). A PC whose Windows has no OCR language installs rapidocr_onnxruntime once by itself (pip --user), so every PC can read the screen.
- If iClone is not running, a step that needs it fails at once with that message (no waiting).
- (user 2026-11-23 "ต้องมีเปอร์เซ็นทุกอัน แล้ววัดจริงจากการทำงาน") EVERY row has a measured %: running script steps = their own count (characters, talkers, shots) or, if they have none, actions done / actions the same step took last time it passed (progress/step_ops.json; first time = lines it printed last run in now_log.txt). AI steps = what is filled in their file (plan: who speaks per line + characters placed + shots covering the audio; cam_check: every see + true/false answer). Story rows = what is filled / found on disk. Header = whole part %.
- Every PC updates itself (user 2026-11-23 "ทำไมเครื่องอื่นไม่อัปเดต"): scripts/ai_iclone.py runs scripts/selfupdate.py at every start (exe, Ai-iclone.cmd, GPT/MCP), at most once per 10 min, `Ai-iclone update` = now. Never in a git checkout; stories/parts/progress and paths.local.json are never overwritten; a failed update is printed, never silent.
- No junk files (user 2026-11-23 "โหลดมาแล้วก็สำรองแล้วก็ลบทิ้ง... อย่าเอามาเป็นขยะ"): downloads, test clips, previews, conversions and other temporary files go in ONE temp folder and are deleted as soon as the test is over. The only thing kept is the finished work, saved in its one project. Never scatter files in Downloads or other folders the user has to hunt for; if something must be kept, say the exact path.
- ONE progress bar (user 2026-11-24, "ให้มันโหลดแค่ที่ช่องเดียว"): the Ai-iclone window shows a single bar under the tabs, "done/all ขั้น · %", where the running step's measured % fills its share. Step rows show no % and no bar of their own (only status, time, and the one line of what the job does now). Window small (330 px wide, user 2026-11-24 "ใหญ่เกินไป"); log = a small box at the bottom with only the last 2 lines, updating as the job runs.
- Open iClone yourself (user 2026-11-24 "มึงเปิดให้กูมาเป็น100รอบแล้ว"): if a task needs iClone and it is not running, start `iClone 8\Bin64\iClone.exe` and wait for ic8_jobs\mcp_autostart_status.txt to change (hard timeout). Never ask the user to open it. Pending .py files left in ic8_jobs\run make the watcher refuse to start (BLOCKED): move them to run\stale first.
- iClone time: RTime is 6000 per second (`RTime.FromValue(int(s*6000))`, `GetTime().ToFloat()/6000`).
- iClone freezes on Play/click (user 2026-11-24 "ลองกดเล่นลองกดเลื่อนดู"): it is not the character size. Test in this order: restart iClone → Play on an empty scene → load the character + motion → Play. On 2026-11-24 the same character + library motion froze in the old session (Not Responding, low CPU/GPU, no dialog) and played fine after a restart, so restart first before blaming the motion or character.
- Blender AI-keyed body motion works (2026-11-24): Blender keys CC_Base bones on the CC3 base FBX (Hip = yaw only, tilt on Waist), exports the armature only, copies .fbxkey/.3dxProfile beside it, then tools/motion_ai/ic_imp2.ps1 imports it onto the selected avatar. Face stays on the normal pipeline.
- 2026-11-25: ผู้ใช้สั่งให้ทำตามโปรแกรมพรีวิวนิทาน (Ai-iclone) เป็นขั้นตอนหลัก ไม่ข้ามขั้นหรืออนุมัติแทนผู้ใช้
- 2026-11-26: ทำงานท่อนที่ผู้ใช้สั่งต่อเนื่องเองตาม Ai-iclone do ไม่ให้ผู้ใช้สั่งซ้ำทุกขั้น แก้ปัญหาและตรวจคุณภาพเอง หยุดเฉพาะจุดอนุมัติจริงหรือข้อผิดพลาดที่แก้ไม่ได้ ไม่เริ่มท่อนอื่นก่อนท่อนปัจจุบันเสร็จ

## 2026-11-26 — Preview is the controller; semantic/age QA
- Run Ai-iclone.exe first, follow its current step/card and Ai-iclone do; no independent step jumping, no fabricated green flags, no changing validators to make a rejected image pass. A failed step gets one corrected retry per verified change; if no safe correction is possible, stop with the exact blocker. Never loop --force or bypass approval.
- Plan from timed narration and visible action, verify actual wardrobe, hair/color, age, props and venue, not just camera framing or numerical checks. Children must use age-specific motions; a two-year-old must never stand hands-on-hips or perform adult idle gestures. Carrying needs a real matched mother/child pose, hand support, contact and relative motion; inspect multiple frames before marking pass.
- แม่สื่อหรือมือที่สาม ท่อน1: rejected previous draft. นงลักษณ์ชุดธรรมดาอุ้มลูกชายอายุสองขวบในฉากเปิด; ไม่ใช้ชุดแต่งงาน. ตรวจผม/สีผมของพ่อจากตัวละครจริงก่อนใช้. เล่าตามบทจริง: ครอบครัว หย่า เรียนตัดผม ประกวดรองชนะเลิศ. ห้ามเอาหน้าร้านมาแทนทุกเหตุการณ์หรือให้คนยืนนิ่งประกอบบทโดยไม่มีการกระทำที่ตรงบท. ห้ามอนุมัติภาพหรือเรนเดอร์แทนผู้ใช้.

- 2026-11-26: ผู้ใช้ไม่ผ่านมุมกล้องเปิดท่อน 1 ให้แก้ภาพเปิดก่อน: เห็นนงลักษณ์ชุดธรรมดาอุ้มลูกวัยสองขวบทั้งแม่และลูกในเฟรมเดียว มีพื้นที่เหนือศีรษะ ไม่ตัดแขนที่ประคองลูก ไม่แยกเด็กยืนเท้าเอว ไม่ใช้ฉากหรือมุมที่ไม่ตรงบท. ตรวจภาพจริงก่อนผ่าน.

- 2026-11-26: ท่อน 1 แยกงานตามฉากเป็น 1.1, 1.2, 1.3 รวมเสียงเดิม 65.48 วินาที โดยไม่เปลี่ยนท่อนอื่น เพื่อไม่ใช้สถานที่ผิดบท. ทำภาพเปิดจริงก่อน.

- 2026-11-26: ผู้ใช้ขอทำท่อนที่ 1 ของเรื่องที่เปิดอยู่ ดำเนินต่อจาก 1.1 ตามสถานะใน Ai-iclone

- 2026-11-26: ผู้ใช้ย้ำให้ทำท่อน 1 ตามขั้นตอนของ Ai-iclone Preview เมื่อภาพเผยปัญหาท่าอุ้มให้กลับไปแก้ที่ขั้นวางโมชั่นและใส่ท่าก่อนตรวจกล้องซ้ำ

- 2026-11-26: ผู้ใช้ยืนยันให้ยึดรายการใน Preview ท่อน 1 ถึง 10 เลือกท่อน 1 ตามที่สั่ง และทำผ่านโปรแกรม Preview

- 2026-11-26: ถ้าผู้ใช้บอกให้ทำตาม Preview ให้อ่านชื่อเรื่องและเลขท่อนจากหน้าต่างจริงก่อน เพราะตัวเลือกบนหน้าต่างอาจต่างจาก CLI; งานนี้คือ ชัยชนะของคนไม่ยอมแพ้ ช่วง 14m38 ท่อน 1 จาก 10

- 2026-11-26: ผู้ใช้ให้ Preview แสดงเฉพาะเรื่องที่ใช้งานล่าสุด งานปัจจุบันคือแม่สื่อหรือมือที่สาม ย้ายใบงานเรื่องที่เลิกทำออกจากรายการเรื่องของ Preview

- 2026-11-26: ทำแม่สื่อหรือมือที่สามจากบทล่าสุด ออกแบบการกระทำและกล้องตามเหตุการณ์ของบท ทำงานใน Preview

- 2026-11-26: ผู้ใช้ให้ AI ทำต่อเองครบทุกขั้นจน Preview เปลี่ยนกล้องเป็น Switch สำเร็จ แล้วจึงส่งภาพให้ผู้ใช้ตรวจ

## 2026-11-26 — user rule: save iClone projects only through the visible menu
- **Never save an iClone project with a Python/RLPy script, watcher job, CLI, PowerShell helper, simulated Ctrl+S, or simulated Ctrl+Shift+S.** This supersedes all older instructions that allowed scripted GUI save commands.
- Save only by manually using the visible iClone File > Save Project or File > Save Project As menu. Use the live app UI; do not use a shortcut or a script to trigger the save.
- Remove/disable save automation. `scripts/ic8_save.py` is forbidden and removed. `scripts/ic8_gui.ps1 save/saveas` must refuse without saving. Any step that used to auto-save must stop and direct the operator to the File menu.
- After the menu save, verify the updated nonempty file and clean title. Render the current open scene without reopening. Preserve the previous valid project until this check passes.

## 2026-11-26 — iClone freeze diagnosis: session memory pressure
- When clicks or Play hang, record iClone private/working memory, free physical RAM, pagefile use, and timeline movement before blaming a character or motion.
- In this incident the old iClone session reached 35.5–36.1 GB private memory and 22.5–23.4 GB working set; the PC had 0.17–0.45 GB free RAM and 22.5–23.8 GB pagefile in use. Play stayed active without moving the timeline for about 22–25 seconds; hiding Timeline and disabling cloth did not help, while scrubbing was about 45–49 ms.
- After preserving the scene with visible File > Save Project As and restarting the stuck process, free RAM rose to 26.64 GB. Play worked in an empty scene. Both the recovery copy and original `ท่อน1.1.iProject` reopened through File > Open; the original played through the part with 18.17 GB free RAM and 9.12 GB private memory. The earlier load failure was session memory pressure; there is no evidence that the project file or motion was corrupt.
- Freeze triage order: preserve through the visible File menu only, restart iClone, test Play in the empty scene, reopen the same project through File > Open, then test its playback. If it works, keep Preview progress and continue at its current review gate. Rebuild from step 1 only if a clean-session test still fails or the user explicitly requests a fresh production pass.

## 2026-11-26 — Opening scene correction: mother and child
- The male character added to this story is นงลักษณ์’s coworker, not the child’s father. Show him only in work contexts; do not place him in the opening family scene.
- Opening shot: mother holds her child, looks at the child’s face and gives a gentle smile; the child looks back and smiles softly. Keep the acting slow and restrained, with only small natural movement.
- Emphasize the mother’s and child’s expressions. Use a light, simple set if the current set contributes to memory pressure or playback stalls, and use camera depth of field / background blur to keep attention on their faces.

- ท่อน 1.1 ใช้ผนังบ้านสีอุ่นและหน้าต่างเล็ก เบลอฉากหลัง ซ่อนพร็อพเดิม ช็อตแรกเห็นแม่อุ้มลูกและบริบท ช็อตถัดมาเปลี่ยนขนาดภาพให้เห็นสีหน้าใกล้ขึ้นอย่างชัดเจน
- ตัดช็อตคนเดิมหรือคู่เดิมให้ขนาดตัวแบบในเฟรมเปลี่ยนชัดเจน เทียบภาพนิ่งจริงก่อนผ่าน เปลี่ยนซ้ายขวาอย่างเดียวไม่พอ ถ้าตัดไปคนละคนให้ใช้ขนาดภาพเท่ากันได้

## Texture-only PBR

For texture-only PBR work, keep the mesh and UVs. Generate or extract one Base Color / Normal / Roughness / Metallic / Height set per material, with AO when supported. Keep plaster and ordinary wood nonmetallic. Supply separate maps for iClone and an ORM pack when using glTF. Use the normal convention required by the destination renderer. For an open window, leave the hole open so the scene artist can place their own exterior. Verify under neutral and angled light; identify approximate maps separately from model-derived or scanned maps.
- 2026-11-26: ทำตาม Preview ทีละขั้น แก้ข้อที่ไม่ผ่าน แล้วทำต่อจนเปลี่ยนเป็นกล้อง Switch สำเร็จ ค่อยหยุดให้ตรวจ

- 2026-11-26 (user): ใช้ GitHub main และ Ai-iclone Preview เป็นหลัก ทำท่อนที่เลือกจากข้อแรกที่ไม่ผ่านถึง Switch โดยไม่ถามต่อทีละขั้น อ่านการ์ดกฎทุกข้อ แก้และทดสอบใหม่เมื่อผิดพลาดตามกฎ ตรวจบท ตัวละคร อายุ การแสดง อารมณ์ ฉาก กล้อง และภาพจริงทุกช็อต (ตัวเลขอย่างเดียวไม่พอ) ตรวจกล้อง โมชั่น แสง สีหน้า Switch; เมื่อ timeout ให้ตรวจและกู้สถานะเดิมก่อน ห้ามเริ่มซ้ำโดยไม่ตรวจ ห้ามแก้หรือลบงานเดิมโดยไม่สำรอง ห้าม render ก่อนอนุมัติ หยุดเมื่อ Switch ผ่านจริงหรือพบข้อผิดพลาดที่แก้ไม่ได้ตามกฎ

- 2026-11-26: ก่อนส่งคำสั่งเข้า iClone ทุกครั้ง ต้องตรวจภาพหน้าจอจริงและหน้าต่างที่เปิดอยู่ก่อน ว่าไม่มีการโหลดฉาก/อัปเดตฉาก/บันทึก/ประมวลผลหรือกล่องข้อความค้าง และตรวจคิวงานเดิม ห้ามส่งคำสั่งซ้อนหรือถือว่า Responding=True เพียงอย่างเดียวคือพร้อม หากจับภาพไม่สำเร็จ ให้กู้การเชื่อมต่อและตรวจใหม่ก่อนส่งคำสั่ง

## 2026-11-26 — iClone hangs on every click/Play: an outside UI Automation client (real cause, measured)
- User: restarting iClone never fixed it ("รีปิดเปิดเป็น100รอบแล้ว"). Do not answer a hang with "restart iClone".
- Measured on ท่อน1.2: iClone Not Responding 24/25 s with free RAM 17 GB, GPU 2%, no disk/paging, no watcher job, no dialog. A Frida stack sample of the main thread showed it inside UIAutomationCore (UiaRaiseAutomationEvent / UiaClientsAreListening / UiaReturnRawElementProvider) walking Qt Quick items: iClone was serving another program's accessibility (UI Automation) listener for every UI change.
- Stopping ic8_startup_popup_guard.ps1 did NOT help (still 20/20 hung). Killing Codex's computer-use helpers (`codex-computer-use.exe` and `codex-computer-use-swift.exe`, children of the Codex ChatGPT.exe) fixed it at once: 0/30 then 0/30 hung, without restarting iClone. Restarting iClone cannot help because the listener lives in the Codex app, not in iClone.
- When iClone hangs: check `Get-Process codex-computer-use*` first and stop those helpers (Codex starts a fresh one when it needs it), then measure Responding for 30 s. Avoid Codex/ChatGPT "computer use" / "work with apps" on iClone while it is open.
- 2026-11-26: ผู้ใช้จัดฉากท่อน 1.2 เองและยืนยันทุกขั้นพร้อมเรนเดอร์ อนุมัติให้เรนเดอร์ท่อนนี้โดยไม่แก้กล้องหรือโมชั่นที่ผู้ใช้จัด ตรวจสถานะจริงและบันทึกการอนุมัติตามระบบก่อนเรนเดอร์
- 2026-11-26: ผู้ใช้สั่งทำท่อนที่สาม (1.3) ต่อหลังเรนเดอร์ท่อน 1.2 สำเร็จ; ท่อนใหม่ทำตาม Preview ปกติ ไม่ใช้การอนุมัติของท่อนก่อน

- 2026-11-26: ท่อน 1.3 เปิดฉากที่เลือก วางตัวละครและใส่เสียงให้ครบ แล้วหยุดให้ผู้ใช้ฟังและตรวจเองก่อนทำกล้องหรือเรนเดอร์

- 2026-11-26: ผู้ใช้ให้ย้าย iClone ไปทำงานในจอที่สอง

- 2026-11-26: ไม่บังคับ foreground สำหรับงาน Python watcher; ยังต้องตรวจหน้าจอ โหลด modal และคิวเดิม; คำสั่งเมาส์/คีย์บอร์ดยังคงตรวจ foreground

- 2026-11-26: ยึดสถานะ Preview สดเป็นแหล่งอ้างอิงเดียวในการเลือกขั้นงาน อ่าน Ai-iclone ก่อนลงมือ เรียก do ทีละข้อ รอผลจริงก่อนข้อถัดไป ห้ามอาศัยความจำเลือกสคริปต์ย่อยเอง เว้นแต่การ์ดกฎของข้อปัจจุบันระบุให้ใช้; ท่อน 1.3 หยุดหลัง sound เพื่อให้ผู้ใช้ฟังเอง

- 2026-11-26: Preview dispatch guard installed on local PC: single flight, per-step permit for ic8_part and GUI helper; camera repair via repair-cams; no direct calls. Raw watcher and generic tunnel not OS-sandboxed; no reload during active user review.

- 2026-11-27: เก็บข้อเสนอเปลี่ยนลำดับ Preview ไว้ก่อน ยังไม่แก้: ผู้ใช้ต้องการฟังเสียงก่อนร่วมคิดโมชั่น. งานปัจจุบันแก้เฉพาะท่อน 1.3 ให้นงรักษ์ยืนถือถ้วยรองชนะเลิศ มองถ้วยและยิ้มธรรมชาติ ย้ายจุดยืน ทดลองโมเดล 3D เดิมสร้างถ้วยสวยๆ ก่อน.
2026-11-27: ท่อน 1.3 ผู้ใช้ให้เปลี่ยนเป็นเวทีประกวด มีป้ายประกวดการแข่งขัน นงรักษ์ยืนถือถ้วย มองถ้วยและยิ้ม ให้เห็นเวทีเพียงเล็กน้อย ไม่เปลี่ยนลำดับ Preview ตอนนี้

- 2026-11-27: ท่อน 1.3 ยกเลิกการส่งตัวละครไป Blender เนื่องจากข้อจำกัดไลเซนส์ กลับไปทำใน iClone ตาม Preview เดิม ใช้เวทีใหม่และถ้วยรองชนะเลิศสีเงินโลหะขัดเงา นงรักษ์ถือถ้วยอย่างธรรมชาติ

- 2026-11-27 ท่อน 1.3 ผู้ใช้ปิด AI อีกตัวแล้ว อนุญาตให้ทำต่อใน iClone: ใช้เวที PBR รุ่นใหม่และถ้วยเงิน ตรวจภาพก่อนเรนเดอร์ ไม่เขียนทับงานเดิมโดยไม่สำรอง

- 2026-11-27 ผู้ใช้อณุญาตให้ใช้คีย์บอร์ดตามปกติสำหรับงานท่อน 1.3 ไม่ต้องแก้ระบบควบคุมเพิ่ม

- ท่อน 1.3 นงรักษ์ ยิ้มพอดี ภูมิใจในตัวเอง ไม่แสดงเกินจริง

- ท่อน 1.3 ให้ยกมือและถ้วยขึ้นระดับอก ไม่แค่เลื่อนถ้วยลอย ตรวจภาพจริง

- Native Python jobs: no foreground/window bounds/screen OCR blocking. Keep process response, single-flight, active watcher, and Qt modal/progress checks. Only real keyboard/mouse GUI chores require foreground protection.

- Goal Tracker: ใช้บริบทล่าสุดของแชตเป็นเป้าหมาย ไม่ล็อกชื่อเรื่อง ท่อน หรือช็อต ให้ลงมือทำต่อจริง ตรวจผล และใช้ Achievement Key เฉพาะเมื่อบรรลุเป้าหมาย โดยรักษาจุดรออนุมัติของผู้ใช้.

- 2026-11-27 (user): เรื่องแม่สื่อหรือมือที่สาม ท่อน 1 แบ่งแล้วเป็น 1.1, 1.2, 1.3 เท่านั้น โฟลเดอร์ Save เก็บเฉพาะ ท่อน1.1.iProject, ท่อน1.2.iProject, ท่อน1.3.iProject ห้ามสร้าง ท่อน1.iProject ซ้ำ ห้ามวาง backup/recovery/test/SaveTemp ที่หมดการใช้งานในโฟลเดอร์งาน ทุกเรื่องให้ใช้ชื่อไฟล์หลักเดียวต่อท่อน สำรองชั่วคราวเฉพาะเมื่อจำเป็นในโฟลเดอร์ scratch เดียว ล้างหลังตรวจผ่าน ไม่แตะ avatar_cache, scene_cache, props หรือไฟล์ต้นฉบับ

## AccuPOSE-first — mandatory for static contact/holding (2026-11-27)
Before choosing any body motion, consult docs/accupose_presets.md (420 poses) and docs/motion_catalog.md. For static holding, handing, seated or supported/contact poses, choose a suitable existing AccuPOSE preset first (e.g. Basic Stand for upright trophy holding), then adapt wrists, elbows and fingers. Do not layer an incompatible idle clip on top of the pose. Preserve the base pose; use subtle head motion and blink. Inspect actual contact through the shot. Gesture .iHand library: resolve the installed Reallusion Templates/Animation/Gesture folder on this PC; inspect suitable hand presets, not just filenames. For complex existing motion, inspect DataLink connection and linked avatar identity; send the current pose/motion to Blender, adjust the existing animation and send back only the intended actor/range. DataLink roundtrip is not yet verified in this story. Never invoke RFileIO.LoadFile on .rlDikPreset (known crash); use the AccuPOSE panel. Do not render before approval. If a relevant reference already exists, read and reuse it before writing a new helper. Do not treat this rule as evidence a pose was applied.

## Attach after pose — mandatory (2026-11-27)
For a prop intended to remain on a body part, fit the pose and prop contact first; use Attach (permanent parent to the correct sub-node, e.g. hand for held trophy, head for glasses/hair). Preserve world placement, scale and orientation at attach time; inspect parent and parent node, check relative transform at start/middle/end and actual contact. Do not use repeated world-position tracking as a substitute for Attach when the prop must stay on the body. Native Link is also acceptable for ordinary held props, including continuous holding; use time keys for handoff/release. For hair, parenting a prop to head does not convert it into a skinned hair asset; distinguish the two. Save the same main file via the authorized visible File > Save Project workflow at the approval gate; no duplicate files or render before approval. If the attachment API or GUI is not verified, stop and report the actual blocker rather than marking success.
- 2026-11-27: Once grip or head alignment is visually correct, Attach or Link the intended prop to the exact hand/head bone (not just avatar root); verify actual parent and stable local offset over time, then save only at authorized menu-save gate. Do not use repeated world keys as a substitute for verified Attach or Link. A hair prop attached to head follows head but is not automatically converted to native skinned hair.
- 2026-11-27 (user clarification): Ordinary handheld props may use native Link instead of Attach; no need to convert to Accessory. Prefer exact hand sub-node and preserve world alignment. Attach for permanent accessories only when useful. Verify link target at start/middle/end and actual grip before save; use the visible existing Modify controls for small position fixes rather than rerunning Pose. No render before approval.
- Before Attach/Link a held prop, clear the avatar Look At target pointing to that same prop using Modify > Look at > Set Free; zero weights alone leave a dependency cycle. Verified in iClone 8.71: Pick Parent on avatar, Link ... > search exact CC_Base_R_Hand > Align None > OK. Verify actual sub-node and relative offset across the clip. Do not rerun pose for small prop changes.

- 2026-11-27: หลัง 1.3 ผ่าน Video Check ให้ยึดแผนท่อนที่มีอยู่แล้ว ห้ามแบ่งท่อนย่อยหรือเปลี่ยนแผนเดิมเองโดยผู้ใช้ไม่ได้สั่ง ตรวจ WAV/บทก่อนทำ เก็บไฟล์ต้นฉบับและงานเก่า ใช้จอที่สองเมื่อทำได้; หยุดที่ Switch/พรีวิวเพื่อรอผู้ใช้อนุมัติก่อนเรนเดอร์.

- 2026-11-27 (user): เกณฑ์ Video Check ด้านความยาว: วิดีโอต้องครอบคลุมเสียงต้นฉบับทั้งหมด ห้ามสั้นกว่าเสียงที่กำหนด เพราะภาพ/Motion จะขาดช่วง; วิดีโอยาวกว่าเสียงได้ ผู้ตัดต่อตัดส่วนท้ายเอง ไม่ต้องตัดภาพทิ้งหรือเรนเดอร์ใหม่เพียงเพราะยาวเกิน. ตรวจเสียงและจังหวะภาพแยกจากความยาว.
- 2026-11-27: Both New Story and Continue Part prompts must contain the same detailed reusable project/tool handbook, live Script Catalog, plugin instructions and Skills. Continue adds active story and current progress only. Never rely on chat memory for tool availability. Use installed plugin, Preview and existing scripts before writing new ones. Goal tracker interval 90 seconds; preserve preview priority, busy/draft guards and completion stop.

# Chrome Preview Bridge / Goal Tracker — ใช้ทุกแชตและทุกท่อน

- Chrome Extension iClone Preview to Chat คือเครื่องมือทำงานจริง ไม่ใช่แค่ปุ่มคัดลอก Prompt. เปิด Chrome ที่แชต CC5 เป้าหมายและกด “ผูกแชตนี้สำหรับส่งภาพ” หลังตรวจชื่อเรื่องปัจจุบัน; ต้องผูกใหม่เมื่อย้ายแชตหรือเปลี่ยนเรื่อง. ไม่ส่งภาพไปแชตเดิมโดยเดา URL. Relay: tools/chrome_preview_bridge/start-relay.cmd (ถ้าทำงานอยู่แล้วไม่เปิดซ้ำ).
- ใช้ Dino Bot Tunnel shell จาก project root. ตรวจ progress/now.json และหน้าต่าง iClone ให้ตรงท่อนก่อนจับภาพ. คำสั่งจับภาพหน้าต่างจริงโดยไม่เรนเดอร์: py -3 -B tools/chrome_preview_bridge/capture_preview.py. เพิ่ม --send เพื่อส่งภาพหน้าต่างเข้าแชตที่ผูกไว้สำหรับตรวจงาน/หน้าต่าง Modify/ข้อผิดพลาด: py -3 -B tools/chrome_preview_bridge/capture_preview.py --send. ไม่ต้องจับภาพเดสก์ท็อปทั้งหมด ไม่ต้องให้ผู้ใช้กดส่งเอง. ถ้า iClone ยังไม่เปิดท่อนตรงกัน ให้แก้ที่สาเหตุ ไม่ส่งภาพเก่า.
- ภาพตรวจกล้อง: ใช้ Ai-iclone.exe do ตาม rules card ขั้น cams; ic8_part.py สร้าง part_cams.jpg และเรียก queue_preview.py อัตโนมัติ. ไม่สร้างระบบซ้ำ ไม่เรนเดอร์วิดีโอเพื่อแคป. หากต้องจัดคิวภาพ JPEG ที่ตรวจว่าใหม่และตรงงานแล้ว: py -3 -B tools/chrome_preview_bridge/queue_preview.py "<path.jpg>" "<story>" "<part>". ตรวจว่าเป็น JPEG และชื่อเรื่อง/ท่อนตรงสถานะสด. ปุ่ม “แนบภาพกล้องล่าสุด” ใช้แนบ contact sheet ด้วยมือ ไม่กดส่งเอง.
- อ่าน tools/preview_bridge_local/job.json เฉพาะสถานะ id/state/phase/result; pending = รอ, claimed = กำลังส่ง, sent = พบใบตอบรับ, needs_review = ต้องตรวจข้อความจริงก่อนตัดสินใจ ห้ามส่งซ้ำหรือปลอมใบตอบรับ. หลังเห็นภาพในแชต ให้ตรวจองค์ประกอบจริงและแก้เฉพาะส่วนที่ผิดตาม flow; ห้ามอนุมัติแทนผู้ใช้.
- Goal Tracker: ปุ่มเริ่มติดตามทันที/พักติดตาม ใน popup หรือกล่องลอย. ใช้บริบทแชตปัจจุบันทุก 90 วินาที. รอ GPT ตอบจบ ไม่ทับ draft หรือรูปแนบของผู้ใช้; ภาพพรีวิวมีสิทธิ์ก่อนข้อความติดตาม. เมื่องานถึงเป้าหมายจริงหรือ gate ที่ผู้ใช้กำหนด ให้ตอบรหัส ACHIEVEMENT ที่ระบบส่งมาเป็นบรรทัดสุดท้ายเดี่ยว ๆ เท่านั้น; ไม่เดารหัส ไม่ใช้รหัสจากแชตเก่า ไม่พิมพ์ถ้ายังไม่ผ่าน. ถ้าระบบไม่หยุดให้พักก่อนและตรวจข้อผิดพลาด.
- ใช้ได้ทั้งแชตเริ่มเรื่องใหม่และแชตทำท่อนต่อไป. หากไม่พบปุ่ม/Relay/การผูกแชต ให้ตรวจการติดตั้งและสถานะจริงก่อนสรุปว่าเครื่องมือไม่พร้อม. เก็บคีย์และ URL ผูกแชตไว้ในเครื่อง ไม่คัดลอกลง Prompt/GitHub.

อ่าน docs/CHROME_PREVIEW_GUIDE.md ฉบับสดก่อนใช้ส่วนขยาย
- 2026-11-27: Cast → Sound → Pose → Lip → Cams. ใส่ Project Sound ครั้งเดียวหลังวางตัวละคร ตรวจชื่อคลิปและช่วงเวลา Timeline ที่เฟรม 0. การแก้ Pose/Motion/สีหน้า/กล้องหรือเพิ่มตัวละครในฉากเดิมไม่ต้องนำเสียงเข้าซ้ำ. ใส่ใหม่เมื่อเปิดโปรเจกต์ใหม่ เปลี่ยนไฟล์เสียง หรือยืนยันว่าเสียงผิด/หาย. Lip Sync หลัง Pose เฉพาะผู้พูด ไม่ใช่ใส่ Project Sound ซ้ำ. ไม่ข้ามจุดอนุมัติ.

- 2026-11-27 (user): ห้ามถ่ายแต่ใบหน้าซ้ำๆ ในเสียงบรรยาย ต้องออกแบบภาพตามเหตุการณ์: establishing, medium/action, two-shot, insert ของสำคัญ, reaction เมื่อจำเป็น; เห็นมือ สิ่งของ สถานที่ และความสัมพันธ์เมื่อบทกล่าวถึง ไม่ใช้ข้อจำกัด 80/100mm เป็นข้ออ้างตัดกิจกรรมออกจากเฟรม. เลนส์ 28–100mm ตามหน้าที่ช็อต ห้ามภาพกว้างไร้ความหมาย. ตรวจว่าภาพสื่อบทจริงก่อนส่ง.

## 2026-11-27 — Mandatory shot-size rhythm (user)
- Plan the entire shot sequence by visible framing and narrative function, not lens or left/right angle alone. For each shot record subject, size (contextual chest-up / MCU / CU / OTS / insert / establishing), purpose, and the visible difference from adjacent shots. 80/100 mm is a lens constraint, NOT a shot-size category. Change distance and target to vary the actual composition while keeping established framing constraints.
- FAIL a sequence dominated by same-scale face-only shots (including 80 mm left, 80 mm right, other faces at the same size). Small angle shifts, switching Camera_A/B, or changing 80 to 100 without a visible size change do not count as diversity. Same-subject cuts require visibly different scale AND meaningful angle; matching reverse shots of different speakers are allowed for a motivated dialogue pair, not as the entire sequence.
- Use a wider contextual chest-up/OTS composition to establish relationship or action, MCU for normal storytelling, CU for emotional emphasis, and a relevant insert/reaction when the script and existing framing rules permit. Do not force a wide/full-body shot, insert, or arbitrary cut. Preserve screen direction, speaker coverage, continuity and slow motion. A close-up is a storytelling accent, not the default for every shot.
- At cam_check inspect the full actual contact sheet as a sequence, not isolated thumbnails. Label each shot's actual framing and compare the visible head/body size, composition and purpose. If the sequence reads as repeated faces with minor left/right changes, mark the affected differs=false and describe the framing repair; do not pass until revised fresh images visibly solve it. Compare previous part's last shot and current first shot. In future Sleep Mode, repeat this review independently as director/editor before render; score cannot override a repetitive sequence. This is a visual QA rule, not a demand to alternate focal lengths.

- 2026-11-27 (user): Motion ที่มือใกล้หัว/ร่างกายคนอื่น ห้ามอนุมัติจากภาพกลางช็อตหรือระยะระหว่างกระดูกเพียงอย่างเดียว ตรวจภาพทุกช่วงการเคลื่อนและรอยต่อคลิป เพิ่มความถี่ในช่วงเสี่ยง ตรวจทั้งมือ นิ้ว ศีรษะ ผม และพร็อพจริงหลายมุม; ถ้าชน/ทะลุหรือท่าไม่ธรรมชาติให้ FAIL และซ่อม Pose ก่อนกล้อง หากไม่ต้องสัมผัสจริง ให้ใช้ท่าจากคลังที่สื่อกิจกรรมและเว้นระยะ ไม่ฝืน IK.


## Current save/render rule (2026-11-27)
Switch -> frame zero -> native File > Save Project -> Render the current open scene. Do not reopen merely to test saving. If save cannot be verified and the user authorizes live rendering, use Ai-iclone do --render-live at Ready, then Ai-iclone do to Render. The save remains pending; verify video separately. Preserve the live scene and do not advance to another part until saved. Never use scripted project save or mark a failed save complete. This supersedes earlier mandatory reopen instructions.


## 2026-11-27 — AI execution ownership
ข้อความติดตามนี้เป็นคำสั่งให้ AI ลงมือทำงานต่อเองตามสิทธิ์และขอบเขตที่ผู้ใช้ให้ไว้ ไม่ใช่คำสั่งให้ผู้ใช้ลงมือแทน ห้ามโยนคำสั่ง CLI/PowerShell/Python การพิมพ์ข้อความ การกดปุ่ม หรือขั้นตอนแก้ไขกลับไปให้ผู้ใช้ทำ หากมีเครื่องมือที่ทำได้ ให้เรียกใช้เอง ตรวจผลจริง แล้วทำขั้นถัดไปทันที ไม่ต้องขอให้ผู้ใช้พิมพ์ ลองใหม่ หรืออนุญาตซ้ำสำหรับการแก้ไขและลองใหม่ที่อยู่ในขอบเขตเดิม เมื่อเจอข้อผิดพลาดให้แก้ต้นเหตุหรือเลือกวิธีที่ได้รับอนุญาตแตกต่างจากเดิมก่อนลองใหม่ ไม่วนคำสั่งเดิมที่ไม่เกิดผล ขอผู้ใช้เฉพาะการอนุมัติที่จำเป็นจริง การให้สิทธิ์ที่เครื่องมือกำหนด หรือข้อมูลที่หาเองไม่ได้; หากทำไม่ได้จริงให้แจ้งข้อจำกัดที่พิสูจน์แล้ว ไม่อ้างว่างานสำเร็จ
กฎนี้แทนข้อความเก่าที่บังคับให้ผู้ใช้พิมพ์ลองใหม่หลังแก้ไขงานเดิม; จุดอนุมัติจริงยังคงเดิม.


## 2026-11-27 — ซ่อมเฉพาะจุดและป้องกันเสียงซ้อน
- ใช้กับทุกเรื่องทุกท่อน ไม่กำหนดจำนวนท่อนหรือช็อตตายตัว: Pose → Motion Check ก่อน Lip/Scene/Camera; ตรวจโมชั่นก่อนเสียเวลาสร้างกล้อง หากแก้กล้องไม่ต้องตรวจโมชั่นเดิมใหม่ เว้นแต่เปลี่ยนโมชั่นจริง.
- การแก้เสียงเดิมในท่อนเดียวกันต้องรักษาฉาก ท่า และกล้องที่ผ่านแล้ว; ตรวจรายการ Sound/Voice/Viseme ลบคลิปเสียงเก่าที่ตรวจยืนยันได้ ตรวจว่าไม่มีคลิปค้างก่อน import เสียงเพียงครั้งเดียว ตรวจคลิป Project Sound ชื่อถูกต้องเริ่มเฟรม 0; ถ้ามีคลิปซ่อนหรือหลักฐานไม่ครบ ห้าม import ซ้ำโดยเดา. ถ้าเปลี่ยนบทหรือเวลาเสียง ให้ตรวจความสอดคล้องของแผนใหม่.
- ตรวจชื่อโปรเจกต์และตัวตน process iClone จริงก่อนใช้สถานะ live เดิม; หากเปิดผิดไฟล์หรือ restart ห้ามนำ QA/approval เดิมไปใช้กับฉากอื่น และห้ามทิ้งงานที่ยังไม่เซฟ. รักษาจุดอนุมัติและกฎ Save Project ผ่านเมนูเท่านั้น.


## 2026-11-27 — Focus: preserve verified work
หลักทำงานแบบเดินหน้า: ขั้นตอนที่ลงมือเสร็จและตรวจผ่านแล้วถือว่าจบ ให้เก็บผลงานและหลักฐานเดิม ห้ามย้อนทำซ้ำ เซฟซ้ำ เรนเดอร์ซ้ำ หรือรีเซ็ตสถานะผ่านเพื่อเริ่มใหม่โดยไม่มีเหตุผลจากหลักฐานจริง. เมื่อพบข้อผิดพลาด ให้ระบุจุดที่เสียจากผลจริง แก้เฉพาะจุดนั้นและตรวจซ้ำเฉพาะส่วนที่ได้รับผลกระทบโดยตรงตาม dependency ของ validator. รักษาส่วนอื่นที่ผ่านแล้ว ไม่รื้อทั้งงานหรือย้อนท่อนเก่า. เมื่อแก้ผ่านให้เดินหน้าจากขั้นที่ยังไม่เสร็จทันที. หากผู้ใช้สั่งเปลี่ยนงานให้ยึดคำสั่งล่าสุด ห้ามปลอมผลผ่านหรือข้ามจุดอนุมัติจริง.


## 2026-11-28 — แก้ต้องนับถอยหลัง ห้ามวน
ผู้ใช้: เวลาแก้จุดที่พัง (ท่า ปาก กล้อง เสียง ฯลฯ) ถ้ามี 5–6 จุด ต้องค่อยๆ ลดลง 5→4→3→2→1 จนเสร็จ ไม่ใช่วนอยู่จนไม่เสร็จสักที.
- ทุกขั้นที่มีหลายรายการ (นักแสดง/ช็อต) ต้องบันทึกผลรายตัวลง progress/<story>_<part>_repair_queue.json; รอบซ่อมทำเฉพาะตัวที่ยังไม่ผ่าน ตัวที่ผ่านแล้วข้าม ไม่ทำซ้ำ.
- ถ้าลองใหม่แล้ว "ที่เหลือ" ไม่ลดลง และวิธีเดิม (สเปก+สคริปต์ไม่เปลี่ยน) กับอาการเดิม ซ้ำ 2 รอบ ให้ Ai-iclone หยุดเองแม้ใช้ --force; ต้องเปลี่ยนวิธีจริงก่อนจึงลองได้อีก หรือรายงานจุดที่ติดพร้อมหลักฐาน.


## 2026-11-28 — ส่งรูปเข้าแชตต้องไม่เงียบหาย
ผู้ใช้: บางครั้งส่งรูปไม่ขึ้น หยุดเอง ไม่รู้ error อะไร.
- เปิด Preview หรือจัดคิวรูป = เปิด relay ให้อัตโนมัติ; ถ้าเปิดไม่ได้ต้องเขียนเตือนใน log ไม่ใช่แค่ "queued".
- งานส่งรูปที่ค้าง (claimed/needs_review) เกิน 10 นาที หรือยังไม่ถูกหยิบ ห้ามบล็อกรูปใหม่: รูปใหม่แทนที่และจดเหตุผลใน job.json (replaced).
- หน้าต่าง Preview ต้องแสดงสถานะส่งรูปเป็นภาษาไทยหนึ่งบรรทัด (ถึงแล้ว / รออะไร / relay ไม่ทำงาน).


## 2026-11-28 — AI เดินตามขั้น Preview เท่านั้น
ผู้ใช้: อยากให้ AI ดูเป็นสคริปต์เป็นขั้นตอนตามสเต็ปในพรีวิว ไม่ใช่ดูกว้างๆ แล้วเลือกสคริปต์ทำงานเอง.
- ระหว่างทำเรื่อง AI ใช้เฉพาะคำสั่ง Ai-iclone ที่โปรแกรมพิมพ์ ห้ามเรียก scripts/ tools/ เอง ห้ามเขียนสคริปต์ใหม่ ห้ามเปิดสารบัญสคริปต์ (สารบัญใช้เฉพาะตอนผู้ใช้สั่งแก้โปรแกรม).
- FAIL แต่ละครั้ง โปรแกรมพิมพ์ "ทางซ่อม" ข้อเดียวตามตาราง REPAIR ใน ai_iclone.py (ครั้งที่ 1, 2, ...); ครบแล้วยังไม่ผ่าน = STOP รายงานผู้ใช้. ห้าม --force.


## 2026-11-28 — ส่งโมชั่นไป Blender อ่าน แล้วส่งกลับ iClone
ผู้ใช้: อยากให้ส่งโมชั่นที่เลือกจาก iClone เป็น FBX ไป Blender (ใช้ปลั๊กอิน iClone↔Blender ที่มีอยู่) อ่านใน Blender แทนการแคปจอทีละหลายภาพ (ยังแคปอยู่แต่ลดลง) แล้วส่งกลับ iClone.
- .iMotion/.rlMotion ส่งออกจาก iClone ด้วย Blender Pipeline > Data Link Send Motion หรือ Export FBX; อ่านด้วย `python scripts/motion_blender.py check <fbx>`; ดูภาพเฉพาะเฟรมที่ถูกเตือน.
- ส่งกลับด้วย Data Link Send Animation Sequence หรือ Import Motion FBX; เก็บต้นฉบับเสมอ; ต้องเปิด iClone = ถามผู้ใช้ก่อน.


## 2026-11-28 — สร้างพร็อพ/ฉากย่อมด้วย Blender และ texture ฟรี ต้องมีเอกสาร
ผู้ใช้: บทพูดถึงของที่ฉากไม่มี (เช่น ร้านเสริมสวยแต่ไม่มีกรรไกร โต๊ะ) ให้เลือกสร้างผ่าน Blender ส่งเข้า iClone ได้เลย สร้างฉากย่อมๆ ได้ ใช้ texture จากเว็บแจกฟรี; ไม่อยากสั่งทีละอย่าง อยากให้ข้อมูลนี้อยู่ในโปรเจกต์เป็นเอกสารที่จับต้องได้ว่าทำได้จริง.
- เอกสารหลัก: `docs/BLENDER.md` (บอกสถานะ ✅ ทำได้จริง / 🟡 มีเครื่องมือแต่ยังไม่ทดลองครบ / ⬜ ยังไม่มี) ต้องอัปเดตทุกครั้งที่ทดลองหรือเพิ่มความสามารถ.
- texture ใช้เฉพาะเว็บ CC0 (Poly Haven, ambientCG, ShareTextures, cgbookcase) จดแหล่งที่มาใน asset_receipt.json.


## 2026-11-28 — ห้ามสะสมขยะ เซฟท่อนละไฟล์เดียว
ผู้ใช้: อย่าให้มีขยะในเครื่องที่มองไม่เห็น ทำนิทานหลายร้อยพันเรื่อง ถ้าเก็บทุกอย่างไว้จะพอกพูนเป็นหมื่นเป็นแสน; ไฟล์เซฟ = ท่อน 1, 2, 3 ... ตามที่ออกแบบพอ ไม่ต้องสำรองเยอะ "1 จบ เซฟ 1 คือจบ".
- โปรเจกต์ iClone หนึ่งท่อน = ไฟล์ .iProject เดียว (เซฟทับไฟล์เดิมผ่านเมนู File) ห้ามสร้าง _v2/_bak/_ลงวันที่ หรือสำเนาสำรอง.
- ไฟล์ชั่วคราว (FBX ส่งออก, ภาพตรวจ, แคชวิเคราะห์, log) อยู่ในโฟลเดอร์ temp เดียวและลบทิ้งเมื่อใช้เสร็จ; แคชที่ต้องเก็บต้องจำกัดจำนวน (เก่าสุดถูกลบเอง).
- ห้ามสร้าง .bak ของเอกสาร/สคริปต์ (git เก็บประวัติให้แล้ว).


## 2026-11-28 — เลือกวิธีสร้างพร็อพ: image-to-3D หรือ Blender
ผู้ใช้: พร็อพชิ้นเล็กไว้โชว์ที่ไม่ต้องละเอียดสูง (ทีวี ตู้เย็น ตู้เสื้อผ้า ตะกร้า ฯลฯ) ใช้ image-to-3D ส่งสร้างใน Tidmunz Studio (รูปทุกอย่างดึง/สร้างผ่าน Tidmunz Studio). แต่ฉาก ผนัง โดยเฉพาะสร้างบ้านทั้งหลัง ใช้ Blender ต่อบล็อกสี่เหลี่ยม หลังคา ฯลฯ จะสวยกว่า เพราะ image-to-3D ซูมเข้าไปข้างในหรือใกล้ texture แล้วดูแปลก; แล้วตกแต่งข้างในด้วยพร็อพ image-to-3D.


## 2026-11-28 — ตรวจโมชั่นด้วยตัวละครเปล่า
ผู้ใช้: เวลาตรวจโมชั่นให้ใช้ตัวละครเบส/เปล่า ไม่มีเสื้อผ้า ทรงผม แค่เช็กโมชั่นเฉยๆ (เบา เร็วกว่า).


## 2026-11-28 — ข้อความจากปลั๊กอิน GPT ต้องตรงกับกฎ AGENTS.md
ผู้ใช้ถามว่าปลั๊กอินแนบ AGENTS.md ไปไหม หรือ AI ต้องอ่านเอง; สั่งให้แก้.
- prompt_handoff.py แนบเนื้อหา AGENTS.md ทุกโหมด และ docs/BLENDER.md ในคู่มือร่วม; ไม่ส่งดัชนีสคริปต์และ skill script-catalog ให้แชตทำงาน; ไม่สั่งให้เรียก capture_preview/queue_preview เอง.
- Skill ที่แนบไปเป็นความรู้เท่านั้น คำสั่ง scripts/ tools/ ในนั้นเป็นของคนแก้โปรแกรม.

## 2026-11-28 ผู้ใช้ไม่ต้องจำ: แค่บอก AI ให้อ่าน GitHub
- ผู้ใช้จะบอก AI แค่ว่า "อ่าน GitHub" แล้ว AI ต้องรู้เองว่าทำอะไรไปแล้ว ไม่ต้องให้ผู้ใช้โหลดหรือคลิกทีละอย่าง
- ทางเข้าคือหัว `README.md` ที่ชี้ไป `AGENTS.md`, `docs/WHAT_WORKS.md` และ `docs/rules.md`
- ทุก Release ต้องอัปเดต `docs/WHAT_WORKS.md` และ push ทั้ง `main` และ `master` (GitHub เปิด `master` เป็นหน้าแรก)
- เครื่องใหม่: โหลด `Ai-iclone.exe` แล้วสั่ง `Ai-iclone.exe setup` ครั้งเดียว ที่เหลือโปรแกรมบอกเป็นภาษาไทย
- ไฟล์ .bak ไม่เก็บ (ลบแล้ว 2026-11-28) เพราะ git เก็บประวัติให้อยู่แล้ว

## 2026-11-28 ปลั๊กอิน Chrome ต้องใช้ง่ายที่สุด ไม่ต้องกด reload เอง
- ข้อความผิดพลาดใน popup ต้องเป็นภาษาไทยที่บอกว่าต้องทำอะไร ห้ามโชว์ "TypeError: Failed to fetch" ดิบๆ และ error เก่าต้องไม่ค้างบนจอ
- popup มีกล่องสถานะบนสุด: ต่อโปรแกรมในเครื่องได้ไหม งานเรื่องอะไร ท่อนไหน แชตนี้ใช่แชตที่รับภาพไหม และภาพล่าสุดส่งถึงไหน
- relay คัดลอกไฟล์ใหม่ไปโฟลเดอร์ที่ Chrome โหลดปลั๊กอินอยู่ (หาเองจากการตั้งค่า Chrome) แล้วปลั๊กอิน reload ตัวเองเมื่อเลขเวอร์ชันใหม่กว่า ทุกครั้งที่แก้ปลั๊กอินต้องเพิ่มเลข version ใน manifest.json

## 2026-11-28 ปุ่มติดตามงานต้องหยุดได้จริง
- ผู้ใช้เจอปัญหา: ถึงขั้น Switch แล้ว AI ตอบรหัสแล้ว แต่ตัวติดตามยังส่งข้อความวนไม่หยุด
- สาเหตุที่พบ:
  1. ระบบไม่อ่านรหัสที่ GPT พิมพ์เป็น `code`
  2. โปรแกรมขึ้น STOP (ซ่อมครบรอบแล้ว หรือวนซ้ำ) แต่ตัวติดตามไม่รู้
  3. สคริปต์หยุดรอแค่ 15 วินาที ส่วนตัวติดตามตรวจทุก 30 วินาที
  4. คำสั่งบอก AI ว่าถ้าไม่มีใบตอบรับให้ไปแก้ relay ทำให้วน
- ตอนนี้ตัวติดตามหยุดเองเมื่อเจออย่างใดอย่างหนึ่ง:
  - โปรแกรมขึ้น STOP
  - ถึงจุดรอผู้ใช้
  - ท่อนเสร็จ
  - AI พิมพ์รหัส (เป็น `code` หรือตัวหนาก็ได้)
  - AI รันสคริปต์หยุด
- แชตที่ยังไม่ผูก แต่อยู่ในโปรเจกต์ ChatGPT เดียวกัน ก็ใช้กฎเดียวกัน

## 2026-11-28 ปลั๊กอิน Chrome อัปเดตเองเหมือน Ai-iclone
- ผู้ใช้ขี้เกียจสุดๆ ไม่อยากกดอัปเดตปลั๊กอินเอง
- ทุกคำสั่ง `Ai-iclone` ทำให้อัตโนมัติ:
  - เปิด relay ถ้ายังไม่เปิด
  - ถ้า relay ยังรันโค้ดเก่า (หลัง update) ให้ปิดแล้วเปิดใหม่ เว้นแต่มีภาพกำลังส่งอยู่
  - relay คัดลอกไฟล์ปลั๊กอินใหม่ไปโฟลเดอร์ที่ Chrome โหลด และปลั๊กอิน reload ตัวเอง
- ข้อยกเว้นเดียว: เครื่องที่ยังเป็นปลั๊กอิน 0.4.x ต้อง reload ใน chrome://extensions หรือเปิด Chrome ใหม่ 1 ครั้ง

## 2026-11-28 GPT ต้องรู้เองว่าดูแลปลั๊กอินยังไง
- ผู้ใช้ถามว่าทำไม GPT รู้เองแล้วทำเองไม่ได้ จึงเพิ่ม skill `chrome-plugin` ซึ่งถูกแนบไปกับ prompt ทุกครั้ง และใส่ใน AGENTS.md
- ปลั๊กอินแจ้งรุ่นที่ Chrome ใช้อยู่ให้ relay รู้ คำสั่ง `Ai-iclone` และ `Ai-iclone setup` จะบอกว่าปลั๊กอิน OK หรือต้องทำอะไร
- AI ทำตามบรรทัดนั้นเอง จะบอกผู้ใช้ก็เฉพาะเรื่องที่ต้องใช้มือคนจริงๆ (กด reload รุ่น 0.4.x ครั้งเดียว)

- ผู้ใช้งงว่าต้องกด "ผูกแชตนี้" ทุกครั้งไหม: ไม่ต้อง แชตที่เริ่มจากปุ่ม "ต่อท่อนถัดไป" หรือ Sleep ผูกเอง กดครั้งเดียวเฉพาะแชตที่เปิดเอง AI ต้องบอกผู้ใช้เองเมื่อจำเป็น (skill `chrome-plugin`)
- ผู้ใช้: ปุ่ม "ผูกแชตนี้" ไม่จำเป็น GPT รู้หน้าที่เอง -> เอาส่วนที่ 2 ออกจาก popup ทั้งหมด Ai-iclone พิมพ์ "รหัสแชต" AI คัดลอกลงคำตอบ ปลั๊กอินผูกแชตนั้นเอง ปุ่มคัดลอก Prompt ทั้งสองปุ่มผูกแชตเอง

## 2026-11-28 ผู้ใช้ทำนิทานหลายร้อยหลายพันเรื่อง ห้ามมีอะไรตายตัวต่อเรื่อง
- แต่ละเรื่องมีจำนวนท่อน ชื่อ และลำดับของตัวเอง อ่านจาก stories/<เรื่อง>.json ของเรื่องที่เปิดอยู่เสมอ ห้ามเขียนเลขท่อน จำนวนท่อน หรือชื่อเรื่องตายตัวในปุ่ม ข้อความ โค้ด หรือเอกสาร
- Sleep Mode มีแค่ 2 ปุ่ม: "เริ่มทำงาน" (ทำทุกท่อนที่ยังไม่ผ่านของเรื่องที่เปิดอยู่จนจบเรื่อง) และ "หยุด" แสดงชื่อเรื่องที่เปิดอยู่ ไม่มีปุ่มเลือกท่อน

## 2026-11-28 เครื่องอื่นลงปลั๊กอิน Chrome ไม่ได้ (__pycache__)
- Chrome ไม่ยอมโหลดโฟลเดอร์ที่มีชื่อขึ้นต้นด้วย "_" และ Python สร้าง __pycache__ ไว้ใน tools/chrome_preview_bridge
- ปลั๊กอินต้องโหลดจากโฟลเดอร์สะอาด %LOCALAPPDATA%\Ai-iclone-Chrome ที่โปรแกรมสร้างและอัปเดตเอง (setup และ relay) ห้ามบอกให้เลือกโฟลเดอร์ tools
- เครื่องใหม่ยังไม่มี relay.key: relay สร้างเอง

## 2026-11-28 สั่งตรวจงานได้อิสระ ไม่ติดเงื่อนไขเรื่อง
- ผู้ใช้: กำลังทำฉากหรือทำอย่างอื่น ต้องสั่งดูภาพได้เลย ห้ามติดเงื่อนไขเรื่อง/ท่อน (เครื่องอื่นขึ้น STOP: wrong live project)
- `Ai-iclone snap` ส่งภาพหน้าต่าง iClone ตอนนี้เข้าแชตที่ผูกไว้ ไม่ตรวจเรื่องหรือท่อน และไม่นับเป็นหลักฐาน QA ของท่อน
- รหัสแชตที่ Ai-iclone พิมพ์ทุกครั้งต้องไม่ขวางการส่งภาพของท่อน
- ผู้ใช้ (2026-11-28): snap ต้องให้ปลั๊กอิน Chrome ส่งรูปเข้า ChatGPT เอง ถ้ายังไม่ผูกแชตให้ถือรูปไว้ แล้วส่งเข้าแชตที่ GPT พิมพ์รหัสแชต ห้ามให้ต้องสั่ง snap ซ้ำ และการผูกแชตด้วยรหัสแชตไม่ต้องมีเรื่องเปิดอยู่

## 2026-11-28 แก้ช้างไทยจากตัวที่เปิดอยู่ใน iClone (ไม่สร้างใหม่)
- ใช้โมเดลช้างที่เปิดอยู่ใน iClone เป็นตัวตั้งต้น ห้ามค้นหาหรือสร้างช้างตัวใหม่ แก้ต่อจากตัวนี้โดยตรง
- รักษาโมเดล กระดูก และ Motion เดิม ยังไม่แก้ท่าเดิน ห้ามลบงานเดิม (ซ่อนได้ ไม่ลบ) เก็บ Backup เพียงชุดเดียว
- งานที่ต้องได้: ผิวมีรอยย่นจริงไม่ใช่พลาสติก, หางเป็นธรรมชาติมีพู่ปลายหาง, ผ้าเครื่องทรงมีรอยพับ น้ำหนัก ลายเส้นใย, ทองเป็น PBR มีมิติและลาย, เครื่องทรงแนบตัวช้างสวย
- ตรวจด้วยภาพจริงจาก iClone ไม่ใช่ตัวเลขอย่างเดียว ทำต่อเองจนสวยโดยไม่ต้องถามทุกขั้น
- แก้เสร็จให้เปิดช้างสวมเครื่องทรงค้างไว้ใน iClone ให้ผู้ใช้ตรวจรูปลักษณ์ก่อนกลับไปแก้ Motion
- ผู้ใช้ (2026-11-28): ท่าเดินช้าง "เท้ายกสูงเกินไป" ช้างจริงเดินขาตรงเหมือนเสา ยกเท้าไม่สูง (ราว 15-20 ซม.) ไม่สะบัดเท้าไปด้านหลังแบบม้า และขาที่ยืนต้องแตะพื้นทุกเฟรม เก็บท่าเดินเดิมไว้ ไม่ทับไฟล์เดิม

## 2026-11-28 ทุกข้อความที่ผู้ใช้เห็นต้องเป็นภาษาไทย
- รวมถึงกล่องสรุปท้ายงาน คำถาม ปุ่มตอบ และรายการขั้นตอน ห้ามเป็นภาษาอังกฤษ (ผู้ใช้อ่านปุ่ม "Looks right" ไม่ออก) ใช้อังกฤษได้แค่ชื่อไฟล์และชื่อในโค้ด

## 2026-11-28 ช้างไทย รอบ 2: ท่าเดินกระตุก + เครื่องทรงยังไม่เข้าที่
- ผู้ใช้: ท่าเดินยังกระตุก ไม่สมูท ไม่เหมือนเดิน ให้ AI เลือกเองตามจริง (ไม่อวย) ระหว่างคีย์ท่าเองกับเอาท่าเดิมมาแก้ → เลือกคีย์ท่าเดินใหม่เอง
- ใช้เท็กซ์เจอร์ฟรีความละเอียดสูงจากเว็บแจกฟรี (เช่น Poly Haven / ambientCG) กับไม้ ทอง ผ้า ให้สวยกว่าเดิม
- ปลอกข้อเท้าต้องสวมแนบขาจริง, ผ้าคลุมหัวห้ามทับ/จมหู, ปกคอด้านล่างห้ามจมหัว
- ผู้ใช้: ท่าเดินสั้นเกินไป ให้เอารอบเดินมาต่อกันให้คลิปยาวขึ้น (ทำเป็นรอบเดินซ้ำต่อเนื่อง ไม่มีรอยต่อ)
- ผู้ใช้: เท็กซ์เจอร์ใน iClone ต้องดูใกล้เคียง Blender — หลังนำเข้า FBX ให้ใส่แผนที่ความหยาบ/นูน/โลหะลงช่องของ iClone เอง (ช่อง Bump = แผนที่นูน) และบอกผู้ใช้ว่าแสง/ฉากของ iClone มีผลต่อความสวย
- ผู้ใช้: ห้ามเปลี่ยนทรง/ลายผ้าทั้งผืนเพื่อแก้จุดเล็ก ถ้าผ้าติดหูให้ดึงเฉพาะจุดที่ติดออกเหมือนเครื่องมือดึงในโปรแกรมปั้น ถ้าผลไม่สวยให้คืนแบบเดิมทันที
- ผู้ใช้ (2026-11-29 งานต่อช้างทรงไทย): ใช้ภาษาไทยเท่านั้น (ยกเว้นชื่อไฟล์และโค้ด) พูดตรงๆ ห้ามอวย, ห้ามลบต้นฉบับ, เตือนบันทึก iClone ผ่าน File, ถ้า iClone ค้างให้ปิดโปรเซส `codex-computer-use*` ห้ามรีสตาร์ท iClone, ลบไฟล์ชั่วคราว `cc_*` เมื่อเสร็จ, ถามผู้ใช้ก่อนแตะแสงฉาก (HDRI/IBL)
- ผู้ใช้ (2026-11-29): เวลาช้างขยับ (ท่าเดิน) ตาข่าย/เครื่องทรงยังพังๆ เสียทรงอยู่ ให้ตรวจจุดที่พังทุกชิ้นขณะเคลื่อนไหวแล้วแก้ให้เรียบร้อย
- ผู้ใช้ (2026-11-29): ปรับปรุง Texture ตัวช้างด้วย (โดยเฉพาะลูกตา ตอนนี้แทบมองไม่เห็นลูกตา) ให้ดูดีและคมชัดขึ้น
- ผู้ใช้ (2026-11-29): ยังมีจุดเครื่องทรงทะลุตัวช้างเวลาเดิน ให้ตรวจจุดทะลุจริงทุกชิ้นตลอดรอบเดินแล้วแก้ไม่ให้ทะลุ
- ผู้ใช้ (2026-11-29): ไม่ชอบผิวช้างที่เร่งคม/ใส่ลายจนดูแข็งกระด้าง อยากแก้/วาดหรืออัปสเกล Texture ตัวช้างให้เนียนสมจริงแทน
- ผู้ใช้ (2026-11-29): ให้ AI ทำให้ทั้งหมดไม่ต้องให้ผู้ใช้ทำเองและไม่ใช้ของหนักเครื่อง, พู่ตรงชายผ้าช้างอยากให้ดูเป็นเส้นเชือกสีทองอ่อนนุ่มไม่เป็นก้อนแข็งๆ
- ผู้ใช้ (2026-11-29): ห้ามใส่ Normal Map / Bump แรงๆ บนผิวช้างที่ทำให้ผิวนูนเหมือนดินแตก (ผู้ใช้ไม่ชอบเด็ดขาด), ห้ามดัน vertex ปลอกข้อเท้า/ผ้าจนบิดเบี้ยวยึกยัก ให้คืนทรงเรียบเดิมทันที
- ผู้ใช้ (2026-11-29): ทำ Normal Map ผิวช้างแบบอ่อนๆ เป็นธรรมชาติ (เว้นงาช้าง), แก้ปลอกข้อเท้า (`04_Anklet_1-4`) ไม่ให้หลุด/จมขา และแก้ปกคอ (`03_Chest_harness`) ไม่ให้กินหน้า/คอ โดยคงทรงเรียบสวยทั้งชิ้น
- ผู้ใช้ (2026-11-29): จัดผ้าคลุมหน้าผาก (`02_Headpiece`) ให้ตรงกลางหน้าผากไม่เอียง และไม่ให้พู่จมเข้าตา, แก้ผ้าคลุมหลังไม่ให้จมหู
- ผู้ใช้ (2026-11-29): คงความทองเงาเมทัลลิก (`Metallic=1.0`) ไว้ที่ลายปักทองและขอบทองทั้งหมด ให้เป็นเชือกผ้า/แมตต์เฉพาะตัวพู่ชายผ้าเท่านั้น (`Regalia_Tassel`)
- ผู้ใช้ (2026-11-29): กาง UV ใหม่ให้ตัวช้าง (`Thai_Elephant_Bare_Mesh`) เป็นแผ่นใหญ่สะอาด ไม่เอา UV สับยิบจาก Image-to-3D และใช้ Texture ผิวช้างฟรี/วาดใหม่บน UV สะอาดให้สมจริงขึ้น
- ผู้ใช้ (2026-11-29): คืน Texture ผิวช้างและ UV กลับไปใช้อันเดิมไม่ต้องปรับแต่งเพิ่ม, ลดขนาดสร้อยคอ/ปกคอ (`03_Chest_harness`) ไม่ให้ใหญ่เกินไป, และตรวจจุดกินเนื้อใน Blender ด้วยการทำตัวช้างเป็นสีขาวแล้วเปลี่ยนสีเครื่องทรงเป็นสีสดตัดกัน
- ผู้ใช้ (2026-11-29): ตรวจและแก้ปัญหาปลอกข้อเท้าหรือโมชั่นเดินที่ดูเด้งๆ เหมือนสปริง ให้เดินหนักแน่นเป็นธรรมชาติแบบช้างจริง
- ผู้ใช้ (2026-11-29): ย้ายปลอกคอ/สายรัดอก (`03_Chest_harness`) ลงมาพาดตรงช่วงหน้าอก/ต้นขาหน้า (ห้ามอยู่ใต้ปาก) และทำโมชั่นเพิ่มหลายๆ ท่านอกจากท่าเดิน (โดยเฉพาะท่ายืนนิ่งธรรมดา)
- ผู้ใช้ (2026-11-29): ท่ายืน (Idle) ห้ามยืนนิ่งกริบแข็งทื่อ ต้องมีชีวิตชีวา ขยับหัว ขยับตัว/หายใจ กระพือหู แกว่งงวง และแกว่งหางเบาๆ อย่างเป็นธรรมชาติ
- ผู้ใช้ (2026-11-29): ขยายความยาวลูปท่ายืน (`01_Idle_Alive`) ให้นานขึ้น (60 วินาทีเต็ม) เพื่อใช้ยาวๆ ได้เลยไม่จบไว
- ผู้ใช้ (2026-11-29): ทำไฟล์ `.iProp` เพิ่มครบอีก 3 ท่า (ชูงวง/Attack, กิน/Eating, วิ่ง/Run ลูปยาว) เก็บไว้ใน `iClone_Assets\`
- ผู้ใช้ (2026-11-29): งานที่ AI ตัวอื่นแก้ไว้ในโฟลเดอร์ติดตั้ง Ai-iclone (ปลั๊กอิน 0.5.15) ให้เอาเข้าโปรเจกต์แล้วออกเวอร์ชัน ห้ามแก้ค้างไว้ในโฟลเดอร์ติดตั้งเครื่องเดียว และปลั๊กอินต้องอัปเดตโฟลเดอร์ที่ Chrome โหลดจริงทุกเครื่อง
- ผู้ใช้ (2026-11-29): ระบบติดตาม (Goal Tracker) ต้องใช้กับงานทุกแบบในแชตไหนก็ได้ ไม่ใช่แค่ iClone ข้อความติดตามห้ามมีคำเฉพาะ iClone (เซฟ/เรนเดอร์/ท่อน/สคริปต์ของโปรเจกต์) พรอมต์ 1 และ 2 ดีอยู่แล้ว ไม่ต้องแก้
- ผู้ใช้ (2026-11-29): แคปภาพจาก iClone ใช้ตรวจมุมกล้อง (เฟรม/องค์ประกอบ/แสง) เท่านั้น ส่วนการตรวจโมชั่น (ท่ากระตุก ตัวไถล หัว/มือสะบัด ท่าใหม่หรือท่าที่แก้) ให้ส่งไปตรวจที่ Blender ด้วย `scripts/motion_blender.py` (actor หรือ check) ห้ามไล่แคปรูปทีละรูปเพื่อดูท่า
