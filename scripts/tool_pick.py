"""หาเครื่องมือ: พิมพ์งานที่จะทำ ได้เครื่องมือ Studio Hub อันเดียวพร้อมเหตุผล

python -X utf8 scripts/tool_pick.py "แก้มือ นิ้วแข็ง"     -> เครื่องมือเดียว + ตัวเลือกสำรอง
python -X utf8 scripts/tool_pick.py --list               -> รายการทุกเครื่องมือ เรียงเลขตามหมวด
python -X utf8 scripts/tool_pick.py --write-list         -> เขียนรายการลง docs/TOOL_LIST.md

อ่านอย่างเดียว ไม่รันเครื่องมือที่เจอ ไม่แก้ฉาก
"""
from pathlib import Path
import json, sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
from scripts import workspace_tool_catalog as cat

# หมวดเรียงตามลำดับงานจริง: (ชื่อหมวด, คำที่ใช้จัดเครื่องมือเข้าหมวด)
CATEGORIES = [
    ("เรื่อง / สตอรี่บอร์ด", ("storyboard", "สตอรี่บอร์ด", "sketch", "board", "script", "บท")),
    ("ฉาก / พร็อพ", ("prop", "พร็อพ", "set", "ฉาก", "scene", "mesh", "forma", "room", "terrain", "hard surface")),
    ("ตัวละคร / ชุด (CC5)", ("cc5", "character", "ตัวละคร", "garment", "cloth", "ชุด", "เสื้อ", "uv", "skin", "hair", "avatar", "morph")),
    ("มือ / นิ้ว / จุดสัมผัส", ("hand", "finger", "มือ", "นิ้ว", "grip", "contact", "anatomy")),
    ("โมชั่น / ท่าทาง", ("motion", "โมชั่น", "pose", "ท่า", "kimodo", "mixamo", "retarget", "mocap", "exmr", "acting", "animation", "keyframe")),
    ("หน้า / ปาก / ลิปซิงก์", ("lipsync", "lip sync", "viseme", "face", "หน้า", "ปาก", "expression", "speech")),
    ("กล้อง", ("camera", "กล้อง", "lens", "เลนส์", "shot", "framing")),
    ("แสง", ("light", "แสง", "look match", "hdri", "exposure")),
    ("เสียง", ("sound", "audio", "เสียง", "wav", "mp3", "music")),
    ("ตรวจงาน / ภาพตรวจ", ("review", "check", "ตรวจ", "qa", "still", "preview", "capture", "snap")),
    ("เซฟ / เรนเดอร์ / ส่งออก", ("save", "เซฟ", "render", "เรนเดอร์", "export", "fbx", "deliver")),
]
OTHER = "อื่น ๆ / ระบบ"

# คำไทยที่คนพิมพ์จริง -> คำที่ตรงกับชื่อเครื่องมือ (เสริมจาก TASK_VOCAB เดิม)
EXTRA_VOCAB = (
    (("มือแข็ง", "นิ้วแข็ง", "แก้มือ", "มือ", "นิ้ว", "hand"), ("hand contact", "anatomy check", "hand")),
    (("ล้อเลียน", "ท่าทาง", "ท่าตลก", "ทำท่า", "ขยับตัว"), ("angelo motion", "kimodo", "motion")),
    (("แขนจม", "จมเสื้อ", "ทะลุ", "แขนพัง"), ("anatomy check",)),
    (("เลนส์", "มุมกล้อง", "ช็อต"), ("camera",)),
    (("แสง",), ("light", "look match")),
    (("เสียง", "ใส่เสียง"), ("sound", "audio")),
    (("เรนเดอร์",), ("render",)),
)


def category_of(row):
    ident = str(row.get("id") or "").replace("mcp:story:", "").replace("mcp:cc5:", "cc5 ").replace("source:", "")
    text = cat._search_text(" ".join([ident, str(row.get("title") or ""), str(row.get("category") or "")]))
    body = cat._search_text(row.get("purpose") or row.get("description"))
    best, score = OTHER, 0
    for name, words in CATEGORIES:
        s = sum(3 for w in words if cat._search_has(text, cat._search_text(w))) + \
            sum(1 for w in words if cat._search_has(body, cat._search_text(w)))
        if s > score: best, score = name, s
    return best


def _all_rows():
    rows = cat.index(ROOT, {}, None, ROOT / ".catalog-no-history")
    return [r for r in rows if not str(r.get("status", "")).startswith("legacy")]


def numbered_list():
    groups = {name: [] for name, _ in CATEGORIES}; groups[OTHER] = []
    for r in _all_rows(): groups[category_of(r)].append(r)
    out, n = [], 0
    for g, items in groups.items():
        if not items: continue
        out.append(f"\n## {g} ({len(items)})")
        for r in sorted(items, key=lambda x: str(x.get("title"))):
            n += 1
            out.append(f"{n}. {r.get('title')} — `{r.get('id')}`")
    return n, "\n".join(out)


def pick(task, app="both"):
    old = cat.TASK_VOCAB
    cat.TASK_VOCAB = old + EXTRA_VOCAB
    try:
        res = cat.select_tools(ROOT, task, app, 12)
    finally:
        cat.TASK_VOCAB = old
    found = res["candidates"] or res["reference_matches"]
    if not found:
        return {"task": task, "pick": None, "why": "ไม่เจอเครื่องมือที่ตรง ให้ค้นด้วยคำอื่น หรือดูรายการ --list"}
    # เลือกอันเดียว: คะแนนตรงชื่อสูงสุด > ลงทะเบียนพร้อมใช้ > มีคำสั่งใช้ได้เลย
    best = max(found, key=lambda e: (e.get("match_score", 0), len(e.get("title_matches", [])),
                                     bool(e.get("source_registered")), bool(e.get("command_template"))))
    why = "ตรงคำ: " + ", ".join(best.get("matched_terms", [])[:4])
    if best.get("source_registered"): why += " · ลงทะเบียนใน Studio Hub"
    return {"task": task, "pick": {"id": best["id"], "title": best["title"], "category": category_of(best),
                                   "use": best.get("command_template") or best.get("signature") or best.get("source"),
                                   "description": (best.get("description") or "")[:300]},
            "why": why,
            "alternates": [f"{e['title']} (`{e['id']}`)" for e in found if e is not best][:2],
            "catalog_count": res["catalog_count"], "dispatched": False}


def main(argv):
    if not argv or argv[0] in ("-h", "--help"): print(__doc__); return
    if argv[0] == "--list":
        n, text = numbered_list(); print(f"เครื่องมือทั้งหมด {n} ตัว{text}"); return
    if argv[0] == "--write-list":
        n, text = numbered_list()
        p = ROOT / "docs" / "TOOL_LIST.md"
        p.write_text("# รายการเครื่องมือ Studio Hub (สร้างอัตโนมัติ)\n\n"
                     "ใช้ `python -X utf8 scripts/tool_pick.py \"งานที่จะทำ\"` หรือ MCP `studio_tool_pick` เพื่อให้เลือกอันเดียว\n"
                     f"ทั้งหมด {n} ตัว อัปเดตด้วย `--write-list`\n{text}\n", encoding="utf-8")
        print(p, n); return
    print(json.dumps(pick(" ".join(argv)), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
