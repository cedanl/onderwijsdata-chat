"""De tabel beurtbewijs: per gebruiker, per gesprek en per tekst-hash, en weg met het gesprek (ADR-009, #875).

Sinds #987 draagt een rij ook de bronregels per key (`bronnen`), voor een vervolgantwoord na heropenen, en sinds #993
de stappen achter de figuren van de beurt (`figuren`), voor het rapport. De kolom `kaarten` is weg sinds #1044."""

import importlib
import sqlite3
import sys
import types
from contextlib import contextmanager

import pytest

_LINEAGE = {"cbs:85423NED": {"name": "get_cbs_data", "arguments": {"dataset_id": "85423NED"}}}
_REKEN = [{"tool": "compute_kpi", "argumenten": {"data_key": "cbs:85423NED"}, "resultaat": '{"waarde": 12.5}'}]
_BRONNEN = {
    "cbs:85423NED": [
        {
            "bron": "cbs",
            "dataset": "85423NED",
            "regel": "CBS · Leerlingen en studenten (85423NED), opgehaald op 03-11-2026",
        }
    ]
}
_FIGUREN = [
    {
        "id": "abc123def456",
        "tool": "create_plot",
        "arguments": {"data_key": "cbs:85423NED", "chart_type": "bar", "x": "PROVINCIE", "y": "AANTAL", "title": "T"},
        "titel": "T",
        "keys": ["cbs:85423NED"],
    }
]
_NU = "2026-11-03T10:00:00+00:00"


def _rij(**anders):
    return {
        "lineage": _LINEAGE,
        "rekenbewijs": _REKEN,
        "bronnen": _BRONNEN,
        "figuren": _FIGUREN,
        "created_at": _NU,
        **anders,
    }


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    from persistence import db

    importlib.reload(db)
    db.init_db()
    return db


def test_een_rij_komt_terug_zoals_ze_bewaard_is(db):
    db.save_beurtbewijs("alice", "c1", {"h1": _rij()})

    assert db.beurtbewijs_voor("alice", "c1") == {"h1": _rij()}


def test_rijen_zijn_van_een_gebruiker_en_een_gesprek(db):
    db.save_beurtbewijs("alice", "c1", {"h1": _rij()})
    db.save_beurtbewijs("alice", "c2", {"h2": _rij()})
    db.save_beurtbewijs("bob", "c1", {"h3": _rij()})

    assert set(db.beurtbewijs_voor("alice", "c1")) == {"h1"}
    assert set(db.beurtbewijs_voor("bob", "c1")) == {"h3"}
    assert db.beurtbewijs_voor("carol", "c1") == {}
    assert db.beurtbewijs_hashes("alice", "c2") == ["h2"]


def test_opnieuw_bewaren_werkt_de_inhoud_bij_en_houdt_de_tijd_van_het_antwoord(db):
    db.save_beurtbewijs("alice", "c1", {"h1": _rij(bronnen={})})
    db.save_beurtbewijs("alice", "c1", {"h1": _rij(rekenbewijs=[], created_at="2030-01-01T00:00:00+00:00")})

    assert db.beurtbewijs_voor("alice", "c1") == {"h1": _rij(rekenbewijs=[])}


def test_een_rij_zonder_bronnen_bewaart_lege(db):
    """Een rij in het geheugen van vóór #987 (of een testrij) zonder `bronnen`: de kolom krijgt een leeg object."""
    rij = _rij()
    del rij["bronnen"]

    db.save_beurtbewijs("alice", "c1", {"h1": rij})

    assert db.beurtbewijs_voor("alice", "c1") == {"h1": _rij(bronnen={})}


def test_een_rij_zonder_figuren_bewaart_een_lege_lijst(db):
    """Een rij in het geheugen van vóór #993 zonder `figuren`: de kolom krijgt een lege lijst."""
    rij = _rij()
    del rij["figuren"]

    db.save_beurtbewijs("alice", "c1", {"h1": rij})

    assert db.beurtbewijs_voor("alice", "c1") == {"h1": _rij(figuren=[])}


def test_zonder_rijen_schrijft_niets(db):
    db.save_beurtbewijs("alice", "c1", {})

    assert db.beurtbewijs_voor("alice", "c1") == {}


@pytest.mark.parametrize("kolom", ["lineage", "bronnen", "figuren"])
def test_een_onleesbare_rij_wordt_overgeslagen(db, kolom):
    db.save_beurtbewijs("alice", "c1", {"goed": _rij(), "stuk": _rij()})
    conn = db._connect()
    conn.execute(f"UPDATE beurtbewijs SET {kolom} = 'geen json' WHERE tekst_hash = 'stuk'")
    conn.commit()
    conn.close()

    assert set(db.beurtbewijs_voor("alice", "c1")) == {"goed"}


def test_een_gesprek_verwijderen_verwijdert_zijn_rijen(db):
    db.upsert_conversation("alice", "c1", "Titel", 1000, [])
    db.save_beurtbewijs("alice", "c1", {"h1": _rij()})
    db.save_beurtbewijs("alice", "c2", {"h2": _rij()})
    db.save_beurtbewijs("bob", "c1", {"h3": _rij()})

    db.delete_conversation("alice", "c1")

    assert db.beurtbewijs_voor("alice", "c1") == {}
    with db._connection() as conn:
        over = db._execute(conn, "SELECT conv_id, username FROM beurtbewijs WHERE bronnen LIKE '%85423NED%'").fetchall()
    assert sorted(tuple(r) for r in over) == [("c1", "bob"), ("c2", "alice")]  # de bronregels gingen met de rij mee
    assert set(db.beurtbewijs_voor("alice", "c2")) == {"h2"}
    assert set(db.beurtbewijs_voor("bob", "c1")) == {"h3"}


def test_ruim_gesprek_op_telt_per_tabel(db):
    db.save_recipes("alice", "c1", {"k": {"laad": ["x", {}]}})
    db.save_beurtbewijs("alice", "c1", {"h1": _rij(), "h2": _rij()})

    with db._connection() as conn:
        aantallen = db.ruim_gesprek_op(conn, "alice", "c1")
        conn.commit()

    assert aantallen == {"data_recipes": 1, "beurtbewijs": 2}


def test_init_db_is_herhaalbaar(db):
    db.save_beurtbewijs("alice", "c1", {"h1": _rij()})
    db.init_db()
    db.init_db()

    assert set(db.beurtbewijs_voor("alice", "c1")) == {"h1"}


def test_een_bestaande_database_zonder_de_tabel_krijgt_hem(tmp_path, monkeypatch):
    pad = tmp_path / "oud.db"
    oud = sqlite3.connect(pad)
    oud.executescript("""
        CREATE TABLE conversations (
            id TEXT NOT NULL, username TEXT NOT NULL, title TEXT NOT NULL,
            timestamp INTEGER NOT NULL, messages TEXT NOT NULL, PRIMARY KEY (id, username)
        );
        CREATE TABLE schema_migrations (name TEXT PRIMARY KEY);
        INSERT INTO schema_migrations VALUES ('160_dedupe_legacy_conversations');
        INSERT INTO conversations VALUES ('c1', 'alice', 'Oud gesprek', 1700000000, '[]');
    """)
    oud.close()
    monkeypatch.setenv("DATABASE_PATH", str(pad))
    from persistence import db

    importlib.reload(db)
    db.init_db()

    assert db.beurtbewijs_voor("alice", "c1") == {}
    db.save_beurtbewijs("alice", "c1", {"h1": _rij()})
    assert set(db.beurtbewijs_voor("alice", "c1")) == {"h1"}


def test_een_bestaande_tabel_met_controle_verliest_de_kolom_en_houdt_de_rij(tmp_path, monkeypatch):
    """De kolom `controle` (#876) is weg (#983, besluit 09-11): de rij met haar hash blijft, voor de getalcontrole."""
    pad = tmp_path / "oud.db"
    oud = sqlite3.connect(pad)
    oud.executescript("""
        CREATE TABLE beurtbewijs (
            username TEXT NOT NULL, conv_id TEXT NOT NULL, tekst_hash TEXT NOT NULL, lineage TEXT NOT NULL,
            rekenbewijs TEXT NOT NULL, kaarten TEXT NOT NULL, controle TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL, PRIMARY KEY (username, conv_id, tekst_hash)
        );
        INSERT INTO beurtbewijs VALUES ('alice', 'c1', 'h1', '{}', '[]', '{}', '["melding"]', '2026-11-03T10:00:00+00:00');
    """)
    oud.close()
    monkeypatch.setenv("DATABASE_PATH", str(pad))
    from persistence import db

    importlib.reload(db)
    db.init_db()
    # Idempotent: een tweede start vindt de kolom niet meer en faalt niet.
    db.init_db()

    with sqlite3.connect(pad) as conn:
        kolommen = {r[1] for r in conn.execute("PRAGMA table_info(beurtbewijs)")}
    assert "controle" not in kolommen
    assert db.beurtbewijs_voor("alice", "c1") == {
        "h1": {
            "lineage": {},
            "rekenbewijs": [],
            "bronnen": {},
            "figuren": [],
            "created_at": "2026-11-03T10:00:00+00:00",
        }
    }


def test_een_bestaande_tabel_met_kaarten_verliest_de_kolom_en_houdt_de_rijen(tmp_path, monkeypatch):
    """#1044: niets las `kaarten` na #993 (een kaart gaat als figuur mee). De kolom gaat weg met haar waarden; de rijen,
    hun andere kolommen en de figuurstappen blijven. Een tweede start is een no-op, en een nieuwe rij past zonder kolom."""
    pad = tmp_path / "oud.db"
    oud = sqlite3.connect(pad)
    oud.executescript("""
        CREATE TABLE beurtbewijs (
            username TEXT NOT NULL, conv_id TEXT NOT NULL, tekst_hash TEXT NOT NULL, lineage TEXT NOT NULL,
            rekenbewijs TEXT NOT NULL, kaarten TEXT NOT NULL, bronnen TEXT NOT NULL DEFAULT '{}',
            figuren TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL, PRIMARY KEY (username, conv_id, tekst_hash)
        );
        INSERT INTO beurtbewijs VALUES ('alice', 'c1', 'h1', '{"k": {"name": "get_cbs_data"}}', '[{"r": 1}]',
            '{"k": {"data_key": "k", "location_col": "L", "value_col": "V"}}', '{"k": [{"regel": "r"}]}',
            '[{"id": "f1", "keys": ["k"]}]', '2026-11-03T10:00:00+00:00');
        INSERT INTO beurtbewijs VALUES ('bob', 'c2', 'h2', '{}', '[]', '{}', '{}', '[]', '2026-11-04T10:00:00+00:00');
    """)
    oud.close()
    monkeypatch.setenv("DATABASE_PATH", str(pad))
    from persistence import db

    importlib.reload(db)
    db.init_db()
    with sqlite3.connect(pad) as conn:
        na_eerste = list(conn.execute("SELECT * FROM beurtbewijs ORDER BY username"))
    db.init_db()

    with sqlite3.connect(pad) as conn:
        kolommen = [r[1] for r in conn.execute("PRAGMA table_info(beurtbewijs)")]
        na_tweede = list(conn.execute("SELECT * FROM beurtbewijs ORDER BY username"))
    assert "kaarten" not in kolommen
    assert na_tweede == na_eerste and len(na_tweede) == 2
    assert db.beurtbewijs_voor("alice", "c1") == {
        "h1": {
            "lineage": {"k": {"name": "get_cbs_data"}},
            "rekenbewijs": [{"r": 1}],
            "bronnen": {"k": [{"regel": "r"}]},
            "figuren": [{"id": "f1", "keys": ["k"]}],
            "created_at": "2026-11-03T10:00:00+00:00",
        }
    }
    db.save_beurtbewijs("alice", "c1", {"h3": _rij()})
    assert db.beurtbewijs_voor("alice", "c1")["h3"] == _rij()


def test_een_bestaande_tabel_zonder_bronnen_krijgt_de_kolom_en_houdt_de_rij(tmp_path, monkeypatch):
    """#987: een rij van vóór de kolom leest terug met lege bronregels; daarna kan ze ze krijgen. Idempotent."""
    pad = tmp_path / "oud.db"
    oud = sqlite3.connect(pad)
    oud.executescript("""
        CREATE TABLE beurtbewijs (
            username TEXT NOT NULL, conv_id TEXT NOT NULL, tekst_hash TEXT NOT NULL, lineage TEXT NOT NULL,
            rekenbewijs TEXT NOT NULL, kaarten TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY (username, conv_id, tekst_hash)
        );
        INSERT INTO beurtbewijs VALUES ('alice', 'c1', 'h1', '{}', '[]', '{}', '2026-11-03T10:00:00+00:00');
    """)
    oud.close()
    monkeypatch.setenv("DATABASE_PATH", str(pad))
    from persistence import db

    importlib.reload(db)
    db.init_db()
    db.init_db()

    assert db.beurtbewijs_voor("alice", "c1")["h1"]["bronnen"] == {}
    db.save_beurtbewijs("alice", "c1", {"h1": _rij()})
    assert db.beurtbewijs_voor("alice", "c1")["h1"] == _rij()


def test_een_bestaande_tabel_zonder_figuren_krijgt_de_kolom_en_houdt_de_rij(tmp_path, monkeypatch):
    """#993: een rij van vóór de kolom leest terug zonder figuurstappen; daarna kan ze ze krijgen. Idempotent."""
    pad = tmp_path / "oud.db"
    oud = sqlite3.connect(pad)
    oud.executescript("""
        CREATE TABLE beurtbewijs (
            username TEXT NOT NULL, conv_id TEXT NOT NULL, tekst_hash TEXT NOT NULL, lineage TEXT NOT NULL,
            rekenbewijs TEXT NOT NULL, kaarten TEXT NOT NULL, bronnen TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL, PRIMARY KEY (username, conv_id, tekst_hash)
        );
        INSERT INTO beurtbewijs VALUES ('alice', 'c1', 'h1', '{}', '[]', '{}', '{}', '2026-11-03T10:00:00+00:00');
    """)
    oud.close()
    monkeypatch.setenv("DATABASE_PATH", str(pad))
    from persistence import db

    importlib.reload(db)
    db.init_db()
    db.init_db()

    assert db.beurtbewijs_voor("alice", "c1")["h1"]["figuren"] == []
    db.save_beurtbewijs("alice", "c1", {"h1": _rij()})
    assert db.beurtbewijs_voor("alice", "c1")["h1"] == _rij()


class _Cursor:
    def __init__(self, log):
        self.log = log

    def execute(self, sql, params=()):
        self.log.append((sql, params))

    def fetchone(self):
        return (1,)

    def close(self):
        pass


class _Conn:
    def __init__(self):
        self.log: list[tuple] = []

    def cursor(self, cursor_factory=None):
        return _Cursor(self.log)

    def commit(self):
        pass

    def close(self):
        pass


@pytest.fixture
def postgres(monkeypatch):
    """Een stand-in voor de (optionele) driver: elke verbinding is dezelfde _Conn."""
    import persistence.db as db

    extras = types.ModuleType("psycopg2.extras")
    vars(extras).update(RealDictCursor=object)
    psycopg2 = types.ModuleType("psycopg2")
    vars(psycopg2).update(extras=extras)
    monkeypatch.setitem(sys.modules, "psycopg2", psycopg2)
    monkeypatch.setitem(sys.modules, "psycopg2.extras", extras)
    monkeypatch.setattr(db, "_USE_POSTGRES", True)
    conn = _Conn()
    monkeypatch.setattr(db, "_connect", lambda: conn)
    # Een pool van een eerdere test houdt diens verbinding vast.
    monkeypatch.setattr(db, "_pool", None)
    return conn


def test_postgres_maakt_de_tabel_met_dezelfde_ddl_aan(postgres):
    """De Postgres-tak van init_db voert dezelfde DDL uit als SQLite (#825), met CREATE TABLE IF NOT EXISTS."""
    import persistence.db as db

    db.init_db()

    statements = [" ".join(sql.split()) for sql, _ in postgres.log]
    assert " ".join(db._BEURTBEWIJS_TABLE.split()) in statements
    assert db._BEURTBEWIJS_TABLE in db._SCHEMA
    assert db._BEURTBEWIJS_TABLE.lstrip().startswith("CREATE TABLE IF NOT EXISTS beurtbewijs")
    assert "PRIMARY KEY (username, conv_id, tekst_hash)" in " ".join(db._BEURTBEWIJS_TABLE.split())


def test_postgres_haalt_de_kolom_controle_weg(postgres):
    """De kolom van #876 gaat weg (#983); `IF EXISTS`, dus veilig bij elke start."""
    import persistence.db as db

    db.init_db()

    statements = [" ".join(sql.split()) for sql, _ in postgres.log]
    assert "ALTER TABLE beurtbewijs DROP COLUMN IF EXISTS controle" in statements
    assert "controle" not in db._BEURTBEWIJS_TABLE


def test_postgres_haalt_de_kolom_kaarten_weg(postgres):
    """#1044: net als `controle`, met `IF EXISTS`, dus veilig bij elke start en met twee replica's tegelijk."""
    import persistence.db as db

    db.init_db()

    statements = [" ".join(sql.split()) for sql, _ in postgres.log]
    assert "ALTER TABLE beurtbewijs DROP COLUMN IF EXISTS kaarten" in statements
    assert "kaarten" not in db._BEURTBEWIJS_TABLE


def test_postgres_voegt_de_kolom_bronnen_toe(postgres):
    """De kolom van #987; `IF NOT EXISTS` met een standaardwaarde, dus veilig bij elke start en met twee replica's."""
    import persistence.db as db

    db.init_db()

    statements = [" ".join(sql.split()) for sql, _ in postgres.log]
    assert "ALTER TABLE beurtbewijs ADD COLUMN IF NOT EXISTS bronnen TEXT NOT NULL DEFAULT '{}'" in statements
    assert "bronnen TEXT NOT NULL DEFAULT '{}'" in " ".join(db._BEURTBEWIJS_TABLE.split())


def test_postgres_voegt_de_kolom_figuren_toe(postgres):
    """De kolom van #993, net zo: `IF NOT EXISTS` met een lege lijst als standaard."""
    import persistence.db as db

    db.init_db()

    statements = [" ".join(sql.split()) for sql, _ in postgres.log]
    assert "ALTER TABLE beurtbewijs ADD COLUMN IF NOT EXISTS figuren TEXT NOT NULL DEFAULT '[]'" in statements
    assert "figuren TEXT NOT NULL DEFAULT '[]'" in " ".join(db._BEURTBEWIJS_TABLE.split())


def test_postgres_schrijft_met_parameters_en_een_upsert(postgres, monkeypatch):
    """De upsert gebruikt ON CONFLICT, dat SQLite en PostgreSQL allebei kennen, en %s-parameters op PostgreSQL."""
    import persistence.db as db

    @contextmanager
    def verbinding():
        yield postgres

    monkeypatch.setattr(db, "_connection", verbinding)

    db.save_beurtbewijs("alice", "c1", {"h1": _rij()})

    sql, params = postgres.log[0]
    assert sql.startswith("INSERT INTO beurtbewijs") and "ON CONFLICT (username, conv_id, tekst_hash)" in sql
    # Negen kolommen sinds `hoofdgetal` (#1276).
    assert "?" not in sql and sql.count("%s") == 9
    assert "bronnen=excluded.bronnen" in sql and "figuren=excluded.figuren" in sql
    assert params[:3] == ("alice", "c1", "h1")
