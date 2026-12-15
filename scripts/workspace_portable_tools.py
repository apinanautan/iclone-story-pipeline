"""Portable install metadata. Discovery only; no installers, shell calls, or network."""
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
from functools import lru_cache

HUB_RELEASE = "https://github.com/apinanautan/iclone-story-pipeline/releases"
CC5_SOURCE = "https://github.com/apinanautan/cc5-character-kit"
CC5_INSTALL = CC5_SOURCE + "#readme"
QUICKSTART = {
    "ac9-cloth": (
        "1. ลง Angelo + AC9 Cloth Sim และกด Install Runtime ใน Preferences. ฝั่งตัวละครต้องมี CC5 และ CC5 Character Kit",
        "2. เปิดตัวละครใน CC5 ให้ตรงใบงาน วัดตัวและจัด T-pose; เตรียมแพตเทิร์น 2D และคู่ตะเข็บ",
        "3. เข้า AC9 ใน Angelo: จัดชิ้นผ้ารอบตัว → เย็บและจำลอง → เช็กคอ รักแร้ และชายเสื้อหน้า/ข้าง/หลัง",
        "4. เมื่อทรงผ่าน ค่อยทำ UV/ผิวผ้า ส่งกลับ CC5 ถ่ายน้ำหนัก และเช็กแขนลง/งอแขนก่อนส่ง",
        "เช็กการตั้งค่าโดยไม่เปิดฉาก: py -3 scripts/AC9.py setup | หลังลง Kit แล้ว: py -3 scripts/AC9.py checklist",
    ),
    "cc5-preview": ("ติดตั้ง Kit และเปิดตัวละครใน CC5 ก่อน จากโฟลเดอร์ Kit ใช้ Ai-cc5.cmd preview จากนั้นใช้ Ai-cc5.cmd garment next --json เพื่ออ่านขั้นต่อไป",),
    "cc5-character-fbx": ("ใช้ปุ่มสร้างตัวละคร / ตรวจ FBX ใน CC5 Studio ก่อนเลือกฐานและ Morph; จบด้วยส่ง FBX จริงแล้วเปิดตรวจใน Angelo อย่านับ iAvatar เป็นการผ่าน",),
    "angelo-clip-motion": ("ใช้คลิปคนเดียว เห็นตัวและมือ เริ่มด้วย dry-run ตรวจโมเดลกับ runtime แล้วค่อยสร้าง FBX; เปิดดูท่าจริงก่อนนำเข้า iClone",),
    "mcp:story:rgb_mocap": ("ตรวจว่าเครื่องมี RGB MoCap และโมเดล Windows ก่อน ใช้คลิปที่เห็นตัวชัด กำหนดช่วงเฟรม แล้วตรวจ FBX กับ rig เป้าหมาย",),
    "angelo-motion": ("เริ่มจาก --help และตรวจ runtime/โมเดลใน Angelo เขียนท่ากับระยะเวลาให้ชัด สร้าง FBX หรือใช้ผลเดิม แล้วเช็กเท้าและมือก่อนนำเข้า",),
    "angelo-anatomy-check": ("ระบุไฟล์ .blend กับตัวละครหรือช็อตจริง ใช้ผลตรวจชี้เฟรมที่ต้องเปิดดู ไม่แทนการตรวจด้วยภาพ",),
    "angelo-render": ("เปิดหรือผูกไฟล์ .blend ให้ตรงงาน ตรวจกล้อง แสง และช่วงเฟรม แล้วเริ่มเรนเดอร์เมื่อได้รับอนุญาต",),
    "formframe": ("หลังลง FormFrame ให้เปิด tool index --json แล้วเลือก inspect สำหรับ GLB/glTF เพื่อดูขนาด โครงกระดูก และ bounds โดยไม่เรนเดอร์",),
    "rigfit-cpu": ("เปิดคู่มือจากแพ็ก RigFit ที่ติดตั้งจริง; ใช้ plugins ตรวจ backend ก่อน แล้วค่อยฟิตจาก assembly และตรวจผลบนสำเนา",),
    "bda-anchor": ("ใน Blender เลือกชิ้นหรือจุดจริง ส่งผ่าน Blender Design Anchor และตรวจ session/model ตรงกับฉากก่อนรับไปแก้",),
    "mixamo-library": ("ลงชื่อเข้า Mixamo บนโปรไฟล์ที่ได้รับอนุญาต ค้นชื่อท่าให้ตรง แสดงตัวอย่างก่อนดาวน์โหลด FBX แล้วค่อย retarget",),
    "mcp:story:central_work_standard": ("เริ่มจาก action=resume พร้อมชื่อเรื่องและเลขท่อนจริง ถ้าจะตรวจขั้นหรือเช็กฉากอย่ากดเรนเดอร์หรือข้ามสถานะอนุมัติ",),
    "mcp:story:studio_tool_select": ("ระบุ task เป็นงานจริง และเลือก app=cc5 หรือ iclone; ผลเป็นรายการแนะนำเท่านั้น ไม่รันเครื่องมือให้เอง",),
}
PROVIDERS = {
    "hub": ("Studio Hub", HUB_RELEASE, "Included in the Studio Hub release; extract the complete Windows ZIP."),
    "python": ("Python 3 + Tk", "https://www.python.org/downloads/windows/", "Install Python with Tcl/Tk, then run py -3 -m pip install -r requirements-studio-hub.txt in Studio Hub."),
    "cc5-kit": ("CC5 Character Kit", CC5_INSTALL, "Follow the kit README. Put the extracted checkout in Documents/CC5 Characters or set STUDIO_HUB_CC5_ROOT to its folder."),
    "cc5": ("Reallusion Character Creator 5", "https://www.reallusion.com/character-creator/download.html", "Install from Reallusion Hub with your own licence. Keep your existing projects and bridge configuration."),
    "cc5-garment-python": ("CC5 Kit garment Python", CC5_INSTALL, "Set up the kit's garment runtime (tools/garment_pipeline/.venv). Do not copy a virtual environment from another PC."),
    "iclone": ("Reallusion iClone 8", "https://www.reallusion.com/iclone/download.html", "Install the supported iClone 8 version from Reallusion Hub using your own licence."),
    "story-bridge": ("iClone Story Tools bridge", "https://github.com/apinanautan/iclone-story-pipeline#readme", "Configure the supported iClone plug-in and Story Tools from the README. A source file does not establish a live link."),
    "angelo": ("Angelo", "https://angelo.studio/download", "Install Angelo for Windows. For a non-default path set ANGELO_EXE to the installed Angelo.exe."),
    "ac9": ("AC9 Cloth Sim", "https://openfashion-labs.github.io/ac9_cloth_sim/install/", "ลงและเปิด AC9 ใน Angelo แล้วไป Preferences > Add-ons > AC9 Cloth Sim > Install Runtime; manifest อย่างเดียวไม่ยืนยันว่า solver พร้อม"),
    "blender": ("Blender", "https://download.blender.org/release/", "Install a version supported by the add-on. Follow the add-on's own setup instructions."),
    "bda": ("Blender Design Anchor", "", "Use the original Blender Design Anchor extension from its owner. No public download has been verified for this extension."),
    "formframe": ("FormFrame", "https://github.com/sungkue/FormFrame", "Install/build from the upstream README. Default is Documents/GitHub/FormFrame; or set STUDIO_HUB_FORMFRAME_ROOT. The Hub uses bin/formframe.exe."),
    "rgb-mocap": ("ToyXYZ RGB MoCap", "https://github.com/toyxyz/toyxyz_RGBMocap", "Follow ToyXYZ installation and model instructions. The existing Windows adapter expects C:/RGBMoCap; a Colab model folder alone is not a local runtime."),
    "mycomp": ("MyComp Bot", "https://github.com/apinanautan/mycomp-bot-windows/releases", "Install from the project release. Configure your own connection only if you need it; credentials are not included."),
    "rigfit": ("RigFit CPU (MyComp integration)", "https://github.com/apinanautan/mycomp-bot-windows/releases", "Requires the compatible RigFit integration in MyComp Bot/tools/rigfit; installing MyComp Bot alone does not prove it is installed."),
    "tidmunz": ("Tidmunz Studio", "https://github.com/apinanautan/tidmunz-studio/releases", "Install the companion from its release and configure your own provider only if the selected tool requires one."),
    "mixamo": ("Adobe Mixamo", "https://www.mixamo.com/", "Use the official site and sign in yourself. No account or session is included."),
    "website": ("External source", "", "Open the source page and follow the author's installation and compatibility instructions."),
}


def portable_documents():
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                value, _ = winreg.QueryValueEx(key, "Personal")
                path = Path(os.path.expandvars(value))
                if path.is_absolute():
                    return path
        except OSError:
            pass
    return Path.home() / "Documents"


def find_checkout(root, env, subpath, marker):
    override = os.environ.get(env)
    if override:
        return Path(override).expanduser().resolve()
    sibling = Path(root).parent / subpath
    standard = portable_documents() / subpath
    if sibling.is_dir():
        return sibling
    if (Path(root) / "data/studio_tool_routes.json").is_file():
        return standard
    return sibling


def cc5_root(root):
    return find_checkout(root, "STUDIO_HUB_CC5_ROOT", "CC5 Characters", "Ai-cc5.cmd")


def formframe_root(root):
    return find_checkout(root, "STUDIO_HUB_FORMFRAME_ROOT", "GitHub/FormFrame", "bin/formframe.exe")


def roots(root, dino):
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    roaming = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
    angelo = Path(os.environ.get("ANGELO_EXE") or local / "Programs/Angelo/Angelo.exe")
    return {
        "hub": Path(root), "cc5-kit": cc5_root(root), "formframe": formframe_root(root),
        "angelo": angelo.parent,
        "bda": roaming / "Blender Foundation/Blender/5.3/extensions/user_default/blender_design_anchor",
        "rigfit": Path(dino) / "tools/rigfit", "mycomp": Path(dino),
        "ac9": roaming / "Angelo/5.3/extensions/user_default/ac9_cloth_sim",
        "rgb-mocap": Path("C:/RGBMoCap"),
    }


@lru_cache(maxsize=4)
def manifest(root):
    data = json.loads((Path(root) / "data/studio_tool_routes.json").read_text(encoding="utf-8"))
    if data.get("schema") != 1:
        raise ValueError("unsupported Studio Hub route schema")
    return data


def _probe(dep, locations):
    markers = {
        "hub": locations["hub"] / "VERSION",
        "cc5-kit": locations["cc5-kit"] / "Ai-cc5.cmd",
        "cc5-garment-python": locations["cc5-kit"] / "tools/garment_pipeline/.venv/Scripts/python.exe",
        "angelo": Path(os.environ.get("ANGELO_EXE") or locations["angelo"] / "Angelo.exe"),
        "ac9": locations["ac9"] / "blender_manifest.toml",
        "formframe": locations["formframe"] / "bin/formframe.exe",
        "bda": locations["bda"] / "agent/scripts/bda_agent.py",
        "rigfit": locations["rigfit"] / "install-receipt.json",
        "mycomp": locations["mycomp"] / "state.sqlite3",
        "rgb-mocap": locations["rgb-mocap"] / "README.md",
        "python": Path(sys.executable),
    }
    reallusion = Path(os.environ.get("ProgramFiles") or "C:/Program Files") / "Reallusion"
    for suite, env, relative in (
        ("cc5", "STUDIO_HUB_CC5_EXE", "Character Creator 5/Bin64/CharacterCreator.exe"),
        ("iclone", "STUDIO_HUB_ICLONE_EXE", "iClone 8/Bin64/iClone.exe"),
    ):
        if dep == suite:
            markers[dep] = Path(os.environ.get(env) or reallusion / relative)
    if dep in markers:
        marker = markers[dep]
        try:
            found = marker.is_file() and marker.stat().st_size > 0
        except OSError:
            found = False
        if dep == "rgb-mocap":
            return ("source-present-runtime-unverified" if found else "not-found", str(marker))
        return ("file-found" if found else "not-found", str(marker))
    if dep == "blender" and shutil.which("blender"):
        return ("file-found", shutil.which("blender"))
    return ("manual-check", "")


def augment(rows, root, dino):
    try:
        data = manifest(Path(root))
    except FileNotFoundError:
        # Source-only callers and older explicitly scoped fixtures can omit the catalog.
        return rows
    locations = roots(root, dino)
    live = {r["id"]: dict(r) for r in rows}
    probes = {}
    for entry in data["tools"]:
        ident, provider = entry["id"], entry["provider"]
        row = live.get(ident)
        if row is None:
            relative = PurePosixPath(entry.get("relative", ""))
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("invalid relative tool path")
            path = locations[provider] / Path(*relative.parts) if provider != "website" else entry["url"]
            row = {**{k: entry[k] for k in ("id", "title", "category")}, "source": str(path),
                   "cwd": str(path.parent) if isinstance(path, Path) else "", "command": "",
                   "receipt": None, "status": "รู้จักเครื่องมือ · ยังไม่ได้ตรวจพร้อมใช้",
                   "purpose": "เปิดคู่มือต้นทางและตั้งค่าโปรแกรมที่ต้องใช้ก่อนเรียกเครื่องมือนี้",
                   "mode": "reference"}
            if entry.get("build_group"):
                row["build_group"] = entry["build_group"]
            live[ident] = row
        deps = []
        for dep in entry["requires"]:
            name, url, hint = PROVIDERS[dep]
            if dep not in probes:
                probes[dep] = _probe(dep, locations)
            state, marker = probes[dep]
            deps.append({"id": dep, "name": name, "url": url, "setup": hint, "status": state, "probe": marker})
        name, provider_url, provider_setup = PROVIDERS[provider]
        url = provider_url
        source_note = ""
        if provider == "website":
            url = entry["url"]
        elif provider == "cc5-kit":
            if entry.get("upstream_verified"):
                from urllib.parse import quote
                url = CC5_SOURCE + "/blob/" + data["cc5_upstream_ref"] + "/" + quote(entry["relative"])
            else:
                url = ""
                source_note = "ไม่พบไฟล์นี้ใน GitHub รุ่นที่ตรวจ: ต้องมีแพ็กเครื่องมือต้นฉบับที่มีสิทธิ์ หรือให้เจ้าของเผยแพร่รุ่นที่ตรงกันก่อน"
        elif provider == "hub":
            url = "https://github.com/apinanautan/iclone-story-pipeline/blob/main/" + entry["relative"]
        setup_owner = {"ac9-cloth":"ac9","angelo-clip-motion":"rgb-mocap",
                       "mcp:story:rgb_mocap":"rgb-mocap","mixamo-library":"mixamo",
                       "mcp:story:central_work_standard":"story-bridge"}.get(ident)
        if not setup_owner and ident.startswith("angelo-"):
            setup_owner = "angelo"
        install_url = PROVIDERS[setup_owner][1] if setup_owner else provider_url or url
        row["installation"] = {"provider": name, "source_url": url, "install_url": install_url, "setup": provider_setup,
                               "dependencies": deps, "source_note": source_note, "quickstart": list(QUICKSTART.get(ident, ())) }
        if url and not row.get("official_url"):
            row["official_url"] = url
    return list(live.values())


def setup_text(row):
    install = row.get("installation")
    if not install:
        return ""
    labels = {"file-found": "พบไฟล์ (ยังไม่เทสต์การทำงาน)", "not-found": "ไม่พบไฟล์",
              "manual-check": "ต้องตรวจหรือตั้งค่าเอง",
              "source-present-runtime-unverified": "พบซอร์ส (ยังไม่ได้ยืนยัน runtime)"}
    lines = ["ติดตั้ง / ใช้บนเครื่องใหม่", install["provider"], install["setup"]]
    if install["source_url"]:
        lines.append("ต้นทาง: " + install["source_url"])
    if row.get("command"):
        lines.append("ใช้คำสั่งตัวอย่างด้านบนหลังตรวจโปรแกรมและไฟล์งานจริง")
    else:
        lines.append("หน้านี้เป็นคู่มือเท่านั้น ไม่ได้เปิดหรือดาวน์โหลดเครื่องมือให้เอง")
    if install.get("quickstart"):
        lines.extend(["", "เริ่มใช้", *install["quickstart"]])
    if install["source_note"]:
        lines.append(install["source_note"])
    for dep in install["dependencies"]:
        lines.append(f"• {dep['name']}: {labels[dep['status']]}")
        if dep["probe"]:
            lines.append("  ตรวจจาก: " + dep["probe"])
        if dep["url"]:
            lines.append("  คู่มือ: " + dep["url"])
        lines.append("  " + dep["setup"])
    return "\n".join(lines)
