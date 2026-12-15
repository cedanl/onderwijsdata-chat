"""De soort antwoord van een beurt: welke velden onder het antwoord mogen komen.

De beurt bepaalt de soort één keer, waar ze de tekst kiest (`agent.run._eindtekst`, `agent.run._vast_vooraf`), en
geeft die mee als `Eindtekst`: een tekst die zijn soort draagt. Bronnen, controles, het hoofdgetal, de vaste maat, de
vervolgvragen en het veld `vast` lezen de soort, niet opnieuw de tekst.

Een kale tekst (een aanroep met alleen een tekst) krijgt de soort van de vaste tekst waar hij gelijk aan is, anders
`GEWOON`: zo besliste de app vóór deze soort. Ook een modelantwoord dat precies een vaste zin is, telt zo als die zin.
"""

from enum import Enum
from typing import Self

from .probleem import INGEHOUDEN
from .vaste_antwoorden import (
    PERSOON_ANTWOORD,
    SCOPE_UITLEG,
    SENTINEL_ANTWOORD,
    TERUGREKEN_ANTWOORD,
    VO_ANTWOORD,
    WEIGER_ANTWOORD,
)

# Een lege modelrespons zonder reden van de provider (CH-32): "stuur je vraag opnieuw" helpt dan niet.
LEEG_ANTWOORD = (
    "Het model gaf op deze vraag geen antwoord, ook geen weigering. Opnieuw sturen helpt meestal niet: "
    "formuleer de vraag anders, of stel een vraag over de open onderwijsdata."
)
# Een lege modelrespons die de provider als weigering of filtertreffer afsloot (#1022). Hetzelfde filter raakt
# ook andere vragen dan een codeverzoek, dus de serverbestanden staan er als voorbeeld, niet als reden.
GEWEIGERD_ANTWOORD = (
    "De AI-dienst weigerde deze vraag. Dat gebeurt bijvoorbeeld bij een verzoek om code die de server, zijn "
    "bestanden of zijn instellingen uitleest: zulke code voer ik niet uit. Stel een vraag over de open onderwijsdata."
)


class Antwoordsoort(Enum):
    """Welk soort antwoord de gebruiker krijgt."""

    GEWOON = "gewoon"  # de modeltekst met de regels uit code; ook een vast antwoord dat in geen lijst hieronder staat
    WEIGERING = "weigering"  # WEIGER_ANTWOORD
    SCOPE = "scope"  # SCOPE_UITLEG
    TERUGREKENEN = "terugrekenen"  # TERUGREKEN_ANTWOORD: geen onderdrukte cel terugrekenen (#1469)
    PERSOON = "persoon"  # PERSOON_ANTWOORD
    SENTINEL = "sentinel"  # SENTINEL_ANTWOORD: de betekenis van -1
    VO = "vo"  # VO_ANTWOORD: een vraag over een vo-school
    GEWEIGERD = "geweigerd"  # GEWEIGERD_ANTWOORD: de provider weigerde, zonder tekst
    LEEG = "leeg"  # LEEG_ANTWOORD: het model gaf geen tekst
    INGEHOUDEN = "ingehouden"  # INGEHOUDEN: een harde controle hield het antwoord in

    @staticmethod
    def van(tekst: str) -> "Antwoordsoort":
        """De soort die de beslissing de tekst meegaf (`Eindtekst`); een kale tekst krijgt die van de vaste tekst waar
        hij gelijk aan is, anders `GEWOON`."""
        if isinstance(tekst, Eindtekst):
            return tekst.soort
        return _SOORT_VAN_TEKST.get(tekst, Antwoordsoort.GEWOON)

    @property
    def vast_antwoord(self) -> bool:
        """Een vast antwoord in plaats van de modeltekst: het rust niet op die tekst, dus wat de controle erin vond, staat
        er niet onder (geen `controle`), en het rust niet op de data van de beurt (geen bronnen)."""
        return self in _VASTE_ANTWOORDEN

    @property
    def zonder_bronnen(self) -> bool:
        """Geen bronnen, links, controles, actualiteit, hoofdgetal, vervolgvragen of codeblok: het antwoord rust niet op
        de data van de beurt. Een vast antwoord, en een ingehouden, leeg of door de provider geweigerd antwoord."""
        return self in _ZONDER_BRONNEN

    @property
    def uit_code(self) -> bool:
        """De tekst komt helemaal uit code, zonder model als schrijver: de frontend noemt er geen model onder (`vast`,
        #565). Niet een ingehouden of leeg antwoord: die noemen het model dat het antwoord niet gaf."""
        return self in _UIT_CODE

    @property
    def door_model(self) -> bool:
        """De tekst bevat modeltekst: het veld `ai_generated` (AI Act art. 50, core/ai_markering.py). Alleen een gewoon
        antwoord; een vast, ingehouden, leeg of door de provider geweigerd antwoord is een tekst uit code."""
        return self is Antwoordsoort.GEWOON


# Vaste antwoorden uit code: ze rusten niet op de data van de beurt, dus ook geen bronnen eronder.
# Een weigering komt nu alleen zonder tools (dus zonder bronnen), maar hoort er ook met tools bij.
_VASTE_ANTWOORDEN = frozenset(
    {Antwoordsoort.WEIGERING, Antwoordsoort.SCOPE, Antwoordsoort.TERUGREKENEN, Antwoordsoort.PERSOON}
)
_ZONDER_BRONNEN = frozenset({Antwoordsoort.INGEHOUDEN, Antwoordsoort.LEEG, Antwoordsoort.GEWEIGERD, *_VASTE_ANTWOORDEN})
_UIT_CODE = frozenset({Antwoordsoort.SENTINEL, Antwoordsoort.VO, Antwoordsoort.GEWEIGERD, *_VASTE_ANTWOORDEN})

# De vaste teksten met hun soort, op één plek. Het ho-uitvalantwoord en de scope-uitleg over een tabel met alle niveaus
# staan er niet in: die tellen als gewoon antwoord, zoals vóór deze soort.
_SOORT_VAN_TEKST: dict[str, Antwoordsoort] = {
    WEIGER_ANTWOORD: Antwoordsoort.WEIGERING,
    SCOPE_UITLEG: Antwoordsoort.SCOPE,
    TERUGREKEN_ANTWOORD: Antwoordsoort.TERUGREKENEN,
    PERSOON_ANTWOORD: Antwoordsoort.PERSOON,
    SENTINEL_ANTWOORD: Antwoordsoort.SENTINEL,
    VO_ANTWOORD: Antwoordsoort.VO,
    GEWEIGERD_ANTWOORD: Antwoordsoort.GEWEIGERD,
    LEEG_ANTWOORD: Antwoordsoort.LEEG,
    INGEHOUDEN: Antwoordsoort.INGEHOUDEN,
}


class Eindtekst(str):
    """De tekst van het antwoord met de soort die de beslissing koos. Een str, zodat elke plek die een tekst verwacht
    (en een vervangen `_eindtekst` die een kale tekst geeft) blijft werken."""

    soort: Antwoordsoort

    def __new__(cls, tekst: str, soort: Antwoordsoort) -> Self:
        eind = super().__new__(cls, tekst)
        eind.soort = soort
        return eind
