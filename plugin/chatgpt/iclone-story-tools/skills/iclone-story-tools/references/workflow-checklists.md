# เกณฑ์ตรวจงานฉบับเต็มใน Story Pipeline

## Highest-priority production rule
**CENTRAL WORKSHEET IS THE AUTHORITATIVE PRODUCTION GATE — GPT, Codex and Terminal alike.** Start/resume the exact story/part via central_work_standard, read its requested or next allowed step and actual shot execution card. For every actual Terminal/MCP scene_command write, supply workflow={"story":actual_story,"part":actual_part,"shot":exact_card_id}; the registered server runs the existing scoped central resume for step 4 (pose/AccuPOSE preparation) or step 7 (camera), checks live scene, board, planned actors/camera and inclusive shot scope before sending the Bridge request. Batch one worksheet step and one shot. Dry-run is planning only. Do not bypass this gate with raw client exchange, the retired Python Live console, old Preview, ad-hoc scripts or arbitrary remote execution. Existing specialized native tools remain subject to the same central worksheet. After each related edit batch, run the returned scoped repair_check; record real visual/playback/audio and native evidence in the existing review, never treat applied/readback as passed. Failed/pending blocks advancement where the worksheet says so; targeted repairs use its allowed-step result. Preserve completed work. An explicit render instruction from the user is a passing user review for the exact current story and part. For every part, use central_work_standard(action=render_approved, user_said=<actual instruction>) or the confirmed native Render button. Keep automatic QA results as measured. Verify the saved canonical project, exact range, Switch, output and MP4 metadata. Forma first for suitable procedural hard-surface geometry, Blender only when needed. No parallel checklist, queue, or approval ledger.

ใช้กับฉากจริงใน iClone ทีละข้อ ตามลำดับเดิมของ AI Preview แต่ไม่รันโปรแกรมหรือคิว AI Preview เดิม ไม่ใช้คำว่า “ผ่าน” ถ้าไม่มีหลักฐานจริง

**Mandatory first stage for a new part:** follow the direct-chat pre-production rule in the authoritative work-standard.md. The receiving AI calls central_work_standard(action="prepare_prompt") itself, analyzes real timed source and sends the detailed copy-ready production command in the current chat before storyboard. No extension or auto-injection; no extra user command. If prompt-only, stop there; if production authorized, continue the existing central gates.

## 1. บทและแผน

1. อ่านบทเต็ม สตอรี่บอร์ดฉบับที่ผู้ใช้อนุมัติ และฟังเสียงท่อนจริงก่อนแตะไทม์ไลน์; ยืนยันเรื่อง ท่อน คนพูด คนฟัง และช่วงเฟรม
2. กำหนดเหตุการณ์และตำแหน่งซ้าย–ขวาในเฟรมจากบอร์ดทีละช่อง ไม่เพิ่มช็อตเอง

### มาตรฐานบังคับ: Storyboard จากเสียงถอดข้อความทุกท่อนใหม่
- เมื่อเริ่มหรือกลับมาทำท่อน ให้ central_work_standard โหลดไฟล์ WAV ที่ตัดแล้วกับ JSON คู่กัน ตรวจความยาวและข้อความ/ช่วงเวลาจริง แล้วเตรียมบอร์ดแบบท่อน 2: เลขช็อต เวลาต้น-ท้าย เฟรม ข้อความตามบท ภาพร่างกำกับจริงและคำอธิบายภาพ ไม่แต่งเหตุการณ์หรือคำพูดเพิ่ม
- แยกเวลาจาก transcript ออกจาก editorial cut กลางประโยค; การแบ่งตามช่วงถอดเสียงเป็นบัตรเวลาเบื้องต้น ไม่บังคับหนึ่งประโยคต่อหนึ่งช็อต
- ทุกช็อตระบุเลขกล้อง/ช็อต ขนาดภาพ มุม เลนส์ การเคลื่อนกล้อง และ DOF เปิดหรือปิด ระบุจุดโฟกัสและเหตุผลที่จะเบลอฉากหลัง ไม่เบลอจนปิดข้อมูลสำคัญ ตรวจภาพจริงก่อนรับรอง
- ใช้ภาพบอร์ดเดิมเมื่อมีแล้ว ไม่สร้างซ้ำ; ถ้ายังไม่มี ให้สร้างภาพร่างกำกับจากบทและทรัพยากรจริงด้วยเครื่องมือภาพที่ได้รับอนุญาต แสดงบอร์ดแบบท่อน 2 (สองช็อตต่อหน้าเป็นแบบอ้างอิง) พร้อมบัตรเวลาและกล้องจากใบงานเดียว ช่องว่าง/ข้อความไม่ถือว่าบอร์ดภาพผ่าน ห้ามข้ามไปลงฉากใหม่ถ้าแผนยังไม่ครบ

### แผนรายช็อตฉบับละเอียด (direction_version = 2)
ใช้กับทุกแผนใหม่หรือแผนที่ปรับใหม่ ระบุ direction_version: 2 ที่ระดับ part; bootstrap ใหม่ระบุให้อัตโนมัติ. ห้ามสร้างรายละเอียดสมมุติหรือทำเครื่องหมายผ่านเพียงเพราะโครงสร้างครบ. แผนเดิมที่มีใบตรวจ group=plan ผ่านอยู่แล้วและไม่มีเวอร์ชัน จะได้สถานะ legacy_recorded จากเจ้าของใบตรวจเดิม; ถ้า hash ของ revision เดิมไม่ตรง จะระบุ legacy_recorded_unbound ไม่ใช่การยืนยันว่า revision ปัจจุบันผ่าน QA. เมื่อปรับแผนเก่าให้ใช้เวอร์ชัน 2; ไม่แก้สถานะใบตรวจเดิมทิ้งอัตโนมัติ.
- ฟิลด์เดิม id, t, frames, subject, scene, size, focal (mm), angle, move (cm; 0=ล็อก), dof, framing, show_feet และ board_image ของช็อตจริง. scene ใช้ scene ของ part ได้หากตรงกัน. กล้องที่เคลื่อนต้องมี camera_move_note และ camera_path เป็นรายการ {frame, intent} เรียงเฟรมจริงรวมต้นและท้าย; intent เป็นทิศทาง/องค์ประกอบที่ตรวจได้ ไม่เดาพิกัดโลกก่อนวัด. ถ้าเปลี่ยนเลนส์/โฟกัสใช้ focal_keys [{frame,mm}] / focus_keys [{frame,focus}] ตามแผนจริง. ส่งคีย์ให้ AI/เครื่องมือที่รองรับ ไม่ถือว่าการ์ดเป็นคำสั่ง native ที่รันแล้ว.
- acting ของตัวละครแต่ละคน: actor (ชื่อ/รุ่นอายุจริง), action, visible, screen_position, body_mode pose/motion, travel, motion_source, face_required, look_at, face_exclusion_reason หากไม่เห็นหน้า. คนที่เห็นจริงระบุ start_position/end_position, start_pose/end_pose และ beats: [{frames:[ต้น,ท้าย],action,gaze,expression,hands,feet,speech:{mode:"silent|listen|narration_only|dialogue",segment_ids:[เลขลำดับ transcript จริง]}}]. ช่วงเฟรมรวมปลายทั้งสอง เรียงต่อเนื่องครอบคลุมช็อต; ระบุไม่เกี่ยวข้องอย่างชัดเจน ห้ามใส่คีย์หรือคำพูดเกินจำเป็น. dialogue อ้าง segment จริงที่ทับช่วง beat; ต้องฟังเสียงจริงเพื่อยืนยันคนพูด. ภาพ insert/ฉากไม่มีคนใช้ acting:[] และ no_cast_reason จริง ไม่สร้างตัวละครเพิ่มเพื่อให้ผ่าน.
- props: รายการชื่อทรัพย์สินจริงหรือ []; prop_actions: [{prop,frames:[ต้น,ท้าย],actor:ชื่อจริงหรือตั้ง null เมื่อเป็นของคงที่,action,contact}] ครบพร็อพที่ระบุ. lighting_note ระบุแสง/บรรยากาศตามฉากจริง, lighting_keys เมื่อมีการเปลี่ยน. continuity:{start,end,cut_reason} ผูกต้น–ท้ายกับช็อตข้างเคียง/ท่อน. tool_routes:[{tool,purpose}] เลือกจาก registry/คู่มือที่ตรวจจริง; qa:[ข้อความเกณฑ์ที่วัด/ดูจริงได้]. ไม่บังคับสร้างพร็อพ/โมชั่น/คีย์ที่ไม่จำเป็น.
- อ่าน storyboard.direction_validation และ execution ของทุกช็อตจาก central_work_standard. ข้อมูลไม่ครบหรือขาด WAV/transcript จะขึ้น blocked และยังเห็นแผนที่ประกาศไว้เท่าที่มี ไม่ถือว่าเสียงผ่าน. ตรวจภาพจริง การเคลื่อนไหว ตำแหน่ง กล้องและเสียงจริงตามใบตรวจเดิม; structural validation ไม่ใช่ผล live QA.


### การทำงานตามบอร์ดแบบเร็ว (ใช้ใบงานเดิม)
- ใช้ execution ของช็อตจาก central_work_standard เป็นคำสั่งเดียว: เลขกล้อง เฟรม ภาพอ้างอิง ระยะภาพ/ขอบภาพ เลนส์ มุม การเคลื่อน DOF ตัวละคร การแสดง แหล่งโมชั่น และการเดิน ห้ามตีความซ้ำระหว่างวางฉาก
- ระยะครึ่งตัว/ใกล้และ insert ไม่ต้องเห็นเท้า เว้นแต่บทหรือบอร์ดกำหนดให้เห็น; ไม่ต้องเจนโมชั่นสำหรับคนที่เพียงยืนฟัง ถือของ หรือท่าค้าง ใช้ท่าเดิมและเติมสีหน้า/กะพริบตาเท่าที่บทต้องการ
- start/resume อ่านชื่อฉากและแทร็กจริงแบบไม่เล่นทั้งท่อน; ซ่อมเฉพาะช็อตที่สั่งด้วย repair_check; review คือการตรวจทั้งท่อนโดยตั้งใจ และ render_check ยังคงตรวจส่งมอบตามเกณฑ์เต็ม ไม่เปลี่ยนผลตรวจที่ไม่ผ่านเป็นผ่าน
- ใช้ Render Preset MP4 1920×1080 / 60 fps จากเมนูจริง หากตั้งค่าเดิมผิด ให้ปรับก่อนเริ่มตรวจ/เรนเดอร์ ไม่ลดเฟรมหรือคุณภาพเพื่อแก้ปัญหาความเร็วของระบบ

### ไฟล์งานเดียวต่อท่อนและเครื่องมือใช้ซ้ำ
- ใช้ไฟล์ที่กำหนดใน part spec เท่านั้น: งานใหม่ \`{SAVE}/ชื่อเรื่อง/ท่อนN.iProject\` และ \`{VIDEO}/ชื่อเรื่อง/N.mp4\` แก้และเซฟทับไฟล์โปรเจกต์เดิม ไม่ตั้งชื่อทดลองเพิ่ม ไม่ใช้ Handoff เป็นที่เก็บโปรเจกต์
- ตรวจชื่อและเส้นทางไฟล์ปลายทางก่อนเริ่มงาน ไม่สร้างโปรเจกต์ซ้ำเพื่อเปลี่ยนกล้อง/โมชั่น/แสง; ล้างสำเนาทดลองที่ผู้ใช้อนุญาตหลังยืนยันฉบับไฟนอล ไม่ลบต้นฉบับหรือไฟล์กู้คืนที่ไม่ทราบหน้าที่
- ใช้เครื่องมือ/สคริปต์เดิมจาก catalog และ Story Pipeline ก่อนเสมอ งานประจำไม่ต้องเขียน .py ใหม่ทุกครั้ง; หากต้องเพิ่มความสามารถซ้ำให้แก้เจ้าของเดิมและทดสอบ เก็บบันทึกผลในใบงานเดิม ไม่ทิ้งไฟล์คำสั่งชั่วคราวจำนวนมาก

## 2. ฉากและตัวละคร

1. ตรวจชื่อไฟล์ฉากและตัวละครจริง รวมถึงรุ่น ชุด สีผิว ตำแหน่ง แกนตัว ถ่ายต่อจากท่อนข้างเคียง
2. รักษาต้นฉบับ ทำเฉพาะไฟล์ท่อนที่อนุญาต และใช้จอที่ผู้ใช้ระบุ

## 3. เสียง

**ตรวจเวลาเสียงจริงก่อนสร้างคีย์ (Audio Timeline Alignment):** งานทั้งท่อนต้องตรวจ Project Sound และใช้ audio_mix_probe วัด waveform จากเสียงจริงใน iClone ก่อนจัดกล้อง/โมชั่น/ลิปซิงก์ที่อิงบท. ดู timeline_alignment: ต้องมี plan_compatible=true ก่อน automated timed write; ใช้ beats[].native_frames ที่วัดได้ ไม่ใช้เวลาจาก master ที่ยังไม่หักช่วงตัด. หากตัดเสียงใหม่ ให้ประกาศ WAV ที่ใช้อยู่จริงในใบงาน และเก็บ native_audio_alignment.original_wav + source_offset_samples พร้อม transcript ที่หักเวลาแล้ว; ระบบพิสูจน์ PCM ตรงกับช่วงต้นฉบับและ waveform ของ mix จริง. ห้ามแทนเสียงเดิมหรือย้ายตัวละครเดิมอัตโนมัติ. range_matches=false คือช่วงโปรเจกต์ไม่ตรงท้ายเสียง ต้องแก้ก่อนตรวจจบ/ส่งมอบ. Direct owner edit ที่เจ้าของระบุเฟรมตรง ๆ ยังใช้เฟรมที่ระบุได้ตามกฎเดิม แต่หาก AI คำนวณเฟรมจากคำบรรยายเองต้องอ่าน probe ก่อน. เสียงไม่ตรงให้ใช้ offset และเฟรมแก้จริง ไม่วนตรวจกล้องเดิม. แผนแยกสถานที่ใช้สัญญาเสียงเฉพาะ segment เดิม.


1. เปิด Project Sound และฟังต้น–กลาง–ท้าย: ไฟล์เดียวตรงท่อนที่เฟรมต้น ไม่มีเสียงซ้อนหรือคำตก
2. แยกช่วงคำพูดจริงสำหรับลิปซิงก์ แต่ไม่ฝังเสียงเพิ่ม

## 4. การแสดงและโมชั่น

1. เลือกจากคลังจริงตามบท: ผู้พูดขยับอย่างมีจังหวะ ผู้ฟังมีปฏิกิริยาเบา ๆ อย่าใช้คลิปเดียวกันและจังหวะเดียวกันหลายคน
2. ให้ภาพดูช้าด้วยคลิปที่นิ่งก่อน ตัวละครนิทานพื้นบ้านเริ่มลองที่ 65–70% เมื่อเหมาะ ไม่ใช้ 100% เป็นค่าปกติ ห้ามต่ำกว่า 65%; ถ้า mocap 60 fps ยืดแล้วซ้ำเฟรม ให้ใช้คลิปนิ่งกว่าที่เล่นลื่นแทน ไม่เร่ง/ชะลอเสียงเพื่อกลบปัญหา
3. รอยต่อในช็อตเดียว: ใช้เทคเดียวเมื่อทำได้ จับท่าท้ายและท่าต้นให้ต่อกันตามบท ห้ามซ้อนคลิปหรือช่วง fade จนโมชั่นแย่งกัน ทำ X ได้เมื่อใช้ตัวจับเฟดสองด้านช่วงเดียวกัน ไม่ใช่ให้ตัวคลิปทับกัน และห้ามอาศัยคัตกล้องซ่อนท่ากระโดด ท่าที่ต้องพร้อมตอนคัตให้เริ่มไหลก่อนคัตอย่างน้อย 0.25 วินาที (15 เฟรมที่ 60 fps) และถึงท่าเปิดก่อนกล้องเข้า ตรวจคลิปที่เริ่มตรงคัตหรือภายใน 0.20 วินาทีหลังคัต แยกท่าที่บทตั้งใจให้เกิดหลังคัตโดยบันทึกชนิด เฟรม และเหตุผล ห้ามขยับคัตหรือดึงตัวจากอีกห้องมาข้ามเฟรม
4. จับคู่ตำแหน่งและทิศ root ท่าปลาย/ต้น เท้าข้างที่รับน้ำหนัก มือ หัว และสายตา ให้มีจังหวะเริ่ม/ผ่อนก่อนเปลี่ยนท่า; ไม่อาศัยคัตกล้องซ่อนการกระโดด
5. ตรวจทุกตัวที่อยู่ในภาพ: กะพริบ สายตา Motion Face 65–75% ตามการ์ดตรวจเมื่อเหมาะกับอารมณ์ ไม่ใช้แทนค่า Speed ของโมชั่นตัว สีหน้าและการตอบสนองไม่ขึ้นพร้อมกัน. ตามกฎเดิม Head_Turn_Down/Up พยักหน้าอย่างช้า ๆ รอบ 4.5–7.5 วินาที ต่างจังหวะและน้ำหนักรายตัว; สำหรับท่านิ่ง/ถือของใช้ค่าอ้างอิงน้ำหนัก 0.45–0.55 รอบประมาณ 6 วินาที และคีย์กะพริบสองข้างทุก 3–5.5 วินาทีเมื่อช่วงภาพเอื้อ ตรวจการเคลื่อนไหวจริงและจำนวนคีย์ ไม่ใช้คีย์สีหน้าแทน Motion Face
6. เล่นรอยต่อเดิมในกล้องเดิม วนก่อนและหลัง 1–2 วินาทีด้วยภาพจริงอย่างน้อย 30 fps; เช็กเฟรมสงสัยกับ Timeline/root keys ตรวจเท้าลอย ไถล ท่าค้าง ศีรษะหรือมือสะบัด
7. ตรวจชื่อและขอบของคลิปทั้งสองฝั่ง พร้อมช่วง fade ที่อ่านได้จริง รอยต่อแบบวางขอบชนกันใช้ได้ถ้าท่าต่อเนื่องและเล่นจริงผ่าน ถ้ามีช่องว่างให้ใช้เทคต่อเนื่องหรือช่วงเชื่อมทางเดียวที่ครอบคลุมช่องโดยไม่เข้าไปซ้อนคลิปก่อนหน้า ตอนนำเข้าให้สร้างสามเหลี่ยมเดี่ยวที่ด้านไม่มีคลิปต่อ และสร้าง X จากคู่เฟดช่วงเดียวกันเมื่อมีคลิปต่อในตำแหน่งเดิม ห้ามให้สองคลิปดึงท่าพร้อมกันผิดช่วง เกณฑ์เก่าเรื่อง gap บังคับและ X ไม่ใช้แล้ว ตรวจหัว สายตา root และจุดสัมผัสจากกล้องจริง

8. บังคับตรวจความต่อเนื่องจริงทุกกล้อง ไม่ใช่แค่ช่วง Transition: ทุกตัวละครในบอร์ดต้องระบุ action และ travel (เดินย้ายตำแหน่งจริงหรืออยู่ที่เดิม) จากเนื้อเรื่องก่อนลงมือ ห้ามใช้ท่าค้างแทนการเดินตามบท ตรวจการเคลื่อนกล้องร่วมกับตำแหน่ง/ทิศของตัวละครในกล้องเดียวกัน
9. Native playback gate: เล่นจริงจากต้นถึงท้ายช็อตและเก็บเฟรมจริงตามมาตรฐานอย่างน้อย 30 ตัวอย่างต่อวินาที (หรือ FPS ต้นฉบับเมื่อต่ำกว่า 30) ห้ามนับการกระโดดเวลา/เฟรมซ้ำเป็นการเล่นจริง ตรวจทั้งรอยต่อและทุกช่วงในช็อต ห้ามให้ข้ามไป PASS ถ้าขาดเฟรมหรือวัดไม่ได้ แสดงเลขช็อต ตัวละคร คู่เฟรม และค่าที่ผิดปกติ ตรวจการเดิน ตำแหน่งตัวละคร/การสลับตัว มือ เท้า สะโพก หัว ตำแหน่งและมุมกล้อง และการเคลื่อนของตัวละครเทียบกล้อง
10. ค่า continuity ใน policy เป็นค่าตั้งต้นสำหรับแจ้งจุดต้องตรวจ ไม่ใช่มาตรฐานสากลหรือหลักฐานว่าภาพสวย; เมื่อเกินให้ค้างแก้และตรวจรอยต่อจากภาพจริง ห้ามใช้ค่า Speed/Transition หรือเครื่องหมายว่าใส่แล้วเป็นผลผ่าน และห้ามใช้ไฟล์เดิมที่ไม่ได้ผูกกับการเล่นจริงรอบปัจจุบันมายืนยันแทน. ถ้ากล้องตั้งใจเคลื่อน ต้องมีระยะ/ทิศตามบอร์ด (move เป็นระยะเซนติเมตร; 0 คือกล้องนิ่ง) และตรวจเส้นทางจริง ไม่แก้ด้วยการซ่อนคัต. ก่อนส่งงานต้องมีภาพเล่นจริงที่ยืนยันการแสดงและความต่อเนื่องด้วย

<!-- CENTRAL_ACTING_POLICY_V1
{"body_speed":[0.65,0.7],"face_speed":[0.65,0.75],"body_gap_seconds":1.0,"face_gap_seconds":0.6,"gap_bounds_seconds":[0.3,2.0],"head_period_seconds":[4.5,7.5],"head_pose_weight":[0.45,0.55],"blink_period_seconds":[3.0,5.5],"blink":"Normal","continuity":{"minimum_sample_fps":30,"head_deg_s_review":90,"root_cm_s_review":220,"local_hip_cm_s_review":120,"local_hand_cm_s_review":200,"local_foot_cm_s_review":250,"camera_cm_s_review":150,"camera_deg_s_review":90,"view_deg_s_review":100,"min_travel_cm":10,"camera_move_tolerance_cm":2,"camera_move_tolerance_ratio":0.15},"camera_motion_default":{"mode":"slow_push_or_pull","per_shot":true,"visible_during_playback":true,"static_exception":"explicit_board_or_user_direction","measure_path_cm":true,"optical_zoom_when_requested":"key_start_peak_end_and_verify_native_lens_readback","differentiate_dolly_and_optical_zoom":true},"join_mode":"paired_handles_no_body_overlap","entry_preroll_seconds":0.25,"entry_late_watch_seconds":0.2}
-->

### มาตรฐานบังคับ: Look At ตามสตอรี่บอร์ด
- ถ้าบอร์ดหรือบทระบุว่าตัวละครมองคน วัตถุ หรือกล้อง ให้ใช้ Look At เป็นทางเลือกหลัก ไม่คีย์หมุนหัวซ้ำเพื่อแทนการติดตามเป้าหมาย ระบุตัวละคร เป้าหมาย และเฟรมเริ่ม/สิ้นสุดรายช็อตก่อนลงมือ
- วิธีใส่: ไปเฟรมที่ต้องเริ่มมอง เลือกตัวละครที่มอง (ไม่ใช่เป้าหมาย) คลิกขวาใน Viewport > Look At > Look at Target แล้วคลิกคนหรือวัตถุที่ต้องมอง; ถ้าบอร์ดกำหนดให้มองกล้องโดยตรงจึงเลือก Look at Camera. ตรวจชื่อ/ตำแหน่งเป้าหมายและผลจริงในภาพ ไม่เลือกวัตถุผิดตัวหรือใช้กล้องแทนคน
- วิธีปรับ: เปิด Modify > Look At ตรวจเป้าหมายและปรับน้ำหนักหัว/ตาตามตัวควบคุมที่มีจริงในรุ่นที่ใช้งาน ให้ท่าลำตัว มือ และโมชั่นเดิมไม่เสีย ห้ามบังคับค่าหรือชื่อ API ที่ยังไม่ตรวจสอบ
- วิธีถอด: ไปที่เฟรมสิ้นสุดช่วงมอง เลือกตัวละครเดิม > Modify > Look At > Set Free เพื่อยกเลิกความสัมพันธ์กับเป้าหมายจริง ไม่ใช่ลดน้ำหนักเป็นศูนย์อย่างเดียว ตรวจคีย์ Look At ใน Timeline และขอบเขตเฟรม; อย่าลบแทร็กทั้งท่อนหรือทำลาย Look At ของช็อตอื่น ก่อน Attach/Link พร็อพที่เป็นเป้าหมายเดิม ต้อง Set Free เพื่อป้องกันวงจร dependency
- หากต้องเปลี่ยนเป้าหมาย ให้ตรวจช่วงสิ้นสุดของเป้าหมายเดิมและตั้งเป้าหมายใหม่เฉพาะเฟรมตามบอร์ด หากไม่พบ Set Free หรือตัวควบคุมที่ระบุ ให้ตรวจ UI จริงและรายงานข้อจำกัด ห้ามเดาชื่อปุ่มหรือรายงานผ่าน
- ตรวจต้น–กลาง–ท้ายและคัตถัดไปด้วย Switch และเล่นจริง: สายตาตรงเป้าหมาย ไม่หมุนคอผิดธรรมชาติ ไม่มองตามหลังจังหวะที่ต้องหยุด ไม่เปลี่ยนโพส เท้า ลิปซิงก์ หรือโมชั่นของช็อตอื่น บันทึกตัวละคร เป้าหมาย เฟรม และผลก่อน/หลัง แยกใส่แล้วจากตรวจผ่าน

### มาตรฐานบังคับ: Motion Face (คลิปหน้าและศีรษะ)
- วาง Motion Face ตั้งแต่ขั้น Motion หลังจัดท่าตัวและระบุช่วงที่ตัวละครอยู่ในภาพแล้ว ก่อนลิปซิงก์ ตั้ง Auto Blink แบบ Normal ก่อน → คลิป Motion Face → ลิปซิงก์เฉพาะช่วงพูดจริง → คีย์สีหน้าตามจังหวะบทเป็นชั้นแยก (Face Key) ไม่ใช้คีย์สีหน้าล้วนแทนคลิป Motion Face
- ทำกับตัวละครที่เห็นหน้าในภาพ โดยเฉพาะช่วงยืนฟัง รอ คิด มอง หรือรับปฏิกิริยาเพื่อไม่ให้ค้างนิ่ง ใช้ช่วงที่มองเห็นเป็นหลักและเผื่อได้ราวครึ่งวินาทีเมื่อไม่ทับช็อตที่อนุมัติแล้ว ไม่ใส่ยาวทั้งท่อนโดยไม่ดูว่าใครอยู่ในภาพ
- เลือกคลิป Digital Soul 100+ (.iTalk) ตามบท: Watch/Look front สำหรับฟังหรือมอง, Think สำหรับจังหวะคิด, Read สำหรับอ่านจริง เริ่มลอง 65–75% เมื่อเหมาะกับคลิป เหลื่อมจังหวะของแต่ละคน รักษาทิศสายตา ไม่ให้หัวสะบัด และใช้ช่วงเปลี่ยนผ่านเมื่อจำเป็น ไม่ซ้อนทั้งคลิป
- ถ้ากลับมาแก้ฉากที่มีลิปซิงก์หรือช็อตผ่านแล้ว ห้ามล้างแทร็กหรือใส่คลิปทับยาว ตรวจช่วงคลิปจริงใน Timeline และเล่นต้น–กลาง–ท้ายกับรอยคัต: หน้าและหัวขยับพอดี คนฟังไม่ทำปากเหมือนพูด สายตายังตรง และลิปซิงก์/ช็อตเดิมไม่เสีย

- หลังลงลิปซิงก์จึงเพิ่มคีย์สีหน้าตามบท เน้นคิ้ว ตา และจมูกช่วงพูด ไม่ทับรูปปากหรือกราม ตรวจค่าน้ำหนักลิปซิงก์จริงและเล่นพร้อมเสียงหลังแต่งหน้า การมีจำนวนคีย์ครบอย่างเดียวไม่ถือว่าผ่าน

## 5. ลิปซิงก์

1. ใช้ผู้พูดและช่วงตามเสียงจริงเท่านั้น ตรวจ Viseme ทั้งคำแรกและท้ายคำ ฟังและดูปากพร้อมกัน
2. ตัวอื่นและช่วงบรรยายไม่ขยับปากตามเสียง; สีหน้า ฟันและคางยังเป็นธรรมชาติ

## 6. พร็อพและฉาก

1. จัดพร็อพตามบทและตรวจสัมผัสก่อน Attach ให้ถูกกระดูก
2. ตรวจต้น–กลาง–ท้ายว่ามือ นิ้ว ร่างกาย เสื้อผ้า และพร็อพไม่ทะลุและไม่ลอย

## 7. กล้องและแสง

- เมื่อผู้ใช้สั่งซูมเข้า–ออก ให้คีย์ระยะเลนส์ต้น–เข้ามากสุด–ท้าย (มม.) เป็นเส้นต่อเนื่องตามบอร์ด และตรวจค่าจากกล้องจริงกับภาพเล่น ห้ามถือว่าระยะดอลลี่หรือการเปลี่ยนเลนส์เฉพาะตอนคัตเป็นหลักฐานว่าเกิดซูมเข้า–ออก

- ค่าเริ่มต้นของทุกช็อตให้กล้องเคลื่อนเข้า–ออกช้า ๆ จนสังเกตได้จริงขณะเล่น โดยคุมจุดสนใจและกรอบตลอดช่วง ระบุทิศทางและระยะในบอร์ด ถ้าบอร์ดหรือผู้ใช้กำหนดกล้องนิ่ง ให้บันทึกเหตุผลเฉพาะช็อต

1. เปิดบอร์ดคู่กับเฟรมจริงของทุกช็อต เทียบคนในภาพ ตำแหน่งซ้ายขวา หน้า/หลัง ระยะภาพ ระดับ/แกนกล้อง มือและจุดสนใจ
2. เช็กแสงบนหน้าและแสงต่อกัน โฟกัส กล้องเคลื่อนอย่างมีเหตุผล ใช้ Switch จริงและไม่ตัดกลบโมชั่นที่ยังไม่ผ่าน
3. ก่อนตั้งกล้องแต่ละช็อต ทำใบเทียบภาพ: ใครอยู่ซ้าย–ขวา/หน้า–หลัง จุดที่ต้องเห็นและต้องไม่เห็น ขนาดใบหน้า แนวสายตา ขอบตัดบน–ล่าง (ครึ่งอก เอว หรือครึ่งหัวตามบอร์ด) และช่องว่างเหนือหัว วัดเป็นเปอร์เซ็นต์ของกรอบภาพจากบอร์ด ไม่ใช้จำนวนพิกเซลดิบเมื่ออัตราส่วนภาพต่างกัน
4. ระบุระดับกล้องเทียบจุดบนตัวหรือพร็อพ (ตา ไหล่ อก เอว ขอบหน้าต่าง) ก่อนวางกรอบ; พอเทียบตรงแล้วจดความสูงจริงจากพื้น ณ จุดตั้งกล้องเป็นซม. มุมก้ม–เงย/แกน เลนส์และขนาดเฟรมที่ใช้ บอร์ดวาดบอกตำแหน่งในภาพ ไม่บอกตัวเลขความสูงโลกจริง: อย่าเดาตัวเลขหรือแก้ด้วยเลนส์อย่างเดียว
5. เปิดภาพบอร์ดเทียบภาพจาก Switch ที่ต้น–กลาง–ท้ายและเฟรมท่าหลัก ตรวจระยะเหนือหัว ตำแหน่งตา ขอบตัด องค์ประกอบ แกนและจำนวนคน; ถ้าสัดส่วนบอร์ดต่าง ให้รักษาคน ท่าที่ต้องเห็น และขอบตัดเป็นหลัก ห้ามครอปหรือยืดบอร์ดจนตัดความหมาย
6. ถ้าไม่ตรง ให้กลับข้อ 7 ปรับตำแหน่ง/ระดับแล้วค่อยปรับเลนส์ ห้ามติ๊กผ่านข้อ 8 เพราะมีชื่อกล้องหรือภาพครบ; จดส่วนที่ยังต่าง พร้อมเฟรมตรวจจริง ก่อนเข้าข้อ 9

## 8. ตรวจทั้งท่อน

1. เล่นภาพและเสียงจริงครบทั้งท่อนจาก Switch ที่ 30 fps ขึ้นไป; ดูช่วงเริ่ม กลาง ท้าย และคัตของทุกช็อต
2. ภาพนิ่งใช้ตรวจเฟรมและแสงเท่านั้น; ภาพไม่ตรงบอร์ด ท่ากระตุก เสียงซ้ำ/เหลื่อม หรือท่าหายให้ถือว่ายังไม่ผ่านและกลับไปซ่อมข้อที่เกี่ยวข้อง
3. บันทึกตัวละคร ช็อต เวลา จุดที่ผิด สิ่งที่แก้ และผลเล่นซ้ำ ตรวจต่อกับท่อนก่อน/ถัดไปถ้ามี

## 9. เซฟและส่งมอบ

1. เซฟงานผ่าน central_work_standard (step=9, action=save_progress) ไปยังไฟล์ท่อนเดิมโดยตรงผ่าน RLPy แล้วตรวจชื่อ ตำแหน่ง และเวลาเซฟ
2. เรนเดอร์เมื่อผู้ใช้อนุมัติฉากและปลายทางเท่านั้น; เปิด MP4 ใหม่ตรวจวิดีโอ ระยะ เฟรมจริงและเสียงที่ได้ยิน ไม่ใช่แค่มีแทร็กเสียง

## ต้นทางที่ยังใช้อ่านในโปรเจกต์

อ่าน docs/rules.md ตามลำดับเวลา โดยคำสั่งล่าสุดของเรื่องและท่อนชนะตัวอย่างเก่า; ดู docs/motion_direction_10pass.md, docs/CAMERA_GUIDE.md, docs/DELIVERY_CHECKLIST.md และคู่มือเดิม 18 หมวดที่อยู่ในปลั๊กอินนี้ ครบทั้งบท ฉาก เสียง ท่า หน้า ปาก พร็อพ กล้อง ตรวจงาน และส่งมอบ ตัวอย่างการรัน Preview เก่าเก็บเป็นเอกสารเท่านั้น

### จับโมชั่นจากวิดีโอผ่าน RGB MoCap
- เมื่อบอร์ดต้องการโมชั่นที่ไม่มีในคลัง ให้ใช้ MCP \`rgb_mocap(action="status")\` ใน server เดิม หรือปุ่ม **วิดีโอ → โมชั่น** ในแท็บเครื่องมือ; ใช้วิดีโอที่มีอยู่ก่อน ไม่เจนซ้ำ
- ใช้ขั้น native ExMR: prepare → people → เลือก person จริง → exmr_preprocess → exmr_features → exmr → correct เมื่อจำเป็น → rig. ใช้ path จริงจากผลคำสั่ง ห้ามเริ่มงานซ้ำหรือสั่ง force โดยไม่ตรวจเหตุ
- ตรวจผล BVH/กระดูก/มือ/เท้าและ retarget ให้ตรงตัวละคร CC ก่อนนำเข้า iClone; การจบ worker ไม่ใช่ผลตรวจการแสดงหรือสิทธิ์เรนเดอร์
- โมเดลที่โปรแกรมใช้จริงอยู่ C:/RGBMoCap/models; ไฟล์ดาวน์โหลดต้นฉบับแยกไว้ models/downloads ไม่ต้องดาวน์โหลดซ้ำ

### Python Live (native panel)
Use the existing quick tools for recurring work. For an authorized custom RLPy operation, the local Python Live tab runs a multiline block without a per-action script file. Confirm scene binding, idle native state and exact authorized scope. Enter code through the existing desktop tools; Run is explicit, not automatic on paste. Check its actual output/error and affected scene data. No new network endpoint or permission changes; not a sandbox. Do not use console to bypass save, render or QA gates.

### Native Command Bridge (2.3.2)
Use scene_command with actual expected_scene and read ops scene, actor_rig, camera_keys, cuts, actors, cameras, props, camera_lens. For a scoped authorized camera/pose repair use typed edits camera_create, camera_set_keys or pose_set_keys, exact IDs and bounds. Validate dry_run=True first, apply dry_run=False only within authorized shot; inspect actual key receipts and neighboring interpolation with repair_check. See command-bridge.md for fields. Partial/unresolved means writes may already have occurred; inspect before retry. No arbitrary Python RPC, scene load, save, render or approval. Actual camera creation/keys tested; pose plan verified and write mock-tested only. Existing tools for other operations.

## AccuPOSE bridge preparation — 2.3.3 (2026-12-08)
Use the existing scene_command with ops scene, actor_rig, accupose_catalog, accupose_ui. The catalog reads installed names only: 420 in 16 packs, 41 Core. Do not infer premium entitlement from files or hidden edition label. Actual CORE label observed. Standalone edit accupose_prepare requires exact actor/object_id, scope [first,last], frame, pack, preset, expected_frame, expected_selection (all selected object ID strings); dry_run defaults true. Core only for preparation execution. No path input, no mixing with other edits, reject stale selection/frame, wrong scene, unknown preset and ambiguous menu. Execution path selects actor/frame and opens verified native AccuPOSE menu/Pose Presets tab, but does not apply or choose the QML preset; preparation itself may change selection/time and panel state. Native dry-run verified only; first execute in a safe saved test scene with explicit scope. Do not use unrelated active/unsaved production scene. For actual pose use exact verified native GUI preset/Apply Pose, never RFileIO.LoadFile(.rlDikPreset) (known crash), never clear existing animations as shortcut. Check native keys, alignment, contacts, neighboring interpolation and scoped repair_check. No private QML solver invocation or license bypass. Partial/unresolved requires inspection before retry. Automatic Apply Pose not implemented.

## Terminal, fine pose and Forma (source 2.3.5)
Use the existing server.py --cli skill_info {"section":"index"} and read relevant named local sections. Check source versus loaded native version, and actual busy state. Prefer pose_adjust_keys for scoped hand/head/individual fingers after base pose; explicit local axes, dry-run token and edge samples. No direct AccuPOSE solver. Python Live removed from source; do not use old console. For procedural hard-surface props, prefer installed Forma 0.4.6 over Blender geometry when suitable. See plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references/{terminal-tools,pose-controls,forma}.md. Blender remains for complex UV, rigging and conversion. Respect current production and review gates.
