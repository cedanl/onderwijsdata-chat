"""De vragen uit code vóór het model, alle samen in één formulier (#348, #1306, #1307, #1378).

Plaats, maat en de telvraagprofielen (agent/telprofielen) leveren elk hun open vragen; ze komen in één formulier
(agent/formulier.py), in die volgorde. Een telvraag krijgt de vragen van het profiel dat haar herkent. Herkent een
profiel de vraag, dan vervalt de maatkaart: de dimensies van het profiel leggen de maat al vast, en een catalogusrecord
ernaast spreekt het profiel tegen (#1378); dat geldt ook als het profiel niets meer te vragen heeft. Een vraag die
zelf een dataset noemt, krijgt niets (#1021): de gebruiker koos de data al.
"""

from __future__ import annotations

from .scopevraag import Kaart, maatvraag, noemt_dataset, plaatsvraag
from .telprofielen import profielvragen


def vaste_vragen(vraag: str, settings: dict | None = None) -> list[Kaart]:
    """De vragen voor een vraag met open slots, in de volgorde plaats, maat, telvraagprofiel; leeg als code niets te
    vragen heeft. Herkent een profiel de vraag, dan is er geen maatkaart: plaats, dan het profiel."""
    if noemt_dataset(vraag):
        return []
    profiel = profielvragen(vraag, settings)
    # Een lege lijst is een profiel zonder open vragen, geen vraag zonder profiel: ook dan geen maatkaart.
    maat = maatvraag(vraag) if profiel is None else None
    kaarten = [k for k in (plaatsvraag(vraag, settings), maat) if k is not None]
    return [*kaarten, *(profiel or [])]
