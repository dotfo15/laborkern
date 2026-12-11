"""Geheimnisse (z. B. einen GitHub-Token) verschlüsselt in der Einstellungsdatei ablegen.

Windows: DPAPI (CryptProtectData) für den angemeldeten Benutzer; nur dieser Benutzer kann den Text auf diesem
Rechner wieder lesen. Andere Systeme: kein Schlüsselspeicher, der Text wird nur kodiert (Präfix "klar:"),
die Einstellungsdatei liegt dort ohnehin nur im Benutzerordner.
"""
from __future__ import annotations

import base64
import sys

WINDOWS = sys.platform == "win32"
_ZWECK = "laborkern"

if WINDOWS:
    import ctypes
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _crypt.CryptProtectData.argtypes = [ctypes.POINTER(_Blob), wintypes.LPCWSTR, ctypes.POINTER(_Blob),
                                        wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(_Blob)]
    _crypt.CryptUnprotectData.argtypes = [ctypes.POINTER(_Blob), wintypes.LPVOID, ctypes.POINTER(_Blob),
                                          wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(_Blob)]
    _k32.LocalFree.argtypes = [wintypes.HLOCAL]
    _UI_FORBIDDEN = 0x1

    def _blob(data: bytes) -> _Blob:
        buf = ctypes.create_string_buffer(data, len(data))
        b = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        b._buf = buf                     # Puffer am Leben halten
        return b

    def _dpapi(data: bytes, schuetzen: bool) -> bytes:
        ein, aus, extra = _blob(data), _Blob(), _blob(_ZWECK.encode())
        if schuetzen:
            ok = _crypt.CryptProtectData(ctypes.byref(ein), None, ctypes.byref(extra), None, None,
                                         _UI_FORBIDDEN, ctypes.byref(aus))
        else:
            ok = _crypt.CryptUnprotectData(ctypes.byref(ein), None, ctypes.byref(extra), None, None,
                                           _UI_FORBIDDEN, ctypes.byref(aus))
        if not ok:
            raise OSError(ctypes.get_last_error(), "DPAPI")
        try:
            return ctypes.string_at(aus.pbData, aus.cbData)
        finally:
            _k32.LocalFree(ctypes.cast(aus.pbData, wintypes.HLOCAL))


def verbergen(text: str) -> str:
    """Text -> speicherbare Zeichenkette ("dpapi:..." unter Windows, sonst "klar:...")."""
    data = text.encode("utf-8")
    if WINDOWS:
        return "dpapi:" + base64.b64encode(_dpapi(data, True)).decode("ascii")
    return "klar:" + base64.b64encode(data).decode("ascii")


def lesen(gespeichert: str | None) -> str | None:
    """Gespeicherte Zeichenkette -> Text; None, wenn leer oder nicht lesbar (anderer Benutzer/Rechner)."""
    if not gespeichert or not isinstance(gespeichert, str) or ":" not in gespeichert:
        return None
    art, _, rest = gespeichert.partition(":")
    try:
        data = base64.b64decode(rest, validate=True)
        if art == "dpapi" and WINDOWS:
            data = _dpapi(data, False)
        elif art != "klar":
            return None
        return data.decode("utf-8") or None
    except (ValueError, OSError):
        return None
