"""Een berichtlimiet op de chat (#444, SECURITY.md S5).

De WebSocket kende geen limiet op het aantal vragen per gebruiker: elke vraag, verduidelijking,
dashboard en rapport kost een modelaanroep. Nu telt een limiter per gebruiker (zonder login: per
verbinding) en krijgt een verzoek erboven een melding met de wachttijd in plaats van een taak.
Het ophalen van voorbeeldvragen kost geen model en telt niet mee.
"""

import asyncio

import pytest

from core.auth import FALLBACK_USER
from core.rate_limit import RateLimiter
from routes import chat
from routes.instellingen import TAG_STARTERS


@pytest.fixture
def limiet(monkeypatch):
    monkeypatch.setattr(chat, "_berichtlimiter", RateLimiter(max_attempts=2, window_seconds=600))

    async def geen_model(*args, **kwargs):
        return None

    monkeypatch.setattr(chat, "_process_message", geen_model)
    monkeypatch.setattr(chat, "_generate_report", geen_model)


def _run(action: str, msg: dict, session: dict):
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    async def scenario():
        taak = await chat.ACTIES[action]({"action": action, **msg}, session, emit, None)
        if taak is not None:
            await taak
        return taak

    return asyncio.run(scenario()), events


def _geweigerd(events: list[dict]) -> bool:
    return any(e.get("type") == "error" and "Te veel verzoeken" in e.get("message", "") for e in events)


def test_boven_de_limiet_komt_een_melding_met_wachttijd_en_geen_taak(limiet):
    session = chat._new_session(username="anna")
    for _ in range(2):
        taak, events = _run("message", {"content": "Hoeveel studenten?"}, session)
        assert taak is not None and not _geweigerd(events)

    taak, events = _run("message", {"content": "En in 2024?"}, session)

    assert taak is None
    [fout] = [e for e in events if e.get("type") == "error"]
    assert fout["modelafhankelijk"] is False
    # Het venster is 600 s: de wachttijd staat in minuten (#1670), en als getal in het event voor de knop "Opnieuw".
    assert 590 <= fout["retry_after"] <= 600
    assert fout["message"] == "Te veel verzoeken in korte tijd. Probeer het over 10 minuten opnieuw."


@pytest.mark.parametrize(
    ("seconden", "tekst"),
    [
        (1, "1 seconde"),
        (45, "45 seconden"),
        (60, "60 seconden"),
        (61, "2 minuten"),
        (120, "2 minuten"),
        (547, "10 minuten"),
        (600, "10 minuten"),
        (3600, "60 minuten"),
    ],
)
def test_de_wachttijd_staat_tot_een_minuut_in_seconden_en_daarboven_in_minuten(seconden, tekst):
    """#1670: "over 547 seconden" moest de gebruiker zelf omrekenen; boven 60 s naar boven afgeronde minuten."""
    assert chat.wachttijd_tekst(seconden) == tekst
    assert chat.limiet_melding(seconden) == f"Te veel verzoeken in korte tijd. Probeer het over {tekst} opnieuw."


def test_de_limiet_geldt_per_gebruiker(limiet):
    anna, bob = chat._new_session(username="anna"), chat._new_session(username="bob")
    for _ in range(2):
        _run("message", {"content": "vraag"}, anna)
    assert _geweigerd(_run("message", {"content": "vraag"}, anna)[1])
    assert not _geweigerd(_run("message", {"content": "vraag"}, bob)[1])


def test_gasten_tellen_per_verbinding_en_een_reset_helpt_niet(limiet):
    een, twee = chat._new_session(), chat._new_session()
    assert een["username"] == FALLBACK_USER and een["verbinding"] != twee["verbinding"]
    for _ in range(2):
        _run("message", {"content": "vraag"}, een)
    chat._reset_session(een)
    assert _geweigerd(_run("message", {"content": "vraag"}, een)[1])
    assert not _geweigerd(_run("message", {"content": "vraag"}, twee)[1])


def test_verduidelijking_en_rapport_tellen_mee(limiet):
    session = chat._new_session(username="anna")
    assert not _geweigerd(_run("clarification_choice", {"choice": "Laatste schooljaar"}, session)[1])
    assert not _geweigerd(_run("generate_report", {}, session)[1])
    assert _geweigerd(_run("generate_report", {}, session)[1])


def test_voorbeeldvragen_kosten_geen_model_en_tellen_niet_mee(limiet):
    session = chat._new_session(username="anna")
    starter = next(iter(TAG_STARTERS))
    for _ in range(3):
        _, events = _run("message", {"content": starter}, session)
        assert any(e.get("type") == "starter_questions" for e in events) and not _geweigerd(events)


def test_de_limiet_komt_uit_de_configuratie():
    from core.config import CHAT_RATE_LIMIT, CHAT_RATE_WINDOW_S

    assert chat._berichtlimiter._max == CHAT_RATE_LIMIT
    assert chat._berichtlimiter._window == CHAT_RATE_WINDOW_S


# ── Vrijstelling van de berichtlimiet (#1365): op test het gedeelde account `demo` ──


@pytest.fixture
def demo_vrijgesteld(monkeypatch):
    monkeypatch.setattr(chat, "CHAT_RATE_LIMIT_VRIJGESTELD", frozenset({"demo"}), raising=False)
    monkeypatch.setattr(chat, "_berichtlimiter", RateLimiter(max_attempts=30, window_seconds=600))

    async def geen_model(*args, **kwargs):
        return None

    async def binnen_budget(session, emit):
        return True

    monkeypatch.setattr(chat, "_process_message", geen_model)
    monkeypatch.setattr(chat, "_binnen_budget", binnen_budget)


def test_een_vrijgesteld_account_krijgt_geen_berichtlimiet_en_een_ander_wel(demo_vrijgesteld):
    demo, anna = chat._new_session(username="demo"), chat._new_session(username="anna")
    for _ in range(31):
        taak, events = _run("message", {"content": "vraag"}, demo)
        assert taak is not None and not _geweigerd(events)
    for _ in range(30):
        assert not _geweigerd(_run("message", {"content": "vraag"}, anna)[1])
    taak, events = _run("message", {"content": "vraag"}, anna)
    assert taak is None and _geweigerd(events)


def test_de_vrijstelling_geldt_op_de_exacte_naam(demo_vrijgesteld, monkeypatch):
    monkeypatch.setattr(chat, "_berichtlimiter", RateLimiter(max_attempts=1, window_seconds=600))
    for naam in ("Demo", "demo ", "demo2"):
        session = chat._new_session(username=naam)
        _run("message", {"content": "vraag"}, session)
        assert _geweigerd(_run("message", {"content": "vraag"}, session)[1]), naam


def test_een_gast_valt_nooit_onder_de_vrijstelling(demo_vrijgesteld, monkeypatch):
    monkeypatch.setattr(chat, "CHAT_RATE_LIMIT_VRIJGESTELD", frozenset({FALLBACK_USER}), raising=False)
    monkeypatch.setattr(chat, "_berichtlimiter", RateLimiter(max_attempts=1, window_seconds=600))
    gast = chat._new_session()
    _run("message", {"content": "vraag"}, gast)
    assert _geweigerd(_run("message", {"content": "vraag"}, gast)[1])


def test_het_gebruik_van_een_vrijgesteld_account_telt_mee_en_logt_geen_naam(demo_vrijgesteld, monkeypatch, caplog):
    aanroepen: list[str] = []

    class Spion:
        def probeer(self, sleutel: str) -> int | None:
            aanroepen.append(sleutel)
            return 42  # boven de limiet

    monkeypatch.setattr(chat, "_berichtlimiter", Spion())
    with caplog.at_level("DEBUG"):
        taak, events = _run("message", {"content": "vraag"}, chat._new_session(username="demo"))
    assert aanroepen == ["demo"]
    assert taak is not None and not _geweigerd(events)
    assert "demo" not in caplog.text and "BERICHTLIMIET" not in caplog.text


def test_zonder_variabele_is_niemand_vrijgesteld(monkeypatch):
    from core import config

    monkeypatch.delenv("CHAT_RATE_LIMIT_VRIJGESTELD", raising=False)
    assert config._namenlijst("CHAT_RATE_LIMIT_VRIJGESTELD") == frozenset()
    monkeypatch.setenv("CHAT_RATE_LIMIT_VRIJGESTELD", " demo , ,team@hu.nl,")
    assert config._namenlijst("CHAT_RATE_LIMIT_VRIJGESTELD") == frozenset({"demo", "team@hu.nl"})
