"""Het voorbehoud bij een getal dat een ondergrens is, staat in de antwoordtekst zelf (#1438).

Q11: hbo-studenten per sector. Economie, Techniek en Onderwijs hebben elk een onderdrukte cel (-1) in hun groep; hun
totalen zijn een ondergrens. Dat stond alleen in de grafiek, de CSV en de Ondergrens-regel onderaan: wie de kernzin of
de tabel kopieerde, verloor het. Code zet nu "ten minste" in de zin en "≥" in de tabelcel, uit dezelfde binding per
getal als de Ondergrens-regel.
"""

import importlib
import json

import pandas as pd
import pytest

from agent.citaties import citaties
from agent.controleoverzicht import overzicht
from agent.loop import LoopResult
from agent.ondergrenstekst import met_ondergrens
from agent.telling import telling_blok
from tools import duo, store
from tools.analysis import run_analysis
from tools.query import query_data
from tools.schemas import TOOL_QUERY_DATA
from tools.store import KeyMeta

_BRON = "duo:p01hoinges:0"

_ZIN = (
    "In 2023 stonden er 152.510 studenten in Economie, 88.863 in Techniek, 59.583 in Onderwijs "
    "en 71.204 in Gezondheidszorg."
)
_TABEL = (
    "| Sector | Studenten |\n"
    "|---|---:|\n"
    "| Economie | 152.510 |\n"
    "| Techniek | 88.863 |\n"
    "| Onderwijs | 59.583 |\n"
    "| Gezondheidszorg | 71.204 |"
)
_ANTWOORD = f"{_ZIN}\n\n{_TABEL}\n\nEconomie is de grootste sector."


@pytest.fixture(autouse=True)
def _store():
    store.clear()
    yield
    store.clear()


def _per_sector() -> str:
    """query_data(group_by=ONDERDEEL, aggregate=sum) op p01hoinges-achtige rijen; Gezondheidszorg zonder -1."""
    df = pd.DataFrame(
        {
            "ONDERDEEL": ["Economie"] * 3 + ["Techniek"] * 3 + ["Onderwijs"] * 3 + ["Gezondheidszorg"] * 2,
            "AANTAL": [100000, 52510, -1, 80000, 8863, -1, 50000, 9583, -1, 60000, 11204],
        }
    )
    store.put(_BRON, df, KeyMeta(bron="duo", dataset="p01hoinges"))
    return query_data(_BRON, group_by=["ONDERDEEL"], aggregate={"AANTAL": "sum"})


def _steps() -> list[tuple[str, str]]:
    return [(TOOL_QUERY_DATA, _per_sector())]


def test_q11_kernzin_krijgt_ten_minste_bij_de_onderdrukte_sectoren():
    tekst = met_ondergrens(_ZIN, [_per_sector()])

    assert "ten minste 152.510" in tekst
    assert "ten minste 88.863" in tekst
    assert "ten minste 59.583" in tekst
    assert "en 71.204 in Gezondheidszorg" in tekst
    assert tekst.count("ten minste") == 3


def test_q11_tabelcel_krijgt_het_teken():
    tekst = met_ondergrens(_TABEL, [_per_sector()])

    assert "| Economie | ≥ 152.510 |" in tekst
    assert "| Techniek | ≥ 88.863 |" in tekst
    assert "| Onderwijs | ≥ 59.583 |" in tekst
    assert "| Gezondheidszorg | 71.204 |" in tekst
    assert "ten minste" not in tekst


def test_q11_via_de_antwoordtekst_van_de_app():
    run_module = importlib.import_module("agent.run")  # agent.run is ook de naam van de functie
    result = LoopResult(text=_ANTWOORD, steps=_steps())

    tekst = run_module._antwoordtekst(result, result.text, [], [])

    for getal in ("152.510", "88.863", "59.583"):
        assert f"ten minste {getal}" in tekst
        assert f"| ≥ {getal} |" in tekst
    assert "en 71.204 in Gezondheidszorg" in tekst and "| Gezondheidszorg | 71.204 |" in tekst
    assert "Ondergrens" in tekst


def test_een_engels_antwoord_krijgt_geen_teken():
    run_module = importlib.import_module("agent.run")
    engels = "In 2023 there were 152,510 students in Economics and 71,204 in Health care."
    result = LoopResult(text=engels, steps=_steps())

    tekst = run_module._antwoordtekst(result, result.text, [], [])

    assert "ten minste" not in tekst and "at least" not in tekst and "≥" not in tekst


@pytest.mark.parametrize(
    "voorbehoud",
    ["ten minste 152.510", "minstens 152.510", "ruim 152.510", "≥ 152.510", "Ten minste **152.510**", "≥152.510"],
)
def test_geen_dubbel_voorbehoud(voorbehoud):
    zin = f"Economie telde {voorbehoud} studenten."
    cel = f"| Economie | {voorbehoud} |"

    assert met_ondergrens(zin, [_per_sector()]) == zin
    assert met_ondergrens(cel, [_per_sector()]) == cel


def test_aan_het_begin_van_een_zin_of_opsommingspunt_met_hoofdletter():
    tekst = met_ondergrens("Per sector:\n- 152.510 in Economie. 88.863 in Techniek.", [_per_sector()])

    assert tekst == "Per sector:\n- Ten minste 152.510 in Economie. Ten minste 88.863 in Techniek."


def test_het_getal_zelf_en_de_rest_van_de_tekst_veranderen_niet():
    tekst = met_ondergrens(_ANTWOORD, [_per_sector()])

    assert tekst.replace("ten minste ", "").replace("≥ ", "") == _ANTWOORD


# --- Geen teken zonder binding aan één selectie of rij (CH-07) ---


def _selectie(naam: str, aantallen: list[int], onderdrukt: int = 0) -> str:
    """Een afgeleide key zoals query_data hem maakt, met `onderdrukt` cellen met -1 (zoals test_telling_eindselectie)."""
    bron = "duo:p01mboinschr:0"
    if store.meta(bron) is None:
        store.put(bron, pd.DataFrame({"AANTAL": [1]}), KeyMeta(bron="duo", dataset="p01mboinschr"))
    key = f"{bron}:{naam}"
    store.derive(bron, key, pd.DataFrame({"JAAR": [2023] * len(aantallen), "AANTAL": aantallen}))
    duo.record_sentinel_cells(key, pd.DataFrame({"AANTAL": [1] * onderdrukt + [0] * (len(aantallen) - onderdrukt)}))
    return json.dumps({"data_key": key, "rijen": store.get(key).to_dict(orient="records")})


def test_ch07_getal_in_een_onderdrukte_en_een_exacte_selectie_krijgt_geen_teken():
    utrecht = _selectie("utrecht", [52000, 17341], onderdrukt=1)
    roc = _selectie("roc", [17341])
    zin = "Dat waren er 17.341."

    assert met_ondergrens(zin, [utrecht, roc]) == zin
    # De Ondergrens-regel blijft zoals hij was.
    assert "Ondergrens" not in telling_blok([utrecht, roc], zin)


def test_twijfel_tussen_twee_onderdrukte_selecties_geeft_geen_teken_maar_wel_de_ondergrensregel():
    a = _selectie("a", [52000, 17341], onderdrukt=1)
    b = _selectie("b", [9000, 17341], onderdrukt=1)
    zin = "Dat waren er 17.341."

    assert met_ondergrens(zin, [a, b]) == zin
    assert "Ondergrens" in telling_blok([a, b], zin)


def test_een_losse_rij_zonder_groepering_is_een_exacte_broncel():
    df = pd.DataFrame({"INSTELLINGSNAAM": ["A", "B", "C"], "JAAR": [2023] * 3, "AANTAL": [5000, 7000, -1]})
    store.put("duo:p01hoinges:2", df, KeyMeta(bron="duo", dataset="p01hoinges"))
    rijen = query_data("duo:p01hoinges:2", filters={"JAAR": 2023})
    tekst = "| Instelling | Studenten |\n|---|---:|\n| A | 5.000 |\n| B | 7.000 |"

    assert met_ondergrens(tekst, [rijen]) == tekst


def test_de_som_van_een_analyse_op_een_onderdrukte_selectie_is_een_ondergrens():
    roc = _selectie("roc", [17000, 341], onderdrukt=1)
    som = run_analysis(code="result = int(df['AANTAL'].sum())", data_key=json.loads(roc)["data_key"])
    assert isinstance(som, str)

    assert met_ondergrens("In totaal 17.341 studenten.", [som]) == "In totaal ten minste 17.341 studenten."


def test_de_ondergrensregel_blijft_gelijk_met_het_teken_in_de_tekst():
    resultaten = [_per_sector()]
    getekend = met_ondergrens(_ANTWOORD, resultaten)

    assert getekend != _ANTWOORD
    assert telling_blok(resultaten, getekend) == telling_blok(resultaten, _ANTWOORD)
    assert "Ondergrens" in telling_blok(resultaten, getekend)


# --- Citaties en controles veranderen niet ---


def test_citaties_en_getoetste_getallen_zijn_gelijk_met_en_zonder_teken():
    steps = _steps()
    getekend = met_ondergrens(_ANTWOORD, [r for _, r in steps])
    zonder, met = citaties(_ANTWOORD, steps), citaties(getekend, steps)

    assert len(met) == len(zonder) == 8
    assert [c["getal"] for c in met] == [c["getal"] for c in zonder]
    assert met == zonder
    assert overzicht({}, getekend, met, 0, 0)["getallen"] == overzicht({}, _ANTWOORD, zonder, 0, 0)["getallen"]
