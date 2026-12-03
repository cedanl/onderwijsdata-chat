"""De snippet van een stap draait als bestand en geeft de uitkomst van de app (#1372, #1373, #1374).

Elke test draait de gegenereerde snippet in een eigen proces: `python <wrapper> snippet.py`. De wrapper (`draai`)
vervangt de bronfuncties van `onderwijsbronnen` door vaste fixtures (DUO-tabellen, de CBS-cohorttabel van
`tests/cbs_feed.py`), zet het netwerk dicht en voert de snippet uit met `runpy.run_path`, zoals een gebruiker hem in een
leeg script plakt. Daarna schrijft hij `df` als CSV weg, zodat de test de rijen met die van de app kan vergelijken.

- #1372: een eigen berekening die met `store_get` een tweede tabel leest, of geen `data_key` heeft, faalde buiten de
  app met een NameError: de snippet laadt nu elke gelezen tabel.
- #1373: CBS-snippets missen de `<dimensie>_label`- en `Periodestatus`-kolommen niet meer (`met_labels`).
- #1374: de snippet van een eigen berekening print zijn uitkomst.
"""

import functools
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pandas as pd
import pytest
from onderwijsbronnen.cbs import client

import tools.cbs
from tests.cbs_feed import COHORT, COHORT_ID, maak_feed, maak_get
from tools import herlaad, store
from tools.analysis import run_analysis
from tools.kpi import compute_kpi
from tools.plot import create_plot
from tools.query import query_data
from tools.schemas import TOOL_RUN_ANALYSIS
from tools.snippet import generate as _generate

_ROOT = Path(__file__).resolve().parent.parent

_A = "duo:p99aaa:0"
_B = "duo:p99bbb:0"
_DUO = {
    _A: [{"JAAR": 2022, "SECTOR": "techniek", "AANTAL": 10}, {"JAAR": 2023, "SECTOR": "techniek", "AANTAL": 20}],
    _B: [{"JAAR": 2022, "SECTOR": "zorg", "AANTAL": 300}, {"JAAR": 2023, "SECTOR": "zorg", "AANTAL": 400}],
}

_WRAPPER = """\
import json
import runpy
import sys

sys.path.insert(0, {root!r})

import httpx
import pandas as pd
import plotly.graph_objects as go
from onderwijsbronnen import cbs, duo
from onderwijsbronnen.cbs import client

from tests.cbs_feed import maak_feed, maak_get

bronnen = json.loads(open({bronnen!r}, encoding="utf-8").read())


def geen_netwerk(*args, **kwargs):
    raise RuntimeError("geen netwerk in de snippettest")


def load(dataset_id, resource=0, **kwargs):
    return pd.DataFrame(bronnen["duo"][f"duo:{{dataset_id}}:{{resource}}"])


def data(dataset_id, **params):
    return maak_feed(bronnen["cbs"][dataset_id]["rijen"])(dataset_id, **params)


httpx.get = geen_netwerk
duo.load = load
cbs.data = data
client.get = maak_get(bronnen["cbs"])
go.Figure.show = lambda self, *args, **kwargs: None

namespace = runpy.run_path(sys.argv[1], run_name="__main__")
if isinstance(namespace.get("df"), pd.DataFrame):
    open({uit!r}, "w", encoding="utf-8").write(namespace["df"].to_csv(index=False))
"""


def generate(tool: str, args: dict, result: str | None = None, recept_van=None) -> str:
    """De snippet zoals agent/loop.py hem maakt; elke stap in deze tests heeft er een."""
    snippet = _generate(tool, args, result, recept_van=recept_van)
    assert snippet is not None, f"{tool} maakte geen snippet"
    return snippet


def draai(snippet: str, tmp_path: Path) -> tuple[subprocess.CompletedProcess, pd.DataFrame | None]:
    """De snippet als bestand in een eigen proces, met de fixtures achter de bronfuncties; met `df` als tabel."""
    bronnen, uit, wrapper, bestand = (tmp_path / n for n in ("bronnen.json", "df.csv", "wrapper.py", "snippet.py"))
    bronnen.write_text(json.dumps({"duo": _DUO, "cbs": {COHORT_ID: COHORT}}), encoding="utf-8")
    wrapper.write_text(_WRAPPER.format(root=str(_ROOT), bronnen=str(bronnen), uit=str(uit)), encoding="utf-8")
    bestand.write_text(snippet, encoding="utf-8")
    proces = subprocess.run(
        [sys.executable, str(wrapper), str(bestand)], capture_output=True, text=True, timeout=120, cwd=tmp_path
    )
    df = pd.read_csv(uit) if uit.exists() else None
    return proces, df


def _gelukt(proces: subprocess.CompletedProcess, snippet: str) -> str:
    assert proces.returncode == 0, f"exit {proces.returncode}\n{proces.stderr}\n\n{snippet}"
    return proces.stdout


@pytest.fixture
def duo_tabellen():
    for key, rijen in _DUO.items():
        _, dataset, resource = key.split(":")
        laad = ("get_duo_data", {"dataset_id": dataset, "resource": int(resource)})
        store.put(key, pd.DataFrame(rijen), store.KeyMeta(bron="duo", dataset=dataset, resource=0, laad=laad))


def _analyse(code: str, data_key: str | None = None) -> tuple[dict, str, dict]:
    """run_analysis in de app; de argumenten, de uitkomst en het recept zoals de sessie het onthoudt (met het script)."""
    args = {"code": code, **({"data_key": data_key} if data_key else {})}
    uitkomst = run_analysis(**args)
    assert isinstance(uitkomst, str) and uitkomst.startswith("{"), uitkomst
    parsed = json.loads(uitkomst)
    recepten = {}
    if key := parsed.get("data_key"):
        recept = herlaad.recept(key, {"name": TOOL_RUN_ANALYSIS, "arguments": args})
        assert recept is not None
        recepten[key] = {**recept, "tool": TOOL_RUN_ANALYSIS, "args": {"code": code}}  # agent.recepten._met_script
    return args, uitkomst, recepten


# --- #1372: store_get en een berekening zonder data_key ---

_TWEE_TABELLEN = """\
zorg = store_get('duo:p99bbb:0')
result = [
    {'bron': 'techniek', 'n': int(df['AANTAL'].sum())},
    {'bron': 'zorg', 'n': int(zorg['AANTAL'].sum())},
]"""


@pytest.mark.usefixtures("duo_tabellen")
def test_run_analysis_met_store_get(tmp_path):
    args, uitkomst, _ = _analyse(_TWEE_TABELLEN, _A)
    assert [r["n"] for r in json.loads(uitkomst)["rijen"]] == [30, 700]

    snippet = generate("run_analysis", args, uitkomst)
    proces, _ = draai(snippet, tmp_path)

    uit = _gelukt(proces, snippet)
    assert "30" in uit and "700" in uit
    assert 'duo.load("p99aaa", 0)' in snippet and 'duo.load("p99bbb", 0)' in snippet


@pytest.mark.usefixtures("duo_tabellen")
def test_run_analysis_zonder_data_key(tmp_path):
    code = "result = int(store_get('duo:p99bbb:0')['AANTAL'].sum())"
    args, uitkomst, _ = _analyse(code)
    assert json.loads(uitkomst)["resultaat"] == 700

    snippet = generate("run_analysis", args, uitkomst)
    proces, _ = draai(snippet, tmp_path)

    assert _gelukt(proces, snippet).strip().splitlines()[-1] == "700"
    assert 'duo.load("p99bbb", 0)' in snippet  # de laadstap
    assert "import pandas as pd" in snippet  # de imports
    assert snippet.startswith("# Gemaakt met onderwijsbronnen")  # de versiekop


@pytest.mark.usefixtures("duo_tabellen")
def test_vervolgstap_op_analysis_key(tmp_path):
    _, uitkomst, recepten = _analyse(_TWEE_TABELLEN, _A)
    analyse = json.loads(uitkomst)["data_key"]
    assert analyse.startswith("analysis:")

    kpi_args = {"data_key": analyse, "value_column": "n", "metric": "sum", "label": "Studenten"}
    kpi = json.loads(compute_kpi(**kpi_args))
    snippet = generate("compute_kpi", kpi_args, recept_van=recepten.get)
    (tmp_path / "kpi").mkdir()
    proces, _ = draai(snippet, tmp_path / "kpi")
    assert float(_gelukt(proces, snippet).strip().splitlines()[-1]) == kpi["raw"] == 730

    plot_args = {"data_key": analyse, "x": "bron", "y": "n", "title": "Studenten per bron"}
    create_plot(data_key=analyse, x="bron", y="n", title="Studenten per bron")
    snippet = generate("create_plot", plot_args, recept_van=recepten.get)
    proces, df = draai(snippet, tmp_path)
    _gelukt(proces, snippet)
    assert df is not None and df["n"].tolist() == [30, 700]


def test_store_get_zonder_recept():
    """Een key zonder recept of laadstap: een SystemExit die de key noemt, geen NameError op store_get."""
    snippet = generate("run_analysis", {"code": "result = int(store_get('analysis:0123456789ab')['n'].sum())"})

    with pytest.raises(SystemExit, match="analysis:0123456789ab"):
        exec(compile(snippet, "<snippet>", "exec"), {})


# --- #1373: CBS met labels en Periodestatus ---


@pytest.fixture
def cohort(monkeypatch):
    """De vaste cohorttabel achter de app, zoals in tests/test_cbs_labels.py."""
    get = maak_get({COHORT_ID: COHORT})
    monkeypatch.setattr(client, "get", get)
    monkeypatch.setattr(tools.cbs, "get", get)
    # Met cache_clear, zoals de echte: de actualiteitsklok van de CBS-metadata leegt hem.
    monkeypatch.setattr(tools.cbs, "definitions", functools.cache(client.definitions.__wrapped__))
    monkeypatch.setattr(tools.cbs, "data", maak_feed(COHORT["rijen"]))
    monkeypatch.setattr(tools.cbs, "scope_blokkade", lambda dataset_id: None)
    tools.cbs._dimension_rows.cache_clear()
    client.definitions.cache_clear()
    yield
    tools.cbs._dimension_rows.cache_clear()
    client.definitions.cache_clear()  # met_labels vroeg ze via de nep-get: niet laten staan voor een volgende test


def _cbs_lading() -> tuple[dict, str, str]:
    uitkomst = tools.cbs.get_cbs_data(COHORT_ID)
    return {"dataset_id": COHORT_ID}, uitkomst, json.loads(uitkomst)["data_key"]


def _recepten(*keys: str) -> dict:
    return {k: r for k in keys if (r := herlaad.recept(k, {"name": "get_cbs_data", "arguments": {}})) is not None}


def _selectie(tmp_path: Path, args: dict) -> None:
    _, _, key = _cbs_lading()
    args = {"data_key": key, **args}
    uitkomst = query_data(**args)
    app = store.get(json.loads(uitkomst)["data_key"])

    snippet = generate("query_data", args, uitkomst, recept_van=_recepten(key).get)
    proces, df = draai(snippet, tmp_path)

    _gelukt(proces, snippet)
    assert df is not None
    assert df.to_csv(index=False) == app.to_csv(index=False)


@pytest.mark.usefixtures("cohort")
def test_cbs_query_data_met_labelfilter(tmp_path):
    _selectie(
        tmp_path,
        {"filters": {"Geslacht_label": "Vrouwen"}, "columns": ["Startjaar_label", "Peilmoment_label", "Studenten_1"]},
    )


@pytest.mark.usefixtures("cohort")
def test_cbs_periodestatus(tmp_path):
    _selectie(tmp_path, {"filters": {"Periodestatus": "Voorlopig"}})


@pytest.mark.usefixtures("cohort")
def test_cbs_run_analysis_op_labelkolom(tmp_path):
    _, _, key = _cbs_lading()
    code = "result = float(df[df.Peilmoment_label == '1 jaar na startjaar']['Studenten_1'].sum())"
    args, uitkomst, _ = _analyse(code, key)
    app = json.loads(uitkomst)["resultaat"]

    snippet = generate("run_analysis", args, uitkomst, recept_van=_recepten(key).get)
    proces, _ = draai(snippet, tmp_path)

    assert float(_gelukt(proces, snippet).strip().splitlines()[-1]) == app


@pytest.mark.usefixtures("cohort")
def test_cbs_laadstap_print_de_kolommen_van_de_app(tmp_path):
    args, uitkomst, key = _cbs_lading()

    snippet = generate("get_cbs_data", args, uitkomst)
    proces, df = draai(snippet, tmp_path)

    uit = _gelukt(proces, snippet)
    assert df is not None
    assert list(df.columns) == list(store.get(key).columns)
    assert {"Geslacht_label", "Startjaar_label", "Peilmoment_label", "Periodestatus"} <= set(df.columns)
    # print toont een brede tabel ingekort, met haar vorm eronder: dezelfde kolommen als de app.
    assert f"[{len(df)} rows x {len(store.get(key).columns)} columns]" in uit
    assert "met_labels" in snippet


# --- #1374: de uitkomst van een eigen berekening staat in de uitvoer ---


@pytest.mark.usefixtures("duo_tabellen")
def test_run_analysis_print_result(tmp_path):
    args, uitkomst, _ = _analyse("result = {'n': int(df['AANTAL'].sum())}", _B)
    assert json.loads(uitkomst)["resultaat"] == {"n": 700}

    snippet = generate("run_analysis", args, uitkomst)
    proces, _ = draai(snippet, tmp_path)

    assert _gelukt(proces, snippet).strip().splitlines()[-1] == "{'n': 700}"
    assert snippet.rstrip().endswith("print(result)")


@pytest.mark.usefixtures("duo_tabellen")
def test_in_een_keten_print_de_berekening_niet(tmp_path):
    """In een keten is de berekening een tussenstap (`df = pd.DataFrame(result)`): alleen de laatste stap print."""
    _, uitkomst, recepten = _analyse(_TWEE_TABELLEN, _A)
    analyse = json.loads(uitkomst)["data_key"]

    snippet = generate("query_data", {"data_key": analyse}, recept_van=recepten.get)

    assert "df = pd.DataFrame(result)" in snippet
    assert "print(result)" not in snippet
    assert textwrap.dedent(_TWEE_TABELLEN) in snippet
