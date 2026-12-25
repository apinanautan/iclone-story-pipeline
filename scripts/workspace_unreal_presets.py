"""Studio Hub local Unreal camera looks. Opening the gallery never executes a preset."""
from pathlib import Path
import os
import tkinter as tk
from tkinter import ttk,messagebox

def show(parent, folder):
    folder=Path(folder)
    old=getattr(parent,"unreal_gallery",None)
    if old is not None and old.winfo_exists():
        old.deiconify()
        old.lift()
        return old
    w=parent.unreal_gallery=tk.Toplevel(parent)
    w.title("Studio Hub  •  Unreal Preset")
    w.transient(parent)
    w.configure(bg="#f5f9fd")
    main=ttk.Frame(w,padding=18)
    main.pack(fill="both",expand=True)
    w.images=[]
    def launch(path):
        try:
            os.startfile(str(path))
        except OSError as exc:
            messagebox.showerror("Unreal Preset",str(exc),parent=w)
    def copy_cmd(script):
        path=folder/script
        if not path.is_file():
            messagebox.showwarning("Unreal Preset",f"ไม่พบ {path}",parent=w)
            return
        w.clipboard_clear()
        w.clipboard_append('py "'+path.as_posix()+'"')
        note.set("คัดลอกแล้ว • เลือก Cine Camera Actor ใน Unreal แล้ววางใน Output Log ช่อง Cmd")
    head=ttk.Frame(main)
    head.pack(fill="x")
    ttk.Label(head,text="Unreal Preset",font=("Tahoma",16,"bold")).pack(side="left")
    ttk.Button(head,text="เปิดโฟลเดอร์พรีเซ็ต",command=lambda:launch(folder)).pack(side="right")
    ttk.Label(main,text="แสงจันทร์   /   ท่อน 02   /   กล้อง 01     •     1920 × 1080    30 fps").pack(anchor="w",pady=(3,12))
    cards=ttk.Frame(main)
    cards.pack(fill="both",expand=True)
    for i,(name,tag,desc,thumb,image,script) in enumerate([
        ("Lumen","โทนหลัก","แสงเดิมของวิดีโอล่าสุด • 7.4 วินาที","Lumen-Clean-thumb.png","C01-Lumen-Clean.png","Lumen-C01.py"),
        ("iClone Match","ทดลอง","เทียบแสงกลางแจ้งกับงานของทีม • ภาพนิ่ง","iClone-thumb.png","C01-iClone-Match-Test.png","iClone-Match-Daylight.py")]):
        card=ttk.LabelFrame(cards,text=f" {name}   ·   {tag} ",padding=10)
        card.grid(row=0,column=i,sticky="nsew",padx=(0,6) if not i else (6,0))
        cards.columnconfigure(i,weight=1)
        try:
            picture=tk.PhotoImage(master=w,file=str(folder/thumb))
            w.images.append(picture)
            ttk.Label(card,image=picture).pack()
        except tk.TclError:
            ttk.Label(card,text="ไม่พบภาพตัวอย่าง").pack()
        ttk.Label(card,text=desc).pack(anchor="w",pady=7)
        row=ttk.Frame(card)
        row.pack(fill="x")
        if not i and (folder/"C01-Saengchan-Lumen-Clean-1080p30.mp4").is_file():
            ttk.Button(row,text="ดูวิดีโอ",command=lambda:launch(folder/"C01-Saengchan-Lumen-Clean-1080p30.mp4")).pack(side="left",padx=(0,5))
        ttk.Button(row,text="ดูภาพเต็ม",command=lambda n=image if (folder/image).is_file() else thumb:launch(folder/n)).pack(side="left")
        ttk.Button(row,text="คัดลอกคำสั่งใช้โทน",command=lambda n=script:copy_cmd(n)).pack(side="right")
    note=tk.StringVar(w,value="เปิดดูได้ทันที • คำสั่งเปลี่ยนเฉพาะโทนกล้องที่เลือกใน Unreal โดยไม่เซฟหรือเรนเดอร์")
    ttk.Label(main,textvariable=note,wraplength=735).pack(anchor="w",pady=(14,4))
    foot=ttk.Frame(main)
    foot.pack(fill="x")
    ttk.Button(foot,text="เปิดค่ากล้อง ไฟ และเรนเดอร์",command=lambda:launch(folder/"Lumen-C01-Clean.json")).pack(side="left")
    ttk.Button(foot,text="ปิด",command=w.destroy).pack(side="right")
    w.bind("<Escape>",lambda e:w.destroy())
    w.update_idletasks()
    x=parent.winfo_rootx()+max(0,(parent.winfo_width()-w.winfo_reqwidth())//2)
    y=parent.winfo_rooty()+max(0,(parent.winfo_height()-w.winfo_reqheight())//2)
    w.geometry(f"{x:+d}{y:+d}")
    return w
