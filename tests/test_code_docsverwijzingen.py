"""Elk docs-pad dat de code noemt bestaat (een logregel of commentaar mag niet naar een verwijderde pagina wijzen).

Deze test leest elk Python-bestand van de app (core/, routes/, tools/, agent/, data/, mcp_server.py, server.py), zoekt
`docs/....md` en laat elk pad falen dat niet onder de repo-root bestaat.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MAPPEN = ("core", "routes", "tools", "agent", "data")
LOSSE = ("mcp_server.py", "server.py")
DOCSPAD = re.compile(r"(?<![\w/])docs/[A-Za-z0-9_/.-]+\.md")


def _bestanden() -> list[Path]:
    paden = [p for map_ in MAPPEN for p in (ROOT / map_).rglob("*.py")]
    paden += [ROOT / naam for naam in LOSSE]
    return sorted(p for p in paden if p.is_file())


def ontbrekende_docspaden(tekst: str) -> list[str]:
    """De docs-paden in tekst die niet bestaan, zonder afsluitende zinspunt."""
    paden = {m.group().rstrip(".") for m in DOCSPAD.finditer(tekst)}
    return sorted(p for p in paden if not (ROOT / p).is_file())


def test_de_bestanden_worden_gevonden():
    namen = {p.relative_to(ROOT).as_posix() for p in _bestanden()}
    assert {"routes/mcp_http.py", "mcp_server.py", "server.py", "core/productnaam.py"} <= namen


def test_een_verwijderde_pagina_valt_op():
    assert ontbrekende_docspaden("zie docs/mcp.md.") == ["docs/mcp.md"]
    assert ontbrekende_docspaden("zie docs/configuratie/index.md.") == []


@pytest.mark.parametrize("pad", _bestanden(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_docsverwijzingen_bestaan(pad):
    ontbrekend = ontbrekende_docspaden(pad.read_text(encoding="utf-8"))
    assert not ontbrekend, f"{pad.relative_to(ROOT)} verwijst naar docs die niet bestaan: {ontbrekend}"
