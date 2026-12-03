"""
Structured logging configuration for production deployment.
Provides JSON logging for Kubernetes log aggregation.
"""

import json
import logging
import re
import sys
from datetime import UTC, datetime

from core.logging_context import GEEN, VerbindingFilter

_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")

# De WebSocket-regel van uvicorn als al ingevulde tekst: adres, pad, query en de rest (`[accepted]`, `403`, ...).
_WEBSOCKET_REGEL = re.compile(r'[^"]* - "WebSocket (?P<pad>[^"?]*)(?:\?[^"]*)?"(?P<rest>[^"]*)')


class JSONFormatter(logging.Formatter):
    """
    JSON formatter for structured logging.
    Outputs logs as JSON for easy parsing in log aggregation systems (ELK, Grafana Loki, etc.)
    """

    def format(self, record: logging.LogRecord) -> str:
        log_obj = {
            # Het moment van de regel, met zone (+00:00): een logplatform leest een naïeve tijd als lokale tijd (#1153).
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Het verbindings-ID van de chatverbinding die deze regel schreef (#502); REST-verzoeken hebben er geen.
        if (verbinding := getattr(record, "verbinding", GEEN)) != GEEN:
            log_obj["verbinding"] = verbinding

        if record.exc_info:
            log_obj["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_obj, default=str)


class WebSocketAdresFilter(logging.Filter):
    """Haalt het client-adres en de query uit de regel die uvicorn per WebSocket-verbinding schrijft (#1349).

    Uvicorn schrijft op `uvicorn.error` `'%s - "WebSocket %s" [accepted]'` (of `403`, of een statuscode) met als
    argumenten het client-adres en het pad met de query. Achter een vertrouwde proxy (`FORWARDED_ALLOW_IPS`) is dat
    adres dat van de bezoeker, en de query kan tekst van de gebruiker bevatten. Het filter zet het adres op `-` en
    knipt de query van het pad; elke andere regel, en een regel met onverwachte argumenten, blijft zoals hij is.

    LiteLLM hangt bij het importeren een eigen filter aan `uvicorn.error` dat de regel al invult (`args` leeg); die
    ingevulde vorm krijgt dezelfde behandeling, zodat de volgorde van de filters niet uitmaakt.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args, msg = record.args, record.msg
        if not isinstance(msg, str) or '"WebSocket ' not in msg:
            return True
        if '"WebSocket %s"' in msg:
            if isinstance(args, tuple) and len(args) >= 2 and isinstance(args[1], str):
                record.args = ("-", args[1].split("?", 1)[0], *args[2:])
        elif not args and (regel := _WEBSOCKET_REGEL.fullmatch(msg)):
            record.msg = f'- - "WebSocket {regel["pad"]}"{regel["rest"]}'
        return True


_WEBSOCKET_ADRES_FILTER = WebSocketAdresFilter()


def _uvicorn_via_root() -> None:
    """De loggers van uvicorn schrijven via de handler van de root-logger, in dezelfde vorm als de rest (#1152).

    Uvicorn zet bij het starten eigen tekst-handlers op `uvicorn` en `uvicorn.access`, vóór het laden van de app; zonder
    dit staan start-, stop- en foutregels (en elke tracebackregel) als platte tekst tussen het JSON-log.

    Het toegangslog gaat uit (#1114): het schrijft per verzoek het client-adres en het volledige pad met gespreks- en
    werkboek-ID's, en koppelt zo een gesprek aan een bezoeker. Het log valt buiten "gesprek verwijderen".

    De regel per WebSocket-verbinding van `uvicorn.error` blijft, zonder client-adres en query (#1349).
    """
    for naam in _UVICORN_LOGGERS:
        logger = logging.getLogger(naam)
        logger.handlers.clear()
        logger.propagate = True
        logger.setLevel(logging.NOTSET)
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("uvicorn.error").addFilter(_WEBSOCKET_ADRES_FILTER)


def setup_logging(level: str = "INFO", json_format: bool = True) -> None:
    """
    Configure logging for the application.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        json_format: Use JSON formatter (for production) or standard format (for development)
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(level.upper())

    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level.upper())

    if json_format:
        formatter = JSONFormatter()
    else:
        formatter = logging.Formatter(
            "%(asctime)s %(levelname)-8s %(name)s [%(verbinding)s] - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    console_handler.addFilter(VerbindingFilter())
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    _uvicorn_via_root()

    # Reduce noise from verbose libraries
    logging.getLogger("LiteLLM").setLevel(logging.WARNING)
    logging.getLogger("litellm").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
