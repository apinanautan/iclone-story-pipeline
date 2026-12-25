# Ai-iClone Live Workspace

## Purpose and ownership
One read-only view of the existing Story Tools and Dino activity. It is not a new execution service, approval ledger, QA pipeline, or Chrome extension. The existing Ai-iClone window entrypoint is scripts/progress_app.py; scripts/live_workspace.py supplies the new window. The old production Preview/relay is not started by this entrypoint.

- Story authority: central_work_standard, actual part spec, existing nine-step worksheet, review record and native receipts. Recorded PASS is not current visual QA or permission to render.
- Story events: the existing progress/now_log.txt contains tagged @workspace JSON records from real registered MCP/CLI calls. Legacy log readers ignore these records.
- Dino authority: existing state.sqlite3 jobs and runtime/engine.log. Candidate source observes actual queued MCP execution; it adds safe bounded display projections to existing job payloads, not another database. No changed tool names, auth, roots or write permissions.
- Preview: only existing native receipt/board images, identified by provenance and verified by hash on selection. Window title is an observation, not exact project identity.
- Activity refresh ~1.2s, window title refresh ~10s. Read-only bounded SQL, bounded log tails, worker threads for reads and image loading. Closing this GUI never cancels jobs.

## Catalog Prompt / full operating brief

The **เริ่ม / ทำต่อ** button reads the exact existing iClone part with the registered `central_work_standard(action="resume")` CLI. It displays the next allowed step, native status, blockers and first tool arguments in Plan and copies the short scoped handoff for a ChatGPT conversation with Dino attached. This button does not send a chat message. The observed read appears in Code/MCP; GPT's subsequent native calls use the same workspace observation fields. New parts without a spec still use the full briefing first.

The existing Prompt button copies a scoped, detailed operating brief for the selected iClone or CC5 mode. It requires the receiving AI to discover authorized tools and live versions, read the current central instructions and all applicable step criteria, resume from real evidence, use the existing registered routes, execute and verify one allowed step at a time, and report real blockers. It includes the nine iClone steps and CC5-specific tool/quality references. The brief is not a replacement for live capability discovery or the canonical worksheet/Preview, nor a new gate. Existing open windows need to reload the updated Python source; existing agents need to read the new prompt.

## Mascot: observed public action and execution state

The existing floating and embedded Dino use the same Monitor snapshot and selected scope. The top line identifies confirmed running/checking, awaiting results or approval, a returned receipt (not QA), blocked, or stale data. The second line uses the public action label on the actual observed call (metadata.workspace.label), not the raw command/output or private AI reasoning; if a CC5 call has no label, the exact observed step ID is shown. Long labels are bounded in the mascot, and the original scope label remains in activity evidence. Running animation requires existing confirmed job/process evidence. Decorative speech/motion cannot hide running, waiting, failure or returned states. Browser supervisor presence is separate and does not prove a production action. The selected CC5 banner uses the same observed evidence; checklist progress alone cannot assert live execution. No new runner, queue, approval gate, or browser extraction is added.

## AI-provider-independent entrypoints

Any AI client with authorized access may use the existing Story Tools MCP or the local `mcp_server/server.py --cli` route, or the existing CC5 Studio CLI/Python for CC5 tasks. Dino is one optional transport, not a required AI provider or executor. The shared prompt must identify the actual project scope, central standard and observable entrypoint regardless of AI brand. The same workflow gates and actual receipts apply. Unobserved direct commands or unsupported external tools cannot be shown as live code/output; disclose the visibility gap, never invent events or rerun production just for display. This does not grant new permissions or imply universal telemetry support.

## Use with existing Story Tools
Read prepare_prompt for the exact story and part, inspect the real scene and follow existing workflow gates. On every authorized production start/resume publish the actual public execution plan before the first production write with central_work_standard action workspace_plan for the same story and part. The monitor automatically selects observed scoped calls even if optional plan labels are missing. Manual history selection pauses auto-follow; enable the follow checkbox to resume. This is not a new production gate or runner. Example Python call using the existing server module:
    central_work_standard(story, 7, action="workspace_plan", plan={"tasks":[{"id":"inspect","label":"Inspect current scene","tool":"central_work_standard","pass_when":"Read actual scene and worksheet; no scene edit","reason":"Verify existing work"}]})
Use the returned run_id; label subsequent supported central_work_standard/scene_command calls with workspace={"run_id": run_id, "task_id":"inspect", "reason":"Actual reason for this call"}. These are public activity labels only. Never put hidden reasoning, credentials or approvals into telemetry. The normal story/part/shot and production gates remain authoritative. Missing workspace telemetry is not a reason to replay a real edit or create a second runner.

For a nonsensitive Dino shell job in the candidate Engine, use existing shell parameters and metadata={"workspace":{"story":story,"part":7,"run_id":run_id,"task_id":"inspect","display_safe":True,"reason":"Purpose"}}. Only opt in to displaying safe code and output. Secret-marker filtering is defense in depth, not a promise that arbitrary secrets can be detected. Without opt-in, command content and output are withheld. Never expose auth context or run credentials in display-safe jobs. Direct shell logs from old jobs are deliberately not surfaced. Mouse and keyboard actions remain available under existing policy; the observer captures safe action metadata, not typed private text.

Prefer native APIs and typed commands, then batch independent supported operations when appropriate. Batch execution must respect each existing gate, order and failure result. Do not use this monitor as a reason to create generic execute-code endpoints, unbounded retries, mouse-only automation, or new scripts for each shot.

## Running the candidate
Use the existing Python environment with Tk/Pillow:
    python scripts/progress_app.py --story "เมื่อกรรมตามทัน" --part 7
Select a history row to see real captured parameters, code when authorized, and output. Tabs show plan, code, MCP, preview and evidence. The GUI is currently read-only. No Run/Save/Render or stop controls are installed. Use existing native tools for actions.

## Verification and limitations (2026-12-09)
- Story targeted regression: 35 passed, no failures. Updated stale test to assert that retired Preview execution and approval stay blocked, rather than restore old behavior. Central worksheet regression included.
- Dino candidate regression: 263 run, 246 passed, 17 skipped, 5 live UIA tests deliberately excluded; no failures or errors. Job 11f019572e454ec497ba87f3ee605158. Initial invocation had import errors because repository root was omitted from sys.path; corrected invocation passed. Six dedicated observer tests included.
- Real in-process MCP + actual Python child + actual Tk GUI integration, isolated temporary Dino data: job 40ad90e8c9d5461bb8326a29534451af, child c9e2e5145961494bba14413a6f365556. Observed real running stdout and code, nine worksheet rows, 17 discovered Dino tools, verified native T7_C01 image (760x428); closed GUI while child was running and child finished exit 0.
- Actual part 7 read-only smoke: job ec6a9fda9047449ebb3784fac646bbe3. 9 worksheet steps, 64 activity rows, 18 images, 8 native receipts, 17 Story tools; no read errors, workflow hashes unchanged. Cached snapshot 17.1-19.2ms on this machine (not a workflow completion speedup).
- Same 17 Dino tool names. Loop warnings are advisory for observed repeat failures, not a guarantee of detecting every agent loop. Source catalogue does not prove that a particular remote client loaded it.
- Candidate Dino source has not been installed/restarted or released. Existing active Engine v1.1.76 cannot retroactively provide full live code/output; old data shows safe metadata only. External MCPs and direct scripts that bypass observed entrypoints are not fully visible. No production scene write test, full end-to-end production speed comparison, packaging or release yet. Package script archives committed HEAD, so do not label that archive as the uncommitted candidate.
- Keep the active iClone project and other AI jobs intact. Verify owner-approved safe deployment after save/idle; do not replace active Engine or reload plugins mid-production.


## Developer Health

Derived read-only diagnostic findings from existing Story event log and Dino job records. Distinguishes failed commands, dependency blockers, missing finish observations, long-running jobs, repeated failures and missing published plans. Original job/call IDs retained as evidence, no raw private terminal text copied. No new runner or QA ledger. GUI refreshes while open; existing entrypoint logs persist independently. Run python scripts/progress_app.py --health --hours 1 for bounded headless JSON, optionally exact --story and --part. Source cap 4 MiB/2400 events per log, 100 recent jobs, 2500 merged rows; not exhaustive. Inspect actual receipts before proposing a fix and regression test. Do not auto-retry, install, restart, or modify production. Old Engine and bypass routes remain limited.

2026-12-10: CC5 Undo popup recovery is owned by the existing CC5 Python Bridge callers, not this read-only Live Workspace. `CC5 Characters/tools/cc5_wait.py` calls the existing exact-message UIA guard in the original wait loop (`tools/cc5.py`, garment `cc5call.py`, UV MCP `server.py`). It writes `CC5_POPUP [job_id]` to actual stderr when an acknowledgement or guard failure is observed. Existing terminal observation can display it where the runner supplies stderr; the old Engine may only expose final output. Popup acknowledgement is not completion; retain the original receipt, no retry or forced CC5 shutdown. Standalone guard task disabled; offline regression 4/4, live modal not yet verified.


## Ordered Batch Execution

Prefer central_work_standard(action="execute_batch", batch={...}) when the next independent reads or ordered, already-authorized operations can be specified together. Existing tool; no additional MCP service. Supply exact story and part, batch.steps (1..12) and optional expected_scene (exact live iClone title for scene_command items). Default batch.dry_run=true validates the entire plan structure and existing part/shot identity without executing native actions; set batch.dry_run=false explicitly to run. Each item has id (optional unique label), action, step, shot, detail as applicable. scene_command items use ops, edits, dry_run, timeout_ms; actual edits require explicit item dry_run=false and exact shot. Use existing supported native commands, not arbitrary Python or an invented edit type. Motion and camera remain separate scoped items, never mixed in one native edit. Interactive AccuPOSE preparation, project opening/reloading, arbitrary commands, nested batches, and render_approved are outside this batch. Whole-part preparation respects earlier recorded worksheet passes; a scoped native edit still uses the existing central gate and automatically performs repair_check before proceeding. A failing or unverified result stops the plan, preserves prior effects, and marks remaining items not_run. No retry or rollback is implied. Applied_pending_review is not a QA pass; a batch is sequential, not atomic or a cross-client lock. Explicit save_progress is allowed only as the last item and retains existing progress-save semantics, not render approval. Never blindly resubmit a partially applied batch. For the actual current source schema use skill_info or the existing local server.py --cli central_work_standard route if a connected client has an older schema. Child calls and the submitted batch plan use existing Workspace observation events with run_id/task_id. Do not create extra per-step MCP round trips solely for display.

Read-only example: batch={"steps":[{"id":"board","action":"inspect","step":1},{"id":"cast","action":"inspect","step":2},{"id":"camera","action":"inspect","step":7}],"dry_run":false}. This reads the existing part/worksheet, not live playback or final QA. Check each result and stop/resolve the reported blocker before a new batch.


## Colab L4 only — Video to Motion

Use the installed Colab CLI through the Colab L4 tab, with no external provider, no fallback GPU, and no unattended allocation. Connect L4 and the CLI status/verify routes are read-only for cloud allocation (verify only exact idle session using the actual device check). Owner uses the native Keyring prompt if locked; never retrieve credentials or replace the keyring. Do not restart a running production process.

2026-12-11 owner direction: “เช่า L4 อัตโนมัติ” is hardware-only, requires a single explicit GUI confirmation, and checks for a verified existing idle L4 before a new lease. Fresh empty inventory, positive balance, zero usage and zero assignments are required before each request; the GPU argument is always L4. If that request succeeded but produced a different named GPU, only the exact transaction-owned device can be returned, and only while verified idle. After verified return with no ongoing usage the same confirmation allows one L4 replacement, never an endless loop. If the replacement produces another verified idle wrong device, return it and stop. A timeout auto-checks inventory up to three times, never resubmits or stops ambiguous devices, and retains the pending lock if unresolved. No model loading, generation, auto-return of a valid L4, or cloud keepalive in this flow; closing the window does not return the device.

The source packet is one reviewed input, not another queue: story, part, shot, checked_at (Unix seconds, max 10 minutes old), queue_idle=true, files={guide,queue,image,prompt,workflow}, each {path,sha256}. The real current guide and queue must have their existing Thai filename prefixes and reside in the Story repo or existing Colab Drive folder. Review their actual content, exact job, input pixels, original prompt, current central workflow and queue before supplying the packet. Hash checks prove unchanged bytes, not semantic approval. No fabricated packets.

If no suitable motion is found, prepare the exact shot's full-body video using the verified L4 and existing Colab workflow; verify output video metadata and use the existing approved motion conversion/retarget route. The two current source documents are unavailable in the current project/Drive search; model/queue validation and real video/motion execution remain blocked. Do not bypass the existing central MiniMax/ComfyUI UI flow or change paused jobs. Preserve original files, logs and the central worksheet.


## Standard selector
The top Standard dropdown switches the existing left pane between the iClone worksheet and a read-only CC5 checklist. CC5 has independent story and actor selectors. It reads the canonical CC5 manifest, preparation evidence, actor revision, linked garment records and matching QA; a missing or untracked receipt is not a pass. The canonical policy remains CC5 Characters/docs/production/THAI_CHARACTER_MASTER.md. It creates no new queue, ledger, or notebook tab. Reopen Live Workspace to load updated window code; do not restart iClone or CC5.

For Dot through the existing Dino Tunnel, use the installed Python executable's absolute path with `-B scripts/live_workspace.py --cc5-status STORY_ID --cc5-actor ACTOR_ID` from this project. For local Codex use the same command with the local Python interpreter. Omit the actor to read project-level rows and list the cast. The command reads the same records as the CC5 table and does not run CC5, change the scene, or write checklist state.

## CC5 garment geometry review — one sheet per snapshot

Owner decision 2026-12-10: stop Forma for all garment generation and QA. Keep AC9/Blender as the production owner; combine actual existing Blender/CC5 captures into one review sheet per changed mesh/pose, reusing unchanged evidence. The existing Blender render_views.py can batch supported views from existing OBJ files when needed; do not export/import again just to review. Keep required seam, collision, UV, material, skin weight, motion and approval checks. Use existing scoped preview_images.json and real hash evidence. Forma remains available only for other suitable asset/prop/scene work. Do not delete the former helper or evidence.

## Tools Catalog and garment UV view

Read-only Tools tab and scripts/workspace_tool_catalog.py search/show. Current source links, source-only discovery, and historical execution receipts where available. Copy templates with actual arguments and use the existing authorized runner. No new runner, production state, or approval. The generic CC5 view displays existing fabric, uv_map, bump states. Verified island labels and split material Base Color remain the existing garment flow responsibility. Do not replace current requirements with old examples.

## Garment detail tools
The Tools category for garment details links the existing top/fabric/bump owners: actual sewing pairs, button detection and native button mesh, surface/fabric bake, local height/normal, material readback. Preserve the latest garment and all existing gates. Model visible physical layers when the real design has them; use normal/height for fine surface detail. No invented pocket/button, whole-garment inflation, or automatic run from the catalog.

## BDA (Blender Design Anchor)
Existing Tools Catalog exposes bda-anchor with installed upstream CLI; build_catalog_prompt includes its route in both CC5 and iClone. See docs/BLENDER.md for selectors, preflight, safe delivery and evidence. No auto-run on prompt copy, new runner, or garment workflow changes.

### Colab L4: ความคืบหน้าวิดีโอ
แท็บ Colab L4 อ่านชื่อจาก SaveVideo ของงานที่กำลังรันผ่าน Colab CLI บนเซสชัน L4 เดิม แสดงเปอร์เซ็นต์จากตัวนับจริงใน log ของ ComfyUI สำหรับ Sampling หรือ RelayVSR Decode (value/max ของขั้นที่ระบุ ไม่ใช่เปอร์เซ็นต์ทั้งไฟล์) ถ้าไม่พบหลักฐานตัวนับที่ผูกกับงานปัจจุบัน จะแสดงเฉพาะชื่อและขั้นตอน ไม่เดาเปอร์เซ็นต์ ไม่ส่งงานใหม่และไม่จัดสรร GPU อัตโนมัติ อ่านสถานะเป็นจังหวะเฉพาะตอนเปิดแท็บ Colab L4 เท่านั้น.

- เวลาทั้งคลิปใช้ execution_start ของ prompt เดียวกันเท่านั้น ไม่ใช้ create_time ของคิวหรือเวลาที่เปิดจอ ถ้า API ยังไม่เผยเวลาเริ่มระหว่างรัน ให้แสดงเวลาจริงที่ตัวเรนเดอร์รายงานสำหรับขั้นนั้น พร้อมระบุว่าไม่ใช่เวลาทั้งคลิป หลังงานเสร็จให้อ่าน execution_start / execution_success จากประวัติเดียวกัน
- ยอดคงเหลือและ CU/ชม. อ่านจาก Colab CLI usage เท่านั้น ใช้เวลาที่ Workstation ตรวจยืนยัน L4 เป็นจุดนัดอ่านทุกชั่วโมงขณะอยู่ที่แท็บเดิม ซึ่งไม่ใช่รอบตัดบิลของ Google แสดงเวลาที่อ่านยอดจริง, ใช้ใบรับผลเดิมและล็อกในเครื่องกันหน้าต่างอ่านซ้ำ ถ้า Keyring ปฏิเสธให้พักและคงยอดพร้อมเวลาเดิม ไม่มีการจัดสรร คืน หรือสลับ GPU จากตัวตามเครดิต
- รายการเครื่องมือใน Colab L4 แสดงทุกงานในพื้นที่เดียวกัน: เจนวิดีโอ → ถอดโมชั่น → iClone ไม่มีตัวเลือกโหมดมาปิดกั้นเครื่องมือ แสดงผัง ไฟล์ Drive และหลักฐาน runtime แยกกัน การแสดงรายการไม่รันงาน ไม่ติดตั้งโมเดล ไม่ขอสิทธิ์ Drive และไม่ขอเช่าเครื่อง การเช่าหรือคืนต้องผ่านปุ่ม/การยืนยันเดิม

## Prompt ฉบับเต็ม — iClone
The existing Prompt button now submits a single read-only build to the existing Workspace worker pool. It calls the exact source owner mcp_server/central_work_standard.py build_part (the same builder used by prepare_prompt), then includes the current scoped Catalog Prompt with actual tool routes and the complete untruncated brief. The selected UI row/observed shot is context, never permission to edit or render. It checks the selected story/part and worksheet file fingerprints before and after the build; a stale selection or failed build never clears the clipboard. Missing WAV/transcript stays an explicit source blocker, not an excuse to invent timing. CC5 still uses its existing full standards and selected scope via the same asynchronous button; live actor/round evidence expansion belongs to the later unified CC5 prompt phase. Copying does not execute a command, send a chat, or approve anything. No additional runner or queue.
- หน้า Colab L4 ตรึงการ์ดงานวิดีโอไว้ในหน้าหลักเหนือปุ่ม/แผงเสริม เปิดแคตตาล็อกทั้งหมดจากปุ่ม Tools โดยไม่เปลี่ยนโหมดและไม่บังการ์ดงาน โปรแกรมเก็บหลักฐานผลอ่าน renderer ล่าสุดในเครื่อง เมื่ออ่านสดไม่ได้จะแสดงสถานะเดิมพร้อมเวลาที่เห็นล่าสุดและป้ายว่าไม่ใช่ค่าปัจจุบัน ไม่แสดงแถบเปอร์เซ็นต์แบบสดจากข้อมูลเก่า เมื่อคิวว่างจะแสดงคลิปที่เสร็จล่าสุดและเวลาจริงถ้ามีหลักฐาน.

## Tool-route verification (Studio Hub)
Catalog distinguishes source presence, empty/missing files, existing runtime templates, legacy compatibility, and historical execution receipts. Story MCP entries use the actual source registry signature, description, and route. The CLI template uses the existing RGBMoCap Python executable and JSON input file; only the documented read-only discovery commands use empty/default arguments. No write is authorized by a catalog entry. The AC9 row identifies its dedicated Blender 5.2.5 profile, and BDA stays on Blender 5.3. Face UV uses the existing scalp-aware CC5 Studio profile and dry-run. Forma uses its actual binary path and is not used for garments. Empty push_layers.py remains a non-runnable reference. Full Prompt includes scoped routes from the same catalog; source presence is not current session readiness or QA.

## Starting iClone without a selected story or part
The full Prompt button also works with an empty iClone selection: copy the canonical intake brief (all applicable standards, current routes, no fictitious task). The receiving AI asks only which story/script/segment and requested duration or source time range when missing, then uses the existing configured DRIVE in paths.local.json and existing stories/*.json to find the matching actual files read-only. It should not require manual paths or a part number when the source identifies one uniquely. Confirm exact source/range and WAV/transcript before planning; report ambiguity/unavailable inputs without inventing or overwriting. A copy is not production authorization. Exact selected work continues through prepare_prompt/build_part, with the same source discovery policy. CC5 scope requirements unchanged.
- Connect L4 แบบที่ผู้ใช้กดเองเท่านั้น: ถ้า CLI แจ้งว่า Keyring ล็อกขณะที่คำขอเดิมยังเปิดอยู่ โปรแกรมเรียกตัวช่วย native ที่ตรวจฟอร์ม Colab Reset และใช้ PIN ที่บันทึกแบบ DPAPI ได้หนึ่งครั้งต่อการกด ไม่อ่าน PIN เข้า Workstation ไม่ส่งค่าไปที่ log ไม่เริ่มเซสชันหรือเปิดคำขอซ้ำ ตัวตรวจเปอร์เซ็นต์/เครดิตเบื้องหลังไม่เรียกตัวช่วยนี้. สถานะ NVIDIA L4 แยกจาก Google Drive; การตรวจ Drive เป็นแบบอ่านอย่างเดียวและยืนยันจาก mount จริง ไม่ถือว่าปลด Keyring แล้วเท่ากับอนุญาต Drive.

## Portable prompt and explicit selection
Both workflows start with no selected story or actor. Registered stories are available only for explicit selection; the old pinned story and first cast member are not automatically chosen. No production files or history are deleted. Generic prompts ask only missing input; selected-work prompts contain the chosen work only. Copied reusable prompts and tool plans/details use local path aliases from paths.local.json and runtime discovery; resolve aliases on the receiving computer before running. Never use an old story, fixed drive letter or example path as a default. Actual locally copied runnable commands and real historical receipts retain exact evidence, not portability aliases; they are not generic prompts or permission to execute. No unselected iClone history fallback to old scoped jobs.

## One prompt, live story/part selection, and archive
Use only the existing Prompt ฉบับเต็ม button for production instructions. The มาตรฐานกลาง tab is a read-only viewer of the same source documents; there is no duplicate standards button or required second copy. Story and part selectors refresh when opened, including parts declared in the story plan without a part spec yet. Select any planned integer part, then copy the same full prompt. Neighboring parts are continuity context, not instructions to produce them. A transient selected checklist row or live shot does not invalidate a whole-part prompt. Selecting a story without a part includes its actual declared part choices.
ลบเรื่องเก่า archives only the selected workflow's registered story metadata and exact matching iClone part specs, after explicit confirmation and checking known active scoped jobs. The archive is outside the Git checkout in its sibling Studio Hub Archive directory. It preserves original bytes and hashes for recovery. Original scene, character, audio, video, review, and deliverable files are never removed. The story disappears from active selectors; an empty selection is not a deletion.

## Producer-facing single work view
The redundant Central Standard and Latest Prompt document tabs are removed. Their underlying canonical standards and complete portable prompt builder are unchanged. The one full Prompt button copies directly and does not change tabs. The nine-step table is still the authoritative outline/status view; selecting a row shows its details in Evidence. The existing Plan tab starts with selected part, current recorded gate, measured audio duration and actual blockers from the same worksheet, followed by real AI plan/activity and shots. No new approval, execution or progress state. The local launcher accepts an optional exact story and part only for an explicit launch, never a saved default.


## FormFrame and observed tool usage (2026-12-11)

FormFrame is the existing local Documents/GitHub/FormFrame/bin/formframe.exe, not a new MCP server. Tools > FormFrame exposes schema discovery and named operations. For authorized numerical QA of actual disposable GLB/glTF/track inputs, use Dino shell directly with the exact executable, arguments such as [inspect, --standalone, --threads, 2, --renderer, cpu, --json, <reviewed-job.json>]. Read tool describe/template for the chosen op first. No daemon/GPU auto-start, native scene export or production mutation from the catalog. Inspect real result, not exit code alone; use mesh-qa/framing-qa/contact-detect/sample/score only when their inputs match the task. Fixture tests are not production QA.

The existing History/Live Code shows the logical tool and operation when identified from a canonical executable/module/script path in Dino's existing job DB. Tools shows work/read calls versus all observed calls in the selected story/part or CC5 actor; each row also shows the unscoped/global recent evidence separately. Developer Health summarizes calls, failures, blockers, dry runs, discovery and unclassified wrappers. No new ledger, permission or runner. Never count an installed file, plan, status/discovery, or a guessed command as a verified production action. A matching Task ID alone is insufficient if a different tool executed. Use existing metadata.workspace with real scope/run_id/task_id and reason; display_safe is opt-in only for non-sensitive content. Do not replay commands for statistics. AI can call scripts/workspace_tool_catalog.py usage [--story STORY --part N | --cc5-story ID --actor ID] [--hours 0.1..24]; default is the same bounded recent UI sample, optional hours scans up to 1000 jobs and bounded existing log tails. The report separates registered executable routes/inventory from source-only references, observed operations, and not-observed routes; missing in a retained sample is not never used. Failed calls, missing results and unknown wrappers remain explicit, command completion is not QA. Existing source/event retention and client visibility still limit coverage; no fabricated attribution to a production part.


## Dino Dot Goal controller (owner direction 2026-12-11)

Dino Dot is the chosen worker; do not use Codex/Luna for this workflow.
The Codex experiment was disabled and preserved outside the source tree.
No model call occurred. Goal control has no provider calls or browser injection.
Studio Hub's Dino Goal button sets/pauses/resumes/cancels one explicit whole-part
goal; Copy Resume is a separate clipboard action. The existing nine-step central
worksheet remains the only production/QA authority. The active-goal.json in
local appdata/MyComp Bot/studio-hub-goals/<root identity>/ stores execution
ownership and rounds, not another production checklist or queue.

From the repository root, using existing verified Story Tools Python:
- python -m mcp_server.openplugin.producer_runtime status
- After actual owner assignment, Dino Dot uses python -m
  mcp_server.openplugin.producer_runtime claim --run-id <actual run_id>.
  Only claim_granted=true permits a new round. Follow next, canonical resume,
  exact shot IDs, existing specialized tools and scoped repair_check/review.
  Publish actual workspace_plan and link run_id/task_id/shot in existing activity.
- After ALL operations settle, use python -m mcp_server.openplugin.producer_runtime
  settle --run-id <run> --lease-id <lease> --outcome returned --settled.
  The controller independently reads the existing canonical worksheet.
  For a whole-part assignment, use Copy Resume once after setting the Goal.
  The assigned Dot runs the returned claim arguments once. Keep one lease across
  all cameras in the current gate. Each write remains scoped to one card.
  Inspect the real result, then follow whole_part_continuation.next_call after
  a verified repair. At review_gate_evidence reconcile every card in the existing
  review before refreshing producer_next. Never treat the cursor as a QA pass.
  Do not extend a shot-only request. After a settled gate the returned after_gate
  arguments add --claim-next --compact to settle. This reacquires only if ready.
  Continue directly with the new lease only when claim_granted is true. On a lost
  response inspect status and actual receipts instead of replaying the command.
  For execute_batch supply workspace.run_id from the Goal and a unique
  workspace.task_id under lease.task_prefix for each batch, e.g. r03-C02.
  Child tasks retain that run ID and use prefixed item IDs. No Goal or workspace
  tag confers authority to edit. Use --compact to omit repeated round history.
  Review previous_tool_gaps against the actual plan. Missing telemetry is not
  proof of missing work. The existing stop rules and explicit bounds still apply.
  Continue claim/settle while ready without a new user message. A round covers
  meaningful work toward the current gate, not just one read/tool call.
  Use blocked or approval_required for a real dependency; use uncertain without
  --settled when a write may have applied. Never replay an unresolved write.
- Pause stops new claims, not existing native actions. An unresolved lease does
  not expire automatically. Default 12 rounds, bounded at 40; two rounds without
  newly recorded PASS units stop the loop. Changing a revision or losing evidence
  alone does not count as progress. This is recorded evidence, not fresh live QA.
- If a lease is unresolved, first reconcile actual native actions/readback.
  Only after explicit owner confirmation: python -m
  mcp_server.openplugin.producer_runtime reconcile --run-id <run>
  --lease-id <lease> --owner-confirmed --reason "<actual verified readback>".
  It pauses, never directly redispatches; explicit resume is required.
- No approval or actual scene mutation is granted by the controller; render still
  requires the existing owner approval and actual verified canonical MP4.
  The lease is cooperative, not protection against other clients bypassing it.
  The owner must ensure no other writer is working on the same scene.
- A local file/button cannot wake a Dot. This ChatGPT session has no verified
  supported direct dispatch to Dino. Assign once in Dino's own conversation.
  Dino may manage its own supported follow-up through Activity/scheduled task
  controls subject to permissions/limits. Never automate the ChatGPT web composer,
  use hidden endpoints or assume an unrelated scheduled task is Dino.
  No existing schedules were modified.
- Isolated tests exercise continuation, persistence, duplicate claim, uncertain
  write, explicit reconciliation, pause, budget, regression and approval
  boundaries. These do not prove real Dot production execution or current
  native QA. Read-only real part status and actual isolated GUI checks are separate.


## Dino Live evidence-driven activity mascot (2026-12-11)
Studio Hub header includes a small original animated robot. No downloaded
animation, new provider, or simulated AI state. It derives status from the
existing Monitor snapshot of actual local job DB and supported tool events.
A recent real Job DB row reporting running animates the robot; discovery/read
or dry-run calls are CHECKING, a start without a running job/approval is
WAITING, a claim without live calls is not WORKING, failed result is BLOCKED,
and a received result is not QA PASS. Unscoped/other-scope jobs are explicitly
labelled; matching story/part or CC5 actor prioritized. A long-running report
without observed output for five minutes is WAITING rather than confirmed
activity; this is conservative and can hide legitimate long jobs. Missing
snapshot/error or >8-second snapshot age stops the animation. Historical
recorded checklist progress is separate from activity.
Local computer logs do not establish the identity of a cloud Dot, its thinking,
scheduled wake-up or causal link to automation; do not label them as such.
A Goal file alone cannot wake Dot. Only report scheduler status from its real
supported run evidence. The header uses the same existing polling/monitor;
animation itself sends no commands.
Optional standalone read-only preview: run existing Python with
-m scripts.live_workspace --agent-preview --story <actual story> --part <n>
from the repository root. It reads the same sources, is movable/closable,
not topmost by default to avoid disrupting native automation, and has an
explicit pin toggle. No new worker, production lock, or scheduler. Do not
restart active Studio Hub/iClone just to display the preview.


## Dino Goal round evidence and scheduler observation (2026-12-12)
Goal now retains bounded round history and a small canonical next-work snapshot.
Claim generates an exact task prefix r01/r02/etc. Real work/QA commands should
carry the existing workspace story, part, run_id, task_id (prefix or prefix-
suffix) and shot where applicable. Goal control is not production work and
must not be counted as it. At settlement the controller reads existing local
log/Job DB sources for this exact round; a linked unresolved operation keeps
its lease. Historical uncertain outcomes require explicit owner reconciliation;
an active unresolved operation still blocks reconciliation. Round receipts show
new recorded units separately from returned work/check calls, unknown wrappers,
and plan-tool comparisons. Missing attribution does not erase valid canonical
records, and never establishes a verified worker or QA. No parallel queue.

Monitor reads the existing isolated actual-dot acceptance status, using only
the prepared script with matching preparation-receipt source hash, bounded
subprocess timeout and 10s cache. COMPLETED applies only to both independently
verified trial receipts at the test boundary, not final production delivery.
RESUMED is a subsequent leased round with an exact linked running Job, not
cloud actor identity or scheduler causation. Other/unscoped activity is LOCAL
WORKING/CHECKING. Goal status alone does not animate.

schedule-observation.json is a read-only imported Scheduled observation in
the existing producer state directory (not a scheduler or trigger). Bind to
the exact run_id and explicit studio-hub-goal:<run_id> marker in the actual
supported task metadata. Store only sanitized status/time and hashed task
reference, not raw prompts or conversation IDs. SCHEDULED requires a fresh,
compatible linked active task with a future time, and is labelled as a snapshot.
The observation expires after 900s and is not automatically refreshed by Hub.
The local import is not cloud authentication; ownership/causal wake remain
unverified without actual official Activity and matching tool results. Do not
create substitute automations or use hidden endpoints. Existing unrelated
schedules are untouched. Trial's SCHEDULE_ACCEPTANCE.txt is a one-assignment
alternative to its original immediate two-round instructions, requiring Dino
to use only its own supported one-time task action if available. No additional
Goal, production mutation, render or model runner.

### Angelo: ตรวจท่าทางและกล้องจากคำสั่งตรง
- `angelo_anatomy_check.audit` และ `angelo_camera_check.audit` ส่งเหตุการณ์เริ่มและผลจริงเข้า Activity เดิมของ Studio Hub แม้เรียกโดยตรงจาก Python/Angelo โดยไม่ต้องกดปุ่มหรือเปิดหน้าต่าง
- ตรวจกล้องด้วย `angelo-camera-check` ใน Tools Catalog หรือเรียก `scripts/angelo_camera_check.py` ผ่าน Angelo CLI; เลือกฉากจริง, `--actor`, `--camera-count`, `--max-lens` ตามขอบเขตงาน. เช็กภาพจริงแยกจากการตรวจโครงและจุดหัวในเฟรม
- รายงานว่าเสร็จเมื่อได้ผลตรวจจากเครื่องมือเท่านั้น. ถ้าตรวจพบปัญหา แสดงผลไม่ผ่าน ไม่เขียนสถานะสำเร็จล่วงหน้า. ใช้คุณสมบัติฉาก `Studio Hub camera QA` ระบุการตรวจเดิมก่อนพรีวิว/เรนเดอร์

## ลง Studio Hub ใน Windows เครื่องใหม่ (v1.8.14)

1. โหลด Windows ZIP ครบชุดจาก [GitHub Releases](https://github.com/apinanautan/iclone-story-pipeline/releases) แล้วแตกในโฟลเดอร์ใหม่ อย่าลบโปรเจกต์หรือค่าตั้งเดิมเพื่อทดลองติดตั้ง
2. ติดตั้ง [Python 3 สำหรับ Windows](https://www.python.org/downloads/windows/) พร้อม Tcl/Tk จากนั้นเปิดเทอร์มินัลในโฟลเดอร์ที่แตก แล้วรัน `py -3 -m pip install -r requirements-studio-hub.txt`
3. เปิด `Ai-iclone.exe window` แล้วไปที่ **Tools** เลือกเครื่องมือเพื่อดู **ติดตั้ง / ใช้บนเครื่องใหม่**: ต้นทาง โปรแกรมที่ต้องมี วิธีตั้งค่า ตำแหน่งที่ตรวจ และคำสั่งของเครื่องที่เปิดอยู่ (ถ้าพบคำสั่งที่รับรองแล้ว) ใช้ **คู่มือติดตั้ง** เพื่อเปิดคู่มือของโปรแกรมเสริม หรือ **เปิดต้นทาง** เพื่อดูซอร์ส หรือจากเทอร์มินัลใช้ `Ai-iclone.exe tools show ac9` / `Ai-iclone.exe tools search motion`
4. ลงเฉพาะตัวที่ต้องใช้ตามคู่มือของเจ้าของโปรแกรม แล้วกดรีเฟรชรายการ Studio Hub ไม่ดาวน์โหลดโมเดล ไม่รันตัวติดตั้งจากรายการ และไม่เปลี่ยนบัญชีให้อัตโนมัติ

ทะเบียนพื้นฐาน 211 รายการอยู่ใน `data/studio_tool_routes.json` และอ่านได้แม้ยังไม่ลงโปรแกรมเสริม; รายการที่ตรวจพบเพิ่มเติมจากเครื่องจะแสดงตามเดิม โปรแกรมเชิงพาณิชย์ ส่วนเสริม โมเดล บัญชี และไฟล์งานไม่รวมใน ZIP การขึ้นว่า **พบไฟล์** ไม่เท่ากับเชื่อมต่อหรือทดสอบงานจริงผ่าน

- **CC5 Character Kit:** ใช้ [repo ของชุดเครื่องมือ](https://github.com/apinanautan/cc5-character-kit) แยกจาก CC5 ของ Reallusion วางไว้ที่ Documents/CC5 Characters หรือกำหนด `STUDIO_HUB_CC5_ROOT` เป็นโฟลเดอร์จริง ซึ่งโปรแกรมจะตรวจหาไฟล์และ runtime ตามชนิดเครื่องมือ ลิงก์รายไฟล์ยึด commit ที่เช็กแล้ว รายการที่ไม่พบใน repo รุ่นนั้นแสดงว่า **ต้องใช้แพ็กต้นฉบับ** ไม่ชี้ไปลิงก์ดาวน์โหลดที่ใช้ไม่ได้
- **Angelo / AC9:** โหลด [Angelo](https://angelo.studio/download) กับ [ส่วนเสริม AC9](https://openfashion-labs.github.io/ac9_cloth_sim/) แยกกัน ถ้าติดตั้ง Angelo นอกตำแหน่งปกติ ตั้ง `ANGELO_EXE` เป็นไฟล์โปรแกรมจริง
- **FormFrame:** ลงจาก [FormFrame](https://github.com/sungkue/FormFrame) ที่ Documents/GitHub/FormFrame หรือกำหนด `STUDIO_HUB_FORMFRAME_ROOT` ให้ชี้โฟลเดอร์ที่มี `bin/formframe.exe`
- **RGB MoCap:** ติดตั้ง [ToyXYZ RGB MoCap](https://github.com/toyxyz/toyxyz_RGBMocap) และชุดโมเดลตามคู่มือ; ตัวเชื่อม Windows เดิมตรวจที่ C:/RGBMoCap โมเดลที่เก็บสำหรับ Colab ไม่ใช่ runtime ของ Windows
- **iClone / CC5, Dino, Tidmunz, Mixamo และบริการเสริม:** ลงและตั้งสิทธิ์ของเครื่องนั้นแยกกันตามหน้ารายละเอียด ไม่ต้องคัดลอกบัญชีหรือคีย์จากเครื่องต้นฉบับ เครื่องมือบางส่วนต้องใช้ปลั๊กอิน/สิทธิ์เฉพาะจึงจะเปิดงานจริงได้

ข้อจำกัดที่ตรวจแล้ว: ในทะเบียน CC5 Kit พบซอร์สในรุ่น GitHub ที่อ้างอิง 111 จาก 150 รายการ; อีก 39 รายการยังไม่มีไฟล์ชื่อและพาธเดียวกันในรุ่นนั้น รายการเหล่านี้อาจใช้ไฟล์ร่วมกัน และไม่ควรถือว่าติดตั้งครบจนกว่าจะได้แพ็กต้นฉบับและทดสอบงานจริง

### ตัวอย่าง: เริ่ม AC9

ใช้ [คู่มือติดตั้ง AC9](https://openfashion-labs.github.io/ac9_cloth_sim/install/) ลงส่วนเสริมใน Angelo แล้วไป Preferences → Add-ons → AC9 Cloth Sim → Install Runtime. ต้องมี Ai-CC5 Preview จาก CC5 Character Kit ด้วยสำหรับ workflow เสื้อผ้าของ Hub. จากโฟลเดอร์ Studio Hub รัน `py -3 scripts/AC9.py setup` เพื่ออ่านคู่มือโดยไม่เปิดงาน; เมื่อมี Kit แล้วใช้ `py -3 scripts/AC9.py checklist` สำหรับอ่านคิว. ลำดับงานคือ วัดตัว/T-pose → แพตเทิร์นและตะเข็บ → ฟิตใน Angelo → ตรวจทรง → UV/ผิวผ้า → ส่งกลับ CC5 ถ่ายน้ำหนักและตรวจท่า.
