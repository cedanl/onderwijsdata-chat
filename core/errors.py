"""Wat de gebruiker van een fout ziet (#404).

Een fout van het model of de API (limiet, timeout, verbinding) hangt aan dat
model: een ander model kan wél lukken. Een interne fout (een bug in de code,
#392) faalt bij elk model gelijk. De gebruiker ziet dan een vaste melding met
een fout-ID; het type en een kenmerk van de uitzondering staan onder dat ID in de
log, de traceback op DEBUG (#502).
"""

import logging
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

import litellm
import openai

from core.config import get_available_models_for_user
from core.foutmelding import meld_uitzondering
from core.logging_util import foutkenmerk

logger = logging.getLogger(__name__)

# Een interne fout gaat ook onder haar ID de database in (#1305): het log van een pod is weg na een uitrol of herstart,
# en de vier fout-ID's uit de audit van 30-11 waren daardoor niet meer na te gaan. Eén thread, zodat een trage of
# onbereikbare database de event loop niet ophoudt; de volgorde blijft die van de fouten. Tests zetten BEWAREN uit
# (tests/conftest.py), behalve de test die het bewaren zelf toetst.
BEWAREN = True
_BEWAARDER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="interne-fout")
_MAX_FRAMES = 8
_APP_MAP = Path(__file__).resolve().parent.parent


class Gebruikersfout(Exception):
    """Een fout waarvan de tekst voor de gebruiker is geschreven (#503).

    Alleen deze tekst mag letterlijk naar de browser; elke andere uitzondering
    krijgt een vaste melding met fout-ID en de details gaan naar het log.
    """


# Alleen een limiet is iets wat de gebruiker zelf kan oplossen (even wachten): die houdt een vaste tekst zonder ID. Ze
# noemt de AI-dienst als oorzaak, zodat ze niet lijkt op de berichtlimiet over de eigen vragen (routes/chat.py, #1671).
PROVIDERLIMIET = "De AI-dienst is even druk. Wacht even en probeer het opnieuw."
_FRIENDLY_ERRORS: list[tuple[type, str | None]] = [
    (litellm.RateLimitError, PROVIDERLIMIET),
    (litellm.BadRequestError, None),
]

# Een ontbrekende of ongeldige sleutel, een onbekend model en een verbinding die de server met de provider niet krijgt
# zijn beheerderszaken (#712): een gebruiker heeft geen `.env` en zijn eigen internet is het niet. Hij krijgt een melding
# met fout-ID; wat er speelt (en waar de beheerder kijkt) staat onder dat ID in het log.
_MODEL_NIET_BESCHIKBAAR = (
    (litellm.AuthenticationError, "sleutel ontbreekt of is ongeldig: controleer de sleutel in het secret of `.env`"),
    (litellm.NotFoundError, "model niet gevonden: controleer `MODEL` en `AVAILABLE_MODELS`"),
    (litellm.APIConnectionError, "de server bereikt de provider niet: controleer de verbinding en `*_API_BASE`"),
)

# Zonder sleutel antwoordt geen enkel model (#790): dezelfde soort melding als hierboven, zonder `.env` of omgevingsvariabele.
# Welke sleutel ontbreekt, staat in het log.
MODEL_ZONDER_SLEUTEL = "De assistent is nu niet beschikbaar. Probeer het later opnieuw; blijft het misgaan, meld het dan via Geef feedback."

# De vervolgstap bij een fout met ID (#1147): de gebruiker kent geen beheerder, wel de feedbacklink. Het ID is wat het log
# onder die melding terugvindt.
_MELD_VIA_FEEDBACK = "blijft het misgaan, meld het dan via Geef feedback met dit ID."
_ANDER_MODEL = " of kies een ander model"

# Alle litellm-API-fouten erven van openai.OpenAIError; een budget of timeout hoort ook bij het model.
_MODELFOUTEN = (openai.OpenAIError, litellm.BudgetExceededError, TimeoutError)


def modelafhankelijk(exc: Exception) -> bool:
    """Kan een ander model hier wel slagen? Nee bij een fout in onze eigen code."""
    return isinstance(exc, _MODELFOUTEN)


def ander_model_te_kiezen(username: str | None) -> bool:
    """Heeft deze gebruiker een ander model om te kiezen? Zonder aanbod of met één model is er geen picker (#1167)."""
    return len(get_available_models_for_user(username) or []) >= 2


def log_interne_fout(exc: Exception, waar: str, **context: Any) -> str:
    """Log de uitzondering onder een kort fout-ID en geef dat ID terug.

    `context` gaat alleen naar GlitchTip (`meld_uitzondering`, #1701): wat de aanroeper van de fout weet, zoals het
    route-sjabloon, de methode en de status; de filter daar laat alleen de toegestane sleutels en vormen door."""
    fout_id = uuid.uuid4().hex[:8]
    # Fouttekst en traceback kunnen vraag, antwoord of toolargumenten citeren (#502): op ERROR het type en
    # een kenmerk, de traceback onder hetzelfde ID op DEBUG. Eerst DEBUG, zodat de ERROR-regel de laatste is.
    logger.debug("Interne fout %s in %s", fout_id, waar, exc_info=exc)
    kenmerk = foutkenmerk(exc)
    logger.error("Interne fout %s in %s: %s", fout_id, waar, kenmerk)
    # Naar GlitchTip als dat aanstaat (#1699): type en stacktrace, zonder fouttekst of waarden (core/foutmelding.py);
    # van `waar` alleen een label uit een vaste lijst (#1701).
    meld_uitzondering(exc, waar=waar, **context)
    if BEWAREN:
        _BEWAARDER.submit(_bewaar, fout_id, int(time.time()), waar, kenmerk, plek(exc))
    return fout_id


def _bestand(pad: str) -> str:
    """Een pad uit de traceback zonder de map waar de app of een pakket staat: `agent/run.py`, `litellm/main.py`."""
    p = Path(pad)
    if "site-packages" in p.parts:
        return "/".join(p.parts[p.parts.index("site-packages") + 1 :])
    try:
        return p.resolve().relative_to(_APP_MAP).as_posix()
    except ValueError:
        return p.name


def plek(exc: BaseException) -> str:
    """Waar de uitzondering ontstond, als `bestand:regel functie`, de diepste eerst: het diepste frame, ook als dat in
    een pakket ligt, en daarboven de laatste frames uit de eigen code (de aanroep die erheen leidde).

    Alleen code-plaatsen, nooit waarden of de fouttekst (#502); bij een keten (`raise … from …`) die van de oorzaak, want
    die wijst naar de eigenlijke fout."""
    while exc.__cause__ is not None:
        exc = exc.__cause__
    frames = traceback.extract_tb(exc.__traceback__)
    if not frames:
        return ""
    eigen = [f for f in frames if "site-packages" not in Path(f.filename).parts][-_MAX_FRAMES:]
    gekozen = eigen if eigen and eigen[-1] is frames[-1] else [*eigen, frames[-1]]
    return " < ".join(f"{_bestand(f.filename)}:{f.lineno} {f.name}" for f in reversed(gekozen))


@lru_cache(maxsize=1)
def _versie() -> str:
    from config import Config
    from core.appversie import app_versie

    return app_versie(Config.APP_VERSION)


def _bewaar(fout_id: str, tijd: int, waar: str, kenmerk: str, plek: str) -> None:
    """Schrijf de fout in `interne_fouten`; mislukt dat, dan blijft het bij het log (geen nieuwe interne fout)."""
    try:
        from persistence import db

        db.interne_fout_bewaar(fout_id, tijd, waar, kenmerk, plek, _versie())
    except Exception as exc:
        logger.warning("Interne fout %s niet bewaard: %s", fout_id, type(exc).__name__)


def friendly_error(exc: Exception, *, ander_model: bool = False, actie: str | None = None) -> str:
    """De melding voor de gebruiker; `ander_model`: hij kan een ander model kiezen, dus mag de tekst dat voorstellen.
    `actie`: de websocket-actie van de beurt; een interne fout bewaart haar bij `waar`, als "verwerking (actie)"."""
    keuze = _ANDER_MODEL if ander_model else ""
    if isinstance(exc, Gebruikersfout):
        return f"❌ {exc}"
    for exc_type, msg in _FRIENDLY_ERRORS:
        if isinstance(exc, exc_type):
            if msg is None:
                break
            return f"❌ {msg}"
    for exc_type, waar in _MODEL_NIET_BESCHIKBAAR:
        if isinstance(exc, exc_type):
            fout_id = log_interne_fout(exc, f"model/API ({waar})")
            return f"❌ De assistent is nu niet beschikbaar (fout-ID {fout_id}). Probeer het later opnieuw{keuze}; {_MELD_VIA_FEEDBACK}"
    if modelafhankelijk(exc):
        # Ook een API-fout kan interne details bevatten (#503): vaste tekst, details in het log.
        fout_id = log_interne_fout(exc, "model/API")
        return f"❌ Het antwoord kon niet worden gemaakt (fout-ID {fout_id}). Probeer het opnieuw{keuze}; {_MELD_VIA_FEEDBACK}"
    fout_id = log_interne_fout(exc, f"verwerking ({actie})" if actie else "verwerking")
    return f"❌ {melding_interne_fout(fout_id)}"


def melding_interne_fout(fout_id: str) -> str:
    """De vaste tekst voor een fout in onze eigen code, in de chat en in de REST-API (#1154, #1147)."""
    return f"Er ging intern iets mis (fout-ID {fout_id}). Probeer het opnieuw; {_MELD_VIA_FEEDBACK}"


def error_event(exc: Exception, *, ander_model: bool = False, actie: str | None = None) -> dict:
    """Het websocket-event voor een fout; de frontend toont alleen bij een modelfout een ander model."""
    return {
        "type": "error",
        "message": friendly_error(exc, ander_model=ander_model, actie=actie),
        "modelafhankelijk": modelafhankelijk(exc),
    }
