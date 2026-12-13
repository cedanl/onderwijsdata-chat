"""De stand van het tokenbudget voor de client (#1462): het event `usage` op de chatverbinding en `GET /api/usage`.

De runs zijn nagebootst (zoals in test_token_per_run.py): een nep die tokens boekt voor de gebruiker van de verbinding
en een eindevent stuurt. Geen model.
"""

import asyncio
import time

import pytest

from agent.stream import Tokens
from core.pseudoniem import tokengebruik_sleutel
from core.rate_limit import RateLimiter
from tests.lokaal import LokaleTestClient

VELDEN = {"periode", "percentage", "vragen_over", "reset", "dag", "maand", "melding"}


@pytest.fixture
def budget(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    from core import tokenbudget
    from persistence import db

    db.init_db()
    monkeypatch.setattr(tokenbudget, "TOKENBUDGET_DAG", 100_000)
    monkeypatch.setattr(tokenbudget, "TOKENBUDGET_MAAND", 300_000)
    monkeypatch.setattr(tokenbudget, "TOKENBUDGET_VRIJGESTELD", frozenset())
    return tokenbudget


@pytest.fixture
def runs(budget, monkeypatch):
    """Elke run boekt 40.000 tokens voor de gebruiker van de verbinding en sluit af met zijn eigen eindevent."""
    from routes import chat

    def nep(einde: str):
        async def run(*args, **kwargs):
            await asyncio.to_thread(budget.boek, Tokens(invoer=40_000))
            emit = next(a for a in args if callable(a))
            await emit({"type": einde})

        return run

    monkeypatch.setattr(chat, "_process_message", nep("message_end"))
    monkeypatch.setattr(chat, "_generate_report", nep("report_ready"))
    monkeypatch.setattr(chat, "_berichtlimiter", RateLimiter(max_attempts=100, window_seconds=600))


def _client(monkeypatch, aan: bool) -> LokaleTestClient:
    import server
    from core import auth
    from routes import chat

    monkeypatch.setattr(auth, "AUTH_ENABLED", aan)
    monkeypatch.setattr(chat, "AUTH_ENABLED", aan)
    return LokaleTestClient(server.app)


@pytest.fixture
def client(budget, monkeypatch):
    return _client(monkeypatch, True)


@pytest.fixture
def gastclient(budget, monkeypatch):
    return _client(monkeypatch, False)


def _token(gebruiker: str = "anna@hu.nl") -> str:
    from core import auth

    return auth.make_token(gebruiker)


def _tot_pong(ws) -> list[dict]:
    """Alles wat de server stuurt tot het antwoord op een ping: zo wacht een test nooit op een event dat niet komt."""
    ws.send_json({"action": "ping"})
    events = []
    while (event := ws.receive_json())["type"] != "pong":
        if event["type"] != "system_message":
            events.append(event)
    return events


def _wacht_op(ws, soort: str, seconden: float = 10.0) -> list[dict]:
    """Ping tot er een event van dit type binnen is: de stand na een run komt uit de taak van die run, dus soms pas na
    de pong op een ping die daarna kwam. Hooguit `seconden`, dan faalt de test in plaats van te blijven wachten."""
    eind = time.monotonic() + seconden
    gezien: list[dict] = []
    while time.monotonic() < eind:
        gezien += _tot_pong(ws)
        if any(e["type"] == soort for e in gezien):
            return gezien
    pytest.fail(f"geen {soort} binnen {seconden} s: {gezien}")


def _tot(ws, soort: str) -> list[dict]:
    """De events tot en met het eerste van dit type."""
    events = []
    while (event := ws.receive_json())["type"] != soort:
        if event["type"] != "system_message":
            events.append(event)
    return [*events, event]


def _verbind(client, gebruiker: str = "anna@hu.nl"):
    return client.websocket_connect("/api/chat", subprotocols=["bearer", _token(gebruiker)])


# ── Het event op de chatverbinding ───────────────────────────────────────────────────────────────────────────────


def test_bij_het_openen_komt_de_stand_zonder_naam_of_sleutel(client, budget, monkeypatch):
    monkeypatch.setenv("CHAT_SECRET", "test-geheim")
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=62_000))
    with _verbind(client) as ws:
        events = _tot_pong(ws)
    assert [e["type"] for e in events] == ["usage"]
    event = events[0]
    assert set(event) == VELDEN | {"type"}
    assert event["periode"] == "dag" and event["percentage"] == 62 and event["reset"] == budget.dag_vernieuwing()
    assert event["vragen_over"] == 1
    tekst = repr(event)
    assert "anna" not in tekst and "hu.nl" not in tekst
    assert tokengebruik_sleutel("anna@hu.nl") not in tekst


@pytest.mark.parametrize(
    ("frame", "einde"),
    [
        ({"action": "message", "content": "Hoeveel studenten?"}, "message_end"),
        ({"action": "clarification_choice", "choice": "hbo"}, "message_end"),
        ({"action": "generate_report"}, "report_ready"),
    ],
)
def test_na_een_run_komt_de_nieuwe_stand(client, runs, frame, einde):
    with _verbind(client) as ws:
        assert [e["percentage"] for e in _tot_pong(ws)] == [0]
        ws.send_json(frame)
        assert _tot(ws, einde)[-1]["type"] == einde
        events = _wacht_op(ws, "usage")
    assert [e["type"] for e in events] == ["usage"]
    assert events[0]["percentage"] == 40 and events[0]["dag"] == 40 and events[0]["maand"] == 13


def test_na_runs_boven_het_budget_is_het_percentage_gekapt_op_100(client, runs, budget):
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=90_000))
    with _verbind(client) as ws:
        assert [e["percentage"] for e in _tot_pong(ws)] == [90]
        ws.send_json({"action": "message", "content": "Hoeveel studenten?"})
        _tot(ws, "message_end")
        events = _wacht_op(ws, "usage")
    assert [e["type"] for e in events] == ["usage"]
    assert events[0]["percentage"] == 100 and events[0]["vragen_over"] == 0
    assert events[0]["melding"] == budget.melding_dag()


def test_een_gast_krijgt_geen_stand(gastclient, runs):
    with gastclient.websocket_connect("/api/chat") as ws:
        assert _tot_pong(ws) == []
        ws.send_json({"action": "message", "content": "Hoeveel studenten?"})
        _tot(ws, "message_end")
        assert _tot_pong(ws) == []


def test_een_vrijgesteld_account_krijgt_geen_stand(client, runs, budget, monkeypatch):
    monkeypatch.setattr(budget, "TOKENBUDGET_VRIJGESTELD", frozenset({"demo"}))
    with _verbind(client, "demo") as ws:
        assert _tot_pong(ws) == []
        ws.send_json({"action": "message", "content": "Hoeveel studenten?"})
        _tot(ws, "message_end")
        assert _tot_pong(ws) == []


def test_een_databasefout_laat_de_chat_door_zonder_stand(client, runs, budget, monkeypatch):
    from persistence import db

    def kapot(*a, **k):
        raise RuntimeError("database weg")

    monkeypatch.setattr(db, "tokengebruik_stand", kapot)
    monkeypatch.setattr(db, "tokengebruik_boek", kapot)
    with _verbind(client) as ws:
        assert _tot_pong(ws) == []
        ws.send_json({"action": "message", "content": "Hoeveel studenten?"})
        _tot(ws, "message_end")
        assert _tot_pong(ws) == []


# ── GET /api/usage ───────────────────────────────────────────────────────────────────────────────────────────────


def test_het_endpoint_geeft_dezelfde_stand_als_het_event(client, budget):
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=62_000))
    resp = client.get("/api/usage", headers={"Authorization": f"Bearer {_token()}"})
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"
    with _verbind(client) as ws:
        (event,) = _tot_pong(ws)
    assert resp.json() == {k: v for k, v in event.items() if k != "type"} == budget.stand("anna@hu.nl")


def test_het_endpoint_zonder_inlog_is_401(client):
    assert client.get("/api/usage").status_code == 401
    assert client.get("/api/usage", headers={"Authorization": "Bearer onzin"}).status_code == 401


def test_het_endpoint_voor_een_gast_is_204_zonder_body(gastclient):
    resp = gastclient.get("/api/usage")
    assert resp.status_code == 204 and resp.content == b""


def test_het_endpoint_voor_een_vrijgesteld_account_is_204(client, budget, monkeypatch):
    monkeypatch.setattr(budget, "TOKENBUDGET_VRIJGESTELD", frozenset({"demo"}))
    resp = client.get("/api/usage", headers={"Authorization": f"Bearer {_token('demo')}"})
    assert resp.status_code == 204 and resp.content == b""


def test_het_endpoint_zonder_budget_is_204(client, budget, monkeypatch):
    monkeypatch.setattr(budget, "TOKENBUDGET_DAG", 0)
    monkeypatch.setattr(budget, "TOKENBUDGET_MAAND", 0)
    resp = client.get("/api/usage", headers={"Authorization": f"Bearer {_token()}"})
    assert resp.status_code == 204 and resp.content == b""
