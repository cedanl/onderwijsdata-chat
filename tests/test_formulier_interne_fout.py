"""Na een keuze op het verduidelijkingsformulier geen interne fout (#1305).

De audit van 30-11 kreeg vier keer "Er ging intern iets mis" na een keuze op de oude modelkaart (`clarify_scope`, weg
sinds #1319). De oorzaak is niet meer na te gaan: het log van de pod was weg. Deze tests lopen dezelfde stromen met het
formulier van nu door de echte handlers en de echte beurt (agent/run.py), met alleen het model nagebootst: een vage vraag,
het formulier uit code of van het model, het antwoord, Wijzig, een oude keuzeknop, een verlopen of kapot formulier, en
drie sessies van één account tegelijk. Geen enkele stroom mag een melding met fout-ID geven of een rij in
`interne_fouten` achterlaten; een formulier dat niet (meer) klopt geeft de vaste melding, nooit een uitzondering.
"""

import asyncio
import importlib
import json
import logging
import sqlite3
from pathlib import Path

import pytest

from agent import formulier
from agent.scopevraag import Kaart
from agent.stream import StreamResult
from core import errors
from persistence import db
from routes import chat

run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")

TOOL = "formulier_voorleggen"
VAAG = "studentenwelzijn"
_FIXTURE = (
    Path(__file__).resolve().parent.parent / "frontend" / "src" / "__tests__" / "fixtures" / "herstelClarify.json"
)

MODELVRAGEN = {
    "vragen": [
        {
            "vraag": "Welk aspect van welzijn bedoel je?",
            "opties": [{"label": "Mentale gezondheid", "aanbevolen": True}, {"label": "Prestatiedruk"}],
        }
    ]
}

KAARTEN = [
    Kaart("scope", "Over welke instelling of woonplaats gaat het?", [{"label": "Landelijk"}, {"label": "Utrecht"}]),
    Kaart("maat", "Welke maat bedoel je?", [{"label": "Ingeschrevenen"}, {"label": "Eerstejaars"}]),
]


def _antwoordtekst(vraag: str) -> str:
    return f"Dit gaat over je vraag: {vraag}"


def _formulieraanroep(call_id: str = "f1") -> StreamResult:
    return StreamResult(text="", tool_calls=[{"id": call_id, "name": TOOL, "arguments": json.dumps(MODELVRAGEN)}])


@pytest.fixture
def model(monkeypatch):
    """Een nagebootst model, per vraag (de eerste gebruikersbeurt): eerst de rondes in `script[vraag]`, daarna een
    antwoord dat die vraag noemt. Zo lopen sessies tegelijk zonder elkaars rondes te pakken, en is te zien welk
    antwoord bij welke sessie hoort."""
    script: dict[str, list[StreamResult]] = {}

    async def fake_completion(*args, **kwargs):
        vraag = next(m["content"] for m in kwargs["messages"] if m.get("role") == "user")
        # Een andere sessie krijgt hier de beurt: zo lopen de beurten in de test tegelijk echt door elkaar.
        await asyncio.sleep(0)
        rondes = script.get(vraag) or []
        return rondes.pop(0) if rondes else StreamResult(text=_antwoordtekst(vraag), tool_calls=[])

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return stream

    async def binnen(session, emit):
        return True

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(chat, "_binnen_limiet", binnen)
    monkeypatch.setattr(chat, "_model", lambda session: "openai/gpt-4o")
    monkeypatch.setattr(chat, "AUTH_ENABLED", False)
    return script


@pytest.fixture
def codekaarten(monkeypatch):
    """Het formulier uit code: elke nieuwe vraag krijgt de vragen naar plaats en maat (`_vaste_verduidelijking`)."""
    monkeypatch.setattr(run_module, "vaste_vragen", lambda vraag, settings, **_: list(KAARTEN))


@pytest.fixture
def fouten(tmp_path, monkeypatch, caplog):
    """Een eigen database met `interne_fouten`, en het bewaren aan; geeft een functie die alle interne fouten van de test
    teruggeeft, uit de database en uit het log."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    db.init_db()
    monkeypatch.setattr(errors, "BEWAREN", True)
    caplog.set_level(logging.ERROR, logger="core.errors")

    def alle() -> dict[str, list]:
        # Eén schrijfthread: wat ervoor in de rij stond, is geschreven als deze lege taak klaar is.
        errors._BEWAARDER.submit(lambda: None).result(timeout=5)
        rijen = (
            sqlite3.connect(tmp_path / "test.db").execute("SELECT waar, kenmerk, plek FROM interne_fouten").fetchall()
        )
        log = [r.getMessage() for r in caplog.records if r.getMessage().startswith("Interne fout")]
        return {"db": rijen, "log": log}

    return alle


def _met_emit(events: list[dict]):
    async def emit(event):
        events.append(event)

    return emit


async def _actie_async(actie: str, msg: dict, session: dict, events: list[dict]) -> None:
    taak = await chat.ACTIES[actie]({"action": actie, **msg}, session, _met_emit(events), None)
    if taak is not None:
        await taak


def _actie(actie: str, msg: dict, session: dict) -> list[dict]:
    events: list[dict] = []
    asyncio.run(_actie_async(actie, msg, session, events))
    return events


def _soort(events: list[dict], soort: str) -> list[dict]:
    return [e for e in events if e["type"] == soort]


def _zonder_interne_fout(events: list[dict], fouten) -> None:
    assert not [e for e in _soort(events, "error") if "fout-ID" in e.get("message", "")], events
    assert fouten() == {"db": [], "log": []}


def _antwoord(session: dict, antwoorden, id_: object = None) -> dict:
    return {"id": session[formulier.OPEN]["id"] if id_ is None else id_, "antwoorden": antwoorden}


# ── Criterium 1a/1b: vage vraag, formulier, antwoord ──────────────────────────


@pytest.mark.usefixtures("codekaarten")
def test_formulier_uit_code_en_het_antwoord_geven_geen_interne_fout(model, fouten):
    session = chat._new_session()

    events = _actie("message", {"content": "Hoeveel studenten zijn er?"}, session)

    [form] = _soort(events, "clarification")
    assert form["vast"] is True and [v["sleutel"] for v in form["vragen"]] == ["scope", "maat"]
    assert session[formulier.OPEN]["id"] == form["id"]

    antwoorden = {"scope": {"keuze": "Utrecht"}, "maat": {"keuze": "Eerstejaars"}}
    events += _actie("clarification_form", _antwoord(session, antwoorden), session)

    assert _antwoordtekst("Hoeveel studenten zijn er?") in _soort(events, "message_end")[-1]["content"]
    assert session["clarify_rondes"] == 1 and session["clarify_keuzes"] == ["Utrecht", "Eerstejaars"]
    _zonder_interne_fout(events, fouten)


@pytest.mark.usefixtures("zonder_scopekaart")
def test_formulier_van_het_model_en_het_antwoord_geven_geen_interne_fout(model, fouten):
    model[VAAG] = [_formulieraanroep()]
    session = chat._new_session()

    events = _actie("message", {"content": VAAG}, session)

    [form] = _soort(events, "clarification")
    assert "vast" not in form and session[formulier.OPEN]["id"] == form["id"]

    events += _actie("clarification_form", _antwoord(session, {"v1": {"keuze": "Prestatiedruk"}}), session)

    assert _antwoordtekst(VAAG) in _soort(events, "message_end")[-1]["content"]
    assert session["clarify_keuzes"] == ["Prestatiedruk"]
    _zonder_interne_fout(events, fouten)


@pytest.mark.usefixtures("zonder_scopekaart")
def test_een_vrij_antwoord_bij_anders_geeft_geen_interne_fout(model, fouten):
    model[VAAG] = [_formulieraanroep()]
    session = chat._new_session()
    events = _actie("message", {"content": VAAG}, session)

    events += _actie("clarification_form", _antwoord(session, {"v1": {"anders": "Eenzaamheid"}}), session)

    assert _soort(events, "message_end") and session["clarify_keuzes"] == ["Eenzaamheid"]
    _zonder_interne_fout(events, fouten)


# ── Criterium 1c: een keuze op de oude kaart ──────────────────────────────────


def _oud_gesprek(tot: int) -> list[dict]:
    return json.loads(_FIXTURE.read_text(encoding="utf-8"))["messages"][:tot]


@pytest.mark.usefixtures("zonder_scopekaart")
@pytest.mark.parametrize(("tot", "keuze"), [(6, "2023/24"), (10, "Alle jaren")], ids=["open kaart", "heel gesprek"])
def test_een_keuze_op_de_oude_kaart_in_een_heropend_gesprek(model, fouten, tot, keuze):
    """Een opgeslagen gesprek met een `clarify_scope`-aanroep en zijn kaart, heropend na een herstart (een verse sessie:
    geen `current_model`, geen open formulier), en dan de knop van die kaart."""
    session = chat._new_session()
    events = _actie("history", {"messages": _oud_gesprek(tot), "conv_id": None}, session)
    assert session["current_model"] is None

    events += _actie("clarification_choice", {"choice": keuze}, session)

    assert _antwoordtekst("Hoeveel mbo-studenten zijn er?") in _soort(events, "message_end")[-1]["content"]
    assert session["clarify_keuzes"] == [keuze] and session["messages"][-2]["content"] == keuze
    _zonder_interne_fout(events, fouten)


@pytest.mark.usefixtures("zonder_scopekaart")
def test_een_keuze_op_de_oude_kaart_met_de_aanroep_nog_in_het_lopende_gesprek(model, fouten):
    """Het gesprek van vóór de uitrol, met de aanroep en het toolresultaat zelf nog in de historie."""
    session = chat._new_session()
    session["messages"] = [{k: v for k, v in m.items() if k != "id"} for m in _oud_gesprek(5)]
    assert session["messages"][3]["tool_calls"][0]["function"]["name"] == "clarify_scope"

    events = _actie("clarification_choice", {"choice": "2023/24"}, session)

    assert _soort(events, "message_end")
    _zonder_interne_fout(events, fouten)


# ── Criterium 1d: Wijzig, verlopen, geen formulier, ongeldige antwoorden ──────


@pytest.mark.usefixtures("codekaarten")
def test_wijzig_met_hetzelfde_formulier_geeft_geen_interne_fout(model, fouten):
    session = chat._new_session()
    events = _actie("message", {"content": "Hoeveel studenten zijn er?"}, session)
    form_id = session[formulier.OPEN]["id"]
    eerste = {"scope": {"keuze": "Utrecht"}, "maat": {"keuze": "Eerstejaars"}}
    tweede = {"scope": {"keuze": "Landelijk"}, "maat": {"keuze": "Ingeschrevenen"}}

    events += _actie("clarification_form", _antwoord(session, eerste, form_id), session)
    events += _actie("clarification_form", _antwoord(session, tweede, form_id), session)

    assert len(_soort(events, "message_end")) == 2
    assert session["clarify_keuzes"] == ["Landelijk", "Ingeschrevenen"] and session["clarify_rondes"] == 1
    gebruiker = [m["content"] for m in session["messages"] if m["role"] == "user"]
    assert gebruiker == ["Hoeveel studenten zijn er?", "Instelling of woonplaats: Landelijk\nMaat: Ingeschrevenen"]
    _zonder_interne_fout(events, fouten)


def _verlopen(events: list[dict]) -> bool:
    return [(e["message"], e.get("formulier_verlopen")) for e in events] == [(formulier.VERLOPEN, True)]


@pytest.mark.usefixtures("codekaarten")
@pytest.mark.parametrize("id_", ["000000000000", "", None, 12, ["x"], {"id": 1}], ids=repr)
def test_een_verlopen_of_vreemd_formulier_id_geeft_de_vaste_melding(model, fouten, id_):
    session = chat._new_session()
    _actie("message", {"content": "Hoeveel studenten zijn er?"}, session)
    voor = list(session["messages"])

    events = _actie("clarification_form", {"id": id_, "antwoorden": {"scope": {"keuze": "Utrecht"}}}, session)

    assert _verlopen(events) and session["messages"] == voor
    _zonder_interne_fout(events, fouten)


@pytest.mark.parametrize("msg", [{}, {"id": "abc"}, {"id": "abc", "antwoorden": {"scope": {"keuze": "Utrecht"}}}])
def test_zonder_open_formulier_de_vaste_melding(model, fouten, msg):
    """Ook na een herstart: een verse sessie heeft geen formulier en geen model."""
    session = chat._new_session()

    events = _actie("clarification_form", msg, session)

    assert _verlopen(events) and session["messages"] == []
    _zonder_interne_fout(events, fouten)


TE_LANG = "x" * (formulier.MAX_ANDERS + 1)


@pytest.mark.usefixtures("codekaarten")
@pytest.mark.parametrize(
    "antwoorden",
    [
        None,
        {},
        [],
        "Utrecht",
        12,
        {"scope": None, "maat": None},
        {"scope": {"keuze": "Utrecht"}},
        {"scope": {"keuze": None}, "maat": {"keuze": "Eerstejaars"}},
        {"scope": {"keuze": ["Utrecht"]}, "maat": {"keuze": "Eerstejaars"}},
        {"scope": {"keuzes": {"a": 1}}, "maat": {"keuze": "Eerstejaars"}},
        {"scope": {"keuzes": [["Utrecht"]]}, "maat": {"keuze": "Eerstejaars"}},
        {"scope": {"keuzes": ["Utrecht", "Landelijk"]}, "maat": {"keuze": "Eerstejaars"}},
        {"scope": {"anders": ""}, "maat": {"keuze": "Eerstejaars"}},
        {"scope": {"anders": 5}, "maat": {"keuze": "Eerstejaars"}},
        {"scope": {"anders": TE_LANG}, "maat": {"keuze": "Eerstejaars"}},
        {"scope": {"keuze": "Utrecht"}, "maat": {"keuze": "Eerstejaars"}, "onbekend": {"keuze": "x"}},
    ],
    ids=lambda a: repr(a)[:40],
)
def test_antwoorden_van_de_verkeerde_vorm_geven_de_vaste_melding(model, fouten, antwoorden):
    session = chat._new_session()
    _actie("message", {"content": "Hoeveel studenten zijn er?"}, session)
    open_form = dict(session[formulier.OPEN])
    voor = list(session["messages"])

    events = _actie("clarification_form", _antwoord(session, antwoorden), session)

    assert [e["message"] for e in events] == [formulier.ONGELDIG]
    assert session[formulier.OPEN] == open_form and session["messages"] == voor and session["clarify_rondes"] == 0
    _zonder_interne_fout(events, fouten)


@pytest.mark.usefixtures("codekaarten")
def test_een_antwoord_boven_de_berichtlengte_geeft_de_lengtemelding(model, fouten, monkeypatch):
    session = chat._new_session()
    _actie("message", {"content": "Hoeveel studenten zijn er?"}, session)
    monkeypatch.setattr(chat, "MAX_MESSAGE_CHARS", 10)

    events = _actie(
        "clarification_form",
        _antwoord(session, {"scope": {"keuze": "Utrecht"}, "maat": {"keuze": "Eerstejaars"}}),
        session,
    )

    assert [e["type"] for e in events] == ["error"] and events[0]["message"].startswith("Je bericht is te lang")
    assert session["clarify_rondes"] == 0
    _zonder_interne_fout(events, fouten)


# ── Criterium 2: drie sessies van één account tegelijk ────────────────────────


@pytest.mark.usefixtures("zonder_scopekaart")
def test_drie_sessies_van_een_account_tegelijk(model, fouten):
    vragen = ["studentenwelzijn", "welzijn van studenten", "studentenwelzijn graag"]
    keuzes = ["Mentale gezondheid", "Prestatiedruk", "Mentale gezondheid"]
    for v in vragen:
        model[v] = [_formulieraanroep()]
    sessies = [chat._new_session(username="anna") for _ in vragen]
    events: list[list[dict]] = [[] for _ in vragen]

    async def een(i: int) -> None:
        await _actie_async("message", {"content": vragen[i]}, sessies[i], events[i])
        antwoord = _antwoord(sessies[i], {"v1": {"keuze": keuzes[i]}})
        await _actie_async("clarification_form", antwoord, sessies[i], events[i])

    async def alle():
        await asyncio.gather(*(een(i) for i in range(len(vragen))))

    asyncio.run(alle())

    ids = [s[formulier.OPEN]["id"] for s in sessies]
    assert len(set(ids)) == 3
    for i, s in enumerate(sessies):
        [form] = _soort(events[i], "clarification")
        assert form["id"] == ids[i]
        assert _antwoordtekst(vragen[i]) in _soort(events[i], "message_end")[-1]["content"]
        assert s["clarify_keuzes"] == [keuzes[i]] and s["clarify_rondes"] == 1
        gebruiker = [m["content"] for m in s["messages"] if m["role"] == "user"]
        assert gebruiker == [vragen[i], f"{form['vragen'][0]['kop']}: {keuzes[i]}"]
    # Geen gedeelde lijsten of formulieren tussen de sessies.
    for veld in ("messages", "turns", "clarify_keuzes", formulier.OPEN):
        assert len({id(s[veld]) for s in sessies}) == 3, veld
    for ev in events:
        _zonder_interne_fout(ev, fouten)


# ── Criterium 3: een open formulier dat niet klopt ────────────────────────────


def _met_formulier(**wijzig) -> dict:
    """Een sessie met een open formulier uit code na de vraag, zoals `_open_formulier` het zet, met `wijzig` erop."""
    session = chat._new_session()
    session["messages"] = [
        {"role": "user", "content": "Hoeveel studenten zijn er?"},
        {
            "role": "assistant",
            "content": "Over welke instelling of woonplaats gaat het? (Landelijk; Utrecht; of anders)",
        },
    ]
    session["clarify_rondes"] = 0
    session["clarify_keuzes"] = []
    form = formulier.maak([formulier.vraag("scope", "Over welke instelling?", ["Landelijk", "Utrecht"])])
    open_form = {**form, "na": 2, "rondes": 0, "keuzes": []}
    for sleutel, waarde in wijzig.items():
        if waarde is _WEG:
            open_form.pop(sleutel)
        else:
            open_form[sleutel] = waarde
    session[formulier.OPEN] = open_form
    return session


_WEG = object()


@pytest.mark.parametrize(
    "wijzig",
    [
        {"id": _WEG},
        {"vragen": _WEG},
        {"na": _WEG},
        {"rondes": _WEG},
        {"keuzes": _WEG},
        {"vragen": None},
        {"vragen": [{"vraag": "zonder sleutel"}]},
        {"keuzes": None},
        {"rondes": "1"},
        {"na": None},
        {"na": -1},
        {"na": 3},
        {"na": "2"},
    ],
    ids=lambda w: ", ".join(f"{k}={'weg' if v is _WEG else repr(v)}" for k, v in w.items()),
)
def test_een_kapot_open_formulier_geeft_de_vaste_melding_en_laat_het_gesprek_staan(model, fouten, wijzig):
    """Code maakt zo'n formulier niet, maar een uitzondering hier sloot de verbinding zonder melding, en een `na` buiten
    de historie wiste (None, -1) of hield (3) de verkeerde beurten. Nu: de vaste melding, het formulier dicht, het gesprek
    ongewijzigd, geen run, en de staat onder een fout-ID in het log (een bug, niet stil weggeslikt)."""
    session = _met_formulier(**wijzig)
    msg_id = session[formulier.OPEN].get("id", "abc")
    voor = [dict(m) for m in session["messages"]]

    events = _actie("clarification_form", _antwoord(session, {"scope": {"keuze": "Utrecht"}}, msg_id), session)

    assert _verlopen(events)
    assert formulier.OPEN not in session
    assert session["messages"] == voor and session["clarify_rondes"] == 0
    assert [w for w, *_ in fouten()["db"]] == ["formulier in de sessie"]


def test_een_sessie_zonder_berichtenlijst_geeft_bij_het_formulier_de_vaste_melding(model, fouten):
    session = _met_formulier()
    del session["messages"]

    events = _actie("clarification_form", _antwoord(session, {"scope": {"keuze": "Utrecht"}}), session)

    assert _verlopen(events) and formulier.OPEN not in session
    assert [w for w, *_ in fouten()["db"]] == ["formulier in de sessie"]


@pytest.mark.usefixtures("zonder_scopekaart")
def test_een_keuze_in_een_sessie_zonder_berichtenlijst_geeft_een_antwoord(model, fouten):
    session = chat._new_session()
    del session["messages"]

    events = _actie("clarification_choice", {"choice": "2023/24"}, session)

    # Een kale keuze zonder vraag ervoor krijgt het vaste antwoord over wat de app kan: een antwoord, geen fout.
    assert _soort(events, "message_end") and not _soort(events, "error")
    assert session["messages"][0]["content"] == "2023/24"
    assert [w for w, *_ in fouten()["db"]] == ["sessie zonder berichten"]


def test_het_formulier_is_daarna_echt_dicht(model, fouten):
    """Na de melding over een kapot formulier geeft hetzelfde id de gewone melding, zonder nieuwe interne fout."""
    session = _met_formulier(na=None)
    msg = _antwoord(session, {"scope": {"keuze": "Utrecht"}})
    _actie("clarification_form", msg, session)

    events = _actie("clarification_form", msg, session)

    assert _verlopen(events)
    assert len(fouten()["db"]) == 1


# ── Een interne fout na een keuze noemt de actie ──────────────────────────────


@pytest.mark.usefixtures("codekaarten")
@pytest.mark.parametrize(
    ("actie", "msg"),
    [
        ("clarification_form", None),
        ("clarification_choice", {"choice": "Utrecht"}),
        ("message", {"content": "En in Utrecht?"}),
    ],
)
def test_een_interne_fout_in_de_beurt_bewaart_na_welke_actie_ze_kwam(model, fouten, monkeypatch, actie, msg):
    """Zo is bij de volgende melding na te gaan of ze na een keuze kwam: alleen de naam van de actie, geen invoer."""
    session = chat._new_session()
    _actie("message", {"content": "Hoeveel studenten zijn er?"}, session)
    if msg is None:
        msg = _antwoord(session, {"scope": {"keuze": "Utrecht"}, "maat": {"keuze": "Eerstejaars"}})

    async def kapot(*args, **kwargs):
        raise KeyError("rondes")

    monkeypatch.setattr(chat, "agent_run", kapot)
    events: list[dict] = []

    async def scenario():
        taak = await chat._dispatch({"action": actie, **msg}, session, _met_emit(events), None)
        assert taak is not None
        await taak

    asyncio.run(scenario())

    [fout] = _soort(events, "error")
    assert fout["message"].startswith("❌ Er ging intern iets mis (fout-ID ")
    [(waar, kenmerk, plek)] = fouten()["db"]
    assert waar == f"verwerking ({actie})"
    assert kenmerk.startswith("KeyError") and "Utrecht" not in kenmerk + plek


# ── Criterium 4: gelijktijdig, direct op de vage vraag, en takken (#1305) ─────
#
# De audit van 30-11 en de live-controle van 04-12 zagen de fout ook bij sessies van één account die tegelijk liepen,
# en meteen op de vage vraag. Alles hieronder verweeft alleen via `asyncio.sleep(0)` in het nepmodel: geen timers.

CODEVRAGEN = ["Hoeveel studenten zijn er?", "Hoeveel studenten in totaal?", "Hoeveel studenten telt het land?"]


def _gebruiker(session: dict) -> list[str]:
    return [m["content"] for m in session["messages"] if m["role"] == "user"]


async def _samen(*taken) -> None:
    await asyncio.gather(*taken)


@pytest.mark.usefixtures("codekaarten")
def test_sessies_van_een_account_tegelijk_met_het_formulier_uit_code(model, fouten):
    keuzes = [("Utrecht", "Eerstejaars"), ("Landelijk", "Ingeschrevenen"), ("Utrecht", "Ingeschrevenen")]
    sessies = [chat._new_session(username="anna") for _ in CODEVRAGEN]
    events: list[list[dict]] = [[] for _ in CODEVRAGEN]

    async def een(i: int) -> None:
        await _actie_async("message", {"content": CODEVRAGEN[i]}, sessies[i], events[i])
        plaats, maat = keuzes[i]
        antwoord = _antwoord(sessies[i], {"scope": {"keuze": plaats}, "maat": {"keuze": maat}})
        await _actie_async("clarification_form", antwoord, sessies[i], events[i])

    asyncio.run(_samen(*(een(i) for i in range(len(sessies)))))

    ids = [_soort(ev, "clarification")[0]["id"] for ev in events]
    assert len(set(ids)) == len(sessies)
    for i, s in enumerate(sessies):
        [form] = _soort(events[i], "clarification")
        assert form["vast"] is True and s[formulier.OPEN]["id"] == form["id"]
        assert _antwoordtekst(CODEVRAGEN[i]) in _soort(events[i], "message_end")[-1]["content"]
        assert s["clarify_keuzes"] == list(keuzes[i]) and s["clarify_rondes"] == 1
        plaats, maat = keuzes[i]
        assert _gebruiker(s) == [CODEVRAGEN[i], f"Instelling of woonplaats: {plaats}\nMaat: {maat}"]
    for veld in ("messages", "clarify_keuzes", formulier.OPEN):
        assert len({id(s[veld]) for s in sessies}) == len(sessies), veld
    for ev in events:
        _zonder_interne_fout(ev, fouten)


@pytest.mark.parametrize("bron", ["code", "model"])
def test_sessies_stoppen_tegelijk_op_de_vage_vraag_en_antwoorden_later_omgekeerd(request, model, fouten, bron):
    """Eerst lopen alle sessies op dezelfde vage vraag tegelijk tot het formulier, zonder dat iemand antwoordt; daarna
    antwoorden ze in omgekeerde volgorde, ook weer tegelijk. Elke sessie houdt haar eigen formulier en keuze."""
    request.getfixturevalue("codekaarten" if bron == "code" else "zonder_scopekaart")
    vraag = "Hoeveel studenten zijn er?" if bron == "code" else VAAG
    n = 4
    if bron == "model":
        model[vraag] = [_formulieraanroep(f"f{i}") for i in range(n)]
        opties = ["Mentale gezondheid", "Prestatiedruk", "Prestatiedruk", "Mentale gezondheid"]
        antwoorden = [{"v1": {"keuze": o}} for o in opties]
        verwacht = [[o] for o in opties]
    else:
        paren = [("Utrecht", "Eerstejaars"), ("Landelijk", "Eerstejaars"), ("Utrecht", "Ingeschrevenen")]
        paren.append(("Landelijk", "Ingeschrevenen"))
        antwoorden = [{"scope": {"keuze": p}, "maat": {"keuze": m}} for p, m in paren]
        verwacht = [list(p) for p in paren]
    sessies = [chat._new_session(username="anna") for _ in range(n)]
    events: list[list[dict]] = [[] for _ in range(n)]

    asyncio.run(_samen(*(_actie_async("message", {"content": vraag}, sessies[i], events[i]) for i in range(n))))

    forms = [_soort(ev, "clarification") for ev in events]
    assert all(len(f) == 1 for f in forms) and not any(_soort(ev, "message_end") for ev in events)
    ids = [f[0]["id"] for f in forms]
    assert len(set(ids)) == n and [s[formulier.OPEN]["id"] for s in sessies] == ids
    assert all(s["clarify_rondes"] == 0 for s in sessies)

    async def antwoord(i: int) -> None:
        # Hoe later de sessie het formulier kreeg, hoe eerder ze antwoordt.
        for _ in range(n - 1 - i):
            await asyncio.sleep(0)
        await _actie_async("clarification_form", _antwoord(sessies[i], antwoorden[i]), sessies[i], events[i])

    asyncio.run(_samen(*(antwoord(i) for i in reversed(range(n)))))

    for i, s in enumerate(sessies):
        assert _antwoordtekst(vraag) in _soort(events[i], "message_end")[-1]["content"]
        assert s["clarify_keuzes"] == verwacht[i] and s["clarify_rondes"] == 1
        assert s[formulier.OPEN]["id"] == ids[i]
        assert _gebruiker(s)[0] == vraag and len(_gebruiker(s)) == 2
    for veld in ("messages", "clarify_keuzes", formulier.OPEN):
        assert len({id(s[veld]) for s in sessies}) == n, veld
    for ev in events:
        _zonder_interne_fout(ev, fouten)


@pytest.fixture
def code_of_model(monkeypatch):
    """Het formulier uit code alleen voor een telvraag ("Hoeveel …"); de rest gaat naar het model."""
    monkeypatch.setattr(
        run_module, "vaste_vragen", lambda vraag, settings, **_: list(KAARTEN) if vraag.startswith("Hoeveel") else []
    )


@pytest.mark.usefixtures("code_of_model")
def test_code_model_en_anders_door_elkaar_bij_een_account(model, fouten):
    """In één `gather`: sessie A kiest op een formulier uit code en wijzigt, sessie B krijgt eerst het (verlopen) id van
    A en kiest dan op haar eigen modelformulier, sessie C antwoordt "Anders" op een modelformulier."""
    vragen = {"a": "Hoeveel studenten zijn er?", "b": VAAG, "c": "welzijn van studenten"}
    model[vragen["b"]] = [_formulieraanroep("fb")]
    model[vragen["c"]] = [_formulieraanroep("fc")]
    sessies = {k: chat._new_session(username="anna") for k in vragen}
    events: dict[str, list[dict]] = {k: [] for k in vragen}
    open_na_vraag: dict[str, dict] = {}
    klaar = {k: asyncio.Event() for k in vragen}

    async def vraag(k: str) -> None:
        await _actie_async("message", {"content": vragen[k]}, sessies[k], events[k])
        open_na_vraag[k] = json.loads(json.dumps(sessies[k][formulier.OPEN]))
        klaar[k].set()

    async def a() -> None:
        await vraag("a")
        form_id = sessies["a"][formulier.OPEN]["id"]
        eerste = {"scope": {"keuze": "Utrecht"}, "maat": {"keuze": "Eerstejaars"}}
        await _actie_async("clarification_form", _antwoord(sessies["a"], eerste, form_id), sessies["a"], events["a"])
        tweede = {"scope": {"keuze": "Landelijk"}, "maat": {"keuze": "Ingeschrevenen"}}
        await _actie_async("clarification_form", _antwoord(sessies["a"], tweede, form_id), sessies["a"], events["a"])

    async def b() -> None:
        await vraag("b")
        await klaar["a"].wait()
        voor = list(sessies["b"]["messages"])
        vreemd = _antwoord(sessies["b"], {"scope": {"keuze": "Utrecht"}}, open_na_vraag["a"]["id"])
        verlopen: list[dict] = []
        await _actie_async("clarification_form", vreemd, sessies["b"], verlopen)
        assert _verlopen(verlopen) and sessies["b"]["messages"] == voor
        events["b"] += verlopen
        antwoord = _antwoord(sessies["b"], {"v1": {"keuze": "Prestatiedruk"}})
        await _actie_async("clarification_form", antwoord, sessies["b"], events["b"])

    async def c() -> None:
        await vraag("c")
        antwoord = _antwoord(sessies["c"], {"v1": {"anders": "Eenzaamheid"}})
        await _actie_async("clarification_form", antwoord, sessies["c"], events["c"])

    asyncio.run(_samen(a(), b(), c()))

    # Ieder houdt het formulier dat ze kreeg: id en vragen ongewijzigd door wat de andere sessies deden.
    for k, s in sessies.items():
        assert s[formulier.OPEN]["id"] == open_na_vraag[k]["id"] == _soort(events[k], "clarification")[0]["id"]
        assert s[formulier.OPEN]["vragen"] == open_na_vraag[k]["vragen"]
        assert _antwoordtekst(vragen[k]) in _soort(events[k], "message_end")[-1]["content"]
        assert s["clarify_rondes"] == 1
    assert len({open_na_vraag[k]["id"] for k in vragen}) == 3
    assert _soort(events["a"], "clarification")[0]["vast"] is True
    assert "vast" not in _soort(events["b"], "clarification")[0]
    assert len(_soort(events["a"], "message_end")) == 2
    assert sessies["a"]["clarify_keuzes"] == ["Landelijk", "Ingeschrevenen"]
    assert _gebruiker(sessies["a"]) == [vragen["a"], "Instelling of woonplaats: Landelijk\nMaat: Ingeschrevenen"]
    assert sessies["b"]["clarify_keuzes"] == ["Prestatiedruk"]
    assert sessies["c"]["clarify_keuzes"] == ["Eenzaamheid"]
    for ev in events.values():
        _zonder_interne_fout(ev, fouten)


TAKKAARTEN = [
    Kaart("sector", "Over welke sector gaat het?", [{"label": "hbo", "aanbevolen": True}, {"label": "mbo"}]),
    Kaart(
        "niveau",
        "Welk mbo-niveau?",
        [{"label": "Niveau 2"}, {"label": "Niveau 4"}],
        alleen_bij={"vraag": "sector", "optie": "mbo"},
    ),
    Kaart(
        "soort",
        "Welk hbo-soort?",
        [{"label": "Bachelor"}, {"label": "Master"}],
        alleen_bij={"vraag": "sector", "optie": "hbo"},
    ),
]


@pytest.mark.parametrize(
    ("antwoorden", "keuzes"),
    [
        ({"sector": {"keuze": "mbo"}, "niveau": {"keuze": "Niveau 4"}}, ["mbo", "Niveau 4"]),
        ({"sector": {"keuze": "mbo"}, "niveau": {"anders": "Niveau 3"}}, ["mbo", "Niveau 3"]),
        ({"sector": {"keuze": "hbo"}, "soort": {"keuze": "Master"}}, ["hbo", "Master"]),
    ],
    ids=["niet aanbevolen, vervolgvraag", "niet aanbevolen, anders", "aanbevolen, andere tak"],
)
def test_een_keuze_met_een_vervolgvraag_op_het_formulier_uit_code(model, fouten, monkeypatch, antwoorden, keuzes):
    """Een kaart met `alleen_bij` (zoals de telprofielen in agent/telprofielen/ ze maken): de niet-aanbevolen keuze
    toont haar vervolgvraag en verbergt die van de aanbevolen optie. Beide takken geven een antwoord, geen fout."""
    monkeypatch.setattr(run_module, "vaste_vragen", lambda vraag, settings, **_: list(TAKKAARTEN))
    session = chat._new_session()
    events = _actie("message", {"content": "Hoeveel studenten zijn er?"}, session)

    [form] = _soort(events, "clarification")
    assert [v["sleutel"] for v in form["vragen"]] == ["sector", "niveau", "soort"]
    assert [o for o in form["vragen"][0]["opties"] if o.get("aanbevolen")] == [{"label": "hbo", "aanbevolen": True}]
    assert form["vragen"][1]["alleen_bij"] == {"vraag": "sector", "optie": "mbo"}

    events += _actie("clarification_form", _antwoord(session, antwoorden), session)

    assert _antwoordtekst("Hoeveel studenten zijn er?") in _soort(events, "message_end")[-1]["content"]
    assert session["clarify_keuzes"] == keuzes and session["clarify_rondes"] == 1
    _zonder_interne_fout(events, fouten)


def test_een_antwoord_op_de_verborgen_vervolgvraag_geeft_de_vaste_melding(model, fouten, monkeypatch):
    """Een antwoord op de vervolgvraag van de andere tak (de vraag die bij deze keuze niet verschijnt): de vaste melding,
    het formulier blijft open, geen interne fout."""
    monkeypatch.setattr(run_module, "vaste_vragen", lambda vraag, settings, **_: list(TAKKAARTEN))
    session = chat._new_session()
    _actie("message", {"content": "Hoeveel studenten zijn er?"}, session)
    open_form = dict(session[formulier.OPEN])

    antwoorden = {"sector": {"keuze": "mbo"}, "niveau": {"keuze": "Niveau 2"}, "soort": {"keuze": "Bachelor"}}
    events = _actie("clarification_form", _antwoord(session, antwoorden), session)

    assert [e["message"] for e in events] == [formulier.ONGELDIG]
    assert session[formulier.OPEN] == open_form and session["clarify_rondes"] == 0
    _zonder_interne_fout(events, fouten)


@pytest.mark.usefixtures("zonder_scopekaart")
@pytest.mark.parametrize(
    ("anders", "keuze"),
    [
        ("", None),
        ("   ", None),
        ("x" * formulier.MAX_ANDERS, "x" * formulier.MAX_ANDERS),
        ("  Eenzaamheid   en\n  heimwee ", "Eenzaamheid en heimwee"),
    ],
    ids=["leeg", "alleen spaties", "precies de grens", "witruimte"],
)
def test_anders_op_een_modelformulier_leeg_of_lang_binnen_de_grens(model, fouten, anders, keuze):
    """Een lege vrije tekst geeft de vaste melding en laat het formulier open; een tekst tot en met MAX_ANDERS tekens
    geeft een antwoord. Geen van beide een interne fout."""
    model[VAAG] = [_formulieraanroep()]
    session = chat._new_session()
    events = _actie("message", {"content": VAAG}, session)
    open_form = dict(session[formulier.OPEN])

    events += _actie("clarification_form", _antwoord(session, {"v1": {"anders": anders}}), session)

    if keuze is None:
        assert events[-1]["message"] == formulier.ONGELDIG and not _soort(events, "message_end")
        assert session[formulier.OPEN] == open_form and session["clarify_rondes"] == 0
    else:
        assert _antwoordtekst(VAAG) in _soort(events, "message_end")[-1]["content"]
        assert session["clarify_keuzes"] == [keuze]
    _zonder_interne_fout(events, fouten)
