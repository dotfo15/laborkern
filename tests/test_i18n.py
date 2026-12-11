"""Kataloge in Schichten: laborkern, darüber das Programm; Sprache je Block."""
from __future__ import annotations

from laborkern import i18n
from laborkern.i18n import N_, kataloge_anmelden, tr, use


def test_programmkatalog_ergaenzt_und_ersetzt():
    texte = {"de": {"app.hallo": "Hallo {n}", "ui.recent.recent": "Zuletzt (Programm)"},
             "en": {"app.hallo": "Hello {n}"}}
    lader = lambda code: texte[code]  # noqa: E731
    try:
        kataloge_anmelden(lader)
        kataloge_anmelden(lader)                       # zweimal zählt einmal
        assert i18n._lader.count(lader) == 1
        assert tr("app.hallo", n=2) == "Hallo 2" and tr("app.hallo", lang="en", n=2) == "Hello 2"
        assert tr("ui.recent.recent") == "Zuletzt (Programm)"
        assert tr("ui.recent.recent", lang="en") != "Zuletzt (Programm)"      # Englisch von laborkern
    finally:
        i18n._lader.remove(lader)
        i18n._kataloge.clear()


def test_rueckfall_und_sprache_je_block():
    assert tr("gibt.es_nicht") == "gibt.es_nicht" and N_("a.b") == "a.b"
    with use("en"):
        assert i18n.current() == "en" and i18n.dezimal() == "."
        with use("xx"):                                # unbekannt -> Standard
            assert i18n.current() == "de"
    assert i18n.current() == "de" and i18n.dezimal() == ","


def test_zahlen():
    from laborkern.zahlen import fmt, fmt_d, num
    assert num("1,5") == 1.5 and num("") is None and num("x") is None and num(2) == 2.0
    assert fmt(1.234) == "1,23" and fmt(None) == "–"
    with use("en"):
        assert fmt(1.234, 1) == "1.2" and fmt_d(0.000123) == "0.000123"
