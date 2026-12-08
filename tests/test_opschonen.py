"""Bewaartermijn en opschoning (#485, privacy M5): verlopen rijen verdwijnen, actieve blijven, niets bij een fout.

Termijnen (besluit 21-10-2026): gesprekken met alles wat erbij hoort en alle feedback 90 dagen na de laatste
activiteit, rapporten en dashboards 365 dagen nadat ze voor het laatst zijn opgeslagen of geopend. De tijden van de
rijen zet de test direct in SQLite, relatief aan één vast `NU`: de grens is expliciet, niet "nu" tijdens de run.
"""

import sqlite3
import time
from datetime import UTC, datetime, timedelta

import pytest

from core import config
from persistence import db, opschonen

NU = datetime(2026, 10, 21, 3, 30, tzinfo=UTC)
_DAG = 24 * 3600


def _epoch(dagen_geleden: float) -> int:
    return int((NU - timedelta(days=dagen_geleden)).timestamp())


def _iso(dagen_geleden: float) -> str:
    return (NU - timedelta(days=dagen_geleden)).isoformat(timespec="seconds")


@pytest.fixture
def pad(tmp_path, monkeypatch):
    pad = tmp_path / "test.db"
    monkeypatch.setenv("DATABASE_PATH", str(pad))
    db.init_db()
    return pad


def _sql(pad, sql: str, params: tuple = ()) -> list[tuple]:
    conn = sqlite3.connect(pad)
    try:
        rijen = conn.execute(sql, params).fetchall()
        conn.commit()
        return rijen
    finally:
        conn.close()


def _alles(pad) -> dict[str, list[tuple]]:
    """Elke rij van elke tabel die de opschoning raakt, gesorteerd: om te zien dat er niets veranderde."""
    return {soort: sorted(_sql(pad, f"SELECT * FROM {soort}"), key=repr) for soort in opschonen.SOORTEN}


def _gesprek(
    pad, user: str, conv: str, dagen_geleden: float, recepten: tuple[str, ...] = (), beurten: tuple[str, ...] = ()
) -> None:
    db.upsert_conversation(user, conv, f"Gesprek {conv}", _epoch(dagen_geleden), [{"role": "user", "content": "x"}])
    db.save_recipes(user, conv, {k: {"laad": ["get_rio_data", {"resource": k}]} for k in recepten})
    _bewijs(pad, user, conv, beurten, dagen_geleden)
    _sql(
        pad,
        "UPDATE data_recipes SET created_at = ? WHERE username = ? AND conv_id = ?",
        (_iso(dagen_geleden), user, conv),
    )


def _bewijs(pad, user: str, conv: str, hashes: tuple[str, ...], dagen_geleden: float) -> None:
    """Bewijsrijen van een gesprek (ADR-009), met de tijd van hun antwoord `dagen_geleden`."""
    bronnen = {"k": [{"bron": "duo", "dataset": "p01hoinges", "regel": f"DUO · {user}-{conv}"}]}  # #987
    figuren = [{"id": f"{user}-{conv}", "tool": "create_plot", "arguments": {}, "titel": "", "keys": ["k"]}]  # #993
    rij = {
        "lineage": {},
        "rekenbewijs": [],
        "bronnen": bronnen,
        "figuren": figuren,
        "created_at": _iso(dagen_geleden),
    }
    db.save_beurtbewijs(user, conv, dict.fromkeys(hashes, rij))


def _werkboek(pad, user: str, wb: str, dagen_geleden: float) -> None:
    db.upsert_workbook(user, wb, f"Rapport {wb}", "", html_content="<p>x</p>", created_at="2026-01-01T00:00:00Z")
    _sql(
        pad, "UPDATE workbooks SET laatst_gebruikt = ? WHERE id = ? AND username = ?", (_epoch(dagen_geleden), wb, user)
    )


def _ids(pad, sql: str) -> set:
    return {r if len(r) > 1 else r[0] for r in _sql(pad, sql)}


def _grenzen():
    return opschonen.grenzen(opschonen.termijnen(), NU)


# ── Termijnen en hun veiligheidsgrens ──


def test_standaardtermijnen_zijn_90_en_365_dagen():
    assert opschonen.termijnen() == opschonen.Termijnen(gesprekken=90, rapporten=365)


def test_termijnen_komen_uit_de_config(monkeypatch):
    monkeypatch.setattr(config, "BEWAARTERMIJN_GESPREKKEN_DAGEN", "30")
    monkeypatch.setattr(config, "BEWAARTERMIJN_RAPPORTEN_DAGEN", "180")
    assert opschonen.termijnen() == opschonen.Termijnen(gesprekken=30, rapporten=180)


@pytest.mark.parametrize("waarde", ["6", "0", "-90", "", " ", "negentig", "90.5", "1e3", None])
def test_een_ongeldige_of_te_korte_termijn_wordt_geweigerd(waarde):
    with pytest.raises(opschonen.OngeldigeTermijn):
        opschonen.termijnen(gesprekken=waarde, rapporten="365")
    with pytest.raises(opschonen.OngeldigeTermijn):
        opschonen.termijnen(gesprekken="90", rapporten=waarde)


def test_zeven_dagen_is_de_kortste_termijn():
    assert opschonen.termijnen(gesprekken="7", rapporten=" 7 ") == opschonen.Termijnen(7, 7)


def test_de_grens_ligt_de_termijn_voor_nu():
    g = _grenzen()
    assert g.gesprekken == datetime(2026, 7, 23, 3, 30, tzinfo=UTC)
    assert g.rapporten == datetime(2025, 10, 21, 3, 30, tzinfo=UTC)


def test_nu_zonder_tijdzone_wordt_geweigerd():
    with pytest.raises(ValueError):
        opschonen.grenzen(opschonen.termijnen(), datetime(2026, 10, 21))


# ── Gesprekken en wat erbij hoort ──


def test_verlopen_gesprek_verdwijnt_met_zijn_recepten_een_actief_blijft(pad):
    _gesprek(pad, "anna", "oud", 91, recepten=("cbs:oud",))
    _gesprek(pad, "anna", "nieuw", 89, recepten=("cbs:nieuw",))
    _gesprek(pad, "bert", "oud", 10, recepten=("cbs:bert",))  # zelfde id, ander account: actief

    aantallen = opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT username, id FROM conversations") == {("anna", "nieuw"), ("bert", "oud")}
    assert _ids(pad, "SELECT data_key FROM data_recipes") == {"cbs:nieuw", "cbs:bert"}
    assert aantallen["conversations"] == 1
    assert aantallen["data_recipes"] == 1


def test_de_grens_zelf_telt_als_actief(pad):
    grens = int(_grenzen().gesprekken.timestamp())
    db.upsert_conversation("anna", "op-de-grens", "x", grens, [])
    db.upsert_conversation("anna", "seconde-ervoor", "x", grens - 1, [])

    opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT id FROM conversations") == {"op-de-grens"}


def test_recept_van_een_verlopen_gesprek_gaat_mee_ook_als_het_recept_jonger_is(pad):
    _gesprek(pad, "anna", "oud", 120, recepten=("k",))
    _sql(pad, "UPDATE data_recipes SET created_at = ?", (_iso(1),))  # bijv. een klok die verschilde

    opschonen.schoon_op(_grenzen())

    assert _sql(pad, "SELECT * FROM data_recipes") == []


def test_wees_recepten_gaan_pas_na_de_termijn(pad):
    """Een recept zonder gesprek: oud is een wees, jong hoort bij een gesprek dat nog wordt opgeslagen."""
    db.save_recipes("anna", "nooit-opgeslagen-oud", {"oud": {"laad": ["x", {}]}})
    db.save_recipes("anna", "wordt-nog-opgeslagen", {"jong": {"laad": ["x", {}]}})
    _sql(pad, "UPDATE data_recipes SET created_at = ? WHERE data_key = 'oud'", (_iso(91),))
    _sql(pad, "UPDATE data_recipes SET created_at = ? WHERE data_key = 'jong'", (_iso(0),))

    opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT data_key FROM data_recipes") == {"jong"}


def test_bewijsrijen_gaan_met_hun_verlopen_gesprek_mee_ook_als_ze_jonger_zijn(pad):
    _gesprek(pad, "anna", "oud", 120, beurten=("h1", "h2"))
    _gesprek(pad, "anna", "nieuw", 5, beurten=("h3",))
    _gesprek(pad, "bert", "oud", 10, beurten=("h4",))  # zelfde id, ander account: actief
    _sql(pad, "UPDATE beurtbewijs SET created_at = ? WHERE tekst_hash = 'h1'", (_iso(1),))

    aantallen = opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT username, tekst_hash FROM beurtbewijs") == {("anna", "h3"), ("bert", "h4")}
    assert aantallen["beurtbewijs"] == 2
    # De bronregels staan in de rij zelf (#987): die van het verlopen gesprek zijn mee weg.
    assert not any("anna-oud" in bronnen for bronnen in _ids(pad, "SELECT bronnen FROM beurtbewijs"))
    assert not any("anna-oud" in figuren for figuren in _ids(pad, "SELECT figuren FROM beurtbewijs"))


def test_wees_bewijsrijen_gaan_pas_na_de_termijn(pad):
    """Een rij zonder gesprek: oud is een wees, jong hoort bij een gesprek dat nog wordt opgeslagen."""
    _bewijs(pad, "anna", "nooit-opgeslagen-oud", ("oud",), 91)
    _bewijs(pad, "anna", "wordt-nog-opgeslagen", ("jong",), 0)

    opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT tekst_hash FROM beurtbewijs") == {"jong"}


def test_een_oude_bewijsrij_van_een_actief_gesprek_blijft(pad):
    _gesprek(pad, "anna", "c1", 5, beurten=("h1",))
    _sql(pad, "UPDATE beurtbewijs SET created_at = ?", (_iso(400),))

    opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT tekst_hash FROM beurtbewijs") == {"h1"}


def test_oud_recept_van_een_actief_gesprek_blijft(pad):
    _gesprek(pad, "anna", "c1", 5, recepten=("k",))
    _sql(pad, "UPDATE data_recipes SET created_at = ?", (_iso(400),))

    opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT data_key FROM data_recipes") == {"k"}


def test_een_gesprek_met_een_tijd_in_de_toekomst_ontloopt_de_termijn_niet(pad):
    """De tijd komt van de browser; een verkeerde klok mag een gesprek niet voor altijd actief houden."""
    db.upsert_conversation("anna", "c1", "x", int(time.time()) + 10 * 365 * _DAG, [])
    assert _sql(pad, "SELECT timestamp FROM conversations")[0][0] <= int(time.time())


# ── Feedback ──


def test_feedback_op_rapporten_en_algemene_feedback_na_90_dagen(pad):
    db.add_feedback("anna", "wb-1", "report", "Instroom hbo", {"contact": "anna@example.org"})
    db.add_feedback("anna", "wb-2", "report", "Uitval mbo", {"contact": "nog jong"})
    db.add_algemene_feedback("anna", "idee", "oud bericht", "/")
    db.add_algemene_feedback("anna", "idee", "nieuw bericht", "/")
    _sql(pad, "UPDATE feedback SET created_at = ? WHERE workbook_id = 'wb-1'", (_iso(91),))
    _sql(pad, "UPDATE feedback SET created_at = ? WHERE workbook_id = 'wb-2'", (_iso(89),))
    _sql(pad, "UPDATE algemene_feedback SET created_at = ? WHERE tekst = 'oud bericht'", (_iso(91),))
    _sql(pad, "UPDATE algemene_feedback SET created_at = ? WHERE tekst = 'nieuw bericht'", (_iso(89),))

    aantallen = opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT workbook_id FROM feedback") == {"wb-2"}
    assert _ids(pad, "SELECT tekst FROM algemene_feedback") == {"nieuw bericht"}
    assert (aantallen["feedback"], aantallen["algemene_feedback"]) == (1, 1)


# ── Rapporten en dashboards ──


def test_werkboek_verdwijnt_na_365_dagen_niet_na_90(pad):
    _werkboek(pad, "anna", "oud", 366)
    _werkboek(pad, "anna", "half-jaar", 200)
    _werkboek(pad, "anna", "nieuw", 1)

    aantallen = opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT id FROM workbooks") == {"half-jaar", "nieuw"}
    assert aantallen["workbooks"] == 1


def test_opslaan_en_openen_verlengen_een_werkboek(pad):
    _werkboek(pad, "anna", "opgeslagen", 400)
    _werkboek(pad, "anna", "geopend", 400)
    _werkboek(pad, "bert", "geopend", 400)  # zelfde id, ander account: niet aangeraakt
    voor = int(time.time())

    db.upsert_workbook("anna", "opgeslagen", "Nieuwe titel", "")
    db.werkboek_geopend("anna", "geopend")

    tijden = dict(_sql(pad, "SELECT username || '/' || id, laatst_gebruikt FROM workbooks"))
    assert tijden["anna/opgeslagen"] >= voor
    assert tijden["anna/geopend"] >= voor
    assert tijden["bert/geopend"] == _epoch(400)


def test_openen_via_de_api_verlengt_het_werkboek(pad, monkeypatch):
    import server
    from core import auth
    from tests.lokaal import LokaleTestClient

    monkeypatch.setattr(auth, "AUTH_ENABLED", False)  # iedereen is dan `gast`
    _werkboek(pad, auth.FALLBACK_USER, "wb1", 400)
    antwoord = LokaleTestClient(server.app).get("/api/workbooks/wb1")
    assert antwoord.status_code == 200
    assert _sql(pad, "SELECT laatst_gebruikt FROM workbooks")[0][0] >= int(time.time()) - 5


def test_een_bestaand_werkboek_krijgt_bij_de_migratie_nu_als_laatst_gebruikt(tmp_path, monkeypatch):
    """Van vóór #485 is niet bekend wanneer een werkboek is geopend: de termijn begint bij de migratie."""
    pad = tmp_path / "oud.db"
    monkeypatch.setenv("DATABASE_PATH", str(pad))
    _sql(
        pad,
        "CREATE TABLE workbooks (id TEXT NOT NULL, username TEXT NOT NULL, title TEXT NOT NULL, "
        "description TEXT NOT NULL DEFAULT '', messages TEXT, figures TEXT, instelling TEXT, html_content TEXT, "
        "dashboard_spec TEXT, created_at TEXT NOT NULL, PRIMARY KEY (id, username))",
    )
    _sql(pad, "INSERT INTO workbooks (id, username, title, created_at) VALUES ('w', 'anna', 'Oud', '2024-01-01')")
    voor = int(time.time())

    db.init_db()

    assert _sql(pad, "SELECT laatst_gebruikt FROM workbooks")[0][0] >= voor
    opschonen.schoon_op(opschonen.grenzen(opschonen.termijnen(), datetime.now(UTC)))
    assert _ids(pad, "SELECT id FROM workbooks") == {"w"}


# ── Korte staat: tokengebruik, intrekkingen en limiettellers (#1113) ──


def _dag(dagen_geleden: int) -> str:
    return (NU - timedelta(days=dagen_geleden)).date().isoformat()


def _korte_staat(pad) -> None:
    """Van elke tabel een verlopen en een levende rij."""
    for dagen, sleutel in ((63, "h1:oud"), (61, "h1:jong")):
        _sql(pad, "INSERT INTO tokengebruik (sleutel, dag, eenheden) VALUES (?, ?, 5)", (sleutel, _dag(dagen)))
    for tabel, kolom in (("revoked_tokens", "token_hash"), ("revoked_users", "user_hash")):
        extra = ", 0" if tabel == "revoked_users" else ""
        kolommen = f"{kolom}, expires_at{', revoked_before' if extra else ''}"
        for naam, verloopt in (("verlopen", _epoch(1)), ("levend", _epoch(-1))):
            _sql(pad, f"INSERT INTO {tabel} ({kolommen}) VALUES (?, ?{extra})", (naam, verloopt))
    for sleutel, verloopt in (("h1:verlopen", _epoch(0.01) * 1000), ("h1:levend", _epoch(-0.01) * 1000)):
        _sql(pad, "INSERT INTO rate_limit_hits (bucket, sleutel, verloopt) VALUES ('login', ?, ?)", (sleutel, verloopt))
    # SRAM-gebruikersinfo (#984): vervalt op expires_at, net als een sessie.
    for sleutel, verloopt in (("h1:verlopen", _epoch(0.01)), ("h1:levend", _epoch(-0.01))):
        _sql(
            pad,
            "INSERT INTO oidc_gebruikers (sleutel, gegevens, expires_at, gebruikt) VALUES (?, '{}', ?, 0)",
            (sleutel, verloopt),
        )


def test_tokengebruik_van_63_dagen_gaat_weg_en_dat_van_61_dagen_blijft(pad):
    _korte_staat(pad)

    aantallen = opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT sleutel FROM tokengebruik") == {"h1:jong"}
    assert aantallen["tokengebruik"] == 1


def test_verlopen_intrekkingen_en_limietpogingen_gaan_weg_levende_blijven(pad):
    _korte_staat(pad)

    aantallen = opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT token_hash FROM revoked_tokens") == {"levend"}
    assert _ids(pad, "SELECT user_hash FROM revoked_users") == {"levend"}
    assert _ids(pad, "SELECT sleutel FROM rate_limit_hits") == {"h1:levend"}
    assert _ids(pad, "SELECT sleutel FROM oidc_gebruikers") == {"h1:levend"}
    assert (aantallen["revoked_tokens"], aantallen["revoked_users"], aantallen["rate_limit_hits"]) == (1, 1, 1)
    assert aantallen["oidc_gebruikers"] == 1


def test_droog_telt_de_korte_staat_zonder_te_verwijderen(pad):
    _korte_staat(pad)
    voor = _alles(pad)

    geteld = opschonen.tel(_grenzen())

    assert _alles(pad) == voor
    assert {
        t: geteld[t] for t in ("tokengebruik", "revoked_tokens", "revoked_users", "rate_limit_hits")
    } == dict.fromkeys(("tokengebruik", "revoked_tokens", "revoked_users", "rate_limit_hits"), 1)


def test_de_opdrachtregel_noemt_de_aantallen_van_de_korte_staat(pad, capsys):
    _korte_staat(pad)

    assert opschonen.main([], nu=NU) == 0

    uitvoer = capsys.readouterr().out
    for tabel in ("tokengebruik", "revoked_tokens", "revoked_users", "rate_limit_hits"):
        assert f"{tabel}=1" in uitvoer


def _herlaadvlaggen(pad) -> None:
    """Een herlaadvlag (#1313) die 31 dagen niet is gezet, en een van 29 dagen."""
    for key, dagen in (("duo:oud:0", 31), ("duo:jong:0", 29)):
        _sql(
            pad,
            "INSERT INTO herlaadvlaggen (sleutel, key, dag, gewijzigd) VALUES ('h1:anna', ?, '01-01-2026', ?)",
            (key, _epoch(dagen) * 1000),
        )


def test_een_herlaadvlag_van_31_dagen_gaat_weg_en_een_van_29_dagen_blijft(pad):
    _herlaadvlaggen(pad)

    geteld = opschonen.tel(_grenzen())
    aantallen = opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT key FROM herlaadvlaggen") == {"duo:jong:0"}
    assert geteld["herlaadvlaggen"] == aantallen["herlaadvlaggen"] == 1
    assert db.HERLAADVLAG_DAGEN == 30


def test_de_opdrachtregel_noemt_de_herlaadvlaggen(pad, capsys):
    _herlaadvlaggen(pad)

    assert opschonen.main(["--droog"], nu=NU) == 0
    assert "herlaadvlaggen=1" in capsys.readouterr().out


def _wachtende_recepten(pad) -> None:
    """Een wachtend recept (#1314) dat 31 dagen niet is onthouden, en een van 29 dagen."""
    for key, dagen in (("duo:oud:0", 31), ("duo:jong:0", 29)):
        _sql(
            pad,
            "INSERT INTO wachtende_recepten (sleutel, data_key, recipe, gewijzigd) VALUES ('h1:anna', ?, '{}', ?)",
            (key, _epoch(dagen) * 1000),
        )


def test_een_wachtend_recept_van_31_dagen_gaat_weg_en_een_van_29_dagen_blijft(pad):
    _wachtende_recepten(pad)

    geteld = opschonen.tel(_grenzen())
    aantallen = opschonen.schoon_op(_grenzen())

    assert _ids(pad, "SELECT data_key FROM wachtende_recepten") == {"duo:jong:0"}
    assert geteld["wachtende_recepten"] == aantallen["wachtende_recepten"] == 1
    assert db.WACHTENDE_RECEPTEN_DAGEN == 30


def test_de_opdrachtregel_noemt_de_wachtende_recepten(pad, capsys):
    _wachtende_recepten(pad)

    assert opschonen.main(["--droog"], nu=NU) == 0
    assert "wachtende_recepten=1" in capsys.readouterr().out


# ── Droog, transactie en de opdrachtregel ──


def _gevuld(pad) -> None:
    """Van elke soort verlopen en actieve rijen, bij twee accounts."""
    _gesprek(pad, "anna", "oud", 100, recepten=("a1", "a2"), beurten=("h1", "h2"))
    _gesprek(pad, "anna", "nieuw", 3, recepten=("a3",), beurten=("h3",))
    _gesprek(pad, "bert", "oud", 300, recepten=("b1",), beurten=("h4",))
    db.save_recipes("bert", "wees", {"b2": {"laad": ["x", {}]}})
    _sql(pad, "UPDATE data_recipes SET created_at = ? WHERE data_key = 'b2'", (_iso(150),))
    _bewijs(pad, "bert", "wees", ("h5",), 150)
    db.add_feedback("anna", "wb", "report", "R", {"q": "a"})
    _sql(pad, "UPDATE feedback SET created_at = ?", (_iso(120),))
    db.add_algemene_feedback("bert", "", "tekst", "/")
    _werkboek(pad, "anna", "oud", 700)
    _werkboek(pad, "anna", "nieuw", 100)


def test_droog_telt_wat_de_echte_run_verwijdert_en_verwijdert_zelf_niets(pad):
    _gevuld(pad)
    voor = _alles(pad)

    geteld = opschonen.tel(_grenzen())

    assert _alles(pad) == voor
    verwijderd = opschonen.schoon_op(_grenzen())
    assert geteld == verwijderd
    assert verwijderd == {
        "conversations": 2,
        "data_recipes": 4,
        "beurtbewijs": 4,
        "feedback": 1,
        "algemene_feedback": 0,
        "workbooks": 1,
        "tokengebruik": 0,
        "revoked_tokens": 0,
        "revoked_users": 0,
        "oidc_gebruikers": 0,
        "rate_limit_hits": 0,
        "interne_fouten": 0,
        "herlaadvlaggen": 0,
        "wachtende_recepten": 0,
    }
    # Een tweede run vindt niets meer.
    assert set(opschonen.schoon_op(_grenzen()).values()) == {0}


def test_een_fout_halverwege_laat_alles_staan(pad, monkeypatch):
    _gevuld(pad)
    voor = _alles(pad)

    def kapot(*args):
        raise RuntimeError("database weg")

    monkeypatch.setattr(db, "ruim_gesprek_op", kapot)
    with pytest.raises(RuntimeError):
        opschonen.schoon_op(_grenzen())

    assert _alles(pad) == voor


def test_opdrachtregel_droog_en_echt(pad, capsys):
    _gevuld(pad)
    voor = _alles(pad)

    assert opschonen.main(["--droog"], nu=NU) == 0
    uitvoer = capsys.readouterr().out
    assert _alles(pad) == voor
    assert "droog" in uitvoer
    assert "conversations=2" in uitvoer
    assert "2026-07-23T03:30:00+00:00" in uitvoer  # de grens staat in de uitvoer
    assert "anna" not in uitvoer and "bert" not in uitvoer  # alleen aantallen

    assert opschonen.main([], nu=NU) == 0
    assert "conversations=2" in capsys.readouterr().out
    assert _ids(pad, "SELECT username, id FROM conversations") == {("anna", "nieuw")}


def test_opdrachtregel_verwijdert_niets_bij_een_foute_termijn(pad, monkeypatch, capsys):
    _gevuld(pad)
    voor = _alles(pad)
    monkeypatch.setattr(config, "BEWAARTERMIJN_GESPREKKEN_DAGEN", "3")

    assert opschonen.main([], nu=NU) == 2

    assert _alles(pad) == voor
    assert "BEWAARTERMIJN_GESPREKKEN_DAGEN" in capsys.readouterr().err


def test_opdrachtregel_meldt_een_databasefout_zonder_te_verwijderen(tmp_path, monkeypatch, capsys):
    """Een database zonder tabellen (bijv. een verkeerd pad): fout, exitcode 1, en de opschoning maakt niets aan."""
    pad = tmp_path / "leeg.db"
    monkeypatch.setenv("DATABASE_PATH", str(pad))

    assert opschonen.main([], nu=NU) == 1

    assert "mislukt" in capsys.readouterr().err
    assert _sql(pad, "SELECT name FROM sqlite_master") == []


# ── Postgres: hetzelfde werk in één transactie, met %s-parameters ──


class _Cursor:
    def __init__(self, conn):
        self.conn = conn
        self.rowcount = 0

    def execute(self, sql, params=()):
        if self.conn.faalt_op and self.conn.faalt_op in sql:
            raise RuntimeError("verbinding weg")
        self.conn.sql.append((sql, params))
        return self

    def fetchall(self):
        return (
            [{"id": "c1", "username": "anna"}] if self.conn.sql[-1][0].startswith("DELETE FROM conversations") else []
        )

    def fetchone(self):
        return {"n": 0}


class _Conn:
    def __init__(self):
        self.sql, self.commits, self.rollbacks, self.closed, self.faalt_op = [], 0, 0, 0, None

    def cursor(self, cursor_factory=None):
        return _Cursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = 1


@pytest.fixture
def postgres(monkeypatch):
    """Een stand-in voor de (optionele) driver: elke verbinding is dezelfde _Conn."""
    import sys
    from types import SimpleNamespace

    conn = _Conn()
    extras = SimpleNamespace(RealDictCursor=object)
    psycopg2 = SimpleNamespace(extras=extras, connect=lambda uri, **kwargs: conn)
    monkeypatch.setitem(sys.modules, "psycopg2", psycopg2)
    monkeypatch.setitem(sys.modules, "psycopg2.extras", extras)
    monkeypatch.setattr(db, "_USE_POSTGRES", True)
    monkeypatch.setattr(db, "_pool", None)
    monkeypatch.setenv("POSTGRES_URI", "postgresql://test")
    yield conn
    monkeypatch.setattr(db, "_pool", None)


def test_postgres_een_commit_en_postgres_parameters(postgres):
    opschonen.schoon_op(_grenzen())

    assert postgres.commits == 1
    statements = [sql for sql, _ in postgres.sql]
    assert all("?" not in sql for sql in statements)
    assert statements[0].startswith("DELETE FROM conversations") and "RETURNING id, username" in statements[0]
    # Het verwijderde gesprek: zijn recepten weg.
    assert any(s.startswith("DELETE FROM data_recipes WHERE username") for s in statements)
    assert not any("answer_feedback" in s for s in statements)
    for tabel in opschonen.SOORTEN:
        assert any(s.startswith(f"DELETE FROM {tabel}") for s in statements)


def test_postgres_een_fout_commit_niets(postgres):
    postgres.faalt_op = "DELETE FROM workbooks"
    with pytest.raises(RuntimeError):
        opschonen.schoon_op(_grenzen())
    assert postgres.commits == 0
    assert postgres.rollbacks >= 1


def test_postgres_droog_commit_niets_en_verwijdert_niets(postgres):
    opschonen.tel(_grenzen())
    assert postgres.commits == 0
    assert all(sql.startswith("SELECT COUNT(*)") for sql, _ in postgres.sql)
