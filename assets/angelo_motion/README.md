# โครงกระดูกสำหรับโมชั่น (ต้องเตรียมเองครั้งเดียว)

ไฟล์โครงของ Reallusion และ Mixamo มีลิขสิทธิ์ จึงไม่แจกใน repo นี้ ทำบนเครื่องของคุณจากโปรแกรมที่คุณมีสิทธิ์ใช้

1. **โครง CC5** สำหรับ `scripts/angelo_motion.py`: นำตัวละคร CC5 ของคุณเข้า Blender/Angelo บันทึกเป็น .blend แล้วรันครั้งเดียว
   `python -B -X utf8 scripts/angelo_motion.py --base-from "ตัวละครของคุณ.blend"`
   หรือระบุตัวละครตรง ๆ ทุกครั้งด้วย `--rig "ไฟล์.blend" --actor "ชื่อ armature"`
2. **โครง Mixamo** สำหรับ `scripts/angelo_to_iclone.py`: ล็อกอิน mixamo.com โหลดตัวละครเป็น FBX ท่า T-pose (With Skin)
   แล้ววางไว้ในโฟลเดอร์นี้ชื่อ `Mixamo_Rig.fbx`

ต้องลง Angelo และตัวสร้างโมชั่น Kimodo ภายใน Angelo ก่อน (`%APPDATA%\Angelo\motion\runtime`)
