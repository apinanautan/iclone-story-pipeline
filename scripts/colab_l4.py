"""L4-only Colab CLI integration for the existing Ai-iClone workspace.

Uses the installed official CLI, never its private credential/state files.
No unattended allocation, GPU fallback, model execution, or cloud keepalive.
The visible Colab tab can read existing renderer state at a bounded cadence.
"""
from __future__ import annotations
import contextlib
import hashlib
import inspect
import json
import os
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path

def downloads_directory():
    """Resolve the signed-in user's redirected Downloads folder at delivery time."""
    if os.name != "nt":
        return Path.home() / "Downloads"
    import ctypes as ct
    folder=ct.create_string_buffer(uuid.UUID("374DE290-123F-4565-9164-39C4925E467B").bytes_le)
    result=ct.c_wchar_p()
    lookup=ct.windll.shell32.SHGetKnownFolderPath
    lookup.argtypes=[ct.c_void_p,ct.c_uint32,ct.c_void_p,ct.POINTER(ct.c_wchar_p)]
    lookup.restype=ct.c_long
    try:
        hr=lookup(folder,0x4000,None,ct.byref(result))
        if hr or not result.value:
            raise OSError(f"Cannot locate Downloads (HRESULT {hr:#x})")
        return Path(result.value)
    finally:
        if result:
            ct.windll.ole32.CoTaskMemFree(ct.cast(result,ct.c_void_p))

def save_download(source,filename,sha256):
    """Deliver a verified Colab file without replacing another user's work."""
    import shutil,tempfile
    if not filename or Path(filename).name!=filename or filename in (".","..") or ":" in filename or "/" in filename or "\\" in filename:
        raise ValueError("Expected a single file name")
    dest=downloads_directory()
    dest.mkdir(parents=True,exist_ok=True)
    def digest(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream,"sha256").hexdigest()
    with tempfile.TemporaryDirectory(dir=dest,prefix=".colab-") as scratch:
        temp=Path(scratch)/"transfer.part"
        shutil.copyfile(source,temp)
        if digest(temp)!=sha256:
            raise ValueError("Colab file checksum mismatch")
        target=dest/filename
        for number in range(10000):
            path=target if not number else target.with_name(f"{target.stem} ({number}){target.suffix}")
            try:
                if os.name=="nt":temp.rename(path)
                else:os.link(temp,path)
                return path
            except FileExistsError:
                if path.is_file() and not path.is_symlink() and digest(path)==sha256:
                    return path
    raise FileExistsError(filename)

CLI="/home/apinan/.local/bin/colab"
DISTRO="Ubuntu"
NAME="ai-iclone-l4"
GUIDE="\u0e04\u0e39\u0e48\u0e21\u0e37\u0e2d\u0e1b\u0e0f\u0e34\u0e1a\u0e31\u0e15\u0e34\u0e07\u0e32\u0e19 Colab"
QUEUE="\u0e04\u0e34\u0e27\u0e07\u0e32\u0e19 Colab"
DRIVE=Path("G:/\u0e44\u0e14\u0e23\u0e1f\u0e4c\u0e02\u0e2d\u0e07\u0e09\u0e31\u0e19/Colab")
SAFE_NAME=re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
LINE=re.compile(r"^\[([^\]]+)\]\s+[^|\r\n]+\s*\|\s*Hardware:\s*([A-Za-z0-9_-]+)\s*(?:\|\s*Shape:\s*[^|]+)?\|\s*Variant:\s*([A-Za-z0-9_-]+)(?:\s*\|\s*Status:\s*(IDLE|BUSY(?:\s*\([^)]*\))?))?\s*$")
GPU=re.compile(r"^AIICLONE_GPU=(NVIDIA L4|L4),\s*(\d+),\s*(\d+)$",re.M)
PROBE="""import subprocess as _aic_subprocess
for _aic_line in _aic_subprocess.check_output(["nvidia-smi","--query-gpu=name,memory.total,memory.free","--format=csv,noheader,nounits"],text=True).splitlines():
    print("AIICLONE_GPU="+_aic_line.strip())
"""
def cli_failure(text, returncode=None):
    """Recognize authentication blockers without exposing raw CLI output."""
    diagnostic=text.lower()
    if "keyring" in diagnostic and ("locked" in diagnostic or "unlock prompt" in diagnostic):
        return "keyring_locked"
    if returncode in (124,137) or returncode is None:return "timeout"
    if any(x in diagnostic for x in ("oauth","unauthenticated","authentication","scope_not_permitted","invalid_grant","credential","401","403")):
        return "authentication_or_scope"
    if any(x in diagnostic for x in ("no available accelerators","no gpu available","no available gpu","accelerator unavailable","no available runtimes")) and "quota" not in diagnostic:return "no_capacity"
    if "rejected accelerator" in diagnostic or "quota" in diagnostic:return "allocation_rejected"
    return "cli_error"

KEYRING_NOTICE=re.compile(r"\bkeyring\b.{0,180}\bis locked\b|\bwaiting on unlock prompt\b",re.I)


def invoke_prompt_aware(command, timeout, stdin, on_keyring_prompt):
    """Read bounded CLI pipes while the authenticated native prompt still exists."""
    p=subprocess.Popen(command,stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                       creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    out=bytearray();err=bytearray();noticed=False
    def drain(pipe, target, watch=False):
        nonlocal noticed
        with pipe:
            for line in iter(pipe.readline,b""):
                if len(target)<65536:
                    target.extend(line[:65536-len(target)])
                if watch and not noticed and KEYRING_NOTICE.search(line.decode("utf-8","replace")):
                    noticed=True
                    threading.Thread(target=on_keyring_prompt,args=(p,),daemon=True).start()
    readers=[threading.Thread(target=drain,args=(p.stdout,out),daemon=True),
             threading.Thread(target=drain,args=(p.stderr,err,True),daemon=True)]
    for reader in readers:reader.start()
    try:
        if stdin is not None:
            try:
                p.stdin.write(stdin.encode("utf-8"))
                p.stdin.close()
            except (BrokenPipeError,OSError):
                pass
        code=p.wait(timeout=timeout+6)
    except subprocess.TimeoutExpired:
        # This is the local official CLI child, never the hosted GPU/process.
        p.terminate()
        try:p.wait(timeout=2)
        except subprocess.TimeoutExpired:p.kill();p.wait(timeout=2)
        code=124
    for reader in readers:reader.join(timeout=1)
    return subprocess.CompletedProcess(command,code,bytes(out),bytes(err))


def submit_saved_native_pin():
    """Invoke the fixed DPAPI/AT-SPI guard; never read the saved credential here."""
    path=Path(__file__).with_name("colab_keyring_autofill.ps1")
    if os.name!="nt" or not path.is_file():
        return False
    powershell=Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        value=subprocess.run([str(powershell),"-NoLogo","-NoProfile","-NonInteractive","-File",str(path),"-Silent"],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            timeout=10,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        return value.returncode==0
    except (OSError,subprocess.TimeoutExpired):
        return False


def ensure_local_ubuntu_session():
    """Keep WSL alive for this desktop app, without touching cloud lease or OS lock policy."""
    path=Path(__file__).with_name("colab_ubuntu_session_hold.ps1")
    if os.name!="nt" or not path.is_file():return False
    powershell=Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        subprocess.Popen([str(powershell),"-NoLogo","-NoProfile","-NonInteractive","-File",str(path),"-OwnerPid",str(os.getpid())],
          stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)|getattr(subprocess,"DETACHED_PROCESS",0))
        return True
    except OSError:return False


_native_submit_lock=threading.Lock()


class NativeConnectAuth:
    """A single native-form opportunity across one explicitly requested Connect."""
    def __init__(self,runner=None,helper=None,pause=time.sleep):
        self.runner=runner if runner is not None else invoke
        self.helper=helper if helper is not None else submit_saved_native_pin
        self.pause=pause;self.attempted=False;self.lock=threading.Lock()
    def on_notice(self,process):
        with self.lock:
            if self.attempted or process.poll() is not None:
                return
            self.attempted=True
        # Wait for GTK/AT-SPI to publish the verified native form, without
        # restarting the official command or probing for another user's PIN.
        if not _native_submit_lock.acquire(blocking=False):
            return
        try:
            if process.poll() is None:
                self.helper()
        finally:
            _native_submit_lock.release()
    def __call__(self,args,**kwargs):
        if args and args[0] in {"sessions","status","exec","usage"}:
            return self.runner(args,on_keyring_prompt=self.on_notice,**kwargs)
        return self.runner(args,**kwargs)


def invoke(args, timeout=16, stdin=None, *, on_keyring_prompt=None):
    if on_keyring_prompt is None and args and args[0] in {"sessions","status","usage","exec","new","stop"}:
        on_keyring_prompt=NativeConnectAuth().on_notice
    # A Linux timeout also bounds the child behind wsl.exe. Never expose CLI
    # stdout/stderr to logs; callers extract a few strict, non-secret fields.
    command=["wsl.exe","-d",DISTRO,"--exec","/usr/bin/timeout","--kill-after=3s",
             str(timeout)+"s","/usr/bin/env","NO_COLOR=1",CLI,*args]
    try:
        if on_keyring_prompt is not None:
            p=invoke_prompt_aware(command,timeout,stdin,on_keyring_prompt)
        else:
            p=subprocess.run(command,input=stdin.encode("utf-8") if stdin is not None else None,
                             stdin=None if stdin is not None else subprocess.DEVNULL,
                             capture_output=True,timeout=timeout+6,
                             creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except subprocess.TimeoutExpired as e:
        diagnostic=b"\n".join(x if isinstance(x,bytes) else (x or "").encode("utf-8") for x in (e.stdout,e.stderr)).decode("utf-8","replace")
        return {"ok":False,"error":cli_failure(diagnostic),"text":""}
    except OSError:return {"ok":False,"error":"cli_unavailable","text":""}
    out=p.stdout.decode("utf-8","replace")
    err=p.stderr.decode("utf-8","replace")
    if p.returncode==0:return {"ok":True,"text":out[:65536]}
    kind=cli_failure(out+"\n"+err,p.returncode)
    return {"ok":False,"error":kind,"exit_code":p.returncode,"text":""}

def parse_sessions(text):
    rows=[];empty=False;unknown=False
    for line in text.splitlines():
        line=line.strip()
        if not line:continue
        if line=="[colab] No active sessions found on server.":empty=True;continue
        m=LINE.fullmatch(line)
        if not m:
            # A status command can append local last-execution paths; ignore
            # those only. Any other format is not a confirmed inventory.
            if not line.startswith("Last Execution:"):unknown=True
            continue
        name,gpu,variant,status=m.groups()
        rows.append({"name":name if SAFE_NAME.fullmatch(name) else None,
                     "gpu":gpu.upper(),"variant":variant.upper(),
                     "state":"busy" if status and status.startswith("BUSY") else "idle" if status=="IDLE" else "unknown"})
    if unknown or (empty and rows) or not (empty or rows):raise ValueError("Unrecognized session inventory")
    return rows


def assignment_fingerprint(text):
    """Store only a hash for one provider-confirmed exact L4 endpoint."""
    endpoints=[]
    for line in text.splitlines():
        m=re.fullmatch(r"\["+re.escape(NAME)+r"\]\s+([A-Za-z0-9_.-]{3,160})\s*\|\s*Hardware:\s*L4(?:\s*\|\s*Shape:\s*[^|]+)?\s*\|\s*Variant:\s*GPU(?:\s*\|\s*Status:\s*[^|]+)?",line.strip())
        if m:
            endpoints.append(m[1])
    return hashlib.sha256(endpoints[0].encode()).hexdigest() if len(endpoints)==1 else None

def usage_info(text):
    # Exact format from the installed 0.8.1 format_consumption_status.
    # No free-text or private account data is copied.
    specs={"compute_units":r"^Current balance: (\d+(?:\.\d+)?) compute units$",
           "usage_rate_hourly":r"^Usage rate: (\d+(?:\.\d+)?)/hr$",
           "active_assignments":r"^Active assignments: (\d+)$"}
    out={}
    for key,pattern in specs.items():
        found=re.findall(pattern,text.strip(),re.M)
        if len(found)==1:out[key]=int(found[0]) if key=="active_assignments" else float(found[0])
    return out

def inspect_balance(runner=invoke):
    """Read credits without creating or changing a session."""
    result=runner(["usage"],timeout=15)
    if not result.get("ok"):return {"status":"blocked","error":result.get("error","usage_unavailable"),"compute_units":None}
    info=usage_info(result.get("text",""))
    if "compute_units" not in info:
        return {"status":"blocked","error":"usage_unrecognized","compute_units":None}
    return {"status":"balance_read","checked_at":time.time(),**info}


def version(runner=invoke):
    q=runner(["version"],timeout=6)
    m=re.search(r"(?m)^Version:\s*(\d+\.\d+\.\d+)\s*$",q.get("text",""))
    return {"status":"ready" if q["ok"] and m else "blocked","version":m[1] if m else None,
            "error":None if q["ok"] and m else q.get("error","version_unrecognized")}

def inspect_account(runner=invoke,include_usage=True):
    v=version(runner)
    result={"status":"blocked","required_gpu":"L4","cli":v,"sessions":None,
            "compute_units":None,"gpu_verified":False,"generation_ready":False}
    if v["status"]!="ready":
        result["error"]=v["error"];return result
    q=runner(["sessions"],timeout=16)
    if not q["ok"]:
        result["error"]=q["error"];return result
    try:rows=parse_sessions(q["text"])
    except ValueError:
        result["error"]="inventory_unrecognized";return result
    result["sessions"]=rows
    result["status"]="l4_listed" if any(x["name"] and x["gpu"]=="L4" for x in rows) else "other_session" if rows else "no_session"
    if include_usage:
        q=runner(["usage"],timeout=12)
        if q["ok"]:
            result.update(usage_info(q["text"]))
            if any(result.get(k) is None for k in ("compute_units","usage_rate_hourly","active_assignments")):result["usage_error"]="usage_unrecognized"
        else:result["usage_error"]=q["error"]
    return result


def connect_account(root, runner=invoke, *, now=None):
    """Explicit Connect only. Reconcile a stale ambiguous allocation without starting or stopping a GPU."""
    lock=Path(root)/"progress/colab_l4.allocation.lock"
    try:raw=lock.read_bytes()
    except FileNotFoundError:return inspect_account(runner)
    except OSError:return {"status":"blocked","error":"allocation_lock_unreadable","sessions":None}
    info=inspect_account(runner)
    def idle(x):
        return (x.get("status")=="no_session" and x.get("sessions")==[]
                and x.get("active_assignments")==0 and x.get("usage_rate_hourly")==0
                and x.get("compute_units") is not None and not x.get("usage_error"))
    if not idle(info):return info
    try:
        card=json.loads(raw)
        if card.get("session")!=NAME or (time.time() if now is None else now)-float(card["at"])<300:
            return {**info,"status":"blocked","error":"allocation_lock_recent"}
    except (ValueError,TypeError,KeyError,AttributeError):
        return {**info,"status":"blocked","error":"allocation_lock_unreadable"}
    check=inspect_account(runner)
    if not idle(check):return check
    try:
        if lock.read_bytes()!=raw:return {**check,"status":"blocked","error":"allocation_lock_changed"}
        lock.unlink()
    except OSError:
        return {**check,"status":"blocked","error":"allocation_lock_changed"}
    return {**check,"lock_reconciled":True,"allocation_attempted":False}


def verify_l4(name,runner=invoke):
    result={"status":"blocked","session":name if isinstance(name,str) and SAFE_NAME.fullmatch(name) else None,
            "required_gpu":"L4","gpu_verified":False,"generation_ready":False}
    if not result["session"]:
        result["error"]="select_exact_session";return result
    q=runner(["status","-s",name],timeout=16)
    if not q["ok"]:result["error"]=q["error"];return result
    try:rows=parse_sessions(q["text"])
    except ValueError:
        result["error"]="status_unrecognized";return result
    exact=[x for x in rows if x["name"]==name]
    if len(exact)!=1:result["error"]="session_not_confirmed";return result
    row=exact[0];result["listed_gpu"]=row["gpu"]
    fingerprint=assignment_fingerprint(q["text"]) if name==NAME else None
    if row["gpu"]!="L4" or row["variant"]!="GPU":
        result["error"]="wrong_gpu";return result
    if row["state"]!="idle":
        result["error"]="session_busy_or_unknown";return result
    q=runner(["exec","-s",name,"--timeout","12"],timeout=22,stdin=PROBE)
    if not q["ok"]:result["error"]=q["error"];return result
    matches=GPU.findall(q["text"])
    lines=[x for x in q["text"].splitlines() if x.startswith("AIICLONE_GPU=")]
    if len(matches)!=1 or len(lines)!=1:
        result["error"]="actual_gpu_not_verified";return result
    gpu,total,free=matches[0];total,free=int(total),int(free)
    if not 0<total<=100000 or not 0<=free<=total:
        result["error"]="invalid_gpu_memory";return result
    result.update(status="l4_verified",gpu="NVIDIA L4",total_mib=total,free_mib=free,gpu_verified=True,verified_at=time.time())
    if fingerprint:result["assignment_key"]=fingerprint
    return result

def validate_review(root,review,now=None):
    """A one-shot operator-reviewed source packet; not a queue or QA pass.

    Semantic verification of the exact current guide/queue/shot is performed
    by the reviewer, not inferred from filenames/hashes. Recheck file bytes
    and scope at allocation time. Missing current source files fail closed.
    """
    if not isinstance(review,dict):raise ValueError("review_required")
    if set(review)!={"story","part","shot","checked_at","queue_idle","files"}:raise ValueError("invalid_review")
    now=time.time() if now is None else now
    t=review["checked_at"]
    if type(t) not in (float,int) or not 0<=now-t<=600 or review["queue_idle"] is not True:
        raise ValueError("review_stale_or_queue_unconfirmed")
    story,part,shot=review["story"],review["part"],review["shot"]
    if (not isinstance(story,str) or not story.strip() or any(c in story for c in '/\\:\x00')
            or story in (".","..") or type(part) is not int or part<1 or not isinstance(shot,str) or not SAFE_NAME.fullmatch(shot)):
        raise ValueError("invalid_job_scope")
    root=Path(root).resolve();p=(root/"parts"/f"{story}_{part}.json").resolve()
    if p.parent!=(root/"parts").resolve() or not p.is_file():raise ValueError("part_not_found")
    spec=json.loads(p.read_text(encoding="utf-8-sig"))
    if spec.get("story")!=story or str(spec.get("part"))!=str(part) or sum(x.get("id")==shot for x in spec.get("shots",[]) if isinstance(x,dict))!=1:
        raise ValueError("shot_not_confirmed")
    files=review["files"]
    if not isinstance(files,dict) or set(files)!={"guide","queue","image","prompt","workflow"}:
        raise ValueError("source_files_required")
    paths=set()
    roots=[root,DRIVE.resolve()]
    for key,item in files.items():
        if not isinstance(item,dict) or set(item)!={"path","sha256"}:raise ValueError("invalid_source_receipt")
        if not isinstance(item["path"],str) or not isinstance(item["sha256"],str) or not re.fullmatch(r"[a-f0-9]{64}",item["sha256"]):
            raise ValueError("invalid_source_receipt")
        q=Path(item["path"]).resolve()
        if not any(base in q.parents for base in roots) or not q.is_file() or q in paths:
            raise ValueError("source_missing_or_outside_job")
        paths.add(q)
        if key=="guide" and not q.stem.startswith(GUIDE):raise ValueError("guide_not_confirmed")
        if key=="queue" and not q.stem.startswith(QUEUE):raise ValueError("queue_not_confirmed")
        ext={"guide":{".txt",".md",".json",".docx",".pdf"},"queue":{".txt",".md",".json",".docx",".pdf"},
             "image":{".png",".jpg",".jpeg",".webp"},"prompt":{".txt",".md"},"workflow":{".json"}}[key]
        if q.suffix.lower() not in ext or not 0<q.stat().st_size<=40000000:raise ValueError("invalid_source_type")
        if hashlib.sha256(q.read_bytes()).hexdigest()!=item["sha256"]:raise ValueError("source_changed")
    return {"story":story,"part":part,"shot":shot}

def request_l4(root,review,confirmed=False,runner=invoke,*,allocation_only=False,automatic=False,pause=time.sleep,retry_event=None):
    """One explicit user-confirmed allocation; never called by poll/retry."""
    result={"status":"blocked","required_gpu":"L4","gpu_verified":False,"generation_ready":False}
    if confirmed is not True:result["error"]="owner_confirmation_required";return result
    if allocation_only:
        result["scope"]={"mode":"allocation_only"}
    else:
        try:result["scope"]=validate_review(root,review)
        except (OSError,ValueError,TypeError,KeyError):
            result["error"]="source_review_not_ready";return result
    root=Path(root)
    lock=root/"progress/colab_l4.allocation.lock"
    try:
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except OSError:
        result["error"]="allocation_locked_or_unreconciled";return result
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            f.write(json.dumps({"session":NAME,"at":time.time(),"scope":result["scope"]},ensure_ascii=False))
            f.flush();os.fsync(f.fileno())
        result=(_auto_l4_locked(runner,result,pause=pause,retry_event=retry_event)
                if allocation_only and automatic else
                _request_locked(root,review,runner,result,allocation_only=allocation_only))
    except Exception:
        # Uncertain whether a cloud request was accepted; retain the lock.
        return {**result,"status":"unresolved","error":"allocation_outcome_unknown","allocation_attempted":True}
    if not result.get("allocation_attempted") or result.get("gpu_verified") is True or result.get("allocation_settled") is True:
        try:lock.unlink()
        except OSError:pass
    else:
        result["allocation_lock_retained"]=True
    return result

def request_idle_l4(root,confirmed=False,runner=invoke):
    """Provision and verify hardware only; never starts models or generation."""
    return request_l4(root,None,confirmed,runner,allocation_only=True)

# One authorization covers one initial L4 request and at most one replacement,
# only after a wrong GPU from THIS transaction was verified idle and returned.
def auto_l4(root,confirmed=False,runner=invoke,*,pause=time.sleep):
    return request_l4(root,None,confirmed,runner,allocation_only=True,automatic=True,pause=pause)


def _account_idle(info):
    return (info.get("status")=="no_session" and info.get("sessions")==[]
            and not info.get("usage_error") and (info.get("compute_units") or 0)>0
            and info.get("active_assignments")==0 and info.get("usage_rate_hourly")==0)


def _release_wrong_auto(runner,row):
    # Never probe or stop an unexpected, ambiguous, changed or busy session.
    q=runner(["status","-s",NAME],timeout=16)
    if not q["ok"]:return {"error":q["error"]}
    try:rows=parse_sessions(q["text"])
    except ValueError:return {"error":"status_unrecognized"}
    if (len(rows)!=1 or rows[0]["name"]!=NAME or rows[0]["gpu"]!=row["gpu"]
            or rows[0]["variant"]!="GPU" or rows[0]["state"]!="idle"):
        return {"error":"wrong_gpu_not_verified_idle"}
    q=runner(["stop","-s",NAME],timeout=25)
    if not q["ok"]:return {"error":"wrong_gpu_return_unconfirmed"}
    info=inspect_account(runner)
    if info.get("status")!="no_session" or info.get("sessions")!=[]:
        return {"error":"wrong_gpu_return_unconfirmed"}
    return {"account":info}


def _auto_l4_locked(runner,result,*,pause,retry_event=None):
    info=inspect_account(runner)
    rows=info.get("sessions")
    if rows and len(rows)==1 and rows[0]["name"] and rows[0]["gpu"]=="L4" and rows[0]["variant"]=="GPU":
        return {**result,**verify_l4(rows[0]["name"],runner),"reused_session":True}
    if not _account_idle(info):
        return {**result,"error":info.get("error") or "account_not_idle_or_balance_unverified"}
    result.update(session=NAME,allocations_sent=0,wrong_gpus_returned=[])
    attempt=0
    while True:
        if retry_event is not None:
            if attempt:
                retry_event.wait(min(300,30*2**min(attempt-1,4)))
                if not retry_event.is_set() and not _account_idle(inspect_account(runner)):
                    return {**result,"error":"account_not_idle_or_balance_unverified"}
            if retry_event.is_set():
                return {**result,"error":"retry_cancelled"}
        attempt+=1
        # Explicitly mark an allocation as unsettled before making the call.
        result.update(allocation_attempted=True,allocation_settled=False,allocations_sent=attempt)
        q=runner(["new","-s",NAME,"--gpu","L4"],timeout=90)
        if not q["ok"] and q["error"]=="no_capacity" and retry_event is not None:
            if not _account_idle(inspect_account(runner)):
                return {**result,"status":"unresolved","error":"post_allocation_inventory_unknown"}
            result["allocation_settled"]=True
            if attempt>=2:return {**result,"error":"no_capacity"}
            continue
        if not q["ok"] and q["error"]!="timeout":
            return {**result,"status":"unresolved","error":q["error"]}
        # If Colab times out or returns before the inventory updates, do bounded
        # read-only checks. Missing/unknown inventory never triggers another new.
        rows=None
        for delay in (0,12,25):
            if delay:pause(delay)
            check=inspect_account(runner,include_usage=False)
            rows=check.get("sessions")
            if rows:break
            if check.get("error") in ("keyring_locked","authentication_or_scope"):break
        if not rows or len(rows)!=1 or rows[0]["name"]!=NAME or rows[0]["variant"]!="GPU":
            return {**result,"status":"unresolved","error":"timeout" if not q["ok"] else "post_allocation_inventory_unknown"}
        row=rows[0]
        if row["gpu"]=="L4":
            verified=verify_l4(NAME,runner)
            for delay in (5,10):
                if verified.get("error")!="session_busy_or_unknown":break
                if retry_event is None:break
                if retry_event.wait(delay):break
                verified=verify_l4(NAME,runner)
            return {**result,**verified}
        # A timeout is not proof that we own a different allocated device.
        if not q["ok"]:
            return {**result,"status":"unresolved","error":"wrong_gpu_ownership_unconfirmed"}
        if row["gpu"] not in ("T4","A100","H100","V100","P100","P4","A10","A10G","L40","L40S","H200","B200"):
            return {**result,"status":"unresolved","error":"wrong_gpu_ownership_unconfirmed"}
        returned=_release_wrong_auto(runner,row)
        if "error" in returned:
            return {**result,"status":"unresolved",**returned}
        result["wrong_gpus_returned"].append(row["gpu"])
        result["allocation_settled"]=True
        if attempt>=2:
            return {**result,"error":"wrong_gpu_returned_retry_limit"}
        if not _account_idle(returned["account"]):
            return {**result,"error":"wrong_gpu_returned_account_not_idle"}


def _request_locked(root,review,runner,result,*,allocation_only=False):
    info=inspect_account(runner)
    if info["status"]!="no_session" or info["sessions"]!=[]:
        result["error"]="existing_session_or_inventory_unknown";return result
    if info["compute_units"] is None or info["compute_units"]<=0 or info.get("usage_error"):
        result["error"]="compute_balance_unverified";return result
    if info.get("active_assignments")!=0 or info.get("usage_rate_hourly")!=0:
        result["error"]="active_assignment_or_usage_detected";return result
    # Check the reviewed source files again immediately before requesting.
    if not allocation_only:
        try:validate_review(root,review)
        except (OSError,ValueError,TypeError,KeyError):
            result["error"]="source_review_changed";return result
    result["allocation_attempted"]=True;result["session"]=NAME
    q=runner(["new","-s",NAME,"--gpu","L4"],timeout=90)
    if not q["ok"]:
        result.update(status="unresolved",error=q["error"],notice="Inspect existing sessions before any further request; no retry.")
        return result
    check=inspect_account(runner,include_usage=False)
    if check.get("sessions") is None:
        result.update(status="unresolved",error="post_allocation_inventory_unknown");return result
    exact=[x for x in check["sessions"] if x["name"]==NAME]
    if len(exact)!=1 or exact[0]["gpu"]!="L4":
        result.update(status="blocked",error="requested_l4_not_confirmed",notice="Do not load or run a different GPU; inspect/release the exact unused session with owner approval.")
        return result
    actual=verify_l4(NAME,runner)
    return {**result,**actual,"allocation_attempted":True}

def release_idle_l4(root,confirmed=False,runner=invoke):
    """Release only the owned, explicitly confirmed idle Ai-iClone L4."""
    result={"status":"blocked","session":NAME,"generation_ready":False}
    if confirmed is not True:return {**result,"error":"owner_confirmation_required"}
    lock=Path(root)/"progress/colab_l4.allocation.lock"
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except OSError:return {**result,"error":"allocation_locked_or_unreconciled"}
    attempted=False;verified=False
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump({"session":NAME,"mode":"release","at":time.time()},f)
        q=runner(["status","-s",NAME],timeout=16)
        if not q["ok"]:return {**result,"error":q["error"]}
        try:rows=parse_sessions(q["text"])
        except ValueError:return {**result,"error":"status_unrecognized"}
        exact=[x for x in rows if x["name"]==NAME and x["gpu"]=="L4" and x["variant"]=="GPU" and x["state"]=="idle"]
        if len(rows)!=1 or len(exact)!=1:return {**result,"error":"session_busy_or_unknown"}
        attempted=True
        stop=runner(["stop","-s",NAME],timeout=25)
        after=inspect_account(runner,include_usage=False)
        rows=after.get("sessions")
        verified=rows is not None and all(x["name"] is not None and x["name"]!=NAME for x in rows)
        if verified:return {**result,"status":"l4_released"}
        return {**result,"status":"unresolved","error":stop.get("error") or "release_not_verified","allocation_lock_retained":True}
    except Exception:
        return {**result,"status":"unresolved" if attempted else "blocked","error":"release_not_verified"}
    finally:
        if not attempted or verified:
            try:lock.unlink()
            except OSError:pass

def _event(root,event,cid,action,**fields):
    p=Path(root)/"progress/now_log.txt"
    try:
        if not p.parent.is_dir():return
        row={"event":event,"source":"colab_cli","at":time.time(),"call_id":cid,"tool":"colab_l4",
             "scope":{},"parameters":{"action":action},**fields}
        with p.open("ab",buffering=0) as f:f.write(("@workspace "+json.dumps(row,ensure_ascii=False)+"\n").encode("utf-8"))
    except (OSError,TypeError,ValueError):pass

def observed(root,action,fn,*args):
    cid=uuid.uuid4().hex;start=time.monotonic()
    _event(root,"workspace_tool_started",cid,action)
    try:result=fn(*args)
    except Exception as e:result={"status":"blocked","error":type(e).__name__,"generation_ready":False}
    status=result.get("status","blocked")
    # Only structured, non-secret fields. Do not copy source file contents.
    summary={k:result[k] for k in ("status","error","usage_error","required_gpu","cli","sessions","compute_units",
              "gpu_verified","generation_ready","session","gpu","listed_gpu","total_mib","free_mib","allocation_attempted","usage_rate_hourly","active_assignments","allocation_lock_retained","allocations_sent","wrong_gpus_returned","reused_session","verified_at","assignment_key","checked_at",
              "credit_anchor","credit_cycle","credit_source") if k in result}
    _event(root,"workspace_tool_finished",cid,action,status="blocked" if status in ("blocked","unresolved","other_session") else "returned",
           summary=summary,duration_ms=round((time.monotonic()-start)*1000))
    return result

def credit_receipts(root):
    """Use the existing structured Workstation run record, not a new ledger."""
    p=Path(root)/"progress/now_log.txt"
    try:
        with p.open("rb") as stream:
            stream.seek(max(0,p.stat().st_size-2_000_000))
            lines=stream.read(2_000_000).splitlines()
    except OSError:
        return []
    events=[]
    for line in lines:
        if not line.startswith(b"@workspace ") or b'"colab_cli"' not in line or b'"workspace_tool_finished"' not in line:
            continue
        try:row=json.loads(line[len(b"@workspace "):])
        except (ValueError,UnicodeError):continue
        if isinstance(row,dict) and row.get("source")=="colab_cli" and row.get("event")=="workspace_tool_finished":
            events.append(row)
    return events


def credit_watch_state(events, now):
    anchor=None;key=None;last=None;last_attempt=None;stop=None
    for row in events:
        action=(row.get("parameters") or {}).get("action")
        data=row.get("summary") or {}
        at=row.get("at")
        if type(at) not in (float,int) or not 0<at<=now:
            continue
        if action=="request_l4" and data.get("status")=="l4_verified" and data.get("session")==NAME and data.get("gpu_verified") is True and data.get("allocation_attempted") is True and not data.get("reused_session"):
            anchor=data.get("verified_at",at)
            if type(anchor) not in (float,int) or not 0<anchor<=now:
                anchor=None
            key=data.get("assignment_key");last_attempt=None;stop=None
        if action=="release_l4" and data.get("status")=="l4_released":
            anchor=None;key=None;last_attempt=None;stop=None
        if action in {"inspect_balance","inspect_account","connect_account"} and type(data.get("compute_units")) in (float,int):
            last={**data,"checked_at":data.get("checked_at",at)}
            if anchor is not None and at>=anchor and stop in {"keyring_locked","authentication_or_scope"}:
                stop=None
        if action=="hourly_balance" and anchor is not None and data.get("credit_anchor")==anchor:
            last_attempt=data.get("credit_cycle")
            if data.get("assignment_key"):key=data["assignment_key"]
            if data.get("status")=="balance_read":
                last={**data,"checked_at":data.get("checked_at",at)}
            if data.get("error") in {"keyring_locked","authentication_or_scope","assignment_changed","assignment_no_longer_active"}:
                stop=data["error"]
    if anchor is None:
        return {"status":"watch_no_verified_anchor","cached":last}
    cycle=int((now-anchor)//3600)
    due_at=anchor+cycle*3600
    status=("watch_paused" if stop else "watch_due"
            if last_attempt!=cycle and not (key and last and last.get("checked_at",0)>=due_at)
            else "watch_current")
    return {"status":status,"cached":last,"credit_cycle":cycle,"credit_anchor":anchor,
            "assignment_key":key,"next_check_at":due_at+3600,"pause_reason":stop}


@contextlib.contextmanager
def credit_refresh_guard(root):
    """Single nonblocking in-machine gate across open Workstation windows."""
    p=Path(root)/"progress/colab_l4.hourly.guard"
    f=None;unlock=None
    try:
        f=p.open("a+b");f.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            unlock=lambda:msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            unlock=lambda:fcntl.flock(f.fileno(),fcntl.LOCK_UN)
    except OSError:
        pass
    try:yield unlock is not None
    finally:
        if f is not None:
            try:
                if unlock:f.seek(0);unlock()
            finally:f.close()


def read_hourly_credits(root,runner=invoke,now=None):
    """Read at most once per due hour from verified L4 confirmation (not a billing boundary)."""
    now=time.time() if now is None else now
    # Avoid taking a write lock or invoking Colab when the cached receipt is current.
    state=credit_watch_state(credit_receipts(root),now)
    if state["status"]!="watch_due":
        return state
    with credit_refresh_guard(root) as acquired:
        if not acquired:return {**state,"status":"watch_elsewhere"}
        state=credit_watch_state(credit_receipts(root),now)
        if state["status"]!="watch_due":return state
        meta={k:state[k] for k in ("credit_anchor","credit_cycle")}
        key=state.get("assignment_key")
        if key:meta["assignment_key"]=key
        def read():
            x=runner(["sessions"],timeout=15)
            if not x.get("ok"):return {"status":"blocked","error":x.get("error","inventory_unavailable"),**meta}
            try:rows=parse_sessions(x["text"])
            except ValueError:return {"status":"blocked","error":"inventory_unrecognized",**meta}
            if len(rows)!=1 or rows[0].get("name")!=NAME or rows[0].get("gpu")!="L4" or rows[0].get("variant")!="GPU":
                return {"status":"blocked","error":"assignment_no_longer_active","active_assignments":len(rows),**meta}
            current=assignment_fingerprint(x["text"])
            if not current:return {"status":"blocked","error":"inventory_unrecognized",**meta}
            if key and key!=current:return {"status":"blocked","error":"assignment_changed",**meta}
            data=inspect_balance(runner)
            if data.get("status")=="balance_read" and data.get("active_assignments")!=1:
                return {"status":"blocked","error":"assignment_no_longer_active","active_assignments":data.get("active_assignments"),**meta}
            return {**data,**meta,"assignment_key":current,"credit_source":"provider_usage"}
        result=observed(root,"hourly_balance",read)
        return {**state,"status":"watch_updated" if result.get("status")=="balance_read" else "watch_failed","result":result}


class LocalUbuntuSession:
    """Keep the local WSL login alive while this panel is in use, not a cloud runtime.

    cat waits on an anonymous pipe; closing the pipe (including process exit)
    ends it. No credentials, network calls, periodic polling, or GPU keepalive.
    """
    def __init__(self):self.process=None
    def start(self):
        if self.process is not None and self.process.poll() is None:return
        self.close()
        self.process=subprocess.Popen(["wsl.exe","-d",DISTRO,"--exec","/bin/cat"],
            stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    def close(self):
        process=self.process;self.process=None
        if process is None:return
        if process.stdin is not None:process.stdin.close()
        try:process.wait(timeout=2)
        except subprocess.TimeoutExpired:process.terminate()


def connect_label(pending="", phase="", verified=False):
    if pending=="request_l4":
        return {"allocating":"รอ Colab จัดสรร L4…","checking_inventory":"กำลังเช็กเครื่องที่ Colab ให้…",
                "verifying_gpu":"กำลังตรวจการ์ด L4…","returning_wrong":"กำลังคืน GPU ผิดรุ่น…"}.get(phase,"กำลังเตรียมขอ L4…")
    if pending=="connect_account":return "กำลังเชื่อมต่อ…"
    if pending=="verify_l4":return "กำลังตรวจการ์ด L4…"
    if pending=="release_l4":return "กำลังคืน L4…"
    return "ได้เครื่อง L4 แล้ว" if verified else "Connect L4"



def render_clip_names(graph):
    names=[]
    if not isinstance(graph,dict):
        return names
    for node in graph.values():
        if not isinstance(node,dict) or node.get("class_type") not in {"SaveVideo","VHS_VideoCombine","RabbitVideoLatentCheckpoint"}:
            continue
        args=node.get("inputs")
        raw=args.get("filename_prefix") if isinstance(args,dict) else None
        if isinstance(raw,str):
            name=raw.replace("\\","/").rsplit("/",1)[-1].strip()
            if 0<len(name)<=150 and name not in (".","..") and name.isprintable() and name not in names:
                names.append(name)
    return names



def render_graph_tools(graph):
    """Identify tools by actual graph components, never by output file naming."""
    kinds={node.get("class_type") for node in graph.values()
           if isinstance(node,dict) and isinstance(node.get("class_type"),str)} if isinstance(graph,dict) else set()
    out=[]
    if "MiniMaxH3ImageToVideo" in kinds:out.append("video")
    if {"VSRDecode","RelayVSRConditioning"}<=kinds:out.append("upscale")
    if any("rife" in kind.lower() for kind in kinds):out.append("slow")
    if any("qwenimageedit" in kind.lower() for kind in kinds):out.append("image")
    return out


def tool_catalogue(root,drive=DRIVE):
    """Inventory only the existing supported routes; a weight alone is not runnable."""
    root=Path(root);drive=Path(drive)
    models=drive/"Models"
    qwen=models/"ComfyUI_QwenWan_Models"
    story=drive/"Outputs/RabbitMoon"
    central=(drive/"Colab_Studio.ipynb").is_file()
    combined=(story/"018_MiniMax_Kandinsky_Relay1080p_Slow2x_00001_.mp4").is_file()
    return [
       {"id":"image","label":"รูป / แก้รูป — Qwen Image Edit 2511",
        "workflow":central,"weights":all(p.is_file() for p in (
          qwen/"diffusion_models/qwen_image_edit_2511_fp8mixed.safetensors",
          qwen/"text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors",qwen/"vae/qwen_image_vae.safetensors")),
        "past":(story/"053_Qwen_L4_1K_00001_.png").is_file(),"detail":"ใช้ภาพอ้างอิงกับคำสั่งแก้รูป"},
       {"id":"video","label":"เจนวิดีโอ — MiniMax H3",
        "workflow":(story/"MiniMax.json").is_file(),"weights":False,
        "past":(story/"018_MiniMax_Native1080p_00001_.mp4").is_file(),"detail":"ภาพตั้งต้น → วิดีโอ; ต้องใช้ชุดโมเดลที่ตรงกับผัง"},
       {"id":"upscale","label":"อัปสเกลวิดีโอ — RelayVSR",
        "workflow":central,"weights":all(p.is_file() for p in (
          models/"RelayVSR/relayvsr_x2_lightx2v_int8_convrot.safetensors",models/"RelayVSR/relayvsr_flash_vae_x2_fp32.safetensors")),
        "past":combined,"detail":"เพิ่มรายละเอียดคลิปเดิม; ไฟล์ Drive ที่ตรวจเป็นชุด ×2"},
       {"id":"slow","label":"สโลว์วิดีโอ — RIFE 4.25",
        "workflow":central,"weights":False,"past":combined,"detail":"แทรกเฟรมเพื่อสโลว์ ×2; ไม่ได้เพิ่มรายละเอียดภาพ"},
       {"id":"motion","label":"จับท่าเพื่อนำเข้า iClone — RGB MoCap",
        "workflow":(root/"mcp_server/rgb_mocap_tools.py").is_file(),"weights":False,"past":False,
        "detail":"มีเส้นทางจับท่า; ยังไม่ยืนยันการรีทาร์เก็ตและนำเข้า iClone จากแท็บนี้"},
    ]


def catalogue_status(item, live, recent):
    key=item["id"]
    if key in live:return "กำลังรันบน L4 นี้"
    if key in recent:return "มีผลสำเร็จจาก L4 นี้"
    if not item["workflow"]:return "ยังไม่พบผังงาน"
    if item["weights"]:return "มีผังและไฟล์โมเดลบน Drive • ยังไม่ยืนยันพร้อมรัน"
    if item["past"]:return "มีผังและผลทดสอบเดิม • ยังไม่ยืนยันพร้อมรัน"
    return "มีผัง/เครื่องมือเดิม • ยังไม่ยืนยันโมเดลพร้อมรัน"

def render_job_seconds(job, pid, now_ms):
    """Require Comfy's real execution_start_time, never create_time."""
    if not isinstance(job,dict) or job.get("id")!=pid or job.get("status")!="in_progress":
        return None
    start=job.get("execution_start_time")
    if type(start) is not int or type(now_ms) is not int or not 0<start<=now_ms:
        return None
    return (now_ms-start)//1000


def render_last_completion(history):
    if not isinstance(history,dict) or len(history)!=1:
        return None
    pid,row=next(iter(history.items()))
    if not isinstance(row,dict):
        return None
    state=row.get("status")
    if not isinstance(state,dict) or state.get("completed") is not True or state.get("status_str")!="success":
        return None
    start=end=None
    for event in state.get("messages") or []:
        if not isinstance(event,list) or len(event)!=2 or not isinstance(event[1],dict):
            continue
        kind,payload=event
        stamp=payload.get("timestamp")
        if payload.get("prompt_id")!=pid or type(stamp) is not int or stamp<=0:
            continue
        if kind=="execution_start":
            start=stamp
        if kind=="execution_success":
            end=stamp
    if start is None or end is None or end<start:
        return None
    prompt=row.get("prompt")
    names=render_clip_names(prompt[2] if isinstance(prompt,list) and len(prompt)>2 else None)
    # This panel is video-only; don't attribute an image-only job's elapsed time to a clip.
    if len(names)!=1:
        return None
    return {"clip":names[0],"seconds":(end-start)//1000,"tools":render_graph_tools(prompt[2])}

def render_sample(before, after, log):
    """Use the stable active queue for identity, and only current renderer counters.

    Comfy's queue does not provide a job-wide percentage. CLI jobs do not have
    a connected UI websocket. The supported renderer log's tqdm counters are
    scoped to the named sampling/decoding phase, never to the whole clip.
    """
    if not all(isinstance(q,dict) and isinstance(q.get("queue_running"),list)
               and isinstance(q.get("queue_pending"),list) for q in (before,after)):
        return {"status":"unavailable"}
    if not after["queue_running"]:
        return {"status":"queued" if after["queue_pending"] else "idle"}
    active=after["queue_running"]
    if len(active)!=1 or not isinstance(active[0],list) or len(active[0])<3:
        return {"status":"unavailable"}
    row=active[0];pid=row[1];graph=row[2]
    if not isinstance(pid,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,96}",pid) or not isinstance(graph,dict):
        return {"status":"unavailable"}
    names=render_clip_names(graph)
    result={"status":"running","prompt_id":pid,"clip":names[0] if len(names)==1 else None,
            "output_count":len(names),"phase":"processing","tools":render_graph_tools(graph)}
    old=before["queue_running"]
    if (len(old)!=1 or not isinstance(old[0],list) or len(old[0])<2 or old[0][1]!=pid
            or before["queue_pending"] or after["queue_pending"] or not isinstance(log,str)):
        # Job changed while sampling, or the server may have logged a pending
        # submission; never attach an ambiguous percentage to the current clip.
        return result
    clean=re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]","",log)
    lines=clean.splitlines()
    starts=[i for i,line in enumerate(lines) if re.fullmatch(r"\s*(?:\[INFO\]\s*)?got prompt\s*",line)]
    ends=[i for i,line in enumerate(lines) if re.match(r"\s*(?:\[INFO\]\s*)?(?:Prompt executed in|Processing interrupted|!!! Exception during processing)",line)]
    if not starts or max(ends,default=-1)>starts[-1]:
        return result
    for line in lines[starts[-1]+1:]:
        match=re.match(r"\s*(?:(RelayVSR Flash decode):\s*)?(\d{1,3})%\|[^|\r\n]{0,80}\|\s*(\d{1,6})\s*/\s*(\d{1,6})\s*\[((?:\d{1,3}:)?\d{1,3}:[0-5]\d)(?=[<,\]])",line)
        if match:
            decode,pct,done,total,elapsed=match.groups()
            pct,done,total=map(int,(pct,done,total))
            if 0<=pct<=100 and 0<=done<=total and total>0 and abs(pct-done*100/total)<=1:
                result["phase"]="relay_decode" if decode else "sampling"
                result["progress"]={"percent":pct,"value":done,"max":total}
                elapsed_s=0
                for field in elapsed.split(":"):
                    elapsed_s=elapsed_s*60+int(field)
                result["phase_elapsed_seconds"]=elapsed_s
            continue
        phase=None
        if re.search(r"Requested to load .*VAE",line,re.I):
            phase="video_decode" if result["phase"] in {"sampling","relay_decode"} else "loading"
        elif re.search(r"Requested to load|model storage policy|model initializing",line,re.I):
            phase="loading"
        if phase:
            result["phase"]=phase
            result.pop("progress",None)
            result.pop("phase_elapsed_seconds",None)
    return result


def render_display(result):
    state=result.get("status")
    if state=="idle":return "คิววิดีโอ: ว่าง",None
    if state=="queued":return "คิววิดีโอ: รอเริ่มงาน",None
    if state!="running":return "คิววิดีโอ: ยังอ่านสถานะสดไม่ได้",None
    clip=result.get("clip") or ("หลายไฟล์ในงานเดียว" if result.get("output_count",0)>1 else "ยังไม่มีชื่อไฟล์จากคิว")
    phase={"processing":"กำลังประมวลผล","loading":"กำลังโหลดโมเดล","video_decode":"กำลังถอดรหัสวิดีโอ",
           "sampling":"เจนภาพ (Sampling)","relay_decode":"อัปสเกล (RelayVSR Decode)"}.get(result.get("phase"),"กำลังประมวลผล")
    progress=result.get("progress")
    if (isinstance(progress,dict) and type(progress.get("percent")) is int
            and 0<=progress["percent"]<=100 and result.get("phase") in {"sampling","relay_decode"}):
        return f"{clip}  •  {phase}: {progress['percent']}% ({progress['value']}/{progress['max']}) ของขั้นนี้",progress["percent"]
    return f"{clip}  •  {phase} — ยังไม่มีเปอร์เซ็นต์จากตัวเรนเดอร์",None



def render_clock_display(result):
    def fmt(value):
        return f"{value//60:02d}:{value%60:02d}" if type(value) is int and value>=0 else None
    lines=[]
    if result.get("status")=="running":
        actual=fmt(result.get("job_elapsed_seconds"))
        phase=fmt(result.get("phase_elapsed_seconds"))
        if actual:
            lines.append(f"เวลาคลิปนี้: {actual} นับจากเริ่มเรนเดอร์จริง")
        if phase:
            lines.append(f"เวลาของขั้นนี้: {phase} ณ รายงานล่าสุด")
        if not actual:
            lines.append("ตัวเรนเดอร์ยังไม่รายงานเวลาเริ่มทั้งคลิป")
    prev=result.get("last_completed")
    if isinstance(prev,dict) and isinstance(prev.get("clip"),str):
        elapsed=fmt(prev.get("seconds"))
        if elapsed:
            lines.append(f"คลิปที่เสร็จล่าสุด: {prev['clip']} • ใช้จริง {elapsed}")
    return "\n".join(lines)


RENDER_STATES={"running","queued","idle"}
RENDER_PHASES={"processing","loading","video_decode","sampling","relay_decode"}


def render_snapshot_read(root):
    p=Path(root)/"progress/colab_l4.render_observation.json"
    try:
        with p.open("rb") as f:
            body=f.read(6145)
        if len(body)>6144:return {}
        snapshot=json.loads(body)
    except (OSError,ValueError,UnicodeError):
        return {}
    if not isinstance(snapshot,dict) or snapshot.get("session")!=NAME:
        return {}
    normalized=render_snapshot_merge({},snapshot,snapshot.get("observed_at"))
    return normalized or {}


def render_snapshot_merge(previous,sample,at):
    """Keep a verified renderer fact through lost access/window restarts."""
    if not isinstance(sample,dict) or sample.get("l4_verified") is not True or sample.get("status") not in RENDER_STATES:
        return previous
    if type(at) not in (float,int) or not 0<at<float("inf") or at<previous.get("observed_at",0):
        return previous
    fresh={"session":NAME,"l4_verified":True,"observed_at":at,"status":sample["status"]}
    def clip(v):
        return v if isinstance(v,str) and 0<len(v)<=150 and v.isprintable() and "/" not in v and "\\" not in v else None
    def seconds(v):
        return v if type(v) is int and 0<=v<2_000_000 else None
    name=clip(sample.get("clip"))
    if name:fresh["clip"]=name
    if sample.get("phase") in RENDER_PHASES:fresh["phase"]=sample["phase"]
    for key in ("phase_elapsed_seconds","job_elapsed_seconds"):
        value=seconds(sample.get(key))
        if value is not None:fresh[key]=value
    progress=sample.get("progress")
    if isinstance(progress,dict) and all(type(progress.get(k)) is int for k in ("percent","value","max")):
        p,v,m=progress["percent"],progress["value"],progress["max"]
        if 0<=p<=100 and 0<=v<=m and m>0 and abs(p-v*100/m)<=1:
            fresh["progress"]={"percent":p,"value":v,"max":m}
    last=sample.get("last_completed")
    if isinstance(last,dict) and clip(last.get("clip")) and seconds(last.get("seconds")) is not None:
        fresh["last_completed"]={"clip":last["clip"],"seconds":last["seconds"]}
    elif previous.get("last_completed"):
        fresh["last_completed"]=previous["last_completed"]
    return fresh


def render_snapshot_write(root,snapshot):
    p=Path(root)/"progress/colab_l4.render_observation.json"
    if not snapshot or not p.parent.is_dir():
        return
    temp=p.with_name(p.name+"."+uuid.uuid4().hex+".tmp")
    try:
        existing=render_snapshot_read(root)
        if existing.get("observed_at",0)>snapshot["observed_at"]:return
        temp.write_text(json.dumps(snapshot,ensure_ascii=False),encoding="utf-8")
        os.replace(temp,p)
    except OSError:
        pass
    finally:
        try:temp.unlink()
        except OSError:pass


def render_presentation(sample,snapshot):
    """Return live display, verified historical text, elapsed note and live-only bar."""
    state=sample.get("status")
    if sample.get("l4_verified") is True and state in RENDER_STATES:
        fresh={**sample}
        if "last_completed" not in fresh and snapshot.get("last_completed"):
            fresh["last_completed"]=snapshot["last_completed"]
        status,percentage=render_display(fresh)
        return status,"",render_clock_display(fresh),percentage
    status="ยังอ่านสถานะสดจาก Colab ไม่ได้ • ไม่ทราบว่ากำลังรันหรือไม่"
    if state=="pending":status="กำลังอ่านสถานะสดจาก Colab"
    if not snapshot:return status,"ยังไม่มีสถานะเรนเดอร์ที่ยืนยันไว้","",None
    previous,_=render_display(snapshot)
    at=time.strftime("%H:%M:%S",time.localtime(snapshot["observed_at"]))
    stale=f"ค่าที่เห็นล่าสุด {at}  •  {previous}  (ไม่ใช่สถานะสด)"
    history=render_clock_display(snapshot)
    if snapshot.get("status")=="running" and history:
        history="ข้อมูลเวลาที่บันทึกไว้:\n"+history
    return status,stale,history,None


def render_header_text(sample, snapshot):
    state=sample.get("status")
    verified=sample.get("l4_verified") is True
    if verified and state=="idle":
        return ""
    observed=sample if verified else snapshot
    if observed.get("status") not in {"running","queued"}:
        return ""
    status,stale,clock,_=render_presentation(sample,snapshot)
    if not verified:
        return stale
    elapsed=clock.splitlines()[0] if clock else ""
    return f"{status}   •   {elapsed}" if elapsed else status


def continue_render_watch(snapshot, now):
    stamp=snapshot.get("observed_at",0)
    return (snapshot.get("l4_verified") is True
            and snapshot.get("status") in {"running","queued"}
            and type(stamp) in (int,float) and 0<=now-stamp<=180)


def drive_display(current, previous=None):
    label={"not_mounted":"ยังไม่เชื่อมใน L4 นี้",
           "mounted":"เชื่อมแล้ว • ยังไม่พบโฟลเดอร์ Colab/Models",
           "models_found":"เชื่อมแล้ว • พบโฟลเดอร์ Colab/Models"}
    if current in label:return "Google Drive: "+label[current]
    if previous in label:return "Google Drive: อ่านสดไม่ได้ • ครั้งล่าสุด "+label[previous]
    return "Google Drive: ยังไม่ยืนยัน"

def render_listener_pid(output, port=8188):
    """Return the single owner of the local Comfy listener, not any Python process."""
    match=set()
    for line in output.splitlines():
        columns=line.split()
        if len(columns)<5 or columns[0]!="LISTEN" or columns[3] not in {
            f"127.0.0.1:{port}", f"[::1]:{port}", f"0.0.0.0:{port}", f"*:{port}"
        }:
            continue
        match.update(int(x) for x in re.findall(r'\bpid=(\d+)',line))
    return next(iter(match)) if len(match)==1 else None


def active_comfy_log(base, listening):
    """Follow the live server's stdout, restricted to the existing Colab project."""
    base=Path(base).resolve()
    pid=render_listener_pid(listening)
    if pid is None:
        # Existing renderer launchers that cannot expose a listener PID use the known location.
        return base/"minimax_comfy_setup.log" if not listening.strip() else None
    proc=Path("/proc")/str(pid)
    try:
        if (proc/"cwd").resolve() != base/"ComfyUI":
            return None
        cmd=(proc/"cmdline").read_bytes().split(b"\0")
        if not any(x.rsplit(b"/",1)[-1]==b"main.py" for x in cmd):
            return None
        for fd in ("1","2"):
            target=(proc/"fd"/fd).resolve()
            if target.is_relative_to(base) and target.suffix==".log" and target.is_file():
                return target
    except OSError:
        pass
    return None


def inspect_render(runner=invoke):
    """Read existing ComfyUI on the named L4 through official CLI only."""
    remote="\n".join(inspect.getsource(fn) for fn in (render_clip_names,render_graph_tools,render_sample,render_job_seconds,render_last_completion,render_listener_pid,active_comfy_log))+r"""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path
result={"status":"unavailable"}
try:
    gpu=subprocess.check_output(["nvidia-smi","--query-gpu=name","--format=csv,noheader"],text=True,timeout=3)
    if gpu.strip()!="NVIDIA L4":
        raise ValueError("not the expected single L4")
    result["l4_verified"]=True
    drive="/content/drive"
    mounted=os.path.ismount(drive)
    result["drive_status"]="models_found" if mounted and Path(drive,"MyDrive","Colab","Models").is_dir() else "mounted" if mounted else "not_mounted"
    def get(path):
        with urllib.request.urlopen("http://127.0.0.1:8188"+path,timeout=3) as f:
            return json.load(f)
    def queue():
        return get("/queue")
    before=queue()
    log=""
    if before.get("queue_running"):
        # Read the active server's actual log. Alternate launchers use different filenames.
        try:
            owners=subprocess.run(["ss","-H","-ltnp","sport = :8188"],capture_output=True,text=True,timeout=2).stdout
        except (OSError,subprocess.SubprocessError):
            owners=""
        path=active_comfy_log("/content/colab_studio",owners)
        if path is not None:
            try:
                with path.open("rb") as stream:
                    stream.seek(max(0,path.stat().st_size-65536))
                    log=stream.read(65536).decode("utf-8",errors="replace")
            except OSError:
                pass
    result.update(render_sample(before,queue(),log))
    if result.get("status")=="running" and before["queue_running"] and before["queue_running"][0][1]==result["prompt_id"]:
        try:
            actual=render_job_seconds(get("/api/jobs/"+result["prompt_id"]),result["prompt_id"],time.time_ns()//1000000)
            if actual is not None:
                result["job_elapsed_seconds"]=actual
        except (OSError,ValueError):
            pass
    try:
        last=render_last_completion(get("/history?max_items=1"))
        if last:
            result["last_completed"]=last
    except (OSError,ValueError):
        pass
except (OSError,ValueError,subprocess.SubprocessError):
    pass
print("AIICLONE_RENDER="+json.dumps(result,ensure_ascii=True))
"""
    value=runner(["exec","-s",NAME,"--timeout","12"],timeout=19,stdin=remote)
    if value.get("ok"):
        lines=[line.partition("=")[2] for line in value.get("text","").splitlines()
               if line.startswith("AIICLONE_RENDER=")]
        if len(lines)==1 and len(lines[0])<2048:
            try:
                data=json.loads(lines[0])
                if isinstance(data,dict) and data.get("status") in {"running","idle","queued","unavailable"}:
                    return data
            except ValueError:
                pass
    return {"status":"unavailable","error":value.get("error","renderer_unavailable")}


COMPANY_ACCOUNT=os.environ.get("STUDIO_HUB_COLAB_ACCOUNT", "").strip().lower()

def company_profile(local):
    if not COMPANY_ACCOUNT:
        return None
    for root in (Path(local)/"TidMunStudio/SnapGenChromeProfile",Path(local)/"Google/Chrome/User Data"):
        try:
            cache=json.loads((root/"Local State").read_text("utf8"))["profile"]["info_cache"]
        except (OSError,ValueError,KeyError,TypeError):continue
        for key,meta in cache.items():
            if not re.fullmatch(r"Default|Profile [0-9]+",key):continue
            if meta.get("user_name","").lower()!=COMPANY_ACCOUNT:continue
            try:
                accounts=json.loads((root/key/"Preferences").read_text("utf8")).get("account_info",[])
            except (OSError,ValueError):continue
            if any(a.get("email","").lower()==COMPANY_ACCOUNT for a in accounts):
                return root,key
    return None


def _drive_step(url, texts, buttons, has_form=False):
    """Recognize only the company's repeat sign-in, never a new grant."""
    from urllib.parse import urlsplit,parse_qs
    u=urlsplit(url)
    if u.scheme!="https" or has_form:return ""
    if u.netloc=="colab.research.google.com" and u.path=="/tun/m/authorize-for-drive-credentials-ephem":
        return "done" if "Please close this tab / window." in texts else ""
    if u.netloc!="accounts.google.com":return ""
    client="947318989803-rvmefmc9rok273go8589cmo21dkvjb2q.apps.googleusercontent.com"
    if parse_qs(u.query).get("client_id")!=[client]:return ""
    emails=set(re.findall(r"[\w.+-]+@[\w.-]+"," ".join(texts).lower()))
    if emails!={COMPANY_ACCOUNT}:return ""
    if buttons.count("ดำเนินการต่อ")!=1 or "ยกเลิก" not in buttons:return ""
    if u.path=="/signin/oauth/id" and "คุณกำลังลงชื่อเข้าใช้ Google Drive for desktop อีกครั้ง" in texts:
        return "signin"
    if (u.path=="/signin/oauth/v3/consent" and
            "Google Drive for desktop ต้องการเข้าถึงบัญชี Google ของคุณ" in texts and
            "Google Drive for desktop มีสิทธิ์เข้าถึงบางส่วนอยู่แล้ว" in texts and "9 บริการ" in buttons):
        return "existing"
    return ""


def _chrome_windows():
    from pywinauto import Desktop
    return {w.handle:w for w in Desktop(backend="uia").windows(class_name="Chrome_WidgetWin_1",visible_only=True)}


def _follow_drive(before,approval):
    """Only inspect the dedicated new Chrome window, no keyboard or global clicks."""
    import time
    until=time.monotonic()+40
    window=None
    seen=set()
    while time.monotonic()<until and not approval.wait(.65):
        windows=_chrome_windows()
        new=set(windows)-before
        if len(new)>1:return
        if not new:continue
        if window is None:window=next(iter(new))
        if window not in new:return
        docs=windows[window].descendants(control_type="Document")
        if len(docs)!=1:continue
        doc=docs[0]
        url=doc.iface_value.CurrentValue
        controls=doc.descendants()
        labels=[c.window_text() for c in controls]
        buttons=[c for c in controls if c.element_info.control_type=="Button"]
        form=any(c.element_info.control_type in ("CheckBox","Edit","RadioButton") for c in controls)
        step=_drive_step(url,labels,[c.window_text() for c in buttons],form)
        if step=="done":
            approval.set()
            return
        if not step or step in seen:continue
        if step=="existing" and "signin" not in seen:return
        if doc.iface_value.CurrentValue!=url:return
        target=next(c for c in buttons if c.window_text()=="ดำเนินการต่อ")
        if target.is_enabled() and target.is_visible():
            target.iface_invoke.Invoke()
            seen.add(step)


def company_mount(notify,approval):
    from urllib.parse import urlsplit
    profile=company_profile(os.environ["LOCALAPPDATA"])
    chrome=next((Path(x)/"Google/Chrome/Application/chrome.exe" for x in
        (os.environ.get("ProgramFiles",""),os.environ.get("LOCALAPPDATA",""),os.environ.get("ProgramFiles(x86)",""))
        if x and (Path(x)/"Google/Chrome/Application/chrome.exe").is_file()),None)
    if not profile or not chrome:return "ไม่พบโปรไฟล์ Chrome บริษัท"
    who=invoke(["whoami"],on_keyring_prompt=NativeConnectAuth().on_notice)
    if not who["ok"] or COMPANY_ACCOUNT not in re.findall(r"[\w.+-]+@[\w.-]+",who["text"].lower()):
        return "บัญชี Colab ไม่ตรงกับบัญชีบริษัท"
    info=inspect_account(include_usage=False)
    if not any(x["name"]==NAME and x["gpu"]=="L4" for x in info.get("sessions") or []):
        return "ไม่พบ L4 ของ Studio"
    sample=inspect_render()
    if not sample.get("l4_verified"):return "ยังตรวจ L4 ไม่ได้"
    if sample.get("drive_status") in {"mounted","models_found"}:return "Drive บริษัทพร้อมใช้"
    if sample.get("drive_status")!="not_mounted":return "ยังยืนยัน Drive ไม่ได้"
    cmd=["wsl.exe","-d",DISTRO,"--exec","/usr/bin/setsid","--wait","/usr/bin/timeout","240","/usr/bin/env","BROWSER=/bin/false","NO_COLOR=1",CLI,"drivemount","-s",NAME]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
        asked=False
        auth=NativeConnectAuth()
        for raw in proc.stdout:
            line=raw.decode("utf8","replace").strip()
            if KEYRING_NOTICE.search(line):auth.on_notice(proc)
            if "Google Drive Authorization needed" in line:asked=True
            if asked and line.startswith("https://"):
                if urlsplit(line).scheme!="https" or urlsplit(line).netloc not in {"accounts.google.com","colab.research.google.com"}:
                    proc.terminate()
                    return "ลิงก์ไม่ตรงกับ Google"
                root,key=profile
                try:before=set(_chrome_windows())
                except Exception:before=None
                subprocess.Popen([str(chrome),f"--user-data-dir={root}",f"--profile-directory={key}","--new-window",line])
                if before is not None:
                    try:_follow_drive(before,approval)
                    except Exception:pass
                if not approval.is_set():
                    notify()
                    if not approval.wait(140):
                        proc.stdin.close()
                        proc.terminate()
                        return "หมดเวลารอ Google • ยังไม่ยืนยัน Drive"
                proc.stdin.write(b"\n");proc.stdin.flush()
                asked=False
        if proc.wait()!=0:return "เชื่อม Drive ไม่สำเร็จ"
    check=invoke(["exec","-s",NAME,"--timeout","15"],timeout=22,stdin="import os; print('DRIVE_READY' if os.path.isdir('/content/drive/MyDrive') else 'NO_DRIVE')\n")
    return "Drive บริษัทพร้อมใช้" if check["ok"] and "DRIVE_READY" in check["text"] else "ยังยืนยัน Drive ไม่ได้"


def local_render_info(folder,now):
    logs=sorted(Path(folder).glob("optix*full.log"),key=lambda f:f.stat().st_mtime,reverse=True)
    for path in logs:
        if not re.fullmatch(r"optix\d+full.log",path.name):continue
        age=max(0,now-path.stat().st_mtime)
        if age>86400:continue
        raw=path.read_text(encoding="utf8",errors="replace")
        source=re.search(r'Read blend: "([^"]+\.blend)"',raw)
        spec=re.search(r"^RENDER (\d+) (\d+) (\d+) OPTIX",raw,re.M)
        if not source or not spec:continue
        start,end,samples=map(int,spec.groups())
        total=(end-start)//2+1
        rows=re.findall(r"^(?:(\d+):)?(\d+):(\d+\.\d+).*Saved: .*[/\\]f(\d+)\.png",raw,re.M)
        stamps={int(f):int(h or 0)*3600+int(m)*60+float(t) for h,m,t,f in rows if start<=int(f)<=end and (int(f)-start)%2==0}
        count=len(stamps)
        elapsed=list(stamps.values())
        eta="กำลังจับเวลา"
        if count>=6:
            window=elapsed[-61:]
            seconds=(window[-1]-window[0])/(len(window)-1)*(total-count)
            eta=f"เหลือประมาณ {max(1,round(seconds/60)):,} นาที  •  {seconds/max(1,total-count):.1f} วิ/เฟรม"
        if age>90:eta=f"ยังไม่มีเฟรมใหม่ {int(age//60)} นาที"
        if "Traceback" in raw or "Error: " in raw:eta="พบข้อผิดพลาด · ตรวจบันทึก"
        elif count==total:eta="ครบทุกเฟรม • ตรวจขั้นตอน Topaz"
        name=source[1].replace(chr(92),"/").split("/")[-1]
        return name,count,total,eta,samples
    return None


class Panel:
    """Explicit gestures control hardware; active tab only reads render telemetry."""

    def __init__(self,owner,notebook):
        import tkinter as tk
        from tkinter import ttk
        self.owner=owner;self.root=owner.root;self.future=None;self.review=None;self.last=None;self.uncertain=False
        self.verified_l4_name="";self.allocation_phase="";self.status_text=tk.StringVar(value="ยังไม่ยืนยันสถานะ L4")
        self.connect_auth=None
        self.drive_text=tk.StringVar(value="Google Drive: ยังไม่ยืนยัน")
        self.last_drive_status=None
        self.local_session=LocalUbuntuSession()
        self.frame=ttk.Frame(notebook,padding=8);notebook.add(self.frame,text="Colab L4")
        title_row=ttk.Frame(self.frame);title_row.pack(fill="x")
        self.title_row=title_row
        self.notebook=notebook;self.render_future=None;self.render_next=0
        self.render_auth_paused=False;self.render_auth_pause_at=0;self.render_local_check=0;self.render_shared_check=0
        self.render_status=tk.StringVar(value="")
        self.render_stale=tk.StringVar(value="")
        self.render_snapshot=render_snapshot_read(self.root)
        self.render_percent=tk.IntVar(value=0)
        self.credit_future=None;self.credit_next=0;self.credit_seen_sample=0
        self.credit_watch=tk.StringVar(value="รอบตรวจเครดิต: รอเวลายืนยัน L4")
        self.render_clock=tk.StringVar(value="")
        ttk.Label(title_row,text="Colab L4 Workstation",font=("Tahoma",12,"bold")).pack(side="left")
        if hasattr(owner,"colab_credit_text"):
            owner.colab_credit_refresh=ttk.Button(title_row,text="อัปเดตยอด",command=self.check_balance)
            owner.colab_credit_refresh.pack(side="right",padx=(6,0))
            ttk.Label(title_row,textvariable=owner.colab_credit_text,font=("Tahoma",10,"bold")).pack(side="right",padx=(6,0))
            ttk.Label(self.frame,textvariable=owner.colab_credit_stamp,style="Sub.TLabel").pack(anchor="e",pady=(0,1))
        controls=ttk.Frame(self.frame);controls.pack(fill="x",pady=(6,3))
        self.connect=ttk.Button(controls,text="Connect L4",command=self.verify)
        self.connect.pack(side="left",padx=(0,6))
        self.retry_cancel=threading.Event()
        self.frame.bind("<Destroy>",lambda e:self.retry_cancel.set(),add="+")
        self.new=ttk.Button(controls,text="เช่า L4 อัตโนมัติ",command=self.allocate)
        self.new.pack(side="left",padx=(0,6))
        self.release=ttk.Button(controls,text="คืน L4",command=self.release_owned,state="disabled")
        self.release.pack(side="left")
        self.drive_confirm=threading.Event()
        self.drive_notice=threading.Event()
        self.mount_future=None
        self.auto_drive_pending=False
        self.mount_btn=ttk.Button(controls,text="Drive บริษัท",command=self.mount_company)
        self.mount_btn.pack(side="left",padx=5)
        self.tools_toggle=ttk.Button(controls,text="Tools",command=self.toggle_tools)
        self.tools_toggle.pack(side="right")
        import tempfile
        self.job_folder=tempfile.gettempdir()
        self.job_card=tk.Frame(self.frame,bg="#ffffff",padx=13,pady=8)
        self.job_card.pack(fill="x",pady=(6,3))
        self.job_card.columnconfigure(0,weight=1)
        self.job_name=tk.Label(self.job_card,bg="white",fg="#152f49",font=("Tahoma",12,"bold"),anchor="w")
        self.job_name.grid(row=0,column=0,sticky="ew")
        self.job_pct=tk.Label(self.job_card,bg="white",fg="#087761",font=("Tahoma",17,"bold"))
        self.job_pct.grid(row=0,column=1)
        self.job_bar=tk.Canvas(self.job_card,height=8,bg="#e2ebe9",highlightthickness=0,width=1)
        self.job_bar.grid(row=1,column=0,columnspan=2,sticky="ew",pady=5)
        self.job_info=tk.Label(self.job_card,bg="white",fg="#385169",font=("Tahoma",10),anchor="w")
        self.job_info.grid(row=2,column=0,columnspan=2,sticky="ew")
        self.frame.after(150,self.paint_local_job)
        self.cloud_summary=tk.StringVar(value="L4  •  กำลังตรวจสถานะ")
        ttk.Label(self.frame,textvariable=self.cloud_summary,wraplength=665,font=("Tahoma",10,"bold")).pack(anchor="w",pady=3)
        self.render_card=ttk.Frame(self.frame)
        self.render_bar=ttk.Progressbar(self.render_card,variable=self.render_percent,maximum=100,length=310)
        self.render_anchor=ttk.Label(self.render_card,textvariable=self.render_clock)
        self.render_anchor.pack()
        self.show_render({"status":"pending"})
        tools_box=ttk.LabelFrame(self.frame,text=" เครื่องมือบน L4 เดียวกัน ",padding=(8,5))
        self.tools_box=tools_box
        self.pipeline_hint=ttk.Label(tools_box,text="เจนวิดีโอ → ถอดโมชั่น → iClone",font=("Tahoma",10,"bold"))
        self.pipeline_hint.pack(anchor="w",pady=(0,5))
        tools_grid=ttk.Frame(tools_box);tools_grid.pack(fill="x")
        self.catalogue=tool_catalogue(self.root);self.live_tools=set();self.recent_tools=set()
        self.tool_rows={}
        for column in range(2):
            tools_grid.columnconfigure(column,weight=1,uniform="pipeline_tools")
        for index,item in enumerate(self.catalogue):
            cell=ttk.Frame(tools_grid)
            cell.grid(row=index//2,column=index%2,sticky="nsew",padx=(0,8),pady=(0,5))
            name=ttk.Label(cell,text=item["label"],font=("Tahoma",9,"bold"),wraplength=347)
            name.pack(anchor="w")
            status=tk.StringVar(value="")
            ttk.Label(cell,textvariable=status,style="Sub.TLabel",wraplength=347).pack(anchor="w")
            self.tool_rows[item["id"]]=(name,status)
        self.paint_tools()

        self.details_toggle=ttk.Button(self.frame,text="▸ รายละเอียดการเชื่อมต่อ",command=self.toggle_details)
        self.details_toggle.pack(anchor="w",pady=(1,3))
        self.details=ttk.Frame(self.frame)
        for var in (self.status_text,self.drive_text,self.render_status,self.render_stale,self.render_clock,self.credit_watch):
            ttk.Label(self.details,textvariable=var,style="Sub.TLabel",wraplength=670).pack(anchor="w")
        diag=ttk.Frame(self.details);diag.pack(fill="x",pady=(0,4))
        self.check=ttk.Button(diag,text="ตรวจสถานะบัญชี",command=self.inspect);self.check.pack(side="left",padx=(0,4))
        self.choice=tk.StringVar()
        self.sessions=ttk.Combobox(diag,textvariable=self.choice,values=[],state="readonly",width=19)
        self.sessions.pack(side="left",padx=4)
        self.sessions.bind("<<ComboboxSelected>>",lambda e:self.buttons())
        # Keep the reviewed source backend; the plan selector is not a normal
        # Connect action and must not compete with the tools listing.
        self.load=ttk.Button(diag,text="โหลดแผนที่ AI ตรวจแล้ว",command=self.load_review)
        self.text=owner.text_widget(self.details)
        self.runtime_verified=False
        self.write("Connect ตรวจสอบเครื่องเดิมเท่านั้น ไม่ขอเครื่องใหม่\n"
                   "รายการแสดงเครื่องมือร่วมกัน ไม่ต้องเลือกโหมด ไม่เริ่มรัน ไม่ติดตั้งโมเดล และไม่ขอสิทธิ์ Drive\n"
                   "การเช่าหรือคืน L4 ต้องยืนยันก่อน"
                   + ("\nมีคำขอเดิมรอตรวจผล — กด Connect เพื่อตรวจบัญชี" if (Path(self.root)/"progress/colab_l4.allocation.lock").exists() else ""))
        self.buttons()
    def write(self,value):self.owner.put(self.text,value)
    def paint_tools(self):
        for item in self.catalogue:
            _,status=self.tool_rows[item["id"]]
            status.set(catalogue_status(item,self.live_tools,self.recent_tools))
    def mount_company(self):
        self.auto_drive_pending=False
        if self.mount_future is not None:
            if self.drive_notice.is_set():
                self.drive_confirm.set()
                self.mount_btn.configure(state="disabled",text="กำลังตรวจ Drive")
            return
        self.drive_notice.clear();self.drive_confirm.clear()
        self.mount_btn.configure(state="disabled",text="กำลังเชื่อม Drive")
        self.mount_future=self.owner.pool.submit(company_mount,self.drive_notice.set,self.drive_confirm)
        self.buttons()
        self.frame.after(300,self.watch_company)
    def watch_company(self):
        if self.mount_future.done():
            try:msg=self.mount_future.result()
            except Exception:msg="ตรวจ Drive ไม่สำเร็จ"
            self.mount_future=None
            self.buttons()
            self.mount_btn.configure(state="normal",text=msg)
            self.drive_text.set(msg)
            self.render_next=0
            return
        if self.drive_notice.is_set() and not self.drive_confirm.is_set():
            self.mount_btn.configure(state="normal",text="อนุญาตแล้ว • ตรวจ Drive")
        self.frame.after(500,self.watch_company)

    def paint_local_job(self):
        try:
            path=Path(self.job_folder)/"studio_l4_status.json"
            data=local_render_info(self.job_folder,time.time())
            if data and data[3].startswith("ยังไม่มีเฟรมใหม่"):data=None
            try:
                job=json.loads(path.read_text(encoding="utf8"))
                age=time.time()-float(job["updated"])
                count,total=int(job["count"]),int(job["total"])
                done=job["phase"]=="เสร็จแล้ว" and count==total
                if not (done and data) and 0<=count<=total and total>0 and -30<=age<(86400 if done else 90):
                    title=f"L4  •  {job['name']}  ·  {job['model']}"
                    info=f"{job['phase']}  •  {count:,} / {total:,} เฟรม"
                    if done and job['elapsed'] and not job['model'].startswith("OptiX"):
                        info+=f"  •  {int(job['elapsed'])} วินาที"
                    if not done:info+=f"  •  อัปเดต {max(0,int(age))} วิที่แล้ว"
                    self.job_name.configure(text=title)
                    self.job_info.configure(text=info)
                    self.job_pct.configure(text="100%" if done else (f"{100*count//total}%" if 0<count<total else "…"))
                    self.job_bar.delete("all")
                    if count:self.job_bar.create_rectangle(0,0,self.job_bar.winfo_width()*count/total,8,fill="#0c997c",width=0)
                    self.frame.after(3000,self.paint_local_job)
                    return
            except (OSError,ValueError,KeyError,TypeError):
                pass
            if data:
                name,count,total,eta,samples=data
                self.job_name.configure(text=name)
                self.job_pct.configure(text=f"{100*count//total}%")
                self.job_info.configure(text=f"เครื่องนี้  •  OptiX {samples}  •  {count:,} / {total:,} เฟรม     {eta}")
                self.job_bar.delete("all")
                self.job_bar.create_rectangle(0,0,self.job_bar.winfo_width()*count/total,8,fill="#0c997c",width=0)
            else:
                self.job_name.configure(text="ยังไม่มีข้อมูลสดจากงานเรนเดอร์หรือขยายภาพ")
                self.job_info.configure(text="")
                self.job_pct.configure(text="")
                self.job_bar.delete("all")
        except OSError:
            self.job_info.configure(text="กำลังอ่านบันทึกใหม่")
        self.frame.after(3000,self.paint_local_job)

    def show_render(self,sample):
        status,stale,clock,pct=render_presentation(sample,self.render_snapshot)
        if hasattr(self,"cloud_summary"):
            state=sample.get("status")
            msg={"idle":"คิววิดีโอว่าง","queued":"รอคิว","pending":"กำลังตรวจสถานะ"}.get(state,"ยังอ่านคิววิดีโอไม่ได้")
            if state=="running":
                msg=sample.get("clip") or "กำลังสร้างวิดีโอ"
                if pct is not None:
                    msg+=f"  •  {pct}% ของขั้นนี้"
                    elapsed=sample.get("phase_elapsed_seconds")
                    if elapsed and 0<pct<100:msg+=f"  •  เหลือประมาณ {max(1,round(elapsed*(100-pct)/pct/60))} นาทีในขั้นนี้"
            self.cloud_summary.set("คิวสร้างวิดีโอ L4  •  "+msg)
        self.render_status.set(status)
        update_header=getattr(self.owner,"update_colab_render_header",None)
        if update_header is not None:
            update_header(render_header_text(sample,self.render_snapshot))
        self.render_stale.set(stale)
        self.render_clock.set(clock)
        if pct is None:
            self.render_bar.pack_forget()
        else:
            self.render_percent.set(pct)
            self.render_bar.pack(anchor="w",pady=(1,3),before=self.render_anchor)
    def toggle_tools(self):
        if self.tools_box.winfo_manager():
            self.tools_box.pack_forget()
            self.tools_toggle.configure(text="Tools")
        else:
            self.tools_box.pack(fill="x",pady=(1,4),before=self.details_toggle)
            self.tools_toggle.configure(text="Tools ▾")
    def toggle_details(self):
        if self.details.winfo_manager():
            self.details.pack_forget()
            self.details_toggle.configure(text="▸ รายละเอียดการเชื่อมต่อ")
        else:
            self.details.pack(fill="both",expand=True)
            self.details_toggle.configure(text="▾ ซ่อนรายละเอียดการเชื่อมต่อ")
    def can_allocate(self):
        return not self.uncertain and not (Path(self.root)/"progress/colab_l4.allocation.lock").exists()
    def buttons(self):
        busy=self.future is not None or getattr(self,"mount_future",None) is not None
        self.check.configure(state="disabled" if busy else "normal")
        if getattr(self.owner,"colab_credit_refresh",None) is not None:
            self.owner.colab_credit_refresh.configure(state="disabled" if busy else "normal")
        self.load.configure(state="disabled" if busy else "normal")
        self.paint_connect()
        self.connect.configure(state="disabled" if busy else "normal")
        retrying=busy and self.pending=="request_l4"
        self.new.configure(text="หยุดลองซ้ำ" if retrying else "เช่า L4 อัตโนมัติ",
            command=self.retry_cancel.set if retrying else self.allocate,
            state="normal" if retrying or (not busy and self.can_allocate()) else "disabled")
        self.release.configure(state="normal" if not busy and NAME in self.sessions.cget("values") and not (Path(self.root)/"progress/colab_l4.allocation.lock").exists() else "disabled")
    def paint_connect(self):
        pending=self.pending if self.future is not None else ""
        verified=bool(self.choice.get() and self.choice.get()==getattr(self,"verified_l4_name",""))
        self.connect.configure(text=connect_label(pending,getattr(self,"allocation_phase",""),verified))

    def allocate_with_progress(self,root,confirmed):
        self.allocation_phase=""
        def runner(args,**kw):
            action=args[0]
            if action=="new":self.allocation_phase="allocating"
            elif action=="stop":self.allocation_phase="returning_wrong"
            elif self.allocation_phase=="allocating" and action=="sessions":self.allocation_phase="checking_inventory"
            elif self.allocation_phase in ("checking_inventory","verifying_gpu") and action not in ("version","sessions","usage"):
                self.allocation_phase="verifying_gpu"
            return invoke(args,**kw)
        return request_l4(root,None,confirmed,runner,allocation_only=True,automatic=True,retry_event=self.retry_cancel)

    def start(self,action,fn,*args):
        if self.future is not None:return
        try:self.local_session.start()
        except OSError:
            self.write("Cannot start local Ubuntu session. No cloud request sent.");return
        self.pending=action;self.started_at=time.monotonic();self.elapsed_shown=-1;self.allocation_phase=""
        self.render_auth_paused=False
        auth=getattr(self,"connect_auth",None)
        if auth is not None and action in {"connect_account","verify_l4"}:
            original=fn
            fn=lambda *values:original(*values,runner=auth)
        self.future=self.owner.pool.submit(observed,self.root,action,fn,*args)
        self.buttons();self.show_pending()
    def show_pending(self):
        elapsed=int(time.monotonic()-self.started_at)
        tick=(elapsed,getattr(self,"allocation_phase",""))
        if tick==self.elapsed_shown:return
        self.elapsed_shown=tick
        self.paint_connect()
        label={"inspect_account":"กำลังตรวจบัญชี Colab",
               "connect_account":"กำลังตรวจว่ามี L4 ให้ต่ออยู่ไหม", "inspect_balance":"กำลังอ่านเครดิต Colab",
               "request_l4":"ยืนยันใช้เครดิตแล้ว: กำลังตรวจบัญชีและขอ L4 หนึ่งเครื่อง",
               "release_l4":"กำลังคืน L4 และตรวจว่าถูกนำออกจากบัญชีแล้ว",
               "verify_l4":"กำลังตรวจการ์ดจริงของเซสชันเดิม"}.get(self.pending,self.pending)
        if self.pending=="request_l4":label=connect_label(self.pending,self.allocation_phase)
        self.status_text.set(f"{label} ({elapsed} วินาที)")
        self.write(f"{label} ({elapsed} วินาที)\nยังไม่โหลดโมเดลหรือสร้างวิดีโอ")
    def inspect(self):self.start("inspect_account",inspect_account)
    def check_balance(self):self.start("inspect_balance",inspect_balance)
    def verify(self):
        name=self.choice.get()
        if self.future is not None:return
        ensure_local_ubuntu_session()
        self.connect_auth=NativeConnectAuth()
        if not name or name not in self.sessions.cget("values"):
            self.start("connect_account",connect_account,self.root);return
        self.start("verify_l4",verify_l4,name)
    def load_review(self):
        from tkinter import filedialog,messagebox
        path=filedialog.askopenfilename(parent=self.owner,title="Select AI-reviewed current Colab source packet",initialdir=str(self.root/"progress"),filetypes=[("JSON","*.json")])
        if not path:return
        try:
            p=Path(path)
            if p.stat().st_size>200000:raise ValueError()
            review=json.loads(p.read_text(encoding="utf-8-sig"));scope=validate_review(self.root,review)
            if self.owner.target()!=(scope["story"],scope["part"]):raise ValueError()
            self.review=review
            self.write("Source packet matches current bytes and selected part.\n"+scope["story"]+" / "+str(scope["part"])+" / "+scope["shot"]+"\nSemantic queue/source review is the reviewer's responsibility. No allocation yet.")
        except (OSError,ValueError,TypeError,KeyError):
            self.review=None;messagebox.showwarning("Colab L4","Current guide, queue, shot or source packet is missing, changed, stale or invalid.",parent=self.owner)
        self.buttons()
    def allocate(self):
        from tkinter import messagebox
        if self.future is not None or not self.can_allocate():return
        if messagebox.askyesno("เช่า L4 อัตโนมัติ","ใช้ L4 เดิมถ้าพบ หรือขอ NVIDIA L4 หนึ่งเครื่องโดยใช้เครดิตจนกว่าจะคืน หากรอบนี้ได้ผิดรุ่นและเครื่องว่าง จะคืนแล้วลองเครื่องทดแทนได้อีกหนึ่งครั้ง หากไม่มีเครื่องจะรอ 30 วินาทีแล้วลองอีกครั้ง รวมไม่เกินสองคำขอ ไม่แตะเครื่องอื่น ไม่โหลดโมเดล ยืนยันหรือไม่?",parent=self.owner):
            self.retry_cancel.clear()
            self.start("request_l4",self.allocate_with_progress,self.root,True)
    def release_owned(self):
        from tkinter import messagebox
        if self.future is not None or NAME not in self.sessions.cget("values"):return
        if messagebox.askyesno("คืน L4","คืนเฉพาะ L4 ที่ Ai-iClone ขอไว้? ข้อมูลชั่วคราวในเครื่อง Colab จะหาย โปรแกรมจะไม่คืนถ้าตรวจไม่พบว่าเครื่องว่าง",parent=self.owner):
            self.start("release_l4",release_idle_l4,self.root,True)
    def poll_render(self):
        if not hasattr(self,"notebook"):
            return
        on_tab=self.notebook.select()==str(self.frame)
        now=time.monotonic()
        if not on_tab and self.render_future is None and now>=getattr(self,"render_shared_check",0):
            self.render_shared_check=now+4
            if hasattr(self,"root"):
                shared=render_snapshot_read(self.root)
                if shared.get("observed_at",0)>getattr(self,"render_snapshot",{}).get("observed_at",0):
                    self.render_snapshot=shared
                    if self.render_auth_paused and shared["observed_at"]>self.render_auth_pause_at:
                        self.render_auth_paused=False
                    self.show_render({"status":"pending"})
        active=on_tab or getattr(self,"auto_drive_pending",False) or continue_render_watch(getattr(self,"render_snapshot",{}),time.time())
        if active and self.render_auth_paused and time.monotonic()>=self.render_local_check:
            self.render_local_check=time.monotonic()+15
            shared=render_snapshot_read(self.root)
            if shared.get("observed_at",0)>self.render_auth_pause_at:
                # Another explicitly authorized reader proved Colab now works.
                # Re-arm from that real local receipt, not periodic unlock tries.
                self.render_snapshot=shared
                self.render_auth_paused=False
                self.render_next=0
                self.show_render({"status":"pending"})
        if self.render_future is not None:
            if not self.render_future.done():
                return
            future=self.render_future;self.render_future=None
            try:sample=future.result()
            except Exception:sample={"status":"unavailable"}
            self.live_tools=set(sample.get("tools") or [])
            last=sample.get("last_completed")
            self.recent_tools=set(last.get("tools") or []) if isinstance(last,dict) else set()
            saved=render_snapshot_read(self.root)
            if saved.get("observed_at",0)>self.render_snapshot.get("observed_at",0):
                self.render_snapshot=saved
            recorded=render_snapshot_merge(self.render_snapshot,sample,time.time())
            if recorded is not self.render_snapshot:
                self.render_snapshot=recorded
                render_snapshot_write(self.root,recorded)
            if sample.get("error") in {"keyring_locked","authentication_or_scope"}:
                self.render_auth_paused=True
                self.render_auth_pause_at=time.time()
            self.paint_tools()
            drive=sample.get("drive_status")
            if (getattr(self,"auto_drive_pending",False) and sample.get("l4_verified")
                    and self.future is None and drive in {"not_mounted","mounted","models_found"}):
                self.auto_drive_pending=False
                if drive=="not_mounted" and self.mount_future is None:
                    self.mount_company()
            self.drive_text.set(drive_display(drive,self.last_drive_status))
            if drive in {"not_mounted","mounted","models_found"}:
                self.last_drive_status=drive
            if sample.get("l4_verified") and self.future is None:
                self.runtime_verified=True
                state=sample.get("status")
                self.status_text.set("พบ NVIDIA L4 • "+{
                    "running":"กำลังรันงาน","queued":"มีงานรอคิว","idle":"คิววิดีโอว่าง"}.get(state,"ยังอ่านคิววิดีโอไม่ได้"))
            elif self.runtime_verified and self.future is None:
                self.status_text.set("เคยยืนยัน NVIDIA L4 • ตอนนี้ยังอ่านตัวเรนเดอร์ไม่ได้")
            self.show_render(sample)
            delay={"running":7,"queued":12,"idle":18,"unavailable":30}.get(sample.get("status"),30)
            self.render_next=time.monotonic()+delay
        if not active:
            self.render_next=0
            return
        if self.future is None and self.credit_future is None and getattr(self,"mount_future",None) is None and not self.render_auth_paused and time.monotonic()>=self.render_next:
            self.render_future=self.owner.pool.submit(inspect_render)
    def poll_credit(self):
        if not hasattr(self,"credit_watch"):
            return
        if self.credit_future is not None and self.credit_future.done():
            f=self.credit_future;self.credit_future=None
            try:data=f.result()
            except Exception:data={"status":"watch_failed"}
            state=data.get("status")
            if (data.get("credit_anchor") and not self.runtime_verified
                    and self.future is None and self.status_text.get()=="ยังไม่ยืนยันสถานะ L4"):
                self.status_text.set("มี L4 ที่เคยตรวจยืนยัน • รอข้อมูลสถานะสด")
            sample=data.get("result") if state=="watch_updated" else data.get("cached")
            if (isinstance(sample,dict) and type(sample.get("checked_at")) in (float,int)
                    and sample["checked_at"]>self.credit_seen_sample and hasattr(self.owner,"update_colab_balance")):
                self.credit_seen_sample=sample["checked_at"]
                self.owner.update_colab_balance(sample)
            if state=="watch_no_verified_anchor":
                self.credit_watch.set("รอบตรวจเครดิต: ยังไม่พบเวลายืนยัน L4 • กดอัปเดตยอดได้")
            elif state=="watch_paused":
                reason=data.get("pause_reason")
                self.credit_watch.set("รอบตรวจเครดิต: พักอัตโนมัติ • "+(
                    "ตรวจบัญชีหรือ Keyring แล้วกดอัปเดตยอด" if reason in {"keyring_locked","authentication_or_scope"}
                    else "เซสชันเปลี่ยนหรือสิ้นสุด"))
            elif state=="watch_failed":
                self.credit_watch.set("รอบตรวจเครดิต: รอบล่าสุดอ่านไม่สำเร็จ • คงยอดที่อ่านจริงครั้งก่อน")
            elif type(data.get("next_check_at")) in (float,int):
                t=time.strftime("%H:%M",time.localtime(data["next_check_at"]))
                self.credit_watch.set(f"รอบตรวจเครดิตครั้งถัดไป {t} • ทุกชั่วโมงจากเวลายืนยัน L4 ไม่ใช่รอบบิล")
            self.credit_next=time.monotonic()+30
        if (self.notebook.select()==str(self.frame) and self.credit_future is None
                and self.render_future is None and self.future is None and time.monotonic()>=self.credit_next):
            self.credit_future=self.owner.pool.submit(read_hourly_credits,self.root)
    def poll(self):
        self.poll_credit()
        self.poll_render()
        if self.future is None:return
        if not self.future.done():
            self.show_pending();return
        future=self.future;self.future=None
        try:result=future.result()
        except Exception:result={"status":"blocked","error":"observer_unavailable"}
        if hasattr(getattr(self,"owner",None),"update_colab_balance") and (self.pending=="inspect_balance" or result.get("compute_units") is not None):
            self.owner.update_colab_balance(result)
            if type(result.get("checked_at")) in (float,int):self.credit_seen_sample=result["checked_at"]
        follow_connect=self.pending=="connect_account"
        names=[]
        if self.pending in ("inspect_account","connect_account"):
            self.last=result
            if result.get("lock_reconciled"):self.uncertain=False
            names=[x["name"] for x in result.get("sessions") or [] if x["name"] and x["gpu"]=="L4" and x["variant"]=="GPU"]
            self.sessions.configure(values=names);self.choice.set(names[0] if len(names)==1 else "")
            if result.get("sessions") is not None and getattr(self,"verified_l4_name","") not in names:
                self.verified_l4_name=""
        if self.pending=="request_l4":
            self.review=None
            # After any attempted allocation, a new request is not available
            # in this window; inspect the provider inventory first.
            self.uncertain=bool(result.get("allocation_lock_retained"))
            self.last=None
            if result.get("gpu_verified") is True and result.get("session"):
                name=result["session"];self.sessions.configure(values=[name]);self.choice.set(name)
        if self.pending in ("request_l4","verify_l4"):
            if result.get("gpu_verified") is True:self.verified_l4_name=str(result.get("session") or self.choice.get())
            else:self.verified_l4_name=""
            self.auto_drive_pending=self.verified_l4_name==NAME and result.get("gpu_verified") is True
            if self.auto_drive_pending:self.render_auth_paused=False
            self.render_next=0
        if self.pending=="release_l4" and result.get("status")=="l4_released":
            self.auto_drive_pending=False
            self.verified_l4_name=""
            self.sessions.configure(values=[]);self.choice.set("");self.last=None;self.uncertain=False
        note="\nคำขอเดิมยังค้าง: กด Connect L4 เพื่อตรวจอีกครั้ง โปรแกรมไม่ขอเครื่องซ้ำเอง." if (Path(self.root)/"progress/colab_l4.allocation.lock").exists() else ""
        messages={"blocked":"ยังเชื่อมต่อไม่ได้","l4_listed":"พบ L4 ในรายการ ยังต้องตรวจการ์ดจริง",
                  "other_session":"พบเซสชันอื่น — ไม่สลับหรือหยุดเอง","no_session":"ไม่พบเซสชันที่ใช้งานอยู่",
                  "l4_verified":"ตรวจการ์ด NVIDIA L4 จริงแล้ว","l4_released":"คืน L4 แล้ว ตรวจว่าเซสชันหายจากบัญชี",
                  "unresolved":"ยังยืนยันผลคำขอไม่ได้ — ห้ามขอซ้ำ","balance_read":"อ่านยอดเครดิตแล้ว"}
        errors={"timeout":"หมดเวลารอผล Colab","keyring_locked":"Keyring ของ Ubuntu ถูกล็อก — เจ้าของบัญชีต้องปลดล็อก Keyring เดิม แล้วกด Connect L4 อีกครั้ง (ไม่สร้าง GPU ใหม่)","authentication_or_scope":"ต้องตรวจสิทธิ์บัญชี Colab",
                "cli_unavailable":"เรียก Colab CLI ไม่ได้","wrong_gpu":"GPU ไม่ใช่ L4",
                "actual_gpu_not_verified":"ยังไม่ยืนยันการ์ดจริง","session_busy_or_unknown":"เซสชันกำลังทำงานหรือไม่ทราบสถานะ",
                "source_review_not_ready":"คู่มือ คิว หรือแผนงานยังไม่ครบ",
                "retry_cancelled":"หยุดลองเช่าแล้ว",
                "wrong_gpu_returned_retry_limit":"คืนเครื่องผิดรุ่นแล้ว ครบสองคำขอ",
                "wrong_gpu_returned_account_not_idle":"คืนเครื่องผิดรุ่นแล้ว แต่ยังเช่าต่อไม่ได้",
                "wrong_gpu_return_unconfirmed":"ยังยืนยันผลการคืนไม่ได้ จึงไม่ขอซ้ำ",
                "wrong_gpu_ownership_unconfirmed":"ยังยืนยันว่าเป็นเครื่องที่คำขอนี้สร้างไม่ได้",
                "wrong_gpu_not_verified_idle":"เครื่องผิดรุ่นไม่ยืนยันว่าว่าง จึงยังไม่คืน",
                "account_not_idle_or_balance_unverified":"ยังมีเครื่องอยู่ หรือยังยืนยันยอดและสถานะบัญชีไม่ได้"}
        head=messages.get(result.get("status"),"ผลตรวจ Colab")
        if result.get("lock_reconciled"):head="เคลียร์คำขอเดิมที่หมดเวลาแล้ว — ยังไม่ได้เปิด L4 ใหม่"
        if result.get("error"):head+=" — "+errors.get(result["error"],result["error"])
        if result.get("gpu_verified") is True:
            head="ต่อ L4 เดิมแล้ว • ตรวจการ์ด NVIDIA L4 แล้ว" if result.get("reused_session") else "ได้เครื่อง L4 แล้ว • ตรวจการ์ด NVIDIA L4 แล้ว"
        if hasattr(self,"status_text") and self.pending!="inspect_balance":self.status_text.set(head)
        self.write(head+"\n\n"+json.dumps(result,ensure_ascii=False,indent=2)+"\n\nยังไม่ได้เริ่มโหลดโมเดล สร้างวิดีโอ หรือ Motion"+note)
        self.buttons()
        if follow_connect and len(names)==1:
            self.start("verify_l4",verify_l4,names[0])
        elif self.pending in {"connect_account","verify_l4"}:
            self.connect_auth=None
            self.render_next=0
