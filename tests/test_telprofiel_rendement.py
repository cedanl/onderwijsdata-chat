"""Een rendementsvraag vraagt de termijn (#1333) en "slagen" of "studiesucces" is rendement (#1334).

Op "Wat is het rendement van onze instelling?" met een hbo-profiel gaf het formulier alleen de periode: niveau,
definitie en termijn legde code stil vast, en "na 5 jaar" telde als periode. Nu vraagt het formulier de termijn
(na 4, 5 of 7 jaar; landelijk, hbo en wo samen), bij het mbo de diploma's na 3 jaar per eerstejaars (#1336), en de
Uitgangspunt-regel noemt na de keuze wat het cijfer is.
"""

import asyncio
import importlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
import pytest

from agent import formulier, formulierroute, scopevraag
from agent.loop import ToolCall
from agent.telprofielen import diplomas, profielvragen
from agent.telprofielen.bepaald import HO, MBO, periode
from agent.telprofielen.diplomas import (
    AANTAL,
    DIPLOMARESULTAAT,
    DIPLOMAS,
    RENDEMENT_4,
    RENDEMENT_5,
    RENDEMENT_7,
    RENDEMENT_MBO,
)
from agent.telprofielen.motor import Context
from agent.uitgangspunt import KOP, _populatie, _startsoort, uitgangspunt
from agent.uitgangspunt import rendement_delen as uitgangspunt_delen
from agent.vaste_vragen import vaste_vragen
from tests.telprofiel_hulp import REGISTER, controleer_vaste_regels, profielnaam, sleutels, zet_register
from tools import instelling, store

run_module = importlib.import_module("agent.run")
_VRAAG = "Wat is het rendement van onze instelling?"
_ROCVA = {"instelling": "ROC van Amsterdam"}


@pytest.fixture(autouse=True)
def register(monkeypatch):
    zet_register(monkeypatch)


def _aanbevolen(kaart) -> str:
    [label] = [o["label"] for o in kaart.opties if o.get("aanbevolen")]
    return label


def _kaart(kaarten, sleutel: str):
    [kaart] = [k for k in kaarten if k.slot == sleutel]
    return kaart


# ── #1333: de termijn in het formulier ────────────────────────────────────────


def test_een_hbo_profiel_vraagt_termijn_en_periode_met_een_rendement_aanbevolen():
    kaarten = profielvragen(_VRAAG, {"domein": "HBO"})
    assert kaarten is not None
    assert [k.slot for k in kaarten] == ["termijn", "periode"]
    termijn = _kaart(kaarten, "termijn")
    assert _aanbevolen(termijn) == RENDEMENT_5
    assert all("aantal" not in _aanbevolen(k).lower() for k in kaarten)
    # Een hbo-profiel krijgt de hbo-cohorten, niet hbo en wo samen (#1368).
    for optie in termijn.opties:
        assert "landelijk, uit CBS-cohorttabel 83286NED" in optie["beschrijving"], optie["label"]
        assert "hbo en wo samen" not in optie["beschrijving"], optie["label"]


def test_de_termijn_kent_alleen_4_5_en_7_jaar():
    [termijn] = [d for d in DIPLOMAS.dimensies if d.sleutel == "termijn"]
    assert [o["label"] for o in termijn.opties] == [RENDEMENT_4, RENDEMENT_5, RENDEMENT_7]
    teksten = " ".join(f"{o['label']} {o.get('beschrijving', '')}" for o in termijn.opties).lower()
    assert "nominaal" not in teksten


def test_een_mbo_profiel_vraagt_de_diplomas_na_3_jaar_per_eerstejaars_aanbevolen_en_de_periode():
    """#1336: de rendementsvraag aan het mbo beveelt de maat van het dashboard aan, niet meer het diplomaresultaat; die
    maat telt per instelling, dus alleen met een mbo-instelling in het profiel (#1597)."""
    kaarten = profielvragen(_VRAAG, {"instelling": "ROC van Amsterdam"})
    assert kaarten is not None
    assert [k.slot for k in kaarten] == ["diploma_mbo", "periode"]
    mbo = _kaart(kaarten, "diploma_mbo")
    assert _aanbevolen(mbo) == RENDEMENT_MBO
    assert [o["label"] for o in mbo.opties] == [AANTAL, DIPLOMARESULTAAT, RENDEMENT_MBO]


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten halen hun diploma in het mbo, als diplomaresultaat?",
        "Wat is het rendement van het mbo, als diplomaresultaat?",
        "Hoeveel diploma's in het mbo?",
    ],
)
def test_een_vraag_die_de_mbo_definitie_noemt_vraagt_haar_niet(vraag):
    assert profielnaam(vraag) == "diplomas"
    assert "diploma_mbo" not in sleutels(vraag), vraag


def test_een_rendementsvraag_aan_het_mbo_laat_de_definitie_open():
    assert "diploma_mbo" in sleutels("Wat is het rendement van het mbo?")


def test_een_aantal_aan_het_mbo_houdt_het_aantal_aanbevolen():
    [mbo] = [k for k in vaste_vragen("Wat is het aandeel gediplomeerden in het mbo?") if k.slot == "diploma_mbo"]
    assert _aanbevolen(mbo) == AANTAL


def test_zonder_profiel_komt_de_sector_en_de_rest_via_alleen_bij():
    kaarten = profielvragen(_VRAAG, {})
    assert kaarten is not None
    assert [k.slot for k in kaarten] == ["sector", "termijn", "diploma_mbo", "periode"]
    assert [k.alleen_bij and k.alleen_bij["optie"] for k in kaarten] == [None, HO, MBO, None]
    controleer_vaste_regels(_VRAAG)


def test_het_formulier_van_de_evalcase_heeft_de_termijn_en_beveelt_geen_aantal_aan():
    """De evalcase scope-rendement-formulier: `sleutels: ["termijn"]`, `niet_aanbevolen: ["Aantal"]`."""
    for settings in ({}, {"domein": "HBO"}):
        kaarten = vaste_vragen(_VRAAG, settings)
        assert "termijn" in [k.slot for k in kaarten], settings
        assert all("aantal" not in _aanbevolen(k).lower() for k in kaarten), settings


def test_een_genoemde_termijn_ligt_vast_en_is_geen_periode():
    vraag = "Rendement na 5 jaar in het hbo"
    assert sleutels(vraag) == ["periode"]
    assert periode(Context(vraag)) is None
    [termijn] = [d for d in DIPLOMAS.dimensies if d.sleutel == "termijn"]
    assert termijn.bepaald(Context(vraag)) == RENDEMENT_5
    assert periode(Context("Rendement na 5 jaar in het hbo in 2023")) == ""
    assert periode(Context("Het rendement van de laatste 5 jaar")) == ""


def test_een_aantal_diplomas_vraagt_geen_termijn():
    assert "termijn" not in sleutels("Hoeveel diploma's in het hbo?")
    assert "termijn" not in sleutels("Wat is het aandeel gediplomeerden in het hbo?")


def test_een_vraag_krijgt_een_formulier():
    assert formulier.MAX_RONDES == 1


# ── #1333: de Uitgangspunt-regel na de keuze ──────────────────────────────────

_STAPPEN = [("search_catalog", '{"resultaten": []}')]
_COHORT = [("get_cbs_data", '{"data_key": "cbs:83282NED"}')]


def test_het_uitgangspunt_noemt_bij_ho_landelijk_en_de_populatie_van_de_cohorttabel():
    vraag = f"{_VRAAG} Termijn: {RENDEMENT_5} Periode: Laatste beschikbare jaar"
    regel = uitgangspunt(vraag, "Het rendement is 60%.", _COHORT)
    assert regel is not None and regel.startswith(KOP)
    assert "ho-rendement: landelijk, starters in het ho" in regel and "83282NED" in regel
    assert "bachelorstarters" not in regel


def test_het_uitgangspunt_noemt_bij_mbo_dat_het_diplomaresultaat_geen_rendement_van_starters_is():
    vraag = f"{_VRAAG} Diploma's: {DIPLOMARESULTAAT} Periode: Laatste beschikbare jaar"
    regel = uitgangspunt(vraag, "Het diplomaresultaat is 70%.", _STAPPEN)
    assert regel is not None
    assert "diplomaresultaat" in regel.lower() and "geen rendement van starters" in regel
    assert "bachelorstarters" not in regel


_RENDEMENT_MBO_STAP = [("get_rendement_mbo", '{"instelling": "Curio", "rendement_per_jaar": []}')]


def test_het_uitgangspunt_noemt_bij_de_mbo_maat_de_diplomas_na_3_jaar_per_eerstejaars():
    """#1336: na de keuze en de stap van get_rendement_mbo zegt de regel wat het cijfer is, niet dat het het
    diplomaresultaat is."""
    vraag = f"{_VRAAG} Diploma's: {RENDEMENT_MBO} Periode: Laatste beschikbare jaar"
    regel = uitgangspunt(vraag, "Bij Curio is het 0,62.", _RENDEMENT_MBO_STAP)
    assert regel is not None and regel.startswith(KOP)
    assert "diploma's na 3 jaar per eerstejaars" in regel and "geen cohortrendement" in regel
    assert "diplomaresultaat" not in regel.lower() and "geen rendement van starters" not in regel
    # "na 3 jaar" in het label is geen termijn van het ho-rendement.
    assert "ho-rendement" not in regel


def test_zonder_stap_van_get_rendement_mbo_noemt_het_uitgangspunt_de_mbo_maat_niet():
    vraag = f"{_VRAAG} Diploma's: {RENDEMENT_MBO}"
    regel = uitgangspunt(vraag, "Het diplomaresultaat is 70%.", _STAPPEN)
    assert regel is None or "per eerstejaars" not in regel


def test_de_systeemprompt_laadt_bij_de_mbo_maat_get_rendement_mbo():
    """#1336: de keuze komt als "Diploma's: <label>" in het gesprek; de prompt zegt bij dat label welke tool laadt."""
    prompt = (Path(__file__).parents[1] / "prompts" / "system.md").read_text(encoding="utf-8")
    [regel] = [r for r in prompt.splitlines() if r.startswith("**Rendement van een mbo-instelling:**")]
    assert f'"{RENDEMENT_MBO}"' in regel and "`get_rendement_mbo(instelling)`" in regel
    assert regel.index(RENDEMENT_MBO) < regel.index("`get_rendement_mbo(instelling)`")
    assert "diplomaresultaat, dan `get_mbo_indicatoren`" in regel


def test_een_aantal_diplomas_krijgt_geen_rendementsuitgangspunt():
    vraag = f"{_VRAAG} Diploma's: {AANTAL}"
    assert uitgangspunt(vraag, "Er waren 500 diploma's.", _STAPPEN) is None
    assert uitgangspunt("Hoeveel diploma's gaf het hbo?", "Er waren 500 diploma's.", _STAPPEN) is None


def test_zonder_toolstap_geen_rendementsuitgangspunt():
    assert uitgangspunt(f"{_VRAAG} Termijn: {RENDEMENT_5}", "Ik kan dat niet ophalen.", []) is None


# ── #1334: slagen en studiesucces zijn rendement ──────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten slagen bij ons?",
        "Wat is het studiesucces van onze instelling?",
        "Hoeveel studenten halen hun diploma?",
        "What is the study success of our institution?",
    ],
)
def test_slagen_en_studiesucces_zijn_rendement(vraag):
    assert profielnaam(vraag) == "diplomas"
    assert "termijn" in sleutels(vraag)


def test_uitgereikte_diplomas_blijven_een_aantal():
    vraag = "Hoeveel diploma's werden uitgereikt?"
    assert profielnaam(vraag) == "diplomas"
    assert "termijn" not in sleutels(vraag)
    assert "diploma_ho" not in sleutels(vraag)


def test_een_vraag_zonder_profiel_gaat_naar_het_model():
    vraag = "Hoe goed doen onze studenten het?"
    assert profielnaam(vraag) is None
    assert profielvragen(vraag) is None
    assert vaste_vragen(vraag) == []


# ── #1465: een vraag die de mbo-maat zelf noemt ───────────────────────────────

_MAAT_VRAGEN = [
    "Hoeveel diploma's na 3 jaar per eerstejaars heeft Albeda?",
    "Wat is het rendement per eerstejaars bij Albeda?",
]
_ALBEDA = {"instelling": "Albeda"}


@pytest.fixture
def albeda(monkeypatch):
    register = [*REGISTER, {"naam": "Albeda", "type": "mbo", "aliassen": []}]
    monkeypatch.setattr(scopevraag, "get_all", lambda: register)
    monkeypatch.setattr(instelling, "get_all", lambda: register)


@pytest.mark.parametrize("vraag", _MAAT_VRAGEN)
def test_de_mbo_maat_in_de_vraag_is_het_diplomaprofiel(vraag):
    assert profielnaam(vraag) == "diplomas"


@pytest.mark.parametrize(
    ("vraag", "profiel"),
    [
        ("Hoeveel eerstejaars had Albeda?", "instroom"),
        ("Hoeveel eerstejaars in het hbo?", "instroom"),
        ("Hoeveel eerstejaars vallen uit?", "uitval"),
        ("Hoeveel eerstejaars halen hun diploma?", "instroom"),
    ],
)
def test_eerstejaars_zonder_de_mbo_maat_blijft_instroom_of_uitval(vraag, profiel):
    assert profielnaam(vraag) == profiel


@pytest.mark.parametrize("vraag", _MAAT_VRAGEN)
def test_de_mbo_maat_in_de_vraag_legt_de_mbo_definitie_vast(vraag, albeda):
    kaarten = profielvragen(vraag, _ALBEDA)
    assert kaarten is not None
    assert "diploma_mbo" not in [k.slot for k in kaarten]
    assert "termijn" not in [k.slot for k in kaarten]
    assert diplomas._definitie_mbo(Context(vraag, _ALBEDA)) == RENDEMENT_MBO
    assert diplomas._definitie_mbo(Context(vraag, _ALBEDA)) != AANTAL


def test_de_mbo_maat_zonder_profiel_vraagt_geen_onderwijs():
    """De maat bestaat alleen voor het mbo: zonder profiel of sectorwoord ligt het onderwijs op mbo."""
    vraag = "Hoeveel diploma's na 3 jaar per eerstejaars?"
    assert profielnaam(vraag) == "diplomas"
    assert sleutels(vraag)[:1] != ["sector"]
    assert "diploma_mbo" not in sleutels(vraag)
    assert "diploma_ho" not in sleutels(vraag) and "termijn" not in sleutels(vraag)


@pytest.mark.parametrize("vraag", _MAAT_VRAGEN)
def test_het_uitgangspunt_volgt_ook_als_de_vraag_de_mbo_maat_zelf_noemt(vraag):
    delen = uitgangspunt_delen(vraag, _RENDEMENT_MBO_STAP)
    assert any("per instelling, geen cohortrendement" in deel for deel in delen)
    assert not any("ho-rendement" in deel for deel in delen)


def test_een_aantal_diplomas_krijgt_de_regel_van_de_mbo_maat_niet():
    delen = uitgangspunt_delen("Hoeveel diploma's heeft Albeda?", _RENDEMENT_MBO_STAP)
    assert not any("geen cohortrendement" in deel for deel in delen)


# ── #1569: de tabel van het formulier, en een Uitgangspunt dat bij de selectie past ─────────────────────────────
# Live (#1331): "Wat is het rendement in het wo?" met een termijn laadde in twee van drie runs 83282NED (gefilterd op
# wo-starters, 79%) met een Uitgangspunt over "hbo en wo samen", en in één run 83285NED (77%).

_WO_VRAAG = "Wat is het rendement in het wo?"
_WO_GEKOZEN = f"{_WO_VRAAG} Termijn: {RENDEMENT_5}\nPeriode: Laatste beschikbare jaar"


def _cbs(tabel: str) -> ToolCall:
    args = {"dataset_id": tabel, "selectie": {"dimensies": {}}}
    return ToolCall("c1", "get_cbs_data", json.dumps(args), args)


def _geladen(key: str, filter_: str) -> list[tuple[str, str]]:
    """Een geladen cohorttabel in de store, met de filter van haar laadaanroep zoals tools/cbs.py die bewaart."""
    tabel = key.split(":")[1]
    meta = store.KeyMeta(
        bron="cbs", dataset=tabel, laad=("get_cbs_data", {"dataset_id": tabel, "filters": {"$filter": filter_}})
    )
    store.put(key, pd.DataFrame({"Startjaar": ["2018"], "TotaalGediplomeerden_10": [79.0]}), meta)
    return [("get_cbs_data", json.dumps({"data_key": key}))]


def test_het_formulier_en_de_route_noemen_bij_wo_dezelfde_tabel():
    termijn = _kaart(profielvragen(_WO_VRAAG), "termijn")
    assert all("83285NED" in o["beschrijving"] for o in termijn.opties)
    assert diplomas.cohorttabel(Context(_WO_GEKOZEN)) == "83285NED"

    route = formulierroute.route(_WO_GEKOZEN, {})
    assert route is not None and route.bron == "83285NED" and route.tools == ("get_cbs_data",)
    assert route.geweigerd == {"83282NED", "83286NED"}
    assert "83285NED" in route.stuurtekst and "peilmoment 5 jaar" in route.stuurtekst
    melding = formulierroute.weigering(route, _cbs("83282NED"))
    assert melding is not None and "83285NED" in melding
    assert formulierroute.weigering(route, _cbs("83285NED")) is None


@pytest.mark.parametrize(
    ("vraag", "settings", "tabel"),
    [
        ("Wat is het rendement in het hbo?", {}, "83286NED"),
        (f"Wat is het rendement? Onderwijs: {HO}", {}, "83282NED"),
        (_VRAAG, {"instelling": "Hogeschool van Amsterdam"}, "83286NED"),
        (_VRAAG, {"instelling": "Universiteit Leiden"}, "83285NED"),
    ],
)
def test_de_route_laadt_de_cohorttabel_van_het_formulier(vraag, settings, tabel):
    gekozen = f"{vraag} Termijn: {RENDEMENT_7}"
    assert diplomas.cohorttabel(Context(gekozen, settings)) == tabel
    route = formulierroute.route(gekozen, settings)
    assert route is not None and route.bron == tabel and tabel not in route.geweigerd


def test_zonder_termijn_geen_rendementsroute():
    assert formulierroute.route(f"{_VRAAG} Diploma's: {AANTAL}", {}) is None
    # Een mbo-maat zonder instelling krijgt een eigen route (#1597), maar geen cohorttabel.
    route = formulierroute.route(f"Wat is het rendement? Diploma's: {RENDEMENT_MBO}", {})
    assert route is None or route.bron not in diplomas.COHORTEN
    assert formulierroute.route(f"Wat is het rendement? Diploma's: {RENDEMENT_MBO}", _ROCVA) is None


def test_het_uitgangspunt_noemt_wo_starters_als_83282ned_op_wo_filterde():
    stappen = _geladen(
        "cbs:83282NED:abc",
        "trim(Geslacht) eq 'T001038' and trim(OnderwijssoortStartjaar) eq 'A025297' and trim(Peilmoment) eq 'A041748'",
    )
    delen = uitgangspunt_delen(_WO_GEKOZEN, stappen)
    assert delen == ["ho-rendement: landelijk, starters in het wo (CBS 83282NED)"]
    regel = uitgangspunt(_WO_GEKOZEN, "Het rendement is 79%.", stappen)
    assert regel is not None and "hbo en wo samen" not in regel and "starters in het wo" in regel


def test_het_uitgangspunt_noemt_hbo_en_wo_samen_alleen_als_de_selectie_dat_is():
    zonder_filter = _geladen("cbs:83282NED:def", "trim(Peilmoment) eq 'A041748'")
    assert uitgangspunt_delen(_WO_GEKOZEN, zonder_filter) == [
        "ho-rendement: landelijk, starters in het ho, hbo en wo samen (CBS 83282NED)"
    ]
    beide = _geladen(
        "cbs:83282NED:ghi", "(trim(OnderwijssoortStartjaar) eq 'A025294' or trim(OnderwijssoortStartjaar) eq 'A025297')"
    )
    assert "hbo en wo samen" in uitgangspunt_delen(_WO_GEKOZEN, beide)[0]


def test_het_uitgangspunt_bij_83285ned_noemt_de_wo_starters():
    stappen = _geladen("cbs:83285NED:abc", "trim(Peilmoment) eq 'A041748'")
    assert uitgangspunt_delen(_WO_GEKOZEN, stappen) == ["ho-rendement: landelijk, starters in het wo (CBS 83285NED)"]


# ── #1570: rendement met een ho-instelling in het profiel ─────────────────────
# Live (#1331): HvA in het profiel, "Wat is het rendement van onze instelling?", "Rendement na 5 jaar": drie keer
# `get_rendement_mbo` (een mbo-tool), geen cohorttabel, geen Uitgangspunt, en een slotvraag of het landelijke cijfer
# opgehaald moest worden.

_HVA = {"instelling": "Hogeschool van Amsterdam"}
_HVA_GEKOZEN = f"{_VRAAG} Termijn: {RENDEMENT_5}\nPeriode: Laatste beschikbare jaar"


def test_met_een_hogeschool_in_het_profiel_stuurt_de_route_naar_het_landelijke_cijfer():
    route = formulierroute.route(_HVA_GEKOZEN, _HVA)
    assert route is not None and route.bron == "83286NED"
    assert "geen rendement per instelling" in route.stuurtekst
    assert "Vraag niet of je het cijfer moet ophalen" in route.stuurtekst
    assert route.zonder_tools == {"get_rendement_mbo", "get_mbo_indicatoren"}
    # Zonder instelling zegt de instructie niets over een cijfer per instelling.
    landelijk = formulierroute.route(_WO_GEKOZEN, {})
    assert landelijk is not None and "per instelling" not in landelijk.stuurtekst


def _run(berichten: list[dict], sessie: dict) -> dict:
    meegegeven: dict = {}

    async def nep_loop(history, **kwargs):
        meegegeven.update(kwargs)
        return SimpleNamespace(aborted="tools")

    async def emit(_event):
        pass

    with (
        patch("prompts.instellingsprofiel", return_value=None),
        patch.object(run_module, "tool_loop", nep_loop),
        patch.object(run_module, "vaste_vragen", lambda *a, **k: []),
    ):
        asyncio.run(run_module.run(berichten, session=sessie, emit=emit))
    return meegegeven


def _toolnamen(meegegeven: dict) -> set[str]:
    return {t["function"]["name"] for t in meegegeven["tools"]}


def test_na_de_termijn_krijgt_de_beurt_geen_mbo_tool_en_de_instructie():
    berichten = [
        {"role": "user", "content": _VRAAG},
        {"role": "assistant", "content": ""},
        {"role": "user", "content": f"Termijn: {RENDEMENT_5}\nPeriode: Laatste beschikbare jaar"},
    ]
    sessie = {"clarify_rondes": 1, "clarify_keuzes": [RENDEMENT_5, "Laatste beschikbare jaar"], "chat_settings": _HVA}
    meegegeven = _run(berichten, sessie)

    assert "get_rendement_mbo" not in _toolnamen(meegegeven)
    assert "get_mbo_indicatoren" not in _toolnamen(meegegeven)
    assert "get_cbs_data" in _toolnamen(meegegeven)
    beurt = meegegeven["system"][0]["content"][-1]["text"]
    assert "83286NED" in beurt and "geen rendement per instelling" in beurt
    assert "Geweigerd" in meegegeven["weiger"](_cbs("83282NED"), [])


def test_zonder_formulier_blijft_de_toolset_zoals_hij_was():
    meegegeven = _run([{"role": "user", "content": "Wat is het rendement van Curio?"}], {"chat_settings": {}})
    assert "get_rendement_mbo" in _toolnamen(meegegeven)
    assert meegegeven["weiger"] is None


def test_het_uitgangspunt_staat_er_na_de_cohorttabel_met_de_instelling_in_het_profiel():
    stappen = _geladen("cbs:83286NED:abc", "trim(Peilmoment) eq 'A041748'")
    regel = uitgangspunt(
        _HVA_GEKOZEN, "Landelijk heeft 61% na 5 jaar een hbo-diploma; per instelling is er geen cijfer.", stappen
    )
    assert regel is not None and regel.startswith(KOP)
    assert "ho-rendement: landelijk, starters in het hbo, ook associate degree (CBS 83286NED)" in regel


# ── De sector in de vraag gaat voor die van het profiel ───────────────────────
# Live: profiel Hogeschool van Amsterdam, "Wat is het rendement in het wo?": de termijnopties noemden 83282NED (hbo en wo
# samen), en per run kwam er een ander getal.


@pytest.mark.parametrize(
    ("vraag", "settings", "tabel"),
    [
        ("Wat is het rendement in het wo?", _HVA, "83285NED"),
        ("Wat is het rendement in het hbo?", {"instelling": "Universiteit Leiden"}, "83286NED"),
        ("Wat is het rendement in het wo?", {"domein": "hbo"}, "83285NED"),
        ("Wat is het rendement bij de Universiteit Leiden?", _HVA, "83285NED"),
        # Zonder sector in de vraag beslist het profiel nog.
        (_VRAAG, _HVA, "83286NED"),
        (_VRAAG, {"domein": "wo"}, "83285NED"),
        # Beide in de vraag: hbo en wo samen, ook met een profiel.
        ("Wat is het rendement in het hbo en het wo?", _HVA, "83282NED"),
    ],
)
def test_de_sector_in_de_vraag_gaat_voor_het_profiel(vraag, settings, tabel):
    ctx = Context(vraag, settings)
    assert diplomas.cohorttabel(ctx) == tabel
    assert all(f"CBS-cohorttabel {tabel}" in o["beschrijving"] for o in diplomas._termijn_opties(ctx))
    termijn = _kaart(profielvragen(vraag, settings), "termijn")
    assert all(f"CBS-cohorttabel {tabel}" in o["beschrijving"] for o in termijn.opties)
    route = formulierroute.route(f"{vraag} Termijn: {RENDEMENT_5}", settings)
    assert route is not None and route.bron == tabel


def test_een_filter_op_de_startsoort_in_query_data_geeft_dezelfde_populatie_als_in_de_lading():
    """Een lading van 83282NED zonder filter, daarna `query_data` op de wo-starters: het Uitgangspunt noemt de
    wo-starters, zoals bij een filter in de lading zelf."""
    from tools.query import query_data

    sleutel = "cbs:83282NED:qd1"
    meta = store.KeyMeta(
        bron="cbs",
        dataset="83282NED",
        laad=("get_cbs_data", {"dataset_id": "83282NED", "filters": {"$filter": "trim(Peilmoment) eq 'A041748'"}}),
    )
    store.put(
        sleutel,
        pd.DataFrame(
            {
                "OnderwijssoortStartjaar": ["T001072", "A025294", "A025297"],
                "Startjaar": ["2018", "2018", "2018"],
                "TotaalGediplomeerden_10": [61.0, 52.0, 79.0],
            }
        ),
        meta,
    )
    geladen = [("get_cbs_data", json.dumps({"data_key": sleutel}))]
    assert uitgangspunt_delen(_WO_GEKOZEN, geladen) == [
        "ho-rendement: landelijk, starters in het ho, hbo en wo samen (CBS 83282NED)"
    ]

    for filters in ({"OnderwijssoortStartjaar": "A025297"}, {"OnderwijssoortStartjaar__in": ["A025297"]}):
        resultaat = query_data(sleutel, filters=filters)
        afgeleid = json.loads(resultaat)["data_key"]
        assert _startsoort(afgeleid) == "wo"
        assert _populatie("83282NED", afgeleid) == "starters in het wo"
        stappen = [*geladen, ("query_data", resultaat)]
        assert uitgangspunt_delen(_WO_GEKOZEN, stappen) == [
            "ho-rendement: landelijk, starters in het wo (CBS 83282NED)"
        ]

    # Een selectie die de kolom weglaat, houdt de populatie van haar filter.
    resultaat = query_data(sleutel, filters={"OnderwijssoortStartjaar": "A025294"}, columns=["TotaalGediplomeerden_10"])
    assert _startsoort(json.loads(resultaat)["data_key"]) == "hbo"
    # Hbo en wo samen gefilterd: geen één soort.
    resultaat = query_data(sleutel, filters={"OnderwijssoortStartjaar__in": ["A025294", "A025297"]})
    assert _startsoort(json.loads(resultaat)["data_key"]) is None


# ── Een mbo-rendement zonder instelling ───────────────────────────────────────
# Live: leeg profiel, "Wat is het rendement van onze instelling?", Mbo: aanbevolen stond "Diploma's na 3 jaar per
# eerstejaars" (per instelling), en het antwoord vroeg daarna welke instelling.


@pytest.mark.parametrize("settings", [{}, {"domein": "mbo"}, _HVA])
def test_zonder_mbo_instelling_is_de_maat_per_eerstejaars_niet_de_aanbeveling(settings):
    kaarten = profielvragen(_VRAAG, settings)
    assert kaarten is not None
    mbo = _kaart(kaarten, "diploma_mbo") if "diploma_mbo" in [k.slot for k in kaarten] else None
    if mbo is not None:
        assert _aanbevolen(mbo) != RENDEMENT_MBO, settings
        assert "aantal" not in _aanbevolen(mbo).lower(), settings
    assert diplomas._aanbeveling_mbo(Context(_VRAAG, settings)) != RENDEMENT_MBO
    assert diplomas._aanbeveling_mbo(Context("Wat is het rendement in het mbo?", settings)) != RENDEMENT_MBO


@pytest.mark.parametrize(
    ("vraag", "settings"),
    [
        (_VRAAG, _ROCVA),
        ("Wat is het rendement van ROC van Amsterdam?", {}),
        ("Wat is het rendement in het mbo?", _ROCVA),
    ],
)
def test_met_een_mbo_instelling_blijft_de_maat_per_eerstejaars_de_aanbeveling(vraag, settings):
    mbo = _kaart(profielvragen(vraag, settings), "diploma_mbo")
    assert _aanbevolen(mbo) == RENDEMENT_MBO


@pytest.mark.parametrize("keuze", [DIPLOMARESULTAAT, RENDEMENT_MBO])
def test_een_maat_per_instelling_zonder_instelling_geeft_een_landelijk_getal_en_geen_wedervraag(keuze):
    gekozen = f"{_VRAAG} Onderwijs: {MBO}\nDiploma's: {keuze}\nPeriode: Laatste beschikbare jaar"
    for settings in ({}, {"domein": "mbo"}, _HVA):
        route = formulierroute.route(gekozen, settings)
        assert route is not None, settings
        assert route.bron == "85356NED" and route.tools == ("get_cbs_data",)
        assert "landelijk" in route.stuurtekst and "85356NED" in route.stuurtekst
        assert "Vraag niet welke instelling" in route.stuurtekst
        assert route.zonder_tools == {"get_rendement_mbo", "get_mbo_indicatoren"}
    # Met een mbo-instelling in het profiel of de vraag loopt de maat per instelling gewoon.
    assert formulierroute.route(gekozen, _ROCVA) is None
    assert formulierroute.route(f"{gekozen} ROC van Amsterdam", {}) is None


def test_na_een_maat_per_instelling_zonder_instelling_krijgt_de_beurt_de_route():
    berichten = [
        {"role": "user", "content": _VRAAG},
        {"role": "assistant", "content": ""},
        {
            "role": "user",
            "content": f"Onderwijs: {MBO}\nDiploma's: {DIPLOMARESULTAAT}\nPeriode: Laatste beschikbare jaar",
        },
    ]
    sessie = {"clarify_rondes": 1, "clarify_keuzes": [MBO, DIPLOMARESULTAAT, "Laatste beschikbare jaar"]}
    meegegeven = _run(berichten, sessie)
    assert "get_mbo_indicatoren" not in _toolnamen(meegegeven)
    assert "get_rendement_mbo" not in _toolnamen(meegegeven)
    beurt = meegegeven["system"][0]["content"][-1]["text"]
    assert "85356NED" in beurt and "Vraag niet welke instelling" in beurt


# ── Een vergelijking per opleiding uit de Studiekeuzedatabase: geen termijn ───
# Live: "Zet de bachelor Psychologie aan alle universiteiten naast elkaar: …" kreeg de CBS-termijnvraag, en de eerste
# zin ging over het landelijke rendement in plaats van over Psychologie per universiteit.

_PSYCHOLOGIE = (
    "Zet de bachelor Psychologie aan alle universiteiten naast elkaar: NSE-oordeel, doorstroom naar jaar 2 en "
    "diplomarendement."
)


@pytest.mark.parametrize(
    "vraag",
    [
        _PSYCHOLOGIE,
        "Wat is het diplomarendement van de bachelor Psychologie in Leiden?",
        "Vergelijk het NSE-oordeel en het rendement van B Rechtsgeleerdheid bij de universiteiten.",
        "Wat is het diplomarendement van Psychologie volgens de Studiekeuzedatabase?",
    ],
)
def test_een_vergelijking_per_opleiding_vraagt_geen_termijn(vraag):
    kaarten = profielvragen(vraag, {})
    assert kaarten is not None and "termijn" not in [k.slot for k in kaarten], vraag
    assert "termijn" not in sleutels(vraag), vraag
    assert "termijn" not in sleutels(vraag, _HVA), vraag


@pytest.mark.parametrize(
    "vraag",
    ["Wat is het rendement in het wo?", "Wat is het rendement van de universiteiten?", _VRAAG],
)
def test_een_rendementsvraag_zonder_opleiding_houdt_de_termijn(vraag):
    assert "termijn" in sleutels(vraag), vraag
