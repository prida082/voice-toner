#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""logging_config — ตั้งค่า log ของโปรแกรม

log ถูกเขียนแบบหมุนไฟล์ (สูงสุด 1 MB × 4 ไฟล์) ไปที่:
  * โหมดติดตั้ง (MSI)  → %LOCALAPPDATA%\\voice-toner\\logs\\voice-toner.log
  * โหมดพกพา/ซอร์ส     → <โฟลเดอร์โปรแกรม>/logs/voice-toner.log

ถ้าเปิด log file ไม่ได้ (เช่นสิทธิ์ไม่พอ) โปรแกรมยังทำงานต่อได้ปกติ
"""

from __future__ import annotations

import logging
import platform
import sys
from logging.handlers import RotatingFileHandler

import paths

_CONFIGURED = False


def setup_logging(level: int = logging.INFO) -> None:
    """ติดตั้ง handler ให้ root logger (เรียกซ้ำได้ ไม่เพิ่ม handler ซ้ำ)"""
    global _CONFIGURED
    if _CONFIGURED:
        return
    _CONFIGURED = True

    root = logging.getLogger()
    root.setLevel(level)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    try:
        paths.ensure_dirs()
        file_handler = RotatingFileHandler(
            paths.LOG_PATH,
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError as exc:
        # ห้ามให้ logging ทำให้โปรแกรมเปิดไม่ได้
        if sys.stderr is not None:
            print(f"[voice-toner] cannot open log file: {exc}", file=sys.stderr)

    if sys.stderr is not None:
        if hasattr(sys.stderr, "reconfigure"):
            try:
                sys.stderr.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)


def log_startup(version: str) -> None:
    """บันทึกข้อมูลสภาพแวดล้อมตอนเปิดโปรแกรม (ช่วย debug ปัญหาจากผู้ใช้)"""
    log = logging.getLogger("voice-toner")
    log.info("voice-toner %s starting", version)
    log.info(
        "mode=%s portable=%s base=%s data=%s models=%s",
        paths.APP_MODE,
        paths.IS_PORTABLE,
        paths.BASE_DIR,
        paths.APP_DATA_DIR,
        ", ".join(str(d) for d in paths.MODEL_DIRS),
    )
    log.info("python=%s platform=%s", platform.python_version(), platform.platform())
