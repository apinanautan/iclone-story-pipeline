"""Story Pipeline panel inside iClone 8 (inspired by Blender Pipeline plugin).

Provides a clean, dark-native iClone 8 sidebar panel for:
1. Read-only project context and production standards inside iClone, without invoking the old Preview controller.
2. Safe live scene tools: Sound inspection/import, camera switching, object transform,
   Home framing + offset test camera, Thai/AccuLips lip-sync prep, and 1080p60 MP4 export.
3. Machine-readable + human-readable capability discovery (`capabilities_manifest`) and live
   bridge snapshots (`story_panel_capabilities.json` / `story_panel_state.json`) so AI clients
   know exactly what the plugin can do and the live iClone state without guessing.

Loaded dynamically by OpenPlugin/iCloneStoryBridge/main.py from the project folder.
"""
from datetime import datetime
import builtins
import traceback
import json
import math
import os
import re
import runpy
import subprocess
from fractions import Fraction
from pathlib import Path, PureWindowsPath
from time import monotonic

PLUGIN_VERSION = "2.3.6"
MOTION_IMPORT_FADES_REVISION = 1
BODY_FILE_IMPORT_REVISION = 1
MENU = "Story Pipeline"
TOOLBAR = "Story Pipeline Toolbar"
ENTRY_ACTION = "iCloneStoryPipelineOpenPanel"
IC8_JOBS_PARTS = ("Tidmunz Studio", "snapgen_data", "ic8_jobs")

STANDARD_GROUPS = (
    {
        "id": "plan", "label": "บทและแผน",
        "standard": "ยึดบทเต็มและช่วงเสียงของท่อนนี้ ระบุใครทำอะไร จังหวะตัด มุมกล้อง และทรัพยากรที่ใช้ ก่อนเปิดงานแก้ฉาก",
        "evidence": "ชื่อเรื่องและเลขท่อนตรงกับสเปก มีช่วงเวลา รายการช็อต และตัวละครตรงบท ไม่ใช้แผนของท่อนอื่น",
    },
    {
        "id": "cast", "label": "ฉากและตัวละคร",
        "standard": "ใช้ฉากและตัวละครที่ตรงบท ตรวจตำแหน่ง มุมหัน สีผิว อายุ เครื่องแต่งกาย และความต่อเนื่องกับท่อนข้างเคียง",
        "evidence": "ตรวจชื่อไฟล์ฉากและรายชื่อตัวละครจริงใน iClone เทียบสเปก และเห็นการจัดวางจากกล้องที่ใช้",
    },
    {
        "id": "sound", "label": "เสียง",
        "standard": "ตรวจ Project Sound ก่อนนำเข้า ใส่เสียงท่อนเดียวครั้งเดียวที่เฟรม 0 แล้วแยกเสียงบทพูด ใช้เสียงเดิมเมื่อมีอยู่",
        "evidence": "เห็นแทร็กใน Timeline ชื่อไฟล์และเวลาตรงกับท่อน ฟังต้นและท้ายไม่มีเสียงซ้อน เงียบหาย หรือตัดคำ",
    },
    {
        "id": "motion", "label": "การแสดงและโมชั่น",
        "standard": "วางท่าตามบทและจังหวะการตอบโต้ เก็บการกระพริบ สายตา สีหน้า สัมผัสพื้น และรอยต่อคลิป",
        "evidence": "เล่นดูช่วงต้น กลาง ท้าย และรอยต่อท่า ไม่เดินถอย เท้าลอย ตัวกระโดด หรือท่าซ้ำจนเสียจังหวะ",
    },
    {
        "id": "lip", "label": "ลิปซิงก์",
        "standard": "ลงคีย์ปากเฉพาะตัวที่พูด ใช้เสียงแยกช่วงกับบทจริง ไม่ให้ปากขยับตอนบรรยาย และไม่เพิ่มเสียงฝังซ้ำ",
        "evidence": "ฟังเทียบคีย์ปากต้น–ท้ายประโยคและช่วงเงียบ ฟัน คาง และการออกเสียงดูต่อเนื่อง",
    },
    {
        "id": "props", "label": "พร็อพและฉาก",
        "standard": "ตรวจพร็อพตามบทและสิ่งกีดขวางในมุมที่ใช้ วางท่าและจุดสัมผัสก่อน Attach พร็อพเข้ากระดูกที่ถูกต้อง",
        "evidence": "มีภาพจากฉากจริงและเห็นพร็อพติดตามถูกตำแหน่งในต้น กลาง ท้าย ไม่ลอยหรือทะลุ",
    },
    {
        "id": "camera_light", "label": "กล้องและแสง",
        "standard": "ใช้ตำแหน่งในฉากจริงวางกล้อง ให้ระยะภาพต่างกันเมื่อคัตตัวเดิม เช็ก Switcher จุดสนใจ DOF และแสงหน้า",
        "evidence": "ภาพนิ่งจากทุกช็อตและช่วงสำคัญเห็นหน้าไม่มืดหรือขาวครึ่งซีก จุดตัด และจุดสนใจตรงบท",
    },
    {
        "id": "review", "label": "ตรวจทั้งท่อน",
        "standard": "เล่น Switcher ตั้งแต่เฟรม 0 ถึงจบท่อน ตรวจภาพ เสียง สีหน้า รอยต่อ และความต่อเนื่อง ไม่ตัดสินจากเฟรมเดียว",
        "evidence": "ดูและฟังจากฉากจริงครบทุกช็อต มีรายการจุดที่แก้แล้วหรือยังค้าง และให้ผู้ใช้ตรวจท่อนที่ถูกต้อง",
    },
    {
        "id": "delivery", "label": "เซฟและส่งมอบ",
        "standard": "เซฟ .iProject ผ่านเมนู File ที่มองเห็นเท่านั้น เรนเดอร์เมื่อผู้ใช้อนุมัติท่อนและปลายทางจริง ห้ามทับไฟล์เดิม",
        "evidence": "ตรวจไฟล์เซฟและ MP4 จริง: 1920×1080 / 60 fps เฟรมและเสียงตรงท่อน แล้วเล่นตรวจไฟล์ส่งก่อนรายงานว่าเสร็จ",
    },
)


STANDARD_CHECKS = (('อ่านบทเต็ม สตอรี่บอร์ดฉบับที่ผู้ใช้อนุมัติ และฟังเสียงท่อนจริงก่อนแตะไทม์ไลน์; ยืนยันเรื่อง ท่อน คนพูด คนฟัง และช่วงเฟรม', 'กำหนดเหตุการณ์และตำแหน่งซ้าย–ขวาในเฟรมจากบอร์ดทีละช่อง ไม่เพิ่มช็อตเอง'), ('ตรวจชื่อไฟล์ฉากและตัวละครจริง รวมถึงรุ่น ชุด สีผิว ตำแหน่ง แกนตัว ถ่ายต่อจากท่อนข้างเคียง', 'รักษาต้นฉบับ ทำเฉพาะไฟล์ท่อนที่อนุญาต และใช้จอที่ผู้ใช้ระบุ'), ('เปิด Project Sound และฟังต้น–กลาง–ท้าย: ไฟล์เดียวตรงท่อนที่เฟรมต้น ไม่มีเสียงซ้อนหรือคำตก', 'แยกช่วงคำพูดจริงสำหรับลิปซิงก์ แต่ไม่ฝังเสียงเพิ่ม'), ('เลือกจากคลังจริงตามบท: ผู้พูดขยับอย่างมีจังหวะ ผู้ฟังมีปฏิกิริยาเบา ๆ อย่าใช้คลิปเดียวกันและจังหวะเดียวกันหลายคน', 'ให้ภาพดูช้าด้วยคลิปที่นิ่งก่อน ตัวละครนิทานเริ่มลองที่ 65–70% เมื่อเหมาะ ห้ามต่ำกว่า 65%; ถ้า mocap 60 fps ยืดแล้วซ้ำเฟรม ให้ใช้คลิปนิ่งกว่าที่เล่นลื่นแทน ไม่เร่ง/ชะลอเสียงเพื่อกลบปัญหา', 'รอยต่อในช็อตเดียว: ถ้าเป็นแอ็กชันต่อเนื่องให้ใช้เทคเดียวเมื่อทำได้; ถ้าต้องต่อ ให้ไม่มีช่องที่ท่าหายหรือค้าง ห้ามลากตัวคลิปมาทับกัน ให้สร้างตัวจับเฟดทั้งสองฝั่ง: สามเหลี่ยมเดี่ยวเมื่อไม่มีคลิปต่อ หรือ X จากตัวจับคู่เมื่อช่วงเฟดตรงกัน แล้วตรวจท่าจากกล้องจริง', 'จับคู่ตำแหน่งและทิศ root ท่าปลาย/ต้น เท้าข้างที่รับน้ำหนัก มือ หัว และสายตา ให้มีจังหวะเริ่ม/ผ่อนก่อนเปลี่ยนท่า; ไม่อาศัยคัตกล้องซ่อนการกระโดด', 'ตรวจทุกตัวที่อยู่ในภาพ: กระพริบ สายตา ท่าหน้า 65–75% ตามการ์ดตรวจเมื่อเหมาะกับอารมณ์ ไม่ใช้แทนค่า speed ของโมชั่นตัว สีหน้าและการตอบสนองไม่ขึ้นพร้อมกัน', 'เล่นรอยต่อเดิมในกล้องเดิม วนก่อนและหลัง 1–2 วินาทีด้วยภาพจริงอย่างน้อย 30 fps; เช็กเฟรมสงสัยกับ Timeline/root keys ตรวจเท้าลอย ไถล ท่าค้าง ศีรษะหรือมือสะบัด'), ('ใช้ผู้พูดและช่วงตามเสียงจริงเท่านั้น ตรวจ Viseme ทั้งคำแรกและท้ายคำ ฟังและดูปากพร้อมกัน', 'ตัวอื่นและช่วงบรรยายไม่ขยับปากตามเสียง; สีหน้า ฟันและคางยังเป็นธรรมชาติ'), ('จัดพร็อพตามบทและตรวจสัมผัสก่อน Attach ให้ถูกกระดูก', 'ตรวจต้น–กลาง–ท้ายว่ามือ นิ้ว ร่างกาย เสื้อผ้า และพร็อพไม่ทะลุและไม่ลอย'), ('เปิดบอร์ดคู่กับเฟรมจริงของทุกช็อต เทียบคนในภาพ ตำแหน่งซ้ายขวา หน้า/หลัง ระยะภาพ ระดับ/แกนกล้อง มือและจุดสนใจ', 'เช็กแสงบนหน้าและแสงต่อกัน โฟกัส กล้องเคลื่อนอย่างมีเหตุผล ใช้ Switch จริงและไม่ตัดกลบโมชั่นที่ยังไม่ผ่าน'), ('เล่นภาพและเสียงจริงครบทั้งท่อนจาก Switch ที่ 30 fps ขึ้นไป; ดูช่วงเริ่ม กลาง ท้าย และคัตของทุกช็อต', 'ภาพนิ่งใช้ตรวจเฟรมและแสงเท่านั้น; ภาพไม่ตรงบอร์ด ท่ากระตุก เสียงซ้ำ/เหลื่อม หรือท่าหายให้ถือว่ายังไม่ผ่านและกลับไปซ่อมข้อที่เกี่ยวข้อง', 'บันทึกตัวละคร ช็อต เวลา จุดที่ผิด สิ่งที่แก้ และผลเล่นซ้ำ ตรวจต่อกับท่อนก่อน/ถัดไปถ้ามี'), ('เซฟเวอร์ชันที่ถูกผ่าน File > Save Project เท่านั้น แล้วตรวจชื่อ ตำแหน่ง และเวลาเซฟ', 'เรนเดอร์เมื่อผู้ใช้อนุมัติฉากและปลายทางเท่านั้น; เปิด MP4 ใหม่ตรวจวิดีโอ ระยะ เฟรมจริงและเสียงที่ได้ยิน ไม่ใช่แค่มีแทร็กเสียง'))

STANDARD_CHECKS = tuple(row + ('ถ้าใช้คลิปแยกตามวิธีเดิม เว้นตัวคลิปให้แยกกัน แล้วให้ช่วงผสมของคลิปเก่าและใหม่ทับกันปิดช่องจนเห็น X เต็ม ไม่ใช่ลากตัวคลิปทับ ไม่ใช่ปล่อยช่องเป็นท่าค้าง; ตรวจ root/เท้าและการไหลของท่าทั้งสองด้าน',) if i == 3 else row + ('ก่อนตั้งกล้องแต่ละช็อต ทำใบเทียบภาพ: ใครอยู่ซ้าย–ขวา/หน้า–หลัง จุดที่ต้องเห็นและต้องไม่เห็น ขนาดใบหน้า แนวสายตา ขอบตัดบน–ล่าง (ครึ่งอก เอว หรือครึ่งหัวตามบอร์ด) และช่องว่างเหนือหัว วัดเป็นเปอร์เซ็นต์ของกรอบภาพจากบอร์ด ไม่ใช้จำนวนพิกเซลดิบเมื่ออัตราส่วนภาพต่างกัน', 'ระบุระดับกล้องเทียบจุดบนตัวหรือพร็อพ (ตา ไหล่ อก เอว ขอบหน้าต่าง) ก่อนวางกรอบ; พอเทียบตรงแล้วจดความสูงจริงจากพื้น ณ จุดตั้งกล้องเป็นซม. มุมก้ม–เงย/แกน เลนส์และขนาดเฟรมที่ใช้ บอร์ดวาดบอกตำแหน่งในภาพ ไม่บอกตัวเลขความสูงโลกจริง: อย่าเดาตัวเลขหรือแก้ด้วยเลนส์อย่างเดียว', 'เปิดภาพบอร์ดเทียบภาพจาก Switch ที่ต้น–กลาง–ท้ายและเฟรมท่าหลัก ตรวจระยะเหนือหัว ตำแหน่งตา ขอบตัด องค์ประกอบ แกนและจำนวนคน; ถ้าสัดส่วนบอร์ดต่าง ให้รักษาคน ท่าที่ต้องเห็น และขอบตัดเป็นหลัก ห้ามครอปหรือยืดบอร์ดจนตัดความหมาย', 'ถ้าไม่ตรง ให้กลับข้อ 7 ปรับตำแหน่ง/ระดับแล้วค่อยปรับเลนส์ ห้ามติ๊กผ่านข้อ 8 เพราะมีชื่อกล้องหรือภาพครบ; จดส่วนที่ยังต่าง พร้อมเฟรมตรวจจริง ก่อนเข้าข้อ 9') if i == 6 else row for i, row in enumerate(STANDARD_CHECKS))

STANDARD_CHECKS = tuple(row + ('ทุกช็อตต้องมีเบอร์และชื่อกล้องในฉากจริง ระบุขนาดภาพจากที่เห็นจริง (กว้าง / กลางเห็นตัว–มือ / โคลสอัพ) เลนส์ มม. เฟรมเข้า–ออก ตัวหลัก และตำแหน่งคีย์ต้น–ท้าย ห้ามใช้เลขช็อตแทนค่าระยะหรือเลนส์', 'เปิดบทและเสียงแล้วตรวจ Switch ตั้งแต่เฟรมแรกถึงเฟรมสุดท้าย โดยเฉพาะก่อนและหลังคัต เทียบต้น–กลาง–ท้ายกับบอร์ดและบอกจุดต้องแก้เป็นรายเบอร์กล้อง อย่าตรวจแค่โคลสอัพ', 'ช็อตกลางและไกลไม่ปล่อยหัวหรือมือชนขอบภาพ: เว้นช่องเหนือหัวพอเห็นตามบอร์ดทุกช่วง ไม่ปล่อยให้หัวทิ่มกล้อง; โคลสอัพชิดได้ตามบรีฟแต่ไม่ตัดหัวโดยไม่ตั้งใจ และตา ปาก สีหน้าต้องอ่านออก', 'กล้องนิ่งเป็นค่าเริ่มต้น ถ้าการเคลื่อนช่วยเล่าเรื่องให้ค่อย ๆ เคลื่อนช้า ๆ จากจุดแรกถึงจุดสุดท้ายในระยะน้อย ระบุระยะจริงและเหตุผล ห้ามซูมเข้า–ออกสลับไปมา; ถ้าจะเปลี่ยนจากภาพสองคนเป็นโคลสอัพบทพูด ให้ใช้กล้องแยกล็อกนิ่งแล้วคัตตรงเสียง', 'กำหนดโฟกัสตามหน้าที่ของแต่ละกล้อง: ภาพตั้งฉากให้เห็นสถานที่ชัด ภาพสองคนเก็บหน้าและท่ามือสำคัญทั้งคู่ ฉากหลังนุ่มแต่ไม่กลบคน โคลสอัพให้ตากับปากชัด; ตรวจจากภาพจริง ไม่ใส่ความเบลอเท่ากันทุกกล้อง') if i == 6 else row for i, row in enumerate(STANDARD_CHECKS))

STANDARD_SOURCE_DOCS = (
    ("เบอร์กล้องงานล่าสุด: เมื่อกรรมตามทัน ท่อน 1", "docs/PATIM_T1_CAMERA_REVIEW.md"),
    ("กติกาโครงการ (รวมประวัติ)", "docs/rules.md"),
    ("มาตรฐานงานเดิม (อ่านอย่างเดียว)", ".agents/skills/ai-iclone-preview/SKILL.md"),
    ("การแสดงและรอยต่อ", ".agents/skills/acting/SKILL.md"),
    ("ตรวจการแสดง 10 รอบ", "docs/motion_direction_10pass.md"),
    ("กล้องและแสง", "docs/CAMERA_GUIDE.md"),
    ("วัดกรอบกล้องตามบอร์ด", "docs/STORYBOARD_FRAMING.md"),
    ("ตรวจภาพจริง", ".agents/skills/review-stills/SKILL.md"),
    ("คู่มือลำดับงาน", "docs/WORKFLOW.md"),
    ("ตรวจส่งงาน", "docs/DELIVERY_CHECKLIST.md"),
    ("คู่มือเดิม: blender-prop-production", ".agents/skills/blender-prop-production/SKILL.md"),
    ("คู่มือเดิม: build-part", ".agents/skills/build-part/SKILL.md"),
    ("คู่มือเดิม: chrome-plugin", ".agents/skills/chrome-plugin/SKILL.md"),
    ("คู่มือเดิม: cinematic-direction", ".agents/skills/cinematic-direction/SKILL.md"),
    ("คู่มือเดิม: cut-audio", ".agents/skills/cut-audio/SKILL.md"),
    ("คู่มือเดิม: iclone-control", ".agents/skills/iclone-control/SKILL.md"),
    ("คู่มือเดิม: lip-sync", ".agents/skills/lip-sync/SKILL.md"),
    ("คู่มือเดิม: motion-ai", ".agents/skills/motion-ai/SKILL.md"),
    ("คู่มือเดิม: motion-analysis", ".agents/skills/motion-analysis/SKILL.md"),
    ("คู่มือเดิม: paths", ".agents/skills/paths/SKILL.md"),
    ("คู่มือเดิม: plan-part", ".agents/skills/plan-part/SKILL.md"),
    ("คู่มือเดิม: pose-bones", ".agents/skills/pose-bones/SKILL.md"),
    ("คู่มือเดิม: save-render", ".agents/skills/save-render/SKILL.md"),
    ("คู่มือเดิม: script-catalog", ".agents/skills/script-catalog/SKILL.md"),
    ("คู่มือเดิม: story-part", ".agents/skills/story-part/SKILL.md"),
)


CAPABILITY_SPECS = (
    {
        # Retain stable capability IDs for older readers, not the old actions.
        "id": "pipeline_do",
        "availability": "legacy_action_disabled",
        "category": "มาตรฐานการทำงาน",
        "title": "ลำดับตรวจงานใน iClone",
        "ui_action": "open_overview",
        "menu": "Plugins > Story Pipeline > ลำดับงาน",
        "description": "แสดงมาตรฐานและหลักฐานที่ต้องตรวจ ตั้งแต่บทจนส่งงาน แบบอ่านอย่างเดียว",
        "preconditions": "หลักฐานจากฉากจริงของเรื่องและท่อนนั้นเท่านั้น",
        "ai_usage": "ใช้ workflow_standard เป็นแนวตรวจ ไม่เรียก Preview หรือ do_next_step จากแผงนี้",
    },
    {
        "id": "pipeline_select",
        "availability": "legacy_action_disabled",
        "category": "บริบทจากฉากจริง",
        "title": "อ่านชื่อฉากและสเปกที่ชื่อตรงกัน",
        "ui_action": "refresh",
        "menu": "Plugins > Story Pipeline > อ่านฉากใหม่",
        "description": "อ่านฉากที่เปิดจริงและเทียบชื่อกับสเปกในโปรเจกต์ โดยไม่สลับเรื่อง เปิดไฟล์ หรือเขียนคิว",
        "preconditions": "ชื่อไฟล์ที่ตรงกันเป็นเพียงเบาะแส ไม่ใช่หลักฐานยืนยันตัวไฟล์",
        "ai_usage": "แยกฉากต้นทาง ไฟล์ของท่อน และชื่อที่ซ้ำกัน อย่าอนุมานขั้นผ่านจากชื่อไฟล์",
    },
    {
        "id": "sound_inspect",
        "category": "Audio & Render",
        "title": "ตรวจเสียงในฉาก (อ่านอย่างเดียว)",
        "ui_action": "inspect_sound",
        "menu": "เครื่องมือเพิ่ม > เสียง > ตรวจเสียงในฉาก (อ่านอย่างเดียว)",
        "description": "ตรวจ Project > Sound, แทร็กเสียงบนตัวละคร และคลิป Viseme ใน Timeline โดยไม่แก้ไขไทม์ไลน์",
        "preconditions": "เปิด Timeline ใน iClone ให้เห็นแถว Project > Sound",
        "ai_usage": "ใช้ก่อนนำเข้าเสียงหรือหลังแก้ปากเพื่อยืนยันว่าไม่มีเสียงซ้อน/ก้อง",
    },
    {
        "id": "sound_import",
        "category": "Audio & Render",
        "title": "นำเข้า Project Sound ที่เฟรม 0",
        "ui_action": "import_project_sound",
        "menu": "เครื่องมือเพิ่ม > เสียง > นำเข้า Project Sound",
        "description": "เลือกไฟล์ WAV และนำเข้า Project > Sound ที่เฟรม 0 ครั้งเดียว พร้อมตรวจกันเสียงเดิม/Viseme ซ้ำ",
        "preconditions": "Timeline แสดงแถว Project > Sound และยังไม่มีคลิปเสียงหรือ Viseme เดิมทับซ้อน",
        "ai_usage": "ทำตามลำดับ Cast -> Sound ครั้งเดียว -> Pose -> Lip -> Cams (ไม่ใส่เสียงซ้ำ)",
    },
    {
        "id": "camera_switch",
        "category": "Camera & Stage",
        "title": "เลือกกล้องในฉาก",
        "ui_action": "camera_tools",
        "menu": "เครื่องมือเพิ่ม > กล้องและจัดวางในฉาก > เลือกกล้องในฉาก",
        "description": "สลับกล้องที่มองอยู่ใน viewport ของ iClone เพื่อตรวจมุมภาพ โดยไม่แก้คีย์ Switcher",
        "preconditions": "มีกล้องอย่างน้อย 1 ตัวในฉาก iClone",
        "ai_usage": "ใช้สำหรับตรวจมุมมองสดในฉากโดยไม่กระทบคีย์กล้องตัดต่อ",
    },
    {
        "id": "planned_location_setup",
        "category": "Objects & Materials",
        "title": "ตรวจและจัดฉากหลายสถานที่",
        "availability": "terminal_action",
        "description": "ตรวจไฟล์ฉากตามบอร์ด เปิด Merge Project และแยกตำแหน่งชุดพร็อพที่นำเข้าแล้วในไฟล์ท่อนเดียว",
        "preconditions": "ตรงไฟล์หลักของท่อน และระบุชื่อฉากกับรายการวัตถุจากฉากจริง",
        "ai_usage": "ใช้ central_work_standard ตรวจ inspect_location_sources จากนั้น open_location_merge และ stage_location ตามใบงาน",
    },
    {
        "id": "material_color",
        "category": "Objects & Materials",
        "title": "ตรวจและเปลี่ยนสีวัสดุ",
        "availability": "terminal_action",
        "description": "อ่านรายชื่อเมชและวัสดุของตัวละครหรือพร็อพ แล้วใส่คีย์สี Diffuse ให้เฉพาะวัสดุที่ระบุ",
        "preconditions": "เปิดไฟล์ท่อนหลักตรงใบงานและหยุดไทม์ไลน์ก่อนแก้",
        "ai_usage": "เรียก central_work_standard action=inspect_materials ก่อน adjust_material_color ผ่าน Python Terminal",
    },
    {
        "id": "object_transform",
        "category": "Camera & Stage",
        "title": "ย้าย / ย่อ–ขยายวัตถุด้วยตัวเลข",
        "ui_action": "transform_scene_object",
        "menu": "เครื่องมือเพิ่ม > กล้องและจัดวางในฉาก > ย้าย / ย่อ–ขยาย",
        "description": "อ่านและกำหนดพิกัด X, Y, Z (ซม.) ของตัวละครหรือพร็อพ และย่อ–ขยายเฉพาะพร็อพที่เฟรมปัจจุบัน",
        "preconditions": "มีตัวละครหรือพร็อพในฉาก (ห้ามย่อ–ขยายตัวละครเพื่อกันโครงกระดูกเสีย)",
        "ai_usage": "ใช้ปรับตำแหน่งพร็อพ/ฉากแบบแม่นยำเป็นเซนติเมตรที่เฟรมปัจจุบัน",
    },
    {
        "id": "camera_home_offset",
        "category": "Camera & Stage",
        "title": "จับเฟรมวัตถุด้วย Home + กล้องทดลอง",
        "ui_action": "frame_object_home",
        "menu": "เครื่องมือเพิ่ม > กล้องและจัดวางในฉาก > จับเฟรมตัวละคร / พร็อพด้วย Home",
        "description": "สลับไป Preview Camera, จับเฟรมตัวละคร/พร็อพด้วยคำสั่ง Home และเลือกสร้าง Story_Home_Work_Camera แบบปรับระยะชดเชยได้",
        "preconditions": "มีตัวละคร/พร็อพในฉาก และปุ่ม Preview / Home พร้อมใช้งาน",
        "ai_usage": "ใช้หามุมกล้องทดลองแบบไม่กระทบ Switcher หรือคีย์กล้องหลัก",
    },
    {
        "id": "lip_sync_thai",
        "category": "Lip Sync",
        "title": "บทพูด / ลิปซิงก์ไทย & AccuLips",
        "ui_action": "open_lip_section",
        "menu": "เครื่องมือเพิ่ม > บทพูด / ลิปซิงก์ > บทพูด / ลิปซิงก์",
        "description": "จัดคีย์ปากภาษาไทยแบบออฟไลน์จาก WAV เฉพาะประโยค + บทพูด (thai_lip_align.py) หรือเตรียมไฟล์+บทคัดลอกเข้า AccuLips โดยไม่เพิ่มเสียงซ้ำ",
        "preconditions": "หยุดเล่นไทม์ไลน์, เลือกตัวละครชื่อไม่ซ้ำ, ใช้ WAV เฉพาะช่วงพูด (0.25–90 วินาที)",
        "ai_usage": "สำหรับงานพูดไทยหรือเปิด AccuLips บนตัวละครที่เลือก (ไม่ทับ Project Sound)",
    },
    {
        "id": "render_mp4",
        "category": "Audio & Render",
        "title": "เรนเดอร์ MP4 (1920×1080 @ 60fps)",
        "ui_action": "render_live_video",
        "menu": "เครื่องมือเพิ่ม > ส่งออกวิดีโอ > เรนเดอร์ MP4 จากฉากที่เปิด",
        "description": "ตรวจสอบการตั้งค่า Render Video (MP4, 1920×1080, 60 fps, ปิด Alpha-only), ถามยืนยันเฟรม/ปลายทาง และตรวจ MP4 หลังส่งออกด้วย ffprobe",
        "preconditions": "ผู้ใช้ต้องอนุมัติการเรนเดอร์แล้วเท่านั้น และตั้ง Render Video เป็น 1920×1080 / 60 fps",
        "ai_usage": "ห้าม AI อนุมัติแทนผู้ใช้ เรนเดอร์หลังผู้ใช้อนุมัติฉาก ท่อน และปลายทางจริงผ่านขั้นยืนยันใน iClone",
    },
    {
        "id":"quick_shot_tools","category":"Camera & Stage","title":"ทางลัดช็อต / เลนส์ / DOF / Motion",
        "ui_action":"quick_jump","menu":"เครื่องมือ > ทำงานเร็วตามช็อต",
        "description":"เลือก Switch จริง, ไปต้น/กลาง/ท้าย, ใช้เลนส์ตามบอร์ด, ล็อก DOF ตามตัวแบบ, ปรับไฟเติมรายช็อต, ใส่โมชั่นไฟล์เดิมโดยไม่ทับช่วงอื่น",
        "preconditions":"ฉากและช็อตตรง part spec สำหรับการแก้ไข; หยุด Timeline",
        "ai_usage":"ใช้ native panel quick_jump, quick_lens, quick_focus, quick_fill, quick_motion แทนการสร้างสคริปต์เฉพาะกิจ; ตรวจภาพหลังแก้",
    },
    {
        "id":"rgb_mocap","category":"Motion","title":"RGB MoCap: วิดีโอเป็นโมชั่น",
        "ui_action":"quick_rgb_open","menu":"เครื่องมือ > ทำงานเร็วตามช็อต",
        "description":"เปิดโปรแกรม RGB MoCap เดิม; AI ใช้ MCP rgb_mocap สำหรับขั้น ExMR แบบใช้ผลเดิมซ้ำ; BVH ต้อง retarget เข้ากระดูก CC ก่อนนำเข้า",
        "preconditions":"โปรแกรมและ runtime อยู่ใน C:/RGBMoCap; ตรวจคนและช่วงเฟรมจริงก่อนจับโมชั่น",
        "ai_usage":"เรียก rgb_mocap(action='status') ก่อน; ใช้ native stages และ path ที่คืนจริง; ไม่เขียนสคริปต์ใหม่ทุกช็อต ไม่สั่งจับซ้ำ ไม่แก้ฉาก iClone อัตโนมัติ",
    },
    {
        "id":"scene_command_bridge","category":"AI Bridge","title":"Command Bridge — local Named Pipe",
        "ui_action":"open_capabilities_section","menu":"Story Pipeline > ข้อมูลสำหรับ AI",
        "description":"อ่านฉากและส่งชุดคำสั่งสร้างกล้อง แก้คีย์กล้อง และ Edit Motion Layer ผ่าน Terminal/MCP โดยไม่สร้างไฟล์ .py ต่อคำสั่ง",
        "preconditions":"iClone และ client อยู่ใน Windows session เดียวกัน; ชื่อฉากตรงและไม่มีงาน native ที่กำลังทำ",
        "ai_usage":"scene_command ใช้ skill_info(section=index) เปิดคู่มือ Terminal/สกิล; ops actor_rig/camera_keys/pose_controls/accupose_catalog/accupose_ui; edits camera_create/camera_set_keys/pose_set_keys/pose_adjust_keys/accupose_prepare; dry_run=True ก่อนแก้; AccuPOSE prepare เปิดหน้าต่างและเลือกบริบทเท่านั้น ไม่ Apply Pose; readback/repair_check เฉพาะช็อต",
    },
    {
        "id":"quick_canonical_save","category":"Audio & Render","title":"เซฟไฟล์หลัก / เซฟ + เรนเดอร์",
        "ui_action":"quick_save","menu":"เครื่องมือ > ทำงานเร็วตามช็อต",
        "description":"เรียกเมนู File > Save Project เท่านั้น; ตรวจเวลาแก้ไขไฟล์หลัก; ใช้ render gate เดิมและไม่ทับ MP4",
        "preconditions":"ชื่อท่อนและไฟล์หลักใน SAVE ตรงกัน",
        "ai_usage":"ใช้ quick_save หรือ quick_save_render โดยไม่สร้างไฟล์ทดลอง; เรนเดอร์ยังต้องอนุมัติ",
    },
    {
        "id": "ai_capabilities_bridge",
        "category": "AI Bridge",
        "title": "ประกาศความสามารถ & สถานะสดให้ AI (MCP + JSON)",
        "ui_action": "open_capabilities_section",
        "menu": "Plugins > Story Pipeline; แผงข้อมูลสำหรับ AI",
        "description": "เขียนไฟล์ manifest ความสามารถและสถานะ iClone สดลง ic8_jobs และเปิดให้ AI เรียกอ่านผ่าน MCP tool `plugin_capabilities`",
        "preconditions": "ทำงานอัตโนมัติเมื่อโหลดปลั๊กอินและรีเฟรชแผง",
        "ai_usage": "AI เรียก MCP `plugin_capabilities()` หรืออ่าน `story_panel_capabilities.json` / `story_panel_state.json`",
    },
)

PANEL_QSS = """
QWidget#StoryPanelRoot {
    background-color: #202328;
    color: #e6ebf2;
    font-family: "Segoe UI", "Leelawadee UI", "Tahoma", sans-serif;
    font-size: 12px;
}
QFrame#HeaderCard, QGroupBox#StoryCard {
    background-color: #292d34;
    border: 1px solid #393f4a;
    border-radius: 6px;
}
QGroupBox#StoryCard {
    margin-top: 14px;
    padding: 10px 8px 8px 8px;
    font-weight: bold;
    color: #cfd8e3;
}
QGroupBox#StoryCard::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 6px;
    color: #a9d966;
    background-color: #202328;
    border-radius: 3px;
}
QLabel#StoryTitle {
    font-size: 13px;
    font-weight: bold;
    color: #ffffff;
}
QLabel#NextLabel {
    font-size: 11px;
    color: #b7c2d0;
}
QLabel#BridgePillOn {
    background-color: #223d23;
    color: #8ee86d;
    border: 1px solid #3f7341;
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: bold;
}
QLabel#BridgePillOff {
    background-color: #3a2e22;
    color: #f4b767;
    border: 1px solid #6b5231;
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: bold;
}
QLabel#StatusBanner {
    background-color: #1a1d22;
    border: 1px solid #363c46;
    border-radius: 5px;
    padding: 6px 8px;
    color: #d9e2ec;
    font-size: 11px;
}
QProgressBar#StepProgress {
    background-color: #181a1f;
    border: 1px solid #343942;
    border-radius: 4px;
    height: 8px;
    text-align: center;
}
QProgressBar#StepProgress::chunk {
    background-color: #7ec82a;
    border-radius: 3px;
}
QPushButton {
    background-color: #343942;
    color: #e8edf4;
    border: 1px solid #484f5c;
    border-radius: 5px;
    padding: 6px 10px;
    font-size: 11px;
}
QPushButton:hover {
    background-color: #414854;
    border-color: #5b6575;
}
QPushButton:pressed {
    background-color: #2d323a;
}
QPushButton:disabled {
    background-color: #262930;
    color: #6b7280;
    border-color: #32363f;
}
QPushButton#PrimaryBtn {
    background-color: #79c226;
    color: #111809;
    border: 1px solid #93dc3f;
    font-weight: bold;
}
QPushButton#PrimaryBtn:hover {
    background-color: #8ad334;
}
QPushButton#PrimaryBtn:disabled {
    background-color: #384a26;
    color: #82946d;
    border-color: #465b30;
}
QPushButton#DangerBtn {
    background-color: #592b2b;
    color: #ffd7d7;
    border: 1px solid #8a3f3f;
}
QPushButton#DangerBtn:hover {
    background-color: #733636;
}
QPushButton#AccentBtn {
    background-color: #2c4a70;
    color: #eef5ff;
    border: 1px solid #446fa6;
    font-weight: bold;
}
QPushButton#AccentBtn:hover {
    background-color: #375c8a;
}
QTabWidget::pane {
    border: 1px solid #363c46;
    border-radius: 5px;
    background-color: #202328;
    top: -1px;
}
QTabBar::tab {
    background-color: #292d34;
    color: #9aa5b5;
    border: 1px solid #363c46;
    border-bottom: none;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    padding: 5px 10px;
    margin-right: 2px;
    font-size: 11px;
}
QTabBar::tab:selected {
    background-color: #365278;
    color: #ffffff;
    font-weight: bold;
}
QTabBar::tab:hover:!selected {
    background-color: #323740;
    color: #e6ebf2;
}
QListWidget, QPlainTextEdit, QLineEdit, QComboBox {
    background-color: #181b20;
    color: #e6ebf2;
    border: 1px solid #363c46;
    border-radius: 4px;
}
QListWidget::item {
    padding: 3px 6px;
    border-radius: 3px;
}
QComboBox, QLineEdit {
    padding: 4px 6px;
}
QToolButton#LipToggle {
    background-color: transparent;
    color: #a9d966;
    border: none;
    font-weight: bold;
    text-align: left;
    padding: 2px 0;
}
"""


def jobs_dir():
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local).joinpath(*IC8_JOBS_PARTS)


def _read_text(path, limit=4000):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()[:limit]
    except OSError:
        return ""


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return {}


def _pid_running(pid):
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name != "nt":
        return True
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            if not (k32.GetExitCodeProcess(h, ctypes.byref(code)) and code.value == 259):
                return False
            buf = ctypes.create_unicode_buffer(520)
            size = ctypes.c_ulong(len(buf))
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return Path(buf.value).name.casefold() == "iclone.exe"
            return True
        finally:
            k32.CloseHandle(h)
    except Exception:
        return True


def watcher_status():
    """Inspect iClone watcher/autostart status without modifying any files."""
    jdir = jobs_dir()
    run_dir = jdir / "run"
    alive = _read_text(run_dir / "watcher.alive", 120)
    autostart = _read_text(jdir / "mcp_autostart_status.txt", 300)
    try:
        pending = sorted(p.name for p in run_dir.glob("*.py"))
    except OSError:
        pending = []
    m = re.search(r":(\d+)$", alive)
    pid_alive = _pid_running(int(m.group(1))) if m else bool(alive)
    return {
        "jobs_dir": str(jdir),
        "watcher_alive": alive,
        "watcher_pid_alive": pid_alive,
        "watcher_ready": bool(alive) and pid_alive and not pending,
        "autostart_status": autostart,
        "pending_jobs": pending[:10],
        "pending_count": len(pending),
    }


def read_live_state():
    """Return the latest iClone Story Pipeline panel state snapshot if available."""
    return _read_json(jobs_dir() / "story_panel_state.json")


def capabilities_manifest(repo=None):
    """Return machine-readable plugin capabilities and live bridge status for AI clients."""
    root = str(repo or repo_dir())
    return {
        "plugin": {
            "name": MENU,
            "bridge_name": "iCloneStoryBridge",
            "version": PLUGIN_VERSION,
            "panel_file": "mcp_server/openplugin/story_panel.py",
            "loader_file": "mcp_server/openplugin/main.py",
            "reload_file": "mcp_server/openplugin/reload_panel.py",
            "watcher_file": "scripts/ic8_watch.py",
            "mcp_server_file": "mcp_server/server.py",
            "repo_root": root,
        },
        "how_ai_uses_plugin": (
            "Read the live scene and workflow_standard, not legacy Preview counters. "
            "The panel has read-only standards and individual native iClone tools; it does not "
            "start Ai-iclone, choose a Preview part, move a queue, or sign off checks."
        ),
        "capabilities": list(CAPABILITY_SPECS),
        "mcp_tools": ["plugin_capabilities","skill_info","central_work_standard","rgb_mocap","scene_command","snap_current"],
        "workflow_standard": [dict(row, number=i, status="not_verified",
                                   checks=list(STANDARD_CHECKS[i - 1]))
                              for i, row in enumerate(STANDARD_GROUPS, 1)],
        "workflow_source_docs": [{"label": title, "project_relative_path": path}
                                 for title, path in STANDARD_SOURCE_DOCS],
        "guardrails": [
            "Save .iProject only through the visible iClone File > Save Project / Save Project As menu (never via script/shortcut).",
            "Start with this part's script and plan; follow the evidence in workflow_standard without relying on Preview.",
            "Render video only after explicit user approval of the exact scene, part and destination; 1920x1080 MP4 at 60 fps with clean audio.",
            "Never write to {DRIVE} (Google Drive) except publishing verified finished videos.",
        ],
        "watcher": watcher_status(),
        "live_state": read_live_state(),
    }


def write_capabilities_manifest(repo=None):
    """Persist the capability manifest into ic8_jobs so external tools/AI can inspect it."""
    jdir = jobs_dir()
    jdir.mkdir(parents=True, exist_ok=True)
    target = jdir / "story_panel_capabilities.json"
    data = capabilities_manifest(repo)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def format_capabilities_text(manifest):
    """Build a concise Thai+technical summary for the plugin's AI guide tab and clipboard."""
    plugin = manifest.get("plugin", {})
    watcher = manifest.get("watcher", {})
    live = manifest.get("live_state", {})
    lines = [
        f"=== {plugin.get('name', MENU)} v{plugin.get('version', PLUGIN_VERSION)} ===",
        f"Watcher: {'พร้อม (' + watcher.get('watcher_alive', '') + ')' if watcher.get('watcher_ready') else ('ยังไม่เชื่อม (iClone ปิดอยู่)' if watcher.get('watcher_alive') and not watcher.get('watcher_pid_alive') else 'ยังไม่เชื่อม / มีคิวค้าง')}",
        f"คิวงานค้าง: {watcher.get('pending_count', 0)} ไฟล์",
    ]
    if live:
        lines.append(
            f"ฉากสดใน iClone: {live.get('iclone_window_title') or '-'} | "
            f"กล้อง: {live.get('active_camera') or '-'} | "
            f"ตัวละคร: {len(live.get('avatars') or ())} ตัว"
        )
        context = live.get("workflow_context") or {}
        if context.get("detail"):
            lines.append("ชื่อฉากเทียบกับสเปก: " + context["detail"])
        if context.get("scene_modified"):
            lines.append("ฉากสดมีงานที่ยังไม่ได้บันทึก")
        lines.append("เวลาที่อ่านฉากสด: " + (live.get("updated_at") or "ไม่ทราบ"))
    lines.extend(["", "--- ลำดับงาน: ข้อกำหนด ไม่ใช่ผลที่ตรวจผ่าน ---"])
    for row in manifest.get("workflow_standard", ()):
        lines.append(f"{row['number']}. {row['label']}: {row['standard']}")
        lines.append("   หลักฐาน: " + row["evidence"])
    lines.extend(["", "--- สิ่งที่ปลั๊กอินทำได้ ---"])
    for idx, cap in enumerate(manifest.get("capabilities", ()), 1):
        lines.append(f"{idx}. [{cap['category']}] {cap['title']}")
        lines.append(f"   • หน้าที่: {cap['description']}")
        lines.append(f"   • สำหรับ AI: {cap['ai_usage']}")
    lines.extend([
        "",
        "--- MCP Tools ที่ AI เรียกได้ ---",
        ", ".join(manifest.get("mcp_tools", ())),
        "",
        "--- กฎความปลอดภัย ---",
    ])
    lines.extend(f"- {rule}" for rule in manifest.get("guardrails", ()))
    return "\n".join(lines)


def render_profile(options):
    """Read the live export settings. Project/Timeline FPS is separate."""
    common = options.kCommon
    raw_fps=common.kFps
    if hasattr(raw_fps,"TickPerFrame"):
        output_fps=Fraction(6000,int(raw_fps.TickPerFrame()))
    else:
        # Native iClone builds expose either an RFps object or a numeric FPS string.
        value=re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:fps)?\s*",str(raw_fps),re.I)
        if not value:raise ValueError("Unknown native Render FPS: "+str(raw_fps))
        output_fps=Fraction(value.group(1))
    actual = (int(common.nOutputSizeWidth), int(common.nOutputSizeHeight),output_fps)
    if actual != (1920, 1080, 60):
        raise ValueError("ค่าที่จะส่งออกคือ %d×%d / %g fps: ตั้ง Render Video เป็น 1920×1080 / 60 fps ก่อน"
                         % (actual[0], actual[1], float(actual[2])))
    return actual


def prepare_render_preset(gl,window,W):
    """Use the verified existing native Render controls; never reduce output quality.
    Called only after the exact live project/timeline/destination were checked.
    """
    options=gl.GetRenderExportVideoParameter()
    if options.bAlphaOnly:raise RuntimeError("Disable alpha-only export")
    try:
        render_profile(options)
        if str(options.strFormat).strip().lower().lstrip(".") in ("mp4","h.264","h264","mpeg-4"):
            return options
    except ValueError:
        pass
    if not any(x.objectName()=="qtVideoFormatComboBox" and x.isVisible() for x in window.findChildren(W.QComboBox)):
        video=[x for x in window.findChildren(W.QRadioButton) if x.isVisible() and x.text().strip().replace("&","")=="Video"]
        if len(video)==1 and not video[0].isChecked():
            video[0].click()
            W.QApplication.processEvents()
    controls=[]
    for name,value in (("qtVideoFormatComboBox","MP4"),
                       ("qtFrameSizeComboBox","HD 1080p (1920x1080)"),("qtFpsComboBox","60")):
        matches=[x for x in window.findChildren(W.QComboBox) if x.objectName()==name and x.isVisible()]
        if name=="qtFpsComboBox" and len(matches)>1:
            matches=[x for x in matches if x.findText("120")<0]
        if len(matches)!=1 or matches[0].findText(value)<0:
            raise RuntimeError("Render preset controls unavailable: "+name+"; candidates "+str([(x.objectName(),x.currentText(),[x.itemText(i) for i in range(min(x.count(),12))]) for x in window.findChildren(W.QComboBox) if x.isVisible() and ("fps" in x.objectName().lower() or x.currentText().strip() in ("24","25","30","60"))]))
        controls.append((matches[0],value))
    # Set the dependent controls in order, resolving the exact current item after each update.
    for widget,value in controls:
        index=widget.findText(value)
        if index<0:raise RuntimeError("Render preset value unavailable: "+value)
        if widget.currentIndex()!=index:widget.setCurrentIndex(index)
        W.QApplication.processEvents()
    options=gl.GetRenderExportVideoParameter()
    render_profile(options)
    if options.bAlphaOnly or str(options.strFormat).strip().lower().lstrip(".") not in ("mp4","h.264","h264","mpeg-4"):
        raise RuntimeError("Native MP4 preset did not apply")
    return options


def check_render_metadata(data, width, height, fps, frames):
    """Reject incomplete/mismatched MP4s without calling a second renderer."""
    streams = data.get("streams", [])
    v = next((x for x in streams if x.get("codec_type") == "video"), {})
    a = next((x for x in streams if x.get("codec_type") == "audio"), {})
    if not a:
        raise ValueError("ไฟล์ไม่มีแทร็กเสียง")
    if (v.get("width"), v.get("height")) != (width, height):
        raise ValueError("ขนาดภาพไม่ตรง")
    if Fraction(v.get("avg_frame_rate") or "0") != fps:
        raise ValueError("FPS ใน MP4 ไม่ตรง")
    if abs(int(v.get("nb_frames") or 0) - frames) > 1:
        raise ValueError("จำนวนเฟรมใน MP4 ไม่ตรง")
    if abs(float(a.get("duration") or 0) - float(frames / fps)) > .10:
        raise ValueError("ความยาวเสียงไม่ตรงช่วงส่งออก")


def native_scene_context(repo, raw_title):
    """Match only an observed filename against static specs; never consult the Preview queue."""
    raw_title = str(raw_title or "").strip()
    live_file = re.sub(r"^iClone(?:\s+\d+)?\s*[-–—]\s*", "", raw_title.rstrip("*").strip(),
                       flags=re.I)
    live_file = PureWindowsPath(live_file).name if live_file.lower().endswith(".iproject") else ""
    result = {
        "story_key": "",
        "part_number": "",
        "planned_parts": None,
        "scene_modified": raw_title.endswith("*"),
        "scene_file_title": live_file,
        "alignment": "unknown",
        "detail": "ยังไม่พบชื่อฉากที่ตรงกับไฟล์ในสเปกของโปรเจกต์",
    }
    if not live_file:
        return result
    target_matches, source_matches = [], []
    for path in (Path(repo) / "parts").glob("*.json"):
        spec = _read_json(path)
        if not isinstance(spec, dict):
            continue
        story, part = str(spec.get("story") or ""), str(spec.get("part") or "")
        if not story or not re.fullmatch(r"\d+(?:\.\d+)*", part) or path.stem != f"{story}_{part}":
            continue
        target = PureWindowsPath(str(spec.get("project") or "")).name
        source = PureWindowsPath(str(spec.get("from") or "")).name
        if not target:
            continue
        item = (story, part, target)
        if live_file.casefold() == target.casefold():
            target_matches.append(item)
        elif live_file.casefold() == source.casefold():
            source_matches.append(item)
    # Ambiguity doesn't inherit the most recent Preview selection.
    matches = target_matches or source_matches
    if len(matches) == 1:
        story, part, target = matches[0]
        manifest = _read_json(Path(repo) / "stories" / f"{story}.json") if Path(story).name == story else None
        planned = manifest.get("parts") if isinstance(manifest, dict) else None
        part_ids = {str(row.get("n")) for row in planned if isinstance(row, dict)
                    and re.fullmatch(r"\d+(?:\.\d+)*", str(row.get("n")))} if isinstance(planned, list) else set()
        result.update(story_key=story, part_number=part, expected_project_name=target,
                      planned_parts=len(part_ids) if part in part_ids else None)
        if target_matches:
            result.update(alignment="part_title_matches",
                          detail="ชื่อไฟล์ตรงกับสเปกท่อนนี้ แต่ยังไม่ได้ยืนยันไฟล์และผลตรวจ")
        else:
            result.update(alignment="source_scene_only",
                          detail=f"นี่คือฉากต้นทาง ไม่ใช่ไฟล์ {target} ของท่อนนี้")
    elif len(matches) > 1:
        result.update(alignment="ambiguous", candidate_count=len(matches),
                      detail="ชื่อฉากตรงกับหลายสเปก ต้องยืนยันเรื่องและท่อนจากไฟล์จริง")
    return result


def repo_dir():
    try:
        return json.load(open(jobs_dir() / "paths.json", encoding="utf-8"))["REPO"]
    except Exception:
        return os.environ.get("IC_REPO", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def quick_cut_spans(cuts, last):
    """Inclusive actual Switch spans, with no scene writes."""
    rows=[(str(n),int(f)) for n,f in cuts]
    if not rows or rows[0][1]!=0 or last<0:
        raise ValueError("Switch ต้องเริ่มที่เฟรม 0")
    if any(not n for n,f in rows) or any(b[1]<=a[1] for a,b in zip(rows,rows[1:])) or rows[-1][1]>last:
        raise ValueError("จุดตัด Switch ไม่ถูกต้อง")
    return [(n,f,rows[i+1][1]-1 if i+1<len(rows) else last) for i,(n,f) in enumerate(rows)]


def quick_depth(cam_pos, q, point):
    x,y,z,w=q
    forward=(-2*(x*z+y*w),-2*(y*z-x*w),-(1-2*(x*x+y*y)))
    return sum((a-b)*v for a,b,v in zip(point,cam_pos,forward))


def quick_focus_values(depths, face=True):
    ds=[float(v) for v in depths]
    if not ds or any(not math.isfinite(v) or v<=1 for v in ds):
        raise ValueError("ตัวแบบไม่อยู่ด้านหน้ากล้อง")
    return ((min(ds)+max(ds))/2,max(65.0 if face else 24.0,max(ds)-min(ds)+(36.0 if face else 16.0)))


def body_motion_file_route(shot, actor):
    return any(x.get("actor")==actor and x.get("body_mode")=="motion" and x.get("travel") is True
               for x in shot.get("acting",()))


def import_body_motion(R,S,path,t,actor,file_route):
    if not file_route:return R.RFileIO.LoadMotion(path,t,actor)
    selected=list(S.GetSelectedObjects())
    try:
        S.ClearSelectObjects();S.SelectObject(actor)
        if [str(x.GetID()) for x in S.GetSelectedObjects()]!=[str(actor.GetID())]:
            raise RuntimeError("File import requires the exact planned actor")
        return R.RFileIO.LoadFile(path)
    finally:
        S.ClearSelectObjects()
        for obj in selected:S.SelectObject(obj)


def quick_motion_plan(rows, lo, hi, raw):
    """Refuse any load that can overwrite outside the exact shot."""
    if raw<1 or hi<lo:raise ValueError("ช่วงโมชั่นไม่ถูกต้อง")
    length=hi-lo+1
    if raw/length<.85:raise ValueError("โมชั่นสั้นเกินไปสำหรับช็อตนี้ ไม่ยืดจนผิดธรรมชาติ")
    for start,end,name in rows:
        if start<hi+1 and end>lo and (start<lo-.01 or end>hi+1+.01):
            raise ValueError("คลิปเดิมคร่อมช็อต ห้ามทับช็อตข้างเคียง")
        if start>=hi+1 and start<lo+raw-.01:
            raise ValueError("ไฟล์โมชั่นยาวไปทับคลิปถัดไป ต้องตัดช่วงก่อนนำเข้า")
    return min(raw,length)/length


def quick_light_pose(camera,target):
    dx,dy=camera[0]-target[0],camera[1]-target[1]
    n=math.hypot(dx,dy)
    if n<1:raise ValueError("ระยะกล้องกับตัวแบบไม่ถูกต้อง")
    angle=math.radians(10);x,y=dx/n,dy/n
    u=x*math.cos(angle)-y*math.sin(angle);v=x*math.sin(angle)+y*math.cos(angle)
    pos=(target[0]+u*200,target[1]+v*200,target[2]+45)
    dx,dy,dz=[target[i]-pos[i] for i in range(3)]
    g=math.atan2(-dx,dy)/2;e=(math.pi/2+math.atan2(dz,math.hypot(dx,dy)))/2
    return pos,(math.cos(g)*math.sin(e),math.sin(g)*math.sin(e),math.sin(g)*math.cos(e),math.cos(g)*math.cos(e))


# ---------------- Qt / iClone part (only runs inside iClone) ----------------
_PANEL = None


def _qt():
    from PySide2 import QtCore, QtGui, QtWidgets
    return QtCore, QtGui, QtWidgets








class Panel(object):
    def __init__(self, reload_fn=None):
        import RLPy
        from shiboken2 import wrapInstance
        QtCore, QtGui, QtWidgets = _qt()
        self.QtCore, self.QtGui, self.QtWidgets = QtCore, QtGui, QtWidgets
        self.repo = repo_dir()
        self.reload_fn = reload_fn
        self.proc = None

        self.rl_dock = RLPy.RUi.CreateRDockWidget()
        self.rl_dock.SetWindowTitle(MENU)
        self.dock = wrapInstance(int(self.rl_dock.GetWindow()), QtWidgets.QDockWidget)
        self.dock.setMinimumWidth(295)

        root = QtWidgets.QWidget()
        root.setObjectName("StoryPanelRoot")
        root.setStyleSheet(PANEL_QSS)
        lay = QtWidgets.QVBoxLayout(root)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        self._build_header(lay, QtWidgets, QtCore)

        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._build_workflow_tab(QtWidgets), "ลำดับงาน")
        self.tabs.addTab(self._build_tools_tab(QtWidgets), "เครื่องมือ")
        self.tabs.addTab(self._build_ai_tab(QtWidgets), "ข้อมูลสำหรับ AI")
        lay.addWidget(self.tabs, 1)

        self.state = QtWidgets.QLabel("พร้อมใช้งาน")
        self.state.setObjectName("StatusBanner")
        self.state.setWordWrap(True)
        lay.addWidget(self.state)

        self.dock.setWidget(root)
        self._dock_in_sidebar(RLPy, wrapInstance)
        self._command_bridge=None
        self._command_bridge_error=""
        try:
            import importlib
            import story_command_bridge
            story_command_bridge=importlib.reload(story_command_bridge)
            self._command_bridge=story_command_bridge.NativeBridge(self)
        except Exception as err:
            self._command_bridge_error=str(err)

        self._publish_live_state()
        try:
            write_capabilities_manifest(self.repo)
        except OSError:
            pass
        self._refresh_bridge_info()

        self.timer = QtCore.QTimer(self.dock)
        self.timer.timeout.connect(self._tick)
        self.timer.start(2000)

    def _build_header(self, lay, W, QtCore):
        card = W.QFrame()
        card.setObjectName("HeaderCard")
        box = W.QVBoxLayout(card)
        box.setContentsMargins(10, 8, 10, 8)
        box.setSpacing(5)

        top = W.QHBoxLayout()
        top.setSpacing(6)
        self.head = W.QLabel("Story Pipeline")
        self.head.setObjectName("StoryTitle")
        self.head.setWordWrap(True)
        top.addWidget(self.head, 1)

        self.bridge_badge = W.QLabel("Bridge")
        self.bridge_badge.setObjectName("BridgePillOff")
        self.bridge_badge.setAlignment(QtCore.Qt.AlignCenter)
        top.addWidget(self.bridge_badge, 0, QtCore.Qt.AlignTop)
        box.addLayout(top)

        self.live_label = W.QLabel("ฉากใน iClone: กำลังอ่าน…")
        self.live_label.setObjectName("NextLabel")
        self.live_label.setWordWrap(True)
        box.addWidget(self.live_label)

        self.workflow_alignment = W.QLabel("กำลังเทียบชื่อฉากกับสเปกในโปรเจกต์")
        self.workflow_alignment.setWordWrap(True)
        box.addWidget(self.workflow_alignment)

        row = W.QHBoxLayout()
        self._button(row, "↻ อ่านฉากใหม่", self.refresh, "อ่านฉากจริงเท่านั้น ไม่เปิดหรือบันทึกไฟล์")
        self._button(row, "เครื่องมือ", lambda: self.tabs.setCurrentIndex(1),
                     "ไปที่เครื่องมือเสียง กล้อง บทพูด และส่งออก", "PrimaryBtn")
        box.addLayout(row)

        lay.addWidget(card)

    def _build_workflow_tab(self, W):
        tab = W.QWidget()
        lay = W.QVBoxLayout(tab)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        intro = W.QLabel("ขั้นตอนของแต่ละท่อน: 1–9\nกดเลขเพื่อดูวิธีทำและเกณฑ์ผ่าน ไม่ได้สั่งรันงาน")
        intro.setWordWrap(True)
        intro.setObjectName("NextLabel")
        lay.addWidget(intro)

        self.steps = W.QListWidget()
        self.steps.setMinimumHeight(140)
        for number, stage in enumerate(STANDARD_GROUPS, 1):
            self.steps.addItem(f"{number}. {stage['label']}")
        lay.addWidget(self.steps, 3)

        self.standard_detail = W.QLabel()
        self.standard_detail.setWordWrap(True)
        lay.addWidget(self.standard_detail)
        standards_row = W.QHBoxLayout()
        self._button(standards_row, "เกณฑ์ละเอียด / คู่มือเดิม",
                     lambda: self._open_standard_reference(W),
                     "เปิดเกณฑ์และคู่มือแบบอ่านอย่างเดียว ไม่รัน Preview ไม่แก้ฉาก")
        self._button(standards_row, "บันทึกตรวจงาน", self.open_part_review,
                     "อ่านบันทึกรายท่อนและผลตรวจจากตาราง ไม่แก้ฉาก")
        lay.addLayout(standards_row)
        nav = W.QHBoxLayout()
        self.standard_prev = self._button(nav, "‹ ดูข้อก่อน", lambda: self._browse_standard(-1),
                                          "เปิดคำอธิบายข้อก่อนหน้า ไม่รันงาน")
        self.standard_position = W.QLabel()
        nav.addWidget(self.standard_position)
        self.standard_next = self._button(nav, "ดูข้อถัดไป ›", lambda: self._browse_standard(1),
                                          "เปิดคำอธิบายข้อถัดไป ไม่รันงาน", "PrimaryBtn")
        lay.addLayout(nav)
        self.steps.currentRowChanged.connect(self._show_standard_row)
        self.steps.setCurrentRow(0)

        self.log_toggle = W.QToolButton()
        self.log_toggle.setText("รายละเอียดการทำงาน")
        self.log_toggle.setCheckable(True)
        lay.addWidget(self.log_toggle)

        self.log = W.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(3000)
        self.log.setStyleSheet("font-family:Consolas,'Leelawadee UI'; font-size:11px;")
        lay.addWidget(self.log, 2)
        self.log.hide()
        self.log_toggle.toggled.connect(self.log.setVisible)
        return tab

    def open_part_review(self):
        """Open a verified-structure, read-only record. Does not touch the live project."""
        from part_review import HEADERS, read, row_cells
        W = self.QtWidgets
        old = getattr(self, "_part_review_dialog", None)
        if old is not None and old.isVisible():
            old.raise_()
            return
        root = Path(repo_dir()) / "deliverables"
        dialog = W.QDialog(self.dock)
        dialog.setWindowTitle("Story Pipeline · บันทึกตรวจงานรายท่อน")
        dialog.resize(1110, 650)
        dialog.setAttribute(self.QtCore.Qt.WA_DeleteOnClose, False)
        layout = W.QVBoxLayout(dialog)
        choose = W.QComboBox(dialog)
        layout.addWidget(choose)
        title = W.QLabel(dialog)
        title.setWordWrap(True)
        layout.addWidget(title)
        table = W.QTableWidget(dialog)
        table.setColumnCount(len(HEADERS))
        table.setHorizontalHeaderLabels(HEADERS)
        table.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        table.verticalHeader().hide()
        for i, width in enumerate((125, 220, 205, 100, 110, 300, 240, 260, 270, 230)):
            table.setColumnWidth(i, width)
        layout.addWidget(table, 1)
        list_files = sorted(root.glob("*/**/*_บันทึกตรวจงาน.json"))
        for f in list_files:
            choose.addItem(str(f.relative_to(root)), str(f))
        def fill():
            table.setRowCount(0)
            if choose.currentIndex() < 0:
                title.setText("ยังไม่มีบันทึกในโปรเจกต์นี้")
                return
            try:
                doc = read(choose.currentData())
            except (OSError, ValueError, TypeError, KeyError) as exc:
                title.setText("อ่านบันทึกไม่ได้: " + str(exc))
                return
            title.setText(f'{doc["story"]} · ท่อน {doc["part"]} · {doc["fps"]} fps | ใส่แล้ว ≠ ตรวจผ่าน')
            table.setRowCount(len(doc["rows"]))
            for i, entry in enumerate(doc["rows"]):
                for j, value in enumerate(row_cells(entry, doc["fps"])):
                    item = W.QTableWidgetItem(str(value))
                    item.setToolTip(str(value))
                    table.setItem(i, j, item)
            table.resizeRowsToContents()
        choose.currentIndexChanged.connect(lambda _index: fill())
        buttons = W.QHBoxLayout()
        self._button(buttons, "อ่านบันทึกล่าสุด", fill, "อ่าน JSON ที่เลือกใหม่ ไม่แก้ฉาก")
        self._button(buttons, "ปิด", dialog.close, "ปิดตาราง")
        layout.addLayout(buttons)
        fill()
        self._part_review_dialog = dialog
        dialog.show()

    def _open_standard_reference(self, W):
        """View checklists and the original documents without invoking them."""
        dialog = W.QDialog(self.steps.window())
        dialog.setWindowTitle("Story Pipeline • เกณฑ์งานและคู่มือเดิม")
        dialog.resize(720, 570)
        lay = W.QVBoxLayout(dialog)
        title = W.QLabel("อ่านเกณฑ์เท่านั้น • ไม่รัน Preview ไม่แก้ฉากและไม่รับรองว่าผ่าน")
        title.setWordWrap(True)
        lay.addWidget(title)
        choose = W.QComboBox()
        choose.addItems([f"{i}. {row['label']}" for i, row in enumerate(STANDARD_GROUPS, 1)])
        choose.addItems([title for title, _ in STANDARD_SOURCE_DOCS])
        lay.addWidget(choose)
        body = W.QPlainTextEdit()
        body.setReadOnly(True)
        lay.addWidget(body, 1)

        def show(index):
            if index < 0:
                return
            if index < len(STANDARD_GROUPS):
                row = STANDARD_GROUPS[index]
                items = "\n\n".join(f"{n}. {entry}" for n, entry in
                                    enumerate(STANDARD_CHECKS[index], 1))
                body.setPlainText(f"{row['label']}\n\n{items}\n\nหลักฐาน: {row['evidence']}")
                return
            _, relative = STANDARD_SOURCE_DOCS[index - len(STANDARD_GROUPS)]
            try:
                content = (Path(repo_dir()) / relative).read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError):
                content = "ไม่พบหรืออ่านคู่มือจากโปรเจกต์นี้ไม่ได้"
            body.setPlainText("เอกสารอ้างอิง: คำสั่งเรียก AI Preview แบบเก่าไม่ใช้แล้ว\n\n" + content)

        choose.currentIndexChanged.connect(show)
        index = max(0, self.steps.currentRow())
        choose.setCurrentIndex(index)
        show(index)
        dialog.exec_()

    def _browse_standard(self, delta):
        current = self.steps.currentRow()
        target = current + delta
        if 0 <= target < len(STANDARD_GROUPS):
            self.steps.setCurrentRow(target)

    def _show_standard_row(self, index):
        if 0 <= index < len(STANDARD_GROUPS):
            row = STANDARD_GROUPS[index]
            self.standard_position.setText(f"{index + 1} / {len(STANDARD_GROUPS)}")
            self.standard_prev.setEnabled(index > 0)
            self.standard_next.setEnabled(index < len(STANDARD_GROUPS) - 1)
            self.standard_detail.setText(f"{index + 1}. {row['label']}\nทำอะไร: {row['standard']}\n\nผ่านเมื่อ: {row['evidence']}")

    def _build_tools_tab(self, W):
        scroll = W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(W.QFrame.NoFrame)

        body = W.QWidget()
        lay = W.QVBoxLayout(body)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        # Quick controls use actual Switch cuts and the existing canonical part spec.
        g_quick=self._card(W,"ทำงานเร็วตามช็อต")
        ql=W.QVBoxLayout(g_quick)
        self.quick_shots=W.QComboBox()
        self.quick_shots.setObjectName("StoryQuickShots")
        ql.addWidget(self.quick_shots)
        r=W.QHBoxLayout()
        self._button(r,"◀",lambda:self.quick_jump("previous"),"ไปกลางช็อตก่อนหน้า")
        self._button(r,"ต้น",lambda:self.quick_jump("start"),"ต้นช็อต")
        self._button(r,"กลาง",lambda:self.quick_jump("middle"),"กลางช็อต")
        self._button(r,"ท้าย",lambda:self.quick_jump("end"),"ท้ายช็อต")
        self._button(r,"▶",lambda:self.quick_jump("next"),"ไปกลางช็อตถัดไป")
        ql.addLayout(r)
        self.quick_detail=W.QLabel("เปิดโปรเจกต์แล้วกดรีเฟรชช็อต")
        self.quick_detail.setWordWrap(True)
        ql.addWidget(self.quick_detail)
        self.quick_shots.currentIndexChanged.connect(self._quick_description)
        r=W.QHBoxLayout()
        self._button(r,"เลนส์ตามบอร์ด",self.quick_lens,"ใช้เลนส์ตามสเปกกับกล้องช็อตนี้เท่านั้น")
        self._button(r,"ล็อก DOF",self.quick_focus,"เลือกตัวแบบในฉากก่อน หรือใช้ใบหน้าที่กำหนดในบอร์ด; เปิดเบลอฉากหลัง")
        ql.addLayout(r)
        r=W.QHBoxLayout()
        self._button(r,"ไฟเติมหน้า",self.quick_fill,"ปรับไฟเติมของช็อตเดียว ไม่เพิ่มไฟซ้ำหรือเปลี่ยนไฟหลัก")
        self._button(r,"ดู Switch",self.quick_switch_view,"กลับมาดูกล้องตามจุดตัดเดิม")
        ql.addLayout(r)
        r=W.QHBoxLayout()
        self._button(r,"ใส่โมชั่น",self.quick_motion,"เลือกตัวละครและไฟล์ iMotion/rlMotion; ป้องกันทับช็อตอื่น")
        self._button(r,"รีเฟรชช็อต",self._refresh_quick_tools,"อ่าน Switch จริงโดยไม่เล่นทั้งท่อน")
        ql.addLayout(r)
        r=W.QHBoxLayout()
        self._button(r,"เซฟไฟล์หลัก",self.quick_save,"เรียก File > Save Project และตรวจผล; ไม่สร้างสำเนา","PrimaryBtn")
        self._button(r,"เซฟ + เรนเดอร์",self.quick_save_render,"เซฟไฟล์เดิม แล้วใช้ขั้นอนุมัติและตรวจส่งงานเดิม","AccentBtn")
        ql.addLayout(r)
        r=W.QHBoxLayout()
        self._button(r,"วิดีโอ → โมชั่น",self.quick_rgb_open,"เปิด RGB MoCap ตัวเดิมสำหรับจับโมชั่นจากวิดีโอ")
        self._button(r,"โมเดล RGB",lambda:self.quick_rgb_open("models"),"เปิดโฟลเดอร์โมเดลของ RGB MoCap")
        ql.addLayout(r)
        lay.addWidget(g_quick)

        # Audio input and final export are distinct tasks.
        g_audio = self._card(W, "เสียง")
        al = W.QVBoxLayout(g_audio)
        al.setSpacing(5)
        r_aud = W.QHBoxLayout()
        self.b_sound = self._button(r_aud, "🔊 ตรวจเสียง", self.inspect_sound,
                                    "อ่าน Project Sound และเสียงตัวละคร (ไม่อัปเดตไทม์ไลน์)")
        self.b_import_sound = self._button(r_aud, "📥 นำเข้า Sound", self.import_project_sound,
                                           "เลือก WAV สำหรับ Project > Sound ที่เฟรมแรก")
        al.addLayout(r_aud)
        lay.addWidget(g_audio)

        # Card 2: Camera & Stage
        g_stage = self._card(W, "กล้องและจัดวางในฉาก")
        sl = W.QVBoxLayout(g_stage)
        sl.setSpacing(5)
        self.scene_summary = W.QLabel("ฉาก: - | กล้อง: -")
        self.scene_summary.setObjectName("NextLabel")
        self.scene_summary.setWordWrap(True)
        sl.addWidget(self.scene_summary)

        r_cam = W.QHBoxLayout()
        self.b_camera = self._button(r_cam, "📷 เลือกกล้อง", self.camera_tools,
                                     "สลับกล้องใน iClone เพื่อตรวจภาพ โดยไม่แก้จุดตัด Switcher")
        self.b_home = self._button(r_cam, "🎯 จับ Home", self.frame_object_home,
                                   "จับเฟรมตัวละคร/พร็อพด้วย Home และสร้างกล้องทดลองได้")
        sl.addLayout(r_cam)

        r_tr = W.QHBoxLayout()
        self.b_transform = self._button(r_tr, "✥ ย้าย / ย่อ–ขยาย (X,Y,Z)", self.transform_scene_object,
                                        "แก้ไขพิกัดเป็นซม. และย่อ–ขยายพร็อพที่เฟรมปัจจุบัน")
        sl.addLayout(r_tr)
        lay.addWidget(g_stage)

        # Card 3: Thai Lip Sync
        g_lip = self._card(W, "บทพูด / ลิปซิงก์")
        ll = W.QVBoxLayout(g_lip)
        ll.setSpacing(4)
        self._build_lip_section(ll, W)
        lay.addWidget(g_lip)

        g_render = self._card(W, "ส่งออกวิดีโอ")
        rl = W.QHBoxLayout(g_render)
        self.b_render = self._button(rl, "🎬 เรนเดอร์ MP4 (1080p60)", self.render_live_video,
                                     "ใช้หลังผู้ใช้อนุมัติการเรนเดอร์แล้วเท่านั้น", "AccentBtn")
        lay.addWidget(g_render)
        lay.addStretch(1)
        scroll.setWidget(body)
        return scroll




    def _build_ai_tab(self, W):
        tab = W.QWidget()
        lay = W.QVBoxLayout(tab)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        self.ai_status_label = W.QLabel("กำลังอ่านสถานะ Bridge...")
        self.ai_status_label.setObjectName("NextLabel")
        self.ai_status_label.setWordWrap(True)
        lay.addWidget(self.ai_status_label)

        self.ai_caps_view = W.QPlainTextEdit()
        self.ai_caps_view.setReadOnly(True)
        self.ai_caps_view.setStyleSheet("font-family:Consolas,'Leelawadee UI'; font-size:11px;")
        lay.addWidget(self.ai_caps_view, 1)

        row = W.QHBoxLayout()
        row.setSpacing(5)
        self._button(row, "📋 คัดลอกสถานะให้ AI", self._copy_capabilities_for_ai,
                     "คัดลอกฉากที่เปิด มาตรฐานงาน และวิธีเรียกเครื่องมือ", "AccentBtn")
        self._button(row, "↻ อัปเดตข้อมูล", self._refresh_bridge_and_snapshot,
                     "ตรวจสถานะ watcher และเขียนไฟล์ manifest ล่าสุด")
        lay.addLayout(row)
        upkeep = W.QHBoxLayout()
        self.b_reload = self._button(upkeep, "โหลดปลั๊กอินใหม่", self._trigger_reload,
                                     "สำหรับดูแลปลั๊กอิน ไม่ใช่ปุ่มเริ่มท่อนใหม่")
        self.b_reload.setEnabled(callable(self.reload_fn))
        lay.addLayout(upkeep)
        return tab

    def _card(self, W, title):
        box = W.QGroupBox(title)
        box.setObjectName("StoryCard")
        return box

    def _dock_in_sidebar(self, RLPy, wrapInstance):
        """Dock next to the native Modify/Render tabs, rather than over the viewport."""
        W, Qt = self.QtWidgets, self.QtCore.Qt
        self.main_window = wrapInstance(int(RLPy.RUi.GetMainWindow()), W.QMainWindow)
        main = self.main_window
        for old in W.QApplication.allWidgets():
            if (isinstance(old, W.QDockWidget) and old != self.dock
                    and old.windowTitle().strip() == MENU):
                for clock in old.findChildren(self.QtCore.QTimer):
                    clock.stop()
                old.hide()
                if main.dockWidgetArea(old) != Qt.NoDockWidgetArea:
                    main.removeDockWidget(old)
        right = Qt.RightDockWidgetArea
        candidates = [d for d in main.findChildren(W.QDockWidget)
                      if d != self.dock and not d.isFloating() and main.dockWidgetArea(d) == right]

        def score(d):
            name = (d.objectName() + " " + d.windowTitle()).casefold()
            return (("modify" in name or "แก้ไข" in name), d.isVisible(), d.height())

        anchor = max(candidates, key=score, default=None)
        self.dock.setAllowedAreas(Qt.LeftDockWidgetArea | right)
        self.dock.setFeatures(W.QDockWidget.DockWidgetClosable | W.QDockWidget.DockWidgetMovable)
        self.dock.setObjectName("iCloneStoryPipelineDock")
        main.addDockWidget(right, self.dock)
        self.dock.setFloating(False)
        if anchor is not None:
            main.tabifyDockWidget(anchor, self.dock)
            self.dock.show()
            if anchor.isVisible():
                anchor.raise_()
        else:
            self.dock.hide()

    def show_sidebar(self):
        self.dock.show()
        self.dock.raise_()

    def open_overview(self):
        self.show_sidebar()
        self.tabs.setCurrentIndex(0)
        self.refresh()

    def _trigger_reload(self):
        if callable(self.reload_fn):
            self.reload_fn()

    def _build_lip_section(self, layout, W):
        self.lip_toggle = W.QToolButton()
        self.lip_toggle.setObjectName("LipToggle")
        self.lip_toggle.setText("▼ แสดงฟอร์มบทพูด / ลิปซิงก์")
        self.lip_toggle.setCheckable(True)
        self.lip_toggle.setChecked(True)
        layout.addWidget(self.lip_toggle)

        self.lip_box = W.QWidget()
        form = W.QVBoxLayout(self.lip_box)
        form.setContentsMargins(0, 2, 0, 0)
        form.setSpacing(5)

        actor_row = W.QHBoxLayout()
        self.lip_actor = W.QComboBox()
        actor_row.addWidget(self.lip_actor, 1)
        self._button(actor_row, "↻", self.refresh_lip_scene, "รีเฟรชรายชื่อตัวละครในฉาก")
        form.addLayout(actor_row)

        browse = W.QHBoxLayout()
        self.lip_audio = W.QLineEdit()
        self.lip_audio.setPlaceholderText("ไฟล์ WAV/MP3 เฉพาะประโยคพูด")
        self.lip_audio.setReadOnly(True)
        browse.addWidget(self.lip_audio, 1)
        self._button(browse, "เลือกเสียง", self._choose_lip_audio, "เลือก WAV หรือ MP3")
        form.addLayout(browse)

        self.lip_text = W.QPlainTextEdit()
        self.lip_text.setPlaceholderText("วางบทพูดภาษาไทยของตัวละคร")
        self.lip_text.setMaximumHeight(72)
        form.addWidget(self.lip_text)

        row = W.QHBoxLayout()
        self.b_thai_lip = self._button(row, "✨ ลิปซิงก์ไทย", self._start_thai_lip,
                                       "วิเคราะห์ WAV กับบทไทย แล้วลงคีย์ปากที่เฟรมปัจจุบัน ไม่เพิ่มเสียง", "PrimaryBtn")
        self._button(row, "🎛 AccuLips", self._open_lip, "จับคู่เสียงกับบท แล้วเปิดเครื่องมือ AccuLips ของ iClone")
        form.addLayout(row)

        layout.addWidget(self.lip_box)
        self.lip_toggle.toggled.connect(self._show_lip)

    def _show_lip(self, shown):
        self.lip_box.setVisible(shown)
        self.lip_toggle.setText(("▼ ซ่อนฟอร์มบทพูด / ลิปซิงก์" if shown else "▶ แสดงฟอร์มบทพูด / ลิปซิงก์"))
        if shown:
            self.refresh_lip_scene()

    def refresh_lip_scene(self):
        import RLPy
        title = self.main_window.windowTitle().rstrip(" *")
        names = tuple(a.GetName() for a in RLPy.RScene.GetAvatars())
        current = (title, names)
        previous = getattr(self, "_lip_scene", None)
        if current == previous:
            return
        self._lip_scene = current
        last = self.lip_actor.currentText()
        if previous is not None and previous[0] != title:
            self.lip_audio.clear()
            self.lip_text.clear()
            last = ""
        self.lip_actor.clear()
        self.lip_actor.addItems(names)
        if last and names.count(last) == 1:
            self.lip_actor.setCurrentText(last)
        self._update_scene_summary(title, names)

    def _update_scene_summary(self, title="", names=()):
        lbl = getattr(self, "scene_summary", None)
        if lbl is None:
            return
        cam_name = "-"
        try:
            import RLPy
            cam = RLPy.RScene.GetCurrentCamera()
            if cam is not None:
                cam_name = cam.GetName()
        except Exception:
            pass
        lbl.setText(f"ฉาก: {title or '-'} | กล้อง: {cam_name} | ตัวละคร: {len(names)} ตัว")

    def open_lip_section(self):
        self.show_sidebar()
        if hasattr(self, "tabs"):
            self.tabs.setCurrentIndex(1)
        self.lip_toggle.setChecked(True)
        self._show_lip(True)

    def open_capabilities_section(self):
        self.show_sidebar()
        if hasattr(self, "tabs"):
            self.tabs.setCurrentIndex(2)
        self._refresh_bridge_and_snapshot()

    def _refresh_bridge_info(self, update_caps_text=True):
        manifest = capabilities_manifest(self.repo)
        w = manifest["watcher"]
        badge = getattr(self, "bridge_badge", None)
        if badge is not None:
            if w["watcher_ready"]:
                badge.setText("● Bridge พร้อม")
                badge.setObjectName("BridgePillOn")
            else:
                badge.setText("○ Bridge รอ")
                badge.setObjectName("BridgePillOff")
            badge.style().unpolish(badge)
            badge.style().polish(badge)
        lbl = getattr(self, "ai_status_label", None)
        if lbl is not None:
            lbl.setText(
                f"Story Pipeline v{PLUGIN_VERSION} • Watcher: "
                f"{'พร้อม (' + w['watcher_alive'] + ')' if w['watcher_ready'] else 'ยังไม่เชื่อม'} • "
                f"คิวค้าง: {w['pending_count']}"
            )
        view = getattr(self, "ai_caps_view", None)
        if view is not None and update_caps_text:
            text = format_capabilities_text(manifest)
            if view.toPlainText() != text:
                view.setPlainText(text)

    def _refresh_bridge_and_snapshot(self):
        self._publish_live_state(force=True)
        try:
            write_capabilities_manifest(self.repo)
        except OSError:
            pass
        self._refresh_bridge_info()
        self._set_status("อัปเดตข้อมูล Bridge และความสามารถปลั๊กอินแล้ว")

    def _copy_capabilities_for_ai(self):
        self._publish_live_state(force=True)
        manifest = capabilities_manifest(self.repo)
        self.QtWidgets.QApplication.clipboard().setText(format_capabilities_text(manifest))
        self._set_status("คัดลอกสรุปความสามารถและสถานะปลั๊กอินให้ AI ลง Clipboard แล้ว")

    def _publish_live_state(self, force=False):
        """Write a small read-only runtime snapshot to ic8_jobs for MCP/AI discovery."""
        snap = {
            "plugin_version": PLUGIN_VERSION,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "iclone_window_title": "",
            "active_camera": "",
            "cameras": [],
            "avatars": [],
            "fps": None,
            "start_frame": None,
            "end_frame": None,
            "current_frame": None,
            "controller": "native_iclone_tools",
            "standard_is_read_only": True,
            "command_bridge":{"listening":getattr(self,"_command_bridge",None) is not None,
                "error":getattr(self,"_command_bridge_error",""),"protocol":1,"read_only":False,
                "edits":["camera_create","camera_set_keys","pose_set_keys","pose_adjust_keys","accupose_prepare"],"dry_run_default":True,
                "accupose_auto_apply":False,"pose_controls":True,"relative_pose_plan_token":True,
                "key_spacing_guard_seconds":getattr(getattr(self,"_command_bridge",None),"key_spacing_guard_seconds",None),
                "motion_import_fades_revision":MOTION_IMPORT_FADES_REVISION},
        }
        try:
            import RLPy
            if hasattr(self, "main_window") and self.main_window is not None:
                snap["live_window_title"] = self.main_window.windowTitle()
                snap["iclone_window_title"] = snap["live_window_title"].rstrip(" *")
            cam = RLPy.RScene.GetCurrentCamera()
            snap["active_camera"] = cam.GetName() if cam is not None else ""
            snap["cameras"] = [c.GetName() for c in RLPy.RScene.GetCameras()]
            snap["avatars"] = [a.GetName() for a in RLPy.RScene.GetAvatars()]
            gl = RLPy.RGlobal
            fps = gl.GetFps()
            snap["current_frame"] = fps.RoundFrameIndex(gl.GetTime())
            snap["start_frame"] = fps.RoundFrameIndex(gl.GetStartTime())
            snap["end_frame"] = fps.RoundFrameIndex(gl.GetEndTime())
            snap["fps"] = float(Fraction(6000, int(fps.TickPerFrame())))
            self._update_scene_summary(snap["iclone_window_title"], snap["avatars"])
        except Exception:
            pass
        raw = snap.get("live_window_title") or ""
        instant = monotonic()
        cached = getattr(self, "_context_cache", None)
        if force or cached is None or cached[0] != raw or instant - cached[1] >= 20:
            cached = (raw, instant, native_scene_context(self.repo, raw))
            self._context_cache = cached
        context = cached[2]
        snap["workflow_context"] = context
        head = getattr(self, "head", None)
        if head is not None:
            total = context.get("planned_parts")
            progress = f"ท่อน {context['part_number']}" + (f" จากแผน {total} ท่อน" if total else "")
            label = f"{context['story_key']}\n{progress}" if context["story_key"] else MENU
            head.setText(label)
        lbl = getattr(self, "live_label", None)
        if lbl is not None:
            scene = context["scene_file_title"] or snap["iclone_window_title"] or "ยังอ่านไม่ได้"
            dirty = " • ยังไม่เซฟ" if context["scene_modified"] else ""
            lbl.setText(f"ฉากใน iClone: {scene}{dirty}")
        alignment = getattr(self, "workflow_alignment", None)
        if alignment is not None:
            alignment.setText(context["detail"])
        try:
            core = dict(snap)
            core.pop("updated_at", None)
            now = monotonic()
            if (not force and core == getattr(self, "_last_published_core", None)
                    and now - getattr(self, "_last_published_at", 0) < 20):
                return
            jdir = jobs_dir()
            jdir.mkdir(parents=True, exist_ok=True)
            tmp = jdir / "story_panel_state.json.tmp"
            tmp.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(jdir / "story_panel_state.json")
            self._last_published_core, self._last_published_at = core, now
        except OSError:
            pass

    def _set_status(self, text):
        if hasattr(self, "state") and self.state is not None:
            self.state.setText(text)

    def _choose_lip_audio(self):
        file, _ = self.QtWidgets.QFileDialog.getOpenFileName(
            self.dock, "เลือกไฟล์เสียงบทพูด", "", "Audio (*.wav *.mp3)")
        if file:
            self.lip_audio.setText(file)

    def _open_lip(self):
        """Prepare a same-name script/audio pair at the current playhead; Apply stays in iClone."""
        if self.proc is not None or getattr(self, "_rendering_video", False):
            return
        import shutil
        from uuid import uuid4
        import RLPy
        W = self.QtWidgets
        try:
            if RLPy.RGlobal.IsPlaying():
                raise ValueError("หยุดเล่นไทม์ไลน์ก่อน")
            name = self.lip_actor.currentText()
            targets = [a for a in RLPy.RScene.GetAvatars() if a.GetName() == name]
            if len(targets) != 1:
                raise ValueError("เลือกชื่อตัวละครที่ไม่ซ้ำในฉาก")
            source = Path(self.lip_audio.text())
            script = self.lip_text.toPlainText().strip()
            if not source.is_file() or source.suffix.lower() not in (".wav", ".mp3") or not script:
                raise ValueError("เลือกไฟล์เสียงเฉพาะบทพูดและวางข้อความบทพูดก่อน")
            RLPy.RScene.SelectObject(targets[0])

            def action_name(action):
                return re.sub(r"[^a-z]", "", action.text().split("\t")[0].casefold())

            def scan(actions):
                for action in actions:
                    kind = action_name(action)
                    if kind == "acculips":
                        yield action
                    submenu = action.menu()
                    if submenu is not None and kind in ("animation", "createscript"):
                        submenu.aboutToShow.emit()
                        yield from scan(submenu.actions())

            actions = list(scan(self.main_window.menuBar().actions()))
            if not actions:
                actions = [a for w in W.QApplication.allWidgets() if isinstance(w, W.QMenu)
                           for a in w.actions() if action_name(a) == "acculips"]
            actions = [a for a in actions if a.isEnabled()]
            if not actions:
                raise ValueError("ไม่พบคำสั่ง AccuLips ที่เปิดได้สำหรับตัวละครนี้")
            temp = Path(self.repo) / ".ekko-tmp"
            temp.mkdir(exist_ok=True)
            prepared = temp / ("speech-" + uuid4().hex + source.suffix.lower())
            shutil.copyfile(str(source), str(prepared))
            prepared.with_suffix(".txt").write_text(script, encoding="utf-8-sig")
            W.QApplication.clipboard().setText(str(prepared))
            self._set_status("คัดลอกตำแหน่งคลิปแล้ว • ใน AccuLips กด Open Audio File แล้ววางไฟล์ • ตรวจจังหวะก่อน Apply")
            self.log.appendPlainText("เตรียมเสียงและบทสำหรับ " + name + " ที่เฟรมปัจจุบัน")
            actions[0].trigger()
        except Exception as err:
            self._set_status("เปิดลิปซิงก์ไม่สำเร็จ: " + str(err))

    def _start_thai_lip(self):
        """Analyze the selected Thai WAV offline, then offer to apply keys only."""
        if (self.proc is not None or getattr(self, "_rendering_video", False)
                or getattr(self, "_thai_job", None) is not None):
            return
        import shutil
        from uuid import uuid4
        import RLPy
        gl = RLPy.RGlobal
        try:
            self.refresh_lip_scene()
            if gl.IsPlaying():
                raise ValueError("หยุดเล่นไทม์ไลน์ก่อน")
            name = self.lip_actor.currentText()
            avatars = [a for a in RLPy.RScene.GetAvatars() if a.GetName() == name]
            if len(avatars) != 1:
                raise ValueError("เลือกชื่อตัวละครที่ไม่ซ้ำในฉาก")
            if avatars[0].GetVisemeComponent().GetClipCount():
                raise ValueError("ตัวละครมีคลิปปากอยู่แล้ว โหมดนี้จะไม่ใส่ทับ")
            source = Path(self.lip_audio.text())
            script = self.lip_text.toPlainText().strip()
            if source.suffix.lower() != ".wav" or not source.is_file() or not script:
                raise ValueError("เลือก WAV เฉพาะเสียงพูดและวางบทภาษาไทย")
            exe = shutil.which("py.exe")
            if not exe:
                raise RuntimeError("ไม่พบตัวเรียก Python สำหรับเครื่องถอดเสียงไทย")
            source_tool = Path(__file__).with_name("thai_lip_align.py")
            temp = Path(self.repo) / ".ekko-tmp"
            temp.mkdir(exist_ok=True)
            req = temp / ("thai-lip-" + uuid4().hex + ".json")
            req.write_text(json.dumps({"audio": str(source), "script": script}, ensure_ascii=False), encoding="utf-8")
            qt = self.QtCore
            proc = qt.QProcess(self.dock)
            proc.setWorkingDirectory(self.repo)
            self._thai_job = proc
            self.b_thai_lip.setEnabled(False)
            window_title = self.main_window.windowTitle()
            start = int(gl.GetTime().ToFloat())
            self._set_status("กำลังจับเวลาจากเสียงไทย ไม่แก้ฉากระหว่างวิเคราะห์")
            proc.finished.connect(lambda *args: self._finish_thai_lip(proc, req, name, window_title, start))
            proc.errorOccurred.connect(lambda _: self._thai_lip_start_error(proc, req))
            qt.QTimer.singleShot(90000, lambda: proc.kill() if self._thai_job is proc and proc.state() != qt.QProcess.NotRunning else None)
            proc.start(exe, ["-3", str(source_tool), str(req)])
        except Exception as err:
            self._set_status("ลิปซิงก์ไทยไม่สำเร็จ: " + str(err))

    def _thai_lip_start_error(self, proc, req):
        if self._thai_job is proc and proc.error() == self.QtCore.QProcess.FailedToStart:
            self._thai_job = None
            self.b_thai_lip.setEnabled(True)
            self._set_status("เปิดโปรแกรมถอดเสียงไทยไม่ได้")
            req.unlink(missing_ok=True)
            proc.deleteLater()

    def _finish_thai_lip(self, proc, req, name, old_window, start):
        import RLPy
        gl, W = RLPy.RGlobal, self.QtWidgets
        try:
            if self._thai_job is not proc:
                return
            raw = bytes(proc.readAllStandardOutput()).decode("utf-8", "replace").strip()
            if not raw:
                raise RuntimeError("ตัววิเคราะห์เสียงไม่ตอบกลับหรือหมดเวลา")
            data = json.loads(raw.splitlines()[-1])
            if data.get("error"):
                raise RuntimeError(data["error"])
            if self.main_window.windowTitle() != old_window or gl.IsPlaying():
                raise ValueError("ฉากเปลี่ยนหรือกำลังเล่น จึงยังไม่ลงคีย์")
            stop = start + int(data["duration_ticks"])
            if stop > int(gl.GetEndTime().ToFloat()) + gl.GetFps().TickPerFrame():
                raise ValueError("เสียงยาวเกินช่วงเล่น เลือกเฟรมเริ่มหรือคลิปใหม่")
            targets = [x for x in RLPy.RScene.GetAvatars() if x.GetName() == name]
            if len(targets) != 1 or targets[0].GetVisemeComponent().GetClipCount():
                raise ValueError("ตัวละครเปลี่ยนหรือมีคลิปปากอยู่แล้ว")
            if W.QMessageBox.question(self.dock, "ลงคีย์ปากภาษาไทย",
                    "%s • %d คีย์ • บทตรงกับเสียง %d%%\nใช้เวลาเริ่มตอนกดปุ่ม ไม่เพิ่มเสียงใหม่\nลงคีย์ปากให้ตัวละครนี้หรือไม่?"
                    % (name, len(data["keys"]), round(data["coverage"] * 100)),
                    W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) != W.QMessageBox.Yes:
                self._set_status("ยังไม่ได้ลงคีย์ปาก")
                return
            v = targets[0].GetVisemeComponent()
            time = RLPy.RTime.FromValue
            before = len(v.GetVisemeKeys())
            clip_time = time(start)
            keys = []
            for tick, shape, weight in data["keys"]:
                key = RLPy.RVisemeKey()
                key.SetTime(time(start + tick))
                key.SetID(getattr(RLPy, "EVisemeID_" + shape))
                key.SetWeight(float(weight))
                keys.append(key)
            v.AddVisemesClip(clip_time, "Story Pipeline Thai", time(stop - start))
            if v.GetClipCount() != 1:
                raise RuntimeError("iClone ยังไม่สร้างคลิปคีย์ปาก")
            try:
                for key in keys:
                    result = v.AddVisemeKey(key)
                    if result == RLPy.RStatus.Failure:
                        raise RuntimeError("iClone ปฏิเสธคีย์ปาก")
                count = len(v.GetVisemeKeys()) - before
                if count < 2:
                    raise RuntimeError("ยังไม่พบคีย์ปากในฉาก")
            except Exception:
                v.RemoveVisemesClip(clip_time)
                raise
            gl.SetTime(clip_time)
            self._set_status("ลงคีย์ปากไทยแล้ว: %s • %d คีย์ • ไม่เพิ่มเสียงซ้ำ" % (name, count))
            self.log.appendPlainText(self.state.text())
        except Exception as err:
            self._set_status("ลิปซิงก์ไทยไม่สำเร็จ: " + str(err))
            self.log.appendPlainText(self.state.text())
        finally:
            if self._thai_job is proc:
                self._thai_job = None
                self.b_thai_lip.setEnabled(True)
            proc.deleteLater()
            try:
                req.unlink()
            except OSError:
                pass

    def _button(self, row, text, fn, tip, obj_name=None):
        b = self.QtWidgets.QPushButton(text)
        b.setToolTip(tip)
        if obj_name:
            b.setObjectName(obj_name)
        b.clicked.connect(fn)
        row.addWidget(b)
        return b

    def refresh(self):
        """Read the current native scene; never run a legacy Preview process."""
        self._publish_live_state(force=True)
        self._set_status("อ่านฉากใน iClone แล้ว ไม่ได้เปลี่ยนงานหรือคิว")

    def transform_scene_object(self):
        """Edit a named live object at the playhead, independent of Preview."""
        if (self.proc is not None or getattr(self, "_importing_sound", False)
                or getattr(self, "_sound_verify_pending", False) or getattr(self, "_rendering_video", False)):
            return
        import math
        import RLPy
        W = self.QtWidgets
        scene, gl = RLPy.RScene, RLPy.RGlobal
        objects = []
        for kind, group in (("ตัวละคร", scene.GetAvatars()), ("พร็อพ / ฉาก", scene.GetProps())):
            objects.extend((kind, obj) for obj in group if hasattr(obj, "GetControl"))
        if not objects:
            self._set_status("ไม่พบตัวละครหรือพร็อพในฉาก")
            return
        dialog = W.QDialog(self.dock)
        dialog.setWindowTitle("Story Pipeline · ย้าย / ย่อ–ขยาย")
        form = W.QFormLayout(dialog)
        choice = W.QComboBox(dialog)
        for kind, obj in objects:
            choice.addItem("{}: {} [{}]".format(kind, obj.GetName(), obj.GetID()))
        form.addRow("เลือกจากชื่อ", choice)
        spins = []
        for axis in "XYZ":
            spin = W.QDoubleSpinBox(dialog)
            spin.setDecimals(2)
            spin.setRange(-100000, 100000)
            form.addRow(axis + " (ซม.)", spin)
            spins.append(spin)
        scale = W.QDoubleSpinBox(dialog)
        scale.setRange(1, 1000)
        scale.setDecimals(1)
        scale.setSuffix(" %")
        form.addRow("ขนาดเทียบกับปัจจุบัน", scale)
        t = gl.GetTime()
        button = W.QDialogButtonBox(W.QDialogButtonBox.Ok | W.QDialogButtonBox.Cancel, dialog)
        button.accepted.connect(dialog.accept)
        button.rejected.connect(dialog.reject)
        form.addRow(button)
        form.addRow(W.QLabel("แก้ที่เฟรมปัจจุบัน ไม่ย้ายหัวอ่าน ไม่แก้คีย์แทร็กอื่น", dialog))

        def load_values():
            try:
                _, obj = objects[choice.currentIndex()]
                ctrl = obj.GetControl("Transform")
                if ctrl is None:
                    raise ValueError("no Transform")
                tr = RLPy.RTransform()
                ctrl.GetValue(t, tr)
                for field, axis in zip(spins, "xyz"):
                    field.setValue(getattr(tr.T(), axis))
                scale.setValue(100)
                button.button(W.QDialogButtonBox.Ok).setEnabled(True)
            except Exception:
                button.button(W.QDialogButtonBox.Ok).setEnabled(False)

        choice.currentIndexChanged.connect(load_values)
        load_values()
        if not dialog.exec_():
            return
        try:
            kind, obj = objects[choice.currentIndex()]
            factor = scale.value() / 100.0
            if kind == "ตัวละคร" and factor != 1.0:
                raise ValueError("ย่อ–ขยายได้เฉพาะพร็อพ เพื่อไม่ให้โครงตัวละครเสีย")
            ctrl = obj.GetControl("Transform")
            tr = RLPy.RTransform()
            ctrl.GetValue(t, tr)
            dst = tuple(x.value() for x in spins)
            curr = tuple(getattr(tr.T(), k) for k in "xyz")
            wanted = tuple(getattr(tr.S(), k) * factor for k in "xyz")
            if curr == dst and factor == 1.0:
                self._set_status("ตำแหน่งและขนาดไม่เปลี่ยน")
                return
            tr.T().x, tr.T().y, tr.T().z = dst
            if factor != 1.0:
                tr.S().x, tr.S().y, tr.S().z = wanted
            ctrl.SetValue(t, tr)
            gl.ForceViewportUpdate()
            read = RLPy.RTransform()
            ctrl.GetValue(t, read)
            moved = tuple(getattr(read.T(), k) for k in "xyz")
            actual = tuple(getattr(read.S(), k) for k in "xyz")
            if math.dist(moved, dst) > .05 or (factor != 1.0 and math.dist(actual, wanted) > .01):
                raise RuntimeError("iClone ยังไม่ยืนยันค่าครบ ตรวจภาพก่อนทำซ้ำ")
            self._set_status("{} → ({:.2f}, {:.2f}, {:.2f}) • ขนาด {:.1f}%".format(
                obj.GetName(), *moved, scale.value()))
        except Exception as err:
            self._set_status("ยืนยันการแก้ไม่ได้: " + str(err))
        self.log.appendPlainText("[ย้าย / ย่อ–ขยาย] " + self.state.text())

    def frame_object_home(self):
        """Frame with native Home; optionally create an offset working camera."""
        if self.proc is not None or getattr(self, "_importing_sound", False):
            return
        import math
        import RLPy
        W = self.QtWidgets
        scene, gl = RLPy.RScene, RLPy.RGlobal
        app = W.QApplication.instance()
        main = next((w for w in app.topLevelWidgets() if w.objectName() == "iClone6 MainWindow"), None)
        objects = list(scene.GetAvatars()) + list(scene.GetProps())
        labels = ["{} [{}]".format(o.GetName(), o.GetID()) for o in objects]
        if not labels or main is None:
            self._set_status("ไม่พบตัวละครหรือพร็อพ")
            return
        choice, ok = W.QInputDialog.getItem(self.dock, MENU, "เลือกตัวที่จะจับเข้ากล้อง", labels, 0, False)
        if not ok:
            return
        t = gl.GetTime()
        try:
            combos = [w for w in app.allWidgets() if isinstance(w, W.QComboBox) and w.isVisible()
                      and w.objectName() == "qtCameraSwitchAction"]
            raw = main.findChildren(W.QAction) + list(main.actions())
            raw += [a for m in app.allWidgets() if isinstance(m, W.QMenu) for a in m.actions()]
            actions = [a for a in raw if a.objectName() == "qtCamHomeAction" and a.isEnabled()]
            candidates = [(c, i) for c in combos for i in range(c.count())
                          if c.itemText(i).strip().lower().startswith("preview")]
            if not candidates or not actions:
                raise RuntimeError("ไม่พบ Preview หรือ Home (ตัวเลือก %d; คำสั่ง %d)" % (len(candidates), len(actions)))
            combo, preview_index = candidates[0]
            before = combo.currentText()
            combo.setCurrentIndex(preview_index)
            app.processEvents()
            if not combo.currentText().strip().lower().startswith("preview"):
                raise RuntimeError("ไม่ได้อยู่ใน Preview จึงไม่แตะกล้องตัดต่อ")
            scene.ClearSelectObjects()
            target = objects[labels.index(choice)]
            scene.SelectObject(target)
            app.processEvents()
            actions[0].trigger()
            app.processEvents()
            gl.ForceViewportUpdate()
            app.processEvents()
            preview = scene.GetCurrentCamera()
            if preview is None:
                raise RuntimeError("อ่านกล้อง Preview ไม่ได้")
            tr = preview.WorldTransform()
            values = (tr.T().x, tr.T().y, tr.T().z, tr.R().x, tr.R().y, tr.R().z, tr.R().w)
            if not all(math.isfinite(n) for n in values):
                raise RuntimeError("ค่าจากกล้อง Preview ไม่ถูกต้อง")
            self._set_status("Home: " + target.GetName())
            self.log.appendPlainText(self.state.text())
            self._home_offset_dialog(W, scene, gl, t, values, target.GetName(), before)
        except Exception as err:
            self._set_status("จัดเฟรมไม่สำเร็จ: " + str(err))
            self.log.appendPlainText(self.state.text())

    def _home_offset_dialog(self, W, scene, gl, t, values, target, previous_view):
        import RLPy
        dialog = W.QDialog(self.dock)
        dialog.setWindowTitle("Home → ขยับกล้องจาก " + target)
        form = W.QFormLayout(dialog)
        inputs = []
        for label in ("ขวา + / ซ้าย – (ซม.)", "ขึ้น + / ลง – (ซม.)", "ถอย + / เข้า – (ซม.)"):
            field = W.QDoubleSpinBox(dialog)
            field.setRange(-5000, 5000)
            field.setDecimals(1)
            form.addRow(label, field)
            inputs.append(field)
        lens = W.QDoubleSpinBox(dialog)
        lens.setRange(12, 250)
        lens.setValue(50)
        form.addRow("เลนส์กล้องทดลอง (มม.)", lens)
        form.addRow(W.QLabel("ยกเลิก = คงวิว Home • ตกลง = กล้องทดลองแยก ไม่แก้ Switch", dialog))
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.Ok | W.QDialogButtonBox.Cancel, dialog)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if not dialog.exec_():
            return
        x, y, z, qx, qy, qz, qw = values
        dx, dy, dz = [f.value() for f in inputs]
        tx, ty, tz = (2 * (qy * dz - qz * dy), 2 * (qz * dx - qx * dz), 2 * (qx * dy - qy * dx))
        offset = (dx + qw * tx + qy * tz - qz * ty, dy + qw * ty + qz * tx - qx * tz, dz + qw * tz + qx * ty - qy * tx)
        template = (Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Documents" /
                    "Reallusion" / "Reallusion Templates" / "Stage" / "Camera" /
                    "IC Camera" / "Long Shot" / "Long Shot01.iCam")
        if not template.is_file():
            raise RuntimeError("ไม่พบเทมเพลตกล้อง iClone")
        name = "Story_Home_Work_Camera"
        o = next((c for c in scene.GetCameras() if c.GetName() == name), None)
        if o is None:
            ids = {c.GetID() for c in scene.GetCameras()}
            RLPy.RFileIO.LoadFile(str(template))
            W.QApplication.processEvents()
            new = [c for c in scene.GetCameras() if c.GetID() not in ids]
            if len(new) != 1:
                raise RuntimeError("สร้างกล้องทดลองไม่สำเร็จ")
            o = new[0]
            o.SetName(name)
        ctrl = o.GetControl("Transform")
        tr = RLPy.RTransform()
        ctrl.GetValue(t, tr)
        tr.T().x, tr.T().y, tr.T().z = (x + offset[0], y + offset[1], z + offset[2])
        tr.R().x, tr.R().y, tr.R().z, tr.R().w = (qx, qy, qz, qw)
        ctrl.SetValue(t, tr)
        o.SetFocalLength(t, lens.value())
        scene.ClearSelectObjects()
        scene.SetCurrentCamera(o)
        gl.ForceViewportUpdate()
        current = scene.GetCurrentCamera()
        if current is None or current.GetID() != o.GetID():
            raise RuntimeError("iClone ยังไม่ยืนยันกล้องทดลอง")
        self._set_status("เปิดกล้องทดลองจาก Home แล้ว • ไม่แก้จุดตัด")
        self.log.appendPlainText(self.state.text())
        self._publish_live_state()

    def _quick_busy(self):
        import RLPy
        if any(getattr(self,n,None) for n in ("proc","_rendering_video","_importing_sound","_sound_verify_pending","_thai_job","_quick_running")):
            raise RuntimeError("กำลังทำงานอื่นอยู่")
        if RLPy.RGlobal.IsPlaying() or self.QtWidgets.QApplication.activeModalWidget():
            raise RuntimeError("หยุด Timeline หรือปิดกล่องคำสั่งก่อน")

    def _quick_live(self):
        import RLPy
        gl=RLPy.RGlobal;scene=RLPy.RScene;fps=gl.GetFps()
        end_frame=fps.RoundFrameIndex(gl.GetEndTime())
        if scene.GetCurrentCamera() is None or end_frame<=fps.RoundFrameIndex(gl.GetStartTime()):
            raise RuntimeError("เปิดโปรเจกต์และรอให้ Timeline พร้อมก่อนอ่าน Switch")
        cuts=[(c.GetName(),int(f)) for c,f in scene.GetSwitchCameraFrameIndexs(fps)]
        return gl,scene,fps,quick_cut_spans(cuts,end_frame)

    def _quick_part(self):
        context=native_scene_context(self.repo,self.main_window.windowTitle())
        if context["alignment"]!="part_title_matches" or not str(context["part_number"]).isdigit():
            raise RuntimeError("ชื่อโปรเจกต์ไม่ตรงกับ part spec ที่ยืนยันแล้ว")
        root=Path(self.repo).resolve()
        spec=_read_json(root/"parts"/(context["story_key"]+"_"+context["part_number"]+".json"))
        if not isinstance(spec,dict):raise RuntimeError("ไม่พบ part spec")
        config=_read_json(root/"paths.local.json")
        if not isinstance(config,dict) or not config.get("SAVE"):
            raise RuntimeError("ไม่พบโฟลเดอร์ SAVE")
        raw=str(spec.get("project") or "")
        save_root=Path(config["SAVE"]).resolve()
        path=Path(raw.replace("{SAVE}",str(save_root))).resolve()
        if save_root not in path.parents or not path.is_file() or path.name.casefold()!=context["scene_file_title"].casefold():
            raise RuntimeError("ไฟล์หลักไม่อยู่ใน SAVE หรือยังไม่มีไฟล์ที่ยืนยันได้")
        return context,spec,path

    def _refresh_quick_tools(self,*args):
        if not hasattr(self,"quick_shots"):return
        try:
            gl,scene,fps,rows=self._quick_live()
            sig=(self.main_window.windowTitle().rstrip(" *"),tuple(rows))
            if getattr(self,"_quick_signature",None)!=sig:
                self.quick_shots.blockSignals(True)
                self.quick_shots.clear()
                frame=fps.RoundFrameIndex(gl.GetTime());index=0
                for i,(n,lo,hi) in enumerate(rows):
                    self.quick_shots.addItem("{}  |  {}-{}".format(n,lo,hi),n)
                    if lo<=frame<=hi:index=i
                self.quick_shots.setCurrentIndex(index)
                self.quick_shots.blockSignals(False)
                self._quick_signature=sig
            self._quick_description()
        except Exception as err:
            self.quick_detail.setText(str(err))

    def _quick_description(self,*args):
        try:
            _,spec,_=self._quick_part()
            n=self.quick_shots.currentData()
            shot=next((x for x in spec.get("shots",[]) if x.get("id")==n),None)
            if not shot:raise ValueError("ยังไม่พบช็อตในบอร์ด")
            self.quick_detail.setText("{} | {}mm | {}\n{}".format(shot.get("size") or "-",shot.get("focal") or "-",shot.get("angle") or "-",shot.get("subject") or ""))
        except Exception as err:self.quick_detail.setText(str(err))

    def _quick_selected(self, planned=False):
        gl,scene,fps,rows=self._quick_live()
        if getattr(self,"_quick_signature",None)!=(self.main_window.windowTitle().rstrip(" *"),tuple(rows)):
            self._refresh_quick_tools()
            raise RuntimeError("ฉาก/จุดตัดเปลี่ยนแล้ว เลือกช็อตใหม่")
        n=self.quick_shots.currentData()
        matches=[r for r in rows if r[0]==n]
        if len(matches)!=1:raise RuntimeError("เลือกช็อตที่ใช้กล้องไม่ซ้ำ")
        _,lo,hi=matches[0]
        cams=[c for c in scene.GetCameras() if c.GetName()==n]
        if len(cams)!=1:raise RuntimeError("ไม่พบกล้องชื่อเดียว")
        shot=None
        if planned:
            _,spec,_=self._quick_part()
            shots=[x for x in spec.get("shots",[]) if x.get("id")==n and x.get("frames")==[lo,hi]]
            if len(shots)!=1:raise RuntimeError("ช่วงเฟรมจริงไม่ตรงบอร์ด")
            shot=shots[0]
        return gl,scene,fps,lo,hi,cams[0],shot

    def _quick_switch(self):
        combos=[c for c in self.main_window.findChildren(self.QtWidgets.QComboBox) if c.objectName()=="qtCameraSwitchAction" and c.isVisible()]
        if len(combos)!=1 or combos[0].findText("Switch")<0:raise RuntimeError("ไม่พบ Camera Switch")
        c=combos[0]
        if c.currentText()!="Switch":c.setCurrentIndex(c.findText("Switch"))
        if c.currentText()!="Switch":raise RuntimeError("สลับกล้องไม่สำเร็จ")

    def quick_switch_view(self):
        try:
            self._quick_busy();self._quick_switch()
            import RLPy
            RLPy.RGlobal.ForceViewportUpdate()
            self._set_status("ดูกล้องตาม Switch")
        except Exception as err:self._set_status(str(err))

    def quick_jump(self,where="middle"):
        try:
            self._quick_busy()
            if where in ("previous","next"):
                i=self.quick_shots.currentIndex()+(-1 if where=="previous" else 1)
                if 0<=i<self.quick_shots.count():self.quick_shots.setCurrentIndex(i)
                where="middle"
            gl,scene,fps,lo,hi,cam,_=self._quick_selected()
            f={"start":lo,"middle":(lo+hi)//2,"end":hi}[where]
            self._quick_switch()
            gl.SetTime(fps.IndexedFrameTime(f));gl.ForceViewportUpdate()
            self.QtWidgets.QApplication.processEvents()
            if fps.RoundFrameIndex(gl.GetTime())!=f or scene.GetCurrentCamera().GetName()!=cam.GetName():
                raise RuntimeError("iClone ยังไม่ยืนยันเฟรม/กล้อง")
            self._set_status("{} • เฟรม {}".format(cam.GetName(),f))
            self._publish_live_state(force=True)
        except Exception as err:self._set_status("ไปช็อตไม่ได้: "+str(err))

    def quick_lens(self):
        try:
            self._quick_busy()
            gl,scene,fps,lo,hi,cam,shot=self._quick_selected(True)
            mm=float(shot["focal"])
            if not 12<=mm<=200:raise ValueError("เลนส์ในบอร์ดไม่อยู่ในช่วงใช้งาน")
            if self.QtWidgets.QMessageBox.question(self.dock,MENU,"ตั้ง "+cam.GetName()+" เป็น "+str(mm)+" mm ตลอดช็อต?")!=self.QtWidgets.QMessageBox.Yes:return
            cam.RemoveFocalLengthKeys()
            for f in sorted(set((0,lo,hi))):cam.SetFocalLength(fps.IndexedFrameTime(f),mm)
            gl.ForceViewportUpdate()
            if any(abs(cam.GetFocalLength(fps.IndexedFrameTime(f))-mm)>.1 for f in (lo,(lo+hi)//2,hi)):
                raise RuntimeError("อ่านเลนส์หลังแก้ไม่ตรง")
            self._set_status(cam.GetName()+" • เลนส์ตามบอร์ด "+str(mm)+" mm (รอตรวจภาพ)")
        except Exception as err:self._set_status("ตั้งเลนส์ไม่ได้: "+str(err))

    def quick_focus(self):
        import RLPy as R
        def xyz(v):return [float(getattr(v,k)) for k in "xyz"]
        try:
            self._quick_busy()
            gl,scene,fps,lo,hi,cam,shot=self._quick_selected(True)
            actors={a.GetName():a for a in scene.GetAvatars()}
            props={a.GetName():a for a in scene.GetProps()}
            all_objects={o.GetID():o for o in list(actors.values())+list(props.values())}
            selected=[all_objects[o.GetID()] for o in scene.GetSelectedObjects() if o.GetID() in all_objects]
            if not selected:
                names=[a.get("actor") for a in shot.get("acting",[]) if a.get("face_required") is True]
                if not names or any(n not in actors for n in names):
                    raise RuntimeError("เลือกตัวละครหรือพร็อพที่ต้องการให้ชัดใน Scene Manager")
                selected=[actors[n] for n in names]
            actor_ids={a.GetID() for a in actors.values()}
            face=any(o.GetID() in actor_ids for o in selected)
            W=self.QtWidgets;Q=self.QtCore
            if W.QMessageBox.question(self.dock,MENU,"ล็อก DOF ของ "+cam.GetName()+" ที่ "+", ".join(o.GetName() for o in selected)+"?")!=W.QMessageBox.Yes:return
            self._quick_running=True
            orig=gl.GetTime();plan=[]
            try:
                for f in sorted(set(round(lo+(hi-lo)*i/8) for i in range(9))):
                    tm=fps.IndexedFrameTime(f);gl.SetTime(tm);gl.ForceViewportUpdate()
                    loop=Q.QEventLoop();Q.QTimer.singleShot(120,loop.quit);loop.exec_()
                    c=cam.WorldTransform();q=[float(getattr(c.R(),k)) for k in "xyzw"];ds=[]
                    for o in selected:
                        if not o.IsVisible(tm):raise RuntimeError(o.GetName()+" ไม่ปรากฏตลอดช็อต")
                        if o.GetID() in actor_ids:
                            bs=[b for b in o.GetSkeletonComponent().GetSkinBones() if b.GetName().endswith(("_Head","_L_Eye","_R_Eye","_NeckTwist01"))]
                            if not bs:raise RuntimeError("ไม่พบกระดูกใบหน้า")
                            pts=[xyz(b.WorldTransform().T()) for b in bs]
                        else:pts=[xyz(o.WorldTransform().T())]
                        ds.extend(quick_depth(xyz(c.T()),q,pt) for pt in pts)
                    focus,span=quick_focus_values(ds,face);plan.append((f,focus,span))
                # All samples must be valid before replacing keys of this single-use camera.
                cam.RemoveDofKeys()
                for f,focus,span in ([(0,plan[0][1],plan[0][2])] if lo else [])+plan:
                    k=R.RKey();k.SetTime(fps.IndexedFrameTime(f));k.SetTransitionType(R.ETransitionType_Linear)
                    v=R.RCameraDofData();v.SetEnable(True);v.SetFocus(focus);v.SetRange(span)
                    v.SetNearTransitionRegion(25 if face else 12);v.SetFarTransitionRegion(45 if face else 24)
                    v.SetNearBlurScale(.85);v.SetFarBlurScale(1.0);cam.AddDofKey(k,v)
                gl.SetTime(fps.IndexedFrameTime((lo+hi)//2));gl.ForceViewportUpdate()
                if not cam.GetDOFData().GetEnable():raise RuntimeError("DOF ยังไม่เปิด")
            finally:
                gl.SetTime(orig);gl.ForceViewportUpdate();self._quick_running=False
            self._set_status(cam.GetName()+" • เปิด DOF และคำนวณระยะจากตัวแบบ 9 จุดแล้ว (รอตรวจภาพ)")
        except Exception as err:self._set_status("ล็อก DOF ไม่สำเร็จ: "+str(err))

    def quick_fill(self):
        import RLPy as R
        def xyz(v):return [float(getattr(v,k)) for k in "xyz"]
        try:
            self._quick_busy()
            gl,scene,fps,lo,hi,cam,shot=self._quick_selected(True)
            W=self.QtWidgets
            lights={l.GetName():l for l in scene.FindObjects(R.EObjectType_Light)}
            name="Story Fill | "+cam.GetName()
            legacy=re.fullmatch(r"(T\d+)_C(\d+)",cam.GetName())
            aliases=[name]
            if legacy:aliases.append("{} | C{} Face Fill".format(*legacy.groups()))
            existing=[lights[n] for n in aliases if n in lights]
            if len(existing)>1:raise RuntimeError("พบไฟเติมซ้ำ ต้องเลือกไฟเดิมก่อน")
            light=existing[0] if existing else None
            source=lights.get("Dir. Light")
            if source is None:
                direct=[l for l in lights.values() if isinstance(l,R.RIDirectionalLight)]
                if len(direct)==1:source=direct[0]
            if light is None and (source is None or not isinstance(source,R.RIDirectionalLight)):
                raise RuntimeError("ไม่พบไฟ Directional หลักที่ใช้ซ้ำได้")
            amount,ok=W.QInputDialog.getDouble(self.dock,MENU,"ความสว่างไฟเติมของ "+cam.GetName(),.65,0.05,1.5,2)
            if not ok:return
            actors={a.GetName():a for a in scene.GetAvatars()}
            props={a.GetName():a for a in scene.GetProps()}
            objects={a.GetID():a for a in list(actors.values())+list(props.values())}
            selected=[objects[o.GetID()] for o in scene.GetSelectedObjects() if o.GetID() in objects]
            if not selected:
                names=[a.get("actor") for a in shot.get("acting",[]) if a.get("face_required") is True]
                if not names or any(n not in actors for n in names):raise RuntimeError("เลือกตัวแบบที่ต้องการเติมไฟก่อน")
                selected=[actors[n] for n in names]
            aid={a.GetID() for a in actors.values()}
            self._quick_running=True;orig=gl.GetTime()
            try:
                tm=fps.IndexedFrameTime((lo+hi)//2);gl.SetTime(tm);gl.ForceViewportUpdate()
                loop=self.QtCore.QEventLoop();self.QtCore.QTimer.singleShot(150,loop.quit);loop.exec_()
                pts=[]
                for o in selected:
                    if not o.IsVisible(tm):raise RuntimeError(o.GetName()+" ไม่ปรากฏในช็อต")
                    if o.GetID() in aid:
                        b=next((b for b in o.GetSkeletonComponent().GetSkinBones() if b.GetName().endswith("_Head")),None)
                        if b is None:raise RuntimeError("ไม่พบกระดูกศีรษะ")
                        pts.append(xyz(b.WorldTransform().T()))
                    else:pts.append(xyz(o.WorldTransform().T()))
                target=[sum(a[i] for a in pts)/len(pts) for i in range(3)]
                pos,q=quick_light_pose(xyz(cam.WorldTransform().T()),target)
                if light is None:
                    light=source.Clone()
                    if not light or light.GetID()==source.GetID():raise RuntimeError("สร้างไฟเติมไม่ได้")
                    light.SetName(name)
                ctl=light.GetControl("Transform");v=R.RTransform()
                ctl.GetValue(fps.IndexedFrameTime(0),v)
                v.T().x,v.T().y,v.T().z=pos;v.R().x,v.R().y,v.R().z,v.R().w=q
                ctl.SetValue(fps.IndexedFrameTime(0),v)
                light.SetCastShadow(False)
                last=fps.RoundFrameIndex(gl.GetEndTime())
                for f in sorted(set((0,lo,hi,min(hi+1,last),last))):
                    at=fps.IndexedFrameTime(f)
                    light.SetActive(at,lo<=f<=hi)
                    light.SetMultiplier(at,amount)
                    light.SetColor(at,R.RRgb(.98,.96,.93))
                gl.SetTime(tm);gl.ForceViewportUpdate()
                if not light.GetActive() or abs(light.GetMultiplier()-amount)>.02:raise RuntimeError("อ่านไฟเติมหลังแก้ไม่ตรง")
            finally:
                gl.SetTime(orig);gl.ForceViewportUpdate();self._quick_running=False
            self._set_status(cam.GetName()+" • ไฟเติม "+str(amount)+" (รอตรวจภาพ)")
        except Exception as err:self._set_status("ปรับไฟเติมไม่ได้: "+str(err))

    def quick_rgb_open(self,action="open"):
        try:
            import importlib.util
            helper=Path(self.repo)/"mcp_server/rgb_mocap_tools.py"
            spec=importlib.util.spec_from_file_location("story_rgb_tools",helper)
            mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
            result=mod.execute(action)
            self._set_status("RGB MoCap: "+result["path"])
        except (OSError,ValueError,RuntimeError) as err:
            self._set_status("RGB MoCap: "+str(err))

    def quick_motion(self):
        import RLPy as R
        try:
            self._quick_busy()
            gl,scene,fps,lo,hi,cam,shot=self._quick_selected(True)
            actors={a.GetName():a for a in scene.GetAvatars()}
            names=[a.get("actor") for a in shot.get("acting",[]) if a.get("actor") in actors]
            names=list(dict.fromkeys(names))
            if not names:raise RuntimeError("บอร์ดยังไม่ระบุตัวละครของช็อต")
            W=self.QtWidgets
            name,ok=W.QInputDialog.getItem(self.dock,MENU,"ตัวละครในช็อต",names,0,False)
            if not ok:return
            a=actors[name];sk=a.GetSkeletonComponent();ticks=int(fps.TickPerFrame())
            cfg=_read_json(Path(self.repo)/"paths.local.json") or {}
            _,part_spec,_=self._quick_part()
            path,_=W.QFileDialog.getOpenFileName(self.dock,"เลือกโมชั่นที่มีอยู่",str(cfg.get("MOTION") or Path.home()),"iClone Motion (*.iMotion *.rlMotion)")
            if not path:return
            if Path(path).suffix.lower() not in (".imotion",".rlmotion") or not Path(path).is_file():raise RuntimeError("ไม่พบไฟล์โมชั่น")
            self._quick_busy()
            _,_,_,l2,h2,c2,_=self._quick_selected(True)
            if (l2,h2,c2.GetName())!=(lo,hi,cam.GetName()):raise RuntimeError("ช็อตเปลี่ยน")
            def rows():
                out=[]
                for i in range(sk.GetClipCount()):
                    c=sk.GetClip(i);start=c.ClipTimeToSceneTime(R.RTime.FromValue(0)).ToFloat()/ticks
                    end=start+c.GetClipLength().ToFloat()/ticks
                    out.append((start,end,c.GetRtsLayerControlName()))
                return out
            before=rows()
            length=R.RTime();status=R.RFileIO.PreLoadMotion(path,a,length)
            if status!=R.RStatus.Success:raise RuntimeError("อ่านโมชั่นไม่ได้: "+str(status))
            raw=length.ToFloat()/ticks;speed=quick_motion_plan(before,lo,hi,raw)
            file_route=body_motion_file_route(shot,name)
            if file_route:quick_motion_plan(before,lo,hi,raw+1)
            if W.QMessageBox.question(self.dock,MENU,"ใส่ "+Path(path).name+" ให้ "+name+" ใน "+cam.GetName()+"?\nแทนที่โมชั่นเดิมเฉพาะช็อตนี้")!=W.QMessageBox.Yes:return
            if rows()!=before:raise RuntimeError("แทร็กเปลี่ยน กรุณาตรวจใหม่")
            self._quick_running=True
            try:
                # PreLoad guarantees the raw interval cannot overwrite a protected later clip.
                gl.SetTime(fps.IndexedFrameTime(lo))
                status=import_body_motion(R,scene,path,fps.IndexedFrameTime(lo),a,file_route)
                if status is not None and status!=R.RStatus.Success:raise RuntimeError("LoadMotion failed: "+str(status))
                c=sk.GetClipByTime(fps.IndexedFrameTime(lo))
                if not c or abs(c.ClipTimeToSceneTime(R.RTime.FromValue(0)).ToFloat()/ticks-lo)>.1:
                    raise RuntimeError("ยังไม่ยืนยันคลิปที่นำเข้า")
                if abs(c.GetClipLength().ToFloat()/ticks-raw)>1.1:
                    raise RuntimeError("ความยาวคลิปที่นำเข้าไม่ตรง PreLoad")
                # Remove only residual original fragments inside this exact shot.
                for i in range(sk.GetClipCount()-1,-1,-1):
                    q=sk.GetClip(i);start=q.ClipTimeToSceneTime(R.RTime.FromValue(0)).ToFloat()/ticks
                    if lo+.1<start<hi+1:sk.DeleteClip(q)
                c.SetSpeed(1.0);c.SetLength(R.RTime.FromValue(round(min(raw,hi-lo+1)*ticks)))
                c.SetSpeed(speed)
                import live_standard
                fades=live_standard.apply_import_fades(R,fps,sk,c,lo,hi+1,part_spec,shot,name)
                a.Update()
                outside=lambda rr:[r for r in rr if r[1]<=lo or r[0]>=hi+1]
                if outside(rows())!=outside(before) or abs(c.GetClipLength().ToFloat()/ticks-(hi-lo+1))>1.1:
                    raise RuntimeError("แทร็กหลังนำเข้าไม่ตรงข้อกำหนด ไม่เซฟ ให้ตรวจ Timeline")
                gl.ForceViewportUpdate()
            finally:self._quick_running=False
            self._set_status(name+" • ใส่โมชั่น "+Path(path).name+" แล้ว • เฟด "+", ".join(f["edge"]+":"+f["mode"] for f in fades)+" • รอตรวจภาพ")
        except Exception as err:self._set_status("ใส่โมชั่นไม่ได้: "+str(err))

    def quick_save(self):
        try:
            self._quick_busy()
            context,spec,path=self._quick_part()
            if not context["scene_modified"]:
                self._set_status("ไฟล์หลักเซฟอยู่แล้ว: "+path.name);return True
            W=self.QtWidgets
            menus=[m for m in self.main_window.findChildren(W.QMenu) if m.title().replace("&","").strip().lower() in ("file","ไฟล์")]
            if len(menus)!=1:raise RuntimeError("ไม่พบเมนู File ที่ยืนยันได้")
            menu=menus[0]
            actions=[a for a in menu.actions() if a.text().replace("&","").split("\t")[0].strip()=="Save Project" and a.isEnabled()]
            if len(actions)!=1:raise RuntimeError("ไม่พบ Save Project")
            old=path.stat().st_mtime_ns
            self._quick_running=True
            try:
                menu.popup(self.main_window.menuBar().mapToGlobal(self.main_window.menuBar().rect().bottomLeft()))
                W.QApplication.processEvents()
                if not menu.isVisible():raise RuntimeError("เมนู File ไม่เปิด")
                actions[0].trigger()
                menu.hide()
                W.QApplication.processEvents()
                deadline=monotonic()+30
                while self.main_window.windowTitle().rstrip().endswith("*") or path.stat().st_mtime_ns<=old:
                    if W.QApplication.activeModalWidget() or monotonic()>=deadline:
                        self._set_status("ส่ง Save Project แล้ว แต่ยังไม่ยืนยันไฟล์ ห้ามกดซ้ำ");return False
                    loop=self.QtCore.QEventLoop();self.QtCore.QTimer.singleShot(250,loop.quit);loop.exec_()
                if native_scene_context(self.repo,self.main_window.windowTitle()).get("scene_file_title")!=path.name:
                    raise RuntimeError("ฉากเปลี่ยนระหว่างเซฟ")
            finally:self._quick_running=False
            self._set_status("เซฟไฟล์หลักแล้ว: "+str(path))
            self._publish_live_state(force=True);return True
        except Exception as err:self._set_status("เซฟไม่ได้: "+str(err));return False

    def quick_save_render(self):
        # Preserve the existing full delivery gate, explicit approval and output collision check.
        try:
            self._quick_busy()
            _,spec,_=self._quick_part()
            cfg=_read_json(Path(self.repo)/"paths.local.json") or {}
            if not cfg.get("VIDEO"):raise RuntimeError("ไม่พบโฟลเดอร์ VIDEO")
            target=Path(str(spec.get("video") or "").replace("{VIDEO}",str(cfg["VIDEO"])))
            if target.is_file():raise RuntimeError("มีวิดีโอไฟนอลอยู่แล้ว: "+str(target))
            self._quick_switch()
            if self.quick_save():self.render_live_video()
        except Exception as err:self._set_status("ส่งงานไม่ได้: "+str(err))

    def camera_tools(self):
        """Switch live camera without starting or recording any Preview stage."""
        if self.proc is not None or getattr(self, "_importing_sound", False):
            return
        import RLPy
        cameras = list(RLPy.RScene.GetCameras())
        labels = ["{} [{}]".format(c.GetName(), c.GetID()) for c in cameras]
        if not labels:
            self._set_status("ไม่พบกล้องในฉาก")
            return
        choice, ok = self.QtWidgets.QInputDialog.getItem(
            self.dock, MENU, "เลือกกล้องสำหรับดูใน iClone (ไม่แก้จุดตัด)", labels, 0, False)
        if not ok:
            return
        cam = cameras[labels.index(choice)]
        try:
            RLPy.RScene.SetCurrentCamera(cam)
            RLPy.RGlobal.ForceViewportUpdate()
            active = RLPy.RScene.GetCurrentCamera()
            if active is None or active.GetID() != cam.GetID():
                raise RuntimeError("iClone ไม่ยืนยันกล้องที่เลือก")
            text = "กำลังดูกล้อง " + cam.GetName()
        except Exception as err:
            text = "เปลี่ยนกล้องไม่สำเร็จ: " + str(err)
        self._set_status(text)
        self.log.appendPlainText("[กล้อง] " + text)
        self._publish_live_state()

    def import_project_sound(self):
        """Choose a WAV and import at frame zero without replacing any clips."""
        if self.proc is not None or getattr(self, "_importing_sound", False):
            return
        import RLPy
        W = self.QtWidgets
        self._importing_sound = True
        try:
            path, _ = W.QFileDialog.getOpenFileName(self.dock, "นำเข้า Project Sound",
                                                   str(Path.home() / "Desktop"), "WAV (*.wav)")
            if not path:
                return
            source = Path(path)
            if source.suffix.lower() != ".wav" or not source.is_file():
                raise RuntimeError("ไม่พบไฟล์ WAV")
            inventory = runpy.run_path(os.path.join(self.repo, "scripts", "ic8_sound_tracks.py"))
            probe = inventory["run"]
            correct = inventory["single_correct"]
            before = probe("observe")
            if correct(before, source.stem):
                self.inspect_sound()
                return
            if before["project_sound"] is None or before["uncertain"] or before["clips"] or any(before["visemes"].values()):
                if before["project_sound"] is None:
                    raise RuntimeError("เปิด Timeline ให้เห็น Project > Sound ก่อน ยังไม่ได้นำเข้า")
                if before["uncertain"]:
                    raise RuntimeError("อ่านตำแหน่งคลิปไม่ครบ ยังไม่ได้นำเข้าเพื่อกันเสียงซ้ำ")
                if before["clips"]:
                    raise RuntimeError("พบคลิปเสียงเดิม ตรวจแทร็กก่อนแทนที่ ปลั๊กอินไม่ลบให้เอง")
                raise RuntimeError("พบคลิป Viseme เดิม (อาจมีเสียงฝัง) ตรวจคลิปปากก่อนนำเข้าเสียง")
            RLPy.RGlobal.Stop()
            RLPy.RGlobal.SetTime(RLPy.RTime.FromValue(0))
            RLPy.RScene.ClearSelectObjects()
            if RLPy.RScene.GetSelectedObjects():
                raise RuntimeError("ยังมีวัตถุถูกเลือกอยู่")
            result = RLPy.RFileIO.LoadFile(str(source))
            self.log.appendPlainText("[นำเข้า Project Sound] " + source.name + " • " + str(result))
            title = self.main_window.windowTitle().rstrip(" *")
            self._sound_verify_pending = True
            self.QtCore.QTimer.singleShot(800, lambda: self._verify_project_sound(source.stem, title))
        except Exception as err:
            self._set_status("นำเข้า Project Sound ไม่สำเร็จ: " + str(err))
            self.log.appendPlainText(self.state.text())
        finally:
            self._importing_sound = False

    def _verify_project_sound(self, name, title):
        try:
            if self.main_window.windowTitle().rstrip(" *") != title:
                raise RuntimeError("เปลี่ยนฉากแล้ว ให้ตรวจเสียงในฉากเดิมอีกครั้ง")
            inventory = runpy.run_path(os.path.join(self.repo, "scripts", "ic8_sound_tracks.py"))
            report = inventory["run"]("observe")
            if inventory["single_correct"](report, name) and not any(report["visemes"].values()):
                text = "ยืนยัน Project > Sound: " + name + " • เฟรมแรก"
            else:
                text = "ยังไม่พบ " + name + " ใน Project > Sound ที่เฟรมแรก ไม่ได้นำเข้าซ้ำ"
        except Exception as err:
            text = "ตรวจหลังนำเข้าไม่สำเร็จ: " + str(err)
        finally:
            self._sound_verify_pending = False
        self._set_status(text)
        self.log.appendPlainText(text)

    def inspect_sound(self):
        if self.proc is not None or getattr(self, "_rendering_video", False):
            return
        try:
            path = os.path.join(self.repo, "scripts", "ic8_sound_tracks.py")
            report = runpy.run_path(path)["run"]("observe")
            clips = report["clips"]
            other = any(report["visemes"].values()) or report["uncertain"] or any(not c["project"] for c in clips)
            if report["project_sound"] is None:
                text = "เปิด Timeline ให้เห็น Project > Sound แล้วตรวจใหม่"
            elif report["uncertain"]:
                text = "อ่านตำแหน่งคลิปเสียงไม่ครบ ยังไม่แก้ไข"
            elif len(clips) > 1 or any(not c["project"] for c in clips):
                text = "พบหลายคลิปเสียงหรือเสียงนอก Project > Sound ยังไม่แก้ไข"
            elif other:
                text = ("Project > Sound: " + (clips[0]["name"] if clips else "ว่าง")
                        + " • มีคลิป Viseme แยก ให้ตรวจว่าไม่มีเสียงฝังซ้ำ")
            elif not clips:
                text = "Project > Sound ว่าง"
            else:
                c = clips[0]
                where = "เฟรมแรก" if abs(c["x"]) < .01 else "ไม่เริ่มที่เฟรมแรก"
                text = "Project > Sound: {} • {} • {:g}%".format(c["name"], where, c["speed"])
            self._set_status(text)
            self.log.appendPlainText("[ตรวจเสียง] " + text)
        except Exception as err:
            self._set_status("ตรวจเสียงไม่สำเร็จ: " + str(err))

    def render_live_video(self, approval=None):
        """Run native video export on this open scene only, without touching Preview state."""
        if self.proc is not None or any(getattr(self,n,None) for n in ("_rendering_video","_quick_running","_importing_sound","_sound_verify_pending","_thai_job")):
            if approval is not None:
                raise RuntimeError("Story Pipeline is busy")
            return
        import RLPy
        gl, W = RLPy.RGlobal, self.QtWidgets
        # Lock before preset/UI events and confirmation, not only when RenderVideo begins.
        self._rendering_video=True
        self.b_render.setEnabled(False)
        try:
            if gl.IsPlaying():
                raise RuntimeError("หยุดเล่นไทม์ไลน์ก่อนเรนเดอร์")
            # Reject cheap blockers before expensive native playback.
            options=gl.GetRenderExportVideoParameter()
            fmt=str(options.strFormat).strip().lower().lstrip(".")
            if options.bAlphaOnly:raise RuntimeError("Disable alpha-only export")
            # Correct an ordinary stale 720p/30 preset automatically, but only after identity checks.
            try:
                render_profile(options)
            except ValueError:
                if not hasattr(self,"main_window"):raise
            import importlib.util
            root_repo=Path(self.repo).resolve()
            context=native_scene_context(root_repo,self.main_window.windowTitle())
            loader=importlib.util.spec_from_file_location("central_render_gate",root_repo/"mcp_server/central_work_standard.py")
            central=importlib.util.module_from_spec(loader);loader.loader.exec_module(central)
            segment=approval.get("target",{}).get("segment","") if approval is not None else ""
            if segment:
                if not re.fullmatch(r"[1-9][0-9]*\.[1-9][0-9]*",segment):
                    raise RuntimeError("Invalid approved segment")
                approved_project=Path(approval["target"]["project"])
                story,part=approved_project.parent.name,int(segment.split(".")[0])
                if PureWindowsPath(context["scene_file_title"]).name.casefold()!=approved_project.name.casefold():
                    raise RuntimeError("Approved segment title does not match the live window")
            elif approval is not None:
                # Generic filenames such as ท่อน1.iProject can belong to several stories.
                # Explicit requests must match the full native path, not just the caption.
                approved_project=Path(approval["target"]["project"]).resolve(strict=True)
                number=re.fullmatch(r"ท่อน([1-9][0-9]*)\.iProject",approved_project.name,re.I)
                if number is None:
                    raise RuntimeError("Approved part filename is not canonical")
                native=central._load_helper(root_repo,"live_standard")
                if native._reported_project_path(RLPy,self.main_window.windowTitle())!=approved_project:
                    raise RuntimeError("Approved project path does not match the open project")
                story,part=approved_project.parent.name,int(number.group(1))
            else:
                if context["alignment"]!="part_title_matches" or not str(context["part_number"]).isdigit():
                    raise RuntimeError("Central worksheet: current story/part cannot be uniquely verified")
                story,part=context["story_key"],int(context["part_number"])
            preview=approval.get("target",{}).get("preview","") if approval is not None else ""
            target=central.render_target(root_repo,story,part,segment=segment,preview=preview)
            if approval is not None and (
                not approval.get("user_said") or json.dumps(approval["target"]) != json.dumps(target)
            ):
                raise RuntimeError("User approval does not match the open part and destination")
            source_title=self.main_window.windowTitle()
            if source_title.rstrip().endswith("*"):raise RuntimeError("Save through File > Save Project first")
            fps=gl.GetFps();first,last=target["first"],target["last"];dst=Path(target["output"])
            def check_timeline():
                project_last=target.get("project_last",last)
                if (abs(6000/int(fps.TickPerFrame())-target["timeline_fps"])>.001
                        or fps.RoundFrameIndex(gl.GetStartTime()) not in ((0,first) if segment or preview else (first,))
                        or fps.RoundFrameIndex(gl.GetEndTime()) not in (project_last, project_last + 1)):
                    raise RuntimeError("Timeline range or FPS differs from the worksheet")
                actual=[(c.GetName(),int(n)) for c,n in RLPy.RScene.GetSwitchCameraFrameIndexs(fps)]
                if actual!=target["cuts"]:raise RuntimeError("Switch cuts differ from the worksheet")
                if len(actual)>1 and not any(x.isVisible() and x.currentText()=="Switch" for x in self.main_window.findChildren(W.QComboBox)):
                    raise RuntimeError("Select camera Switch before export")
            if approval is not None and (segment or len(target["cuts"]) > 1):
                selectors = [box for box in self.main_window.findChildren(W.QComboBox)
                             if box.objectName() == "qtCameraSwitchAction" and box.isVisible()]
                if len(selectors) == 1 and selectors[0].findText("Switch") >= 0:
                    selectors[0].setCurrentIndex(selectors[0].findText("Switch"))
            check_timeline()
            options=prepare_render_preset(gl,self.main_window,W)
            width,height,output_fps=render_profile(options)
            cam=RLPy.RScene.GetCurrentCamera()
            camera=cam.GetName() if cam is not None else "unknown"
            cuts="Switch cuts verified: %d" % len(target["cuts"])
            window_title = next((w.windowTitle() for w in W.QApplication.topLevelWidgets()
                                 if w.isVisible() and w.windowTitle().startswith("iClone ")),
                                "ฉากปัจจุบันใน iClone")
            if approval is None and W.QMessageBox.question(self.dock, "เรนเดอร์ฉากที่เปิดอยู่",
                    "%s\nกล้องที่เห็นตอนนี้: %s\n%s\nเฟรม %d ถึง %d • %d×%d / %g fps\n%s"
                    "\n\nยืนยันว่าได้ตรวจทั้งท่อนแล้ว และอนุมัติเรนเดอร์ฉากและไฟล์นี้หรือไม่?"
                    % (window_title, camera, cuts, first, last, width, height, float(output_fps), dst),
                    W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) != W.QMessageBox.Yes:
                return
            if gl.IsPlaying() or dst.exists():
                raise RuntimeError("ไทม์ไลน์กำลังเล่นหรือมีไฟล์ชื่อนี้แล้ว")
            current = gl.GetRenderExportVideoParameter()
            if (self.main_window.windowTitle() != source_title or int(gl.GetFps().TickPerFrame()) != int(fps.TickPerFrame())
                    or render_profile(current) != (width, height, output_fps)
                    or current.bAlphaOnly or str(current.strFormat) != str(options.strFormat)):
                raise RuntimeError("ฉากหรือค่าการส่งออกเปลี่ยน ให้เปิดตรวจใหม่")
            # User approval is a separate review source; the export checks still apply.
            check_timeline()
            if central.render_target(root_repo,story,part,segment=segment,preview=preview)!=target:raise RuntimeError("Worksheet or destination changed")
            self._set_status("Checking the central worksheet before export")
            central.require_render_ready(root_repo,story,part,self.main_window,user_approved=True,segment=segment,preview=preview)
            if self.main_window.windowTitle()!=source_title or gl.IsPlaying() or dst.exists():
                raise RuntimeError("Scene or destination changed during audit")
            check_timeline()
            self._set_status("iClone กำลังเรนเดอร์ " + dst.name)
            self.log.appendPlainText("[Render] %d–%d • %s" % (first, last, dst))
            result = gl.RenderVideo(fps.IndexedFrameTime(first), fps.IndexedFrameTime(last), str(dst))
            if result.IsError():
                raise RuntimeError("iClone RenderVideo status: %s" % result.GetStatusCode())
            if not dst.is_file() or dst.stat().st_size < 1024:
                raise RuntimeError("iClone ยังไม่ได้สร้างไฟล์ MP4 ที่เลือก")
            try:
                paths = runpy.run_path(str(Path(self.repo) / "scripts" / "paths.py"))
                probe = paths["ffmpeg"]("ffprobe")
                measured = subprocess.run([probe, "-v", "error", "-show_entries",
                    "stream=codec_type,width,height,avg_frame_rate,nb_frames,duration",
                    "-of", "json", str(dst)], capture_output=True, text=True,
                    check=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                timeline_ticks = int(fps.TickPerFrame())
                total = round((last - first + 1) * timeline_ticks * output_fps / 6000)
                check_render_metadata(json.loads(measured.stdout), width, height, output_fps, total)
                self._set_status("ตรวจ MP4 ผ่าน: ภาพ / FPS / ช่วงเฟรม / แทร็กเสียง • " + dst.name)
            except (Exception, SystemExit) as err:
                if approval is not None:
                    raise RuntimeError("MP4 created but validation failed: " + str(err)) from err
                self._set_status("สร้าง MP4 แล้ว แต่ยังไม่ผ่านการตรวจไฟล์: " + str(err))
            self.log.appendPlainText(self.state.text())
            if approval is not None:
                return {"status": "render_verified", "output": str(dst), "frames": total,
                        "bytes": dst.stat().st_size, "review_source": "user", "verified": True}
        except Exception as err:
            self._set_status("เรนเดอร์ไม่สำเร็จ: " + str(err))
            self.log.appendPlainText(self.state.text())
            if approval is not None:
                raise
            W.QMessageBox.warning(self.dock, MENU, self.state.text())
        finally:
            self._rendering_video = False
            self.b_render.setEnabled(self.proc is None)

    def _tick(self):
        if getattr(self, "_rendering_video", False) or getattr(self,"_quick_running",False):
            return
        self._publish_live_state()
        if self.dock.isVisible():
            self.refresh_lip_scene()
            self._refresh_bridge_info(update_caps_text=False)


def get_panel(reload_fn=None):
    global _PANEL
    if _PANEL is None:
        _PANEL = Panel(reload_fn=reload_fn)
    elif reload_fn is not None:
        _PANEL.reload_fn = reload_fn
    return _PANEL


def _insert_plugin_entry(host, W, on_open, legacy_action=None, action_parent=None):
    """Install one flat QAction, replacing only this plugin's former submenu."""
    entry = W.QAction(MENU, action_parent if action_parent is not None else host)
    entry.setObjectName(ENTRY_ACTION)
    entry.triggered.connect(on_open)
    old = [action for action in host.actions()
           if action == legacy_action or action.objectName() == ENTRY_ACTION]
    if old:
        host.insertAction(old[0], entry)
        for action in old:
            host.removeAction(action)
            if action.objectName() == ENTRY_ACTION:
                action.deleteLater()
    else:
        host.addAction(entry)
    return entry


def _plugins_menu(RLPy, W, wrapInstance):
    """Find the host Plugins menu via Qt or the RLPy-registered legacy action."""
    main = wrapInstance(int(RLPy.RUi.GetMainWindow()), W.QMainWindow)
    # Unlike menuBar(), querying menuWidget() never creates an extra menu bar.
    menu_bar = main.menuWidget()
    candidates = menu_bar.actions() if isinstance(menu_bar, W.QMenuBar) else [
        action for bar in main.findChildren(W.QMenuBar) for action in bar.actions()
    ]
    host = next((a.menu() for a in candidates if a.text().replace("&", "").strip().casefold()
                 in ("plugins", "plug-ins", "ปลั๊กอิน") and a.menu() is not None), None)
    if host is not None:
        # Prefer Qt's actual registered actions. On hot reload RLPy.FindMenu
        # can return a detached submenu whose QAction was already destroyed.
        old_action = next((a for a in host.actions()
                           if a.text().replace("&", "").strip() == MENU and a.menu() is not None), None)
        return host, old_action
    try:
        legacy = RLPy.RUi.FindMenu(MENU)
        if not legacy:
            legacy = RLPy.RUi.AddMenu(MENU, RLPy.EMenu_Plugins)
        old_action = wrapInstance(int(legacy), W.QMenu).menuAction() if legacy else None
        owner = next((widget for widget in old_action.associatedWidgets()
                      if isinstance(widget, W.QMenu)), None) if old_action is not None else None
        return owner, old_action if owner is not None else None
    except RuntimeError:
        # No live Plugins menu handle. Keep the dock/toolbar available rather
        # than preventing the panel from opening or touching a dead QAction.
        return None, None


def _install_live_plugin_entry(panel, W):
    """Use the dock's retained QMainWindow, never a stale RLPy menu handle."""
    from shiboken2 import isValid
    main = panel.main_window
    for host in main.findChildren(W.QMenu):
        try:
            if not isValid(host) or host.title().replace("&", "").strip().casefold() not in (
                    "plugins", "plug-ins", "ปลั๊กอิน"):
                continue
            old = next((a for a in host.actions()
                        if isValid(a) and a.text().replace("&", "").strip() == MENU
                        and a.menu() is not None), None)
            return _insert_plugin_entry(host, W, panel.open_overview, old, action_parent=main)
        except RuntimeError as exc:
            if "already deleted" not in str(exc):
                raise
    return None


def install(reload_fn=None):
    """Install one Plugins action and one toolbar entry to open the same dock."""
    import RLPy
    from shiboken2 import wrapInstance
    QtCore, QtGui, QtWidgets = _qt()

    try:
        write_capabilities_manifest(repo_dir())
    except OSError:
        pass

    panel = get_panel(reload_fn)
    panel.plugin_menu_action = _install_live_plugin_entry(panel, QtWidgets)
    if panel.plugin_menu_action is None:
        print("Story Pipeline: host Plugins menu was not available; dock and toolbar remain available.")

    rl_tb = RLPy.RUi.FindToolBar(TOOLBAR)
    tb = wrapInstance(int(rl_tb or RLPy.RUi.AddToolBar(TOOLBAR)), QtWidgets.QToolBar)
    tb.clear()
    a_panel = tb.addAction("Story Pipeline")
    a_panel.setToolTip("เปิดแผงทำงานเพื่อดูฉากจริงและขั้นถัดไป")
    a_panel.triggered.connect(lambda: get_panel(reload_fn).open_overview())
    tb.show()



def uninstall():
    global _PANEL
    if _PANEL is not None:
        try:
            _PANEL.timer.stop()
            if getattr(_PANEL,"_command_bridge",None) is not None:
                _PANEL._command_bridge.close()
            _PANEL.dock.hide()
            _PANEL.main_window.removeDockWidget(_PANEL.dock)
        except Exception:
            pass
    _PANEL = None
