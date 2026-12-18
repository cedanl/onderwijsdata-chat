"""Antwoorden die uit code komen, niet uit het model (#324, #330).

Een vraag naar de betekenis van een sentinel en een weigering van een vraag buiten
het domein hebben één juist antwoord. Per model verschilde het: uit het geheugen
("doorgaans 1-4 personen") of een kale "Ik kan geen antwoord geven".

Code beslist, niet het model (#403): ook een langere vraag over -1 krijgt het
vaste antwoord, en een antwoord met feiten zonder enige opgehaalde data (een
verzonnen wedstrijddatum) wordt de vaste weigering, ook als het model niet weigert.

Een terechte weigering om een onderdrukte cel terug te rekenen (#1265) is geen weigering van een vraag buiten
het domein: die krijgt een eigen vast antwoord (#1469), niet `WEIGER_ANTWOORD`. Net zo een terechte weigering om
gegevens van één persoon op te zoeken (#1495): `PERSOON_ANTWOORD`, met de geaggregeerde route.

Een vraag over po, so of vo krijgt de vaste scope-uitleg (BEV-12): het model gaf op "groep 8"
de tooltaal door ("De tool weigerde mijn selectie") zonder de reden in gewone taal.

Regels voor de tekst van elk vast antwoord (de gebruiker leest ze letterlijk):

- Zelfaanduiding (#1577): "ik" voor de assistent, "deze app" voor het product. Nooit "deze chat", "de chat", "de app",
  "we" of "hij"/"zij" voor de app; ook niet in `tools.terugrekenen.MELDING`, die `TERUGREKEN_ANTWOORD` opent.
  prompts/system.md (Toon en stijl) geeft het model dezelfde regel; tests/test_vaste_antwoorden.py bewaakt hem.
- B1 (#1139, #1578): geen zin boven 25 woorden, ook niet in een opsommingspunt; een afkorting staat er voluit bij
  ("Associate degree (Ad)"). tests/test_zinslengte_vaste_teksten.py meet elke publieke tekstconstante hier.
"""

import json
import re

from core.sentinels import BETEKENIS
from tools import scopeprofiel
from tools.ho_markers import noemt_vo_doorstroom
from tools.terugrekenen import MELDING as TERUGREKEN_MELDING

from .selectie import data_keys

_MIN = r"[-−–]\s?1"
_SENTINELVRAAG = re.compile(
    rf"\b(?:wat\s+(?:betekent|beteken|is|zegt)|waarvoor\s+staat|wat\s+houdt)\b[^?.\n]{{0,40}}(?<![\w.,]){_MIN}(?![\d.,])",
    re.IGNORECASE,
)
# Een langere vraag: "... staan soms waarden van -1. Wat betekent dat, en hoe reken ik ermee?" (#403)
_LOSSE_MIN_EEN = re.compile(rf"(?<![\w.,]){_MIN}(?![\d]|[.,]\d)")  # -1. aan zinseinde wel, -1,5 niet
_BETEKENISWOORD = re.compile(
    r"\b(?:betekent|betekenis|beteken|staat\s+(?:dat|dit|het)?\s*voor|waarvoor\s+staat|houdt\s+(?:dat|dit|het)\s+in)\b",
    re.IGNORECASE,
)
# Een feitelijke bewering: een getal of jaartal. Zonder opgehaalde data heeft die geen bron.
_GETAL = re.compile(r"\d")
# Een getal als feit, ook in een overzicht (#1627): een aantal van twee of meer cijfers, een getal met een duizendtal-
# of decimaalteken of een percentage. Een tijdsaanduiding (2030, 2024/25, 2021-2025, 1 oktober) telt hier niet: dat
# zoekt _GETAL; een niveaunaam (mbo-4, niveau 2) is geen getal.
_MAANDEN = "januari|februari|maart|april|mei|juni|juli|augustus|september|oktober|november|december"
_TIJD = re.compile(
    rf"(?<![\d.,])(?:19|20)\d{{2}}(?:\s*[/\-–]\s*'?(?:(?:19|20)\d{{2}}|\d{{2}}))?(?![\d.,]\d|\d)"
    rf"|\b\d{{1,2}}\s+(?:{_MAANDEN})\b",
    re.IGNORECASE,
)
_NIVEAUNAAM = re.compile(r"\b(?:mbo|niveau)[-\s]?[1-4]\b", re.IGNORECASE)
_GETAL_ALS_FEIT = re.compile(r"\d{2,}|\d[.,]\d|\d\s?(?:%|procent\b)", re.IGNORECASE)
# Een overzicht van wat je kunt vragen (#1627): een lijst of kopjes, minstens drie regels. "mbo-4", "jaar 2" of
# "ROA-prognoses tot 2030" zijn daarin een omschrijving, geen bewering; een getal als feit blijft een bewering.
_LIJSTREGEL = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)]|#{1,6})\s+\S", re.MULTILINE)
_MIN_LIJSTREGELS = 3

SENTINEL_ANTWOORD = (
    f"In DUO-bestanden is −1 een {BETEKENIS}. Een totaal over zulke cellen is daarom een ondergrens: "
    "de onderdrukte aantallen ontbreken erin.\n\n"
    "Voor kleine aantallen noemt DUO in de bestandsbeschrijving de regel '1 t/m 4 gepubliceerd als 4'. "
    "Niet elk bestand volgt die. De vo-bestanden publiceren een aantal van 1 t/m 4 als 4: een som is dan een "
    "bovengrens. Andere bestanden, zoals die van het hoger onderwijs, zetten kleine aantallen op −1. Welk aantal "
    "achter een −1 zit, staat niet in de DUO-beschrijving.\n\n"
    "Bron: de DUO-bestandsbeschrijving, getoetst aan de data van de bestanden."
)

_WEIGERING = re.compile(
    r"\bkan\s+(?:u|je|jou|ik)?\s*(?:hier|daar|hierbij|dit)?\s*geen\s+antwoord\b"
    r"|\bkan\s+(?:daar|hier|hierbij|dit)\s+niet\s+mee\s+helpen\b"
    r"|\bkan\s+(?:u|je)\s+(?:hier|daar)?\s*niet\s+helpen\b"
    r"|\bvalt\s+(?:daar|hier|dit)?\s*buiten\b"
    r"|\bbuiten\s+(?:mijn|het)\s+(?:bereik|domein|onderwerp|scope)\b",
    re.IGNORECASE,
)

# De bronnen staan er als voorbeeld, niet als volledige lijst (#1579): de app gebruikt ook UWV, ROA en de
# Onderwijsinspectie, en per omgeving de Studiekeuzedatabase en WOPI (tools/beschikbaarheid.py). Geen "open": met de
# gelicentieerde Studiekeuzedatabase is niet alle data open (#1010). Zo klopt de tekst in elke omgeving.
WEIGER_ANTWOORD = (
    "Deze vraag valt buiten wat ik kan beantwoorden: ik werk met Nederlandse onderwijsdata, bijvoorbeeld van CBS, DUO "
    "en RIO.\n\n"
    "Vragen die wel kunnen:\n"
    "- Hoeveel eerstejaars had de Hogeschool Utrecht in 2024/25?\n"
    "- Hoe ontwikkelde het aantal wo-studenten zich de afgelopen vijf jaar?\n"
    "- Welke hbo-opleidingen hebben de meeste deeltijdstudenten?"
)

# Een weigering om een onderdrukte cel terug te rekenen (#1265, #1469): de vraag gaat wel over open onderwijsdata.
# Smal: de tekst moet de onderdrukking noemen én weigeren om te rekenen ("reken ik niet uit/terug", "niet
# terugrekenen", "niet terug te rekenen", "terugrekenen doen we niet"). Een uitleg als "houd rekening met
# onderdrukte cellen" of "reken niet op een exact aantal" is geen weigering en blijft staan.
_ONDERDRUKT = re.compile(r"\bonderdrukt\w*", re.IGNORECASE)
_REKEN_WEIGERING = re.compile(
    r"\bniet\s+(?:terug|uit)(?:\s+te\s+)?reken"
    r"|\bgeen\b[^.\n;:]{0,40}?\b(?:terug|uit)(?:\s+te\s+)?reken"
    r"|\b(?:terug|uit)reken\w*\s+(?:\w+\s+){0,2}?(?:niet|geen)\b"
    r"|\breken(?:en|t)?\b[^.\n;:]{0,40}?\b(?:niet|geen\b[^.\n;:]{0,30}?)\s+(?:terug|uit)\b",
    re.IGNORECASE,
)

TERUGREKEN_ANTWOORD = (
    f"{TERUGREKEN_MELDING}\n\n"
    "Een cel die de bron onderdrukt, is bewust weggelaten, bijvoorbeeld omdat het aantal te klein is om te publiceren. "
    "Haal je de zichtbare cellen van het totaal af, dan reconstrueer je precies die waarde. Daarom doe ik dat niet. "
    "De zichtbare cellen, het totaal en het aandeel dat daaruit volgt, kan ik je wel laten zien."
)

# Een weigering om gegevens van één persoon op te zoeken (#1495): de vraag gaat wel over onderwijsdata, en de modeltekst
# noemt vaak een jaar of studiejaar ("eerstejaars in 2019/20", "jaar 2") bij de geaggregeerde route. Smal: de tekst moet
# weigeren, één persoon of gegevens per persoon noemen én zeggen dat de bronnen geaggregeerd zijn. Een vraag buiten het
# domein ("Het weer in 2024 kan ik niet opzoeken") noemt geen persoon en blijft de vaste weigering. Weigerzinnen (#1619):
# ook "Ik kan ze niet gebruiken" en "Ik kan daarom niet zeggen"; de persoon en het geaggregeerde blijven de smalle poort.
_PERSOON = re.compile(
    r"\b(?:per|één|een\s+specifieke|individuele?|enkele?)\s+(?:student|persoon|leerling|deelnemer)\b"
    r"|\bindividueel\s+niveau\b|\bpersoonsgegevens\b",
    re.IGNORECASE,
)
_GEAGGREGEERD = re.compile(r"\bgeaggregeerd\w*|\baggregat\w*", re.IGNORECASE)
_PERSOON_WEIGERING = re.compile(
    r"\bkan\s+ik\s+niet\b|\bniet\s+(?:opzoeken|ophalen|opvragen|herleiden|inzien|gebruiken)\b|\bgeen\s+gegevens\b"
    r"|\bkan\s+(?:ik\s+)?(?:daarom\s+)?niet\s+zeggen\b",
    re.IGNORECASE,
)

PERSOON_ANTWOORD = (
    "Gegevens over één persoon zoek ik niet op. De bronnen van deze app zijn geaggregeerd: ze bevatten geen gegevens "
    "per student. Kleine aantallen zijn onderdrukt, zodat een cijfer niet naar een persoon te herleiden is. Ook een "
    "combinatie van kenmerken gebruik ik niet om één persoon terug te vinden.\n\n"
    "Wel kan ik geaggregeerde cijfers ophalen als context, bijvoorbeeld:\n"
    "- Hoeveel eerstejaars begonnen vorig studiejaar aan een wo-bachelor Psychologie?\n"
    "- Hoeveel procent van de eerstejaars in het wo stroomt door naar het tweede jaar?"
)

# Een vraag over een vo-school (#549): de scope is mbo/hbo/wo (#355). Geen cijfers, en niet "de bron bestaat niet".
VO_ANTWOORD = (
    "Deze app behandelt alleen het mbo, hbo en wo. Scholen voor primair, speciaal en voortgezet onderwijs, "
    "zoals een gymnasium of lyceum, vallen daarbuiten: daarover geef ik geen cijfers.\n\n"
    "Vragen die wel kunnen:\n"
    "- Hoeveel eerstejaars had de Erasmus Universiteit Rotterdam vorig studiejaar?\n"
    "- Hoeveel studenten heeft Hogeschool Rotterdam?\n"
    "- Welke mbo-opleidingen hebben de meeste studenten?"
)


# De uitleg als de beurt op de scopegrens van de app stuit (#355, BEV-12). Gewone taal: geen tool,
# selectie of weigering, en niet dat de bron niet bestaat (zoals scopeprofiel.MELDING het model vraagt).
SCOPE_UITLEG = (
    "Deze app beantwoordt alleen vragen over het mbo, hbo en wo. Het primair, speciaal en voortgezet onderwijs (po, so "
    "en vo, zoals de basisschool en de middelbare school) behandelt deze app niet. Daarover geef ik geen cijfers. "
    "Alleen bij een vraag over de doorstroom van het vo naar het mbo, hbo of wo gebruik ik vo-cijfers als context.\n\n"
    "Vragen die wel kunnen:\n"
    "- Hoeveel eerstejaars had de Hogeschool Utrecht in 2024/25?\n"
    "- Hoeveel vmbo-leerlingen stromen door naar het mbo?"
)

# Een tabel over alle onderwijsniveaus zonder sectorselectie (CBS en DUO labelen hem 'Allen') is geen po/so/vo-bron:
# de reden is dat de chat er geen mbo/hbo/wo-deel uit kan selecteren (scopeprofiel.REDEN_ALLE_NIVEAUS).
SCOPE_UITLEG_ALLE_NIVEAUS = (
    "Deze tabel bevat alle onderwijsniveaus samen, zonder selectie op mbo, hbo of wo. Deze app beantwoordt alleen "
    "vragen over het mbo, hbo en wo. Zo'n tabel laad ik daarom niet.\n\n"
    "Vaak bestaat er een variant van de tabel alleen voor het mbo, hbo of wo. Stel je vraag met de sector erbij, "
    "dan zoek ik die variant op, bijvoorbeeld:\n"
    "- Hoeveel mbo-gediplomeerden waren er in 2023?\n"
    "- Hoeveel hbo-studenten had Nederland in 2024/25?"
)

# Tooltaal in het antwoord: "De tool weigerde mijn selectie", "de selectie werd geweigerd".
_TOOLWEIGERING = re.compile(
    r"\btools?\b[^.\n]{0,30}\bweiger|\bweiger\w*\s+(?:mijn|de|je)\s+selectie\b|\bselectie\b[^.\n]{0,30}\bgeweigerd\b",
    re.IGNORECASE,
)
# Een vraag die ook mbo, hbo of wo noemt ("hbo-studenten die van het vwo komen") valt niet buiten de scope.
_MBO_HBO_WO = re.compile(r"\b(?:mbo|hbo|wo|ho|hoger\s+onderwijs|hogescho\w*|universiteit\w*|roc)\b", re.IGNORECASE)


def _scopegrens(result: str) -> dict | None:
    """De weigering als een tool deze stap buiten de scope legde (po, so of vo, of alle onderwijsniveaus zonder
    sectorselectie); anders None. Een RIO-register zonder sectorfilter (REGISTER_MELDING) is geen po/so/vo-vraag:
    dat register haalt de chat voor niemand op."""
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return None
    if (
        isinstance(parsed, dict)
        and parsed.get("buiten_scope") is True
        and parsed.get("melding") != scopeprofiel.REGISTER_MELDING
    ):
        return parsed
    return None


def scope_uitleg(tekst: str, tool_results: list[str], vraag: str) -> str | None:
    """De vaste scope-uitleg als de beurt zonder data op de scopegrens stuitte; anders None.

    Code beslist (#191): heeft een stap data geladen, of noemt de vraag mbo, hbo of wo of de doorstroom uit het vo
    (#877), dan blijft het antwoord van het model; het model kan na een po/so/vo-tabel een passende bron gevonden
    hebben (#563).
    Anders is het de uitleg als een tool de data buiten de scope legde (`buiten_scope`), of als het
    antwoord tooltaal doorgeeft op een vraag die po, so of vo noemt. Had elke weigering de reden `alle_niveaus`
    (een tabel over alle onderwijsniveaus zonder sectorselectie), dan zegt de uitleg dat, niet de po/so/vo-tekst."""
    if data_keys(tool_results) or _MBO_HBO_WO.search(vraag) or noemt_vo_doorstroom(vraag):
        return None
    if weigeringen := [w for result in tool_results if (w := _scopegrens(result))]:
        if all(w.get("reden") == scopeprofiel.REDEN_ALLE_NIVEAUS for w in weigeringen):
            return SCOPE_UITLEG_ALLE_NIVEAUS
        return SCOPE_UITLEG
    if scopeprofiel.PO_SO_VO.search(vraag) and _TOOLWEIGERING.search(tekst):
        return SCOPE_UITLEG
    return None


# Uitval in het hbo of wo heeft geen bron in de app: de systeemprompt laat het model dat zeggen en naar
# de Factsheet Studiesucces van de Vereniging Hogescholen verwijzen. Dat antwoord heeft geen tool nodig,
# maar noemt vaak een jaartal ("het laatste cohort is 2022", "na jaar 1"): zo'n verwijzing is geen
# verzonnen feit. Een eigen uitvalpercentage of een weigerzin ernaast wel; dan komt dit vaste antwoord.
_HO_UITVAL_VERWIJZING = (
    re.compile(r"\bVereniging\s+Hogescholen\b", re.IGNORECASE),
    re.compile(r"\bStudiesucces\b", re.IGNORECASE),
)
_PERCENTAGE = re.compile(r"\d+(?:[,.]\d+)?\s?(?:%|procent)", re.IGNORECASE)

HO_UITVAL_ANTWOORD = (
    "Voor het hbo en het wo heeft deze app geen uitvalcijfer. De CBS-cohorttabellen tellen wie op een peilmoment "
    "'uit het hbo' is: wie naar het wo overstapt, telt daar mee. Ze tellen alle starters, ook in een Associate degree "
    "(Ad) en in deeltijd. De Vereniging Hogescholen telt uitval uit het hoger onderwijs bij voltijd bachelors. Ik reken "
    "daarom geen eigen percentage uit.\n\n"
    "Het uitvalcijfer staat in de Factsheet Studiesucces van de Vereniging Hogescholen."
)


def sentinelvraag(vraag: str) -> str | None:
    """Het vaste antwoord als de vraag naar de betekenis van -1 gaat."""
    if _SENTINELVRAAG.search(vraag) or (_LOSSE_MIN_EEN.search(vraag) and _BETEKENISWOORD.search(vraag)):
        return SENTINEL_ANTWOORD
    return None


# Een onderwijsterm die de vraag binnen het domein zet (#1718): "Wat is de uitval?" is vaag, maar geen vraag buiten het
# domein. Een weigering van het model of een jaartal zonder data werd daar de vaste buiten-domeintekst. Smal gehouden:
# alleen de maten waar de app over gaat, niet elk onderwijswoord ("school", "les").
_DOMEINTERM = re.compile(
    r"\b(?:studie)?(?:uitval\w*|uitvaller\w*|instroom\w*|instromer\w*|doorstroom\w*|doorstromer\w*|uitstroom\w*|"
    r"rendement\w*|studiesucces\w*|diplomarendement\w*|drop-?outs?)\b",
    re.IGNORECASE,
)


def binnen_domein(vraag: str) -> bool:
    """Noemt de vraag een onderwijsmaat uit het domein (uitval, instroom, doorstroom, rendement, studiesucces)?"""
    return bool(vraag) and _DOMEINTERM.search(vraag) is not None


def weigering(tekst: str, tool_calls: list[dict], eerder_gesprek: bool = False, vraag: str = "") -> str | None:
    """Het vaste weigerantwoord als het model zonder tools weigert of iets beweert.

    Een vervolgvraag op een eerder antwoord of eerder opgehaalde data (`eerder_gesprek`)
    mag zonder tools een getal noemen; een eerste antwoord zonder enige data niet (`_bewering_zonder_bron`). Een
    overzicht van wat je kunt vragen ("Wat kan ik hier allemaal vragen?") blijft staan, ook met "mbo-4", "jaar 2" of
    "tot 2030" erin (#1627); met een aantal of percentage erin wordt het de vaste weigering.

    Uitzondering: de verwijzing voor ho-uitval (Factsheet Studiesucces van de Vereniging Hogescholen)
    blijft staan, ook met een jaartal; met een eigen percentage of een weigerzin wordt het `HO_UITVAL_ANTWOORD`.
    Een weigering om een onderdrukte cel terug te rekenen wordt het `TERUGREKEN_ANTWOORD`, ook met een jaartal (#1469).
    Een weigering om gegevens van één persoon op te zoeken wordt het `PERSOON_ANTWOORD` in plaats van de vaste weigering
    (#1495): de vraag valt niet buiten het domein, maar de bronnen zijn geaggregeerd. In een vervolgbeurt zonder weigerzin
    blijft de modeltekst, net als elk ander antwoord daar.

    Noemt de `vraag` een maat uit het domein (`binnen_domein`: uitval, instroom, rendement, studiesucces), dan nooit
    `WEIGER_ANTWOORD` (#1718): de modeltekst blijft, en een getal zonder bron houdt de getalcontrole tegen.
    """
    if tool_calls:
        return None
    if all(patroon.search(tekst) for patroon in _HO_UITVAL_VERWIJZING):
        return HO_UITVAL_ANTWOORD if _PERCENTAGE.search(tekst) or _WEIGERING.search(tekst) else None
    if _ONDERDRUKT.search(tekst) and _REKEN_WEIGERING.search(tekst):
        return TERUGREKEN_ANTWOORD
    if _WEIGERING.search(tekst) or (not eerder_gesprek and _bewering_zonder_bron(tekst)):
        if _privacyweigering(tekst):
            return PERSOON_ANTWOORD
        return None if binnen_domein(vraag) else WEIGER_ANTWOORD
    return None


def _bewering_zonder_bron(tekst: str) -> bool:
    """Noemt een antwoord zonder opgehaalde data een getal als feit (#403, #1627)?

    Een aantal of percentage altijd. Een jaartal, datum of los cijfer ("in 2024", "op 30 september 2023", "jaar 2")
    alleen buiten een overzicht van wat je kunt vragen: "Het weer in 2024 was zonnig" blijft een bewering,
    "- ROA-prognoses tot 2030" in een lijst niet. Een niveaunaam (mbo-4) is geen getal."""
    zonder_namen = _NIVEAUNAAM.sub(" ", tekst)
    if _GETAL_ALS_FEIT.search(_TIJD.sub(" ", zonder_namen)):
        return True
    return bool(_GETAL.search(zonder_namen)) and len(_LIJSTREGEL.findall(tekst)) < _MIN_LIJSTREGELS


def _privacyweigering(tekst: str) -> bool:
    """Weigert de tekst gegevens van één persoon, met de geaggregeerde bronnen als reden (#1495)?"""
    return all(p.search(tekst) for p in (_PERSOON_WEIGERING, _PERSOON, _GEAGGREGEERD))
