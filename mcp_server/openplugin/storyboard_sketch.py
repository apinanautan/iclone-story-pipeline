"""Deterministic preproduction storyboard sketches, not native viewport or QA."""
from pathlib import Path
import hashlib
import html
import json
import math
import os
import re
import shutil
import tempfile
import unicodedata

VERSION = "sketch-v3-classic-overview"
MAX_SHOTS = 200
DPI = 300
SCALE = 3
BASE_ART = (768, 432)
PANEL = (800*SCALE, 586*SCALE)
ART = tuple(v*SCALE for v in BASE_ART)
GAP = 12*SCALE
COLORS = ("#ae7984", "#62879a", "#b49b62", "#8879a7", "#7a9b82", "#b88162")
INK = "#f4eee6"
MUTED = "#b9c3ce"
BG = "#191f28"

def running_process_stamp(pid):
    """Read-only Win32 identity/liveness for a dedicated storyboard CLI call.
    PID reuse cannot turn an old receipt into a running status.
    """
    if os.name!="nt" or type(pid) is not int or not 0<pid<2**32:return None
    import ctypes
    from ctypes import wintypes as w
    try:
        k=ctypes.WinDLL("kernel32",use_last_error=True)
        k.OpenProcess.argtypes=(w.DWORD,w.BOOL,w.DWORD);k.OpenProcess.restype=w.HANDLE
        k.CloseHandle.argtypes=(w.HANDLE,);k.CloseHandle.restype=w.BOOL
        k.WaitForSingleObject.argtypes=(w.HANDLE,w.DWORD);k.WaitForSingleObject.restype=w.DWORD
        k.GetProcessTimes.argtypes=(w.HANDLE,ctypes.POINTER(w.FILETIME),ctypes.POINTER(w.FILETIME),ctypes.POINTER(w.FILETIME),ctypes.POINTER(w.FILETIME));k.GetProcessTimes.restype=w.BOOL
        h=k.OpenProcess(0x1000|0x100000,False,pid)
        if not h:return None
        try:
            if k.WaitForSingleObject(h,0)!=258:return None
            a,b,c,d=(w.FILETIME() for _ in range(4))
            if not k.GetProcessTimes(h,ctypes.byref(a),ctypes.byref(b),ctypes.byref(c),ctypes.byref(d)):return None
            if k.WaitForSingleObject(h,0)!=258:return None
            return f"{a.dwHighDateTime:08x}{a.dwLowDateTime:08x}"
        finally:k.CloseHandle(h)
    except (OSError,ValueError,AttributeError):return None


def _inside(root, path):
    p = path.resolve()
    if root not in p.parents:
        raise ValueError("Path outside project")
    return p

def _safe_story(story):
    if (not isinstance(story,str) or not story.strip() or len(story)>128
        or story.startswith("_") or story in (".","..") or story.endswith((" ","."))
        or any(ord(c)<32 or c in '/\\:*?"<>|' for c in story)):
        raise ValueError("Select an exact registered story")
    return story

def _load(root,story,part,shot):
    _safe_story(story)
    if type(part) is not int or part<1:raise ValueError("Positive integer part required")
    rp=_inside(root,root/"stories"/(story+".json"))
    sp=_inside(root,root/"parts"/f"{story}_{part}.json")
    if not rp.is_file() or not sp.is_file():raise ValueError("Existing story and planned Part Spec required; prepare the actual plan first")
    if rp.stat().st_size>8_000_000 or sp.stat().st_size>8_000_000:raise ValueError("Plan source too large")
    rb,sb=rp.read_bytes(),sp.read_bytes()
    registry=json.loads(rb.decode("utf-8-sig"));spec=json.loads(sb.decode("utf-8-sig"))
    if registry.get("name")!=story or spec.get("story")!=story or str(spec.get("part"))!=str(part):
        raise ValueError("Story/part identity mismatch")
    if sum(isinstance(x,dict) and str(x.get("n"))==str(part) for x in registry.get("parts",[]))!=1:
        raise ValueError("Part missing or ambiguous in registry")
    fps=spec.get("fps",60)
    if type(fps) not in (int,float) or not math.isfinite(fps) or not 0<fps<=240:raise ValueError("Invalid plan FPS")
    shots=spec.get("shots")
    if not isinstance(shots,list) or not 1<=len(shots)<=MAX_SHOTS:raise ValueError("Existing shot list required (1..200)")
    ids=set();prev=-1;selected=[]
    if not isinstance(shot,str):raise ValueError("Shot must be an exact ID or empty")
    for s in shots:
        sid=s.get("id") if isinstance(s,dict) else None
        if not isinstance(sid,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",sid) or sid.casefold() in ids:
            raise ValueError("Invalid/duplicate shot ID")
        ids.add(sid.casefold())
        f=s.get("frames")
        if not isinstance(f,list) or len(f)!=2 or any(type(x) is not int for x in f) or not prev<f[0]<=f[1] or f[0]<0:
            raise ValueError("Invalid/overlapping shot frames: "+sid)
        prev=f[1]
        if s.get("kind")=="transcript_draft" or not str(s.get("subject") or "").strip():
            raise ValueError("Shot direction not planned: "+sid)
        if not shot or sid==shot:selected.append(s)
    if not selected:raise ValueError("Exact requested shot not in plan")
    sha=hashlib.sha256(sb).hexdigest()
    revision=hashlib.sha256(VERSION.encode()+b"\0"+rb+b"\0"+sb+b"\0"+shot.encode()).hexdigest()[:20]
    return spec,selected,float(fps),rp,sp,rb,sb,sha,revision

def _text(v):
    if isinstance(v,str):return v.strip()
    if type(v) in (int,float):return str(v)
    return ""

def _actor_layout(s):
    """Use explicit plan positions; unspecified/relative positions stay illustrative."""
    actors=s.get("acting")
    actors=actors if isinstance(actors,list) else []
    out=[];warnings=[]
    for a in actors:
        if not isinstance(a,dict) or not _text(a.get("actor")):continue
        name=_text(a["actor"]);pos=_text(a.get("screen_position"));low=pos.lower()
        if a.get("visible") is False or any(x in low for x in ("offscreen","off-screen","out of frame","\u0e19\u0e2d\u0e01\u0e01\u0e23\u0e2d\u0e1a","\u0e19\u0e2d\u0e01\u0e40\u0e1f\u0e23\u0e21")):continue
        left=any(x in low for x in ("left","\u0e0b\u0e49\u0e32\u0e22"))
        right=any(x in low for x in ("right","\u0e02\u0e27\u0e32"))
        center=any(x in low for x in ("center","centre","\u0e01\u0e25\u0e32\u0e07"))
        side="left" if left and not right else "right" if right and not left else "center" if center and not left and not right else "unspecified"
        pose=_text(a.get("start_pose")).lower()
        posture="seated" if any(x in pose for x in ("sit","seated","\u0e19\u0e31\u0e48\u0e07")) else "kneel" if any(x in pose for x in ("kneel","\u0e04\u0e38\u0e01\u0e40\u0e02\u0e48\u0e32")) else "lying" if any(x in pose for x in ("lying","lie down","\u0e19\u0e2d\u0e19")) else "standing" if any(x in pose for x in ("stand","walk","\u0e22\u0e37\u0e19","\u0e40\u0e14\u0e34\u0e19")) else "unspecified"
        if side=="unspecified":warnings.append(name+": screen position illustrative")
        if posture=="unspecified":warnings.append(name+": pose schematic only")
        out.append({"name":name,"position":side,"pose":posture,"source_position":pos,
                    "source_pose":_text(a.get("start_pose")),"action":_text(a.get("action"))})
    if not out and not s.get("no_cast_reason"):warnings.append("No visible actor placement recorded")
    # Order by screen-side and preserve actor order within each group.
    rank={"left":0,"unspecified":1,"center":1,"right":2}
    out.sort(key=lambda a:rank[a["position"]])
    return out,warnings

def _font(size,bold=False):
    from PIL import ImageFont
    size*=SCALE
    base=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
    name="tahomabd.ttf" if bold else "tahoma.ttf"
    if not (base/name).is_file():
        # Test/non-Windows fallback; Windows uses existing installed Thai font.
        name="DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        return ImageFont.truetype(name,size)
    return ImageFont.truetype(str(base/name),size)

def _clusters(s):
    out=[]
    for c in s:
        if out and (unicodedata.combining(c) or unicodedata.category(c) in ("Mn","Mc")):out[-1]+=c
        else:out.append(c)
    return out

def _wrap(d,s,font,width,lines):
    s=" ".join(_text(s).split());out=[];cur=""
    for c in _clusters(s):
        if cur and d.textlength(cur+c,font=font)>width:
            out.append(cur.rstrip());cur=""
            if len(out)==lines:
                while out[-1] and d.textlength(out[-1]+"...",font=font)>width:out[-1]="".join(_clusters(out[-1])[:-1])
                out[-1]+="...";return out
        cur+=c
    if cur:out.append(cur)
    return out[:lines]

def _write_lines(d,text,x,y,font,width,n,fill=INK,step=23):
    for i,line in enumerate(_wrap(d,text,font,width,n)):
        d.text((x,y+i*step),line,font=font,fill=fill)

class _ScaledDraw:
    """Draw real high-resolution lines and glyphs in the original layout units."""
    def __init__(self,image):
        from PIL import ImageDraw
        self.draw=ImageDraw.Draw(image)
    def _coords(self,xy):return tuple(round(v*SCALE) for v in xy)
    def _shape(self,name,xy,**kw):
        for key in ("width","radius"):
            if key in kw:kw[key]*=SCALE
        return getattr(self.draw,name)(self._coords(xy),**kw)
    def rectangle(self,xy,**kw):return self._shape("rectangle",xy,**kw)
    def line(self,xy,**kw):return self._shape("line",xy,**kw)
    def ellipse(self,xy,**kw):return self._shape("ellipse",xy,**kw)
    def rounded_rectangle(self,xy,**kw):return self._shape("rounded_rectangle",xy,**kw)
    def text(self,xy,text,**kw):return self.draw.text(self._coords(xy),text,**kw)
    def textlength(self,text,**kw):return self.draw.textlength(text,**kw)/SCALE

def _speech_snapshot(root,spec):
    """Reuse canonical audio/beat mapping, never infer from the drawn actors."""
    import wave
    try:
        from mcp_server.openplugin import storyboard_plan as bp
    except ImportError:
        from openplugin import storyboard_plan as bp
    def stamp():
        if not isinstance(spec.get("wav"),str) or not spec["wav"]:return None
        wav=bp.expand(root,spec["wav"]);tr=wav.with_suffix(".json")
        def meta(p):
            if not p.is_file():return None
            st=p.stat();return [str(p.resolve()),st.st_size,st.st_mtime_ns]
        return {"wav":meta(wav),"transcript":meta(tr),"transcript_sha256":_hash(tr) if tr.is_file() else None}
    try:
        before=stamp()
        try:_,_,_,segments=bp.source(root,spec);valid=True
        except (OSError,ValueError,KeyError,TypeError,EOFError,wave.Error):segments=[];valid=False
        if stamp()!=before:raise RuntimeError("Audio source changed while reading speech plan")
    except (OSError,ValueError,KeyError,TypeError):
        before=None;segments=[];valid=False
    return {"sources":before,"speech_requirements":bp.speech_requirements(spec,segments,valid)}

def _draw_panel(s,fps,actors,warnings,palette,lip_windows=()):
    from PIL import Image,ImageDraw
    im=Image.new("RGB",PANEL,BG);d=_ScaledDraw(im)
    title,body,small=_font(20,True),_font(18),_font(14)
    a,b=s["frames"];size=_text(s.get("size")) or "?"
    lens=_text(s.get("focal")) or "?"
    label=f"{s['id']}   {a/fps:06.2f}-{(b+1)/fps:06.2f}s   {size}   {lens} mm"
    _write_lines(d,label,16,10,title,768,1)
    art=Image.new("RGB",ART,"#68725d");ad=_ScaledDraw(art)
    W,H=BASE_ART
    ad.rectangle((0,int(H*.70),W,H),fill="#ad9278")
    ad.line((0,int(H*.70),W,int(H*.70)),fill="#827662",width=2)
    # Diagram camera framing, not a claim of exact 3D composition.
    size=size.upper()
    close=size in ("CU","ECU","MCU","CLOSE","CLOSE-UP","BCU")
    wide=size in ("WS","EWS","EST","LS","WIDE","FULL","FS")
    height=H*(1.12 if close else .63 if wide else .87)
    count=len(actors)
    for i,actor in enumerate(actors):
        # Slots prevent overlap for multiple actors; side order is source-derived.
        side=actor["position"]
        x=W*(i+1)/(count+1) if count>1 else W*({"left":.30,"right":.70}.get(side,.50))
        h=min(height,W/max(1,count)*2.2)
        seated=actor["pose"] in ("seated","kneel")
        ground=H*.93
        if seated:h*=.78
        col=palette[actor["name"]];head=h*.125;bw=h*.245
        if actor["pose"]=="lying":
            cy=H*.78;length=min(h*.8,W/max(count,1)*.8)
            ad.rounded_rectangle((x-length*.35,cy-bw*.42,x+length*.48,cy+bw*.42),radius=max(2,int(bw*.3)),fill=col)
            ad.ellipse((x-length*.35-head*1.6,cy-head,x-length*.35+head*.4,cy+head),fill="#d3ae94")
        else:
            top=ground-h
            if close:top=max(H*.08,top)
            cy=top+head;ty=cy+head*.8
            end=ground if not seated else ground-h*.12
            ad.rounded_rectangle((x-bw*.5,ty,x+bw*.5,end),radius=max(2,int(bw*.22)),fill=col)
            ad.ellipse((x-head,cy-head,x+head,cy+head),fill="#d3ae94")
            if seated:
                ad.rounded_rectangle((x-bw*.5,ground-h*.16,x+bw*.7,ground),radius=max(2,int(bw*.14)),fill=col)
        badge_y=min(H-19,max(18,int(ground)-20))
        ad.ellipse((x-14,badge_y-14,x+14,badge_y+14),fill="#222b32")
        ad.text((x,badge_y),str(i+1),anchor="mm",font=small,fill=INK)
    if not actors:ad.text((W/2,H/2),"NO VISIBLE CAST PLACEMENT",font=body,anchor="mm",fill=INK)
    im.paste(art,(16*SCALE,43*SCALE))
    d.rectangle((15,42,784,475),outline="#8b9686",width=1)
    _write_lines(d,_text(s.get("subject")),16,483,body,768,2,step=22)
    legend="   ".join(f"{i+1} {a['name']}" for i,a in enumerate(actors))
    _write_lines(d,legend or "No visible actor",16,531,small,768,2,MUTED,step=18)
    footer="SKETCH ONLY / "+("ILLUSTRATIVE PLACEMENT" if warnings else "PLAN DIAGRAM")
    if lip_windows:footer+="   |   LIP SYNC: "+str(len(lip_windows))+" planned window(s)"
    _write_lines(d,footer,16,568,_font(11,True),768,1,"#d9b77a")
    return im

def _hash(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def _overview_references(root, shots):
    """Use only the image already bound to this shot, not unrelated files."""
    refs={}
    for shot in shots:
        raw=shot.get("board_image")
        if not isinstance(raw,str) or not raw.strip():
            continue
        try:
            p=_inside(root,root/raw)
            if p.suffix.lower() in (".jpg",".jpeg",".png",".webp") and p.is_file() and p.stat().st_size<=12_000_000:
                refs[shot["id"]]=(p,_hash(p))
        except (ValueError,OSError):
            continue
    return refs


def _compose_overview(stage, story, part, shots, fps, references):
    from PIL import Image,ImageDraw,ImageOps
    gallery=[]
    fallback_count=0
    for start in range(0,len(shots),12):
        chunk=shots[start:start+12]
        rows=math.ceil(len(chunk)/2)
        board=Image.new("RGB",(1640,160+rows*515),"#171e1b")
        d=ImageDraw.Draw(board)
        title,heading,caption,timing=_font(17,True),_font(10),_font(10,True),_font(8)
        d.text((36,26),f"{story}  |  สตอรี่บอร์ดท่อน {part}",font=title,fill="#faf1db",embedded_color=False)
        subtitle=f"{len(shots)} ช็อต  •  {(shots[-1]['frames'][1]+1)/fps:.2f} วิ  •  ภาพร่างกำกับ"
        if len(shots)>12:subtitle+=f"  •  หน้า {start//12+1}"
        d.text((39,88),subtitle,font=heading,fill="#b7c1ac")
        for number,shot in enumerate(chunk):
            sid=shot["id"];x=40+800*(number%2);y=150+515*(number//2)
            art=None
            ref=references.get(sid)
            if ref:
                try:
                    with Image.open(ref[0]) as im:
                        if im.width*im.height<=25_000_000:
                            art=ImageOps.contain(im.convert("RGB"),(760,428),Image.Resampling.LANCZOS)
                except (OSError,ValueError,Image.DecompressionBombError):
                    pass
            if art is None:
                fallback_count+=1
                with Image.open(stage/(sid+".png")) as im:
                    art=im.crop((16*SCALE,43*SCALE,16*SCALE+ART[0],43*SCALE+ART[1])).resize((760,428),Image.Resampling.LANCZOS).convert("RGB")
            d.rectangle((x-2,y-2,x+761,y+429),fill="#756e60")
            d.rectangle((x,y,x+759,y+427),fill="#28302d")
            board.paste(art,(x+(760-art.width)//2,y+(428-art.height)//2))
            d.rounded_rectangle((x+10,y+10,x+101,y+41),radius=5,fill="#252d2a")
            d.text((x+18,y+12),f"C{start+number+1:02d}",font=timing,fill="#fff2dc")
            subject=_text(shot.get("subject"))
            if d.textlength(subject,font=caption)>750:
                chunks=_clusters(subject)
                while chunks and d.textlength("".join(chunks)+"…",font=caption)>750: chunks.pop()
                subject="".join(chunks)+"…"
            d.text((x,y+434),subject,font=caption,fill="#fff3dc")
            a,b=shot["frames"]
            label=f"{a/fps:05.2f}–{(b+1)/fps:05.2f} วิ  /  {_text(shot.get('size')) or '?'} {_text(shot.get('focal')) or '?'} mm  /  F{a:04d}–{b:04d}"
            d.text((x,y+475),label,font=timing,fill="#afbdab")
        name=f"overview_{start//12+1:02d}.jpg"
        board.save(stage/name,quality=92,subsampling=0,optimize=True)
        gallery.append(name)
    if len(gallery)==1:
        return gallery[0],gallery,fallback_count
    index="overview.html"
    (stage/index).write_text('<!doctype html><html lang="th"><meta charset="utf-8"><title>Storyboard</title>'
        '<style>body{background:#171e1b;margin:0}img{display:block;width:min(100%,1640px);height:auto;margin:0 auto 16px}</style>'
        +''.join(f'<img src="{name}" alt="Storyboard page {i+1}">' for i,name in enumerate(gallery))+'</html>',encoding="utf-8")
    return index,gallery+[index],fallback_count


def _reuse(folder,sha,revision,ids):
    m=folder/"manifest.json"
    if not m.is_file():raise ValueError("Existing sketch output incomplete; preserve it")
    j=json.loads(m.read_text(encoding="utf-8"))
    if j.get("revision")!=revision or j.get("source_sha256")!=sha or j.get("shot_ids")!=ids:
        raise ValueError("Existing sketch identity mismatch; preserve it")
    for name,digest in j.get("files",{}).items():
        if not isinstance(name,str) or Path(name).name!=name:raise ValueError("Unsafe sketch manifest")
        p=_inside(folder,folder/name)
        if not p.is_file() or _hash(p)!=digest:raise ValueError("Existing sketch changed; preserve it")
    if ("index.html" not in j.get("files",{}) or j.get("overview_file") not in j.get("files",{})
            or any(s+".png" not in j.get("files",{}) for s in ids)):
        raise ValueError("Incomplete sketch manifest")
    return j

def run(root,story,part,shot="",action="generate"):
    """Fixed local output root, exact existing plan, immutable generated revisions."""
    if action not in ("inspect","generate"):raise ValueError("Use inspect or generate")
    root=Path(root).resolve()
    spec,shots,fps,rp,sp,rb,sb,sha,rev=_load(root,story,part,shot)
    lookup=_overview_references(root,shots)
    refs_digest={k:v[1] for k,v in lookup.items()}
    speech_snapshot=_speech_snapshot(root,spec)
    speech=speech_snapshot["speech_requirements"]
    rev=hashlib.sha256((rev+json.dumps([speech_snapshot,refs_digest],sort_keys=True,ensure_ascii=False)).encode("utf-8")).hexdigest()[:20]
    ids=[s["id"] for s in shots]
    folder=_inside(root,root/"workspace_outputs/storyboard_sketches"/story/f"part-{part}"/rev)
    result={"ok":True,"action":action,"story":story,"part":part,"shot_count":len(ids),"shot_ids":ids,
            "source_sha256":sha,"revision":rev,"scene_changed":False,"qa_pass":False,
            "credit_used":False,"reference_only":True,"style":VERSION,"dpi":DPI,"panel_pixels":list(PANEL),"speech_requirements":speech}
    if action=="inspect":
        return dict(result,status="available" if folder.is_dir() else "ready_to_generate",output_exists=folder.is_dir())
    if folder.exists():
        m=_reuse(folder,sha,rev,ids)
        return dict(result,status="reused",html=str(folder/"index.html"),manifest=str(folder/"manifest.json"),pages=m["pages"],overview=str(folder/m["overview_file"]),overview_fallback_shots=m["overview_fallback_shots"])
    from PIL import Image
    folder.parent.mkdir(parents=True,exist_ok=True)
    # Recheck final location after creation, including junction resolution.
    folder=_inside(root,folder)
    stage=Path(tempfile.mkdtemp(prefix=".sketch-",dir=folder.parent))
    try:
        entries=[];pages=[];files={}
        layouts=[_actor_layout(s) for s in shots]
        names=sorted({a["name"] for actors,_ in layouts for a in actors})
        palette={n:COLORS[int(hashlib.sha256(n.encode()).hexdigest(),16)%len(COLORS)] for n in names}
        cards=[]
        for s,(actors,warnings) in zip(shots,layouts):
            name=s["id"]+".png";p=stage/name
            lip_windows=[w for w in speech.get("windows",[]) if w.get("shot")==s["id"]]
            im=_draw_panel(s,fps,actors,warnings,palette,lip_windows);im.save(p,dpi=(DPI,DPI))
            files[name]=_hash(p)
            a,b=s["frames"]
            entries.append({"shot":s["id"],"file":name,"frames":[a,b],"seconds":[a/fps,(b+1)/fps],"actors":actors,"warnings":warnings,"lip_sync_windows":lip_windows,
                            "camera":{"size":s.get("size"),"focal":s.get("focal"),"angle":s.get("angle"),"move_cm":s.get("move"),"dof":s.get("dof")}})
            e=html.escape
            notes={"scene":s.get("scene") or spec.get("scene"),"subject":s.get("subject"),"framing":s.get("framing"),"angle":s.get("angle"),"camera_move_cm":s.get("move"),"camera_move_note":s.get("camera_move_note"),"props":s.get("props"),"acting":s.get("acting"),"lighting_note":s.get("lighting_note"),"lip_sync_windows":lip_windows,"warnings":warnings}
            cards.append(f'<article><img src="{e(name)}" alt="{e(s["id"])}"><details><summary>Shot plan / notes</summary><pre>{e(json.dumps(notes,ensure_ascii=False,indent=2))}</pre></details></article>')
        for first in range(0,len(ids),6):
            chunk=ids[first:first+6];cols=min(2,len(chunk));rows=math.ceil(len(chunk)/cols)
            sheet=Image.new("RGB",(cols*PANEL[0]+(cols+1)*GAP,rows*PANEL[1]+(rows+1)*GAP),"#10151c")
            for i,sid in enumerate(chunk):
                with Image.open(stage/(sid+".png")) as im:sheet.paste(im,(GAP+(i%cols)*(PANEL[0]+GAP),GAP+(i//cols)*(PANEL[1]+GAP)))
            name=f"sheet_{first//6+1:02d}.png";sheet.save(stage/name,dpi=(DPI,DPI));pages.append(name);files[name]=_hash(stage/name)
        e=html.escape
        doc='<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Storyboard sketch</title><style>body{background:#10151c;color:#f4eee6;font:16px Tahoma,sans-serif;margin:22px}header{max-width:1650px;margin:auto}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,600px),1fr));gap:16px;max-width:1650px;margin:auto}article{background:#191f28;padding:8px;border-radius:6px}img{width:100%;display:block}pre{white-space:pre-wrap;overflow-wrap:anywhere}a{color:#b9d9f3}small{color:#d9b77a}@media print{body{margin:0}article{break-inside:avoid}details{display:none}}</style>'
        doc+=f"<header><h1>{e(story)} / Part {part} - Storyboard sketch</h1><p>{len(ids)} shots | {fps:g} fps | {PANEL[0]} x {PANEL[1]} px / {DPI} DPI | {e(rev)}</p><p>Lip Sync plan: {e(speech.get('status','unknown'))} | {len(speech.get('windows',[]))} planned windows across part; speaker/timing verification still required.</p><p><small>Plan-only diagrams. Not actual scene, production approval, or visual QA. Unspecified placement is illustrative.</small></p><p>"+ " | ".join(f'<a href="{n}">Sheet {i+1}</a>' for i,n in enumerate(pages))+"</p></header><main>"+"".join(cards)+"</main></html>"
        (stage/"index.html").write_text(doc,encoding="utf-8");files["index.html"]=_hash(stage/"index.html")
        overview,overview_files,overview_fallback_shots=_compose_overview(stage,story,part,shots,fps,lookup)
        files.update({name:_hash(stage/name) for name in overview_files})
        manifest={**result,"overview_file":overview,"overview_fallback_shots":overview_fallback_shots,"status":"generated","source":str(sp.relative_to(root)),"entries":entries,"pages":pages,"files":files}
        (stage/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
        if (rp.read_bytes()!=rb or sp.read_bytes()!=sb or _speech_snapshot(root,spec)!=speech_snapshot
                or {k:v[1] for k,v in _overview_references(root,shots).items()}!=refs_digest):
            raise RuntimeError("Plan or audio source changed during sketch generation; no output published")
        try:stage.rename(folder)
        except OSError:
            if not folder.is_dir():raise
            m=_reuse(folder,sha,rev,ids)
            return dict(result,status="reused",html=str(folder/"index.html"),manifest=str(folder/"manifest.json"),pages=m["pages"],overview=str(folder/m["overview_file"]),overview_fallback_shots=m["overview_fallback_shots"])
        return dict(result,status="generated",html=str(folder/"index.html"),manifest=str(folder/"manifest.json"),pages=pages,overview=str(folder/overview),overview_fallback_shots=overview_fallback_shots)
    finally:
        if stage.exists():shutil.rmtree(stage)
