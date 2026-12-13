"""Een verduidelijkingsformulier zonder vraag of opties komt nooit bij de gebruiker (#1067, #1319).

Een verduidelijking van het model met kapotte JSON-argumenten, zonder `vraag` of met te weinig `opties` beëindigde de
beurt toch en gaf een lege kaart: een bubbel zonder inhoud. Nu krijgt het model dezelfde terugmelding als bij elke
andere tool en gaat de beurt door; alleen een formulier met een vraag en minstens twee opties eindigt de beurt. Sinds
#1319 stelt het model zijn verduidelijking alleen met `formulier_voorleggen` (toets in agent/modelformulier.py).
"""

import asyncio
import importlib
import json

import pytest

from agent import modelformulier
from agent.loop import ToolCall
from agent.stream import StreamResult

run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")

NAAM = modelformulier.TOOL_FORMULIER
_VRAAG = "Hoe komt het dat het aantal eerstejaars in de techniek daalt?"


def _optie(label: str, aanbevolen: bool = False) -> dict:
    return {"label": label, "aanbevolen": aanbevolen}


def _formulier(vraag, opties) -> str:
    return json.dumps({"vragen": [{"vraag": vraag, "opties": opties}]})


_GOED = _formulier("Welke opleidingsvorm?", [_optie("Voltijd", True), _optie("Deeltijd")])
_KAPOT = '{"vragen": [{"vraag": "Welke opleidingsvorm?", "opties": [niet-json'
_ANTWOORD = "Ik ga uit van alle opleidingsvormen samen."


def _aanroep(arguments: str) -> StreamResult:
    return StreamResult(text="", tool_calls=[{"id": "c1", "name": NAAM, "arguments": arguments}])


def _beurt(monkeypatch, stappen: list[StreamResult]) -> tuple[list[dict], list[list[dict]]]:
    """Eén chatbeurt met een nagebootst model; geeft de events en de berichten die het model per ronde kreeg."""
    gezien: list[list[dict]] = []

    async def fake_completion(*args, **kwargs):
        gezien.append(list(kwargs["messages"]))
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return stappen.pop(0)

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    asyncio.run(run_module.run([{"role": "user", "content": _VRAAG}], {}, emit, asyncio.Event(), model="openai/gpt-4o"))
    return events, gezien


@pytest.mark.parametrize(
    "arguments",
    [
        _KAPOT,
        "{}",
        json.dumps({"vragen": []}),
        _formulier("x", []),
        _formulier("x", [_optie("Een", True)]),
        _formulier("   ", [_optie("A", True), _optie("B")]),
        _formulier("x", [_optie("A", True), {"beschrijving": "geen label"}]),
        _formulier("x", "A of B"),
    ],
)
@pytest.mark.usefixtures("zonder_scopekaart")
def test_een_kapotte_of_lege_verduidelijking_beeindigt_de_beurt_niet(monkeypatch, arguments):
    events, gezien = _beurt(monkeypatch, [_aanroep(arguments), StreamResult(text=_ANTWOORD, tool_calls=[])])

    assert not [e for e in events if e["type"] in ("clarification", "message_cancel")], events
    assert events[-1]["type"] == "message_end" and _ANTWOORD in events[-1]["content"]
    terugmelding = next(m for m in gezien[1] if m["role"] == "tool")
    assert terugmelding["content"].startswith("Fout:") and NAAM in terugmelding["content"]


@pytest.mark.usefixtures("zonder_scopekaart")
def test_een_kapotte_aanroep_krijgt_de_melding_van_elke_andere_tool(monkeypatch):
    _, gezien = _beurt(monkeypatch, [_aanroep(_KAPOT), StreamResult(text=_ANTWOORD, tool_calls=[])])

    terugmelding = next(m for m in gezien[1] if m["role"] == "tool")
    assert "geen geldige JSON" in terugmelding["content"]


@pytest.mark.usefixtures("zonder_scopekaart")
def test_na_een_lege_aanroep_mag_het_model_alsnog_een_goed_formulier_stellen(monkeypatch):
    events, _ = _beurt(monkeypatch, [_aanroep("{}"), _aanroep(_GOED)])

    kaarten = [e for e in events if e["type"] == "clarification"]
    assert len(kaarten) == 1
    [vraag] = kaarten[0]["vragen"]
    assert vraag["vraag"] == "Welke opleidingsvorm?" and len(vraag["opties"]) == 2


@pytest.mark.usefixtures("zonder_scopekaart")
def test_een_geldig_formulier_werkt_als_voorheen(monkeypatch):
    events, _ = _beurt(monkeypatch, [_aanroep(_GOED)])

    assert [e["type"] for e in events if e["type"] in ("message_cancel", "clarification")] == [
        "message_cancel",
        "clarification",
    ]


@pytest.mark.parametrize(
    ("args", "afgekeurd"),
    [
        ({"vragen": [{"vraag": "Welke vorm?", "opties": [_optie("A", True), _optie("B")]}]}, False),
        ({"vragen": [{"vraag": "Welke vorm?", "opties": [_optie("A", True), _optie("B"), _optie("C")]}]}, False),
        ({"vragen": [{"vraag": "Welke vorm?"}]}, True),
        ({"vragen": [{"opties": [_optie("A", True), _optie("B")]}]}, True),
        ({"vragen": [{"vraag": 5, "opties": [_optie("A", True), _optie("B")]}]}, True),
        ({"vragen": [{"vraag": "Welke vorm?", "opties": [_optie("A", True), _optie("")]}]}, True),
        ({"vragen": [{"vraag": "Welke vorm?", "opties": [_optie("A", True), 7]}]}, True),
    ],
)
def test_alleen_een_vraag_met_minstens_twee_opties_is_een_formulier(args, afgekeurd):
    call = ToolCall("c1", NAAM, json.dumps(args), args)

    assert (
        modelformulier.afgekeurd(call, _VRAAG, None, formulier_mogelijk=True, vast=frozenset()) is not None
    ) is afgekeurd
