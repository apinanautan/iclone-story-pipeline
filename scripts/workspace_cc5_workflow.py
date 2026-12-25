"""Single CC5 workflow front door in Studio Hub; native UI plug-in is not opened."""

import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk

OPTIONS = (
    ("inspect","ตรวจทุกสถานีโดยไม่เขียนฉาก"), ("active", "เดินทั้งใบงานจากสถานีปัจจุบัน"),
    ("intake","ตรวจข้อมูลเรื่อง"), ("build","สร้างตัวใหม่จากแบบที่ลงทะเบียน · ไม่ส่งออก"), ("portrait","สร้างภาพหน้าเฉพาะตัว"), ("face_uv","ดึง UV หน้าและตรวจต้นทาง"), ("body", "ฐานร่างและสัดส่วน"), ("face", "หัว ใบหน้า และผิว"),
    ("uv_candidate","สร้างภาพแก้ UV หน้าผ่าน Tidmunz · ยังไม่ใส่กลับ"), ("hair", "ผมและหนังศีรษะ"), ("garment", "เสื้อผ้าและฟิต"),
    ("material", "UV เท็กซ์เจอร์ และวัสดุ"), ("review", "ตรวจงาน"),
    ("shoes","ตรวจและผูกรองเท้าน้องชายฟ้าใส"), ("delivery", "ตรวจสถานะส่งออก"), ("sleeve", "ต่อใบซ่อมแขนเสื้อน้องชายฟ้าใส"),
)

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def station_for(key):
    if key in ('cast','desktop') or key.startswith('prep') and key!='prep_body':return 'intake'
    if key in ('open','shorts_open','shorts_measure','blender_datalink','prep_body','Q02'):return 'body'
    if key in ('portrait','headshot','face_uv','Q03'):return 'face'
    if key.startswith('hair'):return 'hair'
    if key in ('fabric','uv_map','bump','outfit_material','Q07'):return 'material'
    if key in ('approve','export','tidy','Q09','Q10'):return 'delivery'
    if key in ('render','sheet','send','qa') or key.startswith('Q'):return 'review'
    if key in ('outfit_board','patterns','fit','top','bottom','accessory','shirt_pattern','shirt_fit',
               'layers_check','outfit_apply') or key.startswith('shorts_'):return 'garment'
    return None


def studio_scan(root,story,actor,name,observed,emit):
    """Join the existing actor steps, native readback and station rules in memory."""
    if str(Path(__file__).resolve().parents[1]) not in sys.path:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from scripts import live_workspace as ws
    project=Path(__file__).resolve().parents[1]
    rules=read(root/'data/cc5_studio_station_rules.json')['stations']
    inventory=read(root/'data/cc5_studio_tool_inventory.json')['tools']
    cast,rows=ws.cc5_checklist(project,story,actor)
    if not ws.cc5_id(actor) or not name or cast.get(actor)!=name or list(cast.values()).count(name)!=1:
        raise ValueError('actor mismatch')
    manifest=read(root/'stories'/(story+'.json'))
    jobs=[k for k,v in manifest.get('characters',{}).items()
          if k in (actor,story+'_'+actor) and v.get('name')==name]
    stages={}
    for key,rule in rules.items():
        steps=[dict(key=k,title=t,state=s,detail=d) for k,t,s,d in rows
               if k not in ('portraits_total','face_uv_total') and station_for(k)==key]
        pending=[s for s in steps if s['state'] not in ('done','pass')]
        tools=[x['id'] for x in inventory if x['station']==key]
        stages[key]=dict(steps=steps,first=pending[0]['key'] if pending else None,
                         tools=tools,criteria=rule['pass_evidence'],operations=rule['steps'])
    unknown=[k for k,t,s,d in rows if k not in ('portraits_total','face_uv_total') and station_for(k) not in stages]
    info=dict(unmapped=unknown,job=jobs[0] if len(jobs)==1 else None,stations=stages,live=observed)
    info['face_uv']=ws.cc5_step_image_plan(project,story,actor,'face_uv')
    info['first']=next((k for k,t,s,d in rows if k not in ('portraits_total','face_uv_total')
                        and s not in ('done','pass')),None)
    for key,stage in stages.items():
        emit(dict(event='inspection',current=dict(key=key,title=key),status='INSPECTED',
                  detail='ขั้นที่ยังไม่มีหลักฐานครบ '+str(stage['first'] or '—')+' · เครื่องมือ '+str(len(stage['tools']))))
    return info


def native_snapshot(tool,name,*extra):
    probe=tool("tools/cc5.py","run","cc5/probes/studio_actor_inventory.py","name="+name,*extra)
    line=next((s[7:] for s in probe.stdout.splitlines() if s.startswith("studio=")),None)
    if probe.returncode or not line:raise ValueError("CC5 inventory failed")
    return json.loads(line)


def scoped_action(root,story,actor,name,scope,info,tool,emit):
    live=info['live']
    def result(status,detail):
        return dict(status=status,detail=detail,inspection=info)

    if scope=="shoes":
        if (story,actor)!=("dam_tap_pet","brother") or live['body']['id']!='3168989647616':
            return result("WRONG_SELECTION","ตรวจสำเนาและตัวละครก่อนผูกรองเท้า")
        emit(dict(event="station",current=dict(key="shoes",title="ตรวจรองเท้าซ้ายขวาใน CC5")))
        cp=tool('tools/cc5.py','run','cc5/probes/studio_shoes.py','id='+live['body']['id'],'name='+name,timeout=120)
        line=next((x[6:] for x in cp.stdout.splitlines() if x.startswith("shoes=")),None)
        if not line or cp.returncode:return result("CHECK_NATIVE",cp.stdout[-700:]+cp.stderr[-300:])
        data=json.loads(line)
        info["shoes"]=data
        return result(data['status'],data['detail'])
    if scope in ('portrait','build','inspect','intake','active'):
        if scope in ('portrait','build') and not info['job']:
            return result('NO_JOB','มีชื่อในเรื่อง แต่ไม่มีงานสร้างตัวที่ตรงกัน')
        check=tool('tools/cc5_production_preflight.py','--story',str(root/'stories'/(story+'.json')),'--json')
        info['preflight']=json.loads(check.stdout)
        if scope=='intake':
            return result(info['preflight']['status'],'ตรวจข้อมูลเรื่องด้วย cc5_production_preflight')
        if check.returncode and scope in ('portrait','build'):
            return result('PREFLIGHT_FAILED','ตรวจข้อมูลต้นทางของเรื่อง')
    if scope=='build':
        if live['names']:return result('EXISTING_SCENE','ไม่สร้างตัวใหม่ทับตัวที่เปิด')
        job=info['job']
        cp=tool('tools/cc5_build_queue.py','--story',story,'--build-only',job,timeout=3240)
        if cp.returncode:return result('BUILD_BLOCKED','ตรวจไฟล์ต้นทาง ภาพหน้า และสถานะฉากก่อนสร้างตัว')
        current=native_snapshot(tool,name)
        info=studio_scan(root,story,actor,name,current,emit)
        return result('REVIEW' if current['names']==[name] else 'BUILD_READBACK_REQUIRED','ตรวจผลสร้างตัวจริงก่อนทำต่อ')
    if scope=='portrait':
        job=info['job']
        if not job:return result('NO_JOB','ไม่พบงานสร้างหน้าตรงตัว')
        path=root/'stories'/(story+'.json')
        char=read(path)['characters'][job]
        if char.get('head_from') or not isinstance(char.get('face'),dict):
            return result('FACE_SOURCE_REQUIRED','ตรวจหัวอ้างอิงและแบบหน้า')
        def found():return any(s['key']=='portrait' and s['state']=='done' for s in info['stations']['face']['steps'])
        if found():return result('ALREADY_PRESENT','มีภาพใบหน้าแล้ว')
        cp=tool('tools/gen_faces.py',str(path),job,timeout=960)
        if cp.returncode:return result('OWNER_FAILED','ตรวจผลสร้างภาพก่อนทำซ้ำ')
        info=studio_scan(root,story,actor,name,live,emit)
        return result('REVIEW' if found() else 'EVIDENCE_MISSING','ตรวจผลภาพจากงานตัวเดียว')
    if scope in ('face_uv','uv_candidate') or (scope=='face' and info['stations']['face']['first']=='face_uv'):
        plan=info['face_uv']
        if plan['status']=='needs_cc5_export':
            if live.get('head_diffuse')!=[4096,4096]:return result('NEEDS_4K','ไม่พบผิวหัว 4K')
            dest=root/'runs'/story/'actor_evidence'/actor/'face_uv_01'
            if (dest/'face_source.png').exists() or (dest/'source_receipt.json').exists():
                return result('SOURCE_CONFLICT','หลักฐานไม่ตรง ไม่ทับต้นฉบับ')
            copy=native_snapshot(tool,name,'action=face_source','story='+story,'actor='+actor,'id='+live['body']['id'])
            if not copy.get('source'):return result('NO_SOURCE','ไม่มีผลสำรองผิวจริง')
            info=studio_scan(root,story,actor,name,copy,emit)
            plan=info['face_uv']
        if plan['status']=='ready_to_invoke':
            receipt=read(root/'runs'/story/'actor_evidence'/actor/'face_uv_01'/'source_receipt.json')
            if str(receipt.get('object_id'))!=live['body']['id'] or receipt.get('name')!=name:
                return result('SOURCE_CONFLICT','หลักฐาน UV ไม่ตรงกับตัวในฉาก')
            args=plan['validation_arguments']
            if Path(args[2]).resolve()!=(root/'tools/edit_uv_via_tidmunz.py').resolve() or '--dry-run' not in args:
                raise ValueError('UV owner mismatch')
            cp=tool(*args,timeout=90)
            if cp.returncode:return result('OWNER_FAILED','ตรวจคำสั่ง UV ไม่ผ่าน')
            if scope!='uv_candidate':return result('UV_VALIDATED','ตรวจคำสั่ง UV ยังไม่ใส่ภาพ')
            dest=Path(args[args.index('--out')+1])
            if any(dest.parent.glob('recipe_round_[0-9][0-9]')):
                return result('RECONCILE_UV','มีรอบเดิมอยู่ ตรวจผลก่อนส่งสร้างภาพอีกครั้ง')
            if args[-1]!='--dry-run' or args[:-1]!=plan['arguments']:
                raise ValueError('UV command changed')
            cp=tool(*args[:-1],timeout=1200)
            report=dest/(args[args.index('--name')+1]+'_report.json')
            if cp.returncode or not report.is_file():
                return result('EVIDENCE_MISSING','ยังไม่พบผลสร้างภาพ ห้ามส่งซ้ำ')
            proof=read(report)
            if (proof.get('cc5_applied') is not False or not Path(proof.get('raw_output','')).is_file()
                    or Path(proof.get('source_uv','')).resolve()!=Path(args[args.index('--uv')+1]).resolve()):
                return result('EVIDENCE_MISSING','ผลไม่ตรง UV ต้นทาง')
            info['candidate']=proof
            return result('REVIEW','ต้องตรวจภาพ ขยาย และคืนตำแหน่งรายละเอียดก่อนใส่กลับ')
        return result(plan['status'],plan.get('reason','ตรวจหลักฐาน UV'))
    if scope in ('hair','inspect','active'):
        info['hair_matches']=[]
        for item in live.get('hair',[]):
            cp=tool('tools/search_hair_catalog.py',item['name'].replace('_',' '),'--json','--limit','5')
            info['hair_matches'].append(dict(name=item['name'],catalog=json.loads(cp.stdout) if not cp.returncode else None))


    if scope=='inspect' and info.get('unmapped'):return result('UNMAPPED','พบขั้นที่ยังไม่ได้เชื่อมสถานี')
    if scope=='inspect':return result('INSPECTED','ตรวจสถานีและฉากจริงแล้ว ยังไม่รับรอง QA')


def run(root,story,actor,name,scope,emit):
    root=Path(root)
    options=dict(cwd=root,env={**os.environ,'PYTHONUTF8':'1'},encoding='utf-8',errors='replace',
                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    py=[sys.executable,'-B','-X','utf8']
    def tool(*args,timeout=22):
        return subprocess.run([*py,*args],capture_output=True,timeout=timeout,**options)
    try:
        if scope not in dict(OPTIONS):return dict(status='UNKNOWN_SCOPE',detail='ไม่มีสถานีนี้')
        if scope in ('portrait','intake'):
            info=studio_scan(root,story,actor,name,{},emit)
            return scoped_action(root,story,actor,name,scope,info,tool,emit)
        probe=tool('tools/cc5.py','status')
        if probe.returncode or not {'lock: free','queued: 0'}.issubset(probe.stdout.splitlines()) or 'CC5 bridge: ALIVE' not in probe.stdout:
            return dict(status='BRIDGE_NOT_READY',detail='CC5 Python ยังไม่พร้อมหรือมีงานค้าง')
        observed=native_snapshot(tool,name)
        names=observed['names']
        if names!=[name] and not (scope=="build" and not names):
            return {"status":"WRONG_SCENE","detail":"ตัวที่เลือก: "+name+" · ในฉากจริง: "+(", ".join(names) or "ไม่มีตัวละคร")+" · ไม่เปลี่ยนฉาก"}
        if scope=="sleeve" and (story,actor)!=("dam_tap_pet","brother"):
            return {"status":"WRONG_SELECTION","detail":"ใบซ่อมเฉพาะนี้ใช้กับน้องชายฟ้าใสเรื่องดำตับเป็ดเท่านั้น"}
        info=None
        if scope!='sleeve':
            info=studio_scan(root,story,actor,name,observed,emit)
            if scope=='active' and info['unmapped']:
                return dict(status='UNMAPPED',detail='ไม่ทราบสถานีของ '+str(info['unmapped']),inspection=info)
            response=scoped_action(root,story,actor,name,scope,info,tool,emit)
            if response is not None:return response
        command=[*py,"tools/cc5_studio_mainline.py","--scope",scope,"--live",name,
                 "--expect-story",story,"--expect-actor",actor,"--next","--events"]
        emit({"event":"command","detail":subprocess.list2cmdline(command)})
        final=None
        with subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=1,**options) as proc:
            for line in proc.stdout:
                try: item=json.loads(line)
                except ValueError:
                    if line.strip():emit({"event":"output","detail":line.strip()})
                    continue
                if not isinstance(item,dict):continue
                if item.get("event"):emit(item)
                else:final=item
            if proc.wait()!=0 or final is None:
                return {"status":"RUNNER_FAILED","detail":"Python ไม่ได้คืนผลยืนยัน ห้ามเรียกซ้ำจนตรวจสถานะ"}
        if info is not None:
            if final.get('trace'):info=studio_scan(root,story,actor,name,native_snapshot(tool,name),emit)
            final['inspection']=info
            if not info['job'] and final.get('status') in ('WRONG_TICKET','NO_TICKET'):
                final['detail']+=' · มีชื่อในเรื่องแต่ไม่มีงานสร้างตัวตรงรายชื่อผลิต'
            if final.get('status')=='TARGET_OWNER' and scope in info['stations']:
                stage=info['stations'][scope]
                final['detail']='ขั้นที่ต้องตรวจ: '+str(stage['first'] or 'ตรวจผล')+' · '+str(len(stage['tools']))+' เครื่องมือในทะเบียน ยังไม่มีคำสั่งที่ตรงขั้นใน Preview'
            if final.get('status')=='COMPLETE' and info['first']:
                final.update(status='EVIDENCE_REVIEW',detail='Preview จบ แต่ยังมีขั้นขาดหลักฐาน: '+info['first'])
        return final
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        return {"status":"NO_VERIFIED_RESULT","detail":str(exc)}

class Panel:
    def __init__(self,owner):
        self.owner=owner
        self.root=owner.root.parent/"CC5 Characters"
        self.tab=ttk.Frame(owner.tabs,padding=6)
        self.busy=False
        self.events=queue.Queue()
        self.lines=[]
        self.data={}
        self.rules={}
        self.cards={}
        self.status=tk.StringVar(value="เลือกเรื่องและตัวละครใน Studio Hub แล้วเริ่ม")
        self.count=tk.StringVar()
        line=ttk.Frame(self.tab);line.pack(fill="x")
        self.go=ttk.Button(line,text="เดินงาน CC5",command=self.start)
        self.go.pack(side="left",padx=(0,6))
        self.scope=ttk.Combobox(line,state="readonly",values=[v for _,v in OPTIONS],width=31)
        self.scope.current(1);self.scope.pack(side="left",fill="x",expand=True)
        ttk.Label(self.tab,textvariable=self.status,wraplength=610).pack(fill="x",pady=4)
        self.grid=ttk.Frame(self.tab);self.grid.pack(fill="x")
        for i in range(4):self.grid.columnconfigure(i,weight=1)
        split=ttk.Panedwindow(self.tab,orient="horizontal");split.pack(fill="both",expand=True,pady=(5,0))
        left=ttk.Frame(split);right=ttk.Frame(split);split.add(left,weight=2);split.add(right,weight=3)
        self.search=tk.StringVar()
        ttk.Entry(left,textvariable=self.search).pack(fill="x")
        self.search.trace_add("write",self.draw_rows)
        ttk.Label(left,textvariable=self.count).pack(anchor="w")
        group=ttk.Frame(left);group.pack(fill="both",expand=True)
        self.list=tk.Listbox(group,height=5,exportselection=False)
        self.list.pack(side="left",fill="both",expand=True)
        scroll=ttk.Scrollbar(group,command=self.list.yview);scroll.pack(side="right",fill="y");self.list.config(yscrollcommand=scroll.set)
        self.list.bind("<<ListboxSelect>>",self.describe)
        notebook=ttk.Notebook(right);notebook.pack(fill="both",expand=True)
        for label,attr in (("เงื่อนไข","notes"),("การเรียก Python","log")):
            frame=ttk.Frame(notebook);notebook.add(frame,text=label);setattr(self,attr,owner.text_widget(frame))
        self.log_tabs=notebook
        self.lane=None

    def show(self):
        o=self.owner
        if str(self.tab) not in o.tabs.tabs():o.tabs.add(self.tab,text="CC5 Workflow")
        if o.standard_mode.get()!="CC5":
            o.standard_mode.set("CC5");o.change_standard()
        o.tabs.select(self.tab)
        try:
            self.data=read(self.root/"data/cc5_studio_tool_inventory.json")
            self.rules=read(self.root/"data/cc5_studio_station_rules.json")["stations"]
        except (OSError,ValueError,KeyError) as exc:
            self.status.set("อ่านทะเบียนหรือกฎไม่ได้: "+str(exc));return
        if not self.cards:
            for i,row in enumerate(self.data["stations"][:8]):
                key=row["key"]
                btn=ttk.Button(self.grid,text=row["label"],command=lambda k=key:self.select_station(k))
                btn.grid(row=i//4,column=i%4,sticky="ew",padx=2,pady=2)
                self.cards[key]=btn
            btn=ttk.Button(self.grid,text="คลังทั้งหมด",command=lambda:self.select_station(None))
            btn.grid(row=2,column=0,sticky="ew",padx=2)
        self.draw_rows()

    def select_station(self,key):
        self.lane=key
        rule=self.rules.get(key,{})
        out=[f"{i}. {s}" for i,s in enumerate(rule.get("steps",[]),1)]
        if out:out.extend(["","หลักฐานก่อนผ่าน:",*rule.get("pass_evidence",[])])
        self.owner.put(self.notes,"\n".join(out))
        self.log_tabs.select(0)
        self.draw_rows()

    def draw_rows(self,*_):
        words=self.search.get().casefold().split()
        all_rows=self.data.get("tools",[])
        self.rows=[r for r in all_rows if (not self.lane or r.get("station")==self.lane)
                   and all(w in " ".join(str(r.get(k,"")) for k in ("id","title","purpose","category","command")).casefold() for w in words)]
        self.list.delete(0,"end")
        if self.rows:self.list.insert("end",*(r.get("title",r["id"]) for r in self.rows))
        self.count.set(f"{len(self.rows)} / {len(all_rows)} เครื่องมือ")

    def describe(self,_=None):
        selection=self.list.curselection()
        if not selection:return
        row=self.rows[selection[0]]
        rule=self.rules.get(row.get("station"),{})
        details=[row.get(k) for k in ("title","purpose","mode","source","command")]
        details.extend(["","เงื่อนไขก่อนผ่านสถานี:",*rule.get("pass_evidence",[])])
        self.owner.put(self.notes,"\n".join(str(x) for x in details if x is not None))
        self.log_tabs.select(0)

    def start(self):
        if self.busy:return
        story,actor,_=self.owner.cc5_scope()
        name=self.owner.cc5_cast.get(actor)
        if not (story and actor and name):
            self.status.set("เลือกเรื่องและตัวละครใน Studio Hub ก่อน ไม่ใช้ใบงานเก่าแทน");return
        scope=OPTIONS[self.scope.current()][0]
        self.busy=True
        self.go.configure(state="disabled")
        self.scope.configure(state="disabled")
        self.status.set("กำลังอ่านตัวละครในฉากจริง: "+name)
        self.lines=[]
        self.owner.put(self.log,"")
        self.log_tabs.select(1)
        def worker():
            self.events.put(("result",run(self.root,story,actor,name,scope,lambda e:self.events.put(("event",e)))))
        threading.Thread(target=worker,name="studio-hub-cc5-workflow",daemon=True).start()
        self.tab.after(100,self.poll)

    def poll(self):
        try:
            while True:
                kind,obj=self.events.get_nowait()
                cur=obj.get("current") or {}
                detail=obj.get("detail","")
                cmd=obj.get("command")
                label=cur.get("title") or cur.get("station") or ""
                line=" · ".join(x for x in (label,obj.get("status",""),detail) if x)
                if cmd:line+="\nเครื่องมือ: "+" ".join(cmd)
                if line:
                    import time
                    self.lines.append(time.strftime("%H:%M:%S")+"  "+line)
                    self.owner.put(self.log,"\n".join(self.lines));self.log.see("end")
                if kind=="result":
                    self.last_result=obj
                    self.status.set(line)
                    self.busy=False
                    self.go.configure(state="normal");self.scope.configure(state="readonly")
                elif label:self.status.set(line)
        except queue.Empty:pass
        if self.busy:self.tab.after(100,self.poll)


def main(argv=None):
    """Run the Studio Hub button's existing worker without opening a window."""
    import argparse
    if str(Path(__file__).resolve().parents[1]) not in sys.path:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from scripts.live_workspace import cc5_checklist, cc5_stories
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("story")
    parser.add_argument("actor")
    parser.add_argument("scope",choices=[key for key,_ in OPTIONS],default="active",nargs="?")
    args=parser.parse_args(argv)
    root=Path(__file__).resolve().parents[1]
    def emit(row):
        print(json.dumps(row,ensure_ascii=False),flush=True)
    def event(row):
        cur=row.get("current") or {}
        emit(dict(event=row.get("event"),step=cur.get("key"),title=cur.get("title"),
                  status=row.get("status"),detail=row.get("detail")))
    if args.story not in dict(cc5_stories(root)):
        emit({"status":"UNKNOWN_STORY"})
        return 2
    cast,_=cc5_checklist(root,args.story,args.actor)
    name=cast.get(args.actor)
    if not name or list(cast.values()).count(name)!=1:
        emit({"status":"UNKNOWN_OR_AMBIGUOUS_ACTOR"})
        return 2
    result=run(root.parent/"CC5 Characters",args.story,args.actor,name,args.scope,event)
    final={k:result[k] for k in ("status","detail","trace","sleeve","inspection") if k in result}
    emit(dict(event="result",story=args.story,actor=args.actor,scope=args.scope,**final))
    return 0 if result.get("status") in ("COMPLETE","INSPECTED","ALREADY_PRESENT","UV_VALIDATED","READY_FOR_NEXT_GATE") else 2


if __name__=="__main__":
    sys.exit(main())

