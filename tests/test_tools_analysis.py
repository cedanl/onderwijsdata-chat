import json
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import pytest

from tools import analysis, store
from tools.analysis import run_analysis


def _put(key: str, data: list[dict]) -> None:
    store.put(key, pd.DataFrame(data), store.KeyMeta(bron="test", dataset=key, volledig=True))


def _figuur(code: str, data_key: str) -> go.Figure:
    """De figuur van een run_analysis met grafiek; zonder figuur faalt de test hier met de uitkomst als tekst."""
    uitkomst = run_analysis(code=code, data_key=data_key)
    assert isinstance(uitkomst, tuple), uitkomst
    return uitkomst[1]


def test_simple_sum():
    _put("test:an", [{"JAAR": 2021, "N": 100}, {"JAAR": 2021, "N": 200}])
    result = run_analysis(
        code="result = {'totaal': int(df['N'].sum())}",
        data_key="test:an",
    )
    assert isinstance(result, str)
    assert json.loads(result)["resultaat"]["totaal"] == 300


def test_tellingen_in_de_uitkomst_zijn_hele_getallen():
    """#631: een som over een gemaskeerde (float) kolom kwam als 23449.0 terug; query_data gaf 23449."""
    _put("test:an:f", [{"JAAR": 2021, "N": 100.0}, {"JAAR": 2022, "N": 200.0}, {"JAAR": 2022, "N": 0.5}])
    tabel = run_analysis(code="result = df.groupby('JAAR')['N'].sum().reset_index()", data_key="test:an:f")
    assert isinstance(tabel, str)
    assert [r["N"] for r in json.loads(tabel)["rijen"]] == [100, 200.5]
    los = run_analysis(
        code="result = {'totaal': float(df.loc[df['JAAR'] == 2021, 'N'].sum()), 'gem': df['N'].mean()}",
        data_key="test:an:f",
    )
    assert isinstance(los, str)
    uitkomst = json.loads(los)["resultaat"]
    assert uitkomst["totaal"] == 100 and isinstance(uitkomst["totaal"], int)  # 100.0 → 100
    assert uitkomst["gem"] == 100.16666666666667  # een echte breuk blijft een breuk


def test_groupby_in_script():
    _put(
        "test:an",
        [
            {"JAAR": 2021, "N": 10},
            {"JAAR": 2021, "N": 20},
            {"JAAR": 2022, "N": 30},
        ],
    )
    result = run_analysis(
        code="result = df.groupby('JAAR')['N'].sum().reset_index().to_dict(orient='records')",
        data_key="test:an",
    )
    assert isinstance(result, str)
    parsed = json.loads(result)
    assert "data_key" in parsed
    rows = parsed["rijen"]
    sums = {r["JAAR"]: r["N"] for r in rows}
    assert sums[2021] == 30
    assert sums[2022] == 30


def test_returns_figure():
    _put("test:an", [{"X": 1, "Y": 2}, {"X": 3, "Y": 4}])
    result = run_analysis(
        code="figure = px.scatter(df, x='X', y='Y', title='test')\nresult = {'ok': True}",
        data_key="test:an",
    )
    assert isinstance(result, tuple)
    text, fig = result
    assert json.loads(text)["resultaat"]["ok"] is True
    assert hasattr(fig, "to_json")


def test_dataframe_result_converted():
    _put("test:an", [{"A": 1}, {"A": 2}])
    result = run_analysis(
        code="result = df[['A']]",
        data_key="test:an",
    )
    assert isinstance(result, str)
    parsed = json.loads(result)
    assert "data_key" in parsed
    assert len(parsed["rijen"]) == 2


def test_no_data_key_leaves_df_undefined_but_store_get_works():
    _put("test:an", [{"N": 1}, {"N": 2}])
    result = run_analysis(code="result = {'sum': int(store_get('test:an')['N'].sum())}")
    assert json.loads(result)["resultaat"]["sum"] == 3


def test_script_without_a_data_source_is_refused():
    # #11: a script that neither reads df nor store_get does not compute on data.
    result = run_analysis(code="result = {'sum': 1 + 2}")
    assert "leest geen data" in result
    assert "df" in result and "store_get" in result


def test_missing_data_key_returns_error():
    result = run_analysis(code="result = len(df)", data_key="bestaat:niet")
    assert isinstance(result, str)
    assert "niet gevonden" in result.lower() or "bestaat:niet" in result


def test_no_result_set_returns_error():
    _put("test:an", [{"A": 1}])
    result = run_analysis(code="x = df['A'].sum()", data_key="test:an")
    assert isinstance(result, str)
    assert "result" in result.lower()


def test_syntax_error_returns_traceback():
    result = run_analysis(code="result = !!!")
    assert isinstance(result, str)
    assert "SyntaxError" in result or "syntax" in result.lower()


def test_runtime_error_returns_traceback():
    result = run_analysis(code="result = 1 / 0 + len(df)")
    assert isinstance(result, str)
    assert "ZeroDivisionError" in result or "division" in result.lower()


def test_blocked_import():
    result = run_analysis(code="import os\nresult = 1")
    assert isinstance(result, str)
    assert "import" in result.lower() or "niet toegestaan" in result.lower()


def test_blocked_open():
    result = run_analysis(code="result = open('/etc/passwd').read()")
    assert isinstance(result, str)
    assert "open" in result.lower() or "niet toegestaan" in result.lower()


def test_blocked_exec():
    result = run_analysis(code="exec('x=1')\nresult = 1")
    assert isinstance(result, str)
    assert "exec" in result.lower() or "niet toegestaan" in result.lower()


def test_blocked_dunder_builtins():
    result = run_analysis(code="result = __builtins__")
    assert isinstance(result, str)
    assert "niet toegestaan" in result.lower() or "__builtins__" in result


def test_store_get_available():
    _put("test:a", [{"V": 1}])
    _put("test:b", [{"V": 2}])
    result = run_analysis(
        code="other = store_get('test:b')\nresult = {'v': int(other['V'].iloc[0])}",
    )
    assert isinstance(result, str)
    # De 2 komt uit de data (CH-27): geen scriptconstanten, ook al typt .iloc[0] een getal.
    assert json.loads(result) == {"gelezen": ["test:b"], "resultaat": {"v": 2}}


def test_store_get_returns_a_copy_not_the_shared_object():
    # store_get staat in de namespace van modelgeschreven Python; een mutatie
    # daarop mag de gedeelde procesbrede cache niet raken (#209).
    _put("shared:key", [{"v": 42}])

    code = "df2 = store_get('shared:key')\ndf2.loc[0, 'v'] = 999999\nresult = {'ok': True}"
    run_analysis(code=code)

    assert store.get("shared:key")["v"].iloc[0] == 42


def test_blocked_hardcoded_data():
    """Reject scripts that contain ≥6 numeric literals (likely copy-pasted data)."""
    hardcoded = """result = [
        {'jaar': 2021, 'aantal': 30730, 'mannen': 15000, 'vrouwen': 15730},
        {'jaar': 2022, 'aantal': 31198, 'mannen': 15200, 'vrouwen': 15998},
    ]"""
    result = run_analysis(code=hardcoded)
    assert isinstance(result, str)
    assert "hardcoded" in result.lower() or "overgetypte" in result.lower()


def test_figure_carries_the_plotted_rows_for_export():
    # #217: de CSV-export leest layout.meta.data; een run_analysis-figuur droeg die niet
    # en viel terug op de getekende traces (met binaire arrays als lege cellen).
    _put("test:an", [{"K": "Avans", "N": 24169}, {"K": "Fontys", "N": 24740}])
    fig = _figuur(
        code="figure = px.bar(df, x='K', y='N')\nresult = {'ok': True}",
        data_key="test:an",
    )
    assert fig.layout.meta["data"] == [{"K": "Avans", "N": 24169}, {"K": "Fontys", "N": 24740}]


def test_figure_rows_split_grouped_traces_by_series():
    _put("test:an", [{"K": "a", "G": "VT", "N": 1}, {"K": "a", "G": "DT", "N": 2}])
    fig = _figuur(
        code="figure = px.bar(df, x='K', y='N', color='G')\nresult = {'ok': True}",
        data_key="test:an",
    )
    assert fig.layout.meta["data"] == [{"reeks": "VT", "K": "a", "N": 1}, {"reeks": "DT", "K": "a", "N": 2}]


def test_broken_figure_gets_no_rows_so_the_export_refuses_it():
    _put("test:an", [{"K": "a", "N": 1}])
    fig = _figuur(
        code="figure = go.Figure(go.Bar(x=['a', 'b'], y=[1]))\nresult = {'ok': len(df)}",
        data_key="test:an",
    )
    assert not (fig.layout.meta or {}).get("data")


def test_figure_rows_turn_nan_into_an_empty_value():
    _put("test:an", [{"K": "a", "N": 1.0}, {"K": "b", "N": float("nan")}])
    fig = _figuur(
        code="figure = px.bar(df, x='K', y='N')\nresult = {'ok': True}",
        data_key="test:an",
    )
    assert fig.layout.meta["data"] == [{"K": "a", "N": 1.0}, {"K": "b", "N": None}]


def test_een_script_vult_de_afrondingsnoot_niet():
    # #651: de regel onder de grafiek komt alleen van create_plot (cbs_afronding); een script dat zelf
    # meta.afrondingsnoot zet, zou eigen tekst laten lijken op de afrondingsmelding van CBS.
    _put("test:an", [{"K": "a", "N": 1}])
    uitkomst = run_analysis(
        code=(
            "figure = px.bar(df, x='K', y='N')\n"
            "figure.update_layout(meta={'data': [{'K': 'a', 'N': 1}], 'afrondingsnoot': 'MODELTEKST'})\n"
            "result = {'ok': True}"
        ),
        data_key="test:an",
    )
    assert isinstance(uitkomst, tuple)
    _, fig = uitkomst
    assert fig.layout.meta["data"] == [{"K": "a", "N": 1}]
    assert "afrondingsnoot" not in fig.layout.meta


def test_heatmap_rows_carry_the_values_from_z_not_the_labels():
    # Een correlatiematrix heeft even lange x en y; die als punten lezen gaf rijen als ('a', 'a').
    _put("test:an", [{"A": 1, "B": 3}, {"A": 2, "B": 1}, {"A": 3, "B": 2}])
    fig = _figuur(code="figure = px.imshow(df.corr())\nresult = {'ok': True}", data_key="test:an")
    assert fig.layout.meta["data"] == [
        {"rij": "A", "kolom": "A", "waarde": 1.0},
        {"rij": "A", "kolom": "B", "waarde": -0.5},
        {"rij": "B", "kolom": "A", "waarde": -0.5},
        {"rij": "B", "kolom": "B", "waarde": 1.0},
    ]


def test_non_square_heatmap_gets_a_row_per_cell():
    _put("test:an", [{"A": 1}])
    fig = _figuur(
        code="figure = go.Figure(go.Heatmap(z=[[1, 2, 3]], x=['p', 'q', 'r'], y=['s']))\nresult = {'ok': len(df)}",
        data_key="test:an",
    )
    assert [r["waarde"] for r in fig.layout.meta["data"]] == [1, 2, 3]
    assert fig.layout.meta["data"][2] == {"rij": "s", "kolom": "r", "waarde": 3}


# --- #201: bewijs en volledigheid horen bij alle gelezen keys ---


def _half(key: str = "test:half") -> None:
    store.put(key, pd.DataFrame({"N": range(50)}), store.KeyMeta(bron="rio", dataset="x", volledig=False))


def _json(uitkomst) -> Any:
    return json.loads(str(uitkomst))


def test_store_get_van_een_onvolledige_key_wordt_geweigerd():
    _half()
    assert run_analysis(code="result = len(store_get('test:half'))") == store.ONVOLLEDIG


def test_onvolledige_key_naast_een_volledige_data_key_wordt_geweigerd():
    _put("test:an", [{"N": 1}])
    _half()
    assert run_analysis(code="result = len(df) + len(store_get('test:half'))", data_key="test:an") == store.ONVOLLEDIG


def test_store_get_van_een_volledige_key_erft_de_metadata():
    _put("test:an", [{"JAAR": 2021, "N": 100}])
    parsed = _json(run_analysis(code="result = store_get('test:an')"))
    known = store.meta(parsed["data_key"])
    assert known is not None and known.afgeleid_van == "test:an"


def test_resultaat_zonder_gelezen_key_heeft_geen_bron():
    # Het script noemt store_get maar leest niets: het getal komt uit het model.
    assert _json(run_analysis(code="store_get\nresult = 987654")) == {"bron": None, "resultaat": 987654}


def test_resultaat_met_gelezen_key_heeft_een_bron():
    _put("test:an", [{"N": 100}])
    assert _json(run_analysis(code="result = int(store_get('test:an')['N'].sum())")) == {
        "gelezen": ["test:an"],
        "resultaat": 100,
    }


# --- #1016: een eigen figuur tekent geen categorie zonder naam ---
# Reaudit N07: de grafiek met "nan" als twaalfde hogeschool kwam uit eigen plotly-code, niet uit create_plot.

_LEEG = {"", "nan", "none", "null"}


def _leeg(waarde) -> bool:
    if isinstance(waarde, str):
        return waarde.strip().casefold() in _LEEG
    return waarde is None or (isinstance(waarde, float) and waarde != waarde)


def _categorieen(trace) -> list:
    return list(trace.y if getattr(trace, "orientation", None) == "h" else trace.x)


def _hogescholen(naam) -> None:
    _put("test:hs", [{"K": "Avans", "N": 3.5}, {"K": "Fontys", "N": 3.2}, {"K": naam, "N": 3.85}])


def _met_figuur(figuurcode: str) -> tuple[str, go.Figure]:
    uitkomst = run_analysis(code=f"{figuurcode}\nresult = {{'ok': True}}", data_key="test:hs")
    assert isinstance(uitkomst, tuple)
    return uitkomst


@pytest.mark.parametrize("naam", [None, float("nan"), "nan", "None"])
@pytest.mark.parametrize(
    "code",
    [
        "figure = px.bar(df, x='K', y='N', text='N')",
        "figure = px.bar(df, x='N', y='K', orientation='h')",
        "figure = px.bar(df.astype({'K': str}), x='K', y='N')",
        "figure = go.Figure(go.Bar(x=list(df['K']), y=list(df['N']), marker_color=['red', 'green', 'blue']))",
        "figure = px.line(df, x='K', y='N', markers=True)",
    ],
)
def test_figuur_uit_run_analysis_heeft_geen_categorie_zonder_naam(naam, code):
    _hogescholen(naam)
    tekst, fig = _met_figuur(code)

    assert [_categorieen(t) for t in fig.data] == [["Avans", "Fontys"]]
    assert not [n for t in fig.data if (n := t.name) and _leeg(n)]
    waarden = fig.data[0].x if fig.data[0].orientation == "h" else fig.data[0].y
    assert list(waarden) == [3.5, 3.2]
    assert "1 rij zonder naam weggelaten" in json.loads(tekst)["grafiek"]


def test_parallelle_lijsten_worden_samen_gefilterd():
    _hogescholen(float("nan"))
    _, fig = _met_figuur(
        "figure = go.Figure(go.Bar(x=list(df['K']), y=list(df['N']), text=['a', 'b', 'c'],"
        " customdata=[[1], [2], [3]], marker_color=['red', 'green', 'blue']))"
    )
    trace = fig.data[0]
    assert list(trace.text) == ["a", "b"]
    assert [list(c) for c in trace.customdata] == [[1], [2]]
    assert list(trace.marker.color) == ["red", "green"]


def test_een_reeks_zonder_naam_valt_weg():
    _put("test:hs", [{"K": "a", "G": "VT", "N": 1}, {"K": "b", "G": "VT", "N": 2}, {"K": "a", "G": "nan", "N": 3}])
    tekst, fig = _met_figuur("figure = px.bar(df, x='K', y='N', color='G')")
    assert [t.name for t in fig.data] == ["VT"]
    assert "1 rij zonder naam weggelaten" in json.loads(tekst)["grafiek"]


def test_de_exportrijen_van_een_eigen_figuur_missen_de_rij_zonder_naam():
    _hogescholen(None)
    _, fig = _met_figuur("figure = px.bar(df, x='K', y='N')")
    assert fig.layout.meta["data"] == [{"K": "Avans", "N": 3.5}, {"K": "Fontys", "N": 3.2}]


def test_een_figuur_met_alleen_namen_houdt_zijn_tekst_zonder_grafiekmelding():
    _hogescholen("Saxion")
    tekst, fig = _met_figuur("figure = px.bar(df, x='K', y='N')")
    assert list(fig.data[0].x) == ["Avans", "Fontys", "Saxion"]
    assert json.loads(tekst) == {"gelezen": ["test:hs"], "resultaat": {"ok": True}}


# --- #1486: geen eigen rangorde, top-lijst of gemiddelde op LCSK-cijfers ---------------------------------------------

_SKDB_RIJEN = [
    {"instelling": "Hogeschool Utrecht", "brin": "25DW", "diploma_opleiding_pct": 60.0},
    {"instelling": "Proefhogeschool Particulier", "brin": "99XX", "diploma_opleiding_pct": 55.0},
    {"instelling": "Hanzehogeschool", "brin": "25BE", "diploma_opleiding_pct": 58.0},
]


def _put_skdb(key: str) -> None:
    store.put(key, pd.DataFrame(_SKDB_RIJEN), store.KeyMeta(bron="skdb", dataset="skdb:studiekeuzedatabase"))


@pytest.mark.parametrize(
    "code",
    [
        "result = df.assign(r=df['diploma_opleiding_pct'].rank(ascending=False)).to_dict(orient='records')",
        "result = df.sort_values('diploma_opleiding_pct', ascending=False).head(2)",
        "top = df.sort_values('diploma_opleiding_pct')\nresult = top.head(2)",
        "result = {'gemiddeld': float(df['diploma_opleiding_pct'].mean())}",
        "result = df.groupby('brin')['diploma_opleiding_pct'].agg('mean').reset_index()",
        "result = df.nlargest(2, 'diploma_opleiding_pct')",
    ],
)
def test_een_rangorde_of_gemiddelde_op_een_skdb_key_geeft_een_melding_maar_blokkeert_niet(code):
    """#1486: art. 5 van de leveringsvoorwaarden van LCSK vraagt verantwoording van elke rangorde; die bestaat alleen
    voor wat get_studiekeuze zelf doet. Het resultaat komt, met de vaste melding erbij."""
    _put_skdb("skdb:opleidingen:proef1486")
    uit = run_analysis(code=code, data_key="skdb:opleidingen:proef1486")
    assert isinstance(uit, str)
    obj = json.loads(uit)
    assert obj["lcsk"] == analysis.LCSK_RANGORDE
    assert "rijen" in obj or "resultaat" in obj  # het resultaat staat er gewoon


def test_een_afgeleide_skdb_key_krijgt_de_melding_ook():
    """Een selectie (query_data) op een SKDB-tabel erft bron skdb; een script op die selectie krijgt de melding."""
    _put_skdb("skdb:opleidingen:proef1486b")
    store.derive("skdb:opleidingen:proef1486b", "query:proef1486b", pd.DataFrame(_SKDB_RIJEN))
    uit = run_analysis(code="result = {'m': float(df['diploma_opleiding_pct'].mean())}", data_key="query:proef1486b")
    assert isinstance(uit, str)
    assert json.loads(uit)["lcsk"] == analysis.LCSK_RANGORDE


def test_een_andere_key_of_een_script_zonder_rangorde_krijgt_de_melding_niet():
    _put("test:an:1486", _SKDB_RIJEN)
    uit = run_analysis(code="result = df.sort_values('diploma_opleiding_pct').head(2)", data_key="test:an:1486")
    assert isinstance(uit, str)
    assert "lcsk" not in json.loads(uit)
    _put_skdb("skdb:opleidingen:proef1486c")
    uit = run_analysis(code="result = df[df['brin'] == '25DW']", data_key="skdb:opleidingen:proef1486c")
    assert isinstance(uit, str)
    assert "lcsk" not in json.loads(uit)


@pytest.mark.parametrize(
    "code",
    [
        "h = df.loc[df.brin == '25DW', 'diploma_opleiding_pct'].iloc[0]\nallv = df['diploma_opleiding_pct']\n"
        "result = {'rang': int((allv > h).sum() + 1), 'van': int(allv.notna().sum())}",
        "h = 60.0\nresult = sum(v > h for v in df['diploma_opleiding_pct'])",
        "result = float(df['diploma_opleiding_pct'].median())",
        "v = df['diploma_opleiding_pct'].dropna()\nresult = float(v.sum() / len(v))",
        "v = df['diploma_opleiding_pct'].dropna()\nresult = float(sum(v) / v.count())",
        "import numpy as np\nresult = float(np.average(df['diploma_opleiding_pct'].dropna()))",
        "result = df['diploma_opleiding_pct'].describe()",
        "result = df.agg({'diploma_opleiding_pct': ['mean']})",
        "result = df.groupby('brin').agg(m=('diploma_opleiding_pct', 'median'))",
        "result = df.sort_values('diploma_opleiding_pct', ascending=False).iloc[:3]",
        "result = df.sort_values('diploma_opleiding_pct').tail(3)",
        "result = sorted(df['diploma_opleiding_pct'].dropna(), reverse=True)[:3]",
        "result = df.loc[df['diploma_opleiding_pct'].idxmax()]",
        "result = df.loc[df['diploma_opleiding_pct'].idxmin()]",
        "result = df['diploma_opleiding_pct'].rank()",
    ],
)
def test_elke_vorm_van_rang_top_of_gemiddelde_geeft_de_melding(code, monkeypatch):
    """#1564: de rang uit het bewijs van #1486 en andere vormen van rang, top en gemiddelde."""
    monkeypatch.setattr(analysis, "_is_skdb", lambda key: key.startswith("skdb:"))
    assert analysis._lcsk_melding(code, ("skdb:x",)) == analysis.LCSK_RANGORDE
    assert analysis._lcsk_melding(code, ("duo:x",)) is None


@pytest.mark.parametrize(
    "code",
    [
        "result = df[df['brin'] == '25DW']",
        "result = df.loc[df['brin'] == '25DW', 'diploma_opleiding_pct'].iloc[0]",
        "result = df.query(\"brin == '25DW'\")[['instelling', 'diploma_opleiding_pct']]",
        "result = df[df['diploma_opleiding_pct'] > 55].to_dict(orient='records')",
        "result = df.sort_values('instelling')",
        "result = int(df['diploma_opleiding_pct'].sum())",
    ],
)
def test_filteren_of_een_rij_kiezen_geeft_geen_melding(code, monkeypatch):
    monkeypatch.setattr(analysis, "_is_skdb", lambda key: key.startswith("skdb:"))
    assert analysis._lcsk_melding(code, ("skdb:x",)) is None


def test_de_docs_noemen_de_herkende_vormen():
    """#1564 crit. 3: docs/databronnen.md noemt wat _lcsk_melding herkent."""
    tekst = (Path(__file__).parent.parent / "docs" / "databronnen.md").read_text(encoding="utf-8")
    for vorm in sorted(analysis._RANGORDE_AANROEPEN | analysis._NA_SORTERING | analysis._AGGREGATIES):
        assert f"`{vorm}" in tekst, vorm


def test_de_melding_noemt_de_vergelijking_en_art_5():
    assert "rangorde" in analysis.LCSK_RANGORDE and "gemiddelde" in analysis.LCSK_RANGORDE
    assert "art. 5" in analysis.LCSK_RANGORDE and "vergelijking" in analysis.LCSK_RANGORDE
