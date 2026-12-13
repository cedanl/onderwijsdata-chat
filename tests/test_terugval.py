"""Een landelijke ROA-terugval staat als vaste regel onder het antwoord, uit code (#1100).

Voor Midden-Utrecht en "Mbo4 - zorg en dienstverlening" heeft ROA wel een prognose, maar de schoolverlatersinformatie
alleen landelijk. get_roa_benchmark zegt dat in `terugval`; of het in het antwoord kwam, hing van het model af. Nu zet
de app die zin zelf onder het antwoord, één keer, en noemt de bronregel per onderdeel de regio van zijn cijfers.
"""

import asyncio
import importlib
import itertools
import json
import re
from unittest.mock import patch

import pandas as pd
import pytest

from agent.bronvermelding import bronlinks_van, bronnen_van
from agent.loop import LoopResult
from agent.stream import StreamResult
from agent.terugval import KOP, met_terugval
from data import arbeidsmarkt
from tools import store
from tools.arbeidsmarkt import ROA_ID, _roa_onderdelen, get_roa_benchmark

run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")

_SECTOR = "Mbo4 - zorg en dienstverlening"
_ITA = "ITA toekomstige arbeidsmarktsituatie in 2030"
# De thema's zoals editie 2026 ze spelt; de app leest ze uit het bestand (#1091).
_SIS_THEMA = "Schoolverlatersinformatie (SIS 2025)"
_PROGNOSE_THEMA = "Risicoindicatoren en arbeidsmarktprognoses tot 2030, actualisering"
_TERUGVAL = (
    "ROA heeft voor Midden-Utrecht geen cijfers voor schoolverlaters (SIS 2025); daar staan de landelijke cijfers."
)
_PEIL = "editie 2026, SIS 2025, versie v20251218"


def _roa_rij(regio, niveau, onderwerp, perc=None, typering=None, thema=_SIS_THEMA):
    return {
        "regionaam": regio,
        "thema": thema,
        "aggregatieniveau": arbeidsmarkt._ROA_SECTOR if " - " in niveau else arbeidsmarkt._ROA_NIVEAU,
        "detailniveau": niveau,
        "onderwerp": onderwerp,
        "perc": perc,
        "aantal": None,
        "typering": typering,
        "versie": "v20251218",
    }


# Regionaal heeft ROA alleen de prognose: de schoolverlatersinformatie is er alleen landelijk.
_ROA = pd.DataFrame(
    [
        _roa_rij("Nederland", _SECTOR, "werkloosheid", perc="3"),
        _roa_rij("Nederland", _SECTOR, _ITA, typering="redelijk", thema=_PROGNOSE_THEMA),
        _roa_rij("Midden-Utrecht", _SECTOR, _ITA, typering="goed", thema=_PROGNOSE_THEMA),
    ]
)
_TITELS = {ROA_ID: "AIS tot 2030"}
_ANTWOORD = "De arbeidsmarkt voor zorg en dienstverlening in Midden-Utrecht is goed tot 2030."


@pytest.fixture(autouse=True)
def bronnen():
    store.clear()
    with (
        patch.object(arbeidsmarkt, "_roa", return_value=_ROA),
        patch.object(arbeidsmarkt, "roa_sectoren", return_value=[_SECTOR]),
        patch("tools.arbeidsmarkt.scope_blokkade", return_value=None),
        patch("agent.selectie.bron_titel", side_effect=lambda d, **_: _TITELS.get(d, d)),
    ):
        yield
    store.clear()


def _roa(regio: str | None = "Midden-Utrecht") -> str:
    return get_roa_benchmark(_SECTOR, regio=regio)


def _opgemaakt(antwoord: str, result: str) -> str:
    loop = LoopResult(text=antwoord, steps=[("get_roa_benchmark", result)])
    return run_module._antwoordtekst(loop, loop.text, [], [])


def test_de_tool_valt_terug_voor_de_schoolverlaters():
    uit = json.loads(_roa())
    assert uit["herkomst"] == {"schoolverlaters": "Nederland", "prognose_tot_2030": "Midden-Utrecht"}
    assert uit["sis"] == "SIS 2025"
    # In woorden, met het SIS-jaar van het bestand: geen sleutel als "schoolverlaters_sis_2024" onder het antwoord.
    assert uit["terugval"] == _TERUGVAL


def test_valt_alles_terug_dan_noemt_de_zin_beide_onderdelen_in_woorden():
    """Een regio zonder eigen ROA-cijfers: beide onderdelen landelijk, elk met zijn naam, geen sleutel."""
    uit = _roa_onderdelen({_SECTOR: "sector"}, "Zeeland")

    assert uit["herkomst"] == {"schoolverlaters": "Nederland", "prognose_tot_2030": "Nederland"}
    assert uit["terugval"] == (
        "ROA heeft voor Zeeland geen cijfers voor schoolverlaters (SIS 2025) en prognose tot 2030; "
        "daar staan de landelijke cijfers."
    )


def test_de_terugvalzin_staat_onder_het_opgemaakte_antwoord():
    result = _roa()
    terugval = json.loads(result)["terugval"]

    tekst = _opgemaakt(_ANTWOORD, result)

    assert tekst.count(terugval) == 1
    assert tekst.startswith(_ANTWOORD)
    assert tekst.endswith(f"\n\n{KOP} {_TERUGVAL}")
    assert "_sis_" not in tekst


@pytest.mark.parametrize(
    "plek",
    [
        "{antwoord} {zin}",
        "{zin} {antwoord}",
        "{antwoord}\n\n{zin}",
        "{antwoord}\n\n- {zin}",
        "{antwoord}\n\n**Regio:** {zin}\n\nWil je ook de vacatures zien?",
    ],
)
def test_schreef_het_model_de_zin_al_dan_staat_hij_er_een_keer(plek):
    result = _roa()
    terugval = json.loads(result)["terugval"]

    tekst = _opgemaakt(plek.format(antwoord=_ANTWOORD, zin=terugval), result)

    assert tekst.count(terugval) == 1
    assert tekst.endswith(f"{KOP} {terugval}")
    assert _ANTWOORD in tekst
    assert "\n\n\n" not in tekst and "- \n" not in tekst
    if "vacatures" in plek:
        assert "Wil je ook de vacatures zien?" in tekst


def test_twee_keer_dezelfde_terugval_geeft_een_regel():
    result = _roa()
    tekst = met_terugval(_ANTWOORD, [result, result])
    assert tekst.count(json.loads(result)["terugval"]) == 1


def test_zonder_terugval_verandert_er_niets():
    result = _roa(regio=None)
    assert "terugval" not in json.loads(result)

    assert _opgemaakt(_ANTWOORD, result) == _ANTWOORD
    assert bronnen_van([("get_roa_benchmark", result)]) == [f"ROA · AIS tot 2030, {_PEIL} (ais2030)"]


def test_een_antwoord_zonder_tekst_krijgt_geen_regel():
    assert met_terugval("", [_roa()]) == ""


def test_de_bronregel_noemt_per_onderdeel_de_regio():
    steps = [("get_roa_benchmark", _roa())]

    assert bronnen_van(steps) == [
        f"ROA · AIS tot 2030, {_PEIL} (ais2030), schoolverlaters (SIS 2025): landelijk, prognose tot 2030: Midden-Utrecht"
    ]
    assert list(bronlinks_van(steps)) == bronnen_van(steps)


def test_een_resultaat_van_voor_1091_houdt_de_regio_per_onderdeel():
    """Een bewaard resultaat met de oude sleutel `schoolverlaters_sis_2024` (vóór #1091, zonder `sis`): de bronregel
    noemt de schoolverlaters met het SIS-jaar van die editie, zoals de citaties (agent/meetwaarden.py)."""
    oud = json.loads(_roa())
    oud.pop("sis")
    oud["schoolverlaters_sis_2024"] = oud.pop("schoolverlaters")
    oud["herkomst"] = {"schoolverlaters_sis_2024": "Nederland", "prognose_tot_2030": "Midden-Utrecht"}

    [regel] = bronnen_van([("get_roa_benchmark", json.dumps(oud))])

    assert regel.endswith(", schoolverlaters (SIS 2024): landelijk, prognose tot 2030: Midden-Utrecht")


def test_een_resultaat_zonder_tabel_noemt_ook_de_regio_per_onderdeel():
    """Een ROA-resultaat van vóór #577 heeft geen `data_key`: zijn bronregel komt uit de citaties, ook met de regio."""
    zonder_tabel = {k: v for k, v in json.loads(_roa()).items() if k != "data_key"}
    store.clear()

    [regel] = bronnen_van([("get_roa_benchmark", json.dumps(zonder_tabel))])

    assert regel.endswith(", schoolverlaters (SIS 2025): landelijk, prognose tot 2030: Midden-Utrecht")


async def _niets(event: dict) -> None:
    return None


def test_een_beurt_met_get_roa_benchmark_toont_de_regel_in_het_antwoord(monkeypatch):
    """De hele beurt door `run`: het model roept de tool aan en schrijft een antwoord zonder de zin."""
    result = _roa()
    terugval = json.loads(result)["terugval"]
    aanroep = {
        "id": "r",
        "name": "get_roa_benchmark",
        "arguments": json.dumps({"sector": _SECTOR, "regio": "Midden-Utrecht"}),
    }
    stappen = [StreamResult(text="", tool_calls=[aanroep]), StreamResult(text=_ANTWOORD, tool_calls=[])]

    async def fake_completion(*args, **kwargs):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return stappen.pop(0)

    async def fake_execute_tool(call, emit, recept_van=None):
        return result, None

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute_tool)
    monkeypatch.setattr(run_module, "vaste_vragen", lambda vraag, settings, **_: [])
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    vraag = f"Hoe is de arbeidsmarkt voor {_SECTOR} in Midden-Utrecht?"
    asyncio.run(run_module.run([{"role": "user", "content": vraag}], {}, emit, asyncio.Event(), model="openai/gpt-4o"))

    einde = next(e for e in reversed(events) if e["type"] == "message_end")
    assert einde["content"].count(terugval) == 1
    assert f"{KOP} {terugval}" in einde["content"]
    assert any("prognose tot 2030: Midden-Utrecht" in b for b in einde["bronnen"])


# Een ho-resultaat (#1391): elk blok (niveau, gekoppelde subsector, opleidingstype) heeft zijn eigen `herkomst`. Los
# zeiden hun zinnen over de prognose eerst "voor de regio" en dan "landelijk"; de regel noemt nu per laag wat landelijk is.
_ONDERDELEN = {"schoolverlaters": "schoolverlaters (SIS 2025)", "prognose_tot_2030": "prognose tot 2030"}
_LAGEN = ["niveau", "subsector", "opleidingstype"]


def _ho_resultaat(herkomsten: dict[str, dict[str, str]], regio: str = "Groningen") -> str:
    def blok(laag):
        herkomst = herkomsten[laag]
        uit = {"regio": regio, "herkomst": herkomst}
        if terug := [k for k, r in herkomst.items() if r == "Nederland"]:
            namen = " en ".join(_ONDERDELEN[k] for k in terug)
            uit["terugval"] = f"ROA heeft voor {regio} geen cijfers voor {namen}; daar staan de landelijke cijfers."
        return uit

    ho = {
        "onderdeel": "GEDRAG_EN_MAATSCHAPPIJ",
        "koppeling": {"Bachelor": {"ongekoppeld": "-"}, "Master, doctor": {"subsector": "Master - gm"}},
        "categorie": blok("subsector"),
        "opleidingstype": blok("opleidingstype"),
    }
    return json.dumps({"dataset": ROA_ID, "sis": "SIS 2025", **blok("niveau"), "ho_opleiding": ho})


def _paren(deel: str, tussen: str) -> set[tuple[str, str]]:
    """De (onderdeel, laag)-paren uit "schoolverlaters (SIS 2025) en prognose tot 2030 per niveau en subsector"."""
    paren = set()
    for groep in deel.split(tussen):
        namen, lagen = groep.split(" per ")
        for naam in _ONDERDELEN.values():
            if naam in namen:
                paren |= {(naam, laag) for laag in re.split(r", | en ", lagen)}
    return paren


_COMBINATIES = [
    {laag: dict(zip(_ONDERDELEN, regios, strict=True)) for laag, regios in zip(_LAGEN, combinatie, strict=True)}
    for combinatie in itertools.product(itertools.product(["Groningen", "Nederland"], repeat=2), repeat=3)
]


@pytest.mark.parametrize("herkomsten", _COMBINATIES)
def test_de_regio_regel_noemt_een_laag_alleen_landelijk_als_zijn_blok_dat_is(herkomsten):
    tekst = met_terugval(_ANTWOORD, [_ho_resultaat(herkomsten)])

    landelijk = {(_ONDERDELEN[k], laag) for laag, h in herkomsten.items() for k, r in h.items() if r == "Nederland"}
    regionaal = {(_ONDERDELEN[k], laag) for laag, h in herkomsten.items() for k, r in h.items() if r != "Nederland"}
    if not landelijk:
        assert tekst == _ANTWOORD
        return
    [_, regel] = tekst.split(f"\n\n{KOP} ")
    assert regel.startswith("ROA heeft voor Groningen geen cijfers voor ")
    landelijk_deel, rest = regel.removeprefix("ROA heeft voor Groningen geen cijfers voor ").split(
        "; daar staan de landelijke cijfers."
    )
    assert _paren(landelijk_deel, ", en voor ") == landelijk
    if regionaal:
        assert _paren(rest.split(" Wel voor Groningen: ")[1].removesuffix("."), "; ") == regionaal
    else:
        assert "Wel voor" not in rest
    assert ("niet per regio" in rest) == any(laag == "opleidingstype" for _, laag in landelijk)
    # Eén zin over het landelijke deel: de losse zinnen per blok staan er niet naast.
    assert regel.count("geen cijfers voor") == 1


def test_een_overgeschreven_blokzin_van_een_ho_resultaat_vervalt():
    """Schreef het model de losse zin van het typeblok over ("geen cijfers voor ... prognose tot 2030"), dan blijft
    alleen de laag-bewuste regel staan: die zin zei zonder laag dat de prognose voor Groningen landelijk is."""
    herkomsten = {
        "niveau": {"schoolverlaters": "Nederland", "prognose_tot_2030": "Groningen"},
        "subsector": {"schoolverlaters": "Nederland", "prognose_tot_2030": "Groningen"},
        "opleidingstype": {"schoolverlaters": "Nederland", "prognose_tot_2030": "Nederland"},
    }
    result = _ho_resultaat(herkomsten)
    blokzin = json.loads(result)["ho_opleiding"]["opleidingstype"]["terugval"]

    tekst = met_terugval(f"{_ANTWOORD} {blokzin}", [result])

    assert blokzin not in tekst
    assert tekst.startswith(_ANTWOORD)
    assert tekst.count(KOP) == 1


def _mbo_resultaat(naam: str, prognose_regio: str) -> str:
    """Een ROA-resultaat voor één mbo-categorie in Rijnmond, met de schoolverlaters landelijk."""
    herkomst = {"schoolverlaters": "Nederland", "prognose_tot_2030": prognose_regio}
    onderdelen = " en ".join(
        n
        for k, n in (("schoolverlaters", "schoolverlaters (SIS 2025)"), ("prognose_tot_2030", "prognose tot 2030"))
        if herkomst[k] == "Nederland"
    )
    return json.dumps(
        {
            "dataset": ROA_ID,
            "sis": "SIS 2025",
            "regio": "Rijnmond",
            "herkomst": herkomst,
            "schoolverlaters": {naam: {"werkloosheid": {"perc": 3}}},
            "prognose_tot_2030": {naam: {_ITA: {"typering": "matig"}}},
            "terugval": f"ROA heeft voor Rijnmond geen cijfers voor {onderdelen}; daar staan de landelijke cijfers.",
        }
    )


def test_zonder_laag_van_een_mbo_resultaat_blijven_de_zinnen_van_de_tool(caplog):
    """#1612: is de laag niet vast te stellen (de bron is weg), dan de zinnen van de tool, elk één keer."""
    uit = [_mbo_resultaat("Mbo4 - a", "Nederland"), _mbo_resultaat("Mbo4 - b", "Rijnmond")]
    with patch.object(arbeidsmarkt, "roa_sectorlagen", side_effect=OSError("weg")):
        tekst = met_terugval("Antwoord.", uit)

    assert tekst.split("\n\n")[-1] == (
        f"{KOP} ROA heeft voor Rijnmond geen cijfers voor schoolverlaters (SIS 2025) en prognose tot 2030; daar staan "
        "de landelijke cijfers. ROA heeft voor Rijnmond geen cijfers voor schoolverlaters (SIS 2025); daar staan de "
        "landelijke cijfers."
    )
    assert "ROA-laag niet vast te stellen" in caplog.text


def test_twee_mbo_subsectoren_in_een_regio_krijgen_een_zin_per_laag():
    """#1612: twee subsectoren, de ene met de prognose landelijk: één zin, de subsector één keer per onderdeel."""
    uit = [_mbo_resultaat("Mbo4 - a", "Nederland"), _mbo_resultaat("Mbo4 - b", "Rijnmond")]
    with patch.object(arbeidsmarkt, "roa_sectorlagen", return_value=("subsector",)):
        tekst = met_terugval("Antwoord.", uit)

    assert tekst.split("\n\n")[-1] == (
        f"{KOP} ROA heeft voor Rijnmond geen cijfers voor schoolverlaters (SIS 2025) en prognose tot 2030 per "
        "subsector; daar staan de landelijke cijfers. Wel voor Rijnmond: prognose tot 2030 per subsector."
    )
