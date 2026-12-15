"""Read-only workspace regression: no live scene writes or engine restart."""
import importlib.util
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("workspace_test",ROOT/"scripts/live_workspace.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
from mcp_server import server

class WorkspaceTests(unittest.TestCase):
    def test_cc5_prompt_instructs_mascot_to_show_actual_step(self):
        text=m.build_workspace_prompt(ROOT,"CC5",{"story":"dam_tap_pet","actor":"fasai_young","step":"status"})
        self.assertIn("metadata.workspace",text)
        self.assertIn("label",text)
        self.assertIn("เตรียมดำเนินการ",text)
        self.assertIn("เปลี่ยน label ทุกครั้งที่เปลี่ยนขั้น",text)

    def test_retired_goal_not_in_workspace_controls_or_progress(self):
        self.assertNotIn("goal_button",m.Workspace.__init__.__code__.co_names)
        self.assertFalse(hasattr(m.Workspace,"goal_dialog"))
        self.assertFalse(hasattr(m.Workspace,"finish_goal"))
        data={"target":("Film",5),"worksheet":{"steps":[{"step":4,"title":"Motion","status":"pending"}]},
              "producer_goal":{"status":"no_goal"},"producer_trial":{"state":{"status":"ready"}},
              "producer_schedule":{"status":"snapshot_expired"}}
        report=m.part_progress_text(data)
        self.assertIn("Motion",report)
        self.assertNotIn("Dino Goal",report)
        self.assertNotIn("Scheduled:",report)
        data["producer_goal"]={"status":"in_flight","lease":{"id":"fixture"}}
        self.assertIn("Existing execution ownership",m.part_progress_text(data))

    def test_progress_cli_imports_outside_repository(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as cwd:
            result = subprocess.run(
                [sys.executable, "-E", "-B", "-X", "utf8",
                 str(ROOT / "scripts/progress_app.py"), "--help"],
                cwd=cwd, capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--health", result.stdout)

    def test_preview_fit_contains_wide_and_tall_images(self):
        from PIL import Image
        for src, expected in [((2560,720),(700,197)),((650,2560),(96,380))]:
            im=Image.new("RGB",src)
            self.assertEqual(m.fit_preview(im,700,380).size,expected)

    def test_mcp_inventory_renders_in_cc5_even_without_diagnostics(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        for diagnostic in (None, {"at":1, "tools":["shell","batch_execute"]}):
            ui=SimpleNamespace(data={"diagnostic":diagnostic,"registry":[{"name":"workspace_plan","description":"source registry"}]},
                standard_mode=SimpleNamespace(get=lambda:"CC5"),mcp_text=object(),dev_text=object(),cc5_scope=lambda:("","",None),put=Mock(),render_activity=Mock())
            m.Workspace.render(ui)
            ui.render_activity.assert_called_once_with()
            self.assertEqual(ui.put.call_count,2)
            widget,content=ui.put.call_args_list[0].args
            self.assertIs(ui.put.call_args_list[1].args[0],ui.dev_text)
            self.assertIs(widget,ui.mcp_text)
            self.assertIn("Dino:",content)
            self.assertIn("workspace_plan",content)
            self.assertIn("ทะเบียนซอร์ส",content)
            if diagnostic:
                self.assertIn("batch_execute",content)
            else:
                self.assertIn("ยังไม่พบ diagnostics",content)

    def test_catalog_prompt_cc5_is_scoped_and_uses_catalog(self):
        text=m.build_catalog_prompt("CC5",{"story":"luk_thewada","actor":"buntham","step":"fit"})
        self.assertIn("luk_thewada",text);self.assertIn("buntham",text);self.assertIn("fit",text)
        self.assertIn("THAI_CHARACTER_MASTER.md",text)
        self.assertIn("GARMENT_CREATION.md",text)
        self.assertIn("ชายเสื้อ",text)
        self.assertIn("FIX ทรงและขอบก่อน UV 4K",text)
        self.assertIn("ไม่สร้างรูป/UV/เรนเดอร์ซ้ำ",text)
        self.assertIn("workflow=cc5",text)
        self.assertNotIn("central_work_standard",text)

    def test_cc5_prompt_one_sheet_qa_uses_existing_workspace(self):
        text=m.build_catalog_prompt("CC5",{"story":"luk_thewada","actor":"sunee","step":"fit"})
        for term in ("blender/render_views.py","ยกเลิก Forma/Rust","รวมในภาพเดียว","preview_images.json","metadata.workspace","display_safe=true"):
            self.assertIn(term,text)
        self.assertIn("ไม่ถือภาพเรนเดอร์เป็น PASS",text)
        self.assertNotIn("bin/forma.exe",text)
        self.assertNotIn("--ac9-bundle",text)
        self.assertNotIn("qa_sheet.py",m.build_catalog_prompt("iClone",{}))

    def test_cc5_prompt_selected_step_is_not_end_of_work(self):
        text=m.build_catalog_prompt("CC5",{"story":"luk_thewada","actor":"sunee","step":"fit"})
        self.assertIn("sunee",text)
        self.assertIn("ไม่ใช่จุดสิ้นสุด",text)
        self.assertIn("ไม่หยุดเพียงเพราะ Fit เสร็จ",text)
        self.assertIn("ตัวถัดไปที่เตรียมพร้อม",text)
        self.assertIn("ด่านอนุมัติภาพของแต่ละตัว",text)
        self.assertIn("หากสั่งแก้เฉพาะจุดให้จำกัดตามคำสั่งนั้น",text)
        self.assertNotIn("ไม่หยุดเพียงเพราะ Fit เสร็จ",m.build_catalog_prompt("iClone",{}))

    def test_cc5_prompt_embeds_live_standards_and_reports_missing(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for i, rel in enumerate(m.CC5_PROMPT_STANDARD_FILES):
                doc=root/rel
                doc.parent.mkdir(parents=True,exist_ok=True)
                doc.write_text(f"# Standard {i}\nFirst step {i}\nFinal step {i}\n",encoding="utf-8")
            chosen={"story":"story_a","actor":"sunee","step":"fit"}
            text=m.build_catalog_prompt("CC5",chosen,cc5_root=root)
            for i, rel in enumerate(m.CC5_PROMPT_STANDARD_FILES):
                self.assertIn("BEGIN CC5 Characters/"+rel,text)
                self.assertIn(f"# Standard {i}\nFirst step {i}\nFinal step {i}\n",text)
                self.assertIn("END CC5 Characters/"+rel,text)
            master=root/m.CC5_PROMPT_STANDARD_FILES[1]
            master.write_text("Updated full standard\npassword=DO_NOT_COPY_TEST_VALUE\n",encoding="utf-8")
            (root/m.CC5_PROMPT_STANDARD_FILES[2]).unlink()
            updated=m.build_catalog_prompt("CC5",chosen,cc5_root=root)
            self.assertIn("Updated full standard",updated)
            self.assertNotIn("DO_NOT_COPY_TEST_VALUE",updated)
            self.assertIn(m.MASK,updated)
            self.assertIn("อ่านมาตรฐานไม่ได้",updated)
            self.assertNotIn("Updated full standard",m.build_catalog_prompt("iClone",{},cc5_root=root))

    def test_catalog_prompt_iclone_uses_real_shot_and_has_empty_state(self):
        text=m.build_catalog_prompt("iClone",{"story":"Film","part":4,"step":"7","shot":"04"})
        self.assertIn("ท่อน: 4",text);self.assertIn("ช็อต: 04",text)
        self.assertIn("central_work_standard",text);self.assertIn("script-catalog.md",text)
        blank=m.build_catalog_prompt("iClone",{})
        self.assertIn("ยังไม่ได้เลือกงาน",blank);self.assertNotIn("Film",blank)

    def test_catalog_prompt_is_provider_independent(self):
        for mode in ("CC5", "iClone"):
            text=m.build_catalog_prompt(mode,{})
            self.assertIn("ไม่จำเป็นต้องผ่าน Dino",text)
            self.assertIn("Terminal/CLI",text)
            self.assertIn("ไม่เขียนสถานะจำลอง",text)
        self.assertIn("Ai-cc5.cmd",m.build_catalog_prompt("CC5",{}))
        self.assertIn("mcp_server/server.py --cli",m.build_catalog_prompt("iClone",{}))

    def test_catalog_prompt_contains_full_operating_workflow(self):
        for mode in ("CC5", "iClone"):
            text=m.build_catalog_prompt(mode,{})
            for required in ("สำรวจความสามารถ", "คำสั่งล่าสุด", "วงจรทุกขั้น", "planned/running/applied/verified/blocked", "ไม่สร้างเช็กลิสต์ใหม่", "Python-first", "UI fallback", "Batch Execute", "Batch Read"):
                self.assertIn(required,text)
        cc5=m.build_catalog_prompt("CC5",{})
        self.assertIn("Ai-cc5-uv.cmd",cc5)
        self.assertIn("cc5_plugin/CC5Bridge/GARMENT_CREATION.md",cc5)
        ic=m.build_catalog_prompt("iClone",{})
        for required in ("workflow-checklists.md", "skill_info section=index", "plugin_capabilities", "เก้าขั้นกลาง", "prepare_prompt", "repair_check", "save_progress"):
            self.assertIn(required,ic)

    def test_face_uv_profile_requires_kandinsky_without_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            path=base/"docs/production/IMAGE_PROFILES.json"
            path.parent.mkdir(parents=True)
            script=base/"tools/edit_uv_via_tidmunz.py"
            script.parent.mkdir()
            script.touch()
            entry={"category":"Image","profile":"cc5_face_uv_4k","script":"tools/edit_uv_via_tidmunz.py","target":"CC_Base_Body/Std_Skin_Head/Diffuse","upscale_model":"Kandinsky","upscale_fallback":False}
            def write():
                path.write_text(json.dumps({"face_uv":entry}),encoding="utf-8")
            write()
            self.assertEqual(m.cc5_image_profile(base)["upscale_model"],"Kandinsky")
            entry["upscale_fallback"]=True
            write()
            self.assertIsNone(m.cc5_image_profile(base))
            entry.update(upscale_model="FSRCNN",upscale_fallback=False)
            write()
            self.assertIsNone(m.cc5_image_profile(base))

    def test_cc5_standard_reads_only_canonical_master_and_has_missing_state(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"iClone Story Pipeline"
            path,body,error=m.read_cc5_standard(root)
            self.assertEqual(path,Path(d)/"CC5 Characters/docs/production/THAI_CHARACTER_MASTER.md")
            self.assertEqual(body,"")
            self.assertTrue(error)
            path.parent.mkdir(parents=True)
            original="# Canonical CC5 master\n\nOnly the original.\n"
            path.write_text(original,encoding="utf-8-sig")
            before=path.read_bytes()
            self.assertEqual(m.read_cc5_standard(root),(path,original,""))
            self.assertEqual(path.read_bytes(),before)

    def test_cc5_actor_scope_and_no_inferred_pass(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"iClone Story Pipeline"
            base=Path(d)/"CC5 Characters"
            run=base/"runs/story"
            def write(path,obj):
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(json.dumps(obj),encoding="utf-8")
            write(base/"stories/story.json",{"title":"Test","characters":{"aa":{"name":"A"},"bb":{"name":"B"}}})
            write(run/"cast_brief.json",{"characters":[{"key":"cc","name":"C"}]})
            write(run/"ai_cc5_state.json",{"story":"story","actor":"aa","label":"ver","done":["fit"],
                  "review":{"review_sha":"r"},"export_sha":"e"})
            q=run/"ai_cc5/ver/qa.json"
            write(q,{"review_sha":"r","avatar_sha":"e","checks":{"Q03":{"result":"PASS","evidence":"expected"},
                "Q07":{"result":"FIX","evidence":"seam"}}})
            before=q.read_bytes()
            cast, data=m.cc5_checklist(root,"story","aa")
            a={row[0]:row[2] for row in data}
            b={row[0]:row[2] for row in m.cc5_checklist(root,"story","bb")[1]}
            self.assertEqual(list(cast),["cc","aa","bb"])
            self.assertEqual((a["fit"],a["Q03"],a["Q07"],a["headshot"]),("done","review","fix","unknown"))
            self.assertEqual((b["fit"],b["Q07"]),("pending","pending"))
            self.assertEqual(q.read_bytes(),before)
            self.assertEqual(m.cc5_checklist(root,"../story"),({},[]))

    def test_direct_formframe_job_identity_without_raw_arguments(self):
        from scripts import workspace_tool_catalog as c
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"state.sqlite3";root=Path(d)/"story"
            exe=str(c.formframe_executable(root))
            with sqlite3.connect(p) as db:
                db.execute("create table jobs(id text primary key,state text,payload text)")
                for i,args,code in (("a",["inspect","PRIVATE_VALUE"],0),("b",["tool","describe"],0),
                                    ("c",["mesh-qa","--dry-run"],0),("d",["framing-qa"],2)):
                    db.execute("insert into jobs values(?,?,?)",(i,"finished",json.dumps({"argv":[exe,*args],"exit_code":code,"started":1,"finished_at":2})))
            db.close()
            before=p.read_bytes()
            rows,error=m.read_jobs(p,root=root)
            self.assertFalse(error)
            self.assertNotIn("PRIVATE_VALUE",json.dumps(rows))
            self.assertEqual(p.read_bytes(),before)
            report=c.usage_report(rows)["tools"]["formframe"]
            self.assertEqual((report["calls"],report["work"],report["discovery"],report["dry_run"],report["failed"]),(4,2,1,1,1))

    def test_readonly_jobs_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"state.sqlite3"
            with sqlite3.connect(p) as c:
                c.execute("create table jobs(id text primary key,state text,payload text)")
                c.execute("insert into jobs values(?,?,?)",("legacy","finished",json.dumps({"argv":["python","PRIVATE_VALUE"],"stdout":"PRIVATE_VALUE","exit_code":0})))
                c.execute("insert into jobs values(?,?,?)",("new","running",json.dumps({"argv":["python","-c","print(1)"],"workspace":{"call_id":"call","tool":"shell","scope":{"story":"Film","part":7,"display_safe":True},"command":'["python","-c","print(1)"]'},"workspace_display":{"stdout":"hello","updated_at":1}})))
            c.close()
            before=p.read_bytes()
            rows,error=m.read_jobs(p)
            self.assertFalse(error);self.assertEqual(len(rows),2)
            self.assertNotIn("PRIVATE_VALUE",json.dumps(rows))
            self.assertTrue(m.matches(rows[0],("Film",7)))
            self.assertFalse(m.matches(rows[0],("Film",8)))
            self.assertEqual(rows[0]["output"]["stdout"],"hello")
            self.assertEqual(rows[1]["status"],"completed")
            self.assertEqual(p.read_bytes(),before)
            self.assertEqual(len(m.read_jobs(p,limit=1,explicit_id="legacy")[0]),2)
    def test_cc5_repair_job_scope_is_derived_from_real_runner_path(self):
        cc5=m.ROOT.parent/"CC5 Characters"
        runner=str(cc5/"tools/cc5.py")
        script=str(cc5/"runs"/"a_story"/"garment_creation"/"a_story_actor"/"rev1"/"run_existing_sleeve_repair.py")
        scope,rel=m.cc5_bridge_job_scope("python.exe",runner,"run",script)
        self.assertEqual(scope,{"workflow":"cc5","story":"a_story","actor":"actor","step":"fit","label":"rev1"})
        self.assertIn("run_existing_sleeve_repair.py",rel)
        self.assertEqual(m.cc5_bridge_job_scope("python.exe",runner,"status",script),({},""))
        self.assertEqual(m.cc5_bridge_job_scope("python.exe",runner+"x","run",script),({},""))
        self.assertEqual(m.cc5_bridge_job_scope("python.exe",runner,"run",str(cc5/"tools/replace_diagnostic.py")),({},""))
        self.assertEqual(m.cc5_bridge_job_scope("python.exe",runner,"run",script.replace("run_existing_sleeve_repair","texture")),({},""))

    def test_merge_job_state_not_call_success(self):
        ev=[{"event":"workspace_tool_started","source":"dino_mcp","call_id":"abc","at":1,"scope":{"story":"Film","part":7},"tool":"shell"},
            {"event":"workspace_tool_finished","source":"dino_mcp","call_id":"abc","at":2,"scope":{"story":"Film","part":7},"job_id":"jid","status":"completed"}]
        job={"id":"job:jid","job_id":"jid","call_id":"abc","at":1,"scope":{"story":"Film","part":7},"status":"running"}
        rows,_=m.merge_activity(ev,[job],now=3)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]["status"],"running");self.assertEqual(rows[0]["at"],1)
    def test_partial_log_and_redaction(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"log";v={"event":"workspace_tool_started","source":"story_mcp","call_id":"a","at":1,"command":"Authorization: Bearer FAKE"}
            p.write_text("legacy\n@workspace "+json.dumps(v)+"\n@workspace {",encoding="utf-8")
            r=m.tail_events(p,b"@workspace ")
            self.assertEqual(len(r),1);self.assertEqual(r[0]["command"],m.MASK)
    def test_loop_warning_excludes_poll_and_dry_run(self):
        now=time.time()
        base={"tool":"shell","fingerprint":"same","scope":{},"status":"failed","at":now-1,"parameters":{"operation":"run"}}
        self.assertEqual(m.loop_warnings([base]*3,now)[0]["count"],3)
        self.assertFalse(m.loop_warnings([{**base,"parameters":{"operation":"status"}}]*3,now))
        self.assertFalse(m.loop_warnings([{**base,"parameters":{"operation":"run","dry_run":True}}]*3,now))
        self.assertFalse(m.loop_warnings([base]*3+[{**base,"status":"completed","at":now}],now))
    def test_public_plan_only_no_production_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"stories").mkdir();(root/"progress").mkdir()
            story=root/"stories/Film.json";story.write_text(json.dumps({"name":"Film","parts":[{"n":7}]}))
            before=story.read_bytes()
            with patch.object(server,"ROOT",root),patch.dict("os.environ",{"ICLONE_WORKSPACE_OBSERVATION":"1"}):
                r=json.loads(server.central_work_standard("Film",7,action="workspace_plan",
                  plan={"tasks":[{"id":"read","label":"Inspect","tool":"scene_command","pass_when":"readback"}]}))
                self.assertFalse(r["scene_changed"]);self.assertFalse(r["render_authorized"])
                self.assertEqual(r["task_count"],1)
                with self.assertRaises(ValueError):server.central_work_standard("Film",8,action="workspace_plan",plan={"tasks":[]})
                with self.assertRaises(ValueError):server.central_work_standard("Film",7,action="workspace_plan",user_said="render",plan={"tasks":[]})
            self.assertEqual(story.read_bytes(),before)
            self.assertFalse((root/"parts").exists())
            events=m.tail_events(root/"progress/now_log.txt",b"@workspace ")
            plan=next(x for x in events if x["event"]=="workspace_plan")
            self.assertEqual(plan["scope"]["part"],7);self.assertEqual(plan["tasks"][0]["id"],"read")
    def test_scope_cannot_be_overridden_by_label(self):
        s=server._workspace_scope({"story":"Film","part":7,"workspace":{"story":"Other","part":99,"task_id":"read","run_id":"run"}})
        self.assertEqual((s["story"],s["part"]),("Film",7));self.assertEqual(s["task_id"],"read")
    def test_preview_hash(self):
        from PIL import Image
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"image.png";Image.new("RGB",(8,8)).save(p)
            im,label=m.preview_image({"path":str(p),"proof":{"sha256":hashlib.sha256(p.read_bytes()).hexdigest()},"label":"unknown"})
            self.assertIn("verified",label);self.assertEqual(im.size,(8,8))
            _,label=m.preview_image({"path":str(p),"proof":{"sha256":"0"*64},"label":"unknown"})
            self.assertIn("mismatch",label)

    def test_window_poll_never_creates_console(self):
        import subprocess
        owner = m.load_module(ROOT/"scripts/workflow_state.py", "window_poll_test")
        fake = subprocess.CompletedProcess([], 0, '{"title":"Test","identity":"1:2","responding":true}', "")
        with patch("subprocess.run", return_value=fake) as run:
            self.assertEqual(owner.live_snapshot(), {"title":"Test","identity":"1:2","responding":True})
            self.assertEqual(run.call_args.kwargs["creationflags"], getattr(subprocess,"CREATE_NO_WINDOW",0))
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("powershell",8)):
            self.assertEqual(owner.live_snapshot(), {})

    def test_history_keeps_finished_failed_and_scoped_rows_without_selection(self):
        states=("running","completed","failed","returned","timed_out","blocked","cancelled")
        rows=[{"id":st,"status":st,"scope":{}} for st in states]
        scoped={"id":"part","status":"completed","scope":{"story":"Film","part":7}}
        other={"id":"other","status":"failed","scope":{"story":"Other","part":2}}
        cc5={"id":"cc5","status":"completed","scope":{"workflow":"cc5","story":"Film","actor":"a","step":"fit"}}
        data=rows+[scoped,other,cc5]
        self.assertEqual(m.history_activity(data),rows+[scoped,other])
        self.assertEqual(m.history_activity(data,None,False),[scoped,other])
        self.assertEqual(m.history_activity(data,("Film",7),True),rows+[scoped])
        self.assertEqual(m.history_activity(data,("Film",7),False),[scoped])

    def test_history_preserves_job_identity_after_completion(self):
        running={"id":"job:j1","job_id":"j1","source":"dino_job","tool":"shell","at":1,"status":"running","scope":{}}
        finished={**running,"status":"completed","finished_at":2}
        before,_=m.merge_activity([], [running],now=1)
        after,_=m.merge_activity([], [finished],now=2)
        a=m.history_activity(before);b=m.history_activity(after)
        self.assertEqual(len(a),1);self.assertEqual(len(b),1)
        self.assertEqual(a[0]["id"],b[0]["id"])
        self.assertEqual(b[0]["status"],"completed")

    def test_follow_actual_scoped_calls_without_optional_plan(self):
        row={"id":"exact","scope":{"story":"Film","part":7},"tool":"scene_command","command":"{}", "status":"started","at":10}
        other={**row,"id":"other","scope":{"story":"Film","part":8},"at":30}
        old={**row,"id":"old","status":"returned","at":20}
        shell={**row,"id":"legacy","scope":{},"tool":"shell","command":"","status":"running","at":40}
        diag={**row,"id":"diag","tool":"diagnostics","at":50}
        self.assertEqual(m.follow_activity([row,other,old,shell,diag],("Film",7)),"exact")
        self.assertEqual(m.follow_activity([old,other,shell,diag],("Film",7)),"old")
        self.assertIsNone(m.follow_activity([other,shell,diag],("Film",7)))
        self.assertEqual(m.follow_activity([other],("Film",8)),"other")


    def test_developer_health_separates_blockers_running_and_failed(self):
        now=10000
        def row(id,st,age=10,**kw):
            return dict(id=id,source="story_mcp",tool="scene_command",status=st,at=now-age,scope={"story":"Film","part":7},**kw)
        rows=[row("a","failed",exit_code=2,command="PRIVATE_VALUE"),row("b","blocked"),
              row("c","running",age=400),row("d","approval_required",age=500),
              row("e","result not observed"),row("f","returned",summary={"qa_pass":False}),row("old","failed",age=8000)]
        report=m.developer_health(rows,now=now,target=("Film",7))
        self.assertEqual({x["kind"] for x in report["findings"]},{"failed","blocked","long_running","missing_result"})
        self.assertEqual(report["sample_count"],6)
        self.assertNotIn("PRIVATE_VALUE",json.dumps(report))
        self.assertEqual(next(x for x in report["findings"] if x["kind"]=="long_running")["severity"],"info")
        self.assertEqual(m.developer_health(rows,now=now,target=("Film",8))["sample_count"],0)

    def test_health_plan_gap_no_fake_qa(self):
        row={"id":"call","source":"story_mcp","tool":"scene_command","status":"returned","at":9999,
             "scope":{"story":"Film","part":7},"parameters":{"dry_run":False,"edits":[{"op":"pose_set_keys"}]}}
        r=m.developer_health([row,row],now=10000)
        self.assertEqual(r["sample_count"],1)
        self.assertEqual(r["findings"][0]["kind"],"plan_not_observed")
        self.assertEqual(r["findings"][0]["severity"],"info")
        self.assertEqual(m.developer_health([row],[{"scope":{"story":"Film","part":7}}],now=10000)["findings"],[])

    def test_health_missing_sources_readonly(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);report=m.health_report(p,p)
            self.assertEqual(report["sample_count"],0)
            self.assertEqual(report["finding_count"],3)
            self.assertTrue(all(f["kind"]=="source_unavailable" for f in report["findings"]))
            self.assertEqual(list(p.iterdir()),[])

    def test_event_cache_append_rewrite_and_redaction(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"engine.log"
            def event(cid,cmd):
                return json.dumps({"event":"workspace_tool_started","source":"story_mcp","call_id":cid,"at":1,"command":cmd})+"\n"
            path.write_text(event("a","Authorization: Bearer fixture")+event("b","read current"),encoding="utf-8")
            a=m.tail_events(path,max_events=2)
            self.assertEqual([x["call_id"] for x in a],["a","b"])
            self.assertEqual(a[0]["command"],m.MASK)
            a[1]["command"]="tampered cached result"
            with path.open("a",encoding="utf-8") as stream:stream.write(event("c","new task"))
            b=m.tail_events(path,max_events=2)
            self.assertEqual([(x["call_id"],x["command"]) for x in b],[("b","read current"),("c","new task")])
            path.write_text(event("d","replaced log"),encoding="utf-8")
            self.assertEqual([x["call_id"] for x in m.tail_events(path)],["d"])

    def test_fast_redaction_keeps_original_secret_semantics(self):
        import re
        old=re.compile(m.SECRET.pattern.replace("(?<![A-Za-z0-9_-])",""))
        for s in ("a"*1000,"x"*25+"."+"y"*18+"."+"z"*17,
                  "prefix Authorization: Bearer fake", "token=foo",
                  "ordinary Thai text \x01 \n", "a"*17+"."+"b"*17+".short"):
            self.assertEqual(bool(old.search(s)),bool(m.SECRET.search(s)))
        self.assertEqual(m.safe("normal\x01\t\n"),"normal\t\n")

    def test_cc5_view_reads_only_selected_actor_without_sync(self):
        with patch.object(m,"cc5_stories",return_value=[("story","Story")]), \
             patch.object(m,"cc5_checklist",return_value=({"a":"A","b":"B"},[("face_uv","UV","review","")] )) as checklist, \
             patch.object(m,"cc5_preview_inventory",return_value=[]) as preview, \
             patch.object(m,"cc5_observed_activity",return_value=[]) as obs, \
             patch.object(m,"cc5_step_image_plan",return_value={"status":"fixture"}) as route, \
             patch.object(m,"cc5_sync_desktop_images") as sync:
            v=m.read_cc5_view(ROOT,("story","b","face_uv"))
            self.assertEqual(v["actor"],"b")
            checklist.assert_called_once_with(ROOT,"story","b")
            preview.assert_called_once_with(ROOT,"story","b","face_uv")
            obs.assert_called_once_with(ROOT,"story","b","face_uv")
            route.assert_called_once_with(ROOT,"story","b","face_uv")
            sync.assert_not_called()

    def test_full_workspace_prompt_uses_exact_owner_and_does_not_truncate(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"stories").mkdir()
            (root/"stories/Film.json").write_text(json.dumps({"name":"Film","parts":[{"n":"7","master":[10,20]}]}),encoding="utf-8")
            text="OWNER_FULL_BEGIN\n"+("x"*240000)+"\nOWNER_FULL_END"
            chosen={"story":"Film","part":7,"step":"4","shot":"C02"}
            with patch.object(m,"_build_part_brief",return_value=text) as build:
                out=m.build_workspace_prompt(root,"iClone",chosen)
            build.assert_called_once_with(root.resolve(),"Film",7)
            self.assertIn(text,out);self.assertIn("bda_agent.py",out)
            self.assertIn("ไม่ใช่การอนุมัติ",out)
            with patch.object(m,"_build_part_brief") as build,patch.object(m,"_build_intake_brief",return_value="intake"):
                self.assertIn("Film",m.build_workspace_prompt(root,"iClone",{"story":"Film"}))
                build.assert_not_called()

    def test_full_prompt_rejects_source_change_during_build(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"stories").mkdir()
            f=root/"stories/Film.json";f.write_text("before",encoding="utf-8")
            def change(*args):
                f.write_text("after",encoding="utf-8");return "full"
            with patch.object(m,"_build_part_brief",side_effect=change):
                with self.assertRaisesRegex(ValueError,"เปลี่ยนระหว่าง"):m.build_workspace_prompt(root,"iClone",{"story":"Film","part":7})

    def test_prompt_completion_does_not_copy_stale_or_failed_result(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from concurrent.futures import Future
        request=("iClone",{"story":"Film","part":7,"step":"4"})
        for current,failed,should_copy in (
            (("iClone",{"story":"Film","part":8,"step":"4"}),False,False),
            (request,True,False),
            (("iClone",{"story":"Film","part":7,"step":"4","shot":"new_observed_shot"}),False,True)):
            f=Future()
            if failed:f.set_exception(ValueError("fixture"))
            else:f.set_result("full text")
            ui=SimpleNamespace(prompt_future=f,prompt_request=request,catalog_prompt_button=Mock(),catalog_prompt_notice=Mock(),
                catalog_prompt_context=lambda:current,clipboard_clear=Mock(),clipboard_append=Mock())
            m.Workspace.finish_catalog_prompt(ui)
            self.assertIsNone(ui.prompt_future)
            self.assertEqual(ui.clipboard_append.call_count,int(should_copy))
            self.assertEqual(ui.clipboard_clear.call_count,int(should_copy))
            if should_copy:ui.clipboard_append.assert_called_once_with("full text")

    def test_prompt_click_submits_one_worker_and_does_not_copy_synchronously(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from concurrent.futures import Future
        future=Future();pool=Mock();pool.submit.return_value=future
        ui=SimpleNamespace(prompt_future=None,prompt_request=None,catalog_prompt_context=lambda:("iClone",{"story":"Film","part":7}),
            root=ROOT,pool=pool,catalog_prompt_button=Mock(),catalog_prompt_notice=Mock(),clipboard_clear=Mock(),clipboard_append=Mock())
        m.Workspace.copy_catalog_prompt(ui);m.Workspace.copy_catalog_prompt(ui)
        pool.submit.assert_called_once_with(m.build_workspace_prompt,ROOT,"iClone",{"story":"Film","part":7})
        ui.clipboard_clear.assert_not_called();ui.clipboard_append.assert_not_called()

    def test_unselected_iclone_copies_intake_not_old_part(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from concurrent.futures import Future
        with patch.object(m,"_build_intake_brief",return_value="intake full standards") as intake, \
             patch.object(m,"_build_part_brief") as part,patch.object(m.tool_catalog,"prompt_routes",return_value="routes"):
            text=m.build_workspace_prompt(ROOT,"iClone",{})
            self.assertTrue(text.startswith("intake full standards"))
            intake.assert_called_once_with(ROOT.resolve());part.assert_not_called()
        f=Future();pool=Mock();pool.submit.return_value=f
        ui=SimpleNamespace(prompt_future=None,prompt_request=None,catalog_prompt_context=lambda:("iClone",{}),
            root=ROOT,pool=pool,catalog_prompt_button=Mock(),catalog_prompt_notice=Mock(),clipboard_clear=Mock(),clipboard_append=Mock())
        m.Workspace.copy_catalog_prompt(ui);m.Workspace.copy_catalog_prompt(ui)
        pool.submit.assert_called_once_with(m.build_workspace_prompt,ROOT,"iClone",{})
        f.set_result("intake full standards")
        m.Workspace.finish_catalog_prompt(ui)
        ui.clipboard_append.assert_called_once_with("intake full standards")
        self.assertIn("ถามบทและความยาว",ui.catalog_prompt_notice.set.call_args.args[0])

    def test_cc5_unselected_has_full_intake_not_old_actor(self):
        text=m.build_workspace_prompt(ROOT,"CC5",{})
        self.assertIn("เริ่มงาน CC5",text)
        self.assertIn("{DRIVE}",text)
        self.assertIn("THAI_CHARACTER_MASTER.md",text)

    def test_cc5_no_fallback_to_prior_story_or_first_actor(self):
        with patch.object(m,"cc5_stories",return_value=[("old","Old"),("chosen","Chosen")]), \
             patch.object(m,"cc5_checklist",return_value=({"a":"A","b":"B"},[("fit","Fit","review","")])) as checklist, \
             patch.object(m,"cc5_preview_inventory") as preview:
            empty=m.read_cc5_view(ROOT,("","",""))
            self.assertEqual(empty["catalog"],[]);checklist.assert_not_called()
            view=m.read_cc5_view(ROOT,("chosen","",""))
            self.assertEqual(view["catalog"],[("chosen","Chosen")]);self.assertEqual(view["actor"],"")
            self.assertEqual(view["rows"],[]);preview.assert_not_called()
            checklist.assert_called_once_with(ROOT,"chosen",None)

    def test_unscoped_standard_outline_shows_canonical_rows_not_old_story(self):
        mon=m.Monitor(ROOT,m.DINO)
        w,rec,shots,registry=mon.worksheet(None)
        self.assertEqual([r["step"] for r in w["steps"]],list(range(1,10)))
        self.assertTrue(all(r["status"]=="not_checked" for r in w["steps"]))
        self.assertIsNone(rec);self.assertEqual(shots,[])
        self.assertFalse(w["live_verified"]);self.assertFalse(w["render_authorized"])
        self.assertTrue(registry)

    def test_story_archive_removes_only_exact_registry_and_parts(self):
        import sqlite3
        from contextlib import closing
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"project";(root/"stories").mkdir(parents=True);(root/"parts").mkdir();dino=Path(d)/"dino";dino.mkdir()
            with closing(sqlite3.connect(dino/"state.sqlite3")) as c,c:c.execute("create table jobs (state text,payload text)")
            a=root/"stories/Old.json";a.write_text(json.dumps({"name":"Old","parts":[{"n":"1"}]}),encoding="utf-8")
            b=root/"parts/Old_1.json";b.write_text(json.dumps({"story":"Old","part":1}),encoding="utf-8")
            other=root/"stories/New.json";other.write_text(json.dumps({"name":"New"}),encoding="utf-8")
            asset=root/"Old.iProject";asset.write_bytes(b"keep")
            saved=[a.read_bytes(),b.read_bytes()]
            with closing(sqlite3.connect(dino/"state.sqlite3")) as c,c:c.execute("insert into jobs values (?,?)",("running",json.dumps({"workspace":{"scope":{"story":"Old"}}})))
            with self.assertRaises(ValueError):m.archive_registered_story(root,dino,"iClone","Old")
            self.assertTrue(a.exists())
            with closing(sqlite3.connect(dino/"state.sqlite3")) as c,c:c.execute("delete from jobs")
            r=m.archive_registered_story(root,dino,"iClone","Old")
            self.assertEqual(m.stories(root),["New"]);self.assertFalse(a.exists());self.assertFalse(b.exists())
            self.assertEqual([(Path(r["archive"])/x["relative"]).read_bytes() for x in r["files"]],saved)
            self.assertEqual(asset.read_bytes(),b"keep");self.assertTrue(other.exists())

    def test_part_prompt_scope_is_independent_of_live_step(self):
        self.assertEqual(m.prompt_scope_key("iClone",{"story":"Film","part":2,"step":"1"}),m.prompt_scope_key("iClone",{"story":"Film","part":2,"step":"7","shot":"C03"}))
        self.assertNotEqual(m.prompt_scope_key("iClone",{"story":"Film","part":2}),m.prompt_scope_key("iClone",{"story":"Film","part":3}))

    def test_final_review_prompt_scope_and_no_render(self):
        text=m.final_review_prompt("Film",4,{"status":"required","windows":[]})
        self.assertIn('"story": "Film", "part": 4, "action": "review"',text)
        self.assertIn("No automatic repair, save, render or approval",text)
        self.assertIn("lipsync_playback",text)

    def test_story_overview_exact_parts_no_cross_story_or_inferred_pass(self):
        base={"dots":{"script":"green","plan":"green","audio":"green","lip":"red"},"speech_requirements":{"status":"required","windows":[{},{}]}}
        pending={"dots":{"script":"green","plan":"gray","audio":"green","lip":"gray"},"speech_requirements":{"status":"unknown"}}
        rows=[m.part_overview_row(1,base),m.part_overview_row(2,pending)]
        result=m.summarize_story_signals("Film",rows)
        self.assertEqual(result["counts"],{"script":2,"plan":1,"audio":2})
        self.assertEqual(result["colors"]["plan"],"gray")
        self.assertEqual(result["colors"]["lip"],"red")
        self.assertEqual(result["lip_parts"],[1])
        self.assertEqual(result["lip_unknown"],[2])
        self.assertEqual(result["lip_windows"],2)
        with tempfile.TemporaryDirectory() as d:
            mon=m.Monitor(Path(d),Path(d))
            with patch.object(m,"parts",side_effect=lambda root,story:[1,2] if story=="Film" else [3] if story=="Other" else []),patch.object(mon,"worksheet",side_effect=lambda target:(base if target==("Film",1) else pending,None,[],[])) as read:
                mon.key="selected-key";mon.cache="selected-cache"
                r=mon.story_overview("Film")
                self.assertEqual(r["lip_parts"],[1])
                self.assertEqual((mon.key,mon.cache),("selected-key","selected-cache"))
                self.assertEqual(read.call_count,2)
                self.assertEqual(mon.story_overview("Film")["lip_parts"],[1])
                self.assertEqual(read.call_count,2)
                other=mon.story_overview("Other")
                self.assertEqual(other["lip_parts"],[])
                self.assertEqual([r["part"] for r in other["rows"]],[3])
                self.assertEqual(mon.story_overview(""),{})

    def test_compact_lip_dot_requires_revision_bound_playback(self):
        from unittest.mock import patch
        import hashlib
        w={"storyboard":{"ready":True,"audio_status":"validated"},"speech_requirements":{"status":"required","windows":[{"shot":"S","actor":"A"}],"source_validated":True,"plan_complete":True,"review_fingerprint":"fixture"}}
        record={"story":"Film","part":4,"rows":[{"group":"lipsync","check":"pass_"}]}
        with tempfile.TemporaryDirectory() as d,patch.object(m,"exact_source_files",return_value=({"story":"Film"},"x",[],{})):
            p=Path(d)/"evidence.json";p.write_bytes(b"fixture evidence")
            self.assertEqual(m.part_signals(Path(d),("Film",4),w,record)[0]["lip"],"red")
            record["live_checks"]=[{"shot":"S","actor":"A","check":"lipsync_playback","fingerprint":"fixture","result":"pass","observation":"fixture","evidence":str(p),"evidence_sha256":hashlib.sha256(p.read_bytes()).hexdigest()}]
            self.assertEqual(m.part_signals(Path(d),("Film",4),w,record)[0]["lip"],"green")
            w["speech_requirements"]["review_fingerprint"]="changed"
            self.assertEqual(m.part_signals(Path(d),("Film",4),w,record)[0]["lip"],"red")
            w["speech_requirements"]["status"]="not_required"
            self.assertEqual(m.part_signals(Path(d),("Film",4),w,record)[0]["lip"],"gray")

    def test_producer_part_progress_keeps_real_blockers(self):
        data={"target":("Film",1),"worksheet":{"steps":[{"step":1,"title":"Plan","status":"fail"},{"step":2,"title":"Scene","status":"pending"}],"storyboard":{"duration_seconds":60.28,"cards":[{}],"issues":["T1_C01: missing image"]}}}
        text=m.part_progress_text(data)
        for v in ("Film","60.28","ยังไม่ผ่านขั้น 1","T1_C01: missing image"):
            self.assertIn(v,text)
        self.assertNotIn("Film",m.part_progress_text({"target":None}))




if __name__=="__main__":unittest.main()
