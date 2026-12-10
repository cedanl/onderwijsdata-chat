"""De regel "Niet meegeteld:" bij een antwoord, uit code (#743): onder de kernzin en het Uitgangspunt (#1536).

Op "Wat is de instroom van de HvA?" telde het antwoord de eerstejaars in het hoger onderwijs (DUO p02ho1ejrs), en
pas na doorvragen bleek dat de masters ontbraken. Dat stond wel in de teldefinitie onder het antwoord, maar midden in
een lange DUO-alinea. Hier staat per telling in één regel wat er níét in zit, direct onder het Uitgangspunt (#620).
Alleen wat de teldefinitie van DUO zelf uitsluit; test_niet_meegeteld leest dat na in de catalogus. Noemt de beurt
meer dan één bron (twee DUO-tellingen, of DUO naast bv. CBS), dan noemt de regel bij elke uitsluiting haar dataset.
De regel is altijd Nederlands; de taal van het antwoord eronder komt uit de tekst zonder haar (`zonder_regel`).
"""

import re

from tools import store
from tools.catalog import bron_naam

from .selectie import data_keys

KOP = "**Niet meegeteld:**"
# De regel in een antwoord: de kop en de rest van haar alinea.
_REGEL = re.compile(r"^[ \t]*\*\*Niet meegeteld:\*\*[^\n]*(?:\n(?![ \t]*(?:\n|\Z))[^\n]*)*\n*", re.MULTILINE)

NIET_MEEGETELD: dict[str, str] = {
    "p01hoinges": "een tweede inschrijving van dezelfde student (alleen de hoofdinschrijving telt), en opleidingen aan "
    "aangewezen instellingen",
    "p02ho1ejrs": "wie eerder in het hoger onderwijs stond ingeschreven, dus ook wie na een Nederlandse bachelor "
    "aan een master begint; hbo-masters; opleidingen aan aangewezen instellingen",
    "p04hogdipl": "propedeuse-, postinitiële en uitwisselingsdiploma's",
}


def regel(tool_results: list[str]) -> str | None:
    """De regel voor de DUO-tellingen van deze beurt die iets uitsluiten; None als er geen is."""
    datasets: list[str] = []
    andere_bron = False
    for key in data_keys(tool_results):
        known = store.meta(key)
        if known is None:
            continue
        if known.bron != "duo":
            andere_bron = True
        elif known.dataset in NIET_MEEGETELD and known.dataset not in datasets:
            datasets.append(known.dataset)
    if not datasets:
        return None
    if len(datasets) == 1 and not andere_bron:
        return f"{KOP} {NIET_MEEGETELD[datasets[0]]}."
    # Meer bronnen in de beurt (#1407): de regel zegt bij welke telling de uitsluiting hoort.
    return f"{KOP} " + "; ".join(f"DUO {bron_naam(d)}: {NIET_MEEGETELD[d]}" for d in datasets) + "."


def met_niet_meegeteld(tekst: str, tool_results: list[str]) -> str:
    """Het antwoord met de regel ervoor, als de telling iets uitsluit."""
    gevonden = regel(tool_results) if tekst.strip() else None
    return f"{gevonden}\n\n{tekst}" if gevonden else tekst


def zonder_regel(tekst: str) -> str:
    """De tekst zonder de regel "Niet meegeteld:" (kop tot het einde van haar alinea): wat het model schreef."""
    return _REGEL.sub("", tekst)
