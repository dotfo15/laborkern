"""Übersetzungen: jeder in laborkern verwendete Slug steht in allen Sprachen, mit denselben Platzhaltern."""
from __future__ import annotations

import ast
import re
import string
from pathlib import Path

import pytest

from laborkern import i18n
from laborkern.sprachen import de, en

ROOT = Path(__file__).resolve().parent.parent
MARKER = {"tr", "N_", "T"}
SLUG = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")
KATALOGE = {"de": de.TEXTE, "en": en.TEXTE}


def markierte_slugs():
    out = []
    for f in sorted(ROOT.glob("laborkern/**/*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)):
                name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", None)
                if name in MARKER:
                    out.append((f"{f.relative_to(ROOT)}:{node.lineno}", node.args[0].value))
    return out


def platzhalter(s):
    return sorted(name for _, name, _, _ in string.Formatter().parse(s) if name)


def test_markierte_texte_sind_slugs():
    falsch = [f"{wo}: {s!r}" for wo, s in markierte_slugs() if not SLUG.match(s)]
    assert not falsch, "kein Slug (bereich.text):\n" + "\n".join(falsch)


@pytest.mark.parametrize("code", list(i18n.SPRACHEN))
def test_alle_slugs_uebersetzt(code):
    fehlt = sorted({f"{wo}: {s}" for wo, s in markierte_slugs() if s not in KATALOGE[code]})
    assert not fehlt, f"fehlt in {code}:\n" + "\n".join(fehlt)


def test_gleiche_slugs_und_platzhalter():
    assert set(de.TEXTE) == set(en.TEXTE)
    falsch = [s for s in de.TEXTE if platzhalter(de.TEXTE[s]) != platzhalter(en.TEXTE[s])]
    assert not falsch, falsch


def test_keine_unbenutzten_slugs():
    benutzt = {s for _, s in markierte_slugs()}
    assert not sorted(set(de.TEXTE) - benutzt)


def test_kein_programmname_in_texten():
    """Texte von laborkern nennen das Programm über {name}, nie fest."""
    falsch = [s for k in KATALOGE.values() for s, t in k.items() if "Kornverteilung" in t]
    assert not falsch, falsch
