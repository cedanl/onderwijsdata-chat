"""query_data: filteren, selecteren en aggregeren op een geladen dataset.

Eén tool voor CBS, DUO en RIO: de data_key uit get_cbs_data, get_duo_data of
get_rio_data wijst naar een DataFrame in de store. Bronspecifieke controles
komen van de bronmodules zelf: de CBS-dimensiecontrole (#162) en de onderdrukte
cellen (DUO -1, CBS '.') die met de selectie meereizen (#171, #862).
"""

import difflib
import json
import logging
from dataclasses import dataclass, field

import pandas as pd

from core.config import DUO_ROW_LIMIT

from . import (
    afhankelijkheid,
    bron_ids,
    canoniek,
    cbs_afronding,
    dekking,
    diplomasom,
    duo,
    fouten,
    fusies,
    instelling,
    kleine_aantallen,
    optelbaar,
    periode,
    regiolocaties,
    store,
)
from .canoniek import parse_filter_key
from .catalog import resources_met_kolom
from .cbs import check_aggregation, check_dimensions_pinned
from .rio import rio_filters

logger = logging.getLogger(__name__)

_SUPPORTED_OPS = frozenset({"eq", "gte", "lte", "in"})
GEWOGEN = "weighted_mean"
_ALLOWED_AGG = {"sum", "mean", GEWOGEN, "count", "nunique", "size", "min", "max"}
# Alleen deze rekenen met getallen. count, nunique en size tellen de oorspronkelijke
# waarden: een tekst- of UUID-kolom numeriek maken gaf overal 0 (#411).
NUMERIEKE_AGG = frozenset({"sum", "mean", GEWOGEN, "min", "max"})
# Hulpkolommen van een gewogen gemiddelde tijdens de groepering; ze komen nooit in het resultaat (#1017).
_TELLER, _NOEMER = "__gewogen_teller__", "__gewogen_noemer__"

# Grenzen voor de suggesties bij een leeg filterresultaat. Het scannen van
# unieke waarden is lineair in de kolomlengte, vandaar een bovengrens.
_SUGGESTIE_MAX_UNIEK = 500
_SUGGESTIE_AANTAL = 3
_SUGGESTIE_DREMPEL = 0.6
_MAX_INSTELLINGSLABELS = 5


def _coerce_pair(a, b):
    """Coerce two values to a comparable pair (float preferred, str fallback)."""
    try:
        return float(a), float(b)
    except (ValueError, TypeError):
        return str(a).lower(), str(b).lower()


def _stap(filters, columns, group_by, aggregate, weights=None) -> str:
    """De selectie in woorden, met de argumenten zoals het model ze gaf (#118)."""
    delen = [
        ("filters", filters),
        ("kolommen", columns),
        ("groepering", group_by),
        ("aggregatie", aggregate),
        ("gewichten", weights),
    ]
    return "; ".join(
        f"{naam} {json.dumps(waarde, ensure_ascii=False, default=str)}" for naam, waarde in delen if waarde
    )


def stapfilters(stap: str | None) -> dict:
    """De filters van een selectie uit haar `stap` ("filters {…}; kolommen […]", `_stap`), of {} zonder filters."""
    if not stap or not stap.startswith("filters "):
        return {}
    try:
        filters, _ = json.JSONDecoder().raw_decode(stap, len("filters "))
    except ValueError:
        return {}
    return filters if isinstance(filters, dict) else {}


def _kenmerk(group_by) -> str:
    """Het kenmerk van een selectie voor de bestandsnaam van haar CSV: haar groepering, anders alleen "selectie"."""
    return f"per {' '.join(group_by)}" if group_by else "selectie"


def _resource_hint(known, col: str) -> str:
    """Wijs bij een kolom die in deze DUO-resource ontbreekt naar de resource die hem wel noemt (#173)."""
    if not known or known.bron != "duo":
        return ""
    andere = [(i, naam) for i, naam in resources_met_kolom(known.dataset, col) if i != known.resource]
    if not andere:
        return ""
    voorstellen = "; ".join(
        f"resource {i} ('{naam}'): get_duo_data('{known.dataset}', {i})" for i, naam in andere[:_SUGGESTIE_AANTAL]
    )
    return (
        f". Dat geldt alleen voor dit bestand: een andere resource van deze dataset heeft of noemt "
        f"'{col.lower()}': {voorstellen}."
    )


def _zonder_voorloopnullen(tekst: str) -> str:
    return tekst.lstrip("0") or "0"


def _codemasker(series: pd.Series, vals: list) -> tuple[pd.Series, dict[str, str]]:
    """Het masker voor eq/in, en per waarde hoe hij gelezen is als de code zonder voorloopnul kwam (#542).

    riodata 0.5.0 laadt DUO-codekolommen als tekst met voorloopnul ('0363'); het model schrijft 363 en
    kreeg 0 rijen. Eerst exact (zonder hoofdletters); matcht niets en bestaan alle waarden uit cijfers,
    dan zonder voorloopnullen. Staan 363 en 0363 allebei in de kolom, dan wint de exacte vergelijking.
    """
    tekst = series.astype(str)
    masker = tekst.str.lower().isin({str(v).lower() for v in vals})
    if masker.any() or not all(str(v).isdigit() for v in vals):
        return masker, {}
    kaal = tekst.map(_zonder_voorloopnullen)
    cijfers = tekst.str.isdigit()
    masker = cijfers & kaal.isin({_zonder_voorloopnullen(str(v)) for v in vals})
    gelezen = {
        str(v): ", ".join(sorted(tekst[masker & (kaal == _zonder_voorloopnullen(str(v)))].unique())) for v in vals
    }
    return masker, {w: g for w, g in gelezen.items() if g}


def _lezing(col: str, gelezen: dict[str, str]) -> str:
    return (
        f"Filter {col}: {'; '.join(f'{w} gelezen als {g}' for w, g in gelezen.items())} "
        "(de kolom is tekst met voorloopnul)."
    )


def _apply_filters(df, filters: dict, known=None, per_instelling: bool = False):
    """(gefilterd, fout, lezingen, verbreed): de lezingen zeggen welke code zonder voorloopnul is gelezen (#542);
    verbreed per regiofilter (kolom, waarden, codes) de instellingen die er via een onderwijslocatie bij kwamen (#744).

    Alleen als het resultaat per instelling blijft (`per_instelling`) komen die instellingen erbij: in een totaal over
    instellingen heen zouden ze met al hun studenten meetellen. Daar blijft het filter op de hoofdvestiging, met een
    lezing die zegt wie er niet in zit."""
    lezingen: list[str] = []
    verbreed: list[tuple[str, list, frozenset[str]]] = []
    for key, val in filters.items():
        col, op = parse_filter_key(key)

        if col not in df.columns:
            return (
                None,
                f"Kolom '{col}' bestaat niet. Beschikbare kolommen: {list(df.columns)}{_resource_hint(known, col)}",
                [],
                [],
            )
        if op not in _SUPPORTED_OPS:
            return None, f"Onbekende operator '{op}' in filter '{key}'. Ondersteunde operatoren: gte, lte, in.", [], []

        series = df[col]

        if op in ("eq", "in"):
            waarden = val if isinstance(val, list) else [val]
            masker, gelezen = _codemasker(series, waarden)
            if gelezen:
                lezingen.append(_lezing(col, gelezen))
            verbreding = regiolocaties.erbij(df, col, waarden, masker, known)
            if (erbij := verbreding.codes) and per_instelling:
                masker = masker | df[regiolocaties.CODEKOLOM].astype(str).str.strip().isin(erbij)
                verbreed.append((col, waarden, erbij))
            elif erbij:
                lezingen.append(regiolocaties.niet_in_totaal(col, waarden, len(erbij)))
            if verbreding.voorbehoud:  # een storing bij DUO of RIO is geen stilte (#970)
                lezingen.append(verbreding.voorbehoud)
            df = df[masker]
        elif op == "gte":
            df = df[series.apply(lambda v, t=val: _coerce_pair(v, t)[0] >= _coerce_pair(v, t)[1])]
        elif op == "lte":
            df = df[series.apply(lambda v, t=val: _coerce_pair(v, t)[0] <= _coerce_pair(v, t)[1])]

    return df, None, lezingen, verbreed


def _per_instelling(group_by: list[str] | None, aggregate: dict | None) -> bool:
    """Blijft het resultaat per instelling: geen aggregatie, of een groepering op de instelling (#744)?"""
    return not aggregate or bool(set(group_by or ()) & {"INSTELLINGSCODE", "INSTELLINGSNAAM"})


def _nevenlocaties(df: pd.DataFrame, verbreed: list[tuple[str, list, frozenset[str]]]) -> tuple:
    """Wie alleen via een onderwijslocatie in de selectie `df` kwam, per regiofilter (#744)."""
    return tuple(
        n for kolom, waarden, codes in verbreed for n in regiolocaties.nevenlocaties(df, kolom, waarden, codes)
    )


def _validate_aggregation(df, group_by, aggregate, weights=None):
    if bool(group_by) != bool(aggregate):
        return "group_by en aggregate moeten samen worden meegegeven."
    missing_gb = [c for c in group_by if c not in df.columns]
    if missing_gb:
        return f"group_by kolommen niet gevonden: {missing_gb}. Beschikbaar: {list(df.columns)}"
    missing_agg = [c for c in aggregate if c not in df.columns]
    if missing_agg:
        return f"aggregate kolommen niet gevonden: {missing_agg}. Beschikbaar: {list(df.columns)}"
    bad_fns = {f for f in aggregate.values() if f not in _ALLOWED_AGG}
    if bad_fns:
        return f"Ongeldige aggregatiefuncties: {bad_fns}. Toegestaan: {sorted(_ALLOWED_AGG)}"
    return _gewichtfout(df, group_by, aggregate, weights or {})


_GEWICHT_VOORBEELD = (
    'bijv. aggregate={"nse_algemeen": "weighted_mean"} met weights={"nse_algemeen": "nse_respondenten"}'
)


def _gewichtfout(df, group_by, aggregate, weights) -> str | None:
    """Waarom de gewichten niet bruikbaar zijn, of None (#1017). Het model kiest het gewicht; de code toetst het."""
    if not isinstance(weights, dict):
        return f"weights is een object met per kolom van weighted_mean de gewichtskolom, {_GEWICHT_VOORBEELD}."
    if zonder := [c for c, fn in aggregate.items() if fn == GEWOGEN and not weights.get(c)]:
        return (
            f"weighted_mean vraagt een gewicht in weights voor {zonder}: de kolom met het aantal waarnaar je weegt "
            f"(respondenten, studenten), {_GEWICHT_VOORBEELD}. Zonder gewicht: gebruik 'mean' (ongewogen)."
        )
    if los := [c for c in weights if aggregate.get(c) != GEWOGEN]:
        return f"weights geldt alleen voor kolommen met weighted_mean in aggregate; niet voor {los}."
    for kolom, gewicht in weights.items():
        if fout := _gewichtskolomfout(df, group_by, kolom, gewicht):
            return fout
    return None


def _gewichtskolomfout(df, group_by, kolom: str, gewicht) -> str | None:
    if not isinstance(gewicht, str) or gewicht not in df.columns:
        return f"Gewichtskolom {gewicht!r} voor '{kolom}' niet gevonden. Beschikbaar: {list(df.columns)}"
    if gewicht in group_by:
        return f"Gewichtskolom '{gewicht}' staat ook in group_by: weeg naar een kolom die je niet groepeert."
    getallen = pd.to_numeric(df[gewicht], errors="coerce")
    if getallen.isna().all():
        return f"Gewichtskolom '{gewicht}' voor '{kolom}' is niet numeriek: geen enkele waarde is een getal."
    if (getallen < 0).any():
        return (
            f"Gewichtskolom '{gewicht}' voor '{kolom}' heeft een negatieve waarde: een gewicht is een aantal "
            "(respondenten, studenten), geen verschil of saldo."
        )
    return None


def _som_of_leeg(series):
    """Som, maar leeg als er geen enkele waarde is: onderdrukt is niet nul (#394)."""
    return series.sum(min_count=1)


def _gewichten(aggregate, weights) -> dict[str, str]:
    """Per kolom met weighted_mean de gewichtskolom (na de validatie altijd aanwezig)."""
    return {col: (weights or {})[col] for col, fn in aggregate.items() if fn == GEWOGEN}


def _bruikbaar(df, col: str, gewicht: str) -> tuple[pd.Series, pd.Series]:
    """(waarde, gewicht) als getallen, leeg waar een van beide leeg of onleesbaar is: die rij telt niet mee."""
    waarde, w = pd.to_numeric(df[col], errors="coerce"), pd.to_numeric(df[gewicht], errors="coerce")
    beide = waarde.notna() & w.notna()
    return waarde.where(beide), w.where(beide)


def _gewogen_hulpkolommen(df, gewogen: dict[str, str]) -> dict[str, pd.Series]:
    """Per gewogen kolom de teller (waarde * gewicht) en de noemer (gewicht), alleen op bruikbare rijen."""
    hulp = {}
    for col, gewicht in gewogen.items():
        waarde, w = _bruikbaar(df, col, gewicht)
        hulp[_TELLER + col], hulp[_NOEMER + col] = waarde * w, w
    return hulp


def _deel_gewogen(agg, gewogen: dict[str, str]):
    """Teller door noemer per groep, onder de naam van de waardekolom; noemer leeg of 0 geeft null, nooit 0."""
    for col in gewogen:
        noemer = agg.pop(_NOEMER + col)
        agg[_TELLER + col] = agg[_TELLER + col] / noemer.where(noemer != 0)
    return agg.rename(columns={_TELLER + col: col for col in gewogen})


def _apply_aggregation(df, group_by, aggregate, weights=None):
    df = df.copy()
    for col, fn in aggregate.items():
        if fn in NUMERIEKE_AGG:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    gewogen = _gewichten(aggregate, weights)
    fns: dict = {}
    for col, fn in aggregate.items():
        if fn == GEWOGEN:
            fns[_TELLER + col] = fns[_NOEMER + col] = _som_of_leeg
        else:
            fns[col] = _som_of_leeg if fn == "sum" else fn
    df = df.assign(**_gewogen_hulpkolommen(df, gewogen))
    return _deel_gewogen(df.groupby(group_by, dropna=False).agg(fns).reset_index(), gewogen)


def _groepsnamen(rijen, group_by) -> str:
    return ", ".join("/".join(f"{g}={rij[g]}" for g in group_by) for rij in rijen[group_by].to_dict(orient="records"))


def _lege_groepen_noten(
    agg, group_by, aggregate, nog_niet: pd.DataFrame | None = None, onderdrukt: pd.DataFrame | None = None
) -> list[str]:
    """Per som-kolom de groepen zonder één waarde: daar staat null, en dat is geen 0 (#394).

    `nog_niet` en `onderdrukt`: per groep de cohortcellen die CBS nog niet publiceerde (#1367) en de onderdrukte
    cellen, uitgelijnd op `agg`. Een lege groep met alleen nog niet gepubliceerde cellen heet zo, niet onderdrukt."""
    noten = []
    for col, fn in aggregate.items():
        if fn != "sum" or not (leeg := agg[agg[col].isna()]).size:
            continue
        later = leeg.index.isin(_groepen_met(nog_niet, col)) & ~leeg.index.isin(_groepen_met(onderdrukt, col))
        if leeg[~later].size:
            noten.append(
                f"'{col}' is voor {_groepsnamen(leeg[~later], group_by)} volledig onderdrukt of leeg (null): niet "
                "vast te stellen. Noem dit 'onderdrukt', nooit 0."
            )
        if leeg[later].size:
            noten.append(
                f"'{col}' is voor {_groepsnamen(leeg[later], group_by)} leeg (null): nog niet gepubliceerd door CBS. "
                "Noem dit 'nog niet gepubliceerd', nooit 0."
            )
    return noten


def _groepen_met(cellen: pd.DataFrame | None, col: str) -> pd.Index:
    """De groepen (rijen van het aggregaat) met minstens één cel in `col`."""
    if cellen is None or col not in cellen.columns:
        return pd.Index([])
    return cellen.index[cellen[col].gt(0)]


def _gewogen_noten(df, agg, group_by, aggregate, weights) -> list[str]:
    """Per gewogen kolom de rijen die niet meetelden en de groepen zonder één bruikbare rij (null, nooit 0) (#1017)."""
    noten = []
    for col, gewicht in _gewichten(aggregate, weights).items():
        waarde, _ = _bruikbaar(df, col, gewicht)
        if n := int(waarde.isna().sum()):
            noten.append(
                f"'{col}' gewogen naar '{gewicht}': {n} rijen niet meegeteld in teller en noemer (lege of "
                "onleesbare waarde of gewicht, ook onderdrukte cellen)."
            )
        if (leeg := agg[agg[col].isna()]).size:
            noten.append(
                f"'{col}' (gewogen gemiddelde) is voor {_groepsnamen(leeg, group_by)} leeg (null): geen rij met een "
                f"waarde én een gewicht boven 0 in '{gewicht}'. Niet vast te stellen; noem dit 'onbekend', nooit 0."
            )
    return noten


def _filter_suggesties(origineel, filters: dict) -> dict:
    """Dichtstbijzijnde bestaande waarden per filterkolom, voor een leeg resultaat.

    Zonder deze hint krijgt het model alleen `0 rijen` terug en moet het zelf
    raden of de spelling, de kolom of de waarde zelf het probleem is.
    """
    hints: dict = {}
    for key, val in filters.items():
        col, op = parse_filter_key(key)
        if col not in origineel.columns:
            continue
        kolom = origineel[col]
        if op in ("eq", "in"):
            aanwezig = [str(v) for v in kolom.dropna().unique()[:_SUGGESTIE_MAX_UNIEK]]
            gezocht = str(val[0] if isinstance(val, list) and val else val)
            dichtbij = difflib.get_close_matches(gezocht, aanwezig, n=_SUGGESTIE_AANTAL, cutoff=_SUGGESTIE_DREMPEL)
            hints[col] = dichtbij or aanwezig[:_SUGGESTIE_AANTAL]
        elif op in ("gte", "lte"):
            numeriek = pd.to_numeric(kolom, errors="coerce").dropna()
            if not numeriek.empty:
                hints[col] = f"bereik in de data: {numeriek.min()} t/m {numeriek.max()}"
    return hints


def _empty_melding(data_key: str, complete: bool) -> str:
    if complete:
        return (
            "Het filter leverde 0 rijen op. Controleer de waarden hieronder voor je concludeert dat de data ontbreekt."
        )
    melding = (
        "Het filter leverde 0 rijen op in deze pagina. Niet in deze pagina is niet hetzelfde als niet in de "
        "bron: de data is één afgekapte pagina."
    )
    known = store.meta(data_key)
    if known and known.bron == "rio" and (allowed := rio_filters(known.dataset)):
        melding += f" Filter op de server: get_rio_data('{known.dataset}', filters={{...}}) met een van {allowed}."
    return melding


_ONDERDRUKT = " (onderdrukte cellen)"


def _groepsnoten(gemarkeerd: set[str], maten: dict[str, str], bron: str) -> list[str]:
    """Wat een gemarkeerde rij betekent: bij een som een ondergrens, bij een andere maat niet (#866)."""
    teken = duo.celteken(bron)
    noten = []
    if any(maten.get(kolom, "sum") == "sum" for kolom in gemarkeerd):
        noten.append(
            f"Een rij met '<kolom>{_ONDERDRUKT}' bevat in die groep onderdrukte cellen ({teken}): alleen dat "
            "totaal is een ondergrens, de andere totalen zijn exact. Noem niet elke groep een ondergrens."
        )
    if any(maten.get(kolom, "sum") != "sum" for kolom in gemarkeerd):
        noten.append(
            f"Een rij met '<kolom>{_ONDERDRUKT}' bij een gemiddelde, minimum, maximum of telling: die waarde is "
            f"berekend zonder de onderdrukte cellen ({teken}) in die groep. Dat is geen ondergrens."
        )
    return noten


def _met_onderdrukte_cellen(rows: list[dict], df: pd.DataFrame, cells: pd.DataFrame) -> set[str]:
    """Zet bij elk groepstotaal met onderdrukte cellen het aantal ernaast (CH-07); de kolommen waar dat gebeurde.

    Zonder dit zei de melding 'totalen' en noemde het antwoord elke groep een ondergrens.
    Alleen in de tool-output: de store houdt de tabel van de bron.
    """
    gemarkeerd: set[str] = set()
    for row, index in zip(rows, df.index, strict=True):
        if index not in cells.index:
            continue
        for kolom, n in cells.loc[index].items():
            if n:
                row[f"{kolom}{_ONDERDRUKT}"] = int(n)
                gemarkeerd.add(str(kolom))
    return gemarkeerd


def _met_ondergrens(rows: list[dict], df: pd.DataFrame, vier: pd.DataFrame) -> None:
    """Zet bij een som met als-4-cellen de ondergrens ernaast: het werkelijke totaal ligt ertussen (#406)."""
    for row, index in zip(rows, df.index, strict=True):
        if index not in vier.index:
            continue
        for kolom, n in vier.loc[index].items():
            if n and row.get(kolom) is not None:
                laag, _ = kleine_aantallen.bereik(row[kolom], int(n))
                row[f"{kolom} (ondergrens bij 1-4 als 4)"] = laag


@dataclass
class _Selectie:
    """De selectie tussen de stappen van query_data: de data, haar onderdrukte en als-4-cellen, en de noten."""

    df: pd.DataFrame
    cells: pd.DataFrame
    vier: pd.DataFrame | None
    vier_totaal: int | None
    notes: list[str] = field(default_factory=list)
    maten: dict[str, str] = field(default_factory=dict)  # kolom -> aggregatie, na een groepering (#866)
    som_over: tuple[str, ...] = ()  # de diplomasoorten die de som optelt (#1300)

    def ondergrenscellen(self) -> pd.DataFrame:
        """De cellen die een waarde tot ondergrens maken: na een groepering alleen die van een som (#866)."""
        if not self.maten or self.cells.empty:
            return self.cells
        return self.cells[[c for c in self.cells.columns if self.maten.get(c) == "sum"]]


def _leeg_resultaat(data_key: str, complete: bool, origineel: pd.DataFrame, filters: dict) -> str:
    return json.dumps(
        {
            "data_key": data_key,
            **store.rijtelling(0, complete),
            "rijen": [],
            "melding": _empty_melding(data_key, complete),
            "suggesties": _filter_suggesties(origineel, filters),
        },
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )


def _instellingslabels(df: pd.DataFrame, known, gedekt: dict) -> dict | None:
    """Bij een paar instellingen de naam naast de code: 30TX is Aeres, niet de HU (#143)."""
    if known and 0 < len(gedekt.get("instellingen") or ()) <= _MAX_INSTELLINGSLABELS:
        return instelling.namen(df, known.instellingskolom)
    return None


def _kolomfout(data_key: str, df: pd.DataFrame, columns, group_by, aggregate) -> str | None:
    """Ontbrekende kolommen en de CBS-dimensiecontrole (#162), vóór de kolomselectie:
    daarna zijn weggeselecteerde dimensies onzichtbaar."""
    if columns and (missing := [c for c in columns if c not in df.columns]):
        return f"Kolommen niet gevonden: {missing}. Beschikbaar: {list(df.columns)}"
    if aggregate:
        return check_aggregation(data_key, df, keep=group_by or [])
    if columns:
        return check_dimensions_pinned(data_key, df, keep=columns)
    return None


def _per_jaar(data_key: str, df: pd.DataFrame, columns, known, kolom: str | None) -> dict:
    """Onderdrukte cellen per jaar, vóór kolomkeuze en aggregatie: daarna is de periodekolom er
    misschien niet meer (CH-07)."""
    if not known or kolom not in df.columns:
        return {}
    cellen = duo.select_cells(duo.sentinel_cells(data_key), df[columns] if columns else df)
    return duo.per_periode(cellen, df[kolom], known.bron)


def _selectie(data_key: str, df: pd.DataFrame, known) -> _Selectie:
    vier = kleine_aantallen.vier_cellen(df) if known and known.vier_regel else None
    return _Selectie(
        df=df,
        cells=duo.select_cells(duo.sentinel_cells(data_key), df),
        vier=vier,
        vier_totaal=int(vier.to_numpy().sum()) if vier is not None else None,
    )


def _aggregeer(sel: _Selectie, data_key: str, group_by: list[str] | None, aggregate, weights=None) -> _Selectie | str:
    """De groepering, met de cellen die meegaan naar elke groep; een foutmelding als ze niet kan."""
    if err := _validate_aggregation(sel.df, group_by, aggregate, weights):
        return err
    if err := next((f for c, fn in aggregate.items() if fn == "sum" and (f := optelbaar.somfout(data_key, c))), None):
        return err
    group_by = group_by or []  # na de validatie niet leeg: group_by en aggregate komen samen
    agg = _apply_aggregation(sel.df, group_by, aggregate, weights)
    # Juist hier telt de melding: dit is waar het getal ontstaat dat de gebruiker
    # leest, en onderdrukte cellen in de selectie maken een totaal een ondergrens;
    # een gemiddelde, minimum of telling is alleen zonder die cellen berekend (#866).
    # Een gewichtskolom die zelf niet geaggregeerd wordt, telt als het gewogen gemiddelde dat ze draagt (#1017).
    maten = {**dict.fromkeys(_gewichten(aggregate, weights).values(), GEWOGEN), **aggregate}
    notes = _onderdrukkingsnoten(duo.count_cells(sel.cells), maten, bron_ids.bron_van(data_key))
    cells = duo.aggregate_cells(sel.cells, sel.df, group_by, agg)
    nog_niet = duo.aggregate_cells(duo.nog_niet_gepubliceerde_cellen(data_key, sel.df), sel.df, group_by, agg)
    notes += _lege_groepen_noten(agg, group_by, aggregate, nog_niet, cells)
    notes += _gewogen_noten(sel.df, agg, group_by, aggregate, weights)
    if noot := cbs_afronding.van_key(data_key):
        notes.append(noot)
    vier = sel.vier
    if vier is not None and sel.vier_totaal:
        notes += kleine_aantallen.noten({str(c): int(n) for c, n in vier.sum().items() if n})
        vier = duo.aggregate_cells(vier, sel.df, group_by, agg)
    # Een som over bachelor, master en vervolg is een som van diploma's, geen aantal personen (#1300).
    if som_over := diplomasom.soorten_in_som(sel.df, group_by, aggregate):
        notes.append(diplomasom.somnoot(som_over))
    return _Selectie(
        df=agg,
        cells=cells,
        vier=vier,
        vier_totaal=sel.vier_totaal,
        notes=notes,
        maten=dict(aggregate),
        som_over=som_over,
    )


def _onderdrukkingsnoten(tellingen: dict[str, int], aggregate: dict[str, str], bron: str) -> list[str]:
    """Per kolom de noot bij haar maat: een som (of een groepeerkolom) is een ondergrens, een andere maat niet."""
    anders = {kolom: n for kolom, n in tellingen.items() if aggregate.get(kolom, "sum") != "sum"}
    som = {kolom: n for kolom, n in tellingen.items() if kolom not in anders}
    return duo.sentinel_notes(som, bron) + duo.zonder_cellen_noten(anders, aggregate, bron)


def _bewaar(data_key: str, sel: _Selectie, filters, columns, group_by, aggregate, weights, gedekt: dict) -> str:
    """De afgeleide key van een selectie; de key zelf als er niets gekozen is.

    De key is de digest van het canonieke plan (#342): dezelfde selectie in een andere
    spelling krijgt dezelfde key. De oude md5-key blijft als alias werken voor bewaarde
    recepten en dashboards.
    """
    if not (filters or columns or group_by):
        return data_key
    result_key = f"{data_key}:{canoniek.selectie_digest(filters, columns, group_by, aggregate, weights)}"
    store.derive(
        data_key,
        result_key,
        sel.df,
        stap=_stap(filters, columns, group_by, aggregate, weights),
        kenmerk=_kenmerk(group_by),
        vier_cellen=sel.vier_totaal,
        **({"som_over": sel.som_over} if sel.som_over else {}),
        **gedekt,
    )
    # De afgeleide data is al gemaskeerd, dus put() vindt hier niets. De cellen
    # van de selectie reizen wel mee: het totaal blijft een ondergrens. Een gemiddelde
    # is geen ondergrens, dus die cellen niet: het Telling-blok leest ze hier (#866).
    duo.record_sentinel_cells(result_key, sel.ondergrenscellen(), groepen=bool(group_by or aggregate))
    duo.erf_nog_niet_gepubliceerd(data_key, result_key, None if group_by or aggregate else sel.df)  # #1367
    if not weights:  # een gewogen selectie bestond vóór #342 niet, dus ook geen oude key (#1017)
        store.alias(canoniek.legacy_selectie_key(data_key, filters, columns, group_by, aggregate), result_key)
    return result_key


def _rijen(sel: _Selectie, known, maximum: int, gegroepeerd: bool, bron: str) -> list[dict]:
    """De rijen voor het model, met de grenzen per groep ernaast; de noten erbij in `sel`."""
    afronden = duo.is_prognose(known)
    if afronden:
        sel.notes.append(duo.PROGNOSE_NOOT)
    getoond = sel.df.head(maximum)
    rows = [{k: duo.json_waarde(v, afronden) for k, v in row.items()} for row in getoond.to_dict(orient="records")]
    if sel.vier is not None and sel.vier_totaal and gegroepeerd:
        _met_ondergrens(rows, getoond, sel.vier)
    if gegroepeerd and (gemarkeerd := _met_onderdrukte_cellen(rows, getoond, sel.cells)):
        sel.notes += _groepsnoten(gemarkeerd, sel.maten, bron)
    return rows


def _waarschuwing(complete: bool, total: int, maximum: int, n_cols: int) -> str | None:
    warnings = [] if complete else [store.ONVOLLEDIG]
    if total > maximum:
        warnings.append(
            f"Eerste {maximum} van {total} rijen teruggegeven "
            f"({n_cols} kolommen × {maximum} rijen). Verfijn je filters of selecteer minder kolommen."
        )
    return " ".join(warnings) or None


def _resultaat(result_key: str, sel: _Selectie, known, labels, complete: bool, max_rows: int, gegroepeerd: bool) -> str:
    n_cols = len(sel.df.columns)
    maximum = max(30, min(max_rows, 2000 // max(n_cols, 1)))
    total = len(sel.df)
    rows = _rijen(sel, known, maximum, gegroepeerd, bron_ids.bron_van(result_key))
    result: dict = {"data_key": result_key, **store.rijtelling(total, complete), "rijen": rows}
    if known and known.scriptconstanten:
        # Een eigen berekening maakte deze getallen; ook hier zijn ze geen bron (CH-27, #456).
        result[afhankelijkheid.SCRIPTCONSTANTEN] = list(known.scriptconstanten)
    if labels:
        result["instellingen"] = labels
    if sel.notes:
        result["databewerking"] = sel.notes
    if waarschuwing := _waarschuwing(complete, total, maximum, n_cols):
        result["waarschuwing"] = waarschuwing
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"), default=str)


def query_data(
    data_key: str,
    filters: dict | None = None,
    columns: list[str] | None = None,
    max_rows: int = DUO_ROW_LIMIT,
    group_by: list[str] | None = None,
    aggregate: dict[str, str] | None = None,
    weights: dict[str, str] | None = None,
) -> str:
    df = store.get(data_key)
    if df is None:
        return fouten.onbekende_key(data_key)
    if weights and not aggregate:
        return f"weights hoort bij aggregate met weighted_mean en group_by, {_GEWICHT_VOORBEELD}."

    known = store.meta(data_key)
    complete = store.volledig(data_key)
    if not complete and (group_by or aggregate):
        return store.ONVOLLEDIG

    lezingen: list[str] = []
    nevenlocaties: tuple = ()
    if filters:
        # Schooljaarspelling eerst naar de spelling van de data; buiten het vocabulaire weigeren (#342).
        # De tellogregels voeden de reparatie-/weigeringsgraad van #347; periodewaarden zijn
        # jaartallen of codes, geen vraagtekst (#475).
        hersteld, fout = canoniek.herstel_perioden(filters, df, known.periodekolom if known else None, complete)
        if fout:
            logger.info("PERIODE_WEIGERING key=%s", data_key)
            return fout
        if hersteld != filters:
            anders = [naam for naam in filters if hersteld.get(naam) != filters[naam]]
            logger.info("PERIODE_HERSTEL key=%s kolommen=%s", data_key, anders)
        filters = hersteld
        gefilterd, err, lezingen, verbreed = _apply_filters(
            df, filters, known, per_instelling=_per_instelling(group_by, aggregate)
        )
        if err:
            return err
        if len(gefilterd) == 0:
            return _leeg_resultaat(data_key, complete, df, filters)
        df = gefilterd
        nevenlocaties = _nevenlocaties(df, verbreed)

    # Wat de selectie bevat, vóór kolomkeuze en aggregatie (#187, #143).
    gedekt = dekking.van(df, known)
    # Gaf RIO de fusies niet, dan ziet ook het model dat, niet alleen het Telling-blok (#970).
    lezingen += fusies.niet_nagegaan(gedekt.get("fusies", ()))
    if nevenlocaties:
        # De vaste regel van #744: in de toolresponse voor het model, op de selectie voor het Telling-blok.
        gedekt["nevenlocaties"] = tuple(dict.fromkeys((*gedekt["nevenlocaties"], *nevenlocaties)))
        lezingen += regiolocaties.regels(nevenlocaties)
    labels = _instellingslabels(df, known, gedekt)
    if err := _kolomfout(data_key, df, columns, group_by, aggregate):
        return err
    kolom = known.periodekolom if known else None
    per_jaar = _per_jaar(data_key, df, columns, known, kolom)

    sel = _selectie(data_key, df[columns] if columns else df, known)
    cellen_noot = duo.cellen_noot(sel.cells)
    # Lege cohortcellen na de laatste publicatie zijn geen onderdrukte cellen (#1367): een eigen noot, op de rijen van
    # de selectie vóór kolomkeuze, zodat het startjaar ook te noemen is als het model die kolom niet kiest.
    cellen_noot += duo.nog_niet_gepubliceerd_noot(data_key, df, columns)
    gegroepeerd = bool(group_by or aggregate)
    if gegroepeerd:
        group_by = periode.met_labelkolom_in_groep(sel.df, group_by)
        geaggregeerd = _aggregeer(sel, data_key, group_by, aggregate, weights)
        if isinstance(geaggregeerd, str):
            return geaggregeerd
        sel = geaggregeerd
    sel.notes += lezingen + cellen_noot + duo.periode_noot(per_jaar, kolom or "", bron_ids.bron_van(data_key))

    result_key = _bewaar(data_key, sel, filters, columns, group_by, aggregate, weights, gedekt)
    return _resultaat(result_key, sel, known, labels, complete, max_rows, gegroepeerd)
