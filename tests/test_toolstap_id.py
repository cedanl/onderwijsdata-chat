"""#1489: tool_start en tool_end dragen het id van de toolaanroep, zodat de redeneerkaart elk einde aan zijn eigen
begin koppelt, ook als twee aanroepen van dezelfde tool tegelijk lopen en in omgekeerde volgorde eindigen."""

import asyncio
import json

from agent import controlestappen
from agent import loop as loop_module
from agent.loop import ToolCall


def _events(monkeypatch, calls: list[ToolCall]) -> list[dict]:
    def dispatch(name, args):
        return json.dumps({"data_key": f"duo:{args['maat']}:0", "rijen": [{"AANTAL": 1}]}), None

    monkeypatch.setattr(loop_module, "dispatch", dispatch)
    monkeypatch.setattr(loop_module, "_generate_snippet", lambda name, args, result, recept_van=None: f"# {args}")
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    async def beide():
        await asyncio.gather(*[loop_module._execute_tool(c, emit) for c in calls])

    asyncio.run(beide())
    return events


def _call(call_id: str, maat: str) -> ToolCall:
    args = {"maat": maat}
    return ToolCall(id=call_id, name="get_maat", arguments=str(args), args=args)


def test_begin_en_einde_van_een_aanroep_dragen_hetzelfde_id(monkeypatch):
    events = _events(monkeypatch, [_call("call_a", "ingeschreven_personen_ho")])

    assert [(e["type"], e.get("id")) for e in events] == [("tool_start", "call_a"), ("tool_end", "call_a")]


def test_twee_parallelle_aanroepen_van_een_tool_krijgen_elk_een_eigen_id(monkeypatch):
    events = _events(monkeypatch, [_call("call_a", "ingeschreven_personen_ho"), _call("call_b", "eerstejaars_ho")])

    starts = {e["id"]: e["input"]["maat"] for e in events if e["type"] == "tool_start"}
    ends = {e["id"]: e for e in events if e["type"] == "tool_end"}
    assert starts == {"call_a": "ingeschreven_personen_ho", "call_b": "eerstejaars_ho"}
    assert "ingeschreven_personen_ho" in ends["call_a"]["snippet"]
    assert "eerstejaars_ho" in ends["call_b"]["snippet"]


def test_de_kruiscontrole_draagt_ook_een_id(monkeypatch):
    """De DUO-kant van een bronpaar is geen modelstap, maar haar begin en einde horen net zo bij elkaar."""
    monkeypatch.setattr(controlestappen.bronparen, "duo_getal", lambda paar, startjaar: '{"waarde": 1}')
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    paar = controlestappen.bronparen.paren()[0]
    asyncio.run(controlestappen._kruisstap(paar, 2023, emit, None))

    ids = [e.get("id") for e in events]
    assert len(ids) == 2 and ids[0] and ids[0] == ids[1]
