"""Mixamo in the Colab company profile. Only Windows UI Automation, no secrets."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import quote, urlsplit

if __package__:
    from . import colab_l4 as colab
else:
    import colab_l4 as colab


def open_library(query=""):
    profile = colab.company_profile(os.environ["LOCALAPPDATA"])
    if not profile:
        raise RuntimeError("ไม่พบโปรไฟล์ Chrome ของ Colab")
    chrome = next((p for name in ("ProgramFiles", "LOCALAPPDATA", "ProgramFiles(x86)")
                   if os.environ.get(name)
                   if (p := Path(os.environ[name]) / "Google/Chrome/Application/chrome.exe").is_file()), None)
    if not chrome:
        raise RuntimeError("ไม่พบ Chrome")
    root, key = profile
    url = "https://www.mixamo.com/#/?type=Motion%2CMotionPack" + ("&query=" + quote(query, safe="") if query else "")
    before = set(colab._chrome_windows())
    subprocess.Popen([str(chrome), f"--user-data-dir={root}", f"--profile-directory={key}", "--new-window", url])
    for _ in range(30):
        time.sleep(.5)
        windows = colab._chrome_windows()
        new = set(windows) - before
        if len(new) > 1:
            raise RuntimeError("พบหลายหน้าต่างใหม่")
        if new:
            win = windows[new.pop()]
            doc = document(win)
            if doc and origin(doc) == "www.mixamo.com":
                return win
    raise RuntimeError("ไม่พบหน้าต่าง Mixamo ใหม่")


def document(win):
    docs = win.descendants(control_type="Document")
    return docs[0] if docs and docs[0].parent().element_info.control_type != "Document" else None


def origin(doc):
    url = urlsplit(doc.iface_value.CurrentValue)
    return url.netloc if url.scheme == "https" else ""


def one(items, message):
    if len(items) != 1:
        raise RuntimeError(message)
    return items[0]


def invoke(doc, control, host):
    if origin(doc) != host or not control.is_enabled() or not control.is_visible():
        raise RuntimeError("หน้าหรือปุ่มเปลี่ยน กรุณาตรวจหน้าต่าง Mixamo")
    control.iface_invoke.Invoke()


def labelled(doc, role, labels):
    return [c for c in doc.descendants(control_type=role) if c.window_text().strip() in labels]


def company_link(label):
    return colab.COMPANY_ACCOUNT.casefold() in label.casefold().split()


def login(win):
    seen = set()
    until = time.monotonic() + 55
    while time.monotonic() < until:
        time.sleep(.7)
        doc = document(win)
        if doc is None:
            continue
        host = origin(doc)
        if host == "www.mixamo.com":
            links = labelled(doc, "Hyperlink", {"Log in", "Log In"})
            if not links:
                if labelled(doc, "Button", {"UPLOAD CHARACTER"}) and not labelled(doc, "Hyperlink", {"Sign up"}):
                    return doc, bool(seen)
                continue
            step = "login"
        elif host == "auth.services.adobe.com" and "login" in seen:
            links = labelled(doc, "Button", {"Google social button", "Continue with Google"})
            step = "google"
        elif host == "accounts.google.com" and "google" in seen:
            if (urlsplit(doc.iface_value.CurrentValue).path != "/v3/signin/accountchooser"
                    or not labelled(doc, "Button", {"Adobe"})
                    or not labelled(doc, "Text", {"เลือกบัญชี", "Choose an account"})):
                continue
            links = [x for x in doc.descendants(control_type="Hyperlink") if company_link(x.window_text())]
            step = "account"
        else:
            continue
        if not links or step in seen:
            continue
        invoke(doc, one(links, "พบหลายตัวเลือกสำหรับล็อกอิน"), host)
        seen.add(step)
    raise RuntimeError("ยังยืนยันการเข้า Mixamo ไม่ได้ ตรวจหน้าต่าง Chrome หากต้องยืนยันตัวตนให้ทำเองแล้วเรียกใหม่")


def cards(doc):
    result = []
    for item in doc.descendants(control_type="Text"):
        parent = item.parent()
        classes = set(parent.element_info.class_name.split())
        if {"product", "product-animation"} <= classes and item.window_text().strip():
            result.append((item.window_text().strip(), parent))
    return result


def exact_card(rows, title):
    return one([c for name,c in rows if name.casefold() == title.casefold()],
               "ต้องพบชื่อท่าตรงกันเพียงรายการเดียวในหน้าค้นหา ลองระบุคำค้นแคบลงหรือเลือกใน Chrome")


def selected(doc, title):
    return (origin(doc) == "www.mixamo.com" and
            any(c.window_text().casefold().startswith(title.casefold()+" on ")
                for c in doc.descendants(control_type="Text")) and
            "product-selected" in exact_card(cards(doc), title).element_info.class_name.split())


def settings(doc, title):
    card = exact_card(cards(doc), title)
    invoke(doc, card, "www.mixamo.com")
    for _ in range(24):
        time.sleep(.5)
        if selected(doc, title):
            break
    else:
        raise RuntimeError("ยืนยันชื่อท่าที่เลือกไม่ได้")
    # Chrome hides the product grid while the modal is open. Keep its original document and URL.
    page = doc.iface_value.CurrentValue
    invoke(doc, one(labelled(doc,"Button",{"DOWNLOAD"}), "ไม่พบปุ่ม Download เดียว"), "www.mixamo.com")
    time.sleep(.7)
    modal = one([x for x in doc.descendants(control_type="Document")
                 if x.element_info.class_name == "modal-content"], "ไม่พบหน้าตั้งค่า")
    if not labelled(modal, "Text", {"DOWNLOAD SETTINGS"}):
        raise RuntimeError("หน้าต่างดาวน์โหลดไม่ตรง")
    boxes = modal.descendants(control_type="ComboBox")
    desired = ["FBX Binary(.fbx)", "Without Skin", "30", "none"]
    if len(boxes) != len(desired):
        raise RuntimeError("รูปแบบตัวเลือกดาวน์โหลดเปลี่ยน")
    for box, value in zip(boxes, desired):
        if box.iface_value.CurrentValue == value:
            continue
        if origin(doc) != "www.mixamo.com":
            raise RuntimeError("หน้าเว็บเปลี่ยน")
        box.iface_expand_collapse.Expand()
        time.sleep(.25)
        choice = one(labelled(box, "ListItem", {value}), "ไม่พบตัวเลือก "+value)
        choice.iface_selection_item.Select()
        box.iface_expand_collapse.Collapse()
    if [b.iface_value.CurrentValue for b in boxes] != desired or doc.iface_value.CurrentValue != page:
        raise RuntimeError("ตรวจชื่อหรือค่าดาวน์โหลดไม่ผ่าน")
    return modal, page


def download_folder():
    import winreg
    root,key = colab.company_profile(os.environ["LOCALAPPDATA"])
    prefs = json.loads((root/key/"Preferences").read_text("utf8")).get("download", {})
    path = prefs.get("default_directory")
    if not path:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            path = os.path.expandvars(winreg.QueryValueEx(k,"{374DE290-123F-4565-9164-39C4925E467B}")[0])
    folder = Path(path)
    if not folder.is_absolute() or not folder.is_dir():
        raise RuntimeError("ไม่พบโฟลเดอร์ดาวน์โหลด")
    return folder


def new_fbx(folder, before, title):
    pattern = re.compile(re.escape(title)+r"(?: \(\d+\))?\.fbx", re.I)
    files = [f for f in folder.glob("*.fbx") if f not in before and pattern.fullmatch(f.name)]
    if len(files) != 1:
        return None
    f = files[0]
    size = f.stat().st_size
    with f.open("rb") as stream:
        if not stream.read(23).startswith(b"Kaydara FBX Binary  \x00\x1a\x00"):
            return None
    time.sleep(.5)
    return f if size > 1024 and f.stat().st_size == size else None


def run(action, query="", title=""):
    query = query.strip() or title.strip()
    title = title.strip()
    if action not in ("login","search","prepare","download") or (action != "login" and not query) or (
            action in ("prepare","download") and not title) or max(len(query),len(title)) > 120:
        raise RuntimeError("กรอกคำค้นหรือชื่อท่าให้ครบ ไม่เกิน 120 ตัวอักษร")
    win = open_library(query)
    doc, signed_in = login(win)
    if action == "login":
        return {"state":"signed_in"}
    if signed_in:
        doc,_ = login(open_library(query))
    from urllib.parse import parse_qs
    if parse_qs(urlsplit(doc.iface_value.CurrentValue).fragment.partition("?")[2]).get("query") != [query]:
        raise RuntimeError("คำค้นในหน้าเว็บไม่ตรง")
    for _ in range(15):
        rows = cards(doc)
        if rows:
            break
        time.sleep(.5)
    if action == "search":
        return {"state":"search","names":[n for n,_ in rows]}
    modal, page = settings(doc,title)
    if action == "prepare":
        return {"state":"ready","title":title}
    folder = download_folder()
    before = set(folder.glob("*.fbx"))
    button = one(labelled(modal,"Button",{"DOWNLOAD"}), "ไม่พบปุ่มยืนยันดาวน์โหลด")
    if doc.iface_value.CurrentValue != page or not modal.is_visible():
        raise RuntimeError("ท่าที่เลือกเปลี่ยน")
    invoke(doc,button,"www.mixamo.com")
    for _ in range(90):
        time.sleep(1)
        try:
            f = new_fbx(folder,before,title)
        except OSError:
            continue
        if f:
            return {"state":"downloaded","file":str(f)}
    raise RuntimeError("กดดาวน์โหลดแล้ว แต่ยังยืนยันไฟล์ใหม่ไม่ได้ ตรวจ Chrome Downloads ก่อน ห้ามกดซ้ำอัตโนมัติ")


def show(owner):
    import tkinter as tk
    from tkinter import ttk
    import threading
    import queue
    panel = tk.Toplevel(owner)
    panel.title("Mixamo · Chrome โปรไฟล์ Colab")
    area = ttk.Frame(panel,padding=12)
    area.pack(fill="both",expand=True)
    ttk.Label(area,text="คำค้นภาษาอังกฤษ เช่น Walking").pack(anchor="w")
    query = ttk.Entry(area,width=58)
    query.pack(fill="x")
    names = tk.Listbox(area,height=9,exportselection=False)
    names.pack(fill="both",expand=True,pady=5)
    ttk.Label(area,text="เลือกจากรายการหรือกรอกชื่อท่าเต็ม · FBX ไม่มีผิว · 30 FPS").pack(anchor="w")
    title = ttk.Entry(area)
    title.pack(fill="x")
    def choose(event):
        if names.curselection():
            title.delete(0,"end")
            title.insert(0,names.get(names.curselection()[0]))
    names.bind("<<ListboxSelect>>",choose)
    bar = ttk.Frame(area)
    bar.pack(pady=6)
    note = tk.StringVar(value="ใช้บัญชีเดียวกับ Colab · ไม่เก็บรหัสผ่าน")
    ttk.Label(area,textvariable=note,wraplength=460).pack(anchor="w")
    buttons = []
    def start(action):
        args = (action,query.get() if action!="login" else "",title.get() if action in ("prepare","download") else "")
        results = queue.Queue()
        def worker():
            try:
                # UI Automation runs on its own main thread, independent of Tk/COM.
                exe = Path(sys.executable)
                if exe.name.casefold()=="pythonw.exe":
                    exe = exe.with_name("python.exe")
                if exe.name.casefold()!="python.exe":
                    raise RuntimeError("ต้องเปิดผ่าน Python ของ Studio Hub")
                process = subprocess.run([str(exe),"-X","utf8",str(Path(__file__).resolve()),args[0],
                                          "--query="+args[1],"--title="+args[2]],
                                         capture_output=True,encoding="utf8",timeout=300,
                                         creationflags=subprocess.CREATE_NO_WINDOW)
                results.put(json.loads(process.stdout.strip().splitlines()[-1]))
            except RuntimeError as exc:
                results.put({"error":str(exc)})
            except Exception:
                results.put({"error":"ตรวจสถานะใน Chrome ก่อนลองใหม่ ไม่กดซ้ำอัตโนมัติ"})
        def poll():
            if results.empty():
                panel.after(250,poll)
                return
            result = results.get()
            for button in buttons:
                button.configure(state="normal")
            if "names" in result:
                names.delete(0,"end")
                title.delete(0,"end")
                for name in result["names"]:
                    names.insert("end",name)
            note.set(result.get("error") or result.get("file") or
                     {"signed_in":"เข้า Mixamo แล้ว","search":f"พบ {names.size()} รายการในหน้าปัจจุบัน",
                      "ready":"ตั้งค่าแล้ว กดยืนยันใน Chrome หากต้องการดาวน์โหลด"}.get(result.get("state"),"ตรวจ Chrome"))
        for button in buttons:
            button.configure(state="disabled")
        note.set("กำลังตรวจหน้าต่าง Mixamo ใน Chrome…")
        threading.Thread(target=worker,daemon=True).start()
        panel.after(250,poll)
    for label,action in [("ล็อกอิน","login"),("ค้นหา","search"),("เตรียมดาวน์โหลด","prepare"),("ดาวน์โหลด FBX","download")]:
        button = ttk.Button(bar,text=label,command=lambda a=action:start(a))
        button.pack(side="left",padx=2)
        buttons.append(button)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["login","search","prepare","download"])
    parser.add_argument("--query",default="")
    parser.add_argument("--title",default="")
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.action,args.query,args.title),ensure_ascii=False))
    except RuntimeError as exc:
        print(json.dumps({"error":str(exc)},ensure_ascii=False))
        raise SystemExit(1)
    except Exception as exc:
        print(json.dumps({"error":type(exc).__name__,"check_chrome_before_retry":True}))
        raise SystemExit(1)
