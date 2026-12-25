import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from workspace_angelo_manifest import progress
from workspace_angelo_activity import render_receipts

class ManifestTests(unittest.TestCase):
    def test_render_encode_done_and_bad_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "Shot 01"
            folder.mkdir()
            manifest = root / "Frames manifest.json"
            manifest.write_text(json.dumps([{"image":"Shot 01/f0000.jpg"},{"image":"Shot 01/f0002.jpg"}]))
            state = root / "Render state.json"
            def stage(value, **more):
                state.write_text(json.dumps(dict(stage=value, expected_frames=2, date_unix=42, **more)))
            stage("rendering direct per scene with approved grade")
            (folder / "f0000.jpg").write_bytes(b"x")
            (folder / "f0100.jpg").write_bytes(b"extra")
            self.assertEqual(progress(root,42),("rendering",1,2))
            with self.assertRaises(ValueError):
                progress(root,72)
            (folder / "f0002.jpg").write_bytes(b"x")
            stage("frames complete")
            self.assertEqual(progress(root,42),("encoding",2,2))
            stage("verified MP4",decoded_frames=2,bytes=100)
            self.assertEqual(progress(root,42),("done",2,2))
            manifest.write_text(json.dumps([{"image":"../../a.jpg"},{"image":"Shot 01/f0002.jpg"}]))
            with self.assertRaises(ValueError):
                progress(root,42)

    def test_both_readers_keep_independent_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name,job in (("current.json","a"*32),("observed-manifest.json","b"*32)):
                (root/name).write_text(json.dumps(dict(state="done",job_id=job,updated=1)))
            self.assertEqual([r["call_id"] for r in render_receipts(root)],["a"*32,"b"*32])

