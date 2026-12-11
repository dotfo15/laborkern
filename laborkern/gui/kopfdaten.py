"""Reiter „Kopfdaten“: Logo, Angaben im Formblatt (Prüfung, Probenentnahme), Sprache des Formblatts, Export.

Für alle Programme gleich; eigene Einstellungen hängt ein Programm über eine Unterklasse an:

    class MeinKopf(KopfdatenTab):
        VORGABEN = {"achse_bis": "100"}                     # Vorgaben eigener Felder in meta
        ZUSATZ_FELDER = [("visuelle_beschreibung", N_("…"))]   # weitere Textfelder unter den Angaben
        def optionen(self, frame, row):                     # weitere Zeilen im Abschnitt „Auswertung“
            ttk.Label(frame, text=T("…")).grid(row=row, column=0, sticky="w")
            Choice(frame, self.var("achse_bis"), [...]).grid(row=row, column=1, sticky="w")
            return row + 1

get() -> (meta, logo), set(meta, logo); meta enthält alle Felder, "bemerkungen", "sprache",
"daten_einbetten", "pdfa". Neue Projekte: Formblatt in der Sprache der Oberfläche.
"""
from __future__ import annotations

import base64
import io
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..blatt.kopf import META_LEFT, META_RIGHT
from ..einbetten import pdfa_stufe
from ..i18n import N_, SPRACHEN
from ..logo import LOGO_EXTS, logo_array, logo_from_file
from . import sprache
from .einstellungen import load_settings, save_settings
from .sprache import T
from .stil import Choice, Section, hint
from .widgets import Scrollable, field

# gespeicherte Werte (deutsch, Projektdatei, unverändert) -> Anzeigetext (Slug)
LOGO_SEITE = {"links": N_("ui.header.left"), "rechts": N_("ui.header.right")}
LOGO_VERT = {"oben": N_("ui.header.top"), "mitte": N_("ui.header.middle"), "unten": N_("ui.header.bottom")}


class KopfdatenTab(Scrollable):
    VORGABEN: dict[str, str] = {}
    ZUSATZ_FELDER: list[tuple[str, str]] = []

    def __init__(self, master, on_change, on_status):
        super().__init__(master)
        self.on_change, self.on_status = on_change, on_status
        self.meta: dict[str, tk.StringVar] = {}
        self._build_logo()
        self._build_fields()

    # ------------------------------------------------------------ für Unterklassen
    def optionen(self, frame, row: int) -> int:
        """Eigene Zeilen im Abschnitt „Auswertung und Darstellung“ ab row; gibt die nächste freie Zeile zurück."""
        return row

    def var(self, key) -> tk.StringVar:
        """Feld in meta (Vorgabe aus VORGABEN), jede Änderung aktualisiert die Vorschau."""
        v = tk.StringVar(value=self._default(key))
        v.trace_add("write", lambda *a: self.on_change())
        self.meta[key] = v
        return v

    # ------------------------------------------------------------ Aufbau
    def _build_logo(self):
        on_change = self.on_change
        sec = Section(self.inner, T("ui.header.logo_in_header"), "kopf.logo")
        sec.pack(fill="x", padx=8, pady=(8, 0))
        lf = sec.body
        self.logo: dict | None = None
        self._logo_thumb = None
        self.logo_name = tk.StringVar(value=T("ui.header.no_logo"))
        self.logo_breite = tk.StringVar(value="30")
        self.logo_breite.trace_add("write", lambda *a: on_change())
        self.logo_seite = tk.StringVar(value="links")
        self.logo_vert = tk.StringVar(value="mitte")
        for v in (self.logo_seite, self.logo_vert):
            v.trace_add("write", lambda *a: on_change())
        self.logo_preview = ttk.Label(lf)
        self.logo_preview.grid(row=0, column=0, rowspan=5, padx=(0, 10), sticky="w")
        btns = ttk.Frame(lf)
        btns.grid(row=0, column=1, sticky="w")
        ttk.Button(btns, text=T("ui.header.choose_logo_dialog"), command=self.choose_logo).pack(side="left")
        ttk.Button(btns, text=T("ui.header.remove"), command=lambda: (self.set_logo(None), on_change())).pack(
            side="left", padx=4)
        ttk.Label(lf, textvariable=self.logo_name, style="Hint.TLabel").grid(row=1, column=1, sticky="w")
        wf = ttk.Frame(lf)
        wf.grid(row=2, column=1, sticky="w")
        ttk.Label(wf, text=T("ui.header.max_width")).pack(side="left")
        ttk.Spinbox(wf, from_=10, to=80, increment=5, width=5, textvariable=self.logo_breite).pack(
            side="left", padx=4)
        ttk.Label(wf, text="mm").pack(side="left")
        pf = ttk.Frame(lf)
        pf.grid(row=3, column=1, sticky="w", pady=(4, 0))
        ttk.Label(pf, text=T("ui.header.side")).pack(side="left")
        Choice(pf, self.logo_seite, [(k, T(v)) for k, v in LOGO_SEITE.items()], width=8).pack(side="left", padx=(4, 12))
        ttk.Label(pf, text=T("ui.vertical")).pack(side="left")
        Choice(pf, self.logo_vert, [(k, T(v)) for k, v in LOGO_VERT.items()], width=8).pack(side="left", padx=4)
        ttk.Button(lf, text=T("ui.header.use_as_default_for_new_projects"), command=self.logo_as_default).grid(
            row=4, column=1, sticky="w", pady=(4, 0))
        hint(lf, T("ui.header.png_jpg_gif_bmp_tiff_webp"),
             wrap=480).grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 0))

    def _build_fields(self):
        sec = Section(self.inner, T("ui.header.details_on_test_sheet"), "kopf.angaben")
        sec.pack(fill="x", padx=8, pady=8)
        f = sec.body
        row = 0
        for key, lab in META_LEFT + META_RIGHT + self.ZUSATZ_FELDER + [
                ("titel", N_("ui.header.title_empty_automatic"))]:
            field(f, row, T(lab), self.var(key), 40)
            row += 1
        ttk.Label(f, text=T("ui.header.remarks_box_at_bottom_right")).grid(row=row, column=0, sticky="nw", pady=4)
        self.bem = tk.Text(f, width=40, height=5, wrap="word", font=("Segoe UI", 9), relief="solid",
                           borderwidth=1, highlightthickness=0)
        self.bem.grid(row=row, column=1, columnspan=2, sticky="w", pady=4)
        self.bem.bind("<<Modified>>", self._bem_changed)

        sec = Section(self.inner, T("ui.evaluation_and_presentation"), "kopf.auswertung")
        sec.pack(fill="x", padx=8, pady=(0, 8))
        of = sec.body
        ttk.Label(of, text=T("ui.header.test_sheet_language")).grid(row=0, column=0, sticky="w", padx=(0, 8))
        Choice(of, self.var("sprache"), list(SPRACHEN.items()), width=12).grid(row=0, column=1, sticky="w", pady=2)
        hint(of, T("ui.header.also_report_and_pdf_independent_of"), wrap=260).grid(
            row=0, column=2, sticky="w", padx=4)
        self.optionen(of, 1)

        sec = Section(self.inner, T("ui.header.export"), "kopf.export")
        sec.pack(fill="x", padx=8, pady=(0, 8))
        ex = sec.body
        v = tk.BooleanVar(value=True)
        v.trace_add("write", lambda *a: self.on_change())
        self.flags: dict[str, tk.BooleanVar] = {"daten_einbetten": v}
        ttk.Checkbutton(ex, text=T("ui.header.embed_data_in_pdf_and_png"), variable=v).grid(
            row=0, column=0, columnspan=2, sticky="w")
        hint(ex, T("ui.header.project_and_results_embedded"), wrap=520).grid(
            row=1, column=0, columnspan=2, sticky="w", padx=(22, 0), pady=(0, 6))
        ttk.Label(ex, text=T("ui.header.pdf_archival_format")).grid(row=2, column=0, sticky="w", padx=(0, 8))
        Choice(ex, self.var("pdfa"), [("", T("ui.header.no_pdf")), ("3b", "PDF/A-3b"), ("4f", "PDF/A-4f")],
               width=12).grid(row=2, column=1, sticky="w", pady=2)
        hint(ex, T("ui.header.pdf_3b_iso_19005_3_pdf"), wrap=520).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(0, 4))

    def _bem_changed(self, _e=None):
        if self.bem.edit_modified():
            self.bem.edit_modified(False)
            self.on_change()

    def _default(self, key):
        return sprache.UI if key == "sprache" else self.VORGABEN.get(key, "")

    # ------------------------------------------------------------ Daten
    def get(self) -> tuple[dict, dict | None]:
        """(meta, logo) für die Projektdatei."""
        meta = {k: v.get() for k, v in self.meta.items()}
        meta.update({k: v.get() for k, v in self.flags.items()})
        meta["bemerkungen"] = self.bem.get("1.0", "end").rstrip()
        logo = {**self.logo, **self._logo_layout()} if self.logo else None
        return meta, logo

    def set(self, meta: dict, logo: dict | None):
        for k, v in self.meta.items():
            # Projekte ohne Angabe der Sprache sind deutsch
            v.set(str(meta.get(k, "de" if k == "sprache" and meta else self._default(k))))
        self.flags["daten_einbetten"].set(bool(meta.get("daten_einbetten", True)))
        self.meta["pdfa"].set(pdfa_stufe(meta.get("pdfa")))
        self.bem.delete("1.0", "end")
        self.bem.insert("1.0", meta.get("bemerkungen", ""))
        self.set_logo(logo)

    # ------------------------------------------------------------ Logo
    def _logo_layout(self) -> dict:
        return {"breite_mm": self.logo_breite.get(), "seite": self.logo_seite.get(),
                "vertikal": self.logo_vert.get()}

    def set_logo(self, logo: dict | None):
        self.logo = {"datei": logo["datei"], "daten": logo["daten"]} if logo and logo.get("daten") else None
        if logo and logo.get("breite_mm"):
            self.logo_breite.set(str(logo["breite_mm"]))
        if logo:
            self.logo_seite.set(logo.get("seite") or "links")
            self.logo_vert.set(logo.get("vertikal") or "mitte")
        self._logo_thumb = None
        arr = logo_array(self.logo)
        if arr is None:
            self.logo_name.set(T("ui.header.no_logo") if not self.logo
                               else T("ui.header.datei_unreadable", datei=self.logo["datei"]))
            self.logo_preview.configure(image="")
            return
        from PIL import Image
        im = Image.fromarray(arr)
        im.thumbnail((150, 60))
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        buf = io.BytesIO()
        bg.save(buf, format="PNG")
        self._logo_thumb = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
        self.logo_preview.configure(image=self._logo_thumb)
        self.logo_name.set(self.logo["datei"])

    def choose_logo(self):
        pats = " ".join("*" + e for e in LOGO_EXTS)
        p = filedialog.askopenfilename(title=T("ui.header.choose_logo"),
                                       filetypes=[(T("ui.header.images_and_graphics"), pats),
                                                  (T("common.all_files"), "*.*")])
        if not p:
            return
        try:
            self.set_logo(logo_from_file(p))
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(T("ui.header.logo"), T("ui.header.file_could_not_be_read_as", fehler=e))
            return
        self.on_change()

    def logo_as_default(self):
        st = load_settings()
        if self.logo:
            st["standard_logo"] = {**self.logo, **self._logo_layout()}
            msg = T("ui.header.datei_will_now_be_used_in", datei=self.logo["datei"])
        else:
            st.pop("standard_logo", None)
            msg = T("ui.header.new_projects_will_now_start_without")
        try:
            save_settings(st)
        except OSError as e:
            messagebox.showerror(T("ui.header.logo"), T("ui.header.settings_could_not_be_saved_fehler", fehler=e))
            return
        self.on_status(msg)


def standard_logo() -> dict | None:
    """Logo für neue Projekte (Einstellungen)."""
    return load_settings().get("standard_logo")
