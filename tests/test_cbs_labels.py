"""CBS-codes krijgen hun officiële label mee (#163).

Live-audit 4/6: een rapport las T001228 als voltijd (officieel: Totaal opleidingsvorm)
en A025297 als hbo (officieel: Wetenschappelijk onderwijs). Met het label naast de
code hoeft geen model een code te vertalen.

Een snippet laadt CBS buiten de app met `onderwijsbronnen.cbs.data` en miste die kolommen: een filter of analyse op
`Geslacht_label` faalde daar (#1373). Eén functie in het pakket, `onderwijsbronnen.cbs.met_labels`, doet het nu voor
app en snippet; de tests onderaan houden ze gelijk.
"""

import functools
import json
from unittest.mock import patch

import httpx
import pandas as pd
import pytest
from onderwijsbronnen.cbs import client, met_labels

import tools.cbs
from tests.cbs_feed import COHORT, COHORT_ID, maak_feed, maak_get
from tools import store
from tools.cbs import get_cbs_data, get_cbs_dimension
from tools.query import query_data

# Laad- en metadatamechaniek met test-ID's; de scopegrens zelf staat in test_scopeprofiel.py.
pytestmark = pytest.mark.usefixtures("zonder_scopegrens")

_DEFS = {
    "Onderwijssoort": {"type": "Dimension"},
    "Opleidingsvorm": {"type": "Dimension"},
    "Perioden": {"type": "TimeDimension"},
    "Ingeschrevenen_1": {"type": "Topic"},
}
_ROWS = [
    {"Onderwijssoort": "A025297", "Opleidingsvorm": "T001228", "Perioden": "2024SJ00", "Ingeschrevenen_1": 1},
]
_DIMENSIES = {
    "Onderwijssoort": [{"Key": "A025297", "Title": "Wetenschappelijk onderwijs"}],
    "Opleidingsvorm": [{"Key": "T001228", "Title": "Totaal opleidingsvorm"}],
    "Perioden": [{"Key": "2024SJ00", "Title": "2024/'25", "Status": "Definitief"}],
}


def _fake_get(dataset_id, endpoint, **params):
    if endpoint not in _DIMENSIES:
        request = httpx.Request("GET", f"https://opendata.cbs.nl/{dataset_id}/{endpoint}")
        raise httpx.HTTPStatusError("404", request=request, response=httpx.Response(404, request=request))
    return _DIMENSIES[endpoint]


def _load():
    with (
        patch("tools.cbs.data", return_value=_ROWS),
        patch("tools.cbs.definitions", return_value=_DEFS),
        patch("tools.cbs.get", side_effect=_fake_get),
        patch("tools.catalog._cbs", return_value=[]),
        patch("tools.catalog._rio_duo", return_value=[]),
    ):
        return json.loads(get_cbs_data("85423NED", {"$filter": "x"}))


def test_elke_dimensie_krijgt_een_labelkolom():
    result = _load()

    [rij] = json.loads(query_data(result["data_key"]))["rijen"]
    assert rij["Onderwijssoort_label"] == "Wetenschappelijk onderwijs"
    assert rij["Opleidingsvorm_label"] == "Totaal opleidingsvorm"
    assert rij["Perioden_label"] == "2024/'25"
    assert rij["Periodestatus"] == "Definitief"


def test_labelkolom_heeft_een_definitie():
    kolommen = {k["kolom"]: k for k in _load()["kolommen"]}
    assert "Opleidingsvorm" in kolommen["Opleidingsvorm_label"]["definitie"]


def test_onbekende_dimensie_geeft_uitleg_met_beschikbare_dimensies():
    # Live-audit 6: get_cbs_dimension('Status') gaf een kale 404.
    with patch("tools.cbs.get", side_effect=_fake_get), patch("tools.cbs.definitions", return_value=_DEFS):
        melding = get_cbs_dimension("85423NED", "Status")

    assert "Opleidingsvorm" in melding and "Perioden" in melding
    assert "Periodestatus" in melding


# --- #1373: dezelfde labels in het pakket (`met_labels`) als in de app ---


@pytest.fixture
def cohort(monkeypatch):
    """De vaste cohorttabel achter de app (tools.cbs) en achter het pakket (client.get), zonder netwerk."""
    get = maak_get({COHORT_ID: COHORT})
    monkeypatch.setattr(client, "get", get)
    monkeypatch.setattr(tools.cbs, "get", get)
    # Met cache_clear, zoals de echte: de actualiteitsklok van de CBS-metadata leegt hem.
    monkeypatch.setattr(tools.cbs, "definitions", functools.cache(client.definitions.__wrapped__))
    monkeypatch.setattr(tools.cbs, "data", maak_feed(COHORT["rijen"]))
    # Geen eigen patch op scope_blokkade: `zonder_scopegrens` (pytestmark) zet hem al. Een monkeypatch erbovenop zette
    # bij het opruimen de mock van `patch` terug (monkeypatch ruimt na die fixture op), zodat de scopegrens in de
    # volgende testbestanden openstond en 80040NED het netwerk op ging.
    tools.cbs._dimension_rows.cache_clear()
    client.definitions.cache_clear()
    yield
    tools.cbs._dimension_rows.cache_clear()
    client.definitions.cache_clear()  # met_labels vroeg ze via de nep-get: niet laten staan voor een volgende test


def _app_lading() -> pd.DataFrame:
    uit = json.loads(tools.cbs.get_cbs_data(COHORT_ID))
    return store.get(uit["data_key"])


def test_met_labels_geeft_de_kolommen_en_waarden_van_de_app_lading(cohort):
    app = _app_lading()

    pakket = met_labels(pd.DataFrame(COHORT["rijen"]), COHORT_ID)

    assert list(pakket.columns) == list(app.columns)
    assert {"Geslacht_label", "Startjaar_label", "Peilmoment_label", "Periodestatus"} <= set(pakket.columns)
    pd.testing.assert_frame_equal(pakket.reset_index(drop=True), app.reset_index(drop=True))
    assert set(pakket["Geslacht_label"]) == {"Totaal mannen en vrouwen", "Mannen", "Vrouwen"}
    assert set(pakket["Periodestatus"]) == {"Definitief", "Voorlopig"}


def test_de_app_rekent_met_dezelfde_pakketfunctie(cohort):
    with patch("tools.cbs.met_labels", wraps=met_labels) as gedeeld:
        _app_lading()

    assert gedeeld.call_count == 1
    assert gedeeld.call_args.args[1] == COHORT_ID


def test_een_afgekapte_titel_krijgt_ook_in_het_pakket_zijn_volledige_naam(monkeypatch):
    tabel = {
        "eigenschappen": [{"Key": "Studierichting", "Type": "Dimension"}],
        "dimensies": {
            "Studierichting": [
                {
                    "Key": "A010290",
                    "Title": "04 Recht, administratie, handel en za...",
                    "Description": "Recht, administratie, handel en zakelijke dienstverlening. Met meer tekst.",
                }
            ]
        },
    }
    monkeypatch.setattr(client, "get", maak_get({"85421NED": tabel}))

    uit = met_labels(pd.DataFrame([{"Studierichting": "A010290"}]), "85421NED")

    assert uit["Studierichting_label"].tolist() == ["04 Recht, administratie, handel en zakelijke dienstverlening"]
