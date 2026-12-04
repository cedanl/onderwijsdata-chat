"""De conclusie van een rapport schrijft getallen zoals tekst en grafiek: 248.930, niet 248930 (BEV-10).

Dezelfde functie als het chatantwoord (`agent.getalnotatie.nl_notatie`, #236, #445), met dezelfde
taalregel: een Engelse conclusie houdt de notatie van het model (#326).
"""

import json

import plotly.graph_objects as go
import plotly.io as pio
import pytest

from agent.report import _parse_spec_from_response
from agent.report_checks import report_problems

_RESULT = json.dumps({"rijen": [{"STUDIEJAAR": 2022, "AANTAL": 248930}, {"STUDIEJAAR": 2023, "AANTAL": 230450}]})
_FIGURE = pio.to_json(go.Figure(go.Bar(x=[2022, 2023], y=[248930, 230450])))


def _conclusie(conclusie: str) -> str:
    antwoord = json.dumps({"onderzoeksvraag": "Hoeveel studenten?", "beantwoordt": ["Aantal"], "conclusie": conclusie})
    return _parse_spec_from_response(antwoord, [_FIGURE], {"topic": "Hoeveel studenten?"}).conclusie


@pytest.mark.parametrize(
    "geschreven",
    [
        "Het aantal studenten daalde van 248930 in 2022 naar 230450 in 2023.",
        "Het aantal studenten daalde van 248 930 in 2022 naar 230 450 in 2023.",
    ],
)
def test_conclusie_krijgt_duizendtalpunten(geschreven):
    assert _conclusie(geschreven) == "Het aantal studenten daalde van 248.930 in 2022 naar 230.450 in 2023."


def test_jaren_codes_en_decimalen_volgen_nl_notatie():
    conclusie = _conclusie(
        "In 2023 telde dataset 85423NED voor CROHO 34479 in totaal 12345 studenten, gemiddeld 6.4 per groep."
    )
    assert conclusie == (
        "In 2023 telde dataset 85423NED voor CROHO 34479 in totaal 12.345 studenten, gemiddeld 6,4 per groep."
    )


def test_engelse_conclusie_blijft_zoals_het_model_haar_schreef():
    engels = "The number of students fell from 248930 in 2022 to 230450 in 2023, which is a clear decline."
    assert _conclusie(engels) == engels


def test_grondingscontrole_leest_de_omgezette_conclusie():
    antwoord = json.dumps(
        {
            "onderzoeksvraag": "Hoeveel studenten?",
            "beantwoordt": ["Aantal studenten per jaar"],
            "conclusie": "Het aantal studenten daalde van 248930 in 2022 naar 230450 in 2023.",
        }
    )
    spec = _parse_spec_from_response(antwoord, [_FIGURE], {"topic": "Hoeveel studenten?"})
    assert "248.930" in spec.conclusie
    assert report_problems(spec, [_FIGURE], [_RESULT]) == []


# De toelichting bij een grafiek en de lijsten beantwoordt/beantwoordt_niet volgen de conclusie (#1413).


def _spec(toelichting: str, beantwoordt: list[str] | None = None, beantwoordt_niet: list[str] | None = None):
    response = json.dumps(
        {
            "beantwoordt": beantwoordt or [],
            "beantwoordt_niet": beantwoordt_niet or [],
            "visualisaties": [{"titel": "Instroom", "toelichting": toelichting}],
            "conclusie": "",
        }
    )
    return _parse_spec_from_response(response, ['{"data":[],"layout":{}}'], {"topic": "Instroom"}, met_voorbehoud=False)


def test_toelichting_bij_een_grafiek_krijgt_de_punt():
    spec = _spec("De instroom was 11337 in 2023/24.")
    assert spec.visualisaties[0]["toelichting"] == "De instroom was 11.337 in 2023/24."


def test_beantwoordt_en_beantwoordt_niet_krijgen_de_punt():
    spec = _spec("", beantwoordt=["Het aantal van 3303 studenten"], beantwoordt_niet=["De groep van 3303 studenten"])
    assert spec.beantwoordt == ["Het aantal van 3.303 studenten"]
    assert spec.beantwoordt_niet == ["De groep van 3.303 studenten"]


def test_jaartallen_in_de_toelichting_blijven_staan():
    spec = _spec("De instroom steeg tussen 2019/20 en 2023/24, en in 2025 daalt hij.")
    assert spec.visualisaties[0]["toelichting"] == "De instroom steeg tussen 2019/20 en 2023/24, en in 2025 daalt hij."


def test_engelse_toelichting_houdt_de_notatie_van_het_model():
    tekst = "The number of students was 11337 in 2023/24, and it is still growing for the institution."
    assert _spec(tekst).visualisaties[0]["toelichting"] == tekst
