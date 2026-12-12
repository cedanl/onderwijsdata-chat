"""Vaste teksten die elke gebruiker ziet, houden zich aan B1: geen zin boven 25 woorden (#1139, #1426, #1578).

Elke regel is een eigen blok (een alinea of een opsommingspunt, zonder het `-` ervoor), zoals privacyPage.test.js per
alinea en opsommingspunt telt. Binnen een regel eindigt een zin op `.`, `!`, `?`, `;` of `:` gevolgd door een
hoofdletter; woorden telt `split()`. Dezelfde splitsing staat in frontend/src/__tests__/zinslengteVasteTeksten.test.js
voor de teksten in de frontend.
"""

import re

import pytest

from agent import probleem, vaste_antwoorden
from data import sbi_koppeling
from tools import financien, terugrekenen

MAX_WOORDEN = 25
_ZINSGRENS = re.compile(r"(?<=[.!?;:])\s+(?=[A-ZÀ-ÖØ-Þ])")
_OPSOMMINGSTEKEN = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+")


def zinnen(tekst: str) -> list[str]:
    regels = (_OPSOMMINGSTEKEN.sub("", regel).strip() for regel in tekst.strip().splitlines())
    return [z for regel in regels if regel for z in _ZINSGRENS.split(regel) if z]


def te_lang(tekst: str) -> list[tuple[int, str]]:
    return [(len(z.split()), z) for z in zinnen(tekst) if len(z.split()) > MAX_WOORDEN]


def test_de_splitsing_knipt_op_punt_puntkomma_en_dubbele_punt_voor_een_hoofdletter():
    assert zinnen("Een zin. Twee; Drie: Vier: vijf; zes.") == ["Een zin.", "Twee;", "Drie:", "Vier: vijf; zes."]
    assert te_lang(" ".join(["woord"] * 26) + ".") == [(26, " ".join(["woord"] * 26) + ".")]


def test_de_splitsing_telt_elke_regel_en_elk_opsommingspunt_apart():
    assert zinnen("Vragen die wel kunnen:\n- Hoeveel? Echt!\n- Welke?\n\nKlaar.") == [
        "Vragen die wel kunnen:",
        "Hoeveel?",
        "Echt!",
        "Welke?",
        "Klaar.",
    ]


# De vaste antwoorden uit code (#1578): alle publieke tekstconstanten, de melding van het terugrekenen en de melding
# als de controle niet op tijd klaar was.
VASTE_ANTWOORDEN = {
    naam: waarde for naam, waarde in vars(vaste_antwoorden).items() if naam.isupper() and isinstance(waarde, str)
} | {"terugrekenen.MELDING": terugrekenen.MELDING, "probleem.niet_op_tijd": probleem.niet_op_tijd().melding}


def test_de_vaste_antwoorden_zijn_er_allemaal():
    assert {
        "SENTINEL_ANTWOORD",
        "WEIGER_ANTWOORD",
        "TERUGREKEN_ANTWOORD",
        "PERSOON_ANTWOORD",
        "VO_ANTWOORD",
        "SCOPE_UITLEG",
        "SCOPE_UITLEG_ALLE_NIVEAUS",
        "HO_UITVAL_ANTWOORD",
    } <= set(VASTE_ANTWOORDEN)


@pytest.mark.parametrize("naam", sorted(VASTE_ANTWOORDEN))
def test_de_vaste_antwoorden_blijven_onder_de_grens(naam):
    assert te_lang(VASTE_ANTWOORDEN[naam]) == []


@pytest.mark.parametrize("tekst", financien.VOORBEHOUDEN)
def test_voorbehouden_van_de_financien_blijven_onder_de_grens(tekst):
    assert te_lang(tekst) == []


def test_de_variantmelding_blijft_onder_de_grens():
    reeks = [
        {"variant": "geconsolideerd", "verslagjaar": 2021},
        {"variant": "geconsolideerd", "verslagjaar": 2022},
        {"variant": "enkelvoudig", "verslagjaar": 2023},
        {"variant": "geconsolideerd", "verslagjaar": 2024},
        {"variant": "enkelvoudig", "verslagjaar": 2025},
    ]
    melding = financien._variantwissel(reeks)

    assert melding and melding.startswith("De variant wisselt binnen de reeks (geconsolideerd 2021-2022, enkelvoudig")
    assert "kan door de variant komen" in melding
    assert te_lang(melding) == []


def test_de_herkomst_van_de_koppeltabel_blijft_onder_de_grens():
    assert te_lang(sbi_koppeling.HERKOMST) == []
