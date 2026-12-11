"""Een ROA-antwoord noemt alleen de typering van ROA en geeft geen eigen oordeel (#1611).

Bij "Hoe is de baankans na mbo 4 verpleegkunde?" opende het antwoord met "De baankansen zijn goed" naast ROA's
ITA-typering "redelijk", en heette de prognose "gemiddeld" terwijl dat woord bij het aantal baanopeningen hoort. De
app leidt zelf geen oordeel af (#1500, #1541): de prompt zegt dat in de ROA-sectie.
"""

import re
from pathlib import Path

_PROMPT = (Path(__file__).resolve().parent.parent / "prompts" / "system.md").read_text(encoding="utf-8")


def _hoe_gebruiken() -> str:
    """De regels onder "Hoe gebruiken" van de sectie over vacatures en ROA."""
    sectie = re.search(r"^## Arbeidsmarkt-proxy: vacatures en ROA$(.*?)^## ", _PROMPT, flags=re.MULTILINE | re.DOTALL)
    assert sectie, "geen sectie 'Arbeidsmarkt-proxy: vacatures en ROA'"
    deel = sectie.group(1).split("**Hoe gebruiken:**", 1)
    assert len(deel) == 2, "geen 'Hoe gebruiken' in de ROA-sectie"
    return deel[1].split("**Beperkingen:**", 1)[0]


def _regel(*woorden: str) -> str:
    return next((r for r in _hoe_gebruiken().splitlines() if r.startswith("- ") and all(w in r for w in woorden)), "")


def test_een_roa_antwoord_noemt_alleen_de_ita_typering_met_roa_en_editie():
    regel = _regel("ITA", "eigen oordeel")
    assert regel, "geen regel over de ITA-typering en een eigen oordeel bij ROA"
    assert "ROA" in regel and "editie" in regel
    assert "redelijk" in regel
    assert "`ITA toekomstige arbeidsmarktsituatie in 2030`" in regel and "`typering`" in regel


def test_geen_eigen_waardering_ook_niet_in_de_eerste_zin():
    regel = _regel("ITA", "eigen oordeel")
    for woord in ('"goed"', '"slecht"', '"gunstig"'):
        assert woord in regel, woord
    assert "niet als ROA-typering in het resultaat staat" in regel
    assert "ook niet in de eerste zin" in regel


def test_gemiddeld_hoort_bij_baanopeningen_of_instroom_niet_bij_het_perspectief():
    regel = _regel('"gemiddeld"', "baanopeningen")
    assert regel, "geen regel over 'gemiddeld' bij de baanopeningen"
    assert "instroom" in regel
    assert "`verwachte baanopeningen tot 2030`" in regel
    assert "`verwachte instroom van schoolverlaters tot 2030`" in regel
    assert "nooit bij de prognose of het perspectief" in regel
    assert "zoals ROA het typeert" in regel
