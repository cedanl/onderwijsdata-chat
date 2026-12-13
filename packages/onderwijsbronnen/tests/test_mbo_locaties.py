"""duo.mbo_locaties: de hoofdinschrijvingen mbo per onderwijslocatie en per aanbieder op een locatie, zonder netwerk.

De regels hieronder zijn echte regels uit de CSV's van DUO (opgehaald 13-12-2026), met hun eigen kop, codering,
aanhalingstekens en schrijfwijze van een onderdrukt aantal; ROC Graafschap College (24ZZ) in Doetinchem.
"""

from __future__ import annotations

import httpx
import pytest

import onderwijsbronnen
from onderwijsbronnen.duo import mbo_locaties as ml

_URL = "https://duo.nl/open_onderwijsdata/images/"

# 2021, onder de naam 02 (locaties) maar met de aanbiederskolommen: cp1252, zonder aanhalingstekens, aangevuld met
# spaties, en een lege laatste regel.
_AANBIEDER_2021 = (
    "Brinnr;Naam Instelling;OWAanbieder;Naam OWAanbieder;OWLocatie;Plaats OWLocatie;GPS_LATTITUDE;GPS_LONGITUDE;"
    "STRAATNAAM;POSTCODE;HUISNUMMER;HUISNUMMERTOEVOEGING;HFD\r\n"
    "24ZZ;ROC Graafschap College;100A352;Techniek & Informatica;100X927;Doetinchem;5196722698;629875627;"
    "J F Kennedylaan                                                                 ;7001EA;49         ;;2761\r\n"
    "24ZZ;ROC Graafschap College;100A689;Economie & Dienstverlening;101X347;Doetinchem;5197163850;628700709;"
    "Ruimzichtlaan                                                                   ;7001KD;155        ;;<5\r\n"
    ";;;;;;;;;;;;\r\n"
).encode("cp1252")
# 2021 onder de naam 03 (aanbieders), met de locatiekolommen.
_LOCATIE_2021 = (
    "Brinnr;Naam Instelling;OWLocatie;Plaats OWLocatie;GPS_LATTITUDE;GPS_LONGITUDE;STRAATNAAM;POSTCODE;HUISNUMMER;"
    "HUISNUMMERTOEVOEGING;HFD\r\n"
    "24ZZ;ROC Graafschap College;100X927;Doetinchem;5196722698;629875627;J F Kennedylaan      ;7001EA;49         ;;5974\r\n"
    "24ZZ;ROC Graafschap College;101X346;Doetinchem;5196947817;628404213;Keppelseweg          ;7001CG;26   A     ;;412\r\n"
).encode("cp1252")
# 2022: utf-8 met BOM, aanhalingstekens, 'minder dan 5'.
_LOCATIE_2022 = (
    '﻿"instellingscode";"naam_instelling";"onderwijslocatie";"plaats_onderwijslocatie";'
    '"gps_latitude_onderwijslocatie";"gps_longitude_onderwijslocatie";"straatnaam_onderwijslocatie";'
    '"postcode_onderwijslocatie";"huisnummer_onderwijslocatie";"huisnummertoevoeging_onderwijslocatie";'
    '"aantal_hoofdinschrijvingen"\r\n'
    '"24ZZ";"ROC Graafschap College        ";"102X549";"Doetinchem";5197194744;627085206;"Houtmolenstraat";"7008AP";9;"";'
    '"minder dan 5"\r\n'
).encode("utf-8")
# 2023: voorloopnullen en een spatie als toevoeging.
_AANBIEDER_2023 = (
    "instellingscode;naam instelling;onderwijsaanbieder;naam onderwijsaanbieder;onderwijslocatie;plaats onderwijslocatie;"
    "gps latitude onderwijslocatie;gps longitude onderwijslocatie;straatnaam onderwijslocatie;postcode onderwijslocatie;"
    "huisnummer onderwijslocatie;huisnummertoevoeging onderwijslocatie;aantal hoofdinschrijvingen\r\n"
    "24ZZ;ROC Graafschap College;100A352;Techniek & Informatica;100X927;Doetinchem;51,96722698;6,29875627;"
    "J F Kennedylaan;7001EA;49; ;000002785\r\n"
).encode("cp1252")
# 2025: de locaties met arbeidsmarktregio, '< 5' en een locatie 'onbekend' (Firda).
_LOCATIE_2025 = (
    '"Instellingscode";"Naam_instelling";"Onderwijslocatiecode";"Plaats_onderwijslocatie";'
    '"Gps_latitude_onderwijslocatie";"Gps_longitude_onderwijslocatie";"Straatnaam_onderwijslocatie";'
    '"Postcode_onderwijslocatie";"Huisnummer_onderwijslocatie";"Huisnummertoevoeging_onderwijslocatie";'
    '"Arbeidsmarktregio";"Aantal_hoofdinschrijvingen"\r\n'
    '"24ZZ";"ROC Graafschap College";"100X927";"Doetinchem";"51.96722698";"6.29875627";"J F Kennedylaan";"7001EA";"49";"";'
    '"Achterhoek";"4705"\r\n'
    '"08PG";"Firda";"onbekend";"onbekend";"onbekend";"onbekend";"onbekend";"onbekend";"onbekend";"onbekend";"onbekend";'
    '"< 5"\r\n'
).encode("cp1252")


def _bestand(jaar: int, naamsoort: str) -> ml.Bestand:
    return ml.Bestand(
        jaar, naamsoort, _URL + ml.BESTANDSNAMEN[naamsoort].format(jaar=jaar), f"1 oktober {jaar}", "21 januari 2026"
    )


def test_de_soort_komt_uit_de_kop_en_2021_is_verwisseld():
    data = ml.lees([(_bestand(2021, ml.LOCATIE), _AANBIEDER_2021), (_bestand(2021, ml.AANBIEDER), _LOCATIE_2021)])
    assert data.jaren() == [2021] and data.verwisseld() == [2021]
    aanbieders = data.rijen(ml.AANBIEDER)
    assert [r.onderwijsaanbieder for r in aanbieders] == ["100A352", "100A689"]  # de lege laatste regel telt niet
    assert aanbieders[0].naam_onderwijsaanbieder == "Techniek & Informatica" and aanbieders[0].aantal == 2761
    assert data.tabel(ml.AANBIEDER, 2021).bestand.naamsoort == ml.LOCATIE
    locaties = data.rijen(ml.LOCATIE, plaats="doetinchem")
    assert [(r.onderwijslocatie, r.aantal) for r in locaties] == [("100X927", 5974), ("101X346", 412)]
    assert locaties[1].adres == "Keppelseweg 26 A, 7001CG" and locaties[0].onderwijsaanbieder is None


def test_een_onderdrukt_aantal_wordt_de_markering_in_elke_schrijfwijze():
    rij_2021 = ml.lees_csv(_AANBIEDER_2021, _bestand(2021, ml.LOCATIE)).rijen[1]
    rij_2022 = ml.lees_csv(_LOCATIE_2022, _bestand(2022, ml.LOCATIE)).rijen[0]
    rij_2025 = ml.lees_csv(_LOCATIE_2025, _bestand(2025, ml.LOCATIE)).rijen[1]
    assert rij_2021.aantal is rij_2022.aantal is rij_2025.aantal is ml.ONDERDRUKT
    assert str(ml.ONDERDRUKT) == "<5" and ml.ONDERDRUKT.onderdrukt and "1 tot en met 4" in ml.ONDERDRUKT.reden


def test_bom_voorloopnullen_aanvulspaties_en_onbekend():
    rij = ml.lees_csv(_LOCATIE_2022, _bestand(2022, ml.LOCATIE)).rijen[0]
    assert (rij.instellingscode, rij.instelling, rij.onderwijslocatie) == ("24ZZ", "ROC Graafschap College", "102X549")
    rij = ml.lees_csv(_AANBIEDER_2023, _bestand(2023, ml.AANBIEDER)).rijen[0]
    assert rij.aantal == 2785 and rij.huisnummertoevoeging is None and rij.arbeidsmarktregio is None
    graafschap, firda = ml.lees_csv(_LOCATIE_2025, _bestand(2025, ml.LOCATIE)).rijen
    assert graafschap.arbeidsmarktregio == "Achterhoek" and graafschap.aantal == 4705
    assert (firda.onderwijslocatie, firda.plaats, firda.adres, firda.arbeidsmarktregio) == (None, None, None, None)


@pytest.mark.parametrize(
    ("inhoud", "fout"),
    [
        (_LOCATIE_2025.replace(b'"Arbeidsmarktregio"', b'"Sector"'), "onbekende kolommen"),
        (_LOCATIE_2025.replace(b'"Postcode_onderwijslocatie";', b"").replace(b'"7001EA";', b""), "ontbreken"),
        (_LOCATIE_2025.replace(b'"4705"', b'"veel"'), "onbekende tekst 'veel'"),
        (_LOCATIE_2025.replace(b'"24ZZ"', b'"Graafschap"'), "geen instellingscode"),
        (_AANBIEDER_2023.replace(b"naam onderwijsaanbieder;", b"").replace(b"Techniek & Informatica;", b""),
         "aanbiederskolommen"),
    ],
)  # fmt: skip
def test_een_afwijkend_bestand_is_een_fout_geen_gok(inhoud, fout):
    with pytest.raises(ml.MboLocatiesAfwijkend, match=fout):
        ml.lees_csv(inhoud, _bestand(2025, ml.LOCATIE))


def test_een_jaar_met_twee_locatiebestanden_is_een_fout():
    with pytest.raises(ml.MboLocatiesAfwijkend, match="jaar 2022"):
        ml.lees([(_bestand(2022, ml.LOCATIE), _LOCATIE_2022), (_bestand(2022, ml.AANBIEDER), _LOCATIE_2022)])


_INDEX = """
<tr><td scope="row"><span class="file__title break-all"><a href="/open_onderwijsdata/images/01.-onderwijsaanbieders-mbo-met-inschrijvingen-per-1-oktober-2025.csv" target="new" class="">Onderwijsaanbieders 2025</a></span> (csv 24kb)</td>
  <td >1 oktober 2025</td><td >21 januari 2026 </td></tr>
<tr><td scope="row"><span class="file__title break-all"><a href="/open_onderwijsdata/images/02.-onderwijslocaties-mbo-met-inschrijvingen-en-geografische-gegevens-per-1-oktober-2025.xlsx" target="new" class="">Onderwijslocaties 2025</a></span> (xlsx 52kb)</td>
  <td >1 oktober 2025</td><td >21 januari 2026</td></tr>
<tr><td scope="row"><span class="file__title break-all"><a href="/open_onderwijsdata/images/02.-onderwijslocaties-mbo-met-inschrijvingen-en-geografische-gegevens-per-1-oktober-2025.csv" target="new" class="">Onderwijslocaties 2025</a></span> (csv 69kb)</td>
            <td >1 oktober 2025</td>
            <td >21 januari 2026</td></tr>
<tr><td scope="row"><span class="file__title break-all"><a href="/open_onderwijsdata/images/03.-onderwijsaanbieders-locatie-mbo-met-inschrijvingen-en-geografische-gegevens-per-1-oktober-2021.csv" target="new" class="">Onderwijsaanbieders locatie 2021</a></span> (csv 89kb)</td>
            <td >1 oktober 2021</td>
            <td >31 mei 2022</td></tr>
"""  # noqa: E501


def test_de_index_noemt_alleen_de_csvs_van_de_twee_soorten_met_hun_datums():
    bestanden = ml.lees_index(_INDEX)
    assert [(b.jaar, b.naamsoort, b.peildatum, b.publicatiedatum) for b in bestanden] == [
        (2021, ml.AANBIEDER, "1 oktober 2021", "31 mei 2022"),
        (2025, ml.LOCATIE, "1 oktober 2025", "21 januari 2026"),
    ]
    assert bestanden[1].naam == ml.BESTANDSNAMEN[ml.LOCATIE].format(jaar=2025)
    assert ml.datum("21 januari 2026") == "21-01-2026"
    with pytest.raises(ml.MboLocatiesOnbereikbaar):
        ml.lees_index("<html>geen bestanden</html>")


def test_laad_leest_de_index_en_elk_bestand_en_herkent_een_soft_404():
    index = _INDEX.replace("03.-onderwijsaanbieders-locatie-mbo-met-inschrijvingen-en-geografische-gegevens-per-1-oktober-2021",
                           "03.-onderwijsaanbieders-locatie-mbo-met-inschrijvingen-en-geografische-gegevens-per-1-oktober-2025")  # fmt: skip
    pagina = {
        ml.INDEX: (index.encode(), "text/html"),
        _URL + ml.BESTANDSNAMEN[ml.LOCATIE].format(jaar=2025): (_LOCATIE_2025, "text/csv"),
        _URL + ml.BESTANDSNAMEN[ml.AANBIEDER].format(jaar=2025): (_AANBIEDER_2023, "text/csv"),
    }
    data = ml.laad(pagina.__getitem__)
    assert data.jaren() == [2025] and data.verwisseld() == []
    assert data.tabel(ml.LOCATIE, 2025).bestand.publicatiedatum == "21 januari 2026"
    soft = {**pagina, _URL + ml.BESTANDSNAMEN[ml.LOCATIE].format(jaar=2025): (b"<!DOCTYPE html><html>", "text/html")}
    with pytest.raises(ml.MboLocatiesOnbereikbaar, match="soft 404"):
        ml.laad(soft.__getitem__)

    def stuk(url):
        raise httpx.ConnectTimeout("te laat")

    with pytest.raises(ml.MboLocatiesOnbereikbaar):
        ml.laad(stuk)


def test_metadata_definities_en_onderdrukkingsregel():
    assert ml.INDEX.startswith("https://duo.nl/open_onderwijsdata/") and ml.SCOPE == "mbo"
    assert set(ml.DEFINITIES) == {"hoofdinschrijving", "teleenheid", "onderwijslocatie", "onderwijsaanbieder",
                                  "arbeidsmarktregio"}  # fmt: skip
    assert all(v.strip() for v in ml.DEFINITIES.values())
    assert "geen uitsplitsing naar opleiding" in ml.DEFINITIES["teleenheid"]
    assert "'<5'" in ml.ONDERDRUKKINGSREGEL and "'minder dan 5'" in ml.ONDERDRUKKINGSREGEL
    assert "'< 5'" in ml.ONDERDRUKKINGSREGEL and "nooit 0" in ml.ONDERDRUKKINGSREGEL


def test_het_catalogusrecord_staat_buiten_ckan_met_de_brin_als_sleutel():
    [rec] = [r for r in onderwijsbronnen.catalog(source="duo") if r.get("_ckan_id") == "mbo-studenten-locatie"]
    assert rec["_buiten_ckan"] and rec["documentatie"]["url"] == ml.INDEX
    assert (
        "1 oktober" in rec["_teldefinitie"]["peildatum"] and rec["_teldefinitie"]["teleenheid"] == "hoofdinschrijvingen"
    )
    assert "opleiding" in " ".join(rec["niet_geschikt_voor"])
