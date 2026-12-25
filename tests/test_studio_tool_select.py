import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from scripts import workspace_tool_catalog as c

class ToolSelectTests(unittest.TestCase):
    def test_name_and_app_intent(self):
        def row(i,title,desc="",mode="template"):
            return dict(id=i,title=title,category="test",purpose=desc,status="source",mode=mode,command="known route" if mode=="template" else "",source="source")
        rows=[row("mcp:story:storyboard_sketch_generate","Storyboard Sketch","Draw local storyboard"),row("mcp:story:central_work_standard","Central worksheet","Storyboard motion camera"),row("source:notes.py","Storyboard Sketch","Unregistered script","reference")]
        choices,refs=c._task_rank(rows,"\u0e27\u0e32\u0e14\u0e2a\u0e15\u0e2d\u0e23\u0e35\u0e48\u0e1a\u0e2d\u0e23\u0e4c\u0e14",5)
        self.assertEqual(choices[0]["id"],rows[0]["id"]);self.assertFalse(choices[0]["runtime_verified"])
        self.assertFalse(choices[0]["can_execute_from_this_result"])
        self.assertEqual(refs[0]["id"],rows[2]["id"])
        self.assertEqual(c._task_rank(rows,"quasar frobnicator",5),([],[]))
    def test_fresh_registration_without_running_source(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);root=base/"Story";cc=base/"CC5 Characters"
            for p in (root,cc):(p/"mcp_server").mkdir(parents=True)
            story=root/"mcp_server/server.py";ccserver=cc/"mcp_server/server.py"
            story.write_text('raise RuntimeError("must not import")\ndef camera_inspect():\n    """Camera inspection."""\n    pass\nTOOLS=[camera_inspect]\n',encoding="utf8")
            ccserver.write_text('raise RuntimeError("must not import")\ndef cloth_warp_solver():\n    """Cloth warp alignment."""\n    pass\nTOOLS=[cloth_warp_solver]\n',encoding="utf8")
            def fixture_index(root,diag,registry,dino):
                return [{"id":"mcp:story:"+r["tool"],"category":"MCP Story","title":r["tool"],"source":str(story),"cwd":str(root),"mode":"reference","command":"","status":r["route"],"purpose":r["description"]} for r in registry]
            with patch.object(c,"index",side_effect=fixture_index):
                a=c.select_tools(root,"warp alignment","cc5")
                self.assertEqual(a["candidates"][0]["id"],"mcp:cc5:cloth_warp_solver")
                self.assertFalse(a["dispatched"])
                self.assertFalse(c.select_tools(root,"warp alignment","iclone")["candidates"])
                self.assertFalse(c.select_tools(root,"ultraviolet lattice","iclone")["candidates"])
                story.write_text(story.read_text(encoding="utf8")+'\ndef ultraviolet_lattice():\n    """Ultraviolet lattice mesh validation."""\n    pass\nTOOLS=[camera_inspect,ultraviolet_lattice]\n',encoding="utf8")
                # Literal registration is single-owner; replace the previous declaration.
                story.write_text(story.read_text(encoding="utf8").replace("TOOLS=[camera_inspect]\n",""),encoding="utf8")
                b=c.select_tools(root,"ultraviolet lattice","iclone")
                self.assertEqual(b["candidates"][0]["id"],"mcp:story:ultraviolet_lattice")
                self.assertTrue(b["candidates"][0]["source_registered"])
                self.assertIsNone(b["candidates"][0]["command_template"])
                self.assertFalse(b["scene_changed"])
    def test_explicit_native_camera_intent(self):
        for text in ("แก้กล้อง 2 ให้ถอยช้า คีย์เฟรมกล้องเดิม ไม่สร้างกล้อง","กล้อง 2 ถอยหน่อย","move camera 2"):
            self.assertTrue(c._native_camera_edit(text,"iclone"),text)
        for text in ("ตรวจกล้อง 2","สร้างโมชั่น","ไม่ต้องแก้กล้อง","ขยับกล้องใน Angelo"):
            self.assertFalse(c._native_camera_edit(text,"iclone"),text)
        self.assertFalse(c._native_camera_edit("แก้กล้อง 2","cc5"))
        self.assertFalse(c._native_camera_edit("แก้กล้อง 2","both"))
        self.assertTrue(c._native_camera_edit("แก้กล้อง 2 ใน iClone","both"))

    def test_bounds(self):
        for args in (("",),("a","other"),("a","both",13),("a","both",True)):
            with self.assertRaises(ValueError):c.select_tools(Path("."),*args)
