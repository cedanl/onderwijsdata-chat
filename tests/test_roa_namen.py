"""ROA-namen ongeacht hoofdletters, koppeltekens en spaties (#1615).

Live weigerde `get_roa_benchmark` "Mbo4 - ICT- en mediabeheer", "Mbo4 - Elektro- en installatietechniek", "Mbo4 - Bouw
en infra" en de regio "Groot-Amsterdam" als onbekend: `roa_sectorlagen` vergeleek exact, `roa_regio` lette niet op
hoofdletters maar wel op koppeltekens. ROA spelt ze "Mbo4 - ict- en mediabeheer" en "Groot Amsterdam".
"""

import json
from unittest.mock import patch

import pandas as pd
import pytest

from data import arbeidsmarkt
from tools import snippet
from tools.arbeidsmarkt import get_roa_benchmark

_PROGNOSE = "Risicoindicatoren en arbeidsmarktprognoses tot 2030, actualisering"
_SIS = "Schoolverlatersinformatie (SIS 2025)"
_ITA = "ITA toekomstige arbeidsmarktsituatie in 2030"
_LAAG = arbeidsmarkt.ROA_AGGREGATIE

# De namen zoals ROA ze spelt (tests/fixtures/gouden/roa-ais2030.csv.gz), met hun lagen.
_NAMEN = {
    "Mbo4 - ict- en mediabeheer": ("type", "subsector"),
    "Mbo4 - elektro- en installatietechniek": ("subsector",),
    "Mbo4 - bouw en infra": ("type",),
}


def _rij(regio, naam, laag, onderwerp=_ITA, thema=_PROGNOSE, typering="goed", perc=None):
    return {
        "regionaam": regio,
        "thema": thema,
        "aggregatieniveau": _LAAG[laag],
        "detailniveau": naam,
        "onderwerp": onderwerp,
        "perc": perc,
        "aantal": None,
        "typering": typering,
        # De prognose als percentage van de werkgelegenheid (#1613): kolommen van elk arbeidsmarktbestand.
        "totaal6jrperc": None,
        "gemjaarlijksperc": None,
        "versie": "v20251218",
    }


_ROA = pd.DataFrame(
    [
        _rij("Nederland", "Mbo4", "niveau", "werkloosheid", _SIS, None, "3"),
        _rij("Nederland", "Mbo4", "niveau"),
        _rij("Groot Amsterdam", "Mbo4", "niveau", typering="redelijk"),
        _rij("provincie Noord-Holland", "Mbo4", "niveau"),
        *(_rij("Nederland", naam, laag) for naam, lagen in _NAMEN.items() for laag in lagen),
        _rij("Groot Amsterdam", "Mbo4 - ict- en mediabeheer", "subsector", typering="slecht"),
        _rij("Nederland", "Master - techniek en ict", "sector", "werkloosheid", _SIS, None, "4"),
    ]
)


@pytest.fixture
def bronnen():
    with (
        patch.object(arbeidsmarkt, "_roa", return_value=_ROA),
        patch("tools.arbeidsmarkt.scope_blokkade", return_value=None),
    ):
        yield


# ── Sector: hoofdletters, koppeltekens en spaties tellen niet ─────────────────


@pytest.mark.parametrize(
    ("gevraagd", "naam"),
    [
        ("Mbo4 - ICT- en mediabeheer", "Mbo4 - ict- en mediabeheer"),
        ("mbo4 - ict en mediabeheer", "Mbo4 - ict- en mediabeheer"),
        ("Mbo4 - Elektro- en installatietechniek", "Mbo4 - elektro- en installatietechniek"),
        ("MBO4 -  elektro en installatietechniek", "Mbo4 - elektro- en installatietechniek"),
        ("Mbo4 - Bouw en infra", "Mbo4 - bouw en infra"),
        ("Mbo4 bouw  en infra ", "Mbo4 - bouw en infra"),
    ],
)
def test_een_sector_in_een_andere_schrijfwijze_krijgt_de_lagen_van_de_roa_naam(bronnen, gevraagd, naam):
    assert arbeidsmarkt.roa_sectornaam(gevraagd) == naam
    assert arbeidsmarkt.roa_sectorlagen(gevraagd) == arbeidsmarkt.roa_sectorlagen(naam) == _NAMEN[naam]


def test_de_tool_geeft_de_cijfers_onder_de_roa_naam(bronnen):
    uit = json.loads(get_roa_benchmark("Mbo4 - ICT- en mediabeheer"))

    assert uit["prognose_tot_2030"] == {"Mbo4 - ict- en mediabeheer": {_ITA: {"typering": "goed"}}}
    assert uit["data_key"] == "roa:nederland:mbo4-ict-en-mediabeheer"


def test_een_hosector_in_hoofdletters_is_ook_bekend(bronnen):
    assert arbeidsmarkt.roa_sectorlagen("MASTER - Techniek en ICT") == ("sector",)


# ── Regio ─────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("gevraagd", ["Groot-Amsterdam", "groot amsterdam", "Groot Amsterdam", " GROOT  AMSTERDAM "])
def test_groot_amsterdam_is_de_roa_regio(bronnen, gevraagd):
    assert arbeidsmarkt.roa_regio(gevraagd) == "Groot Amsterdam"


def test_de_tool_neemt_groot_amsterdam_met_koppelteken(bronnen):
    uit = json.loads(get_roa_benchmark("Mbo4 - ICT- en mediabeheer", regio="Groot-Amsterdam"))

    assert uit["regio"] == "Groot Amsterdam"
    assert uit["prognose_tot_2030"] == {"Mbo4 - ict- en mediabeheer": {_ITA: {"typering": "slecht"}}}


def test_een_provincie_zonder_koppelteken_blijft_de_provincie(bronnen):
    assert arbeidsmarkt.roa_regio("Noord Holland") == "provincie Noord-Holland"


def test_de_snippet_vindt_de_regio_zoals_de_app(bronnen):
    """De snippet filtert de regio met dezelfde sleutel als de app: anders gaf "Groot-Amsterdam" alleen Nederland."""
    script = "\n".join(snippet._roa_laadregels({"regio": "Groot-Amsterdam"}))
    namespace: dict = {}
    with patch("onderwijsbronnen.roa.load", return_value=_ROA.copy()):
        exec(compile(script, "<snippet>", "exec"), namespace)

    assert set(namespace["df"]["regionaam"]) == {"Groot Amsterdam", "Nederland"}


# ── Echt onbekend: nog steeds de lijst met bekende namen ──────────────────────


def test_een_onbekende_sector_noemt_de_bekende(bronnen):
    uit = get_roa_benchmark("Mbo4 - sterrenkunde")

    with pytest.raises(json.JSONDecodeError):
        json.loads(uit)
    assert "'Mbo4 - sterrenkunde' is onbekend" in uit
    assert "Mbo4 - ict- en mediabeheer" in uit


def test_een_onbekende_regio_noemt_de_bekende(bronnen):
    uit = get_roa_benchmark(regio="Groot-Atlantis")

    with pytest.raises(json.JSONDecodeError):
        json.loads(uit)
    assert "'Groot-Atlantis' is onbekend" in uit
    assert "Groot Amsterdam" in uit


# ── Twee namen die alleen in koppeltekens verschillen: de exacte wint, geen gok ──


def test_de_exacte_naam_wint_van_een_naam_met_andere_koppeltekens():
    namen = ["Midden-Utrecht", "Midden Utrecht"]
    with patch.object(arbeidsmarkt, "roa_regios", return_value=namen):
        assert arbeidsmarkt.roa_regio("Midden Utrecht") == "Midden Utrecht"
        assert arbeidsmarkt.roa_regio("Midden-Utrecht") == "Midden-Utrecht"
        # Andere hoofdletters of spaties: nog steeds één naam die alleen daarin verschilt.
        assert arbeidsmarkt.roa_regio("midden-utrecht") == "Midden-Utrecht"
        assert arbeidsmarkt.roa_regio("midden  utrecht") == "Midden Utrecht"
        # Alleen via de koppeltekens te vinden, en dan passen ze allebei: niet raden.
        assert arbeidsmarkt.roa_regio("Midden_Utrecht") is None


def test_een_sector_die_alleen_in_koppeltekens_verschilt_kiest_niet_willekeurig():
    categorieen = {"Mbo4 - ict- en media": ("subsector",), "Mbo4 - ict en media": ("type",)}
    with (
        patch.object(arbeidsmarkt, "roa_categorienamen", return_value=categorieen),
        patch.object(arbeidsmarkt, "roa_sectoren", return_value=[]),
    ):
        assert arbeidsmarkt.roa_sectorlagen("Mbo4 - ict en media") == ("type",)
        assert arbeidsmarkt.roa_sectorlagen("mbo4 - ICT- en media") == ("subsector",)
        assert arbeidsmarkt.roa_sectorlagen("Mbo4 ict en media") == ()


def test_de_naamsleutel():
    assert arbeidsmarkt.roa_naamsleutel(" Mbo4 - ICT-  en mediabeheer ") == "mbo4 ict en mediabeheer"
    assert arbeidsmarkt.roa_naamsleutel("Zaanstreek/Waterland") == "zaanstreek/waterland"
