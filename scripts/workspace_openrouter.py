"""Local, user-scoped Windows OpenRouter settings. No automatic network or model calls."""
from __future__ import annotations
import ctypes
from ctypes import wintypes
import json,math,os,re,tempfile
from pathlib import Path
import urllib.request,urllib.error
import tkinter as tk
from tkinter import ttk,messagebox

KEY_URL="https://openrouter.ai/api/v1/key"

def validate_key(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,512}",value.strip()):
        raise ValueError("Invalid API key")
    return value.strip()

def _protect(data,encrypt):
    if os.name!="nt":raise OSError("Windows DPAPI required")
    class Blob(ctypes.Structure):
        _fields_=[("cbData",wintypes.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]
    buf=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    src=Blob(len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte)));out=Blob()
    crypt=ctypes.WinDLL("crypt32",use_last_error=True)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    fn=crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    fn.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    fn.restype=wintypes.BOOL
    try:
        if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(out)):raise OSError("DPAPI failed")
        return ctypes.string_at(out.pbData,out.cbData)
    finally:
        ctypes.memset(buf,0,len(data))
        if out.pbData:
            ctypes.memset(out.pbData,0,out.cbData)
            kernel.LocalFree(ctypes.cast(out.pbData,ctypes.c_void_p))

class KeyStore:
    def __init__(self,path=None):
        self.path=Path(path) if path is not None else Path(os.environ["LOCALAPPDATA"])/"Tidmunz Studio"/"Studio Hub"/"openrouter_key.dpapi"
    def configured(self):return self.path.is_file()
    def save(self,key):
        raw=validate_key(key).encode("ascii");blob=_protect(raw,True)
        if not blob or blob==raw:raise OSError("Credential protection failed")
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,name=tempfile.mkstemp(prefix=".openrouter-",dir=self.path.parent)
        try:
            with os.fdopen(fd,"wb") as f:f.write(blob);f.flush();os.fsync(f.fileno())
            os.replace(name,self.path)
        finally:
            if os.path.exists(name):os.unlink(name)
    def load(self):
        if self.path.stat().st_size>65536:raise OSError("Invalid credential file")
        return validate_key(_protect(self.path.read_bytes(),False).decode("ascii"))
    def clear(self):self.path.unlink(missing_ok=True)

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def check_key(key,opener=None):
    try:key=validate_key(key)
    except ValueError:return {"ok":False,"code":"invalid_format"}
    req=urllib.request.Request(KEY_URL,headers={"Authorization":"Bearer "+key,"Accept":"application/json"},method="GET")
    try:
        with (opener or urllib.request.build_opener(_NoRedirect())).open(req,timeout=8) as res:
            if res.geturl()!=KEY_URL:return {"ok":False,"code":"unexpected_endpoint"}
            raw=res.read(65537)
            if len(raw)>65536:return {"ok":False,"code":"bad_response"}
            data=json.loads(raw).get("data")
            if not isinstance(data,dict) or type(data.get("is_free_tier")) is not bool:return {"ok":False,"code":"bad_response"}
            out={"ok":True,"is_free_tier":data["is_free_tier"]}
            for name in ("limit","limit_remaining","usage"):
                v=data.get(name);out[name]=v if type(v) in (int,float) and math.isfinite(v) else None
            return out
    except urllib.error.HTTPError as e:return {"ok":False,"code":{401:"unauthorized",403:"forbidden",429:"rate_limited"}.get(e.code,"http_error")}
    except (urllib.error.URLError,OSError,TimeoutError):return {"ok":False,"code":"network_error"}
    except (ValueError,TypeError,AttributeError):return {"ok":False,"code":"bad_response"}

class SettingsDialog(tk.Toplevel):
    def __init__(self,owner,store=None):
        super().__init__(owner)
        self.owner=owner;self.store=store or KeyStore();self.future=None;self.timer=None
        self.title("Studio Hub - Settings");self.transient(owner);self.resizable(False,False)
        self.protocol("WM_DELETE_WINDOW",self.close)
        p=ttk.Frame(self,padding=16);p.pack(fill="both",expand=True)
        ttk.Label(p,text="OpenRouter",font=("Tahoma",13,"bold")).pack(anchor="w")
        ttk.Label(p,text="API Key").pack(anchor="w",pady=(8,3))
        self.value=tk.StringVar(master=self,value="")
        self.entry=ttk.Entry(p,textvariable=self.value,show="\u2022",width=44);self.entry.pack(fill="x")
        self.status=tk.StringVar(master=self,value=self.saved_text())
        ttk.Label(p,textvariable=self.status,wraplength=350).pack(anchor="w",pady=(8,4))
        self.result=tk.StringVar(master=self,value="")
        ttk.Label(p,textvariable=self.result,wraplength=350).pack(anchor="w")
        bar=ttk.Frame(p);bar.pack(fill="x",pady=(10,0))
        self.save_btn=ttk.Button(bar,text="\u0e1a\u0e31\u0e19\u0e17\u0e36\u0e01",command=self.save);self.save_btn.pack(side="left")
        self.check_btn=ttk.Button(bar,text="\u0e15\u0e23\u0e27\u0e08 API",command=self.check);self.check_btn.pack(side="left",padx=5)
        self.clear_btn=ttk.Button(bar,text="\u0e25\u0e1a Key",command=self.clear);self.clear_btn.pack(side="left")
        ttk.Button(bar,text="\u0e1b\u0e34\u0e14",command=self.close).pack(side="right")
        ttk.Label(p,text="\u0e40\u0e01\u0e47\u0e1a Key \u0e41\u0e1a\u0e1a\u0e40\u0e02\u0e49\u0e32\u0e23\u0e2b\u0e31\u0e2a\u0e43\u0e19 Windows\n\u0e15\u0e23\u0e27\u0e08\u0e2a\u0e2d\u0e1a\u0e40\u0e17\u0e48\u0e32\u0e19\u0e31\u0e49\u0e19 \u0e44\u0e21\u0e48\u0e40\u0e23\u0e35\u0e22\u0e01\u0e42\u0e21\u0e40\u0e14\u0e25 AI",foreground="#62758a",wraplength=350).pack(anchor="w",pady=(8,0))
        self.entry.focus_set()
    def saved_text(self):
        return "\u0e21\u0e35 Key \u0e1a\u0e31\u0e19\u0e17\u0e36\u0e01\u0e41\u0e25\u0e49\u0e27" if self.store.configured() else "\u0e22\u0e31\u0e07\u0e44\u0e21\u0e48\u0e44\u0e14\u0e49\u0e43\u0e2a\u0e48 Key"
    def save(self):
        try:self.store.save(self.value.get())
        except ValueError:self.status.set("Invalid API Key");return
        except (OSError,UnicodeError,KeyError):self.status.set("Encrypted save failed");return
        self.value.set("");self.status.set(self.saved_text());self.result.set("")
    def clear(self):
        if not messagebox.askyesno("OpenRouter","\u0e25\u0e1a Key \u0e17\u0e35\u0e48\u0e40\u0e01\u0e47\u0e1a\u0e43\u0e19 Studio Hub?",parent=self):return
        try:self.store.clear()
        except OSError:self.status.set("Remove failed");return
        self.value.set("");self.status.set(self.saved_text());self.result.set("")
    def buttons(self,enabled):
        for w in (self.entry,self.save_btn,self.check_btn,self.clear_btn):w.configure(state="normal" if enabled else "disabled")
    def check(self):
        if self.future is not None:return
        try:key=validate_key(self.value.get()) if self.value.get().strip() else self.store.load()
        except (OSError,ValueError,UnicodeError,KeyError):self.result.set("Enter a valid API Key first");return
        self.buttons(False);self.result.set("Checking API...")
        try:self.future=self.owner.pool.submit(check_key,key)
        except RuntimeError:self.buttons(True);self.result.set("Studio Hub is closing");return
        self.timer=self.after(120,self.poll)
    def poll(self):
        self.timer=None
        if not self.future.done():self.timer=self.after(120,self.poll);return
        try:d=self.future.result()
        except Exception:d={"ok":False,"code":"check_failed"}
        self.future=None;self.buttons(True)
        if not d.get("ok"):self.result.set("API: "+d.get("code","check_failed"));return
        def usd(v):return "unlimited / unknown" if v is None else "$%.2f"%v
        self.result.set("API OK | "+("Free tier" if d["is_free_tier"] else "Non-free tier")+
                        "\nKey limit: "+usd(d.get("limit"))+" | Remaining: "+usd(d.get("limit_remaining"))+
                        "\nNot lifetime credits or free-request quota")
    def close(self):
        self.value.set("")
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        if self.future is not None:self.future.cancel()
        self.destroy()
