import tempfile,unittest,json
from pathlib import Path
from scripts import workspace_supervisor as m
ROOM="https://chatgpt.com/g/g-demo/c/test-room"
SESSION="aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
BASIS="v2:"+"1"*64+":"+"2"*64
KEY="3"*64
def request(**kw):
    q={"schema":1,"event":"decide","room":ROOM,"session":SESSION,"phase":"watching","active":True,
       "basis":BASIS,"objective":KEY,"report":{"kind":"general","state":"remaining","phase":"build","blocker":"none","evidence":"receipt","planned":8,"done":5},
       "stagnant":0,"last_action":"none","budget":20}
    q.update(kw);return q
class FakeBrain:
    def __init__(self):self.calls=[];self.answer={"ok":True,"focus":"continue","attempts":[]}
    def choose(self,fact,system,**kw):self.calls.append(fact);return dict(self.answer)
class Tests(unittest.TestCase):
    def service(self,d,b,local=None):
        return m.RoomService(Path(d),Path(d)/"presence.json",b,lambda *a:local or {"busy":"not_seen","canonical":"unverified"})
    def test_cache_privacy_isolated_rooms(self):
        with tempfile.TemporaryDirectory() as d:
            b=FakeBrain();s=self.service(d,b)
            a=s.handle(request());self.assertEqual(a["focus"],"continue");self.assertFalse(a["delivery_verified"])
            self.assertTrue(s.handle(request())["cached"]);self.assertEqual(len(b.calls),1)
            for secret in (ROOM,SESSION,KEY):self.assertNotIn(secret,json.dumps(b.calls[0]));self.assertNotIn(secret,(Path(d)/"presence.json").read_text())
            s.handle(request(room="https://chatgpt.com/c/another"));self.assertEqual(len(b.calls),2)
    def test_busy_approval_stagnation(self):
        with tempfile.TemporaryDirectory() as d:
            b=FakeBrain();s=self.service(d,b,{"busy":"local_running","canonical":"unverified"})
            self.assertEqual(s.handle(request())["focus"],"wait")
            self.assertEqual(self.service(d,b).handle(request(stagnant=8,report={**request()["report"],"state":"waiting"}))["focus"],"wait")
            r=request()["report"];r.update(blocker="approval")
            self.assertEqual(self.service(d,b).handle(request(report=r))["focus"],"notify");self.assertFalse(b.calls)
    def test_scope_and_done_cannot_be_claimed(self):
        r=request()["report"];r.update(kind="iclone")
        self.assertNotIn("continue",m.room_actions(r,{"busy":"not_seen","canonical":"unverified"},0))
        r.update(state="reported_done",done=8)
        with tempfile.TemporaryDirectory() as d:
            a=self.service(d,FakeBrain()).handle(request(report=r))
            self.assertEqual(a["focus"],"stop");self.assertFalse(a["completion_verified"])
    def test_invalid_inputs_and_observe_no_model(self):
        with tempfile.TemporaryDirectory() as d:
            b=FakeBrain();s=self.service(d,b)
            for q in (request(raw_chat="private"),request(room="https://other.invalid/c/x"),request(report={**request()["report"],"done":9})):
                with self.assertRaises(ValueError):s.handle(q)
            s.handle(request(event="observe",phase="gpt_busy"));self.assertFalse(b.calls)
            self.assertEqual(m.room_presence(Path(d)/"presence.json")[0]["phase"],"gpt_busy")
            self.assertEqual(m.room_presence(Path(d)/"presence.json",now=10**10),[])
    def test_shared_limit_stops_other_rooms(self):
        with tempfile.TemporaryDirectory() as d:
            b=FakeBrain();b.answer={"ok":False,"code":"shared_or_unknown_rate_limit","attempts":[{}]}
            s=self.service(d,b)
            self.assertFalse(s.handle(request())["ok"])
            self.assertEqual(s.handle(request(room="https://chatgpt.com/c/another"))["code"],"shared_limit_suspended");self.assertEqual(len(b.calls),1)


    def test_detailed_report_no_repeat_and_no_gate_bypass(self):
        r={**request()["report"],"kind":"code","detail":{k:"Known pending work" for k in m.DETAIL_FIELDS}}
        idle={"busy":"not_seen","canonical":"unverified"}
        self.assertEqual(m.room_actions(r,idle,1,True,last_action="ask_evidence"),("continue","notify"))
        self.assertEqual(m.room_actions(r,idle,1,True,True,"ask_status"),("notify",))
        self.assertEqual(m.room_actions({**r,"kind":"iclone"},idle,1,True,last_action="ask_evidence"),("notify",))
        self.assertEqual(m.room_actions({**r,"blocker":"approval"},idle,1,True,last_action="ask_evidence"),("notify",))
        self.assertEqual(m.room_actions(r,{"busy":"local_running"},1,True,last_action="ask_evidence"),("wait",))
    def test_cache_respects_changed_owner_and_records_verified_model(self):
        with tempfile.TemporaryDirectory() as d:
            local={"busy":"not_seen","canonical":"unverified"}
            b=FakeBrain();b.answer.update(provider="codex",model="gpt-6-luna",provider_model_reported=True)
            svc=self.service(d,b,local)
            self.assertEqual(svc.handle(request())["focus"],"continue")
            receipt=json.loads((Path(d)/"supervisor_last_model_receipt.json").read_text())
            self.assertEqual(receipt["model"],"gpt-6-luna")
            self.assertNotIn(ROOM,json.dumps(receipt))
            local["busy"]="local_running"
            self.assertEqual(svc.handle(request())["focus"],"wait")
            self.assertEqual(len(b.calls),1)


    def test_milestone_report_is_not_full_completion(self):
        r={**request()["report"],"kind":"code","state":"reported_done","planned":8,"done":5,
           "detail":{**{k:"Known" for k in m.DETAIL_FIELDS},"remaining":"Three planned steps remain"}}
        checked=m.clean_report(r)
        self.assertEqual(checked["state"],"remaining")
        idle={"busy":"not_seen","canonical":"unverified"}
        self.assertIn("continue",m.room_actions(checked,idle,0,True))
        self.assertNotIn("stop",m.room_actions(checked,idle,0,True))
        self.assertEqual(m.room_actions(checked,{"busy":"local_running"},0,True),("wait",))
        r["done"]=8
        self.assertEqual(m.room_actions(m.clean_report(r),idle,0,True),("notify",))
        r["detail"]["remaining"]="none"
        self.assertEqual(m.room_actions(m.clean_report(r),idle,0,True),("stop","notify"))
        r["kind"]="iclone"
        self.assertEqual(m.room_actions(m.clean_report(r),{"busy":"not_seen","canonical":"work_required"},0,True),("notify",))
