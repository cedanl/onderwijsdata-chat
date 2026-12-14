"""CBS DataDerden in de chat: de AZW-tabellen zoeken, laden en noemen, zonder netwerk (#1675).

De AZW-tabellen (Arbeidsmarkt Zorg en Welzijn) van `dataderden.cbs.nl` gaan over mbo-, hbo- en wo-opleidingen in zorg
en welzijn. De opname `tests/fixtures/cbs/24142NED_verpleegkundige.json` (14-12-2026) vervangt `httpx` in de CBS-client
van onderwijsbronnen: get_cbs_data gaat door de echte client, en een aanroep naar een andere host dan DataDerden faalt.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from onderwijsbronnen.cbs import dataderden

from agent.bronvermelding import bronlinks_van, bronnen_van
from core import bronactualiteit_overzicht
from tests.retrieval_baseline import harnas
from tests.zoekuitkomst import envelop
from tools import catalog, scopeprofiel, store
from tools.catalog import bron_titel, dataset_details, documentatie_url, search_catalog
from tools.cbs import get_cbs_data

OPNAME = json.loads((Path(__file__).parent / "fixtures" / "cbs" / "24142NED_verpleegkundige.json").read_text("utf-8"))
_DATADERDEN = "https://dataderden.cbs.nl/"
# De evalvraag van de issue: uitval in de mbo-verpleegkunde per regio, uit 24142NED.
EVALVRAAG = "Welk deel van de instromers in mbo-verpleegkunde valt na een jaar uit, per regio?"
SELECTIE = {
    "dimensies": {"Leerweg": "A041867", "Opleiding": "A049773", "RegioS": "*"},
    "periode": ["2024/25"],
}


@pytest.fixture
def dataderden_bron(monkeypatch):
    """De opname als OData-bron; elke URL wordt bewaard, en alleen DataDerden antwoordt."""
    from onderwijsbronnen.cbs import client

    urls: list[tuple[str, dict]] = []

    def get(url, params=None, timeout=None, **kwargs):
        urls.append((url, dict(params or {})))
        assert url.startswith(_DATADERDEN), url
        deel = url.rstrip("/").split("/")[-1]
        return httpx.Response(200, json={"value": OPNAME[deel]}, request=httpx.Request("GET", url))

    monkeypatch.setattr(client, "httpx", SimpleNamespace(get=get))
    client.definitions.cache_clear()
    from onderwijsbronnen.cbs import validate_selection

    from tools import cbs as tools_cbs
    from tools import cbs_preflight

    # De echte client en het echte contract (conftest zet ze voor andere tests stil): dimensies, Perioden.Status en
    # TableInfos komen uit de opname, en de preflight oordeelt op de catalogus.
    monkeypatch.setattr(tools_cbs, "get", client.get)
    monkeypatch.setattr(cbs_preflight, "validate_selection", validate_selection)

    tools_cbs._dimension_rows.cache_clear()
    tools_cbs._tabelbeschrijving.cache_clear()
    yield urls
    client.definitions.cache_clear()
    tools_cbs._dimension_rows.cache_clear()
    tools_cbs._tabelbeschrijving.cache_clear()


def _treffers(resultaat: str) -> list[dict]:
    uitkomst = envelop(resultaat)
    return uitkomst["kandidaten"] if uitkomst["status"] == "candidates" else []


def _zoek(term: str) -> list[dict]:
    with harnas.zonder_netwerk(), harnas.zonder_instellingsregister():
        return _treffers(search_catalog(term))


def test_search_catalog_vindt_de_studieuitval_mbo_met_haar_beperking():
    treffers = {t["dataset_id"]: t for t in _zoek("studieuitval mbo zorg en welzijn")}
    assert "24142NED" in treffers
    treffer = treffers["24142NED"]
    assert treffer["beperking"] == dataderden.ETIKET
    assert "alleen zorg en welzijn" in treffer["beperking"] and "geen arbeidsmarktregio's" in treffer["beperking"]
    assert treffer["onderwijstype"] == ["MBO"]


def test_de_evalvraag_vindt_24142ned():
    assert next(t["dataset_id"] for t in _zoek("studieuitval mbo verpleegkundige regio")) == "24142NED"


def test_de_azw_tabellen_vallen_binnen_het_profiel():
    """Geen po/vo: de studententabellen zijn MBO, HBO of WO; de vacaturetabel is arbeidsmarktcontext."""
    for tabel in dataderden.AZW_TABELLEN:
        record = catalog._cbs_record(tabel)
        assert record is not None and scopeprofiel.in_scope(record), tabel
        assert catalog.scope_blokkade(tabel) is None, tabel
    assert "24147NED" in scopeprofiel.TOEGELATEN


def test_dataset_details_noemt_beperking_onderdrukking_en_licentie():
    details = json.loads(dataset_details("cbs:24142NED"))
    assert details["beperking"] == dataderden.BEPERKING
    assert "noemer kleiner is dan 10" in details["onderdrukking"]
    assert details["licentie"] == "CC BY 4.0"
    assert "Dossier mbo-verpleegkundige" in json.dumps(details, ensure_ascii=False)


def test_get_cbs_data_laadt_24142ned_van_dataderden(dataderden_bron):
    resultaat = json.loads(get_cbs_data("24142NED", selectie=SELECTIE))

    assert "data_key" in resultaat, resultaat
    feed = [p for url, p in dataderden_bron if url.endswith("/TypedDataSet")]
    assert feed and all(
        url.startswith("https://dataderden.cbs.nl/ODataFeed/OData/24142NED/")
        for url, _ in dataderden_bron
        if url.endswith("/TypedDataSet")
    )
    assert "trim(Opleiding) eq 'A049773'" in feed[0]["$filter"] and "trim(Perioden) eq '2024SJ00'" in feed[0]["$filter"]
    df = store.get(resultaat["data_key"])
    uitval = dict(zip(df["RegioS"].str.strip(), df["StudieuitvalMbo_1"], strict=True))
    # De evalvraag: per regio het aandeel uitvallers na één jaar, mbo-verpleegkundige 2024/25 (voorlopig).
    assert uitval["NL01"] == 19 and uitval["RA0616"] == 29 and uitval["RA0207"] == 12
    assert len([r for r in uitval if r.startswith("RA") and r != "RA0999"]) == 28


def test_het_resultaat_noemt_bron_laatste_studiejaar_en_beperking(dataderden_bron):
    resultaat = json.loads(get_cbs_data("24142NED", selectie=SELECTIE))

    azw = resultaat["dataderden"]
    assert azw["bron"] == "CBS DataDerden (AZW), tabel 24142NED"
    assert azw["laatste_periode"] == "2024/25"
    assert azw["beperking"] == dataderden.BEPERKING and azw["licentie"] == "CC BY 4.0"
    assert "noemer kleiner is dan 10" in azw["onderdrukking"]
    assert "onderdrukt, nooit 0" in azw["noot"]
    assert dataderden.ETIKET in resultaat["catalogus_titel"]


def test_de_bronregel_onder_het_antwoord_noemt_dataderden_zorg_en_welzijn_en_de_regios(dataderden_bron):
    """Elk antwoord op een AZW-tabel: de bronregel zegt alleen zorg en welzijn en dat AZW-regio's geen
    arbeidsmarktregio's zijn, met het tabel-ID en het laatste studiejaar."""
    stap = ("get_cbs_data", get_cbs_data("24142NED", selectie=SELECTIE))

    [regel] = bronnen_van([stap])
    assert regel.startswith("CBS · Mbo; studieuitval, leerweg, opleiding, regio, CBS DataDerden (AZW): ")
    assert "alleen zorg en welzijn" in regel and "AZW-regio's (RegioPlus) zijn geen arbeidsmarktregio's" in regel
    assert "(24142NED)" in regel and "2024/25" in regel and "cijfers 2024/25 voorlopig" in regel
    assert bronlinks_van([stap]) == {regel: "https://azwstatline.cbs.nl/#/AZW/nl/dataset/24142NED/table"}


def test_bron_titel_en_link_van_een_azw_tabel():
    assert bron_titel("cbs:24147NED") == f"Ontstane vacatures; onderwijsniveau, {dataderden.ETIKET}"
    assert documentatie_url("24142NED") == "https://azwstatline.cbs.nl/#/AZW/nl/dataset/24142NED/table"
    assert documentatie_url("85423NED") == "https://opendata.cbs.nl/#/CBS/nl/dataset/85423NED/table"


def test_het_bronactualiteitsoverzicht_kent_de_azw_tabellen():
    bronactualiteit_overzicht.vergeet()
    datasets = {d["id"]: d for d in bronactualiteit_overzicht.LEZERS["cbs"]()}
    assert set(dataderden.AZW_TABELLEN) <= set(datasets)
    azw = datasets["24142NED"]
    assert azw["url"] == "https://azwstatline.cbs.nl/#/AZW/nl/dataset/24142NED/table"
    assert azw["laatste_periode"] == "2024/'25" and azw["status"] == "voorlopig"
    assert bronactualiteit_overzicht.cbs_bron("24142NED").startswith("CBS DataDerden, tabelinformatie 24142NED")
    assert bronactualiteit_overzicht.cbs_bron("85423NED").startswith("CBS, tabelinformatie 85423NED")
    assert "DataDerden" in {b[0]: b[2] for b in bronactualiteit_overzicht.BRONNEN}["cbs"]
