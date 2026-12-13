"""Openstaande vacatures per provincie en SBI-sectie uit CBS 83599NED (#1223), voor de arbeidsmarktdashboards en
get_vacatures; landelijk (de rij Nederland, NL01) alleen voor get_vacatures (#1390).

Besluit #1221: de dashboards stappen voor vacatureaanbod en vacatures per sector over van UWV Open Match (een
momentopname van mei 2023, die UWV niet meer bijwerkt) naar CBS-tabel 83599NED "Openstaande vacatures; SBI 2008,
regio": open OData, licentie CC BY 4.0, per kwartaal sinds 2011, per provincie en per sectie van de Standaard
Bedrijfsindeling.

- Eén lading voor de 12 provincies, Nederland en alle kwartalen (`_tabel`, met de TTL van `actualiteit`): de dimensies
  via `client.dimension`, de status per periode uit de Perioden-dimensie (`client.get`), de cijfers via `client.data`
  met een `$filter` op de provincies en NL01 (`LAADFILTER`). Nederland staat apart (`stand_landelijk`): `provincies()`
  en `stand()` blijven de 12 provincies, voor de dashboards en de plaatsbepaling.
- De rekenstappen (duizendtallen naar een aantal, het laatste kwartaal met cijfers, het gemiddelde van de laatste
  `GEMIDDELD_OVER` kwartalen, voorlopig of definitief, een lege cel als "geen gegevens") staan in
  `onderwijsbronnen.cbs.vacatures_openstaand` (#1682): de snippet roept dezelfde functies aan. Hier blijven de cache,
  de spellingen van een provincie, het bronblok en de dashboards.
- Voorlopig: een periode die CBS in de Perioden-dimensie "Voorlopig" noemt (#1097). Een gemiddelde is voorlopig als
  één van zijn kwartalen dat is. De voorlopige kwartalen gaan mee in de melding voor het bronblok (data/bronblok.py).
- Een vacature telt bij de bedrijfstak van de werkgever, niet bij het beroep: een verpleegkundige in een fabriek telt
  bij C Industrie. De koppeling van secties aan onderwijssectoren staat in data/sbi_koppeling.py.
"""

from __future__ import annotations

from datetime import date, timedelta

from onderwijsbronnen.cbs import client, openstaande_tabel
from onderwijsbronnen.cbs import vacatures_openstaand as _openstaand
from onderwijsbronnen.cbs.vacatures_openstaand import (
    DATASET,
    DEFINITIEF,
    GEEN_GEGEVENS,
    GEMIDDELD_OVER,
    LAADFILTER,
    LANDELIJK,
    VOORLOPIG,
    Periode,
    Provinciestand,
    Sectie,
    Vacaturetabel,
    Waarde,
    periodetekst,
)

from core import actualiteit, brongebruik

__all__ = [
    "API_URL",
    "DATASET",
    "DEFINITIEF",
    "FILTER",
    "GEEN_GEGEVENS",
    "GEMIDDELD_OVER",
    "LAADFILTER",
    "LANDELIJK",
    "LICENTIE",
    "STATLINE_URL",
    "TITEL",
    "VOORLOPIG",
    "Periode",
    "Provinciestand",
    "Sectie",
    "Waarde",
    "is_landelijk",
    "kwartaal_einde",
    "laatste_periode",
    "periodetekst",
    "provincie_bij_code",
    "provincies",
    "stand",
    "stand_landelijk",
]

TITEL = "Openstaande vacatures; SBI 2008, regio"
LICENTIE = "CC BY 4.0"
API_URL = f"https://opendata.cbs.nl/ODataApi/odata/{DATASET}"
# De tabel in StatLine, voor de bronlink: daar leest een mens haar, met toelichting.
STATLINE_URL = f"https://opendata.cbs.nl/#/CBS/nl/dataset/{DATASET}/table"
FILTER = _openstaand.PROVINCIEFILTER  # het $filter op alleen de provincies
# Wat in het veld provincie "heel Nederland" betekent, niet een plaats (de woonplaats Nederland ligt in Overijssel).
_LANDELIJK_NAMEN = frozenset({"nederland", "landelijk", "nl"})
# De Friese provincie heet bij CBS Fryslân; DUO en een gebruiker schrijven ook Friesland.
_PROVINCIE_ALIAS = {"friesland": "fryslân", "fryslan": "fryslân"}


def _provincienaam(naam: str) -> str:
    sleutel = " ".join(naam.split()).lower()
    return _PROVINCIE_ALIAS.get(sleutel, sleutel)


def is_landelijk(naam: str | None) -> bool:
    """ "Nederland", "landelijk" of "NL" (hoofdletterongevoelig): heel Nederland, geen provincie of plaats."""
    return naam is not None and " ".join(naam.split()).casefold() in _LANDELIJK_NAMEN


def kwartaal_einde(code: str) -> str | None:
    """De laatste dag van een kwartaal ("2026KW03" → "2026-09-30"): de stand van de openstaande vacatures."""
    try:
        jaar, kwartaal = int(code[:4]), int(code[-2:])
    except ValueError:
        return None
    if code[4:6] != "KW" or not 1 <= kwartaal <= 4:
        return None
    begin_volgend = date(jaar + kwartaal // 4, kwartaal % 4 * 3 + 1, 1)
    return (begin_volgend - timedelta(days=1)).isoformat()


@actualiteit.Lading
def _tabel() -> Vacaturetabel:
    tabel = openstaande_tabel(
        client.dimension(DATASET, _openstaand.SBI),
        client.dimension(DATASET, _openstaand.REGIO),
        client.get(DATASET, _openstaand.PERIODEN),
        client.data(DATASET, **{"$filter": LAADFILTER}),
    )
    laatste = tabel.perioden[tabel.laatste]
    venster = _openstaand.venster(tabel)
    brongebruik.meld(
        {
            "bron": "CBS",
            "dataset": DATASET,
            "titel": TITEL,
            "url": STATLINE_URL,
            "licentie": LICENTIE,
            "laatste_periode": laatste.titel,
            "gemiddeld_over": [p.titel for p in venster],
            # De kwartalen die de dashboards tonen: het gemiddelde, dat eindigt met het laatste kwartaal.
            "voorlopig_perioden": [p.titel for p in venster if p.voorlopig],
            "peildatum": kwartaal_einde(laatste.code),
            "opgehaald_op": actualiteit.nu().isoformat(),
        }
    )
    return tabel


def provincies() -> list[str]:
    return sorted(_tabel().provincies.values())


def provincie_bij_code(code: str) -> str | None:
    """De provincie bij haar CBS-regiocode ("PV25" → "Gelderland"), zoals CBS haar spelt; None als onbekend."""
    return _tabel().provincies.get(str(code).strip())


def laatste_periode() -> Periode:
    """Het jongste kwartaal waarin de tabel cijfers heeft, voor elke provincie hetzelfde."""
    tabel = _tabel()
    return tabel.perioden[tabel.laatste]


def stand(provincie: str) -> Provinciestand | None:
    """De vacatures in één provincie, per SBI-sectie en in totaal; None voor een provincie die CBS niet kent."""
    tabel = _tabel()
    regio = next((k for k, naam in tabel.provincies.items() if _provincienaam(naam) == _provincienaam(provincie)), None)
    if regio is None:
        return None
    return _openstaand.stand(tabel, regio)


def stand_landelijk() -> Provinciestand | None:
    """De vacatures in heel Nederland (NL01), per SBI-sectie en in totaal (#1390); `provincie` is "Nederland". None als
    de tabel geen landelijke rij heeft."""
    tabel = _tabel()
    if tabel.landelijk is None:
        return None
    return _openstaand.stand(tabel, _openstaand.LANDELIJK_CODE)
