"""Diploma's na 3 jaar per eerstejaars van een mbo-instelling, zoals op het dashboard Mijn instelling, in de chat.

"Wat is het rendement van onze instelling?" had in de chat geen bron per mbo-instelling met deze maat: alleen het
dashboard laadde haar (`data.dashboards.rendement.load_dashboard_rendement`). Deze tool vraagt dezelfde lader zonder het
jaardocument van DUO (`load_cohortrendement`, #1537; dat geeft get_mbo_indicatoren), dus dezelfde verhouding per
cohort, dezelfde definitie en hetzelfde regiogemiddelde; ze rekent zelf niets. De peers zelf blijven uit het resultaat
(alleen het gemiddelde), zodat de context klein blijft.

Een hbo- of wo-instelling krijgt geen getal, alleen de reden van de lader; een onbekende naam het `gevonden: False`
van de lader; een DUO-storing (`BronNietBeschikbaar`) een gewone foutmelding (tools/fouten.py), nooit een getal.
"""

import json

from . import fouten, schemas
from .buiten_de_bron import ALLEEN_AANBIEDEN

BRONNAAM = "DUO"
# De bestanden van teller en noemer eerst in de bronregel; de andere (de instelling vinden, het regiogemiddelde) daarna.
_TELLER_NOEMER = ("instromende-mbo-studenten", "gediplomeerde-mbo-studenten")
_MAATNAAM = "diploma's na 3 jaar per eerstejaars, zoals op het dashboard Mijn instelling"
# Uit de lader zoals hij is: de verhoudingen, de definitie, het regiogemiddelde, het bronblok en de jaarsoorten.
_VELDEN = (
    "instelling",
    "gevonden",
    "type",
    "laatste_jaar",
    "definitie",
    "rendement_per_jaar",
    "weggelaten",
    "benchmark_label",
    "benchmark_populatie",
    "benchmark_rendement",
    "benchmark_n_per_jaar",
    "perioden",
    "bronnen",
    "niet_beschikbaar",
)
NOOT = (
    "Dit is een ruwe verhouding, geen cohortrendement: DUO volgt geen studenten, dus de diploma's zijn niet die van dit "
    "cohort. Teller en noemer zijn ondergrenzen: DUO laat cellen met 1 tot en met 4 studenten leeg. Een cohort is het "
    "schooljaar van de eerstejaars; de diploma's zijn die van drie jaar later. Neem de verhoudingen, de definitie en het "
    "regiogemiddelde letterlijk over (als percentage: de verhouding keer honderd) en reken verder niet zelf. Het is niet "
    "het diplomaresultaat van get_mbo_indicatoren: zet ze niet naast elkaar als dezelfde maat. Noem een cohort in "
    "`weggelaten` met zijn reden, zonder getal. De peers zelf staan niet in dit resultaat: vergelijk alleen met het "
    "regiogemiddelde en zijn label."
)
_NOOT_GAT = (
    " Een onderdeel in `niet_beschikbaar` laadde nu niet: zeg dat, en noem geen getal voor wat daardoor ontbreekt."
)


def bronregel(bronnen: list[dict]) -> str:
    """De bronregel onder het antwoord: DUO, de bestanden met hun peilmoment uit het bronblok ("versie van 08-04-2026",
    bij de gediplomeerden "peildatum 1 oktober 2025") en de maat."""
    volgorde = sorted(
        bronnen,
        key=lambda b: _TELLER_NOEMER.index(b.get("dataset")) if b.get("dataset") in _TELLER_NOEMER else 2,
    )
    delen = []
    for blok in volgorde:
        titel = str(blok.get("titel") or blok.get("dataset") or "")
        delen.append(f"{titel}, {blok['peilmoment']}" if blok.get("peilmoment") else titel)
    bestanden = "; ".join(d for d in delen if d)
    return f"{BRONNAAM} · {bestanden}: {_MAATNAAM}" if bestanden else f"{BRONNAAM} · {_MAATNAAM}"


def _json(uit: dict) -> str:
    return json.dumps(uit, ensure_ascii=False, default=str)


def get_rendement_mbo(instelling: str) -> str:
    """Diploma's na 3 jaar per eerstejaars van een mbo-instelling, per cohort, met definitie en regiogemiddelde."""
    naam = str(instelling or "").strip()[: schemas.MAX_NAAM_TEKENS]
    if not naam:
        return "Geef de mbo-instelling (officiële naam of alias), bijvoorbeeld de profielinstelling."
    # De dashboards pas bij aanroep laden: tools/__init__.py laadt deze tool, en de dashboards gebruiken hulpmodules van
    # tools. Bovenaan maakte de import een cyclus die faalde als een dashboardmodule als eerste werd geladen (#1681).
    from data.dashboards import lading, rendement

    try:
        geladen = rendement.load_cohortrendement(naam)
    except lading.BronNietBeschikbaar as e:
        return fouten.melding(
            fouten.Fout.BRON_ONBEREIKBAAR,
            f"{BRONNAAM}: {e} Geen rendement, dus noem geen getal.{fouten.NIET_BEREIKBAAR}",
        )
    if not geladen.get("gevonden"):
        return _json(
            {
                "instelling": geladen.get("instelling", naam),
                "gevonden": False,
                "melding": (
                    f"Onbekende instelling {naam!r}: de DUO-bestanden van het dashboard kennen haar niet als mbo-, "
                    "hbo- of wo-instelling. Geen gok en geen getal; controleer de naam, bijvoorbeeld met "
                    "get_rio_instelling."
                ),
            }
        )
    if geladen.get("type") != "mbo":
        return _json(
            {
                "instelling": geladen.get("instelling", naam),
                "gevonden": True,
                "type": geladen.get("type"),
                "geen_rendement": geladen.get("geen_rendement"),
                "noot": f"Noem geen rendement voor deze instelling. {ALLEEN_AANBIEDEN}",
            }
        )
    uit = {veld: geladen[veld] for veld in _VELDEN if veld in geladen}
    uit["bron"] = {"regel": bronregel(geladen.get("bronnen") or [])}
    uit["noot"] = NOOT + (_NOOT_GAT if geladen.get("niet_beschikbaar") else "")
    return _json(uit)
