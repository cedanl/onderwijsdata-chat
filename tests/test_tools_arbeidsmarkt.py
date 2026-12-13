"""Arbeidsmarkt-tools: echte bronwaarden, peildatum uit de data, dezelfde scopepoort (#441, #435).

CH-37: get_roa_benchmark gaf vaste, in de code geschreven waarden ("~80%") als ROA-cijfers door,
en beide tools liepen buiten de scopepoort. CH-23: ze haalden private functies uit
data/dashboard.py, terwijl dashboards overal uit staan. #449: get_uwv_vacatures telde clusters
die bij twee sectoren horen dubbel en zei niet dat UWV geen opleidingsniveau kent. #450:
get_roa_benchmark gooide de regionale prognoses weg en kende de mastersectoren niet. #460: met
een sector las het model onze clustertoewijzing en weging als werk van UWV.
"""

import ast
import json
import re
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from data import arbeidsmarkt
from tools.arbeidsmarkt import get_roa_benchmark, get_uwv_vacatures

_UWV = pd.DataFrame(
    {
        "PEILDATUM": ["16-05-2023"] * 6,
        "PROVINCIE": ["Utrecht", "Utrecht", "Utrecht", "Gelderland", "Friesland", "Onbekend"],
        "GEMEENTE": ["Utrecht", "Amersfoort", "Utrecht", "Arnhem", "Leeuwarden", None],
        "BEROEPENCLUSTER": ["Zorg en welzijn", "ICT", "ICT", "ICT", "ICT", "ICT"],
        "AANTAL": [900, 200, 100, 50, 30, 5],
    }
)


# De thema's zoals editie 2026 ze spelt; de app leest ze uit het bestand (#1091).
_SIS_THEMA = "Schoolverlatersinformatie (SIS 2025)"
_PROGNOSE_THEMA = "Risicoindicatoren en arbeidsmarktprognoses tot 2030, actualisering"


def _roa_rij(regio, niveau, onderwerp, perc=None, aantal=None, typering=None, thema=_SIS_THEMA):
    return {
        "regionaam": regio,
        "thema": thema,
        "aggregatieniveau": arbeidsmarkt._ROA_SECTOR if " - " in niveau else arbeidsmarkt._ROA_NIVEAU,
        "detailniveau": niveau,
        "onderwerp": onderwerp,
        "perc": perc,
        "aantal": aantal,
        "typering": typering,
        "versie": "v20251218",
    }


_ITA = "ITA toekomstige arbeidsmarktsituatie in 2030"
_ROA = pd.DataFrame(
    [
        _roa_rij("Nederland", "Mbo4", "werkloosheid", perc="3"),
        _roa_rij("Nederland", "Bachelor", "vast dienstverband", perc="77"),
        _roa_rij("Nederland", "Vmbo-g/t", "werkloosheid", perc="9"),  # buiten het profiel
        _roa_rij(
            "Groningen",
            "Mbo4",
            "ITA toekomstige arbeidsmarktsituatie in 2030",
            typering="slecht",
            thema=_PROGNOSE_THEMA,
        ),
        _roa_rij(
            "Nederland",
            "Mbo4",
            "ITA toekomstige arbeidsmarktsituatie in 2030",
            typering="redelijk",
            thema=_PROGNOSE_THEMA,
        ),
        # Regionaal heeft ROA alleen de prognose, geen schoolverlatersinformatie.
        _roa_rij("Midden-Utrecht", "Mbo4", _ITA, typering="goed", thema=_PROGNOSE_THEMA),
        _roa_rij("provincie Utrecht", "Mbo4", _ITA, typering="redelijk", thema=_PROGNOSE_THEMA),
        _roa_rij("Nederland", "Mbo4 - techniek en ict", _ITA, typering="slecht", thema=_PROGNOSE_THEMA),
        _roa_rij("Nederland", "Master - techniek en ict", "werkloosheid", perc="4"),
    ]
)


@pytest.fixture
def bronnen():
    with (
        patch.object(arbeidsmarkt, "_uwv", return_value=_UWV),
        patch.object(arbeidsmarkt, "_roa", return_value=_ROA),
        patch("tools.arbeidsmarkt.scope_blokkade", return_value=None),
    ):
        yield


def test_roa_geeft_alleen_bronwaarden_landelijk_en_binnen_het_profiel(bronnen):
    uit = json.loads(get_roa_benchmark())

    assert uit["versie"] == "v20251218"
    assert uit["schoolverlaters"] == {
        "Mbo4": {"werkloosheid": {"perc": 3}},
        "Bachelor": {"vast dienstverband": {"perc": 77}},
    }
    # Landelijk: de regionale typering (Groningen) wint niet.
    assert uit["prognose_tot_2030"] == {
        "Mbo4": {"ITA toekomstige arbeidsmarktsituatie in 2030": {"typering": "redelijk"}}
    }
    assert "~" not in json.dumps(uit)


def test_roa_zonder_regio_is_landelijk_zonder_terugval(bronnen):
    uit = json.loads(get_roa_benchmark())

    assert uit["regio"] == "Nederland"
    assert "terugval" not in uit and "regiotype" not in uit


def test_roa_bestaande_arbeidsmarktregio(bronnen):
    uit = json.loads(get_roa_benchmark(regio="midden-utrecht"))

    assert (uit["regio"], uit["regiotype"]) == ("Midden-Utrecht", "arbeidsmarktregio")
    assert uit["prognose_tot_2030"] == {"Mbo4": {_ITA: {"typering": "goed"}}}
    # Schoolverlatersinformatie is er alleen landelijk: dat staat erbij, het wordt niet stil vervangen.
    assert uit["schoolverlaters"]["Mbo4"] == {"werkloosheid": {"perc": 3}}
    assert uit["herkomst"] == {"schoolverlaters": "Nederland", "prognose_tot_2030": "Midden-Utrecht"}
    assert "Midden-Utrecht" in uit["terugval"] and "landelijk" in uit["terugval"]


def test_roa_provincie_op_haar_eigen_naam(bronnen):
    uit = json.loads(get_roa_benchmark(regio="Utrecht"))

    assert (uit["regio"], uit["regiotype"]) == ("provincie Utrecht", "provincie")
    assert uit["prognose_tot_2030"] == {"Mbo4": {_ITA: {"typering": "redelijk"}}}


def test_roa_utrecht_kiest_de_provincie_en_noemt_de_arbeidsmarktregio(bronnen):
    """#966: "regio Utrecht" werd stil de provincie, en het antwoord zei dat ROA de arbeidsmarktregio niet had."""
    uit = json.loads(get_roa_benchmark(regio="Utrecht"))

    assert uit["regio"] == "provincie Utrecht"
    assert uit["aanname"] == (
        "'Utrecht' is gelezen als provincie Utrecht. Onder die naam heeft ROA ook de arbeidsmarktregio "
        "Midden-Utrecht (regio='Midden-Utrecht'). Zeg in het antwoord welke regio je toont en welke er onder die naam "
        "nog meer is; zeg niet dat ROA daarvoor geen cijfers heeft."
    )


@pytest.mark.parametrize("regio", ["Midden-Utrecht", "provincie Utrecht", None])
def test_roa_een_eenduidige_regio_heeft_geen_aanname(bronnen, regio):
    assert "aanname" not in json.loads(get_roa_benchmark(regio=regio))


# De regionamen van ROA AIS 2030 (v20251218), zoals arbeidsmarkt.roa_regios() ze geeft.
_ROA_REGIOS = [
    "Achterhoek", "Amersfoort", "Drechtsteden", "Drenthe", "Flevoland", "FoodValley", "Friesland",
    "Gooi en Vechtstreek", "Gorinchem", "Groningen", "Groot Amsterdam", "Haaglanden", "Helmond-De Peel",
    "Holland Rijnland", "Midden-Brabant", "Midden-Gelderland", "Midden-Holland", "Midden-Limburg", "Midden-Utrecht",
    "Nederland", "Noord-Holland Noord", "Noord-Limburg", "Noordoost-Brabant", "Regio Zwolle", "Rijk van Nijmegen",
    "Rijnmond", "Rivierenland", "Twente", "Veluwe Stedendriehoek", "West-Brabant", "Zaanstreek/Waterland", "Zeeland",
    "Zuid-Holland Centraal", "Zuid-Kennemerland en IJmond", "Zuid-Limburg", "Zuidoost-Brabant", "provincie Drenthe",
    "provincie Flevoland", "provincie Fryslân", "provincie Gelderland", "provincie Groningen", "provincie Limburg",
    "provincie Noord-Brabant", "provincie Noord-Holland", "provincie Overijssel", "provincie Utrecht",
    "provincie Zeeland", "provincie Zuid-Holland",
]  # fmt: skip


@pytest.mark.parametrize(
    ("naam", "gekozen", "andere"),
    [
        ("Utrecht", "provincie Utrecht", ["Midden-Utrecht"]),
        ("utrecht", "provincie Utrecht", ["Midden-Utrecht"]),
        ("Gelderland", "provincie Gelderland", ["Midden-Gelderland"]),
        ("Limburg", "provincie Limburg", ["Midden-Limburg", "Noord-Limburg", "Zuid-Limburg"]),
        ("Noord-Holland", "provincie Noord-Holland", ["Noord-Holland Noord"]),
        ("Zuid-Holland", "provincie Zuid-Holland", ["Zuid-Holland Centraal"]),
        # Een arbeidsmarktregio met de naam van haar provincie wint (zelfde gebied); de provincie staat ernaast.
        ("Groningen", "Groningen", ["provincie Groningen"]),
        ("Drenthe", "Drenthe", ["provincie Drenthe"]),
        ("Flevoland", "Flevoland", ["provincie Flevoland"]),
        ("Zeeland", "Zeeland", ["provincie Zeeland"]),
        # Eenduidig: een volledige naam, een provincie zonder gelijknamige regio, of een deel van een woord.
        ("Midden-Utrecht", "Midden-Utrecht", []),
        ("provincie Utrecht", "provincie Utrecht", []),
        ("Overijssel", "provincie Overijssel", []),
        ("Noord-Brabant", "provincie Noord-Brabant", []),
        ("Twente", "Twente", []),
    ],
)
def test_roa_andere_regios_met_dezelfde_naam(naam, gekozen, andere):
    with patch.object(arbeidsmarkt, "roa_regios", return_value=_ROA_REGIOS):
        assert arbeidsmarkt.roa_regio(naam) == gekozen
        assert arbeidsmarkt.roa_regio_alternatieven(naam, gekozen) == andere


def test_roa_regio_zonder_cijfers_voor_de_sector_valt_terug_op_landelijk(bronnen):
    with patch.object(arbeidsmarkt, "roa_sectoren", return_value=["Mbo4 - techniek en ict"]):
        uit = json.loads(get_roa_benchmark("Mbo4 - techniek en ict", regio="Midden-Utrecht"))

    assert uit["prognose_tot_2030"] == {"Mbo4 - techniek en ict": {_ITA: {"typering": "slecht"}}}
    assert uit["herkomst"]["prognose_tot_2030"] == "Nederland"


# "Midden Utrecht" is sinds #1615 wel Midden-Utrecht: koppeltekens tellen niet (tests/test_roa_namen.py).
@pytest.mark.parametrize("regio", ["Atlantis", "Utrech", "Utrecht Midden"])
def test_roa_onbekende_regio_noemt_de_geldige_en_raadt_niet(bronnen, regio):
    uit = get_roa_benchmark(regio=regio)

    with pytest.raises(json.JSONDecodeError):
        json.loads(uit)
    assert "Midden-Utrecht" in uit and "provincie Utrecht" in uit


def test_roa_kent_de_mastersectoren(bronnen):
    """ROA noemt het niveau 'Master, doctor' maar de sectoren 'Master - …'; die vielen buiten de lijst."""
    assert "Master - techniek en ict" in arbeidsmarkt.roa_sectoren()

    uit = json.loads(get_roa_benchmark("Master - techniek en ict"))

    assert uit["schoolverlaters"] == {"Master - techniek en ict": {"werkloosheid": {"perc": 4}}}


def test_roa_onbekende_sector_noemt_de_geldige(bronnen):
    with patch.object(arbeidsmarkt, "roa_sectoren", return_value=["Mbo4 - techniek en ict"]):
        uit = get_roa_benchmark("ICT")

    assert "Mbo4 - techniek en ict" in uit


@pytest.mark.parametrize("onderdeel", ["Zorg en welzijn", "Psychologie"])
def _laagrij(regio, naam, laag, typering):
    rij = _roa_rij(regio, naam, _ITA, typering=typering, thema=_PROGNOSE_THEMA)
    return rij | {"aggregatieniveau": arbeidsmarkt.ROA_AGGREGATIE[laag]}


# #1500: een mbo-naam als subsector én type (dezelfde cijfers bij ROA), een mbo-type, en een vmbo-naam buiten het profiel.
_ROA_MBO = pd.DataFrame(
    [
        _laagrij("Nederland", "Mbo3 - economie en administratie", "subsector", "goed"),
        _laagrij("Nederland", "Mbo3 - economie en administratie", "type", "goed"),
        _laagrij("Midden-Utrecht", "Mbo3 - economie en administratie", "subsector", "matig"),
        _laagrij("Nederland", "Mbo4 - horeca", "type", "slecht"),
        _laagrij("Nederland", "Vmbo-b/k, mbo1 - techniek en ict", "subsector", "goed"),
        _laagrij("Nederland", "Master - recht", "type", "redelijk"),
        _roa_rij("Nederland", "Mbo4", "werkloosheid", perc="3"),  # het SIS-thema van het bestand
    ]
)


def test_roa_mbo_namen_met_hun_lagen_fijnste_eerst():
    with patch.object(arbeidsmarkt, "_roa", return_value=_ROA_MBO):
        assert arbeidsmarkt.roa_categorienamen("mbo") == {
            "Mbo3 - economie en administratie": ("type", "subsector"),
            "Mbo4 - horeca": ("type",),
        }


@pytest.mark.parametrize(
    ("lagen", "regio", "laag"),
    [
        (("type", "subsector"), "Nederland", "type"),
        (("type", "subsector"), "Midden-Utrecht", "subsector"),
        (("type",), "Midden-Utrecht", "type"),
        (("subsector", "sector"), "Midden-Utrecht", "subsector"),
        (("sector",), "Nederland", "sector"),
    ],
)
def test_roa_categorielaag_kiest_de_fijnste_en_met_een_regio_de_fijnste_regionale(lagen, regio, laag):
    assert arbeidsmarkt.roa_categorielaag(lagen, regio) == laag


def test_roa_mbo_subsector_en_type_in_de_tool():
    with (
        patch.object(arbeidsmarkt, "_roa", return_value=_ROA_MBO),
        patch("tools.arbeidsmarkt.scope_blokkade", return_value=None),
    ):
        regionaal = json.loads(get_roa_benchmark("Mbo3 - economie en administratie", regio="Midden-Utrecht"))
        horeca = json.loads(get_roa_benchmark("Mbo4 - horeca", regio="Midden-Utrecht"))
        landelijk = json.loads(get_roa_benchmark("Mbo4 - horeca"))
        buiten = get_roa_benchmark("Vmbo-b/k, mbo1 - techniek en ict")
        ho_type = get_roa_benchmark("Master - recht")

    assert regionaal["prognose_tot_2030"] == {"Mbo3 - economie en administratie": {_ITA: {"typering": "matig"}}}
    assert regionaal["herkomst"]["prognose_tot_2030"] == "Midden-Utrecht" and "meldingen" not in regionaal
    assert horeca["herkomst"] == {"schoolverlaters": "Nederland", "prognose_tot_2030": "Nederland"}
    assert horeca["meldingen"] == [
        "Opleidingstype alleen landelijk: ROA publiceert opleidingstypen niet per regio. De cijfers per opleidingstype "
        "gelden voor Nederland, niet voor Midden-Utrecht."
    ]
    assert landelijk["prognose_tot_2030"] == {"Mbo4 - horeca": {_ITA: {"typering": "slecht"}}}
    assert "meldingen" not in landelijk
    assert horeca["data_key"] != regionaal["data_key"]
    assert "is onbekend" in buiten and "Mbo4 - horeca" in buiten and "opleidingstypen" in buiten
    assert "is onbekend" in ho_type


@pytest.mark.parametrize("onderdeel", ["Zorg en welzijn", "Psychologie"])
def test_roa_onderdeel_buiten_het_ho_noemt_de_geldige_en_raadt_niet(bronnen, onderdeel):
    """#745: alleen de DUO-onderdelen van hbo/wo; een mbo-sector of een opleidingsnaam koppelt de tool niet."""
    uit = get_roa_benchmark(onderdeel=onderdeel)

    assert "geen hbo/wo-onderdeel" in uit and "GEDRAG_EN_MAATSCHAPPIJ" in uit


def test_roa_sector_en_onderdeel_samen_is_een_fout(bronnen):
    uit = get_roa_benchmark("Master - techniek en ict", onderdeel="TECHNIEK")

    assert uit == "Kies een ROA-opleidingssector of een DUO-onderdeel, niet beide."


def test_uwv_peildatum_komt_uit_de_data(bronnen):
    uit = json.loads(get_uwv_vacatures("Utrecht"))

    assert uit["peildatum"] == "2023-05-16"
    assert uit["totaal_vacatures"] == 1200
    assert uit["clusters"] == {"Zorg en welzijn": 900, "ICT": 300}


def test_uwv_sector_filtert_via_de_mapping(bronnen):
    with patch.dict(arbeidsmarkt.SECTOR_CLUSTER_MAP, {"GEZONDHEIDSZORG": ["Zorg en welzijn"]}, clear=True):
        uit = json.loads(get_uwv_vacatures("Utrecht", "GEZONDHEIDSZORG"))
        onbekend = get_uwv_vacatures("Utrecht", "Zorg")

    assert uit["gewogen_aandeel"]["vacatures_sector"] == 900
    assert uit["uwv_broncijfer"]["clusters"] == {"Zorg en welzijn": 900}
    assert "GEZONDHEIDSZORG" in onbekend


def test_uwv_onbekende_provincie_noemt_de_geldige(bronnen):
    assert "Gelderland" in get_uwv_vacatures("Atlantis")


# --- #449: geen dubbeltelling, geen niveau dat er niet is, uitsplitsing naar gemeente ---

_DEELKAART = {
    "TECHNIEK": ["Chauffeurs", "Programmeurs"],
    "ECONOMIE": ["Chauffeurs", "Accountants"],
    "Transport en logistiek": ["Chauffeurs"],
}
_DEELINDELING = {"TECHNIEK": "hbo/wo", "ECONOMIE": "hbo/wo", "Transport en logistiek": "mbo"}


@pytest.fixture
def gedeelde_clusters():
    uwv = pd.DataFrame(
        {
            "PEILDATUM": ["16-05-2023"] * 4,
            "PROVINCIE": ["Utrecht"] * 4,
            "GEMEENTE": ["Utrecht"] * 4,
            "BEROEPENCLUSTER": ["Chauffeurs", "Programmeurs", "Accountants", "Kappers"],
            "AANTAL": [2000, 500, 300, 100],
        }
    )
    with (
        patch.object(arbeidsmarkt, "_uwv", return_value=uwv),
        patch.dict(arbeidsmarkt.SECTOR_CLUSTER_MAP, _DEELKAART, clear=True),
        patch.dict(arbeidsmarkt.SECTOR_INDELING, _DEELINDELING, clear=True),
        patch("tools.arbeidsmarkt.scope_blokkade", return_value=None),
    ):
        yield


def test_uwv_cluster_in_twee_sectoren_telt_niet_dubbel(gedeelde_clusters):
    uit = json.loads(get_uwv_vacatures("Utrecht", "TECHNIEK"))
    techniek = uit["gewogen_aandeel"]
    economie = json.loads(get_uwv_vacatures("Utrecht", "ECONOMIE"))["gewogen_aandeel"]

    # Chauffeurs (2000) horen bij TECHNIEK én ECONOMIE: elk de helft, niet elk 2000.
    assert techniek["vacatures_sector"] == 1000 + 500
    assert economie["vacatures_sector"] == 1000 + 300
    assert techniek["vacatures_sector"] + economie["vacatures_sector"] <= uit["totaal_vacatures"]
    # De ruwe clustergetallen blijven staan; het resultaat zegt met wie een cluster gedeeld is en hoe er geteld is.
    assert uit["uwv_broncijfer"]["clusters"] == {"Chauffeurs": 2000, "Programmeurs": 500}
    assert techniek["gedeelde_clusters"] == {"Chauffeurs": ["ECONOMIE"]}
    assert "naar rato" in techniek["telling_sector"]


def test_uwv_mbo_en_hbo_wo_zijn_aparte_indelingen(gedeelde_clusters):
    """Mbo- en hbo/wo-sectoren delen elk dezelfde vacatures in; daartussen wordt niet gewogen."""
    uit = json.loads(get_uwv_vacatures("Utrecht", "Transport en logistiek"))["gewogen_aandeel"]

    assert uit["vacatures_sector"] == 2000
    assert "gedeelde_clusters" not in uit
    assert "naar rato" not in uit["telling_sector"]


def test_uwv_sectoren_van_een_indeling_tellen_nooit_op_tot_meer_dan_het_totaal():
    """Met de echte mapping: per indeling samen hooguit het totaal, ook met oneven aantallen."""
    kaart = arbeidsmarkt.SECTOR_CLUSTER_MAP
    clusters = sorted({c for cs in kaart.values() for c in cs})
    uwv = pd.DataFrame(
        {
            "PEILDATUM": "16-05-2023",
            "PROVINCIE": "Utrecht",
            "GEMEENTE": "Utrecht",
            "BEROEPENCLUSTER": [*clusters, "Niet in de mapping"],
            "AANTAL": [7 + i % 5 for i in range(len(clusters))] + [11],
        }
    )
    with (
        patch.object(arbeidsmarkt, "_uwv", return_value=uwv),
        patch("tools.arbeidsmarkt.scope_blokkade", return_value=None),
    ):
        per_sector = {s: json.loads(get_uwv_vacatures("Utrecht", s)) for s in kaart}

    totaal = int(uwv["AANTAL"].sum())
    for indeling in set(arbeidsmarkt.SECTOR_INDELING.values()):
        som = sum(
            u["gewogen_aandeel"]["vacatures_sector"]
            for s, u in per_sector.items()
            if arbeidsmarkt.SECTOR_INDELING[s] == indeling
        )
        assert som <= totaal, indeling


def test_elke_sector_in_de_mapping_hoort_bij_precies_een_indeling():
    """Zonder indeling weegt een sector niet mee met de sectoren die hetzelfde cluster hebben."""
    ruw = json.loads(arbeidsmarkt.SECTOR_CLUSTER_PATH.read_text())
    toegewezen = [s for sectoren in ruw["_indelingen"].values() for s in sectoren]

    assert sorted(toegewezen) == sorted(arbeidsmarkt.SECTOR_CLUSTER_MAP)


@pytest.mark.parametrize("args", [("Utrecht",), ("Utrecht", "GEZONDHEIDSZORG")])
def test_uwv_zegt_dat_het_opleidingsniveau_onbekend_is(bronnen, args):
    """De niveaukolommen zijn bij vacatures leeg: chauffeursbanen zijn geen hbo-vraag."""
    with patch.dict(arbeidsmarkt.SECTOR_CLUSTER_MAP, {"GEZONDHEIDSZORG": ["Zorg en welzijn"]}, clear=True):
        uit = json.loads(get_uwv_vacatures(*args))

    assert uit["opleidingsniveau"].startswith("onbekend")


def test_uwv_per_gemeente(bronnen):
    uit = json.loads(get_uwv_vacatures("Utrecht", gemeente="utrecht"))

    # In de spelling van de bron (#577): de tabel in de store en haar laadaanroep gebruiken die ook.
    assert uit["gemeente"] == "Utrecht"
    assert uit["totaal_vacatures"] == 1000
    assert uit["clusters"] == {"Zorg en welzijn": 900, "ICT": 100}


@pytest.mark.parametrize("gemeente", ["Atlantis", "Arnhem"])
def test_uwv_onbekende_gemeente_noemt_de_gemeenten_van_de_provincie(bronnen, gemeente):
    uit = get_uwv_vacatures("Utrecht", gemeente=gemeente)

    assert "Amersfoort" in uit and "Utrecht" in uit
    assert "Arnhem" not in uit.replace(f"'{gemeente}'", "")


# --- #460: UWV-cijfer, onze clustertoewijzing en onze weging staan apart ---

_MANIFEST = {"herkomst": "LLM-classificatie, niet van UWV", "mapping_versie": "2026-08-17", "model": "claude-x"}
# Een ontkenning mag UWV noemen; elke andere vermelding schrijft de toewijzing of weging aan UWV toe.
_ONTKENNING = re.compile(r"niet van UWV|geen UWV-cijfer")


def _strings(blok) -> list[str]:
    if isinstance(blok, dict):
        return [s for k, v in blok.items() for s in (k, *_strings(v))]
    if isinstance(blok, list):
        return [s for v in blok for s in _strings(v)]
    return [blok] if isinstance(blok, str) else []


@pytest.fixture
def manifest():
    with patch.dict(arbeidsmarkt.SECTOR_MANIFEST, _MANIFEST, clear=True):
        yield


def test_uwv_sector_scheidt_broncijfer_classificatie_en_weging(gedeelde_clusters, manifest):
    uit = json.loads(get_uwv_vacatures("Utrecht", "TECHNIEK"))

    assert uit["uwv_broncijfer"]["clusters"] == {"Chauffeurs": 2000, "Programmeurs": 500}
    assert uit["uwv_broncijfer"]["totaal_vacatures"] == uit["totaal_vacatures"] == 2900
    assert "ongewogen" in uit["uwv_broncijfer"]["toelichting"].lower()
    assert uit["lokale_classificatie"] == {
        "sector": "TECHNIEK",
        "clusters": ["Chauffeurs", "Programmeurs"],
        "toewijzing": uit["lokale_classificatie"]["toewijzing"],
        **_MANIFEST,
    }
    assert uit["gewogen_aandeel"]["vacatures_sector"] == 1500
    assert uit["gewogen_aandeel"]["gedeelde_clusters"] == {"Chauffeurs": ["ECONOMIE"]}
    assert "geen UWV-cijfer" in uit["gewogen_aandeel"]["telling_sector"]
    # Geen gewogen getal en geen sector meer op het hoogste niveau, naast de UWV-bron.
    assert not {"vacatures_sector", "sector", "clusters", "telling_sector", "gedeelde_clusters"} & set(uit)
    assert uit["totaal_vacatures"] == 2900


@pytest.mark.parametrize("sector", ["TECHNIEK", "Transport en logistiek"])
def test_uwv_sector_schrijft_toewijzing_en_weging_niet_aan_uwv_toe(gedeelde_clusters, sector):
    """'UWV deelt clusters toe' (#460): UWV staat alleen bij de ruwe aantallen, of in een ontkenning."""
    uit = json.loads(get_uwv_vacatures("Utrecht", sector))
    lokaal = _strings(uit["lokale_classificatie"]) + _strings(uit["gewogen_aandeel"])

    assert [s for s in lokaal if "UWV" in _ONTKENNING.sub("", s)] == []
    assert "LLM" in uit["lokale_classificatie"]["herkomst"]
    assert "niet van UWV" in uit["lokale_classificatie"]["herkomst"]
    assert "UWV" in uit["uwv_broncijfer"]["toelichting"]


def test_uwv_sector_zonder_manifest_noemt_versie_en_model_onbekend(gedeelde_clusters, tmp_path):
    bestand = tmp_path / "sector_cluster_mapping.json"
    bestand.write_text('{"TECHNIEK": ["Chauffeurs"]}')
    with patch.dict(arbeidsmarkt.SECTOR_MANIFEST, arbeidsmarkt.sector_mapping_manifest(bestand), clear=True):
        classificatie = json.loads(get_uwv_vacatures("Utrecht", "TECHNIEK"))["lokale_classificatie"]

    assert classificatie["mapping_versie"] == classificatie["model"] == "onbekend"
    assert "niet van UWV" in classificatie["herkomst"]


def test_uwv_sector_toont_de_grootste_clusters_in_beide_lagen(bronnen):
    clusters = [f"Cluster {i:02}" for i in range(20)]
    uwv = pd.DataFrame(
        {
            "PEILDATUM": "16-05-2023",
            "PROVINCIE": "Utrecht",
            "GEMEENTE": "Utrecht",
            "BEROEPENCLUSTER": clusters,
            "AANTAL": [100 - i for i in range(20)],
        }
    )
    with (
        patch.object(arbeidsmarkt, "_uwv", return_value=uwv),
        patch.dict(arbeidsmarkt.SECTOR_CLUSTER_MAP, {"TECHNIEK": clusters}, clear=True),
    ):
        uit = json.loads(get_uwv_vacatures("Utrecht", "TECHNIEK"))

    assert uit["lokale_classificatie"]["clusters"] == list(uit["uwv_broncijfer"]["clusters"]) == clusters[:15]
    assert uit["uwv_broncijfer"]["clusters_getoond"] == (
        "de 15 grootste van 20 beroepenclusters die de lokale classificatie aan TECHNIEK toewijst"
    )
    assert uit["gewogen_aandeel"]["vacatures_sector"] == sum(range(81, 101))


def test_uwv_sectorresultaat_houdt_zijn_meetwaarden(gedeelde_clusters):
    """De citaties lezen de geneste lagen: totaal, sectorgetal en clusters blijven meetwaarden."""
    from agent.meetwaarden import meetwaarden

    waarden = {(w.maat, max(w.cijfers)) for w in meetwaarden(get_uwv_vacatures("Utrecht", "TECHNIEK"))}

    assert waarden == {
        ("Vacatures", "2900"),
        ("Vacatures in de sector, lokaal gewogen", "1500"),
        ("Vacatures", "2000"),
        ("Vacatures", "500"),
    }


def test_uwv_zonder_sector_heeft_geen_classificatielagen(bronnen):
    uit = json.loads(get_uwv_vacatures("Utrecht"))

    assert uit["clusters"] == {"Zorg en welzijn": 900, "ICT": 300}
    assert not {"uwv_broncijfer", "lokale_classificatie", "gewogen_aandeel", "vacatures_sector"} & set(uit)


@pytest.mark.parametrize(
    ("tool", "args"),
    [(get_uwv_vacatures, ("Utrecht",)), (get_roa_benchmark, ()), (get_roa_benchmark, (None, "Utrecht"))],
)
def test_buiten_de_scopepoort_wordt_niets_geladen(tool, args):
    """Dezelfde fail-closed poort als CBS/DUO/RIO (CH-37): zonder scopebesluit geen data."""
    blokkade = json.dumps({"buiten_scope": True})
    with (
        patch("tools.arbeidsmarkt.scope_blokkade", return_value=blokkade),
        patch.object(arbeidsmarkt, "_uwv") as uwv,
        patch.object(arbeidsmarkt, "_roa") as roa,
    ):
        assert tool(*args) == blokkade

    uwv.assert_not_called()
    roa.assert_not_called()


def test_de_tools_hangen_niet_aan_de_dashboardlaag():
    """CH-23: de chattools importeerden private functies uit data/dashboard.py."""
    bron = Path(__file__).parent.parent / "tools" / "arbeidsmarkt.py"
    imports = {n.module for n in ast.walk(ast.parse(bron.read_text())) if isinstance(n, ast.ImportFrom) and n.module}
    assert not {m for m in imports if m.startswith("data.dashboard")}


def test_uwv_en_roa_ais2030_zijn_binnen_het_scopeprofiel():
    from tools.catalog import scope_blokkade

    assert scope_blokkade("uwv-open-match-data") is None
    assert scope_blokkade("ais2030") is None


def test_fryslan_is_friesland_en_onbekend_is_geen_provincie(bronnen):
    """#631: CBS spelt Fryslân, UWV Friesland; en 'Onbekend' (rijen zonder plaats) is geen keuze."""
    uit = json.loads(get_uwv_vacatures("Fryslân"))
    assert uit["provincie"] == "Friesland" and uit["totaal_vacatures"] == 30
    fout = get_uwv_vacatures("Narnia")
    assert "Friesland" in fout and "Onbekend" not in fout
