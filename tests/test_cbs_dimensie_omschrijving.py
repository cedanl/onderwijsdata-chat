"""De CBS-omschrijving van een dimensiewaarde bereikt het model (#1494).

T001038 in 85421NED heet 'Totaal mannen en vrouwen'; dat dit ook 'geslacht onbekend' omvat, staat alleen in de
Description. get_cbs_dimension gaf alleen de titel, en het model schreef dat er geen omschrijving was.
"""

import json
from unittest.mock import patch

import pytest

from tools import cbs
from tools.cbs import get_cbs_dimension

pytestmark = pytest.mark.usefixtures("zonder_scopegrens")

_GESLACHT = [
    {
        "Key": "T001038",
        "Title": "Totaal mannen en vrouwen",
        "Description": "Totaal mannen en vrouwen, inclusief geslacht onbekend.",
    },
    {"Key": "3000", "Title": "Mannen", "Description": ""},
    {"Key": "4000", "Title": "Vrouwen", "Description": None},
    {"Key": "5000", "Title": "Onbekend", "Description": " Onbekend. "},
    {"Key": "6000", "Title": "Anders"},
]


def _dimensie(rijen: list[dict], naam: str = "Geslacht") -> dict:
    cbs._dimension_rows.cache_clear()
    with patch("tools.cbs.get", return_value=rijen):
        return json.loads(get_cbs_dimension("85421NED", naam))


def test_de_omschrijving_van_het_totaal_komt_mee():
    waarden = _dimensie(_GESLACHT)

    assert waarden["T001038"] == {
        "titel": "Totaal mannen en vrouwen",
        "omschrijving": "Totaal mannen en vrouwen, inclusief geslacht onbekend.",
    }


def test_zonder_lege_of_aan_de_titel_gelijke_omschrijving_blijft_het_een_titel():
    waarden = _dimensie(_GESLACHT)

    assert waarden["3000"] == "Mannen"
    assert waarden["4000"] == "Vrouwen"
    assert waarden["5000"] == "Onbekend"
    assert waarden["6000"] == "Anders"


def test_een_status_krijgt_alleen_een_omschrijving_als_die_er_is():
    perioden = [
        {"Key": "2024SJ00", "Title": "2024/'25", "Description": "", "Status": "Definitief"},
        {"Key": "2025SJ00", "Title": "2025/'26", "Description": "Voorlopige cijfers", "Status": "Voorlopig"},
    ]

    waarden = _dimensie(perioden, "Perioden")

    assert waarden["2024SJ00"] == {"titel": "2024/'25", "status": "Definitief"}
    assert waarden["2025SJ00"] == {"titel": "2025/'26", "omschrijving": "Voorlopige cijfers", "status": "Voorlopig"}


def test_een_omschrijving_over_meer_regels_wordt_een_regel():
    rijen = [
        {"Key": "A1", "Title": "Wo", "Description": "Wetenschappelijk onderwijs.\r\n\r\nInclusief open universiteit."}
    ]

    assert _dimensie(rijen, "Onderwijssoort")["A1"]["omschrijving"] == (
        "Wetenschappelijk onderwijs. Inclusief open universiteit."
    )


def test_toolbeschrijving_noemt_titel_en_omschrijving():
    from tools.schemas import TOOL_GET_CBS_DIMENSION, TOOL_SCHEMAS

    [schema] = [s for s in TOOL_SCHEMAS if s["function"]["name"] == TOOL_GET_CBS_DIMENSION]
    assert "code → titel en omschrijving" in schema["function"]["description"]
    doc = get_cbs_dimension.__doc__
    assert doc is not None
    assert "code → titel en omschrijving" in doc.lower()
