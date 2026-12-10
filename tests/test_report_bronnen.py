"""Bronnen, definities en dataversie van een rapport volgen wat het rapport gebruikte (#738).

Een gebruiker zag bij twee grafieken uit CBS 83285NED ook CBS 83282NED en twee DUO-tabellen in het
blok Bronnen, de definities en de dataversie: die waren eerder in het gesprek opgevraagd, niet in het
rapport gebruikt.
"""

import asyncio
import json

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import pytest

from agent import report
from agent.loop import LoopResult, ToolCall
from agent.report_bronnen import gebruikte_datasets
from agent.report_vergelijken import BEGRIP
from tests.rapportfiguren import vaste_figuren
from tools import store
from tools.schemas import TOOL_COMPUTE_KPI, TOOL_CREATE_PLOT, TOOL_GET_CBS_DATA, TOOL_GET_DUO_DATA, TOOL_QUERY_DATA
from tools.store import KeyMeta

_GETOOND = "cbs:83285NED"
_OPGEVRAAGD = "cbs:83282NED"
_DUO = "duo:p01hoinges:3"
_TELDEFINITIE = "Een persoon telt één keer in het domein hoger onderwijs."

_ANTWOORD = json.dumps(
    {
        "onderzoeksvraag": "Hoe ontwikkelt het bachelorrendement in het wo zich?",
        "beantwoordt": ["Het bachelorrendement per startjaar"],
        "beantwoordt_niet": ["De oorzaken"],
        "visualisaties": [{"titel": "Bachelorrendement per startjaar", "toelichting": "Het rendement stijgt."}],
        "conclusie": "Het bachelorrendement stijgt over de startjaren.",
    }
)


@pytest.fixture
def sessie():
    store.put(
        _GETOOND, pd.DataFrame({"Startjaar": ["2018", "2019"], "Rendement": [41.0, 43.5]}), KeyMeta("cbs", "83285NED")
    )
    store.put(_OPGEVRAAGD, pd.DataFrame({"Startjaar": ["2018"], "Diploma": [12000]}), KeyMeta("cbs", "83282NED"))
    store.put(
        _DUO,
        pd.DataFrame({"INSTELLINGSNAAM": ["UU"], "AANTAL": [23456]}),
        KeyMeta("duo", "p01hoinges", resource=3, teldefinitie=_TELDEFINITIE),
    )
    laad = {
        _GETOOND: {"name": TOOL_GET_CBS_DATA, "arguments": {"dataset_id": "83285NED"}},
        _OPGEVRAAGD: {"name": TOOL_GET_CBS_DATA, "arguments": {"dataset_id": "83282NED"}},
        _DUO: {"name": TOOL_GET_DUO_DATA, "arguments": {"dataset_id": "p01hoinges", "resource": 3}},
    }
    return {
        "data_keys": list(laad),
        "data_provenance": laad,
        "turns": [{"question": "Hoe ontwikkelt het bachelorrendement in het wo zich?"}],
    }


_FIGUUR = pio.to_json(go.Figure(go.Scatter(x=[2018, 2019], y=[41.0, 43.5])))


def _plot(data_key: str) -> tuple[ToolCall, str, go.Figure]:
    """Een grafiekaanroep van het rapportmodel zelf: die heeft het geen tool voor (#993), dus ze telt niet."""
    args = {"data_key": data_key, "x": "Startjaar", "y": "Rendement", "chart_type": "line"}
    call = ToolCall(id="p", name=TOOL_CREATE_PLOT, arguments=json.dumps(args), args=args)
    return call, "Lijngrafiek 'Bachelorrendement' aangemaakt (2 datapunten).", go.Figure(go.Scatter(x=[1, 2], y=[1, 2]))


def _query(data_key: str, resultaat: dict) -> tuple[ToolCall, str, None]:
    args = {"data_key": data_key}
    call = ToolCall(id="q", name=TOOL_QUERY_DATA, arguments=json.dumps(args), args=args)
    return call, json.dumps(resultaat), None


def _rapport(sessie, monkeypatch, stappen, antwoord: str = _ANTWOORD, figuren: tuple[str, ...] = ()):
    """Het rapport met een nepmodel dat `stappen` zet, en per key in `figuren` een gekozen figuur uit het gesprek."""
    vaste_figuren(monkeypatch, *((_FIGUUR, key) for key in figuren))

    async def loop(messages, *, on_tool_result, **_):
        for stap in stappen:
            await on_tool_result(*stap)
        return LoopResult(text=antwoord)

    async def stil(_event):
        pass

    monkeypatch.setattr(report, "tool_loop", loop)
    return asyncio.run(report.generate(sessie, stil, figuren=tuple(f"f{i}" for i in range(len(figuren)))))


def _datasets_in(spec) -> set[str]:
    return {d["dataset"] for d in spec.manifest["data_as_of"]}


def test_een_bron_die_het_gesprek_opvroeg_maar_het_rapport_niet_gebruikte_staat_er_niet_in(sessie, monkeypatch):
    spec = _rapport(sessie, monkeypatch, [], figuren=(_GETOOND,))

    assert len(spec.bronnen) == 1 and "83285NED" in spec.bronnen[0]
    assert not any("83282NED" in b or "p01hoinges" in b for b in spec.bronnen)
    assert _datasets_in(spec) == {"83285NED"}
    assert spec.definities == []


def test_de_definitie_en_dataversie_van_een_gebruikte_bron_blijven(sessie, monkeypatch):
    spec = _rapport(sessie, monkeypatch, [_query(_DUO, {"data_key": _DUO, "rijen": []})], figuren=(_GETOOND,))

    assert any("p01hoinges" in b for b in spec.bronnen)
    assert not any("83282NED" in b for b in spec.bronnen)
    assert _datasets_in(spec) == {"83285NED", "p01hoinges"}
    assert spec.definities[0] == {"begrip": "Telling (p01hoinges)", "definitie": _TELDEFINITIE}
    # Het blok over vergelijken met eigen cijfers (#736) volgt dezelfde gebruikte bronnen.
    assert [d["begrip"] for d in spec.definities[1:]] == [f"{BEGRIP} (p01hoinges)", BEGRIP]


def test_een_selectie_uit_het_rapport_telt_voor_haar_laadkey(sessie, monkeypatch):
    afgeleid = f"{_DUO}:ab12cd34"
    store.derive(_DUO, afgeleid, pd.DataFrame({"INSTELLINGSNAAM": ["UU"], "AANTAL": [23456]}))
    spec = _rapport(sessie, monkeypatch, [_query(afgeleid, {"data_key": afgeleid, "rijen": []})])

    assert [b for b in spec.bronnen if "p01hoinges" in b] and not [b for b in spec.bronnen if "NED" in b]
    assert _datasets_in(spec) == {"p01hoinges"}


def test_een_grafiek_die_niet_in_het_rapport_komt_telt_niet(sessie, monkeypatch):
    """Alleen de gekozen figuren komen in het rapport (#993); een grafiek die het model toch aanroept, valt weg."""
    spec = _rapport(sessie, monkeypatch, [_plot(_OPGEVRAAGD)], figuren=(_GETOOND,))

    assert len(spec.visualisaties) == 1
    assert _datasets_in(spec) == {"83285NED"}


def test_een_berekening_uit_het_gesprek_die_het_rapport_citeert_telt_mee(sessie, monkeypatch):
    kpi = {"waarde": 23456, "bron": {"data_key": _DUO}}
    sessie["rekenbewijs"] = [{"tool": TOOL_COMPUTE_KPI, "argumenten": {"data_key": _DUO}, "resultaat": json.dumps(kpi)}]
    geciteerd = json.dumps({**json.loads(_ANTWOORD), "conclusie": "De UU telt 23.456 ingeschrevenen."})

    assert _datasets_in(_rapport(sessie, monkeypatch, [], geciteerd, (_GETOOND,))) == {"83285NED", "p01hoinges"}
    assert _datasets_in(_rapport(sessie, monkeypatch, [], figuren=(_GETOOND,))) == {"83285NED"}


def test_zonder_herleidbare_key_blijven_de_datasets_van_het_gesprek():
    datasets = [{"data_key": _GETOOND}, {"data_key": _OPGEVRAAGD}]
    assert gebruikte_datasets(datasets, [None, "bestaat:niet"], [], "") == datasets


# #1481: een rapport over de instroom van één opleiding citeert alleen getallen onder 1.000.
_INSTROOM = "duo:instromende-mbo-studenten:0"
_INSTROOM_SEL = f"{_INSTROOM}:9f8e7d6c"


def _instroom_per_jaar(key: str = _INSTROOM_SEL) -> dict:
    """Een berekening uit het gesprek: de instroom per jaar van één opleiding, met de jaartallen ernaast."""
    rijen = [
        {"STUDIEJAAR": "2021", "AANTAL": 46},
        {"STUDIEJAAR": "2022", "AANTAL": 17},
        {"STUDIEJAAR": "2023", "AANTAL": 14},
        {"STUDIEJAAR": "2025", "AANTAL": 20},
    ]
    resultaat = json.dumps({"data_key": key, "totaal_rijen": 4, "rijen": rijen})
    return {"tool": TOOL_QUERY_DATA, "argumenten": {"data_key": _INSTROOM, "aggregate": {}}, "resultaat": resultaat}


def _ander(getal: int, key: str = "cbs:83282NED") -> dict:
    """Een berekening op een andere bron die toevallig hetzelfde kleine getal levert."""
    kpi = {"waarde": getal, "bron": {"data_key": key}}
    return {"tool": TOOL_COMPUTE_KPI, "argumenten": {"data_key": key}, "resultaat": json.dumps(kpi)}


_INSTROOMTEKST = "De instroom daalde van 46 in 2021 naar 20 in 2025, met 17 en 14 ertussen."
_DATASETS = [{"data_key": _GETOOND}, {"data_key": _OPGEVRAAGD}, {"data_key": _INSTROOM}]


def test_een_berekening_waaruit_het_rapport_alleen_kleine_getallen_citeert_telt_mee():
    gebruikt = gebruikte_datasets(_DATASETS, [_GETOOND], [_instroom_per_jaar()], _INSTROOMTEKST)

    assert [ds["data_key"] for ds in gebruikt] == [_GETOOND, _INSTROOM]


def test_een_berekening_waaruit_het_rapport_niets_citeert_telt_niet_ook_niet_om_een_jaartal():
    tekst = "In 2021 en 2025 bleef de instroom gelijk."

    assert gebruikte_datasets(_DATASETS, [_GETOOND], [_instroom_per_jaar()], tekst) == [{"data_key": _GETOOND}]


def test_een_getal_dat_ook_in_een_berekening_op_een_andere_bron_staat_telt_voor_geen_van_beide():
    berekeningen = [_instroom_per_jaar(), _ander(14)]

    assert gebruikte_datasets(_DATASETS, [_GETOOND], berekeningen, "Er waren er 14.") == [{"data_key": _GETOOND}]
    # Een getal dat alleen de instroom levert, wijst haar nog wel aan; het gedeelde getal de andere bron niet.
    assert [ds["data_key"] for ds in gebruikte_datasets(_DATASETS, [_GETOOND], berekeningen, "Eerst 46, dan 14.")] == [
        _GETOOND,
        _INSTROOM,
    ]


def test_de_cijfers_in_een_key_zijn_geen_citaat():
    """De resource (0) en de hash van de selectie (9, 8, 7, 6) staan in het resultaat, maar zijn geen getal eruit."""
    tekst = "Er zijn 9 opleidingen en 0 nieuwe."

    assert gebruikte_datasets(_DATASETS, [_GETOOND], [_instroom_per_jaar()], tekst) == [{"data_key": _GETOOND}]


def test_bronnen_en_dataversie_van_een_rapport_met_alleen_kleine_getallen(sessie, monkeypatch):
    store.put(
        _INSTROOM,
        pd.DataFrame({"STUDIEJAAR": ["2021", "2025"], "AANTAL": [46, 20]}),
        KeyMeta("duo", "instromende-mbo-studenten", resource=0),
    )
    store.derive(_INSTROOM, _INSTROOM_SEL, pd.DataFrame({"STUDIEJAAR": ["2021", "2025"], "AANTAL": [46, 20]}))
    sessie["data_keys"].append(_INSTROOM)
    sessie["data_provenance"][_INSTROOM] = {
        "name": TOOL_GET_DUO_DATA,
        "arguments": {"dataset_id": "instromende-mbo-studenten", "resource": 0},
    }
    sessie["rekenbewijs"] = [_instroom_per_jaar()]
    geciteerd = json.dumps({**json.loads(_ANTWOORD), "conclusie": _INSTROOMTEKST})

    spec = _rapport(sessie, monkeypatch, [], geciteerd, (_GETOOND,))

    assert _datasets_in(spec) == {"83285NED", "instromende-mbo-studenten"}
    assert [b for b in spec.bronnen if "instromende-mbo-studenten" in b]
    assert [b for b in spec.bronnen if "83285NED" in b]
    assert not [b for b in spec.bronnen if "83282NED" in b or "p01hoinges" in b]
