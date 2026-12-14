"""De bronnen onder een dataantwoord, uit de toolstappen van de beurt (#416, CH-09).

Het model schreef zelf een Bronnen-sectie. Vijf keer dezelfde vraag gaf de ene keer één bron,
de andere keer twee, met een eigen titel of zonder periode. Welke data de beurt las, staat in
de stappen: de app zet die lijst onder het antwoord, en de eigen sectie van het model vervalt,
net als zijn Definities bij een teldefinitie uit de bron (agent/telling.py, #402).

Elke regel linkt naar de bronpagina van zijn dataset (#621), met de documentatie-URL uit de
catalogus: dezelfde link als onder een rapportgrafiek (agent/figuurbron.py, #569).

Een vervolgantwoord zonder toolaanroep heeft geen stappen; noemt het data van de vorige databeurt, dan komen de
bronregels van die data uit wat de sessie bij het laden vastlegde (`vastgelegde_bronnen`), ook na heropenen in een nieuw
proces (#987), en anders uit de store (`vervolgbronnen`, #975).
"""

import json
import re
from collections.abc import Callable

import pandas as pd
from onderwijsbronnen import skdb

from core.bronactualiteit_overzicht import verwacht_binnenkort
from data.arbeidsmarkt import ROA_LANDELIJK
from tools import (
    collegegeld,
    financien,
    herkomst_studenten,
    inspectie,
    inspectie_vo,
    kwaliteitsafspraken,
    mbo_indicatoren,
    mbo_locaties,
    periode,
    rendement_mbo,
    store,
    studiekeuze,
    wo_personeel,
)
from tools.arbeidsmarkt import (
    DATASET,
    ROA_ID,
    ROA_ONDERDELEN,
    ROA_SCHOOLVERLATERS_OUD,
    UWV_ID,
    roa_blokken,
    roa_onderdeel_in_zin,
)
from tools.catalog import bron_titel, documentatie_url
from tools.rio_instelling import ERKENNINGEN
from tools.schemas import (
    TOOL_GET_BESTUURSFINANCIEN,
    TOOL_GET_COLLEGEGELD,
    TOOL_GET_INSPECTIEOORDEEL,
    TOOL_GET_INSPECTIEOORDEEL_VO,
    TOOL_GET_KWALITEITSAFSPRAKEN_MBO,
    TOOL_GET_MBO_INDICATOREN,
    TOOL_GET_MBO_STUDENTEN_LOCATIE,
    TOOL_GET_RENDEMENT_MBO,
    TOOL_GET_RIO_INSTELLING,
    TOOL_GET_ROA_BENCHMARK,
    TOOL_GET_STUDENTEN_HERKOMST,
    TOOL_GET_STUDIEKEUZE,
    TOOL_GET_WO_PERSONEEL,
    TOOL_VERGELIJKINGSGROEP,
)
from tools.scopeprofiel import VO_CONTEXT_DEEL
from tools.store import KeyMeta

from .meetwaarden import meetwaarden
from .selectie import SCHEIDING, laadkey, meta_in_woorden, stapkeys

# Een bronregel en de dataset waar hij over gaat; None als de stap die niet noemt.
Bronregel = tuple[str, str | None]

# De eigen Bronnen-sectie van het model: de kop (**Bronnen**, **Bronnen:** of **Bronnen**:) en zijn lijst.
_KOP = r"\*\*Bronnen(?::\*\*|\*\*:?)"
_OPSOMMING = r"[ \t]*[-*+][ \t]"
_GENUMMERD = r"[ \t]*\d+[.)][ \t]"
# Onder een kale kop mogen de bronnen ook als losse regels staan, tot een lege regel, lijst of vetgedrukte kop.
_LOSSE_REGELS = rf"(?:\n(?!{_OPSOMMING}|{_GENUMMERD}|\n|\*\*)[^\n]*)*"


def _lijst(item: str) -> str:
    """Items van één soort, ook met lege regels ertussen, elk met zijn ingesprongen vervolgregels.

    Een regel die zonder inspringen tegen de lijst plakt (een kanttekening) of een lijst van een
    andere soort na een lege regel (vervolgstappen) hoort er niet meer bij.
    """
    return rf"(?:\n+{item}[^\n]*(?:\n[ \t]+\S[^\n]*)*)+"


# Alleen vanaf de eerste van een reeks lege regels: elk beginpunt erbinnen kostte kwadratische tijd
# op een lange reeks, en dat bevroor de event loop voor iedereen.
_EIGEN_BRONNEN = re.compile(
    rf"(?<!\n)\n*^{_KOP}(?:[ \t]*(?=\n|\Z){_LOSSE_REGELS}|[^\n]*)"
    rf"(?:{_lijst(_OPSOMMING)}|{_lijst(_GENUMMERD)})?(?:\n\Z)?",
    re.MULTILINE,
)


def _zonder_sectie(sectie: re.Match[str]) -> str:
    """Plakt er een regel direct onder de sectie, dan houdt die een lege regel boven zich: een eigen alinea."""
    volgt = sectie.string[sectie.end() : sectie.end() + 2]
    return "\n" if len(volgt) == 2 and volgt[0] == "\n" and volgt[1] != "\n" else ""


def _dag(iso: str) -> str:
    """jjjj-mm-dd als dd-mm-jjjj, zoals de andere data in een bronregel ("versie van 08-04-2026")."""
    jaar, maand, dag = iso[:10].split("-")
    return f"{dag}-{maand}-{jaar}"


# De kolom met de CBS-status per rij (Definitief, Voorlopig, Nader voorlopig), zoals figuurbron en manifest haar lezen.
_PERIODESTATUS = "Periodestatus"
_PERIODEKOLOM = "Perioden"
_CBS_JAARCODE = re.compile(r"(\d{4})(SJ|JJ)00")


def _jaarlabel(waarde: object) -> str:
    """Een CBS-periode als jaar: 2025SJ00 wordt 2025/26 (`periode.label`), 2025JJ00 wordt 2025; anders de waarde zelf."""
    tekst = str(waarde).strip()
    if not (code := _CBS_JAARCODE.fullmatch(tekst)):
        return tekst
    return periode.label(int(code[1])) if code[2] == "SJ" else code[1]


def _opsomming(delen: list[str]) -> str:
    return delen[0] if len(delen) == 1 else f"{', '.join(delen[:-1])} en {delen[-1]}"


def _voorlopige_jaren(known: KeyMeta, df: object) -> list[str] | None:
    """De jaren met een voorlopige CBS-status in de geladen rijen, als label ("2025/26"); een lege lijst als er
    voorlopige rijen zijn zonder periodekolom, None zonder voorlopige rijen (#1097, #1266).

    Voorlopige cijfers kan CBS nog herzien; de Periodestatus staat per rij in de tabel. None bij een andere bron, een
    tabel zonder statuskolom of met alleen definitieve jaren. "Nader voorlopig" is ook nog niet definitief.
    """
    if known.bron != "cbs" or not isinstance(df, pd.DataFrame) or _PERIODESTATUS not in df.columns:
        return None
    voorlopig = df[df[_PERIODESTATUS].astype(str).str.contains("voorlopig", case=False, na=False)]
    if voorlopig.empty:
        return None
    kolom = next((k for k in (known.periodekolom, _PERIODEKOLOM) if k and k in df.columns), None)
    if kolom is None:
        return []
    return [_jaarlabel(j) for j in sorted({str(w).strip() for w in voorlopig[kolom].dropna().unique()})]


def _voorlopig(known: KeyMeta, df: object) -> str:
    """De voorlopige CBS-jaren voor de bronregel, als ", cijfers 2025/26 voorlopig" (#1097); leeg zonder."""
    jaren = _voorlopige_jaren(known, df)
    if jaren is None:
        return ""
    return f", cijfers {_opsomming(jaren)} voorlopig" if jaren else ", cijfers deels voorlopig"


def _actualiteit(known: KeyMeta, df: object = None) -> str:
    """Hoe actueel een CBS-tabel is: welke jaren nog voorlopig zijn (#1097), wanneer CBS hem bijwerkte en wanneer de
    app hem ophaalde (#864)."""
    if known.bron != "cbs":
        return ""
    bijgewerkt = f"bijgewerkt door CBS op {_dag(known.bijgewerkt_op)}, " if known.bijgewerkt_op else ""
    return f"{_voorlopig(known, df)}, {bijgewerkt}opgehaald op {known.opgehaald_op.astimezone():%d-%m-%Y}"


def _metabron(known: KeyMeta, df: object = None) -> Bronregel:
    """Een geladen dataset in woorden, met zijn ID, uit haar meta: ook als de store de tabel kwijt is (#986).

    `df` zijn de geladen rijen, als de store ze nog heeft: daaruit komen de voorlopige CBS-jaren (#1097)."""
    tekst = meta_in_woorden(known)
    # Zonder catalogustitel is de titel het ID al.
    tekst = tekst if known.dataset in tekst else f"{tekst} ({known.dataset})"
    return tekst + _actualiteit(known, df), str(known.dataset)


def _datasetbron(key: str) -> Bronregel | None:
    """De geladen dataset achter een key in woorden, met zijn ID; None als hij onbekend is (CH-30)."""
    known = store.meta(bron := laadkey(key))
    return _metabron(known, store.gezien(bron)) if known else None


def _json(result: str) -> dict:
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _roaregio(regio: object) -> str:
    return "landelijk" if regio == ROA_LANDELIJK else str(regio)


def _roaonderdelen(herkomst: dict, sis: str | None) -> list[tuple[str, str]]:
    """De onderdelen in `herkomst` als (sleutel, naam in een zin). Een resultaat van vóór #1091 heeft de sleutel
    `schoolverlaters_sis_2024` en geen `sis`: die schoolverlaters heten naar SIS 2024, zoals in de citaties."""
    onderdelen = []
    for onderdeel in ROA_ONDERDELEN:
        sleutel, naam = onderdeel, roa_onderdeel_in_zin(onderdeel, sis)
        if onderdeel == "schoolverlaters" and onderdeel not in herkomst and ROA_SCHOOLVERLATERS_OUD in herkomst:
            sleutel, naam = ROA_SCHOOLVERLATERS_OUD, "schoolverlaters (SIS 2024)"
        onderdelen.append((sleutel, naam))
    return onderdelen


def _roaherkomst(result: str) -> str:
    """Per onderdeel van een ROA-resultaat de regio waar zijn cijfers op slaan, uit `herkomst` (#1100).

    "schoolverlaters (SIS 2025): landelijk, prognose tot 2030: Midden-Utrecht": een landelijke terugval leest zo niet
    als regionaal cijfer. Leeg zonder `herkomst`: een landelijke vraag heeft maar één regio, die de regel al noemt.
    """
    parsed = _json(result)
    if parsed.get("dataset") != ROA_ID:
        return ""
    sis = parsed.get("sis") if isinstance(parsed.get("sis"), str) else None
    regios: dict[str, dict[str, None]] = {}
    for blok in roa_blokken(parsed):
        if isinstance(herkomst := blok.get("herkomst"), dict):
            for sleutel, naam in _roaonderdelen(herkomst, sis):
                if herkomst.get(sleutel):
                    regios.setdefault(naam, {})[_roaregio(herkomst[sleutel])] = None
    delen = [f"{naam}: {' en '.join(regio)}" for naam, regio in regios.items()]
    return f", {', '.join(delen)}" if delen else ""


def _met_roaherkomst(regels: list[Bronregel], regio: str) -> list[Bronregel]:
    """De ROA-regels met de regio per onderdeel erachter; de andere regels ongewijzigd."""
    return [(tekst + regio, dataset) if dataset == ROA_ID else (tekst, dataset) for tekst, dataset in regels]


def _uwvweging(result: str) -> str:
    """Bij een UWV-resultaat met een sector de toeschrijving van het sectorgetal (#1293): een weging van de app, geen
    UWV-cijfer. Leeg zonder sector of zonder het veld (een resultaat van vóór #1293)."""
    parsed = _json(result)
    if parsed.get("dataset") != UWV_ID or not isinstance(parsed.get("gewogen_aandeel"), dict):
        return ""
    toeschrijving = parsed.get("toeschrijving")
    return f"; sectorgetal: {toeschrijving}" if isinstance(toeschrijving, str) and toeschrijving else ""


def _met_uwvweging(regels: list[Bronregel], weging: str) -> list[Bronregel]:
    return [(tekst + weging, dataset) if dataset == UWV_ID else (tekst, dataset) for tekst, dataset in regels]


def _registerbron(tool: str, result: str) -> list[Bronregel]:
    """Een opzoeking in het RIO-register (get_rio_instelling) laadt niets in de store, maar leest wel data."""
    if tool != TOOL_GET_RIO_INSTELLING:
        return []
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, dict) or not isinstance(titel := parsed.get("catalogus_titel"), str):
        return []
    bron = str(parsed.get("bron") or "RIO")
    tekst = titel if titel.startswith(bron) else f"{bron}{SCHEIDING}{titel}"
    return [(f"{tekst}, peildatum {parsed['peildatum']}" if parsed.get("peildatum") else tekst, ERKENNINGEN)]


# Bronnen buiten de catalogus die een bestand lezen: het Inspectie-oordeel (#749), de vo-oordelen met het etiket van de
# vo-context (#881), de mbo-indicatoren van DUO (#727), de tabel met het wettelijk collegegeld uit de wettekst (#729) en
# de financiële verantwoording van DUO per bestuur (#935).
_BESTANDSBRONNEN = {
    TOOL_GET_INSPECTIEOORDEEL: f"{inspectie.BRONNAAM}{SCHEIDING}{inspectie.BRONTITEL}",
    TOOL_GET_INSPECTIEOORDEEL_VO: f"{inspectie.BRONNAAM}{SCHEIDING}{inspectie_vo.BRONTITEL}, {VO_CONTEXT_DEEL}",
    TOOL_GET_MBO_INDICATOREN: f"{mbo_indicatoren.BRONNAAM}{SCHEIDING}{mbo_indicatoren.BRONTITEL}",
    TOOL_GET_COLLEGEGELD: f"{collegegeld.BRONNAAM}{SCHEIDING}{collegegeld.BRONTITEL}",
    # De vaste bronregel komt uit de tool zelf (`bron.regel`), met de GEZO-variant erin (#936).
    TOOL_GET_WO_PERSONEEL: f"{wo_personeel.BRONNAAM}{SCHEIDING}{wo_personeel.BRONTITEL}",
    TOOL_GET_BESTUURSFINANCIEN: f"{financien.BRONNAAM}{SCHEIDING}{financien.BRONTITEL}",
    # De bronregel komt uit de tool zelf (`bron.regel`), met het versienummer en de verplichte zin van LCSK (#957).
    TOOL_GET_STUDIEKEUZE: f"{studiekeuze.BRONNAAM}{SCHEIDING}{studiekeuze.BRONTITEL}",
    # De vergelijkingsgroep van Mijn instelling (#1267): de bronregel komt uit de tool zelf (`bron.regel`).
    TOOL_VERGELIJKINGSGROEP: "DUO",
    # Diploma's na 3 jaar per eerstejaars van Mijn instelling: de bronregel komt uit de tool zelf (`bron.regel`), met de
    # instromende en gediplomeerde mbo-studenten en hun versie uit het bronblok van het dashboard.
    TOOL_GET_RENDEMENT_MBO: rendement_mbo.BRONNAAM,
    # De kwaliteitsafspraken mbo: de levering, de peildatum en de publicatiedatum uit `bron`.
    TOOL_GET_KWALITEITSAFSPRAKEN_MBO: f"{kwaliteitsafspraken.BRONNAAM}{SCHEIDING}{kwaliteitsafspraken.BRONTITEL}",
    # De mbo-studenten per onderwijslocatie: de jaren, de peildatum 1 oktober en de publicatiedatum uit `bron`.
    TOOL_GET_MBO_STUDENTEN_LOCATIE: f"{mbo_locaties.BRONNAAM}{SCHEIDING}{mbo_locaties.BRONTITEL}",
    # De herkomst van eerstejaars mbo en ho: het jaar (met 'voorlopig'), de peildatum en de publicatiedatum uit `bron`.
    TOOL_GET_STUDENTEN_HERKOMST: f"{herkomst_studenten.BRONNAAM}{SCHEIDING}{herkomst_studenten.BRONTITEL}",
}
# Welke velden van `bron` in de bronregel komen, en met welk woord ervoor.
_BRONVELDEN = {"editie": "editie", "peildatum": "peildatum", "versie": "versie van", "opgehaald": "opgehaald op"}


def _bestand(tool: str, result: str) -> dict | None:
    """De `bron` van een tool die een bestand leest, met editie, peildatum en link naar het bestand."""
    if tool not in _BESTANDSBRONNEN:
        return None
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return None
    bron = parsed.get("bron") if isinstance(parsed, dict) else None
    return bron if isinstance(bron, dict) else None


def _met_hash(regel: str, result: str) -> str | None:
    """De bronregel van de Studiekeuzedatabase met de sha256 van de geladen export uit de store (#981): niet uit het
    toolresultaat, waar de cijferreeksen van een hash als bewijsgetal zouden gelden. Een SKDB-resultaat zonder geladen
    tabel (0 rijen, geen data_key) las niets: geen bronregel, want die zou zonder sha256 naast de echte staan (#1393).
    Een andere voorgeschreven regel (WOPI) heeft geen hash en blijft zoals hij is."""
    for key in stapkeys(result):
        if gevonden := studiekeuze.lading(store.meta(laadkey(key))):
            return studiekeuze.met_hash(regel, gevonden[1])
    return None if skdb.VERPLICHTE_ZIN in regel else regel


def _bestandsbron(tool: str, result: str) -> list[Bronregel]:
    if (bron := _bestand(tool, result)) is None:
        return []
    if isinstance(regel := bron.get("regel"), str) and regel:
        # Een bron met een voorgeschreven bronregel (WOPI: "WOPI 2025, Universiteiten van Nederland, …", #936).
        return [(tekst, None)] if (tekst := _met_hash(regel, result)) else []
    delen = [_BESTANDSBRONNEN[tool]]
    delen += [f"{woord} {bron[veld]}" for veld, woord in _BRONVELDEN.items() if bron.get(veld)]
    return [(", ".join(delen), None)]


def _stapbronnen(tool: str, result: str) -> list[Bronregel]:
    # Een tool met een eigen bronregel (WOPI, de financien) noemt haar bron zelf; haar tabel in de store (#956) geeft
    # geen tweede regel. Een selectie op die tabel heeft wel de regel uit de store.
    bestand = _bestandsbron(tool, result)
    datasets = [] if bestand else [bron for key in stapkeys(result) if (bron := _datasetbron(key))]
    # Een UWV- of ROA-resultaat van vóór #577 heeft geen tabel in de store: dan is zijn bron die van zijn
    # citaties (agent/meetwaarden.py), en zijn dataset die van de tool. Met een data_key staat de bron, met
    # peildatum of versie, al in `datasets`. Een tool met een eigen bronregel (het collegegeld, #970) heeft die al.
    buiten_de_store = [
        (w.bron, DATASET.get(tool)) for w in meetwaarden(result, tool) if w.bron and not w.data_key and not bestand
    ]
    if tool == TOOL_GET_ROA_BENCHMARK and (regio := _roaherkomst(result)):
        datasets, buiten_de_store = _met_roaherkomst(datasets, regio), _met_roaherkomst(buiten_de_store, regio)
    if weging := _uwvweging(result):
        datasets, buiten_de_store = _met_uwvweging(datasets, weging), _met_uwvweging(buiten_de_store, weging)
    return datasets + buiten_de_store + _registerbron(tool, result) + bestand


def _bronregels(steps: list[tuple[str, str]]) -> dict[str, str | None]:
    """Elke bronregel één keer, in volgorde van eerste gebruik, met de dataset van dat eerste gebruik."""
    regels: dict[str, str | None] = {}
    for tool, result in steps:
        for tekst, dataset in _stapbronnen(tool, result):
            regels.setdefault(tekst, dataset)
    return regels


def bronnen_van(steps: list[tuple[str, str]]) -> list[str]:
    """Elke geladen dataset en elke bron buiten de store één keer, in volgorde van eerste gebruik.

    Leeg als de beurt geen data las. Alleen de stappen tellen, niet wat het model schreef.
    """
    return list(_bronregels(steps))


def bronlinks_van(steps: list[tuple[str, str]]) -> dict[str, str]:
    """Bronregel → link naar de bronpagina (#621), voor dezelfde stappen en regels als `bronnen_van`.

    De link is de documentatie-URL van de dataset in de catalogus, alleen als http(s)-adres. Een regel
    zonder dataset die de catalogus kent, of zonder zo'n link, staat er niet in: die blijft tekst, geen gok.
    """
    links = {
        tekst: url for tekst, dataset in _bronregels(steps).items() if dataset and (url := documentatie_url(dataset))
    }
    # Het Inspectie-oordeel, de mbo-indicatoren en het collegegeld staan niet in de catalogus: hun link is het bestand of
    # de wettekst zelf (#749, #727, #729).
    for tool, result in steps:
        bron, regels = _bestand(tool, result), _bestandsbron(tool, result)
        if bron and regels and str(bron.get("url") or "").startswith("https://"):
            links.setdefault(regels[0][0], str(bron["url"]))
    return links


# --- hoe actueel de gelezen data is (#1266) ---

VOORLOPIG_REGEL = "Let op: voorlopig cijfer"


def _cbs_ladingen(steps: list[tuple[str, str]]) -> dict[str, tuple[KeyMeta, object]]:
    """De CBS-ladingen achter de stappen, per key één keer, met hun rijen als de store ze nog heeft."""
    ladingen: dict[str, tuple[KeyMeta, object]] = {}
    for _tool, result in steps:
        for key in stapkeys(result):
            bron = laadkey(key)
            if bron not in ladingen and (known := store.meta(bron)) is not None and known.bron == "cbs":
                ladingen[bron] = (known, store.gezien(bron))
    return ladingen


def actualiteitsregels(steps: list[tuple[str, str]]) -> list[str]:
    """De regels over de actualiteit onder een data-antwoord, uit de stappen (#1266): één regel "Let op: voorlopig
    cijfer" als de beurt voorlopige CBS-cijfers las, en per CBS-tabel "Nieuwe editie verwacht op …" als CBS zelf een dag
    noemt binnen 30 dagen. Leeg zonder voorlopige cijfers of zo'n dag: geen regel uit een geraden datum."""
    voorlopig: dict[str, None] = {}
    verwacht: dict[str, None] = {}
    for known, df in _cbs_ladingen(steps).values():
        jaren = _voorlopige_jaren(known, df)
        if jaren is not None:
            voorlopig[f"{_opsomming(jaren)} in {known.dataset}" if jaren else str(known.dataset)] = None
        if regel := verwacht_binnenkort(str(known.dataset)):
            verwacht[regel] = None
    regels = [f"{VOORLOPIG_REGEL}: {'; '.join(voorlopig)}. CBS kan het nog herzien."] if voorlopig else []
    return regels + list(verwacht)


# --- een vervolgantwoord zonder eigen datastap (#975) ---

# Hoe een antwoord een bron voluit noemt, naast haar label (DUO, CBS, SKDB) en dataset-ID: haar leverancier en de
# termen die alleen zij heeft. Een antwoord over een koppeling met de Studiekeuzedatabase noemde "NSE-oordeel" en geen
# van haar namen (#986).
_LEVERANCIERS = {
    "skdb": (
        studiekeuze.BRONNAAM,
        "LCSK",
        "NSE",
        "Nationale Studenten Enquête",
        "Studentenenquête",
        "numerus fixus",
        "studiekeuze",
    ),
    "unl": (wo_personeel.BRONNAAM, "WOPI"),
}


def _namen(bron: str, dataset: str) -> list[str]:
    """Waaraan een antwoord een geladen dataset herkent: bronlabel, dataset-ID, catalogustitel en leverancier."""
    namen = [bron, dataset.rsplit(":", 1)[-1], *_LEVERANCIERS.get(bron, ())]
    if (titel := bron_titel(dataset)) != dataset:
        namen.append(titel)
    return namen


def _noemt(tekst: str, naam: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(naam)}(?!\w)", tekst, re.IGNORECASE) is not None


def koppeling(key: str) -> list[KeyMeta]:
    """De geladen tabellen waar `key` uit bestaat, met hun meta: bij een koppeling elke tabel die ze las, ook een die de
    store intussen kwijt is (store.bronnen, #985); bij een geladen tabel die tabel zelf. Een koppeling is een geheel."""
    return [known for _, known in store.bronnen(key)]


def vastgelegde_bronnen(key: str) -> list[dict[str, str]]:
    """De geladen tabellen achter `key` (`koppeling`) als bronregels om te bewaren: per tabel haar bronlabel, dataset
    en de afgemaakte regel, met versie of peilmoment (de verplichte zin van LCSK) en "opgehaald op" (#987).

    Alleen labels en de tekst die al onder een antwoord staat: geen rijen, geen tekst van de gebruiker. De link volgt
    bij het lezen uit de dataset (`documentatie_url`). Leeg als de store de key niet kent."""
    return [_vastlegging(k, known) for k, known in store.bronnen(key)]


def _vastlegging(key: str, known: KeyMeta) -> dict[str, str]:
    regel, dataset = _metabron(known, store.gezien(key))
    return {"bron": known.bron, "dataset": str(dataset), "regel": regel}


def _groep(key: str, vastgelegd: dict[str, list[dict]]) -> list[dict]:
    """De bronregels achter `key`: wat de sessie vastlegde, en zonder vastlegging (een rij van vóór #987) de store."""
    return vastgelegd.get(key) or vastgelegde_bronnen(key)


def _genoemd(tekst: str, groep: list[dict]) -> bool:
    """Noemt het antwoord een van de tabellen waar de key uit bestaat? Een afgeleide key draagt bron en dataset van
    de tabel waar hij van afstamt, dus de tabellen noemen ook hem."""
    return any(_noemt(tekst, naam) for bron in groep for naam in _namen(bron["bron"], bron["dataset"]))


def _eerdere_bronregels(tekst: str, keys: list[str], vastgelegd: dict[str, list[dict]]) -> dict[str, str | None]:
    regels: dict[str, str | None] = {}
    for key in keys:
        if _genoemd(tekst, groep := _groep(key, vastgelegd)):
            for bron in groep:
                regels.setdefault(bron["regel"], bron["dataset"])
    return regels


def vervolgbronnen(
    tekst: str, keys: list[str], vastgelegd: dict[str, list[dict]] | None = None
) -> tuple[list[str], dict[str, str]]:
    """De bronregels en hun links voor een antwoord zonder eigen datastap: van de eerder geladen datasets die het noemt.

    Review 08-C2: na een koppeling van de Studiekeuzedatabase aan DUO vroeg de gebruiker welke sleutels de koppeling
    gebruikte. Het antwoord besprak de analyse en noemde LCSK, maar de beurt las niets, dus de bronlijst bleef leeg: geen
    versie, geen verplichte zin van LCSK. `keys` zijn de keys van de vorige beurt die data laadde
    (session_data.vorige_databeurt); een dataset telt mee als het antwoord hem noemt, met zijn bronlabel, dataset-ID,
    catalogustitel, leverancier of een term die alleen die bron heeft ("NSE", "numerus fixus"). Dat vraagt de prompt bij
    elke claim met data. Een losse vraag die geen bron noemt, krijgt geen bronregel. Een koppeling telt als geheel (#986):
    noemt het antwoord een van haar tabellen, dan krijgt het de regels van alle, want "NSE-oordeel, BRIN en DUO" rust ook
    op de Studiekeuzedatabase.

    De regels komen uit `vastgelegd` (key -> `vastgelegde_bronnen`, session["data_bronnen"]): bij het laden vastgelegd
    en bij heropenen uit de rij van het antwoord terug, dus ook als de store de data kwijt is, na een herstart, de
    bovengrens of de actualiteitstermijn (#987). Zonder vastlegging komen ze uit de meta in de store, ook van een tabel
    die de store intussen kwijt is, dus met de versie en de verplichte zin van LCSK (studiekeuze._bewaar).
    """
    regels = _eerdere_bronregels(tekst, keys, vastgelegd or {})
    links = {regel: url for regel, dataset in regels.items() if dataset and (url := documentatie_url(dataset))}
    return list(regels), links


def zonder_bronnensectie(tekst: str) -> str:
    """Het antwoord zonder de eigen Bronnen-sectie van het model."""
    return _EIGEN_BRONNEN.sub(_zonder_sectie, tekst)


def zonder_eigen_bronnen(tekst: str, bronnen: list[str]) -> str:
    """Het antwoord zonder de eigen Bronnen-sectie van het model, als de app de bronnen zelf geeft."""
    return zonder_bronnensectie(tekst) if bronnen else tekst


def buiten_bronnensectie(tekst: str, omzetten: Callable[[str], str]) -> str:
    """`omzetten` op het antwoord, niet op de eigen Bronnen-sectie van het model: een brontitel is een citaat."""
    stukken, vorige = [], 0
    for sectie in _EIGEN_BRONNEN.finditer(tekst):
        stukken += [omzetten(tekst[vorige : sectie.start()]), sectie.group(0)]
        vorige = sectie.end()
    return "".join([*stukken, omzetten(tekst[vorige:])])
