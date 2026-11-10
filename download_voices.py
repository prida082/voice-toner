#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""download_voices — ดาวน์โหลดโมเดลเสียง Piper มาไว้ใน models/ (ต้องมีอินเทอร์เน็ตเฉพาะตอนนี้)

ตัวอย่างการใช้งาน:

  # ดูเสียงที่มีทั้งหมด
  python download_voices.py --list

  # ดูเสียงของภาษาที่ต้องการ
  python download_voices.py --list --lang th_TH en_US

  # ดาวน์โหลดเสียงที่ต้องการ (ระบุชื่อเต็ม)
  python download_voices.py th_TH-tsync2-medium en_US-ryan-high

  # ดาวน์โหลดทุกเสียงของภาษา
  python download_voices.py --lang zh_CN

  # ตรวจสอบขนาด/MD5 ของโมเดลที่ติดตั้งแล้ว
  python download_voices.py --verify
"""

from __future__ import annotations

import argparse
import sys

import paths
import voice_catalog

MODELS_DIR = paths.MODELS_DIR


def format_size(mb: float) -> str:
    return f"{mb:.0f} MB" if mb >= 10 else f"{mb:.1f} MB"


def _configure_stdio() -> None:
    """ทำให้ print ภาษาไทย/สัญลักษณ์ ✓ ✗ ไม่พังบนคอนโซลที่ใช้ codepage เก่า"""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


def cmd_list(args: argparse.Namespace) -> int:
    catalog = voice_catalog.fetch_catalog()
    langs = {l["code"]: l for l in voice_catalog.list_languages(catalog)}

    wanted = set(args.lang) if args.lang else None
    codes = sorted(c for c in langs if wanted is None or c in wanted)
    if wanted and set(wanted) - set(codes):
        missing = ", ".join(sorted(wanted - set(codes)))
        print(f"ไม่พบภาษา: {missing} (ดูภาษาทั้งหมดด้วย --list โดยไม่ใส่ --lang)", file=sys.stderr)

    for code in codes:
        lang = langs[code]
        print(f"\n== {lang['name_english']} / {lang['name_native']} ({code}) — {lang['count']} เสียง ==")
        for key in voice_catalog.voices_by_language(catalog, code):
            entry = catalog[key]
            size = format_size(voice_catalog.onnx_size_mb(entry))
            speakers = entry.get("num_speakers", 1)
            speaker_note = f", {speakers} ผู้พูด" if speakers > 1 else ""
            gender = voice_catalog.gender_for(key, paths.MODEL_DIRS)
            gender_note = voice_catalog.GENDER_LABELS[gender] if gender else "ไม่ระบุเพศ"
            installed = " [มีแล้ว]" if voice_catalog.is_downloaded(key, paths.MODEL_DIRS) else ""
            print(f"  {key:<36} {size:>9}  ({gender_note}{speaker_note}){installed}")
    return 0


def cmd_download(keys: list[str]) -> int:
    catalog = voice_catalog.fetch_catalog()
    failures: list[str] = []
    for key in keys:
        if key not in catalog:
            print(f"✗ ไม่พบ '{key}' ในแคตตาล็อก (ตรวจชื่อด้วย --list)", file=sys.stderr)
            failures.append(key)
            continue
        if voice_catalog.is_downloaded(key, paths.MODEL_DIRS):
            print(f"• {key}: มีอยู่แล้ว ข้าม")
            continue
        size = voice_catalog.onnx_size_mb(catalog[key])
        print(f"↓ {key} (~{format_size(size)})...")
        try:
            voice_catalog.download_voice(key, MODELS_DIR, catalog=catalog,
                                         progress_cb=make_progress())
            print(f"✓ {key} เสร็จสิ้น")
        except Exception as exc:  # noqa: BLE001 — แสดงผลและไปตัวถัดไป
            print(f"✗ {key} ล้มเหลว: {exc}", file=sys.stderr)
            failures.append(key)
    if failures:
        print(f"\nล้มเหลว {len(failures)} รายการ: {', '.join(failures)}", file=sys.stderr)
        return 1
    return 0


def cmd_verify(keys: list[str] | None = None) -> int:
    """ตรวจขนาด/md5 ของโมเดลที่ติดตั้งแล้วเทียบกับแคตตาล็อก"""
    catalog = voice_catalog.fetch_catalog()
    if keys:
        targets = list(keys)
    else:
        targets = [k for k in catalog if voice_catalog.is_downloaded(k, paths.MODEL_DIRS)]
    if not targets:
        print("ไม่พบโมเดลที่ติดตั้งให้ตรวจสอบ", file=sys.stderr)
        return 1

    failures = 0
    for key in targets:
        if key not in catalog:
            print(f"✗ {key}: ไม่พบในแคตตาล็อก", file=sys.stderr)
            failures += 1
            continue
        if not voice_catalog.is_downloaded(key, paths.MODEL_DIRS):
            print(f"✗ {key}: ยังไม่ได้ติดตั้ง", file=sys.stderr)
            failures += 1
            continue
        ok, detail = voice_catalog.verify_voice(key, catalog, paths.MODEL_DIRS)
        print(("✓ " if ok else "✗ ") + key + ("" if ok else f": {detail}"))
        if not ok:
            failures += 1

    print(f"\nตรวจสอบ {len(targets)} รายการ — ผ่าน {len(targets) - failures}, ไม่ผ่าน {failures}")
    return 0 if failures == 0 else 1


def make_progress():
    """สร้าง callback แสดงเปอร์เซ็นต์แบบบรรทัดเดียว (จำ % ล่าสุดใน closure)"""
    last = [-1]

    def cb(_stage: str, done: int, total: int) -> None:
        if total <= 0:
            return
        pct = int(done * 100 / total)
        if pct >= last[0] + 5 or pct == 100:
            bar = "#" * (pct // 5)
            print(f"\r  [{bar:<20}] {pct:3d}%   ", end="", flush=True)
            last[0] = pct
            if pct == 100:
                print()

    return cb


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description="ดาวน์โหลดโมเดลเสียง Piper สำหรับ voice-toner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("keys", nargs="*", help="ชื่อเสียงเต็ม เช่น th_TH-tsync2-medium")
    parser.add_argument("--list", action="store_true", help="แสดงรายชื่อเสียงที่มีให้ดาวน์โหลด")
    parser.add_argument("--lang", nargs="*", help="จำกัดเฉพาะภาษา (ใช้กับ --list หรือดาวน์โหลดทั้งภาษา)")
    parser.add_argument("--starter", action="store_true",
                        help="ติดตั้งแพ็กเสียงพื้นฐาน (ไทย-หญิง + อังกฤษ ชาย-หญิง)")
    parser.add_argument("--verify", action="store_true",
                        help="ตรวจขนาด/md5 ของโมเดลที่ติดตั้ง (ไม่ระบุชื่อ = ตรวจทั้งหมด)")
    args = parser.parse_args(argv)

    if args.verify:
        return cmd_verify(args.keys or None)

    if args.starter:
        missing = voice_catalog.starter_missing(MODELS_DIR)
        if not missing:
            print("✓ แพ็กเสียงพื้นฐานติดตั้งครบแล้ว:", ", ".join(voice_catalog.STARTER_PACK))
            return 0
        print(f"แพ็กเสียงพื้นฐาน — ต้องดาวน์โหลด {len(missing)} เสียง: {', '.join(missing)}")
        return cmd_download(missing)

    if args.list and not args.keys:
        return cmd_list(args)

    if not args.keys and not args.lang:
        parser.print_help()
        return 2

    if args.lang and not args.keys:
        catalog = voice_catalog.fetch_catalog()
        keys: list[str] = []
        for code in args.lang:
            keys.extend(voice_catalog.voices_by_language(catalog, code))
        print(f"จะดาวน์โหลด {len(keys)} เสียง: {', '.join(keys)}")
        if input("ดำเนินการต่อ? [y/N] ").strip().lower() not in ("y", "yes"):
            return 0
        return cmd_download(keys)

    return cmd_download(list(args.keys))


if __name__ == "__main__":
    raise SystemExit(main())
