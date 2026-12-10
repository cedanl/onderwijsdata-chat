"""Voorbehouden die bij de kernzin horen, uit code: direct na de eerste zin van een antwoord, in dezelfde alinea, niet
een alinea verderop (#1320, #1536).

Wie alleen de eerste zin leest of kopieert, verloor tot nu toe het voorbehoud dat het model pas verderop noemde. Vier
gevallen uit de audits van 26-11 tot 30-11, elk met een vaste zin uit code, zoals de premisse (#1255) en de terugvalregel
(#1100); het model formuleert het antwoord, de code zet het voorbehoud direct achter de kernzin (#191). De kernzin zelf
blijft voorop: zo staat het eerste antwoordgetal ook op een telefoon in het eerste scherm (#1536, `kernzin_eerst`):

- **UWV, eigen weging (#1293).** "Volgens UWV stonden er 1.108 vacatures in Zorg en welzijn open": dat sectorgetal is
  een weging van de app op UWV Open Match, geen UWV-cijfer. Het toolresultaat heeft het vaste veld `toeschrijving`
  (tools/arbeidsmarkt.py); noemt de eerste zin van het model het niet als berekening, dan volgt de toeschrijving. De antwoordcontrole (`toegeschreven_weging`, agent/controles.py, #1260) markeert "volgens UWV" vóór
  het gewogen getal zonder "berekend" of "indicatief" in dezelfde zin: het model herschrijft eerst zelf.
- **UWV, actuele vraag (#1299).** Een vraag zonder historische aanwijzing (mei 2023, momentopname, Open Match,
  beroepencluster; `is_archiefvraag`) die toch het archief van mei 2023 kreeg: zonder CBS in de tekst noemt het
  antwoord dat er geen actuele UWV-stand is, de actuele CBS-stand als niet-gelijk alternatief, en vraagt welke de
  gebruiker bedoelt.
- **ROA, hbo en wo samen (#1298).** ROA deelt in naar bachelor en master, niet naar hbo en wo. Een ROA-antwoord op een
  hbo- of wo-vraag dat een ho-cijfer noemt (bachelor of master, of een getal uit hun rijen, #1502) krijgt die zin,
  tenzij de eerste zin van het model hem al heeft. Een antwoord over mbo 4 dat het hbo alleen noemt, krijgt hem niet.
- **Correlatie op weinig punten (#1300).** "Bij 12 hogescholen is er geen samenhang" bij r = -0,22 en n = 12: een
  zwakke lineaire samenhang op 12 punten bewijst geen afwezigheid. Noemt het antwoord r en n met n onder de 30, dan
  volgt "In deze selectie is de lineaire samenhang zwak (r = …; n = …)" (of matig of sterk, naar r), en wordt
  "geen samenhang" (of verband, correlatie) in de tekst "een zwakke samenhang".

Bij twijfel geen zin: geen stap van die bron, of het voorbehoud staat al in de eerste zin. Alleen de eerste zin telt
als "al genoemd"; een voorbehoud verderop is precies wat de audits vonden.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Iterable, Iterator, Sequence

from core.errors import log_interne_fout
from tools.arbeidsmarkt import ROA_ID, UWV_ID, roa_blokken

from .telprofielen.vacatures import is_archiefvraag

logger = logging.getLogger(__name__)

Stappen = list[tuple[str, str]]

# --- Hulp: de eerste zin en getallen ---------------------------------------------------------------------------------

# Het einde van een zin: een punt, uitroep- of vraagteken met daarna wit of het einde. "1.108" loopt door.
_ZINSEINDE = re.compile(r"[.!?](?=\s|$)")
# Een getal zoals het in een antwoord staat: 1.108, 1 108, 1108 (geen decimalen: aantallen).
_GETAL = re.compile(r"(?<![\d,])\d{1,3}(?:[.   ]\d{3})+(?![\d,])|(?<![\d.,])\d+(?![\d.,]\d)")


def _json(result: str) -> dict:
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


# Een afkorting met een punt is geen zinseinde: "bijv.", "ca.", en letters met punten als "o.a." of "n.a.b.".
_AFKORTINGEN = frozenset(
    {
        "bijv",
        "bv",
        "ca",
        "incl",
        "excl",
        "resp",
        "nl",
        "zgn",
        "evt",
        "vgl",
        "nr",
        "ong",
        "gem",
        "dhr",
        "mevr",
        "dr",
        "drs",
        "prof",
        "mr",
        "ir",
        "ing",
        "jl",
        "max",
    }
)
# Afkortingen die ook een zin kunnen afsluiten ("… 12,3 mln. Daarna daalde het."): alleen geen zinseinde als er een
# cijfer of een kleine letter op volgt ("1 okt. 2025", "12,3 mln. euro") (#1565).
_AFKORTINGEN_MET_CONTEXT = frozenset(
    {
        "jan",
        "feb",
        "febr",
        "mrt",
        "apr",
        "jun",
        "jul",
        "aug",
        "sep",
        "sept",
        "okt",
        "nov",
        "dec",
        "mln",
        "mld",
        "mrd",
        "blz",
        "art",
        "min",
    }
)
# Minstens twee letters met een punt ertussen ("o.a", "n.a.b"); één losse letter voor een punt ("niveau b.") is een
# zinseinde.
_LETTERS_MET_PUNTEN = re.compile(r"(?:[a-z]\.)+[a-z]")


def _is_afkorting(voor: str, na: str = "") -> bool:
    """Eindigt `voor` (de tekst vóór een punt) op een afkorting? `na` is de tekst na de punt."""
    woord = re.search(r"[^\s(\[\"'«]*$", voor)
    token = woord.group(0).lower() if woord else ""
    if token in _AFKORTINGEN_MET_CONTEXT:
        # De zin loopt door als het volgende woord met een cijfer of een kleine letter begint.
        volgend = na.lstrip()[:1]
        return volgend.isdigit() or volgend.islower()
    return token in _AFKORTINGEN or _LETTERS_MET_PUNTEN.fullmatch(token) is not None


def _zinseinden(regel: str) -> Iterator[re.Match[str]]:
    """De zinseinden in `regel`, zonder de punt achter een afkorting."""
    for einde in _ZINSEINDE.finditer(regel):
        if einde.group(0) != "." or not _is_afkorting(regel[: einde.start()], regel[einde.end() :]):
            yield einde


def eerste_zin(tekst: str) -> str:
    """De eerste zin van de lopende tekst: na koppen, tabelregels en lege regels; leeg zonder tekst."""
    for regel in tekst.strip().splitlines():
        regel = regel.strip()
        if not regel or regel.startswith(("#", "|")):
            continue
        einde = next(_zinseinden(regel), None)
        return regel[: einde.end()] if einde else regel
    return ""


def zinnen(tekst: str) -> list[str]:
    """De zinnen van `tekst`, per regel gesplitst op zinseinden (zonder het leesteken zelf)."""
    uit = []
    for regel in tekst.splitlines():
        begin = 0
        for einde in _zinseinden(regel):
            uit.append(regel[begin : einde.start()])
            begin = einde.end()
        uit.append(regel[begin:])
    return [z.strip() for z in uit if z.strip()]


def getallen(tekst: str) -> set[int]:
    """De hele getallen in `tekst` als int: "1.108" en "1108" zijn hetzelfde getal."""
    return {int(re.sub(r"\D", "", m.group(0))) for m in _GETAL.finditer(tekst)}


def _resultaten(steps: Stappen, dataset: str) -> list[dict]:
    return [parsed for _, result in steps if (parsed := _json(result)).get("dataset") == dataset]


# --- UWV: de eigen weging (#1293) ------------------------------------------------------------------------------------

# Wat in dezelfde zin zegt dat het getal een berekening van de app is, geen UWV-cijfer.
_BEREKEND = re.compile(r"bereken|indicatie[fv]|gewogen|weging", re.IGNORECASE)
_VOLGENS_UWV = re.compile(r"\bvolgens\s+(?:het\s+)?UWV\b", re.IGNORECASE)


def _wegingen(stukken: Iterable[dict]) -> list[tuple[int, str]]:
    """(gewogen sectorgetal, toeschrijving) van elk UWV-resultaat met een sector."""
    uit = []
    for parsed in stukken:
        gewogen = parsed.get("gewogen_aandeel")
        toeschrijving = parsed.get("toeschrijving")
        if isinstance(gewogen, dict) and isinstance(n := gewogen.get("vacatures_sector"), int) and toeschrijving:
            uit.append((n, str(toeschrijving)))
    return uit


def uwv_wegingen(tool_results: list[str]) -> list[tuple[int, str]]:
    """(gewogen sectorgetal, toeschrijving) van de UWV-resultaten met een sector in de toolresultaten."""
    return _wegingen(parsed for result in tool_results if (parsed := _json(result)).get("dataset") == UWV_ID)


def toegeschreven_weging(text: str, tool_results: list[str]) -> list[str]:
    """Een zin die het gewogen UWV-sectorgetal "volgens UWV" noemt, zonder "berekend" of "indicatief" erin (#1293).

    Foutklasse: audit 6 (27-11), Q4: "Volgens UWV stonden er … 1.108 vacatures in de sector Zorg en welzijn open"; het
    getal is een weging van de app. Eigenaar: deze module, met tools/arbeidsmarkt.py (`toeschrijving`). Zacht: het
    getal klopt, de toeschrijving niet; het model herschrijft. Heroverwegen: vuurt een kwartaal niet af, of UWV gaat uit
    de chat (het is sinds #1226 een archief)."""
    wegingen = uwv_wegingen(tool_results)
    if not wegingen:
        return []
    problemen = []
    for zin in zinnen(text):
        if not (volgens := _VOLGENS_UWV.search(zin)) or _BEREKEND.search(zin):
            continue
        genoemd = getallen(zin[volgens.end() :])
        for getal, toeschrijving in wegingen:
            if getal in genoemd:
                problemen.append(
                    f"'Volgens UWV' staat voor een sectorgetal dat de app zelf berekende ({toeschrijving}), niet UWV. "
                    "Schrijf in dezelfde zin dat het een berekening van de app is (indicatief), met de peildatum."
                )
    return list(dict.fromkeys(problemen))


def _uwv_weging(vraag: str, model: str, steps: Stappen) -> str | None:
    wegingen = _wegingen(_resultaten(steps, UWV_ID))
    noemt = getallen(model)
    gebruikt = [toeschrijving for getal, toeschrijving in wegingen if getal in noemt]
    if not gebruikt or _BEREKEND.search(eerste_zin(model)):
        return None
    return f"Het UWV-cijfer voor de sector is een berekening van de app, geen cijfer van UWV zelf: {gebruikt[0]}."


# --- UWV: een actuele vraag kreeg het archief (#1299) ----------------------------------------------------------------

UWV_ACTUEEL = (
    "UWV heeft geen actuele vacaturestand: het UWV-cijfer hieronder komt uit het archief van UWV Open Match "
    "(peildatum {peildatum}). De actuele stand staat bij CBS (openstaande vacatures per provincie en bedrijfstak); die "
    "telt anders en is niet gelijk aan het UWV-cijfer. Wil je de actuele CBS-stand zien, of is het archief wat je zoekt?"
)
_NOEMT_CBS = re.compile(r"\bCBS\b|83599NED", re.IGNORECASE)


def _uwv_actueel(vraag: str, model: str, steps: Stappen) -> str | None:
    uwv = [parsed for parsed in _resultaten(steps, UWV_ID) if "totaal_vacatures" in parsed]
    if not uwv or is_archiefvraag(vraag) or _NOEMT_CBS.search(model):
        return None
    archief = uwv[0].get("archief")
    peildatum = archief.get("peildatum") if isinstance(archief, dict) else None
    return UWV_ACTUEEL.format(peildatum=peildatum or uwv[0].get("peildatum") or "mei 2023")


# --- ROA: hbo en wo samen (#1298) ------------------------------------------------------------------------------------

_ROA_ONDERDELEN = ("schoolverlaters", "prognose_tot_2030", "schoolverlaters_sis_2024")
_HO_NIVEAU = re.compile(r"^\s*(bachelor|master)", re.IGNORECASE)
_HBO = re.compile(r"\b(hbo|hogeschool\w*|hogere beroepsopleiding\w*)\b", re.IGNORECASE)
_WO = re.compile(r"\b(wo|universiteit\w*|universitair\w*)\b", re.IGNORECASE)
# Het voorbehoud zelf, in de eerste zin: "hbo en wo samen", "hbo/wo", "wo en hbo", "hbo- en wo-bachelors".
_HBO_EN_WO = re.compile(r"\bhbo-?\s*(?:en|\+|/|of)\s*wo\b|\bwo-?\s*(?:en|\+|/|of)\s*hbo\b", re.IGNORECASE)


def _roa_niveaus(parsed: dict) -> set[str]:
    """De ho-niveaus (bachelor, master) waarvoor het ROA-resultaat cijfers heeft."""
    niveaus = set()
    for blok in roa_blokken(parsed):
        for onderdeel in _ROA_ONDERDELEN:
            for opleiding in blok.get(onderdeel) or {}:
                if isinstance(opleiding, str) and (gevonden := _HO_NIVEAU.match(opleiding)):
                    niveaus.add(gevonden.group(1).lower())
    if not niveaus and isinstance(parsed.get("ho_opleiding"), dict):
        niveaus.add("bachelor")
    return niveaus


def _waarden(stuk: object) -> Iterable[float]:
    """De getallen in een (genest) stuk toolresultaat."""
    if isinstance(stuk, bool):
        return
    if isinstance(stuk, int | float):
        yield stuk
    elif isinstance(stuk, dict):
        for waarde in stuk.values():
            yield from _waarden(waarde)
    elif isinstance(stuk, list):
        for waarde in stuk:
            yield from _waarden(waarde)


def _roa_getallen(parsed: dict) -> tuple[set[float], set[float]]:
    """(getallen in de rijen van bachelor en master, getallen in de andere rijen) van een ROA-resultaat.

    Een rij is ho als haar naam met Bachelor of Master begint, of als ze bij de ho-opleiding van de vraag hoort
    (`ho_opleiding`, #745)."""
    ho: set[float] = set()
    ander: set[float] = set()
    for i, blok in enumerate(roa_blokken(parsed)):
        for onderdeel in _ROA_ONDERDELEN:
            rijen = blok.get(onderdeel)
            for opleiding, rij in rijen.items() if isinstance(rijen, dict) else ():
                is_ho = i > 0 or (isinstance(opleiding, str) and _HO_NIVEAU.match(opleiding) is not None)
                (ho if is_ho else ander).update(_waarden(rij))
    return ho, ander


# Een getal in de tekst: 287.000, 3, of 2,5 (Nederlandse notatie, #326).
_TEKSTGETAL = re.compile(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+(?![\d,])|(?<![\d.,])\d+(?:,\d+)?(?![\d.]\d)")
_HO_WOORD = re.compile(r"bachelor|master", re.IGNORECASE)
# Het cijfer van een mbo-niveau is geen cijfer uit de data: "mbo 4", "mbo-4", "Mbo4", "mbo-niveau 4", "niveau 2 t/m 4",
# "mbo 3 en 4", "mbo-3 en mbo-4", "mbo 3-4". Een procent of decimaal erachter ("niveau 4%") blijft een getal.
_NIVEAUCIJFER = r"[1-4](?![\d%]|[.,]\d)"
_MBO_NIVEAU = re.compile(
    rf"\b(?:mbo(?:[- ]?niveau)?|niveau)[- ]?{_NIVEAUCIJFER}"
    rf"(?:\s*(?:,|/|-|–|en|of|t/m|tot en met)\s*(?:mbo[- ]?|niveau[- ]?)?{_NIVEAUCIJFER})*",
    re.IGNORECASE,
)


def _tekstgetallen(tekst: str) -> set[float]:
    """De getallen in `tekst`, zonder het cijfer van een mbo-niveau."""
    tekst = _MBO_NIVEAU.sub(" ", tekst)
    return {float(m.group(0).replace(".", "").replace(",", ".")) for m in _TEKSTGETAL.finditer(tekst)}


def noemt_ho_cijfer(model: str, resultaten: list[dict]) -> bool:
    """Noemt de tekst een ho-cijfer van ROA (#1502): het woord bachelor of master, of een getal dat alleen in een
    bachelor- of masterrij staat. Een getal dat ook bij een mbo-niveau staat, beslist niets: dan is het niet aan het ho
    te koppelen. Het cijfer in "mbo 4" of "niveau 3" is een niveau, geen getal uit de data."""
    if _HO_WOORD.search(model):
        return True
    ho: set[float] = set()
    ander: set[float] = set()
    for parsed in resultaten:
        h, a = _roa_getallen(parsed)
        ho |= h
        ander |= a
    return bool(_tekstgetallen(model) & (ho - ander))


def _roa_hbo_wo(vraag: str, model: str, steps: Stappen) -> str | None:
    resultaten = _resultaten(steps, ROA_ID)
    niveaus = {n for parsed in resultaten for n in _roa_niveaus(parsed)}
    if not niveaus or _HBO_EN_WO.search(eerste_zin(model)):
        return None
    # Een antwoord over mbo 4 dat het hbo alleen noemt, krijgt de zin niet: die gaat over ho-cijfers (#1502).
    if not noemt_ho_cijfer(model, resultaten):
        return None
    if _HBO.search(vraag) or _HBO.search(model):
        soort = "hbo"
    elif _WO.search(vraag) or _WO.search(model):
        soort = "wo"
    else:
        return None
    opleidingen = "bacheloropleidingen" if "bachelor" in niveaus else "masteropleidingen"
    return f"De ROA-cijfers gelden voor {opleidingen}, hbo en wo samen: ROA heeft geen afzonderlijk {soort}-cijfer."


# --- Correlatie op weinig punten (#1300) -----------------------------------------------------------------------------

KLEINE_N = 30
_R = re.compile(r"(?<![\w])r\s*=\s*([-−–]?\s*\d*[,.]\d+|[-−–]?\s*[01])(?![\d])")
_N = re.compile(r"(?<![\w])[nN]\s*=\s*(\d+)(?![\d.,]\d)")
# "geen samenhang", "geen lineaire samenhang", "geen correlatie", "geen (lineair) verband", ook met hoofdletter.
_GEEN_SAMENHANG = re.compile(
    r"\b([Gg])een\s+((?:lineaire\s+)?(?:samenhang|correlatie)|(?:lineair\s+)?verband)\b",
)


def _r_waarde(tekst: str) -> float:
    return float(tekst.replace("−", "-").replace("–", "-").replace(" ", "").replace(",", "."))


def sterkte(r: float) -> str:
    """Zwak onder |r| = 0,3, matig tot 0,7, daarboven sterk."""
    a = abs(r)
    return "zwak" if a < 0.3 else "matig" if a < 0.7 else "sterk"


def correlatie(tekst: str) -> tuple[str, float, int] | None:
    """(r zoals in de tekst, als getal, n) als het antwoord een correlatie met haar aantal punten noemt."""
    if not (r := _R.search(tekst)) or not (n := _N.search(tekst)):
        return None
    try:
        waarde = _r_waarde(r.group(1))
    except ValueError:
        return None
    if not -1 <= waarde <= 1:
        return None
    return r.group(1), waarde, int(n.group(1))


def samenhangzin(r: float, n: int) -> str:
    """De vaste zin bij de kernzin: "In deze selectie is de lineaire samenhang zwak (r = -0,22; n = 12)." met de afbakening."""
    getal = f"{r:.2f}".replace(".", ",")
    return (
        f"In deze selectie is de lineaire samenhang {sterkte(r)} (r = {getal}; n = {n}). Met {n} punten is dat geen "
        "bewijs dat een verband ontbreekt, en het geldt alleen voor deze selectie en haar afbakening."
    )


def _samenhang(vraag: str, model: str, steps: Stappen) -> str | None:
    gevonden = correlatie(model)
    if gevonden is None or gevonden[2] >= KLEINE_N:
        return None
    return samenhangzin(gevonden[1], gevonden[2])


def zonder_geen_samenhang(tekst: str, r: float) -> str:
    """ "geen samenhang" wordt "een zwakke samenhang" (naar r): bij weinig punten bewijst een zwakke r geen afwezigheid."""
    bijvoeglijk = {"zwak": "zwakke", "matig": "matige", "sterk": "sterke"}[sterkte(r)]

    def vervang(m: re.Match[str]) -> str:
        lidwoord = "Een" if m.group(1) == "G" else "een"
        woord = m.group(2)
        # "verband" is een het-woord: "een zwak verband".
        bijv = sterkte(r) if woord.endswith("verband") else bijvoeglijk
        return f"{lidwoord} {bijv} {woord}"

    return _GEEN_SAMENHANG.sub(vervang, tekst)


# --- Samen ------------------------------------------------------------------------------------------------------------

_REGELS: tuple[tuple[str, Callable[[str, str, Stappen], str | None]], ...] = (
    ("uwv_weging", _uwv_weging),
    ("uwv_actueel", _uwv_actueel),
    ("roa_hbo_wo", _roa_hbo_wo),
    ("samenhang", _samenhang),
)


def kernzinnen(vraag: str, model: str, steps: Stappen) -> list[tuple[str, str]]:
    """(naam, zin) per voorbehoud dat bij de kernzin hoort, in vaste volgorde. Een regel die faalt, slaat over."""
    uit = []
    for naam, regel in _REGELS:
        try:
            zin = regel(vraag, model, steps)
        except Exception as e:  # een voorbehoud is een extra: het antwoord gaat door zonder
            log_interne_fout(e, f"kernzin {naam}")  # type en kenmerk op ERROR, de traceback op DEBUG
            continue
        if zin:
            uit.append((naam, zin))
    return uit


def voorbehoud_bij(tekst: str, model: str, vraag: str, steps: Stappen) -> tuple[list[str], str]:
    """(de voorbehouden voor de kernzin, `tekst` zonder "geen samenhang" bij een correlatie op weinig punten).

    `model` is de tekst van het model (de eerste zin daarvan telt), `tekst` het antwoord zoals de gebruiker het ziet."""
    if (gevonden := correlatie(model)) is not None and gevonden[2] < KLEINE_N:
        tekst = zonder_geen_samenhang(tekst, gevonden[1])
    zinnen_ = kernzinnen(vraag, model, steps)
    if zinnen_:
        logger.info("KERNZIN  %s", ",".join(naam for naam, _ in zinnen_))
    return [zin for _, zin in zinnen_], tekst


def met_kernzinnen(tekst: str, model: str, vraag: str, steps: Stappen) -> str:
    """`tekst` met de voorbehouden direct achter de kernzin, in dezelfde alinea (`kernzin_eerst`), en zonder "geen
    samenhang" bij een correlatie op weinig punten."""
    voorbehoud, tekst = voorbehoud_bij(tekst, model, vraag, steps)
    return kernzin_eerst(tekst, voorbehoud=voorbehoud)


# --- De volgorde: kernzin eerst (#1536) ------------------------------------------------------------------------------

# Een eerste regel die geen lopende zin is: een kop, tabel, lijst, citaat of codeblok, of een vette kop als
# "**Onderzoeksvraag:**" of een eigen "**Uitgangspunt:**" van het model.
_GEEN_LOPENDE_ZIN = re.compile(r"#|\||[-*+]\s|\d+[.)]\s|>|```|~~~|\*\*[^*\n]+(?::\*\*|\*\*:)")


def kernzin_en_rest(tekst: str) -> tuple[str, str] | None:
    """(de kernzin, de rest van de tekst) als de tekst met een lopende zin opent; None als ze opent met een kop, tabel
    of lijst, of als haar eerste regel geen afgesloten zin is."""
    tekst = tekst.strip()
    regel = tekst.split("\n", 1)[0].rstrip()
    if not regel or _GEEN_LOPENDE_ZIN.match(regel):
        return None
    einde = next(_zinseinden(regel), None)
    if einde is None:
        return None
    return regel[: einde.end()], tekst[einde.end() :].strip()


def kernzin_eerst(
    tekst: str, *, voorbehoud: Sequence[str] = (), premisse: str | None = None, kopregels: Sequence[str] = ()
) -> str:
    """Het antwoord met de regels uit code op hun plaats: de premisse (#1255), dan de kernzin van het model met de
    voorbehouden die erin horen in dezelfde alinea, dan elke kopregel als eigen alinea (de lezing, het Uitgangspunt en
    "Niet meegeteld", in die volgorde), dan de rest van de modeltekst.

    Wie alleen het begin leest, ziet zo eerst het antwoord met een getal, en het voorbehoud direct erachter (#1536).
    Opent de tekst met een tabel, kop of lijst, of zonder afgesloten zin, dan is er geen kernzin: dan staan de regels
    erboven zoals voorheen, de voorbehouden in één alinea bovenaan."""
    voorbehoud = [zin for zin in voorbehoud if zin]
    kopregels = [regel for regel in kopregels if regel]
    if not (voorbehoud or premisse or kopregels):
        return tekst
    gesplitst = kernzin_en_rest(tekst) if voorbehoud or kopregels else None
    if gesplitst is None:
        boven = [" ".join(voorbehoud), premisse or "", *kopregels]
        return "\n\n".join([deel for deel in boven if deel] + ([tekst] if tekst.strip() else []))
    kernzin, rest = gesplitst
    return "\n\n".join(deel for deel in (premisse, " ".join([kernzin, *voorbehoud]), *kopregels, rest) if deel)
