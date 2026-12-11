"""Dialog, wenn ein Projekt schon von einem anderen Programm geöffnet ist (Sperre: laborkern/sperre.py)."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from ..sperre import Inhaber

from .sprache import T
from .stil import hint


def inhaber_text(inh: Inhaber) -> dict:
    return {"benutzer": inh.benutzer or "?", "rechner": inh.rechner or "?", "seit": inh.seit_text() or "?",
            "programm": inh.programm or "?"}


class GesperrtDialog(tk.Toplevel):
    """Fragt: schreibgeschützt öffnen ("lesen"), trotzdem bearbeiten ("bearbeiten") oder abbrechen (None)."""

    def __init__(self, master, path: Path, inh: Inhaber):
        super().__init__(master)
        self.title(T("ui.lock.title"))
        self.transient(master)
        self.resizable(False, False)
        self.result: str | None = None
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=T("ui.lock.held_by", datei=Path(path).name, **inhaber_text(inh)), wraplength=460,
                  justify="left").pack(anchor="w")
        hint(f, T("ui.lock.explain"), wrap=460).pack(anchor="w", pady=(8, 12))
        bf = ttk.Frame(f)
        bf.pack(anchor="e")
        ok = ttk.Button(bf, text=T("ui.lock.open_read_only"), command=lambda: self._done("lesen"))
        ok.pack(side="left", padx=3)
        ttk.Button(bf, text=T("ui.lock.edit_anyway"), command=lambda: self._done("bearbeiten")).pack(side="left", padx=3)
        ttk.Button(bf, text=T("ui.lock.cancel"), command=lambda: self._done(None)).pack(side="left", padx=3)
        self.bind("<Escape>", lambda e: self._done(None))
        self.protocol("WM_DELETE_WINDOW", lambda: self._done(None))
        ok.focus_set()
        self.grab_set()
        self.wait_window()

    def _done(self, result):
        self.result = result
        self.destroy()
