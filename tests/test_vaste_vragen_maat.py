"""Geen maatkaart naast een telvraagprofiel (#1378).

"Studiesucces" kreeg een maatkaart met catalogusrecords (zoals CBS 85425NED, zonder rendement) naast de vragen van het
profiel diploma's en rendement. Die twee spraken elkaar tegen. Herkent een profiel de vraag, dan staan alleen de
vragen van het profiel in het formulier; een kort thema zonder profiel houdt de maatkaart.

#1352: de maatkaart laat een record over een andere sector dan die van het profiel weg, en een record dat alleen
landelijk antwoordt, zegt dat in zijn beschrijving.
"""

from unittest.mock import patch

import pytest

from agent import scopevraag
from agent import vaste_vragen as module
from agent.scopevraag import Kaart
from agent.vaste_vragen import vaste_vragen
from tests.telprofiel_hulp import REGISTER, sleutels, zet_register
from tools import catalog, instelling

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


# ── #1352: opties die de data en het profiel kunnen waarmaken ─────────────────

_ECHTE_KANDIDATEN = catalog.kandidaten  # vóór de autouse-patch: de catalogus zelf, zonder netwerk
_REGISTER_MET_PROFIELEN = [
    *REGISTER,
    {"naam": "Rijksuniversiteit Groningen", "type": "wo", "aliassen": ["RUG"]},
    {"naam": "Albeda", "type": "mbo", "aliassen": []},
]
_RUG = {"instelling": "Rijksuniversiteit Groningen"}
_ALBEDA = {"instelling": "Albeda"}
# Zoals de catalogus ze voor "Status studenten?" bovenaan zet (85777NED hbo en wo, mbo_opleidingsaanbod mbo), met
# een derde ho-record en een mbo-record erachter.
_STATUS = [
    {"id": "85777NED", "titel": "Uitstromers ho; arbeidskenmerken na verlaten onderwijs", "samenvatting": "Kort."},
    {"id": "mbo_opleidingsaanbod", "titel": "MBO Opleidingsaanbod", "samenvatting": None},
    {"id": "85425NED", "titel": "Ho; gediplomeerden, soort diploma, studierichting, herkomst", "samenvatting": None},
    {"id": "85696NED", "titel": "Uitstromers mbo; arbeidsmarktpositie na verlaten onderwijs", "samenvatting": None},
]


@pytest.fixture
def profielen(monkeypatch):
    monkeypatch.setattr(scopevraag, "get_all", lambda: _REGISTER_MET_PROFIELEN)
    monkeypatch.setattr(instelling, "get_all", lambda: _REGISTER_MET_PROFIELEN)


def _maatlabels(vraag: str, settings: dict) -> list[str]:
    kaarten = [k for k in vaste_vragen(vraag, settings) if k.slot == "maat"]
    return [o["label"] for k in kaarten for o in k.opties]


def test_status_studenten_met_profiel_rug_toont_geen_mbo_maat(profielen):
    with patch("tools.catalog.kandidaten", return_value=_STATUS):
        labels = _maatlabels("Status studenten?", _RUG)
    assert "MBO Opleidingsaanbod" not in labels and labels
    assert all(set(catalog.sectoren(str(r["id"]))) & {"wo"} for r in _STATUS if r["titel"] in labels)


def test_status_studenten_met_profiel_albeda_toont_geen_ho_maat(profielen):
    with patch("tools.catalog.kandidaten", return_value=_STATUS):
        labels = _maatlabels("Status studenten?", _ALBEDA)
    assert labels == ["MBO Opleidingsaanbod", "Uitstromers mbo; arbeidsmarktpositie na verlaten onderwijs"]


def test_noemt_de_vraag_de_andere_sector_dan_blijft_die_optie(profielen):
    with patch("tools.catalog.kandidaten", return_value=_STATUS):
        labels = _maatlabels("Status studenten mbo", _RUG)
    assert "MBO Opleidingsaanbod" in labels


def test_zonder_sector_in_het_profiel_filtert_de_maatkaart_niet(profielen):
    with patch("tools.catalog.kandidaten", return_value=_STATUS):
        assert len(_maatlabels("Status studenten?", {})) == 3


@pytest.mark.parametrize("settings", [_RUG, _ALBEDA], ids=["RUG", "Albeda"])
def test_status_studenten_in_de_echte_catalogus(profielen, settings):
    """Met de catalogus zelf blijft er per profiel één record over: dan geen maatkaart (minder dan twee)."""
    with patch("tools.catalog.kandidaten", _ECHTE_KANDIDATEN):
        zonder = _maatlabels("Status studenten?", {})
        met = _maatlabels("Status studenten?", settings)
    assert "MBO Opleidingsaanbod" in zonder and any("ho" in label.lower() for label in zonder)
    assert met == []


def test_een_landelijke_optie_zegt_dat_ook_boven_de_maximale_lengte():
    lang = "x" * scopevraag._MAX_BESCHRIJVING
    records = [
        {"id": "85777NED", "titel": "Uitstromers ho", "samenvatting": lang},
        {"id": "p01hoinges", "titel": "Ingeschrevenen ho", "samenvatting": "Per instelling."},
    ]
    with patch("tools.catalog.kandidaten", return_value=records):
        kaart = scopevraag.maatvraag("Status studenten?")
    assert kaart is not None
    beschrijving = {o["label"]: o.get("beschrijving") for o in kaart.opties}
    assert beschrijving["Uitstromers ho"] == f"{lang} {scopevraag.ALLEEN_LANDELIJK}"
    assert beschrijving["Ingeschrevenen ho"] == "Per instelling."
    assert scopevraag.ALLEEN_LANDELIJK == "Landelijk, niet per instelling."


def test_alleen_landelijk_kent_cbs_zonder_regio_en_geen_register():
    assert catalog.alleen_landelijk("85777NED")  # uitstroomtabel: geen geo-niveau
    assert not catalog.alleen_landelijk("p01hoinges")  # DUO per instelling
    assert not catalog.alleen_landelijk("85701NED")  # CBS met gemeente en provincie
    assert not catalog.alleen_landelijk("bestaat_niet_123")


@pytest.mark.parametrize("settings", [_RUG, _ALBEDA], ids=["RUG", "Albeda"])
def test_studiesucces_toont_geen_maat_van_de_andere_sector(profielen, settings):
    slots = sleutels("Studiesucces", settings)
    assert "maat" not in slots
    if settings is _RUG:
        assert not {"diploma_mbo", "niveau"} & set(slots)
    else:
        assert not {"diploma_ho", "termijn", "soort"} & set(slots)
