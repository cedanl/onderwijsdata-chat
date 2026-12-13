"""Welke velden het message_end-event heeft, per soort antwoord: een karakteriseringstest voor `agent/run.py`.

De soort antwoord (gewoon data-antwoord, vaste weigering, scope-uitleg, ingehouden, leeg, ...) beslist welke velden
onder het antwoord komen: geen bronnen onder een vast of ingehouden antwoord, geen "Antwoord van <model>" (`vast`) onder
een tekst uit code, geen controlemeldingen onder een vast antwoord. Deze test legt dat vast zoals het is, zodat een
herschikking van `run()` het niet ongemerkt verandert.

De extra's onder een antwoord (bronnen, links, citaties, actualiteit, hoofdgetal, vaste maat, vervolgvragen) komen hier
uit stubs die altijd iets geven: zo zegt de tabel alleen wat de soort antwoord toelaat, niet wat een bron toevallig
oplevert. De paden naar de soort (weigering, terugreken-weigering, harde controle, lege respons, ...) zijn echt.
"""

import asyncio
import importlib
import json

import pandas as pd
import pytest

from agent import controlestappen, gespreksafbakening, vervolgvragen
from agent.budget import DEELANTWOORD
from agent.loop import LoopResult
from agent.probleem import INGEHOUDEN, Probleem, hard, niet_gecontroleerd
from agent.stream import StreamResult
from agent.vaste_antwoorden import (
    HO_UITVAL_ANTWOORD,
    PERSOON_ANTWOORD,
    SCOPE_UITLEG,
    SENTINEL_ANTWOORD,
    TERUGREKEN_ANTWOORD,
    VO_ANTWOORD,
    WEIGER_ANTWOORD,
)
from tools import store
from tools.store import KeyMeta

run_module = importlib.import_module("agent.run")  # `agent.run` is ook een functie in agent/__init__.py
loop_module = importlib.import_module("agent.loop")

VELDEN = (
    "bronnen",
    "bronlinks",
    "citaties",
    "controles",
    "actualiteit",
    "controle",
    "hoofdgetal",
    "vaste_maat",
    "vast",
    "partial",
    "truncated",
    "vervolgvragen",
)

_VRAAG = "Hoeveel eerstejaars had het hbo in 2024?"
_LAAD = {"id": "l", "name": "get_duo_data", "arguments": '{"dataset_id": "p02ho1ejrs"}'}
_KEY = "duo:p02ho1ejrs:0"
_BRON = "DUO · Eerstejaars ho"
_VERVOLGBRON = "DUO · eerder geladen"

TERUGREKEN_WEIGERING = (
    "Dat reken ik niet uit. Een cel die CBS als punt publiceert, is bewust onderdrukt: ik reken die niet terug uit "
    "het totaal en de zichtbare delen."
)
PERSOON_WEIGERING = (
    "Hier kan ik geen antwoord op geven: gegevens per student kan ik niet opzoeken. De bronnen zijn geaggregeerd."
)
HO_UITVAL_MET_PERCENTAGE = "Volgens de Factsheet Studiesucces van de Vereniging Hogescholen valt 19,7% uit na jaar 1."
_EERDER = [
    {"role": "user", "content": "Hoeveel eerstejaars had het hbo in 2023?"},
    {"role": "assistant", "content": "Het hbo had in 2023 veel eerstejaars."},
]


def _zacht() -> list[str]:
    """Een zacht probleem: geen herkansing, wel een melding onder een antwoord dat op de modeltekst rust."""
    problemen: list[str] = [niet_gecontroleerd("abc123")]
    return problemen


def _hard() -> list[Probleem]:
    return hard([Probleem("12.345 staat niet in de data.")])


def _met_data(tekst: str, **opties) -> list[StreamResult]:
    """Het model laadt data en antwoordt daarna met `tekst`, zonder tool."""
    return [StreamResult(text="", tool_calls=[_LAAD]), StreamResult(text=tekst, tool_calls=[], **opties)]


def _zonder_tools(tekst: str) -> list[StreamResult]:
    # Drie keer: een herkansing na een probleem krijgt hetzelfde antwoord.
    return [StreamResult(text=tekst, tool_calls=[])] * 3


def _beurt(monkeypatch, rondes, *, vraag=_VRAAG, eerder=(), problemen=None, vooraf=None, max_iteraties=None):
    """Eén beurt van `run()` met een nagebootst model; de extra's onder het antwoord geven altijd iets."""
    store.put(_KEY, pd.DataFrame({"AANTAL": [1]}), KeyMeta(bron="duo", dataset="p02ho1ejrs"))
    rondes = list(rondes)

    async def fake_completion(*a, **k):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return rondes.pop(0)

    async def fake_execute(call, emit, recept_van=None):
        return json.dumps({"data_key": _KEY}), None

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute)
    monkeypatch.setattr(run_module, "vaste_vragen", lambda vraag, settings, **_: [])
    monkeypatch.setattr(run_module, "vo_schoolvraag", lambda vraag: VO_ANTWOORD if vooraf == "vo" else None)
    monkeypatch.setattr(run_module, "po_vraag", lambda vraag, vorige="": SCOPE_UITLEG if vooraf == "po" else None)
    lijst = _zacht() if problemen is None else problemen
    monkeypatch.setattr(run_module, "antwoordcontrole", lambda *a: lambda text, results: list(lijst))
    monkeypatch.setattr(run_module, "_veilige_bronnen", lambda steps: [_BRON] if steps else [])
    monkeypatch.setattr(run_module, "_veilige_bronlinks", lambda steps: {_BRON: "https://example.org/duo"})
    monkeypatch.setattr(
        run_module, "_veilige_vervolgbronnen", lambda tekst, session: ([_VERVOLGBRON], {_VERVOLGBRON: "https://x"})
    )
    monkeypatch.setattr(run_module, "_veilige_citaties", lambda text, steps: [{"getal": "1"}])
    monkeypatch.setattr(run_module, "_veilige_actualiteit", lambda steps: ["Let op: voorlopig cijfer."])
    monkeypatch.setattr(run_module, "_veilige_vaste_maat", lambda steps: {"maat": "eerstejaars"})
    monkeypatch.setattr(run_module, "_veilig_hoofdgetal", lambda session, result, controles: {"id": _KEY, "waarde": 1})

    async def geen_controlestappen(*a, **k):
        return controlestappen.Controles()

    monkeypatch.setattr(run_module, "_veilige_controles", geen_controlestappen)
    monkeypatch.setattr(vervolgvragen, "kies", lambda *a, **k: ["Hoe verdelen eerstejaars zich over de provincies?"])
    monkeypatch.setattr(gespreksafbakening, "uit_beurt", lambda *a, **k: None)
    if max_iteraties is not None:
        monkeypatch.setattr(run_module, "MAX_TOOL_ITERATIONS", max_iteraties)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    messages = [*eerder, {"role": "user", "content": vraag}]
    tekst = asyncio.run(run_module.run(messages, {}, emit, asyncio.Event(), model="openai/gpt-4o"))
    return tekst, [e for e in events if e["type"] == "message_end"][-1]


def _velden(einde: dict) -> set[str]:
    """De velden die er zijn; `bronnen` staat er altijd, dus telt alleen een lijst met bronnen."""
    assert "bronnen" in einde
    return {veld for veld in VELDEN if (einde["bronnen"] if veld == "bronnen" else veld in einde)}


_DATA = {"bronnen", "bronlinks", "citaties", "controles", "actualiteit", "hoofdgetal", "vervolgvragen"}

# Per rij: de rondes van het model, de opties voor _beurt, de tekst die de gebruiker krijgt (None: de modeltekst met de
# regels uit code) en de velden van message_end. Elke beurt heeft een zacht probleem, behalve de harde controle.
_RIJEN = [
    pytest.param(
        _met_data("Het hbo had veel eerstejaars."),
        {},
        None,
        _DATA | {"controle", "vaste_maat"},
        id="gewoon-data-antwoord",
    ),
    pytest.param(
        _zonder_tools("Deze vraag valt buiten mijn bereik."),
        {},
        WEIGER_ANTWOORD,
        {"citaties", "vast"},
        id="weigering",
    ),
    pytest.param(
        [],
        {"vooraf": "po", "vraag": "Hoeveel leerlingen telt de basisschool?"},
        SCOPE_UITLEG,
        {"vast"},
        id="scope-uitleg",
    ),
    pytest.param(
        _zonder_tools(TERUGREKEN_WEIGERING),
        {},
        TERUGREKEN_ANTWOORD,
        {"citaties", "vast"},
        id="terugreken-weigering",
    ),
    pytest.param(
        _zonder_tools(PERSOON_WEIGERING),
        {},
        PERSOON_ANTWOORD,
        {"citaties", "vast"},
        id="persoon",
    ),
    pytest.param([], {"vraag": "Wat betekent -1 in de DUO-data?"}, SENTINEL_ANTWOORD, {"vast"}, id="sentinel"),
    pytest.param(
        [],
        {"vooraf": "vo", "vraag": "Hoeveel leerlingen heeft het Stedelijk Gymnasium?"},
        VO_ANTWOORD,
        {"vast"},
        id="vo-school",
    ),
    pytest.param(
        _met_data("", finish_reason="content_filter"),
        {},
        run_module.GEWEIGERD_ANTWOORD,
        {"citaties", "controle", "vast"},
        id="geweigerd-door-de-provider",
    ),
    pytest.param(_met_data(""), {}, run_module.LEEG_ANTWOORD, {"citaties", "controle"}, id="leeg"),
    pytest.param(
        [*_met_data("Het hbo had 12.345 eerstejaars."), StreamResult(text="Nog steeds 12.345.", tool_calls=[])],
        {"problemen": _hard()},
        INGEHOUDEN,
        {"citaties", "controle"},
        id="ingehouden-door-een-harde-controle",
    ),
    pytest.param(
        _met_data("Het hbo had veel eerstejaars."),
        {"max_iteraties": 1},
        DEELANTWOORD,
        _DATA - {"vervolgvragen"} | {"controle", "vaste_maat", "partial"},
        id="deelantwoord",
    ),
    pytest.param(
        _met_data("Het hbo had", finish_reason="length"),
        {},
        None,
        _DATA - {"vervolgvragen"} | {"controle", "vaste_maat", "truncated"},
        id="afgekapt",
    ),
    # Het vaste ho-uitvalantwoord staat in geen van de lijsten met vaste antwoorden: het telt als gewoon antwoord.
    pytest.param(
        _zonder_tools(HO_UITVAL_MET_PERCENTAGE),
        {},
        HO_UITVAL_ANTWOORD,
        _DATA | {"controle", "vaste_maat"},
        id="ho-uitval-telt-als-gewoon-antwoord",
    ),
    # Code beslist op tekstgelijkheid: een modelantwoord dat precies een vaste zin is, telt als die zin (`vast`).
    pytest.param(
        _zonder_tools(VO_ANTWOORD),
        {"eerder": _EERDER},
        VO_ANTWOORD,
        _DATA | {"controle", "vast"},
        id="modeltekst-gelijk-aan-een-vaste-zin",
    ),
]


@pytest.mark.parametrize(("rondes", "opties", "tekst", "velden"), _RIJEN)
def test_de_velden_van_message_end_per_soort_antwoord(monkeypatch, rondes, opties, tekst, velden):
    uit, einde = _beurt(monkeypatch, rondes, **opties)

    if tekst == DEELANTWOORD:
        assert uit.startswith(f"{DEELANTWOORD}\n\n")
    elif tekst is not None:
        assert uit == tekst
    assert einde["content"] == uit
    assert _velden(einde) == velden


# --- _slotbericht met alleen een tekst: de soort volgt uit de vaste tekst waar hij gelijk aan is ---

_ZONDER_BRONNEN = {"citaties", "vervolgvragen"}


@pytest.mark.parametrize(
    ("tekst", "velden"),
    [
        pytest.param("Het hbo had veel eerstejaars.", _DATA | {"controle", "vaste_maat"}, id="gewoon"),
        pytest.param(WEIGER_ANTWOORD, _ZONDER_BRONNEN | {"vast"}, id="weigering"),
        pytest.param(SCOPE_UITLEG, _ZONDER_BRONNEN | {"vast"}, id="scope-uitleg"),
        pytest.param(TERUGREKEN_ANTWOORD, _ZONDER_BRONNEN | {"vast"}, id="terugreken-weigering"),
        pytest.param(PERSOON_ANTWOORD, _ZONDER_BRONNEN | {"vast"}, id="persoon"),
        pytest.param(SENTINEL_ANTWOORD, _DATA | {"controle", "vast"}, id="sentinel"),
        pytest.param(VO_ANTWOORD, _DATA | {"controle", "vast"}, id="vo-school"),
        pytest.param(run_module.GEWEIGERD_ANTWOORD, _ZONDER_BRONNEN | {"controle", "vast"}, id="geweigerd"),
        pytest.param(run_module.LEEG_ANTWOORD, _ZONDER_BRONNEN | {"controle"}, id="leeg"),
        pytest.param(INGEHOUDEN, _ZONDER_BRONNEN | {"controle"}, id="ingehouden"),
        pytest.param(HO_UITVAL_ANTWOORD, _DATA | {"controle", "vaste_maat"}, id="ho-uitval"),
    ],
)
def test_slotbericht_met_een_kale_tekst(monkeypatch, tekst, velden):
    """Zoals de bestaande aanroepen van `_slotbericht` met alleen een tekst: met bronnen, links, een zacht probleem en
    alle extra's. Wat de soort niet toelaat, valt weg; `partial` en `truncated` volgen de beurt, niet de tekst."""
    monkeypatch.setattr(run_module, "_veilige_citaties", lambda text, steps: [{"getal": "1"}])
    monkeypatch.setattr(run_module, "_veilige_actualiteit", lambda steps: ["Let op: voorlopig cijfer."])
    monkeypatch.setattr(run_module, "_veilige_vaste_maat", lambda steps: {"maat": "eerstejaars"})
    result = LoopResult(text=tekst, steps=[("get_duo_data", json.dumps({"data_key": _KEY}))], problems=_zacht())

    einde = run_module._slotbericht(
        tekst,
        result,
        [],
        False,
        [_BRON],
        bronlinks={_BRON: "https://example.org/duo"},
        vervolgvragen=["Hoe verdelen eerstejaars zich over de provincies?"],
        controleverslag=run_module.Controleverslag(),
        hoofdgetal={"id": _KEY, "waarde": 1},
    )
    assert _velden(einde) == velden

    deel = run_module._slotbericht(tekst, LoopResult(text=tekst, wrapped_up=True), [], True, [_BRON])
    assert {"partial", "truncated"} <= _velden(deel)
