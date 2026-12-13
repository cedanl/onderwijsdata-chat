"""Alles wat de server onder één gebruikersnaam bewaart, als één JSON-bestand (AVG art. 15, #645).

Per soort een generator van rijen, en `export_json_chunks` die de JSON stuk voor stuk opbouwt: de
kop, daarna per soort `[`, de rijen en `]`. Zo staat de export nooit in zijn geheel in het geheugen,
ook niet met tachtig rapporten van een paar MB HTML (#633). Gesprekken en werkboeken komen daarom als
lijst van ids en daarna één voor één; een verbinding blijft alleen open voor één query, niet over een
`yield` heen, zodat een trage download geen plek in de Postgres-pool vasthoudt (#508).

De soorten, hun volgorde, de SQL en de sleutel per soort komen uit het tabelregister (persistence/gebruikersgegevens.py);
hier staat per soort alleen de lezer, met dezelfde naam als de soort. Elke query filtert op `username = ?`, behalve die van
de tabellen met sleutelsoort `pseudoniem` (`tokengebruik`, `oidc_gebruiker`, `geavanceerd`, `herlaadvlaggen` en
`wachtende_recepten`; #1112, #984, #1269, #1313, #1314): die filteren op `sleutel = ?` met het pseudoniem van de naam en
geven de sleutel niet mee: `tokengebruik` alleen `dag` en
`eenheden` (#1074), `oidc_gebruiker` het bewaarde SRAM-profiel (`gegevens`, ontleed) en `expires_at` (#1209),
`geavanceerd` de keuze (`aan`) en `gewijzigd`, `herlaadvlaggen` per datakey `key`, `dag` en `gewijzigd`,
`wachtende_recepten` per datakey `data_key`, `recipe` (ontleed) en `gewijzigd`. Niet in de export: andermans rijen,
ingetrokken tokens en de `localStorage` van de browser.
Kolomnamen zijn die van de database (`html_content`, zoals `GET /api/workbooks/{id}`). Een nieuwe soort komt achteraan
en verhoogt `SCHEMA_VERSION` niet: hij voegt alleen een sleutel toe. Zo ook `reden_leeg` in een lege `beurtbewijs`-rij
(#1217), `oidc_gebruiker` (#1209), `geavanceerd` (#1269), `hoofdgetal` in een `beurtbewijs`-rij (#1276) en
`herlaadvlaggen` (#1313) en `wachtende_recepten` (#1314).
"""

import json
import logging
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Protocol

from persistence import db
from persistence.gebruikersgegevens import PER_SOORT

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1


def _json_of_tekst(waarde: str | None) -> object:
    """Een JSON-kolom ontleed; None blijft None, en een onleesbare waarde gaat als tekst mee in plaats van te falen."""
    if waarde is None:
        return None
    try:
        return json.loads(waarde)
    except ValueError:
        return waarde


def _rijen(sql: str, params: tuple) -> list[dict]:
    with db._connection() as conn:
        return [dict(r) for r in db._execute(conn, sql, params).fetchall()]


def _rij(sql: str, params: tuple) -> dict | None:
    with db._connection() as conn:
        row = db._execute(conn, sql, params).fetchone()
    return dict(row) if row else None


def _ids(sql: str, username: str) -> list[str]:
    return [r["id"] for r in _rijen(sql, (username,))]


class Lezer(Protocol):
    """De rijen van één soort voor één gebruiker; de naam van de functie is die van de soort."""

    __name__: str

    def __call__(self, username: str, /) -> Iterator[dict]: ...


_LEZERS: dict[str, Lezer] = {}


def _lezer(lezer: Lezer) -> Lezer:
    """Meld de lezer van de soort met dezelfde naam aan; `SOORTEN` zet ze in de volgorde van het register."""
    _LEZERS[lezer.__name__] = lezer
    return lezer


def _query(soort: str, username: str) -> tuple[str, tuple]:
    """De (enige) SELECT van deze soort uit het register, met de sleutel van `username` in die tabel."""
    tabel = PER_SOORT[soort]
    (sql,) = tabel.export_sql
    return sql, (tabel.sleutel(username),)


@_lezer
def conversations(username: str) -> Iterator[dict]:
    """Elk gesprek met zijn berichten, nieuwste eerst; één gesprek tegelijk uit de database."""
    sql_ids, sql_rij = PER_SOORT["conversations"].export_sql
    for conv_id in _ids(sql_ids, username):
        row = _rij(sql_rij, (conv_id, username))
        if row is not None:
            row["messages"] = _json_of_tekst(row["messages"])
            yield row


@_lezer
def workbooks(username: str) -> Iterator[dict]:
    """Elk rapport en dashboard met HTML, berichten, figuren en spec; één werkboek tegelijk uit de database."""
    sql_ids, sql_rij = PER_SOORT["workbooks"].export_sql
    for wb_id in _ids(sql_ids, username):
        row = _rij(sql_rij, (wb_id, username))
        if row is not None:
            for kolom in ("messages", "figures", "dashboard_spec"):
                row[kolom] = _json_of_tekst(row[kolom])
            yield row


@_lezer
def feedback(username: str) -> Iterator[dict]:
    """De antwoorden op de vragen bij een rapport of dashboard."""
    for row in _rijen(*_query("feedback", username)):
        row["answers"] = _json_of_tekst(row["answers"])
        yield row


@_lezer
def algemene_feedback(username: str) -> Iterator[dict]:
    """Wat de gebruiker via de link Feedback stuurde (#600)."""
    yield from _rijen(*_query("algemene_feedback", username))


@_lezer
def data_recipes(username: str) -> Iterator[dict]:
    """Hoe de tabellen van de gesprekken zijn opgehaald (#472)."""
    for row in _rijen(*_query("data_recipes", username)):
        row["recipe"] = _json_of_tekst(row["recipe"])
        yield row


_BEURTBEWIJS_KOLOMMEN = ("lineage", "rekenbewijs", "bronnen", "figuren", "hoofdgetal")
REDEN_LEEG = "geen toolstap in deze beurt"


@_lezer
def beurtbewijs(username: str) -> Iterator[dict]:
    """Wat de server per antwoord vastlegde: herkomst, rekenbewijs en figuurstappen (#993) voor het rapport
    (ADR-009, #875), de bronregels voor een vervolgantwoord (#987) en het hoofdgetal voor "Wijkt af van je eigen
    cijfer?" na heropenen (#1276; zonder hoofdgetal ontbreekt die sleutel).

    Een antwoord zonder toolstap heeft lege verzamelingen (`None`, `""`, `[]` of `{}`). Die rij blijft in de
    export, want die is compleet (AVG), maar krijgt `reden_leeg`, zodat ze niet als ontbrekende data leest (#1217);
    een rij met inhoud krijgt die sleutel niet.
    """
    for row in _rijen(*_query("beurtbewijs", username)):
        for kolom in _BEURTBEWIJS_KOLOMMEN:
            row[kolom] = _json_of_tekst(row[kolom])
        if row["hoofdgetal"] is None:
            # Een antwoord zonder hoofdgetal, of van vóór #1276: geen sleutel, zoals in de database (`NULL`).
            del row["hoofdgetal"]
        if not any(row.get(kolom) for kolom in _BEURTBEWIJS_KOLOMMEN):
            row["reden_leeg"] = REDEN_LEEG
        yield row


@_lezer
def tokengebruik(username: str) -> Iterator[dict]:
    """Hoeveel de vragen van het account het model kostten, één getal per dag (#678, #1074); zonder de sleutel."""
    yield from _rijen(*_query("tokengebruik", username))


@_lezer
def oidc_gebruiker(username: str) -> Iterator[dict]:
    """Het SRAM-profiel van het account (naam, e-mail, organisatie, instelling; #984, #1209): hoogstens één rij, met
    `gegevens` ontleed en `expires_at` (seconden sinds epoch), zonder de sleutel. Een verlopen rij leest de app niet meer
    (`db.oidc_gebruiker_lees`), dus de export toont haar ook niet; lezen houdt de rij hier niet jong."""
    sql, (sleutel,) = _query("oidc_gebruiker", username)
    for row in _rijen(sql, (sleutel, int(time.time()))):
        row["gegevens"] = _json_of_tekst(row["gegevens"])
        yield row


@_lezer
def geavanceerd(username: str) -> Iterator[dict]:
    """De instelling "Geavanceerd" van het account (#1269): hoogstens één rij, `aan` (ja/nee) en `gewijzigd` (ms sinds
    epoch), zonder de sleutel. Geen rij: de gebruiker koos nog niets, dan staat ze uit."""
    for row in _rijen(*_query("geavanceerd", username)):
        yield {"aan": bool(row["aan"]), "gewijzigd": row["gewijzigd"]}


@_lezer
def herlaadvlaggen(username: str) -> Iterator[dict]:
    """Welke data voor het account opnieuw bij de bron is opgehaald, na een herstart of op een andere pod (#1313): per
    datakey (`key`) de dag (`dag`, dd-mm-jjjj) en `gewijzigd` (ms sinds epoch), zonder de sleutel."""
    yield from _rijen(*_query("herlaadvlaggen", username))


@_lezer
def wachtende_recepten(username: str) -> Iterator[dict]:
    """De recepten van data die het account maakte en die nog op een opgeslagen gesprek wachten (#1314): per datakey
    (`data_key`) het recept (`recipe`, ontleed, zoals bij `data_recipes`) en `gewijzigd` (ms sinds epoch), zonder de
    sleutel."""
    for row in _rijen(*_query("wachtende_recepten", username)):
        yield {**row, "recipe": _json_of_tekst(row["recipe"])}


# Per soort uit het register zijn lezer, in de volgorde van het register. Een soort zonder lezer faalt hier al bij het
# importeren; een lezer zonder soort laat tests/test_gebruikersgegevens_register.py falen.
SOORTEN: dict[str, Lezer] = {soort: _LEZERS[soort] for soort in PER_SOORT}


def _dump(waarde: object) -> str:
    return json.dumps(waarde, ensure_ascii=False)


def export_json_chunks(username: str, nu: datetime | None = None) -> Iterator[str]:
    """De export als JSON-tekst in stukken: de kop, dan per soort een lijst, rij voor rij.

    De regelovergang komt alleen als laatste teken: daaraan ziet de frontend dat het bestand compleet is
    (`downloadMijnGegevens`), want `json.dumps` schrijft er binnen een tekst nooit een. Op INFO alleen het
    aantal rijen per soort, nooit de inhoud of de gebruikersnaam (#475).
    """
    exported_at = (nu or datetime.now(UTC)).isoformat(timespec="seconds")
    yield f'{{"schema_version": {SCHEMA_VERSION}, "exported_at": {_dump(exported_at)}, "username": {_dump(username)}'
    aantallen: dict[str, int] = {}
    for soort, rijen in SOORTEN.items():
        yield f", {_dump(soort)}: ["
        aantal = 0
        for rij in rijen(username):
            yield (", " if aantal else "") + _dump(rij)
            aantal += 1
        yield "]"
        aantallen[soort] = aantal
    yield "}\n"
    logger.info("export mijn gegevens: %s", ", ".join(f"{soort}={n}" for soort, n in aantallen.items()))
