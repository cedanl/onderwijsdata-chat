"""Het profiel personeel van de universiteiten: met of zonder het HOOP-gebied Gezondheid (#1356).

Herkenning: medewerkers, personeel, fte of hoogleraren, bij een universiteit: de vraag noemt het wo of een universiteit,
of anders legt het profiel van de gebruiker het wo vast. Alleen als de bron aan staat (`ENABLE_WO_PERSONEEL`,
tools/beschikbaarheid.py): zonder WOPI is er niets te kiezen. Een hogeschool of mbo-instelling heeft geen open bron met
personeel; die vraag krijgt geen formulier, de tool zegt het.

Eén dimensie, uit `get_wo_personeel` (tools/wo_personeel.py): het totaal met of zonder het HOOP-gebied Gezondheid
(GEZO, het personeel van geneeskunde, diergeneeskunde en tandheelkunde dat bij de universiteit in dienst is). Het
kopcijfer van Universiteiten van Nederland is mét GEZO, de tool en de dashboards tellen standaard zonder (besluit #731)
zodat de reeks vergelijkbaar blijft. Het formulier beveelt "met" aan, zoals het kopcijfer; de gekozen optie stuurt
`gezo` van de tool (prompts/system.md). Noemt de vraag Gezondheid, de umc's of "zonder geneeskunde", dan ligt de keuze
vast en valt de vraag weg.

Bewust niet als optie: eenheid (fte of personen) en uitsplitsing hebben een vaste standaard in de tool (fte, met
wetenschappelijk personeel en OBP naast het totaal); wie iets anders wil, vraagt het.
"""

from __future__ import annotations

import re

from tools import beschikbaarheid

from .bepaald import lees
from .motor import Context, Dimensie, Profiel

_PERSONEEL = re.compile(r"\b(medewerkers?|personeel\w*|personeels\w*|fte|hoogleraren|hoogleraar)\b", re.IGNORECASE)
_WO = re.compile(r"\b(wo|universiteit\w*|wetenschappelijk onderwijs)\b", re.IGNORECASE)
_ANDERE_SECTOR = re.compile(r"\b(hbo|mbo|hogescho(?:ol|len)|roc(?:'s)?)\b", re.IGNORECASE)
_GEZONDHEID = re.compile(r"\b(gezondheid\w*|gezo|umc\w*|zonder geneeskunde)\b", re.IGNORECASE)

MET_GEZO = "Met Gezondheid (zoals het kopcijfer van UNL)"
ZONDER_GEZO = "Zonder Gezondheid (onderwijs en onderzoek zonder umc's)"


def _over_wo(ctx: Context) -> bool:
    """Gaat de vraag over een universiteit? Wat de vraag noemt, gaat voor het profiel van de gebruiker."""
    if _WO.search(ctx.vraag):
        return True
    lezing = lees(ctx)
    if lezing.vraagtypen or _ANDERE_SECTOR.search(ctx.vraag):
        return "wo" in lezing.vraagtypen
    return "wo" in lezing.typen


def _herkent(ctx: Context) -> bool:
    return bool(_PERSONEEL.search(ctx.vraag)) and beschikbaarheid.wo_personeel() and _over_wo(ctx)


def _gezondheid(ctx: Context) -> str | None:
    """ "" als de vraag Gezondheid, de umc's of "zonder geneeskunde" noemt: dan ligt de variant vast."""
    return "" if _GEZONDHEID.search(ctx.vraag) else None


PERSONEEL = Profiel(
    "personeel",
    _herkent,
    (
        Dimensie(
            "gezo",
            "Gezondheid",
            "Tel je het personeel met of zonder het HOOP-gebied Gezondheid?",
            (
                {
                    "label": MET_GEZO,
                    "beschrijving": "Met het personeel van geneeskunde, diergeneeskunde en tandheelkunde dat bij de "
                    "universiteit in dienst is; vergelijkbaar vanaf 2006.",
                    "aanbevolen": True,
                },
                {
                    "label": ZONDER_GEZO,
                    "beschrijving": "Zonder dat personeel, zodat de reeks over de tijd vergelijkbaar blijft; zo telt de "
                    "app standaard.",
                },
            ),
            _gezondheid,
        ),
    ),
)
