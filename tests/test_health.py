import importlib

import pytest

from tests.lokaal import LokaleTestClient


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("CHAT_USERS", raising=False)
    monkeypatch.delenv("CHAT_SECRET", raising=False)
    # Reload auth first (reads env at module level), then server (imports from auth)
    from core import auth

    importlib.reload(auth)
    import server

    importlib.reload(server)
    return LokaleTestClient(server.app)


def test_health_returns_200(client):
    resp = client.get("/health")
    assert resp.status_code == 200


def test_health_returns_status_ok(client):
    resp = client.get("/health")
    data = resp.json()
    assert data["status"] == "ok"


def test_version_returns_200(client):
    resp = client.get("/version")
    assert resp.status_code == 200


def test_api_version_geeft_json_en_geen_spa(client):
    """#405: /api/version viel terug op de SPA-HTML."""
    resp = client.get("/api/version")
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.json()["version"] == client.get("/version").json()["version"]


def test_version_returns_version_string(client):
    resp = client.get("/version")
    data = resp.json()
    assert "version" in data
    assert isinstance(data["version"], str)
    assert len(data["version"].split(".")) >= 2


def test_version_volgt_de_release_uit_het_chart(client, monkeypatch):
    # Het image wordt op main gebouwd, dus pyproject.toml wist niet welke release er draait.
    from config import Config

    monkeypatch.setattr(Config, "APP_VERSION", "2.1.0")
    assert client.get("/version").json()["version"] == "2.1.0"
    assert client.get("/api/version").json()["version"] == "2.1.0"


def test_version_zonder_chart_is_een_ontwikkelversie_en_geen_release(client, monkeypatch):
    """#1105: een lokale build zonder APP_VERSION heette gewoon de release uit pyproject.toml, net als playground."""
    import tomllib
    from pathlib import Path

    from config import Config

    monkeypatch.setattr(Config, "APP_VERSION", None)
    release = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text())["project"]["version"]
    versie = client.get("/version").json()["version"]
    assert versie != release
    assert versie.startswith(f"{release}+dev")
    assert client.get("/api/version").json()["version"] == versie


def test_version_met_chart_blijft_de_releasetag_zonder_dev(client, monkeypatch):
    """De contracten blijven: version = chartversie = tag, commit kort; het ontwikkellabel raakt ze niet."""
    from config import Config

    monkeypatch.setattr(Config, "APP_VERSION", "2.8.0")
    monkeypatch.setattr(Config, "GIT_COMMIT", "7d3488aa0da386a087f6363b3f2ffa40049f604b")
    data = client.get("/version").json()
    assert data["version"] == "2.8.0"
    assert data["commit"] == "7d3488aa"


def test_version_noemt_de_commit_uit_het_image(client, monkeypatch):
    # #231: zonder commit was niet vast te stellen welke code een omgeving draait.
    from config import Config

    monkeypatch.setattr(Config, "GIT_COMMIT", "021632f")
    assert client.get("/version").json()["commit"] == "021632f"


def test_version_zonder_build_arg_zegt_onbekend(client, monkeypatch):
    from config import Config

    monkeypatch.setattr(Config, "GIT_COMMIT", None)
    assert client.get("/version").json()["commit"] == "onbekend"


def test_version_noemt_de_meegebouwde_catalogusrevisies(client):
    # #361: playground liep een CBS-catalogus-commit achter, en /version liet dat niet zien.
    catalogus = client.get("/version").json()["catalogus"]
    assert [p["pakket"] for p in catalogus] == ["onderwijsbronnen"]
    assert all(p["versie"] for p in catalogus)
    assert catalogus[0]["manifest"]["catalogusrevisie"] and catalogus[0]["manifest"]["aantal"] > 0


def test_version_noemt_per_pakket_de_commit_waaruit_het_pakket_komt(client, monkeypatch):
    # #888: de pakketten zijn workspace-leden (#885); hun versie leeft in de commit van de chat-repo waaruit het image
    # is gebouwd. Volledig, zodat er een installatieregel van te maken is; `commit` bovenaan blijft de korte vorm.
    from config import Config

    commit = "7d3488aa0da386a087f6363b3f2ffa40049f604b"
    monkeypatch.setattr(Config, "GIT_COMMIT", commit)
    data = client.get("/version").json()
    assert [p["commit"] for p in data["catalogus"]] == [commit]
    assert data["commit"] == "7d3488aa"


def test_version_zonder_build_arg_noemt_geen_commit_per_pakket(client, monkeypatch):
    from config import Config

    monkeypatch.setattr(Config, "GIT_COMMIT", None)
    assert [p["commit"] for p in client.get("/version").json()["catalogus"]] == [None]


def test_catalogusversie_zonder_package_geeft_geen_fout():
    from core.catalogusversie import _pakket

    assert _pakket("bestaat-niet-xyz", "7d3488aa") == {"pakket": "bestaat-niet-xyz", "versie": None, "commit": None}


def test_version_noemt_de_dataversie_van_uwv_en_roa(client):
    # CH-46 (#471): CBS, DUO en RIO stonden via de catalogus in /version, UWV en ROA niet. Sinds #1291 staan de
    # CBS-vacaturetabellen ervoor, en is UWV als archief gemarkeerd.
    resp = client.get("/version")
    arbeidsmarkt = resp.json()["arbeidsmarkt"]
    assert [(b["bron"], b["dataset"]) for b in arbeidsmarkt] == [
        ("CBS", "83599NED"),
        ("CBS", "85081NED"),
        ("ROA", "ais2030"),
        ("UWV", "uwv-open-match-data"),
    ]
    vacatures, ontstaan, roa, uwv = arbeidsmarkt
    assert "2023-05-16" in uwv["periode"]  # einde van de bevroren snapshotreeks
    assert uwv["archief"] is True
    assert (vacatures["archief"], ontstaan["archief"], roa["archief"]) == (False, False, False)
    # Letterlijk uit het ROA-record van de gepinde catalogus (riodata 0.5.0, nu onderwijsbronnen).
    assert roa["periode"] == (
        "Edities 2025 en 2026 (2026 is de nieuwste; DataverseNL-release 2026-09-18). Prognoses tot 2030."
    )
    # De editie en het SIS-jaar van het bestand dat de app laadt, voor het venster Databronnen (#1091).
    assert (roa["editie"], roa["sis"]) == ("2026", "SIS 2025")
    assert client.get("/api/version").json()["arbeidsmarkt"] == arbeidsmarkt


def test_version_noemt_de_laatste_periode_van_de_cbs_vacaturetabellen_zoals_bronactualiteit(client):
    # #1291: de laatste periode van 83599NED en 85081NED komt uit de vastgelegde catalogus, met dezelfde regel als
    # /api/bronactualiteit; geen tweede bron van waarheid.
    from onderwijsbronnen.cbs import catalog_records

    from core.bronactualiteit_overzicht import cbs_laatste_periode

    records = {r["dataset_id"].split(":", 1)[-1]: r for r in catalog_records()}
    cbs = {b["dataset"]: b for b in client.get("/version").json()["arbeidsmarkt"] if b["bron"] == "CBS"}

    assert cbs["83599NED"]["periode"] == cbs_laatste_periode(records["83599NED"]) == "2026 3e kwartaal"
    assert cbs["85081NED"]["periode"] == cbs_laatste_periode(records["85081NED"]) == "2025"


def test_version_arbeidsmarkt_volgt_de_vacaturetools_van_de_catalogus():
    # #1291: elke CBS-tabel met een eigen arbeidsmarkttool in tools/catalog.py staat in /version, en omgekeerd; een nieuwe
    # vacaturebron kan dus niet ontbreken.
    import re

    from core.catalogusversie import arbeidsmarktversie
    from tools import catalog

    cbs_tools = {dataset for dataset in catalog._EIGEN_TOOL if re.fullmatch(r"\d+NED", dataset)}
    in_version = {b["dataset"] for b in arbeidsmarktversie() if b["bron"] == "CBS"}

    assert cbs_tools == {"83599NED", "85081NED"}
    assert in_version == cbs_tools


def test_version_laat_versie_commit_en_catalogus_ongemoeid(client):
    data = client.get("/version").json()
    assert set(data) == {"version", "commit", "catalogus", "catalogus_digest", "arbeidsmarkt", "mcp"}
    assert [p["pakket"] for p in data["catalogus"]] == ["onderwijsbronnen"]


# ── #1029: het catalogus-ID uit het manifest is tegen /version te controleren ──


def test_version_noemt_de_digest_uit_het_manifest(client):
    import re
    from unittest.mock import patch

    from agent import manifest
    from tools.catalog import catalogus_digest

    manifest._catalogus.cache_clear()
    with patch("agent.manifest.get_supported_openai_params", return_value=[]):
        uit_manifest = manifest.bouw("m/x", [])["catalogus"]
    digest = client.get("/version").json()["catalogus_digest"]
    assert re.fullmatch(r"[0-9a-f]{12}", digest)
    assert digest == catalogus_digest() == uit_manifest
    assert client.get("/api/version").json()["catalogus_digest"] == digest


def test_version_volgt_de_digest_van_een_andere_bronvlag(client, monkeypatch):
    # Met SKDB, WOPI of financiën aan laadt het proces een andere catalogus; /version noemt dan die digest.
    from tools import catalog

    monkeypatch.setattr(catalog, "catalogus_digest", lambda: "0123456789ab")
    assert client.get("/version").json()["catalogus_digest"] == "0123456789ab"


def test_version_zonder_catalogus_geeft_null_en_geen_500(client, monkeypatch):
    from tools import catalog

    def kapot():
        raise RuntimeError("catalogus laadt niet")

    monkeypatch.setattr(catalog, "catalogus_digest", kapot)
    resp = client.get("/version")
    assert resp.status_code == 200
    assert resp.json()["catalogus_digest"] is None
    assert [p["pakket"] for p in resp.json()["catalogus"]] == ["onderwijsbronnen"]


def test_version_downloadt_geen_arbeidsmarktdata(client, monkeypatch):
    # De app laadt UWV en ROA pas bij het eerste gebruik; een probe op /version mag dat niet starten.
    import httpx

    from core.catalogusversie import arbeidsmarktversie
    from data import arbeidsmarkt

    def geen_download(*args, **kwargs):
        raise AssertionError("/version mag geen data downloaden")

    monkeypatch.setattr(arbeidsmarkt, "_uwv", geen_download)
    monkeypatch.setattr(arbeidsmarkt, "_roa", geen_download)
    monkeypatch.setattr(httpx, "get", geen_download)
    arbeidsmarktversie.cache_clear()
    try:
        resp = client.get("/version")
    finally:
        arbeidsmarktversie.cache_clear()
    assert resp.status_code == 200
    assert [b["bron"] for b in resp.json()["arbeidsmarkt"]] == ["CBS", "CBS", "ROA", "UWV"]
    assert all(b["periode"] for b in resp.json()["arbeidsmarkt"])


def test_arbeidsmarktbron_zonder_record_geeft_geen_periode():
    from core.catalogusversie import _arbeidsmarktbron

    records = [{"_roa_id": "ais2028", "periode": "Editie 2024"}]
    assert _arbeidsmarktbron("ROA", "ais2030", records, "_roa_id") == {
        "bron": "ROA",
        "dataset": "ais2030",
        "periode": None,
    }
    assert _arbeidsmarktbron("UWV", "uwv-open-match-data", [], "_ckan_id")["periode"] is None


def test_arbeidsmarktbron_neemt_de_periode_letterlijk_over():
    from core.catalogusversie import _arbeidsmarktbron

    records = [{"_roa_id": "ais2028", "periode": "Editie 2024"}, {"_roa_id": "ais2030", "periode": "Editie 2025"}]
    assert _arbeidsmarktbron("ROA", "ais2030", records, "_roa_id")["periode"] == "Editie 2025"


def test_version_zonder_arbeidsmarktrecord_geeft_200(client, monkeypatch):
    from onderwijsbronnen import roa

    from core.catalogusversie import arbeidsmarktversie

    monkeypatch.setattr(roa, "catalog", list)
    arbeidsmarktversie.cache_clear()
    try:
        resp = client.get("/version")
    finally:
        arbeidsmarktversie.cache_clear()
    assert resp.status_code == 200
    roa_versie = next(b for b in resp.json()["arbeidsmarkt"] if b["bron"] == "ROA")
    assert roa_versie == {
        "bron": "ROA",
        "dataset": "ais2030",
        "periode": None,
        "archief": False,
        "editie": None,
        "sis": None,
    }


async def _gezond() -> bool:
    return True


async def _kapot() -> bool:
    return False


@pytest.mark.parametrize(
    ("check", "naam"), [("check_database_connection", "database"), ("check_llm_configuration", "llm")]
)
def test_ready_meldt_falende_check_als_503(client, monkeypatch, check, naam):
    """#482: de probe kijkt naar de statuscode; /ready gaf 200 met een JSON-array."""
    import health

    monkeypatch.setattr(health, "check_database_connection", _gezond)
    monkeypatch.setattr(health, "check_llm_configuration", _gezond)
    monkeypatch.setattr(health, check, _kapot)
    resp = client.get("/ready")
    assert resp.status_code == 503
    assert resp.headers["content-type"].startswith("application/json")
    data = resp.json()
    assert isinstance(data, dict)
    assert data["status"] == "not_ready"
    assert data["checks"][naam] is False


def test_ready_geeft_200_als_alles_werkt(client, monkeypatch):
    import health

    monkeypatch.setattr(health, "check_database_connection", _gezond)
    monkeypatch.setattr(health, "check_llm_configuration", _gezond)
    resp = client.get("/ready")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, dict)
    assert data["status"] == "ready"
    assert data["checks"] == {"database": True, "llm": True}


def test_info_onthult_geen_databasetype_of_omgeving(client):
    """#518 (S18): /info is zonder token bereikbaar; databasetype en omgevingslabel
    helpen een aanvaller en horen er niet in."""
    data = client.get("/info").json()
    assert "database_type" not in data
    assert "environment" not in data
    assert data["name"] == "openEDUdata+"


def test_debug_logniveau_geeft_een_waarschuwing_bij_opstarten(monkeypatch, caplog):
    """#516 (S19): op DEBUG komt gesprekstekst in het log; dat mag niet stil gebeuren."""
    import server
    from config import Config

    monkeypatch.setattr(Config, "LOG_LEVEL", "DEBUG")
    with caplog.at_level("WARNING"):
        import asyncio

        asyncio.run(server.on_startup())
    assert "LOG_LEVEL=DEBUG" in caplog.text


def test_info_logniveau_geeft_geen_waarschuwing(monkeypatch, caplog):
    import server
    from config import Config

    monkeypatch.setattr(Config, "LOG_LEVEL", "INFO")
    with caplog.at_level("WARNING"):
        import asyncio

        asyncio.run(server.on_startup())
    assert "LOG_LEVEL=DEBUG" not in caplog.text


# ── #675: /ready wordt de readiness-probe ──


@pytest.mark.parametrize("sleutel", ["WILLMA_API_KEY", "AZURE_AI_API_KEY", "ANTHROPIC_API_KEY"])
def test_llm_check_kent_elke_providersleutel(monkeypatch, sleutel):
    import asyncio

    import health
    from core.config import get_all_api_key_env_vars

    for naam in get_all_api_key_env_vars():
        monkeypatch.delenv(naam, raising=False)
    assert asyncio.run(health.check_llm_configuration()) is False
    monkeypatch.setenv(sleutel, "sleutel")
    assert asyncio.run(health.check_llm_configuration()) is True


# ── #815: /ready en de chat delen één sleutelcheck, met de uitzondering voor Ollama ──


def test_ready_is_voor_het_llm_deel_groen_met_ollama_zonder_sleutels(client, monkeypatch):
    import health
    from core.config import get_all_api_key_env_vars

    for naam in get_all_api_key_env_vars():
        monkeypatch.delenv(naam, raising=False)
    monkeypatch.setattr(health, "MODEL", "ollama/mistral")
    assert client.get("/ready").json()["checks"]["llm"] is True


@pytest.mark.parametrize(
    ("model", "sleutel", "verwacht"),
    [
        ("ollama/mistral", None, True),
        ("ollama_chat/llama3", None, True),
        ("anthropic/claude-sonnet-4-6", None, False),
        ("anthropic/claude-sonnet-4-6", "ANTHROPIC_API_KEY", True),
        ("openai/openai/gpt-oss-120b", "WILLMA_API_KEY", True),
    ],
)
def test_llm_sleutel_aanwezig(monkeypatch, model, sleutel, verwacht):
    from core.config import get_all_api_key_env_vars, llm_sleutel_aanwezig

    for naam in get_all_api_key_env_vars():
        monkeypatch.delenv(naam, raising=False)
    if sleutel:
        monkeypatch.setenv(sleutel, "sleutel")
    assert llm_sleutel_aanwezig(model) is verwacht
