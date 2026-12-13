"""Sommen en reeksen over DUO-rijen met onderdrukte en ontbrekende cellen (#902), voor elk dashboard."""

from __future__ import annotations

import numbers

import pandas as pd

# ─── Sommen met onderdrukte en ontbrekende cellen (#902) ─────────────────────
# _duo_load maskeert DUO's -1 tot een lege cel; een cel kan ook in het bestand leeg zijn. Een som telt een lege cel
# niet mee en is dan een ondergrens ("ten minste"): elke lader meldt daarom per reeks hoeveel lege cellen erin vallen
# (`onderdrukt`). Een groep met alleen lege cellen krijgt geen waarde (een gat in de reeks), geen 0. Zo houdt het
# dashboard "ontbreekt" gescheiden van 0, zoals de chat (core/sentinels.py).

Kolommen = str | list[str]


def _als_lijst(kolommen: Kolommen) -> list[str]:
    return [kolommen] if isinstance(kolommen, str) else list(kolommen)


def som(df: pd.DataFrame, by, kolommen: Kolommen) -> pd.Series:
    """Som per groep over de telkolommen; NaN als elke cel van de groep leeg is."""
    return df.groupby(by)[_als_lijst(kolommen)].sum(min_count=1).sum(axis=1, min_count=1)


def lege_cellen(df: pd.DataFrame, by, kolommen: Kolommen) -> pd.Series:
    """Per groep het aantal lege cellen in de telkolommen."""
    return df.assign(_leeg=df[_als_lijst(kolommen)].isna().sum(axis=1)).groupby(by)["_leeg"].sum()


def _sleutel(k) -> int | str:
    """Een jaar als int, een sector of instelling als str (pandas geeft numpy-getallen)."""
    return int(k) if isinstance(k, numbers.Number) else str(k)


def ints(series: pd.Series) -> dict:
    """{sleutel: int} zonder de groepen zonder waarde, op volgorde van de sleutel."""
    return {_sleutel(k): int(v) for k, v in series.dropna().sort_index().items()}


def alleen_leeg(series: pd.Series) -> dict:
    """Alleen de groepen met minstens één lege cel."""
    return {_sleutel(k): int(v) for k, v in series.items() if v}


def reeks(df: pd.DataFrame, jaar_col: str, kolommen: Kolommen) -> tuple[dict[int, int], dict[int, int]]:
    """({jaar: som}, {jaar: lege cellen}): een jaar met alleen lege cellen ontbreekt, een jaar met lege cellen is een
    ondergrens."""
    return ints(som(df, jaar_col, kolommen)), alleen_leeg(lege_cellen(df, jaar_col, kolommen))


def genest(df: pd.DataFrame, buiten: str, binnen: str, kolommen: Kolommen) -> tuple[dict, dict]:
    """({buiten: {binnen: som}}, {buiten: {binnen: lege cellen}}), zonder lege groepen."""

    def nest(series: pd.Series) -> dict:
        uit: dict = {}
        for sleutel, v in series.items():
            b, j = sleutel  # ty: ignore[not-iterable] — de index is (buiten, binnen)
            uit.setdefault(_sleutel(b), {})[int(j)] = int(v)
        return uit

    leeg = lege_cellen(df, [buiten, binnen], kolommen)
    return nest(som(df, [buiten, binnen], kolommen).dropna()), nest(leeg[leeg > 0])


def met_onderdrukt(result: dict, sleutel: str, leeg: dict) -> None:
    """Zet de lege cellen van een reeks onder result["onderdrukt"][sleutel], alleen als er een is."""
    if leeg:
        result.setdefault("onderdrukt", {})[sleutel] = leeg


Reeks = tuple[dict[int, int], dict[int, int]]
