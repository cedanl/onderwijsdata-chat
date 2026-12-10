"""Het Telling-blok beschrijft alleen de stappen waarop de getallen van het antwoord rusten (#1493).

De beurt van het issue: eerst `get_maat` met een bestandskeuze per jaar, dan `query_data` op één DUO-bestand
(resource 2, 'niveau opleiding'). Het antwoord noemt alleen getallen uit resource 2. Tot #1493 stond onder dat antwoord
toch "bestand per schooljaar" van de vaste maat, en bij een ondergrens in de vaste maat een ander "leidend" bestand.

Drie nepbestanden van p01hoinges (hbo) voor Hogeschool Utrecht:
- 2022/23: geslacht (0) 9.010 en niveau (2) 9.000, beide zonder -1; de vaste maat kiest 0.
- 2023/24 en 2024/25: de vaste maat kiest opleidingsvorm (3); in 2024/25 heeft elk bestand een -1, dus de vaste maat is
  daar een ondergrens.
"""

import json
from collections.abc import Iterator
from unittest.mock import patch

import pandas as pd
import pytest

from agent.telling import telling_blok
from tools import duo, store
from tools.maten import get_maat
from tools.query import query_data

pytestmark = pytest.mark.usefixtures("zonder_scopegrens")

_HU = {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"}
_KOLOM = "AANTAL_INGESCHREVENEN"


def _bestand(uitsplitsing: str, rijen: list[tuple[int, str, int]]) -> pd.DataFrame:
    kolommen = ["STUDIEJAAR", "INSTELLINGSCODE_ACTUEEL", "INSTELLINGSNAAM_ACTUEEL", "ONDERDEEL", uitsplitsing, _KOLOM]
    hu = [(jaar, "25DW", "Hogeschool Utrecht", "ECONOMIE", waarde, aantal) for jaar, waarde, aantal in rijen]
    return pd.DataFrame(hu, columns=kolommen)


def _uu(uitsplitsing: str) -> pd.DataFrame:
    kolommen = ["STUDIEJAAR", "INSTELLINGSCODE_ACTUEEL", "INSTELLINGSNAAM_ACTUEEL", "ONDERDEEL", uitsplitsing, _KOLOM]
    return pd.DataFrame([(2024, "21PD", "Universiteit Utrecht", "ECONOMIE", "X", 900)], columns=kolommen)


_BESTANDEN = {
    0: _bestand(
        "GESLACHT",
        [
            (2022, "MAN", 4500),
            (2022, "VROUW", 4510),
            (2023, "MAN", 4600),
            (2023, "VROUW", -1),
            (2024, "MAN", 4700),
            (2024, "VROUW", -1),
        ],
    ),
    1: _uu("GESLACHT"),
    2: _bestand(
        "OPLEIDINGSCODE_ACTUEEL",
        [
            (2022, "30001", 5000),
            (2022, "30002", 4000),
            (2023, "30001", 9200),
            (2023, "30002", -1),
            (2024, "30001", 5000),
            (2024, "30002", -1),
        ],
    ),
    3: _bestand(
        "OPLEIDINGSVORM",
        [
            (2022, "VT", 8000),
            (2022, "DT", -1),
            (2023, "VT", 9100),
            (2023, "DT", 100),
            (2024, "VT", 9300),
            (2024, "DT", -1),
        ],
    ),
    4: _uu("OPLEIDINGSVORM"),
    5: _uu("OPLEIDINGSCODE_ACTUEEL"),
}


@pytest.fixture
def beurt() -> Iterator[list[str]]:
    """De toolresultaten van de beurt: get_maat met bestandskeuze, get_duo_data op resource 2, query_data daarop."""

    def laad(dataset_id: str, resource: int = 0, **_) -> pd.DataFrame:
        assert dataset_id == "p01hoinges", dataset_id
        return _BESTANDEN[resource].copy()

    store.clear()
    with (
        patch("onderwijsbronnen.duo.load", side_effect=laad),
        patch("tools.maten.instellingen.instellingsprofiel", return_value=_HU),
    ):
        maat = get_maat("ingeschreven_personen_ho", "Hogeschool Utrecht")
        laden = duo.get_duo_data("p01hoinges", 2)
        selectie = query_data(
            json.loads(laden)["data_key"],
            filters={"INSTELLINGSCODE_ACTUEEL": "25DW", "STUDIEJAAR": 2022},
            group_by=["STUDIEJAAR"],
            aggregate={_KOLOM: "sum"},
        )
        yield [maat, laden, selectie]
    store.clear()


def test_de_beurt_is_zoals_in_het_issue(beurt):
    maat, _, selectie = (json.loads(r) for r in beurt)
    assert {r["STUDIEJAAR"]: r[_KOLOM] for r in maat["rijen"]} == {2022: 9010, 2023: 9200, 2024: 9300}
    assert len(set(maat["bestandskeuze"]["per_schooljaar"].values())) > 1
    assert [r[_KOLOM] for r in selectie["rijen"]] == [9000]
    # Zonder getal uit het antwoord (vroeger gedrag, de terugval): de regels van de vaste maat staan er.
    blok = telling_blok(beurt, "")
    assert "bestand per schooljaar" in blok
    assert "leidend" in blok


def test_een_antwoord_met_alleen_getallen_uit_resource_2_noemt_de_bestandskeuze_niet(beurt):
    blok = telling_blok(beurt, "In 2022/23 stonden 9.000 personen ingeschreven bij de Hogeschool Utrecht.")
    assert "bestand per schooljaar" not in blok
    assert "leidend" not in blok


def test_een_getal_uit_de_vaste_maat_houdt_de_regel(beurt):
    blok = telling_blok(beurt, "In 2022/23 stonden 9.010 personen ingeschreven bij de Hogeschool Utrecht.")
    assert "bestand per schooljaar" in blok


def test_een_ondergrens_van_de_vaste_maat_blijft_als_een_getal_erop_rust(beurt):
    blok = telling_blok(beurt, "In 2024/25 stonden er ten minste 9.300 ingeschreven, in 2022/23 9.000.")
    assert "bestand per schooljaar" in blok
    assert "Ondergrens" in blok
