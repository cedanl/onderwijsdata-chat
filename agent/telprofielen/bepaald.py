"""Wat een vraag of het profiel van de gebruiker al vastlegt, per dimensie van een telvraagprofiel (#1307).

Elke functie hier is een `bepaald` van de motor (motor.py): `None` als de dimensie nog open staat, anders het label van
de optie die de vraag al kiest, of "" als de vraag of het profiel haar vastlegt zonder dat een optie het is (een jaar,
een instelling). Zo komt in het formulier alleen wat de gebruiker nog niet zei, en nooit iets dat het profiel al weet.
"""

from __future__ import annotations

import re

from tools import instelling

from ..scopevraag import eigennaam, instellingsregister, profielinstelling
from .motor import Context

HO = "Hoger onderwijs (hbo en wo)"
MBO = "Mbo"
_SECTOREN = ("hbo", "wo", "mbo")

# De onderwijssoort in de vraag: hbo, wo en "ho" tellen samen als hoger onderwijs.
_WOORD_HO = re.compile(
    r"\b(ho|hbo|wo|hoger onderwijs|universiteit\w*|hogescho(?:ol|len)|hbo-\w+|wo-\w+)\b", re.IGNORECASE
)
_WOORD_MBO = re.compile(r"\b(mbo|mbo\d|roc(?:'s)?|aoc|mbo-\w+)\b", re.IGNORECASE)

# Een mbo-niveau in de vraag, voor elk profiel dat het niveau vastlegt (#1609): "mbo 4", "mbo-4", "Mbo4", "mbo-niveau 4",
# "niveau 3" en entree, dezelfde schrijfwijzen als `_MBO_NIVEAU` in agent/kernzinnen.py. Een procent of decimaal erachter
# ("niveau 4%") is een getal, geen niveau.
MBO_NIVEAU = re.compile(r"\b(?:mbo(?:[- ]?niveau)?|niveau)[- ]?[1-4](?![\d%]|[.,]\d)|\bentree\w*", re.IGNORECASE)

# Een vraag die de Studiekeuzedatabase beantwoordt: haar cijfers per opleiding (het NSE-oordeel of de tevredenheid, de
# doorstroom naar jaar 2), de databank zelf, of één opleiding bij alle aanbieders. "Naast elkaar" of "alle
# universiteiten" alleen niet: "zet het rendement van hbo en wo naast elkaar" is de CBS-cohorttabel. Diploma's en
# studenten geven er geen formulier bij (#1603): de bron heeft één NSE-jaar en één doorstroomjaar, geen trend.
STUDIEKEUZE = re.compile(
    r"\b(?:nse\b|nse-\w+|nationale studentenenqu[eê]te|(?:on)?tevreden\w*|"
    r"door(?:(?:ge)?stro\w*)? naar (?:jaar 2|het tweede jaar)|studiekeuze\w*|lcsk|alle aanbieders|"
    r"aan alle (?:universiteiten|hogescholen))",
    re.IGNORECASE,
)

# Een periode die de vraag noemt: een jaartal of schooljaar, of een woord dat het moment of de reeks vastlegt. "Na 5
# jaar" of "binnen 5 jaar" is een termijn (het rendement na zoveel jaar, agent/telprofielen/diplomas.py), geen periode:
# daarna staat het jaar nog open.
_PERIODE = re.compile(
    r"(?<!\d)(?:19|20)\d{2}(?!\d)|\b(?:dit|vorig|volgend|huidig\w*|afgelopen|laatste|recent\w*|actuele?|sinds|vanaf|tot|"
    r"trend\w*|ontwikkeling\w*|verloop|jaar op jaar|per jaar|cohort\w*|nu)\b|(?<!\bna )(?<!\bbinnen )\b\d+ jaar\b",
    re.IGNORECASE,
)
# Een plek die de vraag noemt: landelijk, een gebied of een instelling.
_REGIO = re.compile(
    r"\b(landelijk\w*|nederland\w*|provincie\w*|gemeente\w*|regio\w*|gebied\w*|per instelling|instelling\w*|"
    r"woonplaats\w*|noord|zuid|oost|west)\b",
    re.IGNORECASE,
)
_LEERWEG = re.compile(r"\b(bol|bbl|beroepsopleidende|beroepsbegeleidende|leerweg\w*)\b", re.IGNORECASE)


def vraagtypen(ctx: Context, register: list[dict] | None = None) -> set[str]:
    """De soorten onderwijs (hbo, wo, mbo) van de instellingen die de vraag noemt."""
    register = instellingsregister() if register is None else register
    namen = set(instelling.genoemde_namen(ctx.vraag))
    return {t for i in register if i["naam"] in namen and (t := i.get("type")) in _SECTOREN}


def instellingtypen(ctx: Context) -> set[str]:
    """De soorten onderwijs (hbo, wo, mbo) van de instelling in de vraag of in het profiel van de gebruiker; zonder het
    domein van het profiel."""
    register = instellingsregister()
    uit = vraagtypen(ctx, register)
    if eigen := profielinstelling(ctx.settings, register):
        uit |= {t for i in register if i["naam"] == eigen and (t := i.get("type")) in _SECTOREN}
    return uit


def typen(ctx: Context) -> set[str]:
    """De soorten onderwijs (hbo, wo, mbo) die de genoemde instelling of het profiel van de gebruiker vastlegt."""
    uit = instellingtypen(ctx)
    domein = str(ctx.settings.get("domein") or "").strip().lower()
    if domein in _SECTOREN:
        uit.add(domein)
    return uit


def sector(ctx: Context) -> str | None:
    """HO of MBO als de vraag, een genoemde instelling of het profiel het onderwijs vastlegt; "" bij beide
    (een vergelijking); None als het open staat.

    Wat de vraag zelf noemt (een sectorwoord of een instelling), gaat voor het profiel (#1355): "Instroom hbo 2024" is
    hoger onderwijs, ook voor iemand met een mbo-instelling in het profiel, en geen vergelijking van ho en mbo. Pas als
    de vraag niets noemt, beslist het profiel."""
    soorten = vraagtypen(ctx)
    ho = bool(_WOORD_HO.search(ctx.vraag)) or bool(soorten & {"hbo", "wo"})
    mbo = bool(_WOORD_MBO.search(ctx.vraag)) or "mbo" in soorten
    if not (ho or mbo):
        soorten = typen(ctx)
        ho, mbo = bool(soorten & {"hbo", "wo"}), "mbo" in soorten
    if ho and mbo:
        return ""
    if ho:
        return HO
    return MBO if mbo else None


def periode(ctx: Context) -> str | None:
    """ "" als de vraag een jaar, schooljaar of reeks noemt ("dit jaar", "de laatste vijf jaar", "2023/24")."""
    return "" if _PERIODE.search(ctx.vraag) else None


def regio(ctx: Context) -> str | None:
    """ "" als de vraag of het profiel een plek vastlegt: landelijk, een gebied, een instelling of een eigennaam."""
    if (
        _REGIO.search(ctx.vraag)
        or eigennaam(ctx.vraag)
        or instelling.genoemde_namen(ctx.vraag)
        or str(ctx.settings.get("instelling") or "").strip()
    ):
        return ""
    return None


def leerweg(ctx: Context) -> str | None:
    """ "" als de vraag bol, bbl of een leerweg noemt."""
    return "" if _LEERWEG.search(ctx.vraag) else None


def studiekeuze_gevraagd(ctx: Context) -> bool:
    """Vraagt de vraag wat de Studiekeuzedatabase per opleiding geeft (`STUDIEKEUZE`)?"""
    return bool(STUDIEKEUZE.search(ctx.vraag))


def nooit_bepaald(ctx: Context) -> str | None:
    """Een dimensie die de vraag niet kan vastleggen: altijd open."""
    return None
