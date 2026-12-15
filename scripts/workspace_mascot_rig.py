"""Procedural pixel puppet. Model outputs numeric animation instructions only.

No eval/exec, no model-created Python, no disk writes during animation.
The original atlas remains intact; new poses are rendered from layered art.
"""
from __future__ import annotations
import math
from pathlib import Path
from functools import lru_cache
from PIL import Image, ImageDraw

CHANNELS={"x":(-3,4),"lift":(0,10),"tilt":(-18,18),"head":(-22,22),
          "left_arm":(-155,110),"right_arm":(-110,155),
          "left_leg":(-42,35),"right_leg":(-35,42)}
NEUTRAL={k:0 for k in CHANNELS}
MAX_MS=5000
ACTIVITIES=("ball","drink","read","stretch","bow","wave")
BALL_CHANNELS={"ball_x":(6,49),"ball_y":(20,63)}
BALL_NEUTRAL={"ball_x":35,"ball_y":62}
DARK=(48,37,76,255)
PURPLE=(179,152,252,255)
SHADE=(120,83,185,255)
HIGHLIGHT=(229,217,255,255)
PINK=(255,132,149,255)
SKIN=(255,242,217,255)

def validate_program(value):
    if not isinstance(value,dict) or set(value) not in ({"type","keys"},{"type","keys","activity"}) or value["type"]!="rig":return None
    activity=value.get("activity")
    if "activity" in value and activity not in ACTIVITIES:return None
    channels={**CHANNELS,**(BALL_CHANNELS if activity=="ball" else {})}
    neutral={**NEUTRAL,**(BALL_NEUTRAL if activity=="ball" else {})}
    keys=value["keys"]
    if not isinstance(keys,list) or not 2<=len(keys)<=5:return None
    out=[];last=0;moving=False
    for key in keys:
        if not isinstance(key,dict) or "ms" not in key or set(key)-{"ms",*channels}:return None
        ms=key["ms"]
        if type(ms) is not int or not last+250<=ms<=MAX_MS:return None
        pose={**neutral,**key}
        for k,(a,b) in channels.items():
            if type(pose[k]) is not int or not a<=pose[k]<=b:return None
        moving=moving or any(pose[k]!=0 for k in CHANNELS)
        last=ms;out.append(pose)
    if not moving:return None
    # These constraints make the selected activity visibly different, rather
    # than labeling a generic dance with the name of a prop.
    if activity=="ball":
        if max(k["ball_x"] for k in out)-min(k["ball_x"] for k in out)<5 and max(k["ball_y"] for k in out)-min(k["ball_y"] for k in out)<6:return None
        if not any(k["right_leg"]<=-18 for k in out):return None
    if activity=="drink" and (not any(k["right_arm"]>=90 for k in out) or any(k["right_arm"]<0 for k in out)):return None
    if activity=="read" and not any(k["left_arm"]<=-25 and k["right_arm"]>=25 for k in out):return None
    if activity in ("drink","read","wave","stretch","bow") and any(k["lift"] or k["left_leg"] or k["right_leg"] for k in out):return None
    if activity=="wave" and not any(abs(k["left_arm"])>=85 or abs(k["right_arm"])>=85 for k in out):return None
    if activity=="stretch" and not any(k["left_arm"]>=70 and k["right_arm"]<=-70 for k in out):return None
    if activity=="bow" and not any(abs(k["tilt"])>=10 or abs(k["head"])>=14 for k in out):return None
    return {"type":"rig","keys":out,**({"activity":activity} if activity else {})}

def program_pose(program,ms):
    end=program["keys"][-1]["ms"]+650
    if ms<0 or ms>end:return None
    activity=program.get("activity")
    neutral={**NEUTRAL,**(BALL_NEUTRAL if activity=="ball" else {})}
    tail={**neutral}
    if activity=="ball":
        tail.update({k:program["keys"][-1][k] for k in BALL_CHANNELS})
    keys=[{"ms":0,**neutral},*program["keys"],{"ms":end,**tail}]
    for a,b in zip(keys,keys[1:]):
        if ms<=b["ms"]:
            f=(ms-a["ms"])/(b["ms"]-a["ms"]);f=f*f*(3-2*f)
            pose={k:a[k]+(b[k]-a[k])*f for k in neutral}
            if activity:pose["activity"]=activity
            return pose
    return None

def _tile(atlas,n,w):
    x,y=n%16*w,n//16*76
    return atlas.crop((x,y,x+w,y+76))

def stepped_wall(image):
    """Taper only the compact room's masonry, leaving moving sprites intact."""
    # Wall and floor have different palettes. Never trim the actor or ball.
    rows=((44,5,10,{(255,237,230),(251,218,207)}),
          (50,5,6,{(255,237,230)}),
          (56,5,4,{(255,228,217)}),
          (66,5,1,{(239,201,179)}),
          (71,3,3,{(250,226,207)}))
    pixels=image.load()
    for top,height,inset,colors in rows:
        for dy in range(height):
            cut=inset+int(dy in (0,height-1))
            for y in range(top+dy,image.height,76):
                for origin in range(0,image.width,104):
                    for x in range(origin,origin+cut):
                        if pixels[x,y][:3] in colors:pixels[x,y]=(0,0,0,0)


@lru_cache(maxsize=1)
def _assets():
    """Extract original head, and reconstruct only the pixels behind the actor."""
    path=Path(__file__).with_name("byte_compact.png")
    with Image.open(path) as atlas:
        standing=_tile(atlas,256,104).convert("RGBA")
        seated=_tile(atlas,0,104).convert("RGBA")
    # Head row bounds from standing source. Exclude adjacent chair.
    spans={16:(18,21),17:(17,22),18:(17,22),19:(17,22),20:(18,21),21:(18,20),
           22:(10,29),23:(8,31),24:(7,32),25:(6,33),26:(6,33),27:(5,34),
           28:(5,34),29:(5,34),30:(5,35),31:(4,36),32:(4,36),33:(4,36),
           34:(4,36),35:(4,36),36:(4,36),37:(5,35),38:(6,34),39:(6,33),
           40:(7,32),41:(8,31),42:(10,29)}
    head=Image.new("RGBA",(36,28))
    colors={DARK,PURPLE,SHADE,HIGHLIGHT,PINK,SKIN,(196,171,255,255),(255,250,241,255),(255,250,240,255)}
    mask=Image.new("1",standing.size);md=ImageDraw.Draw(mask)
    for y,(a,b) in spans.items():
        for x in range(a,b):
            pixel=standing.getpixel((x,y))
            if pixel in colors:
                head.putpixel((x-2,y-15),pixel);mask.putpixel((x,y),1)
    # Body and shoes are covered by the new rig. Mark exact robot-colored
    # pixels rather than wiping bricks or the chair.
    for y in range(43,64):
        for x in range(9,31):
            if standing.getpixel((x,y)) in colors:mask.putpixel((x,y),1)
    stage=standing.copy()
    # The same background is visible in the seated frame to the left.
    for y in range(15,64):
        for x in range(0,37):
            if not mask.getpixel((x,y)):continue
            old=seated.getpixel((x,y))
            if x<29 or old not in colors:
                stage.putpixel((x,y),old)
            else:
                # A few pixels of chair back were occluded in both frames.
                # Restore them using the original chair palette and silhouette.
                chair_left=34 if y<35 else 31 if y>=39 else 32
                if 32<=y<=51 and x>=chair_left:
                    stage.putpixel((x,y),DARK if x==chair_left else (192,153,219,255))
                else:
                    stage.putpixel((x,y),standing.getpixel((max(0,x-20),y)) if standing.getpixel((max(0,x-20),y)) not in colors else (0,0,0,0))
    stepped_wall(stage)
    return stage,head

def _round_pt(p):return tuple(round(v) for v in p)

def _rotate(point,degrees):
    a=math.radians(degrees);x,y=point
    return x*math.cos(a)-y*math.sin(a),x*math.sin(a)+y*math.cos(a)

def _add(a,b):return a[0]+b[0],a[1]+b[1]

def render_pose(pose,width=104,background="white"):
    """Generate a fresh pixel-art frame by rotating individual joint geometry."""
    stage,head=_assets()
    rig=Image.new("RGBA",(104,76))
    d=ImageDraw.Draw(rig)
    hip=(21+pose["x"],52-pose["lift"])
    tilt=pose["tilt"]
    def body(p):return _add(hip,_rotate(p,tilt))
    def poly(points,fill):
        d.polygon([_round_pt(body(p)) for p in points],fill=fill,outline=DARK)
    def limb(anchor,angle,length,wide,color,end_color,leg=False):
        a=body(anchor);b=_add(a,_rotate((0,length),tilt+angle))
        d.line([_round_pt(a),_round_pt(b)],fill=DARK,width=wide+2)
        d.line([_round_pt(a),_round_pt(b)],fill=color,width=wide)
        x,y=_round_pt(b)
        if leg:
            d.rounded_rectangle((x-4,y-1,x+4,y+4),radius=2,fill=end_color,outline=DARK,width=1)
            d.line((x-2,y,x+2,y),fill=HIGHLIGHT)
        else:
            d.ellipse((x-3,y-3,x+3,y+3),fill=end_color,outline=DARK,width=1)
        return x,y
    # Shoes and legs are below the torso; arms and mittens are independent.
    limb((-5,0),pose["left_leg"],7,5,SHADE,PURPLE,True)
    limb((5,0),pose["right_leg"],7,5,SHADE,PURPLE,True)
    poly([(-10,-10),(10,-10),(9,1),(-9,1)],PURPLE)
    poly([(-5,-9),(5,-9),(5,-2),(-5,-2)],SKIN)
    poly([(-1,-8),(1,-8),(1,-4),(-1,-4)],PINK)
    left=limb((-9,-8),pose["left_arm"],7,4,PURPLE,PINK)
    right=limb((9,-8),pose["right_arm"],7,4,PURPLE,PINK)
    # Use the authentic head artwork, not a new facial design.
    center=body((0,-23))
    h=head.rotate(-(tilt+pose["head"]),resample=Image.Resampling.NEAREST,expand=True)
    rig.alpha_composite(h,(round(center[0]-h.width/2),round(center[1]-h.height/2)))
    # New prop pixels are generated with the same pixel-art palette. They
    # are independent of the sprite atlas, driven by the model's keyframes.
    activity=pose.get("activity")
    d=ImageDraw.Draw(rig)
    if activity=="ball":
        x,y=round(pose["ball_x"]),round(pose["ball_y"])
        d.ellipse((x-4,y-4,x+4,y+4),fill=(84,205,176,255),outline=DARK,width=1)
        d.rectangle((x-2,y-2,x,y),fill=(229,255,238,255))
        d.point((x+2,y+2),fill=(55,132,111,255))
    elif activity=="drink":
        x,y=right[0],right[1]-3
        d.rounded_rectangle((x+3,y-2,x+7,y+3),radius=2,outline=DARK,width=1,fill=(255,211,145,255))
        d.rounded_rectangle((x-4,y-4,x+4,y+5),radius=2,fill=(255,211,145,255),outline=DARK,width=1)
        d.line((x-3,y-3,x+3,y-3),fill=(131,71,68,255),width=2)
        if pose["right_arm"]>=90:
            d.point((x-1,y-7),fill=(255,250,241,255))
            d.point((x+2,y-8),fill=(255,250,241,255))
    elif activity=="read":
        x=round((left[0]+right[0])/2);y=round((left[1]+right[1])/2)-1
        d.polygon([(x-9,y-5),(x,y-3),(x+9,y-5),(x+8,y+5),(x,y+7),(x-8,y+5)],fill=(255,242,217,255),outline=DARK)
        d.line((x,y-3,x,y+6),fill=SHADE,width=1)
        for xx in (x-6,x+2):
            d.line((xx,y,xx+3,y+1),fill=(173,159,204,255))
            d.line((xx,y+3,xx+3,y+4),fill=(173,159,204,255))
    # Preserve the background and never let the puppet leave the canvas.
    combined=stage.copy();combined.alpha_composite(rig)
    if width==180:
        # Wider original UI variant has the same 76-pixel height; keep art
        # native size and centered rather than stretching the character.
        wide=Image.new("RGBA",(180,76));wide.alpha_composite(combined,(38,0));combined=wide
    elif width!=104:raise ValueError("unsupported sprite size")
    result=Image.new("RGB",combined.size,background)
    result.paste(combined,mask=combined.getchannel("A"))
    return result


def room_festival(instant=None):
    """Fixed-date decoration windows in Thailand, independent of host timezone."""
    from datetime import datetime,timezone,timedelta
    thai=timezone(timedelta(hours=7))
    now=datetime.now(thai) if instant is None else instant.astimezone(thai)
    day=now.month*100+now.day
    if day>=1228 or day<=105:return "new_year"
    if 210<=day<=214:return "valentine"
    if 410<=day<=415:return "songkran"
    if 810<=day<=812:return "thai_mothers_day"
    if 1025<=day<=1031:return "halloween"
    if 1214<=day<=1227:return "christmas"
    return ""


def room_garland(festival,width=104):
    """A native-resolution garland above the actor, left of the bookshelf."""
    im=Image.new("RGBA",(width,18))
    if not festival:return im
    d=ImageDraw.Draw(im)
    palettes={
        "new_year":("#ffcf50","#ef7ca2","#70e2de"),
        "valentine":("#ff709b","#ffd4e1","#ed497c"),
        "songkran":("#44ccec","#fff7d9","#ffbd54"),
        "thai_mothers_day":("#fffdf3","#90daff","#78c49c"),
        "halloween":("#ff983d","#b990fc","#fbe6a0"),
        "christmas":("#ee5365","#54c68b","#ffdb65")}
    colors=palettes[festival]
    span=width-45
    def cord(x):return round(1+4*math.sin(math.pi*x/span))
    d.line([(x,cord(x)) for x in range(span+1)],fill="#513967")
    patterns={
        "christmas":("...y...","..ggg..","...g...","..ggg..",".ggggg.","..ggg..",".gggrg.","ggggggg","...b..."),
        "valentine":(".rr.rr.","rprrrrr","rrrrrrr",".rrrrr.","..rrr..","...r..."),
        "songkran":("...c...","..ccc..","..ccc..",".cwccc.","cwwcccc","cwwccca",".cccaa.","..aaa.."),
        "thai_mothers_day":("..www..","..www..","wwwwwww","wwwywww",".wwwww.","..w.w..",".g...g."),
        "halloween":("...g...","..g....",".ooooo.","ooooooo","obooobo","ooohooo",".obobo.","..ooo.."),
        "new_year":("...y...","...y...","..yyy..","yywwwyy","..yyy..","...y...","...y...")}
    ink=dict(y="#ffda55",g="#33b77e",r="#f74969",p="#ffd5e6",b="#52364b",
             c="#44ccec",w="#fffbea",a="#358be2",o="#ff9138",h="#ffd245")
    for i,x in enumerate(range(5,span-2,8)):
        y=cord(x)+1
        if i%2:
            d.line((x,y,x,y+1),fill=DARK)
            d.rectangle((x-1,y+2,x+1,y+4),fill=colors[i%3],outline=None)
            d.point((x,y+2),fill="white")
            continue
        pixels={(x-3+u,y+2+v):ink[ch] for v,row in enumerate(patterns[festival])
                for u,ch in enumerate(row) if ch!="."}
        d.line((x,y,x,y+1),fill=DARK)
        for a,b in pixels:
            for dx,dy in ((0,-1),(0,1),(-1,0),(1,0)):d.point((a+dx,b+dy),fill=DARK)
        for pos,color in pixels.items():d.point(pos,fill=color)
    return im
