# -*- coding: utf-8 -*-
"""ทดสอบแคตตาล็อกเสียง: ค้นหาโมเดลหลายโฟลเดอร์, ดาวน์โหลด, ยกเลิก, ตรวจสอบ, ลบ"""

from __future__ import annotations

import hashlib
import threading

import pytest

import voice_catalog


ONNX = b"ONNX-DATA-0123456789"
CONFIG = b'{"audio": {"sample_rate": 22050}}'


def _md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _catalog(key: str = "xx_XX-test-medium") -> dict:
    return {
        key: {
            "language": {"code": "xx_XX"},
            "quality": "medium",
            "num_speakers": 1,
            "files": {
                f"xx/xx_XX/{key}.onnx": {
                    "size_bytes": len(ONNX),
                    "md5_digest": _md5(ONNX),
                },
                f"xx/xx_XX/{key}.onnx.json": {
                    "size_bytes": len(CONFIG),
                    "md5_digest": _md5(CONFIG),
                },
            },
        }
    }


def _write_model(directory, key: str = "xx_XX-test-medium") -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{key}.onnx").write_bytes(ONNX)
    (directory / f"{key}.onnx.json").write_bytes(CONFIG)


class FakeResponse:
    def __init__(self, data: bytes):
        self._data = data
        self._pos = 0

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = len(self._data) - self._pos
        chunk = self._data[self._pos : self._pos + size]
        self._pos += len(chunk)
        return chunk


def _patch_urlopen(monkeypatch, files: dict[str, bytes]):
    def fake_urlopen(url, timeout=0):
        name = url.rsplit("/", 1)[-1]
        return FakeResponse(files[name])

    monkeypatch.setattr(voice_catalog, "BASE_URL", "https://example.invalid/")
    monkeypatch.setattr(voice_catalog.urllib.request, "urlopen", fake_urlopen)


def test_find_model_file_prefers_first_directory(tmp_path):
    user = tmp_path / "user"
    bundled = tmp_path / "bundled"
    _write_model(user)
    _write_model(bundled)
    (user / "xx_XX-test-medium.onnx").write_bytes(b"USER")

    found = voice_catalog.find_model_file("xx_XX-test-medium", ".onnx", [user, bundled])
    assert found == user / "xx_XX-test-medium.onnx"
    assert voice_catalog.is_downloaded("xx_XX-test-medium", [user, bundled])


def test_find_model_file_falls_back_to_bundled(tmp_path):
    user = tmp_path / "user"
    bundled = tmp_path / "bundled"
    _write_model(bundled)

    assert not voice_catalog.is_downloaded("xx_XX-test-medium", [user])
    assert voice_catalog.is_downloaded("xx_XX-test-medium", [user, bundled])
    assert voice_catalog.find_model_file("xx_XX-test-medium", ".onnx.json", [user, bundled])


def test_is_downloaded_requires_both_files(tmp_path):
    directory = tmp_path / "models"
    directory.mkdir()
    (directory / "xx_XX-test-medium.onnx").write_bytes(ONNX)
    assert not voice_catalog.is_downloaded("xx_XX-test-medium", directory)
    (directory / "xx_XX-test-medium.onnx.json").write_bytes(CONFIG)
    assert voice_catalog.is_downloaded("xx_XX-test-medium", directory)


def test_download_voice_writes_files_and_verifies_md5(tmp_path, monkeypatch):
    catalog = _catalog()
    _patch_urlopen(
        monkeypatch,
        {
            "xx_XX-test-medium.onnx": ONNX,
            "xx_XX-test-medium.onnx.json": CONFIG,
        },
    )
    directory = tmp_path / "models"

    path = voice_catalog.download_voice("xx_XX-test-medium", directory, catalog=catalog)

    assert path.exists()
    assert path.read_bytes() == ONNX
    assert (directory / "xx_XX-test-medium.onnx.json").read_bytes() == CONFIG
    assert not list(directory.glob("*.part"))


def test_download_voice_rejects_bad_md5(tmp_path, monkeypatch):
    catalog = _catalog()
    catalog["xx_XX-test-medium"]["files"]["xx/xx_XX/xx_XX-test-medium.onnx"]["md5_digest"] = "0" * 32
    _patch_urlopen(
        monkeypatch,
        {
            "xx_XX-test-medium.onnx": ONNX,
            "xx_XX-test-medium.onnx.json": CONFIG,
        },
    )
    directory = tmp_path / "models"

    with pytest.raises(voice_catalog.CatalogError):
        voice_catalog.download_voice("xx_XX-test-medium", directory, catalog=catalog)

    assert not (directory / "xx_XX-test-medium.onnx").exists()
    assert not list(directory.glob("*.part"))


def test_download_voice_unknown_key(tmp_path):
    with pytest.raises(voice_catalog.CatalogError):
        voice_catalog.download_voice("nope", tmp_path, catalog={})


def test_download_voice_cancel_before_start(tmp_path):
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(voice_catalog.DownloadCancelled):
        voice_catalog.download_voice(
            "xx_XX-test-medium",
            tmp_path,
            catalog=_catalog(),
            cancel_event=cancel,
        )


def test_download_voice_cancel_midway_cleans_partial(tmp_path, monkeypatch):
    catalog = _catalog()
    _patch_urlopen(
        monkeypatch,
        {
            "xx_XX-test-medium.onnx": ONNX,
            "xx_XX-test-medium.onnx.json": CONFIG,
        },
    )
    cancel = threading.Event()
    directory = tmp_path / "models"

    def progress(_stage, done, _total):
        if done:
            cancel.set()

    with pytest.raises(voice_catalog.DownloadCancelled):
        voice_catalog.download_voice(
            "xx_XX-test-medium",
            directory,
            catalog=catalog,
            progress_cb=progress,
            cancel_event=cancel,
        )

    assert not (directory / "xx_XX-test-medium.onnx").exists()
    assert not list(directory.glob("*.part"))


def test_verify_voice_missing_files(tmp_path):
    ok, detail = voice_catalog.verify_voice("xx_XX-test-medium", _catalog(), tmp_path)
    assert not ok
    assert "missing" in detail


def test_verify_voice_ok(tmp_path):
    directory = tmp_path / "models"
    _write_model(directory)
    ok, detail = voice_catalog.verify_voice("xx_XX-test-medium", _catalog(), directory)
    assert ok, detail
    assert detail == "OK"


def test_verify_voice_size_mismatch(tmp_path):
    directory = tmp_path / "models"
    _write_model(directory)
    (directory / "xx_XX-test-medium.onnx").write_bytes(b"short")
    ok, detail = voice_catalog.verify_voice("xx_XX-test-medium", _catalog(), directory)
    assert not ok
    assert "size" in detail


def test_verify_voice_md5_mismatch(tmp_path):
    directory = tmp_path / "models"
    _write_model(directory)
    (directory / "xx_XX-test-medium.onnx").write_bytes(b"X" * len(ONNX))
    ok, detail = voice_catalog.verify_voice("xx_XX-test-medium", _catalog(), directory)
    assert not ok
    assert "md5" in detail


def test_verify_voice_without_catalog_checks_presence(tmp_path):
    directory = tmp_path / "models"
    _write_model(directory)
    ok, detail = voice_catalog.verify_voice("xx_XX-test-medium", None, directory)
    assert ok and detail == "OK"


def test_delete_voice_only_touches_given_directory(tmp_path):
    user = tmp_path / "user"
    bundled = tmp_path / "bundled"
    _write_model(user)
    _write_model(bundled)

    removed, failed = voice_catalog.delete_voice("xx_XX-test-medium", user)

    assert not failed
    assert sorted(removed) == ["xx_XX-test-medium.onnx", "xx_XX-test-medium.onnx.json"]
    assert (bundled / "xx_XX-test-medium.onnx").exists()


def test_delete_voice_missing_files_is_not_an_error(tmp_path):
    removed, failed = voice_catalog.delete_voice("nope", tmp_path)
    assert removed == []
    assert failed == []


def test_user_and_bundled_detection(tmp_path, monkeypatch):
    user = tmp_path / "user"
    bundled = tmp_path / "bundled"
    _write_model(bundled)
    monkeypatch.setattr(voice_catalog.paths, "MODELS_DIR", user)
    monkeypatch.setattr(voice_catalog.paths, "BUNDLED_MODELS_DIR", bundled)

    assert voice_catalog.is_bundled("xx_XX-test-medium")
    assert not voice_catalog.is_user_downloaded("xx_XX-test-medium")

    _write_model(user)
    assert not voice_catalog.is_bundled("xx_XX-test-medium")
    assert voice_catalog.is_user_downloaded("xx_XX-test-medium")


def test_load_user_genders_merges_without_overwriting(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / "voices.json").write_text('{"genders": {"a": "male"}}', encoding="utf-8")
    (second / "voices.json").write_text(
        '{"genders": {"a": "female", "b": "female"}}', encoding="utf-8"
    )

    genders = voice_catalog.load_user_genders([first, second])

    assert genders == {"a": "male", "b": "female"}


def test_gender_for_uses_builtin_when_user_file_absent(tmp_path):
    assert voice_catalog.gender_for("en_US-lessac-medium", tmp_path) == "female"
    assert voice_catalog.gender_for("unknown-voice", tmp_path) is None
