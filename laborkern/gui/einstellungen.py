"""Einstellungsdatei %APPDATA%/<Programm>/einstellungen.json: Sprache, zuletzt geöffnete Projekte,
gespeicherte Listen (Bibliotheken), Update-Prüfung, eingeklappte Abschnitte.

SETTINGS: fester Pfad (Tests); sonst gilt der Ordner aus laborkern.app.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from ..app import app

SETTINGS: Path | None = None


def pfad() -> Path:
    return SETTINGS if SETTINGS is not None else app().einstellungen_ordner / "einstellungen.json"


def ordner() -> Path:
    return pfad().parent


def load_settings() -> dict:
    try:
        return json.loads(pfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(data: dict) -> None:
    p = pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def library(kind: str) -> dict:
    """Gespeicherte Liste einer Art (z. B. Siebsätze 'siebsaetze'): Name -> Wert."""
    return load_settings().get(kind, {})


def library_store(kind: str, name: str, value) -> None:
    st = load_settings()
    lib = st.setdefault(kind, {})
    if value is None:
        lib.pop(name, None)
    else:
        lib[name] = value
    save_settings(st)


ZULETZT_MAX = 10


def zuletzt() -> list[Path]:
    """Zuletzt geöffnete oder gespeicherte Projekte, neuestes zuerst."""
    werte = load_settings().get("zuletzt", [])
    return [Path(p) for p in werte if isinstance(p, str)] if isinstance(werte, list) else []


def _gleich(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def zuletzt_merken(path, entfernen: bool = False) -> None:
    """path an den Anfang der Liste setzen (oder mit entfernen=True aus ihr löschen)."""
    path = Path(path).resolve() if not entfernen else Path(path)
    st = load_settings()
    liste = [p for p in zuletzt() if not _gleich(p, path)]
    if not entfernen:
        liste.insert(0, path)
    st["zuletzt"] = [str(p) for p in liste[:ZULETZT_MAX]]
    try:
        save_settings(st)
    except OSError:
        pass
