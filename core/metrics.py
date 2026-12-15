"""Metrics voor de productiemonitoring (#678): `GET /metrics` in het tekstformaat van Prometheus (routes/metrics.py).

De standaardregistry van `prometheus_client`, zonder multiprocess-modus: een pod draait één uvicorn-proces (Dockerfile),
dus elke waarde hier is die van één pod. De procesmetrics van de bibliotheek (`process_*`, `python_gc_*`) komen mee.

Labels zijn begrensd: een routesjabloon (`/api/conversations/{conv_id}`, nooit het pad zelf), een vaste methode, de
statuscode, een modelnaam uit het aanbod (`core.config.toegestaan_model`) en vaste woorden. Nooit een gebruikersnaam,
pseudoniem, vraagtekst of sleutel-ID: dan groeit het aantal reeksen per gebruiker en staat er een persoon in de metrics.

Elke meetfunctie is goedkoop en gooit nooit: een fout in het meten mag geen verzoek, run of limiet breken.

De tellers van wat er tegelijk loopt (core/gelijktijdig.py) staan er als gauges per pod: ze worden pas bij een scrape
gelezen (`_Bezetting`), dus het tellen zelf verandert niet.

De kwaliteitstellers (#1250) tellen wat de logregels CONTROLES, HERKANSING, ANTWOORD INGEHOUDEN, STAPPENBUDGET OP,
TOOL OP SLOT, TOOL LIMIET en TOOL_AFGEKAPT zeggen, voor de wekelijkse audit (scripts/kwaliteitsaudit.py). Hun labels
komen uit vaste lijsten: de controles van agent/controles.py, de tools van de app en vaste woorden; al het andere telt
als `overig`.
"""

import contextlib
import logging
import time
from collections.abc import Iterable, Mapping
from functools import cache
from typing import Any, Protocol

from prometheus_client import REGISTRY, Counter, Histogram, disable_created_metrics
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

PREFIX = "edudata"

# Geen `_created`-reeks naast elke teller: die verdubbelt de uitvoer en de tijdreeksen, en `rate()` heeft haar niet nodig.
disable_created_metrics()

# Methoden die een label krijgen; een andere (een client kan elke naam sturen) telt als ANDERS.
_METHODEN = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
# Een verzoek dat op geen route paste (een 404 van de router zelf, of een fout ervoor): één label, niet het pad.
GEEN_ROUTE = "<geen route>"

# Seconden: een API-aanroep in honderdsten, een koude dashboardlading tot 90 s (DASHBOARD_TIMEOUT_S).
_HTTP_GRENZEN = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120)
# Een modelaanroep: de eerste chunk in seconden, het geheel tot minuten (RUN_TIMEOUT_S, GENEREER_TIMEOUT_S).
_EERSTE_CHUNK_GRENZEN = (0.25, 0.5, 1, 2, 3, 5, 10, 20, 30, 60, 120)
_MODEL_GRENZEN = (0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300, 600)
# Een chatbeurt (#1453): de eerste antwoordtekst in seconden tot de tijdsgrens van de run, en het aantal modelrondes tot
# het stappenbudget (MAX_TOOL_ITERATIONS, standaard 25).
_EERSTE_TEKST_GRENZEN = (1, 2, 5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 300)
_RONDE_GRENZEN = (0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25)

HTTP_VERZOEKEN = Counter(
    f"{PREFIX}_http_requests",
    "HTTP-verzoeken per methode, routesjabloon en statuscode.",
    ("method", "route", "status"),
)
HTTP_DUUR = Histogram(
    f"{PREFIX}_http_request_duration_seconds",
    "Duur van een HTTP-verzoek tot het antwoord klaar is, per methode en routesjabloon.",
    ("method", "route"),
    buckets=_HTTP_GRENZEN,
)
HTTP_5XX = Counter(
    f"{PREFIX}_http_server_errors",
    "HTTP-verzoeken met een 5xx-antwoord, per methode en routesjabloon.",
    ("method", "route"),
)

MODEL_AANROEPEN = Counter(
    f"{PREFIX}_model_calls",
    "Modelaanroepen per model en uitkomst (ok, gestopt, geannuleerd, afgebroken_runlimiet, fout), zoals MODELAANROEP.",
    ("model", "outcome"),
)
MODEL_FOUTEN = Counter(
    f"{PREFIX}_model_call_errors",
    "Mislukte modelaanroepen per model: een fout van de provider of de harde grens van de run (afgebroken_runlimiet).",
    ("model",),
)
MODEL_DUUR = Histogram(
    f"{PREFIX}_model_call_duration_seconds",
    "Duur van een modelaanroep tot het einde van de stroom, de stop of de fout.",
    ("model",),
    buckets=_MODEL_GRENZEN,
)
MODEL_EERSTE_CHUNK = Histogram(
    f"{PREFIX}_model_first_chunk_seconds",
    "Seconden tot de eerste chunk van het model (time to first token), per aanroep die er een kreeg.",
    ("model",),
    buckets=_EERSTE_CHUNK_GRENZEN,
)
BEURT_EERSTE_TEKST = Histogram(
    f"{PREFIX}_beurt_eerste_tekst_seconden",
    "Seconden van het begin van een chatbeurt tot de eerste antwoordtekst naar de client, per beurt met tekst (BEURT).",
    ("model",),
    buckets=_EERSTE_TEKST_GRENZEN,
)
BEURT_MODELRONDES = Histogram(
    f"{PREFIX}_beurt_modelrondes",
    "Modelrondes met tools per chatbeurt, de eerste ronde en de herkansing samen (BEURT).",
    ("model",),
    buckets=_RONDE_GRENZEN,
)
MODEL_TOKENS = Counter(
    f"{PREFIX}_model_tokens",
    "Tokens per model en richting (input, output), zoals de TOKENS-regel per run.",
    ("model", "direction"),
)

SANDBOX_RUNS = Counter(
    f"{PREFIX}_sandbox_runs",
    "Scripts van run_analysis per uitkomst: ok, fout, timeout, gestopt, bezet (geen plaats vrij), weigering (tool uit).",
    ("outcome",),
)
SANDBOX_TIMEOUTS = Counter(
    f"{PREFIX}_sandbox_timeouts",
    "Scripts van run_analysis die na de tijdslimiet zijn afgebroken.",
)

LIMIET_WEIGERINGEN = Counter(
    f"{PREFIX}_limiter_refusals",
    "Geweigerde verzoeken per limiet: een rate limit (429 of melding) of een volle plaats (Druk, MCP 503, verbindingen).",
    ("limiter",),
)
LIMIET_TERUGVAL = Counter(
    f"{PREFIX}_limiter_db_fallback",
    "Pogingen die een limiet in het geheugen van de pod telde omdat de database niet bereikbaar was (fail-open).",
    ("limiter",),
)

CONTROLE_UITKOMSTEN_TELLER = Counter(
    f"{PREFIX}_controle_uitkomsten",
    "Per antwoord per controle de uitkomst (hard, zacht, niet_gecontroleerd, ok), zoals de regel CONTROLES.",
    ("controle", "uitkomst"),
)
HERKANSINGEN = Counter(
    f"{PREFIX}_herkansingen",
    "Antwoorden die na een controle zijn ingetrokken en herschreven (HERKANSING).",
)
INGEHOUDEN_ANTWOORDEN = Counter(
    f"{PREFIX}_ingehouden_antwoorden",
    "Antwoorden die na de herkansing nog een hard probleem hadden en zijn ingehouden (ANTWOORD INGEHOUDEN).",
)
STAPPENBUDGET_OP = Counter(
    f"{PREFIX}_stappenbudget_op",
    "Vragen waarvan het stappenbudget op was, zodat een afrondronde zonder tools volgde (STAPPENBUDGET OP).",
)
TOOL_WEIGERINGEN = Counter(
    f"{PREFIX}_tool_weigeringen",
    "Toolstappen die niet (helemaal) bij het model kwamen per tool en reden: op_slot, limiet of afgekapt.",
    ("tool", "reden"),
)

# Vaste woorden voor de kwaliteitstellers (#1250); de uitkomst `niet gecontroleerd` uit het log wordt één woord.
CONTROLE_UITKOMSTEN = ("hard", "zacht", "niet_gecontroleerd", "ok")
TOOL_WEIGERREDENEN = ("op_slot", "limiet", "afgekapt")
# Een naam of woord buiten de vaste lijsten: één reeks, nooit de tekst zelf.
OVERIG = "overig"

_SANDBOX_UITKOMSTEN = frozenset({"ok", "fout", "timeout", "gestopt", "bezet", "weigering"})
_MODEL_UITKOMSTEN = frozenset({"ok", "gestopt", "geannuleerd", "afgebroken_runlimiet"})
# Een limiet zonder naam (alleen in tests) of een onverwachte naam krijgt geen eigen reeks.
_ONBENOEMD = "onbenoemd"


def _veilig(functie):
    """Meten mag nooit de aanroeper breken: een fout in het meten staat alleen op DEBUG in het log."""

    def binnen(*args: Any, **kwargs: Any) -> None:
        try:
            functie(*args, **kwargs)
        except Exception:
            logger.debug("Meten mislukt in %s", functie.__name__, exc_info=True)

    binnen.__name__ = functie.__name__
    binnen.__doc__ = functie.__doc__
    return binnen


def methode_label(methode: str) -> str:
    return methode if methode in _METHODEN else "ANDERS"


def route_label(scope: Scope) -> str:
    """Het sjabloon van de route die het verzoek afhandelde (Starlette zet haar in de scope), nooit het pad zelf."""
    route = scope.get("route")
    pad = getattr(route, "path", None)
    return pad if isinstance(pad, str) and pad else GEEN_ROUTE


@_veilig
def meet_verzoek(methode: str, route: str, status: int, duur_s: float) -> None:
    methode = methode_label(methode)
    HTTP_VERZOEKEN.labels(methode, route, str(status)).inc()
    HTTP_DUUR.labels(methode, route).observe(duur_s)
    if 500 <= status <= 599:
        HTTP_5XX.labels(methode, route).inc()


class HttpMeting:
    """ASGI-middleware die elk HTTP-verzoek telt en meet, met het routesjabloon als label.

    Een gewone ASGI-middleware, geen BaseHTTPMiddleware: een gestreamd antwoord (de export van mijn gegevens) loopt
    gewoon door. De statuscode komt uit `http.response.start`; een verzoek dat zonder antwoord met een fout eindigt,
    telt als 500 (de server stuurt dan zelf een 500).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        begin = time.perf_counter()
        status = 500

        async def send_met_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_met_status)
        finally:
            meet_verzoek(scope.get("method", ""), route_label(scope), status, time.perf_counter() - begin)


@_veilig
def meet_modelaanroep(model: str, uitkomst: str, duur_s: float, eerste_chunk_s: float | None) -> None:
    """Eén modelaanroep, met de uitkomst van MODELAANROEP (agent/loop.py); een fouttype telt als `fout`."""
    soort = uitkomst if uitkomst in _MODEL_UITKOMSTEN else "fout"
    MODEL_AANROEPEN.labels(model, soort).inc()
    if soort in ("fout", "afgebroken_runlimiet"):
        MODEL_FOUTEN.labels(model).inc()
    MODEL_DUUR.labels(model).observe(duur_s)
    if eerste_chunk_s is not None:
        MODEL_EERSTE_CHUNK.labels(model).observe(eerste_chunk_s)


@_veilig
def meet_beurt(model: str, rondes: int, eerste_tekst_s: float | None) -> None:
    """Eén chatbeurt, zoals de BEURT-regel (agent/loop.py): de modelrondes, en de tijd tot de eerste tekst als die kwam."""
    BEURT_MODELRONDES.labels(model).observe(rondes)
    if eerste_tekst_s is not None:
        BEURT_EERSTE_TEKST.labels(model).observe(eerste_tekst_s)


@_veilig
def meet_tokens(model: str, invoer: int, uitvoer: int) -> None:
    """De tokens van een run, zoals de TOKENS-regel (agent/loop.py)."""
    if invoer > 0:
        MODEL_TOKENS.labels(model, "input").inc(invoer)
    if uitvoer > 0:
        MODEL_TOKENS.labels(model, "output").inc(uitvoer)


@_veilig
def meet_sandbox(uitkomst: str) -> None:
    soort = uitkomst if uitkomst in _SANDBOX_UITKOMSTEN else "fout"
    SANDBOX_RUNS.labels(soort).inc()
    if soort == "timeout":
        SANDBOX_TIMEOUTS.inc()


@_veilig
def meet_weigering(limiet: str | None) -> None:
    """Een geweigerd verzoek: de naam van een RateLimiter, of een vaste naam voor een volle plaats."""
    LIMIET_WEIGERINGEN.labels(limiet or _ONBENOEMD).inc()


@_veilig
def meet_terugval(limiet: str | None) -> None:
    """Een limiet telde in het geheugen omdat de database niet bereikbaar was (core/rate_limit.py)."""
    LIMIET_TERUGVAL.labels(limiet or _ONBENOEMD).inc()


# ── Kwaliteitstellers voor de wekelijkse audit (#1250) ───────────────────────


@cache
def controlenamen() -> frozenset[str]:
    """De controles van een antwoord (agent/controles.py); hier en niet bovenaan, zodat core de agent niet laadt."""
    from agent.controles import CONTROLENAMEN

    return frozenset(CONTROLENAMEN)


@cache
def toolnamen() -> frozenset[str]:
    """Elke tool van de app, ook die achter een vlag of sleutel (tools.LABELS); hier om dezelfde reden."""
    from tools import LABELS

    return frozenset(LABELS)


def controle_label(naam: str) -> str:
    return naam if naam in controlenamen() else OVERIG


def uitkomst_label(uitkomst: str) -> str:
    woord = str(uitkomst).replace(" ", "_")
    return woord if woord in CONTROLE_UITKOMSTEN else OVERIG


def tool_label(naam: str) -> str:
    return naam if naam in toolnamen() else OVERIG


def reden_label(reden: str) -> str:
    return reden if reden in TOOL_WEIGERREDENEN else OVERIG


@_veilig
def meet_controles(per_controle: Mapping[str, str]) -> None:
    """Per controle de uitkomst van één antwoord, zoals de regel CONTROLES (agent/controles.py)."""
    for naam, uitkomst in per_controle.items():
        CONTROLE_UITKOMSTEN_TELLER.labels(controle_label(naam), uitkomst_label(uitkomst)).inc()


@_veilig
def meet_herkansing() -> None:
    HERKANSINGEN.inc()


@_veilig
def meet_ingehouden() -> None:
    INGEHOUDEN_ANTWOORDEN.inc()


@_veilig
def meet_stappenbudget_op() -> None:
    STAPPENBUDGET_OP.inc()


@_veilig
def meet_toolweigering(tool: str, reden: str) -> None:
    """Een toolstap op slot, over zijn limiet of afgekapt (agent/loop.py)."""
    TOOL_WEIGERINGEN.labels(tool_label(tool), reden_label(reden)).inc()


# ── Wat er tegelijk loopt, per pod (core/gelijktijdig.py) ────────────────────


class _Bezet(Protocol):
    @property
    def bezet(self) -> int: ...

    @property
    def max_tegelijk(self) -> int: ...


class _Open(Protocol):
    @property
    def aantal(self) -> int: ...

    @property
    def meeste_per_sleutel(self) -> int: ...

    @property
    def max_per_sleutel(self) -> int: ...

    @property
    def max_totaal(self) -> int: ...


_plaatsen: dict[str, _Bezet] = {}
_verbindingen: list[_Open] = []


def volg_plaatsen(soort: str, plaatsen: _Bezet | None) -> None:
    """Toon de bezetting van deze plaatsen als `runs_running{pool=soort}` (of `sandbox_running`); None haalt ze weg."""
    if plaatsen is None:
        _plaatsen.pop(soort, None)
    else:
        _plaatsen[soort] = plaatsen


def volg_verbindingen(verbindingen: _Open) -> None:
    """Toon de open chatverbindingen van deze pod; een tweede aanroep (een herladen module) vervangt de eerste."""
    _verbindingen[:] = [verbindingen]


class _Bezetting(Collector):
    """Leest de tellers van core/gelijktijdig.py bij elke scrape; zonder labels per gebruiker."""

    def collect(self) -> Iterable[GaugeMetricFamily]:
        open_ = GaugeMetricFamily(f"{PREFIX}_websockets_open", "Open chatverbindingen (WebSockets) op deze pod.")
        per_gebruiker = GaugeMetricFamily(
            f"{PREFIX}_websockets_per_user_max",
            "Het grootste aantal open chatverbindingen van één gebruiker op deze pod (zonder te zeggen wie).",
        )
        runs = GaugeMetricFamily(
            f"{PREFIX}_runs_running",
            "Lopende runs per wachtrij op deze pod: chat (vraag, rapport), dashboard, mcp.",
            labels=("pool",),
        )
        sandbox = GaugeMetricFamily(f"{PREFIX}_sandbox_running", "Lopende sandboxprocessen van run_analysis.")
        grenzen = GaugeMetricFamily(
            f"{PREFIX}_concurrency_limit",
            "De grens per teller van wat er tegelijk mag op deze pod (core/gelijktijdig.py).",
            labels=("counter",),
        )
        if not _verbindingen:
            open_.add_metric((), 0)
            per_gebruiker.add_metric((), 0)
        if "sandbox" not in _plaatsen:
            sandbox.add_metric((), 0)
        for verbindingen in _verbindingen[:1]:
            with contextlib.suppress(Exception):
                open_.add_metric((), verbindingen.aantal)
                per_gebruiker.add_metric((), verbindingen.meeste_per_sleutel)
                grenzen.add_metric(("websockets_total",), verbindingen.max_totaal)
                grenzen.add_metric(("websockets_per_user",), verbindingen.max_per_sleutel)
        for soort, plaatsen in sorted(_plaatsen.items()):
            with contextlib.suppress(Exception):
                if soort == "sandbox":
                    sandbox.add_metric((), plaatsen.bezet)
                else:
                    runs.add_metric((soort,), plaatsen.bezet)
                grenzen.add_metric((soort,), plaatsen.max_tegelijk)
        yield from (open_, per_gebruiker, runs, sandbox, grenzen)


REGISTRY.register(_Bezetting())
