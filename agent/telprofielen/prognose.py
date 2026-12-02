"""Het profiel prognose en aansluiting op de arbeidsmarkt, ROA (#1308, profiel 7 uit de bijlage van #1304).

Herkenning: arbeidsmarktperspectief, baankansen, schoolverlaters, SIS, ROA, of een prognose in een vraag over de
arbeidsmarkt, banen, werk of beroepen. "Prognose" op zich is vaak een studentprognose (DUO): die krijgt dit profiel niet.

Wat de opties betekenen, volgt uit `get_roa_benchmark` (docs/databronnen.md, "ROA"): één aanroep geeft de
schoolverlatersinformatie (SIS) en de prognose tot 2030 naast elkaar, per opleidingsniveau (mbo 2 tot en met 4, bachelor,
master) of voor één opleidingssector.

- **Prognose tot 2030**: de typering per niveau of sector, landelijk of per provincie (12) of arbeidsmarktregio (35).
- **Wat schoolverlaters nu doen** (SIS): werkloosheid, vast dienstverband en werk buiten de vakrichting, alleen landelijk;
  heeft ROA voor een regio geen cijfers, dan staan er de landelijke cijfers en zegt het resultaat dat.
- **Per niveau of per sector**: het argument `sector` van de tool; zonder sector geeft ze alle niveaus.

Bewust niet als optie, uit de bijlage:

- **Per subsector**: voor het ho kent de tool de subsector alleen via het DUO-onderdeel dat de gebruiker noemt
  (`onderdeel`), het is geen keuze naast niveau en sector. Voor het mbo bestaat ze niet.
- **De regio bij de schoolverlaters**: de SIS is alleen landelijk, dus de regio hoort bij de prognose alleen.
"""

from __future__ import annotations

import re
from dataclasses import replace

from .afbakening import richting_genoemd
from .bepaald import regio
from .motor import Context, Dimensie, Profiel

_STERK = re.compile(
    r"\b(arbeidsmarktperspectief|arbeidsmarktprognose\w*|baankans\w*|baanperspectie\w*|schoolverlaters|sis|roa)\b",
    re.IGNORECASE,
)
_PROGNOSE = re.compile(r"\b(prognose\w*|perspectief|toekomst\w*)\b", re.IGNORECASE)
_ARBEIDSMARKT = re.compile(r"\b(arbeidsmarkt\w*|banen|werk\w*|beroep\w*|vacature\w*)\b", re.IGNORECASE)
_SCHOOLVERLATERS = re.compile(r"\b(schoolverlaters|sis)\b", re.IGNORECASE)
_VERWACHTING = re.compile(r"\b(\w*prognose\w*|arbeidsmarktperspectief|perspectief|baankans\w*|2030)\b", re.IGNORECASE)
_NIVEAU = re.compile(r"\b(niveau\w*|opleidingsniveau\w*|bachelor\w*|master\w*|mbo ?[2-4]|sector\w*)\b", re.IGNORECASE)

_BRONNAAM = re.compile(r"\b(ROA|SIS|UWV|CBS|DUO)\b")

PROGNOSE_2030 = "Prognose van de arbeidsmarkt tot 2030"
SCHOOLVERLATERS = "Wat schoolverlaters nu doen (landelijk)"


def _herkent(ctx: Context) -> bool:
    return bool(_STERK.search(ctx.vraag) or (_PROGNOSE.search(ctx.vraag) and _ARBEIDSMARKT.search(ctx.vraag)))


def _onderwerp(ctx: Context) -> str | None:
    if _SCHOOLVERLATERS.search(ctx.vraag):
        return SCHOOLVERLATERS
    return PROGNOSE_2030 if _VERWACHTING.search(ctx.vraag) else None


def _regio(ctx: Context) -> str | None:
    """De regio die de vraag noemt. Een instelling in het profiel bepaalt haar niet (ROA kent geen instellingen), en
    een bronnaam met hoofdletters ("ROA", "SIS") is geen plaats."""
    return regio(replace(ctx, vraag=_BRONNAAM.sub("", ctx.vraag), settings={}))


def _indeling(ctx: Context) -> str | None:
    return "" if _NIVEAU.search(ctx.vraag) or richting_genoemd(ctx) else None


PROGNOSE = Profiel(
    "prognose",
    _herkent,
    (
        Dimensie(
            "onderwerp",
            "Arbeidsmarkt",
            "Wat wil je weten?",
            (
                {
                    "label": PROGNOSE_2030,
                    "beschrijving": "Hoe de arbeidsmarkt voor een opleiding er naar verwachting uitziet (ROA).",
                    "aanbevolen": True,
                },
                {
                    "label": SCHOOLVERLATERS,
                    "beschrijving": "Werkloosheid, vast dienstverband en werk buiten de vakrichting van recente "
                    "schoolverlaters (ROA, SIS).",
                },
            ),
            _onderwerp,
        ),
        Dimensie(
            "indeling",
            "Indeling",
            "Per opleidingsniveau of per sector?",
            (
                {
                    "label": "Per opleidingsniveau",
                    "beschrijving": "Mbo 2, 3 en 4, bachelor en master naast elkaar.",
                    "aanbevolen": True,
                },
                {
                    "label": "Voor één opleidingssector",
                    "beschrijving": "Bijvoorbeeld techniek of zorg; noem de sector bij 'Anders'.",
                },
            ),
            _indeling,
        ),
        Dimensie(
            "regio",
            "Regio",
            "Welke regio?",
            (
                {"label": "Landelijk", "beschrijving": "Eén beeld voor heel Nederland.", "aanbevolen": True},
                {"label": "Per provincie", "beschrijving": "Een van de twaalf provincies."},
                {"label": "Per arbeidsmarktregio", "beschrijving": "Een van de 35 regio's van UWV en ROA."},
            ),
            _regio,
            alleen_bij=("onderwerp", PROGNOSE_2030),
        ),
    ),
)
