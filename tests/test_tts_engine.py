# -*- coding: utf-8 -*-
"""ทดสอบ tts_engine: สแกนโมเดลหลายโฟลเดอร์ + บันทึก/อ่านค่าตั้งแบบ atomic"""

from __future__ import annotations

import json

import tts_engine


def _write_model(directory, key: str, sample_rate: int = 22050, speakers: int = 1):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{key}.onnx").write_bytes(b"fake")
    config = {
        "language": {"code": key.split("-", 1)[0]},
        "audio": {"sample_rate": sample_rate},
        "num_speakers": speakers,
        "speaker_id_map": {str(i): f"spk{i}" for i in range(speakers)} if speakers > 1 else {},
    }
    (directory / f"{key}.onnx.json").write_text(json.dumps(config), encoding="utf-8")


def test_scan_models_reads_config(tmp_path):
    _write_model(tmp_path, "th_TH-tsync2-medium", sample_rate=16000)
    voices = tts_engine.scan_models(tmp_path)
    assert len(voices) == 1
    voice = voices[0]
    assert voice.key == "th_TH-tsync2-medium"
    assert voice.language == "th_TH"
    assert voice.name == "tsync2"
    assert voice.quality == "medium"
    assert voice.sample_rate == 16000
    assert voice.config_path.name.endswith(".onnx.json")


def test_scan_models_skips_model_without_config(tmp_path):
    (tmp_path / "xx_XX-orphan-medium.onnx").write_bytes(b"fake")
    assert tts_engine.scan_models(tmp_path) == []


def test_scan_models_prefers_first_directory(tmp_path):
    user = tmp_path / "user"
    bundled = tmp_path / "bundled"
    _write_model(user, "xx_XX-test-medium", sample_rate=16000)
    _write_model(bundled, "xx_XX-test-medium", sample_rate=22050)
    _write_model(bundled, "yy_YY-other-high", sample_rate=24000)

    voices = tts_engine.scan_models([user, bundled])

    by_key = {v.key: v for v in voices}
    assert len(voices) == 2
    assert by_key["xx_XX-test-medium"].sample_rate == 16000
    assert by_key["yy_YY-other-high"].sample_rate == 24000


def test_scan_models_multi_speaker_names(tmp_path):
    _write_model(tmp_path, "ja_JP-hi_fi_captain-medium", speakers=2)
    (voice,) = tts_engine.scan_models(tmp_path)
    assert voice.num_speakers == 2
    assert voice.speaker_names == ["spk0", "spk1"]


def test_scan_models_accepts_single_path(tmp_path):
    _write_model(tmp_path, "en_US-lessac-medium")
    assert len(tts_engine.scan_models(tmp_path)) == 1


def test_piper_tts_uses_first_directory_as_default(tmp_path):
    user = tmp_path / "user"
    bundled = tmp_path / "bundled"
    _write_model(bundled, "yy_YY-other-high")
    engine = tts_engine.PiperTTS([user, bundled])
    assert engine.models_dir == user
    assert len(engine.voices()) == 1


def test_save_and_load_settings_atomic(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    monkeypatch.setattr(tts_engine, "SETTINGS_PATH", settings_path)

    tts_engine.save_settings(1.25, 0.8, 2.0, "en")

    data = json.loads(settings_path.read_text(encoding="utf-8"))
    assert data == {"speed": 1.25, "pitch": 0.8, "volume": 2.0, "lang": "en"}
    assert not (tmp_path / "settings.json.tmp").exists()

    loaded = tts_engine.load_settings()
    assert loaded == {"speed": 1.25, "pitch": 0.8, "volume": 2.0, "lang": "en"}


def test_load_settings_clamps_and_falls_back(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    monkeypatch.setattr(tts_engine, "SETTINGS_PATH", settings_path)
    settings_path.write_text(
        json.dumps({"speed": 99, "pitch": 0.01, "volume": "loud", "lang": "xx"}),
        encoding="utf-8",
    )

    loaded = tts_engine.load_settings()

    assert loaded["speed"] == tts_engine.SPEED_RANGE[1]
    assert loaded["pitch"] == tts_engine.PITCH_RANGE[0]
    assert loaded["volume"] == tts_engine.DEFAULT_VOLUME
    assert loaded["lang"] == "th"


def test_load_settings_invalid_json_returns_defaults(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    monkeypatch.setattr(tts_engine, "SETTINGS_PATH", settings_path)
    settings_path.write_text("{not json", encoding="utf-8")

    assert tts_engine.load_settings() == {
        "speed": tts_engine.DEFAULT_SPEED,
        "pitch": tts_engine.DEFAULT_PITCH,
        "volume": tts_engine.DEFAULT_VOLUME,
        "lang": "th",
    }


def test_load_settings_first_run_without_file(tmp_path, monkeypatch):
    monkeypatch.setattr(tts_engine, "SETTINGS_PATH", tmp_path / "missing.json")

    assert tts_engine.load_settings() == {
        "speed": tts_engine.DEFAULT_SPEED,
        "pitch": tts_engine.DEFAULT_PITCH,
        "volume": tts_engine.DEFAULT_VOLUME,
        "lang": "th",
    }


def test_save_settings_failure_does_not_raise(tmp_path, monkeypatch):
    # ให้ path พ่อเป็นไฟล์ (mkdir ไม่ได้) → ต้องกลืน error ไว้
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(tts_engine, "SETTINGS_PATH", blocker / "settings.json")

    tts_engine.save_settings(1.0, 1.0, 1.0, "th")
