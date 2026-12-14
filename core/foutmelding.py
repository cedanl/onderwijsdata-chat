"""Fouten centraal melden aan GlitchTip, zonder gegevens (#1699, #1701).

GlitchTip is de foutenverzamelaar van CEDA en spreekt het protocol van Sentry; de app praat ermee via `sentry-sdk`.
Standaard staat het uit: zonder `GLITCHTIP_DSN`, of met `APP_ENV=local`, start er niets en gaat er niets weg.

Wat wel weggaat, bepaalt een allowlist (`_alleen_toegestaan`, de `before_send` van de SDK): elke melding wordt
opnieuw opgebouwd uit vaste velden. Uit de melding zelf: het type van de uitzondering, de plaatsen in de code (module,
functie, regel, een pad vanaf de map van de app of het pakket), het niveau, de versie (`app_versie`, zoals `/version`)
en de omgeving. Daarbij tags en contexts die de app zelf maakt (#1701), alleen met de sleutels van `_TAGS` en
`_CONTEXTS` en met waarden van een vaste vorm (`_VORM`, of een vaste lijst):

- waar: het route-sjabloon (`/api/conversations/{conversation_id}`, nooit het pad met waarden), de HTTP-methode en
  -status, de naam van de data-tool, het `waar`-label van `log_interne_fout` (alleen uit `_WAAR`), de keten van
  uitzonderingstypen en een korte stabiele foutcode;
- omgeving: Python, OS, architectuur, versies van een vaste lijst bibliotheken, installatiewijze, CPU en geheugen in
  klassen, de commit (`GIT_COMMIT`) en een run-id (toeval per proces, niet afgeleid van een sessie of account);
- verloop: het model, de duur van de beurt of de tool, de latentie en de tokens van de laatste modelaanroep, in klassen.

Een `fingerprint` op type plus codeplaats (module en functie van het diepste eigen frame) groepeert dezelfde oorzaak
met een andere tekst onder één issue.

Nooit de fouttekst, lokale variabelen, broncode, logargumenten, request, gebruiker, servernaam, breadcrumbs, of tags,
contexts en extra's die iets anders dan deze module zette: daarin kan een vraag, een gesprek of een pad met een
gebruikersnaam staan (#502). Van een logregel gaat alleen het sjabloon mee (`"Tool %s faalde: %s"`), en alleen als de
regel uit de eigen code komt; een regel uit een pakket kan een f-string met invoer zijn en krijgt een vaste tekst. Gaat
er in de filter iets mis, dan gaat de melding niet weg.

Een fout in het melden raakt de app nooit: elke stap vangt zijn eigen fouten af, en een onbereikbare GlitchTip kost
bij het stoppen hooguit `_STOPTIJD` seconden. Zonder melden rekent de module niets uit: de omgeving wordt pas bij een
geslaagde `start_foutmelding` bepaald.
"""

import hashlib
import logging
import math
import os
import platform
import re
import time
import uuid
from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from importlib import metadata
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_APP_MAP = Path(__file__).resolve().parent.parent
_STOPTIJD = 1.0

# Velden van de melding die als ze zijn meegaan: vaste waarden of waarden die de app zelf zet.
_TOPVELDEN = ("event_id", "timestamp", "level", "platform", "release", "environment", "logger")
_FRAMEVELDEN = {"module": str, "function": str, "lineno": int, "in_app": bool}
_LOGREGEL_ZONDER_TEKST = "Logregel buiten de eigen code (tekst weggelaten)"

# De vorm van elke tag- en contextwaarde (#1701): kort, zonder spatie, @, ?, = of andere tekens van vrije tekst. Een
# waarde die niet past, gaat niet mee (ze wordt niet ingekort of opgeschoond: dan bleef een deel van de invoer staan).
_VORM = re.compile(r"[A-Za-z0-9._/{}:^+<>-]{1,200}")
_COMMIT = re.compile(r"[0-9a-f]{7,40}")

# Tags en contexts: alleen deze sleutels. Een context noemt per veld de sleutel in de velden van `_velden`.
_TAGS = ("route", "methode", "status", "waar", "tool", "model", "foutcode", "keten", "run", "commit", "installatie")
_CONTEXTS: dict[str, dict[str, str]] = {
    "runtime": {"name": "python_impl", "version": "python"},
    "os": {"name": "os_naam", "version": "os_versie"},
    "omgeving": {v: v for v in ("arch", "installatie", "cpu", "geheugen_gib", "commit", "run")},
    "verloop": {v: v for v in ("model", "duur_beurt_ms", "duur_tool_ms", "latentie_ms", "tokens")},
    "fout": {v: v for v in ("keten", "foutcode", "route", "methode", "status", "waar", "tool")},
}
# De bibliotheken waarvan de versie meegaat (context `bibliotheken`); een andere naam komt er nooit in.
_BIBLIOTHEKEN = (
    "fastapi",
    "starlette",
    "uvicorn",
    "pydantic",
    "litellm",
    "openai",
    "httpx",
    "mcp",
    "sentry-sdk",
    "pandas",
    "numpy",
    "plotly",
    "onderwijsbronnen",
)
_METHODEN = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
# De `waar`-labels van log_interne_fout: alleen deze gaan mee. Een label met een detail erachter ("kernzin <naam>",
# "verwerking (<actie>)", "model/API (<uitleg>)") houdt alleen het begin; een route ("GET /api/...") wordt "route" (het
# sjabloon staat in de tag `route`); elk ander label wordt "overig". tests/test_foutmelding.py houdt de lijst bij de code.
_WAAR = frozenset(
    {
        "actualiteit",
        "bronlinks",
        "bronnen",
        "citaties",
        "controlestappen",
        "formulier in de sessie",
        "formulierroute",
        "herstel vooraf",
        "hoofdgetal",
        "kernzinnen",
        "OIDC-callback",
        "premisse",
        "rapport",
        "rapportfiguur",
        "recept controlestap",
        "sessie zonder berichten",
        "toolloop, deels bewaard",
        "vaste maat",
        "vervolgbronnen",
        "vervolgvragen",
        "vorige werkwijze",
    }
)
_WAAR_MET_DETAIL = ("controle", "kernzin", "model/API", "verwerking")
_WAAR_ROUTE = "route"
_WAAR_OVERIG = "overig"
_WAAR_LABELS = _WAAR | set(_WAAR_MET_DETAIL) | {_WAAR_ROUTE, _WAAR_OVERIG}
# Emmers voor CPU en geheugen (GiB): (ondergrens, bovengrens], de laatste open.
_CPU_EMMERS = (1, 2, 4, 8, 16, 32, 64)
_GEHEUGEN_EMMERS = (1, 2, 4, 8, 16, 32, 64, 128, 256)
# Waar de aanroeper de context van een fout meegeeft (meld_uitzondering): in de hint, die nooit wordt verstuurd.
_HINT = "foutcontext"

# Staat het melden aan in dit proces? Alleen start_foutmelding zet dit; meld_uitzondering kijkt ernaar, zodat de SDK
# zonder DSN nooit wordt geïmporteerd.
_actief = False
# De omgeving van dit proces, één keer bepaald bij een geslaagde start (`_omgeving`); zonder melden leeg.
_statisch: dict[str, Any] = {}
# Het verloop van de beurt waarin een fout valt (`beurt`, `modelaanroep`); None buiten een beurt of zonder melden.
_VERLOOP: ContextVar[dict[str, Any] | None] = ContextVar("foutmelding_verloop", default=None)


def start_foutmelding(dsn: str | None = None, omgeving: str | None = None, transport: Any = None) -> bool:
    """Zet het melden aan als er een DSN is en de omgeving niet `local` is; True als het aanstaat.

    `dsn` en `omgeving` vallen terug op `GLITCHTIP_DSN` en `APP_ENV` uit `config.Config`; `transport` is voor de
    tests (een eigen `sentry_sdk.transport.Transport`). De DSN komt nooit in het log."""
    global _actief, _statisch
    from config import Config

    dsn = (Config.GLITCHTIP_DSN if dsn is None else dsn) or ""
    omgeving = Config.APP_ENV if omgeving is None else omgeving
    if not dsn.strip() or omgeving == "local":
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.atexit import AtexitIntegration
        from sentry_sdk.integrations.dedupe import DedupeIntegration
        from sentry_sdk.integrations.excepthook import ExcepthookIntegration
        from sentry_sdk.integrations.logging import LoggingIntegration, ignore_logger_for_events

        from core.appversie import app_versie

        sentry_sdk.init(
            dsn=dsn.strip(),
            release=app_versie(Config.APP_VERSION),
            environment=omgeving,
            before_send=_alleen_toegestaan,
            transport=transport,
            server_name="",
            shutdown_timeout=_STOPTIJD,
            max_breadcrumbs=0,
            max_request_body_size="never",
            attach_stacktrace=False,
            traces_sample_rate=0,
            auto_session_tracking=False,
            send_client_reports=False,
            # Alleen de integraties hieronder, geen automatische (FastAPI, httpx, litellm, ...): die voegen request-,
            # prompt- of spandata toe, en een onverwachte fout in een route komt al via log_interne_fout.
            default_integrations=False,
            auto_enabling_integrations=False,
            integrations=[
                # Een ERROR-regel wordt een melding; geen breadcrumbs en geen Sentry Logs.
                LoggingIntegration(level=None, event_level=logging.ERROR, breadcrumb_level=None),
                DedupeIntegration(),
                AtexitIntegration(),
                ExcepthookIntegration(),
            ],
            # De SDK verzamelt zo zelf al niets van gebruiker, verzoek of variabelen; de allowlist is de garantie.
            data_collection={
                "user_info": False,
                "cookies": {"mode": "off"},
                "http_headers": {"request": {"mode": "off"}},
                "http_bodies": [],
                "url_query_params": {"mode": "off"},
                "graphql": {"document": False, "variables": False},
                "gen_ai": {"inputs": False, "outputs": False},
                "mcp": {"inputs": False, "outputs": False},
                "database_query_data": False,
                "queues": False,
                "stack_frame_variables": False,
                "frame_context_lines": 0,
            },
        )
        # De ERROR-regel van log_interne_fout heeft geen traceback (die staat op DEBUG); de fout zelf gaat via
        # meld_uitzondering, met stacktrace. Zo wordt één interne fout één melding. Net zo de regel van een toolfout
        # (tools/fouten.py): de fout gaat daar via meld_uitzondering, met de naam van de tool.
        ignore_logger_for_events("core.errors")
        ignore_logger_for_events("tools.fouten")
    except Exception as exc:
        # Ook een ImportError (sentry-sdk ontbreekt) of een ongeldige DSN: de app start gewoon, zonder melden.
        logger.warning("Foutmelding naar GlitchTip niet gestart: %s", type(exc).__name__)
        return False
    _statisch = _omgeving()
    _actief = True
    logger.info("Foutmelding naar GlitchTip staat aan (omgeving %s)", omgeving)
    return True


def stop_foutmelding(timeout: float = _STOPTIJD) -> None:
    """Verstuur wat nog wacht (hooguit `timeout` seconden) en zet het melden uit; zonder melden doet dit niets."""
    global _actief, _statisch
    if not _actief:
        return
    _actief = False
    _statisch = {}
    try:
        import sentry_sdk

        sentry_sdk.get_client().close(timeout=timeout)
        sentry_sdk.get_global_scope().set_client(None)
    except Exception as exc:
        logger.warning("Foutmelding naar GlitchTip niet netjes gestopt: %s", type(exc).__name__)


def meld_uitzondering(exc: BaseException, **context: Any) -> None:
    """Meld een afgevangen uitzondering (met stacktrace) als het melden aanstaat; zwijgt bij elke fout.

    `context` is wat de aanroeper van de fout weet: `route` (het sjabloon), `methode`, `status`, `waar`, `tool`,
    `model`, `duur_tool` (seconden). Het gaat via de hint naar de filter, die alleen de sleutels en vormen van de
    allowlist doorlaat; de hint zelf wordt nooit verstuurd."""
    if not _actief:
        return
    try:
        import sentry_sdk
        from sentry_sdk.utils import event_from_exception

        # Zoals sentry_sdk.capture_exception, met de context van de aanroeper in de hint.
        event, hint = event_from_exception(exc)
        hint[_HINT] = context
        sentry_sdk.capture_event(event, hint=hint)
    except Exception:
        logger.debug("Foutmelding naar GlitchTip mislukt", exc_info=True)


@contextmanager
def beurt(model: str | None = None) -> Generator[None]:
    """Een beurt van de chat: een melding daarbinnen krijgt het model, de duur van de beurt tot de fout en de latentie
    en tokens van de laatste modelaanroep (`modelaanroep`), in klassen. Zonder melden doet dit niets."""
    token = _VERLOOP.set({"begin": time.monotonic(), "model": model}) if _actief else None
    try:
        yield
    finally:
        if token is not None:
            try:
                _VERLOOP.reset(token)
            except ValueError:  # een andere context dan bij het begin: dan alleen deze leegmaken
                _VERLOOP.set(None)


def modelaanroep(model: str, latentie: float, tokens: int) -> None:
    """Noteer de laatste modelaanroep van de beurt (agent/loop.py): het model, de duur in seconden en de tokens."""
    stand = _VERLOOP.get()
    if stand is not None:
        stand.update(model=model, latentie=latentie, tokens=tokens)


def klasse(n: float) -> str:
    """Een aantal of duur als klasse van een macht van tien, nooit de waarde zelf: 0 geeft "0", 0.5 "0-10^0",
    9 "10^0-10^1", 999 "10^2-10^3" en 1000 "10^3-10^4". Een negatieve waarde telt als 0."""
    if isinstance(n, bool) or not isinstance(n, int | float) or not math.isfinite(n):
        return "onbekend"
    if n <= 0:
        return "0"
    if n < 1:
        return "0-10^0"
    macht = len(str(int(n))) - 1
    return f"10^{macht}-10^{macht + 1}"


def emmer(n: float, grenzen: tuple[float, ...]) -> str:
    """Een waarde in een vaste emmer (ondergrens, bovengrens]: met grenzen (1, 2, 4) geeft 1 "0-1", 2 "1-2", 3 "2-4" en
    5 "4+"."""
    onder: float = 0
    for boven in grenzen:
        if n <= boven:
            return f"{onder}-{boven}"
        onder = boven
    return f"{onder}+"


def waar_label(waar: str) -> str:
    """Het label van `waar` dat mee mag: uit `_WAAR`, het begin van een label met detail, "route" of "overig"."""
    if waar in _WAAR or waar in _WAAR_MET_DETAIL:
        return waar
    for begin in _WAAR_MET_DETAIL:
        if waar.startswith(begin + " "):
            return begin
    if waar.split(" ", 1)[0] in _METHODEN:
        return _WAAR_ROUTE
    return _WAAR_OVERIG


# ── De omgeving, één keer per proces ──


def _omgeving() -> dict[str, Any]:
    """Python, OS, architectuur, installatie, CPU, geheugen, commit, bibliotheken en een run-id; elk veld apart, een
    veld dat niet te bepalen is ontbreekt."""
    from config import Config

    velden: dict[str, Callable[[], Any]] = {
        "python": platform.python_version,
        "python_impl": platform.python_implementation,
        "os_naam": platform.system,
        "os_versie": platform.release,
        "arch": platform.machine,
        "installatie": _installatie,
        "cpu": _cpu,
        "geheugen_gib": _geheugen,
        "commit": lambda: Config.GIT_COMMIT if _COMMIT.fullmatch(Config.GIT_COMMIT or "") else None,
        "bibliotheken": _bibliotheken,
    }
    uit: dict[str, Any] = {"run": uuid.uuid4().hex[:12]}
    for naam, bepaal in velden.items():
        try:
            uit[naam] = bepaal()
        except Exception:
            continue
    return uit


def _installatie() -> str:
    """Hoe de app draait: in Kubernetes, in een container (Docker, Podman) of niet; alleen of een variabele bestaat,
    nooit haar waarde."""
    if "KUBERNETES_SERVICE_HOST" in os.environ:
        return "kubernetes"
    if Path("/.dockerenv").exists():
        return "docker"
    if Path("/run/.containerenv").exists():
        return "podman"
    return "geen-container"


def _cpu() -> str | None:
    aantal = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    return emmer(aantal, _CPU_EMMERS) if aantal else None


def _geheugen() -> str:
    """Het geheugen in GiB als emmer: de grens van de container (cgroup v2) als die lager is, anders het fysieke."""
    totaal = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    try:
        grens = Path("/sys/fs/cgroup/memory.max").read_text().strip()
    except OSError:
        grens = ""
    if grens.isdigit():
        totaal = min(totaal, int(grens))
    return emmer(totaal / 2**30, _GEHEUGEN_EMMERS)


def _bibliotheken() -> dict[str, str]:
    uit = {}
    for naam in _BIBLIOTHEKEN:
        try:
            uit[naam] = metadata.version(naam)
        except metadata.PackageNotFoundError:
            continue
    return uit


# ── De filter ──


def _alleen_toegestaan(event: Any, hint: Any) -> Any:
    """De `before_send`: een nieuwe melding uit de allowlist; None (niet versturen) als dat misgaat.

    `Any` en geen `dict`: de SDK typeert de melding als zijn eigen (private) TypedDict `Event`."""
    try:
        return _nieuwe_melding(event, hint)
    except Exception:
        return None


def _nieuwe_melding(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
    nieuw: dict[str, Any] = {k: event[k] for k in _TOPVELDEN if isinstance(event.get(k), str | int | float)}

    if "logentry" in event or "message" in event or "log_record" in hint:
        nieuw["logentry"] = {"message": _logsjabloon(hint.get("log_record"))}

    waarden = [w for w in (((event.get("exception") or {}).get("values")) or []) if isinstance(w, dict)]
    if waarden:
        nieuw["exception"] = {"values": [_uitzondering(w) for w in waarden]}

    # Wat de app zelf weet: de omgeving, het verloop van de beurt, de context van de aanroeper. Nooit de tags of
    # contexts van het event: die kan iets anders hebben gezet (sentry_sdk.set_tag, een integratie).
    velden: dict[str, Any] = {**_statisch, **_velden({**_verloop(), **(hint.get(_HINT) or {})})}
    if waarden:
        # De laatste waarde is de uitzondering die werd gemeld; de eerdere zijn haar oorzaak en context.
        vingerafdruk = _vingerafdruk(waarden[-1])
        nieuw["fingerprint"] = vingerafdruk
        velden["foutcode"] = hashlib.sha256(":".join(vingerafdruk).encode()).hexdigest()[:8]
        velden["keten"] = "<".join(_vorm(w.get("type")) or "?" for w in reversed(waarden[-5:]))

    if tags := {k: v for k in _TAGS if _toegestaan(k, v := velden.get(k))}:
        nieuw["tags"] = tags
    contexts: dict[str, dict[str, Any]] = {}
    for naam, bronnen in _CONTEXTS.items():
        if inhoud := {veld: v for veld, bron in bronnen.items() if _toegestaan(bron, v := velden.get(bron))}:
            contexts[naam] = inhoud
    bibliotheken = velden.get("bibliotheken")
    if not isinstance(bibliotheken, dict):
        bibliotheken = {}
    if versies := {n: v for n in _BIBLIOTHEKEN if _vorm(v := bibliotheken.get(n))}:
        contexts["bibliotheken"] = versies
    if contexts:
        nieuw["contexts"] = contexts
    return nieuw


def _verloop() -> dict[str, Any]:
    """Het verloop van de beurt tot nu (`beurt`): model, duur, en latentie en tokens van de laatste modelaanroep."""
    stand = _VERLOOP.get()
    if not stand:
        return {}
    uit = {k: stand[k] for k in ("model", "latentie", "tokens") if stand.get(k) is not None}
    uit["duur_beurt"] = time.monotonic() - stand["begin"]
    return uit


def _velden(ruw: dict[str, Any]) -> dict[str, str]:
    """De context van een fout als korte waarden: methode en `waar` uit een vaste lijst, een status als getal, duur en
    tokens als klasse. De vorm toetst `_nieuwe_melding` daarna nog eens per veld."""
    uit: dict[str, str] = {}
    for sleutel in ("route", "tool", "model"):
        if isinstance(waarde := ruw.get(sleutel), str):
            uit[sleutel] = waarde
    if isinstance(methode := ruw.get("methode"), str):
        uit["methode"] = methode if methode in _METHODEN else _WAAR_OVERIG
    if isinstance(status := ruw.get("status"), int) and 100 <= status <= 599:
        uit["status"] = str(status)
    if isinstance(waar := ruw.get("waar"), str):
        uit["waar"] = waar_label(waar)
    for sleutel in ("duur_beurt", "duur_tool", "latentie"):
        if isinstance(seconden := ruw.get(sleutel), int | float):
            uit[f"{sleutel}_ms"] = klasse(seconden * 1000)
    if isinstance(tokens := ruw.get("tokens"), int):
        uit["tokens"] = klasse(tokens)
    return uit


def _vorm(waarde: Any) -> str | None:
    return waarde if isinstance(waarde, str) and _VORM.fullmatch(waarde) else None


def _toegestaan(sleutel: str, waarde: Any) -> bool:
    """Mag deze waarde onder deze sleutel mee? `waar` alleen als label uit de vaste lijst, de rest in de vaste vorm."""
    if sleutel == "waar":
        return waarde in _WAAR_LABELS
    return _vorm(waarde) is not None


def _vingerafdruk(waarde: dict[str, Any]) -> list[str]:
    """Type plus codeplaats (module, functie) van het diepste frame uit de eigen code, anders het diepste frame: zo
    groepeert GlitchTip op de oorzaak, niet op de tekst of het regelnummer."""
    frames = [f for f in ((waarde.get("stacktrace") or {}).get("frames") or []) if isinstance(f, dict)]
    eigen = [f for f in frames if isinstance(p := f.get("abs_path"), str) and p and _eigen_code(p)]
    frame = (eigen or frames or [{}])[-1]
    return [_vorm(waarde.get("type")) or "?", _vorm(frame.get("module")) or "?", _vorm(frame.get("function")) or "?"]


def _logsjabloon(record: Any) -> str:
    """Het sjabloon van een logregel uit de eigen code, zonder argumenten; anders een vaste tekst."""
    if isinstance(record, logging.LogRecord) and isinstance(record.msg, str) and _eigen_code(record.pathname):
        return record.msg
    return _LOGREGEL_ZONDER_TEKST


def _uitzondering(waarde: dict[str, Any]) -> dict[str, Any]:
    """Type, module en mechanisme van een uitzondering met haar frames; nooit `value` (de fouttekst)."""
    nieuw: dict[str, Any] = {k: waarde[k] for k in ("type", "module") if isinstance(waarde.get(k), str)}
    mechanisme = waarde.get("mechanism")
    if isinstance(mechanisme, dict) and isinstance(mechanisme.get("type"), str):
        nieuw["mechanism"] = {"type": mechanisme["type"]}
    frames = ((waarde.get("stacktrace") or {}).get("frames")) or []
    nieuw["stacktrace"] = {"frames": [_frame(f) for f in frames if isinstance(f, dict)]}
    return nieuw


def _frame(frame: dict[str, Any]) -> dict[str, Any]:
    """Alleen de plaats in de code: module, functie, regel, in_app en een pad zonder map van de server."""
    nieuw = {k: frame[k] for k, soort in _FRAMEVELDEN.items() if isinstance(frame.get(k), soort)}
    pad = frame.get("abs_path") or frame.get("filename")
    if isinstance(pad, str) and pad:
        nieuw["filename"] = _relatief(pad)
    return nieuw


def _relatief(pad: str) -> str:
    """Een pad vanaf de map van de app of van site-packages (`agent/run.py`, `litellm/main.py`), anders alleen de
    bestandsnaam: zo staat er nooit een thuismap of gebruikersnaam in (zoals `core.errors._bestand`)."""
    p = Path(pad)
    if "site-packages" in p.parts:
        return "/".join(p.parts[p.parts.index("site-packages") + 1 :])
    if not p.is_absolute():
        # Sentry geeft het pad vanaf een map in sys.path; alleen een bestand van de app houdt zijn mappen.
        return p.as_posix() if ".." not in p.parts and (_APP_MAP / p).is_file() else p.name
    try:
        return p.resolve().relative_to(_APP_MAP).as_posix()
    except (ValueError, OSError):
        return p.name


def _eigen_code(pad: str) -> bool:
    """Staat dit bestand in de app zelf, niet in een geïnstalleerd pakket?"""
    p = Path(pad)
    if "site-packages" in p.parts or ".venv" in p.parts:
        return False
    try:
        p.resolve().relative_to(_APP_MAP)
    except (ValueError, OSError):
        return False
    return True
