"""Het profiel prognose en aansluiting op de arbeidsmarkt, ROA (#1308, profiel 7 uit de bijlage van #1304).

Herkenning: arbeidsmarktperspectief, baankansen, baanopeningen, schoolverlaters, SIS, ROA, ITA, of een prognose in een
vraag over de arbeidsmarkt, banen, werk of beroepen. "Prognose" op zich is vaak een studentprognose (DUO): die krijgt dit
profiel niet. Ook wat de SIS meet (werkloos, een vast contract of dienstverband, werk buiten de vakrichting), als de
vraag het over gediplomeerden, afgestudeerden of schoolverlaters heeft (#1608): "hoeveel werklozen" alleen is het niet.
Een ROA-begrip gaat voor instroom en diploma's (`roa_gevraagd`): "hoeveel instroom verwacht het ROA" en "instroom van
schoolverlaters" zijn de prognose, geen instroom in het onderwijs.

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
from .bepaald import MBO_NIVEAU, regio
from .motor import Context, Dimensie, Profiel

_STERK = re.compile(
    r"\b(arbeidsmarktperspectief|arbeidsmarktprognose\w*|baankans\w*|baanperspectie\w*|schoolverlaters|sis|roa)\b",
    re.IGNORECASE,
)
# Een ROA-begrip dat ook in een vraag over instroom of diploma's kan staan; die profielen wijken ervoor (#1608). Los
# "schoolverlaters" telt hier niet: "instroom van vmbo-schoolverlaters in het mbo" is instroom. "ITA" (de indicator
# toekomstig arbeidsmarktperspectief) alleen in hoofdletters.
_ROA_BEGRIP = re.compile(
    r"\b(arbeidsmarktperspectief|arbeidsmarktprognose\w*|baankans\w*|baanperspectie\w*|baanopening\w*|sis|roa|"
    r"instroom van schoolverlaters|buiten (?:hun|de|zijn|haar|het) vakrichting)\b",
    re.IGNORECASE,
)
_ITA = re.compile(r"\bITA\b")
# Wat de SIS meet, bij wie: werkloos, een vast contract of dienstverband, werk buiten de vakrichting van gediplomeerden,
# afgestudeerden of schoolverlaters (#1608).
_SIS_MAAT = re.compile(
    r"\b(werkloo\w*|werkloosheid|vaste? (?:contract\w*|dienstverband\w*|baan|banen)|vakrichting\w*)\b", re.IGNORECASE
)
_VERLATERS = re.compile(r"\b(gediplomeerd\w*|afgestudeerd\w*|schoolverlater\w*)\b", re.IGNORECASE)
_PROGNOSE = re.compile(r"\b(prognose\w*|perspectief|toekomst\w*)\b", re.IGNORECASE)
_ARBEIDSMARKT = re.compile(r"\b(arbeidsmarkt\w*|banen|werk\w*|beroep\w*|vacature\w*)\b", re.IGNORECASE)
_SCHOOLVERLATERS = re.compile(r"\b(schoolverlaters|sis)\b", re.IGNORECASE)
# De instroom van schoolverlaters op de arbeidsmarkt is een deel van de prognose tot 2030, niet wat ze nu doen.
_INSTROOM_VERLATERS = re.compile(r"\binstroom van schoolverlaters\b", re.IGNORECASE)
_VERWACHTING = re.compile(r"\b(\w*prognose\w*|arbeidsmarktperspectief|perspectief|baankans\w*|2030)\b", re.IGNORECASE)
# Een niveau of sector in de vraag; een mbo-niveau in elke schrijfwijze ("mbo-4", "Mbo4", "mbo-niveau 4", #1609).
_NIVEAU = re.compile(r"\b(niveau\w*|opleidingsniveau\w*|bachelor\w*|master\w*|sector\w*)\b", re.IGNORECASE)

_BRONNAAM = re.compile(r"\b(ROA|SIS|UWV|CBS|DUO)\b")

PROGNOSE_2030 = "Prognose van de arbeidsmarkt tot 2030"
SCHOOLVERLATERS = "Wat schoolverlaters nu doen (landelijk)"


def _sis_gevraagd(vraag: str) -> bool:
    """Vraagt de vraag wat de SIS meet, over gediplomeerden of schoolverlaters (#1608)?"""
    return bool(_SIS_MAAT.search(vraag) and _VERLATERS.search(vraag))


def roa_gevraagd(vraag: str) -> bool:
    """Noemt de vraag een ROA-begrip dat voor instroom en diploma's gaat (#1608)? Dan wijken die profielen."""
    return bool(_ROA_BEGRIP.search(vraag) or _ITA.search(vraag) or _sis_gevraagd(vraag))


def _herkent(ctx: Context) -> bool:
    return bool(
        _STERK.search(ctx.vraag)
        or roa_gevraagd(ctx.vraag)
        or (_PROGNOSE.search(ctx.vraag) and _ARBEIDSMARKT.search(ctx.vraag))
    )


def _onderwerp(ctx: Context) -> str | None:
    zonder_instroom = _INSTROOM_VERLATERS.sub(" ", ctx.vraag)
    if _SCHOOLVERLATERS.search(zonder_instroom) or _sis_gevraagd(zonder_instroom):
        return SCHOOLVERLATERS
    return PROGNOSE_2030 if _VERWACHTING.search(ctx.vraag) or _INSTROOM_VERLATERS.search(ctx.vraag) else None


def _regio(ctx: Context) -> str | None:
    """De regio die de vraag noemt. Een instelling in het profiel bepaalt haar niet (ROA kent geen instellingen), en
    een bronnaam met hoofdletters ("ROA", "SIS") is geen plaats."""
    return regio(replace(ctx, vraag=_BRONNAAM.sub("", ctx.vraag), settings={}))


def _indeling(ctx: Context) -> str | None:
    return "" if _NIVEAU.search(ctx.vraag) or MBO_NIVEAU.search(ctx.vraag) or richting_genoemd(ctx) else None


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
