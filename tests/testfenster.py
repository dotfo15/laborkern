"""Kleinstes Programmfenster auf DokumentFenster: ein Reiter mit zwei Feldern, Vorschau als Formblattkopf."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from laborkern.blatt import Seite, draw_header
from laborkern.export import dokument_info, pdf_schreiben, png_schreiben
from laborkern.gui.fenster import DokumentFenster
from laborkern.i18n import use
from laborkern.projekt import blatt_sprache, project_bytes

SEITE = Seite.a4_quer()


def zeichnen(project):
    fig = SEITE.figur()
    SEITE.linie(fig, 10, 10, 287, 10)
    SEITE.linie(fig, 10, 41, 287, 41)
    draw_header(fig, SEITE, project, "Versuch", project.get("meta", {}).get("titel") or "Titel", "nach Norm")
    return fig


class TestFenster(DokumentFenster):
    ANSICHTEN = [("formblatt", "ui.window.test_sheet")]

    def aufbauen(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Kopf")
        self.felder = {k: tk.StringVar() for k in ("pruefungs_nr", "titel")}
        for i, (k, v) in enumerate(self.felder.items()):
            ttk.Label(f, text=k).grid(row=i, column=0)
            ttk.Entry(f, textvariable=v).grid(row=i, column=1)
            v.trace_add("write", self.schedule)

    def collect(self, daten=True):
        return {"meta": {k: v.get() for k, v in self.felder.items()}}

    def apply(self, project):
        self._loading = True
        try:
            for k, v in self.felder.items():
                v.set((project.get("meta") or {}).get(k, ""))
        finally:
            self._loading = False
        self.schedule()

    def vorschau(self, project, ansicht):
        with use(blatt_sprache(project)):
            return zeichnen(project), []

    def exportieren(self, path, project, art):
        info = dokument_info(titel="Test", stichwoerter=[project["meta"].get("pruefungs_nr", "")])
        anh = [{"name": "projekt.korn", "data": project_bytes(project), "mime": "application/json",
                "desc": "project", "rel": "Source"}]
        fig = zeichnen(project)
        (pdf_schreiben(path, [fig], info, anh) if art == "pdf" else png_schreiben(path, fig, info, anh))

    def standard_name(self):
        return self.felder["pruefungs_nr"].get() or "Test"
