"""โมชั่นโค้ด: สั่งเป็นคำไทย ได้โมชั่นทั้งตัวบนกระดูก CC พร้อมคลิปพรีวิว (ไม่ใช้เน็ต ไม่เสียเครดิต)

python -B -X utf8 scripts/code_motion.py --rig "ตัวละคร.blend" --cues "ยืน 0.7, เดิน 4, วิ่ง 6, เดิน 2, หันขวา 90, นั่ง, ยืน 1.5" --out "โฟลเดอร์ใหม่"

คำสั่งใน --cues (คั่นด้วย , หรือ "แล้ว")
  ยืน/หยุด [วินาที]      เดิน [ก้าว]        วิ่ง [ก้าว]       พุ่ง [ก้าว] (วิ่งเต็มแรง)   ถอย [ก้าว]
  ก้าวซ้าย / ก้าวขวา [ครั้ง]   หันซ้าย / หันขวา [องศา]   มองซ้าย / มองขวา [องศา]   มองตรง
  นั่ง [สูงเก้าอี้ ม.]     ลุก
ปรับละเอียด: ใส่ค่าในวงเล็บ เช่น  เดิน 4 (len=0.45 t=0.62)  ค่าอื่นดูหัวไฟล์ code_motion_engine.py
ตัวเลือก: --armature ชื่อ (ไฟล์ที่มีหลายตัว)   --no-preview   --dry-run (แปลคำสั่งอย่างเดียว)
ผลลัพธ์: motion.blend, preview.mp4, cues.json ใน --out   ไม่ทับไฟล์ตัวละครเดิม
ข้อจำกัด: พื้นเรียบ ยังไม่ทำท่าจับของ กอด เต้น นิ้วขยับ หรือผ้า/ผมพลิ้ว เริ่มเดินที่จุด 0 หันหน้าไป -Y
"""
import argparse, glob, json, os, re, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent; L=Path(os.environ['LOCALAPPDATA'])
ANGELO=L/'Programs/Angelo/Angelo.exe'

def parse(text):
    out=[]; look=None
    for raw in re.split(r',|แล้ว|\n',text):
        s=raw.strip()
        if not s: continue
        ex={k:float(v) for k,v in re.findall(r'(\w+)\s*=\s*(-?[\d.]+)',s)}; b=re.sub(r'\(.*?\)','',s).strip()
        m=re.fullmatch(r'([^\d\s]+(?:\s*[^\d\s]+)*?)\s*(\d+(?:\.\d+)?)?\s*(?:ก้าว|ครั้ง|องศา|วินาที|วิ)?',b)
        if not m: raise SystemExit('ไม่เข้าใจคำสั่ง: '+s)
        w=m[1].replace(' ',''); n=float(m[2]) if m[2] else None; right='ขวา' in w; c=None
        if w.startswith('มอง'):
            look=0 if 'ตรง' in w else (n or 30)*(-1 if right else 1); continue
        if w in('ยืน','หยุด','รอ'): c=dict(do='idle',sec=n or 1.)
        elif w=='เดิน': c=dict(do='walk',n=int(n or 4))
        elif w=='วิ่ง': c=dict(do='run',n=int(n or 6))
        elif w in('พุ่ง','วิ่งเร็ว','สปรินต์'): c=dict(do='dash',n=int(n or 6))
        elif w.startswith('ถอย'): c=dict(do='back',n=int(n or 1))
        elif w in('ก้าวซ้าย','ก้าวขวา'): c=dict(do='side',dir=-1 if right else 1,n=2*int(n or 1))
        elif w in('หันซ้าย','หันขวา','หมุนซ้าย','หมุนขวา'): a=n or 90; c=dict(do='turn',deg=-a if right else a,n=max(1,round(a/40)))
        elif w.startswith('นั่ง'): c=dict(do='sit',**({'seat':n} if n else {}))
        elif w.startswith('ลุก'): c=dict(do='stand')
        else: raise SystemExit('ไม่รู้จักคำสั่ง: '+w)
        if look is not None: c['look']=look; look=None
        c.update({k:int(v) if k in('n','dir','foot') else v for k,v in ex.items()}); out.append(c)
    if look is not None: out.append(dict(do='idle',sec=1.,look=look))
    if not out: raise SystemExit('ไม่มีคำสั่ง')
    if out[0]['do'] not in('idle','sit'): out.insert(0,dict(do='idle',sec=.5))
    if out[-1]['do']!='idle': out.append(dict(do='idle',sec=.8))
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--rig',required=True); p.add_argument('--cues',required=True); p.add_argument('--out',required=True); p.add_argument('--armature')
    p.add_argument('--no-preview',action='store_true'); p.add_argument('--dry-run',action='store_true'); a=p.parse_args()
    cues=parse(a.cues); print(json.dumps(cues,ensure_ascii=False))
    rig=Path(a.rig).resolve(); out=Path(a.out).resolve()
    if not rig.is_file(): raise SystemExit('ไม่พบไฟล์ตัวละคร: '+str(rig))
    if a.dry_run: return
    if out.exists() and any(out.iterdir()): raise SystemExit('โฟลเดอร์ผลลัพธ์มีไฟล์อยู่แล้ว ให้ตั้งชื่อใหม่: '+str(out))
    (out/'frames').mkdir(parents=True); cj=out/'cues.json'; cj.write_text(json.dumps(cues,ensure_ascii=False,indent=1),encoding='utf-8'); mb=out/'motion.blend'
    def run(blend,script,*args):
        r=subprocess.run([str(ANGELO),'-b','--factory-startup',str(blend),'--python-exit-code','5','-P',str(HERE/script),'--',*map(str,args)],capture_output=True,text=True,encoding='utf-8',errors='replace')
        if r.returncode: raise SystemExit((r.stdout+r.stderr)[-2500:])
        return r.stdout
    print(next(x for x in run(rig,'code_motion_engine.py',cj,mb,*([a.armature] if a.armature else [])).splitlines() if x.startswith('MOTION')))
    if not a.no_preview:
        run(mb,'code_motion_preview.py',out/'frames')
        ff=glob.glob(str(L/'Microsoft/WinGet/Packages/Gyan*/*/bin/ffmpeg.exe')); 
        subprocess.run([ff[0] if ff else 'ffmpeg','-y','-v','error','-framerate','30','-i',str(out/'frames/%04d.jpg'),'-c:v','libx264','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(out/'preview.mp4')],check=True)
    print('เสร็จ:',out)
if __name__=='__main__': main()
