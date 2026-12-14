"""Zoeken in de gespreksgeschiedenis, op titel en inhoud (#124)."""

import pytest


@pytest.fixture
def client(app_client):
    c = app_client()
    gesprekken = [
        ("c1", "Instroom mbo", 1000, [{"role": "user", "content": "Hoeveel studenten bij ROC Tilburg?"}]),
        ("c2", "Uitval hbo", 2000, [{"role": "assistant", "content": "Eén op de vijf stopt in het eerste jaar."}]),
        ("c3", "Diploma's wo", 3000, [{"role": "user", "content": "rendement"}]),
    ]
    for conv_id, title, ts, messages in gesprekken:
        c.put(f"/api/conversations/{conv_id}", json={"title": title, "timestamp": ts, "messages": messages})
    return c


def _ids(client, **params):
    resp = client.get("/api/conversations", params=params)
    assert resp.status_code == 200
    return [c["id"] for c in resp.json()]


def test_zoekt_in_de_titel(client):
    assert _ids(client, q="uitval") == ["c2"]


def test_zoekt_in_de_berichten(client):
    assert _ids(client, q="tilburg") == ["c1"]


def test_vindt_tekens_buiten_ascii(client):
    assert _ids(client, q="eén op") == ["c2"]


def test_zoekt_niet_in_de_opslagstructuur(client):
    """'content' en 'role' zijn sleutels in de opgeslagen JSON, geen tekst uit het gesprek."""
    assert _ids(client, q="content") == []


def test_lege_zoekterm_geeft_de_gewone_lijst(client):
    assert _ids(client, q="  ") == ["c3", "c2", "c1"]


def test_resultaat_houdt_de_volgorde_en_het_limiet(client):
    assert _ids(client, q="o", limit=2) == ["c3", "c2"]


def test_hits_carry_no_messages(client):
    """Zoeken leest de berichten server-side; de treffers dragen ze niet mee (#509)."""
    [hit] = client.get("/api/conversations", params={"q": "Tilburg"}).json()
    assert hit == {"id": "c1", "title": "Instroom mbo", "timestamp": 1000}


# Per woord, zonder hoofdletters en accenten (#1634), zoals de rapportfilter (#562).


@pytest.fixture
def woorden_client(app_client):
    c = app_client()
    gesprekken = [
        (
            "v1",
            "Hoeveel eerstejaars had de bachelor Verpleegkunde van de HvA in 2024?",
            1000,
            [{"role": "user", "content": "Hoeveel eerstejaars had de bachelor Verpleegkunde van de HvA in 2024?"}],
        ),
        ("v2", "Economië in Tilburg", 2000, [{"role": "assistant", "content": "De opleiding heeft 300 studenten."}]),
        ("v3", "Rendement wo", 3000, [{"role": "user", "content": "Hoeveel studenten economie haalden een diploma?"}]),
        ("v4", "Instroom Fontys", 4000, [{"role": "user", "content": "Welke opleidingen in Eindhoven groeien?"}]),
    ]
    for conv_id, title, ts, messages in gesprekken:
        c.put(f"/api/conversations/{conv_id}", json={"title": title, "timestamp": ts, "messages": messages})
    return c


def test_elk_woord_mag_overal_in_de_titel_staan(woorden_client):
    assert _ids(woorden_client, q="verpleegkunde hva") == ["v1"]


def test_een_woord_dat_ontbreekt_geeft_geen_treffer(woorden_client):
    assert _ids(woorden_client, q="verpleegkunde utrecht") == []


def test_volgorde_en_extra_spaties_tellen_niet(woorden_client):
    assert _ids(woorden_client, q="  hva   verpleegkunde ") == ["v1"]


def test_woorden_mogen_over_titel_en_berichten_verdeeld_zijn(woorden_client):
    """Per gesprek: titel en alle berichten samen ('fontys' in de titel, 'eindhoven' in een bericht)."""
    assert _ids(woorden_client, q="fontys eindhoven") == ["v4"]


def test_accenten_en_hoofdletters_tellen_niet(woorden_client):
    """'economie' vindt 'Economië' in de titel, en 'Economië' vindt 'economie' in een bericht."""
    assert _ids(woorden_client, q="economie") == ["v3", "v2"]
    assert _ids(woorden_client, q="ECONOMIË") == ["v3", "v2"]


def test_een_exacte_zin_vindt_het_gesprek_nog(woorden_client):
    assert _ids(woorden_client, q="bachelor Verpleegkunde van de HvA") == ["v1"]


def test_lege_zoekterm_bij_woorden_geeft_de_gewone_lijst(woorden_client):
    assert _ids(woorden_client, q="   ") == ["v4", "v3", "v2", "v1"]


def test_search_conversations_vouwt_ook_in_de_opslaglaag(woorden_client):
    """De functie zelf, zonder de route: splitsen en vouwen zitten in `persistence.db`, dus SQLite en PostgreSQL
    gedragen zich gelijk (de matching is Python, geen LIKE)."""
    from persistence import db

    assert [c["id"] for c in db.search_conversations("gast", "Hva VERPLEEGKUNDE")] == ["v1"]
    assert [c["id"] for c in db.search_conversations("gast", "economie tilburg")] == ["v2"]


def test_een_ontleed_geschreven_accent_telt_ook_niet(woorden_client):
    """Een titel met een los accentteken (NFD, 'e' plus U+0308) vouwt net zo als een met 'ë'."""
    woorden_client.put(
        "/api/conversations/v5",
        json={"title": "Econom" + "ië in Breda", "timestamp": 5000, "messages": []},
    )
    assert _ids(woorden_client, q="economie breda") == ["v5"]
    assert _ids(woorden_client, q="ECONOMIË BREDA") == ["v5"]


def test_een_woord_twee_keer_is_een_woord(woorden_client):
    assert _ids(woorden_client, q="hva HvA verpleegkunde") == ["v1"]


def test_vouwen_zoals_workbookfilter():
    """NFD, de accenttekens U+0300-U+036F eruit, kleine letters; gewone ASCII alleen kleine letters."""
    from persistence.db import _fold

    assert _fold("Économie") == "economie"
    assert _fold("ECONOMIË") == "economie"
    assert _fold("éë") == "ee"
    assert _fold("Plain ASCII 2024") == "plain ascii 2024"
    assert _fold("Café – 300") == "cafe – 300"


# Een grens aan de zoekterm (#1634, review-security ronde 2): elk woord doorzoekt de hele tekst van elk gesprek, dus
# zonder grens hield één lange `q` de server tientallen seconden bezig. Te lang wordt geweigerd, nooit ingekort: dan
# zou niet meer elk woord hoeven voor te komen.

# 33 woorden van drie letters waarvan er geen in een ander zit: 131 tekens, ruim onder de tekengrens.
_TE_VEEL_WOORDEN = " ".join(f"{a}{b}x" for a in "abcdefghijk" for b in "abc")
# Een lange vraag zoals een gebruiker hem plakt: 200 tekens, 38 woorden, waarvan 30 verschillend.
_LANGE_VRAAG = (
    "Kun je voor mij uitzoeken hoe het aantal mbo-studenten in de zorg en het welzijn zich in de afgelopen zeven jaar "
    "per regio heeft ontwikkeld en of er een verband is met het aantal vacatures in de zorg?"
)


def test_een_te_lange_zoekterm_geeft_422(woorden_client):
    """Hooguit 200 tekens, zoals docs/api.md zegt en het zoekveld toelaat (SEARCH_MAX_CHARS)."""
    from core.foutmeldingen import ONGELDIGE_INVOER

    resp = woorden_client.get("/api/conversations", params={"q": "verpleegkunde " + "x" * 200})
    assert resp.status_code == 422
    assert resp.json() == {"detail": ONGELDIGE_INVOER}  # de validatie van FastAPI, met de melding van de app
    # Precies op de grens zoekt hij gewoon.
    assert _ids(woorden_client, q=("verpleegkunde " * 20)[:200]) == ["v1"]


def test_te_veel_woorden_geeft_422_met_een_melding(woorden_client):
    assert len(_TE_VEEL_WOORDEN.split()) == 33
    resp = woorden_client.get("/api/conversations", params={"q": _TE_VEEL_WOORDEN})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "Zoek met hooguit 32 woorden."
    # Een woord minder is binnen de grens.
    assert _ids(woorden_client, q=_TE_VEEL_WOORDEN.rsplit(" ", 1)[0]) == []


def test_een_lange_geplakte_vraag_vindt_zijn_gesprek_nog(woorden_client):
    """38 woorden, 30 verschillend: binnen de grens, en als exacte zin vindt hij het gesprek (criterium 10)."""
    woorden_client.put(
        "/api/conversations/v6",
        json={"title": "Zorg per regio", "timestamp": 6000, "messages": [{"role": "user", "content": _LANGE_VRAAG}]},
    )
    assert len(_LANGE_VRAAG) == 200
    assert _ids(woorden_client, q=_LANGE_VRAAG) == ["v6"]


def test_een_woord_binnen_een_ander_zoekwoord_telt_niet_mee():
    """Waar 'verpleegkunde' staat, staat 'de' ook: dat woord voegt niets toe en telt niet mee voor de grens."""
    from persistence.db import _search_words

    assert _search_words("de Verpleegkunde DE hva v") == ["verpleegkunde", "hva"]
    assert _search_words("hbo hbo-v") == ["hbo-v"]
    # 25 woorden die allemaal in het alfabet zitten, zijn samen één woord.
    alfabet = "abcdefghijklmnopqrstuvwxyz"
    assert _search_words(" ".join([alfabet] + [alfabet[i : i + 3] for i in range(24)])) == [alfabet]


def test_de_opslaglaag_weigert_ook_zonder_route(woorden_client):
    """De grens zit in `search_conversations` zelf, niet alleen in de route: ook een andere aanroeper zit eraan vast."""
    from persistence import db

    assert (db.MAX_SEARCH_CHARS, db.MAX_SEARCH_WORDS) == (200, 32)
    with pytest.raises(db.SearchQueryTooLong, match="hooguit 32 woorden"):
        db.search_conversations("gast", _TE_VEEL_WOORDEN)
    with pytest.raises(db.SearchQueryTooLong, match="hooguit 200 tekens"):
        db.search_conversations("gast", "verpleegkunde " + "x" * 200)


def test_het_zoekveld_houdt_dezelfde_tekengrens_aan():
    """De zijbalk en Ctrl+K houden bij SEARCH_MAX_CHARS op met typen, zodat de route nooit een 422 geeft om de lengte."""
    import re
    from pathlib import Path

    from persistence.db import MAX_SEARCH_CHARS

    hook = Path(__file__).resolve().parents[1] / "frontend" / "src" / "hooks" / "useConversationSearch.js"
    grens = re.search(r"export const SEARCH_MAX_CHARS = (\d+)", hook.read_text(encoding="utf-8"))
    assert grens, "SEARCH_MAX_CHARS ontbreekt in useConversationSearch.js"
    assert int(grens.group(1)) == MAX_SEARCH_CHARS
