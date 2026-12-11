"""Übersetzungen über Schlüssel (Slugs). Jeder Text hat einen englischen Slug „bereich.text“.

Die Texte kommen aus mehreren Katalogen: laborkern bringt die Texte seiner Bausteine mit
(laborkern/sprachen/<code>.py), jedes Programm meldet seine eigenen an:

    from laborkern.i18n import kataloge_anmelden
    def _lader(code):                       # ausdrücklich importieren, damit PyInstaller die Kataloge mitnimmt
        if code == "en":
            from .sprachen.en import TEXTE
        else:
            from .sprachen.de import TEXTE
        return TEXTE
    kataloge_anmelden(_lader)

Später angemeldete Kataloge gehen vor (ein Programm kann Texte von laborkern ersetzen).

    tr("common.curve_n", n=3)           -> "Kurve 3" / "Curve 3"   (aktuelle Sprache)
    tr("common.mixture", lang="en")     -> feste Sprache
    N_("curveform.linear_polyline")     -> markiert einen Slug, gibt ihn unverändert zurück (für Tabellen)
    with use("en"): ...                 -> Sprache für einen Block (z. B. Formblatt in der Sprache des Projekts)

Fehlt ein Slug in einer Sprache, gilt der deutsche Text, fehlt er ganz, der Slug.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Callable

SPRACHEN = {"de": "Deutsch", "en": "English"}
STANDARD = "de"

_aktuell: ContextVar[str] = ContextVar("sprache", default=STANDARD)
_kataloge: dict[str, dict[str, str]] = {}


def _eigene(code: str) -> dict[str, str]:
    if code == "en":
        from .sprachen.en import TEXTE
    else:
        from .sprachen.de import TEXTE
    return TEXTE


_lader: list[Callable[[str], dict[str, str]]] = [_eigene]


def kataloge_anmelden(lader: Callable[[str], dict[str, str]]) -> None:
    """Katalog eines Programms anmelden: lader(code) -> {Slug: Text}. Zweimal derselbe Lader zählt einmal."""
    if lader not in _lader:
        _lader.append(lader)
        _kataloge.clear()


def sprache_ok(code) -> str:
    return code if code in SPRACHEN else STANDARD


def current() -> str:
    return _aktuell.get()


def set_lang(code: str) -> None:
    _aktuell.set(sprache_ok(code))


@contextmanager
def use(code: str | None):
    token = _aktuell.set(sprache_ok(code))
    try:
        yield
    finally:
        _aktuell.reset(token)


def katalog(code: str) -> dict[str, str]:
    """Alle Texte einer Sprache (laborkern und angemeldete Programme; beim ersten Gebrauch geladen)."""
    code = sprache_ok(code)
    if code not in _kataloge:
        texte: dict[str, str] = {}
        for lader in _lader:
            texte.update(lader(code))
        _kataloge[code] = texte
    return _kataloge[code]


def tr(slug: str, /, lang: str | None = None, **kw) -> str:
    code = sprache_ok(lang) if lang else current()
    out = katalog(code).get(slug)
    if out is None:
        out = katalog(STANDARD).get(slug, slug)
    return out.format(**kw) if kw else out


def N_(slug: str) -> str:
    return slug


def dezimal() -> str:
    """Dezimalzeichen der aktuellen Sprache."""
    return "," if current() == "de" else "."
