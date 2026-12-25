import json, tempfile, unittest, wave, copy
from pathlib import Path
from mcp_server.openplugin import storyboard_plan as b

class DirectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.wav=self.root/"cut.wav"
        with wave.open(str(self.wav),"wb") as a:
            a.setparams((1,2,8000,0,"NONE","not compressed"));a.writeframes(b"\x00\x00"*8000)
        self.seg=[{"t":[0,1],"text":"exact source","who":"A"}]
        self.wav.with_suffix(".json").write_text(json.dumps({"len":1,"segments":self.seg}),encoding="utf-8")
        # Existing owner only checks path/suffix for a board; real pixels/identity require visual review.
        self.art=self.root/"board.png";self.art.write_bytes(b"fixture")
        self.sh={"id":"C01","frames":[0,59],"t":[0,1],"subject":"fixture",
            "size":"MS","focal":50,"angle":"eye level","move":4,"framing":"A center",
            "show_feet":False,"dof":{"enabled":True,"focus":"A","reason":"face"},
            "camera_move_note":"gentle dolly toward A","camera_path":[{"frame":0,"intent":"start frame"},{"frame":59,"intent":"end frame"}],
            "focal_keys":[{"frame":0,"mm":50},{"frame":59,"mm":52}],"focus_keys":[{"frame":0,"focus":"A"}],
            "lighting_note":"existing daylight","board_image":"board.png","props":["Cup"],
            "prop_actions":[{"prop":"Cup","frames":[0,59],"actor":"A","action":"hold","contact":"right palm"}],
            "continuity":{"start":"seated from previous","end":"seated, cup held","cut_reason":"dialogue beat"},
            "tool_routes":[{"tool":"scene_command","purpose":"scoped camera"}],"qa":["cup grip and face visible"],
            "acting":[{"actor":"A","action":"listen then speak","visible":True,"screen_position":"center","body_mode":"motion","travel":False,
                "motion_source":"existing speaking motion","face_required":True,"look_at":"listener","start_position":"chair","end_position":"chair",
                "start_pose":"seated","end_pose":"seated","beats":[{"frames":[0,59],"action":"speak","gaze":"listener","expression":"calm","hands":"right holds cup","feet":"still","speech":{"mode":"dialogue","segment_ids":[1]}}]}]}
        self.spec={"story":"fixture","part":1,"fps":60,"direction_version":2,"wav":str(self.wav),"scene":"room","lines":self.seg,"shots":[self.sh],"board":["board.png"]}
    def test_preserves_actual_direction(self):
        r=b.inspect(self.root,self.spec)
        self.assertTrue(r["ready"],r["issues"]);c=r["cards"][0]["execution"]
        self.assertEqual(c["camera"]["focal_keys"],self.sh["focal_keys"])
        self.assertEqual(c["actors"][0]["beats"],self.sh["acting"][0]["beats"])
        self.assertEqual(c["prop_actions"],self.sh["prop_actions"])
        self.assertEqual(c["lighting"]["note"],self.sh["lighting_note"])
        self.assertEqual(c["continuity"],self.sh["continuity"])
        self.assertEqual(c["scene"],"room")
        self.assertFalse(r["direction_validation"]["native_qa"])
        self.assertEqual(r["cards"][0]["transcript"][0]["who"],"A")
    def test_incomplete_new_plan_blocks(self):
        self.sh.pop("continuity");self.sh["acting"][0]["beats"][0]["frames"]=[1,59]
        r=b.inspect(self.root,self.spec);self.assertFalse(r["ready"]);self.assertIn("continuity",str(r["issues"]))
        self.assertIn("chronological",str(r["issues"]))
    def test_wrong_dialogue_key_and_prop_block(self):
        self.sh["acting"][0]["beats"][0]["speech"]["segment_ids"]=[2]
        self.sh["focal_keys"][1]["frame"]=60;self.sh["prop_actions"][0]["prop"]="Wrong"
        r=b.inspect(self.root,self.spec);self.assertFalse(r["ready"])
        for token in ("dialogue segment","focal_keys","prop action"):self.assertIn(token,str(r["issues"]))
    def test_missing_audio_keeps_draft_not_pass(self):
        self.wav.unlink()
        r=b.inspect(self.root,self.spec,prepare=True)
        self.assertFalse(r["ready"]);self.assertFalse(r["lines_exact"]);self.assertEqual(r["audio_status"],"blocked")
        self.assertEqual(len(r["cards"]),1);self.assertEqual(r["cards"][0]["transcript"],[])
        self.assertIsNone(r["draft"]);self.assertIsNone(r["duration_seconds"])
    def test_legacy_recorded_is_explicit_and_not_v2_approval(self):
        self.spec.pop("direction_version");self.sh.pop("continuity")
        self.assertFalse(b.inspect(self.root,self.spec)["ready"])
        r=b.inspect(self.root,self.spec,legacy_recorded=True)
        self.assertTrue(r["ready"],r["issues"])
        self.assertEqual(r["direction_validation"]["status"],"legacy_recorded_unbound")
        self.assertTrue(r["direction_validation"]["issues"])
        self.spec["direction_version"]=2
        self.assertFalse(b.inspect(self.root,self.spec,legacy_recorded=True)["ready"])
    def test_no_cast_insert_does_not_need_fabricated_actor(self):
        self.sh["acting"]=[];self.sh["no_cast_reason"]="cup insert; no people visible"
        self.sh["props"]=[];self.sh["prop_actions"]=[]
        self.assertTrue(b.inspect(self.root,self.spec)["ready"])
        self.sh.pop("no_cast_reason");self.assertFalse(b.inspect(self.root,self.spec)["ready"])
    def test_revision_html_is_escaped_and_not_overwritten(self):
        self.sh["qa"]=["<test>"]
        a=b.inspect(self.root,self.spec,prepare=True);path=self.root/a["draft"];old=path.read_bytes()
        self.assertIn(b"&lt;test&gt;",old);self.assertEqual(b.inspect(self.root,self.spec,prepare=True)["draft"],a["draft"])
        self.sh["qa"]=["second revision"];r=b.inspect(self.root,self.spec,prepare=True)
        self.assertNotEqual(a["draft"],r["draft"]);self.assertEqual(path.read_bytes(),old)
    def test_new_board_needs_exact_image_not_generic_board(self):
        self.sh.pop("board_image");r=b.inspect(self.root,self.spec)
        self.assertFalse(r["ready"]);self.assertIn("exact illustrated board_image",str(r["issues"]))
if __name__=="__main__":unittest.main()
