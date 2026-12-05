"""De WebSocket-hartslag staat expliciet in de Dockerfile (#1281).

uvicorn pingt standaard elke 20 s met een timeout van 20 s; die waarden staan nu als vlag in de CMD, zodat een
upgrade van uvicorn ze niet stil verandert. docs/api.md noemt dezelfde getallen.
"""

import json
from pathlib import Path

import pytest

from routes import chat

DOCKERFILE = Path(__file__).parent.parent / "Dockerfile"


def _cmd() -> list[str]:
    regels = [r for r in DOCKERFILE.read_text().splitlines() if r.startswith("CMD ")]
    return json.loads(regels[-1].removeprefix("CMD "))


@pytest.mark.parametrize(("vlag", "waarde"), [("--ws-ping-interval", "20"), ("--ws-ping-timeout", "20")])
def test_uvicorn_start_met_een_expliciete_websocket_hartslag(vlag, waarde):
    cmd = _cmd()
    assert vlag in cmd, f"{vlag} ontbreekt in de CMD: {cmd}"
    assert cmd[cmd.index(vlag) + 1] == waarde


def test_de_overige_vlaggen_blijven_staan():
    cmd = _cmd()
    assert cmd[cmd.index("--ws-max-size") + 1] == "4194304"
    assert cmd[cmd.index("--timeout-graceful-shutdown") + 1] == "45"


def test_docs_api_noemt_dezelfde_hartslag():
    api = (Path(__file__).parent.parent / "docs" / "api.md").read_text()
    assert "elke 20 s" in api
    assert "timeout van 20 s" in api


@pytest.fixture
def ws_client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    from persistence import db

    db.init_db()
    import server
    from tests.lokaal import LokaleTestClient

    monkeypatch.setattr(chat, "AUTH_ENABLED", False)
    return LokaleTestClient(server.app)


def _eerste_frame_van_type(ws, soort: str, plafond: int = 10) -> dict:
    gezien = []
    for _ in range(plafond):
        frame = json.loads(ws.receive_text())
        if frame["type"] == soort:
            return frame
        gezien.append(frame)
    raise AssertionError(f"geen {soort} binnen {plafond} frames: {gezien}")


def test_reset_direct_na_het_verbinden_geeft_reset_done(ws_client):
    with ws_client.websocket_connect("/api/chat") as ws:
        ws.send_text(json.dumps({"action": "reset"}))
        assert _eerste_frame_van_type(ws, "reset_done") == {"type": "reset_done"}
        ws.send_text(json.dumps({"action": "ping"}))
        assert _eerste_frame_van_type(ws, "pong") == {"type": "pong"}
