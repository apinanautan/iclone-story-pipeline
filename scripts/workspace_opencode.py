"""Official OpenCode CLI adapter for the existing free-only Supervisor.

Only the stable app-owned signed-out CLI profile, exact catalog-verified free
models, bounded synthetic/aggregate text, no tools, no paid routes.
"""
from __future__ import annotations
from pathlib import Path
from decimal import Decimal,InvalidOperation
import hashlib,json,os,re,subprocess,tempfile,time,urllib.request,urllib.error

# One cross-provider preference list, not a measured benchmark leaderboard.
# For identical models, the previously verified direct OpenRouter route wins a tie.
TIERS=(
 (("nvidia/nemotron-3-ultra-550b-a55b","nvidia/nemotron-3-ultra"),("nemotron-3-ultra-free",)),
 (("deepseek/deepseek-v4.1-flash","deepseek/deepseek-v4-1-flash"),("deepseek-v4.1-flash-free",)),
 (("nvidia/nemotron-3.5-super-vl",),("nemotron-3.5-super-vl-free",)),
 (("meta/muse-ember-1.1",),("muse-ember-1.1-free",)),
 (("xiaomi/mimo-v2.6-flash","xiaomi/mimo-v2.6-flash-20261201"),("mimo-v2.6-flash-free",)),
 (("recursive/flint-v1.1",),("flint-v1.1-free",)),
 (("google/gemma-4-31b-it","google/gemma-4-31b"),()),
 (("google/gemma-4-26b-a4b-it","google/gemma-4-26b-a4b"),()),
 (("nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",),()),
 (("nvidia/nemotron-3.5-lightning",),("nemotron-3.5-lightning-free",)),
 (("tencent/hy4-flash",),("hy4-flash-free",)),
 (("subquadratic/subq-savant-1.4",),("subq-savant-1.4-free",)),
 ((),("big-pickle",)),
 ((),("iceman-free",)),
 ((),("tidepool-alpha-free",)),
 (("liquid/lfm-3-1.7b",),()),
)
OR_PRIORITY=tuple(a for a,b in TIERS)
OC_ALLOWED=frozenset("opencode/"+m for a,b in TIERS for m in b)
OC_CATALOG="https://opencode.ai/inference/v1/models"
VERSION="2.5.1"
EXE_SHA="24aa113f2b7bee1f96480be8029c0ecdfd3d1752a1473c36df1fdd7d272df3b6"
ARCHIVE_SHA="7549fd91f1acc23178238ff41863ebfd9f6d749f970cba26344e85271d4fd4f9"

def zero(v):
    try:return type(v) in (str,int,float) and Decimal(str(v)).is_finite() and Decimal(str(v))==0
    except (InvalidOperation,TypeError,ValueError):return False

def order_models(router,cli):
    out=[]
    for aliases,oc in TIERS:
        for ident in router:
            if isinstance(ident,str) and ident.endswith(":free") and any(ident[:-5]==a or re.fullmatch(re.escape(a)+r"-\d{8}",ident[:-5]) for a in aliases):
                if ident not in out:out.append(ident)
        for ident in oc:
            full="opencode/"+ident
            if full in cli and full not in out:out.append(full)
    return out

def _cost_zero_tree(x):
    if isinstance(x,dict):return bool(x) and all(_cost_zero_tree(v) for v in x.values())
    return zero(x)

def free_cli_models(rows):
    result=set()
    for r in rows if isinstance(rows,list) else []:
        if not isinstance(r,dict) or r.get("type")!="chat":continue
        ident="opencode/"+str(r.get("id",""))
        if ident not in OC_ALLOWED:continue
        m=r.get("modalities") or {};cost=r.get("cost") or {}
        if not isinstance(m,dict) or "text" not in m.get("input",[]) or "text" not in m.get("output",[]):continue
        if not isinstance(cost,dict) or not _cost_zero_tree(cost):continue
        t=cost.get("text") or {}
        if not isinstance(t,dict) or not all(isinstance(t.get(k),dict) and zero(t[k].get("price")) for k in ("input","output")):continue
        result.add(ident)
    return result

class CLIError(Exception):
    def __init__(self,code,scope="uncertain",retry=None):
        super().__init__(code);self.code=code;self.scope=scope;self.retry=retry

def classify_error(e):
    e=e if isinstance(e,dict) else {}
    status=e.get("status",e.get("statusCode"))
    kind=e.get("type","")
    retry=e.get("retryAfterMs")
    retry=max(1,min(7*86400,math_ceil_ms(retry))) if type(retry) in (int,float) and 0<retry<7*86400*1000 else None
    if kind=="provider.free-limit" or status==429:
        # Unknown scope is treated as provider-wide, never probed with other
        # models/accounts while the provider's wait window is active.
        return CLIError("opencode_free_limit","provider",retry or 3600)
    if status in (401,402,403) or kind in ("provider.unauthorized","provider.forbidden"):
        return CLIError("opencode_auth_or_policy","provider",86400)
    if status==404 or kind in ("provider.model-not-found","provider.model-unavailable"):
        return CLIError("opencode_model_unavailable","model",300)
    if status in (502,503,504):return CLIError("opencode_model_unavailable","model",300)
    return CLIError("opencode_unverified_failure")

def math_ceil_ms(ms):
    import math
    return math.ceil(ms/1000)

def parse_run(stdout,returncode,model):
    if not isinstance(stdout,str) or len(stdout)>262144:raise CLIError("opencode_invalid_output")
    chunks=[];costs=[];finished=False;reported=[]
    for line in stdout.splitlines():
        if not line.strip():continue
        try:e=json.loads(line)
        except ValueError:raise CLIError("opencode_invalid_output") from None
        if not isinstance(e,dict):raise CLIError("opencode_invalid_output")
        typ=e.get("type");p=e.get("part") or {}
        if not isinstance(p,dict):raise CLIError("opencode_invalid_output")
        if typ=="error":raise classify_error(e.get("error"))
        if typ in ("tool_use","tool","permission","permission_asked","question") or p.get("type") in ("tool","tool-call"):
            raise CLIError("opencode_tool_boundary","fatal")
        if typ=="text":
            if not isinstance(p.get("text"),str):raise CLIError("opencode_invalid_output")
            chunks.append(p["text"])
        if typ in ("step_finish","step-finish") or p.get("type")=="step-finish":
            # A successful advisory run must have a recorded zero-cost end.
            if "cost" not in p or not zero(p["cost"]):raise CLIError("cost_guard_violation","fatal")
            costs.append(p["cost"]);finished=True
        for d in (e,p):
            if isinstance(d.get("providerID"),str) and isinstance(d.get("modelID"),str):
                reported.append(d["providerID"]+"/"+d["modelID"])
    if any(x!=model for x in reported):raise CLIError("model_identity_unverified","fatal")
    if returncode!=0 or not finished or not costs or not chunks:raise CLIError("opencode_unverified_failure")
    content="".join(chunks).strip()
    if not content or len(content)>3000:raise CLIError("opencode_invalid_output")
    # The official command's exact --model selection is the requested route.
    # Only claim provider-reported identity when the output actually includes it.
    return {"model":model,"usage":{"cost":0},"choices":[{"message":{"content":content}}],
            "provider_model_reported":bool(reported)}

def config():
    policies=[{"action":k,"resource":"*","effect":"deny"} for k in ("tool.use","mcp.use","skill.use","plugin.use","websearch.use","integration.connect","integration.use","provider.use","experimental.server.pair")]
    policies += [{"action":"integration.use","resource":"opencode","effect":"allow"},{"action":"provider.use","resource":"opencode","effect":"allow"}]
    deny=[{"action":"*","resource":"*","effect":"deny"}]
    return {"$schema":"https://opencode.ai/config.json","policies":policies,"permissions":deny,
      "agents":{"supervisor":{"description":"Read-only structured text advisor","mode":"primary","system":"Return only the requested JSON. Never call tools or access files.","permissions":deny}},
      "share":"disabled","snapshots":False,"update":"disable"}

class OpenCodeCLI:
    def __init__(self,base=None,clock=time.time,runner=None,public=None):
        self.base=Path(base) if base is not None else Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"Tidmunz Studio"/"Studio Hub"/"opencode-cli"
        self.exe=self.base/VERSION/"opencode.exe";self.home=self.base/"supervisor-runtime"
        self.clock=clock;self.runner=runner or subprocess.run;self.public=public or self._public
        self.verified=False;self.at=None;self.models=[];self.until=0;self.block_code=""
        self._load_limit()
    def _load_limit(self):
        try:
            p=self.base/"provider-limit.json"
            if p.stat().st_size>4096:return
            d=json.loads(p.read_text(encoding="utf8"));until=d.get("until")
            if type(until) in (int,float) and self.clock()<until<=self.clock()+7*86400:
                self.until=max(self.until,until);self.block_code=str(d.get("code","opencode_free_limit"))
        except (OSError,ValueError,TypeError):pass
    def remaining(self):
        self._load_limit()
        return max(0,math_ceil_ms((self.until-self.clock())*1000))
    def block(self,code,seconds):
        self.until=max(self.until,self.clock()+max(1,min(7*86400,seconds)))
        self.block_code=code
        # This file contains only quota status and time, not credentials/IDs.
        self.base.mkdir(parents=True,exist_ok=True)
        fd,name=tempfile.mkstemp(prefix=".provider-limit-",dir=self.base)
        try:
            with os.fdopen(fd,"w",encoding="utf8") as f:json.dump({"code":code,"until":self.until},f)
            os.replace(name,self.base/"provider-limit.json")
        finally:
            if os.path.exists(name):os.unlink(name)
    def _prepare(self):
        if self.remaining():raise CLIError(self.block_code or "opencode_free_limit","provider",self.remaining())
        if not self.exe.is_file():raise CLIError("opencode_cli_missing","provider")
        if not self.verified:
            try:
                receipt=json.loads((self.exe.parent/"release-receipt.json").read_text(encoding="utf8"))
                if receipt.get("archive_sha256")!=ARCHIVE_SHA or receipt.get("exe_sha256")!=EXE_SHA or hashlib.sha256(self.exe.read_bytes()).hexdigest()!=EXE_SHA:raise ValueError()
            except (OSError,ValueError,TypeError):raise CLIError("opencode_cli_integrity","fatal") from None
            self.verified=True
        for p in (self.home/"work/opencode.json",self.home/"config/opencode/opencode.json"):
            try:
                if json.loads(p.read_text(encoding="utf8"))!=config():raise ValueError()
            except (OSError,ValueError,TypeError):raise CLIError("opencode_config_unverified","fatal") from None
    def _env(self):
        h=self.home
        env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","COMSPEC","PATH","PATHEXT","SYSTEMDRIVE","PROGRAMDATA","ALLUSERSPROFILE","PROGRAMFILES","PROGRAMFILES(X86)","COMMONPROGRAMFILES","PROCESSOR_ARCHITECTURE","NUMBER_OF_PROCESSORS","OS","USERNAME","COMPUTERNAME","USERDOMAIN","USERDNSDOMAIN")}
        env.update({"HOME":str(h),"USERPROFILE":str(h),"HOMEDRIVE":h.drive,"HOMEPATH":str(h)[len(h.drive):],"APPDATA":str(h/"roaming"),"LOCALAPPDATA":str(h/"local"),"XDG_CONFIG_HOME":str(h/"config"),"XDG_DATA_HOME":str(h/"data"),"XDG_CACHE_HOME":str(h/"cache"),"XDG_STATE_HOME":str(h/"state"),"TMP":str(h/"temp"),"TEMP":str(h/"temp"),"NO_COLOR":"1","OPENCODE_CONFIG":str(h/"work/opencode.json")})
        return env
    def _run(self,args,timeout):
        self._prepare()
        try:return self.runner([str(self.exe),"--standalone",*args],cwd=str(self.home/"work"),env=self._env(),stdin=subprocess.DEVNULL,capture_output=True,encoding="utf8",errors="replace",timeout=max(1,timeout),creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        except subprocess.TimeoutExpired:raise CLIError("opencode_network_or_timeout") from None
        except OSError:raise CLIError("opencode_cli_unavailable","provider") from None
    def _public(self,timeout):
        req=urllib.request.Request(OC_CATALOG,headers={"Accept":"application/json","User-Agent":"StudioHub-ModelCatalog"})
        try:
            with urllib.request.urlopen(req,timeout=max(1,timeout)) as r:
                if r.geturl()!=OC_CATALOG:raise ValueError()
                raw=r.read(8*1024*1024+1)
                if len(raw)>8*1024*1024:raise ValueError()
                return json.loads(raw).get("data",[])
        except (OSError,ValueError,TypeError,AttributeError):raise CLIError("opencode_catalog_unavailable","provider") from None
    def catalog(self,timeout=8):
        self._prepare()
        if self.at is not None and self.clock()-self.at<900:return list(self.models)
        start=time.monotonic()
        price=free_cli_models(self.public(min(5,timeout)))
        remaining=timeout-(time.monotonic()-start)
        if remaining<1:raise CLIError("opencode_catalog_unavailable","provider")
        r=self._run(["models"],remaining)
        if r.returncode!=0 or len(r.stdout)>65536:raise CLIError("opencode_catalog_unavailable","provider")
        rows=[x.strip() for x in r.stdout.splitlines() if x.strip()]
        if not rows or any(not re.fullmatch(r"opencode/[a-z0-9][a-z0-9.-]*(?:-free)",x) and x!="opencode/big-pickle" for x in rows):
            raise CLIError("opencode_catalog_not_free_only","fatal")
        self.models=sorted(set(rows)&price);self.at=self.clock()
        return list(self.models)
    def complete(self,model,facts,instruction,timeout):
        if self.at is None or self.clock()-self.at>=900 or model not in self.models or model not in OC_ALLOWED:
            raise CLIError("opencode_price_not_verified","provider")
        # Only the caller's bounded sanitized report and aggregate facts.
        msg=instruction+"\nFACTS:\n"+json.dumps(facts,ensure_ascii=False,separators=(",",":"))
        if len(msg)>5000:raise CLIError("opencode_invalid_input","fatal")
        try:
            r=self._run(["run","--model",model,"--agent","supervisor","--format","json","--archived",msg],timeout)
            return parse_run(r.stdout,r.returncode,model)
        except CLIError as e:
            if e.scope=="provider" and e.retry:self.block(e.code,e.retry)
            raise
