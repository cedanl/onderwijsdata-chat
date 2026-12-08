"""Een data-key overleeft een herstart: zijn recept staat in de database, de data komt terug uit de bron (#472).

De store leeft in het geheugen. store.clear() plus recepten.wis() is hier de herstart: weg
is alles wat het proces wist, over blijft wat de database bewaarde.
"""

import asyncio
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import date
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pandas as pd
import pytest

from agent import recepten
from agent.datasetcontext import herstel_data
from agent.session_data import herstel_data_keys, record_data_key
from routes import chat
from tests.lokaal import LokaleTestClient
from tools import bronretry, herlaad, store
from tools.analysis import run_analysis
from tools.catalog import bron_titel
from tools.cbs import get_cbs_data
from tools.duo import get_duo_data
from tools.query import query_data
from tools.rio import get_rio_data
from tools.schemas import TOOL_GET_CBS_DATA, TOOL_GET_DUO_DATA, TOOL_GET_RIO_DATA, TOOL_QUERY_DATA, TOOL_RUN_ANALYSIS

pytestmark = pytest.mark.usefixtures("zonder_scopegrens")

_CBS_DEFS = {
    "Onderwijssoort": {"type": "Dimension"},
    "Perioden": {"type": "TimeDimension"},
    "Ingeschrevenen_1": {"type": "Topic"},
}
_CBS_ROWS = [
    {"Onderwijssoort": "A025294", "Perioden": "2024SJ00", "Ingeschrevenen_1": 378490},
    {"Onderwijssoort": "A025294", "Perioden": "2025SJ00", "Ingeschrevenen_1": 367960},
]
_DUO_DF = pd.DataFrame(
    {"STUDIEJAAR": [2024, 2024, 2025], "OPLEIDINGSVORM": ["VT", "DT", "VT"], "AANTAL": [27135, -1, 26370]}
)
_RIO_ROWS = [{"code": "30TX", "naam": "Aeres"}, {"code": "25DW", "naam": "HU"}]


def _cbs_get(dataset_id, endpoint, **params):
    if endpoint == "TableInfos":
        return [{"Description": "De cijfers zijn afgerond op tientallen.", "Modified": "2026-04-14T02:00:00"}]
    return []


@contextmanager
def _bronnen(cbs_data=None):
    """Alle drie de bronnen, nagebootst; `cbs_data` vervangt de CBS-aanroep (een fout, een teller)."""
    with (
        patch("tools.cbs.data", cbs_data or MagicMock(return_value=_CBS_ROWS)),
        patch("tools.cbs.definitions", return_value=_CBS_DEFS),
        patch("tools.cbs.get", side_effect=_cbs_get),
        patch("tools.duo._duo.load", side_effect=lambda *_: _DUO_DF.copy()),
        patch("tools.duo_meta.teldefinitie", return_value="natuurlijke personen"),
        patch("tools.rio.fetch", return_value=_RIO_ROWS),
    ):
        yield


_LADERS = {TOOL_GET_CBS_DATA: get_cbs_data, TOOL_GET_DUO_DATA: get_duo_data, TOOL_GET_RIO_DATA: get_rio_data}
_ROOTS = {
    "cbs": (TOOL_GET_CBS_DATA, {"dataset_id": "85423NED"}),
    "duo": (TOOL_GET_DUO_DATA, {"dataset_id": "p01hoinges", "resource": 0}),
    "rio": (TOOL_GET_RIO_DATA, {"resource": "erkenningen"}),
}


def _stap(session: dict, name: str, args: dict, result: str | None = None) -> str:
    """Eén toolstap zoals de chat hem doet: de tool, en daarna record_data_key met de aanroep."""
    if result is None:
        result = query_data(**args) if name == TOOL_QUERY_DATA else _LADERS[name](**args)
    record_data_key(session, result, {"name": name, "arguments": args})
    return json.loads(result)["data_key"]


def _analyse(**args) -> str:
    uitkomst = run_analysis(**args)
    assert isinstance(uitkomst, str), "een tabel, geen figuur"
    return uitkomst


def _opslaan(username: str, conv_id: str, *keys: str) -> None:
    """Wat PUT /api/conversations doet: het gesprek met zijn exporteerbare tabellen."""
    recepten.bewaar(username, conv_id, [{"role": "assistant", "tools": [{"exportKey": k} for k in keys]}])


def _herstart() -> None:
    store.clear()
    recepten.wis()


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    from persistence import db

    db.init_db()
    return db


@pytest.fixture
def client(database, monkeypatch):
    """De app met inloggen aan, zonder modules te herladen: niets blijft achter voor de volgende test."""
    from core import auth

    monkeypatch.setattr(auth, "AUTH_ENABLED", True)
    import server

    return LokaleTestClient(server.app)


def _als(username: str) -> dict:
    from core import auth

    return {"Authorization": f"Bearer {auth.make_token(username)}"}


def _csv(client, key: str, username: str = "alice"):
    return client.get("/api/data/csv", params={"key": key}, headers=_als(username))


# Een interne key zoals `duo:p01hoinges:0:analyse:1` (#1063): bron, dataset en een volgnummer.
_KEY = re.compile(r"\w+:[\w.-]+:\d")

_NOTITIE = "# let op: opnieuw opgehaald op "


def _zonder_notitie(csv: str) -> str:
    """De CSV zonder BOM en zonder de regel die zegt dat de data opnieuw is opgehaald."""
    return "".join(r for r in csv.lstrip("\ufeff").splitlines(keepends=True) if not r.startswith(_NOTITIE))


# ── Root-keys per bron ──────────────────────────────────────────────────────


@pytest.mark.parametrize("bron", ["cbs", "duo", "rio"])
def test_root_key_geeft_na_een_herstart_dezelfde_csv(client, bron):
    session = {"username": "alice"}
    with _bronnen():
        key = _stap(session, *_ROOTS[bron])
        _opslaan("alice", "c1", key)
        eerst = _csv(client, key)
        _herstart()
        daarna = _csv(client, key)

    assert eerst.status_code == 200 and daarna.status_code == 200
    assert _zonder_notitie(daarna.text) == _zonder_notitie(eerst.text)
    assert "X-Data-Herladen" not in eerst.headers and _NOTITIE not in eerst.text
    assert "de bron kan intussen zijn gewijzigd" in daarna.headers["X-Data-Herladen"]
    # De CSV zelf zegt het ook, bovenaan: wie het bestand opent, ziet het.
    assert daarna.text.lstrip("\ufeff").startswith(_NOTITIE)


@pytest.mark.parametrize("bron", ["cbs", "duo", "rio"])
def test_herladen_meta_is_gelijk_aan_het_origineel(database, bron):
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS[bron])
        origineel = store.meta(key)
        cellen = store.get(key).isna().sum().sum()
        _opslaan("alice", "c1", key)
        _herstart()
        uitkomst = recepten.terughalen("alice", key)

    assert uitkomst is not None and uitkomst.gelukt and uitkomst.herladen
    nieuw = store.meta(key)
    assert nieuw is not None and origineel is not None
    assert nieuw == origineel
    assert (nieuw.volledig, nieuw.schooljaren, nieuw.laad, nieuw.afronding) == (
        origineel.volledig,
        origineel.schooljaren,
        origineel.laad,
        origineel.afronding,
    )
    # Sentinelmaskering in store.put: -1 is weer leeg, zoals de eerste keer.
    assert store.get(key).isna().sum().sum() == cellen


def test_cbs_afronding_en_laatste_update_komen_mee(client):
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS["cbs"])
        _opslaan("alice", "c1", key)
        _herstart()
        resp = _csv(client, key)

    known = store.meta(key)
    assert known is not None and known.afronding == 10
    assert "afronding: " in resp.text
    assert "CBS-tabel laatst bijgewerkt op 2026-04-14" in resp.headers["X-Data-Herladen"]


# ── Afgeleide keys ──────────────────────────────────────────────────────────


def test_een_selectie_met_query_data_komt_terug_na_haar_bron(client):
    session = {"username": "alice"}
    with _bronnen():
        bron = _stap(session, *_ROOTS["duo"])
        selectie = _stap(session, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"STUDIEJAAR": 2025}})
        _opslaan("alice", "c1", selectie)
        eerst = _csv(client, selectie)
        _herstart()
        daarna = _csv(client, selectie)

    assert selectie != bron
    assert daarna.status_code == 200
    assert _zonder_notitie(daarna.text) == _zonder_notitie(eerst.text)
    assert store.get(bron) is not None, "de bron komt eerst terug"
    assert "X-Data-Herladen" in daarna.headers


def test_twee_tabellen_uit_een_dataset_krijgen_een_eigen_bestandsnaam(client):
    """#1120: "Tabel 1 als CSV" en "Tabel 2 als CSV" onder één antwoord heetten gelijk; de browser maakte er `(1)` van."""
    session = {"username": "alice"}
    with _bronnen():
        bron = _stap(session, *_ROOTS["duo"])
        een = _stap(session, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"STUDIEJAAR": 2024}})
        twee = _stap(session, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"STUDIEJAAR": 2025}})
        _opslaan("alice", "c1", bron, een, twee)
        namen = [_csv(client, key).headers["content-disposition"] for key in (bron, een, twee)]

    assert len(set(namen)) == 3, namen


def test_elke_selectie_op_een_herladen_bron_draagt_de_melding(client):
    """Twee tabellen op één DUO-load: ook de tweede download zegt dat de bron opnieuw is opgehaald."""
    session = {"username": "alice"}
    with _bronnen():
        bron = _stap(session, *_ROOTS["duo"])
        a = _stap(session, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"STUDIEJAAR": 2025}})
        b = _stap(session, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"STUDIEJAAR": 2024}})
        _opslaan("alice", "c1", a, b)
        _herstart()
        eerst_a, dan_b, nog_eens_a = _csv(client, a), _csv(client, b), _csv(client, a)

    for resp in (eerst_a, dan_b, nog_eens_a):
        assert resp.status_code == 200
        assert "de bron kan intussen zijn gewijzigd" in resp.headers["X-Data-Herladen"]
        assert resp.text.lstrip("\ufeff").startswith(_NOTITIE)


def test_een_selectie_op_een_bron_die_een_ander_live_laadde_draagt_de_melding(client):
    """Na de herstart laadt bob de bron live, zonder markering; alice' selectie wordt erop herbouwd."""
    with _bronnen():
        alice = {"username": "alice"}
        bron = _stap(alice, *_ROOTS["duo"])
        b = _stap(alice, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"STUDIEJAAR": 2024}})
        _opslaan("alice", "c1", b)
        _herstart()
        _stap({"username": "bob"}, *_ROOTS["duo"])
        assert store.get(b) is None and herlaad.notitie("alice", bron) is None and herlaad.notitie("bob", bron) is None
        resp = _csv(client, b)

    assert resp.status_code == 200
    assert "de bron kan intussen zijn gewijzigd" in resp.headers["X-Data-Herladen"]
    assert resp.text.lstrip("\ufeff").startswith(_NOTITIE)


def test_een_tabel_die_een_ander_live_opnieuw_maakte_draagt_de_melding(client):
    """Alice' tabel staat er al, maar bob maakte haar ná de herstart: niet de data van haar antwoord."""
    with _bronnen():
        alice = {"username": "alice"}
        bron = _stap(alice, *_ROOTS["duo"])
        b = _stap(alice, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"STUDIEJAAR": 2024}})
        _opslaan("alice", "c1", b)
        _herstart()
        bob = {"username": "bob"}
        _stap(bob, TOOL_QUERY_DATA, {"data_key": _stap(bob, *_ROOTS["duo"]), "filters": {"STUDIEJAAR": 2024}})
        assert store.get(b) is not None and herlaad.notitie("bob", b) is None
        resp = _csv(client, b)

    assert resp.status_code == 200
    assert "de bron kan intussen zijn gewijzigd" in resp.headers["X-Data-Herladen"]
    assert resp.text.lstrip("\ufeff").startswith(_NOTITIE)


def test_een_live_antwoord_op_herladen_data_draagt_geen_melding(client):
    """Bob vraagt live op een bron die alice' recept net terugzette: zijn antwoord rust op precies die data."""
    with _bronnen():
        alice = {"username": "alice"}
        bron = _stap(alice, *_ROOTS["duo"])
        a = _stap(alice, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"STUDIEJAAR": 2025}})
        _opslaan("alice", "c1", a)
        _herstart()
        assert "X-Data-Herladen" in _csv(client, a).headers
        assert herlaad.notitie("alice", bron) is not None, "de bron is herladen"

        bob = {"username": "bob"}
        assert _stap(bob, *_ROOTS["duo"]) == bron, "uit de cache, zonder nieuwe put"
        c = _stap(bob, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"OPLEIDINGSVORM": "VT"}})
        bob_c, bob_bron = _csv(client, c, "bob"), _csv(client, bron, "bob")
        bob["data_keys"] = [bron, c]
        bob_rapport = herstel_data_keys(bob, "bob")
        alice_a, alice_bron = _csv(client, a), _csv(client, bron)

    for resp in (bob_c, bob_bron):
        assert resp.status_code == 200
        assert "X-Data-Herladen" not in resp.headers and _NOTITIE not in resp.text
    assert bob_rapport.notitie is None
    # Voor alice blijft het herladen data, ook de bron die bob intussen live gebruikte.
    for resp in (alice_a, alice_bron):
        assert "de bron kan intussen zijn gewijzigd" in resp.headers["X-Data-Herladen"]


def test_een_nieuwe_laadstap_haalt_de_markering_weg(client):
    """Laadt een vraag de data daarna zelf opnieuw, dan is het weer data van een antwoord."""
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS["rio"])
        _opslaan("alice", "c1", key)
        _herstart()
        assert "X-Data-Herladen" in _csv(client, key).headers
        store.clear()
        _stap({"username": "alice"}, *_ROOTS["rio"])
        resp = _csv(client, key)

    assert resp.status_code == 200
    assert "X-Data-Herladen" not in resp.headers and _NOTITIE not in resp.text


def test_een_eigen_berekening_noemt_de_stap_en_de_titel_niet_de_key(client):
    session = {"username": "alice"}
    with _bronnen():
        bron = _stap(session, *_ROOTS["duo"])
        args = {"code": "result = df.head(2).to_dict(orient='records')", "data_key": bron}
        analyse = _stap(session, TOOL_RUN_ANALYSIS, args, _analyse(**args))
        _opslaan("alice", "c1", analyse)
        _herstart()
        resp = _csv(client, analyse)

    assert resp.status_code == 404
    detail = resp.json()["detail"]
    assert "eigen berekening (run_analysis)" in detail
    assert f"de data van '{bron_titel('p01hoinges')}'" in detail
    assert not _KEY.search(detail), detail  # de key alleen in de log (#1063)
    assert analyse not in detail
    assert detail != "Deze data is niet meer beschikbaar. Stel de vraag opnieuw om haar op te halen."


def test_een_selectie_op_een_eigen_berekening_noemt_die_berekening(client):
    session = {"username": "alice"}
    with _bronnen():
        bron = _stap(session, *_ROOTS["duo"])
        args = {"code": "result = df.to_dict(orient='records')", "data_key": bron}
        analyse = _stap(session, TOOL_RUN_ANALYSIS, args, _analyse(**args))
        selectie = _stap(session, TOOL_QUERY_DATA, {"data_key": analyse, "filters": {"STUDIEJAAR": 2025}})
        _opslaan("alice", "c1", selectie)
        _herstart()
        resp = _csv(client, selectie)

    assert resp.status_code == 404
    assert "eigen berekening (run_analysis)" in resp.json()["detail"]
    assert not _KEY.search(resp.json()["detail"]), resp.json()["detail"]


def test_er_wordt_geen_script_bewaard(client):
    session = {"username": "alice"}
    with _bronnen():
        bron = _stap(session, *_ROOTS["duo"])
        args = {"code": "result = df.head(1).to_dict(orient='records')  # GEHEIM_SCRIPT", "data_key": bron}
        analyse = _stap(session, TOOL_RUN_ANALYSIS, args, _analyse(**args))
        _opslaan("alice", "c1", analyse)

    conn = sqlite3.connect(os.environ["DATABASE_PATH"])
    rijen = conn.execute("SELECT data_key, recipe FROM data_recipes").fetchall()
    conn.close()
    assert {k for k, _ in rijen} == {bron, analyse}
    for _, recept in rijen:
        assert "GEHEIM_SCRIPT" not in recept
        assert "code" not in json.loads(recept)
    assert json.loads(dict(rijen)[analyse]) == {
        "afgeleid_van": bron,
        "stap": "eigen berekening (run_analysis)",
        "herlaadbaar": False,
    }


# ── Grenzen ─────────────────────────────────────────────────────────────────


def test_niemand_haalt_data_terug_via_het_recept_van_een_ander(client):
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS["rio"])
        _opslaan("alice", "c1", key)
        _herstart()
        bob = _csv(client, key, "bob")
        assert store.get(key) is None, "bob zette niets terug"
        alice = _csv(client, key, "alice")

    assert bob.status_code == 404
    assert bob.json()["detail"] == "Deze data is niet meer beschikbaar. Stel de vraag opnieuw om haar op te halen."
    assert alice.status_code == 200


def test_een_bronfout_bij_herladen_noemt_de_bron_en_is_geen_500(client):
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS["cbs"])
        _opslaan("alice", "c1", key)
        _herstart()
    verzoek = httpx.Request("GET", "https://opendata.cbs.nl")
    fout = httpx.HTTPStatusError("503", request=verzoek, response=httpx.Response(503, request=verzoek))
    with _bronnen(cbs_data=MagicMock(side_effect=fout)):
        resp = _csv(client, key)

    assert resp.status_code == 502
    detail = resp.json()["detail"]
    assert "CBS" in detail and f"'{bron_titel('85423NED')}'" in detail
    assert "HTTP 503" in detail
    assert key not in detail  # de titel, niet de interne key (#1053)


@pytest.fixture
def scopegrens_aan():
    """De echte scopepoort van de laadtools terug voor een dataset die de catalogus niet kent (pytestmark zet hem uit
    voor test-ID's), bij een lege inventaris: de echte komt van het netwerk, dat in tests dicht is."""
    from tools import catalog

    def poort(dataset_id):
        return catalog.scope_blokkade(dataset_id) if dataset_id in {"p99bestaatniet", "99999NED"} else None

    with (
        patch.multiple(catalog, _cbs_alles=lambda: [], _cbs=lambda: [], _rio_duo_alles=lambda: [], _rio_duo=lambda: []),
        patch("tools.duo.scope_blokkade", side_effect=poort),
        patch("tools.cbs.scope_blokkade", side_effect=poort),
    ):
        yield


_WEGGEVALLEN = [
    (TOOL_GET_DUO_DATA, {"dataset_id": "p99bestaatniet"}, "duo:p99bestaatniet:0"),
    (TOOL_GET_CBS_DATA, {"dataset_id": "99999NED"}, "cbs:99999NED:0"),
]


@pytest.mark.parametrize(("tool", "args", "key"), _WEGGEVALLEN, ids=["duo", "cbs"])
def test_een_dataset_die_uit_de_catalogus_is_gevallen_is_geen_bronfout(scopegrens_aan, tool, args, key):
    """#1126: de weigering komt van de app (catalogus, scope), niet van de bron: geen "<bron> gaf de data niet"."""
    uitkomst = herlaad.herlaad(key, {"laad": [tool, args]})

    assert not uitkomst.gelukt
    assert not uitkomst.bronfout
    assert uitkomst.melding == "Deze dataset staat niet meer in de catalogus."


@pytest.mark.parametrize(("tool", "args", "key"), _WEGGEVALLEN, ids=["duo", "cbs"])
def test_de_csv_van_een_dataset_buiten_de_catalogus_is_een_404_zonder_bron_erbij(
    client, scopegrens_aan, tool, args, key
):
    recepten.onthoud("alice", key, {"laad": [tool, args]})
    _opslaan("alice", "c1", key)

    resp = _csv(client, key)

    assert resp.status_code == 404
    assert resp.json()["detail"] == (
        "Deze data is niet meer beschikbaar. Deze dataset staat niet meer in de catalogus. "
        "Stel de vraag opnieuw om haar op te halen."
    )


def test_een_dataset_buiten_het_profiel_noemt_het_profiel_en_geen_bron():
    """Een bekend record buiten mbo/hbo/wo: de melding van het scopeprofiel, geen bronfout."""
    from tools import scopeprofiel

    weigering = json.dumps(scopeprofiel.buiten_scope("duo"))
    with patch("tools.duo.scope_blokkade", return_value=weigering):
        uitkomst = herlaad.herlaad("duo:p01vo:0", {"laad": [TOOL_GET_DUO_DATA, {"dataset_id": "p01vo"}]})

    assert not uitkomst.gelukt and not uitkomst.bronfout
    assert uitkomst.melding.startswith("Deze dataset valt buiten het profiel van de chat")
    assert "DUO" not in uitkomst.melding


def test_herstellen_gaat_door_na_een_dataset_buiten_de_catalogus(scopegrens_aan):
    """Een catalogusweigering is geen platliggende bron: de volgende key komt wel terug (#1050)."""
    weg = "duo:p99bestaatniet:0"
    with _bronnen():
        bron = _stap({"username": "alice"}, *_ROOTS["duo"])
        recepten.onthoud("alice", weg, {"laad": [TOOL_GET_DUO_DATA, {"dataset_id": "p99bestaatniet"}]})
        recepten.onthoud("alice", bron, {"laad": list(_ROOTS["duo"])})
        store.clear()
        herstel = herstel_data_keys({"data_keys": [weg, bron]}, "alice")

    assert list(herstel.onherstelbaar) == [weg]
    assert store.get(bron) is not None


def test_een_rio_lading_zonder_catalogustitel_noemt_alleen_de_bron(monkeypatch):
    """Zonder dataset in de catalogus noemt de melding de bron, nooit de key of het kale ID (#1053)."""
    monkeypatch.setattr(bronretry, "STANDAARD", bronretry.Beleid(slaap=lambda _s: None))
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS["rio"])
    store.clear()
    with patch("tools.rio.fetch", side_effect=httpx.ConnectError("geen route")):
        uitkomst = herlaad.herlaad(key, {"laad": list(_ROOTS["rio"])})

    assert not uitkomst.gelukt and uitkomst.bronfout
    assert uitkomst.melding.startswith("RIO gaf de data niet opnieuw: "), uitkomst.melding
    assert key not in uitkomst.melding and "erkenningen" not in uitkomst.melding
    assert "RIO is nu niet bereikbaar (verbinding mislukt)." in uitkomst.melding
    assert "ConnectError" not in uitkomst.melding


def test_een_bron_zonder_cijfers_in_deze_omgeving_noemt_de_titel(monkeypatch):
    monkeypatch.setattr(herlaad.beschikbaarheid, "tool", lambda _tool: False)

    uitkomst = herlaad.herlaad("duo:p01hoinges:0", {"laad": list(_ROOTS["duo"])})

    titel = bron_titel("p01hoinges")
    assert uitkomst.melding == f"DUO geeft in deze omgeving geen cijfers, dus de data van '{titel}' komt niet terug."


def test_een_dataset_buiten_de_scope_wordt_niet_herladen(client):
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS["cbs"])
        _opslaan("alice", "c1", key)
        _herstart()
    tellen = MagicMock(return_value=_CBS_ROWS)
    with _bronnen(cbs_data=tellen), patch("tools.cbs.scope_blokkade", return_value="Dataset buiten de scope."):
        resp = _csv(client, key)

    assert resp.status_code == 502
    assert "CBS" in resp.json()["detail"] and "buiten de scope" in resp.json()["detail"]
    tellen.assert_not_called()


def test_een_selectie_die_query_data_niet_meer_aanneemt_is_een_melding_geen_500():
    store.put("rio:t", pd.DataFrame({"a": [1]}), store.KeyMeta(bron="rio", dataset="t"))
    recept = {"afgeleid_van": "rio:t", "tool": TOOL_QUERY_DATA, "args": {"filters": "onzin"}, "stap": "s"}

    uitkomst = herlaad.herlaad("rio:t:zz", recept)

    assert not uitkomst.gelukt
    assert "Stap 's' gaf de data niet opnieuw" in uitkomst.melding


def test_alleen_tools_uit_de_lijst_worden_aangeroepen():
    uitkomst = herlaad.herlaad("x:1", {"laad": ["run_analysis", {"code": "import os"}]})
    assert not uitkomst.gelukt
    assert "geen bekende laadstap" in uitkomst.melding


def test_een_key_die_er_nog_is_wordt_niet_opnieuw_opgehaald():
    store.put("rio:erkenningen", pd.DataFrame({"a": [1]}))
    uitkomst = herlaad.herlaad("rio:erkenningen", {"laad": [TOOL_GET_RIO_DATA, {"resource": "erkenningen"}]})
    assert uitkomst.gelukt and not uitkomst.herladen


def test_tools_die_geen_data_maken_leveren_geen_recept():
    store.put("rio:erkenningen", pd.DataFrame({"a": [1]}), store.KeyMeta(bron="rio", dataset="erkenningen"))
    assert herlaad.recept("rio:erkenningen", {"name": "compute_kpi", "arguments": {}}) is None


# ── Een heropend gesprek ────────────────────────────────────────────────────


def _heropen(username: str, conv_id: str | None) -> tuple[dict, list[dict]]:
    """Wat de frontend doet bij het openen van een opgeslagen gesprek: history met het gesprek-id."""
    session = chat._new_session(username)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    msg = {"action": "history", "messages": [{"role": "user", "content": "Hoeveel?"}], "conv_id": conv_id}

    async def openen():
        await chat.ACTIES["history"](msg, session, emit, None)

    asyncio.run(openen())
    return session, events


def test_tool_end_meldt_de_key_van_een_lader_voor_het_recept(monkeypatch):
    """#551: de frontend bewaart tools[].dataKey; de server zet hem in het tool_end-event."""
    from agent import loop as loop_module

    result = json.dumps({"data_key": "duo:p01hoinges:0", "preview": [{"N": 1}]})
    monkeypatch.setattr(loop_module, "dispatch", lambda name, args: (result, None))
    events: list[dict] = []

    async def emit(ev):
        events.append(ev)

    args = {"dataset_id": "p01hoinges", "resource": 0}
    call = loop_module.ToolCall(id="t1", name=TOOL_GET_DUO_DATA, arguments=json.dumps(args), args=args)
    asyncio.run(loop_module._execute_tool(call, emit))

    end = next(e for e in events if e["type"] == "tool_end")
    assert end["data_key"] == "duo:p01hoinges:0" and "export_key" not in end


def test_een_gesprek_zonder_exporteerbare_tabel_kent_bij_heropenen_toch_zijn_data(database):
    """#551 (UX F04): een lader plus een KPI legt geen selectie in de store; het recept van de lader is
    genoeg om het gesprek bij heropenen zijn data terug te geven, zonder eerst een nieuwe vraag."""
    with _bronnen():
        session = {"username": "alice"}
        bron = _stap(session, *_ROOTS["duo"])
        # Wat PUT /api/conversations doet met tools[].dataKey van de lader en een KPI zonder key.
        recepten.bewaar(
            "alice",
            "c1",
            [{"role": "assistant", "tools": [{"name": TOOL_GET_DUO_DATA, "dataKey": bron}, {"name": "compute_kpi"}]}],
        )
        _herstart()

        heropend, events = _heropen("alice", "c1")
        assert heropend["data_keys"] == [bron]
        assert events == [{"type": "history_data", "data_keys": 1}]

        herstel = herstel_data_keys(heropend, "alice")

    assert not herstel.onherstelbaar
    assert store.get(bron) is not None


@pytest.fixture
def skdb_proef(monkeypatch):
    """De Studiekeuzedatabase met de proefexport, met sleutel, zonder netwerk (#957)."""
    from onderwijsbronnen import skdb
    from onderwijsbronnen.skdb import proefbestand

    from core import config
    from data import instellingen
    from tools import studiekeuze

    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", "proefsleutel")
    monkeypatch.setattr(skdb, "haal_op", lambda *a, **k: proefbestand.standaard())
    hu = {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"}
    monkeypatch.setattr(instellingen, "instellingsprofiel", lambda naam: hu if naam.lower() == "hu" else None)
    studiekeuze._export.cache_clear()
    yield skdb
    studiekeuze._export.cache_clear()


def test_de_csv_van_een_koppeling_noemt_lcsk_ook_na_heropenen_van_het_gesprek(client, skdb_proef):
    """#977: DUO vooraan, SKDB via store_get. Na heropenen en nadat de store de SKDB-tabel kwijt was (TTL, #864) komt
    die uit haar recept terug, en de CSV van de koppeling noemt LCSK met versie en link."""
    from tools.schemas import TOOL_GET_STUDIEKEUZE
    from tools.studiekeuze import get_studiekeuze

    session = {"username": "alice"}
    with _bronnen():
        duo = _stap(session, *_ROOTS["duo"])
        args = {"instelling": "HU", "opleiding": "ICT", "vorm": "voltijd"}
        nse = _stap(
            session, TOOL_GET_STUDIEKEUZE, args, get_studiekeuze(instelling="HU", opleiding="ICT", vorm="voltijd")
        )
        code = f"nse = store_get('{nse}')\nresult = df.head(1).assign(NSE=nse['nse_oordeel'].iloc[0]).to_dict(orient='records')"
        koppeling = _stap(
            session, TOOL_RUN_ANALYSIS, {"code": code, "data_key": duo}, _analyse(code=code, data_key=duo)
        )
        recepten.bewaar(
            "alice",
            "c1",
            [{"role": "assistant", "tools": [{"dataKey": duo}, {"dataKey": nse}, {"exportKey": koppeling}]}],
        )
        store._verwijder(nse, "leeftijd")

        heropend, _ = _heropen("alice", "c1")
        assert set(heropend["data_keys"]) == {duo, nse, koppeling}
        assert not herstel_data_keys(heropend, "alice").onherstelbaar
        resp = _csv(client, koppeling)

    assert resp.status_code == 200
    kop = [r.removeprefix("# ") for r in resp.text.lstrip("﻿").splitlines() if r.startswith("# ")]
    (lcsk,) = [r for r in kop if skdb_proef.VERPLICHTE_ZIN in r]
    assert lcsk.startswith("bron: SKDB, ") and "versie 26.6" in lcsk and skdb_proef.DOCUMENTATIE in lcsk
    assert any(r.startswith("bron: DUO, dataset p01hoinges") for r in kop)


def test_een_heropend_gesprek_kent_zijn_data_weer_en_herlaadt_haar_voor_een_rapport(database):
    with _bronnen():
        session = {"username": "alice"}
        bron = _stap(session, *_ROOTS["duo"])
        selectie = _stap(session, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"STUDIEJAAR": 2025}})
        _opslaan("alice", "c1", selectie)
        _herstart()

        heropend, events = _heropen("alice", "c1")
        assert heropend["data_keys"] == [bron, selectie], "ouders eerst"
        assert events == [{"type": "history_data", "data_keys": 2}]
        assert store.get(selectie) is None, "lui: nog niets opgehaald"

        herstel = herstel_data_keys(heropend, "alice")

    assert not herstel.onherstelbaar
    assert store.get(selectie) is not None and store.get(bron) is not None
    assert herstel.notitie is not None and "de bron kan intussen zijn gewijzigd" in herstel.notitie


def _rapport(session: dict) -> list[dict]:
    """De stap vóór een rapport (agent.report): de data terug, met de melding als toast."""
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    asyncio.run(herstel_data(session, emit))
    return events


@pytest.mark.parametrize("wie_eerst", ["alice", "bob"])
def test_het_rapport_meldt_ook_data_die_een_eerder_verzoek_al_herlaadde(client, wie_eerst):
    """Een download (van alice zelf of van bob) zette de key al terug; alice' rapport zegt het toch."""
    with _bronnen():
        for gebruiker in ("alice", "bob"):
            key = _stap({"username": gebruiker}, *_ROOTS["cbs"])
            _opslaan(gebruiker, "c1", key)
        _herstart()
        assert _csv(client, key, wie_eerst).status_code == 200
        heropend, _ = _heropen("alice", "c1")
        assert heropend["data_keys"] == [key] and store.get(key) is not None

        herstel = herstel_data_keys(heropend, "alice")
        events = _rapport(heropend)

    assert herstel.onherstelbaar == {}
    assert herstel.notitie is not None and "de bron kan intussen zijn gewijzigd" in herstel.notitie
    [toast] = events
    assert toast["type"] == "toast" and toast["message"] == herstel.notitie


def test_het_rapport_meldt_data_die_een_ander_live_laadde(database):
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS["rio"])
        _opslaan("alice", "c1", key)
        _herstart()
        _stap({"username": "bob"}, *_ROOTS["rio"])
        heropend, _ = _heropen("alice", "c1")
        events = _rapport(heropend)

    [toast] = events
    assert "opnieuw opgehaald op" in toast["message"] and "de bron kan intussen zijn gewijzigd" in toast["message"]


def test_het_rapport_van_een_live_gesprek_meldt_niets(database):
    with _bronnen():
        session = {"username": "alice"}
        key = _stap(session, *_ROOTS["rio"])
        _opslaan("alice", "c1", key)
        assert _rapport(session) == []


def test_een_heropend_gesprek_neemt_geen_data_van_een_ander(database):
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS["rio"])
        _opslaan("alice", "c1", key)

    heropend, events = _heropen("bob", "c1")

    assert heropend["data_keys"] == []
    assert events == [{"type": "history_data", "data_keys": 0}]


def test_history_zonder_gesprek_id_blijft_zoals_het_was(database):
    heropend, events = _heropen("alice", None)
    assert heropend["data_keys"] == [] and events == []


def test_een_ouder_die_al_terug_is_als_bron_van_een_selectie_telt_niet_als_weg(database):
    with _bronnen():
        session = {"username": "alice"}
        bron = _stap(session, *_ROOTS["duo"])
        selectie = _stap(session, TOOL_QUERY_DATA, {"data_key": bron, "filters": {"STUDIEJAAR": 2025}})
        _opslaan("alice", "c1", selectie)
        _herstart()
        herstel = herstel_data_keys({"username": "alice", "data_keys": [selectie, bron]}, "alice")

    assert herstel.onherstelbaar == {}
    assert store.get(bron) is not None and store.get(selectie) is not None


# ── De vlag hoort bij de gebruiker, niet bij de gedeelde store (#788) ──


def test_de_vlag_van_de_een_verandert_niets_aan_de_ander(client):
    """Alice' data is herladen, bob vroeg haar live op: in elke volgorde houdt ieder zijn eigen melding."""
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS["rio"])
        _opslaan("alice", "c1", key)
        _herstart()
        assert "X-Data-Herladen" in _csv(client, key).headers
        bob = {"username": "bob", "data_keys": [key]}
        _stap(bob, *_ROOTS["rio"])
        rondes = [(_csv(client, key, "bob"), _csv(client, key, "alice")) for _ in range(2)]
        bob_rapport = herstel_data_keys(bob, "bob")

    for van_bob, van_alice in rondes:
        assert "X-Data-Herladen" not in van_bob.headers and _NOTITIE not in van_bob.text
        assert "de bron kan intussen zijn gewijzigd" in van_alice.headers["X-Data-Herladen"]
    assert bob_rapport.notitie is None


# ── Alleen data van vóór een herstart of uit een recept krijgt de melding (#762) ──


def test_een_ander_gesprek_verwijderen_maakt_live_data_niet_herladen(client):
    with _bronnen():
        session = {"username": "alice"}
        key = _stap(session, *_ROOTS["rio"])
        gesprek = {"title": "t", "timestamp": 1, "messages": [{"role": "assistant", "tools": [{"exportKey": key}]}]}
        for conv_id in ("c1", "c2"):
            assert client.put(f"/api/conversations/{conv_id}", json=gesprek, headers=_als("alice")).status_code == 200
        assert client.delete("/api/conversations/c1", headers=_als("alice")).status_code == 200

        session["data_keys"] = [key]
        herstel = herstel_data_keys(session, "alice")
        resp = _csv(client, key)

    assert herstel.notitie is None
    assert resp.status_code == 200 and "X-Data-Herladen" not in resp.headers


def test_een_live_key_die_uit_de_wachtrij_viel_krijgt_geen_melding(client, database, monkeypatch):
    monkeypatch.setattr(recepten, "_MAX_WACHTEND", 1)
    with _bronnen():
        session = {"username": "alice"}
        eerste = _stap(session, *_ROOTS["rio"])
        _opslaan("alice", "c1", eerste)
        _stap(session, *_ROOTS["cbs"])  # verdringt het recept van de eerste uit de wachtende recepten
        assert database.wachtend_recept_lees(database.wachtend_recept_sleutel("alice"), eerste) is None

        session["data_keys"] = [eerste]
        herstel = herstel_data_keys(session, "alice")
        resp = _csv(client, eerste)

    assert herstel.notitie is None
    assert resp.status_code == 200 and "X-Data-Herladen" not in resp.headers


def test_na_een_herstart_komt_de_melding_er_wel(database):
    with _bronnen():
        session = {"username": "alice"}
        key = _stap(session, *_ROOTS["rio"])
        _opslaan("alice", "c1", key)
        _herstart()
        _stap({"username": "bob"}, *_ROOTS["rio"])  # de data is er weer, maar niet van alice' antwoord

        herstel = herstel_data_keys({"username": "alice", "data_keys": [key]}, "alice")

    assert herstel.notitie is not None and "de bron kan intussen zijn gewijzigd" in herstel.notitie


def test_verwijder_al_mijn_gegevens_laat_niets_van_de_gebruiker_in_het_geheugen(database):
    with _bronnen():
        key = _stap({"username": "alice"}, *_ROOTS["rio"])
        _opslaan("alice", "c1", key)
        _herstart()
        herstel_data_keys({"username": "alice", "data_keys": [key]}, "alice")
        _stap({"username": "alice"}, *_ROOTS["cbs"])
        assert herlaad.herladen_op("alice", key) is not None

        recepten.vergeet_gebruiker("alice")

    with database._connection() as conn:
        sleutels = {r["sleutel"] for r in database._execute(conn, "SELECT sleutel FROM wachtende_recepten")}
    assert database.wachtend_recept_sleutel("alice") not in sleutels
    assert not [s for s in recepten._live if s[0] == "alice"]
    assert herlaad.herladen_op("alice", key) is None


# ── Meldingen zonder interne key (#1063) ───────────────────────────────────

_ANALYSE_KEY = "duo:p01hoinges:0:analyse:1"
_MAAT_KEY = "duo:p01hoinges:3:ab12:cd34"


def _geen_ouder(_key):
    return None


def _ouder_met_bronfout(_key):
    return {"laad": [TOOL_GET_DUO_DATA, {"dataset_id": "p01hoinges", "resource": 0}]}


# Any: "onbruikbaar recept" geeft bewust een str i.p.v. een dict mee.
_MELDINGPADEN: dict[str, tuple[str, Any, herlaad.Receptbron]] = {
    "onherhaalbaar": (_ANALYSE_KEY, {"stap": "analyse", "herlaadbaar": False}, _geen_ouder),
    "onherhaalbaar met ouder": (
        _ANALYSE_KEY,
        {"afgeleid_van": "duo:p01hoinges:0", "stap": "analyse", "herlaadbaar": False},
        _geen_ouder,
    ),
    "onbruikbaar recept": (_ANALYSE_KEY, "geen dict", _geen_ouder),
    "onbekende laadstap": ("duo:p01hoinges:0", {"laad": ["run_analysis", {"code": "import os"}]}, _geen_ouder),
    "selectie onbruikbaar": (_ANALYSE_KEY, {"tool": TOOL_QUERY_DATA, "args": "x"}, _geen_ouder),
    "selectie zonder ouder": (
        "duo:p01hoinges:0:zz",
        {"afgeleid_van": "duo:p01hoinges:0", "tool": TOOL_QUERY_DATA, "args": {}},
        _geen_ouder,
    ),
    "selectie na bronfout van de ouder": (
        "duo:p01hoinges:0:zz",
        {"afgeleid_van": "duo:p01hoinges:0", "tool": TOOL_QUERY_DATA, "args": {}},
        _ouder_met_bronfout,
    ),
    "selectie geeft niets": (
        "duo:p01hoinges:0:zz",
        {"afgeleid_van": "duo:p01hoinges:0", "tool": TOOL_QUERY_DATA, "args": {"filters": "onzin"}, "stap": "s"},
        _geen_ouder,
    ),
    "maat onbruikbaar": (_MAAT_KEY, {"afgeleid_van": "duo:p01hoinges:3", "tool": "get_maat"}, _geen_ouder),
    "maat geeft niets": (
        _MAAT_KEY,
        {"afgeleid_van": "duo:p01hoinges:3", "tool": "get_maat", "args": {"maat": "bestaat_niet"}},
        _geen_ouder,
    ),
}


@pytest.mark.parametrize("pad", list(_MELDINGPADEN))
def test_geen_herlaadmelding_noemt_een_key(pad, monkeypatch, caplog):
    """De melding bereikt de gebruiker (rapport, export); de key blijft in de log en in `.key` (#1063)."""
    monkeypatch.setattr(bronretry, "STANDAARD", bronretry.Beleid(slaap=lambda _s: None))
    key, recept, recept_van = _MELDINGPADEN[pad]
    if pad == "selectie geeft niets":
        store.put("duo:p01hoinges:0", pd.DataFrame({"a": [1]}), store.KeyMeta(bron="duo", dataset="p01hoinges"))
    with (
        _bronnen(),
        patch("tools.duo._duo.load", side_effect=httpx.ConnectError("geen route")),
        caplog.at_level("WARNING", logger="tools.herlaad"),
    ):
        uitkomst = herlaad.herlaad(key, recept, recept_van)

    assert not uitkomst.gelukt and uitkomst.melding
    assert uitkomst.key == key
    assert not _KEY.search(uitkomst.melding), uitkomst.melding
    assert key in caplog.text, "de key staat in de log"


def test_een_onherhaalbare_stap_noemt_de_stap_en_de_titel():
    titel = bron_titel("p01hoinges")
    recept = {"afgeleid_van": "duo:p01hoinges:0", "stap": "analyse", "herlaadbaar": False}

    assert herlaad.herlaad(_ANALYSE_KEY, recept).melding == (
        f"Stap 'analyse' op de data van '{titel}' wordt niet automatisch opnieuw uitgevoerd."
    )
    # Zonder `afgeleid_van` komt de dataset uit de key zelf, zoals in de reproductie van #1063.
    assert f"'{titel}'" in herlaad.herlaad(_ANALYSE_KEY, {"stap": "analyse", "herlaadbaar": False}).melding


def test_een_onherhaalbare_stap_op_onbekende_data_noemt_alleen_de_stap():
    melding = herlaad.herlaad("x:eigen:1:analyse:2", {"stap": "analyse", "herlaadbaar": False}).melding
    assert melding == "Stap 'analyse' op de data wordt niet automatisch opnieuw uitgevoerd."
    assert herlaad.herlaad("x:1", {"herlaadbaar": False}).melding == (
        "Stap 'eerdere stap' op de data wordt niet automatisch opnieuw uitgevoerd."
    )


def test_een_key_in_een_toolmelding_bereikt_de_gebruiker_niet():
    reden = herlaad._reden(json.dumps({"melding": "Geen data gevonden voor 'duo:p01hoinges:0:ab12'. Laad eerst."}))
    assert reden == "Geen data gevonden voor de data."


def test_de_rapportmelding_van_een_verlopen_eigen_berekening_noemt_geen_key(database):
    session = {"username": "alice"}
    with _bronnen():
        bron = _stap(session, *_ROOTS["duo"])
        args = {"code": "result = df.head(2).to_dict(orient='records')", "data_key": bron}
        analyse = _stap(session, TOOL_RUN_ANALYSIS, args, _analyse(**args))
        _opslaan("alice", "c1", analyse)
        _herstart()
        heropend, _events = _heropen("alice", "c1")
        herstel = herstel_data_keys(heropend, "alice")

    assert analyse in herstel.onherstelbaar
    assert "eigen berekening (run_analysis)" in herstel.melding
    assert not _KEY.search(herstel.melding), herstel.melding


# ── De vlag staat in de database: elke pod ziet haar, ook na een herstart (#1313) ──

_VLAGKEY = "duo:p01hoinges:0"
_VANDAAG = f"{date.today():%d-%m-%Y}"


def _in_de_store(key: str = _VLAGKEY) -> None:
    store.put(key, pd.DataFrame({"a": [1]}), store.KeyMeta(bron="duo", dataset="p01hoinges"))


def _ander_proces() -> None:
    """Wat een andere pod niet deelt: de store en de staat van de modules in het geheugen; de database blijft."""
    store.clear()
    recepten._live.clear()


def _vlaggen() -> list[dict]:
    from persistence import db

    with db._connection() as conn:
        return [dict(r) for r in db._execute(conn, "SELECT sleutel, key, dag, gewijzigd FROM herlaadvlaggen")]


def test_de_vlag_overleeft_het_procesgeheugen(database):
    """Een andere pod (of dezelfde na een herstart) leest de vlag terug uit de database."""
    _in_de_store()
    herlaad.markeer("alice", _VLAGKEY)

    _ander_proces()
    assert not [w for w in vars(herlaad).values() if isinstance(w, dict | list | set) and _VLAGKEY in repr(w)]
    _in_de_store()  # de andere pod heeft de data ook, anders telt de vlag niet

    assert herlaad.herladen_op("alice", _VLAGKEY) == _VANDAAG
    assert herlaad.herladen_op("bob", _VLAGKEY) is None


def test_de_vlag_staat_onder_een_pseudoniem_niet_onder_de_naam(database):
    _in_de_store()
    herlaad.markeer("alice", _VLAGKEY)

    (rij,) = _vlaggen()
    assert rij["sleutel"] == database.herlaadvlag_sleutel("alice") and rij["sleutel"].startswith("h1:")
    assert "alice" not in repr(rij)
    assert (rij["key"], rij["dag"]) == (_VLAGKEY, _VANDAAG)


def test_zonder_gebruikersnaam_geen_vlag_en_zonder_store_geen_dag(database):
    _in_de_store()
    herlaad.markeer(None, _VLAGKEY)
    herlaad.markeer("", _VLAGKEY)
    assert _vlaggen() == []

    herlaad.markeer("alice", _VLAGKEY)
    store.clear()
    assert herlaad.herladen_op("alice", _VLAGKEY) is None
    assert len(_vlaggen()) == 1


def test_opnieuw_markeren_ververst_de_dag_en_de_recentheid(database, monkeypatch):
    klok = iter([1_000.0, 2_000.0])
    monkeypatch.setattr(herlaad, "_nu", lambda: next(klok))
    _in_de_store()
    database.herlaadvlag_zet(database.herlaadvlag_sleutel("alice"), _VLAGKEY, "01-01-2026", 500.0, 10)

    herlaad.markeer("alice", _VLAGKEY)
    (rij,) = _vlaggen()
    assert (rij["dag"], rij["gewijzigd"]) == (_VANDAAG, 1_000_000)
    herlaad.markeer("alice", _VLAGKEY)
    (rij,) = _vlaggen()
    assert rij["gewijzigd"] == 2_000_000


def test_wis_markering_haalt_alleen_die_vlag_weg(database):
    _in_de_store()
    _in_de_store("duo:p01hoinges:1")
    herlaad.markeer("alice", _VLAGKEY)
    herlaad.markeer("alice", "duo:p01hoinges:1")
    herlaad.markeer("bob", _VLAGKEY)

    herlaad.wis_markering("alice", _VLAGKEY)
    herlaad.wis_markering(None, "duo:p01hoinges:1")

    assert herlaad.herladen_op("alice", _VLAGKEY) is None
    assert herlaad.herladen_op("alice", "duo:p01hoinges:1") == _VANDAAG
    assert herlaad.herladen_op("bob", _VLAGKEY) == _VANDAAG


def test_boven_de_grens_gaan_de_oudste_vlaggen_weg(database, monkeypatch):
    monkeypatch.setattr(herlaad, "_MAX_MARKERINGEN", 3)
    klok = iter(float(t) for t in range(100, 200))
    monkeypatch.setattr(herlaad, "_nu", lambda: next(klok))
    keys = [f"duo:p01hoinges:{i}" for i in range(5)]
    for key in keys[:3]:
        herlaad.markeer("alice", key)
    herlaad.markeer("alice", keys[0])  # opnieuw: nu de jongste, dus keys[1] is de oudste

    herlaad.markeer("alice", keys[3])
    assert {r["key"] for r in _vlaggen()} == {keys[0], keys[2], keys[3]}
    herlaad.markeer("bob", keys[4])
    assert {(r["sleutel"], r["key"]) for r in _vlaggen()} == {
        (database.herlaadvlag_sleutel("alice"), keys[0]),
        (database.herlaadvlag_sleutel("alice"), keys[3]),
        (database.herlaadvlag_sleutel("bob"), keys[4]),
    }


def test_de_grens_houdt_de_vlag_die_net_is_gezet_ook_bij_dezelfde_tijd(database, monkeypatch):
    """Twee pods met dezelfde klokmilliseconde: de begrenzing gooit nooit de vlag weg die ze net zette."""
    monkeypatch.setattr(herlaad, "_MAX_MARKERINGEN", 1)
    monkeypatch.setattr(herlaad, "_nu", lambda: 100.0)
    herlaad.markeer("zed", "zz:z:9")
    herlaad.markeer("alice", "aa:a:0")
    assert [r["key"] for r in _vlaggen()] == ["aa:a:0"]


def test_vergeet_gebruiker_haalt_alle_vlaggen_van_die_gebruiker_weg(database):
    for key in ("duo:p01hoinges:0", "duo:p01hoinges:1"):
        herlaad.markeer("alice", key)
    herlaad.markeer("bob", _VLAGKEY)

    herlaad.vergeet_gebruiker("alice")

    assert {r["sleutel"] for r in _vlaggen()} == {database.herlaadvlag_sleutel("bob")}


def test_wis_leegt_de_tabel(database):
    herlaad.markeer("alice", _VLAGKEY)
    herlaad.markeer("bob", _VLAGKEY)
    herlaad.wis()
    assert _vlaggen() == []


def test_wis_schrijft_niets_zonder_vlaggen(database, monkeypatch):
    """`clear_store` wist vóór en na elke test: een lege tabel kost dan geen schrijfactie (op SQLite een fsync)."""
    opdrachten: list[str] = []
    echt = database._execute

    def spion(conn, sql, params=()):
        opdrachten.append(sql.split()[0].upper())
        return echt(conn, sql, params)

    monkeypatch.setattr(database, "_execute", spion)
    herlaad.wis()
    assert "DELETE" not in opdrachten

    herlaad.markeer("alice", _VLAGKEY)
    opdrachten.clear()
    herlaad.wis()
    assert "DELETE" in opdrachten and _vlaggen() == []


def test_een_test_zonder_eigen_database_kent_de_vlag(caplog):
    """tests/conftest.py geeft de database van de testrun de tabel van de vlag: een test zonder eigen database markeert
    en leest haar zoals toen ze in het geheugen stond, zonder fout in het log."""
    _in_de_store()
    with caplog.at_level("WARNING", logger="tools.herlaad"):
        herlaad.markeer("alice", _VLAGKEY)
        assert herlaad.herladen_op("alice", _VLAGKEY) == _VANDAAG
    assert not caplog.records


class _KapotteVerbinding:
    def __enter__(self):
        raise sqlite3.OperationalError("unable to open database file /geheim/pad alice duo:p01hoinges:0")

    def __exit__(self, *args):
        return False


def test_een_databasefout_bij_de_vlag_breekt_het_antwoord_niet(database, monkeypatch, caplog):
    """Zonder vlag geen melding: `markeer`, `herladen_op` en de rest vallen terug op "geen vlag" en loggen alleen het
    kenmerk van de fout, zonder gebruikersnaam of key."""
    _in_de_store()
    herlaad.markeer("alice", _VLAGKEY)
    monkeypatch.setattr(database, "_connection", _KapotteVerbinding)

    with caplog.at_level("DEBUG", logger="tools.herlaad"):
        herlaad.markeer("alice", _VLAGKEY)
        assert herlaad.herladen_op("alice", _VLAGKEY) is None
        assert herlaad.notitie("alice", _VLAGKEY) is None
        herlaad.wis_markering("alice", _VLAGKEY)
        herlaad.vergeet_gebruiker("alice")
        herlaad.wis()
        assert herlaad.herlaad(_VLAGKEY, {"laad": ["x", {}]}, username="alice").gelukt

    waarschuwingen = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert len(waarschuwingen) == 6, waarschuwingen  # wis() logt op DEBUG: alleen de tests roepen haar aan
    assert all(w.startswith("herlaadvlag ") and "OperationalError" in w for w in waarschuwingen)
    # Ook niet op DEBUG en niet in een traceback: de tekst van een driverfout kan de parameters noemen.
    assert "alice" not in caplog.text and _VLAGKEY not in caplog.text
    assert all(r.exc_info is None for r in caplog.records)


def test_zonder_tabel_valt_de_vlag_weg_zonder_fout(tmp_path, monkeypatch):
    """Een test (of een pod) zonder `init_db`: de tabel ontbreekt, de vlag ook; geen uitzondering."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "zonder-schema.db"))
    _in_de_store()
    herlaad.markeer("alice", _VLAGKEY)
    assert herlaad.herladen_op("alice", _VLAGKEY) is None
