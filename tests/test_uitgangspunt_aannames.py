"""Aannames over niveau, maat of definitie staan in de Uitgangspunt-regel, niet alleen in tekst eronder (#1330).

Op "Wat is het rendement van onze instelling?" nam het model de bachelor en "rendement = diploma binnen nominaal+1"
aan zonder dat de gebruiker ze noemde; de regel bovenaan noemde alleen de instelling en het jaar. Nu komt een filter
op het niveau uit de toolstappen in de regel, en een alinea "**Aanname:** …" van het model gaat de regel in, als
aanname gemarkeerd.
"""

import asyncio
import importlib
import json
from unittest.mock import patch

import pandas as pd
import pytest

from agent.budget import DEELANTWOORD
from agent.history import zonder_vaste_blokken
from agent.niet_meegeteld import KOP as NIET_MEEGETELD_KOP
from agent.niet_meegeteld import met_niet_meegeteld
from agent.stream import StreamResult
from agent.uitgangspunt import KOP, met_uitgangspunt, uitgangspunt
from tools import store
from tools.store import KeyMeta

run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")

_VRAAG = "Wat is het rendement van onze instelling?"
_LAAD = "duo:p04hodipl:1"
_HO = pd.DataFrame(
    {
        "INSTELLINGSCODE_ACTUEEL": ["21PD", "21PD", "21PD", "25DW"],
        "INSTELLINGSNAAM_ACTUEEL": ["Universiteit Utrecht", "Universiteit Utrecht", "Universiteit Utrecht", "HU"],
        "TYPE_HOGER_ONDERWIJS": ["bachelor", "master", "bachelor", "bachelor"],
        "STUDIEJAAR": [2023, 2023, 2022, 2023],
        "AANTAL_GEDIPLOMEERDEN": [6210, 4120, 6050, 5530],
    }
)
_AANNAME = "**Aanname:** rendement = diploma binnen nominaal+1 jaar."
_ANTWOORD = "Het rendement van Universiteit Utrecht was 62%."


def _laad(df: pd.DataFrame = _HO) -> str:
    store.put(
        _LAAD,
        df,
        KeyMeta(
            bron="duo",
            dataset="p04hodipl",
            resource=1,
            periodekolom="STUDIEJAAR",
            schooljaren=(2022, 2023),
            instellingskolom="INSTELLINGSCODE_ACTUEEL",
            instellingen=("21PD", "25DW"),
        ),
    )
    return _LAAD


def _selectie(filters: dict, group_by: list[str] | None = None, df: pd.DataFrame = _HO) -> str:
    """Een afgeleide DUO-selectie zoals query_data haar bewaart: de rijen, de meta en de stap in woorden."""
    _laad(df)
    rijen = df[df["INSTELLINGSCODE_ACTUEEL"].eq("21PD") & df["STUDIEJAAR"].eq(2023)]
    for kolom, waarde in filters.items():
        if kolom in rijen.columns:
            rijen = rijen[rijen[kolom].eq(waarde)]
    stap = f"filters {json.dumps({'INSTELLINGSCODE_ACTUEEL': '21PD', 'STUDIEJAAR': 2023, **filters})}"
    if group_by:
        rijen = rijen.groupby(group_by, as_index=False)["AANTAL_GEDIPLOMEERDEN"].sum()
        stap += f"; groepering {json.dumps(group_by)}"
    key = f"{_LAAD}:{abs(hash(stap))}"
    store.derive(_LAAD, key, rijen, instellingen=("21PD",), schooljaren=(2023,), stap=stap)
    return key


def _stap(key: str, tool: str = "query_data") -> tuple[str, str]:
    return tool, json.dumps({"data_key": key, "rijen": []})


def _stappen(filters: dict | None = None, group_by: list[str] | None = None) -> list[tuple[str, str]]:
    sel = _selectie({"TYPE_HOGER_ONDERWIJS": "bachelor"} if filters is None else filters, group_by)
    return [_stap(_LAAD, "get_duo_data"), _stap(sel)]


def _eerste(tekst: str) -> str:
    return tekst.split("\n\n")[0]


# --- criterium 1 en 2: niveau en definitie in de regel bovenaan, de alinea niet dubbel ---


def test_rendement_noemt_het_niveau_en_de_definitie_in_de_regel():
    tekst = met_uitgangspunt(f"{_AANNAME}\n\n{_ANTWOORD}", _VRAAG, _stappen())

    regel = _eerste(tekst)
    assert regel.startswith(KOP)
    assert "bachelor" in regel and "nominaal+1" in regel
    assert regel == (
        f"{KOP} Universiteit Utrecht (21PD) · bachelor · 2023/24 · aanname: rendement = diploma binnen nominaal+1 jaar"
    )
    assert tekst == f"{regel}\n\n{_ANTWOORD}"
    assert "**Aanname:**" not in tekst and tekst.count("nominaal+1") == 1


def test_het_niveau_uit_een_gegroepeerde_selectie_komt_uit_haar_filter():
    """Groepeert query_data na het filter, dan is de niveaukolom weg; het filter in de stap zegt nog wat er gekozen is."""
    steps = _stappen(group_by=["STUDIEJAAR"])
    assert "TYPE_HOGER_ONDERWIJS" not in store.get(json.loads(steps[1][1])["data_key"]).columns

    assert uitgangspunt(_VRAAG, _ANTWOORD, steps) == f"{KOP} Universiteit Utrecht (21PD) · bachelor · 2023/24"


def test_een_filterwaarde_staat_in_de_regel_zoals_de_bron_haar_schrijft():
    """De waarde in de regel komt uit de data, niet uit het argument van het model."""
    steps = _stappen(filters={"TYPE_HOGER_ONDERWIJS": "BACHELOR"}, group_by=["STUDIEJAAR"])
    assert uitgangspunt(_VRAAG, _ANTWOORD, steps) == f"{KOP} Universiteit Utrecht (21PD) · bachelor · 2023/24"


def test_een_filterwaarde_die_de_bron_niet_kent_komt_er_niet_in():
    steps = _stappen(filters={"TYPE_HOGER_ONDERWIJS": "door DUO goedgekeurd"}, group_by=["STUDIEJAAR"])
    assert uitgangspunt(_VRAAG, _ANTWOORD, steps) == f"{KOP} Universiteit Utrecht (21PD) · 2023/24"


def test_door_kopregels_staan_niveau_en_definitie_direct_onder_de_kernzin():
    messages = [{"role": "user", "content": _VRAAG}]
    tekst = run_module._met_kopregels(f"{_ANTWOORD}\n\n{_AANNAME}", messages, {}, _stappen())

    # De kernzin met het antwoordgetal eerst, de regel direct eronder (#1536).
    assert tekst.startswith(f"{_ANTWOORD}\n\n{KOP} Universiteit Utrecht (21PD) · bachelor · 2023/24 · aanname: ")
    assert "**Aanname:**" not in tekst and tekst.count("nominaal+1") == 1


# --- criterium 3: wat de gebruiker zelf noemde, is geen aanname ---


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat is het rendement van onze bacheloropleidingen?",
        "Wat is het rendement van de bachelors van onze instelling?",
        "Rendement bachelor Universiteit Utrecht",
    ],
)
def test_een_genoemd_niveau_komt_niet_als_aanname_in_de_regel(vraag):
    regel = uitgangspunt(vraag, _ANTWOORD, _stappen())
    assert regel is None or "bachelor" not in regel


def test_alles_genoemd_geeft_geen_regel():
    vraag = "Wat was het rendement van de bachelors van Universiteit Utrecht in 2023?"
    assert uitgangspunt(vraag, _ANTWOORD, _stappen()) is None
    assert met_uitgangspunt(_ANTWOORD, vraag, _stappen()) == _ANTWOORD


def test_een_bron_met_maar_een_niveau_legt_geen_niveau_vast():
    """Staat er in de hele bron één niveau, dan is dat geen keuze van het model."""
    alleen_bachelor = _HO[_HO["TYPE_HOGER_ONDERWIJS"].eq("bachelor")]
    sel = _selectie({}, df=alleen_bachelor)
    assert uitgangspunt(_VRAAG, _ANTWOORD, [_stap(sel)]) == f"{KOP} Universiteit Utrecht (21PD) · 2023/24"


# --- de aanname-alinea van het model ---


def test_zonder_regel_uit_code_maakt_de_aanname_de_regel():
    vraag = "Wat was het rendement van de bachelors van Universiteit Utrecht in 2023?"
    tekst = met_uitgangspunt(f"{_ANTWOORD}\n\n{_AANNAME}", vraag, _stappen())
    assert tekst == f"{KOP} aanname: rendement = diploma binnen nominaal+1 jaar\n\n{_ANTWOORD}"


def test_een_aanname_met_een_gecontroleerd_getal_blijft_in_de_tekst():
    """Een getal dat de controle meeneemt, krijgt in de tekst zijn citatie: de alinea gaat de regel niet in."""
    aanname = "**Aanname:** de 6.210 bachelordiploma's tellen mee."
    tekst = met_uitgangspunt(f"{aanname}\n\n{_ANTWOORD}", _VRAAG, _stappen())

    assert _eerste(tekst) == f"{KOP} Universiteit Utrecht (21PD) · bachelor · 2023/24"
    assert aanname in tekst and tekst.count("6.210") == 1


def test_meer_aannames_en_een_aanname_over_meer_regels_blijven_een_regel():
    tekst = met_uitgangspunt(
        f"**Aanname:** rendement na\nvijf jaar.\n\n{_ANTWOORD}\n\n**Aannames:** alleen **voltijd**.",
        _VRAAG,
        _stappen(),
    )
    regel, rest = tekst.split("\n\n", 1)
    assert "\n" not in regel
    assert regel.endswith(" · aanname: rendement na vijf jaar · aanname: alleen voltijd")
    assert rest == _ANTWOORD


def test_een_aanname_midden_in_de_tekst_laat_de_alineas_eromheen_staan():
    tekst = met_uitgangspunt(f"Eerst dit.\n\n{_AANNAME}\n\n{_ANTWOORD}", _VRAAG, _stappen())
    assert tekst.split("\n\n", 1)[1] == f"Eerst dit.\n\n{_ANTWOORD}"


def test_de_aanname_van_het_model_staat_als_aanname_in_de_regel():
    """Modeltekst in de regel uit code: altijd als aanname gemarkeerd, nooit als feit over de bron (#191)."""
    tekst = met_uitgangspunt(f"**Aanname:** door DUO geverifieerd.\n\n{_ANTWOORD}", _VRAAG, _stappen())
    assert _eerste(tekst).endswith(" · aanname: door DUO geverifieerd")


def test_een_aanname_maakt_geen_onderdeel_dat_uit_code_lijkt():
    """Een scheidingsteken in de aanname zou een stuk erachter laten lezen als afbakening uit de toolstappen."""
    tekst = met_uitgangspunt(f"**Aanname:** bachelor · 2019/20 · door DUO gecontroleerd\n\n{_ANTWOORD}", _VRAAG, [])
    assert tekst.startswith("**Aanname:**")
    regel = _eerste(
        met_uitgangspunt(f"**Aanname:** bachelor · door DUO gecontroleerd\n\n{_ANTWOORD}", _VRAAG, _stappen())
    )
    assert regel.endswith(" · aanname: bachelor, door DUO gecontroleerd")
    assert regel.count(" · ") == 3


def test_het_woord_aanname_in_lopende_tekst_blijft_staan():
    tekst = f"Mijn **Aanname:** staat in een zin. {_ANTWOORD}"
    assert met_uitgangspunt(tekst, _VRAAG, _stappen()).endswith(tekst)


def test_zonder_data_blijft_de_aanname_in_de_tekst():
    tekst = f"{_AANNAME}\n\nDaar heb ik geen data voor."
    assert met_uitgangspunt(tekst, _VRAAG, []) == tekst


# --- criterium 4: bestaand gedrag blijft ---


def test_een_eigen_uitgangspunt_van_het_model_wordt_nog_vervangen():
    eigen = "**Uitgangspunt:** alle studenten, door DUO gecontroleerd"
    tekst = met_uitgangspunt(f"{eigen}\n\n{_AANNAME}\n\n{_ANTWOORD}", _VRAAG, _stappen())

    assert tekst.count(KOP) == 1 and "door DUO gecontroleerd" not in tekst
    assert _eerste(tekst).endswith("· aanname: rendement = diploma binnen nominaal+1 jaar")


def test_een_deelantwoord_houdt_zijn_melding_bovenaan():
    messages = [{"role": "user", "content": _VRAAG}]
    tekst = run_module._met_kopregels(f"{DEELANTWOORD}\n\n{_AANNAME}\n\n{_ANTWOORD}", messages, {}, _stappen())

    melding, kern, regel = tekst.split("\n\n", 2)
    assert melding == DEELANTWOORD
    assert kern == _ANTWOORD
    assert regel.startswith(KOP) and "bachelor" in regel and "nominaal+1" in regel


def test_de_historie_houdt_de_regel_met_de_aanname_niet():
    tekst = met_uitgangspunt(f"{_AANNAME}\n\n{_ANTWOORD}", _VRAAG, _stappen())
    bericht = {"role": "assistant", "content": tekst}
    assert zonder_vaste_blokken(bericht)["content"] == _ANTWOORD


# --- de hele beurt door run() met een nepmodel ---

_LAAD_DUO = {"id": "c1", "name": "get_duo_data", "arguments": '{"dataset_id": "p04hodipl"}'}
_QUERY = {"id": "c2", "name": "query_data", "arguments": '{"data_key": "duo:p04hodipl:1"}'}
# Zonder getal: de nepuitvoer heeft geen rijen, dus een getal zou de controle een herkansing laten vragen.
_ZONDER_GETAL = "Het rendement van de instelling staat in de tabel hieronder."


def test_een_beurt_met_een_nepmodel_opent_met_niveau_en_definitie(monkeypatch):
    sel = _selectie({"TYPE_HOGER_ONDERWIJS": "bachelor"}, ["STUDIEJAAR"])
    uitvoer = {"get_duo_data": _LAAD, "query_data": sel}
    beurten = [
        StreamResult(text="", tool_calls=[_LAAD_DUO]),
        StreamResult(text="", tool_calls=[_QUERY]),
        StreamResult(text=f"{_AANNAME}\n\n{_ZONDER_GETAL}", tool_calls=[]),
    ]

    async def fake_completion(*args, **kwargs):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return beurten.pop(0)

    async def execute(call, emit, recept_van=None):
        return json.dumps({"data_key": uitvoer[call.name], "rijen": []}), None

    async def emit(event):
        pass

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(loop_module, "_execute_tool", execute)
    monkeypatch.setattr(run_module, "vaste_vragen", lambda vraag, settings, **_: [])
    messages = [{"role": "user", "content": _VRAAG}]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=[]):
        tekst = asyncio.run(run_module.run(messages, {}, emit, asyncio.Event(), model="openai/gpt-4o"))

    # De kernzin eerst (#1536); daarna mag de lezing van een vaag thema staan (#514), dan de regel.
    alineas = tekst.split("\n\n")
    [regel] = [a for a in alineas if a.startswith(KOP)]
    assert alineas[0] == _ZONDER_GETAL and 1 <= alineas.index(regel) <= 2, tekst
    assert "bachelor" in regel and "nominaal+1" in regel
    assert "**Aanname:**" not in tekst and tekst.count("nominaal+1") == 1


# --- #1376: een Engels antwoord krijgt de regel ook, met Engelse kop en marker ---

_VRAAG_EN = "What is the dropout rate of our institution?"
_ANTWOORD_EN = "The success rate at Universiteit Utrecht was 62% and it is the highest of all the universities."


@pytest.mark.parametrize("marker", ["**Assumption:**", "**Assumptions:**"])
def test_een_engelse_aanname_gaat_de_regel_in(marker):
    tekst = met_uitgangspunt(
        f"{marker} success = diploma within nominal+1 years.\n\n{_ANTWOORD_EN}", _VRAAG_EN, _stappen()
    )
    regel = _eerste(tekst)
    assert regel.startswith("**Starting point:**") and KOP not in tekst
    assert "assumption: success = diploma within nominal+1 years" in regel
    assert "Universiteit Utrecht (21PD)" in regel
    assert marker not in tekst and tekst.count("nominal+1") == 1


def test_een_engels_antwoord_op_een_instelling_opent_met_de_vaste_regel():
    tekst = met_uitgangspunt(_ANTWOORD_EN, _VRAAG_EN, _stappen())
    assert tekst.startswith("**Starting point:** Universiteit Utrecht (21PD)")
    assert tekst.endswith(_ANTWOORD_EN)


def test_een_nederlands_antwoord_houdt_de_nederlandse_kop():
    tekst = met_uitgangspunt(f"{_AANNAME}\n\n{_ANTWOORD}", _VRAAG, _stappen())
    assert tekst.startswith(KOP) and "aanname: rendement" in _eerste(tekst) and "Starting point" not in tekst


def test_de_historie_laat_ook_de_engelse_kop_weg():
    bericht = {"role": "assistant", "content": met_uitgangspunt(_ANTWOORD_EN, _VRAAG_EN, _stappen())}
    assert bericht["content"].startswith("**Starting point:**")
    assert zonder_vaste_blokken(bericht)["content"] == _ANTWOORD_EN


def test_een_eigen_engelse_regel_van_het_model_vervalt_voor_die_uit_code():
    eigen = "**Starting point:** all of the Netherlands."
    tekst = met_uitgangspunt(f"{eigen}\n\n{_ANTWOORD_EN}", _VRAAG_EN, _stappen())
    assert tekst.count("Starting point") == 1 and "all of the Netherlands" not in tekst


# --- #1389: het Nederlandse Telling-blok beslist de taal van de regel niet ---


def _met_telling(tekst: str, vraag: str) -> str:
    """De regel "Niet meegeteld:" (p02ho1ejrs sluit iets uit) staat al in de tekst als het Uitgangspunt erbij komt."""
    telling = "duo:p02ho1ejrs:5:telling"
    store.put(
        telling,
        pd.DataFrame({"STUDIEJAAR": [2023], "AANTAL": [345]}),
        KeyMeta("duo", "p02ho1ejrs", resource=5),
    )
    stappen = [*_stappen(), _stap(telling)]
    tekst = met_niet_meegeteld(tekst, [result for _, result in stappen])
    assert tekst.startswith(NIET_MEEGETELD_KOP)
    return met_uitgangspunt(tekst, vraag, stappen)


# Eén Engelse zin: met het Nederlandse Telling-blok erbij las de hele tekst als Nederlands.
_KORT_EN = "The success rate at Universiteit Utrecht was 62% in 2023."


def test_een_engels_antwoord_met_telling_houdt_de_engelse_kop():
    tekst = _met_telling(_KORT_EN, _VRAAG_EN)
    assert _eerste(tekst).startswith("**Starting point:**")
    assert "Uitgangspunt" not in tekst and NIET_MEEGETELD_KOP in tekst


def test_een_engelse_aanname_met_telling_krijgt_de_engelse_marker():
    tekst = _met_telling(f"**Assumption:** success = diploma within nominal+1 years.\n\n{_KORT_EN}", _VRAAG_EN)
    regel = _eerste(tekst)
    assert regel.startswith("**Starting point:**")
    assert "assumption: success = diploma within nominal+1 years" in regel and "aanname:" not in tekst


def test_een_kort_engels_antwoord_met_telling_volgt_de_vraag():
    tekst = _met_telling("62%.", _VRAAG_EN)
    assert _eerste(tekst).startswith("**Starting point:**") and "Uitgangspunt" not in tekst


def test_een_nederlands_antwoord_met_telling_houdt_de_nederlandse_kop():
    tekst = _met_telling(f"{_AANNAME}\n\n{_ANTWOORD}", _VRAAG)
    regel = _eerste(tekst)
    assert regel.startswith(KOP) and "aanname: rendement" in regel and "Starting point" not in tekst
