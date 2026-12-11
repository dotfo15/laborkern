"""Sperre für geöffnete Projekte: blockiert andere Programme, verschwindet beim Beenden und bei einem Absturz."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from laborkern import sperre
from laborkern.sperre import Gesperrt, Sperre, sperrdatei

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def projekt(tmp_path):
    p = tmp_path / "Probe.korn"
    p.write_text("{}", encoding="utf-8")
    return p


def test_sperrdatei_name(projekt):
    assert sperrdatei(projekt) == projekt.with_name(".~lock.Probe.korn#")


def test_sperren_und_freigeben(projekt):
    s = Sperre(projekt).sperren()
    assert s.aktiv and sperrdatei(projekt).exists()
    inh = sperre.lesen(projekt)
    assert inh.pid == os.getpid() and inh.programm.startswith("Kornverteilung") and inh.seit_text()
    s.freigeben()
    assert not s.aktiv and not sperrdatei(projekt).exists()
    assert sperre.lesen(projekt) is None
    s.freigeben()                                   # zweimal ist harmlos


def test_zweite_sperre_wird_abgewiesen(projekt):
    with Sperre(projekt):
        with pytest.raises(Gesperrt) as e:
            Sperre(projekt).sperren()
        assert e.value.inhaber.pid == os.getpid()
    Sperre(projekt).sperren().freigeben()          # danach wieder frei


@pytest.mark.skipif(sys.platform != "win32", reason="versteckte Dateien nur unter Windows")
def test_sperrdatei_versteckt(projekt):
    import ctypes
    with Sperre(projekt):
        attr = ctypes.windll.kernel32.GetFileAttributesW(str(sperrdatei(projekt)))
        assert attr != -1 and attr & 0x02


def test_verwaiste_sperrdatei_wird_ersetzt(projekt):
    # liegengebliebene Datei, die niemand geöffnet hält
    sperrdatei(projekt).write_text('{"benutzer": "x", "rechner": "anderswo", "pid": 1}', encoding="utf-8")
    assert sperre.lesen(projekt) is None
    with Sperre(projekt) as s:
        assert s.aktiv and sperre.lesen(projekt).pid == os.getpid()


def test_absturz_gibt_sperre_frei(projekt):
    """Ein anderer Prozess sperrt und wird hart beendet: die Sperre verschwindet ohne Aufräumen."""
    code = ("import sys, time; from laborkern.sperre import Sperre; "
            "Sperre(sys.argv[2]).sperren(); print('gesperrt', flush=True); time.sleep(120)")
    kind = subprocess.Popen([sys.executable, "-c", code, str(ROOT), str(projekt)], stdout=subprocess.PIPE, text=True)
    try:
        assert kind.stdout.readline().strip() == "gesperrt"
        inh = sperre.lesen(projekt)
        assert inh is not None and inh.pid != os.getpid()
        with pytest.raises(Gesperrt):
            Sperre(projekt).sperren()
    finally:
        kind.kill()
        kind.wait()
    for _ in range(50):
        if sperre.lesen(projekt) is None:
            break
        time.sleep(0.05)
    assert sperre.lesen(projekt) is None
    if sys.platform == "win32":
        assert not sperrdatei(projekt).exists()       # von Windows gelöscht
    with Sperre(projekt) as s:
        assert s.aktiv
