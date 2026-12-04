"""De gedeelde toolloop van chat, rapport en dashboard (#192).

De LLM-stroom wordt nagebootst: elke stap is één StreamResult. Tools draaien echt
via dispatch() tenzij een test _execute_tool vervangt.
"""

import asyncio
import json
import time

import plotly.graph_objects as go
import pytest

from agent import loop as loop_module
from agent.stream import StreamResult
from core.logging_util import tekst_kenmerk


def _envelop(status: str, kandidaten: list[dict]) -> str:
    """Een search_catalog-uitkomst in de vaste envelope (#358)."""
    return json.dumps({"status": status, "catalogus": "test", "kandidaten": kandidaten})


def _call(name: str, arguments: str = "{}", call_id: str = "t1") -> dict:
    return {"id": call_id, "name": name, "arguments": arguments}


def _steps(monkeypatch, steps: list[StreamResult], seen: list | None = None) -> None:
    async def fake_completion(*args, **kwargs):
        if seen is not None:
            seen.append(list(kwargs["messages"]))
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return steps.pop(0)

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)


def _fake_tools(monkeypatch, results: dict[str, str], calls: list | None = None) -> None:
    async def fake_execute(call, emit, recept_van=None):
        if calls is not None:
            calls.append(call.name)
        return results[call.name], None

    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute)


def _run(messages=None, **kwargs):
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    kwargs.setdefault("max_iterations", 5)
    kwargs.setdefault("max_result_chars", 1000)
    result = asyncio.run(
        loop_module.tool_loop(
            messages if messages is not None else [{"role": "user", "content": "vraag"}],
            model="openai/gpt-4o",
            tools=[],
            emit=emit,
            **kwargs,
        )
    )
    return result, events


def test_answer_without_tools_ends_the_loop(monkeypatch):
    _steps(monkeypatch, [StreamResult(text="Antwoord.", tool_calls=[], finish_reason="stop")])

    result, _ = _run()

    assert result.text == "Antwoord."
    assert result.finish_reason == "stop"
    assert not result.aborted and not result.exhausted


def test_tool_result_goes_back_to_the_model_and_is_kept_in_full(monkeypatch):
    lang = "x" * 50
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("query_data")]),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )
    _fake_tools(monkeypatch, {"query_data": lang})
    messages = [{"role": "user", "content": "vraag"}]

    result, _ = _run(messages, max_result_chars=10)

    assert result.tool_results == [lang]
    tool_msg = next(m for m in messages if m["role"] == "tool")
    assert tool_msg["content"].startswith("x" * 10) and "afgekapt" in tool_msg["content"]
    assert result.tool_calls == [{"name": "query_data", "arguments": "{}"}]


def test_invalid_tool_arguments_become_feedback_not_a_crash(monkeypatch):
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("query_data", '{"data_key": "x",\x01}')]),
            StreamResult(text="Hersteld.", tool_calls=[]),
        ],
    )
    executed: list[str] = []
    _fake_tools(monkeypatch, {}, executed)
    messages = [{"role": "user", "content": "vraag"}]

    result, _ = _run(messages)

    assert result.text == "Hersteld."
    assert executed == []
    assert "geen geldige JSON" in next(m for m in messages if m["role"] == "tool")["content"]


def test_identical_calls_run_once(monkeypatch):
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("query_data", call_id="a"), _call("query_data", call_id="b")]),
            StreamResult(text="", tool_calls=[_call("query_data", call_id="c")]),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )
    executed: list[str] = []
    _fake_tools(monkeypatch, {"query_data": "rijen"}, executed)

    result, _ = _run()

    assert executed == ["query_data"]
    assert result.tool_results == ["rijen", "rijen", "rijen"]


def test_tool_limit_blocks_further_calls(monkeypatch):
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("search_catalog", '{"q": 1}')]),
            StreamResult(text="", tool_calls=[_call("search_catalog", '{"q": 2}')]),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )
    executed: list[str] = []
    _fake_tools(monkeypatch, {"search_catalog": _envelop("candidates", [{"_cbs_id": "85423NED"}])}, executed)
    messages = [{"role": "user", "content": "vraag"}]

    _run(messages, tool_limits={"search_catalog": 1})

    assert executed == ["search_catalog"]
    assert "LIMIET" in [m for m in messages if m["role"] == "tool"][-1]["content"]


def test_a_search_without_hits_does_not_use_up_the_limit(monkeypatch):
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("search_catalog", '{"q": 1}')]),
            StreamResult(text="", tool_calls=[_call("search_catalog", '{"q": 2}')]),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )
    executed: list[str] = []
    _fake_tools(monkeypatch, {"search_catalog": _envelop("no_match", [])}, executed)
    messages = [{"role": "user", "content": "vraag"}]

    _run(messages, tool_limits={"search_catalog": 1})

    assert executed == ["search_catalog", "search_catalog"]
    assert not any("LIMIET" in m["content"] for m in messages if m["role"] == "tool")


def test_on_tool_result_sees_every_call_with_its_parsed_arguments(monkeypatch):
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("query_data", '{"data_key": "k"}')]),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )
    _fake_tools(monkeypatch, {"query_data": "rijen"})
    seen: list = []

    async def on_tool_result(call, result, figure):
        seen.append((call.name, call.args, result, figure))

    _run(on_tool_result=on_tool_result)

    assert seen == [("query_data", {"data_key": "k"}, "rijen", None)]


def test_identical_tool_call_shows_its_figure_once_but_answers_every_call(monkeypatch):
    # #218: a cache hit re-emitted the figure, so the user saw the same chart twice.
    _steps(
        monkeypatch,
        [
            StreamResult(
                text="", tool_calls=[_call("create_plot", '{"x": "a"}', "t1"), _call("create_plot", '{"x": "a"}', "t2")]
            ),
            StreamResult(text="", tool_calls=[_call("create_plot", '{"x": "a"}', "t3")]),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )
    executed: list[str] = []

    async def fake_execute(call, emit, recept_van=None):
        executed.append(call.name)
        return "grafiek gemaakt", "FIG"

    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute)
    seen: list = []

    async def on_tool_result(call, result, figure):
        seen.append((call.id, result, figure))

    messages = [{"role": "user", "content": "vraag"}]
    _run(messages, on_tool_result=on_tool_result)

    assert executed == ["create_plot"]
    assert [figure for _, _, figure in seen] == ["FIG", None, None]
    assert all(result == "grafiek gemaakt" for _, result, _ in seen)
    assert [m["content"] for m in messages if m["role"] == "tool"] == ["grafiek gemaakt"] * 3


def test_the_same_chart_from_differently_written_arguments_is_shown_once(monkeypatch):
    # #327: after a correction round the model called create_plot again with the same arguments in
    # another order. Another cache key, the same chart: the top-5 answer showed it twice.
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("create_plot", '{"x": "a", "y": "b"}', "t1")]),
            StreamResult(text="", tool_calls=[_call("create_plot", '{"y":"b","x":"a"}', "t2")]),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )

    async def fake_execute(call, emit, recept_van=None):
        return "grafiek gemaakt", go.Figure(go.Bar(x=["a"], y=[1]))

    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute)
    seen: list = []

    async def on_tool_result(call, result, figure):
        seen.append(figure)

    _run(on_tool_result=on_tool_result)

    assert [f is not None for f in seen] == [True, False]


def test_same_tool_with_other_arguments_shows_another_figure(monkeypatch):
    _steps(
        monkeypatch,
        [
            StreamResult(
                text="", tool_calls=[_call("create_plot", '{"x": "a"}', "t1"), _call("create_plot", '{"x": "b"}', "t2")]
            ),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )

    async def fake_execute(call, emit, recept_van=None):
        return "ok", f"FIG-{call.args['x']}"

    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute)
    seen: list = []

    async def on_tool_result(call, result, figure):
        seen.append(figure)

    _run(on_tool_result=on_tool_result)

    assert seen == ["FIG-a", "FIG-b"]


def test_halt_tool_ends_the_turn_without_running(monkeypatch):
    args = '{"vragen": [{"vraag": "Welk jaar?"}]}'
    _steps(monkeypatch, [StreamResult(text="", tool_calls=[_call("formulier_voorleggen", args)])])
    executed: list[str] = []
    _fake_tools(monkeypatch, {}, executed)
    messages = [{"role": "user", "content": "vraag"}]

    result, _ = _run(messages, halt_on=frozenset({"formulier_voorleggen"}))

    assert executed == []
    assert result.halted_on.name == "formulier_voorleggen"
    assert result.halted_on.args == {"vragen": [{"vraag": "Welk jaar?"}]}
    assert messages[-1] == {"role": "tool", "tool_call_id": "t1", "content": "OK"}


def test_a_call_to_an_unknown_tool_gets_an_error_and_the_model_goes_on(monkeypatch):
    # suggest_follow_ups is gone (#539): a model that still calls it gets the reply for any unknown tool.
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("suggest_follow_ups")]),
            StreamResult(text="Het antwoord.", tool_calls=[]),
        ],
    )
    messages = [{"role": "user", "content": "vraag"}]

    result, _ = _run(messages)

    assert result.text == "Het antwoord."
    assert messages[2] == {"role": "tool", "tool_call_id": "t1", "content": "Onbekende tool: suggest_follow_ups"}


def test_stop_while_tools_run_aborts_before_the_next_model_call(monkeypatch):
    stop_event = asyncio.Event()
    _steps(monkeypatch, [StreamResult(text="Even kijken.", tool_calls=[_call("search_catalog")])])

    async def fake_execute(call, emit, recept_van=None):
        stop_event.set()
        return "treffers", None

    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute)

    result, _ = _run(stop_event=stop_event)

    assert result.aborted == "tools"
    assert result.text == "Even kijken."


def test_stop_during_the_stream_keeps_the_text(monkeypatch):
    stop_event = asyncio.Event()

    async def fake_completion(*args, **kwargs):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        assert stop_event is not None
        stop_event.set()
        return StreamResult(text="Half", tool_calls=[])

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)

    result, _ = _run(stop_event=stop_event)

    assert result.aborted == "stream"
    assert result.text == "Half"


def test_running_out_of_iterations_is_reported(monkeypatch):
    _steps(monkeypatch, [StreamResult(text="", tool_calls=[_call("query_data", call_id=str(i))]) for i in range(2)])
    _fake_tools(monkeypatch, {"query_data": "rijen"})

    result, _ = _run(max_iterations=2)

    assert result.exhausted


def _steps_with_kwargs(monkeypatch, steps: list[StreamResult], seen: list) -> None:
    async def fake_completion(*args, **kwargs):
        seen.append(kwargs)
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return steps.pop(0)

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)


def test_budget_op_eindigt_in_een_afrondronde_zonder_tools(monkeypatch):
    """#381: de stappen haalden al data op; het model rondt af met wat er is."""
    seen: list = []
    tool_steps = [StreamResult(text="", tool_calls=[_call("query_data", call_id=str(i))]) for i in range(2)]
    _steps_with_kwargs(monkeypatch, [*tool_steps, StreamResult(text="Deelantwoord.", tool_calls=[])], seen)
    _fake_tools(monkeypatch, {"query_data": "rijen"})

    result, _ = _run(max_iterations=2, wrap_up="Rond af met wat je hebt.")

    assert result.text == "Deelantwoord."
    assert result.wrapped_up and not result.exhausted
    assert seen[-1]["tool_choice"] == "none"
    assert seen[-1]["messages"][-1] == {"role": "user", "content": "Rond af met wat je hebt."}
    assert "tool_choice" not in seen[0]


def test_afrondronde_die_toch_tools_vraagt_is_op(monkeypatch):
    seen: list = []
    steps = [StreamResult(text="", tool_calls=[_call("query_data", call_id=str(i))]) for i in range(3)]
    _steps_with_kwargs(monkeypatch, steps, seen)
    _fake_tools(monkeypatch, {"query_data": "rijen"})
    messages = [{"role": "user", "content": "vraag"}]

    result, _ = _run(messages, max_iterations=2, wrap_up="Rond af.")

    assert result.exhausted and not result.wrapped_up
    assert sum(1 for m in messages if m.get("tool_calls")) == 2  # de afrondronde voert niets meer uit


def test_stappen_onthouden_welke_tool_wat_gaf(monkeypatch):
    _steps(
        monkeypatch,
        [StreamResult(text="", tool_calls=[_call("query_data")]), StreamResult(text="Klaar.", tool_calls=[])],
    )
    _fake_tools(monkeypatch, {"query_data": "rijen"})

    result, _ = _run()

    assert result.steps == [("query_data", "rijen")]
    assert result.tool_results == ["rijen"]


def test_check_gets_one_correction_round(monkeypatch):
    seen: list = []
    _steps(
        monkeypatch,
        [StreamResult(text="Fout 12.345", tool_calls=[]), StreamResult(text="Goed 10", tool_calls=[])],
        seen,
    )

    result, _ = _run(
        check=lambda text, tool_results: ["12.345 staat niet in de data"] if "12.345" in text else [],
        correction=lambda problems: "Herstel: " + "; ".join(problems),
    )

    assert result.text == "Goed 10"
    assert result.problems == []
    assert seen[-1][-1] == {"role": "user", "content": "Herstel: 12.345 staat niet in de data"}


def test_check_problems_that_remain_are_returned_not_retried_again(monkeypatch):
    _steps(monkeypatch, [StreamResult(text="Fout 1", tool_calls=[]), StreamResult(text="Fout 2", tool_calls=[])])

    result, _ = _run(check=lambda text, tool_results: ["fout"], correction=lambda problems: "Herstel")

    assert result.text == "Fout 2"
    assert result.problems == ["fout"]


def test_model_error_keeps_the_partial_result_when_the_caller_can_use_it(monkeypatch):
    _steps(monkeypatch, [StreamResult(text="", tool_calls=[_call("create_plot")])])
    _fake_tools(monkeypatch, {"create_plot": "grafiek"})
    calls = {"n": 0}
    real_fake = loop_module.acompletion_with_backoff

    async def failing_second_call(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("rate limit")
        return await real_fake(*args, **kwargs)

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", failing_second_call)

    result, _ = _run(keep_partial=lambda: True)
    assert result.partial_error == "rate limit"

    calls["n"] = 0
    _steps(monkeypatch, [StreamResult(text="", tool_calls=[_call("create_plot")])])
    monkeypatch.setattr(loop_module, "acompletion_with_backoff", failing_second_call)
    with pytest.raises(RuntimeError):
        _run(keep_partial=lambda: False)


def test_caller_hears_about_the_correction_before_it_runs(monkeypatch):
    _steps(monkeypatch, [StreamResult(text="Fout 12.345", tool_calls=[]), StreamResult(text="Goed", tool_calls=[])])
    heard: list = []

    async def on_correction(problems):
        heard.append(problems)

    _run(
        check=lambda text, tool_results: ["12.345"] if "12.345" in text else [],
        correction=lambda problems: "Herstel",
        on_correction=on_correction,
    )

    assert heard == [["12.345"]]


# --- #18: geladen dataset gekoppeld aan de zoekactie ervoor ---

_TREFFERS = _envelop(
    "candidates",
    [{"_cbs_id": "85423NED"}, {"_ckan_id": "p01hoinges"}, {"_ckan_id": "p02ho1ejrs"}, {"_ckan_id": "ver-weg"}],
)


def _search_then_load(monkeypatch, laad_tool, laad_args):
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("search_catalog", '{"query": "ingeschrevenen"}', "t1")]),
            StreamResult(text="", tool_calls=[_call(laad_tool, laad_args, "t2")]),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )
    _fake_tools(monkeypatch, {"search_catalog": _TREFFERS, laad_tool: '{"data_key": "k"}'})


def test_load_inside_the_top_three_is_logged_without_deviation(monkeypatch, caplog):
    _search_then_load(monkeypatch, "get_duo_data", '{"dataset_id": "p01hoinges"}')

    with caplog.at_level("INFO", logger="agent.search_trace"):
        _run()

    assert any("CATALOGUS_GELADEN" in r.message and "afwijking=nee" in r.message for r in caplog.records)
    assert not any("CATALOGUS_AFWIJKING" in r.message for r in caplog.records)


def test_load_lines_carry_the_catalogue_digest(monkeypatch, caplog):
    # A shifted top three after a catalogue update must be told apart from a behaviour change (#344).
    from tools.catalog import catalogus_digest

    _search_then_load(monkeypatch, "get_duo_data", '{"dataset_id": "p01hoinges"}')

    with caplog.at_level("INFO", logger="agent.search_trace"):
        _run()

    [record] = [r for r in caplog.records if "CATALOGUS_GELADEN" in r.message]
    assert f"catalogus={catalogus_digest()}" in record.message


def test_load_outside_the_top_three_is_a_separate_metric(monkeypatch, caplog):
    # "ver-weg" is hit four: the model had to correct the ranking.
    _search_then_load(monkeypatch, "get_duo_data", '{"dataset_id": "ver-weg"}')

    with caplog.at_level("INFO", logger="agent.search_trace"):
        _run()

    [record] = [r for r in caplog.records if "CATALOGUS_AFWIJKING" in r.message]
    assert "ver-weg" in record.message
    assert "85423NED" in record.message  # the top three it was measured against
    # The query comes from the user's question: only its length and hash, the same as on the search line (#475).
    assert tekst_kenmerk("ingeschrevenen", "query_") in record.message
    assert "ingeschrevenen" not in record.message


def test_rio_load_is_matched_on_its_resource_argument(monkeypatch, caplog):
    _search_then_load(monkeypatch, "get_rio_data", '{"resource": "p02ho1ejrs"}')

    with caplog.at_level("INFO", logger="agent.search_trace"):
        _run()

    assert any("afwijking=nee" in r.message for r in caplog.records)


def test_dezelfde_selectie_in_andere_spelling_draait_een_keer(monkeypatch):
    """#342: de identiteit van een aanroep is het canonieke plan, niet de letterlijke modeljson."""
    a = '{"data_key": "duo:x:1", "filters": {"GESLACHT": "man"}}'
    b = '{"filters": {"GESLACHT__in": ["Man"]}, "data_key": "DUO:x:1"}'
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("query_data", a, "a"), _call("query_data", b, "b")]),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )
    executed: list[str] = []
    _fake_tools(monkeypatch, {"query_data": "rijen"}, executed)

    result, _ = _run()

    assert executed == ["query_data"]
    assert result.tool_results == ["rijen", "rijen"]


def test_spellingsvarianten_delen_een_load_en_een_snippet(monkeypatch):
    """Twee spellingen van dezelfde selectie: één tool_start/tool_end (dus één snippet), één data_key."""
    import json as _json

    import pandas as pd

    from tools import store

    store.put(
        "duo:x:1",
        pd.DataFrame({"GESLACHT": ["Man", "Vrouw"], "AANTAL": [1, 2]}),
        store.KeyMeta(bron="duo", dataset="x", resource=1),
    )
    a = '{"data_key": "duo:x:1", "filters": {"GESLACHT": "man"}}'
    b = '{"filters": {"GESLACHT__in": ["Man"]}, "data_key": "DUO:x:1"}'
    _steps(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_call("query_data", a, "a"), _call("query_data", b, "b")]),
            StreamResult(text="Klaar.", tool_calls=[]),
        ],
    )

    result, events = _run()

    assert len([e for e in events if e["type"] == "tool_end"]) == 1
    keys = {_json.loads(r)["data_key"] for r in result.tool_results}
    assert len(keys) == 1


# --- #1423: de antwoordcontrole draait in een thread, niet synchroon in de coroutine ---


async def _grootste_stilstand(taak: asyncio.Future) -> float:
    """Een ticker van 0,05 s naast `taak`: de langste tijd tussen twee tikken, zolang de taak loopt."""
    grootste, vorige = 0.0, time.monotonic()
    while not taak.done():
        await asyncio.sleep(0.05)
        nu = time.monotonic()
        grootste, vorige = max(grootste, nu - vorige), nu
    return grootste


def test_een_trage_controle_houdt_de_event_loop_niet_stil(monkeypatch):
    """#1423-4: beide controles (voor en na de herkansing) lopen in een thread; de ticker blijft tikken."""
    _steps(monkeypatch, [StreamResult(text="Fout 12.345", tool_calls=[]), StreamResult(text="Goed 10", tool_calls=[])])
    aanroepen = []

    def trage_controle(text, tool_results):
        aanroepen.append(text)
        time.sleep(1)
        return ["12.345 staat niet in de data"] if "12.345" in text else []

    async def main():
        taak = asyncio.ensure_future(
            loop_module.tool_loop(
                [{"role": "user", "content": "vraag"}],
                model="openai/gpt-4o",
                tools=[],
                emit=lambda event: asyncio.sleep(0),
                max_iterations=5,
                max_result_chars=1000,
                check=trage_controle,
                correction=lambda problems: "Herstel",
            )
        )
        stilstand = await _grootste_stilstand(taak)
        return await taak, stilstand

    result, stilstand = asyncio.run(main())

    assert aanroepen == ["Fout 12.345", "Goed 10"]
    assert result.text == "Goed 10" and result.problems == []
    assert stilstand < 0.25, f"de event loop stond {stilstand:.2f} s stil"


def test_een_stop_tijdens_de_controle_geeft_niet_gecontroleerd_en_wacht_niet(monkeypatch):
    """#1423-5: de stop (ook die van de tijdsgrens) breekt een lange controle af; het antwoord is niet gecontroleerd,
    met een melding, nooit stil geslaagd."""
    _steps(monkeypatch, [StreamResult(text="Antwoord 10", tool_calls=[])])

    def trage_controle(text, tool_results):
        time.sleep(1.5)
        return []

    async def main():
        stop = asyncio.Event()
        asyncio.get_running_loop().call_later(0.2, stop.set)
        start = time.monotonic()
        result = await loop_module.tool_loop(
            [{"role": "user", "content": "vraag"}],
            model="openai/gpt-4o",
            tools=[],
            emit=lambda event: asyncio.sleep(0),
            max_iterations=5,
            max_result_chars=1000,
            stop_event=stop,
            check=trage_controle,
        )
        return result, time.monotonic() - start

    result, duur = asyncio.run(main())

    assert duur < 1.2
    assert result.text == "Antwoord 10"
    [probleem] = result.problems
    assert probleem.niet_gecontroleerd and "Niet gecontroleerd" in probleem


def _beurt_met_trage_controle(monkeypatch, controle_s: float, grens_s: float) -> tuple[list[dict], float]:
    """Een hele beurt (`agent.run.run`) met een nagebootst model en een antwoordcontrole die `controle_s` duurt."""
    import importlib

    run_module = importlib.import_module("agent.run")
    monkeypatch.setattr(run_module, "vaste_vragen", lambda vraag, settings, **_: [])
    _steps(monkeypatch, [StreamResult(text="Er zijn veel opleidingen.", tool_calls=[])])

    def trage_controle(text, tool_results):
        time.sleep(controle_s)
        return []

    monkeypatch.setattr(run_module, "antwoordcontrole", lambda *args, **kwargs: trage_controle)
    monkeypatch.setattr(run_module, "RUN_TIMEOUT_S", grens_s)
    monkeypatch.setattr(run_module, "RUN_SLOW_S", 10)
    events: list[dict] = []
    tijden: list[float] = []

    async def emit(event):
        events.append(event)
        tijden.append(time.monotonic())

    async def main():
        start = time.monotonic()
        await run_module.run([{"role": "user", "content": "Hoeveel opleidingen?"}], {}, emit, asyncio.Event())
        return start

    start = asyncio.run(main())
    return events, tijden[-1] - start


def test_een_controle_langer_dan_de_tijdsgrens_eindigt_de_beurt_met_message_end(monkeypatch):
    """#1423-5: met een verlaagde RUN_TIMEOUT_S eindigt de beurt na de grens met message_end, niet na de controle en
    niet met een verbroken verbinding; het antwoord zegt dat het niet gecontroleerd is."""
    events, duur = _beurt_met_trage_controle(monkeypatch, controle_s=2, grens_s=0.3)

    einde = events[-1]
    assert einde["type"] == "message_end"
    assert duur < 1.5, f"de beurt wachtte op de controle: {duur:.2f} s"
    assert "niet gecontroleerd" in json.dumps(einde, ensure_ascii=False).lower()


def test_het_schrappen_draait_in_een_thread_binnen_de_tijdsgrens(monkeypatch):
    """#1423-4 en -5: `zonder_ongedekte_zinnen` (de getalcontrole per zin en de controle op de rest) houdt de event
    loop niet stil, en na de tijdsgrens blijft het antwoord zoals het was, met een melding."""
    import importlib

    from agent.probleem import Probleem, hard

    run_module = importlib.import_module("agent.run")
    [ongedekt] = hard([Probleem("12 staat niet in de opgehaalde data.")])
    ongedekt.getal = "12"
    result = loop_module.LoopResult(text="Het zijn er 12. De rest klopt wel.", problems=[ongedekt])

    def getalcontrole(zin, tool_results):
        return [ongedekt] if "12" in zin else []

    def trage_controle(text, tool_results):
        time.sleep(1)
        return []

    async def main(rest_s: float):
        taak = asyncio.ensure_future(run_module._geschrapt_op_tijd(result, trage_controle, getalcontrole, rest_s))
        stilstand = await _grootste_stilstand(taak)
        return await taak, stilstand

    geschrapt, stilstand = asyncio.run(main(5))
    assert geschrapt.text == "De rest klopt wel."
    assert stilstand < 0.25, f"de event loop stond {stilstand:.2f} s stil"

    start = time.monotonic()
    te_laat, _ = asyncio.run(main(0.2))
    assert te_laat.text == result.text  # niet geschrapt: met het harde probleem houdt de app het antwoord in
    assert ongedekt in te_laat.problems
    assert any(getattr(p, "niet_gecontroleerd", False) for p in te_laat.problems)
    assert time.monotonic() - start < 2
