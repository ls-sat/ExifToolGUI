# -*- coding: utf-8 -*-
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Third-party components retain their own licenses; see THIRD_PARTY_NOTICES.md.
"""
ExifTool GUI - portable graphical interface for ExifTool (Phil Harvey).

Features
  * Drag images/folders into the window: metadata is read immediately.
  * Common fields ready for editing (author, copyright, title, description,
    keywords, dates, camera, GPS, location...).
  * Simultaneous batch editing across multiple files.
  * Tab with ALL tags (edit, add, delete any tag) and header/value viewer.
  * Single and batch file renaming with preserved extension, preview, and
    collision checks (applied together with Save).
  * Clone metadata from one file to others (with filters).
  * Signature presets, date shifting, file date sync, GPS/metadata/C2PA/AI
    cleanup, JSON/CSV/TXT export, backups, and AI-assisted scripts.

Requires ExifTool (exiftool.exe next to the program, bundled in the .exe
built by build.bat, or on PATH).
"""
import os
import sys
import re
import json
import csv
import shutil
import subprocess
import tempfile
import threading
import queue
import time
import webbrowser
import shlex
import ast
import types
import traceback
import contextlib
import datetime
from pathlib import Path

# Módulos da biblioteca padrão que os scripts Python (aba "Scripts (IA)") costumam
# usar. Ficam importados aqui só para o PyInstaller incluí-los dentro do .exe.
import math, random, string, statistics, itertools, functools, collections  # noqa: E401
import fnmatch, glob, hashlib, base64, textwrap, unicodedata, calendar, uuid  # noqa: E401
import fractions, decimal, zipfile, urllib.parse, xml.etree.ElementTree  # noqa: E401

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    import tkinter.font as tkfont
except Exception:  # permite importar a lógica sem Tk (testes)
    tk = None

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except Exception:
    HAS_DND = False

try:
    from PIL import Image, ImageTk, ImageOps
    HAS_PIL = True
except Exception:
    HAS_PIL = False

APP_NAME = "ExifTool GUI"
APP_VERSION = "1.6.0-beta.1"

BASE_LANGUAGE = "en"
MULTI = "‹multiple values›"
READONLY_GROUPS = {"ExifTool", "File", "Composite", "System"}
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

SUPPORTED_EXT = set("""
jpg jpeg jpe jfif png gif bmp tif tiff webp heic heif avif jp2 jxl psd
dng cr2 cr3 crw nef nrw arw sr2 srf orf rw2 raf pef srw x3f 3fr erf mef mos
mrw kdc dcr iiq rwl gpr mp4 m4v mov 3gp avi mkv webm mp3 m4a flac wav pdf ai eps
""".split())

XP_EXT = {"jpg", "jpeg", "jpe", "jfif", "tif", "tiff"}

COMMON_TAGS = """
IFD0:Artist IFD0:Copyright IFD0:ImageDescription IFD0:Make IFD0:Model
IFD0:Software IFD0:Orientation IFD0:XPTitle IFD0:XPComment IFD0:XPKeywords
IFD0:XPSubject IFD0:XPAuthor IFD0:Rating
ExifIFD:DateTimeOriginal ExifIFD:CreateDate ExifIFD:UserComment
ExifIFD:LensModel ExifIFD:CameraOwnerName ExifIFD:BodySerialNumber
ExifIFD:LensSerialNumber ExifIFD:OffsetTimeOriginal ExifIFD:ImageUniqueID
GPS:GPSLatitude GPS:GPSLatitudeRef GPS:GPSLongitude GPS:GPSLongitudeRef
GPS:GPSAltitude GPS:GPSAltitudeRef
XMP-dc:Title XMP-dc:Creator XMP-dc:Description XMP-dc:Rights XMP-dc:Subject
XMP-dc:Publisher XMP-dc:Contributor
XMP-xmp:Rating XMP-xmp:Label XMP-xmp:CreatorTool XMP-xmp:CreateDate
XMP-photoshop:Credit XMP-photoshop:Source XMP-photoshop:City
XMP-photoshop:State XMP-photoshop:Country XMP-photoshop:AuthorsPosition
XMP-xmpRights:UsageTerms XMP-xmpRights:WebStatement XMP-xmpRights:Marked
IPTC:ObjectName IPTC:Keywords IPTC:Caption-Abstract IPTC:By-line
IPTC:By-lineTitle IPTC:CopyrightNotice IPTC:Credit IPTC:Source IPTC:City
IPTC:Province-State IPTC:Country-PrimaryLocationName IPTC:Writer-Editor
IPTC:Sub-location
""".split()

# ----------------------------------------------------------------------------
# Definição dos campos principais
# ----------------------------------------------------------------------------


def _F(fid, label, read, write=(), kind="text", xp=(), hint=""):
    return dict(id=fid, label=label, read=list(read), write=list(write),
                kind=kind, xp=list(xp), hint=hint)


FIELDS = [
    # Authoring & rights
    _F("author", "Author / Artist",
       ["IFD0:Artist", "XMP-dc:Creator", "IPTC:By-line", "IFD0:XPAuthor", "Artist", "Creator", "Author"],
       ["IFD0:Artist", "XMP-dc:Creator", "IPTC:By-line"], xp=["IFD0:XPAuthor"]),
    _F("copyright", "Copyright",
       ["IFD0:Copyright", "XMP-dc:Rights", "IPTC:CopyrightNotice", "Copyright", "Rights"],
       ["IFD0:Copyright", "XMP-dc:Rights", "IPTC:CopyrightNotice"]),
    _F("credit", "Credit",
       ["IPTC:Credit", "XMP-photoshop:Credit", "Credit"],
       ["IPTC:Credit", "XMP-photoshop:Credit"]),
    _F("source", "Source",
       ["IPTC:Source", "XMP-photoshop:Source", "Source"],
       ["IPTC:Source", "XMP-photoshop:Source"]),
    _F("owner", "Camera owner",
       ["ExifIFD:CameraOwnerName", "XMP-aux:OwnerName", "CameraOwnerName", "OwnerName"],
       ["ExifIFD:CameraOwnerName"]),
    _F("webstatement", "Rights URL / Website",
       ["XMP-xmpRights:WebStatement", "WebStatement"],
       ["XMP-xmpRights:WebStatement"]),
    _F("usageterms", "Usage terms",
       ["XMP-xmpRights:UsageTerms", "UsageTerms"],
       ["XMP-xmpRights:UsageTerms"]),
    # Content
    _F("title", "Title",
       ["XMP-dc:Title", "IPTC:ObjectName", "IFD0:XPTitle", "Title", "ObjectName"],
       ["XMP-dc:Title", "IPTC:ObjectName"], xp=["IFD0:XPTitle"]),
    _F("description", "Description / Caption",
       ["IFD0:ImageDescription", "XMP-dc:Description", "IPTC:Caption-Abstract",
        "Description", "ImageDescription", "Caption-Abstract"],
       ["IFD0:ImageDescription", "XMP-dc:Description", "IPTC:Caption-Abstract"],
       kind="multiline"),
    _F("keywords", "Keywords",
       ["XMP-dc:Subject", "IPTC:Keywords", "IFD0:XPKeywords", "Subject", "Keywords"],
       ["XMP-dc:Subject", "IPTC:Keywords"], kind="list", xp=["IFD0:XPKeywords"],
       hint="comma-separated"),
    _F("comment", "Comment",
       ["ExifIFD:UserComment", "IFD0:XPComment", "UserComment", "Comment"],
       ["ExifIFD:UserComment"], kind="multiline", xp=["IFD0:XPComment"]),
    _F("rating", "Rating (stars)",
       ["XMP-xmp:Rating", "IFD0:Rating", "Rating"],
       ["XMP-xmp:Rating", "IFD0:Rating"], kind="rating"),
    # Dates
    _F("date_original", "Capture date",
       ["ExifIFD:DateTimeOriginal", "XMP-exif:DateTimeOriginal", "XMP-photoshop:DateCreated",
        "QuickTime:CreateDate", "DateTimeOriginal", "CreateDate"],
       ["ExifIFD:DateTimeOriginal", "XMP-exif:DateTimeOriginal"], kind="date",
       hint="YYYY:MM:DD HH:MM:SS  or  DD/MM/YYYY HH:MM"),
    _F("date_create", "Creation date (digitized)",
       ["ExifIFD:CreateDate", "XMP-xmp:CreateDate", "QuickTime:CreateDate", "CreateDate"],
       ["ExifIFD:CreateDate", "XMP-xmp:CreateDate"], kind="date"),
    _F("date_modify", "Modification date (metadata)",
       ["IFD0:ModifyDate", "XMP-xmp:ModifyDate", "QuickTime:ModifyDate", "ModifyDate"],
       ["IFD0:ModifyDate", "XMP-xmp:ModifyDate"], kind="date"),
    _F("file_mod", "File modification date",
       ["System:FileModifyDate", "File:FileModifyDate", "FileModifyDate"],
       ["FileModifyDate"], kind="filedate"),
    _F("file_create", "File creation date",
       ["System:FileCreateDate", "File:FileCreateDate", "FileCreateDate"],
       ["FileCreateDate"], kind="filedate", hint="Windows/macOS"),
    # Camera
    _F("make", "Make", ["IFD0:Make", "Make"], ["IFD0:Make"]),
    _F("model", "Model", ["IFD0:Model", "Model"], ["IFD0:Model"]),
    _F("lens", "Lens", ["ExifIFD:LensModel", "LensModel", "Lens"], ["ExifIFD:LensModel"]),
    _F("software", "Software",
       ["IFD0:Software", "XMP-xmp:CreatorTool", "Software", "CreatorTool"],
       ["IFD0:Software", "XMP-xmp:CreatorTool"]),
    _F("iso", "ISO", ["ExifIFD:ISO", "ISO"], ["ExifIFD:ISO"]),
    _F("fnumber", "Aperture (f/)", ["ExifIFD:FNumber", "FNumber"], ["ExifIFD:FNumber"]),
    _F("exposure", "Exposure time", ["ExifIFD:ExposureTime", "ExposureTime"],
       ["ExifIFD:ExposureTime"], hint="e.g. 1/250"),
    _F("focal", "Focal length (mm)", ["ExifIFD:FocalLength", "FocalLength"],
       ["ExifIFD:FocalLength"]),
    # Location
    _F("gps_lat", "Latitude", [], kind="gps",
       hint="-23.5505   or   23°32'56\"S   or paste \"-23.55, -46.63\""),
    _F("gps_lon", "Longitude", [], kind="gps"),
    _F("gps_alt", "Altitude (m)", [], kind="gps"),
    _F("city", "City", ["IPTC:City", "XMP-photoshop:City", "City"],
       ["IPTC:City", "XMP-photoshop:City"]),
    _F("state", "State / Province", ["IPTC:Province-State", "XMP-photoshop:State", "State", "Province-State"],
       ["IPTC:Province-State", "XMP-photoshop:State"]),
    _F("country", "Country",
       ["IPTC:Country-PrimaryLocationName", "XMP-photoshop:Country", "Country"],
       ["IPTC:Country-PrimaryLocationName", "XMP-photoshop:Country"]),
    _F("sublocation", "Sub-location",
       ["IPTC:Sub-location", "XMP-iptcCore:Location", "Sub-location", "Location"],
       ["IPTC:Sub-location", "XMP-iptcCore:Location"]),
]
FIELD_BY_ID = {f["id"]: f for f in FIELDS}

SECTIONS = [
    ("section.signature",
     ["author", "copyright", "credit", "source", "owner", "webstatement", "usageterms"]),
    ("section.content",
     ["title", "description", "keywords", "comment", "rating"]),
    ("section.dates",
     ["date_original", "date_create", "date_modify", "file_mod", "file_create"]),
    ("section.camera",
     ["make", "model", "lens", "software", "iso", "fnumber", "exposure", "focal"]),
    ("section.location",
     ["gps_lat", "gps_lon", "gps_alt", "city", "state", "country", "sublocation"]),
]

PRESET_FIELDS = ["author", "copyright", "credit", "source", "owner",
                 "webstatement", "usageterms", "software"]

# ----------------------------------------------------------------------------
# Funções auxiliares (lógica pura, testável sem interface)
# ----------------------------------------------------------------------------


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def bundle_dir():
    return getattr(sys, "_MEIPASS", app_dir())


# ----------------------------------------------------------------------------
# Localization (English base/fallback + Brazilian Portuguese + Windows UI auto)
# ----------------------------------------------------------------------------
_LOCALE_CACHE = {}
_LOCALE_META = {}
_CURRENT_LANG = BASE_LANGUAGE


def _locale_dirs():
    dirs = []
    for base in (app_dir(), bundle_dir()):
        cand = os.path.join(base, "locales")
        if os.path.isdir(cand) and cand not in dirs:
            dirs.append(cand)
    return dirs


def reload_locales():
    _LOCALE_CACHE.clear()
    _LOCALE_META.clear()
    for folder in reversed(_locale_dirs()):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for fname in names:
            if not fname.endswith(".json"):
                continue
            code = fname[:-5]
            path = os.path.join(folder, fname)
            try:
                with open(path, "r", encoding="utf-8-sig") as f:
                    raw = json.load(f)
            except Exception:
                continue
            if not isinstance(raw, dict):
                continue
            meta = raw.get("_meta") if isinstance(raw.get("_meta"), dict) else {}
            norm_code = meta.get("code") or code
            strings = {k: v for k, v in raw.items() if k != "_meta" and isinstance(v, str)}
            _LOCALE_CACHE[norm_code] = strings
            _LOCALE_META[norm_code] = dict(meta)


def _ensure_locales():
    if not _LOCALE_CACHE:
        reload_locales()


def available_languages():
    _ensure_locales()
    ordered = []
    for preferred in ("en", "pt-BR"):
        if preferred in _LOCALE_CACHE or preferred == BASE_LANGUAGE:
            ordered.append(preferred)
    for code in sorted(_LOCALE_CACHE):
        if code not in ordered:
            ordered.append(code)
    return ordered or [BASE_LANGUAGE, "pt-BR"]


def language_display_name(code):
    _ensure_locales()
    meta = _LOCALE_META.get(code, {})
    if meta.get("native_name"):
        return meta["native_name"]
    if meta.get("name"):
        return meta["name"]
    return {"en": "English", "pt-BR": "Português (Brasil)"}.get(code, code)


def detect_windows_ui_languages():
    """Return Windows display UI languages in preference order (BCP-47 tags)."""
    if os.name != "nt":
        return []
    langs = []
    try:
        import ctypes
        import locale
        k32 = ctypes.windll.kernel32
        mui_language_name = 0x08
        count = ctypes.c_ulong(0)
        size = ctypes.c_ulong(0)
        k32.GetUserPreferredUILanguages(mui_language_name, ctypes.byref(count), None, ctypes.byref(size))
        if size.value > 0:
            buf = ctypes.create_unicode_buffer(size.value)
            if k32.GetUserPreferredUILanguages(mui_language_name, ctypes.byref(count), buf, ctypes.byref(size)):
                raw = ctypes.wstring_at(buf, size.value)
                langs.extend(item for item in raw.split("\0") if item)
        if not langs:
            lid = k32.GetUserDefaultUILanguage()
            if lid:
                mapped = locale.windows_locale.get(lid)
                if mapped:
                    langs.append(mapped.replace("_", "-"))
    except Exception:
        pass
    return langs


def detect_system_ui_languages():
    """Return OS UI languages in preference order, preferring Windows Display UI."""
    if os.name == "nt":
        langs = detect_windows_ui_languages()
        if langs:
            return langs
    langs = []
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var, "").strip()
        if val and val.upper() not in ("C", "POSIX"):
            langs.append(val.split(".", 1)[0].split("@", 1)[0].replace("_", "-"))
    try:
        import locale
        loc = locale.getlocale()[0]
        if loc:
            langs.append(loc.replace("_", "-"))
    except Exception:
        pass
    return langs


def match_supported_language(tag, available=None):
    """Map a locale/BCP-47 tag to a supported language code, or None if unsupported."""
    if not tag or not isinstance(tag, str):
        return None
    avail = list(available) if available is not None else available_languages()
    avail_map = {c.lower(): c for c in avail}
    clean = tag.strip().split(".", 1)[0].split("@", 1)[0].replace("_", "-").lower()
    if not clean or clean in ("c", "posix", "system", "auto"):
        return None
    if clean in avail_map:
        return avail_map[clean]
    if clean == "pt" and "pt-br" in avail_map:
        return avail_map["pt-br"]
    primary = clean.split("-", 1)[0]
    if primary == "en" and "en" in avail_map:
        return avail_map["en"]
    if primary in avail_map and primary != "pt":
        return avail_map[primary]
    return None


def normalize_language_setting(setting):
    if not setting or not isinstance(setting, str):
        return "system"
    low = setting.strip().lower()
    if low in ("system", "auto"):
        return "system"
    return match_supported_language(setting) or BASE_LANGUAGE


def resolve_language(cfg_or_setting=None):
    setting = cfg_or_setting.get("language", "system") if isinstance(cfg_or_setting, dict) else cfg_or_setting
    norm = normalize_language_setting(setting)
    if norm == "system":
        avail = available_languages()
        for tag in detect_system_ui_languages():
            matched = match_supported_language(tag, avail)
            if matched:
                return matched
        return BASE_LANGUAGE
    return norm


def get_language():
    return _CURRENT_LANG or BASE_LANGUAGE


def set_language(lang):
    global _CURRENT_LANG, MULTI
    _CURRENT_LANG = match_supported_language(lang) or BASE_LANGUAGE
    MULTI = multi_value(_CURRENT_LANG)
    return _CURRENT_LANG


def tr(key, lang=None, **kwargs):
    _ensure_locales()
    code = match_supported_language(lang) if lang else None
    code = code or get_language()
    val = _LOCALE_CACHE.get(code, {}).get(key)
    if val is None:
        val = _LOCALE_CACHE.get(BASE_LANGUAGE, {}).get(key)
    if val is None:
        val = key
    if kwargs:
        try:
            return val.format(**kwargs)
        except Exception:
            return val
    return val


def multi_value(lang=None):
    v = tr("common.multi_value", lang=lang)
    return "‹multiple values›" if v == "common.multi_value" else v


def is_multi_value(val):
    if not isinstance(val, str) or not val:
        return False
    markers = {MULTI, "‹multiple values›", "‹vários valores›"}
    for code in available_languages():
        markers.add(multi_value(code))
    return val in markers


def field_label(fid, lang=None):
    key = f"field.{fid}.label"
    val = tr(key, lang=lang)
    return FIELD_BY_ID[fid]["label"] if val == key else val


def field_hint(fid, lang=None):
    f = FIELD_BY_ID[fid]
    if not f.get("hint"):
        return ""
    key = f"field.{fid}.hint"
    val = tr(key, lang=lang)
    return f["hint"] if val == key else val


def find_exiftool(custom=""):
    if custom and os.path.isfile(custom):
        return custom
    names = ["exiftool.exe", "exiftool(-k).exe"] if os.name == "nt" else ["exiftool"]
    bases = [app_dir(), os.path.join(app_dir(), "exiftool"),
             bundle_dir(), os.path.join(bundle_dir(), "exiftool")]
    for b in bases:
        for n in names:
            c = os.path.join(b, n)
            if os.path.isfile(c):
                return c
    return shutil.which("exiftool")


def short_path(p):
    """Caminho 8.3 (ASCII) no Windows, para evitar problemas com acentos."""
    if os.name != "nt":
        return p
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(p, buf, 1024)
        if 0 < n < 1024:
            return buf.value
    except Exception:
        pass
    return p


def pkey(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def ext_of(p):
    return os.path.splitext(p)[1].lower().lstrip(".")


# Renomeação de arquivos e backups; independente do ExifTool.
def _rename_key(path):
    """Chave conservadora: evita conflitos também em discos sem case sensitivity."""
    return os.path.normpath(os.path.abspath(path)).casefold()


def _validate_filename(name):
    if not isinstance(name, str) or not name or not name.strip():
        raise ValueError(tr("err.filename.empty"))
    if name != name.strip() or name.endswith("."):
        raise ValueError(tr("err.filename.whitespace_dot"))
    if name in (".", "..") or re.search(r'[<>:"/\\|?*\x00-\x1f\x7f]', name):
        raise ValueError(tr("err.filename.invalid_chars"))
    device = name.split(".", 1)[0].rstrip(" ").upper()
    if re.fullmatch(r"CON|PRN|AUX|NUL|CLOCK\$|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³]", device):
        raise ValueError(tr("err.filename.reserved", name=name))
    try:
        units = len(name.encode("utf-16-le")) // 2
    except UnicodeEncodeError:
        raise ValueError(tr("err.filename.invalid_unicode")) from None
    if units > 255:
        raise ValueError(tr("err.filename.too_long"))


def rename_target(path, stem):
    """Recebe apenas o nome SEM extensão; mantém a extensão original exatamente."""
    _validate_filename(stem)
    path = os.path.abspath(os.fspath(path))
    name = stem + os.path.splitext(os.path.basename(path))[1]
    _validate_filename(name)
    return os.path.join(os.path.dirname(path), name)


def batch_rename_stems(paths, base, start=1, digits=3):
    """Produz nomes base_001, base_002… na ordem informada, sem extensões."""
    paths = list(paths)
    _validate_filename(base)
    if isinstance(start, bool) or not isinstance(start, int) or start < 0:
        raise ValueError(tr("err.batch.start_int"))
    if isinstance(digits, bool) or not isinstance(digits, int) or not 1 <= digits <= 8:
        raise ValueError(tr("err.batch.digits_range"))
    stems = [f"{base}_{start + i:0{digits}d}" for i, _ in enumerate(paths)]
    for path, stem in zip(paths, stems):
        rename_target(path, stem)
    return stems


def _matching_paths(path):
    """Inclui diretórios e links quebrados, que também ocupam nomes."""
    directory, name = os.path.split(path)
    try:
        return [os.path.join(directory, n) for n in os.listdir(directory)
                if n.casefold() == name.casefold()]
    except OSError as exc:
        raise ValueError(tr("err.rename.check_dir", directory=directory, exc=exc)) from exc


def _check_rename_destination(source, destination):
    matches = _matching_paths(destination)
    if not matches:
        return
    same_name = _rename_key(source) == _rename_key(destination)
    try:
        same_file = len(matches) == 1 and os.path.samefile(source, matches[0])
    except OSError:
        same_file = False
    if not (same_name and same_file):
        raise ValueError(tr("err.rename.exists", destination=destination))


def _prepare_rename_plan(plan):
    plan = [(os.path.abspath(os.fspath(src)), os.path.abspath(os.fspath(dst)))
            for src, dst in plan]
    sources, targets, companion_targets = set(), set(), set()
    moves = []
    for source, destination in plan:
        sk, dk = _rename_key(source), _rename_key(destination)
        if sk in sources:
            raise ValueError(tr("err.rename.duplicate_source", source=source))
        if dk in targets:
            raise ValueError(tr("err.rename.duplicate_target", destination=destination))
        sources.add(sk)
        targets.add(dk)
        if not os.path.isfile(source):
            raise ValueError(tr("err.rename.missing_source", source=source))
        if _rename_key(os.path.dirname(source)) != _rename_key(os.path.dirname(destination)):
            raise ValueError(tr("err.rename.cross_dir"))
        extension = os.path.splitext(os.path.basename(source))[1]
        name = os.path.basename(destination)
        if extension and not name.endswith(extension):
            raise ValueError(tr("err.rename.keep_ext", extension=extension))
        stem = name[:-len(extension)] if extension else name
        if rename_target(source, stem) != destination:
            raise ValueError(tr("err.rename.invalid_target", destination=destination))
        _check_rename_destination(source, destination)
        if source == destination:
            continue
        moves.append((source, destination, source))
        backup_source, backup_target = source + "_original", destination + "_original"
        companion_targets.add(_rename_key(backup_target))
        backups = _matching_paths(backup_source)
        if len(backups) > 1:
            raise ValueError(tr("err.rename.ambiguous_backup", backup_source=backup_source))
        if backups:
            backup_source = backups[0]
            if not os.path.isfile(backup_source):
                raise ValueError(tr("err.rename.invalid_backup", backup_source=backup_source))
            _check_rename_destination(backup_source, backup_target)
            _validate_filename(os.path.basename(backup_target))
            moves.append((backup_source, backup_target, None))
        elif _matching_paths(backup_target):
            raise ValueError(tr("err.rename.backup_exists", backup_target=backup_target))
    if targets & companion_targets:
        raise ValueError(tr("err.rename.reserved_for_backup"))
    # Inclui backups na checagem cruzada; eles nunca podem ocupar o nome de outro item.
    move_sources, move_targets = set(), set()
    for source, destination, _ in moves:
        sk, dk = _rename_key(source), _rename_key(destination)
        if sk in move_sources or dk in move_targets:
            raise ValueError(tr("err.rename.conflict_backup", destination=destination))
        move_sources.add(sk)
        move_targets.add(dk)
    return plan, moves


def validate_rename_plan(plan):
    """Valida todos os destinos antes da primeira alteração; não sobrescreve nada.

    Trocas/ciclos entre nomes existentes são recusados. Mudanças apenas de
    maiúsculas/minúsculas são permitidas quando identificam o próprio arquivo.
    """
    _prepare_rename_plan(plan)


def build_rename_plan(paths, stems):
    paths, stems = list(paths), list(stems)
    if len(paths) != len(stems):
        raise ValueError(tr("err.rename.count_mismatch"))
    plan = [(os.path.abspath(os.fspath(p)), rename_target(p, stem))
            for p, stem in zip(paths, stems)]
    validate_rename_plan(plan)  # também valida itens sem mudança e destinos duplicados
    return [(source, destination) for source, destination in plan if source != destination]


def _move_no_replace(source, destination):
    """Move no mesmo volume sem substituir um destino que surgiu após a validação."""
    if os.name == "nt":
        os.rename(source, destination)  # no Windows, falha se o destino já existe
        return
    # POSIX rename substituiria o destino. link + unlink garante criação exclusiva.
    # Se o sistema de arquivos não aceitar hard links, falha sem alterar a origem.
    os.link(source, destination, follow_symlinks=False)
    try:
        os.unlink(source)
    except OSError:
        os.unlink(destination)
        raise


def execute_rename_plan(plan):
    """Retorna (origem -> caminho atual, erros), inclusive após rollback incompleto.

    O mapa sempre descreve onde o arquivo está ao terminar. Backups *_original
    acompanham o arquivo. Em falha, tenta desfazer todos os movimentos concluídos.
    """
    plan = list(plan)
    actual = {os.path.abspath(os.fspath(source)): os.path.abspath(os.fspath(source))
              for source, _ in plan}
    history, errors, locations = [], [], {}
    try:
        plan, moves = _prepare_rename_plan(plan)
        for source, destination, owner in moves:
            entity = source
            locations[entity] = source
            _check_rename_destination(source, destination)
            if _rename_key(source) == _rename_key(destination):
                # Etapa intermediária permite mudança só de caixa em qualquer plataforma.
                temporary = os.path.join(os.path.dirname(source), ".exifgui-" + uuid.uuid4().hex
                                         + os.path.splitext(source)[1])
                _move_no_replace(source, temporary)
                history.append((source, temporary, owner, entity))
                locations[entity] = temporary
                if owner is not None:
                    actual[owner] = temporary
                source = temporary
            _move_no_replace(source, destination)
            history.append((source, destination, owner, entity))
            locations[entity] = destination
            if owner is not None:
                actual[owner] = destination
    except (OSError, ValueError) as exc:
        errors.append(tr("err.rename.failed", exc=exc))
        for source, destination, owner, entity in reversed(history):
            # Uma etapa posterior que não pôde ser desfeita deixa o arquivo em
            # outro lugar; nunca toque um eventual intruso no caminho intermediário.
            if locations[entity] != destination:
                continue
            try:
                _check_rename_destination(destination, source)
                _move_no_replace(destination, source)
                locations[entity] = source
                if owner is not None:
                    actual[owner] = source
            except (OSError, ValueError) as undo_exc:
                errors.append(tr("err.rename.undo_failed", destination=destination,
                                 source=source, undo_exc=undo_exc))
    return actual, errors

def fmt_size(n):
    n = float(n)
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024


def esc(v):
    """Escapa o valor para uso com -E (entidades HTML) em arquivo de argumentos."""
    return (v.replace("&", "&amp;").replace("\r\n", "\n").replace("\r", "\n")
            .replace("\n", "&#xa;"))


def fmt_val(v):
    if isinstance(v, list):
        return ", ".join(fmt_val(x) for x in v)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bool):
        return "True" if v else "False"
    return str(v)


def split_keywords(s):
    parts = re.split(r"[,;\n]+", s)
    out = []
    for p in parts:
        p = p.strip()
        if p and p not in out:
            out.append(p)
    return out


def normalize_date(s):
    """Converte formatos comuns para AAAA:MM:DD HH:MM:SS[+TZ]."""
    s = s.strip()
    if not s:
        return s
    tz = ""
    m = re.match(r"^(\d{4})[-/.:](\d{1,2})[-/.:](\d{1,2})"
                 r"(?:[T\s]+(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?)?$", s)
    if m:
        y, mo, d, hh, mi, ss, tz = m.groups()
    else:
        m = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})"
                     r"(?:[T\s]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?$", s)
        if not m:
            return s
        d, mo, y, hh, mi, ss = m.groups()
        tz = ""
    out = "%04d:%02d:%02d %02d:%02d:%02d" % (
        int(y), int(mo), int(d), int(hh or 0), int(mi or 0), int(ss or 0))
    if tz:
        if tz == "Z":
            tz = "+00:00"
        elif ":" not in tz:
            tz = tz[:3] + ":" + tz[3:]
        out += tz
    return out


def split_pair(s):
    """Reconhece 'lat, lon' colado do Google Maps etc. Retorna (lat, lon) ou None."""
    num = r"[-+]?\d+(?:\.\d+)?"
    for pat in (r"^\s*([-+]?\d+\.\d+)\s*[,;]\s*([-+]?\d+\.\d+)\s*$",
                r"^\s*([-+]?\d+\.\d+)\s+([-+]?\d+\.\d+)\s*$",
                r"^\s*([-+]?\d+,\d+)\s*;\s*([-+]?\d+,\d+)\s*$",
                rf"^\s*({num})\s*;\s*({num})\s*$",          # inteiros: -23; -46
                rf"^\s*({num}),\s+({num})\s*$"):             # inteiros: -23, -46  (vírgula + espaço)
        m = re.match(pat, s)
        if m:
            return m.group(1), m.group(2)
    return None


def parse_coord(s):
    """Decimal ou graus/min/seg com N/S/E/W(O/L). Retorna float ou None (vazio)."""
    s = (s or "").strip()
    if not s:
        return None
    t = s.upper().replace(",", ".")
    neg = any(c in t for c in "SWO")
    t2 = re.sub(r"[NSEWOL]", " ", t)
    if re.search(r"[A-Z]", t2):
        raise ValueError(s)
    nums = re.findall(r"[-+]?\d+(?:\.\d+)?", t2)
    if not nums or len(nums) > 3:
        raise ValueError(s)
    sign = -1 if nums[0].startswith("-") else 1
    deg = abs(float(nums[0]))
    mins = float(nums[1]) if len(nums) > 1 else 0.0
    secs = float(nums[2]) if len(nums) > 2 else 0.0
    val = deg + mins / 60.0 + secs / 3600.0
    if neg or sign < 0:
        val = -val
    return val


def build_field_args(values, orig):
    """Compara valores atuais x originais e gera os argumentos do ExifTool.

    Retorna (args, xp_args, erros, mexeu_em_datas_de_arquivo).
    """
    args, xp, errors = [], [], []
    file_dates = False
    for f in FIELDS:
        kind = f["kind"]
        if kind == "gps":
            continue
        fid = f["id"]
        new = values.get(fid, "")
        old = orig.get(fid, "")
        if new == old or is_multi_value(new):
            continue
        new = new.strip()
        if kind == "filedate":
            if new:
                args.append(f"-{f['write'][0]}={esc(normalize_date(new))}")
                file_dates = True
            continue
        if kind == "list":
            items = split_keywords(new)
            for t in f["write"]:
                if items:       # '=' repetido SUBSTITUI a lista ('-T=' + '-T+=' manteria os antigos)
                    args += [f"-{t}={esc(it)}" for it in items]
                else:
                    args.append(f"-{t}=")
            for t in f["xp"]:
                xp.append(f"-{t}={esc(';'.join(items))}")
            continue
        if kind == "date":
            new = normalize_date(new)
        for t in f["write"]:
            args.append(f"-{t}={esc(new)}")
        for t in f["xp"]:
            xp.append(f"-{t}={esc(new)}")
    return args, xp, errors, file_dates


GPS_CLEAR = ["-GPS:All=", "-XMP-exif:GPSLatitude=", "-XMP-exif:GPSLongitude=",
             "-XMP-exif:GPSAltitude=", "-XMP-exif:GPSAltitudeRef="]


def build_gps_args(values, orig):
    ids = ("gps_lat", "gps_lon", "gps_alt")
    if all(values.get(i, "") == orig.get(i, "") for i in ids):
        return [], None
    lat_t = values.get("gps_lat", "").strip()
    lon_t = values.get("gps_lon", "").strip()
    alt_t = values.get("gps_alt", "").strip()
    pair = split_pair(lat_t) if lat_t else None
    if pair:
        lat_t, lon_t = pair
    if not lat_t and not lon_t:
        return list(GPS_CLEAR), None
    if is_multi_value(lat_t) or is_multi_value(lon_t):
        return [], tr("err.gps.multi_both")
    try:
        lat = parse_coord(lat_t)
        lon = parse_coord(lon_t)
    except ValueError as e:
        return [], tr("err.gps.invalid_coord", coord=e)
    if lat is None or lon is None:
        return [], tr("err.gps.need_lat_lon")
    if abs(lat) > 90 or abs(lon) > 180:
        return [], tr("err.gps.range")
    args = [f"-GPS:GPSLatitude#={abs(lat):.8f}", f"-GPS:GPSLatitudeRef#={'S' if lat < 0 else 'N'}",
            f"-GPS:GPSLongitude#={abs(lon):.8f}", f"-GPS:GPSLongitudeRef#={'W' if lon < 0 else 'E'}"]
    if alt_t != orig.get("gps_alt", "") and not is_multi_value(alt_t):
        if alt_t == "":
            args += ["-GPS:GPSAltitude=", "-GPS:GPSAltitudeRef="]
        else:
            try:
                alt = float(alt_t.replace(",", ".").replace("m", "").strip())
            except ValueError:
                return [], tr("err.gps.invalid_alt", alt=alt_t)
            args += [f"-GPS:GPSAltitude#={abs(alt):.2f}",
                     f"-GPS:GPSAltitudeRef#={1 if alt < 0 else 0}"]
    return args, None


CLONE_GROUPS = [("EXIF", "-EXIF:All"), ("XMP", "-XMP:All"), ("IPTC", "-IPTC:All"),
                ("GPS", "-GPS:All"), ("clone.group.icc", "-ICC_Profile")]
CLONE_SKIP = ["Orientation", "ImageWidth", "ImageHeight", "ExifImageWidth", "ExifImageHeight",
              "ThumbnailImage", "ThumbnailOffset", "ThumbnailLength", "PreviewImage"]


def build_clone_args(src, all_groups=True, groups=(), overwrite=True,
                     skip_geometry=True, unsafe=False, clear_first=False):
    args = []
    if clear_first:
        args.append("-all=")
    args += ["-TagsFromFile", src]
    if all_groups:
        args.append("-all:all")
    else:
        args += list(groups)
    if skip_geometry:
        args += [f"--{t}" for t in CLONE_SKIP]
    if unsafe:
        args.append("-unsafe")
    if not overwrite:
        args += ["-wm", "cg"]
    return args


def ensure_iptc_utf8(args):
    """Se algum campo IPTC será gravado, marca o IPTC como UTF-8 (acentos corretos)."""
    if any(a.startswith("-IPTC:") and not a.lower().startswith("-iptc:codedcharacterset")
           for a in args):
        return ["-IPTC:CodedCharacterSet=UTF8"] + list(args)
    return list(args)


def shift_args(sign, y, mo, d, h, mi, s, tags):
    val = f"{y}:{mo}:{d} {h}:{mi}:{s}"
    op = "+=" if sign >= 0 else "-="
    return [f"-{t}{op}{val}" for t in tags]


def field_values_for(meta):
    """Valores (texto) de todos os campos principais para um arquivo."""
    out = {}
    allm = meta.get("all", {})
    idx = meta.get("idx", {})
    gps = meta.get("gps", (None, None, None))
    for f in FIELDS:
        if f["kind"] == "gps":
            i = {"gps_lat": 0, "gps_lon": 1, "gps_alt": 2}[f["id"]]
            v = gps[i]
            if v is None:
                out[f["id"]] = ""
            else:
                s = ("%.6f" % v) if i < 2 else ("%.2f" % v)
                out[f["id"]] = s.rstrip("0").rstrip(".") if "." in s else s
            continue
        val = ""
        for k in f["read"]:
            v = allm.get(k) if ":" in k else idx.get(k)
            if v not in (None, ""):
                val = v
                break
        out[f["id"]] = val
    return out


def combine_values(list_of_dicts, lang=None):
    if not list_of_dicts:
        return {f["id"]: "" for f in FIELDS}
    out = {}
    mv = multi_value(lang)
    for f in FIELDS:
        vals = {d.get(f["id"], "") for d in list_of_dicts}
        out[f["id"]] = vals.pop() if len(vals) == 1 else mv
    return out


def parse_exiftool_json(stdout_bytes):
    try:
        text = stdout_bytes.decode("utf-8", "replace").strip()
        return json.loads(text) if text else []
    except Exception:
        return []


def make_meta(item):
    allm = {}
    for key, val in item.items():
        if key == "SourceFile":
            continue
        allm[key] = fmt_val(val)
    idx = {}
    for key, val in allm.items():
        g, _, t = key.partition(":")
        if t and t not in idx and g != "ExifTool":
            idx[t] = val
    return {"all": allm, "idx": idx, "gps": (None, None, None)}


# ----------------------------------------------------------------------------
# Limpeza de metadados (C2PA / sinais de IA / limpeza profunda) e verificação
# ----------------------------------------------------------------------------
C2PA_HINTS = ("jumbf", "c2pa", "contentcredentials")

# Chaves de texto do PNG gravadas por geradores de imagem (Automatic1111, ComfyUI, InvokeAI...).
# 'Parameters' já é conhecida pelo ExifTool; as demais precisam ser declaradas por um arquivo de
# configuração temporário, senão o ExifTool responde "Tag is not defined" e NÃO apaga.
AI_PNG_KEYS = ["Parameters", "Prompt", "Workflow", "Invokeai_metadata", "Invokeai_graph",
               "Sd-metadata", "Dream", "Generation_data"]
AI_CONFIG = ("%Image::ExifTool::UserDefined = (\n"
             "    'Image::ExifTool::PNG::TextualData' => {\n"
             + "".join(f"        '{k}' => {{ }},\n" for k in AI_PNG_KEYS if k != "Parameters")
             + "    },\n);\n1;\n")


def build_clean_args(c2pa=True, ai_source=True, ai_png=True):
    """Limpeza pontual: só C2PA e marcadores de IA; o resto dos metadados fica intacto."""
    args = []
    if c2pa:
        args.append("-jumbf:all=")
    if ai_source:
        args.append("-XMP-iptcExt:DigitalSourceType=")
    if ai_png:
        args += [f"-PNG:{k}=" for k in AI_PNG_KEYS]
    return args


def build_deep_args(keep_orientation=True, keep_icc=True, keep_colorspace=True, keep_density=False):
    """Limpeza profunda: apaga tudo e recoloca só o que faz parte da construção da imagem."""
    args = ["-all=", "-jumbf:all="]
    keep = []
    if keep_orientation:
        keep.append("-Orientation")
    if keep_icc:
        keep.append("-ICC_Profile")
    if keep_colorspace:
        keep.append("-ExifIFD:ColorSpace")
    if keep_density:
        keep += ["-JFIF:all", "-PNG-pHYs:all", "-IFD0:XResolution", "-IFD0:YResolution",
                 "-IFD0:ResolutionUnit"]
    if keep:
        args += ["-TagsFromFile", "@"] + keep
    return args


def has_c2pa(meta):
    return any(any(h in k.lower() for h in C2PA_HINTS) for k in meta.get("all", {}))


def ai_markers(meta):
    """Lista os marcadores de geração por IA ainda presentes no arquivo."""
    out = []
    keys = {k.lower() for k in AI_PNG_KEYS}
    for k, v in meta.get("all", {}).items():
        g, _, t = k.partition(":")
        tl = t.lower()
        if tl == "digitalsourcetype" and "algorithmic" in str(v).lower():
            out.append(f"{k} = {v}")
        elif g == "PNG" and tl in keys:
            out.append(k)
    return out


def has_icc(meta):
    return any(k.startswith(("ICC_Profile:", "ICC-header:")) for k in meta.get("all", {}))


def build_reapply_args(values, pending_set=None):
    """Argumentos para regravar, após uma limpeza, os campos que estão no editor.
    Retorna (args, xp_args, erro_gps)."""
    blank = {f["id"]: "" for f in FIELDS}
    vals = dict(values)
    vals["file_mod"] = vals["file_create"] = ""      # datas do arquivo: preservadas por -P
    args, xp, _errs, _fd = build_field_args(vals, blank)
    gargs, gerr = build_gps_args(vals, blank)
    args += gargs
    for key, val in (pending_set or {}).items():
        args.append(f"-{key}={esc(val)}")
    return args, xp, gerr


IPTC_EXT = {"jpg", "jpeg", "jpe", "jfif", "tif", "tiff", "psd"}
VERIFY_ESSENTIAL = ["author", "copyright", "title", "description", "keywords"]
VERIFY_FIELDS = ["author", "copyright", "credit", "source", "title", "description", "keywords",
                 "city", "state", "country", "sublocation"]


def _norm_text(v):
    return re.sub(r"\s+", " ", str(v)).strip()


def _norm_list(v):
    return sorted({x.strip().lower() for x in re.split(r"[;,]", str(v)) if x.strip()})


def _origin(tag):
    g = tag.partition(":")[0]
    return "XMP" if g.startswith("XMP") else "IPTC" if g == "IPTC" else "EXIF"


def verify_meta(meta, path, lang=None):
    """Compara as cópias de cada campo (EXIF / XMP / IPTC) dentro de um arquivo.
    Retorna lista de (status, rótulo, detalhe); status: ok, vazio, parcial, diverge."""
    allm = meta.get("all", {})
    ext = ext_of(path)
    res = []
    for fid in VERIFY_FIELDS:
        f = FIELD_BY_ID[fid]
        targets = list(f["write"]) + (list(f["xp"]) if ext in XP_EXT else [])
        if ext not in IPTC_EXT:          # IPTC só existe em JPEG/TIFF/PSD: não é falha
            targets = [t for t in targets if not t.startswith("IPTC:")]
        if not targets:
            continue
        norm = _norm_list if f["kind"] == "list" else _norm_text
        present, missing = {}, []
        for t in targets:
            v = allm.get(t)
            if v is None or str(v).strip() == "":
                missing.append(t)
            else:
                present[t] = v
        label = field_label(fid, lang=lang)
        if not present:
            if fid in VERIFY_ESSENTIAL:
                res.append(("vazio", label, tr("verify.empty_detail", lang=lang)))
            continue
        if len({json.dumps(norm(v)) for v in present.values()}) > 1:
            det = "  |  ".join(f'{t} = "{_short(v, 60)}"' for t, v in present.items())
            res.append(("diverge", label, det))
        elif missing and len(targets) > 1:
            res.append(("parcial", label, tr("verify.missing_in", lang=lang, tags=", ".join(missing))))
        else:
            where = ", ".join(sorted({_origin(t) for t in present}))
            res.append(("ok", label, f'"{_short(next(iter(present.values())), 70)}"  ({where})'))
    return res


def verify_report(items, total=None, lang=None):
    """items: lista de (caminho, meta). Devolve o texto do relatório."""
    tag = {st: tr(f"verify.tag.{st}", lang=lang) for st in ("ok", "vazio", "parcial", "diverge")}
    yes_u = tr("common.yes_upper", lang=lang)
    yes_l = tr("common.yes", lang=lang)
    no_l = tr("common.no", lang=lang)
    body, bad = [], 0
    for path, meta in items:
        res = verify_meta(meta, path, lang=lang)
        if any(r[0] != "ok" for r in res):
            bad += 1
        body.append(f"== {os.path.basename(path)}")
        body += [f"  {tag[st]}{lab}: {det}" for st, lab, det in res]
        ai = ai_markers(meta)
        extras = [tr("verify.c2pa", lang=lang, val=yes_u if has_c2pa(meta) else no_l),
                  tr("verify.ai", lang=lang, val=yes_u if ai else no_l),
                  tr("verify.gps", lang=lang, val=yes_l if meta.get('gps', (None,))[0] is not None else no_l),
                  tr("verify.other_tags", lang=lang,
                     count=sum(1 for k in meta.get("all", {})
                               if k.partition(":")[0] not in READONLY_GROUPS))]
        body.append("  " + " | ".join(extras))
        if ai:
            body.append("    " + "; ".join(ai[:4]))
        body.append("")
    n = len(items)
    total_part = tr("verify.total_part", lang=lang, total=total) if total and total > n else ""
    head = [tr("verify.summary", lang=lang, n=n, total_part=total_part, bad=bad, good=n - bad),
            tr("verify.legend", lang=lang),
            tr("verify.blank_note", lang=lang), ""]
    return "\n".join(head + body)


def summarize_output(stdout, stderr):
    upd = re.search(r"(\d+) image files? updated", stdout)
    unch = re.search(r"(\d+) image files? unchanged", stdout)
    errs = re.search(r"(\d+) files? weren't updated due to errors", stdout)
    errlines = [l for l in stderr.splitlines() if l.startswith("Error")]
    warnlines = [l for l in stderr.splitlines() if l.startswith("Warning")]
    return {
        "updated": int(upd.group(1)) if upd else 0,
        "unchanged": int(unch.group(1)) if unch else 0,
        "failed": int(errs.group(1)) if errs else 0,
        "errors": errlines,
        "warnings": warnlines,
    }


class ExifTool:
    def __init__(self, path):
        self.path = path

    def run(self, args, timeout=1800, config=None):
        fd, argfile = tempfile.mkstemp(prefix="exgui_", suffix=".args")
        cfgfile = None
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(("\n".join(args) + "\n").encode("utf-8"))
            cmd = [self.path]
            if config:      # o ExifTool exige que -config seja o PRIMEIRO argumento
                cfd, cfgfile = tempfile.mkstemp(prefix="exgui_", suffix=".config")
                with os.fdopen(cfd, "wb") as f:
                    f.write(config.encode("utf-8"))
                cmd += ["-config", short_path(cfgfile)]
            cmd += ["-charset", "utf8", "-charset", "filename=utf8", "-@", short_path(argfile)]
            kw = {}
            if os.name == "nt":
                kw["creationflags"] = CREATE_NO_WINDOW
                si = subprocess.STARTUPINFO()
                si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                si.wShowWindow = 0
                kw["startupinfo"] = si
            env = dict(os.environ, LC_ALL="C", LC_CTYPE="C", LANG="C")
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                               stdin=subprocess.DEVNULL, timeout=timeout, **kw)
            return p.returncode, p.stdout, p.stderr
        finally:
            for tmpf in (argfile, cfgfile):
                try:
                    if tmpf:
                        os.remove(tmpf)
                except OSError:
                    pass

    def run_text(self, args, **kw):
        rc, so, se = self.run(args, **kw)
        return rc, so.decode("utf-8", "replace"), se.decode("utf-8", "replace")

    def version(self):
        try:
            rc, so, se = self.run_text(["-ver"], timeout=30)
            return so.strip()
        except Exception:
            return "?"

    def read(self, paths):
        """Lê todos os metadados. Retorna {pkey: meta}."""
        out = {}
        paths = list(paths)
        if not paths:
            return out
        rc, so, se = self.run(["-j", "-G1", "-a", "-u", "-api", "LargeFileSupport=1"] + paths)
        for item in parse_exiftool_json(so):
            out[pkey(item.get("SourceFile", ""))] = make_meta(item)
        rc, so, se = self.run(["-j", "-n", "-G1", "-GPSLatitude", "-GPSLongitude",
                               "-GPSAltitude", "-api", "LargeFileSupport=1"] + paths)
        for item in parse_exiftool_json(so):
            k = pkey(item.get("SourceFile", ""))
            if k not in out:
                continue

            def num(key):
                v = item.get(key)
                return float(v) if isinstance(v, (int, float)) else None
            out[k]["gps"] = (num("Composite:GPSLatitude"), num("Composite:GPSLongitude"),
                             num("Composite:GPSAltitude"))
        return out


# ----------------------------------------------------------------------------
# Tema claro / escuro
# ----------------------------------------------------------------------------
PALETTES = {
    "light": dict(bg="#f0f0f0", fg="#1a1a1a", field="#ffffff", field_fg="#1a1a1a",
                  sel_bg="#0a64c8", sel_fg="#ffffff", border="#adadad", muted="#555555",
                  btn="#e1e1e1", btn_active="#d0d0d0", tab="#e1e1e1", tab_sel="#ffffff",
                  menu_bg="#ffffff", hint_fg="#999999", preview_bg="#f4f4f4",
                  pending="#fff3bf", deleted_bg="#fde8e8", deleted_fg="#b00000", ro="#888888"),
    "dark": dict(bg="#1e1f22", fg="#e6e6e6", field="#2b2d31", field_fg="#e6e6e6",
                 sel_bg="#2f65ca", sel_fg="#ffffff", border="#43464d", muted="#a0a6ae",
                 btn="#35373c", btn_active="#44474e", tab="#26282c", tab_sel="#2b2d31",
                 menu_bg="#2b2d31", hint_fg="#80868e", preview_bg="#26282c",
                 pending="#5c4b10", deleted_bg="#4d2428", deleted_fg="#ff9a9a", ro="#8a9098"),
}


def system_prefers_dark():
    """True se o sistema operacional está configurado para o modo escuro."""
    try:
        if os.name == "nt":
            import winreg
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                               r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
        if sys.platform == "darwin":
            r = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"],
                               capture_output=True, text=True, timeout=3)
            return "dark" in r.stdout.lower()
    except Exception:
        pass
    return False


# ----------------------------------------------------------------------------
# Scripts (AI): pasted from an AI (ChatGPT, Claude, Gemini...) and run here
# ----------------------------------------------------------------------------
SCRIPT_MODE_KEYS = ("exiftool", "python")


def script_modes(lang=None):
    return {k: tr(f"script.mode.{k}", lang=lang) for k in SCRIPT_MODE_KEYS}


SCRIPT_MODES = {"exiftool": "ExifTool (commands)", "python": "Python (advanced)"}


class ScriptError(Exception):
    pass


class ScriptCancelled(Exception):
    pass


ET_PREFIX = re.compile(
    r"^(?:PS>\s*|[$>]\s*)?(?:&\s*)?(?:\.[\\/])?exiftool(?:\(-k\))?(?:\.exe)?(?=\s|$)", re.I)

# ExifTool options that consume the next argument (e.g. -TagsFromFile source.jpg)
VALUE_OPTS = {"tagsfromfile", "if", "o", "w", "ext", "x", "charset", "api", "i", "p", "sep",
              "listitem", "fileorder", "lang", "srcfile", "d", "config", "use", "wm", "userparam"}

_MULTI_OPT = re.compile(r"\s-[A-Za-z@][\w:\-*]*\s*(?:=|<|>|\+=|-=)")
_QUOTED_VAL = re.compile(r"=\s*[\"']")
_TAG_LINE = re.compile(r"^[A-Za-z][\w\-]*(?::[\w\-*]+)?\s*(?:=|<|>|\+=|-=)")

_RE_BLOCK = re.compile(r"^-(?:execute\d*|stay_open\b.*|@)$", re.I)
_RE_OVERWRITE = re.compile(r"^-overwrite_original(?:_in_place)?$", re.I)
_RE_MOVE = re.compile(r"^-(?:[\w\-]+:)?(?:filename|directory|testname)\s*(?:=|<|\+=|-=|\+<|-<)", re.I)
_RE_BACKUPS = re.compile(r"^-(?:delete_original!?|restore_original)$", re.I)
_RE_WIPE = re.compile(r"^-(?:[\w\-]+:)?all\s*=\s*$", re.I)
_RE_OUT = re.compile(r"^-(?:w\+?|o)$", re.I)


def _opt_base(tok):
    return tok.lower().lstrip("-").rstrip("+-")


def _shell_tokens(line):
    if re.search(r"[A-Za-z]:\\", line):          # caminhos do Windows: preserva as barras
        line = line.replace("\\", "\\\\")
    return shlex.split(line, posix=True)


def _clean_tokens(toks, notes, lang=None):
    out, k = [], 0
    while k < len(toks):
        t = toks[k]
        k += 1
        if t.startswith("-") and len(t) > 1:
            out.append(t)
            if "=" not in t and "<" not in t and _opt_base(t) in VALUE_OPTS and k < len(toks):
                out.append(toks[k])
                k += 1
        else:
            notes.append(tr("script.parse.ignored_arg", lang=lang, token=t))
    return out


def parse_et_script(text, lang=None):
    """Parse an AI script into ExifTool commands. Returns (cmds, notes)."""
    notes, cmds, cur, lines = [], [], [], []
    for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        s = ln.strip()
        if not s.startswith("```"):
            lines.append(s)
    i = 0
    while i < len(lines):
        s = lines[i]
        i += 1
        if not s or s.startswith(("#", "//", "::")) or s.lower().startswith("rem "):
            continue
        if ET_PREFIX.match(s):
            while s.endswith(("\\", "`", "^")) and i < len(lines):   # line continuation
                s = s[:-1].rstrip() + " " + lines[i]
                i += 1
            if cur:
                cmds.append(cur)
            rest = ET_PREFIX.sub("", s, count=1).strip()
            try:
                cur = _clean_tokens(_shell_tokens(rest), notes, lang=lang)
            except ValueError:
                raise ScriptError(tr("script.parse.unclosed_quotes", lang=lang, line=s))
            continue
        if s.startswith("-"):
            if _QUOTED_VAL.search(s) or _MULTI_OPT.search(s):
                try:
                    cur.extend(_clean_tokens(_shell_tokens(s), notes, lang=lang))
                except ValueError:
                    cur.append(s)
            else:
                first, _, rest = s.partition(" ")
                if rest and "=" not in first and _opt_base(first) in VALUE_OPTS:
                    cur.extend([first, rest.strip()])
                else:
                    cur.append(s)
        elif _TAG_LINE.match(s):
            cur.append("-" + s)
        else:
            notes.append(tr("script.parse.ignored_line", lang=lang, line=s[:90]))
    if cur:
        cmds.append(cur)
    return [c for c in cmds if c], notes


def analyze_et_cmds(cmds, lang=None):
    """Return (clean_cmds, warnings, blocked)."""
    clean, warns, blocks = [], [], []
    for args in cmds:
        out = []
        for a in args:
            if _RE_BLOCK.match(a):
                blocks.append(a)
                continue
            if _RE_OVERWRITE.match(a):
                warns.append(tr("script.analyze.removed_overwrite", lang=lang, arg=a))
                continue
            if _RE_MOVE.match(a):
                warns.append(tr("script.analyze.move", lang=lang, arg=a))
            elif _RE_BACKUPS.match(a):
                warns.append(tr("script.analyze.backups", lang=lang, arg=a))
            elif _RE_WIPE.match(a):
                warns.append(tr("script.analyze.wipe", lang=lang, arg=a))
            elif _RE_OUT.match(a):
                warns.append(tr("script.analyze.output", lang=lang, arg=a))
            out.append(a)
        if out:
            clean.append(out)
    return clean, list(dict.fromkeys(warns)), list(dict.fromkeys(blocks))


def has_move_args(cmds):
    return any(_RE_MOVE.match(a) for c in cmds for a in c)


def strip_move_args(cmds):
    return [[a for a in c if not _RE_MOVE.match(a)] for c in cmds]


def touches_file_dates(cmds):
    return any(re.search(r"filemodifydate|filecreatedate", a, re.I) for c in cmds for a in c)


def fmt_cmd(args):
    return "exiftool " + " ".join(f'"{a}"' if (" " in a or not a) else a for a in args)


def plan_text(cmds, warns, notes, lang=None):
    out = []
    for i, c in enumerate(cmds, 1):
        out.append(tr("script.plan.cmd", lang=lang, i=i, cmd=fmt_cmd(c)))
    if warns:
        out += ["", tr("script.plan.warnings", lang=lang)] + [f"  • {w}" for w in warns]
    if notes:
        out += ["", tr("script.plan.notes", lang=lang)] + [f"  • {n}" for n in notes[:12]]
    return "\n".join(out)


IGNORE_DIFF = {"System:FileAccessDate", "System:FileInodeChangeDate", "System:FilePermissions",
               "System:Directory", "System:FileSize", "System:FileModifyDate",
               "System:FileCreateDate", "System:FileName", "ExifTool:ExifToolVersion",
               "File:CurrentIPTCDigest"}


def diff_meta(old, new, ignore=IGNORE_DIFF):
    added = {k: v for k, v in new.items() if k not in old and k not in ignore}
    removed = {k: v for k, v in old.items() if k not in new and k not in ignore}
    changed = {k: (old[k], v) for k, v in new.items()
               if k in old and old[k] != v and k not in ignore}
    return added, changed, removed


def _short(v, n=110):
    v = str(v).replace("\r", " ").replace("\n", " ⏎ ")
    return v if len(v) <= n else v[:n] + "…"


def format_diff_report(report, max_per_file=60, lang=None):
    out = []
    for path, added, changed, removed in report:
        n = len(added) + len(changed) + len(removed)
        summary = (tr("script.diff.counts", lang=lang, added=len(added),
                      changed=len(changed), removed=len(removed))
                   if n else tr("script.diff.none", lang=lang))
        out.append(f"> {os.path.basename(path)}: {summary}")
        lines = [f"    + {k} = {_short(v)}" for k, v in sorted(added.items())]
        lines += [f"    ~ {k}: {_short(a)}  ->  {_short(b)}" for k, (a, b) in sorted(changed.items())]
        lines += [f"    - {k}   {tr('script.diff.was', lang=lang, val=_short(v))}"
                  for k, v in sorted(removed.items())]
        out += lines[:max_per_file]
        if len(lines) > max_per_file:
            out.append(tr("script.diff.omitted", lang=lang, count=len(lines) - max_per_file))
    return "\n".join(out)


def simulate_et_script(et, cmds, paths, opts, max_files=25, max_mb=400, lang=None):
    """Apply script to temporary COPIES and compare metadata before/after."""
    paths = list(paths)[:max_files]
    total = 0
    for p in paths:
        try:
            total += os.path.getsize(p)
        except OSError:
            pass
    if total > max_mb * 1024 * 1024:
        raise ScriptError(tr("script.sim.size_limit", lang=lang,
                             total_mb=total // (1024 * 1024), max_mb=max_mb))
    cmds = strip_move_args(cmds)
    joined = " ".join(" ".join(c) for c in cmds).lower()
    ignore = set(IGNORE_DIFF)
    if "filemodifydate" in joined:
        ignore.discard("System:FileModifyDate")
    if "filecreatedate" in joined:
        ignore.discard("System:FileCreateDate")
    sim_opts = [o for o in opts if o not in ("-P", "-overwrite_original")] + ["-P", "-overwrite_original"]
    tmp = tempfile.mkdtemp(prefix="exgui_sim_")
    try:
        copies = []
        for i, p in enumerate(paths):
            d = os.path.join(tmp, f"{i:04d}")
            os.makedirs(d)
            c = os.path.join(d, os.path.basename(p))
            shutil.copy2(p, c)
            copies.append(c)
        before = et.read(copies)
        outs = []
        for args in cmds:
            rc, so, se = et.run_text(sim_opts + ensure_iptc_utf8(args) + copies)
            outs.append((args, so, se))
        after = et.read(copies)
        report = []
        for p, c in zip(paths, copies):
            k = pkey(c)
            a, ch, r = diff_meta(before.get(k, {}).get("all", {}),
                                 after.get(k, {}).get("all", {}), ignore)
            report.append((p, a, ch, r))
        return report, outs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---- Python: safety scan (advisory warning to user; not a sandbox) ----
_PY_IMPORT_WARN = {"subprocess": "script.py.warn.subprocess", "socket": "script.py.warn.net",
                   "urllib": "script.py.warn.net", "http": "script.py.warn.net",
                   "requests": "script.py.warn.net", "ftplib": "script.py.warn.net",
                   "smtplib": "script.py.warn.mail", "ctypes": "script.py.warn.ctypes",
                   "shutil": "script.py.warn.shutil", "webbrowser": "script.py.warn.webbrowser",
                   "pickle": "script.py.warn.pickle", "winreg": "script.py.warn.winreg"}
_PY_CALL_WARN = {"os.remove": "script.py.warn.rm_file", "os.unlink": "script.py.warn.rm_file",
                 "os.rmdir": "script.py.warn.rm_dir", "os.removedirs": "script.py.warn.rm_dir",
                 "os.rename": "script.py.warn.mv_file", "os.replace": "script.py.warn.mv_file",
                 "os.system": "script.py.warn.sys_cmd", "os.popen": "script.py.warn.sys_cmd",
                 "os.startfile": "script.py.warn.open_file", "eval": "script.py.warn.dyn_code",
                 "exec": "script.py.warn.dyn_code", "compile": "script.py.warn.dyn_code",
                 "__import__": "script.py.warn.dyn_import"}
_PY_ATTR_WARN = {"unlink": "script.py.warn.rm_file", "rmdir": "script.py.warn.rm_dir",
                 "rmtree": "script.py.warn.rm_dir", "write_text": "script.py.warn.wr_file",
                 "write_bytes": "script.py.warn.wr_file", "rename": "script.py.warn.mv_file",
                 "touch": "script.py.warn.mk_file"}


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def scan_python(code, lang=None):
    """Return (warnings, syntax_error)."""
    try:
        tree = ast.parse(code, "<script>")
    except SyntaxError as e:
        return [], tr("script.py.warn.syntax_err", lang=lang, line=e.lineno, msg=e.msg)
    found = {}

    def add(line, msg):
        found.setdefault(msg, line)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                r = a.name.split(".")[0]
                if r in _PY_IMPORT_WARN:
                    add(node.lineno, f"import {a.name}: {tr(_PY_IMPORT_WARN[r], lang=lang)}")
        elif isinstance(node, ast.ImportFrom):
            r = (node.module or "").split(".")[0]
            if r in _PY_IMPORT_WARN:
                add(node.lineno, f"from {node.module} import ...: {tr(_PY_IMPORT_WARN[r], lang=lang)}")
        elif isinstance(node, ast.Call):
            name = _dotted(node.func)
            if name in _PY_CALL_WARN:
                add(node.lineno, f"{name}(): {tr(_PY_CALL_WARN[name], lang=lang)}")
            elif name == "open":
                mode = ""
                if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                    mode = str(node.args[1].value)
                for kw in node.keywords:
                    if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                        mode = str(kw.value.value)
                if any(c in mode for c in "wax+"):
                    add(node.lineno, tr("script.py.warn.open_write", lang=lang))
            elif isinstance(node.func, ast.Attribute) and node.func.attr in _PY_ATTR_WARN:
                add(node.lineno, f".{node.func.attr}(): {tr(_PY_ATTR_WARN[node.func.attr], lang=lang)}")
    return [tr("script.py.warn.line", lang=lang, line=ln, msg=m)
            for m, ln in sorted(found.items(), key=lambda kv: kv[1])], None


class TagDict(dict):
    """Tags de um arquivo. Aceita 'Artist' ou 'IFD0:Artist'."""

    def __missing__(self, key):
        k = str(key).lower()
        for kk, v in self.items():
            kl = kk.lower()
            if kl == k or kl.endswith(":" + k):
                return v
        raise KeyError(key)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def __contains__(self, key):
        return self.get(key) is not None


class ScriptEnv:
    """Funções oferecidas aos scripts Python (nada aqui toca na interface)."""

    def __init__(self, et, files, opts, emit, cancel):
        self._et = et
        self.files = list(files)
        self._opts = list(opts)
        self._emit = emit
        self._cancel = cancel

    def _targets(self, files):
        if self._cancel.is_set():
            raise ScriptCancelled()
        if files is None:
            return list(self.files)
        if isinstance(files, (str, os.PathLike)):
            return [str(files)]
        return [str(f) for f in files]

    def _opts_for(self, args):
        if any(re.search(r"filemodifydate|filecreatedate", a, re.I) for a in args):
            return [o for o in self._opts if o != "-P"]
        return self._opts

    def run(self, *args, files=None):
        """et(...): roda o ExifTool com estes argumentos (nos arquivos selecionados por padrão)."""
        targets = self._targets(files)
        args = [str(a) for a in args]
        if not targets:
            return types.SimpleNamespace(returncode=0, ok=True, stdout="", stderr="")
        rc, so, se = self._et.run_text(self._opts_for(args) + ensure_iptc_utf8(args) + targets)
        if se.strip():
            self._emit(se.strip() + "\n")
        return types.SimpleNamespace(returncode=rc, ok=(rc == 0), stdout=so, stderr=se)

    def meta(self, path=None):
        """meta(caminho): todas as tags do arquivo (lidas agora)."""
        self._targets(None)
        p = str(path) if path else (self.files[0] if self.files else None)
        if not p:
            return TagDict()
        return TagDict(self._et.read([p]).get(pkey(p), {}).get("all", {}))

    def set_tags(self, tags, files=None):
        """set_tags({'XMP-dc:Creator': 'Fulano', 'XMP-dc:Subject': ['a', 'b']}, files=[...])"""
        targets = self._targets(files)
        args = []
        for k, v in tags.items():
            k = str(k).lstrip("-")
            if v is None:
                args.append(f"-{k}=")
            elif isinstance(v, (list, tuple, set)):
                items = [str(i) for i in v]      # '=' repetido substitui a lista inteira
                args += [f"-{k}={esc(i)}" for i in items] if items else [f"-{k}="]
            else:
                args.append(f"-{k}={esc(str(v))}")
        if not targets or not args:
            return types.SimpleNamespace(returncode=0, ok=True, stdout="", stderr="")
        rc, so, se = self._et.run_text(["-E"] + self._opts_for(args) + ensure_iptc_utf8(args) + targets)
        if se.strip():
            self._emit(se.strip() + "\n")
        return types.SimpleNamespace(returncode=rc, ok=(rc == 0), stdout=so, stderr=se)

    def log(self, *a, sep=" "):
        self._emit(sep.join(str(x) for x in a) + "\n")


class _Emitter:
    def __init__(self, emit):
        self._emit = emit

    def write(self, s):
        if s:
            self._emit(s)
        return len(s or "")

    def flush(self):
        pass

    def isatty(self):
        return False


def run_python_script(code, env, emit, lang=None):
    """Run Python script (in worker thread). Return True if finished without error."""
    ns = {"__name__": "__exif_script__", "files": list(env.files), "et": env.run,
          "meta": env.meta, "set_tags": env.set_tags, "log": env.log,
          "os": os, "re": re, "json": json, "datetime": datetime, "math": math,
          "random": random, "Path": Path}
    em = _Emitter(emit)
    ns["print"] = lambda *a, sep=" ", end="\n", **kw: em.write(sep.join(str(x) for x in a) + end)
    try:
        with contextlib.redirect_stdout(em), contextlib.redirect_stderr(em):
            exec(compile(code, "<script>", "exec"), ns)
        return True
    except ScriptCancelled:
        emit(tr("script.py.stopped", lang=lang))
        return False
    except SystemExit:
        return True
    except BaseException as e:  # noqa: BLE001
        tb = traceback.extract_tb(e.__traceback__)
        ln = next((f.lineno for f in reversed(tb) if f.filename == "<script>"), None)
        line_part = tr("script.py.line_part", lang=lang, line=ln) if ln else ""
        emit(tr("script.py.error_line", lang=lang, etype=type(e).__name__, err=e, line_part=line_part))
        return False


def build_ai_prompt(mode, instruction, names, n_sel, tags, include_values, et_version, lang=None):
    modes = script_modes(lang=lang)
    L = [tr("script.prompt.intro", lang=lang, et_version=et_version),
         "", tr("script.prompt.goal_hdr", lang=lang), instruction.strip(), "",
         tr("script.prompt.fmt_hdr", lang=lang, mode=modes[mode])]
    if mode == "exiftool":
        L += [tr(f"script.prompt.et.{i}", lang=lang) for i in range(1, 9)]
    else:
        L += [tr(f"script.prompt.py.{i}", lang=lang) for i in range(1, 5)]
    names_text = (", ".join(names) + (" …" if n_sel > len(names) else "")) if names else tr("script.prompt.none_yet", lang=lang)
    L += ["", tr("script.prompt.ctx_hdr", lang=lang),
          tr("script.prompt.sel_files", lang=lang, n_sel=n_sel, names=names_text)]
    vis = [(k, v) for k, v in (tags or {}).items() if not k.startswith(("ExifTool:", "System:", "File:"))]
    if vis:
        if include_values:
            L.append(tr("script.prompt.first_vals", lang=lang))
            L += [f"{k} = {str(v)[:160]}" for k, v in vis[:120]]
        else:
            L.append(tr("script.prompt.first_tags", lang=lang, tags=", ".join(k for k, _ in vis[:200])))
    return "\n".join(L)


def script_examples(lang=None):
    y = datetime.date.today().year
    modes = ("exiftool", "exiftool", "exiftool", "exiftool", "python", "python")
    out = []
    for idx, m in enumerate(modes, 1):
        code = tr(f"script.ex{idx}.code", lang=lang)
        if "{year}" in code:
            code = code.format(year=y)
        out.append({"title": tr(f"script.ex{idx}.title", lang=lang), "mode": m, "code": code})
    return out


# ----------------------------------------------------------------------------
# Configuração
# ----------------------------------------------------------------------------
DEFAULT_CFG = {"backup": True, "preserve_date": True, "ignore_minor": True,
               "recursive": True, "geometry": "1220x780", "presets": {},
               "exiftool_path": "", "last_dir": "",
               "theme": "system", "language": "system",
               "scripts": {}, "script_mode": "exiftool"}


def config_path():
    d = app_dir()
    try:
        t = os.path.join(d, ".exgui_write_test")
        with open(t, "w") as f:
            f.write("x")
        os.remove(t)
        return os.path.join(d, "exif_gui_config.json")
    except Exception:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        d2 = os.path.join(base, "ExifToolGUI")
        os.makedirs(d2, exist_ok=True)
        return os.path.join(d2, "exif_gui_config.json")


def load_cfg():
    p = config_path()
    cfg = dict(DEFAULT_CFG)
    try:
        with open(p, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg, p


def save_cfg(cfg, p):
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Interface
# ----------------------------------------------------------------------------
class VarAcc:
    def __init__(self, var):
        self.var = var

    def get(self):
        return self.var.get()

    def set(self, v):
        self.var.set(v)


class TextAcc:
    def __init__(self, w):
        self.w = w

    def get(self):
        return self.w.get("1.0", "end-1c")

    def set(self, v):
        self.w.delete("1.0", "end")
        self.w.insert("1.0", v)


class App:
    def __init__(self, et, cfg, cfgpath):
        self.et = et
        self.cfg = cfg
        self.cfgpath = cfgpath
        self.items = {}       # iid -> caminho
        self.key2iid = {}     # pkey -> iid
        self.meta = {}        # pkey -> meta
        self.current = []     # caminhos carregados no editor
        self.pending_set = {}
        self.pending_del = set()
        self.pending_renames = {}  # pkey -> nome sem extensão, ainda não salvo
        self.filename_orig = ""
        self._save_widget_states = []
        self.orig = {}
        self.acc = {}
        self.q = queue.Queue()
        self.busy = 0
        self._suppress = False
        self._ptoken = 0
        self._photo = None
        self._counter = 0
        self.out_q = queue.Queue()      # saída dos scripts (thread -> interface)
        self._script_cancel = None
        self._script_tid = {}
        self.theme_name = "light"
        self.lang_setting = normalize_language_setting(cfg.get("language", "system"))
        self.cfg["language"] = self.lang_setting
        self.lang = resolve_language(self.lang_setting)
        set_language(self.lang)

        try:
            if os.name == "nt":
                import ctypes
                try:
                    ctypes.windll.shcore.SetProcessDpiAwareness(1)
                except Exception:
                    ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

        if os.name == 'nt':
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('ExifToolGUI.Desktop.1')
            except Exception:
                pass
        self.root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
        icon_dir = os.path.join(bundle_dir(), 'assets')
        try:
            self.root.iconbitmap(default=os.path.join(icon_dir, 'app.ico'))
            self._app_icon = tk.PhotoImage(file=os.path.join(icon_dir, 'app.png'))
            self.root.iconphoto(True, self._app_icon)
        except tk.TclError:
            pass
        self.var_backup = tk.BooleanVar(value=cfg["backup"])
        self.var_preserve = tk.BooleanVar(value=cfg["preserve_date"])
        self.var_minor = tk.BooleanVar(value=cfg["ignore_minor"])
        self.var_recursive = tk.BooleanVar(value=cfg["recursive"])
        self.tag_filter = tk.StringVar()
        self.only_edit = tk.BooleanVar(value=False)
        self.var_theme = tk.StringVar(value=cfg.get("theme", "system"))
        self.var_language = tk.StringVar(value=self.lang_setting)
        self.var_prompt_vals = tk.BooleanVar(value=False)
        self.var_filename = tk.StringVar()
        self.var_extension = tk.StringVar()
        self.var_rename_hint = tk.StringVar(value=self.tr("main.filename.hint_none"))
        self._native_theme = ttk.Style(self.root).theme_use()
        self._build_ui()
        self.apply_theme()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(80, self._poll)
        self.root.after(400, self._poll_dirty)
        self.et_ver = self.et.version()
        self._log(self.tr("log.initial_et", path=self.et.path, ver=self.et_ver))

    def tr(self, key, **kwargs):
        return tr(key, lang=self.lang, **kwargs)

    # ---------- construção da interface ----------
    def _build_ui(self):
        r = self.root
        r.title(f"{APP_NAME} {APP_VERSION}")
        r.geometry(self.cfg.get("geometry", "1220x780"))
        r.minsize(1120, 600)
        self._build_menu()

        tb = ttk.Frame(r)
        tb.pack(fill="x", padx=6, pady=(6, 2))
        for text, cmd in [(self.tr("toolbar.add_files"), self.cmd_add_files),
                          (self.tr("toolbar.add_folder"), self.cmd_add_folder),
                          (self.tr("toolbar.save"), self.cmd_save),
                          (self.tr("toolbar.reload"), self.cmd_reload),
                          (self.tr("toolbar.clone"), self.cmd_clone),
                          (self.tr("toolbar.shift_dates"), self.cmd_shift_dates),
                          (self.tr("toolbar.clean_ai"), lambda: self.cmd_clean("ai")),
                          (self.tr("toolbar.clean_deep"), lambda: self.cmd_clean("deep")),
                          (self.tr("toolbar.verify"), self.cmd_verify)]:
            ttk.Button(tb, text=text, command=cmd).pack(side="left", padx=2)
        self.btn_theme = ttk.Button(tb, text=self.tr("toolbar.dark_mode"), width=12, command=self.toggle_theme)
        self.btn_theme.pack(side="right", padx=2)

        sb = ttk.Frame(r)
        sb.pack(side="bottom", fill="x")
        self.status_var = tk.StringVar(value=self.tr("status.initial"))
        ttk.Label(sb, textvariable=self.status_var, anchor="w").pack(side="left", fill="x",
                                                                    expand=True, padx=6, pady=3)
        self.pbar = ttk.Progressbar(sb, mode="indeterminate", length=120)
        self.opt_var = tk.StringVar()
        ttk.Label(sb, textvariable=self.opt_var, style="Muted.TLabel").pack(side="right", padx=8)
        self._update_opt_label()

        pw = ttk.PanedWindow(r, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=6, pady=4)
        left = ttk.Frame(pw)
        right = ttk.Frame(pw)
        pw.add(left, weight=1)
        pw.add(right, weight=4)

        # --- lista de arquivos
        lf = ttk.Frame(left)
        lf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(lf, columns=("name", "size"), show="headings",
                                 selectmode="extended", height=12)
        self.tree.heading("name", text=self.tr("tree.col.file"))
        self.tree.heading("size", text=self.tr("tree.col.size"))
        self.tree.column("name", width=190, anchor="w")
        self.tree.column("size", width=70, anchor="e", stretch=False)
        vs = ttk.Scrollbar(lf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vs.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Delete>", lambda e: self.cmd_remove_selected())
        self.tree.bind("<Button-3>", self._list_menu)
        self.tree.bind("<F2>", lambda e: self.cmd_rename())
        self.hint = tk.Label(self.tree, text=self.tr("tree.drop_hint"),
                             bg="white", fg="#999", font=("Segoe UI", 12))
        self.hint.place(relx=0.5, rely=0.5, anchor="center")

        pv = ttk.LabelFrame(left, text=self.tr("preview.title"))
        pv.pack(fill="x", pady=(6, 0))
        self.preview = tk.Label(pv, text="", height=12, bg="#f4f4f4", fg="#888")
        self.preview.pack(fill="x", padx=4, pady=4)
        self.info_var = tk.StringVar()
        ttk.Label(pv, textvariable=self.info_var, justify="left", style="Muted.TLabel",
                  wraplength=260).pack(fill="x", padx=6, pady=(0, 6))

        # --- abas
        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True)
        self.tab_main = self._build_main_tab(self.nb)
        self.tab_all = self._build_all_tab(self.nb)
        self.tab_script = self._build_script_tab(self.nb)
        self.log_dialog = tk.Toplevel(self.root)
        self.log_dialog.title(self.tr("log.dialog_title"))
        self.log_dialog.geometry("900x500")
        self.log_dialog.protocol("WM_DELETE_WINDOW", self.log_dialog.withdraw)
        self.tab_log = self._build_log_tab(self.log_dialog)
        self.tab_log.pack(fill="both", expand=True)
        self.log_dialog.withdraw()
        ttk.Button(sb, text=self.tr("status.log_btn"), command=self.show_log).pack(side="right", padx=6)
        self.nb.add(self.tab_main, text=self.tr("tabs.main"))
        self.nb.add(self.tab_all, text=self.tr("tabs.all"))
        self.nb.add(self.tab_script, text=self.tr("tabs.scripts"))

        r.bind_all("<Control-s>", lambda e: self.cmd_save())
        r.bind_all("<Control-o>", lambda e: self.cmd_add_files())
        r.bind_all("<F5>", lambda e: self.cmd_reload())
        r.bind_all("<MouseWheel>", self._global_wheel)

        if HAS_DND:
            for w in (r, self.tree, self.hint, self.preview, self.nb):
                try:
                    w.drop_target_register(DND_FILES)
                    w.dnd_bind("<<Drop>>", self._on_drop)
                except Exception:
                    pass

    def _build_menu(self):
        r = self.root
        m = tk.Menu(r)
        r.config(menu=m)
        mf = tk.Menu(m, tearoff=0)
        m.add_cascade(label=self.tr("menu.file"), menu=mf)
        mf.add_command(label=self.tr("menu.file.add_files"), command=self.cmd_add_files)
        mf.add_command(label=self.tr("menu.file.add_folder"), command=self.cmd_add_folder)
        mf.add_separator()
        mf.add_command(label=self.tr("menu.file.save"), command=self.cmd_save)
        mf.add_command(label=self.tr("menu.file.reload"), command=self.cmd_reload)
        mf.add_command(label=self.tr("menu.file.rename"), command=self.cmd_rename)
        mf.add_separator()
        mf.add_command(label=self.tr("menu.file.remove"), command=self.cmd_remove_selected)
        mf.add_command(label=self.tr("menu.file.clear"), command=self.cmd_clear_list)
        mf.add_separator()
        mf.add_command(label=self.tr("menu.file.export_json"), command=lambda: self.cmd_export("json"))
        mf.add_command(label=self.tr("menu.file.export_csv"), command=lambda: self.cmd_export("csv"))
        mf.add_command(label=self.tr("menu.file.export_txt"), command=lambda: self.cmd_export("txt"))
        mf.add_separator()
        mf.add_command(label=self.tr("menu.file.exit"), command=self.on_close)

        mt = tk.Menu(m, tearoff=0)
        m.add_cascade(label=self.tr("menu.tools"), menu=mt)
        mt.add_command(label=self.tr("menu.tools.clone"), command=self.cmd_clone)
        mt.add_command(label=self.tr("menu.tools.shift_dates"), command=self.cmd_shift_dates)
        mt.add_command(label=self.tr("menu.tools.sync_dates"), command=self.cmd_sync_dates)
        mt.add_separator()
        mt.add_command(label=self.tr("menu.tools.remove_gps"), command=self.cmd_remove_gps)
        mt.add_command(label=self.tr("menu.tools.strip_all"), command=self.cmd_strip_all)
        mt.add_command(label=self.tr("menu.tools.clean_ai"),
                       command=lambda: self.cmd_clean("ai"))
        mt.add_command(label=self.tr("menu.tools.clean_deep"),
                       command=lambda: self.cmd_clean("deep"))
        mt.add_command(label=self.tr("menu.tools.verify"), command=self.cmd_verify)
        mt.add_separator()
        mt.add_command(label=self.tr("menu.tools.del_backups"), command=self.cmd_delete_backups)
        mt.add_command(label=self.tr("menu.tools.restore_backups"), command=self.cmd_restore_backups)
        mt.add_separator()
        mt.add_command(label=self.tr("menu.tools.scripts"), command=lambda: self.nb.select(self.tab_script))

        ms = tk.Menu(m, tearoff=0)
        m.add_cascade(label=self.tr("menu.signature"), menu=ms)
        self.preset_menu = ms
        ms.configure(postcommand=self._rebuild_preset_menu)

        mo = tk.Menu(m, tearoff=0)
        m.add_cascade(label=self.tr("menu.options"), menu=mo)
        mo.add_checkbutton(label=self.tr("menu.options.backup"),
                           variable=self.var_backup, command=self._opts_changed)
        mo.add_checkbutton(label=self.tr("menu.options.preserve"),
                           variable=self.var_preserve, command=self._opts_changed)
        mo.add_checkbutton(label=self.tr("menu.options.minor"),
                           variable=self.var_minor, command=self._opts_changed)
        mo.add_checkbutton(label=self.tr("menu.options.recursive"),
                           variable=self.var_recursive, command=self._opts_changed)
        mo.add_separator()
        mth = tk.Menu(mo, tearoff=0)
        mo.add_cascade(label=self.tr("menu.options.theme"), menu=mth)
        for lab, val in ((self.tr("menu.options.theme_system"), "system"),
                         (self.tr("menu.options.theme_light"), "light"),
                         (self.tr("menu.options.theme_dark"), "dark")):
            mth.add_radiobutton(label=lab, value=val, variable=self.var_theme,
                                command=self._theme_changed)
        mlg = tk.Menu(mo, tearoff=0)
        mo.add_cascade(label=self.tr("menu.options.language"), menu=mlg)
        mlg.add_radiobutton(label=self.tr("menu.options.lang_system"), value="system",
                            variable=self.var_language, command=self._language_changed)
        mlg.add_separator()
        for code in available_languages():
            mlg.add_radiobutton(label=language_display_name(code), value=code,
                                variable=self.var_language, command=self._language_changed)

        mh = tk.Menu(m, tearoff=0)
        m.add_cascade(label=self.tr("menu.help"), menu=mh)
        mh.add_command(label=self.tr("menu.help.about"), command=self.cmd_about)

    def _build_main_tab(self, parent):
        outer = ttk.Frame(parent)
        self.sel_info = ttk.Label(outer, text=self.tr("main.sel.none"), style="Muted.TLabel")
        self.sel_info.pack(fill="x", padx=8, pady=(6, 2))
        names = ttk.LabelFrame(outer, text=self.tr("main.filename.frame"))
        names.pack(fill="x", padx=8, pady=(4, 6))
        names.columnconfigure(1, weight=1)
        ttk.Label(names, text=self.tr("main.filename.label")).grid(row=0, column=0, padx=8, pady=5)
        self.filename_entry = ttk.Entry(names, textvariable=self.var_filename, state="disabled")
        self.filename_entry.grid(row=0, column=1, sticky="ew", pady=5)
        ttk.Label(names, textvariable=self.var_extension).grid(row=0, column=2, padx=8)
        self.rename_batch_button = ttk.Button(names, text=self.tr("main.filename.batch_btn"),
                                              command=self.cmd_rename_batch, state="disabled")
        self.rename_batch_button.grid(row=0, column=3, padx=(0, 8), pady=5)
        ttk.Label(names, textvariable=self.var_rename_hint, style="Hint.TLabel",
                  wraplength=650).grid(row=1, column=0, columnspan=4,
                                       sticky="w", padx=8, pady=(0, 5))
        canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0)
        vs = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.main_canvas = canvas
        inner.columnconfigure(0, weight=1)

        text_font = tkfont.nametofont("TkTextFont")
        row = 0
        for sec_key, ids in SECTIONS:
            lf = ttk.LabelFrame(inner, text=self.tr(sec_key))
            lf.grid(row=row, column=0, sticky="ew", padx=8, pady=5)
            lf.columnconfigure(0, minsize=215)
            lf.columnconfigure(1, weight=1)
            lf.columnconfigure(2, minsize=122)
            row += 1
            r = 0
            for fid in ids:
                f = FIELD_BY_ID[fid]
                ttk.Label(lf, text=field_label(fid, lang=self.lang)).grid(
                    row=r, column=0, sticky="nw", padx=(8, 8), pady=3)
                kind = f["kind"]
                if kind == "multiline":
                    w = tk.Text(lf, height=3, wrap="word", undo=True, font=text_font,
                                relief="solid", borderwidth=1)
                    acc = TextAcc(w)
                elif kind == "rating":
                    var = tk.StringVar()
                    w = ttk.Combobox(lf, textvariable=var, values=["", "0", "1", "2", "3", "4", "5"],
                                     state="readonly", width=6)
                    w.bind("<MouseWheel>", lambda e: "break")
                    acc = VarAcc(var)
                else:
                    var = tk.StringVar()
                    w = ttk.Entry(lf, textvariable=var)
                    acc = VarAcc(var)
                w.grid(row=r, column=1, sticky="ew" if kind != "rating" else "w", padx=(0, 6), pady=3)
                self.acc[fid] = acc
                extra = None
                if fid == "copyright":
                    extra = ttk.Button(lf, text=self.tr("main.btn.copyright"), width=15, command=self._fill_copyright)
                elif fid == "gps_lat":
                    extra = ttk.Button(lf, text=self.tr("main.btn.open_map"), width=15, command=self._open_map)
                elif fid == "gps_lon":
                    extra = ttk.Button(lf, text=self.tr("main.btn.clear_gps"), width=15, command=self._clear_gps_fields)
                if extra:
                    extra.grid(row=r, column=2, padx=(0, 8), pady=3)
                hint = field_hint(fid, lang=self.lang)
                if hint:
                    r += 1
                    ttk.Label(lf, text=hint, style="Hint.TLabel"
                              ).grid(row=r, column=1, sticky="w", pady=(0, 2))
                r += 1
        ttk.Frame(inner, height=20).grid(row=row, column=0)
        return outer

    def _build_all_tab(self, parent):
        fr = ttk.Frame(parent)
        top = ttk.Frame(fr)
        top.pack(fill="x", padx=6, pady=6)
        ttk.Label(top, text=self.tr("all.filter")).pack(side="left")
        e = ttk.Entry(top, textvariable=self.tag_filter, width=28)
        e.pack(side="left", padx=4)
        self.tag_filter.trace_add("write", lambda *a: self.refresh_tags_table())
        ttk.Checkbutton(top, text=self.tr("all.only_editable"), variable=self.only_edit,
                        command=self.refresh_tags_table).pack(side="left", padx=6)
        ttk.Button(top, text=self.tr("all.undo_pending"), command=self.undo_pending).pack(side="right", padx=2)
        ttk.Button(top, text=self.tr("all.delete_tag"), command=self.tag_delete).pack(side="right", padx=2)
        ttk.Button(top, text=self.tr("all.add_tag"), command=self.tag_add).pack(side="right", padx=2)
        ttk.Button(top, text=self.tr("all.edit_value"), command=self.tag_edit).pack(side="right", padx=2)
        self.all_info = ttk.Label(fr, text="", style="Muted.TLabel")
        self.all_info.pack(fill="x", padx=8)
        tf = ttk.Frame(fr)
        tf.pack(fill="both", expand=True, padx=6, pady=6)
        self.ttree = ttk.Treeview(tf, columns=("group", "tag", "value"), show="headings",
                                  selectmode="extended")
        self.ttree.heading("group", text=self.tr("all.col.group"))
        self.ttree.heading("tag", text=self.tr("all.col.tag"))
        self.ttree.heading("value", text=self.tr("all.col.value"))
        self.ttree.column("group", width=120, anchor="w", stretch=False)
        self.ttree.column("tag", width=200, anchor="w", stretch=False)
        self.ttree.column("value", width=520, anchor="w")
        vs = ttk.Scrollbar(tf, orient="vertical", command=self.ttree.yview)
        hs = ttk.Scrollbar(tf, orient="horizontal", command=self.ttree.xview)
        self.ttree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.ttree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        tf.rowconfigure(0, weight=1)
        tf.columnconfigure(0, weight=1)
        self.ttree.tag_configure("ro", foreground="#888")
        self.ttree.tag_configure("pending", background="#fff3bf")
        self.ttree.tag_configure("deleted", foreground="#b00", background="#fde8e8")
        self.ttree.bind("<Double-1>", lambda e: self.tag_edit())
        self.ttree.bind("<Delete>", lambda e: self.tag_delete())
        return fr

    def show_log(self):
        self._theme_dialog(self.log_dialog)
        self.log_dialog.deiconify()
        self.log_dialog.lift()

    def export_log(self):
        dest = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=self.tr("log.default_file"))
        if dest:
            try:
                Path(dest).write_text(self.logw.get("1.0", "end-1c"), encoding="utf8")
            except OSError as e:
                messagebox.showerror(self.tr("log.error_title"), str(e))

    def _build_log_tab(self, parent):
        fr = ttk.Frame(parent)
        top = ttk.Frame(fr)
        top.pack(fill="x", padx=6, pady=6)
        ttk.Button(top, text=self.tr("log.export_btn"), command=self.export_log).pack(side="right")
        ttk.Label(top, text=self.tr("log.header")).pack(side="left")
        lf = ttk.Frame(fr)
        lf.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.logw = tk.Text(lf, wrap="word", state="disabled", font=("Consolas", 9))
        vs = ttk.Scrollbar(lf, orient="vertical", command=self.logw.yview)
        self.logw.configure(yscrollcommand=vs.set)
        self.logw.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        return fr

    # ---------- idioma ----------
    def _language_changed(self):
        setting = normalize_language_setting(self.var_language.get())
        self.var_language.set(setting)
        self.cfg["language"] = setting
        save_cfg(self.cfg, self.cfgpath)
        new_lang = resolve_language(setting)
        if new_lang == self.lang:
            return
        if self.busy:
            self.status(self.tr("status.language_busy"))
            return
        self._apply_language_live(new_lang)

    def _apply_language_live(self, new_lang):
        old_multi = multi_value(self.lang)
        new_multi = multi_value(new_lang)
        log_txt = self.logw.get("1.0", "end-1c")
        instr_txt = self.instr_text.get("1.0", "end-1c")
        script_txt = self.script_text.get("1.0", "end-1c")
        script_out_txt = self.script_out.get("1.0", "end-1c")
        try:
            tab_idx = self.nb.index(self.nb.select())
        except Exception:
            tab_idx = 0
        ordered_paths = self.all_paths()
        sel_keys = {pkey(p) for p in self.selected_paths()}
        cur_vals = self.get_values()
        orig_vals = dict(self.orig)
        filename_val = self.var_filename.get()
        filename_orig = self.filename_orig
        pending_set = dict(self.pending_set)
        pending_del = set(self.pending_del)
        pending_renames = dict(self.pending_renames)
        current_paths = list(self.current)
        saved_script_name = self.var_saved.get()

        self.lang = new_lang
        set_language(new_lang)
        self._ptoken += 1
        if getattr(self, "log_dialog", None) is not None:
            try:
                self.log_dialog.destroy()
            except Exception:
                pass
        for w in list(self.root.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        self.acc = {}
        self._build_ui()
        self.apply_theme()

        if log_txt:
            self.logw.configure(state="normal")
            self.logw.insert("1.0", log_txt)
            self.logw.see("end")
            self.logw.configure(state="disabled")
        if instr_txt:
            self.instr_text.insert("1.0", instr_txt)
        if script_txt:
            self._script_set(script_txt)
        if script_out_txt:
            self._script_print(script_out_txt, clear=True)
        if saved_script_name and saved_script_name in self.cfg.get("scripts", {}):
            self.var_saved.set(saved_script_name)

        self.items.clear()
        self.key2iid.clear()
        self._suppress = True
        sel_iids = []
        for p in ordered_paths:
            self._counter += 1
            iid = f"f{self._counter}"
            try:
                size = fmt_size(os.path.getsize(p))
            except OSError:
                size = "?"
            self.tree.insert("", "end", iid=iid, values=(self.display_name(p), size))
            self.items[iid] = p
            self.key2iid[pkey(p)] = iid
            if pkey(p) in sel_keys:
                sel_iids.append(iid)
        if sel_iids:
            self.tree.selection_set(sel_iids)
            self.tree.focus(sel_iids[0])
        self._suppress = False
        self._update_hint()

        self.current = current_paths
        self.pending_set = pending_set
        self.pending_del = pending_del
        self.pending_renames = pending_renames
        self.orig = {k: (new_multi if v == old_multi else v) for k, v in orig_vals.items()}
        for fid, acc in self.acc.items():
            v = cur_vals.get(fid, "")
            acc.set(new_multi if v == old_multi else v)
        self._load_filename()
        if len(self.current) == 1:
            self.filename_orig = filename_orig
            self.var_filename.set(filename_val)
        self._update_rename_hint()
        self._update_sel_info()
        self.refresh_tags_table()
        self._update_info()
        self._update_preview()
        self._update_script_target()
        try:
            self.nb.select(tab_idx)
        except Exception:
            pass
        self.status(self.tr("status.language_changed", name=language_display_name(new_lang)))

    # ---------- tema claro / escuro ----------
    def _resolve_theme(self):
        t = self.cfg.get("theme", "system")
        if t == "system":
            return "dark" if system_prefers_dark() else "light"
        return t if t in PALETTES else "light"

    def _theme_changed(self):
        self.cfg["theme"] = self.var_theme.get()
        save_cfg(self.cfg, self.cfgpath)
        self.apply_theme()

    def toggle_theme(self):
        self.var_theme.set("light" if self.theme_name == "dark" else "dark")
        self._theme_changed()

    def apply_theme(self):
        name = self._resolve_theme()
        self.theme_name = name
        p = PALETTES[name]
        s = ttk.Style(self.root)
        if name == "dark":
            s.theme_use("clam")
            s.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["field"],
                        bordercolor=p["border"], darkcolor=p["bg"], lightcolor=p["bg"],
                        troughcolor=p["field"], insertcolor=p["fg"], focuscolor=p["border"],
                        selectbackground=p["sel_bg"], selectforeground=p["sel_fg"])
            s.configure("TButton", background=p["btn"], foreground=p["fg"], bordercolor=p["border"],
                        padding=(8, 3))
            s.map("TButton", background=[("pressed", p["btn_active"]), ("active", p["btn_active"]),
                                         ("disabled", p["bg"])],
                  foreground=[("disabled", p["muted"])])
            s.configure("TMenubutton", background=p["btn"], foreground=p["fg"],
                        bordercolor=p["border"], arrowcolor=p["fg"])
            s.map("TMenubutton", background=[("active", p["btn_active"])])
            s.configure("TEntry", fieldbackground=p["field"], foreground=p["field_fg"],
                        insertcolor=p["fg"], bordercolor=p["border"])
            s.map("TEntry", fieldbackground=[("readonly", p["bg"]), ("disabled", p["bg"])])
            s.configure("TCombobox", fieldbackground=p["field"], background=p["btn"],
                        foreground=p["field_fg"], arrowcolor=p["fg"], bordercolor=p["border"],
                        insertcolor=p["fg"])
            s.map("TCombobox", fieldbackground=[("readonly", p["field"]), ("disabled", p["bg"])],
                  foreground=[("readonly", p["field_fg"])],
                  selectbackground=[("readonly", p["field"])],
                  selectforeground=[("readonly", p["field_fg"])],
                  background=[("active", p["btn_active"])])
            s.configure("TSpinbox", fieldbackground=p["field"], foreground=p["field_fg"],
                        background=p["btn"], arrowcolor=p["fg"], bordercolor=p["border"],
                        insertcolor=p["fg"])
            s.configure("TNotebook", background=p["bg"], bordercolor=p["border"])
            s.configure("TNotebook.Tab", background=p["tab"], foreground=p["fg"],
                        bordercolor=p["border"])
            s.map("TNotebook.Tab", background=[("selected", p["tab_sel"]), ("active", p["btn_active"])],
                  foreground=[("selected", p["fg"])])
            s.configure("Treeview", background=p["field"], fieldbackground=p["field"],
                        foreground=p["fg"], bordercolor=p["border"])
            s.map("Treeview", background=[("selected", p["sel_bg"])],
                  foreground=[("selected", p["sel_fg"])])
            s.configure("Treeview.Heading", background=p["btn"], foreground=p["fg"],
                        bordercolor=p["border"], relief="flat")
            s.map("Treeview.Heading", background=[("active", p["btn_active"])])
            s.configure("TScrollbar", background=p["btn"], troughcolor=p["bg"],
                        bordercolor=p["bg"], arrowcolor=p["fg"])
            s.map("TScrollbar", background=[("active", p["btn_active"])])
            s.configure("TLabelframe", background=p["bg"], bordercolor=p["border"])
            s.configure("TLabelframe.Label", background=p["bg"], foreground=p["fg"])
            for w in ("TCheckbutton", "TRadiobutton"):
                s.configure(w, background=p["bg"], foreground=p["fg"],
                            indicatorbackground=p["field"], indicatorforeground=p["fg"],
                            upperbordercolor=p["border"], lowerbordercolor=p["border"])
                s.map(w, background=[("active", p["bg"])],
                      indicatorbackground=[("pressed", p["btn_active"]), ("disabled", p["bg"])])
            s.configure("TProgressbar", troughcolor=p["field"], background=p["sel_bg"],
                        bordercolor=p["border"], lightcolor=p["sel_bg"], darkcolor=p["sel_bg"])
            s.configure("TSeparator", background=p["border"])
            s.configure("TPanedwindow", background=p["bg"])
        else:
            s.theme_use(self._native_theme)
        s.configure("Muted.TLabel", foreground=p["muted"])
        s.configure("Hint.TLabel", foreground=p["muted"], font=("Segoe UI", 8))
        r = self.root
        r.option_add("*TCombobox*Listbox.background", p["field"])
        r.option_add("*TCombobox*Listbox.foreground", p["field_fg"])
        r.option_add("*TCombobox*Listbox.selectBackground", p["sel_bg"])
        r.option_add("*TCombobox*Listbox.selectForeground", p["sel_fg"])
        try:
            r.configure(bg=p["bg"])
        except tk.TclError:
            pass
        self._theme_walk(r, p)
        self.ttree.tag_configure("ro", foreground=p["ro"])
        self.ttree.tag_configure("pending", background=p["pending"], foreground=p["fg"])
        self.ttree.tag_configure("deleted", foreground=p["deleted_fg"], background=p["deleted_bg"])
        self.btn_theme.configure(text=self.tr("toolbar.light_mode") if name == "dark" else self.tr("toolbar.dark_mode"))
        r.after(30, lambda: self._titlebar(r, name == "dark"))

    def _theme_walk(self, w, p):
        try:
            cls = w.winfo_class()
        except Exception:
            return
        try:
            if cls in ("Text", "Listbox"):
                w.configure(bg=p["field"], fg=p["field_fg"], selectbackground=p["sel_bg"],
                            selectforeground=p["sel_fg"], highlightbackground=p["border"],
                            highlightcolor=p["sel_bg"])
                if cls == "Text":
                    w.configure(insertbackground=p["fg"])
            elif cls == "Canvas":
                w.configure(bg=p["bg"])
            elif cls == "Label":
                if w is getattr(self, "hint", None):
                    w.configure(bg=p["field"], fg=p["hint_fg"])
                elif w is getattr(self, "preview", None):
                    w.configure(bg=p["preview_bg"], fg=p["muted"])
                else:
                    w.configure(bg=p["bg"], fg=p["fg"])
            elif cls in ("Toplevel", "Frame", "Tk"):
                w.configure(bg=p["bg"])
            elif cls == "Menu":
                w.configure(bg=p["menu_bg"], fg=p["fg"], activebackground=p["sel_bg"],
                            activeforeground=p["sel_fg"], selectcolor=p["fg"])
            elif cls == "TCombobox":     # lista suspensa já criada
                self.root.tk.call(str(w) + ".popdown.f.l", "configure", "-background", p["field"],
                                  "-foreground", p["field_fg"], "-selectbackground", p["sel_bg"],
                                  "-selectforeground", p["sel_fg"])
        except tk.TclError:
            pass
        for c in w.winfo_children():
            self._theme_walk(c, p)

    def _theme_dialog(self, d):
        try:
            self._theme_walk(d, PALETTES[self.theme_name])
            self._titlebar(d, self.theme_name == "dark")
        except Exception:
            pass

    def _titlebar(self, win, dark):
        """Barra de título escura no Windows 10/11 (melhor esforço)."""
        if os.name != "nt":
            return
        try:
            import ctypes
            win.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
            val = ctypes.c_int(1 if dark else 0)
            for attr in (20, 19):
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                    break
        except Exception:
            pass

    # ---------- aba Scripts (IA) ----------
    def _build_script_tab(self, parent):
        fr = ttk.Frame(parent)
        text_font = tkfont.nametofont("TkTextFont")
        modes = script_modes(lang=self.lang)
        self.var_smode = tk.StringVar(value=modes.get(self.cfg.get("script_mode", "exiftool"),
                                                      modes["exiftool"]))
        self.var_saved = tk.StringVar()
        self.var_script_target = tk.StringVar()

        top = ttk.Frame(fr)
        top.pack(fill="x", padx=8, pady=(8, 2))
        ttk.Label(top, text=self.tr("scripts.type_label")).pack(side="left")
        cb = ttk.Combobox(top, textvariable=self.var_smode, values=list(modes.values()),
                          state="readonly", width=22)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self._script_mode_changed())
        mb = ttk.Menubutton(top, text=self.tr("scripts.examples"))
        em = tk.Menu(mb, tearoff=0)
        for ex in script_examples(lang=self.lang):
            em.add_command(label=ex["title"], command=lambda ex=ex: self._script_load_example(ex))
        mb["menu"] = em
        mb.pack(side="left", padx=4)
        ttk.Button(top, text=self.tr("scripts.save_file"), command=self._script_save_file).pack(side="right", padx=2)
        ttk.Button(top, text=self.tr("scripts.open_file"), command=self._script_open_file).pack(side="right", padx=2)

        row2 = ttk.Frame(fr)
        row2.pack(fill="x", padx=8, pady=2)
        ttk.Label(row2, text=self.tr("scripts.saved_label")).pack(side="left")
        self.saved_cb = ttk.Combobox(row2, textvariable=self.var_saved, state="readonly", width=32)
        self.saved_cb.pack(side="left", padx=6)
        self.saved_cb.bind("<<ComboboxSelected>>", lambda e: self._script_load_saved())
        ttk.Button(row2, text=self.tr("scripts.save_as"), command=self._script_save_named).pack(side="left", padx=2)
        ttk.Button(row2, text=self.tr("scripts.delete"), command=self._script_delete_named).pack(side="left", padx=2)
        self._refresh_saved_scripts()

        pf = ttk.LabelFrame(fr, text=self.tr("scripts.prompt_frame"))
        pf.pack(fill="x", padx=8, pady=(8, 2))
        ttk.Label(pf, style="Muted.TLabel", justify="left", wraplength=780,
                  text=self.tr("scripts.prompt_desc")
                  ).pack(anchor="w", padx=8, pady=(4, 2))
        self.instr_text = tk.Text(pf, height=3, wrap="word", undo=True, font=text_font,
                                  relief="solid", borderwidth=1)
        self.instr_text.pack(fill="x", padx=8, pady=2)
        rowp = ttk.Frame(pf)
        rowp.pack(fill="x", padx=8, pady=(2, 6))
        ttk.Button(rowp, text=self.tr("scripts.copy_prompt"), command=self._script_copy_prompt).pack(side="left")
        ttk.Checkbutton(rowp, variable=self.var_prompt_vals,
                        text=self.tr("scripts.include_vals")
                        ).pack(side="left", padx=10)

        bt = ttk.Frame(fr)
        bt.pack(fill="x", padx=8, pady=(8, 0))
        ttk.Label(bt, text=self.tr("scripts.paste_label")).pack(side="left")
        self.btn_run = ttk.Button(bt, text=self.tr("scripts.run_btn"), command=self.cmd_script_run)
        self.btn_run.pack(side="right", padx=2)
        self.btn_sim = ttk.Button(bt, text=self.tr("scripts.sim_btn"), command=self.cmd_script_simulate)
        self.btn_sim.pack(side="right", padx=2)
        self.btn_stop = ttk.Button(bt, text=self.tr("scripts.stop_btn"), command=self.cmd_script_stop, state="disabled")
        self.btn_stop.pack(side="right", padx=2)
        ttk.Label(fr, textvariable=self.var_script_target, style="Muted.TLabel"
                  ).pack(anchor="w", padx=10, pady=(0, 2))

        pw = ttk.PanedWindow(fr, orient="vertical")
        pw.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        ef = ttk.Frame(pw)
        self.script_text = tk.Text(ef, wrap="none", undo=True, font=("Consolas", 10), height=9,
                                   relief="solid", borderwidth=1)
        svs = ttk.Scrollbar(ef, orient="vertical", command=self.script_text.yview)
        shs = ttk.Scrollbar(ef, orient="horizontal", command=self.script_text.xview)
        self.script_text.configure(yscrollcommand=svs.set, xscrollcommand=shs.set)
        self.script_text.grid(row=0, column=0, sticky="nsew")
        svs.grid(row=0, column=1, sticky="ns")
        shs.grid(row=1, column=0, sticky="ew")
        ef.rowconfigure(0, weight=1)
        ef.columnconfigure(0, weight=1)
        of = ttk.Frame(pw)
        self.script_out = tk.Text(of, wrap="word", state="disabled", font=("Consolas", 9), height=8,
                                  relief="solid", borderwidth=1)
        ovs = ttk.Scrollbar(of, orient="vertical", command=self.script_out.yview)
        self.script_out.configure(yscrollcommand=ovs.set)
        self.script_out.grid(row=0, column=0, sticky="nsew")
        ovs.grid(row=0, column=1, sticky="ns")
        of.rowconfigure(0, weight=1)
        of.columnconfigure(0, weight=1)
        pw.add(ef, weight=3)
        pw.add(of, weight=2)

        cm = tk.Menu(self.script_text, tearoff=0)
        cm.add_command(label=self.tr("scripts.ctx.cut"), command=lambda: self.script_text.event_generate("<<Cut>>"))
        cm.add_command(label=self.tr("scripts.ctx.copy"), command=lambda: self.script_text.event_generate("<<Copy>>"))
        cm.add_command(label=self.tr("scripts.ctx.paste"), command=lambda: self.script_text.event_generate("<<Paste>>"))
        cm.add_separator()
        cm.add_command(label=self.tr("scripts.ctx.select_all"),
                       command=lambda: self.script_text.tag_add("sel", "1.0", "end-1c"))
        cm.add_command(label=self.tr("scripts.ctx.clear"), command=lambda: self._script_set(""))
        self.script_text.bind("<Button-3>", lambda e: cm.tk_popup(e.x_root, e.y_root))
        self.script_text.bind("<Control-a>", lambda e: (self.script_text.tag_add("sel", "1.0", "end-1c"),
                                                        "break")[1])
        self._script_set("")
        self._update_script_target()
        return fr

    def _script_mode(self):
        for k, v in script_modes(lang=self.lang).items():
            if v == self.var_smode.get():
                return k
        return "exiftool"

    def _script_mode_changed(self):
        self.cfg["script_mode"] = self._script_mode()
        save_cfg(self.cfg, self.cfgpath)

    def _script_get(self):
        return self.script_text.get("1.0", "end-1c")

    def _script_set(self, text):
        self.script_text.delete("1.0", "end")
        self.script_text.insert("1.0", text)

    def _script_print(self, text, clear=False):
        w = self.script_out
        w.configure(state="normal")
        if clear:
            w.delete("1.0", "end")
        w.insert("end", text)
        w.see("end")
        w.configure(state="disabled")

    def _script_emit(self, text):        # pode ser chamado de qualquer thread
        self.out_q.put(text)

    def _update_script_target(self):
        n = len(self.selected_paths())
        self.var_script_target.set(
            self.tr("scripts.target_some", n=n) if n else self.tr("scripts.target_none"))

    # -- exemplos, scripts salvos, arquivos
    def _script_load_example(self, ex):
        if self._script_get().strip() and not messagebox.askyesno(
                self.tr("scripts.example_title"), self.tr("scripts.example_replace")):
            return
        self.var_smode.set(script_modes(lang=self.lang)[ex["mode"]])
        self._script_mode_changed()
        self._script_set(ex["code"])

    def _refresh_saved_scripts(self):
        self.saved_cb.configure(values=sorted(self.cfg.get("scripts", {})))

    def _script_save_named(self):
        code = self._script_get().strip()
        if not code:
            messagebox.showinfo(self.tr("scripts.save_named.title"), self.tr("scripts.save_named.empty"))
            return
        name = self._text_dialog(self.tr("scripts.save_named.title"), self.tr("scripts.save_named.prompt"), "")
        if not name or not name.strip():
            return
        name = name.strip().splitlines()[0]
        self.cfg.setdefault("scripts", {})[name] = {"mode": self._script_mode(), "code": code}
        save_cfg(self.cfg, self.cfgpath)
        self._refresh_saved_scripts()
        self.var_saved.set(name)
        self.status(self.tr("scripts.save_named.saved", name=name))

    def _script_load_saved(self):
        d = self.cfg.get("scripts", {}).get(self.var_saved.get())
        if not d:
            return
        modes = script_modes(lang=self.lang)
        self.var_smode.set(modes.get(d.get("mode"), modes["exiftool"]))
        self._script_mode_changed()
        self._script_set(d.get("code", ""))

    def _script_delete_named(self):
        name = self.var_saved.get()
        if name in self.cfg.get("scripts", {}) and messagebox.askyesno(
                self.tr("scripts.del_named.title"), self.tr("scripts.del_named.ask", name=name)):
            del self.cfg["scripts"][name]
            save_cfg(self.cfg, self.cfgpath)
            self.var_saved.set("")
            self._refresh_saved_scripts()

    def _script_open_file(self):
        fn = filedialog.askopenfilename(title=self.tr("scripts.open.title"), filetypes=[
            (self.tr("scripts.open.filter"), "*.txt *.py *.args *.sh *.bat *.ps1"),
            (self.tr("common.all_files"), "*.*")])
        if not fn:
            return
        try:
            with open(fn, "r", encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
        except OSError as e:
            messagebox.showerror(self.tr("scripts.open.title"), str(e))
            return
        modes = script_modes(lang=self.lang)
        self.var_smode.set(modes["python" if fn.lower().endswith(".py") else "exiftool"])
        self._script_mode_changed()
        self._script_set(text)

    def _script_save_file(self):
        ext = ".py" if self._script_mode() == "python" else ".txt"
        fn = filedialog.asksaveasfilename(title=self.tr("scripts.save.title"), defaultextension=ext,
                                          initialfile="script" + ext,
                                          filetypes=[(self.tr("scripts.save.filter"), "*" + ext),
                                                     (self.tr("common.all_files"), "*.*")])
        if not fn:
            return
        try:
            with open(fn, "w", encoding="utf-8", newline="\n") as f:
                f.write(self._script_get())
            self.status(self.tr("scripts.save.saved", fn=fn))
        except OSError as e:
            messagebox.showerror(self.tr("scripts.save.title"), str(e))

    # -- prompt para a IA
    def _script_copy_prompt(self):
        instr = self.instr_text.get("1.0", "end-1c").strip()
        if not instr:
            messagebox.showinfo("Prompt", self.tr("scripts.prompt.empty"))
            return
        sel = self.selected_paths()
        names = [os.path.basename(p) for p in sel][:15]
        tags = self.meta.get(pkey(sel[0]), {}).get("all", {}) if sel else {}
        prompt = build_ai_prompt(self._script_mode(), instr, names, len(sel), tags,
                                 self.var_prompt_vals.get(), self.et_ver, lang=self.lang)
        self.root.clipboard_clear()
        self.root.clipboard_append(prompt)
        self.root.update()
        self._script_print(self.tr("scripts.prompt.copied_log", prompt=prompt), clear=True)
        self.status(self.tr("scripts.prompt.copied_status"))

    # -- diálogo de confirmação com texto rolável
    def _confirm_dialog(self, title, header, body, ok_text=None):
        if ok_text is None:
            ok_text = self.tr("common.execute")
        d = self._make_dialog(title)
        d.resizable(True, True)
        res = {"ok": False}
        fr = ttk.Frame(d, padding=10)
        fr.pack(fill="both", expand=True)
        ttk.Label(fr, text=header, justify="left", wraplength=640).pack(anchor="w", pady=(0, 6))
        tf = ttk.Frame(fr)
        tf.pack(fill="both", expand=True)
        t = tk.Text(tf, width=86, height=16, wrap="word", font=("Consolas", 9))
        vs = ttk.Scrollbar(tf, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=vs.set)
        t.insert("1.0", body)
        t.configure(state="disabled")
        t.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        bf = ttk.Frame(fr)
        bf.pack(fill="x", pady=(10, 0))

        def ok():
            res["ok"] = True
            d.destroy()
        ttk.Button(bf, text=ok_text, command=ok).pack(side="right", padx=3)
        ttk.Button(bf, text=self.tr("common.cancel"), command=d.destroy).pack(side="right", padx=3)
        self._center(d)
        self.root.wait_window(d)
        return res["ok"]

    # -- execução
    def _script_targets(self, title):
        t = self.selected_paths()
        if not t:
            messagebox.showinfo(title, self.tr("scripts.targets.msg"))
        return t

    def _script_prepare_et(self, title):
        code = self._script_get()
        if not code.strip():
            messagebox.showinfo(title, self.tr("scripts.prepare.empty"))
            return None
        try:
            cmds, notes = parse_et_script(code, lang=self.lang)
        except ScriptError as e:
            messagebox.showerror(title, str(e))
            return None
        cmds, warns, blocks = analyze_et_cmds(cmds, lang=self.lang)
        if blocks:
            messagebox.showerror(title, self.tr("scripts.prepare.blocked", blocks="\n".join(blocks)))
            return None
        if not cmds:
            messagebox.showinfo(title, self.tr("scripts.prepare.no_cmds", notes="\n".join(notes[:8])))
            return None
        return cmds, warns, notes

    def _drop_paths(self, paths):
        self._suppress = True
        for p in paths:
            iid = self.key2iid.pop(pkey(p), None)
            if iid:
                self.items.pop(iid, None)
                self.meta.pop(pkey(p), None)
                try:
                    self.tree.delete(iid)
                except tk.TclError:
                    pass
        self._suppress = False
        self.current = []
        self._update_hint()

    def cmd_script_simulate(self):
        title = self.tr("scripts.sim.title")
        if self._script_mode() != "exiftool":
            messagebox.showinfo(title, self.tr("scripts.sim.only_et"))
            return
        paths = self._script_targets(title)
        if not paths:
            return
        if self.busy:
            self.status(self.tr("status.busy"))
            return
        prep = self._script_prepare_et(title)
        if not prep:
            return
        cmds, warns, notes = prep
        opts = self.write_opts(touches_file_dates(cmds), escape=False)
        shown = paths[:25]
        head = (self.tr("scripts.sim.head")
                + (self.tr("scripts.sim.subset", shown=len(shown), total=len(paths)) if len(paths) > len(shown) else "")
                + (self.tr("scripts.sim.move_ignored") if has_move_args(cmds) else "")
                + "\n" + plan_text(cmds, warns, notes, lang=self.lang) + self.tr("scripts.sim.working"))
        self._script_print(head, clear=True)
        active_lang = self.lang

        def work():
            return simulate_et_script(self.et, cmds, shown, opts, lang=active_lang)

        def done(res, exc):
            if exc:
                self._script_print(self.tr("scripts.sim.err", exc=exc))
                return
            report, outs = res
            msgs = [se.strip() for _, so, se in outs if se.strip()]
            self._script_print(
                self.tr("scripts.sim.diff_hdr", report=format_diff_report(report, lang=self.lang))
                + (self.tr("scripts.sim.et_msgs", msgs="\n".join(msgs)) if msgs else "")
                + self.tr("scripts.sim.footer"))
            self.status(self.tr("scripts.sim.done"))
        self.run_bg(work, done, self.tr("scripts.sim.busy"))

    def cmd_script_run(self):
        if self.busy:
            self.status(self.tr("status.busy"))
            return
        title = self.tr("scripts.run.title")
        paths = self._script_targets(title)
        if not paths:
            return
        if self._script_mode() == "python":
            self._script_run_python(paths)
            return
        prep = self._script_prepare_et(title)
        if not prep:
            return
        cmds, warns, notes = prep
        plan = plan_text(cmds, warns, notes, lang=self.lang)
        backup_note = self.tr("scripts.run.backup_on") if self.var_backup.get() else self.tr("scripts.run.backup_off")
        header = self.tr("scripts.run.header", n=len(paths), backup_note=backup_note)
        if not self._confirm_dialog(title, header, plan):
            return
        if self.current and self.is_dirty():
            if not messagebox.askyesno(title, self.tr("scripts.run.discard_dirty")):
                return
        opts = self.write_opts(touches_file_dates(cmds), escape=False)
        self._script_print(self.tr("scripts.run.starting", n=len(paths), plan=plan), clear=True)

        def work():
            results = []
            for args in cmds:
                full = opts + ensure_iptc_utf8(args) + paths
                rc, so, se = self.et.run_text(full)
                results.append((full, so, se, rc))
            return results, self.et.read([p for p in paths if os.path.exists(p)])

        def done(res, exc):
            if exc:
                self._script_print(self.tr("scripts.sim.err", exc=exc))
                messagebox.showerror(self.tr("common.error"), str(exc))
                return
            results, fresh = res
            self.meta.update(fresh)
            tot, errs, _w = self._report_write(self.tr("scripts.run.label"), results)
            out = []
            for _full, so, se, _rc in results:
                if so.strip():
                    out.append(so.strip())
                if se.strip():
                    out.append(se.strip())
            unchanged = self.tr("scripts.run.unchanged_part", n=tot["unchanged"]) if tot["unchanged"] else ""
            failed = self.tr("scripts.run.failed_part", n=tot["failed"]) if tot["failed"] else ""
            self._script_print("\n".join(out) + self.tr("scripts.run.done_summary",
                                                       updated=tot["updated"],
                                                       unchanged=unchanged,
                                                       failed=failed))
            missing = [p for p in paths if not os.path.exists(p)]
            if missing:
                self._drop_paths(missing)
                self._script_print(self.tr("scripts.run.moved_note", n=len(missing)))
            self._load_selection(self.selected_paths())
            if errs:
                messagebox.showwarning(self.tr("scripts.run.label"),
                                       "\n".join(errs[:8]) + self.tr("scripts.run.warn_suffix"))
        self.run_bg(work, done, self.tr("scripts.run.busy"))

    def _script_run_python(self, paths):
        code = self._script_get()
        if not code.strip():
            messagebox.showinfo(self.tr("scripts.run.title"), self.tr("scripts.prepare.empty"))
            return
        warns, err = scan_python(code, lang=self.lang)
        if err:
            messagebox.showerror(self.tr("scripts.py.title"), err)
            return
        backup_note = self.tr("scripts.py.backup_on") if self.var_backup.get() else self.tr("scripts.py.backup_off")
        header = self.tr("scripts.py.header", n=len(paths), backup_note=backup_note)
        body = (self.tr("scripts.py.warns", list="\n".join(f"  • {w}" for w in warns))
                if warns else self.tr("scripts.py.no_warns"))
        body += self.tr("scripts.py.code_sep", code=code)
        if not self._confirm_dialog(self.tr("scripts.py.run_title"), header, body):
            return
        if self.current and self.is_dirty():
            if not messagebox.askyesno(self.tr("scripts.run.title"), self.tr("scripts.run.discard_dirty")):
                return
        opts = self.write_opts(False, escape=False)
        cancel = threading.Event()
        self._script_cancel = cancel
        tid = self._script_tid = {}
        env = ScriptEnv(self.et, paths, opts, self._script_emit, cancel)
        self.btn_stop.configure(state="normal")
        self._script_print(self.tr("scripts.py.starting", n=len(paths)), clear=True)
        active_lang = self.lang

        def work():
            tid["v"] = threading.get_ident()
            ok = run_python_script(code, env, self._script_emit, lang=active_lang)
            exist = [p for p in paths if os.path.exists(p)]
            return ok, self.et.read(exist), [p for p in paths if p not in exist]

        def done(res, exc):
            self.btn_stop.configure(state="disabled")
            self._script_cancel = None
            if exc:
                self._script_print(f"\n[ERRO] {exc!r}\n" if self.lang == "pt-BR" else f"\n[ERROR] {exc!r}\n")
                return
            ok, fresh, missing = res
            self.meta.update(fresh)
            if missing:
                self._drop_paths(missing)
                self._script_print(self.tr("scripts.py.moved_note", n=len(missing)))
            self._load_selection(self.selected_paths())
            self._script_print("\n" + self.tr("scripts.py.done_ok" if ok else "scripts.py.done_fail") + "\n")
            self.status(self.tr("scripts.py.status_ok" if ok else "scripts.py.status_fail"))
        self.run_bg(work, done, self.tr("scripts.py.busy"))

    def cmd_script_stop(self):
        ev = self._script_cancel
        if not ev:
            return
        ev.set()
        tid = (self._script_tid or {}).get("v")
        if tid:
            try:
                import ctypes
                ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(tid),
                                                           ctypes.py_object(ScriptCancelled))
            except Exception:
                pass
        self._script_print(self.tr("scripts.py.stop_requested"))

    # ---------- utilidades de interface ----------
    def _global_wheel(self, e):
        try:
            w = self.root.winfo_containing(e.x_root, e.y_root)
        except Exception:
            return
        while w is not None:
            if w is self.main_canvas:
                self.main_canvas.yview_scroll(int(-e.delta / 120), "units")
                return
            w = getattr(w, "master", None)

    def status(self, msg):
        self.status_var.set(msg)

    def _log(self, msg):
        try:
            self.logw.configure(state="normal")
            self.logw.insert("end", f"[{time.strftime('%H:%M:%S')}] {msg}\n")
            self.logw.see("end")
            self.logw.configure(state="disabled")
        except Exception:
            pass

    def _update_opt_label(self):
        self.opt_var.set(self.tr(
            "status.options",
            backup=self.tr("common.yes" if self.var_backup.get() else "common.no"),
            preserve=self.tr("common.yes" if self.var_preserve.get() else "common.no")))

    def _opts_changed(self):
        self.cfg["backup"] = self.var_backup.get()
        self.cfg["preserve_date"] = self.var_preserve.get()
        self.cfg["ignore_minor"] = self.var_minor.get()
        self.cfg["recursive"] = self.var_recursive.get()
        self._update_opt_label()
        save_cfg(self.cfg, self.cfgpath)

    def run_bg(self, work, done, msg=None, counted=True):
        if counted:
            self.busy += 1
            self.status(msg if msg is not None else self.tr("status.working"))
            if not self.pbar.winfo_ismapped():
                self.pbar.pack(side="right", padx=6)
            self.pbar.start(12)

        def target():
            try:
                res, exc = work(), None
            except Exception as e:  # noqa
                res, exc = None, e
            self.q.put((done, res, exc, counted))
        threading.Thread(target=target, daemon=True).start()

    def _poll(self):
        self._drain_script_output()     # antes das conclusões, para manter a ordem
        try:
            while True:
                done, res, exc, counted = self.q.get_nowait()
                if counted:
                    self.busy -= 1
                    if self.busy <= 0:
                        self.busy = 0
                        self.pbar.stop()
                        self.pbar.pack_forget()
                try:
                    done(res, exc)
                except Exception as e:  # noqa
                    self._log(self.tr("status.internal_error", err=repr(e)))
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    def _drain_script_output(self):
        try:
            while True:
                self._script_print(self.out_q.get_nowait())
        except queue.Empty:
            pass

    def _poll_dirty(self):
        t = f"{APP_NAME} {APP_VERSION}"
        if self.current and self.is_dirty():
            t += self.tr("ui.title_dirty")
        self.root.title(t)
        self.root.after(400, self._poll_dirty)

    def display_name(self, p):
        return os.path.basename(p)

    # ---------- adicionar / remover arquivos ----------
    def _on_drop(self, event):
        try:
            paths = list(self.root.tk.splitlist(event.data))
        except Exception:
            paths = [event.data]
        self.add_paths(paths)
        return event.action

    def cmd_add_files(self):
        pats = " ".join("*." + e for e in sorted(SUPPORTED_EXT))
        ps = filedialog.askopenfilenames(title=self.tr("files.add_title"),
                                         initialdir=self.cfg.get("last_dir") or None,
                                         filetypes=[(self.tr("files.add_filter"), pats),
                                                    (self.tr("common.all_files"), "*.*")])
        if ps:
            self.add_paths(list(ps))

    def cmd_add_folder(self):
        d = filedialog.askdirectory(title=self.tr("files.add_folder_title"),
                                   initialdir=self.cfg.get("last_dir") or None)
        if d:
            self.add_paths([d])

    def add_paths(self, paths):
        if self.busy:
            self.status(self.tr("files.busy_wait"))
            return
        files = []
        for p in paths:
            p = os.path.normpath(p)
            if os.path.isdir(p):
                if self.var_recursive.get():
                    for dp, dn, fn in os.walk(p):
                        dn.sort()
                        for n in sorted(fn):
                            if ext_of(n) in SUPPORTED_EXT:
                                files.append(os.path.join(dp, n))
                else:
                    for n in sorted(os.listdir(p)):
                        fp = os.path.join(p, n)
                        if os.path.isfile(fp) and ext_of(n) in SUPPORTED_EXT:
                            files.append(fp)
            elif os.path.isfile(p):
                files.append(p)
        new = []
        for p in files:
            k = pkey(p)
            if k in self.key2iid or any(pkey(x) == k for x in new):
                continue
            new.append(os.path.abspath(p))
        if not new:
            self.status(self.tr("files.none_new"))
            return
        self.cfg["last_dir"] = os.path.dirname(new[0])
        iids = []
        for p in new:
            self._counter += 1
            iid = f"f{self._counter}"
            try:
                size = fmt_size(os.path.getsize(p))
            except OSError:
                size = "?"
            self.tree.insert("", "end", iid=iid, values=(os.path.basename(p), size))
            self.items[iid] = p
            self.key2iid[pkey(p)] = iid
            iids.append(iid)
        self._update_hint()

        def work():
            return self.et.read(new)

        def done(res, exc):
            if exc:
                self._log(self.tr("files.read_err_log", exc=exc))
                messagebox.showerror(self.tr("common.error"), self.tr("files.read_err_msg", exc=exc))
                return
            self.meta.update(res)
            self.status(self.tr("files.loaded_status", n=len(new), total=len(self.items)))
            missing = [p for p in new if pkey(p) not in res]
            if missing:
                self._log(self.tr("files.missing_log", names="; ".join(os.path.basename(m) for m in missing)))
            self._suppress = False
            self.tree.selection_set(iids)
            self.tree.focus(iids[0])
            self._on_select()
        self.run_bg(work, done, self.tr("files.reading_busy", n=len(new)))

    def _update_hint(self):
        if self.items:
            self.hint.place_forget()
        else:
            self.hint.place(relx=0.5, rely=0.5, anchor="center")

    def selected_paths(self):
        sel = set(self.tree.selection())
        return [self.items[i] for i in self.tree.get_children() if i in sel]

    def all_paths(self):
        return [self.items[i] for i in self.tree.get_children()]

    def cmd_remove_selected(self):
        if self.busy:
            self.status(self.tr("status.busy"))
            return
        sel = self.tree.selection()
        if not sel:
            return
        if self.current and self.is_dirty():
            if not messagebox.askyesno(self.tr("files.unsaved_title"), self.tr("files.remove_dirty")):
                return
        self._suppress = True
        for iid in sel:
            p = self.items.pop(iid, None)
            if p:
                self.key2iid.pop(pkey(p), None)
                self.meta.pop(pkey(p), None)
            self.tree.delete(iid)
        self._suppress = False
        self.current = []
        self._update_hint()
        self._load_selection(self.selected_paths())

    def cmd_clear_list(self):
        if self.busy:
            self.status(self.tr("status.busy"))
            return
        if not self.items:
            return
        if self.current and self.is_dirty():
            if not messagebox.askyesno(self.tr("files.unsaved_title"), self.tr("files.clear_dirty")):
                return
        self._suppress = True
        self.tree.delete(*self.tree.get_children())
        self.items.clear()
        self.key2iid.clear()
        self.meta.clear()
        self._suppress = False
        self.current = []
        self._update_hint()
        self._load_selection([])

    def _list_menu(self, e):
        iid = self.tree.identify_row(e.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label=self.tr("files.ctx.rename"), command=self.cmd_rename)
        m.add_command(label=self.tr("files.ctx.open_folder"), command=self._open_folder)
        m.add_command(label=self.tr("files.ctx.copy_path"), command=self._copy_path)
        m.add_command(label=self.tr("files.ctx.clone"), command=self.cmd_clone)
        m.add_separator()
        m.add_command(label=self.tr("files.ctx.remove"), command=self.cmd_remove_selected)
        m.tk_popup(e.x_root, e.y_root)

    def _open_folder(self):
        sel = self.selected_paths()
        if not sel:
            return
        p = sel[0]
        try:
            if os.name == "nt":
                subprocess.Popen(["explorer", "/select," + p])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", p])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(p)])
        except Exception as e:  # noqa
            self._log(self.tr("files.open_folder_err", exc=e))

    def _copy_path(self):
        sel = self.selected_paths()
        if sel:
            self.root.clipboard_clear()
            self.root.clipboard_append("\n".join(sel))
            self.status(self.tr("files.path_copied"))

    # ---------- seleção / carregamento do editor ----------
    def get_values(self):
        return {fid: a.get() for fid, a in self.acc.items()}

    def is_dirty(self):
        if self.pending_set or self.pending_del or self.pending_renames:
            return True
        if len(self.current) == 1 and self.var_filename.get() != self.filename_orig:
            return True
        cur = self.get_values()
        return any(cur.get(k, "") != self.orig.get(k, "") for k in cur)

    def _on_select(self, _e=None):
        if self._suppress:
            return
        new = self.selected_paths()
        if set(map(pkey, new)) == set(map(pkey, self.current)):
            return  # eventos repetidos não devem apagar o que está sendo editado
        if self.busy:
            self._restore_selection()
            return
        if self.current and self.is_dirty():
            r = messagebox.askyesnocancel(self.tr("files.unsaved_title"),
                                          self.tr("files.save_prev_dirty"))
            if r is None:
                self._restore_selection()
                return
            if r:
                requested = list(self.tree.selection())
                self._restore_selection()

                def switch_after_save():
                    self._suppress = True
                    self.tree.selection_set([i for i in requested if i in self.items])
                    self._suppress = False
                    self._load_selection(self.selected_paths())
                self.cmd_save(then=switch_after_save)
                return
        self._load_selection(new)

    def _restore_selection(self):
        self._suppress = True
        self.tree.selection_set([self.key2iid[pkey(p)] for p in self.current
                                 if pkey(p) in self.key2iid])
        self._suppress = False

    def _update_sel_info(self):
        n = len(self.current)
        if n == 0:
            self.sel_info.configure(text=self.tr("main.sel.none"))
        elif n == 1:
            self.sel_info.configure(text=self.tr("main.sel.one", name=os.path.basename(self.current[0])))
        else:
            self.sel_info.configure(text=self.tr("main.sel.many", n=n, multi=multi_value(self.lang)))

    def _load_selection(self, paths):
        self.current = list(paths)
        self.pending_set.clear()
        self.pending_del.clear()
        self.pending_renames.clear()
        self._load_filename()
        vals = [field_values_for(self.meta.get(pkey(p), {})) for p in paths]
        combined = combine_values(vals, lang=self.lang)
        for fid, acc in self.acc.items():
            acc.set(combined.get(fid, ""))
        self.orig = dict(self.get_values())
        self._update_sel_info()
        self.refresh_tags_table()
        self._update_info()
        self._update_preview()
        self._update_script_target()

    # ---------- nomes reais dos arquivos (não são metadados) ----------
    def _load_filename(self):
        single = len(self.current) == 1
        self.filename_orig = os.path.splitext(os.path.basename(self.current[0]))[0] if single else ""
        self.var_filename.set(self.filename_orig)
        ext = os.path.splitext(self.current[0])[1] if single else ""
        self.var_extension.set((ext or self.tr("main.filename.no_ext")) if single else "")
        self.filename_entry.configure(state="normal" if single else "disabled")
        self.rename_batch_button.configure(state="normal" if self.current else "disabled")
        self._update_rename_hint()

    def _update_rename_hint(self):
        if self.pending_renames:
            hint = self.tr("main.filename.hint_pending", n=len(self.pending_renames))
        elif len(self.current) == 1:
            hint = self.tr("main.filename.hint_one")
        elif self.current:
            hint = self.tr("main.filename.hint_many")
        else:
            hint = self.tr("main.filename.hint_none")
        self.var_rename_hint.set(hint)

    def _rename_plan(self):
        if not self.pending_renames and (len(self.current) != 1 or
                                         self.var_filename.get() == self.filename_orig):
            return []
        if len(self.current) == 1:
            stems = [self.var_filename.get()]
        else:
            stems = [self.pending_renames.get(pkey(p), os.path.splitext(os.path.basename(p))[0])
                     for p in self.current]
        return build_rename_plan(self.current, stems)

    def cmd_rename(self):
        if self.busy:
            self.status(self.tr("status.busy"))
            return
        if not self.current:
            messagebox.showinfo(self.tr("rename.title"), self.tr("rename.select_prompt"))
        elif len(self.current) == 1:
            self.nb.select(self.tab_main)
            self.filename_entry.focus_set()
            self.filename_entry.selection_range(0, "end")
        else:
            self.cmd_rename_batch()

    def cmd_rename_batch(self):
        if self.busy or not self.current:
            return
        paths = list(self.current)  # ordem da lista, mantida na prévia e ao salvar
        d = self._make_dialog(self.tr("rename.batch_title"))
        fr = ttk.Frame(d, padding=12)
        fr.pack(fill="both", expand=True)
        ttk.Label(fr, text=self.tr("rename.batch_desc"), justify="left").pack(anchor="w", pady=(0, 8))
        inputs = ttk.Frame(fr)
        inputs.pack(fill="x")
        base = tk.StringVar(value=os.path.splitext(os.path.basename(paths[0]))[0])
        start = tk.StringVar(value="1")
        digits = tk.StringVar(value="3")
        for col, (label, var, width) in enumerate(((self.tr("rename.base_label"), base, 32),
                                                  (self.tr("rename.start_label"), start, 9),
                                                  (self.tr("rename.digits_label"), digits, 7))):
            ttk.Label(inputs, text=label).grid(row=0, column=col, sticky="w", padx=(0, 8))
            ttk.Entry(inputs, textvariable=var, width=width).grid(row=1, column=col, padx=(0, 8))
        preview_frame = ttk.Frame(fr)
        preview_frame.pack(fill="both", expand=True, pady=10)
        preview = ttk.Treeview(preview_frame, columns=("old", "new", "folder"), show="headings",
                               height=min(12, max(3, len(paths))))
        for key, label, width in (("old", self.tr("rename.col.old"), 200),
                                  ("new", self.tr("rename.col.new"), 220),
                                  ("folder", self.tr("rename.col.folder"), 230)):
            preview.heading(key, text=label)
            preview.column(key, width=width)
        scroll = ttk.Scrollbar(preview_frame, orient="vertical", command=preview.yview)
        preview.configure(yscrollcommand=scroll.set)
        preview.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        note = tk.StringVar()
        ttk.Label(fr, textvariable=note, wraplength=650).pack(anchor="w")
        buttons = ttk.Frame(fr)
        buttons.pack(fill="x", pady=(10, 0))

        def proposed():
            try:
                first, padding = int(start.get()), int(digits.get())
            except ValueError:
                raise ValueError(self.tr("rename.int_err"))
            stems = batch_rename_stems(paths, base.get(), first, padding)
            plan = build_rename_plan(paths, stems)
            validate_rename_plan(plan)
            return stems, plan

        def refresh(*_):
            preview.delete(*preview.get_children())
            try:
                stems, plan = proposed()
                for path, stem in zip(paths, stems):
                    preview.insert("", "end", values=(os.path.basename(path),
                                   os.path.basename(rename_target(path, stem)), os.path.dirname(path)))
                note.set(self.tr("rename.preview_count", n=len(plan), example=stems[0])
                         if plan else self.tr("rename.preview_same"))
                use.configure(state="normal")
            except (ValueError, OSError) as e:
                note.set(str(e))
                use.configure(state="disabled")

        def accept():
            try:
                stems, plan = proposed()
            except (ValueError, OSError) as e:
                messagebox.showerror(self.tr("rename.title"), str(e), parent=d)
                return
            changed = {pkey(old) for old, new in plan}
            self.pending_renames = {pkey(path): stem for path, stem in zip(paths, stems)
                                    if pkey(path) in changed}
            if len(paths) == 1:
                self.var_filename.set(stems[0])
            self._update_rename_hint()
            self.status(self.tr("rename.prepared"))
            d.destroy()

        use = ttk.Button(buttons, text=self.tr("rename.use_names"), command=accept)
        use.pack(side="right", padx=3)
        ttk.Button(buttons, text=self.tr("common.cancel"), command=d.destroy).pack(side="right", padx=3)
        for var in (base, start, digits):
            var.trace_add("write", refresh)
        refresh()
        self._center(d)
        self.root.wait_window(d)

    def _apply_renamed_paths(self, mapping):
        """Atualiza referências sem recriar linhas nem perder a seleção da árvore."""
        keyed = {pkey(old): new for old, new in mapping.items() if old != new}
        cached = {key: self.meta.pop(key, None) for key in keyed}
        for iid, old in list(self.items.items()):
            new = keyed.get(pkey(old))
            if new is None:
                continue
            self.items[iid] = new
            self.key2iid.pop(pkey(old), None)
            self.key2iid[pkey(new)] = iid
            try:
                size = fmt_size(os.path.getsize(new))
            except OSError:
                size = "?"
            self.tree.item(iid, values=(self.display_name(new), size))
            meta = cached.get(pkey(old))
            if meta is not None:
                # Também mantém coerente a exportação se a releitura falhar.
                for bucket in (meta.get("all", {}), meta.get("idx", {})):
                    for tag in list(bucket):
                        short = tag.rsplit(":", 1)[-1]
                        if short == "FileName":
                            bucket[tag] = os.path.basename(new)
                        elif short == "Directory":
                            bucket[tag] = os.path.dirname(new)
                        elif short == "SourceFile":
                            bucket[tag] = new
                self.meta[pkey(new)] = meta
        self.current = [keyed.get(pkey(p), p) for p in self.current]
        self.pending_renames = {pkey(keyed.get(key, key)): stem
                                for key, stem in self.pending_renames.items()}

    def _lock_save_editor(self, locked):
        if locked:
            self._save_widget_states = []

            def lock_children(widget):
                for child in widget.winfo_children():
                    if isinstance(child, (ttk.Entry, ttk.Combobox, ttk.Button, tk.Text)):
                        self._save_widget_states.append((child, child.cget("state")))
                        child.configure(state="disabled")
                    lock_children(child)
            lock_children(self.tab_main)
            lock_children(self.tab_all)
        else:
            for widget, state in self._save_widget_states:
                widget.configure(state=state)
            self._save_widget_states = []

    def _update_info(self):
        if not self.current:
            self.info_var.set("")
            return
        if len(self.current) > 1:
            self.info_var.set(self.tr("preview.multi_selected", n=len(self.current)))
            return
        m = self.meta.get(pkey(self.current[0]), {}).get("idx", {})
        lines = [os.path.basename(self.current[0])]
        parts = [m.get("FileType", ""), m.get("ImageSize", ""), m.get("MIMEType", "")]
        parts = [x for x in parts if x]
        if parts:
            lines.append("  •  ".join(parts))
        lines.append(os.path.dirname(self.current[0]))
        self.info_var.set("\n".join(lines))

    # ---------- pré-visualização ----------
    def _update_preview(self):
        self._ptoken += 1
        tok = self._ptoken
        self._photo = None
        self.preview.configure(image="", text="", height=12)
        if not self.current:
            return
        if not HAS_PIL:
            self.preview.configure(text=self.tr("preview.none"))
            return
        path = self.current[0]
        self.preview.configure(text=self.tr("preview.loading"))

        def work():
            return self._make_preview(path)

        def done(im, exc):
            if tok != self._ptoken:
                return
            if im is None:
                self.preview.configure(image="", text=self.tr("preview.none"), height=12)
                return
            self._photo = ImageTk.PhotoImage(im)
            self.preview.configure(image=self._photo, text="", height=0)
        self.run_bg(work, done, counted=False)

    def _make_preview(self, path, size=(280, 220)):
        try:
            im = Image.open(path)
            try:
                im.draft("RGB", (size[0] * 2, size[1] * 2))
            except Exception:
                pass
            try:
                im = ImageOps.exif_transpose(im)
            except Exception:
                pass
            im.thumbnail(size)
            return im.convert("RGB")
        except Exception:
            pass
        import io
        for tag in ("-PreviewImage", "-JpgFromRaw", "-ThumbnailImage", "-OtherImage"):
            try:
                rc, so, se = self.et.run(["-b", tag, path], timeout=60)
                if so and len(so) > 100:
                    im = Image.open(io.BytesIO(so))
                    im.thumbnail(size)
                    return im.convert("RGB")
            except Exception:
                continue
        return None

    # ---------- campos: ações auxiliares ----------
    def _fill_copyright(self):
        import datetime
        author = self.acc["author"].get().strip()
        if is_multi_value(author):
            author = ""
        self.acc["copyright"].set(f"© {datetime.date.today().year} {author}".strip())

    def _clear_gps_fields(self):
        for k in ("gps_lat", "gps_lon", "gps_alt"):
            self.acc[k].set("")

    def _open_map(self):
        try:
            lat = parse_coord(self.acc["gps_lat"].get())
            lon = parse_coord(self.acc["gps_lon"].get())
        except ValueError:
            lat = lon = None
        pair = split_pair(self.acc["gps_lat"].get())
        if pair:
            try:
                lat, lon = parse_coord(pair[0]), parse_coord(pair[1])
            except ValueError:
                pass
        if lat is None or lon is None:
            messagebox.showinfo(self.tr("map.title"), self.tr("map.need_coords"))
            return
        webbrowser.open(f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=16/{lat}/{lon}")

    # ---------- aba "Todos os metadados" ----------
    def refresh_tags_table(self):
        tv = self.ttree
        tv.delete(*tv.get_children())
        if not self.current:
            self.all_info.configure(text="")
            return
        meta = self.meta.get(pkey(self.current[0]), {}).get("all", {})
        n = len(self.current)
        many = self.tr("all.info_many", n=n) if n > 1 else ""
        self.all_info.configure(
            text=self.tr("all.info_base", name=os.path.basename(self.current[0]), many=many))
        shown = dict(meta)
        for k, v in self.pending_set.items():
            shown[k] = v
        flt = self.tag_filter.get().strip().lower()
        for key, val in shown.items():
            g, _, t = key.partition(":")
            if not t:
                g, t = "", key
            ro = g in READONLY_GROUPS
            if self.only_edit.get() and ro:
                continue
            if flt and flt not in key.lower() and flt not in str(val).lower():
                continue
            disp = str(val).replace("\r", " ").replace("\n", " ⏎ ")
            if len(disp) > 500:
                disp = disp[:500] + "…"
            tags = []
            if key in self.pending_del:
                tags.append("deleted")
            elif key in self.pending_set:
                tags.append("pending")
            elif ro:
                tags.append("ro")
            tv.insert("", "end", iid=key, values=(g, t, disp), tags=tags)

    def _selected_tag_keys(self):
        return list(self.ttree.selection())

    def tag_edit(self):
        if self.busy:
            return
        if not self.current:
            return
        keys = self._selected_tag_keys()
        if not keys:
            messagebox.showinfo(self.tr("tags.edit_title"), self.tr("tags.select_one"))
            return
        key = keys[0]
        g = key.partition(":")[0]
        if g in READONLY_GROUPS:
            messagebox.showinfo(self.tr("tags.ro_title"), self.tr("tags.ro_msg", group=g))
            return
        meta = self.meta.get(pkey(self.current[0]), {}).get("all", {})
        cur = self.pending_set.get(key, meta.get(key, ""))
        if str(cur).startswith("(Binary data"):
            messagebox.showinfo(self.tr("tags.binary_title"), self.tr("tags.binary_msg"))
            return
        val = self._text_dialog(self.tr("tags.edit_dialog_title", key=key),
                                self.tr("tags.new_value_label"), str(cur))
        if val is None:
            return
        self.pending_set[key] = val
        self.pending_del.discard(key)
        self.refresh_tags_table()

    def tag_add(self):
        if self.busy:
            return
        if not self.current:
            messagebox.showinfo(self.tr("tags.add_title"), self.tr("tags.select_files_first"))
            return
        res = self._add_tag_dialog()
        if not res:
            return
        tag, val = res
        if tag.rsplit(":", 1)[-1].rstrip("#").lower() in {"filename", "directory", "testname", "hardlink", "symlink"}:
            messagebox.showinfo(self.tr("main.filename.frame"), self.tr("tags.use_filename_field"))
            return
        self.pending_set[tag] = val
        self.pending_del.discard(tag)
        self.refresh_tags_table()

    def tag_delete(self):
        if self.busy:
            return
        keys = self._selected_tag_keys()
        if not keys:
            return
        for k in keys:
            g = k.partition(":")[0]
            if g in READONLY_GROUPS:
                continue
            self.pending_del.add(k)
            self.pending_set.pop(k, None)
        self.refresh_tags_table()

    def undo_pending(self):
        if self.busy:
            return
        self.pending_set.clear()
        self.pending_del.clear()
        self.refresh_tags_table()

    # ---------- diálogos ----------
    def _make_dialog(self, title):
        d = tk.Toplevel(self.root)
        d.title(title)
        d.transient(self.root)
        d.grab_set()
        d.resizable(False, False)
        return d

    def _center(self, d):
        self._theme_dialog(d)
        d.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - d.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - d.winfo_height()) // 3
        d.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def _text_dialog(self, title, label, initial=""):
        d = self._make_dialog(title)
        res = {"v": None}
        fr = ttk.Frame(d, padding=10)
        fr.pack(fill="both", expand=True)
        ttk.Label(fr, text=label).pack(anchor="w")
        t = tk.Text(fr, width=70, height=8, wrap="word", undo=True)
        t.pack(fill="both", expand=True, pady=6)
        t.insert("1.0", initial)
        t.focus_set()
        bf = ttk.Frame(fr)
        bf.pack(fill="x")

        def ok():
            res["v"] = t.get("1.0", "end-1c")
            d.destroy()
        ttk.Button(bf, text=self.tr("common.ok"), command=ok).pack(side="right", padx=3)
        ttk.Button(bf, text=self.tr("common.cancel"), command=d.destroy).pack(side="right", padx=3)
        self._center(d)
        self.root.wait_window(d)
        return res["v"]

    def _add_tag_dialog(self):
        d = self._make_dialog(self.tr("tags.add_dialog_title"))
        res = {"v": None}
        fr = ttk.Frame(d, padding=10)
        fr.pack(fill="both", expand=True)
        ttk.Label(fr, text=self.tr("tags.add_tag_label")).pack(anchor="w")
        tagvar = tk.StringVar()
        cb = ttk.Combobox(fr, textvariable=tagvar, values=COMMON_TAGS, width=58)
        cb.pack(fill="x", pady=(2, 8))
        ttk.Label(fr, text=self.tr("tags.add_value_label")).pack(anchor="w")
        t = tk.Text(fr, width=60, height=6, wrap="word")
        t.pack(fill="both", expand=True, pady=(2, 8))
        cb.focus_set()
        bf = ttk.Frame(fr)
        bf.pack(fill="x")

        def ok():
            tag = tagvar.get().strip()
            if not tag or not re.match(r"^[A-Za-z0-9_\-:#]+$", tag):
                messagebox.showerror(self.tr("tags.invalid_title"), self.tr("tags.invalid_msg"), parent=d)
                return
            res["v"] = (tag, t.get("1.0", "end-1c"))
            d.destroy()
        ttk.Button(bf, text=self.tr("tags.add_btn"), command=ok).pack(side="right", padx=3)
        ttk.Button(bf, text=self.tr("common.cancel"), command=d.destroy).pack(side="right", padx=3)
        self._center(d)
        self.root.wait_window(d)
        return res["v"]

    # ---------- salvar ----------
    def write_opts(self, touches_file_dates=False, escape=True):
        o = (["-E"] if escape else []) + ["-charset", "exif=utf8", "-api", "LargeFileSupport=1"]
        if not self.var_backup.get():
            o.append("-overwrite_original")
        if self.var_preserve.get() and not touches_file_dates:
            o.append("-P")
        if self.var_minor.get():
            o.append("-m")
        return o

    def _report_write(self, label, results):
        tot = {"updated": 0, "unchanged": 0, "failed": 0}
        errs, warns = [], []
        for args, so, se, rc in results:
            s = summarize_output(so, se)
            if rc and not s["errors"]:
                s["errors"].append(self.tr("save.et_exit", rc=rc, msg=se.strip() or so.strip()))
                s["failed"] = max(1, s["failed"])
            for k in tot:
                tot[k] = max(tot[k], s[k])
            errs += s["errors"]
            warns += s["warnings"]
            cmd = " ".join(a if len(a) < 120 else a[:120] + "…" for a in args)
            self._log("exiftool " + (cmd[:600] + "…" if len(cmd) > 600 else cmd))
            if so.strip():
                self._log(so.strip())
            if se.strip():
                self._log(se.strip())
        msg = self.tr("save.report", label=label, updated=tot["updated"])
        if tot["unchanged"]:
            msg += self.tr("save.report_unchanged", n=tot["unchanged"])
        if tot["failed"]:
            msg += self.tr("save.report_failed", n=tot["failed"])
        if warns:
            msg += self.tr("save.report_warnings", n=len(warns))
        self.status(msg)
        return tot, errs, warns

    def cmd_save(self, then=None):
        if self.busy:
            self.status(self.tr("status.busy"))
            return
        paths = list(self.current)
        if not paths:
            messagebox.showinfo(self.tr("save.title"), self.tr("save.select_files"))
            return
        try:
            rename_plan = self._rename_plan()
            validate_rename_plan(rename_plan)
        except (ValueError, OSError) as e:
            messagebox.showerror(self.tr("main.filename.frame"), str(e))
            return
        values = self.get_values()
        args, xp, errors, fdate = build_field_args(values, self.orig)
        gargs, gerr = build_gps_args(values, self.orig)
        if gerr:
            messagebox.showerror("GPS", gerr)
            return
        args += gargs
        path_tags = {"filename", "directory", "testname", "hardlink", "symlink"}
        if any(k.rsplit(":", 1)[-1].rstrip("#").lower() in path_tags
               for k in set(self.pending_set) | self.pending_del):
            messagebox.showerror(self.tr("main.filename.frame"), self.tr("save.path_tags_err"))
            return
        for key, val in self.pending_set.items():
            args.append(f"-{key}={esc(val)}")
        for key in self.pending_del:
            args.append(f"-{key}=")
        args = ensure_iptc_utf8(args)
        if not args and not xp and not rename_plan:
            self.status(self.tr("save.nothing"))
            if then:
                then()
            return
        opts = self.write_opts(fdate)
        xp_paths = [p for p in paths if ext_of(p) in XP_EXT]
        active_lang = self.lang

        def work():
            results, problems, renamed, fresh = [], [], {}, {}
            try:
                for write_args, targets in ((args, paths), (xp, xp_paths)):
                    if write_args and targets:
                        command = opts + write_args + targets
                        rc, so, se = self.et.run_text(command)
                        results.append((command, so, se, rc))
                        report = summarize_output(so, se)
                        if rc or report["errors"] or report["failed"]:
                            problems.append(tr("save.write_failed_no_rename", lang=active_lang))
                            break
                if not problems and rename_plan:
                    renamed, rename_errors = execute_rename_plan(rename_plan)
                    problems.extend(rename_errors)
            except Exception as e:
                problems.append(tr("save.failed_exc", lang=active_lang, exc=e))
            actual_paths = [renamed.get(p, p) for p in paths]
            # O resultado da renomeação deve chegar à interface mesmo se a leitura falhar.
            try:
                fresh = self.et.read(actual_paths)
                if any(pkey(p) not in fresh for p in actual_paths):
                    problems.append(tr("save.reread_incomplete", lang=active_lang))
            except Exception as e:
                problems.append(tr("save.reread_err", lang=active_lang, exc=e))
            return results, fresh, renamed, problems

        def done(res, exc):
            self._lock_save_editor(False)
            if exc:
                self._log(self.tr("save.err_log", exc=exc))
                messagebox.showerror(self.tr("save.err_title"), str(exc))
                return
            results, fresh, renamed, problems = res
            self._apply_renamed_paths(renamed)
            self.meta.update(fresh)
            tot, errs, warns = self._report_write(self.tr("save.label"), results)
            changes = [(old, new) for old, new in renamed.items() if old != new]
            for old, new in changes:
                self._log(self.tr("save.renamed_log", old=old, new=new))
            if problems or errs or tot["failed"]:
                # Mantém os rascunhos para correção/repetição. Remove apenas nomes
                # que já foram efetivamente aplicados, inclusive após falha de leitura.
                for old, new in changes:
                    stem = self.pending_renames.get(pkey(new))
                    if stem is not None and rename_target(old, stem) == new:
                        self.pending_renames.pop(pkey(new), None)
                if len(self.current) == 1:
                    self.filename_orig = os.path.splitext(os.path.basename(self.current[0]))[0]
                    if any(dict(rename_plan).get(old) == new == self.current[0] for old, new in changes):
                        self.var_filename.set(self.filename_orig)
                    self.var_extension.set(os.path.splitext(self.current[0])[1] or self.tr("main.filename.no_ext"))
                self._update_rename_hint()
                self._update_info()
                self._update_preview()
                self._update_script_target()
                self.refresh_tags_table()
                self.sel_info.configure(text=self.tr("save.incomplete_sel", n=len(self.current)))
                for problem in problems:
                    self._log(problem)
                self.status(self.tr("save.incomplete_status"))
                messagebox.showwarning(self.tr("save.incomplete_title"),
                                       "\n".join((problems + errs)[:8]) + self.tr("save.see_log"))
                return
            self._load_selection(self.current)
            if rename_plan:
                meta_part = self.tr("save.renamed_meta_part") if results else ""
                self.status(self.tr("save.renamed_status", n=len(changes), meta_part=meta_part))
            if then:
                then()
        self._lock_save_editor(True)
        self.run_bg(work, done, self.tr("save.busy", n=len(paths)))

    def cmd_reload(self):
        if self.busy:
            return
        paths = self.selected_paths() or self.all_paths()
        if not paths:
            return
        if self.current and self.is_dirty():
            if not messagebox.askyesno(self.tr("reload.title"), self.tr("reload.discard_dirty")):
                return

        def work():
            return self.et.read(paths)

        def done(res, exc):
            if exc:
                messagebox.showerror(self.tr("common.error"), str(exc))
                return
            self.meta.update(res)
            self._load_selection(self.selected_paths())
            self.status(self.tr("reload.done"))
        self.run_bg(work, done, self.tr("reload.busy"))

    # ---------- operações em lote (usam os selecionados) ----------
    def _targets(self, title):
        t = self.selected_paths()
        if not t:
            messagebox.showinfo(title, self.tr("save.select_files"))
        return t

    def _simple_write(self, label, args, paths, file_dates=False, ask=None):
        if self.busy:
            self.status(self.tr("status.busy"))
            return
        if ask and not messagebox.askyesno(label, ask):
            return
        if self.current and self.is_dirty():
            if not messagebox.askyesno(label, self.tr("ops.discard_dirty")):
                return
        opts = self.write_opts(file_dates)

        def work():
            rc, so, se = self.et.run_text(opts + args + paths)
            fresh = self.et.read(paths)
            return [(opts + args + paths, so, se, rc)], fresh

        def done(res, exc):
            if exc:
                messagebox.showerror(self.tr("common.error"), str(exc))
                return
            results, fresh = res
            self.meta.update(fresh)
            tot, errs, warns = self._report_write(label, results)
            self._load_selection(self.selected_paths())
            if errs:
                messagebox.showwarning(label, "\n".join(errs[:8]) + self.tr("save.see_log"))
        self.run_bg(work, done, f"{label}…")

    def cmd_remove_gps(self):
        title = self.tr("ops.remove_gps.title")
        t = self._targets(title)
        if t:
            self._simple_write(title, list(GPS_CLEAR), t,
                               ask=self.tr("ops.remove_gps.ask", n=len(t)))

    def cmd_strip_all(self):
        title = self.tr("ops.strip_all.title")
        t = self._targets(title)
        if not t:
            return
        d = self._make_dialog(self.tr("ops.strip_all.dialog_title"))
        res = {"ok": False}
        fr = ttk.Frame(d, padding=12)
        fr.pack()
        state = self.tr("ops.strip_all.state_on" if self.var_backup.get() else "ops.strip_all.state_off")
        ttk.Label(fr, text=self.tr("ops.strip_all.ask", n=len(t), state=state),
                  justify="left").pack(anchor="w", pady=(0, 8))
        keep_o = tk.BooleanVar(value=True)
        keep_i = tk.BooleanVar(value=True)
        ttk.Checkbutton(fr, text=self.tr("ops.strip_all.keep_orientation"), variable=keep_o).pack(anchor="w")
        ttk.Checkbutton(fr, text=self.tr("ops.strip_all.keep_icc"), variable=keep_i).pack(anchor="w")
        bf = ttk.Frame(fr)
        bf.pack(fill="x", pady=(10, 0))

        def ok():
            res["ok"] = True
            d.destroy()
        ttk.Button(bf, text=self.tr("ops.strip_all.confirm_btn"), command=ok).pack(side="right", padx=3)
        ttk.Button(bf, text=self.tr("common.cancel"), command=d.destroy).pack(side="right", padx=3)
        self._center(d)
        self.root.wait_window(d)
        if not res["ok"]:
            return
        args = ["-all="]
        keep = []
        if keep_o.get():
            keep.append("-Orientation")
        if keep_i.get():
            keep.append("-ICC_Profile")
        if keep:
            args += ["-TagsFromFile", "@"] + keep
        self._simple_write(title, args, t)

    # ---------- limpeza de metadados (C2PA / IA / profunda) ----------
    def _report_dialog(self, title, text, width=110, height=28):
        d = self._make_dialog(title)
        d.resizable(True, True)
        fr = ttk.Frame(d, padding=10)
        fr.pack(fill="both", expand=True)
        tf = ttk.Frame(fr)
        tf.pack(fill="both", expand=True)
        t = tk.Text(tf, width=width, height=height, wrap="word", font=("Consolas", 9))
        vs = ttk.Scrollbar(tf, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=vs.set)
        t.insert("1.0", text)
        t.configure(state="disabled")
        t.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        bf = ttk.Frame(fr)
        bf.pack(fill="x", pady=(8, 0))

        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.status(self.tr("report.copied"))
        ttk.Button(bf, text=self.tr("common.close"), command=d.destroy).pack(side="right", padx=3)
        ttk.Button(bf, text=self.tr("common.copy"), command=copy).pack(side="right", padx=3)
        self._center(d)
        self.root.wait_window(d)

    def _clean_dialog(self, mode, n, can_reapply):
        d = self._make_dialog(self.tr("clean.title"))
        res = {"ok": False}
        fr = ttk.Frame(d, padding=12)
        fr.pack(fill="both", expand=True)
        ttk.Label(fr, text=self.tr("clean.heading", n=n),
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(fr, text=self.tr("clean.backup_on" if self.var_backup.get() else "clean.backup_off"),
                  style="Muted.TLabel", wraplength=520, justify="left").pack(anchor="w", pady=(2, 8))
        kind = tk.StringVar(value="deep" if mode == "deep" else "ai")

        # --- opção 1
        ttk.Radiobutton(fr, text=self.tr("clean.opt_ai"),
                        variable=kind, value="ai").pack(anchor="w")
        f1 = ttk.Frame(fr)
        f1.pack(anchor="w", padx=24, pady=(0, 8))
        v_c2pa, v_src, v_png = tk.BooleanVar(value=True), tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        w1 = [ttk.Checkbutton(f1, text=self.tr("clean.opt_c2pa"), variable=v_c2pa),
              ttk.Checkbutton(f1, text=self.tr("clean.opt_src"), variable=v_src),
              ttk.Checkbutton(f1, text=self.tr("clean.opt_png"), variable=v_png)]
        for w in w1:
            w.pack(anchor="w")

        # --- opção 2
        ttk.Radiobutton(fr, text=self.tr("clean.opt_deep"),
                        variable=kind, value="deep").pack(anchor="w")
        f2 = ttk.Frame(fr)
        f2.pack(anchor="w", padx=24, pady=(0, 8))
        ttk.Label(f2, text=self.tr("clean.keep_label")).pack(anchor="w")
        k_o, k_i, k_c, k_d = (tk.BooleanVar(value=True), tk.BooleanVar(value=True),
                              tk.BooleanVar(value=True), tk.BooleanVar(value=False))
        w2 = [ttk.Checkbutton(f2, text=self.tr("clean.keep_o"), variable=k_o),
              ttk.Checkbutton(f2, text=self.tr("clean.keep_icc"), variable=k_i),
              ttk.Checkbutton(f2, text=self.tr("clean.keep_cs"), variable=k_c),
              ttk.Checkbutton(f2, text=self.tr("clean.keep_dpi"), variable=k_d)]
        for w in w2:
            w.pack(anchor="w")

        def refresh(*_):
            for w in w1:
                w.state(["!disabled" if kind.get() == "ai" else "disabled"])
            for w in w2:
                w.state(["!disabled" if kind.get() == "deep" else "disabled"])
        kind.trace_add("write", refresh)
        refresh()

        # --- depois
        sep = ttk.Separator(fr)
        sep.pack(fill="x", pady=6)
        v_re = tk.BooleanVar(value=False)
        cb = ttk.Checkbutton(fr, text=self.tr("clean.reapply"), variable=v_re)
        cb.pack(anchor="w")
        if not can_reapply:
            cb.state(["disabled"])
        ttk.Label(fr, text=self.tr("clean.reapply_hint_ok" if can_reapply else "clean.reapply_hint_no"),
                  style="Muted.TLabel", wraplength=520, justify="left").pack(anchor="w", padx=24)
        bf = ttk.Frame(fr)
        bf.pack(fill="x", pady=(12, 0))

        def ok():
            res.update(ok=True, kind=kind.get(), c2pa=v_c2pa.get(), ai_source=v_src.get(),
                       ai_png=v_png.get(), keep_o=k_o.get(), keep_icc=k_i.get(), keep_cs=k_c.get(),
                       keep_dpi=k_d.get(), reapply=bool(v_re.get() and can_reapply))
            d.destroy()
        ttk.Button(bf, text=self.tr("clean.confirm_btn"), command=ok).pack(side="right", padx=3)
        ttk.Button(bf, text=self.tr("common.cancel"), command=d.destroy).pack(side="right", padx=3)
        self._center(d)
        self.root.wait_window(d)
        return res if res["ok"] else None

    def cmd_clean(self, mode="ai"):
        t = self._targets(self.tr("clean.title"))
        if not t:
            return
        if self.busy:
            self.status(self.tr("status.busy"))
            return
        can_reapply = {pkey(p) for p in t} == {pkey(p) for p in self.current}
        o = self._clean_dialog(mode, len(t), can_reapply)
        if not o:
            return
        if o["kind"] == "ai":
            args = build_clean_args(o["c2pa"], o["ai_source"], o["ai_png"])
            if not args:
                messagebox.showinfo(self.tr("clean.short_title"), self.tr("clean.select_one"))
                return
            config = AI_CONFIG if o["ai_png"] else None
            label = self.tr("clean.label_ai")
        else:
            args = build_deep_args(o["keep_o"], o["keep_icc"], o["keep_cs"], o["keep_dpi"])
            config = None
            label = self.tr("clean.label_deep")
        reargs = rexp = None
        if o["reapply"]:                      # valida ANTES de apagar qualquer coisa
            reargs, rexp, gerr = build_reapply_args(self.get_values(), self.pending_set)
            if gerr:
                messagebox.showerror("GPS", self.tr("clean.gps_abort", err=gerr))
                return
        elif self.current and self.is_dirty():
            if not messagebox.askyesno(label, self.tr("ops.discard_dirty")):
                return
        opts = self.write_opts(False)
        before = {pkey(p): self.meta.get(pkey(p), {}) for p in t}
        backup_on = self.var_backup.get()

        def work():
            results = []
            rc, so, se = self.et.run_text(opts + args + t, config=config)
            results.append((opts + args + t, so, se, rc))
            if reargs:
                full = opts + ensure_iptc_utf8(reargs) + t
                rc, so, se = self.et.run_text(full)
                results.append((full, so, se, rc))
            xp_paths = [p for p in t if ext_of(p) in XP_EXT]
            if rexp and xp_paths:
                full = opts + rexp + xp_paths
                rc, so, se = self.et.run_text(full)
                results.append((full, so, se, rc))
            return results, self.et.read([p for p in t if os.path.exists(p)])

        def done(res, exc):
            if exc:
                messagebox.showerror(self.tr("common.error"), str(exc))
                return
            results, fresh = res
            self.meta.update(fresh)
            tot, errs, warns = self._report_write(label, results)
            sobra_c2pa = [os.path.basename(p) for p in t
                          if (o["kind"] == "deep" or o["c2pa"]) and has_c2pa(fresh.get(pkey(p), {}))]
            sobra_ia = [os.path.basename(p) for p in t
                        if (o["kind"] == "deep" or o["ai_source"] or o["ai_png"])
                        and ai_markers(fresh.get(pkey(p), {}))]
            perdeu_icc = [os.path.basename(p) for p in t
                          if has_icc(before.get(pkey(p), {})) and not has_icc(fresh.get(pkey(p), {}))]
            lines = [self.tr("clean.res.summary", label=label, updated=tot["updated"], total=len(t))]
            if o["kind"] == "ai" or o["kind"] == "deep":
                lines.append(self.tr("clean.res.c2pa_left", files=", ".join(sobra_c2pa[:8]))
                             if sobra_c2pa else self.tr("clean.res.c2pa_none"))
                lines.append(self.tr("clean.res.ai_left", files=", ".join(sobra_ia[:8]))
                             if sobra_ia else self.tr("clean.res.ai_none"))
            if any(has_icc(before.get(pkey(p), {})) for p in t):
                lines.append(self.tr("clean.res.icc_lost", files=", ".join(perdeu_icc[:8]))
                             if perdeu_icc else self.tr("clean.res.icc_kept"))
            if o["reapply"]:
                lines.append(self.tr("clean.res.reapplied"))
            if errs:
                lines += ["", self.tr("clean.res.errors")] + errs[:6]
            if backup_on:
                lines += ["", self.tr("clean.res.backup_note")]
            problems = bool(sobra_c2pa or sobra_ia or perdeu_icc or errs or tot["failed"])
            (messagebox.showwarning if problems else messagebox.showinfo)(label, "\n".join(lines))
            self._load_selection(self.selected_paths())
        self.run_bg(work, done, f"{label}…")

    def cmd_verify(self):
        paths = self.selected_paths() or self.all_paths()
        if not paths:
            messagebox.showinfo(self.tr("verify.title"), self.tr("verify.add_first"))
            return
        shown = paths[:100]
        text = verify_report([(p, self.meta.get(pkey(p), {})) for p in shown],
                             total=len(paths), lang=self.lang)
        if self.current and self.is_dirty():
            text = self.tr("verify.unsaved_warn") + text
        self._report_dialog(self.tr("verify.dialog_title"), text)

    def cmd_sync_dates(self):
        title = self.tr("sync.title")
        t = self._targets(title)
        if t:
            args = ["-FileModifyDate<CreateDate", "-FileModifyDate<DateTimeOriginal"]
            if os.name == "nt" or sys.platform == "darwin":
                args += ["-FileCreateDate<CreateDate", "-FileCreateDate<DateTimeOriginal"]
            self._simple_write(title, args, t, file_dates=True,
                               ask=self.tr("sync.ask", n=len(t)))

    def cmd_delete_backups(self):
        title = self.tr("backups.del.title")
        t = self._targets(title)
        if t:
            self._simple_write(title, ["-delete_original!"], t, ask=self.tr("backups.del.ask"))

    def cmd_restore_backups(self):
        title = self.tr("backups.rest.title")
        t = self._targets(title)
        if t:
            self._simple_write(title, ["-restore_original"], t, ask=self.tr("backups.rest.ask"))

    def cmd_shift_dates(self):
        title = self.tr("shift.title")
        t = self._targets(title)
        if not t:
            return
        d = self._make_dialog(title)
        res = {"ok": False}
        fr = ttk.Frame(d, padding=12)
        fr.pack()
        ttk.Label(fr, text=self.tr("shift.desc", n=len(t)), justify="left").pack(anchor="w", pady=(0, 8))
        sign = tk.IntVar(value=1)
        rf = ttk.Frame(fr)
        rf.pack(anchor="w")
        ttk.Radiobutton(rf, text=self.tr("shift.add"), variable=sign, value=1).pack(side="left", padx=4)
        ttk.Radiobutton(rf, text=self.tr("shift.sub"), variable=sign, value=-1).pack(side="left", padx=4)
        sf = ttk.Frame(fr)
        sf.pack(anchor="w", pady=8)
        spins = {}
        unit_specs = [("years", 100), ("months", 11), ("days", 365),
                      ("hours", 23), ("min", 59), ("sec", 59)]
        for i, (key, mx) in enumerate(unit_specs):
            ttk.Label(sf, text=self.tr(f"shift.{key}")).grid(row=0, column=i, padx=4)
            v = tk.StringVar(value="0")
            ttk.Spinbox(sf, from_=0, to=mx, width=5, textvariable=v).grid(row=1, column=i, padx=4)
            spins[key] = v
        v1 = tk.BooleanVar(value=True)
        v2 = tk.BooleanVar(value=True)
        v3 = tk.BooleanVar(value=True)
        ttk.Checkbutton(fr, text=self.tr("shift.tag.orig"), variable=v1).pack(anchor="w")
        ttk.Checkbutton(fr, text=self.tr("shift.tag.create"), variable=v2).pack(anchor="w")
        ttk.Checkbutton(fr, text=self.tr("shift.tag.modify"), variable=v3).pack(anchor="w")
        bf = ttk.Frame(fr)
        bf.pack(fill="x", pady=(10, 0))

        def ok():
            try:
                for v in spins.values():
                    int(v.get())
            except ValueError:
                messagebox.showerror(self.tr("shift.invalid_title"), self.tr("shift.invalid_msg"), parent=d)
                return
            res["ok"] = True
            d.destroy()
        ttk.Button(bf, text=self.tr("common.apply"), command=ok).pack(side="right", padx=3)
        ttk.Button(bf, text=self.tr("common.cancel"), command=d.destroy).pack(side="right", padx=3)
        self._center(d)
        self.root.wait_window(d)
        if not res["ok"]:
            return
        tags = [n for n, v in (("DateTimeOriginal", v1), ("CreateDate", v2), ("ModifyDate", v3)) if v.get()]
        if not tags:
            return
        iv = [int(spins[k].get()) for k, _ in unit_specs]
        if not any(iv):
            return
        args = shift_args(sign.get(), *iv, tags)
        self._simple_write(title, args, t)

    # ---------- clonar ----------
    def cmd_clone(self):
        paths = self.all_paths()
        if len(paths) < 2:
            messagebox.showinfo(self.tr("clone.short_title"), self.tr("clone.need_two"))
            return
        sel = self.selected_paths()
        src_default = sel[0] if sel else paths[0]
        d = self._make_dialog(self.tr("clone.title"))
        res = {"ok": False}
        fr = ttk.Frame(d, padding=12)
        fr.pack(fill="both", expand=True)
        ttk.Label(fr, text=self.tr("clone.from_label")).grid(row=0, column=0, sticky="w")
        names = [f"{i + 1}. {os.path.basename(p)}" for i, p in enumerate(paths)]
        src_var = tk.StringVar(value=names[paths.index(src_default)])
        cb = ttk.Combobox(fr, textvariable=src_var, values=names, state="readonly", width=60)
        cb.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 10))

        ttk.Label(fr, text=self.tr("clone.to_label")).grid(row=2, column=0, sticky="w")
        lbf = ttk.Frame(fr)
        lbf.grid(row=3, column=0, columnspan=2, sticky="nsew")
        lb = tk.Listbox(lbf, selectmode="extended", exportselection=False, height=8, width=62)
        lsb = ttk.Scrollbar(lbf, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=lsb.set)
        lb.pack(side="left", fill="both", expand=True)
        lsb.pack(side="right", fill="y")
        for n in names:
            lb.insert("end", n)
        si = paths.index(src_default)
        others_sel = [paths.index(p) for p in sel if p != src_default and p in paths]
        for i in (others_sel if others_sel else [j for j in range(len(paths)) if j != si]):
            lb.selection_set(i)
        qb = ttk.Frame(fr)
        qb.grid(row=4, column=0, columnspan=2, sticky="w", pady=(2, 8))
        ttk.Button(qb, text=self.tr("clone.btn_all"), command=lambda: lb.selection_set(0, "end")).pack(side="left", padx=2)
        ttk.Button(qb, text=self.tr("clone.btn_none"), command=lambda: lb.selection_clear(0, "end")).pack(side="left", padx=2)

        gf = ttk.LabelFrame(fr, text=self.tr("clone.what_frame"))
        gf.grid(row=5, column=0, columnspan=2, sticky="ew", pady=4)
        mode = tk.StringVar(value="all")
        ttk.Radiobutton(gf, text=self.tr("clone.all_groups"), variable=mode,
                        value="all").pack(anchor="w", padx=6, pady=2)
        ttk.Radiobutton(gf, text=self.tr("clone.only_groups"), variable=mode,
                        value="groups").pack(anchor="w", padx=6)
        gvars = []
        gr = ttk.Frame(gf)
        gr.pack(anchor="w", padx=24, pady=(0, 4))
        for key, arg in CLONE_GROUPS:
            disp = self.tr(key) if "." in key else key
            v = tk.BooleanVar(value=key in ("EXIF", "XMP", "IPTC"))
            ttk.Checkbutton(gr, text=disp, variable=v).pack(side="left", padx=4)
            gvars.append((v, arg))

        of = ttk.LabelFrame(fr, text=self.tr("clone.opts_frame"))
        of.grid(row=6, column=0, columnspan=2, sticky="ew", pady=4)
        ov = tk.BooleanVar(value=True)
        sg = tk.BooleanVar(value=True)
        us = tk.BooleanVar(value=False)
        cl = tk.BooleanVar(value=False)
        ttk.Checkbutton(of, text=self.tr("clone.opt.overwrite"), variable=ov).pack(anchor="w", padx=6)
        ttk.Checkbutton(of, text=self.tr("clone.opt.skip_geom"), variable=sg).pack(anchor="w", padx=6)
        ttk.Checkbutton(of, text=self.tr("clone.opt.clear_first"), variable=cl).pack(anchor="w", padx=6)
        ttk.Checkbutton(of, text=self.tr("clone.opt.unsafe"), variable=us).pack(anchor="w", padx=6)
        bf = ttk.Frame(fr)
        bf.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        def ok():
            if not lb.curselection():
                messagebox.showerror(self.tr("clone.short_title"), self.tr("clone.err_no_dst"), parent=d)
                return
            if mode.get() == "groups" and not any(v.get() for v, _ in gvars):
                messagebox.showerror(self.tr("clone.short_title"), self.tr("clone.err_no_group"), parent=d)
                return
            res["ok"] = True
            res["src"] = paths[cb.current()]
            res["dst"] = [paths[i] for i in lb.curselection() if paths[i] != res["src"]]
            d.destroy()
        ttk.Button(bf, text=self.tr("clone.btn_ok"), command=ok).pack(side="right", padx=3)
        ttk.Button(bf, text=self.tr("common.cancel"), command=d.destroy).pack(side="right", padx=3)
        self._center(d)
        self.root.wait_window(d)
        if not res["ok"] or not res["dst"]:
            return
        args = build_clone_args(res["src"], all_groups=(mode.get() == "all"),
                                groups=[a for v, a in gvars if v.get()], overwrite=ov.get(),
                                skip_geometry=sg.get(), unsafe=us.get(), clear_first=cl.get())
        self._clone_run(args, res["dst"], res["src"])

    def _clone_run(self, args, dst, src):
        if self.busy:
            self.status(self.tr("status.busy"))
            return
        if self.current and self.is_dirty():
            if not messagebox.askyesno(self.tr("clone.short_title"), self.tr("ops.discard_dirty")):
                return
        opts = self.write_opts(False)

        def work():
            rc, so, se = self.et.run_text(opts + args + dst)
            fresh = self.et.read(dst)
            return [(opts + args + dst, so, se, rc)], fresh

        def done(res, exc):
            if exc:
                messagebox.showerror(self.tr("common.error"), str(exc))
                return
            results, fresh = res
            self.meta.update(fresh)
            tot, errs, warns = self._report_write(
                self.tr("clone.done_label", src=os.path.basename(src), n=len(dst)), results)
            self._load_selection(self.selected_paths())
            if errs:
                messagebox.showwarning(self.tr("clone.short_title"), "\n".join(errs[:8]) + self.tr("save.see_log"))
        self.run_bg(work, done, self.tr("clone.busy"))

    # ---------- presets de assinatura ----------
    def _rebuild_preset_menu(self):
        m = self.preset_menu
        m.delete(0, "end")
        presets = self.cfg.get("presets", {})
        if presets:
            sub = tk.Menu(m, tearoff=0)
            for name in sorted(presets):
                sub.add_command(label=name, command=lambda n=name: self.apply_preset(n))
            m.add_cascade(label=self.tr("menu.signature.apply"), menu=sub)
            sub2 = tk.Menu(m, tearoff=0)
            for name in sorted(presets):
                sub2.add_command(label=name, command=lambda n=name: self.delete_preset(n))
            m.add_cascade(label=self.tr("menu.signature.delete"), menu=sub2)
        else:
            m.add_command(label=self.tr("menu.signature.none"), state="disabled")
        m.add_separator()
        m.add_command(label=self.tr("menu.signature.save"), command=self.save_preset)

    def save_preset(self):
        name = self._text_dialog(self.tr("preset.save_title"), self.tr("preset.save_prompt"), "")
        if not name or not name.strip():
            return
        name = name.strip().splitlines()[0]
        vals = {}
        for fid in PRESET_FIELDS:
            v = self.acc[fid].get()
            if v and not is_multi_value(v):
                vals[fid] = v
        if not vals:
            messagebox.showinfo(self.tr("preset.short_title"), self.tr("preset.need_field"))
            return
        self.cfg.setdefault("presets", {})[name] = vals
        save_cfg(self.cfg, self.cfgpath)
        self.status(self.tr("preset.saved", name=name))

    def apply_preset(self, name):
        if self.busy:
            return
        vals = self.cfg.get("presets", {}).get(name)
        if not vals:
            return
        if not self.current:
            messagebox.showinfo(self.tr("preset.short_title"), self.tr("preset.select_files"))
            return
        for fid, v in vals.items():
            if fid in self.acc:
                self.acc[fid].set(v)
        self.status(self.tr("preset.applied", name=name))

    def delete_preset(self, name):
        if messagebox.askyesno(self.tr("preset.del_title"), self.tr("preset.del_ask", name=name)):
            self.cfg.get("presets", {}).pop(name, None)
            save_cfg(self.cfg, self.cfgpath)

    # ---------- exportar ----------
    def cmd_export(self, fmt):
        paths = self.selected_paths() or self.all_paths()
        if not paths:
            messagebox.showinfo(self.tr("export.title"), self.tr("verify.add_first"))
            return
        ext = {"json": ".json", "csv": ".csv", "txt": ".txt"}[fmt]
        fn = filedialog.asksaveasfilename(title=self.tr("export.dialog_title"), defaultextension=ext,
                                          initialfile=self.tr("export.default_file") + ext,
                                          filetypes=[(fmt.upper(), "*" + ext)])
        if not fn:
            return
        try:
            if fmt == "json":
                data = {p: self.meta.get(pkey(p), {}).get("all", {}) for p in paths}
                with open(fn, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            elif fmt == "csv":
                with open(fn, "w", encoding="utf-8-sig", newline="") as f:
                    w = csv.writer(f, delimiter=";")
                    w.writerow([self.tr("export.csv.file"), self.tr("export.csv.group"),
                                self.tr("export.csv.tag"), self.tr("export.csv.value")])
                    for p in paths:
                        for k, v in self.meta.get(pkey(p), {}).get("all", {}).items():
                            g, _, t = k.partition(":")
                            w.writerow([p, g, t, v])
            else:
                with open(fn, "w", encoding="utf-8") as f:
                    for p in paths:
                        f.write(f"==== {p}\n")
                        for k, v in self.meta.get(pkey(p), {}).get("all", {}).items():
                            f.write(f"{k:<40}: {v}\n")
                        f.write("\n")
            self.status(self.tr("export.done", fn=fn))
        except Exception as e:  # noqa
            messagebox.showerror(self.tr("export.title"), str(e))

    # ---------- sobre / sair ----------
    def cmd_about(self):
        lang_desc = language_display_name(self.lang)
        if self.lang_setting == "system":
            lang_desc = f"{self.tr('menu.options.lang_system')} → {lang_desc}"
        messagebox.showinfo(
            self.tr("about.title"),
            self.tr("about.body", app=APP_NAME, version=APP_VERSION, et_ver=self.et.version(),
                    et_path=self.et.path, cfg_path=self.cfgpath, lang=lang_desc))

    def on_close(self):
        if self.busy:
            self.status(self.tr("close.busy"))
            return
        if self.current and self.is_dirty():
            r = messagebox.askyesnocancel(self.tr("close.title"), self.tr("close.ask"))
            if r is None:
                return
            if r:
                self.cmd_save(then=self._really_close)
                return
        self._really_close()

    def _really_close(self):
        try:
            self.cfg["geometry"] = self.root.geometry().split("+")[0]
        except Exception:
            pass
        save_cfg(self.cfg, self.cfgpath)
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    cfg, cfgpath = load_cfg()
    set_language(resolve_language(cfg))
    if tk is None:
        print(tr("main.no_tk"))
        sys.exit(1)
    path = find_exiftool(cfg.get("exiftool_path", ""))
    if not path:
        r = tk.Tk()
        r.withdraw()
        messagebox.showwarning(APP_NAME, tr("main.no_exiftool"))
        p = filedialog.askopenfilename(title=tr("main.locate_exiftool"),
                                       filetypes=[("ExifTool", "exiftool*.exe exiftool"),
                                                  (tr("common.all_files"), "*.*")])
        r.destroy()
        if not p:
            sys.exit(1)
        cfg["exiftool_path"] = p
        save_cfg(cfg, cfgpath)
        path = p
    app = App(ExifTool(path), cfg, cfgpath)
    # arquivos passados na linha de comando / arrastados sobre o .exe
    args = [a for a in sys.argv[1:] if os.path.exists(a)]
    if args:
        app.root.after(300, lambda: app.add_paths(args))
    app.run()


# Table quality-of-life extensions; no binary decoders.
import io

def serialize(data, fmt, lang=None):
    if fmt == 'json':
        return json.dumps(data, ensure_ascii=False, indent=2)
    stream = io.StringIO(newline='')
    if fmt == 'csv':
        writer = csv.writer(stream, delimiter=';')
        writer.writerow([tr('export.csv.file', lang=lang), 'tag', tr('export.csv.value', lang=lang)])
        for path, tags in data.items():
            for key, value in tags.items():
                writer.writerow([path, key, json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value])
    else:
        for path, tags in data.items():
            stream.write(tr('export.txt.file', lang=lang, path=path))
            for key, value in tags.items():
                stream.write(f'{key}: {value}\n')
            stream.write('\n')
    return stream.getvalue()

def install(App, pkey):
    original_build = App._build_all_tab

    def data_for(self, all_tags=False):
        if not self.current:
            raise ValueError(self.tr('ext.select_file'))
        # Table displays the first current file, not an aggregate of the batch.
        path = self.current[0]
        tags = dict(self.meta.get(pkey(path), {}).get('all', {}))
        if not all_tags:
            keys = self._selected_tag_keys()
            if not keys:
                raise ValueError(self.tr('ext.select_tag'))
            tags = {k: tags[k] for k in keys if k in tags}
        return {path: tags}

    def transfer(self, all_tags=False, fmt='json', clipboard=False):
        try:
            data = data_for(self, all_tags)
            text = serialize(data, fmt, lang=self.lang)
            if clipboard:
                self.root.clipboard_clear()
                self.root.clipboard_append(text)
                self.status(self.tr('ext.copied'))
            else:
                dest = filedialog.asksaveasfilename(defaultextension='.' + fmt,
                    initialfile=self.tr('export.default_file') + '.' + fmt,
                    filetypes=[(fmt.upper(), '*.' + fmt)])
                if dest:
                    Path(dest).write_text(text, encoding='utf-8-sig' if fmt == 'csv' else 'utf8')
                    self._log(self.tr('ext.exported_log', dest=dest))
        except Exception as e:
            messagebox.showerror(self.tr('ext.meta_title'), str(e), parent=self.root)

    def view_headers(self):
        try:
            data = data_for(self)
            headers_viewer(self, data)
        except Exception as exc:
            messagebox.showerror(self.tr('ext.headers_title'), str(exc), parent=self.root)

    def build(self, parent):
        frame = original_build(self, parent)
        bar = ttk.Frame(frame)
        bar.pack(fill='x', padx=6, pady=4, before=self.all_info)
        ttk.Button(bar, text=self.tr('ext.btn.view_headers'), command=lambda: view_headers(self)).pack(side='left')
        button = ttk.Menubutton(bar, text=self.tr('ext.btn.copy_export'))
        button.pack(side='left', padx=6)
        menu = tk.Menu(button, tearoff=False)
        button.configure(menu=menu)
        for all_tags, label in ((False, self.tr('ext.menu.selected_tags')),
                                (True, self.tr('ext.menu.all_tags'))):
            sub = tk.Menu(menu, tearoff=False)
            menu.add_cascade(label=label, menu=sub)
            for fmt in ('json', 'csv', 'txt'):
                sub.add_command(label=self.tr('ext.menu.copy_fmt', fmt=fmt.upper()),
                                command=lambda a=all_tags, f=fmt: transfer(self, a, f, True))
                sub.add_command(label=self.tr('ext.menu.export_fmt', fmt=fmt.upper()),
                                command=lambda a=all_tags, f=fmt: transfer(self, a, f))
        ttk.Label(bar, text=self.tr('ext.bar_note'), style='Muted.TLabel').pack(side='left')
        tv = self.ttree
        tv.bind('<Control-c>', lambda e: (transfer(self, clipboard=True), 'break')[-1])
        tv.bind('<Control-a>', lambda e: (tv.selection_set(tv.get_children()), 'break')[-1])
        tv.bind('<Button-3>', lambda e: context(e))
        def context(e):
            row = tv.identify_row(e.y)
            if row and row not in tv.selection():
                tv.selection_set(row)
            popup = tk.Menu(tv, tearoff=False)
            popup.add_command(label=self.tr('ext.btn.view_headers'), command=lambda: view_headers(self))
            popup.add_cascade(label=self.tr('ext.ctx.copy_export'), menu=menu)
            popup.tk_popup(e.x_root, e.y_root)
        drag = {}
        edges = [tk.Frame(tv, bg='#3a86ff') for _ in range(4)]
        def start(e):
            if tv.identify_region(e.x, e.y) in ('heading', 'separator'):
                drag.clear()
                return
            drag.update(x=e.x, y=e.y, baseline=set(tv.selection()) if e.state & 4 else set(), active=False)
        def move(e):
            if not drag or abs(e.x-drag['x']) + abs(e.y-drag['y']) < 6:
                return
            drag['active'] = True
            x1, x2 = sorted((drag['x'], e.x))
            y1, y2 = sorted((drag['y'], e.y))
            edges[0].place(x=x1,y=y1,width=max(1,x2-x1),height=1)
            edges[1].place(x=x1,y=y2,width=max(1,x2-x1),height=1)
            edges[2].place(x=x1,y=y1,width=1,height=max(1,y2-y1))
            edges[3].place(x=x2,y=y1,width=1,height=max(1,y2-y1))
            hits = set(drag['baseline'])
            for item in tv.get_children():
                box = tv.bbox(item)
                if box:
                    x,y,w,h = box
                    if x <= x2 and x+w >= x1 and y <= y2 and y+h >= y1:
                        hits.add(item)
            tv.selection_set(list(hits))
            return 'break'
        def end(e):
            for edge in edges:
                edge.place_forget()
            active = drag.get('active')
            drag.clear()
            if active:
                return 'break'
        tv.bind('<ButtonPress-1>', start, add='+')
        tv.bind('<B1-Motion>', move)
        tv.bind('<ButtonRelease-1>', end)
        return frame

    App._build_all_tab = build
    App.view_headers = view_headers
    App.transfer_metadata = transfer

    # Guard every built-in write entry point, including scripts and cloning.
    def guarded(method):
        def call(self, *args, **kwargs):
            signed = any(any(any(token in k.lower() for token in ('c2pa', 'jumbf', 'cbor', 'signature'))
                             for k in meta.get('all', {})) for meta in self.meta.values())
            if signed and not getattr(self, '_signature_ack', False):
                if not messagebox.askyesno(self.tr('ext.sig.title'),
                    self.tr('ext.sig.ask'), parent=self.root):
                    return
                self._log(self.tr('ext.sig.log'))
            previous = getattr(self, '_signature_ack', False)
            self._signature_ack = True
            try:
                return method(self, *args, **kwargs)
            finally:
                self._signature_ack = previous
        return call
    for name in ('cmd_save', '_simple_write', 'cmd_clean', '_clone_run', 'cmd_script_run'):
        setattr(App, name, guarded(getattr(App, name)))


def headers_viewer(app, data):
    """Display saved ExifTool values as-is; never extract or decode binary data."""
    path, tags = next(iter(data.items()))
    sections = []
    for key, value in tags.items():
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
        sections.append('=== ' + key + ' ===\n' + text)
    transcript = '\n\n'.join(sections)
    dialog = tk.Toplevel(app.root)
    dialog.title(app.tr('headers.title'))
    dialog.geometry('1000x700')
    ttk.Label(dialog, text=path, wraplength=950).pack(anchor='w', padx=10, pady=6)
    ttk.Label(dialog, text=app.tr('headers.subtitle')).pack(anchor='w', padx=10)
    bar = ttk.Frame(dialog)
    bar.pack(fill='x', padx=8, pady=6)
    frame = ttk.Frame(dialog)
    frame.pack(fill='both', expand=True, padx=8, pady=8)
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    text = tk.Text(frame, wrap='none', font=('Consolas', 10))
    vertical = ttk.Scrollbar(frame, orient='vertical', command=text.yview)
    horizontal = ttk.Scrollbar(frame, orient='horizontal', command=text.xview)
    text.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    text.grid(row=0, column=0, sticky='nsew')
    vertical.grid(row=0, column=1, sticky='ns')
    horizontal.grid(row=1, column=0, sticky='ew')
    preview = transcript[:2000000]
    if len(preview) < len(transcript):
        preview += app.tr('headers.preview_limited')
    text.insert('1.0', preview)
    text.configure(state='disabled')
    wrap = tk.BooleanVar(master=dialog, value=False)
    def toggle():
        text.configure(wrap='word' if wrap.get() else 'none')
        if wrap.get():
            text.xview_moveto(0)
            horizontal.grid_remove()
        else:
            horizontal.grid()
    def copy():
        app.root.clipboard_clear()
        app.root.clipboard_append(transcript)
        app.status(app.tr('headers.copied'))
    def export():
        dest = filedialog.asksaveasfilename(parent=dialog, defaultextension='.txt',
            initialfile=app.tr('headers.default_file'), filetypes=[(app.tr('headers.text_filter'), '*.txt')])
        if dest:
            try:
                if Path(dest).resolve() == Path(path).resolve():
                    raise ValueError(app.tr('headers.same_file_err'))
                Path(dest).write_text(transcript, encoding='utf8')
                app.status(app.tr('headers.exported', dest=dest))
            except Exception as exc:
                messagebox.showerror(app.tr('export.title'), str(exc), parent=dialog)
    ttk.Checkbutton(bar, text=app.tr('headers.wrap'), variable=wrap, command=toggle).pack(side='left')
    ttk.Button(bar, text=app.tr('headers.copy_btn'), command=copy).pack(side='left', padx=8)
    ttk.Button(bar, text=app.tr('headers.export_btn'), command=export).pack(side='left')
    app._theme_dialog(dialog)

install(App, pkey)

if __name__ == '__main__':
    main()
