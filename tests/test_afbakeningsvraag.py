"""Een kale telling krijgt een onderwijsvraag, en een vraag krijgt hoogstens één formulier (#1306, #1308).

"Hoeveel studenten?" noemt geen instelling, sector of gebied: het model koos dan stilzwijgend een afbakening. Code vraagt
nu eerst waarvoor het aantal is (de dimensie `sector` van het profiel studenten, agent/telprofielen/studenten.py; eerder de
afbakeningsvraag, #932). Alle open vragen staan samen in één formulier; na het antwoord komt er geen tweede, ook niet voor
een vraag die nog open is.
"""

import asyncio
import importlib
from unittest.mock import patch

import pytest

from agent import scopevraag as module
from agent.scopevraag import Kaart
from agent.telprofielen import afbakening, profielvragen
from agent.telprofielen.studenten import LANDELIJK, PER_SECTOR
from agent.vaste_vragen import vaste_vragen
from data.arbeidsmarkt import SECTOR_INDELING, load_sector_indeling
from tools import instelling


def _eerste_kaart(vraag: str, settings: dict | None = None) -> Kaart | None:
    """Het eerste open slot in het formulier (#1306), of None als code niets vraagt."""
    kaarten = vaste_vragen(vraag, settings)
    return kaarten[0] if kaarten else None


def _sector_kaart(vraag: str, settings: dict | None = None) -> Kaart | None:
    """De onderwijsvraag van het profiel studenten (voorheen de afbakeningskaart), of None als de vraag haar niet krijgt."""
    return next((k for k in vaste_vragen(vraag, settings) if k.slot == "sector"), None)


_REGISTER = [
    {"naam": "Hogeschool Utrecht", "type": "hbo", "aliassen": ["HU"]},
    {"naam": "Universiteit Utrecht", "type": "wo", "aliassen": ["UU"]},
    {"naam": "Rijksuniversiteit Groningen", "type": "wo", "aliassen": ["RUG"]},
]


@pytest.fixture(autouse=True)
def register(monkeypatch):
    monkeypatch.setattr(module, "get_all", lambda: _REGISTER)
    monkeypatch.setattr(instelling, "get_all", lambda: _REGISTER)


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten?",
        "hoeveel studenten zijn er",
        "Hoeveel studenten zijn er in 2023?",
        "Wat is het aantal studenten?",
        "Hoeveel leerlingen volgen informatica?",
    ],
)
def test_een_kale_telling_vraagt_waarvoor_het_aantal_is(vraag):
    kaart = _sector_kaart(vraag)
    assert kaart is not None
    assert [o["label"] for o in kaart.opties][:2] == [LANDELIJK, PER_SECTOR]
    assert kaart.opties[0]["aanbevolen"] is True
    assert "'Anders'" in kaart.vraag  # een instelling of regio vul je daar in


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten heeft de RUG?",  # instelling
        "Hoeveel studenten heeft de HU?",
        "Hoeveel hbo-studenten zijn er?",  # sector
        "Hoeveel studenten volgen een mbo-opleiding?",
        "Hoeveel ingeschrevenen had het hoger onderwijs in 2023/24?",  # ho is hbo en wo samen
        "Hoeveel studenten volgen wetenschappelijk onderwijs?",
        "Hoeveel leerlingen zaten er in 2022 in groep 8?",  # po: de poort ervoor laat hem na een ho-vraag door
        "Hoeveel leerlingen zitten er op de basisschool?",
        "Hoeveel studenten zijn er landelijk?",
        "Hoeveel studenten zijn er in Nederland?",
        "Hoeveel studenten zijn er per provincie?",
        "Hoeveel studenten volgen Informatica?",  # een eigennaam midden in de zin
        "Hoeveel studenten wonen in Zwolle?",
        "Wat kost het collegegeld?",  # geen telling van personen
        "Hoeveel kost een opleiding?",
        "Welke datasets zijn er over studenten?",
        "studentenwelzijn",
    ],
)
def test_een_vraag_met_afbakening_of_zonder_telling_krijgt_geen_onderwijsvraag(vraag):
    assert _sector_kaart(vraag) is None


# Live-audit L-02 (#1021): wie zelf een dataset noemt, koos de data al; de kaart "Landelijk of per sector?" past niet.
_DATASETVRAGEN = [
    "Hoeveel studenten staan er in de dataset 'studentenwelzijn_2025'?",
    "Zoek in de catalogus naar het aantal studenten in studentenwelzijn_2025",
    "Hoeveel studenten staan er in dataset 85421NED?",
    "Hoeveel studenten staan er in 80040ned?",  # een CBS-ID in kleine letters
    "Hoeveel studenten staan er in p01hoinges?",  # een DUO-ID
    "Hoeveel studenten staan er in cbs:85423NED?",  # met bronvoorvoegsel
    "Hoeveel studenten staan er in wi-2021?",  # een ID uit de catalogus met een streepje
    "Hoeveel studenten staan er in abc12345?",  # een onbekend ID
    "Hoeveel studenten staan er in de Datasets?",
]


@pytest.mark.parametrize("vraag", _DATASETVRAGEN)
def test_een_vraag_met_een_dataset_krijgt_geen_onderwijsvraag(vraag):
    assert _sector_kaart(vraag) is None


@pytest.mark.parametrize("vraag", _DATASETVRAGEN)
def test_een_vraag_met_een_dataset_krijgt_geen_kaart_van_welk_slot_ook(vraag):
    assert _eerste_kaart(vraag) is None


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten zijn er in 2023?",  # een jaartal is geen ID
        "Hoeveel studenten zijn er in 2023/24?",
        "Hoeveel studenten zijn er?",
        "Hoeveel 2e-jaars studenten zijn er?",  # letters en een cijfer, maar geen ID-vorm en niet in de catalogus
    ],
)
def test_een_jaartal_of_telling_zonder_dataset_houdt_de_onderwijsvraag(vraag):
    assert _slot(_sector_kaart(vraag)) == "sector"


def test_een_gewoon_woord_dat_een_rio_id_is_houdt_de_kaart():
    assert _slot(_eerste_kaart("Hoeveel studenten hebben erkenningen?")) == "sector"


def test_de_andere_slots_blijven_zonder_dataset():
    assert _slot(_eerste_kaart("Hoeveel studenten heeft Utrecht?")) == "scope"
    assert _slot(_eerste_kaart("Hoeveel studenten?")) == "sector"


def test_het_profiel_bepaalt_de_afbakening():
    assert _sector_kaart("Hoeveel studenten?", {"instelling": "Hogeschool Utrecht"}) is None
    assert _sector_kaart("Hoeveel studenten?", {"domein": "mbo"}) is None
    assert _sector_kaart("Hoeveel studenten?", {"domein": "iets anders"}) is not None


def _slot(kaart: Kaart | None) -> str:
    assert kaart is not None
    return kaart.slot


def test_scopevraag_vraagt_de_afbakening_na_scope_en_maat():
    assert _slot(_eerste_kaart("Hoeveel studenten?")) == "sector"
    assert _slot(_eerste_kaart("Hoeveel studenten heeft Utrecht?")) == "scope"


def test_de_gekozen_afbakening_sluit_de_vraag_ook_zonder_geheugen():
    for keuze in (LANDELIJK, PER_SECTOR):
        assert _sector_kaart(f"Hoeveel studenten? {keuze}") is None


def test_de_kaart_heeft_twee_tot_vier_opties_met_een_label():
    kaart = _sector_kaart("Hoeveel studenten?")
    assert isinstance(kaart, Kaart) and 2 <= len(kaart.opties) <= 4 and all("label" in o for o in kaart.opties)


# --- de beurt: meerdere kaarten achter elkaar ---------------------------------------------------


def _beurt(messages: list[dict], session: dict, events: list[dict] | None = None) -> tuple[str, list[dict]]:
    """Een beurt zonder model; `events` krijgt de events ook als het model toch wordt aangeroepen."""
    run_module = importlib.import_module("agent.run")
    events = [] if events is None else events

    async def emit(event):
        events.append(event)

    async def geen_model(*args, **kwargs):
        raise AssertionError("het model is aangeroepen")

    with (
        patch.object(run_module, "tool_loop", geen_model),
        patch.object(run_module, "build_system", lambda *a, **k: []),
    ):
        tekst = asyncio.run(run_module.run(messages, session, emit))
    return tekst, events


def test_de_beurt_stelt_de_afbakeningskaart_zonder_het_model():
    session = {"chat_settings": {}, "clarify_rondes": 0}
    messages = [{"role": "user", "content": "Hoeveel studenten?"}]
    tekst, events = _beurt(messages, session)
    assert tekst == ""
    assert [e["type"] for e in events] == ["clarification"]
    assert [v["sleutel"] for v in events[0]["vragen"]] == ["sector", "telling", "vorm", "leerweg", "periode"]
    assert events[0]["vast"] is True
    assert messages[-1]["role"] == "assistant" and events[0]["vragen"][0]["vraag"] in messages[-1]["content"]


def test_na_de_gekozen_afbakening_gaat_de_vraag_naar_het_model():
    session = {"chat_settings": {}, "clarify_rondes": 1}
    messages = [
        {"role": "user", "content": "Hoeveel studenten?"},
        {"role": "assistant", "content": "Waarvoor wil je het aantal?"},
        {"role": "user", "content": "Landelijk: mbo, hbo en wo samen"},
    ]
    with pytest.raises(AssertionError, match="het model is aangeroepen"):
        _beurt(messages, session)


def test_na_het_formulier_komt_geen_tweede_ook_niet_voor_een_open_slot():
    """Eén formulier per vraag (#1306): wat na de keuzes nog open is, wordt een aanname van het model."""
    session = {"chat_settings": {}, "clarify_rondes": 1}
    messages = [
        {"role": "user", "content": "Hoeveel studenten heeft Utrecht?"},
        {"role": "assistant", "content": "Welke instroom bedoel je?"},
        {"role": "user", "content": "Instroom: Ook masters: landelijk per hbo en wo (CBS 85422NED)"},
    ]
    with pytest.raises(AssertionError, match="het model is aangeroepen"):
        _beurt(messages, session)


def test_hetzelfde_slot_wordt_niet_twee_keer_gevraagd():
    session = {"chat_settings": {}, "clarify_rondes": 1}
    messages = [
        {"role": "user", "content": "Hoeveel studenten heeft Utrecht?"},
        {"role": "assistant", "content": "Over welke 'Utrecht' gaat je vraag?"},
        {"role": "user", "content": "Studenten die in Utrecht wonen (gemeente of provincie)"},
    ]
    with pytest.raises(AssertionError, match="het model is aangeroepen"):
        _beurt(messages, session)


def test_na_drie_rondes_vraagt_code_niets_meer():
    session = {"chat_settings": {}, "clarify_rondes": 3, "clarify_slots": []}
    messages = [{"role": "user", "content": "Hoeveel studenten?"}]
    with pytest.raises(AssertionError, match="het model is aangeroepen"):
        _beurt(messages, session)


# --- #1049: de kaart alleen als een van haar opties de vraag afbakent -----------------------------

_WAAROM_TECHNIEK = "Hoe komt het dat het aantal eerstejaars in de techniek daalt?"


def test_een_waarom_vraag_over_een_studierichting_krijgt_geen_onderwijsvraag():
    assert profielvragen(_WAAROM_TECHNIEK) is None
    assert _sector_kaart(_WAAROM_TECHNIEK) is None


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten techniek zijn er?",
        "Hoeveel studenten in technische opleidingen zijn er?",
        "Hoeveel studenten economie?",  # een ho-onderdeel
        "Hoeveel studenten gezondheidszorg zijn er?",
        "Hoeveel deelnemers zorg en welzijn?",  # een mbo-sector
        "Hoeveel studenten ICT zijn er?",  # korte vormen
        "Hoeveel studenten volgen een opleiding in de zorg?",
        "Hoeveel studenten groen zijn er?",
        "Hoeveel studenten onderwijs zijn er?",
    ],
)
def test_een_studierichting_telt_als_afbakening(vraag):
    assert _sector_kaart(vraag) is None


def test_elke_sector_uit_de_indeling_telt_als_afbakening():
    """De domeinen komen uit `_indelingen` in data/sector_cluster_mapping.json, geschreven zoals een gebruiker dat doet."""
    namen = sorted(SECTOR_INDELING)
    assert {"TECHNIEK", "ECONOMIE", "Zorg en welzijn", "Techniek en procesindustrie"} <= set(namen)
    for naam in namen:
        vraag = f"Hoeveel studenten {naam.replace('_', ' ').lower()}?"
        assert _sector_kaart(vraag) is None, vraag


@pytest.mark.parametrize(
    ("waarom", "telling"),
    [
        ("Waarom daalt het aantal studenten?", "Daalt het aantal studenten?"),
        ("Wat is de oorzaak van het dalende aantal studenten?", "Wat is het dalende aantal studenten?"),
        ("Hoe kan het dat het aantal studenten daalt?", "Hoeveel studenten zijn er?"),
        ("Wat is de verklaring voor het aantal studenten?", "Wat is het aantal studenten?"),
    ],
)
def test_een_waarom_vraag_krijgt_geen_onderwijsvraag_een_telling_wel(waarom, telling):
    assert _sector_kaart(waarom) is None
    assert _slot(_sector_kaart(telling)) == "sector"


def test_zonder_leesbare_indeling_blijven_de_korte_vormen(monkeypatch, tmp_path):
    kapot = tmp_path / "kapot.json"
    kapot.write_text("{geen json")
    for pad in (tmp_path / "weg.json", kapot):
        assert load_sector_indeling(pad) == {}
        monkeypatch.setattr(afbakening, "_DOMEIN", afbakening.domeinpatroon(load_sector_indeling(pad)))
        assert _slot(_sector_kaart("Hoeveel studenten?")) == "sector"
        assert _sector_kaart("Hoeveel studenten techniek?") is None
        assert _sector_kaart("Hoeveel studenten ICT?") is None


def test_de_beurt_stuurt_een_waarom_vraag_zonder_kaart_naar_het_model():
    session: dict = {"chat_settings": {}, "clarify_rondes": 0}
    events: list[dict] = []
    with pytest.raises(AssertionError, match="het model is aangeroepen"):
        _beurt([{"role": "user", "content": _WAAROM_TECHNIEK}], session, events)
    assert [e for e in events if e["type"] == "clarification"] == []  # geen enkele kaart
