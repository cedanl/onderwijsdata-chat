"""Oude gesprekken met de vroegere verduidelijkingstool `clarify_scope` blijven werken (#1319).

De tool is weg: het model vraagt alleen nog met `formulier_voorleggen`. Een opgeslagen gesprek kan nog een
`clarify_scope`-aanroep en een `clarification`-kaart bevatten (frontend/src/__tests__/fixtures/herstelClarify.json, de
vorm die op test in de database staat). Zo'n gesprek heropent zonder fout, een lopende historie met die aanroep gaat
gewoon naar het model, en bootst het model de aanroep na, dan hoort het dat de tool onbekend is en gaat de beurt door.
"""

import asyncio
import importlib
import json
from pathlib import Path

import pytest

from agent import modelformulier
from agent.run import tools_for
from agent.stream import StreamResult
from routes import chat
from tools import LABELS
from tools.schemas import TOOL_SCHEMAS

run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")

OUD = "clarify_scope"
_FIXTURE = (
    Path(__file__).resolve().parent.parent / "frontend" / "src" / "__tests__" / "fixtures" / "herstelClarify.json"
)
_ANTWOORD = "In 2023/24 waren er veel mbo-studenten."


def _namen(tools: list[dict]) -> set[str]:
    return {t["function"]["name"] for t in tools}


def test_de_oude_tool_staat_nergens_meer_in_de_toolset():
    assert OUD not in _namen(TOOL_SCHEMAS) and OUD not in LABELS
    for session in ({}, {"clarify_rondes": 1}):
        assert OUD not in _namen(tools_for(session))
    assert modelformulier.TOOL_FORMULIER in _namen(tools_for({}))


def test_een_opgeslagen_gesprek_met_de_oude_kaart_heropent_zonder_de_aanroep():
    """Bij heropenen gaan alleen tekstbeurten naar het model: de oude aanroep en zijn toolresultaat vallen weg, de vraag
    van de kaart en het antwoord van de gebruiker blijven."""
    berichten = json.loads(_FIXTURE.read_text(encoding="utf-8"))["messages"]
    assert any(tc["function"]["name"] == OUD for m in berichten for tc in m.get("tool_calls") or [])

    historie = chat._parse_history(berichten)

    assert all(set(m) == {"role", "content"} and m["role"] in ("user", "assistant") for m in historie)
    assert OUD not in json.dumps(historie)
    assert [m["content"] for m in historie][:4] == [
        "Hoeveel mbo-studenten zijn er?",
        "Welk schooljaar bedoel je?",
        "2023/24",
        "In 2023/24 waren er …",
    ]


def _beurt(monkeypatch, history: list[dict], stappen: list[StreamResult]) -> tuple[list[dict], list[dict]]:
    """Eén chatbeurt met een nagebootst model; geeft de events en per modelronde de berichten en tools."""
    gezien: list[dict] = []

    async def fake_completion(*args, **kwargs):
        gezien.append({"messages": list(kwargs["messages"]), "tools": _namen(kwargs.get("tools") or [])})
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return stappen.pop(0)

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    asyncio.run(run_module.run(history, {}, emit, asyncio.Event(), model="openai/gpt-4o"))
    return events, gezien


_OUDE_BEURT = [
    {"role": "user", "content": "Hoeveel mbo-studenten zijn er?"},
    {
        "role": "assistant",
        "content": "Welk schooljaar bedoel je?",
        "tool_calls": [
            {
                "id": "c2",
                "type": "function",
                "function": {
                    "name": OUD,
                    "arguments": '{"vraag": "Welk schooljaar bedoel je?", "opties": ["2023/24"]}',
                },
            }
        ],
    },
    {"role": "tool", "tool_call_id": "c2", "content": "OK"},
    {"role": "user", "content": "2023/24"},
]


@pytest.mark.usefixtures("zonder_scopekaart")
def test_een_historie_met_de_oude_aanroep_gaat_zonder_de_tool_naar_het_model(monkeypatch):
    events, gezien = _beurt(monkeypatch, list(_OUDE_BEURT), [StreamResult(text=_ANTWOORD, tool_calls=[])])

    assert OUD not in gezien[0]["tools"]
    assert any(tc["function"]["name"] == OUD for m in gezien[0]["messages"] for tc in m.get("tool_calls") or [])
    assert events[-1]["type"] == "message_end" and _ANTWOORD in events[-1]["content"]


@pytest.mark.usefixtures("zonder_scopekaart")
def test_bootst_het_model_de_oude_aanroep_na_dan_hoort_het_dat_die_onbekend_is(monkeypatch):
    nagebootst = {"id": "c3", "name": OUD, "arguments": '{"vraag": "Welk jaar?", "opties": ["2023/24", "2024/25"]}'}
    stappen = [StreamResult(text="", tool_calls=[nagebootst]), StreamResult(text=_ANTWOORD, tool_calls=[])]

    events, gezien = _beurt(monkeypatch, list(_OUDE_BEURT), stappen)

    assert not [e for e in events if e["type"] in ("clarification", "message_cancel")], events
    terugmelding = next(m for m in gezien[1]["messages"] if m.get("tool_call_id") == "c3")
    assert terugmelding["content"] == f"Onbekende tool: {OUD}"
    assert events[-1]["type"] == "message_end" and _ANTWOORD in events[-1]["content"]
