"""Zinnen in een antwoord: waar een zin eindigt, en welke punt geen zinseinde is.

Eén splitser voor de kernzinnen (`agent/kernzinnen.py`), de tellingcontrole (`agent/beweringtelling.py`) en de
rekensomcontrole (`agent/rekensom.py`). Een zin eindigt op een punt, uitroep- of vraagteken met daarna wit of het
einde van de regel, en elke regel begint een nieuwe zin. Een punt achter een afkorting ("ca.", "bijv.", "o.a.") is
geen zinseinde: "Bij ca. 10 van de 12 hogescholen daalde de instroom" is één zin, en de benadering "ca." hoort bij de
telling erachter.

Lineair werk: elk zinseinde kijkt alleen naar het woord ervoor en het teken erna, nooit naar de hele regel. De
controles draaien synchroon in de chatloop; een antwoord met duizenden zinnen op één regel mag de server niet
stilzetten.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

# Het einde van een zin: een punt, uitroep- of vraagteken met daarna wit of het einde. "1.108" loopt door.
_ZINSEINDE = re.compile(r"[.!?](?=\s|$)")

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
# Wat het woord vóór een punt begint: wit, of een haakje of aanhalingsteken ervoor ("(ca." is "ca").
_VOOR_HET_WOORD = "([\"'«"
_NIET_WIT = re.compile(r"\S")


def _woord_voor(regel: str, punt: int) -> str:
    """Het woord direct vóór plek `punt`: terug tot wit, een haakje of een aanhalingsteken."""
    begin = punt
    while begin and not (regel[begin - 1].isspace() or regel[begin - 1] in _VOOR_HET_WOORD):
        begin -= 1
    return regel[begin:punt]


def _afkorting_voor(regel: str, punt: int) -> bool:
    """Staat de punt op plek `punt` van `regel` achter een afkorting?"""
    token = _woord_voor(regel, punt).lower()
    if token in _AFKORTINGEN_MET_CONTEXT:
        # De zin loopt door als het volgende woord met een cijfer of een kleine letter begint.
        volgend = _NIET_WIT.search(regel, punt + 1)
        teken = volgend.group(0) if volgend else ""
        return teken.isdigit() or teken.islower()
    return token in _AFKORTINGEN or _LETTERS_MET_PUNTEN.fullmatch(token) is not None


def _is_afkorting(voor: str, na: str = "") -> bool:
    """Eindigt `voor` (de tekst vóór een punt) op een afkorting? `na` is de tekst na de punt."""
    return _afkorting_voor(f"{voor}.{na}", len(voor))


def _zinseinden(regel: str) -> Iterator[re.Match[str]]:
    """De zinseinden in `regel`, zonder de punt achter een afkorting."""
    for einde in _ZINSEINDE.finditer(regel):
        if einde.group(0) != "." or not _afkorting_voor(regel, einde.start()):
            yield einde


def _delen(regel: str, *, leesteken: bool) -> Iterator[str]:
    begin = 0
    for einde in _zinseinden(regel):
        yield regel[begin : einde.end() if leesteken else einde.start()]
        begin = einde.end()
    yield regel[begin:]


def zinnen(tekst: str) -> list[str]:
    """De zinnen van `tekst`, per regel gesplitst op zinseinden (zonder het leesteken zelf)."""
    uit = [deel for regel in tekst.splitlines() for deel in _delen(regel, leesteken=False)]
    return [z.strip() for z in uit if z.strip()]


def zinnen_met_leesteken(tekst: str) -> list[str]:
    """De zinnen van `tekst` met hun leesteken ("Daarna daalde het."), gesplitst op zinseinden en op elke "\\n"."""
    uit = [deel for regel in tekst.split("\n") for deel in _delen(regel, leesteken=True)]
    return [z.strip() for z in uit if z.strip()]
