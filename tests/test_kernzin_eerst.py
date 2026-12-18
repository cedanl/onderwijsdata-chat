"""Kernzin eerst in een data-antwoord, voorbehouden direct erna (#1536).

Een data-antwoord opende met tot vier alinea's uit code (voorbehoud, premisse, lezing, Uitgangspunt, "Niet
meegeteld") voordat het eerste antwoordgetal kwam; op een telefoon viel dat buiten het eerste scherm. Nu opent het met
de eerste zin van het model, met de voorbehouden die in de kernzin horen in dezelfde alinea direct erachter, en daarna
de lezing, het Uitgangspunt en "Niet meegeteld". Alleen de premisse (#1255) en een deelantwoordmelding staan erboven.
"""

import asyncio
import importlib
import json
from pathlib import Path

import pandas as pd
import pytest

from agent.budget import DEELANTWOORD
from agent.kernzinnen import eerste_zin, kernzin_eerst, kernzin_en_rest, met_kernzinnen, zinnen
from agent.loop import LoopResult
from agent.niet_meegeteld import KOP as NIET_MEEGETELD
from agent.uitgangspunt import KOP as UITGANGSPUNT
from tools import store
from tools.schemas import TOOL_GET_ROA_BENCHMARK
from tools.store import KeyMeta

# agent.run is ook de naam van een functie in agent/__init__.py.
run = importlib.import_module("agent.run")

_KERN = "Volgens ROA is de werkloosheid onder hbo-bachelors in de zorg 2%."
_REST = "Het perspectief tot 2030 is redelijk.\n\nIn de regio Utrecht is het beeld gelijk."
_MODEL = f"{_KERN} {_REST}"

_PREMISSE = "PREMISSE."
_VOORBEHOUD = ["VOORBEHOUD 1.", "VOORBEHOUD 2."]
_KOPREGELS = ["LEZING.", "**Uitgangspunt:** UITGANGSPUNT", "**Niet meegeteld:** NIET."]


def _met_alle_regels(tekst: str) -> str:
    return kernzin_eerst(tekst, premisse=_PREMISSE, voorbehoud=_VOORBEHOUD, kopregels=_KOPREGELS)


# ── De volgorde zelf (kernzin_eerst) ──────────────────────────────────────────


def test_een_tekst_die_met_een_zin_opent_krijgt_de_kernzin_eerst():
    assert _met_alle_regels(_MODEL) == "\n\n".join(
        [
            "PREMISSE.",
            f"{_KERN} VOORBEHOUD 1. VOORBEHOUD 2.",
            "LEZING.",
            "**Uitgangspunt:** UITGANGSPUNT",
            "**Niet meegeteld:** NIET.",
            _REST,
        ]
    )


def test_zonder_voorbehoud_volgen_de_kopregels_direct_op_de_kernzin():
    assert kernzin_eerst(_MODEL, kopregels=["**Uitgangspunt:** U"]) == f"{_KERN}\n\n**Uitgangspunt:** U\n\n{_REST}"


def test_een_antwoord_van_een_zin_houdt_geen_lege_alinea():
    assert kernzin_eerst(_KERN, voorbehoud=["V."]) == f"{_KERN} V."


@pytest.mark.parametrize(
    "tekst",
    [
        "| Jaar | Aantal |\n|---|---|\n| 2024 | 12 |\n\nDat is meer.",  # tabel
        "## Werkloosheid\n\nVolgens ROA is het 2%.",  # kop
        "- hbo: 2%\n- wo: 3%",  # lijst
        "1. Eerst dit.\n2. Dan dat.",  # genummerde lijst
        "**Onderzoeksvraag:** hoe is de werkloosheid?\n\nVolgens ROA 2%.",  # een vette kop van het model
        "De cijfers per jaar:\n\n| 2024 | 12 |",  # geen afgesloten zin
    ],
)
def test_een_tekst_zonder_lopende_zin_vooraan_houdt_de_oude_volgorde(tekst):
    assert kernzin_en_rest(tekst) is None
    assert _met_alle_regels(tekst) == "\n\n".join(
        [
            "VOORBEHOUD 1. VOORBEHOUD 2.",
            "PREMISSE.",
            "LEZING.",
            "**Uitgangspunt:** UITGANGSPUNT",
            "**Niet meegeteld:** NIET.",
            tekst,
        ]
    )


def test_zonder_regels_blijft_de_tekst_gelijk():
    assert kernzin_eerst(_MODEL) == _MODEL
    assert kernzin_eerst(_MODEL, voorbehoud=[], kopregels=[]) == _MODEL


def test_alleen_een_premisse_staat_boven_de_ongesplitste_tekst():
    assert kernzin_eerst(_MODEL, premisse="P.") == f"P.\n\n{_MODEL}"


@pytest.mark.parametrize(
    ("tekst", "kern"),
    [
        (
            "Er zijn bijv. 12 hogescholen met ca. 300 studenten. Daarna meer.",
            "Er zijn bijv. 12 hogescholen met ca. 300 studenten.",
        ),
        (
            "De status is n.a.b. bij 4 opleidingen, o.a. in de zorg. Daarna meer.",
            "De status is n.a.b. bij 4 opleidingen, o.a. in de zorg.",
        ),
        ("Er stonden 1.108 vacatures open. Daarna meer.", "Er stonden 1.108 vacatures open."),
        ("Is dat veel? Daarna meer.", "Is dat veel?"),
        # Eén letter voor de punt is geen afkorting (audit ronde 1); letters met punten wel ("o.a.").
        ("Er zijn 12 studenten op niveau b. Daarna meer.", "Er zijn 12 studenten op niveau b."),
    ],
)
def test_de_kernzin_breekt_niet_op_een_afkorting_of_een_getal(tekst, kern):
    assert eerste_zin(tekst) == kern
    assert kernzin_en_rest(tekst) == (kern, "Daarna meer.")


@pytest.mark.parametrize(
    ("tekst", "na"),
    [
        ("De baten waren 12,3 mln. euro in 2024. Dat is meer.", "2024."),
        ("Per 1 okt. 2025 telde de HU 35.120 studenten. Daarna meer.", "studenten."),
    ],
)
def test_het_voorbehoud_komt_niet_tussen_getal_en_eenheid(tekst, na):
    """#1565: "mln." en "okt." midden in de zin breken de kernzin niet."""
    uit = kernzin_eerst(tekst, voorbehoud=["[V]"])
    assert uit.split("\n\n")[0].endswith(f"{na} [V]")


@pytest.mark.parametrize(
    "afkorting",
    ["jan", "feb", "mrt", "apr", "jun", "jul", "aug", "sep", "sept", "okt", "nov", "dec", "mln", "mld", "blz", "art"],
)
@pytest.mark.parametrize("vervolg", ["2025 telde", "euro telde"])
def test_een_afkorting_met_een_cijfer_of_kleine_letter_erna_is_geen_zinseinde(afkorting, vervolg):
    tekst = f"Op 3 {afkorting}. {vervolg} de HU 12 studenten. Daarna meer."
    assert eerste_zin(tekst) == f"Op 3 {afkorting}. {vervolg} de HU 12 studenten."


@pytest.mark.parametrize("afkorting", ["mln", "mld", "okt", "blz", "sept"])
def test_een_afkorting_met_een_hoofdletter_erna_sluit_de_zin(afkorting):
    """#1565 crit. 3: een zin die echt op zo'n woord eindigt, eindigt daar."""
    tekst = f"De baten waren 12,3 {afkorting}. Daarna daalde het."
    assert eerste_zin(tekst) == f"De baten waren 12,3 {afkorting}."
    assert kernzin_en_rest(tekst) == (f"De baten waren 12,3 {afkorting}.", "Daarna daalde het.")


def test_zinnen_splitst_niet_op_een_afkorting():
    assert zinnen("Er zijn bijv. 12 hogescholen. Volgens UWV 1.108!") == [
        "Er zijn bijv. 12 hogescholen",
        "Volgens UWV 1.108",
    ]


# ── met_kernzinnen: invoegen achter de eerste zin, niet ervoor ────────────────

_ROA = json.dumps(
    {
        "dataset": "ais2030",
        "regio": "Nederland",
        "schoolverlaters": {"Bachelor - Gezondheidszorg": {"werkloosheid": {"perc": 2}}},
    }
)
_HBO_VRAAG = "Hoe is de werkloosheid na het hbo in de zorg?"
_ROA_ZIN = "De ROA-cijfers gelden voor bacheloropleidingen, hbo en wo samen: ROA heeft geen afzonderlijk hbo-cijfer."


def test_met_kernzinnen_zet_het_voorbehoud_in_de_alinea_van_de_kernzin():
    uit = met_kernzinnen(_MODEL, _MODEL, _HBO_VRAAG, [(TOOL_GET_ROA_BENCHMARK, _ROA)])
    assert uit == f"{_KERN} {_ROA_ZIN}\n\n{_REST}"


# ── _met_kopregels: één plek beslist de volgorde ──────────────────────────────


def _vaste_regels(monkeypatch):
    """Elke bouwsteen geeft een vaste regel: de test gaat over de volgorde, niet over wanneer een regel komt."""
    monkeypatch.setattr(run, "interpretatie_bij", lambda *a, **k: "LEZING.")
    monkeypatch.setattr(run, "niet_meegeteld_regel", lambda results: "**Niet meegeteld:** NIET.")
    monkeypatch.setattr(
        run,
        "uitgangspunt_en_rest",
        lambda tekst, vraag, steps, keuzes=None, profielinstelling=None: ("**Uitgangspunt:** U", tekst),
    )
    monkeypatch.setattr(run, "premisse_bij", lambda vraag, steps: "PREMISSE.")
    monkeypatch.setattr(run, "voorbehoud_bij", lambda tekst, model, vraag, steps: (["VOORBEHOUD."], tekst))


_MESSAGES = [{"role": "user", "content": "Hoe is de werkloosheid na het hbo in de zorg?"}]


def test_kopregels_in_de_volgorde_van_de_issue(monkeypatch):
    _vaste_regels(monkeypatch)

    tekst = run._met_kopregels(f"{DEELANTWOORD}\n\n{_MODEL}", _MESSAGES, {}, [("x", "{}")], _MODEL)

    assert tekst.split("\n\n") == [
        DEELANTWOORD,
        "PREMISSE.",
        f"{_KERN} VOORBEHOUD.",
        "LEZING.",
        "**Uitgangspunt:** U",
        "**Niet meegeteld:** NIET.",
        *_REST.split("\n\n"),
    ]


def test_kopregels_boven_een_tabel_in_de_oude_volgorde(monkeypatch):
    _vaste_regels(monkeypatch)
    tabel = "| Jaar | Aantal |\n|---|---|\n| 2024 | 12 |"

    tekst = run._met_kopregels(tabel, _MESSAGES, {}, [("x", "{}")])

    assert tekst == "\n\n".join(
        ["VOORBEHOUD.", "PREMISSE.", "LEZING.", "**Uitgangspunt:** U", "**Niet meegeteld:** NIET.", tabel]
    )


def test_een_fout_in_premisse_of_voorbehoud_laat_alleen_dat_deel_weg(monkeypatch):
    _vaste_regels(monkeypatch)

    def stuk(*args):
        raise RuntimeError("stuk")

    monkeypatch.setattr(run, "premisse_bij", stuk)
    monkeypatch.setattr(run, "voorbehoud_bij", stuk)

    tekst = run._met_kopregels(_MODEL, _MESSAGES, {}, [("x", "{}")])

    assert tekst.split("\n\n")[:4] == [_KERN, "LEZING.", "**Uitgangspunt:** U", "**Niet meegeteld:** NIET."]


# ── Een hele beurt: de echte regels, in de echte volgorde ─────────────────────


def _beurt(monkeypatch, vraag: str, tekst: str, steps: list[tuple[str, str]]) -> dict:
    """Eén beurt door run(), met een nagebootste lus die `steps` deed en `tekst` schreef: het message_end-bericht."""

    async def nep_lus(*args, **kwargs):
        return LoopResult(
            text=tekst,
            finish_reason="stop",
            steps=steps,
            tool_calls=[{"name": tool, "arguments": "{}"} for tool, _ in steps],
        )

    monkeypatch.setattr(run, "tool_loop", nep_lus)
    events: list[dict] = []

    async def emit(event: dict) -> None:
        events.append(event)

    asyncio.run(run.run([{"role": "user", "content": vraag}], {}, emit, asyncio.Event(), model="openai/gpt-4o"))
    return next(e for e in events if e["type"] == "message_end")


@pytest.mark.usefixtures("zonder_scopekaart")
def test_run_een_roa_antwoord_opent_met_de_kernzin_en_het_voorbehoud_direct_erachter(monkeypatch):
    einde = _beurt(monkeypatch, _HBO_VRAAG, _MODEL, [(TOOL_GET_ROA_BENCHMARK, _ROA)])

    alineas = einde["content"].split("\n\n")
    assert alineas[0] == f"{_KERN} {_ROA_ZIN}", einde["content"]
    assert eerste_zin(einde["content"]) == _KERN


@pytest.mark.usefixtures("zonder_scopekaart")
def test_run_uitgangspunt_en_niet_meegeteld_staan_onder_de_kernzin(monkeypatch):
    """Een DUO-telling die masters uitsluit (#743) en een aanname van het model (#1330): beide regels uit code staan
    onder de kernzin met het antwoordgetal, in de volgorde Uitgangspunt, Niet meegeteld, en dan de rest."""
    monkeypatch.setattr("agent.selectie.bron_titel", lambda dataset, **_: dataset)
    key = "duo:p02ho1ejrs:5:kern"
    store.put(key, pd.DataFrame({"STUDIEJAAR": [2024], "AANTAL": [7000]}), KeyMeta("duo", "p02ho1ejrs", resource=5))
    stap = ("query_data", json.dumps({"data_key": key, "rijen": [{"STUDIEJAAR": 2024, "AANTAL": 7000}]}))
    model = "In 2024 waren er 7.000 eerstejaars in het hoger onderwijs. Dat is het hoogste aantal.\n\n**Aanname:** eerstejaars zijn studenten die voor het eerst in het ho staan."

    einde = _beurt(monkeypatch, "Hoeveel eerstejaars waren er in 2024?", model, [stap])

    alineas = einde["content"].split("\n\n")
    assert alineas[0] == "In 2024 waren er 7.000 eerstejaars in het hoger onderwijs.", einde["content"]
    assert alineas[1].startswith(UITGANGSPUNT) and "aanname: eerstejaars" in alineas[1], einde["content"]
    assert alineas[2].startswith(NIET_MEEGETELD), einde["content"]
    assert alineas[3] == "Dat is het hoogste aantal.", einde["content"]
    assert "**Aanname:**" not in einde["content"]


def test_de_e2e_fixture_is_wat_de_code_van_de_roa_beurt_maakt():
    """tests/e2e/kernzin-eerst.spec.js toont `content` van de fixture: die moet gelijk blijven aan wat de code maakt."""
    pad = Path(__file__).parent / "e2e" / "fixtures" / "kernzin-eerst.json"
    fixture = json.loads(pad.read_text(encoding="utf-8"))
    messages = [{"role": "user", "content": fixture["vraag"]}]
    stappen = [tuple(stap) for stap in fixture["stappen"]]

    tekst = run._met_kopregels(fixture["model"], messages, {}, stappen, fixture["model"])

    assert tekst == fixture["content"]
    eerste, regel = tekst.split("\n\n")[:2]
    assert eerste.startswith(eerste_zin(fixture["model"])) and "hbo en wo samen" in eerste
    assert regel.startswith(UITGANGSPUNT)
