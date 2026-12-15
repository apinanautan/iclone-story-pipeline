# RGB MoCap: existing local registered tool

Verified on 2026-12-08: native Story Pipeline 2.2.9 contains the two RGB buttons; its MCP server registers `rgb_mocap`; local status returned installed=true and the shared and ExMR worker `--help` checks succeeded. The new complete capture, CC retarget and native import sequence still requires a real end-to-end verification on the next authorized clip. Do not claim that a status check proves inference or imported motion.

## Invoke the same tool
Prefer the directly exposed registered MCP function, when present. Otherwise use the existing authorized Dino Bot Tunnel shell action (discover its current schema; honor its permission checks) to call the local Story Pipeline server CLI. The read-only status invocation was verified on this PC:

- executable: `C:\RGBMoCap\runtime\python.exe`
- arguments: `-B`, `%USERPROFILE%\Documents\iClone Story Pipeline\mcp_server\server.py`, `--cli`, `rgb_mocap`, `{"action":"status"}` (the last item is one JSON argument)
- working directory: `%USERPROFILE%\Documents\iClone Story Pipeline`

For another action replace only the final JSON argument using the registered signature below. Pass arguments as distinct values; do not build a shell command by concatenating user-provided strings. Respect the existing connector authorization and actual current tool schema. If the connection is unavailable, report that exact problem. Do not install a new connector, grant permissions, or modify the local server merely to invoke it. If available, `plugin_capabilities()` through the same registered server supplies the current native tool catalog; its CLI name is `plugin_capabilities`, with `{}` as arguments. A native panel button is not a standalone GPT tool.

## Function signature and stages

`rgb_mocap(action="status", project="", video="", start=0.0, end=None, person_id=None, first_frame=0, end_frame=None, result="initial", timeout=600)`

Supported actions: `status`, `open`, `models`, `prepare`, `people`, `person`, `exmr_preprocess`, `exmr_features`, `exmr`, `correct`, `export`, `rig`.

- `status`: read installation and optional project metadata; no inference. `open` opens the existing RGB MoCap program; `models` opens its model folder. GUI buttons open the existing app or folder rather than silently reconstructing a clip.
- `prepare`: give an existing local absolute video path, a new explicit project name/path within the RGB MoCap projects folder, and the required start/end seconds. Inspect returned actual model path. Do not create a new project for an already prepared identical clip.
- `people`: use the actual prepared ExMR model folder. Inspect person detection evidence. `person`: specify the verified `person_id` and frame range. Use the exact returned person folder for subsequent stages.
- `exmr_preprocess`, `exmr_features`, `exmr`: use that folder, preserve cached native results and inspect stage events before continuing. `correct` only when needed; `result` is `initial` or `corrected_initial`. `export` / `rig` use the selected result, and `rig` should return an actual `motion.bvh` path. Inspect failure or timeout instead of resubmitting an unresolved job. The wrapper serializes its own workers; never start a competing GUI or other worker during processing.
- Check the BVH and approved character mapping before the existing CC retarget and native import; never pass raw BVH to the iMotion/rlMotion quick tool. Preserve adjacent shots, root mark, camera, face and existing audio. Obtain actual native playback evidence and the scoped check, not merely a successful return code.

The tool is a local wrapper of the installed worker registry, not a new inference model or a cloud generator. Existing RGB MoCap root: `C:\RGBMoCap`; project root: `C:\RGBMoCap\projects`; registered model data: `C:\RGBMoCap\models`; completed source downloads: `C:\RGBMoCap\models\downloads`. Do not overwrite registered model files or download again just because an archive was moved. Use the app's validated Model Manager if a required model is genuinely missing. FormFrame remains a separate proposed integration, not an installed or verified tool here.

Follow the canonical part spec, live workflow, user authorization, final save and render gates. Keep one final iProject and one final MP4 for each part. Reuse commands rather than making per-shot Python scripts.
