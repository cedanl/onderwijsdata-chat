"""De beurt na het formulier uit code: de keuze legt de bron vast, code stuurt het model erheen (#1568, #1569, #1570).

Een optie op het formulier belooft een bron: "Eerstejaars ho" is DUO p02ho1ejrs zonder masters, "Ook masters" CBS
85422NED, een termijn bij het ho-rendement de CBS-cohorttabel die de optie noemt (`diplomas.cohorttabel`). Het model
koos daarna toch zelf. In de live meting van #1331 gaf "Eerstejaars ho" met "Landelijk" drie keer CBS met masters
(#1568), wisselde "rendement in het wo" tussen 83282NED en 83285NED (#1569), en riep het model met een hogeschool in het
profiel de mbo-tool `get_rendement_mbo` aan en eindigde het met de vraag of het het landelijke cijfer moest ophalen
(#1570).

Een zin in de prompt alleen is niet genoeg: het model kiest niet elke run hetzelfde. Daarom legt `route` in de beurt na
het formulier vast:

- `stuurtekst`: de beurtinstructie (agent/run.py, `_beurtcontext`): welke bron, met welke tool, en wat het antwoord wel
  en niet zegt;
- `geweigerd`: de CBS-tabellen die deze beurt niet laadt; een `get_cbs_data` ernaar loopt niet en het model krijgt de
  reden als toolresultaat (`weigering`, de `weiger` van de toolloop);
- `zonder_tools`: de tools die deze beurt niet in de toolset krijgt (de mbo-tools bij het ho-rendement).

Alleen na een formulier, en alleen bij een keuze die een bron vastlegt; anders None en blijft de beurt zoals ze was.
De keuze komt als data uit de sessie (`verduidelijkstaat.Keuzes`: per vraag van het formulier de gekozen labels), niet
als woord in de tekst. Alleen zonder die keuzes (een heropend gesprek, of een aanroep met alleen tekst) zoekt
`_keuze_uit_tekst` het label als woord in de vraag met haar keuzes.
"Ook masters" houdt CBS 85422NED: die route weigert niets. Bij "Eerstejaars ho" landelijk of per provincie telt de
beurt alleen het hbo of het wo als de vraag zelf één sector noemt ("instroom in het hbo"), anders hbo en wo samen.

Een mbo-maat per instelling (het diplomaresultaat, de diploma's na 3 jaar per eerstejaars) zonder mbo-instelling in de
vraag of het profiel geeft geen getal; de beurt vroeg dan welke instelling. Nu geeft ze het landelijke aantal
mbo-diploma's van CBS 85356NED, zegt ze in één zin dat de maat er alleen per instelling is, en krijgt ze de mbo-tools
per instelling niet.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass

from tools.schemas import (
    TOOL_GET_CBS_DATA,
    TOOL_GET_DUO_DATA,
    TOOL_GET_MAAT,
    TOOL_GET_MBO_INDICATOREN,
    TOOL_GET_RENDEMENT_MBO,
    TOOL_QUERY_DATA,
)

from .loop import ToolCall
from .telprofielen import bepaald, diplomas, instroom
from .telprofielen.motor import Context
from .verduidelijkstaat import Keuzes

logger = logging.getLogger(__name__)

# De CBS-tabellen met eerstejaars in het ho: per opleidingsfase (85422NED, bachelor en master) en per studierichting
# (85421NED). Beide tellen wie aan een master begint mee als eerstejaars in die fase; "Eerstejaars ho" belooft dat niet.
CBS_EERSTEJAARS = frozenset({"85422NED", "85421NED"})
_PER_INSTELLING = re.compile(r"\bper instelling\b", re.IGNORECASE)
_PER_PROVINCIE = re.compile(r"\bper provincie\b", re.IGNORECASE)
_TERMIJNEN = {diplomas.RENDEMENT_4: 4, diplomas.RENDEMENT_5: 5, diplomas.RENDEMENT_7: 7}
# Wat p02ho1ejrs telt, per sector van de vraag (None: hbo en wo samen).
_DEFINITIE_EERSTEJAARS = {
    None: "hoger onderwijs staat (wo alleen bachelor, hbo bachelor en associate degree, geen masters)",
    "hbo": "hbo staat (bachelor en associate degree, geen masters)",
    "wo": "wo staat (alleen bachelor, geen masters)",
}
# De mbo-maten per instelling: zonder mbo-instelling in de vraag of het profiel geven ze geen getal.
_MBO_PER_INSTELLING = (diplomas.DIPLOMARESULTAAT, diplomas.RENDEMENT_MBO)
# Het landelijke aantal mbo-diploma's: het getal dat er zonder instelling wel is.
CBS_MBO_DIPLOMAS = "85356NED"


@dataclass(frozen=True)
class Route:
    """Wat de keuze op het formulier vastlegt voor de beurt erna."""

    bron: str  # waar het hoofdgetal uit komt: een DUO-dataset of een CBS-tabel
    tools: tuple[str, ...]  # de tools die het hoofdgetal laden, in volgorde
    stuurtekst: str
    geweigerd: frozenset[str] = frozenset()  # CBS-tabellen die deze beurt niet laadt
    zonder_tools: frozenset[str] = frozenset()  # tools die deze beurt niet krijgt


def _gekozen(label: str, vraag: str) -> bool:
    """Staat dit optielabel als woord in de vraag met haar keuzes ("Eerstejaars ho" niet in "Eerstejaars hoger")?"""
    return re.search(rf"(?<!\w){re.escape(label)}(?!\w)", vraag) is not None


def _keuze_uit_tekst(labels: Iterable[str], vraag: str) -> str | None:
    """De terugval zonder keuzes als data (een heropend gesprek): het eerste label dat als woord in de vraag met haar
    keuzes staat."""
    return next((label for label in labels if _gekozen(label, vraag)), None)


def _keuze(ctx: Context, *labels: str) -> str | None:
    """Het eerste van `labels` dat de gebruiker op het formulier koos: uit de keuzes per vraag, of zonder die (een
    heropend gesprek) uit de tekst."""
    if ctx.keuzes is None:
        return _keuze_uit_tekst(labels, ctx.vraag)
    return ctx.keuzes.eerste(labels)


def _per_instelling(ctx: Context) -> bool:
    """Telt de vraag per instelling: een gekozen "Per instelling", of een ho-instelling in de vraag of het profiel."""
    if _PER_INSTELLING.search(ctx.vraag):
        return True
    return not _PER_PROVINCIE.search(ctx.vraag) and bool(bepaald.lees(ctx).instellingtypen & {"hbo", "wo"})


def _instroom(ctx: Context) -> Route | None:
    if _keuze(ctx, instroom.CBS_PER_FASE):
        return Route(
            "85422NED",
            (TOOL_GET_CBS_DATA,),
            f'De gebruiker koos op het formulier "{instroom.CBS_PER_FASE}": laad CBS 85422NED (eerstejaars per '
            "opleidingsfase, bachelor en master naast elkaar, alleen landelijk) en noem bachelor en master apart.",
        )
    if not _keuze(ctx, instroom.DUO_ERSTEJAARS):
        return None
    weigering = (
        "Laad geen CBS 85422NED of 85421NED: die tellen ook wie aan een master begint, en dat is de andere optie "
        f'("{instroom.CBS_PER_FASE}"). Zeg niet dat masters meetellen, ook niet onder Uitgangspunt.'
    )
    # Noemt de vraag zelf één sector ("instroom in het hbo"), dan telt alleen die; anders hbo en wo samen. Het label
    # "Hoger onderwijs (hbo en wo)" van de onderwijsvraag noemt beide.
    soorten = diplomas.ho_sectoren_in_vraag(ctx)
    sector = next(iter(soorten)) if len(soorten) == 1 else None
    kop = (
        f'De gebruiker koos op het formulier "{instroom.DUO_ERSTEJAARS}": DUO p02ho1ejrs, wie voor het eerst in het '
        f"{_DEFINITIE_EERSTEJAARS.get(sector, _DEFINITIE_EERSTEJAARS[None])}."
    )
    if _per_instelling(ctx):
        return Route(
            "p02ho1ejrs",
            (TOOL_GET_MAAT,),
            f"{kop} Laad het getal met `get_maat` (maat eerstejaars_ho) met de instelling uit de vraag of het profiel. "
            f"{weigering}",
            geweigerd=CBS_EERSTEJAARS,
        )
    waar = "per provincie van de instelling" if _PER_PROVINCIE.search(ctx.vraag) else "landelijk"
    if sector is None:
        bestanden, hoofdgetal = "een bestand van het hbo en een van het wo", "hbo en wo samen"
    else:
        bestanden, hoofdgetal = f"alleen het bestand van het {sector}", f"het {sector}, de sector van de vraag"
    return Route(
        "p02ho1ejrs",
        (TOOL_GET_DUO_DATA, TOOL_QUERY_DATA),
        f"{kop} Het getal is {waar} opgeteld: `get_maat` eerstejaars_ho telt alleen per instelling, dus laad "
        f"p02ho1ejrs met `get_duo_data` ({bestanden}) en tel met `query_data` op per STUDIEJAAR; het hoofdgetal is "
        f"{hoofdgetal}. {weigering}",
        geweigerd=CBS_EERSTEJAARS,
    )


def _rendement(ctx: Context) -> Route | None:
    """Een termijn bij het ho-rendement: de cohorttabel van het formulier, landelijk, ook met een instelling (#1570)."""
    if not diplomas.rendement_gevraagd(ctx):
        return None
    termijn = _keuze(ctx, *_TERMIJNEN)
    if termijn is None:
        return None
    tabel = diplomas.cohorttabel(ctx)
    populatie, diploma = diplomas.COHORTEN[tabel]
    andere = sorted(t for t in diplomas.COHORTEN if t != tabel)
    tekst = (
        f'De gebruiker koos op het formulier "{termijn}": het ho-rendement, landelijk, uit CBS-cohorttabel {tabel} '
        f"({populatie}; wie na {_TERMIJNEN[termijn]} jaar een {diploma} heeft). Laad die tabel met `get_cbs_data`, "
        f"peilmoment {_TERMIJNEN[termijn]} jaar na het startjaar, en geef het cijfer in dit antwoord. Laad geen andere "
        f"cohorttabel ({' of '.join(andere)}). "
    )
    lezing = bepaald.lees(ctx)
    if lezing.instellingtypen or lezing.instelling_in_profiel:
        tekst += (
            "Er is geen rendement per instelling (DUO volgt geen studenten): zeg dat in één zin en geef het landelijke "
            "cijfer. "
        )
    tekst += (
        "Vraag niet of je het cijfer moet ophalen: de keuze is gemaakt, er komt geen tweede vraag. `get_rendement_mbo` "
        "en `get_mbo_indicatoren` zijn mbo-maten en horen niet bij het ho-rendement."
    )
    return Route(
        tabel,
        (TOOL_GET_CBS_DATA,),
        tekst,
        geweigerd=frozenset(andere),
        zonder_tools=frozenset({TOOL_GET_RENDEMENT_MBO, TOOL_GET_MBO_INDICATOREN}),
    )


def _mbo_zonder_instelling(ctx: Context) -> Route | None:
    """Een mbo-maat per instelling (het diplomaresultaat, de diploma's na 3 jaar per eerstejaars) zonder mbo-instelling
    in de vraag of het profiel: een landelijk getal, geen wedervraag. Een landelijk cijfer van die maten is er niet (DUO
    geeft ze per instelling, de mbo-cohorttabellen van CBS zijn gearchiveerd): de beurt zegt dat en geeft het
    landelijke aantal mbo-diploma's van CBS."""
    gekozen = _keuze(ctx, *_MBO_PER_INSTELLING)
    if gekozen is None or diplomas.met_mbo_instelling(ctx):
        return None
    return Route(
        CBS_MBO_DIPLOMAS,
        (TOOL_GET_CBS_DATA,),
        f'De gebruiker koos op het formulier "{gekozen}", een maat per mbo-instelling, maar de vraag en het profiel '
        "noemen geen mbo-instelling. Een landelijk cijfer van die maat is er niet: DUO geeft haar per instelling, en de "
        "mbo-cohorttabellen van CBS zijn gearchiveerd. Zeg dat in één zin, en geef het landelijke aantal "
        f"mbo-diploma's uit CBS {CBS_MBO_DIPLOMAS} (laad die tabel met `get_cbs_data`) in de gekozen periode, als "
        "aantal en niet als rendement. Vraag niet welke instelling: de keuze is gemaakt, er komt geen tweede vraag. "
        "Zeg in één zin dat het cijfer per instelling er komt met een mbo-instelling in het profiel of in de vraag.",
        zonder_tools=frozenset({TOOL_GET_RENDEMENT_MBO, TOOL_GET_MBO_INDICATOREN}),
    )


def route(vraag: str, settings: dict | None = None, keuzes: Keuzes | None = None) -> Route | None:
    """De route van de beurt na het formulier: `vraag` is de vraag met de gekozen opties (`Beurtvraag.met_keuzes`),
    `keuzes` de keuzes als data (`Beurtvraag.formulierkeuzes`); zonder die leest de route de keuze in `vraag`.

    None als de keuze geen bron vastlegt. Het register kan over het netwerk laden (de instelling in het profiel): roep
    dit niet op de event loop aan."""
    ctx = Context(vraag, settings or {}, keuzes=keuzes)
    return _rendement(ctx) or _mbo_zonder_instelling(ctx) or _instroom(ctx)


def _tabel(call: ToolCall) -> str:
    waarde = (call.args or {}).get("dataset_id")
    return str(waarde or "").strip().removeprefix("cbs:").upper()


def weigering(r: Route | None, call: ToolCall) -> str | None:
    """De melding voor een aanroep die deze route niet laadt; None als ze mag lopen."""
    if r is None or call.name != TOOL_GET_CBS_DATA or call.args is None:
        return None
    tabel = _tabel(call)
    if tabel not in r.geweigerd:
        return None
    logger.info("FORMULIERROUTE geweigerd  tabel=%s  route=%s", tabel, r.bron)
    return (
        f"Geweigerd: de gebruiker koos op het formulier de bron {r.bron}, niet CBS {tabel}. Laad {r.bron} zoals de "
        "beurtinstructie zegt en antwoord daarmee."
    )
