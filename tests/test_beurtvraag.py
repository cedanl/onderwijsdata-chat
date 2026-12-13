"""De vraag van de beurt (agent/beurtvraag.py): wat ze uit het gesprek en de verduidelijkingsstaat haalt, en dat een
beurt haar één keer bouwt."""

import asyncio
import dataclasses
import importlib
import json

import pandas as pd
import pytest

import tools
from agent import beurtvraag, plankaart, verduidelijkstaat
from agent.formulier import Antwoord
from agent.scopevraag import Kaart
from routes import chat
from tools import store
from tools.store import KeyMeta

run_module = importlib.import_module("agent.run")

NEP = "mock/default"
GEWOON = "Hoeveel mbo-studenten zijn er landelijk?"
FORMVRAAG = "Hoeveel studenten telt het onderwijs?"
KOPPELVRAAG = "Koppel de mbo-studenten en de ingeschrevenen in het ho per schooljaar"


def _gesprek(*vragen: str) -> list[dict]:
    berichten: list[dict] = []
    for vraag in vragen:
        berichten += [{"role": "user", "content": vraag}, {"role": "assistant", "content": "…"}]
    return berichten[:-1]


def test_een_nieuwe_vraag():
    bv = beurtvraag.bouw(_gesprek("Eerste vraag", "Tweede vraag"), {})
    assert bv.laatste == bv.met_keuzes == bv.poortvraag == "Tweede vraag"
    assert bv.vragen == ("Eerste vraag", "Tweede vraag") and bv.vorige == "Eerste vraag"
    assert bv.rondes == 0 and bv.formulier_mogelijk
    assert bv.keuzelabels == () and bv.keuzes == {}


def test_na_een_formulier_de_vraag_met_haar_keuzes_en_zonder_de_labels_uit_code_voor_de_poort():
    sessie: dict = {}
    verduidelijkstaat.reset_clarify(sessie)
    verduidelijkstaat.voeg_code_opties_toe(sessie, ["Landelijk"])
    verduidelijkstaat.open_formulier(sessie, {"id": "f", "vragen": []}, na=3)
    open_form = sessie[verduidelijkstaat.FORMULIER_OPEN]
    antwoorden = [Antwoord("scope", "Scope", ("Landelijk",), None), Antwoord("sector", "Sector", (), "hbo")]
    verduidelijkstaat.beantwoord_formulier(sessie, open_form, antwoorden)

    bv = beurtvraag.bouw(_gesprek("Vorige vraag", "Hoeveel studenten?", "Scope: Landelijk\nSector: hbo"), sessie)
    assert bv.laatste == "Scope: Landelijk\nSector: hbo"
    assert bv.met_keuzes == "Hoeveel studenten? Scope: Landelijk\nSector: hbo"
    assert bv.poortvraag == "Hoeveel studenten? hbo"
    assert bv.vorige == "Vorige vraag"
    assert bv.rondes == 1 and not bv.formulier_mogelijk
    assert bv.keuzelabels == ("Landelijk", "hbo")
    assert bv.keuzes == {"scope": ("Landelijk",), "sector": ("hbo",)}


def test_de_beurtvraag_is_bevroren():
    bv = beurtvraag.bouw(_gesprek("Vraag"), {})
    with pytest.raises(dataclasses.FrozenInstanceError):
        bv.rondes = 1  # ty: ignore[invalid-assignment]


def test_een_inhoud_als_lijst_blokken_telt_als_tekst():
    berichten = [{"role": "user", "content": [{"type": "text", "text": "Hoeveel"}, {"type": "text", "text": "mbo?"}]}]
    assert beurtvraag.bouw(berichten, {}).laatste == "Hoeveel mbo?"


# ── Eén keer per beurt ───────────────────────────────────────────────────────


@pytest.fixture
def geteld(monkeypatch):
    """De handlers met het nepmodel en nagebootste laders; de lijst telt elke `beurtvraag.bouw`."""
    gebouwd: list[str] = []
    echt = beurtvraag.bouw

    def bouw(messages, session):
        bv = echt(messages, session)
        gebouwd.append(bv.laatste)
        return bv

    async def binnen(session, emit):
        return True

    def vaste_vragen(vraag, settings, **_):
        if vraag != FORMVRAAG:
            return []
        return [Kaart("maat", "Welke studenten?", [{"label": "Eerstejaars"}, {"label": "Alle"}])]

    def get_maat(**args):
        rijen = [{"Perioden": "2023SJ00", "Perioden_label": "2023/'24", "MboStudenten_1": 512100}]
        store.put("cbs:85354NED:geteld", pd.DataFrame(rijen), KeyMeta(bron="cbs", dataset="85354NED"))
        return json.dumps(
            {
                "data_key": "cbs:85354NED:geteld",
                "maat": args.get("maat"),
                "periodekolom": "Perioden",
                "waardekolom": "MboStudenten_1",
                "rijen": rijen,
            }
        )

    def andere_lader(**args):
        return json.dumps({"status": "error", "melding": "nagebootst"})

    monkeypatch.setattr(beurtvraag, "bouw", bouw)
    monkeypatch.setattr(chat, "_binnen_limiet", binnen)
    monkeypatch.setattr(chat, "_model", lambda session: NEP)
    monkeypatch.setattr(chat, "AUTH_ENABLED", False)
    monkeypatch.setattr(run_module, "vaste_vragen", vaste_vragen)
    monkeypatch.setattr(tools.cbs, "definitions", lambda *a, **k: {})
    for naam in plankaart.LAADSTAPPEN:
        monkeypatch.setitem(tools._HANDLERS, naam, andere_lader)
    monkeypatch.setitem(tools._HANDLERS, "get_maat", get_maat)
    return gebouwd


def _actie(actie: str, msg: dict, session: dict) -> list[dict]:
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    async def scenario():
        taak = await chat.ACTIES[actie]({"action": actie, **msg}, session, emit, None)
        if taak is not None:
            await taak

    asyncio.run(scenario())
    return events


def test_elke_beurt_bouwt_de_beurtvraag_een_keer(geteld):
    sessie = chat._new_session()

    # Een gewone vraag met data: het antwoord krijgt zijn kopregels, controles en vervolgvragen.
    events = _actie("message", {"content": GEWOON}, sessie)
    assert [e for e in events if e["type"] == "message_end"] and geteld == [GEWOON]

    # Een formulier uit code, en het antwoord erop.
    geteld.clear()
    [formulier] = [e for e in _actie("message", {"content": FORMVRAAG}, sessie) if e["type"] == "clarification"]
    assert geteld == [FORMVRAAG]
    geteld.clear()
    antwoord = {"id": formulier["id"], "antwoorden": {"maat": {"keuze": "Eerstejaars"}}}
    events = _actie("clarification_form", antwoord, sessie)
    assert [e for e in events if e["type"] == "message_end"] and geteld == ["Maat: Eerstejaars"]

    # Een plan, en "Klopt, ga door".
    geteld.clear()
    [plan] = [
        e for e in _actie("message", {"content": KOPPELVRAAG, "geavanceerd": True}, sessie) if e["type"] == "plan"
    ]
    assert geteld == [KOPPELVRAAG]
    geteld.clear()
    events = _actie("plan_bevestigen", {"id": plan["id"], "geavanceerd": True}, sessie)
    assert [e for e in events if e["type"] == "message_end"] and geteld == [KOPPELVRAAG]
