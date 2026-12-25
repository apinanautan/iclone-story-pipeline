"""Studio Hub local Angelo render. The same module runs inside Angelo with --python."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time


PRESETS = {'eevee_v4':'EEVEE V4 • 8 samples',
           'ashram_warm':'อาศรม • แสงอุ่น  /  Cycles OptiX • 4 samples'}


def apply_preset(scene, preset, bpy):
    """Match the approved DOF_t3_1940 look without changing animation or cameras."""
    if preset == 'eevee_v4':
        scene.render.engine = 'BLENDER_EEVEE'
        scene.eevee.taa_render_samples = 8
        scene.eevee.use_shadows = True
        return
    if preset != 'ashram_warm':
        raise ValueError('Unknown render preset')
    cfg = bpy.context.preferences.addons['cycles'].preferences
    cfg.compute_device_type = 'OPTIX'
    cfg.refresh_devices()
    if not any(d.type=='OPTIX' for d in cfg.devices):
        raise RuntimeError('อาศรม • แสงอุ่น ต้องใช้ GPU ที่รองรับ OptiX')
    for d in cfg.devices:
        d.use = d.type=='OPTIX'
    scene.render.engine = 'CYCLES'
    c = scene.cycles
    c.device = 'GPU'
    c.samples = 4
    c.max_bounces = 5
    c.use_denoising = True
    c.denoiser = 'OPENIMAGEDENOISE'
    c.denoising_use_gpu = True
    scene.render.simplify_subdivision_render = 0
    scene.display_settings.display_device = 'sRGB'
    v = scene.view_settings
    v.view_transform = 'AgX'
    v.look = 'AgX - Medium High Contrast'
    v.exposure, v.gamma = -.35, 1.0
    v.use_curve_mapping = False
    v.use_white_balance = False
    lights = {
        'Afternoon': (3.48,(1,.855,.685)),
        'Reflected daylight from open porch': (105,(1,.88,.73)),
        'Warm foliage bounce at fence': (1120,(.99,.91,.7)),
    }
    for name,(energy,color) in lights.items():
        obj = scene.objects.get(name)
        if obj and obj.type=='LIGHT':
            obj.hide_render = False
            obj.data.energy, obj.data.color = energy,color
    for name in ('North skylight at seated porch','Porch reflection'):
        obj = scene.objects.get(name)
        if obj and obj.type=='LIGHT':obj.hide_render=True
    if scene.world and scene.world.name=='Day' and scene.world.node_tree:
        for name,strength in [('Background',.215),('Background.001',.75)]:
            node=scene.world.node_tree.nodes.get(name)
            if node and node.type=='BACKGROUND':
                node.inputs['Strength'].default_value=strength


def saved_preset(source):
    if source:
        for path in _state_dir().glob('*.json'):
            if len(path.stem)!=64:continue
            try:
                info=_read(path)
                if info.get('source') and Path(info['source'])==Path(source).resolve():
                    return info.get('preset','eevee_v4')
            except (OSError,ValueError):
                continue
    return 'eevee_v4'


def render_scene():
    import bpy
    folder, limit, preset = sys.argv[sys.argv.index('--')+1:]
    folder = Path(folder)
    scene = bpy.context.scene
    r = scene.render
    if not scene.camera:
        raise ValueError('ไม่พบกล้องในฉาก')
    fps = r.fps / r.fps_base
    step = int(fps / 30) if fps % 30 == 0 else 1
    first = scene.frame_start
    if int(limit):
        scene.frame_end = min(scene.frame_end, first + int(limit)*step - 1)
    total = (scene.frame_end-first)//step + 1
    # Read-only advisory. Unrecognized rigs and QA errors never approve or block a render.
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("angelo_anatomy_check", Path(__file__).with_name("angelo_anatomy_check.py"))
        anatomy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(anatomy)
        report = anatomy.audit(bpy, scene, first=first, last=scene.frame_end, use_strips=False)
    except Exception as exc:
        report = {"status": "incomplete", "error": str(exc)}
    (folder / "Anatomy report.json").write_text(json.dumps(report, ensure_ascii=True, indent=2), encoding="utf-8")
    flagged = sum(len(shot["issues"])+len(shot.get("contact",{}).get("issues",[])) for shot in report.get("shots", []))
    print("HUBQA", json.dumps({"status":report["status"],"flagged_ranges":flagged}), flush=True)
    if not int(limit) and (report.get("contact_status") in ("warn","incomplete")
                           or (scene.get("Angelo contact QA enabled") and "contact_status" not in report)):
        raise RuntimeError("Anatomy Check: declared hand/foot contact failed or could not be verified. See Anatomy report.json.")
    if scene.get("Studio Hub camera QA"):
        import importlib.util
        spec=importlib.util.spec_from_file_location("angelo_camera_check",Path(__file__).with_name("angelo_camera_check.py"))
        camera=importlib.util.module_from_spec(spec);spec.loader.exec_module(camera)
        cameras=camera.audit_configured(bpy,scene,first=first,last=scene.frame_end,follow_strips=False)
        (folder / "Camera report.json").write_text(json.dumps(cameras,ensure_ascii=True,indent=2),encoding="utf-8")
        if not int(limit) and not all(row["passed"] for row in cameras):
            raise RuntimeError("Camera Check: see Camera report.json before approving final render.")
    scene.frame_step = step
    r.use_sequencer = False
    r.use_multiview = False
    r.use_border = False
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    r.use_simplify = True
    r.simplify_subdivision_render = 1
    r.use_persistent_data = True
    r.use_file_extension = True
    r.use_placeholder = False
    r.use_overwrite = True
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    r.image_settings.color_depth = '8'
    r.image_settings.compression = 10
    r.filepath = str(folder / 'source######')
    apply_preset(scene,preset,bpy)
    # Do not write compositor side outputs to locations stored in the scene.
    tree = getattr(scene, 'compositing_node_group', None)
    if tree:
        for node in tree.nodes:
            if node.type == 'OUTPUT_FILE':
                node.mute = True
    sounds = [x for x in scene.sequence_editor.strips_all
              if x.type == 'SOUND' and not x.mute] if scene.sequence_editor else []
    for strip in sounds:
        sound = strip.sound
        if not sound or not (sound.packed_file or Path(bpy.path.abspath(sound.filepath, library=sound.library)).is_file()):
            raise ValueError('ไม่พบไฟล์เสียง ' + strip.name)
    audio = bool(sounds or any(o.type == 'SPEAKER' for o in scene.objects))
    print('HUBMETA', json.dumps([total, fps/step, audio]), flush=True)
    if audio:
        if 'FINISHED' not in bpy.ops.sound.mixdown(filepath=str(folder/'audio.wav'),
                container='WAV', codec='PCM', format='S16'):
            raise RuntimeError('รวมเสียงไม่สำเร็จ')

    def written(s, *_):
        i = (s.frame_current-first)//step
        Path(r.frame_path(frame=s.frame_current)).rename(folder / f'f{i:07d}.png')
        print('HUBFRAME', i+1, flush=True)

    bpy.app.handlers.render_write.append(written)
    if 'FINISHED' not in bpy.ops.render.render(animation=True):
        raise RuntimeError('Angelo render cancelled')


def run(source, events, stop, limit=0, preset='eevee_v4'):
    from collections import deque
    if __package__:
        from . import colab_l4, paths
    else:
        import colab_l4, paths
    source = Path(source).resolve()
    exe = Path(os.getenv('ANGELO_EXE') or Path(os.environ['LOCALAPPDATA'])/'Programs/Angelo/Angelo.exe')
    if not exe.is_file():
        raise FileNotFoundError('ไม่พบ Angelo กรุณาติดตั้งหรือกำหนด ANGELO_EXE')
    if not source.is_file() or source.suffix.lower() != '.blend':
        raise ValueError('เลือกไฟล์ .blend ที่บันทึกแล้ว')
    ff = paths.ffmpeg()
    dest = colab_l4.downloads_directory()
    dest.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix='StudioRender-', dir=dest) as tmp:
        folder = Path(tmp)
        tail = deque(maxlen=15)
        def command(args, receive):
            with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, encoding='utf-8', errors='replace',
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
                done = threading.Event()
                def cancel():
                    while not done.wait(.25):
                        if stop.is_set():
                            proc.terminate()
                            return
                threading.Thread(target=cancel,daemon=True).start()
                try:
                    for line in proc.stdout:
                        tail.append(line.strip())
                        receive(line.strip())
                    code = proc.wait()
                finally:
                    done.set()
                    if proc.poll() is None:
                        proc.kill()
                if stop.is_set():
                    raise InterruptedError('หยุดแล้ว')
                if code:
                    raise RuntimeError('\n'.join(tail)[-1600:])
        count = 0
        meta = None
        def progress(line):
            nonlocal count, meta
            if line.startswith('HUBQA '):
                events.put(('anatomy',json.loads(line[6:])))
            if line.startswith('HUBMETA '):
                meta = json.loads(line[8:])
                events.put(('frame',0,meta[0],time.monotonic()))
            if line.startswith('HUBFRAME '):
                count = int(line.split()[1])
                events.put(('frame',count,meta[0],time.monotonic()))
        command([str(exe),'-b','--factory-startup','--disable-autoexec',str(source),
                 '--python-exit-code','1','--python',str(Path(__file__).resolve()),
                 '--',tmp,str(limit),preset], progress)
        if not meta or count != meta[0]:
            raise RuntimeError('Angelo ส่งเฟรมไม่ครบ')
        total, fps, audio = meta
        events.put(('status','กำลังรวมภาพและเสียง' if audio else 'กำลังรวมภาพ • ฉากไม่มีเสียง'))
        temp = folder/'video.mp4'
        args = [ff,'-nostdin','-v','error','-framerate',str(fps),'-i',str(folder/'f%07d.png')]
        if audio:
            args += ['-i',str(folder/'audio.wav'),'-af','apad','-t',str(total/fps),'-c:a','aac','-b:a','192k']
        command(args+['-vf','fps=30','-c:v','libx264','-crf','12','-preset','veryfast',
                      '-pix_fmt','yuv420p','-movflags','+faststart',str(temp)],lambda _:None)
        if not temp.stat().st_size:
            raise RuntimeError('MP4 ว่าง')
        if stop.is_set():
            raise InterruptedError('หยุดแล้ว')
        # Windows rename is atomic and refuses an existing target.
        for i in range(10000):
            suffix = f' ({i})' if i else ''
            output = dest / f'{source.stem} - Angelo{suffix}.mp4'
            try:
                temp.rename(output)
                report = folder/'Anatomy report.json'
                if report.is_file():
                    try:
                        with output.with_suffix('.anatomy.json').open('x',encoding='utf-8') as dest_report:
                            dest_report.write(report.read_text(encoding='utf-8'))
                    except OSError:
                        pass
                return output
            except FileExistsError:
                continue
        raise FileExistsError('ชื่อไฟล์ซ้ำ')



def show(owner, initial=None):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from datetime import timedelta
    old = getattr(owner,'angelo_window',None)
    if old and old.winfo_exists():
        old.deiconify()
        old.lift()
        return old
    win = owner.angelo_window = tk.Toplevel(owner)
    win.title('Studio Hub  •  Angelo Render')
    win.resizable(False,False)
    box = ttk.Frame(win,padding=18)
    box.pack(fill='both',expand=True)
    box.columnconfigure(0,weight=1)
    ttk.Label(box,text='Angelo Render',font=('Segoe UI',15,'bold')).grid(row=0,column=0,sticky='w')
    picker=ttk.Combobox(box,values=list(PRESETS.values()),state='readonly',width=44)
    picker.grid(row=1,column=0,sticky='ew',padx=(0,8))
    picker.set(PRESETS[saved_preset(initial)])
    ttk.Label(box,text='1080p / 30 fps').grid(row=1,column=1)
    source = tk.StringVar(value=str(initial or ''))
    field = ttk.Entry(box,textvariable=source,width=49,state='readonly')
    field.grid(row=2,column=0,sticky='ew',pady=12,padx=(0,8))
    status = tk.StringVar(value='เลือกฉากที่เซฟแล้ว • ใช้กล้อง แสง และวัสดุในไฟล์')
    note = tk.StringVar(value='เรนเดอร์ทั้งช่วงไทม์ไลน์  →  Downloads  •  MP4')
    def pick():
        path = filedialog.askopenfilename(parent=win,filetypes=[('Angelo / Blender','*.blend')])
        if path:
            source.set(path)
            picker.set(PRESETS[saved_preset(path)])
            field.xview_moveto(1)
            start.config(state='normal')
            play.config(state='disabled')
            bar['value']=0
            status.set(Path(path).name)
            note.set('เรนเดอร์ทั้งช่วงไทม์ไลน์  →  Downloads  •  MP4')
    browse = ttk.Button(box,text='เลือกฉาก…',command=pick)
    browse.grid(row=2,column=1)
    ttk.Label(box,textvariable=status,wraplength=465,font=('Segoe UI',11,'bold')).grid(row=3,column=0,columnspan=2,sticky='w')
    bar = ttk.Progressbar(box,length=470)
    bar.grid(row=4,column=0,columnspan=2,sticky='ew',pady=8)
    ttk.Label(box,textvariable=note,wraplength=465).grid(row=5,column=0,columnspan=2,sticky='w')
    actions = ttk.Frame(box)
    actions.grid(row=6,column=0,columnspan=2,sticky='e',pady=(15,0))
    events = queue.Queue()
    stop = threading.Event()
    win.running = False
    result = None
    def worker(path,preset):
        try:
            events.put(('done',run(path,events,stop,preset=preset)))
        except (Exception,SystemExit) as exc:
            events.put(('error',str(exc)))
    def begin():
        nonlocal first
        if win.running or not source.get():return
        win.running = True
        first = None
        stop.clear()
        for btn in (start,browse,play):btn.config(state='disabled')
        cancel.config(state='normal')
        bar['value']=0
        status.set('กำลังเปิดฉากใน Angelo')
        note.set(Path(source.get()).name)
        picker.config(state="disabled")
        threading.Thread(target=worker,args=(source.get(),list(PRESETS)[picker.current()]),daemon=True).start()
        win.after(150,poll)
    first = None
    def poll():
        nonlocal first,result
        while not events.empty():
            kind,*args = events.get()
            if kind=='frame':
                n,total,now = args
                if n==1:first=now
                eta = str(timedelta(seconds=round((now-first)*(total-n)/(n-1)))) if n>1 and first else 'กำลังวัดเวลา'
                bar['value']=100*n/total
                status.set(f'{100*n//total}%    {n:,} / {total:,} เฟรม    เหลือ {eta}')
            elif kind=='status':
                status.set(args[0])
            elif kind=='anatomy':
                data=args[0]
                label={'warn':f'พบ {data["flagged_ranges"]} ช่วงผิดปกติ',
                       'no_flags':'ไม่พบมุมเกินเกณฑ์','incomplete':'ตรวจได้ไม่ครบ'}
                note.set('Anatomy Check: '+label.get(data['status'],'ไม่ทราบผล'))
            else:
                win.running=False
                picker.config(state="readonly")
                cancel.config(state='disabled')
                for btn in (start,browse):btn.config(state='normal')
                if kind=='done':
                    result=args[0]
                    play.config(state='normal')
                    status.set('เสร็จแล้ว  •  100%')
                    note.set(str(result))
                elif stop.is_set():
                    status.set('หยุดแล้ว')
                else:
                    status.set('เรนเดอร์ไม่สำเร็จ')
                    messagebox.showerror('Angelo',args[0],parent=win)
        if win.running:
            if stop.is_set():status.set('กำลังหยุด')
            win.after(200,poll)
    play=ttk.Button(actions,text='เปิดวิดีโอ',command=lambda:os.startfile(result),state='disabled')
    cancel=ttk.Button(actions,text='หยุด',command=stop.set,state='disabled')
    start=ttk.Button(actions,text='เริ่มเรนเดอร์',command=begin,state='normal' if initial else 'disabled')
    for btn in (play,cancel,start):btn.pack(side='left',padx=4)
    win.protocol('WM_DELETE_WINDOW',lambda:win.withdraw() if win.running else win.destroy())
    return win

def _state_dir():
    folder = Path(os.environ['LOCALAPPDATA'])/'Studio Hub'/'Angelo'
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _save(path, data):
    import uuid
    temp = path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _read(path):
    return json.loads(path.read_text(encoding='utf8')) if path.exists() else {}


def _identity(story, part):
    import hashlib
    if not story or story in ('.','..') or any(c in story for c in '/\\:') or type(part)!=int or part<1:
        raise ValueError('ระบุชื่อเรื่องและเลขท่อนจริง')
    return hashlib.sha256(f'{story}:{part}'.encode()).hexdigest()


def resolve_scene(root, story, part, source=''):
    key = _identity(story,part)
    binding = _state_dir()/(key+'.json')
    directory = Path(root)/'deliverables'/story/f'ท่อน{part}_สตอรี่บอร์ด'
    matches = sorted(str(x.resolve()) for x in directory.glob('*.blend') if x.is_file())
    saved = _read(binding)
    if source:
        path = Path(source).resolve()
    elif saved:
        path = Path(saved['source'])
        if path.stat().st_mtime_ns != saved['modified']:
            raise ValueError('ไฟล์ที่จำไว้มีการเปลี่ยนแปลง ตรวจแล้วระบุ source อีกครั้ง: '+str(path))
    elif len(matches)==1:
        path = Path(matches[0])
    else:
        return {'state':'needs_source','candidates':matches}
    if not path.is_file() or path.suffix.lower()!='.blend':
        raise ValueError('ไม่พบฉาก .blend')
    return {'state':'resolved','source':str(path),'modified':path.stat().st_mtime_ns,'preset':saved.get('preset','eevee_v4') if saved.get('source')==str(path) else 'eevee_v4'}


def _locked(path):
    import msvcrt
    handle = path.open('a+b')
    try:
        msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        handle.close()
        return None
    return handle


def control(root, story, part, action='inspect', source='', job_id='', user_said='', frames=0, preset=''):
    """One local render at a time. Only current progress is retained."""
    import uuid
    if action=='presets':return dict(PRESETS)
    if preset and preset not in PRESETS:raise ValueError('Unknown render preset')
    key = _identity(story,part)
    folder = _state_dir()
    current = folder/'current.json'
    if action in ('inspect','bind'):
        if action=='bind' and not source:
            raise ValueError('bind ต้องระบุ source')
        info = resolve_scene(root,story,part,source)
        if preset:info['preset']=preset
        if action=='bind':
            _save(folder/(key+'.json'),info)
        return info
    if action in ('status','cancel'):
        state = _read(current)
        if (state.get('story'),state.get('part'))!=(story,part) or (job_id and job_id!=state.get('job_id')):
            return {'state':'not_found'}
        if state['state'] in ('starting','rendering','encoding'):
            lock = _locked(folder/'active.lock')
            if lock:
                lock.close()
                if time.time()-state['updated']>15:
                    return dict(state,state='interrupted')
            if action=='cancel':
                if not job_id:
                    raise ValueError('cancel ต้องระบุ job_id')
                (folder/(job_id+'.stop')).touch()
                return dict(state,state='stopping')
        if state['state']=='done':state['message']='เสร็จแล้ว'
        return state
    if action!='start' or not user_said.strip() or type(frames)!=int or frames<0:
        raise ValueError('start ต้องมีคำสั่งเรนเดอร์จริงใน user_said และ frames >= 0')
    info = resolve_scene(root,story,part,source)
    if info['state']!='resolved':
        return info
    if preset:info['preset']=preset
    launch = _locked(folder/'launch.lock')
    if launch is None:
        return {'state':'busy'}
    with launch:
        lock = _locked(folder/'active.lock')
        if lock is None:
            return {'state':'busy','job_id':_read(current).get('job_id')}
        lock.close()
        job = uuid.uuid4().hex
        data = dict(info, story=story,part=part,job_id=job,frames=frames,state='starting',updated=time.time())
        request = folder/(job+'.request')
        _save(request,data)
        proc = subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--angelo-worker',job],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        for _ in range(100):
            result = _read(current)
            if result.get('job_id')==job:
                return result
            if proc.poll() is not None:
                break
            time.sleep(.05)
        request.unlink(missing_ok=True)
        raise RuntimeError('Angelo worker ไม่ตอบรับ ตรวจ status ก่อนเริ่มใหม่')


def _worker(job):
    import re
    if not re.fullmatch('[0-9a-f]{32}',job):
        raise ValueError('invalid job')
    folder = _state_dir()
    request = folder/(job+'.request')
    lock = _locked(folder/'active.lock')
    if lock is None:
        request.unlink(missing_ok=True)
        return
    with lock:
        state = _read(request)
        try:
            from scripts.workspace_angelo_activity import identity
        except ImportError:
            from workspace_angelo_activity import identity
        state.update(identity(),started_at=time.time())
        request.unlink()
        cancel = folder/(job+'.stop')
        def update(**kw):
            state.update(kw,updated=time.time())
            _save(folder/'current.json',state)
        class Events:
            first = None
            def put(self,event):
                if event[0]=='frame':
                    _,n,total,now = event
                    if n==1:self.first=now
                    eta = round((total-n)*(now-self.first)/(n-1)) if self.first and n>1 else None
                    update(state='rendering',completed=n,total=total,percent=min(99,100*n//total),eta_seconds=eta)
                elif event[0]=='anatomy':
                    update(anatomy=event[1])
                else:
                    update(state='encoding',message=event[1],eta_seconds=None)
            def is_set(self):
                return cancel.exists()
        try:
            update(state='starting')
            if Path(state['source']).stat().st_mtime_ns!=state['modified']:
                raise ValueError('source changed')
            events = Events()
            output = run(state['source'],events,events,state['frames'],state['preset'])
            update(state='done',message='เสร็จแล้ว',output=str(output),percent=100,eta_seconds=0)
        except InterruptedError:
            update(state='cancelled',eta_seconds=None)
        except (Exception,SystemExit) as exc:
            update(state='failed',error=str(exc),eta_seconds=None)
        finally:
            cancel.unlink(missing_ok=True)


if __name__ == '__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--angelo-worker':
        _worker(sys.argv[2])
    else:
        render_scene()

