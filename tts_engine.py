#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tts_engine — การสังเคราะห์เสียงพูดแบบออฟไลน์ด้วย Piper (ONNX)

หน้าที่ของโมดูลนี้:
  * สแกนหาโมเดลเสียงในโฟลเดอร์ models/ อัตโนมัติ (scan_models)
  * สังเคราะห์เสียงจากข้อความ พร้อมปรับ speed / pitch / volume (PiperTTS.synthesize)
  * บันทึกเป็นไฟล์ .wav หรือ .mp3 (write_wav, encode_mp3)
  * เล่นเสียงผ่านลำโพง (play_audio)

โมเดลเสียงใช้รูปแบบของโครงการ Piper (https://github.com/rhasspy/piper)
ไฟล์ที่ต้องมีคือ <ชื่อเสียง>.onnx และ <ชื่อเสียง>.onnx.json คู่กันใน models/
"""

from __future__ import annotations

import json
import logging
import os
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional

import numpy as np

from paths import MODEL_DIRS, MODELS_DIR, OUTPUT_DIR, SETTINGS_PATH

import voice_catalog

log = logging.getLogger(__name__)

# ---------------------------------------------------------------- ค่าคงที่

QUALITIES = ("x_low", "low", "medium", "high")

# ------------------------------------------------ เสียงจำลอง (variants)
# ภาษาที่ไม่มีเสียงเพศตรงข้ามในแคตตาล็อก (เช่น ไทยมีแต่เสียงหญิง)
# โปรแกรมจะเพิ่มตัวเลือก "จำลอง" ในหน้าหลัก โดยตั้ง pitch เริ่มต้นให้อัตโนมัติ
# (ผู้ใช้ปรับ pitch เพิ่มได้ตามปกติหลังเลือก) — label เป็น key แปลได้ใน i18n.py
VOICE_VARIANTS = {
    "th_TH-tsync2-medium": [
        {"label": "male_sim", "gender": "male", "pitch": 0.70},
    ],
}

# ช่วงค่าที่อนุญาตของตัวปรับเสียง
SPEED_RANGE = (0.5, 2.0)
PITCH_RANGE = (0.5, 2.0)
VOLUME_RANGE = (0.1, 3.0)
MP3_BITRATE_KBPS = 128

# ค่าเริ่มต้นของตัวปรับเสียง (1.0 = ปกติ, pitch ของเสียงจำลองดู VOICE_VARIANTS)
DEFAULT_SPEED = 1.0
DEFAULT_PITCH = 1.0
DEFAULT_VOLUME = 1.0


def load_settings() -> dict:
    """อ่านค่าตั้งที่ผู้ใช้ปรับไว้ครั้งล่าสุด (ไม่มีไฟล์/ไฟล์เสีย → ใช้ค่าเริ่มต้น)"""
    data = {"speed": DEFAULT_SPEED, "pitch": DEFAULT_PITCH, "volume": DEFAULT_VOLUME, "lang": "th"}
    bounds = {"speed": SPEED_RANGE, "pitch": PITCH_RANGE, "volume": VOLUME_RANGE}
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            saved = json.load(f)
        for key, default in list(data.items()):
            value = saved.get(key)
            if key == "lang":
                if value in ("th", "en"):
                    data[key] = value
            elif isinstance(value, (int, float)):
                data[key] = _clamp(float(value), bounds[key])
    except FileNotFoundError:
        pass  # เปิดครั้งแรกยังไม่มีไฟล์ — ใช้ค่าเริ่มต้นตามปกติ
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        log.warning("Cannot load settings from %s: %s", SETTINGS_PATH, exc)
    return data


def save_settings(speed: float, pitch: float, volume: float, lang: str = "th") -> None:
    """บันทึกค่าตั้งลง settings.json แบบ atomic (เขียน temp แล้ว replace)"""
    tmp = SETTINGS_PATH.with_name(SETTINGS_PATH.name + ".tmp")
    try:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({
                "speed": round(float(speed), 3),
                "pitch": round(float(pitch), 3),
                "volume": round(float(volume), 3),
                "lang": lang if lang in ("th", "en") else "th",
            }, f, indent=1)
        os.replace(tmp, SETTINGS_PATH)
    except (OSError, ValueError) as exc:
        log.warning("Cannot save settings to %s: %s", SETTINGS_PATH, exc)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


class TtsError(RuntimeError):
    """ข้อผิดพลาดจากการสังเคราะห์/โหลดโมเดล"""


# คำแนะนำเมื่อขาด dependency ของ phonemizer รายภาษา (piper 1.8+)
LANGUAGE_MODULE_HINTS = {
    "tltk": 'ภาษาไทยต้องติดตั้งส่วนเสริมก่อน: pip install "piper-tts[th]"',
    "pyopenjtalk": 'ภาษาญี่ปุ่นต้องติดตั้งส่วนเสริมก่อน: pip install "piper-tts[ja]"',
    "g2pW": 'ภาษาจีนต้องติดตั้งส่วนเสริมก่อน (แพ็กเกจหนัก): pip install "piper-tts[zh]"',
}


def _friendly_error(exc: Exception) -> str:
    """แปลงข้อผิดพลาดให้อ่านเข้าใจง่าย เช่น ขาดส่วนภาษาของ piper"""
    err: Optional[BaseException] = exc
    while err is not None:
        if isinstance(err, ModuleNotFoundError):
            root = (err.name or "").split(".")[0]
            if root in LANGUAGE_MODULE_HINTS:
                return LANGUAGE_MODULE_HINTS[root]
        err = err.__cause__
    return f"สังเคราะห์เสียงไม่สำเร็จ: {exc}"


# ---------------------------------------------------------------- ข้อมูลเสียง


@dataclass
class VoiceInfo:
    """ข้อมูลโมเดลเสียง 1 ตัว จากไฟล์ .onnx.json"""

    key: str  # ชื่อไฟล์ไม่รวมนามสกุล เช่น th_TH-tsync2-medium
    path: Path
    config_path: Path
    language: str  # รหัสภาษา เช่น th_TH
    name: str  # ชื่อเสียง เช่น tsync2
    quality: Optional[str]  # x_low / low / medium / high
    num_speakers: int
    speaker_names: list[str]  # ว่างถ้าเป็นโมเดลผู้พูดเดียว
    sample_rate: int
    gender: Optional[str]  # male / female / None

    @property
    def gender_label(self) -> str:
        return voice_catalog.GENDER_LABELS.get(self.gender, "ไม่ระบุ")

    @property
    def display_name(self) -> str:
        """ชื่อสำหรับแสดงใน GUI เช่น 'tsync2 (หญิง, medium)'"""
        parts = [self.gender_label] if self.gender_label != "ไม่ระบุ" else []
        if self.quality:
            parts.append(self.quality)
        return f"{self.name} ({', '.join(parts)})" if parts else self.name


def _parse_key(key: str) -> tuple[str, Optional[str]]:
    """แยก (ชื่อเสียง, quality) จากชื่อไฟล์ เช่น th_TH-tsync2-medium → (tsync2, medium)"""
    parts = key.split("-")
    if len(parts) >= 2 and parts[-1] in QUALITIES:
        return "-".join(parts[:-1]), parts[-1]
    return key, None


def _resolve_model_dirs(models_dirs: Iterable[Path] | Path | str) -> tuple[Path, ...]:
    if isinstance(models_dirs, (str, os.PathLike)):
        return (Path(models_dirs),)
    return tuple(Path(d) for d in models_dirs)


def scan_models(models_dirs: Iterable[Path] | Path | str = MODEL_DIRS) -> list[VoiceInfo]:
    """สแกนโฟลเดอร์โมเดล (หลายโฟลเดอร์ได้) หาไฟล์ .onnx พร้อม config คู่กัน

    ถ้าชื่อเสียงซ้ำกันระหว่างโฟลเดอร์ โฟลเดอร์ที่มาก่อนจะชนะ — จึงวาง
    โฟลเดอร์ข้อมูลผู้ใช้ไว้ก่อนโฟลเดอร์ models/ ที่มากับโปรแกรม
    """
    voices: list[VoiceInfo] = []
    seen: set[str] = set()
    for models_dir in _resolve_model_dirs(models_dirs):
        for onnx_path in sorted(Path(models_dir).glob("*.onnx")):
            if onnx_path.stem in seen:
                continue
            config_path = onnx_path.with_suffix(".onnx.json")
            if not config_path.exists():
                log.warning("ข้ามโมเดล %s: ไม่พบไฟล์ config %s", onnx_path.name, config_path.name)
                continue  # ต้องมี config คู่กันเสมอ
            try:
                with open(config_path, encoding="utf-8") as f:
                    cfg = json.load(f)
            except (OSError, json.JSONDecodeError) as exc:
                log.warning("ข้ามโมเดล %s: อ่าน config ไม่ได้ (%s)", onnx_path.name, exc)
                continue

            lang = (cfg.get("language") or {}).get("code") or "unknown"
            # ชื่อเสียง = ชื่อไฟล์ตัดภาษานำหน้าและคุณภาพท้ายออก
            # เช่น th_TH-tsync2-medium → tsync2, ja_JP-hi_fi_captain-medium → hi_fi_captain
            base_name = onnx_path.stem
            if base_name.startswith(lang + "-"):
                base_name = base_name[len(lang) + 1 :]
            name, quality = _parse_key(base_name)
            num_speakers = int(cfg.get("num_speakers") or 1)
            speaker_map = cfg.get("speaker_id_map") or {}
            if speaker_map and num_speakers > 1:
                speaker_names = [speaker_map[str(i)] for i in range(num_speakers) if str(i) in speaker_map]
                if len(speaker_names) != num_speakers:
                    speaker_names = list(speaker_map.values())
            else:
                num_speakers = max(1, num_speakers)
                speaker_names = []

            seen.add(onnx_path.stem)
            voices.append(
                VoiceInfo(
                    key=onnx_path.stem,
                    path=onnx_path,
                    config_path=config_path,
                    language=lang,
                    name=name,
                    quality=quality if quality in QUALITIES else None,
                    num_speakers=num_speakers,
                    speaker_names=speaker_names,
                    sample_rate=int((cfg.get("audio") or {}).get("sample_rate") or 22050),
                    gender=voice_catalog.gender_for(onnx_path.stem),
                )
            )
    return sorted(voices, key=lambda v: (v.language, v.key))


# ---------------------------------------------------------------- การปรับเสียง


def _time_stretch(samples: np.ndarray, factor: float, frame: int = 1024, hop: int = 256,
                  search: int = 160) -> np.ndarray:
    """ยืด/หดเวลาเสียง k เท่า (คง pitch เดิม) ด้วย WSOLA อย่างง่าย

    factor > 1 = เสียงยาวขึ้น (ช้าลง) factor < 1 = สั้นลง (เร็วขึ้น)
    ใช้ numpy เท่านั้น เพื่อไม่ต้องพึ่ง ffmpeg/librosa
    """
    x = samples.astype(np.float64)
    # pad ท้ายด้วยศูนย์ เพื่อให้เฟรมสุดท้ายยาวเต็มเฟรมเสมอ
    x = np.pad(x, (0, frame + search))
    n_out = int(len(samples) * factor) + frame
    out = np.zeros(n_out)
    norm = np.zeros(n_out)
    win = np.hanning(frame)

    src_pos = 0.0
    dst = 0
    tail: Optional[np.ndarray] = None  # เสียงที่ควรต่อจากเฟรมก่อนหน้า
    max_center = len(x) - frame
    while dst + frame < n_out:
        center = min(int(round(src_pos)), max_center)
        offset = center
        if tail is not None and len(tail) > 8:
            lo, hi = max(0, center - search), min(max_center, center + search)
            if hi > lo:
                n = min(len(tail), frame)
                best_c, best_off = -np.inf, lo
                for off in range(lo, hi + 1, 8):
                    cand = x[off : off + n]
                    c = float(np.dot(cand, tail[:n])) / (float(np.dot(cand, cand)) + 1e-9)
                    if c > best_c:
                        best_c, best_off = c, off
                offset = best_off

        seg = x[offset : offset + frame]
        out[dst : dst + frame] += seg * win
        norm[dst : dst + frame] += win

        tail = x[offset + hop : offset + frame]
        if len(tail) < 8:
            tail = None
        dst += hop
        src_pos += hop / factor  # ยืด k เท่า → source เลื่อนช้าลง k เท่า

    result = out / np.maximum(norm, 1e-6)
    return result[: int(len(samples) * factor)]


def pitch_shift(samples: np.ndarray, factor: float) -> np.ndarray:
    """เปลี่ยน pitch เสียง k เท่าโดยคงความยาวเดิม (factor > 1 = เสียงสูงขึ้น)

    วิธี: resample ให้ pitch สูงขึ้น (สั้นลง) แล้วยืดกลับด้วย WSOLA
    เป็นการประมวลผลหลังการสังเคราะห์ ผลลัพธ์โดยประมาณ
    """
    if factor == 1.0 or len(samples) == 0:
        return samples
    x = samples.astype(np.float64)
    n = max(1, int(len(x) / factor))
    resampled = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    stretched = _time_stretch(resampled, factor)
    return np.clip(stretched, -32768, 32767).astype(np.int16)


def _clamp(value: float, bounds: tuple[float, float]) -> float:
    return max(bounds[0], min(bounds[1], value))


# ---------------------------------------------------------------- เอนจินหลัก


class PiperTTS:
    """เอนจิน TTS: โหลดโมเดล, สังเคราะห์เสียง, บันทึกไฟล์"""

    def __init__(self, models_dirs: Iterable[Path] | Path | str = MODEL_DIRS):
        self.models_dirs = _resolve_model_dirs(models_dirs)
        self.models_dir = self.models_dirs[0] if self.models_dirs else MODELS_DIR
        self._voices: dict[str, VoiceInfo] = {}
        self._loaded: dict[str, object] = {}  # voice_key → PiperVoice (โหลดครั้งเดียว)
        self.rescan()

    # ------------------------------------------------ รายชื่อเสียง

    def rescan(self) -> None:
        """สแกนโฟลเดอร์โมเดลใหม่ (เรียกหลังดาวน์โหลดเสียงเพิ่ม)"""
        self._voices = {v.key: v for v in scan_models(self.models_dirs)}
        log.info(
            "พบโมเดลเสียง %d รายการ จาก %s",
            len(self._voices),
            ", ".join(str(d) for d in self.models_dirs),
        )

    def voices(self) -> list[VoiceInfo]:
        return sorted(self._voices.values(), key=lambda v: (v.language, v.key))

    def languages(self) -> list[str]:
        return sorted({v.language for v in self._voices.values()})

    def get(self, voice_key: str) -> VoiceInfo:
        info = self._voices.get(voice_key)
        if info is None:
            raise TtsError(
                f"ไม่พบเสียง '{voice_key}' — ดาวน์โหลดโมเดลก่อนด้วย "
                f"`python download_voices.py {voice_key}` หรือผ่านเมนูจัดการโมเดลในโปรแกรม"
            )
        return info

    # ------------------------------------------------ การโหลดโมเดล

    def _load(self, voice_key: str):
        if voice_key in self._loaded:
            return self._loaded[voice_key]
        from piper import PiperVoice  # นำเข้าตอนใช้จริง เพื่อให้ GUI เปิดได้แม้ยังไม่ติดตั้ง piper

        info = self.get(voice_key)
        log.info("กำลังโหลดโมเดล %s (%s)", voice_key, info.path)
        try:
            voice = PiperVoice.load(info.path, config_path=info.config_path)
        except Exception as exc:  # onnxruntime โยน error หลายชนิด
            log.exception("โหลดโมเดล %s ไม่สำเร็จ", voice_key)
            raise TtsError(f"โหลดโมเดล {voice_key} ไม่สำเร็จ: {exc}") from exc
        self._loaded[voice_key] = voice
        return voice

    # ------------------------------------------------ การสังเคราะห์

    def synthesize(
        self,
        text: str,
        voice_key: str,
        speaker_id: Optional[int] = None,
        speed: float = 1.0,
        pitch: float = 1.0,
        volume: float = 1.0,
        status_cb: Optional[Callable[[str], None]] = None,
    ) -> tuple[np.ndarray, int]:
        """แปลงข้อความเป็นเสียง คืน (samples int16, sample_rate)

        speed  : 1.0 = ปกติ (มากกว่า = เร็วขึ้น)
        pitch  : 1.0 = ปกติ (มากกว่า = เสียงสูงขึ้น, ประมวลผลหลังแบบประมาณ)
        volume : 1.0 = ปกติ
        status_cb(phase) ถูกเรียกเมื่อเปลี่ยนขั้นตอน:
                 "load" → "synthesize" → "postprocess" (ถ้ามีการปรับ pitch)
        """
        text = (text or "").strip()
        if not text:
            raise TtsError("ยังไม่ได้ป้อนข้อความ")

        if status_cb:
            status_cb("load")
        voice = self._load(voice_key)
        self.get(voice_key)  # validate
        log.info(
            "สังเคราะห์เสียง %d ตัวอักษร ด้วย %s (speed=%.2f pitch=%.2f volume=%.2f)",
            len(text), voice_key, speed, pitch, volume,
        )

        from piper import SynthesisConfig

        syn_cfg = SynthesisConfig(
            speaker_id=speaker_id,
            length_scale=1.0 / _clamp(speed, SPEED_RANGE),
            volume=_clamp(volume, VOLUME_RANGE),
        )
        if status_cb:
            status_cb("synthesize")
        try:
            chunks = [chunk.audio_int16_array for chunk in voice.synthesize(text, syn_config=syn_cfg)]
        except Exception as exc:
            log.exception("สังเคราะห์เสียงล้มเหลว (voice=%s)", voice_key)
            raise TtsError(_friendly_error(exc)) from exc

        if not chunks:
            log.warning("โมเดล %s ไม่คืนเสียง (ข้อความอาจสั้นเกินไป)", voice_key)
            raise TtsError("ไม่ได้เสียงจากโมเดล (ข้อความสั้นเกินไปหรือโมเดลมีปัญหา)")

        audio = np.concatenate(chunks)
        sample_rate = int(voice.config.sample_rate)

        factor = _clamp(pitch, PITCH_RANGE)
        if factor != 1.0:
            if status_cb:
                status_cb("postprocess")
            audio = pitch_shift(audio, factor)
        return audio, sample_rate


# ---------------------------------------------------------------- ไฟล์เสียง


def write_wav(path: Path, audio: np.ndarray, sample_rate: int) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(audio.astype(np.int16).tobytes())
    log.info("บันทึก WAV %s (%.1f วินาที)", path, len(audio) / max(1, sample_rate))
    return path


def encode_mp3(audio: np.ndarray, sample_rate: int, bitrate_kbps: int = MP3_BITRATE_KBPS) -> bytes:
    """เข้ารหัส PCM เป็น MP3 ด้วย lameenc (ไม่ต้องติดตั้ง ffmpeg)"""
    import lameenc

    encoder = lameenc.Encoder()
    encoder.set_bit_rate(bitrate_kbps)
    encoder.set_in_sample_rate(sample_rate)
    encoder.set_channels(1)
    encoder.set_quality(2)  # 2 = คุณภาพสูงสุด
    pcm = audio.astype(np.int16).tobytes()
    data = encoder.encode(pcm) + encoder.flush()
    log.info("เข้ารหัส MP3 %d kbps (%.1f วินาที)", bitrate_kbps, len(audio) / max(1, sample_rate))
    return data


def export_audio(path: Path, audio: np.ndarray, sample_rate: int) -> Path:
    """บันทึกเสียงตามนามสกุลไฟล์: .wav หรือ .mp3"""
    path = Path(path)
    if path.suffix.lower() == ".mp3":
        data = encode_mp3(audio, sample_rate)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        log.info("บันทึก MP3 %s", path)
        return path
    if path.suffix.lower() != ".wav":
        raise TtsError(f"รองรับเฉพาะ .wav และ .mp3 (ได้รับ '{path.suffix}')")
    return write_wav(path, audio, sample_rate)


# ---------------------------------------------------------------- การเล่นเสียง


def play_audio(audio: np.ndarray, sample_rate: int):
    """เล่นเสียงผ่านลำโพง (ไม่บล็อก) คืน PlayObject สำหรับรอจนเล่นจบ"""
    import sounddevice as sd

    return sd.play(audio.astype(np.int16), sample_rate)


def stop_audio() -> None:
    import sounddevice as sd

    sd.stop()
