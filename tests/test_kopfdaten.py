"""Reiter Kopfdaten: Felder, eigene Optionen einer Unterklasse, Logo, Hin und zurück."""
from __future__ import annotations

from tkinter import ttk

from laborkern.gui.kopfdaten import KopfdatenTab
from laborkern.gui.stil import Choice
from laborkern.logo import logo_from_file


class MeinKopf(KopfdatenTab):
    VORGABEN = {"achse": "100"}
    ZUSATZ_FELDER = [("visuelle_beschreibung", "sheet.soil_type")]

    def optionen(self, frame, row):
        ttk.Label(frame, text="Achse").grid(row=row, column=0)
        Choice(frame, self.var("achse"), [("100", "100"), ("630", "630")]).grid(row=row, column=1)
        return row + 1


def test_kopf_hin_und_zurueck(hauptfenster, tmp_path):
    aenderungen = []
    k = MeinKopf(hauptfenster, lambda: aenderungen.append(1), lambda s: None)
    meta, logo = k.get()
    assert meta["achse"] == "100" and meta["sprache"] == "de" and meta["daten_einbetten"] is True
    assert {"pruefungs_nr", "entnahmestelle", "visuelle_beschreibung", "titel", "pdfa"} <= set(meta)
    assert logo is None

    from PIL import Image
    Image.new("RGB", (40, 20), "red").save(tmp_path / "logo.png")
    neu = {**meta, "pruefungs_nr": "RS-1", "achse": "630", "pdfa": "3b", "bemerkungen": "Zeile 1\nZeile 2",
           "daten_einbetten": False}
    k.set(neu, {**logo_from_file(tmp_path / "logo.png"), "seite": "rechts", "breite_mm": "25"})
    meta2, logo2 = k.get()
    assert meta2 == neu and logo2["seite"] == "rechts" and logo2["breite_mm"] == "25" and logo2["datei"] == "logo.png"
    assert aenderungen
    k.set({}, None)                                     # leeres Projekt: Vorgaben, Formblatt in Programmsprache
    assert k.get()[0]["achse"] == "100" and k.get()[1] is None
    k.destroy()
