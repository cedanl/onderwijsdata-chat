"""Wat 'een opleiding' is in het mbo-opleidingsaanbod: een vaste telregel uit data/domeinregels.toml.

De DUO-metadata van mbo_opleidingsaanbod noemt geen teleenheid. Zonder vaste regel hing het aantal opleidingen af van
de kolom die het model koos: unieke naam, unieke eigen naam of unieke crebo gaven elk een ander getal. De regel komt
uit de domeinregels, niet uit het CKAN-record dat bij elke verversing wordt overschreven.
"""

import json
from unittest.mock import patch

import pandas as pd
import pytest

from agent.telling import telling_blok
from tools import catalog, duo_meta, store
from tools.catalog import dataset_details
from tools.duo import get_duo_data
from tools.query import query_data

_DATASET = "mbo_opleidingsaanbod"

# Rijen van één aanbieder: 'Kok' bij twee crebo's, één crebo op twee locaties, een rij waar MBONIVEAU en
# OPLEIDINGSEENHEID_NIVEAU verschillen, en een keuzedeel (geen MBOKWALIFICATIE).
_AANBOD = pd.DataFrame(
    {
        "ONDERWIJSAANBIEDERID": ["100B1"] * 6,
        "NAAM": ["ROC Voorbeeld"] * 6,
        "OPLEIDINGSEENHEID_TYPE": [
            "MBOKWALIFICATIE",
            "MBOKWALIFICATIE",
            "MBOKWALIFICATIE",
            "MBOKWALIFICATIE",
            "MBOKWALIFICATIE",
            "MBOKEUZEDEEL",
        ],
        "ERKENDEOPLEIDINGSCODE": ["25180", "25181", "25181", "25600", "25700", "K0001"],
        "OPLEIDINGSEENHEID_NAAM": ["Kok", "Kok", "Kok", "Verzorgende IG", "Verzorgende IG", "Keuzedeel Engels"],
        "EIGENNAAM": ["Kok", "Kok", "Kok (Zwolle)", "Zorg", "Zorg", "Engels"],
        "MBONIVEAU": ["MBO-2", "MBO-3", "MBO-3", "MBO-3", "MBO-4", "MBO-3"],
        "OPLEIDINGSEENHEID_NIVEAU": ["MBO-2", "MBO-3", "MBO-3", "MBO-3", "MBO-3", "MBO-3"],
        "ONDERWIJSLOCATIECODE": ["L1", "L1", "L2", "L1", "L1", "L1"],
        "LEERTRAJECT": ["BOL", "BOL", "BBL", "BOL", "BOL", "BOL"],
        "AANGEBODEN_OPLEIDINGCODE": ["A1", "A2", "A3", "A4", "A5", "A6"],
    }
)


@pytest.fixture(autouse=True)
def geen_ckan():
    with patch("httpx.get", side_effect=AssertionError("geen netwerkaanroep naar CKAN")):
        yield


def _laad(dataset_id: str, df: pd.DataFrame) -> dict:
    with patch("tools.duo._duo.load", return_value=df):
        return json.loads(get_duo_data(dataset_id))


def _telregels(key: str) -> tuple[str, ...]:
    meta = store.meta(key)
    assert meta is not None, key
    return meta.telregels


def _regel() -> str:
    [regel] = duo_meta.telregels(_DATASET)
    return regel


def test_de_regel_noemt_de_eenheid():
    regel = _regel()

    for deel in ("ERKENDEOPLEIDINGSCODE", "crebo", "MBOKWALIFICATIE", "MBONIVEAU", "AANGEBODEN_OPLEIDINGCODE"):
        assert deel in regel
    assert "\n" not in regel


def test_telling_blok_en_dataset_details_geven_dezelfde_regel():
    result = _laad(_DATASET, _AANBOD)

    assert _telregels(result["data_key"]) == (_regel(),)
    assert result["telregels"] == [_regel()]
    blok = telling_blok([json.dumps({"data_key": result["data_key"]})])
    assert blok.count(_regel()) == 1
    assert json.loads(dataset_details(_DATASET))["telregels"] == [_regel()]
    assert json.loads(dataset_details(f"duo:{_DATASET}"))["telregels"] == [_regel()]


def test_de_regel_komt_niet_uit_de_teldefinitie(monkeypatch):
    """Een vervangen catalogusrecord zonder teleenheid en zonder selectie: de regel staat er nog."""
    leeg = {"teleenheid": None, "inschrijvingstype": None, "selectie": None}
    record = {**duo_meta.record(_DATASET), "_teldefinitie": leeg}
    monkeypatch.setattr(duo_meta, "record", lambda dataset_id: record if dataset_id == _DATASET else {})
    vervangen = [{**e, "_teldefinitie": leeg} if e.get("_ckan_id") == _DATASET else e for e in catalog._rio_duo()]
    monkeypatch.setattr(catalog, "_rio_duo", lambda: vervangen)

    result = _laad(_DATASET, _AANBOD)
    details = json.loads(dataset_details(_DATASET))

    assert "teldefinitie" not in result and "teldefinitie" not in details
    assert _telregels(result["data_key"]) == (_regel(),)
    assert details["telregels"] == [_regel()]


def test_tellen_volgens_de_regel_geeft_een_vast_getal():
    """Unieke crebo's met MBOKWALIFICATIE: 25180, 25181, 25600, 25700. Naam en eigen naam tellen anders."""
    key = _laad(_DATASET, _AANBOD)["data_key"]

    uit = json.loads(
        query_data(
            key,
            filters={"OPLEIDINGSEENHEID_TYPE": "MBOKWALIFICATIE"},
            group_by=["ONDERWIJSAANBIEDERID"],
            aggregate={"ERKENDEOPLEIDINGSCODE": "nunique"},
        )
    )

    [rij] = uit["rijen"]
    assert rij["ERKENDEOPLEIDINGSCODE"] == 4
    kwalificaties = _AANBOD[_AANBOD["OPLEIDINGSEENHEID_TYPE"] == "MBOKWALIFICATIE"]
    assert kwalificaties["OPLEIDINGSEENHEID_NAAM"].nunique() == 2
    assert kwalificaties["EIGENNAAM"].nunique() == 3
    # Het niveau uit MBONIVEAU: 25700 is mbo-4, al zegt OPLEIDINGSEENHEID_NIVEAU mbo-3.
    per_niveau = kwalificaties.drop_duplicates("ERKENDEOPLEIDINGSCODE")["MBONIVEAU"].value_counts().to_dict()
    assert per_niveau == {"MBO-3": 2, "MBO-2": 1, "MBO-4": 1}


@pytest.mark.parametrize("dataset", ["p01hoinges", "mbo-studenten-per-instelling"])
def test_andere_duo_bestanden_krijgen_de_regel_niet(dataset):
    assert duo_meta.telregels(dataset) == ()
    result = _laad(dataset, pd.DataFrame({"AANTAL": [10, 5]}))

    assert _telregels(result["data_key"]) == ()
    assert "telregels" not in result
    assert "telregels" not in json.loads(dataset_details(dataset))
