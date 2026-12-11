"""Logo im Kopf: Raster- und Vektordateien einlesen, zuschneiden, einbetten."""
from __future__ import annotations

import base64
import io
from functools import lru_cache
from pathlib import Path

import numpy as np

from .i18n import tr


LOGO_RASTER = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".ico")
LOGO_VECTOR = (".svg", ".pdf", ".eps", ".xps")
LOGO_EXTS = LOGO_RASTER + LOGO_VECTOR
LOGO_MAX_PX = 1600       # längste Seite des Rasters (≈ 1300 dpi bei 30 mm Logobreite)


@lru_cache(maxsize=8)
def _logo_array(data: bytes, ext: str) -> np.ndarray:
    """Logo-Datei -> RGBA-Array, auf den sichtbaren Inhalt zugeschnitten."""
    ext = ext.lower()
    if ext in LOGO_VECTOR:
        import pymupdf
        doc = pymupdf.open(stream=data, filetype=ext.lstrip("."))
        page = doc[0]
        z = LOGO_MAX_PX / max(page.rect.width, page.rect.height)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=True)
        arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n).copy()
        if pix.n == 3:
            arr = np.dstack([arr, np.full(arr.shape[:2], 255, np.uint8)])
    else:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im.seek(0)
        im = im.convert("RGBA")
        im.thumbnail((LOGO_MAX_PX, LOGO_MAX_PX))
        arr = np.asarray(im).copy()
    # leere Ränder (transparent oder weiß) abschneiden, z. B. den Seitenrand einer PDF;
    # die äußersten Pixel zählen nicht (geglättete Seitenkante)
    ink = (arr[..., 3] > 10) & (arr[..., :3].min(axis=2) < 235)
    b = max(2, min(arr.shape[:2]) // 200)
    ink[:b, :] = ink[-b:, :] = False
    ink[:, :b] = ink[:, -b:] = False
    if ink.any():
        ys, xs = np.nonzero(ink)
        arr = arr[ys.min(): ys.max() + 1, xs.min(): xs.max() + 1]
    return arr


def logo_array(logo: dict | None) -> np.ndarray | None:
    """Logo aus dem Projekt ({'datei': Name, 'daten': base64}) oder None."""
    if not logo or not logo.get("daten"):
        return None
    try:
        return _logo_array(base64.b64decode(logo["daten"]), Path(logo.get("datei", "")).suffix or ".png")
    except Exception:  # noqa: BLE001 – kaputtes Logo darf das Blatt nicht verhindern
        return None


def logo_from_file(path) -> dict:
    """Logo-Datei einlesen und für die Projektdatei einbetten (prüft, ob sie lesbar ist)."""
    path = Path(path)
    if path.suffix.lower() not in LOGO_EXTS:
        raise ValueError(tr("logo.format_endung_is_not_supported_formate", endung=path.suffix,
                            formate=", ".join(LOGO_EXTS)))
    data = path.read_bytes()
    _logo_array(data, path.suffix.lower())
    return {"datei": path.name, "daten": base64.b64encode(data).decode("ascii")}
