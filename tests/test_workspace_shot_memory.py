import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import workspace_shot_memory as m


class ShotNotes(unittest.TestCase):
    def test_persistence_and_exact_part_and_shot_filter(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "memory.sqlite3"
            self.assertEqual(m.list_notes(db, "ลูกเทวดา", "7"), [])
            self.assertFalse(db.exists())
            m.save_note(db, "ลูกเทวดา", "07", "T7_C03", "พักสายตาก่อน\nยิ้ม")
            m.save_note(db, "ลูกเทวดา", "7", "T7_C02", "ไม่ซูมซ้ำ")
            m.save_note(db, "อีกเรื่อง", "7", "T7_C03", "คนละเรื่อง")
            self.assertEqual([r["note"] for r in m.list_notes(db, "ลูกเทวดา", "7", "T7_C03")], ["พักสายตาก่อน ยิ้ม"])
            self.assertEqual(len(m.list_notes(db, "ลูกเทวดา")), 2)

    def test_scoped_edit_cannot_write_into_different_shot(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "memory.sqlite3"
            n = m.save_note(db, "เรื่อง", 1, "C02", "โน้ตเดิม")
            with self.assertRaises(ValueError):
                m.save_note(db, "เรื่อง", 1, "C03", "ผิดช็อต", note_id=n)
            m.save_note(db, "เรื่อง", 1, "C02", "โน้ตใหม่", note_id=n)
            self.assertEqual(m.list_notes(db, "เรื่อง")[0]["note"], "โน้ตใหม่")

    def test_validation_and_cli_reopen(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "memory.sqlite3"
            with self.assertRaises(ValueError):
                m.save_note(db, "เรื่อง", "0", "", "invalid")
            with self.assertRaises(ValueError):
                m.save_note(db, "เรื่อง", "", "", "a" * 241)
            env = dict(os.environ, LOCALAPPDATA=temp, ICLONE_WORKSPACE_OBSERVATION="0")
            src = str(Path(m.__file__).resolve())
            subprocess.run([sys.executable, src, "add", "--story", "Film", "--part", "2", "--shot", "C03", "--note", "test note"], env=env, check=True, capture_output=True)
            result = subprocess.run([sys.executable, src, "list", "--story", "Film", "--part", "2"], env=env, check=True, capture_output=True, text=True)
            self.assertIn("test note", result.stdout)


if __name__ == "__main__":
    unittest.main()

