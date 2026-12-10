"""Server-side KPI-berekening.

De LLM mag geen getallen produceren die niet uit een tool komen. Voor KPI's in
een dashboard betekent dat: het model levert alleen de *verwijzing* (welke
data_key, welke kolom, welke maat) en deze module rekent. De waarde die
terugkomt is de waarde die in het dashboard hoort te staan — letterlijk over te
nemen, niet na te rekenen.
"""

import json

import numpy as np
import pandas as pd

from . import cbs_afronding, fouten, optelbaar, periode, store, terugrekenen
from .cbs import check_aggregation, column_unit
from .getal import nl_getal

# Toegestane maten. Gesloten set: een onbekende maat is een fout, geen
# aanleiding om iets anders te proberen.
_ALLOWED_METRICS = frozenset(
    {
        "last",
        "first",
        "sum",
        "mean",
        "min",
        "max",
        "delta",
        "pct_change",
        "index",
        "max_drop",
        "max_rise",
    }
)

# Grootste stap tussen twee opeenvolgende waarden: de uitkomst is een verschil, met de twee
# rijen waartussen het zit (#116). Het model zoekt dat niet zelf in een tabel.
_STEP_METRICS = {"max_drop": "daling", "max_rise": "stijging"}

# Maten waarvan de uitkomst een verandering is; die krijgen een trendlabel.
_TREND_METRICS = frozenset({"delta", "pct_change", "max_drop", "max_rise"})

# Maten over een reeks: met één waarde is er geen verandering te berekenen. "0,0%" over één jaar
# las als "geen verandering" (audit 19-10, #631); dat is een fout, geen uitkomst.
_REEKS_METRICS = frozenset({"delta", "pct_change", "index", "max_drop", "max_rise"})

# Maten die één waarde per periode lezen: met meer rijen per periode (per instelling, per geslacht) is
# niet te zeggen welke de eerste of laatste is (#863). Een som of maximum over die rijen kan wel.
_PER_PERIODE_METRICS = _REEKS_METRICS | {"first", "last"}

# Maten met een relatieve uitkomst worden op één decimaal getoond.
_DECIMAL_METRICS = frozenset({"pct_change", "index", "mean"})

_DECIMALS = 1

# Maten waarvan de uitkomst een verschil tussen twee waarden van de kolom is. Op een percentagekolom is dat een
# verschil tussen twee percentages: procentpunt, geen procentuele stijging (#1496).
_VERSCHIL_METRICS = frozenset({"delta", "max_drop", "max_rise"})
_PROCENTPUNT = "procentpunt"


def _error(message: str) -> str:
    return json.dumps({"fout": message}, ensure_ascii=False)


def _largest_step(df: pd.DataFrame, value_column: str, sort_column: str | None, metric: str):
    """(verschil, van, naar) van de grootste daling of stijging tussen opeenvolgende rijen, of None."""
    numeric = pd.to_numeric(df[value_column], errors="coerce")
    # Positional index: a stored frame may repeat index labels (a concat), and a label lookup
    # then returns several rows instead of one step.
    rows = df.assign(_waarde=numeric).dropna(subset=["_waarde"]).reset_index(drop=True)
    steps = rows["_waarde"].diff().iloc[1:]
    steps = steps[steps < 0] if metric == "max_drop" else steps[steps > 0]
    if steps.empty:
        return None
    at = int(steps.idxmin() if metric == "max_drop" else steps.idxmax())
    label = (lambda i: rows.at[i, sort_column]) if sort_column else (lambda i: i + 1)
    return float(steps[at]), label(at - 1), label(at)


def _periodelabel(bron: str, waarde) -> str:
    """2021 → 2021/22, 2019SJ00 → 2019/20; wat geen schooljaar is blijft zoals de bron het noemt."""
    startjaar = periode.startjaar(bron, waarde)
    return periode.label(startjaar) if startjaar is not None else str(waarde)


def _periode(df: pd.DataFrame, value_column: str, sort_column: str | None, step, bron: str, metric: str) -> dict:
    """Over welke periode de KPI gaat (#235): de eerste en laatste meegetelde rij, de stap, of bij
    `last`/`first` alleen de rij waar de waarde vandaan komt (#631: een `last` over 2012-2024 is één jaar)."""
    if not sort_column:
        return {}
    if step:
        van, tot = step[1], step[2]
    else:
        meegeteld = df.loc[pd.to_numeric(df[value_column], errors="coerce").notna(), sort_column]
        van, tot = meegeteld.iloc[0], meegeteld.iloc[-1]
        if metric == "last":
            van = tot
        elif metric == "first":
            tot = van
    return {"periode": {"van": _periodelabel(bron, van), "tot": _periodelabel(bron, tot)}}


def _startjaar(waarde: int | float | str | None) -> int | None:
    """`van`/`tot` als startjaar; een model stuurt soms '2020' of '2020/21' als string (#405)."""
    if waarde is None or isinstance(waarde, int):
        return waarde
    tekst = str(waarde).strip()
    if isinstance(waarde, float) and waarde.is_integer():
        return int(waarde)
    if tekst.isdigit():
        return int(tekst)
    if len(jaren := periode.gevraagde_schooljaren(tekst)) == 1:
        return next(iter(jaren))
    raise ValueError(f"`van` en `tot` zijn startjaren, zoals 2020; '{waarde}' is er geen.")


def _is_procentkolom(data_key: str, kolom: str) -> bool:
    """Een kolom in procenten: `_pct` aan het eind, `%` in de naam, of eenheid % bij CBS (#1496)."""
    naam = kolom.strip().casefold()
    return naam.endswith("_pct") or "%" in naam or column_unit(data_key, kolom) == "%"


def _jaar(bron: str, waarde) -> int | None:
    """Het startjaar zoals de bron het noemt; anders een geheel jaartal als getal, zoals een eigen kolom STARTJAAR uit
    run_analysis (#1497). Een CBS-kalenderjaar (2015JJ00) of een jaartal als tekst blijft None: periode.startjaar zelf
    versoepelt niet."""
    if (jaar := periode.startjaar(bron, waarde)) is not None:
        return jaar
    if isinstance(waarde, bool) or not isinstance(waarde, (int, float, np.integer, np.floating)):
        return None
    return int(waarde) if float(waarde).is_integer() and 1000 <= waarde <= 9999 else None


def _binnen_bereik(df: pd.DataFrame, sort_column: str, van: int | None, tot: int | None, bron: str) -> pd.DataFrame:
    """De rijen waarvan het startjaar tussen `van` en `tot` (inclusief) ligt; rijen zonder jaar vallen af."""
    jaren = pd.to_numeric(df[sort_column].map(lambda waarde: _jaar(bron, waarde)), errors="coerce")
    return df[jaren.between(float("-inf") if van is None else van, float("inf") if tot is None else tot)]


def _label_klopt_niet(label: str, periode_van_kpi: dict) -> str | None:
    """Een label dat een ander bereik noemt dan waarover de KPI rekent, is een fout in het label (#320)."""
    genoemd = periode.genoemd_bereik(label)
    kpi = periode_van_kpi.get("periode")
    if genoemd is None or not kpi:
        return None
    bereik = periode.schooljaarbereik(kpi["van"], kpi["tot"])
    if bereik is None or genoemd == bereik:
        return None
    return (
        f"Het label '{label}' noemt {periode.label(genoemd[0])} tot {periode.label(genoemd[1])}, maar de KPI rekent over "
        f"{kpi['van']} tot {kpi['tot']}. Geef `van` en `tot` op voor het bereik dat je bedoelt, of pas het label aan."
    )


def _invoerfout(df: pd.DataFrame, value_column: str, sort_column: str | None) -> str | None:
    if value_column not in df.columns:
        return f"Kolom '{value_column}' niet gevonden. Beschikbaar: {list(df.columns)}."
    if sort_column and sort_column not in df.columns:
        return f"Sorteerkolom '{sort_column}' niet gevonden. Beschikbaar: {list(df.columns)}."
    return None


def _reeks(
    df: pd.DataFrame, sort_column: str | None, van: int | str | None, tot: int | str | None, bron: str
) -> pd.DataFrame | str:
    """De rijen waarover de KPI rekent, op volgorde; een foutmelding als het bereik niet klopt of leeg is."""
    try:
        van, tot = _startjaar(van), _startjaar(tot)
    except ValueError as exc:
        return str(exc)
    if van is not None or tot is not None:
        if not sort_column:
            return "`van` en `tot` werken op een periodekolom: geef ook `sort_column` op."
        df = _binnen_bereik(df, sort_column, van, tot, bron)
        if df.empty:
            return f"Geen rijen tussen {van} en {tot} in '{sort_column}'."
    return df.sort_values(sort_column) if sort_column else df


def _reeksfout(data_key: str, reeks: pd.DataFrame, value_column: str, sort_column: str | None, metric: str):
    """Rijen waarover de maat niet eenduidig is (#863): een open CBS-dimensie, of meer rijen per periode.

    Eén rij per periode is eenduidig: dan ligt elke andere dimensie vast. Anders geldt de controle van
    query_data (cbs.check_aggregation) met de periodekolom als wat behouden blijft, en daarna voor een
    bron zonder dimensieregistratie (DUO) de toets op meer rijen per periode.
    """
    if sort_column and not reeks[sort_column].duplicated().any():
        return None
    if fout := check_aggregation(data_key, reeks, [sort_column] if sort_column else []):
        return fout
    if metric in _PER_PERIODE_METRICS and sort_column:
        return (
            f"'{metric}' leest één waarde per periode, maar deze data heeft meer dan één rij per periode in "
            f"'{sort_column}'. Groepeer eerst met query_data (group_by=['{sort_column}'], "
            f"aggregate={{'{value_column}': 'sum'}}) of filter op één categorie, en reken op die data_key."
        )
    return None


def _rekenfout(metric: str, value_column: str, series: pd.Series, step) -> str | None:
    """Een maat die over deze reeks niet bestaat: één waarde, geen stap die kant op, of delen door een eerste 0."""
    if metric in _REEKS_METRICS and series.size < 2:
        return (
            f"'{metric}' heeft minstens twee waarden nodig; '{value_column}' heeft er {series.size}. "
            "Neem meer perioden (van/tot of een bredere selectie), of gebruik last of first voor één waarde."
        )
    if metric in _STEP_METRICS and step is None:
        return (
            f"Geen {_STEP_METRICS[metric]} in '{value_column}': geen enkele opeenvolgende waarde verandert die kant op."
        )
    if metric in ("pct_change", "index") and float(series.iloc[0]) == 0:
        return (
            f"Kan '{metric}' niet berekenen: de eerste waarde in '{value_column}' is 0. "
            "Gebruik een andere maat of een ander startpunt."
        )
    return None


def _waarde(metric: str, series: pd.Series, step) -> float:
    """De maat over de reeks; bij max_drop en max_rise het verschil van de grootste stap."""
    if metric in _STEP_METRICS:
        return step[0]
    first, last = float(series.iloc[0]), float(series.iloc[-1])
    return {
        "last": last,
        "first": first,
        "sum": float(series.sum()),
        "mean": float(series.mean()),
        "min": float(series.min()),
        "max": float(series.max()),
        "delta": last - first,
        "pct_change": (last / first - 1) * 100 if first else 0.0,
        "index": last / first * 100 if first else 0.0,
    }[metric]


def _opmaak(metric: str, value: float, procentpunt: bool = False) -> tuple[str, str | None, str | None]:
    """(waarde in Nederlandse notatie, trend, trendrichting); een trend alleen bij een verandering.

    `procentpunt`: een verschil op een percentagekolom draagt zijn eenheid (#1496).
    """
    formatted = nl_getal(value, _DECIMALS if metric in _DECIMAL_METRICS else 0)
    if metric not in _TREND_METRICS:
        return formatted, None, None
    if value > 0:
        formatted = f"+{formatted}"
    tekst = f"{formatted}%" if metric == "pct_change" else formatted
    if procentpunt:
        tekst = f"{tekst} {_PROCENTPUNT}"
    return tekst, tekst, "up" if value > 0 else "down" if value < 0 else None


def _procentpunt_melding(value_column: str, metric: str) -> str:
    return (
        f"'{value_column}' is al een percentage: '{metric}' geeft het verschil tussen twee percentages, in "
        f"{_PROCENTPUNT}, geen procentuele stijging of daling. Voor de procentuele verandering van een aantal: "
        "pct_change, of max_rise/max_drop op de telkolom zelf."
    )


def compute_kpi(
    data_key: str,
    value_column: str,
    metric: str,
    sort_column: str | None = None,
    label: str = "",
    van: int | str | None = None,
    tot: int | str | None = None,
) -> str:
    """Bereken één KPI over data uit de store.

    `van` en `tot` (startjaren, inclusief) beperken de reeks; zonder rekent de KPI over alle rijen.

    Geeft JSON terug met de waarde in Nederlandse notatie, de ruwe waarde voor
    de frontend, en een `bron`-blok dat vastlegt waar het getal vandaan komt.
    """
    if metric not in _ALLOWED_METRICS:
        return _error(f"Onbekende metric '{metric}'. Toegestaan: {sorted(_ALLOWED_METRICS)}.")

    df = store.get(data_key)
    if df is None:
        return _error(fouten.onbekende_key(data_key))
    if not store.volledig(data_key):
        return _error(store.ONVOLLEDIG)
    if fout := _invoerfout(df, value_column, sort_column):
        return _error(fout)
    if metric == "sum" and (fout := optelbaar.somfout(data_key, value_column)):
        return _error(fout)

    known = store.meta(data_key)
    bron = known.bron if known else ""
    reeks = _reeks(df, sort_column, van, tot, bron)
    if isinstance(reeks, str):
        return _error(reeks)
    if fout := _reeksfout(data_key, reeks, value_column, sort_column, metric):
        return _error(fout)

    series = pd.to_numeric(reeks[value_column], errors="coerce").dropna()
    if series.empty:
        return _error(f"Kolom '{value_column}' bevat geen numerieke waarden.")
    step = _largest_step(reeks, value_column, sort_column, metric) if metric in _STEP_METRICS else None
    if fout := _rekenfout(metric, value_column, series, step):
        return _error(fout)

    value = _waarde(metric, series, step)
    # Een verschil dat een onderdrukte cel exact teruggeeft (totaal min de zichtbare delen), geven we niet (#1265).
    if terugrekenen.teruggerekend(value, [data_key]):
        return _error(terugrekenen.MELDING)
    procentpunt = metric in _VERSCHIL_METRICS and _is_procentkolom(data_key, value_column)
    tekst, trend, trend_direction = _opmaak(metric, value, procentpunt)
    periode_van_kpi = _periode(reeks, value_column, sort_column, step, bron, metric)
    if foutief_label := _label_klopt_niet(label, periode_van_kpi):
        return _error(foutief_label)
    return json.dumps(
        {
            "label": label,
            "value": tekst,
            "raw": value,
            "trend": trend,
            "trendDirection": trend_direction,
            **({"tussen": [str(step[1]), str(step[2])]} if step else {}),
            **({"let_op": _procentpunt_melding(value_column, metric)} if procentpunt else {}),
            **periode_van_kpi,
            **({"afronding": noot} if (noot := cbs_afronding.van_key(data_key)) else {}),
            "bron": {
                "data_key": data_key,
                "kolom": value_column,
                "metric": metric,
                "sort_column": sort_column,
                "aantal_waarden": int(series.size),
            },
        },
        ensure_ascii=False,
    )
