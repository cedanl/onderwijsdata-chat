"""Wat een vraag of het profiel van de gebruiker al vastlegt, per dimensie van een telvraagprofiel (#1307).

Elke functie hier is een `bepaald` van de motor (motor.py): `None` als de dimensie nog open staat, anders het label van
de optie die de vraag al kiest, of "" als de vraag of het profiel haar vastlegt zonder dat een optie het is (een jaar,
een instelling). Zo komt in het formulier alleen wat de gebruiker nog niet zei, en nooit iets dat het profiel al weet.

Wat de vraag, het profiel en het vorige antwoord over het onderwijs en de instelling zeggen, en welke van de drie voor
gaat, leest `lees(ctx)` (een `Lezing`); de profielen, agent/formulierroute.py en `modelformulier.vastgelegd` lezen het
daar, niet elk zelf.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property

from tools import instelling

from ..scopevraag import eigennaam, instellingsregister, profieldomein, soorten_in_vraag, soorten_van_profiel
from .motor import Context

HO = "Hoger onderwijs (hbo en wo)"
MBO = "Mbo"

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
# Een opleiding met haar korte naam: "B Informatica", "M Rechten", "Ad Ondernemen". Een stuk van een patroon, geen
# patroon op zich: instroom, diploma's en uitval zetten het in hun eigen patroon, altijd met hoofdletters (uitval met
# `(?-i:…)`, want de rest van haar patroon negeert ze).
OPLEIDINGSNAAM = r"(?<!\w)(?:B|M|Ad) [A-Z]"
_LEERWEG = re.compile(r"\b(bol|bbl|beroepsopleidende|beroepsbegeleidende|leerweg\w*)\b", re.IGNORECASE)


def _sector_van(ho: bool, mbo: bool) -> str | None:
    if ho and mbo:
        return ""
    if ho:
        return HO
    return MBO if mbo else None


@dataclass(frozen=True)
class Lezing:
    """Wat de vraag, het profiel van de gebruiker en het vorige antwoord van het gesprek over het onderwijs en de
    instelling vastleggen, per bron gelezen. Elke telvraag leest het hier, met één volgorde.

    De volgorde: wat de vraag zelf noemt (een sectorwoord of een instelling uit het register) gaat voor het profiel van
    de gebruiker (de instelling en het domein, #1355): "Instroom hbo 2024" is hoger onderwijs, ook met een
    mbo-instelling in het profiel. Wat het vorige antwoord vastlegde (`vorige`, dezelfde lezing van zijn tekst) telt
    pas daarna: de motor leest het voor een dimensie die de vraag en het profiel open laten (motor.py), en wat dan nog
    open staat, krijgt de aanbevolen optie van het telprofiel. Elk deel wordt pas bij het eerste gebruik gelezen en dan
    bewaard, want het register kan over het netwerk laden."""

    ctx: Context

    @cached_property
    def _register(self) -> list[dict]:
        return instellingsregister()

    @cached_property
    def vraagtypen(self) -> frozenset[str]:
        """De soorten onderwijs (hbo, wo, mbo) van de instellingen die de vraag noemt."""
        return frozenset(soorten_in_vraag(self.ctx.vraag, self._register))

    @cached_property
    def instellingtypen(self) -> frozenset[str]:
        """De soorten onderwijs van de instelling in de vraag of in het profiel; zonder het domein van het profiel."""
        return self.vraagtypen | soorten_van_profiel(self.ctx.settings, self._register)

    @cached_property
    def typen(self) -> frozenset[str]:
        """De soorten onderwijs die een genoemde instelling of het profiel (instelling of domein) vastlegt."""
        domein = profieldomein(self.ctx.settings)
        return self.instellingtypen | {domein} if domein else self.instellingtypen

    @cached_property
    def instelling_in_vraag(self) -> bool:
        """Noemt de vraag een instelling uit het register (naam of afkorting)?"""
        return bool(instelling.genoemde_namen(self.ctx.vraag))

    @cached_property
    def instelling_in_profiel(self) -> bool:
        """Staat er een instelling in het profiel, ook een die het register niet kent?"""
        return bool(str(self.ctx.settings.get("instelling") or "").strip())

    @property
    def instelling(self) -> bool:
        """Noemt de vraag een instelling, of heeft het profiel er een?"""
        return self.instelling_in_vraag or self.instelling_in_profiel

    @cached_property
    def sector_in_vraag(self) -> str | None:
        """HO of MBO als de vraag zelf het onderwijs noemt (een sectorwoord of een instelling); "" bij beide; None als
        ze er niets over zegt."""
        ho = bool(_WOORD_HO.search(self.ctx.vraag)) or bool(self.vraagtypen & {"hbo", "wo"})
        mbo = bool(_WOORD_MBO.search(self.ctx.vraag)) or "mbo" in self.vraagtypen
        return _sector_van(ho, mbo)

    @cached_property
    def sector(self) -> str | None:
        """De sector van de vraag; noemt ze er geen, die van het profiel (zijn instelling of domein)."""
        if self.sector_in_vraag is not None:
            return self.sector_in_vraag
        return _sector_van(bool(self.typen & {"hbo", "wo"}), "mbo" in self.typen)

    @cached_property
    def vorige(self) -> Lezing | None:
        """Dezelfde lezing van het vorige antwoord met data (zijn vraag, keuzes, onderwijs, instellingen en jaren), met
        het profiel van nu; None in een nieuw gesprek."""
        if self.ctx.vorige is None:
            return None
        return lees(Context(self.ctx.vorige.tekst, self.ctx.settings))


def lees(ctx: Context) -> Lezing:
    """De lezing van de vraag, het profiel en het vorige antwoord van deze beurt."""
    return Lezing(ctx)


def sector(ctx: Context) -> str | None:
    """HO of MBO als de vraag, een genoemde instelling of het profiel het onderwijs vastlegt; "" bij beide
    (een vergelijking); None als het open staat. Wat de vraag noemt, gaat voor het profiel (`Lezing`)."""
    return lees(ctx).sector


def periode(ctx: Context) -> str | None:
    """ "" als de vraag een jaar, schooljaar of reeks noemt ("dit jaar", "de laatste vijf jaar", "2023/24")."""
    return "" if _PERIODE.search(ctx.vraag) else None


def regio(ctx: Context) -> str | None:
    """ "" als de vraag of het profiel een plek vastlegt: landelijk, een gebied, een instelling of een eigennaam."""
    return "" if _REGIO.search(ctx.vraag) or eigennaam(ctx.vraag) or lees(ctx).instelling else None


def leerweg(ctx: Context) -> str | None:
    """ "" als de vraag bol, bbl of een leerweg noemt."""
    return "" if _LEERWEG.search(ctx.vraag) else None


def studiekeuze_gevraagd(ctx: Context) -> bool:
    """Vraagt de vraag wat de Studiekeuzedatabase per opleiding geeft (`STUDIEKEUZE`)?"""
    return bool(STUDIEKEUZE.search(ctx.vraag))


def nooit_bepaald(ctx: Context) -> str | None:
    """Een dimensie die de vraag niet kan vastleggen: altijd open."""
    return None
