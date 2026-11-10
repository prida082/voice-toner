#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""voice-toner — โปรแกรมแปลงข้อความเป็นเสียงพูด (TTS) แบบออฟไลน์ 100%

ใช้งาน:
    python app.py      (หรือดับเบิลคลิก run_app.bat)

ขั้นแรกต้องมีโมเดลเสียงในโฟลเดอร์ models/ ดาวน์โหลดได้จาก
เมนู "โมเดลเสียง → จัดการโมเดลเสียง…" ภายในโปรแกรม หรือคำสั่ง
    python download_voices.py --list

UI รองรับ 2 ภาษา (ไทย/อังกฤษ) — สลับได้ที่เมนู "🌐 ภาษา / Language"
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import math
import os
import queue
import shutil
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Optional

import numpy as np

import i18n
import logging_config
import paths
import voice_catalog
from i18n import t, tf
from paths import MODELS_DIR, OUTPUT_DIR
from tts_engine import (
    DEFAULT_PITCH,
    DEFAULT_SPEED,
    DEFAULT_VOLUME,
    PiperTTS,
    TtsError,
    VOICE_VARIANTS,
    export_audio,
    load_settings,
    play_audio,
    save_settings,
    stop_audio,
)
from version import __version__

log = logging.getLogger(__name__)

APP_TITLE_KEY = "app_title"
GENDER_FILTER_KEYS = ["all", "male", "female"]  # label ได้จาก t("filter_<key>")


class ModelManagerDialog(tk.Toplevel):
    """หน้าต่างเลือกและดาวน์โหลดโมเดลเสียงจากแคตตาล็อก Piper"""

    # ตัวกรองเพศ: key → ค่าที่ใช้เทียบ (None = ไม่ระบุเพศ)
    GENDER_FILTER_MAP = {"any": "any", "male": "male", "female": "female", "unknown": None}

    def __init__(self, app: "App", auto_starter: bool = False):
        super().__init__(app)
        self.app = app
        self.title(t("mgr_title"))
        self.geometry("880x560")
        self.transient(app)
        self.queue: queue.Queue = queue.Queue()
        self.catalog: Optional[dict] = None
        self.downloading = False
        self.verifying = False
        self.cancel_event = threading.Event()
        self._closing = False
        self.auto_starter = auto_starter
        self.queued: set[str] = set()  # เสียงที่ผู้ใช้ติ๊กเลือกไว้เพื่อดาวน์โหลด

        # ---- ส่วนกรอง
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text=t("label_language")).pack(side="left")
        self.lang_var = tk.StringVar(value=t("filter_all"))
        self.lang_combo = ttk.Combobox(top, textvariable=self.lang_var, state="readonly", width=24)
        self.lang_combo.pack(side="left", padx=(4, 12))
        self.lang_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_tree())
        ttk.Label(top, text=t("mgr_search")).pack(side="left")
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(top, textvariable=self.search_var, width=22)
        search_entry.pack(side="left", padx=4)
        search_entry.bind("<KeyRelease>", lambda _e: self.refresh_tree())
        ttk.Label(top, text=t("label_gender")).pack(side="left", padx=(10, 0))
        self.gender_keys = ["any", "male", "female", "unknown"]
        self.gender_filter_var = tk.StringVar(value=t("mgr_gender_any"))
        self.gender_filter_combo = ttk.Combobox(
            top, textvariable=self.gender_filter_var, state="readonly", width=10,
            values=[t(f"mgr_gender_{k}") for k in self.gender_keys],
        )
        self.gender_filter_combo.pack(side="left", padx=4)
        self.gender_filter_combo.current(0)
        self.gender_filter_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_tree())

        # ---- ตารางเสียง (คอลัมน์แรกเป็น checkbox กดติ๊กเพื่อเลือกดาวน์โหลดได้)
        middle = ttk.Frame(self, padding=(8, 0))
        middle.pack(fill="both", expand=True)
        cols = ("check", "key", "lang", "gender", "quality", "size", "status")
        headers = ("✓", t("mgr_header_key"), t("mgr_header_lang"), t("mgr_header_gender"),
                   t("mgr_header_quality"), t("mgr_header_size"), t("mgr_header_status"))
        widths = (40, 218, 88, 70, 70, 68, 110)
        self.tree = ttk.Treeview(middle, columns=cols, show="headings", height=14)
        for col, head, width in zip(cols, headers, widths):
            anchor = "center" if col in ("check", "gender", "quality", "size") else "w"
            self.tree.heading(col, text=head)
            self.tree.column(col, width=width, anchor=anchor)
        self.tree.tag_configure("installed", foreground="#16a34a")
        self.tree.tag_configure("queued", foreground="#2563eb")
        self.tree.bind("<Button-1>", self._on_tree_click)
        vsb = ttk.Scrollbar(middle, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="left", fill="y")

        # ---- ส่วนดาวน์โหลด / ลบ
        bottom = ttk.Frame(self, padding=8)
        bottom.pack(fill="x")
        self.download_btn = ttk.Button(bottom, text=t("mgr_btn_download"), command=self.start_download)
        self.download_btn.pack(side="left")
        self.starter_btn = ttk.Button(bottom, text=t("mgr_btn_starter"), command=self.install_starter)
        self.starter_btn.pack(side="left", padx=6)
        self.cancel_btn = ttk.Button(bottom, text=t("mgr_btn_cancel"), command=self.cancel_download, state="disabled")
        self.cancel_btn.pack(side="left")
        self.delete_btn = ttk.Button(bottom, text=t("mgr_btn_delete"), command=self.delete_installed)
        self.delete_btn.pack(side="left", padx=6)
        self.verify_btn = ttk.Button(bottom, text=t("mgr_btn_verify"), command=self.verify_selected)
        self.verify_btn.pack(side="left")
        self.progress = ttk.Progressbar(bottom, length=150, mode="determinate")
        self.progress.pack(side="left", padx=10)
        self.status_label = ttk.Label(bottom, text=t("mgr_loading_catalog"))
        self.status_label.pack(side="left", padx=4)

        # เมนูคลิกขวา: ลบโมเดลที่คลิก
        self.ctx_menu = tk.Menu(self, tearoff=0)
        self.ctx_menu.add_command(label=t("mgr_ctx_delete"), command=self.delete_installed)
        self.tree.bind("<Button-3>", self._show_context_menu)

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self.poll)
        threading.Thread(target=self._load_catalog, daemon=True).start()

    # ------------------------------------------------ แคตตาล็อก / ตาราง

    def _load_catalog(self) -> None:
        try:
            catalog = voice_catalog.fetch_catalog()
            langs = voice_catalog.list_languages(catalog)
            self.queue.put(("catalog", catalog, langs))
        except voice_catalog.CatalogError as exc:
            log.warning("โหลดแคตตาล็อกเสียงไม่สำเร็จ: %s", exc)
            self.queue.put(("catalog_error", str(exc)))
        except Exception as exc:  # noqa: BLE001 — กัน worker ตายเงียบ
            log.exception("โหลดแคตตาล็อกเสียงล้มเหลว")
            self.queue.put(("catalog_error", str(exc)))

    def refresh_lang_combo(self, langs: list[dict]) -> None:
        values = [t("filter_all")] + [f"{l['name_english']} ({l['code']})" for l in langs]
        self.lang_combo["values"] = values

    def refresh_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        if not self.catalog:
            return
        lang_sel = self.lang_var.get()
        lang_code = None
        if lang_sel and "(" in lang_sel and lang_sel != t("filter_all"):
            lang_code = lang_sel.rsplit("(", 1)[1].rstrip(")")
        needle = self.search_var.get().strip().lower()
        gender_key = next(
            (k for k in self.gender_keys if t(f"mgr_gender_{k}") == self.gender_filter_var.get()),
            "any")
        gender_sel = self.GENDER_FILTER_MAP.get(gender_key, "any")

        for key in sorted(self.catalog):
            entry = self.catalog[key]
            lang = entry["language"]["code"]
            if lang_code and lang != lang_code:
                continue
            if needle and needle not in key.lower() and needle not in entry["language"].get("name_english", "").lower():
                continue
            if gender_sel != "any" and voice_catalog.gender_for(key, paths.MODEL_DIRS) != gender_sel:
                continue
            values, tags = self._row_values(key)
            self.tree.insert("", "end", iid=key, values=values, tags=(tags,))
        self._update_status_label()

    def _row_values(self, key: str) -> tuple[tuple, str]:
        """ค่าแถวของตาราง 1 รายการ + tag สี ตามสถานะ (ติดตั้งแล้ว/รอดาวน์โหลด/ปกติ)"""
        entry = self.catalog[key]
        gender = voice_catalog.gender_for(key, paths.MODEL_DIRS)
        size = voice_catalog.onnx_size_mb(entry)
        base = (key, entry["language"]["code"], i18n.gender_label(gender),
                entry.get("quality", "-"), f"{size:.0f} MB")
        if voice_catalog.is_downloaded(key, paths.MODEL_DIRS):
            status = t("row_bundled") if voice_catalog.is_bundled(key) else t("row_installed")
            return ("☑", *base, status), "installed"
        if key in self.queued:
            return ("☑", *base, t("row_queued")), "queued"
        return ("☐", *base, t("row_not_installed")), "plain"

    def _update_status_label(self) -> None:
        total = len(self.tree.get_children())
        self.status_label.config(text=tf("mgr_showing", n=total, q=len(self.queued)))

    def _update_buttons(self) -> None:
        """เปิด/ปิดปุ่มตามสถานะงานปัจจุบัน (ดาวน์โหลด/ตรวจสอบ/กำลังปิด)"""
        idle = not self.downloading and not self.verifying and not self._closing
        state = "normal" if idle else "disabled"
        self.download_btn.config(state=state)
        self.starter_btn.config(state=state)
        self.delete_btn.config(state=state)
        self.verify_btn.config(state=state)
        self.cancel_btn.config(state="normal" if self.downloading else "disabled")

    def _on_tree_click(self, event) -> None:
        """กดที่คอลัมน์ checkbox เพื่อเลือก/ยกเลิกเสียงที่ยังไม่ติดตั้ง"""
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        if self.tree.identify_column(event.x) != "#1":
            return
        key = self.tree.identify_row(event.y)
        if key:
            self._toggle_queue(key)

    def _toggle_queue(self, key: str) -> None:
        if voice_catalog.is_downloaded(key, paths.MODEL_DIRS):
            return  # ติดตั้งอยู่แล้ว — checkbox ติดถาวร
        if key in self.queued:
            self.queued.discard(key)
        else:
            self.queued.add(key)
        values, tags = self._row_values(key)
        self.tree.item(key, values=values, tags=(tags,))
        self._update_status_label()

    def _show_context_menu(self, event) -> None:
        key = self.tree.identify_row(event.y)
        if key and voice_catalog.is_downloaded(key, paths.MODEL_DIRS):
            self.tree.selection_set(key)
            self.ctx_menu.tk_popup(event.x_root, event.y_root)

    def poll(self) -> None:
        try:
            while True:
                msg = self.queue.get_nowait()
                kind = msg[0]
                if kind == "catalog":
                    self.catalog, langs = msg[1], msg[2]
                    self.refresh_lang_combo(langs)
                    self.refresh_tree()
                    if self.auto_starter:
                        self.auto_starter = False
                        self.install_starter()
                elif kind == "catalog_error":
                    self.status_label.config(text=t("mgr_catalog_fail"))
                    messagebox.showerror(t("mgr_catalog_fail_title"), msg[1], parent=self)
                elif kind == "progress":
                    _stage, done, total = msg[1], msg[2], msg[3]
                    if total > 0:
                        self.progress.config(mode="determinate")
                        self.progress["maximum"] = total
                        self.progress["value"] = done
                elif kind == "item_done":
                    key = msg[1]
                    self.queued.discard(key)
                    self.refresh_tree()
                    self.app.refresh_voices(force=True)  # rescan เพื่อรวมเสียงที่เพิ่งดาวน์โหลด
                    self.status_label.config(text=tf("mgr_done_item", key=key))
                elif kind == "batch_done":
                    self.downloading = False
                    self.progress.stop()
                    self.progress.config(mode="determinate", value=0)
                    self._update_buttons()
                elif kind == "download_cancelled":
                    self.status_label.config(text=t("mgr_cancelled"))
                elif kind == "download_error":
                    self.status_label.config(text=t("mgr_fail_title"))
                    messagebox.showerror(t("mgr_fail_title"), msg[1], parent=self)
                elif kind == "verify_result":
                    self._on_verify_result(msg[1])
                elif kind == "verify_error":
                    self.verifying = False
                    self.progress.stop()
                    self.progress.config(mode="determinate", value=0)
                    self._update_buttons()
                    messagebox.showerror(t("mgr_verify_title"), msg[1], parent=self)
        except queue.Empty:
            pass
        if self._closing:
            return
        try:
            alive = self.winfo_exists()
        except tk.TclError:
            return
        if alive:
            self.after(100, self.poll)

    def _on_verify_result(self, results: list[tuple[str, bool, str]]) -> None:
        self.verifying = False
        self.progress.stop()
        self.progress.config(mode="determinate", value=0)
        self._update_buttons()

        good = [(key, detail) for key, ok, detail in results if ok]
        bad = [(key, detail) for key, ok, detail in results if not ok]
        lines: list[str] = []
        if good:
            lines.append(tf("mgr_verify_ok", n=len(good)))
        if bad:
            lines.append(tf("mgr_verify_bad", n=len(bad)))
            lines.extend(f"• {key}: {detail}" for key, detail in bad)
        messagebox.showinfo(t("mgr_verify_title"), "\n".join(lines) or t("mgr_verify_none"), parent=self)

        if bad:
            bad_keys = [key for key, _detail in bad]
            if messagebox.askyesno(
                t("mgr_verify_repair_title"),
                tf("mgr_verify_repair", list="\n".join(bad_keys)),
                parent=self,
            ):
                self._download_keys(bad_keys)

    # ------------------------------------------------ การดาวน์โหลด / ตรวจสอบ / ลบ

    def start_download(self) -> None:
        if self.downloading or self.verifying:
            return
        # ลำดับความสำคัญ: รายการที่ติ๊ก ☑ ไว้ → แถวที่เลือก (แบบเดิม)
        keys = [k for k in sorted(self.queued) if not voice_catalog.is_downloaded(k, paths.MODEL_DIRS)]
        if not keys:
            keys = [k for k in self.tree.selection() if not voice_catalog.is_downloaded(k, paths.MODEL_DIRS)]
        if not keys:
            messagebox.showinfo(t("mgr_no_selection_title"), t("mgr_no_selection"), parent=self)
            return
        self._download_keys(keys)

    def install_starter(self) -> None:
        """ดาวน์โหลดเสียงพื้นฐาน (2 ชาย + 2 หญิง) ที่ยังขาดอยู่"""
        if self.downloading or self.verifying:
            return
        missing = voice_catalog.starter_missing(paths.MODEL_DIRS)
        if not missing:
            messagebox.showinfo(
                t("mgr_starter_complete_title"),
                tf("mgr_starter_complete", list="\n".join(voice_catalog.STARTER_PACK)),
                parent=self,
            )
            return
        self._download_keys(missing)

    def _download_keys(self, keys: list[str]) -> None:
        self.downloading = True
        self.cancel_event = threading.Event()
        self.progress.stop()
        self.progress.config(mode="determinate", value=0)
        self._update_buttons()
        self.status_label.config(text=tf("mgr_downloading", n=len(keys)))
        threading.Thread(target=self._download_worker, args=(keys,), daemon=True).start()

    def cancel_download(self) -> None:
        if not self.downloading:
            return
        self.cancel_event.set()
        self.cancel_btn.config(state="disabled")
        self.status_label.config(text=t("mgr_cancelling"))

    def _download_worker(self, keys: list[str]) -> None:
        cancelled = False
        try:
            for key in keys:
                if self._closing or self.cancel_event.is_set():
                    cancelled = True
                    break
                voice_catalog.download_voice(
                    key,
                    MODELS_DIR,
                    catalog=self.catalog,
                    cancel_event=self.cancel_event,
                    progress_cb=lambda stage, done, total: self.queue.put(("progress", stage, done, total)),
                )
                self.queue.put(("item_done", key))
        except voice_catalog.DownloadCancelled:
            cancelled = True
        except Exception as exc:  # noqa: BLE001 — แสดงเป็นหน้าต่างแจ้งเตือน
            log.exception("ดาวน์โหลดโมเดลเสียงล้มเหลว")
            self.queue.put(("download_error", str(exc)))
        finally:
            if cancelled:
                self.queue.put(("download_cancelled",))
            self.queue.put(("batch_done",))

    def verify_selected(self) -> None:
        """ตรวจขนาด/md5 ของโมเดลที่เลือกกับแคตตาล็อก"""
        if self.downloading or self.verifying:
            return
        if not self.catalog:
            messagebox.showinfo(t("mgr_catalog_fail_title"), t("mgr_catalog_fail"), parent=self)
            return
        keys = [k for k in self.tree.selection() if voice_catalog.is_downloaded(k, paths.MODEL_DIRS)]
        if not keys:
            messagebox.showinfo(t("mgr_verify_none_title"), t("mgr_verify_none"), parent=self)
            return
        self.verifying = True
        self.progress.config(mode="indeterminate")
        self.progress.start(12)
        self._update_buttons()
        self.status_label.config(text=tf("mgr_verifying", n=len(keys)))
        threading.Thread(target=self._verify_worker, args=(keys,), daemon=True).start()

    def _verify_worker(self, keys: list[str]) -> None:
        try:
            results = [
                (key, *voice_catalog.verify_voice(key, self.catalog, paths.MODEL_DIRS))
                for key in keys
            ]
            self.queue.put(("verify_result", results))
        except Exception as exc:  # noqa: BLE001
            log.exception("ตรวจสอบไฟล์โมเดลล้มเหลว")
            self.queue.put(("verify_error", str(exc)))

    def delete_installed(self) -> None:
        """ลบไฟล์โมเดลที่ผู้ใช้ดาวน์โหลดเอง (ไม่แตะโมเดลที่มากับโปรแกรม)"""
        if self.downloading or self.verifying:
            return
        installed = [k for k in self.tree.selection() if voice_catalog.is_downloaded(k, paths.MODEL_DIRS)]
        if not installed:
            messagebox.showinfo(t("mgr_delete_none_title"), t("mgr_delete_none"), parent=self)
            return

        deletable = [k for k in installed if voice_catalog.is_user_downloaded(k)]
        bundled = [k for k in installed if not voice_catalog.is_user_downloaded(k)]
        if not deletable:
            messagebox.showinfo(
                t("mgr_delete_bundled_title"),
                tf("mgr_delete_bundled", list="\n".join(bundled)),
                parent=self,
            )
            return
        if not messagebox.askyesno(
            t("mgr_delete_confirm_title"),
            tf("mgr_delete_confirm", n=len(deletable), list="\n".join(deletable)),
            parent=self,
        ):
            return

        removed, failed = [], []
        for key in deletable:
            removed_files, failed_files = voice_catalog.delete_voice(key, MODELS_DIR)
            if removed_files:
                self.queued.discard(key)
                removed.append(key)
            failed.extend(failed_files)
        self.app.refresh_voices(force=True)
        self.refresh_tree()
        if removed:
            self.status_label.config(text=tf("mgr_deleted", n=len(removed)))
        if failed:
            messagebox.showerror(t("mgr_delete_fail_title"), "\n".join(failed), parent=self)
        if bundled:
            messagebox.showinfo(
                t("mgr_delete_bundled_title"),
                tf("mgr_delete_bundled", list="\n".join(bundled)),
                parent=self,
            )

    def _on_close(self) -> None:
        if self.downloading:
            if not messagebox.askyesno(
                t("mgr_close_downloading_title"),
                t("mgr_close_downloading"),
                parent=self,
            ):
                return
        self.shutdown()

    def shutdown(self) -> None:
        """ปิดหน้าต่างอย่างปลอดภัย (ยกเลิกดาวน์โหลดที่ค้างอยู่)"""
        if self._closing:
            return
        self._closing = True
        self.cancel_event.set()
        try:
            self.destroy()
        except tk.TclError:
            pass


class App(tk.Tk):
    """หน้าต่างหลักของโปรแกรม"""

    def __init__(self):
        super().__init__()
        settings = load_settings()
        self.lang = settings.get("lang", "th")
        i18n.set_language(self.lang)

        self.title(t(APP_TITLE_KEY))
        self.geometry("780x680")
        self.minsize(680, 560)

        self.engine = PiperTTS()
        self.ui_queue: queue.Queue = queue.Queue()
        self.busy = False
        self._cache: Optional[tuple[str, np.ndarray, int, float]] = None  # (fingerprint, audio, sr, วินาทีที่ใช้)
        self._pending_on_done: Optional[str] = None
        self._phase_msg = ""      # ข้อความขั้นตอนปัจจุบัน ระหว่าง busy
        self._busy_t0: Optional[float] = None  # เวลาเริ่มประมวลผล (สำหรับนับวินาที)
        self._play_token = 0      # กัน event เล่นเสียงเก่าทับสถานะใหม่
        self._job_id = 0          # กันผลลัพธ์จากงานสังเคราะห์รุ่นเก่ามาทับ UI
        self._current_voice_key: Optional[str] = None
        self.report_callback_exception = self._report_callback_exception

        self._build_menu()
        self._build_ui()
        self._apply_user_settings(settings)
        self.refresh_voices()
        self.after(100, self.poll)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        if not self.engine.voices():
            self._welcome_without_models()

    # ------------------------------------------------ ภาษา

    def _switch_language(self, lang: str) -> None:
        """สลับภาษา UI: เก็บสถานะปัจจุบัน → สร้าง UI ใหม่ → คืนสถานะ"""
        if lang not in i18n.LANGUAGES or lang == self.lang:
            return
        # เก็บสถานะปัจจุบัน
        text = self.text_box.get("1.0", "end-1c")
        speed, pitch, volume = self.speed_var.get(), self.pitch_var.get(), self.volume_var.get()
        voice = self._selected_voice()
        voice_key = voice.key if voice else None
        preset = getattr(self, "_active_preset", None)
        speaker_name = self.speaker_var.get()
        lang_code = next((c for c, d in getattr(self, "_lang_display", {}).items()
                          if d == self.lang_var.get()), None)
        gender_key = self._current_gender_key()
        was_busy = self.busy
        phase_msg = self._phase_msg

        self.lang = lang
        i18n.set_language(lang)
        self.title(t(APP_TITLE_KEY))
        # ปิดหน้าต่างย่อยทั้งหมด (รวมหน้าจัดการโมเดล) แล้วสร้าง UI หลักใหม่
        for child in self.winfo_children():
            if isinstance(child, tk.Toplevel) and hasattr(child, "shutdown"):
                child.shutdown()
            else:
                child.destroy()
        self._build_menu()
        self._build_ui()
        self._attach_settings_traces()

        # คืนสถานะ
        self.text_box.delete("1.0", "end-1c")
        self.text_box.insert("1.0", text)
        self._text_dirty = True
        self.speed_var.set(speed)
        self.pitch_var.set(pitch)
        self.volume_var.set(volume)
        self.refresh_voices()
        if lang_code and lang_code in getattr(self, "_lang_display", {}):
            self.lang_var.set(self._lang_display[lang_code])
        self.gender_var.set(t(f"filter_{gender_key}" if gender_key else "filter_all"))
        self._refresh_voice_combo(
            preferred_key=voice_key,
            preferred_preset=preset,
            preferred_speaker=speaker_name,
            apply_preset=False,
        )
        if was_busy:
            self._set_busy(True, phase_msg, preserve_timer=True)
        else:
            self._set_status(t("status_ready"), "idle")
        self._save_settings_now()

    # ------------------------------------------------ ส่วนประกอบ UI

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)
        model_menu = tk.Menu(menubar, tearoff=0)
        model_menu.add_command(label=t("menu_manage"), command=self.open_model_manager)
        model_menu.add_command(label=t("menu_starter"),
                               command=lambda: self.open_model_manager(auto_starter=True))
        model_menu.add_command(label=t("menu_add_files"), command=self.add_model_files)
        model_menu.add_command(label=t("menu_refresh"), command=lambda: self.refresh_voices(force=True))
        model_menu.add_separator()
        model_menu.add_command(label=t("menu_open_models"), command=lambda: self._open_folder(MODELS_DIR))
        if paths.BUNDLED_MODELS_DIR != MODELS_DIR:
            model_menu.add_command(
                label=t("menu_open_bundled_models"),
                command=lambda: self._open_folder(paths.BUNDLED_MODELS_DIR),
            )
        model_menu.add_command(label=t("menu_open_output"), command=lambda: self._open_folder(OUTPUT_DIR))
        menubar.add_cascade(label=t("menu_models"), menu=model_menu)

        lang_menu = tk.Menu(menubar, tearoff=0)
        self.lang_menu_var = tk.StringVar(value=self.lang)
        lang_menu.add_radiobutton(label="ไทย (TH)", variable=self.lang_menu_var, value="th",
                                  command=lambda: self._switch_language("th"))
        lang_menu.add_radiobutton(label="English (EN)", variable=self.lang_menu_var, value="en",
                                  command=lambda: self._switch_language("en"))
        menubar.add_cascade(label=t("menu_language"), menu=lang_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label=t("menu_open_data"), command=lambda: self._open_folder(paths.APP_DATA_DIR))
        help_menu.add_command(label=t("menu_open_log"), command=lambda: self._open_folder(paths.LOG_DIR))
        help_menu.add_separator()
        help_menu.add_command(label=t("menu_about"), command=self._about)
        menubar.add_cascade(label=t("menu_help"), menu=help_menu)
        self.config(menu=menubar)

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 4}

        # ---- แถวเลือกเสียง
        voice_frame = ttk.LabelFrame(self, text=t("frame_voice"), padding=8)
        voice_frame.pack(fill="x", **pad)

        row1 = ttk.Frame(voice_frame)
        row1.pack(fill="x")
        ttk.Label(row1, text=t("label_language")).pack(side="left")
        self.lang_var = tk.StringVar()
        self.lang_combo = ttk.Combobox(row1, textvariable=self.lang_var, state="readonly", width=22)
        self.lang_combo.pack(side="left", padx=(4, 12))
        self.lang_combo.bind("<<ComboboxSelected>>", lambda _e: self._refresh_voice_combo())

        ttk.Label(row1, text=t("label_gender")).pack(side="left")
        self.gender_var = tk.StringVar(value=t("filter_all"))
        self.gender_combo = ttk.Combobox(
            row1, textvariable=self.gender_var, state="readonly", width=14,
            values=[t(f"filter_{k}") for k in GENDER_FILTER_KEYS],
        )
        self.gender_combo.pack(side="left", padx=(4, 12))
        self.gender_combo.current(0)
        self.gender_combo.bind("<<ComboboxSelected>>", lambda _e: self._refresh_voice_combo())

        ttk.Label(row1, text=t("label_voice")).pack(side="left")
        self.voice_var = tk.StringVar()
        self.voice_combo = ttk.Combobox(row1, textvariable=self.voice_var, state="readonly", width=34)
        self.voice_combo.pack(side="left", fill="x", expand=True)
        self.voice_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_voice_changed())

        row2 = ttk.Frame(voice_frame)
        row2.pack(fill="x", pady=(6, 0))
        self.speaker_label = ttk.Label(row2, text=t("label_speaker"))
        self.speaker_var = tk.StringVar()
        self.speaker_combo = ttk.Combobox(row2, textvariable=self.speaker_var, state="readonly", width=30)
        self.speaker_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_voice_info())
        self.speaker_label.pack(side="left")
        self.speaker_combo.pack(side="left", padx=4)

        # ---- ช่องกรอกข้อความ
        text_frame = ttk.LabelFrame(self, text=t("frame_text"), padding=8)
        text_frame.pack(fill="both", expand=True, **pad)
        self.text_box = scrolledtext.ScrolledText(text_frame, height=9, wrap="word", undo=True)
        self.text_box.pack(fill="both", expand=True)
        self.text_box.insert("1.0", t("default_text"))
        self.text_box.bind("<<Modified>>", self._on_text_modified)
        self.text_box.edit_modified(False)
        self._text_dirty = True

        # ---- แถวปรับแต่งเสียง
        settings_frame = ttk.LabelFrame(self, text=t("frame_settings"), padding=8)
        settings_frame.pack(fill="x", **pad)

        self.speed_var = tk.DoubleVar(value=DEFAULT_SPEED)
        self.pitch_var = tk.DoubleVar(value=DEFAULT_PITCH)
        self.volume_var = tk.DoubleVar(value=DEFAULT_VOLUME)
        self._add_slider(settings_frame, t("slider_speed"), self.speed_var, 0.5, 2.0, self._fmt_speed)
        self._add_slider(settings_frame, t("slider_pitch"), self.pitch_var, 0.5, 2.0, self._fmt_pitch)
        self._add_slider(settings_frame, t("slider_volume"), self.volume_var, 0.1, 3.0, self._fmt_volume)

        reset_row = ttk.Frame(settings_frame)
        reset_row.pack(fill="x", pady=(6, 0))
        ttk.Label(reset_row, text=t("defaults_hint"), foreground="#777777").pack(side="left")
        ttk.Button(reset_row, text=t("btn_reset"), command=self.reset_audio_settings).pack(side="right")

        # ---- ปุ่มควบคุม
        button_frame = ttk.Frame(self, padding=(10, 2))
        button_frame.pack(fill="x")
        self.preview_btn = ttk.Button(button_frame, text=t("btn_preview"), command=self.preview)
        self.preview_btn.pack(side="left")
        self.stop_btn = ttk.Button(button_frame, text=t("btn_stop"), command=stop_audio)
        self.stop_btn.pack(side="left", padx=8)
        self.export_btn = ttk.Button(button_frame, text=t("btn_export"), command=self.export)
        self.export_btn.pack(side="right")

        # ---- แผงสถานะ
        self._build_status_panel()

    # ------------------------------------------------ แผงสถานะ

    # สีของจุดสถานะ: เทา=พร้อม, ส้ม=กำลังทำงาน, น้ำเงิน=กำลังเล่น, เขียว=สำเร็จ, แดง=ผิดพลาด
    STATE_COLORS = {
        "idle": "#6b7280",
        "busy": "#d97706",
        "playing": "#2563eb",
        "ok": "#16a34a",
        "error": "#dc2626",
    }

    def _build_status_panel(self) -> None:
        panel = ttk.LabelFrame(self, text=t("frame_status"), padding=(10, 6))
        panel.pack(fill="x", side="bottom", padx=10, pady=(4, 8))

        # ---- แถวข้อความสถานะ + progress
        top = ttk.Frame(panel)
        top.pack(fill="x")
        self.state_dot = tk.Label(top, text="●", font=("Segoe UI", 14, "bold"),
                                  fg=self.STATE_COLORS["idle"])
        self.state_dot.pack(side="left")
        self.status_var = tk.StringVar(value=t("status_ready"))
        self.state_msg = tk.Label(top, textvariable=self.status_var,
                                  font=("Segoe UI", 11, "bold"), anchor="w")
        self.state_msg.pack(side="left", padx=(6, 10), fill="x", expand=True)
        self.busy_progress = ttk.Progressbar(top, mode="indeterminate", length=150)
        self.busy_progress.pack(side="right")

        # ---- ตารางข้อมูลปัจจุบัน
        grid = ttk.Frame(panel)
        grid.pack(fill="x", pady=(8, 0))
        self.info_vars = {name: tk.StringVar(value=t("result_none")) for name in (
            "model", "lang", "voice", "quality", "sr", "speakers", "text", "result",
        )}
        captions = [
            ("model", "info_model"), ("lang", "info_lang"),
            ("voice", "info_voice"), ("quality", "info_quality"),
            ("speakers", "info_speakers"), ("sr", "info_sr"),
            ("text", "info_text"), ("result", "info_result"),
        ]
        for i, (name, caption_key) in enumerate(captions):
            row, col = divmod(i, 2)
            cell = ttk.Frame(grid)
            cell.grid(row=row, column=col, sticky="w", padx=(0, 24), pady=1)
            ttk.Label(cell, text=f"{t(caption_key)}:", foreground="#555555").pack(side="left")
            ttk.Label(cell, textvariable=self.info_vars[name]).pack(side="left", padx=(4, 0))
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        self._set_status(t("status_ready"), "idle")

    def _set_status(self, message: str, kind: str = "idle") -> None:
        """ตั้งข้อความสถานะพร้อมสี (idle/busy/playing/ok/error)"""
        self.status_var.set(message)
        self.state_dot.config(fg=self.STATE_COLORS.get(kind, self.STATE_COLORS["idle"]))

    def _voice_display(self, v, variant: Optional[dict] = None) -> str:
        """ชื่อเสียงสำหรับแสดงใน GUI ตามภาษาปัจจุบัน"""
        quality = f", {v.quality}" if v.quality else ""
        if variant:
            label = t(f"variant_{variant['label']}")
            return f"{v.name} ({label}{quality})"
        gender = i18n.gender_label(v.gender)
        return f"{v.name} ({gender}{quality})"

    def _update_voice_info(self) -> None:
        """อัปเดตข้อมูลโมเดล/เสียงที่เลือกในแผงสถานะ"""
        info = self.info_vars
        voice = self._selected_voice()
        if voice is None:
            for name in ("model", "lang", "voice", "quality", "sr", "speakers"):
                info[name].set(t("result_none"))
            return
        info["model"].set(voice.key)
        info["lang"].set(voice.language)
        info["voice"].set(voice.name)
        preset = getattr(self, "_active_preset", None)
        if preset:
            info["quality"].set(tf("quality_preset", v=f"{preset:.2f}"))
        else:
            info["quality"].set(f"{i18n.gender_label(voice.gender)} · {voice.quality or t('mgr_gender_unknown')}")
        info["sr"].set(f"{voice.sample_rate:,} Hz")
        if voice.num_speakers > 1:
            names = voice.speaker_names or [tf("speaker_n", i=i) for i in range(voice.num_speakers)]
            current = self.speaker_var.get()
            label = (tf("speakers_using", n=voice.num_speakers, name=current)
                     if current in names else tf("speakers_n", n=voice.num_speakers))
            info["speakers"].set(label)
        else:
            info["speakers"].set(t("speakers_one"))

    def _add_slider(self, parent, label: str, var: tk.DoubleVar, minv: float, maxv: float, fmt) -> None:
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text=label, width=20).pack(side="left")
        value_label = ttk.Label(row, text=fmt(var.get()), width=16, foreground="#005a9e")
        value_label.pack(side="right")
        scale = ttk.Scale(row, from_=minv, to=maxv, variable=var, orient="horizontal")
        scale.pack(side="right", fill="x", expand=True, padx=(0, 10))
        var.trace_add("write", lambda *_a, v=var, l=value_label, f=fmt: l.config(text=f(v.get())))

    @staticmethod
    def _fmt_speed(v: float) -> str:
        if v == 1.0:
            return t("fmt_normal")
        return tf("fmt_faster", v=f"{v:.2f}") if v > 1 else tf("fmt_slower", v=f"{1 / v:.2f}")

    @staticmethod
    def _fmt_pitch(v: float) -> str:
        semitones = 12 * math.log2(v)
        if abs(semitones) < 0.05:
            return t("fmt_normal")
        return (tf("fmt_higher", v=f"{semitones:+.1f}") if semitones > 0
                else tf("fmt_lower", v=f"{-semitones:.1f}"))

    @staticmethod
    def _fmt_volume(v: float) -> str:
        if v == 1.0:
            return t("fmt_normal")
        return tf("fmt_percent", v=f"{v * 100:.0f}")

    # ------------------------------------------------ รายชื่อเสียง

    def refresh_voices(self, force: bool = False) -> None:
        """สแกนรายชื่อเสียงใหม่โดยพยายามคงเสียง/ผู้พูด/pitch ที่ผู้ใช้เลือกไว้"""
        voice = self._selected_voice()
        preferred_key = voice.key if voice else None
        preferred_preset = getattr(self, "_active_preset", None)
        preferred_speaker = self.speaker_var.get() if hasattr(self, "speaker_var") else ""

        if force:
            self.engine.rescan()
        voices = self.engine.voices()
        langs = self.engine.languages()
        display = {code: f"{code} ({tf('lang_suffix_voices', n=sum(1 for v in voices if v.language == code))})"
                   for code in langs}
        self.lang_combo["values"] = [display[c] for c in langs]
        self._lang_display = display
        if langs:
            current = self.lang_var.get()
            if current not in self.lang_combo["values"]:
                self.lang_combo.current(0)
            self._refresh_voice_combo(
                preferred_key=preferred_key,
                preferred_preset=preferred_preset,
                preferred_speaker=preferred_speaker,
                apply_preset=False,
            )
        else:
            self.lang_combo["values"] = []
            self.voice_combo["values"] = []
            self._voice_map = {}
            self._pitch_presets = {}
            self._active_preset = None
            self._current_voice_key = None
            self._set_status(t("status_no_models"), "error")

    def _current_gender_key(self) -> Optional[str]:
        """เพศที่กรองอยู่ เป็น key (all/male/female) หรือ None ถ้าหาไม่เจอ"""
        for key in GENDER_FILTER_KEYS:
            if t(f"filter_{key}") == self.gender_var.get():
                return key
        return "all"

    def _current_gender(self) -> Optional[str]:
        value = {"male": "male", "female": "female"}.get(self._current_gender_key())
        return value

    def _refresh_voice_combo(
        self,
        preferred_key: Optional[str] = None,
        preferred_preset: Optional[float] = None,
        preferred_speaker: str = "",
        apply_preset: bool = True,
    ) -> None:
        gender = self._current_gender()
        lang = getattr(self, "_lang_display", {})
        lang_code = next((code for code, disp in lang.items() if disp == self.lang_var.get()), None)

        # รายการเสียง = โมเดลจริง + เสียงจำลอง (variant) เช่น ไทยชายจาก pitch
        entries: list[tuple[str, object, Optional[float]]] = []
        for v in self.engine.voices():
            if lang_code and v.language != lang_code:
                continue
            if gender is None or v.gender == gender:
                entries.append((self._voice_display(v), v, None))
            for variant in VOICE_VARIANTS.get(v.key, []):
                if gender and variant["gender"] != gender:
                    continue
                entries.append((self._voice_display(v, variant), v, variant["pitch"]))

        self.voice_combo["values"] = [d for d, _v, _p in entries]
        self._voice_map = {d: v for d, v, _p in entries}
        self._pitch_presets = {d: p for d, _v, p in entries}
        if entries:
            index = 0
            if preferred_key:
                # จับคู่เสียงเดิม + preset เดิมก่อน (variant vs เสียงปกติใช้ key เดียวกัน)
                for i, (_display, v, preset) in enumerate(entries):
                    if v.key == preferred_key and preset == preferred_preset:
                        index = i
                        break
                else:
                    for i, (_display, v, _preset) in enumerate(entries):
                        if v.key == preferred_key:
                            index = i
                            break
            self.voice_combo.current(index)
            self._on_voice_changed(apply_preset=apply_preset, preferred_speaker=preferred_speaker)
        else:
            self.voice_combo.set("")
            self.speaker_combo.set("")
            self.speaker_combo["values"] = []
            self.speaker_label.pack_forget()
            self.speaker_combo.pack_forget()
            self._active_preset = None
            self._current_voice_key = None
            self._update_voice_info()
            self._cache = None

    def _selected_voice(self) -> Optional["object"]:
        return getattr(self, "_voice_map", {}).get(self.voice_var.get())

    def _on_voice_changed(self, apply_preset: bool = True, preferred_speaker: str = "") -> None:
        voice = self._selected_voice()
        if voice is None:
            return
        # เสียงจำลอง: ตั้ง pitch เริ่มต้นให้อัตโนมัติ (ผู้ใช้ปรับต่อได้)
        self._active_preset = self._pitch_presets.get(self.voice_var.get())
        if apply_preset and self._active_preset:
            self.pitch_var.set(self._active_preset)
        if voice.num_speakers > 1:
            names = voice.speaker_names or [tf("speaker_n", i=i) for i in range(voice.num_speakers)]
            self.speaker_combo["values"] = names
            if preferred_speaker in names:
                self.speaker_combo.set(preferred_speaker)
            else:
                self.speaker_combo.current(0)
            self.speaker_label.pack(side="left")
            self.speaker_combo.pack(side="left", padx=4)
        else:
            self.speaker_combo.set("")
            self.speaker_combo["values"] = []
            self.speaker_label.pack_forget()
            self.speaker_combo.pack_forget()
        self._current_voice_key = voice.key
        self._update_voice_info()
        self._cache = None

    def _selected_speaker_id(self) -> Optional[int]:
        voice = self._selected_voice()
        if voice is None or voice.num_speakers <= 1:
            return None
        names = voice.speaker_names or [tf("speaker_n", i=i) for i in range(voice.num_speakers)]
        value = self.speaker_var.get()
        return names.index(value) if value in names else 0

    # ------------------------------------------------ ค่าตั้ง (จำค่าล่าสุด / คืนค่าเริ่มต้น)

    def _apply_user_settings(self, settings: dict) -> None:
        """ตั้งค่าสไลเดอร์จาก settings.json + ผูกการบันทึกอัตโนมัติ"""
        self._settings_save_job: Optional[str] = None
        self.speed_var.set(settings["speed"])
        self.pitch_var.set(settings["pitch"])
        self.volume_var.set(settings["volume"])
        self._attach_settings_traces()

    def _attach_settings_traces(self) -> None:
        """ผูก trace บันทึกค่าอัตโนมัติ (เรียกซ้าได้หลังสร้าง UI ใหม่ เช่น ตอนสลับภาษา)"""
        for var in (self.speed_var, self.pitch_var, self.volume_var):
            var.trace_add("write", self._schedule_settings_save)

    def _schedule_settings_save(self, *_args) -> None:
        if self._settings_save_job:
            self.after_cancel(self._settings_save_job)
        self._settings_save_job = self.after(800, self._save_settings_now)

    def _save_settings_now(self) -> None:
        self._settings_save_job = None
        save_settings(self.speed_var.get(), self.pitch_var.get(), self.volume_var.get(), self.lang)

    def reset_audio_settings(self) -> None:
        """คืนค่าความเร็ว/ระดับเสียง/ความดัง กลับค่าเริ่มต้น"""
        self.speed_var.set(DEFAULT_SPEED)
        self.volume_var.set(DEFAULT_VOLUME)
        preset = getattr(self, "_active_preset", None)
        self.pitch_var.set(preset if preset else DEFAULT_PITCH)
        if preset:
            self._set_status(tf("status_reset_preset", v=f"{preset:.2f}"), "ok")
        else:
            self._set_status(t("status_reset"), "ok")

    def _on_close(self) -> None:
        """ปิดโปรแกรม: บันทึกค่าตั้ง + ปิดหน้าต่างย่อยที่ค้างอยู่"""
        self._save_settings_now()
        for child in self.winfo_children():
            if isinstance(child, tk.Toplevel) and hasattr(child, "shutdown"):
                child.shutdown()
        log.info("ปิดโปรแกรม voice-toner")
        self.destroy()

    def _report_callback_exception(self, exc, val, tb) -> None:
        """ดัก exception ที่หลุดจาก Tk callback ไม่ให้โปรแกรมเงียบ/ค้าง"""
        log.exception("Unhandled UI exception", exc_info=(exc, val, tb))
        try:
            messagebox.showerror(
                t("dlg_error_title"),
                tf("dlg_internal", msg=val),
                parent=self,
            )
        except Exception:  # noqa: BLE001 — อย่าให้การรายงาน error ทำให้พังซ้ำ
            pass

    # ------------------------------------------------ การทำงานหลัก

    def _on_text_modified(self, _event=None) -> None:
        """ตั้งธงให้ poll อัปเดตจำนวนตัวอักษรเฉพาะเมื่อข้อความเปลี่ยน"""
        try:
            if self.text_box.edit_modified():
                self._text_dirty = True
                self.text_box.edit_modified(False)
        except tk.TclError:
            pass

    def _current_text(self) -> str:
        return self.text_box.get("1.0", "end-1c").strip()

    def _fingerprint(self, text: str, voice_key: str) -> str:
        raw = "|".join([
            text, voice_key, str(self._selected_speaker_id()),
            f"{self.speed_var.get():.3f}", f"{self.pitch_var.get():.3f}", f"{self.volume_var.get():.3f}",
        ])
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def _set_busy(
        self,
        busy: bool,
        message: str = "",
        kind: Optional[str] = None,
        preserve_timer: bool = False,
    ) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.preview_btn.config(state=state)
        self.export_btn.config(state=state)
        if busy:
            if not preserve_timer or self._busy_t0 is None:
                self._busy_t0 = time.perf_counter()
            self._phase_msg = message or t("status_working")
            self._set_status(self._phase_msg, kind or "busy")
            self.busy_progress.start(12)
        else:
            self._busy_t0 = None
            self.busy_progress.stop()
            if message:
                self._set_status(message, kind or "idle")

    def _synthesize_async(self, on_done) -> None:
        """สังเคราะห์ในเธรดแยก แล้วส่งผลลัพธ์กลับเข้า UI thread"""
        if self.busy:
            return  # กันกดซ้ำระหว่างงานเดิมยังไม่จบ
        text = self._current_text()
        voice = self._selected_voice()
        if not voice:
            messagebox.showwarning(t("dlg_no_voice_title"), t("dlg_no_voice"))
            return
        if not text:
            messagebox.showwarning(t("dlg_no_text_title"), t("dlg_no_text"))
            return

        params = (text, voice.key, self._selected_speaker_id(),
                  self.speed_var.get(), self.pitch_var.get(), self.volume_var.get())
        fingerprint = self._fingerprint(text, voice.key)

        # ใช้ผลลัพธ์ที่สังเคราะห์ไว้แล้ว ถ้าข้อความ/การตั้งค่าไม่เปลี่ยน (แคช)
        if self._cache and self._cache[0] == fingerprint:
            _, audio, sr, _synth_elapsed = self._cache
            self.info_vars["result"].set(tf("result_cache", d=f"{len(audio) / sr:.1f}"))
            if on_done == "play":
                self._start_playback(audio, sr)
            else:
                self._save_export(audio, sr)
            return

        self._job_id += 1
        job_id = self._job_id

        def worker():
            try:
                t0 = time.perf_counter()
                audio, sr = self.engine.synthesize(
                    text, voice.key,
                    speaker_id=params[2], speed=params[3], pitch=params[4], volume=params[5],
                    status_cb=lambda phase: self.ui_queue.put(("phase", job_id, phase)),
                )
                elapsed = time.perf_counter() - t0
                self.ui_queue.put(("done", job_id, fingerprint, audio, sr, elapsed))
            except TtsError as exc:
                self.ui_queue.put(("error", job_id, str(exc)))
            except Exception as exc:  # noqa: BLE001
                log.exception("สังเคราะห์เสียงล้มเหลวโดยไม่คาดคิด")
                self.ui_queue.put(("error", job_id, tf("dlg_unexpected", msg=exc)))

        self._set_busy(True, t("status_preparing"))
        self._pending_on_done = on_done
        threading.Thread(target=worker, daemon=True).start()

    def preview(self) -> None:
        self._synthesize_async(on_done="play")

    def export(self) -> None:
        self._synthesize_async(on_done="export")

    # ------------------------------------------------ วงจรข้อความจากเธรด

    def _phase_message(self, phase: str) -> str:
        return {
            "load": t("phase_load"),
            "synthesize": t("phase_synthesize"),
            "postprocess": t("phase_postprocess"),
        }.get(phase, t("status_working"))

    def _start_playback(self, audio: np.ndarray, sample_rate: int) -> None:
        """เล่นเสียงและติดตามสถานะจนเล่นจบ (ผ่าน token กัน event เก่า)"""
        self._play_token += 1
        token = self._play_token
        play_obj = play_audio(audio, sample_rate)
        self._set_status(t("status_playing"), "playing")

        def waiter():
            try:
                if play_obj is not None:
                    play_obj.wait()
            except Exception:  # noqa: BLE001 — เช่น ถูกหยุดกลางคัน
                pass
            self.ui_queue.put(("playdone", token))

        threading.Thread(target=waiter, daemon=True).start()

    def poll(self) -> None:
        try:
            while True:
                msg = self.ui_queue.get_nowait()
                kind = msg[0]
                if kind == "phase":
                    if msg[1] == self._job_id:
                        self._phase_msg = self._phase_message(msg[2])
                elif kind == "done":
                    _kind, job_id, fingerprint, audio, sr, elapsed = msg
                    if job_id != self._job_id:
                        continue  # ผลลัพธ์จากงานเก่า — ไม่ต้องนำมาแสดง
                    self._cache = (fingerprint, audio, sr, elapsed)
                    self.info_vars["result"].set(
                        tf("result_audio", d=f"{len(audio) / sr:.1f}", t=f"{elapsed:.1f}"))
                    self._set_busy(False, t("status_ready"))
                    action = self._pending_on_done
                    self._pending_on_done = None
                    if action == "play":
                        self._start_playback(audio, sr)
                    else:
                        self._save_export(audio, sr)
                elif kind == "error":
                    _kind, job_id, message = msg
                    if job_id != self._job_id:
                        continue
                    self._pending_on_done = None
                    self._set_busy(False, tf("error_prefix", msg=message), kind="error")
                    self.info_vars["result"].set(t("result_none"))
                    messagebox.showerror(t("dlg_error_title"), message)
                elif kind == "export_done":
                    _kind, path_str, size_mb = msg
                    saved = Path(path_str)
                    self.info_vars["result"].set(tf("result_saved", name=saved.name, size=f"{size_mb:.2f}"))
                    self._set_busy(False, tf("status_saved", path=str(saved)), kind="ok")
                    if messagebox.askyesno(t("dlg_export_ok_title"), tf("dlg_export_ok", path=str(saved))):
                        self._open_folder(saved.parent)
                elif kind == "export_error":
                    self._set_busy(False, tf("error_prefix", msg=msg[1]), kind="error")
                    messagebox.showerror(t("dlg_save_fail_title"), msg[1])
                elif kind == "playdone":
                    if msg[1] == self._play_token and not self.busy:
                        self._set_status(t("status_ready"), "idle")
        except queue.Empty:
            pass
        # ระหว่าง busy แสดงเวลาที่ผ่านไปแบบเรียลไทม์
        if self.busy and self._busy_t0 is not None:
            elapsed = tf("seconds", v=f"{time.perf_counter() - self._busy_t0:.1f}")
            self._set_status(f"{self._phase_msg} ({elapsed})", "busy")
        # นับตัวอักษรเฉพาะเมื่อข้อความเปลี่ยน (ไม่ต้องอ่านทั้งกล่องทุก 150 ms)
        if getattr(self, "_text_dirty", False):
            n = len(self.text_box.get("1.0", "end-1c"))
            self.info_vars["text"].set(tf("chars", n=f"{n:,}"))
            self._text_dirty = False
        try:
            alive = self.winfo_exists()
        except tk.TclError:
            return  # หน้าต่างถูกปิดแล้ว — หยุดวงจร poll
        if alive:
            self.after(150, self.poll)

    def _save_export(self, audio: np.ndarray, sample_rate: int) -> None:
        voice = self._selected_voice()
        default_name = f"{voice.key if voice else 'speech'}.wav"
        path = filedialog.asksaveasfilename(
            parent=self, title=t("dlg_save_title"),
            initialdir=str(OUTPUT_DIR), initialfile=default_name,
            defaultextension=".wav",
            filetypes=[(t("ft_wav"), "*.wav"), (t("ft_mp3"), "*.mp3"), (t("ft_all"), "*.*")],
        )
        if not path:
            self._set_status(t("status_save_cancelled"), "idle")
            return
        self._set_busy(True, tf("status_saving", name=os.path.basename(path)))

        def worker():
            try:
                saved = export_audio(path, audio, sample_rate)
                size_mb = saved.stat().st_size / 1e6
                self.ui_queue.put(("export_done", str(saved), size_mb))
            except TtsError as exc:
                self.ui_queue.put(("export_error", str(exc)))
            except OSError as exc:
                self.ui_queue.put(("export_error", tf("dlg_save_fail_io", msg=exc)))
            except Exception as exc:  # noqa: BLE001
                log.exception("ส่งออกไฟล์เสียงล้มเหลว")
                self.ui_queue.put(("export_error", tf("dlg_unexpected", msg=exc)))

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------ อื่นๆ

    def _welcome_without_models(self) -> None:
        self._set_status(t("status_no_models_short"), "error")
        if messagebox.askyesno(t("dlg_welcome_title"), t("dlg_welcome")):
            self.open_model_manager(auto_starter=True)

    def open_model_manager(self, auto_starter: bool = False) -> None:
        ModelManagerDialog(self, auto_starter=auto_starter)

    def add_model_files(self) -> None:
        """เพิ่มโมเดลเสียงจากไฟล์ .onnx ที่มีอยู่แล้วบนเครื่อง (คัดลอกเข้า models/)"""
        files = filedialog.askopenfilenames(
            parent=self, title=t("add_dialog_title"),
            filetypes=[(t("ft_onnx"), "*.onnx"), (t("ft_all"), "*.*")],
        )
        if not files:
            return
        added, skipped, failed = [], [], []
        for f in files:
            src = Path(f)
            src_json = src.with_suffix(".onnx.json")
            dest = MODELS_DIR / src.name
            dest_json = MODELS_DIR / src_json.name
            if src.resolve() == dest.resolve():
                skipped.append(tf("add_already", name=src.name))
                continue
            if not src_json.exists():
                skipped.append(tf("add_no_json", name=src.name, json=src_json.name))
                continue
            try:
                shutil.copy2(src, dest)
                shutil.copy2(src_json, dest_json)
                added.append(src.name)
            except OSError as exc:
                log.exception("คัดลอกโมเดล %s ไม่สำเร็จ", src.name)
                failed.append(f"{src.name}: {exc}")

        summary = ""
        if added:
            self.refresh_voices(force=True)
            summary += tf("add_summary", n=len(added), list="\n".join(added))
        if skipped:
            summary += ("\n\n" if summary else "") + tf("add_skipped", n=len(skipped), list="\n".join(skipped))
        if failed:
            summary += ("\n\n" if summary else "") + tf("add_failed", n=len(failed), list="\n".join(failed))
        messagebox.showinfo(t("add_result_title"), summary or t("add_none"))

    @staticmethod
    def _open_folder(path) -> None:
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            log.warning("สร้าง/เปิดโฟลเดอร์ %s ไม่ได้: %s", path, exc)
        try:
            if sys.platform == "win32":
                os.startfile(path)  # Windows
            elif sys.platform == "darwin":
                os.system(f'open "{path}"')
            else:
                os.system(f'xdg-open "{path}" &')
        except OSError as exc:
            log.warning("เปิดโฟลเดอร์ %s ไม่ได้: %s", path, exc)

    def _about(self) -> None:
        messagebox.showinfo(
            t("dlg_about_title"),
            tf(
                "dlg_about",
                version=__version__,
                mode=t(f"mode_{paths.APP_MODE}"),
                data=str(paths.APP_DATA_DIR),
                models=str(MODELS_DIR),
                bundled=str(paths.BUNDLED_MODELS_DIR),
                log=str(paths.LOG_DIR),
            ),
        )


def _run_smoke_check() -> int:
    """ทดสอบเทคนิคแบบไม่เปิดหน้าต่าง (ใช้ตรวจไฟล์ .exe หลัง build)

    สแกนโมเดล → สังเคราะห์ข้อความสั้น → เขียนผลลง smoke_result.json ข้างโปรแกรม
    คืน exit code 0 = ผ่าน, 1 = ไม่ผ่าน
    """
    import json

    result: dict = {
        "ok": False,
        "version": __version__,
        "mode": paths.APP_MODE,
        "voices": 0,
        "synthesized_sec": None,
        "errors": [],
    }
    try:
        engine = PiperTTS()
        result["voices"] = len(engine.voices())
        if not engine.voices():
            result["errors"].append("no voice models found")
        else:
            voice = engine.voices()[0]
            text = "ทดสอบ" if voice.language == "th_TH" else "Hello test"
            audio, sr = engine.synthesize(text, voice.key)
            result["synthesized_sec"] = round(len(audio) / sr, 2)
        result["ok"] = bool(engine.voices()) and bool(result["synthesized_sec"])
    except Exception as exc:  # noqa: BLE001 — รวบรวม error เพื่อรายงานในไฟล์ผล
        log.exception("smoke check ล้มเหลว")
        result["errors"].append(str(exc))
    payload = json.dumps(result, indent=1, ensure_ascii=False)
    for target in (paths.BASE_DIR / "smoke_result.json", paths.APP_DATA_DIR / "smoke_result.json"):
        try:
            target.write_text(payload, encoding="utf-8")
            break
        except OSError:
            continue
    if sys.stdout is not None:
        print(payload)
    return 0 if result["ok"] else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="voice-toner — Offline TTS")
    parser.add_argument("--smoke", action="store_true",
                        help="รันการทดสอบเทคนิคแบบไม่เปิดหน้าต่าง (สำหรับตรวจ .exe)")
    args = parser.parse_args()

    logging_config.setup_logging()
    try:
        paths.ensure_dirs()
    except OSError as exc:
        log.exception("เตรียมโฟลเดอร์ข้อมูลไม่สำเร็จ")
        if not args.smoke:
            try:
                messagebox.showerror(
                    t("dlg_error_title"),
                    tf("dlg_data_dir_error", path=str(paths.APP_DATA_DIR), msg=exc),
                )
            except Exception:  # noqa: BLE001
                pass
        raise SystemExit(1) from exc

    logging_config.log_startup(__version__)
    if args.smoke:
        raise SystemExit(_run_smoke_check())
    try:
        App().mainloop()
    except Exception:  # noqa: BLE001 — บันทึก stack trace ก่อนจบ
        log.exception("โปรแกรมหยุดทำงานผิดปกติ")
        raise


if __name__ == "__main__":
    main()
