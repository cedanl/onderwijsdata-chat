"""Negen gearchiveerde CBS-tabellen uit de triage van #1056 staan in de catalogus (#1457), zonder netwerk.

Zes over hbo/wo vóór 2011/'12, waar de lopende reeksen 85421NED-85423NED beginnen, en drie over de mbo-instroom
vanuit het vo (2004/'05-2010/'11), de zustertabellen van 71896ned-71898ned. Ze gaan alleen over hbo/wo of alleen
over mbo, dus de chat laat ze zonder sectorfilter toe; als archief toont de zoekfunctie ze pas als geen lopende tabel
past.
"""
import pytest

from onderwijsbronnen import cbs

HO = {
    "70943ned": "Hoger onderwijs; ingeschrevenen 1990-2015",
    "70961ned": "Hoger onderwijs; eerstejaarsstudenten, studierichting 1990-2015",
    "71037ned": "Hoger onderwijs; ingeschrevenen, herkomst 1995-2015",
    "71055ned": "HO; eerstejaarsstudenten, studierichting, herkomst 1995-2015",
    "83539NED": "Hoger onderwijs; eerstejaars, onderwijssrt, opleidingsfase 2000/'01-2021/22",
    "83540NED": "Hoger onderwijs; ingeschrevenen, opleidingsfase en -vorm 2000/'01-2021/'22",
}
MBO = {
    "71892ned": "Doorstroom van VO naar MBO naar persoonskenmerken 2004-2011",
    "71893ned": "Doorstroom van VO naar MBO naar huishoudkenmerken 2004-2011",
    "71894ned": "Doorstroom VO naar MBO naar regiokenmerken 2004-2011",
}
ALLE = {**{k: (t, ["HBO", "WO"]) for k, t in HO.items()}, **{k: (t, ["MBO"]) for k, t in MBO.items()}}


def _record(cbs_id: str) -> dict:
    return next(r for r in cbs.catalog() if r["_cbs_id"] == cbs_id)


@pytest.mark.parametrize("cbs_id", sorted(ALLE))
def test_titel_scope_en_archief(cbs_id):
    titel, onderwijstype = ALLE[cbs_id]
    record = _record(cbs_id)
    assert record["bron"] == titel
    assert record["onderwijstype"] == onderwijstype
    assert record["_archief"] is True and record["frequentie"] == "Stopgezet"
    assert record["documentatie"]["url"] == f"https://opendata.cbs.nl/ODataApi/OData/{cbs_id}"
    assert record["samenvatting"] and record["voorbeeldvragen"] and "archief" in record["tags"]


@pytest.mark.parametrize("cbs_id", sorted(ALLE))
def test_vindbaar_via_get_dataset_en_toegelaten_zonder_sectorfilter(cbs_id):
    ds = cbs.get_dataset(f"cbs:{cbs_id.upper()}")
    profiel = ds["scopeprofiel"]
    verwacht = {"mbo"} if cbs_id in MBO else {"hbo", "wo"}
    assert {s for s, status in profiel.items() if status == "supported"} == verwacht


def test_sectorselectie_kent_ze():
    for sector, ids in (("mbo", MBO), ("hbo", HO), ("wo", HO)):
        gekozen = {r["aliases"][0].lower() for r in cbs.catalog_records(sector=sector)}
        assert {i.lower() for i in ids} <= gekozen


def test_ho_reeksen_beginnen_voor_de_lopende_tabellen():
    eerste, laatste = _record("83539NED")["_periode_waarden"]
    assert eerste.startswith("2000") and laatste.startswith("2021")
    eerste, _ = _record("70943ned")["_periode_waarden"]
    assert eerste.startswith("1990")


def test_mbo_instroom_met_mbo_dimensies_en_regio():
    record = _record("71894ned")
    assert "Mbo leerweg en niveau" in record["_dimensies"] and "Mbo richting en sector" in record["_dimensies"]
    assert "provincie" in record["_geo_niveau"]
    assert _record("71892ned")["_geo_niveau"] == []  # alleen landelijk
