"""Studio Hub video worker. Local SDR CFR input, single encode, no source writes."""
import os,sys,json,uuid,hashlib,time,shutil,subprocess as sp,traceback
from pathlib import Path
import av,cv2 as cv,numpy as np
BASE=Path(__file__).resolve().parent
FF=Path('C:/RGBMoCap/tools/bin/ffmpeg.exe')
if not FF.is_file():FF=Path(shutil.which('ffmpeg') or 'ffmpeg.exe')
cv.setNumThreads(2)
def emit(**data):print(json.dumps(data,ensure_ascii=False),flush=True)
def asset(name,sha):
 p=BASE/name
 if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=sha:raise RuntimeError('ตรวจสอบไฟล์โมเดล '+name)
 return p
def smooth(x,s):return cv.GaussianBlur(x,(0,0),s)
def rectdist(a,b):
 return np.linalg.norm((a[:2]+a[2:]*.5)-(b[:2]+b[2:]*.5))/max(1,min(a[2],b[2]))
class Enhance:
 def __init__(self,opt,w,h):
  self.w,self.h,self.opt=w,h,opt
  self.prev=[];self.found=0;self.maxfaces=0;self.device='CPU'
  self.faces=opt['face'] or opt['hair']
  if self.faces:
   import torch as t
   from spandrel import ModelLoader
   self.t=t;t.set_num_threads(3);t.set_grad_enabled(False)
   self.device='cuda' if t.cuda.is_available() and not opt.get('cpu') else 'cpu'
   weights=asset('skin.pth','2713e618f12995f243aafd1963e1fcc23d49b5ae6f151c14e12b6ce65e711663')
   self.net=ModelLoader().load_from_state_dict(t.load(weights,map_location='cpu',weights_only=True)).eval().to(self.device)
   detector=asset('yunet.onnx','8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4')
   self.scale=min(1.,736/max(w,h))
   self.dw,self.dh=round(w*self.scale),round(h*self.scale)
   self.det=cv.FaceDetectorYN.create(str(detector),'',((self.dw+31)//32*32,(self.dh+31)//32*32),.71,.32,500)
   self.flow=cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_FAST)
 def boxes(self,rgb,cut):
  if cut:self.prev=[]
  im=cv.resize(rgb,(self.dw,self.dh),interpolation=cv.INTER_AREA)
  im=cv.copyMakeBorder(im,0,-self.dh%32,0,-self.dw%32,cv.BORDER_CONSTANT)
  raw=self.det.detect(cv.cvtColor(im,cv.COLOR_RGB2BGR))[1]
  nxt=[];old=self.prev.copy()
  for row in ([] if raw is None else raw):
   box=row[:4]/self.scale
   if min(box[2:])<36 or box[0]>self.w or box[1]>self.h:continue
   if old:
    j=min(range(len(old)),key=lambda j:rectdist(box,old[j][0]))
    dist=rectdist(box,old[j][0])
    if dist<.56:
     prev,_=old.pop(j);box=box+(prev-box)*(.49 if dist<.12 else .18)
   nxt.append((box,0))
  nxt.extend((b,n+1) for b,n in old if n<2 and all(rectdist(b,a)>.65 for a,_ in nxt))
  self.prev=nxt
  self.found+=bool(nxt);self.maxfaces=max(self.maxfaces,len(nxt))
  return nxt
 def calculate(self,f,cut):
  yuv=f.to_ndarray(format='yuv420p').copy()
  y=yuv[:self.h]
  regions=[]
  if self.faces:
   rgb=f.to_ndarray(format='rgb24',src_colorspace='ITU709' if int(f.colorspace)==1 else 'ITU601')
   for (x,y0,w,h),miss in self.boxes(rgb,cut):
    cx=x+.5*w; cy=y0+.31*h
    rx=max(.81*w,.58*h);ry=max(.91*h,.75*w)
    l=max(0,int(cx-1.12*rx));r=min(self.w,int(cx+1.12*rx))
    top=max(0,int(cy-1.13*ry));bot=min(self.h,int(cy+1.13*ry))
    if min(r-l,bot-top)<24:continue
    roi=np.s_[top:bot,l:r]
    rows,cols=np.ogrid[top:bot,l:r]
    mask=np.clip((1.17-((cols-cx)/rx)**2-((rows-cy)/ry)**2)*2.7,0,1).astype('float32')
    if not (self.opt['hair'] and self.opt['face']):
     hair=np.clip((y0+.23*h-rows)/(.20*h),0,1)
     mask*=hair if self.opt['hair'] else (1-hair)
    if miss:mask*=1-miss*.33
    a=rgb[roi];g=y[roi].astype('float32')
    # Native resolution, small overlapping tiles for unusually large faces.
    delta=np.zeros_like(g)
    for iy in range(0,len(g),640):
     for ix in range(0,g.shape[1],640):
      sy=max(0,iy-20);sx=max(0,ix-20)
      inp=a[sy:iy+660,sx:ix+660]
      ih,iw=inp.shape[:2]
      inp=cv.copyMakeBorder(inp,0,-ih%32,0,-iw%32,cv.BORDER_REFLECT_101)
      t=self.t.from_numpy(inp).to(self.device).float().permute(2,0,1)[None]/255
      if self.device=='cuda':
       diff=self.net(t)[0]-t[0]
       lum=((diff[0]*.2126+diff[1]*.7152+diff[2]*.0722)*255).cpu().numpy()[:ih,:iw]
      else:
       out=self.net(t)[0].permute(1,2,0).numpy()*255
       lum=((out-inp)@np.float32([.2126,.7152,.0722]))[:ih,:iw]
      delta[iy:iy+640,ix:ix+640]=lum[iy-sy:iy-sy+640,ix-sx:ix-sx+640]
    fine=.76*delta-.36*smooth(delta,6)+.52*(g-smooth(g,1.45))+.23*(g-smooth(g,3.6))
    regions.append((roi,mask,np.clip(fine,-15,15)))
  return yuv,regions,cut
 def mix(self,prev,cur,nxt):
  arr,regions,cut=cur
  y=arr[:self.h]
  val=y.astype('float32')
  neighbors=[z for z in (None if cut else prev,None if nxt is None or nxt[2] else nxt) if z is not None]
  if self.opt['flicker'] and neighbors:
   # Limit smoothing to local fluctuations. Reject hard changes and scene cuts.
   avg=np.zeros_like(val)
   for v in neighbors:
    delta=cv.subtract(v[0][:self.h],y,dtype=cv.CV_32F)
    avg+=delta*np.maximum(0,1-np.abs(delta)/32)
   val+=avg*(.52/len(neighbors))
  if self.opt['sharp']:val+=np.clip(.25*(val-smooth(val,1.25)),-6,6)
  if regions:
   change=np.zeros_like(val)
   for roi,mask,detail in regions:
    a=y[roi];d=detail.copy();weight=1.
    for other,boxes,_ in neighbors:
     if not boxes:continue
     near=np.zeros_like(a,dtype=np.float32)
     for (ys,xs),_,add in boxes:
      t=max(ys.start,roi[0].start);l=max(xs.start,roi[1].start);b=min(ys.stop,roi[0].stop);r=min(xs.stop,roi[1].stop)
      if t<b and l<r:
       near[t-roi[0].start:b-roi[0].start,l-roi[1].start:r-roi[1].start]=add[t-ys.start:b-ys.start,l-xs.start:r-xs.start]
     ref=other[:self.h][roi]
     if min(a.shape)>300:
      hh,ww=a.shape
      size=(ww//2,hh//2)
      flow=self.flow.calc(cv.resize(a,size),cv.resize(ref,size),None)
      flow=cv.resize(flow,(ww,hh))
      flow[:,:,0]*=ww/size[0];flow[:,:,1]*=hh/size[1]
     else:flow=self.flow.calc(np.ascontiguousarray(a),np.ascontiguousarray(ref),None)
     flow[:,:,0]+=np.arange(a.shape[1],dtype='float32')
     flow[:,:,1]+=np.arange(a.shape[0],dtype='float32')[:,None]
     w=.66*np.exp(-cv.absdiff(a,cv.remap(ref,flow,None,1)).astype('float32')/10)
     d+=cv.remap(near,flow,None,1)*w;weight+=w
    upd=d/weight*mask
    change[roi]=np.where(abs(upd)>abs(change[roi]),upd,change[roi])
   val+=change*(self.opt['power']/100)
  out=arr.copy()
  out[:self.h]=np.clip(val+.5,0,255).astype('uint8')
  return out

def process(source,dest,opt,cancel=lambda:False):
 src=Path(source).resolve(strict=True);folder=Path(dest).resolve()
 if folder.drive.upper()=='G:' or str(folder).startswith(chr(92)*2):raise ValueError('เลือกโฟลเดอร์ปลายทางในเครื่อง เช่น Videos')
 if not any(opt[k] for k in ['face','hair','flicker','sharp']):raise ValueError('เลือกอย่างน้อยหนึ่งรายการ')
 if not FF.is_file():raise FileNotFoundError(str(FF))
 folder.mkdir(parents=True,exist_ok=True)
 token=uuid.uuid4().hex
 temp=folder/('.'+token+'.part.mp4');log=folder/('.'+token+'.log')
 preview=opt.get('preview',False);start=float(opt.get('start',0)) if preview else 0
 proc=None
 try:
  with av.open(str(src)) as v,log.open('wb') as err:
   if not v.streams.video:raise ValueError('ไม่พบภาพวิดีโอ')
   s=v.streams.video[0];s.thread_count=4
   if not s.average_rate:raise ValueError('อ่านอัตราเฟรมไม่ได้')
   fps=s.guessed_rate if s.guessed_rate and abs(float(s.guessed_rate/s.average_rate)-1)<.02 else s.average_rate;w=s.width;h=s.height
   if w%2 or h%2:raise ValueError('ต้องใช้ภาพกว้างและสูงเป็นเลขคู่')
   if max(w,h)>4096 or w*h>9000000:raise ValueError('รองรับถึง 4K')
   seconds=float(s.duration*s.time_base) if s.duration else (v.duration or 0)/1000000
   if start<0 or start>=seconds:raise ValueError('เวลาเริ่มเกินความยาวคลิป')
   frames=s.frames or round(seconds*fps)
   first=round(start*fps);limit=round(5*fps) if preview else None
   expected=min(limit,frames-first) if preview else frames
   base=float((s.start_time or 0)*s.time_base)
   if first:v.seek(int((base+first/float(fps))/s.time_base),stream=s)
   aud=v.streams.audio[0] if v.streams.audio else None
   if aud and abs(float((aud.start_time or 0)*aud.time_base)-base)>.08:raise ValueError('เสียงกับภาพเริ่มต่างเวลากัน กรุณาใช้ไฟล์ที่ซิงก์แล้ว')
   emit(status='กำลังโหลดโมเดล',total=expected)
   eng=Enhance(opt,w,h)
   it=v.decode(video=0);prev=cur=small=None;count=0;begin=time.monotonic()
   def send(item):
    nonlocal count
    proc.stdin.write(memoryview(item));count+=1
    if count==1 or count%6==0:
     emit(frame=count,total=expected,faces=min(count,eng.found),device=eng.device,eta=round((time.monotonic()-begin)*max(0,expected-count)/count))
   for f in it:
    if cancel():raise InterruptedError('ยกเลิกแล้ว')
    pos=(float(f.pts*s.time_base)-base)*float(fps) if f.pts is not None else first+count+int(cur is not None)
    if pos<first-.5:continue
    idx=count+int(cur is not None)
    if limit and idx>=limit:break
    if abs(pos-first-idx)>.60:raise ValueError('ระยะเฟรมไม่คงที่ กรุณาใช้คลิป CFR')
    if (f.width,f.height)!=(w,h):raise ValueError('ขนาดภาพเปลี่ยนกลางคลิป')
    if proc is None:
     if f.rotation or f.color_trc in (16,18) or f.format.components[0].bits>8:raise ValueError('รองรับคลิป SDR 8 บิต ที่ไม่มีข้อมูลหมุนภาพ')
     cmd=[str(FF),'-v','error','-nostdin','-n','-f','rawvideo','-pix_fmt','yuv420p','-s',f'{w}x{h}','-r',str(fps),'-i','-']
     if aud:
      if preview:cmd+=['-ss',str(first/float(fps)),'-t',str(expected/float(fps))]
      cmd+=['-i',str(src),'-map','0:v','-map','1:a:0','-c:a','copy' if not preview and aud.codec_context.name=='aac' else 'aac']
      if preview or aud.codec_context.name!='aac':cmd+=['-b:a','256k']
     if f.colorspace==1:cmd+=['-colorspace','bt709']
     if f.color_range in (1,2):cmd+=['-color_range',str(f.color_range)]
     for tag,n in [('-color_primaries',f.color_primaries),('-color_trc',f.color_trc)]:
      if n not in (0,2):cmd.extend([tag,str(n)])
     if s.sample_aspect_ratio:cmd+=['-vf','setsar='+str(s.sample_aspect_ratio)]
     cmd+=['-c:v','libx264','-threads','5','-preset','veryfast','-crf','14','-movflags','+faststart',str(temp)]
     proc=sp.Popen(cmd,stdin=sp.PIPE,stderr=err,creationflags=sp.CREATE_NO_WINDOW)
    thumb=cv.resize(f.to_ndarray(format='gray'),(64,36),interpolation=cv.INTER_AREA)
    cut=small is None or cv.absdiff(thumb,small).mean()>26
    small=thumb
    nxt=eng.calculate(f,cut)
    if cur is not None:send(eng.mix(prev,cur,nxt))
    prev,cur=cur,nxt
   if cur is None:raise ValueError('ไม่พบเฟรมในช่วงนี้')
   send(eng.mix(prev,cur,None))
   proc.stdin.close()
   if proc.wait()!=0:raise RuntimeError('FFmpeg ส่งออกไม่สำเร็จ')
   if cancel():raise InterruptedError('ยกเลิกแล้ว')
   if not preview and s.frames and count!=s.frames:raise ValueError(f'เฟรมไม่ครบ {count}/{s.frames}')
   if not eng.found and eng.faces and not (opt['flicker'] or opt['sharp']):raise ValueError('ตรวจไม่พบใบหน้าที่ชัดพอ จึงไม่ได้สร้างไฟล์')
   with av.open(str(temp)) as check:
    st=check.streams.video[0]
    if st.frames!=count or (st.width,st.height)!=(w,h) or abs(float(st.average_rate-fps))>.01 or (aud and not check.streams.audio):raise ValueError('ตรวจผลไม่ผ่าน')
   tag='Preview' if preview else 'Enhanced'
   stem=src.stem[:90]+'-'+tag
   for number in range(1,10000):
    output=folder/(stem+('' if number==1 else '-'+str(number))+'.mp4')
    try:temp.rename(output);break
    except FileExistsError:continue
   else:raise FileExistsError('ชื่อไฟล์ซ้ำจำนวนมาก')
   result=dict(path=str(output),frame=count,total=count,faces=eng.found,maxfaces=eng.maxfaces,elapsed=round(time.monotonic()-begin,2),device=eng.device)
   emit(**result);return result
 except (BrokenPipeError,RuntimeError) as e:
  raise RuntimeError(str(e)+' '+(log.read_text(errors='replace')[-500:] if log.exists() else '')) from e
 finally:
  if proc and proc.poll() is None:
   proc.kill();proc.wait()
  for p in (temp,log):
   try:p.unlink(missing_ok=True)
   except OSError:pass
if __name__=='__main__':
 try:
  job=Path(sys.argv[1]);args=json.loads(job.read_text(encoding='utf-8-sig'))
  process(**args,cancel=job.with_suffix('.cancel').exists)
 except Exception as e:
  traceback.print_exc();emit(error=str(e));sys.exit(1)


