"""Fouten naar GlitchTip, zonder gegevens (#1699, core/foutmelding.py).

Geen test gaat naar buiten: een nep-DSN op `glitchtip.invalid` met een eigen transport dat de enveloppen bewaart, of
een gesloten poort op localhost. Elke test zet het melden zelf aan en de fixture zet het daarna weer uit, zodat geen
client van de SDK blijft hangen voor de volgende test.
"""

import ast
import asyncio
import json
import logging
import os
import platform
import re
import socket
import sys
import time
from pathlib import Path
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


COMMIT = "0123456789abcdef0123456789abcdef01234567"


@pytest.fixture
def opname(monkeypatch) -> Opname:
    monkeypatch.setattr(Config, "GIT_COMMIT", COMMIT)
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
        assert set(melding) <= {*foutmelding._TOPVELDEN, "contexts", "logentry", "exception", "tags", "fingerprint"}
        assert set(melding.get("tags", {})) <= set(foutmelding._TAGS)
        assert set(melding.get("contexts", {})) <= {*foutmelding._CONTEXTS, "bibliotheken"}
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


# ── #1701: structurele context, zonder gegevens ──

EXACT_TOKENS = 98765432
KANARIE_BESTAND = "MERKBESTAND-cijfers-2024.xlsx"
KANARIE_PAD = "/home/merkgebruikerklaas/data"
KANARIE_EMAIL = "merk.klaas@example.org"
KANARIE_CEL = "MERKCEL-4242"
KANARIE_VRAAG = "MERKVRAAGTEKST hoeveel studenten in Delft"
KANARIE_IP = "203.0.113.77"
KANARIE_OMGEVING = "MERKOMGEVING-geheim"
KANARIE_LOKAAL = "MERKLOKAAL-variabele"
KANARIES = (
    KANARIE_BESTAND,
    KANARIE_PAD,
    "merkgebruikerklaas",
    KANARIE_EMAIL,
    KANARIE_CEL,
    KANARIE_VRAAG,
    "MERKVRAAGTEKST",
    KANARIE_IP,
    KANARIE_OMGEVING,
    KANARIE_LOKAAL,
)


def _route_app(pad: str = "/api/test-foutmelding/{naam}", methode: str = "GET"):
    import server

    app = server.create_app()

    async def stuk(naam: str):
        raise KeyError(f"geen {naam}")

    app.add_api_route(pad, stuk, methods=[methode])
    return app


def _toolfout(monkeypatch, sql: str) -> str:
    """Een echte aanroep via tools.dispatch van een tool die stukgaat, met de argumenten van het model."""
    import tools

    def stuk(data_key: str, sql: str = "") -> str:
        lokaal = KANARIE_LOKAAL
        raise ValueError(f"kan {sql} niet uitvoeren op {data_key} ({lokaal})")

    monkeypatch.setitem(tools._HANDLERS, "query_data", stuk)
    tekst, _ = tools.dispatch("query_data", {"data_key": f"{KANARIE_BESTAND}:{KANARIE_CEL}", "sql": sql})
    return tekst


def test_route_fout_heeft_route_sjabloon_methode_status_en_omgeving(opname):
    antwoord = LokaleTestClient(_route_app()).get(f"/api/test-foutmelding/{KANARIE_CEL}")
    assert antwoord.status_code == 500

    (melding,) = opname.meldingen
    tags, contexts = melding["tags"], melding["contexts"]
    assert tags["route"] == "/api/test-foutmelding/{naam}"
    assert (tags["methode"], tags["status"], tags["waar"]) == ("GET", "500", "route")
    assert tags["commit"] == COMMIT
    assert re.fullmatch(r"[0-9a-f]{12}", tags["run"])
    assert tags["keten"] == "KeyError"
    assert re.fullmatch(r"[0-9a-f]{8}", tags["foutcode"])
    assert tags["installatie"] in {"kubernetes", "docker", "podman", "geen-container"}
    assert contexts["fout"]["route"] == "/api/test-foutmelding/{naam}"
    assert contexts["runtime"] == {"name": platform.python_implementation(), "version": platform.python_version()}
    assert contexts["os"]["name"] == platform.system()
    omgeving = contexts["omgeving"]
    assert omgeving["arch"] == platform.machine()
    assert re.fullmatch(r"\d+-\d+|\d+\+", omgeving["cpu"])
    assert re.fullmatch(r"\d+-\d+|\d+\+", omgeving["geheugen_gib"])
    assert {"fastapi", "litellm", "sentry-sdk"} <= set(contexts["bibliotheken"])
    assert contexts["bibliotheken"]["sentry-sdk"] == sentry_sdk.VERSION
    assert melding["release"] == app_versie(Config.APP_VERSION)
    assert KANARIE_CEL not in opname.ruw()


def test_toolfout_is_een_melding_met_toolnaam_en_duur(opname, monkeypatch):
    tekst = _toolfout(monkeypatch, KANARIE_VRAAG)

    assert tekst.startswith("Fout (toolfout): query_data faalde (ValueError)")
    # Eén melding: de fout met stacktrace; de ERROR-regel van tools.fouten wordt er geen tweede.
    (melding,) = opname.meldingen
    _controleer_melding(melding, "ValueError")
    assert melding["tags"]["tool"] == "query_data"
    assert melding["contexts"]["fout"]["tool"] == "query_data"
    assert re.fullmatch(r"0|0-10\^0|10\^\d+-10\^\d+", melding["contexts"]["verloop"]["duur_tool_ms"])
    assert melding["fingerprint"] == ["ValueError", "tests.test_foutmelding", "stuk"]


def test_een_beurt_geeft_model_duur_latentie_en_tokens_in_klassen(opname, monkeypatch):
    from core import config
    from routes import chat

    async def run_met_fout(messages, session, emit, stop_event, model=None):
        foutmelding.modelaanroep("mock/default", 1.5, EXACT_TOKENS)
        raise RuntimeError(KANARIE_VRAAG)

    monkeypatch.setattr(config, "_AVAILABLE_MODELS_RAW", None)
    monkeypatch.setattr(chat, "agent_run", run_met_fout)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    asyncio.run(chat._process_message(KANARIE_VRAAG, chat._new_session(username="t"), emit, "mock/default"))

    assert [e["type"] for e in events if e["type"] == "error"] == ["error"]
    (melding,) = opname.meldingen
    assert melding["tags"]["model"] == "mock/default"
    assert melding["tags"]["waar"] == "verwerking"
    verloop = melding["contexts"]["verloop"]
    assert verloop["latentie_ms"] == "10^3-10^4"
    assert verloop["tokens"] == "10^7-10^8"
    assert re.fullmatch(r"0|0-10\^0|10\^\d+-10\^\d+", verloop["duur_beurt_ms"])
    ruw = opname.ruw()
    assert str(EXACT_TOKENS) not in ruw and KANARIE_VRAAG not in ruw
    # Buiten de beurt is er geen verloop meer.
    assert foutmelding._VERLOOP.get() is None


def test_buiten_een_beurt_noteert_modelaanroep_niets(opname):
    foutmelding.modelaanroep("mock/default", 1.0, 10)
    errors.log_interne_fout(_vang(lambda: 1 / 0), "citaties")
    (melding,) = opname.meldingen
    assert "verloop" not in melding["contexts"]
    assert melding["tags"]["waar"] == "citaties"


# ── klassen, nooit exacte waarden ──


@pytest.mark.parametrize(
    ("waarde", "verwacht"),
    [
        (-5, "0"),
        (0, "0"),
        (0.5, "0-10^0"),
        (1, "10^0-10^1"),
        (9.99, "10^0-10^1"),
        (10, "10^1-10^2"),
        (999, "10^2-10^3"),
        (1000, "10^3-10^4"),
        (1001, "10^3-10^4"),
        (98765432, "10^7-10^8"),
        (float("nan"), "onbekend"),
        (True, "onbekend"),
    ],
)
def test_klasse_is_een_macht_van_tien(waarde, verwacht):
    assert foutmelding.klasse(waarde) == verwacht


@pytest.mark.parametrize(
    ("waarde", "verwacht"),
    [(0, "0-1"), (1, "0-1"), (1.5, "1-2"), (2, "1-2"), (3, "2-4"), (4, "2-4"), (64, "32-64"), (65, "64+")],
)
def test_emmer_heeft_vaste_grenzen(waarde, verwacht):
    assert foutmelding.emmer(waarde, foutmelding._CPU_EMMERS) == verwacht


def test_geen_exacte_geheugen_of_tokenwaarde_in_de_envelop(opname):
    with foutmelding.beurt("mock/default"):
        foutmelding.modelaanroep("mock/default", 0.123456, EXACT_TOKENS)
        errors.log_interne_fout(_vang(lambda: 1 / 0), "citaties")
    ruw = opname.ruw()
    geheugen = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    for exact in (str(EXACT_TOKENS), str(geheugen), "123.456", "0.123456"):
        assert exact not in ruw, exact
    assert opname.meldingen[0]["contexts"]["verloop"]["latentie_ms"] == "10^2-10^3"


# ── fingerprint: type plus codeplaats, niet de tekst ──


def _vingerafdrukken(opname: Opname) -> list[list[str]]:
    return [m["fingerprint"] for m in opname.meldingen]


def _fout_met_tekst(tekst: str, soort: type[Exception] = ValueError) -> None:
    raise soort(tekst)


def _andere_plek(tekst: str) -> None:
    raise ValueError(tekst)


def test_zelfde_oorzaak_andere_tekst_is_dezelfde_fingerprint(opname):
    foutmelding.meld_uitzondering(_vang(lambda: _fout_met_tekst("vraag een")))
    foutmelding.meld_uitzondering(_vang(lambda: _fout_met_tekst(f"vraag twee {KANARIE_VRAAG}")))
    foutmelding.meld_uitzondering(_vang(lambda: _andere_plek("vraag een")))
    foutmelding.meld_uitzondering(_vang(lambda: _fout_met_tekst("vraag een", KeyError)))

    een, twee, plek, soort = _vingerafdrukken(opname)
    assert een == twee == ["ValueError", "tests.test_foutmelding", "_fout_met_tekst"]
    assert plek == ["ValueError", "tests.test_foutmelding", "_andere_plek"]
    assert soort == ["KeyError", "tests.test_foutmelding", "_fout_met_tekst"]
    codes = [m["tags"]["foutcode"] for m in opname.meldingen]
    assert codes[0] == codes[1] and len(set(codes)) == 3


def test_zelfde_route_ander_pad_is_dezelfde_fingerprint(opname):
    client = LokaleTestClient(_route_app())
    for waarde in ("a", KANARIE_CEL):
        assert client.get(f"/api/test-foutmelding/{waarde}").status_code == 500
    een, twee = _vingerafdrukken(opname)
    assert een == twee == ["KeyError", "tests.test_foutmelding", "stuk"]


def test_keten_van_typen_noemt_gevolg_en_oorzaak(opname):
    def met_oorzaak():
        try:
            raise KeyError("binnen")
        except KeyError as exc:
            raise RuntimeError("buiten") from exc

    errors.log_interne_fout(_vang(met_oorzaak), "verwerking")
    (melding,) = opname.meldingen
    assert melding["tags"]["keten"] == "RuntimeError<KeyError"
    assert melding["contexts"]["fout"]["keten"] == "RuntimeError<KeyError"
    assert melding["fingerprint"][0] == "RuntimeError"


# ── kanaries: geen gegevens in wat weggaat ──


def test_geen_kanarie_in_wat_weggaat(opname, monkeypatch):
    monkeypatch.setenv("MERK_VARIABELE", KANARIE_OMGEVING)
    # Opnieuw starten, zodat de omgeving wordt bepaald met de variabele erbij.
    foutmelding.stop_foutmelding(timeout=0)
    assert foutmelding.start_foutmelding(dsn=NEP_DSN, omgeving="test", transport=opname) is True

    fouttekst = f"{KANARIE_VRAAG} {KANARIE_EMAIL} {KANARIE_IP} {KANARIE_PAD}/{KANARIE_BESTAND} {KANARIE_CEL}"
    # In de fouttekst en de waar-tekst.
    for waar in (f"verwerking {KANARIE_VRAAG}", KANARIE_EMAIL, f"kernzin {KANARIE_IP}", KANARIE_PAD, KANARIE_CEL):
        errors.log_interne_fout(_vang(lambda: _fout_met_tekst(fouttekst)), waar)
    # Velden van de aanroeper die niet in de vorm passen, of onbekend zijn.
    foutmelding.meld_uitzondering(
        _vang(lambda: _fout_met_tekst(fouttekst)),
        methode=KANARIE_CEL,
        tool=KANARIE_EMAIL,
        model=KANARIE_VRAAG,
        route=f"{KANARIE_PAD}/{KANARIE_BESTAND} x",
        status=KANARIE_IP,
        gebruiker=KANARIE_EMAIL,
        vraag=KANARIE_VRAAG,
    )
    # In de route-padwaarde en de toolargumenten.
    client = LokaleTestClient(_route_app())
    assert client.get(f"/api/test-foutmelding/{KANARIE_CEL}-{KANARIE_IP}").status_code == 500
    _toolfout(monkeypatch, f"SELECT * WHERE naam = '{KANARIE_EMAIL}' -- {KANARIE_VRAAG}")
    # Een logregel met de kanaries als argument.
    logger.error("Stap mislukt voor %s", KANARIE_EMAIL)

    assert len(opname.meldingen) == 9
    ruw = opname.ruw()
    gelekt = [k for k in KANARIES if k in ruw]
    assert gelekt == [], f"gelekt: {gelekt}"
    waar = {m["tags"].get("waar") for m in opname.meldingen if "waar" in m.get("tags", {})}
    assert waar <= foutmelding._WAAR_LABELS
    assert {m["tags"]["methode"] for m in opname.meldingen if "methode" in m.get("tags", {})} == {"overig", "GET"}


def test_een_veld_buiten_de_lijst_laat_de_filter_weg(opname):
    event = {
        "level": "error",
        "tags": {"vraag": KANARIE_VRAAG, "route": f"/api/x/{KANARIE_CEL}", "run": KANARIE_CEL},
        "contexts": {"gesprek": {"inhoud": KANARIE_VRAAG}, "omgeving": {"cpu": KANARIE_CEL, "eigen": KANARIE_CEL}},
        "extra": {"invoer": KANARIE_EMAIL},
        "breadcrumbs": {"values": [{"message": KANARIE_VRAAG}]},
        "user": {"email": KANARIE_EMAIL, "ip_address": KANARIE_IP},
        "fingerprint": [KANARIE_VRAAG],
    }
    hint = {foutmelding._HINT: {"gebruiker": KANARIE_EMAIL, "omgeving": KANARIE_OMGEVING, "run": KANARIE_CEL}}

    nieuw = foutmelding._alleen_toegestaan(event, hint)

    assert set(nieuw) <= {*foutmelding._TOPVELDEN, "tags", "contexts"}
    assert "vraag" not in nieuw["tags"] and "route" not in nieuw["tags"]
    assert nieuw["tags"]["run"] != KANARIE_CEL
    assert "gesprek" not in nieuw["contexts"] and "eigen" not in nieuw["contexts"]["omgeving"]
    tekst = json.dumps(nieuw)
    assert [k for k in KANARIES if k in tekst] == []


# ── zonder DSN of lokaal: niets bepaald, niets geïmporteerd ──


@pytest.mark.parametrize(("dsn", "omgeving"), [(None, "test"), ("", "test"), (NEP_DSN, "local")])
def test_zonder_melden_wordt_de_omgeving_niet_bepaald(monkeypatch, caplog, dsn, omgeving):
    monkeypatch.setattr(Config, "GLITCHTIP_DSN", dsn)
    monkeypatch.setattr(Config, "APP_ENV", omgeving)
    for naam in ("_omgeving", "_cpu", "_geheugen", "_bibliotheken", "_installatie"):
        monkeypatch.setattr(foutmelding, naam, lambda *a, _n=naam: pytest.fail(f"{_n} aangeroepen"))
    # Een import van de SDK zou nu een ImportError geven, en daarmee de waarschuwing "niet gestart".
    for naam in [n for n in sys.modules if n == "sentry_sdk" or n.startswith("sentry_sdk.")]:
        monkeypatch.setitem(sys.modules, naam, None)

    with caplog.at_level(logging.DEBUG, logger="core.foutmelding"):
        assert foutmelding.start_foutmelding() is False
        with foutmelding.beurt("mock/default"):
            foutmelding.modelaanroep("mock/default", 1.0, 10)
            assert foutmelding._VERLOOP.get() is None
            errors.log_interne_fout(_vang(lambda: 1 / 0), "verwerking", route="/api/x", methode="GET", status=500)
            foutmelding.meld_uitzondering(_vang(lambda: 1 / 0), tool="query_data")
    assert "niet gestart" not in caplog.text and "mislukt" not in caplog.text
    assert foutmelding._statisch == {}


# ── de waar-labels volgen de code ──


def _labels(knoop: ast.expr) -> list[str | None]:
    """De mogelijke `waar`-teksten van een argument: een vaste tekst, het vaste begin van een f-string (None als die
    met een waarde begint), of beide takken van een `a if x else b`."""
    if isinstance(knoop, ast.Constant) and isinstance(knoop.value, str):
        return [knoop.value]
    if isinstance(knoop, ast.JoinedStr):
        eerste = knoop.values[0] if knoop.values else None
        return [eerste.value if isinstance(eerste, ast.Constant) and isinstance(eerste.value, str) else None]
    if isinstance(knoop, ast.IfExp):
        return [*_labels(knoop.body), *_labels(knoop.orelse)]
    raise AssertionError(f"waar is geen vaste tekst op regel {knoop.lineno}: gebruik een label uit _WAAR")


def test_elk_waar_label_in_de_code_staat_in_de_lijst():
    wortel = Path(__file__).resolve().parent.parent
    overgeslagen = {".venv", "node_modules", "tests", "packages", "frontend", ".git"}
    gevonden = 0
    for pad in wortel.rglob("*.py"):
        if overgeslagen & set(pad.relative_to(wortel).parts):
            continue
        for knoop in ast.walk(ast.parse(pad.read_text(encoding="utf-8"))):
            if not (isinstance(knoop, ast.Call) and getattr(knoop.func, "id", None) == "log_interne_fout"):
                continue
            if len(knoop.args) < 2:
                continue
            for label in _labels(knoop.args[1]):
                gevonden += 1
                if label is None:  # "{request.method} {route}": een route, het sjabloon staat in de tag
                    continue
                if isinstance(knoop.args[1], ast.JoinedStr) or label.endswith((" ", " (")):
                    assert label.split(" ")[0] in foutmelding._WAAR_MET_DETAIL, f"{pad.name}: {label!r}"
                else:
                    assert foutmelding.waar_label(label) == label, f"{pad.name}: {label!r} staat niet in _WAAR"
    assert gevonden >= 25


@pytest.mark.parametrize(
    ("waar", "label"),
    [
        ("citaties", "citaties"),
        ("toolloop, deels bewaard", "toolloop, deels bewaard"),
        ("verwerking (chat)", "verwerking"),
        ("kernzin aantal", "kernzin"),
        ("model/API (sleutel ontbreekt of is ongeldig)", "model/API"),
        ("POST /api/conversations/{conversation_id}", "route"),
        ("FOO /api/x", "overig"),
        ("verwerkingjan@example.org", "overig"),
        ("", "overig"),
    ],
)
def test_waar_label(waar, label):
    assert foutmelding.waar_label(waar) == label
