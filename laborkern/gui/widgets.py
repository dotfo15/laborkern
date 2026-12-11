"""Allgemeine Bausteine: scrollbarer Rahmen, Eingabetabelle, gespeicherte Listen, beschriftetes Feld."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from .einstellungen import library, library_store
from .sprache import T
from .stil import hint, label


class Scrollable(ttk.Frame):
    """Frame mit vertikaler Scrollleiste."""

    def __init__(self, master):
        super().__init__(master)
        self.canvas = tk.Canvas(self, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        # Inhalt so breit wie der sichtbare Bereich, damit Rahmen bis an den Rand reichen
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _wheel(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120), "units")


class Table(ttk.LabelFrame):
    """Editierbare Tabelle aus Entry-Feldern."""

    def __init__(self, master, title, headings, on_change, widths=None):
        super().__init__(master, text=title, padding=4)
        self.headings = list(headings)
        self.widths = widths or [11] * len(headings)
        self.on_change = on_change
        self.rows: list[list[tk.StringVar]] = []
        self.body = ttk.Frame(self)
        self.body.pack(fill="x")
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(4, 0))
        ttk.Button(bar, text=T("ui.widgets.add_row"), command=lambda: (self.add_row(), self.on_change())).pack(side="left")
        ttk.Button(bar, text=T("ui.widgets.paste_from_excel"), command=self.paste).pack(side="left", padx=4)
        ttk.Button(bar, text=T("ui.widgets.clear"), command=self.clear_values).pack(side="left")
        self._header()

    def _header(self):
        self._head = []
        for j, h in enumerate(self.headings):
            lab = label(self.body, h, bold=True) if "_" in h else ttk.Label(self.body, text=h, style="Head.TLabel")
            lab.grid(row=0, column=j, padx=2, sticky="w")
            self._head.append(lab)

    def set_heading(self, j, text):
        self.headings[j] = text
        if isinstance(self._head[j], ttk.Label):
            self._head[j].configure(text=text)
        else:
            self._head[j].set(text)

    def add_row(self, values=None):
        values = list(values or [])
        vars_ = []
        r = len(self.rows) + 1
        for j in range(len(self.headings)):
            v = tk.StringVar(value=str(values[j]) if j < len(values) else "")
            v.trace_add("write", lambda *a: self.on_change())
            ttk.Entry(self.body, textvariable=v, width=self.widths[j]).grid(row=r, column=j, padx=2, pady=1)
            vars_.append(v)
        self.rows.append(vars_)
        ttk.Button(self.body, text="✕", width=3,
                   command=lambda vs=vars_: self.remove_row(vs)).grid(row=r, column=len(self.headings))

    def remove_row(self, vars_):
        data = [[v.get() for v in row] for row in self.rows if row is not vars_]
        self.set(data)
        self.on_change()

    def set(self, data):
        for w in self.body.winfo_children():
            w.destroy()
        self.rows = []
        self._header()
        for row in data:
            self.add_row(row)

    def get(self):
        return [[v.get() for v in row] for row in self.rows if any(v.get().strip() for v in row)]

    def clear_values(self):
        """Lässt die erste Spalte (Siebe / Zeiten) stehen und leert die Messwerte."""
        for row in self.rows:
            for v in row[1:]:
                v.set("")

    def paste(self):
        try:
            txt = self.clipboard_get()
        except tk.TclError:
            return
        data = []
        for line in txt.strip().splitlines():
            parts = [p.strip() for p in (line.split("\t") if "\t" in line else line.split(";"))]
            if any(parts):
                data.append(parts[: len(self.headings)])
        if data:
            self.set(data)
            self.on_change()


class LibraryBar(ttk.Frame):
    """Auswahl + Laden / Speichern unter / Löschen für eine Bibliothek in den Einstellungen."""

    def __init__(self, master, kind, title, get_value, apply_value):
        super().__init__(master)
        self.kind, self.title, self.get_value, self.apply_value = kind, title, get_value, apply_value
        self.sel = tk.StringVar()
        ttk.Label(self, text=title).pack(side="left")
        self.cb = ttk.Combobox(self, textvariable=self.sel, state="readonly", width=20,
                               postcommand=self._refresh)
        self.cb.pack(side="left", padx=4)
        ttk.Button(self, text=T("ui.widgets.load"), command=self.load).pack(side="left")
        ttk.Button(self, text=T("ui.save_as_dialog"), command=self.save).pack(side="left", padx=4)
        ttk.Button(self, text=T("ui.widgets.delete"), command=self.delete).pack(side="left")
        self._refresh()

    def _refresh(self):
        self.cb.configure(values=sorted(library(self.kind), key=str.lower))

    def load(self):
        val = library(self.kind).get(self.sel.get())
        if val is not None:
            self.apply_value(val)

    def save(self):
        name = simpledialog.askstring(self.title, T("ui.widgets.name"), initialvalue=self.sel.get(), parent=self)
        if not name or not name.strip():
            return
        name = name.strip()
        if name in library(self.kind) and not messagebox.askyesno(self.title, T("ui.widgets.overwrite_name", name=name)):
            return
        try:
            library_store(self.kind, name, self.get_value())
        except OSError as e:
            messagebox.showerror(self.title, T("ui.widgets.could_not_be_saved_fehler", fehler=e))
            return
        self.sel.set(name)
        self._refresh()

    def delete(self):
        name = self.sel.get()
        if name and messagebox.askyesno(self.title, T("ui.widgets.remove_name_from_list", name=name)):
            library_store(self.kind, name, None)
            self.sel.set("")
            self._refresh()


def field(parent, row, text, var, width=22, unit="", note=""):
    """Zeile: Beschriftung (mit Tiefstellung bei '_'), Eingabe, Einheit, graue Erläuterung."""
    label(parent, text).grid(row=row, column=0, sticky="w", pady=2, padx=(0, 8))
    ttk.Entry(parent, textvariable=var, width=width).grid(row=row, column=1, sticky="w", pady=2)
    if unit or note:
        f = ttk.Frame(parent)
        f.grid(row=row, column=2, sticky="w", padx=4)
        if unit:
            ttk.Label(f, text=unit).pack(side="left")
        if note:
            hint(f, note, wrap=230).pack(side="left", padx=(6 if unit else 0, 0))
