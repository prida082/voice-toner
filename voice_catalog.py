#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""voice_catalog — ค้นหาและดาวน์โหลดโมเดลเสียง Piper จาก Hugging Face

แคตตาล็อกเสียงทั้งหมดมาจากไฟล์ voices.json ของ repo rhasspy/piper-voices
(178 เสียง / 57 ภาษา) โมดูลนี้ใช้เฉพาะไลบรารีมาตรฐานของ Python
สามารถใช้งานได้ทั้งจาก CLI (download_voices.py) และจาก GUI (app.py)
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterable, Optional

import paths

log = logging.getLogger(__name__)

CACHE_DIR = paths.CACHE_DIR

# ---------------------------------------------------------------- ค่าคงที่

CATALOG_URL = "https://huggingface.co/rhasspy/piper-voices/raw/main/voices.json"
BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"

# แคชแคตตาล็อกเสียงไว้ที่ cache/voices.json เพื่อใช้ตอนออฟไลน์
CACHE_FILE = CACHE_DIR / "voices.json"
CACHE_MAX_AGE_SEC = 7 * 24 * 60 * 60  # 7 วัน

DOWNLOAD_CHUNK = 64 * 1024

QUALITIES = ("x_low", "low", "medium", "high")

# ------------------------------------------------- ตารางเพศของเสียงที่รู้จัก
# Piper ไม่เก็บข้อมูลเพศไว้ใน metadata เลยต้องระบุเอง
# แก้ไข/เพิ่มเองได้ที่ models/voices.json (รูปแบบ {"genders": {...}})
KNOWN_GENDERS = {
    # Thai
    "th_TH-tsync2-medium": "female",
    # English (US)
    "en_US-amy-low": "female",
    "en_US-amy-medium": "female",
    "en_US-bryce-medium": "male",
    "en_US-danny-low": "male",
    "en_US-hfc_female-medium": "female",
    "en_US-hfc_male-medium": "male",
    "en_US-joe-medium": "male",
    "en_US-john-medium": "male",
    "en_US-kathleen-low": "female",
    "en_US-kristin-medium": "female",
    "en_US-kusal-medium": "male",
    "en_US-lessac-high": "female",
    "en_US-lessac-low": "female",
    "en_US-lessac-medium": "female",
    "en_US-libritts-high": "female",  # multi-speaker
    "en_US-ljspeech-high": "female",
    "en_US-ryan-high": "male",
    "en_US-ryan-low": "male",
    "en_US-ryan-medium": "male",
    "en_US-arctic-medium": "female",  # multi-speaker (bdl=male)
    # English (GB)
    "en_GB-alan-low": "male",
    "en_GB-alan-medium": "male",
    "en_GB-alba-medium": "female",
    "en_GB-alba-high": "female",
    "en_GB-arthur-medium": "male",
    "en_GB-jenny_diodes-medium": "female",
    "en_GB-northern_english_male-medium": "male",
    "en_GB-southern_english_female-low": "female",
    "en_GB-southern_english_female-medium": "female",
    "en_GB-southern_english_male-medium": "male",
    # Japanese / Chinese
    "ja_JP-hi_fi_captain-medium": "male",
    "zh_CN-huayan-x_low": "female",
    "zh_CN-huayan-medium": "female",
    "zh_CN-chaowen-medium": "male",
    "zh_CN-xiao_ya-medium": "female",
    # Spanish / French / German / Russian (เสียงยอดนิยมบางส่วน)
    "es_ES-carlfm-x_low": "male",
    "es_ES-davefx-medium": "male",
    "es_ES-mls_10246-low": "female",
    "es_ES-mls_9972-low": "male",
    "fr_FR-siwis-low": "female",
    "fr_FR-siwis-medium": "female",
    "fr_FR-tom-medium": "male",
    "fr_FR-upmc-medium": "female",
    "fr_FR-gilles-low": "male",
    "de_DE-eva_k-x_low": "female",
    "de_DE-karlsson-low": "male",
    "de_DE-ramona-low": "female",
    "de_DE-thorsten-low": "male",
    "de_DE-thorsten-high": "male",
    "de_DE-thorsten-medium": "male",
    "ru_RU-denis-medium": "male",
    "ru_RU-dmitri-medium": "male",
    "ru_RU-irina-medium": "female",
    "ru_RU-ruslan-medium": "male",
    # Vietnamese / Indonesian
    "vi_VN-vaan-medium": "male",
    "vi_VN-vais1000-medium": "female",
    "id_ID-senja-medium": "female",
}


# ---------------------------------------------------------------- แคตตาล็อก


class CatalogError(RuntimeError):
    """โหลดแคตตาล็อกเสียงไม่สำเร็จ (เช่น ออฟไลน์และไม่มีแคช)"""


class DownloadCancelled(CatalogError):
    """ผู้ใช้ยกเลิกการดาวน์โหลด"""


def _model_dirs(models_dirs: Iterable[Path] | Path | str | None = None) -> tuple[Path, ...]:
    """แปลงพารามิเตอร์โฟลเดอร์ (เดี่ยว/หลายอัน/None) เป็น tuple ของ Path"""
    if models_dirs is None:
        return tuple(paths.MODEL_DIRS)
    if isinstance(models_dirs, (str, os.PathLike)):
        return (Path(models_dirs),)
    return tuple(Path(d) for d in models_dirs)


def find_model_file(
    key: str,
    suffix: str,
    models_dirs: Iterable[Path] | Path | str | None = None,
) -> Optional[Path]:
    """หาไฟล์โมเดล (เช่น .onnx / .onnx.json) จากทุกโฟลเดอร์ที่ค้นได้"""
    for directory in _model_dirs(models_dirs):
        candidate = Path(directory) / f"{key}{suffix}"
        if candidate.is_file():
            return candidate
    return None


def _read_cache() -> Optional[dict]:
    if not CACHE_FILE.exists():
        return None
    try:
        age_ok = (time.time() - CACHE_FILE.stat().st_mtime) < CACHE_MAX_AGE_SEC
        if not age_ok:
            log.info("แคชแคตตาล็อกหมดอายุ (เกิน %d วัน)", CACHE_MAX_AGE_SEC // 86400)
            return None
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("อ่านแคชแคตตาล็อกไม่ได้: %s", exc)
        return None


def _write_cache(catalog: dict) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(catalog, f, ensure_ascii=False)
        tmp.replace(CACHE_FILE)
        log.info("บันทึกแคชแคตตาล็อก: %s", CACHE_FILE)
    except OSError as exc:
        log.warning("เขียนแคชแคตตาล็อกไม่ได้: %s", exc)  # ไม่กระทบการใช้งานหลัก


def fetch_catalog(force_refresh: bool = False) -> dict:
    """ดึงแคตตาล็อกเสียงทั้งหมด (ใช้แคชถ้ามีและไม่เก่าเกินไป)

    ลำดับความพยายาม: แคชที่ยังไม่หมดอายุ → อินเทอร์เน็ต → แคชเก่า (stale)
    """
    if not force_refresh:
        cached = _read_cache()
        if cached:
            log.info("ใช้แคตตาล็อกจากแคช (%d เสียง)", len(cached))
            return cached

    try:
        with urllib.request.urlopen(CATALOG_URL, timeout=30) as resp:
            catalog = json.loads(resp.read().decode("utf-8"))
        log.info("ดึงแคตตาล็อกจากอินเทอร์เน็ตสำเร็จ (%d เสียง)", len(catalog))
        _write_cache(catalog)
        return catalog
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        # ออนไลน์ไม่ได้ → ยอมใช้แคชเก่าถ้ามี
        if CACHE_FILE.exists():
            try:
                with open(CACHE_FILE, encoding="utf-8") as f:
                    cached = json.load(f)
                log.warning("ออฟไลน์ — ใช้แคชแคตตาล็อกเก่า (%d เสียง)", len(cached))
                return cached
            except (OSError, json.JSONDecodeError):
                pass
        log.warning("ดึงแคตตาล็อกเสียงไม่ได้: %s", exc)
        raise CatalogError(f"ไม่สามารถดึงแคตตาล็อกเสียงได้: {exc}") from exc


def voice_entry(catalog: dict, key: str) -> dict:
    return catalog[key]


def list_languages(catalog: dict) -> list[dict]:
    """รวมภาษาทั้งหมดในแคตตาล็อก เรียงตามชื่อภาษาอังกฤษ"""
    langs: dict[str, dict] = {}
    for key, entry in catalog.items():
        lang = entry["language"]
        code = lang["code"]
        info = langs.setdefault(
            code,
            {
                "code": code,
                "name_english": lang.get("name_english", code),
                "name_native": lang.get("name_native", code),
                "count": 0,
            },
        )
        info["count"] += 1
    return sorted(langs.values(), key=lambda x: x["name_english"])


def voices_by_language(catalog: dict, lang_code: str) -> list[str]:
    keys = [k for k, v in catalog.items() if v["language"]["code"] == lang_code]
    return sorted(keys)


# ---------------------------------------------------------------- ดาวน์โหลด


def voice_file_paths(entry: dict) -> list[str]:
    """ไฟล์ที่ต้องดาวน์โหลด (เอาเฉพาะ .onnx และ .onnx.json)"""
    return [p for p in entry.get("files", {}) if p.endswith(".onnx") or p.endswith(".onnx.json")]


def onnx_size_mb(entry: dict) -> float:
    for path, meta in entry.get("files", {}).items():
        if path.endswith(".onnx"):
            return meta.get("size_bytes", 0) / 1e6
    return 0.0


def is_downloaded(key: str, models_dirs: Iterable[Path] | Path | str | None = None) -> bool:
    """มีไฟล์ .onnx + .onnx.json ครบหรือยัง (ค้นทุกโฟลเดอร์โมเดล)"""
    return bool(
        find_model_file(key, ".onnx", models_dirs)
        and find_model_file(key, ".onnx.json", models_dirs)
    )


def is_user_downloaded(key: str) -> bool:
    """โมเดลนี้อยู่ในโฟลเดอร์ที่ผู้ใช้เขียนได้ (ดาวน์โหลด/เพิ่มเอง) หรือไม่"""
    return is_downloaded(key, paths.MODELS_DIR)


def is_bundled(key: str) -> bool:
    """โมเดลนี้มากับตัวโปรแกรม (models/ ข้าง .exe) และไม่ได้ถูกเขียนทับโดยผู้ใช้"""
    return is_downloaded(key, paths.BUNDLED_MODELS_DIR) and not is_user_downloaded(key)


def _raise_if_cancelled(cancel_event: Optional[object]) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise DownloadCancelled("ดาวน์โหลดถูกยกเลิกโดยผู้ใช้")


def download_voice(
    key: str,
    models_dir: Path | None = None,
    catalog: Optional[dict] = None,
    progress_cb: Optional[Callable[[str, int, int], None]] = None,
    cancel_event: Optional[object] = None,
) -> Path:
    """ดาวน์โหลดโมเดลเสียง 1 ตัว (.onnx + .onnx.json) ไปยังโฟลเดอร์ที่เขียนได้

    progress_cb(stage, done_bytes, total_bytes) ถูกเรียกระหว่างดาวน์โหลด
    ตรวจ md5 หลังดาวน์โหลดทุกไฟล์ แล้วค่อยย้ายมาที่ models/ (atomic-ish)
    cancel_event (threading.Event) ใช้ยกเลิกกลางคันได้
    """
    if catalog is None:
        catalog = fetch_catalog()
    if key not in catalog:
        raise CatalogError(f"ไม่พบเสียง '{key}' ในแคตตาล็อก")

    entry = catalog[key]
    models_dir = Path(models_dir) if models_dir is not None else paths.MODELS_DIR
    _raise_if_cancelled(cancel_event)
    models_dir.mkdir(parents=True, exist_ok=True)

    for rel_path in voice_file_paths(entry):
        _raise_if_cancelled(cancel_event)
        meta = entry["files"][rel_path]
        url = BASE_URL + rel_path
        dest = models_dir / Path(rel_path).name
        stage = f"{key}: {Path(rel_path).name}"
        total = meta.get("size_bytes", 0)

        if progress_cb:
            progress_cb(stage, 0, total)

        fd, tmp_name = tempfile.mkstemp(suffix=".part", dir=models_dir)
        os.close(fd)
        tmp = Path(tmp_name)
        md5 = hashlib.md5()
        try:
            with urllib.request.urlopen(url, timeout=120) as resp, open(tmp, "wb") as out:
                done = 0
                while True:
                    _raise_if_cancelled(cancel_event)
                    chunk = resp.read(DOWNLOAD_CHUNK)
                    if not chunk:
                        break
                    out.write(chunk)
                    md5.update(chunk)
                    done += len(chunk)
                    if progress_cb:
                        progress_cb(stage, done, total)
            expected = meta.get("md5_digest")
            if expected and md5.hexdigest() != expected:
                raise CatalogError(f"ไฟล์เสียหาย (md5 ไม่ตรง): {rel_path}")
            tmp.replace(dest)
            log.info("ดาวน์โหลด %s → %s", key, dest)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    return models_dir / f"{key}.onnx"


def delete_voice(key: str, models_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """ลบไฟล์โมเดลเฉพาะในโฟลเดอร์ที่ผู้ใช้เขียนได้ (ไม่แตะโมเดลที่มากับโปรแกรม)

    คืน (รายชื่อไฟล์ที่ลบสำเร็จ, รายการที่ล้มเหลว)
    """
    directory = Path(models_dir) if models_dir is not None else paths.MODELS_DIR
    removed: list[str] = []
    failed: list[str] = []
    for suffix in (".onnx", ".onnx.json"):
        path = directory / f"{key}{suffix}"
        try:
            if path.exists():
                path.unlink()
                removed.append(path.name)
        except OSError as exc:
            failed.append(f"{path.name}: {exc}")
    return removed, failed


def _file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(DOWNLOAD_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_voice(
    key: str,
    catalog: Optional[dict] = None,
    models_dirs: Iterable[Path] | Path | str | None = None,
) -> tuple[bool, str]:
    """ตรวจไฟล์โมเดลกับขนาด/md5 ในแคตตาล็อก

    คืน (ผ่านหรือไม่, รายละเอียด) — ถ้าไม่มีแคตตาล็อกจะตรวจแค่ว่าไฟล์ครบ
    """
    problems: list[str] = []
    for suffix in (".onnx", ".onnx.json"):
        if find_model_file(key, suffix, models_dirs) is None:
            problems.append(f"missing {key}{suffix}")
    if problems:
        return False, "; ".join(problems)
    if catalog is None or key not in catalog:
        return True, "OK"

    for rel_path, meta in catalog[key].get("files", {}).items():
        if rel_path.endswith(".onnx"):
            suffix = ".onnx"
        elif rel_path.endswith(".onnx.json"):
            suffix = ".onnx.json"
        else:
            continue
        path = find_model_file(key, suffix, models_dirs)
        if path is None:  # ถูกตรวจเจอว่า missing ไปแล้วด้านบน
            continue
        expected_size = meta.get("size_bytes")
        actual_size = path.stat().st_size
        if expected_size and actual_size != expected_size:
            problems.append(f"size {path.name}: {actual_size} != {expected_size}")
            continue  # ขนาดผิดก็ไม่ต้องเสียเวลา hash
        expected_md5 = meta.get("md5_digest")
        if expected_md5 and _file_md5(path) != expected_md5:
            problems.append(f"md5 {path.name}")

    if problems:
        log.warning("ตรวจสอบ %s ไม่ผ่าน: %s", key, "; ".join(problems))
        return False, "; ".join(problems)
    log.info("ตรวจสอบ %s ผ่าน", key)
    return True, "OK"


# ---------------------------------------------------------------- เพศของเสียง


_user_genders_cache: dict = {}  # path → (mtime, genders) กันอ่านไฟล์ซ้ำในลูปแสดงผล


def _read_genders_file(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        mtime = path.stat().st_mtime
        cached = _user_genders_cache.get(str(path))
        if cached and cached[0] == mtime:
            return cached[1]
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        genders = data.get("genders", {})
        result = genders if isinstance(genders, dict) else {}
        _user_genders_cache[str(path)] = (mtime, result)
        return result
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("อ่านไฟล์เพศเสียง %s ไม่ได้: %s", path, exc)
        return {}


def load_user_genders(
    models_dirs: Iterable[Path] | Path | str | None = None,
) -> dict:
    """อ่าน voices.json จากทุกโฟลเดอร์ (โฟลเดอร์แรกมีสิทธิ์ทับ)"""
    merged: dict = {}
    for directory in _model_dirs(models_dirs):
        for key, value in _read_genders_file(Path(directory) / "voices.json").items():
            merged.setdefault(key, value)
    return merged


def gender_for(
    voice_key: str,
    models_dirs: Iterable[Path] | Path | str | None = None,
) -> Optional[str]:
    """เพศของเสียง: ไฟล์ผู้ใช้มีสิทธิ์ทับตารางในตัว"""
    user = load_user_genders(models_dirs)
    value = user.get(voice_key, KNOWN_GENDERS.get(voice_key))
    return value if value in ("male", "female") else None


# ------------------------------------------------- แพ็กเสียงพื้นฐาน
# เสียงเริ่มต้น 2 ชาย + 2 หญิง (รวม ~270 MB)
# หมายเหตุ: Piper ยังไม่มีเสียงไทยชาย จึงใช้เสียงชายอังกฤษ/ญี่ปุ่นคู่กัน
# (โทนชายไทยจำลองได้ด้วยการปรับ Pitch ลง) ผู้ใช้ดาวน์โหลดเพิ่ม/เพิ่มไฟล์เองได้ทุกเมื่อ
STARTER_PACK = [
    "th_TH-tsync2-medium",         # ไทย — หญิง (~63 MB)
    "en_US-lessac-medium",         # อังกฤษ US — หญิง (~63 MB)
    "en_US-ryan-medium",           # อังกฤษ US — ชาย (~63 MB)
    "ja_JP-hi_fi_captain-medium",  # ญี่ปุ่น — ชาย, 2 ผู้พูด (~77 MB)
]


def starter_missing(
    models_dirs: Iterable[Path] | Path | str | None = None,
) -> list[str]:
    """รายชื่อเสียงในแพ็กพื้นฐานที่ยังไม่ได้ติดตั้ง"""
    return [key for key in STARTER_PACK if not is_downloaded(key, models_dirs)]


GENDER_LABELS = {"male": "ชาย", "female": "หญิง", None: "ไม่ระบุ"}
