from pathlib import Path

from core.config import SEARCH_CATALOG_LIMIT, run_analysis_toegestaan
from core.profiel import normaliseer_profiel
from data.instellingen import HOOFDVESTIGING, REGIO_VIA_LOCATIES, instellingsprofiel

_PROMPT_DIR = Path(__file__).parent

# Zonder run_analysis (RUN_ANALYSIS_ENABLED uit, #1704) noemt de prompt de tool niet: elke passage die haar noemt, met
# wat er dan staat. system.md zelf blijft gelijk, zodat de prompthash met de tool aan niet verandert (agent/manifest.py).
_ZONDER_RUN_ANALYSIS = (
    ("ook niet met `query_data` of `run_analysis`;", "ook niet met `query_data`;"),
    (
        'Schrijf geen eigen `merge` of `how="left"` in `run_analysis`, en filter vóór de koppeling',
        "Filter vóór de koppeling",
    ),
    (" Gebruik `run_analysis` met een kort pandas script alleen voor wat niet met `group_by`/`aggregate` kan.", ""),
    ("(via `query_data` met filters of `run_analysis`)", "(via `query_data` met filters)"),
    (
        " Teken een sankey met `create_plot`, niet met eigen Plotly-code in `run_analysis`.",
        " Teken een sankey met `create_plot`.",
    ),
    (
        "> - `run_analysis(data_key=..., code=...)` voor complexe berekeningen, afgeleide variabelen of transformaties"
        " die niet met group_by/aggregate kunnen.\n"
        ">   Gebruik `df` (het DataFrame uit data_key) en `store_get('key')` met een letterlijke key voor extra datasets."
        " Het script draait afgeschermd: geen imports, bestanden of netwerk. **Kopieer nooit data handmatig in je code**"
        " — lees altijd via `df` of `store_get`.\n"
        ">   Het resultaat (list of DataFrame) wordt automatisch opgeslagen met een `data_key` die je kunt doorpassen.\n",
        "",
    ),
)


def zonder_run_analysis(tekst: str) -> str:
    """De prompt zonder run_analysis. Een regel die de tool nog noemt (een nieuwe passage zonder vervanging hierboven)
    valt weg: het model hoort geen tool te zien die het niet heeft. tests/test_run_analysis_vlag.py meldt zo'n regel."""
    for oud, nieuw in _ZONDER_RUN_ANALYSIS:
        tekst = tekst.replace(oud, nieuw)
    return "\n".join(regel for regel in tekst.split("\n") if "run_analysis" not in regel)


def systeemprompt(met_run_analysis: bool = True) -> str:
    """De systeemprompt uit system.md; limieten komen uit de code, zodat prompt en afdwinging niet uit elkaar lopen (#52)."""
    tekst = (_PROMPT_DIR / "system.md").read_text().replace("{ZOEKLIMIET}", str(SEARCH_CATALOG_LIMIT))
    return tekst if met_run_analysis else zonder_run_analysis(tekst)


SYSTEM_PROMPT = systeemprompt(run_analysis_toegestaan())


def _instellingsgegevens(instelling: str) -> str | None:
    """Sector en regio van de profielinstelling uit de code, zodat het model geen provincie kiest (#448)."""
    profiel = instellingsprofiel(instelling)
    if profiel is None:
        return None
    delen = [f"sector **{profiel['sector']}**", f"instellingscode {profiel['instellingscode']}"]
    regio = [f"{niveau} **{profiel[niveau]}**" for niveau in ("provincie", "arbeidsmarktregio") if profiel[niveau]]
    regel = "- Instellingsgegevens (DUO-instellingsadres): " + ", ".join(delen + regio) + "."
    if regio:
        regel += (
            " Bij 'mijn regio': gebruik deze provincie of arbeidsmarktregio, wat de bron kent, en noem dat niveau"
            " in je antwoord."
        )
    if regio and profiel["sector"] == "mbo":
        regel += f" {HOOFDVESTIGING} {REGIO_VIA_LOCATIES}"
    if profiel["sector"] in ("hbo", "wo"):
        regel += (
            " In DUO-hbo/wo zijn `PROVINCIENAAM`/`GEMEENTENAAM` de vestiging van de instelling, niet de woonplaats"
            " van de student."
        )
    return regel


def build_persona_block(settings: dict) -> str:
    """Het profielblok van de systeemprompt, alleen uit vaste, bekende waarden (#1020)."""
    profiel = normaliseer_profiel(settings)
    lines = []
    if rol := profiel.get("functie"):
        lines.append(f"- Gebruikersrol: **{rol}** — stem taalgebruik en diepte van uitleg hierop af.")
    if domein := profiel.get("domein"):
        lines.append(
            f"- Domein: **{domein}** — prioriteer datasets en voorbeelden uit dit domein. Sla de scope-vraag naar de sector (hbo, wo of mbo) over als {domein} die al bepaalt."
        )
    if instelling := profiel.get("instelling"):
        lines.append(
            f"- Instelling: **{instelling}** — dit is de instelling van de gebruiker. Gebruik deze naam bij vragen over 'mijn instelling' en sla de scope-vraag naar instellingsnaam over."
        )
        if gegevens := _instellingsgegevens(instelling):
            lines.append(gegevens)
    if not lines:
        return ""
    return "\n\n## Gebruikersprofiel\n" + "\n".join(lines)
