"""Het dashboard Arbeidsmarkt toont het oordeel van ROA per opleidingssector, geen eigen label (#1541).

Tot #1541 leidde het dashboard zelf een label per sector af (schaarste, evenwicht, overaanbod) uit het vacature-aandeel
tegenover het diploma-aandeel. Nu staat er de ITA-typering 2030 van ROA per sector en subsector, voor de
arbeidsmarktregio van de instelling (terugval: provincie, dan Nederland) en landelijk.

`tests/fixtures/roa-ais2030-twente.csv` is een uitsnede van het echte ROA-bestand, editie 2026 (resource
`arbeidsmarkt_editie2026`, versie v20260901): de ITA-typering 2030 van elke sector en subsector op Mbo2-4, bachelor en
master in Twente en de provincie Overijssel. Nederland komt uit de gouden snapshot (`tests/fixtures/gouden/`), met
dezelfde editie en versie.
"""

import subprocess
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from data import arbeidsmarkt
from data.dashboards import arbeidsmarktmatch, lading, vacatures
from data.dashboards import roa as roa_dashboard
from scripts import gouden_testfixtures as g

_TWENTE = Path(__file__).parent / "fixtures" / "roa-ais2030-twente.csv"
_TECHNIEK = "Mbo4 - techniek, bouw en procesindustrie"
_HANDEL = "Mbo4 - handel, ondernemerschap, transport en logistiek"


def _roa_frame(zonder: tuple[str, ...] = ()) -> pd.DataFrame:
    gouden = pd.read_csv(g.MAP / g.ROA, dtype={"versie": str})
    twente = pd.read_csv(_TWENTE, dtype={"versie": str})
    df = pd.concat([gouden, twente], ignore_index=True)
    return df[~df["regionaam"].isin(zonder)].reset_index(drop=True)


@pytest.fixture
def roa_twente():
    with patch.object(arbeidsmarkt, "_roa", side_effect=lambda: _roa_frame()):
        yield


def _per_sector(onderwijs_type: str, arbeidsmarktregio: str | None, provincie: str | None) -> dict:
    uit = roa_dashboard.roa_per_sector(onderwijs_type, arbeidsmarktregio, provincie)
    assert uit is not None
    return uit


def _rij(uit: dict, naam: str) -> dict:
    return next(r for r in uit["rijen"] if r["naam"] == naam)


def test_roc_van_twente_krijgt_het_roa_oordeel_van_twente_en_nederland(roa_twente):
    uit = _per_sector("mbo", "Twente", "Overijssel")

    assert (uit["regio"], uit["regiotype"], uit["terugval"]) == ("Twente", "arbeidsmarktregio", None)
    assert uit["editie"] == "2026"
    techniek, handel = _rij(uit, _TECHNIEK), _rij(uit, _HANDEL)
    assert (techniek["typering_regio"], techniek["typering_nederland"]) == ("goed", "goed")
    assert (handel["typering_regio"], handel["typering_nederland"]) == ("matig", "redelijk")
    # Subsectoren onder hun sector, in ROA-woorden.
    assert (techniek["laag"], techniek["sector"], techniek["niveau"]) == ("subsector", "Mbo4 - techniek en ict", "Mbo4")
    assert _rij(uit, "Mbo4 - techniek en ict")["laag"] == "sector"


def test_een_mbo_instelling_krijgt_alleen_mbo_sectoren_met_een_regionaal_cijfer(roa_twente):
    uit = _per_sector("mbo", "Twente", "Overijssel")

    assert {r["niveau"] for r in uit["rijen"]} == {"Mbo2", "Mbo3", "Mbo4"}
    assert all(r["naam"].startswith(r["niveau"] + " - ") for r in uit["rijen"])
    # ROA geeft in Twente niet voor elke sector een typering (Mbo2: 6 van de 8 rijen): een lege rij staat er niet.
    twente = pd.read_csv(_TWENTE)
    met_cijfer = twente[(twente["regionaam"] == "Twente") & twente["typering"].notna()]
    verwacht = {n for n in met_cijfer["detailniveau"] if n.startswith("Mbo")}
    assert {r["naam"] for r in uit["rijen"]} == verwacht
    assert all(r["typering_regio"] for r in uit["rijen"])
    # Een subsector met de naam van zijn sector (Mbo2) staat er één keer.
    namen = [r["naam"] for r in uit["rijen"]]
    assert len(namen) == len(set(namen))


def test_een_ho_instelling_krijgt_bachelor_en_mastersectoren(roa_twente):
    uit = _per_sector("ho", "Twente", "Overijssel")

    assert {r["niveau"] for r in uit["rijen"]} == {"Bachelor", "Master, doctor"}
    assert _rij(uit, "Bachelor - techniek en ict")["laag"] == "sector"
    assert _rij(uit, "Master - onderwijs")["sector"] == "Master - zorg en onderwijs"
    assert not any(r["naam"].startswith("Mbo") for r in uit["rijen"])


def test_een_regio_zonder_roa_cijfer_valt_terug_op_de_provincie():
    with patch.object(arbeidsmarkt, "_roa", side_effect=lambda: _roa_frame(zonder=("Twente",))):
        uit = _per_sector("mbo", "Twente", "Overijssel")

    assert (uit["regio"], uit["regiotype"], uit["terugval"]) == ("provincie Overijssel", "provincie", "provincie")
    assert uit["arbeidsmarktregio"] == "Twente"
    assert uit["rijen"]


def test_zonder_regio_en_provincie_toont_het_dashboard_nederland(roa_twente):
    uit = _per_sector("mbo", "Nergensland", "Onbekend")

    assert (uit["regio"], uit["regiotype"], uit["terugval"]) == ("Nederland", "landelijk", "landelijk")
    techniek = _rij(uit, _TECHNIEK)
    assert techniek["typering_regio"] == techniek["typering_nederland"] == "goed"


def test_zonder_roa_staat_het_onderdeel_in_niet_beschikbaar():
    with (
        patch.object(lading, "resolve_alias", side_effect=lambda naam: naam),
        patch.object(arbeidsmarktmatch, "_arbeidsmarktmatch_ho", return_value=None),
        patch.object(arbeidsmarktmatch, "_arbeidsmarktmatch_mbo", return_value=dict(_MBO_TWENTE)),
        patch.object(vacatures, "vacatures_stand", return_value=None),
        patch.object(roa_dashboard, "roa_schoolverlaters", return_value={}),
        patch.object(arbeidsmarkt, "_roa", side_effect=ConnectionError("ROA onbereikbaar")),
    ):
        uit = arbeidsmarktmatch.load_dashboard_arbeidsmarktmatch("ROC van Twente")

    assert uit["roa_per_sector"] is None
    assert {"onderdeel": "Arbeidsmarktperspectief per sector (ROA)", "bron": "ROA"}.items() <= next(
        n for n in uit["niet_beschikbaar"] if n["bron"] == "ROA"
    ).items()


_MBO_TWENTE = {
    "type": "mbo",
    "niveau": "mbo",
    "provincie": "Overijssel",
    "provincie_herkomst": "adres",
    "arbeidsmarktregio": "Twente",
    "laatste_jaar": 2025,
    "gediplomeerden_per_sector": {"Techniek": 900, "Economie": 600},
    "diplomajaren": [2023, 2024, 2025],
}


def test_de_payload_heeft_het_roa_oordeel_en_geen_eigen_label(roa_twente):
    with (
        patch.object(lading, "resolve_alias", side_effect=lambda naam: naam),
        patch.object(arbeidsmarktmatch, "_arbeidsmarktmatch_ho", return_value=None),
        patch.object(arbeidsmarktmatch, "_arbeidsmarktmatch_mbo", return_value=dict(_MBO_TWENTE)),
        patch.object(vacatures, "vacatures_stand", return_value=None),
    ):
        uit = arbeidsmarktmatch.load_dashboard_arbeidsmarktmatch("ROC van Twente")

    assert not {k for k in uit if k.startswith("match_")}
    techniek = _rij(uit["roa_per_sector"], _TECHNIEK)
    assert (techniek["typering_regio"], techniek["typering_nederland"]) == ("goed", "goed")
    assert uit["aanbod_vraag_duiding"]["diplomajaren"] == [2023, 2024, 2025]


@pytest.mark.usefixtures("duo_fixtures", "arbeidsmarkt_fixtures", "dashboards_aan")
def test_het_endpoint_geeft_geen_match_score_en_geen_match_verhouding(app_client):
    data = app_client().get("/api/dashboard/arbeidsmarktmatch?instelling=Hogeschool+Utrecht").json()

    assert data["gevonden"] is True
    assert "match_score" not in data and "match_verhouding" not in data
    assert "match_weggelaten" not in data and "match_duiding" not in data
    # De gouden snapshot kent Midden-Utrecht en provincie Utrecht niet: de terugval staat in de payload.
    roa = data["roa_per_sector"]
    assert (roa["regio"], roa["terugval"]) == ("Nederland", "landelijk")
    assert {r["niveau"] for r in roa["rijen"]} == {"Bachelor", "Master, doctor"}


def test_de_labellaag_is_weg_uit_data():
    uit = subprocess.run(
        ["git", "grep", "-n", r"_match_label\|_MATCH_DREMPEL", "--", "data/"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).parent.parent,
        check=False,
    )
    assert uit.stdout == ""
    assert not hasattr(arbeidsmarktmatch, "_match_scores")


def test_roa_sectorindeling_volgt_de_codes_van_de_bron():
    with patch.object(arbeidsmarkt, "_roa", side_effect=lambda: _roa_frame()):
        mbo4 = dict(arbeidsmarkt.roa_sectorindeling("Mbo4"))
        mbo2 = dict(arbeidsmarkt.roa_sectorindeling("Mbo2"))
        master = dict(arbeidsmarkt.roa_sectorindeling("Master, doctor"))

    assert mbo4["Mbo4 - techniek en ict"] == ("Mbo4 - ict, media en vormgeving", _TECHNIEK)
    assert mbo4["Mbo4 - economie en maatschappij"] == ("Mbo4 - economie en administratie", _HANDEL)
    assert mbo2["Mbo2 - techniek en ict"] == ()  # sector en subsector heten hetzelfde
    assert master["Master - techniek en ict"] == ()
    assert list(master) == [
        "Master - economie en maatschappij",
        "Master - landbouw en natuur",
        "Master - techniek en ict",
        "Master - zorg en onderwijs",
    ]
