import difflib
import hashlib
import json
import logging
import math
import re
import time
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache

import onderwijsbronnen
from onderwijsbronnen import sleutels
from onderwijsbronnen.cbs import dataderden
from onderwijsbronnen.rio.client import zonder_lijstendpoint

from core.config import TOOL_RESULT_MAX_CHARS
from core.logging_util import foutkenmerk, tekst_kenmerk

from . import (
    beschikbaarheid,
    cbs_meta,
    duo_bestandskeuze,
    duo_buiten_ckan,
    duo_correcties,
    duo_meta,
    ho_markers,
    instelling,
    scopeprofiel,
)
from .bron_ids import bron_id
from .definitie import met_voorbeeldstatus
from .schemas import (
    TOOL_GET_BESTUURSFINANCIEN,
    TOOL_GET_CBS_DATA,
    TOOL_GET_DUO_DATA,
    TOOL_GET_KWALITEITSAFSPRAKEN_MBO,
    TOOL_GET_MBO_STUDENTEN_LOCATIE,
    TOOL_GET_ONTSTANE_VACATURES,
    TOOL_GET_RIO_DATA,
    TOOL_GET_ROA_BENCHMARK,
    TOOL_GET_STUDENTEN_HERKOMST,
    TOOL_GET_STUDIEKEUZE,
    TOOL_GET_UWV_VACATURES,
    TOOL_GET_VACATURES,
    TOOL_GET_WO_PERSONEEL,
)

logger = logging.getLogger(__name__)

# Code die search_catalog gebruikt om iets te toetsen, zoekt niet voor het model (#364): haar zoekregels
# en misses zouden in het log lezen als zoekacties van een beurt. Per thread of taak, niet globaal.
_STIL: ContextVar[bool] = ContextVar("catalogus_stil", default=False)


class _AlleenZoekactiesVanHetModel(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not _STIL.get()


logger.addFilter(_AlleenZoekactiesVanHetModel())


@contextmanager
def stil() -> Generator[None]:
    """Zoeken en toetsen in de catalogus zonder logregels, voor code die niet voor het model zoekt."""
    token = _STIL.set(True)
    try:
        yield
    finally:
        _STIL.reset(token)


# Leveranciers waarvoor we search_catalog actief steunen.
# "Inspectie van het Onderwijs" (2 datasets) en "SBB" (2 datasets) staan wel in de ruwe
# catalogus maar hebben geen bruikbare machineleesbare resources — hun structuur is niet
# geschikt voor de query-interfaces (search_catalog, get_*_data). Deze filtered-out state
# is intentioneel: README mag ze niet noemen, want zij zijn niet bereikbaar voor gebruikers.
# UNL (WOPI) staat alleen in de catalogus waar zijn vlag aan staat (_TOOLBRONNEN, #956), de Studiekeuzedatabase van
# LCSK alleen waar haar sleutel staat (#957).
SUPPORTED_LEVERANCIERS = frozenset(
    {"RIO", "DUO", "ROA", "UWV", "UNIVERSITEITEN VAN NEDERLAND", "LANDELIJK CENTRUM STUDIEKEUZE"}
)

# Bronnen waarvan de chat data kan ophalen (get_cbs_data, get_duo_data, get_rio_data).
# ROA en UWV staan wel in de catalogus; zonder datatool mag het model er geen cijfers
# voor geven, en ook niet concluderen dat ze niet bestaan (#200). Twee ervan hebben
# een eigen tool (#441).
CHAT_BRONNEN = ("CBS", "DUO", "RIO")
# Bronnen van het pakket die de chat alleen via een eigen tool leest, met de regel die zegt of die tool hier antwoord
# geeft (tools/beschikbaarheid.py): UNL (WOPI-personeel, #936) staat achter de vlag ENABLE_WO_PERSONEEL. Zonder vlag
# kennen zoeken, details en tellingen de bron niet, zoals `onderwijsbronnen.catalog(source="all")`; met de vlag is het
# record vindbaar als `via_tool` (#956). De vlag is per proces: de catalogus wordt één keer gelezen. De
# Studiekeuzedatabase (#957) net zo, met haar sleutel als vlag.
_TOOLBRONNEN = {"unl": beschikbaarheid.wo_personeel, "skdb": beschikbaarheid.studiekeuze}
# De actuele vacatures (#1226, #1227): CBS-tabellen die get_cbs_data ook laadt, maar hun tool kiest de cijfers (laatste
# kwartaal en gemiddelde, de jaren per beroep) en zegt wat voorlopig is. /version noemt hun laatste periode (#1291).
VACATURETABELLEN = {
    "83599NED": TOOL_GET_VACATURES,
    "85081NED": TOOL_GET_ONTSTANE_VACATURES,
}
_EIGEN_TOOL = {
    "uwv-open-match-data": TOOL_GET_UWV_VACATURES,
    "ais2030": TOOL_GET_ROA_BENCHMARK,
    "financien": TOOL_GET_BESTUURSFINANCIEN,  # DUO's verantwoording uit XBRL, geen CKAN-dataset (#935)
    "kwaliteitsafspraken": TOOL_GET_KWALITEITSAFSPRAKEN_MBO,  # DUO's kwaliteitsafspraken mbo, één xlsx buiten CKAN
    "mbo-studenten-locatie": TOOL_GET_MBO_STUDENTEN_LOCATIE,  # DUO's hoofdinschrijvingen per locatie, CSV's buiten CKAN
    "herkomst-studenten": TOOL_GET_STUDENTEN_HERKOMST,  # DUO's herkomst van eerstejaars mbo en ho, CSV's buiten CKAN
    "wopi": TOOL_GET_WO_PERSONEEL,  # WOPI van UNL (#936)
    "studiekeuzedatabase": TOOL_GET_STUDIEKEUZE,  # Studiekeuzedatabase van LCSK (#957)
    **VACATURETABELLEN,
}
# De datatool per chatbron, voor een dataset zonder eigen tool.
_DATATOOL = {"CBS": TOOL_GET_CBS_DATA, "DUO": TOOL_GET_DUO_DATA, "RIO": TOOL_GET_RIO_DATA}
# Hoe de tellingen een bron met een lange naam noemen.
_KORTE_NAAM = {"Universiteiten van Nederland": "UNL", "Landelijk Centrum Studiekeuze": "LCSK"}

# Vindbaar, package-leesbaar en chat-opvraagbaar zijn drie statussen (#356). Elke zoekhit en elk
# detailrecord zegt welke; de chat beslist, de package meldt alleen wat ze kan lezen.
STATUS_OPVRAAGBAAR = "opvraagbaar"  # get_cbs_data, get_duo_data of get_rio_data laadt hem
STATUS_VIA_TOOL = "via_tool"  # een eigen tool (UWV, ROA, financiën, WOPI, SKDB) die hier antwoord geeft, geen datatool
STATUS_ALLEEN_DOCUMENTATIE = "alleen_documentatie"  # de bron heeft alleen een PDF of changelog
STATUS_ALLEEN_CATALOGUS = "alleen_catalogus"  # vindbaar en voor de package leesbaar, maar zonder chat-adapter
_NIET_OPVRAAGBAAR = {
    "opvraagbaar": False,
    "melding": (
        "Deze bron staat in de catalogus, maar is in de chat niet op te vragen: er is geen "
        "datatool voor. Noem de dataset, geef er geen cijfers voor, en zeg niet dat de bron niet bestaat."
    ),
}
# Een bron met een eigen tool die in deze omgeving geen cijfers geeft (#956): de financiën tot DUO de licentie
# bevestigt. Het record blijft vindbaar met wat er niet kan; het model noemt de bron, maar roept de tool niet aan.
_NIET_IN_DEZE_OMGEVING = {
    "opvraagbaar": False,
    "melding": (
        "Deze bron heeft een eigen tool, maar die geeft in deze omgeving geen cijfers (de licentie is nog niet "
        "bevestigd). Noem de dataset, geef er geen cijfers voor, en zeg niet dat de bron niet bestaat."
    ),
}
# RIO LOD API v3 (#627): een register dat alleen als sub-resource van een ander record bestaat
# (cohorten, contactadressen, onderwijslocatiegebruiken) heeft geen lijst om uit te laden.
_ALLEEN_SUBRESOURCE = {
    "opvraagbaar": False,
    "melding": (
        "Dit RIO-register heeft in de RIO-API geen lijst-endpoint: het bestaat alleen als onderdeel van een "
        "ander record (bijvoorbeeld de cohorten van één aangeboden opleiding). De chat haalt het niet op. "
        "Noem de dataset, geef er geen cijfers voor, en zeg niet dat de bron niet bestaat."
    ),
}


# Formaten die onderwijsbronnen.duo.load als tabel leest. Een DUO-changelog is alleen een PDF (#408).
_TABELFORMATEN = frozenset({"CSV", "XLSX", "XLS"})
_ALLEEN_DOCUMENTATIE = {
    "opvraagbaar": False,
    "melding": (
        "Deze dataset bevat alleen documentatie (bijv. een PDF-changelog) en geen tabel: er zijn "
        "geen cijfers uit op te halen. Zoek de dataset met de data zelf."
    ),
}


def eigen_tool(dataset_id: str) -> str | None:
    """De tool die deze dataset ophaalt als het geen datatool is (UWV, ROA, DUO-financiën, WOPI); None anders."""
    return _EIGEN_TOOL.get(dataset_id)


def ophaaltool(dataset_id: str) -> str | None:
    """De tool die de data van deze dataset ophaalt, in elke spelling van het ID (#999): haar eigen tool
    (`skdb:studiekeuzedatabase` → get_studiekeuze), anders de datatool van haar bron (CBS, DUO, RIO → get_*_data);
    None als de catalogus de dataset niet kent of er geen tool voor heeft."""
    kaal = bron_id(dataset_id)
    return eigen_tool(kaal) or _DATATOOL.get(leverancier(kaal) or "")


def _cbs_eigen_tool(entry: dict) -> dict:
    """Een CBS-tabel met een eigen tool (de vacatures, #1226, #1227): de treffer en het detailrecord wijzen haar aan.
    get_cbs_data laadt de ruwe tabel ook; de tool kiest de cijfers en zegt wat voorlopig is. Leeg bij een andere tabel."""
    if not (tool := _EIGEN_TOOL.get(str(entry.get("_cbs_id") or ""))):
        return {}
    return {
        "via_tool": tool,
        "melding": f"Gebruik {tool} voor deze tabel: die kiest de cijfers en zegt wat voorlopig is; get_cbs_data geeft "
        "alleen de ruwe tabel.",
    }


def _eigen_tool_hier(entry: dict) -> bool | None:
    """Heeft dit record een eigen tool, en geeft die hier antwoord (tools/beschikbaarheid.py)? None zonder eigen tool."""
    tool = _EIGEN_TOOL.get(scopeprofiel.dataset_id(entry) or "")
    return None if tool is None else beschikbaarheid.tool(tool)


def _via_chat(entry: dict) -> bool:
    return str(entry.get("leverancier", "")).upper() in CHAT_BRONNEN


def _is_tabel(resource: dict) -> bool:
    """Zonder opgegeven formaat beslist riodata bij het laden; alleen een bekend ander formaat valt af."""
    return not resource.get("format") or str(resource["format"]).upper() in _TABELFORMATEN


def _tabelbestanden(entry: dict) -> list[tuple[int, str]]:
    return [(i, r.get("naam") or "") for i, r in enumerate(entry.get("_resources") or []) if _is_tabel(r)]


def status(entry: dict) -> str:
    """Wat de chat met deze catalogusregel kan: opvraagbaar, via een eigen tool, of alleen noemen (#356)."""
    if entry.get("_cbs_id"):
        return STATUS_OPVRAAGBAAR
    if (hier := _eigen_tool_hier(entry)) is not None:
        # Een eigen tool die hier alleen een melding geeft, is geen weg naar cijfers (#956).
        return STATUS_VIA_TOOL if hier else STATUS_ALLEEN_CATALOGUS
    if not _via_chat(entry):
        return STATUS_ALLEEN_CATALOGUS
    if (resource := entry.get("_rio_resource")) and zonder_lijstendpoint(resource):
        return STATUS_ALLEEN_CATALOGUS
    if entry.get("_resources") and not _tabelbestanden(entry):
        return STATUS_ALLEEN_DOCUMENTATIE
    return STATUS_OPVRAAGBAAR


def _niet_opvraagbaar(entry: dict) -> dict | None:
    """Waarom de chat geen data voor deze catalogusregel kan ophalen; None als het wel kan."""
    soort = status(entry)
    if soort == STATUS_OPVRAAGBAAR:
        return None
    if soort == STATUS_VIA_TOOL:
        tool = _EIGEN_TOOL[scopeprofiel.dataset_id(entry) or ""]
        return {
            "status": soort,
            "via_tool": tool,
            "melding": f"Op te vragen met {tool}; get_*_data, query_data en run_analysis werken hier niet op.",
        }
    if soort == STATUS_ALLEEN_DOCUMENTATIE:
        return {"status": soort, **_ALLEEN_DOCUMENTATIE}
    if _eigen_tool_hier(entry) is False:
        return {"status": soort, **_NIET_IN_DEZE_OMGEVING}
    if (resource := entry.get("_rio_resource")) and zonder_lijstendpoint(resource):
        return {"status": soort, **_ALLEEN_SUBRESOURCE}
    return {"status": soort, **_NIET_OPVRAAGBAAR}


_DETAIL_FIELDS = frozenset({"_kolommen", "_kolomtypes", "_kolomdefinities"})

# Nederlandse stopwoorden + vraagwoorden die ruis veroorzaken
_STOPWOORDEN = frozenset(
    {
        "de",
        "het",
        "een",
        "en",
        "of",
        "aan",
        "bij",
        "voor",
        "in",
        "op",
        "uit",
        "met",
        "van",
        "naar",
        "is",
        "zijn",
        "ben",
        "was",
        "waren",
        "dit",
        "dat",
        "deze",
        "die",
        "hoe",
        "wat",
        "waar",
        "wanneer",
        "wie",
        "welke",
        "waarom",
        "kan",
        "mag",
        "moet",
        "wil",
        "zal",
        "zou",
        "krijgt",
        "krijgen",
        "heeft",
        "hebben",
        "daar",
        "door",
        "tot",
        "over",
        "om",
        "zonder",
    }
)

# Log-damping coefficient — scales penalty for oversized entries
# Balances large-dataset bias without over-penalizing; see _length_damping_factor
_DAMPING_SCALE = 0.2

_SEARCH_KEEP_FIELDS = frozenset(
    {
        "_cbs_id",
        "_ckan_id",
        "_rio_resource",
        "_unl_id",
        "_skdb_id",
        "_dimensies",
        "_meetwaarden",
        "_geo_niveau",
        "_perioden_formaat",
        "_periode_waarden",
        "_archief",
    }
)


def _zoekkaart(entry: dict) -> dict | None:
    """De DUO-zoekkaart uit riodata (teleenheid, inschrijvingstype, peildatum, uitsluitingen,
    publicatieregels), zonder lege delen; None als de bron er geen heeft (#358, #369)."""
    kaart = entry.get("_zoekkaart")
    if not isinstance(kaart, dict):
        return None
    return {k: v for k, v in kaart.items() if v} or None


# De publieke velden van een zoekhit (#358, stap 1): genoeg om tussen kandidaten te kiezen, niet alles.
# Verrijking voor de catalogussite (voorbeeldvragen, tags, combineerbaar_met, kolomtoelichting,
# niet_geschikt_voor, waardenbereik, doel, beschrijving) blijft in dataset_details: met alles erbij
# woog een RIO-hit 4.800 tekens en gingen 8 van 12 zoektermen bij top_n=15 over het toolbudget van
# 12.000 tekens, zodat het model de afkapmelding las en de rest van de treffers nooit zag.
_SEARCH_PUBLIC_FIELDS = frozenset(
    {
        "identifier",
        "title",
        "bron",
        "status",
        "opvraagbaar",
        "melding",
        "via_tool",
        "leverancier",
        "periode",
        "onderwijstype",
        "samenvatting",
        "niet_geschikt_voor",  # scoort niet, maar hoort bij de keuze (#362)
        "filters",
        "sub_resources",
        "context",
        "archief",
        "beperking",  # een AZW-tabel van CBS DataDerden: alleen zorg en welzijn, AZW-regio's (`_beperking`)
    }
)
# Eén korte tekst per hit: de samenvatting, anders de beschrijving of het doel, afgekapt.
_SAMENVATTING_BRONNEN = ("samenvatting", "beschrijving", "doel")
_SAMENVATTING_MAX = 200
# Lijsten die in een hit lang kunnen worden: de eerste zoveel, met een teller; de rest in dataset_details.
_LIJST_MAX = {"_meetwaarden": 12, "niet_geschikt_voor": 3}


def _begrensd(naam: str, waarde):
    maximum = _LIJST_MAX.get(naam)
    if maximum is None or not isinstance(waarde, list) or len(waarde) <= maximum:
        return waarde
    return [*waarde[:maximum], f"… en {len(waarde) - maximum} meer (zie dataset_details)"]


def _samenvatting(entry: dict) -> str | None:
    tekst = next((str(entry[k]).strip() for k in _SAMENVATTING_BRONNEN if entry.get(k)), None)
    if tekst is None:
        return None
    if len(tekst) <= _SAMENVATTING_MAX:
        return tekst
    return tekst[: _SAMENVATTING_MAX - 1].rstrip() + "…"


def _compacte_hit(entry: dict) -> dict:
    """Een zoekhit: de kernvelden plus de interne velden waarop het model kiest, en één korte
    samenvatting. Bij DUO ook de zoekkaart, zodat teleenheid (personen of inschrijvingen), peildatum
    en afrondingsregel vóór dataset_details zichtbaar zijn. De rest staat in dataset_details (#358)."""
    # Een leeg veld (None, [], {}, "") zegt het model niets en kost per hit tekens; weg ermee.
    hit = {
        k: _begrensd(k, v)
        for k, v in entry.items()
        if (k in _SEARCH_PUBLIC_FIELDS or k in _SEARCH_KEEP_FIELDS) and (v or v is False or v == 0)
    }
    if (samenvatting := _samenvatting(entry)) is not None:
        hit["samenvatting"] = samenvatting
    if kaart := _zoekkaart(entry):
        hit["zoekkaart"] = kaart
    if namen := _sleutelnamen(entry):
        hit["koppelbaar_via"] = ", ".join(namen)
    return hit


# Bij de sleutels in dataset_details (#958): de sleutel plant de koppeling, relatie toetst haar op de geladen data.
_KOPPELPLAN = (
    "Koppel twee datasets alleen op een sleutel die ze allebei hebben; relatie toetst na het laden de kolommen en de "
    "overlap."
)


def _sleutelnamen(entry: dict) -> list[str]:
    """De codesleutels van een record (`_sleutels`, #958), uniek, in de volgorde van `onderwijsbronnen.sleutels`.

    Zonder de namen (instellingsnaam, gemeentenaam): op een naam plant het model geen koppeling (besluit 09-11);
    `relatie` gebruikt ze na het laden nog wel, met een waarschuwing.
    """
    eigen = {p["sleutel"] for p in entry.get("_sleutels") or []}
    return [naam for naam, s in sleutels.SLEUTELS.items() if naam in eigen and not s.op_naam]


def koppelbaar_via(entry: dict) -> str:
    """Voor dataset_details: per sleutel de kolommen ('brin (INSTELLINGSCODE_ACTUEEL), schooljaar (STUDIEJAAR)'), of
    waarom een dataset geen sleutel heeft. Zo plant het model een koppeling vóór het laadt (#958)."""
    if not (namen := _sleutelnamen(entry)):
        return f"geen sleutel naar een andere bron: {entry.get('_sleutels_reden') or 'niet vastgelegd'}"
    kolommen = {n: [p["kolom"] for p in entry["_sleutels"] if p["sleutel"] == n] for n in namen}
    return ", ".join(f"{n} ({', '.join(kolommen[n])})" for n in namen) + f". {_KOPPELPLAN}"


@cache
def _alles() -> dict[str, list[dict]]:
    """De samengevoegde catalogus van onderwijsbronnen (#912): per bron haar records, CBS eerst."""
    return onderwijsbronnen.catalogus()


@cache
def _cbs_alles() -> list:
    return _alles()["cbs"]


@cache
def _cbs() -> list:
    """De CBS-tabellen binnen het chatprofiel mbo/hbo/wo: dezelfde regel als DUO (#355, CH-03)."""
    return [e for e in _cbs_alles() if scopeprofiel.in_scope(e)]


@cache
def _rio_duo_alles() -> list:
    """De andere bronnen in de volgorde van `onderwijsbronnen.catalog(source="all")`: RIO, DUO, ROA, UWV, …."""
    return [
        record
        for bron, records in _alles().items()
        if bron != "cbs" and (bron not in _TOOLBRONNEN or _TOOLBRONNEN[bron]())
        for record in records
    ]


@cache
def _rio_duo() -> list:
    """De RIO/DUO-records binnen het chatprofiel mbo/hbo/wo (#355, #375).

    Zoeken, details, telling en laden volgen deze lijst; tools/scopeprofiel.py beslist. De
    records dragen de correcties op DUO's kolombeschrijvingen (#451).
    """
    return [duo_correcties.catalogusrecord(e) for e in _rio_duo_alles() if scopeprofiel.in_scope(e)]


def _ruw_record(dataset_id: str) -> dict | None:
    """Het record uit de volledige CBS- en riodata-inventaris, ook als het buiten het profiel valt."""
    return next((e for e in [*_cbs_alles(), *_rio_duo_alles()] if scopeprofiel.dataset_id(e) == dataset_id), None)


def _id_kenmerk(dataset_id: str) -> str:
    """Een ID dat de catalogus niet kent is vrije tekst van het model: in het log alleen lengte en hash (#580, #475).

    Geef het ID zoals het model het aanleverde, vóór bron_id een voorvoegsel afhaalt: dan is `id_hash`
    gelijk aan die in CATALOGUS_GELADEN of CATALOGUS_AFWIJKING voor dezelfde invoer. `str()` zoals bron_id:
    een toolargument uit JSON hoeft geen tekst te zijn.
    """
    return tekst_kenmerk(str(dataset_id), "id_")


@cache
def _alle_ids() -> frozenset[str]:
    """Elk ID uit de volledige CBS- en riodata-inventaris in kleine letters, ook buiten het profiel."""
    return frozenset(i.lower() for e in [*_cbs_alles(), *_rio_duo_alles()] if (i := scopeprofiel.dataset_id(e)))


def kent_dataset_id(tekst: str) -> bool:
    """Of `tekst` een dataset-ID uit de volledige inventaris is, in elke spelling (#1021).

    `80040ned`, `cbs:85423NED` en `P01HOINGES` tellen; hoofdletterongevoelig via `bron_id`, nooit `upper()`. Ook een
    record buiten het profiel telt: de gebruiker noemde de dataset, de scopegrens beslist bij het laden. Een kaal ID
    dat bij twee bronnen past, is ook een bekend ID.
    """
    try:
        return bron_id(tekst).lower() in _alle_ids()
    except onderwijsbronnen.AmbigueBronId:
        return True


_NIET_IN_CATALOGUS = "staat niet in de catalogus"


def scope_blokkade(dataset_id: str) -> str | None:
    """Waarom een datatool `dataset_id` niet laadt; None als het binnen het profiel valt.

    Een directe ID uit de vraag of van het model omzeilt de grens niet (#355), ook niet
    bij een herstelpoging met een andere tabel (CH-03).
    """
    ruw = dataset_id
    dataset_id = bron_id(dataset_id)
    binnen = [*_cbs(), *_rio_duo()]
    if any(scopeprofiel.dataset_id(e) == dataset_id for e in binnen):
        return None
    if bekend := _ruw_record(dataset_id):
        # Letterlijk mag: _ruw_record vond een record met precies dit ID, dus geen vrije tekst van het model (#580).
        logger.info("scope_blokkade id=%s buiten profiel", dataset_id)
        return json.dumps(scopeprofiel.buiten_scope_voor(bekend), ensure_ascii=False)
    logger.warning("scope_blokkade %s niet in de catalogus", _id_kenmerk(ruw))
    ids = _vergelijkbare_ids(dataset_id, binnen)
    hint = f" Vergelijkbare datasets: {ids[:3]}." if ids else " Zoek de juiste dataset-ID met search_catalog."
    return f"Dataset '{dataset_id}' {_NIET_IN_CATALOGUS}; zonder scopebesluit laadt de chat hem niet.{hint}"


def is_scopeweigering(uitkomst: str) -> bool:
    """Is `uitkomst` de weigering van `scope_blokkade`: een record buiten het profiel, of een ID dat de catalogus niet
    kent? Dat is een besluit van de app, geen storing van de bron (#1126)."""
    if uitkomst.startswith("{"):
        try:
            geweigerd = json.loads(uitkomst)
        except ValueError:
            return False
        return isinstance(geweigerd, dict) and geweigerd.get("buiten_scope") is True
    return uitkomst.startswith("Dataset '") and _NIET_IN_CATALOGUS in uitkomst


def _vergelijkbare_ids(dataset_id: str, binnen: list[dict]) -> list[str]:
    """De ID's binnen het profiel die `dataset_id` bevatten, als hint bij een onbekend ID.

    Zonder de vo-contextrecords (#573): de hint heeft geen zoekpoort en geen etiket, dus een tikfout
    als `vo` mag ze niet aanbieden. Een directe ID laadt ze nog wel (#557).
    """
    gezocht = dataset_id.lower()
    ids = [i for e in binnen if not scopeprofiel.is_vo_context(e) and (i := scopeprofiel.dataset_id(e))]
    bevat = [i for i in ids if gezocht in i.lower()]
    if bevat:
        return bevat
    # Een tikfout ("85423NEDX", "p01hoingess") bevat het ID niet: de dichtstbijzijnde ID's als herstelopties (#358).
    dichtbij = difflib.get_close_matches(gezocht, [i.lower() for i in ids], n=3, cutoff=0.8)
    per_klein = {i.lower(): i for i in ids}
    return [per_klein[k] for k in dichtbij]


def _dataset_id(entry: dict) -> str:
    """Het ID uit `scopeprofiel.dataset_id` (één lijst, #967); "?" alleen voor een record zonder ID."""
    return scopeprofiel.dataset_id(entry) or "?"


@cache
def catalogus_digest() -> str:
    """Korte hash over de geladen catalogus: een verschoven top-3 is zo terug te voeren op een
    andere catalogus of op een codewijziging (#344)."""
    inhoud = json.dumps([_cbs(), _rio_duo()], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(inhoud.encode()).hexdigest()[:12]


def opvraagbare_ids(bron: str) -> list[str]:
    """De ID's van de datasets van één chatbron (CBS, DUO, RIO) die de chat kan opvragen.

    CBS telt ook gearchiveerde tabellen mee: search_catalog valt daarop terug. Een record binnen het
    profiel dat de chat toch niet kan laden (een RIO-register zonder lijst-endpoint, #627) telt niet mee.
    De telling hieronder en de sweep van de bron-ping (#869) lopen dezelfde lijst langs.
    """
    if bron == "CBS":
        return [_dataset_id(e) for e in _cbs()]
    return [_dataset_id(e) for e in _rio_duo() if e.get("leverancier") == bron and _niet_opvraagbaar(e) is None]


def dataset_counts() -> dict[str, int]:
    """Datasets per bron die de chat met een datatool kan opvragen; bron voor README, docs en systeemprompt."""
    return {bron: len(opvraagbare_ids(bron)) for bron in CHAT_BRONNEN}


def via_tool_ids() -> dict[str, list[str]]:
    """De ID's per bron die de chat alleen via een eigen tool opvraagt, als die tool hier antwoord geeft (#956): wat
    search_catalog als `via_tool` vindt. UWV, ROA, de DUO-financiën waar de licentie het toelaat en WOPI met de vlag."""
    ids: dict[str, list[str]] = {}
    for entry in _rio_duo():
        if status(entry) == STATUS_VIA_TOOL:
            bron = str(entry.get("leverancier", ""))
            ids.setdefault(_KORTE_NAAM.get(bron, bron), []).append(_dataset_id(entry))
    return ids


def via_tool_aantallen() -> dict[str, int]:
    """Het aantal datasets per bron uit `via_tool_ids`."""
    return {bron: len(ids) for bron, ids in via_tool_ids().items()}


def catalogus_aantallen() -> dict[str, int]:
    """Alles wat de chat hier kan opvragen per bron, met een datatool of een eigen tool: voor de startpagina en het
    databronnenvenster (/api/catalog/counts). Verschilt per omgeving; dataset_counts niet."""
    aantallen = dataset_counts()
    for bron, n in via_tool_aantallen().items():
        aantallen[bron] = aantallen.get(bron, 0) + n
    return aantallen


def catalogus_telling() -> str:
    """De telling als toolresultaat: een aantal datasets komt uit code, niet uit zoekresultaten (#168)."""
    return json.dumps(
        {
            "datasets_per_bron": dataset_counts(),
            "via_eigen_tool": via_tool_aantallen(),
            "cbs_gearchiveerd": sum(1 for e in _cbs() if e.get("_archief")),
            "toelichting": (
                "Datasets die hier met een datatool te raadplegen zijn; via_eigen_tool: bronnen met een eigen tool "
                "die hier antwoord geeft. CBS telt gearchiveerde tabellen mee."
            ),
        },
        ensure_ascii=False,
    )


_SYNONYMS: dict[str, list[str]] = {
    "hbo": ["ho", "hoger beroepsonderwijs"],
    "wo": ["ho", "wetenschappelijk onderwijs"],
    "ho": ["hbo", "wo", "hoger onderwijs"],
    "studenten": ["ingeschrevenen", "deelnemers", "leerlingen"],
    "leerlingen": ["deelnemers", "studenten", "ingeschrevenen"],
    "ingeschrevenen": ["studenten", "deelnemers"],
    "instroom": ["eerstejaars", "instromende", "instromers"],
    "eerstejaars": ["instroom", "instromende"],
    "diplomering": ["gediplomeerden", "gediplomeerde", "diploma"],
    "gediplomeerden": ["diplomering", "diploma"],
    "uitval": ["vsv", "voortijdig", "schoolverlaters"],
    "vsv": ["voortijdig", "schoolverlaters", "uitval"],
    "schoolverlaters": ["vsv", "voortijdig", "uitval"],
    "prognose": ["prognoses", "verwachting", "raming"],
    # Aangevuld — deze woorden staan niet in metadata maar worden veel gezocht
    "voltijd": ["vt", "volledig", "fulltijd", "opleidingsvorm"],
    "deeltijd": ["dt", "part-time", "parttijd", "opleidingsvorm"],
    "duaal": ["du", "duale", "leerlingplek", "opleidingsvorm"],
    "opleidingsvorm": ["voltijd", "deeltijd", "duaal", "vt", "dt", "du"],
    "deelname": ["ingeschrevenen", "instroom", "deelnemers"],
    "voortgezet": ["vo", "vso", "leerlingen"],
    "basisonderwijs": ["primair", "po", "leerlingen"],
    "mbo": ["middelbaar", "beroepsonderwijs"],
}


_SPLITSTEKENS = ".,;:!?()\"'"
_VOLZIN_MIN_WOORDEN = 6


def _woorden(query: str) -> list[str]:
    """Kleine letters, zonder leestekens ("VU?" zoekt als "vu")."""
    return [w for w in (w.strip(_SPLITSTEKENS) for w in query.lower().split()) if w]


def _is_volzin(query: str, woorden: list[str]) -> bool:
    return len(woorden) >= _VOLZIN_MIN_WOORDEN or query.rstrip().endswith("?")


def _volzin_hint(query: str, woorden: list[str], trefwoorden: list[str]) -> str | None:
    """Een volzin of vraag wordt als trefwoorden gezocht; zeg dat, zodat het model het afleert (#17)."""
    if not _is_volzin(query, woorden) or trefwoorden == woorden:
        return None
    return (
        f"Query genormaliseerd naar trefwoorden: '{' '.join(trefwoorden)}'. "
        "Gebruik voortaan 2 tot 4 losse trefwoorden, geen volzin of vraag."
    )


def _filter_stopwoorden(words: list[str]) -> list[str]:
    """Remove stopwoorden; fallback to all words if nothing remains."""
    filtered = [w for w in words if w not in _STOPWOORDEN]
    return filtered or words


def _expand_query(words: list[str]) -> list[tuple[str, float]]:
    """Expand query with synonyms, weighted differently.

    User words get full weight (1.0), synonyms get lower weight (0.35).
    This prevents synonyms from overfitting results.
    Example: "ingeschrevenen wo" shouldn't match "Ho-cohorten" equally well.
    """
    weighted = [(w, 1.0) for w in words]
    seen = set(words)
    for w in words:
        for syn in _SYNONYMS.get(w, []):
            if syn not in seen:
                weighted.append((syn, 0.35))
                seen.add(syn)
    return weighted


def _word_match(word: str, text: str) -> bool:
    """Word boundary matching.

    Short terms (≤3 chars) need word boundaries to avoid noise (vo, po, ho, etc).
    Longer terms use prefix matching (query="instel", match="instelling").
    """
    if len(word) <= 3:
        # Word boundary required for short terms
        return bool(re.search(rf"\b{re.escape(word)}\b", text))
    else:
        # Prefix matching for longer terms
        return word in text


def _entry_size(entry: dict) -> int:
    """Calculate total text length of an entry for length normalization."""
    size = 0
    for key, val in entry.items():
        if key.startswith("_"):
            continue
        if isinstance(val, list):
            size += len(" ".join(str(v) for v in val))
        elif isinstance(val, dict):
            size += len(json.dumps(val, ensure_ascii=False))
        else:
            size += len(str(val))
    return size


def _length_damping_factor(entry: dict, reference_size: int = 5000) -> float:
    """Log-damping for large entries.

    Large entries (RIO registers) have more text, thus more random matches.
    Apply logarithmic dampening: log(size/ref) to penalize oversized entries.
    Reference size ~5000 chars (typical stat dataset).
    """
    size = _entry_size(entry)
    if size <= reference_size:
        return 1.0
    # Gentle log damping: avoid over-penalizing large datasets
    # Voorbeeld: 47x zo groot → ln(47) ≈ 3,85 → factor 1 / (1 + 3,85 × 0,2) ≈ 0,57, dus ongeveer 43% straf
    return 1.0 / (1.0 + math.log(size / reference_size) * _DAMPING_SCALE)


_FIELD_WEIGHTS = {
    "bron": 5,
    "tags": 4,
    "voorbeeldvragen": 3,
    "beschrijving": 2,
    "doel": 2,
    "samenvatting": 2,
    "categorie": 2,
    "onderwijstype": 2,
}
_DEFAULT_WEIGHT = 1
# Blijft zichtbaar in het resultaat, maar scoort niet: "Niet geschikt voor gemeente" is geen treffer voor "gemeente" (#350).
_NIET_ZOEKBAAR = frozenset({"niet_geschikt_voor"})
_HISTORISCH = frozenset({"historisch", "historische", "archief", "gearchiveerd", "gearchiveerde"})
# Het onderwijstype VO van een vo-contextrecord dekt de schoolsoorten (#882): de catalogus zegt "VO", een
# doorstroomvraag "vmbo", "havo" of "vwo". Alleen bij VO_CONTEXT, dat achter de zoekpoort staat (#557, #877); een
# tabel over vo en mbo laadt buiten een vo-vraag alleen haar mbo-deel (#879) en krijgt de schoolsoorten dus niet.
_VO_SCHOOLSOORTEN = "vmbo havo vwo"


def _veldtekst(entry: dict, key: str, val) -> str:
    """De doorzoekbare tekst van één veld, in kleine letters."""
    if isinstance(val, list):
        text = " ".join(val)
    elif isinstance(val, dict):
        text = json.dumps(val, ensure_ascii=False)
    else:
        text = str(val)
    if key == "onderwijstype" and scopeprofiel.is_vo_context(entry):
        text = f"{text} {_VO_SCHOOLSOORTEN}"
    return text.lower()


def _score(entry: dict, weighted_words: list[tuple[str, float]]) -> float:
    total = 0
    for key, val in entry.items():
        if key.startswith("_") or key in _NIET_ZOEKBAAR:
            continue

        # Determine field weight: explicit weight or default
        field_weight = _FIELD_WEIGHTS.get(key, _DEFAULT_WEIGHT)
        text = _veldtekst(entry, key, val)

        # Weight word by its user/synonym weight, multiplied by field weight
        total += sum(field_weight * word_weight for w, word_weight in weighted_words if _word_match(w, text))

    # Apply length damping factor
    damping = _length_damping_factor(entry)
    return total * damping


_REGISTERS = frozenset({"DUO", "RIO"})
# Een treffer is pas kandidaat als hij minstens één gebruikersterm raakt en, bij trefwoorden, dit deel (#351).
_MIN_AANDEEL_TERMEN = 0.5
_MIN_TREFWOORDEN = 3


def _geraakte_termen(entry: dict, termen: list[str]) -> set[str]:
    """De door de gebruiker genoemde termen die de treffer raakt; een synoniem is geen bewijs (#351)."""
    return {term for term in termen if _score(entry, [(term, 1.0)])}


def _drempel(query: str, woorden: list[str], termen: list[str]) -> tuple[list[str], int]:
    """De gebruikerstermen die tellen en hoeveel een kandidaat er moet raken (#351).

    In een volzin zijn niet alle woorden criteria: daar volstaat één term. Bij trefwoorden telt elke
    term mee, ook een die geen dataset kent; alleen een instellingsnaam is geen onderwerp.
    """
    if _is_volzin(query, woorden) or len(termen) < _MIN_TREFWOORDEN:
        return termen, 1
    naam = {w for n in instelling.genoemde_namen(query) for w in _woorden(n)}
    kern = [t for t in termen if t not in naam]
    if len(kern) < _MIN_TREFWOORDEN:
        return kern or termen, 1
    return kern, math.ceil(len(kern) * _MIN_AANDEEL_TERMEN)


def geodekking(entry: dict, niveau: str) -> str:
    """Biedt de dataset dit geografische niveau: "ja", "nee" of "onbekend" (#351).

    Een lege `_geo_niveau` is alleen landelijk (#237) als de catalogus de structuur
    kent: CBS-dimensies of DUO/RIO-kolommen zonder regio. Ontbreekt het veld of de
    structuur, dan heeft niemand gekeken; dat is onbekend, niet landelijk.

    Een instellingskolom (INSTELLINGSCODE) is geen geo-niveau: de instellingseenheid maakt
    een register niet regionaal of landelijk. Een DUO/RIO-register met regiokolom telt
    misschien op tot landelijk, maar zonder bewijs is dat onbekend, niet "ja" (testaudit L2).
    """
    niveaus = entry.get("_geo_niveau")
    if niveaus:
        if niveau in niveaus:
            return "ja"
        register = str(entry.get("leverancier", "")).upper() in _REGISTERS
        return "onbekend" if register and niveau == "landelijk" else "nee"
    if niveaus is None or not (entry.get("_dimensies") or entry.get("_kolommen")):
        return "onbekend"
    return "ja" if niveau == "landelijk" else "nee"


def _zoekbaar(entry: dict, vervolgvraag: bool) -> bool:
    """De zoekpoort (#557, #877): een vo-contextrecord uit VO_CONTEXT alleen bij een vraag over vervolgonderwijs.

    Beslist op het catalogusrecord, niet op een ID-string van het model; een directe ID laadt hij
    wel (scope_blokkade), want in_scope laat de record toe.
    """
    return vervolgvraag or not scopeprofiel.is_vo_context(entry)


# Een AZW-tabel van CBS DataDerden telt alleen opleidingen in zorg en welzijn (#1675). Zonder vraag over zorg en welzijn
# (`ho_markers.azw_poort`) is ze reserve, zoals het archief, en komt ze daar ook na het archief: anders stond een
# deeltelling bij "gediplomeerde mbo-studenten" of "inschrijvingen in het hbo" boven de tabel over het hele mbo of hbo.
_AZW_RESERVE = 0.01


def _azw_reserve(entry: dict, zorgvraag: bool) -> bool:
    return not zorgvraag and dataderden.is_dataderden(entry.get("_cbs_id"))


def _azw_weging(entry: dict, zorgvraag: bool) -> float:
    return _AZW_RESERVE if _azw_reserve(entry, zorgvraag) else 1.0


def _context(entry: dict) -> dict:
    """Het etiket voor een treffer of de details van een record uit VO_CONTEXT; op de uitvoer, nooit op het gecachete
    catalogusrecord. Een direct dataset-ID laadt zonder zoekpoort (#1096), dus ook daar draagt het etiket."""
    return {"context": scopeprofiel.VO_CONTEXT_ETIKET} if scopeprofiel.is_vo_context(entry) else {}


def _beperking(entry: dict) -> dict:
    """Het etiket van een AZW-tabel uit CBS DataDerden voor een treffer: alleen zorg en welzijn, en AZW-regio's zijn
    geen arbeidsmarktregio's. Zoals `_context` op de uitvoer, nooit op het gecachete catalogusrecord."""
    return {"beperking": dataderden.ETIKET} if dataderden.is_dataderden(entry.get("_cbs_id")) else {}


def _prognose_reserve(entry: dict, prognosevraag: bool) -> bool:
    """Een DUO-prognosebestand achter de prognosepoort (de studentenprognoses ho, #1678) is reserve, na het archief,
    als de vraag niet naar een prognose of verwachting vraagt (`ho_markers.prognosepoort`)."""
    return not prognosevraag and duo_buiten_ckan.achter_prognosepoort(scopeprofiel.dataset_id(entry))


def _duo_beperking(entry: dict) -> dict:
    """Het etiket van een DUO-bestand buiten CKAN dat get_duo_data laadt, voor een treffer: bij de studentenprognoses
    ho dat een prognose geen telling is (#1678). Zoals `_context` op de uitvoer."""
    if entry.get("leverancier") != "DUO" or not (etiket := duo_buiten_ckan.etiket(str(entry.get("_ckan_id") or ""))):
        return {}
    return {"beperking": etiket}


def _azw_details(entry: dict) -> dict:
    """Voor dataset_details van een AZW-tabel: de beperking voluit, de onderdrukkingsregel en de licentie."""
    if not dataderden.is_dataderden(entry.get("_cbs_id")):
        return {}
    return {
        "beperking": dataderden.BEPERKING,
        **({"onderdrukking": regel} if (regel := entry.get("_onderdrukking")) else {}),
        **({"licentie": licentie} if (licentie := entry.get("licentie")) else {}),
    }


def dataderden_lading(dataset_id: str, laatste_periode: str | None) -> dict | None:
    """Wat get_cbs_data bij een AZW-tabel van CBS DataDerden meegeeft (#1675): de bron met tabel-ID, de laatste periode
    van de lading, de beperking, de onderdrukkingsregel en wat het antwoord daarvan noemt; None bij een andere tabel."""
    entry = _cbs_record(dataset_id)
    if entry is None or not dataderden.is_dataderden(dataset_id):
        return None
    return {
        "bron": f"CBS DataDerden (AZW), tabel {entry['_cbs_id']}",
        **({"laatste_periode": laatste_periode} if laatste_periode else {}),
        "beperking": dataderden.BEPERKING,
        **({"onderdrukking": regel} if (regel := entry.get("_onderdrukking")) else {}),
        "licentie": entry.get("licentie") or dataderden.LICENTIE,
        "noot": dataderden.NOOT,
    }


def _archief(entry: dict) -> dict:
    """Het archiefetiket voor een treffer (#865), zodat het model een lopende opvolger kan verkiezen; zoals `_context`
    op de treffer, nooit op het gecachete catalogusrecord."""
    return {"archief": etiket} if (etiket := _archiefetiket(entry)) else {}


def _verzamel(
    words: list[tuple[str, float]],
    source: str,
    termen: list[str],
    nodig: int,
    *,
    vervolgvraag: bool,
    zorgvraag: bool = False,
    mbovraag: bool = False,
    prognosevraag: bool = True,
) -> tuple[list, list, list]:
    """De scorende treffers uit `source`: actief, archief, en te zwak voor de drempel (#351).

    `source` betekent wat de naam zegt (#356): `cbs`, `rio` (alleen leverancier RIO), `duo` (alleen DUO),
    `riodata` (alles uit de riodata-package: RIO, DUO, ROA, UWV) of `both` (alles). Zonder `vervolgvraag`
    blijven de vo-contextrecords weg (#557, #877); zonder `zorgvraag` zijn de AZW-tabellen van CBS DataDerden reserve,
    na het archief (#1675). Met `mbovraag` (de vraag noemt alleen het mbo) blijft een DUO-bestand weg dat alleen hbo
    en wo dekt, zoals de studentenprognoses ho; zonder `prognosevraag` is dat bestand reserve, zoals het archief (#1678).
    """
    treffers: list = []

    if source in ("cbs", "both"):
        treffers += [
            (
                s,
                entry,
                {
                    "bron": "CBS",
                    "status": STATUS_OPVRAAGBAAR,
                    **entry,
                    **_cbs_eigen_tool(entry),
                    **_context(entry),
                    **_archief(entry),
                    **_beperking(entry),
                },
            )
            for entry in _cbs()
            if _zoekbaar(entry, vervolgvraag) and (s := _score(entry, words) * _azw_weging(entry, zorgvraag))
        ]

    if source in ("riodata", "both", "rio", "duo"):
        for entry in _rio_duo():
            leverancier_ = str(entry.get("leverancier", "")).upper()
            if leverancier_ not in SUPPORTED_LEVERANCIERS:
                continue
            if source in ("rio", "duo") and leverancier_ != source.upper():
                continue
            if not _zoekbaar(entry, vervolgvraag):
                continue
            if mbovraag and duo_buiten_ckan.alleen_ho(scopeprofiel.dataset_id(entry)):
                continue
            if s := _score(entry, words):
                hit = {
                    "status": status(entry),
                    **entry,
                    **(_niet_opvraagbaar(entry) or {}),
                    **_context(entry),
                    **_duo_beperking(entry),
                }
                treffers.append((s, entry, hit))

    active: list = []
    archive: list = []
    zwak: list = []
    for s, entry, hit in treffers:
        te_zwak = len(_geraakte_termen(entry, termen)) < nodig
        reserve = entry.get("_archief") or _azw_reserve(entry, zorgvraag) or _prognose_reserve(entry, prognosevraag)
        (zwak if te_zwak else archive if reserve else active).append((s, hit))
    return active, archive, zwak


def _gerangschikt(treffers: list, geo_niveau: str | None) -> tuple[list[dict], list[str]]:
    """De treffers op volgorde, en de dataset-ID's waarvan de geodekking onbekend is."""
    # Gelijke score: de dataset-ID beslist, niet de inleesvolgorde van de catalogus (#344).
    treffers = sorted(treffers, key=lambda x: (-x[0], _dataset_id(x[1])))
    hits = [r for _, r in treffers]
    if not geo_niveau:
        return hits, []
    dekking = [(r, geodekking(r, geo_niveau)) for r in hits]
    return [r for r, d in dekking if d == "ja"], [_dataset_id(r) for r, d in dekking if d == "onbekend"]


_MAX_ONBEKEND = 5


def _onbekende_dekking(ids: list[str], geo_niveau: str) -> str:
    return (
        f"Weggelaten omdat onbekend is of ze niveau '{geo_niveau}' hebben: {ids[:_MAX_ONBEKEND]}. "
        "Controleer dat met dataset_details voordat je er een kiest."
    )


# De vaste envelope van search_catalog (#358, stap 2): elke uitkomst heeft dezelfde vorm, ook een fout.
# `status` zegt wat er gebeurd is, `kandidaten` wat de zoekfunctie aanbiedt, `melding` en `meldingen` wat het
# model moet weten, `vervolgstap` wat het daarna doet. Eén vorm in plaats van een lijst, platte tekst en
# pseudo-records met een `melding`.
STATUS_CANDIDATES = "candidates"  # kandidaten om uit te kiezen
STATUS_NO_MATCH = "no_match"  # niets dat de vraag raakt; geen bewijs dat de data ontbreekt
STATUS_NEEDS_CLARIFICATION = "needs_clarification"  # zwakke suggesties: eerst de vraag verduidelijken
STATUS_OUT_OF_SCOPE = "out_of_scope"  # de vraag gaat over po/so/vo, buiten het profiel
STATUS_METADATA_UNKNOWN = "metadata_unknown"  # de catalogus weet niet of een dataset het gevraagde dekt
STATUS_SOURCE_UNAVAILABLE = "source_unavailable"  # de catalogus kan niet gelezen worden
STATUS_TOOL_ERROR = "tool_error"  # een onverwachte fout in de zoekfunctie

_VERVOLGSTAP_KANDIDATEN = "Kies de kandidaat die de vraag dekt en bekijk hem met dataset_details voordat je data laadt."
_VERVOLGSTAP_GEEN_TREFFER = (
    "Zoek hooguit één keer opnieuw, met andere of bredere trefwoorden voor hetzelfde onderwerp (een synoniem, "
    "enkelvoud of meervoud). Laat de sector (mbo, hbo, wo), de periode en de populatie uit de vraag niet los. "
    "Hoort er een dataset-ID bij de vraag, controleer die dan met dataset_details. Vindt ook de tweede poging "
    "niets, zeg dan dat deze catalogus geen dataset vindt die past, en niet dat de data niet bestaat."
)


def _envelop(
    status_: str,
    *,
    kandidaten: list | None = None,
    melding: str | None = None,
    meldingen: list[str] | None = None,
    vervolgstap: str | None = None,
    gezocht: list[str] | None = None,
) -> str:
    """De envelope als compacte JSON; lege delen ontbreken."""
    envelop: dict = {"status": status_, "catalogus": catalogus_digest()}
    if gezocht:
        envelop["gezocht"] = gezocht
    if melding:
        envelop["melding"] = melding
    if meldingen:
        envelop["meldingen"] = meldingen
    if kandidaten is not None:
        envelop["kandidaten"] = kandidaten
    if vervolgstap:
        envelop["vervolgstap"] = vervolgstap
    return _json_compact(envelop)


_MAX_SUGGESTIES = 3


def _buiten_profiel(query: str) -> bool:
    """Noemt de zoekvraag po, so of vo zonder het ho, het mbo of doorstroom erbij? Dezelfde regel als
    agent/po_vraag.py.

    "so" en "bo" beslissen niet: dat zijn ook Engels en namen. Een vraag over vervolgonderwijs met vo-context blijft
    erbinnen (#877), en zo ook een toelatingsvraag over een ho-opleiding (#957).
    """
    if all(m.group().lower() in {"so", "bo"} for m in scopeprofiel.PO_SO_VO.finditer(query)):
        return False
    return not ho_markers.vervolgcontext(query)


def _buiten_scope(query: str) -> str | None:
    """De `out_of_scope`-envelope als de zoekterm over po, so of vo gaat (#1093); anders None.

    Vóór de zoektocht, niet erna: woorden als "leerlingen" of "examen" leveren mbo- en ho-treffers op, en een
    MCP-client of de chat las die als antwoord op een po/vo-vraag. Een zoekterm over vervolgonderwijs blijft erbinnen,
    en zo ook een zoekterm bij een beurt waarvan de vraag van de gebruiker over vervolgonderwijs gaat: het model zoekt
    dan op "havo" voor de instroom in het hbo (#597). Na een formulier voor één vraag is formulier_voorleggen weg
    (`MAX_RONDES` in agent/verduidelijkstaat.py), dus de tekst van `needs_clarification` dekt beide gevallen.
    """
    if not _buiten_profiel(query) or ho_markers.beurt_over_vervolgonderwijs():
        return None
    return _envelop(
        STATUS_OUT_OF_SCOPE,
        melding=scopeprofiel.MELDING,
        vervolgstap="Leg uit dat de assistent alleen mbo, hbo en wo behandelt; zoek niet verder.",
        kandidaten=[],
    )


def _no_match(query: str, termen: list[str], zwak: list, geo_niveau: str | None) -> str:
    """Geen geschikte kandidaat na de drempel (#351); een miss las het model als "geen bron" (#168).

    Met zwakke suggesties is het `needs_clarification`, anders `no_match`.
    """
    passend = [(s, h) for s, h in zwak if not geo_niveau or geodekking(h, geo_niveau) != "nee"]
    suggesties = [h for h in _gerangschikt(passend, None)[0] if _dataset_id(h) != "?"][:_MAX_SUGGESTIES]
    if not suggesties:
        return _envelop(
            STATUS_NO_MATCH,
            gezocht=termen,
            melding=(f"Geen resultaten gevonden voor '{query}'. Dat zegt niet dat de data ontbreekt."),
            vervolgstap=_VERVOLGSTAP_GEEN_TREFFER,
            kandidaten=[],
        )
    return _envelop(
        STATUS_NEEDS_CLARIFICATION,
        gezocht=termen,
        melding=("Deze datasets raken te weinig zoektermen; het zijn suggesties, geen keuze. Laad geen van deze."),
        kandidaten=[_suggestie(h) for h in suggesties],
        vervolgstap=(
            "Is formulier_voorleggen beschikbaar, leg daarmee één vraag voor met deze datasets als opties; anders "
            "zeg dat geen dataset de vraag goed dekt, noem deze suggesties bij hun titel, en zeg niet dat de data "
            "niet bestaat."
        ),
    )


def _suggestie(hit: dict) -> dict:
    """Een no_match-suggestie: ID en titel; een vo-contextrecord noemt het deel, zoals een bronregel (#573)."""
    titel = hit.get("bron") or hit.get("title") or "-"
    if hit.get("context") or scopeprofiel.is_vo_context(hit):
        titel = f"{titel}, {scopeprofiel.VO_CONTEXT_DEEL}"
    return {"dataset_id": _dataset_id(hit), "bron": titel}


def kandidaten(query: str, n: int = _MAX_SUGGESTIES) -> list[dict]:
    """De records die search_catalog voor deze vraag bovenaan zet, zonder log en zonder model (#348).

    Dezelfde weging als de tool, actieve records vóór het archief, geen geofilter, maar een strengere
    drempel: elke term moet raken. De tool laat in een volzin één term volstaan (#351), omdat het model
    de treffers nog weegt; een kaart uit code doet dat niet, dus "Wanneer speelt Ajax thuis?" mag op
    "thuis" alleen geen maat-opties krijgen. Per record het dataset-ID, de titel (`bron`) en de samenvatting,
    en bij vo-context voor vervolgonderwijs (#557, #877) het etiket `context`.
    """
    woorden = _woorden(query)
    trefwoorden = _filter_stopwoorden(woorden)
    termen, _nodig = _drempel(query, woorden, trefwoorden)
    active, archive, _zwak = _verzamel(
        _expand_query(trefwoorden),
        "both",
        termen,
        len(termen),
        vervolgvraag=ho_markers.opent_vo_context(query),
        zorgvraag=ho_markers.noemt_zorg(query),
        mbovraag=ho_markers.noemt_alleen_mbo(query),
        prognosevraag=ho_markers.noemt_prognose(query),
    )
    hits, _onbekend = _gerangschikt(active or archive, None)
    return [
        {
            "id": _dataset_id(h),
            "titel": str(h.get("bron") or _dataset_id(h)),
            "samenvatting": h.get("samenvatting"),
            **({"context": h["context"]} if "context" in h else {}),
        }
        for h in hits[:n]
        if _dataset_id(h) != "?"
    ]


def search_catalog(
    query: str,
    source: str = "both",
    top_n: int = 15,
    geo_niveau: str | None = None,
) -> str:
    """Zoek in de catalogus; het antwoord is altijd de envelope van `_envelop` (#358, stap 2)."""
    try:
        return _zoek(query, source, top_n, geo_niveau)
    except (OSError, ImportError, json.JSONDecodeError) as e:
        # De catalogus komt uit het pakket `onderwijsbronnen`; zonder leesbare data is er niets te zoeken.
        # Op ERROR type en kenmerk, de traceback op DEBUG (#819).
        logger.error("search_catalog bron niet beschikbaar %s: %s", tekst_kenmerk(query, "query_"), foutkenmerk(e))
        logger.debug("search_catalog bron niet beschikbaar", exc_info=True)
        return _envelop(
            STATUS_SOURCE_UNAVAILABLE,
            melding="De catalogus kan nu niet worden gelezen.",
            vervolgstap="Probeer het niet opnieuw met andere trefwoorden. Zeg dat de catalogus nu niet bereikbaar is.",
        )
    except Exception as e:
        logger.error("search_catalog fout %s: %s", tekst_kenmerk(query, "query_"), foutkenmerk(e))
        logger.debug("search_catalog fout", exc_info=True)
        return _envelop(
            STATUS_TOOL_ERROR,
            melding="De zoekfunctie gaf een onverwachte fout.",
            vervolgstap="Zoek één keer opnieuw met eenvoudiger trefwoorden; lukt dat niet, zeg dat zoeken nu niet werkt.",
        )


def _kandidaat(hit: dict, termen: list[str]) -> dict:
    """Een kandidaat: de compacte hit, met het gewone `dataset_id`, de zoektermen die hij raakt (`geraakt`) en bij de
    Studiekeuzedatabase de weg naar haar schema."""
    kandidaat = {"dataset_id": _dataset_id(hit), **_compacte_hit(hit)}
    if geraakt := sorted(_geraakte_termen(hit, termen)):
        kandidaat["geraakt"] = geraakt
    return {**kandidaat, **_skdb_schema(hit, termen)}


def _skdb_schema(hit: dict, termen: list[str]) -> dict:
    """Bij de Studiekeuzedatabase de weg naar haar schema, en de tabellen (`tabellen`, alleen namen) die een zoekterm
    raken met wat de chat ermee kan (#978). Niet de hele lijst van 45: alleen wat de vraag noemt."""
    if not hit.get("_skdb_id"):
        return {}
    from . import skdb_schema  # lazy: skdb_schema importeert catalog

    uit: dict = {"schema": skdb_schema.SCHEMA_HINT}
    tabellen = [t for t in hit.get("tabellen") or [] if any(_word_match(term, str(t).lower()) for term in termen)]
    if tabellen:
        uit["tabellen"] = [skdb_schema.tabelregel(t) for t in tabellen]
    return uit


def _zoek(query: str, source: str, top_n: int, geo_niveau: str | None) -> str:
    t0 = time.perf_counter()
    query_words = _woorden(query)
    # Filter stopwoorden
    filtered_words = _filter_stopwoorden(query_words)
    hint = _volzin_hint(query, query_words, filtered_words)
    termen, nodig = _drempel(query, query_words, filtered_words)
    words = _expand_query(filtered_words)
    if buiten := _buiten_scope(query):
        logger.info("search_catalog buiten scope %s source=%s", tekst_kenmerk(query, "query_"), source)
        return buiten
    # De zoekpoort voor vo-context (#557, #877): de vraag van de gebruiker moet over vervolgonderwijs gaan, niet de
    # zoekterm (#597).
    vervolgvraag = ho_markers.vo_context_poort(query)
    # De zoekpoort voor de AZW-tabellen van CBS DataDerden: alleen bij een vraag over zorg en welzijn (#1675).
    zorgvraag = ho_markers.azw_poort(query)
    # Een vraag die alleen het mbo noemt, krijgt geen DUO-bestand dat alleen hbo en wo dekt (#1678).
    mbovraag = ho_markers.mbo_poort(query)
    # De zoekpoort voor de studentenprognoses ho: alleen bij een vraag naar een prognose of verwachting (#1678).
    prognosevraag = ho_markers.prognosepoort(query)

    # De bron kiest de code, niet het model (#334): een instellingsvraag zoekt eerst in DUO en RIO,
    # waar instellingsdata staat, en valt pas daarna terug op CBS-benchmarkdata.
    instellingsvraag = source in ("cbs", "both") and instelling.noemt_instelling(query)
    active, archive, zwak = _verzamel(
        words,
        "riodata" if instellingsvraag else source,
        termen,
        nodig,
        vervolgvraag=vervolgvraag,
        zorgvraag=zorgvraag,
        mbovraag=mbovraag,
        prognosevraag=prognosevraag,
    )
    if instellingsvraag and not (active or archive):
        active, archive, zwak = _verzamel(
            words,
            source,
            termen,
            nodig,
            vervolgvraag=vervolgvraag,
            zorgvraag=zorgvraag,
            mbovraag=mbovraag,
            prognosevraag=prognosevraag,
        )
    historisch = bool(_HISTORISCH & set(query_words))

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    # De zoekterm komt uit de vraag van de gebruiker: in het log alleen lengte en hash (#475).
    kenmerk = tekst_kenmerk(query, "query_")

    if not active and not archive:
        logger.warning("search_catalog miss %s source=%s geo=%s elapsed_ms=%d", kenmerk, source, geo_niveau, elapsed_ms)
        return _no_match(query, termen, zwak, geo_niveau)

    # Archief is reserve, maar pas na de relevantiefilters: een actieve treffer die daarop
    # afvalt mag een passende archieftreffer niet blokkeren (#350). Een expliciet historische vraag gaat direct naar het archief.
    primair, reserve = (archive, active) if historisch else (active, archive)
    hits, onbekend = _gerangschikt(primair, geo_niveau)
    if not hits:
        hits, onbekend_reserve = _gerangschikt(reserve, geo_niveau)
        onbekend += onbekend_reserve

    if geo_niveau and not hits and onbekend:
        return _envelop(
            STATUS_METADATA_UNKNOWN,
            melding=f"Geen datasets gevonden voor '{query}' die zeker niveau '{geo_niveau}' hebben. "
            + _onbekende_dekking(onbekend, geo_niveau),
            kandidaten=[],
            vervolgstap="Controleer de geodekking van deze datasets met dataset_details voordat je er een kiest.",
        )
    if geo_niveau and not hits:
        logger.warning(
            "search_catalog miss %s source=%s geo=%s (geo filter) elapsed_ms=%d",
            kenmerk,
            source,
            geo_niveau,
            elapsed_ms,
        )
        return _envelop(
            STATUS_NO_MATCH,
            gezocht=termen,
            melding=f"Geen datasets gevonden voor '{query}' die het niveau '{geo_niveau}' ondersteunen.",
            kandidaten=[],
            vervolgstap="Probeer een hoger aggregatieniveau (bijv. 'provincie' in plaats van 'gemeente').",
        )

    top_ids = [_dataset_id(h) for h in hits[:3]]
    logger.info(
        "search_catalog %s source=%s geo=%s results=%d top=%s elapsed_ms=%d",
        kenmerk,
        source,
        geo_niveau,
        len(hits),
        top_ids,
        elapsed_ms,
    )

    meldingen = []
    if hint:
        meldingen.append(hint)
    if geo_niveau and onbekend:
        meldingen.append(_onbekende_dekking(onbekend, geo_niveau))
    kandidaten, weggelaten = _binnen_budget(
        [_kandidaat(h, termen) for h in hits[:top_n]], meldingen, TOOL_RESULT_MAX_CHARS
    )
    if weggelaten:
        logger.info("search_catalog budget %s results=%d weggelaten=%d", kenmerk, len(hits), weggelaten)
    return _envelop(
        STATUS_CANDIDATES,
        kandidaten=kandidaten,
        meldingen=[*meldingen, _weglaatmelding(weggelaten, TOOL_RESULT_MAX_CHARS)] if weggelaten else meldingen,
        vervolgstap=_VERVOLGSTAP_KANDIDATEN,
    )


def _json_compact(waarde) -> str:
    return json.dumps(waarde, ensure_ascii=False, separators=(",", ":"))


def _weglaatmelding(aantal: int, budget: int) -> str:
    return (
        f"{aantal} treffer(s) weggelaten om binnen het toolbudget van {budget} tekens te blijven: de treffers "
        "hierboven zijn de best scorende. Zoek met gerichtere trefwoorden of vraag minder resultaten (top_n)."
    )


def _binnen_budget(kandidaten: list[dict], meldingen: list[str], budget: int) -> tuple[list[dict], int]:
    """Hele kandidaten van achteren weglaten tot de envelope binnen het toolbudget past (#358).

    De loop (agent/loop.py) kapt een langer toolresultaat af op `budget` tekens: het model las dan een
    halve JSON en de afkapmelding, en miste de laatste treffers zonder te weten welke. Nu zijn het hele
    treffers minder, met een melding erbij; minstens één kandidaat blijft staan.
    """
    weggelaten = 0

    def tekst() -> str:
        extra = [_weglaatmelding(weggelaten, budget)] if weggelaten else []
        return _envelop(
            STATUS_CANDIDATES,
            kandidaten=kandidaten,
            meldingen=[*meldingen, *extra],
            vervolgstap=_VERVOLGSTAP_KANDIDATEN,
        )

    while len(kandidaten) > 1 and len(tekst()) > budget:
        kandidaten.pop()
        weggelaten += 1
    return kandidaten, weggelaten


_DETAILS_EXTRA = frozenset(
    {
        "documentatie",  # de bronpagina; sinds #358 niet meer in de zoekhit, wel hier
        "_resources",
        "populatie",
        "perioden",
        "geografie",
        "sectoren",
        "teldefinitie",
        "teldefinitie_niet_gebruikt",
        "telregels",  # wat één eenheid is of een CBS-tabel telt, uit data/domeinregels.toml (duo_meta.telregels)
        "jaarkolommen",  # wat het jaar in een kolomnaam (DIPMAN2025) betekent, uit de domeinregels (#1591)
        "publicatieregels",
        "metadata_onbekend",
        "kolommen_steekproef",
        "kolomdetail_weggelaten",
        "catalogus_bron_gewijzigd",
        "kolomprofiel",
        "methodiek",
        "niet_geschikt_voor",
        # Een CBS-tabel met een eigen tool (de vacatures, #1226, #1227): welke tool en waarom (`_cbs_eigen_tool`).
        "via_tool",
        "melding",
        # Een AZW-tabel van CBS DataDerden (`_azw_details`): wat de cijfers niet dekken, de onderdrukking, de licentie.
        "beperking",
        "onderdrukking",
        "licentie",
    }
)


# DUO-details blijven onder het toolbudget van de agent (agent/run.py): de hele steekproef
# duwde de kolommen van latere bestanden erbuiten (#395). Voorbeeldwaarden per kolom worden
# stapsgewijs minder, tot het past; drie laten de codering nog zien. Sinds riodata 0.5.0 elk
# bestand beschrijft, past ook dat niet altijd (#390): dan vallen eerst het kolomprofiel van de
# geladen bestanden (~1.500 tekens per bestand, #1433; get_duo_data geeft het per bestand), dan de
# voorbeelden en zo nodig ook de kolomtypes weg. De kolommen per bestand en de toelichting blijven
# altijd staan. Het budget laat ruimte voor de MCP-envelop (`bewijs`, `vervolg`: ~1.400 tekens),
# zodat ook /mcp onder TOOL_RESULT_MAX_CHARS (12.000) blijft en niets afkapt (#1433).
_DETAILS_BUDGET = 10_500
_VOORBEELDEN = (10, 5, 3)
_KOLOMPROFIEL = "het kolomprofiel van de geladen bestanden (kolomprofiel)"
_ZONDER_KOLOMDETAIL = (
    (("kolomprofiel",), _KOLOMPROFIEL),
    (
        ("kolomprofiel", "_kolommen", "kolommen_steekproef"),
        f"{_KOLOMPROFIEL} en de voorbeeldwaarden (_kolommen)",
    ),
    (
        ("kolomprofiel", "_kolommen", "kolommen_steekproef", "_kolomtypes"),
        f"{_KOLOMPROFIEL}, de voorbeeldwaarden (_kolommen) en kolomtypes (_kolomtypes)",
    ),
)


def _bestandssleutels(resource: dict) -> tuple[str, str]:
    """Waaronder een veld per resource dit bestand noemt: riodata zet bij een dubbele naam het id erachter."""
    return f"{resource.get('naam')} ({resource.get('id')})", resource.get("naam", "")


def _van_bestand(per_resource: dict, resource: dict):
    """Het deel van een veld per resource dat bij dit bestand hoort; None als het er niet is."""
    return next((per_resource[s] for s in _bestandssleutels(resource) if s in per_resource), None)


def _per_resource(entry: dict, veld: str) -> dict[str, dict] | None:
    """Het veld per resourcenaam, als de catalogus het zo indeelt; anders None."""
    waarde = entry.get(veld)
    namen = {s for r in entry.get("_resources") or [] for s in _bestandssleutels(r)}
    per_naam = isinstance(waarde, dict) and waarde and set(waarde) <= namen
    return waarde if per_naam and all(isinstance(v, dict) for v in waarde.values()) else None


def _resource_kolommen(entry: dict) -> dict[str, list[str]]:
    """Kolomnamen per resourcenaam uit de catalogus; leeg als die niet per bestand is ingedeeld."""
    per = _per_resource(entry, "_kolomtypes") or _per_resource(entry, "_kolommen") or {}
    return {naam: list(kolommen) for naam, kolommen in per.items()}


def _ingekort(kolommen, maximum: int):
    """Voorbeeldlijsten van ten hoogste `maximum` waarden, met het aantal dat weg is."""
    if isinstance(kolommen, dict):
        return {k: _ingekort(v, maximum) for k, v in kolommen.items()}
    if isinstance(kolommen, list) and len(kolommen) > maximum:
        weg = len(kolommen) - maximum + 1
        return [*kolommen[: maximum - 1], f"… (+{weg} meer in de steekproef)"]
    return kolommen


def _weggelaten(wat: str) -> str:
    return (
        f"Om binnen één toolantwoord te passen is hier weggelaten: {wat}; de bestanden hebben het wel. "
        "Welke kolommen elk bestand heeft, staat bij _resources. get_duo_data met de index van een bestand "
        "geeft per kolom het type, het bereik en de unieke waarden van dat bestand (het kolomprofiel)."
    )


def _kleiner(entry: dict):
    """Steeds kleinere kolomdetails voor _build_details: (entry, velden die wegvallen)."""
    for maximum in _VOORBEELDEN:
        yield {**entry, "_kolommen": _ingekort(entry.get("_kolommen"), maximum)}, ()
    kortst = _ingekort(entry.get("_kolommen"), _VOORBEELDEN[-1])
    for zonder, wat in _ZONDER_KOLOMDETAIL:
        # Zonder kolomprofiel blijven de kortste voorbeeldlijsten staan, tot ook die wegvallen.
        yield {**entry, "_kolommen": kortst, "kolomdetail_weggelaten": _weggelaten(wat)}, zonder


def _duo_details(entry: dict, dataset_id: str) -> str:
    """_build_details met zo veel kolomdetail als binnen _DETAILS_BUDGET past."""
    for kleiner, zonder in _kleiner(entry):
        tekst = _build_details(kleiner, dataset_id, zonder=zonder)
        if len(tekst) <= _DETAILS_BUDGET:
            break
    return tekst


def _build_details(entry: dict, dataset_id: str, zonder: tuple[str, ...] = ()) -> str:
    # Wat wegvalt, telt nog mee voor de kolommen per bestand bij _resources.
    details = {k: v for k, v in entry.items() if k in (_DETAIL_FIELDS | _DETAILS_EXTRA) and v and k not in zonder}
    if defs := details.get("_kolomdefinities"):
        # Voorbeelden in de glossary zijn geen gesloten lijst (#430).
        details["_kolomdefinities"] = {k: met_voorbeeldstatus(v) for k, v in defs.items()}
    if details.get("_resources"):
        # De index is wat get_duo_data(dataset, resource) verwacht (#173); de kolomnamen per
        # bestand staan vóór de voorbeeldlijsten, zodat het model het juiste bestand kiest. De
        # download-url laadt het model nooit zelf en kostte bij veel bestanden het budget (#395).
        # Het leidende bestand voor een totaal per instelling staat erbij (#325).
        kolommen = _resource_kolommen(entry)
        leidend = duo_bestandskeuze.leidende_ids(dataset_id)
        details["_resources"] = [
            {
                "index": i,
                **{k: v for k, v in r.items() if k != "url"},
                **({"leidend_voor_totalen": True} if r.get("id") in leidend else {}),
                **({"kolommen": eigen} if (eigen := _van_bestand(kolommen, r)) is not None else {}),
            }
            for i, r in enumerate(details["_resources"])
        ]
    if not details:
        return json.dumps(
            {
                "bron": entry.get("bron", dataset_id),
                **_context(entry),
                "melding": "Geen kolomdetails beschikbaar.",
            },
            ensure_ascii=False,
        )
    return json.dumps(
        {
            "bron": entry.get("bron", dataset_id),
            **_context(entry),
            "status": status(entry),
            "koppelbaar_via": koppelbaar_via(entry),
            **details,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def genoemde_datasets(tekst: str) -> list[str]:
    """Dataset-ID's uit de catalogus die letterlijk in de tekst staan, zoals in een vraag (#396)."""
    ids = {_dataset_id(e) for e in [*_cbs(), *_rio_duo()]} - {"?"}
    return [i for i in sorted(ids) if re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", tekst, re.IGNORECASE)]


def _opvraagbare_records() -> list[dict]:
    """De records binnen het profiel waarvan de chat de data kan ophalen met get_*_data."""
    return [e for e in [*_cbs(), *_rio_duo()] if _niet_opvraagbaar(e) is None]


def opvraagbaar(dataset_id: str) -> bool:
    """Kan de chat de data van deze dataset ophalen: binnen het profiel en met get_*_data (#364)."""
    return any(scopeprofiel.dataset_id(e) == dataset_id for e in _opvraagbare_records())


def voorbeeldvragen() -> dict[str, list[str]]:
    """Per dataset die de chat kan ophalen de voorbeeldvragen uit de catalogus (#364); zonder vragen ontbreekt hij."""
    return {
        dataset_id: [v for v in vragen if isinstance(v, str)]
        for entry in _opvraagbare_records()
        if (dataset_id := scopeprofiel.dataset_id(entry)) and isinstance(vragen := entry.get("voorbeeldvragen"), list)
        if vragen
    }


def leverancier(dataset_id: str) -> str | None:
    """De bron van een catalogus-ID ("CBS", "DUO", "RIO", ...); None als de catalogus het ID niet kent."""
    if any(e.get("_cbs_id") == dataset_id for e in _cbs()):
        return "CBS"
    entry = next((e for e in _rio_duo() if _dataset_id(e) == dataset_id), {})
    return str(entry.get("leverancier", "")).upper() or None


def catalogus_titel(dataset_id: str) -> str:
    """Menselijke titel (bron-veld) uit de catalogus voor een dataset-ID.

    Zoekt in de CBS- én de RIO/DUO-catalogus. Valt terug op de dataset-ID zelf
    als de dataset niet (meer) in de catalogus staat.
    """
    for entry in _cbs():
        if entry.get("_cbs_id") == dataset_id:
            return entry.get("bron") or dataset_id
    for entry in _rio_duo():
        if scopeprofiel.dataset_id(entry) == dataset_id:
            return entry.get("bron") or dataset_id
    return dataset_id


def _cbs_record(dataset_id: str) -> dict | None:
    """Het CBS-record binnen het profiel, in elke spelling van het ID; None buiten de CBS-catalogus."""
    kaal = bron_id(dataset_id)
    return next((e for e in _cbs() if e.get("_cbs_id") == kaal), None)


def _laatste_periode(entry: dict) -> str | None:
    """De laatste periode in de tabel volgens de catalogus ("2016/'17"); None als de catalogus haar niet kent."""
    waarden = entry.get("_periode_waarden") or []
    return str(waarden[-1]) if waarden else None


def _archiefetiket(entry: dict) -> str | None:
    """'gearchiveerd, laatste periode 2016/'17' voor een tabel die CBS niet meer bijwerkt (#865); anders None."""
    if not entry.get("_archief"):
        return None
    laatste = _laatste_periode(entry)
    return f"gearchiveerd, laatste periode {laatste}" if laatste else "gearchiveerd"


def archief(dataset_id: str) -> dict | None:
    """`gearchiveerd: true` en de laatste periode van een gearchiveerde CBS-tabel, voor het toolresultaat (#865)."""
    entry = _cbs_record(dataset_id)
    if entry is None or not entry.get("_archief"):
        return None
    laatste = _laatste_periode(entry)
    return {"gearchiveerd": True, **({"laatste_periode": laatste} if laatste else {})}


def bronetiketten(dataset_id: str, *, vo_context: bool = False) -> str | None:
    """Wat een bronregel achter de titel zet: het geladen deel of 'vo-context voor vervolgonderwijs'
    (scopeprofiel.bronetiket), bij een gearchiveerde CBS-tabel het archief met de laatste periode (#865) en bij een
    AZW-tabel van CBS DataDerden dat de cijfers alleen zorg en welzijn dekken en AZW-regio's geen arbeidsmarktregio's
    zijn, en bij de studentenprognoses ho dat een prognose geen telling is (#1678); None als er niets bij hoort.
    `vo_context` is die van de lading (`KeyMeta.vo_context`, #879, #880)."""
    kaal = bron_id(dataset_id)
    entry = _cbs_record(kaal)
    etiketten = [
        e
        for e in (
            scopeprofiel.bronetiket(kaal, vo_context),
            _archiefetiket(entry) if entry else None,
            dataderden.ETIKET if entry and dataderden.is_dataderden(kaal) else None,
            duo_buiten_ckan.etiket(kaal),
        )
        if e
    ]
    return ", ".join(etiketten) or None


def bron_titel(dataset_id: str, *, vo_context: bool = False) -> str:
    """De titel in een bronregel: de catalogustitel met het deel dat de chat laadt (CH-45), 'vo-context voor
    vervolgonderwijs' (#557, #877) of het archief (#865). Elke spelling van het ID (`cbs:85566ned`) vindt dezelfde titel; net als
    catalogus_titel het ID zelf als de catalogus de dataset niet kent. Een bronregel van een lading geeft haar
    `vo_context` mee (#879, #880); zonder lading geldt de tabel zonder vo-deel."""
    kaal = bron_id(dataset_id)
    titel = catalogus_titel(kaal)
    if titel == kaal:
        return dataset_id
    etiket = bronetiketten(kaal, vo_context=vo_context)
    return f"{titel}, {etiket}" if etiket else titel


# Het onderwijstype van de catalogus in sectoren van de chat: DUO's "HO" is hbo en wo samen.
_TYPE_SECTOREN = {"MBO": ("mbo",), "HBO": ("hbo",), "WO": ("wo",), "HO": ("hbo", "wo")}
_SECTOREN = ("mbo", "hbo", "wo")


def sectoren(dataset_id: str) -> tuple[str, ...]:
    """De sectoren (mbo, hbo, wo) waarover een dataset gaat, in die volgorde; leeg als de catalogus ze niet noemt (#1089).

    Uit het onderwijstype van het record; een CBS-tabel over alle onderwijssoorten ('Allen') heeft de sector van het deel
    dat de chat ervan laadt. Vo, po en 'Allen' zijn geen sector van de chat.
    """
    try:
        kaal = bron_id(dataset_id)
    except onderwijsbronnen.AmbigueBronId:
        return ()
    typen = (_ruw_record(kaal) or {}).get("onderwijstype") or []
    gevonden = {sector for type_ in typen for sector in _TYPE_SECTOREN.get(type_, ())}
    if not gevonden and (deel := scopeprofiel.cbs_sectordeel(kaal)):
        gevonden = set(re.findall(r"\b(?:mbo|hbo|wo)\b", deel))
    return tuple(sector for sector in _SECTOREN if sector in gevonden)


def alleen_landelijk(dataset_id: str) -> bool:
    """Geeft de dataset alleen een landelijk cijfer, niet per instelling of regio (#1352)?

    Een CBS-tabel zonder geo-niveau of met alleen 'landelijk', als de catalogus haar structuur kent (`geodekking`): CBS
    publiceert niet per instelling. Een DUO- of RIO-register, of een record zonder structuur, is niet zeker landelijk.
    """
    try:
        kaal = bron_id(dataset_id)
    except onderwijsbronnen.AmbigueBronId:
        return False
    record = _ruw_record(kaal) or {}
    if str(record.get("leverancier", "")).upper() != "CBS":
        return False
    niveaus = record.get("_geo_niveau")
    if niveaus is None or not (record.get("_dimensies") or record.get("_kolommen")):
        return False
    return set(niveaus) <= {"landelijk"}


def bron_naam(dataset_id: str) -> str:
    """'85368NED (<titel>, alleen mbo)'; het kale ID als de catalogus de dataset niet kent."""
    titel = bron_titel(dataset_id)
    return dataset_id if titel == dataset_id else f"{dataset_id} ({titel})"


def catalogus_laatste_update(dataset_id: str) -> str | None:
    """Laatste update datum uit de catalogus voor een CBS dataset-ID.

    Geeft ISO-datestring (bv '2026-04-14') of None als dataset niet gevonden.
    """
    for entry in _cbs():
        if entry.get("_cbs_id") == dataset_id:
            return entry.get("_laatste_update")
    return None


_STATLINE_URL = "https://opendata.cbs.nl/#/CBS/nl/dataset/{}/table"
_STATLINE_ID = re.compile(r"[A-Za-z0-9]+")


def _statline_url(cbs_id: object) -> str | None:
    """De StatLine-tabelpagina van een CBS-tabel (#638), voor een AZW-tabel die van AZW StatLine (CBS DataDerden);
    None als het ID niet alfanumeriek is."""
    if isinstance(cbs_id, str) and _STATLINE_ID.fullmatch(cbs_id):
        return dataderden.tabelpagina(cbs_id) if dataderden.is_dataderden(cbs_id) else _STATLINE_URL.format(cbs_id)
    return None


# De DUO-portal is een app onder /datasets/ (#737). De CKAN-URL /dataset/<id> uit de catalogus belandde op een
# lege pagina "Datasets"; een dataset staat op /datasets/<id>, een bestand op /datasets/<id>/resources/<resource-id>.
_DUO_CKAN_URL = re.compile(r"https://onderwijsdata\.duo\.nl/dataset/([^/?#]+)/?")
_DUO_PORTAAL_URL = "https://onderwijsdata.duo.nl/datasets/{}"
_RESOURCE_ID = re.compile(r"[0-9a-fA-F-]+")


def _duo_portaal_url(naam: str, resources: list, resource: int | str | None) -> str:
    """De DUO-pagina van het geladen bestand als de catalogus het kent, anders die van de dataset."""
    url = _DUO_PORTAAL_URL.format(naam)
    bestand = _kies_resource(resources, resource) if resource is not None else None
    if bestand and isinstance(rid := bestand.get("id"), str) and _RESOURCE_ID.fullmatch(rid):
        return f"{url}/resources/{rid}"
    return url


def documentatie_url(dataset_id: str, resource: int | str | None = None) -> str | None:
    """De link naar de open-databron van een dataset, voor de bronregel onder een grafiek (#569) en het bronnenblok (#621).

    Een CBS-tabel linkt naar haar StatLine-pagina, met het ID in de spelling van de catalogus (#638); een
    DUO-dataset naar haar pagina in de DUO-portal, met `resource` naar het bestand dat geladen is (#737); een
    andere bron naar de documentatie-URL uit de catalogus (de RIO-API). Een catalogus-URL die geen
    http(s)-adres is geeft geen link, ook bij CBS: de regel komt in HTML terecht.
    None als de catalogus de dataset of de link niet kent; dan is er geen link, geen gok.
    """
    entry = _ruw_record(bron_id(dataset_id)) or {}
    documentatie = entry.get("documentatie")
    url = documentatie.get("url") if isinstance(documentatie, dict) else None
    if url is not None and not (isinstance(url, str) and url.lower().startswith(("https://", "http://"))):
        return None
    if "_cbs_id" in entry:
        return _statline_url(entry["_cbs_id"])
    if url and (duo := _DUO_CKAN_URL.fullmatch(url)):
        return _duo_portaal_url(duo.group(1), entry.get("_resources") or [], resource)
    return url


def cijferresource(resource: int | str) -> int | str:
    """Een resource als tekst-getal ("4") is de index 4; al het andere blijft zoals gegeven.

    riodata leest een tekst nooit als index (`_resolutie.kies`), dus wie "4" doorgeeft, zoekt een
    bestandsnaam met "4" erin. De app en de snippet zetten het daarom allebei hier om (#944), en de bronregel van
    een DUO-bestand ook (`resource_titel`, #1483).
    """
    if isinstance(resource, str) and resource.strip().isdigit():
        return int(resource)
    return resource


def _kies_resource(resources: list, resource: int | str) -> dict | None:
    """Het bestand zoals het laden het kiest: index (int) of naam-substring (str); None als er geen is."""
    if isinstance(resource, int):
        gekozen = resources[resource] if 0 <= resource < len(resources) else None
    else:
        gekozen = next((r for r in resources if str(resource).lower() in str(r.get("naam") or "").lower()), None)
    return gekozen if isinstance(gekozen, dict) else None


def resource_titel(dataset_id: str, resource: int | str = 0) -> str | None:
    """Resourcenaam uit de catalogus voor een DUO/RIO dataset.

    Volgt dezelfde selectielogica als het laden zelf: index (int) of
    naam-substring (str). Geeft None als er geen resources zijn of niet gevonden.
    Bij DUO is een tekst-getal ("1") de index, zoals bij het laden (`cijferresource`, #944): zo noemen de checklist,
    de rapportbronnen en de plankaart het bestand dat geladen is, ook met `resource` uit modelargumenten (#1483).
    """
    for entry in _rio_duo():
        if (entry.get("_ckan_id") or entry.get("_rio_resource")) == dataset_id:
            gekozen = _kies_resource(
                entry.get("_resources") or [], cijferresource(resource) if entry.get("_ckan_id") else resource
            )
            return gekozen.get("naam") if gekozen else None
    return None


def _duo_entry(dataset_id: str) -> dict:
    return next((e for e in _rio_duo() if e.get("_ckan_id") == dataset_id), {})


def tabelbestanden(dataset_id: str) -> list[tuple[int, str]]:
    """(index, naam) van de bestanden van een DUO-dataset die als tabel te laden zijn (#408).

    Uit de catalogus, zonder download; leeg als de catalogus de bestanden niet kent.
    """
    return _tabelbestanden(_duo_entry(dataset_id))


def is_documentbestand(dataset_id: str, resource: int) -> bool:
    """De catalogus kent dit bestand als iets anders dan een tabel, bijv. een PDF-changelog (#408).

    Een index die de catalogus niet kent, beoordeelt riodata bij het laden: de catalogus
    kan achterlopen op de bron.
    """
    bestanden = _duo_entry(dataset_id).get("_resources") or []
    return 0 <= resource < len(bestanden) and not _is_tabel(bestanden[resource])


def resources_met_kolom(dataset_id: str, kolom: str) -> list[tuple[int, str]]:
    """(index, naam) van de resources van een DUO-dataset die de kolom hebben of noemen.

    Geen downloads: de kolomlijst per bestand uit de catalogus (#395), of de naam
    (#173): "OPLEIDINGSVORM" vindt "…inclusief opleidingsvorm…".
    """
    for entry in _rio_duo():
        if (entry.get("_ckan_id") or entry.get("_rio_resource")) == dataset_id:
            kolommen = {naam: {k.lower() for k in ks} for naam, ks in _resource_kolommen(entry).items()}
            return [
                (i, r["naam"])
                for i, r in enumerate(entry.get("_resources") or [])
                if r.get("naam")
                and (kolom.lower() in r["naam"].lower() or kolom.lower() in (_van_bestand(kolommen, r) or set()))
            ]
    return []


def _skdb_tabeldetails(dataset_id: str) -> str | None:
    """Het schema van één tabel van de Studiekeuzedatabase (`skdb:studiekeuzedatabase/<tabel>`, #978); None voor een
    ander ID, of als de bron hier niet aan staat (dan is het ID onbekend, zoals het record)."""
    from . import skdb_schema  # lazy: skdb_schema importeert catalog

    tabel = skdb_schema.tabel_uit_id(dataset_id)
    record = next((e for e in _rio_duo() if e.get("_skdb_id")), None) if tabel else None
    return skdb_schema.tabeldetails(record, tabel) if record and tabel else None


def dataset_details(dataset_id: str) -> str:
    """Geef gedetailleerde kolominformatie voor één dataset."""
    if (skdb_tabel := _skdb_tabeldetails(dataset_id)) is not None:
        return skdb_tabel
    # cbs:85423NED, duo:p01hoinges en rio:erkenningen zijn dezelfde records als zonder voorvoegsel (#370, #356).
    ruw = dataset_id
    dataset_id = cbs_id = bron_id(dataset_id)
    for entry in _cbs():
        if entry.get("_cbs_id") == cbs_id:
            logger.info("dataset_details id=%s bron=CBS", cbs_id)
            # Populatie, periodecodes, afronding en dubbeltelling vóór het model kiest, optelt of verklaart (#383, #370).
            # Een telregel uit de domeinregels zegt wat de tabel telt en waar de reeks eindigt (#1474).
            telregels = {"telregels": list(regels)} if (regels := duo_meta.telregels(cbs_id)) else {}
            return _build_details(
                {
                    "bron": "CBS",
                    **entry,
                    **cbs_meta.metadata(cbs_id),
                    **_cbs_eigen_tool(entry),
                    **telregels,
                    **_azw_details(entry),
                },
                cbs_id,
            )

    for entry in _rio_duo():
        # Ook ROA en UWV (#356): die hebben een eigen ID-veld en vielen hier eerder door naar 'buiten het profiel'.
        if scopeprofiel.dataset_id(entry) == dataset_id:
            logger.info("dataset_details id=%s bron=%s", dataset_id, entry.get("leverancier", "RIO"))
            if reden := _niet_opvraagbaar(entry):
                if entry.get("_skdb_id") and reden["status"] == STATUS_VIA_TOOL:
                    from . import skdb_schema  # lazy: skdb_schema importeert catalog

                    # Het schema uit de export van vandaag naast de verwijzing naar get_studiekeuze (#978).
                    return skdb_schema.details(entry, reden)
                return json.dumps(
                    {"bron": entry.get("bron", dataset_id), **reden, "koppelbaar_via": koppelbaar_via(entry)},
                    ensure_ascii=False,
                )
            if entry.get("leverancier") == "DUO":
                from . import duo  # lazy: duo importeert catalog

                # Het moment waarop het model tussen bijv. p01 en p03 kiest (#172), en
                # vóór het filtert ziet wat er per kolom in zit (#362).
                entry = {
                    **entry,
                    **duo_meta.metadata(entry, dataset_id=dataset_id),
                    **duo_meta.kolomdekking(entry),
                    "kolomprofiel": duo.geladen_profielen(dataset_id),
                    # Een DUO-bestand buiten CKAN (de studentenprognoses ho, #1678): beperking, onderdrukking, licentie.
                    **duo_buiten_ckan.details(dataset_id),
                }
                return _duo_details(entry, dataset_id)
            return _build_details(entry, dataset_id)

    if buiten := _ruw_record(cbs_id) or _ruw_record(dataset_id):
        # Bekend maar buiten het profiel: zeg waarom, anders leest het model 'bestaat niet' (#355, #396).
        return json.dumps(scopeprofiel.buiten_scope_voor(buiten), ensure_ascii=False)
    logger.warning("dataset_details miss %s", _id_kenmerk(ruw))
    ids = _vergelijkbare_ids(dataset_id, [*_cbs(), *_rio_duo()])
    hint = f" Bedoelde je: {ids[:3]}?" if ids else " Zoek de juiste dataset-ID met search_catalog."
    return f"Dataset '{dataset_id}' niet gevonden in de catalogus.{hint}"
