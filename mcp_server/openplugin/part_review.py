"""Per-part evidence record; never controls iClone or authorizes rendering."""
import argparse
import html
import json
import os
import tempfile
from pathlib import Path

GROUPS = dict(plan="บทและแผน", cast="ฉากและตัวละคร", sound="เสียง", body="โมชั่นตัว",
              motion_face="Motion Face", lipsync="ลิปซิงก์", expression="คีย์สีหน้า",
              props="พร็อพ", camera="กล้อง", lighting="แสง", playback="ตรวจเล่นจริง",
              save="เซฟฉาก", render="เรนเดอร์")
STATES = dict(planned="ยังไม่ทำ", applied="ใส่แล้ว")
CHECKS = dict(pending="ยังไม่ตรวจผ่าน", pass_="ตรวจผ่าน", fail="ไม่ผ่าน")

def validate(doc):
    if doc.get("schema") != 1 or not str(doc.get("story", "")).strip() or not str(doc.get("part", "")).strip():
        raise ValueError("ต้องระบุรุ่นข้อมูล ชื่อเรื่อง และท่อน")
    fps = doc.get("fps")
    if not isinstance(fps, int) or isinstance(fps, bool) or fps <= 0: raise ValueError("fps ต้องมากกว่า 0")
    seen = set()
    for row in doc["rows"]:
        key = row["id"]
        group, state, check = row["group"], row["state"], row["check"]
        if not key or key in seen or group not in GROUPS or state not in STATES or check not in CHECKS:
            raise ValueError(f"รายการซ้ำหรือสถานะไม่ถูกต้อง: {key}")
        seen.add(key)
        if not str(row.get("subject", "")).strip(): raise ValueError(f"ขาดชื่อรายการ: {key}")
        range_ = row.get("frames")
        if range_ is not None and (not isinstance(range_, list) or len(range_) != 2 or any(type(f) is not int for f in range_) or not 0 <= range_[0] <= range_[1]):
            raise ValueError(f"ช่วงเฟรมไม่ถูกต้อง: {key}")
        if state == "applied":
            if not row.get("detail") or not row.get("evidence") or not row.get("revision"): raise ValueError(f"ใส่แล้วต้องมีรายละเอียด หลักฐานและรุ่นงาน: {key}")
            if group in {"sound", "body", "motion_face", "lipsync", "expression", "props", "camera", "lighting", "playback"} and range_ is None:
                raise ValueError(f"ใส่แล้วต้องระบุช่วงเฟรม: {key}")
        if check != "pending" and (state != "applied" or not row.get("review")):
            raise ValueError(f"ผลตรวจต้องมีงานจริงและผลที่สังเกตได้: {key}")
        if check == "pass_" and row.get("issue"): raise ValueError(f"ยังมีปัญหาค้าง: {key}")
    return doc

def read(path):
    return validate(json.loads(Path(path).read_text(encoding="utf-8-sig")))

def write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as out:
        out.write(content)
    try:
        os.replace(out.name, path)
    finally:
        if Path(out.name).exists(): Path(out.name).unlink()

def initialize(story, part, fps):
    return dict(schema=1, story=story, part=part, fps=fps, rows=[
        dict(id=g, group=g, subject=s, state="planned", check="pending", frames=None, detail="", evidence="", review="", issue="", revision="")
        for g,s in GROUPS.items()])

def update(doc, replacement):
    rows = doc["rows"]
    old = next((v for v in rows if v["id"] == replacement["id"]), None)
    if old is not None:
        row = dict(old, **replacement)
        keys = ("subject", "group", "state", "frames", "detail", "evidence", "revision")
        if any(old.get(k) != row.get(k) for k in keys):
            if row["check"] == "pass_" and (not replacement.get("review") or replacement.get("review") == old.get("review")):
                row.update(check="pending", review="")
        rows[rows.index(old)] = row
    else:
        rows.append(replacement)
    return validate(doc)

def timestamp(frame, fps):
    ms = round(frame*1000/fps)
    return f"{ms//60000:02}:{ms//1000%60:02}.{ms%1000:03}"

def row_cells(row, fps):
    f = row.get("frames")
    span = f"{f[0]}–{f[1]} | {timestamp(f[0],fps)}–{timestamp(f[1],fps)}" if f is not None else "—"
    return [GROUPS[row["group"]], row["subject"], span, STATES[row["state"]], CHECKS[row["check"]],
            row.get("detail",""), row.get("evidence",""), row.get("review",""), row.get("issue",""), row.get("revision","")]

HEADERS = ["ขั้น", "ตัวละคร / ช็อต", "เฟรม | เวลา", "ลงงาน", "ผลตรวจ", "รายละเอียด", "หลักฐาน", "ผลเล่น / ผลตรวจ", "ค้างแก้", "รุ่นงาน"]

def readiness(doc):
    """Explain evidence still needed; never grants render permission."""
    validate(doc)
    required = set(GROUPS) - {"render"}
    rows = [r for r in doc["rows"] if r["group"] in required]
    missing = sorted(required - {r["group"] for r in rows})
    pending = [r["id"] for r in rows if r["check"] != "pass_"]
    return missing, pending

def render(doc):
    validate(doc)
    e = html.escape
    title = e(f'{doc["story"]} | ตรวจงานท่อน {doc["part"]}')
    rows = "".join('<tr class="'+r["check"]+'">'+"".join("<td>"+e(str(v))+"</td>" for v in row_cells(r,doc["fps"]))+"</tr>" for r in doc["rows"])
    missing, pending = readiness(doc)
    waiting = len(missing) + len(pending)
    label = f"ค้างตรวจหรือแก้ {waiting} รายการ (ไม่รวมเรนเดอร์)"
    return f"""<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>body{{font:16px system-ui,sans-serif;margin:2rem;color:#132336;background:#f3f6fa}}h1{{margin-bottom:.35rem}}table{{border-collapse:collapse;background:white;min-width:1120px}}td,th{{border:1px solid #d8e1eb;padding:.6rem;text-align:left;vertical-align:top}}th{{background:#193049;color:white}}.fail td:nth-child(5){{background:#ffd8d5;font-weight:bold}}.pass_ td:nth-child(5){{background:#d9f5e2}}.pending td:nth-child(5){{background:#fff3cf}}section{{overflow-x:auto}}p{{max-width:940px}}</style>
<h1>{title}</h1><p>{label} · {doc["fps"]} fps</p><p>ใส่แล้ว ≠ ตรวจผ่าน · บันทึกจากหลักฐานจริง ไม่สั่ง iClone และไม่อนุมัติเรนเดอร์</p><section><table><thead><tr>{"".join("<th scope=col>"+e(h)+"</th>" for h in HEADERS)}</tr></thead><tbody>{rows}</tbody></table></section></html>"""

def save(path, doc):
    validate(doc)
    write(path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    write(Path(path).with_suffix(".html"), render(doc))

CHAT_STEPS = (
    ("บทและแผน", ("plan",)),
    ("ฉากและตัวละคร", ("cast",)),
    ("เสียง", ("sound",)),
    ("โมชั่นตัวและ Motion Face", ("body","motion_face")),
    ("ลิปซิงก์และคีย์สีหน้า", ("lipsync","expression")),
    ("พร็อพ", ("props",)),
    ("กล้องและแสง", ("camera","lighting")),
    ("ตรวจเล่นจริง", ("playback",)),
    ("เซฟและเรนเดอร์", ("save","render")),
)

def chat(doc):
    validate(doc)
    lines = [f'**{doc["story"]} ท่อน {doc["part"]} | ตรวจงาน 1–9**', ""]
    for n,(label, groups) in enumerate(CHAT_STEPS, 1):
        rows = [r for r in doc["rows"] if r["group"] in groups]
        active = [r for r in rows if r["state"] == "applied"]
        failed = [r for r in rows if r["check"] == "fail"]
        if failed:
            badge = "ยังไม่ผ่าน"
        elif rows and all(r["check"] == "pass_" for r in rows):
            badge = "ตรวจผ่าน"
        elif active:
            badge = "ใส่แล้วบางส่วน" if len(active) < len(rows) else "ใส่แล้ว · รอตรวจ"
        else:
            badge = "ยังไม่ทำ"
        if n == 9 and any(r["group"]=="save" and r["check"]=="pass_" for r in rows) and not any(r["group"]=="render" and r["state"]=="applied" for r in rows):
            badge = "เซฟแล้ว · ยังไม่เรนเดอร์"
        if n == 7:
            cams = [r for r in active if r["group"] == "camera"]
            notable = failed + [r for r in rows if r["state"]=="planned"]
            bits = [f"กล้องที่ใส่แล้ว {len(cams)} มุม"]
            passed = [r["subject"] for r in cams if r["check"]=="pass_"]
            if passed: bits.append("ผ่านแล้ว: " + ", ".join(passed))
            bits.extend(f'{r["subject"]}: {r.get("issue") or r.get("review") or r.get("detail")}' for r in notable)
        else:
            bits=[]
            for r in rows:
                value = r.get("issue") or r.get("detail") or r.get("review")
                f=r.get("frames")
                span = f" (เฟรม {f[0]}–{f[1]})" if f and r["group"] in ("motion_face","lipsync","expression","props") else ""
                bits.append(f'{r["subject"]}{span}'+(f": {value}" if value else ""))
        lines.append(f'{n}. **{label} — {badge}** ' + ("; ".join(bits) or "ยังไม่มีบันทึก"))
    return "\n".join(lines)


def chat_compact(doc, standards_loaded=False):
    validate(doc)
    lines=[f'**{doc["story"]} ท่อน {doc["part"]}** · ✅ ตรวจผ่านตามบันทึก | ⚠️ ไม่ผ่าน | ⏳ ใส่แล้ว/ยังไม่ตรวจผ่าน | ⬜ ยังไม่ทำ', ""]
    rows=doc["rows"]
    def pick(group):
        return [r for r in rows if r["group"]==group]
    def status(r):
        if r["check"]=="fail":return "⚠️"
        if r["check"]=="pass_" and r["state"]=="applied":return "✅"
        return "⏳" if r["state"]=="applied" or r.get("working") else "⬜"
    def name(r):
        return r.get("chat_label") or r["subject"].split(" / ")[0]
    def block(group, label):
        found=pick(group)
        if not found: return "⬜ "+label
        chunks=[]
        for mark in ("⚠️","⏳","✅","⬜"):
            people=list(dict.fromkeys(name(r) for r in found if status(r)==mark))
            if people: chunks.append(mark+" "+label+": "+", ".join(people))
        return " · ".join(chunks)
    lines.append(("\u2705" if standards_loaded else "\u2b1c")+" ??????????????")
    compact=[
        block("plan","??????????????"),
        block("cast","?????????????"),
        block("sound","?????"),
        block("body","?????????")+" ? "+block("motion_face","Motion Face")+" ? "+block("expression","??????/?????/??????/?????/??????"),
        block("lipsync","????????"),
        block("props","?????"),
        block("camera","?????")+" ? "+block("lighting","???"),
        block("playback","????????????????????????????"),
        block("save","???")+" ? "+block("render","????????"),
    ]
    lines.extend(f"{i}. {v}" for i,v in enumerate(compact,1))
    fixes=[r for r in rows if r.get("round_fix")]
    if fixes:
        lines.extend(["","**แก้เฉพาะรอบนี้**"])
        lines.extend(("⚠️" if r["check"]=="fail" else status(r))+" "+str(r["round_fix"]) for r in fixes)
    return "\n".join(lines)

def load_central_standard():
    base = Path(__file__).resolve().parents[2] / "plugin" / "chatgpt" / "iclone-story-tools" / "skills" / "iclone-story-tools" / "references"
    standard=(base / "workflow-checklists.md").read_text(encoding="utf-8-sig")
    template=(base / "part-review.md").read_text(encoding="utf-8-sig")
    if "Motion Face" not in standard or "โหลดใบตรวจกลาง" not in template:
        raise ValueError("ใบตรวจกลางไม่ตรงกับรูปแบบรายงาน")
    return standard, template


def main():
    p=argparse.ArgumentParser(description=__doc__)
    cmd=p.add_subparsers(dest="action",required=True)
    x=cmd.add_parser("init");x.add_argument("path",type=Path);x.add_argument("story");x.add_argument("part");x.add_argument("--fps",type=int,default=60)
    x=cmd.add_parser("update");x.add_argument("path",type=Path);x.add_argument("row",type=Path)
    x=cmd.add_parser("check");x.add_argument("path",type=Path);x.add_argument("--ready",action="store_true")
    x=cmd.add_parser("table");x.add_argument("path",type=Path)
    x=cmd.add_parser("chat");x.add_argument("path",type=Path);x.add_argument("--detail",action="store_true")
    a=p.parse_args()
    if a.action=="init":
        if a.path.exists(): p.error("บันทึกนี้มีแล้ว ให้เปิดอ่านก่อนแก้")
        save(a.path,initialize(a.story,a.part,a.fps))
    elif a.action=="update":
        save(a.path, update(read(a.path),json.loads(a.row.read_text(encoding="utf-8-sig"))))
    elif a.action=="check":
        d=read(a.path);print(f"OK: {len(d['rows'])} rows; {sum(r['check']=='fail' for r in d['rows'])} failed")
        if a.ready:
            missing, pending = readiness(d)
            if missing or pending:
                p.exit(2, "Not ready: " + ", ".join(missing + pending) + chr(10))
            print("Evidence ready; user render approval is still required.")
    elif a.action=="chat":
        load_central_standard()
        print(chat(read(a.path)) if a.detail else chat_compact(read(a.path), standards_loaded=True))
    else:
        write(a.path.with_suffix(".html"),render(read(a.path)))
if __name__=="__main__":
    main()
