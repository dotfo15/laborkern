"""Sperre für ein geöffnetes Projekt, damit zwei Programme – auch auf verschiedenen Rechnern über ein
Netzlaufwerk – dieselbe Datei nicht gleichzeitig bearbeiten.

Neben projekt.korn liegt solange die Sperrdatei .~lock.projekt.korn# (Benutzer, Rechner, Prozess,
Programmversion, Zeitpunkt). Das Programm hält sie geöffnet; das Betriebssystem gibt sie frei, auch wenn
das Programm abstürzt oder beendet wird:

- Windows: angelegt mit FILE_FLAG_DELETE_ON_CLOSE; beim Schließen des letzten Handles – auch durch einen
  Absturz – löscht Windows die Datei (auf einem Netzlaufwerk der Server, sobald die Verbindung endet).
  Andere dürfen sie lesen, aber weder ändern noch löschen.
- sonst: flock auf die Sperrdatei; das Betriebssystem löst die Sperre mit dem Prozess. Eine Sperrdatei
  ohne flock ist verwaist und wird ersetzt.

Eine liegengebliebene Sperrdatei, die niemand mehr geöffnet hält (etwa von einem Dateisystem ohne
Löschen beim Schließen), gilt ebenfalls als verwaist und wird ersetzt.
"""
from __future__ import annotations

import datetime as dt
import getpass
import json
import os
import socket
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

WINDOWS = sys.platform == "win32"


def sperrdatei(path) -> Path:
    path = Path(path)
    return path.with_name(f".~lock.{path.name}#")


@dataclass
class Inhaber:
    benutzer: str = ""
    rechner: str = ""
    pid: int = 0
    seit: str = ""          # ISO-Zeit
    programm: str = ""

    @classmethod
    def ich(cls) -> Inhaber:
        from .app import app, eingerichtet
        try:
            benutzer = getpass.getuser()
        except Exception:  # noqa: BLE001
            benutzer = ""
        return cls(benutzer, socket.gethostname(), os.getpid(),
                   dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                   app().programm if eingerichtet() else "")

    @classmethod
    def aus_bytes(cls, data: bytes) -> Inhaber:
        try:
            d = json.loads(data.decode("utf-8"))
            return cls(str(d.get("benutzer", "")), str(d.get("rechner", "")), int(d.get("pid", 0)),
                       str(d.get("seit", "")), str(d.get("programm", "")))
        except (ValueError, TypeError, AttributeError):
            return cls()

    def seit_text(self) -> str:
        try:
            return dt.datetime.fromisoformat(self.seit).strftime("%d.%m.%Y %H:%M")
        except ValueError:
            return self.seit


class Gesperrt(Exception):
    """Die Datei ist von einem anderen laufenden Programm geöffnet."""

    def __init__(self, inhaber: Inhaber):
        super().__init__(f"{inhaber.benutzer}@{inhaber.rechner}")
        self.inhaber = inhaber


# ---------------------------------------------------------------- Windows
if WINDOWS:
    import ctypes
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.CreateFileW.restype = wintypes.HANDLE
    _k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                 wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    _k32.ReadFile.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                              ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    _k32.WriteFile.argtypes = [wintypes.HANDLE, wintypes.LPCVOID, wintypes.DWORD,
                               ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _INVALID = wintypes.HANDLE(-1).value
    GENERIC_READ, GENERIC_WRITE, DELETE = 0x80000000, 0x40000000, 0x00010000
    SHARE_READ, SHARE_WRITE, SHARE_DELETE = 1, 2, 4
    CREATE_NEW, OPEN_EXISTING = 1, 3
    HIDDEN, DELETE_ON_CLOSE = 0x02, 0x04000000
    E_NOT_FOUND, E_PATH, E_DENIED, E_SHARING, E_EXISTS, E_PENDING = 2, 3, 5, 32, 80, 303

    def _create(p: Path, access, share, disp, flags=0):
        h = _k32.CreateFileW(str(p), access, share, None, disp, flags, None)
        if h == _INVALID or h is None:
            return None, ctypes.get_last_error()
        return h, 0

    def _lesen_win(p: Path) -> tuple[Inhaber | None, int]:
        h, err = _create(p, GENERIC_READ, SHARE_READ | SHARE_WRITE | SHARE_DELETE, OPEN_EXISTING)
        if h is None:
            return None, err
        try:
            buf = ctypes.create_string_buffer(8192)
            n = wintypes.DWORD()
            _k32.ReadFile(h, buf, len(buf), ctypes.byref(n), None)
            return Inhaber.aus_bytes(buf.raw[:n.value]), 0
        finally:
            _k32.CloseHandle(h)

    def _verwaiste_entfernen_win(p: Path) -> bool:
        """Sperrdatei löschen, falls sie niemand geöffnet hält (exklusiv öffnen gelingt nur dann)."""
        h, _ = _create(p, DELETE, 0, OPEN_EXISTING, DELETE_ON_CLOSE)
        if h is None:
            return False
        _k32.CloseHandle(h)
        return True


def _halter_lebt_posix(p: Path) -> bool:
    import fcntl
    try:
        fd = os.open(p, os.O_RDONLY)
    except FileNotFoundError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(fd)
    return False


def lesen(path) -> Inhaber | None:
    """Inhaber einer lebenden Sperre auf path, sonst None."""
    p = sperrdatei(path)
    if WINDOWS:
        for _ in range(20):
            inh, err = _lesen_win(p)
            if inh is not None:
                if _verwaiste_entfernen_win(p):      # niemand hält sie: verwaist
                    return None
                return inh
            if err in (E_NOT_FOUND, E_PATH):
                return None
            if err in (E_DENIED, E_PENDING):        # wird gerade gelöscht
                time.sleep(0.05)
                continue
            return None
        return None
    if not p.exists() or not _halter_lebt_posix(p):
        return None
    try:
        return Inhaber.aus_bytes(p.read_bytes())
    except OSError:
        return None


class Sperre:
    """Sperre auf eine Projektdatei. sperren() wirft Gesperrt, wenn ein anderes Programm sie hält."""

    def __init__(self, path):
        self.path = Path(path)
        self.datei = sperrdatei(path)
        self._h = None          # Windows-Handle bzw. Dateideskriptor

    @property
    def aktiv(self) -> bool:
        return self._h is not None

    def sperren(self) -> Sperre:
        if self.aktiv:
            return self
        data = json.dumps(asdict(Inhaber.ich()), ensure_ascii=False, indent=1).encode("utf-8")
        if WINDOWS:
            self._sperren_win(data)
        else:
            self._sperren_posix(data)
        return self

    def _sperren_win(self, data: bytes) -> None:
        for _ in range(20):
            h, err = _create(self.datei, GENERIC_WRITE | DELETE, SHARE_READ, CREATE_NEW, HIDDEN | DELETE_ON_CLOSE)
            if h is not None:
                n = wintypes.DWORD()
                _k32.WriteFile(h, data, len(data), ctypes.byref(n), None)
                self._h = h
                return
            if err == E_EXISTS:
                inh = lesen(self.path)              # entfernt eine verwaiste Sperrdatei
                if inh is not None:
                    raise Gesperrt(inh)
                continue
            if err in (E_DENIED, E_PENDING, E_SHARING):
                time.sleep(0.05)
                continue
            raise OSError(err, f"Sperrdatei {self.datei} nicht anlegbar")
        inh = lesen(self.path)
        raise Gesperrt(inh or Inhaber())

    def _sperren_posix(self, data: bytes) -> None:
        import fcntl
        fd = os.open(self.datei, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            inh = lesen(self.path)
            raise Gesperrt(inh or Inhaber()) from None
        os.ftruncate(fd, 0)
        os.write(fd, data)
        self._h = fd

    def freigeben(self) -> None:
        if self._h is None:
            return
        if WINDOWS:
            _k32.CloseHandle(self._h)              # Windows löscht die Datei
        else:
            try:
                self.datei.unlink()
            except OSError:
                pass
            os.close(self._h)
        self._h = None

    def __enter__(self):
        return self.sperren()

    def __exit__(self, *exc):
        self.freigeben()
