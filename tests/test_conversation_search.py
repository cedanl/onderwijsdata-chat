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
