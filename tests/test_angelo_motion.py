import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "angelo_motion.py"
spec = importlib.util.spec_from_file_location("local_angelo_motion", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class AngeloMotionTests(unittest.TestCase):
    def test_existing_baked_action_requires_explicit_rig_and_actor(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/"walk.blend"
            src.touch()
            args=["--reuse-blend",str(src)]
            for extra in ([],["--actor","Rig"],["--rig","target.blend"]):
                with self.assertRaises(ValueError):mod.parse(args+extra)
            args+=["--rig","target.blend","--actor","Rig"]
            self.assertEqual(mod.parse(args).reuse_blend,src)
            for extra in (["generate"],["--reuse","walk.npz"],["--base-from","other.blend"]):
                with self.assertRaises(ValueError):mod.parse(args+extra)
    def test_simple_one_prompt(self):
        opts = mod.parse(["A gentle seated nod", "--seconds", "6"])
        self.assertEqual(opts.seconds, 6)
        self.assertEqual(opts.rig, mod.BASE)
        self.assertFalse(opts.keep_root)

    def test_out_of_range_is_rejected_without_calling_runtime(self):
        for value in ("0", "10.01", "nan", "inf"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                mod.parse(["A seated nod", "--seconds", value])
        with self.assertRaises(ValueError):
            mod.parse(["a" * 401])
        with self.assertRaises(ValueError):
            mod.parse(["A seated nod", "--reuse", "some.npz"])

    def test_dotted_project_label_is_not_the_extension(self):
        for p in ("5.2 - seated", "5.2 - seated.npz", "5.2 - seated.json"):
            with self.subTest(p=p):
                stem = mod.clipstem(p)
                self.assertEqual(mod.pair(stem, ".json").name, "5.2 - seated.json")

    def test_existing_delivery_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); rig = root / "rig.blend"; rig.write_bytes(b"local")
            out = root / "delivery"; out.mkdir()
            previous = out / "motion.fbx"; previous.write_bytes(b"keep")
            with patch.object(mod, "locations", return_value=(root,root,root,root)):
                with self.assertRaisesRegex(ValueError, "already contains"):
                    mod.run_cli(["A seated nod", "--rig", str(rig), "--out", str(out)])
            self.assertEqual(previous.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()

