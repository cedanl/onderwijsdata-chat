"""Gegevens per gebruiker: export, verwijderen en opschonen raken precies dezelfde tabellen, met dezelfde sleutel (AVG).

Characterization: deze tests leggen de uitkomst vast zoals die was vóór het tabelregister. De volgorde van de soorten,
de SQL-tekst, de sleutel per tabel (gebruikersnaam of pseudoniem, met zijn domein) en de opschoonvoorwaarden bij een vast
tijdstip. Een pseudoniem dat één byte verschuift, vindt de bestaande rijen niet meer terug: daarom staat er ook één
`h1:`-waarde letterlijk in.

Guard: het tabelregister (persistence/gebruikersgegevens.py) en de tabellen van een gemigreerde database zijn dezelfde,
in beide richtingen. Een nieuwe `CREATE TABLE` zonder registerregel laat `test_het_register_dekt_elke_tabel_van_het_schema`
falen; de tests daarna laten zien dat de vergelijking elke soort afwijking ook echt meldt.
"""

import dataclasses
import time
from datetime import UTC, datetime

import pytest

from agent.stream import Tokens
from core.pseudoniem import pseudoniem
from persistence import db, export, gebruikersgegevens, opschonen, verwijderen
from persistence.gebruikersgegevens import Tabel, Termijn

NU = datetime(2026, 10, 21, 3, 30, tzinfo=UTC)
_SECONDEN = 1792553400  # int(NU.timestamp())
_EXPORTTIJD = 1_800_000_000

_DELETES = [
    ("conversations", "DELETE FROM conversations WHERE username = ?"),
    ("workbooks", "DELETE FROM workbooks WHERE username = ?"),
    ("feedback", "DELETE FROM feedback WHERE username = ?"),
    ("algemene_feedback", "DELETE FROM algemene_feedback WHERE username = ?"),
    ("data_recipes", "DELETE FROM data_recipes WHERE username = ?"),
    ("beurtbewijs", "DELETE FROM beurtbewijs WHERE username = ?"),
    ("tokengebruik", "DELETE FROM tokengebruik WHERE sleutel = ?"),
    ("oidc_gebruiker", "DELETE FROM oidc_gebruikers WHERE sleutel = ?"),
    ("geavanceerd", "DELETE FROM geavanceerd WHERE sleutel = ?"),
    ("herlaadvlaggen", "DELETE FROM herlaadvlaggen WHERE sleutel = ?"),
    ("wachtende_recepten", "DELETE FROM wachtende_recepten WHERE sleutel = ?"),
]
_SOORTEN = [soort for soort, _ in _DELETES]

# Het domein van het pseudoniem per soort; `None`: de gebruikersnaam zelf is de sleutel.
_DOMEINEN = {
    "conversations": None,
    "workbooks": None,
    "feedback": None,
    "algemene_feedback": None,
    "data_recipes": None,
    "beurtbewijs": None,
    "tokengebruik": "tokengebruik",
    "oidc_gebruiker": "oidc_gebruiker",
    "geavanceerd": "geavanceerd",
    "herlaadvlaggen": "herlaadvlag",
    "wachtende_recepten": "wachtend_recept",
}

_VERLOPEN_STAAT = {
    "revoked_tokens": ("expires_at < ?", (_SECONDEN,)),
    "revoked_users": ("expires_at < ?", (_SECONDEN,)),
    "oidc_gebruikers": ("expires_at <= ?", (_SECONDEN,)),
    "rate_limit_hits": ("verloopt <= ?", (_SECONDEN * 1000,)),
    "tokengebruik": ("dag < ?", ("2026-08-20",)),
    "interne_fouten": ("tijd < ?", (_SECONDEN - 30 * 86400,)),
    "herlaadvlaggen": ("gewijzigd < ?", ((_SECONDEN - 30 * 86400) * 1000,)),
    "wachtende_recepten": ("gewijzigd < ?", ((_SECONDEN - 30 * 86400) * 1000,)),
}

_OPSCHONEN_SOORTEN = (
    "conversations",
    "data_recipes",
    "beurtbewijs",
    "feedback",
    "algemene_feedback",
    "workbooks",
    "tokengebruik",
    "revoked_tokens",
    "revoked_users",
    "oidc_gebruikers",
    "rate_limit_hits",
    "interne_fouten",
    "herlaadvlaggen",
    "wachtende_recepten",
)


def _zonder_actief_gesprek(tabel: str) -> str:
    return (
        f"NOT EXISTS (SELECT 1 FROM conversations c WHERE c.id = {tabel}.conv_id AND c.username = {tabel}.username "
        f"AND c.timestamp >= ?) AND (created_at < ? OR EXISTS (SELECT 1 FROM conversations c WHERE c.id = "
        f"{tabel}.conv_id AND c.username = {tabel}.username))"
    )


_GESPREK_GRENS_S = 1784777400  # NU min 90 dagen
_GESPREK_GRENS_ISO = "2026-07-23T03:30:00+00:00"
_VOORWAARDEN = {
    "conversations": ("timestamp < ?", (_GESPREK_GRENS_S,)),
    "data_recipes": (_zonder_actief_gesprek("data_recipes"), (_GESPREK_GRENS_S, _GESPREK_GRENS_ISO)),
    "beurtbewijs": (_zonder_actief_gesprek("beurtbewijs"), (_GESPREK_GRENS_S, _GESPREK_GRENS_ISO)),
    "feedback": ("created_at < ?", (_GESPREK_GRENS_ISO,)),
    "algemene_feedback": ("created_at < ?", (_GESPREK_GRENS_ISO,)),
    "workbooks": ("laatst_gebruikt < ?", (1761017400,)),  # NU min 365 dagen
    **_VERLOPEN_STAAT,
}


def _sleutel(soort: str, gebruiker: str) -> str:
    domein = _DOMEINEN[soort]
    return gebruiker if domein is None else pseudoniem(domein, gebruiker)


@pytest.fixture
def geheim(monkeypatch):
    monkeypatch.setenv("CHAT_SECRET", "test-geheim")


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    db.init_db()


@pytest.fixture
def queries(monkeypatch):
    """Elke (sql, params) die via `db._execute` gaat, in volgorde."""
    gezien: list[tuple[str, tuple]] = []
    echt = db._execute

    def spion(conn, sql, params=()):
        gezien.append((sql, tuple(params)))
        return echt(conn, sql, params)

    monkeypatch.setattr(db, "_execute", spion)
    return gezien


# ── Characterization: de uitkomst van vóór het register ─────────────────────────────────────────────────────────


def test_deletes_en_hun_volgorde():
    assert list(verwijderen.DELETES.items()) == _DELETES


def test_exportsoorten_en_hun_volgorde():
    assert list(export.SOORTEN) == _SOORTEN
    assert {soort: lezer.__name__ for soort, lezer in export.SOORTEN.items()} == {s: s for s in _SOORTEN}


def test_verlopen_staat_op_een_vast_tijdstip():
    assert db.verlopen_staat(NU) == _VERLOPEN_STAAT


def test_opschonen_soorten_en_voorwaarden():
    assert opschonen.SOORTEN == _OPSCHONEN_SOORTEN
    assert tuple(opschonen._PER_RIJ) == _OPSCHONEN_SOORTEN[3:]
    g = opschonen.grenzen(opschonen.Termijnen(gesprekken=90, rapporten=365), NU)
    assert opschonen._voorwaarden(g) == _VOORWAARDEN


def test_pseudoniemdomeinen_per_tabel(geheim):
    assert db.tokengebruik_sleutel("anna@hu.nl") == pseudoniem("tokengebruik", "anna@hu.nl")
    assert db.oidc_sleutel("anna@hu.nl") == pseudoniem("oidc_gebruiker", "anna@hu.nl")
    assert db.geavanceerd_sleutel("anna@hu.nl") == pseudoniem("geavanceerd", "anna@hu.nl")
    assert db.herlaadvlag_sleutel("anna@hu.nl") == pseudoniem("herlaadvlag", "anna@hu.nl")
    assert db.wachtend_recept_sleutel("anna@hu.nl") == pseudoniem("wachtend_recept", "anna@hu.nl")


def test_het_pseudoniem_van_tokengebruik_is_byte_gelijk(geheim):
    assert db.tokengebruik_sleutel("anna@hu.nl") == (
        "h1:69a3fd4dd7e97e71cdf953e5ca0f08abba7386fbddf5c13cc37c0627a0f337e8"
    )


def test_het_tokenbudget_boekt_onder_dezelfde_sleutel_als_export_en_verwijderen(geheim, database, monkeypatch):
    from core import tokenbudget

    monkeypatch.setattr(tokenbudget, "TOKENBUDGET_DAG", 100_000)
    tokenbudget.zet_gebruiker("anna@hu.nl")
    tokenbudget.boek(Tokens(invoer=1_000))
    with db._connection() as conn:
        sleutels = [r["sleutel"] for r in db._execute(conn, "SELECT sleutel FROM tokengebruik")]
    assert sleutels == [db.tokengebruik_sleutel("anna@hu.nl")]
    assert tokenbudget.gebruik("anna@hu.nl")[0] == 1_000


def test_verwijder_alles_geeft_elke_delete_zijn_sleutel(geheim, database, queries):
    assert verwijderen.verwijder_alles("anna@hu.nl") == dict.fromkeys(_SOORTEN, 0)
    assert queries == [(sql, (_sleutel(soort, "anna@hu.nl"),)) for soort, sql in _DELETES]


def test_de_export_leest_elke_soort_met_zijn_sleutel(geheim, database, queries, monkeypatch):
    db.upsert_conversation("anna@hu.nl", "c1", "Gesprek", 1, [{"role": "user", "content": "x"}])
    db.upsert_workbook("anna@hu.nl", "w1", "Rapport", "", created_at="2026-10-01T00:00:00+00:00")
    monkeypatch.setattr(time, "time", lambda: float(_EXPORTTIJD))
    queries.clear()
    "".join(export.export_json_chunks("anna@hu.nl", NU))
    anna = "anna@hu.nl"
    assert queries == [
        ("SELECT id FROM conversations WHERE username = ? ORDER BY timestamp DESC, id DESC", (anna,)),
        ("SELECT id, title, timestamp, messages FROM conversations WHERE id = ? AND username = ?", ("c1", anna)),
        ("SELECT id FROM workbooks WHERE username = ? ORDER BY created_at DESC, id DESC", (anna,)),
        (
            "SELECT id, title, description, instelling, created_at, messages, figures, html_content, dashboard_spec "
            "FROM workbooks WHERE id = ? AND username = ?",
            ("w1", anna),
        ),
        (
            "SELECT id, workbook_id, report_type, report_title, instelling, answers, created_at FROM feedback "
            "WHERE username = ? ORDER BY created_at, id",
            (anna,),
        ),
        (
            "SELECT id, soort, tekst, pagina, created_at FROM algemene_feedback WHERE username = ? "
            "ORDER BY created_at, id",
            (anna,),
        ),
        (
            "SELECT conv_id, data_key, recipe, created_at FROM data_recipes "
            "WHERE username = ? ORDER BY created_at, conv_id, data_key",
            (anna,),
        ),
        (
            "SELECT conv_id, tekst_hash, lineage, rekenbewijs, bronnen, figuren, hoofdgetal, created_at FROM beurtbewijs "
            "WHERE username = ? ORDER BY created_at, conv_id, tekst_hash",
            (anna,),
        ),
        (
            "SELECT dag, eenheden FROM tokengebruik WHERE sleutel = ? ORDER BY dag",
            (_sleutel("tokengebruik", anna),),
        ),
        (
            "SELECT gegevens, expires_at FROM oidc_gebruikers WHERE sleutel = ? AND expires_at > ?",
            (_sleutel("oidc_gebruiker", anna), _EXPORTTIJD),
        ),
        ("SELECT aan, gewijzigd FROM geavanceerd WHERE sleutel = ?", (_sleutel("geavanceerd", anna),)),
        (
            "SELECT key, dag, gewijzigd FROM herlaadvlaggen WHERE sleutel = ? ORDER BY gewijzigd, key",
            (_sleutel("herlaadvlaggen", anna),),
        ),
        (
            "SELECT data_key, recipe, gewijzigd FROM wachtende_recepten WHERE sleutel = ? ORDER BY gewijzigd, data_key",
            (_sleutel("wachtende_recepten", anna),),
        ),
    ]


# ── Guard: het register tegen het schema ────────────────────────────────────────────────────────────────────────


def _tabellen() -> dict[str, set[str]]:
    """Elke tabel van de database (behalve die van SQLite zelf) met haar kolommen."""
    with db._connection() as conn:
        namen = [
            r["name"]
            for r in db._execute(
                conn, "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        return {naam: {k["name"] for k in db._execute(conn, f"PRAGMA table_info({naam})")} for naam in namen}


def _afwijkingen(tabellen: dict[str, set[str]], register: dict[str, Tabel]) -> list[str]:
    """Wat niet klopt tussen de tabellen van de database en het register; leeg als alles klopt."""
    fouten = [f"{naam}: tabel zonder registerregel" for naam in sorted(tabellen.keys() - register.keys())]
    fouten += [f"{naam}: registerregel zonder tabel" for naam in sorted(register.keys() - tabellen.keys())]
    for naam in sorted(tabellen.keys() & register.keys()):
        kolommen, soort = tabellen[naam], register[naam].sleutelsoort
        if ("username" in kolommen) != (soort == "username"):
            fouten.append(f"{naam}: kolom username hoort precies bij sleutelsoort username, niet {soort}")
        if soort == "pseudoniem" and "sleutel" not in kolommen:
            fouten.append(f"{naam}: sleutelsoort pseudoniem zonder kolom sleutel")
    return fouten


def test_het_register_dekt_elke_tabel_van_het_schema(database):
    assert _afwijkingen(_tabellen(), gebruikersgegevens.TABELLEN) == []


def test_een_nieuwe_tabel_zonder_registerregel_valt_op(database):
    with db._connection() as conn:
        db._execute(conn, "CREATE TABLE nieuwe_tabel (username TEXT NOT NULL, notitie TEXT)")
        conn.commit()
    assert _afwijkingen(_tabellen(), gebruikersgegevens.TABELLEN) == ["nieuwe_tabel: tabel zonder registerregel"]


def test_een_registerregel_zonder_tabel_valt_op(database):
    weg = Tabel("bestaat_niet", "geen", Termijn("geen", toelichting="test"), reden="test")
    register = {**gebruikersgegevens.TABELLEN, weg.naam: weg}
    assert _afwijkingen(_tabellen(), register) == ["bestaat_niet: registerregel zonder tabel"]


def test_een_tabel_met_username_als_geen_gebruiker_geregistreerd_valt_op(database):
    feedback = gebruikersgegevens.TABELLEN["feedback"]
    fout = dataclasses.replace(feedback, sleutelsoort="geen", soort=None, export_sql=(), reden="test")
    register = {**gebruikersgegevens.TABELLEN, "feedback": fout}
    assert _afwijkingen(_tabellen(), register) == [
        "feedback: kolom username hoort precies bij sleutelsoort username, niet geen"
    ]


def test_een_pseudoniemtabel_zonder_kolom_sleutel_valt_op(database):
    tabellen = _tabellen()
    tabellen["geavanceerd"] = tabellen["geavanceerd"] - {"sleutel"}
    assert _afwijkingen(tabellen, gebruikersgegevens.TABELLEN) == [
        "geavanceerd: sleutelsoort pseudoniem zonder kolom sleutel"
    ]


def test_de_sleutelsoorten_per_tabel():
    per_soort = {
        sleutelsoort: {t.naam for t in gebruikersgegevens.REGISTER if t.sleutelsoort == sleutelsoort}
        for sleutelsoort in ("username", "pseudoniem", "geen")
    }
    assert per_soort == {
        "username": {"conversations", "workbooks", "feedback", "algemene_feedback", "data_recipes", "beurtbewijs"},
        "pseudoniem": {"tokengebruik", "oidc_gebruikers", "geavanceerd", "herlaadvlaggen", "wachtende_recepten"},
        "geen": {"revoked_tokens", "revoked_users", "rate_limit_hits", "interne_fouten", "schema_migrations"},
    }
    assert len(gebruikersgegevens.TABELLEN) == len(gebruikersgegevens.REGISTER)


def test_elk_pseudoniemdomein_is_eigen_en_gelijk_aan_dat_van_db(geheim):
    domeinen = [t.domein for t in gebruikersgegevens.REGISTER if t.domein]
    assert len(set(domeinen)) == len(domeinen) == 5
    assert {soort: tabel.domein for soort, tabel in gebruikersgegevens.PER_SOORT.items()} == _DOMEINEN
    for soort, tabel in gebruikersgegevens.PER_SOORT.items():
        assert tabel.sleutel("anna@hu.nl") == _sleutel(soort, "anna@hu.nl")


def test_elke_soort_heeft_een_lezer_en_elke_lezer_een_soort():
    assert set(export._LEZERS) == set(gebruikersgegevens.PER_SOORT) == set(export.SOORTEN)


def test_een_regel_per_gebruiker_zonder_soort_of_een_regel_zonder_gebruiker_zonder_reden_wordt_geweigerd():
    termijn = Termijn("geen", toelichting="test")
    with pytest.raises(ValueError, match="soort en export-SQL"):
        Tabel("x", "username", termijn)
    with pytest.raises(ValueError, match="soort en export-SQL"):
        Tabel("x", "geen", termijn)
    with pytest.raises(ValueError, match="domein"):
        Tabel("x", "pseudoniem", termijn, soort="x", export_sql=("SELECT 1",))
    with pytest.raises(ValueError, match="zegt waarom"):
        Termijn("geen")
    with pytest.raises(ValueError, match="voorwaarde"):
        Termijn("kort")
