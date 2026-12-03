"""Logregels en startfouten: JSON met tijdzone, uvicorn in dezelfde vorm, geen toegangslog (#1186).

Het log van een SDP-omgeving gaat naar een logaggregator: elke regel moet JSON zijn, met een tijdstempel die een zone
noemt, en het toegangslog van uvicorn (client-adres, pad met gespreks- en rapport-ID's) hoort er niet in.
"""

import io
import json
import logging
import logging.config
import os
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import uvicorn
import uvicorn.config
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect
from websockets.typing import Origin

import logging_config

_ROOT = Path(__file__).resolve().parent.parent

_UVICORN = ("uvicorn", "uvicorn.error", "uvicorn.access")


def _record(bericht: str = "hallo") -> logging.LogRecord:
    return logging.LogRecord("x", logging.INFO, __file__, 1, bericht, None, None)


# --- #1153: tijdstempel met tijdzone ---


def test_json_tijdstempel_noemt_de_tijdzone():
    tijd = datetime.fromisoformat(json.loads(logging_config.JSONFormatter().format(_record()))["timestamp"])
    assert tijd.utcoffset() == timedelta(0)


def test_json_tijdstempel_volgt_het_moment_van_de_regel():
    record = _record()
    record.created = 1_700_000_000.5
    stempel = json.loads(logging_config.JSONFormatter().format(record))["timestamp"]
    assert stempel == "2023-11-14T22:13:20.500000+00:00"


def test_de_code_gebruikt_geen_utcnow_meer():
    bron = logging_config.__file__
    with open(bron, encoding="utf-8") as f:
        assert "utcnow" not in f.read()


# --- #1152 en #1114: de loggers van uvicorn in dezelfde vorm, zonder toegangslog ---


@pytest.fixture
def logging_zoals_uvicorn_het_laat(capsys):
    """Eerst de logging van uvicorn zelf (die loopt vóór het laden van de app), dan die van de app, op stdout.

    Zet daarna alles terug: setup_logging verandert de root- en uvicorn-loggers voor de hele testrun.
    """
    namen = ("", *_UVICORN)
    voor = {
        n: (lg.handlers[:], lg.filters[:], lg.level, lg.propagate, lg.disabled)
        for n in namen
        if (lg := logging.getLogger(n))
    }
    logging.config.dictConfig(uvicorn.config.LOGGING_CONFIG)
    yield capsys
    for naam, (handlers, filters, niveau, propagate, disabled) in voor.items():
        logger = logging.getLogger(naam)
        logger.handlers[:] = handlers
        logger.filters[:] = filters
        logger.setLevel(niveau)
        logger.propagate, logger.disabled = propagate, disabled


def _stdout_regels(capsys) -> list[str]:
    return [r for r in capsys.readouterr().out.splitlines() if r.strip()]


def _uvicorn_schrijft():
    """Wat uvicorn bij het opstarten, tijdens een verzoek en bij een fout in de app schrijft."""
    logging.getLogger("uvicorn.error").info("Started server process [%d]", 1234)
    logging.getLogger("uvicorn.error").info("Application startup complete.")
    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d', "203.0.113.7:57334", "PUT", "/api/conversations/conv-abc-123", "1.1", 200
    )
    try:
        raise RuntimeError("kapot")
    except RuntimeError:
        logging.getLogger("uvicorn.error").error("Exception in ASGI application\n", exc_info=True)


def test_buiten_local_is_elke_regel_van_uvicorn_json(logging_zoals_uvicorn_het_laat):
    logging_config.setup_logging(level="INFO", json_format=True)

    _uvicorn_schrijft()

    regels = _stdout_regels(logging_zoals_uvicorn_het_laat)
    assert regels
    records = [json.loads(r) for r in regels]
    assert {r["logger"] for r in records} == {"uvicorn.error"}
    assert any(r["message"] == "Application startup complete." for r in records)


def test_een_onafgevangen_fout_is_buiten_local_een_json_regel_met_de_traceback_erin(logging_zoals_uvicorn_het_laat):
    logging_config.setup_logging(level="INFO", json_format=True)

    _uvicorn_schrijft()

    [fout] = [json.loads(r) for r in _stdout_regels(logging_zoals_uvicorn_het_laat) if "ASGI" in r]
    assert fout["level"] == "ERROR"
    assert "Traceback" in fout["exception"] and "RuntimeError: kapot" in fout["exception"]


def test_in_local_blijft_de_tekstvorm_en_gaat_ook_uvicorn_door_het_verbindingsfilter(logging_zoals_uvicorn_het_laat):
    logging_config.setup_logging(level="INFO", json_format=False)

    _uvicorn_schrijft()

    regels = _stdout_regels(logging_zoals_uvicorn_het_laat)
    assert any("uvicorn.error [-] - Application startup complete." in r for r in regels)
    assert not any(r.startswith("{") for r in regels)


@pytest.mark.parametrize("json_format", [True, False])
def test_het_toegangslog_noemt_geen_adres_pad_of_id(logging_zoals_uvicorn_het_laat, json_format):
    logging_config.setup_logging(level="INFO", json_format=json_format)

    _uvicorn_schrijft()

    uitvoer = "\n".join(_stdout_regels(logging_zoals_uvicorn_het_laat))
    for lek in ("203.0.113.7", "57334", "conv-abc-123", "/api/conversations", "PUT"):
        assert lek not in uitvoer


def test_uvicorn_houdt_geen_eigen_handlers_meer(logging_zoals_uvicorn_het_laat):
    logging_config.setup_logging(level="INFO", json_format=True)

    for naam in _UVICORN:
        logger = logging.getLogger(naam)
        assert logger.handlers == [] and logger.propagate


def test_het_logniveau_van_de_app_geldt_ook_voor_uvicorn(logging_zoals_uvicorn_het_laat):
    logging_config.setup_logging(level="WARNING", json_format=True)

    logging.getLogger("uvicorn.error").info("Application startup complete.")

    assert _stdout_regels(logging_zoals_uvicorn_het_laat) == []


# --- #1349: de WebSocket-regel van uvicorn noemt geen client-adres en geen query ---

_VREEMDE_ORIGIN = Origin("https://elders.example")


async def _chat_app(scope, receive, send):
    """Een kleine ASGI-app met de poortwachter van /api/chat: weigert een vreemde Origin en een verbinding zonder token.

    De WebSocket-regel komt van uvicorn zelf, vóór de app verder iets doet; de echte app is hier niet nodig.
    """
    await receive()  # websocket.connect
    headers = dict(scope["headers"])
    if headers.get(b"origin", b"").decode() == _VREEMDE_ORIGIN or b"token=t" not in headers.get(b"cookie", b""):
        await send({"type": "websocket.close", "code": 1008})
        return
    await send({"type": "websocket.accept"})
    await send({"type": "websocket.close", "code": 1000})


@pytest.fixture
def uvicorn_server(logging_zoals_uvicorn_het_laat):
    """Een echte uvicorn-server in dit proces, op een vrije poort, die X-Forwarded-For van iedereen vertrouwt.

    De handler van setup_logging schrijft naar een eigen buffer: de server schrijft uit een andere draad, ook tussen
    de fasen van de test, en stdout van capsys wisselt per fase.
    """
    logging_config.setup_logging(level="INFO", json_format=True)
    buffer = io.StringIO()
    [handler] = logging.getLogger().handlers
    assert isinstance(handler, logging.StreamHandler)
    handler.setStream(buffer)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(
        uvicorn.Config(
            _chat_app,
            host="127.0.0.1",
            port=sock.getsockname()[1],
            forwarded_allow_ips="*",
            log_config=None,
            lifespan="off",
        )
    )
    draad = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    draad.start()
    deadline = time.monotonic() + 30
    while not server.started:
        assert draad.is_alive() and time.monotonic() < deadline, "uvicorn startte niet binnen 30 s"
        time.sleep(0.05)
    yield f"ws://127.0.0.1:{sock.getsockname()[1]}/api/chat?q=geheim", buffer
    server.should_exit = True
    draad.join(timeout=30)
    sock.close()


def test_de_websocket_regel_van_uvicorn_noemt_geen_adres_en_geen_query(uvicorn_server):
    url, buffer = uvicorn_server
    eigen = Origin("http://127.0.0.1")
    for ip in ("198.51.100.41", "2001:db8::41"):
        with connect(url, origin=eigen, additional_headers={"X-Forwarded-For": ip, "Cookie": "token=t"}):
            pass
    for origin, kop in ((_VREEMDE_ORIGIN, {"Cookie": "token=t"}), (eigen, {})):
        with pytest.raises(InvalidStatus) as geweigerd:
            connect(url, origin=origin, additional_headers={"X-Forwarded-For": "198.51.100.41", **kop})
        assert geweigerd.value.response.status_code == 403

    uitvoer = "\n".join(r for r in buffer.getvalue().splitlines() if r.strip())
    for lek in ("198.51.100.41", "2001:db8::41", "geheim"):
        assert lek not in uitvoer
    berichten = [r["message"] for r in map(json.loads, uitvoer.splitlines()) if r["logger"] == "uvicorn.error"]
    websocket = [b for b in berichten if "WebSocket /api/chat" in b]
    assert [b.endswith("[accepted]") for b in websocket] == [True, True, False, False]
    assert all(b.endswith("403") for b in websocket[2:])
    assert not any("?" in b for b in websocket)
    assert all(b.startswith('- - "WebSocket /api/chat"') for b in websocket)


def test_het_filter_laat_andere_regels_en_vreemde_args_ongemoeid():
    filter_ = logging_config.WebSocketAdresFilter()
    for msg, args in (
        ("Started server process [%d]", (1234,)),
        ('%s - "WebSocket %s" [accepted]', None),
        ('%s - "WebSocket %s" [accepted]', ("1.2.3.4:5",)),
        ('%s - "WebSocket %s" [accepted]', ("1.2.3.4:5", 42)),
    ):
        record = logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1, msg, args, None)
        assert filter_.filter(record) is True
        assert record.args == args


def test_het_filter_haalt_adres_en_query_ook_uit_een_al_ingevulde_regel():
    """LiteLLM vult de regel van uvicorn.error al in (args leeg) vóór dit filter aan de beurt is."""
    record = logging.LogRecord(
        "uvicorn.error", logging.INFO, __file__, 1, '[2001:db8::41]:0 - "WebSocket /api/chat?q=geheim" 403', None, None
    )
    assert logging_config.WebSocketAdresFilter().filter(record) is True
    assert record.getMessage() == '- - "WebSocket /api/chat" 403'


def test_het_filter_houdt_de_statuscode_van_een_http_antwoord():
    record = logging.LogRecord(
        "uvicorn.error", logging.INFO, __file__, 1, '%s - "WebSocket %s" %d', ("1.2.3.4:5", "/api/chat?q=x", 401), None
    )
    assert logging_config.WebSocketAdresFilter().filter(record) is True
    assert record.getMessage() == '- - "WebSocket /api/chat" 401'


# --- #1163: een ongeldige LOG_LEVEL is een configuratiemelding ---


def _start(tmp_path, **env) -> subprocess.CompletedProcess:
    """Importeer server.py in een eigen proces, zoals uvicorn dat doet, met alleen deze configuratie."""
    basis = {
        k: v
        for k, v in os.environ.items()
        if k not in ("LOG_LEVEL", "CHAT_USERS", "CHAT_SECRET", "OIDC_PROVIDER", "SESSION_TTL_HOURS")
    }
    return subprocess.run(
        [sys.executable, "-c", "import server"],
        cwd=_ROOT,
        env={**basis, "DATABASE_PATH": str(tmp_path / "start.db"), **env},
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_een_ongeldige_log_level_stopt_de_start_met_een_regel_zonder_traceback(tmp_path):
    uitslag = _start(tmp_path, APP_ENV="local", LOG_LEVEL="garbage")

    assert uitslag.returncode != 0
    assert "Traceback" not in uitslag.stdout + uitslag.stderr
    [regel] = uitslag.stdout.splitlines()
    assert "LOG_LEVEL moet een van DEBUG, INFO, WARNING, ERROR, CRITICAL zijn, kreeg: GARBAGE" in regel


def test_buiten_local_is_die_ene_regel_json(tmp_path):
    uitslag = _start(tmp_path, APP_ENV="test", CHAT_USERS="admin:pw", CHAT_SECRET="s", LOG_LEVEL="garbage")

    assert uitslag.returncode != 0
    assert "Traceback" not in uitslag.stdout + uitslag.stderr
    [regel] = uitslag.stdout.splitlines()
    assert "LOG_LEVEL moet" in json.loads(regel)["message"]


@pytest.mark.parametrize("waarde", ["info", "Warning", " debug "])
def test_een_geldige_log_level_in_kleine_letters_werkt(waarde):
    uitvoer = subprocess.run(
        [sys.executable, "-c", "from config import Config; Config.validate(); print(Config.log_level())"],
        cwd=_ROOT,
        env={**os.environ, "LOG_LEVEL": waarde, "APP_ENV": "local"},
        capture_output=True,
        text=True,
        check=True,
    )

    assert uitvoer.stdout.strip().splitlines()[-1] == waarde.strip().upper()


def test_een_lege_log_level_is_de_standaard():
    uitvoer = subprocess.run(
        [sys.executable, "-c", "from config import Config; print(Config.log_level())"],
        cwd=_ROOT,
        env={**os.environ, "LOG_LEVEL": " "},
        capture_output=True,
        text=True,
        check=True,
    )

    assert uitvoer.stdout.strip() == "INFO"


# --- #1164: een ontbrekende CHAT_SECRET is een configuratiemelding ---


@pytest.mark.parametrize("login", [{"CHAT_USERS": "admin:pw"}, {"OIDC_PROVIDER": "sram"}])
def test_buiten_local_stopt_een_ontbrekende_chat_secret_met_een_json_regel(tmp_path, login):
    uitslag = _start(tmp_path, APP_ENV="test", **login)

    assert uitslag.returncode != 0
    assert "Traceback" not in uitslag.stdout + uitslag.stderr
    [regel] = uitslag.stdout.splitlines()
    bericht = json.loads(regel)
    assert bericht["level"] == "ERROR"
    assert bericht["message"].startswith("Configuration validation failed: CHAT_SECRET moet ingesteld zijn")


def test_in_local_is_het_een_leesbare_regel(tmp_path):
    uitslag = _start(tmp_path, APP_ENV="local", CHAT_USERS="admin:pw")

    assert uitslag.returncode != 0
    assert "Traceback" not in uitslag.stdout + uitslag.stderr
    [regel] = uitslag.stdout.splitlines()
    assert "Configuration validation failed: CHAT_SECRET moet ingesteld zijn" in regel
    assert not regel.startswith("{")


def test_een_ongeldige_sessieduur_is_dezelfde_soort_melding(tmp_path):
    uitslag = _start(tmp_path, APP_ENV="local", SESSION_TTL_HOURS="veel")

    assert uitslag.returncode != 0
    assert "Traceback" not in uitslag.stdout + uitslag.stderr
    [regel] = uitslag.stdout.splitlines()
    assert "Configuration validation failed: SESSION_TTL_HOURS moet een positief aantal uren zijn" in regel


def test_met_chat_secret_start_de_app(tmp_path):
    uitslag = _start(tmp_path, APP_ENV="test", CHAT_USERS="admin:pw", CHAT_SECRET="een-geheim")

    assert uitslag.returncode == 0
    assert "Configuration validation failed" not in uitslag.stdout
