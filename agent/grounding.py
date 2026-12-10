"""Getallen in modeltekst moeten uit de toolresultaten komen.

Een model kan een getal verzinnen, afronden of uit een andere selectie halen. Dat
is per model anders, maar met code te controleren: elk getal van vier of meer
cijfers in de tekst moet ergens in de toolresultaten van dezelfde run staan.
Jaartallen en kleinere getallen vallen buiten de controle.

Voor chatantwoorden (#185) en rapporten (#872) geldt dat ook voor percentages: een
percentage is bijna altijd een berekening, en die hoort in een tool, niet in het model.
De chat (unverified) en het rapport (unsourced_percentages) delen daarvoor één regel.

Een uitzondering is het verschil van twee getallen die het antwoord zelf noemt en
die uit de data komen (#409): "van 478.660 naar 475.460, 3.200 minder" is na te
rekenen zonder tool. Dat getal staat niet in de data, maar is niet verzonnen.

Een heel getal dat de afronding (half naar boven) is van een decimaal in de data, is ook
gedekt (#1476): een gemiddelde van 26.341,5 studenten mag als 26.342 in de tekst staan,
zoals een percentage afgerond op zijn eigen decimalen. Een decimaal is daarbij één getal (#1563): het
afgekapte 26.341 en de cijfers achter de punt (123.456 bij 0.123456) zijn geen bewijs.
"""

import json
import re
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations

from tools.analysis import SCRIPTCONSTANTEN

# Een getal in Nederlandse notatie: 378.490 of 378490, optioneel met decimale komma.
# Duizendtallen ook met (harde of smalle) spatie: 378 490, zoals gpt-oss schrijft (#236).
# Niet aan een letter of cijfer vast: 85423NED, 2024SJ00 en T001228 zijn codes (#48).
# En niet aan het jaarsuffix van een schooljaar: in "2025/'26 475.550" is 475.550 het getal, niet "26 475.550" (#1068).
_TEXT_NUMBER = re.compile(
    r"(?<![\w.,])(?<!\d{4}/)(?<!\d{4}/['\u2019])(\d{1,3}(?:[. \u00a0\u202f]\d{3})+|\d+)(?:,\d+)?(?!\w)"
)
_THOUSANDS = re.compile(r"[. \u00a0\u202f]")
# Wat na een getal een percentage maakt. De browser krijgt de lijst ook (getalregel): aan het eind van de stroom houdt
# hij een half teken vast tot het af is, "70,6 pro" voor "70,6 procent" (#1254).
_PROCENTTEKENS = ("%", "procent")
_TEXT_PERCENT = re.compile(
    r"(?<![\w.,])(\d+(?:,\d+)?)\s?(?:"
    + "|".join(re.escape(teken) + (r"\b" if teken[-1].isalnum() else "") for teken in _PROCENTTEKENS)
    + ")"
)
# Een getal in tooluitvoer, een decimaal als geheel (#1563): in 26341.5 zijn 26341 en 5 geen losse getallen.
_TOOL_NUMBER = re.compile(r"(?<![\d.])\d+(?:\.\d+)?")
# Decimalen in tooluitvoer: JSON schrijft 9.55, compute_kpi's weergave 9,6.
_TOOL_DECIMAL = re.compile(r"\d+(?:[.,]\d+)?")
# Een decimaal zoals JSON hem schrijft (26341.5); een komma staat in JSON ook tussen twee getallen van een lijst.
_TOOL_FLOAT = re.compile(r"\d+\.\d+")
_MIN_DIGITS = 4
_YEARS = range(1900, 2101)
_TRIVIAL_PERCENTAGES = (Decimal(0), Decimal(100))


def getalregel() -> dict:
    """De regel van de getalcontrole voor de browser (#1254): welke getallen hij toetst, als patronen die ook JavaScript
    leest. De frontend houdt die getallen tijdens het streamen achter "…" tot message_end; zo is er één bron.

    `getal` is _TEXT_NUMBER (groep 1 zijn de cijfers met scheidingstekens `scheiding`), `procent` is _TEXT_PERCENT; een
    getal telt mee bij `min_cijfers` of meer cijfers en buiten `jaren` (inclusief), een percentage altijd.
    `procenttekens` zijn de tekens waaruit `procent` bestaat: een half teken aan het eind van de stroom wacht ook."""
    return {
        "getal": _TEXT_NUMBER.pattern,
        "procent": _TEXT_PERCENT.pattern,
        "scheiding": _THOUSANDS.pattern,
        "min_cijfers": _MIN_DIGITS,
        "jaren": [_YEARS.start, _YEARS.stop - 1],
        "procenttekens": list(_PROCENTTEKENS),
    }


def _digits(written: str) -> str:
    return _THOUSANDS.sub("", written)


def checked(number: str) -> bool:
    """Telt de controle dit getal (cijfers) mee: vier of meer cijfers en geen jaartal."""
    return len(number) >= _MIN_DIGITS and int(number) not in _YEARS


def _als_dict(result: str) -> dict:
    try:
        parsed = json.loads(result)
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def bronloos(result: str) -> bool:
    """Een toolresultaat dat zelf zegt geen data gelezen te hebben (run_analysis zonder gelezen key, #201)."""
    parsed = _als_dict(result)
    return "bron" in parsed and parsed["bron"] is None


def _scriptconstanten(result: str) -> list:
    """Getallen die een run_analysis-script zelf typte: die bewijzen niets (#410)."""
    constanten = _als_dict(result).get(SCRIPTCONSTANTEN)
    return constanten if isinstance(constanten, list) else []


def _gehele_getallen(tekst: str) -> set[str]:
    """De gehele getallen (cijfers) in tooluitvoer. Een decimaal telt alleen met nullen achter de punt (26341.0); het
    afgekapte deel van 26341.5 en de cijfers achter de punt van 12.4567 zijn geen bewijs (#1563). De afronding van een
    decimaal dekt _afgerond."""
    getallen = set()
    for getal in _TOOL_NUMBER.findall(tekst):
        geheel, _, breuk = getal.partition(".")
        if not breuk.strip("0"):
            getallen.add(geheel)
    return getallen


def bewijs_getallen(result: str) -> set[str]:
    """De gehele getallen (cijfers) die één toolresultaat als bewijs levert: wat er als heel getal staat en elk decimaal
    half naar boven afgerond (#1476, #1563: 6184 bij 6184.36, 26342 bij 26341.5); leeg bij een bronloos resultaat."""
    result = str(result)
    if bronloos(result):
        return set()
    eigen = {n for c in _scriptconstanten(result) for n in _gehele_getallen(str(c))}
    return (_gehele_getallen(result) - eigen) | _afgerond(result)


def _bewijs_decimalen(result: str) -> set[Decimal]:
    """De decimalen die één toolresultaat als bewijs levert, zoals bewijs_getallen."""
    result = str(result)
    if bronloos(result):
        return set()
    eigen = {Decimal(n) for c in _scriptconstanten(result) for n in _TOOL_DECIMAL.findall(str(c))}
    return {Decimal(n.replace(",", ".")) for n in _TOOL_DECIMAL.findall(result)} - eigen


def _tool_integers(tool_results: list[str]) -> set[str]:
    return {n for result in tool_results for n in bewijs_getallen(result)}


def _afgerond(result: str) -> set[str]:
    """De cijfers van elk decimaal in één toolresultaat, half naar boven afgerond op een heel getal (#1476)."""
    result = str(result)
    if bronloos(result):
        return set()
    eigen = {Decimal(n) for c in _scriptconstanten(result) for n in _TOOL_FLOAT.findall(str(c))}
    return {
        str(waarde.quantize(Decimal(1), rounding=ROUND_HALF_UP))
        for n in _TOOL_FLOAT.findall(result)
        if (waarde := Decimal(n)) not in eigen
    }


def getallen_met_positie(text: str) -> list[tuple[str, str, int]]:
    """Elk voorkomen van een gecontroleerd getal: (zoals geschreven, cijfers, positie in de tekst)."""
    return [
        (m.group(0), digits, m.start())
        for m in _TEXT_NUMBER.finditer(text)
        if "," not in m.group(0) and checked(digits := _digits(m.group(1)))
    ]


def kleine_getallen_met_positie(text: str) -> list[tuple[str, str, int]]:
    """Elk geheel getal onder 1.000 (minder dan vier cijfers): (zoals geschreven, cijfers, positie in de tekst).

    Buiten de getalcontrole hierboven, net als de decimalen; de citaties gebruiken ze voor een bron die haar waarden
    exact meegeeft (#963: numerus-fixuscapaciteit 71). Een jaartal heeft vier cijfers en valt er dus buiten."""
    return [
        (m.group(0), digits, m.start())
        for m in _TEXT_NUMBER.finditer(text)
        if "," not in m.group(0) and len(digits := _digits(m.group(1))) < _MIN_DIGITS
    ]


def gehele_getallen_met_positie(text: str) -> list[tuple[str, str, int]]:
    """Elk geheel getal behalve een jaartal, ook onder 1.000: (zoals geschreven, cijfers, positie in de tekst).

    De gecontroleerde getallen en de kleine samen, in tekstvolgorde. Buiten de getalcontrole van de chat; het rapport
    leest er de bronnen (#1481) en de ondergrenzen (#1482) mee, ook bij een getal als 46."""
    return sorted([*getallen_met_positie(text), *kleine_getallen_met_positie(text)], key=lambda getal: getal[2])


def gedekte_gehele_getallen(result: str) -> set[str]:
    """De gehele getallen (cijfers) die één toolresultaat dekt: wat er staat en elk decimaal afgerond (#1476)."""
    return bewijs_getallen(result)


def decimalen_met_positie(text: str) -> list[tuple[str, Decimal, int]]:
    """Elk getal met een decimale komma: (zoals geschreven, waarde zonder teken, positie in de tekst).

    Buiten de getalcontrole hierboven; de citaties gebruiken ze voor een bron die afgeronde decimalen geeft (#956)."""
    return [
        (m.group(0), Decimal(_digits(m.group(0)).replace(",", ".")), m.start())
        for m in _TEXT_NUMBER.finditer(text)
        if "," in m.group(0)
    ]


def getoetste_getallen(text: str) -> int:
    """Hoeveel verschillende getallen en percentages de getalcontrole in `text` tegen de data legt (#1260): de gehele
    getallen van vier of meer cijfers (geen jaartal) en elk percentage, zoals `unverified` ze leest."""
    percent_spans = [m.span() for m in _TEXT_PERCENT.finditer(text)]
    getallen = {
        _digits(m.group(1))
        for m in _TEXT_NUMBER.finditer(text)
        if not any(start <= m.start() < end for start, end in percent_spans) and checked(_digits(m.group(1)))
    }
    percentages = {m.group(1) for m in _TEXT_PERCENT.finditer(text)}
    return len(getallen) + len(percentages)


def checked_numbers(text: str) -> list[tuple[str, str]]:
    """Gehele getallen die de controle meeneemt: (zoals geschreven, cijfers)."""
    return [(geschreven, cijfers) for geschreven, cijfers, _ in getallen_met_positie(text)]


def afgeleide_verschillen(text: str, tool_results: list[str]) -> set[str]:
    """Getallen in de tekst, zoals geschreven, die het verschil zijn van twee andere getallen uit de data in de tekst."""
    integers = _tool_integers(tool_results)
    getallen = checked_numbers(text)
    uit_data = {int(cijfers) for _, cijfers in getallen if cijfers in integers}
    verschillen = {abs(a - b) for a, b in combinations(uit_data, 2)}
    return {geschreven for geschreven, cijfers in getallen if cijfers not in integers and int(cijfers) in verschillen}


def unsourced_numbers(text: str, tool_results: list[str]) -> set[str]:
    """Getallen (≥ 4 cijfers, geen jaartal) uit `text` die in geen enkel toolresultaat staan."""
    in_text = {_digits(m.group(1)) for m in _TEXT_NUMBER.finditer(text)}
    return {n for n in in_text if checked(n)} - _tool_integers(tool_results)


def _percentage_sourced(percentage: Decimal, tool_decimals: set[Decimal]) -> bool:
    """Staat het percentage, afgerond zoals in de tekst, in de tooluitvoer (ook als fractie)?"""
    if percentage in _TRIVIAL_PERCENTAGES:
        return True
    quantum = Decimal(1).scaleb(percentage.as_tuple().exponent)
    return any(
        candidate.quantize(quantum, rounding=ROUND_HALF_UP) == percentage
        for value in tool_decimals
        for candidate in (value, value * 100)
    )


def _percentage_bewijs(tool_results: list[str], conversation: Sequence[str] = ()) -> set[Decimal]:
    """De decimalen waartegen een percentage telt: uit de toolresultaten en de percentages in `conversation`."""
    return {d for r in tool_results for d in _bewijs_decimalen(r)} | {
        Decimal(m.group(1).replace(",", ".")) for said in conversation for m in _TEXT_PERCENT.finditer(said)
    }


def _ongedekte_percentages(text: str, bewijs: set[Decimal]) -> list[tuple[int, str]]:
    """(positie, zoals geschreven) van elk percentage in `text` dat niet in `bewijs` staat."""
    return [
        (m.start(), m.group(0))
        for m in _TEXT_PERCENT.finditer(text)
        if not _percentage_sourced(Decimal(m.group(1).replace(",", ".")), bewijs)
    ]


def unsourced_percentages(text: str, tool_results: list[str]) -> list[str]:
    """Percentages uit `text`, zoals geschreven, die afgerond op hun eigen decimalen als waarde noch als fractie
    in een toolresultaat staan."""
    return list(dict.fromkeys(shown for _, shown in _ongedekte_percentages(text, _percentage_bewijs(tool_results))))


def unverified(text: str, tool_results: list[str], conversation: list[str] = ()) -> list[str]:
    """Getallen en percentages uit `text` die niet gedekt zijn, zoals ze in de tekst staan.

    Getallen volgen de regel van unsourced_numbers; elk percentage moet, afgerond
    op zijn eigen decimalen, als waarde of als fractie in de bronnen staan. Bronnen
    zijn de toolresultaten en `conversation`: eerdere berichten van de assistent, in
    Nederlandse notatie gelezen (28.355 is één getal, geen 28 en 355). Wat de
    gebruiker zei is een bewering om te toetsen en hoort er niet bij (#211).
    Een heel getal mag de afronding (half naar boven) zijn van een decimaal in een
    toolresultaat (#1476): 26.342 bij 26341.5 in de data.
    """
    integers = _tool_integers(tool_results) | {
        _digits(m.group(1)) for said in conversation for m in _TEXT_NUMBER.finditer(said)
    }
    found = _ongedekte_percentages(text, _percentage_bewijs(tool_results, conversation))
    percent_spans = [m.span() for m in _TEXT_PERCENT.finditer(text)]
    for m in _TEXT_NUMBER.finditer(text):
        if any(start <= m.start() < end for start, end in percent_spans):
            continue
        number = _digits(m.group(1))
        if checked(number) and number not in integers:
            found.append((m.start(), m.group(0)))

    return list(dict.fromkeys(shown for _, shown in sorted(found)))
