"""Projektdatei: lesbares JSON mit der Endung des Programms (App.projekt_ext).

Jede Datei trägt "format" (Aufbau der Datei, ganze Zahl) und "programmversion". Ein Programm öffnet nur
Formate bis zu seinem höchsten lesbaren Format; gespeichert wird das kleinste passende, damit ältere
Versionen Dateien ohne neue Angaben weiter öffnen.
"""
from __future__ import annotations

import json
from pathlib import Path

from .app import app
from .i18n import sprache_ok, tr

EXPORT_EXTS = (".pdf", ".png")      # exportierte Formblätter, aus denen sich das Projekt wieder öffnen lässt


def blatt_sprache(project: dict) -> str:
    """Sprache von Formblatt und Protokoll (meta.sprache: "de" | "en"; fehlt oder unbekannt -> "de")."""
    return sprache_ok((project.get("meta") or {}).get("sprache"))


def load_project(path, max_format: int = 1, nachbearbeiten=None) -> dict:
    """Projektdatei (JSON) oder ein exportiertes PDF/PNG mit eingebettetem Projekt.
    max_format: höchstes Format, das das Programm lesen kann; nachbearbeiten: siehe einbetten.projekt_aus_export."""
    if Path(path).suffix.lower() in EXPORT_EXTS:
        from .einbetten import projekt_aus_export
        data = projekt_aus_export(path, nachbearbeiten)
        if data is None:
            raise ValueError(tr("project.file_contains_no_embedded_project_only", name=app().name))
    else:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    fmt = data.get("format", 1)
    if not isinstance(fmt, int) or fmt > max_format:
        raise ValueError(tr("project.file_was_saved_by_newer_program",
                            version=data.get("programmversion", "?"), installiert=app().version,
                            name=app().name))
    return data


def project_bytes(project: dict, format: int = 1) -> bytes:
    """Inhalt einer Projektdatei (auch zum Einbetten in PDF und PNG)."""
    data = {"format": format, "programmversion": app().version,
            **{k: v for k, v in project.items() if k not in ("format", "programmversion")}}
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


def save_project(path, project: dict, format: int = 1) -> None:
    Path(path).write_bytes(project_bytes(project, format))
