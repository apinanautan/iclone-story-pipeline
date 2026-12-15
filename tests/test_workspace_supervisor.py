import json,unittest,threading
from scripts import workspace_supervisor as m
H="nvidia/nemotron-3-ultra-550b-a55b:free";L="nvidia/nemotron-3.5-super-vl:free"
def model(i,p="0",extra=None):
    return {"id":i,"pricing":{"prompt":p,"completion":"0",**(extra or {})},"architecture":{"input_modalities":["text"],"output_modalities":["text"]}}
def packet():
    return {"status":"work_required","step":7,"exact_shots":["s1","s2"],"recorded_pass_steps":[1,2],"story":"PRIVATE_STORY","current_blockers":["PRIVATE_PATH"],"board_ready":True}
def snap(t=1000):
    return {"target":("Film",3),"at":t,"producer_goal":{"status":"no_goal"},"worksheet":{"story":"Film","part":3,"steps":[{"step":i,"status":"pending"} for i in range(1,10)]},"activity":[],"errors":[]}
class SupervisorTests(unittest.TestCase):
    def test_order_and_price(self):
        self.assertEqual(m.free_models([model(L),model(H),model("meta/muse-ember-1.1:free",extra={"request":"0.1"}),model("google/gemma-4-31b-it:free",p="1"),model("other/unknown:free")]),[H,L])
    def test_fallback_and_privacy(self):
        calls=[]
        def req(url,key=None,payload=None,**kw):
            if url==m.MODELS:return {"data":[model(L),model(H)]}
            calls.append(payload)
            if payload["model"]==H:raise m.RemoteError("provider_rate_limit",True)
            return {"model":L,"usage":{"cost":0},"choices":[{"message":{"content":json.dumps({"focus":"camera","reason":"review framing"})}}]}
        b=m.Brain(req,clock=lambda:100)
        a=b.analyze(packet(),key="dummy_test_key_123456789");self.assertTrue(a["ok"]);self.assertEqual(a["model"],L)
        self.assertEqual([p["model"] for p in calls],[H,L])
        for p in calls:
            self.assertEqual(p["provider"]["max_price"],{"prompt":0,"completion":0});self.assertNotIn("PRIVATE_",json.dumps(p))
        calls.clear();b.analyze(packet(),key="dummy_test_key_123456789");self.assertEqual([p["model"] for p in calls],[L])
    def test_account_limit_and_uncertain_stop(self):
        for code in ("shared_or_unknown_rate_limit","unexpected_endpoint","credit_or_key_limit","forbidden"):
            calls=[]
            def req(url,key=None,payload=None,**kw):
                if url==m.MODELS:return {"data":[model(H),model(L)]}
                calls.append(payload["model"]);raise m.RemoteError(code)
            self.assertEqual(m.Brain(req).analyze(packet(),key="dummy_test_key_123456789")["code"],code)
            self.assertEqual(calls,[H])
    def test_unexpected_cost_and_identity(self):
        for ident,cost,code in ((H,.01,"cost_guard_violation"),(L,0,"model_identity_unverified")):
            def req(url,key=None,payload=None,**kw):
                return {"data":[model(H)]} if url==m.MODELS else {"model":ident,"usage":{"cost":cost}}
            self.assertEqual(m.Brain(req).analyze(packet(),key="dummy_test_key_123456789")["code"],code)
    def test_idle_dedup_progress(self):
        w=m.Watch();w.start(("Film",3),1000)
        self.assertFalse(w.observe(snap(),1000)[1]);self.assertTrue(w.observe(snap(1120),1120)[1]);w.sent=w.fp
        self.assertFalse(w.observe(snap(1300),1300)[1])
        d=snap(1301);d["worksheet"]["steps"][0]["status"]="pass_recorded"
        self.assertFalse(w.observe(d,1301)[1]);d["at"]=1421;self.assertTrue(w.observe(d,1421)[1])
        w.suspended="limit";self.assertFalse(w.observe(d,1421,True)[1])
    def test_busy_scope_cancel(self):
        for change,expected in (({"target":("Other",3)},"scope_changed"),({"producer_goal":{"status":"ready"}},"existing_goal_owner_or_gate"),({"activity":[{"job_state":"running"}]},"local_work_running"),({"at":950},"snapshot_unverified"),({"errors":["read failure"]},"snapshot_has_errors")):
            d=snap();d.update(change);self.assertEqual(m.inspect_snapshot(d,("Film",3),1000),(expected,None))
        cancel=threading.Event();cancel.set()
        def never(*a,**k):raise AssertionError("Cancelled")
        self.assertEqual(m.Brain(never).analyze(packet(),cancel=cancel)["code"],"cancelled")
    def test_limit_source(self):
        self.assertTrue(m.remote_error(429,{"error":{"metadata":{"limit_source":"upstream_provider_shared_pool"}}}).fallback)
        self.assertFalse(m.remote_error(429,{"error":{"metadata":{"limit_source":"openrouter_free_tier_per_minute"}}}).fallback)
        self.assertFalse(m.remote_error(429,{}).fallback)
