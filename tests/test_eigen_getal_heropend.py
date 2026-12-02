"""'Wijkt af van je eigen cijfer?' na heropenen (#1276): een volledige verschilverklaring, nooit een fout na invoer.

Het hoofdgetal onder een antwoord (#1258) stond alleen in de sessie. Na heropenen (of herverbinden, of een herstart) was
de sessie vers, dus gaf de knop na invoer `eigen_getal_fout`. Nu staat het hoofdgetal ook in de rij van zijn antwoord in
`beurtbewijs`, zoals de server het zette; het `history`-frame zet het terug en meldt de ids (`hoofdgetallen`), zodat de
frontend de knop onder een antwoord zonder zo'n rij uitzet. Een ander account en een rij zonder hoofdgetal krijgen niets.
`beurtbewijs.wis()` plus `recepten.wis()` is hier de herstart: over blijft wat de database bewaarde.
"""

import asyncio
import json
import logging

import pytest

from agent import beurtbewijs, controlestappen, verschilverklaring
from agent.onder_antwoord import KOP_VERSCHILVERKLARING
from agent.session_data import neem_hoofdgetal
from routes import chat
from tools import maten
from tools.schemas import TOOL_GET_MAAT

_VRAAG = "Hoeveel mbo-studenten waren er in 2024/25?"
_TEKST = "In 2024/25 waren er 474.963 mbo-studenten."
_KEY = "duo:mbo-studenten:2024"
_TELDEFINITIE = maten.MATEN[maten.MBO_STUDENTEN].teldefinitie
# Wat de gebruiker typt: het mag nergens in het log staan.
_EIGEN = "475.460"


def _maat(waarde: int) -> str:
    return json.dumps(
        {
            "data_key": _KEY,
            "maat": maten.MBO_STUDENTEN,
            "teldefinitie": _TELDEFINITIE,
            "vorm": "alle",
            "periodekolom": "JAAR",
            "waardekolom": "AANTAL",
            "rijen": [{"JAAR": 2024, "AANTAL": waarde}],
        }
    )


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    from persistence import db

    db.init_db()
    beurtbewijs.wis()
    yield db
    beurtbewijs.wis()


def _actie(action: str, msg: dict, session: dict) -> list[dict]:
    events: list[dict] = []

    async def emit(ev):
        events.append(ev)

    async def scenario():
        await chat.ACTIES[action]({"action": action, **msg}, session, emit, None)

    asyncio.run(scenario())
    return events


def _beurt(monkeypatch, session: dict) -> dict:
    """Een beurt door `_process_message`, met een run die doet wat agent/run.py aan het eind doet: het hoofdgetal."""
    hoofd: dict = {}

    async def nep_run(messages, session, emit, stop_event, model=None):
        gezet = verschilverklaring.onthoud(session, [(TOOL_GET_MAAT, _maat(474963))], controlestappen.Controles())
        assert gezet is not None
        hoofd.update(gezet)
        await emit({"type": "message_end", "content": _TEKST, "hoofdgetal": dict(hoofd)})
        return _TEKST

    monkeypatch.setattr(chat, "agent_run", nep_run)

    async def emit(ev):
        pass

    asyncio.run(chat._process_message(_VRAAG, session, emit, None))
    return hoofd


def _opslaan(username: str, conv_id: str = "c1") -> list[dict]:
    """Wat PUT /api/conversations doet met het bewijs; de berichten zoals de frontend ze bewaart en terugstuurt."""
    berichten = [{"role": "user", "content": _VRAAG}, {"role": "assistant", "content": _TEKST}]
    beurtbewijs.bewaar(username, conv_id, berichten)
    return berichten


def _heropen(username: str, berichten: list[dict], conv_id: str = "c1") -> tuple[dict, list[dict]]:
    session = chat._new_session(username=username)
    return session, _actie("history", {"messages": berichten, "conv_id": conv_id}, session)


def test_na_heropenen_en_een_herstart_geeft_het_eigen_getal_een_volledige_verschilverklaring(db, monkeypatch):
    levend = chat._new_session(username="alice")
    hoofd = _beurt(monkeypatch, levend)
    assert hoofd == {"id": _KEY, "waarde": 474963.0}
    (live,) = _actie("eigen_getal", {"id": _KEY, "getal": _EIGEN}, levend)
    berichten = _opslaan("alice")

    beurtbewijs.wis()  # herstart: alleen de database weet het nog
    session, events = _heropen("alice", berichten)

    assert {"type": "hoofdgetallen", "ids": [_KEY]} in events
    (uitkomst,) = _actie("eigen_getal", {"id": _KEY, "getal": _EIGEN}, session)
    assert uitkomst["type"] == "verschilverklaring", uitkomst
    assert uitkomst["content"].startswith(KOP_VERSCHILVERKLARING)
    # Dezelfde uitleg als in het levende gesprek: hetzelfde getal, dezelfde teldefinitie en redenen.
    assert uitkomst["content"] == live["content"]
    assert "474.963" in uitkomst["content"]


def test_zonder_hoofdgetal_in_de_rij_of_van_een_ander_account_zijn_er_geen_ids(db, monkeypatch):
    _beurt(monkeypatch, chat._new_session(username="alice"))
    berichten = _opslaan("alice")
    beurtbewijs.wis()

    # Een ander account met hetzelfde gesprek-id en dezelfde tekst: geen rij van hem, dus niets terug.
    bob, events = _heropen("bob", berichten)
    assert {"type": "hoofdgetallen", "ids": []} in events
    (fout,) = _actie("eigen_getal", {"id": _KEY, "getal": _EIGEN}, bob)
    assert fout["type"] == "eigen_getal_fout" and fout["melding"] == verschilverklaring.GEEN_HOOFDGETAL

    # Een rij van vóór #1276 (zonder hoofdgetal): de frontend krijgt geen id en zet de knop uit.
    rijen = db.beurtbewijs_voor("alice", "c1")
    (h,) = rijen
    zonder = {k: v for k, v in rijen[h].items() if k != "hoofdgetal"}
    db.save_beurtbewijs("alice", "c1", {h: zonder})
    _, events = _heropen("alice", berichten)
    assert {"type": "hoofdgetallen", "ids": []} in events


def test_een_hoofdgetal_van_een_beurt_zonder_rij_gaat_niet_mee_naar_de_volgende(db, monkeypatch):
    session = chat._new_session(username="alice")
    verschilverklaring.onthoud(session, [(TOOL_GET_MAAT, _maat(1))], controlestappen.Controles())  # gestopt, geen rij

    async def zonder_hoofdgetal(messages, session, emit, stop_event, model=None):
        return "Een antwoord zonder hoofdgetal."

    monkeypatch.setattr(chat, "agent_run", zonder_hoofdgetal)

    async def emit(ev):
        pass

    asyncio.run(chat._process_message("En verder?", session, emit, None))
    berichten = [
        {"role": "user", "content": "En verder?"},
        {"role": "assistant", "content": "Een antwoord zonder hoofdgetal."},
    ]
    beurtbewijs.bewaar("alice", "c1", berichten)
    (rij,) = db.beurtbewijs_voor("alice", "c1").values()
    assert "hoofdgetal" not in rij
    assert neem_hoofdgetal(session) is None


def test_een_onleesbaar_bewaard_hoofdgetal_zet_niets_terug():
    session: dict = {}
    rijen = [
        {"hoofdgetal": {"waarde": "veel", "data_key": _KEY}},
        {"hoofdgetal": {"waarde": 5, "data_key": 7}},
        {"hoofdgetal": {"waarde": 5, "data_key": _KEY, "alternatieven": {"x": "y"}}},
        {"hoofdgetal": ["geen", "object"]},
        {},
    ]
    assert verschilverklaring.zet_terug(session, rijen) == []


def test_het_eigen_getal_staat_ook_na_heropenen_niet_in_het_log(db, monkeypatch, caplog):
    _beurt(monkeypatch, chat._new_session(username="alice"))
    berichten = _opslaan("alice")
    session, _ = _heropen("alice", berichten)

    with caplog.at_level(logging.DEBUG):
        (fout,) = _actie("eigen_getal", {"id": _KEY, "getal": "veel"}, session)
        (uitkomst,) = _actie("eigen_getal", {"id": _KEY, "getal": _EIGEN}, session)

    assert fout["melding"] == verschilverklaring.GEEN_GETAL  # de controle op de vorm blijft
    assert uitkomst["type"] == "verschilverklaring"
    assert "EIGEN GETAL" in caplog.text
    assert _EIGEN not in caplog.text and "475460" not in caplog.text


def test_het_bewaarde_hoofdgetal_staat_in_mijn_gegevens_zonder_het_eigen_getal(db, monkeypatch):
    """AVG art. 15 (#645): wat de server bewaart, staat in de export; het hoofdgetal is ons getal, niet dat van de
    gebruiker."""
    from persistence import export

    levend = chat._new_session(username="alice")
    _beurt(monkeypatch, levend)
    _opslaan("alice")

    (rij,) = export.beurtbewijs("alice")
    assert rij["hoofdgetal"]["data_key"] == _KEY and rij["hoofdgetal"]["waarde"] == 474963
    assert "475460" not in json.dumps(rij["hoofdgetal"])
