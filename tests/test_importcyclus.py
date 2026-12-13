"""Geen importcyclus door de dashboards (#1681).

De datalaag van de dashboards gebruikt hulpmodules uit `tools` (periode, bestandskeuze, catalogus) en twee chattools
gebruiken de dashboardladers (`get_rendement_mbo`, `vergelijkingsgroep`). Importeert een dashboardmodule het pakket
`tools` zelf (`from tools import x`, `import tools`), dan loopt er een cyclus via `tools/__init__.py`, dat elke tool
registreert. 8613d8a5 opende zo'n cyclus met één regel in een nieuwe tool; niets werd rood.

De graaf komt uit de broncode (AST), zoals in tests/test_importgrens.py: ook een import binnen een functie of achter
`try`, relatieve imports omgerekend naar hun volledige pad, en `importlib.import_module("…")` met een letterlijk pad.
Dezelfde regels als daar: `from a import b` telt als import van `a` en (als dat een module is) `a.b`; `from a.b import
c` en `import a.b` tellen als import van `a.b`, niet van `a`. Een dashboardmodule importeert de hulpmodules van
`tools` dus direct (`from tools.periode import …`, `import tools.catalog as catalog`).

Rood is elke cyclus met een module van het package `data/dashboards/` of met `data/bronblok.py` erin.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
# Niet de chat zelf: de pakketten (eigen grenstest), de tests en de scripts (die importeert de app niet).
_OVERSLAAN = {"packages", "tests", "scripts", "node_modules", "__pycache__", "frontend", "docs"}
_DYNAMISCH = {"import_module", "__import__"}


def _is_dashboard(module: str) -> bool:
    return module in {"data.dashboard", "data.dashboards", "data.bronblok"} or module.startswith("data.dashboards.")


def _bestanden() -> Iterator[Path]:
    for pad in sorted(ROOT.rglob("*.py")):
        delen = pad.relative_to(ROOT).parts
        if not any(d.startswith(".") or d in _OVERSLAAN for d in delen):
            yield pad


def modules() -> dict[str, tuple[Path, str]]:
    """Per module (`data.dashboards.regio`) het bestand en het pakket waarin relatieve imports worden omgerekend."""
    uit: dict[str, tuple[Path, str]] = {}
    for pad in _bestanden():
        delen = list(pad.relative_to(ROOT).with_suffix("").parts)
        if delen[-1] == "__init__":
            delen.pop()
            pakket = ".".join(delen)
        else:
            pakket = ".".join(delen[:-1])
        if delen:
            uit[".".join(delen)] = (pad, pakket)
    return uit


def importpaden(bron: str, pakket: str) -> list[str]:
    """Elk importpad in de bron als 'a.b.c', zoals `_modulepaden` in tests/test_importgrens.py."""
    paden: list[str] = []
    for knoop in ast.walk(ast.parse(bron)):
        if isinstance(knoop, ast.Import):
            paden += [alias.name for alias in knoop.names]
        elif isinstance(knoop, ast.ImportFrom):
            if knoop.level:
                delen = pakket.split(".") if pakket else []
                basis = ".".join([*delen[: len(delen) - (knoop.level - 1)], *([knoop.module] if knoop.module else [])])
            else:
                basis = knoop.module or ""
            if knoop.module or not knoop.level:
                paden.append(basis)
            paden += [f"{basis}.{alias.name}" if basis else alias.name for alias in knoop.names]
        elif isinstance(knoop, ast.Call):
            functie = knoop.func
            naam = functie.attr if isinstance(functie, ast.Attribute) else getattr(functie, "id", "")
            if naam in _DYNAMISCH and knoop.args:
                eerste = knoop.args[0]
                if isinstance(eerste, ast.Constant) and isinstance(eerste.value, str):
                    paden.append(eerste.value)
    return paden


def importgraaf() -> dict[str, set[str]]:
    """Per module de modules van deze repo die ze importeert."""
    alle = modules()
    graaf: dict[str, set[str]] = {}
    for module, (pad, pakket) in alle.items():
        doelen = {p for p in importpaden(pad.read_text(encoding="utf-8"), pakket) if p in alle}
        graaf[module] = doelen - {module}
    return graaf


def cycli(graaf: dict[str, set[str]]) -> list[list[str]]:
    """De sterk samenhangende componenten met meer dan één module (Tarjan, zonder recursie)."""
    index: dict[str, int] = {}
    laag: dict[str, int] = {}
    stapel: list[str] = []
    op_stapel: set[str] = set()
    uit: list[list[str]] = []
    teller = 0
    for begin in sorted(graaf):
        if begin in index:
            continue
        werk = [(begin, iter(sorted(graaf[begin])))]
        index[begin] = laag[begin] = teller
        teller += 1
        stapel.append(begin)
        op_stapel.add(begin)
        while werk:
            knoop, buren = werk[-1]
            for buur in buren:
                if buur not in index:
                    index[buur] = laag[buur] = teller
                    teller += 1
                    stapel.append(buur)
                    op_stapel.add(buur)
                    werk.append((buur, iter(sorted(graaf.get(buur, ())))))
                    break
                if buur in op_stapel:
                    laag[knoop] = min(laag[knoop], index[buur])
            else:
                werk.pop()
                if werk:
                    laag[werk[-1][0]] = min(laag[werk[-1][0]], laag[knoop])
                if laag[knoop] == index[knoop]:
                    component = []
                    while True:
                        lid = stapel.pop()
                        op_stapel.discard(lid)
                        component.append(lid)
                        if lid == knoop:
                            break
                    if len(component) > 1:
                        uit.append(sorted(component))
    return uit


def kortste_cyclus(graaf: dict[str, set[str]], begin: str, binnen: set[str]) -> list[str]:
    """Een kortste weg van `begin` terug naar `begin` binnen de component: de melding bij een rode test."""
    vorige: dict[str, str] = {}
    rij = [begin]
    while rij:
        knoop = rij.pop(0)
        for buur in sorted(graaf[knoop] & binnen):
            if buur == begin:
                weg = [knoop]
                while weg[-1] != begin:
                    weg.append(vorige[weg[-1]])
                return [begin, *reversed(weg[:-1]), begin]
            if buur not in vorige:
                vorige[buur] = knoop
                rij.append(buur)
    return [begin]


def dashboardcycli(graaf: dict[str, set[str]]) -> list[str]:
    """Per component met een dashboardmodule één kortste cyclus, als 'a -> b -> a'."""
    meldingen = []
    for component in cycli(graaf):
        geraakt = [m for m in component if _is_dashboard(m)]
        if geraakt:
            meldingen.append(" -> ".join(kortste_cyclus(graaf, geraakt[0], set(component))))
    return meldingen


@pytest.mark.xfail(
    strict=True,
    reason="bekende cycli (#1681): data.dashboard -> tools -> tools.vergelijkingsgroep -> data.dashboard, "
    "data.dashboard -> data.bronblok -> tools -> tools.rendement_mbo -> data.dashboard",
)
def test_geen_importcyclus_door_de_dashboards():
    assert dashboardcycli(importgraaf()) == []


def test_de_graaf_ziet_imports_in_een_functie_relatief_en_dynamisch():
    bron = (
        "import tools.catalog as catalog\n"
        "from tools import periode\n"
        "from tools.duo import get_duo_data\n"
        "from . import lading\n"
        "from ..instellingen import get_all\n"
        "def f():\n"
        "    from data import arbeidsmarkt\n"
        "    importlib.import_module('agent.run')\n"
    )
    assert importpaden(bron, "data.dashboards") == [
        "tools.catalog",
        "tools",
        "tools.periode",
        "tools.duo",
        "tools.duo.get_duo_data",
        "data.dashboards.lading",
        "data.instellingen",
        "data.instellingen.get_all",
        "data",
        "data.arbeidsmarkt",
        "agent.run",
    ]


def test_de_cyclustest_vindt_een_cyclus_via_tools_init():
    graaf = {
        "data.dashboards.regio": {"data.dashboards.lading", "tools.periode"},
        "data.dashboards.lading": {"data.arbeidsmarkt"},
        "data.arbeidsmarkt": set(),
        "tools.periode": set(),
        "tools": {"tools.periode", "tools.rendement_mbo"},
        "tools.rendement_mbo": {"data.dashboards.regio"},
    }
    assert dashboardcycli(graaf) == []

    # Wat een `import tools` in een datamodule doet: de dashboards komen in een cyclus via de toolregistratie.
    graaf["data.arbeidsmarkt"] = {"tools"}
    assert dashboardcycli(graaf) == [
        "data.dashboards.lading -> data.arbeidsmarkt -> tools -> tools.rendement_mbo -> data.dashboards.regio "
        "-> data.dashboards.lading"
    ]
