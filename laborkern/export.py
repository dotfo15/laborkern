"""PDF und PNG eines Formblatts schreiben: Dokumentangaben, eingebettete Daten, PDF/A.

Das Programm zeichnet die Seiten (matplotlib-Figuren) und stellt die Dokumentangaben zusammen
(dokument_info); laborkern schreibt die Datei:

    info = dokument_info(titel=..., thema=..., autor=..., stichwoerter=[...])
    pdf_schreiben(path, [blatt, *protokoll], info, anhaenge, pdfa="3b")
    png_schreiben(path, blatt, info, anhaenge)

Anhänge: Liste von {"name", "data", "mime", "desc", "rel"} (rel: AFRelationship für PDF/A-3, z. B. Source, Data).
"""
from __future__ import annotations

import datetime as dt
import io

from matplotlib.backends.backend_pdf import PdfPages

from .app import app
from .einbetten import pdf_fertigstellen, pdfa_stufe, png_textfelder
from .i18n import current


def dokument_info(titel: str, thema: str = "", autor: str = "", stichwoerter=(),
                  jetzt: dt.datetime | None = None) -> dict:
    """Dokumentangaben (PDF-Eigenschaften, XMP, PNG-Textfelder) in der aktuellen Sprache."""
    a = app()
    stich = [a.norm, *stichwoerter] if a.norm else list(stichwoerter)
    return {
        "Title": titel,
        "Author": autor,
        "Subject": thema,
        "Keywords": "; ".join(x for x in stich if x),
        "Creator": a.programm,
        "Producer": f"{a.programm} (matplotlib, PyMuPDF)",
        "Language": current(),
        "Date": (jetzt or dt.datetime.now().astimezone()).replace(microsecond=0),
    }


def daten_einbetten(project: dict) -> bool:
    """Projekt und Ergebnisse in PDF/PNG einbetten (Vorgabe: ja)."""
    return bool((project.get("meta") or {}).get("daten_einbetten", True))


def als_pdfa(project: dict) -> str:
    """PDF/A-Stufe des Projekts: "" (Vorgabe), "3b" oder "4f"."""
    return pdfa_stufe((project.get("meta") or {}).get("pdfa"))


def png_meta(info: dict) -> dict:
    m = {"Title": info["Title"], "Author": info["Author"], "Description": info["Subject"],
         "Keywords": info["Keywords"], "Software": info["Creator"],
         "Creation Time": info["Date"].isoformat(), "Language": info["Language"]}
    return {k: v for k, v in m.items() if v}


def pdf_schreiben(path, seiten, info: dict, anhaenge: list[dict] = (), pdfa: str | bool = "") -> None:
    """Seiten (Figuren) als ein PDF, mit Dokumentangaben, Anhängen und ggf. PDF/A."""
    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        for f in seiten:
            pdf.savefig(f)
    pdf_fertigstellen(buf.getvalue(), path, info, list(anhaenge), pdfa)


def png_schreiben(path, fig, info: dict, anhaenge: list[dict] = (), dpi=200) -> None:
    """Eine Seite als PNG; Projekt und Ergebnisse als Textfelder."""
    fig.savefig(path, dpi=dpi, metadata=png_meta(info) | png_textfelder(list(anhaenge)))
