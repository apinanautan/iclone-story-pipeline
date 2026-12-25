import json,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
from mcp_server.openplugin import live_standard as m
from mcp_server import central_work_standard as c

class ProjectCopyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        for x in ("save/demo","drive/demo","stories","parts"):(self.root/x).mkdir(parents=True)
        self.source=self.root/"save/demo/test.iProject";self.source.write_bytes(b"original")
        self.original=self.root/"save/demo/old.iProject";self.original.write_bytes(b"protected")
        self.spec={"story":"demo","part":5,"project":"{SAVE}/demo/old.iProject","work_segments":[],"shots":[]}
        (self.root/"paths.local.json").write_text(json.dumps({"SAVE":str(self.root/"save"),"DRIVE":str(self.root/"drive")}),encoding="utf8")
        (self.root/"stories/demo.json").write_text(json.dumps({"name":"demo","parts":[{"n":5}]}),encoding="utf8")
        (self.root/"parts/demo_5.json").write_text(json.dumps(self.spec),encoding="utf8")
        self.req={"source":str(self.source),"title":"iClone 8 - test.iProject *","name":"Part5 Combined.iProject","dry_run":True}
        self.target=self.source.parent/self.req["name"]
    def test_dry_run_is_disk_only_and_no_canonical_record(self):
        with patch.object(c,"_load_helper",return_value=m) as helper,patch.object(m,"request_live") as native:
            r=c.central_standard(self.root,"demo",5,action="save_as",project_copy=self.req)
        native.assert_not_called()
        self.assertEqual(r["live"]["status"],"copy_preflight")
        self.assertFalse(r["live"]["verified"]);self.assertFalse(r["render_authorized"]);self.assertFalse(self.target.exists())
    def test_protected_paths(self):
        for name in ("old.iProject","../other.iProject","\u0e17\u0e48\u0e2d\u0e19"+"5.3.iProject","NUL.iProject","new.fbx"):
            with self.assertRaises((ValueError,FileExistsError)):
                m.project_copy_plan(self.root,self.spec,{**self.req,"name":name})
        with self.assertRaises(ValueError):
            m.project_copy_plan(self.root,self.spec,{**self.req,"title":"iClone 8 - wrong.iProject"})
        self.target.write_bytes(b"someone elses file")
        with self.assertRaises(FileExistsError):m.project_copy_plan(self.root,self.spec,self.req)
        self.assertEqual(self.target.read_bytes(),b"someone elses file")
    def fake_native(self,ok=True):
        state={"path":str(self.source),"title":self.req["title"]}
        def save(path):
            if ok:
                Path(path).write_bytes(b"new saved copy")
                state.update(path=path,title="iClone 8 - "+Path(path).name)
                return 0
            return 1
        return NS(RGlobal=NS(IsPlaying=lambda:False),RApplication=NS(GetCurrentProjectPath=lambda:state["path"]),
            RFileIO=NS(SaveProject=Mock(side_effect=save)),RStatus=NS(Success=0)),NS(windowTitle=lambda:state["title"]),state
    def test_native_save_new_file_only(self):
        plan=m.project_copy_plan(self.root,self.spec,{**self.req,"dry_run":False})
        r,w,_=self.fake_native()
        result=m.save_as_native(self.root,{**self.spec,"_prepare_expires":time.time()+30,"_project_copy_plan":plan},r,w)
        r.RFileIO.SaveProject.assert_called_once_with(str(self.target))
        self.assertTrue(result["verified"]);self.assertEqual(result["status"],"saved_copy")
        self.assertEqual(self.source.read_bytes(),b"original");self.assertEqual(self.original.read_bytes(),b"protected")
        self.assertEqual(self.target.read_bytes(),b"new saved copy")
        self.assertFalse(result["qa_pass"]);self.assertFalse(result["canonical_record_changed"])
    def test_native_refuses_changed_identity_and_never_retries(self):
        plan=m.project_copy_plan(self.root,self.spec,{**self.req,"dry_run":False})
        spec={**self.spec,"_prepare_expires":time.time()+30,"_project_copy_plan":plan}
        r,w,state=self.fake_native()
        state["title"]="iClone 8 - other.iProject"
        with self.assertRaises(RuntimeError):m.save_as_native(self.root,spec,r,w)
        r.RFileIO.SaveProject.assert_not_called()
        r,w,_=self.fake_native(False)
        result=m.save_as_native(self.root,spec,r,w)
        r.RFileIO.SaveProject.assert_called_once()
        self.assertFalse(result["verified"]);self.assertEqual(result["status"],"save_issued_unverified")
        self.assertFalse(self.target.exists())
    def test_unexpected_source_change_blocks_before_save(self):
        plan=m.project_copy_plan(self.root,self.spec,{**self.req,"dry_run":False})
        self.source.write_bytes(b"changed-source-content")
        r,w,_=self.fake_native()
        with self.assertRaises(RuntimeError):
            m.save_as_native(self.root,{**self.spec,"_prepare_expires":time.time()+30,"_project_copy_plan":plan},r,w)
        r.RFileIO.SaveProject.assert_not_called()

    def test_existing_lease_and_native_dispatch_are_preserved(self):
        req={**self.req,"dry_run":False}
        owner=NS(Goal=lambda _:NS(status=lambda:{"status":"in_flight","lease":"occupied"}))
        with patch.object(c,"_load_helper",side_effect=lambda root,name:owner if name=="producer_runtime" else m),patch.object(m,"request_live") as native:
            with self.assertRaises(RuntimeError):
                c.central_standard(self.root,"demo",5,action="save_as",project_copy=req)
            native.assert_not_called()
        owner=NS(Goal=lambda _:NS(status=lambda:{"status":"no_goal"}))
        refs=self.root/"plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references"
        refs.mkdir(parents=True)
        (refs/"workflow-checklists.md").write_text("fixture",encoding="utf8")
        with patch.object(c,"_load_helper",side_effect=lambda root,name:owner if name=="producer_runtime" else m),patch.object(m,"policy_from",return_value={}),patch.object(m,"request_live",return_value=({"status":"saved_copy","verified":True},"receipt")) as native:
            r=c.central_standard(self.root,"demo",5,action="save_as",project_copy=req)
            self.assertEqual(native.call_args.kwargs["mode"],"save_as")
            self.assertFalse(native.call_args.args[1]["_project_copy_plan"]["dry_run"])
            self.assertEqual(r["live"]["status"],"saved_copy")
            self.assertFalse(r["render_authorized"]);self.assertFalse(r["canonical_record_changed"])

    def test_actual_string_part_registry_and_duplicate_rejection(self):
        path=self.root/"stories/demo.json"
        registry=json.loads(path.read_text(encoding="utf8"))
        registry["parts"]=[{"n":"5"}]
        path.write_text(json.dumps(registry),encoding="utf8")
        self.assertEqual(m.project_copy_plan(self.root,self.spec,self.req)["part"],5)
        registry["parts"].append({"n":5})
        path.write_text(json.dumps(registry),encoding="utf8")
        with self.assertRaises(ValueError):m.project_copy_plan(self.root,self.spec,self.req)
