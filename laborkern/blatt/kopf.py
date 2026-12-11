"""Kopf eines Formblatts: Logo, Prüfungsangaben links, Titel in der Mitte, Probenentnahme rechts.

    draw_header(fig, seite, project, oben="Bestimmung der Korngrößenverteilung", titel="Trockensiebung",
                unten="nach DIN EN ISO 17892-4", x0=10, x1=287, y0=10, yh=41)

Angaben aus project["meta"] (Schlüssel in META_LEFT / META_RIGHT), Logo aus project["logo"]
({"datei", "daten" (base64), "seite": links|rechts, "vertikal": oben|mitte|unten, "breite_mm"}).
Die Spalten sind für ein 277 mm breites Kopffeld (A4 quer) bemessen und werden bei anderer Breite gestreckt.
"""
from __future__ import annotations

from ..i18n import N_, tr
from ..logo import logo_array
from ..zahlen import num
from .seite import Seite, text_mm, wrap_mm

# (Schlüssel, Bezeichnung): Bezeichnungen als Slugs (N_), bei der Anzeige mit tr() übersetzen
META_LEFT = [("pruefungs_nr", N_("sheet.test_no")), ("bauvorhaben", N_("sheet.project")),
             ("ausgefuehrt_durch", N_("sheet.performed_by")), ("am", N_("sheet.on")), ("bemerkung", N_("sheet.remark"))]
META_RIGHT = [("entnahmestelle", N_("sheet.sampling_point")), ("station", N_("sheet.station_m_right_of_axis")),
              ("entnahmetiefe", N_("sheet.sampling_depth_m_below_ground_level")), ("bodenart", N_("sheet.soil_type")),
              ("art_entnahme", N_("sheet.sampling_method")), ("entnahme_am", N_("sheet.sampled_on")),
              ("entnahme_durch", N_("sheet.sampled_by"))]


def draw_header(fig, seite: Seite, project: dict, oben: str, titel: str, unten: str,
                x0=10.0, x1=287.0, y0=10.0, yh=41.0) -> None:
    s = seite
    k = (x1 - x0) / 277.0               # Streckung gegenüber A4 quer
    meta = project.get("meta", {})
    g = lambda key: str(meta.get(key, "") or "")
    # Logo: links im linken Kopffeld oder rechts in einem eigenen Feld; senkrecht oben / mittig / unten
    logo = project.get("logo") or {}
    arr = logo_array(logo)
    side = "rechts" if logo.get("seite") == "rechts" else "links"
    lw = 0.0
    if arr is not None:
        max_w = num(logo.get("breite_mm")) or 30.0
        max_h = yh - y0 - 4
        aspect = arr.shape[1] / arr.shape[0]
        lw = min(max_w, max_h * aspect)
        lh = lw / aspect

    # Spaltengrenzen des Kopfes; ein rechtes Logofeld nimmt sich den Platz anteilig von allen drei Spalten
    D = lw + 5 if lw and side == "rechts" else 0.0
    c1 = x0 + 97 * k - 0.55 * D         # Grenze links | Mitte
    c2 = x0 + 180 * k - 0.85 * D        # Grenze Mitte | rechts
    c3 = x1 - D                         # rechter Rand der Textspalte (= linker Rand des Logofelds)
    for x in (c1, c2) + ((c3,) if D else ()):
        s.linie(fig, x, y0, x, yh)

    if lw:
        lx = x0 + 2.5 if side == "links" else c3 + (D - lw) / 2
        ly = {"oben": y0 + 2, "unten": yh - 2 - lh}.get(logo.get("vertikal"), y0 + (yh - y0 - lh) / 2)
        axl = fig.add_axes(s.rechteck(lx, ly, lx + lw, ly + lh))
        axl.imshow(arr, interpolation="antialiased")
        axl.axis("off")

    # Kopf links: [Logo] Bezeichnungen: Werte
    label_r = x0 + 34.5
    if lw and side == "links":
        longest = max(text_mm(tr(lab) + ":", 8.5) for _, lab in META_LEFT)
        label_r = max(label_r, x0 + 2.5 + lw + 3 + longest)
    val_w = c1 - 1 - label_r - 1.5
    for i, (key, lab) in zip([0, 1, 3, 4, 5], META_LEFT):
        y = y0 + 3.8 + i * 4.2
        s.text(fig, label_r, y, tr(lab) + ":", ha="right")
        if key == "bauvorhaben":   # darf in die freie Zeile darunter umbrechen
            lines = wrap_mm(g(key), val_w, 8.5)
            s.text_passend(fig, label_r + 1.5, y, lines[0] if lines else "", val_w)
            s.text_passend(fig, label_r + 1.5, y + 4.2, " ".join(lines[1:]), val_w)
        else:
            s.text_passend(fig, label_r + 1.5, y, g(key), val_w)
    # Kopf Mitte
    cx, cw = (c1 + c2) / 2, c2 - c1 - 4
    s.text_passend(fig, cx, y0 + 6.6, oben, cw, 9.5, ha="center")
    s.text_passend(fig, cx, y0 + 16.4, titel, cw, 15, min_size=9, ha="center")
    s.text_passend(fig, cx, y0 + 25, unten, cw, 9.5, ha="center")
    # Kopf rechts: Bezeichnungen: Werte Einheit
    einheiten = (tr("sheet.m_right_of_axis"), tr("sheet.m_below_ground_level"))
    right = [(0, tr("sheet.sampling_point") + ":", "entnahmestelle", None),
             (1, tr("sheet.station") + ":", "station", einheiten[0]),
             (2, tr("sheet.sampling_depth") + ":", "entnahmetiefe", einheiten[1]),
             (3, tr("sheet.soil_type") + ":", "bodenart", None),
             (5, tr("sheet.sampling_method") + ":", "art_entnahme", None),
             (6, tr("sheet.sampled_on") + ":", "entnahme_am", None)]
    durch = tr("sheet.by") + ":"
    lab_r = c2 + 26.6
    r_end = c3 - 1.5
    unit_x = min(x1 - 31.0, r_end - max(text_mm(u, 8.5) for u in einheiten))
    durch_x = min(x1 - 32.0, r_end - 30)                                     # rechte Kante von "durch:"
    for i, lab, key, unit in right:
        y = y0 + 3.6 + i * 4.2
        s.text(fig, lab_r, y, lab, ha="right")
        if unit:
            s.text_passend(fig, lab_r + 1.4, y, g(key), unit_x - 1 - lab_r - 1.4)
            s.text(fig, unit_x, y, unit)
        elif key == "entnahme_am":
            s.text_passend(fig, lab_r + 1.4, y, g(key), durch_x - text_mm(durch, 8.5) - 2 - lab_r - 1.4)
        else:
            s.text_passend(fig, lab_r + 1.4, y, g(key), r_end - lab_r - 1.4)
    y = y0 + 3.6 + 6 * 4.2
    s.text(fig, durch_x, y, durch, ha="right")
    s.text_passend(fig, durch_x + 1.5, y, g("entnahme_durch"), r_end - durch_x - 1.5)
