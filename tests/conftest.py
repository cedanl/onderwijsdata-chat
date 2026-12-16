import importlib
import json
import sqlite3
from contextlib import closing
from unittest.mock import patch

import pandas as pd
import pytest

from agent import beurtbewijs, recepten
from tests.netwerkblok import BLOK, melding
from tools import cbs, cbs_preflight, profiel, store


def pytest_configure(config):
    """Uitgaand netwerk dicht voor de hele run, ook tijdens het verzamelen (#915); zie tests/netwerkblok.py."""
    BLOK.installeer()


def pytest_unconfigure(config):
    BLOK.verwijder()


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    """Vóór de fixtures van de test, ook die met scope module: alleen een test met marker `live` mag naar buiten."""
    BLOK.begin(open=item.get_closest_marker("live") is not None)


@pytest.fixture(autouse=True)
def netwerk_dicht():
    """Een test die naar buiten probeerde, faalt, ook als de code de weigering opving en terugviel (#915)."""
    yield
    if pogingen := BLOK.einde():
        pytest.fail(melding(pogingen), pytrace=False)


@pytest.fixture(autouse=True)
def geen_bronbewaking(monkeypatch):
    """Een test die de app start (lifespan) meet de bronnen niet live (#1057); tests/test_bronstatus.py patcht zelf.

    Ook in de omgeving: een test die `core.config` herlaadt leest de waarde daar opnieuw, en een patch op de oude
    module telt dan niet meer."""
    monkeypatch.setenv("BRONSTATUS_INTERVAL_S", "0")
    monkeypatch.setattr("core.config.BRONSTATUS_INTERVAL_S", 0)


@pytest.fixture(autouse=True)
def geen_foutopslag(monkeypatch):
    """Een interne fout in een test gaat niet de database in (#1305): veel tests hebben geen eigen database, en dan
    schreef de achtergrondthread in `onderwijsdata.db` van de werkboom. tests/test_interne_fouten.py zet het zelf aan."""
    monkeypatch.setattr("core.errors.BEWAREN", False)


@pytest.fixture(autouse=True)
def geen_tokenbudgetgebruiker():
    """Elke test begint zonder gebruiker voor het tokenbudget. `zet_gebruiker` buiten een verbinding (de tests van
    core/tokenbudget.py) bleef anders in de context van de testrunner staan, en dan stuurde een run in een latere test
    een `usage`-event voor die gebruiker (#1462)."""
    from core import tokenbudget

    tokenbudget.zet_gebruiker(None)


@pytest.fixture(autouse=True)
def geen_dashboard_opwarming(monkeypatch):
    """Een test die de app start (lifespan) warmt de dashboards niet op (#1166): dat laadt live DUO-, CBS- en
    UWV-data. tests/test_dashboard_opwarmen.py zet hem zelf aan, met nagebootste laders."""
    monkeypatch.setenv("DASHBOARD_WARMUP", "0")
    monkeypatch.setattr("core.config.DASHBOARD_WARMUP", False)


@pytest.fixture(scope="session")
def _sessiedatabase(tmp_path_factory):
    """Het databasebestand van deze testrun, met alleen de tabellen van de herlaadvlag en de wachtende recepten (zie
    `eigen_databasepad`)."""
    from persistence import db

    pad = tmp_path_factory.mktemp("db") / "sessie.db"
    with closing(sqlite3.connect(pad)) as conn:
        conn.execute(db._HERLAADVLAGGEN_TABLE)
        conn.execute(db._HERLAADVLAGGEN_INDEX)
        conn.execute(db._WACHTENDE_RECEPTEN_TABLE)
        conn.execute(db._WACHTENDE_RECEPTEN_INDEX)
    return str(pad)


@pytest.fixture(autouse=True)
def eigen_databasepad(_sessiedatabase, monkeypatch):
    """Een test zonder eigen database gebruikt een database van deze testrun, niet `onderwijsdata.db` van de werkboom.

    De herlaadvlag staat in de database (#1313), en `recepten.wis()` hieronder wist haar bij elke test. Zonder dit pad
    ging dat naar `onderwijsdata.db` van de werkboom (lokaal de database van `make dev`), en las een test zonder eigen
    database daar vlaggen van een vorige run. Zo ook de wachtende recepten (#1314). Eén bestand voor de hele run, met
    alleen de tabellen `herlaadvlaggen` en `wachtende_recepten`: de vlag en `recepten.onthoud` werken in elke test, zoals
    toen ze in het geheugen stonden; de andere tabellen ontbreken, zoals in een verse checkout.
    Een test met een eigen database zet `DATABASE_PATH` daarna zelf.
    """
    monkeypatch.setenv("DATABASE_PATH", _sessiedatabase)


@pytest.fixture(autouse=True)
def sqlite_zonder_fsync(monkeypatch):
    """SQLite in de tests zonder `fsync` (`PRAGMA synchronous=OFF`); verder dezelfde verbinding als in de app.

    Sinds de wachtende recepten in de database staan (#1314), schrijft elke toolstap (`recepten.onthoud`) een rij. Op een
    trage schijf kost één commit met de WAL-checkpoint erna ruim 300 ms (gemeten op een gedeelde runner): een test met
    tien toolstappen wachtte zo seconden op de schijf. Wat een test toetst (inhoud, transacties, `secure_delete`, het
    leegmaken van de WAL) hangt niet af van de `fsync`; alleen het overleven van een stroomstoring, en dat toetst geen
    test. Een test die `_connect` zelf vervangt, gaat hier gewoon overheen.
    """
    from persistence import db

    echt = db._connect

    def zonder_fsync():
        conn = echt()
        if isinstance(conn, sqlite3.Connection):
            conn.execute("PRAGMA synchronous=OFF")
        return conn

    monkeypatch.setattr(db, "_connect", zonder_fsync)


@pytest.fixture(autouse=True)
def clear_store(eigen_databasepad, sqlite_zonder_fsync):
    store.clear()
    recepten.wis()
    beurtbewijs.wis()
    profiel.vergeet()
    yield
    store.clear()
    recepten.wis()
    beurtbewijs.wis()
    profiel.vergeet()


@pytest.fixture(autouse=True)
def no_cbs_dimension_call(monkeypatch):
    """Unittests doen geen live CBS-dimensiecall (Perioden.Status); tests die hem nodig hebben patchen zelf."""
    monkeypatch.setattr(cbs, "get", lambda dataset_id, endpoint, **params: [])
    cbs._dimension_rows.cache_clear()
    cbs._tabelbeschrijving.cache_clear()


@pytest.fixture(autouse=True)
def geen_cbs_preflight(monkeypatch):
    """Unittests vragen het CBS-contract niet live om een oordeel (#370); tests van de preflight patchen zelf."""
    monkeypatch.setattr(
        cbs_preflight,
        "validate_selection",
        lambda dataset_id, eis, live=False: {"dataset_id": dataset_id, "status": "unknown", "checks": []},
    )


@pytest.fixture(autouse=True)
def bronretry_zonder_wachten(monkeypatch):
    """Een bronfout die de code opnieuw probeert (#867), wacht in de tests niet echt; het aantal pogingen blijft."""
    from tools import bronretry

    monkeypatch.setattr(bronretry, "STANDAARD", bronretry.Beleid(slaap=lambda s: None))


@pytest.fixture(autouse=True)
def geen_registerdownload(monkeypatch):
    """Unittests bouwen het instellingsregister niet uit live DUO op (#915): het staat leeg en vers klaar.

    Zonder dit downloadde de eerste test die een instellingsnaam toetste het register, en welke test dat was, hing af
    van de volgorde. `duo_fixtures` en de tests van het register zetten `_cache` op None en bouwen het dan zelf op.
    """
    from core import actualiteit
    from data import instellingen

    monkeypatch.setattr(instellingen, "_cache", [])
    monkeypatch.setattr(instellingen, "_alias_lookup", None)
    monkeypatch.setattr(instellingen, "_ADRES_CACHE", {})
    monkeypatch.setattr(instellingen, "_opgehaald_op", actualiteit.nu())


@pytest.fixture(autouse=True)
def geen_adresdownload(monkeypatch):
    """Unittests downloaden geen DUO-adresbestanden voor de instellingsprovincie (#453); tests die hem nodig hebben patchen zelf."""
    monkeypatch.setattr("tools.instellingsprovincie.get_adres_lookup", lambda: {})


@pytest.fixture(autouse=True)
def geen_fusieopvraging(monkeypatch):
    """Unittests vragen RIO niet om de voorgangers van een instelling in een DUO-reeks (#728): geen fusies.

    Elke meerjarige DUO-selectie per instelling vraagt ze op (`dekking.van`); `tests/test_fusies.py` patcht zelf."""
    from tools import fusies

    monkeypatch.setattr(fusies, "voorgangers", lambda code, sinds=None, peildatum=None: [])
    fusies._voorgangers.cache_clear()


@pytest.fixture(autouse=True)
def geen_licentieopvraging(monkeypatch):
    """Unittests vragen RIO niet om de onderwijslicenties van een instelling (#1060): geen opvolgers.

    Elke koppeling van SKDB en DUO op brin + croho met een SKDB-rij zonder DUO-rij vraagt ze op
    (`tools/opvolger.py`); `tests/test_koppel_opvolger.py` patcht zelf."""
    from tools import opvolger

    monkeypatch.setattr(opvolger, "onderwijslicenties", lambda brin, peildatum=None: ())
    opvolger.wis_caches()


@pytest.fixture(autouse=True)
def geen_locatieopvraging(monkeypatch):
    """Unittests laden het mbo-aanbod per locatie niet en vragen RIO niet om aanbieders (#744): geen locaties.

    Elk filter op de plaats, gemeente of provincie van een mbo-instelling zoekt ze op (`tools/regiolocaties.py`);
    `tests/test_regiolocaties.py` patcht zelf."""
    from tools import regiolocaties

    monkeypatch.setattr(
        regiolocaties, "_laad_aanbod", lambda: pd.DataFrame(columns=["ONDERWIJSAANBIEDERID", "PLAATSNAAM"])
    )
    monkeypatch.setattr(regiolocaties, "onderwijsaanbieders", lambda brin, peildatum=None: [])
    regiolocaties.wis_caches()


@pytest.fixture
def duo_fixtures(monkeypatch):
    """`duo.load` leest de bevroren DUO-bestanden van `scripts/duo_testfixtures.py`, niet onderwijsdata.duo.nl (#766).

    Voor de instellingenregister- en dashboardtests: de pytest-job blokkeert elke MR en mag niet omvallen
    op een storing bij DUO. Een bestand zonder fixture faalt met de naam erbij, zodat het script hem krijgt.
    """
    from onderwijsbronnen import duo

    import data.instellingen
    from data.dashboards import register
    from scripts.duo_testfixtures import MAP, bestandsnaam
    from tools import mbo_indicatoren

    tekst = json.loads((MAP / "tekstkolommen.json").read_text())

    def load(dataset_id: str, resource: int = 0, **kwargs) -> pd.DataFrame:
        naam = bestandsnaam(dataset_id, resource)
        if naam not in tekst:
            raise AssertionError(f"geen DUO-fixture {naam}: voeg hem toe in scripts/duo_testfixtures.py")
        return pd.read_csv(MAP / naam, dtype=dict.fromkeys(tekst[naam], str))

    def wis_caches():
        # Het register en de dashboardladers cachen in de module: anders blijft data van een andere test staan.
        data.instellingen._cache = data.instellingen._alias_lookup = data.instellingen._ADRES_CACHE = None
        register.wis_caches()

    monkeypatch.setattr(duo, "load", load)
    # DUO's indicatoren per instelling (het jaardocument op Mijn instelling, #1537) komen niet uit de DUO-portal maar van
    # duo.nl: zonder netwerk een lege editie, dus geen jaardocument en geen gat. tests/test_dashboard_jaardocument.py
    # zet de nagebouwde editie 2026.
    leeg = mbo_indicatoren.Editie(2026, mbo_indicatoren.PAGINA, None, {}, {}, {})
    monkeypatch.setattr(mbo_indicatoren, "editie", lambda: leeg)
    wis_caches()
    yield
    wis_caches()


_PROVINCIES = (
    "Drenthe", "Flevoland", "Friesland", "Gelderland", "Groningen", "Limburg", "Noord-Brabant", "Noord-Holland",
    "Overijssel", "Utrecht", "Zeeland", "Zuid-Holland",
)  # fmt: skip


@pytest.fixture
def cbs_vacatures(monkeypatch):
    """CBS 83599NED, de vacatures van de arbeidsmarktdashboards (#1223), uit het opgenomen OData-antwoord: de 12
    provincies, de laatste vijf kwartalen (tests/cbs_83599ned.py). Geeft de params van elke TypedDataSet-aanroep."""
    from data import vacatures_cbs
    from tests import cbs_83599ned

    tabel = vacatures_cbs._tabel  # een test kan de lader vervangen; de cache is die van de echte
    yield cbs_83599ned.zet_klaar(monkeypatch)
    tabel.cache_clear()


@pytest.fixture
def cbs_ontstane_vacatures(monkeypatch, cbs_vacatures):
    """CBS 85081NED, de ontstane vacatures per beroep van de chat (#1227), uit het opgenomen OData-antwoord: alle
    economische activiteiten, elke beroepsklasse en elk beroepssegment, 2018-2025 (tests/cbs_85081ned.py). Na
    `cbs_vacatures`, zodat beide tabellen zonder netwerk antwoorden. Geeft de params van elke TypedDataSet-aanroep."""
    from data import vacatures_ontstaan
    from tests import cbs_85081ned

    tabel = vacatures_ontstaan._tabel
    yield cbs_85081ned.zet_klaar(monkeypatch)
    tabel.cache_clear()


@pytest.fixture
def arbeidsmarkt_fixtures(monkeypatch, cbs_vacatures):
    """UWV, ROA en de CBS-vacatures (83599NED, fixture `cbs_vacatures`) zonder netwerk (#915), voor de vormtests van
    dashboards en chat.

    ROA is de bevroren snapshot van de gouden tests (`tests/fixtures/gouden/`). De gouden UWV-snapshot kent alleen
    Flevoland; hier krijgt elke provincie tien vacatures per beroepencluster uit de sectorindeling, zodat elke
    instelling clusters heeft. Die aantallen zijn niet echt: wie UWV-waarden toetst, gebruikt de fixture `gouden`.

    De fixture vervangt de laders van riodata, niet `_uwv` en `_roa`: zo melden die hun bestand voor het bronblok van
    de dashboards (#904), zoals buiten de tests.
    """
    from onderwijsbronnen import roa as riodata_roa
    from onderwijsbronnen import uwv as riodata_uwv

    from data import arbeidsmarkt
    from scripts import gouden_testfixtures as g

    clusters = sorted({c for lijst in arbeidsmarkt.SECTOR_CLUSTER_MAP.values() for c in lijst})
    uwv = pd.DataFrame(
        [
            {"PEILDATUM": "16-05-2023", "PROVINCIE": p, "GEMEENTE": p, "BEROEPENCLUSTER": c, "AANTAL": 10}
            for p in _PROVINCIES
            for c in clusters
        ]
    )
    roa = pd.read_csv(g.MAP / g.ROA, dtype={"versie": str})
    monkeypatch.setattr(riodata_uwv, "load", lambda *a, **k: uwv.copy())
    monkeypatch.setattr(riodata_roa, "load", lambda *a, **k: roa.copy())
    # Alleen de caches van de echte laders: de fixture `gouden` of een test vervangt ze soms door een lambda.
    laders = [lader for lader in (arbeidsmarkt._uwv, arbeidsmarkt._roa) if hasattr(lader, "cache_clear")]
    for lader in laders:
        lader.cache_clear()
    yield
    for lader in laders:
        lader.cache_clear()


@pytest.fixture
def gouden(duo_fixtures, cbs_vacatures, monkeypatch):
    """De bevroren bronnen van de gouden tests (`tests/gouden.py`, #870), met het netwerk dicht; de vacatures van de
    dashboards (CBS 83599NED) uit het opgenomen antwoord (`cbs_vacatures`)."""
    from tests import gouden

    gouden.zet_klaar(monkeypatch)
    yield
    gouden.wis_caches()


@pytest.fixture
def dashboards_aan(monkeypatch):
    """De dashboardvlag staat standaard uit (#765); tests van de vaste dashboards zetten hem hiermee aan."""
    import routes.instellingen

    monkeypatch.setattr(routes.instellingen, "DASHBOARDS_ENABLED", True)


@pytest.fixture
def studiekeuze_aan(monkeypatch):
    """De sleutel van de Studiekeuzedatabase staat (#957, #1713), met de proefexport (verzonnen getallen, geen netwerk)
    als export van vandaag en de Hogeschool Utrecht in het register."""
    from onderwijsbronnen import skdb
    from onderwijsbronnen.skdb import proefbestand

    from core import config
    from data import instellingen
    from tools import studiekeuze

    def profiel(naam: str) -> dict | None:
        if " ".join(naam.split()).lower() in ("hogeschool utrecht", "hu"):
            return {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"}
        return None

    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", "proefsleutel")
    monkeypatch.setattr(skdb, "haal_op", lambda *a, **k: proefbestand.standaard())
    monkeypatch.setattr(instellingen, "instellingsprofiel", profiel)
    studiekeuze._export.cache_clear()
    yield
    studiekeuze._export.cache_clear()


@pytest.fixture
def zonder_scopegrens():
    """Voor tests van de laad- en metadatamechaniek met test-ID's of vo-bestanden.

    De mbo/hbo/wo-grens zelf staat in test_scopeprofiel.py (#355).
    """
    from tools.catalog import _rio_duo_alles

    with (
        patch("tools.cbs.scope_blokkade", return_value=None),
        patch("tools.duo.scope_blokkade", return_value=None),
        patch("tools.rio.scope_blokkade", return_value=None),
        patch("tools.rio.scopeprofiel.sectorfilter_ontbreekt", return_value=None),
        patch("tools.catalog._rio_duo", side_effect=_rio_duo_alles),
    ):
        yield


@pytest.fixture
def zonder_scopekaart(monkeypatch):
    """Voor tests van de beurt met een nagebootst model: geen verduidelijkingskaart uit code vóór het model.

    Of een korte testvraag als "vraag" een maatkaart krijgt (#348), hangt af van de gepinde catalogus;
    zulke tests gaan over wat het model daarna doet. De kaart zelf staat in test_scopevraag.py.
    """
    # agent/__init__ exporteert run(), dat het module-attribuut agent.run overschaduwt.
    run_module = importlib.import_module("agent.run")
    monkeypatch.setattr(run_module, "vaste_vragen", lambda vraag, settings, **_: [])


TEST_SECRET = "test-secret-for-tests"


@pytest.fixture
def app_client(tmp_path, monkeypatch):
    """Factory voor een TestClient op een verse app met een eigen SQLite-bestand (#840).

    `maak()` zet `DATABASE_PATH` op `tmp_path/test.db`. Met `users` staat login aan (`CHAT_USERS` en een vast
    `CHAT_SECRET`), zonder `users` zijn beide gewist en is iedereen `gast`. `env` zet extra variabelen. Daarna herlaadt
    hij de modules in `herlaad`, in die volgorde (ze lezen hun env bij het importeren), roept `init_db()` aan als
    `init_db` waar is, en herlaadt als laatste `server`.
    """
    from fastapi.testclient import TestClient

    from tests.lokaal import LokaleTestClient

    def maak(
        *,
        users: str | None = None,
        env: dict[str, str] | None = None,
        herlaad: tuple[str, ...] = ("core.auth", "persistence.db"),
        init_db: bool = True,
    ) -> TestClient:
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
        if users is None:
            monkeypatch.delenv("CHAT_USERS", raising=False)
            monkeypatch.delenv("CHAT_SECRET", raising=False)
        else:
            monkeypatch.setenv("CHAT_USERS", users)
            monkeypatch.setenv("CHAT_SECRET", TEST_SECRET)
        for naam, waarde in (env or {}).items():
            monkeypatch.setenv(naam, waarde)
        for module in herlaad:
            importlib.reload(importlib.import_module(module))
        if init_db:
            from persistence import db

            db.init_db()
        import server

        importlib.reload(server)
        return LokaleTestClient(server.app)

    return maak
