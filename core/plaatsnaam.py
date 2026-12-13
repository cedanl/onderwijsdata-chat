"""Een DUO-plaatsnaam (hoofdletters) in de vorm voor het scherm: 'S-GRAVENHAGE wordt 's-Gravenhage, VELP GLD wordt Velp.

DUO spelt plaatsen in hoofdletters, soms zonder apostrof ("S GRAVENHAGE") en soms met de provincie erachter om twee
plaatsen met dezelfde naam uit elkaar te houden ("VELP GLD", "HENGELO OV"). Op het scherm hoort de gewone spelling. Het
dashboard (data/dashboards/kaart.py) en de inspectietool (tools/inspectie_vo.py) lezen hem hier; zoeken op coördinaten blijft
op de hoofdletternaam.
"""

import re

# De provinciecodes die DUO als laatste woord achter een plaatsnaam zet.
_PROVINCIES = frozenset({"GLD", "OV", "LB", "NB", "ZH", "UT", "FR", "GR", "DR", "NH", "FL", "ZL"})

# Kleine woorden midden in een plaatsnaam: Alphen aan den Rijn, Bergen op Zoom, Wijk bij Duurstede.
_KLEIN = frozenset({"aan", "bij", "de", "den", "der", "en", "het", "in", "op", "over", "ten", "ter", "van"})

_S_VOORVOEGSEL = re.compile(r"^'?S[- ]+", re.IGNORECASE)


def _woord(woord: str, eerste: bool) -> str:
    klein = woord.lower()
    if not eerste and klein in _KLEIN:
        return klein
    # IJ is één letter: IJsselstein, Capelle aan den IJssel.
    return "-".join(("IJ" + deel[2:] if deel.startswith("Ij") else deel) for deel in klein.title().split("-"))


def plaatsnaam(naam: str) -> str:
    """'S-GRAVENHAGE en S GRAVENHAGE → 's-Gravenhage, VELP GLD → Velp, ALPHEN AAN DEN RIJN → Alphen aan den Rijn."""
    naam = " ".join(naam.split())
    woorden = naam.split(" ")
    if len(woorden) > 1 and woorden[-1].upper() in _PROVINCIES:
        naam = " ".join(woorden[:-1])
    voorvoegsel = ""
    if (s := _S_VOORVOEGSEL.match(naam)) and len(naam) > s.end():
        voorvoegsel, naam = "'s-", naam[s.end() :]
    return voorvoegsel + " ".join(_woord(w, i == 0) for i, w in enumerate(naam.split(" ")) if w)
