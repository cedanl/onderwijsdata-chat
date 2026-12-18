"""Een vaste regel met de afbakening waarop een antwoord rust, uit code (#620, R-07 en R-08).

Na de keuze "Universiteit Utrecht" (21PD) schreef het antwoord "Utrecht had in 2023/24 38.288 studenten": het
getal klopte, de naam was verkort en naast Hogeschool Utrecht dubbelzinnig. Op "Waarom zijn er meer studenten
informatica?" rustte het antwoord op wo, informatica en landelijk, maar dat stond alleen in losse tekst. Legt de
selectie van de beurt een afbakening vast die de gebruiker niet noemde, dan opent het antwoord met één regel
"**Uitgangspunt:** …": de instelling met haar volledige naam en code, de CBS-dimensies op één waarde en de
periode. Alleen uit de toolstappen, geen modeltekst (#191), net als de interpretatiezin (#514). Een eigen
berekening (run_analysis) telt met de selectie die ze las: haar uitvoer komt uit het script van het model.

Op "Wat is het rendement van onze instelling?" nam het model de bachelor en een definitie van rendement aan, maar
dat stond alleen in tekst eronder (#1330). Een DUO-selectie die op één onderwijsniveau filtert, legt dat niveau nu
vast zoals sector en vorm. Eén uitzondering op "geen modeltekst": een alinea die met de vaste marker "**Aanname:**"
begint, gaat de regel in, als "aanname: …" gemarkeerd, zodat ze nooit als feit over de bron leest. Een alinea met
een gecontroleerd getal blijft in de tekst, waar dat getal zijn citatie krijgt.

Na de keuze van een rendement in het formulier noemt de regel wat het cijfer is, uit het profiel diploma's (#1333,
agent/telprofielen/diplomas.py): bij het ho landelijk en de populatie van de CBS-cohorttabel die de beurt laadde (#1368;
geen cohorttabel, dan niets), bij het mbo dat het diplomaresultaat geen rendement van starters is, en bij de keuze
"Diploma's na 3 jaar per eerstejaars" (#1336, `get_rendement_mbo`) dat dat cijfer per instelling is en geen
cohortrendement (`rendement_delen`). Filterde de lading van 83282NED, of daarna `query_data`, op de onderwijssoort van
het startjaar, dan noemt de regel die starters (#1569).

Vraagt de vraag naar vestigingen of locaties en telt de beurt per instelling (de plaats van de instelling, geen
locatiedata uit RIO), dan zegt de regel "per instelling (plaats van de hoofdvestiging), niet per vestiging" (#1353): het
antwoord beantwoordt dan een verschoven vraag, en dat staat erboven.

Een antwoord met personeel van de universiteiten (`get_wo_personeel`) zegt in de regel of het totaal met of zonder het
HOOP-gebied Gezondheid (GEZO) is (#1356): dat verschil is groot en een lezer ziet het anders alleen onderaan, als het
model het daar zet. Dat deel staat er altijd bij zo'n stap, ook als het model geen aanname schreef of zelf een regel
onderaan zette.

Een antwoord in het Engels krijgt de kop "**Starting point:**" en de marker "assumption:" (#1376); de taal is die van
het antwoord, en bij twijfel die van de vraag (agent/antwoordtaal.py). De Nederlandse regel "Niet meegeteld:" die de
app erboven zet, het Telling-blok met de teldefinitie van de bron en de regels eronder tellen daarbij niet mee (#1389):
anders las een Engels antwoord als Nederlands. Het model schrijft
daar "**Assumption:**" in plaats van "**Aanname:**"; beide gaan de regel in. De onderdelen uit code blijven Nederlands, zoals de rest van de app.

Op "Wat is de instroom?" met "Laatste beschikbare jaar" noemde het antwoord alleen 2025/26, maar de regel de jaren van
de hele geladen key, "2021/22 t/m 2025/26" (#1442). De periode is nu die van de rijen waarin de getallen van het
antwoord staan, als één bereik over de stappen; staat een getal in meer jaren, dan het jaar dat de tekst noemt. Rust
geen getal op een rij met een schooljaar uit de key, dan blijft de periode van de key.
"""

import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace

from data.instellingen import ALIASSEN
from tools import instelling, periode, store, wo_personeel
from tools.canoniek import parse_filter_key
from tools.catalog import bron_naam
from tools.herlaad import STAP_ANALYSE
from tools.maten import ALLE
from tools.query import stapfilters
from tools.schemas import (
    TOOL_GET_MAAT,
    TOOL_GET_MBO_INDICATOREN,
    TOOL_GET_RENDEMENT_MBO,
    TOOL_GET_RIO_DATA,
    TOOL_GET_RIO_INSTELLING,
    TOOL_GET_WO_PERSONEEL,
)
from tools.store import KeyMeta

from .antwoordtaal import taal
from .dimensielabels import herhaalt_sector, vaste_waarden
from .grounding import bewijs_getallen, checked_numbers, getallen_met_positie
from .niet_meegeteld import zonder_regel as zonder_niet_meegeteld
from .onder_antwoord import zonder_regels as zonder_onder_antwoord
from .selectie import SCHEIDING, bladeren, keten, laadkey, periode_in_woorden, stapkeys
from .telling import zonder_telling
from .telprofielen import diplomas
from .telprofielen.motor import Context
from .verduidelijkstaat import Keuzes

KOP = "**Uitgangspunt:**"
KOP_EN = "**Starting point:**"
# Meer instellingen is een vergelijking of een overzicht: een opsomming daarvan is geen uitgangspunt.
_MAX_INSTELLINGEN = 3
_JAARTAL = re.compile(r"(?<!\w)(\d{4})(?!\d)")
_SCHOOLJAAR = re.compile(r"(?<!\w)(\d{4})\s*[/-]\s*(?:\d{4}|\d{2})(?!\d)")
# Een Uitgangspunt-regel in de tekst, van de app of van het model zelf: de kop en de rest van haar alinea (#1083).
_EIGEN_UITGANGSPUNT = re.compile(
    r"^[ \t]*\*\*(?:Uitgangspunt|Starting [Pp]oint)(?::\*\*|\*\*:)[^\n]*(?:\n(?![ \t]*(?:\n|\Z))[^\n]*)*\n*",
    re.MULTILINE,
)
# Een aanname van het model in een eigen alinea (#1330): de vaste marker en de rest van haar alinea; in een Engels
# antwoord "**Assumption:**" (#1376).
_AANNAME = re.compile(
    r"^[ \t]*\*\*(?:Aannames?|Assumptions?)(?::\*\*|\*\*:)([^\n]*(?:\n(?![ \t]*(?:\n|\Z))[^\n]*)*)\n*", re.MULTILINE
)
AANNAME = "aanname:"
AANNAME_EN = "assumption:"
# Een vraag naar vestigingen of locaties (#1353): telt de beurt per instelling, dan zegt de regel dat.
_VESTIGINGEN = re.compile(r"\b(?:(?:neven|hoofd)?vestiging\w*|(?:onderwijs)?locaties?)\b", re.IGNORECASE)
# Een kolom met een plaats: van de instelling ("PROVINCIE INSTELLING"), of van een vestiging of de student.
_PLAATSKOLOM = re.compile(r"provincie|gemeente|plaats|regio|corop|vestiging|locatie", re.IGNORECASE)
_INSTELLINGSKOLOMMEN = frozenset(
    {"INSTELLINGSCODE", "INSTELLINGSNAAM", "INSTELLINGSCODE_ACTUEEL", "INSTELLINGSNAAM_ACTUEEL", "BRIN"}
)
VESTIGING_MET_PLAATS = "per instelling (plaats van de hoofdvestiging), niet per vestiging"
VESTIGING = "per instelling, niet per vestiging"
# De DUO-kolommen met het onderwijsniveau: bachelor/master in het ho, niveau 1 t/m 4 in het mbo (#1330).
_NIVEAUKOLOMMEN = frozenset({"TYPE_HOGER_ONDERWIJS", "NIVEAU", "MBONIVEAU", "OPLEIDINGSNIVEAU"})


@dataclass
class _Afbakening:
    """Wat de selecties uit één dataset vastleggen."""

    instellingen: dict[str, str] = field(default_factory=dict)  # code → naam; "" als get_maat geen naam gaf
    waarden: list[str] = field(default_factory=list)  # sector en vorm van get_maat, CBS-dimensielabels
    niveaus: list[str] = field(default_factory=list)  # het niveau waarop een DUO-selectie filtert (#1330)
    perioden: list[KeyMeta] = field(default_factory=list)


@dataclass(frozen=True)
class _Deel:
    tekst: str
    genoemd: bool  # de gebruiker noemde het, of bij een instelling: de modeltekst noemt haar volledig


def _json(result: str) -> dict:
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _maatdataset(parsed: dict) -> str:
    """De dataset van een get_maat-resultaat, uit zijn recept of zijn key."""
    if isinstance(recept := parsed.get("recept"), dict) and isinstance(recept.get("dataset"), str):
        return recept["dataset"]
    known = store.meta(laadkey(key)) if isinstance(key := parsed.get("data_key"), str) else None
    return known.dataset if known else ""


def _uit_maten(steps: list[tuple[str, str]], per: dict[str, _Afbakening]) -> None:
    """De afbakening die get_maat koos: de instelling uit het register, anders de sector; de vorm tenzij alle. Ook de
    instelling van get_mbo_indicatoren (#1719): die tool geeft de cijfers van één instelling, met naam en code."""
    for tool, result in steps:
        if tool == TOOL_GET_MBO_INDICATOREN and (parsed := _json(result)):
            inst = parsed.get("instelling")
            if isinstance(inst, dict) and inst.get("instellingscode"):
                afbakening = per.setdefault(str(parsed.get("dataset") or ""), _Afbakening())
                afbakening.instellingen.setdefault(str(inst["instellingscode"]), str(inst.get("naam") or ""))
            continue
        if tool != TOOL_GET_MAAT or not (parsed := _json(result)):
            continue
        afbakening = per.setdefault(_maatdataset(parsed), _Afbakening())
        if isinstance(inst := parsed.get("instelling"), dict) and inst.get("instellingscode"):
            afbakening.instellingen.setdefault(str(inst["instellingscode"]), str(inst.get("naam") or ""))
        elif isinstance(sector := parsed.get("sector"), str) and sector:
            afbakening.waarden.append(sector)
        if isinstance(vorm := parsed.get("vorm"), str) and vorm and vorm != ALLE:
            afbakening.waarden.append(vorm)
        # Geslacht per opleiding (#742): de opleiding die de code bij de naam van het model koos.
        if isinstance(opl := parsed.get("opleiding"), dict) and opl.get("naam"):
            afbakening.waarden.append(str(opl["naam"]))


def _is_selectie(known: KeyMeta) -> bool:
    """Een CBS-key is al een selectie (de filters gaan mee naar de bron); van DUO alleen wat ervan is afgeleid."""
    return known.bron == "cbs" or (known.bron == "duo" and known.afgeleid_van is not None)


def _instellingen(key: str, known: KeyMeta) -> dict[str, str]:
    """Code → naam van de instellingen in een selectie, zoals de geladen DUO-data ze noemt.

    Een code die daar niet met een naam in staat, valt weg: de regel noemt alleen instellingen uit de bron.
    """
    if not known.instellingen or len(known.instellingen) > _MAX_INSTELLINGEN or not known.instellingskolom:
        return {}
    df = store.get(laadkey(key))
    if df is None or instelling.codekolom(df.columns) != known.instellingskolom:
        return {}
    namen = instelling.namen(df, known.instellingskolom)
    return {code: namen[code] for code in known.instellingen if code in namen}


def _berekening(key: str) -> str | None:
    """De eerste eigen berekening (run_analysis) in de afleiding van `key`, vanaf de laadkey; None als er geen is."""
    return next((k for k in reversed(keten(key)) if (m := store.meta(k)) and m.stap == STAP_ANALYSE), None)


def _bronselecties(key: str, gezien: frozenset[str] = frozenset()) -> list[str]:
    """De selecties waarop `key` rust.

    De instellingen en schooljaren van een eigen berekening, en van wat daarop verder bouwt, komen uit de rijen die
    het script van het model teruggaf. In hun plaats tellen de selecties die de berekening las (`gelezen`).
    """
    if (berekening := _berekening(key)) is None:
        return [key]
    if berekening in gezien or not (known := store.meta(berekening)):
        return []
    return [bron for k in known.gelezen or () for bron in _bronselecties(k, gezien | {berekening})]


def _niveaukolommen(df) -> list[str]:
    return [k for k in df.columns if str(k).upper().replace(" ", "_") in _NIVEAUKOLOMMEN]


def _gefilterd(key: str, kolom: str) -> Iterator[str]:
    """De filterwaarden op `kolom` in de afleiding van `key`, zoals query_data ze kreeg: één waarde per filter."""
    for k in keten(key)[:-1]:
        for naam, waarde in stapfilters(m.stap if (m := store.meta(k)) else None).items():
            col, op = parse_filter_key(naam)
            if col != kolom or op not in ("eq", "in"):
                continue
            waarden = waarde if isinstance(waarde, list) else [waarde]
            if len(waarden) == 1:
                yield str(waarden[0])


def _vaste_niveaus(key: str, known: KeyMeta) -> list[str]:
    """Het onderwijsniveau waarop een afgeleide DUO-selectie filtert, zoals de geladen bron het schrijft (#1330).

    Alleen een filter: de geladen data heeft meer niveaus en de selectie één. Een selectie die daarna groepeert, heeft
    de kolom niet meer; dan zegt het filter in haar stap welk niveau het was. De waarde komt altijd uit de geladen
    data, nooit uit het argument van het model: een filterwaarde die de bron niet kent, valt weg.
    """
    if known.bron != "duo" or (bron := store.get(laadkey(key))) is None or (df := store.get(key)) is None:
        return []
    niveaus = []
    for kolom in _niveaukolommen(bron):
        in_bron = {str(w).casefold(): str(w) for w in bron[kolom].dropna().unique()}
        if len(in_bron) < 2:
            continue
        if kolom in df.columns:
            gekozen = {str(w).casefold() for w in df[kolom].dropna().unique()}
        else:
            gekozen = {w.casefold() for w in _gefilterd(key, kolom)}
        if len(gekozen) == 1 and (waarde := in_bron.get(gekozen.pop())):
            niveaus.append(f"niveau {waarde}" if waarde.isdigit() else waarde)
    return niveaus


def _uit_selecties(steps: list[tuple[str, str]], per: dict[str, _Afbakening]) -> None:
    """De afbakening in de bladselecties van de beurt: de keys waar geen andere key van de beurt van is afgeleid."""
    bladen = bladeren([k for _, result in steps for k in stapkeys(result)])
    for key in dict.fromkeys(bron for blad in bladen for bron in _bronselecties(blad)):
        if not (known := store.meta(key)) or not _is_selectie(known):
            continue
        afbakening = per.setdefault(known.dataset, _Afbakening())
        for code, naam in _instellingen(key, known).items():
            afbakening.instellingen.setdefault(code, naam)
        afbakening.waarden += vaste_waarden(key)
        afbakening.niveaus += _vaste_niveaus(key, known)
        afbakening.perioden.append(known)


def _dragende_stappen(tekst: str, steps: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """De stappen waarop de getallen in het antwoord rusten, zoals de grenzen in het Telling-blok (#414).

    Een selectie die na een herkansing is vervangen (Aeres in plaats van de HU, #143) is geen uitgangspunt. Rust
    geen getal op een stap, dan gelden alle stappen van de beurt. Uit de modeltekst komen alleen de getallen die
    de stappen aanwijzen, geen tekst.
    """
    getallen = {cijfers for _, cijfers, _ in getallen_met_positie(tekst)}
    return [stap for stap in steps if getallen & bewijs_getallen(stap[1])] or steps


def _jaren_in_tekst(tekst: str) -> set[int]:
    """De startjaren van de schooljaren die de tekst noemt: "2023/24" en "2023/2024" zijn 2023, een los jaartal 2024
    kan 2023/24 of 2024/25 zijn."""
    jaren = {int(m.group(1)) for m in _SCHOOLJAAR.finditer(tekst)}
    los = {int(jaar) for jaar in _JAARTAL.findall(_SCHOOLJAAR.sub(" ", tekst))}
    return jaren | los | {jaar - 1 for jaar in los}


def _gebruikte_jaren(tekst: str, steps: list[tuple[str, str]]) -> set[int]:
    """De schooljaren van de rijen waarin de getallen uit `tekst` staan, over de stappen; leeg als geen getal op een
    rij met een bekend schooljaar rust.

    Staat een getal in rijen van meer jaren, dan tellen de jaren die de tekst noemt; noemt ze er geen, dan alle.
    """
    getallen = {cijfers for _, cijfers, _ in getallen_met_positie(tekst)}
    genoemd = _jaren_in_tekst(tekst)
    jaren: set[int] = set()
    for _, result in steps:
        parsed = _json(result)
        rijen = parsed.get("rijen")
        known = store.meta(key) if isinstance(key := parsed.get("data_key"), str) else None
        if not getallen or not isinstance(rijen, list) or known is None or not known.periodekolom:
            continue
        per_getal: dict[str, set[int]] = {}
        for rij in rijen:
            if (
                not isinstance(rij, dict)
                or (jaar := periode.startjaar(known.bron, rij.get(known.periodekolom))) is None
            ):
                continue
            for getal in getallen & bewijs_getallen(json.dumps(rij)):
                per_getal.setdefault(getal, set()).add(jaar)
        for kandidaten in per_getal.values():
            jaren |= (kandidaten & genoemd) or kandidaten
    return jaren


def _versmald(perioden: list[KeyMeta], jaren: set[int]) -> list[KeyMeta]:
    """De perioden als één bereik, beperkt tot `jaren` waar die in de key vallen (de schooljaren van de getallen in het
    antwoord); een key zonder zulke jaren houdt al zijn schooljaren. Zonder schooljaren: ongewijzigd."""
    gekozen = [(set(known.schooljaren) & jaren) or set(known.schooljaren) for known in perioden if known.schooljaren]
    if not gekozen:
        return perioden
    return [replace(perioden[0], schooljaren=tuple(sorted(set().union(*gekozen))))]


def _afbakeningen(steps: list[tuple[str, str]]) -> dict[str, _Afbakening]:
    per: dict[str, _Afbakening] = {}
    _uit_maten(steps, per)
    _uit_selecties(steps, per)
    return per


def afbakeningen(tekst: str, steps: list[tuple[str, str]]) -> dict[str, _Afbakening]:
    """Per dataset wat de selecties vastleggen waarop de getallen in `tekst` rusten (de afbakening van het gesprek,
    agent/gespreksafbakening.py)."""
    return _afbakeningen(_dragende_stappen(tekst, steps))


def _woord_in(tekst: str, woord: str) -> bool:
    return bool(woord) and re.search(rf"(?<!\w){re.escape(woord)}(?!\w)", tekst, re.IGNORECASE) is not None


def _niveau_genoemd(vraag: str, niveau: str) -> bool:
    """Noemt de vraag het niveau, ook als begin van een woord: "bachelors", "bacheloropleidingen"."""
    return re.search(rf"(?<!\w){re.escape(niveau)}", vraag, re.IGNORECASE) is not None


def _periode_genoemd(vraag: str, known: KeyMeta) -> bool:
    """Noemt de vraag een jaar in de periode: het begin- of eindjaar van een van haar schooljaren?"""
    jaren = set(known.schooljaren or ()) | {j + 1 for j in known.schooljaren or ()}
    return any(int(jaar) in jaren for jaar in _JAARTAL.findall(vraag))


def _is_profiel(code: str, naam: str, profiel: str | None) -> bool:
    """Is dit de instelling uit het profiel van de gebruiker (haar naam, code of een alias uit het register)?"""
    if not profiel or not profiel.strip():
        return False
    opgave = " ".join(profiel.split()).casefold()
    return opgave in {code.casefold(), naam.casefold(), *(a.casefold() for a in ALIASSEN.get(naam, []))}


def _instelling_genoemd(code: str, naam: str, vraag: str, tekst: str, profiel: str | None) -> bool:
    """Noemt het antwoord de instelling al volledig (naam of code), zodat ze niet in de regel hoeft?

    De instelling uit het profiel telt alleen als de vraag haar noemt (#1719): de gebruiker koos haar niet in deze
    vraag, en "Albeda's share …" zegt niet op welke instelling met welke code het antwoord rust."""
    bron = vraag if _is_profiel(code, naam, profiel) else tekst
    return _woord_in(bron, naam) or _woord_in(bron, code)


def _delen(
    afbakening: _Afbakening, vraag: str, tekst: str, met_instellingen: bool, profiel: str | None = None
) -> list[_Deel]:
    """De onderdelen van één dataset, zonder dubbele en zonder gecontroleerd getal (dat kreeg een citatie)."""
    delen = [
        _Deel(f"{naam} ({code})" if naam else code, _instelling_genoemd(code, naam, vraag, tekst, profiel))
        for code, naam in (afbakening.instellingen.items() if met_instellingen else ())
    ]
    # Een CBS-label dat een sector van get_maat voluit herhaalt, valt weg: "hbo · wo", niet ook "Hoger
    # beroepsonderwijs · Wetenschappelijk onderwijs" (#1451).
    delen += [
        _Deel(waarde, _woord_in(vraag, waarde))
        for waarde in afbakening.waarden
        if not herhaalt_sector(waarde, afbakening.waarden)
    ]
    # Een niveau dat de gebruiker zelf noemde, is geen aanname: het komt er niet in, ook niet naast iets ongenoemds.
    delen += [_Deel(niveau, False) for niveau in afbakening.niveaus if not _niveau_genoemd(vraag, niveau)]
    delen += [
        _Deel(jaren, _periode_genoemd(vraag, known))
        for known in afbakening.perioden
        if (jaren := periode_in_woorden(known))
    ]
    uniek: dict[str, _Deel] = {}
    for deel in delen:
        if not checked_numbers(deel.tekst):
            uniek.setdefault(deel.tekst.casefold(), deel)
    return list(uniek.values())


def _bronnaam(dataset: str) -> str:
    naam = bron_naam(dataset)
    return dataset if checked_numbers(naam) else naam


def _weergave(groepen: dict[str, list[_Deel]]) -> list[str]:
    """De onderdelen in volgorde; bij meer datasets eerst wat ze delen, daarna per dataset de rest met haar naam."""
    lijsten = [[d.tekst for d in delen] for delen in groepen.values()]
    if len(lijsten) == 1:
        return lijsten[0]
    gedeeld = [t for t in lijsten[0] if all(t in lijst for lijst in lijsten[1:])]
    uit = list(gedeeld)
    for dataset, lijst in zip(groepen, lijsten, strict=True):
        if eigen := ", ".join(t for t in lijst if t not in gedeeld):
            uit.append(f"{_bronnaam(dataset)}: {eigen}" if dataset else eigen)
    return [deel for deel in uit if not checked_numbers(deel)]


def _zonder_aannames(tekst: str) -> tuple[str, list[str]]:
    """De tekst zonder de alinea's "**Aanname:** …" van het model, en hun zinnen op één regel (#1330).

    Een alinea met een gecontroleerd getal blijft staan: in de tekst krijgt dat getal zijn citatie, in de regel niet.
    """
    aannames: list[str] = []

    def _haal_weg(m: re.Match) -> str:
        # Zonder vet en zonder scheidingsteken: een stuk achter " · " zou lezen als een onderdeel uit code.
        zin = " ".join(re.sub(r"\s*·\s*", ", ", m.group(1).replace("**", "")).split()).rstrip(".").strip()
        if not zin or checked_numbers(m.group(0)):
            return m.group(0)
        aannames.append(zin)
        return ""

    uit = _AANNAME.sub(_haal_weg, tekst)
    return (uit.rstrip(), aannames) if aannames else (tekst, [])


def _gezo_delen(steps: list[tuple[str, str]]) -> list[str]:
    """ "totaal zonder het HOOP-gebied Gezondheid (GEZO)" of "met …" per GEZO-variant die een `get_wo_personeel`-stap
    gaf (#1356), in de volgorde van de stappen; [] zonder zo'n stap."""
    varianten = [_json(result).get("gezo") for tool, result in steps if tool == TOOL_GET_WO_PERSONEEL]
    delen = [f"totaal {wo_personeel.GEZO_KORT[v]}" for v in varianten if v in wo_personeel.GEZO_KORT]
    return list(dict.fromkeys(delen))


# De onderwijssoort van het startjaar in 83282NED (hbo en wo samen): een selectie op één soort telt alleen die starters
# (#1569). Dezelfde codes als de sector in de andere ho-tabellen van CBS (tools/maten.py, SECTORCODES_CBS).
_STARTSOORT = {"A025294": "hbo", "A025297": "wo"}
# De kolom met de codes, niet haar `_label`-kolom (tools/cbs.py).
_STARTSOORT_KOLOM = re.compile(r"\w*onderwijssoort\w*(?<!_label)", re.IGNORECASE)
_STARTSOORT_FILTER = re.compile(r"trim\((\w*onderwijssoort\w*)\)\s+eq\s+'(\w+)'", re.IGNORECASE)


def _soorten_in_data(key: str) -> set[str | None] | None:
    """De soorten van het startjaar in de rijen van `key` (None voor een code die geen soort is, zoals het totaal);
    None als de selectie die kolom niet heeft."""
    df = store.get(key)
    kolom = next(
        (k for k in getattr(df, "columns", ()) if isinstance(k, str) and _STARTSOORT_KOLOM.fullmatch(k)),
        None,
    )
    if kolom is None or df is None:
        return None
    return {_STARTSOORT.get(str(v).strip().upper()) for v in df[kolom].dropna().unique()}


def _soorten_in_filter(known: store.KeyMeta) -> set[str | None] | None:
    """De soorten waarop één stap filterde: de laadaanroep (`laad`, een OData-filter) of een selectie van
    `query_data` (`stap`, haar filters zoals het model ze gaf); None als die stap niet op de soort filterde."""
    if known.laad:
        filters = known.laad[1].get("filters")
        tekst = filters.get("$filter") if isinstance(filters, dict) else filters
        codes = [m.group(2) for m in _STARTSOORT_FILTER.finditer(tekst)] if isinstance(tekst, str) else []
    else:
        codes = []
        for kolom, waarden in stapfilters(known.stap).items():
            naam, op = parse_filter_key(kolom)
            if _STARTSOORT_KOLOM.fullmatch(naam) and op in ("eq", "in"):
                codes += [str(w) for w in (waarden if isinstance(waarden, list) else [waarden])]
    return {_STARTSOORT.get(c.strip().upper()) for c in codes} or None


def _startsoort(key: str) -> str | None:
    """De onderwijssoort van het startjaar (hbo of wo) van de selectie `key`; None als ze meer dan één soort (of het
    totaal) telt, of als dat niet vast te stellen is. Uit de store, niet uit de modeltekst: de rijen van de selectie
    als die de kolom nog heeft, anders het filter van de dichtstbijzijnde stap in haar keten die op de soort filterde,
    in de lading (`KeyMeta.laad`) of in `query_data` (`KeyMeta.stap`). Een filter in `query_data` geeft zo dezelfde
    populatie als een filter in de lading."""
    soorten = _soorten_in_data(key)
    if soorten is None:
        metas = (store.meta(k) for k in keten(key))
        soorten = next((s for m in metas if m is not None and (s := _soorten_in_filter(m)) is not None), None)
    return soorten.pop() if soorten and len(soorten) == 1 and None not in soorten else None


def _populatie(tabel: str, key: str) -> str:
    """Wie er starten in de selectie `key`: die van de tabel, of de soort waarop 83282NED filterde (#1569)."""
    if tabel == "83282NED" and (soort := _startsoort(key)):
        return f"starters in het {soort}"
    return diplomas.COHORTEN[tabel][0]


def _geladen_cohorten(steps: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """De CBS-cohorttabellen waarop de toolstappen rusten, met de populatie van hun selectie, in volgorde. Per selectie
    (een key waar in deze beurt geen andere key van is afgeleid) de tabel van haar laadkey "cbs:<tabel>[:…]": laadde de
    beurt 83282NED en filterde `query_data` daarna op de wo-starters, dan telt die selectie, niet de hele lading."""
    keys = [k for _, result in steps for k in stapkeys(result) if laadkey(k).startswith("cbs:")]
    paren = ((laadkey(key).split(":")[1], key) for key in bladeren(keys))
    return list(dict.fromkeys((t, _populatie(t, key)) for t, key in paren if t in diplomas.COHORTEN))


# Het diplomaresultaat, door de vraag genoemd of gekozen (`diplomas.DIPLOMARESULTAAT`).
_DIPLOMARESULTAAT = re.compile(r"\bdiplomaresultaat\b", re.IGNORECASE)
_TERMIJNEN = (diplomas.RENDEMENT_4, diplomas.RENDEMENT_5, diplomas.RENDEMENT_7)


def _gekozen_of_genoemd(
    keuzes: Keuzes | None, vraag: str, labels: tuple[str, ...], genoemd: Callable[[str], bool]
) -> bool:
    """Koos de gebruiker een van `labels` op het formulier, of noemt de vraag het zelf (`genoemd`)? Met de keuzes als
    data leest `genoemd` alleen de vraag van de gebruiker; zonder (een heropend gesprek) de vraag met haar keuzes als
    tekst."""
    if keuzes is None:
        return genoemd(vraag)
    return keuzes.eerste(labels) is not None or genoemd(keuzes.vraag)


def rendement_delen(vraag: str, steps: list[tuple[str, str]], keuzes: Keuzes | None = None) -> list[str]:
    """Wat een rendement is, voor de Uitgangspunt-regel: `vraag` is de vraag met de gekozen opties, `steps` de
    toolstappen van de beurt, `keuzes` de keuzes als data (zonder die leest de regel ze in `vraag`).

    Een termijn bij een rendement is het ho-rendement, landelijk, met de populatie van de cohorttabel die de beurt
    laadde (#1368); laadde ze er geen (DUO, de Studiekeuzedatabase), dan zegt de regel er niets over. Filterde de
    lading van 83282NED (hbo en wo samen) op de onderwijssoort van het startjaar, dan noemt de regel die starters, niet
    "hbo en wo samen" (#1569): de populatie komt uit de selectie, niet blind uit de tabel. Het
    diplomaresultaat van het mbo is geen rendement van starters. De diploma's na 3 jaar per eerstejaars (#1336) zijn per
    instelling en geen cohortrendement, als de beurt `get_rendement_mbo` laadde, ook als de vraag de maat zelf noemt
    in een andere vorm of hoofdletter (#1465); "na 3 jaar" in die maat is geen termijn van het ho. Een aantal diploma's
    krijgt niets."""
    uit = []
    termijn = _gekozen_of_genoemd(keuzes, vraag, _TERMIJNEN, diplomas.termijn_genoemd)
    if steps and termijn and diplomas.rendement_gevraagd(Context(vraag)):
        uit += [f"{diplomas.UITGANGSPUNT_HO}, {populatie} (CBS {t})" for t, populatie in _geladen_cohorten(steps)]
    resultaat = (diplomas.DIPLOMARESULTAAT,)
    if steps and _gekozen_of_genoemd(keuzes, vraag, resultaat, lambda t: bool(_DIPLOMARESULTAAT.search(t))):
        uit.append(diplomas.UITGANGSPUNT_MBO)
    maat = (diplomas.RENDEMENT_MBO,)
    if any(naam == TOOL_GET_RENDEMENT_MBO for naam, _ in steps) and _gekozen_of_genoemd(
        keuzes, vraag, maat, lambda t: bool(diplomas.MBO_MAAT.search(t))
    ):
        uit.append(diplomas.UITGANGSPUNT_RENDEMENT_MBO)
    return uit


def _code_delen(vraag: str, tekst: str, steps: list[tuple[str, str]], profiel: str | None = None) -> list[str]:
    """De onderdelen uit de toolstappen, of [] als de selectie niets vastlegt of de gebruiker alles al noemde. De
    GEZO-variant van personeel staat er altijd bij (#1356)."""
    return [*_selectiedelen(vraag, tekst, steps, profiel), *_gezo_delen(steps)]


def _selectiedelen(vraag: str, tekst: str, steps: list[tuple[str, str]], profiel: str | None = None) -> list[str]:
    """De onderdelen uit de selecties van de toolstappen, of [] als ze niets vastleggen of de gebruiker alles noemde."""
    dragend = _dragende_stappen(tekst, steps)
    afbakeningen = _afbakeningen(dragend)
    # De periode is die van de getallen in het antwoord, niet de hele key (#1442); de gespreksafbakening houdt de key.
    jaren = _gebruikte_jaren(tekst, dragend)
    for afbakening in afbakeningen.values():
        afbakening.perioden = _versmald(afbakening.perioden, jaren)
    codes = {code for a in afbakeningen.values() for code in a.instellingen}
    met_instellingen = len(codes) <= _MAX_INSTELLINGEN
    groepen = {
        dataset: delen
        for dataset, afbakening in afbakeningen.items()
        if (delen := _delen(afbakening, vraag, tekst, met_instellingen, profiel))
    }
    if all(deel.genoemd for delen in groepen.values() for deel in delen):
        return []
    return _weergave(groepen)


def _plaats_van_instelling(kolom: str) -> bool:
    return kolom.upper().replace("_", " ").endswith(" INSTELLING")


def _vestigingsdeel(vraag: str, tekst: str, steps: list[tuple[str, str]]) -> str | None:
    """Het deel "per instelling, niet per vestiging" als de vraag naar vestigingen of locaties vraagt en de getallen
    per instelling tellen (#1353); anders None.

    Per instelling telt een get_maat met een instelling, of een selectie met een instellingskolom of alleen de plaats
    van de instelling ("PROVINCIE INSTELLING": het adres van de hoofdvestiging). Een selectie met een andere plaats
    (de vestiging in de ho-bestanden, de woonplaats van de student) of locatiedata uit RIO telt wel per plek: dan niets.
    """
    if not _VESTIGINGEN.search(vraag):
        return None
    dragend = _dragende_stappen(tekst, steps)
    if any(tool in (TOOL_GET_RIO_DATA, TOOL_GET_RIO_INSTELLING) for tool, _ in steps):
        return None
    per_instelling = any(
        tool == TOOL_GET_MAAT and isinstance(_json(result).get("instelling"), dict) for tool, result in dragend
    )
    plaats = False
    for key in bladeren([k for _, result in dragend for k in stapkeys(result)]):
        known, df = store.meta(key), store.get(key)
        if known is None or df is None:
            continue
        if known.bron == "rio":
            return None
        kolommen = [str(k) for k in df.columns]
        plaatsen = [k for k in kolommen if _PLAATSKOLOM.search(k)]
        if any(not _plaats_van_instelling(k) for k in plaatsen):
            return None
        if plaatsen or any(k.upper().replace(" ", "_") in _INSTELLINGSKOLOMMEN for k in kolommen):
            per_instelling = True
            plaats = plaats or bool(plaatsen)
    if not per_instelling:
        return None
    return VESTIGING_MET_PLAATS if plaats else VESTIGING


def _modeltekst(tekst: str) -> str:
    """Wat het model schreef, voor de taal van de regel: zonder de Nederlandse blokken uit code (#1389).

    De regel "Niet meegeteld:" erboven, het Telling-blok eronder (met de lange Nederlandse teldefinitie van DUO) en de
    regels onder het antwoord. Een Engels antwoord met zo'n blok las anders als Nederlands.
    """
    return zonder_onder_antwoord(zonder_telling(zonder_niet_meegeteld(tekst)))


def uitgangspunt(
    vraag: str,
    tekst: str,
    steps: list[tuple[str, str]],
    keuzes: Keuzes | None = None,
    profielinstelling: str | None = None,
) -> str | None:
    """De Uitgangspunt-regel, of None als de selectie niets vastlegt, de gebruiker alles al noemde en het model geen
    aanname schreef.

    `vraag` is de vraag van deze beurt met de gekozen verduidelijkingsopties, `keuzes` die opties als data (None: alleen
    de tekst in `vraag`, zoals in een heropend gesprek). `tekst` beslist of het model de
    instelling al volledig noemde (naam of code) en op welke stappen zijn getallen rusten; de onderdelen komen uit de
    toolstappen. Alleen de alinea's "**Aanname:** …" van een antwoord met data gaan de regel in, als aanname (#1330),
    en bij een antwoord met data wat een gekozen rendement is (#1333), en dat het per instelling telt als de vraag
    naar vestigingen vraagt (#1353). Een Engels antwoord krijgt de Engelse kop en marker (#1376).

    `profielinstelling` is de instelling uit het profiel van de gebruiker (naam of alias). Rust het antwoord op haar en
    noemt de vraag haar niet, dan staat ze met haar code in de regel, ook als de modeltekst haar naam noemt (#1719).
    """
    engels = (taal(_modeltekst(tekst)) or taal(vraag)) == "en"
    tekst, aannames = _zonder_aannames(tekst) if steps else (tekst, [])
    marker = AANNAME_EN if engels else AANNAME
    vestiging = _vestigingsdeel(vraag, tekst, steps) if steps else None
    delen = [
        *_code_delen(vraag, tekst, steps, profielinstelling),
        *rendement_delen(vraag, steps, keuzes),
        *([vestiging] if vestiging else []),
        *(f"{marker} {zin}" for zin in aannames),
    ]
    return f"{KOP_EN if engels else KOP} {SCHEIDING.join(delen)}" if delen else None


def zonder_uitgangspunt(tekst: str) -> str:
    """De tekst zonder Uitgangspunt-regel (kop tot het einde van haar alinea), van de app of van het model (#1083).

    Voor een eigen regel van het model die de regel uit code vervangt, en voor de historie naar het model: daar is de
    regel van de app een herhaling die het model overnam.
    """
    uit, aantal = _EIGEN_UITGANGSPUNT.subn("", tekst)
    return uit.rstrip() if aantal else tekst


def met_uitgangspunt(
    tekst: str,
    vraag: str,
    steps: list[tuple[str, str]],
    keuzes: Keuzes | None = None,
    profielinstelling: str | None = None,
) -> str:
    """Het antwoord met de Uitgangspunt-regel ervoor, als de selectie iets vastlegt dat de gebruiker niet noemde of
    het model een aanname schreef.

    Schreef het model zelf een Uitgangspunt-regel, dan vervalt die voor de regel uit code: één regel, uit de
    toolstappen (#1083). Geeft de code geen regel, dan blijft die van het model staan: dan plakt de app er geen
    tweede bij, en is er niets om te vervangen. Een alinea "**Aanname:** …" die de regel inging, staat er niet nog
    een keer onder (#1330).
    """
    regel, rest = uitgangspunt_en_rest(tekst, vraag, steps, keuzes, profielinstelling)
    if not regel:
        return tekst
    return f"{regel}\n\n{rest}" if rest.strip() else regel


def uitgangspunt_en_rest(
    tekst: str,
    vraag: str,
    steps: list[tuple[str, str]],
    keuzes: Keuzes | None = None,
    profielinstelling: str | None = None,
) -> tuple[str | None, str]:
    """(de Uitgangspunt-regel uit code, de tekst zonder eigen Uitgangspunt-regel en zonder de aannames die de regel
    inging), of (None, de tekst ongewijzigd) als de code geen regel geeft. Waar de regel komt, beslist de aanroeper
    (`_met_kopregels` in agent/run.py, #1536)."""
    eigen = zonder_uitgangspunt(tekst)
    regel = uitgangspunt(vraag, eigen, steps, keuzes, profielinstelling) if eigen.strip() else None
    if not regel:
        return None, tekst
    rest, _ = _zonder_aannames(eigen) if steps else (eigen, [])
    return regel, rest
