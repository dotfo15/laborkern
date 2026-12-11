"""Aussehen: Schriften, Farben, ttk-Stile, Beschriftung mit Tiefstellung, Auswahlfeld mit übersetzten Texten."""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from .sprache import T

AKZENT = "#1f4e79"     # Überschriften
HINWEIS = "#6b6b6b"    # graue Erläuterungen
WARNUNG = "#a33333"
OK = "#2a7a2a"
VORSCHAU = "#5f6670"   # Hintergrund hinter dem Blatt
SCHRIFT = "Segoe UI"


def apply_theme(root: tk.Misc) -> None:
    style = ttk.Style(root)
    if "vista" in style.theme_names():
        style.theme_use("vista")
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
        try:
            tkfont.nametofont(name).configure(family=SCHRIFT, size=9)
        except tk.TclError:
            pass
    style.configure("TNotebook.Tab", padding=(10, 4))
    style.configure("TLabelframe.Label", font=(SCHRIFT, 9, "bold"), foreground=AKZENT)
    style.configure("Hint.TLabel", foreground=HINWEIS)
    style.configure("Warn.TLabel", foreground=WARNUNG)
    style.configure("Ok.TLabel", foreground=OK)
    style.configure("Head.TLabel", font=(SCHRIFT, 9, "bold"))
    style.configure("Section.TLabel", font=(SCHRIFT, 9, "bold"), foreground=AKZENT)
    style.configure("Toolbar.TButton", padding=(8, 3))
    style.configure("Toolbar.TMenubutton", padding=(8, 3))
    style.configure("Status.TLabel", padding=(8, 3))
    style.configure("Ki.TLabel", padding=(8, 3), foreground=AKZENT)


def hint(parent, text: str, wrap: int = 0, **kw) -> ttk.Label:
    """Graue Erläuterung."""
    return ttk.Label(parent, text=text, style="Hint.TLabel", wraplength=wrap, justify="left", **kw)


# ---------------------------------------------------------------- Tiefstellung
_SUB = re.compile(r"_(\{[^}]*\}|[A-Za-z0-9]+)")
_UNICODE_SUB = str.maketrans("0123456789+-=()aehijklmnoprstuvx",
                             "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ")


def sub_parts(text: str) -> list[tuple[str, bool]]:
    """'w_L / w_{P,x}' -> [('w', False), ('L', True), (' / w', False), ('P,x', True)]."""
    out, pos = [], 0
    for m in _SUB.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], False))
        out.append((m.group(1).strip("{}"), True))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], False))
    return out


def unicode_sub(text: str) -> str:
    """Tiefstellung mit Unicode-Zeichen, für Stellen ohne eigene Zeichnung (Häkchen, Auswahllisten).
    Ziffern immer; Buchstaben nur, wenn es sie tiefgestellt gibt, sonst bleibt der Unterstrich."""
    def rep(m):
        s = m.group(1).strip("{}")
        t = s.translate(_UNICODE_SUB)
        return t if all(c != o or not c.isalnum() for c, o in zip(t, s)) else m.group(0)
    return _SUB.sub(rep, text)


class SubLabel(tk.Canvas):
    """Beschriftung mit echter Tiefstellung: 'w_L', 'ρ_s', 'd_{10}'."""

    def __init__(self, master, text: str, foreground: str = "black", bold: bool = False, **kw):
        bg = ttk.Style(master).lookup("TFrame", "background") or "SystemButtonFace"
        super().__init__(master, highlightthickness=0, borderwidth=0, background=bg, **kw)
        base = tkfont.nametofont("TkDefaultFont").actual()
        self._f = tkfont.Font(family=base["family"], size=base["size"], weight="bold" if bold else "normal")
        self._fs = tkfont.Font(family=base["family"], size=max(6, round(base["size"] * 0.78)),
                               weight="bold" if bold else "normal")
        self.fg = foreground
        self.set(text)

    def set(self, text: str) -> None:
        self.delete("all")
        asc, asc_s = self._f.metrics("ascent"), self._fs.metrics("ascent")
        shift = round(asc * 0.35)
        x, top, h = 0, 1, 0
        for seg, is_sub in sub_parts(text):
            f = self._fs if is_sub else self._f
            y = top + (asc - asc_s + shift if is_sub else 0)
            self.create_text(x, y, text=seg, font=f, anchor="nw", fill=self.fg)
            x += f.measure(seg)
            h = max(h, y + f.metrics("linespace"))
        self.configure(width=x + 1, height=h + 1)


def label(parent, text: str, **kw):
    """ttk.Label oder, wenn der Text Tiefstellungen enthält, SubLabel."""
    if _SUB.search(text):
        return SubLabel(parent, text, **kw)
    return ttk.Label(parent, text=text, **kw)


# ---------------------------------------------------------------- Auswahl mit übersetzten Texten
class Choice(ttk.Combobox):
    """Auswahlliste, die übersetzte Texte zeigt, in var aber den gespeicherten Schlüssel hält.
    options: Schlüssel (Text = T(Schlüssel)) oder Paare (Schlüssel, Text)."""

    def __init__(self, master, var: tk.StringVar, options, width: int | None = None, **kw):
        self.var = var
        self.shown = tk.StringVar()
        super().__init__(master, textvariable=self.shown, state="readonly", width=width, **kw)
        self.set_options(options)
        self.bind("<<ComboboxSelected>>", self._picked)
        var.trace_add("write", lambda *a: self._sync())

    def set_options(self, options) -> None:
        self.opts = [(o, T(o)) if isinstance(o, str) else (o[0], o[1]) for o in options]
        self.configure(values=[lab for _, lab in self.opts])
        self._sync()

    def _picked(self, _e=None):
        key = next((k for k, lab in self.opts if lab == self.shown.get()), self.shown.get())
        if self.var.get() != key:
            self.var.set(key)

    def _sync(self):
        self.shown.set(next((lab for k, lab in self.opts if k == self.var.get()), self.var.get()))


# ---------------------------------------------------------------- einklappbarer Abschnitt
class Section(ttk.LabelFrame):
    """Abschnitt mit Überschrift, per Klick ein- und ausklappbar. Inhalt gehört in .body.
    Mit key bleibt der Zustand in den Einstellungen gespeichert (gilt für neue Reiter und nach dem Neustart)."""

    def __init__(self, master, text: str, key: str | None = None, padding=8):
        super().__init__(master, padding=padding)
        self.key, self.text, self._pad = key, text, padding
        self.head = ttk.Label(self, style="Section.TLabel", cursor="hand2")
        self.configure(labelwidget=self.head)
        self.head.bind("<Button-1>", lambda e: self.toggle())
        self.body = ttk.Frame(self)
        # Platzhalter im eingeklappten Zustand: ohne Inhalt behielte der Rahmen seine alte Höhe
        self._stub = ttk.Frame(self, height=1)
        self.open = not (key and key in _eingeklappt())
        self._place()

    def _show_head(self):
        self.head.configure(text=("▼  " if self.open else "▶  ") + self.text)

    def _place(self):
        if self.open:
            self._stub.pack_forget()
            self.configure(padding=self._pad)
            self.body.pack(fill="both", expand=True)
        else:
            self.body.pack_forget()
            self.configure(padding=(self._pad, 0, self._pad, 2))
            self._stub.pack(fill="x")
        self._show_head()

    def set_title(self, text: str) -> None:
        self.text = text
        self._show_head()

    def toggle(self) -> None:
        self.open = not self.open
        self._place()
        if self.key:
            _merke(self.key, not self.open)


def _eingeklappt() -> set:
    from .einstellungen import load_settings
    return set(load_settings().get("eingeklappt", []))


def _merke(key: str, zu: bool) -> None:
    from .einstellungen import load_settings, save_settings
    st = load_settings()
    s = set(st.get("eingeklappt", []))
    (s.add if zu else s.discard)(key)
    st["eingeklappt"] = sorted(s)
    try:
        save_settings(st)
    except OSError:
        pass
