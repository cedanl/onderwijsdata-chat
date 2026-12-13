"""De volledige payload van elke dashboardlader, vastgelegd op de bevroren fixtures (#1681).

Een karakterisering vóór het opsplitsen van data/dashboard.py: de refactor verplaatst code en verandert geen payload.
Per lader en instelling (hbo, wo, mbo, een mbo-instelling met twee codes en een onbekende naam) staat de payload in
`tests/fixtures/dashboard_snapshots/`, met gesorteerde sleutels. Een sleutel houdt zijn type (`2024` is een int,
`'2024'` een str) en een waarde die geen JSON is zijn repr, zodat ook een stille typewissel opvalt.

Een wijziging in een payload is hier rood. Is ze bedoeld (een feat of fix, nooit een refactor), schrijf de snapshots
dan opnieuw met `SNAPSHOTS_BIJWERKEN=1 pytest tests/test_dashboard_snapshots.py` en laat de diff in de MR zien.
"""

from __future__ import annotations

import dataclasses
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from onderwijsbronnen import skdb, unl
from onderwijsbronnen.duo import financien as duo_financien
from onderwijsbronnen.skdb import proefbestand as skdb_proefbestand
from onderwijsbronnen.unl import proefbestand as unl_proefbestand

from core import actualiteit, config
from data import instellingen
from data.dashboards import arbeidsmarktmatch, nationaal, regio, rendement, vergelijkingsgroep
from data.dashboards import financien as dashboard_financien
from data.dashboards import opleidingen as dashboard_opleidingen
from data.dashboards import personeel as dashboard_personeel
from tests import test_financien
from tools import financien as financien_tool
from tools import fusies, studiekeuze, wo_personeel

MAP = Path(__file__).resolve().parent / "fixtures" / "dashboard_snapshots"
BIJWERKEN = os.environ.get("SNAPSHOTS_BIJWERKEN") == "1"
_NU = datetime(2026, 11, 5, 9, 30, tzinfo=UTC)

# hbo, wo, mbo, mbo met twee instellingscodes (Curio, #923) en een naam die het register niet kent.
INSTELLINGEN = {
    "hu": "Hogeschool Utrecht",
    "uu": "Universiteit Utrecht",
    "mondriaan": "ROC Mondriaan",
    "curio": "Curio",
    "onbekend": "Hogeschool Nergenshuizen",
}
# Lader -> de module waarin hij staat (#1681: tot dan alle vijf in data/dashboard.py).
LADERS = {
    "load_dashboard_regio": regio,
    "load_dashboard_nationaal": nationaal,
    "load_dashboard_rendement": rendement,
    "load_cohortrendement": rendement,
    "load_dashboard_arbeidsmarktmatch": arbeidsmarktmatch,
}


def _vorm(waarde):
    """JSON-klaar met het type van elke sleutel erin; tuples als lijst, de rest als repr."""
    if isinstance(waarde, dict):
        return {repr(k): _vorm(v) for k, v in waarde.items()}
    if isinstance(waarde, list | tuple):
        return [_vorm(v) for v in waarde]
    if waarde is None or isinstance(waarde, bool | str) or type(waarde) in (int, float):
        return waarde
    return repr(waarde)


def _tekst(payload) -> str:
    return json.dumps(_vorm(payload), sort_keys=True, indent=1, ensure_ascii=False) + "\n"


def _vergelijk(naam: str, payload) -> None:
    pad = MAP / f"{naam}.json"
    tekst = _tekst(payload)
    if BIJWERKEN:
        MAP.mkdir(parents=True, exist_ok=True)
        pad.write_text(tekst, encoding="utf-8")
    assert pad.is_file(), f"geen snapshot {pad.name}: maak hem met SNAPSHOTS_BIJWERKEN=1"
    assert tekst == pad.read_text(encoding="utf-8"), f"de payload van {naam} wijkt af van {pad.name}"


@pytest.fixture
def bevroren(duo_fixtures, arbeidsmarkt_fixtures, monkeypatch):
    """De DUO-, ROA-, UWV- en CBS-fixtures met een vaste klok, en per DUO-bestand een versie (#717) zoals riodata die
    in df.attrs zet, zodat het bronblok ook editie en peilmoment vastlegt."""
    from onderwijsbronnen import duo

    fixtures = duo.load

    def load(dataset_id, resource=0, **kwargs):
        df = fixtures(dataset_id, resource, **kwargs)
        df.attrs["bron"] = {
            "dataset_id": dataset_id,
            "resource_id": f"{dataset_id}-r{resource}",
            "last_modified": "2026-04-08T03:04:43.123456",
            "md5": "0" * 32,
        }
        return df

    monkeypatch.setattr(duo, "load", load)
    monkeypatch.setattr(actualiteit, "nu", lambda: _NU)


@pytest.mark.usefixtures("bevroren")
@pytest.mark.parametrize("lader", LADERS)
@pytest.mark.parametrize("instelling", INSTELLINGEN)
def test_de_payload_van_de_dashboardlader_is_gelijk_aan_de_snapshot(lader, instelling):
    _vergelijk(f"{lader}-{instelling}", getattr(LADERS[lader], lader)(INSTELLINGEN[instelling]))


@pytest.mark.usefixtures("bevroren")
@pytest.mark.parametrize("instelling", INSTELLINGEN)
def test_de_vergelijkingsgroep_is_gelijk_aan_de_snapshot(instelling):
    _vergelijk(f"vergelijkingsgroep-{instelling}", vergelijkingsgroep.vergelijkingsgroep(INSTELLINGEN[instelling]))


@pytest.mark.usefixtures("bevroren")
def test_een_eigen_vergelijkingsgroep_is_gelijk_aan_de_snapshot():
    groep = ("Universiteit van Amsterdam", "21PL", "Onbekende Universiteit", "Hogeschool Utrecht")
    _vergelijk("vergelijkingsgroep-uu-eigen", vergelijkingsgroep.vergelijkingsgroep("Universiteit Utrecht", groep))


# ── De dashboards op een eigen bron: financiën, personeel en opleidingen ──

_FINANCIEN_REGISTER = {
    **test_financien._PROFIELEN,
    "hogeschool dun": {"naam": "Hogeschool Dun", "sector": "hbo", "instellingscode": "30DN"},
}
_PERSONEEL_REGISTER = {
    "universiteit utrecht": {"naam": "Universiteit Utrecht", "sector": "wo", "instellingscode": "21PD"},
    "hogeschool utrecht": {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"},
}
_OPLEIDINGEN_REGISTER = {
    "hogeschool utrecht": {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"},
    "universiteit utrecht": {"naam": "Universiteit Utrecht", "sector": "wo", "instellingscode": "21PD"},
    "roc midden nederland": {"naam": "ROC Midden Nederland", "sector": "mbo", "instellingscode": "25PZ"},
}


def _profiel(register: dict):
    return lambda naam: register.get(" ".join(str(naam).split()).lower())


@pytest.fixture
def financienbron(monkeypatch):
    monkeypatch.setattr(instellingen, "instellingsprofiel", _profiel(_FINANCIEN_REGISTER))
    monkeypatch.setattr(instellingen, "get_all", lambda: list(_FINANCIEN_REGISTER.values()))
    monkeypatch.setattr(
        financien_tool, "bestuur_van", lambda code: {**test_financien._BESTUUR, "30DN": 30000}.get(code)
    )
    monkeypatch.setattr(duo_financien, "laad", lambda haler: test_financien._DATA)
    monkeypatch.setattr(fusies, "_voorgangers", lambda code, sinds: ())
    monkeypatch.setattr(actualiteit, "nu", lambda: _NU)
    financien_tool._bron.cache_clear()
    yield
    financien_tool._bron.cache_clear()


@pytest.mark.usefixtures("financienbron")
@pytest.mark.parametrize(
    ("naam", "instelling"),
    [("mbo", "ROC Midden Nederland"), ("hbo-zonder-kengetal", "Hogeschool Dun"), ("onbekend", "Hogeschool Nergens")],
)
def test_het_financiendashboard_is_gelijk_aan_de_snapshot(naam, instelling):
    _vergelijk(f"load_dashboard_financien-{naam}", dashboard_financien.load_dashboard_financien(instelling))


@pytest.fixture
def personeelbron(monkeypatch):
    monkeypatch.setattr(unl, "haal_op", unl_proefbestand.standaard)
    monkeypatch.setattr(instellingen, "instellingsprofiel", _profiel(_PERSONEEL_REGISTER))
    monkeypatch.setattr(actualiteit, "nu", lambda: _NU)
    wo_personeel._wopi.cache_clear()
    yield
    wo_personeel._wopi.cache_clear()


@pytest.mark.usefixtures("personeelbron")
@pytest.mark.parametrize(
    ("naam", "instelling"), [("wo", "Universiteit Utrecht"), ("hbo", "Hogeschool Utrecht"), ("onbekend", "Nergens")]
)
def test_het_personeelsdashboard_is_gelijk_aan_de_snapshot(naam, instelling):
    _vergelijk(f"load_dashboard_personeel-{naam}", dashboard_personeel.load_dashboard_personeel(instelling))


def _proefexport():
    """De proefexport met een vast ophaalmoment: `herkomst` neemt anders de klok van nu."""
    inhoud, herkomst = skdb_proefbestand.standaard()
    return inhoud, dataclasses.replace(herkomst, opgehaald=_NU.isoformat(timespec="seconds"))


@pytest.fixture
def opleidingenbron(monkeypatch):
    monkeypatch.setattr(skdb, "haal_op", lambda *a, **k: _proefexport())
    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", "proefsleutel")
    profiel = _profiel(_OPLEIDINGEN_REGISTER)
    monkeypatch.setattr(instellingen, "instellingsprofiel", profiel)
    monkeypatch.setattr(instellingen, "resolve_alias", lambda naam: (profiel(naam) or {}).get("naam", naam))
    monkeypatch.setattr(
        instellingen,
        "get_all",
        lambda: [
            {"naam": p["naam"], "type": p["sector"], "instellingscode": p["instellingscode"]}
            for p in _OPLEIDINGEN_REGISTER.values()
        ],
    )
    monkeypatch.setattr(actualiteit, "nu", lambda: _NU)
    studiekeuze._export.cache_clear()
    yield
    studiekeuze._export.cache_clear()


@pytest.mark.usefixtures("opleidingenbron")
@pytest.mark.parametrize(
    ("naam", "instelling"),
    [("hbo", "Hogeschool Utrecht"), ("mbo", "ROC Midden Nederland"), ("tikfout", "Hogeschool Utrect")],
)
def test_het_opleidingendashboard_is_gelijk_aan_de_snapshot(naam, instelling):
    _vergelijk(f"load_dashboard_opleidingen-{naam}", dashboard_opleidingen.load_dashboard_opleidingen(instelling))
