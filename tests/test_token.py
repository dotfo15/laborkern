"""GitHub-Token: Reihenfolge der Quellen, verschlüsselt in den Einstellungen, Link mit kleinsten Rechten."""
from __future__ import annotations

import io
import json
import sys
import urllib.error
import urllib.parse

import pytest

from laborkern import geheim
from laborkern.gui import einstellungen, update


def test_geheim_rundweg():
    v = geheim.verbergen("ghp_geheim")
    assert "ghp_geheim" not in v and geheim.lesen(v) == "ghp_geheim"
    assert v.startswith("dpapi:" if sys.platform == "win32" else "klar:")
    assert geheim.lesen(None) is None and geheim.lesen("") is None and geheim.lesen("dpapi:kaputt!") is None
    assert geheim.lesen("unbekannt:YWJj") is None


def test_token_speichern_verschluesselt():
    update.token_speichern("  github_pat_123  ")
    roh = einstellungen.pfad().read_text(encoding="utf-8")
    assert "github_pat_123" not in roh
    assert update.gespeicherter_token() == "github_pat_123"
    assert update.token_quelle() == ("github_pat_123", "einstellungen")
    update.token_speichern(None)
    assert update.gespeicherter_token() is None and "token" not in json.loads(roh.replace(roh, "{}"))


def test_reihenfolge_der_quellen(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("KORNVERTEILUNG_GITHUB_TOKEN=aus-datei\n", encoding="utf-8")
    monkeypatch.setattr(update, "env_files", lambda: [env])
    assert update.token_quelle() == ("aus-datei", "env-datei")
    update.token_speichern("aus-einstellungen")
    assert update.token_quelle() == ("aus-einstellungen", "einstellungen")
    monkeypatch.setenv("KORNVERTEILUNG_GITHUB_TOKEN", "aus-umgebung")
    assert update.token_quelle() == ("aus-umgebung", "umgebung") and update.github_token() == "aus-umgebung"


def test_token_link_kleinste_rechte():
    url = update.token_link()
    teile = urllib.parse.urlsplit(url)
    q = dict(urllib.parse.parse_qsl(teile.query))
    assert f"{teile.scheme}://{teile.netloc}{teile.path}" == "https://github.com/settings/personal-access-tokens/new"
    assert q == {"name": "Kornverteilung Updates", "target_name": "dotfo15", "expires_in": "365", "contents": "read",
                 "description": "Kornverteilung: read releases of dotfo15/kornverteilung for the update check"}
    assert len(q["name"]) <= 40


def _github(monkeypatch, code=None, repos=None):
    """GitHub nachstellen: /repos/<repo> antwortet mit code (None = 200), /user/repos mit repos
    (Liste von Namen; als int: dieser HTTP-Fehler)."""
    gesehen = []

    def oeffnen(req, timeout=None):
        gesehen.append(req)
        if "/user/repos" in req.full_url:
            if isinstance(repos, int):
                raise urllib.error.HTTPError(req.full_url, repos, "x", {}, io.BytesIO())
            return io.BytesIO(json.dumps([{"full_name": n} for n in repos or []]).encode())
        if code:
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO())
        return io.BytesIO(b"{}")
    monkeypatch.setattr(update._OPENER, "open", oeffnen)
    return gesehen


@pytest.mark.parametrize("code, erwartet", [(None, "ok"), (401, "ungueltig"), (404, "kein_zugriff"), (403, "kein_zugriff")])
def test_token_pruefen(monkeypatch, code, erwartet):
    gesehen = _github(monkeypatch, code, ["dotfo15/Kornverteilung"])     # das eigene zählt nicht
    assert update.token_pruefen(" t ") == (erwartet, [])
    assert gesehen[0].full_url == "https://api.github.com/repos/dotfo15/kornverteilung"
    assert all(req.get_header("Authorization") == "Bearer t" for req in gesehen)
    if code is None:
        assert gesehen[1].full_url == "https://api.github.com/user/repos?visibility=private&per_page=100"


def test_token_zu_weit(monkeypatch):
    _github(monkeypatch, repos=["dotfo15/rahmenscherversuch", "dotfo15/kornverteilung", "dotfo15/abc"])
    assert update.token_pruefen("t") == ("zu_weit", ["dotfo15/abc", "dotfo15/rahmenscherversuch"])


def test_token_repoliste_verweigert(monkeypatch):
    """Lässt GitHub die Liste nicht zu, gilt der Token als passend (nichts feststellbar)."""
    _github(monkeypatch, repos=403)
    assert update.token_pruefen("t") == ("ok", [])
