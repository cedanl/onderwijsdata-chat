"""Het profiel prognose en aansluiting op de arbeidsmarkt, ROA (#1308): kaal, half gevuld en volledig."""

import pytest

from agent.telprofielen import prognose as profielmodule
from agent.telprofielen.prognose import PROGNOSE, PROGNOSE_2030, SCHOOLVERLATERS
from agent.vaste_vragen import vaste_vragen
from tests.telprofiel_hulp import controleer_profiel, controleer_vaste_regels, profielnaam, sleutels, zet_register


@pytest.fixture(autouse=True)
def register(monkeypatch):
    zet_register(monkeypatch)


# ── Kaal: "Wat zegt ROA over de arbeidsmarkt?" ────────────────────────────────

_KAAL = "Wat zegt ROA over de arbeidsmarkt?"


def test_kaal_geeft_onderwerp_indeling_en_regio():
    kaarten = vaste_vragen(_KAAL)
    assert [k.slot for k in kaarten] == ["onderwerp", "indeling", "regio"]
    assert [k.alleen_bij and k.alleen_bij["optie"] for k in kaarten] == [None, None, PROGNOSE_2030]


def test_kaal_houdt_de_vaste_regels_aan():
    controleer_vaste_regels(_KAAL)
    controleer_profiel(PROGNOSE)


# ── Half gevuld ───────────────────────────────────────────────────────────────


def test_een_prognose_in_de_vraag_kiest_het_onderwerp_en_laat_de_regio_los():
    kaarten = vaste_vragen("Wat is het arbeidsmarktperspectief?")
    assert [k.slot for k in kaarten] == ["indeling", "regio"]
    assert kaarten[1].alleen_bij is None


def test_schoolverlaters_in_de_vraag_kiest_de_sis_en_laat_de_regio_vallen():
    assert sleutels("Wat doen schoolverlaters nu?") == ["indeling"]


def test_een_niveau_of_een_sector_in_de_vraag_laat_de_indeling_weg():
    assert sleutels("Wat is de arbeidsmarktprognose voor bachelors?") == ["regio"]
    assert sleutels("Wat zijn de baankansen in de zorg?") == ["regio"]


def test_een_regio_in_de_vraag_laat_de_regio_weg():
    assert sleutels("Wat is de arbeidsmarktprognose tot 2030 per provincie?") == ["indeling"]


# ── Volledig ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat is de arbeidsmarktprognose voor bachelors landelijk?",
        "Wat doen schoolverlaters van de techniek nu?",
    ],
)
def test_een_volledig_afgebakende_vraag_krijgt_geen_formulier(vraag):
    assert vaste_vragen(vraag) == []


# ── Met een gevuld profiel ────────────────────────────────────────────────────


def test_een_instelling_of_sector_in_het_profiel_bepaalt_geen_dimensie_want_roa_kent_geen_instellingen():
    kaal = sleutels(_KAAL)
    assert sleutels(_KAAL, {"instelling": "Hogeschool van Amsterdam"}) == kaal
    assert sleutels(_KAAL, {"domein": "mbo"}) == kaal


# ── Herkenning ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat zegt ROA over de arbeidsmarkt?",
        "Wat is het arbeidsmarktperspectief?",
        "Wat zijn de baankansen voor verpleegkundigen?",
        "Wat is de prognose voor de arbeidsmarkt?",
        "Wat doen schoolverlaters nu?",
        "Wat is de SIS?",
    ],
)
def test_het_profiel_herkent_prognose_en_schoolverlaters(vraag):
    assert profielnaam(vraag) == "prognose"


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat is de studentenprognose voor het mbo?",  # een prognose van DUO, geen arbeidsmarkt
        "Wat is de prognose van het aantal studenten in 2030?",
        "Hoe is de arbeidsmarkt?",
        "Hoeveel vsv'ers zijn er? Het zijn voortijdig schoolverlaters.",
    ],
)
def test_een_andere_vraag_krijgt_het_prognoseprofiel_niet(vraag):
    assert profielnaam(vraag) != "prognose"


def test_de_opties_van_het_onderwerp_zijn_de_twee_onderdelen_van_get_roa_benchmark():
    [kaart] = [k for k in vaste_vragen(_KAAL) if k.slot == "onderwerp"]
    assert [o["label"] for o in kaart.opties] == [PROGNOSE_2030, SCHOOLVERLATERS]


def test_de_moduledocstring_noemt_wat_bewust_ontbreekt():
    assert "Bewust niet als optie" in (profielmodule.__doc__ or "")
