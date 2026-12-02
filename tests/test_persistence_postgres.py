import contextlib
import sys
import threading
import types

import pytest

import persistence.db as db


@pytest.fixture
def fake_psycopg2(monkeypatch):
    """Provide a stand-in `psycopg2` so the Postgres branch of `_execute`
    can be exercised without the real (optional) driver installed."""
    psycopg2 = types.ModuleType("psycopg2")
    extras = types.ModuleType("psycopg2.extras")
    # vars(): een ModuleType kent geen attributen vooraf, dus `extras.RealDictCursor = …` is voor ty onbekend.
    vars(extras)["RealDictCursor"] = object
    vars(psycopg2)["extras"] = extras
    monkeypatch.setitem(sys.modules, "psycopg2", psycopg2)
    monkeypatch.setitem(sys.modules, "psycopg2.extras", extras)
    monkeypatch.setattr(db, "_USE_POSTGRES", True)
    monkeypatch.setattr(db, "_pool", None)
    monkeypatch.setenv("POSTGRES_URI", "postgresql://test")
    yield psycopg2
    monkeypatch.setattr(db, "_USE_POSTGRES", False)


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.calls = []

    def execute(self, sql, params=()):
        if self.conn.dood:
            self.conn.closed = 2
            raise RuntimeError("server closed the connection unexpectedly")
        if self.conn.faalt:
            raise RuntimeError("verbinding weg")
        self.calls.append((sql, params))
        return self

    def fetchall(self):
        return []

    def fetchone(self):
        return None


class FakeConn:
    """Wat de pool van een psycopg2-verbinding gebruikt: closed, rollback, commit, close, cursor."""

    def __init__(self):
        self.closed = 0
        self.rollbacks = 0
        self.commits = 0
        self.faalt = False  # elke query faalt, en de rollback erna ook: de verbinding is kapot
        self.dood = False  # de server is weg (herstart, failover): de query faalt en psycopg2 zet closed op 2

    def cursor(self, cursor_factory=None):
        self._cursor = FakeCursor(self)
        return self._cursor

    def rollback(self):
        if self.faalt:
            raise RuntimeError("verbinding weg")
        self.rollbacks += 1

    def commit(self):
        self.commits += 1

    def close(self):
        self.closed = 1


@pytest.fixture
def verbindingen(fake_psycopg2):
    """Elke verbinding die de driver opende, in volgorde."""
    gemaakt = []

    def connect(uri, **kwargs):
        conn = FakeConn()
        gemaakt.append(conn)
        return conn

    fake_psycopg2.connect = connect
    return gemaakt


def test_execute_rewrites_placeholders_for_postgres(fake_psycopg2):
    conn = FakeConn()
    cursor = db._execute(
        conn,
        "SELECT id FROM conversations WHERE username = ? ORDER BY timestamp DESC LIMIT ?",
        ("alice", 15),
    )
    assert isinstance(cursor, FakeCursor)
    sql, params = cursor.calls[0]
    assert "?" not in sql
    assert "%s" in sql
    assert params == ("alice", 15)


def test_execute_uses_realdict_cursor(fake_psycopg2):
    conn = FakeConn()
    db._execute(conn, "DELETE FROM workbooks WHERE id = ? AND username = ?", ("wb1", "alice"))
    # cursor_factory was passed through to conn.cursor
    assert conn._cursor is not None


# ── De pool (#508): één verbinding per aanroep openen kostte TCP, TLS en authenticatie per verzoek ──


def test_opeenvolgende_aanroepen_hergebruiken_een_verbinding(verbindingen):
    db.is_token_revoked("a", "u", 0)
    db.is_token_revoked("b", "u", 0)
    db.list_conversations("alice")
    assert len(verbindingen) == 1


def test_een_leesactie_laat_geen_transactie_open(verbindingen):
    """psycopg2 opent bij de eerste query een transactie; die gaat met een rollback dicht vóór hergebruik."""
    db.is_token_revoked("a", "u", 0)
    assert verbindingen[0].rollbacks == 1
    assert verbindingen[0].closed == 0


def test_een_mislukte_aanroep_geeft_de_verbinding_terug(verbindingen):
    """Een fout waarna de verbinding nog open is (een SQL-fout), gaat naar de aanroeper, zonder herhaling (#764)."""
    db.is_token_revoked("a", "u", 0)
    verbindingen[0].faalt = True
    with pytest.raises(RuntimeError):
        db.is_token_revoked("b", "u", 0)
    # Kapot: dicht en niet hergebruikt; de volgende aanroep krijgt een nieuwe.
    assert verbindingen[0].closed == 1
    db.is_token_revoked("c", "u", 0)
    assert len(verbindingen) == 2


def test_close_sluit_de_open_verbindingen(verbindingen):
    db.is_token_revoked("a", "u", 0)
    db.close()
    assert verbindingen[0].closed == 1
    db.is_token_revoked("b", "u", 0)
    assert len(verbindingen) == 2


def test_niet_meer_verbindingen_dan_de_poolgrootte():
    """Boven de grens wacht een aanroep op een vrije verbinding in plaats van er een bij te openen."""
    gemaakt = []

    def connect():
        gemaakt.append(FakeConn())
        return gemaakt[-1]

    pool = db._Pool(connect, size=1)
    eerste_binnen, laat_los, tweede_binnen = threading.Event(), threading.Event(), threading.Event()

    def houdt_vast():
        with pool.connection():
            eerste_binnen.set()
            laat_los.wait(timeout=5)

    def wacht():
        with pool.connection():
            tweede_binnen.set()

    eerste = threading.Thread(target=houdt_vast)
    eerste.start()
    assert eerste_binnen.wait(timeout=5)
    tweede = threading.Thread(target=wacht)
    tweede.start()
    assert not tweede_binnen.wait(timeout=0.2)
    laat_los.set()
    assert tweede_binnen.wait(timeout=5)
    eerste.join()
    tweede.join()
    assert len(gemaakt) == 1


# #683: de URI uit het secret noemt geen sslmode, en psycopg2 viel dan stil terug op `prefer`.
@pytest.mark.parametrize(
    ("uri", "extra"),
    [
        ("postgresql://app@db:5432/app", {"sslmode": "require"}),
        ("postgresql://app@db:5432/app?sslmode=verify-full", {}),
        ("postgresql://app@localhost/app?sslmode=disable", {}),
    ],
)
def test_de_verbinding_vraagt_tls_tenzij_de_uri_zelf_een_sslmode_noemt(fake_psycopg2, monkeypatch, uri, extra):
    gezien = []
    fake_psycopg2.connect = lambda dsn, **kwargs: gezien.append((dsn, kwargs)) or types.SimpleNamespace()
    monkeypatch.setenv("POSTGRES_URI", uri)

    db._connect()

    ((dsn, kwargs),) = gezien
    assert dsn == uri
    assert {k: v for k, v in kwargs.items() if k == "sslmode"} == extra


# ── #764: na een herstart of failover van PostgreSQL lagen er dode verbindingen in de pool ──


def _vrije_verbindingen(n):
    """Zet n verbindingen in de pool: n aanroepen tegelijk, dan geven ze ze terug."""
    with contextlib.ExitStack() as stapel:
        for _ in range(n):
            stapel.enter_context(db._connection())


def test_een_dode_vrije_verbinding_wordt_vervangen_voordat_de_aanroeper_iets_merkt(verbindingen):
    _vrije_verbindingen(3)
    for conn in verbindingen:
        conn.dood = True

    assert db.is_token_revoked("a", "u", 0) is False
    assert len(verbindingen) == 4
    # Drie aanroepen tegelijk krijgen elk een vrije verbinding: de vervanger en twee dode, die op hun beurt vervangen worden.
    with contextlib.ExitStack() as stapel:
        geleend = [stapel.enter_context(db._connection()) for _ in range(3)]
        for conn in geleend:
            assert db._execute(conn, "SELECT 1 FROM revoked_tokens WHERE token_hash = ?", ("b",)).fetchone() is None

    assert len(verbindingen) == 6
    assert all(conn.closed for conn in verbindingen[:3])
    assert not any(conn.closed for conn in verbindingen[3:])


def test_een_verse_verbinding_die_faalt_wordt_niet_herhaald(verbindingen, fake_psycopg2):
    """Is ook een nieuwe verbinding meteen dood, dan is de database echt weg: dat hoort de aanroeper."""

    def connect(uri, **kwargs):
        conn = FakeConn()
        conn.dood = True
        verbindingen.append(conn)
        return conn

    fake_psycopg2.connect = connect
    with pytest.raises(RuntimeError, match="server closed"):
        db.is_token_revoked("a", "u", 0)
    assert len(verbindingen) == 1


def test_alleen_het_eerste_statement_wordt_herhaald(verbindingen):
    """Na een geslaagd statement kan er al iets in de transactie staan: dan geen nieuwe poging."""
    _vrije_verbindingen(1)
    with pytest.raises(RuntimeError, match="server closed"), db._connection() as conn:
        db._execute(conn, "SELECT 1")
        conn.conn.dood = True
        db._execute(conn, "UPDATE conversations SET title = ?", ("x",))
    assert len(verbindingen) == 1


def test_commit_gaat_naar_de_vervangende_verbinding(verbindingen):
    _vrije_verbindingen(1)
    verbindingen[0].dood = True
    with db._connection() as conn:
        db._execute(conn, "INSERT INTO revoked_tokens VALUES (?)", ("a",))
        conn.commit()
    assert verbindingen[0].commits == 0
    assert verbindingen[1].commits == 1


def test_een_nieuwe_verbinding_krijgt_een_connect_timeout_en_keepalives(fake_psycopg2, monkeypatch):
    gezien = []
    fake_psycopg2.connect = lambda dsn, **kwargs: gezien.append(kwargs) or types.SimpleNamespace()

    db._connect()
    monkeypatch.setenv("POSTGRES_URI", "postgresql://app@db/app?connect_timeout=20")
    db._connect()

    assert gezien[0]["connect_timeout"] == 5
    assert gezien[0]["keepalives"] == 1
    assert gezien[0]["keepalives_idle"] == 30
    # Wat de URI zelf zet, blijft van de URI.
    assert "connect_timeout" not in gezien[1]
    assert gezien[1]["keepalives"] == 1


# ── #1313: de herlaadvlag op het Postgres-pad, met de SQL echt uitgevoerd ──


class _SqliteCursor:
    """Een psycopg2-cursor die de SQL echt uitvoert, op SQLite: `%s` wordt weer `?`; met `cursor_factory` komen de
    rijen als dict, zoals bij RealDictCursor. De twee slot-queries van de migratie gaan naar één gedeeld slot."""

    def __init__(self, conn, als_dict):
        self.conn, self.als_dict, self.rij, self._cursor, self.rowcount = conn, als_dict, None, None, -1

    def execute(self, sql, params=()):
        self.conn.driver.statements.append(sql)
        if "pg_try_advisory_lock" in sql:
            gekregen = self.conn.driver.slot.acquire(blocking=False)
            self.conn.driver.log.append("slot" if gekregen else "wacht")
            self.rij = (gekregen,)
            return
        if "pg_advisory_unlock" in sql:
            self.conn.driver.log.append("los")
            self.conn.driver.slot.release()
            self.rij = (True,)
            return
        self._cursor = self.conn.sqlite.execute(sql.replace("%s", "?"), params)
        self.rowcount = self._cursor.rowcount

    def _rij(self, rij):
        return dict(rij) if rij is not None and self.als_dict else rij

    def fetchone(self):
        if self._cursor is None:
            return self.rij
        return self._rij(self._cursor.fetchone())

    def fetchall(self):
        return [] if self._cursor is None else [self._rij(r) for r in self._cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())

    def close(self):
        pass


class _SqliteVerbinding:
    def __init__(self, driver):
        import sqlite3

        self.driver, self.closed = driver, 0
        self.sqlite = sqlite3.connect(driver.pad, check_same_thread=False, timeout=30)
        self.sqlite.row_factory = sqlite3.Row
        self.sqlite.execute("PRAGMA synchronous=OFF")  # geen fsync per commit: zie `sqlite_zonder_fsync` in conftest

    def cursor(self, cursor_factory=None):
        return _SqliteCursor(self, als_dict=cursor_factory is not None)

    def commit(self):
        self.sqlite.commit()

    def rollback(self):
        self.sqlite.rollback()

    def close(self):
        self.closed = 1
        self.sqlite.close()


@pytest.fixture
def postgres_op_sqlite(fake_psycopg2, tmp_path, monkeypatch):
    """Het Postgres-pad van persistence/db.py (pool, `%s`, dict-rijen, migratieslot) met een driver die op één
    SQLite-bestand werkt: de DDL uit `_SCHEMA` en de SQL van de herlaadvlag lopen echt. `_migrate` niet: die leest
    `information_schema`, dat SQLite niet kent; een nieuwe tabel heeft geen migratie nodig."""
    driver = types.SimpleNamespace(pad=str(tmp_path / "pg.db"), statements=[], log=[], slot=threading.Lock())
    fake_psycopg2.connect = lambda uri, **kwargs: _SqliteVerbinding(driver)
    monkeypatch.setattr(db, "_migrate", lambda conn: None)
    monkeypatch.setattr(db, "_MIGRATIE_POLL_S", 0.01)
    yield driver
    db.close()


def test_de_herlaadvlag_op_postgres_ziet_een_andere_pod(postgres_op_sqlite):
    """Zoals tests/test_herlaad.py op SQLite: markeren, het procesgeheugen (store, recepten, de pool) leeg, teruglezen."""
    import pandas as pd

    from agent import recepten
    from tools import herlaad, store

    db.init_db()
    key = "duo:p01hoinges:0"
    store.put(key, pd.DataFrame({"a": [1]}), store.KeyMeta(bron="duo", dataset="p01hoinges"))
    herlaad.markeer("alice", key)

    db.close()  # een andere pod: eigen verbindingen, eigen geheugen; alleen de database is gedeeld
    store.clear()
    recepten._live.clear()
    store.put(key, pd.DataFrame({"a": [1]}), store.KeyMeta(bron="duo", dataset="p01hoinges"))

    assert herlaad.herladen_op("alice", key) is not None
    assert herlaad.herladen_op("bob", key) is None
    herlaadsql = [s for s in postgres_op_sqlite.statements if "herlaadvlaggen" in s]
    assert any(s.startswith("INSERT INTO herlaadvlaggen") for s in herlaadsql)
    assert all("?" not in s for s in herlaadsql)


def test_de_begrenzing_en_het_vergeten_op_postgres(postgres_op_sqlite, monkeypatch):
    from tools import herlaad

    db.init_db()
    monkeypatch.setattr(herlaad, "_MAX_MARKERINGEN", 2)
    klok = iter([100.0, 101.0, 102.0])
    monkeypatch.setattr(herlaad, "_nu", lambda: next(klok))
    for gebruiker, key in (("alice", "a:a:0"), ("alice", "a:a:1"), ("bob", "b:b:0")):
        herlaad.markeer(gebruiker, key)

    def vlaggen():
        with db._connection() as conn:
            return sorted(
                (r["sleutel"], r["key"]) for r in db._execute(conn, "SELECT sleutel, key FROM herlaadvlaggen")
            )

    alice, bob = db.herlaadvlag_sleutel("alice"), db.herlaadvlag_sleutel("bob")
    assert vlaggen() == sorted([(alice, "a:a:1"), (bob, "b:b:0")])
    herlaad.vergeet_gebruiker("alice")
    assert vlaggen() == [(bob, "b:b:0")]


def test_twee_gelijktijdige_init_db_aanroepen_zonder_fout(postgres_op_sqlite):
    """Twee pods die samen starten: de tweede wacht op het migratieslot, en geen van beide faalt."""
    fouten, klaar = [], threading.Barrier(2)

    def start():
        try:
            klaar.wait(timeout=5)
            db.init_db()
        except Exception as e:  # pragma: no cover - alleen bij een fout
            fouten.append(e)

    pods = [threading.Thread(target=start) for _ in range(2)]
    for pod in pods:
        pod.start()
    for pod in pods:
        pod.join(timeout=30)

    assert fouten == [] and not any(pod.is_alive() for pod in pods)
    assert postgres_op_sqlite.log.count("slot") == 2 and postgres_op_sqlite.log.count("los") == 2
    with db._connection() as conn:
        assert db._execute(conn, "SELECT COUNT(*) AS n FROM herlaadvlaggen").fetchone()["n"] == 0


# ── #1314: de wachtende recepten op het Postgres-pad, met de SQL echt uitgevoerd ──


def test_een_wachtend_recept_op_postgres_bewaart_een_andere_pod(postgres_op_sqlite):
    """Pod A onthoudt het recept, pod B (eigen verbindingen, leeg geheugen) slaat het gesprek op: het recept gaat mee."""
    from agent import recepten
    from tools import store

    db.init_db()
    bron = {"laad": ["get_cbs_data", {"dataset_id": "85423NED"}]}
    selectie = {"afgeleid_van": "cbs:85423NED", "tool": "query_data", "args": {"filters": {"a": 1}}}
    recepten.onthoud("alice", "cbs:85423NED", bron)
    recepten.onthoud("alice", "cbs:85423NED:ab", selectie)
    recepten.onthoud("bob", "cbs:85423NED:bob", bron)

    db.close()  # een andere pod
    store.clear()
    recepten._live.clear()
    recepten.bewaar("alice", "c1", [{"role": "assistant", "tools": [{"exportKey": "cbs:85423NED:ab"}]}])

    assert db.recipes_for("alice", "c1") == {"cbs:85423NED:ab": selectie, "cbs:85423NED": bron}
    assert recepten.voor("bob", "cbs:85423NED:ab") is None
    receptsql = [s for s in postgres_op_sqlite.statements if "wachtende_recepten" in s]
    assert any(s.startswith("INSERT INTO wachtende_recepten") for s in receptsql)
    assert all("?" not in s for s in receptsql)


def test_de_controlestap_de_begrenzing_en_het_vergeten_op_postgres(postgres_op_sqlite, monkeypatch):
    from agent import recepten

    db.init_db()
    monkeypatch.setattr(recepten, "_MAX_WACHTEND", 2)
    klok = iter([100.0, 101.0, 102.0, 103.0])
    monkeypatch.setattr(recepten, "_nu", lambda: next(klok))
    eigen = {"laad": ["get_cbs_data", {"dataset_id": "85354NED"}]}
    recepten.onthoud_controlestap("alice", "a:a:0", {"laad": ["x", {}]})
    recepten.onthoud("alice", "a:a:0", eigen)  # vervangt de controlestap
    recepten.onthoud("alice", "a:a:1", eigen)
    recepten.onthoud("bob", "b:b:0", eigen)  # a:a:0 is nu de oudste

    def rijen():
        with db._connection() as conn:
            return sorted(
                (r["sleutel"], r["data_key"])
                for r in db._execute(conn, "SELECT sleutel, data_key FROM wachtende_recepten")
            )

    alice, bob = db.wachtend_recept_sleutel("alice"), db.wachtend_recept_sleutel("bob")
    assert rijen() == sorted([(alice, "a:a:1"), (bob, "b:b:0")])
    assert recepten.voor("alice", "a:a:1") == eigen
    recepten.vergeet_gebruiker("alice")
    assert rijen() == [(bob, "b:b:0")]


def test_het_maximum_per_account_en_een_keer_lezen_bij_opslaan_op_postgres(postgres_op_sqlite, monkeypatch):
    """Boven het eigen maximum verliest alice haar oudste, bob niets; opslaan leest met één opdracht (zie
    tests/test_wachtende_recepten.py voor de begrenzing per PUT)."""
    from agent import recepten

    db.init_db()
    monkeypatch.setattr(recepten, "_MAX_WACHTEND_PER_GEBRUIKER", 2)
    klok = iter(float(t) for t in range(100, 110))
    monkeypatch.setattr(recepten, "_nu", lambda: next(klok))
    bron = {"laad": ["get_cbs_data", {"dataset_id": "85423NED"}]}
    recepten.onthoud("bob", "b:b:0", bron)
    for i in range(3):
        recepten.onthoud("alice", f"a:a:{i}", bron)

    postgres_op_sqlite.statements.clear()
    keys = ["a:a:0", "a:a:1", "a:a:2", "b:b:0", *(f"onbekend:{i}" for i in range(50))]
    recepten.bewaar("alice", "c1", [{"role": "assistant", "tools": [{"exportKey": k} for k in keys]}])

    lezen = [s for s in postgres_op_sqlite.statements if "wachtende_recepten" in s]
    assert len(lezen) == 1 and lezen[0].startswith("SELECT") and "?" not in lezen[0]
    assert db.recipes_for("alice", "c1") == {"a:a:1": bron, "a:a:2": bron}
    assert recepten.voor("bob", "b:b:0") == bron
