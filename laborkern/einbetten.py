"""Daten in PDF und PNG einbetten und wieder auslesen; PDF/A-3b (ISO 19005-3) oder PDF/A-4f/-4 (ISO 19005-4).

PDF: jede Datei als eingebettete Datei (Filespec mit /AFRelationship, EmbeddedFile mit /Subtype und
/Params: Größe, Änderungsdatum, MD5), aufgeführt im Namensbaum /EmbeddedFiles und im Katalog unter /AF.
Bei PDF/A zusätzlich: XMP-Metadaten mit pdfaid (3b: part 3, conformance B; 4f: part 4, rev 2020,
conformance F, d. h. beliebige eingebettete Dateien), OutputIntent mit sRGB-Profil, Dateikennung /ID.
PDF/A-4 beruht auf PDF 2.0 (ISO 32000-2): Kopfzeile %PDF-2.0. Schriften bettet matplotlib als TrueType ein
(pdf.fonttype 42, laborkern/blatt.py). Geprüft mit veraPDF (tests/test_pdfa_verapdf.py).

PNG: Textfelder „<Programm>-Projekt“ (Projekt) und „<Programm>-Ergebnisse“ (Ergebnisse als JSON).
Namen der eingebetteten Dateien: projekt<Endung> und <kurz>-ergebnisse.json (aus laborkern.app).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from pathlib import Path
from xml.sax.saxutils import escape

import pymupdf

from .app import app

SRGB_NAME = "sRGB IEC61966-2.1"
PDFA_STUFEN = ("3b", "4f")      # "" = kein PDF/A


def pdfa_stufe(wert) -> str:
    """Gespeicherte Einstellung -> "", "3b" oder "4f" (ältere Projekte: True = 3b)."""
    if wert is True:
        return "3b"
    wert = str(wert or "").lower().replace("pdf/a-", "")
    return wert if wert in PDFA_STUFEN else ""


# ---------------------------------------------------------------- PDF-Bausteine
def _pdf_text(s: str) -> str:
    """Textstring für PDF: ASCII als (…) mit Escapes, sonst UTF-16BE mit BOM als Hex."""
    if all(32 <= ord(c) < 127 for c in s):
        return "(" + s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"
    return "<FEFF" + s.encode("utf-16-be").hex().upper() + ">"


def _pdf_name(s: str) -> str:
    """PDF-Name, z. B. application/json -> /application#2Fjson."""
    return "/" + "".join(c if c.isalnum() or c in "-_." else f"#{ord(c):02X}" for c in s)


def _pdf_date(d: dt.datetime) -> str:
    """D:JJJJMMTTHHmmSSZ (UTC; matplotlib/MuPDF schreiben die Zeitzone teils mit falschem Vorzeichen)."""
    return d.astimezone(dt.timezone.utc).strftime("D:%Y%m%d%H%M%SZ")


def _xmp_date(d: dt.datetime) -> str:
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _srgb_profil() -> bytes:
    from PIL import ImageCms
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def _anhaenge_einfuegen(doc: pymupdf.Document, files: list[dict], datum: dt.datetime) -> list[int]:
    """Eingebettete Dateien als eigene Objekte anlegen; Rückgabe: xrefs der Filespecs."""
    specs = []
    for f in files:
        data = f["data"]
        s = doc.get_new_xref()
        doc.update_object(s, f"<< /Type /EmbeddedFile /Subtype {_pdf_name(f['mime'])} /Params << /Size {len(data)}"
                             f" /ModDate {_pdf_text(_pdf_date(datum))} /CheckSum <{hashlib.md5(data).hexdigest()}>"
                             " >> >>")
        doc.update_stream(s, data, compress=True)
        fs = doc.get_new_xref()
        doc.update_object(fs, f"<< /Type /Filespec /F {_pdf_text(f['name'])} /UF {_pdf_text(f['name'])}"
                              f" /Desc {_pdf_text(f['desc'])} /AFRelationship /{f['rel']}"
                              f" /EF << /F {s} 0 R /UF {s} 0 R >> >>")
        specs.append((f["name"], fs))
    cat = doc.pdf_catalog()
    names = " ".join(f"{_pdf_text(n)} {x} 0 R" for n, x in sorted(specs))
    doc.xref_set_key(cat, "Names", f"<< /EmbeddedFiles << /Names [{names}] >> >>")
    doc.xref_set_key(cat, "AF", "[" + " ".join(f"{x} 0 R" for _, x in specs) + "]")
    return [x for _, x in specs]


def _xmp(info: dict, datum: dt.datetime, pdfa: str) -> str:
    e = lambda s: escape(str(s or ""))
    alt = lambda s: f'<rdf:Alt><rdf:li xml:lang="x-default">{e(s)}</rdf:li></rdf:Alt>'
    creator = f"<dc:creator><rdf:Seq><rdf:li>{e(info['Author'])}</rdf:li></rdf:Seq></dc:creator>" \
        if info.get("Author") else ""
    pdfaid = {"3b": "<pdfaid:part>3</pdfaid:part><pdfaid:conformance>B</pdfaid:conformance>",
              "4f": "<pdfaid:part>4</pdfaid:part><pdfaid:rev>2020</pdfaid:rev>"
                    "<pdfaid:conformance>F</pdfaid:conformance>",
              "4": "<pdfaid:part>4</pdfaid:part><pdfaid:rev>2020</pdfaid:rev>"}.get(pdfa, "")
    if pdfaid:
        pdfaid = f'<rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/">{pdfaid}</rdf:Description>'
    d = _xmp_date(datum)
    return (
        '<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<dc:format>application/pdf</dc:format><dc:title>{alt(info['Title'])}</dc:title>{creator}"
        + (f"<dc:description>{alt(info['Subject'])}</dc:description>" if info.get("Subject") else "")
        + f"<dc:language><rdf:Bag><rdf:li>{e(info['Language'])}</rdf:li></rdf:Bag></dc:language>"
        "</rdf:Description>"
        '<rdf:Description rdf:about="" xmlns:pdf="http://ns.adobe.com/pdf/1.3/">'
        f"<pdf:Producer>{e(info['Producer'])}</pdf:Producer>"
        + (f"<pdf:Keywords>{e(info['Keywords'])}</pdf:Keywords>" if info.get("Keywords") else "")
        + "</rdf:Description>"
        '<rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/">'
        f"<xmp:CreatorTool>{e(info['Creator'])}</xmp:CreatorTool><xmp:CreateDate>{d}</xmp:CreateDate>"
        f"<xmp:ModifyDate>{d}</xmp:ModifyDate><xmp:MetadataDate>{d}</xmp:MetadataDate></rdf:Description>"
        f"{pdfaid}</rdf:RDF></x:xmpmeta>"
        + " " * 2000 + '<?xpacket end="w"?>'
    )


def pdf_fertigstellen(raw: bytes, path, info: dict, files: list[dict], pdfa: str | bool = "") -> None:
    """Von matplotlib geschriebenes PDF um Metadaten, Anhänge und ggf. PDF/A-Angaben ergänzen."""
    pdfa = pdfa_stufe(pdfa)
    if pdfa == "4f" and not files:
        pdfa = "4"      # 4f verlangt mindestens eine eingebettete Datei (6.9); ohne Anhänge PDF/A-4
    doc = pymupdf.open("pdf", raw)
    datum = info["Date"]
    pdf_datum = _pdf_date(datum)
    doc.set_metadata({"title": info["Title"], "author": info["Author"], "subject": info["Subject"],
                      "keywords": info["Keywords"], "creator": info["Creator"], "producer": info["Producer"],
                      "creationDate": pdf_datum, "modDate": pdf_datum})
    if files:
        _anhaenge_einfuegen(doc, files, datum)
    doc.set_xml_metadata(_xmp(info, datum, pdfa))
    cat = doc.pdf_catalog()
    if info.get("Language"):
        doc.xref_set_key(cat, "Lang", _pdf_text(info["Language"]))
    if pdfa:
        icc = doc.get_new_xref()
        doc.update_object(icc, "<< /N 3 >>")
        doc.update_stream(icc, _srgb_profil(), compress=True)
        doc.xref_set_key(cat, "OutputIntents",
                         f"[<< /Type /OutputIntent /S /GTS_PDFA1 /OutputConditionIdentifier ({SRGB_NAME})"
                         f" /Info ({SRGB_NAME}) /RegistryName (http://www.color.org) /DestOutputProfile {icc} 0 R >>]")
        doc.xref_set_key(cat, "MarkInfo", "<< /Marked false >>")
        # PDF/A-3 beruht auf ISO 32000-1 (PDF 1.7), PDF/A-4 auf ISO 32000-2 (PDF 2.0)
        doc.xref_set_key(cat, "Version", "/2.0" if pdfa.startswith("4") else "/1.7")
        ident = uuid.uuid4().hex.upper()
        doc.xref_set_key(-1, "ID", f"[<{ident}> <{ident}>]")
    if pdfa.startswith("4"):
        # PDF 2.0 / PDF/A-4 (6.1.3): kein Info-Verzeichnis; alle Angaben stehen im XMP
        doc.xref_set_key(-1, "Info", "null")
    # ohne deflate: Metadatenstrom bleibt unkomprimiert (PDF/A); übrige Ströme sind schon komprimiert
    out = doc.tobytes(garbage=3, deflate=False, no_new_id=True)
    doc.close()
    if pdfa.startswith("4"):
        out = _kopf_pdf20(out)
    Path(path).write_bytes(out)


def _kopf_pdf20(pdf: bytes) -> bytes:
    """Kopfzeile %PDF-2.0 sicherstellen. MuPDF schreibt sie bei /Version /2.0 selbst; sonst %PDF-1.x
    ersetzen (gleich lang, Querverweise bleiben gültig)."""
    if pdf.startswith(b"%PDF-2.0"):
        return pdf
    assert pdf[:7] == b"%PDF-1." and pdf[8:9] in (b"\n", b"\r"), pdf[:10]
    return b"%PDF-2.0" + pdf[8:]


# ---------------------------------------------------------------- Namen
def png_projekt() -> str:
    return f"{app().name}-Projekt"


def png_daten() -> str:
    return f"{app().name}-Ergebnisse"


def projekt_name() -> str:
    """Name des eingebetteten Projekts, wenn keiner angegeben ist (projekt.korn)."""
    return "projekt" + app().projekt_ext


def daten_name() -> str:
    """Name der eingebetteten Ergebnisse (kornverteilung-ergebnisse.json)."""
    return f"{app().kurz}-ergebnisse.json"


# ---------------------------------------------------------------- PNG
def png_textfelder(files: list[dict]) -> dict:
    """Textfelder für das PNG: Projekt und Ergebnisse (JSON)."""
    out = {}
    for f in files:
        if f["name"].lower().endswith(app().projekt_ext):
            out[png_projekt()] = f["data"].decode("utf-8")
        elif f["name"] == daten_name():
            out[png_daten()] = f["data"].decode("utf-8")
    return out


# ---------------------------------------------------------------- Auslesen
def eingebettete_dateien(path) -> dict[str, bytes]:
    """Eingebettete Dateien eines PDF bzw. Textfelder eines PNG (Name -> Inhalt)."""
    path = Path(path)
    if path.suffix.lower() == ".png":
        from PIL import Image
        with Image.open(path) as im:
            im.load()
            text = dict(getattr(im, "text", {}) or {})
        out = {}
        if png_projekt() in text:
            out[projekt_name()] = text[png_projekt()].encode("utf-8")
        if png_daten() in text:
            out[daten_name()] = text[png_daten()].encode("utf-8")
        return out
    with pymupdf.open(path) as doc:
        return {n: doc.embfile_get(n) for n in doc.embfile_names()}


def projekt_aus_export(path, nachbearbeiten=None) -> dict | None:
    """Das eingebettete Projekt eines exportierten PDF oder PNG, sonst None.
    nachbearbeiten(projekt, dateien) -> projekt: z. B. getrennt eingebettete Quelldokumente zurückholen."""
    files = eingebettete_dateien(path)
    ext = app().projekt_ext.lower()
    data = next((v for k, v in files.items() if k.lower().endswith(ext)), None)
    if data is None:
        return None
    projekt = json.loads(data.decode("utf-8"))
    return nachbearbeiten(projekt, files) if nachbearbeiten else projekt
