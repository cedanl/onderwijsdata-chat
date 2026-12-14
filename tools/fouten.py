"""Gesloten foutcodes voor toolresultaten (#331).

Een ruwe providerfout ("Fout bij ophalen CBS data: <httpx-tekst>") is voor het model
een nieuwe prompt: elke variant gaf een ander pad, en niets stopte een tool die steeds
hetzelfde misging. Een fout heeft hier een vaste code plus een vaste Nederlandse tekst;
de ruwe tekst gaat naar het log. Aan de code ziet de toolloop dat dezelfde tool twee
keer dezelfde fout gaf (agent/loop.py zet hem dan op slot).
"""

import json
import logging
import re
from enum import StrEnum

import httpx

from core.foutmelding import meld_uitzondering
from core.logging_util import foutkenmerk

from . import store

logger = logging.getLogger(__name__)


class Fout(StrEnum):
    BRON_WEIGERT = "bron_weigert"  # HTTP 4xx: de aanvraag zelf klopt niet
    BRON_ONBEREIKBAAR = "bron_onbereikbaar"  # HTTP 5xx, timeout of netwerk
    BRON_FOUT = "bron_fout"  # de bron of het package faalde op een andere manier
    ONBEKENDE_DATA_KEY = "onbekende_data_key"
    TOOLFOUT = "toolfout"  # een exception in de tool zelf


_CODE = re.compile(r"^Fout \(([a-z_]+)\): ")
# De foutstatussen van de envelope van search_catalog (#358) tellen als fout: de toolloop sluit een tool die twee
# keer dezelfde fout geeft, en MCP markeert het resultaat als fout. no_match en de andere statussen zijn gewone uitkomsten.
_ENVELOP_FOUT = {"tool_error": Fout.TOOLFOUT.value, "source_unavailable": Fout.BRON_ONBEREIKBAAR.value}


def melding(code: Fout, tekst: str) -> str:
    return f"Fout ({code}): {tekst}"


def code(result: str) -> str | None:
    """De foutcode van een toolresultaat; None als het geen gecodeerde fout is.

    compute_kpi verpakt fouten als {"fout": ...}; ook die wordt gelezen.
    """
    if result.startswith("{"):
        try:
            parsed = json.loads(result)
        except ValueError:
            return None
        if isinstance(parsed, dict) and (code_ := _ENVELOP_FOUT.get(parsed.get("status"))):
            return code_
        result = parsed.get("fout", "") if isinstance(parsed, dict) else ""
        if not isinstance(result, str):
            return None
    m = _CODE.match(result)
    return m.group(1) if m else None


# Bij uitval helpen andere argumenten, bestanden of dimensies niet (#1421): de herstel-uitleg van de tool zou het
# model alleen laten zoeken. Deze zin vervangt haar bij bron_onbereikbaar.
NIET_BEREIKBAAR = " Andere argumenten of bestanden van deze bron helpen nu niet; meld dat de bron niet bereikbaar is."


def onbereikbaar(e: Exception) -> bool:
    """Of de bron uitviel (5xx, time-out, netwerk) in plaats van de aanvraag te weigeren."""
    if isinstance(e, httpx.HTTPStatusError):
        return e.response.status_code >= 500
    return isinstance(e, httpx.TransportError)


def bronfout(bron: str, e: Exception, uitleg: str = "") -> str:
    """Een providerfout als code en vaste tekst; de ruwe tekst gaat naar het log.

    Een ValueError komt uit het eigen pakket (onderwijsbronnen), dat een aanvraag
    lokaal toetsen ("Geen resource met 'mbo'", de geldige resources): die tekst helpt
    het model verder en blijft staan. De `uitleg` (de herstelhint van de tool) volgt
    alleen bij een weigering of een andere fout; bij uitval volgt NIET_BEREIKBAAR.
    """
    logger.warning("%s-fout: %s", bron, foutkenmerk(e))
    logger.debug("%s-fout: %r", bron, e)
    if isinstance(e, ValueError):
        return melding(Fout.BRON_WEIGERT, f"{bron}: {e}{uitleg}")
    if isinstance(e, httpx.HTTPStatusError):
        status = e.response.status_code
        if status == 429:
            return melding(Fout.BRON_WEIGERT, f"{bron} weigerde de aanvraag: te veel verzoeken (HTTP 429).{uitleg}")
        if status < 500:
            return melding(Fout.BRON_WEIGERT, f"{bron} weigerde de aanvraag (HTTP {status}).{uitleg}")
        return melding(Fout.BRON_ONBEREIKBAAR, f"{bron} gaf een serverfout (HTTP {status}).{NIET_BEREIKBAAR}")
    if isinstance(e, httpx.TransportError):
        return melding(Fout.BRON_ONBEREIKBAAR, f"{bron} is nu niet bereikbaar ({_omschrijving(e)}).{NIET_BEREIKBAAR}")
    return melding(Fout.BRON_FOUT, f"Laden uit {bron} mislukte ({_omschrijving(e)}).{uitleg}")


# Sinds #1050 leest de gebruiker deze tekst in de report_error: een vaste omschrijving, geen klassenaam (#1053).
# ConnectTimeout is een TimeoutException en geen ConnectError, dus de volgorde maakt niet uit; de klassenaam staat in
# het DEBUG-log van bronfout.
_OMSCHRIJVINGEN: tuple[tuple[type[Exception], str], ...] = (
    (httpx.ConnectError, "verbinding mislukt"),
    (httpx.TimeoutException, "time-out"),
)


def _omschrijving(e: Exception) -> str:
    return next((tekst for soort, tekst in _OMSCHRIJVINGEN if isinstance(e, soort)), "onbekende fout")


def toolfout(naam: str, e: Exception, duur: float | None = None) -> str:
    """`naam` is een tool uit de registry (tools.dispatch, mcp_server.voer_uit toetsen dat eerst); `duur` in seconden."""
    # De fouttekst kan de argumenten van het model citeren: op ERROR het type en een kenmerk, de rest op DEBUG (#502).
    logger.error("Tool %s faalde: %s", naam, foutkenmerk(e))
    logger.debug("Tool %s faalde", naam, exc_info=e)
    # Naar GlitchTip als dat aanstaat (#1701): met stacktrace, de naam van de tool en de duur in klassen, nooit de
    # argumenten. De ERROR-regel hierboven wordt daar geen tweede melding (core/foutmelding.py).
    meld_uitzondering(e, tool=naam, duur_tool=duur)
    return melding(Fout.TOOLFOUT, f"{naam} faalde ({type(e).__name__}). Controleer de argumenten.")


def onbekende_key(data_key: str) -> str:
    # Alleen de keys van het eigen gesprek: de store is gedeeld, de hint verraadt niet wat een ander laadde (#13).
    beschikbaar = store.eigen_keys()
    hint = f" Beschikbare datasets: {beschikbaar}." if beschikbaar else ""
    return melding(
        Fout.ONBEKENDE_DATA_KEY,
        f"Geen data gevonden voor '{data_key}'.{hint} Laad eerst data via get_duo_data, get_cbs_data of get_rio_data.",
    )


_ALTERNATIEVEN = {
    "get_cbs_data": "Controleer codes met get_cbs_dimension of kies met search_catalog een andere tabel.",
    "get_cbs_dimension": "Gebruik de dimensies uit dataset_details.",
    "get_duo_data": "Kies met dataset_details een ander bestand of met search_catalog een andere dataset.",
    "get_rio_data": "Kies met dataset_details andere filters of met search_catalog een andere bron.",
}
_DATA_KEY = "Gebruik een data_key letterlijk uit een eerder toolresultaat."


def op_slot(naam: str, foutcode: str) -> str:
    """Wat het model hoort als het een tool op slot opnieuw aanroept.

    Bij uitval geen alternatief van dezelfde bron (#1421): die is even onbereikbaar.
    """
    if foutcode == Fout.BRON_ONBEREIKBAAR:
        alternatief = ""
    else:
        alternatief = _ALTERNATIEVEN.get(naam, _DATA_KEY if foutcode == Fout.ONBEKENDE_DATA_KEY else "")
    delen = [
        f"OP SLOT: {naam} gaf twee keer dezelfde fout ({foutcode}) en wordt deze beurt niet meer uitgevoerd.",
        alternatief,
        "Of zeg met de resultaten die je hebt dat de data nu niet beschikbaar is.",
    ]
    return " ".join(d for d in delen if d)
