"""De CSV-knop bij de tabel van een controlestap werkt: meteen, na heropenen en na een herstart (#1275).

"Andere definities" (#1256) rekent na het antwoord een get_maat-stap uit code, zoals CBS 85354NED zonder extranei. Die
stap meldt een `export_key`, dus de frontend zet er "Download data als CSV" onder. De export geeft alleen een key vrij
waar de gebruiker een recept van heeft (#13); de stap van code kreeg er geen, dus de knop gaf meteen een 404. Nu krijgt
de tabel een recept van deze gebruiker, gemarkeerd als controle: geen data van het gesprek (`data_keys`), wel een CSV.

De keten hier: controlestap -> tool_end-event -> `exportKey` in het opgeslagen gesprek -> GET /api/data/csv.
store.clear() plus recepten.wis() is de herstart, zoals in tests/test_herlaad.py.
"""

import asyncio
import importlib
import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from agent import recepten
from agent.loop import LoopResult
from tests.cbs_feed import maak_feed
from tests.lokaal import LokaleTestClient
from tools import cbs_standaard, store
from tools.maten import MBO_STUDENTEN_LANDELIJK, get_maat
from tools.schemas import TOOL_GET_MAAT

_INCL, _EXCL = "A025290", "A041867"
_VAST = {"Geslacht": "T001038", "Niveau": "T001336", "Herkomstland": "T001040", "GeboortelandOuders": "T001638"}
_VRAAG = "Hoeveel mbo-studenten waren er landelijk in 2024/25?"
_DEFS = {
    **{dimensie: {"type": "Dimension", "title": dimensie} for dimensie in (*_VAST, "Leerweg")},
    "Perioden": {"type": "TimeDimension", "title": "Perioden"},
    "MboStudenten_1": {"type": "Topic", "title": "Mbo-studenten", "unit": "aantal"},
}
_LABELS = {
    "Leerweg": [
        {"Key": _INCL, "Title": "Totaal mbo (incl. extranei)"},
        {"Key": _EXCL, "Title": "Totaal mbo (excl. extranei)"},
    ],
    "Perioden": [{"Key": "2024SJ00", "Title": "2024/'25", "Status": "Definitief"}],
}
# De live waarden van 29-10-2026 (CBS 85354NED; tests/test_andere_definities.py).
_WAARDEN = {_INCL: 475460, _EXCL: 465820}
_RIJEN = [
    {**_VAST, "Leerweg": leerweg, "Perioden": "2024SJ00", "MboStudenten_1": waarde}
    for leerweg, waarde in _WAARDEN.items()
]


@pytest.fixture
def bron():
    """CBS 85354NED in het klein, zonder kruiscontrole: alleen de andere definitie is een controlestap."""
    store.clear()
    recepten.wis()
    with (
        patch("tools.cbs.definitions", return_value=_DEFS),
        patch("tools.cbs.get", side_effect=lambda dataset_id, endpoint, **_: _LABELS.get(endpoint, [])),
        patch("tools.cbs.data", side_effect=maak_feed(_RIJEN)),
        patch("tools.bronparen.paren", return_value=()),
    ):
        yield
    store.clear()
    recepten.wis()


@pytest.fixture
def client(tmp_path, monkeypatch):
    """De app met inloggen aan en een eigen database, zonder modules te herladen."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    from core import auth
    from persistence import db

    db.init_db()
    monkeypatch.setattr(auth, "AUTH_ENABLED", True)
    import server

    return LokaleTestClient(server.app)


def _als(username: str) -> dict:
    from core import auth

    return {"Authorization": f"Bearer {auth.make_token(username)}"}


def _csv(client: TestClient, key: str, username: str = "alice"):
    return client.get("/api/data/csv", params={"key": key}, headers=_als(username))


def _beurt(username: str = "alice") -> tuple[str, list[dict], dict]:
    """Een beurt waarin het model get_maat deed; daarna draaien de controlestappen van code echt."""
    with cbs_standaard.gesprek([_VRAAG]):
        hoofd = get_maat(MBO_STUDENTEN_LANDELIJK, schooljaren=["2024/25"])
    run_module = importlib.import_module("agent.run")
    resultaat = LoopResult(
        text="In 2024/25 waren er 475.460 mbo-studenten.",
        steps=[(TOOL_GET_MAAT, hoofd)],
        tool_calls=[{"name": TOOL_GET_MAAT, "arguments": {"maat": MBO_STUDENTEN_LANDELIJK}}],
    )
    events: list[dict] = []

    async def nep_loop(history, **kwargs):
        return resultaat

    async def emit(ev):
        events.append(ev)

    session: dict = {"username": username}
    with (
        patch.object(run_module, "tool_loop", nep_loop),
        patch.object(run_module, "vo_schoolvraag", lambda *a, **k: None),
        patch.object(run_module, "po_vraag", lambda *a, **k: None),
        patch.object(run_module, "_vervolgvragen", lambda *a, **k: asyncio.sleep(0, [])),
    ):
        asyncio.run(run_module.run([{"role": "user", "content": _VRAAG}], session=session, emit=emit))
    return json.loads(hoofd)["data_key"], events, session


def _controletabel(events: list[dict]) -> str:
    """De `export_key` van de controlestap, zoals toolSteps.js hem als `exportKey` onder het antwoord zet."""
    (key,) = [e["export_key"] for e in events if e["type"] == "tool_end" and e.get("export_key")]
    return key


def _bewaar_gesprek(client: TestClient, events: list[dict], username: str = "alice", conv_id: str = "c1") -> None:
    """Wat de frontend opslaat: de stappen met hun exportKey en dataKey (toolSteps.js), via PUT /api/conversations."""
    tools = [
        {"name": e["name"], "exportKey": e.get("export_key"), "dataKey": e.get("data_key")}
        for e in events
        if e["type"] == "tool_end"
    ]
    body = {
        "title": "Mbo-studenten",
        "timestamp": 1,
        "messages": [
            {"role": "user", "content": _VRAAG},
            {"role": "assistant", "content": "In 2024/25 waren er 475.460 mbo-studenten.", "tools": tools},
        ],
    }
    assert client.put(f"/api/conversations/{conv_id}", json=body, headers=_als(username)).status_code == 200


def _rijen(csv: str) -> list[str]:
    return [regel for regel in csv.lstrip("\ufeff").splitlines() if regel and not regel.startswith("#")]


def test_de_csv_van_de_controlestap_werkt_meteen_na_heropenen_en_na_een_herstart(client, bron, zonder_scopekaart):
    hoofdkey, events, session = _beurt()
    key = _controletabel(events)
    assert key != hoofdkey, "de tabel van de andere definitie, niet die van het hoofdgetal"

    meteen = _csv(client, key)
    assert meteen.status_code == 200, meteen.text
    assert meteen.headers["content-type"].startswith("text/csv")
    assert "X-Data-Herladen" not in meteen.headers, "net zelf gemaakt: niet herladen"
    regels = _rijen(meteen.text)
    assert len(regels) >= 2 and ";" in regels[0], "een kop en minstens één rij"
    # De andere definitie, zonder extranei: haar getal en haar label, niet die van het hoofdgetal.
    assert any("465820" in r and "excl. extranei" in r for r in regels[1:]), regels
    assert not any("475460" in r for r in regels[1:])
    # Dezelfde kop als elke andere CSV in het huidige formaat (#1257, #1279): bron en dataset, inhoudshash.
    kop = [r for r in meteen.text.lstrip("\ufeff").splitlines() if r.startswith("#")]
    assert any("85354NED" in r for r in kop) and any("inhoudshash" in r for r in kop), kop

    _bewaar_gesprek(client, events)
    # Heropenen: de tabel is geen data van het gesprek, maar haar CSV werkt nog.
    assert key not in recepten.keys_van_gesprek("alice", "c1")
    assert key not in session.get("data_keys", [])
    assert _csv(client, key).status_code == 200

    store.clear()
    recepten.wis()
    na_herstart = _csv(client, key)
    assert na_herstart.status_code == 200, na_herstart.text
    assert _rijen(na_herstart.text) == regels


def test_een_vreemde_of_verzonnen_key_geeft_nog_steeds_404(client, bron, zonder_scopekaart):
    _, events, _ = _beurt()
    key = _controletabel(events)
    _bewaar_gesprek(client, events)

    assert _csv(client, key, username="bob").status_code == 404
    assert _csv(client, "cbs:85354NED:verzonnen", username="alice").status_code == 404
    assert _csv(client, key).status_code == 200


def test_een_key_die_het_model_later_zelf_maakt_wordt_weer_data_van_het_gesprek():
    """Eerst een controlestap, daarna het model met dezelfde selectie: dan rust het gesprek er wel op."""
    recepten.wis()
    recept = {"afgeleid_van": "cbs:85354NED", "tool": TOOL_GET_MAAT, "args": {"maat": "x"}, "stap": "s"}
    recepten.onthoud_controlestap("alice", "cbs:85354NED:x", recept)
    gemarkeerd = recepten.voor("alice", "cbs:85354NED:x")
    assert gemarkeerd is not None and gemarkeerd[recepten.CONTROLESTAP] is True

    recepten.onthoud("alice", "cbs:85354NED:x", recept)
    assert recepten.voor("alice", "cbs:85354NED:x") == recept
    # Andersom niet: een controlestap maakt data van het model niet tot controle.
    recepten.onthoud_controlestap("alice", "cbs:85354NED:x", recept)
    assert recepten.voor("alice", "cbs:85354NED:x") == recept
    recepten.wis()
