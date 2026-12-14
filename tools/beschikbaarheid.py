"""Geeft een bron met een eigen tool in deze omgeving antwoord? Eén plek voor die vraag (#956).

Deze bronnen hangen van de omgeving af:

- de financiële verantwoording van DUO per bestuur (#935): overal, want op de open onderwijsdata van DUO rust een
  CC0-verklaring (zie `LICENTIE_BEVESTIGD`); zet die terug op False en `get_bestuursfinancien` geeft op playground en
  productie weer alleen een melding;
- de kwaliteitsafspraken mbo 2024-2027 van DUO: dezelfde CC0-verklaring en dezelfde regel (`get_kwaliteitsafspraken_mbo`);
- de mbo-studenten per onderwijslocatie en onderwijsaanbieder van DUO: ook die (`get_mbo_studenten_locatie`);
- de herkomst van de eerstejaars mbo en ho van DUO (leerlingen- en studentenstromen): ook die (`get_studenten_herkomst`);
- WOPI van UNL (#936): alleen met de vlag `ENABLE_WO_PERSONEEL` (core/config.py), aan op test en playground (sinds 6 december 2026,
  op besluit van de gebruiker; UNL heeft hergebruik niet schriftelijk bevestigd), uit op production;
- de Studiekeuzedatabase van LCSK (#957): alleen waar de sleutel `STUDIEKEUZEDATABASE_API_KEY` staat (test en
  playground).

Wie wil weten of zo'n bron hier antwoord geeft, vraagt het hier: de tool zelf, de toolset, herladen uit een recept, de
suggestievragen op het startscherm (`/api/config`), de status in de catalogus (search_catalog, dataset_details) en de
tellingen. Zo kan de ene plek niet "beschikbaar" zeggen terwijl de andere een melding geeft.

De regels lezen de instelling bij elke aanroep, niet bij import; alleen de toolset en de schema's leggen de vlag van WOPI
en de sleutel van de Studiekeuzedatabase vast bij het starten (tools/__init__.py, tools/schemas.py), want de toolset is per proces.
"""

from config import Config
from core import config

# Op de open onderwijsdata van DUO rust een CC0-verklaring (https://duo.nl/open_onderwijsdata/veelgestelde-vragen/hergebruik.jsp),
# voor elke DUO-bron, ook waar CKAN `cc-by` meldt of een bestand niets noemt: één regel (docs/databronnen.md, #971).
DUO_LICENTIE = "CC0 1.0 (DUO, hergebruik open onderwijsdata)"
# de verantwoording uit XBRL staat op diezelfde site (besluit 6 op #725). Terug naar False zet de financiën weer alleen
# op local, development en test.
LICENTIE_BEVESTIGD = True
_OMGEVINGEN_ZONDER_LICENTIE = ("local", "development", "test")

# De bronnen bij naam, zoals /api/config en de frontend ze noemen.
FINANCIEN = "financien"
WO_PERSONEEL = "wo_personeel"
STUDIEKEUZE = "studiekeuze"


def financien() -> bool:
    """Mag get_bestuursfinancien cijfers geven? Overal zolang de licentie als bevestigd geldt, anders alleen lokaal en op test."""
    return LICENTIE_BEVESTIGD or Config.APP_ENV in _OMGEVINGEN_ZONDER_LICENTIE


def kwaliteitsafspraken() -> bool:
    """Mag get_kwaliteitsafspraken_mbo cijfers geven? Dezelfde regel als de financiën: het bestand staat op de open
    onderwijsdata van DUO, met de CC0-verklaring."""
    return LICENTIE_BEVESTIGD or Config.APP_ENV in _OMGEVINGEN_ZONDER_LICENTIE


def mbo_locaties() -> bool:
    """Mag get_mbo_studenten_locatie cijfers geven? Dezelfde regel als de financiën: de CSV's staan op de open
    onderwijsdata van DUO, met de CC0-verklaring."""
    return LICENTIE_BEVESTIGD or Config.APP_ENV in _OMGEVINGEN_ZONDER_LICENTIE


def herkomst() -> bool:
    """Mag get_studenten_herkomst cijfers geven? Dezelfde regel als de financiën: de CSV's staan op de open
    onderwijsdata van DUO, met de CC0-verklaring (nagelezen 14-12-2026; de stromenpagina noemt zelf geen licentie)."""
    return LICENTIE_BEVESTIGD or Config.APP_ENV in _OMGEVINGEN_ZONDER_LICENTIE


def wo_personeel() -> bool:
    """Staat WOPI aan (ENABLE_WO_PERSONEEL)?"""
    return config.WO_PERSONEEL_ENABLED


def studiekeuze() -> bool:
    """Is er een sleutel voor de Studiekeuzedatabase (STUDIEKEUZEDATABASE_API_KEY)?"""
    return bool(config.STUDIEKEUZEDATABASE_API_KEY)


_REGELS = {FINANCIEN: financien, WO_PERSONEEL: wo_personeel, STUDIEKEUZE: studiekeuze}


def bronnen() -> dict[str, bool]:
    """Per bron met een omgevingsregel of hij hier antwoord geeft; voor /api/config."""
    return {naam: regel() for naam, regel in _REGELS.items()}


def tool(naam: str) -> bool:
    """Geeft deze tool hier antwoord? Een tool zonder omgevingsregel altijd."""
    from .schemas import (  # hier: schemas leest deze module
        TOOL_GET_BESTUURSFINANCIEN,
        TOOL_GET_KWALITEITSAFSPRAKEN_MBO,
        TOOL_GET_MBO_STUDENTEN_LOCATIE,
        TOOL_GET_STUDENTEN_HERKOMST,
        TOOL_GET_STUDIEKEUZE,
        TOOL_GET_WO_PERSONEEL,
    )

    regel = {
        TOOL_GET_BESTUURSFINANCIEN: financien,
        TOOL_GET_KWALITEITSAFSPRAKEN_MBO: kwaliteitsafspraken,
        TOOL_GET_MBO_STUDENTEN_LOCATIE: mbo_locaties,
        TOOL_GET_STUDENTEN_HERKOMST: herkomst,
        TOOL_GET_WO_PERSONEEL: wo_personeel,
        TOOL_GET_STUDIEKEUZE: studiekeuze,
    }.get(naam)
    return regel is None or regel()
