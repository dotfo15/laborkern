"""Update-Hilfen ohne Netz: Versionen, Token-Quellen, Installationsbefehl, Prüfsumme."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path

import pytest

from laborkern.gui import update


@pytest.mark.parametrize("text, erwartet", [("v0.2.0", (0, 2, 0)), ("0.10", (0, 10)), ("x1", None), ("", None)])
def test_parse_version(text, erwartet):
    assert update.parse_version(text) == erwartet


@pytest.mark.parametrize("remote, local, neuer", [
    ("v0.2.1", "0.2.0", True), ("0.10.0", "0.9.9", True), ("0.2", "0.2.0", False),
    ("0.2.0", "0.2.0", False), ("0.1.9", "0.2.0", False), ("unsinn", "0.2.0", False),
])
def test_is_newer(remote, local, neuer):
    assert update.is_newer(remote, local) is neuer


def test_token_aus_umgebung_vor_env_datei(monkeypatch, tmp_path):
    env = update.einstellungen.SETTINGS.parent / ".env"
    env.parent.mkdir(parents=True)
    env.write_text("# Kommentar\nexport KORNVERTEILUNG_GITHUB_TOKEN='aus-datei'\n", encoding="utf-8")
    monkeypatch.setattr(update, "env_files", lambda: [env])
    assert update.github_token() == "aus-datei"
    monkeypatch.setenv("KORNVERTEILUNG_GITHUB_TOKEN", "aus-umgebung")
    assert update.github_token() == "aus-umgebung"


def test_kein_token(monkeypatch, tmp_path):
    monkeypatch.setattr(update, "env_files", lambda: [tmp_path / "fehlt.env"])
    assert update.github_token() is None


def test_token_nur_an_api(monkeypatch):
    monkeypatch.setenv("KORNVERTEILUNG_GITHUB_TOKEN", "geheim")
    seen = []
    monkeypatch.setattr(update._OPENER, "open", lambda req, timeout=None: seen.append(req))
    update._open(update.latest_url(), "x")
    update._open("https://example.com/datei", "x")
    assert seen[0].get_header("Authorization") == "Bearer geheim"
    assert seen[1].get_header("Authorization") is None


def test_setup_befehl():
    cmd = update.setup_command(Path("setup.exe"), Path.home() / "AppData" / "Kornverteilung.exe")
    assert "/UPDATE=1" in cmd and "/CURRENTUSER" in cmd and "/SILENT" in cmd
    assert update.setup_command(Path("setup.exe"), Path("C:/Program Files/K/K.exe"))[-1] == "/ALLUSERS"


class _Resp(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def _fake_net(monkeypatch, files):
    monkeypatch.setattr(update, "_get", lambda url, accept="": files[url])
    monkeypatch.setattr(update, "_open", lambda url, accept: _Resp(files[url]))


def test_download_prueft_sha256(monkeypatch):
    data = b"setup-bytes"
    rel = {"version": "9.9.9", "setup_url": "s", "sha_url": "h"}
    _fake_net(monkeypatch, {"s": data, "h": (hashlib.sha256(data).hexdigest() + "  setup.exe").encode()})
    path = update.download_setup(rel)
    assert path.read_bytes() == data
    path.unlink()


def test_download_falsche_pruefsumme(monkeypatch):
    rel = {"version": "9.9.9", "setup_url": "s", "sha_url": "h"}
    _fake_net(monkeypatch, {"s": b"manipuliert", "h": hashlib.sha256(b"original").hexdigest().encode()})
    with pytest.raises(ValueError, match="Prüfsumme"):
        update.download_setup(rel)


def test_fremde_download_links_verworfen(monkeypatch):
    import json
    body = {"tag_name": "v9.9.9", "assets": [
        {"name": "Kornverteilung-Setup-9.9.9.exe", "browser_download_url": "https://evil.example/setup.exe"},
        {"name": "Kornverteilung-Setup-9.9.9.exe.sha256",
         "browser_download_url": update.download_prefix() + "v9.9.9/Kornverteilung-Setup-9.9.9.exe.sha256"}]}
    monkeypatch.setattr(update, "_get", lambda url, accept="": json.dumps(body).encode())
    rel = update.latest_release()
    assert rel["version"] == "9.9.9" and rel["setup_url"] is None and rel["sha_url"]


def test_einstellungen_im_tmp():
    """Sicherheitsnetz: die Tests schreiben nicht in die echte Einstellungsdatei."""
    update.set_auto_check(False)
    assert not update.auto_check_enabled()
    assert "pytest" in str(update.einstellungen.SETTINGS).lower() or "tmp" in str(update.einstellungen.SETTINGS).lower()


def test_download_abbrechen(monkeypatch):
    """Abbrechen während des Downloads: Abgebrochen, keine halbe Datei bleibt liegen."""
    import threading
    data = b"x" * (1 << 18)
    rel = {"version": "9.9.9", "setup_url": "s", "sha_url": "h"}
    _fake_net(monkeypatch, {"s": data, "h": hashlib.sha256(data).hexdigest().encode()})
    abbruch = threading.Event()
    stand = []

    def progress(done, total):
        stand.append(done)
        abbruch.set()                          # nach dem ersten Block abbrechen

    angelegt = []
    real = update.tempfile.mkdtemp
    monkeypatch.setattr(update.tempfile, "mkdtemp", lambda **kw: angelegt.append(real(**kw)) or angelegt[-1])
    with pytest.raises(update.Abgebrochen):
        update.download_setup(rel, progress, abbruch)
    assert stand == [1 << 16]
    assert not list(Path(angelegt[0]).iterdir())


def test_download_meldet_fortschritt(monkeypatch):
    data = b"y" * 200_000
    rel = {"version": "9.9.9", "setup_url": "s", "sha_url": "h"}
    _fake_net(monkeypatch, {"s": data, "h": hashlib.sha256(data).hexdigest().encode()})
    stand = []
    path = update.download_setup(rel, lambda d, t: stand.append((d, t)))
    assert stand[-1][0] == len(data) and all(b > a for (a, _), (b, _) in zip(stand, stand[1:]))
    path.unlink()


# ------------------------------------------------------------ Vorabversionen
@pytest.mark.parametrize("remote, local, neuer", [
    ("0.5.0b1", "0.4.2", True), ("0.5.0", "0.5.0b1", True), ("0.5.0b1", "0.5.0", False),
    ("0.5.0b2", "0.5.0b1", True), ("0.5.0rc1", "0.5.0b3", True), ("0.5.0a1", "0.5.0b1", False),
    ("v0.5.0-b1", "0.5.0b1", False), ("0.5.1a1", "0.5.0", True),
])
def test_is_newer_vorab(remote, local, neuer):
    assert update.is_newer(remote, local) is neuer


def test_version_text_und_vorab():
    assert update.version_text("v0.5.0-b1") == "0.5.0b1" and update.version_text("v0.4.2") == "0.4.2"
    assert update.is_vorab("0.5.0rc2") and not update.is_vorab("0.5.0")
    assert update.parse_version("0.5.0b1") == (0, 5, 0)


def _releases(monkeypatch, *eintraege):
    import json
    body = [{"tag_name": t, "prerelease": vorab, "draft": entwurf, "assets": []}
            for t, vorab, entwurf in eintraege]
    urls = []

    def get(url, accept=""):
        urls.append(url)
        return json.dumps(body).encode()
    monkeypatch.setattr(update, "_get", get)
    return urls


def test_manuell_nur_vorab_wenn_kein_neueres_stabiles(monkeypatch):
    urls = _releases(monkeypatch, ("v0.5.0b2", True, False), ("v0.5.0b1", True, False), ("v0.4.2", False, False),
                     ("v0.6.0b1", True, True))                       # Entwurf zählt nicht
    rels = update.updates_fuer_manuelle_pruefung("0.4.2")
    assert [r["version"] for r in rels] == ["0.5.0b2"] and rels[0]["vorab"] and urls == [update.releases_url()]


def test_manuell_stabil_und_vorab_zur_auswahl(monkeypatch):
    _releases(monkeypatch, ("v0.6.0b1", True, False), ("v0.5.0", False, False), ("v0.4.2", False, False))
    rels = update.updates_fuer_manuelle_pruefung("0.4.2")
    assert [(r["version"], r["vorab"]) for r in rels] == [("0.5.0", False), ("0.6.0b1", True)]


def test_manuell_alte_vorab_nicht_angeboten(monkeypatch):
    _releases(monkeypatch, ("v0.5.0b1", True, False), ("v0.5.0", False, False))
    assert update.updates_fuer_manuelle_pruefung("0.5.0") == []
    assert [r["version"] for r in update.updates_fuer_manuelle_pruefung("0.5.0b1")] == ["0.5.0"]


def test_vorab_ohne_github_markierung_am_namen_erkannt(monkeypatch):
    _releases(monkeypatch, ("v0.5.0rc1", False, False), ("v0.4.2", False, False))
    rels = update.updates_fuer_manuelle_pruefung("0.4.2")
    assert [r["version"] for r in rels] == ["0.5.0rc1"] and rels[0]["vorab"]


class _App:
    def __init__(self):
        self.dialoge = []

    def after(self, ms, fn):
        fn()

    def geaendert(self):
        return False


def test_start_pruefung_zeigt_keine_vorab(monkeypatch):
    app = _App()
    monkeypatch.setattr(update, "UpdateDialog", lambda a, rels, u: app.dialoge.append(rels))
    u = update.Updater(app)
    vorab, stabil = {"version": "9.0.0b1", "vorab": True}, {"version": "8.0.0", "vorab": False}
    u._checked({"rels": [vorab]}, manual=False)
    assert app.dialoge == []
    u._checked({"rels": [stabil, vorab]}, manual=True)
    assert app.dialoge == [[stabil, vorab]]


def test_vorab_installieren_braucht_bestaetigung(monkeypatch):
    fragen = []
    monkeypatch.setattr(update.messagebox, "askyesno", lambda *a, **k: fragen.append(a) or False)
    monkeypatch.setattr(update, "can_self_update", lambda: (_ for _ in ()).throw(AssertionError("weiter ohne Ja")))
    update.Updater(_App()).install({"version": "9.0.0b1", "vorab": True})
    assert len(fragen) == 1 and "9.0.0b1" in fragen[0][1]


def test_dialog_wahl_zwischen_stabil_und_vorab(hauptfenster):
    app = hauptfenster
    installiert = []
    d = None
    try:
        stabil = {"version": "8.0.0", "vorab": False, "notes": "stabil", "page": "", "setup_url": "u", "sha_url": "s"}
        vorab = {"version": "9.0.0b1", "vorab": True, "notes": "vorab", "page": "", "setup_url": None, "sha_url": None}
        d = update.UpdateDialog(app, [stabil, vorab], type("U", (), {"install": lambda self, r: installiert.append(r)})())
        app.update()
        notizen = lambda: d.notizen.get("1.0", "end").strip()  # noqa: E731
        assert d.rel is stabil and notizen() == "stabil" and not d.warnung.winfo_ismapped()
        assert d.b_ueberspringen.winfo_ismapped() and not d.b_jetzt.instate(["disabled"])
        d.wahl.set(1)
        d._zeigen()
        app.update()
        assert notizen() == "vorab" and d.warnung.winfo_ismapped() and not d.b_ueberspringen.winfo_ismapped()
        assert d.b_jetzt.instate(["disabled"])                     # Vorabversion ohne Setup-Datei
        d.wahl.set(0)
        d._zeigen()
        d._installieren()
        assert installiert == [stabil]
    finally:
        if d is not None and d.winfo_exists():
            d.destroy()
