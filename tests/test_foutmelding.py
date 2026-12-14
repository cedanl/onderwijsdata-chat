"""Fouten naar GlitchTip, zonder gegevens (#1699, core/foutmelding.py).

Geen test gaat naar buiten: een nep-DSN op `glitchtip.invalid` met een eigen transport dat de enveloppen bewaart, of
een gesloten poort op localhost. Elke test zet het melden zelf aan en de fixture zet het daarna weer uit, zodat geen
client van de SDK blijft hangen voor de volgende test.
"""

import json
import logging
import socket
import sys
import time
from typing import Any

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from config import Config
from core import errors, foutmelding
from core.appversie import app_versie
from tests.lokaal import LokaleTestClient

NEP_DSN = "https://public@glitchtip.invalid/1"
logger = logging.getLogger(__name__)


class Opname(Transport):
    """Een transport dat niets verstuurt en elke envelop bewaart."""

    def __init__(self) -> None:
        super().__init__()
        self.enveloppen: list[Any] = []

    def capture_envelope(self, envelope) -> None:
        self.enveloppen.append(envelope)

    @property
    def meldingen(self) -> list[dict]:
        return [m for e in self.enveloppen if (m := e.get_event()) is not None]

    def ruw(self) -> str:
        """Alles wat het transport zou versturen, zoals het over de lijn gaat."""
        return b"".join(e.serialize() for e in self.enveloppen).decode("utf-8", errors="replace")


@pytest.fixture(autouse=True)
def melden_daarna_uit():
    yield
    foutmelding.stop_foutmelding(timeout=0)
    assert not sentry_sdk.get_client().is_active()


@pytest.fixture
def opname() -> Opname:
    transport = Opname()
    assert foutmelding.start_foutmelding(dsn=NEP_DSN, omgeving="test", transport=transport) is True
    return transport


def _vang(functie) -> Exception:
    try:
        functie()
    except Exception as exc:
        return exc
    raise AssertionError("geen uitzondering")


# ── 1, 2: standaard en lokaal uit ──


@pytest.mark.parametrize("dsn", [None, "", "   "])
def test_zonder_dsn_start_er_niets(monkeypatch, dsn):
    monkeypatch.setattr(Config, "GLITCHTIP_DSN", dsn)
    monkeypatch.setattr(Config, "APP_ENV", "test")
    monkeypatch.setattr(sentry_sdk, "init", lambda *a, **k: pytest.fail("sentry_sdk.init aangeroepen"))

    assert foutmelding.start_foutmelding() is False
    assert not sentry_sdk.get_client().is_active()
    # Een fout loggen en melden stuurt niets en breekt niets.
    errors.log_interne_fout(_vang(lambda: 1 / 0), "test")
    try:
        raise RuntimeError("kapot")
    except RuntimeError:
        logger.exception("Mislukt")
    assert not sentry_sdk.get_client().is_active()


def test_met_dsn_maar_lokaal_start_er_niets(monkeypatch):
    monkeypatch.setattr(Config, "GLITCHTIP_DSN", NEP_DSN)
    monkeypatch.setattr(Config, "APP_ENV", "local")
    monkeypatch.setattr(sentry_sdk, "init", lambda *a, **k: pytest.fail("sentry_sdk.init aangeroepen"))

    assert foutmelding.start_foutmelding() is False
    assert foutmelding.start_foutmelding(dsn=NEP_DSN, omgeving="local", transport=Opname()) is False
    assert not sentry_sdk.get_client().is_active()


def test_app_start_en_health_zoals_voorheen_zonder_dsn(monkeypatch):
    monkeypatch.setattr(Config, "GLITCHTIP_DSN", None)
    monkeypatch.setattr(sentry_sdk, "init", lambda *a, **k: pytest.fail("sentry_sdk.init aangeroepen"))
    import server

    # Met `with` draait de lifespan, en daarmee start_foutmelding en stop_foutmelding.
    with LokaleTestClient(server.create_app()) as client:
        antwoord = client.get("/health")
    assert antwoord.status_code == 200
    assert antwoord.json()["status"] == "ok"
    assert not sentry_sdk.get_client().is_active()


def test_dsn_uit_de_config_met_een_sdp_omgeving_zet_het_aan(monkeypatch):
    monkeypatch.setattr(Config, "GLITCHTIP_DSN", NEP_DSN)
    monkeypatch.setattr(Config, "APP_ENV", "test")
    assert foutmelding.start_foutmelding(transport=Opname()) is True
    assert sentry_sdk.get_client().is_active()


# ── 3: een fout komt aan als één melding met type, frames, versie en omgeving ──


def _controleer_melding(melding: dict, type_: str) -> None:
    (uitzondering,) = [w for w in melding["exception"]["values"] if w["type"] == type_]
    frames = uitzondering["stacktrace"]["frames"]
    assert frames, "geen stacktrace"
    for frame in frames:
        assert set(frame) <= {"module", "function", "lineno", "in_app", "filename"}
        assert isinstance(frame["lineno"], int) and frame["function"]
    assert melding["release"] == app_versie(Config.APP_VERSION)
    assert melding["environment"] == "test"


def test_onverwachte_fout_in_een_route_is_een_melding(opname):
    import server

    app = server.create_app()

    def stuk():
        raise KeyError("x")

    app.add_api_route("/api/test-foutmelding", stuk)
    antwoord = LokaleTestClient(app).get("/api/test-foutmelding")

    assert antwoord.status_code == 500
    (melding,) = opname.meldingen
    _controleer_melding(melding, "KeyError")
    assert any(f.get("function") == "stuk" for f in melding["exception"]["values"][-1]["stacktrace"]["frames"])


def test_log_interne_fout_is_een_melding_met_stacktrace(opname):
    errors.log_interne_fout(_vang(lambda: 1 / 0), "verwerking")
    (melding,) = opname.meldingen
    _controleer_melding(melding, "ZeroDivisionError")


def test_logger_exception_is_een_melding_met_stacktrace(opname):
    try:
        raise RuntimeError("kapot")
    except RuntimeError:
        logger.exception("Stap mislukt: %s", "stap")
    (melding,) = opname.meldingen
    _controleer_melding(melding, "RuntimeError")
    assert melding["logentry"] == {"message": "Stap mislukt: %s"}
    assert melding["level"] == "error"


def test_een_warning_is_geen_melding(opname):
    logger.warning("Alleen een waarschuwing")
    assert opname.meldingen == []


# ── 4, 5: geen gegevens in de melding ──

VRAAG = "MERKVRAAG-hoeveel-studenten-heeft-Jansen"
GESPREK = "MERKGESPREK-mijn-bsn-is-123456789"
LOGARG = "MERKLOGARG-vraag-van-de-gebruiker"
GEBRUIKER = "merkgebruikerpietje"
BODY = "MERKBODY-json-veld"
QUERY = "MERKQUERY-zoekterm"
COOKIE = "MERKCOOKIE-sessie"
HEADER = "MERKHEADER-waarde"
EXTRA = "MERKEXTRA-invoer"
TAG = "MERKTAG-invoer"
CONTEXT = "MERKCONTEXT-invoer"
KRUIMEL = "MERKKRUIMEL-gebruikerstekst"
MARKERS = (VRAAG, GESPREK, LOGARG, GEBRUIKER, BODY, QUERY, COOKIE, HEADER, EXTRA, TAG, CONTEXT, KRUIMEL)

_VERBODEN_SLEUTELS = {
    "vars",
    "abs_path",
    "server_name",
    "user",
    "request",
    "breadcrumbs",
    "extra",
    "tags",
    "value",
    "params",
    "formatted",
    "context_line",
    "pre_context",
    "post_context",
    "modules",
    "threads",
}


def _sleutels(obj: Any) -> set[str]:
    if isinstance(obj, dict):
        return set(obj) | {s for v in obj.values() for s in _sleutels(v)}
    if isinstance(obj, list):
        return {s for v in obj for s in _sleutels(v)}
    return set()


def _fout_met_vraag() -> None:
    raise ValueError(f"Geen data voor de vraag {VRAAG!r}")


def _fout_met_gesprek() -> None:
    bericht = {"type": "chat", "message": GESPREK, "geschiedenis": [{"role": "user", "content": GESPREK}]}
    assert bericht
    raise TypeError("kan bericht niet verwerken")


def _fout_uit_een_thuismap() -> Exception:
    # Code die in /home/<gebruiker>/... staat: het pad en de naam mogen niet mee.
    pad = f"/home/{GEBRUIKER}/projecten/{GEBRUIKER}/stap.py"
    code = compile("def stap(geheim):\n    raise OSError('stuk')\n", pad, "exec")
    ruimte: dict[str, Any] = {"__name__": "stap"}
    exec(code, ruimte)
    return _vang(lambda: ruimte["stap"](GEBRUIKER))


def _alle_gevallen(opname: Opname) -> None:
    import server

    sentry_sdk.add_breadcrumb(message=KRUIMEL, category="chat", data={"tekst": KRUIMEL})
    sentry_sdk.set_tag("vraag", TAG)
    sentry_sdk.set_extra("invoer", EXTRA)
    sentry_sdk.set_context("gesprek", {"inhoud": CONTEXT})
    sentry_sdk.set_user({"id": GEBRUIKER, "username": GEBRUIKER, "email": f"{GEBRUIKER}@example.org"})
    logger.info("Vraag binnen: %s", KRUIMEL)

    # Een fouttekst die de vraag citeert, en een lokale variabele met een websocketbericht.
    errors.log_interne_fout(_vang(_fout_met_vraag), "verwerking")
    foutmelding.meld_uitzondering(_vang(_fout_met_gesprek))
    # Logregels met de vraag als argument, en met invoer in `extra`.
    logger.error("Vraag mislukt: %s", LOGARG, extra={"vraag": EXTRA})
    try:
        _fout_met_vraag()
    except ValueError:
        logger.exception("Beurt mislukt voor %s", LOGARG)
    # Een pad in een thuismap.
    foutmelding.meld_uitzondering(_fout_uit_een_thuismap())

    # Een verzoek met JSON-body, query, cookies en headers op een route die stukgaat.
    app = server.create_app()

    async def stuk():
        raise RuntimeError(f"verzoek {BODY}")

    app.add_api_route("/api/test-foutmelding", stuk, methods=["POST"])
    client = LokaleTestClient(app)
    client.cookies.set("sessie", COOKIE)
    antwoord = client.post(
        f"/api/test-foutmelding?q={QUERY}", json={"vraag": BODY}, headers={"X-Vraag": HEADER, "User-Agent": HEADER}
    )
    assert antwoord.status_code == 500

    # Een melding die van zichzelf alles meebrengt wat niet mag (zoals een integratie zou doen).
    sentry_sdk.capture_event(
        {
            "message": VRAAG,
            "logentry": {"message": VRAAG, "params": [LOGARG], "formatted": VRAAG},
            "request": {"url": f"https://x/?q={QUERY}", "data": {"vraag": BODY}, "cookies": {"s": COOKIE}},
            "user": {"username": GEBRUIKER},
            "extra": {"invoer": EXTRA},
            "tags": {"vraag": TAG},
            "server_name": GEBRUIKER,
            "breadcrumbs": {"values": [{"message": KRUIMEL}]},
            "contexts": {"gesprek": {"inhoud": CONTEXT}, "runtime": {"name": "CPython", "build": GESPREK}},
            "transaction": f"/api/conversations/{GESPREK}",
            "fingerprint": [VRAAG],
        }
    )


def test_geen_marker_in_wat_weggaat(opname):
    _alle_gevallen(opname)

    assert len(opname.meldingen) >= 7
    ruw = opname.ruw()
    gelekt = [m for m in MARKERS if m in ruw]
    assert gelekt == [], f"gelekt: {gelekt}"
    assert "/home/" not in ruw


def test_melding_heeft_alleen_toegestane_velden(opname):
    _alle_gevallen(opname)

    for melding in opname.meldingen:
        assert not (_sleutels(melding) & _VERBODEN_SLEUTELS), json.dumps(melding)[:500]
        assert set(melding) <= {*foutmelding._TOPVELDEN, "contexts", "logentry", "exception"}
        if "logentry" in melding:
            assert set(melding["logentry"]) == {"message"}
        for uitzondering in (melding.get("exception") or {}).get("values", []):
            for frame in uitzondering["stacktrace"]["frames"]:
                assert not frame.get("filename", "").startswith("/")
    sjablonen = {m["logentry"]["message"] for m in opname.meldingen if "logentry" in m}
    assert {"Vraag mislukt: %s", "Beurt mislukt voor %s"} <= sjablonen
    # Een melding van buiten de eigen code (capture_event) houdt alleen de vaste tekst.
    assert foutmelding._LOGREGEL_ZONDER_TEKST in sjablonen


def test_een_pad_buiten_de_app_houdt_alleen_de_bestandsnaam(opname):
    foutmelding.meld_uitzondering(_fout_uit_een_thuismap())
    (melding,) = opname.meldingen
    namen = {f.get("filename") for f in melding["exception"]["values"][0]["stacktrace"]["frames"]}
    assert "stap.py" in namen
    assert "tests/test_foutmelding.py" in namen


def test_een_logregel_uit_een_pakket_houdt_geen_tekst(opname):
    # Een pakket kan een f-string met invoer loggen: alleen de eigen code geeft haar sjabloon mee.
    record = logging.LogRecord("litellm", logging.ERROR, "/x/site-packages/litellm/main.py", 1, VRAAG, None, None)
    logging.getLogger("litellm").handle(record)
    (melding,) = opname.meldingen
    assert melding["logentry"] == {"message": foutmelding._LOGREGEL_ZONDER_TEKST}
    assert VRAAG not in opname.ruw()


# ── 6: een onbereikbare GlitchTip houdt de app niet op ──


def _gesloten_poort() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_onbereikbare_host_kost_minder_dan_twee_seconden():
    dsn = f"http://public@127.0.0.1:{_gesloten_poort()}/1"
    begin = time.monotonic()
    assert foutmelding.start_foutmelding(dsn=dsn, omgeving="test") is True
    errors.log_interne_fout(_vang(lambda: 1 / 0), "verwerking")
    logger.error("Nog een fout")
    sentry_sdk.flush(timeout=1)
    foutmelding.stop_foutmelding()
    # Bewust een tijdsgrens: de duur zelf is wat deze test toetst.
    assert time.monotonic() - begin < 2


# ── 7: een fout in het melden raakt de app niet ──


def test_fout_in_before_send_stuurt_niets_en_breekt_niets(opname, monkeypatch):
    def stuk(*_):
        raise RuntimeError("filter kapot")

    monkeypatch.setattr(foutmelding, "_nieuwe_melding", stuk)
    fout_id = errors.log_interne_fout(_vang(lambda: 1 / 0), "verwerking")
    logger.error("Fout zonder filter")

    assert len(fout_id) == 8
    assert opname.enveloppen == []
    assert foutmelding._alleen_toegestaan({"message": VRAAG}, {}) is None


def test_zonder_sentry_sdk_start_er_niets_en_breekt_niets(monkeypatch):
    for naam in [n for n in sys.modules if n == "sentry_sdk" or n.startswith("sentry_sdk.")]:
        monkeypatch.setitem(sys.modules, naam, None)

    assert foutmelding.start_foutmelding(dsn=NEP_DSN, omgeving="test", transport=Opname()) is False
    # Ook als het melden (nog) aan zou staan: meld_uitzondering zwijgt.
    monkeypatch.setattr(foutmelding, "_actief", True)
    foutmelding.meld_uitzondering(_vang(lambda: 1 / 0))
    assert len(errors.log_interne_fout(_vang(lambda: 1 / 0), "verwerking")) == 8
    monkeypatch.setattr(foutmelding, "_actief", False)


def test_ongeldige_dsn_start_niet_en_noemt_haar_niet(caplog):
    with caplog.at_level(logging.WARNING, logger="core.foutmelding"):
        # Zonder eigen transport leest de SDK de DSN zelf, en weigert hij deze.
        assert foutmelding.start_foutmelding(dsn="geen-dsn-MERKDSN", omgeving="test") is False
    assert "MERKDSN" not in caplog.text
    assert not sentry_sdk.get_client().is_active()
