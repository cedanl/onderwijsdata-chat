import json
import logging
import re
from unittest.mock import patch

import pytest

from core.logging_util import tekst_kenmerk
from tests.zoekuitkomst import envelop, treffers
from tools.catalog import (
    catalogus_digest,
    catalogus_titel,
    dataset_details,
    geodekking,
    resource_titel,
    scope_blokkade,
    search_catalog,
)

# --- Fix #37: archief-filter ---


def test_archief_entries_excluded_when_active_entries_exist():
    cbs_entries = [
        {"identifier": "actief", "title": "actief dataset", "_archief": False},
        {"identifier": "archief", "title": "archief dataset", "_archief": True},
    ]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("dataset", source="cbs")
    data = treffers(result)
    identifiers = [e.get("identifier") for e in data]
    assert "actief" in identifiers
    assert "archief" not in identifiers


def test_archief_entries_returned_as_fallback_when_no_active_results():
    cbs_entries = [
        {"identifier": "archief", "title": "historisch dataset", "_archief": True},
    ]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("historisch", source="cbs")
    data = treffers(result)
    assert len(data) == 1
    assert data[0]["identifier"] == "archief"


def test_active_entries_rank_before_archive_via_separate_sort():
    # active and archive are sorted independently, active comes first
    cbs_entries = [
        {"identifier": "archief-hi", "title": "onderwijs mbo data extra", "_archief": True},
        {"identifier": "actief-lo", "title": "onderwijs", "_archief": False},
        {"identifier": "actief-hi", "title": "onderwijs mbo data", "_archief": False},
    ]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("onderwijs mbo data", source="cbs")
    data = treffers(result)
    identifiers = [e.get("identifier") for e in data]
    # archive entries excluded; active entries appear sorted by score
    assert "archief-hi" not in identifiers
    assert identifiers[0] == "actief-hi"


def test_gelijke_score_volgt_de_dataset_id_niet_de_inleesvolgorde():
    """#344: SearchTrace telt een top-3-afwijking als faalsignaal; die top-3 mag dus niet
    afhangen van de volgorde waarin de catalogus werd ingelezen."""
    entries = [{"_cbs_id": i, "title": "studenten hbo"} for i in ("85423NED", "03753", "85525NED", "71450ned")]

    def volgorde(catalogus):
        with patch("tools.catalog._cbs", return_value=catalogus), patch("tools.catalog._rio_duo", return_value=[]):
            return [e["_cbs_id"] for e in treffers(search_catalog("studenten hbo", source="cbs"))]

    assert volgorde(entries) == volgorde(list(reversed(entries))) == sorted(i["_cbs_id"] for i in entries)


def test_catalogus_digest_is_kort_en_stabiel():
    assert catalogus_digest() == catalogus_digest()
    assert len(catalogus_digest()) == 12


def test_no_archief_field_treated_as_active():
    cbs_entries = [
        {"identifier": "geen-veld", "title": "dataset zonder archief veld"},
    ]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("dataset", source="cbs")
    data = treffers(result)
    assert data[0]["identifier"] == "geen-veld"


# --- Fix #38: leverancier-filter ---


def test_leverancier_filter_supported_and_excluded():
    rio_entries = [
        {"identifier": "rio-entry", "title": "rio data", "leverancier": "RIO"},
        {"identifier": "duo-entry", "title": "duo data", "leverancier": "DUO"},
        {"identifier": "roa-entry", "title": "roa data", "leverancier": "ROA"},
        {"identifier": "sbb-entry", "title": "sbb data", "leverancier": "SBB"},
        {"identifier": "uwv-entry", "title": "uwv data", "leverancier": "UWV"},
        {"identifier": "inspectie-entry", "title": "inspectie data", "leverancier": "Inspectie"},
    ]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=rio_entries):
        result = search_catalog("data", source="riodata")
    data = treffers(result)
    identifiers = {e.get("identifier") for e in data}
    assert "rio-entry" in identifiers
    assert "duo-entry" in identifiers
    assert "roa-entry" in identifiers
    assert "uwv-entry" in identifiers
    assert "sbb-entry" not in identifiers
    assert "inspectie-entry" not in identifiers


def test_leverancier_filter_case_insensitive():
    rio_entries = [
        {"identifier": "rio-lower", "title": "rio data", "leverancier": "rio"},
        {"identifier": "duo-mixed", "title": "duo data", "leverancier": "Duo"},
        {"identifier": "roa-entry", "title": "roa data", "leverancier": "roa"},
    ]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=rio_entries):
        result = search_catalog("data", source="riodata")
    data = treffers(result)
    identifiers = {e.get("identifier") for e in data}
    assert "rio-lower" in identifiers
    assert "duo-mixed" in identifiers
    assert "roa-entry" in identifiers


# --- geo_niveau filter ---


def test_geo_niveau_filter_excludes_datasets_without_level():
    cbs_entries = [
        {"identifier": "gemeente-ds", "title": "instroom data", "_geo_niveau": ["landelijk", "provincie", "gemeente"]},
        {"identifier": "provinciaal", "title": "instroom data", "_geo_niveau": ["landelijk", "provincie"]},
        {"identifier": "landelijk", "title": "instroom data", "_geo_niveau": ["landelijk"]},
    ]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("instroom", source="cbs", geo_niveau="gemeente")
    data = treffers(result)
    identifiers = {e.get("identifier") for e in data}
    assert "gemeente-ds" in identifiers
    assert "provinciaal" not in identifiers
    assert "landelijk" not in identifiers


def test_dataset_zonder_regiodimensie_is_landelijk():
    # Audit 10 (#237): 85368NED (vsv mbo) heeft geen regiodimensie, dus een lege _geo_niveau,
    # en verdween bij geo_niveau="landelijk" terwijl hij precies dat niveau geeft.
    cbs_entries = [
        {"identifier": "zonder-regio", "title": "instroom data", "_geo_niveau": [], "_dimensies": ["Perioden"]},
    ]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        landelijk = treffers(search_catalog("instroom", source="cbs", geo_niveau="landelijk"))
        gemeente = search_catalog("instroom", source="cbs", geo_niveau="gemeente")
    assert [e.get("identifier") for e in landelijk] == ["zonder-regio"]
    assert "Geen datasets gevonden" in gemeente


# --- Geodekking in drie toestanden (#351) ---


@pytest.mark.parametrize(
    ("entry", "niveau", "dekking"),
    [
        ({"_geo_niveau": ["gemeente", "provincie"]}, "gemeente", "ja"),
        ({"_geo_niveau": ["provincie"]}, "gemeente", "nee"),
        # Leeg met bekende structuur: geen regiodimensie of -kolom gevonden, dus landelijk (#237).
        ({"_geo_niveau": [], "_dimensies": ["Perioden"]}, "landelijk", "ja"),
        ({"_geo_niveau": [], "_kolommen": {"bestand": {"JAAR": "numeriek"}}}, "landelijk", "ja"),
        ({"_geo_niveau": [], "_dimensies": ["Perioden"]}, "gemeente", "nee"),
        # Leeg zonder bekende structuur, of het veld ontbreekt: niemand heeft gekeken.
        ({"_geo_niveau": []}, "landelijk", "onbekend"),
        ({}, "landelijk", "onbekend"),
        ({}, "gemeente", "onbekend"),
    ],
)
def test_geodekking(entry, niveau, dekking):
    assert geodekking(entry, niveau) == dekking


def test_onbekende_dekking_wordt_niet_als_landelijk_gekozen():
    cbs_entries = [
        {"identifier": "bewezen", "title": "instroom data", "_geo_niveau": [], "_dimensies": ["Perioden"]},
        {"identifier": "onbekend", "title": "instroom data instroom"},
    ]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        result = envelop(search_catalog("instroom", source="cbs", geo_niveau="landelijk"))
    assert [e.get("identifier") for e in result["kandidaten"]] == ["bewezen"]
    assert "onbekend" in result["meldingen"][-1] and "dataset_details" in result["meldingen"][-1]


def test_alleen_onbekende_dekking_vraagt_om_inspectie():
    cbs_entries = [{"identifier": "onbekend", "title": "instroom data", "_cbs_id": "99999NED"}]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("instroom", source="cbs", geo_niveau="gemeente")
    uitkomst = envelop(result)
    assert uitkomst["status"] == "metadata_unknown" and uitkomst["kandidaten"] == []
    assert "onbekend" in result and "99999NED" in result and "dataset_details" in result


@pytest.mark.parametrize(
    ("entry", "dekking"),
    [
        # Een regiokolom in een DUO/RIO-register telt misschien op tot landelijk, maar dat is niet bewezen.
        ({"leverancier": "DUO", "_geo_niveau": ["gemeente", "provincie"]}, "onbekend"),
        ({"leverancier": "RIO", "_geo_niveau": ["gemeente"]}, "onbekend"),
        # CBS zet landelijk er zelf bij als de regiodimensie Nederland bevat; zonder is er geen totaal.
        ({"_geo_niveau": ["gemeente", "landsdeel"]}, "nee"),
    ],
)
def test_landelijk_bij_een_register_met_regiokolom_is_onbekend(entry, dekking):
    assert geodekking(entry, "landelijk") == dekking


def test_mbo_instellingsbestand_blijft_vindbaar_bij_landelijk():
    """Testaudit 6 okt (L2): met geo_niveau='landelijk' verdween mbo-studenten-per-instelling zonder melding."""
    duo = {
        "title": "Mbo-studenten per instelling",
        "leverancier": "DUO",
        "_ckan_id": "mbo-studenten-per-instelling",
        "_geo_niveau": ["gemeente", "provincie"],
    }
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=[duo]):
        result = search_catalog("mbo studenten instelling", source="duo", geo_niveau="landelijk")
    assert "mbo-studenten-per-instelling" in result and "dataset_details" in result


_INSTELLINGSREGISTER = {
    "_ckan_id": "instellingsregister",
    "leverancier": "DUO",
    "title": "studenten per instelling",
    "_geo_niveau": [],
    "_kolommen": {"bestand": {"INSTELLINGSCODE": ["21PA"], "JAAR": [2024]}},
}


@pytest.mark.parametrize(("niveau", "dekking"), [("landelijk", "ja"), ("gemeente", "nee"), ("provincie", "nee")])
def test_instellingskolom_is_geen_geo_niveau(niveau, dekking):
    assert geodekking(_INSTELLINGSREGISTER, niveau) == dekking


def test_instellingsvraag_met_geo_niveau_telt_de_instelling_niet_als_regio():
    query = "studenten instelling Hogeschool Utrecht"
    with (
        patch("tools.catalog.instelling.noemt_instelling", return_value=True),
        patch("tools.catalog._cbs", return_value=[]),
        patch("tools.catalog._rio_duo", return_value=[_INSTELLINGSREGISTER]),
    ):
        landelijk = treffers(search_catalog(query, geo_niveau="landelijk"))
        gemeente = search_catalog(query, geo_niveau="gemeente")
    assert [h["_ckan_id"] for h in landelijk] == ["instellingsregister"]
    assert "Geen datasets gevonden" in gemeente and "instellingsregister" not in gemeente


# --- Minimumgeschiktheid en no_match (#351) ---


def test_geen_geschikte_kandidaat_geeft_no_match():
    # "studenten" raakt alleen via het synoniem "ingeschrevenen" (0.35); dat is geen bewijs.
    alleen_synoniem = [{"_cbs_id": "11111NED", "title": "ingeschrevenen"}]
    for cbs in (alleen_synoniem, []):
        with patch("tools.catalog._cbs", return_value=cbs), patch("tools.catalog._rio_duo", return_value=[]):
            result = search_catalog("studenten", source="cbs")
        uitkomst = envelop(result)
        # Zwakke suggesties zijn geen keuze (needs_clarification); zonder ook die is het een no_match.
        assert uitkomst["status"] in ("no_match", "needs_clarification")
        if uitkomst["status"] == "no_match":
            assert uitkomst["kandidaten"] == []
            assert "zegt niet dat de data ontbreekt" in uitkomst["melding"]
        else:
            assert "zeg niet dat de data niet bestaat" in uitkomst["vervolgstap"]


def test_zwakke_kandidaten_zijn_een_suggestie_geen_keuze():
    zwak = [{"_cbs_id": f"{i}NED", "title": "ingeschrevenen"} for i in range(10000, 10005)]
    with patch("tools.catalog._cbs", return_value=zwak), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("studenten", source="cbs")
    uitkomst = envelop(result)
    assert uitkomst["status"] == "needs_clarification"
    assert sum(f"{i}NED" in json.dumps(uitkomst["kandidaten"]) for i in range(10000, 10005)) == 3


def test_alleen_synoniem_wordt_geen_top_1_naast_de_gebruikersterm():
    cbs = [
        # Het synoniem scoort hier zwaarder (veel velden) dan de gebruikersterm in één veld.
        {
            "_cbs_id": "synoniem",
            "bron": "ingeschrevenen",
            "tags": ["ingeschrevenen"],
            "voorbeeldvragen": ["ingeschrevenen"],
            "beschrijving": "ingeschrevenen",
        },
        {"_cbs_id": "gebruikersterm", "title": "studenten"},
    ]
    hits = _zoek_catalogus("studenten", cbs=cbs, source="cbs")
    assert [h["_cbs_id"] for h in hits] == ["gebruikersterm"]


def test_minder_dan_de_helft_van_de_termen_valt_af():
    cbs = [
        # Scoort het hoogst, maar raakt één van de vier termen.
        {"_cbs_id": "een-van-vier", "bron": "instroom", "tags": ["instroom"], "beschrijving": "instroom"},
        {"_cbs_id": "twee-van-vier", "title": "instroom mbo"},
        {"_cbs_id": "andere-twee", "title": "geslacht leeftijd"},
    ]
    hits = _zoek_catalogus("instroom mbo geslacht leeftijd", cbs=cbs, source="cbs")
    assert sorted(h["_cbs_id"] for h in hits) == ["andere-twee", "twee-van-vier"]


def test_een_van_twee_termen_blijft_kandidaat():
    cbs = [{"_cbs_id": "a", "title": "instroom"}, {"_cbs_id": "b", "title": "geslacht"}]
    hits = _zoek_catalogus("instroom geslacht", cbs=cbs, source="cbs")
    assert sorted(h["_cbs_id"] for h in hits) == ["a", "b"]


def test_vo_schoolsoort_raakt_het_onderwijstype_van_een_vo_contextrecord():
    """Het onderwijstype VO van een vo-contextrecord dekt vmbo, havo en vwo (#882); een tabel over vo en mbo niet,
    want die laadt buiten een vo-vraag alleen haar mbo-deel (#879)."""
    cbs = [
        {"_cbs_id": "85566NED", "bron": "Vo en vso; doorstroom", "onderwijstype": ["VO"]},
        {"_cbs_id": "85368NED", "bron": "Vsv; doorstroom", "onderwijstype": ["VO", "MBO"]},
    ]
    hits = _zoek_catalogus("havo doorstroom vervolgonderwijs", cbs=cbs, source="cbs")
    assert [h["dataset_id"] for h in hits] == ["85566NED"]
    assert "havo" in hits[0]["geraakt"]


def test_onderwerpterm_die_geen_dataset_kent_telt_mee():
    # "leraren" en "tekort" kent geen dataset: dat is juist het teken dat de catalogus het onderwerp niet dekt.
    cbs = [{"_cbs_id": "mbo-studenten", "title": "mbo studenten"}]
    with (
        patch("tools.catalog.instelling.genoemde_namen", return_value=set()),
        patch("tools.catalog._cbs", return_value=cbs),
        patch("tools.catalog._rio_duo", return_value=[]),
    ):
        result = search_catalog("leraren tekort mbo", source="cbs")
    uitkomst = envelop(result)
    assert uitkomst["status"] == "needs_clarification" and "mbo-studenten" in json.dumps(uitkomst["kandidaten"])


@pytest.mark.parametrize(("namen", "ids"), [({"Hogeschool Utrecht", "HU"}, ["a"]), (set(), [])])
def test_instellingsnaam_telt_niet_mee_als_term(namen, ids):
    # Een instellingsnaam is geen onderwerp; alleen een naam die de code herkent valt uit de drempel.
    with patch("tools.catalog.instelling.genoemde_namen", return_value=namen):
        hits = _zoek_catalogus(
            "studenten Hogeschool Utrecht", cbs=[{"_cbs_id": "a", "title": "studenten"}], source="cbs"
        )
    assert [h["_cbs_id"] for h in hits] == ids


def test_alleen_een_instellingsnaam_vraagt_een_geraakte_term():
    with patch("tools.catalog.instelling.genoemde_namen", return_value={"Vrije Universiteit Amsterdam"}):
        hits = _zoek_catalogus("Vrije Universiteit Amsterdam", cbs=[{"_cbs_id": "a", "title": "universiteit"}])
    assert [h["_cbs_id"] for h in hits] == ["a"]


def test_needs_clarification_laadt_niets_en_werkt_ook_zonder_formulier_voorleggen():
    zwak = [{"_cbs_id": "11111NED", "title": "ingeschrevenen", "bron": "Ingeschrevenen hbo"}]
    with patch("tools.catalog._cbs", return_value=zwak), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("studenten", source="cbs")
    uitkomst = envelop(result)
    assert uitkomst["status"] == "needs_clarification"
    assert uitkomst["kandidaten"] == [{"dataset_id": "11111NED", "bron": "Ingeschrevenen hbo"}]
    # Na één beantwoord formulier is formulier_voorleggen weg (agent/run.py): de tekst dekt beide gevallen.
    assert "Laad geen van deze" in uitkomst["melding"]
    assert "Is formulier_voorleggen beschikbaar" in uitkomst["vervolgstap"]
    assert "noem deze suggesties bij hun titel" in uitkomst["vervolgstap"]
    assert "zeg niet dat de data niet bestaat" in uitkomst["vervolgstap"]


def test_suggestie_zonder_het_gevraagde_geo_niveau_valt_af():
    zwak = [
        {"_cbs_id": "landelijk", "title": "ingeschrevenen", "_geo_niveau": ["landelijk"]},
        {"_cbs_id": "gemeente", "title": "ingeschrevenen", "_geo_niveau": ["gemeente"]},
    ]
    with patch("tools.catalog._cbs", return_value=zwak), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("studenten", source="cbs", geo_niveau="gemeente")
    uitkomst = envelop(result)
    ids = [k["dataset_id"] for k in uitkomst["kandidaten"]]
    assert uitkomst["status"] == "needs_clarification" and ids == ["gemeente"]


def test_instellingsvraag_met_alleen_een_zwakke_duo_treffer_valt_terug_op_cbs():
    # Een DUO-treffer die alleen via een synoniem raakt, is geen kandidaat: dan telt de CBS-benchmark (#334).
    cbs = [{"_cbs_id": "85423NED", "title": "studenten"}]
    duo = [{"_ckan_id": "duo-zwak", "leverancier": "DUO", "title": "ingeschrevenen"}]
    with patch("tools.catalog.instelling.noemt_instelling", return_value=True):
        hits = _zoek_catalogus("studenten", cbs=cbs, rio=duo, source="cbs")
    assert [h["_cbs_id"] for h in hits] == ["85423NED"]


def test_volzin_vraagt_een_gebruikersterm_geen_aandeel():
    cbs = [{"_cbs_id": "vsv", "title": "voortijdig schoolverlaters"}, {"_cbs_id": "werk", "title": "werk gevonden"}]
    hits = _zoek_catalogus("Hoe groot is het aandeel schoolverlaters dat werk heeft gevonden?", cbs=cbs, source="cbs")
    assert sorted(h["_cbs_id"] for h in hits if "_cbs_id" in h) == ["vsv", "werk"]


def test_geo_niveau_filter_returns_error_when_no_match():
    cbs_entries = [
        {"identifier": "alleen-landelijk", "title": "instroom data", "_geo_niveau": ["landelijk"]},
    ]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("instroom", source="cbs", geo_niveau="gemeente")
    uitkomst = envelop(result)
    assert uitkomst["status"] == "no_match" and uitkomst["kandidaten"] == []
    assert "Geen datasets gevonden" in uitkomst["melding"]
    assert "gemeente" in uitkomst["melding"] and "hoger aggregatieniveau" in uitkomst["vervolgstap"]


def test_geo_niveau_filter_none_returns_all():
    cbs_entries = [
        {"identifier": "a", "title": "instroom data", "_geo_niveau": ["landelijk"]},
        {"identifier": "b", "title": "instroom data", "_geo_niveau": ["provincie"]},
    ]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("instroom", source="cbs")
    data = treffers(result)
    assert len(data) == 2


# --- Veldgewogen scoring ---


def test_title_match_ranks_higher_than_column_sample_match():
    """Een match in bron/tags moet hoger scoren dan een match in _kolommen sample values."""
    duo_entries = [
        {
            "leverancier": "DUO",
            "bron": "Eerstejaars ingeschrevenen hoger onderwijs",
            "beschrijving": "Data over eerstejaars ho",
            "tags": ["ingeschrevenen", "ho", "eerstejaars"],
            "voorbeeldvragen": ["Hoeveel eerstejaars per instelling?"],
            "_kolommen": {},
        },
        {
            "leverancier": "DUO",
            "bron": "Overzicht Erkenningen ho",
            "beschrijving": "Erkenningen van instellingen",
            "tags": ["erkenningen", "ho"],
            "voorbeeldvragen": [],
            "_kolommen": {"resource": {"NAAM": ["Vrije Universiteit Amsterdam", "bachelor"]}},
        },
    ]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=duo_entries):
        result = search_catalog("eerstejaars bachelor", source="duo")
    data = treffers(result)
    assert data[0]["bron"] == "Eerstejaars ingeschrevenen hoger onderwijs"


def test_voorbeeldvragen_boost_ranking():
    """Een match in voorbeeldvragen moet de ranking boosten."""
    duo_entries = [
        {
            "leverancier": "DUO",
            "bron": "Dataset A",
            "beschrijving": "ho data",
            "tags": ["ho"],
            "voorbeeldvragen": ["Hoeveel studenten per instelling per jaar?"],
            "_kolommen": {},
        },
        {
            "leverancier": "DUO",
            "bron": "Dataset B",
            "beschrijving": "ho data studenten",
            "tags": ["ho"],
            "voorbeeldvragen": [],
            "_kolommen": {"r": {"COL": ["studenten"]}},
        },
    ]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=duo_entries):
        result = search_catalog("studenten per instelling", source="duo")
    data = treffers(result)
    assert data[0]["bron"] == "Dataset A"


def test_tags_match_boosts_ranking():
    """Tags zijn specifiek gekozen keywords — een match daarin moet zwaar wegen."""
    cbs_entries = [
        {
            "bron": "Dataset met tag match",
            "tags": ["instroom", "mbo"],
            "beschrijving": "algemene data",
            "_kolommen": {},
        },
        {
            "bron": "Dataset zonder tag match",
            "tags": ["diplomering"],
            "beschrijving": "instroom data mbo met uitleg",
            "_kolommen": {},
        },
    ]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        result = search_catalog("instroom mbo", source="cbs")
    data = treffers(result)
    assert data[0]["bron"] == "Dataset met tag match"


# --- Synoniemen ---


def test_synonym_studenten_matches_ingeschrevenen():
    duo_entries = [
        {
            "leverancier": "DUO",
            "bron": "Ingeschrevenen hoger onderwijs",
            "beschrijving": "ingeschrevenen ho",
            "tags": ["ingeschrevenen", "ho"],
            "voorbeeldvragen": [],
        },
        {
            "leverancier": "DUO",
            "bron": "Andere dataset",
            "beschrijving": "iets anders",
            "tags": [],
            "voorbeeldvragen": [],
        },
    ]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=duo_entries):
        result = search_catalog("studenten ho", source="duo")
    data = treffers(result)
    assert data[0]["bron"] == "Ingeschrevenen hoger onderwijs"


def test_synonym_diplomering_matches_gediplomeerden():
    duo_entries = [
        {
            "leverancier": "DUO",
            "bron": "Gediplomeerde mbo-studenten",
            "beschrijving": "gediplomeerden mbo",
            "tags": ["mbo", "gediplomeerden"],
            "voorbeeldvragen": [],
        },
        {
            "leverancier": "DUO",
            "bron": "MBO Opleidingsaanbod",
            "beschrijving": "aanbod mbo",
            "tags": ["mbo"],
            "voorbeeldvragen": [],
        },
    ]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=duo_entries):
        result = search_catalog("mbo diplomering", source="duo")
    data = treffers(result)
    assert data[0]["bron"] == "Gediplomeerde mbo-studenten"


def test_synonym_hbo_expands_to_ho():
    duo_entries = [
        {
            "leverancier": "DUO",
            "bron": "Ingeschrevenen hoger onderwijs",
            "tags": ["ingeschrevenen", "ho"],
            "voorbeeldvragen": ["Hoeveel studenten per instelling?"],
        },
        {
            "leverancier": "DUO",
            "bron": "Instromende mbo-studenten",
            "tags": ["mbo"],
            "voorbeeldvragen": ["Hoeveel instromers?"],
        },
    ]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=duo_entries):
        result = search_catalog("hbo studenten", source="duo")
    data = treffers(result)
    assert data[0]["bron"] == "Ingeschrevenen hoger onderwijs"


# --- Logging ---


def test_search_catalog_logs_hit(caplog):
    cbs_entries = [
        {"identifier": "ds1", "_cbs_id": "12345", "title": "instroom ho"},
    ]
    with (
        patch("tools.catalog._cbs", return_value=cbs_entries),
        patch("tools.catalog._rio_duo", return_value=[]),
        caplog.at_level(logging.INFO, logger="tools.catalog"),
    ):
        search_catalog("instroom", source="cbs")
    assert any("search_catalog" in r.message and "results=1" in r.message for r in caplog.records)
    assert any("elapsed_ms=" in r.message for r in caplog.records)
    # De zoekterm komt uit de vraag: alleen lengte en hash in het log (#475).
    assert any("query_len=8 query_hash=" in r.message for r in caplog.records)
    assert not any("instroom" in r.message for r in caplog.records)


def test_search_catalog_logs_miss(caplog):
    with (
        patch("tools.catalog._cbs", return_value=[]),
        patch("tools.catalog._rio_duo", return_value=[]),
        caplog.at_level(logging.WARNING, logger="tools.catalog"),
    ):
        result = search_catalog("xyznonexistent", source="cbs")
    assert "Geen resultaten" in result
    assert any("miss" in r.message and "search_catalog" in r.message for r in caplog.records)
    assert any("query_len=14 query_hash=" in r.message for r in caplog.records)
    assert not any("xyznonexistent" in r.message for r in caplog.records)


def test_search_catalog_logs_top_ids(caplog):
    cbs_entries = [{"identifier": f"ds{i}", "_cbs_id": f"id-{i}", "title": "data"} for i in range(5)]
    with (
        patch("tools.catalog._cbs", return_value=cbs_entries),
        patch("tools.catalog._rio_duo", return_value=[]),
        caplog.at_level(logging.INFO, logger="tools.catalog"),
    ):
        search_catalog("data", source="cbs")
    log_msg = next(r.message for r in caplog.records if "top=" in r.message)
    assert "id-0" in log_msg


def test_search_catalog_logs_geo_miss(caplog):
    cbs_entries = [
        {"identifier": "ds1", "title": "instroom", "_geo_niveau": ["landelijk"]},
    ]
    with (
        patch("tools.catalog._cbs", return_value=cbs_entries),
        patch("tools.catalog._rio_duo", return_value=[]),
        caplog.at_level(logging.WARNING, logger="tools.catalog"),
    ):
        result = search_catalog("instroom", source="cbs", geo_niveau="gemeente")
    assert "Geen datasets gevonden" in result
    assert any("geo filter" in r.message for r in caplog.records)
    assert any("query_hash=" in r.message for r in caplog.records)
    assert not any("instroom" in r.message for r in caplog.records)


def test_dataset_details_logs_hit(caplog):
    cbs_entries = [
        {"_cbs_id": "83456NED", "bron": "Instroom ho", "_kolommen": {"COL": ["a"]}},
    ]
    with (
        patch("tools.catalog._cbs", return_value=cbs_entries),
        patch("tools.catalog._rio_duo", return_value=[]),
        caplog.at_level(logging.INFO, logger="tools.catalog"),
    ):
        result = dataset_details("83456NED")
    assert "83456NED" not in result or "Instroom" in result
    assert any("dataset_details" in r.message and "bron=CBS" in r.message for r in caplog.records)


def test_dataset_details_logs_miss(caplog):
    with (
        patch("tools.catalog._cbs", return_value=[]),
        patch("tools.catalog._rio_duo", return_value=[]),
        caplog.at_level(logging.WARNING, logger="tools.catalog"),
    ):
        result = dataset_details("nope-123")
    assert "niet gevonden" in result
    assert any("miss" in r.message and "dataset_details" in r.message for r in caplog.records)
    assert not any("nope-123" in _volledig(r) for r in caplog.records)


# --- #580: een onbekend ID van het model staat alleen als lengte en hash in het log ---

_ONBEKEND_ID = "onbekend\nid-" + "x" * 200


@pytest.fixture
def lege_catalogus():
    """Binnen en buiten het profiel leeg: bron_id en _ruw_record kennen geen enkel ID."""
    with (
        patch("tools.catalog._cbs", return_value=[]),
        patch("tools.catalog._rio_duo", return_value=[]),
        patch("tools.catalog._cbs_alles", return_value=[]),
        patch("tools.catalog._rio_duo_alles", return_value=[]),
    ):
        yield


def _volledig(record: logging.LogRecord) -> str:
    """Alles wat een handler van een record schrijft: bericht en exc_text."""
    return f"{record.getMessage()}\n{record.exc_text or ''}"


def _lekken(caplog) -> list[str]:
    return [
        tekst
        for r in caplog.records
        if _ONBEKEND_ID in (tekst := _volledig(r)) or "onbekend" in tekst or "x" * 20 in tekst
    ]


def _waarschuwing(caplog) -> str:
    [regel] = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    return regel


def _id_hash(regel: str) -> str:
    match = re.search(r"id_len=\d+ id_hash=([0-9a-f]{8})", regel)
    assert match, regel
    return match.group(1)


@pytest.mark.parametrize("ruw", [_ONBEKEND_ID, f"duo:{_ONBEKEND_ID}"], ids=["kaal", "met-voorvoegsel"])
def test_scope_blokkade_logt_een_onbekend_id_als_lengte_en_hash(lege_catalogus, caplog, ruw):
    with caplog.at_level(logging.INFO, logger="tools.catalog"):
        result = scope_blokkade(ruw)

    assert result == (
        f"Dataset '{_ONBEKEND_ID}' staat niet in de catalogus; zonder scopebesluit laadt de chat hem niet."
        " Zoek de juiste dataset-ID met search_catalog."
    )
    assert not _lekken(caplog)
    regel = _waarschuwing(caplog)
    assert "niet in de catalogus" in regel
    # Het ID zoals het model het aanleverde, vóór bron_id het voorvoegsel afhaalt: zo koppelt het aan CATALOGUS_GELADEN.
    assert tekst_kenmerk(ruw, "id_") in regel
    assert re.search(rf"id_len={len(ruw)} id_hash=[0-9a-f]{{8}}", regel)


@pytest.mark.parametrize("ruw", [_ONBEKEND_ID, f"duo:{_ONBEKEND_ID}"], ids=["kaal", "met-voorvoegsel"])
def test_dataset_details_logt_een_onbekend_id_als_lengte_en_hash(lege_catalogus, caplog, ruw):
    with caplog.at_level(logging.INFO, logger="tools.catalog"):
        result = dataset_details(ruw)

    assert result.startswith(f"Dataset '{_ONBEKEND_ID}' niet gevonden in de catalogus.")  # daarna de herstelhint (#358)
    assert not _lekken(caplog)
    regel = _waarschuwing(caplog)
    assert "dataset_details miss" in regel
    assert tekst_kenmerk(ruw, "id_") in regel
    assert re.search(rf"id_len={len(ruw)} id_hash=[0-9a-f]{{8}}", regel)


def test_dezelfde_invoer_geeft_dezelfde_hash_en_koppelt_aan_catalogus_geladen(lege_catalogus, caplog):
    from agent.search_trace import SearchTrace

    def hash_van(aanroep, ruw: str) -> str:
        caplog.clear()
        with caplog.at_level(logging.INFO, logger="tools.catalog"):
            aanroep(ruw)
        return _id_hash(_waarschuwing(caplog))

    hashes = {hash_van(scope_blokkade, _ONBEKEND_ID), hash_van(dataset_details, _ONBEKEND_ID)}
    hashes.add(hash_van(scope_blokkade, _ONBEKEND_ID))
    assert len(hashes) == 1
    assert hash_van(scope_blokkade, _ONBEKEND_ID + "y") not in hashes

    caplog.clear()
    with caplog.at_level(logging.INFO, logger="agent.search_trace"):
        SearchTrace().note("get_duo_data", {"dataset_id": _ONBEKEND_ID}, "")
    [geladen] = [r.getMessage() for r in caplog.records if "CATALOGUS_GELADEN" in r.getMessage()]
    assert _id_hash(geladen) in hashes


def test_een_bekend_id_blijft_letterlijk_in_het_log(caplog):
    """Een ID dat de catalogus kent is geen vrije tekst (#580): treffer en 'buiten profiel' noemen het zelf."""
    cbs = [{"_cbs_id": "83456NED", "bron": "Instroom ho", "_kolommen": {"COL": ["a"]}}]
    vo = {"leverancier": "DUO", "_ckan_id": "voprognoses", "bron": "Prognoses vo", "onderwijstype": ["VO"]}
    with (
        patch("tools.catalog._cbs", return_value=cbs),
        patch("tools.catalog._rio_duo", return_value=[]),
        patch("tools.catalog._cbs_alles", return_value=cbs),
        patch("tools.catalog._rio_duo_alles", return_value=[vo]),
        caplog.at_level(logging.INFO, logger="tools.catalog"),
    ):
        dataset_details("83456NED")
        scope_blokkade("voprognoses")
    berichten = [(r.levelno, r.getMessage()) for r in caplog.records]
    assert (logging.INFO, "dataset_details id=83456NED bron=CBS") in berichten
    assert (logging.INFO, "scope_blokkade id=voprognoses buiten profiel") in berichten


# --- Issue #87: catalogustitels voor bronvermelding ---


def test_catalogus_titel_vindt_cbs_bron():
    cbs_entries = [{"_cbs_id": "85423NED", "bron": "MBO; deelnemers naar geslacht en niveau"}]
    with patch("tools.catalog._cbs", return_value=cbs_entries), patch("tools.catalog._rio_duo", return_value=[]):
        assert catalogus_titel("85423NED") == "MBO; deelnemers naar geslacht en niveau"


def test_catalogus_titel_vindt_rio_duo_bron():
    rio_entries = [{"_ckan_id": "p02ho1ejrs", "bron": "Eerstejaars ingeschrevenen hoger onderwijs"}]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=rio_entries):
        assert catalogus_titel("p02ho1ejrs") == "Eerstejaars ingeschrevenen hoger onderwijs"


def test_catalogus_titel_vindt_rio_resource_bron():
    rio_entries = [{"_rio_resource": "organisatorische-eenheden", "bron": "Organisatorische eenheden"}]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=rio_entries):
        assert catalogus_titel("organisatorische-eenheden") == "Organisatorische eenheden"


def test_catalogus_titel_valt_terug_op_dataset_id():
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=[]):
        assert catalogus_titel("onbekend-id") == "onbekend-id"


def test_resource_titel_bij_index():
    rio_entries = [{"_ckan_id": "p02ho1ejrs", "_resources": [{"naam": "A"}, {"naam": "B"}]}]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=rio_entries):
        assert resource_titel("p02ho1ejrs", 1) == "B"


def test_resource_titel_bij_naam_substring():
    rio_entries = [{"_ckan_id": "p02ho1ejrs", "_resources": [{"naam": "Niveau opleiding"}, {"naam": "Geslacht"}]}]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=rio_entries):
        assert resource_titel("p02ho1ejrs", "niveau") == "Niveau opleiding"


def test_resource_titel_geeft_none_bij_onbekende_index():
    rio_entries = [{"_ckan_id": "p02ho1ejrs", "_resources": [{"naam": "A"}]}]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=rio_entries):
        assert resource_titel("p02ho1ejrs", 5) is None


def test_resource_titel_geeft_none_bij_onbekende_substring():
    rio_entries = [{"_ckan_id": "p02ho1ejrs", "_resources": [{"naam": "A"}]}]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=rio_entries):
        assert resource_titel("p02ho1ejrs", "bestaat-niet") is None


def test_resource_titel_leest_een_tekst_getal_als_index_zoals_het_laden():
    """Het model geeft `resource` vaak als tekst ("1"); het laden leest dat als index (#944), de bronregel ook (#1483)."""
    rio_entries = [{"_ckan_id": "p02ho1ejrs", "_resources": [{"naam": "2021 a"}, {"naam": "2021 b"}, {"naam": "c"}]}]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=rio_entries):
        assert resource_titel("p02ho1ejrs", "1") == "2021 b"
        assert resource_titel("p02ho1ejrs", " 2 ") == "c"
        assert resource_titel("p02ho1ejrs", "7") is None


def test_resource_titel_leest_een_tekst_getal_bij_rio_als_naam():
    """riodata leest een tekst nooit als index: bij RIO blijft "1" een naamdeel."""
    rio_entries = [{"_rio_resource": "x", "_resources": [{"naam": "A"}, {"naam": "versie 1"}]}]
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=rio_entries):
        assert resource_titel("x", "1") == "versie 1"


def test_cijferresource_staat_in_de_catalogus_en_duo_gebruikt_dezelfde():
    from tools import catalog, duo

    assert duo.cijferresource is catalog.cijferresource
    assert catalog.cijferresource("4") == 4 and catalog.cijferresource("Geslacht") == "Geslacht"


def test_resource_titel_geeft_none_voor_onbekende_dataset():
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=[]):
        assert resource_titel("onbekend-id") is None


def test_dataset_counts_per_source():
    from tools.catalog import dataset_counts

    cbs = [{"identifier": "a"}, {"identifier": "b", "_archief": True}]
    rio_duo = [
        {"leverancier": "DUO"},
        {"leverancier": "DUO"},
        {"leverancier": "RIO"},
        {"leverancier": "SBB"},  # niet ondersteund, telt niet mee
    ]
    with patch("tools.catalog._cbs", return_value=cbs), patch("tools.catalog._rio_duo", return_value=rio_duo):
        assert dataset_counts() == {"CBS": 2, "DUO": 2, "RIO": 1}
    from tools.catalog import CHAT_BRONNEN

    assert set(CHAT_BRONNEN) == {"CBS", "DUO", "RIO"}


# Live-audit 8 (#200): ROA en UWV staan in de catalogus, maar de chat heeft er geen
# datatool voor. Sonnet schreef daarop "een UWV-koppeling bestaat niet".
_ROA_OUD = {"leverancier": "ROA", "_roa_id": "ais2028", "bron": "AIS tot 2028", "title": "vacatures roa prognose"}
_UWV = {
    "leverancier": "UWV",
    "_ckan_id": "uwv-open-match-data",
    "bron": "UWV Open Match Data",
    "title": "vacatures uwv",
}
_DUO = {"leverancier": "DUO", "_ckan_id": "p01hoinges", "bron": "Ingeschrevenen hbo", "title": "vacatures duo"}


def test_catalogusbron_zonder_datatool_is_gemarkeerd_in_zoekresultaat():
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=[_ROA_OUD, _DUO]):
        hits = {h["bron"]: h for h in treffers(search_catalog("vacatures", source="riodata"))}
    assert hits["AIS tot 2028"]["opvraagbaar"] is False
    assert "niet op te vragen" in hits["AIS tot 2028"]["melding"]
    assert "opvraagbaar" not in hits["Ingeschrevenen hbo"]


def test_dataset_details_van_catalogusbron_zonder_datatool_meldt_dat():
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=[_ROA_OUD]):
        details = json.loads(dataset_details("ais2028"))
    assert details["opvraagbaar"] is False
    assert "niet bestaat" in details["melding"]


def test_catalogusbron_met_eigen_tool_noemt_die_tool():
    """UWV en ROA AIS 2030 hebben een eigen tool (#441): 'niet op te vragen' zou dan onwaar zijn."""
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=[_UWV]):
        hit = treffers(search_catalog("vacatures", source="riodata"))[0]
        details = json.loads(dataset_details("uwv-open-match-data"))
    for uit in (hit, details):
        assert uit["via_tool"] == "get_uwv_vacatures"
        assert "opvraagbaar" not in uit


# --- #17: een volzin wordt als trefwoorden gezocht, met een hint ---

_HINT_ENTRIES = [{"identifier": "ds1", "_cbs_id": "12345", "title": "voltijd ingeschrevenen hoger onderwijs"}]


def _zoek_envelop(query):
    with patch("tools.catalog._cbs", return_value=_HINT_ENTRIES), patch("tools.catalog._rio_duo", return_value=[]):
        return envelop(search_catalog(query, source="cbs"))


def _zoek(query):
    return _zoek_envelop(query).get("kandidaten", [])


def test_volzin_query_is_normalised_and_the_hint_is_in_the_response():
    uitkomst = _zoek_envelop("Hoeveel voltijd ingeschrevenen heeft de universiteit eigenlijk in het hoger onderwijs?")

    assert uitkomst["kandidaten"][0]["_cbs_id"] == "12345"
    (hint,) = uitkomst["meldingen"]
    assert "Query genormaliseerd naar trefwoorden" in hint
    assert "?" not in hint.split("'")[1]


def test_short_keyword_query_is_left_alone():
    uitkomst = _zoek_envelop("voltijd ingeschrevenen")

    assert len(uitkomst["kandidaten"]) == 1 and "meldingen" not in uitkomst


def test_trailing_punctuation_does_not_break_the_match():
    assert _zoek("ingeschrevenen?")[0]["_cbs_id"] == "12345"


def test_tool_description_shows_a_good_and_a_bad_query():
    from tools.schemas import TOOL_SCHEMAS

    schema = next(t for t in TOOL_SCHEMAS if t["function"]["name"] == "search_catalog")
    beschrijving = schema["function"]["parameters"]["properties"]["query"]["description"]
    assert "Goed:" in beschrijving and "Fout:" in beschrijving


# --- #350: waarschuwingstekst scoort niet; archief pas na de filters ---


def _zoek_catalogus(query: str, cbs=(), rio=(), **kwargs) -> list[dict]:
    with patch("tools.catalog._cbs", return_value=list(cbs)), patch("tools.catalog._rio_duo", return_value=list(rio)):
        resultaat = search_catalog(query, **kwargs)
    uitkomst = envelop(resultaat)
    return uitkomst["kandidaten"] if uitkomst["status"] == "candidates" else []


def test_niet_geschikt_voor_scoort_niet_maar_blijft_zichtbaar():
    entries = [{"identifier": "a", "title": "instroom", "niet_geschikt_voor": "Niet geschikt voor gemeente"}]
    assert _zoek_catalogus("gemeente", cbs=entries, source="cbs") == []
    [hit] = _zoek_catalogus("instroom", cbs=entries, source="cbs")
    assert hit["niet_geschikt_voor"] == "Niet geschikt voor gemeente"


def test_afgevallen_actieve_hit_blokkeert_geen_passende_archiefhit():
    entries = [
        {"identifier": "actief", "title": "instroom", "_archief": False, "_geo_niveau": ["landelijk"]},
        {"identifier": "archief", "title": "instroom", "_archief": True, "_geo_niveau": ["gemeente"]},
    ]
    hits = _zoek_catalogus("instroom", cbs=entries, source="cbs", geo_niveau="gemeente")
    assert [h["identifier"] for h in hits] == ["archief"]


def test_historische_vraag_kiest_direct_het_archief():
    entries = [
        {"identifier": "actief", "title": "instroom", "_archief": False},
        {"identifier": "archief", "title": "instroom", "_archief": True},
    ]
    hits = _zoek_catalogus("historische instroom", cbs=entries, source="cbs")
    assert hits[0]["identifier"] == "archief"


# --- #334: de bron van een instellingsvraag kiest de code ---


def test_instellingsvraag_zoekt_in_duo_en_rio_ook_als_het_model_cbs_stuurt():
    cbs = [{"_cbs_id": "85423NED", "title": "voltijd studenten"}]
    duo = [{"_ckan_id": "p01hoinges", "leverancier": "DUO", "title": "voltijd studenten"}]
    with patch("tools.catalog.instelling.noemt_instelling", return_value=True):
        hits = _zoek_catalogus("voltijd studenten Hogeschool Utrecht", cbs=cbs, rio=duo, source="cbs")
    assert [h["_ckan_id"] for h in hits] == ["p01hoinges"]


def test_instellingsvraag_valt_terug_op_cbs_zonder_duo_of_rio_treffer():
    cbs = [{"_cbs_id": "85423NED", "title": "voltijd studenten"}]
    with patch("tools.catalog.instelling.noemt_instelling", return_value=True):
        hits = _zoek_catalogus("voltijd studenten Hogeschool Utrecht", cbs=cbs, source="cbs")
    assert [h["_cbs_id"] for h in hits] == ["85423NED"]


def test_vraag_zonder_instelling_houdt_de_gekozen_bron():
    cbs = [{"_cbs_id": "85423NED", "title": "voltijd studenten"}]
    duo = [{"_ckan_id": "p01hoinges", "leverancier": "DUO", "title": "voltijd studenten"}]
    with patch("tools.catalog.instelling.noemt_instelling", return_value=False):
        hits = _zoek_catalogus("voltijd studenten", cbs=cbs, rio=duo, source="cbs")
    assert [h["_cbs_id"] for h in hits] == ["85423NED"]


def test_genoemde_datasets_vindt_ids_uit_de_catalogus_in_een_vraag():
    from tools.catalog import genoemde_datasets

    vraag = "Hoeveel studenten volgens mbo-studenten-per-instelling en p01hoinges, niet p01hoxyz?"
    assert set(genoemde_datasets(vraag)) == {"mbo-studenten-per-instelling", "p01hoinges"}


# --- Zoekkaart in de zoekhit (#358) ---

_ZOEKKAART = {
    "teleenheid": "personen",
    "inschrijvingstype": "hoofdinschrijvingen",
    "peildatum": "1 oktober",
    "uitsluitingen": [],
    "publicatieregels": ["1–4 gepubliceerd als 4"],
}


def _duo_hit(zoekkaart) -> dict:
    duo = {
        "title": "Ingeschrevenen hoger onderwijs",
        "leverancier": "DUO",
        "_ckan_id": "p01hoinges",
        "_zoekkaart": zoekkaart,
    }
    with patch("tools.catalog._cbs", return_value=[]), patch("tools.catalog._rio_duo", return_value=[duo]):
        return treffers(search_catalog("ingeschrevenen hoger onderwijs", source="duo"))[0]


def test_zoekhit_draagt_de_duo_zoekkaart_zonder_lege_delen():
    hit = _duo_hit(_ZOEKKAART)
    assert hit["zoekkaart"] == {
        "teleenheid": "personen",
        "inschrijvingstype": "hoofdinschrijvingen",
        "peildatum": "1 oktober",
        "publicatieregels": ["1–4 gepubliceerd als 4"],
    }
    assert "_zoekkaart" not in hit


@pytest.mark.parametrize("zoekkaart", [None, {"teleenheid": None, "uitsluitingen": [], "publicatieregels": []}])
def test_zoekhit_zonder_gevulde_zoekkaart_heeft_er_geen(zoekkaart):
    assert "zoekkaart" not in _duo_hit(zoekkaart)


def test_echte_duo_hit_draagt_de_zoekkaart_van_riodata():
    """p01hoinges heeft in riodata een gevulde zoekkaart: teleenheid personen, peildatum 1 oktober."""
    hits = treffers(search_catalog("ingeschrevenen hoger onderwijs", source="duo"))
    hit = next(h for h in hits if h.get("_ckan_id") == "p01hoinges")
    assert hit["zoekkaart"]["teleenheid"] == "personen"
    assert hit["zoekkaart"]["peildatum"] == "1 oktober"


# --- #358 stap 1: een zoekhit draagt alleen wat het model nodig heeft om te kiezen ---


def _hit_van(entry: dict, query: str = "ingeschrevenen") -> dict:
    with patch("tools.catalog._cbs", return_value=[entry]), patch("tools.catalog._rio_duo", return_value=[]):
        (hit,) = treffers(search_catalog(query, source="cbs"))
    return hit


def test_zoekhit_laat_verrijking_voor_de_site_weg():
    """Voorbeeldvragen, tags, combineerbaar_met, doel en beschrijving wogen per RIO-hit 4.800 tekens; ze
    staan in dataset_details, niet in de hit (#358)."""
    entry = {
        "_cbs_id": "1NED",
        "bron": "Ingeschrevenen",
        "beschrijving": "ingeschrevenen per jaar",
        "doel": "doel",
        "voorbeeldvragen": ["Hoeveel ingeschrevenen?"],
        "tags": ["ingeschrevenen"],
        "combineerbaar_met": ["x"],
        "kolomtoelichting": {"A": "b"},
        "waardenbereik": {"A": [1, 2]},
        "categorie": "c",
        "sectie": "s",
        "frequentie": "jaarlijks",
        "repositories": [],
        "publieke_producten": [],
        "_dimensies": ["Geslacht"],
        "_kolommen": {"Geslacht": ["Totaal"]},
    }
    hit = _hit_van(entry)
    assert set(hit) == {
        "dataset_id",
        "geraakt",
        "bron",
        "status",
        "_cbs_id",
        "_dimensies",
        "samenvatting",
    }  # geen documentatie: die staat in dataset_details
    assert hit["samenvatting"] == "ingeschrevenen per jaar"  # terugval op de beschrijving


def test_zoekhit_samenvatting_is_kort_en_lege_velden_blijven_weg():
    lang = "ingeschrevenen " * 30
    entry = {
        "_cbs_id": "1NED",
        "bron": "Ingeschrevenen",
        "samenvatting": lang,
        "filters": [],
        "sub_resources": [],
        "_rio_resource": None,
        "_meetwaarden": [],
        "niet_geschikt_voor": None,
        "_archief": False,
    }
    hit = _hit_van(entry)
    assert len(hit["samenvatting"]) == 200 and hit["samenvatting"].endswith("…")
    assert "filters" not in hit and "sub_resources" not in hit and "_rio_resource" not in hit
    assert "_meetwaarden" not in hit and "niet_geschikt_voor" not in hit
    assert hit["_archief"] is False  # een False is geen leeg veld


def test_zoekhit_begrenst_lange_lijsten_met_een_teller():
    entry = {
        "_cbs_id": "1NED",
        "bron": "Ingeschrevenen",
        "_meetwaarden": [f"Maat_{i}" for i in range(20)],
        "niet_geschikt_voor": ["a", "b", "c", "d", "e"],
        "_dimensies": [f"D{i}" for i in range(20)],
    }
    hit = _hit_van(entry)
    assert hit["_meetwaarden"][:12] == [f"Maat_{i}" for i in range(12)]
    assert hit["_meetwaarden"][12] == "… en 8 meer (zie dataset_details)" and len(hit["_meetwaarden"]) == 13
    assert hit["niet_geschikt_voor"] == ["a", "b", "c", "… en 2 meer (zie dataset_details)"]
    assert len(hit["_dimensies"]) == 20  # dimensies zijn de keuzebasis: nooit afgekapt


_AUDITTERMEN = (
    "mbo studenten niveau leerweg",
    "mbo opleidingen aanbod",
    "hbo instellingen locaties",
    "ingeschrevenen hbo",
    "croho opleidingen hbo",
    "eerstejaars hbo",
    "mbo studenten gemeente",
    "examenlicenties mbo",
)


@pytest.mark.parametrize("term", _AUDITTERMEN)
def test_zoekresultaat_past_in_het_toolbudget(term):
    """Audit 19-10 (#358): bij top_n=15 gingen 8 van 12 termen over de 12.000 tekens die het model ziet
    (agent/run.py _MAX_TOOL_RESULT_CHARS); het las de afkapmelding en miste de rest. Op de echte catalogus."""
    from tools import ho_markers

    with ho_markers.beurtvraag(f"Hoeveel hbo-studenten zijn er? {term}"):
        tekst = search_catalog(term, top_n=15)
    assert len(tekst) <= 12000, f"{term}: {len(tekst)} tekens"


def test_zoekresultaat_laat_hele_treffers_weg_binnen_het_budget(monkeypatch):
    """#358: boven het toolbudget kapte de loop de JSON af; nu vallen hele treffers af, met een melding."""
    from tools import catalog

    entries = [
        {
            "_cbs_id": f"{10000 + i}NED",
            "bron": f"Ingeschrevenen {i}",
            "samenvatting": "x" * 150,
            "_dimensies": ["Geslacht"],
        }
        for i in range(15)
    ]
    monkeypatch.setattr(catalog, "TOOL_RESULT_MAX_CHARS", 1500)
    with patch("tools.catalog._cbs", return_value=entries), patch("tools.catalog._rio_duo", return_value=[]):
        tekst = search_catalog("ingeschrevenen", source="cbs", top_n=15)
    uit = envelop(tekst)  # geldige JSON, geen afgekapte tekst
    assert len(tekst) <= 1500
    hits = uit["kandidaten"]
    (melding,) = uit["meldingen"]
    assert 1 <= len(hits) < 15 and hits[0]["_cbs_id"] == "10000NED"  # van achteren weggelaten
    assert f"{15 - len(hits)} treffer(s) weggelaten" in melding and "1500 tekens" in melding
    # Ruim binnen het budget blijft alles staan en komt er geen melding.
    monkeypatch.setattr(catalog, "TOOL_RESULT_MAX_CHARS", 100000)
    with patch("tools.catalog._cbs", return_value=entries), patch("tools.catalog._rio_duo", return_value=[]):
        uit = envelop(search_catalog("ingeschrevenen", source="cbs", top_n=15))
    assert len(uit["kandidaten"]) == 15 and "meldingen" not in uit


def test_dataset_details_draagt_de_documentatielink():
    """De bronpagina staat sinds #358 niet in de zoekhit maar in dataset_details (de prompt verwijst ernaar)."""
    from tools.catalog import dataset_details

    for dataset_id in ("p01hoinges", "85423NED", "aangeboden-opleidingen"):
        details = json.loads(dataset_details(dataset_id))
        assert details["documentatie"]["url"].startswith("https://"), dataset_id


def test_daar_is_een_stopwoord():
    """#838: "dar" in de stopwoordenlijst was een tikfout voor "daar"; "daar" telde mee als zoekterm."""
    from tools.catalog import _filter_stopwoorden

    assert _filter_stopwoorden(["studenten", "daar"]) == ["studenten"]
