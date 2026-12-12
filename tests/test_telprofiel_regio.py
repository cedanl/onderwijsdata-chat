"""Een regio in de vraag legt de regio van een telvraagprofiel vast (#1610), ook een ROA-regio met koppelteken."""

import pytest

from agent.scopevraag import _eigennaam
from agent.telprofielen.bepaald import regio
from agent.telprofielen.motor import Context
from agent.vaste_vragen import vaste_vragen
from tests.telprofiel_hulp import sleutels, zet_register
from tests.test_tools_arbeidsmarkt import _ROA_REGIOS


@pytest.fixture(autouse=True)
def register(monkeypatch):
    zet_register(monkeypatch)


def _vraag(plaats: str) -> str:
    return f"Hoe is het arbeidsmarktperspectief tot 2030 voor mbo niveau 2 techniek in {plaats}?"


@pytest.mark.parametrize("plaats", [*_ROA_REGIOS, "Groot-Amsterdam"])
def test_elke_roa_regio_in_de_vraag_legt_de_regio_vast(plaats):
    assert regio(Context(_vraag(plaats))) == ""


def test_een_vraag_zonder_plaats_laat_de_regio_open():
    assert regio(Context("Hoe is het arbeidsmarktperspectief tot 2030 voor mbo niveau 2 techniek?")) is None


@pytest.mark.parametrize("plaats", ["Groot-Amsterdam", "Midden-Utrecht", "Zaanstreek/Waterland"])
def test_een_roa_regio_met_koppelteken_krijgt_geen_regiovraag(plaats):
    assert vaste_vragen(_vraag(plaats)) == []
    assert "regio" not in sleutels(_vraag(plaats))


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten volgen mbo-4 in 2024?",
        "Hoeveel studenten volgen een Mbo-4 opleiding?",  # een niveau met een hoofdletter is geen plaats
        "Hoeveel studenten volgen een Mbo-3/4 opleiding?",
        "Hoeveel hbo-studenten zijn er?",
    ],
)
def test_een_niveau_met_koppelteken_is_geen_eigennaam(vraag):
    assert not _eigennaam(vraag)


@pytest.mark.parametrize(
    "vraag",
    ["Hoe is het in Midden-Utrecht?", "Hoe is het in Noordoost-Brabant?", "Hoe is het in Zaanstreek/Waterland?"],
)
def test_een_samengestelde_plaatsnaam_is_een_eigennaam(vraag):
    assert _eigennaam(vraag)
