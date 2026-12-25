"""Read-only post-render video QA. Decode every frame once, group evidence, never approve a shot."""
import argparse
import csv
import html
import json
import math
import subprocess
import sys
import tempfile
import time
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

try:
    from .paths import ffmpeg
except ImportError:
    from paths import ffmpeg


def probe(src):
    p = subprocess.run([ffmpeg("ffprobe"), "-v", "error", "-select_streams", "v:0",
                        "-show_streams", "-show_format", "-of", "json", str(src)],
                       capture_output=True, text=True, check=True, timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    data = json.loads(p.stdout)
    if not data.get("streams"):
        raise ValueError("No video stream")
    row = data["streams"][0]
    fps = float(Fraction(row.get("avg_frame_rate", "0/1")))
    if not math.isfinite(fps) or fps <= 0 or row.get("width", 0) < 1 or row.get("height", 0) < 1:
        raise ValueError("Invalid video dimensions/frame rate")
    count = str(row.get("nb_frames", ""))
    return fps, int(count) if count.isdigit() and int(count) > 0 else None, row["width"], row["height"]


def load_profile(path=None):
    """Optional known cuts and shot-specific RGB region checks; nothing executable."""
    if path is None:
        return set(), ()
    path = Path(path)
    if path.stat().st_size > 65536:
        raise ValueError("QA profile exceeds 64 KB")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    cuts, regions = data.get("cuts", []), data.get("regions", [])
    if not isinstance(cuts, list) or len(cuts) > 4000 or any(type(n) is not int or n < 1 for n in cuts):
        raise ValueError("cuts: use positive, zero-based cut frame numbers")
    if not isinstance(regions, list) or len(regions) > 64:
        raise ValueError("Up to 64 named regions")
    seen = {"frame","time_sec","time_source","full_diff","max_local_diff","change_fraction","mean_luma","flags"}
    for r in regions:
        key = r.get("label")
        if not isinstance(key, str) or not key.strip() or len(key) > 80 or key in seen:
            raise ValueError("Region labels must be unique, 1–80 characters")
        seen.add(key)
        first, last = r.get("first", 0), r.get("last", 2**31-1)
        box, lo, hi = r["box"], r["rgb_min"], r["rgb_max"]
        if not (type(first) is type(last) is int and 0 <= first <= last and
                len(box) == 4 and all(type(n) in (int, float) and 0 <= n <= 1 for n in box) and
                box[0] < box[2] and box[1] < box[3] and len(lo) == len(hi) == 3 and
                all(type(a) is type(b) is int and 0 <= a <= b <= 255 for a, b in zip(lo, hi)) and
                type(r["min_fraction"]) in (int, float) and 0 <= r["min_fraction"] <= 1):
            raise ValueError("Invalid frame range, normalized box, RGB band, or minimum coverage: " + key)
    return set(cuts), tuple(regions)


def tile(sheet_images, out, columns, tw, th):
    pic = Image.new("RGB", (columns*tw, math.ceil(len(sheet_images)/columns)*(th+20)), "#202328")
    draw = ImageDraw.Draw(pic)
    for n, (frame, seconds, rgb) in enumerate(sheet_images):
        x, y = (n % columns)*tw, (n // columns)*(th+20)
        pic.paste(Image.fromarray(rgb), (x, y+20))
        draw.text((x+5, y+4), f"#{frame}  {seconds:.3f}s", fill="white")
    pic.save(out, quality=87, optimize=False)


def max_patch(delta, ny=6, nx=8):
    # A hand/head jump can be tiny compared with the full picture.
    h, w = delta.shape
    if not h % ny and not w % nx:
        return float(delta.reshape(ny,h//ny,nx,w//nx).mean(axis=(1,3)).max())
    ys, xs = np.linspace(0,h,ny+1,dtype=int), np.linspace(0,w,nx+1,dtype=int)
    integral = cv2.integral(delta)
    area = np.diff(ys)[:,None]*np.diff(xs)[None,:]
    totals = integral[np.ix_(ys[1:],xs[1:])] - integral[np.ix_(ys[:-1],xs[1:])] - integral[np.ix_(ys[1:],xs[:-1])] + integral[np.ix_(ys[:-1],xs[:-1])]
    return float((totals/area).max())


def run(video, report_dir=None, *, sheet_frames=48, round_seconds=5, profile=None, expected_cuts=()):
    started = time.monotonic()
    src = Path(video).resolve(strict=True)
    if not src.is_file():
        raise ValueError("Choose a completed video file")
    if sheet_frames not in range(12, 97) or round_seconds not in range(1, 61):
        raise ValueError("Sheet frames: 12–96; batch seconds: 1–60")
    fps, expected, sw, sh = probe(src)
    cuts, regions = load_profile(profile)
    cuts.update(expected_cuts)
    if any(type(k) is not int or k < 1 for k in cuts):
        raise ValueError("Expected cuts are positive zero-based frame numbers")
    src_stat = src.stat()
    if report_dir:
        out = Path(report_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
    else:
        parent = src.parent/"ตรวจหลังเรนเดอร์"
        parent.mkdir(exist_ok=True)
        out = Path(tempfile.mkdtemp(prefix=src.stem[:60]+" - ", dir=parent))
    if any(out.iterdir()):
        raise ValueError("Choose an empty report folder; previous results are protected")
    cap = cv2.VideoCapture(str(src), cv2.CAP_FFMPEG)
    if not cap.isOpened():
        raise ValueError("Could not decode video")
    tw, th = 240, max(32, round(240*min(sh/sw, 2.0)))
    dw, dh = 320, max(32, round(320*min(sh/sw, 2.0)))
    small_tiles, sheets, summaries = [], [], []
    g_prev, entry = None, None
    frames, prev, stamp_prev, freeze_start, freeze_max = 0, None, None, 0, 0
    expected_cuts_found = set()
    all_events, context, prior = [], None, None
    group_len = max(1, round(round_seconds*fps))
    # Full aggregate metrics in CSV, small data per review round and one dense sheet at a time.
    def progress():
        tmp = out/"progress.tmp"
        tmp.write_text(json.dumps({"frames":frames,"expected":expected}), encoding="utf-8")
        tmp.replace(out/"progress.json")

    def event(k, value=None):
        all_events.append({"frame":frames,"time":round(t,4),"kind":k,"value":value})

    def flush_round(g,row):
        ordered = [row["first"],*row["planned"],*(q for x in row["hits"] for q in x[1]),row["last"]]
        photos = sorted({x[0]:x for x in ordered}.values(),key=lambda x:x[0])
        name=f"review_round_{g+1:04d}.jpg"
        tile(photos,out/name,6,tw,th)
        summaries.append({"first":row["first"][0],"last":row["last"][0],"file":name,"counts":row["counts"]})

    try:
        with (out/"frames.csv").open("x", encoding="utf-8-sig", newline="") as csvf:
            cols = ["frame","time_sec","time_source","full_diff","max_local_diff","change_fraction","mean_luma","flags"] + [r["label"] for r in regions]
            writer = csv.DictWriter(csvf, fieldnames=cols); writer.writeheader()
            while True:
                ok, img = cap.read()
                if not ok:
                    break
                stamp = cap.get(cv2.CAP_PROP_POS_MSEC)/1000
                native_time = math.isfinite(stamp) and stamp >= 0 and (stamp_prev is None or stamp > stamp_prev+1e-6)
                t = stamp if native_time else frames/fps
                stamp_prev = t
                rgb = cv2.cvtColor(cv2.resize(img, (dw,dh), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
                gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
                luma = float(gray.mean())
                diff = changed = peak = 0.
                before_events = len(all_events)
                if frames in cuts:
                    event("planned_cut")
                if prev is not None:
                    delta = cv2.absdiff(gray, prev)
                    diff, changed, peak = float(delta.mean()), float((delta > 25).mean()), max_patch(delta)
                    hard = diff >= 14 and changed >= .18
                    if hard:
                        if frames in cuts:
                            expected_cuts_found.add(frames)
                        else:
                            event("unplanned_cut_or_large_jump", round(diff,3))
                    elif frames not in cuts and peak >= 4.0 and peak >= diff*3.0:
                        event("localized_jump_candidate", round(peak,3))
                    if diff <= .018 and peak < .2:
                        if not freeze_start:
                            freeze_start = frames
                        freeze_max = max(freeze_max, frames-freeze_start+2)
                        if frames-freeze_start+2 == max(3,round(fps*.30)):
                            event("possible_freeze", {"start":freeze_start-1})
                    else:
                        freeze_start = 0
                if luma < 4 or luma > 251:
                    event("black_or_white_frame",round(luma,2))
                prev = gray
                values = {}
                for region in regions:
                    if not region.get("first",0) <= frames <= region.get("last",2**31-1):
                        continue
                    x0,y0,x1,y1 = region["box"]
                    crop = rgb[int(y0*dh):max(int(y0*dh)+1,int(math.ceil(y1*dh))),
                               int(x0*dw):max(int(x0*dw)+1,int(math.ceil(x1*dw)))]
                    b = float(((crop >= region["rgb_min"]) & (crop <= region["rgb_max"])).all(axis=-1).mean())
                    values[region["label"]] = round(b,4)
                    if b < region["min_fraction"]:
                        event("region_below_threshold",{"label":region["label"],"coverage":round(b,4)})
                flags = all_events[before_events:]
                writer.writerow({"frame":frames,"time_sec":round(t,6),"time_source":"decoder" if native_time else "nominal",
                                 "full_diff":round(diff,4),"max_local_diff":round(peak,4),
                                 "change_fraction":round(changed,4),"mean_luma":round(luma,2),
                                 "flags":"|".join(f["kind"] for f in flags),**values})
                im = cv2.resize(rgb,(tw,th),interpolation=cv2.INTER_AREA)
                shot = (frames,t,im)
                small_tiles.append(shot)
                # Compact thumbnail evidence for strongest events and fixed round endpoints.
                g = frames//group_len
                if g != g_prev:
                    if entry is not None:
                        flush_round(g_prev,entry)
                    entry = {"first":shot,"last":shot,"hits":[],"planned":[],"counts":{}}
                    g_prev = g
                if context is not None and context[1][-1][0] == frames-1:
                    context[1].append(shot)
                context = None
                entry["last"] = shot
                for e in flags:
                    k = e["kind"]
                    entry["counts"][k] = entry["counts"].get(k,0)+1
                    if k == "planned_cut":
                        if len(entry["planned"]) < 9: entry["planned"].extend([prior,shot] if frames else [shot])
                    else:
                        severity = 100 if k in ("black_or_white_frame","region_below_threshold") else 70 if k=="unplanned_cut_or_large_jump" else 50 if k=="possible_freeze" else 20+min(20,float(e["value"]))
                        hits = entry["hits"]
                        if not any(abs(frame_n[2]-frames)<max(2,round(fps*.1)) for frame_n in hits):
                            ranked = (severity,[prior,shot] if frames else [shot],frames)
                            hits.append(ranked)
                            hits.sort(key=lambda x:(-x[0],x[2]))
                            del hits[4:]
                            context = ranked
                prior = shot
                frames += 1
                if len(small_tiles) == sheet_frames:
                    a,b = small_tiles[0][0],small_tiles[-1][0]
                    name=f"frames_{a:06d}-{b:06d}.jpg"; tile(small_tiles,out/name,8,tw,th)
                    sheets.append({"first":a,"last":b,"file":name}); small_tiles.clear(); progress()
            if small_tiles:
                a,b = small_tiles[0][0],small_tiles[-1][0]
                name=f"frames_{a:06d}-{b:06d}.jpg"; tile(small_tiles,out/name,8,tw,th)
                sheets.append({"first":a,"last":b,"file":name}); progress()
    finally:
        cap.release()
    if frames == 0:
        raise ValueError("No video frames decoded")
    src_end = src.stat()
    unchanged = (src_stat.st_size,src_stat.st_mtime_ns)==(src_end.st_size,src_end.st_mtime_ns)
    complete = unchanged and expected is not None and frames == expected
    if entry is not None:
        flush_round(g_prev,entry)
    elapsed=round(time.monotonic()-started,3)
    report = {"source":str(src),"fps":fps,"width":sw,"height":sh,"frames":frames,"expected_frames":expected,
              "frame_coverage":"all_expected_frames_decoded" if complete else "unverified",
              "source_unchanged":unchanged,"duration_nominal":round(frames/fps,4),"seconds_elapsed":elapsed,
              "analysis_fps":round(frames/max(elapsed,.001),1),"sheet_frames":sheet_frames,
              "round_seconds":round_seconds,"sheets":sheets,"rounds":summaries,"events":all_events,
              "expected_cuts":sorted(cuts),"strong_planned_cuts":sorted(expected_cuts_found),
              "longest_possible_freeze_frames":freeze_max,"human_review_required":True,
              "warning":"Flags are candidates, not a proof of contacts, prop identity, or a visual QA pass. Time falls back to nominal FPS where unavailable."}
    esc=html.escape
    sections=[]
    for row in summaries:
        relevant=[s for s in sheets if s["first"]<=row["last"] and s["last"]>=row["first"]]
        links=" ".join(f'<a href="{s["file"]}">{s["first"]}–{s["last"]}</a>' for s in relevant)
        counts=" · ".join(f"{esc(k)}: {v}" for k,v in row["counts"].items()) or "ไม่พบสัญญาณตามเกณฑ์ที่เปิด"
        sections.append(f'<details open><summary>เฟรม {row["first"]}–{row["last"]} · {counts}</summary>'
                        f'<a href="{row["file"]}"><img src="{row["file"]}" loading="lazy"></a>'
                        f'<p>เปิดแผ่นที่เก็บทุกเฟรม: {links}</p></details>')
    (out/"index.html").write_text('<!doctype html><html lang="th"><meta charset="utf-8"><title>ตรวจหลังเรนเดอร์</title>'
        '<style>body{background:#15191f;color:#eee;font:16px system-ui;padding:20px}a{color:#8defff;margin-right:9px}img{max-width:100%;display:block;margin-top:8px}details{margin:20px 0;background:#20262d;padding:10px}</style>'
        f'<h1>ตรวจหลังเรนเดอร์: {esc(src.name)}</h1><p>{frames}/{expected if expected is not None else "?"} เฟรม · {fps:g} fps · {elapsed:g} วินาที · {report["frame_coverage"]}</p>'
        '<p>นี่คือสัญญาณช่วยไล่ดู ไม่ใช่ผลผ่าน QA โดยอัตโนมัติ โดยเฉพาะมือแตะพร็อพ/การทะลุ ให้ดูมุมที่เห็นผิวจริงหรือวัดในฉาก</p>'
        '<a href="frames.csv">ตัวเลขครบทุกเฟรม</a> <a href="motion_report.json">รายละเอียดจุดแจ้งเตือน</a>'
        +"".join(sections),encoding="utf-8")
    (out/"motion_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return {"report":str(out/"index.html"),"data":str(out/"motion_report.json"),"frames":frames,
            "expected":expected,"complete":complete,"elapsed":elapsed,"events":len(all_events),
            "sheets":len(sheets),"rounds":len(summaries)}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path); p.add_argument("report_dir",type=Path,nargs="?")
    p.add_argument("--sheet-frames",type=int,default=48)
    p.add_argument("--round-seconds",type=int,default=5)
    p.add_argument("--profile",type=Path)
    p.add_argument("--expected-cut",type=int,action="append",default=[])
    a=p.parse_args(argv)
    try:
        result=run(a.video,a.report_dir,sheet_frames=a.sheet_frames,round_seconds=a.round_seconds,
                   profile=a.profile,expected_cuts=a.expected_cut)
    except (OSError,ValueError,subprocess.SubprocessError,KeyError,TypeError) as exc:
        p.exit(2,f"Video review failed: {exc}\n")
    print(json.dumps(result,ensure_ascii=True))
    return 0 if result["complete"] else 1

if __name__=="__main__":
    sys.exit(main())

