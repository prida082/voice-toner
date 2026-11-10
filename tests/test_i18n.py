# -*- coding: utf-8 -*-
"""ทดสอบตารางข้อความสองภาษา"""

from __future__ import annotations

import pytest

import i18n


def test_every_string_has_two_languages():
    for key, value in i18n.STRINGS.items():
        assert isinstance(value, tuple), key
        assert len(value) == 2, key
        assert all(isinstance(text, str) for text in value), key


def test_known_keys_exist():
    required = {
        "app_title",
        "menu_open_data",
        "menu_open_log",
        "menu_open_bundled_models",
        "mgr_btn_cancel",
        "mgr_btn_verify",
        "row_bundled",
        "dlg_internal",
        "dlg_data_dir_error",
        "add_failed",
        "mode_source",
        "mode_portable",
        "mode_installed",
    }
    missing = required - set(i18n.STRINGS)
    assert not missing, f"missing keys: {sorted(missing)}"


def test_switch_language_and_fallback():
    original = i18n.get_language()
    try:
        i18n.set_language("th")
        assert i18n.t("menu_open_data") == i18n.STRINGS["menu_open_data"][0]
        i18n.set_language("en")
        assert i18n.t("menu_open_data") == i18n.STRINGS["menu_open_data"][1]
        assert i18n.t("no-such-key") == "no-such-key"
    finally:
        i18n.set_language(original)


def test_tf_formats_placeholders():
    original = i18n.get_language()
    try:
        i18n.set_language("en")
        assert i18n.tf("chars", n="1,234") == "1,234 characters"
    finally:
        i18n.set_language(original)


def test_about_placeholders_present():
    for text in i18n.STRINGS["dlg_about"]:
        for placeholder in ("{version}", "{mode}", "{data}", "{models}", "{bundled}", "{log}"):
            assert placeholder in text


def test_set_language_unknown_falls_back_to_thai():
    original = i18n.get_language()
    try:
        i18n.set_language("en")
        i18n.set_language("xx")
        assert i18n.get_language() == "th"
    finally:
        i18n.set_language(original)
