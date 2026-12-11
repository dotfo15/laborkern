"""Tkinter-Bausteine der Auswerteprogramme.

Module:
    fenster            DokumentFenster: Hauptfenster mit Dateien, Sperre, Rückgängig, Vorschau, Export
    widgets            Scrollrahmen, Eingabetabelle, gespeicherte Listen, beschriftetes Feld
    stil               Schriften, Farben, Tiefstellung, Auswahl mit übersetzten Texten, einklappbarer Abschnitt
    sprache            Sprache der Oberfläche (T)
    einstellungen      Einstellungsdatei (Sprache, zuletzt geöffnet, Bibliotheken)
    verlauf            Rückgängig/Wiederholen über Projekt-Schnappschüsse
    wiederherstellung  Wiederherstellungskopien und Dialog nach einem Absturz
    sperre             Dialog: Projekt ist schon von einem anderen Programm geöffnet
    update             Update-Prüfung über GitHub-Releases, GitHub-Token
    steuerung          Steuerkanal: andere Programme (MCP-Server) bedienen ein Fenster (ohne Tk)
"""
from __future__ import annotations

from pathlib import Path


def __getattr__(name):
    # Fenster erst bei Bedarf laden: ein MCP-Server braucht nur gui.steuerung, ohne Tk und matplotlib
    if name == "DokumentFenster":
        from .fenster import DokumentFenster
        return DokumentFenster
    raise AttributeError(name)


def run(fenster_klasse, path: Path | None = None, ausfuehren=None) -> None:
    """Programm starten. Beim Sprachwechsel wird das Fenster mit demselben Projekt neu aufgebaut.
    ausfuehren(fenster, befehl, args): Befehle des Steuerkanals; None: kein Steuerkanal."""
    from . import sprache
    from .steuerung import Steuerkanal
    kanal = None
    if ausfuehren is not None:
        try:
            kanal = Steuerkanal(ausfuehren)
        except OSError:
            kanal = None              # ohne Steuerkanal weiterlaufen (KI-Zugriff dann nicht möglich)
    state = None
    try:
        while True:
            sprache.init(state["lang"] if state else None)
            fenster = fenster_klasse(None if state else path, state)
            if kanal:
                kanal.binden(fenster)
            fenster.mainloop()
            state = fenster.restart_state
            if state is None:
                fenster.freigeben()       # Sperrdatei des Projekts löschen
                break
    finally:
        if kanal:
            kanal.schliessen()


__all__ = ["DokumentFenster", "run"]
