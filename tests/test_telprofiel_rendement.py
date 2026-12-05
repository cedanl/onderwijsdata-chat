"""Een rendementsvraag vraagt de termijn (#1333) en "slagen" of "studiesucces" is rendement (#1334).

Op "Wat is het rendement van onze instelling?" met een hbo-profiel gaf het formulier alleen de periode: niveau,
definitie en termijn legde code stil vast, en "na 5 jaar" telde als periode. Nu vraagt het formulier de termijn
(na 4, 5 of 7 jaar; landelijk, hbo en wo samen), bij het mbo de diploma's na 3 jaar per eerstejaars (#1336), en de
Uitgangspunt-regel noemt na de keuze wat het cijfer is.
"""

from pathlib import Path

import pytest

from agent import formulier
from agent import scopevraag
from agent.telprofielen import diplomas, profielvragen
from agent.telprofielen.bepaald import HO, MBO, periode
from agent.telprofielen.diplomas import (
    AANTAL,
    DIPLOMARESULTAAT,
    DIPLOMAS,
    RENDEMENT_4,
    RENDEMENT_5,
    RENDEMENT_7,
    RENDEMENT_MBO,
    uitgangspunt_delen,
)
from agent.telprofielen.motor import Context
from agent.uitgangspunt import KOP, uitgangspunt
from agent.vaste_vragen import vaste_vragen
from tests.telprofiel_hulp import REGISTER, controleer_vaste_regels, profielnaam, sleutels, zet_register
from tools import instelling

_VRAAG = "Wat is het rendement van onze instelling?"


@pytest.fixture(autouse=True)
def register(monkeypatch):
    zet_register(monkeypatch)


def _aanbevolen(kaart) -> str:
    [label] = [o["label"] for o in kaart.opties if o.get("aanbevolen")]
    return label


def _kaart(kaarten, sleutel: str):
    [kaart] = [k for k in kaarten if k.slot == sleutel]
    return kaart


# ── #1333: de termijn in het formulier ────────────────────────────────────────


def test_een_hbo_profiel_vraagt_termijn_en_periode_met_een_rendement_aanbevolen():
    kaarten = profielvragen(_VRAAG, {"domein": "HBO"})
    assert kaarten is not None
    assert [k.slot for k in kaarten] == ["termijn", "periode"]
    termijn = _kaart(kaarten, "termijn")
    assert _aanbevolen(termijn) == RENDEMENT_5
    assert all("aantal" not in _aanbevolen(k).lower() for k in kaarten)
    # Een hbo-profiel krijgt de hbo-cohorten, niet hbo en wo samen (#1368).
    for optie in termijn.opties:
        assert "landelijk, uit CBS-cohorttabel 83286NED" in optie["beschrijving"], optie["label"]
        assert "hbo en wo samen" not in optie["beschrijving"], optie["label"]


def test_de_termijn_kent_alleen_4_5_en_7_jaar():
    [termijn] = [d for d in DIPLOMAS.dimensies if d.sleutel == "termijn"]
    assert [o["label"] for o in termijn.opties] == [RENDEMENT_4, RENDEMENT_5, RENDEMENT_7]
    teksten = " ".join(f"{o['label']} {o.get('beschrijving', '')}" for o in termijn.opties).lower()
    assert "nominaal" not in teksten


def test_een_mbo_profiel_vraagt_de_diplomas_na_3_jaar_per_eerstejaars_aanbevolen_en_de_periode():
    """#1336: de rendementsvraag aan het mbo beveelt de maat van het dashboard aan, niet meer het diplomaresultaat."""
    kaarten = profielvragen(_VRAAG, {"domein": "MBO"})
    assert kaarten is not None
    assert [k.slot for k in kaarten] == ["diploma_mbo", "periode"]
    mbo = _kaart(kaarten, "diploma_mbo")
    assert _aanbevolen(mbo) == RENDEMENT_MBO
    assert [o["label"] for o in mbo.opties] == [AANTAL, DIPLOMARESULTAAT, RENDEMENT_MBO]


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten halen hun diploma in het mbo, als diplomaresultaat?",
        "Wat is het rendement van het mbo, als diplomaresultaat?",
        "Hoeveel diploma's in het mbo?",
    ],
)
def test_een_vraag_die_de_mbo_definitie_noemt_vraagt_haar_niet(vraag):
    assert profielnaam(vraag) == "diplomas"
    assert "diploma_mbo" not in sleutels(vraag), vraag


def test_een_rendementsvraag_aan_het_mbo_laat_de_definitie_open():
    assert "diploma_mbo" in sleutels("Wat is het rendement van het mbo?")


def test_een_aantal_aan_het_mbo_houdt_het_aantal_aanbevolen():
    [mbo] = [k for k in vaste_vragen("Wat is het aandeel gediplomeerden in het mbo?") if k.slot == "diploma_mbo"]
    assert _aanbevolen(mbo) == AANTAL


def test_zonder_profiel_komt_de_sector_en_de_rest_via_alleen_bij():
    kaarten = profielvragen(_VRAAG, {})
    assert kaarten is not None
    assert [k.slot for k in kaarten] == ["sector", "termijn", "diploma_mbo", "periode"]
    assert [k.alleen_bij and k.alleen_bij["optie"] for k in kaarten] == [None, HO, MBO, None]
    controleer_vaste_regels(_VRAAG)


def test_het_formulier_van_de_evalcase_heeft_de_termijn_en_beveelt_geen_aantal_aan():
    """De evalcase scope-rendement-formulier: `sleutels: ["termijn"]`, `niet_aanbevolen: ["Aantal"]`."""
    for settings in ({}, {"domein": "HBO"}):
        kaarten = vaste_vragen(_VRAAG, settings)
        assert "termijn" in [k.slot for k in kaarten], settings
        assert all("aantal" not in _aanbevolen(k).lower() for k in kaarten), settings


def test_een_genoemde_termijn_ligt_vast_en_is_geen_periode():
    vraag = "Rendement na 5 jaar in het hbo"
    assert sleutels(vraag) == ["periode"]
    assert periode(Context(vraag)) is None
    [termijn] = [d for d in DIPLOMAS.dimensies if d.sleutel == "termijn"]
    assert termijn.bepaald(Context(vraag)) == RENDEMENT_5
    assert periode(Context("Rendement na 5 jaar in het hbo in 2023")) == ""
    assert periode(Context("Het rendement van de laatste 5 jaar")) == ""


def test_een_aantal_diplomas_vraagt_geen_termijn():
    assert "termijn" not in sleutels("Hoeveel diploma's in het hbo?")
    assert "termijn" not in sleutels("Wat is het aandeel gediplomeerden in het hbo?")


def test_een_vraag_krijgt_een_formulier():
    assert formulier.MAX_RONDES == 1


# ── #1333: de Uitgangspunt-regel na de keuze ──────────────────────────────────

_STAPPEN = [("search_catalog", '{"resultaten": []}')]
_COHORT = [("get_cbs_data", '{"data_key": "cbs:83282NED"}')]


def test_het_uitgangspunt_noemt_bij_ho_landelijk_en_de_populatie_van_de_cohorttabel():
    vraag = f"{_VRAAG} Termijn: {RENDEMENT_5} Periode: Laatste beschikbare jaar"
    regel = uitgangspunt(vraag, "Het rendement is 60%.", _COHORT)
    assert regel is not None and regel.startswith(KOP)
    assert "ho-rendement: landelijk, starters in het ho" in regel and "83282NED" in regel
    assert "bachelorstarters" not in regel


def test_het_uitgangspunt_noemt_bij_mbo_dat_het_diplomaresultaat_geen_rendement_van_starters_is():
    vraag = f"{_VRAAG} Diploma's: {DIPLOMARESULTAAT} Periode: Laatste beschikbare jaar"
    regel = uitgangspunt(vraag, "Het diplomaresultaat is 70%.", _STAPPEN)
    assert regel is not None
    assert "diplomaresultaat" in regel.lower() and "geen rendement van starters" in regel
    assert "bachelorstarters" not in regel


_RENDEMENT_MBO_STAP = [("get_rendement_mbo", '{"instelling": "Curio", "rendement_per_jaar": []}')]


def test_het_uitgangspunt_noemt_bij_de_mbo_maat_de_diplomas_na_3_jaar_per_eerstejaars():
    """#1336: na de keuze en de stap van get_rendement_mbo zegt de regel wat het cijfer is, niet dat het het
    diplomaresultaat is."""
    vraag = f"{_VRAAG} Diploma's: {RENDEMENT_MBO} Periode: Laatste beschikbare jaar"
    regel = uitgangspunt(vraag, "Bij Curio is het 0,62.", _RENDEMENT_MBO_STAP)
    assert regel is not None and regel.startswith(KOP)
    assert "diploma's na 3 jaar per eerstejaars" in regel and "geen cohortrendement" in regel
    assert "diplomaresultaat" not in regel.lower() and "geen rendement van starters" not in regel
    # "na 3 jaar" in het label is geen termijn van het ho-rendement.
    assert "ho-rendement" not in regel


def test_zonder_stap_van_get_rendement_mbo_noemt_het_uitgangspunt_de_mbo_maat_niet():
    vraag = f"{_VRAAG} Diploma's: {RENDEMENT_MBO}"
    regel = uitgangspunt(vraag, "Het diplomaresultaat is 70%.", _STAPPEN)
    assert regel is None or "per eerstejaars" not in regel


def test_de_systeemprompt_laadt_bij_de_mbo_maat_get_rendement_mbo():
    """#1336: de keuze komt als "Diploma's: <label>" in het gesprek; de prompt zegt bij dat label welke tool laadt."""
    prompt = (Path(__file__).parents[1] / "prompts" / "system.md").read_text(encoding="utf-8")
    [regel] = [r for r in prompt.splitlines() if r.startswith("**Rendement van een mbo-instelling:**")]
    assert f'"{RENDEMENT_MBO}"' in regel and "`get_rendement_mbo(instelling)`" in regel
    assert regel.index(RENDEMENT_MBO) < regel.index("`get_rendement_mbo(instelling)`")
    assert "diplomaresultaat, dan `get_mbo_indicatoren`" in regel


def test_een_aantal_diplomas_krijgt_geen_rendementsuitgangspunt():
    vraag = f"{_VRAAG} Diploma's: {AANTAL}"
    assert uitgangspunt(vraag, "Er waren 500 diploma's.", _STAPPEN) is None
    assert uitgangspunt("Hoeveel diploma's gaf het hbo?", "Er waren 500 diploma's.", _STAPPEN) is None


def test_zonder_toolstap_geen_rendementsuitgangspunt():
    assert uitgangspunt(f"{_VRAAG} Termijn: {RENDEMENT_5}", "Ik kan dat niet ophalen.", []) is None


# ── #1334: slagen en studiesucces zijn rendement ──────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten slagen bij ons?",
        "Wat is het studiesucces van onze instelling?",
        "Hoeveel studenten halen hun diploma?",
        "What is the study success of our institution?",
    ],
)
def test_slagen_en_studiesucces_zijn_rendement(vraag):
    assert profielnaam(vraag) == "diplomas"
    assert "termijn" in sleutels(vraag)


def test_uitgereikte_diplomas_blijven_een_aantal():
    vraag = "Hoeveel diploma's werden uitgereikt?"
    assert profielnaam(vraag) == "diplomas"
    assert "termijn" not in sleutels(vraag)
    assert "diploma_ho" not in sleutels(vraag)


def test_een_vraag_zonder_profiel_gaat_naar_het_model():
    vraag = "Hoe goed doen onze studenten het?"
    assert profielnaam(vraag) is None
    assert profielvragen(vraag) is None
    assert vaste_vragen(vraag) == []


# ── #1465: een vraag die de mbo-maat zelf noemt ───────────────────────────────

_MAAT_VRAGEN = [
    "Hoeveel diploma's na 3 jaar per eerstejaars heeft Albeda?",
    "Wat is het rendement per eerstejaars bij Albeda?",
]
_ALBEDA = {"instelling": "Albeda"}


@pytest.fixture
def albeda(monkeypatch):
    register = [*REGISTER, {"naam": "Albeda", "type": "mbo", "aliassen": []}]
    monkeypatch.setattr(scopevraag, "get_all", lambda: register)
    monkeypatch.setattr(instelling, "get_all", lambda: register)


@pytest.mark.parametrize("vraag", _MAAT_VRAGEN)
def test_de_mbo_maat_in_de_vraag_is_het_diplomaprofiel(vraag):
    assert profielnaam(vraag) == "diplomas"


@pytest.mark.parametrize(
    ("vraag", "profiel"),
    [
        ("Hoeveel eerstejaars had Albeda?", "instroom"),
        ("Hoeveel eerstejaars in het hbo?", "instroom"),
        ("Hoeveel eerstejaars vallen uit?", "uitval"),
        ("Hoeveel eerstejaars halen hun diploma?", "instroom"),
    ],
)
def test_eerstejaars_zonder_de_mbo_maat_blijft_instroom_of_uitval(vraag, profiel):
    assert profielnaam(vraag) == profiel


@pytest.mark.parametrize("vraag", _MAAT_VRAGEN)
def test_de_mbo_maat_in_de_vraag_legt_de_mbo_definitie_vast(vraag, albeda):
    kaarten = profielvragen(vraag, _ALBEDA)
    assert kaarten is not None
    assert "diploma_mbo" not in [k.slot for k in kaarten]
    assert "termijn" not in [k.slot for k in kaarten]
    assert diplomas._definitie_mbo(Context(vraag, _ALBEDA)) == RENDEMENT_MBO
    assert diplomas._definitie_mbo(Context(vraag, _ALBEDA)) != AANTAL


def test_de_mbo_maat_zonder_profiel_vraagt_geen_onderwijs():
    """De maat bestaat alleen voor het mbo: zonder profiel of sectorwoord ligt het onderwijs op mbo."""
    vraag = "Hoeveel diploma's na 3 jaar per eerstejaars?"
    assert profielnaam(vraag) == "diplomas"
    assert sleutels(vraag)[:1] != ["sector"]
    assert "diploma_mbo" not in sleutels(vraag)
    assert "diploma_ho" not in sleutels(vraag) and "termijn" not in sleutels(vraag)


@pytest.mark.parametrize("vraag", _MAAT_VRAGEN)
def test_het_uitgangspunt_volgt_ook_als_de_vraag_de_mbo_maat_zelf_noemt(vraag):
    delen = uitgangspunt_delen(vraag, _RENDEMENT_MBO_STAP)
    assert any("per instelling, geen cohortrendement" in deel for deel in delen)
    assert not any("ho-rendement" in deel for deel in delen)


def test_een_aantal_diplomas_krijgt_de_regel_van_de_mbo_maat_niet():
    delen = uitgangspunt_delen("Hoeveel diploma's heeft Albeda?", _RENDEMENT_MBO_STAP)
    assert not any("geen cohortrendement" in deel for deel in delen)
