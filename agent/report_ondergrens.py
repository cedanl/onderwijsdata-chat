"""Een getal dat in het gesprek een ondergrens was, staat ook in het rapport met "ten minste" (#1482).

De chat zet "ten minste" (zin) of "≥" (tabelcel) bij een totaal met een onderdrukte cel (#1438). Het rapportmodel
nam die getallen over als exacte aantallen: "de instroom daalde van 46 naar 20" waar de chat "≥ 46" en "≥ 20" toonde.
Code zet het teken nu ook in de rapporttekst, met dezelfde binding per getal (`ondergrenstekst.met_ondergrens`) op de
stappen van de rapportrun en het rekenbewijs van het gesprek, en ook bij een getal onder 1.000.

Alleen de modeltekst krijgt het: de conclusie, wat het rapport beantwoordt en de toelichting bij een figuur. De titel,
de onderzoeksvraag, de definities, de bronnen en het voorbehoud uit code blijven zoals ze zijn. De stap draait na de
getalcontrole: het getal zelf verandert niet, alleen wat ervoor staat. Een Engelse tekst krijgt geen teken, zoals in de
chat.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from agent.antwoordtaal import taal
from agent.ondergrenstekst import met_ondergrens

if TYPE_CHECKING:
    from agent.report import ReportSpec


def _tekst(tekst, tool_results: list[str]):
    """Een tekst met het teken bij elke ondergrens; geen tekst of een Engelse tekst blijft zoals hij is."""
    if not isinstance(tekst, str) or not tekst or taal(tekst) == "en":
        return tekst
    return met_ondergrens(tekst, tool_results, ook_klein=True)


def met_ondergrenzen(spec: ReportSpec, tool_results: list[str]) -> ReportSpec:
    """`spec` met "ten minste" of "≥" bij elk getal in de modeltekst dat in `tool_results` een ondergrens is."""
    if not tool_results:
        return spec
    spec.conclusie = _tekst(spec.conclusie, tool_results)
    if isinstance(spec.beantwoordt, list):
        spec.beantwoordt = [_tekst(item, tool_results) for item in spec.beantwoordt]
    for visualisatie in spec.visualisaties:
        visualisatie["toelichting"] = _tekst(visualisatie.get("toelichting"), tool_results)
    return spec
