# ไฟล์เสริมของ Studio Hub

- `Unreal Preset`: โทนสีกล้องสำหรับ Unreal 5.9 เปิดจากปุ่ม Unreal Preset เปลี่ยนเฉพาะสีของกล้องที่เลือก
- `CC5 Hand Poses`: พรีเซ็ตท่ามือ ใช้ผ่าน Tools → ท่ามือ CC5 ต้องมี Angelo
- `AI Video Enhance`: เพิ่มรายละเอียดใบหน้าในวิดีโอ ต้องเตรียมเองก่อน:
  1. โหลดโมเดล [1x-SkinContrast-SuperUltraCompact](https://openmodeldb.info/models/1x-SkinContrast-SuperUltraCompact) วางในโฟลเดอร์นั้นชื่อ `skin.pth` (ไม่แจกใน repo; โปรแกรมตรวจว่าเป็นไฟล์รุ่นเดียวกัน)
  2. ใช้ Python ที่มี torch, spandrel, av, opencv-python, numpy แล้วตั้ง `STUDIO_HUB_COMFY_PYTHON` ให้ชี้ python.exe ตัวนั้น
  3. ลง FFmpeg ให้เรียกจาก PATH ได้

ถ้ามีโฟลเดอร์ `Studio Hub` อยู่ข้างโฟลเดอร์โปรแกรม Unreal Preset และ AI Video Enhance จะใช้ของในโฟลเดอร์นั้นก่อน

ตัวแปรที่ตั้งเพิ่มได้: `ANGELO_EXE`, `STUDIO_HUB_COMFY_ROOT` (ComfyUI สำหรับ TRELLIS.2), `STUDIO_HUB_COMFY_PYTHON`
