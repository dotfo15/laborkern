"""Update-Prüfung über GitHub-Releases.

Beim Start (höchstens einmal am Tag, abschaltbar) und über „Nach Updates suchen…“ fragt die App
das neueste Release ab. Ist es neuer, bietet sie an: automatisch aktualisieren (Setup laden, Prüfsumme
prüfen, still installieren, App neu starten), die Release-Seite öffnen, später, oder diese Version
überspringen. Ohne Netz oder ohne Zugriff (privates Repository) passiert beim automatischen Prüfen nichts.

Repository, Name der Setup-Datei und Version kommen aus laborkern.app.

Optional ein GitHub-Token (nötig, solange das Repository privat ist; Leserecht „Contents“ genügt). Gesucht in:
    Umgebungsvariable  <KURZ>_GITHUB_TOKEN (z. B. KORNVERTEILUNG_GITHUB_TOKEN)
    Einstellungen      im Programm unter „Hilfe > GitHub-Token…“ eingegeben (unter Windows mit DPAPI
                       verschlüsselt, nur für den angemeldeten Benutzer lesbar)
    .env-Datei         eine Zeile <KURZ>_GITHUB_TOKEN=...  in
        %APPDATA%\\<Programm>\\.env    (installierte App und Entwicklung)
        <Projektordner>\\.env          (nur beim Start aus dem Quellcode)
Der Token geht nur an https://api.github.com, nie an andere Server.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

from .. import geheim
from ..app import app as programm
from . import einstellungen
from .einstellungen import load_settings, save_settings
from .sprache import T

API_PREFIX = "https://api.github.com/"
TIMEOUT = 10
CHECK_EVERY = dt.timedelta(days=1)


def repo() -> str:
    return programm().repo


def latest_url() -> str:
    """Nur stabile Releases."""
    return f"https://api.github.com/repos/{repo()}/releases/latest"


def releases_url() -> str:
    """Auch Vorabversionen."""
    return f"https://api.github.com/repos/{repo()}/releases?per_page=30"


def download_prefix() -> str:
    """Öffentliches Repository: Browser-Links der Release-Dateien."""
    return f"https://github.com/{repo()}/releases/download/"


def asset_api_prefix() -> str:
    """Mit Token: API-Links der Release-Dateien."""
    return f"https://api.github.com/repos/{repo()}/releases/assets/"


def user_agent() -> str:
    return f"{programm().name}/{programm().version}"


# ------------------------------------------------------------ Token
def env_files() -> list[Path]:
    files = [einstellungen.ordner() / ".env"]
    if not getattr(sys, "frozen", False) and programm().ordner:
        files.append(Path(programm().ordner) / ".env")
    return files


def _read_env_file(path: Path, key: str) -> str | None:
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return None
    for line in lines:
        line = line.strip()
        if line.startswith("export "):
            line = line[7:].strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == key:
            return v.strip().strip("'\"") or None
    return None


def token_quelle() -> tuple[str | None, str]:
    """(Token, Herkunft): "umgebung", "einstellungen", "env-datei" oder "" (kein Token)."""
    tok = os.environ.get(programm().token_env, "").strip()
    if tok:
        return tok, "umgebung"
    tok = gespeicherter_token()
    if tok:
        return tok, "einstellungen"
    for f in env_files():
        tok = _read_env_file(f, programm().token_env)
        if tok:
            return tok, "env-datei"
    return None, ""


def github_token() -> str | None:
    """Token aus Umgebungsvariable, Einstellungen oder der ersten .env-Datei, die ihn enthält; sonst None."""
    return token_quelle()[0]


def gespeicherter_token() -> str | None:
    return geheim.lesen(load_settings().get("update", {}).get("token"))


def token_speichern(tok: str | None) -> None:
    """Token in den Einstellungen ablegen (verschlüsselt) oder mit None/"" entfernen."""
    st = load_settings()
    upd = st.setdefault("update", {})
    tok = (tok or "").strip()
    if tok:
        upd["token"] = geheim.verbergen(tok)
    else:
        upd.pop("token", None)
    save_settings(st)


TOKEN_SEITE = "https://github.com/settings/personal-access-tokens/new"


def token_link() -> str:
    """Link zu GitHub: neuer fein abgestufter Token, vorausgefüllt mit Name, Beschreibung, Besitzer des
    Repositorys, 365 Tagen Laufzeit und nur dem Leserecht „Contents“ (reicht für Releases und ihre Dateien).
    Nicht 366: Die URL nimmt laut Doku bis 366 an, das Formular lehnt mehr als 365 Tage aber ab.
    Das Repository selbst lässt sich nicht vorauswählen: auf der Seite „Only select repositories“ wählen."""
    a = programm()
    besitzer, _, name = a.repo.partition("/")
    q = {"name": f"{a.name} Updates"[:40],
         "description": f"{a.name}: read releases of {a.repo} for the update check",
         "target_name": besitzer, "expires_in": "365", "contents": "read"}
    return TOKEN_SEITE + "?" + urllib.parse.urlencode(q)


def _token_request(tok: str, url: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={"User-Agent": user_agent(), "Accept": "application/vnd.github+json",
                                                "Authorization": f"Bearer {tok.strip()}"})


def weitere_private_repos(tok: str) -> list[str]:
    """Private Repositorys außer dem eigenen, die tok lesen kann (höchstens 100, erste Seite genügt).
    Ein fein abgestufter Token mit „Only select repositories“ und nur dem eigenen liefert hier nichts weiter;
    mit „All repositories“ (oder ein klassischer Token mit „repo“) alle privaten des Besitzers.
    Lässt GitHub die Abfrage nicht zu: leere Liste (dann lässt sich nichts feststellen)."""
    url = "https://api.github.com/user/repos?visibility=private&per_page=100"
    try:
        with _OPENER.open(_token_request(tok, url), timeout=TIMEOUT) as r:
            daten = json.loads(r.read())
    except (urllib.error.HTTPError, ValueError):
        return []
    eigenes = repo().lower()
    return sorted(n for d in daten if isinstance(d, dict)
                  and (n := d.get("full_name")) and n.lower() != eigenes)


def token_pruefen(tok: str) -> tuple[str, list[str]]:
    """Zugriff mit tok auf das Repository prüfen. Rückgabe (ergebnis, weitere private Repositorys):
    "ok", "zu_weit" (Zugriff, aber auch auf weitere private Repositorys), "ungueltig" (401),
    "kein_zugriff" (403/404); OSError bei Netzfehlern."""
    try:
        with _OPENER.open(_token_request(tok, f"https://api.github.com/repos/{repo()}"), timeout=TIMEOUT):
            pass
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return "ungueltig", []
        if e.code in (403, 404):
            return "kein_zugriff", []
        raise
    weitere = weitere_private_repos(tok)
    return ("zu_weit" if weitere else "ok"), weitere


class _NoAuthOnOtherHosts(urllib.request.HTTPRedirectHandler):
    """Bei Weiterleitung auf einen anderen Server (z. B. den Dateispeicher) den Token nicht mitschicken."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            new.remove_header("Authorization")
        return new


_OPENER = urllib.request.build_opener(_NoAuthOnOtherHosts)


def _open(url: str, accept: str):
    headers = {"User-Agent": user_agent(), "Accept": accept}
    tok = github_token()
    if tok and url.startswith(API_PREFIX):
        headers["Authorization"] = f"Bearer {tok}"
    return _OPENER.open(urllib.request.Request(url, headers=headers), timeout=TIMEOUT)


def _get(url: str, accept: str = "application/vnd.github+json") -> bytes:
    with _open(url, accept) as r:
        return r.read()


# ------------------------------------------------------------ ohne GUI
# Versionen wie in PEP 440: 0.5.0 stabil, 0.5.0a1 / 0.5.0b1 / 0.5.0rc1 Vorabversionen (älter als 0.5.0)
_VERSION = re.compile(r"v?(\d+(?:\.\d+)*)(?:[-.]?(a|b|rc)\.?(\d+))?", re.I)
_STUFE = {"a": 0, "b": 1, "rc": 2}
STABIL = 9


def _match(text: str):
    return _VERSION.fullmatch((text or "").strip())


def parse_version(text: str) -> tuple[int, ...] | None:
    """'v0.2.0' oder '0.2.0' -> (0, 2, 0) (bei '0.5.0b1' die Zahlen ohne Vorabteil); None ohne Versionsnummer."""
    m = _match(text)
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def version_text(text: str) -> str:
    """'v0.5.0-b1' -> '0.5.0b1' (so heißen Version und Setup-Datei)."""
    m = _match(text)
    if not m:
        return text
    return m.group(1) + (f"{m.group(2).lower()}{m.group(3)}" if m.group(2) else "")


def is_vorab(text: str) -> bool:
    m = _match(text)
    return bool(m and m.group(2))


def _schluessel(text: str) -> tuple | None:
    m = _match(text)
    if not m:
        return None
    zahlen = tuple(int(x) for x in m.group(1).split("."))
    zahlen += (0,) * (6 - len(zahlen))
    return zahlen + ((_STUFE[m.group(2).lower()], int(m.group(3))) if m.group(2) else (STABIL, 0))


def is_newer(remote: str, local: str | None = None) -> bool:
    local = programm().version if local is None else local
    r, l_ = _schluessel(remote), _schluessel(local)
    return r is not None and l_ is not None and r > l_


class NoRelease(Exception):
    """Kein Release gefunden oder kein Zugriff (privates Repository ohne gültigen Token)."""


def _laden(url: str):
    try:
        return json.loads(_get(url))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            hint = "" if github_token() else " " + T("ui.update.without_token_only_public_releases_are")
            raise NoRelease(T("ui.update.no_release_found_or_no_access", code=e.code) + hint) from e
        raise


def latest_release() -> dict:
    """Neuestes stabile Release: version, tag, vorab, notes, page, setup_url, sha_url (URLs ggf. None).
    Wirft NoRelease (401/403/404) oder OSError (kein Netz, Zeitüberschreitung)."""
    return _release(_laden(latest_url()))


def updates_fuer_manuelle_pruefung(local: str | None = None) -> list[dict]:
    """Für „Nach Updates suchen…“: das neueste stabile Release, falls neuer als local, und die neueste
    Vorabversion, falls neuer als local und als das neueste stabile Release; zur Auswahl im Update-Fenster.
    Die Prüfung beim Start (latest_release) sieht Vorabversionen nie."""
    local = programm().version if local is None else local
    alle = [_release(d) for d in _laden(releases_url()) if not d.get("draft")]
    alle = [r for r in alle if _schluessel(r["version"]) is not None]
    neuestes = lambda rs: max(rs, key=lambda r: _schluessel(r["version"]), default=None)  # noqa: E731
    stabil = neuestes([r for r in alle if not r["vorab"]])
    vorab = neuestes([r for r in alle if r["vorab"]])
    out = [stabil] if stabil and is_newer(stabil["version"], local) else []
    if vorab and is_newer(vorab["version"], local) and (stabil is None or is_newer(vorab["version"], stabil["version"])):
        out.append(vorab)
    return out


def _release(data: dict) -> dict:
    tag = data.get("tag_name", "")
    version = version_text(tag)
    # mit Token über die API laden (geht auch bei privatem Repository), sonst über die öffentlichen Links;
    # in beiden Fällen nur Dateien aus den Releases des eigenen Repositorys
    use_api = bool(github_token())
    prefix = asset_api_prefix() if use_api else download_prefix()
    assets = {a.get("name"): a.get("url" if use_api else "browser_download_url") for a in data.get("assets", [])}
    setup = programm().setup_name.format(version=version)

    def own(url):
        return url if isinstance(url, str) and url.startswith(prefix) else None

    return {"version": version, "tag": tag, "vorab": bool(data.get("prerelease")) or is_vorab(version),
            "notes": data.get("body") or "",
            "page": data.get("html_url") or f"https://github.com/{repo()}/releases/latest",
            "setup_url": own(assets.get(setup)), "sha_url": own(assets.get(setup + ".sha256"))}


class Abgebrochen(Exception):
    """Download vom Benutzer abgebrochen."""


def download_setup(rel: dict, progress=None, abbruch: threading.Event | None = None) -> Path:
    """Setup laden und mit der veröffentlichten SHA-256-Prüfsumme vergleichen.
    progress(geladen, gesamt) nach jedem Block; abbruch gesetzt: Abgebrochen, angefangene Datei gelöscht."""
    if not rel.get("setup_url") or not rel.get("sha_url"):
        raise ValueError(T("ui.update.release_contains_no_setup_with_checksum"))
    expected = _get(rel["sha_url"], "application/octet-stream").decode("ascii", "replace").split()[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError(T("ui.update.checksum_file_is_invalid"))
    target = Path(tempfile.mkdtemp(prefix=f"{programm().kurz}-update-")) / programm().setup_name.format(version=rel["version"])
    h = hashlib.sha256()
    with _open(rel["setup_url"], "application/octet-stream") as r, open(target, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 16):
            if abbruch is not None and abbruch.is_set():
                break
            f.write(chunk)
            h.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    if abbruch is not None and abbruch.is_set():
        target.unlink(missing_ok=True)
        raise Abgebrochen()
    if h.hexdigest() != expected:
        target.unlink(missing_ok=True)
        raise ValueError(T("ui.update.checksum_of_downloaded_setup_does_not"))
    return target


def can_self_update() -> bool:
    """Nur die installierte App kann sich selbst aktualisieren (nicht beim Start aus dem Quellcode)."""
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def setup_command(setup: Path, exe: Path | None = None) -> list[str]:
    """Befehl für die stille Installation über die vorhandene Version.
    Installiert für denselben Bereich (eigener Benutzer / alle) wie die laufende App."""
    exe = Path(exe or sys.executable)
    per_user = str(exe).lower().startswith(str(Path.home()).lower())
    return [str(setup), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/UPDATE=1",
            "/CURRENTUSER" if per_user else "/ALLUSERS"]


# ------------------------------------------------------------ Einstellungen
def _state() -> dict:
    return load_settings().get("update", {})


def _store(**kw) -> None:
    st = load_settings()
    st.setdefault("update", {}).update(kw)
    try:
        save_settings(st)
    except OSError:
        pass


def auto_check_enabled() -> bool:
    return _state().get("automatisch", True)


def set_auto_check(on: bool) -> None:
    _store(automatisch=bool(on))


def _due() -> bool:
    last = _state().get("zuletzt_geprueft")
    try:
        return not last or dt.datetime.now() - dt.datetime.fromisoformat(last) >= CHECK_EVERY
    except ValueError:
        return True


# ------------------------------------------------------------ GUI
class Updater:
    """Hängt sich an das Hauptfenster: Prüfung im Hintergrund, Dialog, Installation."""

    def __init__(self, app):
        self.app = app
        self._busy = False
        self.laeuft = False          # Update wird geladen/installiert: Hauptfenster nicht schließen

    def check_on_startup(self):
        if auto_check_enabled() and _due():
            self.app.after(3000, lambda: self.check(manual=False))

    def check(self, manual=True):
        if self._busy:
            return
        self._busy = True
        result = {}

        def work():
            try:
                result["rels"] = updates_fuer_manuelle_pruefung() if manual else [latest_release()]
            except Exception as e:  # noqa: BLE001 – Netzfehler dürfen die App nie stören
                result["err"] = e

        t = threading.Thread(target=work, daemon=True)
        t.start()
        self._wait(t, lambda: self._checked(result, manual))

    def _wait(self, thread, then):
        if thread.is_alive():
            self.app.after(200, lambda: self._wait(thread, then))
        else:
            then()

    def _checked(self, result, manual):
        self._busy = False
        if "err" in result:
            if manual:
                e = result["err"]
                msg = (str(e) + "\n\n" + T("ui.update.while_repository_is_private_updates_only")) if isinstance(e, NoRelease) \
                    else T("ui.update.no_connection_to_github_fehler", fehler=e)
                messagebox.showinfo(T("ui.update.updates"), msg, parent=self.app)
            return
        _store(zuletzt_geprueft=dt.datetime.now().isoformat(timespec="seconds"))
        rels = [r for r in result["rels"] if is_newer(r["version"])]
        if not manual:                               # Vorabversionen nur bei der Suche von Hand
            rels = [r for r in rels if not r["vorab"] and _state().get("ueberspringen") != r["version"]]
        if not rels:
            if manual:
                messagebox.showinfo(T("ui.update.updates"), T("ui.update.app_version_is_up_to_date", name=programm().name, version=programm().version),
                                    parent=self.app)
            return
        UpdateDialog(self.app, rels, self)

    def install(self, rel):
        if rel.get("vorab") and not messagebox.askyesno(
                T("ui.update.pre_release"), T("ui.update.really_install_pre_release", version=rel["version"],
                                              installiert=programm().version), icon="warning", parent=self.app):
            return
        if not can_self_update():
            messagebox.showinfo(T("ui.update.updates"), T("ui.update.this_app_runs_from_source_code", name=programm().name), parent=self.app)
            webbrowser.open(rel["page"])
            return
        if self.app.geaendert():           # nur bei ungespeicherten Änderungen fragen
            ans = messagebox.askyesnocancel(
                T("ui.update.install_update"), T("ui.update.app_will_close_for_update_and"), parent=self.app)
            if ans is None:
                return
            if ans and not self.app.save():    # „Speichern unter“ abgebrochen oder Fehler
                return
        result = {}
        abbruch = threading.Event()
        fenster = UpdateFortschritt(self.app, rel["version"], abbruch.set)
        self.laeuft = True

        def progress(done, total):
            result["p"] = (done, total)

        def work():
            try:
                result["file"] = download_setup(rel, progress, abbruch)
            except Exception as e:  # noqa: BLE001
                result["err"] = e

        def show():
            if "p" in result:
                fenster.fortschritt(*result["p"])
            if th.is_alive():
                self.app.after(150, show)
            else:
                done()

        def done():
            if "err" in result:
                self.laeuft = False
            if isinstance(result.get("err"), Abgebrochen):
                fenster.destroy()
                self.app.status.set(T("ui.update.update_cancelled"))
                return
            if "err" in result:
                fenster.destroy()
                messagebox.showerror(T("ui.update.update"), T("ui.update.update_could_not_be_downloaded_fehler", fehler=result["err"]),
                                     parent=self.app)
                webbrowser.open(rel["page"])
                return
            fenster.installieren()
            try:
                subprocess.Popen(setup_command(result["file"]), close_fds=True)
            except OSError as e:
                self.laeuft = False
                fenster.destroy()
                messagebox.showerror(T("ui.update.update"), T("ui.update.update_could_not_be_downloaded_fehler", fehler=e),
                                     parent=self.app)
                return
            self.app.after(SCHLIESSEN_MS, self.app.destroy)     # Hinweis kurz stehen lassen

        th = threading.Thread(target=work, daemon=True)
        th.start()
        show()


SCHLIESSEN_MS = 1500


def _mb(n: int) -> str:
    from . import sprache
    t = f"{n / 1_000_000:.1f}"
    return t.replace(".", ",") if sprache.UI == "de" else t


class UpdateFortschritt(tk.Toplevel):
    """Fortschritt von der Update-Bestätigung bis zum Schließen der App: Download mit Balken und Abbrechen,
    dann der Hinweis, dass die App für die Installation schließt. Modal, damit keine Eingaben verloren gehen."""

    def __init__(self, app, version: str, abbrechen):
        super().__init__(app)
        self.title(T("ui.update.installing_update"))
        self.transient(app)
        self.resizable(False, False)
        self._abbrechen = abbrechen
        self._unbestimmt = False
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        self.text = ttk.Label(f, text=T("ui.update.downloading_update_version_dialog", version=version),
                              font=("Segoe UI", 10, "bold"))
        self.text.pack(anchor="w")
        self.balken = ttk.Progressbar(f, length=380, mode="determinate", maximum=100)
        self.balken.pack(fill="x", pady=(10, 4))
        self.detail = ttk.Label(f, text=T("ui.update.connecting"))
        self.detail.pack(anchor="w")
        self.hinweis = ttk.Label(f, text=T("ui.update.app_closes_after_download", name=programm().name), wraplength=380, justify="left",
                                 foreground="#555")
        self.hinweis.pack(anchor="w", pady=(8, 10))
        self.knopf = ttk.Button(f, text=T("ui.update.cancel_download"), command=self._abbruch)
        self.knopf.pack(anchor="e")
        self.protocol("WM_DELETE_WINDOW", self._abbruch)
        self.update_idletasks()
        x = app.winfo_rootx() + (app.winfo_width() - self.winfo_reqwidth()) // 2
        y = app.winfo_rooty() + (app.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()
        self.focus_set()

    def fortschritt(self, geladen: int, gesamt: int):
        if gesamt:
            self.balken["value"] = min(100.0, geladen * 100 / gesamt)
            self.detail.configure(text=T("ui.update.downloaded_of_total", geladen=_mb(geladen), gesamt=_mb(gesamt),
                                         prozent=geladen * 100 // gesamt))
        else:                                   # Größe unbekannt: laufender Balken
            if not self._unbestimmt:
                self._unbestimmt = True
                self.balken.configure(mode="indeterminate")
                self.balken.start(15)
            self.detail.configure(text=T("ui.update.downloaded_mb", geladen=_mb(geladen)))

    def _abbruch(self):
        if str(self.knopf["state"]) == "disabled":
            return                              # Installation läuft: nicht mehr abbrechbar
        self.knopf.state(["disabled"])
        self.detail.configure(text=T("ui.update.cancelling"))
        self._abbrechen()

    def installieren(self):
        """Download fertig und geprüft: App schließt gleich für die Installation."""
        self.text.configure(text=T("ui.update.starting_installation"))
        self.balken.stop()
        self.balken.configure(mode="determinate", value=100)
        self.detail.configure(text=T("ui.update.download_verified"))
        self.hinweis.configure(text=T("ui.update.app_closes_now", name=programm().name))
        self.knopf.state(["disabled"])
        self.update_idletasks()


class UpdateDialog(tk.Toplevel):
    """Update anbieten. rels: ein Release, oder ein stabiles und eine Vorabversion zur Auswahl (stabil vorgewählt)."""

    def __init__(self, app, rels, updater: Updater):
        super().__init__(app)
        self.rels = [rels] if isinstance(rels, dict) else list(rels)
        self.updater = updater
        self.transient(app)
        self.resizable(False, False)
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        self.wahl = tk.IntVar(value=0)
        if len(self.rels) > 1:
            ttk.Label(f, text=T("ui.update.choose_version_installed", installiert=programm().version),
                      font=("Segoe UI", 10, "bold")).pack(anchor="w")
            for j, r in enumerate(self.rels):
                text = T("ui.update.choice_pre_release", version=r["version"]) if r["vorab"] else \
                    T("ui.update.choice_stable", version=r["version"])
                ttk.Radiobutton(f, text=text, variable=self.wahl, value=j,
                                command=self._zeigen).pack(anchor="w", pady=(4 if j == 0 else 0, 0))
        else:
            self.kopf = ttk.Label(f, font=("Segoe UI", 10, "bold"))
            self.kopf.pack(anchor="w")
        self.warnung = ttk.Label(f, text=T("ui.update.pre_release_warning"), style="Warn.TLabel", wraplength=520,
                                 justify="left")
        self.notizen_titel = ttk.Label(f, text=T("ui.update.changes"))
        self.notizen = tk.Text(f, width=72, height=12, wrap="word", font=("Segoe UI", 9), relief="solid",
                               borderwidth=1)
        self.auto = tk.BooleanVar(value=auto_check_enabled())
        self.auto_box = ttk.Checkbutton(f, text=T("ui.update.check_for_updates_automatically_at_startup"),
                                        variable=self.auto, command=lambda: set_auto_check(self.auto.get()))
        self.auto_box.pack(anchor="w", pady=(8, 0))
        bb = ttk.Frame(f)
        bb.pack(fill="x", pady=(10, 0))
        self.b_jetzt = ttk.Button(bb, text=T("ui.update.update_now"), command=self._installieren)
        self.b_jetzt.pack(side="left")
        ttk.Button(bb, text=T("ui.update.open_release_page"),
                   command=lambda: webbrowser.open(self.rel["page"])).pack(side="left", padx=6)
        self.b_ueberspringen = ttk.Button(bb, text=T("ui.update.skip_this_version"),
                                          command=lambda: (_store(ueberspringen=self.rel["version"]), self.destroy()))
        self.b_spaeter = ttk.Button(bb, text=T("ui.update.later"), command=self.destroy)
        self.b_spaeter.pack(side="right", padx=6)
        self._zeigen()
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()

    @property
    def rel(self) -> dict:
        return self.rels[self.wahl.get()]

    def _zeigen(self):
        """Titel, Warnung, Änderungen und Knöpfe zur gewählten Version."""
        rel = self.rel
        vorab = bool(rel.get("vorab"))
        self.title(T("ui.update.pre_release_available") if vorab and len(self.rels) == 1
                   else T("ui.update.update_available"))
        if len(self.rels) == 1:
            self.kopf.configure(text=T("ui.update.pre_release_version_is_available_installed", version=rel["version"],
                                       installiert=programm().version) if vorab else
                                T("ui.update.app_version_is_available_installed", name=programm().name,
                                  version=rel["version"], installiert=programm().version))
        for w in (self.warnung, self.notizen_titel, self.notizen):
            w.pack_forget()
        if vorab:
            self.warnung.pack(anchor="w", pady=(6, 0), before=self.auto_box)
        if rel["notes"].strip():
            self.notizen_titel.pack(anchor="w", pady=(8, 2), before=self.auto_box)
            self.notizen.configure(state="normal")
            self.notizen.delete("1.0", "end")
            self.notizen.insert("1.0", rel["notes"].strip())
            self.notizen.configure(state="disabled")
            self.notizen.pack(fill="both", before=self.auto_box)
        self.b_jetzt.state(["!disabled" if rel.get("setup_url") and rel.get("sha_url") else "disabled"])
        # Überspringen nur für stabile Versionen (Vorabversionen kommen ohnehin nur bei der Suche von Hand)
        if vorab:
            self.b_ueberspringen.pack_forget()
        else:
            self.b_ueberspringen.pack(side="right", before=self.b_spaeter)

    def _installieren(self):
        rel = self.rel
        self.destroy()
        self.updater.install(rel)


class TokenDialog(tk.Toplevel):
    """GitHub-Token für die Update-Prüfung eingeben, prüfen, speichern oder entfernen.
    Bietet einen Link zu GitHub, der einen Token mit dem kleinsten nötigen Recht vorausfüllt."""

    def __init__(self, master):
        super().__init__(master)
        self.title(T("ui.token.title"))
        self.transient(master)
        self.resizable(False, False)
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        a = programm()
        ttk.Label(f, text=T("ui.token.intro", name=a.name, repo=a.repo), wraplength=480,
                  justify="left").pack(anchor="w")
        ttk.Label(f, text=T("ui.token.steps", repo=a.repo), wraplength=480, justify="left",
                  style="Hint.TLabel").pack(anchor="w", pady=(8, 4))
        ttk.Button(f, text=T("ui.token.create_on_github"), command=lambda: webbrowser.open(token_link())
                   ).pack(anchor="w", pady=(0, 10))
        zeile = ttk.Frame(f)
        zeile.pack(fill="x")
        ttk.Label(zeile, text=T("ui.token.token")).pack(side="left")
        self.wert = tk.StringVar(value=gespeicherter_token() or "")
        self.feld = ttk.Entry(zeile, textvariable=self.wert, width=52, show="•")
        self.feld.pack(side="left", padx=6, fill="x", expand=True)
        self.zeigen = tk.BooleanVar(value=False)
        ttk.Checkbutton(zeile, text=T("ui.token.show"), variable=self.zeigen,
                        command=lambda: self.feld.configure(show="" if self.zeigen.get() else "•")).pack(side="left")
        tok, quelle = token_quelle()
        hinweis = {"umgebung": T("ui.token.source_environment", env=a.token_env),
                   "env-datei": T("ui.token.source_env_file")}.get(quelle, "")
        self.status = ttk.Label(f, text=hinweis, wraplength=480, justify="left", style="Hint.TLabel")
        self.status.pack(anchor="w", pady=(6, 0))
        bf = ttk.Frame(f)
        bf.pack(fill="x", pady=(12, 0))
        ttk.Button(bf, text=T("ui.token.check"), command=self._pruefen).pack(side="left")
        ttk.Button(bf, text=T("ui.token.remove"), command=self._entfernen).pack(side="left", padx=6)
        ttk.Button(bf, text=T("ui.token.cancel"), command=self.destroy).pack(side="right")
        ttk.Button(bf, text=T("ui.token.save"), command=self._speichern).pack(side="right", padx=6)
        self.bind("<Escape>", lambda e: self.destroy())
        self.feld.focus_set()
        self.grab_set()

    def _meldung(self, text: str, art: str = "Hint") -> None:
        self.status.configure(text=text, style=f"{art}.TLabel")

    def _pruefen(self) -> str:
        """Token prüfen und das Ergebnis anzeigen: "ok", "zu_weit", "ungueltig", "kein_zugriff", "leer" oder "netz"."""
        tok = self.wert.get().strip()
        if not tok:
            self._meldung(T("ui.token.empty"), "Warn")
            return "leer"
        self._meldung(T("ui.token.checking"))
        self.update_idletasks()
        try:
            ergebnis, weitere = token_pruefen(tok)
        except Exception as e:  # noqa: BLE001 – Netzfehler nur melden
            self._meldung(T("ui.token.no_connection", fehler=e), "Warn")
            return "netz"
        r = programm().repo
        namen = ", ".join(weitere[:3]) + (", …" if len(weitere) > 3 else "")
        text = {"ok": T("ui.token.ok", repo=r), "ungueltig": T("ui.token.invalid"),
                "kein_zugriff": T("ui.token.no_access", repo=r),
                "zu_weit": T("ui.token.too_broad", repo=r, anzahl=len(weitere), namen=namen)}[ergebnis]
        self._meldung(text, "Ok" if ergebnis == "ok" else "Warn")
        return ergebnis

    def _speichern(self):
        tok = self.wert.get().strip()
        ergebnis = self._pruefen() if tok else "ok"
        frage = {"ok": None, "zu_weit": T("ui.token.save_too_broad")}.get(ergebnis, T("ui.token.save_anyway"))
        if frage and not messagebox.askyesno(T("ui.token.title"), frage, icon="warning", parent=self):
            return
        try:
            token_speichern(tok or None)
        except OSError as e:
            messagebox.showerror(T("ui.token.title"), T("ui.widgets.could_not_be_saved_fehler", fehler=e), parent=self)
            return
        self.destroy()

    def _entfernen(self):
        try:
            token_speichern(None)
        except OSError:
            pass
        self.wert.set("")
        self._meldung(T("ui.token.removed"))
