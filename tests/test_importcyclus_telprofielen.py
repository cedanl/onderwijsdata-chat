"""Geen importcyclus tussen de scopevraag en de telvraagprofielen (#1686).

De telprofielen gebruiken `Kaart`, het register en de eigennaam uit agent/scopevraag.py; de scopevraag las de soorten
onderwijs van het profiel met een luie import uit `telprofielen.bepaald` terug. Die cyclus zag geen enkele test, want
een import binnen een functie draait pas bij aanroep. Nu leest de scopevraag die soorten zelf (`soorten_van_profiel`,
`soorten_in_vraag`) en leunt `bepaald` daarop: de afhankelijkheid gaat één kant op.

De graaf is die van tests/test_importcyclus.py (AST: ook imports binnen een functie, relatief omgerekend), beperkt tot
de modules van `agent/`. Buiten `agent/` hangt bijna alles samen via de toolregistratie in `tools/__init__.py`; dat is
een andere zaak dan deze twee modules.
"""

from __future__ import annotations

import tests.test_importcyclus as importcyclus

SCOPEVRAAG = "agent.scopevraag"


def _is_agent(module: str) -> bool:
    return module == "agent" or module.startswith("agent.")


def _is_telprofielen(module: str) -> bool:
    return module == "agent.telprofielen" or module.startswith("agent.telprofielen.")


def agentgraaf() -> dict[str, set[str]]:
    """De importgraaf van `agent/`: per module de modules van `agent/` die ze importeert, ook lui."""
    graaf = importcyclus.importgraaf()
    return {m: {d for d in doelen if _is_agent(d)} for m, doelen in graaf.items() if _is_agent(m)}


def cycli_met_scopevraag(graaf: dict[str, set[str]]) -> list[str]:
    """Per cyclus met de scopevraag en een telprofielmodule de kortste weg, als 'a -> b -> a'."""
    return [
        " -> ".join(importcyclus.kortste_cyclus(graaf, SCOPEVRAAG, set(component)))
        for component in importcyclus.cycli(graaf)
        if SCOPEVRAAG in component and any(map(_is_telprofielen, component))
    ]


def test_de_scopevraag_importeert_geen_telprofiel_ook_niet_lui():
    assert sorted(filter(_is_telprofielen, agentgraaf()[SCOPEVRAAG])) == []


def test_geen_cyclus_tussen_scopevraag_en_telprofielen():
    graaf = agentgraaf()
    assert any(_is_telprofielen(m) for m in graaf)
    assert cycli_met_scopevraag(graaf) == []


def test_de_cyclustest_ziet_de_luie_import_van_vroeger():
    graaf = {
        SCOPEVRAAG: {"agent.interpretatie", "agent.telprofielen.bepaald"},
        "agent.interpretatie": set(),
        "agent.telprofielen.bepaald": {SCOPEVRAAG, "agent.telprofielen.motor"},
        "agent.telprofielen.motor": {SCOPEVRAAG},
    }
    assert cycli_met_scopevraag(graaf) == ["agent.scopevraag -> agent.telprofielen.bepaald -> agent.scopevraag"]

    graaf[SCOPEVRAAG] = {"agent.interpretatie"}
    assert cycli_met_scopevraag(graaf) == []
