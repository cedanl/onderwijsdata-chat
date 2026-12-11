"""De afbakening van het gesprek: waarop het laatste antwoord met data rustte (#1351, #1353).

Na het antwoord over eerstejaars hbo in de techniek (gesprek cb3040f1) klikte de gebruiker "In welke provincie liggen
de vestigingen met de meeste eerstejaars ingeschrevenen?". Die vraag kreeg een nieuw formulier dat het onderwijs opnieuw
vroeg, met bij "Mbo" alleen een instroom uit het vmbo. Nu legt code na elk antwoord met data de afbakening vast en vraagt
het formulier van de volgende vraag die niet opnieuw.
"""

import asyncio
import importlib
import json

import pandas as pd
import pytest

from agent import gespreksafbakening, vervolgvragen
from agent.gespreksafbakening import Gespreksafbakening, uit_beurt
from agent.stream import StreamResult
from agent.telprofielen.instroom import DUO_ERSTEJAARS
from agent.uitgangspunt import KOP, VESTIGING
from routes import chat
from tools import cbs, instelling, store
from tools.store import KeyMeta

run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")
scopevraag = importlib.import_module("agent.scopevraag")

_REGISTER = [
    {"naam": "Hogeschool Utrecht", "type": "hbo", "aliassen": ["HU"], "instellingscodes": ["25DW"]},
    {"naam": "Technische Universiteit Delft", "type": "wo", "aliassen": ["TU Delft"], "instellingscodes": ["21PF"]},
    {"naam": "ROC van Amsterdam", "type": "mbo", "aliassen": [], "instellingscodes": ["25LZ"]},
]


@pytest.fixture(autouse=True)
def register(monkeypatch):
    monkeypatch.setattr(scopevraag, "get_all", lambda: _REGISTER)
    monkeypatch.setattr(instelling, "get_all", lambda: _REGISTER)
    yield
    cbs.clear_dimensions()


# --- wat een beurt vastlegt ---

_JAREN = (2019, 2020, 2021, 2022, 2023, 2024)
_CBS_KEY = "cbs:85900NED:t"


def _cbs_selectie(**vast: tuple[str, str]) -> str:
    """Een CBS-selectie met elke dimensie op één waarde over zes schooljaren, zoals get_cbs_data haar laadt."""
    df = pd.DataFrame(
        {
            **{dim: [code] * len(_JAREN) for dim, (code, _) in vast.items()},
            **{f"{dim}_label": [label] * len(_JAREN) for dim, (_, label) in vast.items()},
            "Perioden": [f"{j}SJ00" for j in _JAREN],
            "Eerstejaars_1": [9000 - 100 * i for i in range(len(_JAREN))],
        }
    )
    cbs.register_dimensions("85900NED", [*vast, "Perioden"])
    meta = KeyMeta(bron="cbs", dataset="85900NED", schooljaren=_JAREN, kolomtitels={"Eerstejaars_1": "Eerstejaars"})
    store.put(_CBS_KEY, df, meta)
    return _CBS_KEY


def _stap(key: str, tool: str = "get_cbs_data") -> tuple[str, str]:
    return tool, json.dumps({"data_key": key})


def test_een_cbs_selectie_legt_onderwijs_schooljaren_en_waarden_vast():
    key = _cbs_selectie(Onderwijssoort=("A1", "Hbo"), Studierichting=("A2", "Techniek"))

    afbakening = uit_beurt(
        "Hoe komt het dat het aantal eerstejaars in de techniek daalt?", [], "Antwoord.", [_stap(key)]
    )

    assert afbakening.sectoren == {"hbo"}
    assert afbakening.perioden == _JAREN
    assert {"Hbo", "Techniek"} <= set(afbakening.waarden)
    assert afbakening.instellingen == ()


def test_de_instelling_bepaalt_het_onderwijs_ook_als_de_vraag_ander_onderwijs_noemt():
    maat = {"data_key": "maat:x", "instelling": {"naam": "Technische Universiteit Delft", "instellingscode": "21PF"}}

    afbakening = uit_beurt("Hoeveel hbo-achtige studenten?", [], "Antwoord.", [("get_maat", json.dumps(maat))])

    assert afbakening.instellingen == ("Technische Universiteit Delft",)
    assert afbakening.sectoren == {"wo"}


def test_zonder_selectie_komen_onderwijs_termijn_fase_en_keuzes_uit_de_vraag():
    key = "cbs:83286NED:r"
    store.put(key, pd.DataFrame({"Gediplomeerd_1": [55.0]}), KeyMeta(bron="cbs", dataset="83286NED"))

    afbakening = uit_beurt("Rendement na 5 jaar van wo-bachelors", ["Rendement na 5 jaar"], "55%.", [_stap(key)])

    assert (afbakening.sectoren, afbakening.termijnen, afbakening.fasen) == ({"wo"}, {5}, {"bachelor"})
    assert afbakening.keuzes == ("Rendement na 5 jaar",)


@pytest.mark.parametrize(
    ("tekst", "niveaus"),
    [
        ("Welk deel van HBO-instroom komt vanuit MBO?", {"hbo"}),
        ("Hoeveel wo-studenten hebben een havo-diploma?", {"wo"}),
        ("Hoger onderwijs (hbo en wo)", {"hbo", "wo"}),
        ("per type ho", {"hbo", "wo"}),
        ("Hoeveel studenten bij roc's?", {"mbo"}),
        ("Hoeveel eerstejaars had eerder een andere HO-opleiding?", set()),
        ("Waarom wonen studenten in Delft?", set()),
    ],
)
def test_het_onderwijs_in_een_tekst_zonder_de_vooropleiding(tekst, niveaus):
    assert gespreksafbakening.niveaus(tekst) == niveaus


def test_de_tekst_voor_het_formulier_noemt_vraag_onderwijs_instelling_en_schooljaren():
    afbakening = Gespreksafbakening(
        vraag="Hoeveel eerstejaars?", sectoren=frozenset({"wo"}), instellingen=("TU Delft",), perioden=(2022, 2023)
    )
    assert afbakening.tekst == "Hoeveel eerstejaars? wo TU Delft 2022/23 2023/24"
    assert Gespreksafbakening().tekst == ""


def test_een_nieuw_gesprek_begint_zonder_afbakening():
    session = chat._new_session("tester")
    assert gespreksafbakening.SESSIE not in session
    session[gespreksafbakening.SESSIE] = Gespreksafbakening(vraag="Vraag", sectoren=frozenset({"hbo"}))

    chat._reset_session(session)

    assert gespreksafbakening.SESSIE not in session


# --- het gesprek cb3040f1 door run(), met een nagebootst model ---

_VRAAG_1 = "Hoe komt het dat het aantal eerstejaars in de techniek daalt?"
_VRAAG_2 = "In welke provincie liggen de vestigingen met de meeste eerstejaars ingeschrevenen?"
_DUO_LAAD = "duo:p02ho1ejrs:0"
_DUO_KEY = "duo:p02ho1ejrs:0:per-instelling"


def _laad_duo() -> None:
    """p02ho1ejrs, en de selectie die het model maakt: eerstejaars per instelling, zonder plaats."""
    df = pd.DataFrame(
        {
            "INSTELLINGSCODE_ACTUEEL": ["25DW", "21PF"],
            "INSTELLINGSNAAM_ACTUEEL": ["Hogeschool Utrecht", "Technische Universiteit Delft"],
            "PROVINCIENAAM": ["Utrecht", "Zuid-Holland"],
            "AANTAL": [4120, 3870],
        }
    )
    store.put(_DUO_LAAD, df, KeyMeta(bron="duo", dataset="p02ho1ejrs"))
    per_instelling = df.groupby("INSTELLINGSNAAM_ACTUEEL", as_index=False)["AANTAL"].sum()
    store.derive(_DUO_LAAD, _DUO_KEY, per_instelling)


_RESULTATEN = {
    "get_cbs_data": lambda: json.dumps({"data_key": _CBS_KEY}),
    "get_duo_data": lambda: json.dumps({"data_key": _DUO_LAAD}),
    "query_data": lambda: json.dumps(
        {
            "data_key": _DUO_KEY,
            "rijen": [
                {"INSTELLINGSNAAM_ACTUEEL": "Hogeschool Utrecht", "AANTAL": 4120},
                {"INSTELLINGSNAAM_ACTUEEL": "Technische Universiteit Delft", "AANTAL": 3870},
            ],
        }
    ),
}


def _aanroep(naam: str, **args) -> dict:
    return {"id": naam[:4], "name": naam, "arguments": json.dumps(args)}


def _beurt(
    monkeypatch, messages: list[dict], session: dict, rondes: list[StreamResult], keuzes: list[str] | None = None
) -> tuple[str, list[dict]]:
    """Eén beurt door `run`: een nieuwe vraag, of met `keuzes` het antwoord op het formulier van de vorige beurt."""

    async def fake_completion(*a, **k):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return rondes.pop(0)

    async def fake_execute(call, emit, recept_van=None):
        return _RESULTATEN[call.name](), None

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute)
    monkeypatch.setattr(run_module, "antwoordcontrole", lambda *a: lambda text, results: [])
    if keuzes is None:
        # Een nieuwe vraag, zoals de chatroute haar begint.
        session.update(clarify_rondes=0, clarify_keuzes=[], clarify_code_opties=[])
    else:
        # Het antwoord op het formulier, zoals de chatroute het verwerkt (`_formulier_antwoord`).
        session.update(clarify_rondes=session.get("clarify_rondes", 0) + 1, clarify_keuzes=keuzes)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    tekst = asyncio.run(run_module.run(messages, session, emit, asyncio.Event(), model="openai/gpt-4o"))
    return tekst, events


def test_gesprek_cb3040f1_de_vestigingsvraag_houdt_het_hbo_en_zegt_dat_ze_per_instelling_telt(monkeypatch):
    _cbs_selectie(Onderwijssoort=("A1", "Hbo"), Studierichting=("A2", "Techniek"))
    _laad_duo()
    lijst = {
        "85900NED": ("Welk deel van HBO-instroom komt vanuit MBO?",),
        "p02ho1ejrs": (_VRAAG_2, "Wat is de M/V-verhouding bij eerstejaars per type ho?"),
    }
    monkeypatch.setattr(vervolgvragen, "_beantwoordbaar", lambda dataset_id: lijst.get(dataset_id, ()))
    formulieren: list[tuple[str, object, list]] = []
    echte_vaste_vragen = run_module.vaste_vragen

    def vaste_vragen(vraag, settings, **kwargs):
        kaarten = echte_vaste_vragen(vraag, settings, **kwargs)
        formulieren.append((vraag, kwargs.get("vorige"), kaarten))
        return kaarten

    monkeypatch.setattr(run_module, "vaste_vragen", vaste_vragen)
    session: dict = {}
    messages = [{"role": "user", "content": _VRAAG_1}]

    # Beurt 1: het hbo landelijk uit CBS.
    antwoord_1 = "Het aantal eerstejaars in de techniek daalde van 9.000 naar 8.500."
    tekst_1, _ = _beurt(
        monkeypatch,
        messages,
        session,
        [StreamResult(text="", tool_calls=[_aanroep("get_cbs_data")]), StreamResult(text=antwoord_1, tool_calls=[])],
    )
    afbakening = session[gespreksafbakening.SESSIE]
    assert afbakening.sectoren == {"hbo"} and afbakening.perioden == _JAREN

    # Beurt 2: de vestigingsvraag. Geen onderwijsvraag en geen keuze alleen uit het vmbo; "eerstejaars" legt de
    # definitie niet vast (#1598), dus vraagt het formulier alleen die.
    messages += [{"role": "assistant", "content": tekst_1}, {"role": "user", "content": _VRAAG_2}]
    _, events = _beurt(monkeypatch, messages, session, [])

    vraag, vorige, kaarten = formulieren[-1]
    assert vraag == _VRAAG_2 and vorige is afbakening
    assert [k.slot for k in kaarten] == ["definitie"]
    assert [e["type"] for e in events].count("clarification") == 1

    # Beurt 3: de gebruiker kiest "Eerstejaars ho"; het model telt per instelling.
    messages += [{"role": "assistant", "content": ""}, {"role": "user", "content": f"Instroom: {DUO_ERSTEJAARS}"}]
    antwoord_2 = "De meeste eerstejaars staan bij de Hogeschool Utrecht: 4.120."
    tekst_2, events = _beurt(
        monkeypatch,
        messages,
        session,
        [
            StreamResult(text="", tool_calls=[_aanroep("get_duo_data", dataset_id="p02ho1ejrs")]),
            StreamResult(text="", tool_calls=[_aanroep("query_data", data_key=_DUO_LAAD)]),
            StreamResult(text=antwoord_2, tool_calls=[]),
        ],
        keuzes=[DUO_ERSTEJAARS],
    )
    assert not [e for e in events if e["type"] == "clarification"]
    # De kernzin eerst, het Uitgangspunt direct eronder (#1536).
    kern, regel = tekst_2.split("\n\n")[:2]
    assert kern == antwoord_2
    assert regel.startswith(KOP) and VESTIGING in regel
