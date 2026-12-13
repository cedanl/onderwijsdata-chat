"""Geen importcyclus door de dashboards (#1681).

De datalaag van de dashboards gebruikt hulpmodules uit `tools` (periode, bestandskeuze, catalogus) en twee chattools
gebruiken de dashboardladers (`get_rendement_mbo`, `vergelijkingsgroep`). `tools/__init__.py` registreert elke tool;
8613d8a5 opende met één import bovenaan een nieuwe tool een cyclus via dat bestand, en niets werd rood. Twee tests:

1. De graaf uit de broncode (AST), zoals in tests/test_importgrens.py: ook een import binnen een functie of achter
   `try`, relatieve imports omgerekend naar hun volledige pad, en `importlib.import_module("…")` met een letterlijk
   pad. Dezelfde regels als daar: `from a import b` telt als import van `a` en (als dat een module is) `a.b`;
   `from a.b import c` en `import a.b` tellen als import van `a.b`, niet van `a`. Rood is elke cyclus met een module
   van `data/dashboards/` of `data/bronblok.py` erin. Zo importeert een dashboardmodule nooit het pakket `tools` zelf,
   alleen de hulpmodules (`import tools.catalog as catalog`).
2. Python voert bij `import tools.periode` toch `tools/__init__.py` uit, en dat laadt elke tool. Laadt een tool de
   dashboards bovenaan haar module, dan loopt een dashboardmodule die als eerste geladen wordt (een test, een script)
   via die tool terug in een half geladen module. Daarom laadt de tweede test een dashboardmodule als eerste import in
   een eigen interpreter; de twee tools laden de dashboards pas bij aanroep.
"""

from __future__ import annotations

import ast
import subprocess
import sys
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
    """De Python-bestanden van de chat; verborgen mappen (.venv, .git) en _OVERSLAAN niet eens doorlopen."""
    for pad in sorted(ROOT.iterdir()):
        if pad.name.startswith(".") or pad.name in _OVERSLAAN:
            continue
        if pad.suffix == ".py":
            yield pad
        elif pad.is_dir():
            yield from (p for p in sorted(pad.rglob("*.py")) if "__pycache__" not in p.parts)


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


def test_geen_importcyclus_door_de_dashboards():
    assert dashboardcycli(importgraaf()) == []


def _eerste_import(module: str) -> str | None:
    """De laatste regel van de fout als `module` in een verse interpreter de eerste import is, anders None."""
    uit = subprocess.run(
        [sys.executable, "-c", f"import {module}"], cwd=ROOT, capture_output=True, text=True, timeout=120, check=False
    )
    return None if uit.returncode == 0 else (uit.stderr.strip().splitlines() or ["?"])[-1]


# Elke dashboardmodule gebruikt `lading` bij het laden en `lading` importeert als eerste een hulpmodule van tools: laadt
# een tool de dashboards bovenaan, dan faalt `lading` als eerste import. duo_bronnen en het bronblok importeren tools
# langs een eigen weg. Een verse interpreter kost een paar seconden, dus alleen deze drie.
EERSTE_IMPORTS = ("data.dashboards.lading", "data.dashboards.duo_bronnen", "data.bronblok")


@pytest.mark.parametrize("module", EERSTE_IMPORTS)
def test_een_dashboardmodule_laadt_als_eerste_import(module):
    assert module in modules()
    assert _eerste_import(module) is None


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
