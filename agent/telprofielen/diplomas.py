"""Het profiel diploma's en rendement, ho en mbo (#1308, profiel 4 uit de bijlage van #1304).

Herkenning: rendement, diplomarendement, slagingspercentage, of een telling (hoeveel, aantal, percentage, aandeel) van
diploma's, gediplomeerden of afgestudeerden. "Hoeveel diploma's" vraagt een aantal: dan valt de definitie weg. Voor dit profiel staan instroom, vacatures, uitval en prognose, dus
"gediplomeerden zonder baan" of "afgestudeerden zonder vacature" gaat daarheen.

Wat de opties betekenen, volgt uit wat de app kan laden. Er is geen vast recept (tools/maten.py) voor diploma's: ze
komen uit de bronnen zelf, en elke optie hieronder is aan een dimensie van die bron gecontroleerd.

- **Onderwijs**: hoger onderwijs of mbo. Samen kan niet: het rendement verschilt per sector, zie hieronder.
- **Ho, aantal diploma's in dat jaar**: DUO p04hogdipl per instelling (kolom `DIPLOMAJAAR`) of CBS 85424NED landelijk.
- **Ho, rendement na 4, 5 of 7 jaar**: de CBS-cohorten van starters in het ho (83282NED, hbo en wo samen; 83286NED en
  83285NED per sector). `Peilmoment` loopt van 1 tot en met 9 jaar na de start, `Startjaar` is elk tweede jaar
  (2008 tot en met 2022). Alleen landelijk: DUO volgt geen studenten (docs/dashboards.md), dus er is geen
  rendement per instelling.
- **Mbo, aantal diploma's in dat jaar**: CBS 85356NED landelijk (niveau, leerweg, regio) of DUO
  gediplomeerde-mbo-studenten per instelling.
- **Mbo, diplomaresultaat**: DUO's indicator per instelling (`get_mbo_indicatoren`): het aandeel met een diploma onder
  de deelnemers die de instelling in het jaar verlieten, naast de vergelijkingsgroep, drie schooljaren; entree telt
  niet mee. Het is geen rendement van starters: de verlaters van het jaar zijn andere deelnemers.
- **Soort diploma, ho**: de dimensie `Diplomasoort` van CBS 85424NED (associate degree, bachelor, master) en
  `SOORT_DIPLOMA` in DUO.
- **Niveau, mbo**: de dimensie `Niveau` van CBS 85356NED (niveau 2, 3 en 4; ook entree, die staat bij "Anders").
- **Regio**: per instelling bij de DUO-telling en het diplomaresultaat, de woonplaats van de student bij CBS 85702NED
  (ho) of 85356NED (mbo).

Bewust niet als optie, uit de bijlage:

- **Diploma binnen nominale tijd**: alleen per opleiding in de Studiekeuzedatabase (diplomarendement binnen de
  nominale duur plus een jaar), en die staat achter een sleutel (`get_studiekeuze`); geen cijfer per instelling of
  landelijk.
- **Een mbo-rendement van starters**: de CBS-cohorttabellen voor het mbo zijn gearchiveerd (84319NED en andere); het
  diplomaresultaat is wat de app kent.
- **Het cohort als aparte vraag**: na hoeveel jaar zit in de optie van het rendement, zodat er geen vraag bijkomt die
  afhangt van een vraag die zelf voorwaardelijk is (`alleen_bij` kent één niveau).
"""

from __future__ import annotations

import re

from .bepaald import HO, MBO, periode, regio, sector
from .motor import Context, Dimensie, Profiel
from .opties import PERIODE, regio_van_studenten

_TELLING = re.compile(r"\b(hoeveel|aantal(?:len)?|percentage|aandeel)\b", re.IGNORECASE)
_DIPLOMA = re.compile(r"\b(\w*diploma\w*|gediplomeerd\w*|afgestudeerd\w*)\b", re.IGNORECASE)
# "Hoeveel diploma's" vraagt een aantal, geen rendement: dan hoeft de definitie niet gevraagd.
_AANTAL = re.compile(r"\b(hoeveel|aantal(?:len)?)\b", re.IGNORECASE)
_RENDEMENT = re.compile(r"\b(rendement\w*|diplomarendement\w*|slagingspercentage\w*|slagingskans\w*)\b", re.IGNORECASE)
_DIPLOMARESULTAAT = re.compile(r"\b(diplomaresultaat|jaarresultaat)\b", re.IGNORECASE)
_SOORT = re.compile(r"\b(bachelor\w*|master\w*|associate degree|ad-\w+|doctoraal)\b", re.IGNORECASE)
_NIVEAU = re.compile(r"\b(niveau ?[1-4]|entree\w*|mbo ?[1-4])\b", re.IGNORECASE)

AANTAL = "Aantal diploma's in dat jaar"
RENDEMENT_4 = "Rendement na 4 jaar"
RENDEMENT_5 = "Rendement na 5 jaar"
RENDEMENT_7 = "Rendement na 7 jaar"
DIPLOMARESULTAAT = "Diplomaresultaat: het deel van de verlaters met een diploma"


def _herkent(ctx: Context) -> bool:
    return bool(_RENDEMENT.search(ctx.vraag) or (_TELLING.search(ctx.vraag) and _DIPLOMA.search(ctx.vraag)))


def _aantal_gevraagd(ctx: Context) -> bool:
    return bool(_AANTAL.search(ctx.vraag) and _DIPLOMA.search(ctx.vraag))


def _definitie_ho(ctx: Context) -> str | None:
    return "" if _RENDEMENT.search(ctx.vraag) or _aantal_gevraagd(ctx) else None


def _definitie_mbo(ctx: Context) -> str | None:
    return "" if _RENDEMENT.search(ctx.vraag) or _DIPLOMARESULTAAT.search(ctx.vraag) or _aantal_gevraagd(ctx) else None


def _regio(ctx: Context) -> str | None:
    """Een rendement legt de regio vast: het ho-rendement is landelijk, het diplomaresultaat per instelling."""
    return "" if _RENDEMENT.search(ctx.vraag) or _DIPLOMARESULTAAT.search(ctx.vraag) else regio(ctx)


def _soort(ctx: Context) -> str | None:
    """Een rendement telt geen soort diploma: de keuze hoort alleen bij het aantal."""
    return "" if _SOORT.search(ctx.vraag) or _RENDEMENT.search(ctx.vraag) else None


def _niveau(ctx: Context) -> str | None:
    return (
        "" if _NIVEAU.search(ctx.vraag) or _RENDEMENT.search(ctx.vraag) or _DIPLOMARESULTAAT.search(ctx.vraag) else None
    )


def _rendement(label: str, jaren: int) -> dict:
    return {
        "label": label,
        "beschrijving": f"Welk deel van de starters van één jaar na {jaren} jaar een ho-diploma heeft. Landelijk, uit de "
        "CBS-cohorten; niet per instelling.",
    }


DIPLOMAS = Profiel(
    "diplomas",
    _herkent,
    (
        Dimensie(
            "sector",
            "Onderwijs",
            "Diploma's in welk onderwijs?",
            (
                {"label": HO, "beschrijving": "Hogescholen en universiteiten.", "aanbevolen": True},
                {"label": MBO, "beschrijving": "Roc's en andere mbo-instellingen."},
            ),
            sector,
        ),
        Dimensie(
            "diploma_ho",
            "Diploma's",
            "Wat wil je weten?",
            (
                {
                    "label": AANTAL,
                    "beschrijving": "Gediplomeerden per studiejaar, per instelling (DUO) of landelijk (CBS).",
                    "aanbevolen": True,
                },
                _rendement(RENDEMENT_4, 4),
                _rendement(RENDEMENT_5, 5),
                _rendement(RENDEMENT_7, 7),
            ),
            _definitie_ho,
            alleen_bij=("sector", HO),
        ),
        Dimensie(
            "diploma_mbo",
            "Diploma's",
            "Wat wil je weten?",
            (
                {
                    "label": AANTAL,
                    "beschrijving": "Gediplomeerden per studiejaar, landelijk (CBS) of per instelling (DUO).",
                    "aanbevolen": True,
                },
                {
                    "label": DIPLOMARESULTAAT,
                    "beschrijving": "Per mbo-instelling, naast de vergelijkingsgroep (DUO). Geen rendement van starters; "
                    "entree telt niet mee.",
                },
            ),
            _definitie_mbo,
            alleen_bij=("sector", MBO),
        ),
        Dimensie(
            "soort",
            "Soort diploma",
            "Welk soort diploma telt mee bij het aantal?",
            (
                {"label": "Alle diploma's samen", "aanbevolen": True},
                {"label": "Bachelor"},
                {"label": "Master"},
                {"label": "Associate degree", "beschrijving": "Het hbo-diploma van twee jaar."},
            ),
            _soort,
            alleen_bij=("sector", HO),
        ),
        Dimensie(
            "niveau",
            "Niveau",
            "Welk mbo-niveau telt mee bij het aantal?",
            (
                {"label": "Alle niveaus samen", "aanbevolen": True},
                {"label": "Niveau 4"},
                {"label": "Niveau 3"},
                {"label": "Niveau 2"},
            ),
            _niveau,
            alleen_bij=("sector", MBO),
        ),
        Dimensie("periode", "Periode", "Welk jaar?", PERIODE, periode),
        Dimensie(
            "regio",
            "Regio",
            "Waar tel je de diploma's?",
            regio_van_studenten(
                "Eén cijfer per instelling (DUO), ook voor het diplomaresultaat; het ho-rendement bestaat alleen landelijk."
            ),
            _regio,
        ),
    ),
)
