"""Steuerkanal: andere Programme (z. B. ein MCP-Server) bedienen ein laufendes Fenster.

Jeder Programmprozess lauscht auf einer eigenen lokalen Adresse:
    Windows   \\\\.\\pipe\\<kurz>-<benutzer>-<pid>      (benannte Pipe; andere Benutzer dürfen nicht schreiben)
    sonst     <temp>/<kurz>-<benutzer>-<pid>.sock       (Unix-Socket, nur für den Benutzer)
Gefunden werden die Fenster über diese Namen. Eine Nachricht ist JSON (kein pickle, damit über den Kanal nur Daten
und nie Code kommen): {"befehl": str, "args": {...}} -> {"ok": true, "ergebnis": ...} | {"ok": false, "fehler": str}.

Ein Thread nimmt Verbindungen an; die Befehle laufen auf dem Tk-Thread (Tk ist nicht threadsicher) und nie,
solange ein Dialog offen ist. Beim Sprachwechsel wird der Kanal an das neue Fenster gebunden.

Ohne Tk und matplotlib nutzbar (der MCP-Server importiert nur dieses Modul und laborkern.app).
"""
from __future__ import annotations

import getpass
import json
import os
import queue
import re
import sys
import tempfile
import threading
from multiprocessing.connection import Client, Listener
from pathlib import Path

from ..app import app

WINDOWS = sys.platform == "win32"
PIPE_ORDNER = "\\\\.\\pipe\\"
_EN_DATEIEN: list[Path] = []


def _benutzer() -> str:
    try:
        name = getpass.getuser()
    except Exception:  # noqa: BLE001
        name = "benutzer"
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name) or "benutzer"


def praefix() -> str:
    return f"{app().kurz}-{_benutzer()}-"


def adresse(pid: int | None = None) -> str:
    pid = os.getpid() if pid is None else pid
    if WINDOWS:
        return f"{PIPE_ORDNER}{praefix()}{pid}"
    return os.path.join(tempfile.gettempdir(), f"{praefix()}{pid}.sock")


def familie() -> str:
    return "AF_PIPE" if WINDOWS else "AF_UNIX"


def en_katalog_anmelden(pfad) -> None:
    """Englischen Katalog des Programms (Datei mit TEXTE = {...}) für tr anmelden. Er wird gelesen, nicht
    importiert: der Import des Programmpakets lüde matplotlib, das dem MCP-Server fehlen kann."""
    global _EN
    if Path(pfad) not in _EN_DATEIEN:
        _EN_DATEIEN.append(Path(pfad))
        _EN = None


def tr(slug: str, /, **kw) -> str:
    """Englischer Text zu einem Slug: Meldungen an den MCP-Client (der Server-Prozess hat keine Oberflächensprache)."""
    global _EN
    if _EN is None:
        from ..sprachen.en import TEXTE
        texte = dict(TEXTE)
        for p in _EN_DATEIEN:
            ns: dict = {}
            try:
                exec(p.read_text(encoding="utf-8"), ns)
            except OSError:
                pass
            texte.update(ns.get("TEXTE") or {})
        _EN = texte
    text = _EN.get(slug, slug)
    return text.format(**kw) if kw else text


_EN: dict[str, str] | None = None


def fenster_pids() -> list[int]:
    """Prozesse mit offenem Steuerkanal (laufende Fenster dieses Programms und Benutzers)."""
    pre = praefix()
    try:
        namen = os.listdir(PIPE_ORDNER) if WINDOWS else os.listdir(tempfile.gettempdir())
    except OSError:
        return []
    out = []
    for n in namen:
        if n.startswith(pre):
            rest = n[len(pre):].removesuffix(".sock")
            if rest.isdigit():
                out.append(int(rest))
    return sorted(set(out))


def senden(pid: int, befehl: str, args: dict | None = None, timeout: float = 300.0):
    """Befehl an das Fenster von pid; wartet bis timeout Sekunden (Dialoge können den Befehl aufhalten)."""
    conn = Client(adresse(pid), family=familie())
    try:
        conn.send_bytes(json.dumps({"befehl": befehl, "args": args or {}}, ensure_ascii=False).encode("utf-8"))
        if not conn.poll(timeout):
            raise TimeoutError(tr("control.window_pid_not_responding", pid=pid))
        antwort = json.loads(conn.recv_bytes().decode("utf-8"))
    finally:
        conn.close()
    if not antwort.get("ok"):
        raise RuntimeError(antwort.get("fehler") or tr("control.unknown_error"))
    return antwort.get("ergebnis")


class _Auftrag:
    def __init__(self, befehl: str, args: dict):
        self.befehl, self.args = befehl, args
        self.antwort: dict | None = None
        self.fertig = threading.Event()


class Steuerkanal:
    """Lauscht im Hintergrund; ausfuehren(app, befehl, args) läuft auf dem Tk-Thread des gebundenen Fensters."""

    def __init__(self, ausfuehren):
        self._ausfuehren = ausfuehren
        self._auftraege: queue.Queue[_Auftrag] = queue.Queue()
        self.app = None
        self._laeuft = False
        if not WINDOWS:
            try:
                os.unlink(adresse())
            except OSError:
                pass
            alt = os.umask(0o077)
        try:
            self._listener = Listener(adresse(), family=familie())
        finally:
            if not WINDOWS:
                os.umask(alt)
        threading.Thread(target=self._annehmen, daemon=True, name="steuerkanal").start()

    def binden(self, app) -> None:
        self.app = app
        app.after(50, self._abarbeiten)

    def schliessen(self) -> None:
        try:
            self._listener.close()
        except OSError:
            pass
        if not WINDOWS:
            try:
                os.unlink(adresse())
            except OSError:
                pass

    # ---------------------------------------------------------- Hintergrund
    def _annehmen(self):
        while True:
            try:
                conn = self._listener.accept()
            except OSError:
                return                                   # geschlossen
            threading.Thread(target=self._verbindung, args=(conn,), daemon=True).start()

    def _verbindung(self, conn):
        try:
            while True:
                try:
                    roh = conn.recv_bytes()
                except (EOFError, OSError):
                    return
                try:
                    anfrage = json.loads(roh.decode("utf-8"))
                    auftrag = _Auftrag(str(anfrage["befehl"]), dict(anfrage.get("args") or {}))
                except (ValueError, KeyError, TypeError) as e:
                    conn.send_bytes(json.dumps({"ok": False, "fehler": tr("control.invalid_request_e", e=e)}).encode())
                    continue
                self._auftraege.put(auftrag)
                auftrag.fertig.wait()
                conn.send_bytes(json.dumps(auftrag.antwort, ensure_ascii=False, default=str).encode("utf-8"))
        finally:
            conn.close()

    # ---------------------------------------------------------- Tk-Thread
    def _abarbeiten(self):
        app = self.app
        try:
            if not app.winfo_exists():
                return
        except Exception:  # noqa: BLE001 – Fenster zerstört (Sprachwechsel/Beenden)
            return
        # nicht während eines Befehls (verschachtelte Ereignisschleife) und nicht bei offenem Dialog
        if not self._laeuft and app.grab_current() is None:
            try:
                auftrag = self._auftraege.get_nowait()
            except queue.Empty:
                auftrag = None
            if auftrag is not None:
                self._laeuft = True
                try:
                    auftrag.antwort = {"ok": True, "ergebnis": self._ausfuehren(app, auftrag.befehl, auftrag.args)}
                except Exception as e:  # noqa: BLE001 – Fehler gehen an den Aufrufer
                    auftrag.antwort = {"ok": False, "fehler": str(e) or type(e).__name__}
                finally:
                    self._laeuft = False
                    auftrag.fertig.set()
        try:
            app.after(50, self._abarbeiten)
        except Exception:  # noqa: BLE001
            pass
