"""Wat een telvraag over personen al afbakent: een sector, studierichting, gebied, eigennaam of instelling (#1049, #1308).

De afbakeningsvraag van "Hoeveel studenten?" (#932) is het profiel studenten geworden; wat zij als afgebakend las, staat
hier. Een studierichting ("studenten techniek") is ook een afbakening: geen optie van de sectorvraag bakent die vraag af
(#1049). De namen komen uit `_indelingen` van de sectormapping (hbo/wo-onderdelen als GEZONDHEIDSZORG, mbo-sectoren als
"Zorg en welzijn"), aangevuld met de korte vormen die mensen typen.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from data.arbeidsmarkt import SECTOR_INDELING
from tools import instelling

from ..scopevraag import _MIN_LETTERS, _eigennaam
from .motor import Context

# Een afbakening die de vraag al noemt: sector, niveau, gebied, of de optie die de gebruiker koos.
_AFGEBAKEND = re.compile(
    r"\b(landelijk\w*|nederland\w*|sector\w*|mbo|hbo|wo|ho|hoger|beroepsonderwijs|wetenschappelijk\w*|vmbo|havo|vwo|po|vo|"
    r"roc(?:'s)?|universiteit\w*|"
    r"hogescho(?:ol|len)|mbo-\w+|hbo-\w+|wo-\w+|niveau|bol|bbl|provincie\w*|gemeente\w*|regio\w*|instelling\w*|"
    r"per|buitenlandse|internationale|groep|basisschool\w*|basisonderwijs|primair\w*|speciaal|voortgezet\w*|middelbare)\b",
    re.IGNORECASE,
)
# Geen "informatica": een opleiding zonder hoofdletter houdt de vraag open.
_DOMEIN_KORT = (r"techniek", r"technisch\w*", r"zorg", r"ict", r"economie", r"onderwijs", r"groen")
# Een deel van een sectornaam dat op zichzelf geen richting noemt ("Informatie en communicatietechnologie").
_GEEN_DOMEIN = frozenset({"informatie"})


def _domeindelen(naam: str) -> list[str]:
    """'Transport, scheepvaart en logistiek' → transport, scheepvaart, logistiek; 'TAAL_EN_CULTUUR' → taal, cultuur."""
    delen = re.split(r",|\ben\b", naam.replace("_", " ").lower())
    kaal = (" ".join(deel.split()) for deel in delen)
    return [deel for deel in kaal if len(deel) >= _MIN_LETTERS and deel not in _GEEN_DOMEIN]


def domeinpatroon(sectoren: Iterable[str]) -> re.Pattern[str]:
    """Het patroon voor een studierichting in een vraag; zonder sectornamen (mapping weg) alleen de korte vormen."""
    namen = sorted({deel for naam in sectoren for deel in _domeindelen(naam)}, key=len, reverse=True)
    vormen = dict.fromkeys([r"\s+".join(map(re.escape, naam.split())) for naam in namen] + list(_DOMEIN_KORT))
    return re.compile(rf"\b({'|'.join(vormen)})\b", re.IGNORECASE)


_DOMEIN = domeinpatroon(SECTOR_INDELING)


def richting_genoemd(ctx: Context) -> bool:
    """Noemt de vraag een studierichting of sector (techniek, zorg, "Zorg en welzijn")?"""
    return bool(_DOMEIN.search(ctx.vraag))


def afgebakend(ctx: Context) -> bool:
    """Noemt de vraag een sector, studierichting, gebied, eigennaam of instelling, of legt het profiel de instelling vast?"""
    return bool(
        _AFGEBAKEND.search(ctx.vraag)
        or richting_genoemd(ctx)
        or _eigennaam(ctx.vraag)
        or instelling.genoemde_namen(ctx.vraag)
        or str(ctx.settings.get("instelling") or "").strip()
    )
