"""Het register van alle tabellen: wat er per gebruiker staat, onder welke sleutel, en hoe lang (AVG art. 5, 15 en 17).

Elke tabel van het schema (`_SCHEMA` in persistence/db.py) staat hier precies één keer, met:

- de sleutelsoort: `username` (de accountnaam staat in de kolom `username`), `pseudoniem` (een HMAC van de accountnaam
  in de kolom `sleutel`, met per tabel een eigen domein; core/pseudoniem.py) of `geen` (de tabel bewaart niets van
  één account; de regel zegt waarom);
- bij een tabel per gebruiker: de naam van de soort in de export en bij verwijderen, de SELECT's van de export en de
  DELETE van "verwijder al mijn gegevens";
- de bewaartermijn (`Termijn`).

Export (persistence/export.py), verwijderen (persistence/verwijderen.py) en opschonen (persistence/opschonen.py en
`db.verlopen_staat`) lezen uit dit register; er is geen tweede lijst. tests/test_gebruikersgegevens_register.py
vergelijkt het register met de tabellen van een gemigreerde database, in beide richtingen: een nieuwe `CREATE TABLE`
zonder regel hier laat die test falen.

Een nieuwe tabel met gegevens van een gebruiker komt dus hier bij, met een export-lezer in persistence/export.py
(dezelfde naam als de soort). Een nieuwe soort komt in de export achteraan.

Dit register importeert niets uit `db` (dat leest juist hieruit); alleen core/pseudoniem.py.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from core.pseudoniem import TOKENGEBRUIK_DOMEIN, pseudoniem

# ── Domeinen van de pseudoniemen ──────────────────────────────────────────────────────────────────────────────────
# Per tabel een ander domein (core/pseudoniem.py): dezelfde accountnaam geeft in elke tabel een ander pseudoniem, zodat
# de tabellen niet aan elkaar te koppelen zijn. Een domein verandert nooit: dan vinden export en verwijderen de rijen
# van vóór die wijziging niet meer. `tokengebruik` staat in core/pseudoniem.py (`TOKENGEBRUIK_DOMEIN`), bij het boeken.
OIDC_PSEUDONIEM_DOMEIN = "oidc_gebruiker"
GEAVANCEERD_PSEUDONIEM_DOMEIN = "geavanceerd"
HERLAADVLAG_PSEUDONIEM_DOMEIN = "herlaadvlag"
WACHTEND_RECEPT_PSEUDONIEM_DOMEIN = "wachtend_recept"

# ── Vaste termijnen van de korte staat ────────────────────────────────────────────────────────────────────────────
# Genoeg voor deze en de vorige maand van het tokenbudget.
TOKENGEBRUIK_DAGEN = 62
INTERNE_FOUTEN_DAGEN = 30
# Na het laatste zetten van de vlag, en na het laatste onthouden van het recept.
HERLAADVLAG_DAGEN = 30
WACHTENDE_RECEPTEN_DAGEN = 30

_DAG_S = 86400

Sleutelsoort = Literal["username", "pseudoniem", "geen"]
Termijnsoort = Literal["gesprekken", "rapporten", "kort", "volgt_gesprek", "geen"]

# Termijnsoorten met een eigen voorwaarde per rij, in de volgorde van de uitvoer van de opschoning.
MET_VOORWAARDE: tuple[Termijnsoort, ...] = ("gesprekken", "rapporten", "kort")


@dataclass(frozen=True)
class Termijn:
    """Wanneer een rij verloopt.

    - `gesprekken` / `rapporten`: de termijn uit de config (`BEWAARTERMIJN_GESPREKKEN_DAGEN`, `_RAPPORTEN_DAGEN`,
      getoetst in persistence/opschonen.py). `grens` maakt van het tijdstip "nu min de termijn" de parameter van `waar`.
    - `kort`: een vaste termijn uit dit register, of de vervaltijd die in de rij zelf staat; `grens` maakt van `nu`
      de parameter van `waar` (`db.verlopen_staat`).
    - `volgt_gesprek`: de rij gaat met haar gesprek weg (`db.ruim_gesprek_op`); de opschoning ruimt een rij zonder
      gesprek op na de termijn van gesprekken (persistence/opschonen.py).
    - `geen`: geen termijn; `toelichting` zegt wanneer de rij dan wel weggaat.
    """

    soort: Termijnsoort
    waar: str = ""
    grens: Callable[[datetime], object] | None = None
    toelichting: str = ""

    def __post_init__(self) -> None:
        if (self.soort in MET_VOORWAARDE) != bool(self.waar and self.grens):
            raise ValueError(f"termijn {self.soort}: een voorwaarde met grens hoort precies bij {MET_VOORWAARDE}")
        if self.soort == "geen" and not self.toelichting:
            raise ValueError("een tabel zonder termijn zegt waarom")

    def voorwaarde(self, moment: datetime) -> tuple[str, tuple]:
        """De WHERE met haar parameter: wat vóór `moment` (bij `kort`: nu) verlopen is."""
        if self.grens is None:
            raise ValueError(f"termijn {self.soort} heeft geen voorwaarde per rij")
        return self.waar, (self.grens(moment),)


@dataclass(frozen=True)
class Tabel:
    """Eén tabel van het schema."""

    naam: str
    sleutelsoort: Sleutelsoort
    termijn: Termijn
    # De naam in de export en in het antwoord van verwijderen (meestal de tabelnaam).
    soort: str | None = None
    # Het domein van het pseudoniem, alleen bij sleutelsoort `pseudoniem`.
    domein: str | None = None
    # De SELECT's van de export, in de volgorde waarin persistence/export.py ze draait.
    export_sql: tuple[str, ...] = ()
    # Bij sleutelsoort `geen`: waarom de tabel niets van één account bewaart.
    reden: str = ""

    def __post_init__(self) -> None:
        per_gebruiker = self.sleutelsoort != "geen"
        if per_gebruiker != bool(self.soort and self.export_sql) or per_gebruiker == bool(self.reden):
            raise ValueError(
                f"{self.naam}: een tabel per gebruiker heeft een soort en export-SQL, een andere een reden"
            )
        if (self.sleutelsoort == "pseudoniem") != bool(self.domein):
            raise ValueError(f"{self.naam}: een domein hoort precies bij sleutelsoort pseudoniem")

    @property
    def kolom(self) -> str:
        """De kolom met de sleutel van de gebruiker: `username`, of `sleutel` met het pseudoniem."""
        if self.sleutelsoort == "geen":
            raise ValueError(f"{self.naam} bewaart niets per gebruiker")
        return "username" if self.sleutelsoort == "username" else "sleutel"

    @property
    def verwijder_sql(self) -> str:
        """De DELETE van alle rijen van één gebruiker, met zijn sleutel (`sleutel`) als parameter."""
        return f"DELETE FROM {self.naam} WHERE {self.kolom} = ?"

    def sleutel(self, gebruiker: str) -> str:
        """Waaronder de rijen van `gebruiker` in deze tabel staan: de naam zelf, of zijn pseudoniem."""
        if self.domein is not None:
            return pseudoniem(self.domein, gebruiker)
        if self.sleutelsoort == "username":
            return gebruiker
        raise ValueError(f"{self.naam} bewaart niets per gebruiker")


def _seconden(moment: datetime) -> int:
    return int(moment.timestamp())


def _ms(moment: datetime) -> int:
    return _seconden(moment) * 1000


def _iso(moment: datetime) -> str:
    """Zoals de app `created_at` schrijft (UTC, op de seconde): dan sorteert de tekst als de tijd."""
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def _seconden_min(dagen: int) -> Callable[[datetime], int]:
    return lambda nu: _seconden(nu) - dagen * _DAG_S


def _ms_min(dagen: int) -> Callable[[datetime], int]:
    return lambda nu: (_seconden(nu) - dagen * _DAG_S) * 1000


def _dag_min(dagen: int) -> Callable[[datetime], str]:
    return lambda nu: (nu.astimezone(UTC).date() - timedelta(days=dagen)).isoformat()


_GESPREK = Termijn("gesprekken", "created_at < ?", _iso)
_VOLGT_GESPREK = Termijn("volgt_gesprek")

# In de volgorde van de export (persistence/export.py), met de tabellen zonder gebruiker ertussen; de opschoning
# ordent op termijnsoort (`MET_VOORWAARDE`) en daarbinnen op deze volgorde.
REGISTER: tuple[Tabel, ...] = (
    Tabel(
        "conversations",
        "username",
        Termijn("gesprekken", "timestamp < ?", _seconden),
        soort="conversations",
        export_sql=(
            "SELECT id FROM conversations WHERE username = ? ORDER BY timestamp DESC, id DESC",
            "SELECT id, title, timestamp, messages FROM conversations WHERE id = ? AND username = ?",
        ),
    ),
    Tabel(
        "workbooks",
        "username",
        Termijn("rapporten", "laatst_gebruikt < ?", _seconden),
        soort="workbooks",
        export_sql=(
            "SELECT id FROM workbooks WHERE username = ? ORDER BY created_at DESC, id DESC",
            "SELECT id, title, description, instelling, created_at, messages, figures, html_content, dashboard_spec "
            "FROM workbooks WHERE id = ? AND username = ?",
        ),
    ),
    Tabel(
        "feedback",
        "username",
        _GESPREK,
        soort="feedback",
        export_sql=(
            "SELECT id, workbook_id, report_type, report_title, instelling, answers, created_at FROM feedback "
            "WHERE username = ? ORDER BY created_at, id",
        ),
    ),
    Tabel(
        "algemene_feedback",
        "username",
        _GESPREK,
        soort="algemene_feedback",
        export_sql=(
            "SELECT id, soort, tekst, pagina, created_at FROM algemene_feedback WHERE username = ? "
            "ORDER BY created_at, id",
        ),
    ),
    Tabel(
        "data_recipes",
        "username",
        _VOLGT_GESPREK,
        soort="data_recipes",
        export_sql=(
            "SELECT conv_id, data_key, recipe, created_at FROM data_recipes "
            "WHERE username = ? ORDER BY created_at, conv_id, data_key",
        ),
    ),
    Tabel(
        "beurtbewijs",
        "username",
        _VOLGT_GESPREK,
        soort="beurtbewijs",
        export_sql=(
            "SELECT conv_id, tekst_hash, lineage, rekenbewijs, bronnen, figuren, hoofdgetal, created_at FROM beurtbewijs "
            "WHERE username = ? ORDER BY created_at, conv_id, tekst_hash",
        ),
    ),
    Tabel(
        "tokengebruik",
        "pseudoniem",
        Termijn("kort", "dag < ?", _dag_min(TOKENGEBRUIK_DAGEN)),
        soort="tokengebruik",
        domein=TOKENGEBRUIK_DOMEIN,
        export_sql=("SELECT dag, eenheden FROM tokengebruik WHERE sleutel = ? ORDER BY dag",),
    ),
    Tabel(
        "revoked_tokens",
        "geen",
        # De rij vervalt met het token: daarna faalt het toch al op zijn vervaltijd.
        Termijn("kort", "expires_at < ?", _seconden),
        reden="alleen sha256 van een token, geen accountnaam",
    ),
    Tabel(
        "revoked_users",
        "geen",
        Termijn("kort", "expires_at < ?", _seconden),
        reden="alleen sha256 van de accountnaam, gezet bij het verwijderen van al zijn gegevens",
    ),
    Tabel(
        "oidc_gebruikers",
        "pseudoniem",
        # Na SESSION_MAX: de vervaltijd staat in de rij.
        Termijn("kort", "expires_at <= ?", _seconden),
        soort="oidc_gebruiker",
        domein=OIDC_PSEUDONIEM_DOMEIN,
        export_sql=("SELECT gegevens, expires_at FROM oidc_gebruikers WHERE sleutel = ? AND expires_at > ?",),
    ),
    Tabel(
        "rate_limit_hits",
        "geen",
        # Als de poging uit het venster van de limiet valt.
        Termijn("kort", "verloopt <= ?", _ms),
        reden="een HMAC van accountnaam of adres per limiet, alleen voor de duur van het venster",
    ),
    Tabel(
        "interne_fouten",
        "geen",
        Termijn("kort", "tijd < ?", _seconden_min(INTERNE_FOUTEN_DAGEN)),
        reden="type, plek en versie van een fout, zonder accountnaam, vraag of fouttekst",
    ),
    Tabel(
        "geavanceerd",
        "pseudoniem",
        Termijn("geen", toelichting="blijft tot de gebruiker alles verwijdert; geen rij betekent uit"),
        soort="geavanceerd",
        domein=GEAVANCEERD_PSEUDONIEM_DOMEIN,
        export_sql=("SELECT aan, gewijzigd FROM geavanceerd WHERE sleutel = ?",),
    ),
    Tabel(
        "herlaadvlaggen",
        "pseudoniem",
        Termijn("kort", "gewijzigd < ?", _ms_min(HERLAADVLAG_DAGEN)),
        soort="herlaadvlaggen",
        domein=HERLAADVLAG_PSEUDONIEM_DOMEIN,
        export_sql=("SELECT key, dag, gewijzigd FROM herlaadvlaggen WHERE sleutel = ? ORDER BY gewijzigd, key",),
    ),
    Tabel(
        "wachtende_recepten",
        "pseudoniem",
        Termijn("kort", "gewijzigd < ?", _ms_min(WACHTENDE_RECEPTEN_DAGEN)),
        soort="wachtende_recepten",
        domein=WACHTEND_RECEPT_PSEUDONIEM_DOMEIN,
        export_sql=(
            "SELECT data_key, recipe, gewijzigd FROM wachtende_recepten WHERE sleutel = ? ORDER BY gewijzigd, data_key",
        ),
    ),
    Tabel(
        "schema_migrations",
        "geen",
        Termijn("geen", toelichting="blijft zolang de database bestaat"),
        reden="de namen van de uitgevoerde migraties",
    ),
)

TABELLEN: dict[str, Tabel] = {tabel.naam: tabel for tabel in REGISTER}

# De tabellen met gegevens per gebruiker, per soort (de naam in export en verwijderen), in de volgorde van de export.
# Precies de tabellen met een sleutelsoort: `Tabel` eist een soort bij elke tabel per gebruiker.
PER_SOORT: dict[str, Tabel] = {soort: tabel for tabel in REGISTER if (soort := tabel.soort)}


def met_termijn(soort: Termijnsoort) -> tuple[Tabel, ...]:
    """De tabellen met deze termijnsoort, in de volgorde van het register."""
    return tuple(tabel for tabel in REGISTER if tabel.termijn.soort == soort)
