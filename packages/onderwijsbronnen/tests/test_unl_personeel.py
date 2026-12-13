"""De rekenstappen van WOPI in het pakket (#936, #1682): sommen per jaar over de records, per groep van de uitsplitsing.

De app (get_wo_personeel, het dashboard Mijn instelling) en de snippet roepen `personeel_per_jaar` aan; de pariteit met
de app bewaakt tests/test_snippet_pariteit.py in de repo. Hier op kleine synthetische records en op het proefbestand.
"""

import math

import pandas as pd
import pytest

from onderwijsbronnen import unl
from onderwijsbronnen.unl import proefbestand


def _functie() -> pd.DataFrame:
    rijen = [
        (2024, "HGL", "vast", 10.004),
        (2024, "OBP", "tijdelijk", 5.0),
        (2024, "PROM", "onbekend", 2.0),
        (2025, "HGL", "vast", 11.0),
        (2025, "UD", "tijdelijk", 3.333),
        (2025, "OBP", "vast", 6.0),
    ]
    return pd.DataFrame(
        [{"jaar": j, "brin": "21PD", "functie": f, "aanstelling": a, "fte": fte} for j, f, a, fte in rijen]
    )


@pytest.mark.parametrize(
    ("gezo", "uitsplitsing", "vanaf"),
    [("excl", "geen", None), ("incl", "geen", 2006), ("excl", "vast_tijdelijk", 2003), ("incl", "vast_tijdelijk", 2006)],
)
def test_de_reeks_begint_na_de_breuk(gezo, uitsplitsing, vanaf):
    assert unl.reeks_vanaf(gezo, uitsplitsing) == vanaf


def test_wetenschappelijk_personeel_en_obp_naast_het_totaal():
    uit = unl.personeel_per_jaar(_functie(), "fte", "wp_obp")
    assert list(uit.columns) == ["jaar", "totaal", "obp", "wetenschappelijk_personeel"]
    assert uit.to_dict("records") == [
        {"jaar": 2024, "totaal": 17.0, "obp": 5.0, "wetenschappelijk_personeel": 12.0},
        {"jaar": 2025, "totaal": 20.33, "obp": 6.0, "wetenschappelijk_personeel": 14.33},
    ]


def test_het_totaal_is_de_som_over_de_records_niet_over_de_groepen():
    uit = unl.personeel_per_jaar(_functie(), "fte", "functie")
    assert uit.loc[uit["jaar"] == 2024, "totaal"].item() == 17.0
    assert uit.loc[uit["jaar"] == 2024, "UD"].item() == 0  # een groep zonder records in dat jaar is 0, niet leeg


def test_vast_tijdelijk_met_het_aandeel_zonder_de_restpost():
    uit = unl.personeel_per_jaar(_functie(), "fte", "vast_tijdelijk")
    eerste = uit[uit["jaar"] == 2024].iloc[0]
    assert eerste["onbekend"] == 2.0
    # Over de afgeronde fte: 5,00 tijdelijk van 10,00 vast plus 5,00 tijdelijk.
    assert eerste["aandeel_tijdelijk_procent"] == round(100 * 5 / 15, 1)


def test_zonder_bekende_aanstelling_is_het_aandeel_leeg():
    records = _functie()
    records.loc[records["jaar"] == 2024, "aanstelling"] = "onbekend"  # 2024 alleen de restpost
    uit = unl.personeel_per_jaar(records, "fte", "vast_tijdelijk")
    assert math.isnan(uit["aandeel_tijdelijk_procent"].iloc[0])
    assert uit["aandeel_tijdelijk_procent"].iloc[1] == round(100 * 3.33 / 20.33, 1)


def test_geslacht_met_de_vrouwen_uit_een_eigen_tabel():
    vrouwen = _functie().iloc[[0, 1]]  # alleen 2024
    uit = unl.personeel_per_jaar(_functie(), "fte", "geslacht", vrouwen=vrouwen)
    assert uit["vrouwen"].tolist() == [15.0, 0.0]
    assert uit["aandeel_vrouwen_procent"].tolist() == [round(100 * 15.004 / 17.004, 1), 0.0]


def test_personen_zijn_hele_getallen():
    personen = pd.DataFrame(
        [{"jaar": 2025, "brin": "21PD", "leeftijd": leeftijd, "personen": n} for leeftijd, n in (("<25", 3), ("25-34", 4))]
    )
    uit = unl.personeel_per_jaar(personen, "personen", "leeftijd")
    assert uit.to_dict("records") == [{"jaar": 2025, "totaal": 7, "25-34": 4, "<25": 3}]
    assert all(str(t).startswith("int") for t in uit.dtypes)


def test_een_onbekende_uitsplitsing_is_een_fout():
    with pytest.raises(ValueError, match="onbekende uitsplitsing"):
        unl.personeel_per_jaar(_functie(), "fte", "hoop")


def test_op_het_proefbestand_is_landelijk_de_som_van_de_universiteiten():
    wopi = unl.lees(*proefbestand.standaard())
    records = wopi.frame("functie", "excl", "totaal")
    jongste = records["jaar"].max()
    landelijk = unl.personeel_per_jaar(records[records["jaar"] == jongste], "fte")
    per_instelling = [
        unl.personeel_per_jaar(records[(records["jaar"] == jongste) & (records["brin"] == brin)], "fte")["totaal"].item()
        for brin in records.loc[records["jaar"] == jongste, "brin"].unique()
    ]
    assert landelijk["totaal"].item() == pytest.approx(sum(per_instelling), abs=0.01 * len(per_instelling))
    assert landelijk["totaal"].item() == round(records.loc[records["jaar"] == jongste, "fte"].sum(), 2)
