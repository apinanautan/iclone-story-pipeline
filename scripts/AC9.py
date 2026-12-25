"""Studio Hub AC9. Dispatch to the selected Ai-cc5 Preview, never a second queue."""
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

if __package__:
    from . import workspace_angelo_activity as activity, workspace_portable_tools as portable, ac9_partfit_contact as partfit
else:
    import workspace_angelo_activity as activity
    import workspace_portable_tools as portable
    import ac9_partfit_contact as partfit

ROOT = Path(__file__).resolve().parents[1]
CC = portable.cc5_root(ROOT)
GP = CC / "tools/garment_pipeline"
OWNER = [sys.executable, str(CC/"tools/ai_cc5.py"), "garment"]
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

# Additional sewing guidance for existing Preview keys. Preview owns order and gates.
DETAILS = {
    "preflight":"ตรวจเครื่อง เวอร์ชัน Angelo ส่วนเสริม AC9 และโปรเจกต์ต้นทางให้ตรงกับรอบ",
    "bottom":"ยืนยันชิ้นล่างเดิมและแนวเก็บหรือปล่อยชายตามแบบ",
    "export_tpose":"ตรวจ T-pose ตัวจริง ชุดเดิม หน่วย แกนและขนาดก่อนส่งออก",
    "align":"ตรวจแกนและสเกลกับตัวจริงก่อนเก็บระยะชั้นผ้า",
    "texture_gpt":"ส่ง UV ที่ตรวจแล้วทีละชิ้นตามบรีฟล่าสุด คงขอบและป้ายอ้างอิง",
    "texture_uv_qc":"เทียบ UV กับภาพผล ตรวจขอบ รอยซ้ำ แนวตะเข็บและรอยพับ",
    "texture_ai4k":"ตรวจรายละเอียดผ้าและสีหลังขยาย 4K",
    "texture_finish":"คืนป้าย เทียบกับ atlas ฉบับล่าสุดและตรวจขนาดไฟล์",
    "uv_map":"ประกอบภาพตามชิ้นจริง ตรวจคอ ปลายแขน สาบ และกระเป๋า",
    "normal_source":"แยกส่วนเส้นด้ายและรอยเย็บที่จะทำผิวนูนจากสีพื้น",
    "bump":"ตรวจความลึกและทิศ Normal ให้รอยเย็บชัดและไม่โป่ง",
    "qc_blender":"ตรวจภาพผ้าใน Angelo หน้า หลัง ด้านข้าง มุมเฉียงและใต้แขนทั้งสองข้าง",
    "normal_verify":"ตรวจภาพฝังใน CC5 ว่าตรงกับช่องผ้าและ revision จริง",
    "physics_maps":"ตรวจพื้นที่ยึดและพื้นที่ทิ้งตัว ไม่ปล่อยปกหรือกระดุมหลุด",
    "physics":"ตรวจค่าจริงและแผนที่น้ำหนักแต่ละชิ้น",
    "weave_visual":"เทียบลายสานตามสีและชนิดผ้าของแบบรอบนี้",
    "weave_files":"เลือกจากภาพปัจจุบัน บันทึกเหตุผลและตรวจคู่ภาพผกผัน",
    "tiling":"ตรวจขนาดเกรนจริงกับตัวละครและการต่อเนื่องของลาย",
    "weave_render":"ตรวจแสงเฉียง เนื้อผ้าด้าน ไม่มีเงาพลาสติกหรือลายรบกวน",
    "hair":"ตรวจผมชนหรือบังปก ตรวจโบและคอด้านหลัง",
    "delivery_export":"ยืนยันการอนุมัติจริงและขอบเขตส่งออก เปิดกลับตรวจ",
    "final":"ตรวจหลักฐาน โปรเจกต์ใหม่ ผ้าเคลื่อนไหว และคืนกล้องหน้า",
    "design":"ดูแบบหน้า ข้าง หลัง แยกชิ้นผ้า แนวด้าย สี วัสดุ ระยะเผื่อ ความยาว และตำแหน่งซ้อน",
    "prep_body":"นำตัวจริงเข้า Angelo ตรวจหน่วย T-pose ไหล่ รอบอก เอว สะโพก รอบแขน รักแร้ และท่อนล่าง",
    "ref_image":"แกะแบบหน้า หลัง ซ้ายขวา วงแขน หัวแขน ปก ซับ สาบ รังดุม กระเป๋า ขอบพับ จับคู่แนวเย็บ ตรวจความยาวและทิศ",
    "ai_3d":"Angelo + AC9 เย็บและจำลองบน collider ตัวจริง ล็อกแขนตอนเก็บข้าง เก็บใต้วงแขนและรักแร้ทั้งสองด้านด้วย underarm_fit.py ตามแบบ เกลี่ยหัวแขนถึงท้องแขน ปลายแขนโปร่งเป็นทรงกระบอก",
    "ai_shape_qc":"ตรวจวงแขนด้านในและนอก รักแร้ หน้าและหลัง ไหล่และข้างลำตัวทั้งสองฝั่ง ไม่มีปีกแข็ง ผ้าทับ ผิวทะลุหรือขอบหยัก",
    "top":"เชื่อมแนวเย็บจริง เก็บริมมนด้วย shirt_finish.py ตรวจคอแยกชั้น ปลายปกอิสระ สาบซ้อน กระดุม รังดุม กระเป๋า ตะเข็บหนาที่ชายและแขน รักษาช่องเปิด",
    "push":"ตรวจระยะห่างจากร่างและท่อนล่างทั้งผิวในและนอก ขยับเฉพาะผ้า รักษา UV และทรง",
    "fabric":"แยกวัสดุผ้า ด้าย โบ กระดุม ซับปก ริมและสาบตามแบบ ห้ามทับวัสดุอื่น",
    "uv_visual":"ตรวจ UV รายชิ้น แนวเส้นใย รอยต่อ ขนาดลายและป้ายวัสดุ",
    "texture_request":"ออกแบบสีและลายผ้าตามบรีฟล่าสุด ให้เห็นตะเข็บและขอบพับ",
    "wear":"ส่งกลับ CC5 ตรวจ Accessory และ Transfer Skin Weights ตรวจน้ำหนักไหล่/คอ/แขน ลดแขน งอแขน ตรวจปกคอบัวด้วย capture_shirt_fit.py และ collar_pull.py",
    "physics_motion":"ตรวจยืน ปล่อยแขน งอแขน เดิน 0/24/44 ทั้งสองข้าง ดูรอยดึง ปกยก รักแร้และชายเสื้อ",
    "weave_load":"ใส่ผิวผ้าจากตัวเลือกของรอบนี้ ตรวจภาพฝังจริง Roughness, Metallic, Normal และ Base Color ผ้าต้องไม่ดูเป็นพลาสติก",
    "delivery_render":"ตรวจภาพจริงหน้า ข้าง หลัง เฉียง ท่า T และเคลื่อนไหว คืนกล้องหน้า รออนุมัติตาม Preview",
}
HELP = """AC9 · Studio Hub → Ai-cc5 Preview
python scripts/AC9.py setup | next | checklist | status | cmd N
python scripts/AC9.py init --source FILE --age YEARS [--keep-bottom CLOTH]
python scripts/AC9.py --label LABEL start N | run | done N --note TEXT | fail N --note TEXT | skip N --note TEXT
python scripts/AC9.py --label LABEL angelo <script.py in current run>
python scripts/AC9.py --label LABEL fit-contact  # resume recorded AC9 → PartFit handoff
python scripts/AC9.py --label LABEL run  # wear: reads wear_request.json and runs native checks automatically
python scripts/AC9.py --label LABEL capture AVATAR_ID CLOTH_ID "Stand Pose_F"
python scripts/AC9.py audit
ตรวจหลักฐานก่อน done ทีละขั้น ใช้ run เฉพาะขั้นสคริปต์ หยุดให้ตรวจภาพและขออนุมัติที่ Preview กำหนด"""


def current():
    owner_script = Path(OWNER[1])
    if not CC.is_dir() or not owner_script.is_file():
        raise ValueError(f"ไม่พบ Ai-CC5 Preview ที่ {owner_script} — ใช้ python scripts/AC9.py setup และตั้ง STUDIO_HUB_CC5_ROOT ให้ตรงกับ CC5 Character Kit")
    result = subprocess.run(OWNER+["checklist","--json"],cwd=CC,env=ENV,
                            capture_output=True,encoding="utf-8",timeout=90)
    if result.returncode:
        raise ValueError(result.stderr or result.stdout)
    return json.loads(result.stdout)


def dispatch(args, job):
    op = args[0]
    if op == "init":
        if any(x.split("=")[0] in ("--existing-shirt","--top-image") for x in args) or job.get("registered"):
            raise ValueError("AC9 init requires a new selected Preview round")
        return OWNER+args+["--pattern"], CC
    if not job.get("registered"):
        raise ValueError("เลือกตัวละครและลงทะเบียนรอบ AC9 ด้วย init")
    folder = Path(job["run_dir"])
    cfg = json.loads((folder/"flow_config.json").read_text(encoding="utf-8-sig"))
    if not cfg.get("pattern") or any(cfg[k]!=job[k] for k in ("story","actor","label")):
        raise ValueError("Preview scope or pattern mismatch")
    n = job["next_step"]
    step = next((s for s in job["steps"] if s["number"]==n), {})
    if op in ("start","done","fail","skip","cmd") and (len(args)<2 or args[1]!=str(n)):
        raise ValueError("Use the current step only")
    if op=="run" and len(args)!=1:
        raise ValueError("Run one step at a time")
    if op in ("angelo","capture") and step.get("record_status")!="start":
        raise ValueError("Start the current step first")
    if op=="angelo":
        script = (folder/args[1]).resolve()
        if (len(args)!=2 or not script.is_relative_to(folder.resolve()) or
                script.suffix.lower()!=".py" or not script.is_file() or
                step.get("key") not in {"prep_body","ref_image","ai_3d","ai_shape_qc","top","align","push","fabric","uv_visual","qc_blender"}):
            raise ValueError("Expected a reviewed Angelo script for this step inside this run")
        exe = os.environ.get("ANGELO_EXE") or str(Path(os.environ["LOCALAPPDATA"])/"Programs/Angelo/Angelo.exe")
        guard = "import bpy; assert any(x.endswith('.ac9_cloth_sim') for x in bpy.context.preferences.addons.keys()), 'AC9 disabled'"
        return [exe,"-b","--disable-autoexec","--python-exit-code","1","--python-expr",guard,"-P",str(script)],folder
    if op=="capture":
        if step.get("key")!="wear" or len(args)!=4:
            raise ValueError("Use capture at wear with actor ID, cloth ID and pose")
        return [sys.executable,"cc5call.py","cc5/capture_shirt_fit.py",f"out={folder}",
                "avatar_id="+args[1],"cloth_id="+args[2],"stand="+args[3]],GP
    if op=="audit":
        return [sys.executable,str(GP/"collar_pull.py"),"pattern_fitted_yup.obj","shirt_t.obj","shirt_stand.obj"],folder
    if op not in ("next","checklist","status","cmd","run","start","fail","done","skip","skip-na","split-uv","sync-review"):
        raise ValueError(HELP)
    return OWNER+args,CC


def _wear_module():
    from importlib.util import module_from_spec, spec_from_file_location
    spec=spec_from_file_location("shared_cc5_wear",GP/"wear_workflow.py")
    m=module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def wear_request(job,step,**kwargs):
    return _wear_module().wear_request(job,step,**kwargs)


def run_wear(job,step):
    return _wear_module().run_wear(job,step)


def main(argv):
    args = list(argv or ["next"])
    if args[0] in ("--help","help","-h"):
        print(HELP)
        return 0
    if args == ["setup"]:
        dino = portable.roots(ROOT, Path(os.environ.get("LOCALAPPDATA", Path.home()/"AppData/Local"))/"MyComp Bot")["mycomp"]
        route = next(r for r in portable.augment([], ROOT, dino) if r["id"] == "ac9-cloth")
        print(portable.setup_text(route))
        return 0
    label = None
    if args[0]=="--label":
        label,args = args[1],args[2:]
    op = args[0]
    job = current()
    if not job.get("registered") and op=="init":
        job["steps"]=[]
    reading = op in {"next","status","cmd","checklist","audit"}
    if not reading and op!="init" and (not label or label!=job.get("label")):
        raise ValueError("Use --label with the current Preview label")
    step = next((s for s in job.get("steps",[]) if s["number"]==job.get("next_step")), {})
    key = step.get("key") or op
    title = f"AC9 · {op} · " + (f"{step['number']}/{len(job['steps'])} {step['title']}" if step else "ลงทะเบียน" if op=="init" else "ตรวจสถานะ")
    scope = dict(workflow="cc5",story=job.get("story"),actor=job.get("actor"),step=key,
                 run_id=job.get("label"),label=title)
    fields=dict(source="ac9_cli",call_id=uuid.uuid4().hex,scope=scope,tool_id="ac9-cloth",
                tool="AC9",operation=op,activity_mode="check" if reading else "edit",
                **activity.identity())
    activity._event(ROOT,"workspace_tool_started",**fields)
    code = 1
    try:
        if op=="fit-contact":
            if len(args)!=1:raise ValueError("fit-contact takes no extra arguments")
            dispatch(["next"],job)  # validate current Preview scope and AC9 pattern
            partfit.run(job,mandatory=True)
            code=0
            return code
        if not job.get("registered") and reading and op!="audit":
            print(HELP)
            code=0
            return code
        cmd,cwd = dispatch(args,job)
        if op=="run" and key=="wear":
            code=run_wear(job,step)
            return code
        if args==["checklist","--json"]:
            for row in job["steps"]:
                row["ac9_check"]=DETAILS.get(row["key"],row["title"])
            print(json.dumps(job,ensure_ascii=False,indent=2))
            code=0
            return code
        if "--json" not in args:
            print(title,job.get("story"),job.get("actor"),job.get("label"),flush=True)
            for s in (job.get("steps",[]) if op=="checklist" else [step]):
                if s.get("key") in DETAILS:
                    print(s["number"],DETAILS[s["key"]],flush=True)
        if op=="capture":
            from importlib.util import spec_from_file_location, module_from_spec
            spec=spec_from_file_location("ac9_cc5call",GP/"cc5call.py")
            bridge=module_from_spec(spec)
            spec.loader.exec_module(bridge)
            response=bridge.call(str(GP/cmd[2]),dict(x.split("=",1) for x in cmd[3:]))
            print(response.get("log",""))
            code=0 if response.get("status")=="ok" else 1
        else:
            if op=="done" and key=="wear":
                wear_request(job,step,require_bound=True)
            if op=="done" and key=="ai_3d":
                partfit.run(job)  # receipts stay in this round; never marks the stage done itself
            code = subprocess.run(cmd,cwd=cwd,env=ENV).returncode
            if code==0 and op=="angelo" and key=="ai_3d":
                code=1  # failures in the automatic handoff must be visible to the caller
                partfit.run(job,producer=args[1])
                code=0
        return code
    finally:
        activity._event(ROOT,"workspace_tool_finished",**fields,
                        status="failed" if code or op=="fail" else "returned")


if __name__=="__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except (OSError,ValueError,IndexError,KeyError,subprocess.SubprocessError) as error:
        sys.exit("AC9: "+str(error))

