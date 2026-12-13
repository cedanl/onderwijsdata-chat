"""Vier gearchiveerde vsv-tabellen van CBS staan in de catalogus (#1474), zonder netwerk.

Voortijdig schoolverlaters 2004/'05-2017/'18 naar migratieachtergrond, onderwijssoort, leeftijd en woonregio, voor
historische trends in het mbo. Hun dimensie Onderwijssoort mengt vo, mbo en vavo: de chat laadt alleen de mbo-rijen
(sectorfilter in de chat, niet in dit pakket). Ze tellen de onderzoekspopulatie van het oude vsv-cohort, een andere
populatie dan de nieuwe vsv'ers per jaar in 85368NED; de samenvatting zegt dat.
"""
import pytest

from onderwijsbronnen import cbs

VSV = {
    "71291ned": "Voortijdig schoolverlaters; migratieachtergrond 2004/'05 - 2017/'18",
    "71292ned": "Voortijdig schoolverlaters; onderwijssoort 2004/'05 - 2017/'18",
    "71293ned": "Voortijdig schoolverlaters; leeftijd 2004/'05 - 2017/'18",
    "71294ned": "Voortijdig schoolverlaters; woonregio 2004/'05 - 2017/'18",
}
MEETWAARDEN = [
    "AantalLeerlingenOnderzoekspopulatie_1",
    "AantalVsvErsOnderzoekspopulatie_2",
    "AantalNietVsvErsOnderzoekspopulatie_3",
    "PercentageVsvErsOnderzoekspopulatie_4",
]


def _record(cbs_id: str) -> dict:
    return next(r for r in cbs.catalog() if r["_cbs_id"] == cbs_id)


@pytest.mark.parametrize("cbs_id", sorted(VSV))
def test_titel_scope_en_archief(cbs_id):
    record = _record(cbs_id)
    assert record["bron"] == VSV[cbs_id]
    assert record["onderwijstype"] == ["MBO"]
    assert record["_archief"] is True and record["frequentie"] == "Stopgezet"
    assert record["documentatie"]["url"] == f"https://opendata.cbs.nl/ODataApi/OData/{cbs_id}"
    assert record["samenvatting"] and record["voorbeeldvragen"] and "archief" in record["tags"]


@pytest.mark.parametrize("cbs_id", sorted(VSV))
def test_reeks_2004_tot_en_met_2017_18(cbs_id):
    record = _record(cbs_id)
    assert record["_periode_waarden"] == ["2004/'05", "2017/'18"]
    assert record["periode"] == "2004/'05-2017/'18"


@pytest.mark.parametrize("cbs_id", sorted(VSV))
def test_onderwijssoort_en_de_vier_meetwaarden(cbs_id):
    record = _record(cbs_id)
    assert "Onderwijssoort" in record["_dimensies"]
    assert record["_meetwaarden"] == MEETWAARDEN


@pytest.mark.parametrize("cbs_id", sorted(VSV))
def test_samenvatting_noemt_mbo_rijen_en_de_andere_populatie(cbs_id):
    samenvatting = _record(cbs_id)["samenvatting"]
    assert "mbo-rijen" in samenvatting
    assert "85368NED" in samenvatting and "onderzoekspopulatie" in samenvatting


@pytest.mark.parametrize("cbs_id", sorted(VSV))
def test_vindbaar_via_get_dataset_met_profiel_mbo(cbs_id):
    profiel = cbs.get_dataset(f"cbs:{cbs_id.upper()}")["scopeprofiel"]
    assert {s for s, status in profiel.items() if status == "supported"} == {"mbo"}


def test_sectorselectie_mbo_kent_ze():
    gekozen = {r["aliases"][0].lower() for r in cbs.catalog_records(sector="mbo")}
    assert set(VSV) <= gekozen


def test_woonregio_heeft_provincies():
    assert "provincie" in _record("71294ned")["_geo_niveau"]
    assert _record("71291ned")["_geo_niveau"] == []  # alleen landelijk
