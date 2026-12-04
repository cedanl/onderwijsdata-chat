import json
from datetime import date

import pandas as pd
from onderwijsbronnen.rio import fetch, filtercontract, valideer_filters

from core.config import RIO_PAGE_SIZE
from core.tijd import vandaag_nl

from . import bronretry, fouten, ho_markers, scopeprofiel, store
from .catalog import bron_id, bron_titel, scope_blokkade
from .columns import sample_values

_SAMPLE_ROWS = 5
_PAGING = frozenset({"page", "pageSize"})


def rio_filters(resource: str) -> list[str]:
    """De serverfilters van een RIO-resource, uit het filtercontract van riodata; leeg als onbekend."""
    filters = filtercontract()["resources"].get(resource, {}).get("filters", [])
    return [f["naam"] for f in filters]


def _peil(resource: str, filters: dict) -> tuple[str | None, str]:
    """Van welke dag de stand is die deze aanroep ophaalt, en hoe dat in het manifest staat (#718).

    RIO is een levend register met tijdreizen via `datumGeldigOp`. Zonder dat filter krijg je de stand van het moment
    van de aanroep en geeft dezelfde aanroep later een andere stand. De dag van vandaag geeft dezelfde rijen als geen
    filter (gemeten op elf resources), dus de aanroep zet hem zelf, en snippet en manifest noemen hem. Een eigen
    `datumGeldigOp` van de gebruiker blijft staan. Een resource zonder dat filter heeft geen dag: alleen de laaddatum.
    """
    gevraagd = filters.get("datumGeldigOp") or (
        vandaag_nl().isoformat() if "datumGeldigOp" in rio_filters(resource) else None
    )
    if gevraagd is None:
        return None, f"opgehaald op {vandaag_nl():%d-%m-%Y}"
    try:
        return str(gevraagd), f"stand van {date.fromisoformat(str(gevraagd)):%d-%m-%Y}"
    except ValueError:
        return str(gevraagd), f"stand van {gevraagd}"


def _filter_hint(allowed: list[str]) -> str:
    return f" Toegestane filters: {allowed} (exacte waarden, geen operatoren als __contains)." if allowed else ""


def _filterfout(resource: str, filters: dict) -> str | None:
    """Wat er mis is aan resource of filters, met de herstelhint van riodata; None als RIO ze accepteert.

    Een ongeldig filter of een ongeldige waarde kost anders een HTTP 400, waarna het
    model in een ongefilterde eerste pagina gaat zoeken (#186). Het filtercontract komt
    uit de OpenAPI-spec van RIO: ook enum-waarden ("G", niet "OPEN") en datums (#353, #373).
    """
    # Paging zet get_rio_data zelf; een getal als code ("erkendeopleidingscode": 25295)
    # stuurt httpx als tekst door, dus toetsen we het ook zo.
    params = {k: v if isinstance(v, str) else str(v) for k, v in filters.items() if k not in _PAGING}
    try:
        problemen = valideer_filters(resource, params)
    except ValueError as e:
        # Het filtercontract uit de OpenAPI-spec, lokaal en vast: die tekst mag naar het model.
        return fouten.melding(fouten.Fout.BRON_WEIGERT, str(e))
    # 'waarschuwing': de catalogus noemt het filter, de spec niet; RIO beslist zelf.
    herstel = [p["herstel"] for p in problemen if p["probleem"] != "waarschuwing"]
    if not herstel:
        return None
    return (
        f"RIO-resource '{resource}' weigert deze filters: {' '.join(herstel)} "
        "(exacte waarden, geen operatoren als __contains)."
    )


def get_rio_data(resource: str, filters: dict | None = None) -> str:
    """De tool van het model: de poort van de beurt beslist of een vo- of vavo-type mag (#880), niet het model.
    Zonder beurt (MCP, evals) blijven ze dicht."""
    return laad_rio_data(resource, filters, vo_context=ho_markers.vo_deel_poort())


def laad_rio_data(resource: str, filters: dict | None = None, *, vo_context: bool = False) -> str:
    """get_rio_data met de poort als argument: zo herlaadt een recept (#472) de lading zoals ze was."""
    resource = bron_id(resource)  # rio:erkenningen is dezelfde resource als erkenningen (#356)
    # Eerst het filtercontract: dat noemt bij een tikfout de bedoelde resource.
    if fout := _filterfout(resource, filters or {}):
        return fout
    if blokkade := scope_blokkade(resource):
        return blokkade
    if ontbreekt := scopeprofiel.sectorfilter_ontbreekt(resource, filters or {}, vo_context=vo_context):
        return ontbreekt
    # Een vo- of vavo-type: de pagina is vo-context, in de bronregel en in het recept (#880).
    vo = scopeprofiel.rio_vo_context(resource, filters or {})
    # Eén pagina van RIO_PAGE_SIZE-rijen: volledige paginatie blokkeert bij
    # upstream 4xx op een late pagina (#159). Een grotere pageSize uit filters
    # zou onderstaande slice toch weer afkappen.
    geldig_op, peilmoment = _peil(resource, filters or {})
    params = {
        **(filters or {}),
        **({"datumGeldigOp": geldig_op} if geldig_op else {}),
        "page": 0,
        "pageSize": RIO_PAGE_SIZE,
    }
    try:
        results = bronretry.haal_op_met_retry("RIO", lambda: fetch(resource, **params))
    except Exception as e:
        uitleg = f" Resource '{resource}' met filters {filters or {}}.{_filter_hint(rio_filters(resource))}"
        return fouten.bronfout("RIO", e, uitleg)

    if not results:
        return f"Geen resultaten voor RIO resource '{resource}' met filters {filters or {}}."

    df = pd.DataFrame(results[:RIO_PAGE_SIZE])
    filter_suffix = "_".join(f"{k}={v}" for k, v in sorted((filters or {}).items()) if k not in ("page", "pageSize"))
    key = f"rio:{resource}:{filter_suffix}" if filter_suffix else f"rio:{resource}"

    schema = [
        {
            "kolom": col,
            "type": str(df[col].dtype),
            "voorbeelden": sample_values(df[col], 5),
        }
        for col in df.columns
    ]
    preview = df.head(_SAMPLE_ROWS).to_dict(orient="records")
    # RIO levert geen totaal-aantal (#170): een volle pagina betekent dat er
    # waarschijnlijk meer rijen zijn. Geen "totaal_rijen" zoals bij CBS/DUO: die
    # naam las het model als registertotaal (#177).
    meer_beschikbaar = len(results) >= RIO_PAGE_SIZE
    # Pas cachen als de beschrijving gelukt is: een mislukte tool mag geen data achterlaten.
    store.put(
        key,
        df,
        store.KeyMeta(
            bron="rio",
            dataset=resource,
            volledig=not meer_beschikbaar,
            laad=("get_rio_data", {"resource": resource, "filters": filters, **({"vo_context": True} if vo else {})}),
            peilmoment=peilmoment,
            geldig_op=geldig_op,
            vo_context=vo,
        ),
    )
    result = {
        "data_key": key,
        "catalogus_titel": bron_titel(resource, vo_context=vo),
        **({"context": scopeprofiel.VO_CONTEXT_ETIKET} if vo else {}),
        "opgehaalde_rijen": len(df),
        "meer_beschikbaar": meer_beschikbaar,
        "kolommen": schema,
        "preview": preview,
    }
    if meer_beschikbaar:
        result["waarschuwing"] = (
            f"Afgekapt op {RIO_PAGE_SIZE} rijen (één pagina); dit is geen telling. "
            "RIO levert geen totaal-aantal: beantwoord 'hoeveel'-vragen over het "
            "register niet met deze data. Verfijn met filters of gebruik DUO/CBS voor aantallen."
        )

    return json.dumps(result, ensure_ascii=False, separators=(",", ":"), default=str)
