"""Blattmaße, Schrift und Zeichenhilfen in mm (Ursprung links oben).

    s = Seite.a4_quer()                  # oder Seite.a4_hoch(), Seite(w, h)
    fig = s.figur()
    s.linie(fig, 10, 10, 287, 10)
    s.text(fig, 20, 15, "Prüfungs-Nr.:", ha="right")
    s.text_passend(fig, 21, 15, nutzertext, max_mm=60)   # verkleinert und kürzt mit …
    ax = fig.add_axes(s.rechteck(20, 50, 280, 150))

Schrift: Arial (sonst Liberation Sans, DejaVu Sans) als TrueType eingebettet (PDF/A).
"""
from __future__ import annotations

from dataclasses import dataclass

from matplotlib import rcParams
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.textpath import TextPath

WARNROT = "#c00000"   # ungeprüfter KI-Import, Warnungen auf dem Blatt

rcParams["font.family"] = ["Arial", "Liberation Sans", "DejaVu Sans"]
rcParams["mathtext.default"] = "regular"
rcParams["pdf.fonttype"] = 42
# matplotlib 3.11 bemisst die Größe der Schrift-Teilmengen im PDF nach ps.fonttype: bei 3 (Standard)
# kommen Zeichen über U+00FF (z. B. „–“) in eine zweite Teilmenge, deren erstes Zeichen den Code 0 hat.
# Code 0 ist in PDF/A dem .notdef-Glyph vorbehalten (ISO 19005-3, 6.2.11.8), veraPDF lehnt das ab.
rcParams["ps.fonttype"] = 42


def text_mm(s: str, size: float) -> float:
    """Breite eines Textes in mm (ohne Renderer, über den Textpfad)."""
    if not s:
        return 0.0
    w = TextPath((0, 0), s, size=size, prop=FontProperties(family=rcParams["font.family"])).get_extents().width
    return w * 25.4 / 72


def wrap_mm(s: str, max_mm: float, size: float) -> list[str]:
    """Text wortweise auf Zeilen von höchstens max_mm umbrechen."""
    lines, cur = [], ""
    for word in s.split():
        t = f"{cur} {word}".strip()
        if cur and text_mm(t, size) > max_mm:
            lines.append(cur)
            cur = word
        else:
            cur = t
    return lines + ([cur] if cur else [])


@dataclass(frozen=True)
class Seite:
    w: float = 297.0     # mm
    h: float = 210.0

    @classmethod
    def a4_quer(cls) -> Seite:
        return cls(297.0, 210.0)

    @classmethod
    def a4_hoch(cls) -> Seite:
        return cls(210.0, 297.0)

    def fx(self, x):
        return x / self.w

    def fy(self, y):
        return 1 - y / self.h

    def figur(self) -> Figure:
        return Figure(figsize=(self.w / 25.4, self.h / 25.4))

    def rechteck(self, x0, y0, x1, y1):
        """[links, unten, Breite, Höhe] in Figurenanteilen, für fig.add_axes."""
        return [self.fx(x0), self.fy(y1), (x1 - x0) / self.w, (y1 - y0) / self.h]

    def linie(self, fig, x0, y0, x1, y1, lw=0.8, color="k", **kw):
        fig.add_artist(Line2D([self.fx(x0), self.fx(x1)], [self.fy(y0), self.fy(y1)], transform=fig.transFigure,
                              color=color, lw=lw, **kw))

    def text(self, fig, x, y, s, size=8.5, ha="left", va="center", **kw):
        if s:
            fig.text(self.fx(x), self.fy(y), s, fontsize=size, ha=ha, va=va, **kw)

    def text_passend(self, fig, x, y, s, max_mm, size=8.5, min_size=7.0, ha="left"):
        """Benutzertext; wird verkleinert und notfalls mit … gekürzt, damit er in max_mm passt."""
        s = str(s or "")
        if not s or max_mm <= 0:
            return
        w = text_mm(s, size)
        if w > max_mm:
            size = max(min_size, size * max_mm / w)
            while len(s) > 1 and text_mm(s, size) > max_mm:
                s = s[:-2] + "…"
        fig.text(self.fx(x), self.fy(y), s, fontsize=size, ha=ha, va="center", parse_math=False)
