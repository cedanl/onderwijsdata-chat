"""Een dag- en maandbudget aan tokens per gebruiker (#678, audit S24/F-08).

Het tokengebruik per run stond al in het log (`TOKENS`, agent/loop.py); dezelfde run telt nu ook mee in de database
(`tokengebruik`), per gebruiker en per dag. Vóór een modelrun (vraag, verduidelijking, rapport) toetst
`routes/chat.py` het budget; erboven komt er een melding en geen modelaanroep.

Het budget is in invoertoken-equivalenten, gewogen naar de verhouding van de tarieven en niet naar een prijs: nieuwe
invoer x1, uit de cache gelezen x0,1, cache geschreven x1,25, uitvoer x5. `invoer` is het totaal, de cache inbegrepen
(agent/stream.py). Zo telt een vraag die vooral de gecachete systeemprompt leest (#1027) niet als een dure vraag.

De gebruiker van een run komt uit een ContextVar die de WebSocket bij het openen zet (zoals `ho_markers.beurtvraag`):
taken en `asyncio.to_thread` erven hem. Gast (zonder login) heeft geen budget; daar gelden de berichtlimiet en de
verbindingsgrens. Een account in `TOKENBUDGET_VRIJGESTELD` (#1234) heeft ook geen budget, maar zijn runs tellen wel
mee in de database. Faalt de database, dan gaat het chatten door met een WARNING: liever even geen budget dan geen chat
(zoals core/rate_limit.py). De dag is UTC: hij begint om 01:00 Nederlandse tijd (zomer 02:00), en dat moment noemt de
melding (#1673), niet "morgen".

De client ziet zijn stand (#1462): `stand()` geeft het percentage van de strengste periode, ongeveer hoeveel vragen er
nog in passen en wanneer het budget vernieuwt; zonder pseudoniemsleutel of accountnaam. De chat stuurt hem als event
`usage` bij het openen van de verbinding en na elke run (routes/chat.py), en `GET /api/usage` geeft hem los
(routes/verbruik.py).
"""

import datetime as dt
import logging
import time
from contextvars import ContextVar

from agent.stream import Tokens
from core.config import TOKENBUDGET_DAG, TOKENBUDGET_MAAND, TOKENBUDGET_VRIJGESTELD
from core.pseudoniem import pseudoniem
from core.tijd import NL

logger = logging.getLogger(__name__)

GEWICHT_CACHE_GELEZEN = 0.1
GEWICHT_CACHE_GESCHREVEN = 1.25
GEWICHT_UITVOER = 5
GAST = "gast"
_FOUTMELDING_PAUZE_S = 60
# Wat een gemiddelde vraag kost, in invoertoken-equivalenten (docs/configuratie: "rond de 20.000"); alleen voor de
# schatting "nog ongeveer N vragen" in de stand, niet voor de toets.
VRAAGKOSTEN = 20_000

_gebruiker: ContextVar[str | None] = ContextVar("tokenbudget_gebruiker", default=None)
_laatste_foutmelding = float("-inf")

MELDING_DAG = (
    "Je hebt het budget voor vandaag bereikt. {wanneer} kun je weer vragen stellen; je gesprekken en rapporten blijven "
    "gewoon staan."
)
MELDING_MAAND = (
    "Je hebt het budget voor deze maand bereikt. Vanaf {volgende} kun je weer vragen stellen; je gesprekken en "
    "rapporten blijven gewoon staan."
)
_MAANDEN = (
    "januari",
    "februari",
    "maart",
    "april",
    "mei",
    "juni",
    "juli",
    "augustus",
    "september",
    "oktober",
    "november",
    "december",
)


def eenheden(t: Tokens) -> int:
    """De kosten van een run in invoertoken-equivalenten."""
    nieuw = max(0, t.invoer - t.cache_gelezen - t.cache_geschreven)
    return round(
        nieuw
        + t.cache_gelezen * GEWICHT_CACHE_GELEZEN
        + t.cache_geschreven * GEWICHT_CACHE_GESCHREVEN
        + t.uitvoer * GEWICHT_UITVOER
    )


def zet_gebruiker(gebruiker: str | None) -> None:
    """De gebruiker van deze verbinding; elke run die hierna in deze context start, telt voor hem."""
    _gebruiker.set(gebruiker if gebruiker and gebruiker != GAST else None)


def huidige_gebruiker() -> str | None:
    """De gebruiker van deze context (`zet_gebruiker`); None voor een gast of buiten een verbinding."""
    return _gebruiker.get()


def _nu() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _vandaag() -> dt.date:
    return _nu().date()


def dag_vernieuwing(nu: dt.datetime | None = None) -> str:
    """Wanneer het dagbudget terugkomt, in Nederlandse tijd (#1673): "vandaag om 01:00" of "morgen om 01:00".

    De grens is de volgende middernacht UTC: 01:00 in de winter, 02:00 in de zomer. "Vandaag" als die grens nog op de
    Nederlandse datum van nu valt (tussen middernacht en 01:00 's nachts), anders "morgen". `nu` zet de klok vast.
    """
    moment = nu or _nu()
    grens = dt.datetime.combine(moment.astimezone(dt.UTC).date() + dt.timedelta(days=1), dt.time(), dt.UTC)
    lokaal = grens.astimezone(NL)
    dag = "vandaag" if lokaal.date() == moment.astimezone(NL).date() else "morgen"
    return f"{dag} om {lokaal:%H:%M}"


def melding_dag(nu: dt.datetime | None = None) -> str:
    """De melding als het dagbudget op is, met het moment waarop het terugkomt (#1673)."""
    wanneer = dag_vernieuwing(nu)
    return MELDING_DAG.format(wanneer=wanneer[0].upper() + wanneer[1:])


def _sleutel(gebruiker: str) -> str:
    """Alleen een HMAC met een servergeheim gaat de database in (#1112): de accountnaam is een e-mailadres en een kale
    hash ervan is terug te rekenen."""
    return pseudoniem("tokengebruik", gebruiker)


def _aan() -> bool:
    return TOKENBUDGET_DAG > 0 or TOKENBUDGET_MAAND > 0


def _databasefout(exc: Exception) -> None:
    global _laatste_foutmelding
    nu = time.monotonic()
    if nu - _laatste_foutmelding >= _FOUTMELDING_PAUZE_S:
        _laatste_foutmelding = nu
        logger.warning("TOKENBUDGET niet beschikbaar: database niet bereikbaar (%s)", type(exc).__name__)


def boek(t: Tokens) -> None:
    """Tel een run mee voor de gebruiker van deze context. Synchroon (één databaseronde): vanuit async code via
    `asyncio.to_thread`."""
    from persistence import db

    gebruiker = _gebruiker.get()
    if not gebruiker or not _aan() or not (n := eenheden(t)):
        return
    try:
        db.tokengebruik_boek(_sleutel(gebruiker), _vandaag().isoformat(), n)
    except Exception as exc:
        _databasefout(exc)


def gebruik(gebruiker: str) -> tuple[int, int]:
    """(vandaag, deze maand) in invoertoken-equivalenten."""
    from persistence import db

    dag = _vandaag()
    return db.tokengebruik_stand(_sleutel(gebruiker), dag.isoformat(), dag.replace(day=1).isoformat())


def _volgende_maand(dag: dt.date) -> str:
    eerste = (dag.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return f"1 {_MAANDEN[eerste.month - 1]}"


def _melding(vandaag: int, maand: int) -> str | None:
    """De melding als een budget op is: eerst de maand, want die duurt langer."""
    if TOKENBUDGET_MAAND > 0 and maand >= TOKENBUDGET_MAAND:
        return MELDING_MAAND.format(volgende=_volgende_maand(_vandaag()))
    if TOKENBUDGET_DAG > 0 and vandaag >= TOKENBUDGET_DAG:
        return melding_dag()
    return None


def _heeft_budget(gebruiker: str) -> bool:
    """Gast en een vrijgesteld account (#1234) hebben geen budget, en niemand als beide grenzen op 0 staan."""
    return gebruiker != GAST and _aan() and gebruiker not in TOKENBUDGET_VRIJGESTELD


def over_budget(gebruiker: str | None) -> str | None:
    """De melding voor de gebruiker als zijn budget op is; None als er nog ruimte is (of geen budget geldt)."""
    if not gebruiker or not _heeft_budget(gebruiker):
        return None
    try:
        vandaag, maand = gebruik(gebruiker)
    except Exception as exc:
        _databasefout(exc)
        return None
    return _melding(vandaag, maand)


def _procent(gebruikt: int, budget: int) -> int:
    """Naar beneden afgerond en gekapt op 100: 99,9 % is nog geen "op"."""
    return min(100, gebruikt * 100 // budget)


def stand(gebruiker: str | None) -> dict | None:
    """De stand van het budget voor de client (#1462); None voor een gast, een vrijgesteld account, zonder budget of
    als de database niet antwoordt (met een WARNING, zoals `over_budget`).

    `periode` is de periode die het eerst op is (de minste ruimte; gelijk: de maand), met haar `percentage`,
    `vragen_over` (de ruimte gedeeld door `VRAAGKOSTEN`) en `reset` ("vandaag om 01:00", "morgen om 01:00" of
    "1 <maand>", #1673). `dag` en `maand` zijn de
    percentages per periode (None als die periode geen budget heeft), `melding` de tekst van `over_budget` als het op
    is. Geen sleutel en geen accountnaam: de payload gaat naar de browser.
    """
    if not gebruiker or not _heeft_budget(gebruiker):
        return None
    try:
        vandaag, maand = gebruik(gebruiker)
    except Exception as exc:
        _databasefout(exc)
        return None
    perioden = [
        (naam, gebruikt, budget)
        for naam, gebruikt, budget in (("maand", maand, TOKENBUDGET_MAAND), ("dag", vandaag, TOKENBUDGET_DAG))
        if budget > 0
    ]
    # De maand staat vooraan: bij gelijke ruimte wint zij, net als de melding.
    periode, gebruikt, budget = min(perioden, key=lambda p: max(0, p[2] - p[1]))
    return {
        "periode": periode,
        "percentage": _procent(gebruikt, budget),
        "vragen_over": max(0, budget - gebruikt) // VRAAGKOSTEN,
        "reset": dag_vernieuwing() if periode == "dag" else _volgende_maand(_vandaag()),
        "dag": _procent(vandaag, TOKENBUDGET_DAG) if TOKENBUDGET_DAG > 0 else None,
        "maand": _procent(maand, TOKENBUDGET_MAAND) if TOKENBUDGET_MAAND > 0 else None,
        "melding": _melding(vandaag, maand),
    }
