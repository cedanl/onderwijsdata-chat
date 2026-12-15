"""De schets van een aparte runner voor run_analysis (docs/schetsen/runner, docs/sandbox-isolatie.md; #1704).

Alleen een voorbeeld, maar de afscherming moet erin staan zoals het ontwerp zegt, en niets in CI, Helm, de
productie-image of Renovate mag de schets oppikken.
"""

import json
import re
from pathlib import Path

import pytest
import yaml

from core.config import get_all_api_key_env_vars

ROOT = Path(__file__).resolve().parents[1]
SCHETS = ROOT / "docs" / "schetsen" / "runner"


@pytest.fixture(scope="module")
def compose() -> dict:
    return yaml.safe_load((SCHETS / "compose.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def runner(compose) -> dict:
    return compose["services"]["runner"]


def test_de_runner_heeft_geen_netwerk_en_geen_rechten(runner):
    assert runner["network_mode"] == "none"
    assert runner["read_only"] is True
    assert runner["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in runner["security_opt"]
    assert not str(runner["user"]).startswith("0")


def test_de_runner_heeft_grenzen_voor_geheugen_cpu_en_processen(runner):
    for sleutel in ("mem_limit", "memswap_limit", "cpus", "pids_limit"):
        assert runner.get(sleutel), sleutel
    assert runner["mem_limit"] == runner["memswap_limit"]  # geen swap bovenop de grens


def test_de_runner_krijgt_geen_geheimen(runner):
    geheimen = {*get_all_api_key_env_vars(), "CHAT_SECRET", "POSTGRES_URI", "MCP_API_KEYS", "METRICS_TOKEN"}
    omgeving = runner.get("environment") or {}
    assert not geheimen & set(omgeving)
    assert "env_file" not in runner and "secrets" not in runner


def test_app_en_runner_delen_alleen_het_socketvolume(compose, runner):
    app = compose["services"]["app"]
    assert runner["volumes"] == ["runner-socket:/run/runner"]
    assert "runner-socket:/run/runner" in app["volumes"]
    assert "runner-socket" in compose["volumes"]
    assert all(t.startswith("/tmp:") and "noexec" in t for t in runner["tmpfs"])


def test_de_dockerfile_installeert_alleen_pandas_numpy_en_plotly_en_draait_niet_als_root():
    dockerfile = (SCHETS / "Dockerfile").read_text(encoding="utf-8")
    [installatie] = re.findall(r"pip install --no-cache-dir ([^\\\n]+)", dockerfile)
    assert sorted(p.split("==")[0] for p in installatie.split()) == ["numpy", "pandas", "plotly"]
    assert re.search(r"^USER runner$", dockerfile, re.MULTILINE)
    assert "COPY tools/sandbox_kind.py" in dockerfile


def test_niets_pikt_de_schets_op():
    for pad in (ROOT / "Dockerfile", ROOT / ".gitlab-ci.yml"):
        assert "docs/schetsen" not in pad.read_text(encoding="utf-8"), pad.name
    assert not any("schetsen" in p.read_text(encoding="utf-8") for p in (ROOT / "charts").rglob("*.yaml"))
    regels = json.loads((ROOT / "renovate.json").read_text(encoding="utf-8"))["packageRules"]
    assert any(r.get("matchFileNames") == ["docs/schetsen/**"] and r.get("enabled") is False for r in regels)
