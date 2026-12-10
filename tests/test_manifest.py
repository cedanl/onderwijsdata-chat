"""Manifest per antwoord en rapport (#345): herkomst, geen inhoud."""

from datetime import date
from unittest.mock import patch

import pandas as pd

from agent import manifest
from config import Config
from core.config import SEED, TEMPERATURE
from tools import herlaad, store

_VASTE_SLEUTELS = {"model", "model_naam", "sampling", "prompt_hash", "catalogus", "app", "data_as_of", "gemaakt_op"}


def test_provider_zonder_seed_staat_in_het_manifest():
    with patch("agent.manifest.get_supported_openai_params", return_value=["temperature", "max_tokens"]):
        m = manifest.bouw("openai/gpt-oss", [])
    assert m["sampling"] == {
        "seed": SEED,
        "seed_toegepast": False,
        "temperature": TEMPERATURE,
        "temperature_toegepast": True,
    }


def test_provider_met_seed_staat_in_het_manifest():
    with patch("agent.manifest.get_supported_openai_params", return_value=["temperature", "seed"]):
        m = manifest.bouw("anthropic/claude", [])
    assert m["sampling"]["seed_toegepast"] is True


def test_onbekende_ondersteuning_is_onbekend_niet_toegepast():
    """Bronuitval bij de capability-lookup is geen feit over het antwoord: None, geen gok."""
    with patch("agent.manifest.get_supported_openai_params", side_effect=RuntimeError("?")):
        m = manifest.bouw("x/y", [])
    assert m["sampling"]["seed_toegepast"] is None
    assert m["sampling"]["temperature_toegepast"] is None


def _bouw(keys, username=None):
    with patch("agent.manifest.get_supported_openai_params", return_value=[]):
        return manifest.bouw("m/x", keys, username=username)


def test_data_as_of_per_dataset_met_periodestatus_en_update():
    store.put(
        "cbs:fx",
        pd.DataFrame({"Perioden": ["2023SJ00", "2024SJ00"], "Periodestatus": ["Definitief", "Voorlopig"]}),
        store.KeyMeta(bron="cbs", dataset="fx", periodekolom="Perioden"),
    )
    with patch("agent.manifest.catalogus_laatste_update", return_value="2026-09-15"):
        m = _bouw(["cbs:fx"])
    [entry] = m["data_as_of"]
    assert entry["bron"] == "cbs" and entry["dataset"] == "fx"
    assert entry["laatste_update"] == "2026-09-15"
    assert entry["periodestatus"] == ["Definitief", "Voorlopig"]


def test_afgeleide_keys_tellen_als_een_dataset():
    store.put("duo:fx:1", pd.DataFrame({"AANTAL": [1]}), store.KeyMeta(bron="duo", dataset="fx", resource=1))
    store.derive("duo:fx:1", "duo:fx:1:abc", pd.DataFrame({"AANTAL": [1]}))
    m = _bouw(["duo:fx:1", "duo:fx:1:abc"])
    assert len(m["data_as_of"]) == 1


def test_herladen_op_reist_mee_voor_wie_het_geldt():
    """De vlag is per gebruiker (#788): het manifest van een ander noemt haar niet."""
    store.put("duo:fx:1", pd.DataFrame({"AANTAL": [1]}), store.KeyMeta(bron="duo", dataset="fx", resource=1))
    herlaad.markeer("alice", "duo:fx:1")
    assert _bouw(["duo:fx:1"], "alice")["data_as_of"][0]["herladen_op"] == f"{date.today():%d-%m-%Y}"
    assert "herladen_op" not in _bouw(["duo:fx:1"], "bob")["data_as_of"][0]


def test_onbekende_key_valt_stil_weg():
    m = _bouw(["bestaat:niet"])
    assert m["data_as_of"] == []


def test_manifest_draagt_alleen_herkomst_geen_inhoud(monkeypatch):
    """Vaste sleutels, geen vraag- of antwoordtekst en geen gebruikersvelden (privacy-criterium #345)."""
    monkeypatch.setattr(Config, "GIT_COMMIT", None)
    m = _bouw([])
    assert set(m) == _VASTE_SLEUTELS
    assert m["prompt_hash"] and len(m["prompt_hash"]) == 12
    assert m["catalogus"] and len(m["catalogus"]) == 12
    assert m["app"]


def test_manifest_noemt_de_buildcommit_kort_als_die_bekend_is(monkeypatch):
    """#1123: twee builds met dezelfde appversie zijn in een rapport anders niet uit elkaar te houden."""
    monkeypatch.setattr(Config, "GIT_COMMIT", "7d3488aa0da386a087f6363b3f2ffa40049f604b")
    assert _bouw([])["commit"] == "7d3488aa"


def test_manifest_zonder_buildcommit_heeft_geen_commit_sleutel(monkeypatch):
    """Geen "onbekend" in een rapport: zonder GIT_COMMIT blijft het manifest zoals het was."""
    monkeypatch.setattr(Config, "GIT_COMMIT", None)
    assert "commit" not in _bouw([])


def test_providerversie_komt_erbij_als_hij_afwijkt():
    with patch("agent.manifest.get_supported_openai_params", return_value=[]):
        met = manifest.bouw("anthropic/claude", [], model_versie="claude-4-6-20250929")
        zonder = manifest.bouw("anthropic/claude", [], model_versie="anthropic/claude")
    assert met["model_versie"] == "claude-4-6-20250929"
    assert "model_versie" not in zonder


def test_slotbericht_draagt_het_manifest():
    from agent.loop import LoopResult
    from agent.run import _slotbericht

    event = _slotbericht("Antwoord.", LoopResult(), [], False, [], manifest={"model": "m/x"})
    assert event["manifest"] == {"model": "m/x"}


def test_manifest_draagt_de_modelnaam_naast_het_id():
    """De gebruikersnaam voor de Verantwoording (BEV-10); het id blijft voor herhaalbaarheid."""
    with patch("agent.manifest.get_supported_openai_params", return_value=[]):
        bekend = manifest.bouw("azure_ai/claude-sonnet-5-5", [])
        onbekend = manifest.bouw("azure_ai/nieuw-model", [])
    assert (bekend["model"], bekend["model_naam"]) == ("azure_ai/claude-sonnet-5-5", "Claude Sonnet 5.5")
    assert (onbekend["model"], onbekend["model_naam"]) == ("azure_ai/nieuw-model", "nieuw-model")


def test_data_as_of_koppelt_elke_md5_aan_zijn_eigen_duo_bestand():
    """Twee bestanden van één DUO-dataset: per md5 het bestand, zodat een bronregel alleen haar eigen md5 noemt."""
    df = pd.DataFrame({"AANTAL": [1]})
    store.put("duo:p01hoinges:1", df, store.KeyMeta(bron="duo", dataset="p01hoinges", resource=1, bronhash="a" * 32))
    store.put("duo:p01hoinges:3", df, store.KeyMeta(bron="duo", dataset="p01hoinges", resource=3, bronhash="b" * 32))
    titels = {1: "Ingeschrevenen hbo", 3: "Ingeschrevenen hbo inclusief opleidingsvorm"}
    with patch("agent.manifest.resource_titel", lambda _id, r: titels.get(r)):
        m = _bouw(["duo:p01hoinges:3", "duo:p01hoinges:1"])
    [entry] = m["data_as_of"]
    # De lijst blijft, voor wie hem al las.
    assert entry["bronhash"] == ["a" * 32, "b" * 32]
    assert entry["bronbestanden"] == [
        {"md5": "a" * 32, "resource": 1, "bestand": "Ingeschrevenen hbo"},
        {"md5": "b" * 32, "resource": 3, "bestand": "Ingeschrevenen hbo inclusief opleidingsvorm"},
    ]


def test_bronbestanden_noemen_per_bestand_zijn_versie():
    """Elk DUO-bestand heeft zijn eigen versie; de dataversie noemt per md5 het bestand en die versie (#1492)."""
    df = pd.DataFrame({"AANTAL": [1]})
    oud = store.KeyMeta(
        bron="duo", dataset="p01hoinges", resource=1, bronhash="a" * 32, peilmoment="versie van 08-04-2026"
    )
    nieuw = store.KeyMeta(
        bron="duo", dataset="p01hoinges", resource=3, bronhash="b" * 32, peilmoment="versie van 10-07-2026"
    )
    store.put("duo:p01hoinges:1", df, oud)
    store.put("duo:p01hoinges:3", df, nieuw)
    with patch("agent.manifest.resource_titel", lambda _id, r: f"bestand {r}"):
        [entry] = _bouw(["duo:p01hoinges:1", "duo:p01hoinges:3"])["data_as_of"]
    assert [(b["md5"], b["versie"]) for b in entry["bronbestanden"]] == [
        ("a" * 32, "versie van 08-04-2026"),
        ("b" * 32, "versie van 10-07-2026"),
    ]


def test_bronbestanden_alleen_bij_duo():
    """Een sha256 van een andere bron (SKDB) is geen md5 van een DUO-bestand."""
    store.put("skdb:x", pd.DataFrame({"A": [1]}), store.KeyMeta(bron="skdb", dataset="skdb", bronhash="c" * 64))
    [entry] = _bouw(["skdb:x"])["data_as_of"]
    assert "bronbestanden" not in entry
