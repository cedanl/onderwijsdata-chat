import json
import math
from collections import Counter

import pandas as pd
from onderwijsbronnen import duo as _duo

from core.sentinels import BETEKENIS, CBS_BETEKENIS, EMPTY_CELLS

from . import (
    bestandsversie,
    duo_bestandskeuze,
    duo_buiten_ckan,
    duo_correcties,
    duo_laden,
    duo_meta,
    fouten,
    instelling,
    instellingsprovincie,
    kleine_aantallen,
    kolomprofiel,
    periode,
    store,
)
from .catalog import (
    bron_id,
    bron_titel,
    cijferresource,
    eigen_tool,
    is_documentbestand,
    resource_titel,
    scope_blokkade,
    tabelbestanden,
)
from .definitie import met_voorbeeldstatus

_SAMPLE_ROWS = 3


# OPLEIDINGSVORM-codes en de bestanden waarvan de DUO-beschrijving ze noemt: regel [opleidingsvorm]
# in data/domeinregels.toml (#363). Ook de antwoordcontrole leest ze (#196); elders betekent
# OPLEIDINGSVORM iets anders, mbo_opleidingsaanbod gebruikt bijv. KLASSIKAAL (#371).
OPLEIDINGSVORMEN = dict(duo_meta.regels().opleidingsvorm.codes)
OPLEIDINGSVORM_DATASETS = frozenset(duo_meta.regels().opleidingsvorm.datasets)

# Definities die alleen de chat kent. Al het andere komt per dataset uit riodata (#371).
_STUDIEJAAR_LABEL_DEFINITIE = (
    "Volledig label van het studiejaar (2023 -> 2023/2024), afgeleid van STUDIEJAAR. "
    "Gebruik dit label in tekst, tabellen en grafieken; reken jaren niet zelf om."
)
# Ontbreekt upstream; zonder definitie raadde een model 'DT = duaal-tijd' (#172).
_OPLEIDINGSVORM_DEFINITIE = (
    "Opleidingsvorm hoger onderwijs: "
    + ", ".join(f"{code} = {vorm}" for code, vorm in OPLEIDINGSVORMEN.items())
    + " (bron: DUO-datasetbeschrijving)."
)


def column_definitions(columns: list[str], dataset_id: str) -> dict[str, str]:
    """Kolomdefinities voor deze dataset: riodata, gecorrigeerd en aangevuld met wat alleen de chat kent."""
    defs = _duo.column_definitions(columns, dataset_id) | duo_correcties.kolomdefinities(columns, dataset_id)
    if periode.STUDIEJAAR_LABEL in columns:
        defs[periode.STUDIEJAAR_LABEL] = _STUDIEJAAR_LABEL_DEFINITIE
    if "OPLEIDINGSVORM" in columns and dataset_id in OPLEIDINGSVORM_DATASETS:
        defs.setdefault("OPLEIDINGSVORM", _OPLEIDINGSVORM_DEFINITIE)
    if dataset_id in instellingsprovincie.DATASETS:
        defs |= {k: d for k, d in instellingsprovincie.DEFINITIES.items() if k in columns}
    return defs


# Per store-key: aantal gemaskeerde cellen per rij en kolom, alleen voor rijen met
# minstens één (sparse). Per rij en niet per key, zodat query_data de telling met
# dezelfde filter/selectie/groupby als de data kan meenemen: de melding hoort bij de
# geselecteerde rijen, niet bij de hele dataset (#171). Na maskering is het aantal
# niet meer uit de data af te leiden: de -1'en zijn dan weg. Het maskeren zelf staat
# in core.sentinels en gebeurt in store.put() voor elke `duo:`-key. Een geladen CBS-tabel
# legt hier op dezelfde manier haar lege cellen ('.') vast (#862): de telling, de noten en
# de ondergrens werken voor beide bronnen hetzelfde, alleen de woorden verschillen.
_sentinel_cells: dict[str, pd.DataFrame] = {}
# Keys waarvan elke rij een groepstotaal is (query_data met group_by/aggregate): daar zijn de
# cellen per rij de onderdrukte broncellen van die groep (CH-07).
_groepen: set[str] = set()


# Per geladen CBS-cohorttabel de lege cellen die CBS nog niet heeft gepubliceerd (#1367), met de cohortkolom
# (Startjaar): geen onderdrukte cellen en geen ondergrens, wel een noot bij elke selectie waarin ze vallen. Zelfde vorm
# als _sentinel_cells; core.sentinels.nog_niet_gepubliceerd zegt welke cellen het zijn.
_nog_niet_gepubliceerd: dict[str, tuple[pd.DataFrame, str]] = {}


# Hoe de noten een onderdrukte cel noemen, per bron (#862).
_CELLEN = {
    "duo": ("cellen met DUO-sentinel -1", "-1", BETEKENIS),
    "cbs": ("lege CBS-cellen ('.')", "'.'", CBS_BETEKENIS),
}


def _cellen(bron: str) -> tuple[str, str, str]:
    """(hoe de cellen heten, hun teken, wat ze betekenen) in de woorden van de bron; DUO als de bron er geen kent."""
    return _CELLEN.get(bron, _CELLEN["duo"])


def celteken(bron: str) -> str:
    """Hoe de bron een onderdrukte cel schrijft: DUO -1, CBS '.'."""
    return _cellen(bron)[1]


def count_cells(cells: pd.DataFrame | None) -> dict[str, int]:
    """Aantal gemaskeerde cellen per kolom; kolommen zonder cellen vallen weg."""
    if cells is None or cells.empty:
        return {}
    return {str(col): int(n) for col, n in cells.sum().items() if n}


def record_sentinel_cells(key: str, cells: pd.DataFrame, groepen: bool = False) -> None:
    """Leg vast welke cellen er voor deze key gemaskeerd zijn.

    Wordt door store.put() aangeroepen, zodat de telling er is ongeacht via welke route
    de data binnenkwam — niet alleen bij get_duo_data. `groepen`: elke rij van de key is
    een groepstotaal, en haar cellen zijn die van de groep.
    """
    _sentinel_cells[key] = cells
    if groepen:
        _groepen.add(key)
    else:
        _groepen.discard(key)


def onderdrukt_in_groep(key: str, rij: int, kolom: str) -> int | None:
    """Onderdrukte broncellen achter het totaal in rij `rij` en kolom `kolom` (CH-07).

    None als de rijen van de key geen groepstotalen zijn: daar kan een getal dat de tekst
    noemt ook een eigen som zijn, en hoort de grens bij de hele selectie.
    """
    df = store.get(key)
    if key not in _groepen or df is None or not 0 <= rij < len(df):
        return None
    cells = _sentinel_cells.get(key)
    index = df.index[rij]
    if cells is None or index not in cells.index or kolom not in cells.columns:
        return 0
    return int(cells.at[index, kolom])


def is_groepstotaal(key: str) -> bool:
    """Is elke rij van `key` een groepstotaal (query_data met group_by/aggregate)? Haar cellen tellen dan broncellen."""
    return key in _groepen


def sentinel_cells(key: str) -> pd.DataFrame | None:
    """De gemaskeerde cellen van deze key; query_data neemt ze mee naar zijn selectie."""
    return _sentinel_cells.get(key)


def onderdrukt(key: str, _gezien: frozenset[str] = frozenset()) -> dict[str, int]:
    """Gemaskeerde cellen per kolom achter de tabel van `key` (#414).

    Een eigen berekening (run_analysis) heeft geen eigen cellen: ze erft die van de
    selecties die ze las. Een hele resource telt daarbij niet mee, daaruit filtert het
    script zelf (#179).
    """
    known = store.meta(key)
    if known is None or known.gelezen is None:
        return count_cells(_sentinel_cells.get(key))
    totaal: Counter[str] = Counter()
    for bron in known.gelezen:
        if bron not in _gezien and (gelezen := store.meta(bron)) is not None and gelezen.afgeleid_van:
            totaal.update(onderdrukt(bron, _gezien | {key}))
    return dict(totaal)


def clear_sentinel_cells() -> None:
    """Hoort bij store.clear(): zonder dit blijven tellingen achter voor keys die weg zijn."""
    _sentinel_cells.clear()
    _groepen.clear()
    _nog_niet_gepubliceerd.clear()


def vergeet_sentinel_cells(key: str) -> None:
    """Hoort bij het verwijderen van één key uit de store (#13): haar telling gaat mee."""
    _sentinel_cells.pop(key, None)
    _groepen.discard(key)
    _nog_niet_gepubliceerd.pop(key, None)


def record_nog_niet_gepubliceerd(key: str, cells: pd.DataFrame, kolom: str | None) -> None:
    """Leg de nog niet gepubliceerde cohortcellen van `key` vast, met hun cohortkolom (#1367); leeg wist ze."""
    if kolom is None or cells.empty:
        _nog_niet_gepubliceerd.pop(key, None)
    else:
        _nog_niet_gepubliceerd[key] = (cells, kolom)


def erf_nog_niet_gepubliceerd(parent: str, key: str, df: pd.DataFrame | None) -> None:
    """Geef een selectie `df` uit `parent` de nog niet gepubliceerde cellen van haar rijen mee; None (een groepering:
    haar rijen zijn geen broncellen) geeft niets mee."""
    vastgelegd = _nog_niet_gepubliceerd.get(parent)
    if df is None or vastgelegd is None:
        record_nog_niet_gepubliceerd(key, EMPTY_CELLS, None)
        return
    cells, kolom = vastgelegd
    record_nog_niet_gepubliceerd(key, select_cells(cells, df), kolom)


def nog_niet_gepubliceerde_cellen(key: str, df: pd.DataFrame) -> pd.DataFrame:
    """De nog niet gepubliceerde cohortcellen van `key` in de selectie `df` (#1367); leeg als er geen zijn."""
    vastgelegd = _nog_niet_gepubliceerd.get(key)
    return select_cells(vastgelegd[0], df) if vastgelegd else EMPTY_CELLS


def nog_niet_gepubliceerd_noot(key: str, df: pd.DataFrame, kolommen: list[str] | None = None) -> list[str]:
    """De noot bij een selectie `df` uit `key` met cohortcellen die CBS nog niet heeft gepubliceerd (#1367).

    Per cohort één keer, met het label als de tabel het heeft (Startjaar_label) en anders het jaar uit de code: "Startjaar
    2020, 2022: nog niet gepubliceerd door CBS". Alleen de cellen in de rijen en `kolommen` van de selectie tellen.
    """
    vastgelegd = _nog_niet_gepubliceerd.get(key)
    if vastgelegd is None:
        return []
    cells, kolom = vastgelegd
    cells = select_cells(cells, df[kolommen] if kolommen else df)
    if cells.empty or kolom not in df.columns:
        return []
    rijen = df.loc[cells.index[cells.any(axis=1)]]
    labelkolom = f"{kolom}_label"  # zoals get_cbs_data het label naast de code zet
    per_code = {
        code: label if isinstance(label, str) and label else str(code)[:4]
        for code, label in zip(
            rijen[kolom], rijen[labelkolom] if labelkolom in rijen.columns else [None] * len(rijen), strict=True
        )
    }
    if not per_code:
        return []
    cohorten = ", ".join(per_code[c] for c in sorted(per_code, key=str))
    return [
        f"{kolom} {cohorten}: nog niet gepubliceerd door CBS. Het peilmoment van dat cohort valt na de laatste "
        "publicatie, dus de cellen zijn leeg: geen 0 en geen geheimgehouden cijfer; ze tellen nergens mee."
    ]


def select_cells(cells: pd.DataFrame | None, df: pd.DataFrame) -> pd.DataFrame:
    """Beperk de cellen tot de rijen en kolommen die in de selectie `df` zitten."""
    if cells is None or cells.empty:
        return EMPTY_CELLS
    return cells.loc[cells.index.intersection(df.index), [c for c in cells.columns if c in df.columns]]


def aggregate_cells(cells: pd.DataFrame, df: pd.DataFrame, group_by: list[str], agg: pd.DataFrame) -> pd.DataFrame:
    """Tel de cellen per groep op, uitgelijnd op de rijen van het aggregaat `agg`."""
    # Alleen geaggregeerde waardekolommen; een groepeerkolom zit al in df[group_by].
    cells = cells[[c for c in cells.columns if c in agg.columns and c not in group_by]]
    if cells.empty:
        return EMPTY_CELLS
    per_group = cells.join(df[group_by]).groupby(group_by, dropna=False).sum().reset_index()
    rows = agg[group_by].reset_index().merge(per_group, on=group_by).set_index("index")
    rows.index.name = None
    return rows[list(cells.columns)]


def per_periode(cells: pd.DataFrame | None, periodes: pd.Series, bron: str) -> dict[str, int]:
    """Gemaskeerde cellen per periode (schooljaar) van een selectie; leeg zonder onderdrukking (CH-07)."""
    if cells is None or cells.empty:
        return {}
    per_rij = cells.sum(axis=1)
    uit: Counter[str] = Counter()
    for index, n in per_rij[per_rij > 0].items():
        waarde = periodes.get(index)
        start = periode.startjaar(bron, waarde)
        uit[periode.label(start) if start is not None else str(waarde)] += int(n)
    return dict(sorted(uit.items()))


def periode_noot(per_periode: dict[str, int], kolom: str, bron: str = "duo") -> list[str]:
    """De telling per jaar voor de tool-output: het model kiest dan geen bestandsbreed getal (CH-07)."""
    if not per_periode:
        return []
    telling = ", ".join(f"{p}: {n}" for p, n in per_periode.items())
    return [
        f"Onderdrukte cellen ({celteken(bron)}) in deze selectie per jaar ({kolom}): {telling}. "
        "Noem bij een antwoord over één jaar alleen het getal van dat jaar; een telling over het hele bestand hoort niet bij deze selectie."
    ]


def sentinel_notes(counts: dict[str, int], bron: str = "duo") -> list[str]:
    """Leesbare melding per kolom met onderdrukte cellen, voor in de tool-output; DUO -1 of CBS '.' (#862)."""
    cellen, _, betekenis = _cellen(bron)
    return [
        f"{n} {cellen} in '{col}' uitgesloten ({betekenis}) — een totaal waarin zo'n cel valt, is daardoor een ondergrens"
        for col, n in counts.items()
    ]


def cellen_noot(cells: pd.DataFrame | None) -> list[str]:
    """Cellen en rijen apart, als ze verschillen: 305 onderdrukte cellen waren geen 305 rijen (CH-07)."""
    if cells is None or cells.empty:
        return []
    per_rij = cells.sum(axis=1)
    n_cellen, n_rijen = int(per_rij.sum()), int((per_rij > 0).sum())
    if n_cellen == n_rijen:
        return []
    return [f"Samen {n_cellen} onderdrukte cellen in {n_rijen} rijen: een cel is één waarde in één kolom, geen rij."]


PROGNOSE_NOOT = (
    "Prognose-aantallen afgerond op hele personen: een prognose heeft geen decimale precisie. "
    "Berekeningen (compute_kpi) gebruiken de onafgeronde waarden."
)


def is_prognose(known: store.KeyMeta | None) -> bool:
    """DUO-prognosebestanden (voprognoses, wpoprognoses, studentprognoses-*, studentenprognoses-ho) tellen in fracties
    (#247)."""
    return known is not None and "prognose" in known.dataset.lower()


def prognose_noten(known: store.KeyMeta | None) -> list[str]:
    """De noten bij een selectie of export uit een prognosebestand: afgerond op hele personen (#247), en bij de
    studentenprognoses ho dat een prognose geen telling is maar een raming op basis van de Referentieramingen (#1678)."""
    if not is_prognose(known):
        return []
    return [PROGNOSE_NOOT, *duo_buiten_ckan.noten(known.dataset if known else "")]


def json_waarde(v, afronden: bool = False):
    """Een telling als telling: de -1-maskering maakt kolommen float, en 4147.0 belandde in antwoorden (#222).

    `afronden`: prognoses op hele personen (#247), half-naar-even zoals pandas' round in de snippet.
    Eén regel voor toolresultaat (query_data) en grafiekdata (create_plot, dus ook de CSV-export, #328).
    """
    if isinstance(v, float):
        if math.isnan(v):
            return None
        if afronden or v.is_integer():
            return round(v)
    return v


# Hoe een noot een maat noemt die over onderdrukte cellen heen rekent zonder ondergrens te zijn (#866).
# `size` telt rijen, ook lege: daar valt geen cel weg.
_MAAT_ZONDER_CELLEN = {
    "mean": "het gemiddelde",
    "weighted_mean": "het gewogen gemiddelde",
    "min": "het minimum",
    "max": "het maximum",
    "count": "de telling",
    "nunique": "het aantal verschillende waarden",
}


def zonder_cellen_noten(counts: dict[str, int], maten: dict[str, str], bron: str = "duo") -> list[str]:
    """De noot bij een gemiddelde (of minimum, maximum, telling) over onderdrukte cellen: geen ondergrens (#866)."""
    cellen, _, betekenis = _cellen(bron)
    return [
        f"{n} {cellen} in '{col}' uitgesloten ({betekenis}) — {_MAAT_ZONDER_CELLEN[maten[col]]} is berekend "
        "zonder die cellen; dat is geen ondergrens"
        for col, n in counts.items()
        if maten.get(col) in _MAAT_ZONDER_CELLEN
    ]


def resource_sentinel_notes(counts: dict[str, int]) -> list[str]:
    """Melding voor get_duo_data: telling over de hele resource, niet over een selectie.

    Geen "ondergrens" hier: of een getal dat wordt, hangt af van de rijen die het
    model straks selecteert, en dat meldt query_data per selectie (#179).
    """
    return [
        f"{n} cellen met DUO-sentinel -1 in '{col}' in de hele resource "
        f"({BETEKENIS}; worden als leeg behandeld, rijen blijven staan). "
        f"Zegt niets over een gefilterd totaal: query_data meldt per selectie welke -1-cellen erin vallen"
        for col, n in counts.items()
    ]


def geladen_profielen(dataset_id: str) -> dict[str, dict]:
    """Het kolomprofiel van elk bestand van deze dataset dat al geladen is, per resource-index.

    Voor dataset_details: zonder te downloaden, en een afgeleide key (een selectie) telt niet mee.
    """
    prefix = f"duo:{dataset_id}:"
    return {
        index: kolomprofiel.profiel(df, count_cells(_sentinel_cells.get(key)))
        for key in store.list_keys()
        if (index := key.removeprefix(prefix)) != key and index.isdigit() and (df := store.get(key)) is not None
    }


class MeerdereResources(ValueError):
    """Een resourcenaam past op meer dan één bestand; kiezen is aan de aanroeper (#382)."""


def _resource_index(dataset_id: str, resource: int | str) -> int | str:
    """The resource as its index, so one file has one store key however it is named (#21).

    In volgorde: een index, het stabiele resource-ID, de exacte naam, en een naamdeel dat
    op precies één bestand past. Een naamdeel dat op meerdere bestanden past koos eerst
    stilzwijgend het eerste (#382) — 'Ingeschrevenen' gaf de uitsplitsing naar geslacht —
    en geeft nu MeerdereResources. Onbekende namen blijven zoals gegeven, zodat de bron
    zelf de fout meldt.
    """
    if duo_buiten_ckan.kent(dataset_id):
        return duo_buiten_ckan.index(resource)  # één bestand buiten CKAN (#1678): geen CKAN-aanroep
    if isinstance(resource := cijferresource(resource), int):
        return resource
    try:
        bestanden = _duo.resources(dataset_id)
    except Exception:
        return resource
    gezocht = resource.strip().lower()
    for veld in ("id", "naam"):
        if (i := next((i for i, r in enumerate(bestanden) if r.get(veld, "").lower() == gezocht), None)) is not None:
            return i
    treffers = [i for i, r in enumerate(bestanden) if gezocht in r.get("naam", "").lower()]
    if len(treffers) > 1:
        # Het leidende bestand voor totalen (over alle jaren, #325) vooraan, ook als voorbeeld; get_maat kiest per
        # instelling en jaar zelf (#1238).
        leidend = duo_bestandskeuze.leidende_ids(dataset_id)
        treffers.sort(key=lambda i: bestanden[i].get("id") not in leidend)
        opties = ", ".join(
            f"{i} = '{bestanden[i]['naam']}'" + (" (leidend voor totalen)" if bestanden[i].get("id") in leidend else "")
            for i in treffers
        )
        raise MeerdereResources(
            f"Resource '{resource}' past op meerdere bestanden van {dataset_id}: {opties}. "
            f"Kies er één met de index, bijv. get_duo_data('{dataset_id}', {treffers[0]})."
        )
    return treffers[0] if treffers else resource


def _andere_bestanden(dataset_id: str, bestanden: list[tuple[int, str]], behalve: int | str) -> str:
    """De overige tabelbestanden van de dataset: één kapot bestand is niet de hele dataset (#408)."""
    andere = [f"{i} = '{naam}'" for i, naam in bestanden if i != behalve]
    if not andere:
        return ""
    return (
        f" Andere bestanden van deze dataset: {', '.join(andere)}."
        f" Kies er één met get_duo_data('{dataset_id}', <index>)."
    )


def get_duo_data(dataset_id: str, resource: int | str | None = None) -> str:
    dataset_id = bron_id(dataset_id)  # duo:p01hoinges en P01HOINGES zijn dezelfde dataset (#356)
    if blokkade := scope_blokkade(dataset_id):
        return blokkade
    if tool := eigen_tool(dataset_id):
        # Geen CKAN-dataset: de financiële verantwoording heeft een eigen lader en tool (#935).
        return f"'{dataset_id}' is geen DUO-dataset om te laden: vraag hem op met {tool}."
    if resource is None:
        # Zonder keuze het leidende bestand, niet index 0: dat was bij p01 het geslacht-bestand (#325).
        resource = duo_bestandskeuze.standaard(dataset_id)
    try:
        resource = _resource_index(dataset_id, resource)
    except MeerdereResources as e:
        return str(e)
    key = f"duo:{dataset_id}:{resource}"

    df = store.get(key)
    drift = None
    if df is None:
        bestanden = tabelbestanden(dataset_id)
        if isinstance(resource, int) and is_documentbestand(dataset_id, resource):
            # Een PDF of PNG is documentatie, geen data; niet downloaden (#408).
            return fouten.melding(
                fouten.Fout.BRON_WEIGERT,
                f"DUO: bestand {resource} van '{dataset_id}' is documentatie, geen tabel."
                + (_andere_bestanden(dataset_id, bestanden, resource) or " De dataset bevat alleen documentatie."),
            )
        try:
            geladen = duo_laden.laad(dataset_id, resource)
            df = instellingsprovincie.met_regio(periode.met_studiejaarlabel(geladen), dataset_id)
        except Exception as e:
            # Andere bestanden alleen bij een weigering; bij uitval zijn die even onbereikbaar (#1421).
            hint = "" if fouten.onbereikbaar(e) else _andere_bestanden(dataset_id, bestanden, resource)
            return fouten.bronfout("DUO", e, f" Dataset '{dataset_id}', resource {resource}.{hint}")
        drift = duo_laden.controleer(dataset_id, geladen)
        kolom = periode.duo_periodekolom(df.columns)
        codekolom = instelling.codekolom(df.columns)
        # Vóór de bewerkingen gelezen: een merge laat pandas-attrs niet altijd staan (#717).
        bestand = geladen.attrs.get("bron") or {}
        meta = store.KeyMeta(
            bron="duo",
            dataset=dataset_id,
            resource=resource,
            teldefinitie=duo_meta.teldefinitie(duo_meta.record(dataset_id)),
            # Wat één eenheid is, uit data/domeinregels.toml: de CKAN-metadata noemt het niet altijd.
            telregels=duo_meta.telregels(dataset_id),
            periodekolom=kolom,
            schooljaren=periode.dekking(df, "duo", kolom),
            instellingskolom=codekolom,
            instellingen=instelling.dekking(df, codekolom),
            vier_regel=kleine_aantallen.regel_geldt(df),
            laad=("get_duo_data", {"dataset_id": dataset_id, "resource": resource}),
            peilmoment=bestandsversie.peilmoment(bestand, dataset_id, geladen.columns),
            bronhash=bestandsversie.bronhash(bestand),
        )
        store.put(key, df, meta)
        # put() maskeert een kopie, dus de lokale df is nog ongemaskeerd: schema en
        # preview moeten van de versie komen die daadwerkelijk is opgeslagen.
        df = store.get(key)

    defs = column_definitions(list(df.columns), dataset_id)
    min1 = count_cells(_sentinel_cells.get(key))
    profielen = kolomprofiel.profiel(df, min1)
    schema = [
        {
            "kolom": col,
            "type": str(df[col].dtype),
            # Naast een bereik of een volledige waardenlijst zijn voorbeelden dubbel.
            **(
                {}
                if profielen[col].keys() & {"bereik", "waarden"}
                else {"voorbeelden": df[col].dropna().unique()[:3].tolist()}
            ),
            **profielen[col],
            **({"definitie": met_voorbeeldstatus(defs[col])} if col in defs else {}),
        }
        for col in df.columns
    ]
    preview = df.head(_SAMPLE_ROWS).to_dict(orient="records")

    result = {
        "data_key": key,
        "catalogus_titel": bron_titel(dataset_id),
        "resource_titel": resource_titel(dataset_id, resource),
        "totaal_rijen": len(df),
        "kolommen": schema,
        "preview": preview,
    }
    known = store.meta(key)
    if drift := drift or duo_laden.eerdere_drift(known.bronhash if known else None):
        result["waarschuwing"] = drift.tekst()
    profiel = kleine_aantallen.waargenomen(df, min1)
    result.update(duo_meta.metadata(duo_meta.record(dataset_id), profiel, geladen=True, dataset_id=dataset_id))
    if known and known.schooljaren:
        result["beschikbare_schooljaren"] = periode.labels(known.schooljaren)
    if keuze := duo_bestandskeuze.melding(dataset_id, resource):
        result["bestandskeuze"] = keuze
    if prognose := duo_buiten_ckan.lading(
        dataset_id, df, known.peilmoment if known else None, known.bronhash if known else None
    ):
        result["prognose"] = prognose
    notes = resource_sentinel_notes(min1)
    if notes:
        result["databewerking"] = notes

    return json.dumps(result, ensure_ascii=False, separators=(",", ":"), default=str)
