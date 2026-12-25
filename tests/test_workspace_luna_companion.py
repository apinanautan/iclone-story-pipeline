import json
import unittest
from scripts import workspace_luna_companion as c


class LunaCompanionTests(unittest.TestCase):
    def test_separate_click_budget_and_daily_cap(self):
        w=c.WakeCycle()
        w.start(0)
        for manual in (False,True):
            for accepted in (True,True,False):
                w.next_at=1
                self.assertEqual(w.claim(1,manual=manual),accepted)
        self.assertEqual(len(w.calls),4)
        for hour in range(1,4):
            now=1+3600*hour
            for _ in range(2):
                w.next_at=now
                self.assertTrue(w.claim(now))
        w.next_at=18001
        self.assertFalse(w.claim(18001))
        for _ in range(2):
            w.next_at=18001
            self.assertTrue(w.claim(18001,manual=True))
        w.next_at=23001
        self.assertFalse(w.claim(23001,manual=True))
        w.next_at=86401
        self.assertTrue(w.claim(86401))

    def test_luna_performance_memory_and_schedule(self):
        from types import SimpleNamespace
        import time
        owner=SimpleNamespace(data={"at":time.time()},standard_mode=SimpleNamespace(get=lambda:"iClone"))
        prompts=[];events=[]
        def invoke(prompt,timeout):
            prompts.append(json.loads(prompt.split("\nDATA:\n")[1]))
            return json.dumps({"kind":"greeting","message":"สวัสดี","faces":[[0,"happy"],[1600,"blink"]],
                               "next_seconds":2200,"motion":{"clip":"idle","keys":[{"frame":12,"ms":800},{"frame":36,"ms":1600}]}})
        rt=c.Runtime(owner,events.append,on_faces=lambda beats,duration:events.append(beats),
                     on_motion=lambda plan:events.append(plan["clip"]),companion=c.Companion(invoke),clock=lambda:100.)
        try:
            for _ in range(2):
                self.assertTrue(rt.wake())
                rt.future.result(timeout=2);rt.poll()
            self.assertEqual(events[:3],[[(0,"happy"),(1600,"blink")],"idle","สวัสดี"])
            self.assertEqual(prompts[1]["recent_reactions"],["happy","idle"])
            self.assertIn("room_decoration",prompts[1])
            self.assertEqual(rt.cycle.next_at,2300)
            self.assertFalse(rt.invent())
            self.assertEqual(len(prompts),2)
        finally:rt.close()
        for bad in ([[0,"typing"]],[[1,"blink"]],[[0,"rest"],[20,"wink"]],[[False,"focus"]],[[0,"rest"],[180001,"wink"]]):
            self.assertEqual(c.face_beats(bad),[])

    def test_room_calendar_and_pixel_bounds(self):
        from datetime import datetime,timezone
        from scripts.workspace_mascot_rig import room_garland
        from scripts.workspace_agent_presence import FacePlayer,eye_positions
        from PIL import Image
        from pathlib import Path
        for month,day,name in [(1,1,"new_year"),(2,14,"valentine"),(4,13,"songkran"),
                               (8,12,"thai_mothers_day"),(10,31,"halloween"),(12,25,"christmas")]:
            self.assertEqual(c.room_festival(datetime(2026,month,day,tzinfo=timezone.utc)),name)
            for width in (104,180):
                box=room_garland(name,width).getbbox()
                self.assertLessEqual(box[2],width-44)
                self.assertLessEqual(box[3],18)
        self.assertFalse(c.room_festival(datetime(2026,4,9,16,59,tzinfo=timezone.utc)))
        self.assertEqual(c.room_festival(datetime(2026,4,9,17,tzinfo=timezone.utc)),"songkran")
        self.assertIsNone(room_garland("").getbbox())
        for width,name in ((104,"compact"),(180,"steps")):
            with Image.open(Path(c.__file__).with_name("byte_"+name+".png")) as atlas:
                self.assertEqual(set(eye_positions(atlas.convert("RGB"),width)),{32,33,34})
        player=FacePlayer();player.start([(0,"happy"),(1800,"blink")])
        self.assertEqual(player.sample(player.started+.1),"happy")
        self.assertEqual(player.sample(player.started+1.85),"blink")
        self.assertIsNone(player.sample(player.started+2))

    def test_random_schedule_pause_and_limit(self):
        draws=[]
        def randint(a,b):
            draws.append((a,b));return b
        w=c.WakeCycle(randint)
        w.start(10)
        self.assertEqual(w.next_at,2710)
        self.assertFalse(w.claim(2709))
        self.assertTrue(w.claim(2710))
        self.assertFalse(w.claim(9999))
        w.finished(2800)
        self.assertEqual(w.next_at,5500)
        w.pause();self.assertFalse(w.claim(10000))
        w=c.WakeCycle(randint);w.start(0)
        for i in range(c.AUTO_LIMIT):
            now=w.next_at
            self.assertTrue(w.claim(now))
            w.finished(now)
        self.assertTrue(w.enabled)
        self.assertGreaterEqual(w.next_at,w.calls[0]+3600)
        self.assertTrue(w.claim(w.next_at))
        self.assertTrue(all(x==(1800,2700) for x in draws))
        w.finished(w.calls[-1],quiet=True)
        self.assertEqual(draws[-1],(2700,3600))

    def test_auto_runtime_wakes_even_with_busy_or_stale_snapshot(self):
        import time
        from types import SimpleNamespace
        clock=[100.]
        owner=SimpleNamespace(data={"at":time.time(),"activity":[{"status":"running","job_state":"running","at":time.time()}]},
                              standard_mode=SimpleNamespace(get=lambda:"iClone"))
        requests=[];messages=[]
        def invoke(prompt,timeout):
            requests.append(prompt)
            return json.dumps({"kind":"playful","message":"สวัสดี สตูดิโอ"})
        r=c.Runtime(owner,messages.append,companion=c.Companion(invoke),clock=lambda:clock[0],randint=lambda a,b:a)
        try:
            self.assertTrue(r.cycle.enabled);self.assertEqual(r.cycle.next_at,110)
            r.poll();self.assertFalse(requests)
            clock[0]=110;r.poll()
            self.assertIsNotNone(r.future);self.assertFalse(r.wake())
            self.assertEqual(messages,[])
            r.future.result(timeout=2);r.poll()
            self.assertEqual(len(requests),1)
            self.assertEqual(messages,["สวัสดี สตูดิโอ"])
            self.assertIn('"active_signals": 1',requests[0])
            self.assertEqual(r.cycle.next_at,1910)
            owner.data={}
            self.assertTrue(r.wake());self.assertFalse(r.wake())
            r.future.result(timeout=2);r.poll()
            self.assertIn('"trigger": "wake"',requests[-1])
            self.assertIn('"fresh": false',requests[-1])
            self.assertEqual(messages[-1],"สวัสดี สตูดิโอ")
            self.assertEqual(r.cycle.count,2)
        finally:r.close()
        self.assertFalse(r.cycle.enabled);r.poll();self.assertFalse(r.wake());self.assertEqual(len(requests),2)

    def test_click_quiet_has_no_placeholder(self):
        from types import SimpleNamespace
        owner=SimpleNamespace(data={},standard_mode=SimpleNamespace(get=lambda:"iClone"))
        out=[]
        r=c.Runtime(owner,out.append,companion=c.Companion(lambda *a:'{"kind":"quiet","message":""}'),clock=lambda:100.,randint=lambda a,b:a)
        try:
            self.assertTrue(r.wake());r.future.result(timeout=2);r.poll()
            self.assertEqual(out,[])
            self.assertEqual(r.last_result,"quiet")
        finally:r.close()

    def test_smoke_runtime_off_and_no_buttons(self):
        from types import SimpleNamespace
        owner=SimpleNamespace(data={},standard_mode=SimpleNamespace(get=lambda:"iClone"))
        r=c.Runtime(owner,lambda text:None,enabled=False)
        try:
            self.assertFalse(r.cycle.enabled);r.poll();self.assertIsNone(r.future)
        finally:r.close()
        self.assertFalse(hasattr(c,"Panel"))

    def test_snapshot_only_aggregate(self):
        data={"at":100,"target":["private story",5],"worksheet":{"steps":[{"status":"pass_recorded"},{"status":"pending"}]},
              "activity":[{"at":99,"status":"running","job_state":"running","job_id":"private-id","output":"private log"},
                          {"at":95,"status":"failed","finished_at":99,"path":"private path"}],
              "supervisor_presence":[{"chat":"private chat"}],"producer_goal":{"story":"private goal"}}
        ctx=c.context_from_snapshot(data,now=101)
        self.assertTrue(ctx["fresh"])
        self.assertEqual(ctx["active_signals"],1)
        self.assertEqual(ctx["running_job_signals"],1)
        self.assertEqual(ctx["recent_failure_signals"],1)
        self.assertEqual(ctx["recorded_worksheet_passes"],1)
        self.assertNotIn("private",json.dumps(ctx))
        self.assertIsNone(c.context_from_snapshot(data,now=200)["active_signals"])

    def test_model_prompt_and_duplicate_quiet(self):
        calls=[]
        def invoke(prompt,timeout):
            calls.append((prompt,timeout))
            return json.dumps({"kind":"idea","message":"ลองจัดลำดับงานที่ค้างไว้ก่อน"})
        brain=c.Companion(invoke)
        ctx=c.context_from_snapshot({"at":100},now=101)
        a=brain.respond(ctx,[],trigger="auto")
        self.assertEqual(a["model"],"gpt-6-luna")
        self.assertEqual(a["effort"],"low")
        self.assertEqual(a["kind"],"idea")
        self.assertIn("Do not run tools",calls[0][0])
        self.assertEqual(calls[0][1],35)
        a=brain.respond(ctx,[{"role":"assistant","text":a["message"]}],trigger="auto")
        self.assertEqual(a["kind"],"quiet")
        self.assertEqual(a["message"],"")
        brain.respond(ctx,[],trigger="user",user_text="สวัสดี Luna")
        self.assertIn("สวัสดี Luna",calls[-1][0])
        with self.assertRaises(ValueError):
            brain.respond({**ctx,"raw_log":"private"},[],trigger="auto")
        with self.assertRaises(ValueError):
            brain.respond(ctx,[],trigger="user",user_text="password=secret123")

    def test_invalid_response_and_no_retry(self):
        count=[]
        def invoke(*args):
            count.append(1)
            return '{"kind":"reply","message":"password=secret123"}'
        with self.assertRaises(c.LunaError):
            c.Companion(invoke).respond(c.context_from_snapshot({}),[],trigger="wake")
        self.assertEqual(len(count),1)

    def test_low_companion_high_supervisor_and_optional_notice(self):
        from unittest.mock import patch
        import inspect
        from scripts import workspace_supervisor_luna as supervisor
        self.assertEqual(supervisor.EFFORT,"high")
        self.assertEqual(supervisor.SELECTION["effort"],"high")
        self.assertEqual(inspect.signature(supervisor._invoke).parameters["effort"].default,"high")
        self.assertEqual(c.EFFORT,"low")
        ctx=c.context_from_snapshot({"at":100,"activity":[]},now=101)
        with patch.object(c,"_invoke",return_value=json.dumps({"kind":"playful","message":"วันนี้ขอเติมสีสันให้สตูดิโอนิดหนึ่งนะ"})) as invoke:
            reply=c.Companion().respond(ctx,[],trigger="auto")
            self.assertEqual(reply["kind"],"playful")
            self.assertEqual(reply["effort"],"low")
            self.assertEqual(invoke.call_args.kwargs,{"effort":"low"})
            self.assertIn("NOT a supervisor",invoke.call_args.args[0])
        brain=c.Companion(lambda *args:json.dumps({"kind":"notice","message":"พบสัญญาณงานผิดพลาดล่าสุด"}))
        self.assertEqual(brain.respond(ctx,[],trigger="auto")["kind"],"quiet")
        ctx["recent_failure_signals"]=1
        self.assertEqual(brain.respond(ctx,[],trigger="auto")["kind"],"notice")

    def test_short_single_line_caption(self):
        ctx=c.context_from_snapshot({"at":100,"activity":[]},now=101)
        long_text="ข้อความยาวมาก " * 8
        brain=c.Companion(lambda *args:json.dumps({"kind":"playful","message":long_text.strip()}))
        self.assertEqual(brain.respond(ctx,[],trigger="auto")["kind"],"quiet")
        text="วันนี้สดใสจัง"
        brain=c.Companion(lambda *args:json.dumps({"kind":"greeting","message":text}))
        a=brain.respond(ctx,[],trigger="auto")
        self.assertEqual(a["message"],text)
        self.assertLessEqual(len(a["message"]),40)

    def test_gender_neutral_captions(self):
        ctx=c.context_from_snapshot({"at":100,"activity":[]},now=101)
        for text in ("สวัสดีครับ","สวัสดีค่ะ","พักก่อนนะคะ","พร้อมไหมคะ?","ดีจังค้าบ","ดิฉันพร้อมแล้ว"):
            brain=c.Companion(lambda *args:json.dumps({"kind":"greeting","message":text}))
            self.assertEqual(brain.respond(ctx,[],trigger="auto")["kind"],"quiet",text)
        for text in ("สวัสดี","วันนี้สดใสจัง","พักสายตาหน่อยนะ","คะแนนดีขึ้น"):
            brain=c.Companion(lambda *args:json.dumps({"kind":"greeting","message":text}))
            self.assertEqual(brain.respond(ctx,[],trigger="auto")["message"],text)

    def test_model_authored_two_key_motion_and_callback(self):
        from types import SimpleNamespace
        plan={"clip":"ball","keys":[{"frame":236,"ms":1900},{"frame":280,"ms":4200}]}
        requests=[];moves=[];messages=[]
        def invoke(prompt,timeout):
            requests.append(prompt)
            return json.dumps({"kind":"playful","message":"เล่นลูกบอลกัน","motion":plan})
        owner=SimpleNamespace(data={},standard_mode=SimpleNamespace(get=lambda:"iClone"))
        runtime=c.Runtime(owner,messages.append,on_motion=moves.append,
                          companion=c.Companion(invoke),clock=lambda:100.,randint=lambda a,b:a)
        try:
            self.assertTrue(runtime.wake())
            runtime.future.result(timeout=2);runtime.poll()
            self.assertEqual(moves,[plan])
            self.assertEqual(runtime.last_motion,plan)
            self.assertEqual(messages,[])
            self.assertEqual(len(requests),1)
            self.assertIn("exactly two keys",requests[0])
        finally:runtime.close()
        ctx=c.context_from_snapshot({})
        brain=c.Companion(lambda *a:json.dumps({"kind":"greeting","message":"สวัสดี","motion":{"clip":"work","keys":[]}}))
        reply=brain.respond(ctx,[],trigger="wake")
        self.assertEqual(reply["message"],"สวัสดี")
        self.assertIsNone(reply["motion"])

    def test_double_click_uses_diverse_silent_programs_not_atlas(self):
        from types import SimpleNamespace
        plans={
          "ball":[{"ms":600,"right_leg":-30,"ball_x":35,"ball_y":62},{"ms":1400,"ball_x":46,"ball_y":42}],
          "drink":[{"ms":600,"right_arm":110},{"ms":1400,"right_arm":15}],
          "read":[{"ms":600,"left_arm":-40,"right_arm":40},{"ms":1400,"head":12}],
          "stretch":[{"ms":600,"left_arm":90,"right_arm":-90},{"ms":1400,"head":8}],
          "bow":[{"ms":600,"tilt":14},{"ms":1400,"head":-18}],
          "wave":[{"ms":600,"right_arm":-100},{"ms":1400,"right_arm":90}]}
        calls=[];moves=[];messages=[]
        def invoke(prompt,timeout):
            calls.append(prompt)
            data=json.loads(prompt.split("\nDATA:\n",1)[1])
            activity=data["selected_activity"]
            return json.dumps({"kind":"playful","message":"ไม่ควรแสดง","motion":{"type":"rig","keys":plans[activity]}})
        owner=SimpleNamespace(data={},standard_mode=SimpleNamespace(get=lambda:"iClone"))
        rt=c.Runtime(owner,messages.append,on_motion=moves.append,companion=c.Companion(invoke),
                     clock=lambda:100.+len(calls)*1801,randint=lambda a,b:a)
        try:
            for _ in c.ACTIVITIES:
                self.assertTrue(rt.invent());self.assertFalse(rt.wake())
                self.assertEqual(messages,[])
                rt.future.result(timeout=2);rt.poll()
            self.assertEqual([p["activity"] for p in moves],list(c.ACTIVITIES))
            self.assertEqual(len(calls),len(c.ACTIVITIES))
            self.assertEqual(messages,[])
            self.assertIn("DOUBLE-CLICKED",calls[0])
            self.assertIn("Do not pick an existing animation",calls[0])
            self.assertIn('"recent_motion_programs": [{"type": "rig"',calls[-1])
            self.assertEqual(rt.last_result,"motion")
        finally:rt.close()
        old={"clip":"idle","keys":[{"frame":12,"ms":500},{"frame":40,"ms":1000}]}
        brain=c.Companion(lambda *args:json.dumps({"kind":"playful","message":"","motion":old}))
        self.assertIsNone(brain.respond(c.context_from_snapshot({}),[],trigger="invent")["motion"])
        raw={"type":"rig","keys":plans["wave"]}
        brain=c.Companion(lambda *args:json.dumps({"kind":"playful","message":"","motion":raw}))
        first=brain.respond(c.context_from_snapshot({}),[],trigger="invent",activity="wave")["motion"]
        self.assertIsNotNone(first)
        self.assertIsNone(brain.respond(c.context_from_snapshot({}),[],trigger="invent",activity="wave",recent_programs=[first])["motion"])
