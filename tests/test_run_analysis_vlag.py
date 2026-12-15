"""RUN_ANALYSIS_ENABLED (#1704): run_analysis uit te zetten, met toolset, prompt en tool in één lijn.

Met de vlag uit krijgt het model de tool niet (`tools.SCHEMAS`), noemt de systeemprompt haar niet, en weigert een
aanroep (ook een rapportfiguur of een oude stap) zonder kindproces. Met de vlag aan blijft alles gelijk, ook de prompt
en haar hash. De toolset en de prompt leggen de vlag vast bij het starten: die stand toetst een eigen proces.
"""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
from prometheus_client import REGISTRY

import prompts
import tools
from agent import manifest, report_figuren
from core import config
from tools import analysis, sandbox, store
from tools.schemas import TOOL_RUN_ANALYSIS, TOOL_SCHEMAS

ROOT = Path(__file__).resolve().parents[1]
_SYSTEM_MD = ROOT / "prompts" / "system.md"


def _namen(schemas) -> set[str]:
    return {s["function"]["name"] for s in schemas}


def _proces(code: str, waarde: str) -> subprocess.CompletedProcess:
    omgeving = {**os.environ, "RUN_ANALYSIS_ENABLED": waarde}
    return subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=omgeving, capture_output=True, text=True, timeout=180
    )


@pytest.fixture
def uit(monkeypatch):
    """De vlag uit, bij aanroep gelezen (`config.run_analysis_toegestaan`); een kindproces zou een fout zijn."""
    monkeypatch.setattr(config, "RUN_ANALYSIS_ENABLED", False)

    def geen_sandbox(*_args, **_kwargs):
        raise AssertionError("met de vlag uit start er geen kindproces")

    monkeypatch.setattr(sandbox, "voer_uit", geen_sandbox)


# --- vlag aan: gedrag ongewijzigd ---


def test_standaard_staat_run_analysis_aan():
    assert config.RUN_ANALYSIS_ENABLED is True
    assert config.run_analysis_toegestaan() is True


def test_met_de_vlag_aan_is_de_toolset_de_volledige_lijst():
    assert tools.SCHEMAS is TOOL_SCHEMAS
    assert TOOL_RUN_ANALYSIS in _namen(tools.SCHEMAS)


def test_met_de_vlag_aan_is_de_prompt_system_md_en_blijft_de_hash_gelijk():
    tekst = _SYSTEM_MD.read_text()
    assert tekst.replace("{ZOEKLIMIET}", str(config.SEARCH_CATALOG_LIMIT)) == prompts.SYSTEM_PROMPT
    assert "run_analysis" in prompts.SYSTEM_PROMPT
    assert manifest.prompt_hash() == hashlib.sha256(_SYSTEM_MD.read_bytes()).hexdigest()[:12]


def test_met_de_vlag_aan_draait_de_tool_gewoon():
    store.put("test:vlag", pd.DataFrame({"N": [1, 2]}), store.KeyMeta(bron="test", dataset="vlag", volledig=True))
    resultaat, _ = tools.dispatch(TOOL_RUN_ANALYSIS, {"code": "result = int(df['N'].sum())", "data_key": "test:vlag"})
    assert analysis.UITGESCHAKELD not in resultaat
    assert json.loads(resultaat)["resultaat"] == 3


# --- vlag uit: prompt en toolset zonder de tool ---


def test_de_prompt_zonder_run_analysis_noemt_de_tool_niet():
    tekst = prompts.systeemprompt(met_run_analysis=False)
    assert "run_analysis" not in tekst
    assert "store_get" not in tekst  # de uitleg bij het script gaat mee weg
    assert "`query_data`" in tekst and "`compute_kpi`" in tekst


def test_elke_vervanging_in_de_prompt_vindt_haar_passage():
    """Verandert system.md, dan valt een vervanging stil weg; deze test ziet dat eerder dan het model."""
    tekst = prompts.systeemprompt(met_run_analysis=True)
    for oud, _nieuw in prompts._ZONDER_RUN_ANALYSIS:
        assert oud in tekst, oud[:80]


def test_de_vervangingen_dekken_elke_vermelding_zonder_regels_weg_te_gooien():
    """De terugval (een regel met run_analysis valt weg) is voor noodgevallen: elke vermelding heeft een vervanging."""
    tekst = prompts.systeemprompt(met_run_analysis=True)
    for oud, nieuw in prompts._ZONDER_RUN_ANALYSIS:
        tekst = tekst.replace(oud, nieuw)
    assert "run_analysis" not in tekst


def test_de_toolset_zonder_run_analysis_verwijst_er_nergens_meer_naar():
    zonder = tools.zonder_run_analysis(TOOL_SCHEMAS)
    assert _namen(zonder) == _namen(TOOL_SCHEMAS) - {TOOL_RUN_ANALYSIS}
    assert "run_analysis" not in json.dumps(zonder, ensure_ascii=False)
    for oud, _nieuw in tools._VERWIJZINGEN_RUN_ANALYSIS:
        assert any(oud in s["function"]["description"] for s in TOOL_SCHEMAS), oud
    # De volledige lijst blijft ongemoeid (argumenten, metatekst, report gebruiken haar).
    assert TOOL_RUN_ANALYSIS in _namen(TOOL_SCHEMAS)


# --- vlag uit: de tool weigert zonder kindproces ---


def _sandboxruns(uitkomst: str) -> float:
    return REGISTRY.get_sample_value("edudata_sandbox_runs_total", {"outcome": uitkomst}) or 0.0


def test_een_aanroep_met_de_vlag_uit_weigert_zonder_kindproces(uit):
    voor = _sandboxruns("weigering")
    resultaat, figuur = tools.dispatch(TOOL_RUN_ANALYSIS, {"code": "result = 1"})
    assert resultaat == analysis.UITGESCHAKELD
    assert figuur is None
    assert "staat in deze omgeving uit" in resultaat
    assert _sandboxruns("weigering") == voor + 1


def test_een_rapportfiguur_van_een_script_valt_met_de_vlag_uit_netjes_weg(uit):
    stap = {
        "id": "script",
        "tool": TOOL_RUN_ANALYSIS,
        "arguments": {"code": "figure = px.bar(df, y='N')", "data_key": "test:vlag"},
        "titel": "Script",
        "keys": ["test:vlag"],
    }
    vast = asyncio.run(report_figuren.maak_figuren({"figuurstappen": [stap]}, ("script",)))
    assert vast.figuren == () and vast.mislukt == 1


# --- de vlag bij het starten: een eigen proces ---


@pytest.mark.parametrize(("waarde", "verwacht"), [("false", False), ("0", False), ("OFF", False), ("true", True)])
def test_de_vlag_leest_de_gangbare_waarden(waarde, verwacht):
    uitkomst = _proces("from core import config; print(config.run_analysis_toegestaan())", waarde)
    assert uitkomst.returncode == 0, uitkomst.stderr[-2000:]
    assert uitkomst.stdout.strip() == str(verwacht)


def test_met_de_vlag_uit_ziet_het_model_de_tool_nergens():
    """Toolset, systeemprompt (ook met profiel), rapporttools en metatekst: zonder run_analysis en zonder KeyError."""
    code = """
import importlib, json
import prompts, tools
from agent import metatekst, models, report
run = importlib.import_module("agent.run")  # `agent.run` is ook een functie in agent/__init__.py
from tools.schemas import TOOL_SCHEMAS
namen = [s["function"]["name"] for s in tools.SCHEMAS]
assert "run_analysis" not in namen, namen
assert run.SCHEMAS is tools.SCHEMAS
assert "run_analysis" not in json.dumps(tools.SCHEMAS, ensure_ascii=False)
assert "run_analysis" in [s["function"]["name"] for s in TOOL_SCHEMAS]
assert "run_analysis" not in prompts.SYSTEM_PROMPT
systeem = models.build_system({"functie": "Beleidsmedewerker", "instelling": "Hogeschool Utrecht"}, "beurt")
assert "run_analysis" not in json.dumps(systeem, ensure_ascii=False)
assert sorted(s["function"]["name"] for s in report._REPORT_TOOLS) == ["compute_kpi", "query_data"]
assert metatekst.metatekst("Ik heb `run_analysis` gebruikt.") is not None
uit = tools.dispatch("run_analysis", {"code": "result = 1"})
assert uit == (tools.analysis.UITGESCHAKELD, None), uit
print("ok")
"""
    uitkomst = _proces(code, "false")
    assert uitkomst.returncode == 0, uitkomst.stderr[-3000:]
    assert uitkomst.stdout.strip().endswith("ok")
