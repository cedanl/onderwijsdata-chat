"""Het verduidelijkingsformulier van het model (#1317): de halt-tool `formulier_voorleggen`, met toetsing in code.

Het formulier uit code (agent/vaste_vragen.py) dekt de vaste telvragen. Een vage vraag die code niet herkent, bakent
het model af met `formulier_voorleggen`: het levert een lijst vragen in het formaat van het formulier
(agent/formulier.py), en code toetst die streng:

- 1 tot `formulier.MAX_VRAGEN` vragen, elk met een niet-lege vraagtekst en 2 tot `MAX_OPTIES` opties met een niet-leeg,
  uniek label, waarvan precies één `aanbevolen`;
- geen optie "Anders": dat vrije antwoord voegt code toe (het formulier biedt het altijd). Een modeloptie die alleen
  "Anders" is, keurt code af, zodat het formulier er nooit twee heeft;
- geen optie die vrije invoer vraagt ("noem de naam in het vrije antwoord", "typ de studie bij je antwoord", #1501;
  "je noemt daarna de instelling", "noem de instelling in 'Anders'", #1596): alleen "Anders" heeft een tekstveld, dus
  zo'n optie geeft zonder dat veld geen antwoord;
- geen optie voor één instelling ("Vsv van één instelling", "Een specifieke instelling", #1596) als de vraag en het
  profiel geen instelling vastleggen en geen vraag van het formulier naar de instelling vraagt: die keuze eindigt
  anders met een wedervraag welke instelling. "Per instelling" of "Alle instellingen naast elkaar" telt een lijst en
  mag;
- geen vraag naar een dimensie die de vraag of het profiel van de gebruiker al vastlegt (de sector, de instelling, het
  schooljaar), of in een gesprek het vorige antwoord met data (agent/gespreksafbakening.py, #1353). Bewust smal (`_DIMENSIES`): alleen een duidelijke treffer keurt af, want een te strenge toets laat het
  model nooit een formulier tonen;
- geen periode-optie die langer is dan de bron geeft (#1352): "Laatste 10 schooljaren" bij een bron met vijf jaar keurt
  af, met het maximum in de melding. Het maximum is het grootste aantal schooljaren van de data die deze beurt laadde
  (`beschikbare_jaren`, zoals `beschikbare_schooljaren` in het toolresultaat); zonder geladen data toetst code dit niet;
- een vraag die maar bij één sector hoort, staat alleen in beeld na die keuze (#1571): zegt ze in tekst, kop of opties
  "alleen mbo", "(bij mbo)" of "alleen voor het hbo", en staat er in het formulier een sectorvraag, dan moet ze
  `alleen_bij` hebben op die sectorvraag met de optie van die sector. Zonder keurt code af: anders stond de mbo-vraag
  ook in beeld als de gebruiker hbo of wo koos. Staat er geen sectorvraag in het formulier, dan mag de vraag alleen als
  de vraag of het profiel de sector vastlegt (`vast`); anders keurt code ook af. Een vraag die twee sectoren noemt
  ("alleen hbo en wo") telt niet: `alleen_bij` noemt één optie. `alleen_bij` noemt een eerdere vraag van het formulier
  (haar nummer) en een van haar opties, één niveau diep, zoals in het formulier uit code.

Afgekeurd: geen formulier, het model krijgt de melding als toolresultaat en de beurt gaat door. Goedgekeurd: de beurt
eindigt zoals bij een formulier uit code, zonder `vast` (agent/run.py, `_handle_modelformulier`). Het formulier komt er
alleen als code zelf geen formulier gaf: na een formulier voor de vraag (`formulier.MAX_RONDES`) staat de tool niet meer
in de toolset en keurt code een aanroep af.
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

from tools import instelling, store
from tools.schemas import TOOL_FORMULIER_VOORLEGGEN

from . import formulier
from .aanspreekvorm import je_vorm
from .loop import ToolCall
from .session_data import gebruikersvragen
from .telprofielen import bepaald
from .telprofielen.motor import Context

if TYPE_CHECKING:
    from .gespreksafbakening import Gespreksafbakening

logger = logging.getLogger(__name__)

TOOL_FORMULIER = TOOL_FORMULIER_VOORLEGGEN

MIN_OPTIES = 2
MAX_OPTIES = 4
# Een vraag en een optie zijn kort: een formulier is geen tekst.
MAX_VRAAG = 300
MAX_LABEL = 120
MAX_BESCHRIJVING = 200
# De korte naam van een vraag in het ingeklapte formulier en in het antwoord ("Kop: keuze").
MAX_KOP = 40

# Het toolresultaat in het gesprek zolang het formulier open staat.
OPEN_MELDING = "Formulier voorgelegd aan de gebruiker; de beurt wacht op de antwoorden."

SCHEMA = {
    "type": "function",
    "function": {
        "name": TOOL_FORMULIER,
        "description": (
            "Leg de gebruiker één formulier voor met gesloten scopevragen. Gebruik deze tool alleen als de vraag "
            "zonder die keuzes niet goed te beantwoorden is en de app voor deze vraag nog geen formulier gaf: geen "
            "formulier van de app zelf en geen eerder formulier van jou. Een heldere vraag krijgt direct een "
            "antwoord. Zet alle open keuzes in dit ene formulier, hoogstens 4 vragen. Per vraag 2 tot 4 opties, "
            "waarvan precies één met aanbevolen: true (de beste default). Geef geen optie 'Anders': de app zet zelf "
            "bij elke vraag een optie 'Anders' met een tekstveld; alleen bij 'Anders' kan de gebruiker vrij typen. "
            "Een optie vraagt dus geen vrije invoer (niet 'noem de naam in het vrije antwoord'): elke optie geeft "
            "zonder extra invoer een antwoord. Een optie voor één instelling ('Vsv van één instelling') kan alleen "
            "als de vraag of het profiel de instelling noemt; anders noemt de gebruiker de instelling bij 'Anders'. "
            "Vraag niet naar wat de vraag of het profiel van de gebruiker al "
            "vastlegt (de sector, de instelling, het schooljaar). Hoort een vraag maar bij één sector ('alleen mbo'), "
            "geef haar dan `alleen_bij` op de sectorvraag met die optie; legt de vraag of het profiel de sector niet "
            "vast, zet dan een sectorvraag ervoor. Roep de tool direct aan, zonder tekst vooraf. Na "
            "deze tool is de beurt klaar; de app toont het formulier. Een vraag krijgt hoogstens één formulier: "
            "daarna ga je door met aannames, die je onder 'Uitgangspunt' noemt."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "vragen": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": formulier.MAX_VRAGEN,
                    "items": {
                        "type": "object",
                        "properties": {
                            "vraag": {"type": "string", "description": "Eén concrete, gesloten vraag."},
                            "kop": {
                                "type": "string",
                                "description": "De korte naam van de vraag, een tot drie woorden, bijv. 'Schooljaar'.",
                            },
                            "meerdere": {
                                "type": "boolean",
                                "description": "True als de gebruiker meer dan één optie mag kiezen.",
                            },
                            "alleen_bij": {
                                "type": "object",
                                "description": (
                                    "Alleen voor een vraag die maar bij één keuze op een eerdere vraag hoort (een vraag "
                                    "'alleen voor het mbo' na de sectorvraag): de app toont haar pas na die keuze."
                                ),
                                "properties": {
                                    "vraag": {
                                        "type": "integer",
                                        "description": "Het nummer van de eerdere vraag in dit formulier (1 is de eerste).",
                                    },
                                    "optie": {"type": "string", "description": "Het label van die optie, letterlijk."},
                                },
                                "required": ["vraag", "optie"],
                            },
                            "opties": {
                                "type": "array",
                                "minItems": MIN_OPTIES,
                                "maxItems": MAX_OPTIES,
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "label": {"type": "string", "description": "Korte antwoordtekst."},
                                        "beschrijving": {
                                            "type": "string",
                                            "description": "Optioneel: één zin over het verschil met de andere opties.",
                                        },
                                        "aanbevolen": {
                                            "type": "boolean",
                                            "description": "True voor precies één optie per vraag.",
                                        },
                                    },
                                    "required": ["label", "aanbevolen"],
                                },
                            },
                        },
                        "required": ["vraag", "opties"],
                    },
                    "description": "De vragen, in de volgorde van belang.",
                },
            },
            "required": ["vragen"],
        },
    },
}


# ── Wat de vraag of het profiel al vastlegt ───────────────────────────────────

# Een sectoroptie bestaat alleen uit deze woorden ("Mbo", "Hbo en wo samen", "Hoger onderwijs (hbo en wo)").
_SECTORWOORDEN = frozenset(
    {"mbo", "hbo", "wo", "ho", "hoger", "middelbaar", "beroepsonderwijs", "wetenschappelijk", "onderwijs"}
    | {"en", "of", "samen", "alle", "beide", "sectoren", "het"}
)
_SECTORKERN = frozenset({"mbo", "hbo", "wo", "ho", "hoger", "middelbaar", "wetenschappelijk", "sectoren"})
_VRAAGT_SECTOR = re.compile(r"\b(?:sector(?:en)?|onderwijssoort\w*|onderwijstype\w*|soort onderwijs)\b", re.IGNORECASE)
# "Welke instelling", enkelvoud: "per instelling of landelijk" vraagt naar de indeling, niet naar de instelling.
_VRAAGT_INSTELLING = re.compile(
    r"\bwelke\s+(?:onderwijs)?(?:instelling|universiteit|hogeschool|roc|mbo-school|school)\b(?!en)", re.IGNORECASE
)
_JAARTAL = r"(?<!\d)(?:19|20)\d{2}(?!\d)"
_VRAAGT_PERIODE = re.compile(
    r"\b(?:school|studie|college|peil)jaar\b|\bwelk(?:e)?\s+(?:jaar|jaren|periode)\b", re.IGNORECASE
)
# Een optie die een schooljaar is: "2023/24", "2024", "Schooljaar 2022-2023".
_JAAROPTIE = re.compile(
    rf"^\s*(?:(?:school|studie|college)jaar\s+)?{_JAARTAL}(?:\s*[/-]\s*\d{{2,4}})?\b", re.IGNORECASE
)
# Een periode die de vraag zelf noemt: een jaartal of schooljaar, of dit/vorig/afgelopen jaar. Smaller dan
# `bepaald.periode`: "trend" of "sinds" legt niet vast welke jaren.
_PERIODE_IN_VRAAG = re.compile(
    rf"{_JAARTAL}|\b(?:dit|vorig|volgend|huidige?|afgelopen)\s+(?:school|studie|college)?jaar\b"
    r"|\b(?:laatste|afgelopen)\s+(?:\w+\s+)?jaar\b",
    re.IGNORECASE,
)

# Een periode-optie met een aantal jaren: "Laatste 5 jaar als trend", "Afgelopen tien schooljaren", "Alle 12 jaren".
_GETALWOORDEN = {
    "twee": 2,
    "drie": 3,
    "vier": 4,
    "vijf": 5,
    "zes": 6,
    "zeven": 7,
    "acht": 8,
    "negen": 9,
    "tien": 10,
    "elf": 11,
    "twaalf": 12,
    "vijftien": 15,
    "twintig": 20,
}
_JAREN_IN_OPTIE = re.compile(
    rf"\b(?:laatste|afgelopen|alle)\s+(\d+|{'|'.join(_GETALWOORDEN)})\s+"
    r"(?:(?:school|studie|college|kalender)?jaren|jaar)\b",
    re.IGNORECASE,
)

# De dimensies die de toets kent, met hoe ze in de melding heten.
_DIMENSIES = {
    "sector": "de sector (mbo, hbo of wo)",
    "instelling": "de instelling",
    "periode": "het schooljaar of de periode",
}


def vastgelegd(vraag: str, settings: dict | None, vorige: Gespreksafbakening | None = None) -> frozenset[str]:
    """De dimensies die de vraag of het profiel van de gebruiker al vastlegt: een deel van `_DIMENSIES`.

    De sector zoals de telprofielen hem lezen (`bepaald.sector`: de vraag, een genoemde instelling of het profiel), de
    instelling als de vraag er een uit het register noemt of het profiel er een heeft, het schooljaar als de vraag een
    jaar noemt. In een gesprek ook wat het vorige antwoord met data vastlegde (`vorige`, #1353): zijn onderwijs, zijn
    instelling en zijn schooljaren of gekozen periode. Het register laadt over het netwerk: roep dit niet op de event
    loop aan."""
    settings = settings or {}
    uit: set[str] = set()
    for tekst in [vraag, *([vorige.tekst] if vorige else [])]:
        if bepaald.sector(Context(tekst, settings)) is not None:
            uit.add("sector")
        if instelling.genoemde_namen(tekst) or str(settings.get("instelling") or "").strip():
            uit.add("instelling")
        if _PERIODE_IN_VRAAG.search(tekst):
            uit.add("periode")
    if vorige and vorige.instellingen:
        uit.add("instelling")
    return frozenset(uit)


def _woorden(label: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", re.sub(r"\(([^)]*)\)", r" \1 ", label.lower()))


def _is_sectoroptie(label: str) -> bool:
    woorden = _woorden(label)
    return bool(woorden) and set(woorden) <= _SECTORWOORDEN and bool(set(woorden) & _SECTORKERN)


def _is_instellingsoptie(label: str) -> bool:
    return bool(instelling.genoemde_namen(label))


def dimensies(vraag: dict) -> set[str]:
    """De dimensies waar een (geldige) modelvraag duidelijk naar vraagt: uit de vraagtekst, of uit minstens twee opties
    die zelf een sector, een instelling uit het register of een schooljaar zijn."""
    tekst = vraag["vraag"]
    labels = [o["label"] for o in vraag["opties"]]
    uit: set[str] = set()
    if _VRAAGT_SECTOR.search(tekst) or sum(map(_is_sectoroptie, labels)) >= 2:
        uit.add("sector")
    if _VRAAGT_INSTELLING.search(tekst) or sum(map(_is_instellingsoptie, labels)) >= 2:
        uit.add("instelling")
    if _VRAAGT_PERIODE.search(tekst) or sum(bool(_JAAROPTIE.search(label)) for label in labels) >= 2:
        uit.add("periode")
    return uit


# ── De toets ──────────────────────────────────────────────────────────────────

# Een optie die alleen "Anders" is ("Anders", "Iets anders", "Anders, namelijk…"): dat voegt code toe.
_ANDERS = re.compile(r"^\W*(?:iets\s+)?anders\W*(?:namelijk\W*)?$", re.IGNORECASE)
# Een optie die vrije invoer vraagt (#1501): het formulier heeft alleen bij "Anders" een tekstveld, dus de gebruiker kan
# "noem de naam in het vrije antwoord" niet doen. Smal: een vraag om te noemen, typen, invullen of opgeven, met waar
# ("in het vrije antwoord", "bij je antwoord", "in het tekstveld", "zelf"). "Kies Anders als …", "Kies Anders voor
# een vrij antwoord" of "de naam zoals de bron hem noemt" vraagt niets in te voeren en mag.
_VRIJE_INVOER = re.compile(
    r"\b(?:in|bij|via|met)\s+(?:het|een|je|jouw|uw)\s+(?:vrije?\s+(?:antwoord|invoer|tekst)|tekstveld)\b"
    r"|\b(?:noem|typ|tik|vul|geef|schrijf)(?:en)?\b[^.;:]{0,40}?\b(?:in|bij|op)\s+(?:het|je|uw|jouw)\s+"
    r"(?:antwoord|reactie)\b"
    r"|\b(?:vul|typ|tik|geef|noem)\b[^.;:]{0,30}?\bzelf\b"
    r"|\bzelf\s+(?:in\s*vullen|invullen|in\s+te\s+vullen|typen|noemen|opgeven)\b"
    # #1596: "je noemt daarna de instelling", "daarna typ je …", "noem de instelling in 'Anders'" of "via Anders".
    r"|\b(?:noem|typ|tik|vul|schrijf)(?:t|en)?\s+(?:je\s+|u\s+)?daarna\b"
    r"|\bdaarna\s+(?:noem|typ|tik|vul|schrijf)(?:t|en)?\s+(?:je|u)\b"
    r"|\b(?:noem|typ|tik|vul|geef|schrijf)\w*\b[^.;:]{0,40}?\b(?:in|bij|via|onder)\s+['\"‘’“”]?anders\b",
    re.IGNORECASE,
)
# Een optie voor één instelling (#1596): "Vsv van één instelling", "Eén instelling", "Een specifieke instelling", "Uitval
# van een instelling". Smal: alleen het woord instelling, en niet "per instelling" of "alle instellingen", want die tellen
# een lijst en vragen niets.
_EEN_INSTELLING = re.compile(
    r"\b(?:[eé]én|1)\s+(?:specifieke\s+|bepaalde\s+|enkele\s+)?(?:onderwijs)?instelling\b"
    r"|\been\s+(?:specifieke|bepaalde|enkele)\s+(?:onderwijs)?instelling\b"
    r"|\b(?:van|voor|bij|binnen)\s+een\s+(?:onderwijs)?instelling\b",
    re.IGNORECASE,
)
# Een label "Een instelling" is een keuze; een beschrijving die zo begint ("Een instelling heeft vaak …") legt iets uit.
_LABEL_EEN_INSTELLING = re.compile(r"^\s*een\s+(?:onderwijs)?instelling\b", re.IGNORECASE)


# Een vraag die zegt dat ze maar bij één sector hoort (#1571): "(alleen mbo)", "(bij mbo)", "alleen voor het hbo",
# "Definitie bij mbo". De drie formuleringen uit de meting van #1331 staan in tests/test_modelformulier.py. Smal: alleen
# alleen/enkel/uitsluitend of "bij" direct voor de sector, niet "bij mbo-instellingen" of "per mbo-instelling", en niet
# een tweede sector erachter ("alleen hbo en wo", "bij hbo/wo"): `alleen_bij` noemt één optie, dus zo'n vraag bindt het
# niet aan één sector.
_EEN_SECTOR = r"(mbo|hbo|wo)(?![\w-])(?!\s*(?:[,/&]|en\b|of\b)\s*(?:het\s+)?(?:mbo|hbo|wo)\b)"
_ALLEEN_SECTOR = re.compile(
    rf"\b(?:alleen|enkel|uitsluitend)\s+(?:(?:voor|bij|in|het)\s+){{0,2}}{_EEN_SECTOR}|\bbij\s+(?:het\s+)?{_EEN_SECTOR}",
    re.IGNORECASE,
)


def alleen_sector(vraag: dict) -> str | None:
    """De sector (mbo, hbo of wo) waarbij deze modelvraag volgens haar tekst, kop of opties alleen hoort; None als ze
    dat niet zegt."""
    teksten = [vraag["vraag"], vraag.get("kop") or ""]
    teksten += [t for o in vraag["opties"] for t in (o["label"], o.get("beschrijving") or "")]
    for tekst in teksten:
        if m := _ALLEEN_SECTOR.search(tekst):
            return next(g for g in m.groups() if g).lower()
    return None


def _tekst(waarde: object, maximum: int) -> str | None:
    """Een niet-lege tekst van hoogstens `maximum` tekens, met enkele spaties; anders None."""
    if not isinstance(waarde, str):
        return None
    schoon = " ".join(waarde.split())
    return schoon if schoon and len(schoon) <= maximum else None


def _optie(ruw: object, nr: int) -> dict | str:
    if not isinstance(ruw, dict):
        return f"vraag {nr}: elke optie is een object met een `label`"
    label = _tekst(ruw.get("label"), MAX_LABEL)
    if label is None:
        return f"vraag {nr}: elke optie heeft een niet-leeg `label` van hoogstens {MAX_LABEL} tekens"
    if _ANDERS.match(label):
        return f"vraag {nr}: geef geen optie '{label}'; de app zet zelf een vrij antwoord bij 'Anders'"
    uit: dict = {"label": label}
    if (beschrijving := _tekst(ruw.get("beschrijving"), MAX_BESCHRIJVING)) is not None:
        uit["beschrijving"] = beschrijving
    if any(_VRIJE_INVOER.search(t) for t in (label, beschrijving or "")):
        return (
            f"vraag {nr}: de optie '{label}' vraagt vrije invoer, maar het formulier heeft alleen bij 'Anders' een "
            "tekstveld; geef opties die zonder extra invoer een antwoord geven, of laat de gebruiker het via 'Anders' "
            "noemen"
        )
    if ruw.get("aanbevolen") is True:
        uit["aanbevolen"] = True
    return uit


def _vraag(ruw: object, nr: int) -> dict | str:
    """Eén modelvraag als {vraag, opties, kop, meerdere}, of de melding waarom ze niet in het formulier kan."""
    if not isinstance(ruw, dict):
        return f"vraag {nr} is geen object met `vraag` en `opties`"
    tekst = _tekst(ruw.get("vraag"), MAX_VRAAG)
    if tekst is None:
        return f"vraag {nr} heeft geen niet-lege `vraag` van hoogstens {MAX_VRAAG} tekens"
    opties = ruw.get("opties")
    if not isinstance(opties, list) or not MIN_OPTIES <= len(opties) <= MAX_OPTIES:
        aantal = len(opties) if isinstance(opties, list) else 0
        return (
            f"vraag {nr} heeft {aantal} {'optie' if aantal == 1 else 'opties'}; geef er {MIN_OPTIES} tot {MAX_OPTIES}"
        )
    schoon = []
    for o in opties:
        optie = _optie(o, nr)
        if isinstance(optie, str):
            return optie
        schoon.append(optie)
    if len({o["label"].lower() for o in schoon}) != len(schoon):
        return f"vraag {nr} heeft twee opties met hetzelfde label"
    aanbevolen = sum(1 for o in schoon if o.get("aanbevolen"))
    if aanbevolen != 1:
        return f"vraag {nr} heeft {aanbevolen} aanbevolen opties; markeer er precies één met `aanbevolen: true`"
    kop = _tekst(ruw.get("kop"), MAX_KOP)
    return {
        "vraag": tekst,
        "opties": schoon,
        "kop": kop,
        "meerdere": ruw.get("meerdere") is True,
        "alleen_bij": ruw.get("alleen_bij"),
    }


def _alleen_bij(vraag: dict, nr: int, eerder: list[dict]) -> dict | str | None:
    """`alleen_bij` van een modelvraag als {vraag: nummer, optie: label}, None zonder, of de melding als het niet klopt:
    een eerdere vraag van dit formulier zonder eigen `alleen_bij` (één niveau), en een van haar opties."""
    ruw = vraag["alleen_bij"]
    if ruw is None:
        return None
    ouder = ruw.get("vraag") if isinstance(ruw, dict) else None
    if not isinstance(ouder, int) or isinstance(ouder, bool) or not 1 <= ouder < nr:
        return f"vraag {nr}: `alleen_bij.vraag` is het nummer van een eerdere vraag in dit formulier (1 tot {nr})"
    bron = eerder[ouder - 1]
    if bron["alleen_bij"] is not None:
        return f"vraag {nr}: `alleen_bij` verwijst naar vraag {ouder}, die zelf `alleen_bij` heeft; één niveau kan"
    gezocht = str(ruw.get("optie") or "").strip().lower()
    label = next((o["label"] for o in bron["opties"] if o["label"].lower() == gezocht), None)
    if label is None:
        return f"vraag {nr}: `alleen_bij.optie` is niet een van de opties van vraag {ouder}"
    return {"vraag": ouder, "optie": label}


def _sectorvraag_zonder_voorwaarde(vraag: dict, nr: int, alle: list[dict], sector_vast: bool) -> str | None:
    """De melding als een vraag die maar bij één sector hoort in beeld staat bij een andere sector (#1571): zonder
    passende `alleen_bij` naast een sectorvraag, of zonder sectorvraag terwijl de vraag en het profiel de sector niet
    vastleggen (`sector_vast`). Legt de vraag of het profiel de sector vast, dan is er zonder sectorvraag niets te
    verbergen."""
    sector = alleen_sector(vraag)
    if sector is None or "sector" in dimensies(vraag):
        return None
    sectorvragen = [i for i, v in enumerate(alle, start=1) if i != nr and "sector" in dimensies(v)]
    if not sectorvragen:
        if sector_vast:
            return None
        return (
            f"vraag {nr} geldt alleen voor het {sector}, maar de vraag en het profiel leggen de sector niet vast en het "
            f"formulier vraagt er niet naar, dus staat ze ook in beeld voor wie een andere sector bedoelt; zet een "
            f"sectorvraag ervoor en geef vraag {nr} `alleen_bij` met die vraag en de optie voor het {sector}, of laat de "
            "vraag weg"
        )
    bij = vraag["alleen_bij"]
    if bij is not None and bij["vraag"] in sectorvragen and sector in _woorden(bij["optie"]):
        return None
    s = sectorvragen[0]
    return (
        f"vraag {nr} geldt alleen voor het {sector}, maar staat zonder passende `alleen_bij` ook in beeld als de "
        f"gebruiker op vraag {s} een andere sector kiest; geef vraag {nr} `alleen_bij` met vraag {s} en de optie voor "
        f"het {sector} (de sectorvraag staat ervoor), of laat de vraag weg"
    )


def _optie_voor_een_instelling(vraag: dict, nr: int) -> str | None:
    """De melding als een optie één instelling vraagt die nergens vastligt (#1596); de aanroeper weet dat de vraag, het
    profiel en de andere vragen van het formulier geen instelling geven."""
    for optie in vraag["opties"]:
        label = optie["label"]
        if _LABEL_EEN_INSTELLING.match(label) or any(
            _EEN_INSTELLING.search(t) for t in (label, optie.get("beschrijving") or "")
        ):
            return (
                f"vraag {nr}: de optie '{optie['label']}' gaat over één instelling, maar de vraag en het profiel noemen "
                "geen instelling en het formulier vraagt er niet naar, dus volgt op die keuze een wedervraag; laat de "
                "gebruiker de instelling via 'Anders' noemen, of geef opties die zonder instelling een antwoord geven"
            )
    return None


def _jaren_in_optie(label: str) -> int | None:
    """Het aantal jaren dat een periode-optie vraagt ("Laatste 10 schooljaren" → 10); None als ze er geen noemt."""
    if not (m := _JAREN_IN_OPTIE.search(label)):
        return None
    getal = m.group(1).lower()
    return int(getal) if getal.isdigit() else _GETALWOORDEN[getal]


def _te_lange_periode(vraag: dict, nr: int, max_jaren: int) -> str | None:
    """De melding als een optie meer jaren vraagt dan de bron geeft (#1352); None als elke optie past."""
    for optie in vraag["opties"]:
        jaren = _jaren_in_optie(optie["label"])
        if jaren is not None and jaren > max_jaren:
            return (
                f"vraag {nr}: de optie '{optie['label']}' vraagt {jaren} jaar, maar de bron geeft er hoogstens "
                f"{max_jaren} (beschikbare_schooljaren); bied geen langere periode aan dan {max_jaren} jaar"
            )
    return None


def beschikbare_jaren(session: dict) -> int | None:
    """Het grootste aantal schooljaren van de data die bij de huidige vraag geladen is; None zonder zulke data.

    Uit de store (`KeyMeta.schooljaren`, dezelfde jaren als `beschikbare_schooljaren` in het toolresultaat), alleen voor
    de keys die bij deze vraag ontstonden (`data_vraag`)."""
    nummer = len(gebruikersvragen(session))
    keys = [k for k, n in (session.get("data_vraag") or {}).items() if n == nummer]
    aantallen = [len(m.schooljaren) for k in keys if (m := store.meta(k)) is not None and m.schooljaren]
    return max(aantallen) if aantallen else None


def toets(
    args: dict | None,
    vast: frozenset[str] = frozenset(),
    max_jaren: int | None = None,
    *,
    sector_vast: bool | None = None,
) -> list[dict] | str:
    """De vragen van een `formulier_voorleggen`-aanroep, of de melding voor het model als het geen formulier wordt.

    `vast`: de dimensies die de vraag of het profiel al vastlegt (`vastgelegd`); een modelvraag ernaar keurt af, en zonder
    "instelling" erin ook een optie voor één instelling, tenzij een vraag van het formulier naar de instelling vraagt
    (#1596).
    `max_jaren`: hoeveel schooljaren de bron geeft (`beschikbare_jaren`); een optie met meer jaren keurt af (#1352).
    `sector_vast`: of de sector vastligt, voor een vraag die maar bij één sector hoort en geen sectorvraag naast zich
    heeft; zonder: "sector" in `vast`."""
    if sector_vast is None:
        sector_vast = "sector" in vast
    ruw = args.get("vragen") if isinstance(args, dict) else None
    if not isinstance(ruw, list):
        return "`vragen` ontbreekt of is geen lijst"
    if not 1 <= len(ruw) <= formulier.MAX_VRAGEN:
        return f"het formulier heeft {len(ruw)} vragen; geef er 1 tot {formulier.MAX_VRAGEN}"
    uit: list[dict] = []
    gevraagd: set[str] = set()
    for nr, item in enumerate(ruw, start=1):
        vraag = _vraag(item, nr)
        if isinstance(vraag, str):
            return vraag
        dims = dimensies(vraag)
        gevraagd |= dims
        if dubbel := sorted(dims & vast):
            namen = " en ".join(_DIMENSIES[d] for d in dubbel)
            return f"vraag {nr} vraagt naar {namen}, maar de vraag of het profiel van de gebruiker legt dat al vast"
        if max_jaren is not None and (te_lang := _te_lange_periode(vraag, nr, max_jaren)):
            return te_lang
        bij = _alleen_bij(vraag, nr, uit)
        if isinstance(bij, str):
            return bij
        uit.append({**vraag, "alleen_bij": bij})
    if len({v["vraag"].lower() for v in uit}) != len(uit):
        return "twee vragen zijn gelijk"
    for nr, vraag in enumerate(uit, start=1):
        if melding := _sectorvraag_zonder_voorwaarde(vraag, nr, uit, sector_vast):
            return melding
    if "instelling" not in vast | gevraagd:
        for nr, vraag in enumerate(uit, start=1):
            if melding := _optie_voor_een_instelling(vraag, nr):
                return melding
    return uit


def afgekeurd(
    call: ToolCall,
    session: dict,
    vraag: str,
    settings: dict | None,
    *,
    vast: frozenset[str] | None = None,
    max_jaren: int | None = None,
) -> str | None:
    """De melding als deze `formulier_voorleggen` geen formulier wordt; None als de beurt hier stopt voor het formulier.

    Geen formulier na een formulier voor deze vraag (`formulier.MAX_RONDES`), en geen formulier dat de toets niet
    doorstaat. `vast` is `vastgelegd(vraag, settings)` als de aanroeper het al heeft (buiten de event loop berekend);
    `max_jaren` is `beschikbare_jaren(session)` (#1352)."""
    if session.get("clarify_rondes", 0) >= formulier.MAX_RONDES:
        logger.info("MODELFORMULIER afgekeurd  er was al een formulier")
        return (
            f"Fout: `{TOOL_FORMULIER}` is er niet meer: deze vraag had al een formulier. Ga door met aannames en "
            "noem ze onder 'Uitgangspunt'."
        )
    uitkomst = toets(call.args, vastgelegd(vraag, settings) if vast is None else vast, max_jaren)
    if isinstance(uitkomst, str):
        logger.info("MODELFORMULIER afgekeurd  %s", uitkomst)
        return f"Fout: `{TOOL_FORMULIER}`: {uitkomst}. Lever opnieuw aan, of ga door zonder formulier."
    return None


# ── Het formulier ─────────────────────────────────────────────────────────────


def _kop(tekst: str) -> str:
    """De korte naam uit de vraagtekst als het model er geen gaf: de vraag zonder vraagteken, ingekort op een woord."""
    kop = tekst.rstrip(" ?")
    if len(kop) <= MAX_KOP:
        return kop
    return kop[:MAX_KOP].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def vragen(args: dict | None) -> list[dict]:
    """De vragen van het formulier, in de vorm van `formulier.vraag` en in de je-vorm; alleen na `afgekeurd(...) is
    None`. De sleutels komen uit code (`v1`..`v4`), niet van het model; `alleen_bij` noemt die sleutel en het label in
    dezelfde je-vorm als de optie zelf."""
    # Wat de vraag of het profiel vastlegt, toetste `afgekeurd` al; hier gaat het om de vorm van de vragen.
    uitkomst = toets(args, sector_vast=True)
    if isinstance(uitkomst, str):
        raise ValueError(uitkomst)
    uit = []
    for nr, v in enumerate(uitkomst, start=1):
        tekst = je_vorm(v["vraag"])
        opties = [{k: je_vorm(w) if k in ("label", "beschrijving") else w for k, w in o.items()} for o in v["opties"]]
        kop = je_vorm(v["kop"]) if v["kop"] else _kop(tekst)
        bij = v["alleen_bij"]
        alleen_bij = {"vraag": f"v{bij['vraag']}", "optie": je_vorm(bij["optie"])} if bij else None
        uit.append(formulier.vraag(f"v{nr}", tekst, opties, kop=kop, meerdere=v["meerdere"], alleen_bij=alleen_bij))
    return uit
