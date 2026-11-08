# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec สำหรับ voice-toner

build: .venv/Scripts/pyinstaller voice-toner.spec --noconfirm
ผลลัพธ์: dist/voice-toner/voice-toner.exe (โหมด onedir เพื่อให้เปิดเร็ว)
"""

import sys
from pathlib import Path

PROJECT = Path(SPECPATH).resolve()
SITE_PACKAGES = PROJECT / ".venv" / "Lib" / "site-packages"
ESPEAK_DATA = SITE_PACKAGES / "piper" / "espeak-ng-data"

datas = [
    # ข้อมูล espeak-ng ของ piper — piper อ้างจาก __file__ ของตัวเองจึงต้องอยู่ที่ piper/espeak-ng-data
    (str(ESPEAK_DATA), "piper/espeak-ng-data"),
]

hiddenimports = [
    # phonemizer รายภาษาของ piper (ถูก import แบบ lazy ในบางจุด)
    "piper.phonemize_thai",
    "piper.phonemize_japanese",
    "piper.phonemize_chinese",
    "piper.phonemize_espeak",
    "piper.phonemize_hebrew",
    # deps ของ tltk (ส่วนภาษาไทย)
    "tltk",
    "tltk.nlp",
    "tltk.corpus",
    # ภาษาญี่ปุ่น
    "pyopenjtalk",
]

a = Analysis(
    [str(PROJECT / "app.py")],
    pathex=[str(PROJECT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    excludes=[
        "matplotlib",      # tltk import แบบทางเลือก — ไม่ใช้
        "torch",
        "IPython",
        "jupyter",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="voice-toner",
    debug=False,
    strip=False,
    upx=False,
    console=False,   # GUI ไม่ต้องมีคอนโซล (ทดสอบใช้ --smoke อ่านผลจาก smoke_result.json)
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="voice-toner",
)
