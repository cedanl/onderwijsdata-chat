"""Het profiel vacatures (#1308): kaal, half gevuld en volledig."""

import pytest

from agent.telprofielen import vacatures as profielmodule
from agent.telprofielen.vacatures import ONTSTAAN, STAND, VACATURES
from agent.vaste_vragen import vaste_vragen
from tests.telprofiel_hulp import controleer_profiel, controleer_vaste_regels, profielnaam, sleutels, zet_register


@pytest.fixture(autouse=True)
def register(monkeypatch):
    zet_register(monkeypatch)


# ── Kaal: "Hoeveel vacatures zijn er?" ────────────────────────────────────────


def test_kaal_geeft_de_definitie_en_per_definitie_uitsplitsing_en_periode():
    kaarten = vaste_vragen("Hoeveel vacatures zijn er?")
    assert [k.slot for k in kaarten] == [
        "vacatures",
        "uitsplitsing_stand",
        "uitsplitsing_ontstaan",
        "periode_stand",
        "periode_ontstaan",
    ]
    assert [k.alleen_bij and k.alleen_bij["optie"] for k in kaarten] == [None, STAND, ONTSTAAN, STAND, ONTSTAAN]


def test_kaal_houdt_de_vaste_regels_aan_met_drie_vragen_tegelijk():
    controleer_vaste_regels("Hoeveel vacatures zijn er?")
    controleer_profiel(VACATURES)


def test_er_is_geen_regio_want_de_stand_is_per_provincie_en_de_stroom_landelijk():
    assert "regio" not in sleutels("Hoeveel vacatures zijn er?")


# ── Half gevuld ───────────────────────────────────────────────────────────────


def test_openstaand_of_een_provincie_in_de_vraag_kiest_de_stand():
    kaarten = vaste_vragen("Hoeveel openstaande vacatures zijn er in Gelderland?")
    assert [k.slot for k in kaarten] == ["uitsplitsing_stand", "periode_stand"]
    assert all(k.alleen_bij is None for k in kaarten)


def test_een_beroep_of_ontstaan_in_de_vraag_kiest_de_stroom():
    assert sleutels("Hoeveel vacatures ontstonden er?") == ["uitsplitsing_ontstaan", "periode_ontstaan"]
    assert sleutels("Hoeveel vacatures zijn er per beroep?") == ["periode_ontstaan"]


def test_een_periode_in_de_vraag_valt_weg_ook_een_kwartaal():
    assert "periode_ontstaan" not in sleutels("Hoeveel vacatures ontstonden er in 2023?")
    assert "periode_stand" not in sleutels("Hoeveel openstaande vacatures waren er in het laatste kwartaal?")
    assert "periode_stand" not in sleutels("Hoeveel openstaande vacatures zijn er in Q2?")


# ── Volledig ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel vacatures per beroep ontstonden er in 2023?",
        "Hoeveel openstaande vacatures per bedrijfstak waren er in het laatste kwartaal in Utrecht?",
        "Hoeveel vacatures stonden er in mei 2023 volgens UWV open?",  # het archief krijgt geen formulier
    ],
)
def test_een_volledig_afgebakende_vraag_krijgt_geen_formulier(vraag):
    assert vaste_vragen(vraag) == []


# ── Met een gevuld profiel ────────────────────────────────────────────────────


def test_een_instelling_of_sector_in_het_profiel_bepaalt_geen_dimensie():
    kaal = sleutels("Hoeveel vacatures zijn er?")
    assert sleutels("Hoeveel vacatures zijn er?", {"instelling": "ROC van Amsterdam"}) == kaal
    assert sleutels("Hoeveel vacatures zijn er?", {"domein": "hbo"}) == kaal


# ── Herkenning ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag", ["Hoeveel vacatures zijn er?", "Wat is het aantal openstaande vacatures?", "Vacatures in de zorg"]
)
def test_het_profiel_herkent_vacatures(vraag):
    assert profielnaam(vraag) == "vacatures"


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoe is de arbeidsmarkt?",
        "Hoeveel studenten?",
        "Wat is het arbeidsmarktperspectief?",
        "Wat is de studentenprognose?",
        "Waarom zijn er zoveel vacatures?",  # een waarom-vraag zoekt een verklaring
    ],
)
def test_een_andere_vraag_krijgt_het_vacatureprofiel_niet(vraag):
    assert profielnaam(vraag) != "vacatures" or vaste_vragen(vraag) == []


def test_de_moduledocstring_noemt_wat_bewust_ontbreekt():
    assert "Bewust niet als optie" in (profielmodule.__doc__ or "")
