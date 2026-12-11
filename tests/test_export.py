"""PDF und PNG schreiben: Dokumentangaben, eingebettetes Projekt, PDF/A-Angaben, Projekt wieder öffnen."""
from __future__ import annotations

import json
import re

import pymupdf
import pytest

from laborkern import einbetten
from laborkern.export import als_pdfa, daten_einbetten, dokument_info, pdf_schreiben, png_schreiben
from laborkern.projekt import load_project, project_bytes, save_project
from testfenster import zeichnen

PROJEKT = {"meta": {"pruefungs_nr": "2026-001", "bauvorhaben": "Neubau Halle 3", "titel": "Rahmenscherversuch"}}


def _anhaenge(projekt, ergebnisse=True):
    out = [{"name": "a.korn", "data": project_bytes(projekt), "mime": "application/json", "desc": "project",
            "rel": "Source"}]
    if ergebnisse:
        out.append({"name": einbetten.daten_name(), "data": b'{"ok": 1}', "mime": "application/json",
                    "desc": "results", "rel": "Data"})
    return out


def _ohne_kopf(p):
    return {k: v for k, v in p.items() if k not in ("format", "programmversion")}


@pytest.mark.parametrize("stufe", ["", "3b", "4f"])
def test_pdf_mit_angaben_und_projekt(tmp_path, stufe):
    f = tmp_path / "a.pdf"
    info = dokument_info("Titel – 2026-001", "Thema", "F. J.", ["2026-001"])
    pdf_schreiben(f, [zeichnen(PROJEKT)], info, _anhaenge(PROJEKT), stufe)
    doc = pymupdf.open(f)
    xmp = doc.get_xml_metadata()
    assert "Kornverteilung 0.5.0" in xmp and "DIN EN ISO 17892-4; 2026-001" in xmp
    assert set(doc.embfile_names()) == {"a.korn", "kornverteilung-ergebnisse.json"}
    if stufe == "3b":
        assert "<pdfaid:part>3</pdfaid:part>" in xmp and doc.xref_get_key(doc.pdf_catalog(), "Version")[1] == "/1.7"
    if stufe == "4f":
        assert f.read_bytes()[:9] == b"%PDF-2.0\n" and doc.xref_get_key(-1, "Info")[0] == "null"
        assert "<pdfaid:conformance>F</pdfaid:conformance>" in xmp
    for page in doc:
        for font in page.get_fonts():
            assert font[1] not in ("n/a", ""), font
    assert _ohne_kopf(load_project(f)) == PROJEKT


def test_4f_ohne_anhaenge_wird_4(tmp_path):
    f = tmp_path / "a.pdf"
    pdf_schreiben(f, [zeichnen(PROJEKT)], dokument_info("T"), [], "4f")
    xmp = pymupdf.open(f).get_xml_metadata()
    assert "<pdfaid:part>4</pdfaid:part>" in xmp and "conformance" not in xmp


def test_png_textfelder_und_projekt(tmp_path):
    from PIL import Image
    f = tmp_path / "a.png"
    png_schreiben(f, zeichnen(PROJEKT), dokument_info("T", autor="F. J."), _anhaenge(PROJEKT), dpi=30)
    t = Image.open(f).text
    assert json.loads(t["Kornverteilung-Projekt"])["meta"]["pruefungs_nr"] == "2026-001"
    assert json.loads(t["Kornverteilung-Ergebnisse"]) == {"ok": 1} and t["Author"] == "F. J."
    assert _ohne_kopf(load_project(f)) == PROJEKT


def test_export_ohne_projekt(tmp_path):
    f = tmp_path / "a.pdf"
    pdf_schreiben(f, [zeichnen(PROJEKT)], dokument_info("T"))
    with pytest.raises(ValueError, match="kein eingebettetes Projekt"):
        load_project(f)


def test_nachbearbeiten_beim_oeffnen(tmp_path):
    f = tmp_path / "a.pdf"
    pdf_schreiben(f, [zeichnen(PROJEKT)], dokument_info("T"), _anhaenge(PROJEKT))
    p = load_project(f, nachbearbeiten=lambda proj, files: {**proj, "dateien": sorted(files)})
    assert p["dateien"] == ["a.korn", "kornverteilung-ergebnisse.json"]


def test_format_neuer_als_lesbar(tmp_path):
    f = tmp_path / "a.korn"
    save_project(f, PROJEKT, format=3)
    assert json.loads(f.read_text(encoding="utf-8"))["programmversion"] == "0.5.0"
    assert load_project(f, max_format=3)["meta"] == PROJEKT["meta"]
    with pytest.raises(ValueError, match="neueren Programmversion"):
        load_project(f, max_format=2)


def test_einstellungen_des_projekts():
    assert daten_einbetten({}) and not daten_einbetten({"meta": {"daten_einbetten": False}})
    assert als_pdfa({"meta": {"pdfa": True}}) == "3b" and als_pdfa({}) == ""
    assert [einbetten.pdfa_stufe(v) for v in (None, "", True, "3b", "4f", "PDF/A-4F", "2b")] == \
        ["", "", "3b", "3b", "4f", "4f", ""]


def test_kopf_mit_logo_und_hochformat(tmp_path):
    """Kopf zeichnet mit Logo rechts und auch auf einer schmaleren Seite (A4 hoch)."""
    import base64
    import io

    from PIL import Image

    from laborkern.blatt import Seite, draw_header
    buf = io.BytesIO()
    Image.new("RGBA", (60, 20), (200, 0, 0, 255)).save(buf, "PNG")
    projekt = {**PROJEKT, "logo": {"datei": "l.png", "daten": base64.b64encode(buf.getvalue()).decode(),
                                   "seite": "rechts"}}
    for s, x1 in ((Seite.a4_quer(), 287), (Seite.a4_hoch(), 200)):
        fig = s.figur()
        draw_header(fig, s, projekt, "oben", "Titel", "unten", x1=x1)
        assert len(fig.axes) == 1 and fig.texts
        fig.savefig(tmp_path / "k.png", dpi=30)
    assert re.match(r"^\d", "1")
