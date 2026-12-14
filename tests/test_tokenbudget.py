"""Een dag- en maandbudget aan tokens per gebruiker (#678, audit S24/F-08).

Het tokengebruik per run stond al in het log (`TOKENS`-regels); nu telt het ook mee in de database, per gebruiker en
per dag, gewogen naar wat het kost. Boven het budget start er geen modelrun meer, met een melding voor de gebruiker.
Faalt de database, dan gaat het chatten door: liever geen budget dan geen chat.
"""

import asyncio
import datetime as dt
import importlib

import pytest

from agent.stream import Tokens
from core.pseudoniem import tokengebruik_sleutel


@pytest.fixture
def budget(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    from persistence import db

    importlib.reload(db)
    db.init_db()
    from core import tokenbudget

    monkeypatch.setattr(tokenbudget, "TOKENBUDGET_DAG", 100_000)
    monkeypatch.setattr(tokenbudget, "TOKENBUDGET_MAAND", 300_000)
    return tokenbudget


# ── De weging ─────────────────────────────────────────────────────────────────────────────────────────────────────


def test_de_weging_volgt_de_tariefverhouding():
    """Nieuwe invoer x1, uit de cache gelezen x0,1, cache geschreven x1,25, uitvoer x5; `invoer` bevat de cache al."""
    from core.tokenbudget import eenheden

    assert eenheden(Tokens(invoer=1_000)) == 1_000
    assert eenheden(Tokens(invoer=10_000, cache_gelezen=10_000)) == 1_000
    assert eenheden(Tokens(invoer=1_000, cache_geschreven=1_000)) == 1_250
    assert eenheden(Tokens(uitvoer=1_000)) == 5_000
    # Een typische vraag na #1027: 71k invoer waarvan 69k uit de cache, 2k uitvoer.
    assert eenheden(Tokens(invoer=71_000, uitvoer=2_000, cache_gelezen=69_000)) == 2_000 + 6_900 + 10_000


def test_een_cachegetal_groter_dan_de_invoer_geeft_geen_negatieve_nieuwe_invoer():
    from core.tokenbudget import eenheden

    assert eenheden(Tokens(invoer=100, cache_gelezen=500)) == 50


# ── Boeken en tellen ──────────────────────────────────────────────────────────────────────────────────────────────


def test_een_run_telt_mee_voor_de_gebruiker_van_de_verbinding(budget):
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=40_000))
    budget.boek(Tokens(invoer=30_000))
    assert budget.gebruik("anna@hu.nl") == (70_000, 70_000)
    assert budget.gebruik("bob@hu.nl") == (0, 0)


def test_boeken_in_een_thread_ziet_de_gebruiker_van_de_taak(budget):
    """De loop boekt via asyncio.to_thread; de ContextVar van de verbinding gaat mee."""

    async def run():
        budget.zet_gebruiker("anna@hu.nl")
        await asyncio.to_thread(budget.boek, Tokens(invoer=5_000))

    asyncio.run(run())
    assert budget.gebruik("anna@hu.nl") == (5_000, 5_000)


def test_zonder_gebruiker_telt_er_niets(budget):
    budget.zet_gebruiker(None)
    budget.boek(Tokens(invoer=5_000))
    assert budget.gebruik("anna@hu.nl") == (0, 0)


def test_de_gebruikersnaam_staat_niet_leesbaar_in_de_database(budget):
    from persistence import db

    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=1_000))
    with db._connection() as conn:
        rijen = db._execute(conn, "SELECT sleutel FROM tokengebruik", ()).fetchall()
    assert rijen and all("anna" not in r["sleutel"] for r in rijen)


def test_de_sleutel_is_een_hmac_en_niet_de_kale_sha256_van_de_accountnaam(budget, monkeypatch):
    """#1112: met een kale sha256 van het e-mailadres is te bevestigen dat iemand de app gebruikte."""
    import hashlib

    from persistence import db

    monkeypatch.setenv("CHAT_SECRET", "test-geheim")
    budget.zet_gebruiker("jan.jansen@example.nl")
    budget.boek(Tokens(invoer=12_345))
    with db._connection() as conn:
        sleutels = [r["sleutel"] for r in db._execute(conn, "SELECT sleutel FROM tokengebruik", ()).fetchall()]
    kaal = hashlib.sha256(b"jan.jansen@example.nl").hexdigest()
    assert len(sleutels) == 1
    assert sleutels[0] != kaal and kaal not in sleutels[0]
    assert budget.gebruik("jan.jansen@example.nl") == (12_345, 12_345), "het budget klopt nog per account"


def test_een_ander_geheim_telt_niet_door_op_de_oude_rijen(budget, monkeypatch):
    """Roteert `CHAT_SECRET`, dan zijn de oude rijen niet meer aan het account te koppelen (core/pseudoniem.py)."""
    monkeypatch.setenv("CHAT_SECRET", "geheim-1")
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=1_000))
    monkeypatch.setenv("CHAT_SECRET", "geheim-2")
    assert budget.gebruik("anna@hu.nl") == (0, 0)


def test_rijen_met_een_kale_hash_gaan_weg_bij_de_start_en_die_met_een_hmac_blijven(budget, monkeypatch):
    """#1112: de migratie verwijdert de sleutels van vóór de HMAC; ze is idempotent."""
    import hashlib

    from persistence import db

    monkeypatch.setenv("CHAT_SECRET", "test-geheim")
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=1_000))
    kaal = hashlib.sha256(b"anna@hu.nl").hexdigest()
    db.tokengebruik_boek(kaal, dt.date.today().isoformat(), 7_000)

    db.init_db()
    db.init_db()

    with db._connection() as conn:
        sleutels = [r["sleutel"] for r in db._execute(conn, "SELECT sleutel FROM tokengebruik", ()).fetchall()]
    assert len(sleutels) == 1 and kaal not in sleutels
    assert budget.gebruik("anna@hu.nl") == (1_000, 1_000)


def test_de_maand_telt_de_dagen_van_deze_maand(budget, monkeypatch):
    budget.zet_gebruiker("anna@hu.nl")
    for dag, n in ((dt.date(2026, 10, 31), 50_000), (dt.date(2026, 11, 1), 20_000), (dt.date(2026, 11, 19), 30_000)):
        monkeypatch.setattr(budget, "_vandaag", lambda d=dag: d)
        budget.boek(Tokens(invoer=n))
    assert budget.gebruik("anna@hu.nl") == (30_000, 50_000), "oktober telt niet mee in november"


# ── De toets vóór een run ─────────────────────────────────────────────────────────────────────────────────────────


def test_onder_het_budget_mag_het(budget):
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=99_000))
    assert budget.over_budget("anna@hu.nl") is None


# Vaste klokken voor de dagmelding (#1684): met de echte klok zegt de melding tussen 00:00 en 01:00 "vandaag om 01:00".
MIDDAG_NL = dt.datetime(2026, 1, 15, 11, 0, tzinfo=dt.UTC)  # 12:00 NL (winter)
NACHT_NL = dt.datetime(2026, 1, 15, 23, 30, tzinfo=dt.UTC)  # 00:30 NL op de 16e, voor de UTC-grens


def test_boven_het_dagbudget_een_melding_voor_morgen(budget, monkeypatch):
    monkeypatch.setattr(budget, "_nu", lambda: MIDDAG_NL)
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=100_000))
    melding = budget.over_budget("anna@hu.nl")
    assert melding and "vandaag" in melding.lower() and "morgen om 01:00" in melding.lower()


def test_na_middernacht_zegt_de_melding_vandaag_om_een_uur(budget, monkeypatch):
    """#1684: tussen 00:00 en 01:00 NL is de UTC-dag nog niet om; het budget komt "vandaag om 01:00" terug."""
    monkeypatch.setattr(budget, "_nu", lambda: NACHT_NL)
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=100_000))
    melding = budget.over_budget("anna@hu.nl")
    assert melding and "Vandaag om 01:00 kun je weer vragen stellen" in melding and "morgen" not in melding.lower()


def test_boven_het_maandbudget_een_melding_voor_volgende_maand(budget, monkeypatch):
    budget.zet_gebruiker("anna@hu.nl")
    for dag in (dt.date(2026, 11, 1), dt.date(2026, 11, 2), dt.date(2026, 11, 3)):
        monkeypatch.setattr(budget, "_vandaag", lambda d=dag: d)
        budget.boek(Tokens(invoer=100_000))
    monkeypatch.setattr(budget, "_vandaag", lambda: dt.date(2026, 11, 4))
    melding = budget.over_budget("anna@hu.nl")
    assert melding and "deze maand" in melding and "1 december" in melding


def test_een_budget_van_nul_staat_uit(budget, monkeypatch):
    monkeypatch.setattr(budget, "TOKENBUDGET_DAG", 0)
    monkeypatch.setattr(budget, "TOKENBUDGET_MAAND", 0)
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=10_000_000))
    assert budget.over_budget("anna@hu.nl") is None


def test_gast_heeft_geen_budget(budget):
    assert budget.over_budget(None) is None
    assert budget.over_budget("gast") is None


def test_een_vrijgesteld_account_heeft_geen_budget_maar_telt_wel_mee(budget, monkeypatch):
    """#1234: op test is het gedeelde account `demo` vrijgesteld; zijn gebruik staat nog wel in de database."""
    monkeypatch.setattr(budget, "TOKENBUDGET_VRIJGESTELD", frozenset({"demo"}))
    budget.zet_gebruiker("demo")
    budget.boek(Tokens(invoer=400_000))
    assert budget.gebruik("demo") == (400_000, 400_000), "het gebruik wordt nog geboekt"
    assert budget.over_budget("demo") is None


def test_naast_een_vrijgesteld_account_houdt_een_ander_account_zijn_budget(budget, monkeypatch):
    monkeypatch.setattr(budget, "TOKENBUDGET_VRIJGESTELD", frozenset({"demo"}))
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=100_000))
    melding = budget.over_budget("anna@hu.nl")
    assert melding and "vandaag" in melding.lower()
    assert budget.over_budget(None) is None
    assert budget.over_budget("gast") is None


def test_de_vrijstelling_leest_een_lijst_met_komma_s(monkeypatch):
    """Spaties om een naam gaan weg, lege stukken tellen niet; zonder variabele is niemand vrijgesteld."""
    from core import config

    monkeypatch.delenv("TOKENBUDGET_VRIJGESTELD", raising=False)
    assert config._namenlijst("TOKENBUDGET_VRIJGESTELD") == frozenset()
    monkeypatch.setenv("TOKENBUDGET_VRIJGESTELD", " demo , ,team@hu.nl,")
    assert config._namenlijst("TOKENBUDGET_VRIJGESTELD") == frozenset({"demo", "team@hu.nl"})


def test_een_databasefout_laat_de_chat_door(budget, monkeypatch, caplog):
    from persistence import db

    def kapot(*a, **k):
        raise RuntimeError("database weg")

    monkeypatch.setattr(db, "tokengebruik_stand", kapot)
    monkeypatch.setattr(db, "tokengebruik_boek", kapot)
    # De foutmelding staat hooguit eens per minuut in het log; een eerdere test kan die minuut al gebruikt hebben.
    monkeypatch.setattr(budget, "_laatste_foutmelding", float("-inf"))
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=1_000))  # geen uitzondering
    with caplog.at_level("WARNING"):
        assert budget.over_budget("anna@hu.nl") is None
    assert "database" in caplog.text.lower()


def test_oude_dagen_worden_opgeruimd(budget, monkeypatch):
    from persistence import db

    budget.zet_gebruiker("anna@hu.nl")
    monkeypatch.setattr(budget, "_vandaag", lambda: dt.date.today() - dt.timedelta(days=70))
    budget.boek(Tokens(invoer=1_000))
    monkeypatch.setattr(budget, "_vandaag", dt.date.today)
    budget.boek(Tokens(invoer=2_000))
    with db._connection() as conn:
        db.purge_expired_revocations(conn)
        conn.commit()
        dagen = [r["dag"] for r in db._execute(conn, "SELECT dag FROM tokengebruik", ()).fetchall()]
    assert dagen == [dt.date.today().isoformat()]


# ── De chat weigert boven het budget, zonder modelaanroep ────────────────────────────────────────────────────────


def _weigering(budget, monkeypatch, nu: dt.datetime) -> list[dict]:
    """Anna zit boven het dagbudget met de klok op `nu`; geeft wat de chat haar terugstuurt."""
    import routes.chat as chat

    monkeypatch.setattr(budget, "_nu", lambda: nu)
    monkeypatch.setattr(chat._berichtlimiter, "probeer", lambda sleutel: None)
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=100_000))
    gezien = []

    async def emit(bericht):
        gezien.append(bericht)

    assert asyncio.run(chat._binnen_limiet({"username": "anna@hu.nl"}, emit)) is False
    assert asyncio.run(chat._binnen_limiet({"username": "bob@hu.nl"}, emit)) is True
    return gezien


def test_de_chat_weigert_een_vraag_boven_het_budget(budget, monkeypatch):
    gezien = _weigering(budget, monkeypatch, MIDDAG_NL)
    assert gezien and gezien[0]["type"] == "error" and "morgen om 01:00" in gezien[0]["message"].lower()


def test_de_chat_weigert_na_middernacht_tot_vandaag_om_een_uur(budget, monkeypatch):
    """#1684: dezelfde weigering tussen 00:00 en 01:00 NL noemt "vandaag om 01:00", niet "morgen"."""
    gezien = _weigering(budget, monkeypatch, NACHT_NL)
    assert gezien and gezien[0]["type"] == "error"
    assert "Vandaag om 01:00" in gezien[0]["message"] and "morgen" not in gezien[0]["message"].lower()


# ── De stand voor de client (#1462) ──────────────────────────────────────────────────────────────────────────────


def test_de_stand_van_vandaag(budget):
    """62.000 van 100.000 vandaag, 62.000 van 300.000 deze maand: de dag is het strengst."""
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=62_000))
    assert budget.stand("anna@hu.nl") == {
        "periode": "dag",
        "percentage": 62,
        "vragen_over": 1,
        "reset": budget.dag_vernieuwing(),
        "dag": 62,
        "maand": 20,
        "melding": None,
    }


def test_de_vragen_zijn_het_resterende_budget_gedeeld_door_een_gemiddelde_vraag(budget, monkeypatch):
    monkeypatch.setattr(budget, "TOKENBUDGET_DAG", 1_000_000)
    monkeypatch.setattr(budget, "TOKENBUDGET_MAAND", 0)
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=440_000))
    stand = budget.stand("anna@hu.nl")
    assert budget.VRAAGKOSTEN == 20_000
    assert stand["vragen_over"] == (1_000_000 - 440_000) // 20_000 == 28
    assert stand["percentage"] == 44 and stand["maand"] is None


def test_de_stand_kiest_de_maand_als_die_het_eerst_op_is(budget, monkeypatch):
    budget.zet_gebruiker("anna@hu.nl")
    for dag in (dt.date(2026, 11, 1), dt.date(2026, 11, 2), dt.date(2026, 11, 3)):
        monkeypatch.setattr(budget, "_vandaag", lambda d=dag: d)
        budget.boek(Tokens(invoer=90_000))
    monkeypatch.setattr(budget, "_vandaag", lambda: dt.date(2026, 11, 4))
    stand = budget.stand("anna@hu.nl")
    assert stand["periode"] == "maand"
    assert stand["percentage"] == 90 and stand["dag"] == 0 and stand["maand"] == 90
    assert stand["vragen_over"] == 1
    assert stand["reset"] == "1 december"
    assert stand["melding"] is None


def test_de_reset_van_december_is_1_januari(budget, monkeypatch):
    monkeypatch.setattr(budget, "TOKENBUDGET_DAG", 0)
    monkeypatch.setattr(budget, "_vandaag", lambda: dt.date(2026, 12, 31))
    assert budget.stand("anna@hu.nl")["reset"] == "1 januari"


def test_het_percentage_is_gekapt_op_100_met_de_melding_van_de_dag(budget):
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=150_000))
    stand = budget.stand("anna@hu.nl")
    assert stand["periode"] == "dag"
    assert stand["percentage"] == 100 and stand["dag"] == 100
    assert stand["vragen_over"] == 0
    assert stand["melding"] == budget.melding_dag() == budget.over_budget("anna@hu.nl")


def test_een_volle_maand_geeft_de_melding_van_de_maand(budget, monkeypatch):
    budget.zet_gebruiker("anna@hu.nl")
    for dag in (dt.date(2026, 11, 1), dt.date(2026, 11, 2), dt.date(2026, 11, 3), dt.date(2026, 11, 4)):
        monkeypatch.setattr(budget, "_vandaag", lambda d=dag: d)
        budget.boek(Tokens(invoer=100_000))
    stand = budget.stand("anna@hu.nl")
    assert stand["periode"] == "maand" and stand["percentage"] == 100 and stand["maand"] == 100
    assert stand["reset"] == "1 december"
    assert stand["melding"] == budget.over_budget("anna@hu.nl")
    assert "1 december" in stand["melding"]


def test_de_stand_noemt_geen_account_en_geen_sleutel(budget, monkeypatch):
    monkeypatch.setenv("CHAT_SECRET", "test-geheim")
    budget.zet_gebruiker("jan.jansen@example.nl")
    budget.boek(Tokens(invoer=1_000))
    tekst = repr(budget.stand("jan.jansen@example.nl"))
    assert "jan" not in tekst and "example" not in tekst
    assert tokengebruik_sleutel("jan.jansen@example.nl") not in tekst


@pytest.mark.parametrize("gebruiker", [None, "", "gast"])
def test_een_gast_heeft_geen_stand(budget, gebruiker):
    assert budget.stand(gebruiker) is None


def test_een_vrijgesteld_account_heeft_geen_stand(budget, monkeypatch):
    monkeypatch.setattr(budget, "TOKENBUDGET_VRIJGESTELD", frozenset({"demo"}))
    budget.zet_gebruiker("demo")
    budget.boek(Tokens(invoer=50_000))
    assert budget.stand("demo") is None
    assert budget.stand("anna@hu.nl") is not None


def test_zonder_budget_geen_stand(budget, monkeypatch):
    monkeypatch.setattr(budget, "TOKENBUDGET_DAG", 0)
    monkeypatch.setattr(budget, "TOKENBUDGET_MAAND", 0)
    assert budget.stand("anna@hu.nl") is None


def test_een_databasefout_geeft_geen_stand_maar_een_warning(budget, monkeypatch, caplog):
    from persistence import db

    def kapot(*a, **k):
        raise RuntimeError("database weg")

    monkeypatch.setattr(db, "tokengebruik_stand", kapot)
    monkeypatch.setattr(budget, "_laatste_foutmelding", float("-inf"))
    with caplog.at_level("WARNING"):
        assert budget.stand("anna@hu.nl") is None
    assert "TOKENBUDGET niet beschikbaar" in caplog.text


# ── Wanneer het dagbudget terugkomt, in Nederlandse tijd (#1673) ────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("nu", "tekst"),
    [
        # Winter (CET, UTC+1): de UTC-grens is 01:00 Nederlandse tijd.
        (dt.datetime(2026, 1, 15, 22, 30, tzinfo=dt.UTC), "morgen om 01:00"),  # 23:30 NL
        (dt.datetime(2026, 1, 15, 23, 30, tzinfo=dt.UTC), "vandaag om 01:00"),  # 00:30 NL, al de 16e
        (dt.datetime(2026, 1, 16, 0, 30, tzinfo=dt.UTC), "morgen om 01:00"),  # 01:30 NL: de grens is net voorbij
        # Zomer (CEST, UTC+2): 02:00 Nederlandse tijd.
        (dt.datetime(2026, 7, 15, 21, 30, tzinfo=dt.UTC), "morgen om 02:00"),  # 23:30 NL
        (dt.datetime(2026, 7, 15, 22, 30, tzinfo=dt.UTC), "vandaag om 02:00"),  # 00:30 NL
        (dt.datetime(2026, 7, 16, 0, 30, tzinfo=dt.UTC), "morgen om 02:00"),  # 02:30 NL
        # De nacht van de overgang naar zomertijd (29 maart 2026): die grens valt nog in de wintertijd.
        (dt.datetime(2026, 3, 28, 23, 30, tzinfo=dt.UTC), "vandaag om 01:00"),
        (dt.datetime(2026, 3, 29, 12, 0, tzinfo=dt.UTC), "morgen om 02:00"),
    ],
)
def test_de_dag_vernieuwt_om_de_utc_grens_in_nederlandse_tijd(nu, tekst):
    from core import tokenbudget

    assert tokenbudget.dag_vernieuwing(nu) == tekst


def test_de_melding_van_de_dag_noemt_het_moment_in_nederlandse_tijd():
    """#1673: "Morgen kun je weer vragen stellen" was om 00:30 's nachts fout; de grens is 01:00 (zomer 02:00)."""
    from core import tokenbudget

    assert tokenbudget.melding_dag(dt.datetime(2026, 1, 15, 23, 30, tzinfo=dt.UTC)) == (
        "Je hebt het budget voor vandaag bereikt. Vandaag om 01:00 kun je weer vragen stellen; je gesprekken en "
        "rapporten blijven gewoon staan."
    )
    assert tokenbudget.melding_dag(dt.datetime(2026, 1, 15, 22, 30, tzinfo=dt.UTC)).startswith(
        "Je hebt het budget voor vandaag bereikt. Morgen om 01:00 kun je weer vragen stellen;"
    )


def test_de_stand_en_de_melding_volgen_dezelfde_klok(budget, monkeypatch):
    monkeypatch.setattr(budget, "_nu", lambda: dt.datetime(2026, 7, 15, 22, 30, tzinfo=dt.UTC))
    budget.zet_gebruiker("anna@hu.nl")
    budget.boek(Tokens(invoer=150_000))
    stand = budget.stand("anna@hu.nl")
    assert stand["reset"] == "vandaag om 02:00"
    assert "Vandaag om 02:00 kun je weer vragen stellen" in stand["melding"]
