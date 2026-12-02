"""Een som over diplomasoorten is een som van diploma's, geen aantal personen (#1300, audit A04 T03).

De grafiek met wo-gediplomeerden over vijf jaar telde bachelor, wo-master en vervolgopleidingen op (CBS 85424NED,
dimensie `Diplomasoort`); de tekst zei dat, de grafiektitel niet. Wie een master haalt, heeft vaak ook een bachelor in
dezelfde reeks: dat de som het aantal unieke personen is, is niet vastgesteld. query_data legt bij een som die over meer
dan één diplomasoort loopt die soorten vast in de meta van de selectie (`KeyMeta.som_over`), met een noot voor het
model; create_plot zet "som van …" in de titel zolang dat zo is.

Een CBS-tabel telt in query_data geen categorieën van één dimensie samen (`check_aggregation`): daar maakt een eigen
berekening (run_analysis) de som. Die legt geen soorten vast, dus kijkt create_plot zelf in de tabel waar de figuur op
rust: is elke waarde van de figuur per x de som van dezelfde twee of meer diplomasoorten uit die tabel, dan is het een
som (`soorten_in_grafiek`). Zonder die gelijkheid geen "som van": dan is niet vastgesteld wat er is opgeteld.
"""

import itertools
import re
from collections.abc import Iterable

import pandas as pd

from . import store

# De kolom met de soort diploma: `Diplomasoort` (CBS 85424NED), `SOORT_DIPLOMA` (DUO).
_KOLOM = re.compile(r"diploma\w*soort|soort\w*diploma|diplomatype", re.IGNORECASE)
# Een waarde die een soort diploma is, ook zonder kolomnaam.
_SOORT = re.compile(r"\b(bachelor|master|associate degree|vervolg\w*|doctoraal|propedeuse)", re.IGNORECASE)
_TOTAAL = re.compile(r"\btota(?:a)?l\b", re.IGNORECASE)
_LABEL = "_label"


def _waarden(df: pd.DataFrame, kolom: str) -> list[str]:
    """De verschillende waarden van `kolom`, in de woorden van de bron (de labelkolom als die er is), zonder totaal."""
    bron = df[f"{kolom}{_LABEL}"] if f"{kolom}{_LABEL}" in df.columns else df[kolom]
    return [str(w) for w in dict.fromkeys(bron.dropna().tolist()) if str(w).strip() and not _TOTAAL.search(str(w))]


def soorten_in_som(df: pd.DataFrame, group_by: Iterable[str], aggregate: dict[str, str]) -> tuple[str, ...]:
    """De diplomasoorten die een som over `df` bij elkaar optelt: de soortkolom valt buiten de groepering en heeft
    meer dan één soort. Leeg zonder som of met één soort."""
    if "sum" not in aggregate.values():
        return ()
    gehouden = set(group_by) | set(aggregate)
    kolom = _soortkolom(df.drop(columns=[c for c in df.columns if c in gehouden or f"{c}{_LABEL}" in gehouden]))
    return tuple(_waarden(df, kolom)) if kolom else ()


_MAX_SOORTEN = 6  # deelverzamelingen van hooguit zoveel soorten worden nagelopen (57 bij 6)


def _soortkolom(df: pd.DataFrame) -> str | None:
    """De kolom met de diplomasoort in `df`, met meer dan één soort; None zonder."""
    for kolom in df.columns:
        if str(kolom).endswith(_LABEL):
            continue
        waarden = _waarden(df, str(kolom))
        soortkolom = bool(_KOLOM.search(str(kolom))) or (waarden and all(_SOORT.search(w) for w in waarden))
        if soortkolom and len(waarden) > 1:
            return str(kolom)
    return None


def _som_uit_bron(bron: pd.DataFrame, figuur: pd.DataFrame, x: str, y: str) -> tuple[str, ...]:
    """De soorten waarvan de som per x precies de waarden van de figuur geeft; leeg als geen deelverzameling past."""
    kolom = _soortkolom(bron)
    if kolom is None or not {x, y} <= set(bron.columns) or not {x, y} <= set(figuur.columns) or kolom in figuur:
        return ()
    labels = dict(zip(bron[kolom], bron[f"{kolom}{_LABEL}"], strict=False)) if f"{kolom}{_LABEL}" in bron else {}
    per_soort = pd.to_numeric(bron[y], errors="coerce").groupby([bron[kolom], bron[x]]).sum(min_count=1)
    doel = pd.to_numeric(figuur[y], errors="coerce").groupby(figuur[x]).sum(min_count=1).dropna()
    soorten = [s for s in dict.fromkeys(bron[kolom].dropna()) if not _TOTAAL.search(str(labels.get(s, s)))]
    if doel.empty or not 1 < len(soorten) <= _MAX_SOORTEN:
        return ()
    for grootte in range(len(soorten), 1, -1):
        for deel in itertools.combinations(soorten, grootte):
            som = per_soort.loc[list(deel)].groupby(level=1).sum(min_count=len(deel)).reindex(doel.index)
            if som.notna().all() and ((som - doel).abs() < 0.5).all():
                return tuple(str(labels.get(s, s)) for s in deel)
    return ()


def soorten_in_grafiek(data_key: str | None, x: str, y: str) -> tuple[str, ...]:
    """De diplomasoorten die de figuur van `data_key` optelt: uit query_data (`som_over`), anders vastgesteld op de
    tabellen waar ze op rust. Leeg als dat niet zo is of niet is vast te stellen."""
    known = store.meta(data_key) if data_key else None
    if known is None or data_key is None:
        return ()
    if known.som_over:
        return known.som_over
    figuur = store.gezien(data_key)
    if not isinstance(figuur, pd.DataFrame):
        return ()
    for sleutel in store.bronsleutels(data_key, met_afgeleid=True):
        bron = store.gezien(sleutel)
        if isinstance(bron, pd.DataFrame) and (soorten := _som_uit_bron(bron, figuur, x, y)):
            return soorten
    return ()


def _opsomming(soorten: Iterable[str]) -> str:
    namen = [s[:1].lower() + s[1:] for s in soorten]
    return namen[0] if len(namen) == 1 else f"{', '.join(namen[:-1])} en {namen[-1]}"


def somnoot(soorten: tuple[str, ...]) -> str:
    """De noot voor het model bij zo'n som."""
    return (
        f"De som telt diploma's van {_opsomming(soorten)} bij elkaar op: dat zijn diploma's, geen vastgesteld aantal "
        "unieke personen (wie een master haalt, telt vaak ook met een bachelor mee). Noem het een som van die "
        "diplomasoorten; een grafiek hiervan krijgt 'som van …' in de titel."
    )


def titel_met_som(titel: str, soorten: tuple[str, ...]) -> str:
    """De titel met "(som van bachelor, wo-master en vervolgopleidingen)" erachter; ongewijzigd zonder som of als de
    titel al "som van" zegt."""
    tekst = titel if isinstance(titel, str) else ""
    if not soorten or "som van" in tekst.lower():
        return tekst
    if not tekst.strip():
        return f"Som van {_opsomming(soorten)}"
    return f"{tekst} (som van {_opsomming(soorten)})"
