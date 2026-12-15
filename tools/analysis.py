"""run_analysis: modelgeschreven Python op opgehaalde data, in benoemde stappen (#420).

De tool controleert het script (`scriptcontrole`) en weigert een merge, join of concat van twee keys (#1014: dat is
koppel_data), draait het in een eigen proces (`sandbox`), stelt vast welke keys het las (#201), toetst of de uitkomst
van de data afhangt (`afhankelijkheid`, CH-27), bewaart rijen als nieuwe key en bouwt de tekst voor het model. Elke
stap die de analyse kan stoppen, zegt dat met `_Afgebroken`; de melding is de tekst voor het model.
"""

import ast
import contextvars
import hashlib
import json
import logging
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import pandas as pd
import plotly.graph_objects as go

from core import config
from core.config import DUO_ROW_LIMIT
from core.metrics import meet_sandbox

from . import (
    afhankelijkheid,
    cbs_afronding,
    dekking,
    duo,
    fouten,
    grafiekregels,
    plot,
    relaties,
    sandbox,
    scriptcontrole,
    store,
    terugrekenen,
)

logger = logging.getLogger(__name__)

# Zoveel waarden (rijen × kolommen) zet query_data hoogstens in één antwoord; run_analysis houdt dezelfde grens aan.
_MAX_WAARDEN = 2000

SCRIPTCONSTANTEN = afhankelijkheid.SCRIPTCONSTANTEN

# Met RUN_ANALYSIS_ENABLED uit (#1704) draait er geen script: de tool weigert vooraf, zonder kindproces. Ook een
# rapportfiguur of een stap uit een eerder gesprek die het script opnieuw draait, krijgt deze melding.
UITGESCHAKELD = (
    "run_analysis staat in deze omgeving uit: er draait geen eigen script. Gebruik query_data met group_by en "
    "aggregate, compute_kpi, koppel_data of create_plot, of zeg dat deze berekening hier niet kan."
)

# #1486: een eigen rangorde, top-lijst of gemiddelde op cijfers van de Studiekeuzedatabase. Art. 5 van de
# leveringsvoorwaarden van LCSK vraagt een publieke verantwoording van elke rangorde, en die bestaat alleen voor wat
# get_studiekeuze zelf doet (docs/databronnen.md). Een melding bij het resultaat, geen weigering: een script met mean of
# head kan ook iets anders doen.
LCSK_RANGORDE = (
    "Dit script maakt op cijfers uit de Studiekeuzedatabase (LCSK) een eigen rangorde, top-lijst of gemiddelde: art. 5 "
    "van de leveringsvoorwaarden van LCSK vraagt een publieke verantwoording van elke rangorde; die bestaat alleen "
    "voor wat get_studiekeuze zelf doet. Presenteer deze uitkomst niet als rangorde, top-lijst of eigen gemiddelde: "
    "noem per opleiding de eigen en de landelijke waarde, met get_studiekeuze en weergave vergelijking."
)
# De aanroepen (methode, functie of tekst in agg/aggregate/transform) die een rangorde, top-lijst of gemiddelde maken
# (#1564): ook median, np.average, describe, idxmax/idxmin en sorted().
_RANGORDE_AANROEPEN = frozenset(
    {"rank", "mean", "median", "average", "describe", "nlargest", "nsmallest", "idxmax", "idxmin", "sorted"}
)
_AGGREGATIES = frozenset({"agg", "aggregate", "transform"})
# Na sort_values maakt een stuk van de kop of de staart een top-lijst: head, tail, iloc[...] of nth.
_NA_SORTERING = frozenset({"head", "tail", "iloc", "nth"})


class _Afgebroken(Exception):
    """De analyse stopt; de tekst is de melding voor het model."""


@dataclass(frozen=True)
class _Run:
    """Eén geslaagde uitvoering: wat het script kreeg, las en opleverde."""

    code: str
    df: pd.DataFrame | None
    tabellen: dict[str, Any]
    result: Any
    figure: go.Figure | None
    bronnen: tuple[str, ...]  # elke gelezen key, in volgorde en zonder dubbelen (#201)
    complete: bool  # rust elke gelezen key op volledige data (#186, #210)


def _analysekey(bronnen: list[str], df: pd.DataFrame) -> str:
    """De key volgt herkomst en inhoud: een identieke run geeft dezelfde key (#62, #47)."""
    # JSON en niet hash_pandas_object: die faalt op een cel met een lijst of dict.
    inhoud = f"{json.dumps(bronnen)}{df.to_json(orient='split', default_handler=str)}"
    return f"analysis:{hashlib.sha256(inhoud.encode()).hexdigest()[:12]}"


def _gecontroleerd(code: str, data_key: str | None) -> scriptcontrole.Script:
    """De AST-controle vooraf; een weigering of een syntaxfout is de melding voor het model.

    Daarna de koppelwacht (#1014): de eerdere weigeringen gaan voor, zoals ze waren.
    """
    try:
        script = scriptcontrole.ontleed(code, data_key)
    except scriptcontrole.Geweigerd as weigering:
        raise _Afgebroken(str(weigering)) from weigering
    except SyntaxError as fout:
        raise _Afgebroken(f"Fout in script:\n{traceback.format_exc(limit=0)}") from fout
    if melding := _koppelweigering(script, data_key):
        raise _Afgebroken(melding)
    return script


def _koppelweigering(script: scriptcontrole.Script, data_key: str | None) -> str | None:
    """De melding als een merge, join of concat tabellen van twee of meer keys samenvoegt (#1014), anders None.

    Reaudit C02/N07: het model koppelde de Studiekeuzedatabase en DUO in één script en verloor instellingen zonder
    match; een promptregel hield dat niet tegen (#962, #988). Keys tellen na store.canoniek: een alias van dezelfde
    key is één key.
    """
    volgorde = [*([data_key] if data_key else []), *script.keys]  # df eerst, dan store_get in volgorde
    for koppeling in script.koppelingen:
        keys = list(dict.fromkeys(store.canoniek(k) for k in volgorde if k in koppeling.keys))
        if len(keys) >= 2:
            return _koppelmelding(koppeling.aanroep, keys)
    return None


def _koppelmelding(aanroep: str, keys: list[str]) -> str:
    """Wat er niet mag, waarom, en de route die wel werkt: per bron aggregeren, dan koppel_data; relatie alleen als de
    sleutel niet bekend is of de koppeling mislukt (#1452)."""
    eerste, tweede = keys[0], keys[1]
    tekst = (
        f"Niet toegestaan in run_analysis: '{aanroep}' voegt tabellen van verschillende keys samen "
        f"({', '.join(keys)}). Een eigen koppeling in een script verliest rijen zonder match; twee keys koppel je in "
        f"code: koppel met koppel_data(data_key='{eerste}', andere_key='{tweede}', sleutels=[...]). Weet je de "
        f"gedeelde sleutel niet, of mislukt die koppeling, vraag dan relatie('{eerste}', '{tweede}')."
    )
    if sleutels := _gedeelde_sleutels(eerste, tweede):
        tekst += f" Beide tabellen hebben een kolom met sleutel {', '.join(sleutels)}."
    if len(keys) > 2:
        tekst += (
            " Meer dan twee tabellen koppel je stap voor stap: koppel_data op de vorige koppeling en de volgende key."
        )
    return tekst + (
        " Moet een bron eerst per instelling of opleiding opgeteld of gemiddeld worden, doe dat dan per bron in een "
        "eigen run_analysis-stap: elke stap leest één key en geeft een eigen analysis:-key. Koppel daarna die "
        "analysis:-keys met koppel_data."
    )


def _gedeelde_sleutels(links: str, rechts: str) -> list[str]:
    """De sleutelnamen (relaties.sleutelkolommen) die beide tabellen dragen; leeg als er één niet in de store staat."""
    tabellen = [store.get(k) for k in (links, rechts)]
    if not all(isinstance(t, pd.DataFrame) for t in tabellen):
        return []
    links_namen, rechts_namen = ([s.sleutel.naam for s in relaties.sleutelkolommen(t)] for t in tabellen)
    return [s for s in dict.fromkeys(links_namen) if s in rechts_namen]


def _is_skdb(key: str) -> bool:
    """Een tabel van de Studiekeuzedatabase of een selectie daarop (een afgeleide key erft bron skdb); dezelfde regel als
    de staafgrafiek op naam (plot.is_skdb)."""
    return plot.is_skdb(key)


def _naam(func: ast.expr) -> str | None:
    """De naam van een aanroep: `rank` in df.rank(), `sorted` in sorted(...); None voor iets anders."""
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else None


def _roept_aan(node: ast.AST, namen: set[str]) -> bool:
    """Roept `node` (of iets erin) een van `namen` aan?"""
    return any(isinstance(n, ast.Call) and _naam(n.func) in namen for n in ast.walk(node))


def _telt_wie_erboven_staat(node: ast.Call) -> bool:
    """Een rang via een som over een vergelijking: (allv > h).sum() of sum(v > h for v in allv) (#1564)."""
    if _naam(node.func) != "sum":
        return False
    if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Compare):
        return True
    return any(isinstance(a, ast.GeneratorExp | ast.ListComp) and isinstance(a.elt, ast.Compare) for a in node.args)


def _deelt_som_door_aantal(node: ast.BinOp) -> bool:
    """Een eigen gemiddelde: v.sum() / len(v), sum(v) / v.count() of v.sum() / v.size (#1564)."""
    aantal = _roept_aan(node.right, {"len", "count"}) or any(
        isinstance(n, ast.Attribute) and n.attr == "size" for n in ast.walk(node.right)
    )
    return isinstance(node.op, ast.Div) and _roept_aan(node.left, {"sum"}) and aantal


def _lcsk_melding(code: str, bronnen: tuple[str, ...]) -> str | None:
    """De melding van #1486 als het script een SKDB-key las en een rangorde, top-lijst of gemiddelde maakt; anders None.

    Herkend (#1564): een aanroep uit _RANGORDE_AANROEPEN (ook als tekst in agg/aggregate/transform, zoals
    `agg({'k': ['mean']})`), sort_values met head, tail, iloc[...] of nth, een rang via een som over een vergelijking
    (`(allv > h).sum() + 1`) en een som gedeeld door een aantal (`v.sum() / len(v)`). Filteren of één rij kiezen niet.
    """
    if not any(_is_skdb(k) for k in bronnen):
        return None
    aanroepen: set[str] = set()
    attributen: set[str] = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Attribute):
            attributen.add(node.attr)
        if isinstance(node, ast.Call) and (naam := _naam(node.func)):
            aanroepen.add(naam)
            if naam in _AGGREGATIES:
                argumenten = [*node.args, *(k.value for k in node.keywords)]
                aanroepen.update(
                    c.value
                    for a in argumenten
                    for c in ast.walk(a)
                    if isinstance(c, ast.Constant) and isinstance(c.value, str)
                )
            if _telt_wie_erboven_staat(node):
                return LCSK_RANGORDE
        if isinstance(node, ast.BinOp) and _deelt_som_door_aantal(node):
            return LCSK_RANGORDE
    if aanroepen & _RANGORDE_AANROEPEN or ("sort_values" in aanroepen and (aanroepen | attributen) & _NA_SORTERING):
        return LCSK_RANGORDE
    return None
    aanroepen: set[str] = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            aanroepen.add(node.func.attr)
            if node.func.attr in _AGGREGATIES:
                aanroepen.update(a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str))
    if aanroepen & _RANGORDE_AANROEPEN or {"sort_values", "head"} <= aanroepen:
        return LCSK_RANGORDE
    return None


def _invoer(data_key: str | None) -> pd.DataFrame | None:
    """De tabel achter `data_key` als kopie (#209); None zonder key."""
    if data_key is None:
        return None
    df = store.readonly(data_key)
    if df is None:
        raise _Afgebroken(fouten.onbekende_key(data_key))
    return df


def _figuur(figure: dict | None) -> go.Figure | None:
    if not figure:
        return None
    try:
        fig = go.Figure(figure)
    except ValueError as fout:
        raise _Afgebroken(f"Fout in script: de figuur is geen geldige Plotly-figuur ({fout}).") from fout
    return _zonder_afrondingsnoot(fig)


def _zonder_afrondingsnoot(fig: go.Figure) -> go.Figure:
    """De regel onder de grafiek (#651) komt alleen van create_plot: een script dat meta.afrondingsnoot zelf zet,
    zou eigen tekst laten lijken op de afrondingsmelding van CBS."""
    meta = fig.layout.meta
    if isinstance(meta, dict) and "afrondingsnoot" in meta:
        fig.layout.meta = {k: v for k, v in meta.items() if k != "afrondingsnoot"}
    return fig


def _draai(code: str, script: scriptcontrole.Script, data_key: str | None) -> _Run:
    """Het script in de sandbox, met alleen de tabellen die het letterlijk noemt."""
    df = _invoer(data_key)
    tabellen = {k: v for k in script.keys if (v := store.readonly(k)) is not None}
    uitkomst = sandbox.voer_uit(code, df, tabellen)
    if uitkomst.fout:
        raise _Afgebroken(f"Fout in script:\n{uitkomst.fout}")
    figure = _figuur(uitkomst.figure)
    if uitkomst.result is None and figure is None:
        raise _Afgebroken(
            "Script heeft geen 'result' of 'figure' variabele gezet. Wijs je uitkomst toe aan result = ..."
        )
    # Elke key die het script las, via data_key of store_get (#201); het kindproces
    # kan alleen keys melden die het script letterlijk noemde.
    gelezen = [data_key] if data_key is not None else []
    gelezen += [k for k in uitkomst.gelezen if k in script.keys]
    bronnen = tuple(dict.fromkeys(gelezen))
    return _Run(code, df, tabellen, uitkomst.result, figure, bronnen, all(store.volledig(k) for k in bronnen))


def _controle(run: _Run) -> afhankelijkheid.Toets | None:
    """Vóór het opslaan: wat niet van de data afhangt, reist mee met de afgeleide key (#456)."""
    if not run.bronnen:
        return None
    geerfd = tuple(dict.fromkeys(c for k in run.bronnen if (m := store.meta(k)) for c in m.scriptconstanten))
    return afhankelijkheid.toets(run.code, run.df, run.tabellen, run.result, geerfd)


def figuurtoets(
    code: str, data_key: str | None, figure: go.Figure, waarden: Callable[[Any], str]
) -> afhankelijkheid.Toets:
    """Welke getallen in de figuur van een script niet van de data afhangen (#993).

    In de chat is een figuur geen bewijs; in het rapport zijn de waarden van een figuur uit het gesprek dat wel. Een
    script kan een getal ook alleen in zijn figuur typen. Daarom dezelfde meting als `_controle` voor `result` doet:
    het script nog twee keer op verstoorde invoer. `waarden` geeft de tekst waarvan de getallen bewijs worden, voor een
    figuur of None. Het script draaide net via `run_analysis`; een controle die nu weigert, is een uitzondering.
    """
    data_key = store.canoniek(data_key) if data_key else None
    script = _gecontroleerd(code, data_key)
    df = _invoer(data_key)
    tabellen = {k: v for k in script.keys if (v := store.readonly(k)) is not None}
    bronnen = [*([data_key] if data_key else []), *script.keys]
    geerfd = tuple(dict.fromkeys(c for k in bronnen if (m := store.meta(k)) for c in m.scriptconstanten))

    def lees(uitkomst: sandbox.Uitkomst) -> str:
        # Een herhaling zonder figuur heeft geen van haar getallen; een ongeldige figuur is een uitzondering.
        return waarden(go.Figure(uitkomst.figure) if uitkomst.figure else None)

    return afhankelijkheid.toets(code, df, tabellen, waarden(figure), geerfd, lees=lees)


def _bewaar(run: _Run, controle: afhankelijkheid.Toets | None) -> str | None:
    """Rijen als resultaat krijgen een eigen key, afgeleid van de eerste bron; een los getal niet.

    De eerste bron geeft de vorm van de meta, maar de key rust op elke gelezen tabel (#977): de herkomst loopt via
    `gelezen` (store.herkomst), de afkap telt over alle (#210) en de key is zo oud als de oudste, zodat hij na de TTL
    (#864) niet langer blijft dan een bron waar zijn herkomst op rust.
    """
    if not (isinstance(run.result, list) and run.result):
        return None
    store_df = pd.DataFrame(run.result)
    result_key = _analysekey(list(run.bronnen), store_df)
    if not run.bronnen:
        store.put(result_key, store_df)
        return result_key
    gelezen = [m for k in run.bronnen if (m := store.meta(k)) is not None]
    store.derive(
        run.bronnen[0],
        result_key,
        store_df,
        stap="eigen berekening (run_analysis)",
        gelezen=run.bronnen,
        volledig=run.complete,
        scriptconstanten=controle.constanten if controle else (),
        **({"opgehaald_op": min(m.opgehaald_op for m in gelezen)} if gelezen else {}),
        **dekking.van(store_df, store.meta(run.bronnen[0])),
    )
    return result_key


def rijmaximum(n_kolommen: int) -> int:
    """Hoeveel rijen van een tabel met `n_kolommen` kolommen het model ziet."""
    return max(30, min(DUO_ROW_LIMIT, _MAX_WAARDEN // max(n_kolommen, 1)))


def modelrijen(rijen: list, result_key: str, complete: bool, totaal: int | None = None) -> dict:
    """De rijen voor het model, begrensd zoals bij query_data; de volledige tabel staat onder `result_key` (#629).

    Ook voor koppel_data (#988): elke tool die een tabel als nieuwe key bewaart, toont haar op dezelfde manier. Die
    geeft alleen de eerste `rijmaximum` rijen mee en het echte aantal in `totaal`: zo komt nooit de hele tabel als
    lijst van dicts in het geheugen.

    Een uitkomst als `result = df` kan duizenden rijen hebben. Die gaan niet allemaal de tekst in: het model
    ziet er een deel van en leest de rest met query_data, en de antwoordcontroles lopen niet over megabytes.
    """
    n_kolommen = len(rijen[0]) if isinstance(rijen[0], dict) else 1
    maximum = rijmaximum(n_kolommen)
    n_rijen = len(rijen) if totaal is None else totaal
    uit: dict = {"data_key": result_key, "rijen": [_netjes(rij) for rij in rijen[:maximum]]}
    waarschuwingen = [] if complete else [store.ONVOLLEDIG]
    if n_rijen > maximum:
        uit.update(store.rijtelling(n_rijen, complete))
        waarschuwingen.append(
            f"Eerste {maximum} van {n_rijen} rijen teruggegeven ({n_kolommen} kolommen × {maximum} rijen). "
            f"De volledige tabel staat onder data_key: lees verder met query_data."
        )
    if waarschuwingen:
        uit["waarschuwing"] = " ".join(waarschuwingen)
    return uit


def _netjes(waarde):
    """Tellingen als tellingen in het toolresultaat (#631): een som over hele getallen werd 23449.0, omdat de
    -1-maskering kolommen float maakt. Dezelfde regel als query_data (duo.json_waarde), ook in dicts en lijsten."""
    if isinstance(waarde, dict):
        return {k: _netjes(v) for k, v in waarde.items()}
    if isinstance(waarde, list):
        return [_netjes(v) for v in waarde]
    return duo.json_waarde(waarde)


def _tekst(run: _Run, result_key: str | None, controle: afhankelijkheid.Toets | None, zonder_naam: int = 0) -> str:
    """Het toolresultaat voor het model: de uitkomst, waar hij op rust en wat er niet als bewijs telt.
    `zonder_naam` is het aantal punten dat zonder categorienaam uit de figuur ging (#1016)."""
    text_obj = _netjes(run.result) if run.result is not None else {}
    if result_key:
        text_obj = modelrijen(run.result, result_key, run.complete)
    if not run.bronnen:
        # Een uitkomst die geen data las is geen bewijs: de getalcontrole telt haar niet mee (#201).
        text_obj = {"bron": None, "resultaat": text_obj}
    elif not result_key:
        # Een los getal heeft geen eigen key; wat het las is zijn selectie, ook voor de onderdrukking (#414).
        text_obj = {"gelezen": list(run.bronnen), "resultaat": text_obj}
    # Op afgeronde CBS-data is een eigen som of verschil niet exacter dan de bron, net als bij compute_kpi (#531).
    if noot := next((n for k in run.bronnen if (n := cbs_afronding.van_key(k))), None):
        text_obj["afronding"] = noot
    if controle and controle.constanten:
        text_obj[SCRIPTCONSTANTEN] = list(controle.constanten)
    if controle and controle.soort == afhankelijkheid.ONBEPAALD:
        text_obj["afhankelijkheid"] = afhankelijkheid.ONBEPAALD_MELDING
    if zonder_naam:
        text_obj["grafiek"] = (
            f"{plot.zonder_naam(zonder_naam)} uit de figuur: niet getekend en niet in de grafiekexport."
        )
    return json.dumps(text_obj, ensure_ascii=False, default=str)


def run_analysis(code: str, data_key: str | None = None) -> str | tuple[str, go.Figure]:
    if not config.run_analysis_toegestaan():
        logger.info("RUN_ANALYSIS uit  geweigerd zonder sandbox")
        meet_sandbox("weigering")
        return UITGESCHAKELD
    try:
        run = _draai(code, _gecontroleerd(code, data_key), data_key)
    except _Afgebroken as melding:
        return str(melding)
    # Op afgekapte data is een los getal of een samenvatting (len(df) = 50) een
    # telling van de pagina, niet van de bron (#186). Rijen mogen, met melding.
    # Dat geldt voor elke gelezen key, niet alleen voor data_key (#201).
    if not run.complete and run.result is not None and not isinstance(run.result, list):
        return store.ONVOLLEDIG
    # De afhankelijkheidstoets wacht vooral op haar twee sandboxherhalingen, de terugrekencontrole rekent: tegelijk
    # blijft de hele aanroep op vijf DUO-jaarbestanden binnen 10 s. De context gaat mee, ook het afbreeksignaal.
    with ThreadPoolExecutor(max_workers=1) as pool:
        lopend = pool.submit(contextvars.copy_context().run, _controle, run)
        # Totaal min de zichtbare delen is een onderdrukte cel: niet als getal, tabel of grafiek (#1265). Vóór het
        # opslaan, zodat er ook geen key met de cel ontstaat.
        teruggerekend = terugrekenen.teruggerekend(
            [run.result, run.figure], run.bronnen, constanten=afhankelijkheid.getypte_getallen(run.code)
        )
        controle = lopend.result()
    if teruggerekend:
        logger.info("TERUGREKENEN geweigerd  bronnen=%s", ",".join(run.bronnen))
        return terugrekenen.MELDING
    lcsk = _lcsk_melding(run.code, run.bronnen)
    if run.figure is None:
        return _met_veld(_tekst(run, _bewaar(run, controle), controle), "lcsk", lcsk)
    # Vóór de exportrijen: een categorie zonder naam (#1016) staat dan ook niet in de grafiek-CSV.
    figuur, zonder_naam = plot.zonder_lege_categorieen(run.figure)
    text = _met_veld(_tekst(run, _bewaar(run, controle), controle, zonder_naam), "lcsk", lcsk)
    known = store.meta(run.bronnen[0]) if run.bronnen else None
    figuur = plot.leesbare_titels(plot.with_export_rows(figuur), known)
    # Dezelfde grafiekregels als create_plot (#1264): een tweede y-as gaat niet naar de chat; de uitkomst wel.
    try:
        noten = plot.eigen_figuurregels(figuur, run.bronnen)
    except grafiekregels.TweeAssen as weigering:
        return _met_grafiekmelding(text, str(weigering))
    return (_met_grafiekmelding(text, " ".join(noten)) if noten else text), figuur


def _met_grafiekmelding(text: str, melding: str) -> str:
    """Het toolresultaat met wat de grafiekregels aan de figuur deden of waarom er geen figuur is, onder "grafiek"."""
    return _met_veld(text, "grafiek", melding)


def _met_veld(text: str, veld: str, melding: str | None) -> str:
    """Het toolresultaat met `melding` onder `veld`, achter wat er al stond; zonder melding ongewijzigd."""
    if not melding:
        return text
    try:
        text_obj = json.loads(text)
    except ValueError:
        return f"{text}\n{melding}"
    if not isinstance(text_obj, dict):
        return f"{text}\n{melding}"
    text_obj[veld] = " ".join(m for m in (text_obj.get(veld), melding) if m)
    return json.dumps(text_obj, ensure_ascii=False, default=str)
