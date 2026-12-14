"""Fouten centraal melden aan GlitchTip, zonder gegevens (#1699).

GlitchTip is de foutenverzamelaar van CEDA en spreekt het protocol van Sentry; de app praat ermee via `sentry-sdk`.
Standaard staat het uit: zonder `GLITCHTIP_DSN`, of met `APP_ENV=local`, start er niets en gaat er niets weg.

Wat wel weggaat, bepaalt een allowlist (`_alleen_toegestaan`, de `before_send` van de SDK): elke melding wordt
opnieuw opgebouwd uit vaste velden. Het type van de uitzondering, de plaatsen in de code (module, functie, regel,
een pad vanaf de map van de app of het pakket), het niveau, de versie (`app_versie`, zoals `/version`) en de omgeving.
Nooit de fouttekst, lokale variabelen, broncode, logargumenten, request, gebruiker, servernaam, breadcrumbs, tags of
extra's: daarin kan een vraag, een gesprek of een pad met een gebruikersnaam staan (#502). Van een logregel gaat
alleen het sjabloon mee (`"Tool %s faalde: %s"`), en alleen als de regel uit de eigen code komt; een regel uit een
pakket kan een f-string met invoer zijn en krijgt een vaste tekst. Gaat er in de filter iets mis, dan gaat de melding
niet weg.

Een fout in het melden raakt de app nooit: elke stap vangt zijn eigen fouten af, en een onbereikbare GlitchTip kost
bij het stoppen hooguit `_STOPTIJD` seconden.
"""

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_APP_MAP = Path(__file__).resolve().parent.parent
_STOPTIJD = 1.0

# Velden van de melding die als ze zijn meegaan: vaste waarden of waarden die de app zelf zet.
_TOPVELDEN = ("event_id", "timestamp", "level", "platform", "release", "environment", "logger")
_CONTEXTVELDEN = {"os": ("name", "version"), "runtime": ("name", "version")}
_FRAMEVELDEN = {"module": str, "function": str, "lineno": int, "in_app": bool}
_LOGREGEL_ZONDER_TEKST = "Logregel buiten de eigen code (tekst weggelaten)"

# Staat het melden aan in dit proces? Alleen start_foutmelding zet dit; meld_uitzondering kijkt ernaar, zodat de SDK
# zonder DSN nooit wordt geïmporteerd.
_actief = False


def start_foutmelding(dsn: str | None = None, omgeving: str | None = None, transport: Any = None) -> bool:
    """Zet het melden aan als er een DSN is en de omgeving niet `local` is; True als het aanstaat.

    `dsn` en `omgeving` vallen terug op `GLITCHTIP_DSN` en `APP_ENV` uit `config.Config`; `transport` is voor de
    tests (een eigen `sentry_sdk.transport.Transport`). De DSN komt nooit in het log."""
    global _actief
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
        # meld_uitzondering, met stacktrace. Zo wordt één interne fout één melding.
        ignore_logger_for_events("core.errors")
    except Exception as exc:
        # Ook een ImportError (sentry-sdk ontbreekt) of een ongeldige DSN: de app start gewoon, zonder melden.
        logger.warning("Foutmelding naar GlitchTip niet gestart: %s", type(exc).__name__)
        return False
    _actief = True
    logger.info("Foutmelding naar GlitchTip staat aan (omgeving %s)", omgeving)
    return True


def stop_foutmelding(timeout: float = _STOPTIJD) -> None:
    """Verstuur wat nog wacht (hooguit `timeout` seconden) en zet het melden uit; zonder melden doet dit niets."""
    global _actief
    if not _actief:
        return
    _actief = False
    try:
        import sentry_sdk

        sentry_sdk.get_client().close(timeout=timeout)
        sentry_sdk.get_global_scope().set_client(None)
    except Exception as exc:
        logger.warning("Foutmelding naar GlitchTip niet netjes gestopt: %s", type(exc).__name__)


def meld_uitzondering(exc: BaseException) -> None:
    """Meld een afgevangen uitzondering (met stacktrace) als het melden aanstaat; zwijgt bij elke fout."""
    if not _actief:
        return
    try:
        import sentry_sdk

        sentry_sdk.capture_exception(exc)
    except Exception:
        logger.debug("Foutmelding naar GlitchTip mislukt", exc_info=True)


def _alleen_toegestaan(event: Any, hint: Any) -> Any:
    """De `before_send`: een nieuwe melding uit de allowlist; None (niet versturen) als dat misgaat.

    `Any` en geen `dict`: de SDK typeert de melding als zijn eigen (private) TypedDict `Event`."""
    try:
        return _nieuwe_melding(event, hint)
    except Exception:
        return None


def _nieuwe_melding(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
    nieuw: dict[str, Any] = {k: event[k] for k in _TOPVELDEN if isinstance(event.get(k), str | int | float)}

    contexts = {}
    for naam, velden in _CONTEXTVELDEN.items():
        bron = (event.get("contexts") or {}).get(naam)
        if isinstance(bron, dict) and (kept := {v: bron[v] for v in velden if isinstance(bron.get(v), str)}):
            contexts[naam] = kept
    if contexts:
        nieuw["contexts"] = contexts

    if "logentry" in event or "message" in event or "log_record" in hint:
        nieuw["logentry"] = {"message": _logsjabloon(hint.get("log_record"))}

    waarden = ((event.get("exception") or {}).get("values")) or []
    if uitzonderingen := [_uitzondering(w) for w in waarden if isinstance(w, dict)]:
        nieuw["exception"] = {"values": uitzonderingen}
    return nieuw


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
