"""De zoekpoort voor vo-context beslist op de vraag van de gebruiker, niet op de zoekterm van het model (#597).

run() zet de vraag van de beurt voor de tools; een tool draait in een thread (asyncio.to_thread) en erft hem.
"""

import asyncio
import importlib
from unittest.mock import patch

from agent.loop import LoopResult
from agent.vaste_vragen import vaste_vragen
from tools import ho_markers, instelling

run_module = importlib.import_module("agent.run")  # agent.run is ook de naam van de functie


def _poort_tijdens_de_loop(messages, session=None, zoekterm="vwo leerlingen hbo"):
    """Wat de poort in een tool van deze beurt zegt over `zoekterm`, en op welke tekst hij besliste."""
    gezien: dict = {}

    async def nep_loop(history, **kwargs):
        gezien["poort"] = await asyncio.to_thread(ho_markers.vo_context_poort, zoekterm)
        gezien["vraag"] = ho_markers._beurtvraag.get()
        return LoopResult(aborted="stream", text="Klaar.")

    async def emit(ev):
        pass

    with (
        patch.object(run_module, "tool_loop", nep_loop),
        patch.object(run_module, "vaste_vragen", lambda *a, **k: []),
        patch.object(run_module, "vo_schoolvraag", lambda *a, **k: None),
        # Een zuivere vo-vraag stopt anders vóór de loop (#647); hier gaat het om de poort in de tools.
        patch.object(run_module, "po_vraag", lambda *a, **k: None),
    ):
        asyncio.run(run_module.run(messages, session=session or {}, emit=emit))
    return gezien


def _onderwijsvraag(vraag: str):
    """De vraag "Landelijk of per sector?" uit code (de dimensie `sector` van het profiel studenten)."""
    kaart = next((k for k in vaste_vragen(vraag) if k.slot == "sector"), None)
    assert kaart is not None
    return kaart


def test_een_vo_vraag_houdt_de_poort_dicht_ook_als_het_model_hbo_zoekt():
    gezien = _poort_tijdens_de_loop([{"role": "user", "content": "Hoeveel leerlingen zitten er op het vwo?"}])

    assert gezien == {"poort": False, "vraag": "Hoeveel leerlingen zitten er op het vwo?"}


def test_een_ho_vraag_opent_de_poort_ook_als_het_model_het_ho_weglaat():
    vraag = "Hoeveel vwo-leerlingen stromen door naar het wo?"
    assert _poort_tijdens_de_loop([{"role": "user", "content": vraag}], zoekterm="doorstroom vwo")["poort"] is True


def test_een_keuze_op_een_verduidelijkingsvraag_telt_met_de_vraag_die_ze_afbakent():
    """Een keuze als "2023/24" noemt zelf niets; de vraag ervoor noemt het hbo."""
    messages = [
        {"role": "user", "content": "Aansluiting vo-hbo?"},
        {"role": "assistant", "content": "Welke maat bedoel je bij 'Aansluiting vo-hbo'?"},
        {"role": "user", "content": "2023/24"},
    ]

    session = {"clarify_rondes": 1, "clarify_keuzes": ["2023/24"]}
    gezien = _poort_tijdens_de_loop(messages, session=session, zoekterm="doorstroom vwo")

    assert gezien == {"poort": True, "vraag": "Aansluiting vo-hbo? 2023/24"}


def test_een_nieuwe_vraag_neemt_de_vorige_niet_mee():
    """Zonder verduidelijkingsronde telt alleen de laatste vraag: een eerdere ho-vraag opent de poort niet."""
    messages = [
        {"role": "user", "content": "Hoeveel hbo-studenten zijn er?"},
        {"role": "assistant", "content": "Er zijn 500.000 hbo-studenten."},
        {"role": "user", "content": "En hoeveel leerlingen op het vwo?"},
    ]

    assert _poort_tijdens_de_loop(messages)["poort"] is False


def test_een_doorstroomvraag_zonder_ho_woord_opent_de_poort_en_een_vervolgvraag_niet():
    """Doorstroom uit het vo opent de poort (#877); "En voor het vwo?" daarna noemt zelf niets (#597)."""
    vraag = "Waar gaan havo-leerlingen heen na hun diploma?"
    assert _poort_tijdens_de_loop([{"role": "user", "content": vraag}], zoekterm="havo")["poort"] is True

    messages = [
        {"role": "user", "content": vraag},
        {"role": "assistant", "content": "Van de havisten gaat het grootste deel naar het hbo."},
        {"role": "user", "content": "En voor het vwo?"},
    ]
    assert _poort_tijdens_de_loop(messages, zoekterm="doorstroom vwo")["poort"] is False


def test_een_keuze_na_een_doorstroomvraag_telt_met_die_vraag():
    messages = [
        {"role": "user", "content": "Hoeveel vmbo-leerlingen stromen door?"},
        {"role": "assistant", "content": "Welk schooljaar bedoel je?"},
        {"role": "user", "content": "2023/24"},
    ]
    session = {"clarify_rondes": 1, "clarify_keuzes": ["2023/24"]}
    assert _poort_tijdens_de_loop(messages, session=session, zoekterm="vmbo")["poort"] is True


def test_een_keuze_op_een_kaart_uit_code_opent_de_poort_niet(monkeypatch):
    """Het label "Landelijk: mbo, hbo en wo samen" van de onderwijsvraag uit code noemt het hbo, maar de
    vraag gaat niet over vervolgonderwijs (#968). Met het label opende de poort en vond "aantal leerlingen" vo-tabellen."""
    monkeypatch.setattr(instelling, "get_all", lambda: [])
    session: dict = {"clarify_rondes": 0}
    messages = [{"role": "user", "content": "Hoeveel leerlingen?"}]
    kaart = _onderwijsvraag("Hoeveel leerlingen?")

    async def emit(ev):
        pass

    asyncio.run(run_module._vaste_verduidelijking([kaart], messages, session, emit))
    # Zoals de route het antwoord op het formulier vastlegt (#1306): één beurt met de kop, de keuzes los in de sessie.
    label = kaart.opties[0]["label"]
    session["clarify_rondes"] = 1
    session["clarify_keuzes"] = [label]
    messages.append({"role": "user", "content": f"Afbakening: {label}"})
    assert ho_markers.opent_vo_context(f"Hoeveel leerlingen? {label}")

    gezien = _poort_tijdens_de_loop(messages, session=session, zoekterm="aantal leerlingen")

    assert gezien == {"poort": False, "vraag": "Hoeveel leerlingen?"}


def test_na_de_beurt_is_er_geen_beurtvraag_meer():
    _poort_tijdens_de_loop([{"role": "user", "content": "Hoeveel hbo-studenten zijn er?"}])

    assert ho_markers._beurtvraag.get() is None


def test_de_kaart_uit_code_is_vast_en_krijgt_geen_modelnaam_eronder(monkeypatch):
    """#1111: de frontend noemt alleen onder een tekst van het model "Antwoord van <model>"; een kaart uit code is vast."""
    monkeypatch.setattr(instelling, "get_all", lambda: [])
    kaart = _onderwijsvraag("Hoeveel leerlingen?")
    events: list[dict] = []

    async def emit(ev):
        events.append(ev)

    asyncio.run(run_module._vaste_verduidelijking([kaart], [], {}, emit))

    [formulier] = [e for e in events if e["type"] == "clarification"]
    assert formulier["vast"] is True
    assert [(v["vraag"], [o["label"] for o in v["opties"]]) for v in formulier["vragen"]] == [
        (kaart.vraag, [o["label"] for o in kaart.opties])
    ]
