"""Voorbehouden in de kernzin, uit code (#1320): UWV-weging (#1293), UWV-archief bij een actuele vraag (#1299), ROA hbo
en wo samen (#1298) en een correlatie op weinig punten (#1300).

De modeltekst komt uit een nagebootste lus (zoals tests/test_premisse.py): de tests gaan over wat de code met die tekst
doet, niet over wat een echt model schrijft.
"""

import asyncio
import importlib
import json
from datetime import UTC, datetime
from unittest.mock import patch

import pandas as pd
import pytest

from agent.budget import DEELANTWOORD
from agent.controles import CONTROLENAMEN, antwoordcontrole
from agent.kernzinnen import (
    UWV_ACTUEEL,
    correlatie,
    eerste_zin,
    kernzinnen,
    met_kernzinnen,
    samenhangzin,
    toegeschreven_weging,
)
from agent.loop import LoopResult
from agent.telprofielen.vacatures import _ARCHIEF, is_archiefvraag
from core import actualiteit
from data import arbeidsmarkt
from tools.arbeidsmarkt import get_roa_benchmark, get_uwv_vacatures
from tools.schemas import TOOL_GET_ROA_BENCHMARK, TOOL_GET_UWV_VACATURES

_UWV = pd.DataFrame(
    {
        "PEILDATUM": ["16-05-2023"] * 4,
        "PROVINCIE": ["Utrecht"] * 4,
        "GEMEENTE": ["Utrecht", "Utrecht", "Amersfoort", "Amersfoort"],
        "BEROEPENCLUSTER": ["Verpleegkundigen", "Helpenden", "Verzorgenden", "Programmeurs"],
        "AANTAL": [600, 300, 208, 400],
    }
)
_ACTUELE_VRAAG = "Hoeveel vacatures staan er volgens UWV in de zorg in regio Utrecht?"


@pytest.fixture
def uwv(monkeypatch):
    monkeypatch.setattr(actualiteit, "nu", lambda: datetime(2026, 11, 25, tzinfo=UTC))
    with (
        patch.object(arbeidsmarkt, "_uwv", return_value=_UWV),
        patch("tools.arbeidsmarkt.scope_blokkade", return_value=None),
    ):
        yield


def _gewogen() -> tuple[str, int]:
    uit = get_uwv_vacatures("Utrecht", sector="Zorg en welzijn")
    return uit, json.loads(uit)["gewogen_aandeel"]["vacatures_sector"]


def _nl(getal: int) -> str:
    return f"{getal:,}".replace(",", ".")


def _beurt(monkeypatch, vraag: str, tekst: str, steps: list[tuple[str, str]]) -> dict:
    """Eén beurt door run(), met een nagebootste lus die `steps` deed en `tekst` schreef: het message_end-bericht."""
    run_module = importlib.import_module("agent.run")

    async def nep_lus(*args, **kwargs):
        return LoopResult(
            text=tekst,
            finish_reason="stop",
            steps=steps,
            tool_calls=[{"name": tool, "arguments": "{}"} for tool, _ in steps],
        )

    monkeypatch.setattr(run_module, "tool_loop", nep_lus)
    events: list[dict] = []

    async def emit(event: dict) -> None:
        events.append(event)

    asyncio.run(run_module.run([{"role": "user", "content": vraag}], {}, emit, asyncio.Event(), model="openai/gpt-4o"))
    return next(e for e in events if e["type"] == "message_end")


# ── Eerste zin ────────────────────────────────────────────────────────────────


def test_de_eerste_zin_slaat_koppen_en_tabelregels_over_en_breekt_niet_op_een_getal():
    tekst = "## Vacatures\n\n| a | b |\n\nVolgens UWV stonden er 1.108 vacatures open. Daarna meer."
    assert eerste_zin(tekst) == "Volgens UWV stonden er 1.108 vacatures open."


# ── #1299: een actuele UWV-vraag krijgt niet stil het archief ────────────────


def test_het_woord_uwv_alleen_is_geen_archiefvraag():
    assert _ARCHIEF.search("uwv") is None
    assert not is_archiefvraag(_ACTUELE_VRAAG)
    assert not is_archiefvraag("Hoeveel vacatures ontstonden er in 2023?")  # een CBS-jaar, geen archief


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel vacatures stonden er in mei 2023 volgens UWV open?",
        "Wat zegt de momentopname van UWV over vacatures in Gelderland?",
        "Hoeveel vacatures had UWV Open Match voor Utrecht?",
        "Welke UWV-beroepenclusters hebben de meeste vacatures?",
        "Welke beroepsclusters met openstaande vacatures in de zorg noemt UWV?",  # ook met tussen-s
        "Hoeveel vacatures had UWV in 2023 in de zorg?",
    ],
)
def test_een_historische_aanwijzing_is_een_archiefvraag(vraag):
    assert is_archiefvraag(vraag)


def test_een_actuele_uwv_vraag_krijgt_het_formulier_met_de_cbs_definities(monkeypatch):
    from agent.vaste_vragen import vaste_vragen
    from tests.telprofiel_hulp import zet_register

    zet_register(monkeypatch)
    kaarten = vaste_vragen(_ACTUELE_VRAAG)
    assert kaarten and kaarten[0].slot == "vacatures"
    assert vaste_vragen("Hoeveel vacatures stonden er in mei 2023 volgens UWV open?") == []


@pytest.mark.usefixtures("uwv", "zonder_scopekaart")
def test_run_een_actuele_uwv_vraag_met_alleen_het_archief_noemt_de_cbs_stand_en_vraagt_welke(monkeypatch):
    uit = get_uwv_vacatures("Utrecht")
    tekst = "Volgens UWV stonden er in de provincie Utrecht 1.508 vacatures open (peildatum 16-05-2023)."
    einde = _beurt(monkeypatch, _ACTUELE_VRAAG, tekst, [(TOOL_GET_UWV_VACATURES, uit)])

    # De kernzin eerst, het voorbehoud direct erachter in dezelfde alinea (#1536).
    eerste_alinea = einde["content"].split("\n\n")[0]
    assert eerste_alinea.startswith(f"{tekst} UWV heeft geen actuele vacaturestand")
    assert "CBS" in eerste_alinea and "niet gelijk aan het UWV-cijfer" in eerste_alinea
    assert "Wil je de actuele CBS-stand zien, of is het archief wat je zoekt?" in eerste_alinea


@pytest.mark.usefixtures("uwv", "zonder_scopekaart")
@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel vacatures stonden er in mei 2023 volgens UWV open in Utrecht?",
        "Welke UWV-beroepenclusters hadden de meeste vacatures in Utrecht?",
    ],
)
def test_run_een_archiefvraag_blijft_ongewijzigd(monkeypatch, vraag):
    tekst = "In mei 2023 stonden er volgens UWV in de provincie Utrecht 1.508 vacatures open (peildatum 16-05-2023)."
    einde = _beurt(monkeypatch, vraag, tekst, [(TOOL_GET_UWV_VACATURES, get_uwv_vacatures("Utrecht"))])
    assert "UWV heeft geen actuele vacaturestand" not in einde["content"]


@pytest.mark.usefixtures("uwv")
def test_een_antwoord_dat_cbs_al_noemt_krijgt_de_zin_niet():
    steps = [(TOOL_GET_UWV_VACATURES, get_uwv_vacatures("Utrecht"))]
    tekst = "De actuele stand van CBS staat hieronder; het UWV-archief noemt 1.508 vacatures (16-05-2023)."
    assert kernzinnen(_ACTUELE_VRAAG, tekst, steps) == []
    assert "{peildatum}" in UWV_ACTUEEL


# ── #1293: de eigen weging heet in de eerste zin een berekening van de app ───


@pytest.mark.usefixtures("uwv")
def test_het_uwv_resultaat_heeft_een_vast_veld_toeschrijving():
    met_sector = json.loads(get_uwv_vacatures("Utrecht", sector="Zorg en welzijn"))
    zonder = json.loads(get_uwv_vacatures("Utrecht"))

    assert met_sector["toeschrijving"] == "eigen weging van de app op UWV Open Match, peildatum 16-05-2023"
    assert "app" in zonder["toeschrijving"] and "16-05-2023" in zonder["toeschrijving"]
    assert "weging" not in zonder["toeschrijving"]  # zonder sector weegt de app niets
    assert next(iter(met_sector)) == "archief"  # het archief blijft vooraan (#1226)


@pytest.mark.usefixtures("uwv")
def test_de_controle_markeert_volgens_uwv_voor_het_gewogen_getal():
    uit, gewogen = _gewogen()
    [probleem] = toegeschreven_weging(
        f"Volgens UWV stonden er {_nl(gewogen)} vacatures in Zorg en welzijn open.", [uit]
    )
    assert "eigen weging van de app op UWV Open Match, peildatum 16-05-2023" in probleem
    assert "berekening van de app" in probleem


@pytest.mark.usefixtures("uwv")
@pytest.mark.parametrize(
    "zin",
    [
        "Volgens UWV stonden er {n} vacatures open, een door de app berekend aantal.",
        "Volgens UWV stonden er indicatief {n} vacatures open.",
        "De app telt met een eigen weging {n} vacatures in de sector.",  # zonder "volgens UWV"
        "Volgens UWV stonden er in Utrecht 1.508 vacatures open.",  # het ongewogen totaal is van UWV zelf
    ],
)
def test_de_controle_laat_een_juiste_toeschrijving_staan(zin):
    uit, gewogen = _gewogen()
    assert toegeschreven_weging(zin.format(n=_nl(gewogen)), [uit]) == []


@pytest.mark.usefixtures("uwv")
def test_de_controle_zit_in_de_antwoordcontrole_en_is_zacht():
    uit, gewogen = _gewogen()
    verslag: dict[str, str] = {}
    check = antwoordcontrole("vraag", [], [], [], [], getalcontrole=lambda *_: [], verslag=verslag)
    problemen = check(f"Volgens UWV stonden er {_nl(gewogen)} vacatures open.", [uit])

    assert "toegeschreven_weging" in CONTROLENAMEN
    assert verslag["toegeschreven_weging"] == "zacht"
    assert [p for p in problemen if getattr(p, "controle", None) == "toegeschreven_weging"]


@pytest.mark.usefixtures("uwv", "zonder_scopekaart")
def test_run_de_eerste_zin_noemt_de_berekening_van_de_app_met_peildatum(monkeypatch):
    uit, gewogen = _gewogen()
    tekst = f"Volgens UWV stonden er {_nl(gewogen)} vacatures in de sector Zorg en welzijn open."
    vraag = "Hoeveel vacatures waren er in mei 2023 in Zorg en welzijn in Utrecht volgens UWV?"
    einde = _beurt(monkeypatch, vraag, tekst, [(TOOL_GET_UWV_VACATURES, uit)])

    # De kernzin eerst, het voorbehoud direct erachter in dezelfde alinea (#1536).
    eerste_alinea = einde["content"].split("\n\n")[0]
    assert eerste_alinea.startswith(f"{tekst} Het UWV-cijfer voor de sector is een berekening van de app")
    assert "peildatum 16-05-2023" in eerste_alinea
    assert any("sectorgetal: eigen weging van de app" in b for b in einde["bronnen"])  # ook de bronregel


@pytest.mark.usefixtures("uwv")
def test_een_eerste_zin_die_de_berekening_al_noemt_blijft_staan():
    uit, gewogen = _gewogen()
    tekst = f"De app berekende met een eigen weging {_nl(gewogen)} vacatures in Zorg en welzijn (peildatum 16-05-2023)."
    vraag = "Hoeveel vacatures waren er in mei 2023 in Zorg en welzijn volgens UWV?"
    assert met_kernzinnen(tekst, tekst, vraag, [(TOOL_GET_UWV_VACATURES, uit)]) == tekst


def test_bronregel_noemt_de_toeschrijving_alleen_met_sector(uwv):
    from agent.bronvermelding import bronnen_van

    met = bronnen_van([(TOOL_GET_UWV_VACATURES, get_uwv_vacatures("Utrecht", sector="Zorg en welzijn"))])
    zonder = bronnen_van([(TOOL_GET_UWV_VACATURES, get_uwv_vacatures("Utrecht"))])
    assert any("sectorgetal: eigen weging van de app op UWV Open Match" in regel for regel in met)
    assert not any("sectorgetal" in regel for regel in zonder)


# ── #1298: ROA-cijfers zijn hbo en wo samen ──────────────────────────────────

_ROA = json.dumps(
    {
        "bron": "ROA, AIS tot 2030",
        "dataset": "ais2030",
        "versie": "v20251218",
        "regio": "Nederland",
        "schoolverlaters": {"Bachelor - Gezondheidszorg": {"werkloosheid": {"perc": 2}}},
        "prognose_tot_2030": {"Bachelor - Gezondheidszorg": {"arbeidsmarktperspectief": {"typering": "redelijk"}}},
    }
)
_HBO_VRAAG = "Hoe is het arbeidsmarktperspectief voor hbo-afgestudeerden in de zorg?"
_STELLIG = "Voor hbo-bachelors in de zorg is het arbeidsmarktperspectief volgens ROA redelijk. De werkloosheid is 2%."


@pytest.mark.usefixtures("zonder_scopekaart")
def test_run_een_stellige_hbo_kernzin_krijgt_het_voorbehoud_in_de_eerste_zin(monkeypatch):
    einde = _beurt(monkeypatch, _HBO_VRAAG, _STELLIG, [(TOOL_GET_ROA_BENCHMARK, _ROA)])

    # De kernzin eerst, het voorbehoud direct erachter in dezelfde alinea (#1536); de rest van de tekst eronder.
    kern, rest = _STELLIG.split(". ", 1)
    eerste_alinea, *verder = einde["content"].split("\n\n")
    assert eerste_alinea.startswith(f"{kern}. De ROA-cijfers gelden voor bacheloropleidingen, hbo en wo samen")
    assert eerste_alinea.endswith("geen afzonderlijk hbo-cijfer.")
    assert verder[0] == rest


@pytest.mark.parametrize(
    "tekst",
    [
        "Voor bachelors in de zorg (hbo en wo samen; ROA scheidt die niet) is het perspectief redelijk.",
        "Voor hbo- en wo-bachelors samen is het perspectief in de zorg redelijk; ROA heeft geen apart hbo-cijfer.",
        "Voor wo- en hbo-bachelors samen is het perspectief in de zorg redelijk.",
    ],
)
def test_een_roa_antwoord_met_het_voorbehoud_in_de_eerste_zin_blijft_ongewijzigd(tekst):
    assert met_kernzinnen(tekst, tekst, _HBO_VRAAG, [(TOOL_GET_ROA_BENCHMARK, _ROA)]) == tekst


def test_een_wo_vraag_noemt_het_wo_cijfer():
    [(_, zin)] = kernzinnen(
        "Hoe staan wo-afgestudeerden in de zorg ervoor?",
        "Het perspectief is redelijk, bij een werkloosheid van 2%.",
        [(TOOL_GET_ROA_BENCHMARK, _ROA)],
    )
    assert zin.endswith("geen afzonderlijk wo-cijfer.")


def test_roa_voor_mbo_krijgt_geen_hbo_zin():
    mbo = json.dumps({"dataset": "ais2030", "regio": "Nederland", "schoolverlaters": {"Mbo4": {"w": {"perc": 3}}}})
    assert (
        kernzinnen("Hoe staan mbo4-gediplomeerden ervoor?", "Het perspectief is goed.", [(TOOL_GET_ROA_BENCHMARK, mbo)])
        == []
    )


# ── #1502: de zin alleen als het antwoord een ho-cijfer van ROA noemt ─────────

# Zonder sector geeft get_roa_benchmark alle niveaus: mbo én bachelor en master (data/arbeidsmarkt.py, ROA_NIVEAUS).
_ROA_ALLE_NIVEAUS = json.dumps(
    {
        "bron": "ROA, AIS tot 2030",
        "dataset": "ais2030",
        "regio": "Nederland",
        "schoolverlaters": {
            "Mbo4": {"werkloosheid": {"perc": 4}},
            "Bachelor": {"werkloosheid": {"perc": 3}},
            "Master, doctor": {"werkloosheid": {"perc": 5}},
        },
        "prognose_tot_2030": {
            "Mbo4": {"baanopeningen": {"aantal": 412000}},
            "Bachelor": {"baanopeningen": {"aantal": 287000}},
            "Master, doctor": {"baanopeningen": {"aantal": 164000}},
        },
    }
)


@pytest.mark.parametrize(
    ("vraag", "tekst"),
    [
        # De p7-mbo4-situatie: het antwoord gaat alleen over mbo 4, noemt het hbo alleen als vervolg.
        (
            "Hoe is de baankans na mbo 4?",
            "Voor mbo 4 is de werkloosheid onder schoolverlaters 4% en zijn er tot 2030 412.000 baanopeningen. Wie "
            "doorstroomt naar het hbo, valt buiten deze cijfers.",
        ),
        (
            "Is de arbeidsmarkt na het hbo beter dan na mbo 4?",
            "Na mbo 4 is de werkloosheid 4%; voor het hbo is een andere vraag nodig.",
        ),
    ],
)
def test_een_roa_antwoord_zonder_ho_cijfer_krijgt_geen_hbo_wo_zin(vraag, tekst):
    """#1502: het ROA-resultaat heeft bachelor- en masterrijen en de tekst noemt het hbo, maar geen ho-cijfer."""
    assert kernzinnen(vraag, tekst, [(TOOL_GET_ROA_BENCHMARK, _ROA_ALLE_NIVEAUS)]) == []


@pytest.mark.parametrize(
    "tekst",
    [
        "Voor hbo-bachelors is de werkloosheid onder schoolverlaters laag.",  # het niveauwoord
        "Na het hbo is de werkloosheid onder schoolverlaters 3%.",  # een getal uit de bachelorrij
        "Na het hbo komen er tot 2030 287.000 baanopeningen bij.",  # een getal uit de bachelorrij, met punt
        "Voor een universitaire master is de werkloosheid 5%.",  # het niveauwoord en een getal uit de masterrij
    ],
)
def test_een_roa_antwoord_met_een_ho_cijfer_krijgt_de_zin(tekst):
    """#1298 blijft: noemt de tekst een bachelor of master, of een getal uit hun rijen, dan volgt de zin."""
    [(naam, zin)] = kernzinnen(
        "Hoe is de baankans na het hbo of de universiteit?", tekst, [(TOOL_GET_ROA_BENCHMARK, _ROA_ALLE_NIVEAUS)]
    )
    assert naam == "roa_hbo_wo" and "hbo en wo samen" in zin


def test_een_getal_dat_ook_in_een_mborij_staat_telt_niet_als_ho_cijfer():
    """4% staat bij Mbo4; staat hetzelfde getal ook bij een ho-niveau, dan beslist het getal niets (wel het woord)."""
    roa = json.dumps(
        {
            "dataset": "ais2030",
            "regio": "Nederland",
            "schoolverlaters": {"Mbo4": {"w": {"perc": 3}}, "Bachelor": {"w": {"perc": 3}}},
        }
    )
    assert (
        kernzinnen(
            "Hoe is het na mbo 4 en het hbo?", "Na mbo 4 is de werkloosheid 3%.", [(TOOL_GET_ROA_BENCHMARK, roa)]
        )
        == []
    )


# Zoals de echte ROA-cijfers van Twente en landelijk: 4 staat alleen in een ho-rij (Master), niet bij een mbo-niveau.
_ROA_VIER_IS_HO = json.dumps(
    {
        "dataset": "ais2030",
        "regio": "Twente",
        "schoolverlaters": {
            "Mbo2": {"werkloosheid": {"perc": 5}},
            "Mbo3": {"werkloosheid": {"perc": 3}},
            "Mbo4": {"werkloosheid": {"perc": 2}},
            "Bachelor": {"werkloosheid": {"perc": 3}},
            "Master, doctor": {"werkloosheid": {"perc": 4}},
        },
    }
)
# De p7-tekst (k43_kernzin.py): een antwoord over mbo-4 dat hbo en wo alleen als uitleg noemt.
_K43_VRAAG = "Ik heb het per opleiding nodig. Wat zijn de prognoses voor mbo-4 elektrotechniek en logistiek?"
_K43_TEKST = (
    "Voor mbo-4 in Twente is de prognose matig. Opleidingstypen geeft de bron alleen bij hbo- en wo-opleidingen; voor "
    "het mbo alleen niveau en sector."
)


@pytest.mark.parametrize(
    "tekst",
    [
        _K43_TEKST,
        "Voor mbo 4 is het perspectief matig. Het hbo valt erbuiten.",
        "Voor Mbo4 is het perspectief matig; het hbo valt erbuiten.",
        "Voor mbo-3 en mbo-4 is het perspectief matig; het hbo valt erbuiten.",
        "Voor mbo 3 en 4 is het perspectief matig; het hbo valt erbuiten.",
        "Op mbo-niveau 4 is het perspectief matig; het hbo valt erbuiten.",
        "Op niveau 2 t/m 4 is het perspectief matig; het hbo valt erbuiten.",
        "Voor mbo 3-4 is de werkloosheid 3%; het hbo valt erbuiten.",
    ],
)
def test_het_cijfer_van_een_mboniveau_is_geen_ho_cijfer(tekst):
    """#1502, audit ronde 1: de 4 in "mbo-4" is een niveau, geen cijfer, ook als 4 in de ROA-data alleen bij een
    ho-niveau staat."""
    assert kernzinnen(_K43_VRAAG, tekst, [(TOOL_GET_ROA_BENCHMARK, _ROA_VIER_IS_HO)]) == []


def _roa_bronrij(niveau: str, perc: str | None = None, typering: str | None = None) -> dict:
    sis = perc is not None
    return {
        "regionaam": "Nederland",
        "thema": "Schoolverlatersinformatie (SIS 2025)"
        if sis
        else "Risicoindicatoren en arbeidsmarktprognoses tot 2030, actualisering",
        "aggregatieniveau": arbeidsmarkt._ROA_NIVEAU,
        "detailniveau": niveau,
        "onderwerp": "werkloosheid" if sis else "ITA toekomstige arbeidsmarktsituatie in 2030",
        "perc": perc,
        "aantal": None,
        "typering": typering,
        "versie": "v20251218",
    }


def test_de_p7_tekst_met_het_roa_resultaat_van_de_tool_krijgt_geen_hbo_wo_zin():
    """#1502 met wat get_roa_benchmark zonder sector maakt (alle niveaus); de werkloosheid zoals in de echte cijfers:
    4% alleen bij Master, doctor."""
    bron = pd.DataFrame(
        [_roa_bronrij(n, p) for n, p in (("Mbo2", "5"), ("Mbo3", "3"), ("Mbo4", "2"), ("Bachelor", "3"))]
        + [_roa_bronrij("Master, doctor", "4"), _roa_bronrij("Mbo4", typering="matig")]
    )
    with (
        patch.object(arbeidsmarkt, "_roa", return_value=bron),
        patch("tools.arbeidsmarkt.scope_blokkade", return_value=None),
    ):
        roa = get_roa_benchmark()
    assert json.loads(roa)["schoolverlaters"]["Master, doctor"] == {"werkloosheid": {"perc": 4}}
    assert kernzinnen(_K43_VRAAG, _K43_TEKST, [(TOOL_GET_ROA_BENCHMARK, roa)]) == []


def test_een_ho_cijfer_naast_een_mboniveau_telt_wel():
    """Alleen het niveaucijfer valt weg: een ho-cijfer in dezelfde tekst krijgt de zin nog (#1298)."""
    [(naam, _)] = kernzinnen(
        "Hoe is het na mbo 4 en na het hbo?",
        "Na mbo 4 is de werkloosheid 2%; na het hbo of de universiteit is die 4%.",
        [(TOOL_GET_ROA_BENCHMARK, _ROA_VIER_IS_HO)],
    )
    assert naam == "roa_hbo_wo"


# ── #1300: correlatie op weinig punten ───────────────────────────────────────

_A04 = (
    "Bij 12 hogescholen is er geen samenhang tussen het NSE-oordeel en de groei van ICT (r = −0,22, n = 12). "
    "De NSE gaat over voltijd, de groei over alle opleidingsvormen."
)


def test_de_vaste_zin_noemt_sterkte_r_en_n():
    assert samenhangzin(-0.22, 12).startswith("In deze selectie is de lineaire samenhang zwak (r = -0,22; n = 12).")
    assert "matig (r = 0,45; n = 20)" in samenhangzin(0.45, 20)
    assert "sterk (r = -0,81; n = 9)" in samenhangzin(-0.81, 9)
    assert "geen samenhang" not in samenhangzin(-0.22, 12)


def test_een_correlatie_op_12_punten_opent_met_de_vaste_zin_zonder_geen_samenhang():
    uit = met_kernzinnen(_A04, _A04, "Hangt het NSE-oordeel samen met de groei van ICT?", [])

    kern = eerste_zin(uit)
    assert uit.startswith(f"{kern} In deze selectie is de lineaire samenhang zwak (r = -0,22; n = 12).")
    assert "geen samenhang" not in uit.lower()
    assert "Bij 12 hogescholen is er een zwakke samenhang tussen" in uit
    assert "voltijd" in uit  # de afbakening van het model blijft


@pytest.mark.parametrize(
    ("voor", "na"),
    [
        ("Er is geen verband (r = 0,1; n = 10).", "Er is een zwak verband (r = 0,1; n = 10)."),
        ("Geen lineaire samenhang: r = 0,05, n = 8.", "Een zwakke lineaire samenhang: r = 0,05, n = 8."),
        ("Er is geen correlatie (r = 0,5; n = 15).", "Er is een matige correlatie (r = 0,5; n = 15)."),
    ],
)
def test_geen_samenhang_wordt_de_sterkte_naar_r(voor, na):
    # De kernzin blijft voorop, de vaste zin volgt direct (#1536).
    assert met_kernzinnen(voor, voor, "", []).startswith(f"{na} In deze selectie is de lineaire samenhang")


def test_op_30_punten_of_meer_blijft_de_tekst_staan():
    tekst = "Er is geen samenhang (r = -0,02; n = 120)."
    assert met_kernzinnen(tekst, tekst, "", []) == tekst


def test_zonder_n_geen_zin():
    assert correlatie("De samenhang is zwak (r = -0,22).") is None


@pytest.mark.usefixtures("zonder_scopekaart")
def test_run_een_correlatie_op_weinig_punten_opent_met_de_vaste_zin(monkeypatch):
    from tools import store

    monkeypatch.setattr("agent.selectie.bron_titel", lambda dataset, **_: dataset)
    key = "duo:p01hoinges:0"
    store.put(
        key, pd.DataFrame({"STUDIEJAAR": [2024], "AANTAL": [12]}), store.KeyMeta(bron="duo", dataset="p01hoinges")
    )
    stap = ("query_data", json.dumps({"data_key": key, "rijen": [{"STUDIEJAAR": 2024, "AANTAL": 12}]}))
    einde = _beurt(monkeypatch, "Hangt het NSE-oordeel samen met de groei?", _A04, [stap])

    eerste_alinea = einde["content"].split("\n\n")[0]
    assert eerste_alinea.startswith("Bij 12 hogescholen is er een zwakke samenhang tussen")
    assert "In deze selectie is de lineaire samenhang zwak (r = -0,22; n = 12)." in eerste_alinea
    assert "geen samenhang" not in einde["content"]


# ── Samen ─────────────────────────────────────────────────────────────────────


def test_een_deelantwoord_houdt_zijn_melding_bovenaan():
    from agent.run import _met_kopregels

    messages = [{"role": "user", "content": _HBO_VRAAG}]
    stappen = [(TOOL_GET_ROA_BENCHMARK, _ROA)]
    tekst = _met_kopregels(f"{DEELANTWOORD}\n\n{_STELLIG}", messages, {}, stappen, _STELLIG)
    kern = eerste_zin(_STELLIG)
    assert tekst.startswith(f"{DEELANTWOORD}\n\n{kern} De ROA-cijfers gelden voor bacheloropleidingen")


def test_zonder_stappen_of_voorbehoud_blijft_het_antwoord_gelijk():
    assert met_kernzinnen("Er zijn 12 hogescholen.", "Er zijn 12 hogescholen.", "Hoeveel?", []) == (
        "Er zijn 12 hogescholen."
    )


def test_een_regel_die_faalt_slaat_over_zonder_fouttekst_of_traceback_in_het_log(monkeypatch, caplog):
    """Een voorbehoud is een extra: de andere regels gaan door. Het log op INFO+ krijgt het type en een kenmerk, nooit
    de fouttekst of een traceback (Agents.md, tests/test_log_hardening.py): die kan vraag- of modeltekst citeren."""
    from agent import kernzinnen as kz

    def stuk(vraag, model, steps):
        raise ValueError("geheime vraagtekst")

    monkeypatch.setattr(kz, "_REGELS", (("stuk", stuk), ("vast", lambda *a: "Een vaste zin.")))
    with caplog.at_level("DEBUG"):
        assert kernzinnen("vraag", "model", []) == [("vast", "Een vaste zin.")]
    hoog = [r for r in caplog.records if r.levelno >= 20]
    assert hoog and all(r.exc_info is None and "geheime vraagtekst" not in r.getMessage() for r in hoog)
    assert any("ValueError" in r.getMessage() for r in hoog)
