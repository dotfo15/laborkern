"""DokumentFenster mit einem kleinsten Programm: Speichern, Öffnen, Rückgängig, Sperre, Export, Token-Dialog."""
from __future__ import annotations

import pytest

from laborkern import sperre
from laborkern.gui import update


@pytest.fixture
def fenster(hauptfenster):
    a = hauptfenster
    a._sperre_setzen(None)
    a.path = None
    a.apply({})
    a._ausgangszustand()
    return a


def test_titel_und_ansicht(fenster):
    assert fenster.title().startswith("Kornverteilung 0.5.0 – DIN EN ISO 17892-4")
    fenster.render()


def test_aendern_rueckgaengig_wiederholen(fenster):
    fenster.felder["pruefungs_nr"].set("A-1")
    assert fenster.geaendert() and fenster.title().startswith("Kornverteilung 0.5.0 – *")
    fenster.rueckgaengig()
    assert fenster.felder["pruefungs_nr"].get() == "" and not fenster.geaendert()
    fenster.wiederholen()
    assert fenster.felder["pruefungs_nr"].get() == "A-1"


def test_speichern_sperren_oeffnen(fenster, tmp_path, monkeypatch):
    p = tmp_path / "Probe.korn"
    fenster.felder["pruefungs_nr"].set("B-2")
    monkeypatch.setattr("laborkern.gui.fenster.filedialog.asksaveasfilename", lambda **kw: str(p))
    assert fenster.save_as() and p.exists() and not fenster.geaendert()
    assert sperre.lesen(p) is not None and fenster.sperre.aktiv
    assert fenster.title().endswith("Probe.korn")
    fenster.felder["pruefungs_nr"].set("")
    assert fenster.load(p) and fenster.felder["pruefungs_nr"].get() == "B-2"
    fenster.new()
    assert fenster.path is None and sperre.lesen(p) is None


def test_export_und_aus_export_oeffnen(fenster, tmp_path, monkeypatch):
    fenster.felder["pruefungs_nr"].set("C-3")
    for art in ("pdf", "png"):
        f = tmp_path / f"x.{art}"
        monkeypatch.setattr("laborkern.gui.fenster.filedialog.asksaveasfilename", lambda f=f, **kw: str(f))
        getattr(fenster, f"export_{art}")()
        assert f.exists()
        fenster.felder["pruefungs_nr"].set("")
        fenster._ausgangszustand()
        assert fenster.load(f) and fenster.felder["pruefungs_nr"].get() == "C-3" and fenster.path is None


def test_token_dialog(fenster, monkeypatch):
    monkeypatch.setattr(update, "token_pruefen", lambda tok: ("ok", []))
    geoeffnet = []
    monkeypatch.setattr(update.webbrowser, "open", geoeffnet.append)
    d = update.TokenDialog(fenster)
    try:
        d.wert.set("github_pat_x")
        d._speichern()
        assert update.gespeicherter_token() == "github_pat_x" and not d.winfo_exists()
    finally:
        if d.winfo_exists():
            d.destroy()
    d = update.TokenDialog(fenster)
    try:
        assert d.wert.get() == "github_pat_x"
        d._entfernen()
        assert update.gespeicherter_token() is None
    finally:
        d.destroy()


def test_token_dialog_zu_weit(fenster, monkeypatch):
    """Ein Token mit Zugriff auf weitere private Repositorys: Warnung mit Namen, Speichern nur nach Rückfrage."""
    monkeypatch.setattr(update, "token_pruefen", lambda tok: ("zu_weit", ["dotfo15/a", "dotfo15/b", "dotfo15/c", "dotfo15/d"]))
    fragen = []
    monkeypatch.setattr(update.messagebox, "askyesno", lambda titel, text, **kw: fragen.append(text) or False)
    d = update.TokenDialog(fenster)
    try:
        d.wert.set("github_pat_breit")
        assert d._pruefen() == "zu_weit"
        assert "dotfo15/a, dotfo15/b, dotfo15/c, …" in d.status.cget("text") and "4" in d.status.cget("text")
        d._speichern()
        assert len(fragen) == 1 and update.gespeicherter_token() is None and d.winfo_exists()
    finally:
        d.destroy()
