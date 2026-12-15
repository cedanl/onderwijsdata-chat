"""Foutmeldingen van een installatie buiten SDP naar de CEDA-GlitchTip (#1706, docs/foutmeldingen-buiten-sdp.md).

Deze tests pinnen wat de verkenning vastlegt tegen het huidige gedrag van `core/foutmelding.py`: wat er meegaat en wat
nooit, `release` en `environment` per installatie, per installatie aan of uit, en dat alleen uitzonderingen en
ERROR-regels een melding worden. Geen test gaat naar buiten: een nep-DSN op `glitchtip.invalid` met een transport dat
de enveloppen bewaart. De kleine helpers staan hier zelf (een kopie van tests/test_foutmelding.py), zodat deze file
niet breekt als die tests worden herschikt.
"""

import json
import logging
from typing import Any

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from config import Config
from core import errors, foutmelding
from core.appversie import app_versie

NEP_DSN = "https://public@glitchtip.invalid/1"
logger = logging.getLogger(__name__)

# Kanaries: wat nooit in een envelop mag staan, ook niet bij een installatie buiten SDP.
KANARIE_VRAAG = "MERKVRAAGTEKST hoeveel studenten volgen bouwkunde in Delft"
KANARIE_EMAIL = "merk.buiten@example.org"
KANARIE_IP = "203.0.113.88"
KANARIE_GEBRUIKER_ID = "MERKGEBRUIKERID-7731"
KANARIE_SQL = "SELECT MERKSQL FROM merktabel WHERE naam = 'x'"
KANARIE_CEL = "MERKCEL-31337"
KANARIE_GEBRUIKER = "merkgebruikerbuiten"
KANARIE_PAD = f"/home/{KANARIE_GEBRUIKER}/onderwijsdata-chat/data"
KANARIES = (
    KANARIE_VRAAG,
    KANARIE_EMAIL,
    KANARIE_IP,
    KANARIE_GEBRUIKER_ID,
    "MERKSQL",
    KANARIE_CEL,
    KANARIE_GEBRUIKER,
)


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


def _fout_met_alles() -> None:
    """Een fout waarvan de tekst en de lokale variabelen alle kanaries dragen."""
    vraag, sql, rij = KANARIE_VRAAG, KANARIE_SQL, {"naam": KANARIE_CEL, "email": KANARIE_EMAIL}
    raise ValueError(f"{vraag} {sql} {rij['naam']} {rij['email']} {KANARIE_IP} {KANARIE_PAD}")


def _fout_uit_een_thuismap() -> Exception:
    # Code die in /home/<gebruiker>/... staat, zoals een installatie op een eigen laptop: pad en naam mogen niet mee.
    code = compile("def stap(geheim):\n    raise OSError('stuk')\n", f"{KANARIE_PAD}/stap.py", "exec")
    ruimte: dict[str, Any] = {"__name__": "stap"}
    exec(code, ruimte)
    return _vang(lambda: ruimte["stap"](KANARIE_GEBRUIKER))


def _gebruiker_op_de_scope() -> None:
    """Wat een integratie of eigen code op de scope zou zetten: de gebruiker, zijn IP en de vraag."""
    sentry_sdk.set_user({"id": KANARIE_GEBRUIKER_ID, "email": KANARIE_EMAIL, "ip_address": KANARIE_IP})
    sentry_sdk.set_tag("vraag", KANARIE_VRAAG)
    sentry_sdk.set_context("rij", {"cel": KANARIE_CEL, "sql": KANARIE_SQL})


def _uitzondering() -> None:
    _gebruiker_op_de_scope()
    errors.log_interne_fout(_vang(_fout_met_alles), f"verwerking {KANARIE_VRAAG}")
    foutmelding.meld_uitzondering(_vang(_fout_met_alles), vraag=KANARIE_VRAAG, gebruiker=KANARIE_GEBRUIKER_ID)
    foutmelding.meld_uitzondering(_fout_uit_een_thuismap())


def _logregel() -> None:
    _gebruiker_op_de_scope()
    logger.error("Stap mislukt voor %s met %s", KANARIE_GEBRUIKER_ID, KANARIE_SQL, extra={"vraag": KANARIE_VRAAG})
    try:
        _fout_met_alles()
    except ValueError:
        logger.exception("Beurt mislukt: %s (%s)", KANARIE_VRAAG, KANARIE_IP)


def _toolfout() -> None:
    """Een echte aanroep via tools.dispatch van een tool die stukgaat, met argumenten vol kanaries."""
    import tools

    _gebruiker_op_de_scope()

    def stuk(data_key: str, sql: str = "") -> str:
        raise ValueError(f"kan {sql} niet uitvoeren op {data_key} ({KANARIE_PAD})")

    tools._HANDLERS["query_data"], oud = stuk, tools._HANDLERS["query_data"]
    try:
        tekst, _ = tools.dispatch("query_data", {"data_key": f"{KANARIE_CEL}:{KANARIE_EMAIL}", "sql": KANARIE_SQL})
    finally:
        tools._HANDLERS["query_data"] = oud
    assert tekst.startswith("Fout (toolfout): query_data faalde (ValueError)")


# ── (a) de kanaries komen niet in de envelop: uitzondering, logregel, toolfout ──


@pytest.mark.parametrize("geval", [_uitzondering, _logregel, _toolfout], ids=["uitzondering", "logregel", "toolfout"])
def test_geen_kanarie_in_de_envelop(opname, geval):
    geval()

    assert opname.meldingen, "geen melding"
    ruw = opname.ruw()
    gelekt = [k for k in KANARIES if k in ruw]
    assert gelekt == [], f"gelekt: {gelekt}"
    assert "/home/" not in ruw
    for melding in opname.meldingen:
        assert "user" not in melding and "request" not in melding and "extra" not in melding


# ── 8: de huidige stand van G1 (vraagtekst en tool-skelet bestaan nog niet) ──


def test_huidige_stand_geen_vraagtekst_en_geen_veldnamen(opname):
    """Het bewuste startpunt van de verkenning: G1 staat een gemaskeerde vraagtekst (via een strikt naamfilter) en een
    tool-skelet (toolnamen, veldnamen, fouttype) toe, maar core/foutmelding.py stuurt nu alleen de toolnaam en het
    fouttype mee. Bouwt een vervolgjob het naamfilter of het skelet, dan verandert deze test mee."""
    with foutmelding.beurt(model="mock/default"):
        _toolfout()

    (melding,) = opname.meldingen
    # Wel: de naam van de tool en het fouttype.
    assert melding["tags"]["tool"] == "query_data"
    assert melding["tags"]["keten"] == "ValueError"
    # Niet: de vraag (ook niet gemaskeerd), en geen veldnamen van de toolargumenten.
    assert KANARIE_VRAAG not in opname.ruw()
    zonder_frames = json.dumps({k: v for k, v in melding.items() if k != "exception"})
    for veldnaam in ("data_key", '"sql"', "argumenten", "vraag"):
        assert veldnaam not in zonder_frames, veldnaam


# ── (b) release en environment per installatie ──


@pytest.mark.parametrize("app_version", ["3.1.4", None])
@pytest.mark.parametrize("omgeving", ["development", "playground", "staging-otc", "production-otc"])
def test_release_en_environment_per_installatie(monkeypatch, app_version, omgeving):
    monkeypatch.setattr(Config, "APP_VERSION", app_version)
    transport = Opname()
    assert foutmelding.start_foutmelding(dsn=NEP_DSN, omgeving=omgeving, transport=transport) is True

    foutmelding.meld_uitzondering(_vang(_fout_met_alles))

    (melding,) = transport.meldingen
    # Naamgeving `<product>@<versie>`; de versie na de `@` is gelijk aan /version.
    assert melding["release"] == "onderwijsdata-chat@" + app_versie(app_version)
    assert melding["environment"] == omgeving
    if app_version is None:
        # Zonder APP_VERSION: het ontwikkellabel, nooit gelijk aan een release.
        assert "+dev" in melding["release"]
    else:
        assert melding["release"] == f"onderwijsdata-chat@{app_version}"
    assert melding["tags"]["installatie"] in {"kubernetes", "docker", "podman", "geen-container"}


# ── (c) per installatie uit: zonder DSN of met APP_ENV=local start er niets ──


@pytest.mark.parametrize(
    ("dsn", "omgeving"), [(None, "production-otc"), ("", "playground"), ("   ", "test"), (NEP_DSN, "local")]
)
def test_zonder_dsn_of_lokaal_start_er_niets(monkeypatch, dsn, omgeving):
    monkeypatch.setattr(Config, "GLITCHTIP_DSN", dsn)
    monkeypatch.setattr(Config, "APP_ENV", omgeving)
    monkeypatch.setattr(sentry_sdk, "init", lambda *a, **k: pytest.fail("sentry_sdk.init aangeroepen"))

    assert foutmelding.start_foutmelding() is False
    foutmelding.meld_uitzondering(_vang(_fout_met_alles))
    logger.error("Stap mislukt")
    assert not sentry_sdk.get_client().is_active()


# ── (d) alleen uitzonderingen en ERROR-regels, geen info- of warning-logs ──


@pytest.mark.parametrize("niveau", [logging.DEBUG, logging.INFO, logging.WARNING])
def test_een_logregel_onder_error_geeft_geen_melding(opname, niveau):
    logger.log(niveau, "Een gewone regel met %s", KANARIE_VRAAG)
    logging.getLogger("uvicorn.error").log(niveau, "Een regel van een pakket")
    assert opname.meldingen == []


def test_een_error_regel_geeft_alleen_het_sjabloon(opname):
    logger.error("Stap mislukt voor %s", KANARIE_EMAIL)
    (melding,) = opname.meldingen
    assert melding["logentry"] == {"message": "Stap mislukt voor %s"}


# ── (e) een veld buiten de allowlist laat de filter weg ──


def test_een_veld_buiten_de_allowlist_gaat_niet_mee(opname):
    event = {
        "level": "error",
        "tags": {"installatie_naam": "hogeschool-x", "vraagtekst": KANARIE_VRAAG, "velden": "naam,email"},
        "contexts": {
            "toolskelet": {"tool": "query_data", "velden": ["sql"]},
            "gebruiker": {"id": KANARIE_GEBRUIKER_ID},
        },
        "user": {"id": KANARIE_GEBRUIKER_ID, "ip_address": KANARIE_IP},
        "request": {"url": f"https://x/?q={KANARIE_VRAAG}", "data": KANARIE_SQL},
        "extra": {"rij": KANARIE_CEL},
    }
    hint = {foutmelding._HINT: {"installatie_naam": "hogeschool-x", "vraag": KANARIE_VRAAG, "velden": ["sql"]}}

    nieuw = foutmelding._alleen_toegestaan(event, hint)

    assert set(nieuw) <= {*foutmelding._TOPVELDEN, "tags", "contexts"}
    assert not {"installatie_naam", "vraagtekst", "velden"} & set(nieuw.get("tags", {}))
    assert not {"toolskelet", "gebruiker"} & set(nieuw.get("contexts", {}))
    tekst = json.dumps(nieuw)
    assert "hogeschool-x" not in tekst
    assert [k for k in KANARIES if k in tekst] == []


def test_bij_twijfel_niets(opname, monkeypatch):
    """Gaat de filter mis, dan gaat de melding niet weg."""

    def stuk(*_a, **_k):
        raise RuntimeError("filter stuk")

    monkeypatch.setattr(foutmelding, "_nieuwe_melding", stuk)
    foutmelding.meld_uitzondering(_vang(_fout_met_alles))
    assert opname.meldingen == []
