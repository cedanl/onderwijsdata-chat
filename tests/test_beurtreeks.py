"""Een reeks beurten over één websocket, met het nepmodel: wat de sessie en de beurt zien bij een gewone vraag, een
formulier (open, beantwoorden), "Wijzig" (hetzelfde `id` nog eens), een losse keuze en een plan (voorleggen,
bevestigen, aanpassen).

Een vangnet voor de verduidelijkingsstaat: de sleutels in de sessie (rondes, keuzes, de opties van een formulier uit
code, het open formulier en het plan) en de vraag zoals de beurt haar leest (de vraag met haar keuzes voor het formulier
uit code en de taal, de vraag voor de zoekpoort, de keuzes voor de controle). De laders zijn nagebootst, de zoekactie in
de catalogus draait echt, zoals in tests/test_plankaart.py. De sleutels staan hier als tekst: de test legt de waarden
vast die de sessie nu heeft, los van waar de code ze schrijft.
"""

import asyncio
import importlib
import json

import pandas as pd
import pytest

import tools
from agent import modelformulier, plankaart
from agent.scopevraag import Kaart
from routes import chat
from tools import ho_markers, store
from tools.store import KeyMeta

NEP = "mock/default"
GEWOON = "Hoeveel mbo-studenten zijn er landelijk?"
FORMVRAAG = "Hoeveel studenten telt het onderwijs?"
KOPPELVRAAG = "Koppel de mbo-studenten en de ingeschrevenen in het ho per schooljaar"
OPTIES = ["Eerstejaars", "Alle studenten"]
_MAAT_KEY = "cbs:85354NED:reeks"
_DUO_KEY = "duo:p01hoinges:reeks"
# Hoogstens zoveel frames per stap: een stap die nooit eindigt, faalt met de frames erbij in plaats van te hangen.
_MAX_FRAMES = 400


@pytest.fixture
def reeks(app_client, monkeypatch):
    """Een client met het nepmodel als model, zonder berichtlimiet, en met spionnen op wat de beurt leest.

    `sessies` houdt de sessie van de verbinding vast; `gezien` per spion wat hij kreeg, in volgorde."""
    sessies: list[dict] = []
    gezien: dict[str, list] = {"vaste_vragen": [], "poort": [], "formuliervraag": [], "controle": []}

    echte_sessie = chat._new_session

    def nieuwe_sessie(*args, **kwargs):
        sessie = echte_sessie(*args, **kwargs)
        sessies.append(sessie)
        return sessie

    async def binnen(session, emit):
        return True

    async def klaar(emit, gebruiker):
        # Het laatste wat een run doet: daarna is de taak af en mag de volgende actie.
        await emit({"type": "klaar"})

    monkeypatch.setattr(chat, "_new_session", nieuwe_sessie)
    monkeypatch.setattr(chat, "_binnen_limiet", binnen)
    monkeypatch.setattr(chat, "_model", lambda session: NEP)
    monkeypatch.setattr(chat, "_stuur_stand", klaar)
    monkeypatch.setattr(chat, "AUTH_ENABLED", False)

    # agent/__init__ exporteert run(), dat het module-attribuut agent.run overschaduwt.
    run_module = importlib.import_module("agent.run")

    def vaste_vragen(vraag, settings, **_):
        gezien["vaste_vragen"].append(vraag)
        if vraag != FORMVRAAG:
            return []
        return [Kaart("maat", "Welke studenten bedoel je?", [{"label": o} for o in OPTIES], kop="Maat")]

    echte_poort = ho_markers.beurtvraag

    def poort(vraag):
        gezien["poort"].append(vraag)
        return echte_poort(vraag)

    echt_vastgelegd = modelformulier.vastgelegd

    def vastgelegd(vraag, *args, **kwargs):
        gezien["formuliervraag"].append(vraag)
        return echt_vastgelegd(vraag, *args, **kwargs)

    echte_controle = run_module.antwoordcontrole

    def controle(*args, **kwargs):
        # (vraag, keuzes, taalvraag): de keuzes zoals de controle ze krijgt, en de vraag die de taal beslist.
        gezien["controle"].append((args[0], list(args[3]), args[8]))
        return echte_controle(*args, **kwargs)

    monkeypatch.setattr(run_module, "vaste_vragen", vaste_vragen)
    monkeypatch.setattr(ho_markers, "beurtvraag", poort)
    monkeypatch.setattr(modelformulier, "vastgelegd", vastgelegd)
    monkeypatch.setattr(run_module, "antwoordcontrole", controle)

    # De laders: alleen de vaste maat en het DUO-bestand van het plan geven data, elke andere geeft een fout.
    monkeypatch.setattr(tools.cbs, "definitions", lambda *a, **k: {})

    def get_maat(**args):
        rijen = [{"Perioden": "2023SJ00", "Perioden_label": "2023/'24", "MboStudenten_1": 512100}]
        store.put(_MAAT_KEY, pd.DataFrame(rijen), KeyMeta(bron="cbs", dataset="85354NED"))
        return json.dumps(
            {
                "data_key": _MAAT_KEY,
                "maat": args.get("maat"),
                "teldefinitie": "mbo-studenten landelijk",
                "periodekolom": "Perioden",
                "waardekolom": "MboStudenten_1",
                "rijen": rijen,
            }
        )

    def get_duo_data(**args):
        store.put(
            _DUO_KEY, pd.DataFrame({"STUDIEJAAR": [2023], "AANTAL": [1]}), KeyMeta(bron="duo", dataset="p01hoinges")
        )
        return json.dumps({"data_key": _DUO_KEY, "kolommen": ["STUDIEJAAR", "AANTAL"]})

    def andere_lader(**args):
        return json.dumps({"status": "error", "melding": "nagebootst"})

    for naam in plankaart.LAADSTAPPEN:
        monkeypatch.setitem(tools._HANDLERS, naam, andere_lader)
    monkeypatch.setitem(tools._HANDLERS, "get_maat", get_maat)
    monkeypatch.setitem(tools._HANDLERS, "get_duo_data", get_duo_data)

    return app_client(), sessies, gezien


def _tot(ws, msg: dict, einde: str) -> list[dict]:
    """Stuur `msg` en lees de frames tot en met het eerste van soort `einde`; zonder systeemmeldingen."""
    ws.send_text(json.dumps(msg))
    return _lees_tot(ws, einde)


def _lees_tot(ws, einde: str) -> list[dict]:
    frames: list[dict] = []
    for _ in range(_MAX_FRAMES):
        frame = json.loads(ws.receive_text())
        if frame["type"] == "system_message":
            continue
        frames.append(frame)
        if frame["type"] == einde:
            return frames
    raise AssertionError(f"geen {einde} binnen {_MAX_FRAMES} frames: {[f['type'] for f in frames]}")


def _soort(frames: list[dict], soort: str) -> list[dict]:
    return [f for f in frames if f["type"] == soort]


def _staat(sessie: dict) -> dict:
    """De verduidelijkingsstaat in de sessie, zoals de handlers en de beurt hem achterlaten."""
    open_form = sessie.get("clarify_formulier")
    plan_open = sessie.get("plan_open")
    return {
        "rondes": sessie.get("clarify_rondes"),
        "keuzes": sessie.get("clarify_keuzes"),
        "code_opties": sessie.get("clarify_code_opties"),
        "formulier": None
        if open_form is None
        else {k: open_form.get(k) for k in ("id", "na", "rondes", "keuzes", "beantwoord")},
        "plan_open": None if plan_open is None else plan_open["id"],
        "plan_bevestigd": "plan_bevestigd" in sessie,
    }


def _gebruikersberichten(sessie: dict) -> list[str]:
    return [m["content"] for m in sessie["messages"] if m.get("role") == "user"]


def _leeg(gezien: dict) -> None:
    for lijst in gezien.values():
        lijst.clear()


def test_een_reeks_beurten_legt_de_verduidelijkingsstaat_vast(reeks):
    client, sessies, gezien = reeks
    with client.websocket_connect("/api/chat") as ws:
        # Ook een nieuwe verbinding stuurt meteen de stand van het budget; daarna staat de sessie er.
        assert _lees_tot(ws, "klaar") == [{"type": "klaar"}]
        [sessie] = sessies

        # 1. Een gewone vraag: geen formulier, het model antwoordt; de staat staat op nul.
        frames = _tot(ws, {"action": "message", "content": GEWOON}, "klaar")
        assert _soort(frames, "clarification") == [] and len(_soort(frames, "message_end")) == 1
        assert _staat(sessie) == {
            "rondes": 0,
            "keuzes": [],
            "code_opties": [],
            "formulier": None,
            "plan_open": None,
            "plan_bevestigd": False,
        }
        assert gezien["vaste_vragen"] == [GEWOON]
        assert gezien["formuliervraag"] == [GEWOON]
        assert gezien["controle"] == [(GEWOON, [], GEWOON)]
        assert set(gezien["poort"]) == {GEWOON}
        _leeg(gezien)

        # 2. Een vraag met een formulier uit code: de beurt stopt vóór het model, het formulier staat open.
        frames = _tot(ws, {"action": "message", "content": FORMVRAAG}, "klaar")
        [formulier] = _soort(frames, "clarification")
        assert formulier["vast"] is True and [v["sleutel"] for v in formulier["vragen"]] == ["maat"]
        assert _soort(frames, "message_end") == []
        na = len(sessie["messages"])
        assert sessie["messages"][-1]["role"] == "assistant"
        assert _staat(sessie) == {
            "rondes": 0,
            "keuzes": [],
            "code_opties": OPTIES,
            "formulier": {"id": formulier["id"], "na": na, "rondes": 0, "keuzes": [], "beantwoord": None},
            "plan_open": None,
            "plan_bevestigd": False,
        }
        assert gezien["vaste_vragen"] == [FORMVRAAG]
        assert gezien["formuliervraag"] == gezien["controle"] == gezien["poort"] == []
        _leeg(gezien)

        # 3. Het formulier beantwoord met een optie uit code: één ronde, de keuze telt, niet voor de zoekpoort.
        antwoord = {"action": "clarification_form", "id": formulier["id"], "antwoorden": {"maat": {"keuze": OPTIES[0]}}}
        frames = _tot(ws, antwoord, "klaar")
        assert len(_soort(frames, "message_end")) == 1
        assert _staat(sessie) == {
            "rondes": 1,
            "keuzes": [OPTIES[0]],
            "code_opties": OPTIES,
            "formulier": {"id": formulier["id"], "na": na, "rondes": 0, "keuzes": [], "beantwoord": True},
            "plan_open": None,
            "plan_bevestigd": False,
        }
        eerste = f"Maat: {OPTIES[0]}"
        assert _gebruikersberichten(sessie) == [GEWOON, FORMVRAAG, eerste]
        met_keuzes = f"{FORMVRAAG} {eerste}"
        # Na een formulier geen formulier uit code meer, en geen modelformulier (de tool is er niet meer).
        assert gezien["vaste_vragen"] == [] and gezien["formuliervraag"] == []
        assert gezien["controle"] == [(eerste, [OPTIES[0]], met_keuzes)]
        assert set(gezien["poort"]) == {FORMVRAAG}
        _leeg(gezien)

        # 4. "Wijzig": hetzelfde id met een vrij antwoord. Het gesprek gaat terug tot het formulier, de rondes en de
        # keuzes ook; de opties van het formulier uit code blijven staan.
        wijzig = {
            "action": "clarification_form",
            "id": formulier["id"],
            "antwoorden": {"maat": {"anders": "Geslaagden"}},
        }
        frames = _tot(ws, wijzig, "klaar")
        assert len(_soort(frames, "message_end")) == 1
        assert _staat(sessie) == {
            "rondes": 1,
            "keuzes": ["Geslaagden"],
            "code_opties": OPTIES,
            "formulier": {"id": formulier["id"], "na": na, "rondes": 0, "keuzes": [], "beantwoord": True},
            "plan_open": None,
            "plan_bevestigd": False,
        }
        tweede = "Maat: Geslaagden"
        assert _gebruikersberichten(sessie) == [GEWOON, FORMVRAAG, tweede]
        assert gezien["vaste_vragen"] == [] and gezien["formuliervraag"] == []
        assert gezien["controle"] == [(tweede, ["Geslaagden"], f"{FORMVRAAG} {tweede}")]
        # Een vrij antwoord is geen optie uit code: het telt voor de zoekpoort.
        assert set(gezien["poort"]) == {f"{FORMVRAAG} Geslaagden"}
        _leeg(gezien)

        # 5. Een losse keuze (de oude kaart): nog een ronde, de keuze komt erbij, het formulier is dicht.
        frames = _tot(ws, {"action": "clarification_choice", "choice": "Alleen hbo"}, "klaar")
        assert len(_soort(frames, "message_end")) == 1
        assert _staat(sessie) == {
            "rondes": 2,
            "keuzes": ["Geslaagden", "Alleen hbo"],
            "code_opties": OPTIES,
            "formulier": None,
            "plan_open": None,
            "plan_bevestigd": False,
        }
        drie = f"{FORMVRAAG} {tweede} Alleen hbo"
        assert gezien["controle"] == [("Alleen hbo", ["Geslaagden", "Alleen hbo"], drie)]
        assert set(gezien["poort"]) == {f"{FORMVRAAG} Geslaagden Alleen hbo"}
        _leeg(gezien)

        # 6. Een koppelvraag met Geavanceerd: een nieuwe vraag zet de staat terug, het plan wacht in de sessie.
        frames = _tot(ws, {"action": "message", "content": KOPPELVRAAG, "geavanceerd": True}, "klaar")
        [plan] = _soort(frames, "plan")
        assert plan["vraag"] == KOPPELVRAAG and _soort(frames, "message_end") == []
        assert _staat(sessie) == {
            "rondes": 0,
            "keuzes": [],
            "code_opties": [],
            "formulier": None,
            "plan_open": plan["id"],
            "plan_bevestigd": False,
        }
        assert gezien["vaste_vragen"] == [KOPPELVRAAG] and gezien["formuliervraag"] == [KOPPELVRAAG]
        assert gezien["controle"] == [(KOPPELVRAAG, [], KOPPELVRAAG)]
        _leeg(gezien)

        # 7. "Klopt, ga door": het plan loopt, zonder nieuwe vraag en zonder verduidelijking; daarna is het weg.
        frames = _tot(ws, {"action": "plan_bevestigen", "id": plan["id"], "geavanceerd": True}, "klaar")
        assert len(_soort(frames, "message_end")) == 1 and _soort(frames, "plan") == []
        assert _staat(sessie) == {
            "rondes": 0,
            "keuzes": [],
            "code_opties": [],
            "formulier": None,
            "plan_open": None,
            "plan_bevestigd": False,
        }
        # Een bevestigd plan slaat de vaste antwoorden en het formulier uit code over.
        assert gezien["vaste_vragen"] == [] and gezien["formuliervraag"] == [KOPPELVRAAG]
        assert gezien["controle"] == [(KOPPELVRAAG, [], KOPPELVRAAG)]
        _leeg(gezien)

        # 8. In een nieuw gesprek een nieuw plan, dan "Pas aan": er loopt niets, het plan is dicht. (Het nepmodel
        # rekent een vraag direct na een plan tot de beurt van dat plan, en legt dan geen tweede plan voor.)
        assert _tot(ws, {"action": "reset"}, "reset_done") == [{"type": "reset_done"}]
        frames = _tot(ws, {"action": "message", "content": KOPPELVRAAG, "geavanceerd": True}, "klaar")
        [plan] = _soort(frames, "plan")
        assert _staat(sessie)["plan_open"] == plan["id"]
        # "Pas aan" stuurt niets terug: de pong daarna zegt dat de server het frame verwerkte.
        ws.send_text(json.dumps({"action": "plan_aanpassen", "id": plan["id"]}))
        frames = _tot(ws, {"action": "ping"}, "pong")
        assert frames == [{"type": "pong"}]
        assert _staat(sessie) == {
            "rondes": 0,
            "keuzes": [],
            "code_opties": [],
            "formulier": None,
            "plan_open": None,
            "plan_bevestigd": False,
        }


def test_wijzig_zet_de_opties_van_het_formulier_uit_code_bewust_niet_terug(monkeypatch):
    """ "Wijzig" (hetzelfde formulier-`id` nog eens) zet het gesprek, de rondes en de keuzes terug naar hoe ze bij het
    formulier stonden, maar niet `clarify_code_opties`: de optielabels van de formulieren uit code in deze reeks.

    Een bewuste, vastgelegde keuze (docs/architecture-decisions.md, "Wijzig en de opties uit code"): het formulier
    van "Wijzig" is hetzelfde formulier met dezelfde opties, die de vraag toen al toevoegde. Ze terugzetten zou de
    labels van precies dit formulier vergeten, en dan telde een gekozen label uit code na "Wijzig" wel voor de zoekpoort.
    Een nieuwe vraag zet ze wel terug (`reset_clarify`)."""
    gestart: list[str] = []

    async def binnen(session, emit):
        return True

    async def verwerk(content, session, emit, model, **_):
        gestart.append(content)

    monkeypatch.setattr(chat, "_binnen_limiet", binnen)
    monkeypatch.setattr(chat, "_process_message", verwerk)
    monkeypatch.setattr(chat, "AUTH_ENABLED", False)

    form = {
        "id": "f1",
        "vragen": [
            {
                "sleutel": "maat",
                "kop": "Maat",
                "vraag": "Welke studenten bedoel je?",
                "opties": [{"label": o} for o in OPTIES],
            }
        ],
    }
    sessie = chat._new_session()
    sessie["messages"] = [{"role": "user", "content": FORMVRAAG}, {"role": "assistant", "content": "Welke studenten?"}]
    sessie["clarify_rondes"] = 0
    sessie["clarify_keuzes"] = []
    sessie["clarify_code_opties"] = list(OPTIES)
    sessie["clarify_formulier"] = {**form, "na": 2, "rondes": 0, "keuzes": []}

    async def actie(antwoorden: dict) -> None:
        taak = await chat.ACTIES["clarification_form"](
            {"action": "clarification_form", "id": "f1", "antwoorden": antwoorden}, sessie, _geen_emit, None
        )
        assert taak is not None
        await taak

    asyncio.run(actie({"maat": {"keuze": OPTIES[0]}}))
    sessie["messages"].append({"role": "user", "content": f"Maat: {OPTIES[0]}"})
    asyncio.run(actie({"maat": {"keuze": OPTIES[1]}}))

    assert gestart == [f"Maat: {OPTIES[0]}", f"Maat: {OPTIES[1]}"]
    # Het gesprek, de rondes en de keuzes gaan terug naar het formulier; het nieuwe antwoord vervangt het vorige.
    assert len(sessie["messages"]) == 2
    assert sessie["clarify_rondes"] == 1 and sessie["clarify_keuzes"] == [OPTIES[1]]
    # De opties uit code blijven staan, ook na "Wijzig".
    assert sessie["clarify_code_opties"] == OPTIES


async def _geen_emit(event: dict) -> None:
    raise AssertionError(f"onverwacht event: {event}")
