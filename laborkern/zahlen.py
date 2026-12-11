"""Zahlen einlesen und für Blatt und Protokoll formatieren (Dezimalzeichen der aktuellen Sprache)."""
from __future__ import annotations

from .i18n import dezimal


def dez(s: str) -> str:
    """Punkt im Zahlentext durch das Dezimalzeichen der aktuellen Sprache ersetzen (de: Komma)."""
    return s.replace(".", dezimal())


def num(x) -> float | None:
    """Zahl aus Eingabe (Komma oder Punkt); None bei leer/ungültig."""
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fmt(x, nd=2) -> str:
    return "–" if x is None else dez(f"{x:.{nd}f}")


def fmt_d(x) -> str:
    if x is None:
        return "–"
    s = f"{x:.3g}"
    if "e" in s:
        s = f"{x:.6f}".rstrip("0")
    return dez(s)


def fmt_sci(k: float) -> str:
    m, e = f"{k:.1e}".split("e")
    return f"{dez(m)}$\\cdot10^{{{int(e)}}}$"


def fmt_sci_plain(k: float) -> str:
    m, e = f"{k:.1e}".split("e")
    return f"{dez(m)}e{int(e)}"

