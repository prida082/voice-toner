# Packaging

## ไฟล์ที่เกี่ยวข้อง

| ไฟล์ | หน้าที่ |
|---|---|
| `../voice-toner.spec` | คำสั่ง build ของ PyInstaller (exe แบบ onedir) |
| `product.wxs` | นิยามตัวติดตั้ง MSI (WiX 3.x) — รับเวอร์ชันจาก `-dVersion` (ต้นทางคือ `../version.py`) |
| `build_msi.py` | สคริปต์รวม: heat → candle → light → ได้ `.msi` + portable `.zip` |
| `../version.py` | แหล่งเวอร์ชันเดียวของโปรแกรม (`__version__`) |
| `../build_exe.bat` | build `dist/voice-toner` + คัดลอกโมเดล/แคช + smoke test อัตโนมัติ |
| `../run_tests.bat` | รันชุดทดสอบ pytest |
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
build_exe.bat   REM dist\voice-toner\voice-toner.exe (คัดลอกโมเดล/แคช + smoke test)
build_msi.bat   REM releases\<version>\voice-toner-<version>.msi + voice-toner-<version>-portable.zip
```

- MSI จะ**ฝังโมเดลเสียงพื้นฐานทั้งหมด** (คัดลอกจาก `models/`) พร้อมแคชแคตตาล็อก (`cache/voices.json`) ผู้ใช้ติดตั้งแล้วใช้ได้ทันทีแบบออฟไลน์
- MSI ติดตั้งแบบ perMachine ลง Program Files — ตอนรัน ข้อมูลผู้ใช้/ค่าตั้ง/โมเดลใหม่/output/log จะไปอยู่ที่ `%LOCALAPPDATA%\voice-toner` โดยอัตโนมัติ (ไม่พยายามเขียนใน Program Files)
- การถอนการติดตั้งจะลบเฉพาะไฟล์โปรแกรม ไม่ลบข้อมูลผู้ใช้ใน `%LOCALAPPDATA%\voice-toner` — ถ้าต้องการล้างทั้งหมดให้ลบโฟลเดอร์นั้นเอง
- ZIP แบบพกพาจะมีไฟล์ `portable.flag` อยู่ข้าง `.exe` ทำให้โปรแกรมเก็บข้อมูลทั้งหมดไว้ในโฟลเดอร์ที่แตกออกมา — ย้ายโฟลเดอร์ได้ทันที
- `build_msi.py` จะลบ `portable.flag` / `settings.json` / `smoke_result.json` ออกจาก `dist/voice-toner` ก่อนสร้าง MSI และใส่ `portable.flag` เฉพาะตอนสร้าง ZIP
- **เวอร์ชันมาจาก `../version.py` ที่เดียว** (`__version__`) — `build_msi.py` ส่งค่าให้ WiX ผ่าน `-dVersion=...` และ `product.wxs` ใช้ `$(var.Version)` จึงไม่ต้องแก้หลายจุดเมื่อออกเวอร์ชันใหม่ (เปลี่ยน `version.py` จุดเดียว)
- UpgradeCode ใน product.wxs ต้องคงที่ทุกเวอร์ชัน (ให้ Windows จับคู่ upgrade ถูกตัว)

## ตรวจสอบหลัง build

```bat
dist\voice-toner\voice-toner.exe --smoke
:: → เขียน smoke_result.json (ok: true = ผ่าน) และ exit code 0
::   ถ้าเขียนข้าง .exe ไม่ได้ จะเขียนผลลงโฟลเดอร์ข้อมูลผู้ใช้แทน
```

ชุดทดสอบโค้ด (ไม่ต้อง build):

```bat
run_tests.bat
:: หรือ .venv\Scripts\python -m pytest -q
```
