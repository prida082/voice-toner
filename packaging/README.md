# Packaging

## ไฟล์ที่เกี่ยวข้อง

| ไฟล์ | หน้าที่ |
|---|---|
| `../voice-toner.spec` | คำสั่ง build ของ PyInstaller (exe แบบ onedir) |
| `product.wxs` | นิยามตัวติดตั้ง MSI (WiX 3.x) — ชื่อ, shortcut, เงื่อนไข upgrade |
| `build_msi.py` | สคริปต์รวม: heat → candle → light → ได้ `.msi` + portable `.zip` |
| `../build_exe.bat` | build `dist/voice-toner` + smoke test อัตโนมัติ |
| `../build_msi.bat` | สร้าง MSI + ZIP (ต้อง build exe ก่อน) |

## ความต้องการของเครื่องที่จะ build

- Python + venv ที่ติดตั้ง `requirements.txt` แล้ว (รัน `run_app.bat` ครั้งแรก)
- PyInstaller: `.venv\Scripts\python -m pip install pyinstaller`
- WiX 3.x binaries — อยู่ที่ `build-tools/wix/tools` (candle.exe/light.exe/heat.exe)

### วิธีเตรียม WiX

แหล่งที่ใช้ได้แม้ GitHub Releases ล่ม (504): NuGet CDN

```bash
curl -o wix.nupkg https://www.nuget.org/api/v2/package/Wix/3.11.2
mkdir -p build-tools/wix && cd build-tools/wix && unzip -oq ../wix.nupkg
# จะได้ tools/candle.exe tools/light.exe tools/heat.exe
```

หรือจาก GitHub ตรงๆ (ถ้าเข้าได้): `wix311-binaries.zip` จาก release wix3112rtm ของ wixtoolset/wix3

## ลำดับ build

```bat
build_exe.bat   REM dist\voice-toner\voice-toner.exe (มี smoke test ในตัว)
build_msi.bat   REM voice-toner-1.0.0.msi + voice-toner-1.0.0-portable.zip
```

- MSI จะ**ฝังโมเดลเสียงพื้นฐานทั้งหมด** (คัดลอกจาก `models/`) ผู้ใช้ติดตั้งแล้วใช้ได้ทันทีแบบออฟไลน์
- เวอร์ชันแก้ได้ 2 จุด: `product.wxs` (Version + อย่าลืมเพิ่มเลข) และ `build_msi.py` (VERSION)
- UpgradeCode ใน product.wxs ต้องคงที่ทุกเวอร์ชัน (ให้ Windows จับคู่ upgrade ถูกตัว)

## ตรวจสอบหลัง build

```bat
dist\voice-toner\voice-toner.exe --smoke
:: → เขียน smoke_result.json (ok: true = ผ่าน) และ exit code 0
```
