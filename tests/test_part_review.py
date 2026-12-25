import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

spec = importlib.util.spec_from_file_location("part_review", Path(__file__).resolve().parents[1] / "mcp_server/openplugin/part_review.py")
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)

class PartReviewTest(unittest.TestCase):
    def setUp(self):
        self.doc = review.initialize("ตัวอย่าง", "2", 60)

    def test_initial_template_cannot_claim_pass(self):
        self.assertEqual({x["group"] for x in self.doc["rows"]}, set(review.GROUPS))
        with self.assertRaises(ValueError):
            review.update(self.doc, dict(id="sound", check="pass_", review="อ้างว่าผ่าน"))

    def test_no_applied_without_evidence(self):
        with self.assertRaises(ValueError):
            review.update(self.doc, dict(id="camera", state="applied", frames=[0,60], detail="ตัวอย่าง", revision="v1"))

    def test_update_invalidates_previous_review(self):
        review.update(self.doc, dict(id="sound", state="applied", frames=[0,60], detail="หนึ่งแทร็ก",
            evidence="iClone", revision="v1", check="pass_", review="เล่นฟังแล้ว"))
        review.update(self.doc, dict(id="sound", revision="v2"))
        row = next(r for r in self.doc["rows"] if r["id"] == "sound")
        self.assertEqual((row["state"], row["check"], row["review"]), ("applied", "pending", ""))

    def test_json_html_round_trip_and_escape(self):
        with TemporaryDirectory() as directory:
            f = Path(directory) / "test.json"
            self.doc["story"] = "<ท่อนทดสอบ>"
            review.save(f, self.doc)
            self.assertEqual(review.read(f), self.doc)
            self.assertIn("&lt;ท่อนทดสอบ&gt;", f.with_suffix(".html").read_text(encoding="utf-8"))
            self.assertEqual(review.timestamp(2396,60), "00:39.933")

    def test_chat_has_nine_numbered_steps(self):
        lines = review.chat(self.doc).splitlines()
        self.assertEqual([int(x.split(".",1)[0]) for x in lines if x[:1].isdigit()], list(range(1,10)))
        self.assertIn("Motion Face", lines[5])
