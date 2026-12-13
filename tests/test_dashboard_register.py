"""De ene lijst van dashboards (data/dashboards/register.py, #1681): elk dashboard erin heeft een eindpunt en wordt
opgewarmd, en de caches van de laders staan er met naam in. Daarnaast: elke patch in de tests op een module van
data/dashboards raakt een naam die er bestaat.

Tot #1681 hielden routes/instellingen.py en core/dashboard_opwarmen.py elk een eigen lijst van zeven laders bij.
"""

from __future__ import annotations

import ast
import asyncio
import importlib
import pkgutil
from dataclasses import replace
from pathlib import Path

import pytest

import data.dashboards
from core import dashboard_opwarmen
from data.dashboards import register
from tests.lokaal import LokaleTestClient

NAMEN = ("regio", "nationaal", "rendement", "arbeidsmarktmatch", "financien", "personeel", "opleidingen")
REGELS = {"financien": "financien", "personeel": "wo_personeel", "opleidingen": "studiekeuze"}


@pytest.fixture
def alle_bronnen_aan(monkeypatch):
    from tools import beschikbaarheid

    for regel in REGELS.values():
        monkeypatch.setattr(beschikbaarheid, regel, lambda: True)


@pytest.fixture
def nepladers(monkeypatch):
    """Elke lader in de lijst nagebootst: (dashboard, instelling) per aanroep."""
    aanroepen: list[tuple[str, str]] = []

    def nep(naam: str):
        return lambda instelling: aanroepen.append((naam, instelling)) or {"gevonden": True, "dashboard": naam}

    monkeypatch.setattr(register, "DASHBOARDS", tuple(replace(d, lader=nep(d.naam)) for d in register.DASHBOARDS))
    return aanroepen


def test_de_lijst_noemt_elk_dashboard_een_keer_met_de_regel_van_zijn_bron():
    assert tuple(d.naam for d in register.DASHBOARDS) == NAMEN
    assert {d.naam: d.bron for d in register.DASHBOARDS if d.bron} == REGELS
    for d in register.DASHBOARDS:
        assert getattr(d.lader, "__name__", None) == f"load_dashboard_{d.naam}"
        assert register.dashboard(d.naam) is d


@pytest.mark.usefixtures("dashboards_aan", "alle_bronnen_aan")
def test_elk_dashboard_in_de_lijst_heeft_een_eindpunt_dat_zijn_lader_aanroept(monkeypatch, nepladers):
    import routes.instellingen
    import server
    from core import auth

    monkeypatch.setattr(auth, "AUTH_ENABLED", False)
    client = LokaleTestClient(server.app)
    paden = {
        getattr(r, "path", None)
        for r in routes.instellingen.router.routes
        if "GET" in (getattr(r, "methods", None) or ())
    }

    for d in register.DASHBOARDS:
        assert f"/api/dashboard/{d.naam}" in paden
        resp = client.get(f"/api/dashboard/{d.naam}", params={"instelling": "Hogeschool Utrecht"})
        assert resp.status_code == 200, d.naam
        assert resp.json() == {"gevonden": True, "dashboard": d.naam}
    assert nepladers == [(naam, "Hogeschool Utrecht") for naam in NAMEN]
    assert routes.instellingen.DASHBOARD_EINDPUNTEN == NAMEN


@pytest.mark.usefixtures("dashboards_aan")
@pytest.mark.parametrize(("naam", "regel"), list(REGELS.items()))
def test_een_dashboard_op_een_bron_die_uit_staat_heeft_geen_eindpunt_en_wordt_niet_opgewarmd(
    monkeypatch, nepladers, alle_bronnen_aan, naam, regel
):
    import server
    from core import auth
    from tools import beschikbaarheid

    monkeypatch.setattr(beschikbaarheid, regel, lambda: False)
    monkeypatch.setattr(auth, "AUTH_ENABLED", False)

    resp = LokaleTestClient(server.app).get(f"/api/dashboard/{naam}", params={"instelling": "Hogeschool Utrecht"})

    assert resp.status_code == 404
    assert nepladers == []
    assert naam not in [n for n, _ in dashboard_opwarmen._eindpunten()]


@pytest.mark.usefixtures("alle_bronnen_aan")
def test_elk_dashboard_in_de_lijst_wordt_opgewarmd_de_traagste_eerst(monkeypatch, nepladers):
    register_instellingen = [{"naam": "Avans Hogeschool", "type": "hbo", "provincie": "Noord-Brabant"}]
    monkeypatch.setattr(dashboard_opwarmen, "get_all_instellingen", lambda: register_instellingen)

    async def loop():
        async with dashboard_opwarmen.opwarming(True) as taak:
            assert taak is not None
            await asyncio.wait_for(asyncio.shield(taak), timeout=10)

    asyncio.run(loop())

    assert [n for n, _ in nepladers] == [
        "regio",
        "rendement",
        "financien",
        "nationaal",
        "arbeidsmarktmatch",
        "personeel",
        "opleidingen",
    ]
    assert {n for n, _ in nepladers} == set(NAMEN)


def test_elke_cache_van_de_dashboardladers_staat_in_de_lijst():
    """Een nieuwe lader met een cache buiten `duo_bronnen.CACHES` bleef anders tussen tests gevuld (tests/conftest.py
    leegt ze via `register.wis_caches`)."""
    gevonden = []
    for info in pkgutil.iter_modules(data.dashboards.__path__):
        module = importlib.import_module(f"data.dashboards.{info.name}")
        for naam, waarde in vars(module).items():
            if hasattr(waarde, "cache_clear") and getattr(waarde, "__module__", module.__name__) == module.__name__:
                gevonden.append((info.name, naam, waarde))
    assert gevonden, "geen enkele cache gevonden: de zoekregel klopt niet meer"
    ontbreekt = [f"{m}.{n}" for m, n, w in gevonden if not any(w is c for c in register.caches())]
    assert ontbreekt == []


# ── Patches op de dashboardmodules (#1681) ──
# Na de opsplitsing staat elke naam op één plek. Een patch op een naam die er niet (meer) is, moet falen, niet stil het
# verkeerde attribuut zetten: monkeypatch.setattr en patch.object doen dat standaard, zolang niemand `raising=False` of
# `create=True` meegeeft. Deze test leest de tests zelf en controleert elk doel.

_PATCHES = {"setattr", "delattr", "object"}


def _dashboardaliassen(boom: ast.Module) -> dict[str, str]:
    """Naam in het testbestand -> module van data/dashboards die eraan gebonden is (ook binnen een functie)."""
    uit: dict[str, str] = {}
    for knoop in ast.walk(boom):
        if isinstance(knoop, ast.ImportFrom) and knoop.module == "data.dashboards":
            uit |= {a.asname or a.name: f"data.dashboards.{a.name}" for a in knoop.names}
        elif isinstance(knoop, ast.ImportFrom) and knoop.module == "data" and not knoop.level:
            uit |= {a.asname or a.name: "data.dashboards" for a in knoop.names if a.name == "dashboards"}
        elif isinstance(knoop, ast.Import):
            uit |= {a.asname: a.name for a in knoop.names if a.asname and a.name.startswith("data.dashboards")}
    return uit


def _doel(knoop: ast.expr, aliassen: dict[str, str]) -> str | None:
    if isinstance(knoop, ast.Name):
        return aliassen.get(knoop.id)
    if isinstance(knoop, ast.Attribute) and (basis := _doel(knoop.value, aliassen)) == "data.dashboards":
        return f"{basis}.{knoop.attr}"
    return None


def patchdoelen() -> list[tuple[str, int, str, str, dict[str, str]]]:
    """(bestand, regel, module, attribuut, trefwoorden) van elke patch op een module van data/dashboards."""
    uit: list[tuple[str, int, str, str, dict[str, str]]] = []
    for pad in sorted(Path(__file__).parent.glob("test_*.py")):
        boom = ast.parse(pad.read_text(encoding="utf-8"))
        aliassen = _dashboardaliassen(boom)
        for knoop in ast.walk(boom):
            if not isinstance(knoop, ast.Call):
                continue
            functie = knoop.func
            naam = functie.attr if isinstance(functie, ast.Attribute) else getattr(functie, "id", "")
            woorden = {k.arg: ast.unparse(k.value) for k in knoop.keywords if k.arg}
            eerste = knoop.args[0] if knoop.args else None
            if isinstance(eerste, ast.Constant) and isinstance(eerste.value, str):
                pad_doel = eerste.value
                if pad_doel.startswith("data.dashboards.") and naam in {"setattr", "patch", "delattr"}:
                    module, _, attribuut = pad_doel.rpartition(".")
                    uit.append((pad.name, knoop.lineno, module, attribuut, woorden))
            elif (
                naam in _PATCHES
                and len(knoop.args) >= 2
                and isinstance(knoop.args[1], ast.Constant)
                and eerste is not None
                and (module := _doel(eerste, aliassen))
            ):
                uit.append((pad.name, knoop.lineno, module, str(knoop.args[1].value), woorden))
    return uit


def test_elk_patchdoel_op_een_dashboardmodule_bestaat_en_een_patch_faalt_op_een_onbekende_naam():
    doelen = patchdoelen()
    assert len(doelen) >= 30, "de zoekregel vindt de patches niet meer"
    ontbreekt = [
        f"{bestand}:{regel} {module}.{attribuut}"
        for bestand, regel, module, attribuut, _ in doelen
        if not hasattr(importlib.import_module(module), attribuut)
    ]
    assert ontbreekt == []
    stil = [
        f"{bestand}:{regel}"
        for bestand, regel, _, _, woorden in doelen
        if woorden.get("raising") == "False" or woorden.get("create") == "True"
    ]
    assert stil == []


def test_een_patch_op_een_verhuisde_naam_faalt(monkeypatch):
    from data.dashboards import benchmark

    oude_naam = "_omvang_per_code"  # heet nu omvang_per_code; als variabele, zodat de test hierboven hem niet leest
    with pytest.raises(AttributeError):
        monkeypatch.setattr(benchmark, oude_naam, lambda soort: {})
