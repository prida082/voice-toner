# -*- coding: utf-8 -*-
"""ทดสอบการเลือกโฟลเดอร์ข้อมูลของผู้ใช้ (source / portable / installed)"""

from __future__ import annotations

from pathlib import Path

import paths


def test_source_mode_uses_project_dir(tmp_path):
    layout = paths.resolve_layout(tmp_path, frozen=False)
    assert layout.mode == "source"
    assert layout.portable is False
    assert layout.data_dir == tmp_path
    assert layout.models_dir == tmp_path / "models"
    assert layout.output_dir == tmp_path / "output"
    assert layout.log_path == tmp_path / "logs" / "voice-toner.log"


def test_source_mode_ignores_portable_marker(tmp_path):
    (tmp_path / paths.PORTABLE_MARKER).write_text("", encoding="utf-8")
    layout = paths.resolve_layout(tmp_path, frozen=False)
    assert layout.mode == "source"
    assert layout.portable is False


def test_portable_marker_uses_exe_folder(tmp_path):
    (tmp_path / paths.PORTABLE_MARKER).write_text("", encoding="utf-8")
    layout = paths.resolve_layout(tmp_path, frozen=True)
    assert layout.mode == "portable"
    assert layout.portable is True
    assert layout.data_dir == tmp_path
    assert layout.bundled_models_dir == tmp_path / "models"


def test_portable_env_overrides(tmp_path, monkeypatch):
    monkeypatch.setenv(paths.PORTABLE_ENV, "1")
    layout = paths.resolve_layout(tmp_path, frozen=True, portable=None)
    assert layout.mode == "portable"


def test_installed_mode_uses_local_appdata(tmp_path, monkeypatch):
    local = tmp_path / "local"
    monkeypatch.setattr(paths.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    app_dir = tmp_path / "Program Files" / "voice-toner"
    layout = paths.resolve_layout(app_dir, frozen=True)
    assert layout.mode == "installed"
    assert layout.portable is False
    assert layout.data_dir == local / paths.APP_NAME
    assert layout.models_dir == local / paths.APP_NAME / "models"
    # โฟลเดอร์ models ที่มากับโปรแกรมยังอยู่ข้าง .exe
    assert layout.bundled_models_dir == app_dir / "models"


def test_installed_mode_scans_user_before_bundled(tmp_path, monkeypatch):
    monkeypatch.setattr(paths.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    layout = paths.resolve_layout(tmp_path / "app", frozen=True)
    assert layout.model_dirs == (layout.models_dir, layout.bundled_models_dir)


def test_ensure_dirs_creates_all_directories(tmp_path, monkeypatch):
    layout = paths.resolve_layout(tmp_path / "app", frozen=True)
    monkeypatch.setattr(paths, "APP_MODE", "source")
    monkeypatch.setattr(paths, "APP_DATA_DIR", layout.data_dir)
    monkeypatch.setattr(paths, "MODELS_DIR", layout.models_dir)
    monkeypatch.setattr(paths, "OUTPUT_DIR", layout.output_dir)
    monkeypatch.setattr(paths, "CACHE_DIR", layout.cache_dir)
    monkeypatch.setattr(paths, "LOG_DIR", layout.log_dir)
    monkeypatch.setattr(paths, "SETTINGS_PATH", layout.settings_path)
    monkeypatch.setattr(paths, "BASE_DIR", layout.base_dir)
    monkeypatch.setattr(paths, "LOG_PATH", layout.log_path)

    paths.ensure_dirs()

    for directory in (
        layout.data_dir,
        layout.models_dir,
        layout.output_dir,
        layout.cache_dir,
        layout.log_dir,
    ):
        assert Path(directory).is_dir()


def test_migrate_legacy_data_copies_settings_and_cache(tmp_path, monkeypatch):
    base = tmp_path / "app"
    data = tmp_path / "data"
    base.mkdir()
    (base / "settings.json").write_text('{"speed": 1.2}', encoding="utf-8")
    (base / "cache").mkdir()
    (base / "cache" / "voices.json").write_text('{"a": {}}', encoding="utf-8")

    monkeypatch.setattr(paths, "APP_MODE", "installed")
    monkeypatch.setattr(paths, "BASE_DIR", base)
    monkeypatch.setattr(paths, "APP_DATA_DIR", data)
    monkeypatch.setattr(paths, "SETTINGS_PATH", data / "settings.json")
    monkeypatch.setattr(paths, "CACHE_DIR", data / "cache")

    paths.migrate_legacy_data()

    assert (data / "settings.json").read_text(encoding="utf-8") == '{"speed": 1.2}'
    assert (data / "cache" / "voices.json").exists()


def test_migrate_legacy_data_does_not_overwrite(tmp_path, monkeypatch):
    base = tmp_path / "app"
    data = tmp_path / "data"
    base.mkdir()
    data.mkdir()
    (base / "settings.json").write_text('{"speed": 0.5}', encoding="utf-8")
    (data / "settings.json").write_text('{"speed": 1.5}', encoding="utf-8")

    monkeypatch.setattr(paths, "APP_MODE", "installed")
    monkeypatch.setattr(paths, "BASE_DIR", base)
    monkeypatch.setattr(paths, "APP_DATA_DIR", data)
    monkeypatch.setattr(paths, "SETTINGS_PATH", data / "settings.json")
    monkeypatch.setattr(paths, "CACHE_DIR", data / "cache")

    paths.migrate_legacy_data()

    assert (data / "settings.json").read_text(encoding="utf-8") == '{"speed": 1.5}'
