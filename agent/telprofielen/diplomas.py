"""Het profiel diploma's en rendement, ho en mbo (#1308, profiel 4 uit de bijlage van #1304; termijn #1333, #1334).

Herkenning: rendement, diplomarendement, slagingspercentage, slagen, studiesucces, "halen hun diploma", of een telling
(hoeveel, aantal, percentage, aandeel) van diploma's, gediplomeerden of afgestudeerden. "Hoeveel diploma's" vraagt een
aantal: dan valt de definitie weg; "hoeveel studenten halen hun diploma" vraagt een rendement. Voor dit profiel staan
instroom, vacatures, uitval en prognose, dus "gediplomeerden zonder baan" of "afgestudeerden zonder vacature" gaat
daarheen.

Wat de opties betekenen, volgt uit wat de app kan laden. Er is geen vast recept (tools/maten.py) voor diploma's: ze
komen uit de bronnen zelf, en elke optie hieronder is aan een dimensie van die bron gecontroleerd.

- **Onderwijs** (de sector): hoger onderwijs of mbo. Samen kan niet: het rendement verschilt per sector, zie hieronder.
- **Ho, aantal diploma's in dat jaar**: DUO p04hogdipl per instelling (kolom `DIPLOMAJAAR`) of CBS 85424NED landelijk.
- **Ho, rendement na 4, 5 of 7 jaar**: de CBS-cohorten van bachelorstarters in het ho (83282NED, hbo en wo samen;
  83286NED en 83285NED per sector). `Peilmoment` loopt van 1 tot en met 9 jaar na de start, `Startjaar` is elk tweede
  jaar (2008 tot en met 2022). Alleen landelijk: DUO volgt geen studenten (docs/dashboards.md), dus er is geen
  rendement per instelling, en een rendementsvraag krijgt geen vraag naar de regio.
- **Termijn**: een rendementsvraag aan het ho krijgt de termijn als eigen vraag (na 4, 5 of 7 jaar; 5 aanbevolen).
  Noemt de vraag hem ("na 5 jaar"), dan ligt hij vast, en dat is geen periode: het jaar wordt nog gevraagd.
- **Mbo, aantal diploma's in dat jaar**: CBS 85356NED landelijk (mbo-niveau, leerweg, regio) of DUO
  gediplomeerde-mbo-studenten per instelling.
- **Mbo, diplomaresultaat**: DUO's indicator per instelling (`get_mbo_indicatoren`): het aandeel met een diploma onder
  de deelnemers die de instelling in het jaar verlieten, naast de vergelijkingsgroep, drie schooljaren; entree telt
  niet mee. Het is geen rendement van starters: de verlaters van het jaar zijn andere deelnemers. Bij een
  rendementsvraag aan het mbo is dit de aanbevolen optie.
- **Soort diploma, ho**: de dimensie `Diplomasoort` van CBS 85424NED (associate degree, bachelor, master) en
  `SOORT_DIPLOMA` in DUO.
- **Mbo-niveau**: de dimensie `Niveau` van CBS 85356NED (niveau 2, 3 en 4; ook entree, die staat bij "Anders").
- **Regio**: per instelling bij de DUO-telling en het diplomaresultaat, de woonplaats van de student bij CBS 85702NED
  (ho) of 85356NED (mbo).

Na de keuze noemt de Uitgangspunt-regel wat het cijfer is (`uitgangspunt_delen`, agent/uitgangspunt.py): bij het ho
landelijk en bachelorstarters, bij het mbo dat het diplomaresultaat geen rendement van starters is.

Bewust niet als optie, uit de bijlage:

- **Diploma binnen nominale tijd**: alleen per opleiding in de Studiekeuzedatabase (diplomarendement binnen de
  nominale duur plus een jaar), en die staat achter een sleutel (`get_studiekeuze`); geen cijfer per instelling of
  landelijk.
- **Een mbo-rendement van starters**: de CBS-cohorttabellen voor het mbo zijn gearchiveerd (84319NED en andere); het
  diplomaresultaat is wat de app kent.
- **De termijn als aparte vraag bij een vraag zonder rendement**: vraagt de gebruiker niet naar een rendement ("het
  aandeel gediplomeerden"), dan zit na hoeveel jaar in de opties van `diploma_ho`, zodat er geen vraag bijkomt die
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
# Een rendement: ook slagen, studiesucces en "halen hun diploma" (#1334). "Hoeveel diploma's werden uitgereikt?" blijft
# een aantal.
_RENDEMENT = re.compile(
    r"\b(rendement\w*|diplomarendement\w*|slaging\w*|slagen|slaag\w*|geslaagd\w*|studiesucces\w*|study success|"
    r"(?:be)?ha(?:len|alt) (?:\w+ ){0,2}diploma\w*)\b",
    re.IGNORECASE,
)
_DIPLOMARESULTAAT = re.compile(r"\b(diplomaresultaat|jaarresultaat)\b", re.IGNORECASE)
_SOORT = re.compile(r"\b(bachelor\w*|master\w*|associate degree|ad-\w+|doctoraal)\b", re.IGNORECASE)
_NIVEAU = re.compile(r"\b(niveau ?[1-4]|entree\w*|mbo ?[1-4])\b", re.IGNORECASE)
# Een termijn die de vraag noemt: "na 5 jaar", "binnen vijf jaar".
_TERMIJN = re.compile(r"\b(?:na|binnen) (\d+|een|twee|drie|vier|vijf|zes|zeven|acht|negen|tien) jaar\b", re.IGNORECASE)

AANTAL = "Aantal diploma's in dat jaar"
RENDEMENT_4 = "Rendement na 4 jaar"
RENDEMENT_5 = "Rendement na 5 jaar"
RENDEMENT_7 = "Rendement na 7 jaar"
DIPLOMARESULTAAT = "Diplomaresultaat: het deel van de verlaters met een diploma"
_TERMIJNEN = {
    "4": RENDEMENT_4,
    "vier": RENDEMENT_4,
    "5": RENDEMENT_5,
    "vijf": RENDEMENT_5,
    "7": RENDEMENT_7,
    "zeven": RENDEMENT_7,
}

# Wat het cijfer is, voor de Uitgangspunt-regel na de keuze (agent/uitgangspunt.py).
UITGANGSPUNT_HO = "ho-rendement: landelijk, bachelorstarters"
UITGANGSPUNT_MBO = "diplomaresultaat: geen rendement van starters"


def _herkent(ctx: Context) -> bool:
    return bool(_RENDEMENT.search(ctx.vraag) or (_TELLING.search(ctx.vraag) and _DIPLOMA.search(ctx.vraag)))


def _rendement_gevraagd(ctx: Context) -> bool:
    return bool(_RENDEMENT.search(ctx.vraag))


def _aantal_gevraagd(ctx: Context) -> bool:
    return bool(_AANTAL.search(ctx.vraag) and _DIPLOMA.search(ctx.vraag)) and not _rendement_gevraagd(ctx)


def _definitie_ho(ctx: Context) -> str | None:
    """Een rendement vraagt de termijn (hieronder), een aantal niets: alleen een kale vraag kiest hier."""
    return "" if _rendement_gevraagd(ctx) or _aantal_gevraagd(ctx) else None


def _termijn(ctx: Context) -> str | None:
    """Alleen een rendement kent een termijn; noemt de vraag hem, dan ligt hij vast (het label, of "" buiten 4, 5, 7)."""
    if not _rendement_gevraagd(ctx):
        return ""
    if m := _TERMIJN.search(ctx.vraag):
        return _TERMIJNEN.get(m.group(1).lower(), "")
    return None


def _definitie_mbo(ctx: Context) -> str | None:
    """Een rendement blijft open: het mbo kent geen rendement van starters, wel het diplomaresultaat (aanbevolen)."""
    return "" if _DIPLOMARESULTAAT.search(ctx.vraag) or _aantal_gevraagd(ctx) else None


def _aanbeveling_mbo(ctx: Context) -> str | None:
    return DIPLOMARESULTAAT if _rendement_gevraagd(ctx) else None


def _regio(ctx: Context) -> str | None:
    """Een rendement legt de regio vast: het ho-rendement is landelijk, het diplomaresultaat per instelling."""
    return "" if _rendement_gevraagd(ctx) or _DIPLOMARESULTAAT.search(ctx.vraag) else regio(ctx)


def _soort(ctx: Context) -> str | None:
    """Een rendement telt geen soort diploma: de keuze hoort alleen bij het aantal."""
    return "" if _SOORT.search(ctx.vraag) or _rendement_gevraagd(ctx) else None


def _niveau(ctx: Context) -> str | None:
    """Het mbo-niveau hoort alleen bij het aantal: een rendement of diplomaresultaat telt alle niveaus."""
    return "" if _NIVEAU.search(ctx.vraag) or _rendement_gevraagd(ctx) or _DIPLOMARESULTAAT.search(ctx.vraag) else None


def _rendement(label: str, jaren: int, aanbevolen: bool = False) -> dict:
    optie = {
        "label": label,
        "beschrijving": f"Welk deel van de bachelorstarters van één jaar na {jaren} jaar een ho-diploma heeft: "
        "landelijk, hbo en wo samen, uit de CBS-cohorten; niet per instelling.",
    }
    return {**optie, "aanbevolen": True} if aanbevolen else optie


def uitgangspunt_delen(vraag: str) -> list[str]:
    """Wat een rendement is, voor de Uitgangspunt-regel: `vraag` is de vraag met de gekozen opties.

    Een termijn bij een rendement is het ho-rendement (landelijk, bachelorstarters); het diplomaresultaat van het mbo is
    geen rendement van starters. Een aantal diploma's krijgt niets."""
    ctx = Context(vraag)
    uit = []
    if _rendement_gevraagd(ctx) and _TERMIJN.search(vraag):
        uit.append(UITGANGSPUNT_HO)
    if re.search(r"\bdiplomaresultaat\b", vraag, re.IGNORECASE):
        uit.append(UITGANGSPUNT_MBO)
    return uit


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
            "termijn",
            "Termijn",
            "Na hoeveel jaar tel je het rendement?",
            (_rendement(RENDEMENT_4, 4), _rendement(RENDEMENT_5, 5, aanbevolen=True), _rendement(RENDEMENT_7, 7)),
            _termijn,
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
            aanbeveling=_aanbeveling_mbo,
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
            "Mbo-niveau",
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
