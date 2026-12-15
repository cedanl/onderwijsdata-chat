"""Een limiet bij de AI-dienst zegt wiens limiet het is, in het Nederlands zonder jargon (#1671).

De toast tijdens het wachten (agent/ratelimit.py) en de eindmelding na de laatste poging (core/errors.py) noemen de
AI-dienst als oorzaak; de berichtlimiet van de chat (routes/chat.py) gaat over de eigen verzoeken en heeft een andere
tekst. Geen tekst die de gebruiker ziet in `agent/`, `core/` of `routes/` noemt "API" of "rate limit".
"""

import ast
import asyncio
import re
from pathlib import Path

import litellm
import pytest

from agent import ratelimit
from core.errors import error_event
from routes import chat

ROOT = Path(__file__).resolve().parent.parent


def _providerlimiet():
    return litellm.RateLimitError("te veel", llm_provider="azure_ai", model="m", headers={"retry-after": "8"})


def _toasts(monkeypatch) -> list[str]:
    pogingen = iter([_providerlimiet(), None])

    async def acompletion(**_):
        if fout := next(pogingen):
            raise fout
        return "ok"

    async def slaap(_sec):
        return None

    events: list[dict] = []

    async def emit(event):
        events.append(event)

    monkeypatch.setattr(ratelimit.litellm, "acompletion", acompletion)
    monkeypatch.setattr(ratelimit.asyncio, "sleep", slaap)
    assert asyncio.run(ratelimit.acompletion_with_backoff(emit)) == "ok"
    return [e["message"] for e in events if e["type"] == "toast"]


def test_toast_bij_een_providerlimiet_noemt_de_ai_dienst(monkeypatch):
    assert _toasts(monkeypatch) == ["De AI-dienst is even druk, nieuwe poging over 8 s…"]


def test_eindmelding_bij_een_providerlimiet_noemt_de_ai_dienst():
    melding = error_event(_providerlimiet())["message"]
    assert melding == "❌ De AI-dienst is even druk. Wacht even en probeer het opnieuw."


def test_berichtlimiet_en_providerlimiet_zijn_te_onderscheiden(monkeypatch):
    """De berichtlimiet gaat over de eigen verzoeken van de gebruiker, de providerlimiet over de AI-dienst."""
    berichtlimiet = chat.limiet_melding(600)
    assert "verzoeken" in berichtlimiet and "AI-dienst" not in berichtlimiet
    for melding in [error_event(_providerlimiet())["message"], *_toasts(monkeypatch)]:
        assert "AI-dienst" in melding
        assert melding.removeprefix("❌ ") != berichtlimiet
        assert "verzoeken" not in melding


# --- de grep (#1671, AC1) ---

# "API" in hoofdletters als woord ("API rate limit", "API-sleutel"; niet in een pad als /api/chat, een header als
# X-API-KEY of een naam als WILLMA_API_KEY), en "rate limit" in elke schrijfwijze.
_API = re.compile(r"(?<![\w-])API(?!\w)")
_RATE_LIMIT = re.compile(r"rate limit", re.IGNORECASE)


def _noemt_jargon(tekst: str) -> bool:
    return bool(_API.search(tekst) or _RATE_LIMIT.search(tekst))


# Uitzonderingen: tekst die de chatgebruiker niet ziet.
# - code-commentaar: staat niet in de AST;
# - docstrings;
# - logregels: de argumenten van logger.debug/info/warning/error/exception/critical en van log_interne_fout (de plek
#   die onder een fout-ID in het log komt);
# - routes/mcp_http.py: meldingen aan ontwikkelaars die de MCP-endpoint aanroepen, geen chatgebruikers;
# - core/metrics.py: de beschrijvingen van de Prometheus-metrics, voor beheerders;
# - core/foutmelding.py: de `waar`-labels van log_interne_fout ("model/API") als tag in GlitchTip, voor beheerders.
_UITGEZONDERDE_BESTANDEN = {"routes/mcp_http.py", "core/metrics.py", "core/foutmelding.py"}
_LOGAANROEPEN = {"debug", "info", "warning", "error", "exception", "critical", "log", "log_interne_fout"}


def _docstrings(tree: ast.AST) -> set[int]:
    soorten = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    return {
        id(knoop.body[0].value)
        for knoop in ast.walk(tree)
        if isinstance(knoop, soorten)
        and knoop.body
        and isinstance(knoop.body[0], ast.Expr)
        and isinstance(knoop.body[0].value, ast.Constant)
    }


def _in_logaanroepen(tree: ast.AST) -> set[int]:
    binnen: set[int] = set()
    for knoop in ast.walk(tree):
        if isinstance(knoop, ast.Call):
            naam = knoop.func.attr if isinstance(knoop.func, ast.Attribute) else getattr(knoop.func, "id", None)
            if naam in _LOGAANROEPEN:
                binnen |= {id(k) for k in ast.walk(knoop)}
    return binnen


def _jargon_in(pad: Path) -> list[str]:
    tree = ast.parse(pad.read_text(encoding="utf-8"))
    overslaan = _docstrings(tree) | _in_logaanroepen(tree)
    return [
        f"{pad.relative_to(ROOT)}:{knoop.lineno}: {knoop.value!r}"
        for knoop in ast.walk(tree)
        if isinstance(knoop, ast.Constant)
        and isinstance(knoop.value, str)
        and id(knoop) not in overslaan
        and _noemt_jargon(knoop.value)
    ]


def _bestanden() -> list[Path]:
    return [
        pad
        for map_ in ("agent", "core", "routes")
        for pad in sorted((ROOT / map_).rglob("*.py"))
        if pad.relative_to(ROOT).as_posix() not in _UITGEZONDERDE_BESTANDEN
    ]


def test_geen_api_of_rate_limit_in_teksten_voor_de_gebruiker():
    assert _bestanden(), "geen bestanden gevonden"
    assert [regel for pad in _bestanden() for regel in _jargon_in(pad)] == []


@pytest.mark.parametrize(
    "tekst, verwacht",
    [
        ("API rate limit bereikt, nieuwe poging over 8s…", True),
        ("Rate limit bereikt", True),
        ("Wacht op de API.", True),
        ("/api/chat", False),
        ("X-API-KEY", False),
        ("model/API", True),
        ("API-sleutel", True),
        ("WILLMA_API_KEY", False),
        ("De AI-dienst is even druk", False),
    ],
)
def test_de_grep_vindt_het_jargon(tekst, verwacht):
    """De grep zelf: hij vindt het jargon uit de oude toast, en geen paden, headers of namen van variabelen."""
    assert _noemt_jargon(tekst) is verwacht
