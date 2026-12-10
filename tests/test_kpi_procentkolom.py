"""compute_kpi op een percentagekolom en op een eigen kolom met gehele jaartallen (#1496, #1497).

#1496: `max_rise` op `groei_pct` gaf "+10" zonder eenheid; het antwoord las dat als een jaarlijkse stijging van 9,8%.
Het is een verschil tussen twee percentages: procentpunt. #1497: `van`/`tot` op een eigen int-kolom STARTJAAR van een
CBS-keten gaf "Geen rijen tussen 2015 en 2024", terwijl de rijen er waren.
"""

import json

import pandas as pd
import pytest

from tools import cbs, kpi, periode, store
from tools.kpi import compute_kpi

# CBS 85421NED, wo, alle totalen: de instroom per startjaar en de groei ten opzichte van het jaar ervoor.
_INSTROOM = pd.DataFrame(
    {
        "STARTJAAR": [2017, 2018, 2019, 2020, 2021],
        "Totaal": [70560, 71790, 73030, 81430, 80000],
        "groei_pct": [None, 1.74, 1.73, 11.50, -1.76],
    }
)


@pytest.fixture(autouse=True)
def _data():
    store.clear()
    store.put("analysis:instroom", _INSTROOM, store.KeyMeta(bron="cbs", dataset="85421NED"))
    yield
    store.clear()
    cbs.clear_dimensions()


def _kpi(**kwargs) -> dict:
    return json.loads(compute_kpi("analysis:instroom", sort_column="STARTJAAR", label="Instroom wo", **kwargs))


# --- #1496 ---


@pytest.mark.parametrize("metric", ["max_rise", "max_drop", "delta"])
def test_een_verschil_op_een_pct_kolom_noemt_procentpunt(metric):
    result = _kpi(value_column="groei_pct", metric=metric)

    assert "procentpunt" in result["value"]
    assert isinstance(result["raw"], float)
    assert "pct_change" in result["let_op"] and "max_rise" in result["let_op"]


def test_max_rise_op_een_pct_kolom_houdt_het_getal_in_raw():
    result = _kpi(value_column="groei_pct", metric="max_rise")

    assert result["value"] == "+10 procentpunt"
    assert result["raw"] == pytest.approx(11.50 - 1.73)
    assert result["tussen"] == ["2019", "2020"]


def test_een_kolom_met_eenheid_procent_bij_cbs_noemt_ook_procentpunt():
    df = pd.DataFrame({"Perioden": ["2019SJ00", "2020SJ00"], "Slaagpercentage_1": [70.0, 73.0]})
    store.put("cbs:85000NED", df, store.KeyMeta(bron="cbs", dataset="85000NED", periodekolom="Perioden"))
    cbs.register_units("85000NED", {"Slaagpercentage_1": "%"})

    result = json.loads(compute_kpi("cbs:85000NED", "Slaagpercentage_1", "delta", sort_column="Perioden"))

    assert result["value"] == "+3 procentpunt"


def test_de_grootste_stijging_op_de_telkolom_blijft_zonder_eenheid():
    result = _kpi(value_column="Totaal", metric="max_rise")

    assert result["value"] == "+8.400"
    assert "let_op" not in result


def test_pct_change_op_de_telkolom_geeft_de_procentuele_stijging():
    result = _kpi(value_column="Totaal", metric="pct_change", van=2019, tot=2020)

    assert result["value"] == "+11,5%"


def test_last_op_een_pct_kolom_is_geen_verschil():
    result = _kpi(value_column="groei_pct", metric="last")

    assert "procentpunt" not in result["value"] and "let_op" not in result


# --- #1497 ---


def test_reeks_op_een_int_jaarkolom_bij_cbs_geeft_de_rijen():
    df = pd.DataFrame({"STARTJAAR": list(range(2013, 2022)), "Totaal": list(range(9))})

    reeks = kpi._reeks(df, "STARTJAAR", 2015, 2019, "cbs")

    assert isinstance(reeks, pd.DataFrame)
    assert len(reeks) == 5


def test_compute_kpi_op_een_analysis_key_van_cbs_met_van_en_tot():
    result = _kpi(value_column="Totaal", metric="delta", van=2018, tot=2020)

    assert result["value"] == "+9.640"
    assert result["bron"]["aantal_waarden"] == 3


def test_een_cbs_kalenderjaar_telt_nog_steeds_niet_als_schooljaar():
    assert periode.startjaar("cbs", "2015JJ00") is None
    assert periode.startjaar("cbs", 2015) is None

    df = pd.DataFrame({"Perioden": ["2015JJ00", "2016JJ00"], "Totaal": [1, 2]})
    assert isinstance(kpi._reeks(df, "Perioden", 2015, 2016, "cbs"), str)


def test_een_jaartal_als_tekst_bij_cbs_blijft_geen_schooljaar():
    df = pd.DataFrame({"Perioden": ["2015", "2016"], "Totaal": [1, 2]})

    assert isinstance(kpi._reeks(df, "Perioden", 2015, 2016, "cbs"), str)
