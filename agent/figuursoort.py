"""Het grafiektype per figuur in het rapportvenster (#996).

In de checklist (#993) kiest de gebruiker per figuur een ander grafiektype dat bij haar data past. Welke typen passen
en welk de voorkeur heeft, zegt één regel in code (`tools.plot.grafiekregel`), dezelfde die `chart_type="auto"` in de
chat volgt. De checklist (`velden`) en de controle van de keuze (`rapportselectie.kies`) lezen haar hier, zodat ze
het eens zijn. Een ander type tekent de server opnieuw uit de eigen stap (`herteken`): dezelfde key en kolommen, alleen
het type anders, en bij sankey of kaart naar staven de assen die daarbij horen. De argumenten komen uit code, nooit
van de client.

**Het type uit de chat** (`soort`) is wat de server tekende: vastgelegd in de stap (`figuurstappen.leg_vast`), anders
wat de argumenten zeggen (een expliciet type, of `auto` op de data in de store). Dat is de standaard in het venster:
wie niets verandert, krijgt dezelfde figuur als in de chat.

**Geen keuze** (`opties` leeg, "Vaste figuur uit het gesprek"): een figuur van `run_analysis` (haar kolommen staan in
het script), een figuur met minder dan twee passende typen, en een figuur waarvan het type uit de chat niet bij de
passende hoort (een spreidingsdiagram, een histogram, een expliciete taart op een tijd-as).

**Zonder data in de store** (een heropend gesprek) is het aantal taartpunten onbekend: dan geen taart, tenzij de chat
er een tekende.
"""

from __future__ import annotations

from tools import store
from tools.plot import GRAFIEKLABELS, Grafiekkeuze, grafiekregel, taartpunten
from tools.schemas import TOOL_CREATE_CHOROPLETH_MAP, TOOL_CREATE_PLOT

KAART = "kaart"
_STROOM = ("source", "target", "value")


class GeenOptie(ValueError):
    """Een grafiektype dat niet bij de figuur past; `kies` laat het niet door, dit is de waarborg erachter."""


def _tekst(waarde: object) -> str:
    return waarde if isinstance(waarde, str) else ""


def _kolomwaarden(arguments: dict, kolom: str) -> list[dict] | None:
    """De verschillende waarden van één kolom van de data van de stap, als rijen; None als de data niet in de store is.

    Alleen lezen (`store.gezien`): de checklist beschrijft, ze haalt geen key naar voren en laat er geen verlopen."""
    key = _tekst(arguments.get("data_key"))
    data = store.gezien(store.canoniek(key)) if key else None
    if data is None or not hasattr(data, "columns"):
        return None
    if kolom not in data.columns:
        return [{}]  # zoals create_plot een ontbrekende kolom leest: overal leeg, één waarde
    return data[[kolom]].drop_duplicates().to_dict(orient="records")


def _is_stroom(arguments: dict) -> bool:
    return all(_tekst(arguments.get(k)) for k in _STROOM)


def keuze(stap: dict) -> tuple[str | None, Grafiekkeuze | None]:
    """Het type uit de chat en de passende typen van een stap; (None, None) bij een script of iets anders."""
    tool, arguments = stap.get("tool"), stap.get("arguments")
    if not isinstance(arguments, dict):
        return None, None
    if tool == TOOL_CREATE_CHOROPLETH_MAP:
        return KAART, grafiekregel("", None, kaart=True)
    if tool != TOOL_CREATE_PLOT:
        return None, None
    x, color_by = _tekst(arguments.get("x")), _tekst(arguments.get("color_by")) or None
    is_share = arguments.get("is_share") is True
    gevraagd = _tekst(arguments.get("chart_type")) or "auto"
    getekend = _tekst(stap.get("soort")) or (gevraagd if gevraagd != "auto" else None)
    rijen = _kolomwaarden(arguments, color_by if color_by and color_by != x else x)
    # Zonder data: een taart die de chat tekende, paste; anders is niet te zeggen of ze past.
    zonder_data = 1 if getekend == "pie" else None
    punten = taartpunten(rijen, x, color_by) if rijen is not None else zonder_data
    regel = grafiekregel(x, punten, is_share, stroom=_is_stroom(arguments))
    # `auto` zonder vastgelegd type: wat create_plot tekende, is de aanbeveling zonder stromen (auto tekent geen sankey).
    return getekend or grafiekregel(x, punten, is_share).aanbevolen, regel


def opties(stap: dict) -> tuple[str, ...]:
    """De typen waaruit de gebruiker kiest; leeg als er niets te kiezen is (zie boven)."""
    soort, regel = keuze(stap)
    if regel is None or soort not in regel.opties or len(regel.opties) < 2:
        return ()
    return regel.opties


def velden(stap: dict) -> dict:
    """De velden van een figuur in de checklist: `soort` (uit de chat), `opties` met hun naam, en `aanbevolen` met
    de reden; zonder keuze `opties` leeg en `aanbevolen` None."""
    soort, regel = keuze(stap)
    passend = opties(stap)
    return {
        "soort": soort,
        "opties": [{"soort": s, "label": GRAFIEKLABELS[s]} for s in passend],
        "aanbevolen": {"soort": regel.aanbevolen, "reden": regel.reden} if regel is not None and passend else None,
    }


def herteken(stap: dict, soort: str) -> dict:
    """De stap met een ander grafiektype, voor `tools.dispatch`: dezelfde key, titel en kolommen.

    Het type uit de chat geeft de stap zelf terug. Sankey naar staven: de bestemming op de as, de waarde als lengte en
    de herkomst als kleur als er meer dan één is. Kaart naar staven: de regio op de as, de waarde als lengte. Een type
    dat niet past, geeft `GeenOptie`.
    """
    uit_de_chat, _ = keuze(stap)
    if soort == uit_de_chat:
        return stap
    if soort not in opties(stap):
        raise GeenOptie(soort)
    arguments = stap["arguments"]
    vast = {k: arguments[k] for k in ("data_key", "title") if k in arguments}
    if stap["tool"] == TOOL_CREATE_CHOROPLETH_MAP:
        nieuw = {**vast, "chart_type": soort, "x": arguments.get("location_col"), "y": arguments.get("value_col")}
        return {**stap, "tool": TOOL_CREATE_PLOT, "arguments": nieuw}
    if _is_stroom(arguments) and soort != "sankey":
        nieuw = {**vast, "chart_type": soort, "x": arguments["target"], "y": arguments["value"]}
        herkomsten = _kolomwaarden(arguments, arguments["source"])
        if herkomsten is not None and len(herkomsten) > 1:
            nieuw["color_by"] = arguments["source"]
        return {**stap, "arguments": nieuw}
    return {**stap, "arguments": {**arguments, "chart_type": soort}}
