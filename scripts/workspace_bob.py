"""Bob 3D tool for Studio Hub; uses the pinned upstream binary through existing Ubuntu WSL."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path, PureWindowsPath

VERSION = "0.1.10"
SHA256 = "9eb178a38ede664475ca8f418aff7edff4cf656fd2012c720fd19670e1b212fb"
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "Studio Hub/Tools/Bob"
BINARY = HOME / f"bob-linux-x86_64-v{VERSION}"
DEFAULT_DIR = Path.home() / "Documents/Blender/Assets/Bob"
OFFICIAL = "https://github.com/Bndrwe/bob/tree/v0.1.10"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PRESETS = {
    "พร็อป · ม้านั่ง": """_seat = box(1.26, 0.37, 0.06, z0=0.39) | bevel(vertical, 0.02, segs=3)
_leg = box(0.06, 0.06, 0.40, z0=0)
bench = _seat | add(_leg, at=[(-0.51, -0.12, 0), (-0.51, 0.12, 0), (0.51, -0.12, 0), (0.51, 0.12, 0)]) | mat("wood", color=(0.37, 0.22, 0.11), roughness=0.75)
""",
    "ชิ้นส่วน · เพลทยึด": """plate = box(0.4, 0.24, 0.025) | bevel(vertical, 0.018, segs=4) | cut(cyl(0.022, 0.12, segs=32), at=[(-0.13,-0.07,0), (-0.13,0.07,0), (0.13,-0.07,0), (0.13,0.07,0)]) | mat("steel", metallic=1, roughness=0.38)
""",
    "อาคาร · ผนังมีช่องหน้าต่าง": """wall = box(3.4, 0.20, 2.6) | cut(box(1.07, 0.6, 0.94, at=(0.24, 0, 0.05))) | move(0,0,1.30) | mat(color=(0.64,0.51,0.35), roughness=0.84)
sill = box(1.20,0.35,0.06, at=(0.24,0,0), z0=0.85) | mat("wood",color=(0.29,0.16,0.07),roughness=0.75)
""",
    "ภาชนะ · กระถาง": """pot = cyl(0.26, 0.34, segs=64) | cut(cyl(0.223,0.31,segs=64,at=(0,0,0.033))) | bevel(top_rim,0.008,segs=2) | move(0,0,0.194) | mat("ceramic", color=(0.50,0.21,0.11),roughness=0.74)
plate = cyl(0.29,0.025,segs=64,z0=0) | mat("ceramic", color=(0.42,0.18,0.10),roughness=0.68)
""",
}
PRESET_KEYS = ("bench", "plate", "wall", "pot")
PREVIEW_TAIL = """
light("area", at=(-4,-5,7), look=(0,0,0.4), power=1100, size=4)
light("area", at=(4,2,5), look=(0,0,0.4), power=500, size=3)
camera((4.1,-5.8,3.4), (0,0,0.52), fov=37)
render(size=(640,420), spp=8)
"""
POOL = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="StudioHubBob")


def runtime_ready() -> bool:
    return sys.platform == "win32" and BINARY.is_file() and bool(shutil.which("wsl.exe"))


def linux(path: Path) -> str:
    p = PureWindowsPath(str(path.resolve()))
    if not re.fullmatch(r"[A-Za-z]:", p.drive):
        raise ValueError("เลือกโฟลเดอร์ในไดรฟ์ Windows บนเครื่อง เช่น C: หรือ E:")
    return "/mnt/" + p.drive[0].lower() + "/" + "/".join(p.parts[1:])


def call_bob(*args: str, timeout: int = 100) -> subprocess.CompletedProcess:
    if not runtime_ready():
        raise RuntimeError(f"ไม่พบ Bob {VERSION} หรือ WSL ที่ตั้งไว้")
    if hashlib.sha256(BINARY.read_bytes()).hexdigest() != SHA256:
        raise RuntimeError("ไฟล์ Bob ไม่ตรงกับ SHA-256 ของรุ่นทางการ")
    command = [shutil.which("wsl.exe"), "-d", "Ubuntu", "--exec", linux(BINARY), *args]
    try:
        result = subprocess.run(command, encoding="utf-8", errors="replace", capture_output=True,
                                timeout=timeout, creationflags=FLAGS, check=False)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Bob/Ubuntu ไม่ตอบภายในเวลาที่กำหนด") from exc
    if result.returncode:
        error = (result.stderr.strip() or result.stdout.strip() or str(result.returncode)).replace("\x00", "")
        raise RuntimeError(error[-2200:])
    return result


def glb_summary(path: Path) -> dict:
    with path.open("rb") as f:
        header = f.read(12)
        if len(header) != 12:
            raise ValueError("GLB ไม่สมบูรณ์")
        magic, version, size = struct.unpack("<4sII", header)
        if magic != b"glTF" or version != 2 or size != path.stat().st_size:
            raise ValueError("ไฟล์ไม่ใช่ GLB 2.0 ที่สมบูรณ์")
        n, chunk = struct.unpack("<I4s", f.read(8))
        if chunk != b"JSON" or n > min(size - 20, 32 * 1024 * 1024):
            raise ValueError("หัวไฟล์ GLB ไม่ถูกต้อง")
        data = json.loads(f.read(n))
    meshes = len(data.get("meshes", []))
    primitives = sum(len(m.get("primitives", [])) for m in data.get("meshes", []))
    if not meshes or not primitives:
        raise ValueError("Bob ไม่ได้สร้างเมช")
    return {"meshes": meshes, "primitives": primitives, "bytes": size}


def save_no_replace(source: Path, destination: Path) -> None:
    with destination.open("xb") as out:
        try:
            with source.open("rb") as src:
                shutil.copyfileobj(src, out)
        except Exception:
            out.close()
            destination.unlink(missing_ok=True)
            raise


def build(source: str, destination: Path, preview: bool = False) -> dict:
    if not source.strip() or len(source.encode("utf-8")) > 128 * 1024:
        raise ValueError("ใส่สคริปต์ Bob ไม่เกิน 128 KB")
    destination = destination.expanduser().resolve()
    if destination.suffix.lower() != ".glb":
        raise ValueError("นามสกุลไฟล์ต้องเป็น .glb")
    pic = destination.with_suffix(".png") if preview else None
    if destination.exists() or (pic and pic.exists()):
        raise FileExistsError("ไฟล์ปลายทางมีอยู่แล้ว เลือกชื่อใหม่เพื่อไม่เขียนทับ")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="studio-bob-") as temp:
        tmp = Path(temp)
        pipe = tmp / "asset.pipe"
        glb = tmp / "model.glb"
        pipe.write_text(source, encoding="utf-8")
        report = call_bob("eval", "--json", "--scene", "--out", linux(glb), linux(pipe))
        result = glb_summary(glb)
        if pic:
            # Render is separate so its preview-only lights and camera do not get exported.
            view = tmp / "view.pipe"
            view.write_text(source + PREVIEW_TAIL, encoding="utf-8")
            preview_png = tmp / "preview.png"
            call_bob("eval", "--scene", "--render", linux(preview_png), "--size", "640x420",
                     "--spp", "8", linux(view), timeout=120)
            if not preview_png.is_file() or preview_png.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
                raise ValueError("Bob ไม่ได้สร้าง PNG สำหรับดูตัวอย่าง")
        save_no_replace(glb, destination)
        if pic:
            try:
                save_no_replace(preview_png, pic)
            except Exception:
                destination.unlink(missing_ok=True)
                raise
    return dict(result, glb=str(destination), png=str(pic) if pic else None,
                tool=f"Bob {VERSION}", report=report.stdout.strip()[-1800:])


def show(owner):
    import tkinter as tk
    from tkinter import filedialog, ttk

    current = getattr(owner, "_bob_window", None)
    if current and current.winfo_exists():
        current.lift()
        return current
    win = tk.Toplevel(owner)
    owner._bob_window = win
    win.title("Bob 3D • Studio Hub")
    win.geometry("840x650")
    frame = ttk.Frame(win, padding=12)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Bob 3D · ขึ้นโมเดลด้วยสคริปต์ → GLB สำหรับ Angelo", font=("", 13, "bold")).pack(anchor="w")
    ttk.Label(frame, text="เลือกตัวอย่าง แก้ขนาด/วัสดุเอง หรือให้ AI เขียน Bob .pipe แล้ววางที่นี่").pack(anchor="w", pady=(5, 8))
    top = ttk.Frame(frame); top.pack(fill="x")
    preset = tk.StringVar(value=next(iter(PRESETS)))
    picks = ttk.Combobox(top, values=list(PRESETS), textvariable=preset, state="readonly", width=30)
    picks.pack(side="left")
    editor = tk.Text(frame, height=12, autoseparators=True, undo=True, wrap="none", font=("Consolas", 11))
    def example(_event=None):
        editor.delete("1.0", "end"); editor.insert("1.0", PRESETS[preset.get()])
    def browse_pipe():
        f = filedialog.askopenfilename(parent=win, filetypes=[("Bob script", "*.pipe"), ("All files", "*")])
        if not f:
            return
        try:
            p = Path(f)
            if p.stat().st_size > 128 * 1024:
                raise ValueError("สคริปต์เกิน 128 KB")
            raw = p.read_text(encoding="utf-8-sig")
            editor.delete("1.0", "end"); editor.insert("1.0", raw)
        except (OSError, ValueError) as e:
            state.set(str(e))
    def copy_prompt():
        win.clipboard_clear()
        win.clipboard_append("เขียน Bob v0.1.10 .pipe สำหรับโมเดลนี้: [ใส่รายละเอียด] ใช้หน่วยเมตร จุดวาง z=0 "
                             "คืนเฉพาะสคริปต์ .pipe ไม่ต้องสั่งติดตั้ง อ้างถึงภาษา Bob จาก github.com/Bndrwe/bob")
        state.set("คัดลอกคำสั่งให้ AI เขียนสคริปต์แล้ว")
    ttk.Button(top,text="ใส่ตัวอย่าง",command=example).pack(side="left",padx=5)
    ttk.Button(top,text="เปิด .pipe",command=browse_pipe).pack(side="left")
    ttk.Button(top,text="คัดลอกคำสั่งให้ AI",command=copy_prompt).pack(side="left",padx=5)
    editor.pack(fill="both", expand=True, pady=8); example()
    bar=ttk.Frame(frame);bar.pack(fill="x")
    with_png=tk.BooleanVar(value=False)
    ttk.Checkbutton(bar,text="ทำภาพ PNG ดูโมเดลด้วย",variable=with_png).pack(side="left",padx=5)
    state=tk.StringVar(value=f"Bob {VERSION} · Ubuntu/WSL" if runtime_ready() else "ไม่พบ Bob หรือ WSL")
    run=ttk.Button(bar,text="สร้าง GLB");run.pack(side="left",padx=5)
    opened=ttk.Button(bar,text="เปิดโฟลเดอร์ไฟล์",state="disabled");opened.pack(side="left",padx=5)
    result_view=tk.Text(frame,height=5,wrap="word",state="disabled");result_view.pack(fill="x",pady=8)
    ttk.Label(frame,textvariable=state,wraplength=770).pack(fill="x")
    def finish(task):
        if not win.winfo_exists():
            return
        if not task.done():
            win.after(200,lambda:finish(task));return
        run.configure(state="normal")
        try:
            result=task.result()
        except Exception as e:
            state.set("สร้างไม่สำเร็จ: "+str(e));return
        state.set(f"เปิดอ่าน GLB ได้ · {result['meshes']} เมช · {result['bytes']:,} ไบต์")
        result_view.configure(state="normal"); result_view.delete("1.0","end"); result_view.insert("1.0",result["glb"]+("\n"+result["png"] if result["png"] else ""));result_view.configure(state="disabled")
        opened.configure(state="normal",command=lambda: os.startfile(Path(result["glb"]).parent))
    def start():
        target = filedialog.asksaveasfilename(parent=win,defaultextension=".glb",filetypes=[("Angelo / Blender GLB","*.glb")],
             initialdir=DEFAULT_DIR if DEFAULT_DIR.is_dir() else DEFAULT_DIR.parent,initialfile="Bob-model.glb",confirmoverwrite=True)
        if not target:
            return
        run.configure(state="disabled");state.set("Bob กำลังขึ้นเมช…")
        task=POOL.submit(build,editor.get("1.0","end-1c"),Path(target),with_png.get())
        win.after(200,lambda:finish(task))
    run.configure(command=start)
    return win


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--app",action="store_true")
    g.add_argument("--check",action="store_true")
    g.add_argument("--script",type=Path)
    g.add_argument("--preset",choices=PRESET_KEYS)
    p.add_argument("--output",type=Path)
    p.add_argument("--preview",action="store_true")
    a=p.parse_args(argv)
    if a.app:
        import tkinter as tk
        root=tk.Tk();root.withdraw();win=show(root);win.protocol("WM_DELETE_WINDOW",root.destroy);root.mainloop();return
    if a.check:
        print(call_bob("--version").stdout.strip());return
    if not a.output:
        p.error("--output is required for a model")
    if a.script:
        if a.script.stat().st_size>128*1024:
            p.error("script exceeds 128 KB")
        source=a.script.read_text(encoding="utf-8-sig")
    else:
        source=dict(zip(PRESET_KEYS,PRESETS.values()))[a.preset]
    print(json.dumps(build(source,a.output,a.preview),ensure_ascii=False))


if __name__=="__main__":
    main()

