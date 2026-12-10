"""Een tabel uit het chatantwoord mag mee naar het rapport, als de gebruiker het kiest (#1535, besluit 09-12-2026).

Vaste casus (persona-audit 09-12, p6-B4): het chatantwoord van een bestuurder had een tabel "Ontwikkeling" van vijf
rijen, en het rapport had haar niet. Nu staat per beurt elke tabel in de checklist; een gekozen tabel komt in het rapport
zoals in de chat, maar alleen als elke cel de controles van het rapport doorstaat. De tekst komt van de server, nooit van
de client. Het gesprek hieronder heeft:
1. de ingeschrevenen per jaar (key `_UU`), met de tabel "Ontwikkeling";
2. een tweede vraag met twee tabellen (key `_CBS`);
3. een vraag zonder tabel in het antwoord (key `_VROUW`).
"""

import asyncio
import json

import pandas as pd
import pytest

from agent import beurtbewijs, rapportselectie, rapportvorm, report
from agent.loop import LoopResult
from agent.rapportselectie import (
    MAX_TABELLEN,
    TE_VEEL_TABELLEN,
    VEROUDERDE_SELECTIE,
    Keuze,
    beurten_met_data,
    kies,
    vaste_tabellen,
)
from agent.report_tabellen import NIET_GECONTROLEERD
from agent.session_data import record_data_key
from core.errors import Gebruikersfout
from routes import chat
from tools import store
from tools.schemas import TOOL_GET_CBS_DATA, TOOL_GET_DUO_DATA, TOOL_QUERY_DATA
from tools.store import KeyMeta

_UU = "duo:p01hoinges:3"
_CBS = "cbs:83285NED"
_VROUW = f"{_UU}:ab12cd34"

_V1 = "Hoe ontwikkelde het aantal ingeschrevenen van de UU zich?"
_V2 = "En het rendement?"
_V3 = "Alleen de vrouwen"

# De tabel "Ontwikkeling" zoals de chat haar schreef: vijf rijen, met een ondergrens als "≥" en als "ten minste" (#1482).
_ONTWIKKELING = """| Studiejaar | Ingeschreven | Landelijk |
|---|---:|---:|
| 2021 | 25.000 | 340.000 |
| 2022 | 25.300 | 341.000 |
| 2023 | ≥ 25.600 | 342.000 |
| 2024 | ten minste 25.900 | 343.000 |
| 2025 | 26.200 | 344.000 |"""
_ANTWOORD_1 = f"De UU groeide elk jaar.\n\n**Ontwikkeling**\n\n{_ONTWIKKELING}\n\nDe groei is gelijkmatig."
_RENDEMENT = "| Jaar | Rendement |\n|---|---|\n| 2021 | 61,5% |\n| 2022 | 62,0% |"
_AANTALLEN = "| Jaar | Aantal |\n|---|---|\n| 2021 | 7.000 |\n| 2022 | 7.400 |"
_ANTWOORD_2 = f"Het rendement:\n\n{_RENDEMENT}\n\nEn de aantallen:\n\n{_AANTALLEN}\n"
_ANTWOORD_3 = "Bij de vrouwen zie je hetzelfde beeld."

_MODEL = {
    "onderzoeksvraag": _V1,
    "beantwoordt": ["Het aantal ingeschrevenen per jaar"],
    "beantwoordt_niet": ["De oorzaken"],
    "visualisaties": [],
    "tabellen": [{"titel": "Ontwikkeling van de inschrijvingen", "toelichting": "In 2025 waren het 26.200 studenten."}],
    # Geen groot getal: zonder geslaagde tabel is de data van de keys geen bewijs voor de tekst van het model.
    "conclusie": "De UU groeide van 2021 tot 2025 elk jaar, 5 jaar op rij.",
}


@pytest.fixture
def sessie():
    store.put(
        _UU,
        pd.DataFrame(
            {
                "STUDIEJAAR": [2021, 2022, 2023, 2024, 2025],
                "AANTAL": [25000, 25300, 25600, 25900, 26200],
                "LANDELIJK": [340000, 341000, 342000, 343000, 344000],
            }
        ),
        KeyMeta("duo", "p01hoinges", resource=3),
    )
    store.put(
        _CBS,
        pd.DataFrame({"JAAR": [2021, 2022], "RENDEMENT": [0.615, 0.62], "AANTAL": [7000, 7400]}),
        KeyMeta("cbs", "83285NED"),
    )
    store.derive(_UU, _VROUW, pd.DataFrame({"STUDIEJAAR": [2025], "AANTAL": [14000]}))
    s = chat._new_session(username="tester")
    s["messages"].append({"role": "user", "content": _V1})
    record_data_key(
        s, json.dumps({"data_key": _UU}), {"name": TOOL_GET_DUO_DATA, "arguments": {"dataset_id": "p01hoinges"}}
    )
    s["messages"] += [{"role": "assistant", "content": _ANTWOORD_1}, {"role": "user", "content": _V2}]
    record_data_key(
        s, json.dumps({"data_key": _CBS}), {"name": TOOL_GET_CBS_DATA, "arguments": {"dataset_id": "83285NED"}}
    )
    s["messages"] += [{"role": "assistant", "content": _ANTWOORD_2}, {"role": "user", "content": _V3}]
    selectie = {"name": TOOL_QUERY_DATA, "arguments": {"data_key": _UU, "filters": {"GESLACHT": "V"}}}
    record_data_key(s, json.dumps({"data_key": _VROUW}), selectie)
    s["messages"].append({"role": "assistant", "content": _ANTWOORD_3})
    return s


def _ids(sessie) -> dict[int, list[str]]:
    return {i["beurt"]: [t["id"] for t in i["tabellen"]] for i in beurten_met_data(sessie)}


# ── De checklist ─────────────────────────────────────────────────────────────


def test_de_checklist_geeft_per_beurt_de_tabellen_uit_het_antwoord(sessie):
    items = beurten_met_data(sessie)

    assert [[t["kop"] for t in i["tabellen"]] for i in items] == [
        ["Studiejaar · Ingeschreven · Landelijk"],
        ["Jaar · Rendement", "Jaar · Aantal"],
        [],
    ]
    assert all(set(t) == {"id", "kop"} for i in items for t in i["tabellen"])
    ids = [t["id"] for i in items for t in i["tabellen"]]
    assert len(set(ids)) == 3


def test_de_ids_zijn_stabiel_zolang_het_gesprek_hetzelfde_is(sessie):
    assert _ids(sessie) == _ids(sessie)


def test_een_tabel_in_een_codeblok_is_geen_tabel(sessie):
    sessie["messages"][1]["content"] = f"Zo ziet de tabel eruit:\n\n```\n{_ONTWIKKELING}\n```"

    assert _ids(sessie)[1] == []


def test_een_afgebroken_antwoord_levert_geen_tabel(sessie):
    sessie["messages"][1] = chat.afgebroken_beurt(_ANTWOORD_1)

    assert _ids(sessie)[1] == []


def test_na_heropenen_alleen_een_antwoord_met_een_rij_in_beurtbewijs(sessie):
    """Een antwoord zonder rij schreef de client (ADR-009): zijn tabel staat niet in de checklist."""
    sessie[beurtbewijs._ZONDER_RIJ] = {beurtbewijs.tekst_hash(_ANTWOORD_1)}

    ids = _ids(sessie)

    assert ids[1] == [] and len(ids[2]) == 2


# ── De keuze ─────────────────────────────────────────────────────────────────


def test_kies_neemt_de_tabellen_over_en_trekt_hun_beurt_mee(sessie):
    tabel = _ids(sessie)[2][1]

    assert kies(sessie, [1], None, None, [tabel]) == Keuze(frozenset({1, 2}), (), {}, (tabel,))
    assert kies(sessie, None, None, None, [tabel]) == Keuze(None, (), {}, (tabel,))
    assert kies(sessie, [1, 2], None, None, []) == Keuze(frozenset({1, 2}))


@pytest.mark.parametrize(
    ("tabellen", "melding"),
    [
        (["t1-1-onbekend"], VEROUDERDE_SELECTIE),
        ("t1-1", VEROUDERDE_SELECTIE),
        ([1], VEROUDERDE_SELECTIE),
        ("dubbel", VEROUDERDE_SELECTIE),
        ([f"t{i}" for i in range(MAX_TABELLEN + 1)], TE_VEEL_TABELLEN),
    ],
)
def test_kies_weigert_een_tabelkeuze_die_niet_klopt(sessie, tabellen, melding):
    if tabellen == "dubbel":
        tabellen = [_ids(sessie)[1][0]] * 2

    with pytest.raises(Gebruikersfout, match=melding):
        kies(sessie, [1, 2, 3], None, None, tabellen)


def test_hoogstens_vier_tabellen():
    assert MAX_TABELLEN == 4


def test_de_tekst_van_een_gekozen_tabel_komt_van_de_server(sessie):
    """De client stuurt alleen ids: de tabel is wat de server in het gesprek zette, met de bronregel van haar beurt."""
    [tabel] = vaste_tabellen(sessie, (_ids(sessie)[1][0],))

    assert tabel.tekst == _ONTWIKKELING and tabel.beurt == 1 and tabel.keys == (_UU,)
    assert tabel.rijen[2] == ("2023", "≥ 25.600", "342.000")
    assert any("p01hoinges" in b for b in tabel.bronnen)


def _run(action: str, msg: dict, session: dict):
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    async def scenario():
        terug = await chat.ACTIES[action]({"action": action, **msg}, session, emit, None)
        if terug is not None:
            await terug

    asyncio.run(scenario())
    return events


def test_de_route_geeft_de_tabellen_door_en_negeert_tabeltekst_van_de_client(sessie, monkeypatch):
    gevraagd: list = []

    async def opnemen(session, emit, model, **kwargs):
        gevraagd.append(kwargs["tabellen"])

    monkeypatch.setattr(chat, "_generate_report", opnemen)
    tabel = _ids(sessie)[1][0]

    events = _run("generate_report", {"tabellen": [tabel], "tabel": "| a |\n|---|\n| 99.999 |"}, sessie)

    assert events == [] and gevraagd == [(tabel,)]
    assert [t.tekst for t in vaste_tabellen(sessie, gevraagd[0])] == [_ONTWIKKELING]


def test_de_route_weigert_te_veel_tabellen(sessie, monkeypatch):
    monkeypatch.setattr(chat, "_generate_report", lambda *a, **k: pytest.fail("geen rapport"))

    events = _run("generate_report", {"tabellen": [f"t{i}" for i in range(5)]}, sessie)

    assert events == [{"type": "error", "message": TE_VEEL_TABELLEN, "modelafhankelijk": False}]


def test_de_checklist_logt_alleen_aantallen(sessie, caplog):
    import logging

    with caplog.at_level(logging.INFO):
        _run("report_checklist", {}, sessie)

    assert "tabellen=3" in caplog.text and "25.000" not in caplog.text


# ── Het rapport ──────────────────────────────────────────────────────────────


async def _stil(_event):
    pass


def _rapport(sessie, monkeypatch, tabellen, model=None, vorm=rapportvorm.STANDAARD, beurten=None):
    """`generate` met een nagebootst model; geeft (spec of RapportGeweigerd, wat de lus zag)."""
    gezien: dict = {}
    tekst = json.dumps(model or _MODEL)

    async def lus(messages, *, check, **_):
        gezien["prompt"] = messages[0]["content"]
        gezien["problemen"] = check(tekst, [])
        return LoopResult(text=tekst, problems=gezien["problemen"])

    monkeypatch.setattr(report, "tool_loop", lus)
    try:
        spec = asyncio.run(report.generate(sessie, _stil, beurten=beurten, tabellen=tuple(tabellen), vorm=vorm))
    except report.RapportGeweigerd as fout:
        return fout, gezien
    return spec, gezien


def test_een_gekozen_tabel_staat_in_het_rapport_zoals_in_de_chat(sessie, monkeypatch):
    tabel = _ids(sessie)[1][0]

    spec, gezien = _rapport(sessie, monkeypatch, [tabel], beurten=frozenset({1}))

    [t] = spec.tabellen
    assert t["kop"] == ["Studiejaar", "Ingeschreven", "Landelijk"]
    assert t["rijen"] == [
        ["2021", "25.000", "340.000"],
        ["2022", "25.300", "341.000"],
        ["2023", "≥ 25.600", "342.000"],
        ["2024", "ten minste 25.900", "343.000"],
        ["2025", "26.200", "344.000"],
    ]
    assert t["titel"] == "Ontwikkeling van de inschrijvingen" and "26.200" in t["toelichting"]
    assert "p01hoinges" in t["bron"]
    # Het model kreeg de tabel als vaste inhoud, en de toelichting die een cel noemt, is gedekt.
    assert f"## Vaste tabellen\n\n### Tabel 1\n{_ONTWIKKELING}" in gezien["prompt"]
    assert gezien["problemen"] == []
    assert NIET_GECONTROLEERD not in spec.beantwoordt_niet


def test_het_model_herschrijft_geen_cel(sessie, monkeypatch):
    """Ook als het model kop of rijen meestuurt: kop en rijen komen uit code."""
    tabel = _ids(sessie)[1][0]
    toelichting = {"titel": "Ontwikkeling van de inschrijvingen", "toelichting": "In 2025 waren het 26.200 studenten."}
    model = {**_MODEL, "tabellen": [{**toelichting, "kop": ["X"], "rijen": [["1", "99.999"]]}]}

    spec, _ = _rapport(sessie, monkeypatch, [tabel], model=model)

    assert spec.tabellen[0]["kop"] == ["Studiejaar", "Ingeschreven", "Landelijk"]
    assert len(spec.tabellen[0]["rijen"]) == 5 and "99.999" not in json.dumps(spec.tabellen)


def test_zonder_titel_van_het_model_heet_de_tabel_tabel_1(sessie, monkeypatch):
    spec, _ = _rapport(sessie, monkeypatch, [_ids(sessie)[1][0]], model={**_MODEL, "tabellen": []})

    assert spec.tabellen[0]["titel"] == "Tabel 1" and spec.tabellen[0]["toelichting"] == ""


@pytest.mark.parametrize(
    ("van", "naar"),
    [
        ("| 2022 | 25.300 |", "| 2022 | 25.301 |"),
        ("| 2021 | 25.000 | 340.000 |", "| 2021 | 25.000 | 340.000 | 87,5% |"),
    ],
    ids=["verzonnen-getal", "verzonnen-percentage"],
)
def test_een_cel_die_niet_in_het_bewijs_staat_laat_de_tabel_weg_met_een_vaste_regel(sessie, monkeypatch, van, naar):
    sessie["messages"][1]["content"] = _ANTWOORD_1.replace(van, naar)
    assert naar in sessie["messages"][1]["content"]
    tabel = _ids(sessie)[1][0]
    model = {**_MODEL, "tabellen": []}

    spec, gezien = _rapport(sessie, monkeypatch, [tabel], model=model)

    assert not isinstance(spec, report.RapportGeweigerd)
    assert spec.tabellen == []
    assert spec.beantwoordt_niet[0] == NIET_GECONTROLEERD
    assert spec.beantwoordt_niet.index(NIET_GECONTROLEERD) < spec.beantwoordt_niet.index("De oorzaken")
    assert "Geen: de gekozen tabellen kwamen niet door de controle" in gezien["prompt"]


def test_alleen_de_tabel_die_faalt_valt_weg(sessie, monkeypatch):
    sessie["messages"][3]["content"] = _ANTWOORD_2.replace("| 2022 | 7.400 |", "| 2022 | 7.401 |")
    rendement, aantallen = _ids(sessie)[2]
    model = {**_MODEL, "tabellen": [{"titel": "Rendement", "toelichting": ""}]}

    spec, _ = _rapport(sessie, monkeypatch, [rendement, aantallen], model=model)

    assert [t["titel"] for t in spec.tabellen] == ["Rendement"]
    assert spec.tabellen[0]["rijen"] == [["2021", "61,5%"], ["2022", "62,0%"]]
    assert spec.beantwoordt_niet.count(NIET_GECONTROLEERD) == 1


def test_het_bewijs_is_dat_van_de_gekozen_beurten(sessie, monkeypatch):
    """De aantallen van beurt 2 staan alleen in de data van beurt 2: zonder die beurt dekt niets ze. Een tabel trekt haar
    beurt mee, dus via `kies` kan dat niet; `generate` met een andere selectie toont dat het bewijs meebeweegt."""
    aantallen = _ids(sessie)[2][1]

    met, _ = _rapport(sessie, monkeypatch, [aantallen], model={**_MODEL, "tabellen": []}, beurten=frozenset({1, 2}))
    zonder, _ = _rapport(sessie, monkeypatch, [aantallen], model={**_MODEL, "tabellen": []}, beurten=frozenset({1}))

    assert len(met.tabellen) == 1 and zonder.tabellen == []
    assert zonder.beantwoordt_niet[0] == NIET_GECONTROLEERD


def test_zonder_tabellen_geen_sectie_in_de_prompt(sessie, monkeypatch):
    spec, gezien = _rapport(sessie, monkeypatch, [], model={**_MODEL, "tabellen": []})

    # De werkwijze in prompts/report.md noemt de sectie; de sectie zelf, met tabellen, komt er niet bij.
    assert spec.tabellen == [] and "### Tabel 1" not in gezien["prompt"]
    assert gezien["prompt"].count("## Vaste tabellen") == 1


def test_de_toelichting_bij_een_tabel_gaat_door_de_controles(sessie, monkeypatch):
    model = {**_MODEL, "tabellen": [{"titel": "Ontwikkeling", "toelichting": "In 2025 waren het 31.415 studenten."}]}

    spec, gezien = _rapport(sessie, monkeypatch, [_ids(sessie)[1][0]], model=model)

    assert isinstance(spec, report.RapportGeweigerd)
    assert any("31.415" in str(p) for p in gezien["problemen"])


@pytest.mark.parametrize("vorm", [rapportvorm.KORT, rapportvorm.UITGEBREID])
def test_de_tabel_is_in_beide_vormen_dezelfde(sessie, monkeypatch, vorm):
    spec, _ = _rapport(sessie, monkeypatch, [_ids(sessie)[1][0]], vorm=vorm)

    assert spec.vorm == vorm and len(spec.tabellen[0]["rijen"]) == 5


def test_het_rapport_las_de_keys_van_een_gekozen_tabel(sessie, monkeypatch):
    """De bron van de tabel staat in de bronnen en de dataversie van het rapport, ook als het model de key niet las."""
    spec, _ = _rapport(sessie, monkeypatch, [_ids(sessie)[1][0]], beurten=frozenset({1}))

    assert any("p01hoinges" in b for b in spec.bronnen)
    assert {d["dataset"] for d in spec.manifest["data_as_of"]} == {"p01hoinges"}


def test_de_tabellen_van_rapportselectie_zijn_de_vaste(sessie):
    assert rapportselectie.vaste_tabellen(sessie, ()) == []
    assert rapportselectie.vaste_tabellen(sessie, ("bestaat-niet",)) == []
