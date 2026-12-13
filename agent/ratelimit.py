import asyncio
import logging
import os
import time

import litellm

from core.logging_util import foutkenmerk

from . import nepmodel
from .stream import Emit

logger = logging.getLogger(__name__)

_MAX_RETRIES = 4
_BASE_DELAY = 2.0
# Een Retry-After van de provider volgen, maar niet langer dan dit: de run heeft een tijdsgrens (#90).
_MAX_DELAY = 30.0
# LiteLLM request timeout (seconden), in #431 van 600 naar 1200 omdat Azure AI traag kon zijn. Voor `azure_ai/` is dit
# een grens per leesoperatie (litellm 1.105, httpx.Timeout(read)), geen totale duur: de wachttijd tot de headers en
# daarna de langste stilte tussen twee stukken van de stream. Een lang maar doorlopend antwoord raakt hem nooit.
# Gemeten 04-11 (#800): langste stilte 19,7 s. De waarde blijft tot de hermeting van #800 staan; daarna moeten twee
# pogingen binnen RUN_TIMEOUT_S passen. Herprobeerd wordt alleen een time-out vóór de headers: een time-out midden in
# de stream komt uit accumulate_stream, buiten deze lus.
_REQUEST_TIMEOUT = float(os.getenv("LITELLM_REQUEST_TIMEOUT", "1200"))


def _retry_after(exc: litellm.RateLimitError) -> float | None:
    """Het aantal seconden uit de Retry-After-header van de provider, als die er is."""
    headers = {str(k).lower(): v for k, v in (getattr(exc, "headers", None) or {}).items()}
    try:
        return float(headers["retry-after"])
    except (KeyError, TypeError, ValueError):
        return None


def _wachttijd(exc: litellm.RateLimitError, attempt: int) -> float:
    retry_after = _retry_after(exc)
    delay = retry_after if retry_after is not None else _BASE_DELAY * (2**attempt)
    return min(max(delay, 0.0), _MAX_DELAY)


def _log(exc: litellm.RateLimitError, attempt: int, delay: float | None) -> None:
    """Wat de provider meldde, zodat de capaciteit achteraf vast te stellen is (#431)."""
    logger.warning(
        "Rate limit (poging %d/%d): provider=%s model=%s status=%s request_id=%s retry_after=%s type=%s %s",
        attempt + 1,
        _MAX_RETRIES,
        getattr(exc, "llm_provider", None),
        getattr(exc, "model", None),
        getattr(exc, "status_code", None),
        getattr(exc, "request_id", None),
        _retry_after(exc),
        getattr(exc, "rate_limit_type", None),
        f"wacht {delay:.0f}s" if delay is not None else "geen nieuwe poging",
    )


async def acompletion_with_backoff(emit: Emit, **kwargs):
    """litellm.acompletion met backoff bij rate limit en timeout retry (#431).

    Timeout: LITELLM_REQUEST_TIMEOUT (seconden), een grens per leesoperatie, geen totale duur; zie `_REQUEST_TIMEOUT`.
    Het nepmodel (`mock/…`, #1065) gaat niet naar LiteLLM: zijn stroom komt uit agent/nepmodel.py.
    """
    if nepmodel.is_nepmodel(kwargs.get("model")):
        return nepmodel.stroom(
            kwargs["model"], kwargs.get("messages") or [], kwargs.get("tools"), kwargs.get("tool_choice")
        )
    # Voeg request_timeout toe tenzij al meegegeven
    if "request_timeout" not in kwargs:
        kwargs["request_timeout"] = _REQUEST_TIMEOUT

    for attempt in range(_MAX_RETRIES):
        poging_start = time.monotonic()
        try:
            return await litellm.acompletion(**kwargs)
        except litellm.RateLimitError as exc:
            if attempt == _MAX_RETRIES - 1:
                _log(exc, attempt, None)
                raise
            delay = _wachttijd(exc, attempt)
            _log(exc, attempt, delay)
            # De limiet is die van de AI-dienst, niet die van de eigen vragen (de berichtlimiet, routes/chat.py; #1671).
            await emit(
                {
                    "type": "toast",
                    "message": f"De AI-dienst is even druk, nieuwe poging over {delay:.0f} s…",
                    "level": "warning",
                }
            )
            await asyncio.sleep(delay)
        except (TimeoutError, litellm.Timeout, litellm.APIConnectionError) as exc:
            # Timeout of verbinding verloren: herprobeert met backoff. Een time-out van de provider is
            # litellm.Timeout; die erft van openai.APIConnectionError, niet van litellm.APIConnectionError (#799).
            # Hoe lang de poging liep voor ze afbrak: met MODELAANROEP de meting achter de time-out (#800).
            duur = time.monotonic() - poging_start
            if attempt == _MAX_RETRIES - 1:
                logger.error(
                    "Model timeout na %d pogingen (%s), laatste na %.0fs", _MAX_RETRIES, foutkenmerk(exc), duur
                )
                logger.debug("Model timeout na %d pogingen: %r", _MAX_RETRIES, exc)
                raise
            delay = min(_BASE_DELAY * (2**attempt), _MAX_DELAY)
            logger.warning(
                "Model timeout (poging %d/%d) na %.0fs: wacht %d seconden",
                attempt + 1,
                _MAX_RETRIES,
                duur,
                delay,
            )
            await emit(
                {
                    "type": "toast",
                    "message": f"Model antwoordt traag, nieuwe poging over {delay:.0f}s…",
                    "level": "warning",
                }
            )
            await asyncio.sleep(delay)
