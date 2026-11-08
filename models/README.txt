โฟลเดอร์นี้เก็บโมเดลเสียงของ Piper (.onnx และ .onnx.json ต้องมีคู่กัน)

ดาวน์โหลดได้หลายวิธี:
1. แพ็กเสียงพื้นฐาน 2 ชาย + 2 หญิง: python download_voices.py --starter
2. จากในโปรแกรม: เมนู "โมเดลเสียง → จัดการโมเดลเสียง (ดาวน์โหลด)…"
   (ตารางมี checkbox ติ๊กเลือกเสียงที่ต้องการได้)
3. เลือกเอง: python download_voices.py --list   แล้ว   python download_voices.py <ชื่อเสียง>
4. เพิ่มไฟล์เอง: วาง .onnx + .onnx.json ทั้งคู่ไว้ที่นี่ หรือใช้เมนู
   "โมเดลเสียง → เพิ่มโมเดลจากไฟล์…" ในโปรแกรม

แพ็กพื้นฐาน (ติดตั้งไว้แล้วในชุดนี้ — 2 ชาย + 2 หญิง):
  th_TH-tsync2-medium         ไทย หญิง ~63 MB
  en_US-lessac-medium         อังกฤษ US หญิง ~63 MB
  en_US-ryan-medium           อังกฤษ US ชาย ~63 MB
  ja_JP-hi_fi_captain-medium  ญี่ปุ่น ชาย (2 ผู้พูด) ~77 MB

แฟ้ม voices.json (ถ้าต้องการ): ระบุเพศของเสียงเอง เช่น
  { "genders": { "th_TH-tsync2-medium": "female" } }
