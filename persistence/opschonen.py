"""Bewaartermijn en opschoning (#485, privacy M5): wat over zijn termijn is, gaat weg; wat actief is, blijft.

Termijnen (besluit 21-10-2026), in te stellen in core/config.py:

- Gesprekken (`conversations`): 90 dagen na de laatste activiteit, de tijd van het laatst opgeslagen bericht
  (`timestamp`). Met het gesprek gaat wat erbij hoort, zoals bij verwijderen door de gebruiker
  (`db.ruim_gesprek_op`): zijn datarecepten en bewijsrijen weg (#875).
- Feedback (`feedback` met `report_title` en vrije tekst, `algemene_feedback`): 90 dagen nadat hij is gegeven
  (`created_at`).
- Datarecepten zonder gesprek (`data_recipes`): 90 dagen na `created_at`; een jonger recept kan bij een gesprek
  horen dat nog wordt opgeslagen.
- Bewijsrijen zonder gesprek (`beurtbewijs`, ADR-009): 90 dagen na `created_at`, zoals een recept zonder gesprek.
- Rapporten en dashboards (`workbooks`): 365 dagen nadat ze voor het laatst zijn opgeslagen of geopend
  (`laatst_gebruikt`). Langer dan een gesprek: een rapport is het resultaat dat je bewaart en terugkijkt.
- Korte staat (`db.verlopen_staat`, #1113): tokengebruik na `TOKENGEBRUIK_DAGEN` (62), ingetrokken sessies en accounts
  (`revoked_tokens`, `revoked_users`) na het verlopen van hun token, SRAM-gebruikersinfo (`oidc_gebruikers`, #984) na
  SESSION_MAX, pogingen in `rate_limit_hits` na hun venster, interne fouten (`interne_fouten`, #1305) na
  `INTERNE_FOUTEN_DAGEN` (30), herlaadvlaggen (`herlaadvlaggen`, #1313) `HERLAADVLAG_DAGEN` (30) nadat ze voor het
  laatst werden gezet en wachtende recepten (`wachtende_recepten`, #1314) `WACHTENDE_RECEPTEN_DAGEN` (30) nadat ze voor
  het laatst werden onthouden.
  De app ruimt die ook op bij de start en bij intrekken, maar een pod die weken niet herstart en waar niemand uitlogt,
  behield ze anders langer dan de termijn in de privacytekst.

Welke tabel welke termijn heeft, staat in het tabelregister (persistence/gebruikersgegevens.py, `Termijn`); de tabellen
en voorwaarden hieronder komen daaruit. Alleen het pad van het gesprek staat hier: wat het gesprek volgt (termijnsoort
`volgt_gesprek`), gaat met het gesprek mee of, zonder gesprek, na de termijn van gesprekken.

Veiligheid: de grens is één expliciet tijdstip (`grenzen`, uit een opgegeven `nu`); een rij precies op de grens
blijft. Een termijn die geen geheel getal is of korter dan 7 dagen, verwijdert niets. Alles gebeurt in één
transactie: bij een fout blijft alles staan (rollback; de verbinding gaat zonder commit dicht). `--droog` telt met
dezelfde voorwaarden en verwijdert niets. De datastore in het geheugen van de app-pod (tools/store.py) is vanuit een
aparte taak niet te bereiken; die is begrensd en verdwijnt bij een herstart.

Aanroep: `python -m persistence.opschonen [--droog]`, ook als CronJob in de Helm-chart (`opschonen` in
charts/onderwijsdata-chat/values.yaml). Uitvoer: alleen de grenzen en aantallen per tabel, nooit een account.
"""

import argparse
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from core import config
from persistence import db
from persistence.gebruikersgegevens import MET_VOORWAARDE, TABELLEN, met_termijn

logger = logging.getLogger(__name__)

MINIMUM_DAGEN = 7

# Het gesprek, en de tabellen die het volgen: hun rijen gaan met hun gesprek mee (`db.ruim_gesprek_op`).
_GESPREK = "conversations"
_VOLGT_GESPREK = tuple(tabel.naam for tabel in met_termijn("volgt_gesprek"))

# Tabellen waarvan de verlopen rijen met één DELETE op hun voorwaarde weggaan: elke andere tabel met een termijn, op
# termijnsoort (gesprekken, rapporten, korte staat) en daarbinnen in de volgorde van het register.
_PER_RIJ = tuple(tabel.naam for soort in MET_VOORWAARDE for tabel in met_termijn(soort) if tabel.naam != _GESPREK)

# De tabellen die de opschoning raakt, in de volgorde van de uitvoer.
SOORTEN = (_GESPREK, *_VOLGT_GESPREK, *_PER_RIJ)


class OngeldigeTermijn(ValueError):
    """Een bewaartermijn die geen geheel aantal dagen van minstens MINIMUM_DAGEN is: er wordt niets verwijderd."""


@dataclass(frozen=True)
class Termijnen:
    gesprekken: int
    rapporten: int


@dataclass(frozen=True)
class Grenzen:
    """Wat vóór deze tijdstippen voor het laatst actief was, is verlopen; een rij precies op de grens blijft."""

    gesprekken: datetime
    rapporten: datetime
    nu: datetime  # voor de korte staat (db.verlopen_staat), die geen termijn uit de config heeft


def _dagen(naam: str, waarde: object) -> int:
    tekst = str(waarde).strip() if waarde is not None else ""
    if not (tekst.isascii() and tekst.isdigit()) or int(tekst) < MINIMUM_DAGEN:
        raise OngeldigeTermijn(f"{naam} moet een geheel aantal dagen zijn, minstens {MINIMUM_DAGEN}; niet {waarde!r}")
    return int(tekst)


_UIT_CONFIG = object()


def termijnen(gesprekken: object = _UIT_CONFIG, rapporten: object = _UIT_CONFIG) -> Termijnen:
    """De getoetste termijnen; zonder argument uit de config (BEWAARTERMIJN_GESPREKKEN_DAGEN, _RAPPORTEN_DAGEN)."""
    if gesprekken is _UIT_CONFIG:
        gesprekken = config.BEWAARTERMIJN_GESPREKKEN_DAGEN
    if rapporten is _UIT_CONFIG:
        rapporten = config.BEWAARTERMIJN_RAPPORTEN_DAGEN
    return Termijnen(
        gesprekken=_dagen("BEWAARTERMIJN_GESPREKKEN_DAGEN", gesprekken),
        rapporten=_dagen("BEWAARTERMIJN_RAPPORTEN_DAGEN", rapporten),
    )


def grenzen(t: Termijnen, nu: datetime) -> Grenzen:
    if nu.tzinfo is None:
        raise ValueError("nu heeft een tijdzone nodig")
    return Grenzen(gesprekken=nu - timedelta(days=t.gesprekken), rapporten=nu - timedelta(days=t.rapporten), nu=nu)


def _iso(tijd: datetime) -> str:
    """Zoals de app `created_at` schrijft (UTC, op de seconde): dan sorteert de tekst als de tijd."""
    return tijd.astimezone(UTC).isoformat(timespec="seconds")


def _bij_gesprek(tabel: str, kolom: str, actief: bool) -> str:
    """Of de rij een (actief) gesprek heeft; actief betekent: laatste activiteit op of na de grens."""
    voorwaarde = " AND c.timestamp >= ?" if actief else ""
    return (
        f"EXISTS (SELECT 1 FROM conversations c WHERE c.id = {tabel}.{kolom} "
        f"AND c.username = {tabel}.username{voorwaarde})"
    )


def _zonder_actief_gesprek(tabel: str, gesprek_s: int, gesprek_iso: str) -> tuple[str, tuple]:
    """Een rij met `conv_id` en `created_at` van een verlopen gesprek, of zonder gesprek en ouder dan de termijn."""
    return (
        f"NOT {_bij_gesprek(tabel, 'conv_id', actief=True)} "
        f"AND (created_at < ? OR {_bij_gesprek(tabel, 'conv_id', actief=False)})",
        (gesprek_s, gesprek_iso),
    )


def _voorwaarden(g: Grenzen) -> dict[str, tuple[str, tuple]]:
    """Per tabel wat verlopen is, als WHERE met parameters. `tel` gebruikt ze letterlijk; `schoon_op` komt op
    hetzelfde uit (tests/test_opschonen.py vergelijkt beide)."""
    gesprek_s, gesprek_iso = int(g.gesprekken.timestamp()), _iso(g.gesprekken)
    # Van een verlopen gesprek, of zonder gesprek en ouder dan de termijn.
    voorwaarden = {tabel: _zonder_actief_gesprek(tabel, gesprek_s, gesprek_iso) for tabel in _VOLGT_GESPREK}
    # De andere elk op hun eigen termijn; de korte staat zoals `db.verlopen_staat`, op `nu`.
    momenten = {"gesprekken": g.gesprekken, "rapporten": g.rapporten, "kort": g.nu}
    for tabel in (_GESPREK, *_PER_RIJ):
        termijn = TABELLEN[tabel].termijn
        voorwaarden[tabel] = termijn.voorwaarde(momenten[termijn.soort])
    return {tabel: voorwaarden[tabel] for tabel in SOORTEN}


def tel(g: Grenzen) -> dict[str, int]:
    """Hoeveel rijen per tabel verlopen zijn; leest alleen."""
    with db._connection() as conn:
        return {
            tabel: int(db._execute(conn, f"SELECT COUNT(*) AS n FROM {tabel} WHERE {waar}", params).fetchone()["n"])
            for tabel, (waar, params) in _voorwaarden(g).items()
        }


def schoon_op(g: Grenzen) -> dict[str, int]:
    """Verwijder wat verlopen is, in één transactie; per tabel het aantal verwijderde rijen."""
    with db._connection() as conn:
        try:
            aantallen = _verwijder(conn, g)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return aantallen


def _verwijder(conn: Any, g: Grenzen) -> dict[str, int]:
    voorwaarden = _voorwaarden(g)
    waar, params = voorwaarden["conversations"]
    gesprekken = db._execute(conn, f"DELETE FROM conversations WHERE {waar} RETURNING id, username", params).fetchall()
    # Per verwijderd gesprek hetzelfde als bij verwijderen door de gebruiker: recepten en bewijsrijen weg.
    aantallen = {_GESPREK: len(gesprekken), **dict.fromkeys(_VOLGT_GESPREK, 0)}
    for rij in gesprekken:
        for tabel, aantal in db.ruim_gesprek_op(conn, rij["username"], rij["id"]).items():
            aantallen[tabel] += aantal
    # Daarna heeft geen recept of bewijsrij nog een verlopen gesprek: wat overblijft van de voorwaarde zijn de rijen
    # zonder gesprek (wezen).
    for tabel in _VOLGT_GESPREK:
        wezen = f"DELETE FROM {tabel} WHERE created_at < ? AND NOT {_bij_gesprek(tabel, 'conv_id', False)}"
        aantallen[tabel] += db._execute(conn, wezen, (_iso(g.gesprekken),)).rowcount
    for tabel in _PER_RIJ:
        waar, params = voorwaarden[tabel]
        aantallen[tabel] = db._execute(conn, f"DELETE FROM {tabel} WHERE {waar}", params).rowcount
    return {tabel: aantallen[tabel] for tabel in SOORTEN}


def _samenvatting(droog: bool, t: Termijnen, g: Grenzen, aantallen: dict[str, int]) -> str:
    soort = "droog, niets verwijderd" if droog else "verwijderd"
    database = "postgres" if db._USE_POSTGRES else "sqlite"
    telling = " ".join(f"{tabel}={aantallen[tabel]}" for tabel in SOORTEN)
    return (
        f"opschonen ({soort}, {database}): gesprekken en feedback vóór {_iso(g.gesprekken)} ({t.gesprekken} dagen), "
        f"rapporten vóór {_iso(g.rapporten)} ({t.rapporten} dagen): {telling}"
    )


def main(argv: list[str] | None = None, nu: datetime | None = None) -> int:
    """0: gelukt; 1: databasefout, niets verwijderd; 2: ongeldige termijn, niets verwijderd."""
    parser = argparse.ArgumentParser(
        prog="python -m persistence.opschonen",
        description="Verwijder gesprekken, feedback en rapporten die over hun bewaartermijn zijn (#485).",
    )
    parser.add_argument("--droog", action="store_true", help="alleen tellen wat zou verdwijnen, niets verwijderen")
    args = parser.parse_args(argv)
    try:
        t = termijnen()
    except OngeldigeTermijn as fout:
        print(f"opschonen geweigerd, niets verwijderd: {fout}", file=sys.stderr)
        return 2
    g = grenzen(t, nu or datetime.now(UTC))
    try:
        aantallen = tel(g) if args.droog else schoon_op(g)
    except Exception as fout:
        # Alleen het type: fouttekst hoort niet in het log (#502); op DEBUG wel de traceback.
        logger.debug("opschonen mislukt", exc_info=True)
        print(f"opschonen mislukt ({type(fout).__name__}), niets verwijderd", file=sys.stderr)
        return 1
    print(_samenvatting(args.droog, t, g, aantallen))
    return 0


if __name__ == "__main__":
    sys.exit(main())
