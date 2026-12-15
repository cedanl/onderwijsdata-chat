"""Gaat een vraag aantoonbaar over vervolgonderwijs? Code beslist, niet het model (#556, #191, #877).

De zoekpoort voor de vo-context (`scopeprofiel.VO_CONTEXT`) gaat open als `opent_vo_context` waar is: de
vraag noemt het hoger onderwijs (`noemt_ho`, epic #554), of ze noemt een vo-niveau samen met een vervolgdoel
(`noemt_vo_doorstroom`, besluit A van #877: ook vmbo → mbo, niet alleen naar het ho).

`noemt_ho` volgt de woordgrensregel van `tools.catalog._word_match`: korte termen (<= 3 tekens) alleen als
heel woord (`\\b<term>\\b`, dus "woning", "hoger" en "vwo" tellen niet, "wo-master" en "(wo)" wel); langere
termen als deelstring, zodat "Hanzehogeschool" en "universiteiten" meetellen. De regel is gekopieerd, niet
geïmporteerd: deze module kent alleen strings en importeert de catalogus niet.

Alleen geen marker: "instroom", "studenten", "doorstroom", "instelling" en "regio". Ze komen ook in
mbo-vragen voor; als losse marker brachten ze het lek van 6 oktober terug (`voprognoses` bij "per
instelling"). Ook "havo" en "vwo" niet (#597): een zuivere vo-vraag ("Hoeveel leerlingen zitten er op het
vwo?") opende zo de poort, tegen het scopebesluit in (#355). Een doorstroomwoord telt daarom alleen naast
een vo-niveau ("Hoeveel vmbo'ers stromen door?"), het mbo alleen naast een vo-niveau ("van het vmbo naar
het mbo"), en een vraag die het po noemt opent zo niets: po en (v)so blijven dicht. Voortijdig
schoolverlaters (vsv) zijn geen vo-niveau, maar hun terugkeer in het onderwijs is wel doorstroom.
Naast een vo-niveau telt ook de instroom in vervolgonderwijs als vervolgdoel (#1039, seminar): "instroom",
"eerstejaars" en "aankomende/toekomstige/potentiële studenten" ("Hoeveel potentiële eerstejaars zitten nu in havo 4?").
Instroom binnen het vo ("instroom in de havo", "instroom vmbo per gemeente", "Hoeveel eerstejaars zitten er op het
vwo?") blijft dicht, behalve met een van die drie bijvoeglijke naamwoorden ervoor: die zeggen dat het om toekomstige
studenten gaat.

De poort kijkt naar de vraag van de gebruiker, niet naar de zoekterm van het model (#597): anders opent
het model de poort door zelf "hbo" of "doorstroom" toe te voegen. `run()` zet die vraag per beurt
(`beurtvraag`); buiten de chat (MCP, evals) is er geen en beslist de zoekterm.

Een bron over meer onderwijssoorten laadt haar vo-deel alleen op een strengere toets, `vo_deel_poort` (#879, #880):
de vo-context open én het vo zelf genoemd. Een hbo-vraag opent de vo-context ook, maar zonder vo-niveau zou een
CBS-tabel per woonregio dan vo-leerlingen tussen de studenten zetten. Buiten een beurt blijft dat deel dicht: daar
beslist het recept van de lading.

`HO_MBO_CONTEXT` is een andere, bredere wegblijf-guard (met mbo, student, eerstejaars, roc) voor de vaste
uitleg vóór het model (`agent.vo_school`, `agent.po_vraag`); `opent_vo_context` is de striktere toets voor
het zoeken.
"""

import contextlib
import re
from collections.abc import Generator
from contextvars import ContextVar

_KORT = ("wo", "ho", "hbo")
_LANG = ("hogeschool", "hogescholen", "universiteit", "universiteiten")

_KORTE_MARKER = re.compile(rf"\b(?:{'|'.join(_KORT)})\b")
_HOGER_ONDERWIJS = re.compile(r"hoger\s+onderwijs")

# Een vo-niveau (#877): de onderwijssoort, of een leerling ervan ("havisten", "vmbo'ers", "vwo-leerlingen").
# Geen vso: (v)so blijft dicht. "vo" en de soorten alleen als heel woord: "vooral", "vwoord" tellen niet. Ook de
# alledaagse woorden die `scopeprofiel.PO_SO_VO` sinds #1076 kent: middelbare scholieren, gymnasium, lyceum.
_VO_NIVEAU = re.compile(
    r"\b(?:vo|vmbo|havo|vwo|vavo|havist(?:en)?|voortgezet\s+onderwijs|middelbare\s+(?:scho(?:ol|len)|scholier(?:en)?)"
    r"|gymnasi(?:um|a|ast)\w*|lyce(?:um|a)\w*)\b",
    re.IGNORECASE,
)
# Een vervolgdoel na het vo: het mbo of een roc, of een woord dat zegt dat leerlingen ergens heen gaan.
_MBO = re.compile(r"\b(?:mbo|roc)\b", re.IGNORECASE)
_DOORSTROOM = re.compile(
    r"\b(?:doorstro\w*|uitstro\w*|stro\w*\s+(?:\w+\s+)?(?:door|uit)|vervolgonderwijs|vervolgopleiding\w*|vervolgstudie\w*"
    r"|verder\s+(?:studeren|leren)"
    r"|na\s+(?:het\s+|hun\s+|een\s+|zijn\s+|haar\s+)?(?:behalen\s+van\s+(?:het\s+|hun\s+|een\s+)?)?"
    r"(?:eind)?(?:examen\w*|diploma\w*|diplomering)"
    r"|na\s+(?:het|de|hun)\s+(?:vmbo|havo|vwo|vo|vavo|middelbare\s+school))\b",
    re.IGNORECASE,
)
# Doorstroom binnen het vo ("van het vmbo naar de havo", "door naar de bovenbouw", "toegelaten tot het vwo") is geen
# vervolgonderwijs.
_VO_DOEL = re.compile(
    r"\b(?:naar|tot)\s+(?:het\s+|de\s+|een\s+)?(?:vmbo|havo|vwo|vo|gymnasium|lyceum|bovenbouw|voortgezet\s+onderwijs)\b",
    re.IGNORECASE,
)
# Instroom in vervolgonderwijs als vervolgdoel naast een vo-niveau (#1039): de bovenbouw als voorspeller van de
# ho-instroom. Los telt het niet (zie de module-uitleg): alleen samen met `_VO_NIVEAU`.
_TOEKOMSTIG = r"(?:aankomende|toekomstige|potenti[eë]le)"
_HO_INSTROOM = re.compile(rf"\b(?:instro\w*|eerstejaars\w*|{_TOEKOMSTIG}\s+(?:\w+\s+)?student\w*)", re.IGNORECASE)
# Instroom binnen het vo: instroom of eerstejaars in, op of naar een vo-soort ("instroom in de havo", "eerstejaars op
# het vwo", "eerstejaars in de brugklas"). Niet "van": "instroom van havisten" gaat over leerlingen die het vo verlaten.
# Een bijvoeglijk naamwoord als "toekomstige" maakt er weer ho-instroom van.
_VO_SOORT = (
    r"(?:vmbo|havo|vwo|vo|gymnasium|lyceum|bovenbouw|onderbouw|brugklas\w*|voortgezet\s+onderwijs|middelbare\s+school)"
)
_VO_INSTROOM = re.compile(
    rf"\b(?:instro\w*|eerstejaars\w*)\s+(?:\w+\s+){{0,2}}?(?:in|op|naar)\s+(?:het\s+|de\s+|een\s+)?{_VO_SOORT}\b"
    # "Hoeveel instroom heeft het vmbo?"
    rf"|\binstro\w*\s+(?:heeft|hebben|had|hadden)\s+(?:het\s+|de\s+)?{_VO_SOORT}\b"
    # Zonder voorzetsel: "instroom vmbo per gemeente", "instroom leerlingen vwo" (#1337). Een samenstelling of
    # persoonsnaam erna ("instroom havo-leerlingen", "vwo'ers") is wel instroom uit het vo, en "van"/"uit" ook.
    rf"|\binstro\w*\s+(?:leerlingen?\s+)?{_VO_SOORT}(?![-\w'’])"
    # "eerstejaars havo", "havo-eerstejaars": de eerste klas van die vo-soort
    rf"|\beerstejaars\w*\s+{_VO_SOORT}\b|\b{_VO_SOORT}[-\s]eerstejaars\b",
    re.IGNORECASE,
)
_TOEKOMSTIG_RE = re.compile(rf"\b{_TOEKOMSTIG}\b", re.IGNORECASE)
# Voortijdig schoolverlaters die terugkeren in het onderwijs (#877).
_VSV = re.compile(r"\b(?:vsv\w*|voortijdig(?:e)?\s+schoolverlat\w*)", re.IGNORECASE)
_TERUGKEER = re.compile(
    r"\b(?:terugke\w*|herinstro\w*|(?:ke(?:ren|ert|erden)|ko(?:men|mt))\s+(?:\w+\s+){0,3}terug)\b", re.IGNORECASE
)
# Po en (v)so: wie die noemt, opent met een doorstroomwoord niets ("doorstroom van de basisschool naar het vwo").
_PO_SO = re.compile(
    r"\b(?:po|vso|sbo|basisonderwijs|basisschool\w*|basisscholen|primair\s+onderwijs|speciaal\s+onderwijs"
    r"|groep\s+[1-8]|kleuters?)\b",
    re.IGNORECASE,
)

# Een mbo/hbo/wo-instelling ("Erasmus Universiteit Rotterdam", "Hanzehogeschool", "ROC van Twente") of
# ho-context ("wo-studenten", "eerstejaars", "naar het mbo") in de vraag: die blijft bij het model (epic #554).
# Een toelatingsvraag over een ho-opleiding (#878, #957): "Welk profiel heb ik met havo nodig voor Verpleegkunde?",
# "Kan ik met een havo-diploma naar Geneeskunde?", "Welke vakken moet ik met vwo hebben voor de bachelor Psychologie?".
# Het vo-niveau is dan de vooropleiding, geen vo-data; de Studiekeuzedatabase heeft de eisen (weergave toelating).
# Smal (#968): een los toelatingswoord of een losse graad telt niet ("toegelaten tot het vwo", "de toelatingstoets",
# "leraren met een master"). Wel: havo of vwo als vooropleiding met een doel, een opleiding of studie als doel,
# een toelatingseis voor iets anders dan een vo-niveau, en de twee termen die alleen het ho kent. Een vo-doel ("naar het vwo") sluit uit.
TOELATING_HO = re.compile(
    r"\bmet\s+(?:een\s+)?(?:havo|vwo)(?:-diploma)?(?![-\w])[^.?!]*\b(?:nodig|naar|toegelaten|toelaatbaar|studeren)\b"
    r"|\bvoor\s+(?:de\s+|een\s+)?(?:bachelor|master|opleiding|studie)\b"
    r"|\b(?:toelatings|vooropleidings)eis\w*[^.?!]*\bvoor\s+(?!(?:het\s+|de\s+)?(?:vo|vmbo|havo|vwo|gymnasium)\b)\w"
    r"|\b(?:numerus\s+fixus|associate\s+degree)\b",
    re.IGNORECASE,
)

HO_MBO_CONTEXT = re.compile(
    r"\b(?:\w*universiteit\w*|\w*hogeschool\w*|university|roc|mbo|hbo|wo|ho|\w*student\w*|eerstejaars)\b",
    re.IGNORECASE,
)


def vervolgcontext(tekst: str) -> bool:
    """Noemt de tekst het ho, het mbo, studenten, eerstejaars, doorstroom uit het vo of de toelating tot een
    ho-opleiding? Dan is een po/so/vo-woord vo-context of vooropleiding, geen po/so/vo-vraag. Eén regel voor de vaste
    scope-uitleg (agent/po_vraag.py) en de zoekpoort (tools/catalog.py), alleen woorden, zonder register."""
    toelating = TOELATING_HO.search(tekst) and not _VO_DOEL.search(tekst)
    return opent_vo_context(tekst) or bool(HO_MBO_CONTEXT.search(tekst) or toelating)


# De vraag van de gebruiker in deze beurt; taken en threads van de beurt erven hem (asyncio.to_thread).
_beurtvraag: ContextVar[str | None] = ContextVar("beurtvraag", default=None)


def noemt_ho(query: str) -> bool:
    """Waar als de vraag een ho-marker noemt (hoofdletterongevoelig)."""
    tekst = query.lower()
    return bool(_KORTE_MARKER.search(tekst) or _HOGER_ONDERWIJS.search(tekst) or any(term in tekst for term in _LANG))


def noemt_vo_doorstroom(query: str) -> bool:
    """Waar als de vraag gaat over doorstroom uit het vo naar vervolgonderwijs zonder het ho te noemen (#877).

    Een vo-niveau met het mbo, een doorstroomwoord ("van het vmbo naar het mbo", "havisten na hun diploma") of de
    instroom in vervolgonderwijs ("potentiële eerstejaars in havo 4", #1039),
    of voortijdig schoolverlaters die terugkeren in het onderwijs. Noemt de vraag het po of (v)so, dan niet; een
    doorstroomwoord met een vo-doel ("van het vmbo naar de havo") is doorstroom binnen het vo, en ook niet.
    """
    if _PO_SO.search(query):
        return False
    doorstroom = _DOORSTROOM.search(query) and not _VO_DOEL.search(query)
    instroom = _HO_INSTROOM.search(query) and not (_VO_INSTROOM.search(query) and not _TOEKOMSTIG_RE.search(query))
    vo_vervolg = _VO_NIVEAU.search(query) and (_MBO.search(query) or doorstroom or instroom)
    return bool(vo_vervolg or (_VSV.search(query) and _TERUGKEER.search(query)))


def opent_vo_context(query: str) -> bool:
    """Gaat de vraag over vervolgonderwijs: het ho, of doorstroom uit het vo (#877)? Dan mag de vo-context mee."""
    return noemt_ho(query) or noemt_vo_doorstroom(query)


@contextlib.contextmanager
def beurtvraag(vraag: str) -> Generator[None, None, None]:
    """Binnen dit blok beslist de zoekpoort op `vraag`, de vraag van de gebruiker (#597)."""
    token = _beurtvraag.set(vraag)
    try:
        yield
    finally:
        _beurtvraag.reset(token)


def vo_deel_poort() -> bool:
    """Laadt een bron over meer onderwijssoorten deze beurt ook haar vo-deel (#879, #880)? Alleen als de vraag van de
    gebruiker de vo-context opent én zelf een vo-niveau of voortijdig schoolverlaters noemt, zonder po of (v)so.
    Buiten een beurt (MCP, evals) niet: daar is geen vraag, en een herlaadrecept zegt het zelf."""
    vraag = _beurtvraag.get()
    if vraag is None or _PO_SO.search(vraag):
        return False
    return opent_vo_context(vraag) and bool(_VO_NIVEAU.search(vraag) or _VSV.search(vraag))


def beurt_over_vervolgonderwijs() -> bool:
    """Gaat de vraag van de gebruiker in deze beurt over vervolgonderwijs (`vervolgcontext`)? Buiten een beurt niet: daar
    beslist alleen de zoekterm."""
    vraag = _beurtvraag.get()
    return vraag is not None and vervolgcontext(vraag)


def vo_context_poort(zoekterm: str) -> bool:
    """Gaat de zoekpoort voor vo-context open (#557, #877)? Op de vraag van de gebruiker als er een beurt loopt,
    anders op de zoekterm (#597)."""
    vraag = _beurtvraag.get()
    return opent_vo_context(zoekterm if vraag is None else vraag)


# Woorden waarmee een vraag over zorg en welzijn gaat (#1675): de zoekpoort van de AZW-tabellen van CBS DataDerden. Die
# tellen alleen opleidingen in zorg en welzijn; zonder zo'n woord gaven ze bij "gediplomeerde mbo-studenten" of
# "inschrijvingen in het hbo" een deeltelling boven de tabel over het hele mbo of hbo.
_ZORG = re.compile(
    r"\b(?:\w*zorg\w*|welzijn\w*|azw|verpleeg\w*|verzorg\w*|ziekenh\w*|kinderopvang\w*|ggz|geneeskund\w*"
    r"|gezondheid\w*|\w*(?:artsen|dokters|apothekers|tandarts)assistent\w*|sociaal\s+werk\w*|social\s+work"
    r"|pedagogisch\w*|fysiotherap\w*|verloskund\w*|ergotherap\w*|logopedi\w*|huisarts\w*|regioplus)\b",
    re.IGNORECASE,
)


def noemt_zorg(tekst: str) -> bool:
    """Noemt de tekst zorg en welzijn, een zorgopleiding of een zorgbranche?"""
    return bool(_ZORG.search(tekst or ""))


def azw_poort(zoekterm: str) -> bool:
    """Gaat de zoekpoort voor de AZW-tabellen open (#1675)? Als de zoekterm of, in een beurt, de vraag van de gebruiker
    over zorg en welzijn gaat. Een direct dataset-ID laadt zonder poort."""
    vraag = _beurtvraag.get()
    return noemt_zorg(zoekterm) or (vraag is not None and noemt_zorg(vraag))


# Woorden waarmee een vraag naar een verwachting vraagt (#1678): de zoekpoort van de studentenprognoses ho. Zonder zo'n
# woord stond dat bestand boven de tellingen bij "studenten hoger onderwijs per woongemeente" of "inschrijvingen in het
# hbo": het noemt studenten, hoger onderwijs, hbo en wo net zo vaak.
_PROGNOSE = re.compile(r"\b(?:\w*prognos\w*|verwacht\w*|\w*raming\w*|toekomst\w*|voorspel\w*)", re.IGNORECASE)


def noemt_prognose(tekst: str) -> bool:
    """Vraagt de tekst naar een prognose, verwachting, raming of de toekomst?"""
    return bool(_PROGNOSE.search(tekst or ""))


def prognosepoort(zoekterm: str) -> bool:
    """Gaat de zoekpoort voor de studentenprognoses ho open (#1678)? Als de zoekterm of, in een beurt, de vraag van de
    gebruiker naar een prognose of verwachting vraagt. Een direct dataset-ID laadt zonder poort."""
    vraag = _beurtvraag.get()
    return noemt_prognose(zoekterm) or (vraag is not None and noemt_prognose(vraag))


def noemt_alleen_mbo(tekst: str) -> bool:
    """Noemt de tekst het mbo of een roc, en het hoger onderwijs niet (#1678)?"""
    return bool(_MBO.search(tekst or "")) and not noemt_ho(tekst or "")


def mbo_poort(zoekterm: str) -> bool:
    """Gaat de zoekvraag alleen over het mbo (#1678)? Dan blijft een bestand dat alleen hbo en wo dekt (de
    studentenprognoses ho) uit de treffers: "prognose mbo" kreeg het anders als tweede, na de mbo-prognoses. Op de
    zoekterm, en in een beurt ook op de vraag van de gebruiker."""
    vraag = _beurtvraag.get()
    return noemt_alleen_mbo(zoekterm) or (vraag is not None and noemt_alleen_mbo(vraag))
