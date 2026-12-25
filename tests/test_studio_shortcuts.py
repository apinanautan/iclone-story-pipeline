import unittest
from pathlib import Path
from mcp_server.openplugin import studio_shortcuts as m
ROOT=Path(__file__).resolve().parents[1]
class ShortcutTests(unittest.TestCase):
    def test_conflict(self):
        r=m.lookup(ROOT,"both","Ctrl + Shift + D")
        self.assertEqual({(x["app"],x["id"]) for x in r["matches"]},{("iclone8","duplicate_object"),("cc5","increase_subdivision")})
        self.assertTrue(r["ambiguous"])
        self.assertIn("subdivision",m.lookup(ROOT,"cc5","duplicate actor")["note"])
    def test_focus_and_no_dispatch(self):
        r=m.lookup(ROOT,"iclone8","copy key","timeline")
        self.assertEqual(r["matches"][0]["default_keys"],"Ctrl+C")
        self.assertEqual(m.lookup(ROOT,"iclone8","Ctrl+B","timeline")["matches"][0]["id"],"break_clip")
        self.assertEqual(m.lookup(ROOT,"iclone8","Ctrl+B","viewport")["matches"][0]["id"],"isolate_object")
        self.assertFalse(r["key_sent"])
        self.assertFalse(r["dispatch_authorized"])
        self.assertFalse(r["matches"][0]["ready_to_send"])
    def test_pagination_and_reject(self):
        r=m.lookup(ROOT,"both",limit=1)
        self.assertGreater(r["catalog_count"],100);self.assertTrue(r["truncated"])
        self.assertNotEqual(r["matches"],m.lookup(ROOT,"both",limit=1,offset=1)["matches"])
        with self.assertRaises(ValueError):m.lookup(ROOT,"photoshop")
        with self.assertRaises(ValueError):m.lookup(ROOT,"cc5",context="timeline")
        with self.assertRaises(ValueError):m.lookup(ROOT,"cc5",limit=201)
if __name__=="__main__":unittest.main()
