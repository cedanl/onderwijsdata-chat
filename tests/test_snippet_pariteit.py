"""Pariteit van app en snippet (#1682): de snippet geeft exact de tabel die de app in de store zet, per variant.

Voor de bronnen die hun eigen rekenstappen hebben (CBS-vacatures 83599NED, ontstane vacatures 85081NED, WOPI van UNL)
draait hier per variant de tool van de app en daarna de snippet die de app erbij maakt, op bevroren data en zonder
netwerk: de opnames van CBS (tests/cbs_83599ned.py, tests/cbs_85081ned.py) en het synthetische proefbestand van
`onderwijsbronnen.unl`. De vergelijking is exact (`pd.testing.assert_frame_equal`): waarden, kolommen, volgorde, dtypes
(`Int64`) en lege cellen (None, NA, NaN). Een afrondings- of dtypeverschil tussen app en snippet is een fout, geen
tolerantie.

Voor `compute_kpi` rekent de snippet elke maat van tools/kpi.py na, ook `max_drop` en `max_rise`, met en zonder
`sort_column`, `van` en `tot`: het getal van de snippet is de `raw` van de app.
"""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
import pytest
from onderwijsbronnen import unl
from onderwijsbronnen.unl import proefbestand

from data import instellingen
from tests import cbs_83599ned
from tools import kpi, snippet, store, wo_personeel
from tools.kpi import compute_kpi
from tools.schemas import TOOL_GET_ONTSTANE_VACATURES, TOOL_GET_VACATURES, TOOL_GET_WO_PERSONEEL
from tools.vacatures import get_ontstane_vacatures, get_vacatures


def _voer_uit(code: str | None) -> dict:
    assert code, "de app maakt bij deze uitkomst een snippet"
    ruimte: dict = {}
    exec(compile(code, "<snippet>", "exec"), ruimte)
    return ruimte


def _gelijk(tool: str, resultaat: str) -> tuple[str, pd.DataFrame]:
    """De snippet bij `resultaat` gedraaid: zijn `df` is exact de tabel van de app in de store."""
    uit = json.loads(resultaat)
    code = snippet.generate(tool, {}, resultaat)
    assert code is not None
    df = _voer_uit(code)["df"]
    pd.testing.assert_frame_equal(df, store.get(uit["data_key"]), check_exact=True)
    return code, df


# --- CBS 83599NED: openstaande vacatures -----------------------------------------------------------------------------


def _zonder_zorg_in_gelderland(bron: dict) -> None:
    """Een lege cel in het laatste kwartaal: geen gegevens, ook in het gemiddelde."""
    zorg = next(s["Key"] for s in bron["BedrijfstakkenBranchesSBI2008"] if s["Title"].startswith("Q "))
    laatste = bron["Perioden"][-1]["Key"]
    for r in bron["TypedDataSet"]:
        if r["RegioS"].strip() == "PV25" and r["BedrijfstakkenBranchesSBI2008"] == zorg and r["Perioden"] == laatste:
            r["OpenstaandeVacatures_1"] = None


@pytest.mark.parametrize("lege_cel", [False, True], ids=["volledig", "lege-cel"])
@pytest.mark.parametrize(
    "args",
    [
        {"provincie": "Nederland"},
        {"provincie": "Nederland", "sectie": "Q"},
        {"provincie": "Gelderland"},
        {"provincie": "Gelderland", "sectie": "Q"},
        {"provincie": "Gelderland", "sectie": "A-U"},
        {"provincie": "Fryslân", "sectie": "C"},
    ],
    ids=lambda a: ",".join(f"{k}={v}" for k, v in a.items()),
)
def test_vacatures(args, lege_cel, monkeypatch, cbs_vacatures):
    if lege_cel:
        cbs_83599ned.zet_klaar(monkeypatch, _zonder_zorg_in_gelderland)
    code, df = _gelijk(TOOL_GET_VACATURES, get_vacatures(**args))
    assert str(df["VACATURES"].dtype) == "Int64"
    if lege_cel and args == {"provincie": "Gelderland", "sectie": "Q"}:
        assert df["VACATURES"].isna().sum() == 2  # het laatste kwartaal en het gemiddelde: geen gegevens, geen 0
    assert "CC BY 4.0" in code


# --- CBS 85081NED: ontstane vacatures --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"niveau": "segment"},
        {"niveau": "klasse"},
        {"beroep": "08"},
        {"beroep": "08", "niveau": "klasse"},
        {"beroep": "072"},
        {"beroep": "072", "niveau": "klasse"},
        {"beroep": "013"},  # een segment zonder cijfers: leeg, nooit 0
    ],
    ids=lambda a: ",".join(f"{k}={v}" for k, v in a.items()) or "standaard",
)
def test_ontstane_vacatures(args, cbs_ontstane_vacatures):
    _, df = _gelijk(TOOL_GET_ONTSTANE_VACATURES, get_ontstane_vacatures(**args))
    assert str(df["ONTSTANE_VACATURES"].dtype) == "Int64"
    # Het totaal staat er altijd bij, met de niveaus van de gekozen beroepen.
    assert df["NIVEAU"].iloc[0] == "totaal"


def test_ontstane_vacatures_op_niveau_totaal_is_een_melding_zonder_snippet(cbs_ontstane_vacatures):
    melding = get_ontstane_vacatures(niveau="totaal")
    assert melding.startswith("Niveau 'totaal' is onbekend")
    assert not snippet.generate(TOOL_GET_ONTSTANE_VACATURES, {"niveau": "totaal"}, melding)


# --- WOPI (UNL) -------------------------------------------------------------------------------------------------------


@pytest.fixture
def proefbestand_zonder_register(monkeypatch):
    """Het proefbestand voor app en snippet; zonder register is een BRIN-code de instelling."""
    monkeypatch.setattr(unl, "haal_op", proefbestand.standaard)
    monkeypatch.setattr(unl.wopi, "haal_op", proefbestand.standaard)
    monkeypatch.setattr(instellingen, "instellingsprofiel", lambda naam: None)
    wo_personeel._wopi.cache_clear()
    yield
    wo_personeel._wopi.cache_clear()


_WOPI = [
    {"eenheid": eenheid, "uitsplitsing": uitsplitsing, "gezo": gezo, "reeks": reeks, "instelling": instelling}
    for eenheid, uitsplitsingen in wo_personeel.MOGELIJK.items()
    for uitsplitsing in uitsplitsingen
    for gezo in ("excl", "incl")
    for reeks in (False, True)
    for instelling in ("landelijk", "21PD")
]


@pytest.mark.usefixtures("proefbestand_zonder_register")
@pytest.mark.parametrize("args", _WOPI, ids=lambda a: "-".join(str(v) for v in a.values()))
def test_wo_personeel(args):
    resultaat = wo_personeel.get_wo_personeel(**args)
    _, df = _gelijk(TOOL_GET_WO_PERSONEEL, resultaat)
    assert list(df.columns[:3]) == ["instelling", "eenheid", "gezo"]
    assert len(df) == (1 if not args["reeks"] else len(json.loads(resultaat)["cijfers"]))


def test_wopi_dekt_elke_uitsplitsing_en_elke_groepskolom():
    gedekt = {a["uitsplitsing"] for a in _WOPI}
    assert gedekt == set(wo_personeel.UITSPLITSINGEN)
    assert set(wo_personeel.KOLOM) <= gedekt


# --- compute_kpi -----------------------------------------------------------------------------------------------------

_KPI_KEY = "duo:p02ho1ejrs:0"
# Eén rij per jaar, met een daling en een stijging van verschillende grootte: max_drop en max_rise zijn eenduidig.
_KPI_RUW = pd.DataFrame(
    {
        "JAAR": [2019, 2020, 2021, 2022, 2023, 2024, 2025],
        "INSTELLING": ["VU Amsterdam"] * 7,
        "EX": [8800, 9000, 8000, 8300, 9100, 8900, 9400],
    }
)
_BEREIKEN = [
    {},
    {"sort_column": "JAAR"},
    {"sort_column": "JAAR", "van": 2021},
    {"sort_column": "JAAR", "tot": 2023},
    {"sort_column": "JAAR", "van": 2020, "tot": 2024},
]
_ROOD_VOOR_DE_FIX = {"max_drop", "max_rise"}


@pytest.fixture
def kpi_reeks(monkeypatch):
    """Dezelfde reeks in de store en achter duo.load in de snippet."""
    import onderwijsbronnen.duo

    monkeypatch.setattr(onderwijsbronnen.duo, "load", lambda *a, **k: _KPI_RUW.copy())
    store.put(
        _KPI_KEY,
        _KPI_RUW.copy(),
        store.KeyMeta(
            bron="duo", dataset="p02ho1ejrs", laad=("get_duo_data", {"dataset_id": "p02ho1ejrs", "resource": 0})
        ),
    )


@pytest.mark.usefixtures("kpi_reeks")
@pytest.mark.parametrize("bereik", _BEREIKEN, ids=lambda b: ",".join(f"{k}={v}" for k, v in b.items()) or "alles")
@pytest.mark.parametrize(
    "metric",
    [
        pytest.param(
            m,
            marks=pytest.mark.xfail(
                m in _ROOD_VOOR_DE_FIX, strict=True, reason="#1682: de snippet kent max_drop en max_rise nog niet"
            ),
        )
        for m in sorted(kpi._ALLOWED_METRICS)
    ],
)
def test_compute_kpi(metric, bereik):
    args: dict[str, Any] = {"data_key": _KPI_KEY, "value_column": "EX", "metric": metric, **bereik}
    app = json.loads(compute_kpi(**args))
    assert "fout" not in app, app
    kpi_snippet = _voer_uit(snippet.generate("compute_kpi", args))["kpi"]
    assert kpi_snippet == pytest.approx(app["raw"])
