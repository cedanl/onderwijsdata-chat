import json

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import pytest

from tools import cbs_afronding, store
from tools.plot import _HIGHLIGHT_GREY, AS_NIET_BIJ_NUL, create_plot

_ROWS = [
    {"jaar": "2020", "waarde": 100},
    {"jaar": "2021", "waarde": 120},
    {"jaar": "2022", "waarde": 110},
]

_ROWS_GROUPED = [
    {"jaar": "2020", "waarde": 100, "groep": "A"},
    {"jaar": "2020", "waarde": 80, "groep": "B"},
    {"jaar": "2021", "waarde": 120, "groep": "A"},
    {"jaar": "2021", "waarde": 90, "groep": "B"},
]


def test_returns_tuple_of_str_and_figure():
    msg, fig = create_plot(_ROWS, "bar", "jaar", "waarde", "Test")
    assert isinstance(msg, str)
    assert isinstance(fig, go.Figure)


def test_result_message_contains_title():
    msg, _ = create_plot(_ROWS, "line", "jaar", "waarde", "Mijn Grafiek")
    assert "Mijn Grafiek" in msg


def test_result_message_contains_datapoint_count():
    msg, _ = create_plot(_ROWS, "bar", "jaar", "waarde", "T")
    assert str(len(_ROWS)) in msg


@pytest.mark.parametrize("chart_type", ["bar", "line", "scatter", "histogram"])
def test_chart_types_produce_figure(chart_type):
    _, fig = create_plot(_ROWS, chart_type, "jaar", "waarde", "T")
    assert fig is not None
    assert len(fig.data) > 0


def test_pie_chart():
    _, fig = create_plot(_ROWS, "pie", "jaar", "waarde", "T")
    assert fig is not None
    assert len(fig.data) > 0


def test_color_by_creates_one_trace_per_group():
    _, fig = create_plot(_ROWS_GROUPED, "bar", "jaar", "waarde", "T", color_by="groep")
    assert fig is not None
    assert len(fig.data) == 2


def test_color_by_line_chart():
    _, fig = create_plot(_ROWS_GROUPED, "line", "jaar", "waarde", "T", color_by="groep")
    assert fig is not None
    assert len(fig.data) == 2


def test_missing_y_column_gives_explanatory_message_not_empty_figure():
    # Live-audit 9: een verkeerd gespelde meetkolom gaf y=[None, None] en "2 datapunten
    # aangemaakt" i.p.v. een melding (#216).
    msg, fig = create_plot(_ROWS, "bar", "jaar", "niet_bestaand", "T")
    assert fig is None
    assert "niet_bestaand" in msg
    assert "waarde" in msg  # noemt de wel-bestaande kolommen


def test_missing_x_column_gives_explanatory_message():
    msg, fig = create_plot(_ROWS, "bar", "niet_bestaand", "waarde", "T")
    assert fig is None
    assert "niet_bestaand" in msg


def test_text_column_as_y_is_refused():
    rows = [{"jaar": "2020", "waarde": "veel"}, {"jaar": "2021", "waarde": "meer"}]
    msg, fig = create_plot(rows, "bar", "jaar", "waarde", "T")
    assert fig is None
    assert "tekst" in msg.lower()


def test_all_missing_y_values_gives_explanation_not_null_points():
    # DUO-sentinelmaskering levert pd.NA/None op; dat is geen lege grafiek waard,
    # maar een uitleg (#216).
    rows = [{"jaar": "2020", "waarde": None}, {"jaar": "2021", "waarde": None}]
    msg, fig = create_plot(rows, "bar", "jaar", "waarde", "T")
    assert fig is None
    assert "waarde" in msg


def test_result_message_names_the_actual_chart_type():
    # #117: de tekst moet kloppen met wat de figuur werkelijk is.
    line_msg, _ = create_plot(_ROWS, "line", "jaar", "waarde", "T")
    bar_msg, _ = create_plot(_ROWS, "bar", "jaar", "waarde", "T")
    assert "lijngrafiek" in line_msg.lower()
    assert "staafgrafiek" in bar_msg.lower()


def test_dutch_number_separators_on_the_layout():
    # #22: Nederlandse getalnotatie (30.083 i.p.v. 30,083) in labels en assen.
    _, fig = create_plot(_ROWS, "bar", "jaar", "waarde", "T")
    assert fig is not None
    assert fig.layout.separators == ",."


def test_dutch_number_value_labels():
    # #378: de waardelabels kregen een NUL-teken als duizendtalscheiding; de notatie zelf: test_getal.py.
    _, fig = create_plot(
        [{"jaar": "2020", "waarde": 27367}, {"jaar": "2021", "waarde": 2.1}], "bar", "jaar", "waarde", "T"
    )
    assert fig is not None
    assert list(fig.data[0].text) == ["27.367", "2,1"]


def test_highlight_gives_one_group_the_accent_color_and_the_rest_grey():
    _, fig = create_plot(_ROWS_GROUPED, "bar", "jaar", "waarde", "T", color_by="groep", highlight="A")
    assert fig is not None
    colors = {trace.name: trace.marker.color for trace in fig.data}
    assert colors["A"] != colors["B"]
    assert colors["B"] == _HIGHLIGHT_GREY


def test_value_labels_shown_for_a_small_number_of_points():
    _, fig = create_plot(_ROWS, "bar", "jaar", "waarde", "T")
    assert fig is not None
    assert fig.data[0].text is not None
    assert list(fig.data[0].text) == ["100", "120", "110"]


def test_value_labels_omitted_for_many_points_to_avoid_overlap():
    rows = [{"jaar": str(2000 + i), "waarde": i} for i in range(30)]
    _, fig = create_plot(rows, "bar", "jaar", "waarde", "T")
    assert fig is not None
    assert fig.data[0].text is None


def test_data_key_reads_from_store():
    df = pd.DataFrame(_ROWS)
    store.put("test:plot:result", df)
    msg, fig = create_plot(data_key="test:plot:result", chart_type="bar", x="jaar", y="waarde", title="Store test")
    assert isinstance(fig, go.Figure)
    assert "3" in msg


def test_data_key_missing_returns_error():
    msg, fig = create_plot(data_key="nonexistent:key", chart_type="bar", x="x", y="y", title="T")
    assert "Geen data" in msg
    assert fig is None


def test_no_data_no_key_returns_error():
    msg, fig = create_plot(chart_type="bar", x="x", y="y", title="T")
    assert "Geen data" in msg
    assert fig is None


# --- create_choropleth_map ---

from unittest.mock import patch

from tools.plot import create_choropleth_map

_CHOROPLETH_ROWS = [
    {"RegioS": "PV20", "Waarde": 100},
    {"RegioS": "PV21", "Waarde": 200},
]

_FAKE_GEOJSON = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "id": "PV20",
            "properties": {},
            "geometry": {"type": "Polygon", "coordinates": [[[5, 52], [6, 52], [6, 53], [5, 52]]]},
        },
        {
            "type": "Feature",
            "id": "PV21",
            "properties": {},
            "geometry": {"type": "Polygon", "coordinates": [[[5, 51], [6, 51], [6, 52], [5, 51]]]},
        },
    ],
}


def test_choropleth_data_key_reads_from_store():
    df = pd.DataFrame(_CHOROPLETH_ROWS)
    store.put("test:choro:result", df)
    with patch("tools.plot._load_geojson", return_value=_FAKE_GEOJSON):
        msg, fig = create_choropleth_map(
            data_key="test:choro:result", location_col="RegioS", value_col="Waarde", title="Kaart test"
        )
    assert isinstance(fig, go.Figure)
    assert "2" in msg


def test_choropleth_draagt_het_dataset_id_voor_de_csv_naam():
    """Ook de kaart-CSV heet <titel>_<dataset-id>.csv (#533)."""
    meta = store.KeyMeta(bron="cbs", dataset="85354NED")
    store.put("cbs:85354NED:kaart", pd.DataFrame(_CHOROPLETH_ROWS), meta)
    with patch("tools.plot._load_geojson", return_value=_FAKE_GEOJSON):
        _, fig = create_choropleth_map(
            data_key="cbs:85354NED:kaart", location_col="RegioS", value_col="Waarde", title="Kaart test"
        )
    assert fig is not None
    assert fig.layout.meta["dataset"] == "85354NED"


def test_choropleth_data_key_missing_returns_error():
    msg, fig = create_choropleth_map(data_key="nonexistent:key", location_col="R", value_col="V", title="T")
    assert "Geen data" in msg
    assert fig is None


def test_choropleth_no_data_no_key_returns_error():
    msg, fig = create_choropleth_map(location_col="R", value_col="V", title="T")
    assert "Geen data" in msg
    assert fig is None


def test_create_plot_schema_biedt_geen_losse_datarijen_aan():
    """Het model mag alleen een data_key opgeven; datarijen typen is geen optie."""
    from tools.schemas import TOOL_CREATE_CHOROPLETH_MAP, TOOL_CREATE_PLOT, TOOL_SCHEMAS

    for naam in (TOOL_CREATE_PLOT, TOOL_CREATE_CHOROPLETH_MAP):
        schema = next(s for s in TOOL_SCHEMAS if s["function"]["name"] == naam)
        params = schema["function"]["parameters"]
        assert "data" not in params["properties"], f"{naam} biedt nog een data-parameter aan"
        assert "data_key" in params["required"], f"{naam} vereist geen data_key"


def test_single_datapoint_gives_no_figure_when_the_type_is_left_to_auto():
    msg, fig = create_plot([{"instelling": "HU", "aantal": 27441}], "auto", "instelling", "aantal", "Studenten")
    assert fig is None
    assert "27441" in msg


def test_explicit_bar_of_one_datapoint_is_plotted():
    # Live-audit 8 (#199): de gebruiker vroeg om een staafgrafiek van één jaar en kreeg niets.
    _, fig = create_plot([{"jaar": "2024/25", "aantal": 378490}], "bar", "jaar", "aantal", "Ingeschrevenen hbo")
    assert isinstance(fig, go.Figure)
    assert list(fig.data[0].y) == [378490]


def test_explicit_pie_of_one_datapoint_is_still_refused():
    # Eén taartpunt is altijd 100%: dat zegt niets.
    _, fig = create_plot([{"soort": "hbo", "aantal": 378490}], "pie", "soort", "aantal", "T")
    assert fig is None


def test_single_datapoint_via_data_key_gives_no_figure():
    store.put("test:een", pd.DataFrame([{"jaar": "2023", "waarde": 5}]))
    _, fig = create_plot(data_key="test:een", x="jaar", y="waarde", title="T")
    assert fig is None


def test_two_datapoints_still_plot():
    _, fig = create_plot(_ROWS[:2], "bar", "jaar", "waarde", "T")
    assert isinstance(fig, go.Figure)


def test_figure_carries_the_store_rows_for_the_csv_export():
    """De grafiek-CSV exporteert layout.meta.data (#183): elke rij uit de store,
    ook bij een herhaald x-label, met een ontbrekende waarde als null."""
    df = pd.DataFrame(
        {
            "SUBONDERDEEL": ["economie", "economie", "recht"],
            "AANTAL": [137.0, 2351.0, float("nan")],
        }
    )
    store.put("test:csv-export", df)

    _, fig = create_plot(data_key="test:csv-export", chart_type="bar", x="SUBONDERDEEL", y="AANTAL", title="t")

    meta = json.loads(pio.to_json(fig))["layout"]["meta"]
    assert meta["data"] == [
        {"SUBONDERDEEL": "economie", "AANTAL": 137.0},
        {"SUBONDERDEEL": "economie", "AANTAL": 2351.0},
        {"SUBONDERDEEL": "recht", "AANTAL": None},
    ]


# ── Tijdas (#240) ──

_HAN = [
    {"STUDIEJAAR": 2023, "aantal": 27367},
    {"STUDIEJAAR": 2024, "aantal": 26900},
    {"STUDIEJAAR": 2025, "aantal": 26445},
]


@pytest.mark.parametrize("kolom", ["STUDIEJAAR", "JAAR", "Perioden", "Perioden_label", "STUDIEJAAR_LABEL"])
def test_tijdreeks_zonder_typeverzoek_wordt_een_lijn(kolom):
    rows = [{kolom: r["STUDIEJAAR"], "aantal": r["aantal"]} for r in _HAN]
    msg, fig = create_plot(rows, "auto", kolom, "aantal", "T")
    assert fig is not None
    assert fig.data[0].type == "scatter" and fig.data[0].mode.startswith("lines")
    assert "lijngrafiek" in msg.lower()


@pytest.mark.parametrize("chart_type", ["line", "bar"])
def test_jaartallen_op_de_as_zonder_tussenwaarden_of_duizendtalpunt(chart_type):
    # Audit 10: de HAN-grafiek toonde 2.023,5 / 2.024 / 2.024,5 op de x-as.
    _, fig = create_plot(_HAN, chart_type, "STUDIEJAAR", "aantal", "T")
    assert fig is not None
    assert fig.layout.xaxis.type == "category"
    assert fig.layout.xaxis.categoryorder == "category ascending"


def test_geen_tijdas_houdt_een_gewone_as():
    _, fig = create_plot([{"regio": "A", "n": 1}, {"regio": "B", "n": 2}], "bar", "regio", "n", "T")
    assert fig is not None
    assert fig.layout.xaxis.type is None


def test_prognosegrafiek_en_csv_tonen_hele_personen():
    """Audit 12: de prognose-CSV gaf 937657.4 terwijl de tekst hele personen toonde (#328, #247)."""
    store.put(
        "duo:voprognoses:0",
        pd.DataFrame([{"JAAR": 2030, "AANTAL": 937657.4}, {"JAAR": 2031, "AANTAL": 930001.6}]),
        store.KeyMeta(bron="duo", dataset="voprognoses"),
    )
    _, fig = create_plot(data_key="duo:voprognoses:0", chart_type="line", x="JAAR", y="AANTAL")
    assert fig is not None
    assert fig.layout.meta["data"] == [{"JAAR": 2030, "AANTAL": 937657}, {"JAAR": 2031, "AANTAL": 930002}]


def test_grafiek_buiten_prognoses_houdt_decimalen():
    store.put(
        "duo:x:0",
        pd.DataFrame([{"JAAR": 2030, "PCT": 12.5}, {"JAAR": 2031, "PCT": 13.25}]),
        store.KeyMeta(bron="duo", dataset="x"),
    )
    _, fig = create_plot(data_key="duo:x:0", chart_type="line", x="JAAR", y="PCT")
    assert fig is not None
    assert [r["PCT"] for r in fig.layout.meta["data"]] == [12.5, 13.25]


def _afgeronde_cbs_key() -> str:
    key = "cbs:85423NED:0"
    store.put(
        key,
        pd.DataFrame([{"Perioden": "2021", "N": 344630}, {"Perioden": "2025", "N": 335930}]),
        store.KeyMeta(bron="cbs", dataset="85423NED", afronding=10),
    )
    return key


def test_afrondingsnoot_staat_in_een_eigen_veld_niet_in_de_figuur():
    """#651: als ondertitel van 11 px was de noot niet te selecteren, op een telefoon te klein, en kostte
    hij 40 px bovenmarge (CH-34). De weergave zet hem als tekstregel onder de grafiek."""
    key = _afgeronde_cbs_key()
    _, fig = create_plot(data_key=key, chart_type="bar", x="Perioden", y="N", title="HO")
    assert fig is not None
    assert fig.layout.title.subtitle.text is None
    assert fig.layout.margin.t == 60
    titel = fig.layout.title
    assert (titel.yref, titel.yanchor, titel.y) == (None, None, None)
    assert fig.layout.meta["afrondingsnoot"] == cbs_afronding.van_key(key)
    assert "<br>" not in fig.layout.meta["afrondingsnoot"]


def test_afrondingsnoot_reist_mee_in_het_figuurjson():
    _, fig = create_plot(data_key=_afgeronde_cbs_key(), chart_type="bar", x="Perioden", y="N", title="HO")
    assert fig is not None
    tekst = pio.to_json(fig)
    assert json.loads(tekst)["layout"]["meta"]["afrondingsnoot"] == cbs_afronding.van_key("cbs:85423NED:0")
    assert '"subtitle"' not in tekst


def test_zonder_afronding_geen_noot_en_de_gewone_bovenmarge():
    _, fig = create_plot(_ROWS, "bar", "jaar", "waarde", "T")
    assert fig is not None
    assert fig.layout.margin.t == 60
    assert fig.layout.title.subtitle.text is None
    assert "afrondingsnoot" not in fig.layout.meta
    store.put("cbs:x:0", pd.DataFrame(_ROWS), store.KeyMeta(bron="cbs", dataset="x"))
    _, zonder = create_plot(data_key="cbs:x:0", chart_type="bar", x="jaar", y="waarde", title="T")
    assert zonder is not None
    assert "afrondingsnoot" not in zonder.layout.meta


def test_liggende_staven_met_noot_zijn_even_hoog_als_zonder():
    """De noot kost de figuur geen hoogte meer: hij staat eronder, als tekst."""
    rijen = [{"INSTELLING": f"Hogeschool nummer {i}", "N": 10 * i} for i in range(12)]
    store.put("cbs:85423NED:1", pd.DataFrame(rijen), store.KeyMeta(bron="cbs", dataset="85423NED", afronding=10))
    store.put("cbs:85423NED:2", pd.DataFrame(rijen), store.KeyMeta(bron="cbs", dataset="85423NED"))
    _, met = create_plot(data_key="cbs:85423NED:1", chart_type="bar", x="INSTELLING", y="N", title="HO")
    _, zonder = create_plot(data_key="cbs:85423NED:2", chart_type="bar", x="INSTELLING", y="N", title="HO")
    assert met is not None and zonder is not None
    assert met.data[0].orientation == "h"
    assert "afrondingsnoot" in met.layout.meta
    assert met.layout.height == zonder.layout.height


def test_y_vanaf_nul_true_zet_de_waardeas_op_nul():
    """#741: "Ik wilde eigenlijk dat de y as op 0 begon, maar dat is niet gelukt." Een keuze van de gebruiker telt."""
    _, vrij = create_plot(_ROWS, "line", "jaar", "waarde", "T", y_vanaf_nul=False)
    _, vanaf_nul = create_plot(_ROWS, "line", "jaar", "waarde", "T", y_vanaf_nul=True)

    assert vrij is not None and vanaf_nul is not None
    assert vrij.layout.yaxis.rangemode is None
    assert vanaf_nul.layout.yaxis.rangemode == "tozero"
    # De rest van de as blijft zoals hij was.
    assert vanaf_nul.layout.yaxis.tickformat == vrij.layout.yaxis.tickformat == ","


# ── De asbasis van een lijn volgt de eenheid, niet het model (#871) ──
# 85382NED noemt Examenkandidaten_1 'aantal' en GediplomeerdenRelatief_3 '%' (CBS-contract in onderwijsdata).
_CBS_LIJN = [
    {"Perioden": "2021", "Examenkandidaten_1": 900, "GediplomeerdenRelatief_3": 71.5},
    {"Perioden": "2022", "Examenkandidaten_1": 940, "GediplomeerdenRelatief_3": 70.1},
    {"Perioden": "2023", "Examenkandidaten_1": 915, "GediplomeerdenRelatief_3": 72.8},
]


def _cbs_lijn(kolom: str, rijen: list[dict] = _CBS_LIJN, **kwargs) -> go.Figure:
    store.put("cbs:85382NED", pd.DataFrame(rijen), store.KeyMeta(bron="cbs", dataset="85382NED"))
    _, fig = create_plot(data_key="cbs:85382NED", chart_type="line", x="Perioden", y=kolom, title="T", **kwargs)
    assert fig is not None
    return fig


def _astitel(fig: go.Figure) -> str:
    return fig.layout.yaxis.title.text or ""


def test_lijn_met_een_telling_begint_standaard_op_nul():
    fig = _cbs_lijn("Examenkandidaten_1")
    assert fig.layout.yaxis.rangemode == "tozero"
    assert AS_NIET_BIJ_NUL not in _astitel(fig)


def test_lijn_met_een_percentage_is_afgekapt_en_zegt_dat_op_de_as():
    fig = _cbs_lijn("GediplomeerdenRelatief_3")
    assert fig.layout.yaxis.rangemode is None
    assert AS_NIET_BIJ_NUL in _astitel(fig)


def test_lijn_zonder_eenheid_begint_standaard_op_nul():
    """Rijen zonder bron, een DUO-telling of een eigen rekenkolom: geen eenheid, dus de veilige basis."""
    _, fig = create_plot(_ROWS, "line", "jaar", "waarde", "T")
    assert fig is not None
    assert fig.layout.yaxis.rangemode == "tozero"
    assert AS_NIET_BIJ_NUL not in _astitel(fig)


def test_y_vanaf_nul_false_blijft_een_keuze_maar_staat_op_de_as():
    fig = _cbs_lijn("Examenkandidaten_1", y_vanaf_nul=False)
    assert fig.layout.yaxis.rangemode is None
    assert AS_NIET_BIJ_NUL in _astitel(fig)


def test_y_vanaf_nul_true_zet_ook_een_percentage_op_nul_zonder_aantekening():
    fig = _cbs_lijn("GediplomeerdenRelatief_3", y_vanaf_nul=True)
    assert fig.layout.yaxis.rangemode == "tozero"
    assert AS_NIET_BIJ_NUL not in _astitel(fig)


def test_een_lijn_door_nul_of_eronder_krijgt_geen_aantekening():
    """De as loopt dan al door 0: er valt niets af te kappen."""
    rijen = [
        {**rij, "GediplomeerdenRelatief_3": waarde} for rij, waarde in zip(_CBS_LIJN, (-1.5, 0.4, 2.0), strict=True)
    ]
    fig = _cbs_lijn("GediplomeerdenRelatief_3", rijen)
    assert AS_NIET_BIJ_NUL not in _astitel(fig)


def test_staven_en_spreiding_houden_hun_as_zonder_keuze():
    """Staven beginnen in Plotly al op 0; een spreidingsdiagram toont een verband, geen niveau."""
    _, staaf = create_plot(_ROWS, "bar", "jaar", "waarde", "T")
    _, spreiding = create_plot([{"a": 1, "b": 5}, {"a": 2, "b": 7}, {"a": 3, "b": 6}], "scatter", "a", "b", "T")
    assert staaf is not None and spreiding is not None
    assert staaf.layout.yaxis.rangemode is None and spreiding.layout.yaxis.rangemode is None
    assert AS_NIET_BIJ_NUL not in _astitel(staaf) + _astitel(spreiding)


def test_y_vanaf_nul_bij_liggende_staven_geldt_voor_de_waardeas():
    rijen = [{"instelling": f"Instelling {i} met een lange naam", "waarde": 100 + i} for i in range(6)]
    _, fig = create_plot(rijen, "bar", "instelling", "waarde", "T", y_vanaf_nul=True)
    assert fig is not None and fig.layout.xaxis.rangemode == "tozero"


# ── Een rij zonder categorienaam staat niet als "nan" op de as (#1016) ──
# Reaudit N07: "nan" stond als twaalfde hogeschool in de grafiek.

_LEGE_LABELS = {"", "nan", "none", "null"}


def _is_leeg_label(waarde) -> bool:
    if isinstance(waarde, str):
        return waarde.strip().casefold() in _LEGE_LABELS
    return waarde is None or (isinstance(waarde, float) and waarde != waarde)


def _labels(fig: go.Figure) -> list:
    """Elke categorie en elke waarde op een as of in een taart, plus de legendanamen."""
    reeksen = [getattr(t, as_, None) for t in fig.data for as_ in ("x", "y", "labels")]
    return [v for r in reeksen if r is not None for v in r] + [t.name for t in fig.data if t.name is not None]


def _rijen_met_naam(naam) -> list[dict]:
    return [{"naam": "A", "v": 3.5}, {"naam": "B", "v": 3.2}, {"naam": naam, "v": 3.85}]


@pytest.mark.parametrize("naam", [float("nan"), "nan", "None", "", None, " NULL ", "NaN"])
def test_staaf_zonder_naam_wordt_overgeslagen_en_geteld(naam):
    msg, fig = create_plot(_rijen_met_naam(naam), "bar", "naam", "v", "T")

    assert fig is not None
    assert not [v for v in _labels(fig) if _is_leeg_label(v)]
    assert list(fig.data[0].x) == ["A", "B"] and list(fig.data[0].y) == [3.5, 3.2]
    assert "1 rij zonder naam weggelaten" in msg
    assert "2 datapunten" in msg


def test_meerdere_rijen_zonder_naam_staan_als_aantal_in_de_melding():
    rijen = [*_rijen_met_naam(None), {"naam": "nan", "v": 1.0}]
    msg, _ = create_plot(rijen, "bar", "naam", "v", "T")
    assert "2 rijen zonder naam weggelaten" in msg


def test_een_rij_met_naam_maar_zonder_waarde_is_niet_getekend_en_staat_in_de_melding():
    rijen = [*_rijen_met_naam(float("nan")), {"naam": "C", "v": float("nan")}]
    msg, fig = create_plot(rijen, "bar", "naam", "v", "T")

    assert fig is not None
    assert list(fig.data[0].x) == ["A", "B"]
    assert "Weggelaten (waarde 0 of leeg): C." in msg
    assert "1 rij zonder naam weggelaten" in msg


def test_de_melding_noemt_nooit_een_leeg_label():
    rijen = [
        {"naam": "A", "v": 3.5},
        {"naam": "B", "v": 0},
        {"naam": float("nan"), "v": 0},
        {"naam": "None", "v": None},
        {"naam": "null", "v": 2.0},
    ]
    msg, _ = create_plot(rijen, "bar", "naam", "v", "T")

    assert "Weggelaten (waarde 0 of leeg): B." in msg
    assert "3 rijen zonder naam weggelaten" in msg
    for woord in ("nan", "None", "null"):
        assert woord not in msg.split()
        assert f"{woord}," not in msg and f"{woord}." not in msg


@pytest.mark.parametrize("chart_type", ["line", "pie"])
def test_lijn_en_taart_slaan_een_rij_zonder_naam_ook_over(chart_type):
    rijen = [{"jaar": "2020", "v": 1}, {"jaar": "2021", "v": 2}, {"jaar": "nan", "v": 3}, {"jaar": None, "v": 4}]
    msg, fig = create_plot(rijen, chart_type, "jaar", "v", "T")

    assert fig is not None
    assert not [v for v in _labels(fig) if _is_leeg_label(v)]
    assert "2 rijen zonder naam weggelaten" in msg


def test_lijn_met_groepen_houdt_een_ontbrekende_waarde_als_gat():
    rijen = [
        {"jaar": "2020", "v": 1, "g": "A"},
        {"jaar": "2021", "v": None, "g": "A"},
        {"jaar": "2022", "v": 3, "g": "A"},
        {"jaar": "2020", "v": 2, "g": "B"},
        {"jaar": "", "v": 5, "g": "B"},
    ]
    msg, fig = create_plot(rijen, "line", "jaar", "v", "T", color_by="g")

    assert fig is not None
    reeksen = {t.name: (list(t.x), list(t.y)) for t in fig.data}
    assert reeksen["A"] == (["2020", "2021", "2022"], [1, None, 3])
    assert reeksen["B"] == (["2020"], [2])
    assert "1 rij zonder naam weggelaten" in msg


@pytest.mark.parametrize("groep", [float("nan"), None, "nan", "None", ""])
def test_een_lege_groep_heet_onbekend_niet_nan(groep):
    rijen = [
        {"jaar": "2020", "v": 1, "g": "A"},
        {"jaar": "2021", "v": 2, "g": "A"},
        {"jaar": "2020", "v": 3, "g": groep},
    ]
    _, fig = create_plot(rijen, "bar", "jaar", "v", "T", color_by="g")

    assert fig is not None
    assert [t.name for t in fig.data] == ["A", "onbekend"]


def test_de_exportrijen_houden_de_rij_zonder_naam():
    rijen = _rijen_met_naam(None)
    _, fig = create_plot(rijen, "bar", "naam", "v", "T")
    assert fig is not None
    assert fig.layout.meta["data"] == rijen


def test_alleen_rijen_zonder_naam_geeft_een_melding_geen_lege_figuur():
    msg, fig = create_plot([{"naam": None, "v": 1}, {"naam": "nan", "v": 2}], "bar", "naam", "v", "T")
    assert fig is None
    assert "naam" in msg and "Geen grafiek" in msg


def test_een_echte_naam_die_op_een_leeg_woord_lijkt_blijft_staan():
    rijen = [{"naam": "Onbekend", "v": 1}, {"naam": "Nanotech", "v": 2}, {"naam": "Geen", "v": 3}]
    msg, fig = create_plot(rijen, "bar", "naam", "v", "T")
    assert fig is not None
    assert sorted(fig.data[0].x) == ["Geen", "Nanotech", "Onbekend"]
    assert "zonder naam" not in msg


# --- #1517: leesbare astitels bij de Studiekeuzedatabase -------------------------------------------------------------


@pytest.fixture
def skdb_proefexport(monkeypatch):
    """get_studiekeuze op de synthetische export van onderwijsbronnen.skdb, zonder netwerk en zonder sleutel."""
    from onderwijsbronnen import skdb
    from onderwijsbronnen.skdb import proefbestand

    from tools import studiekeuze

    monkeypatch.setattr(skdb, "haal_op", lambda *a, **k: proefbestand.standaard())
    studiekeuze._export.cache_clear()
    yield studiekeuze
    studiekeuze._export.cache_clear()


def _titels(fig: go.Figure) -> list[str]:
    return [t for t in (fig.layout.xaxis.title.text, fig.layout.yaxis.title.text, fig.layout.legend.title.text) if t]


def test_een_skdb_as_heet_doorstroom_naar_jaar_2_en_niet_naar_de_kolom(skdb_proefexport):
    """#1517: de astitel was "doorstroom_jaar2_pct"."""
    key = json.loads(skdb_proefexport.get_studiekeuze(opleiding="ICT"))["data_key"]
    _, fig = create_plot(data_key=key, chart_type="bar", x="instelling", y="doorstroom_jaar2_pct", title="Doorstroom")
    assert fig is not None
    assert "Doorstroom naar jaar 2 (%)" in _titels(fig)
    assert not any("_" in t for t in _titels(fig))


@pytest.mark.parametrize(
    ("args", "x", "groep"),
    [
        ({"opleiding": "ICT"}, "instelling", "vorm"),
        ({"weergave": "studie", "opleiding": "ICT"}, "vorm", None),
        ({"weergave": "doorstroom_mbo_hbo", "mbo_opleiding": "verpleeg"}, "hbo_studie", "mbo_opleiding"),
        ({"weergave": "doorstroom_bachelor_master", "opleiding": "56604"}, "master", None),
        ({"weergave": "numerus_fixus", "instelling": "21PB"}, "studiejaar", "voertaal"),
        ({"weergave": "toelating", "opleiding": "ICT"}, "opleiding", None),
        ({"weergave": "vergelijking", "opleiding": "ICT"}, "instelling", "vorm"),
    ],
)
def test_geen_as_of_legendatitel_van_een_skdb_grafiek_heeft_een_underscore(skdb_proefexport, args, x, groep):
    """#1517: voor elke getalkolom van elke weergave van get_studiekeuze een leesbare as- en legendatitel."""
    key = json.loads(skdb_proefexport.get_studiekeuze(**args))["data_key"]
    df = store.get(key)
    getallen = [k for k in df.columns if pd.api.types.is_numeric_dtype(df[k]) and df[k].notna().any() and k != x]
    assert getallen
    for y in getallen:
        _, fig = create_plot(data_key=key, chart_type="bar", x=x, y=y, title="T", color_by=groep)
        if fig is None:  # één datapunt: geen grafiek, dus ook geen titel
            continue
        assert not any("_" in t for t in _titels(fig)), (y, _titels(fig))


# --- #1604: een staafgrafiek van LCSK-cijfers is geen ranglijst -------------------------------------------------------


def _staven(fig: go.Figure) -> tuple[list, list]:
    """(categorieën, waarden) van de eerste reeks, staand of liggend."""
    trace = fig.data[0]
    if trace.orientation == "h":
        return list(trace.y), list(trace.x)
    return list(trace.x), list(trace.y)


def test_staven_van_een_skdb_tabel_houden_de_volgorde_van_de_tabel(skdb_proefexport):
    """#1604: een vergelijking op naam werd in de grafiek een ranglijst, aflopend op het cijfer. Op naam: de HU (3,61)
    staat vóór de Proefhogeschool (4,2), zoals in de tabel; de uitkomst meldt geen sortering."""
    key = json.loads(skdb_proefexport.get_studiekeuze(weergave="vergelijking", opleiding="ICT", vorm="voltijd"))[
        "data_key"
    ]
    assert key.startswith("skdb:")
    msg, fig = create_plot(data_key=key, chart_type="bar", x="instelling", y="nse_oordeel", title="NSE")
    assert fig is not None
    namen, waarden = _staven(fig)
    assert namen == ["Hogeschool Utrecht", "Proefhogeschool Particulier"]
    assert waarden == [3.61, 4.2]
    assert "Op waarde gesorteerd" not in msg and "aflopend" not in msg
    assert "volgorde van de rijen in de tabel" in msg


def test_een_skdb_rij_zonder_waarde_blijft_een_lege_staaf_en_staat_in_de_uitkomst(skdb_proefexport):
    """#1604: een lege waarde viel weg ("Weggelaten (waarde 0 of leeg)"); in de tabel staat de rij er wel, leeg."""
    key = json.loads(skdb_proefexport.get_studiekeuze(weergave="vergelijking", opleiding="ICT", vorm="voltijd"))[
        "data_key"
    ]
    msg, fig = create_plot(data_key=key, chart_type="bar", x="instelling", y="doorstroom_jaar2_pct", title="Doorstroom")
    assert fig is not None
    namen, waarden = _staven(fig)
    assert namen == ["Hogeschool Utrecht", "Proefhogeschool Particulier"]
    assert waarden[0] == 70.0 and (waarden[1] is None or waarden[1] != waarden[1])
    assert "Weggelaten" not in msg
    assert "Zonder waarde (lege staaf, ook leeg in de tabel): Proefhogeschool Particulier." in msg


def test_staven_van_een_andere_bron_staan_nog_op_waarde():
    """#894 blijft: buiten de Studiekeuzedatabase staat een staafgrafiek over één meetwaarde aflopend."""
    key = "cbs:proef_1604"
    store.put(key, pd.DataFrame([{"naam": "A", "v": 1.0}, {"naam": "B", "v": 3.0}, {"naam": "C", "v": None}]))
    msg, fig = create_plot(data_key=key, chart_type="bar", x="naam", y="v", title="T")
    assert fig is not None
    assert _staven(fig) == (["B", "A"], [3.0, 1.0])
    assert "Op waarde gesorteerd, aflopend. Weggelaten (waarde 0 of leeg): C." in msg
    assert "volgorde van de rijen" not in msg


def test_een_selectie_op_een_skdb_tabel_houdt_ook_de_volgorde_van_de_tabel():
    """Een afgeleide key (query_data, run_analysis) erft bron skdb: ook die grafiek is geen ranglijst (#1604)."""
    key = "query:proef_1604"
    rijen = [{"naam": "A", "v": 1.0}, {"naam": "B", "v": 3.0}]
    store.put(key, pd.DataFrame(rijen), store.KeyMeta(bron="skdb", dataset="skdb:studiekeuzedatabase"))
    msg, fig = create_plot(data_key=key, chart_type="bar", x="naam", y="v", title="T")
    assert fig is not None
    assert _staven(fig) == (["A", "B"], [1.0, 3.0])
    assert "Op waarde gesorteerd" not in msg
