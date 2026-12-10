"""De vorm van een rapport: Kort of Uitgebreid (#997, besluit 09-12-2026).

De gebruiker kiest de vorm in de rapportdialoog; de functie uit het profiel vult daar alleen de beginkeuze in
(frontend/src/rapportvorm.js). De server leest de functie niet: hij krijgt de gekozen vorm in het verzoek
`generate_report` (`vorm`), en zonder veld geldt Uitgebreid, het rapport van vóór deze keuze.

De vorm leeft in code. Welke secties er zijn en in welke volgorde regelt de rapportopbouw (frontend/src/reportHtml.js,
en de Word- en Markdown-export die het rapport uit die HTML lezen); het model krijgt per vorm alleen een regel over de
lengte van zijn tekst (`lengteregel`). Beide vormen hebben dezelfde onderdelen die tegen een verkeerde conclusie
beschermen: bronnen, voorbehouden, definities en verantwoording, en dezelfde controles (`agent/report_checks.py`).
Kort zet ze compact achteraan; het laat niets weg.
"""

from __future__ import annotations

from core.errors import Gebruikersfout

KORT = "kort"
UITGEBREID = "uitgebreid"
VORMEN = (KORT, UITGEBREID)
STANDAARD = UITGEBREID

ONBEKENDE_VORM = "Kies als vorm van het rapport Kort of Uitgebreid."

# Alleen de lengte van de modeltekst; secties, volgorde en figuren regelt de code.
_LENGTE = {
    KORT: (
        "## Lengte\n\nDe lezer wil de kern in één oogopslag: houd elke toelichting op één zin en de conclusie op "
        "hoogstens drie korte zinnen, met de belangrijkste getallen."
    ),
    UITGEBREID: (
        "## Lengte\n\nDe lezer wil de onderbouwing kunnen volgen: geef per toelichting 2-3 zinnen en een conclusie van "
        "2-4 zinnen, met de getallen en perioden."
    ),
}


def kies_vorm(waarde: object) -> str:
    """De vorm uit het verzoek: `kort` of `uitgebreid`; zonder waarde (None) Uitgebreid. Iets anders wordt geweigerd
    (`Gebruikersfout`): een onbekende vorm stil vervangen gaf een ander rapport dan de gebruiker koos."""
    if waarde is None:
        return STANDAARD
    if isinstance(waarde, str) and waarde in VORMEN:
        return waarde
    raise Gebruikersfout(ONBEKENDE_VORM)


def lengteregel(vorm: str) -> str:
    """De lengte-instructie voor het rapportmodel bij deze vorm."""
    return _LENGTE[vorm]
