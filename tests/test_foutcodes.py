"""Gesloten foutcodes en een tool die op slot gaat na twee keer dezelfde fout (#331).

UX-audit P1-1: gpt-oss kreeg vier keer dezelfde CBS-fout, probeerde `cbs_85353NED`
als data_key en liep na 22 toolaanroepen vast. Elke ruwe providertekst was een
nieuwe prompt; niets stopte een tool die steeds hetzelfde misging.
"""

import asyncio
import json
from unittest.mock import patch

import httpx
import pandas as pd
import pytest

from agent import loop as loop_module
from agent.stream import StreamResult
from tools import dispatch, fouten, store
from tools.cbs import get_cbs_data, get_cbs_dimension
from tools.duo import get_duo_data
from tools.kpi import compute_kpi
from tools.query import query_data
from tools.rio import get_rio_data
from tools.store import KeyMeta

_GEHEIM = "upstream says: secret-host.internal:8443 stacktrace"


def _http(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "https://bron.example/x")
    return httpx.HTTPStatusError(_GEHEIM, request=request, response=httpx.Response(status, request=request))


# ── Foutcodes ────────────────────────────────────────────────────────────────


def test_code_leest_de_melding_en_de_kpi_fout():
    assert fouten.code(fouten.melding(fouten.Fout.BRON_WEIGERT, "x")) == "bron_weigert"
    assert fouten.code(json.dumps({"fout": fouten.melding(fouten.Fout.ONBEKENDE_DATA_KEY, "x")})) == (
        "onbekende_data_key"
    )
    assert fouten.code('{"rijen": []}') is None
    assert fouten.code("Geen rijen gevonden") is None


@pytest.mark.parametrize(
    ("fout", "code"),
    [
        (_http(400), "bron_weigert"),
        (_http(503), "bron_onbereikbaar"),
        (httpx.ConnectTimeout(_GEHEIM), "bron_onbereikbaar"),
    ],
)
def test_cbs_geeft_een_code_en_geen_ruwe_providertekst(fout, code):
    with patch("tools.cbs.data", side_effect=fout):
        result = get_cbs_data("85423NED")
    assert fouten.code(result) == code
    assert "secret-host" not in result


_VERZOEK = httpx.Request("GET", "https://bron.example/x")


@pytest.mark.parametrize(
    ("fout", "code", "omschrijving"),
    [
        (
            httpx.ConnectError(_GEHEIM, request=_VERZOEK),
            "bron_onbereikbaar",
            "DUO is nu niet bereikbaar (verbinding mislukt).",
        ),
        (httpx.ReadTimeout(_GEHEIM, request=_VERZOEK), "bron_onbereikbaar", "DUO is nu niet bereikbaar (time-out)."),
        # Een ConnectTimeout is een TimeoutException, geen ConnectError: de volgorde van de tabel telt.
        (httpx.ConnectTimeout(_GEHEIM, request=_VERZOEK), "bron_onbereikbaar", "DUO is nu niet bereikbaar (time-out)."),
        (httpx.PoolTimeout(_GEHEIM, request=_VERZOEK), "bron_onbereikbaar", "DUO is nu niet bereikbaar (time-out)."),
        (_http(429), "bron_weigert", "DUO weigerde de aanvraag: te veel verzoeken (HTTP 429)."),
        (_http(404), "bron_weigert", "DUO weigerde de aanvraag (HTTP 404)."),
        (_http(503), "bron_onbereikbaar", "DUO gaf een serverfout (HTTP 503)."),
        (
            httpx.RemoteProtocolError(_GEHEIM, request=_VERZOEK),
            "bron_onbereikbaar",
            "DUO is nu niet bereikbaar (onbekende fout).",
        ),
        (RuntimeError(_GEHEIM), "bron_fout", "Laden uit DUO mislukte (onbekende fout)."),
    ],
    ids=["connect", "read-timeout", "connect-timeout", "pool-timeout", "429", "404", "503", "protocol", "runtime"],
)
def test_bronfout_noemt_een_omschrijving_en_geen_klassenaam(fout, code, omschrijving, caplog):
    """#1053: de tekst bereikt de gebruiker (report_error); de klassenaam staat alleen in het DEBUG-log."""
    with caplog.at_level("DEBUG", logger="tools.fouten"):
        tekst = fouten.bronfout("DUO", fout)

    assert fouten.code(tekst) == code
    # Bij uitval volgt de vaste zin dat andere argumenten nu niet helpen (#1421).
    staart = fouten.NIET_BEREIKBAAR if code == fouten.Fout.BRON_ONBEREIKBAAR else ""
    assert tekst == fouten.melding(fouten.Fout(code), omschrijving + staart)
    assert type(fout).__name__ not in tekst and "Error" not in tekst and "Timeout" not in tekst
    assert "secret-host" not in tekst
    assert any(r.levelname == "DEBUG" and type(fout).__name__ in r.getMessage() for r in caplog.records)


def test_cbs_dimensie_geeft_een_code_en_geen_ruwe_providertekst():
    with patch("tools.cbs.get", side_effect=_http(404)), patch("tools.cbs.definitions", return_value={}):
        result = get_cbs_dimension("85423NED", "Status")
    assert fouten.code(result) == "bron_weigert"
    assert "secret-host" not in result


def test_rio_geeft_een_code_en_geen_ruwe_providertekst(zonder_scopegrens):
    with patch("tools.rio.fetch", side_effect=httpx.ReadTimeout(_GEHEIM)):
        result = get_rio_data("erkenningen")
    assert fouten.code(result) == "bron_onbereikbaar"
    assert "secret-host" not in result


def test_duo_geeft_een_code_en_geen_ruwe_providertekst():
    with (
        patch("tools.duo._duo.load", side_effect=RuntimeError(_GEHEIM)),
        patch("tools.duo._resource_index", return_value=0),
    ):
        result = get_duo_data("p01hoinges")
    assert fouten.code(result) == "bron_fout"
    assert "secret-host" not in result


def test_exception_in_een_tool_geeft_een_code_zonder_ruwe_tekst():
    with patch.dict("tools._HANDLERS", {"query_data": lambda **_: (_ for _ in ()).throw(KeyError(_GEHEIM))}):
        result, _ = dispatch("query_data", {})
    assert fouten.code(result) == "toolfout"
    assert "secret-host" not in result


def test_onbekende_data_key_heeft_een_code():
    assert fouten.code(query_data("cbs:bestaat_niet")) == "onbekende_data_key"
    assert fouten.code(compute_kpi("cbs:bestaat_niet", "N", "last")) == "onbekende_data_key"


# ── data_key-varianten bij de ingang ─────────────────────────────────────────


@pytest.mark.parametrize("variant", ["cbs_85353NED", "cbs/85353NED", "CBS:85353ned", "cbs:85353NED"])
def test_data_key_variant_wordt_de_canonieke_key(variant):
    store.put("cbs:85353NED", pd.DataFrame({"N": [1, 2]}), KeyMeta(bron="cbs", dataset="85353NED"))
    result, _ = dispatch("query_data", {"data_key": variant})
    assert json.loads(result)["data_key"] == "cbs:85353NED"


def test_onbekende_variant_blijft_onbekend():
    result, _ = dispatch("query_data", {"data_key": "cbs_99999NED"})
    assert fouten.code(result) == "onbekende_data_key"


# ── Op slot in de toolloop ───────────────────────────────────────────────────


def _call(name: str, arguments: str, call_id: str) -> dict:
    return {"id": call_id, "name": name, "arguments": arguments}


def _loop(monkeypatch, steps: list[StreamResult], results: dict[str, str]):
    executed: list[str] = []

    async def fake_completion(*args, **kwargs):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return steps.pop(0)

    async def fake_execute(call, emit, recept_van=None):
        executed.append(call.arguments)
        return results[call.name], None

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute)
    messages = [{"role": "user", "content": "vraag"}]

    async def emit(event):
        pass

    asyncio.run(
        loop_module.tool_loop(
            messages, model="openai/gpt-4o", tools=[], emit=emit, max_iterations=6, max_result_chars=2000
        )
    )
    return executed, [m["content"] for m in messages if m["role"] == "tool"]


def _cbs_stappen(n: int) -> list[StreamResult]:
    return [
        *(
            StreamResult(text="", tool_calls=[_call("get_cbs_data", json.dumps({"filters": {"i": i}}), f"t{i}")])
            for i in range(n)
        ),
        StreamResult(text="Klaar.", tool_calls=[]),
    ]


def test_tweede_keer_dezelfde_fout_zet_de_tool_op_slot(monkeypatch):
    fout = fouten.melding(fouten.Fout.BRON_WEIGERT, "CBS weigerde de aanvraag (HTTP 400).")
    executed, antwoorden = _loop(monkeypatch, _cbs_stappen(3), {"get_cbs_data": fout})

    assert len(executed) == 2
    assert "OP SLOT" in antwoorden[2] and "bron_weigert" in antwoorden[2]
    assert "get_cbs_dimension" in antwoorden[2]


def test_eenmaal_dezelfde_fout_is_nog_geen_slot(monkeypatch):
    fout = fouten.melding(fouten.Fout.BRON_WEIGERT, "CBS weigerde de aanvraag (HTTP 400).")
    executed, _ = _loop(monkeypatch, _cbs_stappen(1), {"get_cbs_data": fout})
    assert len(executed) == 1


def test_resultaat_zonder_code_zet_niets_op_slot(monkeypatch):
    executed, antwoorden = _loop(monkeypatch, _cbs_stappen(3), {"get_cbs_data": '{"data_key": "cbs:x"}'})
    assert len(executed) == 3
    assert not any("OP SLOT" in a for a in antwoorden)


def test_slot_geldt_alleen_voor_die_tool(monkeypatch):
    fout = fouten.melding(fouten.Fout.BRON_WEIGERT, "CBS weigerde de aanvraag (HTTP 400).")
    steps = [
        *_cbs_stappen(2)[:-1],
        StreamResult(text="", tool_calls=[_call("search_catalog", '{"q": "x"}', "s1")]),
        StreamResult(text="Klaar.", tool_calls=[]),
    ]
    executed, antwoorden = _loop(monkeypatch, steps, {"get_cbs_data": fout, "search_catalog": "[]"})
    assert executed[-1] == '{"q": "x"}'
    assert antwoorden[-1] == "[]"


# ── Onbekende key: de hint noemt alleen de keys van dit gesprek ──────────────────


def _zet(key: str) -> None:
    store.put(key, pd.DataFrame({"N": [1]}), KeyMeta(bron="duo", dataset=key, volledig=True))


def test_onbekende_key_noemt_alleen_de_keys_van_het_eigen_gesprek():
    """De store is gedeeld over sessies; een foutmelding mag niet verraden wat een ander laadde (#13)."""
    _zet("duo:eigen:0")
    _zet("duo:van-een-ander:0")
    gesprek = {"data_keys": ["duo:eigen:0", "duo:weg:0"]}
    with store.gesprek(lambda: gesprek["data_keys"]):
        melding = fouten.onbekende_key("duo:x:0")

    assert "duo:eigen:0" in melding
    assert "van-een-ander" not in melding
    assert "duo:weg:0" not in melding  # niet meer in de store: geen key om te gebruiken


def test_onbekende_key_buiten_een_gesprek_noemt_geen_keys():
    _zet("duo:van-een-ander:0")
    melding = fouten.onbekende_key("duo:x:0")
    assert fouten.code(melding) == "onbekende_data_key"
    assert "van-een-ander" not in melding and "Beschikbare" not in melding


def test_het_gesprek_volgt_de_lijst_van_de_sessie_live():
    """De sessie vervangt haar lijst bij het openen van een ander gesprek; de context leest steeds de actuele."""
    _zet("duo:a:0")
    _zet("duo:b:0")
    sessie = {"data_keys": ["duo:a:0"]}
    with store.gesprek(lambda: sessie.get("data_keys", [])):
        sessie["data_keys"] = ["duo:b:0"]
        assert store.eigen_keys() == ["duo:b:0"]
    assert store.eigen_keys() == []


def test_de_foutstatussen_van_de_zoekenvelop_hebben_een_foutcode():
    """search_catalog (#358): tool_error en source_unavailable zijn fouten, no_match is een gewone uitkomst."""
    assert fouten.code('{"status":"tool_error","melding":"x"}') == fouten.Fout.TOOLFOUT
    assert fouten.code('{"status":"source_unavailable"}') == fouten.Fout.BRON_ONBEREIKBAAR
    assert fouten.code('{"status":"no_match","kandidaten":[]}') is None
    assert fouten.code('{"status":"candidates","kandidaten":[]}') is None


# ── Een onbereikbare bron krijgt geen herstelhint (#1421) ─────────────────────
# Bij uitval helpen andere argumenten, bestanden of dimensies niet: de melding zegt dat en stuurt het model niet verder.

_UITVAL = (httpx.ConnectError(_GEHEIM, request=_VERZOEK), httpx.ReadTimeout(_GEHEIM, request=_VERZOEK))
_UITVAL_IDS = ["connect", "read-timeout"]


def _cbs(fout) -> str:
    with patch("tools.cbs.data", side_effect=fout):
        return get_cbs_data("85423NED")


def _duo(fout) -> str:
    with (
        patch("tools.duo.duo_laden.laad", side_effect=fout),
        patch("tools.duo._resource_index", return_value=0),
        patch("tools.duo.tabelbestanden", return_value=[(0, "a.csv"), (1, "b.csv")]),
    ):
        return get_duo_data("p01hoinges")


def _rio(fout) -> str:
    with patch("tools.rio.fetch", side_effect=fout):
        return get_rio_data("erkenningen")


# Per bron de tool en een stuk van zijn herstelhint (de hint die bij een weigering wel hoort).
_BRONNEN = {
    "cbs": (_cbs, "get_cbs_dimension"),
    "duo": (_duo, "Andere bestanden"),
    "rio": (_rio, "Resource 'erkenningen'"),
}


@pytest.mark.parametrize("bron", list(_BRONNEN))
@pytest.mark.parametrize("fout", _UITVAL, ids=_UITVAL_IDS)
def test_een_onbereikbare_bron_noemt_geen_andere_argumenten(bron, fout, zonder_scopegrens):
    tool, hint = _BRONNEN[bron]
    result = tool(fout)
    assert fouten.code(result) == "bron_onbereikbaar"
    assert result.endswith(fouten.NIET_BEREIKBAAR), result
    assert hint not in result


@pytest.mark.parametrize("bron", list(_BRONNEN))
def test_een_weigering_houdt_haar_herstelhint(bron, zonder_scopegrens):
    tool, hint = _BRONNEN[bron]
    result = tool(_http(400))
    assert fouten.code(result) == "bron_weigert"
    assert hint in result
    assert fouten.NIET_BEREIKBAAR not in result


@pytest.mark.parametrize(
    ("fout", "met_uitleg"),
    [(_http(400), True), (_http(429), True), (ValueError("x"), True), (_http(503), False), (*_UITVAL[:1], False)],
    ids=["400", "429", "valueerror", "503", "connect"],
)
def test_bronfout_voegt_de_uitleg_alleen_bij_een_weigering_toe(fout, met_uitleg):
    tekst = fouten.bronfout("CBS", fout, " Kies iets anders.")
    assert ("Kies iets anders." in tekst) is met_uitleg
    assert (fouten.NIET_BEREIKBAAR in tekst) is not met_uitleg


@pytest.mark.parametrize("fout", [*_UITVAL, _http(503)], ids=[*_UITVAL_IDS, "503"])
def test_cbs_dimensie_zegt_bij_uitval_niet_niet_gevonden(fout):
    with patch("tools.cbs.get", side_effect=fout), patch("tools.cbs.definitions", return_value={}):
        result = get_cbs_dimension("85423NED", "Status")
    assert fouten.code(result) == "bron_onbereikbaar"
    assert "niet gevonden" not in result and "Beschikbare dimensies" not in result
    assert result.endswith(fouten.NIET_BEREIKBAAR)


def test_cbs_dimensie_noemt_bij_een_weigering_de_dimensies():
    with patch("tools.cbs.get", side_effect=_http(404)), patch("tools.cbs.definitions", return_value={}):
        result = get_cbs_dimension("85423NED", "Status")
    assert "niet gevonden" in result and "Beschikbare dimensies" in result


@pytest.mark.parametrize("naam", ["get_cbs_data", "get_duo_data"])
def test_op_slot_noemt_bij_uitval_geen_andere_tool(naam):
    melding = fouten.op_slot(naam, fouten.Fout.BRON_ONBEREIKBAAR)
    assert "OP SLOT" in melding and "niet beschikbaar" in melding
    assert "search_catalog" not in melding and "dataset_details" not in melding and "get_cbs_dimension" not in melding


@pytest.mark.parametrize("naam", ["get_cbs_data", "get_duo_data"])
@pytest.mark.parametrize("foutcode", [fouten.Fout.BRON_WEIGERT, fouten.Fout.BRON_FOUT, fouten.Fout.TOOLFOUT])
def test_op_slot_houdt_het_alternatief_bij_andere_fouten(naam, foutcode):
    assert "search_catalog" in fouten.op_slot(naam, foutcode)
