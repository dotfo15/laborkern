"""Gemeinsame Fixtures. Tests schreiben nie in die echte %APPDATA%-Einstellungsdatei.

Als Programm dient eines mit den Angaben von Kornverteilung: so prüfen die Tests auch, dass laborkern
dessen bisheriges Verhalten (Dateinamen, Pipe-Namen, Setup-Namen) unverändert nachbildet.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from laborkern import App, einrichten

ROOT = Path(__file__).resolve().parent.parent
APP = einrichten(App(name="Kornverteilung", kurz="kornverteilung", version="0.5.0", projekt_ext=".korn",
                     norm="DIN EN ISO 17892-4", repo="dotfo15/kornverteilung", ordner=ROOT))
EINRICHTEN = ("from laborkern import App, einrichten; einrichten(App(name='Kornverteilung', kurz='kornverteilung', "
              "version='0.5.0', projekt_ext='.korn'))")


@pytest.fixture(autouse=True)
def _settings_tmp(tmp_path, monkeypatch):
    from laborkern.gui import einstellungen
    monkeypatch.setattr(einstellungen, "SETTINGS", tmp_path / "Kornverteilung" / "einstellungen.json")
    monkeypatch.delenv("KORNVERTEILUNG_GITHUB_TOKEN", raising=False)


@pytest.fixture(scope="session")
def hauptfenster():
    """Ein Hauptfenster für alle GUI-Tests der Sitzung: Ein zweites Tk() nach destroy() findet unter Windows
    manchmal init.tcl nicht mehr. Ohne Anzeige werden die Tests übersprungen."""
    import tkinter as tk
    from laborkern.gui import sprache, update
    from testfenster import TestFenster
    update.Updater.check_on_startup = lambda self: None
    sprache.init("de")
    try:
        a = TestFenster(None)
    except tk.TclError as e:
        pytest.skip(f"keine Anzeige: {e}")
    a.update()
    yield a
    a.destroy()
    a.freigeben()
