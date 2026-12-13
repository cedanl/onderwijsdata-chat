"""Een herhaalde grafiekvraag eindigt nooit in een leeg antwoord (#1354).

"Maak er een visualisatie van", twee keer achter elkaar in hetzelfde gesprek: de tweede beurt eindigde in een lege
assistentbubbel zonder tekst en zonder grafiek. Hier antwoordt een nagebootst model leeg of zonder tool, en elke
beurt moet toch eindigen met tekst, een grafiek of een melding waarom er geen kwam.
"""

import asyncio
import importlib
import json

import pandas as pd
import pytest

from agent import beurtvraag
from agent.stream import StreamResult
from tools import store
from tools.store import KeyMeta

pytestmark = pytest.mark.usefixtures("zonder_scopekaart")  # de kaart uit code is hier niet het onderwerp

run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")

_KEY = "duo:p01hoinges:0"
_VRAAG = "maak er een visualisatie van"


def _gesprek() -> list[dict]:
    """Een vraag met data, een eerste visualisatie, en dan dezelfde vraag nog een keer."""
    return [
        {"role": "user", "content": "Hoeveel mbo-studenten waren er per jaar?"},
        {"role": "assistant", "content": "In 2023 waren er 1 mbo-studenten."},
        {"role": "user", "content": _VRAAG},
        {"role": "assistant", "content": "Hierboven staat de staafgrafiek van het aantal mbo-studenten."},
        {"role": "user", "content": _VRAAG},
    ]


def _beurt(monkeypatch, rondes: list[StreamResult], stop: asyncio.Event | None = None) -> tuple[str, list[dict]]:
    store.put(_KEY, pd.DataFrame({"AANTAL": [1]}), KeyMeta(bron="duo", dataset="p01hoinges", resource=0))

    async def fake_completion(*args, **kwargs):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return rondes.pop(0) if rondes else StreamResult(text="", tool_calls=[])

    async def fake_execute_tool(call, emit, recept_van=None):
        return json.dumps({"data_key": _KEY, "totaal_rijen": 1}), None

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute_tool)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    session: dict = {"data_keys": [_KEY]}
    text = asyncio.run(run_module.run(_gesprek(), session, emit, stop or asyncio.Event()))
    return text, events


def _slot(events: list[dict]) -> dict:
    ends = [e for e in events if e["type"] == "message_end"]
    assert ends, "de beurt sloot niet af met message_end"
    return ends[-1]


@pytest.mark.parametrize(
    "rondes",
    [
        pytest.param([StreamResult(text="", tool_calls=[]), StreamResult(text="", tool_calls=[])], id="twee-keer-leeg"),
        pytest.param(
            [
                StreamResult(text="De visualisatie staat hierboven.", tool_calls=[]),
                StreamResult(text="", tool_calls=[]),
            ],
            id="eerst-zonder-tool-dan-leeg",
        ),
        pytest.param([StreamResult(text="   \n", tool_calls=[])], id="alleen-witruimte"),
    ],
)
def test_herhaalde_grafiekvraag_geeft_een_antwoord(monkeypatch, rondes):
    text, events = _beurt(monkeypatch, rondes)
    slot = _slot(events)
    assert slot["content"].strip(), f"leeg slotbericht: {slot}"
    assert text.strip()
    # Geen grafiek: de melding eronder zegt waarom het antwoord er geen heeft.
    assert not any(e["type"] == "figure" for e in events)
    assert any("grafiek" in zin for zin in slot.get("controle", [])), slot


def test_lege_beurt_zonder_grafiekvraag_krijgt_een_melding(monkeypatch):
    """Ook zonder grafiekverzoek: een beurt zonder tekst, figuur of formulier sluit met een Nederlandse melding."""
    monkeypatch.setattr(beurtvraag, "laatste_vraag", lambda messages: "Hoeveel mbo-studenten?")
    _, events = _beurt(monkeypatch, [StreamResult(text="", tool_calls=[])])
    slot = _slot(events)
    assert slot["content"] == run_module.LEEG_ANTWOORD
    assert "aborted" not in slot
    assert not any(e["type"] == "error" for e in events)
