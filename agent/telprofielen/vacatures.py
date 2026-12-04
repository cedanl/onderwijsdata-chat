"""Het profiel vacatures (#1308, profiel 6 uit de bijlage van #1304).

Herkenning: vacatures, openstaande banen. "Arbeidsmarkt" op zich is geen vacaturevraag: de prognose en wat schoolverlaters
doen staan in prognose.py. De app kent twee vacaturecijfers die niet bij elkaar op te tellen zijn (docs/databronnen.md,
"Wanneer welke tabel"):

- **Openstaande vacatures op een moment** (`get_vacatures`, CBS 83599NED): de stand op de laatste dag van een kwartaal,
  landelijk (NL01, #1390) of per provincie, en per bedrijfstak van de werkgever (SBI-sectie A tot en met S, met het totaal). De tool geeft het
  laatste kwartaal en het gemiddelde van de laatste vier kwartalen, geen reeks.
- **Vacatures die in een jaar ontstonden** (`get_ontstane_vacatures`, CBS 85081NED): een stroom, de som van vier kwartalen,
  landelijk, per beroep (klasse of segment van de BRC 2014) en per jaar vanaf 2018; de tool geeft alle jaren.

Per definitie hoort een eigen uitsplitsing en periode, want de bronnen onderscheiden andere dingen; die vragen hebben
daarom `alleen_bij` op de definitie.

Bewust niet als optie, uit de bijlage:

- **Regio**: de stand geeft het landelijke cijfer (geen provincie, of "Nederland") of één provincie per aanroep; de
  ontstane vacatures zijn alleen landelijk. Een regiovraag met één echte optie is geen vraag: noemt de gebruiker geen
  provincie, dan geeft de tool het landelijke cijfer. Een gemeente of arbeidsmarktregio valt terug op haar provincie, met die melding erbij.
- **Trend voor de stand**: de tool geeft het laatste kwartaal en het gemiddelde, geen reeks per kwartaal.
- **Het UWV-archief** (peildatum mei 2023): alleen bij een historische aanwijzing (mei 2023, de momentopname, Open Match,
  een beroepencluster, of UWV met 2023); het profiel vraagt dan niets. Het woord "UWV" alleen is geen archiefvraag
  (#1299): "Hoeveel vacatures staan er volgens UWV in de zorg?" vraagt naar nu, en krijgt het formulier met de actuele
  CBS-definities. Kiest het model toch het archief, dan zet de app de vaste zin over de actuele CBS-stand bij het
  antwoord (agent/kernzinnen.py).
"""

from __future__ import annotations

import re

from .bepaald import periode
from .motor import Context, Dimensie, Profiel

_VACATURES = re.compile(r"\b(vacature\w*|openstaande banen)\b", re.IGNORECASE)
# Alleen historische aanwijzingen: "uwv" alleen is een actueel geformuleerde vraag (#1299), "2023" alleen een CBS-jaar.
# Een beroepencluster is een UWV-indeling (ook gespeld als "beroepscluster"); CBS kent beroepsklassen en -segmenten.
_ARCHIEF = re.compile(
    r"\b(open match|momentopname|mei 2023|beroep(?:en|s)?cluster\w*)\b|\buwv\b.*\b2023\b|\b2023\b.*\buwv\b",
    re.IGNORECASE | re.DOTALL,
)
_STAND_WOORD = re.compile(r"\b(openstaand\w*|stand|provincie\w*|bedrijfstak\w*|sbi|branche\w*)\b", re.IGNORECASE)
_ONTSTAAN_WOORD = re.compile(r"\b(ontstaan|ontstane|ontstonden|ontstaat|nieuwe vacatures|beroep\w*)\b", re.IGNORECASE)
_BEDRIJFSTAK = re.compile(r"\b(bedrijfstak\w*|sbi|branche\w*|sector\w*|totaal)\b", re.IGNORECASE)
_BEROEP = re.compile(r"\b(beroep\w*|totaal)\b", re.IGNORECASE)
_KWARTAAL = re.compile(r"\b(kwartaal|kwartalen|q[1-4])\b", re.IGNORECASE)

STAND = "Openstaande vacatures op een moment"
ONTSTAAN = "Vacatures die in een jaar ontstonden"


def _herkent(ctx: Context) -> bool:
    return bool(_VACATURES.search(ctx.vraag))


def is_archiefvraag(vraag: str) -> bool:
    """Vraagt de vraag naar het UWV-archief (mei 2023, de momentopname, Open Match, een beroepencluster)? (#1299)"""
    return bool(_ARCHIEF.search(vraag))


def _definitie(ctx: Context) -> str | None:
    """Het label dat de vraag al kiest; "" voor het UWV-archief, dat de app alleen op een vraag naar mei 2023 toont."""
    if is_archiefvraag(ctx.vraag):
        return ""
    if _ONTSTAAN_WOORD.search(ctx.vraag):
        return ONTSTAAN
    return STAND if _STAND_WOORD.search(ctx.vraag) else None


def _bedrijfstak(ctx: Context) -> str | None:
    return "" if _BEDRIJFSTAK.search(ctx.vraag) else None


def _beroep(ctx: Context) -> str | None:
    return "" if _BEROEP.search(ctx.vraag) else None


def _kwartaal(ctx: Context) -> str | None:
    return "" if _KWARTAAL.search(ctx.vraag) else periode(ctx)


VACATURES = Profiel(
    "vacatures",
    _herkent,
    (
        Dimensie(
            "vacatures",
            "Vacatures",
            "Wat bedoel je met vacatures?",
            (
                {
                    "label": STAND,
                    "beschrijving": "Wat er op de laatste dag van een kwartaal openstond, per provincie (CBS).",
                    "aanbevolen": True,
                },
                {
                    "label": ONTSTAAN,
                    "beschrijving": "Alle vacatures die in een jaar ontstonden, landelijk per beroep (CBS). "
                    "Niet op te tellen bij de openstaande vacatures.",
                },
            ),
            _definitie,
        ),
        Dimensie(
            "uitsplitsing_stand",
            "Uitsplitsing",
            "Waarnaar splits je de openstaande vacatures?",
            (
                {"label": "Per bedrijfstak", "beschrijving": "De bedrijfstak van de werkgever.", "aanbevolen": True},
                {"label": "Alleen het totaal"},
            ),
            _bedrijfstak,
            alleen_bij=("vacatures", STAND),
        ),
        Dimensie(
            "uitsplitsing_ontstaan",
            "Uitsplitsing",
            "Waarnaar splits je de ontstane vacatures?",
            (
                {"label": "Per beroep", "beschrijving": "Beroepsklassen en -segmenten.", "aanbevolen": True},
                {"label": "Alleen het totaal"},
            ),
            _beroep,
            alleen_bij=("vacatures", ONTSTAAN),
        ),
        Dimensie(
            "periode_stand",
            "Periode",
            "Welke periode?",
            (
                {"label": "Laatste kwartaal", "beschrijving": "Het jongste kwartaal met cijfers.", "aanbevolen": True},
                {"label": "Gemiddelde van de laatste 4 kwartalen"},
            ),
            _kwartaal,
            alleen_bij=("vacatures", STAND),
        ),
        Dimensie(
            "periode_ontstaan",
            "Periode",
            "Welk jaar?",
            (
                {"label": "Laatste jaar", "beschrijving": "Het nieuwste jaar met cijfers.", "aanbevolen": True},
                {"label": "Alle jaren als trend", "beschrijving": "Eén cijfer per jaar, vanaf 2018."},
            ),
            periode,
            alleen_bij=("vacatures", ONTSTAAN),
        ),
    ),
)
