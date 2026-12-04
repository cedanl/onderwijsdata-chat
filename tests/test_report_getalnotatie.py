"""Het rapport heeft overal de Nederlandse getalnotatie van de conclusie, niet alleen in de conclusie (#1413)."""

import json

from agent.report import _parse_spec_from_response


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


def test_jaartallen_blijven_staan():
    spec = _spec("De instroom steeg tussen 2019/20 en 2023/24, en in 2025 daalt hij.")
    assert spec.visualisaties[0]["toelichting"] == "De instroom steeg tussen 2019/20 en 2023/24, en in 2025 daalt hij."


def test_engelse_toelichting_houdt_de_notatie_van_het_model():
    tekst = "The number of students was 11337 in 2023/24, and it is still growing for the institution."
    assert _spec(tekst).visualisaties[0]["toelichting"] == tekst
