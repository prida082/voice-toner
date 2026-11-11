#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_msi — สร้าง voice-toner-<version>.msi และ portable zip ด้วย WiX 3

ต้องรัน `pyinstaller voice-toner.spec` ให้ได้ dist/voice-toner ก่อน
WiX binaries ดึงมาจาก NuGet ไว้ที่ build-tools/wix/tools (ไม่ต้องติดตั้งระบบ)

ผลลัพธ์เก็บไว้ที่ releases/<version>/ (ทั้ง .msi และ -portable.zip)

ใช้งาน (จากโฟลเดอร์โปรเจกต์):  python packaging/build_msi.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from version import __version__  # noqa: E402  (ต้องใส่ path ก่อน import)

APP_DIR = PROJECT / "dist" / "voice-toner"
BUILD_DIR = PROJECT / "dist" / "msi-build"
WIX_TOOLS = PROJECT / "build-tools" / "wix" / "tools"
VERSION = __version__
RELEASES_DIR = PROJECT / "releases" / VERSION
MSI_OUT = RELEASES_DIR / f"voice-toner-{VERSION}.msi"
ZIP_OUT = RELEASES_DIR / f"voice-toner-{VERSION}-portable.zip"
PORTABLE_MARKER = "portable.flag"


def fail(message: str) -> "None":
    print(f"[ERROR] {message}", file=sys.stderr)
    raise SystemExit(1)


def _configure_stdio() -> None:
    """กัน UnicodeEncodeError บนคอนโซลที่ใช้ codepage เก่า (เช่น cp1252)"""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd))
    proc = subprocess.run(cmd, cwd=str(BUILD_DIR))
    if proc.returncode != 0:
        fail(f"คำสั่งล้มเหลว (exit {proc.returncode}): {cmd[0]}")


def prepare_app_dir() -> None:
    """เตรียม dist/voice-toner: ต้องมีจาก PyInstaller + คัดลอกโมเดล/แคชเข้าไป"""
    if not (APP_DIR / "voice-toner.exe").exists():
        fail("ไม่พบ dist/voice-toner/voice-toner.exe — รัน build_exe.bat (pyinstaller) ก่อน")
    # ลบของทดสอบ/ของที่ห้ามแถมลงตัวติดตั้ง
    for junk in ("smoke_result.json", "settings.json", PORTABLE_MARKER):
        (APP_DIR / junk).unlink(missing_ok=True)
    shutil.rmtree(APP_DIR / "logs", ignore_errors=True)
    # โมเดลเสียงพื้นฐาน: คัดลอกจาก models/ ของโปรเจกต์ (ถ้ามี) ให้ติดตั้งครบตั้งแต่แรก
    src_models = PROJECT / "models"
    dst_models = APP_DIR / "models"
    if src_models.exists() and not dst_models.exists():
        print("คัดลอกโมเดลเสียง → dist/voice-toner/models ...")
        shutil.copytree(src_models, dst_models)
    # แคชแคตตาล็อก: ช่วยให้เปิดครั้งแรกแบบออฟไลน์ได้ (จะอัปเดตเองเมื่อออนไลน์)
    src_cache = PROJECT / "cache" / "voices.json"
    if src_cache.exists():
        dst_cache = APP_DIR / "cache" / "voices.json"
        dst_cache.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_cache, dst_cache)
        print("คัดลอกแคชแคตตาล็อก → dist/voice-toner/cache/voices.json")
    # โฟลเดอร์ว่างที่โปรแกรมสร้างเองตอนรัน (และไม่ต้องพึ่งสิทธิ์เขียน Program Files)
    (APP_DIR / "output").mkdir(exist_ok=True)


def make_msi() -> None:
    if not WIX_TOOLS.exists():
        fail(f"ไม่พบ WiX ที่ {WIX_TOOLS} — ดูวิธีดาวน์โหลดใน packaging/README.md")
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True)

    app_dir_arg = str(APP_DIR)
    heat = str(WIX_TOOLS / "heat.exe")
    candle = str(WIX_TOOLS / "candle.exe")
    light = str(WIX_TOOLS / "light.exe")

    # เก็บรายการไฟล์ทั้งหมดของ dist/voice-toner เป็น ComponentGroup ชื่อ AppFiles
    run([heat, "dir", app_dir_arg, "-gg", "-sfrag", "-srd", "-cg", "AppFiles",
         "-dr", "INSTALLFOLDER", "-var", "var.AppDir", "-out", "app-files.wxs"])
    run([candle, "-arch", "x64", f"-dAppDir={app_dir_arg}", f"-dVersion={VERSION}",
         str(PROJECT / "packaging" / "product.wxs"), "app-files.wxs"])
    # ICE38/43/57/64 เป็นข้อเตือนเรื่อง per-user shortcut ใน per-machine install
    # (Start Menu shortcut แบบ All Users ซึ่งเป็นแนวทางมาตรฐานของ WiX) — จึงข้ามไป
    run([light, "-ext", "WixUIExtension", "-spdb",
         "-sice:ICE38", "-sice:ICE43", "-sice:ICE57", "-sice:ICE64",
         "product.wixobj", "app-files.wixobj", "-out", str(MSI_OUT)])
    print(f"✓ MSI: {MSI_OUT} ({MSI_OUT.stat().st_size / 1e6:.0f} MB)")


def make_portable_zip() -> None:
    """บีบอัด dist/voice-toner ทั้งโฟลเดอร์เป็นแบบพกพา (แตกแล้วใช้ได้ทันที)

    ใส่ไฟล์ portable.flag ไว้ข้าง .exe เพื่อให้โปรแกรมเก็บข้อมูล/โมเดลใหม่
    ไว้ในโฟลเดอร์เดียวกัน (ไม่แตะ %LOCALAPPDATA%) แล้วลบ marker ออกหลังสร้าง zip
    """
    marker = APP_DIR / PORTABLE_MARKER
    marker.write_text("portable build\n", encoding="utf-8")
    try:
        if ZIP_OUT.exists():
            ZIP_OUT.unlink()
        print("สร้าง portable zip ...")
        with zipfile.ZipFile(ZIP_OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for path in sorted(APP_DIR.rglob("*")):
                if path.is_file():
                    zf.write(path, path.relative_to(APP_DIR.parent))
        print(f"✓ ZIP: {ZIP_OUT} ({ZIP_OUT.stat().st_size / 1e6:.0f} MB)")
    finally:
        marker.unlink(missing_ok=True)


def main() -> int:
    _configure_stdio()
    RELEASES_DIR.mkdir(parents=True, exist_ok=True)
    prepare_app_dir()
    make_msi()
    make_portable_zip()
    print("\nเสร็จสิ้น:")
    print(f"  โฟลเดอร์:  {RELEASES_DIR}")
    print(f"  ตัวติดตั้ง: {MSI_OUT.name}")
    print(f"  แบบพกพา:   {ZIP_OUT.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
