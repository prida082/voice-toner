#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""i18n — ข้อความ UI 2 ภาษา (ไทย/อังกฤษ) สำหรับ voice-toner

ใช้งาน:
    import i18n
    i18n.set_language("en")
    i18n.t("btn_preview")                 # ข้อความธรรมดา
    i18n.tf("chars", n="1,234")           # ข้อความที่มีตัวแปร {n}

โครงสร้าง STRINGS: key → (ภาษาไทย, อังกฤษ)
"""

from __future__ import annotations

_LANG = "th"

LANGUAGES = ("th", "en")  # ภาษาที่รองรับ


def set_language(lang: str) -> None:
    global _LANG
    _LANG = lang if lang in LANGUAGES else "th"


def get_language() -> str:
    return _LANG


def t(key: str) -> str:
    """คืนข้อความตามภาษาปัจจุบัน"""
    entry = STRINGS.get(key)
    if entry is None:
        return key  # กันลืมใส่ key — แสดงชื่อ key แทนการพัง
    return entry[0] if _LANG == "th" else entry[1]


def tf(key: str, **kwargs) -> str:
    """เหมือน t() แต่เติมตัวแปรใน placeholder เช่น {n}"""
    return t(key).format(**kwargs)


def gender_label(gender) -> str:
    """ชื่อเพศของเสียงตามภาษาปัจจุบัน (male/female/None)"""
    labels = {
        "th": {"male": "ชาย", "female": "หญิง", None: "ไม่ระบุ"},
        "en": {"male": "Male", "female": "Female", None: "N/A"},
    }
    return labels[_LANG].get(gender, labels[_LANG][None])


STRINGS = {
    # ------------------------------------------------ หน้าต่างหลัก
    "app_title": ("voice-toner — Offline TTS", "voice-toner — Offline TTS"),
    "menu_models": ("โมเดลเสียง", "Voices"),
    "menu_manage": ("จัดการโมเดลเสียง (ดาวน์โหลด)…", "Manage voices (download)…"),
    "menu_starter": ("ติดตั้งแพ็กเสียงพื้นฐาน (2 ชาย-2 หญิง)", "Install starter pack (2 male / 2 female)"),
    "menu_add_files": ("เพิ่มโมเดลจากไฟล์…", "Add models from files…"),
    "menu_refresh": ("รีเฟรชรายชื่อเสียง", "Refresh voice list"),
    "menu_open_models": ("เปิดโฟลเดอร์ models/", "Open models/ folder"),
    "menu_open_bundled_models": ("เปิดโฟลเดอร์โมเดลที่มากับโปรแกรม", "Open bundled models folder"),
    "menu_open_output": ("เปิดโฟลเดอร์ output/", "Open output/ folder"),
    "menu_help": ("ช่วยเหลือ", "Help"),
    "menu_open_data": ("เปิดโฟลเดอร์ข้อมูลผู้ใช้", "Open data folder"),
    "menu_open_log": ("เปิดโฟลเดอร์ log", "Open log folder"),
    "menu_about": ("เกี่ยวกับโปรแกรม…", "About…"),
    "menu_language": ("🌐 ภาษา / Language", "🌐 ภาษา / Language"),
    "frame_voice": ("เลือกเสียง", "Select voice"),
    "label_language": ("ภาษา:", "Language:"),
    "label_gender": ("เพศ:", "Gender:"),
    "label_voice": ("เสียง:", "Voice:"),
    "label_speaker": ("ผู้พูด:", "Speaker:"),
    "filter_all": ("ทั้งหมด", "All"),
    "filter_male": ("เสียงชาย", "Male voices"),
    "filter_female": ("เสียงหญิง", "Female voices"),
    "lang_suffix_voices": ("{n} เสียง", "{n} voices"),
    "frame_text": ("ข้อความที่ต้องการแปลงเป็นเสียง", "Text to convert"),
    "default_text": ("สวัสดีครับ นี่คือเสียงสังเคราะห์ที่สร้างบนเครื่องของคุณ โดยไม่ต้องเชื่อมต่ออินเทอร์เน็ต",
                     "Hello! This speech is generated entirely on your machine, with no internet connection."),
    "frame_settings": ("ปรับแต่งเสียง", "Audio settings"),
    "slider_speed": ("ความเร็ว (Speed)", "Speed"),
    "slider_pitch": ("ระดับเสียง (Pitch)", "Pitch"),
    "slider_volume": ("ความดัง (Volume)", "Volume"),
    "defaults_hint": ("ค่าเริ่มต้น: ปกติทั้งหมด (เสียงจำลอง pitch ตามที่ระบบตั้งให้)",
                      "Defaults: all normal (simulated voices keep their preset pitch)"),
    "btn_reset": ("↺ คืนค่าเริ่มต้น", "↺ Reset to defaults"),
    "btn_preview": ("▶  ทดลองฟัง (Preview)", "▶  Preview"),
    "btn_stop": ("■  หยุดเสียง", "■  Stop"),
    "btn_export": ("💾  ส่งออกไฟล์เสียง (Export)…", "💾  Export audio…"),
    "frame_status": ("สถานะการทำงาน", "Status"),
    "info_model": ("โมเดล", "Model"),
    "info_lang": ("ภาษา", "Language"),
    "info_voice": ("เสียง", "Voice"),
    "info_quality": ("เพศ / คุณภาพ", "Gender / quality"),
    "info_speakers": ("ผู้พูด", "Speakers"),
    "info_sr": ("อัตราตัวอย่าง", "Sample rate"),
    "info_text": ("ข้อความ", "Text"),
    "info_result": ("ผลลัพธ์ล่าสุด", "Last result"),
    # ------------------------------------------------ รูปแบบตัวเลข
    "fmt_normal": ("ปกติ", "Normal"),
    "fmt_faster": ("เร็วขึ้น {v}×", "{v}× faster"),
    "fmt_slower": ("ช้าลง {v}×", "{v}× slower"),
    "fmt_higher": ("สูงขึ้น {v} เซมิโทน", "{v} semitones up"),
    "fmt_lower": ("ต่ำลง {v} เซมิโทน", "{v} semitones down"),
    "fmt_percent": ("{v}%", "{v}%"),
    "chars": ("{n} ตัวอักษร", "{n} characters"),
    "speakers_one": ("1 คน", "1 speaker"),
    "speakers_n": ("{n} คน", "{n} speakers"),
    "speakers_using": ("{n} คน (ใช้: {name})", "{n} (using: {name})"),
    "speaker_n": ("ผู้พูด {i}", "Speaker {i}"),
    # ------------------------------------------------ สถานะ
    "status_ready": ("พร้อมใช้งาน", "Ready"),
    "status_no_models": ("ยังไม่มีโมเดลเสียง — เปิดเมนู 'โมเดลเสียง → จัดการโมเดลเสียง…' เพื่อดาวน์โหลด",
                         "No voice models — open 'Voices → Manage voices…' to download"),
    "status_no_models_short": ("ยังไม่มีโมเดลเสียงในโฟลเดอร์ models/", "No voice models in the models/ folder"),
    "status_preparing": ("กำลังเตรียมโมเดล…", "Preparing model…"),
    "status_working": ("กำลังทำงาน…", "Working…"),
    "phase_load": ("กำลังโหลดโมเดล…", "Loading model…"),
    "phase_synthesize": ("กำลังสังเคราะห์เสียง…", "Synthesizing…"),
    "phase_postprocess": ("กำลังปรับ pitch เสียง…", "Adjusting pitch…"),
    "status_playing": ("กำลังเล่นเสียง… (กด 'หยุดเสียง' เพื่อหยุด)", "Playing… (press Stop to stop)"),
    "status_saving": ("กำลังบันทึกไฟล์ {name}…", "Saving {name}…"),
    "status_saved": ("บันทึกไฟล์เสร็จสิ้น: {path}", "Saved: {path}"),
    "status_save_cancelled": ("ยกเลิกการบันทึก", "Save cancelled"),
    "status_reset": ("คืนค่าเสียงกลับค่าเริ่มต้นแล้ว", "Audio settings reset to defaults"),
    "status_reset_preset": ("คืนค่าเสียงกลับค่าเริ่มต้นแล้ว (pitch ค่าเริ่มต้นของเสียงจำลอง = {v})",
                            "Reset to defaults (simulated voice default pitch = {v})"),
    "error_prefix": ("ผิดพลาด: {msg}", "Error: {msg}"),
    "seconds": ("{v} วินาที", "{v} s"),
    "result_audio": ("เสียง {d} วินาที · สังเคราะห์ใช้เวลา {t} วินาที",
                     "Audio {d} s · synthesized in {t} s"),
    "result_cache": ("เสียง {d} วินาที (จากแคช ไม่ต้องสังเคราะห์ใหม่)",
                     "Audio {d} s (from cache, no re-synthesis)"),
    "result_saved": ("บันทึกแล้ว: {name} ({size} MB)", "Saved: {name} ({size} MB)"),
    # ------------------------------------------------ กล่องโต้ตอบทั่วไป
    "dlg_error_title": ("ผิดพลาด", "Error"),
    "dlg_no_voice_title": ("ยังไม่มีเสียง", "No voice"),
    "dlg_no_voice": ("กรุณาเลือกเสียงก่อน (ดาวน์โหลดโมเดลได้จากเมนู 'โมเดลเสียง')",
                     "Please select a voice first (download models from the 'Voices' menu)"),
    "dlg_no_text_title": ("ยังไม่มีข้อความ", "No text"),
    "dlg_no_text": ("กรุณาพิมพ์ข้อความที่ต้องการแปลงเป็นเสียง",
                    "Please type the text you want to convert"),
    "dlg_unexpected": ("เกิดข้อผิดพลาดที่ไม่คาดคิด: {msg}", "Unexpected error: {msg}"),
    "dlg_save_title": ("บันทึกไฟล์เสียง", "Save audio file"),
    "ft_wav": ("ไฟล์ WAV", "WAV files"),
    "ft_mp3": ("ไฟล์ MP3", "MP3 files"),
    "ft_all": ("ทุกไฟล์", "All files"),
    "ft_onnx": ("โมเดลเสียง Piper", "Piper voice models"),
    "dlg_save_fail_title": ("บันทึกไม่สำเร็จ", "Save failed"),
    "dlg_save_fail_io": ("เขียนไฟล์ไม่ได้: {msg}", "Cannot write file: {msg}"),
    "dlg_export_ok_title": ("ส่งออกสำเร็จ", "Export complete"),
    "dlg_export_ok": ("บันทึกที่:\n{path}\n\nเปิดโฟลเดอร์ที่บันทึกเลยไหม?",
                      "Saved to:\n{path}\n\nOpen the folder now?"),
    "dlg_welcome_title": ("ยังไม่มีโมเดลเสียง", "No voice models"),
    "dlg_welcome": ("โปรแกรมต้องมีโมเดลเสียงในโฟลเดอร์ models/ จึงจะสร้างเสียงได้\n\n"
                    "ต้องการติดตั้ง 'แพ็กเสียงพื้นฐาน' เดี๋ยวนี้ไหม?\n"
                    "(4 เสียง: ไทย-หญิง, อังกฤษ ชาย-หญิง, ญี่ปุ่น-ชาย ~270 MB)\n\n"
                    "หรือกด 'ไม่ใช่' เพื่อเลือกเสียงเองภายหลัง / เพิ่มไฟล์ .onnx เอง",
                    "The app needs voice models in the models/ folder to generate speech.\n\n"
                    "Install the 'starter pack' now?\n"
                    "(4 voices: Thai female, English male & female, Japanese male ~270 MB)\n\n"
                    "Or click 'No' to pick voices later / add your own .onnx files."),
    "dlg_about_title": ("เกี่ยวกับ voice-toner", "About voice-toner"),
    "dlg_about": ("voice-toner {version} — Offline Multi-Language TTS\n"
                  "โหมด: {mode}\n\n"
                  "แปลงข้อความเป็นเสียงพูดทั้งหมดบนเครื่องของคุณ (ออฟไลน์ 100%)\n"
                  "ใช้เอนจิน Piper TTS (ONNX) · หน้าจอ Tkinter · เข้ารหัส MP3 ด้วย LAME\n\n"
                  "โฟลเดอร์ข้อมูล: {data}\n"
                  "โมเดลผู้ใช้: {models}\n"
                  "โมเดลที่มากับโปรแกรม: {bundled}\n"
                  "Log: {log}\n\n"
                  "โมเดลเสียงมีลิขสิทธิ์ตามที่ผู้ฝึกแต่ละโมเดลกำหนด ตรวจดูได้จากไฟล์ MODEL_CARD",
                  "voice-toner {version} — Offline Multi-Language TTS\n"
                  "Mode: {mode}\n\n"
                  "Converts text to speech entirely on your machine (100% offline).\n"
                  "Engine: Piper TTS (ONNX) · UI: Tkinter · MP3 encoding: LAME\n\n"
                  "Data folder: {data}\n"
                  "User models: {models}\n"
                  "Bundled models: {bundled}\n"
                  "Log: {log}\n\n"
                  "Each voice model has its own license — see its MODEL_CARD file."),
    "mode_source": ("ซอร์สโค้ด (พัฒนา)", "Source (development)"),
    "mode_portable": ("พกพา", "Portable"),
    "mode_installed": ("ติดตั้งในเครื่อง", "Installed"),
    "dlg_internal": ("เกิดข้อผิดพลาดภายในโปรแกรม:\n{msg}\n\nดูรายละเอียดได้ในโฟลเดอร์ log",
                     "An internal error occurred:\n{msg}\n\nSee the log folder for details."),
    "dlg_data_dir_error": ("สร้างโฟลเดอร์ข้อมูลไม่สำเร็จ:\n{path}\n\n{msg}",
                           "Cannot create the data folder:\n{path}\n\n{msg}"),
    # ------------------------------------------------ เพิ่มโมเดลจากไฟล์
    "add_dialog_title": ("เลือกไฟล์โมเดลเสียง (.onnx)", "Select voice model files (.onnx)"),
    "add_result_title": ("เพิ่มโมเดลจากไฟล์", "Add models from files"),
    "add_already": ("{name} (อยู่ใน models/ แล้ว)", "{name} (already in models/)"),
    "add_no_json": ("{name} (ไม่พบไฟล์คู่ {json})", "{name} (missing companion file {json})"),
    "add_summary": ("เพิ่มแล้ว {n} โมเดล:\n{list}", "Added {n} model(s):\n{list}"),
    "add_skipped": ("ข้าม {n} รายการ:\n{list}", "Skipped {n} item(s):\n{list}"),
    "add_failed": ("คัดลอกไม่สำเร็จ {n} รายการ:\n{list}", "Failed to copy {n} item(s):\n{list}"),
    "add_none": ("ไม่มีรายการใดถูกเพิ่ม", "Nothing was added"),
    # ------------------------------------------------ เสียงจำลอง / ข้อมูลเสียง
    "variant_male_sim": ("ชาย·จำลอง", "Male sim"),
    "quality_preset": ("ชาย (จำลอง · pitch {v})", "Male (simulated · pitch {v})"),
    # ------------------------------------------------ หน้าจัดการโมเดล
    "mgr_title": ("จัดการโมเดลเสียง (ดาวน์โหลดจากแคตตาล็อก Piper)",
                  "Manage voices (download from the Piper catalog)"),
    "mgr_search": ("ค้นหา:", "Search:"),
    "mgr_gender_any": ("ทั้งหมด", "All"),
    "mgr_gender_male": ("ชาย", "Male"),
    "mgr_gender_female": ("หญิง", "Female"),
    "mgr_gender_unknown": ("ไม่ระบุ", "Unspecified"),
    "mgr_header_key": ("ชื่อเสียง", "Voice"),
    "mgr_header_lang": ("ภาษา", "Language"),
    "mgr_header_gender": ("เพศ", "Gender"),
    "mgr_header_quality": ("คุณภาพ", "Quality"),
    "mgr_header_size": ("ขนาด", "Size"),
    "mgr_header_status": ("สถานะ", "Status"),
    "row_installed": ("ติดตั้งแล้ว", "Installed"),
    "row_bundled": ("มากับโปรแกรม", "Bundled"),
    "row_queued": ("รอดาวน์โหลด", "Queued"),
    "row_not_installed": ("ยังไม่ติดตั้ง", "Not installed"),
    "mgr_btn_download": ("ดาวน์โหลดที่เลือก", "Download selected"),
    "mgr_btn_starter": ("⭐ แพ็กพื้นฐาน (2 ชาย-2 หญิง)", "⭐ Starter pack (2M / 2F)"),
    "mgr_btn_cancel": ("✕ ยกเลิก", "✕ Cancel"),
    "mgr_btn_delete": ("🗑 ลบโมเดลที่เลือก", "🗑 Delete selected"),
    "mgr_btn_verify": ("🔎 ตรวจสอบไฟล์", "🔎 Verify files"),
    "mgr_ctx_delete": ("🗑 ลบโมเดลนี้", "🗑 Delete this model"),
    "mgr_cancelling": ("กำลังยกเลิกการดาวน์โหลด…", "Cancelling download…"),
    "mgr_cancelled": ("ยกเลิกการดาวน์โหลดแล้ว", "Download cancelled"),
    "mgr_verifying": ("กำลังตรวจสอบไฟล์ {n} รายการ…", "Verifying {n} file(s)…"),
    "mgr_verify_title": ("ตรวจสอบโมเดลเสียง", "Verify voice models"),
    "mgr_verify_ok": ("✓ ผ่านการตรวจสอบ {n} รายการ", "{n} model(s) passed verification"),
    "mgr_verify_bad": ("✗ ไม่ผ่าน {n} รายการ", "{n} model(s) failed verification"),
    "mgr_verify_none_title": ("ยังไม่ได้เลือก", "Nothing selected"),
    "mgr_verify_none": ("เลือกแถวโมเดลที่ติดตั้งแล้วก่อนกดตรวจสอบ",
                        "Select an installed model row before verifying"),
    "mgr_verify_repair_title": ("ซ่อมแซมไฟล์", "Repair files"),
    "mgr_verify_repair": ("ดาวน์โหลดใหม่สำหรับโมเดลที่เสียหาย:\n{list}\n\nดำเนินการต่อ?",
                          "Re-download the damaged model(s)?\n{list}\n\nContinue?"),
    "mgr_delete_bundled_title": ("โมเดลที่มากับโปรแกรม", "Bundled models"),
    "mgr_delete_bundled": ("โมเดลเหล่านี้ติดตั้งมากับโปรแกรมและลบไม่ได้:\n{list}\n\n"
                           "หากต้องการแทนที่ ให้ใช้เมนู 'เพิ่มโมเดลจากไฟล์…' เลือกไฟล์ชื่อเดียวกัน "
                           "(จะถูกเก็บในโฟลเดอร์ข้อมูลผู้ใช้และใช้แทนโมเดลที่มากับโปรแกรม)",
                           "These models ship with the app and cannot be deleted:\n{list}\n\n"
                           "To override one, use 'Add models from files…' with a file of the same name "
                           "(it will be stored in your user data folder and take precedence)."),
    "mgr_close_downloading_title": ("กำลังดาวน์โหลดอยู่", "Download in progress"),
    "mgr_close_downloading": ("กำลังดาวน์โหลดโมเดลอยู่ ต้องการยกเลิกและปิดหน้าต่างนี้หรือไม่?",
                              "A download is still running. Cancel it and close this window?"),
    "mgr_loading_catalog": ("กำลังโหลดแคตตาล็อกเสียง…", "Loading voice catalog…"),
    "mgr_catalog_fail": ("โหลดแคตตาล็อกไม่สำเร็จ (ต้องมีอินเทอร์เน็ต)",
                         "Failed to load the catalog (internet required)"),
    "mgr_catalog_fail_title": ("โหลดแคตตาล็อกไม่สำเร็จ", "Catalog load failed"),
    "mgr_showing": ("แสดง {n} เสียง · ติ๊กเลือกไว้ {q} รายการ",
                    "Showing {n} voices · {q} ticked for download"),
    "mgr_downloading": ("กำลังดาวน์โหลด {n} เสียง…", "Downloading {n} voice(s)…"),
    "mgr_done_item": ("✓ {key} ติดตั้งเรียบร้อย", "✓ {key} installed"),
    "mgr_downloaded_title": ("เสร็จสิ้น", "Done"),
    "mgr_downloaded": ("ดาวน์โหลด {key} สำเร็จ", "Downloaded {key}"),
    "mgr_fail_title": ("ดาวน์โหลดไม่สำเร็จ", "Download failed"),
    "mgr_no_selection_title": ("ยังไม่มีรายการ", "Nothing selected"),
    "mgr_no_selection": ("ติ๊ก ☐ หน้าเสียงที่ต้องการดาวน์โหลด หรือคลิกเลือกแถวก่อนกดปุ่ม",
                         "Tick ☐ next to the voices you want, or select rows first"),
    "mgr_starter_complete_title": ("แพ็กเสียงพื้นฐานครบแล้ว", "Starter pack complete"),
    "mgr_starter_complete": ("เสียงพื้นฐานติดตั้งครบทุกเสียงแล้ว:\n{list}",
                             "All starter voices are installed:\n{list}"),
    "mgr_delete_none_title": ("ยังไม่ได้เลือก", "Nothing selected"),
    "mgr_delete_none": ("คลิกเลือกแถวของโมเดลที่ติดตั้งแล้ว (☑ เขียว) ก่อนกดลบ",
                        "Select an installed model row (green ☑) before deleting"),
    "mgr_delete_confirm_title": ("ยืนยันการลบ", "Confirm deletion"),
    "mgr_delete_confirm": ("ลบโมเดล {n} รายการถาวร?\n\n{list}\n\n"
                           "ไฟล์ .onnx และ .onnx.json ใน models/ จะถูกลบ (ดาวน์โหลดกลับมาใหม่ได้ภายหลัง)",
                           "Permanently delete {n} model(s)?\n\n{list}\n\n"
                           "The .onnx and .onnx.json files in models/ will be removed (you can download them again later)"),
    "mgr_deleted": ("ลบแล้ว {n} รายการ", "Deleted {n} item(s)"),
    "mgr_delete_fail_title": ("ลบบางรายการไม่สำเร็จ", "Some deletions failed"),
}
