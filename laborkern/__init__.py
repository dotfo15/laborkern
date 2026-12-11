"""laborkern: gemeinsame Bausteine der Auswerteprogramme für Laborversuche (Kornverteilung, Rahmenscherversuch, …).

Leicht zu importieren (ohne matplotlib und Tk); die Bausteine liegen in Untermodulen:

    app            Angaben zum Programm (Name, Version, Projektdatei, Norm, Repository): einrichten(App(...))
    i18n           Übersetzungen über Slugs (tr, N_, use); Kataloge von laborkern und vom Programm
    zahlen         Eingaben lesen, Zahlen formatieren
    projekt        Projektdatei lesen und schreiben, Sprache des Formblatts
    sperre         Sperrdatei eines geöffneten Projekts
    geheim         Geheimnisse verschlüsselt ablegen (DPAPI)
    logo           Logo im Kopf
    blatt          Formblatt: Seite (mm), Kopf
    einbetten      Daten in PDF/PNG einbetten, PDF/A-3b und -4f
    export         PDF und PNG schreiben
    gui            Tkinter-Bausteine und Hauptfenster
    mcp            Hilfen für MCP-Server
"""
from .app import App, app, einrichten

__version__ = "0.1.1"
__all__ = ["App", "app", "einrichten", "__version__"]
