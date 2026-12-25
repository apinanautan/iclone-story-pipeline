"""Render a lightweight, texture-free MP4 review in Angelo without saving the source."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

RUNNING = "กำลังทำวิดีโอพรีวิวสำหรับตรวจ"

def status(stage, **fields):
    print(json.dumps({"stage": stage, **fields}, ensure_ascii=True), flush=True)

def require_path(value, suffix=None):
    path = Path(value).expanduser().resolve(strict=True)
    if not path.is_file() or (suffix and path.suffix.lower() != suffix):
        raise ValueError(f"Invalid input: {path}")
    return path

def run_worker(params_path):
    import bpy
    opts = json.loads(Path(params_path).read_text(encoding="utf-8"))
    out, temp = Path(opts["output"]), Path(params_path).parent
    scene = bpy.data.scenes.get(opts["scene"]) if opts["scene"] else bpy.context.scene
    if scene is None:
        raise ValueError(f"Scene not found: {opts['scene']}")
    bpy.context.window.scene = scene
    render = scene.render
    editor = scene.sequence_editor
    strips = tuple(editor.strips) if editor else ()
    has_picture = any(k.type in {"SCENE", "MOVIE", "IMAGE", "COLOR"} and not k.mute for k in strips)
    if not scene.camera and not has_picture:
        raise ValueError("ฉากนี้ไม่มีกล้องหรือวิดีโอในไทม์ไลน์")
    start = opts["start"] if opts["start"] is not None else scene.frame_start
    end = opts["end"] if opts["end"] is not None else scene.frame_end
    if not (scene.frame_start <= start <= end <= scene.frame_end):
        raise ValueError("ช่วงเฟรมไม่อยู่ในช่วงเรนเดอร์ของฉาก")
    source_fps = render.fps / render.fps_base
    fps = min(30, round(source_fps))
    n = max(1, math.ceil((end-start+1) / source_fps * fps - 1e-8))
    try:
        import importlib.util
        _spec=importlib.util.spec_from_file_location("angelo_anatomy_check",Path(__file__).with_name("angelo_anatomy_check.py"))
        _qa=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_qa)
        pose_check=_qa.audit(bpy,scene,first=start,last=end)
        findings=[{k:x.get(k) for k in ("actor","side","check","first","last","peak_deg")}
                  for sh in pose_check["shots"] for x in sh["issues"]+sh.get("contact",{}).get("issues",[])]
        status("anatomy_check", verdict=pose_check["status"], contact=pose_check.get("contact_status"), ranges=len(findings), examples=findings[:5])
    except Exception as exc:
        status("anatomy_check",verdict="incomplete",reason=type(exc).__name__)
    try:
        import importlib.util
        spec=importlib.util.spec_from_file_location("angelo_camera_check",Path(__file__).with_name("angelo_camera_check.py"))
        camera=importlib.util.module_from_spec(spec);spec.loader.exec_module(camera)
        rows=camera.audit_configured(bpy,scene,first=start,last=end)
        if rows:status("camera_check",verdict="no_flags" if all(x["passed"] for x in rows) else "warn",shots=len(rows))
    except Exception as exc:
        status("camera_check",verdict="incomplete",reason=type(exc).__name__)
    # One reused scratch JPEG, not an intermediate sequence. Workbench uses flat diffuse colors.
    for sc in [scene] + [k.scene for k in strips if k.type == "SCENE" and k.scene]:
        rd = sc.render
        rd.engine = "BLENDER_WORKBENCH"
        rd.use_compositing = False
        rd.use_border = False
        rd.resolution_x, rd.resolution_y, rd.resolution_percentage = 854, 480, 100
        rd.image_settings.file_format = "JPEG"
        rd.image_settings.quality = 85
        sh = sc.display.shading
        sh.color_type = "MATERIAL"
        sh.light = "STUDIO"
        sh.show_shadows = True
        sh.show_cavity = False
        sh.show_specular_highlight = False
        sc.display.render_aa = "FXAA"
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.exposure = 0
        sc.view_settings.gamma = 1
        try:
            sc.view_settings.look = "None"
        except TypeError:
            pass
    for mat in bpy.data.materials:
        if not mat.node_tree:
            continue
        for node in mat.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED" and not node.inputs["Base Color"].is_linked:
                mat.diffuse_color = node.inputs["Base Color"].default_value
            elif node.type == "TEX_IMAGE":
                node.image = None
    for obj in bpy.data.objects:
        if obj.type == "MESH" and any(x in obj.name.casefold() for x in ("eyeocclusion", "tearline", "cornea")):
            obj.hide_render = True
    render.use_sequencer = has_picture
    audio, offset = opts["audio"], opts["audio_offset"]
    if not audio and any(k.type == "SOUND" and not k.mute for k in strips):
        mix = temp / "narration.wav"
        scene.frame_start, scene.frame_end = start, end
        try:
            result = bpy.ops.sound.mixdown(filepath=str(mix), container="WAV", codec="PCM")
            if "FINISHED" not in result or not mix.is_file():
                raise RuntimeError("Audio mixdown returned no file")
            audio, offset = str(mix), 0.0
        except Exception as exc:
            status("warning", message=f"มิกซ์เสียงในไทม์ไลน์ไม่ได้: {exc}")
    jpg, mp4 = temp / "frame.jpg", temp / "preview.mp4"
    cmd = [opts["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(fps),
           "-f", "image2pipe", "-vcodec", "mjpeg", "-i", "-", "-map", "0:v:0"]
    if audio:
        # Add inputs before stream mapping (an output option).
        cmd[-2:-2] = ["-ss", str(offset), "-i", audio]
        cmd += ["-map", "1:a:0", "-c:a", "aac", "-b:a", "128k"]
    cmd += ["-t", f"{n/fps:.9f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)]
    encoder = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(n):
            f = min(end, start + i * source_fps / fps)
            scene.frame_set(int(f), subframe=f-int(f))
            render.filepath = str(jpg)
            bpy.ops.render.render(write_still=True)
            encoder.stdin.write(jpg.read_bytes())
            if i == 0 or (i+1) % fps == 0 or i+1 == n:
                status("rendering", message=RUNNING, frames_done=i+1, frames_total=n)
        encoder.stdin.close()
        if encoder.wait(timeout=60) or not mp4.is_file() or mp4.stat().st_size < 1024:
            raise RuntimeError("เข้ารหัส MP4 ไม่สำเร็จ")
        os.replace(mp4, out)
    except BaseException:
        if encoder.poll() is None:
            encoder.kill()
        encoder.wait(timeout=10)
        raise
    status("complete", message="พรีวิวพร้อมตรวจแล้ว", output=str(out), frames=n, fps=fps,
           texture_free=True, audio=bool(audio))

def main(argv=None):
    parser = argparse.ArgumentParser(description="Angelo Studio Hub: flat-color review video")
    parser.add_argument("--blend", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--scene")
    parser.add_argument("--audio")
    parser.add_argument("--audio-offset", type=float, default=0)
    parser.add_argument("--start", type=int)
    parser.add_argument("--end", type=int)
    parser.add_argument("--probe", action="store_true", help="Validate paths without opening Angelo")
    args = parser.parse_args(argv)
    blend = require_path(args.blend, ".blend")
    audio = str(require_path(args.audio)) if args.audio else None
    out = Path(args.output).expanduser().resolve()
    if out.suffix.lower() != ".mp4" or out == blend or not math.isfinite(args.audio_offset) or args.audio_offset < 0:
        parser.error("ต้องเลือกไฟล์ MP4 และใช้จุดเริ่มเสียงที่ไม่ติดลบ")
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    angelo = require_path(local / "Programs/Angelo/Angelo.exe")
    ffmpeg = require_path(Path(r"C:\RGBMoCap\tools\bin\ffmpeg.exe"))
    if args.probe:
        status("ready", message="พร้อมทำพรีวิวแบบไม่ใช้เท็กซ์เจอร์", output=str(out), texture_free=True)
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    status("starting", message=RUNNING, texture_free=True)
    with tempfile.TemporaryDirectory(prefix=".angelo-review-", dir=out.parent) as d:
        f = Path(d) / "job.json"
        f.write_text(json.dumps(dict(output=str(out), ffmpeg=str(ffmpeg), scene=args.scene,
                                    start=args.start, end=args.end, audio=audio, audio_offset=args.audio_offset)),
                     encoding="utf-8")
        cmd = [str(angelo), "-b", "--disable-autoexec", str(blend), "--python-exit-code", "11",
               "--python", str(Path(__file__).resolve()), "--", "--worker", str(f)]
        return subprocess.call(cmd)

if __name__ == "__main__":
    if "--worker" in sys.argv and "--" in sys.argv and sys.argv[sys.argv.index("--")+1] == "--worker":
        run_worker(sys.argv[-1])
    else:
        try:
            raise SystemExit(main())
        except (OSError, ValueError) as exc:
            status("failed", message=str(exc))
            raise SystemExit(2)

