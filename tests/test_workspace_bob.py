import json
import struct
import tempfile
import unittest
from pathlib import Path
from scripts.workspace_bob import glb_summary, save_no_replace


class BobBoundaryTests(unittest.TestCase):
    def test_scene_glb_requires_mesh(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.glb"
            def write(meshes):
                body = json.dumps({"asset": {"version": "2.0"}, "meshes": meshes}).encode()
                body += b" " * (-len(body) % 4)
                p.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 20 + len(body), len(body), b"JSON") + body)
            write([])
            with self.assertRaises(ValueError):
                glb_summary(p)
            write([{"primitives": [{"attributes": {}}]}])
            self.assertEqual(glb_summary(p)["meshes"], 1)

    def test_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "a").write_bytes(b"new")
            (p / "b").write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                save_no_replace(p / "a", p / "b")
            self.assertEqual((p / "b").read_bytes(), b"existing")
            save_no_replace(p / "a", p / "c")
            self.assertEqual((p / "c").read_bytes(), b"new")

