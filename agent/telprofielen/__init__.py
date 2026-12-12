"""De vaste telvraagprofielen (#1304, #1307, #1308): per maat een lijst dimensies, alleen wat nog open staat.

`profielvragen(vraag, settings)` kiest het profiel dat bij de vraag past en geeft de vragen die de vraag en het profiel
van de gebruiker nog open laten; None als geen profiel past. De motor staat in motor.py, wat een vraag al vastlegt in
bepaald.py, elk profiel in een eigen bestand. Een nieuw profiel komt in `PROFIELEN`: het specifiekste eerst, want de
eerste die de vraag herkent, wint ("eerstejaars studenten" is instroom, niet studenten).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..scopevraag import _VERKLARING, Kaart
from .diplomas import DIPLOMAS
from .instroom import INSTROOM
from .motor import Context, Profiel, vragen
from .personeel import PERSONEEL
from .prognose import PROGNOSE
from .studenten import STUDENTEN
from .uitval import UITVAL
from .vacatures import VACATURES

if TYPE_CHECKING:
    from ..gespreksafbakening import Gespreksafbakening

# De volgorde bepaalt welk profiel een vraag krijgt: uitval staat eerst, want "hoeveel eerstejaars vallen uit" vraagt
# uitval, geen instroom (#1369), en voor prognose, want "voortijdig schoolverlaters" is geen "schoolverlaters"; personeel
# staat erna en voor de tellingen van studenten (#1356): "hoeveel medewerkers" telt geen studenten;
# instroom en vacatures noemen een eigen woord ("eerstejaars", "vacatures") dat ook in een telling van studenten of
# diploma's kan staan, behalve in de mbo-maat "diploma's na 3 jaar per eerstejaars", die instroom overslaat (#1465);
# instroom wijkt voor een ROA-begrip (ROA, ITA, baanopeningen, "instroom van schoolverlaters", #1608), want dan is het de
# instroom op de arbeidsmarkt; prognose staat voor diploma's ("arbeidsmarktperspectief van afgestudeerden", "hoeveel
# gediplomeerden zijn werkloos", #1608); studenten is het laatste, de telling van personen waar geen ander woord bij
# staat.
PROFIELEN: tuple[Profiel, ...] = (UITVAL, PERSONEEL, INSTROOM, VACATURES, PROGNOSE, DIPLOMAS, STUDENTEN)


def kies(ctx: Context) -> Profiel | None:
    """Het eerste profiel dat de vraag herkent."""
    return next((p for p in PROFIELEN if p.herkent(ctx)), None)


def profielvragen(
    vraag: str, settings: dict | None = None, vorige: Gespreksafbakening | None = None
) -> list[Kaart] | None:
    """De open vragen van het profiel dat bij de vraag past; een lege lijst als alles al vastligt; None zonder profiel.

    `vorige`: waarop het vorige antwoord met data in dit gesprek rustte (#1353); wat het vastlegde, vraagt het profiel
    niet opnieuw, tenzij de vraag zelf iets anders noemt."""
    # Een waarom-vraag zoekt een verklaring, geen aantal: de dimensies van een telling bakenen haar niet af (#1049).
    if _VERKLARING.search(vraag):
        return None
    ctx = Context(vraag, settings or {}, vorige)
    profiel = kies(ctx)
    return None if profiel is None else vragen(profiel, ctx)
