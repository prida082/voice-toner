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
import os
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from paths import CACHE_DIR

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


def _read_cache() -> Optional[dict]:
    if not CACHE_FILE.exists():
        return None
    try:
        age_ok = (time.time() - CACHE_FILE.stat().st_mtime) < CACHE_MAX_AGE_SEC
        if not age_ok:
            return None
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _write_cache(catalog: dict) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(catalog, f, ensure_ascii=False)
        tmp.replace(CACHE_FILE)
    except OSError:
        pass  # แคชสำเร็จหรือไม่สำเร็จก็ไม่กระทบการใช้งานหลัก


def fetch_catalog(force_refresh: bool = False) -> dict:
    """ดึงแคตตาล็อกเสียงทั้งหมด (ใช้แคชถ้ามีและไม่เก่าเกินไป)

    ลำดับความพยายาม: แคชที่ยังไม่หมดอายุ → อินเทอร์เน็ต → แคชเก่า (stale)
    """
    if not force_refresh:
        cached = _read_cache()
        if cached:
            return cached

    try:
        with urllib.request.urlopen(CATALOG_URL, timeout=30) as resp:
            catalog = json.loads(resp.read().decode("utf-8"))
        _write_cache(catalog)
        return catalog
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        # ออนไลน์ไม่ได้ → ยอมใช้แคชเก่าถ้ามี
        if CACHE_FILE.exists():
            try:
                with open(CACHE_FILE, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, json.JSONDecodeError):
                pass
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


def is_downloaded(key: str, models_dir: Path) -> bool:
    return (models_dir / f"{key}.onnx").exists() and (models_dir / f"{key}.onnx.json").exists()


def download_voice(
    key: str,
    models_dir: Path,
    catalog: Optional[dict] = None,
    progress_cb: Optional[Callable[[str, int, int], None]] = None,
) -> Path:
    """ดาวน์โหลดโมเดลเสียง 1 ตัว (.onnx + .onnx.json) ไปยัง models/

    progress_cb(stage, done_bytes, total_bytes) ถูกเรียกระหว่างดาวน์โหลด
    ตรวจ md5 หลังดาวน์โหลดทุกไฟล์ แล้วค่อยย้ายมาที่ models/ (atomic-ish)
    """
    if catalog is None:
        catalog = fetch_catalog()
    if key not in catalog:
        raise CatalogError(f"ไม่พบเสียง '{key}' ในแคตตาล็อก")

    entry = catalog[key]
    models_dir = Path(models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)

    for rel_path in voice_file_paths(entry):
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
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    return models_dir / f"{key}.onnx"


# ---------------------------------------------------------------- เพศของเสียง


_user_genders_cache: dict = {}  # path → (mtime, genders) กันอ่านไฟล์ซ้ำในลูปแสดงผล


def load_user_genders(models_dir: Path) -> dict:
    """อ่าน models/voices.json ที่ผู้ใช้แก้เอง รูปแบบ: {"genders": {"<key>": "male|female"}}"""
    path = Path(models_dir) / "voices.json"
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
    except (OSError, json.JSONDecodeError):
        return {}


def gender_for(voice_key: str, models_dir: Path) -> Optional[str]:
    """เพศของเสียง: ไฟล์ผู้ใช้มีสิทธิ์ทับตารางในตัว"""
    user = load_user_genders(models_dir)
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


def starter_missing(models_dir: Path) -> list[str]:
    """รายชื่อเสียงในแพ็กพื้นฐานที่ยังไม่ได้ติดตั้ง"""
    return [key for key in STARTER_PACK if not is_downloaded(key, models_dir)]


GENDER_LABELS = {"male": "ชาย", "female": "หญิง", None: "ไม่ระบุ"}
