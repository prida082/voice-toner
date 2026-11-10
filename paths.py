#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""paths — ตำแหน่งโฟลเดอร์ทั้งหมดของโปรแกรม

แยกโฟลเดอร์ "ข้อมูลผู้ใช้" ออกจากโฟลเดอร์ติดตั้ง เพื่อให้เขียนไฟล์ได้แม้
โปรแกรมถูกติดตั้งไว้ใน Program Files (ซึ่งผู้ใช้ทั่วไปเขียนไม่ได้)

โหมดการทำงาน:
  source      รันจากซอร์สโค้ด → ใช้โฟลเดอร์โปรเจกต์
  portable    มีไฟล์ portable.flag ข้าง .exe (หรือตั้ง env VOICE_TONER_PORTABLE=1)
              → ใช้โฟลเดอร์เดียวกับ .exe (ย้ายทั้งโฟลเดอร์ไปไหนก็ได้)
  installed   .exe ที่ติดตั้งผ่าน MSI → ข้อมูลผู้ใช้ไปที่ %LOCALAPPDATA%\\voice-toner

โมเดลที่มากับโปรแกรม (models/ ข้าง .exe) ยังถูกสแกนแบบอ่านอย่างเดียวเสมอ
ส่วนโมเดลที่ผู้ใช้ดาวน์โหลดเพิ่มจะถูกเก็บในโฟลเดอร์ข้อมูลผู้ใช้
"""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

APP_NAME = "voice-toner"
PORTABLE_MARKER = "portable.flag"
PORTABLE_ENV = "VOICE_TONER_PORTABLE"


@dataclass(frozen=True)
class Layout:
    """ตำแหน่งโฟลเดอร์ทั้งหมดที่โปรแกรมใช้"""

    base_dir: Path
    data_dir: Path
    models_dir: Path
    bundled_models_dir: Path
    model_dirs: tuple[Path, ...]
    output_dir: Path
    cache_dir: Path
    settings_path: Path
    log_dir: Path
    log_path: Path
    portable: bool
    mode: str  # source | portable | installed


def _user_data_root() -> Path:
    """โฟลเดอร์ข้อมูลผู้ใช้มาตรฐานของแต่ละระบบปฏิบัติการ"""
    if sys.platform == "win32":
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            return Path(local_appdata)
        return Path.home() / "AppData" / "Local"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    xdg = os.environ.get("XDG_DATA_HOME")
    return Path(xdg) if xdg else Path.home() / ".local" / "share"


def _env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def resolve_layout(base_dir: Path | str, frozen: bool, portable: bool | None = None) -> Layout:
    """คำนวณ Layout จากตำแหน่งโปรแกรม/สถานะ frozen (แยกออกมาเพื่อให้ test ได้)"""
    base = Path(base_dir).resolve()
    if portable is None:
        portable = (base / PORTABLE_MARKER).is_file() or _env_truthy(PORTABLE_ENV)

    if not frozen:
        mode = "source"
        data_dir = base
        portable = False
    elif portable:
        mode = "portable"
        data_dir = base
    else:
        mode = "installed"
        data_dir = _user_data_root() / APP_NAME

    models_dir = data_dir / "models"
    bundled_models_dir = base / "models"
    model_dirs: list[Path] = []
    for directory in (models_dir, bundled_models_dir):
        if directory not in model_dirs:
            model_dirs.append(directory)

    log_dir = data_dir / "logs"
    return Layout(
        base_dir=base,
        data_dir=data_dir,
        models_dir=models_dir,
        bundled_models_dir=bundled_models_dir,
        model_dirs=tuple(model_dirs),
        output_dir=data_dir / "output",
        cache_dir=data_dir / "cache",
        settings_path=data_dir / "settings.json",
        log_dir=log_dir,
        log_path=log_dir / "voice-toner.log",
        portable=portable,
        mode=mode,
    )


_FROZEN = bool(getattr(sys, "frozen", False))
_BASE_DIR = Path(sys.executable).resolve().parent if _FROZEN else Path(__file__).resolve().parent
_LAYOUT = resolve_layout(_BASE_DIR, frozen=_FROZEN)

BASE_DIR = _LAYOUT.base_dir
APP_MODE = _LAYOUT.mode
IS_PORTABLE = _LAYOUT.portable
APP_DATA_DIR = _LAYOUT.data_dir
MODELS_DIR = _LAYOUT.models_dir
BUNDLED_MODELS_DIR = _LAYOUT.bundled_models_dir
MODEL_DIRS = _LAYOUT.model_dirs
OUTPUT_DIR = _LAYOUT.output_dir
CACHE_DIR = _LAYOUT.cache_dir
SETTINGS_PATH = _LAYOUT.settings_path
LOG_DIR = _LAYOUT.log_dir
LOG_PATH = _LAYOUT.log_path


def _copy_if_missing(src: Path, dest: Path) -> bool:
    if not src.is_file() or dest.exists():
        return False
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        return True
    except OSError:
        return False


def migrate_legacy_data() -> None:
    """ย้ายค่าตั้ง/แคชจากข้าง .exe (รุ่นก่อน 1.0.1) ไปโฟลเดอร์ข้อมูลผู้ใช้"""
    if APP_MODE != "installed" or APP_DATA_DIR == BASE_DIR:
        return
    _copy_if_missing(BASE_DIR / "settings.json", SETTINGS_PATH)
    _copy_if_missing(BASE_DIR / "cache" / "voices.json", CACHE_DIR / "voices.json")


def ensure_dirs() -> None:
    """สร้างโฟลเดอร์ที่ต้องเขียน (ถ้ายังไม่มี) แล้ว migrate ข้อมูลรุ่นเก่า"""
    for directory in (APP_DATA_DIR, MODELS_DIR, OUTPUT_DIR, CACHE_DIR, LOG_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    migrate_legacy_data()
