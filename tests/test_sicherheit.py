"""Rückgängig-Verlauf, zuletzt geöffnete Projekte und Wiederherstellungskopien nach einem Absturz."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from laborkern.gui import einstellungen, wiederherstellung
from laborkern.gui.verlauf import Verlauf, projekt, schnappschuss
from laborkern import sperre

from conftest import EINRICHTEN

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- Verlauf
def test_schnappschuss_rundweg():
    p = {"b": 1, "a": [1.5, "ä"]}
    assert projekt(schnappschuss(p)) == p
    assert schnappschuss({"a": 1, "b": 2}) == schnappschuss({"b": 2, "a": 1})


def test_verlauf_rueckgaengig_wiederholen():
    v = Verlauf("A")
    assert not v.kann_zurueck and v.zurueck() is None
    assert v.merken("B") and v.merken("C")
    assert not v.merken("C")                       # unverändert: kein Schritt
    assert v.zurueck() == "B" and v.zurueck() == "A" and v.zurueck() is None
    assert v.vor() == "B" and v.kann_vor
    assert v.merken("D")                           # neue Änderung verwirft Wiederholen
    assert not v.kann_vor and v.vor() is None
    assert v.zurueck() == "B"


def test_verlauf_begrenzt_und_neu():
    v = Verlauf("0", groesse=5)
    for i in range(1, 20):
        v.merken(str(i))
    schritte = 0
    while v.zurueck() is not None:
        schritte += 1
    assert schritte == 5 and v.aktuell == "14"
    v.neu("X")
    assert v.aktuell == "X" and not v.kann_zurueck and not v.kann_vor


def test_verlauf_ersetzen_ohne_schritt():
    v = Verlauf("A")
    v.merken("B")
    v.ersetzen("B'")
    assert v.zurueck() == "A" and v.vor() == "B'"


# ---------------------------------------------------------------- zuletzt geöffnet
def test_zuletzt_reihenfolge_und_grenze(tmp_path):
    assert einstellungen.zuletzt() == []
    files = [tmp_path / f"p{i}.korn" for i in range(12)]
    for f in files:
        einstellungen.zuletzt_merken(f)
    liste = einstellungen.zuletzt()
    assert len(liste) == einstellungen.ZULETZT_MAX and liste[0] == files[-1].resolve()
    einstellungen.zuletzt_merken(files[5])         # nach vorn, ohne Doppel
    liste = einstellungen.zuletzt()
    assert liste[0] == files[5].resolve() and len(liste) == einstellungen.ZULETZT_MAX
    assert len({str(p).lower() for p in liste}) == len(liste)
    einstellungen.zuletzt_merken(files[5], entfernen=True)
    assert files[5].resolve() not in einstellungen.zuletzt()


def test_zuletzt_gross_klein_gleich(tmp_path):
    if sys.platform != "win32":
        return
    einstellungen.zuletzt_merken(tmp_path / "Probe.korn")
    einstellungen.zuletzt_merken(Path(str(tmp_path / "Probe.korn").upper()))
    assert len(einstellungen.zuletzt()) == 1


def test_zuletzt_bleibt_bei_anderen_einstellungen(tmp_path):
    einstellungen.save_settings({"standard_logo": "x"})
    einstellungen.zuletzt_merken(tmp_path / "a.korn")
    assert einstellungen.load_settings()["standard_logo"] == "x"


# ---------------------------------------------------------------- Wiederherstellungskopien
PROJEKT = {"meta": {"pruefungs_nr": "W-1"}, "kurven": [{"name": "Probe 1"}]}


def test_sicherung_laufend_nicht_verwaist(tmp_path):
    s = wiederherstellung.Sicherung()
    s.schreiben(PROJEKT, tmp_path / "a.korn", "snap")
    assert s.datei.exists() and s.info.exists()
    assert wiederherstellung.verwaiste() == []     # gehört diesem laufenden Programm
    s.schreiben(PROJEKT, None, "snap")             # unverändert: nichts zu tun
    s.loeschen()
    assert not s.datei.exists() and not s.info.exists()
    assert not sperre.sperrdatei(s.datei).exists()
    s.loeschen()                                   # zweimal ist harmlos


def test_absturz_hinterlaesst_kopie(tmp_path):
    """Ein Fenster schreibt eine Kopie und stürzt ab: beim nächsten Start wird sie angeboten."""
    settings = einstellungen.SETTINGS
    ziel = tmp_path / "Projekt.korn"
    code = EINRICHTEN + "\n" + (
        "import sys, time; sys.path.insert(0, sys.argv[1]); from pathlib import Path\n"
        "from laborkern.gui import einstellungen, wiederherstellung\n"
        "einstellungen.SETTINGS = Path(sys.argv[2])\n"
        "s = wiederherstellung.Sicherung()\n"
        "s.schreiben({'meta': {'pruefungs_nr': 'W-1'}, 'kurven': [{'name': 'Probe 1'}]}, Path(sys.argv[3]))\n"
        "print('gesichert', flush=True); time.sleep(120)\n")
    kind = subprocess.Popen([sys.executable, "-c", code, str(ROOT), str(settings), str(ziel)],
                            stdout=subprocess.PIPE, text=True)
    try:
        assert kind.stdout.readline().strip() == "gesichert"
        assert wiederherstellung.verwaiste() == []      # anderes Fenster läuft noch
    finally:
        kind.kill()
        kind.wait()
    for _ in range(50):
        liste = wiederherstellung.verwaiste()
        if liste:
            break
        time.sleep(0.05)
    assert len(liste) == 1
    e = liste[0]
    assert e.pfad == ziel and e.name == "Projekt.korn" and e.zeit_text()
    assert e.projekt()["meta"]["pruefungs_nr"] == "W-1"
    e.verwerfen()
    assert wiederherstellung.verwaiste() == [] and not list(wiederherstellung.ordner().glob("*.korn"))


def test_verwaiste_ohne_info(tmp_path):
    d = wiederherstellung.ordner()
    d.mkdir(parents=True)
    from laborkern.projekt import project_bytes
    (d / "alt.korn").write_bytes(project_bytes(PROJEKT))
    (e,) = wiederherstellung.verwaiste()
    assert e.pfad is None and e.zeit
