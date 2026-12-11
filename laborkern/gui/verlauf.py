"""Rückgängig/Wiederholen über Schnappschüsse des ganzen Projekts.

Ein Schnappschuss ist das Projekt als JSON-Text (sortierte Schlüssel), damit sich Zustände billig vergleichen
lassen und nachträglich nicht verändern. Das Fenster merkt sich nach jeder Änderungspause einen Schnappschuss;
mehrere Tastenanschläge in Folge sind so ein Schritt.
"""
from __future__ import annotations

import json


def schnappschuss(project: dict) -> str:
    return json.dumps(project, sort_keys=True, ensure_ascii=False)


def projekt(snap: str) -> dict:
    return json.loads(snap)


class Verlauf:
    def __init__(self, snap: str | None = None, groesse: int = 100):
        self.groesse = groesse
        self._zurueck: list[str] = []          # ältere Zustände
        self._vor: list[str] = []              # rückgängig gemachte Zustände
        self.aktuell: str | None = snap

    def neu(self, snap: str) -> None:
        """Neuer Ausgangszustand (Projekt geöffnet, neu): Verlauf leeren."""
        self._zurueck.clear()
        self._vor.clear()
        self.aktuell = snap

    def merken(self, snap: str) -> bool:
        """Zustand nach einer Änderung. True, wenn er sich vom aktuellen unterscheidet und gemerkt wurde."""
        if snap == self.aktuell:
            return False
        if self.aktuell is not None:
            self._zurueck.append(self.aktuell)
            del self._zurueck[:-self.groesse]
        self._vor.clear()
        self.aktuell = snap
        return True

    def ersetzen(self, snap: str) -> None:
        """Aktuellen Zustand ersetzen, ohne Schritt (nach dem Anwenden eines Schnappschusses)."""
        self.aktuell = snap

    @property
    def kann_zurueck(self) -> bool:
        return bool(self._zurueck)

    @property
    def kann_vor(self) -> bool:
        return bool(self._vor)

    def zurueck(self) -> str | None:
        if not self._zurueck:
            return None
        self._vor.append(self.aktuell)
        self.aktuell = self._zurueck.pop()
        return self.aktuell

    def vor(self) -> str | None:
        if not self._vor:
            return None
        self._zurueck.append(self.aktuell)
        self.aktuell = self._vor.pop()
        return self.aktuell
