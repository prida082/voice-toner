# -*- coding: utf-8 -*-
"""ทดสอบ CLI ตรวจสอบโมเดล (download_voices.py --verify)"""

from __future__ import annotations

import download_voices
import voice_catalog


def _catalog(*keys: str) -> dict:
    return {key: {"language": {"code": "xx_XX"}, "files": {}} for key in keys}


def test_cmd_verify_all_pass(monkeypatch):
    monkeypatch.setattr(voice_catalog, "fetch_catalog", lambda: _catalog("a", "b"))
    monkeypatch.setattr(voice_catalog, "is_downloaded", lambda key, dirs=None: True)
    monkeypatch.setattr(voice_catalog, "verify_voice", lambda key, cat, dirs: (True, "OK"))

    assert download_voices.cmd_verify() == 0


def test_cmd_verify_reports_failure(monkeypatch):
    monkeypatch.setattr(voice_catalog, "fetch_catalog", lambda: _catalog("a", "b"))

    def fake_verify(key, _catalog, _dirs):
        return (key == "a", "OK" if key == "a" else "md5 b")

    monkeypatch.setattr(voice_catalog, "is_downloaded", lambda key, dirs=None: True)
    monkeypatch.setattr(voice_catalog, "verify_voice", fake_verify)

    assert download_voices.cmd_verify() == 1


def test_cmd_verify_unknown_or_missing(monkeypatch):
    monkeypatch.setattr(voice_catalog, "fetch_catalog", lambda: _catalog("a"))
    monkeypatch.setattr(voice_catalog, "is_downloaded", lambda key, dirs=None: False)

    assert download_voices.cmd_verify(["a"]) == 1
    assert download_voices.cmd_verify(["nope"]) == 1


def test_cmd_verify_without_installed_models(monkeypatch):
    monkeypatch.setattr(voice_catalog, "fetch_catalog", lambda: _catalog())
    assert download_voices.cmd_verify() == 1
