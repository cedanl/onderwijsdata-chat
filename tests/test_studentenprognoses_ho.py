"""DUO's studentenprognoses ho in de chat: zoeken, laden, noot en bronregel, zonder netwerk (#1678).

Het bestand `studentenprognoses-2026.xlsx` staat niet in CKAN; get_duo_data laadt het met de lader van onderwijsbronnen
(`duo.studentenprognoses_ho`). Hier leest die lader het bevroren fragment `tests/fixtures/gouden/
duo-studentenprognoses-ho-2026.xlsx` (14-12-2026, bron-URL in `bronnen.json`): tabblad `i` met de Universiteit Utrecht
(21PD), Hogeschool Utrecht (25DW) en de PThU (00DV, met '<5'). De evalvraag: "hoeveel studenten verwacht DUO in 2030 bij
de Universiteit Utrecht" (34.666 ingeschrevenen, prognose).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from onderwijsbronnen.duo import studentenprognoses_ho as sp

from agent.bronvermelding import bronnen_van
from core import bronactualiteit_overzicht
from scripts import bronping
from tests import gouden
from tests.retrieval_baseline import harnas
from tests.zoekuitkomst import envelop
from tools import catalog, duo, ho_markers, scopeprofiel, store
from tools.catalog import bron_titel, dataset_details, search_catalog
from tools.csv_export import naar_csv
from tools.duo import get_duo_data
from tools.query import query_data
from tools.snippet import generate

DATASET = "studentenprognoses-ho"
KEY = f"duo:{DATASET}:0"
EVALVRAAG = "hoeveel studenten verwacht DUO in 2030 bij de Universiteit Utrecht"


@pytest.fixture
def prognoses(monkeypatch):
    """De lader van het pakket op het bevroren fragment; elke aanroep geteld."""
    aanroepen: list[int] = []
    gelezen = gouden.studentenprognoses_ho()

    def laad(haler=None):
        aanroepen.append(1)
        return gelezen

    monkeypatch.setattr(sp, "laad", laad)
    return aanroepen


def _treffers(term: str) -> list[str]:
    with harnas.zonder_netwerk(), harnas.zonder_instellingsregister():
        uitkomst = envelop(search_catalog(term))
    return [t["dataset_id"] for t in uitkomst.get("kandidaten", [])]


# --- zoeken -----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("term", ["prognose", "verwachting", "raming", "prognose hbo", "prognose wo"])
def test_zoeken_op_prognose_verwachting_en_raming_vindt_het_bestand(term):
    assert DATASET in _treffers(term)


def test_de_evalvraag_staat_in_de_evals_en_vindt_het_bestand_als_eerste():
    evals = json.loads((Path(__file__).parent / "e2e" / "evaluations.json").read_text(encoding="utf-8"))["evaluations"]
    [ev] = [e for e in evals if e["label"] == "studentenprognose-uu-2030"]
    assert ev["message"].rstrip("?").lower() == EVALVRAAG.lower()
    assert ev["expected"]["datasets"] == [f"duo:{DATASET}"] and "get_duo_data" in ev["expected"]["must_contain_tools"]
    assert _treffers(ev["message"])[0] == DATASET
    assert _treffers("prognose studenten universiteit")[0] == DATASET


def test_een_mbo_prognosevraag_krijgt_het_mbo_bestand_en_niet_het_ho_bestand():
    treffers = _treffers("prognose mbo studenten per instelling")
    assert treffers[0] == "studentprognoses-mbo-per-instelling"
    assert DATASET not in treffers


@pytest.mark.parametrize(
    "term", ["studenten hoger onderwijs per woongemeente", "inschrijvingen hbo", "ingeschrevenen wo per instelling"]
)
def test_zonder_prognosewoord_staat_het_bestand_niet_tussen_de_tellingen(term):
    """Het bestand noemt studenten, hoger onderwijs, hbo en wo net zo vaak als de tellingen: zonder een vraag naar een
    prognose of verwachting is het reserve, na het archief (ho_markers.prognosepoort)."""
    assert DATASET not in _treffers(term)


def test_de_poorten_lezen_ook_de_vraag_van_de_gebruiker():
    with ho_markers.beurtvraag(EVALVRAAG):
        assert ho_markers.prognosepoort("studenten universiteit utrecht")
    with ho_markers.beurtvraag("hoeveel mbo-studenten verwacht DUO bij ROC Mondriaan?"):
        assert ho_markers.mbo_poort("prognose studenten")
    assert not ho_markers.mbo_poort("prognose mbo en hbo") and not ho_markers.prognosepoort("inschrijvingen hbo")
    assert ho_markers.noemt_prognose("Referentieraming") and ho_markers.noemt_prognose("toekomstige studenten")


def test_de_treffer_draagt_de_beperking():
    with harnas.zonder_netwerk(), harnas.zonder_instellingsregister():
        uitkomst = envelop(search_catalog("prognose hbo"))
    [treffer] = [t for t in uitkomst["kandidaten"] if t["dataset_id"] == DATASET]
    assert treffer["beperking"] == sp.ETIKET


def test_het_bestand_valt_binnen_het_profiel_hbo_en_wo():
    record = catalog._ruw_record(DATASET)
    assert record is not None and scopeprofiel.in_scope(record) and record["onderwijstype"] == ["HO"]
    assert catalog.scope_blokkade(DATASET) is None
    assert DATASET in catalog.opvraagbare_ids("DUO")
    assert catalog.ophaaltool(f"duo:{DATASET}") == "get_duo_data"


def test_dataset_details_noemt_beperking_onderdrukking_licentie_en_definities():
    details = json.loads(dataset_details(f"duo:{DATASET}"))
    assert details["status"] == catalog.STATUS_OPVRAAGBAAR
    assert (details["beperking"], details["onderdrukking"], details["licentie"]) == (
        sp.NOOT, sp.ONDERDRUKKINGSREGEL, sp.LICENTIE,
    )  # fmt: skip
    assert set(details["_kolomdefinities"]) == set(sp.KOLOMMEN.values())
    assert details["_resources"][0]["index"] == 0


# --- laden en rekenen -------------------------------------------------------------------------------------------------


def test_get_duo_data_laadt_tellingen_en_prognoses_met_hun_aanduiding(prognoses):
    resultaat = json.loads(get_duo_data(f"duo:{DATASET}"))

    assert resultaat["data_key"] == KEY and resultaat["totaal_rijen"] == 66 and prognoses == [1]
    df = store.get(KEY)
    assert set(df["TELLING_OF_PROGNOSE"]) == {"Telling", "Prognose"}
    assert set(df.loc[df.JAAR <= 2025, "TELLING_OF_PROGNOSE"]) == {"Telling"}
    assert set(df.loc[df.JAAR >= 2026, "TELLING_OF_PROGNOSE"]) == {"Prognose"}
    blok = resultaat["prognose"]
    assert blok["noot"] == sp.NOOT and blok["licentie"] == sp.LICENTIE
    assert blok["onderdrukking"] == sp.ONDERDRUKKINGSREGEL
    assert (blok["teljaren"], blok["prognosejaren"]) == ("2018-2025", "2026-2039")
    assert blok["referentieraming"] == "RR2026" and blok["prognoseversie"] == "2026.1"
    assert sp.ETIKET in resultaat["catalogus_titel"]
    # Een tweede aanroep komt uit de store: het bestand (9 MB) wordt één keer geladen.
    json.loads(get_duo_data(DATASET, 0))
    assert prognoses == [1]
    assert duo.is_prognose(store.meta(KEY))


def test_een_andere_resource_dan_het_tabblad_per_instelling_wordt_geweigerd(prognoses):
    assert "data_key" not in get_duo_data(DATASET, 3)
    assert prognoses == []


def test_query_data_geeft_de_evalvraag_afgerond_met_de_noot(prognoses):
    get_duo_data(DATASET)
    resultaat = json.loads(
        query_data(KEY, filters={"INSTELLINGSCODE": "21PD", "JAAR": 2030}, columns=[
            "INSTELLINGSNAAM", "JAAR", "TELLING_OF_PROGNOSE", "INGESCHREVENEN_HO", "INSTROOM_HO",
        ])
    )  # fmt: skip
    [rij] = resultaat["rijen"]
    assert rij == {
        "INSTELLINGSNAAM": "Universiteit Utrecht",
        "JAAR": 2030,
        "TELLING_OF_PROGNOSE": "Prognose",
        "INGESCHREVENEN_HO": 34666,
        "INSTROOM_HO": 6099,
    }
    noten = json.dumps(resultaat, ensure_ascii=False)
    assert duo.PROGNOSE_NOOT in noten and sp.NOOT in noten


def test_een_onderdrukte_telling_is_geen_nul(prognoses):
    get_duo_data(DATASET)
    resultaat = json.loads(query_data(KEY, filters={"INSTELLINGSCODE": "00DV", "JAAR": 2024}))
    [rij] = resultaat["rijen"]
    assert rij["TWEEDEJAARS_HO"] is None and rij["INSTROOM_HO"] == 6


def test_de_csv_export_draagt_de_noot_en_rondt_af(prognoses):
    get_duo_data(DATASET)
    key = json.loads(query_data(KEY, filters={"INSTELLINGSCODE": "21PD", "JAAR": 2030}))["data_key"]
    regels = str(naar_csv(key)).splitlines()
    assert f"# {duo.PROGNOSE_NOOT}" in regels and f"# {sp.NOOT}" in regels
    assert "34666" in regels[-1] and "34666,231" not in regels[-1]


# --- bronregel, actualiteit en snippet --------------------------------------------------------------------------------


def test_de_bronregel_noemt_duo_peildatum_en_dat_het_een_prognose_is(prognoses):
    stap = ("get_duo_data", get_duo_data(DATASET))
    [regel] = bronnen_van([stap])
    assert regel.startswith("DUO · ")
    assert sp.ETIKET in regel and "Referentieramingen van OCW" in regel and "geen telling" in regel
    assert "peildatum 1 oktober 2025" in regel and "gepubliceerd 29-04-2026" in regel


def test_bron_titel_draagt_het_etiket():
    assert bron_titel(f"duo:{DATASET}").endswith(f", {sp.ETIKET}")
    assert sp.ETIKET not in bron_titel("studentprognoses-mbo-per-instelling")


def test_het_bronactualiteitsoverzicht_kent_het_bestand():
    bronactualiteit_overzicht.vergeet()
    datasets = {d["id"]: d for d in bronactualiteit_overzicht.LEZERS["duo"]()}
    rij = datasets[DATASET]
    assert rij["url"] == sp.INDEX and rij["frequentie"] == "Jaarlijks"
    assert rij["laatste_wijziging"] != bronactualiteit_overzicht.ONBEKEND
    assert "1 oktober 2025" in rij["laatste_periode"]


def test_de_snippet_laadt_het_bestand_met_de_lader_van_het_pakket(prognoses):
    get_duo_data(DATASET)
    code = str(generate("get_duo_data", {"dataset_id": DATASET, "resource": 0}))
    assert "from onderwijsbronnen.duo import studentenprognoses_ho" in code
    assert "df = studentenprognoses_ho.laad().dataframe()" in code
    assert "duo.load(" not in code


def test_de_bron_ping_meldt_een_nieuwe_editie(prognoses):
    uitkomst = bronping._studentenprognoses_ho()
    assert (uitkomst["bestand"], uitkomst["publicatiedatum"]) == (sp.BEKEND_BESTAND, sp.BEKENDE_PUBLICATIEDATUM)
    assert uitkomst["teljaren"] == list(sp.BEKENDE_TELJAREN) and uitkomst["prognoseversie"] == "2026.1"
    # Het fragment heeft 66 rijen; het hele tabblad 1.188.
    assert bronping._studentenprognoses_ho_bewijs({**uitkomst, "rijen": 1188}) is None
    assert "te weinig rijen" in str(bronping._studentenprognoses_ho_bewijs(uitkomst))
    nieuw = {**uitkomst, "rijen": 1200, "bestand": "studentenprognoses-2027.xlsx", "publicatiedatum": "28 april 2027"}
    melding = str(bronping._studentenprognoses_ho_bewijs(nieuw))
    assert "studentenprognoses-2027.xlsx" in melding and "28 april 2027" in melding
