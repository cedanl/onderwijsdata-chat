"""Vaste teksten die elke gebruiker ziet, houden zich aan B1: geen zin boven 25 woorden (#1139, #1426).

Een zin eindigt op `.`, `;` of `:` gevolgd door een hoofdletter; woorden telt `split()`. Dezelfde splitsing staat in
frontend/src/__tests__/zinslengteVasteTeksten.test.js voor de teksten in de frontend.
"""

import re

import pytest

from data import sbi_koppeling
from tools import financien

MAX_WOORDEN = 25
_ZINSGRENS = re.compile(r"(?<=[.;:])\s+(?=[A-ZÀ-ÖØ-Þ])")


def zinnen(tekst: str) -> list[str]:
    return [z for z in _ZINSGRENS.split(tekst.strip()) if z]


def te_lang(tekst: str) -> list[tuple[int, str]]:
    return [(len(z.split()), z) for z in zinnen(tekst) if len(z.split()) > MAX_WOORDEN]


def test_de_splitsing_knipt_op_punt_puntkomma_en_dubbele_punt_voor_een_hoofdletter():
    assert zinnen("Een zin. Twee; Drie: Vier: vijf; zes.") == ["Een zin.", "Twee;", "Drie:", "Vier: vijf; zes."]
    assert te_lang(" ".join(["woord"] * 26) + ".") == [(26, " ".join(["woord"] * 26) + ".")]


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
