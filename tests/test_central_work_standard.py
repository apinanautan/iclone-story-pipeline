"""Regression checks for the single central worksheet; never open iClone."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from mcp_server.central_work_standard import central_standard

ROOT = Path(__file__).resolve().parents[1]
REF = Path("plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references")

class CentralStandardTests(unittest.TestCase):
    def test_one_standard_and_no_false_readiness(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / REF).mkdir(parents=True)
            for n in ("work-standard.md", "workflow-checklists.md", "part-review.md"):
                shutil.copyfile(ROOT / REF / n, root / REF / n)
            (root / "mcp_server/openplugin").mkdir(parents=True)
            shutil.copyfile(ROOT / "mcp_server/openplugin/part_review.py", root / "mcp_server/openplugin/part_review.py")
            shutil.copyfile(ROOT / "mcp_server/openplugin/storyboard_plan.py", root / "mcp_server/openplugin/storyboard_plan.py")
            (root / "parts").mkdir()
            (root / "parts/demo_1.json").write_text(json.dumps({"story":"demo","part":1,"lines":[],"wav":"narration.wav","shots":[]}),encoding="utf-8")
            report = central_standard(root,"demo",1)
            self.assertEqual([x["step"] for x in report["steps"]], list(range(1,10)))
            self.assertFalse(report["evidence_ready"])
            self.assertFalse(report["live_verified"])
            self.assertFalse(report["render_authorized"])
            for step in range(1,10):
                detail = central_standard(root,"demo",1,step)
                self.assertEqual(detail["selected"]["step"],step)
                self.assertTrue(detail["selected"]["rules"])
                self.assertEqual(detail["steps"],report["steps"])
            acting = central_standard(root,"demo",1,4)["selected"]
            self.assertIn("AccuPOSE",acting["existing_tool_route"])
            self.assertIn("Look at Target",acting["existing_tool_route"])
            self.assertIn("Set Free",acting["existing_tool_route"])
            self.assertIn("Look at Target",acting["rules"])
            self.assertIn("Set Free",acting["rules"])
            self.assertIn("Look at Camera",acting["rules"])
            with self.assertRaises(ValueError):
                central_standard(root,"../demo",1)
            with self.assertRaises(ValueError):
                central_standard(root,"demo",1,10)

    def test_unscoped_intake_uses_configured_drive_and_complete_standard(self):
        from unittest.mock import patch
        from mcp_server import central_work_standard as owner
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);drive=root/"configured drive"
            (root/"paths.local.json").write_text(json.dumps({"DRIVE":str(drive),"credential":"DO_NOT_INCLUDE"}),encoding="utf-8")
            full="canonical full standard\n"+("x"*10000)+"\nEND"
            with patch.object(owner,"_prompt_standard_sections",return_value=[("standard",full,"fixturehash")]), \
                 patch.object(owner,"_prompt_tools",return_value=[{"tool":"central_work_standard"}]), \
                 patch.object(owner,"build_part") as part:
                out=owner.build_intake(root)
                part.assert_not_called()
            for value in ("{DRIVE}","บท/ชื่อเรื่อง","ความยาว","ไม่ให้ผู้ใช้หาไฟล์",'action="prepare_prompt"',full):
                self.assertIn(value,out)
            self.assertNotIn("DO_NOT_INCLUDE",out)
            self.assertFalse(drive.exists())
            (root/"paths.local.json").unlink()
            self.assertIn("{DRIVE}",owner._drive_intake_guidance(root))
            self.assertNotIn(str(drive),out)

    def test_portable_prompt_resolves_local_aliases_not_concrete_drive(self):
        from mcp_server.central_work_standard import portable_prompt_text
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"paths.local.json").write_text(json.dumps({"DRIVE":"Q:/My Drive","SAVE":"R:/Project saves"}),encoding="utf-8")
            text=r'Q:\My Drive\Film\script.docx Q:/My Drive/Film/audio.wav R:\\Project saves\\scene.iProject C:/RGBMoCap/runtime/python.exe'
            out=portable_prompt_text(root,text)
            self.assertIn(r"{DRIVE}\Film\script.docx",out)
            self.assertIn("{DRIVE}/Film/audio.wav",out)
            self.assertIn("{SAVE}",out)
            self.assertIn("{RGBMOCAP_ROOT}/runtime/python.exe",out)
            self.assertNotIn("Q:",out);self.assertNotIn("R:",out)

    def test_standard_outline_does_not_invent_review(self):
        from mcp_server.central_work_standard import standard_cards,standard_outline
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);ref=root/"plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references";ref.mkdir(parents=True)
            text="\n".join(f"| {i} Step {i} | task {i} | check {i} |" for i in range(1,10))
            (ref/"work-standard.md").write_text(text,encoding="utf-8")
            out=standard_outline(root)
            self.assertEqual(len(out["steps"]),9)
            self.assertEqual(out["steps"][0]["pass_when"],"check 1")
            self.assertTrue(all(r["status"]=="not_checked" for r in out["steps"]))
            self.assertFalse(out["render_authorized"])
            with self.assertRaises(ValueError):standard_cards("| 1 Step | task | check |")

class ProjectPreparationTests(unittest.TestCase):
    def test_external_cast_requires_exact_story_manifest_asset(self):
        from mcp_server.openplugin.live_standard import _planned_cast_assets

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            drive = root / "library"
            (drive / "Other Story").mkdir(parents=True)
            doctor = drive / "Other Story/Doctor.iAvatar"
            doctor.write_bytes(b"fixture")
            (root / "stories").mkdir()
            (root / "paths.local.json").write_text(json.dumps({"DRIVE": str(drive)}), encoding="utf8")
            manifest = root / "stories/demo.json"
            source = "{DRIVE}/Other Story/Doctor.iAvatar"
            manifest.write_text(json.dumps({"characters": {"Doctor": {"avatar": source}}}), encoding="utf8")
            spec = {"story": "demo", "shots": [{"acting": [{"actor": "Doctor"}]}],
                    "cast_delivery_sources": {"Doctor": source}}
            self.assertEqual(_planned_cast_assets(root, spec), {"Doctor": doctor.resolve()})
            manifest.write_text(json.dumps({"characters": {}}), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "undeclared cast asset"):
                _planned_cast_assets(root, spec)

    def test_location_cast_keys_hold_position_until_the_cut(self):
        from mcp_server.openplugin.live_standard import _stage_layout

        home = {"position_cm": [0, 10, 0], "yaw_deg": 0}
        clinic = {"position_cm": [10000, 30, 0], "yaw_deg": 90}
        actor = {"actor": "Pa Tim"}
        stage = {"replace_template_actor": "Reference", "placements": {"Pa Tim": home},
                 "evidence": "survey", "location_placements": {"Clinic": {"Pa Tim": clinic}}}
        spec = {"native_stage": stage, "shots": [
            {"scene": "Home", "frames": [0, 99], "acting": [actor]},
            {"scene": "Clinic", "frames": [100, 150], "acting": [actor]},
            {"scene": "Clinic", "frames": [151, 200], "acting": [actor]},
        ]}
        _, _, _, changes = _stage_layout(spec, {"Pa Tim": Path("Pa Tim.iAvatar")})
        self.assertEqual(changes["Pa Tim"], {99: home, 100: clinic})

    def test_reported_project_path_requires_actual_file_and_matching_title(self):
        from types import SimpleNamespace
        from mcp_server.openplugin.live_standard import _reported_project_path
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ท่อน5.iProject";p.write_bytes(b"saved")
            api=SimpleNamespace(RApplication=SimpleNamespace(GetCurrentProjectPath=lambda:str(p)))
            self.assertEqual(_reported_project_path(api,"iClone 8 - ท่อน5.iProject"),p.resolve())
            with self.assertRaises(RuntimeError):
                _reported_project_path(api,"iClone 8 - ท่อน6.iProject")

    def test_copy_exact_template_and_preserve_existing_part(self):
        from mcp_server.openplugin.live_standard import prepare_project_file,project_paths
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);drive=root/"drive";save=root/"save"
            (drive/"demo"/"scenes").mkdir(parents=True)
            (save/"demo").mkdir(parents=True)
            (root/"stories").mkdir()
            source=drive/"demo"/"scenes"/"base.iProject";source.write_bytes(b"template-fixture")
            (root/"paths.local.json").write_text(json.dumps({"DRIVE":str(drive),"SAVE":str(save)}),encoding="utf-8")
            (root/"stories/demo.json").write_text(json.dumps({"name":"demo","scenes":{"yard":{"file":"{DRIVE}/demo/scenes/base.iProject"}}}),encoding="utf-8")
            spec={"story":"demo","part":6,"scene":"yard","project":"{SAVE}/demo/ท่อน6.iProject"}
            report=prepare_project_file(root,spec)
            self.assertTrue(report["created"])
            target=Path(report["path"])
            self.assertEqual(target.read_bytes(),source.read_bytes())
            target.write_bytes(b"owner-edit")
            self.assertFalse(prepare_project_file(root,spec)["created"])
            self.assertEqual(target.read_bytes(),b"owner-edit")
            self.assertEqual(source.read_bytes(),b"template-fixture")
            self.assertEqual(list(target.parent.iterdir()),[target])
            with self.assertRaises(ValueError):
                project_paths(root,{**spec,"project":"{SAVE}/demo/ท่อน5.iProject"})

    def test_segment_story_template(self):
        from mcp_server.openplugin.live_standard import prepare_project_file,project_paths
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ("drive/demo","save/demo","stories"):(root/name).mkdir(parents=True)
            (root/"drive/demo/yard.iProject").write_bytes(b"yard")
            (root/"paths.local.json").write_text(json.dumps({"DRIVE":str(root/"drive"),"SAVE":str(root/"save")}))
            (root/"stories/demo.json").write_text(json.dumps({"name":"demo","scenes":{"yard":{"file":"{DRIVE}/demo/yard.iProject"}}}))
            seg=dict(id="2.3",location="yard",shots=["B"],source_kind="story_scene",project="{SAVE}/demo/ท่อน2.3.iProject")
            spec=dict(story="demo",part=2,project="{SAVE}/demo/ท่อน2.iProject",shots=[dict(id="B",scene="yard")],work_segments=[seg],_workspace_segment="2.3")
            target=Path(prepare_project_file(root,spec)["path"])
            self.assertEqual(target.read_bytes(),b"yard")
            target.write_bytes(b"edited")
            self.assertFalse(prepare_project_file(root,spec)["created"])
            self.assertEqual(target.read_bytes(),b"edited")
            for bad in [dict(location="other"),dict(shots=["X"]),dict(project="{SAVE}/demo/ท่อน2.iProject")]:
                with self.assertRaises(ValueError):project_paths(root,{**spec,"work_segments":[{**seg,**bad}]})

class FastWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        (self.root/REF).mkdir(parents=True)
        for n in ("work-standard.md","workflow-checklists.md","part-review.md"):
            shutil.copyfile(ROOT/REF/n,self.root/REF/n)
        helpers=self.root/"mcp_server/openplugin";helpers.mkdir(parents=True)
        for n in ("part_review.py","storyboard_plan.py","producer_supervision.py"):
            shutil.copyfile(ROOT/"mcp_server/openplugin"/n,helpers/n)
        (self.root/"parts").mkdir()
        self.video=self.root/"video";self.video.mkdir()
        self.project=self.root/"demo.iProject";self.project.write_bytes(b"project")
        (self.root/"paths.local.json").write_text(json.dumps({"VIDEO":str(self.video)}),encoding="utf8")
        self.spec={"story":"demo","part":1,"project":str(self.project),"video":"{VIDEO}/1.mp4","wav":"missing.wav","fps":60,"shots":[{"id":"C01","frames":[0,299]},{"id":"C02","frames":[300,599]}],"lines":[]}
        self.write_spec()
    def write_spec(self):
        (self.root/"parts/demo_1.json").write_text(json.dumps(self.spec),encoding="utf8")
    def test_whole_part_guidance_uses_existing_record_and_verified_scoped_audit(self):
        from unittest.mock import Mock,patch
        import mcp_server.central_work_standard as m
        board=Mock()
        board.inspect.return_value={"ready":True,"lines_exact":True,"issues":[],"cards":self.spec["shots"]}
        live=Mock()
        live.request_live.return_value=({"title":"demo.iProject"},"actual-test-receipt")
        live.evaluate.return_value={"verified":True,"shots":[]}
        review=self.root/"deliverables/demo/ท่อน1_demo/ท่อน1_บันทึกตรวจงาน.json"
        review.parent.mkdir(parents=True)
        rows=[dict(id=g,subject=g,group=g,state="applied",check="pass_",frames=[0,599],
                   detail="fixture",review="verified",revision="r1",evidence="fixture")
              for g in ("plan","cast","sound")]
        review.write_text(json.dumps(dict(schema=1,story="demo",part=1,fps=60,rows=rows)),encoding="utf8")
        real=m._load_helper
        with patch.object(m,"_load_helper",side_effect=lambda root,name:live if name=="live_standard" else board if name=="storyboard_plan" else real(root,name)):
            p=central_standard(self.root,"demo",1,action="producer_next")
            self.assertEqual(p["next_call"]["arguments"]["shot"],"C01")
            live.request_live.assert_not_called()
            check=lambda step:central_standard(self.root,"demo",1,step=step,action="repair_check",shot="C01")
            result=check(4)
            self.assertEqual(result["whole_part_continuation"]["next_call"]["arguments"]["shot"],"C02")
            self.assertFalse(result["live_verified"])
            self.assertEqual(check(7)["whole_part_continuation"]["mode"],"refresh_gate")
            live.evaluate.return_value={"verified":False,"shots":[]}
            self.assertIsNone(check(4)["whole_part_continuation"]["next_call"])

    def test_canonical_target(self):
        from mcp_server.central_work_standard import render_target
        plan=render_target(self.root,"demo",1)
        self.assertEqual((plan["first"],plan["last"],plan["timeline_fps"]),(0,599,60))
        self.assertEqual(plan["cuts"],[("C01",0),("C02",300)])
        self.assertEqual(Path(plan["output"]),self.video/"1.mp4")
    def test_existing_output_never_overwritten(self):
        from mcp_server.central_work_standard import render_target
        (self.video/"1.mp4").write_bytes(b"old")
        with self.assertRaisesRegex(ValueError,"Output exists"):
            render_target(self.root,"demo",1)
    def test_invalid_range_and_wrong_path(self):
        from mcp_server.central_work_standard import render_target
        self.spec["shots"][1]["frames"]=[301,599];self.write_spec()
        with self.assertRaisesRegex(ValueError,"contiguous"):render_target(self.root,"demo",1)
        self.spec["shots"][1]["frames"]=[300,599]
        self.spec["video"]=str(self.root/"outside.mp4");self.write_spec()
        with self.assertRaises(ValueError):render_target(self.root,"demo",1)
    def test_user_render_approval_keeps_automatic_qa_separate(self):
        from unittest.mock import Mock, patch
        import mcp_server.central_work_standard as m

        real = m._load_helper
        board = Mock()
        board.inspect.return_value = {"ready": False, "issues": ["QA pending"]}
        board.expand.side_effect = lambda root, value: Path(value.replace("{VIDEO}", str(self.video)))
        live = Mock()
        live.request_live.return_value = ({"review_source": "user", "verified": True}, "receipt")
        def load(root, name):
            if name == "live_standard":
                return live
            if name == "storyboard_plan":
                return board
            return real(root, name)
        with patch.object(m, "_load_helper", side_effect=load):
            with self.assertRaisesRegex(ValueError, "explicit render instruction"):
                m.central_standard(self.root, "demo", 1, action="render_approved")
            report = m.central_standard(self.root, "demo", 1, action="render_approved", user_said="Export it")
        self.assertTrue(report["render_authorized"])
        self.assertFalse(report["live_verified"])
        self.assertFalse(report["evidence_ready"])
        self.assertEqual(live.request_live.call_args.kwargs["mode"], "render_approved")
        payload = live.request_live.call_args.args[1]["_render_approval"]
        self.assertEqual(payload["user_said"], "Export it")
        self.assertEqual(Path(payload["target"]["output"]), self.video / "1.mp4")

    def test_preflight_does_not_play_when_blocked(self):
        from unittest.mock import patch
        import mcp_server.central_work_standard as m
        real=m._load_helper
        def loader(root,name):
            self.assertNotEqual(name,"live_standard")
            return real(root,name)
        with patch.object(m,"_load_helper",side_effect=loader):
            result=m.central_standard(self.root,"demo",1,action="render_check")
        self.assertEqual(result["live"]["status"],"preflight_blocked")
        self.assertFalse(result["ready_to_request_render_approval"])
        self.assertTrue(result["preflight_blockers"])

    def test_material_inspection_is_read_only_and_color_write_obeys_step(self):
        from unittest.mock import Mock, patch
        import mcp_server.central_work_standard as m

        real = m._load_helper
        board = Mock()
        board.inspect.return_value = {"ready": True, "lines_exact": True}
        live = Mock()
        live.request_live.return_value = ({"status": "materials_inspected"}, "receipt")

        def load(root, name):
            return {"live_standard": live, "storyboard_plan": board}[name] if name in ("live_standard", "storyboard_plan") else real(root, name)

        target = {"kind": "prop", "name": "Tray"}
        with patch.object(m, "_load_helper", side_effect=load):
            report = m.central_standard(self.root, "demo", 1, action="inspect_materials", material=target)
            self.assertEqual(report["live"]["status"], "materials_inspected")
            self.assertEqual(live.request_live.call_args.args[1]["_material_request"], target)
            live.request_live.reset_mock()
            write = {**target, "object_id": "1", "mesh": "tray", "material": "enamel", "frame": 0, "rgb": [20, 25, 30]}
            report = m.central_standard(self.root, "demo", 1, step=6, action="adjust_material_color", material=write)
            self.assertEqual(report["live"]["status"], "preflight_blocked")
            live.request_live.assert_not_called()
            with self.assertRaises(ValueError):
                m.central_standard(self.root, "demo", 1, step=2, action="adjust_material_color", material=write)
    def test_resume_uses_metadata_only_not_whole_playback(self):
        from unittest.mock import Mock,patch
        import mcp_server.central_work_standard as m
        real=m._load_helper
        board=Mock();board.inspect.return_value={"ready":True,"issues":[],"cards":[{"execution":{"actors":[{"actor":"A"}]}}]}
        live=Mock();live.policy_from.return_value={}
        live.request_live.return_value=({"title":"iClone 8 - demo.iProject","actors":{"A":{}},
                                         "cuts":[["C01",0],["C02",300]],"timeline":[0,599],
                                         "frame":0,"camera":"C01"},None)
        with patch.object(m,"_load_helper",side_effect=lambda root,name:live if name=="live_standard" else board if name=="storyboard_plan" else real(root,name)):
            result=m.central_standard(self.root,"demo",1,action="resume")
        self.assertEqual(live.request_live.call_args.kwargs,{"mode":"summary"})
        live.evaluate.assert_not_called()
        self.assertTrue(result["native_ready_for_work"])
        self.assertFalse(result["live_verified"])
        self.assertFalse(result["ready_to_request_render_approval"])
        self.assertFalse(result["live"]["playback_performed"])
        self.assertEqual(result["next_action"]["mode"],"work_from_existing_board")

    def test_targeted_camera_work_reuses_existing_motion_without_other_steps(self):
        from unittest.mock import Mock,patch
        import mcp_server.central_work_standard as m
        real=m._load_helper
        board=Mock();board.inspect.return_value={"ready":True,"issues":[],"cards":[
            {"id":"C01","frames":[0,299],"execution":{"actors":[{"actor":"Other"}]}},
            {"id":"C02","frames":[300,599],"execution":{"actors":[{"actor":"A"}]}}]}
        clip={"name":"approved_capture","start":300,"end":600}
        live=Mock();live.policy_from.return_value={}
        live.request_live.return_value=({"title":"iClone 8 - demo.iProject","actors":{"A":{"body":[clip]}},
                                         "cuts":[["C01",0],["C02",300]],"timeline":[0,599],
                                         "frame":300,"camera":"C02","audio_timing":{"plan_compatible":True,"range_matches":True,"issues":[]}},None)
        with patch.object(m,"_load_helper",side_effect=lambda root,name:live if name=="live_standard" else board if name=="storyboard_plan" else real(root,name)):
            result=m.central_standard(self.root,"demo",1,step=7,action="resume",shot="C02")
        self.assertEqual([x["id"] for x in live.request_live.call_args.args[1]["shots"]],["C02"])
        self.assertTrue(result["requested_step_allowed"])
        self.assertEqual(result["next_action"]["step"],7)
        self.assertEqual(result["next_action"]["shot"],"C02")
        self.assertEqual(result["storyboard"]["cards"][1]["execution"]["actors"][0]["existing_body_clips"],[clip])
        self.assertFalse(result["live_verified"])
        self.assertFalse(result["ready_to_request_render_approval"])
        live.evaluate.assert_not_called()
        snapshot,receipt=live.request_live.return_value
        snapshot["audio_timing"]={"plan_compatible":False,"issues":["AUDIO_SOURCE_MISMATCH"]}
        with patch.object(m,"_load_helper",side_effect=lambda root,name:live if name=="live_standard" else board if name=="storyboard_plan" else real(root,name)):
            blocked=m.central_standard(self.root,"demo",1,step=7,action="resume",shot="C02")
        self.assertFalse(blocked["native_ready_for_work"])
        self.assertEqual(blocked["live"]["status"],"audio_timing_blocked")
        self.assertIn("AUDIO_SOURCE_MISMATCH",blocked["preflight_blockers"])

    def test_shot_card_preserves_board_and_avoids_unneeded_motion(self):
        from mcp_server.openplugin.storyboard_plan import shot_execution
        shot={"id":"C02","frames":[30,199],"t":[.5,200/60],"size":"MS","focal":50,
              "angle":"right three-quarter","move":0,"dof":{"enabled":True,"focus":"A"},
              "acting":[{"actor":"A","action":"listen quietly","body_mode":"pose","travel":False,
                         "face_required":True,"look_at":"B"}]}
        p=shot_execution(shot,"board.jpg",panel_number=2)
        self.assertEqual(p["frames"],[30,199])
        self.assertEqual(p["camera"]["name"],"C02")
        mapped=shot_execution({**shot,"native_camera_name":"ApprovedCamera"}, "board.jpg", panel_number=2)
        self.assertEqual(mapped["shot"],"C02")
        self.assertEqual(mapped["camera"]["name"],"ApprovedCamera")
        self.assertEqual(p["camera"]["focal_mm"],50)
        self.assertFalse(p["camera"]["show_feet"])
        self.assertEqual(p["actors"][0]["motion_source"],"hold_or_existing_pose")
        self.assertEqual(p["actors"][0]["look_at"],"B")
        self.assertEqual(p["image"],"board.jpg")
        self.assertTrue(p["preserve_other_shots"])

    def test_scoped_audit_never_passes_whole_part(self):
        from unittest.mock import Mock,patch
        import mcp_server.central_work_standard as m
        real=m._load_helper
        live=Mock()
        live.policy_from.return_value={}
        live.request_live.return_value=({"title":"iClone 8 - demo.iProject"},"receipt.json")
        live.evaluate.return_value={"verified":True,"shots":[{"shot":"C02","status":"pass","issues":[],"continuity_issues":[]}]}
        with patch.object(m,"_load_helper",side_effect=lambda root,name:live if name=="live_standard" else real(root,name)):
            result=m.central_standard(self.root,"demo",1,action="repair_check",shot="C02")
        self.assertEqual([x["id"] for x in live.request_live.call_args.args[1]["shots"]],["C02"])
        self.assertTrue(result["scoped_verified"])
        self.assertFalse(result["live_verified"])
        self.assertFalse(result["ready_to_request_render_approval"])
        with self.assertRaises(ValueError):m.central_standard(self.root,"demo",1,action="render_check",shot="C02")
        with self.assertRaises(ValueError):m.central_standard(self.root,"demo",1,action="repair_check",shot="bad")

class CameraFocusTimingTests(unittest.TestCase):
    def test_focus_samples_use_endpoint_frame_and_restore_on_preflight_failure(self):
        import sys
        from types import SimpleNamespace as NS
        from unittest.mock import Mock, patch
        from mcp_server.openplugin import live_standard as native

        def run(fail=False):
            time=[77]; evaluated=[77]; written=[]; cuts=[]
            pos=lambda x:NS(x=x,y=0,z=0)
            head=NS(GetName=lambda:"CC_Base_Head",
                    WorldTransform=lambda:NS(T=lambda:pos(10000 if evaluated[0]>=100 else 0)))
            actor=NS(GetName=lambda:"A",Update=lambda:evaluated.__setitem__(0,time[0]),
                     GetSkeletonComponent=lambda:NS(GetSkinBones=lambda:[head]))
            shots=[{"id":"C01","frames":[0,99],"focal":52,"size":"MS","dof":{"enabled":True,"focus":"A"}},
                   {"id":"C02","frames":[100,199],"focal":52,"size":"MS","dof":{"enabled":True,"focus":"A"}}]
            class Transform:
                def T(self):return pos(self.x)
            class Camera:
                def __init__(self,name,base):self.name=name;self.base=base
                def GetName(self):return self.name
                def GetFocalLength(self,f):return 0 if fail and self.name=="C02" else 52
                def GetControl(self,k):return NS(GetValue=lambda f,t:setattr(t,"x",self.base-100-(f%100)/10))
                def AddDofKey(self,k,d):written.append((self.name,k.frame,d.focus))
                def GetDOFData(self):return NS(GetEnable=lambda:True)
            class Data:
                def SetFocus(self,v):self.focus=v
                def __getattr__(self,n):return lambda *v:None
            class Key:
                def SetTime(self,f):self.frame=f
            class Loop:
                ExcludeUserInputEvents=0
                def quit(self):pass
                def exec_(self,*a):pass
            cams=[Camera("C01",0),Camera("C02",10000)]
            fps=NS(IndexedFrameTime=lambda f:f,RoundFrameIndex=lambda f:f)
            g=NS(GetFps=lambda:fps,GetTime=lambda:time[0],SetTime=lambda f:time.__setitem__(0,f),
                 ForceViewportUpdate=lambda:None)
            sc=NS(GetCameras=lambda:cams,GetAvatars=lambda:[actor],
                  GetSwitchCameraFrameIndexs=lambda f:cuts,
                  AddSwitchCameraKey=lambda f,c:cuts.append((c,f)),
                  GetCurrentCamera=lambda:cams[int(time[0]>=100)])
            combo=Mock();combo.objectName.return_value="qtCameraSwitchAction";combo.isVisible.return_value=True
            combo.findText.return_value=1;combo.currentText.return_value="Switch"
            qt=NS(QtWidgets=NS(QComboBox=object),QtCore=NS(QEventLoop=Loop,QTimer=NS(singleShot=lambda *a:None)))
            r=NS(RGlobal=g,RScene=sc,RTransform=Transform,RCameraDofData=Data,RKey=Key)
            with patch.object(native,"_exact_part",return_value=Path("demo.iProject")), patch.dict(sys.modules,{"PySide2":qt}):
                if fail:
                    with self.assertRaisesRegex(RuntimeError,"Lens mismatch"):
                        native.prepare_camera_sequence_native(ROOT,{"shots":shots},r,NS(findChildren=lambda _: [combo]))
                    self.assertEqual(time[0],77)
                    self.assertEqual(written,[])
                    self.assertEqual(cuts,[])
                    return
                result=native.prepare_camera_sequence_native(ROOT,{"shots":shots},r,NS(findChildren=lambda _: [combo]))
            self.assertEqual([(n,f) for n,f,_ in written],[("C01",0),("C01",99),("C02",100),("C02",199)])
            for (_,_,distance),expected in zip(written,[100,109.9,100,109.9]):
                self.assertAlmostEqual(distance,expected,places=3)
            self.assertEqual([r["head_cm"][0] for r in result["dof_focus_samples"]],[0,0,10000,10000])
            self.assertEqual([r["frame"] for r in result["dof_focus_samples"]],[0,99,100,199])
            self.assertEqual(result["cuts"],[["C01",0],["C02",100]])
            self.assertFalse(result["qa_pass"])
        run()
        run(True)


if __name__ == "__main__":
    unittest.main()


class ProjectionScopeTests(unittest.TestCase):
    def test_projection_requires_exact_shot_and_valid_midpoint(self):
        from mcp_server.openplugin.live_standard import projection_shot
        spec={"shots":[{"id":"C05","frames":[2053,2351]}],"_projection_shot":"C05"}
        self.assertEqual(projection_shot(spec),("C05",2202))
        for bad in ("", "../C05", "unknown"):
            with self.assertRaises(ValueError):projection_shot({**spec,"_projection_shot":bad})
        with self.assertRaises(ValueError):projection_shot({**spec,"shots":spec["shots"]*2})
        with self.assertRaises(ValueError):central_standard(ROOT,"demo",1,action="capture_projection_plate")


class ExpressionOnlyTests(unittest.TestCase):
    def test_explicit_null_lighting_preserves_all_lights(self):
        from types import SimpleNamespace as NS
        from unittest.mock import Mock, patch
        from mcp_server.openplugin import live_standard as native
        fc=Mock()
        fc.GetExpressionNames.return_value=["Brow"]
        fc.GetAutoBlinkNames.return_value=["Normal"]
        fc.GetExpressionWeights.return_value=[0.25]
        actor=Mock()
        actor.GetName.return_value="A"
        actor.GetFaceComponent.return_value=fc
        scene=Mock()
        scene.GetAvatars.return_value=[actor]
        g=Mock()
        g.GetFps.return_value=NS(IndexedFrameTime=lambda f:f)
        r=NS(RScene=scene,RGlobal=g)
        spec={"shots":[{"frames":[0,20]}],"native_expressions":{"A":{"channels":["Brow"],"keys":[[0,[.25]],[20,[.25]]]}},"native_lighting":None}
        with patch.object(native,"_exact_part",return_value=Path("demo.iProject")):
            result=native.prepare_expressions_lighting_native(ROOT,spec,r,Mock())
            self.assertTrue(result["lighting_preserved"])
            self.assertEqual(result["expressions"][0]["key_count"],2)
            self.assertEqual(fc.AddExpressionKeys.call_count,2)
            fc.SetAutoBlinkName.assert_called_once_with("Normal")
            scene.FindObjects.assert_not_called()
            g.GetVisualSettingComponent.assert_not_called()
            with self.assertRaisesRegex(ValueError,"Lighting plan required"):
                native.prepare_expressions_lighting_native(ROOT,spec,r,Mock(),lighting_only=True)
            self.assertEqual(fc.AddExpressionKeys.call_count,2)


class MotionScopeRowsTests(unittest.TestCase):
    def test_split_only_covering_clip(self):
        from mcp_server.openplugin.live_standard import motion_scope_rows
        self.assertEqual(motion_scope_rows([(0,4010,"Default")],1920,2190),[(0,1920,"Default"),(1920,2190,"Default"),(2190,4010,"Default")])
        self.assertEqual(motion_scope_rows([(0,1920,"old"),(1920,2190,"Default"),(2190,4010,"old")],1920,2190),[(0,1920,"old"),(1920,2190,"Default"),(2190,4010,"old")])
        for rows in ([(0,2000,"a"),(2000,4010,"b")],[(0,4010,"a"),(2000,2200,"b")],[(0,1920,"a")]):
            with self.assertRaises(ValueError):motion_scope_rows(rows,1920,2190)


class StaticPropPlanTests(unittest.TestCase):
    def test_static_prop_plan_binds_exact_asset_and_shot(self):
        import hashlib
        from mcp_server.openplugin.live_standard import static_prop_spec
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"deliverables"/"Story"/"platform.fbx"
            p.parent.mkdir(parents=True);p.write_bytes(b"test")
            plan={"asset":str(p.relative_to(root)),"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"name":"T1_Platform","location":"Temple","shot":"C05","center_xy_cm":[10,20],"bottom_cm":0,"dimensions_cm":[240,220,35],"seated_actor":"Monk","actor_expected_cm":[10,90,0]}
            spec={"story":"Story","_static_prop_shot":"C05","shots":[{"id":"C05","scene":"Temple","acting":[{"actor":"Monk"}]}],"native_static_prop":plan}
            self.assertEqual(static_prop_spec(root,spec)[1],p)
            self.assertEqual(static_prop_spec(root,{**spec,"native_static_prop":{**plan,"existing_object_id":"12345"}})[0]["existing_object_id"],"12345")
            with self.assertRaisesRegex(ValueError,"identity"):
                static_prop_spec(root,{**spec,"native_static_prop":{**plan,"existing_object_id":"wrong"}})
            with self.assertRaisesRegex(ValueError,"Exact storyboard"):
                static_prop_spec(root,{**spec,"_static_prop_shot":"C06"})
            with self.assertRaisesRegex(ValueError,"outside"):
                static_prop_spec(root,{**spec,"native_static_prop":{**plan,"actor_expected_cm":[10,300,0]}})
            with self.assertRaisesRegex(ValueError,"hash differs"):
                static_prop_spec(root,{**spec,"native_static_prop":{**plan,"sha256":"bad"}})


class SyncSwitchAndLocationTests(unittest.TestCase):
    def test_sync_camera_switch_clears_stale_cuts_and_verifies_readback(self):
        import sys
        from types import SimpleNamespace as NS
        from unittest.mock import Mock, patch
        from mcp_server.openplugin import live_standard as native
        cams = {n: NS(GetName=lambda n=n: n) for n in ("T7_C01", "T7_C05", "T7_C06", "T7_C07")}
        cuts = [(cams["T7_C01"], 0), (cams["T7_C05"], 1920), (cams["T7_C06"], 2190), (cams["T7_C07"], 2520)]
        fps = NS(IndexedFrameTime=lambda f: f)
        g = NS(GetFps=lambda: fps, ForceViewportUpdate=lambda: None)
        sc = NS(
            GetCameras=lambda: list(cams.values()),
            GetSwitchCameraFrameIndexs=lambda _f: list(cuts),
            ClearSwitchCameraKeys=lambda: cuts.clear(),
            AddSwitchCameraKey=lambda f, c: cuts.append((c, f)),
        )
        combo = Mock(); combo.objectName.return_value = "qtCameraSwitchAction"; combo.isVisible.return_value = True
        combo.findText.return_value = 1; combo.currentText.return_value = "Switch"
        qt = NS(QtWidgets=NS(QComboBox=object))
        r = NS(RGlobal=g, RScene=sc)
        spec = {"shots": [{"id": "T7_C01", "frames": [0, 478]}, {"id": "T7_C05", "frames": [1920, 2519]}, {"id": "T7_C07", "frames": [2520, 2909]}]}
        with patch.object(native, "_exact_part", return_value=Path("demo.iProject")), patch.dict(sys.modules, {"PySide2": qt}):
            res = native.sync_camera_switch_native(ROOT, spec, r, NS(findChildren=lambda _: [combo]))
        self.assertEqual(res["status"], "camera_switch_synced")
        self.assertEqual(res["before"], [["T7_C01", 0], ["T7_C05", 1920], ["T7_C06", 2190], ["T7_C07", 2520]])
        self.assertEqual(res["cuts"], [["T7_C01", 0], ["T7_C05", 1920], ["T7_C07", 2520]])
        self.assertEqual(res["view_mode"], "Switch")
        self.assertFalse(res["qa_pass"])

    def test_sync_actor_location_moves_distant_actor_with_hold_and_preserves_seated_z(self):
        from types import SimpleNamespace as NS
        from unittest.mock import patch
        from mcp_server.openplugin import live_standard as native
        class Vec:
            def __init__(self, x=0.0, y=0.0, z=0.0, w=1.0):
                self.x, self.y, self.z, self.w = x, y, z, w
        class Transform:
            def __init__(self, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0, 1.0)):
                self._t = Vec(*pos); self._r = Vec(*rot)
            def T(self): return self._t
            def R(self): return self._r
        def make_actor(name, init_pos):
            keys = {1919: init_pos, 1920: init_pos}
            class Ctrl:
                def GetValue(self, f, out):
                    p = keys.get(f, init_pos)
                    out.T().x, out.T().y, out.T().z = p
                def SetValue(self, f, val):
                    keys[f] = (val.T().x, val.T().y, val.T().z)
            ctrl = Ctrl()
            return NS(GetName=lambda: name, GetControl=lambda k: ctrl if k == "Transform" else None), keys
        pa, pa_keys = make_actor("PaTim", (9861.7, 551.2, 0.0))
        monk, monk_keys = make_actor("Monk", (27560.0, -880.0, 35.0))
        fps = NS(IndexedFrameTime=lambda f: f)
        g = NS(GetFps=lambda: fps, ForceViewportUpdate=lambda: None)
        sc = NS(GetAvatars=lambda: [pa, monk])
        r = NS(RGlobal=g, RScene=sc, RTransform=Transform)
        spec = {
            "_location_shot": "T7_C05",
            "shots": [{"id": "T7_C05", "frames": [1920, 2519], "scene": "Temple"}],
            "native_stage": {
                "location_placements": {
                    "Temple": {
                        "PaTim": {"position_cm": [27560, -1170, 0], "yaw_deg": 180},
                        "Monk": {"position_cm": [27560, -880, 0], "yaw_deg": 0},
                    }
                }
            },
        }
        with patch.object(native, "_exact_part", return_value=Path("demo.iProject")):
            res = native.sync_actor_location_native(ROOT, spec, r, NS())
        self.assertEqual(res["status"], "actor_location_synced")
        self.assertEqual([u["actor"] for u in res["updated"]], ["PaTim"])
        self.assertEqual([p["actor"] for p in res["preserved"]], ["Monk"])
        self.assertEqual(pa_keys[1919], (9861.7, 551.2, 0.0))
        self.assertEqual(pa_keys[1920], (27560.0, -1170.0, 0.0))
        self.assertEqual(monk_keys[1920], (27560.0, -880.0, 35.0))

    def test_scoped_body_motion_allows_empty_gap_on_preflight(self):
        import sys
        from types import SimpleNamespace as NS
        from unittest.mock import patch
        from mcp_server.openplugin import live_standard as native
        clip = NS(
            ClipTimeToSceneTime=lambda t: 710,
            GetClipLength=lambda: 1201,
            GetRtsLayerControlName=lambda: "Default_01_01",
        )
        sk = NS(GetClipCount=lambda: 1, GetClip=lambda _i: clip)
        actor = NS(GetName=lambda: "PaTim", GetSkeletonComponent=lambda: sk)
        fps = NS(TickPerFrame=lambda: 1.0, IndexedFrameTime=lambda f: f, RoundFrameIndex=lambda t: int(t))
        g = NS(GetFps=lambda: fps)
        sc = NS(GetAvatars=lambda: [actor])
        motion_file = ROOT / "tests" / "_tmp_motion_check.rlMotion"
        motion_file.write_bytes(b"ok")
        try:
            r = NS(
                RGlobal=g,
                RScene=sc,
                RTime=NS(FromValue=lambda v: v, __call__=lambda *a: 0),
                RStatus=NS(Success=0),
                RFileIO=NS(PreLoadMotion=lambda p, a, s: 0),
            )
            fake_panel = NS(body_motion_file_route=lambda shot, actor: False, quick_motion_plan=lambda rows, lo, hi, raw: 1.0)
            spec = {
                "shots": [{"id": "T7_C05", "frames": [1920, 2519], "acting": [{"actor": "PaTim", "body_mode": "motion"}]}],
            }
            plan = {"mode": "inspect", "shot": "T7_C05", "actor": "PaTim", "allow_empty_gap": True, "candidates": [str(motion_file)]}
            with patch.object(native, "_exact_part", return_value=Path("demo.iProject")), \
                 patch.object(native, "_planned_cast_assets", return_value={"PaTim": Path("PaTim.iAvatar")}), \
                 patch.dict(sys.modules, {"story_panel": fake_panel}):
                fake_rtime = lambda: NS(ToFloat=lambda: 600.0)
                r.RTime = type("RT", (), {"FromValue": staticmethod(lambda v: v), "__new__": lambda cls: fake_rtime()})
                with patch.object(Path, "read_text", return_value=json.dumps({"MOTION": str(motion_file.parent)})):
                    res = native.scoped_body_motion_native(ROOT, spec, r, NS(), plan)
            self.assertEqual(res["status"], "motion_preflight")
            self.assertEqual(res["before"], [(710, 1911, "Default_01_01")])
            self.assertEqual(res["predicted_split"], [(710, 1911, "Default_01_01")])
            self.assertIsNone(res["candidates"][0]["issue"])
        finally:
            if motion_file.exists():
                motion_file.unlink()
