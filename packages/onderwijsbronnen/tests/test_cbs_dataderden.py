"""CBS DataDerden: de AZW-tabellen (Arbeidsmarkt Zorg en Welzijn) naast StatLine, zonder netwerk (#1675).

Dezelfde OData v3 als StatLine, op `dataderden.cbs.nl`. De client kiest de basis per tabel; een aanroep kan haar ook
zelf noemen. De catalogus legt per tabel bron-URL, licentie, peildatum en verversing, scope, onderdrukkingsregel en de
definitie van elke indicator vast.
"""

import re

import httpx
import pytest

from onderwijsbronnen import cbs
from onderwijsbronnen.cbs import client, dataderden

AZW = sorted(dataderden.AZW_TABELLEN)


@pytest.fixture
def verzoeken(monkeypatch):
    """httpx.get in de client vervangen: elk verzoek wordt bewaard, het antwoord is één lege pagina."""
    gezien: list[tuple[str, dict]] = []

    def nep_get(url, params=None, timeout=None):
        gezien.append((url, dict(params or {})))
        return httpx.Response(200, json={"value": [{"Key": "NL01  ", "Title": "Nederland"}]},
                              request=httpx.Request("GET", url))

    monkeypatch.setattr(client.httpx, "get", nep_get)
    client.definitions.cache_clear()
    yield gezien
    client.definitions.cache_clear()


def test_een_azw_tabel_gaat_naar_dataderden_en_een_statline_tabel_naar_opendata(verzoeken):
    client.get("24142NED", "TableInfos")
    client.get("85423NED", "TableInfos")
    client.data("24142NED", **{"$filter": "Opleiding eq 'A049773'"})
    client.data("85423NED")

    assert [url for url, _ in verzoeken] == [
        "https://dataderden.cbs.nl/ODataApi/OData/24142NED/TableInfos",
        "https://opendata.cbs.nl/ODataApi/OData/85423NED/TableInfos",
        "https://dataderden.cbs.nl/ODataFeed/OData/24142NED/TypedDataSet",
        "https://opendata.cbs.nl/ODataFeed/OData/85423NED/TypedDataSet",
    ]
    assert verzoeken[2][1]["$filter"] == "Opleiding eq 'A049773'"


def test_de_standaard_blijft_statline():
    assert client.BASE_API == "https://opendata.cbs.nl/ODataApi/OData"
    assert client.BASE_FEED == "https://opendata.cbs.nl/ODataFeed/OData"
    assert dataderden.basis_voor("85423NED") == dataderden.STATLINE
    assert dataderden.basis_voor("cbs:24142ned") == dataderden.DATADERDEN


def test_een_statline_tabel_volgt_base_api_en_base_feed_bij_elke_aanroep(verzoeken, monkeypatch):
    """Een test zet de client met monkeypatch op een nepserver (tests/nepserver.py in de app); een AZW-tabel niet."""
    monkeypatch.setattr(client, "BASE_API", "http://127.0.0.1:1/api")
    monkeypatch.setattr(client, "BASE_FEED", "http://127.0.0.1:1/feed")
    client.get("85423NED", "TableInfos")
    client.data("85423NED")
    client.data("99999NED", basis="statline")
    client.data("24142NED")

    assert [url for url, _ in verzoeken] == [
        "http://127.0.0.1:1/api/85423NED/TableInfos",
        "http://127.0.0.1:1/feed/85423NED/TypedDataSet",
        "http://127.0.0.1:1/feed/99999NED/TypedDataSet",
        "https://dataderden.cbs.nl/ODataFeed/OData/24142NED/TypedDataSet",
    ]


def test_de_basis_per_aanroep_wint_van_de_keuze_per_tabel(verzoeken):
    client.get("99999NED", "TableInfos", basis="dataderden")
    client.data("24142NED", basis="statline", **{"$top": 1})
    client.properties("88888NED", basis="dataderden")
    client.dimension("77777NED", "RegioS", basis="dataderden")

    assert [url for url, _ in verzoeken] == [
        "https://dataderden.cbs.nl/ODataApi/OData/99999NED/TableInfos",
        "https://opendata.cbs.nl/ODataFeed/OData/24142NED/TypedDataSet",
        "https://dataderden.cbs.nl/ODataApi/OData/88888NED/DataProperties",
        "https://dataderden.cbs.nl/ODataApi/OData/77777NED/RegioS",
    ]


def test_definitions_van_een_azw_tabel_komen_van_dataderden(verzoeken):
    client.definitions("24142NED")
    assert verzoeken[0][0] == "https://dataderden.cbs.nl/ODataApi/OData/24142NED/DataProperties"


def test_een_onbekende_basis_is_een_fout():
    with pytest.raises(ValueError, match="onbekende CBS-basis"):
        client.get("24142NED", "TableInfos", basis="elders")


def _record(cbs_id: str) -> dict:
    return next(r for r in cbs.catalog() if r["_cbs_id"] == cbs_id)


def test_alle_azw_tabellen_staan_in_de_catalogus():
    ids = {r["_cbs_id"] for r in cbs.catalog()}
    assert set(AZW) <= ids
    assert len(AZW) == 26


@pytest.mark.parametrize("cbs_id", AZW)
def test_elke_azw_tabel_heeft_haar_metadata(cbs_id):
    """M1: bron-URL, licentie, peildatum en verversing, scope, onderdrukkingsregel en de definitie per indicator."""
    record = _record(cbs_id)
    assert record["documentatie"]["url"] == f"https://dataderden.cbs.nl/ODataApi/OData/{cbs_id}"
    assert record["licentie"] == "CC BY 4.0"
    assert record["_licentie_bron"] == {"url": dataderden.LICENTIE_URL, "gecontroleerd_op": "2026-12-14"}
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", record["_laatste_update"])
    assert record["frequentie"] in ("Perjaar", "Perkwartaal")
    assert record["_periode_waarden"] and record["periode"]
    assert record["onderwijstype"] == [dataderden.AZW_TABELLEN[cbs_id]]
    assert record["sector"] == "zorg en welzijn" and record["categorie"] == "Zorg en welzijn"
    assert record["_catalogus"] == "dataderden"
    assert record["_onderdrukking"].strip()
    assert record["_meetwaarden"]
    for meetwaarde in record["_meetwaarden"]:
        assert record["_meetwaarden_details"][meetwaarde]["description"].strip(), meetwaarde
    assert record["_archief"] is False
    assert "zorg en welzijn" in record["samenvatting"].lower() and record["voorbeeldvragen"]


@pytest.mark.parametrize("cbs_id", [t for t in AZW if dataderden.AZW_TABELLEN[t] != "Allen"])
def test_een_studententabel_valt_in_haar_sector(cbs_id):
    sector = dataderden.AZW_TABELLEN[cbs_id].lower()
    profiel = cbs.get_dataset(f"cbs:{cbs_id}")["scopeprofiel"]
    assert {s for s, status in profiel.items() if status == "supported"} == {sector}
    assert cbs_id in {r["aliases"][0] for r in cbs.catalog_records(sector=sector)}


def test_azw_regios_zijn_geen_arbeidsmarktregios():
    record = _record("24142NED")
    assert record["_geo_niveau"] == ["landelijk", "provincie", "landsdeel", "azw-regio"]
    assert "arbeidsmarktregio" not in record["_geo_niveau"] and "arbeidsmarktregio" not in record["tags"]
    assert not any(p["sleutel"] == "arbeidsmarktregio" for p in record.get("_sleutels") or [])


def test_studieuitval_mbo_kent_de_mbo_verpleegkundige_en_de_perioden():
    record = _record("24142NED")
    assert "Dossier mbo-verpleegkundige" in record["_kolommen"]["Opleiding"]
    assert record["_periode_waarden"][0] == "2010/'11"
    assert "noemer kleiner is dan 10" in record["_onderdrukking"]
    perioden = cbs.get_dataset("cbs:24142NED")["perioden"]
    assert perioden["codes"]["codes"][-1]["status"] == "Voorlopig"


def test_de_vacaturetabel_heeft_het_gevraagde_onderwijsniveau():
    record = _record("24147NED")
    assert "Gevraagd onderwijsniveau" in record["_dimensies"]
    assert record["frequentie"] == "Perkwartaal" and record["_perioden_formaat"] == ["KW"]
    assert "1000 waarnemingen" in record["_onderdrukking"]


def test_de_beperking_noemt_zorg_en_welzijn_regio_en_definitieverschil():
    assert "alleen zorg en welzijn" in dataderden.ETIKET and "geen arbeidsmarktregio's" in dataderden.ETIKET
    for woord in ("zorg en welzijn", "geen arbeidsmarktregio's", "DUO", "CBS StatLine"):
        assert woord in dataderden.BEPERKING, woord


def test_de_tabelpagina_is_azw_statline():
    assert dataderden.tabelpagina("24142NED") == "https://azwstatline.cbs.nl/#/AZW/nl/dataset/24142NED/table"
    assert dataderden.tabelpagina("85423NED") == "https://opendata.cbs.nl/#/CBS/nl/dataset/85423NED/table"
