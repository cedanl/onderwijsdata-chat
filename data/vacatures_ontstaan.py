"""Ontstane vacatures per jaar en beroep uit CBS 85081NED (#1227), landelijk, voor de chat.

Besluit #1221: naast de openstaande vacatures per provincie en bedrijfstak (CBS 83599NED, data/vacatures_cbs.py) geeft
de chat de vacatures per beroep uit CBS-tabel 85081NED "Ontstane vacatures; beroepenindeling ROA-CBS 2014 (BRC 2014),
SBI 2008": open OData, licentie CC BY 4.0, per jaar sinds 2018, alleen landelijk.

- Een stroom, geen stand: het aantal vacatures dat in het jaar ontstond (de som van de vier kwartalen), niet hoeveel er
  op één moment openstonden. Daarom staat het naast 83599NED en vervangt het die niet.
- Eén lading (`_tabel`, met de TTL van `actualiteit`): de eenheid uit DataProperties, de beroepen via
  `client.dimension`, de status per jaar uit de Perioden-dimensie (`client.get`), de cijfers via `client.data` met een
  `$filter` op alle economische activiteiten (A-U): de bedrijfstak doet hier niet mee.
- De rekenstappen (de eenheid uit de metadata van de tabel als factor naar een aantal, de BRC-code en het niveau van een
  beroep, de klasse boven een segment, de selectie en de tabel) staan in `onderwijsbronnen.cbs.vacatures_ontstaan`
  (#1682): de snippet roept dezelfde functies aan. Hier blijven de cache, het bronblok en het zoeken op een naam.
- De BRC 2014 kent beroepsklassen (twee cijfers, "07 Technische beroepen") en daaronder beroepssegmenten (drie cijfers,
  "072 Vakspecialisten natuur en techniek"); het segment hoort bij de klasse met dezelfde eerste twee cijfers. CBS kort
  lange namen af met "..."; zo staan ze hier ook.
- Voorlopig: een jaar dat CBS in de Perioden-dimensie "Voorlopig" (of "Nader voorlopig") noemt.
- Een lege of ontbrekende cel is "geen gegevens" (None), nooit 0: CBS publiceert veel segmenten en sommige klassen niet.
"""

from __future__ import annotations

import pandas as pd
from onderwijsbronnen.cbs import client, ontstane_tabel
from onderwijsbronnen.cbs import vacatures_ontstaan as _ontstaan
from onderwijsbronnen.cbs.vacatures_ontstaan import (
    BEROEP,
    DATASET,
    DEFINITIEF,
    EENHEDEN,
    FILTER,
    GEEN_GEGEVENS,
    KLASSE,
    MEETWAARDE,
    PERIODEN,
    SBI,
    SBI_TOTAAL,
    SEGMENT,
    TOTAAL,
    VOORLOPIG,
    Beroep,
    Jaar,
    Ontstaantabel,
    Waarde,
    eenheidsfactor,
)

from core import actualiteit, brongebruik

__all__ = [
    "API_URL",
    "BEROEP",
    "DATASET",
    "DEFINITIEF",
    "EENHEDEN",
    "FILTER",
    "GEEN_GEGEVENS",
    "KLASSE",
    "LICENTIE",
    "MEETWAARDE",
    "PERIODEN",
    "SBI",
    "SBI_TOTAAL",
    "SEGMENT",
    "STATLINE_URL",
    "TITEL",
    "TOTAAL",
    "VOORLOPIG",
    "Beroep",
    "Jaar",
    "Waarde",
    "beroepen",
    "eenheid",
    "eenheidsfactor",
    "frame",
    "jaren",
    "klasse_van",
    "klasselabel",
    "segmenten",
    "selectie",
    "totaal",
    "waarden",
    "zoek",
]

TITEL = "Ontstane vacatures; beroepenindeling ROA-CBS 2014 (BRC 2014), SBI 2008"
LICENTIE = "CC BY 4.0"
API_URL = f"https://opendata.cbs.nl/ODataApi/odata/{DATASET}"
# De tabel in StatLine, voor de bronlink: daar leest een mens haar, met toelichting.
STATLINE_URL = f"https://opendata.cbs.nl/#/CBS/nl/dataset/{DATASET}/table"
_AFGEKORT = "..."


@actualiteit.Lading
def _tabel() -> Ontstaantabel:
    tabel = ontstane_tabel(
        client.properties(DATASET),
        client.dimension(DATASET, BEROEP),
        client.get(DATASET, PERIODEN),
        client.data(DATASET, **{"$filter": FILTER}),
    )
    brongebruik.meld(
        {
            "bron": "CBS",
            "dataset": DATASET,
            "titel": TITEL,
            "url": STATLINE_URL,
            "licentie": LICENTIE,
            "laatste_periode": tabel.jaren[-1].titel if tabel.jaren else None,
            "voorlopig_perioden": [j.titel for j in tabel.jaren if j.voorlopig],
            "opgehaald_op": actualiteit.nu().isoformat(),
        }
    )
    return tabel


def jaren() -> tuple[Jaar, ...]:
    return _tabel().jaren


def eenheid() -> str:
    """De eenheid van de meetwaarde zoals CBS haar noemt ("x 1 000")."""
    return _tabel().eenheid


def beroepen(niveau: str | None = None) -> list[Beroep]:
    """De beroepen van de BRC 2014 in de volgorde van CBS; met `niveau` alleen de klassen of de segmenten."""
    return _ontstaan.beroepen(_tabel(), niveau)


def totaal() -> Beroep:
    return _ontstaan.totaal(_tabel())


def segmenten(klasse: Beroep) -> list[Beroep]:
    """De beroepssegmenten onder een beroepsklasse."""
    return _ontstaan.segmenten(_tabel(), klasse)


def klasse_van(segment: Beroep) -> Beroep | None:
    return _ontstaan.klasse_van(_tabel(), segment)


def klasselabel(beroep: Beroep) -> str | None:
    """Het label van de klasse boven een segment; None voor het totaal en een klasse."""
    return _ontstaan.klasselabel(_tabel(), beroep)


def selectie(beroep: Beroep | None, niveau: str) -> list[Beroep]:
    """Het totaal, en dan het gevraagde beroep (een klasse met haar segmenten, tenzij `niveau` klasse is) of alle
    beroepen op `niveau`."""
    return _ontstaan.selectie(_tabel(), beroep, niveau)


def frame(gekozen: list[Beroep]) -> pd.DataFrame:
    """De tabel van get_ontstane_vacatures: per beroep en jaar één rij (de pakketfunctie van de snippet, #1682)."""
    return _ontstaan.ontstaanframe(_tabel(), gekozen)


def _naam(tekst: str) -> str:
    return " ".join(tekst.removesuffix(_AFGEKORT).split()).casefold()


def zoek(tekst: str) -> Beroep | None:
    """Een beroep bij code ("07", "072"), label of naam ("Technische beroepen"); bij een afgekorte naam van CBS ook het
    begin ervan. Anders een naamdeel dat bij precies één beroep past; None als geen of meer beroepen passen."""
    gezocht = _naam(str(tekst))
    if not gezocht:
        return None
    kandidaten = [b for b in _tabel().beroepen if b.niveau != TOTAAL]
    for past in (
        lambda b: gezocht in (b.code, _naam(b.label), _naam(b.naam)),
        lambda b: b.naam.endswith(_AFGEKORT) and gezocht.startswith(_naam(b.naam)),
        lambda b: gezocht in _naam(b.naam),
    ):
        if len(gevonden := [b for b in kandidaten if past(b)]) == 1:
            return gevonden[0]
        if gevonden:
            return None
    return None


def waarden(beroep: Beroep) -> list[Waarde]:
    """Het aantal ontstane vacatures per jaar, van oud naar nieuw; een jaar zonder cijfer is "geen gegevens"."""
    return _ontstaan.waarden(_tabel(), beroep)
