"""De wachtende recepten staan in de database, niet in het geheugen van één pod (#1314, epic #984).

Een beurt onthoudt het recept van elke key die ze maakt; pas bij `PUT /api/conversations/{id}` kent de server het
gesprek. Kwam die PUT op een andere pod, dan stond het recept daar niet en bewaarde `bewaar` niets. "Een andere pod" is
hier: het procesgeheugen leeg (`_live`, de store), de database blijft.
"""

import contextlib
import logging
import sqlite3
import threading

import pytest

from agent import recepten
from core.pseudoniem import pseudoniem
from tools import store

_CBS = {"laad": ["get_cbs_data", {"dataset_id": "85423NED", "filters": None}]}
_SELECTIE = {"afgeleid_van": "cbs:85423NED", "tool": "query_data", "args": {"filters": {"a": 1}}, "stap": "a = 1"}
_KPI = {"afgeleid_van": "cbs:85423NED:ab", "tool": "compute_kpi", "args": {"kpi": "groei"}, "stap": "groei"}


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    from persistence import db

    db.init_db()
    return db


def _ander_proces() -> None:
    """Wat een andere pod niet deelt: de store en elke dict in het geheugen van de module (`_live` en wat er vroeger nog
    meer stond); de database blijft."""
    store.clear()
    for naam, waarde in vars(recepten).items():
        if not naam.startswith("__") and isinstance(waarde, dict):
            waarde.clear()


def _rijen(db) -> list[dict]:
    with db._connection() as conn:
        return [
            dict(r)
            for r in db._execute(
                conn, "SELECT sleutel, data_key, recipe, gewijzigd FROM wachtende_recepten ORDER BY gewijzigd, data_key"
            )
        ]


def _gesprek(*keys: str) -> list[dict]:
    return [{"role": "assistant", "content": "Zoveel.", "tools": [{"exportKey": k} for k in keys]}]


# ── Pod A maakt, pod B bewaart ──


def test_een_andere_pod_bewaart_het_recept_met_zijn_ouders(database):
    recepten.onthoud("alice", "cbs:85423NED", _CBS)
    recepten.onthoud("alice", "cbs:85423NED:ab", _SELECTIE)
    recepten.onthoud("alice", "cbs:85423NED:kpi", _KPI)
    recepten.onthoud("alice", "rio:ander_gesprek", {"laad": ["get_rio_data", {"resource": "x"}]})

    _ander_proces()
    recepten.bewaar("alice", "c1", _gesprek("cbs:85423NED:kpi"))

    assert database.recipes_for("alice", "c1") == {
        "cbs:85423NED:kpi": _KPI,
        "cbs:85423NED:ab": _SELECTIE,
        "cbs:85423NED": _CBS,
    }


def test_een_andere_pod_vindt_het_recept_ook_voor_een_csv(database):
    recepten.onthoud("alice", "cbs:85423NED", _CBS)
    _ander_proces()
    assert recepten.voor("alice", "cbs:85423NED") == _CBS
    assert recepten.voor("bob", "cbs:85423NED") is None
    assert recepten.voor(None, "cbs:85423NED") is None


def test_een_recept_van_een_ander_wordt_nooit_gekoppeld(database):
    recepten.onthoud("bob", "cbs:85423NED", _CBS)
    recepten.onthoud("alice", "cbs:85423NED:ab", _SELECTIE)  # ouder van bob, niet van alice
    _ander_proces()

    recepten.bewaar("alice", "c1", _gesprek("cbs:85423NED:ab", "cbs:85423NED"))

    assert database.recipes_for("alice", "c1") == {"cbs:85423NED:ab": _SELECTIE}
    assert database.recipes_for("bob", "c1") == {}


def test_het_recept_staat_onder_een_pseudoniem_niet_onder_de_naam(database):
    recepten.onthoud("alice@example.org", "cbs:85423NED", _CBS)

    (rij,) = _rijen(database)
    assert rij["sleutel"] == database.wachtend_recept_sleutel("alice@example.org")
    assert rij["sleutel"] == pseudoniem("wachtend_recept", "alice@example.org") and rij["sleutel"].startswith("h1:")
    assert "alice" not in repr(rij)
    assert rij["data_key"] == "cbs:85423NED"
    assert database._als_recept(rij["recipe"]) == _CBS


def test_init_db_twee_keer_geeft_geen_fout_en_houdt_de_rijen(database):
    recepten.onthoud("alice", "cbs:85423NED", _CBS)
    database.init_db()
    database.init_db()
    assert recepten.voor("alice", "cbs:85423NED") == _CBS


# ── De eerste maker wint, behalve boven een controlestap (#1275) ──


def test_de_eerste_maker_wint_en_opnieuw_onthouden_ververst_alleen_de_tijd(database, monkeypatch):
    klok = iter([100.0, 200.0])
    monkeypatch.setattr(recepten, "_nu", lambda: next(klok))
    recepten.onthoud("alice", "cbs:85423NED", _CBS)
    recepten.onthoud("alice", "cbs:85423NED", {"laad": ["get_cbs_data", {"dataset_id": "anders"}]})

    (rij,) = _rijen(database)
    assert database._als_recept(rij["recipe"]) == _CBS
    assert rij["gewijzigd"] == 200_000


def test_een_eigen_stap_vervangt_een_controlestap_maar_niet_andersom(database):
    controle = {"laad": ["get_cbs_data", {"dataset_id": "85354NED"}]}
    eigen = {"laad": ["get_cbs_data", {"dataset_id": "85354NED", "filters": {"x": 1}}]}

    recepten.onthoud_controlestap("alice", "cbs:85354NED:x", controle)
    assert recepten.voor("alice", "cbs:85354NED:x") == {**controle, recepten.CONTROLESTAP: True}
    recepten.onthoud("alice", "cbs:85354NED:x", eigen)
    assert recepten.voor("alice", "cbs:85354NED:x") == eigen
    recepten.onthoud_controlestap("alice", "cbs:85354NED:x", controle)
    assert recepten.voor("alice", "cbs:85354NED:x") == eigen


def test_het_merkteken_van_een_controlestap_is_in_db_en_recepten_hetzelfde(database):
    assert database._CONTROLESTAP == recepten.CONTROLESTAP


def test_twee_pods_tegelijk_op_dezelfde_key_geven_een_rij(database):
    """Twee threads met elk hun eigen verbinding, zoals twee pods: geen fout, één rij, het recept van een van beide."""
    recepten_per_pod = [{"laad": ["get_cbs_data", {"dataset_id": f"pod{i}"}]} for i in range(2)]
    fouten, klaar = [], threading.Barrier(2)

    def pod(recept):
        try:
            klaar.wait(timeout=5)
            for i in range(20):
                database.wachtend_recept_zet(database.wachtend_recept_sleutel("alice"), f"k:{i}", recept, 100.0, 1000)
        except Exception as e:  # pragma: no cover - alleen bij een fout
            fouten.append(e)

    draden = [threading.Thread(target=pod, args=(r,)) for r in recepten_per_pod]
    for draad in draden:
        draad.start()
    for draad in draden:
        draad.join(timeout=30)

    assert fouten == []
    rijen = _rijen(database)
    assert sorted(r["data_key"] for r in rijen) == sorted(f"k:{i}" for i in range(20))
    assert all(database._als_recept(r["recipe"]) in recepten_per_pod for r in rijen)


# ── Begrensd ──


def test_boven_de_grens_gaan_de_oudste_recepten_weg(database, monkeypatch):
    monkeypatch.setattr(recepten, "_MAX_WACHTEND", 3)
    klok = iter(float(t) for t in range(100, 200))
    monkeypatch.setattr(recepten, "_nu", lambda: next(klok))
    keys = [f"duo:p01hoinges:{i}" for i in range(5)]
    for key in keys[:3]:
        recepten.onthoud("alice", key, _CBS)
    recepten.onthoud("alice", keys[0], _CBS)  # opnieuw: nu de jongste, dus keys[1] is de oudste

    recepten.onthoud("alice", keys[3], _CBS)
    assert {r["data_key"] for r in _rijen(database)} == {keys[0], keys[2], keys[3]}
    recepten.onthoud("bob", keys[4], _CBS)
    assert {(r["sleutel"], r["data_key"]) for r in _rijen(database)} == {
        (database.wachtend_recept_sleutel("alice"), keys[0]),
        (database.wachtend_recept_sleutel("alice"), keys[3]),
        (database.wachtend_recept_sleutel("bob"), keys[4]),
    }


def test_de_grens_houdt_het_recept_dat_net_is_gezet_ook_bij_dezelfde_tijd(database, monkeypatch):
    monkeypatch.setattr(recepten, "_MAX_WACHTEND", 1)
    monkeypatch.setattr(recepten, "_nu", lambda: 100.0)
    recepten.onthoud("zed", "zz:z:9", _CBS)
    recepten.onthoud("alice", "aa:a:0", _CBS)
    assert [r["data_key"] for r in _rijen(database)] == ["aa:a:0"]


def test_het_maximum_geldt_voor_de_hele_tabel():
    assert recepten._MAX_WACHTEND >= 2000


def test_een_account_verdringt_de_recepten_van_een_ander_niet(database, monkeypatch):
    """Ook onder het tabelmaximum: boven zijn eigen maximum verliest een account zijn eigen oudste, niet die van een ander."""
    monkeypatch.setattr(recepten, "_MAX_WACHTEND_PER_GEBRUIKER", 2)
    klok = iter(float(t) for t in range(100, 200))
    monkeypatch.setattr(recepten, "_nu", lambda: next(klok))
    recepten.onthoud("bob", "b:b:0", _CBS)  # de oudste rij van de tabel
    for i in range(4):
        recepten.onthoud("alice", f"a:a:{i}", _CBS)

    alice, bob = database.wachtend_recept_sleutel("alice"), database.wachtend_recept_sleutel("bob")
    assert {(r["sleutel"], r["data_key"]) for r in _rijen(database)} == {
        (bob, "b:b:0"),
        (alice, "a:a:2"),
        (alice, "a:a:3"),
    }


def test_het_maximum_per_account_houdt_het_recept_dat_net_is_gezet(database, monkeypatch):
    monkeypatch.setattr(recepten, "_MAX_WACHTEND_PER_GEBRUIKER", 1)
    monkeypatch.setattr(recepten, "_nu", lambda: 100.0)
    recepten.onthoud("alice", "zz:z:9", _CBS)
    recepten.onthoud("alice", "aa:a:0", _CBS)
    recepten.onthoud("bob", "zz:z:9", _CBS)
    assert sorted(r["data_key"] for r in _rijen(database)) == ["aa:a:0", "zz:z:9"]
    assert recepten.voor("alice", "aa:a:0") == _CBS and recepten.voor("bob", "zz:z:9") == _CBS


def test_een_account_vult_hooguit_een_deel_van_de_tabel():
    assert 0 < recepten._MAX_WACHTEND_PER_GEBRUIKER < recepten._MAX_WACHTEND


# ── Opslaan kost niet meer naarmate de client meer keys stuurt ──


def _tel_databasewerk(database, monkeypatch) -> dict[str, list]:
    """Telt de verbindingen (`db._connection`) en de SQL-opdrachten (`db._execute`) vanaf nu."""
    werk: dict[str, list] = {"verbindingen": [], "opdrachten": []}
    echte_verbinding, echt_execute = database._connection, database._execute

    @contextlib.contextmanager
    def verbinding():
        werk["verbindingen"].append(1)
        with echte_verbinding() as conn:
            yield conn

    def execute(conn, sql, params=()):
        werk["opdrachten"].append(sql)
        return echt_execute(conn, sql, params)

    monkeypatch.setattr(database, "_connection", verbinding)
    monkeypatch.setattr(database, "_execute", execute)
    return werk


def test_opslaan_leest_de_wachtende_recepten_een_keer_hoeveel_keys_de_client_ook_stuurt(database, monkeypatch):
    """De client kiest de keys in `messages`. Kostte elke key een eigen verbinding en query, dan hield één PUT met een
    paar MB aan keys een worker minuten bezig. Nu: één leesopdracht op één verbinding, en één verbinding om te schrijven
    wat er gevonden is."""
    recepten.onthoud("alice", "cbs:85423NED", _CBS)
    recepten.onthoud("alice", "cbs:85423NED:ab", _SELECTIE)
    recepten.onthoud("alice", "cbs:85423NED:kpi", _KPI)
    onbekend = [f"cbs:onbekend:{i}" for i in range(5000)]
    _ander_proces()
    werk = _tel_databasewerk(database, monkeypatch)

    recepten.bewaar("alice", "c1", _gesprek(*onbekend, "cbs:85423NED:kpi"))

    assert len(werk["verbindingen"]) == 2, len(werk["verbindingen"])
    assert [s for s in werk["opdrachten"] if "wachtende_recepten" in s] == [werk["opdrachten"][0]]
    assert len(werk["opdrachten"]) == 1 + 3  # lezen, dan per gevonden recept één upsert in data_recipes
    assert database.recipes_for("alice", "c1") == {
        "cbs:85423NED:kpi": _KPI,
        "cbs:85423NED:ab": _SELECTIE,
        "cbs:85423NED": _CBS,
    }


def test_opslaan_met_alleen_onbekende_keys_is_een_leesopdracht(database, monkeypatch):
    werk = _tel_databasewerk(database, monkeypatch)
    recepten.bewaar("alice", "c1", _gesprek(*(f"cbs:onbekend:{i}" for i in range(5000))))
    assert (len(werk["verbindingen"]), len(werk["opdrachten"])) == (1, 1)


def test_opslaan_zonder_keys_leest_niets(database, monkeypatch):
    werk = _tel_databasewerk(database, monkeypatch)
    recepten.bewaar("alice", "c1", [{"role": "user", "content": "Hoeveel?"}, {"role": "assistant", "content": "Zo."}])
    assert werk == {"verbindingen": [], "opdrachten": []}


def test_een_body_levert_hoogstens_het_maximum_aan_keys_de_laatste(monkeypatch):
    """De laatste keys zijn die van de jongste beurten; die van eerdere beurten kreeg het gesprek bij een eerdere PUT."""
    veel = [f"k:{i}" for i in range(20_000)]
    keys = recepten._datakeys(_gesprek(*veel))
    assert len(keys) < len(veel) and keys[-1] == veel[-1]

    monkeypatch.setattr(recepten, "_MAX_DATAKEYS", 3)
    assert recepten._datakeys(_gesprek("a", "b", "c", "d", "e")) == ["c", "d", "e"]
    assert recepten._datakeys(_gesprek("a", "b", "a")) == ["a", "b"]


def test_opslaan_neemt_alleen_de_laatste_keys_tot_het_maximum(database, monkeypatch):
    monkeypatch.setattr(recepten, "_MAX_DATAKEYS", 2)
    for key in ("a:a:0", "a:a:1", "a:a:2"):
        recepten.onthoud("alice", key, _CBS)
    recepten.bewaar("alice", "c1", _gesprek("a:a:0", "a:a:1", "a:a:2"))
    assert database.recipes_for("alice", "c1") == {"a:a:1": _CBS, "a:a:2": _CBS}


def test_het_maximum_aan_keys_dekt_alle_wachtende_recepten_van_een_account():
    assert recepten._MAX_DATAKEYS >= recepten._MAX_WACHTEND_PER_GEBRUIKER


# ── Vergeten en wissen ──


def test_vergeet_haalt_alleen_die_keys_van_die_gebruiker_weg(database):
    for key in ("a:a:0", "a:a:1"):
        recepten.onthoud("alice", key, _CBS)
    recepten.onthoud("bob", "a:a:0", _CBS)

    recepten.vergeet("alice", {"a:a:0": _CBS})
    recepten.vergeet("alice", [])

    assert recepten.voor("alice", "a:a:0") is None
    assert recepten.voor("alice", "a:a:1") == _CBS
    assert recepten.voor("bob", "a:a:0") == _CBS


def test_vergeet_gebruiker_haalt_ook_een_nooit_opgeslagen_gesprek_weg(database):
    recepten.onthoud("alice", "nooit-bewaard", _CBS)
    recepten.onthoud("alice", "cbs:85423NED:ab", _SELECTIE)
    recepten.bewaar("alice", "c1", _gesprek("cbs:85423NED:ab"))
    recepten.onthoud("bob", "nooit-bewaard", _CBS)

    recepten.vergeet_gebruiker("alice")

    assert {r["sleutel"] for r in _rijen(database)} == {database.wachtend_recept_sleutel("bob")}


def test_wis_leegt_de_tabel_en_schrijft_niets_zonder_rijen(database, monkeypatch):
    opdrachten: list[str] = []
    echt = database._execute

    def spion(conn, sql, params=()):
        opdrachten.append(sql.split()[0].upper())
        return echt(conn, sql, params)

    monkeypatch.setattr(database, "_execute", spion)
    recepten.wis()
    assert "DELETE" not in opdrachten

    recepten.onthoud("alice", "a:a:0", _CBS)
    opdrachten.clear()
    recepten.wis()
    assert "DELETE" in opdrachten and _rijen(database) == []


# ── Databasefouten breken het antwoord niet ──


class _KapotteVerbinding:
    def __enter__(self):
        raise sqlite3.OperationalError("unable to open database file /geheim/pad alice cbs:85423NED 85423NED")

    def __exit__(self, *args):
        return False


def test_een_databasefout_breekt_niets_en_logt_geen_gebruiker_key_of_recept(database, monkeypatch, caplog):
    recepten.onthoud("alice", "cbs:85423NED", _CBS)
    monkeypatch.setattr(database, "_connection", _KapotteVerbinding)

    with caplog.at_level(logging.DEBUG, logger="agent.recepten"):
        recepten.onthoud("alice", "cbs:85423NED:ab", _SELECTIE)
        assert recepten.voor("alice", "cbs:85423NED") is None
        recepten.bewaar("alice", "c1", _gesprek("cbs:85423NED"))
        recepten.vergeet("alice", ["cbs:85423NED"])
        recepten.vergeet_gebruiker("alice")
        recepten.wis()

    waarschuwingen = [
        r.getMessage() for r in caplog.records if r.name == "agent.recepten" and r.levelno == logging.WARNING
    ]
    # onthouden, lezen + lezen (voor: wachtend en opgeslagen), lezen (bewaar), wissen, vergeten; wis() logt op DEBUG
    assert len(waarschuwingen) == 6, waarschuwingen
    assert all(w.startswith("wachtend recept ") and "OperationalError" in w for w in waarschuwingen)
    for geheim in ("alice", "cbs:85423NED", "85423NED", "get_cbs_data", "/geheim/pad"):
        assert geheim not in caplog.text
    assert all(r.exc_info is None for r in caplog.records)


def test_zonder_tabel_valt_het_recept_weg_zonder_fout(tmp_path, monkeypatch):
    """Een test (of een pod) zonder `init_db`: de tabel ontbreekt, het recept ook; geen uitzondering."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "zonder-schema.db"))
    recepten.onthoud("alice", "cbs:85423NED", _CBS)
    assert recepten.voor("alice", "cbs:85423NED") is None


def test_een_test_zonder_eigen_database_kent_de_wachtende_recepten(caplog):
    """tests/conftest.py geeft de database van de testrun de tabel: `onthoud` en `voor` werken zonder `init_db`."""
    with caplog.at_level(logging.WARNING, logger="agent.recepten"):
        recepten.onthoud("alice", "cbs:85423NED", _CBS)
        assert recepten.voor("alice", "cbs:85423NED") == _CBS
    assert not caplog.records
