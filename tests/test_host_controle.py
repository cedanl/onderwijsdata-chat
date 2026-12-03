"""Lokaal weigert de app een vreemde Host-header (DNS-rebinding).

Met APP_ENV=local is er geen login: elke bezoeker is `gast`. Een pagina van een aanvaller kan haar naam via DNS-rebinding
naar 127.0.0.1 laten wijzen; de browser stuurt dan haar eigen naam als Host en ziet de lokale app als dezelfde origin.
Daarom krijgt lokaal een Host buiten localhost, IP-adressen en de hosts van SERVER_URL en CORS_ORIGINS een 400, voordat
er routecode draait. Andere omgevingen hebben een login en blijven zoals ze waren.
"""

import pytest
from starlette.testclient import WebSocketDenialResponse

from config import Config
from core.herkomst import host_toegestaan

VREEMD = "rebind.attacker.example"
SLEUTEL = "sleutel-a-0123456789abcdef"


# ── De parser ──────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "localhost:8000",
        "LOCALHOST:8000",
        "127.0.0.1",
        "127.0.0.1:8010",
        "172.17.0.2:8000",
        "[::1]",
        "[::1]:8000",
        "[fe80::1]:5173",
        "chat.voorbeeld.nl",
        "Chat.Voorbeeld.NL:443",
    ],
)
def test_toegestane_hosts(host):
    assert host_toegestaan(host, {"chat.voorbeeld.nl"})


@pytest.mark.parametrize(
    "host",
    [
        None,
        "",
        "   ",
        VREEMD,
        f"{VREEMD}:8010",
        "localhost.attacker.example",
        "127.0.0.1.nip.io",
        "sub.localhost",
        "localhost:",
        "localhost:abc",
        "localhost:99999",
        "localhost:8000:1",
        "[::1",
        "[::1]x",
        "[::1]:",
        "[localhost]:8000",
        "::1",  # IPv6 zonder haken is geen geldige Host
        "chat.voorbeeld.nl.attacker.example",
    ],
)
def test_geweigerde_hosts(host):
    assert not host_toegestaan(host, {"chat.voorbeeld.nl"})


# ── De app lokaal ──────────────────────────────────────────────────────────────────────


@pytest.fixture
def lokaal(monkeypatch):
    monkeypatch.setattr(Config, "APP_ENV", "local")
    monkeypatch.setattr(Config, "SERVER_URL", None)
    monkeypatch.setattr(Config, "CORS_ORIGINS", "")


def test_een_vreemde_host_krijgt_400_zonder_dat_de_route_draait(lokaal, app_client, monkeypatch):
    client = app_client()
    from routes import persistence

    aanroepen = []
    monkeypatch.setattr(persistence.persistence_db, "list_conversations", lambda *a, **k: aanroepen.append(a) or [])

    antwoord = client.get("/api/conversations", headers={"Host": f"{VREEMD}:8010"})

    assert antwoord.status_code == 400
    assert VREEMD not in antwoord.text  # de Host komt niet terug in het antwoord
    assert aanroepen == []
    # Ter controle: met een lokale Host draait de route wel.
    assert client.get("/api/conversations", headers={"Host": "localhost:8000"}).status_code == 200
    assert len(aanroepen) == 1


def test_zonder_host_ook_400(lokaal, app_client):
    client = app_client()
    antwoord = client.get("/health", headers={"Host": ""})
    assert antwoord.status_code == 400


def test_de_chat_weigert_een_upgrade_met_een_vreemde_host(lokaal, app_client):
    """Zonder deze controle nam de Origin-controle hem aan: Origin en Host zijn dan allebei de naam van de aanvaller."""
    client = app_client()
    with (
        pytest.raises(WebSocketDenialResponse) as geweigerd,
        client.websocket_connect(
            "/api/chat", headers={"Host": f"{VREEMD}:8010", "Origin": f"http://{VREEMD}:8010"}
        ) as ws,
    ):
        ws.receive_text()
    assert geweigerd.value.status_code == 400


def test_mcp_weigert_een_vreemde_host_ook_met_een_geldige_sleutel(lokaal, app_client, monkeypatch):
    from fastapi.testclient import TestClient

    import server
    from routes import mcp_http

    app_client()  # een eigen database en een verse server, zoals elders
    monkeypatch.setattr(mcp_http, "MCP_API_KEYS", (SLEUTEL,))
    app = server.create_app(api_docs=False)
    with TestClient(app, base_url="http://localhost") as client:
        antwoord = client.post(
            "/mcp",
            headers={
                "Host": VREEMD,
                "Authorization": f"Bearer {SLEUTEL}",
                "Accept": "application/json, text/event-stream",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "0"},
                },
            },
        )
    assert antwoord.status_code == 400


@pytest.mark.parametrize(
    "host",
    [
        "localhost:8000",
        "127.0.0.1:8010",
        "[::1]:8000",
        "172.17.0.2:8000",  # devcontainer: het IP van de container
        "chat.voorbeeld.nl",  # de host van SERVER_URL
        "andere.voorbeeld.nl",  # de host van CORS_ORIGINS
    ],
)
def test_lokale_en_ingestelde_hosts_mogen(lokaal, app_client, monkeypatch, host):
    monkeypatch.setattr(Config, "SERVER_URL", "https://chat.voorbeeld.nl")
    monkeypatch.setattr(Config, "CORS_ORIGINS", "https://andere.voorbeeld.nl")
    client = app_client()
    assert client.get("/health", headers={"Host": host}).status_code == 200


# ── Andere omgevingen ──────────────────────────────────────────────────────────────────


def test_buiten_lokaal_geen_host_controle(app_client, monkeypatch):
    monkeypatch.setattr(Config, "APP_ENV", "test")
    client = app_client(users="anna:geheim")
    assert client.get("/health", headers={"Host": VREEMD}).status_code == 200
