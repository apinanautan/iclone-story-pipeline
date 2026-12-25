"""Local, owner-entered Shot List notes. Never sync chat or change production state."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
from contextlib import contextmanager
import uuid
import json
import os
from pathlib import Path
import sqlite3
import tkinter as tk
from tkinter import ttk


def db_path() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "Studio Hub" / "Memory" / "shot-notes.sqlite3"


def recent_stories(db):
    db = Path(db).absolute()
    if not db.is_file():
        return []
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=2)) as con:
        return [r[0] for r in con.execute("SELECT story FROM shot_notes GROUP BY story ORDER BY MAX(saved) DESC, MAX(id) DESC LIMIT 70")]


@contextmanager
def observe(action):
    """Publish only actual local command lifecycle, never the note/arguments."""
    try:
        from . import workspace_angelo_activity as obs
    except ImportError:
        import workspace_angelo_activity as obs
    root = Path(__file__).resolve().parents[1]
    fields = dict(source="memory_cli", call_id=uuid.uuid4().hex,
                  tool_id="studio-shot-memory", tool="Memory", operation=action,
                  scope={"label":"กำลังใช้ Memory"}, **obs.identity())
    obs._event(root, "workspace_tool_started", **fields)
    status = "failed"
    try:
        yield
        status = "completed"
    finally:
        obs._event(root, "workspace_tool_finished", status=status, **fields)


def clean(value, limit, required=False):
    value = " ".join(str(value or "").split())
    if (required and not value) or len(value) > limit or "\x00" in value:
        raise ValueError(f"กรอกข้อความให้ครบและไม่เกิน {limit} ตัวอักษร")
    return value


def scope(story, part="", shot=""):
    story, part, shot = clean(story, 100, True), clean(part, 6), clean(shot, 64)
    if part:
        if not part.isascii() or not part.isdigit() or int(part) < 1:
            raise ValueError("เลขท่อนต้องเป็นจำนวนเต็มบวก")
        part = str(int(part))
    return story, part, shot


def save_note(db, story, part, shot, note, *, note_id=None):
    story, part, shot = scope(story, part, shot)
    note, db = clean(note, 240, True), Path(db)
    saved = datetime.now(timezone.utc).isoformat(timespec="seconds")
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db, timeout=2)) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS shot_notes (id INTEGER PRIMARY KEY, story TEXT NOT NULL, part TEXT NOT NULL, shot TEXT NOT NULL, note TEXT NOT NULL, saved TEXT NOT NULL)")
        if note_id is None:
            return con.execute("INSERT INTO shot_notes(story,part,shot,note,saved) VALUES (?,?,?,?,?)",
                               (story, part, shot, note, saved)).lastrowid
        cur = con.execute("UPDATE shot_notes SET note=?,saved=? WHERE id=? AND story=? AND part=? AND shot=?",
                          (note, saved, note_id, story, part, shot))
        if cur.rowcount != 1:
            raise ValueError("โน้ตไม่ได้อยู่ในเรื่อง ท่อน และช็อตที่เลือก")
        return note_id


def list_notes(db, story, part="", shot="", *, limit=200):
    story, part, shot = scope(story, part, shot)
    db = Path(db).absolute()
    if not db.is_file():
        return []
    clauses, values = ["story=?"], [story]
    for field, value in (("part", part), ("shot", shot)):
        if value:
            clauses.append(field + "=?")
            values.append(value)
    if not 1 <= limit <= 500:
        raise ValueError("invalid limit")
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=2)) as con:
        con.row_factory = sqlite3.Row
        return [dict(row) for row in con.execute(
            "SELECT id,story,part,shot,note,saved FROM shot_notes WHERE " + " AND ".join(clauses)
            + " ORDER BY saved DESC,id DESC LIMIT ?", (*values, limit))]


class Panel:
    def __init__(self, app, tabs, *, db=None):
        self.app, self.tabs = app, tabs
        self.db = Path(db) if db is not None else db_path()
        self.frame = ttk.Frame(tabs, padding=8)
        tabs.insert(1, self.frame, text="Memory")
        self.story, self.part, self.shot, self.note = [tk.StringVar(master=app) for _ in range(4)]
        self.status = tk.StringVar(master=app, value="โน้ตสั้นแยกตามเรื่องและช็อต • เก็บในเครื่อง")
        self.active_id = None
        self.edit_scope = None
        self.rows = {}
        self.db_changed_at = self.db_stamp()
        bar = ttk.Frame(self.frame); bar.pack(fill="x")
        for label, var, width in (("เรื่อง", self.story, 17), ("ท่อน", self.part, 4), ("ช็อต", self.shot, 10)):
            ttk.Label(bar, text=label).pack(side="left", padx=(0, 3))
            if var is self.story:
                ent = self.story_picker = ttk.Combobox(bar, textvariable=var, width=width, postcommand=self.update_stories)
                ent.bind("<<ComboboxSelected>>", self.refresh)
            else:
                ent = ttk.Entry(bar, textvariable=var, width=width)
            ent.pack(side="left", padx=(0, 6))
            ent.bind("<Return>", self.refresh)
        ttk.Button(bar, text="งานนี้", command=self.current).pack(side="left")
        ttk.Button(bar, text="ดูโน้ต", command=self.refresh).pack(side="left", padx=(4, 0))

        frame = ttk.Frame(self.frame); frame.pack(fill="both", expand=True, pady=6)
        self.grid = ttk.Treeview(frame, columns=("part", "shot", "note"), show="headings", selectmode="browse", height=4)
        for key, label, width in (("part", "ท่อน", 45), ("shot", "ช็อต", 84), ("note", "โน้ตสั้น", 340)):
            self.grid.heading(key, text=label)
            self.grid.column(key, width=width, minwidth=32, stretch=key == "note")
        self.grid.pack(side="left", fill="both", expand=True)
        rail = ttk.Scrollbar(frame, orient="vertical", command=self.grid.yview); rail.pack(side="right", fill="y")
        self.grid.configure(yscrollcommand=rail.set)
        self.grid.bind("<<TreeviewSelect>>", self.show_selected)
        self.grid.bind("<Double-1>", self.edit)

        row = ttk.Frame(self.frame); row.pack(fill="x")
        self.entry = ttk.Entry(row, textvariable=self.note); self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", self.save)
        ttk.Button(row, text="บันทึก", command=self.save).pack(side="left", padx=5)
        ttk.Button(row, text="แก้โน้ต", command=self.edit).pack(side="left")
        ttk.Button(row, text="ใหม่", command=self.new_note).pack(side="left")
        ttk.Label(self.frame, textvariable=self.status, style="Sub.TLabel", wraplength=535).pack(fill="x", pady=(5,0))
        tabs.bind("<<NotebookTabChanged>>", self.on_tab, add="+")
        self.frame.after(650, self.watch_notes)

    def db_stamp(self):
        try:
            return self.db.stat().st_mtime_ns
        except OSError:
            return None

    def update_stories(self):
        try:
            found = recent_stories(self.db)
        except (sqlite3.Error, OSError):
            found = []
        self.story_picker.configure(values=found)
        return found

    def watch_notes(self):
        stamp = self.db_stamp()
        if stamp != self.db_changed_at and self.tabs.select() == str(self.frame) and not self.note.get():
            self.db_changed_at = stamp
            self.on_tab()
            self.refresh()
        self.frame.after(650, self.watch_notes)

    def on_tab(self, _event=None):
        if self.tabs.select() == str(self.frame) and not self.story.get() and not self.note.get():
            found = self.update_stories()
            if found:
                self.story.set(found[0])
                self.refresh()
            else:
                self.current()

    def current(self):
        if self.note.get().strip():
            self.status.set("บันทึกหรือกด ‘ใหม่’ ก่อนเปลี่ยนเรื่อง")
            return
        mode, ctx = self.app.catalog_prompt_context()
        story = ctx.get("story", "")
        if mode == "CC5":
            story = self.app.memory_story_title(story)
        self.story.set(story)
        self.part.set(str(ctx.get("part", "")) if mode == "iClone" else "")
        self.shot.set("")
        self.refresh()

    def form_scope(self):
        return scope(self.story.get(), self.part.get(), self.shot.get())

    def refresh(self, _event=None):
        stale = self.grid.get_children()
        if stale:
            self.grid.delete(*stale)
        self.rows = {}
        if not self.story.get().strip():
            self.status.set("เลือกหรือพิมพ์ชื่อเรื่อง • เว้นท่อน/ช็อตเพื่อดูทุกโน้ตในเรื่อง")
            return
        try:
            self.rows = {str(n["id"]): n for n in list_notes(self.db, *self.form_scope())}
        except (ValueError, sqlite3.Error, OSError):
            self.status.set("อ่านโน้ตไม่ได้ ตรวจชื่อเรื่อง เลขท่อน และสิทธิ์เขียนไฟล์")
            return
        for uid, item in self.rows.items():
            self.grid.insert("", "end", iid=uid, values=(item["part"] or "–", item["shot"] or "ทั้งเรื่อง/ท่อน", item["note"]))
        self.status.set(f"{len(self.rows)} โน้ต • ดับเบิลคลิกเพื่อแก้")

    def selected_row(self):
        selected = self.grid.selection()
        return self.rows.get(selected[0]) if selected else None

    def show_selected(self, _event=None):
        item = self.selected_row()
        if item and self.active_id is None:
            self.status.set(item["note"])

    def edit(self, _event=None):
        item = self.selected_row()
        if item and (not self.note.get().strip() or self.active_id == item["id"]):
            self.active_id = item["id"]
            self.edit_scope = (item["story"], item["part"], item["shot"])
            self.story.set(item["story"]); self.part.set(item["part"]); self.shot.set(item["shot"])
            self.note.set(item["note"])
            self.entry.focus_set()
            self.status.set("แก้โน้ตเดิม • กดบันทึกเพื่อเก็บ หรือกด ‘ใหม่’ เพื่อยกเลิก")
        elif item:
            self.status.set("บันทึกโน้ตที่กำลังพิมพ์หรือกด ‘ใหม่’ ก่อนแก้โน้ตอื่น")

    def new_note(self):
        self.active_id = self.edit_scope = None
        self.note.set("")
        self.entry.focus_set()
        self.status.set("พิมพ์โน้ตสั้น ๆ ไม่เกิน 240 ตัวอักษร")

    def save(self, _event=None):
        try:
            current = self.form_scope()
            if self.active_id is not None and current != self.edit_scope:
                raise ValueError("เรื่อง ท่อน หรือช็อตเปลี่ยนแล้ว กด ‘ใหม่’ เพื่อเพิ่มโน้ตแทน")
            uid = save_note(self.db, *current, self.note.get(), note_id=self.active_id)
        except (ValueError, sqlite3.Error, OSError) as exc:
            self.status.set(str(exc) if isinstance(exc, ValueError) else "บันทึกไม่ได้ โน้ตที่พิมพ์ยังอยู่")
            return
        self.new_note()
        self.refresh()
        if self.grid.exists(str(uid)):
            self.grid.see(str(uid))
        self.status.set("บันทึกแล้ว • เปิด Studio Hub ใหม่ก็ยังอยู่")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "add"))
    parser.add_argument("--story", required=True)
    parser.add_argument("--part", default="")
    parser.add_argument("--shot", default="")
    parser.add_argument("--note")
    args = parser.parse_args(argv)
    try:
        with observe(args.action):
            if args.action == "add":
                uid = save_note(db_path(), args.story, args.part, args.shot, args.note)
                result = {"saved": True, "id": uid}
            else:
                result = {"notes": list_notes(db_path(), args.story, args.part, args.shot)}
            print(json.dumps(result, ensure_ascii=True))
    except (ValueError, sqlite3.Error, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

