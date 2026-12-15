import json,tempfile,unittest,subprocess
from pathlib import Path
from scripts import workspace_supervisor as m
from scripts import workspace_opencode as oc

H="nvidia/nemotron-3-ultra-550b-a55b:free"
R="nvidia/nemotron-3.5-super-vl:free"
G="google/gemma-4-31b-it:free"
D="opencode/deepseek-v4.1-flash-free"
S="opencode/nemotron-3.5-super-vl-free"
E="opencode/muse-ember-1.1-free"
KEY="dummy_test_key_123456789"
FACT={"gate":7,"allowed_focus":["camera","wait"]}
def row(ident):
    return {"id":ident,"pricing":{"prompt":"0","completion":"0"},"architecture":{"input_modalities":["text"],"output_modalities":["text"]}}
def public_row(name,price=0,kind="chat"):
    return {"id":name,"type":kind,"modalities":{"input":["text"],"output":["text"]},"cost":{"text":{"input":{"price":price,"cache":{"read":0}},"output":{"price":0}}}}
def answer(model):
    return {"model":model,"usage":{"cost":0},"choices":[{"message":{"content":json.dumps({"focus":"camera","reason":"review"})}}]}
class FakeCLI:
    def __init__(self,models,log,fail=None):
        self.models=models;self.log=log;self.fail=fail or {};self.wait=0
    def catalog(self,timeout=8):
        if self.wait:raise oc.CLIError("opencode_free_limit","provider",self.wait)
        return self.models[:]
    def remaining(self):return self.wait
    def complete(self,model,s,instruction,timeout):
        self.log.append(model)
        if model in self.fail:
            e=self.fail[model]
            if e.scope=="provider":self.wait=e.retry or 3600
            raise e
        return answer(model)

class UnifiedTests(unittest.TestCase):
    def router(self,models,log,errors=None):
        errors=errors or {}
        def call(url,key=None,payload=None,**kwargs):
            if url==m.MODELS:return {"data":[row(x) for x in models]}
            self.assertEqual(payload["provider"]["max_price"],{"prompt":0,"completion":0})
            ident=payload["model"];log.append(ident)
            if ident in errors:raise errors[ident]
            return answer(ident)
        return call
    def test_one_quality_order_not_provider_first(self):
        self.assertEqual(oc.order_models([G,R,H],[E,S,D]),[H,D,R,S,E,G])
        calls=[];b=m.Brain(self.router([H,R,G],calls,{H:m.RemoteError("provider_rate_limit",True)}),opencode=FakeCLI([D,S,E],calls))
        a=b.choose(FACT,"fixture",key=KEY)
        self.assertTrue(a["ok"]);self.assertEqual(a["model"],D);self.assertEqual(calls,[H,D])
    def test_provider_wide_limit_does_not_try_other_models_same_provider(self):
        calls=[];clock=[100]
        cli=FakeCLI([D,S,E],calls)
        err={H:m.RemoteError("shared_or_unknown_rate_limit",False,120)}
        b=m.Brain(self.router([H,R,G],calls,err),clock=lambda:clock[0],opencode=cli)
        self.assertEqual(b.choose(FACT,"fixture",key=KEY)["model"],D)
        self.assertEqual(calls,[H,D]);calls.clear()
        self.assertEqual(b.choose(FACT,"fixture",key=KEY)["model"],D)
        self.assertEqual(calls,[D]);clock[0]=221;err.clear();calls.clear()
        self.assertEqual(b.choose(FACT,"fixture",key=KEY)["model"],H);self.assertEqual(calls,[H])
    def test_opencode_quota_skips_every_opencode_model(self):
        calls=[];cli=FakeCLI([D,S,E],calls,{D:oc.CLIError("opencode_free_limit","provider",46176)})
        b=m.Brain(self.router([R,G],calls),opencode=cli)
        a=b.choose(FACT,"fixture",key=KEY)
        self.assertEqual(a["model"],R);self.assertEqual(calls,[D,R])
        calls.clear();self.assertEqual(b.choose(FACT,"fixture",key=KEY)["model"],R)
        self.assertEqual(calls,[R])
    def test_descend_across_batch_without_repeating_failed_model(self):
        calls=[];cli=FakeCLI([D,S],calls,{D:oc.CLIError("opencode_model_unavailable","model",300)})
        b=m.Brain(self.router([H,R,G],calls,{H:m.RemoteError("provider_rate_limit",True)}),opencode=cli)
        a=b.choose(FACT,"fixture",key=KEY,budget=2)
        self.assertEqual(a["code"],"free_fallback_pending");self.assertEqual(calls,[H,D])
        a=b.choose(FACT,"fixture",key=KEY,budget=2);self.assertEqual(a["model"],R);self.assertEqual(calls,[H,D,R])
    def test_both_limited_return_wait_and_never_paid(self):
        calls=[];cli=FakeCLI([D,S],calls);cli.wait=46176
        b=m.Brain(self.router([H,R,G],calls,{H:m.RemoteError("shared_or_unknown_rate_limit",False,3600)}),opencode=cli)
        a=b.choose(FACT,"fixture",key=KEY);self.assertEqual(a["code"],"free_models_cooling")
        self.assertEqual(calls,[H]);self.assertGreater(a["retry_after_seconds"],0)
        calls.clear();a=b.choose(FACT,"fixture",key=KEY);self.assertEqual(a["code"],"free_models_cooling");self.assertEqual(calls,[])
    def test_uncertain_or_cost_stop_no_other_provider(self):
        for err in (oc.CLIError("opencode_unverified_failure"),oc.CLIError("cost_guard_violation","fatal")):
            calls=[];cli=FakeCLI([D,S],calls,{D:err})
            b=m.Brain(self.router([R],calls),opencode=cli)
            self.assertEqual(b.choose(FACT,"fixture",key=KEY)["code"],err.code)
            self.assertEqual(calls,[D])
    def test_price_and_type_and_allowlist(self):
        rows=[public_row("deepseek-v4.1-flash-free"),public_row("nemotron-3.5-super-vl-free",1),public_row("jev-1.13-free",kind="decision"),public_row("unknown-free"),public_row("big-pickle")]
        self.assertEqual(oc.free_cli_models(rows),{D,"opencode/big-pickle"})
    def test_parse_actual_error_shape_and_success_fixture(self):
        e={"type":"error","error":{"type":"provider.free-limit","status":429,"retryAfterMs":46176000}}
        with self.assertRaises(oc.CLIError) as ctx:oc.parse_run(json.dumps(e),1,D)
        self.assertEqual((ctx.exception.scope,ctx.exception.retry),("provider",46176))
        def out(cost=0):
            return "\n".join(json.dumps(x) for x in [{"type":"step_start","part":{"type":"step-start"}},{"type":"text","part":{"type":"text","text":json.dumps({"focus":"wait","reason":"fixture"})}},{"type":"step_finish","part":{"type":"step-finish","cost":cost}}])
        self.assertEqual(oc.parse_run(out(),0,D)["usage"]["cost"],0)
        with self.assertRaises(oc.CLIError) as ctx:oc.parse_run(out(0.1),0,D)
        self.assertEqual(ctx.exception.code,"cost_guard_violation")
        with self.assertRaises(oc.CLIError):oc.parse_run(json.dumps({"type":"tool_use","part":{"type":"tool"}}),0,D)
    def test_quota_persisted_across_adapter_restart(self):
        with tempfile.TemporaryDirectory() as d:
            c=oc.OpenCodeCLI(d,clock=lambda:100);c.block("opencode_free_limit",46176)
            n=oc.OpenCodeCLI(d,clock=lambda:200)
            self.assertEqual(n.remaining(),46076)
            with self.assertRaises(oc.CLIError) as ctx:n.catalog()
            self.assertEqual(ctx.exception.code,"opencode_free_limit")
    def test_invalid_completed_answer_falls_to_next_quality(self):
        calls=[]
        def router(url,key=None,payload=None,**kw):
            if url==m.MODELS:return {"data":[row(H),row(R)]}
            model=payload["model"];calls.append(model)
            a=answer(model)
            a["choices"][0]["message"]["content"]="not JSON"
            return a
        b=m.Brain(router,opencode=FakeCLI([D],calls))
        a=b.choose(FACT,"fixture",key=KEY)
        self.assertEqual(a["model"],D);self.assertEqual(calls,[H,D])
        self.assertEqual(a["attempts"][0]["status"],"invalid_advice")
    def test_timeout_descends_without_replaying_failed_model(self):
        calls=[];cli=FakeCLI([D,S],calls);cli.wait=3600
        b=m.Brain(self.router([H,R,G],calls,{H:m.RemoteError("network_or_timeout")}),opencode=cli)
        a=b.choose(FACT,"fixture",key=KEY)
        self.assertTrue(a["ok"]);self.assertEqual(a["model"],R)
        self.assertEqual(calls,[H,R]);self.assertEqual(a["attempts"][0]["status"],"network_or_timeout")
        calls.clear();self.assertEqual(b.choose(FACT,"fixture",key=KEY)["model"],R);self.assertEqual(calls,[R])
    def test_every_router_timeout_cools_without_paid_or_replay(self):
        calls=[];clock=[100]
        b=m.Brain(self.router([H,R],calls,{H:m.RemoteError("network_or_timeout"),R:m.RemoteError("network_or_timeout")}),clock=lambda:clock[0])
        a=b.choose(FACT,"fixture",key=KEY)
        self.assertEqual(a["code"],"free_models_cooling");self.assertEqual(calls,[H,R])
        self.assertEqual(a["retry_after_seconds"],300);calls.clear()
        self.assertEqual(b.choose(FACT,"fixture",key=KEY)["code"],"free_models_cooling");self.assertEqual(calls,[])
    def test_catalog_network_error_rechecks_after_bounded_wait(self):
        calls=[]
        def req(url,key=None,payload=None,**kw):
            calls.append(url);raise m.RemoteError("network_or_timeout")
        b=m.Brain(req,clock=lambda:100)
        a=b.choose(FACT,"fixture",key=KEY)
        self.assertEqual(a["code"],"free_models_cooling");self.assertEqual(a["retry_after_seconds"],60)
        self.assertEqual(a["attempts"],[]);self.assertEqual(calls,[m.MODELS])
        self.assertEqual(b.choose(FACT,"fixture",key=KEY)["code"],"free_models_cooling");self.assertEqual(calls,[m.MODELS])
    def test_cli_timeout_suspends_cli_only_and_uses_next_router(self):
        calls=[];cli=FakeCLI([D,S],calls,{D:oc.CLIError("opencode_network_or_timeout")})
        b=m.Brain(self.router([R,G],calls),opencode=cli)
        self.assertEqual(b.choose(FACT,"fixture",key=KEY)["model"],R);self.assertEqual(calls,[D,R])
        calls.clear();self.assertEqual(b.choose(FACT,"fixture",key=KEY)["model"],R);self.assertEqual(calls,[R])
    def test_zero_budget_and_preexisting_quota(self):
        calls=[];b=m.Brain(self.router([H],calls),opencode=FakeCLI([D],calls))
        self.assertFalse(b.choose(FACT,"fixture",key=KEY,budget=0)["ok"]);self.assertEqual(calls,[])
