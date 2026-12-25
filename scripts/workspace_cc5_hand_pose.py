"""Studio Hub's installed CC5 hand-pose tool. Uses the verified preset pack, no live scene edits."""
import argparse
import json
import math
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

TOOL=Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))/"Studio Hub/Tools/CC5 Hand Poses"
if not (TOOL/"Hand-Pose-Assets.blend").is_file():TOOL=Path(__file__).resolve().parents[1]/"studio_hub/CC5 Hand Poses"
LIBRARY=TOOL/"Hand-Pose-Assets.blend"
APPLY=TOOL/"Apply-CC5-Hand.py"
ANGELO=Path(os.environ.get("ANGELO_EXE") or Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))/"Programs/Angelo/Angelo.exe")
RECEIPT="CC5_HAND_POSE_RESULT:"
TITLE="ท่ามือ CC5"

def prepared():
    return all(p.is_file() for p in (ANGELO,LIBRARY,APPLY))

def catalog(root):
    root=Path(root)
    return dict(id="cc5-hand-poses",category="CC5 / Angelo",title=TITLE,
        source=str(Path(__file__).resolve()),cwd=str(root),
        command='python -B -X utf8 scripts/workspace_cc5_hand_pose.py inspect --blend "<file.blend>"',
        purpose="Tools → ท่ามือ CC5: เลือกไฟล์ .blend / armature / ข้าง / พรีเซ็ต; นิ้วอย่างเดียวเป็นค่าเริ่มต้น ตัวเลือกข้อมือแยก; ทดสอบโดยไม่บันทึกหรือส่งออกเป็นสำเนาใหม่เท่านั้น ไม่เพิ่มคีย์และจะหยุดถ้ากระดูกที่เลือกมีโมชั่นอยู่แล้ว",
        status="Angelo ในเครื่อง · พรีเซ็ต 4 แบบ" if prepared() else "ไม่พบไฟล์พรีเซ็ตหรือ Angelo",mode="template",receipt=None)

def file(path):
    p=Path(path).expanduser().resolve(strict=True)
    if p.suffix.lower()!=".blend" or not p.is_file():raise ValueError("เลือกไฟล์ .blend เท่านั้น")
    return p

def dispatch(blend,rig=None,side=None,preset=None,wrist=False,output=None):
    source=file(blend)
    if not prepared():raise RuntimeError("ไม่พบ Angelo หรือชุดพรีเซ็ตท่ามือ CC5 ที่ติดตั้ง")
    out=Path(output).expanduser().resolve() if output else None
    if out and (out.suffix.lower()!=".blend" or out==source or out.exists() or not out.parent.is_dir()):
        raise ValueError("ใช้ชื่อไฟล์ .blend ใหม่ ห้ามบันทึกทับต้นฉบับหรือไฟล์เดิม")
    if not rig and (side or preset or wrist or out):raise ValueError("เลือก armature ก่อน")
    if rig and (side not in ("L","R") or not preset):raise ValueError("เลือกข้างและพรีเซ็ตให้ครบ")
    before=(source.stat().st_size,source.stat().st_mtime_ns)
    payload=dict(rig=rig,side=side,preset=preset,wrist=bool(wrist),library=str(LIBRARY),implementation=str(APPLY),temporary=None)
    # Temporary output is in the final directory so relative blend asset paths remain valid.
    temporary=None
    try:
        if out:
            import uuid
            temporary=out.with_name(".cc5-hand-"+uuid.uuid4().hex+".blend")
            payload["temporary"]=str(temporary)
        # JSON packed as an argv item, not shell input or interpolated Python.
        cmd=[str(ANGELO),"-b","--factory-startup","--disable-autoexec",str(source),"--python-exit-code","17",
             "--python",str(Path(__file__).resolve()),"--","--worker",json.dumps(payload,ensure_ascii=True)]
        proc=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,encoding="utf-8",errors="replace",timeout=180,
                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        records=[json.loads(l[len(RECEIPT):]) for l in proc.stdout.splitlines() if l.startswith(RECEIPT)]
        if len(records)!=1 or proc.returncode or "error" in records[0]:
            raise RuntimeError((records[-1].get("error") if records else None) or (proc.stderr.strip() or proc.stdout.strip())[-400:] or "Angelo ไม่ตอบ")
        state=source.stat()
        if before!=(state.st_size,state.st_mtime_ns):raise RuntimeError("ต้นฉบับเปลี่ยนระหว่างตรวจ จึงไม่ส่งออกสำเนา")
        result=records[0]
        if out:
            if not result.get("verified_after_reopen") or not temporary.is_file():
                raise RuntimeError("ไฟล์สำเนายังไม่ผ่านการอ่านกลับ")
            if os.name!="nt":raise RuntimeError("โหมดเขียนไฟล์รองรับ Angelo บน Windows เท่านั้น")
            os.rename(temporary,out) # Windows refuses an existing destination atomically.
            result["output"]=str(out)
        return result
    finally:
        if temporary:temporary.unlink(missing_ok=True)

def candidate_names(side,wrist=False):
    return {f"CC_Base_{side}_{finger}{index}" for finger in ("Thumb","Index","Mid","Ring","Pinky") for index in (1,2,3)} | ({f"CC_Base_{side}_Hand"} if wrist else set())

def work(req):
    import bpy
    lib=Path(req["library"])
    arms={o.name:o for o in bpy.data.objects if o.type=="ARMATURE" and o.library is None}
    with bpy.data.libraries.load(str(lib),link=False,assets_only=True) as (src,_):
        presets={side:sorted(x for x in src.actions if x.endswith(" - "+label)) for side,label in (("L","Left"),("R","Right"))}
    if not req["rig"]:
        return {"status":"inspected","rigs":[{"name":name,"sides":[s for s in ("L","R") if candidate_names(s)<=set(arm.pose.bones.keys())]}
                  for name,arm in sorted(arms.items()) if any(candidate_names(s)<=set(arm.pose.bones.keys()) for s in ("L","R"))],"presets":presets}
    rig=arms.get(req["rig"]);side=req["side"];preset=req["preset"];wrist=bool(req["wrist"])
    if not rig or preset not in presets[side]:raise ValueError("Armature หรือพรีเซ็ตไม่ตรงกับข้างที่เลือก")
    original_scene=bpy.context.scene
    if original_scene.objects.get(rig.name)!=rig:
        # The selected armature can be in a shot scene other than the actively saved tab.
        scene=next((s for s in bpy.data.scenes if s.objects.get(rig.name)==rig),None)
        if not scene:raise ValueError("Armature ไม่อยู่ในฉากใด")
        bpy.context.window.scene=scene
    allowed=candidate_names(side,wrist)
    if not allowed<=set(rig.pose.bones.keys()):raise ValueError("กระดูกมือ CC5 ไม่ครบ")
    # Refuse driven hand deform bones as well as keyed/NLA channels guarded by the preset owner.
    if rig.animation_data:
        for dr in rig.animation_data.drivers:
            if any(dr.data_path.startswith(rig.pose.bones[n].path_from_id()+".") for n in allowed):
                raise ValueError("กระดูกมือที่เลือกมี driver อยู่ จึงไม่แก้ทับ")
    native=runpy.run_path(req["implementation"])
    transform=native["transforms"]
    old=transform(rig); arm_matrix=tuple(tuple(row) for row in rig.matrix_basis)
    count=native["use"](rig,lib,preset,side,wrist)
    new=transform(rig)
    changed=sorted(n for n in old if old[n]!=new[n])
    if set(changed)-allowed or len(changed)!=count or any(old[n][:2]!=new[n][:2] for n in changed) or tuple(tuple(row) for row in rig.matrix_basis)!=arm_matrix:
        raise RuntimeError("พบการเปลี่ยนแปลงนอกนิ้ว/ข้อมือที่เลือก จึงไม่บันทึก")
    result=dict(status="dry_run",changed=changed,count=count,rig=rig.name,side=side,preset=preset,wrist=wrist)
    if req["temporary"]:
        tmp=Path(req["temporary"])
        if tmp.exists():raise ValueError("ชื่อไฟล์ชั่วคราวซ้ำ")
        name=rig.name
        bpy.context.window.scene=original_scene
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp),compress=True)
        bpy.ops.wm.open_mainfile(filepath=str(tmp),load_ui=False,use_scripts=False)
        reopened=bpy.data.objects.get(name)
        if not reopened:raise RuntimeError("อ่าน Armature จากสำเนาไม่ได้")
        loaded=transform(reopened)
        # Quaternion evaluation may change only the last float at save/reopen.
        def close(a,b):
            if isinstance(a,(tuple,list)):return len(a)==len(b) and all(close(x,y) for x,y in zip(a,b))
            if isinstance(a,float):return math.isclose(a,b,rel_tol=1e-5,abs_tol=1e-6)
            return a==b
        if loaded.keys()!=new.keys() or any(not close(loaded[n],new[n]) for n in new):
            raise RuntimeError("ท่าที่อ่านกลับไม่ตรงกับผลก่อนบันทึก")
        result.update(status="saved",verified_after_reopen=True)
    return result

def emit(result):
    print(RECEIPT+json.dumps(result,ensure_ascii=True),flush=True)

def main():
    if "--" in sys.argv:
        argv=sys.argv[sys.argv.index("--")+1:]
        if len(argv)==2 and argv[0]=="--worker":
            try:emit(work(json.loads(argv[1])));return 0
            except Exception as error:emit({"error":str(error)});return 17
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("inspect","dry-run","apply"))
    p.add_argument("--blend",required=True)
    p.add_argument("--rig");p.add_argument("--side",choices=("L","R"));p.add_argument("--preset")
    p.add_argument("--wrist",action="store_true");p.add_argument("--output")
    a=p.parse_args()
    if a.action=="inspect" and any((a.rig,a.side,a.preset,a.output,a.wrist)):p.error("inspect accepts only --blend")
    if a.action!="inspect" and not a.rig:p.error("select --rig")
    if (a.action=="apply")!=bool(a.output):p.error("only apply requires --output new.blend")
    emit(dispatch(a.blend,a.rig,a.side,a.preset,a.wrist,a.output))
    return 0

if __name__=="__main__":
    sys.exit(main())



def show(owner):
    import tkinter as tk
    from tkinter import ttk,filedialog
    current=getattr(owner,"cc5_hand_pose_window",None)
    if current is not None and current.winfo_exists():current.deiconify();current.lift();return current
    win=tk.Toplevel(owner);owner.cc5_hand_pose_window=win
    win.title("Studio Hub · "+TITLE)
    frame=ttk.Frame(win,padding=12);frame.pack(fill="both",expand=True)
    frame.columnconfigure(1,weight=1)
    source=tk.StringVar(win);rig=tk.StringVar(win);side=tk.StringVar(win,value="R")
    preset=tk.StringVar(win);wrist=tk.BooleanVar(win,value=False)
    notice=tk.StringVar(win,value="เลือกไฟล์ .blend เพื่ออ่าน Armature และพรีเซ็ต · ไม่แก้ไฟล์ต้นฉบับ")
    state={"future":None,"scan":None,"last_output":None}
    ttk.Label(frame,text="ไฟล์ .blend").grid(row=0,column=0,sticky="w")
    ttk.Label(frame,textvariable=source,wraplength=460).grid(row=0,column=1,sticky="w",padx=6)
    choose=ttk.Button(frame,text="เลือกไฟล์");choose.grid(row=0,column=2,sticky="e")
    ttk.Label(frame,text="Armature").grid(row=1,column=0,sticky="w",pady=5)
    rig_box=ttk.Combobox(frame,textvariable=rig,state="readonly",width=44);rig_box.grid(row=1,column=1,columnspan=2,sticky="ew",padx=6)
    ttk.Label(frame,text="ข้าง").grid(row=2,column=0,sticky="w")
    pick=ttk.Frame(frame);pick.grid(row=2,column=1,columnspan=2,sticky="w",padx=6)
    left=ttk.Radiobutton(pick,text="ซ้าย",variable=side,value="L");left.pack(side="left")
    right=ttk.Radiobutton(pick,text="ขวา",variable=side,value="R");right.pack(side="left",padx=7)
    check=ttk.Checkbutton(pick,text="รวมข้อมือ",variable=wrist);check.pack(side="left",padx=10)
    ttk.Label(frame,text="พรีเซ็ต").grid(row=3,column=0,sticky="w",pady=5)
    pre_box=ttk.Combobox(frame,textvariable=preset,state="readonly");pre_box.grid(row=3,column=1,columnspan=2,sticky="ew",padx=6)
    foot=ttk.Frame(frame);foot.grid(row=4,column=0,columnspan=3,sticky="w",pady=(8,0))
    dry=ttk.Button(foot,text="ทดสอบโดยไม่บันทึก",state="disabled");dry.pack(side="left")
    save=ttk.Button(foot,text="บันทึกสำเนาใหม่",state="disabled");save.pack(side="left",padx=6)
    reveal=ttk.Button(foot,text="เปิดโฟลเดอร์สำเนา",state="disabled");reveal.pack(side="left")
    ttk.Label(frame,textvariable=notice,wraplength=580).grid(row=5,column=0,columnspan=3,sticky="w",pady=7)

    def choices(*_):
        active=next((r for r in (state["scan"] or {}).get("rigs",[]) if r["name"]==rig.get()),{})
        sides=active.get("sides",[])
        left.configure(state="normal" if "L" in sides else "disabled")
        right.configure(state="normal" if "R" in sides else "disabled")
        if sides and side.get() not in sides:side.set(sides[0])
        values=(state["scan"] or {}).get("presets",{}).get(side.get(),[]) if side.get() in sides else []
        pre_box.configure(values=values)
        if preset.get() not in values:preset.set(values[0] if values else "")
        ready="normal" if values and not state["future"] else "disabled"
        dry.configure(state=ready);save.configure(state=ready)

    def finish():
        job=state["future"]
        if not job:return
        if not job.done():win.after(130,finish);return
        state["future"]=None;choose.configure(state="normal")
        try:r=job.result()
        except Exception as err:
            notice.set("ไม่สำเร็จ · "+str(err)[:370]);choices();return
        if r["status"]=="inspected":
            state["scan"]=r
            names=[a["name"] for a in r["rigs"]]
            rig_box.configure(values=names)
            rig.set(names[0] if names else "")
            notice.set(f"พบ {len(names)} Armature · ค่าเริ่มต้นเปลี่ยนเฉพาะนิ้ว" if names else "ไม่พบ Armature ที่มีกระดูกมือ CC5")
        else:
            text=f"{'ขวา' if r['side']=='R' else 'ซ้าย'} · {r['preset']} · เปลี่ยน {r['count']} กระดูก"
            if r.get("output"):
                state["last_output"]=Path(r["output"]);reveal.configure(state="normal")
                notice.set("อ่านสำเนากลับแล้ว · "+text+"\n"+state["last_output"].name)
            else:notice.set("ทดสอบผ่าน ไม่ได้บันทึก · "+text)
        choices()

    def launch(*args):
        if state["future"]:return
        choose.configure(state="disabled")
        state["future"]=owner.pool.submit(dispatch,*args)
        choices();win.after(130,finish)

    def browse():
        path=filedialog.askopenfilename(parent=win,title="เลือกไฟล์ฉาก Angelo / Blender",filetypes=[("Blender","*.blend")])
        if not path:return
        source.set(path);state["scan"]=None;rig.set("")
        notice.set("กำลังอ่านกระดูกและรายการพรีเซ็ต…");launch(path)

    def apply(save_copy=False):
        if not rig.get() or not preset.get() or state["future"]:return
        dst=None
        if save_copy:
            src=Path(source.get())
            dst=filedialog.asksaveasfilename(parent=win,title="บันทึกสำเนาที่แก้แล้ว",initialdir=str(src.parent),
                  initialfile=src.stem+" - ท่ามือ CC5.blend",defaultextension=".blend",filetypes=[("Blender","*.blend")])
            if not dst:return
        notice.set("กำลังทดสอบท่ามือโดยไม่เซฟต้นฉบับ…" if not dst else "กำลังทำและตรวจสำเนาใหม่…")
        launch(source.get(),rig.get(),side.get(),preset.get(),wrist.get(),dst)

    rig_box.bind("<<ComboboxSelected>>",choices)
    side.trace_add("write",choices)
    choose.configure(command=browse);dry.configure(command=apply);save.configure(command=lambda:apply(True))
    reveal.configure(command=lambda:os.startfile(str(state["last_output"].parent)) if state["last_output"] is not None and hasattr(os,"startfile") else None)
    win.protocol("WM_DELETE_WINDOW",lambda:win.withdraw() if state["future"] else win.destroy())
    choices()
    return win

