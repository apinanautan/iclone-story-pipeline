"""Read-only search index of existing tool owners; never runs production commands."""
from pathlib import Path
import argparse,ast,json,os,re,sqlite3,subprocess,sys
import tkinter as tk
from tkinter import ttk, filedialog
import tempfile
import queue, threading, time

try:
    import workspace_portable_tools as portable
except ImportError:
    from scripts import workspace_portable_tools as portable

ROOT=Path(__file__).resolve().parents[1]
DINO=Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))/"MyComp Bot"
GP="tools/garment_pipeline/"
B="cc5_plugin/CC5Bridge/"
UV_STAGES={
 "fabric":("เตรียมผิวผ้าและวัสดุ","ใช้ขั้น fabric ตาม Preview จริง ตรวจ UV และวัสดุของชิ้นที่มีอยู่ ไม่เพิ่มรายละเอียดจากตัวอย่างเก่า"),
 "uv_map":("UV เสื้อผ้า · แยกชิ้น / ตั้งชื่อ / Texture","ใช้ UV ของ Mesh รุ่นจริง; uv_layout_map.py สร้างแผนที่และภาพตรวจ 3D; ยืนยัน ID และชื่อไทย/อังกฤษด้วย verified_parts.json; ป้ายอยู่พื้นที่ว่างไม่ทับผ้า; ส่ง atlas พร้อม uv_map_details.txt ให้ GPT ตามคำสั่งล่าสุด; ถ้ามีหลายช่องวัสดุใช้ split-uv ตามคู่มือปัจจุบัน และ material_base_colors.json; ตรวจ Base Color ตามช่องจริงก่อนใช้"),
 "bump":("Normal / Bump ของผ้า (เมื่อจำเป็น)","ใช้ texture_to_normal.py ตรวจ UV เดิมตามขั้น bump ไม่สร้าง Normal ใหม่เมื่อขอบเขตงานไม่ต้องการ")
}
GARMENT_STAGES={
 "top":("รายละเอียดชุด · ความหนา / ตะเข็บ / กระดุม / กระเป๋า","อ่านขั้น top และ GARMENT_CREATION.md ปัจจุบัน; รักษาทรงจากแบบจริงและการฟิตที่ผ่าน; ปก/สาบ/ขอบแขน/ขอบเอว/ขอบกระเป๋าที่มีจริงให้มีชั้นและขอบมนตามชนิดผ้า; ใช้ Mesh จริงเมื่อเปลี่ยน silhouette หรือมีชั้นยื่น, Normal/Height สำหรับฝีเข็มและสันเล็ก; กระดุมตามจำนวนและตำแหน่งจริง; ไม่เติมชิ้นที่ไม่มีในแบบ ไม่เพิ่มความหนาทั้งตัวเพื่อแก้เฉพาะจุด; ตรวจด้วย QA ภาพรวมและภาพขยายเฉพาะที่จำเป็น"),
 **UV_STAGES,
}
# Links to current owners, not copied workflows. All placeholders require actual inputs.
LINKS=[
 ("video-all-frame-review","QA","ตรวจวิดีโอทุกเฟรมหลัง Render","scripts/review_video_motion.py",'python scripts/review_video_motion.py "<actual-video>" "<empty-review-folder>" --sheet-frames 48 --round-seconds 5',"อ่านไฟล์วิดีโอจริงครบทุกเฟรมในรอบเดียว รวมภาพตรวจตามช่วงเวลา + ภาพหนาแน่นทุกเฟรม + CSV; ใช้ --profile สำหรับคัต/บริเวณเฉพาะฉาก; ไม่ใช่การอนุมัติ QA และไม่แก้โปรเจกต์"),

 ("cc5-character-fbx","CC5","สร้างตัวละคร · ตรวจ FBX ก่อนเริ่ม","docs/production/THAI_CHARACTER_MASTER.md","","ใน CC5 Studio เลือก สร้างตัวละคร · ตรวจ FBX; เช็กสีใน Scene และ Morph ก่อนเลือกฐาน/สไลเดอร์/ชุด/ผม ทดสอบ FBX ทุกกลุ่ม หากบล็อกให้หยุด และต้องเปิดไฟล์จริงใน Angelo ก่อนส่ง ไม่ผ่านด้วย iAvatar หรือหน้าต่างส่งออกอย่างเดียว"),
 ("cc5-preview","CC5","Preview / ขั้นจริง","Ai-cc5.cmd","Ai-cc5.cmd preview\nAi-cc5.cmd garment next --json\nAi-cc5.cmd do --dry","อ่านตัวและขั้นที่ลงทะเบียนจริง"),
 ("cc5-bridge","CC5","Python Bridge (ตรวจสถานะ)","tools/cc5.py","python tools/cc5.py status","ตรวจ Bridge ก่อนเลือก native route; raw run/lock/unlock ไม่ใช่สิทธิ์ข้าม Preview หรือ approval; ใช้เจ้าของงานที่ลงทะเบียนและตรวจขั้นจริงก่อนส่งงาน"),
 ("cc5-create","เสื้อผ้า","สร้างชุดใหม่",B+"cc5_garment_creation.py","Ai-cc5.cmd garment next --json","ใช้วิธีสร้างชุดที่ Preview ลงทะเบียน"),
 ("cc5-repair","เสื้อผ้า","ซ่อมฟิต / หลายท่า",B+"cc5_garment_multi_pose.py","Ai-cc5.cmd garment next --json","อ่าน GARMENT_REPAIR.md และขั้นจริง"),
 ("garment-qa","QA","Blender / CC5: ตรวจชุดรวมภาพเดียว",GP+"blender/render_views.py","","ใช้ฉากจริงที่เปิดอยู่ จับ 9 มุมรวมภาพเดียว ไม่ส่งออกหรือย้ายโปรแกรมเพื่อดูซ้ำ; render_views.py ใช้กับ OBJ ที่มีอยู่แล้วเฉพาะเมื่อจำเป็น; ไม่ใช้ Forma สำหรับชุด"),
 ("forma-mesh","พร็อพ / ฉาก","Forma: hard-surface และพร็อพ",GP+"bin/forma.exe","forma.exe --help","เก็บเครื่องมือไว้สำหรับงาน Mesh/ฉากอื่น; หยุดใช้ Forma กับเสื้อผ้าและไม่พัฒนา AC9 port ต่อ"),
 ("mesh-quality","QA","ตรวจ Mesh",GP+"mesh_quality.py","python mesh_quality.py <mesh.obj> --out <report.json>","ตรวจเรขาคณิตจริงก่อนแก้"),
 ("fit","เสื้อผ้า","ฟิต Mesh ตามร่าง",GP+"fit.py","python fit.py --run <run> --placed <placed.obj> --body <body.obj> --out <out.obj>","ใช้เมื่อวิธีผลิตจริงรองรับ"),
 ("smooth-push","เสื้อผ้า","เกลี่ยผิวหลังดันออก",GP+"smooth_push.py","python smooth_push.py --run <run> --tight <tight> --pushed <pushed> --body <body> --out <out>","แก้ผิวเฉพาะบริเวณ ตรวจ Mesh และท่าจริง"),
 ("layer-push","เสื้อผ้า","ตรวจ/ดันชั้นผ้า",GP+"push_layers.py","","ไฟล์เดิมยังว่าง ไม่มี CLI ที่ยืนยัน ห้ามเรียกเป็นเครื่องมือสำเร็จหรือสร้างการดันผ้าขึ้นใหม่แทน AC9"),
 ("uv-layout","UV เสื้อผ้า","UV แยกชิ้นพร้อมชื่อ",GP+"uv_layout_map.py","python uv_layout_map.py <actual-mesh.obj> <uv_map.png> --size 2048 --verified-parts <verified_parts.json>","ID และชื่อไทย/อังกฤษจาก Mesh จริง; --under สำหรับลายเดิม; ภาพมีชื่อ ภาพสะอาด รายชื่อชิ้น และภาพตรวจ 3D"),
 ("uv-split","UV เสื้อผ้า","Base Color แยกตามช่องวัสดุ","Ai-cc5.cmd","Ai-cc5.cmd garment split-uv","ใช้เมื่อรอบจริงต้องแยกวัสดุ ก่อนจบ uv_map; verified_parts.json และ material_base_colors.json"),
 ("uv-gpt","UV เสื้อผ้า","ส่ง UV ที่ยืนยันแล้วให้ GPT",GP+"gpt_uv_edit.py","python gpt_uv_edit.py --atlas <uv_map.png> --details <uv_map_details.txt> --request <texture_request.txt> --out <new-output-dir>","อาจใช้โควตาสร้างภาพ; ทำเฉพาะคำขอปัจจุบัน"),
 ("uv-apply","UV เสื้อผ้า","ประกอบและเทียบ Texture",GP+"uv_apply.py","python uv_apply.py <ai.png> <reference.png> <output.png>","ตรวจความตรง UV ตามขั้นจริง"),
 ("uv-upscale","UV เสื้อผ้า","ขยาย UV เป็น 4K",GP+"ai_upscale_uv_4k.py","python ai_upscale_uv_4k.py <source.png> <new-output.png> <verified-2x-model>","ใช้โมเดลที่กำหนดในงานจริงและ GPU เมื่อได้รับอนุญาต; ไม่ทดลอง --help เพราะสคริปต์นี้ใช้ positional arguments"),
 ("uv-finish","UV เสื้อผ้า","คืนป้าย UV และตรวจ 4K",GP+"uv_finish_4k.py","python uv_finish_4k.py --ai <image> --mask-reference <mask> --labelled <labelled> --clean-labelled <clean> --out <output>","คงลายและชื่อที่ยืนยันแล้วในพื้นที่ว่าง"),
 ("uv-roundtrip","UV / Blender","แก้ UV layout ใน Blender","Ai-cc5-uv.cmd","Ai-cc5-uv.cmd capabilities\nAi-cc5-uv.cmd list_uv_targets","ค้น send_uv_to_blender / edit_uv_in_blender / collect_uv_from_blender / return_uv_to_cc5 จากทะเบียนจริง; แยกจากการแต่ง Texture"),
 ("uv-texture","UV Texture","แต่ง UV วัสดุจริงผ่าน AI","tools/edit_uv_via_tidmunz.py",'python tools/edit_uv_via_tidmunz.py --uv <actual-slot.png> --out <new-dir> --name <stem> --prompt "<current request>"',"ตรวจ material/channel จริง; คง layout; ไม่ใช้เครดิตนอกขอบเขต"),
 ("face-uv-studio","UV Texture","CC5 Studio: Face UV / Scalp","tools/edit_uv_via_tidmunz.py",'python tools/edit_uv_via_tidmunz.py --uv <actual-head-base-color.png> --out <new-dir> --name <stem> --profile cc5_face_uv_4k --scalp-design <actual-actor-design.json> --dry-run',"ใช้ Head Base Color จริงและ scalp intent ที่ผูก actor/source_sha256; ตรวจ CLI --help, hair brief/ref หรือ intentionally bald ตามโหมดจริง; dry-run ไม่ส่งภาพ/ไม่ใช้เครดิต/ไม่เขียนผล; หลังอนุญาตให้ใช้ขั้นเดิมและตรวจ scalp/landmarks/skin/UV alignment และ readback ก่อนผ่าน ไม่ใช้ generic UV prompt แทน profile ใบหน้า"),
 ("detail-design","รายละเอียดชุด","ความหนา / ขอบ / กระเป๋า / ผ้าซ้อน",B+"GARMENT_CREATION.md","Ai-cc5.cmd garment next --json","ใช้แบบจริงและขั้น top ที่ลงทะเบียน; เลือก Mesh/ชั้นผ้าจริงสำหรับขอบที่ยื่นและกระเป๋าจริง; ใช้ Normal/Height สำหรับตะเข็บเล็ก; ไม่ยกตัวอย่างเก่ามาบังคับ ไม่เพิ่มความหนาทั้งตัว"),
 ("seam-weld","รายละเอียดชุด","เชื่อมคู่ตะเข็บจริง",GP+"blender/seam_finish.py","","Native Blender API weld_seam(obj, left, right, mm_per_unit=...) จาก construction script; ก่อน UV/solidify; ไม่ merge ทั้ง Mesh หรือปิดช่องเปิดที่ตั้งใจ"),
 ("underarm-fit","รายละเอียดชุด","Angelo AC9 · ฟิตรักแร้สองข้าง",GP+"blender/underarm_fit.py","","เรียก fit_underarms ตามกลุ่ม underarm.L/R ที่วัดใหม่ในท่า T ดู GARMENT_CREATION.md"),
 ("collar-pull","รายละเอียดชุด","CC5 · วัดแรงดึงปกคอบัวเมื่อลดแขน",GP+"collar_pull.py","python collar_pull.py pattern_fitted_yup.obj shirt_t.obj shirt_stand.obj","เก็บท่าจริงด้วย cc5/capture_shirt_fit.py ในขั้น wear และตรวจภาพเฉียง"),
 ("shirt-finish","รายละเอียดชุด","AC9 · เก็บข้างเสื้อ / ปก / สาบกระดุม / ชายเสื้อ / ปลายแขน",GP+"blender/shirt_finish.py","","ใช้ finish_shirt หลังเย็บบนผ้าชั้นเดียวตามกลุ่มจริง วัดความหนาและระยะข้างใน Preview ตรวจยืนแขนลงไม่ชนแขนเสื้อ"),
 ("button-detect","รายละเอียดชุด","หาตำแหน่งและจำนวนกระดุมเดิม",GP+"buttons_detect.py","python buttons_detect.py --run <run-dir> --mesh <source.obj> --out <buttons.json>","ใช้เฉพาะเมื่อชุดมีกระดุม; ตรวจจุดและขนาดกับภาพจริง ไม่เดาระยะหรือจำนวน"),
 ("button-mesh","รายละเอียดชุด","กระดุม 3D / ขอบมน / รูร้อยด้าย",GP+"blender/add_buttons.py","","Blender native script; อ่าน entrypoint และใช้เส้นทาง top เดิมตามแบบที่อนุมัติ; ไม่ใช้กับชุดที่ไม่มีกระดุม"),
 ("surface-bake","รายละเอียดชุด","เก็บความเรียบและ bake รายละเอียด",GP+"blender/smooth_bake.py","","Blender native script จาก flow เดิม; รักษารอยเย็บ ปก ขอบแขนและ UV จริง; ไม่รันซ้ำถ้าหลักฐานเดิมยังตรง"),
 ("fabric-bake","รายละเอียดชุด","Bake ผิวผ้าและรายละเอียดกระดุม",GP+"blender/bake_fabric.py","","Blender native script; อ่าน entrypoint และ route เดิม; รักษา material/UV ที่กำหนด"),
 ("fabric-pbr","รายละเอียดชุด","วัสดุผ้า PBR / Roughness",GP+"cc5/set_fabric_pbr.py","","CC5 native RLPy; ใช้ Bridge และตรวจ readback ช่องวัสดุจริง ไม่คัดลอกค่าของชุดเก่ามาใช้ทุกชุด"),
 ("normal","UV เสื้อผ้า","Normal / Bump · ตะเข็บ / กระเป๋า",GP+"texture_to_normal.py","python texture_to_normal.py <height.png> <normal.png> --uv-check <reference-uv.png> --qc <review.png>","เฉพาะเมื่อขั้น bump ต้องใช้; ใช้ --base เมื่อรวม Normal เดิม; เก็บฝีเข็ม สันขอบและผิวผ้าเล็ก ๆ โดยไม่เปลี่ยน UV; ไม่ใช้แทนรูปทรงกระเป๋าจริงที่ยื่นออกมา"),
 ("blender-tools","Blender","ทะเบียนเครื่องมือ Blender Studio","Ai-blender.cmd","Ai-blender.cmd commands","อ่านคำสั่ง native ที่ติดตั้งจริง ไม่อนุมานจากชื่อ add-on"),
 ("cc5-export","CC5","ส่งออก iAvatar ที่อนุมัติ",B+"cc5_avatar_export.py","Ai-cc5.cmd preview","ส่งออกผ่าน Preview หลังอนุมัติจริงเท่านั้น"),
 ("datalink","DataLink","CC5 ↔ Blender",B+"cc5_studio_panel.py","","พบขั้น Data Link ใน Workspace เดิม; ยังไม่มีคำสั่งที่ยืนยันในทะเบียนนี้ ให้ค้นเจ้าของเครื่องมือจริงก่อนส่ง")
]
def hub_assets(root,name):
    """Owner's Documents/Studio Hub folder when present, else the copy shipped in this repo."""
    own=Path(root).parent/"Studio Hub"/name
    return own if own.is_dir() else Path(root)/"studio_hub"/name


def exists(f):
    return f.is_file() and not f.is_symlink()

def bda_paths():
    root=Path(os.environ.get("APPDATA",Path.home()/"AppData/Roaming"))/"Blender Foundation/Blender/5.3/extensions/user_default/blender_design_anchor"
    return root,root/"agent/scripts/bda_agent.py",root/"agent/scripts/verify_review.py"

def bda_ready():
    root,cli,verify=bda_paths()
    try:
        return all(exists(f) and f.stat().st_size>0 for f in (root/"blender_manifest.toml",cli,verify))
    except OSError:
        return False

def bda_prompt():
    root,cli,verify=bda_paths()
    guide=(
        "BDA (Blender Design Anchor): ใช้ Add-on ต้นฉบับใน Blender 5.3 สำหรับงาน Mesh/พร็อพ/ฉาก/accessory ที่ต้องชี้ชิ้นหรือจุดจริง หรือเมื่อผู้ใช้ส่ง BDA task; ไม่ใช่ solver/ตัวสร้างชุด/ตัวแก้ UV texture. "
        "เมื่อมี BDA anchor ที่ตรงงาน ให้ใช้พิกัด/UUID จาก BDA แทนเดาจากภาพ ไม่ต้องให้ผู้ใช้เลือกเครื่องมือซ้ำ. ใช้ Dino shell เดิมหรือ Terminal ที่ได้รับสิทธิ์ รัน CLI ต้นฉบับ ไม่สร้าง MCP/คิว/ตัวรันใหม่ ไม่ต้องผ่าน Codex. "
        "คำสั่งเริ่มต้น: python -B -X utf8 \""+str(cli)+"\" list ; ตรวจ session, model path, scene และ Blender 5.3 ที่ตรงกับคำสั่งล่าสุด. "
        "เมื่อเลือกเป้าหมายชัดเจน ใช้ CLI เดิม connect --session <session-id> --model <exact-open-blend> --host Dino --no-floating ; ตรวจ connected=true และ model_path จริง (หากยังไม่เปิด ให้ใช้เส้นทางเปิด Blender เดิมตามสิทธิ์ ห้าม auto-open/switch ฉากที่ยังไม่บันทึก). "
        "งานที่กด Submit แล้วใช้ receive --session <session-id> --model <exact-open-blend> ; งานที่ยังไม่ Submit แต่มี anchor ใช้ pull --session <session-id> --model <exact-open-blend> ; หากผู้ใช้ขอแก้ selection ที่ยืนยันตรงงาน ใช้ pull --selection --instruction <exact-request> พร้อม selector เดิม. หากมีหลาย scene เพิ่ม --scene. ห้ามรับงานผิด session หรือส่งงานซ้ำ. "
        "อ่าน task.json และ instructions.md จริง จากนั้น preflight หนึ่งครั้งด้วย Blender executable ที่ CLI รายงาน: --background --factory-startup --disable-autoexec --threads 2 --python-exit-code 1 --python \""+str(verify)+"\" -- <task.json> ; ตรวจ target UUID/face/world coordinates, snapshot hash และ attachments. "
        "ให้ AI แก้เฉพาะเป้าหมายด้วย Blender native เดิม บันทึก .blend revision ใหม่ ตรวจผลและชิ้นที่เกี่ยวข้อง แล้วเฉพาะงานที่ Submit และได้รับอนุญาตให้เปิดผลกลับ ใช้ deliver <task.json> <verified-new.blend> ; ตรวจ opened และ messages <task.json> --after 0 ; ถ้ารับงานจาก pull อย่างเดียวไม่มี thread ให้รายงานไฟล์ revision ไม่อ้าง deliver. "
        "คำสั่งแต่ละรายการข้างต้นเป็น subcommand ของ bda_agent.py เดิม; ใช้ Python executable ที่ยืนยันจริงและส่ง argv แยกรายการผ่าน Dino. ถ้า list ว่างหรือไม่ตรง ให้รายงาน/เลือก session จากงานที่ได้รับอนุญาต ไม่ย้ายงานไปอีก engine เพื่อดูภาพ. "
        "ไม่ใช้ BDA ใน AC9/Blender 5.2.5, ไม่ใช้ Forma กับชุด, ไม่เปลี่ยนขั้นผลิตหรือ approval ของระบบมาตรฐานงานที่ใช้อยู่; ไม่ใช้ BDA ข้าม gate ของโปรแกรมเจ้าของงาน. BDA ไม่ได้คิดหรือแก้ Mesh เอง; AI เป็นผู้แก้ตาม scope. แยก preflight/ส่งไฟล์สำเร็จจากคุณภาพจริง."
    )
    if not bda_ready():
        guide += " สถานะตรวจไฟล์ปัจจุบัน: ไม่พบ BDA CLI/manifest/verify_review ครบ ให้ตรวจการติดตั้งก่อนเรียก ไม่เดาคำสั่ง."
    return guide

def rigfit_row():
    """Installed CPU helper; discovery only. Never executes the solver from Hub."""
    base=Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))/"MyComp Bot/tools/rigfit"
    exe=base/".venv/Scripts/python.exe"
    receipt=base/"install-receipt.json"
    data={}
    try:
        if exists(receipt) and receipt.stat().st_size<=16384:
            data=json.loads(receipt.read_text(encoding="utf-8"))
    except (OSError,ValueError,TypeError):
        pass
    ready=exists(exe) and isinstance(data,dict) and data.get("mode")=="cpu_contact" and data.get("dependency_check")=="passed" and isinstance(data.get("smoke"),dict) and data["smoke"].get("passed")==5
    prefix='"'+str(exe)+'" -I -m rigfit.cli.main'
    purpose=("RigFit CPU: ฟิตชิ้น Mesh ที่มีอยู่บนร่าง/ฐาน GLB และถ่าย Skin Weight ตาม skeleton เดิม; ใช้กับชุด/accessory/พร็อพประกอบ ไม่สร้างแพตเทิร์นใหม่ ไม่แทน AC9, Cloth Physics หรือ CC5 Preview. "
        "เลือกเมื่อมี base และชิ้นส่วน GLB/anchor จริง; ใช้ Dino diagnostics แล้วเรียก shell ด้วย executable Python venv ด้านบน และ arguments แยกเป็นรายการ. เริ่ม plugins หรือ inspect <asset.glb> แบบอ่านอย่างเดียว. "
        "ถ้าขั้นงานอนุญาตให้ทดลอง ฟิตเฉพาะสำเนานอกงานผลิต: fit <assembly.json> --output <new-fitted.glb> --report <new-fit.json> --culling C0; manifest ใช้ relative paths, ชื่อ part/mode/bones ตามเอกสารจริง. "
        "ตรวจ qa <new-fitted.glb>, fit report, skeleton/weights/UV/material, รอยทะลุและท่าจริงก่อนนำกลับผ่าน Blender/CC5 flow ที่อนุมัติ. ไม่เขียนทับต้นฉบับหรือเปิดฉากผลิตอัตโนมัติ. "
        "ทดสอบ upstream synthetic CPU แล้ว 5 เคสเมื่อมี receipt; ยังไม่ผ่านการฟิตตัว CC5 จริงและไม่ได้ติดตั้ง neural/GPU. ต้นทาง https://github.com/weilueluo/rigfit; อ่าน source/docs/quickstart.md ก่อน fit.")
    return dict(id="rigfit-cpu",category="เสื้อผ้า / Rig / Mesh",title="RigFit · CPU Contact & Skin Weight",source=str(base/"source/docs/quickstart.md"),cwd=str(base),command=prefix+" plugins" if ready else "",purpose=purpose,status="CPU fixture ผ่าน 5 เคส · CC5 จริงยังไม่ทดสอบ" if ready else "ยังไม่พบ runtime/receipt ที่ยืนยัน",mode="template" if ready else "reference",receipt=data if ready else None)


# Exact local executable identity, not a user-supplied label or substring.
FORMFRAME_OPS=frozenset("align assemble bake-maps batch beat-detect calibrate-camera clip-edit compare contact-detect diff edit forma framing-qa game-timing inspect job-cancel job-list job-status job-wait mesh-polish mesh-qa mirror-fix motion-sheet overlay reference retarget retopo rig root-motion sample score shape-diff sheet shot silhouette-fit start sync-check trails triangulate undo".split())
FORMFRAME_DISCOVERY=frozenset(("tool","schema","--help","-h","--version"))
CONTROL=frozenset(("status","version","manual","rules","steps","list","list_tools","help","diagnostics","job-status","job-list","job-wait","job-cancel","wait","logs","result","describe","plugins","presets","schema"))

def formframe_executable(root):
    return portable.formframe_root(root)/"bin/formframe.exe"

def formframe_row(root):
    exe=formframe_executable(root)
    docs=exe.parent.parent/"README.md"
    ready=exists(exe) and exists(docs)
    purpose=("FormFrame · ตรวจเรขาคณิต/โมชั่น/กล้องจาก GLB/glTF หรือ tracks จริงโดยไม่ต้องเรนเดอร์: inspect อ่าน bounds/height/joints; "
        "mesh-qa ตรวจ topology/ขอบ/UV ตาม stage; framing-qa ตรวจ coverage/headroom/out_of_frame/penetration/line_of_action; "
        "contact-detect ตรวจการสัมผัสจาก tracks จริง; sample อ่านตำแหน่งกระดูกตามเฟรม; score ตรวจโมชั่น. "
        "เริ่ม tool describe --op <op> --json และ tool template <op> --json; เตรียม JSON job ตาม schema จริง ตรวจหน่วย/แกน/กล้องและเฟรมต้นทาง. "
        "เรียก Dino shell ตรง executable นี้ โดย arguments แยกเป็นรายการ เช่น [inspect,--standalone,--threads,2,--renderer,cpu,--json,<reviewed-job.json>] "
        "หรือ mesh-qa/framing-qa ตาม schema; ห้ามรันงานเขียนหรือแก้ฉากจากคำแนะนำอัตโนมัติ. "
        "ใช้โหมด standalone CPU ไม่เปิด daemon หรือ GPU อัตโนมัติ; ใช้ข้อมูลสำเนาที่ได้รับอนุญาต ไม่เปลี่ยนฉากผลิตเพื่อส่งออกเอง. "
        "ตรวจ result และค่าจริง ไม่ถือ exit 0 เป็น QA ผ่านหรือถือผล fixture เป็น CC5/iClone ผ่าน. "
        "ถ้าผูกงานจริง ให้ส่ง metadata.workspace ของเรื่อง/ท่อน/ช็อตหรือ CC5 actor/step และ run_id/task_id ตามแผนที่เผยแพร่; "
        "เลือก named operation โดยตรง ไม่ซ่อนใน PowerShell เพื่อให้ History ระบุชื่อเครื่องมือได้. ไม่ใช้ metadata เป็นสิทธิ์. "
        "https://github.com/sungkue/FormFrame")
    return dict(id="formframe",category="3D / QA / Motion",title="FormFrame · Renderless 3D QA",source=str(docs),cwd=str(exe.parent.parent),
        command=('"'+str(exe)+'" tool index --json') if ready else "",purpose=purpose,
        status="พบ CLI และคู่มือต้นทาง · ตรวจผลจริง" if ready else "ไม่พบ runtime/คู่มือ",mode="template" if ready else "reference",receipt=None)

def _norm_path(path,cwd=None):
    if not isinstance(path,str) or not path or len(path)>4096:return None
    try:
        p=Path(path)
        if not p.is_absolute():
            if not isinstance(cwd,str) or not Path(cwd).is_absolute():return None
            p=Path(cwd)/p
        return os.path.normcase(os.path.abspath(p))
    except (ValueError,OSError,TypeError):return None

# UI categories derived from actual typed operations, not the public label/reason.
# Keep the canonical Story Tools action names in this single read-only map.
ICLONE_ACTIVITY_GROUPS={
    "camera":("prepare_camera_sequence","camera_create","camera_set_keys","camera_keys","camera_lens","cameras","camera_info"),
    "light":("adjust_lighting","lights","light_info"),
    "audio":("prepare_sound","inspect_sound","audio_mix_probe"),
    "face_light":("prepare_expressions_lighting",),
    "lip":("prepare_lipsync",),
    "motion":("prepare_pose_base","pose_set_keys","pose_adjust_keys","accupose_prepare","accupose_catalog","accupose_ui","pose_controls","motion_info","motion_layer_keys"),
    "actor":("prepare_cast","sync_actor_location","actors","actor_rig","list_objects","actor-placement"),
    "prop":("prepare_held_prop","prepare_static_prop","refine_held_grip","props"),
    "material":("inspect_materials","adjust_material_color","materials"),
    "timeline":("sync_camera_switch","cuts","key_spacing_guard","timeline","animation_keys","set_range"),
    "scene":("stage_location","open_location_merge","inspect_location_sources","prepare_project","scene","new_story","use_part","merge-scene","selection"),
    "export":("export_location_cast","export_location_props",),
    "preview":("capture_projection_plate","capture_review_stills","capture_selection_anchor","snap_current","iclone-pose-views"),
    "save":("save_progress","save_as"),
    "render":("render_approved",),
    "qa":("inspect","review","repair_check","render_check","status","steps","rules","plugin_capabilities","skill_info","version","log"),
    "batch":("execute_batch","do_next_step"),
}
ICLONE_ACTIVITY_OPS={op:kind for kind,ops in ICLONE_ACTIVITY_GROUPS.items() for op in ops}
STORY_ACTIVITY_TOOLS=frozenset(("central_work_standard","scene_command","rgb_mocap","iclone_native","snap_current","iclone-pose-views","actor-placement","merge-scene","selection-anchor","set_range","use_part","new_story","do_next_step","status","steps","rules","skill_info","plugin_capabilities","version","log","approve","clean_temp_files","storyboard_sketch_generate","studio_shortcuts","studio_tool_select"))
OTHER_ACTIVITY_KINDS={
    "cc5-hand-poses":"motion","angelo-review-preview":"render","angelo-clip-motion":"motion","angelo-motion":"motion","code-motion":"motion","motionbricks":"motion","motionbricks-motion":"motion",
    "forma-mesh":"prop","bda-anchor":"prop","formframe":"qa","mesh-quality":"qa",
    "rigfit-cpu":"actor","ac9-cloth":"cloth","cc5-create":"cloth","cc5-repair":"cloth",
    "garment-qa":"qa","cc5-preview":"actor","cc5-bridge":"actor","CC5 Python Bridge":"actor",
    "blender_mcp":"mesh","gen_image":"image","safe_hair":"actor","rustwtm":"qa",
    "batch_execute":"batch","batch_read":"files","filesystem":"files","dom_cdp":"browser",
    "vision":"preview","diagnostics":"qa","portable_worker":"code","api":"browser","storyboard_sketch_generate":"storyboard","studio_tool_select":"code",
}
ACTIVITY_KINDS=frozenset(ICLONE_ACTIVITY_GROUPS)|frozenset(OTHER_ACTIVITY_KINDS.values())|{"code"}

def observed_activity_kind(row):
    """Classify an actual observation or exact CLI route. No raw prose matching."""
    raw=str(row.get("tool_id") or row.get("tool") or "")
    if raw.startswith(("mcp:story:","mcp:dino:")):raw=raw.rsplit(":",1)[-1]
    if raw in OTHER_ACTIVITY_KINDS:return OTHER_ACTIVITY_KINDS[raw]
    if raw not in STORY_ACTIVITY_TOOLS:return "code"
    recorded=row.get("activity_kind")
    if isinstance(recorded,str) and recorded in ACTIVITY_KINDS:return recorded
    if raw=="rgb_mocap":return "motion"
    p=row.get("parameters")
    p=p if isinstance(p,dict) else {}
    if raw=="scene_command":
        edits=p.get("edits")
        ops=p.get("ops")
        # Prefer typed edits to accompanying readbacks. Multiple categories
        # get a batch icon rather than pretending just one action is running.
        if isinstance(edits,list) and edits:
            names=[e.get("op") if isinstance(e,dict) else None for e in edits]
        elif isinstance(ops,list) and ops:
            names=ops
        else:names=[row.get("operation") or p.get("action")]
        kinds={ICLONE_ACTIVITY_OPS.get(x,"scene") if isinstance(x,str) else "scene" for x in names}
        return next(iter(kinds)) if len(kinds)==1 else "batch"
    action=p.get("action") or row.get("operation") or raw
    return ICLONE_ACTIVITY_OPS.get(action,"scene") if isinstance(action,str) else "scene"


STORY_EDIT_OPS=frozenset((
    "camera_create","camera_set_keys","pose_set_keys","pose_adjust_keys","accupose_prepare",
    "prepare_camera_sequence","adjust_lighting","prepare_sound","prepare_expressions_lighting",
    "prepare_lipsync","prepare_pose_base","prepare_cast","sync_actor_location","prepare_held_prop",
    "prepare_static_prop","refine_held_grip","adjust_material_color","sync_camera_switch","set_range",
    "stage_location","open_location_merge","prepare_project","new_story","use_part","merge-scene",
    "actor-placement","export_location_cast","export_location_props","capture_projection_plate",
    "capture_review_stills","capture_selection_anchor","snap_current","save_progress","save_as","render_approved",
    "execute_batch","do_next_step"))
SCENE_TYPED_EDITS=frozenset(("camera_create","camera_set_keys","pose_set_keys","pose_adjust_keys","accupose_prepare"))
STORY_CHECK_OPS=frozenset(ICLONE_ACTIVITY_OPS)-STORY_EDIT_OPS
def observed_activity_mode(row):
    """Describe a running requested operation, not a completed change."""
    p=row.get("parameters")
    p=p if isinstance(p,dict) else {}
    if row.get("usage_kind") in ("dry_run","discovery") or p.get("dry_run") is True or p.get("batch_dry_run") is True:
        return "check"
    raw=str(row.get("tool_id") or row.get("tool") or "")
    if raw.startswith(("mcp:story:","mcp:dino:")):raw=raw.rsplit(":",1)[-1]
    if raw=="studio_tool_select":return "check"
    if raw=="storyboard_sketch_generate":
        action=p.get("action") or row.get("operation")
        return "check" if action=="inspect" else "edit" if action=="generate" else "unknown"
    if raw=="central_work_standard" and (p.get("action") or row.get("operation"))=="save_as":
        copy=p.get("project_copy")
        if not isinstance(copy,dict):return "unknown"
        return "edit" if copy.get("dry_run") is False else "check" if copy.get("dry_run",True) is True else "unknown"
    recorded=row.get("activity_mode")
    if recorded in ("check","edit","unknown"):return recorded
    if raw=="scene_command":
        edits=p.get("edits")
        if isinstance(edits,list) and edits:
            ops=[e.get("op") if isinstance(e,dict) else None for e in edits]
            if all(isinstance(op,str) and op in SCENE_TYPED_EDITS for op in ops):
                return "edit" if p.get("dry_run") is False else "check"
        if isinstance(p.get("ops"),list) and p["ops"] and not edits:return "check"
        return "unknown"
    action=p.get("action") or row.get("operation") or raw
    if raw in STORY_ACTIVITY_TOOLS and isinstance(action,str):
        if action in STORY_CHECK_OPS:return "check"
        if action in STORY_EDIT_OPS:return "edit"
    if raw in ("angelo-motion","motionbricks","motionbricks-motion") and action in ("generate","retarget","prepare_base"):return "edit"
    return "unknown"


def classify_shell_job(root,dino,exe,args,cwd=None,dry=False,help_only=False):
    """Match only verified canonical routes; return static identifiers, never argv."""
    if not isinstance(args,(list,tuple)):return {}
    args=[v if isinstance(v,str) else "" for v in args]
    root=Path(root);dino=Path(dino);cc=portable.cc5_root(root)
    path=_norm_path(exe,cwd)
    if not path:return {}
    def same(p):return path==_norm_path(str(p))
    def result(ident,op,kind="work"):
        return {"tool_id":ident,"operation":op,"usage_kind":"dry_run" if dry else "discovery" if help_only else kind}
    first=args[0] if args else ""
    if same(formframe_executable(root)):
        if first in FORMFRAME_DISCOVERY:return result("formframe","discover","discovery")
        if first in FORMFRAME_OPS:return result("formframe",first,"discovery" if first in CONTROL else "unknown" if first in ("batch","forma","start","undo") else "work")
        if first in ("submit","serve"):return result("formframe",first,"unknown")
        return result("formframe","unknown","unknown")
    rig=dino/"tools/rigfit/.venv/Scripts"
    if same(rig/"python.exe") and args[:3]==["-I","-m","rigfit.cli.main"]:
        op=args[3] if len(args)>3 else ""
        if op in ("inspect","qa","fit","plugins","presets"):return result("rigfit-cpu",op,"discovery" if op in CONTROL else "work")
        return result("rigfit-cpu","unknown","unknown")
    if same(rig/"rigfit.exe"):
        return result("rigfit-cpu",first if first in ("inspect","qa","fit","plugins","presets") else "unknown","discovery" if first in CONTROL else "work" if first in ("inspect","qa","fit") else "unknown")
    if same(cc/GP/"bin/forma.exe"):
        return result("forma-mesh","eval" if first=="eval" else "unknown","work" if first=="eval" else "unknown")
    # Python routes must match actual script paths, not arbitrary wrapper content.
    if Path(exe).name.casefold() not in ("python.exe","pythonw.exe","python","pythonw"):return {}
    i=0
    while i<len(args):
        if args[i] in ("-B","-I","-E","-s","-S","-u"):i+=1;continue
        if args[i]=="-X" and i+1<len(args):i+=2;continue
        break
    if i+2<len(args) and args[i:i+2]==["-m","mcp_server.openplugin.producer_runtime"] and _norm_path(cwd)==_norm_path(str(root)):
        op=args[i+2]
        if op in ("status","start","claim","settle","pause","resume","reconcile","cancel"):
            return result("producer-goal-control",op,"discovery")
    if i>=len(args) or args[i].startswith("-"):return {}
    script=_norm_path(args[i],cwd)
    if not script:return {}
    _,bda,_=bda_paths()
    op=args[i+1] if i+1<len(args) else ""
    if script==_norm_path(str(root/"mcp_server/server.py")) and op=="--cli":
        tool=args[i+2] if i+2<len(args) else ""
        if tool not in STORY_ACTIVITY_TOOLS:return {}
        params={}
        payload=args[i+3] if i+3<len(args) else ""
        # Never open @files: they may change after launch or contain private data.
        if payload.startswith("{") and len(payload)<=65536:
            try:
                value=json.loads(payload)
                if isinstance(value,dict):params=value
            except (ValueError,TypeError):pass
        dry=bool(dry or params.get("dry_run") is True or
                 (isinstance(params.get("batch"),dict) and params["batch"].get("dry_run",True) is not False))
        action=params.get("action")
        if tool=="central_work_standard" and action=="save_as":
            mode=observed_activity_mode({"tool":tool,"parameters":params,"usage_kind":"dry_run" if dry else ""})
            return {**result("mcp:story:"+tool,action,"dry_run" if mode=="check" else "work" if mode=="edit" else "unknown"),"activity_kind":"save","activity_mode":mode}
        if tool in ("studio_shortcuts","studio_tool_select"):return {**result("mcp:story:"+tool,"lookup","discovery"),"activity_kind":"code","activity_mode":"check"}
        if tool=="storyboard_sketch_generate":
            if not isinstance(action,str) or action not in ("inspect","generate"):action="generate" if params and "action" not in params else "unknown"
            return {**result("mcp:story:"+tool,action,"discovery" if action=="inspect" else "work" if action=="generate" else "unknown"),"activity_kind":"storyboard","activity_mode":"check" if action=="inspect" else "edit" if action=="generate" else "unknown"}
        if not isinstance(action,str) or action not in ICLONE_ACTIVITY_OPS:action=tool
        kind=observed_activity_kind({"tool":tool,"parameters":params,"operation":action})
        identity=result("mcp:story:"+tool,action,"unknown" if not params else
                        "discovery" if action in CONTROL else "work")
        mode=observed_activity_mode({**identity,"tool":tool,"parameters":params})
        return {**identity,"activity_kind":kind,"activity_mode":mode}

    if script==_norm_path(str(root/"scripts/workspace_cc5_hand_pose.py")):
        return result("cc5-hand-poses",op,"discovery" if op in ("inspect","--help","-h") else "dry_run" if op=="dry-run" else "work") if op in ("inspect","dry-run","apply","--help","-h") else {}
    if script==_norm_path(str(root/"scripts/angelo_review_preview.py")):
        return result("angelo-review-preview","help","discovery") if "--help" in args[i+1:] else result("angelo-review-preview","render_preview","work")
    if script==_norm_path(str(root/"mcp_server/rgb_mocap_tools.py")):
        rest=args[i+1:]
        if "--help" in rest or "-h" in rest or "--dry-run" in rest:
            return result("angelo-clip-motion","inspect","discovery")
        return result("angelo-clip-motion","generate","work") if "--clip" in rest and "--fbx" in rest else {}
    if script==_norm_path(str(root/"scripts/angelo_motion.py")):
        # Only the actual canonical launcher, never a similar filename or shell wrapper.
        rest=args[i+1:]
        if help_only or "-h" in rest or "--help" in rest:
            return result("angelo-motion","help","discovery")
        if "--base-from" in rest:return result("angelo-motion","prepare_base","work")
        if "--reuse" in rest:return result("angelo-motion","retarget","work")
        return result("angelo-motion","generate","work")
    if script==_norm_path(str(bda)):
        allowed=("list","connect","receive","pull","preflight","deliver","messages")
        return result("bda-anchor",op if op in allowed else "unknown","discovery" if op in ("list","messages") else "work" if op in allowed else "unknown")
    for ident,group,title,rel,cmd,note in LINKS:
        if rel.lower().endswith(".py") and script==_norm_path(str(cc/rel)) and cmd:
            return result(ident,"invoke","discovery" if op in CONTROL else "work")
    return {}

def observed_identity(row):
    """Only observed calls/jobs. Artifact evidence and plans are not invocations."""
    source=row.get("source","")
    if source not in ("dino_mcp","dino_job","dino_mcp + job","story_mcp","colab_cli"):return None
    if row.get("event")=="workspace_plan":return None
    if isinstance(row.get("tool_id"),str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}",row["tool_id"]):
        return row["tool_id"],row.get("usage_kind","unknown"),row.get("operation","unknown")
    name=row.get("tool","")
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}",name):return None
    prefix="mcp:story:" if source=="story_mcp" else "colab:" if source=="colab_cli" else "mcp:dino:"
    p=row.get("parameters") or {}
    if not isinstance(p,dict):p={}
    action=p.get("action") or p.get("operation") or ""
    if not isinstance(action,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}",action):action=""
    kind=("dry_run" if p.get("dry_run") is True else "discovery" if name in CONTROL or action in CONTROL or action in ("skill_info","plugin_capabilities","prepare_prompt")
          else "unknown" if name in ("shell","batch_execute","windows_automation","api","dom_cdp") else "work")
    return prefix+name,kind,action or name

def activity_name(row):
    if row.get("tool_id"):
        return str(row["tool_id"])+(" / "+str(row["operation"]) if row.get("operation") else "")+" · "+str(row.get("tool","shell"))
    return str(row.get("tool",""))

def usage_report(rows,catalog=(),target=None,cc5=None,plan=None,errors=()):
    """Bounded existing evidence only. No writes, no private command/output copies."""
    def match(row):
        w=row.get("scope") or {}
        if target:return (w.get("story"),w.get("part"))==tuple(target) and w.get("workflow")!="cc5"
        if cc5:return w.get("workflow")=="cc5" and (w.get("story"),w.get("actor"))==tuple(cc5)
        return True
    stats={};seen=set();linked={};times=[]
    for row in rows:
        if not match(row):continue
        key=row.get("id")
        if not isinstance(key,str) or key in seen:continue
        identity=observed_identity(row)
        if not identity:continue
        seen.add(key)
        ident,kind,op=identity
        entry=stats.setdefault(ident,{"calls":0,"work":0,"discovery":0,"dry_run":0,"unknown":0,"completed":0,"returned":0,"failed":0,"blocked":0,"pending":0,"last_at":0,"duration_ms_sum":0,"duration_samples":0,"operations":{},"recent_ids":[]})
        entry["calls"]+=1
        entry[kind if kind in ("work","discovery","dry_run","unknown") else "unknown"]+=1
        status=row.get("status")
        if status=="completed":entry["completed"]+=1
        elif status=="returned":entry["returned"]+=1
        elif status=="blocked" or status=="approval_required":entry["blocked"]+=1
        elif status in ("failed","raised","timed_out","interrupted","cancelled"):entry["failed"]+=1
        else:entry["pending"]+=1
        t=row.get("finished_at") or row.get("at")
        if type(t) in (int,float) and 0<t<1e15:
            entry["last_at"]=max(entry["last_at"],t);times.append(t)
        dt=row.get("duration_ms")
        if type(dt) in (int,float) and 0<=dt<1e12:entry["duration_ms_sum"]+=dt;entry["duration_samples"]+=1
        if isinstance(op,str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}",op):
            entry["operations"][op]=entry["operations"].get(op,0)+1
        if len(entry["recent_ids"])<5 and re.fullmatch(r"[A-Za-z0-9_.:-]{1,180}",key):entry["recent_ids"].append(key)
        w=row.get("scope") or {}
        if w.get("run_id") and w.get("task_id"):linked.setdefault((w["run_id"],w["task_id"]),{}).setdefault(ident,set()).add(kind)
    # Planned tools are resolved only by exact registered ID/title or explicit alias;
    # a plan or matching task ID alone never proves which tool executed.
    aliases={"formframe":"formframe","rigfit":"rigfit-cpu","forma":"forma-mesh","bda":"bda-anchor"}
    for c in catalog:
        ident=c.get("id","")
        if ident:
            aliases.setdefault(ident.casefold(),ident)
            aliases.setdefault(str(c.get("title","")).casefold(),ident)
    for ident in set(stats)|{c.get("id","") for c in catalog}:
        if ident.startswith(("mcp:story:","mcp:dino:")):
            short=ident.split(":")[-1].casefold()
            if short not in aliases:aliases[short]=ident
            elif aliases[short]!=ident:aliases[short]=None
    planned=[]
    if isinstance(plan,dict) and match(plan):
        run=(plan.get("scope") or {}).get("run_id")
        for task in plan.get("tasks",[]):
            if not isinstance(task,dict):continue
            tid=task.get("id")
            if not isinstance(tid,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}",tid):continue
            expected=aliases.get(str(task.get("tool","")).casefold())
            observed=linked.get((run,tid),{})
            actual=sorted(observed)
            work=sorted(k for k,v in observed.items() if "work" in v)
            state=("unresolved_expected_tool" if not expected else "matching_work_call_observed" if expected in work else
                "matching_discovery_or_unclassified_only" if expected in actual else "different_tool_observed" if actual else "no_linked_call_observed")
            planned.append({"task_id":tid,"expected_tool_id":expected,"observed_tool_ids":actual,"observed_work_tool_ids":work,"state":state})
    registered={c["id"] for c in catalog if isinstance(c.get("id"),str)}
    not_seen=sorted(registered-set(stats))
    # A source-only link is not a runnable tool; native inventory is reported, not guaranteed ready.
    routes={c["id"] for c in catalog if isinstance(c.get("id"),str) and (c.get("command") or c["id"].startswith("mcp:dino:"))}
    route_gaps=sorted(routes-set(stats))
    discovery_only=sorted(k for k,v in stats.items() if v["calls"]==v["discovery"]+v["dry_run"])
    return {"scope":{"story":target[0],"part":target[1]} if target else {"workflow":"cc5","story":cc5[0],"actor":cc5[1]} if cc5 else None,
        "sample_rows":len(rows),"observed_calls":len(seen),"first_observed_at":min(times) if times else None,"last_observed_at":max(times) if times else None,
        "tools":stats,"registered_count":len(registered),"registered_not_observed":not_seen,"route_count":len(routes),
        "routes_not_observed":route_gaps,"reference_not_observed":sorted(set(not_seen)-routes),"discovery_or_dry_only":discovery_only,"plan_tasks":planned,
        "source_errors":len(errors),"limit_note":"Bounded retained Workspace events and Dino jobs only; absent is not never used; unclassified wrappers are unknown; exit 0 is not QA."}

ROUND_CONTROL={"producer-goal-control","mcp:story:workspace_plan","mcp:dino:diagnostics"}
ROUND_READ={"resume","producer_next","prepare_prompt","status","inspect","list","get","describe","template","discover","skill_info","plugin_capabilities"}
ROUND_QA={"repair_check","review","capture_review_stills","render_check","audio_mix_probe","mesh-qa","framing-qa","shape-diff","qa","score","contact-detect"}

def goal_round_evidence(rows,goal,lease,plans=(),errors=()):
    """Exact round linkage; bounded local observations, not cloud identity or QA.

    Unknown wrappers are never promoted to specialized work. A return/exit 0
    is only tool execution. In-flight calls prevent a settled round.
    """
    target=(goal.get("story"),goal.get("part"))
    run=goal.get("run_id");prefix=lease.get("task_prefix") or "r%02d"%lease["round"]
    start=lease.get("claimed_at",0)
    def same_scope(sc):
        return isinstance(sc,dict) and sc.get("workflow")!="cc5" and (sc.get("story"),sc.get("part"))==target and sc.get("run_id")==run
    def round_task(tid):
        return isinstance(tid,str) and (tid==prefix or tid.startswith(prefix+"-"))
    def valid_time(value):
        return type(value) in (int,float) and start<=value<1e15
    found=[];seen=set();unresolved=[];active_unresolved=[];other_tasks=0
    for row in rows:
        if not isinstance(row,dict):continue
        sc=row.get("scope") or {}
        if not same_scope(sc) or not valid_time(row.get("at")):continue
        ident=observed_identity(row)
        if not ident or ident[0] in ROUND_CONTROL:continue
        # Observe any unresolved non-control call for this run, even if the
        # worker omitted/mislabelled the round task. Never replay it.
        status=row.get("status")
        rid=row.get("id")
        if not isinstance(rid,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,180}",rid) or rid in seen:continue
        seen.add(rid)
        if status in ("running","started","starting","queued","pending","approval_required","result not observed","timed_out","interrupted"):
            unresolved.append(rid)
            if status in ("running","started","starting","queued","pending","approval_required"):
                active_unresolved.append(rid)
        if not round_task(sc.get("task_id")):
            other_tasks+=1;continue
        tool,kind,op=ident
        category=("discovery" if kind in ("dry_run","discovery") or op in ROUND_READ else
                  "check" if kind=="work" and op in ROUND_QA else "work" if kind=="work" else "unknown")
        # These are actual calls, never a claim that the scene changed.
        found.append({"id":rid,"tool":tool,"operation":op,"kind":category,
                      "status":status if status in ("completed","returned","failed","raised","blocked","timed_out","interrupted","running","started","starting","queued","pending","approval_required","result not observed","cancelled") else "unknown",
                      "task_id":sc["task_id"],"shot":sc.get("shot",""),"at":row["at"]})
    found.sort(key=lambda x:x["at"])
    observed=[x for x in found if x["status"] in ("completed","returned") and x["kind"] in ("work","check")]
    # A gate can publish several shot batches. Retain earlier tasks in this
    # lease, replacing only an exact task ID with its latest declaration.
    linked_plans=[p for p in plans if isinstance(p,dict) and same_scope(p.get("scope")) and valid_time(p.get("at"))]
    linked_plans.sort(key=lambda p:p["at"])
    plan=linked_plans[-1] if linked_plans else None
    plan_tasks=[]
    if plan:
        # Reuse the same exact tool-ID matcher as Developer Health.
        by_task={t["id"]:t for p in linked_plans for t in p.get("tasks",[])
                 if isinstance(t,dict) and round_task(t.get("id"))}
        allowed=list(by_task.values())
        narrowed={**plan,"tasks":allowed}
        scope_rows=[x for x in rows if isinstance(x,dict) and same_scope(x.get("scope")) and valid_time(x.get("at")) and round_task((x.get("scope") or {}).get("task_id"))]
        plan_tasks=usage_report(scope_rows,target=target,plan=narrowed)["plan_tasks"][-40:]
        by_id={t["id"]:t for t in allowed}
        for item in plan_tasks:
            t=by_id[item["task_id"]]
            for k in ("label","reason","pass_when"):
                v=t.get(k)
                if isinstance(v,str):item[k]=v[:240]
    return {"status":"partial_source_error" if errors else "linked_tool_results" if observed else "linked_calls_only" if found else "no_linked_calls",
            "round":lease["round"],"task_prefix":prefix,"matched_calls":len(found),
            "work_or_check_returned":len(observed),"unknown_calls":sum(x["kind"]=="unknown" for x in found),
            "failed_calls":sum(x["status"] in ("failed","raised","blocked","timed_out","interrupted") for x in found),
            "other_task_calls":other_tasks,"unresolved_ids":unresolved[:24],"unresolved_count":len(unresolved),
            "active_unresolved_count":len(active_unresolved),"uncertain_history_count":len(unresolved)-len(active_unresolved),
            "calls":found[-24:],"plan_tasks":plan_tasks,"source_errors":len(errors),
            "bounded_sample":True,"dot_identity_verified":False,"qa_pass":False}

def usage_text(report,limit=25):
    scope=report.get("scope")
    out=["การใช้เครื่องมือจริง · "+("ขอบเขตที่เลือก" if scope else "รวมตัวอย่างล่าสุด (ไม่อ้างว่าเป็นงานผลิต)"),
         "พบ "+str(report["observed_calls"])+" call/job | เครื่องมือ "+str(len(report["tools"]))+
         (" | route ที่ยังไม่พบ "+str(len(report["routes_not_observed"])) if report.get("registered_count") else " | ยังไม่เทียบรายการทะเบียน"),
         "นับการตรวจ/ทำงาน แยกจาก discovery/dry-run; ผลสำเร็จคือคำสั่งจบ ไม่ใช่ QA ผ่าน"]
    for ident,v in sorted(report["tools"].items(),key=lambda x:(x[1]["calls"],x[0]),reverse=True)[:limit]:
        out.append(f"{ident}: งาน/ตรวจ {v['work']} · เรียก {v['calls']} · discovery {v['discovery']} · dry {v['dry_run']} · ไม่ทราบ {v['unknown']} · จบ {v['completed']} · คืนผล {v.get('returned',0)} · พลาด {v['failed']} · ติด {v['blocked']}")
    if report["plan_tasks"]:
        out.append("แผนเทียบการเรียกจริง (เฉพาะ Task ID ที่ผูกตรง)")
        for p in report["plan_tasks"][:30]:
            out.append(p["task_id"]+" | "+str(p["expected_tool_id"] or "ไม่พบชื่อที่ตรงทะเบียน")+" | "+p["state"]+" | "+", ".join(p["observed_tool_ids"]))
    out.append(report["limit_note"])
    return "\n".join(out)

BUILD_GROUPS = ("บ้าน / อาคาร", "พร็อพ / เฟอร์นิเจอร์", "สวน / ภูมิทัศน์", "วัสดุ / ตรวจงาน")
BUILD_SOURCES = (
    ("build-building-tools", "บ้าน / อาคาร", "Building Tools", "https://github.com/ranjian0/building_tools",
     "ขึ้นผัง พื้น ประตู หน้าต่างและหลังคา เหมาะกับบ้านหลายห้อง ตรวจรุ่นให้ตรงกับ Angelo ก่อนติดตั้ง"),
    ("build-sverchok", "บ้าน / อาคาร", "Sverchok", "https://github.com/nortikin/sverchok",
     "ทำระแนง กระเบื้อง เสา และชิ้นซ้ำแบบปรับค่าด้วยโหนด ทางเลือกเมื่อ Geometry Nodes เดิมไม่พอ"),
    ("build-sapling", "สวน / ภูมิทัศน์", "Sapling Tree Gen", "https://extensions.blender.org/add-ons/sapling-tree-gen/",
     "เริ่มจากต้นไม้ไม่กี่ต้น ปรับทรงพุ่ม กิ่ง และใบให้ตรงสภาพแวดล้อม ประหยัดกว่าติดตั้งตัวสร้างโลกทั้งระบบ"),
    ("build-infinigen", "สวน / ภูมิทัศน์", "Infinigen", "https://github.com/princeton-vl/infinigen",
     "ตัวเลือกสำหรับฉากธรรมชาติขนาดใหญ่ ไม่ใช่เครื่องมือเริ่มต้นสำหรับบ้านหรือห้องเดียว"),
    ("build-ambientcg", "วัสดุ / ตรวจงาน", "ambientCG · วัสดุ PBR", "https://ambientcg.com/",
     "หาไม้ ปูน ผ้า และพื้นผิวภายนอก เปิดแหล่งต้นทางเมื่อจำเป็น เก็บวัสดุเดิมในฉากที่ต้องต่อเนื่อง"),
)

def build_catalog_rows(root, base):
    by_id={r["id"]:r for r in base}
    rows=[]
    def add(ident, group, title, source, command, purpose, status, url=None):
        rows.append(dict(id=ident,category="Build · "+group,build_group=group,title=title,source=str(source),cwd=str(root),
                         command=command,purpose=purpose,status=status,mode="template" if command else "reference",
                         receipt=None,official_url=url))
    exe=Path(os.environ.get("ANGELO_EXE") or Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))/"Programs/Angelo/Angelo.exe")
    ready=exists(exe)
    add("build-angelo-python",BUILD_GROUPS[0],"Angelo Python · สร้างบ้าน / ห้อง / ห้าง",exe,
        f'& "{exe}" -b --factory-startup --python-exit-code 5 --python "<reviewed-house.py>" -- "<new-output.blend>"' if ready else "",
        "ทางหลัก: เขียนโครงห้องเป็นเมตร → ผนังและช่องเปิด → วัสดุ → ตรวจภาพ แล้วส่งออก .blend ใหม่ ไม่รัน Python จากโพสต์โดยตรง",
        "พบ Angelo บนเครื่อง" if ready else "ไม่พบ Angelo", "https://docs.blender.org/api/current/")
    bob=root/"scripts/workspace_bob.py"
    if bob.is_file():
        bob_binary=Path(os.environ.get("LOCALAPPDATA") or Path.home()/"AppData/Local")/"Studio Hub/Tools/Bob/bob-linux-x86_64-v0.1.10"
        add("build-bob",BUILD_GROUPS[1],"Bob 3D · สร้างโมเดล / พร็อป",bob,
            'python -B -X utf8 scripts/workspace_bob.py --app',
            "เปิดเครื่องมือเขียน Bob .pipe พร้อมตัวอย่างพร็อป ชิ้นส่วน ผนังและกระถาง สร้าง GLB เข้า Angelo โดยไม่แก้ฉากที่เปิดอยู่",
            "พบ Bob 0.1.10 · ใช้ Ubuntu/WSL" if bob_binary.is_file() else "มีหน้าเครื่องมือ · Bob runtime ยังไม่พร้อม",
            "https://github.com/Bndrwe/bob/tree/v0.1.10")
    add("build-geometry-nodes",BUILD_GROUPS[2],"Geometry Nodes · กระจายต้นไม้และของซ้ำ",exe,"",
        "ใช้โหนดใน Angelo วางต้นไม้ หญ้า หิน กระเบื้อง หรือชั้นวางซ้ำ ใช้ instance ก่อนเพื่อลดโหลดฉาก",
        "เครื่องมือใน Angelo" if ready else "ยังไม่พบ runtime", "https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/index.html")
    for ident,group,title,owner,note in (
        ("build-forma",BUILD_GROUPS[1],"Forma · พร็อพทรงแข็ง","forma-mesh","ทำโต๊ะ ชั้น กล่อง และชิ้นทรงแข็ง เริ่มด้วยคู่มือ ไม่ใช้กับผ้า"),
        ("build-prop-qa",BUILD_GROUPS[3],"FormFrame · ตรวจโมเดลและสเกล","formframe","ตรวจขนาด ผิว และขอบจากไฟล์กลุ่ม glTF/GLB ก่อนรวมฉาก"),
        ("build-bda",BUILD_GROUPS[1],"BDA · ตรวจและแก้พร็อพ","bda-anchor","ใช้กับโมเดลเฟอร์นิเจอร์และพร็อพที่มีอยู่ ตรวจขนาดและรูปทรงก่อนนำเข้า"),
        ("build-lookmatch",BUILD_GROUPS[3],"iClone Look Match · แสงต่อเนื่อง","angelo-look-match","ใช้พรีเซ็ตแสงของเรื่องเดิมใน Angelo ไม่เปลี่ยนวัสดุผิว"),
    ):
        entry=by_id.get(owner)
        if entry:
            add(ident,group,title,entry["source"],entry["command"],note,entry["status"])
    for ident,group,title,url,purpose in BUILD_SOURCES:
        add(ident,group,title,url,"",purpose,"แหล่งต้นทาง · ยังไม่ยืนยันติดตั้ง",url)
    return rows

def filter_catalog_rows(rows,query,build_on=False,build_group="ทั้งหมด"):
    if build_on:
        rows=[r for r in rows if r.get("build_group") and (build_group=="ทั้งหมด" or r["build_group"]==build_group)]
    return filtered(rows,query)

def index(root=ROOT,diagnostic=None,registry=None,dino=DINO):
    root=Path(root).resolve();cc=portable.cc5_root(root);rows=[];known=set()
    if registry is None or not registry:
        try:
            from scripts import live_workspace as w
            owner=w.load_module(root/"mcp_server/central_work_standard.py","workspace_catalog_registry")
            registry=owner._prompt_tools(root)
        except Exception:
            registry=[]
    for ident,group,title,rel,cmd,note in LINKS:
        f=cc/rel;ok=exists(f);cwd=str(f.parent if rel.startswith(GP) else cc)
        empty_source=ok and f.suffix.lower()==".py" and f.stat().st_size==0
        ok=ok and not empty_source
        if ident=="forma-mesh" and ok:cmd='"'+str(f)+'" --help' 
        if rel.startswith(GP) and cmd.startswith("python "):
            exe=cc/GP/".venv/Scripts/python.exe"
            cmd='"'+str(exe)+'" '+cmd[7:]
            ok=ok and exists(exe)
        rows.append(dict(id=ident,category=group,title=title,source=str(f),cwd=cwd,command=cmd if ok else "",
            purpose=note,status="พบไฟล์ต้นทาง" if ok else "ซอร์สว่าง · ไม่มีคำสั่ง" if empty_source else "ไม่พบไฟล์หรือ runtime",mode="template" if cmd and ok else "reference",receipt=None))
        known.add(str(f).casefold())
    # Dedicated garment engine: source presence is not live solver proof.
    angelo_exe=Path(os.environ.get("ANGELO_EXE") or Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))/"Programs/Angelo/Angelo.exe")
    ac9base=Path(os.environ.get("APPDATA") or Path.home()/"AppData/Roaming")/"Angelo/5.3/extensions/user_default/ac9_cloth_sim"
    manifest=ac9base/"blender_manifest.toml"
    version=None
    try:
        import tomllib
    except ImportError:
        try:
            import tomli as tomllib
        except ImportError:
            tomllib=None
    if tomllib is not None:
        try:
            data=tomllib.loads(manifest.read_text(encoding="utf-8"))
            if data.get("id")=="ac9_cloth_sim":version=data.get("version")
        except (OSError,ValueError,TypeError):pass
    ac9_ok=bool(version and all(exists(x) for x in (angelo_exe,ac9base/"__init__.py",ac9base/"solver/newton_vbd.py")))
    ac9_script=root/"scripts/AC9.py"
    ac9_ok=ac9_ok and exists(ac9_script) and exists(cc/"tools/ai_cc5.py")
    rows.append(dict(id="ac9-cloth",category="เสื้อผ้า",title="AC9",
        source=str(ac9_script),cwd=str(root),command="python scripts/AC9.py next" if ac9_ok else "",
        purpose="สร้างชุดใหม่ · ออกแบบ แกะแพตเทิร์น นำตัวเข้า Angelo, AC9 Cloth Sim "+str(version or "?")+" เย็บ ฟิตวงแขน รักแร้ ตะเข็บ ปก สาบ UV Texture ผ้า ส่งกลับ CC5 และตรวจหลายท่า ผ่าน scripts/AC9.py checklist, init, --label LABEL start N, run, angelo, capture, audit, done พร้อมหลักฐาน ใบงานจริงอยู่ใน Preview ดูสถานะบนสตูบี้ "
        "เสื้อแพตเทิร์นใหม่ AI วัดและตรวจเอง ปกคอบัวแยกชั้นซ้ายขวา เย็บเฉพาะแนวคอ ผิวเรียบขอบมนไม่เป็นเหลี่ยม ใช้ shirt_finish ตาม GARMENT_CREATION.md กำหนดระยะข้างตั้งแต่ชายถึงรักแร้ ปก สาบกระดุม ชายเสื้อ และปลายแขนหนากว่าผ้าหลักตามแบบ ตรวจท่ายืนแขนลงก่อนผ่าน wear. "
        "ใช้ Preview/garment next ของ Ai-cc5 เป็นเจ้าของขั้น แล้วเรียก AC9 ใน Angelo โดยตรง ตรวจว่าเปิดส่วนเสริมและ solver ใช้งานได้ก่อนเริ่ม ไม่สลับไป Blender แยก. ตรวจ pose/body/pattern/fit/readback ก่อนผ่าน. ไม่ย้าย AC9 ไป Forma หรือใช้ BDA/Blender 5.3 แทน.",
        status="พบ AC9 และ Angelo runtime" if ac9_ok else "ไม่พบ AC9 runtime ครบ" if tomllib is not None else "AC9 manifest parser unavailable in this Python",mode="template" if ac9_ok else "reference",receipt=None))

    # Existing installed upstream BDA; do not create another runner/queue.
    bda_root,bda_cli,bda_verify=bda_paths()
    bda_ok=bda_ready()
    rows.append(dict(id="bda-anchor",category="Blender / Mesh",title="BDA · Blender Design Anchor",source=str(bda_cli),
        cwd=str(root),command=('python -B -X utf8 "'+str(bda_cli)+'" list') if bda_ok else "",
        purpose=bda_prompt(),status="พบ CLI และ Add-on ต้นทาง" if bda_ok else "ไม่พบไฟล์หรือ runtime",
        mode="template" if bda_ok else "reference",receipt=None))
    rows.append(rigfit_row())
    try:
        from . import ac9_partfit_contact
    except ImportError:
        import ac9_partfit_contact
    rows.append(ac9_partfit_contact.catalog(root))
    try:
        from . import workspace_cc5_hand_pose
    except ImportError:
        import workspace_cc5_hand_pose
    rows.append(workspace_cc5_hand_pose.catalog(root))
    if exists(root/"scripts/workspace_astra_assets.py"):
        try:
            from . import workspace_astra_assets
        except ImportError:
            import workspace_astra_assets
        rows.append(workspace_astra_assets.catalog(root))
    hair=Path(os.environ.get("LOCALAPPDATA") or Path.home()/"AppData/Local")/"Studio Hub/Tools/SAFE-Hair"
    check=hair/"SAFE-Hair-check.cmd"
    if check.is_file():
        report=hair/"tool.json"
        model_ok=report.is_file() and all((hair/"models"/n).is_file() for n in ("safehair_hair20k.pt","curl_bank.npz"))
        head=(hair/"assets/usc_template.npz").is_file()
        rows.append(dict(id="safe-hair-image",category="ทรงผม / 3D",title="SAFE-Hair · รูปเดียวเป็นเส้นผม 3D",
                         source=str(hair/"เริ่มที่นี่-SAFE-Hair.md"),cwd=str(hair),
                         command='"'+str(check)+'"', mode="template",receipt=None,
                         official_url="https://github.com/SAFE-Hair/Code",
                         status=("มีไฟล์ต้นทาง · ยังต้องตรวจ runtime" if model_ok and head else
                                 "โมเดลพร้อม · ยังขาด USC template" if model_ok else "อยู่ในโฟลเดอร์ Tools · ยังตรวจโมเดลไม่ครบ"),
                         purpose="เริ่มด้วยคำสั่งตรวจเครื่องก่อน SAFE-Hair ใช้ภาพที่เห็นทรงผม ไม่ต้องมีเมชทรงผม ผลเป็นเส้น 3D; ไม่แก้ UV หน้า และไม่ได้เข้า CC5 ตรง ๆ โมเดลเผยแพร่มีเงื่อนไขไม่ใช้เชิงพาณิชย์"))

    trellis=root/"scripts/workspace_trellis2.py"
    if trellis.is_file():
        rows.append(dict(id="stablegen-trellis2",category="3D จากภาพ",title="TRELLIS.2 · รูปเดียวเป็นเมช (StableGen)",
                         source=str(trellis),cwd=str(root),
                         command='python scripts/workspace_trellis2.py --image "<รูปหน้าตรง>" --start-local',
                         mode="template",receipt=None,status="ใช้โมเดล StableGen ที่มีบนเครื่อง ไม่ส่งรูปขึ้นเว็บ",
                         official_url="https://github.com/microsoft/TRELLIS.2",
                         purpose="รัน ComfyUI เดิมที่ 127.0.0.1 บันทึก GLB และ receipt; สตูบี้แสดงชื่อขั้นและเปอร์เซ็นต์จากข้อมูลจริงของขั้นนั้น ไม่เซฟทับ CC5 หรือ Angelo"))
    memory=root/"scripts/workspace_shot_memory.py"
    if memory.is_file():
        rows.append(dict(id="studio-shot-memory",category="งาน / โน้ต",title="Memory · Shot List",
                         source=str(memory),cwd=str(root),
                         command='python scripts/workspace_shot_memory.py list --story "<เรื่อง>"',
                         mode="template",receipt=None,status="ใช้ฐานข้อมูลเดียวกับแถบ Memory",
                         purpose='อ่านโน้ตตามเรื่อง/ท่อน/ช็อต; ใช้ add --story "<เรื่อง>" --shot "<ช็อต>" --note "<โน้ตสั้น>" เพื่อบันทึกเฉพาะที่ผู้ใช้ขอจด ไม่แก้ฉาก ไม่ซิงก์แชต'))
    rows.append(formframe_row(root))
    enhance=hub_assets(root,"AI Video Enhance")/"video_ui.py"
    rows.append(dict(id="ai-video-enhance",category="แสง / สี",title="AI Video Enhance · SkinContrast + Detail",
        source=str(enhance),cwd=str(enhance.parent),command="",purpose="กด AI Video Enhance ด้านบนเพื่อเพิ่มรายละเอียดใบหน้า ผม และลดกะพริบ",
        status="พร้อมเปิด" if exists(enhance) else "ไม่พบเครื่องมือ",mode="reference",receipt=None))
    unreal_folder=hub_assets(root,"Unreal Preset")
    for key,title,script,summary in (
        ("unreal-preset-lumen","Unreal Preset · Lumen · โทนหลัก","Lumen-C01.py","วิดีโอต้นฉบับ 1080p30 · แสงจันทร์ C01 • ค่าไฟ กล้องและ MRQ ใน Lumen-C01.json"),
        ("unreal-preset-iclone","Unreal Preset · iClone Match · ทดลอง","iClone-Match-Daylight.py","ภาพนิ่งทดสอบโทนกลางแจ้งของทีม แยกจากไฟล์หลัก")):
        entry=unreal_folder/script
        rows.append(dict(id=key,category="แสง / สี",title=title,source=str(entry),cwd=str(unreal_folder),command="",
            purpose=summary+" • กด Unreal Preset ด้านบนเพื่อดูตัวอย่างและคัดลอกคำสั่งโทนกล้อง",
            status="พร้อมเปิด" if exists(entry) else "ไม่พบพรีเซ็ต",mode="reference",receipt=None))
    look_match=root/"scripts/angelo_lights_clone_iclone.py"
    look_ok=exists(look_match)
    rows.append(dict(id="angelo-look-match",category="แสง / สี",title="iClone Look Match",
        source=str(look_match),cwd=str(root),command=(r'& "$env:LOCALAPPDATA\Programs\Angelo\Angelo.exe" -b "<target.blend>" --python-exit-code 5 --python scripts/angelo_lights_clone_iclone.py -- --preset-blend "<lights-only.blend>" --preset-scene "<exact preset>" --target-scene "<exact scene>"') if look_ok else "",
        purpose="Angelo: ตรวจหรือใช้พรีเซ็ตแสงและโทนแบบ iClone โดยไม่แก้ texture ผิว ไม่เปิด iClone และไม่เรนเดอร์. คำสั่งตัวอย่างเป็น inspect; ให้เพิ่ม --apply --output <new.blend> เมื่อตกลงใช้จริง. ถ้ามีไฟเดิมต้องระบุ --mute-existing โดยชัดเจน และไม่แตะไฟที่ใช้ร่วมฉากอื่น.",
        status="พบเครื่องมือ · ตรวจฉากก่อนใช้" if look_ok else "ไม่พบสคริปต์",mode="template" if look_ok else "reference",receipt=None))
    anatomy=root/"scripts/angelo_anatomy_check.py"
    anatomy_ok=exists(anatomy)
    rows.append(dict(id="angelo-anatomy-check",category="Motion",title="Anatomy Check · Angelo",
        source=str(anatomy),cwd=str(root),
        command=(r'& "$env:LOCALAPPDATA\Programs\Angelo\Angelo.exe" -b "<scene.blend>" --python-exit-code 5 --python scripts/angelo_anatomy_check.py -- --report "<new-report.json>"') if anatomy_ok else "",
        purpose="ตรวจข้อมือ นิ้ว และเท้าทุกเฟรม. ถ้าฉากเปิด Contact QA จะตรวจมือทะลุโต๊ะ ฝ่าเท้าวางไม่เต็ม แนวเข่า–ข้อเท้า และปลายเท้าแบะบนพื้นผิวที่ระบุ โดยพรีวิวรายงานและเรนเดอร์จริงหยุดเมื่อการตรวจที่เปิดไว้ไม่ผ่าน. มือว่างเลือกท่าพักหลัง retarget ได้ในเครื่องมือเดิม.",
        status="พบตัวตรวจ · ไม่แก้ไฟล์ฉาก" if anatomy_ok else "ไม่พบสคริปต์",mode="template" if anatomy_ok else "reference",receipt=None))
    speech=root/"scripts/angelo_rig_speech_test.py"
    if exists(speech):rows.append(dict(id="angelo-rig-speech",category="Motion",title="Angelo · Baramee 3D speech rig test",
        source=str(speech),cwd=str(root),command=r'& "$env:LOCALAPPDATA\Programs\Angelo\Angelo.exe" -b --factory-startup --disable-autoexec --python-exit-code 5 -P scripts/angelo_rig_speech_test.py -- "<Baramee source.blend>" "<new study folder>" "<resume.json>"',
        purpose="ทดสอบบารมีเฉพาะบทแรก C02 ดำตับเป็ด ท่อน 1 แยกจากตัวจริง ตรวจริกและบทก่อนใช้ ต้องมี build.flag ในโฟลเดอร์ว่างเพื่อสร้างไฟล์และภาพเคลื่อนไหว ไม่ทับ blend",
        status="แบบฝึกริก 3D แยกจากงานจริง",mode="template",receipt=None))
    plate=root/"scripts/angelo_plate_acting.py"
    if exists(plate):rows.append(dict(id="angelo-plate-acting",category="Motion",title="Angelo · single-view acting test",
        source=str(plate),cwd=str(root),command=r'& "$env:LOCALAPPDATA\Programs\Angelo\Angelo.exe" -b --factory-startup --disable-autoexec --python-exit-code 5 -P scripts/angelo_plate_acting.py -- "<shot.json>"',
        purpose="ทดสอบหัวและคอจากภาพตรวจเดิม ใช้เส้นขอบและคีย์ใน shot.json พร้อม WAV ตรงท่อน ต้องมีโฟลเดอร์แยก ไม่ทับ Listening.blend",
        status="ทดสอบภาพมุมเดียว",mode="template",receipt=None))
    timing=root/"scripts/angelo_board_timing.py"
    rows.append(dict(id="angelo-board-timing",category="กล้อง / QA",title="Storyboard Timing · Angelo",
        source=str(timing),cwd=str(root),
        command=r'& "$env:LOCALAPPDATA\Programs\Angelo\Angelo.exe" -b --factory-startup --app-template Video_Editing --disable-autoexec --python-exit-code 5 -P scripts/angelo_board_timing.py -- "<resume.json>" "<new.blend>" "<run_id>"',
        purpose="วางภาพตรวจ iClone กับ WAV ตามบอร์ด 60 fps ในโฟลเดอร์บอร์ดเดิม ตรวจเฟรมและเสียงหลังเปิดกลับ ไม่ทับไฟล์หรืออนุมัติ QA",
        status="พร้อมตรวจจังหวะ" if exists(timing) else "ไม่พบสคริปต์",mode="template",receipt=None))
    camera=root/"scripts/angelo_camera_check.py"
    camera_ok=exists(camera)
    rows.append(dict(id="angelo-camera-check",category="กล้อง / QA",title="Camera Check · Angelo",
        source=str(camera),cwd=str(root),
        command=(r'& "$env:LOCALAPPDATA\Programs\Angelo\Angelo.exe" -b "<scene.blend>" --disable-autoexec --python-exit-code 5 --python scripts/angelo_camera_check.py -- --scene "<shot scene>" --max-lens 100') if camera_ok else "",
        purpose="ตรวจกล้องทุกเฟรม: จำนวนกล้อง จุดตัด เลนส์ กล้องกระชาก และจุดหัวตัวละครเมื่อระบุ actor. แสดงผลจริงใน Activity แม้เรียกตรงจาก Python. ตรวจภาพจากพรีวิวแยก.",
        status="ตัวตรวจกล้อง · ไม่แก้ฉาก" if camera_ok else "ไม่พบสคริปต์",mode="template" if camera_ok else "reference",receipt=None))
    mixamo=root/"scripts/mixamo_library.py"
    if exists(mixamo):
        rows.append(dict(id="mixamo-library",category="Motion",title="Mixamo · ค้นหาและดาวน์โหลดโมชั่น FBX",
            source=str(mixamo),cwd=str(root),mode="template",receipt=None,
            command='python scripts/mixamo_library.py search --query "<motion>"',
            purpose="ใช้ Chrome โปรไฟล์ Colab เข้าระบบและค้นหาท่า Mixamo เลือกชื่อท่าเต็มก่อนดาวน์โหลด FBX แบบไม่มีผิว 30 FPS ตรวจไฟล์ใหม่ใน Downloads",
            status="พบสคริปต์ · ต้องมีโปรไฟล์ Chrome ของ Colab"))
    hand=root/"scripts/angelo_native_hand_contact.py"
    if exists(hand):
        rows.append(dict(id="angelo-hand-contact",category="Motion",title="Hand Contact · Angelo",
            source=str(hand),cwd=str(root),mode="template",receipt=None,
            command=r'& "$env:LOCALAPPDATA\Programs\Angelo\Angelo.exe" -b --python-exit-code 5 --python scripts/angelo_native_hand_contact.py -- --help',
            purpose="ตรวจและจัดมือจับพร็อพจริงด้วย native solver ระบุ rig, body, prop, ข้างและเฟรมให้ตรง ตรวจผลสองมุม ท่าทดลองเดี่ยวไม่ยืนยันทั้งคลิป หยุดถ้า solver ปฏิเสธ",
            status="พบสคริปต์ · ตรวจ runtime และขอบเขตก่อนใช้"))
    rgb=root/"mcp_server/rgb_mocap_tools.py"
    rgb_ok=exists(rgb)
    rows.append(dict(id="angelo-clip-motion",category="Angelo",title="คลิปวิดีโอ → โมชั่น · ExMR",
        source=str(rgb),cwd=str(root),
        command='python -B -X utf8 mcp_server/rgb_mocap_tools.py --clip "<existing-video>" --fbx "<new-motion.fbx>" --dry-run' if rgb_ok else "",
        purpose="เลือกคลิปคนเดียวที่เห็นตัวและมือ ใช้กล้องนิ่ง ผ่าน Tools → Angelo · คลิปวิดีโอ → โมชั่น ส่งออก FBX ไม่แก้ฉาก ไม่มีเครดิต ไม่ดาวน์โหลดโมเดล. CLI เริ่มด้วย dry-run; ตัด --dry-run เมื่อพร้อมรันจริง.",
        status="ใช้ RGB MoCap / ExMR ที่ติดตั้งไว้" if rgb_ok else "ไม่พบตัวเชื่อม RGB MoCap",
        mode="template" if rgb_ok else "reference",receipt=None))
    review_runner=root/"scripts/angelo_review_preview.py"
    review_ok=exists(review_runner)
    rows.append(dict(id="angelo-review-preview",category="Angelo",title="ทำวิดีโอพรีวิวสำหรับตรวจ",
        source=str(review_runner),cwd=str(root),
        command='python -B -X utf8 scripts/angelo_review_preview.py --blend "<selected.blend>" --output "<new-preview.mp4>"' if review_ok else "",
        purpose="พรีวิว Workbench สีเรียบ 480p ไม่โหลด texture สำหรับตรวจโมชั่นและกล้อง; ไม่เปลี่ยนฉาก ไม่ใช่ไฟล์เรนเดอร์จริง และไม่แก้ไฟล์ต้นฉบับ",
        status="พรีวิวในเครื่อง · ไม่เสียเครดิต" if review_ok else "ไม่พบตัวเรนเดอร์พรีวิว",
        mode="template" if review_ok else "reference",receipt=None))
    renderer=root/"scripts/angelo_render.py"
    rows.append(dict(id="angelo-render",category="Render",title="Angelo Render • AI / EEVEE V4",
        source=str(renderer),cwd=str(root),command='python -B -X utf8 mcp_server/server.py --cli angelo_render '+json.dumps({"story":"<story>","part":1,"action":"inspect"},ensure_ascii=False).__repr__(),
        purpose="AI เรียก angelo_render โดยตรง: inspect → bind เฉพาะไฟล์ที่ตรวจแล้ว → start พร้อม user_said ตามคำสั่งจริง → status ด้วย job_id จนได้ output หรือ cancel ด้วย job_id. 1080p30 EEVEE 8 samples ใช้แสงในฉาก ไม่เช่า L4.",
        status="Local Angelo MCP / CLI" if exists(renderer) else "Source missing",mode="template",receipt=None))
    code_motion=root/"scripts/code_motion.py"
    if exists(code_motion):
        rows.append(dict(id="code-motion",category="Motion",title="โมชั่นโค้ด · Code Motion",
            source=str(code_motion),cwd=str(root),mode="template",receipt=None,
            command='python -B -X utf8 scripts/code_motion.py --rig "<ตัวละคร CC.blend>" --cues "เดิน 4, วิ่ง 6, เดิน 2, หันขวา 90, นั่ง, ยืน 1.5" --out "<โฟลเดอร์ใหม่>"',
            purpose="สั่งเป็นคำไทย ได้โมชั่นเดิน วิ่ง หยุด ถอย ก้าวข้าง หัน มอง นั่ง ลุก บนกระดูก CC ใน Angelo คำนวณรอยเท้าและการถ่ายน้ำหนักเอง ได้ motion.blend กับ preview.mp4 ไม่ใช้เน็ต ไม่เสียเครดิต ไม่ทับไฟล์เดิม ดูคำสั่งด้วย --help ยังไม่ทำท่าจับของ กอด เต้น หรือผ้าพลิ้ว",
            status="ทดสอบกับแสงจันทร์บนพื้นเรียบแล้ว · ยังไม่เคยใช้ในฉากจริง"))
    angelo=root/"scripts/angelo_motion.py"
    angelo_ok=exists(angelo) and angelo.stat().st_size>0
    rows.append(dict(id="angelo-motion",category="Motion",title="Angelo / Kimodo Motion",
        source=str(angelo),cwd=str(root),command=('python -B -X utf8 "'+str(angelo)+'" --help') if angelo_ok else "",
        purpose="Existing local motion generation and CC retargeting. Read --help first; prompt, --seconds, --rig, --reuse and --out require actual inputs. Output FBX, blend and receipt; no automatic iClone import or QA pass. Use --reuse for an existing generation when suitable. Attach actual story/part/shot in Dino metadata.workspace; disclose only reviewed non-sensitive command/output. Source discovery does not verify installed inference runtime or authorize generation.",
        status="Source found; inspect runtime before generation" if angelo_ok else "Source missing",mode="template" if angelo_ok else "reference",receipt=None))
    rows.extend(build_catalog_rows(root, rows))
    # Live viewport QA; registration is discovery only and does not run a capture.
    pose_views = root / "scripts" / "ic8_capture_pose_views.ps1"
    pose_ready = exists(pose_views) and pose_views.stat().st_size > 0
    rows.append(dict(
        id="mcp:story:iclone-pose-views", category="MCP Story", title="ตรวจท่า 5 มุม · iClone",
        source=str(pose_views), cwd=str(root),
        command=(f'pwsh -NoProfile -File "{pose_views}" -CenterX <X_ซม.> -CenterY <Y_ซม.>') if pose_ready else "",
        status="ทดลองถ่ายจริง 5 มุม · ต้องเตรียมกล้อง QA" if pose_ready else "ไม่พบสคริปต์",
        mode="template" if pose_ready else "reference", receipt=None,
        purpose=(
            "ภาพตรวจหนึ่งเฟรมจาก viewport จริง: หน้า ซ้าย ขวา บน และหลังเฉียง รวม PNG ใบเดียว ไม่ใช่ผลตรวจเมชหรือ playback. "
            "ใน iClone ใช้ Minimal และกล้องชั่วคราว Linear ชื่อ QA_Pose_Multiview ที่เลือกและกำลังดูอยู่ ไม่อยู่ใน Switch. "
            "เปิด Transform ให้ตรงโปรไฟล์จอหนึ่ง 1920×1080 (Move y=348, Rotate y=403; ระบุ -MoveRow/-RotateRow หากจัดแผงต่าง). "
            "ใช้ตำแหน่งจุดตรวจจริงผ่าน Selection Anchor แล้วแทน CenterX/Y เป็นซม.; -FloorZ หากพื้นไม่ใช่ 0. "
            "ใช้ -Preflight เพื่อตรวจชื่อกล้อง/เฟรมโดยไม่ถ่าย; -Describe แสดงวิธีใช้โดยไม่แตะฉาก. "
            "ถ่ายที่เฟรมปัจจุบัน หรือระบุ -FrameNumber; ระบุ -OutputPath เป็น PNG ใหม่หรือใช้ที่ระบบสร้างให้. "
            "คืน Switch และลบเฉพาะกล้อง QA ที่สร้างหลังตรวจ ไม่เซฟ production camera วัสดุ หรือคีย์. การ์ดนี้ไม่สั่งรันอัตโนมัติ."
        ),
    ))
    # Retired garment Forma helper stays on disk, but is excluded from active discovery.
    known.add(str(cc/GP/"qa_sheet.py").casefold())
    # New tools in canonical directories are discoverable without import or execution.
    for base,category in [(cc/GP,"Python เสื้อผ้า"),(cc/GP/"blender","Blender native"),(cc/GP/"cc5","CC5 native เสื้อผ้า"),(cc/B,"CC5 native"),(cc/"tools","Python CC5")]:
        for f in sorted(base.glob("*.py")):
            if str(f).casefold() in known or f.name.startswith("_") or re.search(r"(?i)(test_|backup|archive|old_|legacy|scratch|tmp_|experiment)",f.name) or not exists(f):continue
            try:
                if not 0<f.stat().st_size<=700000:continue
                tree=ast.parse(f.read_text(encoding="utf-8-sig"))
                funcs=[n.name for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and not n.name.startswith("_")]
            except (OSError,UnicodeError,SyntaxError):continue
            known.add(str(f).casefold())
            rows.append(dict(id="source:"+f.relative_to(cc).as_posix(),category=category,title=f.stem,source=str(f),cwd=str(f.parent),command="",
                purpose="พบซอร์สปัจจุบัน; ตรวจ route/คู่มือก่อนใช้. API: "+", ".join(funcs[:12]),status="พบซอร์ส · ยังไม่รับรองคำสั่ง",mode="reference",receipt=None))
    for name in (diagnostic or {}).get("tools",[]):
        if isinstance(name,str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}",name):
            rows.append(dict(id="mcp:dino:"+name,category="MCP Dino",title=name,source="Dino inventory",cwd="",command="",
                purpose="ค้น schema และสิทธิ์ของ client จริงก่อนใช้",status="พบจาก diagnostics",mode="reference",receipt=None))
    runtime=Path(sys.executable)
    server=root/"mcp_server/server.py"
    cli_ok=exists(runtime) and exists(server)
    for r in registry or []:
        if not isinstance(r,dict):continue
        name=r.get("tool") or r.get("name")
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,119}",name):continue
        legacy="legacy compatibility" in str(r.get("route","")) or name in {"log","status","steps","rules","do_next_step","use_part","new_story","set_range","approve","clean_temp_files"}
        sig=str(r.get("signature") or name+" (ค้น schema จริง)")
        desc=str(r.get("description") or r.get("help") or "")
        purpose=sig+"\n"+desc+"\n"+str(r.get("route") or "ทะเบียนซอร์ส; ตรวจ runtime")
        command=""
        if cli_ok and not legacy:
            prefix='"'+str(runtime)+'" -B -X utf8 mcp_server/server.py --cli '+name
            if name in ("skill_info","plugin_capabilities","version"):
                command=prefix
            elif name=="studio_tool_select":
                command=prefix+' "@<reviewed-scope-args.json>"'
                purpose+="\nRead-only task discovery: task, app=iclone/cc5/both, limit. No dispatch or live QA."
            elif name=="studio_shortcuts":
                command=prefix+' "@<reviewed-scope-args.json>"'
                purpose+="\nRead-only: app=iclone8/cc5/both; query, context, limit, offset. No key dispatch. Native-first, no guard bypass."
            elif name=="storyboard_sketch_generate":
                command=prefix+' "@<reviewed-scope-args.json>"'
                purpose+="\nUse exact story, integer part, optional shot, action=inspect or generate. Local abstract plan-only diagrams, no live writes or credits."
            elif name in ("central_work_standard","scene_command","rgb_mocap"):
                command=prefix+' "@<reviewed-scope-args.json>"'
                purpose+="\nJSON: กำหนด scope จริง; เริ่ม inspect/status หรือ dry_run=true ตาม schema และ gate. ตัวอย่างไม่อนุญาต write."
        rows.append(dict(id="mcp:story:"+name,category="MCP Story",title=name,source=str(server),cwd=str(root),command=command,
            purpose=purpose,status="legacy · ไม่ใช่ทางผลิต" if legacy else "ทะเบียนซอร์ส · ตรวจ runtime ก่อนใช้",mode="template" if command else "reference",receipt=None))
        if name == "central_work_standard" and not legacy:
            merge_source = root/"mcp_server/openplugin/live_standard.py"
            merge_command = command if merge_source.is_file() else ""
            rows.append(dict(id="mcp:story:selection-anchor", category="MCP Story",
                title="Selection Anchor · จับจุดจากของที่เลือกใน iClone", source=str(merge_source),
                cwd=str(root), command=merge_command, mode="template" if merge_command else "reference",
                status="อ่านอย่างเดียว · พิกัดแกนโลกเป็นซม.", receipt=None,
                purpose=(
                    'เลือกวัตถุหนึ่งชิ้นใน iClone แล้วกดปุ่มใน Tools หรือเรียก central_work_standard '
                    'ด้วย action=capture_selection_anchor และเรื่อง/ท่อนจริง. อ่านตำแหน่งจุดกำเนิดของวัตถุ '
                    'ไม่ใช่จุดบนผิว. ตรวจชื่อโปรเจกต์ รหัสวัตถุ เฟรม และตำแหน่งใหม่ก่อนใช้ลงแผน '
                    'native_stage.placements หรือ look_at_cm ของกล้อง. การจับจุดไม่แก้ฉาก.'
                )))
            rows.append(dict(id="mcp:story:merge-scene", category="MCP Story",
                title="Merge Scene · รวมฉาก iClone", source=str(merge_source), cwd=str(root),
                command=merge_command, mode="template" if merge_command else "reference", receipt=None,
                status="ใช้ใบงานกลาง · ตรวจ watcher ก่อนเรียก",
                purpose=(
                    'เรียก central_work_standard: {"story":"<เรื่อง>","part":1,"action":"open_location_merge",'
                    '"location":"<ฉากที่ระบุในบอร์ด>","workspace":{"run_id":"<run>","task_id":"<task>","reason":"รวมฉากตามบอร์ด"}}\n'
                    "เริ่ม inspect_location_sources และตรวจรายชื่อวัตถุจากฉากต้นทางก่อน "
                    "ใช้ไฟล์งานหลักที่เซฟแล้ว เปิด Merge Project ผ่านใบงาน และเลือกไฟล์ต้นทางกับวัตถุในหน้าต่าง iClone ได้ "
                    "ถ้าลงชื่อจริงใน native_location_objects เครื่องมือเดิมจะคัดเฉพาะชื่อนั้นหลังเลือกไฟล์ "
                    "ตรวจผลจริงด้วย inspect_location_sources หลังปิดหน้าต่าง Merge แล้ว "
                    "ใช้ stage_location เมื่อมีตำแหน่งและรหัสพร็อพจากฉากจริง\n"
                    "ส่ง workspace กับคำสั่ง Story Tools และ metadata.workspace ของ Dino Shell "
                    "เพื่อแสดงคำสั่งกับผลใน Studio Hub ตามที่ Engine รองรับ; สถานะเริ่ม Merge ยังไม่ใช่ผลตรวจผ่าน."
                )))
            rows.append(dict(id="mcp:story:actor-placement", category="MCP Story",
                title="Actor Placement · วางและย้ายตัวละคร", source=str(merge_source), cwd=str(root),
                command=merge_command, mode="template" if merge_command else "reference", receipt=None,
                status="Python native · ใช้ตำแหน่งที่วัดและลงในบอร์ด",
                purpose=(
                    "ใช้ central_work_standard(action=prepare_cast) วางนักแสดงชุดแรกจาก native_stage.placements "
                    "ระบุ position_cm [X,Y,Z] และ yaw_deg จากการวัดฉากจริง. "
                    "ใช้ sync_actor_location กับ Shot ID จริงเพื่อย้ายคนเข้าตำแหน่งของสถานที่ใน native_stage.location_placements ที่ต้นช็อต "
                    "คำสั่ง sync ข้ามคนที่อยู่ในตำแหน่ง XY แล้ว จึงไม่ใช่เครื่องมือขยับ Z อย่างเดียว. "
                    "ใส่ workspace run_id/task_id และตรวจตำแหน่ง ท่า เท้า และรอยต่อจากภาพจริงก่อนบันทึกผ่าน."
                )))
        if name == "scene_command" and not legacy:
            for ident,title,purpose_text in (
                ("actor-pose", "Actor Pose · แก้ท่าด้วย Python",
                 "อ่าน actor_rig และ pose_controls แล้วใช้ pose_adjust_keys สำหรับแกนกระดูกเฉพาะช็อต "
                 "วางแผน dry_run และตรวจ plan_token ก่อนลงคีย์; แกนกระดูกเป็น local ไม่ใช่ตำแหน่งโลก."),
                ("camera-motion", "Camera Motion · ขยับกล้องด้วย Python",
                 "อ่าน cameras, camera_keys และ camera_lens แล้วใช้ camera_create หรือ camera_set_keys "
                 "ตามเฟรมและค่า cm/mm ในแผน. ทำ dry run ก่อนลงคีย์ กล้องและโมชั่นเป็นคนละ batch."),
            ):
                rows.append(dict(id="mcp:story:"+ident, category="MCP Story", title=title,
                    source=str(root/"mcp_server/openplugin/story_command_bridge.py"), cwd=str(root),
                    command=command, mode="template" if command else "reference", receipt=None,
                    status="Python native · ใบงานกลางและ dry run",
                    purpose=purpose_text+" ใส่ workflow เรื่อง/ท่อน/ช็อต และ workspace run_id/task_id; ตรวจ repair_check หลังแก้."))

    # One public pattern workflow. Keep shared UV, repair and QA utilities independent.
    internal={"cc5-create","underarm-fit","shirt-finish","collar-pull","detail-design",
              "source:cc5_plugin/CC5Bridge/open_garment_pattern_in_blender.py",
              "source:tools/garment_pipeline/cc5/capture_shirt_fit.py"}
    if exists(ac9_script):
        rows=[r for r in rows if r["id"] not in internal]
    # Real historical execution only; never display full argv/output or claim QA pass.
    try:
        db=Path(dino)/"state.sqlite3"
        paths={str(Path(r["source"])).casefold():r for r in rows if r["mode"]=="template" and r["source"].lower().endswith(".py")}
        sql="""SELECT id,state,json_extract(payload,'$.exit_code'),json_extract(payload,'$.argv[0]'),json_extract(payload,'$.argv[1]'),json_extract(payload,'$.argv[2]'),json_extract(payload,'$.cwd') FROM jobs ORDER BY rowid DESC LIMIT 400"""
        with sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True,timeout=.2) as con:
            for jid,state,code,ex,one,two,cwd in con.execute(sql):
                if state!="finished" or code!=0 or not isinstance(ex,str) or "python" not in Path(ex).name.lower():continue
                script=two if one=="-B" else one
                if not isinstance(script,str) or not script.lower().endswith(".py"):continue
                x=Path(script)
                if not x.is_absolute():
                    if not isinstance(cwd,str):continue
                    x=Path(cwd)/x
                row=paths.get(str(x.resolve()).casefold())
                if row is not None and row["receipt"] is None:
                    row["receipt"]={"job_id":jid,"exit_code":0,"note":"historical invocation; not current source or QA proof"}
                    row["status"]="พบไฟล์ · เคยรัน exit 0"
    except (OSError,ValueError,sqlite3.Error):pass
    return portable.augment(list({r["id"]:r for r in rows}.values()),root,dino)
def filtered(rows,query):
    if query.strip().casefold() in ("ac9","a2","ac9-cloth"):
        return [r for r in rows if r["id"]=="ac9-cloth"]
    return [r for r in rows if all(x in " ".join(str(r[k]) for k in ("id","category","title","source","purpose")).casefold() for x in query.casefold().split())]
def portable_text(root,text):
    # Use the same pure formatter as prepare_prompt; no new configuration or runner.
    import importlib.util
    source=ROOT/"mcp_server/central_work_standard.py"
    spec=importlib.util.spec_from_file_location("workspace_portable_owner",source)
    owner=importlib.util.module_from_spec(spec);spec.loader.exec_module(owner)
    return owner.portable_prompt_text(root,text)


def workspace_call_metadata(mode,selected):
    """Copyable call metadata for the existing client; labels only, no permission.
    Do not guess missing scope or automatically disclose private argv/output.
    """
    if mode=="CC5":
        fields={k:selected.get(k) for k in ("story","actor","step")}
        if not all(isinstance(v,str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",v) for v in fields.values()):return {}
        scope={"workflow":"cc5",**fields}
    else:
        story=selected.get("story");part=selected.get("part")
        if isinstance(part,str) and part.isascii() and part.isdigit() and len(part)<=6:part=int(part)
        if not isinstance(story,str) or not 0<len(story)<=128 or any(c in story for c in '/\\\\:*?"<>|\\x00') or type(part) is not int or part<1:return {}
        scope={"workflow":"iclone","story":story,"part":part}
        shot=selected.get("shot")
        if isinstance(shot,str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",shot):scope["shot"]=shot
    return {"workspace":scope}


def metadata_prompt(mode,selected):
    template=workspace_call_metadata(mode,selected)
    return ("Dino tool calls: attach metadata.workspace on EVERY actual scoped call (including direct owner edits, reads and external motion tools). "
            "Use exact current story/part/shot or CC5 story/actor/step; update when scope changes. "
            "These are observation labels, not a production approval or worksheet lock. "
            "If scope is unknown omit it; never guess or borrow the visible UI selection. "
            "Set workspace.display_safe=true only after reviewing the actual command and expected output as non-sensitive; otherwise omit it. "
            "Structured activity JSON: set workspace.label to the short user-facing action in natural Thai and workspace.reason to its actual purpose, known wait or expected result on EVERY actual scoped call. Update both for each new action. "
            "Keep these public fields for the existing activity history; the mascot shows confirmed running work and a brief periodic idle caption only on fresh idle evidence. No CDP, extra status-only calls, private reasoning, secrets, raw logs or fabricated progress. A plan is not proof of a future step. "
            "Preserve real run_id/task_id when available; never invent them. No extra call is needed. "
            "Do not replay a command to populate history. Scope template for this selection (verify before use): "
            +json.dumps({"metadata":template},ensure_ascii=False))



# Search the current source registry and catalogue, never import or run discovered
# tools. This is a recommendation, not a new production gate or dispatcher.
TASK_VOCAB = (
    (("โมชั่นโค้ด","โมชันโค้ด","โมชั่นโค๊ด","โมชั่นโคด","โมชั่นจากโค้ด","code motion","เดินแล้วนั่ง","ท่าเดิน","ท่าวิ่ง","ก้าวเดิน","นั่งเก้าอี้"),("code motion","โมชั่นโค้ด")),
    (("ข้อมือ","มือพัง","นิ้ว","ข้อศอก","หัวเข่า","เข่า","เท้า","ข้อเท้า","ทะลุโต๊ะ","ขาพัง","wrist","elbow","finger","knee","foot","ankle","toe","contact","penetration"),("anatomy check",)),
    (("จับของ","กำของ","จับแก้ว","กำมือ","จับพร็อพ","hand contact","grip","grasp"),("hand contact","anatomy check")),
    (("แสงไม่ตรง","แสงมืด","พรีเซ็ตแสง","แสงต่อเนื่อง","โทนแสง","look match"),("look match",)),
    (("คีย์เฟรม","สร้างท่า","สร้างโมชั่น","สร้างโมชัน","keyframe","retarget","kimodo","text to motion"),("kimodo","angelo motion")),
    (("คลิปอ้างอิง","วิดีโอเป็นโมชั่น","video to motion","mocap"),("exmr",)),
    (("พรีวิว","รอยต่อ","ภาพกระตุก","เท้าไถล","preview","sliding","jitter"),("พรีวิวสำหรับตรวจ",)),
    (("ตรวจทุกเฟรม","ตรวจวิดีโอ","ตรวจไฟล์ส่งมอบ","all frames"),("ตรวจวิดีโอทุกเฟรม",)),
    (("storyboard","story board","\u0e2a\u0e15\u0e2d\u0e23\u0e35\u0e48\u0e1a\u0e2d\u0e23\u0e4c\u0e14","\u0e2a\u0e15\u0e2d\u0e23\u0e35\u0e48\u0e1a\u0e2d\u0e23\u0e4c\u0e14"),("storyboard",)),
    (("sketch","\u0e27\u0e32\u0e14\u0e2a\u0e15\u0e2d\u0e23\u0e35\u0e48"),("sketch",)),
    (("motion","\u0e42\u0e21\u0e0a\u0e31\u0e48\u0e19","\u0e42\u0e21\u0e0a\u0e31\u0e19","\u0e42\u0e21\u0e0a\u0e31\u0e48\u0e19\u0e43\u0e2b\u0e21\u0e48"),("motion",)),
    (("generate motion","motion generation","\u0e2a\u0e23\u0e49\u0e32\u0e07\u0e42\u0e21\u0e0a\u0e31\u0e48\u0e19","\u0e2a\u0e23\u0e49\u0e32\u0e07\u0e42\u0e21\u0e0a\u0e31\u0e19"),("motion generation","generate","retarget")),
    (("camera","\u0e01\u0e25\u0e49\u0e2d\u0e07"),("camera",)),
    (("pose","\u0e08\u0e31\u0e14\u0e17\u0e48\u0e32","\u0e41\u0e01\u0e49\u0e17\u0e48\u0e32"),("pose",)),
    (("lip sync","lipsync","\u0e25\u0e34\u0e1b\u0e0b\u0e34\u0e07\u0e01\u0e4c","\u0e25\u0e34\u0e1b\u0e0b\u0e34\u0e07\u0e04\u0e4c"),("lipsync","prepare lipsync","viseme")),
    (("save as","\u0e40\u0e0b\u0e1f\u0e40\u0e1b\u0e47\u0e19","\u0e1a\u0e31\u0e19\u0e17\u0e36\u0e01\u0e40\u0e1b\u0e47\u0e19"),("save as",)),
    (("save","\u0e40\u0e0b\u0e1f","\u0e1a\u0e31\u0e19\u0e17\u0e36\u0e01"),("save progress",)),
    (("prop","\u0e1e\u0e23\u0e47\u0e2d\u0e1e","\u0e1e\u0e23\u0e47\u0e2d\u0e1b"),("prop",)),
    (("hard surface","\u0e1e\u0e23\u0e47\u0e2d\u0e1e\u0e41\u0e02\u0e47\u0e07"),("hard surface",)),
    (("garment","clothing","\u0e40\u0e2a\u0e37\u0e49\u0e2d\u0e1c\u0e49\u0e32","\u0e0a\u0e38\u0e14"),("garment","cloth")),
    (("cloth simulation","cloth sim","\u0e08\u0e33\u0e25\u0e2d\u0e07\u0e1c\u0e49\u0e32"),("cloth sim","cloth")),
    (("uv layout","\u0e41\u0e01\u0e49 uv"),("uv layout","edit uv")),
    (("face uv","head base color","\u0e40\u0e17\u0e47\u0e01\u0e40\u0e08\u0e2d\u0e23\u0e4c\u0e2b\u0e19\u0e49\u0e32","\u0e41\u0e01\u0e49\u0e1c\u0e34\u0e27\u0e2b\u0e19\u0e49\u0e32"),("face uv","head base color","scalp")),
    (("skin weight","skin weights","\u0e19\u0e49\u0e33\u0e2b\u0e19\u0e31\u0e01\u0e01\u0e23\u0e30\u0e14\u0e39\u0e01"),("skin weight",)),
    (("duplicate actor","copy actor","\u0e01\u0e4a\u0e2d\u0e1b\u0e1b\u0e35\u0e49\u0e15\u0e31\u0e27\u0e25\u0e30\u0e04\u0e23","\u0e04\u0e31\u0e14\u0e25\u0e2d\u0e01\u0e15\u0e31\u0e27\u0e25\u0e30\u0e04\u0e23"),("duplicate actor","copy actor")),
    (("shortcut","hotkey","\u0e04\u0e35\u0e22\u0e4c\u0e25\u0e31\u0e14","\u0e04\u0e33\u0e2a\u0e31\u0e48\u0e07\u0e25\u0e31\u0e14"),("shortcut","hotkey")),
    (("inspect mesh","mesh quality","\u0e15\u0e23\u0e27\u0e08\u0e40\u0e21\u0e0a"),("mesh quality",)),
)
TASK_STOP=frozenset("a an and the to of for in on is it tool tools python ai use using want help do make new create need find please iclone cc5 both studio".split())

def _search_text(value):
    import unicodedata
    s=unicodedata.normalize("NFKC",str(value or "")).casefold()
    return " ".join(re.sub(r"[_/\\:.\-]+"," ",s).split())

def _search_has(text,term):
    if not term:return False
    if term.isascii():
        return re.search(r"(?<![a-z0-9])"+re.escape(term)+r"(?![a-z0-9])",text) is not None
    return term in text

def _task_terms(task):
    q=_search_text(task)
    terms={x for x in re.findall(r"[a-z0-9]+",q) if len(x)>1 and x not in TASK_STOP}
    # Thai word boundaries are not space-delimited. Known task vocabulary
    # expands intent; the full Thai phrase can also match a new tool's docs.
    for aliases,expansions in TASK_VOCAB:
        if any(_search_has(q,_search_text(a)) for a in aliases):
            terms.update(_search_text(x) for x in expansions)
    if re.search(r"[\u0e00-\u0e7f]",q):
        terms.update(x for x in re.findall(r"[\u0e00-\u0e7f]+",q) if len(x)>=5)
    return q,sorted(terms)

def _task_rank(rows,task,limit):
    q,terms=_task_terms(task)
    candidates=[];refs=[]
    for r in rows:
        ident=str(r.get("id",""))
        if ident in ("mcp:story:studio_tool_select","mcp:cc5:studio_tool_select") or str(r.get("status","")).startswith("legacy"):continue
        title=_search_text(r.get("title"))
        name=_search_text(ident.rsplit(":",1)[-1])
        cat=_search_text(r.get("category"))
        body=_search_text(r.get("purpose"))
        strong=[];weak=[];score=0
        for term in terms:
            weight=4 if " " in term else 2
            if _search_has(name,term) or _search_has(title,term):
                strong.append(term);score+=weight*4
            elif _search_has(cat,term):
                weak.append(term);score+=weight*2
            elif _search_has(body,term):
                weak.append(term);score+=weight
        exact=q==name or q==title or q==_search_text(ident)
        phrase=bool(len(q)>=5 and _search_has(title,q))
        if exact:score+=40
        elif phrase:score+=12
        if score==0:continue
        # A source file with no registered route is a reference, never a
        # recommended executable. Registered does not mean client-loaded.
        registered=bool(r.get("registered"))
        template=bool(r.get("mode")=="template" and r.get("command"))
        entry={"id":ident,"title":r.get("title"),"source":r.get("source"),"cwd":r.get("cwd"),
               "status":r.get("status"),"match_score":score,"matched_terms":strong+weak,
               "title_matches":strong,"confidence":"direct_match" if exact or strong else "related_only",
               "source_registered":registered,"runtime_verified":False,
               "command_template":r.get("command") if template else None,
               "signature":r.get("signature"),"description":str(r.get("purpose") or "")[:1200],
               "can_execute_from_this_result":False}
        if registered or template:
            candidates.append(entry)
        else:
            refs.append(entry)
    # Prefer direct name/title matches over incidental mentions in long
    # descriptions. Only break equivalent scores using stable identifiers.
    order=lambda e:(-e["match_score"],-len(e["title_matches"]),e["id"])
    candidates.sort(key=order);refs.sort(key=order)
    return candidates[:limit],refs[:min(limit,3)]

def _native_camera_edit(task, app):
    """Route explicit iClone camera edits, not camera review or generic motion."""
    q=_search_text(task)
    if app!="iclone" and not (app=="both" and "iclone" in q):
        return False
    if any(_search_has(q,x) for x in ("angelo","blender","ไม่ต้องแก้กล้อง","ไม่ต้องขยับกล้อง","ห้ามแก้กล้อง","อย่าแก้กล้อง")):
        return False
    return bool(re.search(
        r"(?:แก้|ขยับ|ปรับ)\s*กล้อง|กล้อง\s*(?:[0-9๐-๙]+\s*)+(?:ถอย|ซูม|ดอลลี่|แพน|เลื่อน|ขยับ)|"
        r"\b(?:adjust|move|edit|dolly|pan)\s+(?:the\s+)?camera\b",q))


# Exact task names only. OpenBot passes the current operation, never the script
# or the whole conversation. These are read-first suggestions, not dispatch.
_ICLONE_TASK_ROUTES = (
    (("ตรวจกล้อง","เช็กกล้อง","camera review","camera"),7,"scene_command","scene cameras cuts camera_lens camera_keys","camera_set_keys / camera_create"),
    (("ปรับท่ามือ","ปรับมือ","ปรับศีรษะ","ปรับท่าทาง","pose"),4,"scene_command","scene actors actor_rig pose_controls","pose_adjust_keys"),
    (("ตรวจเสียง","เสียง","sound"),3,"central_work_standard","inspect_sound","audio_mix_probe"),
    (("ลิปซิงก์","ลิปซิงค์","lip sync","lipsync"),5,"central_work_standard","inspect_sound","prepare_lipsync"),
    (("สีหน้า","กะพริบตา","expression"),4,"central_work_standard","resume","prepare_pose_base / prepare_expressions_lighting (step 6)"),
    (("ตรวจช็อต","ตรวจการแสดง","review shot"),4,"central_work_standard","inspect","repair_check"),
    (("บันทึกโปรเจกต์","เซฟโปรเจกต์","save"),9,"central_work_standard","inspect","save_progress"),
    (("เรนเดอร์","render"),9,"central_work_standard","render_check","render_approved"),
)


def select_tools(root,task,app="both",limit=5):
    """Current local registered tool candidates. No dispatch, live I/O or QA."""
    root=Path(root).resolve()
    if not isinstance(task,str) or not 1<=len(task.strip())<=800:
        raise ValueError("task must be a nonempty string of at most 800 characters")
    if not isinstance(app,str):raise ValueError("app must be iclone, cc5 or both")
    app={"iclone":"iclone","iclone8":"iclone","cc5":"cc5","both":"both"}.get(app.strip().casefold())
    if app is None or type(limit) is not int or not 1<=limit<=12:
        raise ValueError("app must be iclone, cc5 or both; limit must be 1..12")
    from mcp_server.central_work_standard import _prompt_tools
    notes=[]
    def registry(base,label):
        try:return _prompt_tools(base)
        except (OSError,ValueError,SyntaxError,StopIteration,KeyError,AttributeError,TypeError) as err:
            notes.append(label+" registry unavailable or uses unsupported registration format: "+type(err).__name__)
            return []
    story=registry(root,"iClone")
    cc=portable.cc5_root(root)
    cc5=registry(cc,"CC5") if app in ("cc5","both") else []
    # Same catalogue as Studio Hub, but deliberately omit history/receipts:
    # past successful exit is not current capability or permission.
    rows=index(root,{},story,root/".catalog-no-history")
    story_by={x["tool"]:x for x in story}
    for r in rows:
        if r["id"].startswith("mcp:story:"):
            tool=r["id"].rsplit(":",1)[-1]
            if tool in story_by:
                r["registered"]=True;r["signature"]=story_by[tool]["signature"]
    # The sibling CC5 server uses the same literal TOOLS registry format.
    # Inspect its AST only; do not import or execute CC5 Python.
    for r in cc5:
        rows.append({"id":"mcp:cc5:"+r["tool"],"category":"MCP CC5","title":r["tool"],
            "source":str(cc/"mcp_server/server.py"),"cwd":str(cc),"mode":"reference","command":"",
            "status":r["route"],"purpose":r["description"],"signature":r["signature"],"registered":True})
    shared={"cc5-hand-poses","mixamo-library","forma-mesh","bda-anchor","mesh-quality","rigfit-cpu","formframe","angelo-look-match","angelo-anatomy-check","angelo-camera-check","angelo-board-timing","angelo-plate-acting","angelo-rig-speech","angelo-hand-contact","angelo-motion","code-motion","angelo-clip-motion","angelo-review-preview","angelo-render","video-all-frame-review"}
    def in_scope(r):
        ident=r["id"]
        if app=="both":return True
        if app=="iclone":return ident.startswith("mcp:story:") or ident in shared
        return ident=="mcp:story:studio_shortcuts" or (not ident.startswith("mcp:story:") and ident not in ("forma-mesh","angelo-motion","angelo-render","angelo-hand-contact","angelo-anatomy-check","video-all-frame-review"))
    scoped=[r for r in rows if in_scope(r)]
    if app!="iclone" and task.strip().casefold() in ("ac9","a2","ac9-cloth","สร้างชุดใหม่","สร้างเสื้อแพตเทิร์น"):
        scoped=[r for r in scoped if r["id"]=="ac9-cloth"]
        candidates,refs=_task_rank(scoped,"AC9",limit)
    else:
        camera_route="mcp:story:scene_command"
        native=next((r for r in scoped if r["id"]==camera_route and r.get("registered")),None)
        route=next((r for r in _ICLONE_TASK_ROUTES if app=="iclone" and
                    " ".join(task.casefold().split()) in r[0]),None)
        if route:
            _,step,owner,read,operation=route
            match=next((r for r in scoped if r["id"]=="mcp:story:"+owner and r.get("registered")),None)
            candidates,refs=[],[]
            if match:
                candidates,refs=_task_rank([match],owner.replace("_"," "),1)
                if candidates:
                    args={"ops":read.split(),"dry_run":True} if owner=="scene_command" else {"action":read}
                    candidates[0].update(confidence="exact_studio_task",worksheet_step=step,
                                         next_read={"tool":owner,**args},operation_after_review=operation)
            if not candidates:notes.append("Required registered owner unavailable: "+owner)
        elif native and _native_camera_edit(task,app):
            # Use the existing registered owner, not a keyword hit on "motion".
            # This recommendation never dispatches or changes the scene.
            candidates,refs=_task_rank([native],"scene command",1)
            candidates[0]["next_read"]={"tool":"scene_command","ops":["scene","cameras","cuts","camera_lens","camera_keys"],"dry_run":True}
            candidates[0]["confidence"]="explicit_camera_edit"
            candidates[0].update(worksheet_step=7,operation_after_review="camera_set_keys / camera_create")
        else:
            candidates,refs=_task_rank(scoped,task,limit)
    return {"app":app,"task":task,"catalog_count":len(scoped),"registry_counts":{"iclone":len(story),"cc5":len(cc5)},
        "candidates":candidates,"reference_matches":refs,"notes":notes,
        "fresh_source_scan":True,"client_catalog_verified":False,"dispatched":False,"scene_changed":False,
        "guidance":"Ranked local candidates, not permissions or live capability. Inspect only the relevant returned tool schema and current target. Use existing authorized routes; no need to call again if the route is already known. Source-only matches are not executable. No direct match means search/inspect the actual tool owner, not invent a tool or retry a blocked action."}


def prompt_routes(root,mode):
    """Same source catalog, no DB/log scan, no tool execution or readiness claim."""
    rows=index(root,{},None,Path(root)/".catalog-no-history")
    if mode=="iClone":
        selected=[r for r in rows if r["category"]=="MCP Story" or r["id"] in ("forma-mesh","bda-anchor","mesh-quality","rigfit-cpu","formframe","angelo-look-match","angelo-motion","angelo-render")]
    else:
        selected=[r for r in rows if r["id"] in ("mcp:story:studio_shortcuts","mcp:story:studio_tool_select") or (not r["id"].startswith(("mcp:story:","source:")) and r["id"]!="forma-mesh")]
    return portable_text(root,"## ทะเบียนเส้นทางเครื่องมือจริงตาม workflow (ไม่ใช่การอนุมัติ/QA)\nเลือกและเรียกเครื่องมือที่ตรงงานจาก schema จริง; ใช้คำสั่งตรงและ metadata.workspace ตามแผนที่เผยแพร่เมื่อมีขอบเขตงาน. ก่อนสรุปให้เทียบการเรียกจริงกับแผนผ่าน Tools/Developer Health หรือ scripts/workspace_tool_catalog.py usage; แยก discovery/dry-run จากงานจริง ไม่เรียกซ้ำเพื่อเพิ่มสถิติ และไม่อ้างเครื่องมือที่ไม่พบหลักฐานว่าไม่เคยใช้.\n"+"\n".join(
        json.dumps({k:r[k] for k in ("id","title","source","cwd","command","purpose","status","mode")},ensure_ascii=False)
        for r in selected))


def detail(r):
    return "\n".join([r["title"],"กลุ่ม: "+r["category"],"สถานะ: "+r["status"],"ต้นทาง: "+r["source"],"cwd: "+r["cwd"],r["purpose"],"",
        "คำสั่งตัวอย่าง — ยังไม่ได้รัน; แทนค่าจากงานจริงก่อนใช้",r["command"] or "ยังไม่มีคำสั่งพร้อมใช้",
        "หลักฐาน: "+(json.dumps(r["receipt"],ensure_ascii=False) if r["receipt"] else "ยังไม่พบในรายการที่อ่าน ไม่ได้หมายความว่าใช้ไม่ได้")]) + ("\n\n"+portable.setup_text(r) if r.get("installation") else "")


def read_story_tool(root, args, tool="central_work_standard"):
    """Invoke a fixed registered Story Tools CLI entrypoint (no arbitrary route)."""
    if tool not in ("central_work_standard","storyboard_sketch_generate"):
        raise ValueError("Unsupported Studio Hub route")
    runtime = Path("C:/RGBMoCap/runtime/python.exe")
    if not runtime.is_file():
        raise FileNotFoundError("ไม่พบ Python runtime ของ Story Tools")
    try:
        result = subprocess.run([str(runtime), "-B", "-X", "utf8", "mcp_server/server.py", "--cli",
                                 tool, json.dumps(args, ensure_ascii=False)],
                                cwd=root, stdin=subprocess.DEVNULL, capture_output=True,
                                encoding="utf-8", timeout=90 if tool=="storyboard_sketch_generate" else 20,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("หมดเวลารอ Story Tools ตรวจคิวเดิมก่อนลองใหม่") from error
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-320:] or "Story Tools CLI ทำงานไม่สำเร็จ")
    return json.loads(result.stdout)


def generate_storyboard_sketch(root,story,part):
    args={"story":story,"part":part,"action":"generate",
          "workspace":{"label":"\u0e2a\u0e23\u0e49\u0e32\u0e07\u0e2a\u0e15\u0e2d\u0e23\u0e35\u0e48\u0e1a\u0e2d\u0e23\u0e4c\u0e14",
                       "reason":"Generate plan-only diagrams from the exact selected Part Spec"}}
    return read_story_tool(root,args,tool="storyboard_sketch_generate")


def read_selection_anchor(root, story, part):
    args = {"story":story, "part":part, "action":"capture_selection_anchor",
            "workspace":{"reason":"จับจุดจากของที่เลือกใน iClone ผ่าน Studio Hub Tools"}}
    live = read_story_tool(root, args)["live"]
    if live.get("status") != "selection_anchor_captured":
        reason = (live.get("issues") or [live.get("status") or "ไม่พบจุดที่จับได้"])[0]
        raise RuntimeError(str(reason).strip().splitlines()[-1])
    return live


PART_RUN_GUIDE=(
    "เมื่อได้รับคำสั่งผลิตทั้งท่อน ให้ทำทุกกล้องตามใบงานเดิมจนตรวจทั้งท่อนและส่งมอบตามสิทธิ์ "
    "ห้ามหยุดขอคำสั่งต่อหลังกล้องเดียว กรณีผู้ใช้ระบุช็อตเดียวให้รักษาขอบเขตเดิม "
    "ใช้ central_work_standard(action=producer_next) อ่าน candidate_routes แล้วเลือกเครื่องมือที่เหมาะกับการ์ด "
    "ทำทีละช็อต ตรวจผลจริงและ repair_check แล้วทำ whole_part_continuation.next_call ต่อทันทีในรอบเดิม "
    "ถ้าเป็น review_gate_evidence ให้ตรวจความครบและบันทึกในใบตรวจเดิมก่อนอ่าน producer_next ใหม่ "
    "ห้ามวนเขียนช็อตที่ทำแล้ว ถ้าตรวจไม่ผ่านให้ซ่อมเฉพาะจุด ห้ามส่งซ้ำเมื่อผลไม่แน่นอน "
    "แจ้งเฉพาะจุดติดจริงหรือขออนุมัติเรนเดอร์เมื่อถึงขั้นนั้น "
)

def build_resume_packet(root, story, part):
    """Read the existing part, then give GPT only the next allowed action and real evidence."""
    if (not isinstance(story,str) or not story.strip() or any(c in story for c in '/\\:*?"<>|')
            or type(part) is not int or part < 1):
        raise ValueError("เลือกเรื่องและเลขท่อนจริงก่อนเริ่ม")
    spec = Path(root)/"parts"/f"{story}_{part}.json"
    from mcp_server.openplugin.producer_runtime import Goal,STARTABLE
    goal=Goal(root).status()
    if not spec.is_file():
        if goal["status"]!="no_goal" and goal["status"] not in STARTABLE:
            raise RuntimeError("Existing execution ownership ("+goal["status"]+"); inspect the existing owner before continuing")
        selected={"story":story,"part":part}
        payload={"story":story,"part":part,"metadata":workspace_call_metadata("iClone",selected),
                 "worksheet_available":False,"manual_only":True,"live_scene_verified":False}
        # Copy a continuation instruction, not an execution or an approval.
        # Missing spec cannot establish that this is a new part or that the
        # open project is the selected one.
        prompt=(
            "Studio Hub - ทำงานต่อเฉพาะจุดในฉากที่เปิดอยู่\n"
            +json.dumps(payload,ensure_ascii=False,indent=2)
            +"\nไม่พบใบงานของท่อนที่เลือก แต่ไม่ใช่เหตุให้หยุดงานแก้ไขเฉพาะจุดที่เจ้าของสั่ง. "
            "Read the actual open iClone scene title, current frame, relevant actor/camera IDs and pending work using registered read-only Story Tools via Dino Tunnel. "
            "Verify the selected story/part against real evidence; never assume the selected UI scope identifies the live file. If ambiguous, remain read-only. "
            "Follow the user's latest explicit edit request only, preserve completed work, and use the existing scene_command with workflow={\"mode\":\"manual\"} for supported scoped native edits. "
            "No board creation or worksheet step prerequisite for direct edits. Do not claim a Goal, reopen a project, replay prior edits, save, render, advance production or bypass native/access/single-writer checks. "
            "If the user's request is new/full-part production, use the existing full Prompt and prepare_prompt/central worksheet route; this packet does not authorize that production. "
            "Copying this prompt does not execute any command or imply user approval. Verify native readback and affected framing/acting.\n"
            +metadata_prompt("iClone",selected))
        return {"prompt":prompt,"step":None,"live_ready":False,"manual_only":True,"payload":payload}
    if goal["status"]!="no_goal" and goal["status"] not in STARTABLE:
        raise RuntimeError("Existing execution ownership ("+goal["status"]+"); inspect existing results before assigning another writer")
    args = {"story":story,"part":part,"action":"resume","compact":True,
            "workspace":{"reason":"เริ่ม / ทำต่อ จาก Studio Hub"}}
    report = read_story_tool(root,args)
    if (report.get("story"),report.get("part")) != (story,part):
        raise RuntimeError("ใบงานที่ตอบกลับไม่ตรงกับเรื่องหรือท่อนที่เลือก")
    step = report.get("allowed_step")
    if type(step) is not int or not 1 <= step <= 9:
        raise RuntimeError("ใบงานไม่ส่งขั้นที่อนุญาต ให้ตรวจสถานะงานก่อน")
    row = next((r for r in report.get("steps",[]) if r.get("step")==step), {})
    action = report.get("next_action") or {}
    live = report.get("live") or {}
    blockers = report.get("preflight_blockers") or live.get("issues") or []
    ready = report.get("native_ready_for_work") is True
    check = {"tool":"central_work_standard","args":dict(args,step=step)}
    payload = {"story":story,"part":part,"step":step,"title":row.get("title"),
               "worksheet_status":row.get("status"),"live_status":live.get("status"),
               "expected_scene":live.get("title"),"route":action.get("route"),
               "first_call":check,"metadata":workspace_call_metadata("iClone",{"story":story,"part":part}),"blockers":blockers[:3],
               "whole_part_continuation":report.get("whole_part_continuation"),"speech_requirements":report.get("speech_requirements",{})}
    prompt = (
        "Studio Hub — ทำต่อจากใบงานกลางของเรื่องและท่อนจริงผ่าน Dino ที่แนบอยู่\n"
        + json.dumps(payload,ensure_ascii=False,indent=2)
        + "\nเริ่มโดยเรียก first_call ผ่าน Story Tools CLI เดิมบนเครื่อง Dino แล้วทำเฉพาะขั้นและการ์ดที่อนุญาตจริง "
          "ถ้าติด ให้ตรวจเหตุจริง ห้ามสมมุติว่าผ่านหรือวนสั่งซ้ำ. ตรวจว่าไม่มีผู้เขียนฉากคนอื่นหรือคำสั่งค้าง "
          "ก่อนลงมือ. เปิด workspace_plan และติด run_id/task_id ในคำสั่งจริงเพื่อให้ Code/MCP แสดงผล. "
          "ใช้ UI สำหรับการเลือกครั้งเดียว เช่น Merge; ใช้ Python/MCP แบบมีขอบเขตสำหรับตำแหน่ง ท่า และกล้อง "
          "แล้วตรวจอ่านกลับและ repair_check. ไม่มีสิทธิ์เรนเดอร์จากปุ่มนี้."
    )
    prompt += "\n"+metadata_prompt("iClone",{"story":story,"part":part})+"\n"+PART_RUN_GUIDE
    if not ready:
        prompt += "\nรอบนี้ตรวจพบ blocker หรือยังไม่ยืนยันฉากสด ให้แก้เฉพาะจุดติดก่อนเขียนฉาก."
    return {"prompt":prompt,"step":step,"live_ready":ready,"payload":payload}


def run_video_review(root, src, folder, profile=None):
    exe=Path(sys.executable)
    if exe.name.casefold()=="pythonw.exe" and exe.with_name("python.exe").is_file():
        exe=exe.with_name("python.exe")
    argv=[str(exe),"-B",str(root/"scripts"/"review_video_motion.py"),str(src),str(folder)]
    if profile:
        argv += ["--profile",str(profile)]
    proc=subprocess.run(argv,cwd=str(root),capture_output=True,text=True,encoding="utf-8",
                        env={**os.environ,"PYTHONIOENCODING":"utf-8"},timeout=2700,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if proc.returncode not in (0,1) or not proc.stdout.strip():
        raise RuntimeError(proc.stderr.strip() or "Scanner did not return a result")
    return json.loads(proc.stdout)


def submit_video_review(pool,root,src,parent,profile=None):
    src=Path(src).resolve(strict=True); parent=Path(parent).resolve()
    if not src.is_file():
        raise ValueError("Choose a video file")
    parent.mkdir(parents=True,exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix=src.stem[:55]+" - ",dir=parent))
    return pool.submit(run_video_review,Path(root),src,folder,profile),folder


def run_review_preview(root,source,output,notify=lambda state:None):
    import av
    root=Path(root);source=Path(source);output=Path(output)
    if source.suffix.lower()!=".blend" or not source.is_file():
        raise ValueError("ไม่พบไฟล์ฉาก .blend ที่เลือก")
    if output.suffix.lower()!=".mp4" or not output.parent.is_dir() or output.exists():
        raise ValueError("เลือกชื่อไฟล์ .mp4 ที่ยังไม่มีในโฟลเดอร์ปลายทาง")
    runner=root/"scripts/angelo_review_preview.py"
    if not runner.is_file():raise RuntimeError("ไม่พบตัวเรนเดอร์พรีวิว Angelo")
    exe=Path(sys.executable)
    if exe.name.casefold()=="pythonw.exe" and exe.with_name("python.exe").is_file():
        exe=exe.with_name("python.exe")
    from collections import deque
    lines=deque(maxlen=12)
    with subprocess.Popen([str(exe),"-B","-X","utf8",str(runner),"--blend",str(source),"--output",str(output)],
                          cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          encoding="utf-8",errors="replace",creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
        cutoff=threading.Timer(3600,lambda:proc.kill() if proc.poll() is None else None)
        cutoff.daemon=True;cutoff.start()
        try:
            for line in proc.stdout:
                line=line.strip()
                if not line:continue
                lines.append(line)
                if line.startswith("{"):
                    try:state=json.loads(line)
                    except ValueError:continue
                    if isinstance(state,dict) and state.get("stage") in ("starting","rendering","complete","warning","failed"):
                        notify(state)
            code=proc.wait()
        finally:
            cutoff.cancel()
    if code or not output.is_file():
        raise RuntimeError((lines[-1] if lines else "ไม่พบไฟล์พรีวิว")[:300])
    with av.open(str(output)) as clip:
        if not clip.streams.video or next(clip.decode(video=0),None) is None:
            raise RuntimeError("ไฟล์ที่ได้เปิดเป็นวิดีโอไม่ได้")
    return output


CLIP_STAGE_LABELS={
    "prepare":"เตรียมคลิป","track":"ติดตามตัวละคร",
    "exmr_preprocess":"จับจุดร่างกาย มือ และเท้า","exmr_features":"วิเคราะห์ร่างกายและมือ",
    "exmr":"สร้างโมชั่น 3D","rig":"เตรียมโครงกระดูก","save_fbx":"ส่งออก FBX",
}

def show_local_video(parent,path):
    """Playback from an existing local video; frames stay in memory."""
    path=Path(path)
    if not path.is_file() or path.suffix.lower() not in (".mp4",".mov",".avi",".mkv",".webm"):
        return
    win=tk.Toplevel(parent)
    win.title("Studio Hub · พรีวิววิดีโอ")
    image=ttk.Label(win);image.pack(padx=6,pady=6)
    note=tk.StringVar(win,value="กำลังเปิด "+path.name+" · พรีวิวใน Hub ไม่มีเสียง")
    ttk.Label(win,textvariable=note,wraplength=600).pack(fill="x",padx=6)
    if hasattr(os,"startfile"):
        ttk.Button(win,text="เปิดวิดีโอพร้อมเสียง",command=lambda:os.startfile(str(path))).pack(pady=5)
    frames=queue.Queue(2);stop=threading.Event()
    def decode():
        try:
            import av
            with av.open(str(path)) as video:
                track=video.streams.video[0]
                start=time.monotonic();last=-100.;origin=None
                for index,frame in enumerate(video.decode(track)):
                    if stop.is_set():break
                    point=float(frame.time) if frame.time is not None else index/float(track.average_rate or 30)
                    if origin is None:origin=point
                    point-=origin
                    if point-last<.079:continue
                    last=point
                    if stop.wait(max(0.,start+point-time.monotonic())):break
                    while not stop.is_set():
                        try:frames.put((frame.to_image(),None),timeout=.1);break
                        except queue.Full:pass
            if not stop.is_set():frames.put((None,"เล่นจบ · "+path.name),timeout=.5)
        except queue.Full:pass
        except Exception as exc:
            try:frames.put((None,"เปิดพรีวิวใน Hub ไม่ได้: "+str(exc)[:160]),timeout=.3)
            except queue.Full:pass
    def update():
        if stop.is_set():return
        try:
            frame,status=frames.get_nowait()
            if status:note.set(status);return
            from PIL import ImageTk
            frame.thumbnail((600,350))
            image.view=ImageTk.PhotoImage(frame,master=win)
            image.configure(image=image.view)
            note.set(path.name+" · พรีวิวใน Hub ไม่มีเสียง")
        except queue.Empty:pass
        win.after(35,update)
    def closed(event):
        if event.widget==win:stop.set()
    win.bind("<Destroy>",closed,add="+")
    threading.Thread(target=decode,daemon=True).start()
    win.after(20,update)


class Panel:
    def __init__(self,owner,tabs):
        self.owner=owner;self.rows={};self.diag={};self.registry=[];self.loaded=False;self.usage={};self.global_usage={};self.usage_key=None
        self.tab=ttk.Frame(tabs,padding=6);tabs.add(self.tab,text="Tools")
        line=ttk.Frame(self.tab);line.pack(fill="x")
        ttk.Button(line,text="CC5 Workflow",command=owner.cc5_workflow.show).pack(side="left",padx=(0,5))
        def open_hand_pose():
            if __package__:
                from . import workspace_cc5_hand_pose
            else:
                import workspace_cc5_hand_pose
            workspace_cc5_hand_pose.show(owner)
        ttk.Button(line,text="ท่ามือ CC5",command=open_hand_pose).pack(side="left",padx=(0,5))
        def open_astra_assets():
            if __package__:
                from . import workspace_astra_assets
            else:
                import workspace_astra_assets
            workspace_astra_assets.show(owner)
        if exists(owner.root/"scripts/workspace_astra_assets.py"):
            ttk.Button(line,text="คลังแอสเซต Astra",command=open_astra_assets).pack(side="left",padx=(0,5))
        def open_bob():
            if __package__:
                from . import workspace_bob
            else:
                import workspace_bob
            workspace_bob.show(owner)
        ttk.Button(line,text="Bob 3D",command=open_bob).pack(side="left",padx=(0,5))
        def open_mixamo():
            if __package__:
                from . import mixamo_library
            else:
                import mixamo_library
            mixamo_library.show(owner)
        ttk.Button(line,text="Mixamo",command=open_mixamo).pack(side="right",padx=(5,0))
        def open_render():
            if __package__:
                from . import angelo_render
            else:
                import angelo_render
            angelo_render.show(owner)
        ttk.Button(line,text="Angelo Render",command=open_render).pack(side="right",padx=(5,0))
        ttk.Button(line,text="Angelo · คลิปวิดีโอ → โมชั่น",command=self.start_clip_motion).pack(side="right",padx=(5,0))
        angelo_bar=ttk.Frame(self.tab);angelo_bar.pack(fill="x")
        self.angelo_info=ttk.Label(angelo_bar,wraplength=620,foreground="#116859")
        self.angelo_info.pack(side="left",fill="x",expand=True)
        self.render_preview=None
        self.render_video_button=ttk.Button(angelo_bar,text="ดูวิดีโอที่สร้างแล้ว",state="disabled",
                              command=lambda:show_local_video(self.owner,self.render_preview) if self.render_preview else None)
        self.render_video_button.pack(side="right")
        preview_bar=ttk.Frame(self.tab);preview_bar.pack(fill="x")
        self.review_render_status=tk.StringVar(value="")
        self.review_render_job=self.review_render_result=None
        self.review_render_button=ttk.Button(preview_bar,text="ทำวิดีโอพรีวิวสำหรับตรวจ",command=self.start_review_render)
        self.review_render_button.pack(side="left")
        ttk.Label(preview_bar,textvariable=self.review_render_status,wraplength=600).pack(side="left",padx=5,fill="x",expand=True)
        self.review_render_watch=ttk.Button(preview_bar,text="ดูพรีวิวใน Hub",state="disabled",
            command=lambda:show_local_video(self.owner,self.review_render_result) if self.review_render_result else None)
        self.review_render_watch.pack(side="right")
        motion_bar=ttk.Frame(self.tab);motion_bar.pack(fill="x")
        self.clip_status=tk.StringVar(value="")
        self.clip_job=self.clip_source=self.clip_result=None
        ttk.Label(motion_bar,textvariable=self.clip_status,wraplength=620).pack(side="left",fill="x",expand=True)
        self.clip_watch=ttk.Button(motion_bar,text="ดูคลิปต้นฉบับ",state="disabled",
                  command=lambda:show_local_video(self.owner,self.clip_source) if self.clip_source else None)
        self.clip_watch.pack(side="right")
        self.clip_open=ttk.Button(motion_bar,text="เปิดโฟลเดอร์ FBX",state="disabled",command=self.show_clip_fbx)
        self.clip_open.pack(side="right")
        self.tab.after(500,self.refresh_angelo)
        ttk.Label(line,text="ค้นเครื่องมือ").pack(side="left")
        self.query=tk.StringVar();ttk.Entry(line,textvariable=self.query).pack(side="left",fill="x",expand=True,padx=5)
        ttk.Button(line,text="รีเฟรชรายการ",command=self.reload).pack(side="left")
        self.build_mode=tk.BooleanVar(value=False)
        self.build_group=tk.StringVar(value="ทั้งหมด")
        ttk.Checkbutton(line,text="Build",variable=self.build_mode,command=self.toggle_build).pack(side="left",padx=5)
        self.build_box=ttk.Combobox(line,textvariable=self.build_group,values=("ทั้งหมด",*BUILD_GROUPS),
                                     state="disabled",width=19)
        self.build_box.pack(side="left")
        self.build_box.bind("<<ComboboxSelected>>",lambda _:self.render())
        self.info=tk.StringVar(value="เลือก Tools เพื่อค้นเครื่องมือจากซอร์สปัจจุบัน")
        ttk.Label(self.tab,textvariable=self.info,wraplength=620).pack(fill="x",pady=3)
        frame=ttk.Frame(self.tab);frame.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(frame,columns=("group","name","state","usage"),show="headings",height=7)
        for k,label,width in [("group","กลุ่ม",115),("name","เครื่องมือ",220),("state","หลักฐาน",165),("usage","ตรวจ/เรียก",100)]:
            self.tree.heading(k,text=label);self.tree.column(k,width=width,anchor="w")
        sb=ttk.Scrollbar(frame,orient="vertical",command=self.tree.yview);self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y");self.tree.pack(fill="both",expand=True)
        self.tree.bind("<<TreeviewSelect>>",self.select)
        btn=ttk.Frame(self.tab);btn.pack(side="bottom",fill="x")
        ttk.Button(btn,text="คัดลอกคำสั่ง",command=lambda:self.copy(False)).pack(side="left")
        ttk.Button(btn,text="คัดลอกรายละเอียด",command=lambda:self.copy(True)).pack(side="left",padx=4)
        ttk.Button(btn,text="ส่งไปแผนงาน (ไม่รัน)",command=self.plan).pack(side="left")
        self.source_button=ttk.Button(btn,text="เปิดต้นทาง",command=self.open_official_source,state="disabled")
        self.source_button.pack(side="left",padx=4)
        self.setup_button=ttk.Button(btn,text="คู่มือติดตั้ง",command=self.open_setup,state="disabled")
        self.setup_button.pack(side="left",padx=4)
        self.anchor_button=ttk.Button(btn,text="จับจุดจากของที่เลือกใน iClone",command=self.capture_anchor)
        self.anchor_button.pack(side="left",padx=4)
        self.anchor_future=None
        video_bar=ttk.Frame(self.tab); video_bar.pack(side="bottom",fill="x",pady=(2,2))
        self.review_status=tk.StringVar(value="หลัง Render: เลือกไฟล์วิดีโอเพื่อตรวจทุกเฟรม")
        self.review_button=ttk.Button(video_bar,text="ตรวจวิดีโอทุกเฟรม",command=self.start_video_review)
        self.review_button.pack(side="left")
        ttk.Button(video_bar,text="โปรไฟล์ตรวจ (ถ้ามี)",command=self.choose_review_profile).pack(side="left",padx=4)
        self.review_open=ttk.Button(video_bar,text="เปิดรายงาน",state="disabled",command=self.open_video_review)
        self.review_open.pack(side="left",padx=4)
        ttk.Label(self.tab,textvariable=self.review_status,wraplength=620).pack(side="bottom",fill="x")
        self.review_job=None; self.review_output=None; self.review_profile=None
        self.txt=owner.text_widget(self.tab,mono=True)
        self.query.trace_add("write",lambda *_:self.render())
        tabs.bind("<<NotebookTabChanged>>",self.on_tab,add="+")
    def start_review_render(self):
        if self.review_render_job is not None:return
        src=filedialog.askopenfilename(parent=self.owner,title="เลือกฉาก Angelo สำหรับทำพรีวิวสีเรียบ",
                                       filetypes=[("ฉาก Angelo / Blender","*.blend")])
        if not src:return
        dst=filedialog.asksaveasfilename(parent=self.owner,title="บันทึกวิดีโอพรีวิวสำหรับตรวจ",
                    initialdir=str(Path(src).parent),initialfile=Path(src).stem+" - พรีวิวตรวจ.mp4",
                    defaultextension=".mp4",filetypes=[("พรีวิว MP4","*.mp4")])
        if not dst:return
        if Path(dst).exists():
            self.review_render_status.set("ชื่อไฟล์พรีวิวนี้มีอยู่แล้ว กรุณาใช้ชื่ออื่น");return
        self.review_render_result=None
        self.review_render_watch.configure(state="disabled")
        self.review_render_button.configure(state="disabled")
        self.review_render_status.set("กำลังทำวิดีโอพรีวิวสำหรับตรวจ · "+Path(src).name)
        self.review_render_progress=queue.SimpleQueue()
        self.review_render_job=self.owner.pool.submit(run_review_preview,self.owner.root,Path(src),Path(dst),self.review_render_progress.put)
        self.tab.after(400,self.finish_review_render)

    def finish_review_render(self):
        if self.review_render_job is None:return
        while True:
            try:state=self.review_render_progress.get_nowait()
            except queue.Empty:break
            done,total=state.get("frames_done"),state.get("frames_total")
            if state.get("stage")=="rendering" and type(done) is int and type(total) is int and 0<=done<=total:
                self.review_render_status.set(f"กำลังทำวิดีโอพรีวิวสำหรับตรวจ · {done}/{total} เฟรม")
        if not self.review_render_job.done():
            self.tab.after(500,self.finish_review_render);return
        job,self.review_render_job=self.review_render_job,None
        self.review_render_button.configure(state="normal")
        try:
            self.review_render_result=job.result()
            self.review_render_status.set("พรีวิวสำหรับตรวจพร้อมดู · "+self.review_render_result.name)
            self.review_render_watch.configure(state="normal")
        except (Exception,SystemExit) as exc:
            self.review_render_status.set("ทำพรีวิวสำหรับตรวจไม่สำเร็จ · "+str(exc)[:250])

    def start_clip_motion(self):
        if self.clip_job is not None:return
        if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
        from mcp_server import rgb_mocap_tools as rgb
        src=filedialog.askopenfilename(parent=self.owner,title="เลือกคลิปคนเดียว · กล้องนิ่ง · เห็นมือและเท้า",
                                       filetypes=[("วิดีโอ","*.mp4 *.mov *.mkv *.avi *.webm")])
        if not src:return
        dst=filedialog.asksaveasfilename(parent=self.owner,title="บันทึกโมชั่น FBX สำหรับ Angelo",
               initialdir=str(Path(src).parent),initialfile=Path(src).stem+" - ExMR.fbx",
               defaultextension=".fbx",filetypes=[("Motion FBX","*.fbx")])
        if not dst:return
        try:
            self.clip_source,out=rgb.validate_clip_fbx(src,dst)
        except (OSError, ValueError, RuntimeError) as exc:
            self.clip_status.set(str(exc)[:250]);return
        self.clip_progress=queue.SimpleQueue()
        self.clip_result=None
        self.clip_open.configure(state="disabled")
        self.clip_watch.configure(state="normal")
        self.clip_status.set("รอคิวเครื่อง · "+self.clip_source.name)
        self.clip_job=self.owner.pool.submit(rgb.run_clip_fbx,self.clip_source,out,self.clip_progress.put)
        self.tab.after(200,self.finish_clip_motion)

    def finish_clip_motion(self):
        if self.clip_job is None:return
        while True:
            try:stage=self.clip_progress.get_nowait()
            except queue.Empty:break
            self.clip_status.set("กำลังทำโมชั่นจากวิดีโอ · "+CLIP_STAGE_LABELS.get(stage,stage))
        if not self.clip_job.done():
            self.tab.after(400,self.finish_clip_motion);return
        job,self.clip_job=self.clip_job,None
        try:
            result=job.result()
            self.clip_result=Path(result["output"])
            self.clip_open.configure(state="normal")
            self.clip_status.set(f"โมชั่นพร้อมใช้ · {result['frames']} เฟรม · {self.clip_result.name}")
        except (Exception,SystemExit) as exc:
            self.clip_status.set("ทำโมชั่นไม่สำเร็จ · "+str(exc)[:250])

    def show_clip_fbx(self):
        if self.clip_result and self.clip_result.is_file() and hasattr(os,"startfile"):
            os.startfile(str(self.clip_result.parent))

    def choose_review_profile(self):
        path=filedialog.askopenfilename(parent=self.owner,title="โปรไฟล์ QA (ยกเลิกเพื่อตรวจทั่วไป)",
                                        filetypes=[("JSON","*.json")])
        self.review_profile=Path(path) if path else None
        self.review_status.set("โปรไฟล์ตรวจ: "+self.review_profile.name if self.review_profile else "ตรวจทั่วไป ไม่กำหนดบริเวณภาพ")

    def start_video_review(self):
        if self.review_job is not None:
            return
        src=filedialog.askopenfilename(parent=self.owner,title="เลือกวิดีโอที่เรนเดอร์เสร็จแล้ว",
                                       filetypes=[("วิดีโอ","*.mp4 *.mov *.mkv *.avi *.webm"),("ทุกไฟล์","*.*")])
        if not src:
            return
        root=Path(self.owner.root)
        target=self.owner.target()
        story=target[0] if target else None
        valid_story=isinstance(story,str) and story not in ("",".","..") and not any(c in story for c in "/\\:")
        base=root/"deliverables"
        parent=base/story/"ตรวจหลังเรนเดอร์" if valid_story else base/"ตรวจหลังเรนเดอร์"
        try:
            self.review_job=submit_video_review(self.owner.pool,root,src,parent,self.review_profile)
        except (ValueError,OSError) as err:
            self.review_status.set("เริ่มตรวจไม่ได้: "+str(err)[:240])
            return
        self.review_button.configure(state="disabled")
        self.review_open.configure(state="disabled")
        self.review_output=None
        self.review_status.set("กำลังถอดวิดีโอทีละเฟรมโดยไม่ข้ามเฟรม…")
        self.tab.after(500,self.finish_video_review)

    def finish_video_review(self):
        if self.review_job is None:
            return
        future,folder=self.review_job
        if not future.done():
            try:
                p=json.loads((folder/"progress.json").read_text(encoding="utf-8"))
                extra=f" / {p['expected']} ({100*p['frames']/p['expected']:.0f}%)" if p.get("expected") else ""
                self.review_status.set(f"ตรวจแล้ว {p['frames']}{extra} เฟรม")
            except (OSError, ValueError, KeyError):
                pass
            self.tab.after(500,self.finish_video_review)
            return
        self.review_job=None; self.review_button.configure(state="normal")
        try:
            data=future.result()
            self.review_output=Path(data["report"])
            self.review_open.configure(state="normal")
            coverage="ครบ" if data["complete"] else "ยังยืนยันความครบไม่ได้"
            self.review_status.set(f"{coverage} {data['frames']} เฟรม · {data['elapsed']:.1f} วินาที · {data['events']} จุดตรวจ")
            self.owner.put(self.txt,"ผลตรวจวิดีโอหลังเรนเดอร์ (ต้องทวนจุดแจ้งเตือน)\n"+json.dumps(data,ensure_ascii=False,indent=2))
        except Exception as err:
            self.review_status.set("ตรวจไม่สำเร็จ: "+str(err)[:260])

    def open_video_review(self):
        if self.review_output and self.review_output.is_file():
            if hasattr(os,"startfile"):
                os.startfile(str(self.review_output))
            else:
                import webbrowser
                webbrowser.open(self.review_output.resolve().as_uri())

    def refresh_angelo(self):
        try:
            if self.owner.tabs.select()==str(self.tab):
                if __package__:
                    from . import angelo_render as ar
                else:
                    import angelo_render as ar
                job=ar._read(ar._state_dir()/"current.json")
                if job:
                    data=ar.control(ROOT,job["story"],job["part"],"status",job_id=job["job_id"])
                    label={"starting":"กำลังเตรียมสร้างวิดีโอ","rendering":"กำลังสร้างวิดีโอ · เรนเดอร์เฟรม",
                           "encoding":"กำลังสร้างวิดีโอ · รวมเสียง","done":"วิดีโอพร้อมดู","failed":"ไม่สำเร็จ",
                           "cancelled":"หยุดแล้ว","interrupted":"ขาดการเชื่อมต่อ"}.get(data.get("state"),"")
                    output=Path(data["output"]) if data.get("state")=="done" and data.get("output") else None
                    self.render_preview=output if output and output.suffix.lower()==".mp4" and output.is_file() else None
                    self.render_video_button.configure(state="normal" if self.render_preview else "disabled")
                    eta=data.get("eta_seconds")
                    left=f" • เหลือ {eta//60}:{eta%60:02d} นาที" if eta and data.get("state")=="rendering" else ""
                    pct=f" {data['percent']}%" if type(data.get("percent")) is int else ""
                    self.angelo_info.config(text=f"Angelo • {Path(job['source']).name} • {label}{pct}{left}")
        except (OSError,ValueError,KeyError):
            self.render_preview=None
            self.render_video_button.configure(state="disabled")
            self.angelo_info.config(text="Angelo AI • อ่านสถานะไม่ได้")
        self.tab.after(2000,self.refresh_angelo)

    def on_tab(self,event=None):
        if self.owner.tabs.select()==str(self.tab) and not self.loaded:self.reload()
    def update_live(self,diagnostic,registry):
        dg=diagnostic or {};reg=registry or []
        changed=(dg.get("tools",[])!=self.diag.get("tools",[]) or reg!=self.registry)
        self.diag=dg;self.registry=reg
        if self.owner.tabs.select()==str(self.tab):
            if changed and self.loaded:self.reload()
            elif self.loaded:self.refresh_usage()
    def refresh_usage(self,force=False):
        data=self.owner.data or {}
        mode=self.owner.standard_mode.get()
        cc5=self.owner.cc5_scope()[:2] if mode=="CC5" else None
        if cc5 and not all(cc5):cc5=None
        target=self.owner.target() if mode=="iClone" else None
        activity=data.get("activity",[])
        plan=data.get("plan")
        key=(mode,target,cc5,tuple((r.get("id"),r.get("status"),r.get("finished_at"),r.get("tool_id")) for r in activity),
             (plan.get("call_id"),plan.get("at")) if isinstance(plan,dict) else None,tuple(self.rows))
        if not force and key==self.usage_key:return
        self.usage_key=key
        self.usage=usage_report(activity,list(self.rows.values()),target,cc5,plan,data.get("errors",[]))
        self.global_usage=usage_report(activity,list(self.rows.values()),errors=data.get("errors",[]))
        for ident in self.tree.get_children():
            v=self.usage["tools"].get(ident,{})
            label=str(v.get("work",0))+"/"+str(v.get("calls",0))
            if self.tree.set(ident,"usage")!=label:self.tree.set(ident,"usage",label)
        self.info.set(f"{len(self.tree.get_children())}/{len(self.rows)} เครื่องมือ · "+("เฉพาะงานที่เลือก" if self.usage["scope"] else "รวมประวัติล่าสุด")+
                      f" · {self.usage['observed_calls']} call/job · route ที่ยังไม่พบ {len(self.usage['routes_not_observed'])} · ไม่ใช่ QA")
        self.select()

    def reload(self):
        try:
            self.rows={r["id"]:r for r in index(self.owner.root,self.diag,self.registry,self.owner.monitor.dino)}
            self.loaded=True;self.render()
        except Exception as exc:self.info.set("อ่านทะเบียนไม่ได้: "+type(exc).__name__)
    def toggle_build(self):
        self.build_box.configure(state="readonly" if self.build_mode.get() else "disabled")
        self.render()

    def open_official_source(self):
        row=self.selected()
        url=row.get("official_url") if row else None
        if url and url.startswith("https://"):
            import webbrowser
            webbrowser.open(url)

    def open_setup(self):
        row=self.selected()
        url=(row.get("installation") or {}).get("install_url") if row else None
        if url and url.startswith("https://"):
            import webbrowser
            webbrowser.open(url)

    def render(self):
        rows=filter_catalog_rows(list(self.rows.values()),self.query.get(),self.build_mode.get(),self.build_group.get())
        sel=self.tree.selection()
        for x in self.tree.get_children():self.tree.delete(x)
        for r in rows:self.tree.insert("","end",iid=r["id"],values=(r["category"],r["title"],r["status"],"—"))
        if sel and self.tree.exists(sel[0]):self.tree.selection_set(sel[0])
        self.refresh_usage(force=True)
    def selected(self):
        s=self.tree.selection();return self.rows.get(s[0]) if s else None
    def select(self,event=None):
        r=self.selected()
        self.source_button.configure(state="normal" if r and r.get("official_url") else "disabled")
        self.setup_button.configure(state="normal" if r and (r.get("installation") or {}).get("install_url") else "disabled")
        if r:
            current=self.usage.get("tools",{}).get(r["id"])
            overall=self.global_usage.get("tools",{}).get(r["id"])
            self.owner.put(self.txt,detail(r)+"\n\nการใช้ในขอบเขตนี้: "+(json.dumps(current,ensure_ascii=False,indent=2) if current else "ยังไม่พบการเรียกในตัวอย่างนี้")+
                "\n\nรวมตัวอย่างล่าสุด (อาจไม่ระบุงาน): "+(json.dumps(overall,ensure_ascii=False,indent=2) if overall else "ยังไม่พบการเรียก")+
                "\n"+self.usage.get("limit_note",""))
    def copy(self,all_info):
        r=self.selected()
        if r and (all_info or r["command"]):
            self.owner.clipboard_clear();self.owner.clipboard_append(portable_text(self.owner.root,detail(r)) if all_info else r["command"])
    def plan(self):
        r=self.selected()
        if r:
            self.owner.put(self.owner.plan_text,"เครื่องมือที่เลือก — แผนเท่านั้น / ยังไม่ได้รัน\n"+portable_text(self.owner.root,detail(r)))
            self.owner.tabs.select(0)

    def capture_anchor(self):
        if self.anchor_future is not None:
            return
        target = self.owner.target()
        if self.owner.standard_mode.get() != "iClone" or not target:
            self.info.set("เลือกมาตรฐาน iClone พร้อมเรื่องและท่อนก่อนจับจุด")
            return
        self.anchor_button.configure(state="disabled")
        self.info.set("กำลังอ่านของที่เลือกจาก iClone…")
        self.anchor_future = self.owner.pool.submit(read_selection_anchor, self.owner.root, *target)
        self.tab.after(150, self.finish_anchor, target)

    def finish_anchor(self, target):
        future = self.anchor_future
        if future is None:
            return
        if not future.done():
            self.tab.after(150, self.finish_anchor, target)
            return
        self.anchor_future = None
        self.anchor_button.configure(state="normal")
        if self.owner.standard_mode.get() != "iClone" or self.owner.target() != target:
            self.info.set("ขอบเขตเปลี่ยนระหว่างจับจุด ดูรายการเดิมได้ใน Code/MCP")
            return
        try:
            live = future.result()
        except Exception as exc:
            self.info.set("จับจุดไม่สำเร็จ: " + str(exc)[:240])
            return
        anchor = live["anchor"]
        self.info.set(f"จับจุดแล้ว: {anchor['name']} · เฟรม {anchor['frame']} · ดูผลใน Code/MCP ได้")
        self.owner.put(self.txt,
            "จุดกำเนิดวัตถุในแกนโลก (ซม.) · คัดลอกค่าด้านล่างไปใช้กับแผนวางตัวละครหรือกล้อง\n\n"
            + json.dumps(live, ensure_ascii=False, indent=2))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=["list","search","show","usage"]);ap.add_argument("query",nargs="?",default="")
    ap.add_argument("--root",type=Path,default=ROOT);ap.add_argument("--dino-data",type=Path,default=DINO)
    ap.add_argument("--story");ap.add_argument("--part",type=int);ap.add_argument("--cc5-story");ap.add_argument("--actor");ap.add_argument("--hours",type=float)
    a=ap.parse_args();dg={};reg=[];warning=None;d={}
    if bool(a.story)!=bool(a.part) or a.part is not None and a.part<1:ap.error("Specify exact story and positive part")
    if bool(a.cc5_story)!=bool(a.actor) or a.story and a.cc5_story:ap.error("Specify exact CC5 story and actor, or iClone story and part")
    target=(a.story,a.part) if a.story else None
    cc5=(a.cc5_story,a.actor) if a.cc5_story else None
    try:
        if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
        from scripts import live_workspace as w
        d=w.Monitor(a.root,a.dino_data).snapshot(target=target,observe_window=False)
        dg=d.get("diagnostic") or {};reg=d.get("registry") or []
    except Exception as exc:warning="live inventory unavailable: "+type(exc).__name__
    rows=index(a.root,dg,reg,a.dino_data)
    if a.action=="usage":
        if a.hours is not None:
            if not .1<=a.hours<=24:ap.error("--hours must be 0.1 to 24")
            report=w.health_report(a.root,a.dino_data,target,a.hours,usage_catalog=rows,cc5=cc5)["tool_usage"]
        else:
            report=usage_report(d.get("activity",[]),rows,target,cc5,d.get("plan"),d.get("errors",[])+([warning] if warning else []))
        print(json.dumps({"read_only":True,"warning":warning,**report},ensure_ascii=True))
        return
    if a.action=="show":rows=[r for r in rows if r["id"]==("ac9-cloth" if a.query.casefold() in ("ac9","a2") else a.query)]
    elif a.action=="search":rows=filtered(rows,a.query)
    print(json.dumps({"read_only":True,"count":len(rows),"warning":warning,"tools":rows},ensure_ascii=True))
    if a.action=="show" and not rows:raise SystemExit(2)
if __name__=="__main__":main()
