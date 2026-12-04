"""dataset_details van een DUO-dataset blijft binnen het budget, ook met geladen bestanden (#1433).

Het kolomprofiel per geladen bestand (~1.500 tekens elk) viel bij het inkorten nooit weg. Met alle zes
bestanden van p02ho1ejrs geladen was het resultaat 15.116 tekens: de chat kapte het af op 12.000, en in de
MCP-envelop ging het vanaf vier bestanden al over de grens.
"""

import json
from unittest.mock import patch

import pandas as pd
import pytest

import mcp_server
from agent.loop import _truncate
from core.config import TOOL_RESULT_MAX_CHARS
from tools import catalog, store
from tools.catalog import _DETAILS_BUDGET, _bestandssleutels, _resource_kolommen, dataset_details
from tools.store import KeyMeta

_DATASETS = ("p02ho1ejrs", "p01hoinges", "p03hoinschr")


def _entry(dataset_id: str) -> dict:
    return next(e for e in catalog._rio_duo() if e.get("_ckan_id") == dataset_id)


def _laad(dataset_id: str, aantal: int | None = None) -> int:
    """Zet synthetische bestanden met de kolommen uit de catalogus in de store; geeft het aantal terug."""
    entry = _entry(dataset_id)
    kolommen = _resource_kolommen(entry)
    resources = (entry.get("_resources") or [])[:aantal]
    for index, resource in enumerate(resources):
        namen = next((kolommen[s] for s in _bestandssleutels(resource) if s in kolommen), ["A", "B"])
        df = pd.DataFrame(
            {
                naam: [2019 + j % 6 for j in range(40)] if n % 3 == 0 else [f"categorie {j % 8}" for j in range(40)]
                for n, naam in enumerate(namen)
            }
        )
        store.put(f"duo:{dataset_id}:{index}", df, KeyMeta(bron="duo", dataset=dataset_id, resource=index))
    return len(resources)


@pytest.mark.parametrize("dataset_id", _DATASETS)
def test_met_alle_bestanden_geladen_blijven_de_details_binnen_het_budget(dataset_id):
    assert _laad(dataset_id) >= 6

    tekst = dataset_details(dataset_id)

    assert len(tekst) <= _DETAILS_BUDGET
    details = json.loads(tekst)
    assert "kolomprofiel" not in details
    assert "kolomprofiel" in details["kolomdetail_weggelaten"]
    assert "get_duo_data" in details["kolomdetail_weggelaten"]


@pytest.mark.parametrize("dataset_id", _DATASETS)
def test_in_de_mcp_envelop_wordt_niets_afgekapt(dataset_id):
    _laad(dataset_id)

    envelop = mcp_server._envelop("dataset_details", {"dataset_id": dataset_id}, dataset_details(dataset_id))

    assert len(envelop) <= TOOL_RESULT_MAX_CHARS
    assert mcp_server.begrens(envelop, TOOL_RESULT_MAX_CHARS) == envelop
    assert "begin" not in json.loads(envelop)


def test_de_chat_kapt_details_met_zes_geladen_bestanden_niet_af():
    assert _laad("p02ho1ejrs") >= 6
    tekst = dataset_details("p02ho1ejrs")

    assert _truncate(tekst, TOOL_RESULT_MAX_CHARS, tool="dataset_details") == tekst


# Elke DUO-dataset in de catalogus, afgeleid uit de catalogus zelf: een nieuwe dataset valt er vanzelf onder.
_DUO_IDS = sorted(e["_ckan_id"] for e in catalog._rio_duo() if e.get("_ckan_id"))


@pytest.mark.parametrize("dataset_id", _DUO_IDS)
def test_elke_duo_dataset_met_alle_bestanden_geladen_past_in_chat_en_mcp(dataset_id):
    """Met elk bestand van de dataset geladen (een id zonder bestanden laadt niets) kapt de chat de details niet af,
    en past de MCP-envelop zonder inkorten."""
    _laad(dataset_id)

    tekst = dataset_details(dataset_id)
    envelop = mcp_server._envelop("dataset_details", {"dataset_id": dataset_id}, tekst)

    assert len(tekst) <= TOOL_RESULT_MAX_CHARS
    assert _truncate(tekst, TOOL_RESULT_MAX_CHARS, tool="dataset_details") == tekst
    assert len(envelop) <= TOOL_RESULT_MAX_CHARS
    assert mcp_server.begrens(envelop, TOOL_RESULT_MAX_CHARS) == envelop
    assert "begin" not in json.loads(envelop)


def test_de_lijst_van_duo_datasets_komt_uit_de_catalogus():
    assert len(_DUO_IDS) >= 17
    assert set(_DATASETS) <= set(_DUO_IDS)


def test_met_een_geladen_bestand_dat_past_blijft_het_kolomprofiel_staan():
    entry = {
        "leverancier": "DUO",
        "_ckan_id": "p01hoinges",
        "bron": "Ingeschrevenen ho",
        "_resources": [{"naam": "bestand", "id": "id-0"}],
        "_kolommen": {"STUDIEJAAR": [2021]},
    }
    store.put("duo:p01hoinges:0", pd.DataFrame({"STUDIEJAAR": [2021, 2025]}), KeyMeta(bron="duo", dataset="p01hoinges"))
    with (
        patch("tools.catalog._cbs", return_value=[]),
        patch("tools.catalog._rio_duo", return_value=[entry]),
        patch("tools.duo_meta.metadata", return_value={}),
        patch("tools.duo_meta.kolomdekking", return_value={}),
    ):
        details = json.loads(dataset_details("p01hoinges"))

    assert details["kolomprofiel"] == {"0": {"STUDIEJAAR": {"bereik": [2021, 2025]}}}
    assert details["_kolommen"] == {"STUDIEJAAR": [2021]}
    assert "kolomdetail_weggelaten" not in details


def test_kolomprofiel_valt_weg_voor_de_voorbeeldwaarden_en_kolomtypes():
    stappen = list(catalog._kleiner({"_kolommen": {"A": list(range(20))}, "kolomprofiel": {"0": {}}}))
    zonder = [z for _, z in stappen]

    eerste = zonder.index(("kolomprofiel",))
    assert all(z == () for z in zonder[:eerste])
    assert all("kolomprofiel" in z for z in zonder[eerste:])
    # Eerst valt alleen het kolomprofiel weg, pas daarna de voorbeeldwaarden.
    assert "_kolommen" in zonder[eerste + 1]
    # Zonder kolomprofiel houdt die stap de kortste voorbeeldlijsten.
    assert len(stappen[eerste][0]["_kolommen"]["A"]) == 3


def test_de_laatste_stap_laat_het_kolomprofiel_ook_weg():
    _, zonder = list(catalog._kleiner({}))[-1]

    assert {"kolomprofiel", "_kolommen", "_kolomtypes"} <= set(zonder)


def test_te_groot_kolomprofiel_valt_ook_bij_een_klein_record_weg():
    entry = {
        "leverancier": "DUO",
        "_ckan_id": "p02ho1ejrs",
        "bron": "Eerstejaars ho",
        "_resources": [{"naam": "bestand", "id": "id-0"}],
    }
    profiel = {
        str(i): {f"KOLOM_{k}": {"uniek": 8, "waarden": [f"w{j}" for j in range(8)]} for k in range(30)}
        for i in range(8)
    }
    with (
        patch("tools.catalog._cbs", return_value=[]),
        patch("tools.catalog._rio_duo", return_value=[entry]),
        patch("tools.duo_meta.metadata", return_value={}),
        patch("tools.duo_meta.kolomdekking", return_value={}),
        patch("tools.duo.geladen_profielen", return_value=profiel),
    ):
        tekst = dataset_details("p02ho1ejrs")

    assert len(json.dumps(profiel)) > _DETAILS_BUDGET
    assert len(tekst) <= _DETAILS_BUDGET
    assert "kolomprofiel" in json.loads(tekst)["kolomdetail_weggelaten"]
