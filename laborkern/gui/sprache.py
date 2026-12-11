"""Sprache der Oberfläche. Wird beim Start aus den Einstellungen gesetzt; Wechsel baut das Fenster neu auf.

    T("Kurve {n}", n=2)   Text in der Sprache der Oberfläche
"""
from __future__ import annotations

from .. import i18n

from .einstellungen import load_settings, save_settings

UI = i18n.STANDARD


def init(code: str | None = None) -> str:
    """Sprache der Oberfläche setzen (Standard: aus den Einstellungen). Gilt auch für Texte aus korn,
    solange kein Block mit eigener Sprache (Formblatt) läuft."""
    global UI
    UI = i18n.sprache_ok(code if code is not None else load_settings().get("sprache"))
    i18n.set_lang(UI)
    return UI


def store(code: str) -> None:
    st = load_settings()
    st["sprache"] = i18n.sprache_ok(code)
    save_settings(st)


def T(text: str, **kw) -> str:
    return i18n.tr(text, lang=UI, **kw)
