"""Wat elke dashboardlader deelt: de omhulling met bronblok en perioden, wat er niet laadde (#901) en de suggesties
bij een naam die het register niet kent."""

from __future__ import annotations

import contextvars
import difflib
import functools
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import httpx

import tools.periode as periode
from core import brongebruik
from core.logging_util import foutkenmerk, tekst_kenmerk

from .. import bronblok
from .. import instellingen as _instellingen

# De naam van vóór de opsplitsing (#1681): logfilters en tests/test_log_hardening.py lezen hem.
logger = logging.getLogger("data.dashboard")

# Het register zoals de dashboards het zien: één binding voor het hele package, zodat een test het op één
# plek vervangt, en niet in data.instellingen zelf, dat ze ook intern gebruikt.
get_adres_lookup = _instellingen.get_adres_lookup
get_all_instellingen = _instellingen.get_all
instellingsprofiel = _instellingen.instellingsprofiel
resolve_alias = _instellingen.resolve_alias

# Welk soort jaar de reeksen van de dashboards hebben, voor hun labels (#904, #847). Ingeschrevenen en eerstejaars (ho
# STUDIEJAAR, mbo JAAR) en de cohorten van het rendement (het jaar van de eerstejaars) zijn schooljaren: 2025 is
# 2025/26. De gediplomeerden (ho DIPLOMAJAAR, mbo de DIP…-kolommen) hebben een diplomajaar: bij ho legt DUO niet vast of
# dat een kalender- of studiejaar is, dus het blijft een jaartal (CH-41, tools/periode.GEEN_SCHOOLJAAR). Mbo-kolom j is
# diplomajaar j, peildatum 1 oktober j (domeinregel mbo-diplomakolom-jaar, #1591); DUO zegt niet welk studiejaar dat
# is, dus ook die blijft een jaartal. Het rendement deelt cohort c door kolom c + 3: de diploma's van drie jaar later.
PERIODEN = {
    "ingeschrevenen": periode.jaarsoort("STUDIEJAAR"),
    "eerstejaars": periode.jaarsoort("STUDIEJAAR"),
    "cohorten": periode.jaarsoort("STUDIEJAAR"),
    "gediplomeerden": periode.jaarsoort("DIPLOMAJAAR"),
}


# ─── Wat er niet laadde (#901) ───────────────────────────────────────────────

BRON_NIET_BESCHIKBAAR = "De DUO-data is nu niet beschikbaar. Probeer het over een paar minuten opnieuw."


@dataclass(frozen=True)
class Onderdeel:
    """Een onderdeel dat een dashboard kan missen: de naam zoals de gebruiker hem leest, en de bron erachter. Aan de
    bron ziet de frontend welke gaten bij welk dashboard horen: /api/dashboard/regio dient er twee."""

    naam: str
    bron: str


class BronNietBeschikbaar(Exception):
    """De instelling is niet te vinden omdat een hoofdbron niet laadde: dat is geen "niet gevonden" (#901)."""

    def __init__(self) -> None:
        super().__init__(BRON_NIET_BESCHIKBAAR)


@dataclass
class _Gaten:
    """Wat er tijdens één dashboardlading niet laadde: onderdeel → reden, en of een hoofdbron uitviel."""

    onderdelen: dict[Onderdeel, str] = field(default_factory=dict)
    hoofdbron_mislukt: bool = False


# Per lading, in de thread die laadt: de onderdelen hieronder melden hun gat zonder dat elke aanroep een lijst
# doorgeeft. Buiten een dashboardlading (een test die een onderdeel los aanroept) is er geen verzameling.
_gaten: contextvars.ContextVar[_Gaten | None] = contextvars.ContextVar("dashboard_gaten", default=None)


def _reden(e: Exception) -> str:
    """Waarom een onderdeel ontbreekt, in woorden voor de gebruiker; nooit de fouttekst zelf (#502)."""
    if isinstance(e, (TimeoutError, httpx.TimeoutException)):
        return "de bron antwoordde niet op tijd"
    if isinstance(e, httpx.HTTPStatusError):
        return f"de bron antwoordde met HTTP {e.response.status_code}"
    if isinstance(e, (OSError, httpx.TransportError)):
        return "de bron was niet bereikbaar"
    return "de data van de bron kon niet worden verwerkt"


def niet_beschikbaar(
    e: Exception, bericht: str, *args, onderdeel: Onderdeel | None = None, instelling: str | None = None
) -> None:
    """Een onderdeel dat niet laadt: op WARNING het type en een kenmerk, de traceback op DEBUG (#819).

    Met `onderdeel` komt het gat ook in de payload (`niet_beschikbaar`), zodat het dashboard het noemt in plaats van
    het onderdeel stil weg te laten (#901). De fouttekst van httpx citeert de request-URL, een traceback de waarden
    in de aanroep (#502): die gaan niet mee. De gevraagde `instelling` is een ongevalideerde queryparameter, dus
    gebruikerstekst: op WARNING alleen haar lengte en hash, de naam zelf op DEBUG (#907).
    """
    if instelling is None:
        logger.warning(bericht + ": %s", *args, foutkenmerk(e))
        logger.debug(bericht, *args, exc_info=e)
    else:
        logger.warning(bericht + " (%s): %s", *args, tekst_kenmerk(instelling, "instelling_"), foutkenmerk(e))
        logger.debug(bericht + " voor %s", *args, instelling, exc_info=e)
    gaten = _gaten.get()
    if gaten is not None and onderdeel is not None:
        gaten.onderdelen.setdefault(onderdeel, _reden(e))


def hoofdbron_niet_beschikbaar(e: Exception, bericht: str, instelling: str) -> None:
    """De lading die zegt of de instelling bestaat, mislukte: wordt ze nergens gevonden, dan is dat een storing."""
    niet_beschikbaar(e, bericht, instelling=instelling)
    gaten = _gaten.get()
    if gaten is not None:
        gaten.hoofdbron_mislukt = True


def dashboardlading(laad: Callable[[str], dict]) -> Callable[[str], dict]:
    """Een dashboard-eindpunt: verzamelt wat er niet laadde en zet het in de payload (#901).

    - Niet gevonden terwijl een hoofdbron uitviel: BronNietBeschikbaar, geen `gevonden: False` met "pas de naam aan".
    - Gevonden met gaten: `niet_beschikbaar` = [{onderdeel, bron, reden}], in de volgorde waarin ze uitvielen.
    - Gevonden: `bronnen`, het bronblok van wat de lading gebruikte (#904, data/bronblok.py), en `perioden`, het
      soort jaar per reeks (PERIODEN).
    """

    @functools.wraps(laad)
    def binnen(instelling: str) -> dict:
        gaten = _Gaten()
        token = _gaten.set(gaten)
        try:
            with brongebruik.verzamel() as gebruikt:
                result = laad(instelling)
        finally:
            _gaten.reset(token)
        if not result.get("gevonden") and gaten.hoofdbron_mislukt:
            raise BronNietBeschikbaar
        if result.get("gevonden"):
            result["bronnen"] = bronblok.blok(gebruikt)
            result["perioden"] = dict(PERIODEN)
        if gaten.onderdelen:
            result["niet_beschikbaar"] = [
                {"onderdeel": o.naam, "bron": o.bron, "reden": r} for o, r in gaten.onderdelen.items()
            ]
        return result

    return binnen


def poging(laad: Callable[..., dict | None], *args) -> dict | None:
    """Zoek de instelling in één sector. Vindt de poging haar niet, dan tellen de bestanden die ze daarvoor laadde
    niet als gebruikt: een mbo-dashboard rust niet op p01hoinges omdat de ho-poging daar de naam zocht (#904)."""
    with brongebruik.verzamel() as gebruikt:
        uit = laad(*args)
    if uit:
        brongebruik.meld(*gebruikt)
    return uit


MAX_SUGGESTIONS = 5  # zoveel toont het dashboard
# Een suggestie hoort bij een tikfout (#1102): "ROC Mondrian" lijkt voor 0,96 op "ROC Mondriaan", maar "Horizon College"
# lijkt voor 0,73 op "Deltion College" alleen door het woord "college". Een instelling die niet in het DUO-bestand staat
# krijgt dan geen suggestie, in plaats van namen uit een ander deel van het land.
_TIKFOUT_GRENS = 0.85
# Waarom een onbekende instelling geen suggesties heeft, en waar ze wel op te vinden is (#929).
GEEN_SUGGESTIES = "Geen instellingsnaam lijkt hierop. Zoek op de naam, een afkorting of de instellingscode (BRIN)."


def tikfout_suggesties(instelling: str, namen: Iterable[str]) -> list[str]:
    """De namen die zo veel op de ingetikte naam lijken dat het een tikfout kan zijn, hooguit MAX_SUGGESTIONS,
    hoofdletterongevoelig. Met difflib, zoals de bronpakketten bij een onbekende waarde; eerder waren het de eerste
    namen van het alfabet (#901), en met een lage grens namen die alleen een woord delen (#1102)."""
    per_kleine_letters = {str(n).lower(): str(n) for n in namen}
    dichtst = difflib.get_close_matches(
        instelling.lower(), list(per_kleine_letters), n=MAX_SUGGESTIONS, cutoff=_TIKFOUT_GRENS
    )
    return [per_kleine_letters[n] for n in dichtst]
