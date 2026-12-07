"""De gebruiker kiest bij "Genereer rapport" welke beurten met data in het rapport komen (#908).

Een zijsprong, een verkeerde dataset of een vervangen vraag ging mee in het rapport, tenzij de gebruiker de afbakening
typte. Nu stuurt de client de beurten die aanstaan mee, en rapporteert de server alleen daarover: een uitgezette beurt
komt nergens terug, ook niet in de bronnen, het rekenbewijs of de controles.

Het gesprek hieronder heeft drie beurten met data en één zonder:
1. de DUO-inschrijvingen (key `_UU`), met een berekend aantal;
2. een zijsprong naar het CBS-rendement (key `_CBS`), met een berekend groeipercentage (+8 %);
3. alleen de vrouwen bij de UU: een selectie op key 1 (key `_VROUW`, afgeleid van `_UU`);
4. een bedankje, zonder data.
"""

import asyncio
import json

import pandas as pd
import pytest

from agent import beurtbewijs, figuurstappen, formulier, rapportselectie, report
from agent.loop import LoopResult, ToolCall
from agent.rapportselectie import LEGE_SELECTIE, VEROUDERDE_SELECTIE, Keuze, beperk, beurten_met_data, kies
from agent.report import RapportGeweigerd
from agent.session_data import gebruikersvragen, is_formulierantwoord, record_data_key, record_rekenbewijs
from core.errors import Gebruikersfout
from routes import chat
from tools import store
from tools.kpi import compute_kpi
from tools.schemas import (
    TOOL_COMPUTE_KPI,
    TOOL_CREATE_PLOT,
    TOOL_GET_CBS_DATA,
    TOOL_GET_DUO_DATA,
    TOOL_QUERY_DATA,
    TOOL_RUN_ANALYSIS,
)
from tools.store import KeyMeta

_UU = "duo:p01hoinges:3"
_VROUW = f"{_UU}:ab12cd34"
_CBS = "cbs:83285NED"

_V1 = "Hoeveel studenten heeft de UU?"
_V2 = "Even wat anders: hoe groeit het wo-rendement?"
_V3 = "Alleen de vrouwen bij de UU"
_V4 = "Dank, tot zo!"

_LAAD_UU = {"name": TOOL_GET_DUO_DATA, "arguments": {"dataset_id": "p01hoinges", "resource": 3}}
_LAAD_CBS = {"name": TOOL_GET_CBS_DATA, "arguments": {"dataset_id": "83285NED"}}
_SELECTIE = {"name": TOOL_QUERY_DATA, "arguments": {"data_key": _UU, "filters": {"GESLACHT": "V"}}}

_ANTWOORD = json.dumps(
    {
        "onderzoeksvraag": "Hoeveel studenten heeft de UU?",
        "beantwoordt": ["Het aantal studenten"],
        "beantwoordt_niet": ["De oorzaken"],
        "visualisaties": [],
        "conclusie": "De UU heeft 128.000 inschrijvingen.",
    }
)


def _frame(n: int) -> pd.DataFrame:
    return pd.DataFrame({"STUDIEJAAR": [2021, 2022, 2023, 2024, 2025], "AANTAL": [25000 + n * i for i in range(5)]})


def _vraag(sessie: dict, tekst: str) -> None:
    sessie.setdefault("messages", []).append({"role": "user", "content": tekst})


def _antwoord(sessie: dict, tekst: str) -> None:
    sessie["messages"].append({"role": "assistant", "content": tekst})


def _laad(sessie: dict, key: str, call: dict) -> None:
    record_data_key(sessie, json.dumps({"data_key": key}), call)


@pytest.fixture
def sessie():
    store.put(_UU, _frame(300), KeyMeta("duo", "p01hoinges", resource=3))
    store.derive(_UU, _VROUW, _frame(100))
    store.put(_CBS, _frame(500), KeyMeta("cbs", "83285NED"))
    s: dict = {"username": "tester"}
    _vraag(s, _V1)
    _laad(s, _UU, _LAAD_UU)
    record_rekenbewijs(s, compute_kpi(_UU, "AANTAL", "sum"), {"name": TOOL_COMPUTE_KPI, "arguments": {"data_key": _UU}})
    _antwoord(s, "Zie de tabel.")
    _vraag(s, _V2)
    _laad(s, _CBS, _LAAD_CBS)
    groei = compute_kpi(_CBS, "AANTAL", "pct_change", "STUDIEJAAR")
    record_rekenbewijs(s, groei, {"name": TOOL_COMPUTE_KPI, "arguments": {"data_key": _CBS}})
    _antwoord(s, "Zie de grafiek.")
    _vraag(s, _V3)
    _laad(s, _VROUW, _SELECTIE)
    _antwoord(s, "Zie de selectie.")
    _vraag(s, _V4)
    _antwoord(s, "Graag gedaan.")
    return s


# ── De checklist ─────────────────────────────────────────────────────────────


def test_de_checklist_heeft_een_regel_per_beurt_met_data(sessie):
    items = beurten_met_data(sessie)

    assert [i["beurt"] for i in items] == [1, 2, 3]
    assert [i["vraag"] for i in items] == [_V1, _V2, _V3]
    assert "p01hoinges" in items[0]["bronnen"][0] and "83285NED" in items[1]["bronnen"][0]


def test_een_beurt_die_voortbouwt_op_een_eerdere_zegt_dat(sessie):
    """De bron van beurt 1 blijft in het rapport als alleen beurt 3 aanstaat: de gebruiker moet dat vooraf weten."""
    items = beurten_met_data(sessie)

    assert [i["bouwt_voort_op"] for i in items] == [[], [], [1]]
    assert items[2]["bronnen"] == items[0]["bronnen"]


def test_een_lange_vraag_staat_ingekort_op_een_regel_in_de_checklist(sessie):
    sessie["messages"][0]["content"] = "Hoeveel   studenten\nheeft de UU " * 40

    [eerste, *_] = beurten_met_data(sessie)

    assert "\n" not in eerste["vraag"] and eerste["vraag"].endswith("…")
    assert len(eerste["vraag"]) == rapportselectie.MAX_VRAAG_TEKENS


def test_zonder_data_geen_checklist():
    s: dict = {}
    _vraag(s, _V4)

    assert beurten_met_data(s) == []


def test_een_gesprek_met_een_key_zonder_vraagnummer_krijgt_geen_checklist(sessie):
    """Een gesprek van vóór #875 of een antwoord buiten de geschiedenis: we weten niet bij welke beurt de key hoort."""
    del sessie["data_vraag"][_CBS]

    assert beurten_met_data(sessie) == []


def _heropen(sessie: dict, rijen: dict | None = None) -> dict:
    """Het gesprek zoals de server het na heropenen kent: de tekst van de client en het bewijs per antwoord."""
    heropend = chat._new_session(username="tester")
    chat._open_conversation(heropend, sessie["messages"], sessie["data_keys"], rijen)
    return heropend


def _rijen(sessie: dict) -> dict[str, dict]:
    """De rijen van `beurtbewijs` die de levende sessie per antwoord klaarzette."""
    rijen: dict[str, dict] = {}
    nummer = 0
    for bericht in sessie["messages"]:
        if bericht["role"] == "user":
            nummer += 1
        else:
            keys = [k for k, n in sessie["data_vraag"].items() if n == nummer]
            rijen[beurtbewijs.tekst_hash(bericht["content"])] = {
                "lineage": {k: sessie["data_provenance"][k] for k in keys},
                "rekenbewijs": [],
                "created_at": "2026-11-03T10:00:00+00:00",
            }
    return rijen


def test_een_heropend_gesprek_geeft_dezelfde_checklist_als_het_levende(sessie):
    heropend = _heropen(sessie, _rijen(sessie))

    assert beurten_met_data(heropend) == beurten_met_data(sessie)


def test_een_heropend_gesprek_zonder_bewijs_per_beurt_valt_terug_op_het_huidige_gedrag(sessie):
    heropend = _heropen(sessie, {})

    assert heropend["data_keys"] == sessie["data_keys"]
    assert beurten_met_data(heropend) == []
    assert kies(heropend, None) == Keuze()
    with pytest.raises(Gebruikersfout, match=VEROUDERDE_SELECTIE):
        kies(heropend, [1])


# ── De selectie controleren ──────────────────────────────────────────────────


def test_zonder_selectie_of_met_alles_aan_blijft_het_rapport_zoals_het_was(sessie):
    assert kies(sessie, None) == Keuze(None, ())
    assert kies(sessie, [1, 2, 3]) == Keuze(None, ())
    assert kies(sessie, [3, 3, 2, 1]) == Keuze(None, ())
    # Een oudere client stuurt geen figuren; een lege lijst is hetzelfde: geen figuren in het rapport (#993).
    assert kies(sessie, [1, 2, 3], []) == Keuze(None, ())


def test_een_deel_van_de_beurten_is_een_selectie(sessie):
    assert kies(sessie, [3, 1]) == Keuze(frozenset({1, 3}))


def test_een_selectie_die_niets_overlaat_wordt_geweigerd_met_de_reden(sessie):
    with pytest.raises(Gebruikersfout) as fout:
        kies(sessie, [])

    assert str(fout.value) == LEGE_SELECTIE and "minstens één" in LEGE_SELECTIE


@pytest.mark.parametrize(
    "selectie",
    [[4], [0], [-1], [1, 99], ["1"], [1.0], [True], [None], [[1]], "1", {"1": True}, 1],
    ids=repr,
)
def test_een_onbekende_of_misvormde_selectie_wordt_geweigerd_niet_geraden(sessie, selectie):
    """Een beurt zonder data (4), een nummer dat er niet is of iets dat geen lijst getallen is: niet stil negeren,
    want dan krijgt de gebruiker een ander rapport dan hij op zijn scherm kiest."""
    with pytest.raises(Gebruikersfout) as fout:
        kies(sessie, selectie)

    assert str(fout.value) == VEROUDERDE_SELECTIE


# ── De weergave zonder de uitgezette beurten ─────────────────────────────────


def test_de_weergave_laat_de_uitgezette_beurt_weg_en_nummert_opnieuw(sessie):
    uitgave = beperk(sessie, frozenset({1, 3}))

    assert gebruikersvragen(uitgave) == [_V1, _V3, _V4]
    assert uitgave["data_keys"] == [_UU, _VROUW]
    assert uitgave["data_vraag"] == {_UU: 1, _VROUW: 2}
    assert _V2 not in json.dumps(uitgave) and _CBS not in json.dumps(uitgave)


def test_de_herkomst_van_een_gekozen_key_blijft_tot_zijn_laadaanroep(sessie):
    """Beurt 1 staat uit, maar beurt 3 is daaruit afgeleid: de bron van de laadaanroep is de bron van het rapport."""
    uitgave = beperk(sessie, frozenset({3}))

    assert uitgave["data_keys"] == [_VROUW]
    assert set(uitgave["data_provenance"]) == {_UU, _VROUW}
    assert gebruikersvragen(uitgave) == [_V3, _V4]


def test_het_rekenbewijs_van_een_uitgezette_beurt_valt_weg(sessie):
    uitgave = beperk(sessie, frozenset({1, 3}))

    assert [b["argumenten"]["data_key"] for b in uitgave["rekenbewijs"]] == [_UU]


def test_rekenbewijs_zonder_herleidbare_key_gaat_niet_mee_bij_een_selectie(sessie):
    record_rekenbewijs(sessie, json.dumps({"raw": 7}), {"name": TOOL_COMPUTE_KPI, "arguments": {}})

    assert len(beperk(sessie, frozenset({1, 3}))["rekenbewijs"]) == 1


def test_de_weergave_neemt_alleen_de_velden_van_het_rapport_mee(sessie):
    sessie["turns"] = [{"question": _V2}]
    sessie["geheim_veld"] = _V2

    uitgave = beperk(sessie, frozenset({1}))

    assert uitgave["turns"] == [] and "geheim_veld" not in uitgave


# ── Het rapport ──────────────────────────────────────────────────────────────


def _rapport(
    sessie,
    monkeypatch,
    conclusie: str = "De UU heeft 128.000 inschrijvingen.",
    beurten=None,
    lees=(_UU, _CBS),
):
    """Draai `generate` met een nagebootste rapportlus; geeft het rapport en wat de lus zag.

    De lus bevraagt de keys in `lees`, ook een die de gebruiker uitzette: een model dat zo'n key raadt, mag er
    niets mee in het rapport krijgen."""
    gezien: dict = {}

    async def lus(messages, *, check, on_tool_result, **_):
        gezien["prompt"] = messages[0]["content"]
        gezien["scope"] = store.eigen_keys()
        for key in lees:
            args = {"data_key": key}
            call = ToolCall(id=key, name=TOOL_QUERY_DATA, arguments=json.dumps(args), args=args)
            await on_tool_result(call, json.dumps({"data_key": key, "rijen": []}), None)
        tekst = json.dumps({**json.loads(_ANTWOORD), "conclusie": conclusie})
        gezien["problemen"] = check(tekst, [])
        return LoopResult(text=tekst)

    async def stil(_event):
        pass

    monkeypatch.setattr(report, "tool_loop", lus)
    with store.gesprek(lambda: sessie["data_keys"]):
        spec = asyncio.run(report.generate(sessie, stil, beurten=beurten))
    return spec, gezien


def _datasets_in(spec) -> set[str]:
    return {d["dataset"] for d in spec.manifest["data_as_of"]}


def test_zonder_selectie_ziet_het_rapport_het_hele_gesprek(sessie, monkeypatch):
    spec, gezien = _rapport(sessie, monkeypatch)

    assert _V2 in gezien["prompt"] and _CBS in gezien["prompt"]
    assert any("83285NED" in b for b in spec.bronnen)
    assert _datasets_in(spec) == {"p01hoinges", "83285NED"}


def test_een_uitgezette_beurt_komt_nergens_in_het_rapport_terug(sessie, monkeypatch):
    spec, gezien = _rapport(sessie, monkeypatch, beurten=frozenset({1, 3}))

    prompt = gezien["prompt"]
    assert _V2 not in prompt and _CBS not in prompt and "83285NED" not in prompt
    assert f"1. {_V1}" in prompt and f"2. {_V3}" in prompt
    # De vraagnummers volgen de overgebleven vragen.
    assert f"### {_VROUW}\n- Rijen: 5\n- Ontstaan bij vraag: 2\n" in prompt
    assert not any("83285NED" in b for b in spec.bronnen) and any("p01hoinges" in b for b in spec.bronnen)
    assert len(spec.bronnen) == 1
    assert _datasets_in(spec) == {"p01hoinges"}
    assert "83285NED" not in json.dumps(spec.to_dict())


def test_een_uitgezette_beurt_is_ook_niet_te_zien_aan_wat_een_tool_beschikbaar_noemt(sessie, monkeypatch):
    _, gezien = _rapport(sessie, monkeypatch, beurten=frozenset({1, 3}))

    assert gezien["scope"] == [_UU, _VROUW]


def test_zonder_beurt_1_noemt_het_rapport_de_bron_van_beurt_3_en_niet_die_van_de_zijsprong(sessie, monkeypatch):
    spec, gezien = _rapport(sessie, monkeypatch, beurten=frozenset({3}))

    assert _V1 not in gezien["prompt"] and _V3 in gezien["prompt"]
    assert _datasets_in(spec) == {"p01hoinges"} and any("p01hoinges" in b for b in spec.bronnen)


def test_het_onderwerp_is_de_eerste_vraag_die_overblijft(sessie, monkeypatch):
    """Zonder bevestigde onderzoeksvraag is de eerste vraag het onderwerp, dus de titel: niet een die de gebruiker
    uitzette."""
    antwoord = json.loads(_ANTWOORD)
    antwoord["onderzoeksvraag"] = ""  # het model formuleert niets: de vraag van de gebruiker is de terugval

    async def lus(messages, **_):
        return LoopResult(text=json.dumps(antwoord))

    async def stil(_event):
        pass

    monkeypatch.setattr(report, "tool_loop", lus)
    spec = asyncio.run(report.generate(sessie, stil, beurten=frozenset({2, 3})))

    assert spec.onderzoeksvraag == _V2 and _V1 not in json.dumps(spec.to_dict())


def test_het_rekenbewijs_van_een_uitgezette_beurt_dekt_geen_getal_in_het_rapport(sessie, monkeypatch):
    """Percentage-toets (#872) en getalcontrole (#754): een +8 % uit de uitgezette zijsprong is geen bewijs meer."""
    conclusie = "De UU heeft 128.000 inschrijvingen; het wo-rendement groeide met +8 % van 2021 tot 2025."

    _, aan = _rapport(sessie, monkeypatch, conclusie, beurten=None)
    _, uit = _rapport(sessie, monkeypatch, conclusie, beurten=frozenset({1, 3}))

    assert aan["problemen"] == []
    assert any("8 %" in str(p) for p in uit["problemen"])


def test_een_rapport_dat_alleen_op_uitgezet_bewijs_rust_wordt_geweigerd(sessie, monkeypatch):
    conclusie = "De UU heeft 128.000 inschrijvingen; het wo-rendement groeide met +8 % van 2021 tot 2025."

    async def lus(messages, *, check, **_):
        tekst = json.dumps({**json.loads(_ANTWOORD), "conclusie": conclusie})
        return LoopResult(text=tekst, problems=check(tekst, []))

    async def stil(_event):
        pass

    monkeypatch.setattr(report, "tool_loop", lus)
    with pytest.raises(RapportGeweigerd):
        asyncio.run(report.generate(sessie, stil, beurten=frozenset({1, 3})))


def test_de_dataversie_van_het_rapport_noemt_geen_uitgezette_bron(sessie, monkeypatch):
    spec, _ = _rapport(sessie, monkeypatch, beurten=frozenset({2}))

    assert _datasets_in(spec) == {"83285NED"}


# ── Figuren uit het gesprek (#993) ───────────────────────────────────────────


def _zonder_soort(figuur: dict) -> dict:
    """Een figuur van de checklist zonder de velden van het grafiektype (#996): die hebben hun eigen tests."""
    return {k: v for k, v in figuur.items() if k not in ("soort", "opties", "aanbevolen")}


def _stap(naam: str, tool: str, keys: list[str], titel: str = "") -> dict:
    return {"id": naam, "tool": tool, "arguments": {"data_key": keys[0]}, "titel": titel, "keys": keys}


@pytest.fixture
def met_figuren(sessie):
    """Beurt 1 tekende een lijn; beurt 4 ("maak er staven van") tekende zonder nieuwe data een staafgrafiek van de
    data van beurt 1; beurt 3 draaide een script op de vrouwen dat ook het CBS-rendement van beurt 2 las."""
    figuurstappen.voeg_toe(
        sessie,
        [
            _stap("lijn", TOOL_CREATE_PLOT, [_UU], "Inschrijvingen UU"),
            _stap("script", TOOL_RUN_ANALYSIS, [_VROUW, "analysis:abc", _CBS], "Vrouwen en rendement"),
            _stap("staaf", TOOL_CREATE_PLOT, [_UU], ""),
        ],
    )
    return sessie


def test_de_checklist_noemt_de_figuren_bij_de_beurt_van_hun_data(met_figuren):
    items = beurten_met_data(met_figuren)

    assert [[_zonder_soort(f) for f in i["figuren"]] for i in items] == [
        [
            {"id": "lijn", "titel": "Inschrijvingen UU", "beurten": [1]},
            {"id": "staaf", "titel": rapportselectie.ZONDER_TITEL, "beurten": [1]},
        ],
        [],
        # Het script staat bij beurt 3 (de vrouwen) en las ook het CBS-rendement van beurt 2 (#1045).
        [{"id": "script", "titel": "Vrouwen en rendement", "beurten": [2, 3]}],
    ]


def test_een_figuur_noemt_alle_beurten_die_ze_meetrekt(sessie):
    """#1045: een figuur op de data van beurt 1 en 2 noemt beide, gesorteerd, zodat de app ze aanvinkt; dat zijn de
    beurten die `kies` meetrekt."""
    figuurstappen.voeg_toe(sessie, [_stap("samen", TOOL_RUN_ANALYSIS, [_CBS, "analysis:def", _UU], "UU naast CBS")])

    [figuur] = [f for i in beurten_met_data(sessie) for f in i["figuren"]]

    assert _zonder_soort(figuur) == {"id": "samen", "titel": "UU naast CBS", "beurten": [1, 2]}
    assert kies(sessie, [], ["samen"]).beurten == frozenset(figuur["beurten"])


def test_een_figuur_zonder_beurt_staat_niet_in_de_checklist(sessie):
    figuurstappen.voeg_toe(sessie, [_stap("los", TOOL_CREATE_PLOT, ["onbekend:key"])])

    assert all(i["figuren"] == [] for i in beurten_met_data(sessie))


def test_een_gekozen_figuur_trekt_haar_beurten_mee(met_figuren):
    assert kies(met_figuren, [1], ["lijn"]) == Keuze(frozenset({1}), ("lijn",))
    # Het script rust op beurt 3 en las de data van beurt 2: beide gaan mee.
    assert kies(met_figuren, [1], ["script"]) == Keuze(None, ("script",))
    assert kies(met_figuren, [2], ["script"]) == Keuze(frozenset({2, 3}), ("script",))
    # Ook als de client de beurt van de figuur leeg liet.
    assert kies(met_figuren, [], ["lijn"]) == Keuze(frozenset({1}), ("lijn",))


def test_figuren_zonder_beurten_gaan_ook_mee(met_figuren):
    """Een API-client zonder beurtenlijst: het hele gesprek, met de gekozen figuren."""
    assert kies(met_figuren, None, ["staaf", "lijn"]) == Keuze(None, ("staaf", "lijn"))


@pytest.mark.parametrize(
    ("figuren", "melding"),
    [
        (["bestaat-niet"], VEROUDERDE_SELECTIE),
        ("lijn", VEROUDERDE_SELECTIE),
        ([1], VEROUDERDE_SELECTIE),
        ([None], VEROUDERDE_SELECTIE),
        (["lijn", "lijn"], VEROUDERDE_SELECTIE),
        (["a", "b", "c", "d", "e"], rapportselectie.TE_VEEL_FIGUREN),
    ],
    ids=repr,
)
def test_een_onbekende_of_misvormde_figuurkeuze_wordt_geweigerd(met_figuren, figuren, melding):
    with pytest.raises(Gebruikersfout) as fout:
        kies(met_figuren, [1, 2, 3], figuren)

    assert str(fout.value) == melding


def test_een_figuurkeuze_bij_een_gesprek_zonder_checklist_wordt_geweigerd(met_figuren):
    del met_figuren["data_vraag"][_CBS]

    with pytest.raises(Gebruikersfout, match=VEROUDERDE_SELECTIE):
        kies(met_figuren, None, ["lijn"])


def test_de_weergave_houdt_alleen_de_figuren_van_de_gekozen_beurten(met_figuren):
    assert [s["id"] for s in beperk(met_figuren, frozenset({1}))["figuurstappen"]] == ["lijn", "staaf"]
    assert [s["id"] for s in beperk(met_figuren, frozenset({2, 3}))["figuurstappen"]] == ["script"]
    # Het script las ook beurt 2: zonder die beurt gaat het niet mee.
    assert [s["id"] for s in beperk(met_figuren, frozenset({1, 3}))["figuurstappen"]] == ["lijn", "staaf"]


# ── Een formulierantwoord is geen eigen beurt ────────────────────────────────

_HU = "duo:p01hoinges:4"
_V_UU = "Hoeveel studenten had de Universiteit Utrecht in 2024/25?"
_V_HU = "Even iets anders: hoeveel studenten had Hogeschool Utrecht in 2024/25?"
_FORMULIERANTWOORD = "Telling: Personen\nOpleidingsvorm: Alle vormen samen"
_HU_LAAD = {"name": TOOL_GET_DUO_DATA, "arguments": {"dataset_id": "p01hoinges", "resource": 4}}


def _formulier_tekst() -> str:
    form = formulier.maak(
        [
            formulier.vraag(
                "telling", "Wat tel je?", [{"label": "Personen"}, {"label": "Inschrijvingen"}], kop="Telling"
            ),
            formulier.vraag(
                "vorm",
                "Welke opleidingsvorm?",
                [{"label": "Alle vormen samen"}, {"label": "Voltijd"}],
                kop="Opleidingsvorm",
            ),
        ]
    )
    return formulier.als_tekst(form)


@pytest.fixture
def met_formulier():
    """Vraag 1 (UU, data), vraag 2 (HU, nog geen data) -> formulier -> antwoord, en pas daarna de data van de HU."""
    store.put(_CBS, _frame(500), KeyMeta("cbs", "83285NED"))
    store.put(_HU, _frame(200), KeyMeta("duo", "p01hoinges", resource=4))
    s: dict = {"username": "tester"}
    _vraag(s, _V_UU)
    _laad(s, _CBS, _LAAD_CBS)
    _antwoord(s, "Zie de tabel.")
    _vraag(s, _V_HU)
    _antwoord(s, _formulier_tekst())
    _vraag(s, _FORMULIERANTWOORD)
    _laad(s, _HU, _HU_LAAD)
    _antwoord(s, "Zie de HU-tabel.")
    return s


def test_de_checklist_toont_de_vraag_en_niet_het_formulierantwoord(met_formulier):
    # De nummering van het gesprek blijft: het antwoord is bericht 3 en de key van de HU heeft daar zijn nummer.
    assert met_formulier["data_vraag"][_HU] == 3

    items = beurten_met_data(met_formulier)

    assert [i["vraag"] for i in items] == [_V_UU, _V_HU]
    assert [i["beurt"] for i in items] == [1, 2]
    assert "p01hoinges" in items[1]["bronnen"][0]
    assert not any("Telling" in i["vraag"] for i in items)


def test_data_voor_en_na_het_formulier_staan_in_een_regel(met_formulier):
    """De HU laadde ook al data bij de vraag zelf (nummer 2): beide keys horen bij dezelfde vraag, één regel."""
    vroeg = "duo:p01hoinges:5"
    store.put(vroeg, _frame(10), KeyMeta("duo", "p01hoinges", resource=5))
    met_formulier["data_keys"].append(vroeg)
    met_formulier["data_vraag"][vroeg] = 2

    items = beurten_met_data(met_formulier)

    assert [i["beurt"] for i in items] == [1, 2]
    assert len(items[1]["bronnen"]) >= 1
    assert beperk(met_formulier, frozenset({1}))["data_keys"] == [_CBS]


def test_een_modelformulier_met_toolbericht_ertussen_telt_ook(met_formulier):
    met_formulier["messages"].insert(4, {"role": "tool", "content": "voorgelegd", "tool_call_id": "x"})

    assert [i["vraag"] for i in beurten_met_data(met_formulier)] == [_V_UU, _V_HU]


def test_een_gewoon_antwoord_zonder_formulier_blijft_een_eigen_beurt(met_formulier):
    """Dezelfde tekst na een gewoon assistentbericht is een vraag van de gebruiker."""
    met_formulier["messages"][3]["content"] = "Welke telling bedoel je?"

    assert [i["vraag"] for i in beurten_met_data(met_formulier)] == [_V_UU, " ".join(_FORMULIERANTWOORD.split())]


def test_het_herkennen_werkt_ook_voor_een_heropend_gesprek(met_formulier):
    assert formulier.OPEN not in met_formulier
    heropend = _heropen(met_formulier, _rijen(met_formulier))

    assert formulier.OPEN not in heropend
    assert beurten_met_data(heropend) == beurten_met_data(met_formulier)
    assert [i["vraag"] for i in beurten_met_data(heropend)] == [_V_UU, _V_HU]


def test_een_gesprek_van_voor_de_fix_met_formulierantwoordnummers_volgt_dezelfde_regel(met_formulier):
    """`data_vraag` van de HU wijst naar bericht 3 (het antwoord), zoals bij gesprekken van vóór de fix."""
    assert met_formulier["data_vraag"] == {_CBS: 1, _HU: 3}

    assert beurten_met_data(met_formulier)[1]["vraag"] == _V_HU


def test_de_hu_beurt_uitzetten_haalt_vraag_formulier_en_antwoord_weg(met_formulier):
    keuze = kies(met_formulier, [1])
    assert keuze == Keuze(frozenset({1}))

    assert keuze.beurten is not None
    uitgave = beperk(met_formulier, keuze.beurten)
    tekst = json.dumps(uitgave, ensure_ascii=False)

    assert "Hogeschool Utrecht" not in tekst and "p01hoinges" not in tekst and _HU not in tekst
    assert _FORMULIERANTWOORD.splitlines()[0] not in tekst
    assert gebruikersvragen(uitgave) == [_V_UU]
    assert uitgave["data_keys"] == [_CBS] and uitgave["data_vraag"] == {_CBS: 1}


def test_de_uu_beurt_uitzetten_nummert_de_vragen_na_het_formulier_opnieuw(met_formulier):
    uitgave = beperk(met_formulier, frozenset({2}))

    assert gebruikersvragen(uitgave) == [_V_HU, _FORMULIERANTWOORD]
    assert uitgave["data_vraag"] == {_HU: 2}
    assert _CBS not in json.dumps(uitgave)


@pytest.fixture
def zijsprong_na_formulier():
    """Vraag 1 (UU, data) -> formulier, dat de gebruiker laat liggen -> een volgend bericht met de HU-data."""

    def maak(volgend_bericht: str) -> dict:
        store.put(_CBS, _frame(500), KeyMeta("cbs", "83285NED"))
        store.put(_HU, _frame(200), KeyMeta("duo", "p01hoinges", resource=4))
        s: dict = {"username": "tester"}
        _vraag(s, _V_UU)
        _laad(s, _CBS, _LAAD_CBS)
        _antwoord(s, _formulier_tekst())
        _vraag(s, volgend_bericht)
        _laad(s, _HU, _HU_LAAD)
        _antwoord(s, "Zie de HU-tabel.")
        return s

    return maak


@pytest.mark.parametrize(
    "nieuwe_vraag",
    [
        "Hoeveel studenten had Hogeschool Utrecht in 2024/25?",
        _V_HU,
        "Telling: hoeveel studenten had Hogeschool Utrecht in 2024/25?",
        "Hogeschool Utrecht: Personen of inschrijvingen in 2024/25?",
    ],
)
def test_een_vrije_vraag_na_een_onbeantwoord_formulier_blijft_een_eigen_beurt(zijsprong_na_formulier, nieuwe_vraag):
    s = zijsprong_na_formulier(nieuwe_vraag)

    assert [(i["beurt"], i["vraag"]) for i in beurten_met_data(s)] == [(1, _V_UU), (2, nieuwe_vraag)]
    # De zijsprong gaat los uit: de UU-beurt blijft, de HU-vraag en haar data niet.
    uitgave = beperk(s, frozenset({1}))
    assert gebruikersvragen(uitgave) == [_V_UU]
    assert "p01hoinges" not in json.dumps(uitgave, ensure_ascii=False)


@pytest.mark.parametrize(
    "antwoord",
    [
        "Telling: Personen",
        "Telling: Inschrijvingen\nOpleidingsvorm: Voltijd",
        "Telling: Personen\nOpleidingsvorm: alleen deeltijd en duaal",
    ],
)
def test_een_echt_formulierantwoord_hoort_bij_de_vraag_ervoor(zijsprong_na_formulier, antwoord):
    s = zijsprong_na_formulier(antwoord)

    assert [(i["beurt"], i["vraag"]) for i in beurten_met_data(s)] == [(1, _V_UU)]


def test_een_label_met_haakjes_en_meerdere_keuzes_worden_herkend():
    form = formulier.maak(
        [
            formulier.vraag(
                "maat", "Wat tel je (per jaar)?", [{"label": "Personen (uniek)"}, {"label": "Inschrijvingen"}]
            ),
            formulier.vraag(
                "vorm", "Welke vormen?", [{"label": "Voltijd"}, {"label": "Deeltijd"}], kop="Vorm", meerdere=True
            ),
        ]
    )
    tekst = formulier.als_tekst(form)

    assert is_formulierantwoord("Maat: Personen (uniek)\nVorm: Voltijd, Deeltijd", tekst)
    assert is_formulierantwoord("Maat: alleen eerstejaars\nVorm: Deeltijd, en duaal", tekst)
    assert not is_formulierantwoord("Maat: alleen eerstejaars", tekst)
    assert not is_formulierantwoord("Maat: Personen\nVorm: Voltijd\nJaar: 2024", tekst)
    assert not is_formulierantwoord("Maat: Personen (uniek)", "Welke telling bedoel je?")


# ── Grafiektype per figuur (#996) ────────────────────────────────────────────


def _plotstap(naam: str, key: str, **arguments) -> dict:
    """Een create_plot-stap op `key`; staat die key niet in het gesprek, dan hoort ze bij beurt 1 (de UU)."""
    keys = list(dict.fromkeys([key, _UU]))
    return {
        "id": naam,
        "tool": TOOL_CREATE_PLOT,
        "arguments": {"data_key": key, **arguments},
        "titel": naam,
        "keys": keys,
    }


def _figuur(sessie: dict, naam: str) -> dict:
    return next(f for i in beurten_met_data(sessie) for f in i["figuren"] if f["id"] == naam)


_LIJN_EN_STAAF = [{"soort": "line", "label": "Lijngrafiek"}, {"soort": "bar", "label": "Staafgrafiek"}]


def test_een_figuur_in_de_checklist_noemt_haar_type_de_opties_en_de_aanbeveling(sessie):
    figuurstappen.voeg_toe(sessie, [_plotstap("trend", _UU, chart_type="auto", x="STUDIEJAAR", y="AANTAL")])

    figuur = _figuur(sessie, "trend")

    assert figuur["soort"] == "line"
    assert figuur["opties"] == _LIJN_EN_STAAF
    assert figuur["aanbevolen"] == {"soort": "line", "reden": "omdat de as schooljaren/jaren is"}


def test_een_figuur_van_een_script_heeft_geen_opties(met_figuren):
    figuur = _figuur(met_figuren, "script")

    assert figuur["opties"] == [] and figuur["aanbevolen"] is None and figuur["soort"] is None


@pytest.mark.parametrize("is_share", [False, True])
@pytest.mark.parametrize("x", ["JAAR", "STUDIEJAAR"])
def test_een_tijdreeks_heeft_nooit_een_taart_in_haar_opties(sessie, x, is_share):
    store.put("test:tijdreeks996", pd.DataFrame({x: [2022, 2023, 2024], "AANDEEL": [30, 35, 35]}))
    figuurstappen.voeg_toe(sessie, [_plotstap("tijd", "test:tijdreeks996", x=x, y="AANDEEL", is_share=is_share)])

    figuur = _figuur(sessie, "tijd")

    assert [o["soort"] for o in figuur["opties"]] == ["line", "bar"]
    assert "pie" not in json.dumps(figuur)


def test_een_aandeel_in_hooguit_vijf_delen_mag_een_taart_zijn(sessie):
    store.put("test:aandeel996", pd.DataFrame({"NIVEAU": ["1", "2", "3", "4"], "AANDEEL": [10, 20, 30, 40]}))
    figuurstappen.voeg_toe(
        sessie, [_plotstap("aandeel", "test:aandeel996", x="NIVEAU", y="AANDEEL", is_share=True, chart_type="bar")]
    )

    figuur = _figuur(sessie, "aandeel")

    assert figuur["soort"] == "bar"
    assert figuur["opties"] == [{"soort": "bar", "label": "Staafgrafiek"}, {"soort": "pie", "label": "Taartdiagram"}]
    assert figuur["aanbevolen"]["soort"] == "pie"


def test_zonder_data_in_de_store_geen_taart_tenzij_de_chat_er_een_tekende(sessie):
    """Een heropend gesprek: het aantal taartpunten is onbekend."""
    stap = _plotstap("weg", "test:weg996", x="NIVEAU", y="AANDEEL", is_share=True)
    figuurstappen.voeg_toe(sessie, [stap, {**stap, "id": "taart", "soort": "pie"}])

    assert _figuur(sessie, "weg")["opties"] == []
    assert [o["soort"] for o in _figuur(sessie, "taart")["opties"]] == ["bar", "pie"]
    assert _figuur(sessie, "taart")["soort"] == "pie"


def test_een_vastgelegd_type_wint_van_de_argumenten(sessie):
    """create_plot tekende "auto" als lijn: dat staat in de stap (figuurstappen.leg_vast) en is de standaard."""
    stap = _plotstap("auto", _UU, x="STUDIEJAAR", y="AANTAL")
    figuurstappen.voeg_toe(sessie, [{**stap, "soort": "bar"}])

    assert _figuur(sessie, "auto")["soort"] == "bar"


@pytest.fixture
def met_trend(sessie):
    figuurstappen.voeg_toe(
        sessie,
        [
            _plotstap("trend", _UU, chart_type="line", x="STUDIEJAAR", y="AANTAL"),
            _stap("script", TOOL_RUN_ANALYSIS, [_VROUW, "analysis:abc"], "Script"),
        ],
    )
    return sessie


def test_een_gekozen_type_gaat_mee_in_de_keuze(met_trend):
    assert kies(met_trend, [1], ["trend"], {"trend": "bar"}) == Keuze(frozenset({1}), ("trend",), {"trend": "bar"})
    # Het type uit de chat kiezen is ook goed; zonder of leeg is er geen ander type.
    assert kies(met_trend, [1], ["trend"], {"trend": "line"}).soorten == {"trend": "line"}
    assert kies(met_trend, [1], ["trend"], {}).soorten == {}
    assert kies(met_trend, [1], ["trend"]).soorten == {}


@pytest.mark.parametrize(
    "soorten",
    [
        {"trend": "pie"},  # niet in de opties
        {"trend": "kaart"},
        {"script": "bar"},  # een script heeft geen opties
        {"onbekend": "bar"},  # geen figuur
        {"trend": 1},
        {"trend": None},
        ["bar"],  # geen object
        "bar",
    ],
    ids=repr,
)
def test_een_type_dat_niet_bij_de_figuur_past_wordt_geweigerd(met_trend, soorten):
    with pytest.raises(Gebruikersfout, match=VEROUDERDE_SELECTIE):
        kies(met_trend, [1, 2, 3], ["trend", "script"], soorten)


def test_een_type_voor_een_figuur_die_niet_gekozen_is_wordt_geweigerd(met_trend):
    with pytest.raises(Gebruikersfout, match=VEROUDERDE_SELECTIE):
        kies(met_trend, [1, 2, 3], ["script"], {"trend": "bar"})
    with pytest.raises(Gebruikersfout, match=VEROUDERDE_SELECTIE):
        kies(met_trend, None, None, {"trend": "bar"})
