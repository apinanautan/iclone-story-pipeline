import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from mcp_server.openplugin import storyboard_sketch as tool

class StoryboardSketchTests(unittest.TestCase):
    def test_all_shots_reuse_and_source_protection(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"stories").mkdir();(root/"parts").mkdir()
            (root/"stories/Film.json").write_text(json.dumps({"name":"Film","parts":[{"n":4}]}),encoding="utf-8")
            p=root/"parts/Film_4.json"
            shots=[{"id":f"T4_C{i+1:02d}","frames":[i*60,i*60+59],"subject":"An abstract scene","size":"MS","focal":50,"acting":[{"actor":"A","visible":True,"screen_position":"left","start_pose":"sitting"},{"actor":"B","visible":False,"screen_position":"right"}]} for i in range(8)]
            spec={"story":"Film","part":4,"fps":60,"shots":shots};p.write_text(json.dumps(spec),encoding="utf-8");before=p.read_bytes()
            r=tool.run(root,"Film",4,action="inspect")
            self.assertFalse((root/"workspace_outputs").exists())
            self.assertEqual(r["shot_count"],8)
            r=tool.run(root,"Film",4)
            self.assertEqual(len(r["pages"]),2)
            m=json.loads(Path(r["manifest"]).read_text(encoding="utf-8"))
            self.assertEqual(len(m["entries"]),8)
            self.assertEqual([a["name"] for a in m["entries"][0]["actors"]],["A"])
            with Image.open(Path(r["html"]).parent/"T4_C01.png") as im:
                self.assertEqual(im.size,(2400,1758))
                self.assertAlmostEqual(im.info["dpi"][0],300,places=1)
            with Image.open(Path(r["html"]).parent/r["pages"][0]) as im:
                self.assertAlmostEqual(im.info["dpi"][0],300,places=1)
            self.assertEqual(r["speech_requirements"]["status"],"unknown")
            self.assertEqual(tool.run(root,"Film",4)["status"],"reused")
            self.assertEqual(p.read_bytes(),before)
            self.assertFalse(r["qa_pass"])
            self.assertFalse(r["scene_changed"])
            self.assertEqual(tool.run(root,"Film",4,shot="T4_C02")["shot_count"],1)
            with self.assertRaises(ValueError):tool.run(root,"../Film",4)
            with self.assertRaises(ValueError):tool.run(root,"Film",5)
            with self.assertRaises(ValueError):tool.run(root,"Film",4,shot="missing")
            shots[0]["subject"]="Changed plan";p.write_text(json.dumps(spec),encoding="utf-8")
            self.assertNotEqual(tool.run(root,"Film",4)["revision"],r["revision"])
            (Path(r["html"]).parent/"T4_C01.png").write_bytes(b"changed")
            p.write_bytes(before)
            with self.assertRaises(ValueError):tool.run(root,"Film",4)

    def test_overview_prefers_bound_images_and_invalidates_changed_art(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"stories").mkdir();(root/"parts").mkdir()
            (root/"stories/Film.json").write_text(json.dumps({"name":"Film","parts":[{"n":6}]}),encoding="utf-8")
            art=root/"approved.png"
            Image.new("RGB",(320,180),(210,36,28)).save(art)
            p=root/"parts/Film_6.json"
            p.write_text(json.dumps(dict(story="Film",part=6,fps=60,shots=[
                dict(id="T6_C01",frames=[0,59],subject="Home",board_image="approved.png"),
                dict(id="T6_C02",frames=[60,119],subject="Illustrative fallback",board_image="../outside.png"),
            ])),encoding="utf-8")
            original=p.read_bytes()
            r=tool.run(root,"Film",6)
            self.assertEqual(r["overview_fallback_shots"],1)
            f=Path(r["overview"])
            with Image.open(f) as overview:
                self.assertEqual(overview.size,(1640,675))
                red,green,blue=overview.getpixel((260,280))
                self.assertGreater(red,4*green)
            self.assertEqual(tool.run(root,"Film",6)["overview"],str(f))
            Image.new("RGB",(320,180),(20,50,200)).save(art)
            newer=tool.run(root,"Film",6)
            self.assertNotEqual(newer["revision"],r["revision"])
            self.assertEqual(p.read_bytes(),original)

    def test_existing_timed_speech_in_sketch_manifest(self):
        import wave
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"stories").mkdir();(root/"parts").mkdir()
            (root/"stories/Film.json").write_text(json.dumps({"name":"Film","parts":[{"n":4}]}),encoding="utf-8")
            with wave.open(str(root/"cut.wav"),"wb") as w:
                w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b"\0\0"*8000)
            transcript={"len":1,"segments":[{"t":[0,1],"text":"Hello","who":"A"}]}
            tr=root/"cut.json";tr.write_text(json.dumps(transcript),encoding="utf-8")
            spec={"story":"Film","part":4,"fps":60,"wav":"cut.wav","shots":[{"id":"T4_C01","frames":[0,59],"subject":"Dialogue","size":"MS","acting":[{"actor":"A","beats":[{"frames":[0,59],"speech":{"mode":"dialogue","segment_ids":[1]}}]}]}]}
            p=root/"parts/Film_4.json";p.write_text(json.dumps(spec),encoding="utf-8");before=p.read_bytes()
            r=tool.run(root,"Film",4)
            m=json.loads(Path(r["manifest"]).read_text(encoding="utf-8"))
            self.assertEqual(r["speech_requirements"]["status"],"required")
            self.assertEqual(m["entries"][0]["lip_sync_windows"][0]["audio_windows"][0]["frames"],[0,59])
            self.assertFalse(m["entries"][0]["lip_sync_windows"][0]["speaker_check_required"])
            transcript["segments"][0]["who"]="unverified";tr.write_text(json.dumps(transcript),encoding="utf-8")
            new=tool.run(root,"Film",4,action="inspect")
            self.assertNotEqual(new["revision"],r["revision"])
            self.assertTrue(new["speech_requirements"]["windows"][0]["speaker_check_required"])
            self.assertEqual(p.read_bytes(),before)

if __name__=="__main__":unittest.main()
