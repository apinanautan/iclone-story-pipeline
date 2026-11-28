"""Capture only the iClone window; optionally enqueue it for the bound chat."""
import argparse, ctypes, inspect, re
from ctypes import wintypes
from pathlib import Path
from PIL import ImageGrab, ImageStat
from queue_preview import STATE, queue, log_bridge
from bridge_binding import current

def capture(part=None, expected_project=None):
    # part=None: any single iClone window, whatever project is open (Ai-iclone snap)
    user32=ctypes.windll.user32
    try: user32.SetProcessDPIAware()
    except OSError: pass
    candidates=[]
    cb=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    @cb
    def visit(hwnd, lparam):
        if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
            n=user32.GetWindowTextLengthW(hwnd)
            title=ctypes.create_unicode_buffer(n+1)
            user32.GetWindowTextW(hwnd,title,n+1)
            if re.match(r"^iClone 8(?:\s+-\s+|$)",title.value) and (part is None or re.search(r"(?<![0-9.])"+re.escape(str(part))+r"\.iProject(?:\s*\*)?$",title.value)):
                shown = re.sub(r"^iClone 8\s+-\s+|\s*\*\s*$","",title.value).strip()
                if expected_project is None or shown.casefold() == Path(expected_project).name.casefold():
                    candidates.append(hwnd)
        return True
    user32.EnumWindows(visit,0)
    if len(candidates)!=1: raise RuntimeError("Expected one visible iClone window"+("" if part is None else " for active part")+" (found %d)"%len(candidates))
    if "window" not in inspect.signature(ImageGrab.grab).parameters:
        raise RuntimeError("Pillow window capture is unavailable")
    im=ImageGrab.grab(window=candidates[0]).convert("RGB")
    if min(im.size)<200 or max(ImageStat.Stat(im).stddev)<6:
        raise RuntimeError("Blank or invalid window capture")
    im.thumbnail((1440,1000))
    STATE.mkdir(exist_ok=True)
    out=STATE/"capture_test.jpg"
    tmp=STATE/"capture_test.tmp"
    im.save(tmp,format="JPEG",quality=85)
    tmp.replace(out)
    log_bridge("capture","iClone window %dx%d, %d bytes" % (*im.size,out.stat().st_size))
    print("CAPTURE OK",im.size,out.stat().st_size)
    return out

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--send",action="store_true")
    parser.add_argument("--after-import", action="store_true", help="capture after a verified successful import")
    parser.add_argument("--expected-project", help="exact iClone project filename; does not open or save anything")
    parser.add_argument("--chat-url", help="exact previously bound ChatGPT conversation")
    parser.add_argument("--import-id", help="stable unique ID from the successful import, reused on retries")
    args=parser.parse_args()
    if args.after_import:
        if not (args.expected_project and args.chat_url and args.import_id) or args.send:
            parser.error("--after-import needs --expected-project, --chat-url and --import-id, without --send")
        from bridge_binding import binding, conversation_url
        from queue_preview import queue_import_review, read_job
        target=conversation_url(args.chat_url)
        if binding().get("url") != target:
            parser.exit(2,"STOP: requested chat must be confirmed once before this import can send\n")
        prior=read_job()
        if prior.get("import_id")==args.import_id and prior.get("url")==target:
            print("already queued for this import"); parser.exit(0)
        if prior.get("state") in ("waiting_chat","pending","claimed","needs_review"):
            parser.exit(2,"STOP: prior preview unresolved; no new capture and no overwrite\n")
        img=capture(expected_project=args.expected_project)
        result=queue_import_review(img,target,args.import_id)
        print(result)
        parser.exit(0 if result.startswith(("queued","already")) else 2)
    n=current();img=capture(n["part"])
    if args.send:
        print(queue(img,n["story"],str(n["part"]),kind="screen_review"))
