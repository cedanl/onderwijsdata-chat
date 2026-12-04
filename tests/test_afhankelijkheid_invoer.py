"""De getallen van de invoer zijn dezelfde als die uit de JSON van de hele tabel, maar goedkoper (#1446).

De oude vorm serialiseerde elke invoertabel met `to_json` en liep er een regex over: op vijf DUO-jaarbestanden 9 s.
Nu alleen de rijen waarin een kolom een waarde voor het eerst heeft, en een tabel die als df en als tabel meegaat
één keer. De uitkomst moet gelijk blijven: een getal dat in de invoer staat, telt als bewijs (fail-closed).
"""

import datetime as dt
import random
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from tools import afhankelijkheid
from tools.afhankelijkheid import _getallen, _invoergetallen, _uit_frame


def _oud(frame: object) -> set[Decimal]:
    """De oude `_uit_frame`, letterlijk: de JSON van de hele tabel."""
    if not isinstance(frame, pd.DataFrame):
        return set()
    tekst = frame.to_json(orient="values", default_handler=str)
    assert tekst is not None  # zonder pad geeft to_json de tekst
    return _getallen(tekst)


def _gemengd(rng: random.Random, rijen: int) -> pd.DataFrame:
    """Gemengde kolommen: int, float met NaN en grote of kleine waarden, tekst met getallen en niet-ASCII, datums,
    bool, categorie, en een object-kolom waarin True, 1, 1.0, None, Decimal en tekst door elkaar staan."""

    def kies(waarden: list) -> list:
        return [rng.choice(waarden) for _ in range(rijen)]

    return pd.DataFrame(
        {
            "INT": kies([-1, 0, 5, 17, 2021, 987654]),
            "FLOAT": kies([float("nan"), 0.1 + 0.2, -0.0, 1.5, 1e20, 3.0, 2.5e-7, 123456.789012345]),
            "TEKST": kies(["Provincie 3", "01AB", "café 12", "a/b 7.5", "Totaal", "", "x\ny 4", "€ 1.234,56"]),
            "DATUM": kies([pd.Timestamp("2021-09-01"), pd.Timestamp("2023-01-31 12:30"), pd.NaT]),
            "BOOL": kies([True, False]),
            "CAT": pd.Categorical(kies(["cat 1", "cat 22", "cat 333"])),
            "GEMENGD": kies(
                [True, 1, 1.0, 2, None, float("nan"), Decimal("4.50"), "7 dagen", dt.date(2020, 2, 3), np.int64(9)]
            ),
            "JAAR": kies([2019, 2020, 2021]),
        }
    )


@pytest.mark.parametrize("zaad", range(30))
def test_willekeurige_gemengde_tabellen_geven_dezelfde_getallen_als_de_oude_vorm(zaad):
    rng = random.Random(zaad)
    frame = _gemengd(rng, rng.randint(1, 60))
    # Ook een deel van de kolommen: een tabel zonder object-kolom, of met één kolom.
    for kolommen in (list(frame.columns), rng.sample(list(frame.columns), rng.randint(1, 4)), ["INT", "FLOAT"]):
        deel = frame[kolommen]
        assert _uit_frame(deel) == _oud(deel)


def test_true_en_1_in_een_object_kolom_blijven_allebei_staan():
    """True == 1 en 1.0 == 1, maar de JSON verschilt: `true` heeft geen getal, `1` wel. De eerste mag de tweede niet
    wegdrukken."""
    frame = pd.DataFrame({"x": pd.Series([True, 1, 1.0, False, 0], dtype=object)})
    assert _uit_frame(frame) == _oud(frame) == {Decimal(1), Decimal(0)}


def test_lijsten_in_een_cel_tellen_ook():
    frame = pd.DataFrame({"x": [[1, 2], [1, 2], [3]], "y": [1, 1, 1]})
    assert _uit_frame(frame) == _oud(frame) == {Decimal(1), Decimal(2), Decimal(3)}


def test_lege_tabellen_en_geen_tabel():
    for frame in (pd.DataFrame(), pd.DataFrame({"a": []}), None, [1, 2]):
        assert _uit_frame(frame) == _oud(frame)


def test_de_json_bevat_alleen_de_rijen_met_een_nieuwe_waarde(monkeypatch):
    """Een groot jaarbestand met weinig unieke waarden: `to_json` krijgt hoogstens één rij per unieke waarde per kolom,
    niet de hele tabel."""
    rng = np.random.default_rng(7)
    rijen = 50_000
    frame = pd.DataFrame(
        {
            "SECTOR": rng.choice([f"Sector {i}" for i in range(9)], rijen),
            "JAAR": rng.choice(range(2014, 2024), rijen),
            "AANTAL": rng.integers(5, 100, rijen),
        }
    )
    lengtes: list[int] = []
    echt = pd.DataFrame.to_json

    def geteld(self, *args, **kwargs):
        lengtes.append(len(self))
        return echt(self, *args, **kwargs)

    monkeypatch.setattr(pd.DataFrame, "to_json", geteld)
    nieuw = _uit_frame(frame)
    monkeypatch.undo()

    assert lengtes and max(lengtes) <= 9 + 10 + 95
    assert nieuw == _oud(frame)


def test_een_tabel_die_df_en_tabel_is_wordt_een_keer_verwerkt(monkeypatch):
    """run_analysis geeft df en de tabel van dezelfde key als twee kopieën mee: één keer serialiseren is genoeg."""
    rng = random.Random(3)
    tabel, andere = _gemengd(rng, 40), _gemengd(rng, 40)
    tabellen = {"duo:a:0": tabel.copy(), "duo:b:0": andere, "geen": "tekst"}
    verwerkt: list[int] = []
    echt = afhankelijkheid._uit_frame

    def geteld(frame):
        verwerkt.append(id(frame))
        return echt(frame)

    monkeypatch.setattr(afhankelijkheid, "_uit_frame", geteld)
    uit = _invoergetallen(tabel, tabellen)

    assert uit == set().union(_oud(tabel), _oud(andere))
    assert len(verwerkt) == 2  # de twee tabellen; df is een kopie van de eerste


def test_een_df_die_net_anders_is_telt_apart():
    tabel = pd.DataFrame({"N": [1200, 3400, 5600]})
    df = tabel.copy()
    df.loc[1, "N"] = 987654  # zelfde vorm, eerste en laatste rij gelijk, het midden niet
    assert Decimal(987654) in _invoergetallen(df, {"duo:a:0": tabel})
    assert _invoergetallen(df, {"duo:a:0": tabel}) == _oud(df) | _oud(tabel)
