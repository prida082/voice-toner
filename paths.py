#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""paths — ตำแหน่งโฟลเดอร์ทั้งหมดของโปรแกรม (รองรับทั้งรันจากซอร์สและไฟล์ .exe)

เมื่อถูกแพ็กด้วย PyInstaller (sys.frozen) __file__ จะชี้ไปโฟลเดอร์ชั่วคราวที่
ระบบแตกไฟล์ให้ตอนรัน จึงต้องอ้างตำแหน่งจากไฟล์ .exe จริงแทน
เพื่อให้ models/ output/ settings.json อยู่ข้างๆ ตัวโปรแกรมแบบถาวร
"""

import sys
from pathlib import Path

if getattr(sys, "frozen", False):  # รันจาก .exe (PyInstaller และอื่นๆ)
    BASE_DIR = Path(sys.executable).resolve().parent
else:  # รันจากซอร์สโค้ด
    BASE_DIR = Path(__file__).resolve().parent

MODELS_DIR = BASE_DIR / "models"
OUTPUT_DIR = BASE_DIR / "output"
CACHE_DIR = BASE_DIR / "cache"
SETTINGS_PATH = BASE_DIR / "settings.json"


def ensure_dirs() -> None:
    """สร้างโฟลเดอร์ที่จำเป็น (ถ้ายังไม่มี)"""
    for directory in (MODELS_DIR, OUTPUT_DIR, CACHE_DIR):
        directory.mkdir(parents=True, exist_ok=True)
