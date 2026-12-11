"""Welke getallen in een run_analysis-uitkomst niet van de data afhangen (CH-27, #432).

Een script kan een getal typen, het uit eigen constanten laten uitrekenen of via een
variabele doorgeven, en df alleen schijnbaar lezen (`a = 987650; result = a + 4 + len(df) * 0`).
Een lijst van getypte constanten vangt dat niet: dat is een wedloop met elke nieuwe vorm.
Wat het script met de data doet, laat zich wel meten: draai het nog twee keer op verstoorde
invoer. Een getal dat in beide herhalingen terugkomt en zelf niet in de invoer staat, hangt
niet van de data af en is geen bewijs.

- waarden: elke numerieke cel maal een eigen factor (2, 3, 4, ...), zodat sommen, verschillen
  en verhoudingen tussen cellen veranderen; een jaarkolom niet, want een jaar is een selectie (#976),
  en een code- of sleutelkolom (OPLEIDINGSCODE_ACTUEEL, GEMEENTENUMMER, croho, ID) ook niet, want een
  code wijst iets aan en een filter erop moet in de herhaling dezelfde rijen geven (#1477);
- rijen: één rij erbij (een kopie van de laatste met gewijzigde tekst), zodat tellingen en
  aantallen unieke waarden veranderen.

De vergelijking gaat per plek, niet als verzameling over de hele uitkomst (#1475): een getal is vast als het
in elke herhaling op dezelfde plek terugkomt (dezelfde sleutel; in een lijst dezelfde rij, gevonden op haar
labels, of anders dezelfde index bij een even lange lijst). Een afgerond percentage dat in de herhaling
toevallig in een andere rij staat, is dus geen constante. Een rij zonder tegenhanger (een top-n of sortering
gaf in de herhaling andere rijen) telt een getal alleen als vast als het in die kolom in elke rij van de
herhaling staat, zoals een constante die het script in elke rij zet; een sleutel zonder tegenhanger in een dict
per label net zo, tegen de waarde onder elke sleutel van de herhaling (#1561). Een lijst van losse getallen met
een andere lengte lijnt vanaf het begin en vanaf het eind uit (#1561). Een tekst is één plek: zijn getallen
tellen als verzameling, zoals voorheen (de waarden van een figuur, #993).

Drie uitkomsten, niet twee (#456): onafhankelijk (de getallen erbij), afhankelijk, of niet
vast te stellen. Dat laatste gebeurt als een herhaling mislukt (een filter op een verstoorde
code geeft een lege selectie en dan een fout); dan telt elk getal dat niet in de invoer
staat als onafhankelijk. Een mislukte controle is geen vertrouwen.

Een conditionele constante (`987654 if df['a'].iloc[0] == 1 else 0`) kiest bij verstoorde
waarden de andere tak, en verdwijnt dan uit de doorsnede. Daarom telt ook een getal dat het
script letterlijk of als rekensom van literals bevat en dat niet in de invoer staat.

Een waarde die een eerdere stap afkeurde (`geerfd`) staat daarna in de invoer van een volgende
stap; dat maakt haar geen bewijs.
"""

import ast
import json
import logging
import operator
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

import numpy as np
import pandas as pd

from core.logging_util import tekst_kenmerk

from . import periode, sandbox

logger = logging.getLogger(__name__)

_GETAL = re.compile(r"\d+(?:\.\d+)?")
_ANDERE_TEKST = "·"


def _getallen(tekst: str) -> set[Decimal]:
    return {Decimal(g) for g in set(_GETAL.findall(tekst))}


def _uit(waarde: Any) -> set[Decimal]:
    return _getallen(json.dumps(waarde, ensure_ascii=False, default=str))


def _uit_frame(frame: Any) -> set[Decimal]:
    """Elk getal in de tabel, zoals het in haar JSON staat: in een cel, in tekst of als deel van een datum.

    De JSON van de hele tabel is duur (vijf DUO-jaarbestanden: 9 s). Een getal loopt nooit over twee cellen heen (er staat
    een komma of aanhalingsteken tussen), dus de getallen van de tabel zijn die van haar cellen samen, en een cel met
    dezelfde waarde in dezelfde kolom geeft dezelfde getallen. Daarom alleen de rijen waarin een kolom een waarde voor
    het eerst heeft: dezelfde kolommen en types, dus dezelfde JSON per cel."""
    if not isinstance(frame, pd.DataFrame):
        return set()
    eerste = np.zeros(len(frame), dtype=bool)
    for i in range(frame.shape[1]):
        eerste |= _eerste_keer(frame.iloc[:, i])
        if eerste.all():
            break
    rijen = frame if eerste.all() else frame.iloc[np.flatnonzero(eerste)]
    return _getallen(rijen.to_json(orient="values", default_handler=str))


def _eerste_keer(kolom: pd.Series) -> np.ndarray:
    """Waar de kolom een waarde voor het eerst heeft; elke rij als dat niet vast te stellen is.

    In een object-kolom is True gelijk aan 1 en 1.0 gelijk aan 1, maar de JSON verschilt (`true`, `1`, `1.0`): daar telt
    het type mee. Een cel die niet te hashen is (een lijst), maakt elke rij van de kolom nodig."""
    try:
        if pd.api.types.is_object_dtype(kolom) and pd.api.types.infer_dtype(kolom, skipna=False) != "string":
            paren = pd.DataFrame(
                {"type": kolom.map(lambda w: type(w).__qualname__).to_numpy(), "waarde": kolom.to_numpy()}
            )
            return ~paren.duplicated().to_numpy()
        return ~kolom.duplicated().to_numpy()
    except TypeError:
        return np.ones(len(kolom), dtype=bool)


def _invoergetallen(df: pd.DataFrame | None, tabellen: dict[str, Any]) -> set[Decimal]:
    """De getallen van de invoer; een tabel die als df en als tabel meegaat (twee kopieën van één key), één keer."""
    getallen: set[Decimal] = set()
    frames = [t for t in tabellen.values() if isinstance(t, pd.DataFrame)]
    for frame in frames:
        getallen |= _uit_frame(frame)
    if isinstance(df, pd.DataFrame) and not any(_dezelfde(df, t) for t in frames):
        getallen |= _uit_frame(df)
    return getallen


def _dezelfde(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    """Dezelfde inhoud; eerst wat goedkoop verschilt (vorm, kolommen, types, de eerste en laatste rij)."""
    if a is b:
        return True
    if a.shape != b.shape or not a.columns.equals(b.columns) or not a.dtypes.equals(b.dtypes):
        return False
    return a.iloc[[0, -1]].equals(b.iloc[[0, -1]]) and a.equals(b) if len(a) else a.equals(b)


# Een kolom die iets aanwijst in plaats van meet, zoals in agent/meetwaarden (_IDENTIFICATIE): OPLEIDINGSCODE_ACTUEEL,
# GEMEENTENUMMER, BRIN_NR, CBS' ID, en de koppelsleutels croho en crebo (#1477).
_SLEUTELKOLOM = re.compile(r"code|nummer|brin|croho|crebo|(?:^|[_\s])(?:id|nr|key)(?:$|[_\s])", re.IGNORECASE)


def vaste_kolom(kolom: object) -> bool:
    """Een jaar-, code- of sleutelkolom: een selectie-as, geen meetwaarde; de verstoring laat haar staan."""
    return kolom in periode.JAARKOLOMMEN or bool(_SLEUTELKOLOM.search(str(kolom)))


def _waarden(frame: pd.DataFrame) -> pd.DataFrame:
    """Elke numerieke cel maal een eigen factor: geen twee cellen met dezelfde.

    Een jaarkolom blijft staan: een jaar is een selectie, geen meetwaarde. Maal een factor gaf `STUDIEJAAR` 4042
    in plaats van 2021, elk jaarfilter een lege selectie, de proef een fout en dus elk afgeleid getal geen
    bewijs, ook een eerlijke som per instelling (#976). Wat alleen van het jaar afhangt, verandert nog steeds
    niet en blijft dus onafhankelijk. Een code- of sleutelkolom net zo: `OPLEIDINGSCODE_ACTUEEL == 34560` gaf
    69120, een lege selectie en een ingehouden antwoord (#1477)."""
    kopie = frame.copy()
    kolommen = [
        k
        for k in kopie.columns
        if pd.api.types.is_numeric_dtype(kopie[k]) and kopie[k].dtype != bool and not vaste_kolom(k)
    ]
    for i, kolom in enumerate(kolommen):
        kopie[kolom] = kopie[kolom] * (np.arange(len(kopie)) + 2 + i * len(kopie))
    return kopie


def _rijen(frame: pd.DataFrame) -> pd.DataFrame:
    """Eén rij erbij: de laatste, met andere tekst, zodat ook unieke waarden meetellen."""
    if frame.empty:
        return frame
    extra = frame.iloc[[-1]].copy()
    for kolom in extra.columns:
        if pd.api.types.is_object_dtype(extra[kolom]) or pd.api.types.is_string_dtype(extra[kolom]):
            extra[kolom] = extra[kolom].astype(str) + _ANDERE_TEKST
    return pd.concat([frame, extra], ignore_index=True)


def _verstoord(
    code: str, df: pd.DataFrame | None, tabellen: dict[str, Any], verstoor: Callable[[pd.DataFrame], pd.DataFrame]
) -> sandbox.Uitkomst:
    def toe(frame: Any) -> Any:
        return verstoor(frame) if isinstance(frame, pd.DataFrame) else frame

    return sandbox.voer_uit(code, toe(df), {k: toe(v) for k, v in tabellen.items()})


_REKEN: dict[type[ast.AST], Callable[..., Decimal]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _reken(node: ast.AST) -> Decimal | None:
    """De waarde van een literal of een rekensom van literals; None voor al het andere."""
    if isinstance(node, ast.Constant) and not isinstance(node.value, bool):
        try:
            return Decimal(str(node.value).strip()) if isinstance(node.value, int | float | str) else None
        except InvalidOperation:
            return None
    if isinstance(node, ast.UnaryOp) and type(node.op) in _REKEN and (w := _reken(node.operand)) is not None:
        return _REKEN[type(node.op)](w)
    if isinstance(node, ast.BinOp) and type(node.op) in _REKEN:
        links, rechts = _reken(node.left), _reken(node.right)
        if links is not None and rechts is not None:
            try:
                return _REKEN[type(node.op)](links, rechts)
            except (ArithmeticError, InvalidOperation):
                return None
    return None


def _literals(code: str) -> set[Decimal]:
    """Elk getal dat het script typt, ook als rekensom van literals (987650 + 4) of als tekst."""
    try:
        boom = ast.parse(code)
    except SyntaxError:
        return set()
    return {abs(w) for node in ast.walk(boom) if (w := _reken(node)) is not None}


# Getallen die een script typt maar die geen bronwaarde kunnen zijn (#1589): een as, een positie, een aantal decimalen
# of rijen. De `1` uit `.sum(axis=1)` telde als totaal voor een terugrekening: 1 - 0 = 1 bij elke onderdrukte DUO-cel
# naast een 0, en een niveaucode 1 in de uitkomst liet run_analysis weigeren.
_GEEN_BRONWAARDE_KEYWORDS = frozenset(
    {"axis", "decimals", "ndigits", "min_count", "ddof", "n", "periods", "level", "window", "min_periods", "precision"}
)
# Methoden waarvan een positioneel getal een as, een aantal rijen of decimalen is: `.sum(1)`, `.head(3)`, `.round(2)`.
_GEEN_BRONWAARDE_METHODEN = frozenset(
    {
        "sum", "mean", "median", "min", "max", "std", "var", "count", "prod", "any", "all", "cumsum", "diff",
        "shift", "pct_change", "head", "tail", "nlargest", "nsmallest", "round", "sample", "dropna", "rank",
    }
)  # fmt: skip


def _geen_bronwaarde(boom: ast.AST) -> set[int]:
    """De ids van de knopen die in een as, een positie of een aantal staan: index, slice, keyword of methodeargument."""
    plekken: list[ast.AST] = []
    for node in ast.walk(boom):
        if isinstance(node, ast.Subscript):
            plekken.append(node.slice)
        elif isinstance(node, ast.Call):
            plekken += [k.value for k in node.keywords if k.arg in _GEEN_BRONWAARDE_KEYWORDS]
            if isinstance(node.func, ast.Attribute) and node.func.attr in _GEEN_BRONWAARDE_METHODEN:
                plekken += node.args
            elif isinstance(node.func, ast.Name) and node.func.id == "round":
                plekken += node.args[1:]
            elif isinstance(node.func, ast.Name) and node.func.id == "range":
                plekken += node.args
    return {i for plek in plekken for i in _positie(plek)}


def _positie(plek: ast.AST | None) -> set[int]:
    """Een getal, een slice of een tuple daarvan op die plek; een filter (`df[df['A'] == 203]`) houdt zijn getallen."""
    if isinstance(plek, ast.Constant) or (isinstance(plek, ast.UnaryOp) and isinstance(plek.operand, ast.Constant)):
        return {id(n) for n in ast.walk(plek)}
    if isinstance(plek, ast.Slice):
        return _positie(plek.lower) | _positie(plek.upper) | _positie(plek.step)
    if isinstance(plek, ast.Tuple):
        return {i for element in plek.elts for i in _positie(element)}
    return set()


def getypte_getallen(code: str) -> tuple[int | float, ...]:
    """Elk getal dat het script typt, als getal: een totaal dat het model eerder las en overtypte (#1265).

    Zonder een as, een positie en een aantal (decimalen, rijen): die zijn geen bronwaarde en dus geen totaal (#1589)."""
    try:
        boom = ast.parse(code)
    except SyntaxError:
        return ()
    overslaan = _geen_bronwaarde(boom)
    getallen = {abs(w) for node in ast.walk(boom) if id(node) not in overslaan and (w := _reken(node)) is not None}
    return tuple(sorted(_getal(g) for g in getallen))


def _getal(g: Decimal) -> int | float:
    return int(g) if g == g.to_integral_value() else float(g)


# Getallen die niet van de data afhangen; de getalcontrole telt ze niet als bewijs (#410, CH-27).
SCRIPTCONSTANTEN = "scriptconstanten"

AFHANKELIJK = "afhankelijk"
ONAFHANKELIJK = "onafhankelijk"
ONBEPAALD = "niet vast te stellen"

ONBEPAALD_MELDING = (
    "Afhankelijkheid niet vast te stellen: het script liep niet op verstoorde invoer. "
    "Getallen die niet in de invoer staan, gelden niet als bron."
)


@dataclass(frozen=True)
class Toets:
    """Wat de controle vaststelde, en welke getallen van `result` daarom geen bewijs zijn."""

    soort: Literal["afhankelijk", "onafhankelijk", "niet vast te stellen"]
    constanten: tuple[int | float, ...] = ()


def _resultaat(uitkomst: sandbox.Uitkomst) -> Any:
    return uitkomst.result


# Een plek in de uitkomst: het pad van sleutels en indexen; ("sleutel", k) voor de getallen in de sleutel k zelf.
_Plek = tuple


def _plekken(waarde: Any, pad: _Plek = ()) -> Iterator[tuple[_Plek, Decimal]]:
    """Elk getal van de uitkomst met zijn plek. Samen precies de getallen van `_uit(waarde)`: een getal loopt in de
    JSON nooit over een sleutel, een cel of een tekst heen."""
    if isinstance(waarde, dict):
        for sleutel, deel in waarde.items():
            for getal in _uit(sleutel):
                yield (*pad, ("sleutel", sleutel)), getal
            yield from _plekken(deel, (*pad, sleutel))
    elif isinstance(waarde, list | tuple):
        for i, deel in enumerate(waarde):
            yield from _plekken(deel, (*pad, i))
    else:
        for getal in _uit(waarde):
            yield pad, getal


def _label(rij: Any) -> tuple | None:
    """Wat een rij aanwijst: haar tekst en haar jaar-, code- en sleutelcellen; de verstoring laat die staan."""
    if not isinstance(rij, dict):
        return None
    label = tuple(
        sorted(
            (str(k), v)
            for k, v in rij.items()
            if isinstance(v, str)
            or (isinstance(v, int | float) and not isinstance(v, bool) and v == v and vaste_kolom(k))
        )
    )
    return label or None


def _uniek(labels: list[tuple | None]) -> dict[tuple, int]:
    tel = Counter(labels)
    return {label: i for i, label in enumerate(labels) if label is not None and tel[label] == 1}


def _uitlijning(eigen: list | tuple, ander: list | tuple) -> list[tuple[int, int]]:
    """Welke rij van de herhaling bij welke rij van de uitkomst hoort: op het label als elke rij er een eigen heeft (een
    sortering of top-n zet ze op een andere index), anders op de index als de lijsten even lang zijn.

    Een lijst van losse getallen met een andere lengte (een filter gaf in de herhaling meer of minder getallen) lijnt
    vanaf het begin en vanaf het eind uit (#1561): een getypt getal voor of na het deel uit de data (`[a + b] + [...]`)
    staat in de herhaling op dezelfde plek vanaf die kant."""
    labels = [_label(rij) for rij in eigen]
    if None not in labels and len(set(labels)) == len(labels):
        daar = _uniek([_label(rij) for rij in ander])
        return [(i, daar[label]) for i, label in enumerate(labels) if label in daar]
    if len(eigen) == len(ander):
        return list(zip(range(len(eigen)), range(len(ander)), strict=True))
    if not any(isinstance(deel, dict | list | tuple) for deel in [*eigen, *ander]):
        kort = min(len(eigen), len(ander))
        vooraan = [(i, i) for i in range(kort)]
        achteraan = [(len(eigen) - 1 - k, len(ander) - 1 - k) for k in range(kort)]
        return list(dict.fromkeys(vooraan + achteraan))
    return []


def _op(waarde: Any, pad: _Plek) -> set[Decimal]:
    """De getallen op `pad` in `waarde`; leeg als die plek er niet is."""
    for stap in pad:
        if isinstance(stap, tuple):
            return _uit(stap[1]) if isinstance(waarde, dict) and stap[1] in waarde else set()
        in_dict = isinstance(waarde, dict) and stap in waarde
        in_lijst = isinstance(waarde, list | tuple) and isinstance(stap, int) and 0 <= stap < len(waarde)
        if not (in_dict or in_lijst):
            return set()
        waarde = waarde[stap]
    return set() if isinstance(waarde, dict | list | tuple) else _uit(waarde)


def _gebleven(eigen: Any, ander: Any, pad: _Plek = ()) -> Iterator[tuple[_Plek, Decimal]]:
    """De (plek, getal) van de uitkomst die in de herhaling op de overeenkomende plek terugkomen."""
    if isinstance(eigen, dict):
        if isinstance(ander, dict):
            for sleutel, deel in eigen.items():
                if sleutel in ander:
                    for getal in _uit(sleutel):
                        yield (*pad, ("sleutel", sleutel)), getal
                    yield from _gebleven(deel, ander[sleutel], (*pad, sleutel))
            # Een sleutel zonder tegenhanger (een top-n per label gaf in de herhaling andere sleutels, #1561): net als een
            # rij zonder tegenhanger. Het getal in de sleutel zelf komt uit de data en blijft dus niet.
            zonder = [(sleutel, deel) for sleutel, deel in eigen.items() if sleutel not in ander]
            yield from _in_elke_rij(zonder, list(ander.values()), pad)
    elif isinstance(eigen, list | tuple):
        if not isinstance(ander, list | tuple):
            return
        paren = _uitlijning(eigen, ander)
        for i, j in paren:
            yield from _gebleven(eigen[i], ander[j], (*pad, i))
        gekoppeld = {i for i, _ in paren}
        yield from _in_elke_rij([(i, deel) for i, deel in enumerate(eigen) if i not in gekoppeld], ander, pad)
    elif not isinstance(ander, dict | list | tuple):
        for getal in _uit(eigen) & _uit(ander):
            yield pad, getal


def _in_elke_rij(zonder: list[tuple[Any, Any]], rijen: list | tuple, pad: _Plek) -> Iterator[tuple[_Plek, Decimal]]:
    """De (plek, getal) van de delen zonder tegenhanger (stap, deel) die in die kolom in elke rij van de herhaling
    staan, zoals een constante die het script in elke rij zet. Een berekend getal dat in de herhaling in één andere rij
    terugkomt, blijft dus geen constante (#1475)."""
    if not rijen:
        return
    overal: dict[_Plek, set[Decimal]] = {}
    for stap, deel in zonder:
        for plek, getal in _plekken(deel):
            if plek not in overal:
                overal[plek] = set.intersection(*(_op(rij, plek) for rij in rijen))
            if getal in overal[plek]:
                yield (*pad, stap, *plek), getal


def _vaste_getallen(result: Any, herhalingen: list[Any]) -> set[Decimal]:
    """De getallen van `result` die op elke plek waar ze staan, in elke herhaling gelijk bleven (#1475).

    Een getal dat ook maar op één plek met de data meebeweegt, komt uit de data: die plek is zijn bewijs."""
    try:
        alle = set(_plekken(result))
        gebleven = set(alle)
        for herhaling in herhalingen:
            gebleven &= set(_gebleven(result, herhaling))
    except RecursionError:
        # Te diep genest om per plek te volgen: de oude, strengere vergelijking als verzameling.
        vast = _uit(result)
        for herhaling in herhalingen:
            vast &= _uit(herhaling)
        return vast
    return {getal for _, getal in alle} - {getal for _, getal in alle - gebleven}


def toets(
    code: str,
    df: pd.DataFrame | None,
    tabellen: dict[str, Any],
    result: Any,
    geerfd: Iterable[int | float] = (),
    lees: Callable[[sandbox.Uitkomst], Any] = _resultaat,
) -> Toets:
    """Hangen de getallen in `result` van de data af? Bij twijfel niet (fail-closed).

    `lees` haalt uit een herhaling wat met `result` te vergelijken is: standaard haar `result`, voor de figuur van een
    script de waarden van haar figuur (#993)."""
    eigen = _uit(result)
    if not eigen:
        return Toets(AFHANKELIJK)
    afgekeurd = {Decimal(str(g)) for g in geerfd}
    with ThreadPoolExecutor(max_workers=2) as pool:
        lopend = [pool.submit(_verstoord, code, df, tabellen, v) for v in (_waarden, _rijen)]
        # Terwijl de herhalingen in hun kindproces lopen: de getallen van de invoer.
        invoer = _invoergetallen(df, tabellen) - afgekeurd
        herhalingen = [h.result() for h in lopend]
    if fout := next((h.fout for h in herhalingen if h.fout), None):
        # De sandboxfout citeert het script van het model: op INFO een kenmerk, de tekst op DEBUG (#502).
        logger.info("afhankelijkheid niet vast te stellen: %s", tekst_kenmerk(fout, "fout_"))
        logger.debug("afhankelijkheid niet vast te stellen: %s", fout[:200])
        return Toets(ONBEPAALD, tuple(sorted(_getal(g) for g in eigen - invoer)))
    vast = _vaste_getallen(result, [lees(h) for h in herhalingen])
    vast |= eigen & (_literals(code) | afgekeurd)
    vast -= invoer
    return Toets(ONAFHANKELIJK, tuple(sorted(_getal(g) for g in vast))) if vast else Toets(AFHANKELIJK)
