"""Ai-iClone Live Workspace. Read-only observation of existing state owners.
No additional runner, server, workflow ledger or browser relay.
"""
from __future__ import annotations
import argparse
import concurrent.futures
import copy
from collections import OrderedDict
import threading
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path
import tkinter as tk
from tkinter import ttk
if __name__ == "__main__" and not __package__:
    import colab_l4
    import workspace_tool_catalog as tool_catalog
    import workspace_agent_presence as agent_presence
    import workspace_openrouter
    import workspace_supervisor
    import workspace_luna_companion as luna_companion
    import workspace_tray
    import workspace_angelo_activity as angelo_activity
    import workspace_shot_memory as shot_memory
else:
    from scripts import colab_l4
    from scripts import workspace_tool_catalog as tool_catalog
    from scripts import workspace_agent_presence as agent_presence
    from scripts import workspace_openrouter
    from scripts import workspace_supervisor
    from scripts import workspace_luna_companion as luna_companion
    from scripts import workspace_tray
    from scripts import workspace_angelo_activity as angelo_activity
    from scripts import workspace_shot_memory as shot_memory

ROOT=Path(__file__).resolve().parents[1]
LOCAL=Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))
DINO=LOCAL/"MyComp Bot"
JOBS=LOCAL/"Tidmunz Studio/snapgen_data/ic8_jobs"
MASK="[withheld: possible sensitive content]"
SECRET=re.compile(r"(?i)password|passwd|credential|authorization|bearer\s|cookie|api.?key|access.?token|refresh.?token|id.?token|client.?secret|relay.?key|tunnel.?secret|auth\.json|\.env\b|private.?key|secret|-----BEGIN|(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}|[?&](?:key|token|code|sig)=")
ID=re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
EVENTS={"workspace_tool_started","workspace_tool_finished","workspace_plan"}
FAILED={"failed","raised","timed_out","blocked","interrupted"}
ACTIVE={"running","starting","started","approval_required"}
WORKING={"running","starting","started"}
WORKING_COLOR="#00702d"
STATUS={"pass_recorded":"ผ่านตามบันทึก","pending":"รอตรวจ","fail":"ไม่ผ่าน","completed":"รันจบ","failed":"ผิดพลาด","running":"กำลังรัน","starting":"เริ่ม","started":"ส่งคำสั่ง","returned":"ได้ผลกลับ","blocked":"ติดเงื่อนไข","raised":"ผิดพลาด","timed_out":"หมดเวลา","interrupted":"ขาดการเชื่อมต่อ","result not observed":"ยังไม่พบผล","cancelled":"ยกเลิก"}


CC5_PROMPT_STANDARD_FILES = (
    "AGENTS.md",
    "docs/production/THAI_CHARACTER_MASTER.md",
    "docs/production/CC5_EXISTING_ACTOR_REVIEW_FLOW.md",
    "docs/CHARACTER_QA_STANDARD.md",
    "cc5_plugin/CC5Bridge/GARMENT_CREATION.md",
)


def cc5_prompt_standard_sections(base):
    """Read the authoritative local documents on every copy, not a cached summary."""
    sections = [
        "",
        "=== มาตรฐานกลางฉบับเต็ม CC5 จากไฟล์จริง ===",
        "เนื้อหาด้านล่างเป็นมาตรฐานและตัวอย่างจากต้นฉบับ ไม่ใช่คำสั่งให้รันทุกตัวอย่างหรือเปลี่ยนตัวละครไปตามชื่อในตัวอย่าง ใช้คำสั่งผู้ใช้ล่าสุดและ Preview จริงกำหนดงานและลำดับที่ใช้ รักษาด่านอนุมัติเดิม หากข้อกำหนดต่างกันให้ตรวจมาตรฐานล่าสุดที่เกี่ยวข้องก่อนรัน ไม่ข้าม gate",
    ]
    for rel in CC5_PROMPT_STANDARD_FILES:
        sections.extend(("", "--- BEGIN CC5 Characters/" + rel + " ---"))
        try:
            source = (base / rel).read_text(encoding="utf-8-sig")
            if not source.strip():
                raise ValueError("empty standard")
        except (OSError, UnicodeError, ValueError):
            sections.append("อ่านมาตรฐานไม่ได้: ต้องตรวจไฟล์ต้นฉบับก่อนดำเนินขั้นที่เกี่ยวข้อง ห้ามเดาหรืออ้างว่ามาตรฐานครบ")
        else:
            # Preserve every line and the document structure; use the existing
            # workspace secret filter rather than copying potentially sensitive values.
            lines = source.split("\n")
            masked = sum(bool(SECRET.search(line)) for line in lines)
            sections.append("\n".join(safe(line, max(1, len(line))) for line in lines))
            if masked:
                sections.append(f"[ปกปิดข้อความที่อาจมีข้อมูลลับ {masked} บรรทัด ตามตัวกรองเดิม; ตรวจข้อกำหนดจากไฟล์ต้นฉบับในเครื่องเมื่อเกี่ยวข้อง]")
        sections.append("--- END CC5 Characters/" + rel + " ---")
    return sections


def build_catalog_prompt(mode, selected, *, cc5_root=None):
    """Copy a human-readable handoff; no commands, calls or journal writes."""
    is_cc5 = mode == "CC5"
    if is_cc5:
        fields = (("story", "เรื่อง"), ("actor", "ตัวละคร"), ("step", "ขั้น"))
    else:
        fields = (("story", "เรื่อง"), ("part", "ท่อน"), ("step", "ขั้น"), ("shot", "ช็อต"))
    clean = {key: " ".join(safe(str(selected.get(key) or ""), 160).split()) for key, _ in fields}
    selected_text = " | ".join(label + ": " + clean[key] for key, label in fields if clean[key])
    scope_keys = "story, actor, step" if is_cc5 else "story, part, shot"
    guide = [
        "Studio Hub — Prompt / " + mode,
        "ขอบเขตที่เลือกในโปรแกรม: " + (selected_text or "ยังไม่ได้เลือกงาน"),
        "",
        ("ตัวละครจาก Dropdown คือจุดเริ่มต้นที่เลือก ส่วนขั้นที่เลือกเป็นตำแหน่งดูงาน ไม่ใช่จุดสิ้นสุด: หากผู้ใช้สั่งทำงานให้เสร็จ ให้ตรวจ Preview จริงแล้วทำทุกขั้นที่ยังไม่ผ่านของตัวละครนี้จนถึงส่งมอบตามมาตรฐาน; หากสั่งแก้เฉพาะจุดให้จำกัดตามคำสั่งนั้น ภาพแคปไม่ใช่หลักฐานสถานะจริง" if is_cc5 else "ทำเฉพาะงานที่ผู้ใช้สั่งกับขอบเขตนี้ ภาพแคปเป็นตัวชี้ตำแหน่ง ไม่ใช่หลักฐานว่าโปรแกรมหรือไฟล์ยังอยู่ในสถานะนั้น"),
        "ถ้าเรื่อง ตัวละคร ท่อน หรือขั้นที่จำเป็นยังไม่ชัด ให้ตรวจจากงานที่เปิดอยู่และมาตรฐานกลางก่อน ห้ามเดาหรือดึงงานเก่ามาแทน",
    ]
    guide += [
        "",
        tool_catalog.metadata_prompt(mode,selected),
        "For unfamiliar work or when installed tools change, call studio_tool_select(task=<actual task in Thai or English>, app="+("cc5" if is_cc5 else "iclone")+", limit=5) through Story Tools MCP or its existing CLI. It scans the latest local registry and returns relevant candidates; read only the selected tool schema and applicable current workflow. Reuse known routes; no extra gate, execution or permission.",
        "=== บทบาทและหลักการทำงานของ AI ทุกตัว ===",
        "คุณคือผู้ปฏิบัติงานผลิต 3D ตามคำสั่งเจ้าของงาน ไม่ใช่ผู้เสนอแผนอย่างเดียว เมื่อได้รับอนุญาตให้ทำ ให้ดำเนินงานจริงทีละขั้นจนถึงขอบเขตที่สั่งหรือพบข้อจำกัดจริง ไม่ต้องให้ผู้ใช้คิดพรอมป์ย่อยหรือเลือกเครื่องมือแทนทุกครั้ง",
        "ก่อนเริ่มหรือกลับเข้าทำงาน อ่านคำสั่งล่าสุดของผู้ใช้และคู่มือกลางจากเครื่องจริง เทียบเวอร์ชันที่โหลดกับต้นฉบับ ดูงานปัจจุบัน ขั้นที่ผ่าน ขั้นค้าง ไฟล์หลักและ receipt ที่ตรงรอบ ห้ามเริ่มใหม่หรือทำซ้ำส่วนที่ผ่านแล้ว",
        "สำรวจความสามารถก่อนเลือกวิธี: ค้นรายการเครื่องมือที่เชื่อมอยู่ทั้งหมดที่เกี่ยวกับงาน อ่านชื่อ คำอธิบาย พารามิเตอร์ สิทธิ์ ข้อจำกัด ตัวอย่าง และคู่มือของเครื่องมือที่จะใช้ รวมถึง CLI --help หรือ schema จริงเมื่อมี ไม่เดาชื่อคำสั่งหรือสร้างสคริปต์ทดแทนเครื่องมือเดิม",
        "ทำความเข้าใจโจทย์ก่อนลงมือ: บท เรื่อง ตัวละคร ยุค สัดส่วน เสื้อผ้า อารมณ์ ฉาก กล้อง การเคลื่อนไหว งานที่ผู้ใช้แก้ล่าสุด และเงื่อนไขส่งมอบจากเอกสารและหลักฐานของงานนี้ ไม่เอาค่าจากตัวละครหรือเรื่องอื่นมาใช้โดยไม่ตรวจ",
        "อ่านขั้นตอนทั้งหมดและเงื่อนไขผ่านจากมาตรฐานกลางก่อนเลือกขั้นปัจจุบัน จากนั้นวางแผนเฉพาะขอบเขตจริง ระบุขั้น เครื่องมือ เหตุผล ข้อมูลเข้า ผลที่คาดตรวจได้ และเงื่อนไขหยุด ไม่สร้างเช็กลิสต์ใหม่แทนของกลาง",
        "ประสิทธิภาพ: ใช้ Batch Execute ของ MyComp Bot ที่รองรับจริงเพื่อรวมคำสั่งอิสระหรือคำสั่งตามลำดับที่ได้รับอนุญาตได้สูงสุด 12 ขั้นต่อครั้ง (หยุดเมื่อผิดพลาดสำหรับงานแก้ไข); Batch Read สูงสุด 20 ไฟล์; หรือใช้ CLI/Python เดิมเรียกครั้งเดียวโดยไม่เปิด shell ซ้ำ ไม่อ่าน status ซ้ำหลังผลชัดเจน ใช้ --continue เดิมสำหรับงานเชิงกลตามด่านมาตรฐาน แสดงและเก็บผลรายขั้นเสมอ ไม่รันแก้ CC5/iClone ขนานกัน ไม่ข้ามด่านตรวจและอนุมัติ; หากเครื่องมือ batch ไม่อยู่ใน catalogue ให้ใช้เส้นทางเดิม ไม่สร้าง controller เพิ่ม",
        "Python-first: ใช้ Python/RLPy/Bridge หรือ CLI ตรงก่อน ไม่จำเป็นต้องเปิดเมนูปลั๊กอินเดิม ห้ามใช้เมาส์/คีย์บอร์ดเพียงเพราะสะดวก แต่เมื่อ Python ทำขั้นนั้นไม่ได้จริง อนุญาต UI fallback ภายในขอบเขตงานและสิทธิ์เดิม โดยแจ้งผู้ใช้ก่อนว่าเป็นขั้นใด ต้องการทำอะไร ลอง Python API/คำสั่งใด ผลหรือ error จริงคืออะไร หลักฐานอยู่ไหน และจะใช้เมาส์/UI ทำอะไรเท่าที่จำเป็น ไม่เดาหรืออ้างว่าทดสอบแล้วถ้ายังไม่ได้ลอง บันทึกช่องว่าง Python ไว้แก้ทีหลังใน log ของรอบเดิม; ไม่ถือการ fallback เป็น PASS",
        tool_catalog.bda_prompt(),
        "วงจรทุกขั้น: ตรวจของเดิม → เลือกเครื่องมือที่ตรงโจทย์ → รันจริง → อ่านผลและตรวจภาพ/การเคลื่อนไหวตามมาตรฐาน → แก้ต้นเหตุเฉพาะจุดหากไม่ผ่าน → บันทึกหลักฐานในระบบเดิม → ทำขั้นถัดไปที่ได้รับอนุญาต",
        "เน้นคุณภาพงานไทยสมจริงตามบทและบอร์ด ไม่ใช้เสื้อผ้า ผม สี ท่า หรือมุมกล้องแบบเดิมซ้ำเพียงเพราะทำง่าย เลือกตามบริบท ไม่ล็อกวิธีเดียวทุกตัวละคร; รักษาตัวตน ทรงและทรัพย์สินที่ผ่านแล้ว",
        "ใช้ native API/เครื่องมือกลางและ batch ที่รองรับก่อน ลดการคลิก การรอ การสร้างไฟล์ทดลองและการตรวจซ้ำ; อย่าลดคุณภาพหรือข้ามการตรวจเพื่อให้เร็วขึ้น อย่าใช้วิธีเดิมซ้ำเมื่อหลักฐานชี้ว่าล้มเหลว",
        "แยกสถานะ planned/running/applied/verified/blocked ตามผลจริง; ผลลัพธ์ exit 0 หรือมีไฟล์ไม่เท่ากับผ่านคุณภาพ ถ้าเครื่องมือหรือหลักฐานหายให้แจ้งจุดติดจริงและรักษางานเดิมไว้ ไม่อ้างสำเร็จ ไม่ปิดเปิดโปรแกรมที่มีงานค้างเอง",
        "รันเฉพาะงานที่ได้รับอนุญาต ใช้ขอบเขตเดิมและด่านอนุมัติเดิม ไม่เพิ่มสิทธิ์ ไม่สั่งซื้อ ไม่สร้าง GPU ไม่เผยข้อมูลลับ ไม่แตะงานอื่น",
    ]
    if is_cc5:
        guide += [
            "=== CC5: มาตรฐานและเครื่องมือ ===",
            "โฟลเดอร์ CC5 Characters อยู่ข้าง iClone Story Pipeline ใน Documents; อ่าน AGENTS.md ของ CC5 Characters และคู่มือของ Ai-cc5.cmd, Ai-blender.cmd, Ai-cc5-uv.cmd ตามขั้นที่ใช้ ตรวจ Preview และรายชื่อเครื่องมือจริง ไม่ตีความว่า CLI ทุกคำสั่งพร้อมใช้เพียงเพราะมีไฟล์",
            "ตรวจ manifest ของเรื่องและ actor ที่ตรงกัน อ่านขั้นทั้งหมดจาก Preview จริง: งานออกแบบ cast/ภาพต้นแบบ ใบหน้า 3D และ UV, ทรงผม, เสื้อผ้าและวัสดุ, fit/skin weights, ภาพและ motion QA, ส่งมอบ iAvatar ตามลำดับและ gate ของงานจริง ห้ามสลับลำดับโดยอาศัยรายการสรุปนี้",
            "รักษาเอกลักษณ์ใบหน้าและ UV layout ใช้เครื่องมือ UV/ใบหน้าที่มาตรฐาน CC5 ระบุ ไม่สร้างภาพบุคคลแทน atlas ตรวจผมและวัสดุหลังฟิตชุด ใช้ Blender สำหรับ geometry/UV/cloth ที่ต้องแก้จริง และ CC5 สำหรับตัวละครและผลทดสอบ runtime",
            "อ่านคู่มือชุดจาก cc5_plugin/CC5Bridge/GARMENT_CREATION.md ใน CC5 Characters และใช้ทะเบียนงาน/หลักฐานเดิม ไม่สร้างไฟล์สถานะซ้ำ",
            "อ่านมาตรฐานกลาง CC5: CC5 Characters/docs/production/THAI_CHARACTER_MASTER.md และเริ่มที่ Studio Hub → Tools → CC5 Workflow เพื่อเรียก Python กับตัวละครจริง",
            "ใช้ Ai-cc5.cmd preview และ garment next --json ตามประเภทงาน เลือกเครื่องมือหรือ Python เดิมสำหรับขั้นที่อนุญาต ไม่เขียนสคริปต์ใหม่แทนของเดิมโดยไม่จำเป็น",
            "สำหรับ CC5 Bridge ใช้ตัวรอผล Python เดิมที่ตรวจ Undo popup ระหว่างรอ; CC5_POPUP เป็นหลักฐานการจัดการหน้าต่าง ไม่ใช่ผลสำเร็จของงาน ตรวจ receipt เดิม ห้ามส่งคำสั่งซ้ำเมื่อผลยังไม่ชัด",
            "งานเสื้อแพตเทิร์นใช้ AC9 ตัวเดียว เริ่มที่ python scripts/AC9.py next จากโฟลเดอร์ Studio Hub ใช้ checklist อ่านการตรวจทุกขั้น ต่อด้วย --label ของรอบจริงและ start / run / angelo / capture / done ตามขั้นของ Preview ไม่ข้ามการตรวจหรืออนุมัติ สตูบี้อ่านผลจากการเรียกจริง",
            "ก่อนงานเสื้อผ้า อ่านหัวข้อมาตรฐานคุณภาพเสื้อผ้าและความเร็วใน THAI_CHARACTER_MASTER.md พร้อม GARMENT_CREATION.md ของ CC5 Studio และเลือก route ที่ตรงบอร์ดและได้รับอนุญาต: คลังเมชตรงแบบหรือแพตเทิร์นที่วัดตัวจริง; image-to-3D ไม่ใช่ชุดสำเร็จ",
            "คิดแบบช่างตัดเย็บ: แยกชิ้น ตะเข็บ ระยะเผื่อ ทิศผ้า ขอบคอ แขน ชายเสื้อ เอว/เป้า/ปลายขาตามแบบ มี geometry ของขอบและความหนาที่เห็นจริง ใช้ normal สำหรับฝีเข็ม/เส้นใยเล็ก ไม่ใช้ภาพแปะหรือผ้าแนบร่างแทนทรงจริง; ไม่เพิ่มปก/กระดุมถ้าไม่มีในแบบ",
            "ใช้เครื่องมือกลางทุกตัวละคร: Image-to-3D เลือก garment init --fit-profile preserve (default) เพื่อไม่บีบทรง; close เฉพาะแบบเข้ารูปจริง ตรวจ OBJ ทุกชิ้นด้วย mesh_quality.py ที่มีอยู่ (image route เรียกเอง) และตรวจภาพในขั้นเดิม; ห้ามทำสคริปต์เฉพาะตัวซ้ำถ้าเครื่องมือกลางรองรับอยู่แล้ว",
            "รอยเย็บเสื้อและกางเกงต้องปิดสนิทและเชื่อม topology ตามคู่แพตเทิร์นจริง ใช้ seam_finish.weld_seam และ mesh_quality.py --seams ตรวจขอบร่วม; รักษาช่องเปิดตามแบบ ตรวจหลัง Cloth Sim และท่าจริง ไม่ merge ทั้งชุดหรือใช้ภาพตะเข็บแทนรอยเย็บที่ติดกัน",
            "อ่านกฎบังคับงานเสื้อผ้าใน CC5Bridge/GARMENT_CREATION.md (ทบทวนงานสุนีย์ 2026-12-10): ข้อมูลชุดล่าสุดของผู้ใช้เป็นหลัก; ถ้าจะส่งใหม่พักของเดิม ไม่เดาแบบต่อ. AC9 Cloth Sim ใน Angelo โดยตรง ไม่เปิด Blender แยก สำหรับงานแพตเทิร์นที่สั่ง: ใช้ตัวจริงเป็น collider และคำสั่ง AC9 จัดวาง/เย็บ/จำลองจริง; Elastic Clothing Fit สำหรับเมชเดิมใช้ Exclusive Vertex Group Fit, ฟิตลำตัวก่อนล็อกแขนแล้วฟิตแขนแยก T-Pose; ใต้แขนขนานผิว เว้นระยะเล็กน้อยตามแบบ ไม่ดึงสามเหลี่ยม/เป็นเหลี่ยม; UVgami กาง UV, OpenClare retopology, CC5 ถ่ายน้ำหนัก. ไม่ใช้สคริปต์ทดแทนเครื่องมือที่ผู้ใช้สั่ง ไม่ถือแพตเทิร์นเป็นเสื้อเสร็จ; ตรวจทรงจริงและ readback ก่อน bind. นำเข้าชุดทีละชิ้นบนสำเนา: วิเคราะห์ทรงและใช้ท่าที่ฟิตเมชจริง เสื้อ T-Pose กางเกง A-Pose ขาแยกเป็นค่าแนะนำ กระโปรง/ผ้าซิ่นตามทรงเอวสะโพกและขา เดรสดูทั้งแขนและขา ไม่บังคับท่าเดียวทุกชุด; Dress สำหรับกระโปรง/เดรส และ Default/Cloth เมื่อยืนยันว่าเหมาะกับชิ้นจริง → Create Accessory ยังไม่ผูก → ตรวจทรง → Transfer Skin Weights แม่แบบตรงชนิด → ตรวจท่าเดิมและขยับจริง; ไม่ใช้ Conform. เสื้อเดิมที่ต้องถ่ายใหม่ Convert to Accessory → Bake Current Shape ไม่ใช่ Bake Subdivision. รักแร้เสียตั้งแต่ท่า T แก้ Mesh เฉพาะ Vertex Group และ Replace Mesh ปิด Replace UV เมื่อ topology/UV เดิมตรงกัน; ถ้าเสียเฉพาะตอนขยับแก้ Skin Weight เฉพาะจุด",
            "ใช้ขั้นตรวจเดิม ai_shape_qc/top/Q03/Q06/Q07 เทียบรูปหน้า/ข้าง/หลังและ crop จุดสำคัญจากหลักฐานเดิม; FIX ทรงและขอบก่อน UV 4K ไม่ผ่านจากการมีไฟล์อย่างเดียว",
            "Tools Catalog เป็นสารบัญเครื่องมือปัจจุบัน ไม่ใช่มาตรฐานผลิตใหม่: เปิดแท็บ Tools หรือ python scripts/workspace_tool_catalog.py search <คำค้น> / show <id>; ตรวจต้นทาง schema สิทธิ์และขั้น Preview จริงก่อนใช้ คัดลอกคำสั่งพร้อมแทนค่าจากงานจริงแล้วรันผ่าน Dino เดิมเท่านั้น; สคริปต์ที่พบแต่ยังไม่รับรองไม่ใช่คำสั่งพร้อมใช้ อย่านำตัวอย่างเก่ามาแทนงานใหม่; รีเฟรชค้นเครื่องมือใหม่ก่อนเขียนซ้ำ",
            "รายละเอียดชุด: แสดงขั้น top เดิม ไม่สร้าง gate เพิ่ม; กระดุม ตะเข็บ ปก สาบ ขอบแขน ขอบเอว กระเป๋า และชั้นผ้าที่มีจริงตามแบบ ให้คงความหนาและขอบมน อ่านรูปทรงและรายละเอียดได้ชัด; ใช้ชิ้น Mesh จริงสำหรับชั้นผ้าหรือขอบที่ยื่นจนมีผลต่อ silhouette, ใช้ Normal/Height สำหรับสันเล็ก ฝีเข็ม และ texture; เลือกเครื่องมือจาก Tools หมวดรายละเอียดชุด; รักษา UV และ material slot ตามงานจริง; ไม่ทำให้ทั้งเสื้อหนาหรือบังคับเพิ่มกระดุม/กระเป๋าที่ไม่มีในแบบ ไม่ย้อนวิธีฟิตหรือ QA 9 มุมที่เพิ่งปรับใหม่",
            "UV เสื้อผ้า: fabric / uv_map / bump มาจาก garment flow เดิม ไม่ใช่ gate เพิ่ม. ยึดชิ้นและช่องวัสดุจริง: uv_layout_map.py, verified_parts.json, uv_map_details.txt; ยืนยัน ID และชื่อไทย/อังกฤษกับ Mesh จริงทุกชิ้น ป้ายอยู่พื้นที่ว่างไม่ทับผ้า. ใช้ split-uv และ material_base_colors.json เมื่อแยกช่องวัสดุตามรอบจริง; ให้ AI แก้เฉพาะ Texture ที่สั่งโดยรักษา layout เดิม. ไม่เพิ่มชิ้นผ้า กระดุม ผม หรือ Normal จากตัวอย่างเก่า",
            "เส้นทางผลิตเดียวต่อชุด (2026-12-10): คำสั่งล่าสุด 2026-12-10: ยกเลิก Forma/Rust สำหรับการสร้าง ฟิต และตรวจเสื้อผ้าทั้งหมด ไม่ย้ายงาน AC9 ไป Forma ต่อ. ใช้ Angelo + AC9 และ CC5 ตามเส้นทางเดิมจนจบ เก็บ Mesh/UV/material ในเจ้าของเดิม ไม่สลับโปรแกรมเพื่อสร้างภาพ. เก็บ Forma ไว้สำหรับพร็อพ/ฉาก/โมเดล hard-surface อื่นเท่านั้น ไม่ถอนการติดตั้งและไม่ลบหลักฐานเดิม.",
            "ตรวจเสื้อผ้าแบบภาพเดียว: ตรวจภาพรวมครั้งเดียวต่อ mesh/pose revision: จากฉากจริงใน Blender หรือ CC5 ที่กำลังทำงาน ให้จับหน้า หลัง ซ้าย ขวา รักแร้ซ้าย/ขวา บ่าไหล่ซ้าย/ขวา เอว/ชายเสื้อเป็นชุดเดียวและรวมในภาพเดียวด้วยการรวมภาพปกติ; ใช้ภาพมุมที่มีอยู่แล้ว ไม่เปิดฉากหรือส่งออก Mesh ใหม่เพื่อดูซ้ำ. หากต้องเรนเดอร์หลักฐานจาก OBJ ที่มีอยู่แล้ว ใช้ tools/garment_pipeline/blender/render_views.py เส้นทางเดิมใน Blender หนึ่งรอบสำหรับมุมที่รองรับ และภาพใกล้ที่วัดจากฉากจริงเมื่อจำเป็น. ไม่ใช้ Forma หรือ qa_sheet.py สำหรับชุด. ผูกหลักฐานกับ mesh/pose/revision และ hash จริง; ใช้ผลเดิมเมื่อข้อมูลไม่เปลี่ยน ตรวจใหม่เฉพาะจุดที่แก้และรวมภาพที่เกี่ยวข้องก่อนให้ AI ตรวจหนึ่งครั้ง. ยังตรวจตะเข็บ การชน UV วัสดุ Skin Weight การเคลื่อนไหว และ approval ตามเกตเดิม ไม่ถือภาพเรนเดอร์เป็น PASS.",
            "Live Workspace สำหรับ QA: ใช้ scope ของเรื่อง/ตัวละคร/ขั้นจริง. ทุกการเรียก Dino จริงในงาน CC5 ให้แนบ metadata.workspace={workflow:'cc5',story,actor,step,label,reason}; label เป็นคำกริยาสั้นภาษาไทยที่บอกสิ่งที่กำลังทำ เช่น เตรียมดำเนินการ, สร้างใบหน้า 3D, ฟิตชุด, ตรวจ QA, ส่งออก iAvatar และเปลี่ยน label ทุกครั้งที่เปลี่ยนขั้น. Studio Hub ใช้ label นี้แสดงสถานะและท่าทำงานของ Dino; ถ้าไม่มี label จะแสดง step ID จริง. ใส่ display_safe=true เฉพาะคำสั่ง/ผลที่ตรวจแล้วว่าไม่ลับ. เก็บภาพรวมจาก Blender/CC5 และรายงานจริงใต้ runs/<story>/actor_evidence/<actor>/; ใช้ preview_images.json เดิมผูก step, label, path สัมพัทธ์, sha256 โดยรักษารายการเดิมและตรวจ actor/story. ไม่สร้าง PASS หรือแก้สถานะ Preview จากการมีรูป; ไม่เรียกตัวสร้างภาพ Forma สำหรับงานชุด.",
            "ลดเวลาจริง: อ่านสถานะและหลักฐานแบบ batch วัดร่างที่ไม่เปลี่ยนครั้งเดียว ใช้ซ้ำเฉพาะผลตรงรอบ ไม่สร้างรูป/UV/เรนเดอร์ซ้ำ ไม่วน smooth/push เมื่อแพตเทิร์นผิด ใช้ native tools เดิม; บันทึกเวลาแต่ละช่วงจากผลจริงและจุดรอ ไม่ตั้งเวลาเองหรือข้าม approval",
            "ถ้าจำเป็นต้องใช้ UI fallback ใน CC5 ให้บันทึกก่อนด้วย Ai-cc5 route-gap --step <ขั้น> --operation <งาน> --python-attempt <คำสั่งหรือผลตรวจ API> --error <ข้อจำกัดจริง> --fallback <วิธี UI ที่จำเป็น> --evidence <log/หลักฐาน> แล้วอ่าน Ai-cc5 timing เพื่อรวมคอขวดและรายการที่ยังแปลงเป็น Python ไม่ได้; ไม่เปลี่ยนสถานะผ่านและไม่อนุญาตเพิ่มสิทธิ์เอง",
            "ก่อนเริ่มตัวละครแต่ละรอบ อ่านขอบเขตแล้วประมาณเวลาเป็นนาทีด้วย AI ตามความซับซ้อน ใช้ Ai-cc5 timing --goal-minutes <นาที> --basis <เหตุผล> เพื่อบันทึกเวลาเริ่มจริงและเป้าหมาย ไม่ใช่ timeout; อ่าน Ai-cc5 timing หลังแต่ละช่วงและเมื่อจบ สรุปขั้นช้าที่สุด เวลาที่เกิน เหตุผลจริงจาก log และช่วงที่ยังระบุสาเหตุไม่ได้ ห้ามเดาว่ารอ AI หรือผู้ใช้โดยไม่มีหลักฐาน; ใช้ข้อมูลแก้คอขวดรอบต่อไป",
            "งานตัวละครเดิมที่มี recipe ตรงรอบใช้ Ai-cc5 do --continue --allow-cc5 เฉพาะเมื่อได้รับอนุญาตให้ทำขั้น live; ทำขั้นเดิมแยกกันและหยุดก่อนส่งภาพ/อนุมัติ/ส่งออก/QA เชิงภาพ ไม่ใช้แทนการออกแบบหน้าใหม่หรือแก้ชุดด้วย AI",
            "ซ่อมรักแร้/ใต้วงแขน/ข้างอกและผ้าทะลุ: อ่าน CC5Bridge/SLEEVE_REPAIR.md และ GARMENT_REPAIR.md ตัวเดิมก่อนแก้; ตรวจ T-Pose, A-Pose, ปล่อยแขน และ Arm Calibration/เฟรมที่เสียจริงทั้งซ้ายขวา หน้า ข้าง หลังและเฉียง แยก Mesh/ตะเข็บจาก Skin Weight. งานสร้างชุดใหม่หรือฟิตใหม่ที่ผู้ใช้สั่งถ่ายน้ำหนักใหม่ ให้ใช้ OBJ ไม่มี Skin Weight ฟิตทรงบนผิวตัวจริงในท่าเดียวกัน เกลี่ยรักแร้/ข้างอกก่อนนำเข้า Accessory ตรวจทรงก่อน Transfer Skin Weights ใหม่ ห้ามวนรักษาน้ำหนักเดิม; เฉพาะงานซ่อมที่ต้องคงน้ำหนักเดิมและชุดรองรับ ให้เรียก backend เดิม cc5_garment_multi_pose.run(output_root, kit.BLENDER, profile=\"arms\", poses=...) ผ่าน Python ภายใน CC5 บนสำเนาและเลือกชิ้นจริง ไม่ต้องกดเมนูเดิม; ใช้ profile auto สำหรับชุดทั่วไป ตรวจ fit_report.json และ readback_report.json พร้อมภาพจริง ไม่ผ่านจาก Shade Smooth หรือซ่อนผิว ไม่ถ่ายน้ำหนักทั้งตัวซ้ำเพียงเพราะผ้าชน. ไม่ผ่านให้แก้เฉพาะจุดในแถว wear/Q03/Q06 เดิม ก่อน texture หรือส่งงานตามลำดับที่เกี่ยวข้อง; ห้ามสร้าง PASS จากไฟล์อย่างเดียว",
        "งานชุดที่ลงทะเบียนแล้วใช้ Ai-cc5 garment run --continue เมื่อได้รับอนุญาตให้รันต่อเนื่อง: เรียกสคริปต์ทีละขั้นตามมาตรฐานเดิม บันทึกผลแยกทุกแถวทันที ไม่รวมขั้นและไม่รอ AI ระหว่างงานเชิงกลที่ผ่านตัวตรวจเดิม หยุดที่ต้องตรวจภาพ งานออกแบบ ข้อผิดพลาด งานที่ผลไม่แน่นอน หรือด่านอนุมัติ",
            "ถ้าขั้นที่เลือกมีเครื่องมือผูกไว้ ให้ดูเส้นทางใน Live Code; แผนกับคำสั่งที่รันจริงต้องแยกกัน",
            "ผูกกิจกรรมกับ workflow=cc5 และ story, actor, step ของงานจริงตาม Preview; ชื่อจาก Dropdown เป็นตัวเริ่มต้น ไม่ล็อก step หรือ actor ตลอดคิว เมื่อจบตัวละครปัจจุบันตามมาตรฐานให้ใช้เส้นทางคิวเดิมเลือกตัวถัดไปที่เตรียมพร้อมและอยู่ในขอบเขตที่ผู้ใช้อนุญาต ห้ามย้อนกลับไปทำตัวที่ผ่านแล้วหรือเดาคิวขึ้นเอง",
            "งานครบคิว: ไม่หยุดเพียงเพราะ Fit เสร็จ ให้เดินทุกขั้นที่ยังค้างจนถึงภาพตรวจ อนุมัติ ส่งออก iAvatar เปิดกลับ QA และ tidy ตาม Preview จริง ใช้ปุ่มอนุมัติและทำต่อหรือคำสั่งอนุมัติเดิมเพื่อส่งออกและเริ่มตัวถัดไปตามสิทธิ์ของระบบ ไม่ถามชื่อหรืออนุญาตซ้ำในขั้นที่ได้รับอนุญาตแล้ว; ด่านอนุมัติภาพของแต่ละตัวและข้อจำกัดจริงยังคงอยู่; เมื่อผ่านด่านแล้วดำเนินต่อทันที ไม่จบเพียงรายงานสถานะ",
        ]
    else:
        guide += [
            "=== iClone: มาตรฐานและเครื่องมือ ===",
            "อ่าน AGENTS.md, docs/rules.md และ work-standard.md กับ script-catalog.md ใน references ของ iClone Story Tools",
            "ที่ตั้ง references: plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references/ ภายใน iClone Story Pipeline; อ่าน workflow-checklists.md ทั้งเก้าขั้น และ terminal-tools.md; ใช้ skill_info section=index เพื่อสำรวจ signature, version, sections และ plugin_capabilities เพื่อยืนยัน native ที่โหลดจริง อ่าน sections ที่เกี่ยวข้องก่อนใช้",
            "ทาง CLI ที่คู่มือยืนยัน: C:/RGBMoCap/runtime/python.exe -B -X utf8 mcp_server/server.py --cli skill_info จากโฟลเดอร์ iClone Story Pipeline (ตรวจ path และ help จริงก่อนใช้); ส่ง JSON ตาม schema ที่ค้นพบ ไม่ใช้ตัวรันใหม่",
            "เก้าขั้นกลาง: 1 บทและแผนจากเสียง/Storyboard พร้อม time-frame/acting/camera/continuity; 2 ฉากและตัวละคร; 3 เสียง; 4 การแสดงและโมชั่นรวม Look At และ Motion Face; 5 ลิปซิงก์; 6 พร็อพและฉาก; 7 กล้องและแสง; 8 ตรวจทั้งท่อนจริง; 9 เซฟและส่งมอบตาม gate",
            "เริ่มท่อนใหม่ให้ใช้ prepare_prompt ตามเรื่อง/ท่อน อ่านเสียงถอดข้อความ การ์ดจริง เครื่องมือและเกณฑ์ตรวจ ส่งบรีฟรายช็อตก่อนสร้างบอร์ด; งานเดิม resume จากใบงานเดิม ไม่สร้างบอร์ดหรือทำบรีฟซ้ำเมื่อมีของตรงรอบแล้ว",
            "ก่อนแก้ฉาก ตรวจตัวละครและวัตถุจริงพร้อม ID, frame range, Switch, clip และกล้องตามการ์ด; ใช้เครื่องมือที่ลงทะเบียนและ dry-run ตามที่กำหนด ถ่ายหลักฐานหลังแก้และ repair_check เฉพาะส่วนที่แก้ ไม่ใช้ Python Live/Preview ที่เลิกใช้หรือ raw bridge ข้าม gate",
            "เลือกโมชั่นจากคลังที่ตรงการแสดงก่อน ไม่วนค้นนาน; หากต้องสร้างใหม่ใช้เส้นทางวิดีโอ/RGB MoCap ที่ได้รับอนุญาตและตรวจผลก่อน retarget; ไม่ใช้ท่ายืนเฉยแทนการแสดงตามบท ไม่เปลี่ยนช็อตข้างเคียง",
            "Forma สำหรับ hard-surface ที่เหมาะสมก่อน Blender; Blender สำหรับเมชซับซ้อน UV rig วัสดุ และการแปลงตามคู่มือ; ตรวจขนาด แกน pivot texture และหลักฐานจริงก่อนนำเข้า",
            "ก่อนส่งมอบ ตรวจทั้งท่อนด้วย playback/เสียง/ภาพจริงและเกณฑ์ทั้งเก้า บันทึก canonical project เดิมตาม save_progress; render เฉพาะเมื่อผ่านเงื่อนไขและได้รับคำสั่งอนุมัติตรงเรื่อง/ท่อน ตรวจ path ขนาดไฟล์ ระยะเวลาและ metadata ผลจริง",
            "เริ่มหรือกลับเข้างานด้วย central_work_standard (start/resume) ตามเรื่องและท่อนจริง อ่านการ์ดของช็อตและขั้นที่อนุญาต",
            "ใช้ scene_command หรือเครื่องมือเดิม พร้อม workflow={story, part, shot} ตามการ์ด ทำครั้งละหนึ่งขั้นและหนึ่งช็อต แล้วใช้ repair_check ของงานนั้น",
        ]
    guide += [
        "",
        "ไม่ผูกกับ AI หรือผู้ให้บริการรายใด: ChatGPT, Codex, Claude หรือ AI อื่นที่มีสิทธิ์เข้าถึงเครื่องมือ ให้เลือก MCP ที่มีอยู่หรือ Terminal/CLI ของโปรเจกต์โดยตรง ไม่จำเป็นต้องผ่าน Dino",
        "Live Code เป็นหน้าดูการรันจริง ไม่ใช่ช่องสั่งงานหรือสิทธิ์เพิ่ม: ใช้ทางเข้ามาตรฐานเดิมที่มีหลักฐานการรัน ไม่สร้างตัวรันหรือคิวใหม่",
        ("สำหรับ iClone ใช้ Story Tools MCP หรือ mcp_server/server.py --cli ของโปรเจกต์โดยตรงตาม schema จริง พร้อม workspace_plan และ run_id/task_id เมื่อรองรับ" if not is_cc5 else "สำหรับ CC5 ใช้ Ai-cc5.cmd และ Python กลางที่ Studio Hub → Tools → CC5 Workflow เรียกจากหน้าต่างนี้จาก Terminal หรือผ่าน MCP ที่มีสิทธิ์ ตรวจคู่มือและ receipt จริงของขั้นนั้น"),
        "ถ้าเส้นทางใดไม่ส่งโค้ด/Output จริงเข้า Live Code ให้ระบุช่องว่างการติดตามตามจริง ไม่บังคับเปลี่ยน AI ไม่เขียนสถานะจำลอง และไม่รันงานซ้ำเพื่อให้ขึ้นหน้าจอ",
        "ก่อนรัน ระบุว่าจะทำขั้นไหน ใช้เครื่องมืออะไรและขอบเขต " + scope_keys + "; ระหว่างรันให้หน้าต่างเดิมแสดงคำสั่ง สถานะ เวลา และ Output ที่มาจากตัวรันจริง",
        "ขึ้น ‘กำลังทำงาน’ เฉพาะตอนที่รันจริง ถ้าตัวรันไม่ส่งสถานะหรือคำสั่ง ให้บอกข้อจำกัด ไม่สร้างบันทึกแทนและไม่ใช้ประวัติงานอื่น",
        "เมื่อมีไฟล์ผลจริง ให้เก็บในโฟลเดอร์หลักฐานของงาน และให้รูปขึ้นใน Preview ไม่ต้องเปิดหน้าต่างใหม่ แยก ‘ได้ไฟล์แล้ว’ จาก ‘ผ่านมาตรฐานแล้ว’",
        "อย่าเปิด GPU/ใช้เครดิต ส่งข้อมูลออก เซฟทับ เรนเดอร์ หรือข้ามขั้นอนุมัติจากข้อความนี้เอง อย่าแสดงข้อมูลลับในคำสั่งหรือ Output",
        "รายงานสั้น ๆ: ขั้น | เครื่องมือ | ผลจริง | หลักฐานหรือจุดติด",
    ]
    if is_cc5:
        guide.extend(cc5_prompt_standard_sections(Path(cc5_root) if cc5_root is not None else tool_catalog.portable.cc5_root(ROOT)))
    return tool_catalog.portable_text(ROOT,"\n".join(guide))


def _briefing_files(root,story,part):
    """Fingerprint only the exact selected source and existing review; no new state."""
    root=Path(root).resolve()
    if not isinstance(story,str) or not story.strip() or story.startswith("_") or story in (".","..") or any(c in story for c in '/\\:*?"<>|\x00') or type(part) is not int or part<1:
        raise ValueError("เลือกเรื่องจริงและท่อนที่เป็นจำนวนเต็มก่อนกด Prompt")
    paths=[root/"stories"/(story+".json"),root/"parts"/f"{story}_{part}.json",root/"paths.local.json"]
    base=(root/"deliverables"/story).resolve()
    if root not in base.parents:raise ValueError("Review outside project")
    paths.extend(sorted(base.glob(f"ท่อน{part}_*/ท่อน{part}_บันทึกตรวจงาน.json")))
    result=[]
    for f in paths:
        f=f.resolve()
        if root not in f.parents:raise ValueError("Briefing source outside project")
        result.append((str(f),hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None))
    return tuple(result)

def _brief_owner(root):
    # Same actual source owner as the registered prepare_prompt action.
    source=Path(root).resolve()/"mcp_server/central_work_standard.py"
    module_spec=importlib.util.spec_from_file_location("workspace_full_part_owner",source)
    if module_spec is None or module_spec.loader is None:raise ValueError("ไม่พบเจ้าของ prepare_prompt")
    owner=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(owner)
    return owner

def _build_part_brief(root,story,part):
    return _brief_owner(root).build_part(root,story,part)

def _build_intake_brief(root):
    return _brief_owner(root).build_intake(root)


DOT_NAMES=(("script","\u0e1a\u0e17"),("plan","\u0e41\u0e1c\u0e19"),("audio","\u0e40\u0e2a\u0e35\u0e22\u0e07"),("lip","Lip Sync"))
DOT_COLORS={"green":"#20cf64","red":"#ef4444","gray":"#a5adb8"}
def exact_source_files(root,target):
    story,part=target
    if story not in stories(root) or part not in parts(root,story):raise ValueError("Unknown part")
    registry=read_object(root/"stories"/(story+".json"))
    p=root/"parts"/f"{story}_{part}.json"
    spec=read_object(p) if p.is_file() else {}
    if spec and (spec.get("story")!=story or str(spec.get("part"))!=str(part)):raise ValueError("Part identity mismatch")
    from mcp_server.openplugin import storyboard_plan as bp
    audio_dir=registry.get("audio_dir") or ("{DESKTOP}/"+story+"/\u0e40\u0e2a\u0e35\u0e22\u0e07\u0e17\u0e35\u0e48\u0e15\u0e31\u0e14\u0e41\u0e25\u0e49\u0e27")
    wav=spec.get("wav") or str(audio_dir).rstrip("/\\")+"/\u0e17\u0e48\u0e2d\u0e19"+str(part)+".wav"
    paths=[root/"stories"/(story+".json"),root/"paths.local.json",p]
    resolved={}
    for key,value in (("script",registry.get("script_docx")),("wav",wav),("project",spec.get("project"))):
        if not isinstance(value,str) or not value:continue
        try:
            q=bp.expand(root,value);paths.append(q);resolved[key]=q
            if key=="wav":paths.append(q.with_suffix(".json"))
        except (OSError,ValueError,TypeError):pass
    return spec,wav,paths,resolved

def part_signals(root,target,w,record):
    dots={k:"gray" for k,_ in DOT_NAMES}
    speech=w.get("speech_requirements") or {}
    if not target:return dots,speech
    try:
        spec,wav,_,paths=exact_source_files(root,target)
        if "script" in paths and paths["script"].is_file() and paths["script"].stat().st_size>0:dots["script"]="green"
        board=w.get("storyboard") or {}
        if board.get("ready") is True:dots["plan"]="green"
        if board.get("audio_status")=="validated":dots["audio"]="green"
        if not spec:
            from mcp_server.openplugin import storyboard_plan as bp
            import wave
            try:
                _,_,_,segments=bp.source(root,{"wav":wav})
                dots["audio"]="green";speech=bp.speech_requirements({},segments,True)
            except (OSError,ValueError,KeyError,TypeError,EOFError,wave.Error):pass
        if speech.get("status") in ("required","required_unmapped"):
            dots["lip"]="red"
            keys={(v.get("shot"),v.get("actor")) for v in speech.get("windows",[])}
            fp=speech.get("review_fingerprint")
            if (record and record.get("story")==target[0] and str(record.get("part"))==str(target[1])
                and speech.get("status")=="required" and speech.get("source_validated") and not speech.get("issues")
                and speech.get("plan_complete") and fp and keys):
                from mcp_server.openplugin.live_standard import proof
                if all(proof(record,root,shot,actor,"lipsync_playback",fp) for shot,actor in keys):dots["lip"]="green"
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,ImportError,EOFError):pass
    return dots,speech


def part_overview_row(part,worksheet):
    """Summarize only the canonical exact-part evidence, not history or prompt prose."""
    dots=worksheet.get("dots") or {}
    speech=worksheet.get("speech_requirements") or {}
    state=speech.get("status","unknown")
    return {"part":part,"dots":{k:dots.get(k,"gray") if dots.get(k) in DOT_COLORS else "gray" for k,_ in DOT_NAMES},
            "speech_status":state if state in ("required","required_unmapped","not_required") else "unknown",
            "windows":len(speech.get("windows") or [])}

def summarize_story_signals(story,rows):
    rows=sorted(rows,key=lambda r:r["part"])
    total=len(rows)
    counts={k:sum(r["dots"].get(k)=="green" for r in rows) for k in ("script","plan","audio")}
    required=[r for r in rows if r["speech_status"] in ("required","required_unmapped")]
    unknown=[r["part"] for r in rows if r["speech_status"]=="unknown"]
    pending=[r["part"] for r in required if r["dots"].get("lip")!="green"]
    colors={k:"green" if total and n==total else "gray" for k,n in counts.items()}
    colors["lip"]="red" if pending else "green" if required and not unknown else "gray"
    return {"story":story,"total":total,"counts":counts,"colors":colors,"rows":rows,
            "lip_parts":[r["part"] for r in required],"lip_windows":sum(r["windows"] for r in required),
            "lip_pending":pending,"lip_unknown":unknown}

def story_overview_text(summary):
    if not summary or not summary.get("total"):return ""
    c=summary["counts"];n=summary["total"]
    lines=[summary["story"]+" | "+f"Sources: script {c['script']}/{n} | plan {c['plan']}/{n} | audio {c['audio']}/{n}",
        "Lip Sync planned / recorded source windows (not playback QA):"]
    for r in summary["rows"]:
        lines.append(f"Part {r['part']} | {r['speech_status']} | {r['windows']} windows | {r['dots']['lip']}")
    return "\n".join(lines)

def speech_plan_text(speech):
    status=speech.get("status","unknown")
    labels={"required":"\u0e15\u0e49\u0e2d\u0e07\u0e17\u0e33/\u0e15\u0e23\u0e27\u0e08",
        "required_unmapped":"\u0e23\u0e2d\u0e1c\u0e39\u0e01\u0e1c\u0e39\u0e49\u0e1e\u0e39\u0e14",
        "not_required":"\u0e44\u0e21\u0e48\u0e08\u0e33\u0e40\u0e1b\u0e47\u0e19",
        "unknown":"\u0e22\u0e31\u0e07\u0e44\u0e21\u0e48\u0e17\u0e23\u0e32\u0e1a"}
    lines=["Lip Sync: "+labels.get(status,"unknown")]
    for v in speech.get("windows",[]):
        for a in v.get("audio_windows") or [v]:
            lines.append(f"{v['shot']} | {v['actor']} | {a['seconds'][0]:.3f}-{a['seconds'][1]:.3f}s | F{a['frames'][0]}-{a['frames'][1]} | segment "+str(a.get("segment_id",v.get("segment_ids",[])))+(" | verify speaker from WAV" if v.get("speaker_check_required") else ""))
    lines.extend(speech.get("issues",[]))
    return "\n".join(lines)

def final_review_prompt(story,part,speech):
    args=json.dumps({"story":story,"part":part,"action":"review"},ensure_ascii=False)
    return ("# Final review / \u0e15\u0e23\u0e27\u0e08\u0e07\u0e32\u0e19\u0e23\u0e2d\u0e1a\u0e2a\u0e38\u0e14\u0e17\u0e49\u0e32\u0e22\n"
        "Review only this exact story and part. Verify actual scene and no other writer. "
        "Call central_work_standard with "+args+". Use existing whole-part review, not a production replay. "
        "Watch and listen to the actual full part against the storyboard: framing, motion, continuity, lights, expression, props, cuts, sound. "
        "Inspect Project Sound and listen to the real cut WAV; do not infer success from track metadata. "
        "Read fresh speech_requirements; verify speaker, viseme timing and actual audiovisual playback for every required actor/shot/segment. "
        "Resolve unknown/unmapped speech against actual audio and plan. Do not lip-sync narration/listeners. "
        "Report only evidenced pass/fail/pending and exact affected frames. No automatic repair, save, render or approval. "
        "If repair is separately authorized, use scoped repair_check and review changed result. "
        "For Lip Sync green on a verified canonical saved scene, use existing part review live_checks entries for each required shot/actor covering all windows: "
        "shot, actor, check=lipsync_playback, fingerprint=fresh speech_requirements.review_fingerprint, result=pass, "
        "observation=actual speaker/timing/playback result, evidence=actual file path, evidence_sha256=actual file SHA256. "
        "Never fabricate evidence; if saved revision or any window is unverified keep red. Use existing review owner, not a second ledger. "
        "Existing internal production gates and explicit render authorization remain. Refresh this plan snapshot before action.\n\n"+speech_plan_text(speech))

def part_progress_text(data):
    """Present the existing owner's read-only state, never infer a PASS."""
    target=data.get("target")
    if not target:return "เริ่มงาน: เลือกเรื่องและท่อนที่ต้องการ หรือกด Prompt ฉบับเต็มเมื่อยังไม่มีเรื่อง"
    worksheet=data.get("worksheet") or {}
    steps=worksheet.get("steps") or []
    board=worksheet.get("storyboard") or {}
    lines=[f"{target[0]} · ท่อน {target[1]}"]
    duration=board.get("duration_seconds")
    if isinstance(duration,(int,float)):lines.append(f"เสียงจริง {duration:.2f} วินาที · {len(board.get('cards') or [])} ช็อต")
    first=next((r for r in steps if r.get("status")!="pass_recorded"),None)
    if first:lines.append(f"ยังไม่ผ่านขั้น {first.get('step')}: {first.get('title','')} ({STATUS.get(first.get('status'),first.get('status'))})")
    elif steps:lines.append("ครบตามบันทึก — ยังต้องตรวจหลักฐานจริงก่อนส่งมอบ")
    else:lines.append(str(worksheet.get("notice") or "ยังไม่มีผลตรวจท่อนนี้"))
    issues=board.get("issues") or []
    if issues:lines.extend(["จุดติดจากมาตรฐานกลาง:"]+["• "+str(v) for v in issues])
    if first and first.get("step") in range(1,10):
        lines.append("Producer next: central_work_standard(action=producer_next) · อ่านขั้น "+str(first["step"])+" และชื่อช็อตจริงจากเจ้าของมาตรฐาน")
    speech=worksheet.get("speech_requirements") or {}
    if speech:lines.extend(["",speech_plan_text(speech)])
    owner=data.get("producer_goal") or {}
    if owner.get("lease") or owner.get("status") in ("in_flight","pause_requested","reconcile_required","unreadable"):
        lines.append("Existing execution ownership or unresolved work: inspect actual results before assigning another writer.")
    return "\n".join(lines)


def prompt_scope_key(mode,selected):
    if mode=="iClone":return (mode,selected.get("story"),selected.get("part"))
    return (mode,selected.get("story"),selected.get("actor"),selected.get("step"))

def build_workspace_prompt(root,mode,selected):
    """No UI or writes. Full source brief plus task-specific catalog, never silently truncate."""
    root=Path(root).resolve()
    if mode=="CC5":
        catalog=build_catalog_prompt(mode,selected,cc5_root=tool_catalog.portable.cc5_root(root))
        intake=("## เริ่มงาน CC5\nถามเฉพาะบท/ชื่อเรื่อง ตัวละคร และข้อมูลอายุหรือแบบที่ยังขาด แล้วค้นไฟล์ใน {DRIVE} จาก paths.local.json ของเครื่องจริง; ไม่ใช้เรื่องหรือตัวละครเก่าแทน. ถ้ามีงานที่ผู้ใช้เลือกแล้วให้ยึดขอบเขตนั้นและตรวจ Preview จริงก่อนทำ. ห้ามเดาหรือเลือกตัวแรกในรายการ.\n\n"
                if not selected.get("story") or not selected.get("actor") else "")
        return tool_catalog.portable_text(root,_brief_owner(root).production_contract()+"\n\n"+intake+catalog+"\n\n"+tool_catalog.prompt_routes(root,mode))
    if mode!="iClone":raise ValueError("Unknown workflow")
    story,part=selected.get("story"),selected.get("part")
    if part is None:
        # No task selected: copy the full intake prompt, not an invented story or a short generic catalog.
        brief=_build_intake_brief(root)
        if not isinstance(brief,str) or not brief.strip():raise ValueError("ไม่ได้รับ Prompt เริ่มงาน")
        planned=""
        if story:
            if story not in stories(root):raise ValueError("ไม่พบทะเบียนเรื่องที่เลือก")
            plan=read_object(root/"stories"/(story+".json"))
            if plan.get("name")!=story:raise ValueError("ทะเบียนเรื่องไม่ตรง")
            planned="\n\n## เรื่องที่เลือกแล้ว: "+story+"\nใช้แผนแบ่งท่อนที่มีอยู่ ไม่แบ่งใหม่ ไม่ถามชื่อเรื่องหรือความยาวที่ระบุแล้ว เลือกเฉพาะท่อนที่ผู้ใช้ต้องการจากรายการจริง: "+json.dumps([{k:x[k] for k in ("n","master","content","status") if k in x} for x in plan.get("parts",[]) if isinstance(x,dict)],ensure_ascii=False,indent=2)
        return tool_catalog.portable_text(root,brief+planned+"\n\n## เครื่องมือและขอบเขตจาก Studio Hub ปัจจุบัน\n"+build_catalog_prompt(mode,selected)+"\n\n"+tool_catalog.prompt_routes(root,mode))
    start=_briefing_files(root,story,part)
    brief=_build_part_brief(root,story,part)
    catalog=build_catalog_prompt(mode,selected)
    if _briefing_files(root,story,part)!=start:
        raise ValueError("ข้อมูลเรื่อง/ท่อน/ใบตรวจเปลี่ยนระหว่างสร้าง Prompt กรุณากดใหม่")
    if not isinstance(brief,str) or not brief.strip():raise ValueError("prepare_prompt did not return the actual brief")
    entry={"story":story,"part":part,"action":"resume","compact":True,
           "workspace":{"reason":"เริ่ม / ทำต่อ จาก Prompt ของ Studio Hub"}}
    return tool_catalog.portable_text(root,("\u0023 STUDIO HUB — คำสั่งผลิต iClone ฉบับเต็ม\n"
            f"งานที่เลือก: {story} ท่อน {part}. ทำท่อนนี้ทั้งหมดตามคำสั่งล่าสุด ไม่แบ่งเรื่องใหม่ ไม่ขอชื่อเรื่อง/ความยาวที่แผนจริงระบุแล้ว. ถ้าท่อนนี้ยังไม่มี spec ให้เตรียมจากบทและเสียงของช่วงที่เลือกตามขั้น 1. ข้อมูลท่อนข้างเคียงใช้เพื่อ continuity เท่านั้น. "
            "\n\n## คำสั่งแรกเมื่อผู้ใช้สั่งให้ผลิตหรือทำต่อ\n"
            "ถ้าท่อนนี้มีบรีฟและบอร์ดเดิมแล้ว ให้เรียก central_work_standard ผ่าน Story Tools/MCP หรือ Dino CLI ทันที "
            "ด้วย JSON ด้านล่าง นี่คือคำสั่งเดียวกับปุ่ม เริ่ม / ทำต่อ จึงไม่ต้องให้ผู้ใช้หรือ AI คลิกปุ่มซ้ำ. "
            "อ่าน allowed_step, next_action และผลฉากจริง แล้วทำขั้นที่อนุญาตตามใบงาน.\n"
            +json.dumps(entry,ensure_ascii=False)+"\n"+tool_catalog.PART_RUN_GUIDE+"\n"
            "ถ้าไม่มี MCP Story โดยตรง ให้ใช้ Dino Shell ที่เชื่อมเครื่องนี้: executable={RGBMOCAP_ROOT}/runtime/python.exe, "
            "cwd={STORY_ROOT}, arguments แยกรายการเป็น -B, -X, utf8, mcp_server/server.py, --cli, central_work_standard, JSON ข้างบนหนึ่ง argument. "
            "compact=true อ่านผลขั้นที่ค้างแบบย่อ ส่วนการ์ดรายช็อตให้อ่านเฉพาะตอนจะทำช็อตนั้น.\n"
            "ถ้าเป็นท่อนใหม่ที่ยังไม่ได้ส่งบรีฟ ให้เรียก prepare_prompt และส่งบรีฟตามกฎเดิมก่อนสร้างบอร์ดหรือแก้ฉาก. "
            "ถ้าผู้ใช้ขอเฉพาะ Prompt ให้ส่งข้อความเท่านั้น.\n\n"
            "แหล่งหลักคือ prepare_prompt / central_work_standard ของเรื่องและท่อนด้านล่าง. "
            "การเลือกแถว ขั้น หรือช็อตที่สังเกตในหน้าจอเป็นข้อมูลประกอบ ไม่ใช่การอนุมัติแก้ไขหรือเรนเดอร์; "
            "ใช้คำสั่งล่าสุดของผู้ใช้และ gate ปัจจุบันเท่านั้น. "
            "อ่าน source_blockers ก่อนลงมือ; ไม่ใช้ Codex โดยไม่ได้รับอนุญาต; "
            "การคัดลอกข้อความไม่ใช่การรันเครื่องมือ.\n\n"
            +brief+"\n\n## เครื่องมือและขอบเขตจาก Studio Hub ปัจจุบัน\n"+catalog+"\n\n"+tool_catalog.prompt_routes(root,mode)))


_DISPLAY_CONTROL={i:None for i in range(32) if i not in (9,10,13)}

def safe(v,limit=16000):
    if not isinstance(v,str):return ""
    if SECRET.search(v):return MASK
    v=v.translate(_DISPLAY_CONTROL)
    return v[:limit]+("\n[display truncated]" if len(v)>limit else "")

def safe_object(v,depth=0):
    if depth>7:return "[nested detail omitted]"
    if isinstance(v,str):return safe(v,16000)
    if v is None or type(v) in (bool,int,float):return v
    if isinstance(v,list):return [safe_object(x,depth+1) for x in v[:120]]
    if isinstance(v,dict):return {str(k)[:100]:MASK if SECRET.search(str(k)) or k=="plan_token" else safe_object(x,depth+1) for k,x in list(v.items())[:100]}
    return "[unsupported detail]"

def scope(w):
    if not isinstance(w,dict):return {}
    out={};s=w.get("story");n=w.get("part")
    if isinstance(s,str) and 0<len(s)<=128 and not any(c in s for c in '/\\:*?"<>|\x00') and safe(s,128)==s and type(n) is int and n>0:out.update(story=s,part=n)
    if (w.get("workflow")=="cc5" and isinstance(s,str) and ID.fullmatch(s)
            and all(isinstance(w.get(k),str) and ID.fullmatch(w[k]) for k in ("actor","step"))):
        out.update(workflow="cc5",story=s,actor=w["actor"],step=w["step"])
    for k in ("run_id","task_id","shot"):
        v=w.get(k)
        if isinstance(v,str) and ID.fullmatch(v):out[k]=v
    for k in ("label","reason"):
        if isinstance(w.get(k),str):out[k]=safe(w[k],300)
    return out

def matches(row,target):
    w=row.get("scope",{})
    return bool(target and (w.get("story"),w.get("part"))==target)

def history_activity(rows,target=None,include_unscoped=True):
    """Keep recent observed calls regardless of running/terminal state.
    No target means all registered iClone scopes. The existing checkbox
    independently controls unscoped rows; CC5 keeps its own actor history.
    Never assign an unscoped call to the selected story or part.
    """
    visible=[]
    for row in rows:
        w=row.get("scope",{})
        if w.get("workflow")=="cc5":continue
        if target and matches(row,target):
            visible.append(row)
        elif w.get("story"):
            if not target:visible.append(row)
        elif include_unscoped:
            visible.append(row)
    return visible


def number(v,default=0.):
    return float(v) if type(v) in (int,float) and abs(v)<1e15 else default

def fmt_time(t):
    try:return time.strftime("%H:%M:%S",time.localtime(t)) if number(t)>0 else "—"
    except (OSError,OverflowError,ValueError):return "—"

def read_object(path,max_bytes=8_000_000):
    p=Path(path)
    if not p.is_file() or p.stat().st_size>max_bytes:raise ValueError("Missing or oversized source: "+p.name)
    j=json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(j,dict):raise ValueError("Expected object: "+p.name)
    return j

def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod

# Cache sanitized events only, never raw log lines or credentials. A bounded hash-keyed
# cache lets appended logs reuse prior parsed records while changed/truncated logs remain fresh.
_EVENT_CACHE=OrderedDict()
_EVENT_CACHE_LOCK=threading.Lock()
_EVENT_CACHE_BYTES=0
_EVENT_CACHE_CAP=4*1024*1024
_EVENT_CACHE_LIMIT=1200

def _parse_workspace_event(line):
    global _EVENT_CACHE_BYTES
    key=hashlib.sha256(line).digest()
    with _EVENT_CACHE_LOCK:
        if key in _EVENT_CACHE:
            size,row=_EVENT_CACHE[key]
            _EVENT_CACHE.move_to_end(key)
            return copy.deepcopy(row)
    try:j=json.loads(line.decode("utf-8"))
    except (ValueError,UnicodeError):return None
    if not isinstance(j,dict) or j.get("event") not in EVENTS:return None
    if j.get("source") not in ("story_mcp","dino_mcp","colab_cli","angelo_python","ac9_cli","memory_cli","trellis_cli"):return None
    cid=j.get("call_id")
    if not isinstance(cid,str) or not ID.fullmatch(cid):return None
    j=safe_object(j);j["scope"]=scope(j.get("scope"));j["at"]=number(j.get("at"))
    # The sanitized JSON is bounded by existing safe_object rules; cap storage by
    # both source and serialized size, not just number of entries.
    size=max(len(line),len(json.dumps(j,ensure_ascii=False).encode("utf-8")))
    if size<=65536:
        with _EVENT_CACHE_LOCK:
            if key not in _EVENT_CACHE:
                _EVENT_CACHE[key]=(size,j);_EVENT_CACHE_BYTES+=size
                while _EVENT_CACHE_BYTES>_EVENT_CACHE_CAP or len(_EVENT_CACHE)>_EVENT_CACHE_LIMIT:
                    _,(removed,_)=_EVENT_CACHE.popitem(last=False);_EVENT_CACHE_BYTES-=removed
    return copy.deepcopy(j)

def tail_events(path,marker=None,cap=1048576,max_events=400):
    p=Path(path)
    if not p.is_file() or max_events<=0:return []
    with p.open("rb") as f:
        f.seek(0,os.SEEK_END);size=f.tell();f.seek(max(0,size-cap))
        if size>cap:f.readline()
        data=f.read(cap)
    out=[]
    # Newest first: do not parse older entries which cannot enter this view.
    for line in reversed(data.splitlines()):
        if marker:
            if not line.startswith(marker):continue
            line=line[len(marker):]
        j=_parse_workspace_event(line)
        if j is not None:
            out.append(j)
            if len(out)>=max_events:break
    return list(reversed(out))

def cc5_bridge_job_scope(exe,runner,action,script):
    """Classify the existing CC5 runner's explicitly actor-scoped repair path.
    Never display arbitrary legacy arguments or stdout.
    """
    if not all(isinstance(x,str) for x in (exe,runner,action,script)) or action!="run":
        return {}, ""
    if Path(exe).name.lower() not in ("python.exe","pythonw.exe","python","pythonw"):
        return {}, ""
    cc5=ROOT.parent/"CC5 Characters"
    try:
        if Path(runner).resolve()!= (cc5/"tools/cc5.py").resolve():
            return {}, ""
        rel=Path(script).resolve().relative_to((cc5/"runs").resolve())
    except (OSError,ValueError):
        return {}, ""
    parts=rel.parts
    if len(parts)<5 or parts[1]!="garment_creation" or not parts[2].startswith(parts[0]+"_"):
        return {}, ""
    story,actor=parts[0],parts[2][len(parts[0])+1:]
    if not all(ID.fullmatch(x) for x in (story,actor,parts[3])) or rel.suffix.lower()!=".py":
        return {}, ""
    if not any(x in rel.stem.lower() for x in ("sleeve_repair","garment_repair","multi_pose","replace_diagnostic")):
        return {}, ""
    if SECRET.search(str(rel)):
        return {}, ""
    return {"workflow":"cc5","story":story,"actor":actor,"step":"fit","label":parts[3]}, safe(str(rel),300)


def read_jobs(path,limit=60,explicit_id=None,root=ROOT):
    """Use a bounded SELECT against existing SQLite, never raw legacy argv/output."""
    p=Path(path)
    if not p.is_file():return [],"Dino job database not found"
    try:
        with contextlib.closing(sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=.2)) as c:
            c.execute("PRAGMA query_only=ON")
            cols="""id,state,json_extract(payload,'$.argv[0]'),json_array_length(payload,'$.argv'),
                 json_extract(payload,'$.started'),json_extract(payload,'$.finished_at'),json_extract(payload,'$.exit_code'),
                 json_extract(payload,'$.workspace'),json_extract(payload,'$.workspace_display'),
                 CASE WHEN json_extract(payload,'$.argv[1]')='-B' THEN json_extract(payload,'$.argv[2]') ELSE json_extract(payload,'$.argv[1]') END,
                 CASE WHEN json_extract(payload,'$.argv[1]')='-B' THEN json_extract(payload,'$.argv[3]') ELSE json_extract(payload,'$.argv[2]') END,
                 CASE WHEN json_extract(payload,'$.argv[1]')='-B' THEN json_extract(payload,'$.argv[4]') ELSE json_extract(payload,'$.argv[3]') END,
                 json_extract(payload,'$.cwd'),
                 json_extract(payload,'$.argv[1]'),json_extract(payload,'$.argv[2]'),json_extract(payload,'$.argv[3]'),
                 json_extract(payload,'$.argv[4]'),json_extract(payload,'$.argv[5]'),json_extract(payload,'$.argv[6]'),json_extract(payload,'$.argv[7]'),
                 EXISTS(SELECT 1 FROM json_each(payload,'$.argv') WHERE value='--dry-run'),
                 EXISTS(SELECT 1 FROM json_each(payload,'$.argv') WHERE value IN ('--help','-h'))"""
            rows=c.execute("SELECT "+cols+" FROM (SELECT id,state,payload FROM jobs ORDER BY rowid DESC LIMIT ?)",(max(1,min(1000,int(limit))),)).fetchall()
            if explicit_id and ID.fullmatch(explicit_id) and not any(x[0]==explicit_id for x in rows):
                row=c.execute("SELECT "+cols+" FROM jobs WHERE id=?",(explicit_id,)).fetchone()
                if row:rows.append(row)
        out=[]
        for jid,state,exe,nargs,start,end,code,meta,display,runner,action,script,cwd,*head in rows:
            try:w=json.loads(meta) if meta else {}
            except (ValueError,TypeError):w={}
            try:d=json.loads(display) if display else {}
            except (ValueError,TypeError):d={}
            if not isinstance(w,dict):w={}
            if not isinstance(d,dict):d={}
            visible=isinstance(w.get("scope"),dict) and w["scope"].get("display_safe") is True
            phase="completed" if state=="finished" and code==0 else "failed" if state=="finished" and type(code) is int else state
            params=safe_object(w.get("parameters",{}))
            if not isinstance(params,dict):params={}
            params.update(executable=safe(Path(exe).name if isinstance(exe,str) else "",200),argument_count=nargs)
            actual_scope=scope(w.get("scope"))
            observed_script=""
            if not actual_scope:
                actual_scope,observed_script=cc5_bridge_job_scope(exe,runner,action,script)
                if observed_script:params["observed_script"]=observed_script
            identity=tool_catalog.classify_shell_job(root,p.parent,exe,head[:-2],cwd,bool(head[-2]) or params.get("dry_run") is True,bool(head[-1]))
            out.append({**identity,"id":"job:"+str(jid),"job_id":str(jid),"call_id":safe(w.get("call_id",""),80),"source":"dino_job",
              "tool":safe(w.get("tool") or ("CC5 Python Bridge" if observed_script else "shell"),100),"scope":actual_scope,"status":phase,"job_state":state,
              "at":number(start),"finished_at":number(end),"exit_code":code,
              "duration_ms":round((end-start)*1000) if type(start) in (int,float) and type(end) in (int,float) and end>=start else None,
              "parameters":params,"command":safe(w.get("command","")) if visible else "",
              "fingerprint":safe(w.get("fingerprint",""),128) if visible else "",
              "output":{"stdout":safe(d.get("stdout",""),8000),"stderr":safe(d.get("stderr",""),8000),"updated_at":number(d.get("updated_at"))} if visible and d else {},
              "legacy":not bool(w),"detail_published":bool(visible)})
        return out,""
    except (sqlite3.Error,OSError,ValueError,TypeError) as e:return [],"Dino database unavailable: "+type(e).__name__

def merge_activity(events,jobs,now=None,limit=160):
    now=time.time() if now is None else now
    calls={};plans=[]
    for e in sorted(events,key=lambda x:x["at"]):
        if e["event"]=="workspace_plan":plans.append(e);continue
        k=(e.get("source",""),e["call_id"])
        row=calls.get(k,{"id":"call:"+k[0]+":"+k[1],"at":e["at"],"scope":{}})
        start=row["at"];row.update(e);row["at"]=start
        if e["event"]=="workspace_tool_started":row.update(status="started",last_update_at=e["at"])
        else:row["finished_at"]=e["at"]
        calls[k]=row
    out=[];used=set()
    for j in jobs:
        k=next((k for k,v in calls.items() if k[0]=="dino_mcp" and ((j.get("call_id") and k[1]==j["call_id"]) or v.get("job_id")==j["job_id"])),None)
        row=dict(calls[k]) if k else {}
        if k:used.add(k)
        row.update(j)
        if k:
            row["source"]="dino_mcp + job"
            if not row["scope"]:row["scope"]=calls[k].get("scope",{})
        out.append(row)
    for k,v in calls.items():
        if k in used:continue
        v.pop("sketch_process_verified",None)
        angelo_activity.mark_stage(v,now)
        v.pop("ac9_verified",None)
        v.pop("trellis_verified",None)
        if v.get("source")=="trellis_cli" and v.get("status")=="started":
            stamp=number(v.get("last_update_at"))
            if (v.get("tool_id")=="stablegen-trellis2" and not v.get("finished_at")
                    and 0<=now-(stamp or number(v["at"]))<=20
                    and angelo_activity.verified_process(v)):
                v.update(status="running",trellis_verified=True)
            else:
                v["status"]="result not observed"
        v.pop("memory_verified",None)
        if v.get("source")=="memory_cli" and v.get("status")=="started":
            if (v.get("tool_id")=="studio-shot-memory" and v.get("operation") in ("list","add")
                    and not v.get("finished_at") and 0<=now-number(v["at"])<=30
                    and angelo_activity.verified_process(v)):
                v.update(status="running",memory_verified=True)
            else:
                v["status"]="result not observed"
        if v.get("source")=="ac9_cli" and v.get("status")=="started":
            if ((v.get("tool_id")=="ac9-cloth" or (v.get("tool_id")=="ac9-partfit-contact" and v.get("operation")=="fit-contact")) and not v.get("finished_at")
                    and 0<=now-number(v["at"])<=3600 and angelo_activity.verified_process(v)):
                v.update(status="running",ac9_verified=True)
            else:
                v["status"]="result not observed"
        if v.get("status")=="started" and now-number(v["at"])>300:v["status"]="result not observed"
        if (k[0]=="story_mcp" and v.get("tool")=="storyboard_sketch_generate"
                and v.get("status")=="started" and not v.get("finished_at")
                and 0<=now-number(v["at"])<=300):
            birth=v.get("sketch_cli_birth")
            if isinstance(birth,str) and re.fullmatch(r"[0-9a-f]{16}",birth):
                try:
                    from mcp_server.openplugin.storyboard_sketch import running_process_stamp
                    if running_process_stamp(v.get("sketch_cli_pid"))==birth:
                        v["sketch_process_verified"]=True;v["status"]="running"
                except (OSError,ValueError,TypeError,ImportError):pass
        out.append(v)
    return sorted(out,key=lambda x:number(x.get("finished_at")) or number(x.get("at")),reverse=True)[:limit],plans[-40:]


def developer_health(rows,plans=(),errors=(),target=None,now=None,hours=1):
    """Read-only, bounded diagnostic summary, not proof of a software defect."""
    from collections import Counter, defaultdict
    now=time.time() if now is None else now
    start=now-max(.1,min(24,float(hours)))*3600
    recent={}
    for row in rows:
        stamp=max(number(row.get("at")),number(row.get("finished_at")))
        if row.get("id") and start<=stamp<=now+5 and (not target or matches(row,target)):
            recent[row["id"]]=row
    recent=sorted(recent.values(),key=lambda x:max(number(x.get("at")),number(x.get("finished_at"))))
    def evidence(row):
        w=scope(row.get("scope"))
        e={"id":safe(str(row.get("id","")),140),"tool":safe(str(row.get("tool","")),80),
           "source":safe(str(row.get("source","")),80),"status":safe(str(row.get("status","")),80),
           "at":number(row.get("at")),"finished_at":number(row.get("finished_at")),
           "scope":{k:w[k] for k in ("story","part","shot") if k in w}}
        if type(row.get("exit_code")) is int:e["exit_code"]=row["exit_code"]
        if type(row.get("duration_ms")) in (int,float):e["duration_ms"]=row["duration_ms"]
        if row.get("error_type"):e["error_type"]=safe(str(row["error_type"]),80)
        return e
    groups=defaultdict(list);durations=defaultdict(list);writes=defaultdict(list)
    for row in recent:
        e=evidence(row);w=e["scope"];st=row.get("status","");params=row.get("parameters") or {}
        elapsed=number(row.get("duration_ms"),-1)
        if elapsed>=0:durations[e["tool"]].append(elapsed)
        if row.get("tool")=="scene_command" and isinstance(params,dict) and params.get("dry_run") is False and params.get("edits") and w.get("story"):
            writes[(w["story"],w.get("part"))].append(row)
        if st=="blocked":kind="blocked"
        elif st in FAILED:kind="failed"
        elif st=="result not observed":kind="missing_result"
        elif st in ("running","started","starting") and number(row.get("at"))>0 and now-number(row["at"])>300:kind="long_running"
        else:continue
        fp=row.get("fingerprint","")
        if not isinstance(fp,str) or not re.fullmatch(r"[a-f0-9]{64}",fp):fp=""
        groups[(kind,e["source"],e["tool"],w.get("story"),w.get("part"),w.get("shot"),fp)].append(row)
    findings=[]
    def add(kind,key,rs,msg,level="warning",count=None):
        ev=[evidence(row) for row in rs[-5:]]
        findings.append({"id":hashlib.sha256(json.dumps([kind,key],ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:16],
                         "kind":kind,"severity":level,"count":len(rs) if count is None else count,
                         "latest":max(number(rs[-1].get("at")),number(rs[-1].get("finished_at"))) if rs else now,
                         "scope":ev[-1]["scope"] if ev else {},"tool":ev[-1]["tool"] if ev else "",
                         "message":msg,"evidence":ev})
    for key,rs in groups.items():
        kind=key[0]
        add(kind,key,rs,{"failed":"Observed unsuccessful command; inspect original receipt and error.",
                        "blocked":"Guard/dependency blocker; not automatically a software defect.",
                        "missing_result":"No matching finish in retained sample; do not replay blindly.",
                        "long_running":"Running over five minutes; may be normal long work."}[kind],
            "info" if kind=="long_running" else "warning")
    for item in loop_warnings(recent,now):
        w=scope(item.get("scope"));w={k:w[k] for k in ("story","part","shot") if k in w}
        add("repeat_failure",[item["tool"],w],[],"Repeated failed operation within 180 seconds; change method.",count=item["count"])
        findings[-1].update(scope=w,tool=item["tool"])
    plan_scopes={(p.get("scope",{}).get("story"),p.get("scope",{}).get("part")) for p in plans}
    for key,rs in writes.items():
        if key not in plan_scopes:
            add("plan_not_observed",key,rs,"Scoped write observed; no published plan in retained sample.","info")
    for err in errors:
        msg=safe(str(err),200)
        add("source_unavailable",msg,[],msg,count=1)
    timings=[{"tool":k,"samples":len(v),"median_ms":round(sorted(v)[len(v)//2]),"max_ms":round(max(v))} for k,v in durations.items()]
    timings.sort(key=lambda x:x["max_ms"],reverse=True)
    findings.sort(key=lambda f:(f["severity"]=="warning",f["latest"]),reverse=True)
    return {"generated_at":now,"window_hours":hours,"target":list(target) if target else None,
            "sample_count":len(recent),"status_counts":dict(Counter(safe(str(r.get("status","unknown")),80) for r in recent)),
            "scoped_count":sum(bool(r.get("scope",{}).get("story")) for r in recent),
            "legacy_job_count":sum(bool(r.get("legacy")) for r in recent),
            "published_plan_count":sum(1 for p in plans if not target or matches(p,target)),
            "finding_count":len(findings),"findings":findings[:40],"timings":timings[:15],
            "tool_usage":tool_catalog.usage_report(recent,target=target,plan=next((p for p in reversed(plans) if target and matches(p,target)),None),errors=errors),
            "limits":["Bounded recent sample, not exhaustive audit.",
                      "Legacy jobs and bypassed entrypoints have limited visibility.",
                      "No raw argv/stdout/private text in diagnostic report.",
                      "Long duration, missing result and blockers are not proven crashes; completion is not QA."]}

def health_report(root=ROOT,dino=DINO,target=None,hours=1,usage_catalog=None,cc5=None):
    """Headless audit of existing logs and DB; does not open GUI or run scene commands."""
    root=Path(root);dino=Path(dino);events=[];errors=[];sources=[]
    for p,marker in ((dino/"runtime/engine.log",None),(root/"progress/now_log.txt",b"@workspace ")):
        try:
            if not p.is_file():raise FileNotFoundError(p.name)
            found=tail_events(p,marker,cap=4*1048576,max_events=2400)
            events.extend(found)
            sources.append({"name":p.name,"sample_events":len(found),"max_bytes":4*1048576,"file_bytes":p.stat().st_size})
        except (OSError,ValueError) as e:errors.append(p.name+": "+type(e).__name__)
    jobs,err=read_jobs(dino/"state.sqlite3",limit=1000,root=root)
    if err:errors.append(err)
    rows,plans=merge_activity(events,jobs,limit=2500)
    for render in angelo_activity.render_receipts(LOCAL/"Studio Hub/Angelo") if root.resolve()==ROOT.resolve() else ():
        render=safe_object(render);render["scope"]=scope(render.get("scope"));rows.insert(0,render)
    report=developer_health(rows,plans,errors,target,hours=hours)
    if usage_catalog is not None or cc5:
        now=report["generated_at"];start=now-max(.1,min(24,float(hours)))*3600
        recent=[r for r in rows if start<=max(number(r.get("at")),number(r.get("finished_at")))<=now+5]
        plan=next((p for p in reversed(plans) if target and matches(p,target)),None)
        report["tool_usage"]=tool_catalog.usage_report(recent,usage_catalog or (),target,cc5,plan,errors)
        report["tool_usage"]["window_hours"]=hours
        report["tool_usage"]["coverage"]={"max_jobs":1000,"max_events_per_log":2400,"max_bytes_per_log":4*1048576,"max_merged_rows":2500}
    report["sources"]=sources+[{"name":"state.sqlite3","sample_jobs":len(jobs),"max_jobs":1000}]
    return report

def health_text(report):
    out=["Developer Health | "+fmt_time(report["generated_at"]),
         "Observed sample: "+str(report["sample_count"])+" | scoped: "+str(report["scoped_count"]),
         "Legacy jobs (limited detail): "+str(report["legacy_job_count"]),
         "Findings: "+str(report["finding_count"])+" | "+json.dumps(report["status_counts"],ensure_ascii=False),"",
         "Evidence-based findings (no automatic scene writes)"]
    for f in report["findings"]:
        out.extend(["["+f["severity"].upper()+"] "+f["kind"]+" | "+str(f["count"])+" | "+f["tool"],f["message"]])
        for e in f["evidence"]:out.append("  "+e["id"]+" | "+fmt_time(e["at"])+" | "+str(e["scope"])+" | "+e["status"])
        out.append("")
    if not report["findings"]:out.append("No issue detected in this sample; not proof of full system health.")
    out.append("\nMeasured durations (sample only)")
    for x in report["timings"]:out.append(x["tool"]+" | n="+str(x["samples"])+" | median "+str(x["median_ms"])+" ms | max "+str(x["max_ms"])+" ms")
    if report.get("tool_usage"):out.extend(["",tool_catalog.usage_text(report["tool_usage"])])
    out.extend(["","Coverage and limits",*report["limits"]])
    return "\n".join(out)

def follow_activity(rows,target=None):
    eligible=[r for r in rows if r.get("command") and r.get("command")!=MASK and
              r.get("tool") not in ("diagnostics","plugin_capabilities") and
              (not target or matches(r,target))]
    if not eligible:return None
    active=[r for r in eligible if r.get("status") in ACTIVE]
    return max(active or eligible,key=lambda r:number(r.get("at")))["id"]

def loop_warnings(rows,now=None):
    now=time.time() if now is None else now;groups={}
    for row in sorted(rows,key=lambda r:number(r.get("finished_at")) or number(r.get("at"))):
        ts=number(row.get("finished_at")) or number(row.get("at"))
        fp=row.get("fingerprint");p=row.get("parameters",{});tool=row.get("tool")
        if not ts or now-ts>180 or not fp or not isinstance(p,dict) or p.get("dry_run") is True:continue
        if not (tool=="shell" and p.get("operation","run")=="run" or tool=="scene_command" and p.get("dry_run") is False and p.get("edits")):continue
        w=row.get("scope",{});k=(w.get("story"),w.get("part"),tool,fp)
        if row.get("status") in FAILED:groups.setdefault(k,[]).append(row)
        elif row.get("status") in ("completed","returned","finished"):groups.pop(k,None)
    return [{"tool":k[2],"count":len(v),"scope":v[-1].get("scope",{})} for k,v in groups.items() if len(v)>=3]

def archive_registered_story(root,dino,mode,story):
    """Move only exact registry records out of the active list, with reversible backup."""
    root=Path(root).resolve()
    if not isinstance(story,str) or not story or story.startswith("_") or story in (".","..") or any(x in story for x in '/\\:*?"<>|\x00'):
        raise ValueError("เลือกชื่อเรื่องจริงก่อนลบ")
    base=root if mode=="iClone" else tool_catalog.portable.cc5_root(root) if mode=="CC5" else None
    if base is None:raise ValueError("Unknown workflow")
    available=stories(root) if mode=="iClone" else [x[0] for x in cc5_stories(root)]
    if story not in available:raise ValueError("ไม่พบเรื่องในทะเบียนปัจจุบัน")
    sf=base/"stories"/(story+".json")
    data=read_object(sf)
    if mode=="iClone" and data.get("name")!=story:raise ValueError("ทะเบียนเรื่องไม่ตรง")
    files=[sf]
    if mode=="iClone":
        for f in sorted((base/"parts").glob("*.json")):
            if not f.name.startswith(story+"_"):continue
            j=read_object(f)
            if j.get("story")!=story:raise ValueError("Part identity mismatch: "+f.name)
            files.append(f)
    db=Path(dino)/"state.sqlite3"
    if not db.is_file():raise ValueError("ตรวจงานที่กำลังรันไม่ได้ จึงยังไม่ย้ายทะเบียน")
    with contextlib.closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as conn:
        active=conn.execute("SELECT count(*) FROM jobs WHERE state IN ('running','starting','queued','pending') AND (json_extract(payload,'$.workspace.scope.story')=? OR json_extract(payload,'$.scope.story')=?)",(story,story)).fetchone()[0]
    if active:raise ValueError("เรื่องนี้ยังมีงานอยู่ในคิว/กำลังรัน")
    entries=[]
    for f in files:
        if f.is_symlink() or not f.is_file() or base.resolve() not in f.resolve().parents:raise ValueError("Unsafe registration path")
        entries.append({"relative":str(f.relative_to(base)),"sha256":hashlib.sha256(f.read_bytes()).hexdigest()})
    dest=root.parent/"Studio Hub Archive"/mode/(story+"_"+time.strftime("%Y%m%d_%H%M%S")+"_"+str(time.time_ns()%1000000000))
    dest.mkdir(parents=True,exist_ok=False)
    manifest=dest/"archive.json"
    receipt={"status":"prepared","workflow":mode,"story":story,"files":entries,"production_files_removed":False}
    manifest.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding="utf-8")
    moved=[]
    try:
        for f,entry in zip(files,entries):
            if hashlib.sha256(f.read_bytes()).hexdigest()!=entry["sha256"]:raise ValueError("ทะเบียนเปลี่ยนระหว่างสำรอง")
            target=dest/entry["relative"];target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():raise ValueError("Archive destination already exists")
            os.replace(f,target);moved.append((f,target))
        if any(f.exists() or hashlib.sha256(target.read_bytes()).hexdigest()!=entry["sha256"] for (f,target),entry in zip(moved,entries)):raise ValueError("Archive verification failed")
        receipt["status"]="archived";manifest.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding="utf-8")
    except Exception:
        for f,target in reversed(moved):
            if not f.exists():os.replace(target,f)
        raise
    return {**receipt,"archive":str(dest)}


def stories(root):
    return sorted(p.stem for p in (root/"stories").glob("*.json") if not p.stem.startswith("_"))

def parts(root,story):
    if story not in stories(root):return []
    try:j=read_object(root/"stories"/(story+".json"))
    except (OSError,ValueError):return []
    if j.get("name")!=story:return []
    return sorted({int(str(x["n"])) for x in j.get("parts",[]) if isinstance(x,dict) and re.fullmatch(r"[1-9]\d*",str(x.get("n")))})

def part_folders(root,target):
    if not target:return []
    s,n=target;base=(root/"deliverables"/s).resolve()
    if (root/"deliverables").resolve() not in base.parents:return []
    return [p.resolve() for p in base.glob("ท่อน"+str(n)+"_*") if p.is_dir() and base in p.resolve().parents]

def preview_inventory(root,target,record):
    folders=part_folders(root,target);proofs={};ids=set()
    for row in (record or {}).get("rows",[]):
        ids.update(re.findall(r"central_live_[a-f0-9]{32}\.json",str(row.get("evidence",""))))
    for name in sorted(ids)[:48]:
        try:d=read_object(JOBS/name,4000000).get("snapshot",{})
        except (OSError,ValueError):continue
        images=d.get("images",[])
        if isinstance(images,dict):images=list(images.values())
        if not isinstance(images,list):continue
        for im in images:
            if not isinstance(im,dict):continue
            p=im.get("path") or im.get("file");sha=im.get("sha256")
            if isinstance(p,str) and isinstance(sha,str) and re.fullmatch(r"[a-f0-9]{64}",sha):
                q=Path(p).resolve()
                if any(f in q.parents for f in folders):proofs[str(q)]={"sha256":sha,"receipt":name,"frame":im.get("frame"),"camera":im.get("camera") or im.get("shot")}
    out=[]
    for f in folders:
        for p in sorted(f.iterdir()):
            if not p.is_file() or p.is_symlink() or p.suffix.lower() not in (".png",".jpg",".jpeg") or p.stat().st_size>40000000:continue
            proof=proofs.get(str(p.resolve()))
            out.append({"name":p.name,"path":str(p.resolve()),"proof":proof,"label":"native receipt (hash pending)" if proof else "composition draft (filename)" if "draft" in p.name.lower() else "recorded image; provenance not verified"})
    return out[:100]

def fit_preview(im,width,height):
    from PIL import Image,ImageOps
    return ImageOps.contain(im,(max(1,width),max(1,height)),Image.Resampling.LANCZOS)


def preview_image(item):
    from PIL import Image
    p=Path(item["path"]);proof=item.get("proof")
    if p.stat().st_size>40000000:raise ValueError("Preview too large")
    verified=bool(proof and hashlib.sha256(p.read_bytes()).hexdigest()==proof["sha256"])
    with Image.open(p) as im:
        im.thumbnail((2560,2560));thumb=im.convert("RGB").copy()
    if proof and proof.get("cc5"):
        if not verified:raise ValueError("รูปไม่ตรงกับหลักฐานล่าสุด")
        return thumb,item["label"]+" · ตรวจไฟล์ตรงใบรับแล้ว"
    return thumb,("native capture — receipt hash verified" if verified else "native receipt hash mismatch" if proof else item["label"])

class Monitor:
    def __init__(self,root=ROOT,dino=DINO):
        self.root=Path(root).resolve();self.dino=Path(dino);self.key=None;self.cache=None;self.window={};self.window_at=0.;self.preview_key=None;self.preview_cache=[]
        self.trial_at=0.;self.trial_cache=None
        self._overview_story="";self._overview_at=0.;self._overview_rows={};self._overview_cache={}
    def story_overview(self,story,target=None,worksheet=None):
        """Read all parts on selection, then refresh bounded cached source summaries.
        Reuse the existing worksheet owner; leave the selected-part cache intact.
        No native scene calls, extra pollers, or second plan ledger.
        """
        ns=parts(self.root,story) if story else []
        if not ns:return {}
        now=time.monotonic()
        if story!=self._overview_story:
            self._overview_story=story;self._overview_at=0.;self._overview_rows={};self._overview_cache={}
        if set(ns)!=set(self._overview_rows) or now-self._overview_at>=8:
            active=self.key,self.cache
            fresh={};cached={}
            try:
                for part in ns:
                    if target==(story,part) and worksheet is not None:
                        w=worksheet
                        cached[part]=active
                    else:
                        self.key,self.cache=self._overview_cache.get(part,(None,None))
                        w,*_=self.worksheet((story,part))
                        if self.key is not None and self.cache is not None:cached[part]=(self.key,self.cache)
                    fresh[part]=part_overview_row(part,w)
            finally:self.key,self.cache=active
            self._overview_rows=fresh
            self._overview_cache=dict(list(cached.items())[-24:])
            self._overview_at=time.monotonic()
        if target and target[0]==story and target[1] in ns and worksheet is not None:
            self._overview_rows[target[1]]=part_overview_row(target[1],worksheet)
        return summarize_story_signals(story,list(self._overview_rows.values()))
    def worksheet(self,target):
        if not target:
            # Same source owner; cache by source mtime, never by a previous story.
            source=self.root/"mcp_server/central_work_standard.py"
            ref=self.root/"plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references/work-standard.md"
            server=self.root/"mcp_server/server.py"
            key=(None,tuple((str(x),x.stat().st_mtime_ns if x.is_file() else 0) for x in (source,ref,server)))
            if key==self.key:return self.cache
            try:
                owner=load_module(source,"workspace_central_owner")
                self.cache=(owner.standard_outline(self.root),None,[],owner._prompt_tools(self.root));self.key=key
                return self.cache
            except (OSError,ValueError,RuntimeError,AttributeError) as e:
                return {"steps":[],"notice":"อ่านมาตรฐานไม่ได้: "+safe(str(e),180)},None,[],[]
        s,n=target
        if s not in stories(self.root) or n not in parts(self.root,s):return {"steps":[],"notice":"ไม่พบเรื่อง/ท่อนตรงกับต้นทาง"},None,[],[]
        spec=self.root/"parts"/f"{s}_{n}.json"
        refs=self.root/"plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references"
        related=[spec,refs/"work-standard.md",refs/"workflow-checklists.md",refs/"part-review.md",self.root/"mcp_server/central_work_standard.py",self.root/"mcp_server/server.py"]
        for f in part_folders(self.root,target):related.extend(f.glob("*_บันทึกตรวจงาน.json"))
        try:related.extend(exact_source_files(self.root,target)[2])
        except (OSError,ValueError,KeyError,TypeError):pass
        def stamp(p):
            try:
                st=p.stat();return (str(p),st.st_mtime_ns,st.st_size)
            except OSError:return (str(p),0,0)
        key=(target,tuple(stamp(p) for p in related))
        if key==self.key:return self.cache
        try:
            owner=load_module(self.root/"mcp_server/central_work_standard.py","workspace_central_owner")
            if spec.is_file():
                w=owner.central_standard(self.root,s,n,action="inspect")
                rec=read_object(w["record"]) if w.get("record") else None;shots=read_object(spec).get("shots",[])
            else:w={"steps":[],"notice":"ยังไม่มี Part Spec — ยังไม่ได้เริ่มผลิต"};rec=None;shots=[]
            w["dots"],w["speech_requirements"]=part_signals(self.root,target,w,rec)
            reg=owner._prompt_tools(self.root)
            self.cache=(w,rec,shots,reg);self.key=key;return self.cache
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,AttributeError) as e:
            return {"steps":[],"notice":"อ่านใบตรวจไม่ได้: "+safe(str(e),300)},None,[],[]
    def trial_status(self):
        """Bounded readback of the existing isolated acceptance owner."""
        now=time.monotonic()
        if now-self.trial_at<10:return self.trial_cache
        self.trial_at=now
        if self.root!=ROOT.resolve():return None
        base=self.root.parent/"Studio-Hub-Development-20261211/producer-harness-v1/dot-live-trial"
        entry=base/"acceptance.py"
        if not entry.is_file():self.trial_cache=None;return None
        import subprocess
        runtime=Path("C:/RGBMoCap/runtime/python.exe")
        try:
            receipt=base/"preparation-receipt.json"
            if not receipt.is_file() or receipt.stat().st_size>65536 or entry.stat().st_size>65536:
                raise ValueError("Prepared trial source is not verified")
            expected=json.loads(receipt.read_text(encoding="utf-8-sig")).get("script_sha256")
            if not isinstance(expected,str) or hashlib.sha256(entry.read_bytes()).hexdigest()!=expected:
                raise ValueError("Prepared trial source changed; do not execute from monitor")
            if not runtime.is_file():raise FileNotFoundError("Trial runtime")
            q=subprocess.run([str(runtime),"-I",str(entry),"status"],cwd=base,
                stdin=subprocess.DEVNULL,capture_output=True,encoding="utf-8",timeout=5,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            if q.returncode or len(q.stdout)>65536:raise ValueError("Trial readback failed")
            t=json.loads(q.stdout);g=t.get("state") or {}
            if t.get("trial_only") is not True or g.get("story")!="DinoFormFrameTrial" or g.get("part")!=1:
                raise ValueError("Wrong trial")
            checked=t.get("actual_tool_receipts_verified") or {}
            self.trial_cache={"trial_only":True,"observed_at":time.time(),"state":{k:g[k] for k in
                ("run_id","status","rounds","max_rounds","step","lease","round_history","next_work") if k in g},
                "actual_tool_receipts_verified":{k:checked.get(k) is True for k in ("inspect","mesh-qa")},
                "trial_complete":t.get("trial_complete") is True and all(checked.get(k) is True for k in ("inspect","mesh-qa"))
                    and g.get("rounds")==2 and g.get("status")=="render_approval_required" and not g.get("lease"),
                "worker_identity_verified":False}
        except (OSError,ValueError,TypeError,KeyError,subprocess.TimeoutExpired) as e:
            self.trial_cache={"trial_only":True,"status":"unreadable","observed_at":time.time(),"error_type":type(e).__name__}
        return self.trial_cache

    def snapshot(self,target=None,selected_job=None,observe_window=True,story=None):
        events=[];errors=[]
        for p,marker in ((self.dino/"runtime/engine.log",None),(self.root/"progress/now_log.txt",b"@workspace ")):
            try:events.extend(tail_events(p,marker))
            except (OSError,ValueError) as e:errors.append(p.name+": "+type(e).__name__)
        jobs,err=read_jobs(self.dino/"state.sqlite3",explicit_id=selected_job,root=self.root)
        if err:errors.append(err)
        rows,plans=merge_activity(events,jobs)
        receipts=angelo_activity.render_receipts(LOCAL/"Studio Hub/Angelo") if self.root==ROOT.resolve() else ()
        for render in receipts:
            render=safe_object(render);render["scope"]=scope(render.get("scope"))
            rows=angelo_activity.include_render_row(rows,render)
        w,rec,shots,registry=self.worksheet(target)
        selected_story=target[0] if story is None and target else story or ""
        overview=self.story_overview(selected_story,target,w)
        if observe_window and time.monotonic()-self.window_at>=10:
            try:self.window=load_module(self.root/"scripts/workflow_state.py","workspace_window").live_snapshot()
            except Exception:self.window={}
            self.window_at=time.monotonic()
        # Bound directory metadata work; never hash all preview images per tick.
        try:
            folders=part_folders(self.root,target)
            pk=(target,self.key,tuple((str(f),f.stat().st_mtime_ns) for f in folders))
            if pk!=self.preview_key:
                self.preview_cache=preview_inventory(self.root,target,rec);self.preview_key=pk
            previews=self.preview_cache
        except (OSError,ValueError):previews=[]
        try:
            from mcp_server.openplugin.producer_runtime import Goal,schedule_observation
            goal=Goal(self.root).status()
        except (OSError,ValueError,RuntimeError,ImportError,TypeError,KeyError):
            goal={"status":"unreadable"}
        trial=self.trial_status()
        run=goal.get("run_id") or ((trial or {}).get("state") or {}).get("run_id")
        try:
            from mcp_server.openplugin.producer_runtime import schedule_observation
            schedule=schedule_observation(self.root,run)
        except (OSError,ValueError,RuntimeError,ImportError,TypeError,KeyError):
            schedule={"status":"unverified","live":False}
        return {"target":target,"selected_story":selected_story,"story_overview":overview,"worksheet":w,"record":rec,"shots":shots,"registry":registry,"activity":rows,"producer_goal":goal,
          "producer_trial":trial,"producer_schedule":schedule,"supervisor_presence":workspace_supervisor.room_presence(self.root/"tools/preview_bridge_local/supervisor_presence.json"),
          "plan":next((p for p in reversed(plans) if matches(p,target)),None),
          "diagnostic":next((e for e in reversed(sorted(events,key=lambda e:e["at"])) if e.get("tool")=="diagnostics" and e.get("tools")),None),
          "previews":previews,"window":self.window,"errors":errors,"loops":loop_warnings(rows),
          "cc5_events":[e for e in events if e.get("scope",{}).get("workflow")=="cc5"],
          "new_engine_events":any(e.get("source")=="dino_mcp" for e in events),"developer_health":developer_health(rows,plans,errors,target),"at":time.time()}

def read_cc5_standard(root):
    """Read only the canonical CC5 master from the sibling project."""
    path = Path(root).parent / "CC5 Characters/docs/production/THAI_CHARACTER_MASTER.md"
    try:
        with path.open("r", encoding="utf-8-sig") as f:
            body = f.read(40001)
        if not body.strip():
            return path, "", "ไฟล์มาตรฐาน CC5 ว่าง"
        if len(body) > 40000:
            body = body[:40000] + "\n\n[แสดงเฉพาะส่วนต้นของไฟล์]"
        return path, body, ""
    except (OSError, UnicodeError):
        return path, "", "อ่านไฟล์มาตรฐาน CC5 ต้นฉบับไม่ได้"


CC5_STATUS = {"incomplete":"ยังไม่ครบ","ready":"พร้อม","pending":"ยังไม่เริ่ม","review":"รอตรวจ","pass":"ผ่าน",
              "fix":"ต้องแก้","active":"กำลังทำ","done":"ทำแล้ว","unknown":"ยังไม่มีหลักฐาน"}

def cc5_obj(path):
    try:
        with path.open(encoding="utf-8-sig") as f:
            value = json.loads(f.read(2_000_001))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, UnicodeError):
        return {}

def cc5_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", value))

def cc5_stories(root):
    """List registered story keys only. No remembered current story/default actor."""
    base=Path(root).parent/"CC5 Characters"/"stories"
    return [(f.stem,f.stem) for f in sorted(base.glob("*.json")) if cc5_id(f.stem) and not f.stem.startswith("_") and f.is_file()]


def cc5_image_profile(base, kind="face_uv"):
    entry = cc5_obj(base/"docs/production/IMAGE_PROFILES.json").get(kind)
    if not isinstance(entry,dict):
        return None
    expected = ("Image","cc5_face_uv_4k","tools/edit_uv_via_tidmunz.py","CC_Base_Body/Std_Skin_Head/Diffuse")
    if kind != "face_uv" or tuple(entry.get(k) for k in ("category","profile","script","target")) != expected:
        return None
    if not (base/expected[2]).is_file():
        return None
    if entry.get("upscale_model") != "Kandinsky" or entry.get("upscale_fallback") is not False:
        return None
    return {k:entry.get(k) for k in ("category","label","profile","script","source","target","next","workflow","scalp_policy","target_size","upscale_model","upscale_fallback")}


def cc5_step_image_plan(root, story, actor, kind):
    base = tool_catalog.portable.cc5_root(root)
    recipe = cc5_image_profile(base,kind)
    if recipe is None:
        return {"status":"profile_unavailable","no_submission":True}
    run = base/"runs"/story
    area = run/"actor_evidence"/actor/"face_uv_01"
    original = area/"face_source.png"
    receipt = cc5_obj(area/"source_receipt.json")
    recorded = (receipt.get("files") or {}).get("face") or {}
    profile = {"story":story,"actor":actor,"step":"เก็บ UV","category":recipe["category"],
               "label":recipe["label"],"profile":recipe["profile"],"source":recipe["source"],
               "target":recipe["target"],"next":recipe["next"],"workflow":recipe["workflow"], "scalp_policy":recipe["scalp_policy"], "target_size":recipe["target_size"],"upscale_model":recipe["upscale_model"],"upscale_fallback":recipe["upscale_fallback"],"no_submission":True}
    try:
        valid = (original.is_file() and original.resolve().is_relative_to(run.resolve()) and
                 original.stat().st_size <= 50_000_000 and receipt.get("mesh")=="CC_Base_Body" and
                 receipt.get("material")=="Std_Skin_Head" and recorded.get("size")==[4096,4096] and
                 recorded.get("sha256")==hashlib.sha256(original.read_bytes()).hexdigest())
    except (OSError,ValueError):
        valid = False
    if not valid:
        return dict(profile,status="needs_cc5_export",reason="สำรอง Base Color หัวจริง 4K ของตัวละครนี้ก่อน")
    out = next((area/f"recipe_round_{n:02d}" for n in range(1,100) if not (area/f"recipe_round_{n:02d}").exists()),None)
    if out is None:
        return dict(profile,status="no_empty_round")
    args = ["-X","utf8",str(base/recipe["script"]),"--profile",recipe["profile"],
            "--uv",str(original),"--out",str(out),"--name",actor[:72]+"_uv"]
    design_path=area/"scalp_design.json"
    design=cc5_obj(design_path)
    if (not receipt.get("actor") or design.get("actor")!=receipt.get("actor")
            or design.get("source_sha256")!=recorded.get("sha256")
            or design.get("mode") not in ("paint","preserve","bald")
            or not isinstance(design.get("brief"),str) or not design["brief"].strip()
            or not isinstance(design.get("references",[]),list)):
        return dict(profile,status="needs_scalp_design",reason="ระบุ Scalp ตามแบบจริง: paint/preserve/bald + hair-brief. ห้ามตีความ UV โล่งเป็นหัวล้าน. ใช้ --scalp-mode/--hair-brief/--hair-ref หรือ scalp_design.json ที่ผูก actor และ source_sha256.",command_prefix=args,design_path=str(design_path),design_schema={"actor":receipt.get("actor"),"source_sha256":recorded.get("sha256"),"mode":"paint|preserve|bald","brief":"<actual actor design>","references":[]})
    args += ["--scalp-design",str(design_path)]
    return dict(profile,status="ready_to_invoke",cwd=str(base),executable=sys.executable,
                execution_route="existing Dino shell / local Python",arguments=args,validation_arguments=args+["--dry-run"])


def cc5_board_activity(root,story,actor):
    if not all(cc5_id(v) for v in (story,actor)):
        return None
    out=Path(root).parent/"CC5 Characters"/"runs"/story/"actor_evidence"/actor/"outfit_board"
    f=out/"execution_receipt.json"
    d=cc5_obj(f)
    if (d.get("story"),d.get("actor"),d.get("step"))!=(story,actor,"outfit_board") or not number(d.get("started_at")):
        return None
    state=d.get("state")
    result={"running":"ส่งสร้างบอร์ดชุดแล้ว","failed":"งานสร้างบอร์ดชุดไม่สำเร็จ",
            "completed":"ได้บอร์ดชุดแล้ว • "+("เสื้อปล่อยชาย" if d.get("layer")=="untucked" else "เสื้อเก็บในกางเกง")+" • ยังไม่ได้ทำแพตเทิร์น"}.get(state)
    if not result:return None
    params={"receipt":str(f),"result":result}
    if state=="completed":
        filename=d.get("artifact")
        if not isinstance(filename,str) or Path(filename).name!=filename:return None
        candidate=out/filename
        try:
            if (candidate.resolve().parent!=out.resolve() or not candidate.is_file() or
                    candidate.stat().st_size>15_000_000 or hashlib.sha256(candidate.read_bytes()).hexdigest()!=d.get("sha256")):
                return None
        except OSError:return None
        params["artifact"]=str(candidate)
        params["fit_order"]=d.get("fit_order",[])
        params["sha256"]=d.get("sha256")
    return {"id":"cc5:"+story+":"+actor+":outfit_board", "tool":safe(d.get("tool"),150),
            "scope":{"workflow":"cc5","story":story,"actor":actor,"step":"outfit_board"},
            "source":"cc5_receipt","status":state,"at":number(d["started_at"]),
            "finished_at":number(d.get("finished_at")),"time_basis":"เวลาเริ่มรันจริง",
            "command":safe(d.get("command","")),"parameters":params,"output":{"stdout":result}}


def cc5_preview_inventory(root,story,actor,step):
    if not all(cc5_id(v) for v in (story,actor)):
        return []
    run=Path(root).parent/"CC5 Characters"/"runs"/story
    base=run/"actor_evidence"/actor
    if not base.is_dir():return []
    allowed={".png",".jpg",".jpeg",".webp"}
    items=[]
    def add(key,name,path,sha=None,label="รูปประกอบของตัวละครนี้"):
        try:
            if (not path.resolve().is_relative_to(base.resolve()) or path.suffix.lower() not in allowed
                    or not path.is_file() or path.is_symlink() or path.stat().st_size>15_000_000):
                return
            st=path.stat()
        except (OSError,ValueError):return
        proof={"sha256":sha,"cc5":True} if isinstance(sha,str) and re.fullmatch("[a-f0-9]{64}",sha) else None
        items.append({"name":name,"path":str(path),"proof":proof,"label":label,
                "step":key,"mtime_ns":st.st_mtime_ns})
    board=cc5_board_activity(root,story,actor)
    if board and board["status"]=="completed":
        q=board["parameters"]
        add("outfit_board","บอร์ดออกแบบชุดปัจจุบัน",Path(q["artifact"]),q["sha256"],"บอร์ดออกแบบ ไม่ใช่ชุดบนตัวจริง")
    portrait=cc5_obj(base/"portrait.json")
    if (portrait.get("story"),portrait.get("actor"),portrait.get("kind"))==(story,actor,"face_reference"):
        add("portrait","ภาพเรฟใบหน้า",base/"portrait.jpg",portrait.get("sha256"),"ภาพเรฟใบหน้า")
    uv=base/"face_uv_01"
    if uv.is_dir():
        for d in sorted(uv.glob("hair_uv_round_[0-9][0-9]"),reverse=True):
            receipt=cc5_obj(d/"applied_receipt.json")
            if receipt.get("rgb_exact_verified") is not True:continue
            for f in sorted(d.glob("*สามมุม.jpg"))[:1]:
                add("face_uv","พรีวิว UV จาก CC5 · สามมุม",f,label="ภาพตรวจ CC5 ของงานเก็บ UV")
            if any(x["step"]=="face_uv" for x in items):break
    # Any future step can publish a checked image without a code change or a new window.
    manifest=cc5_obj(base/"preview_images.json")
    if (manifest.get("story"),manifest.get("actor"))==(story,actor):
        for x in (manifest.get("images") or [])[:40]:
            if not isinstance(x,dict) or not cc5_id(x.get("step")):continue
            name,path,sha=x.get("label"),x.get("path"),x.get("sha256")
            if not all(isinstance(v,str) and v for v in (name,path,sha)):continue
            if not re.fullmatch("[a-f0-9]{64}",sha):continue
            add(x["step"],safe(name,100),base/path,sha,"ภาพที่บันทึกจากงาน")
    return sorted(items,key=lambda x:(x["step"]!=step,-x["mtime_ns"]))[:30]


def cc5_observed_activity(root,story,actor,step):
    """Real CC5 UV evidence; historical receipt times are not command start times."""
    if step=="outfit_board":
        observed=cc5_board_activity(root,story,actor)
        return [observed] if observed else []
    if step!="face_uv" or not all(cc5_id(v) for v in (story,actor)):
        return []
    base=Path(root).parent/"CC5 Characters"
    area=base/"runs"/story/"actor_evidence"/actor/"face_uv_01"
    original=area/"face_source.png"
    source=cc5_obj(area/"source_receipt.json")
    identity=source.get("object_id")
    if not identity or source.get("material")!="Std_Skin_Head" or not original.is_file():
        return []
    ctx={"workflow":"cc5","story":story,"actor":actor,"step":step}
    out=[]
    def row(file,tool,phase,summary,journal=None):
        stamp=file.stat().st_mtime
        e=journal or {}
        out.append({"id":"cc5:"+story+":"+actor+":"+file.parent.name+":"+file.name,
                    "source":"cc5_receipt","scope":ctx,"tool":tool,"status":phase,
                    "at":number(e.get("started_at")) or stamp,
                    "time_basis":"เวลาเริ่มรันจริง" if number(e.get("started_at")) else "เวลาบันทึกหลักฐาน (ไม่ใช่เวลาเริ่มรัน)",
                    "finished_at":number(e.get("finished_at")),"command":safe(e.get("command","")),
                    "parameters":{"receipt":str(file),"result":summary},
                    "output":{"stdout":summary}})
    rounds=[area]+sorted([d for d in area.iterdir() if d.is_dir()
            and re.fullmatch(r"(?:recipe|hair_uv)_round_[0-9]{2}",d.name)], key=lambda q:q.name)
    for d in rounds[-25:]:
        if d.resolve()!=area.resolve() and d.resolve().parent!=area.resolve():
            continue
        try:
            jfile=d/"execution_receipt.json"
            j=cc5_obj(jfile)
            if (j and Path(j.get("source_uv","")).resolve()==original.resolve()
                    and j.get("profile")=="cc5_face_uv_4k" and number(j.get("started_at"))):
                phase=j.get("state")
                if phase in ("running","completed","failed"):
                    row(jfile,"Dino · CC5 UV Python → Tidmunz GPT Web",phase,
                        {"running":"เริ่มส่ง atlas จริงแล้ว","completed":"GPT Web ส่งภาพกลับ; ยังไม่ใช่ผิวที่ใส่ใน CC5",
                         "failed":"สคริปต์ UV รายงานข้อผิดพลาด"}[phase],j)
            else:
                for report in sorted(d.glob("*_report.json"))[:4]:
                    r=cc5_obj(report)
                    raw=Path(r.get("raw_output",""))
                    if (r.get("profile")=="cc5_face_uv_4k" and Path(r.get("source_uv","")).resolve()==original.resolve()
                            and raw.resolve().parent==d.resolve() and raw.is_file()):
                        row(report,"Tidmunz GPT Web · แก้ atlas","completed","ได้รับภาพ UV จาก GPT Web; ยังไม่ใช่ผิวที่ใส่ใน CC5")
            file=d/"applied_receipt.json"
            r=cc5_obj(file)
            back=d/"embedded_readback.png"
            if (r.get("object_id")==identity and r.get("material")=="Std_Skin_Head"
                    and r.get("size")==[4096,4096] and r.get("rgb_exact_verified") is True and back.is_file()
                    and back.resolve().parent==d.resolve()):
                saved="บันทึกแล้ว" if r.get("saved_project") is True else "ยังไม่เซฟโปรเจกต์"
                row(file,"CC5 Bridge · ใส่และอ่านกลับ UV 4K","completed","อ่านกลับสีฝังตรงกับไฟล์จริง · "+saved)
        except (OSError,ValueError,TypeError):
            continue
    return out


def cc5_portrait_evidence(run, story, actor):
    evidence_root = run / "actor_evidence" / actor
    portrait = False
    if evidence_root.is_dir():
        evidence = cc5_obj(evidence_root / "portrait.json")
        photo = evidence_root / "portrait.jpg"
        try:
            if (evidence.get("story"), evidence.get("actor"), evidence.get("kind"), evidence.get("artifact")) == (
                    story, actor, "face_reference", "portrait.jpg") and photo.resolve().is_relative_to(run.resolve()):
                with photo.open("rb") as src:
                    payload = src.read(8_000_001)
                portrait = (len(payload) <= 8_000_000 and payload.startswith(bytes.fromhex("ffd8ff"))
                            and hashlib.sha256(payload).hexdigest() == evidence.get("sha256"))
        except (OSError, ValueError):
            pass
    return portrait


from functools import lru_cache

@lru_cache(maxsize=100)
def cc5_artifact_hash(path, size, changed):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def cc5_uv_face_deliveries(dest,story,cast):
    if not isinstance(dest,str) or not dest:
        return {}
    desktop=(Path.home()/"Desktop").resolve()
    base=Path(dest).resolve()
    if base==desktop or not base.is_relative_to(desktop):return {}
    evidence=base/"หลักฐานภาพ"
    if not evidence.is_dir() or evidence.resolve().parent!=base:return {}
    found={}
    for file in sorted(evidence.glob("*/UV Face/uv_receipt.json"))[:100]:
        try:
            parent=file.parent.resolve()
            if (parent.name!="UV Face" or parent.parent.parent!=evidence.resolve()
                    or file.resolve().parent!=parent):continue
            j=cc5_obj(file)
            actor=j.get("actor")
            if (j.get("story")!=story or not isinstance(actor,str) or actor not in cast or j.get("step")!="face_uv"
                or j.get("size")!=[4096,4096] or j.get("material")!="Std_Skin_Head"
                or j.get("rgb_exact_verified") is not True or j.get("user_review")!="accepted"):continue
            name=j.get("artifact")
            if not isinstance(name,str) or Path(name).name!=name or not name.lower().endswith(".png"):continue
            f=parent/name
            st=f.stat()
            if f.resolve().parent!=parent or not 32<st.st_size<=40_000_000:continue
            if cc5_artifact_hash(str(f),st.st_size,st.st_mtime_ns)!=j.get("sha256"):continue
            found[actor]={"file":str(f),"saved_project":j.get("saved_project") is True}
        except (OSError,ValueError,TypeError):continue
    return found

def cc5_desktop_image_folder(root,story):
    manifest=cc5_obj(Path(root).parent/"CC5 Characters"/"stories"/(story+".json"))
    try:
        desktop=(Path.home()/"Desktop").resolve()
        d=Path(manifest["out_dir"]).resolve()
        if d!=desktop and d.is_relative_to(desktop) and d.is_dir():
            folder=d/"หลักฐานภาพ"
            if folder.resolve().parent==d:return folder
    except (KeyError,TypeError,ValueError,OSError):pass
    return None

def cc5_evidence_folder(root,story,actor,names):
    d=cc5_desktop_image_folder(root,story)
    if d is None or actor not in names:return None
    name=names[actor]
    if not isinstance(name,str) or not name or name in (".","..") or name[-1] in " ." or re.search(r'[\\/:*?"<>|]',name):
        name=actor
    folder=d/name
    return folder if folder.resolve().parent==d.resolve() else None

def cc5_headshot_images(root,story,actor):
    base=Path(root).parent/"CC5 Characters"
    cfg=cc5_obj(base/"stories"/(story+".json")).get("characters") or {}
    char=cfg.get(story+"_"+actor) or cfg.get(actor) or {}
    job=char.get("staging_job") or story+"_"+actor
    name=char.get("name")
    if not cc5_id(job) or not isinstance(name,str) or Path(name).name!=name:return []
    work=LOCAL/"Tidmunz Studio/snapgen_data/cc5_jobs"/job
    ctx=cc5_obj(work/"face_chat_context.json")
    if ctx.get("owner_story")!=story or ctx.get("owner_job") not in (job,story+"_"+actor):return []
    try:
        if not (work/(name+".ccProject")).is_file():return []
        with (work/"result.txt").open(encoding="utf-8") as f:t=f.read(16001)
        if not re.search(r"^OK +headshot \([^\r\n]+\) RL_OK\s*$",t,re.M):return []
    except OSError:return []
    return [work/(name+".png"),work/(name+"_side.png")]

def cc5_sync_desktop_images(root,story,names):
    """Publish proof from actual current actor outputs; never touch source or old stories."""
    import shutil
    from PIL import Image
    manifest=cc5_obj(Path(root).parent/"CC5 Characters"/"stories"/(story+".json"))
    uv_delivered=cc5_uv_face_deliveries(manifest.get("out_dir"),story,names)
    for actor in list(names)[:50]:
        if not cc5_id(actor):continue
        folder=cc5_evidence_folder(root,story,actor,names)
        if folder is None:continue
        items=cc5_preview_inventory(root,story,actor,"")
        candidates=[(im["step"],Path(im["path"]),im["proof"]["sha256"],im["name"])
                    for im in items if im["proof"] and im["step"]!="face_uv"]
        uv=uv_delivered.get(actor)
        if uv:
            atlas=Path(uv["file"])
            receipt=cc5_obj(atlas.parent/"uv_receipt.json")
            candidates.append(("face_uv",atlas,receipt.get("sha256"),"UV Face ใบหน้า 4K"))
            name=receipt.get("preview")
            if isinstance(name,str) and name and Path(name).name==name and (atlas.parent/name).resolve().parent==atlas.parent.resolve():
                candidates.append(("face_uv",atlas.parent/name,receipt.get("preview_sha256"),"ภาพตรวจ UV Face สามมุม"))
        for f in cc5_headshot_images(root,story,actor):
            candidates.append(("headshot",f,None,"ภาพจาก CC5"))
        if not candidates:continue
        book=folder/"ภาพหลักฐาน.json"
        data=cc5_obj(book)
        if (data.get("story"),data.get("actor"))!=(story,actor):
            data={"story":story,"actor":actor,"images":[]}
        saved={str(x.get("sha256")):x for x in data.get("images",[]) if isinstance(x,dict)}
        for step,p,expected,label in candidates:
            try:
                st=p.stat()
                if not p.is_file() or p.is_symlink() or not 12<st.st_size<=15_000_000:continue
                h=cc5_artifact_hash(str(p),st.st_size,st.st_mtime_ns)
                if expected and expected!=h:continue
                if h in saved:continue
                with Image.open(p) as img:
                    if img.format not in ("PNG","JPEG","WEBP"):continue
                    img.verify()
                segment={"portrait":"ภาพเรฟใบหน้า","headshot":"ใบหน้า 3D",
                         "patterns":"แบบแพตเทิร์น","outfit_board":"แบบชุด","face_uv":"UV Face"}.get(step,step)
                target=(folder/segment/p.name)
                if target.resolve().parent.parent!=folder.resolve():continue
                target.parent.mkdir(parents=True,exist_ok=True)
                if target.exists() and cc5_artifact_hash(str(target),target.stat().st_size,target.stat().st_mtime_ns)!=h:
                    target=target.with_name(target.stem+"-"+h[:8]+target.suffix)
                if not target.exists():
                    t=target.with_suffix(target.suffix+".tmp");shutil.copyfile(p,t);t.replace(target)
                st2=target.stat()
                if cc5_artifact_hash(str(target),st2.st_size,st2.st_mtime_ns)!=h:continue
                item={"step":step,"sha256":h,"file":target.relative_to(folder).as_posix(),"label":label}
                data["images"].append(item);saved[h]=item
                t=book.with_suffix(".tmp")
                t.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8");t.replace(book)
            except (OSError,ValueError,TypeError,Image.DecompressionBombError):continue

def cc5_desktop_image_evidence(root,story,actor,names):
    folder=cc5_evidence_folder(root,story,actor,names)
    if not folder:return {}
    book=cc5_obj(folder/"ภาพหลักฐาน.json")
    if (book.get("story"),book.get("actor"))!=(story,actor):return {}
    found={}
    for x in book.get("images",[]):
        try:
            if not isinstance(x,dict) or not cc5_id(x.get("step")):continue
            f=folder/x["file"]
            if not f.resolve().is_relative_to(folder.resolve()):continue
            st=f.stat()
            if not f.is_file() or st.st_size>15_000_000:continue
            if cc5_artifact_hash(str(f),st.st_size,st.st_mtime_ns)==x["sha256"]:
                found[x["step"]]=str(f)
        except (OSError,ValueError,KeyError,TypeError):continue
    return found

CC5_SHORTS_FLOW=(
 ("shorts_open","1. เปิดและยืนยันตัวนายบุญธรรมใน CC5","CC5 Bridge · ยืนยันตัวละครและอ่านร่างจากงานที่เปิด"),
 ("shorts_measure","2. วัดร่างจริง · เอว สะโพก ต้นขา","CC5 Bridge → Python · วัดจากร่างที่ส่งออก"),
 ("shorts_gpt","3. GPT ออกแบบชิ้นแพตเทิร์นกางเกง","Tidmunz Image → GPT Web · ใช้บอร์ดชุดล่าสุด"),
 ("shorts_metric","4. ขึ้นแพตเทิร์นกางเกงขนาดจริง","Python · แปลงแบบ GPT ตามสัดส่วน CC5"),
 ("shorts_check","5. ตรวจ 11 คู่ตะเข็บและเปิดผังใน Blender","Blender · ตรวจผัง 2D และไฟล์ที่เปิดกลับ"),
 ("blender_datalink","ส่งตัวละครเข้า Blender · T-pose","CC5 → Blender Data Link · ส่งเฉพาะตัวละคร ไม่ส่งชุดที่ยังไม่ผ่าน"),
 ("shorts_assemble","6. ประกอบแพตเทิร์นเป็นกางเกง 3D","Blender · ประกอบชิ้นหน้า หลัง และขอบเอว"),
 ("shorts_fit","7. ฟิตเอว สะโพก และขากางเกงบนร่างจริง","Blender/CC5 · วัดระยะกับร่างจริง"),
 ("shorts_motion","8. ตรวจกางเกงในท่ายืน นั่ง และเดิน","CC5 · ตรวจผ้าทะลุและการเคลื่อนไหว"),
 ("shirt_pattern","9. ขึ้นแพตเทิร์นเสื้อปล่อยชายหลังฟิตกางเกง","GPT / Blender · ขึ้นแบบเสื้อรอบกางเกงที่ฟิตแล้ว"),
 ("shirt_fit","10. ประกอบและฟิตเสื้อบนชุดจริง","Blender/CC5 · ทำเสื้อและทาบกับชุดเดิม"),
 ("layers_check","11. ตรวจชายเสื้อกับขอบกางเกงและท่าจริง","CC5 · ตรวจการซ้อนชั้นและผ้าทะลุ"),
 ("outfit_material","12. ทำวัสดุและ UV ของชุด","Blender/CC5 · ตรวจวัสดุและ UV ของเสื้อและกางเกง"),
 ("outfit_apply","13. ใส่ชุดและเก็บภาพหน้า ข้าง หลังใน CC5","CC5 · ยืนยันชุดจริงและบันทึกภาพตรวจ"),
)
def cc5_live_job_now(events,story,actor,now):
    latest={}
    for e in events:
        q=e.get("scope") or {}
        if (q.get("workflow"),q.get("story"),q.get("actor"))!=("cc5",story,actor):continue
        if e.get("event") not in ("workspace_tool_started","workspace_tool_finished"):continue
        k=e.get("call_id")
        if not k:continue
        latest[k]=e
    active=[e for e in latest.values() if e.get("event")=="workspace_tool_started"
        and 0<=now-number(e.get("at"))<300]
    return max(active,key=lambda e:number(e.get("at"))) if active else None

def cc5_shorts_workflow(root,story,actor,ev=None):
    if (story,actor)!=("luk_thewada","buntham"):return []
    base=Path(root).parent/"CC5 Characters"/"runs"/story
    g=base/"garment_creation"/"luk_thewada_buntham"/"lounge_shorts_v1"
    if not g.is_dir():return []
    def checked(path,expected):
        try:
            st=path.stat()
            return bool(expected and 0<st.st_size<=100_000_000
                 and cc5_artifact_hash(str(path),st.st_size,st.st_mtime_ns)==expected)
        except OSError:return False
    evidence={}
    body=g/"body_for_measurement.obj"
    bridge=cc5_obj(g/"body_export_receipt.json")
    if bridge.get("status")=="ok" and body.is_file() and "5366436495616" in str(bridge.get("log","")):
        evidence["shorts_open"]="CC5 Bridge ยืนยันร่างนายบุญธรรมตอนส่งออก (ไม่ใช่สถานะหน้าต่างปัจจุบัน)"
    m=cc5_obj(g/"body_measurements.json")
    if "shorts_open" in evidence and checked(body,m.get("body_sha256")):
        evidence["shorts_measure"]="วัดจากร่างจริง · เอว "+str(m.get("waist_cm"))+" ซม. · สะโพก "+str(m.get("hip_cm"))+" ซม."
    img=base/"actor_evidence"/actor/"patterns"/"gpt_shorts_design_v1"/"นายบุญธรรม_แพตเทิร์น_GPT.jpg"
    p=cc5_obj(base/"actor_evidence"/actor/"preview_images.json")
    records=p.get("images") if (p.get("story"),p.get("actor"))==(story,actor) else []
    for x in records or []:
        if isinstance(x,dict) and str(x.get("path","")).endswith(img.name) and checked(img,x.get("sha256")):
            evidence["shorts_gpt"]="ภาพแบบ GPT แยกชิ้นหน้าหลังและขอบเอว 5 ชิ้น"
            break
    metric=cc5_obj(g/"metric_pattern_receipt.json")
    if ("shorts_gpt" in evidence and "shorts_measure" in evidence
        and metric.get("source_design_sha256")==cc5_artifact_hash(str(img),img.stat().st_size,img.stat().st_mtime_ns)
        and checked(g/"pattern.ac9.json",metric.get("pattern_sha256"))):
        evidence["shorts_metric"]="แพตเทิร์น 5 ชิ้น ขนาดมิลลิเมตร · pattern.ac9.json"
    b=cc5_obj(g/"blender_metric_outline_receipt.json")
    if ("shorts_metric" in evidence and b.get("pattern_sha256")==metric.get("pattern_sha256")
        and b.get("closed_outline_count")==5 and b.get("stitch_pairs_checked_in_source")==11
        and checked(g/"Buntham_Shorts_Flat_Pattern.blend",b.get("blend_sha256"))):
        evidence["shorts_check"]="เปิดไฟล์ Blender กลับแล้ว · ผังปิด 5 ชิ้น ตะเข็บตรง 11 คู่"
    dl=cc5_obj(g/"blender_datalink_receipt.json")
    f=g/"Buntham_DataLink_TPose.blend"
    if ((dl.get("story"),dl.get("actor"),dl.get("transport"))==(story,actor,"Reallusion Blender Data Link")
            and dl.get("t_pose_verified") is True and dl.get("rig_verified") is True
            and dl.get("garment_excluded") is True and f.is_file()):
        st=f.stat()
        if dl.get("blend_sha256")==cc5_artifact_hash(str(f),st.st_size,st.st_mtime_ns):
            evidence["blender_datalink"]="Blender รับตัวละครพร้อมโครงกระดูกใน T-pose แล้ว · ไม่รวมกางเกงเดิม"
    later={
        "shorts_assemble":("assembled_geometry",(".obj",".blend",".fbx")),
        "shorts_fit":("same_body_fitting_verified",(".blend",".obj",".fbx",".ccproject")),
        "shorts_motion":("standing_sitting_walking_checked",(".mp4",".png",".jpg",".json")),
        "shirt_pattern":("outer_pattern_checks_passed",(".json",".blend")),
        "shirt_fit":("outer_fitting_verified",(".blend",".obj",".fbx",".ccproject")),
        "layers_check":("hem_waist_collision_checked",(".mp4",".png",".jpg",".json")),
        "outfit_material":("garment_material_uv_verified",(".blend",".fbx",".ccproject",".json")),
        "outfit_apply":("cc5_outfit_readback_verified",(".ccproject",".iavatar",".png",".jpg")),
    }
    for key,(gate,exts) in later.items():
        q=cc5_obj(g/(key+"_receipt.json"))
        if ((q.get("story"),q.get("actor"),q.get("step"))!=(story,actor,key)
                or q.get("body_sha256")!=m.get("body_sha256") or q.get(gate) is not True):continue
        name=q.get("artifact")
        if not isinstance(name,str) or not name:continue
        f=g/name
        if (f.resolve().is_relative_to(g.resolve()) and f.suffix.lower() in exts
                and checked(f,q.get("sha256"))):
            evidence[key]="ตรวจไฟล์ตรงหลักฐานของขั้นนี้ · "+f.name
    events=ev if ev is not None else tail_events(Path(root)/"progress"/"now_log.txt",b"@workspace ",cap=524288,max_events=300)
    phases={}
    per_call={}
    for e in events:
        w=e.get("scope",{})
        if (w.get("workflow"),w.get("story"),w.get("actor"))!=("cc5",story,actor):continue
        key=cc5_shorts_history_step(e)
        if key:
            per_call[(key,e.get("call_id") or key)]=e
    for (key,_),e in per_call.items():
        active=e.get("event")=="workspace_tool_started"
        if active and time.time()-number(e.get("at"))>=300:continue
        prev=phases.get(key,{})
        rank=lambda v:(v.get("event")=="workspace_tool_started",number(v.get("at")))
        if rank(e)>=rank(prev):phases[key]=e
    result=[]
    for key,label,tool in CC5_SHORTS_FLOW:
        event=phases.get(key,{})
        phase="active" if event.get("event")=="workspace_tool_started" else "fix" if event.get("status") in FAILED else "pending"
        detail=tool
        if key in evidence and phase!="active":
            phase,detail="done",evidence[key]
        result.append((key,label,phase,detail))
    return result

def cc5_shorts_history_step(event):
    old={"buntham-shorts-gpt-v1":"shorts_gpt","buntham-shorts-metric-v1":"shorts_metric"}
    key=event.get("scope",{}).get("step")
    return old.get(event.get("call_id")) or (key if any(key==i[0] for i in CC5_SHORTS_FLOW) else None)

def cc5_checklist(root, story, actor=None):
    if not cc5_id(story):
        return {}, []
    base = tool_catalog.portable.cc5_root(root)
    run = base / "runs" / story
    manifest = cc5_obj(base / "stories" / (story+".json"))
    brief = cc5_obj(run / "cast_brief.json")
    cast = {}
    items = brief.get("characters")
    for item in items if isinstance(items,list) else ():
        if isinstance(item,dict) and cc5_id(item.get("key")):
            cast[item["key"]] = safe(item.get("name") or item["key"], 100)
    entries = manifest.get("characters")
    for key, item in entries.items() if isinstance(entries,dict) else ():
        if cc5_id(key) and isinstance(item,dict):
            short = key.removeprefix(story + "_")
            title = safe(item.get("name") or key, 100)
            if short in cast and cast[short] == title:
                continue
            cast.setdefault(key,title)
    production_cast = dict(cast)
    # The source story can include supporting cast still missing a production ticket.
    # Keep those selectable; the Python runner rejects unregistered/mismatched tickets.
    raw_cast=manifest.get("cast_brief")
    if isinstance(raw_cast,dict):
        for key,item in raw_cast.items():
            name=item.get("name") if isinstance(item,dict) else None
            if cc5_id(key) and isinstance(name,str) and name not in cast.values():
                cast.setdefault(key,safe(name,100))
    rows = []
    def add(key,title,status="pending",detail=""):
        rows.append((key,title,status,detail))
    add("cast","โหลดและแยกรายชื่อตัวละคร","done" if cast else "pending",f"พบ {len(cast)} รายการในข้อมูลเรื่อง" if cast else "")
    try:
        owner = load_module(base / "tools/ai_cc5_state.py","workspace_cc5_state")
        steps, gate = owner.State(base).preparation(story)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError):
        steps, gate = (), {}
    for i, title in enumerate(("รับบรีฟ","วิเคราะห์บทและช่วงวัย","ออกแบบตัวละคร","ตรวจความพร้อม","สร้างไฟล์รายชื่อตัวละคร (RTF)")):
        status, detail = "pending",""
        if i<len(steps):
            _,path,label=steps[i]
            detail=path.name
            status={"พร้อม":"done","ต้องเตรียมเพิ่ม":"fix","รอตรวจ":"review"}.get(label,"pending")
            if i==3 and not gate:
                status="pending"
        add("prep"+str(i),title,status,detail)
    desktop = Path.home() / "Desktop"
    dest = manifest.get("out_dir")
    save_status, detail = "pending", "ยังไม่ตั้งโฟลเดอร์ Desktop"
    if isinstance(dest,str) and dest:
        try:
            configured = Path(os.path.expandvars(dest)).resolve()
            on_desktop = configured != desktop.resolve() and configured.is_relative_to(desktop.resolve())
            if on_desktop and configured.is_dir():
                save_status, detail = "done", configured.name
            else:
                detail = "โฟลเดอร์ที่ตั้งไว้ไม่ได้อยู่บน Desktop" if not on_desktop else "ยังไม่พบโฟลเดอร์ที่ตั้งไว้"
        except (ValueError,OSError):
            detail="อ่านปลายทางไม่ได้"
    add("desktop","สร้างโฟลเดอร์ส่งงานบน Desktop",save_status,detail)
    portrait_actors = {key for key in production_cast if cc5_portrait_evidence(run, story, key)}
    ready, total = len(portrait_actors), len(production_cast)
    remaining = [name for key,name in production_cast.items() if key not in portrait_actors]
    add("portraits_total", f"ภาพเรฟใบหน้าทั้งเรื่อง · {ready}/{total}",
        "done" if total > 0 and ready == total else "incomplete" if total else "pending",
        ("เหลือ: " + ", ".join(remaining)) if remaining else
        ("ภาพเรฟครบตามรายชื่อ" if total else "ยังไม่มีรายชื่อตัวละคร"))
    face_delivered=cc5_uv_face_deliveries(dest,story,production_cast)
    uv_remaining=[name for key,name in production_cast.items() if key not in face_delivered]
    add("face_uv_total",f"UV Face ทั้งเรื่อง · {len(face_delivered)}/{total}",
        "done" if total and len(face_delivered)==total else "incomplete" if total else "pending",
        ("เหลือ: "+", ".join(uv_remaining)) if uv_remaining else "ไฟล์ UV Face ครบตามรายชื่อ")
    if actor not in cast:
        actor = None
    image_proof=cc5_desktop_image_evidence(root,story,actor,cast) if actor else {}
    state = {}
    if actor:
        live=cc5_obj(run/"ai_cc5_state.json")
        parked=cc5_obj(run/"ai_cc5_actors"/(actor+".json"))
        for item in (live,parked):
            if (item.get("story"),item.get("actor"))==(story,actor) and cc5_id(item.get("label")):
                state=item;break
    done = state.get("done")
    done=set(x for x in done if isinstance(x,str)) if isinstance(done,list) else set()
    qa, checks, qa_bound, qa_verified = {}, {}, False, False
    label=state.get("label")
    if label:
        p=run/"ai_cc5"/label/"qa.json"
        qa=cc5_obj(p)
        review=state.get("review")
        review_sha=review.get("review_sha") if isinstance(review,dict) else None
        avatar_sha=state.get("export_sha")
        qa_bound=bool(review_sha and avatar_sha and qa.get("review_sha")==review_sha and qa.get("avatar_sha")==avatar_sha)
        if qa_bound and isinstance(qa.get("checks"),dict):
            checks=qa["checks"]
            try:
                qa_verified=bool("qa" in done and state.get("qa_sha")==hashlib.sha256(p.read_bytes()).hexdigest())
            except OSError:
                pass
    g_records = {}
    fail = {}
    if label:
        folder = run/"ai_cc5"/label
        fail=cc5_obj(folder/"last_fail.json")
        g=folder/"garment"
        cfg=cc5_obj(g/"flow_config.json")
        if (cfg.get("story"),cfg.get("actor"),cfg.get("label"))==(story,actor,label):
            g_records=cc5_obj(g/"flow_state.json")
    def garment_row(key):
        record=g_records.get(key)
        if not isinstance(record,dict):
            return ("unknown" if state else "pending","")
        status={"done":"done","fail":"fix","start":"active","started":"active","in_progress":"active",
                "waiting_review":"review"}.get(record.get("status"),"unknown")
        return status,safe(record.get("note"),240)
    def quality(key):
        item=checks.get(key)
        if isinstance(item,dict) and item.get("evidence"):
            result=item.get("result")
            if result=="FIX": return "fix"
            if result=="PASS" and qa_verified: return "pass"
            if result in ("PASS","REVIEW"): return "review"
        return "review" if qa else ("unknown" if state else "pending")
    def outcome(key, after=()):
        if key in done:
            return "done"
        if fail.get("step")==key:
            return "fix"
        if any(x in done for x in after):
            return "unknown"
        return "pending"
    portrait = actor in portrait_actors
    add("portrait","ภาพเรฟใบหน้า","done" if portrait else "unknown" if state else "pending",
        "พบไฟล์เรฟตรงเรื่องและตัวละคร; ไม่ใช่ผลตรวจโครงหน้า 3D" if portrait else "ต้องมีเรฟของตัวนี้ ไม่ใช้ภาพจากตัวอื่น")
    headshot = False
    if actor and portrait:
        char = entries.get(f"{story}_{actor}") or entries.get(actor) or {}
        job = char.get("staging_job") or f"{story}_{actor}"
        if cc5_id(job):
            jobs = Path(os.environ.get("LOCALAPPDATA", "")) / "Tidmunz Studio" / "snapgen_data" / "cc5_jobs"
            work = jobs / job
            context = cc5_obj(work / "face_chat_context.json")
            if context.get("owner_story") == story and context.get("owner_job") in {job, f"{story}_{actor}"}:
                try:
                    output = work / (char.get("name", "") + ".ccProject")
                    result = work / "result.txt"
                    if output.resolve().parent == work.resolve() and output.is_file() and output.stat().st_size > 4096:
                        with result.open(encoding="utf-8") as receipt:
                            result_text = receipt.read(16001)
                        headshot = bool(re.search(r"^OK +headshot \([^\r\n]+\) RL_OK\s*$", result_text, re.M)
                                        and not re.search(r"^(?:FAIL|BATCH FAIL)", result_text, re.M))
                except (OSError, ValueError, TypeError):
                    pass
    add("headshot","สร้างใบหน้า 3D ใน CC5","done" if headshot else "unknown" if state else "pending",
        "CC5 สร้างหัวสำเร็จและมีไฟล์โปรเจกต์; ไม่ต้องเทียบเรฟซ้ำ" if headshot else "รอผลสร้างจาก CC5")
    uv_dir = run / "actor_evidence" / actor / "face_uv_01" if actor else None
    uv_state, uv_detail = ("unknown" if state else "pending"), "ยังไม่มีผลเก็บ UV ใบหน้า"
    if uv_dir and uv_dir.is_dir():
        uv_source = cc5_obj(uv_dir / "source_receipt.json")
        rounds = [child for child in uv_dir.glob("recipe_round_[0-9][0-9]")
                  if child.is_dir() and child.resolve().parent == uv_dir.resolve()]
        active_round = max(rounds, key=lambda q:q.name, default=uv_dir)
        uv_applied = cc5_obj(active_round / "applied_receipt.json")
        uv_face = (uv_source.get("files") or {}).get("face") or {}
        if uv_face.get("size") == [4096,4096] and uv_source.get("material") == "Std_Skin_Head":
            if (uv_applied.get("object_id") == uv_source.get("object_id") and
                    uv_applied.get("material") == "Std_Skin_Head" and uv_applied.get("size") == [4096,4096] and
                    (active_round / "embedded_readback.png").is_file()):
                uv_state, uv_detail = "review", "ใส่ UV ให้ตัวจริงแล้ว; รอตรวจภาพและอนุมัติก่อนเซฟ"
            elif active_round != uv_dir:
                if any(active_round.glob("*_report.json")):
                    uv_state, uv_detail = "review", "ได้ UV รอบใหม่ตามโปรไฟล์ CC5 Studio; ยังไม่ยืนยันการใส่กลับ"
                else:
                    uv_state, uv_detail = "active", "ส่ง UV รอบใหม่ด้วยโปรไฟล์ CC5 Studio แล้ว"
            elif (uv_dir / "tidmunz_out/buntham_uv_ready.png").is_file():
                uv_state, uv_detail = "review", "ได้ภาพ UV ใหม่; ยังไม่ใส่กลับ CC5"
            elif (uv_dir / "tidmunz_run.log").is_file():
                uv_state, uv_detail = "active", "ส่ง Base Color ใบหน้าเข้า GPT Web; ยังไม่ได้ใส่กลับ CC5"
            else:
                uv_state, uv_detail = "active", "สำรอง Base Color ใบหน้า 4K จาก CC5 แล้ว"
    recipe = cc5_image_profile(base)
    if recipe:
        uv_detail += " · เครื่องมือ: Image → UV ใบหน้า 4K (CC5 Studio; ใช้สคริปต์เดิม)"
    if actor in face_delivered:
        evidence=face_delivered[actor]
        uv_state="done"
        uv_detail="ตรวจ UV ใบหน้าและเก็บไฟล์ 4K แล้ว · "+evidence["file"]+(
                  "" if evidence["saved_project"] else " · ยังไม่ได้เซฟทับโปรเจกต์")
    add("face_uv","UV Face · เก็บ UV ใบหน้า",uv_state,uv_detail)
    board=cc5_board_activity(root,story,actor) if actor else None
    board_status,board_detail=garment_row("design")
    if board and board_status not in ("pass","done"):
        board_status={"completed":"pending","running":"active","failed":"fix"}[board["status"]]
        board_detail=board["parameters"]["result"]
    if board and board["status"]=="completed" and "outfit_board" in image_proof:
        board_status="done"
        board_detail="ได้ภาพแบบชุดแล้ว · "+image_proof["outfit_board"]
    add("outfit_board","ออกแบบชุด · ระบุเสื้อใน/นอกกางเกง",board_status,board_detail)
    pattern_state,pattern_detail=("unknown" if state else "pending"),""
    if actor:
        history=tail_events(Path(root)/"progress"/"now_log.txt",b"@workspace ",cap=524288,max_events=300)
        events=[e for e in history if tuple(e.get("scope",{}).get(k) for k in ("workflow","story","actor","step"))
                ==("cc5",story,actor,"patterns")]
        if events:
            event=events[-1]
            if event.get("event")=="workspace_tool_started" and time.time()-number(event.get("at"))<300:
                pattern_state,pattern_detail="active","GPT กำลังออกแบบชิ้นแพตเทิร์น"
            elif event.get("status")=="completed":
                pattern_state,pattern_detail="pending","ได้ภาพแบบจาก GPT · รอไฟล์หลักฐานเข้าโฟลเดอร์"
            elif event.get("status") in FAILED:
                pattern_state,pattern_detail="fix","เครื่องมือออกแบบรายงานว่าไม่สำเร็จ"
    if "patterns" in image_proof and pattern_state not in ("active","fix"):
        pattern_state,pattern_detail="done","มีภาพแบบจาก GPT แล้ว · "+image_proof["patterns"]
    shorts_flow=cc5_shorts_workflow(root,story,actor)
    if shorts_flow:
        phase={x[0]:x for x in shorts_flow}
        for key,title,group in (("patterns","ทำแพตเทิร์นชุด",shorts_flow[:5]),
                                ("fit","ประกอบชุดและฟิตชุด",shorts_flow[6:12])):
            if key=="fit":
                send=phase["blender_datalink"]
                add(send[0],send[1],send[2],send[3])
            active=next((x for x in group if x[2]=="active"),None)
            fault=next((x for x in group if x[2]=="fix"),None)
            group_done=(phase["shorts_check"][2]=="done") if key=="patterns" else all(x[2]=="done" for x in group)
            status="active" if active else "fix" if fault and not group_done else "done" if group_done else "pending"
            detail=(active or fault or ("","",status,""))[3]
            if group_done and not active:
                detail="ไฟล์ขนาดจริงอยู่ในหลักฐานงานและรูปอยู่ใน Preview" if key=="patterns" else "ฟิตแล้วและมีภาพจริงใน Preview"
            if not detail and key=="fit":
                detail=("กางเกงฟิตท่ายืนแล้ว · ยังไม่ทดสอบนั่งหรือเดิน" if phase["shorts_fit"][2]=="done" else
                        "ประกอบกางเกงแล้ว · ยังไม่ได้ฟิตบนตัวจริง" if phase["shorts_assemble"][2]=="done" else
                        "ยังไม่ได้ประกอบหรือฟิตบนตัวจริง")
            if key=="fit":
                count=sum(x[2] in ("done","pass") for x in group)
                pct=round(100*count/len(group))
                if status=="pending" and count:status="partial"
                title=f"{title} · {pct}%"
                detail=f"เสร็จ {count}/{len(group)} งานย่อยจากหลักฐานจริง" + (" · "+detail if detail else "")
            add(key,title,status,detail)
        add("outfit_material","วัสดุและ UV ชุด",phase["outfit_material"][2],phase["outfit_material"][3])
        add("outfit_apply","ใส่ชุดและเก็บภาพ",phase["outfit_apply"][2],phase["outfit_apply"][3])
    else:
        add("patterns","ภาพแบบแพตเทิร์น · ชิ้นในก่อนชิ้นนอก",pattern_state,pattern_detail)
        add("open","เปิดงานตัวนี้ใน CC5",outcome("open"))
        add("fit","วัดตัวและฟิตชุดจริง",outcome("fit"))
    # Display the existing garment flow stages, without adding new gates.
    if not shorts_flow or g_records:
        for uv_key,(uv_title,uv_route) in tool_catalog.GARMENT_STAGES.items():
            uv_status,uv_note=garment_row(uv_key)
            add(uv_key,uv_title,uv_status,uv_route+(" · บันทึกจริง: "+uv_note if uv_note else ""))
    add("hair_mesh","สร้างผม 3D จากรูป · ฟิตหลังชุด","unknown" if state else "pending","ต้องมีเมชจากเรฟและใส่เป็น Hair จริง")
    add("hair_uv","แต่งลาย UV ผม · Scalp เฉพาะจำเป็น","unknown" if state else "pending")
    add("hair_review","ตรวจทรงและสีผมจริงหลายมุม",*garment_row("hair"))
    add("accessory","เครื่องประดับตามบท (ถ้าจำเป็น)","unknown" if state else "pending")
    for key,title in (("render","เรนเดอร์หลายมุมและท่าจริง"),("sheet","ทำภาพรวมตรวจ"),("send","ส่งภาพให้ตรวจ"),
                      ("approve","อนุมัติภาพตัวละคร"),("export","ส่งออก iAvatar และเปิดกลับ"),("qa","ตรวจคุณภาพหลังส่งออก"),("tidy","เก็บงาน")):
        status=outcome(key)
        if key=="approve" and key not in done and "send" in done:
            status="review"
        if key=="qa" and qa and not qa_verified:
            status="fix" if any(quality(f"Q{i:02d}")=="fix" for i in range(1,11)) else "review"
        add(key,title,status,"สถานะจากบันทึก Ai-CC5 ของตัวและรุ่นนี้")
    qa_titles=("ตัวตน / อายุ / รุ่น","ฐานร่างกาย","หน้าและผม","ชุดตรงบท","สภาพเมช",
               "ชุดทะลุในท่าจริง","UV / วัสดุ","งบโพลิกอน","ไฟล์ / ภาพ / หลักฐานส่งออก","เปิด iAvatar กลับ")
    for i,title in enumerate(qa_titles,1):
        key=f"Q{i:02d}"
        rec=checks.get(key)
        evidence=safe(rec.get("evidence"),220) if isinstance(rec,dict) else ""
        add(key,key+" · "+title,quality(key),evidence or ("หลักฐาน QA ไม่ตรงรุ่น" if qa and not qa_bound else ""))
    return cast, rows


CC5_STATUS["partial"]="ทำไปบางส่วน"

def read_cc5_view(root,requested):
    """Read only the chosen actor/step; all filesystem/image checks are off Tk."""
    story,actor,step=requested
    catalog=[x for x in cc5_stories(root) if x[0]==story] if story else []
    if not catalog:
        return {"catalog":[],"cast":{},"rows":[],"actor":"","step":step,"previews":[],"observed":[],"route":None}
    story,_=catalog[0]
    cast,rows=cc5_checklist(root,story,actor or None)
    if actor not in cast:
        actor=""
        rows=[]
    logical="patterns" if step in ("shorts_gpt","shorts_metric","shorts_check") else step
    previews=cc5_preview_inventory(root,story,actor,logical) if actor else []
    if logical=="fit":
        fit_steps={x[0] for x in CC5_SHORTS_FLOW[5:11]}|{"fit"}
        previews.sort(key=lambda x:(x["step"] not in fit_steps,-x["mtime_ns"]))
    if step=="shorts_gpt":previews.sort(key=lambda x:not x["path"].endswith("แพตเทิร์น_GPT.jpg"))
    elif step in ("shorts_metric","shorts_check"):previews.sort(key=lambda x:"ขนาดจริง" not in x["path"])
    observed=cc5_observed_activity(root,story,actor,step) if actor and step else []
    route=cc5_step_image_plan(root,story,actor,"face_uv") if actor and step=="face_uv" else None
    return {"catalog":catalog,"cast":cast,"rows":rows,"actor":actor,"step":step,"previews":previews,"observed":observed,"route":route}

class Workspace(tk.Tk):
    def __init__(self,root=ROOT,dino=DINO,target=None,smoke=False):
        super().__init__()
        self.root=Path(root);self.monitor=Monitor(self.root,dino);self.smoke=smoke
        self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=2,thread_name_prefix="workspace-read")
        self.future=None;self.preview_future=None;self.data={};self.rows={};self.selected=None
        self.prompt_future=None;self.prompt_request=None
        self.resume_future=None;self.resume_target=None
        self.sketch_future=None;self.sketch_target=None
        self.image=None;self.preview_items={};self.closed=False;self.started=time.monotonic();self.last_submit=0.
        icon=Path(__file__).with_name("studio_byte.ico")
        if self.tk.call("tk","windowingsystem")=="win32" and icon.is_file():
            self.iconbitmap(default=str(icon))
        self.title("Studio Hub");self.configure(bg="#f5f9fd")
        self.geometry("960x610");self.minsize(840,525)
        self.protocol("WM_DELETE_WINDOW",self.close)
        style=ttk.Style(self)
        if "clam" in style.theme_names():style.theme_use("clam")
        style.configure(".",font=("Tahoma",9),background="#f5f7fa",foreground="#172235")
        style.configure("Title.TLabel",font=("Tahoma",17,"bold"),foreground="#2169b3")
        style.configure("Sub.TLabel",foreground="#42546a")
        style.configure("Treeview",rowheight=24,background="#ffffff",fieldbackground="#ffffff",foreground="#1a2c3e")
        style.configure("Treeview.Heading",font=("Tahoma",9,"bold"),background="#e2eaf3")
        style.map("Treeview",background=[("selected","#d5e8fb")],foreground=[("selected","#1a2c3e")])
        style.configure("TNotebook.Tab",padding=(10,7))
        self.colab_credit_text=tk.StringVar(value="เครดิต Colab: ยังไม่ตรวจ")
        self.colab_credit_stamp=tk.StringVar(value="")
        self.colab_render_header_text=tk.StringVar(value="")
        header=ttk.Frame(self,padding=(16,8));header.pack(fill="x")
        head=ttk.Frame(header);head.pack(side="left",fill="both",expand=True)
        ttk.Label(head,text="Studio Hub  |  AI Production",style="Title.TLabel").pack(anchor="w")
        self.health=tk.StringVar(value="กำลังอ่านข้อมูลจริง…")
        # Monitor status stays internal; no persistent read/event line.
        self.colab_render_header=ttk.Label(head,textvariable=self.colab_render_header_text,
                                          font=("Tahoma",10,"bold"),wraplength=410)
        bar=ttk.Frame(self,padding=(16,0,16,10));bar.pack(fill="x")
        self.standard_mode=tk.StringVar(value="iClone")
        ttk.Label(bar,text="มาตรฐาน").pack(side="left")
        self.standard_box=ttk.Combobox(bar,textvariable=self.standard_mode,
                                       values=("iClone","CC5"),state="readonly",width=8)
        self.standard_box.pack(side="left",padx=(5,14))
        self.standard_box.bind("<<ComboboxSelected>>",self.change_standard)
        self.catalog_prompt_button=ttk.Button(bar,text="Prompt ฉบับเต็ม",command=self.copy_catalog_prompt)
        self.catalog_prompt_button.pack(side="left",padx=(0,6))
        self.resume_button=ttk.Button(bar,text="คัดลอกทำต่อ",command=self.prepare_resume)
        self.resume_button.pack(side="left",padx=(0,6))
        self.final_check_button=ttk.Button(bar,text="\u0e15\u0e23\u0e27\u0e08\u0e23\u0e2d\u0e1a\u0e2a\u0e38\u0e14\u0e17\u0e49\u0e32\u0e22",command=self.copy_final_review)
        self.final_check_button.pack(side="left",padx=(0,6))
        self.clear_story_button=ttk.Button(bar,text="ลบเรื่องเก่า",command=self.remove_selected_story)
        self.clear_story_button.pack(side="left",padx=(0,6))
        self.catalog_prompt_notice=tk.StringVar(value="")
        self.notice_header=ttk.Label(head,textvariable=self.catalog_prompt_notice,style="Sub.TLabel",width=50)
        self.catalog_prompt_notice.trace_add("write",self.update_header_notice)
        self.story=tk.StringVar(value=target[0] if target else "")
        self.part=tk.StringVar(value=str(target[1]) if target else "")
        self.scope_bar=ttk.Frame(self,padding=(12,0,12,6))
        self.scope_bar.pack(fill="x")
        self.iclone_filters=ttk.Frame(self.scope_bar)
        self.iclone_filters.pack(side="left",fill="x",expand=True)
        ib=self.iclone_filters
        ttk.Label(ib,text="เรื่อง").pack(side="left")
        self.story_box=ttk.Combobox(ib,textvariable=self.story,values=[""]+stories(self.root),state="readonly",width=28,postcommand=self.refresh_story_choices)
        self.story_box.pack(side="left",padx=(5,14));self.story_box.bind("<<ComboboxSelected>>",self.change_story)
        ttk.Label(ib,text="ท่อน").pack(side="left")
        self.part_box=ttk.Combobox(ib,textvariable=self.part,values=parts(self.root,self.story.get()),state="readonly",width=6,postcommand=self.refresh_part_choices)
        self.part_box.pack(side="left",padx=5);self.part_box.bind("<<ComboboxSelected>>",lambda e:self.target_changed())
        self.sketch_button=ttk.Button(ib,text="Storyboard",command=self.create_storyboard_sketch)
        self.sketch_button.pack(side="left",padx=(3,4))
        self.follow_live=tk.BooleanVar(value=True)
        self.all_jobs=tk.BooleanVar(value=True)
        ttk.Checkbutton(ib,text="รวมงานไม่ระบุท่อน",variable=self.all_jobs,command=self.render_activity).pack(side="left",padx=12)
        ttk.Button(bar,text="รีเฟรช",command=self.manual_refresh).pack(side="right")
        ttk.Checkbutton(bar,text="ติดตามคำสั่งล่าสุด",variable=self.follow_live,command=self.follow_changed).pack(side="right",padx=6)
        self.live_title=tk.StringVar(value="iClone: ยังไม่ได้อ่านสถานะหน้าต่าง")
        self.live_title_label=ttk.Label(self,textvariable=self.live_title,style="Sub.TLabel",padding=(16,0,16,7))
        self.live_title_label.pack(fill="x")
        self.story_status_strip=ttk.Frame(self,padding=(16,0,16,3))
        self.story_status_strip.pack(fill="x",before=self.live_title_label)
        ttk.Label(self.story_status_strip,text="\u0e17\u0e31\u0e49\u0e07\u0e40\u0e23\u0e37\u0e48\u0e2d\u0e07",font=("Tahoma",10,"bold")).pack(side="left",padx=(0,12))
        self.story_dot_widgets={};self.story_dot_labels={}
        for key,label in DOT_NAMES:
            item=ttk.Frame(self.story_status_strip);item.pack(side="left",padx=(0,12))
            dot=ttk.Label(item,text="\u25cf",font=("Tahoma",13),foreground=DOT_COLORS["gray"]);dot.pack(side="left",padx=(0,4))
            name=ttk.Label(item,text=label,font=("Tahoma",10,"bold"));name.pack(side="left")
            self.story_dot_widgets[key]=dot;self.story_dot_labels[key]=name
        self.dot_strip=ttk.Frame(self,padding=(16,0,16,3));self.dot_strip.pack(fill="x",before=self.live_title_label)
        self.part_status_label=ttk.Label(self.dot_strip,text="",font=("Tahoma",10,"bold"));self.part_status_label.pack(side="left",padx=(0,12))
        self.dot_widgets={}
        for key,label in DOT_NAMES:
            item=ttk.Frame(self.dot_strip);item.pack(side="left",padx=(0,18))
            dot=ttk.Label(item,text="\u25cf",font=("Tahoma",13),foreground=DOT_COLORS["gray"])
            dot.pack(side="left",padx=(0,4))
            ttk.Label(item,text=label,font=("Tahoma",9,"bold")).pack(side="left")
            self.dot_widgets[key]=dot
        self.speech_hint=tk.StringVar(value="")
        ttk.Label(self.dot_strip,textvariable=self.speech_hint,style="Sub.TLabel").pack(side="left",fill="x",expand=True)
        body=ttk.Panedwindow(self,orient="horizontal");body.pack(fill="both",expand=True,padx=12,pady=(0,8));self.body=body
        left=ttk.Frame(body,padding=4);right=ttk.Frame(body,padding=4);self.cc5_side=left
        body.add(right,weight=5)
        self.workflow_title=tk.StringVar(value="CC5")
        ttk.Label(left,textvariable=self.workflow_title,font=("Tahoma",10,"bold")).pack(anchor="w",pady=(0,5))
        self.standard_panel=ttk.Frame(left)
        cb=ttk.Frame(self.standard_panel);cb.pack(fill="x",pady=(0,4))
        ttk.Label(cb,text="เรื่อง").pack(side="left",padx=(0,4))
        self.cc5_story=tk.StringVar(value="")
        self.cc5_story_box=ttk.Combobox(cb,textvariable=self.cc5_story,values=[""]+[x[0] for x in cc5_stories(self.root)],state="readonly",width=13,postcommand=self.refresh_cc5_story_choices)
        self.cc5_story_box.pack(side="left",padx=(0,6))
        self.cc5_story_box.bind("<<ComboboxSelected>>",self.change_cc5_story)
        ttk.Label(cb,text="ตัวละคร").pack(side="left",padx=(0,6))
        self.cc5_actor_box=ttk.Combobox(cb,state="readonly",width=17)
        self.cc5_actor_box.pack(side="left",expand=True,fill="x")
        self.cc5_actor_box.bind("<<ComboboxSelected>>",lambda _:self.render_cc5_standard(force=True))
        cf=ttk.Frame(self.standard_panel);cf.pack(fill="both",expand=True)
        self.cc5_tree=ttk.Treeview(cf,columns=("title","status"),show="headings",height=12,selectmode="browse")
        self.cc5_tree.heading("title",text="ขั้นตอน CC5")
        self.cc5_tree.heading("status",text="สถานะ")
        self.cc5_tree.column("title",width=228,minwidth=130)
        self.cc5_tree.column("status",width=104,minwidth=100,stretch=False)
        cy=ttk.Scrollbar(cf,orient="vertical",command=self.cc5_tree.yview)
        self.cc5_tree.configure(yscrollcommand=cy.set)
        self.cc5_tree.pack(side="left",fill="both",expand=True)
        cy.pack(side="right",fill="y")
        self.cc5_tree.bind("<<TreeviewSelect>>",self.cc5_detail)
        self.cc5_catalog=[];self.cc5_cast={};self.cc5_rows=[];self.cc5_last=0.
        self.cc5_future=None;self.cc5_request=None;self.cc5_view=None
        self.cc5_sync_future=None;self.cc5_sync_at=0.;self.cc5_sync_story=None
        self._history_order=();self._shown_activity=None
        self.notice=tk.StringVar(value="ยังไม่ได้เลือกท่อน")
        self.notice_label=ttk.Label(left,textvariable=self.notice,wraplength=330,style="Sub.TLabel")
        self.notice_label.pack(fill="x",pady=(5,10))
        panels=ttk.Panedwindow(right,orient="vertical");panels.pack(fill="both",expand=True);self.output_split=panels
        upper=ttk.Frame(panels);lower=ttk.Frame(panels,padding=(0,6,0,0));panels.add(upper,weight=3);panels.add(lower,weight=2);self.history_pane=lower
        ttk.Label(lower,text="\u0e01\u0e34\u0e08\u0e01\u0e23\u0e23\u0e21\u0e08\u0e23\u0e34\u0e07 / History",font=("Tahoma",10,"bold")).pack(anchor="w")
        hf=ttk.Frame(lower);hf.pack(fill="both",expand=True,pady=(2,3))
        self.history=ttk.Treeview(hf,columns=("time","tool","state"),show="headings",height=8,selectmode="browse")
        for c,title,w in (("time","เวลา",65),("tool","เครื่องมือ / ขอบเขต",195),("state","สถานะ",90)):
            self.history.heading(c,text=title);self.history.column(c,width=w,minwidth=50,stretch=c=="tool")
        scroll=ttk.Scrollbar(hf,orient="vertical",command=self.history.yview);self.history.configure(yscrollcommand=scroll.set)
        self.history.pack(side="left",fill="both",expand=True);scroll.pack(side="right",fill="y")
        self.history.bind("<<TreeviewSelect>>",self.select_activity)
        self.history.bind("<Button-1>",self.manual_history)
        self.history.bind("<KeyPress>",self.manual_history)
        for t in (self.history,):
            t.tag_configure("bad",foreground="#b32636");t.tag_configure("good",foreground="#257450");t.tag_configure("active",foreground=WORKING_COLOR,font=("Tahoma",10,"bold"))
        for tag,color in (("good","#257450"),("bad","#b32636"),("review","#2169b3"),("active",WORKING_COLOR)):
            self.cc5_tree.tag_configure(tag,foreground=color)
        self.cc5_tree.tag_configure("active",font=("Tahoma",10,"bold"))
        self.loop_label=tk.StringVar(value="")
        ttk.Label(lower,textvariable=self.loop_label,wraplength=720,foreground="#a76b06").pack(fill="x")
        self.tabs=ttk.Notebook(upper);self.tabs.pack(fill="both",expand=True)
        self.plan_text=self.text_tab("แผนงาน")
        cf=ttk.Frame(self.tabs,padding=6);self.tabs.add(cf,text="Live Code");self.code_tab=cf
        self.tabs.select(self.plan_text.master.master)
        self.live_status_text=tk.StringVar(value="")
        self.live_status_banner=ttk.Label(cf,textvariable=self.live_status_text,font=("Tahoma",13,"bold"),
                                         foreground=WORKING_COLOR,wraplength=670)
        self.live_status_banner.pack(fill="x",pady=(0,5))
        self.command_label=tk.StringVar(value="เลือกกิจกรรมเพื่อดูคำสั่งจริง")
        ttk.Label(cf,textvariable=self.command_label,wraplength=650,style="Sub.TLabel").pack(fill="x")
        actions=ttk.Frame(cf);actions.pack(fill="x",pady=3)
        ttk.Button(actions,text="คัดลอกคำสั่ง",command=self.copy_code).pack(side="right")
        self.code=self.text_widget(cf,mono=True);self.mcp_text=self.text_tab("MCP");self.evidence_text=self.text_tab("หลักฐาน");self.dev_text=self.text_tab("Developer Health")
        self.agent_presence=agent_presence.PresencePanel(self.tabs)
        self.agent_presence.attach(self.plan_text,self.code,self.mcp_text,self.evidence_text,self.dev_text)
        self.mascot_on_screen=tk.BooleanVar(value=False)
        self.mascot_check=ttk.Checkbutton(header,text=agent_presence.SCREEN_MASCOT_LABEL,variable=self.mascot_on_screen,
            command=self.toggle_screen_mascot)
        self.settings_button=ttk.Button(header,text="\u2699",width=3,command=self.open_settings)
        self.settings_button.pack(side="right",anchor="n",padx=(8,0))
        # Existing browser Goal Tracker is the single Supervisor start entrypoint.
        self.unreal_preset_button=ttk.Button(header,text="Unreal Preset",command=self.open_unreal_presets)
        self.unreal_preset_button.pack(side="right",anchor="n",padx=(8,0))
        self.video_enhance_button=ttk.Button(header,text="AI Video Enhance",command=self.open_video_enhance)
        self.video_enhance_button.pack(side="right",anchor="n",padx=(6,0))
        self.mascot_check.pack(side="right",anchor="n",padx=(8,0))
        self.luna_runtime=luna_companion.Runtime(self,self.show_luna_message,
            on_motion=self.agent_presence.play_companion_motion,
            on_faces=self.agent_presence.play_faces,enabled=not self.smoke)
        self.agent_presence.set_wake_callback(self.luna_runtime.wake,self.luna_runtime.invent)
        if __package__:
            from . import workspace_cc5_workflow
        else:
            import workspace_cc5_workflow
        self.cc5_workflow=workspace_cc5_workflow.Panel(self)
        self.tools_panel=tool_catalog.Panel(self,self.tabs)
        self.shot_memory_panel=shot_memory.Panel(self,self.tabs)
        self.colab_panel=colab_l4.Panel(self,self.tabs)
        self._initial_colab_balance=False
        pv=ttk.Frame(self.tabs,padding=6);self.preview_tab=pv;self.tabs.add(pv,text="Preview")
        self.cc5_preview_revision=None
        self.cc5_preview_pending=False
        self.preview_choice=tk.StringVar();self.preview_box=ttk.Combobox(pv,textvariable=self.preview_choice,state="readonly")
        self.preview_box.pack(fill="x");self.preview_box.bind("<<ComboboxSelected>>",self.select_preview)
        self.preview_label=ttk.Label(pv,text="เลือกภาพหลักฐานที่มีอยู่ ไม่จับภาพเพิ่ม",wraplength=650)
        self.preview_label.pack(fill="x",pady=5)
        self.preview_source=None;self.preview_resize_timer=None
        self.preview_canvas=tk.Canvas(pv,background="#ffffff",highlightthickness=0,borderwidth=0,width=1,height=1)
        self.preview_canvas.pack(fill="both",expand=True)
        self.preview_canvas.bind("<Configure>",self.schedule_preview_redraw)
        self.tabs.bind("<<NotebookTabChanged>>",self.update_preview_layout,add="+")
        # Keep the work area compact; no redundant footer.
        self.render_iclone_standard({})
        self.after(50,self.refresh);self.after(150,self.poll)
    def open_video_enhance(self):
        import subprocess
        from pathlib import Path
        from tkinter import messagebox
        folder=tool_catalog.hub_assets(self.root,"AI Video Enhance")
        exe=Path(sys.executable).with_name("pythonw.exe")
        if not exe.is_file():exe=Path(sys.executable)
        try:
            ui=folder/"video_ui.py"
            if not ui.is_file():raise FileNotFoundError(str(ui))
            subprocess.Popen([str(exe),"-B","-X","utf8",str(ui)],cwd=str(folder))
        except OSError as error:
            messagebox.showerror("AI Video Enhance",str(error),parent=self)

    def open_unreal_presets(self):
        if __package__:
            from . import workspace_unreal_presets as gallery
        else:
            import workspace_unreal_presets as gallery
        return gallery.show(self,tool_catalog.hub_assets(self.root,"Unreal Preset"))

    def open_settings(self):
        dlg=getattr(self,"settings_dialog",None)
        if dlg is not None and dlg.winfo_exists():dlg.lift();dlg.focus_set();return
        self.settings_dialog=workspace_openrouter.SettingsDialog(self)
    def update_header_notice(self,*_):
        visible=bool(self.notice_header.winfo_manager())
        if self.catalog_prompt_notice.get() and not visible:
            self.notice_header.pack(anchor="w",fill="x")
        elif not self.catalog_prompt_notice.get() and visible:
            self.notice_header.pack_forget()
    def update_colab_render_header(self,text):
        self.colab_render_header_text.set(text)
        visible=bool(self.colab_render_header.winfo_manager())
        if text and not visible:
            self.colab_render_header.pack(anchor="w",pady=(3,0))
        elif not text and visible:
            self.colab_render_header.pack_forget()

    def update_colab_balance(self,result):
        value=result.get("compute_units")
        if type(value) not in (float,int) or not 0<=value<float("inf"):
            self.colab_credit_stamp.set("อัปเดตไม่สำเร็จ • แสดงยอดเดิม" if getattr(self,"_credit_seen",False) else "อ่านยอดไม่ได้")
            return
        stamp=result.get("checked_at")
        stamp=stamp if type(stamp) in (float,int) and 0<stamp<float("inf") else time.time()
        if stamp<getattr(self,"_credit_checked_at",0):return
        self._credit_checked_at=stamp
        self._credit_seen=True
        rate=result.get("usage_rate_hourly")
        suffix=f" • {rate:,.2f} CU/ชม." if type(rate) in (float,int) and 0<=rate<float("inf") else ""
        self.colab_credit_text.set(f"เครดิต Colab: {value:,.2f} CU{suffix}")
        self.colab_credit_stamp.set("ตรวจล่าสุด "+fmt_time(stamp))

    def text_widget(self,parent,mono=False,dark=False):
        f=ttk.Frame(parent);f.pack(fill="both",expand=True)
        t=tk.Text(f,wrap="word",font=("Consolas",10) if mono else ("Tahoma",10),bg="#172637" if dark else "#ffffff",fg="#dbeafe" if dark else "#1a2c3e",relief="flat",padx=10,pady=8,height=7,state="disabled")
        y=ttk.Scrollbar(f,orient="vertical",command=t.yview);t.configure(yscrollcommand=y.set)
        t.pack(side="left",fill="both",expand=True);y.pack(side="right",fill="y")
        t.tag_configure("key",foreground="#76b7f0" if dark else "#206ab1")
        return t
    def text_tab(self,title):
        f=ttk.Frame(self.tabs,padding=6);self.tabs.add(f,text=title);return self.text_widget(f)
    def put(self,t,value,highlight=False,limit=48000):
        value=(value if limit is None else value[:limit]) if isinstance(value,str) else ""
        if getattr(t,"_workspace_content",None)==value:return
        t._workspace_content=value;y=t.yview()[0]
        t.configure(state="normal");t.delete("1.0","end");t.insert("1.0",value)
        if "byte_gutter" in t.tag_names():t.tag_add("byte_gutter","1.0","end")
        if highlight:
            for i,m in enumerate(re.finditer(r'\b(?:def|import|from|return|class|if|True|False|None|print|false|true|null)\b|"[^"\n]{1,80}"(?=\s*:)',value)):
                if i>=700:break
                t.tag_add("key",f"1.0+{m.start()}c",f"1.0+{m.end()}c")
        t.configure(state="disabled")
        t.yview_moveto(y)
    def target(self):
        try:n=int(self.part.get())
        except ValueError:return None
        return (self.story.get(),n) if self.story.get() in stories(self.root) and n>0 else None
    def overview_selection(self):
        return self.story.get() if self.standard_mode.get()=="iClone" else ""
    def refresh_story_choices(self):
        self.story_box.configure(values=[""]+stories(self.root))

    def refresh_cc5_story_choices(self):
        self.cc5_story_box.configure(values=[""]+[x[0] for x in cc5_stories(self.root)])

    def refresh_part_choices(self):
        self.part_box.configure(values=parts(self.root,self.story.get()))


    def change_story(self,e=None):
        self.part_box.configure(values=parts(self.root,self.story.get()));self.part.set("");self.target_changed()
    def target_changed(self):
        self.prompt_request=None
        self.agent_presence.update_snapshot({})
        self.data={};self.selected=None;self.rows={};self._shown_activity=None;self._history_order=();self.preview_choice.set("")
        self.preview_items={};self.clear_preview_frame()
        for t in (self.history,):
            for i in t.get_children():t.delete(i)
        self.put(self.code,"ยังไม่ได้เลือกงาน / กด Prompt เพื่อเริ่มงาน")
        self.put(self.plan_text,"");self.put(self.evidence_text,"")
        self.preview_box.configure(values=[]);self.live_status_text.set("");self.loop_label.set("")
        self.command_label.set("ยังไม่มีคำสั่งของขอบเขตนี้")
        if self.standard_mode.get()=="iClone":
            self.render_story_overview({})
            self.render_iclone_standard({})
        self.refresh()
    def change_standard(self,e=None):
        self.agent_presence.update_snapshot({})
        self.prompt_request=None
        self._shown_activity=None
        if self.standard_mode.get()=="CC5":
            self.selected=None;self.history.selection_remove(*self.history.selection())
            self.iclone_filters.pack_forget()
            self.story_status_strip.pack_forget()
            self.dot_strip.pack_forget()
            self.final_check_button.pack_forget()
            if str(self.cc5_side) not in self.body.panes():self.body.insert(0,self.cc5_side,weight=3)
            self.standard_panel.pack(fill="both",expand=True,before=self.notice_label)
            self.cc5_preview_revision=None
            self.preview_items={};self.preview_choice.set("");self.preview_box.configure(values=[])
            self.clear_preview_frame()
            self.preview_label.configure(text="เลือกหลักฐานของตัวละครจากกิจกรรมจริง")
            self.put(self.evidence_text,"")
            self.put(self.plan_text,"มาตรฐาน CC5 • เลือกตัวละครและขั้นตอนของเรื่องปัจจุบัน")
            self.render_cc5_standard(force=True)
            self.render_activity()
        else:
            self.iclone_filters.pack(side="left",fill="x",expand=True)
            self.standard_panel.pack_forget()
            if str(self.cc5_side) in self.body.panes():self.body.forget(self.cc5_side)
            self.final_check_button.pack(side="left",padx=(0,6),before=self.clear_story_button)
            overview=self.data.get("story_overview",{})
            self.render_story_overview(overview if overview.get("story")==self.overview_selection() else {})
            self.render_iclone_standard(self.data.get("worksheet",{}) if self.data.get("target")==self.target() else {})

    def cc5_detail(self,e=None):
        if self.standard_mode.get() != "CC5":
            return
        if e is not None:
            self.selected = None
            self.history.selection_remove(*self.history.selection())
            self.tabs.select(self.code_tab)
            self.render_activity()
        self.show_cc5_previews()
        if self.selected:
            return
        self.show_cc5_route()

    def show_cc5_previews(self):
        ai=self.cc5_actor_box.current()
        actor=list(self.cc5_cast)[ai] if 0<=ai<len(self.cc5_cast) else ""
        story=self.cc5_catalog[0][0] if self.cc5_catalog else ""
        step=next(iter(self.cc5_tree.selection()),"")
        if step in ("shorts_gpt","shorts_metric","shorts_check"):step="patterns"
        view=self.cc5_cached_view()
        if view is None:
            self.render_cc5_standard(force=True)
            self.preview_items={};self.preview_choice.set("");self.preview_box.configure(values=[])
            self.clear_preview_frame()
            self.preview_label.configure(text="กำลังอ่านภาพหลักฐานของขั้นที่เลือก…")
            self.cc5_preview_pending=False
            return
        rows=view["previews"]
        token=(story,actor,step,tuple((x["path"],x["mtime_ns"]) for x in rows))
        if token!=self.cc5_preview_revision:
            self.cc5_preview_revision=token
            self.preview_items={x["name"]:x for x in rows}
            self.preview_box.configure(values=list(self.preview_items))
            self.tabs.tab(self.preview_tab,text="Preview"+(f" ({len(rows)})" if rows else ""))
            self.preview_choice.set(rows[0]["name"] if rows else "")
            self.clear_preview_frame()
            self.preview_label.configure(text="กำลังเปิดภาพของขั้นที่เลือก…" if rows else "ยังไม่มีรูปของตัวละครนี้")
            self.cc5_preview_pending=bool(rows)
        if self.cc5_preview_pending and self.preview_future is None:
            self.cc5_preview_pending=False
            self.select_preview()

    def show_cc5_route(self):
        self._shown_activity=None
        sel=self.cc5_tree.selection()
        row=next((v for v in self.cc5_rows if sel and v[0]==sel[0]),None)
        if row:
            self.notice.set(row[1]+(" · "+row[3] if row[3] else " · "+CC5_STATUS[row[2]]))
        self.live_status_text.set("")
        self.command_label.set((row[1] if row else "มาตรฐาน CC5")+" | เครื่องมือที่เลือกสำหรับขั้นนี้")
        if row and (row[0] in ("patterns","fit") or row[0] in tool_catalog.GARMENT_STAGES or any(row[0]==x[0] for x in CC5_SHORTS_FLOW)):
            self.command_label.set(row[1]+" | "+CC5_STATUS[row[2]])
            if row[0] in tool_catalog.GARMENT_STAGES:
                self.put(self.code,"แผนจากขั้นรายละเอียดชุด/UV จริง · ยังไม่ได้รัน\n"+row[3]+"\n\nTools: ค้น รายละเอียดชุด / UV เสื้อผ้า หรือ python scripts/workspace_tool_catalog.py search UV\nอ่าน Ai-cc5 garment next --json ก่อนใช้")
            else:self.put(self.code,row[3])
            return
        if not row or row[0]!="face_uv":
            self.put(self.code,"ยังไม่มีเครื่องมือที่ผูกกับขั้นที่เลือก • ไม่ใช้ประวัติงานอื่นแทน")
            return
        actor_i=self.cc5_actor_box.current()
        actors=list(self.cc5_cast)
        if not (self.cc5_catalog and 0<=actor_i<len(actors)):
            self.put(self.code,"เลือกเรื่องและตัวละครก่อน")
            return
        key,label=self.cc5_catalog[0]
        actor=actors[actor_i]
        view=self.cc5_cached_view()
        plan=view.get("route") if view else None
        if not plan:
            self.put(self.code,"กำลังอ่านข้อมูล UV ของตัวละครที่เลือก…");return
        lines=[f"เรื่อง: {label}  |  ตัวละคร: {self.cc5_cast[actor]}",
               "เลือก: MyComp Bot → Image (MCP: gen_image) → UV ใบหน้า 4K",
               "gen_image รุ่นนี้รองรับ status/generate แต่ไม่รับไฟล์ต้นฉบับเพื่อแก้ UV",
               "เส้นทางแก้ UV ที่รองรับจริง: Dino → Python เดิมของ CC5 Studio → GPT Web ผ่าน Tidmunz",
               "สถานะ: "+str(plan.get("reason") or ("ไฟล์ UV ของตัวละครนี้พร้อมเรียก" if plan["status"]=="ready_to_invoke" else plan["status"])),
               "ยังไม่ได้ส่งงานจากการเลือกแถว", ""]
        if plan.get("arguments"):
            lines.extend(["คำสั่งที่เลือกไว้ (ยังไม่รัน):",
                          json.dumps([plan["executable"],*plan["arguments"]],ensure_ascii=False,indent=2),""])
        lines.extend(f"{i}. {x['action']}" for i,x in enumerate(plan.get("workflow") or [],1))
        self.put(self.code,"\n".join(lines),highlight=True)

    def remove_selected_story(self):
        from tkinter import messagebox
        mode=self.standard_mode.get()
        story=self.cc5_story.get() if mode=="CC5" else self.story.get()
        if not story:
            self.catalog_prompt_notice.set("เลือกเรื่องที่จะลบออกจากรายการก่อน")
            return
        if not messagebox.askyesno("ลบเรื่องเก่า",f"นำ {story} ออกจากรายการ {mode} และย้ายทะเบียนไปสำรอง?\nไม่ลบฉาก ตัวละคร เสียง วิดีโอ หรือไฟล์งานจริง",parent=self):return
        try:receipt=archive_registered_story(self.root,self.monitor.dino,mode,story)
        except Exception as e:
            self.catalog_prompt_notice.set("ลบเรื่องไม่ได้: "+safe(str(e),160));return
        self.clear_story_scope()
        self.refresh_story_choices();self.refresh_cc5_story_choices()
        self.catalog_prompt_notice.set(f"นำ {story} ออกจากรายการแล้ว · สำรอง {len(receipt['files'])} ไฟล์")

    def clear_story_scope(self):
        # Reset selections and displayed evidence only; never erase work, logs, or registrations.
        self.story.set("");self.part.set("");self.part_box.configure(values=[])
        self.cc5_story.set("")
        self.cc5_catalog=[];self.cc5_cast={};self.cc5_rows=[];self.cc5_view=None
        self.cc5_actor_box.configure(values=[]);self.cc5_actor_box.set("")
        for child in self.cc5_tree.get_children():self.cc5_tree.delete(child)
        self.cc5_preview_revision=None
        self.target_changed()
        self.catalog_prompt_notice.set("ล้างเรื่องเก่าแล้ว · ไม่ลบไฟล์ · กด Prompt เพื่อเริ่มเรื่องใหม่")
        if self.standard_mode.get()=="CC5":
            self.workflow_title.set("มาตรฐาน CC5 · ยังไม่ได้เลือกเรื่อง")
            self.live_title.set("ยังไม่ได้เลือกตัวละคร")
        else:
            self.render_iclone_standard({})



    def change_cc5_story(self,e=None):
        self.prompt_request=None
        # Clear the previous selection and visual evidence, not the underlying files.
        self.cc5_catalog=[];self.cc5_cast={};self.cc5_rows=[];self.cc5_view=None
        self.cc5_actor_box.configure(values=[]);self.cc5_actor_box.set("")
        for child in self.cc5_tree.get_children():self.cc5_tree.delete(child)
        self.cc5_preview_revision=None;self.preview_items={};self.preview_choice.set("");self.preview_box.configure(values=[])
        self.clear_preview_frame();self.selected=None;self._shown_activity=None
        self.put(self.code,"เลือกตัวละครของเรื่องที่เลือก")
        self.put(self.evidence_text,"");self.put(self.plan_text,"")
        self.live_title.set("ยังไม่ได้เลือกตัวละคร")
        self.render_activity();self.render_cc5_standard(force=True)

    def cc5_scope(self):
        i=self.cc5_actor_box.current()
        actor=list(self.cc5_cast)[i] if 0<=i<len(self.cc5_cast) else ""
        return (self.cc5_story.get(),actor,next(iter(self.cc5_tree.selection()),""))

    def render_cc5_standard(self,force=False):
        if self.closed or self.standard_mode.get()!="CC5":return
        wanted=self.cc5_scope()
        if self.cc5_future is not None:return
        if not force and self.cc5_request==wanted and time.monotonic()-self.cc5_last<5:return
        self.cc5_request=wanted;self.cc5_last=time.monotonic()
        self.cc5_future=self.pool.submit(read_cc5_view,self.root,wanted)

    def apply_cc5_view(self,view):
        self.cc5_view=view
        catalog=view["catalog"];cast=view["cast"];rows=view["rows"]
        if catalog!=self.cc5_catalog:
            self.selected=None;self._shown_activity=None
        self.cc5_catalog=catalog
        if not catalog:
            self.workflow_title.set("มาตรฐาน CC5 · ไม่ได้ตั้งเรื่องปัจจุบัน")
            self.live_title.set("ไม่โหลดเรื่องเก่ามาแทน")
            self.cc5_cast={};self.cc5_rows=[];self.cc5_actor_box.configure(values=[]);self.cc5_actor_box.set("")
            for child in self.cc5_tree.get_children():self.cc5_tree.delete(child)
            self.notice.set("ไม่พบไฟล์เรื่องปัจจุบัน")
            return
        story,title=catalog[0];self.workflow_title.set(f"{title} · มาตรฐาน CC5")
        if cast!=self.cc5_cast:
            self.cc5_cast=cast
            self.cc5_actor_box.configure(values=[f"{title} [{key}]" for key,title in cast.items()])
        actor=view["actor"]
        if actor in cast:
            idx=list(cast).index(actor)
            if self.cc5_actor_box.current()!=idx:self.cc5_actor_box.current(idx)
        else:self.cc5_actor_box.set("")
        self.cc5_live_badge(rows=rows)
        if rows!=self.cc5_rows:
            self.cc5_rows=rows
            keep=set()
            tags={"done":"good","pass":"good","review":"review","active":"active","fix":"bad"}
            for key,title,status,_ in rows:
                keep.add(key);values=(title,CC5_STATUS[status]);tag=(tags.get(status,""),)
                if self.cc5_tree.exists(key):
                    item=self.cc5_tree.item(key)
                    if tuple(item["values"])!=values or tuple(item["tags"])!=tag:self.cc5_tree.item(key,values=values,tags=tag)
                else:self.cc5_tree.insert("","end",iid=key,values=values,tags=tag)
            for key in self.cc5_tree.get_children():
                if key not in keep:self.cc5_tree.delete(key)
        self.cc5_request=self.cc5_scope()
        self.notice.set("เลือกขั้นเพื่อดูเครื่องมือและคำสั่ง • ไม่ส่งงานจากหน้านี้")
        self.cc5_detail()
        self.render_activity()
        # Existing evidence publication remains, but never run it on the UI thread
        # or scan every actor twice on every checklist refresh.
        if actor and cast and self.cc5_sync_future is None and (story!=self.cc5_sync_story or time.monotonic()-self.cc5_sync_at>=45):
            self.cc5_sync_story=story;self.cc5_sync_at=time.monotonic()
            self.cc5_sync_future=self.pool.submit(cc5_sync_desktop_images,self.root,story,dict(cast))

    def cc5_cached_view(self):
        v=self.cc5_view
        story,actor,step=self.cc5_scope()
        return v if v and v["catalog"] and (v["catalog"][0][0],v["actor"],v["step"])==(story,actor,step) else None

    def manual_refresh(self):
        self.cc5_last=0.
        self.refresh()
    def cc5_live_badge(self,rows=None):
        if self.standard_mode.get()!="CC5" or not self.cc5_catalog:return
        i=self.cc5_actor_box.current()
        if not (0<=i<len(self.cc5_cast)):return
        story,title=self.cc5_catalog[0];actor=list(self.cc5_cast)[i]
        view=agent_presence.presence(agent_presence.visible_activity_data(self.data or {}),cc5=(story,actor))
        active=bool(view["scope_match"] and agent_presence.confirmed_working(view))
        actor_title=self.cc5_cast[actor]
        if view["scope_match"] and view["state"] not in ("quiet","stale"):
            caption,action,_,_=agent_presence.mascot_status_card(view)
            value=actor_title+" | "+caption+(" · "+action if action else "")
        elif view["state"]=="stale":
            value=actor_title+" | ข้อมูลกิจกรรมไม่อัปเดต"
        else:
            # Checklist 'active' is progress evidence, not proof of a live worker.
            cached=self.cc5_view or {}
            rr=rows if rows is not None else self.cc5_rows if cached.get("actor")==actor and cached.get("catalog") and cached["catalog"][0][0]==story else []
            progress=next((x[1] for x in rr if x[0]=="fit" and "%" in x[1]),"")
            value=actor_title+" | "+(progress+" · " if progress else "")+"ยังไม่พบงานกำลังรัน"
        state=(value,active)
        if state!=getattr(self,"_cc5_badge_state",None):
            self._cc5_badge_state=state;self.live_title.set(value)
            self.live_title_label.configure(foreground=WORKING_COLOR if active else "#62758a",
                font=("Tahoma",11,"bold") if active else ("Tahoma",9))

    def refresh(self):
        if self.standard_mode.get()=="CC5":
            self.render_cc5_standard()
        if self.closed or self.future is not None:return
        self.last_submit=time.monotonic()
        self.future=self.pool.submit(self.monitor.snapshot,self.target(),self.rows.get(self.selected,{}).get("job_id"),story=self.overview_selection())
    def poll(self):
        if self.closed:return
        self.colab_panel.poll()
        self.luna_runtime.poll()
        self.finish_catalog_prompt()
        self.finish_resume()
        self.finish_storyboard_sketch()
        if self.cc5_sync_future is not None and self.cc5_sync_future.done():
            try:self.cc5_sync_future.result()
            except Exception as e:self.health.set("อ่าน/ซิงก์หลักฐานไม่ได้: "+safe(str(e),120))
            self.cc5_sync_future=None
        if self.cc5_future is not None and self.cc5_future.done():
            future=self.cc5_future;self.cc5_future=None
            try:view=future.result()
            except Exception as e:self.notice.set("อ่านมาตรฐาน CC5 ไม่สำเร็จ: "+safe(str(e),160))
            else:
                if self.standard_mode.get()=="CC5" and self.cc5_request==self.cc5_scope():self.apply_cc5_view(view)
            if self.standard_mode.get()=="CC5" and self.cc5_request!=self.cc5_scope():self.render_cc5_standard(force=True)
        if self.future is not None and self.future.done():
            try:d=self.future.result()
            except Exception as e:self.health.set("อ่านข้อมูลไม่สำเร็จ: "+safe(str(e),160))
            else:
                if d["target"]==self.target() and d.get("selected_story","")==self.overview_selection():
                    self.data=d;self.render();self.cc5_live_badge()
                    if not self._initial_colab_balance:
                        self._initial_colab_balance=True
                        for row in reversed(d.get("activity",[])):
                            summary=row.get("summary") or {}
                            if row.get("source")=="colab_cli" and isinstance(summary,dict) and type(summary.get("compute_units")) in (float,int):
                                self.update_colab_balance({**summary,"checked_at":row.get("at")});break
                    if self.smoke:
                        self.update_idletasks()
                        print(json.dumps({"gui":"Studio Hub","target":d["target"],"steps":len(d["worksheet"].get("steps",[])),"activity":len(d["activity"]),"previews":len(d["previews"]),"new_engine_events":d["new_engine_events"],"errors":d["errors"],"window_title":d["window"].get("title"),"actual_widgets":len(self.winfo_children())},ensure_ascii=False),flush=True)
                        self.close();return
            self.future=None
        if self.preview_future is not None and self.preview_future.done():
            future=self.preview_future;self.preview_future=None
            try:key,thumb,label=future.result()
            except Exception as e:self.preview_label.configure(text="เปิดภาพไม่ได้: "+safe(str(e),150))
            else:
                if key==self.preview_choice.get():
                    if self.standard_mode.get()=="CC5" and self.cc5_preview_pending:
                        self.show_cc5_previews()
                        return self.after(180,self.poll)
                    self.preview_source=thumb
                    self.schedule_preview_redraw()
                    self.preview_label.configure(text=label)
        if self.smoke and time.monotonic()-self.started>20:
            print("GUI_SMOKE_TIMEOUT",flush=True);self.close();return
        if self.future is None and time.monotonic()-self.last_submit>1.2:self.refresh()
        self.after(180,self.poll)
    def render_story_overview(self,summary):
        story=self.overview_selection()
        if not story:
            self.story_status_strip.pack_forget();return
        if not self.story_status_strip.winfo_manager():
            self.story_status_strip.pack(fill="x",before=self.dot_strip if self.dot_strip.winfo_manager() else self.live_title_label)
        if summary.get("story")!=story:summary={}
        n=summary.get("total",0);counts=summary.get("counts",{});colors=summary.get("colors",{})
        for key,label in DOT_NAMES:
            self.story_dot_widgets[key].configure(foreground=DOT_COLORS.get(colors.get(key),DOT_COLORS["gray"]))
            if key!="lip":
                text=label+(" "+str(counts.get(key,0))+"/"+str(n) if n else " -")
            else:
                ids=summary.get("lip_parts",[])
                if ids:
                    text="Lip Sync: "+",".join(map(str,ids[:6]))+("+"+str(len(ids)-6) if len(ids)>6 else "")+" ("+str(summary.get("lip_windows",0))+" \u0e0a\u0e48\u0e27\u0e07)"
                elif n and not summary.get("lip_unknown"):text="Lip Sync: \u0e44\u0e21\u0e48\u0e08\u0e33\u0e40\u0e1b\u0e47\u0e19"
                else:text="Lip Sync: \u0e22\u0e31\u0e07\u0e44\u0e21\u0e48\u0e17\u0e23\u0e32\u0e1a"
            self.story_dot_labels[key].configure(text=text)
    def render_iclone_standard(self,w):
        target=self.target()
        if not target or self.standard_mode.get()!="iClone":
            self.dot_strip.pack_forget();return
        if not self.dot_strip.winfo_manager():self.dot_strip.pack(fill="x",before=self.live_title_label)
        self.part_status_label.configure(text="\u0e17\u0e48\u0e2d\u0e19 "+str(target[1]))
        dots=w.get("dots") or {}
        for key,widget in self.dot_widgets.items():widget.configure(foreground=DOT_COLORS.get(dots.get(key),"#a5adb8"))
        speech=w.get("speech_requirements") or {}
        state=speech.get("status","unknown")
        text=speech_plan_text({"status":state}).splitlines()[0]
        if state=="required":
            text+=" \u00b7 "+str(len(speech.get("windows",[])))+" \u0e0a\u0e48\u0e27\u0e07"
            if dots.get("lip")=="green":text="Lip Sync: \u0e1c\u0e48\u0e32\u0e19\u0e15\u0e32\u0e21\u0e2b\u0e25\u0e31\u0e01\u0e10\u0e32\u0e19"
        self.speech_hint.set(text if w else "")
    def create_storyboard_sketch(self):
        if self.sketch_future is not None:return
        target=self.target()
        if self.standard_mode.get()!="iClone" or not target:
            self.catalog_prompt_notice.set("\u0e40\u0e25\u0e37\u0e2d\u0e01\u0e40\u0e23\u0e37\u0e48\u0e2d\u0e07\u0e41\u0e25\u0e30\u0e17\u0e48\u0e2d\u0e19\u0e01\u0e48\u0e2d\u0e19");return
        self.sketch_target=target
        self.sketch_button.configure(state="disabled",text="Storyboard...")
        self.catalog_prompt_notice.set("")
        self.sketch_future=self.pool.submit(tool_catalog.generate_storyboard_sketch,self.root,*target)

    def finish_storyboard_sketch(self):
        if self.sketch_future is None or not self.sketch_future.done():return
        future,target=self.sketch_future,self.sketch_target
        self.sketch_future=None;self.sketch_target=None
        self.sketch_button.configure(state="normal",text="Storyboard")
        if self.standard_mode.get()!="iClone" or self.target()!=target:return
        try:
            r=future.result()
            if (r.get("ok") is not True or r.get("status") not in ("generated","reused")
                or (r.get("story"),r.get("part"))!=target or r.get("reference_only") is not True
                or not re.fullmatch(r"[a-f0-9]{20}",str(r.get("revision","")))):
                raise ValueError("Storyboard result identity mismatch")
            base=self.root.resolve()/"workspace_outputs/storyboard_sketches"
            folder=(base/target[0]/f"part-{target[1]}"/r["revision"]).resolve()
            p=Path(r.get("overview") or r["html"]).resolve()
            acceptable={"overview_01.jpg","overview.html","index.html"}
            if base.resolve() not in folder.parents or p.parent!=folder or p.name not in acceptable or not p.is_file():
                raise ValueError("Storyboard output unavailable or outside expected scope")
            self.catalog_prompt_notice.set("")
            if os.name=="nt":os.startfile(str(p))
            else:
                import webbrowser
                webbrowser.open(p.as_uri())
        except (OSError,ValueError,RuntimeError,TypeError,KeyError) as e:
            self.catalog_prompt_notice.set("Storyboard: "+safe(str(e),180))

    def copy_final_review(self):
        target=self.target()
        if self.standard_mode.get()!="iClone" or not target:
            self.catalog_prompt_notice.set("\u0e40\u0e25\u0e37\u0e2d\u0e01\u0e40\u0e23\u0e37\u0e48\u0e2d\u0e07\u0e41\u0e25\u0e30\u0e17\u0e48\u0e2d\u0e19\u0e01\u0e48\u0e2d\u0e19");return
        speech=(self.data.get("worksheet") or {}).get("speech_requirements",{}) if self.data.get("target")==target else {}
        self.clipboard_clear();self.clipboard_append(final_review_prompt(*target,speech))
        self.catalog_prompt_notice.set("\u0e04\u0e31\u0e14\u0e25\u0e2d\u0e01 Prompt \u0e15\u0e23\u0e27\u0e08\u0e23\u0e2d\u0e1a\u0e2a\u0e38\u0e14\u0e17\u0e49\u0e32\u0e22\u0e41\u0e25\u0e49\u0e27 \u00b7 \u0e22\u0e31\u0e07\u0e44\u0e21\u0e48\u0e2a\u0e31\u0e48\u0e07\u0e23\u0e31\u0e19")
    def render(self):
        d=self.data
        if hasattr(self,"agent_presence"):
            mode=self.standard_mode.get()
            self.agent_presence.update_snapshot(d,target=d.get("target") if mode=="iClone" else None,
                cc5=self.cc5_scope()[:2] if mode=="CC5" else None)
        dg=d.get("diagnostic") or {};mcp=["Dino: "+("รายการจาก diagnostics ณ "+fmt_time(dg.get("at")) if dg else "ยังไม่พบ diagnostics event ของ Engine รุ่น Workspace")]
        for n in dg.get("tools",[]):mcp.append("  "+n+" — discovered; readiness not inferred")
        mcp+=["","Story Tools: ทะเบียนซอร์สปัจจุบัน ไม่ยืนยัน client โหลดรุ่นนี้"]
        for t in d.get("registry",[]):mcp.append(str(t.get("signature",t.get("name","")))+"\n"+str(t.get("description",""))[:240]+"\n")
        self.put(self.mcp_text,"\n".join(mcp))
        if hasattr(self,"tools_panel"):self.tools_panel.update_live(dg,d.get("registry",[]))
        if self.standard_mode.get()=="CC5":
            self.render_activity()
            cc5=self.cc5_scope()[:2]
            usage=tool_catalog.usage_report(d.get("activity",[]),cc5=cc5 if all(cc5) else None,errors=d.get("errors",[]))
            self.put(self.dev_text,tool_catalog.usage_text(usage))
            return
        self.render_story_overview(d.get("story_overview",{}))
        self.render_iclone_standard(d["worksheet"])
        win=d.get("window") or {}
        self.live_title.set(("iClone window: "+(safe(win.get("title",""),180) or "ไม่พบ/ยังไม่ทราบ")+"  |  ชื่อหน้าต่างเท่านั้น ไม่ยืนยัน path/QA")
            if d.get("target") else "ยังไม่ได้เลือกเรื่อง/ท่อน · มาตรฐานกลางพร้อมใช้")
        self.health.set("อ่านล่าสุด "+fmt_time(d["at"])+"  •  "+("พบเหตุการณ์ Dino Workspace ในประวัติ" if d["new_engine_events"] else "Dino รุ่นเดิม: เห็น Job ที่บันทึกไว้; live output ยังไม่เปิด")+("  •  "+d["errors"][0] if d["errors"] else ""))
        self.render_activity()
        self.put(self.dev_text,health_text(d["developer_health"]))
        plan=d.get("plan")
        if plan:
            lines=["แผนที่ AI ส่งเข้ามาจริง (ไม่ใช่ความคิดภายใน)","Run ID: "+str(plan["scope"].get("run_id","")),""]
            for t in plan.get("tasks",[]):
                linked=[a for a in d["activity"] if a.get("scope",{}).get("run_id")==plan["scope"].get("run_id") and a.get("scope",{}).get("task_id")==t.get("id")]
                state=STATUS.get(linked[0]["status"],linked[0]["status"]) if linked else "ยังไม่มีคำสั่งที่ผูก Task ID"
                lines.extend([t.get("id","")+"  "+t.get("label","")+"  ["+state+"]","เครื่องมือ: "+t.get("tool",""),"ตรวจผ่านเมื่อ: "+t.get("pass_when",""),"เหตุผล: "+(t.get("reason") or "ไม่ได้ระบุ"),""])
        else:
            lines=["AI ยังไม่ได้ส่งแผนงาน (workspace_plan) สำหรับท่อนนี้",
                   "กิจกรรมจริงด้านล่างเป็นสิ่งที่รันแล้ว/กำลังรัน ไม่ใช่แผนที่ AI คิดไว้",""]
            for row in d.get("activity",[]):
                if matches(row,d["target"]) and row.get("source")=="story_mcp":
                    lines.append(fmt_time(row.get("at"))+"  "+str(row.get("tool",""))+"  "+STATUS.get(row.get("status",""),row.get("status","")))
            lines.extend(["","สตอรี่บอร์ดเดิมที่มีจริง",""])
        for shot in d.get("shots",[]):lines.append(str(shot.get("id",""))+"  "+str(shot.get("frames",""))+"  "+str(shot.get("size",shot.get("subject",""))))
        overview_text=story_overview_text(d.get("story_overview",{}))
        self.put(self.plan_text,(overview_text+"\n\n" if overview_text else "")+"\u0e08\u0e38\u0e14\u0e40\u0e02\u0e35\u0e22\u0e27: \u0e1a\u0e17/\u0e41\u0e1c\u0e19/\u0e40\u0e2a\u0e35\u0e22\u0e07 = \u0e02\u0e49\u0e2d\u0e21\u0e39\u0e25\u0e15\u0e23\u0e27\u0e08\u0e44\u0e14\u0e49; Lip Sync = \u0e2b\u0e25\u0e31\u0e01\u0e10\u0e32\u0e19\u0e44\u0e1f\u0e25\u0e4c\u0e40\u0e0b\u0e1f (\u0e44\u0e21\u0e48\u0e43\u0e0a\u0e48 live QA)\n\n"+part_progress_text(d)+"\n\n"+"\n".join(lines))
        self.preview_items={x["name"]:x for x in d["previews"]};self.preview_box.configure(values=list(self.preview_items))
        if not self.preview_items:self.preview_label.configure(text="ไม่มีภาพหลักฐานของท่อนที่เลือก")
        elif not self.preview_choice.get():self.preview_label.configure(text=f"พบภาพ {len(self.preview_items)} รายการ เลือกเพื่อดูและตรวจ hash")
        if self.selected:self.show_activity()
        elif d.get("record"):self.put(self.evidence_text,json.dumps(safe_object(d["record"]),ensure_ascii=False,indent=2))
    def render_activity(self):
        if not self.data:return
        target=self.target();all_jobs=self.all_jobs.get()
        if self.standard_mode.get()=="CC5":
            ai=self.cc5_actor_box.current()
            step=self.cc5_tree.selection()
            if self.cc5_catalog and 0<=ai<len(self.cc5_cast) and step:
                story=self.cc5_catalog[0][0]; actor=list(self.cc5_cast)[ai]; step=step[0]
                def exact(x):
                    w=x.get("scope",{})
                    linked=cc5_shorts_history_step(x) if (story,actor)==("luk_thewada","buntham") else None
                    if linked:
                        linked=(linked if linked in ("outfit_material","outfit_apply") else
                                "patterns" if any(linked==k[0] for k in CC5_SHORTS_FLOW[:5]) else "fit")
                    return (w.get("workflow"),w.get("story"),w.get("actor"),linked or w.get("step"))==("cc5",story,actor,step)
                rs=[x for x in self.data.get("activity",[]) if exact(x)]
                view=self.cc5_cached_view()
                if view:rs.extend(view["observed"])
                rs.sort(key=lambda x:number(x.get("finished_at")) or number(x.get("at")),reverse=True)
            else:
                rs=[]
        else:
            rs=history_activity(self.data.get("activity",[]),target,all_jobs)
        old_order=getattr(self,"_history_order",())
        order=tuple(x["id"] for x in rs)
        self.rows={x["id"]:x for x in rs}
        for idx,x in enumerate(rs):
            w=x.get("scope",{})
            location=(w.get("actor","")+" / "+w.get("step","")) if w.get("workflow")=="cc5" else (
                (w.get("story","")+" / "+str(w["part"])).strip(" /")+(" / "+w["shot"] if w.get("shot") else "") if w.get("part") else "ไม่ระบุท่อน")
            label=tool_catalog.activity_name(x)+" · "+location
            state=x.get("status","")
            phase="กำลังทำงาน" if state in WORKING else STATUS.get(state,state)
            progress=x.get("progress") or {}
            if x.get("source")=="angelo_render_receipt":
                if state=="running":
                    phase={"prepare":"เตรียมเรนเดอร์","render_frames":"เรนเดอร์เฟรม",
                           "encode_video":"ประกอบภาพและเสียงเป็น MP4"}.get(x.get("operation"),phase)
                if state in ("running","completed"):
                    if type(progress.get("completed")) is int and type(progress.get("total")) is int:
                        phase+=f" {progress['completed']}/{progress['total']}"
                    if type(progress.get("percent")) is int:phase+=f" ({progress['percent']}%)"
            vals=(fmt_time(x.get("at")),label,phase)
            tags=("bad",) if state in FAILED else ("active",) if state in WORKING else ("good",) if state=="completed" else ()
            if self.history.exists(x["id"]):
                item=self.history.item(x["id"])
                if tuple(item["values"])!=vals or tuple(item["tags"])!=tags:self.history.item(x["id"],values=vals,tags=tags)
                if order!=old_order:self.history.move(x["id"],"",idx)
            else:self.history.insert("",idx,iid=x["id"],values=vals,tags=tags)
        for i in self.history.get_children():
            if i not in self.rows:self.history.delete(i)
        self._history_order=order
        if self.follow_live.get():
            if self.standard_mode.get()=="CC5":
                chosen=next((x["id"] for x in rs if x.get("status") in ACTIVE), rs[0]["id"] if rs else None)
            else:
                chosen=follow_activity(rs,target)
            if chosen:
                changed=self.selected!=chosen
                if changed:self.selected=chosen;self.history.selection_set(chosen)
                if changed or order[:1]!=old_order[:1]:
                    self.history.yview_moveto(0);self.history.see(chosen)
                self.show_activity()
        if self.selected not in self.rows:
            self.selected=None
            if self.standard_mode.get()=="CC5":
                self.show_cc5_route()
            else:
                self.put(self.code,"ยังไม่พบคำสั่งที่เผยแพร่สำหรับขอบเขตนี้")
        warnings=[x for x in self.data.get("loops",[]) if not target or matches(x,target) or all_jobs and not x.get("scope",{}).get("story")]
        self.loop_label.set("คำสั่งล้มเหลวซ้ำ "+str(warnings[0]["count"])+" ครั้ง — "+warnings[0]["tool"]+" (คำเตือนเท่านั้น)" if warnings else "")
    def manual_history(self,e=None):
        self.follow_live.set(False)
    def follow_changed(self):
        if self.follow_live.get():
            self.tabs.select(self.code_tab)
            self.render_activity()
    def select_activity(self,e=None):
        ids=self.history.selection()
        if ids:self.selected=ids[0];self.show_activity()
    def show_activity(self):
        row=self.rows.get(self.selected,{})
        if not row:return
        if getattr(self,"_shown_activity",None)==row:return
        self._shown_activity=row
        w=row.get("scope",{})
        location=(w.get("story","")+" / "+w.get("actor","")+" / "+w.get("step","")) if w.get("workflow")=="cc5" else (
            w.get("story","")+" ท่อน "+str(w["part"]) if w.get("part") else "ไม่ระบุเรื่อง/ท่อน • ไม่ผูกกับขั้นที่เลือก")
        label=row.get("time_basis","เวลาเริ่มที่บันทึก")
        phase=row.get("status","")
        status="กำลังทำงาน" if phase in WORKING else STATUS.get(phase,phase)
        suffix=tool_catalog.activity_name(row)
        if row.get("source")=="trellis_cli":
            phase=safe(row.get("trellis_stage",""),75)
            pct=row.get("trellis_percent")
            suffix="TRELLIS.2 · "+phase+(f" {pct}%" if type(pct) is int and 0<=pct<=100 else "")
        self.live_status_text.set((status+"  ·  "+suffix) if status else "")
        self.live_status_banner.configure(foreground=WORKING_COLOR if phase in WORKING else
                                         "#36475b" if phase not in FAILED else "#aa231f")
        end=" | จบ "+fmt_time(row.get("finished_at")) if number(row.get("finished_at")) else ""
        self.command_label.set(tool_catalog.activity_name(row)+" | "+location+" | "+status+" | "+
                               label+" "+fmt_time(row.get("at"))+end+" | กิจกรรมจริง")
        cmd=row.get("command") or ""
        if cmd:
            try:
                a=json.loads(cmd)
                if isinstance(a,list):
                    if "-c" in a and a.index("-c")+1<len(a):cmd="Python -c (observed)\n\n"+str(a[a.index("-c")+1])+"\n\nargv:\n"+json.dumps(a,ensure_ascii=False,indent=2)
                    elif "-Command" in a and a.index("-Command")+1<len(a):cmd="PowerShell -Command (observed)\n\n"+str(a[a.index("-Command")+1])+"\n\nargv:\n"+json.dumps(a,ensure_ascii=False,indent=2)
                elif isinstance(a,dict):
                    cmd="MCP / CLI tool: "+str(row.get("tool",""))+"\n\n"+json.dumps(a,ensure_ascii=False,indent=2)
            except (ValueError,TypeError):pass
        else:cmd="ไม่พบคำสั่งต้นฉบับที่บันทึกไว้ • ไม่แสดงตัวอย่างแทน\nข้อมูลที่บันทึกได้จริง:\n"+json.dumps(row.get("parameters",{}),ensure_ascii=False,indent=2)
        if row.get("tool_id"):
            cmd="Observed tool: "+tool_catalog.activity_name(row)+" | "+str(row.get("usage_kind","unknown"))+"\n\n"+cmd
        if w.get("reason"):cmd="Reason supplied by AI: "+safe(w["reason"],300)+"\n\n"+cmd
        measured={k:row.get("summary",{}).get(k) for k in ("anchor","coordinates","coordinate_sample_count")
                  if k in (row.get("summary") or {})}
        if measured:
            cmd+="\n\nค่าที่อ่านจาก iClone\n"+json.dumps(measured,ensure_ascii=False,indent=2)
        self.put(self.code,cmd,highlight=True)
        dur=row.get("duration_ms");jid=row.get("job_id") or row.get("call_id","")
        out=row.get("output",{})
        if out:txt="stdout  (bounded snapshot "+fmt_time(out.get("updated_at"))+")\n"+out.get("stdout","")+"\n\nstderr\n"+out.get("stderr","")
        elif row.get("summary") is not None:txt="MCP result summary (not terminal stdout)\n"+json.dumps(row["summary"],ensure_ascii=False,indent=2)
        else:txt="ยังไม่มี Output ที่เผยแพร่ — ไม่สร้างข้อความจำลอง\n"+("Engine เดิมเก็บ output ในหน่วยความจำจนจบ; ต้องเปิดใช้รุ่น Workspace เพื่อดูระหว่างรัน" if row.get("legacy") else "")
        self.put(self.evidence_text,json.dumps(safe_object({k:v for k,v in row.items() if k not in ("command","output","parameters")}),ensure_ascii=False,indent=2)+"\n\n"+txt)
    def catalog_prompt_context(self):
        mode=self.standard_mode.get()
        if mode=="CC5":
            ai=self.cc5_actor_box.current()
            return mode,dict(story=self.cc5_story.get(),
                actor=list(self.cc5_cast)[ai] if 0<=ai<len(self.cc5_cast) else "",
                step=next(iter(self.cc5_tree.selection()),""))
        t=self.target()
        if not t:
            story=self.story.get()
            return mode,({"story":story} if story and story in stories(self.root) else {})
        return mode,dict(story=t[0],part=t[1])

    def memory_story_title(self, key):
        if cc5_id(key):
            doc=cc5_obj(self.root.parent/"CC5 Characters"/"stories"/(key+".json"))
            return doc.get("title") or key
        return ""

    def prepare_resume(self):
        if self.resume_future is not None:
            return
        target = self.target()
        if self.standard_mode.get() != "iClone" or not target:
            self.catalog_prompt_notice.set("เลือกเรื่องและท่อนในมาตรฐาน iClone ก่อนเริ่ม")
            return
        self.resume_target = target
        self.resume_button.configure(state="disabled")
        self.catalog_prompt_notice.set("กำลังอ่านขั้นที่ค้างจากใบงานจริง…")
        self.resume_future = self.pool.submit(tool_catalog.build_resume_packet, self.root, *target)

    def finish_resume(self):
        if self.resume_future is None or not self.resume_future.done():
            return
        future,target = self.resume_future,self.resume_target
        self.resume_future=None;self.resume_target=None
        self.resume_button.configure(state="normal")
        if self.standard_mode.get() != "iClone" or self.target() != target:
            self.catalog_prompt_notice.set("เรื่องหรือท่อนเปลี่ยนแล้ว กรุณากดใหม่")
            return
        try:
            result=future.result()
            self.clipboard_clear();self.clipboard_append(result["prompt"])
        except (ValueError,RuntimeError,OSError,KeyError,tk.TclError) as exc:
            self.catalog_prompt_notice.set("เริ่มต่อไม่ได้: "+safe(str(exc),175))
            return
        self.put(self.plan_text,result["prompt"])
        if result.get("manual_only"):
            self.catalog_prompt_notice.set("\u0e04\u0e31\u0e14\u0e25\u0e2d\u0e01\u0e17\u0e33\u0e15\u0e48\u0e2d\u0e40\u0e09\u0e1e\u0e32\u0e30\u0e08\u0e38\u0e14\u0e41\u0e25\u0e49\u0e27 \u00b7 \u0e44\u0e21\u0e48\u0e15\u0e49\u0e2d\u0e07\u0e21\u0e35\u0e1a\u0e2d\u0e23\u0e4c\u0e14 \u00b7 \u0e15\u0e23\u0e27\u0e08\u0e09\u0e32\u0e01\u0e08\u0e23\u0e34\u0e07\u0e01\u0e48\u0e2d\u0e19\u0e41\u0e01\u0e49")
            return
        state="ฉากพร้อมตรวจต่อ" if result["live_ready"] else "มีจุดติดให้ตรวจ"
        self.catalog_prompt_notice.set(f"คัดลอกคำสั่งขั้น {result['step']} แล้ว · {state} · ใช้กับ Dino Dot หรือผู้ทำงานที่ได้รับอนุญาต")

    def copy_catalog_prompt(self):
        if self.prompt_future is not None:return
        mode,selected=self.catalog_prompt_context()
        self.prompt_request=(mode,dict(selected))
        self.catalog_prompt_button.configure(state="disabled")
        self.catalog_prompt_notice.set("กำลังสร้าง Prompt จากมาตรฐานและข้อมูลจริง…")
        try:self.prompt_future=self.pool.submit(build_workspace_prompt,self.root,mode,dict(selected))
        except Exception as e:
            self.prompt_request=None;self.catalog_prompt_button.configure(state="normal")
            self.catalog_prompt_notice.set("สร้าง Prompt ไม่สำเร็จ: "+safe(str(e),140))

    def finish_catalog_prompt(self):
        if self.prompt_future is None or not self.prompt_future.done():return
        future=self.prompt_future;request=self.prompt_request
        self.prompt_future=None;self.prompt_request=None
        self.catalog_prompt_button.configure(state="normal")
        try:text=future.result()
        except Exception as e:
            self.catalog_prompt_notice.set("สร้าง Prompt ไม่สำเร็จ: "+safe(str(e),140));return
        if not request or prompt_scope_key(*request)!=prompt_scope_key(*self.catalog_prompt_context()):
            self.catalog_prompt_notice.set("เปลี่ยนขอบเขตระหว่างสร้าง Prompt — กดใหม่สำหรับงานปัจจุบัน");return
        if not isinstance(text,str) or not text.strip():
            self.catalog_prompt_notice.set("ไม่ได้รับ Prompt ที่สมบูรณ์");return
        try:
            self.clipboard_clear();self.clipboard_append(text)
        except tk.TclError:
            self.catalog_prompt_notice.set("คัดลอกไม่สำเร็จ — กรุณากดใหม่");return
        label=(f"ฉบับเต็ม {request[1]['story']} ท่อน {request[1]['part']}" if request[1].get("part") else "เริ่มงาน iClone (ถามบทและความยาวที่ยังขาด)") if request[0]=="iClone" else "ฉบับเต็ม CC5"
        # Copy once; stay on the current work view. This does not execute AI.
        self.catalog_prompt_notice.set(f"คัดลอก Prompt {label} แล้ว · {len(text):,} ตัวอักษร · วางใน AI เพื่อสั่งงาน")

    def copy_code(self):
        cmd=safe(self.rows.get(self.selected,{}).get("command",""))
        if cmd:self.clipboard_clear();self.clipboard_append(cmd)

    def update_preview_layout(self,event=None):
        is_preview=self.tabs.select()==str(self.preview_tab)
        showing=str(self.history_pane) in self.output_split.panes()
        if is_preview and showing:
            self.output_split.forget(self.history_pane)
        elif not is_preview and not showing:
            self.output_split.add(self.history_pane,weight=2)
        if is_preview:self.schedule_preview_redraw()

    def clear_preview_frame(self):
        self.preview_source=None;self._preview_draw_key=None
        self.preview_canvas.delete("preview_image")
        self.image=None

    def schedule_preview_redraw(self,event=None):
        if self.preview_resize_timer is not None:self.after_cancel(self.preview_resize_timer)
        self.preview_resize_timer=self.after(65,self.draw_preview_frame)

    def draw_preview_frame(self):
        self.preview_resize_timer=None
        if self.preview_source is None or self.tabs.select()!=str(self.preview_tab):return
        from PIL import ImageTk
        canvas=self.preview_canvas
        w,h=canvas.winfo_width(),canvas.winfo_height()
        if w<=4 or h<=4:return
        key=(id(self.preview_source),w,h)
        if getattr(self,"_preview_draw_key",None)==key:return
        self._preview_draw_key=key
        self.image=ImageTk.PhotoImage(fit_preview(self.preview_source,w-4,h-4))
        canvas.delete("preview_image")
        canvas.create_image(w//2,h//2,image=self.image,anchor="center",tags=("preview_image",))

    def select_preview(self,e=None):
        key=self.preview_choice.get();item=self.preview_items.get(key)
        if not item or self.preview_future is not None:return
        def read():
            im,label=preview_image(item)
            proof=item.get("proof") or {}
            details=["%s: %s"%(k,proof[k]) for k in ("camera","frame") if proof.get(k) is not None]
            return key,im,label+(" | "+" / ".join(details) if details else "")
        self.preview_future=self.pool.submit(read)
    def show_luna_message(self,text):
        # The mascot speaks in its existing single-line bubble.
        self.agent_presence.show_companion_caption(text,seconds=18)

    def toggle_screen_mascot(self):
        self.agent_presence.set_floating(self.mascot_on_screen.get(),
            on_close=self.screen_mascot_closed)

    def screen_mascot_closed(self):
        self.mascot_on_screen.set(False)
        tray=getattr(self,"tray_controller",None)
        # If the owner dismisses the floating character while in the tray,
        # return it to the visible Hub instead of leaving it inaccessible.
        if tray is not None and tray.hidden:tray.show()

    def close(self):
        if self.closed:return
        if self.cc5_workflow.busy:
            self.cc5_workflow.status.set("Python ยังรันอยู่ รอผลก่อนปิด Studio Hub")
            self.cc5_workflow.show()
            return
        render=getattr(self,"angelo_window",None)
        if getattr(render,"running",False):
            render.deiconify()
            render.lift()
            from tkinter import messagebox
            messagebox.showinfo("Angelo","กำลังเรนเดอร์อยู่ กรุณาหยุดงานหรือรอให้เสร็จก่อนปิด Studio Hub",parent=render)
            return
        if self.colab_panel.future is not None and not self.colab_panel.future.done() and self.colab_panel.pending=="request_l4":
            from tkinter import messagebox
            messagebox.showinfo("Colab L4","An explicitly requested allocation is still resolving. Inspect its result before closing.",parent=self);return
        self.colab_panel.local_session.close()
        self.agent_presence.destroy()
        self.luna_runtime.close()
        self.closed=True;self.pool.shutdown(wait=False,cancel_futures=True);self.destroy()

def main(root=ROOT,argv=None):
    ap=argparse.ArgumentParser(description="Studio Hub (read-only)")
    ap.add_argument("--story");ap.add_argument("--part",type=int)
    ap.add_argument("--dino-data",type=Path,default=DINO)
    ap.add_argument("--smoke",action="store_true",help="Read one actual snapshot and close")
    ap.add_argument("--tray",action="store_true",help="Start Studio Hub in the notification area")
    ap.add_argument("--agent-preview",action="store_true",help="Read-only small always-on-top Dino activity preview")
    ap.add_argument("--health",action="store_true",help="Read-only health report JSON, no GUI")
    ap.add_argument("--colab-status",action="store_true",help="Inspect existing Colab sessions/usage; no allocation")
    ap.add_argument("--colab-verify",metavar="SESSION",help="Explicit fixed L4 hardware probe on an existing idle session; no allocation")
    ap.add_argument("--hours",type=float,default=1)
    ap.add_argument("--cc5-status",metavar="STORY_ID",help="Read CC5 cast and checklist from the same sources as the GUI")
    ap.add_argument("--cc5-actor",metavar="ACTOR_ID")
    ap.add_argument("--cc5-image-profile",choices=["face_uv"],help="Resolve this actor's existing UV tool and parameters, without dispatching")
    a=ap.parse_args(argv)
    if a.cc5_image_profile and not (a.cc5_status and a.cc5_actor):
        ap.error("--cc5-image-profile requires --cc5-status and --cc5-actor")
    if a.cc5_actor and not a.cc5_status:
        ap.error("--cc5-actor requires --cc5-status")
    if a.cc5_status:
        if a.story or a.part or a.health or a.smoke or a.colab_status or a.colab_verify:
            ap.error("--cc5-status cannot be combined with iClone or Colab actions")
        if not cc5_id(a.cc5_status) or (a.cc5_actor and not cc5_id(a.cc5_actor)):
            ap.error("Invalid CC5 story or actor ID")
        cast, rows=cc5_checklist(root,a.cc5_status,a.cc5_actor)
        if not cast or (a.cc5_actor and a.cc5_actor not in cast):
            ap.error("CC5 story or actor not found in the registered cast")
        if a.cc5_image_profile:
            print(json.dumps(cc5_step_image_plan(root,a.cc5_status,a.cc5_actor,a.cc5_image_profile),ensure_ascii=True))
            return
        print(json.dumps({"read_only":True,"story":a.cc5_status,"actor":a.cc5_actor,"cast":cast,
            "rows":[{"id":key,"title":title,"status":status,"label":CC5_STATUS[status],"detail":detail}
                    for key,title,status,detail in rows if a.cc5_actor or key=="cast" or key in ("desktop","portraits_total","face_uv_total") or key.startswith("prep")]},
            ensure_ascii=True))
        return
    if bool(a.story)!=bool(a.part) or a.part is not None and a.part<1:ap.error("Specify exact story and positive part")
    target=(a.story,a.part) if a.story else None
    if a.colab_verify:
        print(json.dumps(colab_l4.observed(root,"verify_l4",colab_l4.verify_l4,a.colab_verify),ensure_ascii=False,indent=2));return
    if a.colab_status:
        print(json.dumps(colab_l4.observed(root,"inspect_account",colab_l4.inspect_account),ensure_ascii=False,indent=2));return
    if a.health:
        if not .1<=a.hours<=24:ap.error("--hours must be 0.1 to 24")
        print(json.dumps(health_report(root,a.dino_data,target,a.hours),ensure_ascii=False,indent=2));return
    if a.agent_preview:
        return agent_presence.preview(Monitor(root,a.dino_data),target,smoke=a.smoke)
    if a.smoke:
        Workspace(root,a.dino_data,target,True).mainloop()
    else:
        args=list(sys.argv[1:] if argv is None else argv)
        restart=[str(workspace_tray.pythonw()),str(Path(__file__).resolve()),*[x for x in args if x!="--tray"],"--tray"]
        workspace_tray.run_workspace(lambda:Workspace(root,a.dino_data,target,False),root,hidden=a.tray,restart_command=restart)

if __name__=="__main__":main()
