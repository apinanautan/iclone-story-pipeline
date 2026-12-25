"""Standard iClone 8 External Motion import, via its normal UI.
No RLPy FBX loader, no physical cursor movement, no global keyboard input.
Pass a fresh exact scene/actor/frame and an explicit observed menu stage.
The application may require a second confirmation; never click an unknown dialog.
"""
from pathlib import Path
import argparse, ctypes as C, hashlib, json, subprocess, sys, time
from ctypes import wintypes as W

ROOT = Path(__file__).resolve().parents[2]
U = C.windll.user32
U.SetProcessDPIAware()
U.WindowFromPoint.argtypes = [W.POINT]
U.WindowFromPoint.restype = W.HWND
U.GetAncestor.argtypes = [W.HWND, W.UINT]
U.GetAncestor.restype = W.HWND
U.GetDlgItem.argtypes = [W.HWND, C.c_int]
U.GetDlgItem.restype = W.HWND
U.FindWindowExW.argtypes = [W.HWND,W.HWND,W.LPCWSTR,W.LPCWSTR]
U.FindWindowExW.restype = W.HWND
U.PostMessageW.argtypes = [W.HWND,W.UINT,W.WPARAM,W.LPARAM]
U.SendMessageTimeoutW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM,W.UINT,W.UINT,C.POINTER(C.c_size_t)]
U.SendMessageTimeoutW.restype=W.LPARAM

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def title(h):
    b=C.create_unicode_buffer(512); U.GetWindowTextW(h,b,len(b)); return b.value

def klass(h):
    b=C.create_unicode_buffer(256); U.GetClassNameW(h,b,len(b)); return b.value

def pid(h):
    p=W.DWORD(); U.GetWindowThreadProcessId(h,C.byref(p)); return p.value

def rect(h):
    r=W.RECT(); require(U.GetWindowRect(h,C.byref(r)),"Cannot read window geometry")
    return r.left,r.top,r.right,r.bottom

def visible_windows(owner=None):
    out=[]
    @C.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
    def cb(h,_):
        if U.IsWindowVisible(h) and (owner is None or pid(h)==owner):
            out.append(h)
        return True
    U.EnumWindows(cb,0)
    return out

def normal(t):
    return t.strip().rstrip("*").strip()

def cli(name,args):
    p=subprocess.run([sys.executable,str(ROOT/"mcp_server/server.py"),"--cli",name,json.dumps(args,ensure_ascii=False)],cwd=ROOT,capture_output=True,encoding="utf-8",errors="replace",timeout=8)
    require(p.returncode==0,p.stderr[-800:])
    j=json.loads(p.stdout); require(j.get("status")=="ok",str(j)[:500]); return j["data"]

def read(a):
    return cli("scene_command",{"expected_scene":a.scene,"ops":["scene","cuts","actor_rig","camera_keys","accupose_ui"],"workflow":{"mode":"manual","story":a.story,"part":a.part,"shot":a.camera},"workspace":{"task_id":"native-external-import","reason":"Verify actual native scene and actor before/after normal import"}})

def check_writer():
    p=subprocess.run([sys.executable,"-m","mcp_server.openplugin.producer_runtime","status"],cwd=ROOT,capture_output=True,encoding="utf-8",errors="replace",timeout=8)
    require(p.returncode==0,"Could not verify producer status")
    g=json.loads(p.stdout)
    require(not g.get("lease") and g.get("status") not in ("in_flight","pause_requested","reconcile_required"),"Another producer owns execution")

def check_state(a,d):
    s=d["scene"]
    require(normal(s["title"])==normal(a.scene),"Project changed")
    require(s["frame"]==a.frame and s["active_camera"]==a.camera,"Frame or active camera changed")
    require(any(c==[a.camera,a.frame] for c in d["cuts"]),"Expected cut not found at import frame")
    actors=[x for x in d["actor_rig"] if x["name"]==a.actor and x["object_id"]==a.object_id]
    require(len(actors)==1,"Actor identity changed")
    require(d["accupose_ui"]["selected"]==[{"name":a.actor,"object_id":a.object_id}],"Select the exact requested avatar before import")
    return actors[0]

def post(h,msg,w=0,l=0):
    require(U.IsWindow(h) and U.PostMessageW(h,msg,w,l),"Target window no longer available")

def send(h,msg,w=0,l=0):
    result=C.c_size_t()
    require(U.SendMessageTimeoutW(h,msg,w,l,2,2000,C.byref(result)),"Window message timed out")
    return result.value

def point_click(h,x,y):
    # Coordinates are explicit, observed relative to the intended window.
    r=rect(h); p=W.POINT(r[0]+x,r[1]+y)
    child=U.WindowFromPoint(p)
    require(child and pid(child)==pid(h),"Target point obstructed")
    U.ScreenToClient(child,C.byref(p))
    xy=(p.y<<16)|(p.x&0xffff)
    post(child,0x201,1,xy);post(child,0x202,0,xy);time.sleep(.25)

def popup_windows(owner):
    return sorted([h for h in visible_windows(owner) if "QWindowPopup" in klass(h)],key=lambda h:rect(h)[0])

def key(h,k):
    require("QWindowPopup" in klass(h),"Not an iClone menu popup")
    post(h,0x100,k,1);post(h,0x101,k,0xc0000001);time.sleep(.10)

def file_dialog(owner):
    d=[h for h in visible_windows(owner) if klass(h)=="#32770" and title(h) in ("Open","เปิด")]
    require(len(d)<=1,"Ambiguous file dialogs");return d[0] if d else None

def wait_for(fn,seconds=8):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        x=fn()
        if x:return x
        time.sleep(.2)
    return None

def open_from_submenu(owner):
    menus=popup_windows(owner)
    require(len(menus)==2,"Expected File > Import submenu not open; no key sent")
    h=menus[-1]
    # Verified iClone 8 File > Import submenu order: Import, Import Camera,
    # Import MetaHuman Facial Animation, Import External Motion.
    for _ in range(3):key(h,40)
    key(h,13)
    d=wait_for(lambda:file_dialog(owner))
    require(d,"Expected native Open dialog not found; no file submitted")
    return d

def submit_file(owner,path):
    d=file_dialog(owner)
    require(d,"Expected native Open dialog not found")
    box=U.GetDlgItem(d,0x47c)
    require(box,"Filename control not found")
    edit=U.FindWindowExW(box,0,"Edit",None)
    if not edit:
        combo=U.FindWindowExW(box,0,"ComboBox",None)
        if combo:edit=U.FindWindowExW(combo,0,"Edit",None)
    require(edit and pid(edit)==owner,"Filename edit control not found")
    value=C.create_unicode_buffer(str(path))
    send(edit,0x000c,0,C.cast(value,C.c_void_p).value)
    back=C.create_unicode_buffer(len(str(path))+20)
    send(edit,0x000d,len(back),C.cast(back,C.c_void_p).value)
    require(back.value==str(path),"Filename field readback differs")
    button=U.GetDlgItem(d,1)
    require(button and pid(button)==owner and U.IsWindowEnabled(button),"Open button unavailable")
    post(button,0xf5)
    print("File submitted to native iClone Import External Motion dialog",flush=True)

def status(a):
    d=read(a)
    print(json.dumps({"scene":d["scene"],"cuts":d["cuts"],"actors":[{k:v for k,v in x.items() if k!="bones"} for x in d["actor_rig"]],"selection":d["accupose_ui"]["selected"],"camera_keys":d["camera_keys"]},ensure_ascii=False),flush=True)

def open_menu(h,owner,point):
    require(not popup_windows(owner) and not file_dialog(owner),"Menu/dialog already open")
    require(point is not None,"Observed File menu point required")
    point_click(h,*point)
    menus=popup_windows(owner);require(len(menus)==1,"File menu not opened")
    for _ in range(6):key(menus[0],40)
    key(menus[0],39)
    require(wait_for(lambda:len(popup_windows(owner))==2,3),"Import submenu not opened")

def import_diff(a,before,after):
    def tracks(d):return {x["object_id"]:x["clips"] for x in d["actor_rig"]}
    old,new=tracks(before),tracks(after)
    old_target=old.get(a.object_id,[]);new_target=new.get(a.object_id,[])
    added=[x for x in new_target if x not in old_target and x["frames"][0]==a.frame]
    overlap=any(x["frames"][0]<z["frames"][1] and z["frames"][0]<x["frames"][1]
                for x in added for z in old_target if z in new_target)
    protected=(before["cuts"]==after["cuts"] and before["camera_keys"]==after["camera_keys"]
               and {k:v for k,v in old.items() if k!=a.object_id}=={k:v for k,v in new.items() if k!=a.object_id})
    return {"native_clip_added":len(added)==1,"added":added,"previous_target_clips":old_target,
            "current_target_clips":new_target,"protected_tracks_and_cameras_unchanged":protected,
            "existing_target_overlap":overlap,"visual_review_required":True,"qa_pass":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene",required=True);p.add_argument("--story",required=True);p.add_argument("--part",required=True,type=int)
    p.add_argument("--actor",required=True);p.add_argument("--object-id",required=True);p.add_argument("--camera",required=True)
    p.add_argument("--frame",required=True,type=int);p.add_argument("--fbx",required=True,type=Path);p.add_argument("--sha256")
    p.add_argument("--stage",choices=["inspect","select","open-menu","open-dialog","submit-file","submit-converter-file","inspect-windows","confirm-convert","import"],default="inspect")
    p.add_argument("--point",type=int,nargs=2,help="Fresh observed window-relative point: avatar row, File menu, or Convert All button according to stage")
    p.add_argument("--select-point",type=int,nargs=2,help="Optional fresh avatar-row point for the single-command import stage")
    p.add_argument("--converter-receipt",help="Exact recent canonical converter-open receipt, not valid for Import External Motion")
    a=p.parse_args();a.fbx=a.fbx.resolve()
    require(a.fbx.is_file() and a.fbx.suffix.casefold()==".fbx","Missing FBX")
    digest=hashlib.sha256(a.fbx.read_bytes()).hexdigest()
    require(not a.sha256 or digest==a.sha256,"FBX bytes changed")
    matches=[h for h in visible_windows() if normal(title(h))==normal(a.scene)]
    require(len(matches)==1,"Expected one exact iClone scene window")
    h=matches[0];owner=pid(h)
    if a.stage=="inspect":status(a);return
    if a.stage=="inspect-windows":
        print(json.dumps([{"handle":int(x),"class":klass(x),"title":title(x),"rect":rect(x)} for x in visible_windows(owner)],ensure_ascii=False));return
    check_writer()
    if a.stage=="select":
        require(a.point is not None,"Observed scene-row point required")
        d=read(a);require(normal(d["scene"]["title"])==normal(a.scene) and d["scene"]["frame"]==a.frame,"Scene changed")
        require(not popup_windows(owner) and not file_dialog(owner),"Close menus/dialogs before actor selection")
        point_click(h,*a.point);check_state(a,read(a));print("Exact avatar selected; physical cursor untouched");return
    if a.stage=="open-menu":
        check_state(a,read(a));open_menu(h,owner,a.point)
        print("File > Import submenu opened. Verify menu before open-dialog.");return
    if a.stage=="import":
        # One invocation, same normal menu sequence proven in the staged test.
        # Abort rather than repeat when a modal, selection or active scope differs.
        require(not popup_windows(owner) and not file_dialog(owner),"Another menu/dialog is already open")
        d=read(a)
        require(d["scene"]["frame"]==a.frame and d["scene"]["active_camera"]==a.camera,"Frame or camera changed")
        if a.select_point is not None:
            point_click(h,*a.select_point);d=read(a)
        check_state(a,d)
        open_menu(h,owner,a.point)
        open_from_submenu(owner)
        submit_file(owner,a.fbx)
        require(wait_for(lambda:not file_dialog(owner),10),"File dialog did not close; inspect, do not replay")
        time.sleep(.4)
        dialogs=[x for x in visible_windows(owner) if "Import Settings" in title(x)]
        if dialogs:
            print("Import Settings requires verified confirmation; inspect-windows then confirm-convert. Do not resubmit.");return
        after=read(a);result=import_diff(a,d,after)
        print(json.dumps(result,ensure_ascii=False),flush=True)
        require(result["native_clip_added"] and result["protected_tracks_and_cameras_unchanged"],"Native readback differs; do not repeat or save")
        return
    if a.stage=="open-dialog":
        check_state(a,read(a));require(not file_dialog(owner),"File dialog already open")
        d=open_from_submenu(owner);print("Native Open dialog:",title(d));return
    if a.stage=="submit-converter-file":
        name=a.converter_receipt or ""
        require(bool(__import__("re").fullmatch(r"central_live_[a-f0-9]{32}\.json",name)),"Exact converter receipt required")
        folder=Path(__import__("os").environ["LOCALAPPDATA"])/"Tidmunz Studio/snapgen_data/ic8_jobs"
        receipt=folder/name
        require(receipt.is_file() and 0<=time.time()-receipt.stat().st_mtime<=180,"Converter receipt expired")
        opened=json.loads(receipt.read_text(encoding="utf-8"))["snapshot"]
        require(opened.get("status")=="converter_dialog_requested" and
                normal(Path(opened["project"]).name)==normal(a.scene.split(" - ",1)[-1]),"Wrong conversion project")
        require(a.sha256 and a.sha256.lower()==digest,"Exact verified FBX hash required")
        require(file_dialog(owner) is not None,"No open converter file dialog")
        submit_file(owner,a.fbx)
        return
    if a.stage=="submit-file":
        # The modal window blocks normal scene queries on some versions.
        # The user/agent must have verified the exact selection in open-dialog.
        require(file_dialog(owner),"No verified file dialog to submit")
        submit_file(owner,a.fbx)
        return
    if a.stage=="confirm-convert":
        require(a.point is not None,"Fresh observed Convert All button point required")
        dialogs=[x for x in visible_windows(owner) if "Import Settings" in title(x)]
        require(len(dialogs)==1,"No unique Import Settings dialog")
        point_click(dialogs[0],*a.point)
        print("Convert All message delivered; native clip readback still required.")
        return

if __name__=="__main__":
    try:main()
    except (RuntimeError,OSError,ValueError,subprocess.SubprocessError) as e:
        print("ABORT:",e,file=sys.stderr);sys.exit(2)
