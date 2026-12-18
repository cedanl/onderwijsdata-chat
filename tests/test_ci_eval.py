"""De CI-job `eval:bronwaarheid` heeft harde grenzen (#1725).

De run van 2026-12-18 hing na test 90 zonder uitvoer en werd met de hand geannuleerd. Een geannuleerde job uploadt geen
artifacts, ook niet met `artifacts: when: always`, dus `eval_results/` ging verloren. Nu stopt een waakhond buiten Node
(`timeout -s INT -k 60`) Playwright, zodat de job faalt en zijn artifacts houdt. De grenzen liggen in elkaar:
`globalTimeout` in `playwright.eval.config.js` < de waakhond < `timeout:` van de job.

De scriptregel draait hier offline in `sh`, met een nep-`npx` op het PATH: een hang faalt binnen de grens, en `EVAL_GREP`
komt als één argument achter `-g` mee.
"""

import json
import os
import re
import subprocess
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
CI = yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8"))
JOB = CI["eval:bronwaarheid"]
CONFIG = (ROOT / "playwright.eval.config.js").read_text(encoding="utf-8")
WAAKHOND = re.compile(r'^timeout -s INT -k (\d+) "\$\{EVAL_WATCHDOG_S:-(\d+)\}" npx playwright test ')


def _regel() -> str:
    """De scriptregel van de job die Playwright start."""
    (regel,) = [r for r in JOB["script"] if "playwright test" in r]
    return regel


def _seconden(duur: str) -> int:
    """Een GitLab-duur als "3h", "2h 30m" of "90 minutes" in seconden."""
    eenheden = {"h": 3600, "hour": 3600, "hours": 3600, "m": 60, "min": 60, "minutes": 60, "s": 1, "seconds": 1}
    delen = re.findall(r"(\d+)\s*([a-z]+)", duur)
    assert delen, duur
    return sum(int(n) * eenheden[e] for n, e in delen)


def test_de_job_start_playwright_onder_een_waakhond_met_een_job_timeout_erboven():
    m = WAAKHOND.match(_regel())
    assert m, f"geen waakhond voor Playwright in eval:bronwaarheid: {_regel()!r}"
    nawacht, waakhond = int(m.group(1)), int(m.group(2))
    assert nawacht == 60
    assert "timeout" in JOB, "eval:bronwaarheid heeft geen timeout: (projectstandaard, pod-deadline 4 h)"
    assert _seconden(JOB["timeout"]) > waakhond + nawacht, "de job-timeout moet boven de waakhond liggen"
    globaal = re.search(r"globalTimeout:\s*([\d_]+)", CONFIG)
    assert globaal, "playwright.eval.config.js heeft geen globalTimeout"
    assert int(globaal.group(1).replace("_", "")) < waakhond * 1000, "globalTimeout moet onder de waakhond liggen"
    # De artifacts komen ook mee als de job faalt.
    assert JOB["artifacts"]["when"] == "always"
    assert "eval_results/" in JOB["artifacts"]["paths"]


def test_de_job_kent_eval_grep_als_filter():
    assert _regel().endswith('${EVAL_GREP:+-g "$EVAL_GREP"}')


def _nep_npx(tmp_path: Path, body: str) -> dict:
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    npx = bin_ / "npx"
    npx.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    npx.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("EVAL_")}
    env["PATH"] = f"{bin_}{os.pathsep}{env['PATH']}"
    return env


def _draai(regel: str, env: dict, timeout: int = 30) -> tuple[int, float]:
    start = time.monotonic()
    proces = subprocess.run(["sh", "-c", regel], env=env, capture_output=True, text=True, timeout=timeout)
    return proces.returncode, time.monotonic() - start


def test_een_hang_laat_de_job_falen_binnen_de_waakhondgrens(tmp_path):
    env = _nep_npx(tmp_path, "exec sleep 30")
    env["EVAL_WATCHDOG_S"] = "1"
    code, duur = _draai(_regel(), env)
    assert code == 124, f"exit {code}: een hang moet de job laten falen (timeout geeft 124)"
    assert duur < 15


def test_een_runner_die_sigint_negeert_gaat_na_de_nawacht_met_sigkill_neer(tmp_path):
    env = _nep_npx(tmp_path, "trap '' INT\nexec sleep 30")
    env["EVAL_WATCHDOG_S"] = "1"
    # De nawacht van 60 s is hier 1 s, verder dezelfde regel.
    regel = _regel().replace("-k 60 ", "-k 1 ", 1)
    code, duur = _draai(regel, env)
    assert code == 137, f"exit {code}: na de nawacht volgt SIGKILL (128 + 9)"
    assert duur < 15


@pytest.mark.parametrize(
    ("grep", "verwacht"),
    [
        (None, []),
        ("", []),
        (
            "(verpleegkunde-rangzin-hu|trend-grafiek-geen-plaats):",
            ["-g", "(verpleegkunde-rangzin-hu|trend-grafiek-geen-plaats):"],
        ),
        ("met spatie en $dollar", ["-g", "met spatie en $dollar"]),
    ],
)
def test_eval_grep_gaat_als_een_argument_achter_g_mee(tmp_path, grep, verwacht):
    uit = tmp_path / "args.json"
    env = _nep_npx(tmp_path, f'python3 -c \'import json, sys; json.dump(sys.argv[1:], open("{uit}", "w"))\' "$@"')
    if grep is not None:
        env["EVAL_GREP"] = grep
    code, _ = _draai(_regel(), env)
    assert code == 0
    args = json.loads(uit.read_text(encoding="utf-8"))
    assert args[:4] == ["playwright", "test", "real-questions", "rapport-bijsturing"]
    assert args[4] == "--config=playwright.eval.config.js"
    assert args[5:] == verwacht
