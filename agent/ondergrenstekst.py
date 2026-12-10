"""Het voorbehoud bij een getal dat een ondergrens is, in de antwoordtekst zelf (#1438).

Een totaal met een onderdrukte cel (DUO -1, CBS '.') is een ondergrens. Dat stond in de grafiek, de hover, de CSV en
de Ondergrens-regel onder het antwoord, niet bij het getal: wie de kernzin of een tabel kopieert, verloor het. Code zet
het er nu zelf bij, uit dezelfde binding per getal als de Ondergrens-regel (`telling.getalgrenzen`): "ten minste" in
een zin, "≥" in een tabelcel. Het model schrijft het niet en wordt er niet op gecontroleerd (#1280).

Alleen een totaal dat de binding aan één meetwaarde koppelt (één selectie of rij) en waarvan die selectie een
ondergrens is, krijgt het teken; een exact groepstotaal niet (CH-07), een getal waarover de binding twijfelt ook niet.
Het getal zelf verandert niet, alleen wat ervoor staat: de citaties koppelen het k-de voorkomen van een getal, en die
volgorde blijft zo gelijk.
"""

import re

from tools import duo

from .grounding import gehele_getallen_met_positie, getallen_met_positie
from .telling import Getalgrens, getalgrenzen

_ZIN = "ten minste "
_CEL = "≥ "
# Een voorbehoud of teken dat al voor het getal staat: geen tweede. Ook een ander voorbehoud (ongeveer, bijna, minder
# dan) krijgt geen "ten minste" ernaast; de Ondergrens-regel onder het antwoord blijft staan.
_VOORBEHOUD = re.compile(
    r"(?:\b(?:ten\s+minste|minstens|minimaal|ruim|meer\s+dan|bijna|ongeveer|circa|ca\.|zo'n|rond|ruwweg|"
    r"maximaal|hooguit|ten\s+hoogste|minder\s+dan|at\s+least)|[≥>≤<±~≈])$",
    re.IGNORECASE,
)
# Een teken vast aan het getal: een verschil (-1.234, +2.500) is geen totaal.
_TEKEN = ("-", "+", "\u2212")
# Opmaak tussen voorbehoud en getal: "ten minste **152.510**".
_OPMAAK = re.compile(r"[\s*_]*$")
# Het begin van een zin of opsommingspunt: daar wordt het "Ten minste".
_ZINSBEGIN = re.compile(r"(?:^|[.!?]|^\s*(?:[-*+]|\d+[.)]))$")
_GETAL = re.compile(r"\d{1,3}(?:[. \u00a0\u202f]\d{3})+|\d+")
_PERCENTAGE = re.compile(r"\s?(?:%|procent\b)")


def _ervoor(tekst: str, positie: int) -> str:
    """Wat op dezelfde regel voor het getal staat, zonder opmaak en witruimte aan het eind."""
    return _OPMAAK.sub("", tekst[tekst.rfind("\n", 0, positie) + 1 : positie])


def _overslaan(tekst: str, positie: int) -> bool:
    """Een voorbehoud ervoor, een teken eraan vast of een percentage: geen "ten minste"."""
    if _VOORBEHOUD.search(_ervoor(tekst, positie)) or (positie > 0 and tekst[positie - 1] in _TEKEN):
        return True
    getal = _GETAL.match(tekst, positie)
    return bool(_PERCENTAGE.match(tekst, getal.end() if getal else positie))


def _tabelcel(tekst: str, positie: int) -> bool:
    """Staat het getal in een markdown-tabelrij (de regel begint met `|`)?"""
    return tekst[tekst.rfind("\n", 0, positie) + 1 : positie].lstrip().startswith("|")


def _voorvoegsel(tekst: str, positie: int) -> str:
    if _tabelcel(tekst, positie):
        return _CEL
    return _ZIN.capitalize() if _ZINSBEGIN.search(_ervoor(tekst, positie)) else _ZIN


def _ondergrens(grens: Getalgrens) -> bool:
    """Is dit getal zelf een ondergrens? Alleen als de binding het aan één meetwaarde koppelt waarvan de selectie
    onderdrukte cellen heeft, en die meetwaarde een totaal is: een groepstotaal van query_data met een onderdrukte cel
    in zijn groep, of de ene uitkomst van een analyse of KPI op die selectie.

    Een losse rij van een selectie zonder groepering is de waarde van één broncel, en die is exact: een tabel met zulke
    rijen krijgt geen teken, ook al noemt de Ondergrens-regel de selectie (een eigen som kan daar gelijk zijn aan een
    cel). Een getal dat ook een bovengrens is (cellen 1 t/m 4 als 4), is geen ondergrens."""
    waarde = grens.waarde
    if waarde is None or not grens.onder or grens.boven:
        return False
    return waarde.rij is None or (waarde.data_key is not None and duo.is_groepstotaal(waarde.data_key))


def met_ondergrens(tekst: str, tool_results: list[str], *, ook_klein: bool = False) -> str:
    """`tekst` met "ten minste" (zin) of "≥ " (tabelcel) voor elk getal dat zijn binding een ondergrens maakt.

    `ook_klein`: ook een getal onder 1.000 (het rapport, #1482: "≥ 46" in de chat werd daar "46"); de chat houdt de
    getallen van de getalcontrole."""
    getallen = gehele_getallen_met_positie if ook_klein else getallen_met_positie
    posities = [g.positie for g in getalgrenzen(tool_results, tekst, getallen) if _ondergrens(g)]
    stukken, vorige = [], 0
    for positie in posities:
        if _overslaan(tekst, positie):
            continue
        stukken += [tekst[vorige:positie], _voorvoegsel(tekst, positie)]
        vorige = positie
    return "".join([*stukken, tekst[vorige:]])
