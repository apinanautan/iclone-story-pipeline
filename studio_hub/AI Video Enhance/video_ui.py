"""Studio Hub local AI Video Enhance. Launch with pythonw.exe, no project required."""
import os,sys,json,subprocess as sp,threading,tempfile,queue
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
try:
 from tkinterdnd2 import TkinterDnD,DND_FILES
 if os.name=='nt' and not os.environ.get('PROCESSOR_ARCHITECTURE'):
  import sysconfig
  os.environ['PROCESSOR_ARCHITECTURE']={'win-amd64':'AMD64','win-arm64':'ARM64','win32':'x86'}.get(sysconfig.get_platform(),'')
 Window=TkinterDnD.Tk
except ImportError:
 Window=tk.Tk
BASE=Path(__file__).resolve().parent
RUNTIME=Path(os.environ.get('STUDIO_HUB_COMFY_PYTHON') or r'E:\StableGen\ComfyUI\.venv\Scripts\python.exe')
if not RUNTIME.is_file():RUNTIME=Path(sys.executable).with_name('python.exe')
DEFAULT=Path.home()/'Videos'/'Studio Hub'/'AI Video Enhance'
PRESETS={'SkinContrast + Detail':(1,1,0,0,100),'Natural':(1,1,0,0,55),'Cinematic':(1,1,0,1,80),'Anti-Flicker':(0,0,1,0,100)}
class App(Window):
 def __init__(self):
  tk.Tk.__init__(self)
  self.drag=False
  if Window!=tk.Tk:
   try:self.TkdndVersion=TkinterDnD._require(self);self.drag=True
   except (RuntimeError,tk.TclError):pass
  self.title('Studio Hub   •   AI Video Enhance')
  self.geometry('804x646');self.minsize(730,600)
  self.files=[];self.results={};self.busy=False;self.events=queue.Queue()
  self.protocol('WM_DELETE_WINDOW',self.close)
  self.option_add('*Font','Tahoma 10')
  style=ttk.Style(self);style.theme_use('clam')
  style.configure('.',font=('Tahoma',10),background='#f3f6fa',foreground='#152f47')
  style.configure('TButton',padding=(11,6),background='#e0e9f4')
  style.configure('Go.TButton',font=('Tahoma',11,'bold'),background='#12665f',foreground='white')
  style.map('Go.TButton',background=[('disabled','#8999a5'),('active','#0a5551')])
  style.configure('TProgressbar',background='#168b78',troughcolor='#dae5eb')
  self.configure(bg='#f3f6fa')
  title=tk.Frame(self,bg='#122e47');title.pack(fill='x')
  tk.Label(title,text='AI Video Enhance',bg='#122e47',fg='white',font=('Segoe UI',17,'bold')).pack(side='left',padx=18,pady=10)
  tk.Label(title,text='STUDIO HUB     /     LOCAL VIDEO',bg='#122e47',fg='#a8ded8',font=('Segoe UI',9,'bold')).pack(side='right',padx=18)
  pane=ttk.Frame(self,padding=(18,10));pane.pack(fill='both',expand=True)
  def row():
   z=ttk.Frame(pane);z.pack(fill='x',pady=4);return z
  def btn(r,text,cmd,side='left',style='TButton'):
   b=ttk.Button(r,text=text,command=cmd,style=style);b.pack(side=side,padx=(0,6));return b
  r=row();self.addbtn=btn(r,'+  เพิ่มวิดีโอ',self.pick)
  self.rm=btn(r,'เอาออก',self.remove)
  ttk.Label(r,text='ลากไฟล์มาวางได้หลายไฟล์' if self.drag else 'เลือกได้หลายไฟล์').pack(side='right')
  area=ttk.Frame(pane);area.pack(fill='both',expand=True,pady=3)
  self.tree=ttk.Treeview(area,columns=('name','status'),show='headings',height=4,selectmode='extended')
  for key,name,size in [('name','วิดีโอ',427),('status','สถานะ',260)]:
   self.tree.heading(key,text=name,anchor='w');self.tree.column(key,width=size,anchor='w')
  sb=ttk.Scrollbar(area,command=self.tree.yview);sb.pack(side='right',fill='y');self.tree.config(yscrollcommand=sb.set)
  self.tree.pack(fill='both',expand=True)
  self.tree.bind('<Double-1>',lambda e:self.play())
  if self.drag:
   self.tree.drop_target_register(DND_FILES)
   self.tree.dnd_bind('<<Drop>>',lambda e:self.add(self.tk.splitlist(e.data)))
  r=row();ttk.Label(r,text='พรีเซ็ต').pack(side='left')
  self.preset=ttk.Combobox(r,state='readonly',values=[*PRESETS,'Custom'],width=24);self.preset.pack(side='left',padx=10)
  self.preset.current(0);self.preset.bind('<<ComboboxSelected>>',self.reset)
  ttk.Label(r,text='ความแรงเฉพาะคน').pack(side='left',padx=6)
  self.strength=tk.IntVar(value=100)
  self.bar=tk.Scale(r,from_=10,to=130,variable=self.strength,orient='horizontal',length=185,showvalue=0,highlightthickness=0,bg='#f3f6fa',command=self.changed)
  self.bar.pack(side='left');self.power=ttk.Label(r,text='100%',width=6);self.power.pack(side='left')
  r=row();self.flags={};self.controls=[]
  for k,label in [('face','ผิวและใบหน้า'),('hair','ผมและไรผม'),('flicker','ลดกะพริบทั่วภาพ'),('sharp','เพิ่มความคมทั่วภาพ')]:
   self.flags[k]=tk.BooleanVar(value=k in ['face','hair'])
   c=ttk.Checkbutton(r,text=label,variable=self.flags[k],command=self.changed);c.pack(side='left',padx=(0,16));self.controls.append(c)
  r=row()
  self.cpu=tk.BooleanVar();self.controls.append(ttk.Checkbutton(r,text='ใช้ CPU แทน GPU',variable=self.cpu));self.controls[-1].pack(side='left')
  ttk.Label(r,text='คงโทนสี • ขนาดและ FPS เดิม • เสียงหลัก • เข้ารหัสวิดีโอครั้งเดียว',foreground='#436079').pack(side='right')
  self.dest=tk.StringVar(value=str(DEFAULT))
  r=row();ttk.Label(r,text='เก็บไฟล์ใหม่').pack(side='left')
  self.location=ttk.Entry(r,textvariable=self.dest);self.location.pack(side='left',fill='x',expand=True,padx=8)
  self.choose=btn(r,'เลือกโฟลเดอร์',self.folder)
  r=row();ttk.Label(r,text='เริ่มที่วินาที').pack(side='left')
  self.start=ttk.Entry(r,width=7);self.start.insert(0,'0');self.start.pack(side='left',padx=6)
  self.preview=btn(r,'ลอง 5 วินาที • ไฟล์ที่เลือก',lambda:self.begin(True))
  self.go=btn(r,'ประมวลผลทุกไฟล์',lambda:self.begin(False),'right','Go.TButton')
  self.stop=btn(r,'ยกเลิก',self.cancel,'right');self.stop.config(state='disabled')
  self.prog=ttk.Progressbar(pane,maximum=100);self.prog.pack(fill='x',pady=(8,6))
  self.status=tk.StringVar(value='พร้อมใช้งาน  •  เหมาะกับวิดีโอ SDR 8 บิต อัตราเฟรมคงที่')
  ttk.Label(pane,textvariable=self.status,wraplength=692,foreground='#075c56').pack(fill='x',pady=3)
  r=row();btn(r,'เทียบก่อน–หลัง',self.compare);btn(r,'เล่นผลลัพธ์',self.play)
  btn(r,'เปิดโฟลเดอร์',self.open_folder,'right')
  self.results_info=ttk.Label(pane,text='ระบบหาใบหน้าอัตโนมัติ อาจข้ามใบหน้าที่เล็ก หันข้าง หรือถูกบัง • ไม่มีการเขียนทับต้นฉบับ',foreground='#52647a')
  self.results_info.pack(fill='x',pady=3)
  self.after(130,self.poll)
 def changed(self,*a):
  self.power.configure(text=str(self.strength.get())+'%')
  cfg=tuple(int(v.get()) for v in self.flags.values())+(self.strength.get(),)
  self.preset.set(next((k for k,v in PRESETS.items() if v==cfg),'Custom'))
 def reset(self,*a):
  if self.preset.get() in PRESETS:
   cfg=PRESETS[self.preset.get()]
   for v,b in zip(self.flags.values(),cfg):v.set(b)
   self.strength.set(cfg[-1]);self.changed()
 def pick(self):
  self.add(filedialog.askopenfilenames(parent=self,filetypes=[('Video','*.mp4 *.mov *.mkv *.avi *.m4v *.webm'),('All','*.*')]))
 def add(self,paths):
  if self.busy:return
  for p in paths:
   f=Path(p)
   if f.is_file() and f not in self.files:
    self.files.append(f);key=str(f);self.tree.insert('',tk.END,iid=key,values=(f.name,'รอทำงาน'));self.tree.selection_set(key);self.tree.see(key)
 def remove(self):
  if self.busy:return
  for s in self.tree.selection():
   self.files.remove(Path(s));self.tree.delete(s);self.results.pop(s,None)
 def folder(self):
  d=filedialog.askdirectory(parent=self)
  if d:self.dest.set(d)
 def selected(self):
  sel=self.tree.selection()
  return sel[0] if sel else (str(self.files[0]) if self.files else '')
 def open_folder(self):
  result=self.results.get(self.selected())
  p=Path(result[0]).parent if result else Path(self.dest.get())
  if p.is_dir():os.startfile(p)
  else:self.status.set('โฟลเดอร์นี้จะสร้างตอนเริ่มทำงาน')
 def play(self):
  res=self.results.get(self.selected())
  if not res or not Path(res[0]).exists():self.status.set('เลือกไฟล์ที่ประมวลผลสำเร็จก่อน');return
  vlc=Path('C:/Program Files/VideoLAN/VLC/vlc.exe')
  if vlc.exists():sp.Popen([str(vlc),'--no-one-instance','--no-video-title-show',res[0]])
  else:os.startfile(res[0])
 def lock(self,busy):
  self.busy=busy
  for widget in [self.addbtn,self.rm,self.choose,self.go,self.preview,self.location,self.start,self.bar,*self.controls]:
   widget.configure(state='disabled' if busy else 'normal')
  self.preset.configure(state='disabled' if busy else 'readonly')
  self.stop.configure(state='normal' if busy else 'disabled')
 def begin(self,preview):
  if self.busy:return
  if not self.files:self.pick()
  if not self.files:return
  try:
   sec=float(self.start.get()) if preview else 0
   if not 0<=sec<1e8:raise ValueError()
  except ValueError:self.status.set('กรอกเวลาเริ่มเป็นวินาที เช่น 15.5');return
  op={k:v.get() for k,v in self.flags.items()}
  if not any(op.values()):self.status.set('เลือกอย่างน้อยหนึ่งรายการ');return
  d=Path(self.dest.get().strip())
  if not d.is_absolute() or d.resolve().drive.upper()=='G:' or str(d).startswith(chr(92)*2):
   self.status.set('เลือกโฟลเดอร์ปลายทางในเครื่อง เช่น Videos');return
  op.update(start=sec,preview=preview,power=self.strength.get(),cpu=self.cpu.get())
  todo=[self.selected()] if preview else list(map(str,self.files))
  self.lock(True);self.prog['value']=0;self.halt=threading.Event()
  for src in todo:self.tree.set(src,'status','รอทำงาน');self.results.pop(src,None)
  self.status.set('กำลังเตรียมเครื่องมือ…')
  threading.Thread(target=self.worker,args=(todo,str(d),op),daemon=True).start()
 def cancel(self):
  if self.busy:self.halt.set();self.status.set('กำลังยกเลิก…')
 def close(self):
  if self.busy:
   if messagebox.askyesno('งานกำลังทำอยู่','ยกเลิกงานที่เหลือและปิดหน้าต่างหรือไม่',parent=self):
    self.closing=True;self.cancel()
  else:self.destroy()
 def worker(self,files,d,op):
  ok=0
  try:
   for idx,src in enumerate(files):
    if self.halt.is_set():break
    put=lambda **msg:self.events.put((idx,len(files),src,msg))
    put(status='กำลังเปิดวิดีโอ')
    try:
     with tempfile.TemporaryDirectory(prefix='HubVideo-') as tmp:
      job=Path(tmp)/'input.json';log=Path(tmp)/'run.log'
      job.write_text(json.dumps(dict(source=src,dest=d,opt=op)),encoding='utf8')
      last={}
      with log.open('w',encoding='utf8') as err:
       proc=sp.Popen([str(RUNTIME),'-B','-u','-X','utf8',str(BASE/'engine.py'),str(job)],cwd=BASE,stdout=sp.PIPE,stderr=err,creationflags=sp.CREATE_NO_WINDOW,encoding='utf8',errors='replace')
       def cancel_job(p,j,stop):
        while p.poll() is None:
         if stop.wait(.3):
          if p.poll() is None:
           try:j.with_suffix('.cancel').touch()
           except OSError:pass
          return
       threading.Thread(target=cancel_job,args=(proc,job,self.halt),daemon=True).start()
       with proc.stdout:
        for line in proc.stdout:
         try:last=json.loads(line)
         except ValueError:continue
         if 'error' not in last and 'path' not in last:put(**last)
       code=proc.wait()
      if code or 'path' not in last:raise RuntimeError(last.get('error') or log.read_text(errors='replace')[-230:] or 'โหลดโมเดลไม่สำเร็จ')
      put(**last,start=op['start'],preview=op['preview']);ok+=1
    except Exception as e:put(error=str(e))
  finally:self.events.put((-1,len(files),'',dict(ok=ok)))
 def poll(self):
  while not self.events.empty():
   idx,n,src,msg=self.events.get()
   if idx<0:
    self.lock(False)
    if self.halt.is_set():
     self.status.set('ยกเลิกแล้ว • ไฟล์ที่ทำเสร็จยังอยู่')
     for k in self.tree.get_children():
      if self.tree.set(k,'status')=='รอทำงาน':self.tree.set(k,'status','ยังไม่ทำ')
    elif msg['ok']==n:self.prog['value']=100;self.status.set(f'เสร็จครบ {n} ไฟล์ • เลือกรายการแล้วกดเทียบก่อน–หลัง')
    else:self.status.set(f"เสร็จ {msg['ok']}/{n} • "+self.last_error[:170])
    if getattr(self,'closing',False):self.destroy();return
    continue
   if 'error' in msg:
    self.last_error=msg['error'];status=self.last_error[:75]
   elif 'path' in msg:
    self.results[src]=(msg['path'],msg['start'])
    status=('ตัวอย่าง' if msg['preview'] else 'เสร็จ')+f" • เจอหน้า {msg['faces']}/{msg['frame']} เฟรม"
   elif 'frame' in msg:
    v=min(1,msg['frame']/max(1,msg['total']));self.prog['value']=100*(idx+v)/n
    status=f"{v:.0%}  •  {msg['device'].upper()}  •  เหลือประมาณ {msg['eta']} วินาที"
   else:status=msg.get('status','กำลังเตรียม')
   self.tree.set(src,'status',status)
   self.status.set(f'{idx+1}/{n}   {Path(src).name[:40]}   •   {status}')
  self.after(130,self.poll)
 def compare(self):
  key=self.selected();res=self.results.get(key)
  if not res:self.status.set('เลือกไฟล์ที่ทำเสร็จก่อน');return
  import cv2
  from PIL import Image,ImageTk
  a,b=[cv2.VideoCapture(p) for p in (key,res[0])]
  if not a.isOpened() or not b.isOpened():
   a.release();b.release();self.status.set('เปิดต้นฉบับหรือผลลัพธ์ไม่ได้');return
  top=tk.Toplevel(self);top.title('ซ้าย • ต้นฉบับ        |        ขวา • ผลลัพธ์')
  top.geometry('1040x560')
  label=ttk.Label(top,text='เลื่อนแถบเพื่อดูเฟรมเดียวกันทั้งสองฝั่ง');label.pack(pady=6)
  img=ttk.Label(top);img.pack(expand=True)
  fps=b.get(cv2.CAP_PROP_FPS);off=round(res[1]*fps);end=max(0,int(b.get(cv2.CAP_PROP_FRAME_COUNT))-1)
  center=None
  def zoom(e):
   nonlocal center
   if not getattr(img,'photo',None):return
   width=(img.photo.width()-3)//2
   center=None if center else ((e.x%(width+3))/width,e.y/img.photo.height())
   draw(slider.get())
  img.configure(cursor='crosshair');img.bind('<Button-1>',zoom)
  def draw(i):
   i=int(float(i));pics=[]
   for cap,pos in [(a,i+off),(b,i)]:
    cap.set(cv2.CAP_PROP_POS_FRAMES,pos);ok,f=cap.read()
    if not ok:return
    pic=Image.fromarray(cv2.cvtColor(f,cv2.COLOR_BGR2RGB))
    if center:
     x=max(0,min(pic.width-500,int(center[0]*pic.width)-250))
     y=max(0,min(pic.height-432,int(center[1]*pic.height)-216))
     pic=pic.crop((x,y,x+500,y+432))
    else:pic.thumbnail((500,432))
    pics.append(pic)
   pair=Image.new('RGB',(pics[0].width+pics[1].width+3,max(x.height for x in pics)))
   pair.paste(pics[0]);pair.paste(pics[1],(pics[0].width+3,0))
   img.photo=ImageTk.PhotoImage(pair,master=top);img.config(image=img.photo)
   label.config(text=f'ต้นฉบับ        {(i+off)/fps:.2f} วินาที        หลังปรับ     •     '+('100% คลิกเพื่อดูภาพเต็ม' if center else 'คลิกจุดที่ต้องการเทียบที่ขนาดจริง'))
  slider=tk.Scale(top,orient='horizontal',from_=0,to=end,command=draw,showvalue=False)
  slider.pack(fill='x',padx=24,pady=16);draw(0)
  top.bind('<Destroy>',lambda e:(a.release(),b.release()) if e.widget==top else None)
if __name__=='__main__':
 App().mainloop()
