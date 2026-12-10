"""De ollama-patch in agent/run.py zet tool_calls uit de history in het uitvoerbericht (#1567)."""

from agent.run import _ollama_patched_transform


def _orig_transform(self, model, messages, optional_params, litellm_params, headers):
    # Zoals LiteLLM: de tool_calls van een history-bericht komen niet in het Ollama-bericht.
    return {"model": model, "messages": [{"role": m.get("role", "?")} if isinstance(m, dict) else {} for m in messages]}


def _tool_call(arguments):
    return {"id": "c1", "type": "function", "function": {"name": "get_cbs", "arguments": arguments}}


def _transform(messages):
    patched = _ollama_patched_transform(_orig_transform)
    return patched(None, "ollama_chat/test", messages, {}, {}, {})


def test_arguments_als_json_string_dict_en_ongeldige_json_worden_geparst():
    messages = [
        {"role": "user", "content": "vraag"},
        {
            "role": "assistant",
            "tool_calls": [_tool_call('{"jaar": 2024}'), _tool_call({"jaar": 2023}), _tool_call("{geen json")],
        },
    ]
    result = _transform(messages)
    assert "tool_calls" not in result["messages"][0]
    assert result["messages"][1]["tool_calls"] == [
        {"function": {"name": "get_cbs", "arguments": {"jaar": 2024}}},
        {"function": {"name": "get_cbs", "arguments": {"jaar": 2023}}},
        {"function": {"name": "get_cbs", "arguments": {}}},
    ]


def test_niet_dict_berichten_worden_overgeslagen():
    messages = ["geen dict", {"role": "assistant", "tool_calls": [_tool_call("{}")]}]
    result = _transform(messages)
    assert result["messages"][0] == {}
    assert result["messages"][1]["tool_calls"] == [{"function": {"name": "get_cbs", "arguments": {}}}]


def test_bestaande_tool_calls_in_de_uitvoer_blijven_staan():
    def orig(self, model, messages, optional_params, litellm_params, headers):
        return {"messages": [{"role": "assistant", "tool_calls": ["al gezet"]}]}

    patched = _ollama_patched_transform(orig)
    result = patched(None, "ollama_chat/test", [{"role": "assistant", "tool_calls": [_tool_call("{}")]}], {}, {}, {})
    assert result["messages"][0]["tool_calls"] == ["al gezet"]


def test_uitvoer_zonder_berichtenlijst_blijft_ongewijzigd():
    def orig(self, model, messages, optional_params, litellm_params, headers):
        return {"messages": "geen lijst"}

    patched = _ollama_patched_transform(orig)
    result = patched(None, "ollama_chat/test", [{"role": "assistant", "tool_calls": [_tool_call("{}")]}], {}, {}, {})
    assert result == {"messages": "geen lijst"}
