"""Angaben zum Programm, das laborkern benutzt (Name, Version, Projektdatei, Norm, Repository).

Jedes Programm legt sie einmal beim Import seines Pakets fest:

    from laborkern import App, einrichten
    einrichten(App(name="Kornverteilung", kurz="kornverteilung", version=__version__, projekt_ext=".korn",
                   norm="DIN EN ISO 17892-4", repo="dotfo15/kornverteilung", ordner=Path(__file__).parent.parent))

Alle Bausteine (Sperre, Einstellungen, Update, Steuerkanal, PDF-Angaben) lesen sie über app().
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class App:
    name: str                       # Anzeigename, Ordner der Einstellungen, Programmname in Dateien ("Kornverteilung")
    kurz: str                       # Kleinbuchstaben ohne Leerzeichen: Pipe-Namen, Temp-Ordner ("kornverteilung")
    version: str                    # PEP 440, z. B. "0.5.0b3"
    projekt_ext: str = ""           # Endung der Projektdatei (".korn")
    norm: str = ""                  # z. B. "DIN EN ISO 17892-4"
    repo: str = ""                  # GitHub-Repository für Updates ("besitzer/name"); leer: keine Update-Prüfung
    ordner: Path | None = None      # Projektordner beim Start aus dem Quellcode (assets/, .env)
    app_id: str = ""                # Windows AppUserModelID (Symbol in der Taskleiste)
    extra: dict = field(default_factory=dict)

    @property
    def programm(self) -> str:
        """„Kornverteilung 0.5.0b3“ (Dokumentangaben, Sperrdatei, Wiederherstellung)."""
        return f"{self.name} {self.version}"

    @property
    def exe(self) -> str:
        return f"{self.name}.exe"

    @property
    def setup_name(self) -> str:
        """Dateiname des Setups im Release, mit Platzhalter {version}."""
        return f"{self.name}-Setup-{{version}}.exe"

    @property
    def token_env(self) -> str:
        """Umgebungsvariable für einen GitHub-Token (KORNVERTEILUNG_GITHUB_TOKEN)."""
        return re.sub(r"[^A-Z0-9]", "_", self.kurz.upper()) + "_GITHUB_TOKEN"

    @property
    def einstellungen_ordner(self) -> Path:
        return Path(os.environ.get("APPDATA") or Path.home()) / self.name

    @property
    def assets(self) -> Path | None:
        return self.ordner / "assets" if self.ordner else None


_APP: App | None = None


def einrichten(info: App) -> App:
    """Programmangaben festlegen (einmal, beim Import des Programmpakets)."""
    global _APP
    _APP = info
    return info


def app() -> App:
    if _APP is None:
        raise RuntimeError("laborkern.einrichten(App(...)) wurde noch nicht aufgerufen")
    return _APP


def eingerichtet() -> bool:
    return _APP is not None
