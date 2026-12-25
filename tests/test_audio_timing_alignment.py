import importlib.util
import json,random,tempfile,unittest,wave,struct
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location("audio_timing_live",ROOT/"mcp_server/openplugin/live_standard.py")
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class AudioTiming(unittest.TestCase):
    def test_exact_trim_and_actual_mix(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);folder=root/"deliverables"/"demo"/"ท่อน1_สตอรี่บอร์ด";folder.mkdir(parents=True)
            rate=8000;rand=random.Random(77);samples=[rand.randint(-16000,16000) for _ in range(rate*6)]
            def wav(p,s):
                with wave.open(str(p),"wb") as f:
                    f.setparams((1,2,rate,0,"NONE","not compressed"))
                    f.writeframes(struct.pack("<"+"h"*len(s),*s))
            full=root/"full.wav";cut=folder/"after.wav";mix=root/"actual.wav"
            wav(full,samples);wav(cut,samples[rate*2:]);wav(mix,samples[rate*2:]+[0]*(rate*2))
            full.with_suffix(".json").write_text(json.dumps({"len":6,"segments":[{"t":[0,2],"text":"removed"},{"t":[2,4],"text":"birth"},{"t":[4,6],"text":"gifts"}]}),encoding="utf-8")
            inv={"clips":[{"name":"after","speed":100,"x":0}],"uncertain":[]}
            spec={"story":"demo","part":1,"fps":60,"length_seconds":6,"shots":[{"frames":[0,359]}]}
            v=m._audio_timing_alignment(root,spec,mix,full,full,inv,60,[0,359])
            self.assertFalse(v["plan_compatible"]);self.assertEqual(v["source_offset_frames"],120)
            self.assertEqual(v["beats"][0]["native_frames"],[0,119])
            spec.update(length_seconds=4,shots=[{"frames":[0,239]}])
            v=m._audio_timing_alignment(root,spec,mix,cut,full,inv,60,[0,359])
            self.assertTrue(v["plan_compatible"]);self.assertFalse(v["range_matches"])
            wav(mix,samples[rate*2:]+samples[:rate*2])
            self.assertFalse(m._audio_timing_alignment(root,spec,mix,cut,full,inv,60,[0,359])["plan_compatible"])
            wav(mix,samples[:rate*4])
            self.assertFalse(m._audio_timing_alignment(root,spec,mix,cut,full,inv,60,[0,239])["plan_compatible"])
            wav(mix,samples[rate*2:])
            self.assertFalse(m._audio_timing_alignment(root,spec,mix,cut,full,dict(inv,clips=inv["clips"]*2),60,[0,239])["plan_compatible"])
            self.assertTrue(m._audio_timing_alignment(root,spec,mix,cut,full,inv,60,[0,239])["range_matches"])
    def test_switcher_readback(self):
        spec={"shots":[{"id":"one","frames":[0,119]},{"id":"birth","native_camera_name":"Crib","frames":[120,239]},{"id":"parents","frames":[240,359]}]}
        v=m._native_cut_alignment(spec,[["one",0],["Crib",119],["parents",310]])
        self.assertFalse(v["matches"]);self.assertEqual(v["rows"][2]["delta_frames"],70)
        self.assertTrue(m._native_cut_alignment(spec,[["one",0],["Crib",119],["parents",240]])["matches"])
        self.assertEqual(m._native_cut_alignment(spec,[["one",0],["Crib",119]])["rows"][2]["status"],"missing")
if __name__=="__main__":unittest.main()
