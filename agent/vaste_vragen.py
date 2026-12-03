"""De vragen uit code vóór het model, alle samen in één formulier (#348, #1306, #1307).

Plaats, maat en de telvraagprofielen (agent/telprofielen) leveren elk hun open vragen; ze komen in één formulier
(agent/formulier.py), in die volgorde. Een telvraag krijgt de vragen van het profiel dat haar herkent. Een vraag die
zelf een dataset noemt, krijgt niets (#1021): de gebruiker koos de data al. In een gesprek vraagt het profiel niet
opnieuw wat het vorige antwoord met data vastlegde (`vorige`, agent/gespreksafbakening.py, #1353).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .scopevraag import Kaart, maatvraag, noemt_dataset, plaatsvraag
from .telprofielen import profielvragen

if TYPE_CHECKING:
    from .gespreksafbakening import Gespreksafbakening


def vaste_vragen(vraag: str, settings: dict | None = None, vorige: Gespreksafbakening | None = None) -> list[Kaart]:
    """De vragen voor een vraag met open slots, in de volgorde plaats, maat, telvraagprofiel; leeg als code niets te
    vragen heeft."""
    if noemt_dataset(vraag):
        return []
    kaarten = [k for k in (plaatsvraag(vraag, settings), maatvraag(vraag)) if k is not None]
    return [*kaarten, *(profielvragen(vraag, settings, vorige) or [])]
