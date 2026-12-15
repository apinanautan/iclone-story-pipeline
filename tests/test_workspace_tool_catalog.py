import unittest,tempfile
from pathlib import Path
from scripts import workspace_tool_catalog as c
from scripts import live_workspace as w
class CatalogTests(unittest.TestCase):
    def test_build_filters_and_upstream_flags(self):
        rows=c.index(c.ROOT,registry=[{"name":"fixture"}])
        build=c.filter_catalog_rows(rows,"",True)
        self.assertEqual(set(r["build_group"] for r in build),set(c.BUILD_GROUPS))
        self.assertEqual(len({r["id"] for r in build}),len(build))
        house=c.filter_catalog_rows(rows,"",True,"บ้าน / อาคาร")
        self.assertIn("build-angelo-python",[r["id"] for r in house])
        ref=next(r for r in house if r["id"]=="build-building-tools")
        self.assertEqual(ref["mode"],"reference")
        self.assertFalse(ref["command"])
        self.assertEqual(ref["official_url"],"https://github.com/ranjian0/building_tools")
        self.assertNotIn("angelo-motion",[r["id"] for r in build])

    def test_resume_missing_board_copies_manual_packet_only(self):
        from unittest.mock import patch,Mock
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch("mcp_server.openplugin.producer_runtime.Goal.status",return_value={"status":"no_goal"}),patch.object(c,"read_story_tool") as native:
                result=c.build_resume_packet(root,"Film",5)
                self.assertTrue(result["manual_only"])
                self.assertIsNone(result["step"])
                self.assertFalse(result["live_ready"])
                self.assertFalse(result["payload"]["live_scene_verified"])
                self.assertIn('workflow={"mode":"manual"}',result["prompt"])
                self.assertIn("full-part production",result["prompt"])
                self.assertEqual(result["payload"]["metadata"]["workspace"]["part"],5)
                native.assert_not_called()
                self.assertFalse((root/"parts").exists())
            for status in ("ready","in_flight","paused","reconcile_required"):
                with patch("mcp_server.openplugin.producer_runtime.Goal.status",return_value={"status":status}):
                    with self.assertRaises(RuntimeError):c.build_resume_packet(root,"Film",5)

    def test_resume_manual_packet_finishes_copy_without_step(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        result={"prompt":"manual continuation","manual_only":True,"step":None,"live_ready":False}
        f=Mock();f.done.return_value=True;f.result.return_value=result
        ui=SimpleNamespace(resume_future=f,resume_target=("Film",5),resume_button=Mock(),
            standard_mode=SimpleNamespace(get=lambda:"iClone"),target=lambda:("Film",5),
            clipboard_clear=Mock(),clipboard_append=Mock(),catalog_prompt_notice=Mock(),put=Mock(),plan_text=Mock())
        w.Workspace.finish_resume(ui)
        ui.clipboard_append.assert_called_once_with(result["prompt"])
        ui.put.assert_called_once_with(ui.plan_text,result["prompt"])
        self.assertIsNone(ui.resume_future)
        self.assertNotIn("None",str(ui.catalog_prompt_notice.set.call_args))

    def test_resume_does_not_claim_legacy_goal_and_preserves_ownership(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"parts").mkdir();(root/"parts/Demo_1.json").write_text("{}")
            goal={"story":"Demo","part":1,"status":"ready","run_id":"a"*32,"step":4}
            with patch("mcp_server.openplugin.producer_runtime.Goal.status",return_value=goal), patch.object(c,"read_story_tool") as native:
                for state in ("ready","paused","in_flight","reconcile_required","blocked"):
                    goal["status"]=state
                    with self.assertRaisesRegex(RuntimeError,"Existing execution ownership"):c.build_resume_packet(root,"Demo",1)
                native.assert_not_called()
            report={"story":"Demo","part":1,"allowed_step":4,"native_ready_for_work":True,"steps":[]}
            with patch("mcp_server.openplugin.producer_runtime.Goal.status",return_value={"status":"no_goal"}),patch.object(c,"read_story_tool",return_value=report) as native:
                packet=c.build_resume_packet(root,"Demo",1)
                self.assertEqual(packet["step"],4)
                self.assertNotIn("goal_ready",packet)
                self.assertNotIn("after_gate",packet["prompt"])
                self.assertNotIn("Dino Goal",packet["prompt"])
                native.assert_called_once()

    def test_iclone_pose_views_registered_without_auto_run(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"story";(root/"scripts").mkdir(parents=True)
            registry=[{"tool":"scene_command","signature":"scene_command(...)"}]
            tool_id="mcp:story:iclone-pose-views"
            row={r["id"]:r for r in c.index(root,{},registry,root/"no-db")}[tool_id]
            self.assertEqual(row["command"],"")
            entry=root/"scripts/ic8_capture_pose_views.ps1"
            entry.write_text("not run by catalog",encoding="utf-8")
            rows=c.index(root,{},registry,root/"no-db")
            row={r["id"]:r for r in rows}[tool_id]
            self.assertIn(row,c.filtered(rows,"ตรวจท่า 5 มุม"))
            self.assertIn(str(entry),row["command"])
            self.assertIn("-CenterX",row["command"])
            self.assertNotIn("ลูกเทวดา",row["command"])
            self.assertEqual(row["mode"],"template")
    def test_discovery_and_missing(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"story";root.mkdir()
            g=root.parent/"CC5 Characters"/"tools/garment_pipeline";g.mkdir(parents=True)
            (g/"uv_layout_map.py").write_text("def main(): pass\n")
            (g/".venv/Scripts").mkdir(parents=True)
            (g/".venv/Scripts/python.exe").touch()
            (g/"new_tool.py").write_text("def repair(): pass\n")
            (g/"backup_old.py").write_text("def main(): pass\n")
            rows=c.index(root,{"tools":["shell"]},[],root/"no-db")
            by={x["id"]:x for x in rows}
            self.assertEqual(len(rows),len(by))
            self.assertIn("source:tools/garment_pipeline/new_tool.py",by)
            self.assertNotIn("source:tools/garment_pipeline/backup_old.py",by)
            self.assertEqual(by["uv-layout"]["mode"],"template")
            self.assertEqual(by["uv-finish"]["command"],"")
            self.assertEqual(by["source:tools/garment_pipeline/new_tool.py"]["command"],"")
            self.assertEqual(by["mcp:dino:shell"]["status"],"พบจาก diagnostics")
            self.assertIn("uv-layout",[x["id"] for x in c.filtered(rows,"UV")])
    def test_prompt_preserves_current_qa(self):
        p=w.build_catalog_prompt("CC5",{"story":"test","actor":"actor","step":"fit"})
        for term in ("workspace_tool_catalog.py","verified_parts.json","material_base_colors.json","blender/render_views.py","ยกเลิก Forma/Rust"):
            self.assertIn(term,p)
        self.assertEqual(list(c.UV_STAGES),["fabric","uv_map","bump"])
        self.assertNotIn("workspace_tool_catalog.py",w.build_catalog_prompt("iClone",{}))

    def test_details_are_existing_stage_and_source_registry(self):
        self.assertEqual(list(c.GARMENT_STAGES),["top","fabric","uv_map","bump"])
        p=w.build_catalog_prompt("CC5",{"story":"test","actor":"actor","step":"fit"})
        for term in ("รายละเอียดชุด:","silhouette","กระเป๋า","blender/render_views.py","verified_parts.json"):
            self.assertIn(term,p)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"story";root.mkdir()
            g=root.parent/"CC5 Characters"/"tools/garment_pipeline/blender";g.mkdir(parents=True)
            (g/"add_buttons.py").write_text("def make_button(): pass\n")
            rows=c.index(root,{"tools":["shell"]},[{"tool":"workspace_plan","signature":"workspace_plan()"}],root/"no-db")
            by={x["id"]:x for x in rows}
            self.assertEqual(by["button-mesh"]["status"],"พบไฟล์ต้นทาง")
            self.assertEqual(by["button-mesh"]["command"],"")
            self.assertIn("mcp:story:workspace_plan",by)
            self.assertIn("detail-design",by)

    def test_forma_retired_for_garments_but_retained_for_props(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"story";root.mkdir()
            g=root.parent/"CC5 Characters"/"tools/garment_pipeline"
            (g/"blender").mkdir(parents=True)
            (g/"bin").mkdir()
            (g/"qa_sheet.py").write_text("def main(): pass\n")
            (g/"blender/render_views.py").write_text("def main(): pass\n")
            (g/"bin/forma.exe").touch()
            by={x["id"]:x for x in c.index(root,{},[],root/"no-db")}
            self.assertNotIn("source:tools/garment_pipeline/qa_sheet.py",by)
            self.assertTrue(by["garment-qa"]["source"].endswith("render_views.py"))
            self.assertEqual(by["garment-qa"]["command"],"")
            self.assertIn("พร็อพ",by["forma-mesh"]["category"])
            self.assertTrue(by["forma-mesh"]["command"])

    def test_bda_original_cli_discovery_and_prompt(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"story";root.mkdir()
            with patch.dict("os.environ",{"APPDATA":str(Path(td)/"appdata")}):
                by={x["id"]:x for x in c.index(root,{},[],root/"no-db")}
                self.assertEqual(by["bda-anchor"]["command"],"")
                base,cli,verify=c.bda_paths()
                cli.parent.mkdir(parents=True)
                for f in (base/"blender_manifest.toml",cli,verify):
                    f.write_text("fixture",encoding="utf-8")
                row={x["id"]:x for x in c.index(root,{},[],root/"no-db")}["bda-anchor"]
                self.assertEqual(row["source"],str(cli))
                self.assertIn(str(cli),row["command"])
                self.assertTrue(row["command"].endswith(" list"))
                self.assertIn("BDA",c.detail(row))
                for mode in ("CC5","iClone"):
                    prompt=w.build_catalog_prompt(mode,{})
                    for token in ("BDA (Blender Design Anchor)","bda_agent.py","verify_review.py",
                                  "connect --session","pull --selection --instruction",
                                  "deliver <task.json>","ไม่ต้องผ่าน Codex","ไม่ใช้ BDA ใน AC9"):
                        self.assertIn(token,prompt)
                verify.unlink()
                self.assertEqual({x["id"]:x for x in c.index(root,{},[],root/"no-db")}["bda-anchor"]["command"],"")

    def test_catalog_blocks_empty_and_preserves_real_registry_signature(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"story";root.mkdir()
            g=root.parent/"CC5 Characters"/"tools/garment_pipeline";g.mkdir(parents=True)
            (g/"push_layers.py").touch()
            (g/"another_empty.py").touch()
            reg=[{"tool":"scene_command","signature":"scene_command(expected_scene, dry_run=True)","description":"Native scoped edits","route":"registered; verify loaded runtime before using"},
                 {"tool":"do_next_step","signature":"do_next_step(dry=True)","route":"legacy compatibility; not a production write route"}]
            by={x["id"]:x for x in c.index(root,{},reg,root/"no-db")}
            self.assertEqual(by["layer-push"]["command"],"")
            self.assertIn("ว่าง",by["layer-push"]["status"])
            self.assertNotIn("source:tools/garment_pipeline/another_empty.py",by)
            self.assertIn(reg[0]["signature"],by["mcp:story:scene_command"]["purpose"])
            self.assertIn("legacy",by["mcp:story:do_next_step"]["status"])
            self.assertEqual(by["mcp:story:do_next_step"]["command"],"")




    def test_rigfit_discovery_requires_runtime_and_receipt(self):
        import json
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td:
            with patch.dict("os.environ",{"LOCALAPPDATA":td}):
                row=c.rigfit_row()
                self.assertEqual(row["command"],"")
                base=Path(td)/"MyComp Bot/tools/rigfit"
                exe=base/".venv/Scripts/python.exe"
                exe.parent.mkdir(parents=True)
                exe.touch()
                self.assertEqual(c.rigfit_row()["command"],"")
                (base/"install-receipt.json").write_text(json.dumps({"mode":"cpu_contact","dependency_check":"passed","smoke":{"passed":5}}),encoding="utf-8")
                row=c.rigfit_row()
                self.assertEqual(row["mode"],"template")
                self.assertIn("-I -m rigfit.cli.main plugins",row["command"])
                self.assertIn("--culling C0",row["purpose"])
                self.assertIn("ยังไม่ทดสอบ",row["status"])
                exe.unlink()
                self.assertEqual(c.rigfit_row()["command"],"")


    def test_angelo_registration_and_exact_observed_route(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"story";root.mkdir()
            script=root/"scripts/angelo_motion.py";script.parent.mkdir()
            script.write_text("pass")
            rows=c.index(root,{},[{"tool":"scene_command"}],root/"no-db")
            entry=next(r for r in rows if r["id"]=="angelo-motion")
            self.assertIn("--help",entry["command"])
            classify=lambda a,**kw:c.classify_shell_job(root,root/"dino",str(root/"python.exe"),a,cwd=str(root),**kw)
            self.assertEqual(classify(["-B","-X","utf8","scripts/angelo_motion.py","A nod"])["operation"],"generate")
            self.assertEqual(classify([str(script),"--reuse","take.npz"])["operation"],"retarget")
            self.assertEqual(classify([str(script),"--help"])["usage_kind"],"discovery")
            self.assertEqual(classify([str(script),"A nod"],dry=True)["usage_kind"],"dry_run")
            self.assertEqual(classify(["other/angelo_motion.py","A nod"]),{})
            self.assertEqual(classify(["-c","print('angelo_motion.py')"]),{})

    def test_save_as_preflight_not_counted_as_edit(self):
        for v,expected in ((True,"check"),(False,"edit")):
            row={"tool":"central_work_standard","parameters":{"action":"save_as","project_copy":{"dry_run":v}}}
            self.assertEqual(c.observed_activity_kind(row),"save")
            self.assertEqual(c.observed_activity_mode(row),expected)
        row={"tool":"central_work_standard","parameters":{"action":"save_as","project_copy":{}}}
        self.assertEqual(c.observed_activity_mode(row),"check")

    def test_metadata_prompt_uses_actual_scope_without_automatic_disclosure(self):
        scope=c.workspace_call_metadata("iClone",{"story":"Film","part":"5","shot":"C1"})
        self.assertEqual(scope,{"workspace":{"workflow":"iclone","story":"Film","part":5,"shot":"C1"}})
        self.assertNotIn("display_safe",scope["workspace"])
        self.assertEqual(c.workspace_call_metadata("iClone",{"story":"Film"}),{})
        self.assertEqual(c.workspace_call_metadata("iClone",{"story":"Film","part":True}),{})
        self.assertEqual(c.workspace_call_metadata("CC5",{"story":"Film","actor":"a","step":"fit"})["workspace"]["actor"],"a")
        self.assertIn('"part": 5',c.metadata_prompt("iClone",{"story":"Film","part":5}))
        self.assertIn("display_safe",c.metadata_prompt("iClone",{}))

    def test_formframe_route_is_canonical_and_no_discovery_as_work(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"story";root.mkdir()
            exe=c.formframe_executable(root)
            self.assertEqual(c.formframe_row(root)["command"],"")
            exe.parent.mkdir(parents=True);exe.touch()
            (exe.parent.parent/"README.md").write_text("fixture",encoding="utf-8")
            self.assertIn("tool index --json",c.formframe_row(root)["command"])
            classify=lambda ex,args,**kw:c.classify_shell_job(root,root/"dino",str(ex),args,**kw)
            self.assertEqual(classify(exe,["framing-qa","--standalone"])["usage_kind"],"work")
            self.assertEqual(classify(exe,["tool","describe"])["usage_kind"],"discovery")
            self.assertEqual(classify(exe,["mesh-qa"],dry=True)["usage_kind"],"dry_run")
            self.assertEqual(classify(exe,["mesh-qa"],help_only=True)["usage_kind"],"discovery")
            self.assertEqual(classify(exe,["submit"])["usage_kind"],"unknown")
            self.assertEqual(classify(root/"fake/formframe.exe",["inspect"]),{})
            self.assertEqual(classify(root/"powershell.exe",["-Command",str(exe)]),{})
            rig=root/"dino/tools/rigfit/.venv/Scripts/python.exe"
            self.assertEqual(classify(rig,["-I","-m","rigfit.cli.main","inspect"])["tool_id"],"rigfit-cpu")
            self.assertEqual(classify(rig,["-I","-m","rigfit.cli.main","plugins"])["usage_kind"],"discovery")

    def test_usage_is_scoped_and_distinguishes_plan_discovery_and_work(self):
        sc={"story":"Film","part":1,"run_id":"r"}
        def row(i,op,kind,task,scope=sc,status="completed",ident="formframe"):
            return {"id":"job:"+i,"source":"dino_job","tool":"shell","tool_id":ident,"operation":op,"usage_kind":kind,
                    "scope":{**scope,"task_id":task},"status":status,"at":1,"duration_ms":10,"command":"PRIVATE_VALUE"}
        rows=[row("1","discover","discovery","a"),row("2","mesh-qa","work","b"),
              row("3","inspect","dry_run","a"),row("4","inspect","work","c",{"story":"Film","part":2,"run_id":"r"}),
              row("5","qa","work","d",status="failed",ident="rigfit-cpu"),row("6","inspect","work","e",{}),
              {"id":"artifact","source":"cc5_file","tool":"formframe","scope":sc}]
        rows.append(rows[1])
        catalog=[{"id":"formframe","title":"FormFrame","command":"test"},{"id":"rigfit-cpu","title":"RigFit","command":"test"},
                 {"id":"unused","title":"Unused","command":"test"},{"id":"source:ref","title":"Ref","command":""}]
        plan={"scope":sc,"tasks":[{"id":i,"tool":"FormFrame"} for i in "abcd"]}
        u=c.usage_report(rows,catalog,target=("Film",1),plan=plan)
        self.assertEqual(u["observed_calls"],4)
        self.assertEqual(u["tools"]["formframe"]["calls"],3)
        self.assertEqual(u["tools"]["formframe"]["work"],1)
        self.assertEqual(u["tools"]["rigfit-cpu"]["failed"],1)
        self.assertEqual(u["routes_not_observed"],["unused"])
        self.assertEqual(u["reference_not_observed"],["source:ref"])
        self.assertEqual([p["state"] for p in u["plan_tasks"]],["matching_discovery_or_unclassified_only","matching_work_call_observed","no_linked_call_observed","different_tool_observed"])
        self.assertNotIn("PRIVATE_VALUE",str(u))
        self.assertEqual(c.usage_report(rows,catalog)["tools"]["formframe"]["work"],3)

    def test_goal_round_exact_link(self):
        goal={"story":"Film","part":1,"run_id":"a"*32}
        lease={"round":2,"claimed_at":100,"task_prefix":"r02"}
        scope={**goal,"task_id":"r02-mesh","shot":"T1_C01"}
        def row(id,**kw):
            return {"id":id,"at":110,"scope":scope,"source":"dino_job","status":"completed","tool":"shell","tool_id":"formframe","operation":"mesh-qa","usage_kind":"work",**kw}
        rows=[row("ok"),row("old",at=99),row("foreign",scope={**scope,"run_id":"b"*32}),
              row("other-round",scope={**scope,"task_id":"r01-mesh"}),row("help",usage_kind="discovery"),
              row("pending",status="running",scope={**scope,"task_id":"missing"}),
              row("control",tool_id="producer-goal-control",operation="settle",status="running"),
              row("unknown",tool_id="wrapper",operation="unknown",usage_kind="unknown")]
        p={"scope":goal,"at":101,"tasks":[{"id":"r02-mesh","tool":"FormFrame","reason":"geometry check","pass_when":"stage passes"},{"id":"r01-old","tool":"formframe"}]}
        second={"scope":goal,"at":102,"tasks":[{"id":"r02-camera","tool":"FormFrame"}]}
        merged=c.goal_round_evidence(rows,goal,lease,[second,p])
        self.assertEqual([x["task_id"] for x in merged["plan_tasks"]],["r02-mesh","r02-camera"])
        self.assertEqual(merged["plan_tasks"][1]["state"],"no_linked_call_observed")
        v=c.goal_round_evidence(rows,goal,lease,[p])
        self.assertEqual(v["matched_calls"],3)
        self.assertEqual(v["work_or_check_returned"],1)
        self.assertEqual(v["unknown_calls"],1)
        self.assertEqual(v["unresolved_ids"],["pending"])
        self.assertEqual(v["active_unresolved_count"],1)
        self.assertEqual(v["plan_tasks"][0]["reason"],"geometry check")
        self.assertFalse(v["qa_pass"])
        self.assertFalse(v["dot_identity_verified"])
    def test_round_uncertain_vs_active(self):
        goal={"story":"Film","part":1,"run_id":"a"*32}
        sc={**goal,"task_id":"r01"}
        rows=[{"id":"timeout","at":101,"scope":sc,"source":"dino_job","tool":"shell","status":"timed_out"},
              {"id":"pending","at":102,"scope":sc,"source":"dino_job","tool":"shell","status":"running"}]
        v=c.goal_round_evidence(rows,goal,{"round":1,"claimed_at":100})
        self.assertEqual(v["unresolved_count"],2)
        self.assertEqual(v["active_unresolved_count"],1)
        self.assertEqual(v["uncertain_history_count"],1)
    def test_returned_is_not_pending(self):
        v=c.usage_report([{"id":"a","source":"story_mcp","tool":"central_work_standard","status":"returned","scope":{}}])
        t=v["tools"]["mcp:story:central_work_standard"]
        self.assertEqual(t["returned"],1);self.assertEqual(t["pending"],0);self.assertEqual(t["completed"],0)
