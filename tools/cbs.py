import dataclasses
import difflib
import json
import logging
import re
from collections.abc import Callable
from functools import lru_cache

logger = logging.getLogger(__name__)

import pandas as pd
from onderwijsbronnen.cbs import data, definitions, met_labels
from onderwijsbronnen.cbs.client import get
from onderwijsbronnen.cbs.labels import schone_dimensierijen

from core import actualiteit
from core.config import CBS_ROW_LIMIT
from core.logging_util import foutkenmerk

from . import (
    canoniek,
    cbs_afronding,
    cbs_preflight,
    cbs_selectie,
    cbs_standaard,
    duo_meta,
    fouten,
    ho_markers,
    periode,
    scopeprofiel,
    store,
)
from .bron_ids import cbs_tabel_id
from .bronretry import haal_op_met_retry
from .catalog import archief, bron_titel, catalogus_laatste_update, dataderden_lading, scope_blokkade
from .columns import sample_values
from .definitie import met_voorbeeldstatus

_SAMPLE_ROWS = 5
_ISO_DATUM = re.compile(r"\d{4}-\d{2}-\d{2}")
_MAX_GENOEMDE_WAARDEN = 5

# Naast elke dimensiecode zet get_cbs_data haar label, en naast de periode haar
# status (#163, #180). Beide volgen uit de code en tellen voor de guard als die
# dimensie in een andere notatie.
_PERIODESTATUS = "Periodestatus"
_LABEL_SUFFIX = "_label"

# Dimensiekolommen per CBS-dataset-ID, vastgelegd bij get_cbs_data. Per dataset en
# niet per key, zodat afgeleide keys (cbs:<id>:<hash>) ze zonder netwerk vinden.
_dimensies: dict[str, list[str]] = {}
# De eenheid per onderwerpkolom (DataProperties.Unit: 'aantal', '%', 'x 1000'), op dezelfde manier vastgelegd:
# een som over een %-kolom weigert query_data ook op een afgeleide key (#866).
_eenheden: dict[str, dict[str, str]] = {}


def register_dimensions(dataset_id: str, columns: list[str]) -> None:
    """Leg de dimensies vast; zijn ze nieuw of anders, dan weegt de store de lege cellen van de tabellen van deze
    dataset opnieuw: welke combinatie niet bestaat, volgt uit de dimensies (#1213)."""
    if _dimensies.get(dataset_id) == list(columns):
        return
    _dimensies[dataset_id] = list(columns)
    store.cbs_lege_cellen_opnieuw(dataset_id)


def register_units(dataset_id: str, units: dict[str, str]) -> None:
    _eenheden[dataset_id] = dict(units)


def clear_dimensions() -> None:
    """Vergeet de dimensies en eenheden van elke dataset; hoort bij store.clear()."""
    _dimensies.clear()
    _eenheden.clear()


def _dataset_van(data_key: str) -> str | None:
    parts = data_key.split(":")
    return parts[1] if parts[0] == "cbs" and len(parts) >= 2 else None


def dimension_columns(data_key: str) -> list[str]:
    """Dimensiekolommen voor een `cbs:`-key; leeg als ze niet bekend zijn."""
    return _dimensies.get(_dataset_van(data_key) or "", [])


def column_unit(data_key: str, column: str) -> str | None:
    """De CBS-eenheid van `column` in een `cbs:`-key ('%', 'aantal'); None als ze niet bekend is."""
    return _eenheden.get(_dataset_van(data_key) or "", {}).get(column)


def _guarded_columns(data_key: str) -> list[str]:
    """De dimensies met hun labels en de periodestatus: wat rijen onderscheidt."""
    dims = dimension_columns(data_key)
    if not dims:
        return []
    return [*dims, *(d + _LABEL_SUFFIX for d in dims), _PERIODESTATUS]


def _determined(df: pd.DataFrame, col: str, by: list[str]) -> bool:
    """Heeft `col` binnen elke combinatie van `by` hooguit één waarde?"""
    if not by:
        return df[col].nunique() <= 1
    return bool((df.groupby(by, dropna=False)[col].nunique() <= 1).all())


def check_dimensions_pinned(data_key: str, df: pd.DataFrame, keep: list[str]) -> str | None:
    """Weiger een CBS-selectie die een dimensie met meerdere waarden laat wegvallen.

    CBS-tabellen bevatten totaalrijen naast hun onderdelen ("Opleidingsfase totaal"
    naast bachelor en master), en die zijn niet aan hun code te herkennen. Een
    dimensie die niet in `keep` staat, moet daarom vastliggen: op één waarde, of
    eenduidig bepaald door wat wel behouden blijft (het label "2024/'25" houdt de
    jaren net zo goed uit elkaar als de code 2024SJ00, #194). Anders telt een som
    dubbel (#162) of worden rijen ononderscheidbaar.
    """
    guarded = [c for c in _guarded_columns(data_key) if c in df.columns]
    kept = [c for c in guarded if c in keep]
    open_dims = {
        col: sorted(df[col].dropna().astype(str).unique())
        for col in guarded
        if col not in kept and not _determined(df, col, kept)
    }
    if not open_dims:
        return None
    details = "; ".join(
        f"{col} ({len(vals)} waarden: {', '.join(vals[:_MAX_GENOEMDE_WAARDEN])}"
        f"{', …' if len(vals) > _MAX_GENOEMDE_WAARDEN else ''})"
        for col, vals in open_dims.items()
    )
    return (
        f"Deze selectie telt meerdere categorieën van dezelfde dimensie samen: {details}. "
        "CBS-tabellen bevatten totaalrijen naast hun onderdelen, dus dat telt dubbel. "
        "Filter elke dimensie op één waarde (meestal de totaalcode, zie get_cbs_dimension) "
        "of neem hem (of zijn _label-kolom) op in group_by/columns."
    )


def check_dimensions_known(data_key: str) -> str | None:
    """Weiger een CBS-aggregatie als de dimensies onbekend zijn (#313).

    Zonder dimensies (DataProperties mislukte bij het laden) kan
    check_dimensions_pinned geen totaalrijen zien en laat hij alles door. Een som
    kan dan stil dubbel tellen; een kolomselectie zonder som niet.
    """
    if not data_key.startswith("cbs:") or dimension_columns(data_key):
        return None
    return (
        "Van deze CBS-tabel zijn de dimensies onbekend (de metadata kon niet worden opgehaald), "
        "dus niet te controleren of een som totaalrijen meetelt. Aggregeer niet: laad de data "
        "opnieuw met get_cbs_data, of toon de rijen zonder aggregatie."
    )


def check_aggregation(data_key: str, df: pd.DataFrame, keep: list[str]) -> str | None:
    """De dimensiecontrole vóór elke berekening over rijen: query_data en compute_kpi delen haar (#863).

    Eerst of de dimensies bekend zijn (#313), dan of elke dimensie buiten `keep` vastligt (#162). Zo
    geeft een KPI over een open dimensie dezelfde fout als een som in query_data, en weet het model
    dat het eerst moet filteren of groeperen.
    """
    return check_dimensions_known(data_key) or check_dimensions_pinned(data_key, df, keep)


def _ophalen_mislukt(wat: str, dataset_id: str, e: Exception) -> None:
    """Een mislukte CBS-call in het log.

    De fouttekst van httpx citeert de request-URL, met de codes die het model koos (#502):
    op WARNING het type en een kenmerk, de traceback op DEBUG.
    """
    logger.warning("%s ophalen mislukt voor %s: %s", wat, dataset_id, foutkenmerk(e))
    logger.debug("%s ophalen mislukt voor %s", wat, dataset_id, exc_info=e)


def _load_definitions(dataset_id: str) -> dict | None:
    """Kolomdefinities uit DataProperties; None als de call mislukt (#229)."""
    try:
        return definitions(dataset_id)
    except Exception as e:
        _ophalen_mislukt("CBS DataProperties", dataset_id, e)
        return None


def _dimension_names(col_defs: dict) -> list[str]:
    return [col for col, d in col_defs.items() if d.get("type", "").endswith("Dimension")]


def _select_with_dimensions(select: str, dims: list[str]) -> str:
    """Een $select zonder dimensies levert ononderscheidbare rijen op (#162)."""
    cols = [c.strip() for c in select.split(",") if c.strip()]
    return ",".join(cols + [d for d in dims if d not in cols])


_MAX_GENOEMDE_SLEUTELS = 15


def _onbekende_select(select: str, col_defs: dict) -> str | None:
    """Een $select met een label of een verschreven sleutel, vóór het request gemeld (#354).

    CBS wil de kolomsleutel (TotaalIngeschrevenen_1), niet de titel ("Totaal ingeschrevenen").
    Dat faalde pas bij het datarequest, met een ruwe providerfout. Zonder DataProperties
    controleren we niets: bronuitval is niet hetzelfde als een kolom die niet bestaat.
    """
    if not col_defs:
        return None
    sleutels = {"ID", *col_defs}
    per_titel = {d.get("title", "").lower(): k for k, d in col_defs.items() if d.get("title")}
    fouten = []
    for kolom in (c.strip() for c in select.split(",")):
        if not kolom or kolom in sleutels:
            continue
        alternatief = per_titel.get(kolom.lower()) or next(
            iter(difflib.get_close_matches(kolom, list(col_defs), n=1, cutoff=0.6)), None
        )
        fouten.append(f"'{kolom}'" + (f" → gebruik '{alternatief}'" if alternatief else ""))
    if not fouten:
        return None
    genoemd = ", ".join(list(col_defs)[:_MAX_GENOEMDE_SLEUTELS])
    meer = ", …" if len(col_defs) > _MAX_GENOEMDE_SLEUTELS else ""
    return (
        f"Onbekende kolom in $select: {'; '.join(fouten)}. $select vraagt kolomsleutels, geen titels. "
        f"Sleutels van deze tabel: {genoemd}{meer}."
    )


_PERIODESTATUS_DEFINITIE = (
    "CBS-status van de periode uit Perioden.Status (bijv. Definitief, Voorlopig, "
    "Nader voorlopig). Gebruik deze kolom; leid de status niet af uit de periodecode. "
    "Groepeer je op de tijddimensie, neem Periodestatus dan mee in group_by."
)


@lru_cache(maxsize=256)
def _dimension_rows(dataset_id: str, dimension_name: str) -> tuple[dict, ...]:
    """Ruwe CBS-dimensierijen (Key, Title en waar de bron hem heeft Status).

    Eén bron voor labels, periodestatus en get_cbs_dimension. Een mislukte call
    wordt niet gecachet: lru_cache bewaart geen exceptions. Een door CBS afgekapte Title krijgt zijn volledige naam (#895).
    """
    return tuple(schone_dimensierijen(get(dataset_id, dimension_name)))


@lru_cache(maxsize=128)
def _tabelbeschrijving(dataset_id: str) -> str:
    """TableInfos.Description: daar zet CBS publicatieregels zoals de afronding (#352)."""
    rows = get(dataset_id, "TableInfos")
    return (rows[0].get("Description") or "") if rows else ""


# De metadata hierboven en de kolomdefinities van de package (ook een lru_cache) zijn na de TTL weer van de bron
# (#864): anders bleef een revisie of een nieuwe periode bij CBS onzichtbaar tot de pod herstartte. Een lambda voor
# `definitions`, zodat een test die de functie vervangt ook de vervanging leegt.
_metadata = actualiteit.Verversing(
    lambda: definitions.cache_clear(), _dimension_rows.cache_clear, _tabelbeschrijving.cache_clear
)


def bron_laatste_update(dataset_id: str) -> str | None:
    """De datum waarop CBS de tabel het laatst bijwerkte (TableInfos.Modified), per aanroep gevraagd (#524).

    De catalogus is een momentopname: onderwijsbronnen.cbs.catalog() leest een JSON uit de
    package, waar `_laatste_update` dezelfde TableInfos.Modified van het buildmoment is.
    Een tabel die CBS daarna bijwerkt, ziet alleen deze functie. Alleen voor tabellen in
    de catalogus (binnen het profiel), zodat een recept van de client geen willekeurig
    pad bij CBS opvraagt. None als CBS niet of zonder geldige datum antwoordt.
    """
    if catalogus_laatste_update(dataset_id) is None:
        return None
    try:
        rows = get(dataset_id, "TableInfos")
        gewijzigd = rows[0].get("Modified") if rows else None
    except Exception as e:
        _ophalen_mislukt("CBS TableInfos", dataset_id, e)
        return None
    return gewijzigd[:10] if isinstance(gewijzigd, str) and _ISO_DATUM.match(gewijzigd) else None


def _afronding(dataset_id: str) -> tuple[int | None, bool]:
    """(afrondingseenheid, bekend). Een mislukte call is onbekend, niet exact."""
    try:
        return cbs_afronding.uit_beschrijving(_tabelbeschrijving(dataset_id)), True
    except Exception as e:
        _ophalen_mislukt("CBS TableInfos", dataset_id, e)
        return None, False


def _add_dimension_context(df: pd.DataFrame, dataset_id: str, col_defs: dict) -> pd.DataFrame:
    """Zet naast elke dimensiecode het officiële label en de periodestatus.

    Het label ("Voltijd" naast A028666) voorkomt dat een model een code zelf
    vertaalt (#163); de status reist met de rij mee naar query_data, grafiek en
    rapport (#180). Levert CBS een dimensie niet, dan geen kolom: niets raden.
    Dezelfde functie als een snippet buiten de app (`onderwijsbronnen.cbs.met_labels`, #1373): hier met de
    gecachte dimensierijen, en een mislukte dimensie wordt gelogd en overgeslagen.
    """

    def rijen(dim: str) -> tuple[dict, ...]:
        try:
            return _dimension_rows(dataset_id, dim)
        except Exception as e:
            _ophalen_mislukt(f"CBS-dimensie {dim}", dataset_id, e)
            return ()

    return met_labels(df, dataset_id, col_defs, rijen)


def kolomtitels(col_defs: dict, schooljaren: tuple[int, ...] | None) -> dict[str, str]:
    """Kolom → titel uit DataProperties, voor as- en legendatitels (#418).

    De tijddimensie heet naar wat ze telt: CBS noemt haar 'Perioden', ook als het
    schooljaren zijn ('2024/'25').
    """
    titels = {}
    for col, d in col_defs.items():
        if d.get("type") == "TimeDimension":
            titels[col] = "Studiejaar" if schooljaren else "Periode"
        elif d.get("title"):
            titels[col] = d["title"]
    return titels


def _column_definition(col: str, col_defs: dict) -> str | None:
    if col == _PERIODESTATUS:
        return _PERIODESTATUS_DEFINITIE
    if col.endswith(_LABEL_SUFFIX) and col.removesuffix(_LABEL_SUFFIX) in col_defs:
        return (
            f"Officiële CBS-titel van de code in {col.removesuffix(_LABEL_SUFFIX)}. "
            "Gebruik dit label in tekst en grafieken; vertaal codes niet zelf. "
            "Groepeer je op de code, neem het label dan mee in group_by."
        )
    description = col_defs.get(col, {}).get("description")
    return met_voorbeeldstatus(description) if description else None


def _page_size(top) -> int:
    """The most rows one call can return; a non-numeric $top falls back to our limit."""
    try:
        return min(int(top), CBS_ROW_LIMIT)
    except (TypeError, ValueError):
        return CBS_ROW_LIMIT


_CBS_HERSTEL = " Controleer dataset-ID en filtercodes (get_cbs_dimension); CBS wil codes, geen labels."


def _geen_rijen(dataset_id: str, filters: dict | None, opgehaald: list, volle_pagina: bool, vo_context: bool) -> str:
    """Waarom er niets te laden is: de bron gaf niets, de pagina is vol, of de sectorselectie is leeg (CH-03)."""
    if not opgehaald:
        return (
            f"Geen rijen gevonden in dataset '{dataset_id}' met filters {filters or {}}. "
            "Controleer de filtercodes via get_cbs_dimension — CBS gebruikt interne codes, geen leesbare labels."
        )
    # Rijen opgehaald en geen over: alleen de sectorselectie van CBS_SECTORFILTER filtert zo.
    sectorfilter = scopeprofiel.CBS_SECTORFILTER[dataset_id]
    if volle_pagina:
        return (
            f"De eerste {len(opgehaald)} rijen van dataset '{dataset_id}' bevatten geen rijen voor "
            f"{sectorfilter.deel_voor(vo_context)}. De selectie is onvolledig: de bron kan er verder nog hebben. "
            "Verfijn de selectie (pin meer dimensies of kies minder periodes)."
        )
    return sectorfilter.geen_rijen(dataset_id, vo_context)


@dataclasses.dataclass(frozen=True)
class _Opgehaald:
    ruw: list  # wat de bron gaf
    rows: list  # de rijen binnen de scopegrens
    truncated: bool  # een volle pagina: de bron kan meer hebben (#5)
    vo_context: bool  # de sectorselectie liet vo-codes toe: de lading is (deels) vo-context (#879)


@dataclasses.dataclass(frozen=True)
class _Alternatief:
    """De smallere telling naast de standaard (#658): beide totalen in één aanroep, de smallere ook los herlaadbaar."""

    filters_beide: dict | None
    filters_smaller: dict | None


def _alternatief(dataset_id: str, selectie: dict, standaard, col_defs) -> _Alternatief | None:
    """De filters voor de aanroep met beide totalen en voor de smallere telling alleen; None als de tabel dat niet kan.

    Een weigering van de selectie of de preflight is hier geen fout: dan blijft het bij de standaard alleen.
    """
    gecompileerd = []
    for beide in (True, False):
        alt = standaard.alternatief(selectie, beide=beide)
        uitkomst = cbs_selectie.compileer(dataset_id, alt, col_defs)
        if isinstance(uitkomst, str) or cbs_preflight.preflight(dataset_id, alt, col_defs):
            return None
        gecompileerd.append(uitkomst or None)
    return _Alternatief(*gecompileerd)


def bronparams(
    dataset_id: str, filters: dict | None, vo_context: bool
) -> tuple[dict, scopeprofiel.CbsSectorselectie | None] | str:
    """De parameters van de aanroep naar CBS voor deze filters, met de sectorselectie als de tabel er een heeft; een
    tekst is de weigering. De app (`_haal`, met de paginagrens erbij) en de snippet bouwen hun aanroep hiermee, zodat ze
    dezelfde kolommen en rijen vragen (#945)."""
    params = dict(filters or {})
    if "$select" in params:
        # Een $select zonder de dimensies geeft rijen die niet van elkaar te onderscheiden zijn (#162).
        col_defs = _load_definitions(dataset_id) or {}
        if fout := _onbekende_select(params["$select"], col_defs):
            return fout
        params["$select"] = _select_with_dimensions(params["$select"], _dimension_names(col_defs))
    # Bij een tabel over meer onderwijssoorten ligt de scopegrens vóór de aanroep, en nog eens op de rijen (CH-03).
    sectorselectie = scopeprofiel.cbs_sectorselectie(dataset_id, params, vo_context=vo_context)
    if isinstance(sectorselectie, str):
        return sectorselectie
    return (sectorselectie.params if sectorselectie else params), sectorselectie


def _haal(dataset_id: str, filters: dict | None, vo_context: bool) -> _Opgehaald | str:
    """Eén aanroep naar de bron met de scopegrens ervoor en erna (CH-03); een tekst is de weigering of de bronfout.
    `vo_context` laat bij een tabel over meer onderwijssoorten ook de vo-codes toe (#879)."""
    aanroep = bronparams(dataset_id, {"$top": CBS_ROW_LIMIT, **(filters or {})}, vo_context)
    if isinstance(aanroep, str):
        return aanroep
    params, sectorselectie = aanroep
    try:
        opgehaald = haal_op_met_retry("CBS", lambda: data(dataset_id, **params))
    except Exception as e:
        return fouten.bronfout("CBS", e, _CBS_HERSTEL)
    rows = sectorselectie.rijen(opgehaald) if sectorselectie else opgehaald
    # A full page means the source may hold more: $top (ours or the model's) cut it off (#5).
    vo = bool(sectorselectie and sectorselectie.vo_context)
    return _Opgehaald(opgehaald, rows, len(opgehaald) >= _page_size(params["$top"]), vo)


def _splits(rows: list, standaard) -> tuple[list, list]:
    """De rijen van de standaardtelling en van de smallere, op de code in de dimensie van de standaard."""

    def code(rij: dict) -> str:
        return str(rij.get(standaard.dimensie, "")).strip()

    return [r for r in rows if code(r) == standaard.code], [r for r in rows if code(r) == standaard.smaller]


# Eén vergelijking in een CBS-$filter: `trim(Dimensie) eq 'code'` (cbs_selectie), of zonder trim uit een ouder recept.
_VERGELIJKING = re.compile(r"(?:trim\()?\b(\w+)\)?\s+eq\s+'([^']*)'")


def laadselectie(
    filters: dict | None, df: pd.DataFrame, col_defs: dict, schooljaren: tuple[int, ...] | None
) -> str | None:
    """De selectie van een CBS-lading in woorden, voor de CSV-kop (#1499): per vastgezette dimensie label en code,
    dan de perioden. "Onderwijssoort = Wetenschappelijk onderwijs (A025297); …; perioden 2015/16-2025/26".

    Uit de $filter die de lading vroeg, dus ook bij een herladen recept; het label uit de geladen rijen
    (`<dimensie>_label`). De tijddimensie is geen dimensieselectie: zij staat als perioden achteraan, uit de
    schooljaren in de data. None zonder vastgezette dimensie: dan geen lege regel."""
    filter_ = (filters or {}).get("$filter")
    if not isinstance(filter_, str):
        return None
    tijd = {col for col, d in col_defs.items() if d.get("type") == "TimeDimension"}
    codes: dict[str, list[str]] = {}
    for dimensie, code in _VERGELIJKING.findall(filter_):
        if dimensie not in tijd and dimensie in df.columns and code.strip() not in codes.setdefault(dimensie, []):
            codes[dimensie].append(code.strip())
    if not codes:
        return None
    delen = []
    for dimensie, waarden in codes.items():
        titels: dict[str, str] = {}
        if (labelkolom := dimensie + _LABEL_SUFFIX) in df.columns:
            titels = {str(c).strip(): str(t) for c, t in zip(df[dimensie], df[labelkolom], strict=True) if pd.notna(t)}
        delen.append(f"{dimensie} = " + ", ".join(f"{titels[c]} ({c})" if c in titels else c for c in waarden))
    if schooljaren:
        eerste, laatste = periode.label(schooljaren[0]), periode.label(schooljaren[-1])
        delen.append(f"perioden {eerste}-{laatste}" if eerste != laatste else f"periode {eerste}")
    return "; ".join(delen)


def _bewaar_alternatief(dataset_id, rows, alternatief, standaard, col_defs, meta, bewaar=store.put) -> dict:
    """Bewaar de smallere telling onder een eigen data_key en geef de verwijzing voor het toolresultaat (#658).

    Het model noemt hem alleen als de gebruiker erom vraagt; staat hij onder een eigen key, dan is elk getal
    erin gegrond (citatie, export, herladen). De standaardtelling blijft het antwoord.
    """
    df = _add_dimension_context(pd.DataFrame(rows[:CBS_ROW_LIMIT]), dataset_id, col_defs)
    digest = canoniek.cbs_digest(alternatief.filters_smaller)
    key = f"cbs:{dataset_id}:{digest}" if digest else f"cbs:{dataset_id}"
    bewaar(
        key,
        df,
        dataclasses.replace(
            meta,
            volledig=True,
            laad=("get_cbs_data", {"dataset_id": dataset_id, "filters": alternatief.filters_smaller}),
            laadselectie=laadselectie(alternatief.filters_smaller, df, col_defs, meta.schooljaren),
        ),
    )
    return {
        "label": standaard.smaller_label,
        "code": standaard.smaller,
        "data_key": key,
        **store.rijtelling(len(df), True),
        "preview": df.head(_SAMPLE_ROWS).to_dict(orient="records"),
        "gebruik": (
            "Alleen noemen als de gebruiker erom vraagt (bijvoorbeeld 'zonder extranei'); het antwoord blijft de "
            "standaardtelling in data_key hierboven."
        ),
    }


# Dataset-ID -> vaste noot over wat de tabel níet telt (#1405): het landelijke vsv-cijfer van CBS is niet het cijfer
# nieuwe vsv'ers dat OCW/DUO publiceert.
DEFINITIENOTEN: dict[str, str] = {
    "85368NED": "Niet het cijfer nieuwe vsv'ers van OCW/DUO: andere definitie en populatie "
    "(bekostigd, DUO-registratie, leeftijdsgrens); dat ligt lager.",
}


def get_cbs_data(
    dataset_id: str, filters: dict | None = None, selectie: dict | None = None, sector: str | None = None
) -> str:
    """De tool van het model: de poort van de beurt beslist of een tabel over meer onderwijssoorten haar vo-rijen
    meelaadt (#879), niet het model. Zonder beurt (MCP, evals) blijven ze dicht.

    `sector` hoort in de selectie; het model zet hem soms ernaast (#891). Dat nemen we over, zonder het schema
    ruimer te maken: staat hij ook in `selectie`, dan wint die."""
    if sector is not None and isinstance(selectie, dict) and selectie.get("sector") is None:
        selectie = {**selectie, "sector": sector}
    return laad_cbs_data(dataset_id, filters, selectie, vo_context=ho_markers.vo_deel_poort())


def laad_cbs_data(
    dataset_id: str,
    filters: dict | None = None,
    selectie: dict | None = None,
    *,
    vo_context: bool = False,
    bewaar: Callable[[str, pd.DataFrame, store.KeyMeta], None] | None = None,
) -> str:
    """get_cbs_data met de poort als argument: zo herlaadt een recept (#472) de lading zoals ze was, ook in een
    latere beurt met een andere vraag.

    `bewaar` vangt de geladen tabel op in plaats van de store (#1240): "herhaal deze analyse" haalt de nieuwste stand
    langs dezelfde route en controles, terwijl de store de data van het eerdere antwoord houdt."""
    dataset_id = cbs_tabel_id(dataset_id)  # cbs:85423NED, 85423ned → 85423NED (#370, #912)
    if blokkade := scope_blokkade(dataset_id):
        return blokkade
    _metadata.actueel()
    standaard = None
    alternatief: _Alternatief | None = None
    if selectie is not None:
        # De modelinterface is een gesloten selectie; de OData-parameters bouwt de server
        # (#343, ADR-006). `filters` blijft bestaan voor bewaarde recepten en herladen.
        # Eerst elke dimensie onder haar API-sleutel (#1012): de standaard, de poort en het contract kennen alleen die.
        col_defs_vooraf = _load_definitions(dataset_id)
        if isinstance(selectie, dict):
            met_sleutels = cbs_selectie.met_sleutels(selectie, col_defs_vooraf)
            if isinstance(met_sleutels, str):
                return met_sleutels
            selectie = met_sleutels
        # Waar de tabel een vaste standaard heeft, kiest de code die, niet het model (#653).
        selectie, standaard = cbs_standaard.toegepast(dataset_id, selectie)
        uitkomst = cbs_selectie.compileer(dataset_id, selectie, col_defs_vooraf)
        if isinstance(uitkomst, str):
            return uitkomst
        # Kan de tabel deze codes, periode en sector leveren? Het contract van de package oordeelt vóór de datacall (#370).
        if weigering := cbs_preflight.preflight(dataset_id, selectie, col_defs_vooraf):
            return weigering
        filters = uitkomst or None
        if standaard:
            alternatief = _alternatief(dataset_id, selectie, standaard, col_defs_vooraf)

    opgehaald = _haal(dataset_id, alternatief.filters_beide if alternatief else filters, vo_context)
    if alternatief and (isinstance(opgehaald, str) or opgehaald.truncated):
        # Twee totalen verdubbelen de rijen en de bron kan de aanroep weigeren: dan telt de aanroep zoals voor #658.
        alternatief = None
        opgehaald = _haal(dataset_id, filters, vo_context)
    if isinstance(opgehaald, str):
        return opgehaald
    truncated = opgehaald.truncated
    rows = opgehaald.rows
    rows_alternatief = []
    if alternatief:
        rows, rows_alternatief = _splits(rows, standaard)
    if not rows:
        return _geen_rijen(dataset_id, filters, opgehaald.ruw, truncated, vo_context)

    loaded_defs = _load_definitions(dataset_id)
    col_defs = loaded_defs or {}
    df = _add_dimension_context(pd.DataFrame(rows[:CBS_ROW_LIMIT]), dataset_id, col_defs)
    # De key is de digest van de canonieke filters (#342): dezelfde selectie in een andere
    # spelling (spatiëring, $top op de default) krijgt dezelfde key.
    # Een lading met vo-rijen (#879) is andere data onder dezelfde filters: een eigen key, en het recept onthoudt het.
    vo = opgehaald.vo_context
    filter_digest = canoniek.cbs_digest(filters, vo_context=vo)
    key = f"cbs:{dataset_id}:{filter_digest}" if filter_digest else f"cbs:{dataset_id}"
    kolom = next((col for col, d in col_defs.items() if d.get("type") == "TimeDimension"), None)
    schooljaren = periode.dekking(df, "cbs", kolom)
    eenheid, afronding_bekend = _afronding(dataset_id)
    # De dag waarop CBS de tabel het laatst bijwerkte (TableInfos.Modified), niet het einde van de cijfers: dat zijn de
    # perioden (#496, F-03). Live gevraagd (#864); antwoordt CBS niet, dan de catalogus, een momentopname van de package.
    bijgewerkt_op = bron_laatste_update(dataset_id) or catalogus_laatste_update(dataset_id)
    store_meta = store.KeyMeta(
        bron="cbs",
        dataset=dataset_id,
        volledig=not truncated,
        periodekolom=kolom,
        schooljaren=schooljaren,
        afronding=eenheid,
        # Wat de tabel telt en waar de reeks eindigt, uit data/domeinregels.toml, voor het Telling-blok (#1474).
        telregels=duo_meta.telregels(dataset_id),
        laad=("get_cbs_data", {"dataset_id": dataset_id, "filters": filters, **({"vo_context": True} if vo else {})}),
        kolomtitels=kolomtitels(col_defs, schooljaren),
        bijgewerkt_op=bijgewerkt_op,
        vo_context=vo,
        laadselectie=laadselectie(filters, df, col_defs, schooljaren),
    )
    # De dimensies vóór de tabel: store.put leest eraan af welke lege cel een combinatie is die niet bestaat (#1213).
    dims = _dimension_names(col_defs)
    if dims:  # een mislukte DataProperties-call mag een eerdere registratie niet wissen
        register_dimensions(dataset_id, dims)
        register_units(dataset_id, {col: d["unit"] for col, d in col_defs.items() if d.get("unit")})
    if bewaar is not None:
        bewaar(key, df, store_meta)
    else:
        store.put(key, df, store_meta)
        if not vo:  # een key van vóór #342 is nooit een lading met vo-rijen
            store.alias(canoniek.legacy_cbs_key(dataset_id, filters), key)
    schema = [
        {
            "kolom": col,
            "type": str(df[col].dtype),
            "voorbeelden": sample_values(df[col], 5),
            **({"definitie": d} if (d := _column_definition(col, col_defs)) else {}),
            **({"eenheid": col_defs[col]["unit"]} if col in col_defs and col_defs[col].get("unit") else {}),
        }
        for col in df.columns
    ]
    preview = df.head(_SAMPLE_ROWS).to_dict(orient="records")

    result = {
        "data_key": key,
        "catalogus_titel": bron_titel(dataset_id, vo_context=vo),
        # De vo-rijen zijn context, geen studenten (#879): het model telt ze niet bij mbo, hbo of wo op.
        **({"context": scopeprofiel.VO_CONTEXT_ETIKET} if vo else {}),
        # Een tabel die CBS niet meer bijwerkt, zegt dat zelf (#865): het model kan het noemen of een opvolger zoeken.
        **(archief(dataset_id) or {}),
        **store.rijtelling(len(df), not truncated),
        "kolommen": schema,
        "preview": preview,
    }

    if schooljaren:
        result["beschikbare_schooljaren"] = periode.labels(schooljaren)

    if bijgewerkt_op:
        result["laatste_update"] = bijgewerkt_op
    result["opgehaald_op"] = f"{store_meta.opgehaald_op.astimezone():%Y-%m-%d}"

    if loaded_defs is None:
        result["metadata_ontbreekt"] = (
            "CBS-metadata (DataProperties) kon niet worden opgehaald: kolomdefinities, eenheden "
            "en dimensielabels ontbreken in dit resultaat. Noem dat als je de cijfers duidt."
        )

    if standaard:
        result["standaardselectie"] = standaard.uitleg()

    if alternatief and rows_alternatief:
        result["alternatieve_telling"] = _bewaar_alternatief(
            dataset_id, rows_alternatief, alternatief, standaard, col_defs, store_meta, bewaar or store.put
        )

    # Een tabel waarvan het cijfer vaak wordt verward met een ander gepubliceerd cijfer, zegt dat zelf (#1405).
    if noot := DEFINITIENOTEN.get(dataset_id.upper()):
        result["definitienoot"] = noot

    # Een AZW-tabel van CBS DataDerden (#1675): bron, laatste studiejaar, beperking en onderdrukkingsregel.
    laatste = periode.label(max(schooljaren)) if schooljaren else None
    if azw := dataderden_lading(dataset_id, laatste):
        result["dataderden"] = azw

    if eenheid:
        result["afronding"] = cbs_afronding.noot(eenheid)
    elif not afronding_bekend:
        result["afronding_onbekend"] = cbs_afronding.ONBEKEND

    if truncated:
        result["waarschuwing"] = (
            f"Afgekapt op {len(df)} rijen. Verfijn de selectie (pin meer dimensies, kies minder periodes of onderwerpen)."
        )

    return json.dumps(result, ensure_ascii=False, separators=(",", ":"), default=str)


def _dimensierijen(dataset_id: str, dimension_name: str) -> tuple[dict, ...]:
    """De rijen van een dimensie onder de naam die het model gaf; weigert de bron die, dan onder de API-naam.

    dataset_details toont de leesbare titel ("Geboorteland (ouders)"), de bron vraagt de sleutel (#892).
    """
    try:
        return _dimension_rows(dataset_id, dimension_name)
    except Exception:
        sleutel = cbs_selectie.dimensiesleutel(_load_definitions(dataset_id) or {}, dimension_name)
        if sleutel is None or sleutel == dimension_name:
            raise
        return _dimension_rows(dataset_id, sleutel)


def _omschrijving(rij: dict) -> str | None:
    """De CBS-Description op één regel, als ze iets toevoegt: niet leeg en niet de titel zelf (#1494)."""
    tekst = " ".join(str(rij.get("Description") or "").split())
    titel = " ".join(str(rij.get("Title") or "").split())
    if not tekst or tekst.rstrip(".").casefold() == titel.rstrip(".").casefold():
        return None
    return tekst


def _dimensiewaarde(rij: dict) -> str | dict:
    """De titel; met omschrijving of status een dict {titel, omschrijving?, status?}."""
    omschrijving, status = _omschrijving(rij), rij.get("Status")
    if not omschrijving and not status:
        return rij["Title"]
    waarde = {"titel": rij["Title"]}
    if omschrijving:
        waarde["omschrijving"] = omschrijving
    if status:
        waarde["status"] = status
    return waarde


def get_cbs_dimension(dataset_id: str, dimension_name: str) -> str:
    """Code → titel en omschrijving (#1494): de titel, of {titel, omschrijving} als CBS een omschrijving geeft die
    iets toevoegt; bij een dimensie met status (Perioden) {titel, status} plus de omschrijving als die er is (#180)."""
    dataset_id = cbs_tabel_id(dataset_id)
    if blokkade := scope_blokkade(dataset_id):
        return blokkade
    _metadata.actueel()
    try:
        rows = _dimensierijen(dataset_id, dimension_name)
    except Exception as e:
        if fouten.onbereikbaar(e):
            # Bij uitval is de dimensielijst leeg: "niet gevonden" zou het model laten zoeken (#1421).
            return fouten.bronfout("CBS", e)
        return fouten.bronfout(
            "CBS",
            e,
            f" Dimensie '{dimension_name}' niet gevonden in {dataset_id}. "
            f"Beschikbare dimensies: {_dimension_names(_load_definitions(dataset_id) or {})}. "
            "De status van een periode is geen dimensie: die staat bij Perioden en als "
            f"kolom {_PERIODESTATUS} in get_cbs_data.",
        )
    values = {r["Key"]: _dimensiewaarde(r) for r in rows}
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))
