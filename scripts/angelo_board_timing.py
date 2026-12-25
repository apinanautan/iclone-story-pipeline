"""Video_Editing template -- central resume JSON, new .blend, workspace run ID.
Refuse changed transcripts, missing stills, unequal audio duration or divergent native cuts.
"""
import bpy,sys,json,hashlib,wave
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import workspace_angelo_activity as activity
source,target,run=sys.argv[sys.argv.index('--')+1:]
out=Path(target).resolve()
r=json.loads(Path(source).read_text(encoding='utf-8-sig'))
b=r['storyboard'];cards=b['cards'];live=r['live']
base=Path(r['record']).resolve().parent
assert r['action']=='resume' and b['ready'] and b['audio_status']=='validated'
assert out.parent==base and not out.exists() and out.suffix=='.blend'
assert live['cuts']==[[c['id'],c['frames'][0]] for c in cards]
txt=Path(b['transcript']);wav=txt.with_suffix('.wav')
assert hashlib.sha256(txt.read_bytes()).hexdigest()==b['source_sha256']
with wave.open(str(wav),'rb') as w:
    length=round(w.getnframes()*60/w.getframerate())
assert length==round(b['duration_seconds']*60) and live['timeline']==[0,length-1]
key='board_timing'
activity.STAGES[key]=('จัดภาพอ้างอิงตามบอร์ดกับเสียงจริง','edit','edit',180)
activity.TOOLS[key]='angelo-board-timing'
scope=dict(story=r['story'],part=r['part'],run_id=run,task_id='timing',reason='ตรวจจังหวะภาพและเสียงตามบอร์ด')
with activity.observe(here.parent,key,scope=scope) as event:
    sc=bpy.context.scene
    assert bpy.context.screen.name=='Video Editing' and not bpy.data.filepath
    sc.name=r['story']+' • '+str(r['part'])+' • Timing'
    sc.render.fps=60;sc.render.fps_base=1;sc.frame_start=0;sc.frame_end=length-1
    sc.render.resolution_x=1920;sc.render.resolution_y=1080;sc.render.resolution_percentage=100
    sc.view_settings.view_transform='Standard';sc.sync_mode='AUDIO_SYNC';sc.use_audio_scrub=True
    seq=sc.sequence_editor_create();assert not len(seq.strips)
    sound=seq.strips.new_sound(wav.name,str(wav),1,0)
    sound.show_waveform=True;sound.lock=True
    assert sound.right_handle==length,(sound.right_handle,length)
    notes=bpy.data.texts.new('Shot cards • Reference only')
    notes.write('ภาพนิ่งจาก iClone สำหรับตรวจจังหวะกับเสียง ยังไม่มีโมเดลหรือแอนิเมชันในไฟล์นี้\n')
    cursor=0
    for c in cards:
        start,last=c['frames'];assert start==cursor
        img=base/(c['id']+'_native_review.png')
        assert img.is_file() and img.stat().st_size>1024
        strip=seq.strips.new_image(c['id']+' • '+c['subject'],str(img),2,start,fit_method='FIT')
        strip.right_handle=last+1
        strip.color_tag='COLOR_0'+str(1+(c['number']-1)%8)
        sc.timeline_markers.new(c['id'],frame=start)
        notes.write(json.dumps(c,ensure_ascii=False,indent=2)+'\n')
        cursor=last+1
    assert cursor==length
    for n,seg in enumerate(json.loads(txt.read_text(encoding='utf-8-sig'))['segments'],1):
        sc.timeline_markers.new('เสียง %02d '%n+seg['who']+' '+seg['text'][:18],frame=round(seg['t'][0]*60))
    sc.frame_set(0)
    assert not out.exists()
    bpy.ops.wm.save_as_mainfile(filepath=str(out),relative_remap=False)
    bpy.ops.wm.open_mainfile(filepath=str(out),load_ui=True)
    sc=bpy.context.scene
    strips=list(sc.sequence_editor.strips)
    assert sorted((int(i.left_handle),int(i.right_handle)-1) for i in strips if i.type=='IMAGE')==[tuple(c['frames']) for c in cards]
    snd,=[i for i in strips if i.type=='SOUND']
    assert snd.left_handle==0 and snd.right_handle==length and not snd.mute and snd.show_waveform
    event.update(shots=len(cards),frames=length)
    print('TIMING VERIFIED',len(cards),length,len(sc.timeline_markers))
