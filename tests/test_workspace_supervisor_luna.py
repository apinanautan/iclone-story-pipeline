import json
import tempfile
import unittest
from pathlib import Path
from scripts import workspace_supervisor_luna as luna
from scripts import workspace_supervisor as m

class TestLuna(unittest.TestCase):
    def fact(self):
        return {"report":{"state":"remaining"},"stagnant_rounds":0,"last_followup":"none",
                "allowed_focus":["continue","wait"],"local_observation":{"busy":"not_seen"}}
    def plan(self):
        return {"goal":"Finish the existing repair","observed":"Patch applied; regression pending",
                "preserve":"Keep the verified patch and existing work",
                "steps":["Run the existing targeted test and record its exit status"],
                "verify":"Check actual regression output before reporting completion",
                "stop_when":"All authorized work is verified or an approval is needed"}
    def test_exact_selection_and_no_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"presence.json"
            sentinel=object()
            self.assertIs(luna.select_brain(p,lambda:sentinel),sentinel)
            cfg=p.with_name("supervisor_model.local.json")
            cfg.write_text(json.dumps(luna.SELECTION),encoding="utf8")
            self.assertIsInstance(luna.select_brain(p,lambda:sentinel),luna.LunaRoomBrain)
            cfg.write_text("{}",encoding="utf8")
            self.assertEqual(luna.select_brain(p,lambda:sentinel).choose()["code"],"supervisor_model_selection_invalid")
    def test_angelo_catalog_in_existing_call(self):
        calls=[]
        fact=self.fact()
        fact["report"].update(kind="angelo",detail={"problem":"ข้อมือบิด เท้าไถล"})
        def invoke(prompt,timeout):
            calls.append(prompt)
            return json.dumps({"focus":"continue","reason":"ตรวจข้อมือ","plan":self.plan()})
        luna.LunaRoomBrain(invoke).choose(fact,m.ROOM_PROMPT,budget=1,deadline_seconds=22)
        self.assertEqual(len(calls),1)
        data=json.loads(calls[0].split("DATA:\n")[-1])
        self.assertIn("angelo-anatomy-check",[t["id"] for t in data["studio_tools"]])
        self.assertTrue(all(set(t)=={"id","name","purpose"} for t in data["studio_tools"]))
        self.assertNotIn("studio_tools",fact)
        for problem,tool in [("กำลังคีย์เฟรมตัวละคร","angelo-motion"),("จับแก้วแล้วนิ้วทะลุ","angelo-hand-contact")]:
            hints=luna.studio_hints({"kind":"angelo","detail":{"problem":problem}}, {})
            self.assertIn(tool,[t["id"] for t in hints])
        self.assertEqual(luna.studio_hints({"kind":"angelo","detail":{"goal":"งาน Angelo","problem":"ไม่ทราบ"}},{}),[])
        self.assertEqual(luna.studio_hints({"kind":"general","detail":{"problem":"ข้อมือบิด"}},{}),[])

    def test_angelo_scoped_scan(self):
        from scripts.angelo_render import _identity
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            scene=folder/"private.blend"
            scene.touch()
            saved=dict(source=str(scene),modified=scene.stat().st_mtime_ns)
            (folder/(_identity("A",2)+".json")).write_text(json.dumps(saved))
            job=dict(saved,story="A",part=2,state="done",job_id="a"*32,frames=2,
                     anatomy=dict(status="warn",flagged_ranges=3))
            (folder/"current.json").write_text(json.dumps(job))
            def read(room="r"):
                return m.angelo_observation(folder,dict(url="r",story="A"),room,dict(story="A",part=2,explicit=True))
            obs=read()
            self.assertEqual(obs["angelo_qa"],dict(status="warn",flagged_ranges=3,preview=True))
            self.assertNotIn("private",str(obs))
            self.assertEqual(read("other")["angelo_qa"]["status"],"unverified")
            report=dict(kind="angelo",state="reported_done",blocker="none",evidence="review",detail=dict(proof="reviewed",remaining="none"))
            self.assertEqual(m.room_actions(report,obs,0),("ask_evidence","notify"))
            self.assertEqual(m.room_actions(report,obs,0,last_action="ask_evidence"),("notify",))
            scene.unlink()
            self.assertEqual(read()["angelo_qa"]["status"],"unverified")
            self.assertNotIn("stop",m.room_actions(dict(report,evidence="claim"),read(),0))

    def test_valid_answer_and_limit(self):
        calls=[]
        def invoke(prompt,timeout):
            calls.append((prompt,timeout))
            return json.dumps({"focus":"continue","reason":"Work remains","plan":self.plan()})
        b=luna.LunaRoomBrain(invoke)
        a=b.choose(self.fact(),m.ROOM_PROMPT,budget=6,deadline_seconds=22)
        self.assertTrue(a["ok"]);self.assertEqual(a["model"],luna.MODEL);self.assertEqual(a["plan"]["steps"],self.plan()["steps"])
        self.assertEqual(len(calls),1);self.assertLessEqual(calls[0][1],22)
        self.assertIn("Do not use tools",calls[0][0])
        self.assertFalse(b.choose(self.fact(),m.ROOM_PROMPT,budget=0,deadline_seconds=22)["ok"])
        self.assertEqual(len(calls),1)
    def test_outside_boundary_fails_without_retry(self):
        for answer in ('{"focus":"stop","reason":"x"}','not json','{"focus":"wait","reason":"x","command":"bad"}'):
            calls=[]
            def invoke(*args):calls.append(1);return answer
            a=luna.LunaRoomBrain(invoke).choose(self.fact(),m.ROOM_PROMPT,budget=6,deadline_seconds=22)
            self.assertFalse(a["ok"]);self.assertEqual(len(calls),1)
    def test_timeout_no_fallback(self):
        def invoke(*args):raise luna.LunaError("codex_timeout")
        a=luna.LunaRoomBrain(invoke).choose(self.fact(),m.ROOM_PROMPT,budget=6,deadline_seconds=22)
        self.assertEqual(a["code"],"codex_timeout");self.assertEqual(len(a["attempts"]),1)


    def test_plan_required_and_untrusted_content_rejected(self):
        for plan in (None,{**self.plan(),"steps":["Read private password=secret1234"]},{**self.plan(),"steps":[]}):
            a=luna.LunaRoomBrain(lambda *args:json.dumps({"focus":"continue","reason":"Work remains","plan":plan})).choose(self.fact(),m.ROOM_PROMPT,budget=6,deadline_seconds=45)
            self.assertEqual(a["code"],"codex_invalid_plan")
        fact={**self.fact(),"allowed_focus":["stop","notify"]}
        a=luna.LunaRoomBrain(lambda *args:json.dumps({"focus":"stop","reason":"Goal complete","plan":None})).choose(fact,m.ROOM_PROMPT,budget=6,deadline_seconds=45)
        self.assertTrue(a["ok"]);self.assertIsNone(a["plan"])
