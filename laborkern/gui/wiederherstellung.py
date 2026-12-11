"""Wiederherstellungskopien ungespeicherter Änderungen.

Jedes laufende Fenster schreibt bei ungespeicherten Änderungen regelmäßig eine Kopie des Projekts nach
%APPDATA%/<Programm>/Wiederherstellung/<sitzung><Endung> (dazu <sitzung>.json: Projektdatei, Zeitpunkt).
Die Kopie ist mit laborkern.sperre gesperrt, solange das Fenster läuft; die Sperre verschwindet beim Beenden und
bei einem Absturz. Beim Speichern und beim normalen Beenden wird die Kopie gelöscht. Was beim Start ohne
lebende Sperre übrig ist, stammt aus einem Absturz und wird zur Wiederherstellung angeboten.

Inhalt und Lesen der Kopie gibt das Programm vor (Sicherung(inhalt=...), verwaiste(laden=...)); ohne Angabe
gelten laborkern.projekt.project_bytes und load_project.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import tkinter as tk
import uuid
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox, ttk

from .. import sperre
from ..app import app
from ..projekt import load_project, project_bytes

from . import einstellungen
from .sprache import T
from .stil import hint


def ordner() -> Path:
    return einstellungen.ordner() / "Wiederherstellung"


def _schreiben(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


class Sicherung:
    """Wiederherstellungskopie dieses Fensters (eine je Sitzung, bleibt beim Sprachwechsel)."""

    def __init__(self, inhalt=project_bytes):
        self._inhalt = inhalt                   # Projekt -> Bytes der Projektdatei
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.datei = ordner() / f"{stamp}-{uuid.uuid4().hex[:6]}{app().projekt_ext}"
        self._sperre: sperre.Sperre | None = None
        self.inhalt: str | None = None          # zuletzt geschriebener Schnappschuss

    @property
    def info(self) -> Path:
        return self.datei.with_suffix(".json")

    def schreiben(self, project: dict, pfad: Path | None, snap: str | None = None) -> None:
        if snap is not None and snap == self.inhalt and self.datei.exists():
            return
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        if self._sperre is None:
            self._sperre = sperre.Sperre(self.datei).sperren()      # erst sperren, dann schreiben
        _schreiben(self.datei, self._inhalt(project))
        _schreiben(self.info, json.dumps({
            "pfad": str(pfad) if pfad else None,
            "zeit": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "programm": app().programm}, ensure_ascii=False, indent=1).encode("utf-8"))
        self.inhalt = snap

    def loeschen(self) -> None:
        """Kopie löschen (gespeichert, verworfen oder normal beendet)."""
        for p in (self.datei, self.info):
            try:
                p.unlink()
            except OSError:
                pass
        if self._sperre is not None:
            self._sperre.freigeben()
            self._sperre = None
        self.inhalt = None


@dataclass
class Eintrag:
    datei: Path
    pfad: Path | None
    zeit: str
    laden: object = load_project              # Pfad -> Projekt

    @property
    def name(self) -> str:
        return self.pfad.name if self.pfad else T("ui.recovery.untitled")

    def zeit_text(self) -> str:
        try:
            return dt.datetime.fromisoformat(self.zeit).strftime("%d.%m.%Y %H:%M")
        except ValueError:
            return self.zeit or "?"

    def projekt(self) -> dict:
        return self.laden(self.datei)

    def verwerfen(self) -> None:
        for p in (self.datei, self.datei.with_suffix(".json")):
            try:
                p.unlink()
            except OSError:
                pass


def verwaiste(laden=load_project) -> list[Eintrag]:
    """Kopien ohne laufendes Fenster (aus einem Absturz), neueste zuerst."""
    d = ordner()
    if not d.is_dir():
        return []
    out = []
    for f in d.glob("*" + app().projekt_ext):
        if sperre.lesen(f) is not None:            # gehört einem laufenden Fenster
            continue
        try:
            info = json.loads(f.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            info = {}
        pfad = info.get("pfad") if isinstance(info, dict) else None
        zeit = info.get("zeit", "") if isinstance(info, dict) else ""
        if not zeit:
            zeit = dt.datetime.fromtimestamp(f.stat().st_mtime).astimezone().isoformat(timespec="seconds")
        out.append(Eintrag(f, Path(pfad) if pfad else None, zeit, laden))
    return sorted(out, key=lambda e: e.zeit, reverse=True)


class WiederherstellenDialog(tk.Toplevel):
    """Liste verwaister Kopien. result: der wiederherzustellende Eintrag oder None."""

    def __init__(self, master, eintraege: list[Eintrag]):
        super().__init__(master)
        self.title(T("ui.recovery.title"))
        self.transient(master)
        self.resizable(False, False)
        self.result: Eintrag | None = None
        self.eintraege = list(eintraege)
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=T("ui.recovery.intro", name=app().name), wraplength=520, justify="left").pack(anchor="w")
        self.liste = tk.Listbox(f, height=min(8, max(3, len(eintraege))), width=80, activestyle="none",
                                exportselection=False)
        self.liste.pack(fill="x", pady=8)
        self._fuellen()
        hint(f, T("ui.recovery.explain"), wrap=520).pack(anchor="w", pady=(0, 10))
        bf = ttk.Frame(f)
        bf.pack(anchor="e")
        ok = ttk.Button(bf, text=T("ui.recovery.restore"), command=self._wiederherstellen)
        ok.pack(side="left", padx=3)
        ttk.Button(bf, text=T("ui.recovery.discard"), command=self._verwerfen).pack(side="left", padx=3)
        ttk.Button(bf, text=T("ui.recovery.later"), command=self.destroy).pack(side="left", padx=3)
        self.liste.bind("<Double-1>", lambda e: self._wiederherstellen())
        self.bind("<Escape>", lambda e: self.destroy())
        ok.focus_set()
        self.grab_set()
        self.wait_window()

    def _fuellen(self):
        self.liste.delete(0, "end")
        for e in self.eintraege:
            ort = f"  ({e.pfad.parent})" if e.pfad else ""
            self.liste.insert("end", f"{e.name}{ort} – " + T("ui.recovery.saved_at", zeit=e.zeit_text()))
        if self.eintraege:
            self.liste.selection_set(0)

    def _auswahl(self) -> Eintrag | None:
        sel = self.liste.curselection()
        return self.eintraege[sel[0]] if sel else None

    def _wiederherstellen(self):
        self.result = self._auswahl()
        if self.result is not None:
            self.destroy()

    def _verwerfen(self):
        e = self._auswahl()
        if e is None:
            return
        if not messagebox.askyesno(T("ui.recovery.discard"), T("ui.recovery.discard_confirm", name=e.name,
                                                              zeit=e.zeit_text()), icon="warning", parent=self):
            return
        e.verwerfen()
        self.eintraege.remove(e)
        if not self.eintraege:
            self.destroy()
        else:
            self._fuellen()
