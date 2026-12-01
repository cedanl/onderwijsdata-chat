"""Het verduidelijkingsformulier (#1306): één blok met alle open vragen, één bevestiging, één verzoek."""

import asyncio

import pytest

from agent import formulier
from core.rate_limit import RateLimiter
from routes import chat

# ── Het formulier zelf ────────────────────────────────────────────────────────


def _form() -> dict:
    return formulier.maak(
        [
            formulier.vraag("sector", "Hbo, wo of mbo?", ["Hbo", "Wo", "Mbo"]),
            formulier.vraag("niveau", "Welk niveau?", ["Bachelor", "Master"], meerdere=True),
            formulier.vraag("leerweg", "Bol of bbl?", ["Bol", "Bbl"], alleen_bij={"vraag": "sector", "optie": "Mbo"}),
        ]
    )


def test_elke_vraag_heeft_precies_een_aanbevolen_optie_en_een_kop():
    v = formulier.vraag("scope", "Welke instelling?", [{"label": "A"}, {"label": "B", "aanbevolen": True}, "C"])
    assert [o.get("aanbevolen", False) for o in v["opties"]] == [False, True, False]
    assert v["kop"] == "Instelling of woonplaats"
    assert formulier.vraag("x", "?", ["A", "B"])["opties"][0]["aanbevolen"] is True
    assert formulier.vraag("x", "?", ["A", "B"], kop="Eigen kop")["kop"] == "Eigen kop"


def test_vragen_die_pas_bij_een_keuze_verschijnen_tellen_per_tak():
    """Vijf vragen in totaal, maar bij elke keuze staan er vier in beeld: ze blijven alle vijf."""
    vragen = [
        formulier.vraag("sector", "?", ["ho", "mbo"]),
        formulier.vraag("a", "?", ["x", "y"], alleen_bij={"vraag": "sector", "optie": "ho"}),
        formulier.vraag("b", "?", ["x", "y"], alleen_bij={"vraag": "sector", "optie": "ho"}),
        formulier.vraag("c", "?", ["x", "y"], alleen_bij={"vraag": "sector", "optie": "mbo"}),
        formulier.vraag("periode", "?", ["x", "y"]),
    ]
    assert formulier.max_zichtbaar(vragen) == 4
    assert [v["sleutel"] for v in formulier.maak(vragen)["vragen"]] == ["sector", "a", "b", "c", "periode"]


def test_een_vraag_te_veel_laat_de_laatste_met_haar_afhankelijke_vragen_vallen():
    vragen = [
        formulier.vraag("a", "?", ["x", "y"]),
        formulier.vraag("b", "?", ["x", "y"]),
        formulier.vraag("c", "?", ["x", "y"]),
        formulier.vraag("d", "?", ["x", "y"]),
        formulier.vraag("e", "?", ["x", "y"]),
        formulier.vraag("kind", "?", ["x", "y"], alleen_bij={"vraag": "e", "optie": "x"}),
    ]
    assert [v["sleutel"] for v in formulier.maak(vragen)["vragen"]] == ["a", "b", "c", "d"]


def test_hoogstens_vier_vragen():
    vragen = [formulier.vraag(f"v{i}", "?", ["A", "B"]) for i in range(6)]
    assert len(formulier.maak(vragen)["vragen"]) == formulier.MAX_VRAGEN == 4


def test_geldige_antwoorden_worden_de_beurt_van_de_gebruiker():
    antwoorden = formulier.toets(
        _form(), {"sector": {"keuze": "Hbo"}, "niveau": {"keuzes": ["Bachelor", "Master"], "anders": " Ad  "}}
    )
    assert antwoorden is not None
    assert formulier.tekst(antwoorden) == "Sector: Hbo\nNiveau: Bachelor, Master, Ad"
    assert [w for a in antwoorden for w in a.waarden] == ["Hbo", "Bachelor", "Master", "Ad"]


def test_een_vraag_met_alleen_bij_telt_alleen_als_die_optie_gekozen_is():
    form = _form()
    mbo = {"sector": {"keuze": "Mbo"}, "niveau": {"keuzes": ["Bachelor"]}}
    assert formulier.toets(form, mbo) is None  # leerweg staat er dan, en heeft geen antwoord
    antwoorden = formulier.toets(form, {**mbo, "leerweg": {"anders": "Allebei"}})
    assert antwoorden is not None and antwoorden[-1].waarden == ["Allebei"]
    # Bij hbo is leerweg verborgen: een antwoord erop maakt het geheel ongeldig.
    assert formulier.toets(form, {**mbo, "sector": {"keuze": "Hbo"}, "leerweg": {"keuze": "Bol"}}) is None


@pytest.mark.parametrize(
    "antwoorden",
    [
        None,
        {},
        "Hbo",
        {"sector": {"keuze": "Hbo"}},  # niveau ontbreekt
        {"sector": {"keuze": "Havo"}, "niveau": {"keuzes": ["Bachelor"]}},  # geen optie
        {"sector": {"keuze": "Hbo", "anders": "ook wo"}, "niveau": {"keuzes": ["Bachelor"]}},  # twee bij één keuze
        {"sector": {"keuzes": ["Hbo", "Wo"]}, "niveau": {"keuzes": ["Bachelor"]}},  # meer zonder `meerdere`
        {"sector": {"keuze": "Hbo"}, "niveau": {"keuzes": ["Bachelor", "Bachelor"]}},  # dubbel
        {"sector": {"anders": "   "}, "niveau": {"keuzes": ["Bachelor"]}},  # lege anders
        {"sector": {"anders": "x" * 301}, "niveau": {"keuzes": ["Bachelor"]}},  # te lang
        {"sector": {"keuze": "Hbo"}, "niveau": {"keuzes": []}},  # niets gekozen
        {"sector": {"keuze": "Hbo"}, "niveau": {"keuzes": ["Bachelor"]}, "regio": {"keuze": "x"}},  # onbekend
    ],
)
def test_ongeldige_antwoorden_worden_geweigerd(antwoorden):
    assert formulier.toets(_form(), antwoorden) is None


# ── De route: één verzoek, verlopen, Wijzig ───────────────────────────────────


@pytest.fixture
def runs(monkeypatch):
    """Elke gestarte beurt, zonder model: de tekst die de beurt van de gebruiker werd."""
    gestart: list[str] = []

    async def nep(content, session, emit, model, **kwargs):
        session["messages"].append({"role": "user", "content": content})
        session["messages"].append({"role": "assistant", "content": "Antwoord."})
        gestart.append(content)

    monkeypatch.setattr(chat, "_process_message", nep)
    monkeypatch.setattr(chat, "_berichtlimiter", RateLimiter(max_attempts=100, window_seconds=600))
    return gestart


def _sessie() -> dict:
    session = chat._new_session()
    session["messages"] = [
        {"role": "user", "content": "Hoeveel instroom?"},
        {"role": "assistant", "content": "Hbo, wo of mbo? (…)"},
    ]
    session["clarify_rondes"] = 0
    session["clarify_keuzes"] = []
    form = _form()
    session[formulier.OPEN] = {**form, "na": 2, "rondes": 0, "keuzes": []}
    return session


def _actie(handler, msg: dict, session: dict) -> list[dict]:
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    async def scenario():
        if task := await handler(msg, session, emit, None):
            await task

    asyncio.run(scenario())
    return events


def _antwoord(session: dict, antwoorden: dict, id_: str | None = None) -> dict:
    return {"id": id_ or session[formulier.OPEN]["id"], "antwoorden": antwoorden}


GOED = {"sector": {"keuze": "Wo"}, "niveau": {"keuzes": ["Master"]}}


def test_het_formulier_start_een_beurt_met_de_keuzes_en_telt_een_ronde(runs):
    session = _sessie()
    events = _actie(chat._handle_formulier, _antwoord(session, GOED), session)

    assert events == []
    assert runs == ["Sector: Wo\nNiveau: Master"]
    assert session["clarify_rondes"] == 1
    assert session["clarify_keuzes"] == ["Wo", "Master"]


def test_het_formulier_is_een_verzoek_voor_de_berichtlimiet(runs, monkeypatch):
    monkeypatch.setattr(chat, "_berichtlimiter", RateLimiter(max_attempts=1, window_seconds=600))
    session = _sessie()
    assert _actie(chat._handle_formulier, _antwoord(session, GOED), session) == []
    # Het tweede verzoek in het venster valt erbuiten: het formulier kostte er dus precies één.
    assert [e["type"] for e in _actie(chat._handle_message, {"content": "En het hbo?"}, session)] == ["error"]


def test_een_onbekend_of_verlopen_formulier_start_niets(runs):
    session = _sessie()
    events = _actie(chat._handle_formulier, _antwoord(session, GOED, "000000000000"), session)
    assert [e["message"] for e in events] == [formulier.VERLOPEN] and runs == []
    assert events[0]["formulier_verlopen"] is True

    _actie(chat._handle_message, {"content": "Een nieuwe vraag"}, session)
    assert formulier.OPEN not in session


def test_ongeldige_antwoorden_starten_niets_en_het_formulier_blijft_open(runs):
    session = _sessie()
    events = _actie(chat._handle_formulier, _antwoord(session, {"sector": {"keuze": "Havo"}}), session)
    assert [e["message"] for e in events] == [formulier.ONGELDIG] and runs == []
    assert session[formulier.OPEN]["id"]
    assert _actie(chat._handle_formulier, _antwoord(session, GOED), session) == [] and len(runs) == 1


def test_wijzig_vervangt_het_vorige_antwoord(runs):
    session = _sessie()
    _actie(chat._handle_formulier, _antwoord(session, GOED), session)
    assert len(session["messages"]) == 4

    _actie(
        chat._handle_formulier,
        _antwoord(session, {"sector": {"keuze": "Hbo"}, "niveau": {"keuzes": ["Bachelor"]}}),
        session,
    )

    assert runs == ["Sector: Wo\nNiveau: Master", "Sector: Hbo\nNiveau: Bachelor"]
    # Het eerste antwoord en zijn beurt zijn weg: de vraag leest alleen de nieuwe keuzes.
    assert [m["content"] for m in session["messages"]] == [
        "Hoeveel instroom?",
        "Hbo, wo of mbo? (…)",
        "Sector: Hbo\nNiveau: Bachelor",
        "Antwoord.",
    ]
    assert session["clarify_rondes"] == 1
    assert session["clarify_keuzes"] == ["Hbo", "Bachelor"]


def test_een_keuze_op_een_oude_kaart_sluit_het_formulier(runs):
    session = _sessie()
    _actie(chat._handle_clarification, {"choice": "Hbo"}, session)
    assert formulier.OPEN not in session


def test_het_formulier_toetst_het_token_zoals_elke_run_actie():
    assert "clarification_form" in chat.RUN_ACTIES and chat.ACTIES["clarification_form"] is chat._handle_formulier
