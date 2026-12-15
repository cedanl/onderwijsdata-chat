import time
from typing import Any

from core import config, foutmelding

from . import argumenten, beschikbaarheid, fouten, store
from .accreditatie import get_accreditatie
from .analysis import run_analysis
from .arbeidsmarkt import get_roa_benchmark, get_uwv_vacatures
from .catalog import catalogus_telling, dataset_details, search_catalog
from .cbs import get_cbs_data, get_cbs_dimension
from .collegegeld import get_collegegeld
from .duo import get_duo_data
from .financien import get_bestuursfinancien
from .herkomst_studenten import get_studenten_herkomst
from .inspectie import get_inspectieoordeel
from .inspectie_vo import get_inspectieoordeel_vo
from .koppel import koppel_data
from .kpi import compute_kpi
from .kwaliteitsafspraken import get_kwaliteitsafspraken_mbo
from .maten import get_maat
from .mbo_indicatoren import get_mbo_indicatoren
from .mbo_locaties import get_mbo_studenten_locatie
from .outcome import outcome  # noqa: F401
from .plot import create_choropleth_map, create_plot
from .profiel import dataset_profiel
from .query import query_data
from .relaties import relatie
from .rendement_mbo import get_rendement_mbo
from .rio import get_rio_data
from .rio_instelling import get_rio_instelling
from .schemas import (
    TOOL_COMPUTE_KPI,
    TOOL_CREATE_CHOROPLETH_MAP,
    TOOL_CREATE_PLOT,
    TOOL_DATASET_COUNTS,
    TOOL_DATASET_DETAILS,
    TOOL_DATASET_PROFIEL,
    TOOL_FORMULIER_VOORLEGGEN,
    TOOL_GET_ACCREDITATIE,
    TOOL_GET_BESTUURSFINANCIEN,
    TOOL_GET_CBS_DATA,
    TOOL_GET_CBS_DIMENSION,
    TOOL_GET_COLLEGEGELD,
    TOOL_GET_DUO_DATA,
    TOOL_GET_INSPECTIEOORDEEL,
    TOOL_GET_INSPECTIEOORDEEL_VO,
    TOOL_GET_KWALITEITSAFSPRAKEN_MBO,
    TOOL_GET_MAAT,
    TOOL_GET_MBO_INDICATOREN,
    TOOL_GET_MBO_STUDENTEN_LOCATIE,
    TOOL_GET_ONTSTANE_VACATURES,
    TOOL_GET_RENDEMENT_MBO,
    TOOL_GET_RIO_DATA,
    TOOL_GET_RIO_INSTELLING,
    TOOL_GET_ROA_BENCHMARK,
    TOOL_GET_STUDENTEN_HERKOMST,
    TOOL_GET_STUDIEKEUZE,
    TOOL_GET_UWV_VACATURES,
    TOOL_GET_VACATURES,
    TOOL_GET_WO_PERSONEEL,
    TOOL_KOPPEL_DATA,
    TOOL_QUERY_DATA,
    TOOL_RELATIE,
    TOOL_RUN_ANALYSIS,
    TOOL_SCHEMAS,
    TOOL_SEARCH_CATALOG,
    TOOL_VERGELIJKINGSGROEP,
)
from .studiekeuze import get_studiekeuze
from .vacatures import get_ontstane_vacatures, get_vacatures
from .vergelijkingsgroep import vergelijkingsgroep
from .wo_personeel import get_wo_personeel

# Wat elders in de toolset naar run_analysis verwijst, en wat er zonder die tool staat (#1704).
_VERWIJZINGEN_RUN_ANALYSIS = (
    (' Koppel nooit met een eigen merge of how="left" in run_analysis.', ""),
    ("(query_data, run_analysis, create_plot werken erop)", "(query_data, create_plot werken erop)"),
    (
        "Schrijf geen eigen merge in run_analysis en filter vóór de koppeling niet op een lege waarde.",
        "Filter vóór de koppeling niet op een lege waarde.",
    ),
)


def zonder_run_analysis(schemas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """De toolset zonder run_analysis en zonder de verwijzingen ernaar in andere toolbeschrijvingen (#1704)."""
    uit = []
    for schema in schemas:
        functie = schema["function"]
        if functie["name"] == TOOL_RUN_ANALYSIS:
            continue
        omschrijving = functie.get("description", "")
        for oud, nieuw in _VERWIJZINGEN_RUN_ANALYSIS:
            omschrijving = omschrijving.replace(oud, nieuw)
        uit.append({**schema, "function": {**functie, "description": omschrijving}})
    return uit


# De toolset voor het model (agent/run.py). Met RUN_ANALYSIS_ENABLED uit zonder run_analysis; vastgelegd bij het
# starten, zoals WOPI en de Studiekeuzedatabase. `TOOL_SCHEMAS` blijft de volledige lijst (argumenten, metatekst).
SCHEMAS = TOOL_SCHEMAS if config.run_analysis_toegestaan() else zonder_run_analysis(TOOL_SCHEMAS)

LABELS = {
    TOOL_SEARCH_CATALOG: "Catalogus doorzocht",
    TOOL_DATASET_DETAILS: "Datasetdetails opgehaald",
    TOOL_DATASET_COUNTS: "Catalogus geteld",
    TOOL_DATASET_PROFIEL: "Tabel geprofileerd",
    TOOL_FORMULIER_VOORLEGGEN: "Formulier voorgelegd",
    TOOL_GET_CBS_DATA: "CBS data opgehaald",
    TOOL_GET_CBS_DIMENSION: "CBS dimensie opgehaald",
    TOOL_GET_RIO_DATA: "RIO data opgehaald",
    TOOL_GET_RIO_INSTELLING: "Instelling in RIO opgezocht",
    TOOL_GET_DUO_DATA: "DUO dataset geladen",
    TOOL_GET_MAAT: "Vaste maat opgehaald",
    TOOL_VERGELIJKINGSGROEP: "Vergelijkingsgroep van het dashboard opgehaald",
    TOOL_QUERY_DATA: "Data gefilterd",
    TOOL_RELATIE: "Relaties opgezocht",
    TOOL_KOPPEL_DATA: "Tabellen gekoppeld",
    TOOL_RUN_ANALYSIS: "Analyse uitgevoerd",
    TOOL_COMPUTE_KPI: "KPI berekend",
    TOOL_CREATE_PLOT: "Grafiek aangemaakt",
    TOOL_CREATE_CHOROPLETH_MAP: "Kaart aangemaakt",
    TOOL_GET_VACATURES: "CBS vacatures per provincie opgehaald",
    TOOL_GET_ONTSTANE_VACATURES: "CBS vacatures per beroep opgehaald",
    TOOL_GET_UWV_VACATURES: "UWV vacatures (archief) opgehaald",
    TOOL_GET_ROA_BENCHMARK: "ROA benchmark opgehaald",
    TOOL_GET_INSPECTIEOORDEEL: "Inspectie-oordeel opgehaald",
    TOOL_GET_INSPECTIEOORDEEL_VO: "Inspectie-oordelen vo-scholen opgehaald (vo-context)",
    TOOL_GET_MBO_INDICATOREN: "Mbo-indicatoren opgehaald",
    TOOL_GET_RENDEMENT_MBO: "Diploma's na 3 jaar per eerstejaars opgehaald",
    TOOL_GET_KWALITEITSAFSPRAKEN_MBO: "Kwaliteitsafspraken mbo opgehaald",
    TOOL_GET_MBO_STUDENTEN_LOCATIE: "Mbo-studenten per onderwijslocatie opgehaald",
    TOOL_GET_STUDENTEN_HERKOMST: "Herkomst van eerstejaars opgehaald",
    TOOL_GET_ACCREDITATIE: "Accreditatie opgezocht",
    TOOL_GET_COLLEGEGELD: "Collegegeld opgezocht",
    TOOL_GET_WO_PERSONEEL: "Personeel universiteiten opgehaald",
    TOOL_GET_BESTUURSFINANCIEN: "Financiën van het bestuur opgehaald",
    TOOL_GET_STUDIEKEUZE: "Studiekeuzedatabase geraadpleegd",
}

_HANDLERS = {
    TOOL_SEARCH_CATALOG: search_catalog,
    TOOL_DATASET_DETAILS: dataset_details,
    TOOL_DATASET_COUNTS: catalogus_telling,
    TOOL_DATASET_PROFIEL: dataset_profiel,
    TOOL_GET_CBS_DATA: get_cbs_data,
    TOOL_GET_CBS_DIMENSION: get_cbs_dimension,
    TOOL_GET_RIO_DATA: get_rio_data,
    TOOL_GET_RIO_INSTELLING: get_rio_instelling,
    TOOL_GET_DUO_DATA: get_duo_data,
    TOOL_GET_MAAT: get_maat,
    TOOL_VERGELIJKINGSGROEP: vergelijkingsgroep,
    TOOL_QUERY_DATA: query_data,
    TOOL_RELATIE: relatie,
    TOOL_KOPPEL_DATA: koppel_data,
    TOOL_RUN_ANALYSIS: run_analysis,
    TOOL_COMPUTE_KPI: compute_kpi,
    TOOL_CREATE_PLOT: create_plot,
    TOOL_CREATE_CHOROPLETH_MAP: create_choropleth_map,
    TOOL_GET_VACATURES: get_vacatures,
    TOOL_GET_ONTSTANE_VACATURES: get_ontstane_vacatures,
    TOOL_GET_UWV_VACATURES: get_uwv_vacatures,
    TOOL_GET_ROA_BENCHMARK: get_roa_benchmark,
    TOOL_GET_INSPECTIEOORDEEL: get_inspectieoordeel,
    TOOL_GET_INSPECTIEOORDEEL_VO: get_inspectieoordeel_vo,
    TOOL_GET_MBO_INDICATOREN: get_mbo_indicatoren,
    TOOL_GET_RENDEMENT_MBO: get_rendement_mbo,
    TOOL_GET_KWALITEITSAFSPRAKEN_MBO: get_kwaliteitsafspraken_mbo,
    TOOL_GET_MBO_STUDENTEN_LOCATIE: get_mbo_studenten_locatie,
    TOOL_GET_STUDENTEN_HERKOMST: get_studenten_herkomst,
    TOOL_GET_ACCREDITATIE: get_accreditatie,
    TOOL_GET_COLLEGEGELD: get_collegegeld,
    TOOL_GET_BESTUURSFINANCIEN: get_bestuursfinancien,
}
# Alleen met de vlag (#936): zonder vlag staat de tool niet in de toolset en is hij ook niet aan te roepen.
if beschikbaarheid.wo_personeel():
    _HANDLERS[TOOL_GET_WO_PERSONEEL] = get_wo_personeel
# Alleen met de sleutel van de Studiekeuzedatabase (#957), net zo.
if beschikbaarheid.studiekeuze():
    _HANDLERS[TOOL_GET_STUDIEKEUZE] = get_studiekeuze


def dispatch(name: str, tool_input: dict) -> tuple[str, Any]:
    handler = _HANDLERS.get(name)
    if not handler:
        return f"Onbekende tool: {name}", None
    if isinstance(key := tool_input.get("data_key"), str):
        # cbs_85353NED en CBS:85353ned vonden niets en kostten een ronde per variant (#331).
        tool_input = {**tool_input, "data_key": store.canoniek(key)}
    if melding := argumenten.onbekende_argumenten(name, handler, tool_input):
        return melding, None
    begin = time.monotonic()
    try:
        # Met tracing een span in de transactie van de beurt of het verzoek (#1702): de naam en de duur, geen argumenten.
        with foutmelding.toolaanroep(name):
            result = handler(**tool_input)
        if isinstance(result, tuple):
            return result
        return result, None
    except Exception as e:
        return fouten.toolfout(name, e, duur=time.monotonic() - begin), None
