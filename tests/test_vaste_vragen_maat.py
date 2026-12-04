"""Geen maatkaart naast een telvraagprofiel (#1378).

"Studiesucces" kreeg een maatkaart met catalogusrecords (zoals CBS 85425NED, zonder rendement) naast de vragen van het
profiel diploma's en rendement. Die twee spraken elkaar tegen. Herkent een profiel de vraag, dan staan alleen de
vragen van het profiel in het formulier; een kort thema zonder profiel houdt de maatkaart.
"""

from unittest.mock import patch

import pytest

from agent import vaste_vragen as module
from agent.scopevraag import Kaart
from tests.telprofiel_hulp import sleutels, zet_register

# Twee catalogusrecords: genoeg voor een maatkaart bij elk kort thema.
_RECORDS = [
    {"id": "85425NED", "titel": "Hoger onderwijs; studiesucces", "samenvatting": None},
    {"id": "85432NED", "titel": "Studenten; welzijn en studiedruk", "samenvatting": None},
]


@pytest.fixture(autouse=True)
def register_en_catalogus(monkeypatch):
    zet_register(monkeypatch)
    with patch("tools.catalog.kandidaten", return_value=_RECORDS):
        yield


@pytest.mark.parametrize(
    "settings",
    [{}, {"instelling": "Universiteit Leiden"}, {"instelling": "ROC van Amsterdam"}],
    ids=["zonder-profiel", "wo", "mbo"],
)
def test_studiesucces_krijgt_geen_maatkaart_maar_wel_het_profiel(settings):
    slots = sleutels("Studiesucces", settings)
    assert "maat" not in slots
    assert slots, "het profiel diploma's en rendement vraagt nog iets"
    assert "periode" in slots


def test_studiesucces_zonder_profiel_vraagt_onderwijs_en_termijn():
    slots = sleutels("Studiesucces", {})
    assert "sector" in slots and "termijn" in slots


@pytest.mark.parametrize("vraag", ["studentenwelzijn", "Welzijn van studenten"])
def test_een_kort_thema_zonder_profiel_houdt_de_maatkaart(vraag):
    assert sleutels(vraag, {}) == ["maat"]


def test_de_plaatskaart_blijft_voor_het_profiel(monkeypatch):
    plaats = Kaart("plaats", "Welke plaats?", [{"label": "A"}, {"label": "B"}])
    monkeypatch.setattr(module, "plaatsvraag", lambda vraag, settings: plaats)
    assert sleutels("Studiesucces", {})[:2] == ["plaats", "sector"]
    assert "maat" not in sleutels("Studiesucces", {})


def test_een_profiel_zonder_open_vragen_geeft_ook_geen_maatkaart(monkeypatch):
    monkeypatch.setattr(module, "profielvragen", lambda vraag, settings, vorige=None: [])
    assert sleutels("Studiesucces", {}) == []


def test_een_vraag_die_een_dataset_noemt_krijgt_niets():
    assert sleutels("Studiesucces uit dataset 85425NED", {}) == []
