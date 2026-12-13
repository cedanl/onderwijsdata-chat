"""Alles wat de server onder één gebruikersnaam bewaart, in één keer weg (AVG art. 17, #646).

Eén DELETE per soort uit het tabelregister (persistence/gebruikersgegevens.py), in één transactie: `WHERE username = ?`
met de naam, of `WHERE sleutel = ?` met het pseudoniem van de naam voor de tabellen met sleutelsoort `pseudoniem`
(`tokengebruik`, het SRAM-profiel in `oidc_gebruikers`, `geavanceerd`, `herlaadvlaggen` en `wachtende_recepten`;
#1074, #1209). Alles in één transactie: lukt één ervan niet, dan blijft alles staan
(rollback bij SQLite, en de Postgres-pool rolt een niet-gecommitte verbinding terug). Opnieuw proberen is veilig:
een tweede keer verwijdert nul rijen.

Ingetrokken tokens (`revoked_tokens`, `revoked_users`) hebben
geen gebruikersnaam, alleen een hash, en vervallen vanzelf; de route zet er hierna een rij voor alle tokens van het
account bij (#786).
"""

from persistence import db
from persistence.gebruikersgegevens import PER_SOORT

# Per soort zijn ene DELETE, afgeleid uit het register: dezelfde soorten in dezelfde volgorde als export.SOORTEN
# (tests/test_mijn_gegevens_verwijderen.py en tests/test_gebruikersgegevens_register.py bewaken dat).
DELETES: dict[str, str] = {soort: tabel.verwijder_sql for soort, tabel in PER_SOORT.items()}


def verwijder_alles(username: str) -> dict[str, int]:
    """Verwijder alle rijen van deze gebruiker; per soort het aantal verwijderde rijen."""
    with db._connection() as conn:
        aantallen = {
            soort: db._execute(conn, tabel.verwijder_sql, (tabel.sleutel(username),)).rowcount
            for soort, tabel in PER_SOORT.items()
        }
        conn.commit()
    return aantallen
