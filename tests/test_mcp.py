"""Steuerkanal-Hilfen ohne Fenster: Namen, englische Meldungen, Fenster wählen."""
from __future__ import annotations

import subprocess
import sys

import pytest

from laborkern.gui import steuerung
from laborkern.mcp import fenster


def test_namen_wie_bisher():
    assert steuerung.praefix().startswith("kornverteilung-") and steuerung.praefix().endswith("-")
    assert steuerung.adresse(42).endswith("-42") or steuerung.adresse(42).endswith("-42.sock")


def test_meldungen_englisch(monkeypatch, tmp_path):
    assert steuerung.tr("control.unknown_error") == "unknown error"
    assert steuerung.tr("gibt.es_nicht") == "gibt.es_nicht"
    kat = tmp_path / "en.py"
    kat.write_text('TEXTE = {"mcp.window_pid_projekt": "window {pid}: {projekt}{ungespeichert}", "app.x": "X"}',
                   encoding="utf-8")
    monkeypatch.setattr(steuerung, "_EN_DATEIEN", [])
    monkeypatch.setattr(steuerung, "_EN", None)
    steuerung.en_katalog_anmelden(kat)
    assert steuerung.tr("app.x") == "X" and steuerung.tr("control.unknown_error") == "unknown error"
    assert fenster.kurzliste([{"pid": 3, "path": "a.korn"}]) == "window 3: a.korn"
    monkeypatch.setattr(steuerung, "_EN", None)


def test_fenster_waehlen(monkeypatch):
    monkeypatch.setattr(steuerung, "fenster_pids", lambda: [])
    with pytest.raises(fenster.Fensterfehler, match="^No Kornverteilung window open"):
        fenster.waehlen(None, starten_wenn_keins=False)
    alle = [{"pid": 1, "path": None, "unsaved_changes": True}, {"pid": 2, "path": "C:/a.korn"}]
    assert fenster.kurzliste(alle) == "pid 1: unsaved project, unsaved; pid 2: C:/a.korn"
    monkeypatch.setattr(fenster, "fenster", lambda: alle)
    monkeypatch.setattr(steuerung, "fenster_pids", lambda: [1, 2])
    with pytest.raises(fenster.Fensterfehler, match="^Several windows open; .*Open: pid 1"):
        fenster.waehlen(None)
    assert fenster.waehlen("2") == 2 and fenster.waehlen("a.korn") == 2 and fenster.waehlen("a") == 2
    with pytest.raises(fenster.Fensterfehler, match="^No unique window for “x.korn”"):
        fenster.waehlen("x.korn")


def test_ohne_tk_und_matplotlib():
    """Ein MCP-Server lädt Steuerkanal und Fensterhilfe ohne Tk und matplotlib."""
    code = ("import sys; from laborkern import App, einrichten; einrichten(App(name='A', kurz='a', version='1'))\n"
            "from laborkern.mcp import fenster; from laborkern.gui import steuerung; steuerung.tr('control.unknown_error')\n"
            "bad = [m for m in ('tkinter', 'matplotlib', 'numpy', 'pymupdf') if m in sys.modules]\n"
            "print(','.join(bad))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == ""
