import json as _json
import logging
import math
import re
import urllib.request
import zlib
from collections import Counter
from dataclasses import dataclass

import plotly.express as px
import plotly.graph_objects as go

from core.logging_util import foutkenmerk

from . import cbs_afronding, cbs_meta, duo, fouten, grafiekregels, kaartlocaties, periode, store, trendbreuken
from . import ondergrens as ondergrens_mod
from .diplomasom import soorten_in_grafiek, titel_met_som
from .exportnoten import herkomstregels
from .getal import nl_getal
from .indeling import indeling_in_woorden, indelingsregel, titel_met_indeling
from .kolomlabel import kolomlabel, leesbaar, waardelabels

logger = logging.getLogger(__name__)

# Het palet van de reeksen (#1264): elke kleur haalt 3:1 contrast (WCAG 2.2 AA, 1.4.11) op het lichte (#FFFFFF, het
# rapport #F9FAFB) en het donkere thema (#1E293B, het rapport #111827); test_grafiekregels.py meet het. De eerste is
# het Npuls-blauw en de accentkleur: één reeks, of de eigen instelling die `highlight` uitlicht. De andere gaan per
# reeks naar haar code (BRIN, bron, sector), niet naar haar plek in de volgorde (`reekskleuren`). Okabe-Ito was de
# basis; geel, oranje, lichtblauw en zwart haalden het contrast niet.
_PALETTE = ["#3D68EC", "#D55E00", "#009E73", "#A855F7", "#B8860B", "#1F8FA6", "#D14B8F"]
_ACCENT = _PALETTE[0]
_REEKSPALET = _PALETTE[1:]
_HIGHLIGHT_GREY = "#808080"

# Boven dit aantal punten overlappen waardelabels elkaar (#22).
_MAX_LABELED_POINTS = 20

_CHART_TYPE_LABELS = {
    "bar": "Staafgrafiek",
    "line": "Lijngrafiek",
    "scatter": "Spreidingsdiagram",
    "pie": "Taartdiagram",
    "histogram": "Histogram",
    "sankey": "Sankey-diagram",
}
# De namen in het rapportvenster (#996): de grafiektypen en de kaart van create_choropleth_map.
GRAFIEKLABELS = {**_CHART_TYPE_LABELS, "kaart": "Kaart"}

_MARGE = {"t": 60, "b": 50, "l": 70, "r": 20}

# De legenda horizontaal onder de x-as: rechts ernaast kostte hij een derde van de breedte en op
# een telefoon bijna alles, boven botst hij met de titel. Onderaan de figuur (container) duwt hij
# de ondermarge op in plaats van over de astitel te vallen.
_LEGENDA_ONDER = {"orientation": "h", "x": 0, "xanchor": "left", "yref": "container", "y": 0, "yanchor": "bottom"}

_LAYOUT_BASE = {
    "font": {"family": "Inter, Arial, sans-serif", "size": 13},
    "plot_bgcolor": "white",
    "paper_bgcolor": "white",
    "margin": _MARGE,
    "legend": {"bgcolor": "rgba(255,255,255,0.8)", "bordercolor": "#ddd", "borderwidth": 1, **_LEGENDA_ONDER},
}

# "Mbo-studenten perprovincie": "per" vast aan een niveauwoord in de titel van het model (#640). Alleen
# deze woorden, aan het begin van een woord, zodat "perspectief" en "personeel" blijven staan.
_PER_NIVEAU = re.compile(r"\b(per)(?=provincie|gemeente|corop|regio)", re.IGNORECASE)


def schone_titel(title: str) -> str:
    """De titel van een grafiek of kaart met de spatie na een vastgeplakt "per"; verder ongewijzigd."""
    return _PER_NIVEAU.sub(r"\1 ", title) if isinstance(title, str) else title


# Nederlandse notatie: punt voor duizendtallen, komma voor decimalen (#22).
_NL_SEPARATORS = ",."

_AXIS_STYLE = {"showgrid": True, "gridcolor": "#f0f0f0", "linecolor": "#ccc", "zeroline": False}

# Plotly's eigen `plotly`-template geeft elke as automargin en een title.standoff van 15: de
# ondermarge groeit dan mee met de legendarijen en de astitel blijft boven de tick-labels. Een
# figuur zonder template (geëxporteerd, of na `layout.pop("template")`) mist dat en dan valt de
# horizontale legenda over de astitel (#575). Hier expliciet, met dezelfde waarden, zodat de
# weergave met de template pixelgelijk blijft.
_AS_AUTOMARGIN = True
_AS_STANDOFF = 15

# Staande staven kantelen veel of lange namen onder de as tot ze onleesbaar zijn (90° in de
# chat, achttien universiteiten op een plotvlak van 60px). Liggend staat elke naam als gewone
# tekst naast zijn staaf.
_MAX_STAANDE_CATEGORIEEN = 8
_MAX_STAAND_LABEL = 12  # tekens: langer past op een telefoon niet meer naast elkaar

# Liggend krijgt elke categorie een rij en groeit de figuur mee, in plaats van de staven te pletten.
_STAAF_HOOGTE = 18  # px per staaf in een rij: het getal erin blijft 11-12px
_RIJ_RUIMTE = 6  # px tussen de rijen
_HOOGTE_RAND = 130  # titel, waardeas en astitel
_MIN_HOOGTE = 340  # de standaardhoogte van een grafiek in de chat
_MAX_HOOGTE = 1200

# Een waardelabel staat boven zijn punt (#22). Het label van het hoogste punt viel boven het plotvlak weg,
# en een label op de eerste of laatste x-waarde werd aan de zijkant afgeknipt (#579). De waardeas loopt
# daarom door tot boven het hoogste label: een deel van het waardebereik, zodat het op elke hoogte klopt
# (op een plotvlak van 160 px, een telefoon, ruim 20 px: de hoogte van een label). Naar binnen wijzende
# randlabels botsten op een telefoon met hun buurlabel, vandaar mag een lijnlabel buiten het plotvlak staan.
_LABEL_KOPRUIMTE = 0.15

# De asbasis van een lijn volgt de eenheid van de waardekolom, niet de keuze van het model (#871, #191). Een telling
# begint op 0: een daling van 2 % oogt anders als een klif. CBS schrijft tellingen als 'aantal', 'absoluut' of in
# duizendtallen; een kolom zonder eenheid (DUO, een eigen rekenkolom) krijgt dezelfde, veilige basis. Een percentage,
# index of bedrag mag afgekapt, maar dan staat dat op de as, zodat de lezer het ziet zonder de tool-output te kennen.
_TELEENHEDEN = frozenset({"aantal", "absoluut", "x 1 000", "x 1000", "aantal x 1 000"})
AS_NIET_BIJ_NUL = "as begint niet bij 0"

# Een staafgrafiek over één meetwaarde is een ranglijst: aflopend op waarde (#894). Categorieën met een eigen volgorde
# (jaren, leeftijdsgroepen, getallen) houden die, en een nul daarin is een waarde, geen lege rij.
_EIGEN_VOLGORDE_KOLOM = re.compile(r"leeftijd|jaar|periode|cohort|kwartaal|maand", re.IGNORECASE)
_EIGEN_VOLGORDE_NAAM = re.compile(
    r"\d+\s*(?:jaar|jr)\b|\bjaar\b|\b(?:jonger|ouder)\b|\d+\s*(?:tot|t/m|-|–)\s*\d+", re.IGNORECASE
)
_JAARTAL = re.compile(r"(?:19|20)\d{2}")
# Een staafgrafiek van de Studiekeuzedatabase is geen ranglijst (#1604): de staven staan zoals de rijen van de tabel.
_IN_TABELVOLGORDE = (
    "De staven staan in de volgorde van de rijen in de tabel (Studiekeuzedatabase: op naam, of de volgorde waar de "
    "gebruiker om vroeg), niet op waarde. Noem de grafiek geen ranglijst."
)

# Een categorienaam tot dit aantal tekens staat er voluit; langer wordt op een woordgrens afgekapt, met de volledige
# naam in de hover (#895). De marge groeit mee met de langste naam, dus dit is de grens waar de staven te smal worden.
_MAX_NAAM_TEKENS = 60

_TIME_KEYWORDS = {
    "JAAR",
    "STUDIEJAAR",
    "PERIODE",
    "PERIODEN",
    "MAAND",
    "KWARTAAL",
    "DATUM",
    "DATE",
    "YEAR",
    "MONTH",
}


def _is_time_axis(col_name: str) -> bool:
    """Detect if column represents time, ook als label (STUDIEJAAR_LABEL, Perioden_label; #240)."""
    return col_name.upper().removesuffix("_LABEL") in _TIME_KEYWORDS


@dataclass(frozen=True)
class Grafiekkeuze:
    """Welke grafiektypen bij de data passen, welk ervan de voorkeur heeft en waarom (#996).

    `reden` is een bijzin ("omdat …") die achter het label van het aanbevolen type past."""

    opties: tuple[str, ...]
    aanbevolen: str
    reden: str


# Zoveel taartpunten leest een mens nog; daarboven wordt een aandeel een staafgrafiek.
MAX_TAARTPUNTEN = 5


def grafiekregel(
    x: str, punten: int | None, is_share: bool = False, stroom: bool = False, kaart: bool = False
) -> Grafiekkeuze:
    """De enige lijst regels voor het grafiektype: `auto` in create_plot en het rapportvenster lezen haar allebei.

    - stromen van herkomst naar bestemming → sankey, of staven per bestemming;
    - een kaart → kaart, of staven per regio;
    - tijd-as, met of zonder groepen → line (trend), of staven; nooit pie;
    - aandeel in hooguit `MAX_TAARTPUNTEN` punten → pie, of staven;
    - anders → bar (vergelijking).

    `punten` is het aantal taartpunten (de categorieën, of de groepen bij color_by); None als het niet bekend is: dan
    geen pie, want of ze passen is niet te zeggen.
    """
    if stroom:
        return Grafiekkeuze(("sankey", "bar"), "sankey", "omdat de data stromen van herkomst naar bestemming zijn")
    if kaart:
        return Grafiekkeuze(("kaart", "bar"), "kaart", "omdat de data per regio zijn")
    if _is_time_axis(x):
        return Grafiekkeuze(("line", "bar"), "line", "omdat de as schooljaren/jaren is")
    if is_share and punten is not None and punten <= MAX_TAARTPUNTEN:
        return Grafiekkeuze(
            ("bar", "pie"), "pie", f"omdat de data een aandeel van een geheel zijn, in hooguit {MAX_TAARTPUNTEN} delen"
        )
    return Grafiekkeuze(("bar",), "bar", "omdat de data categorieën vergelijken")


def taartpunten(data: list[dict], x: str, color_by: str | None = None) -> int:
    """Het aantal taartpunten: de verschillende groepen bij color_by (op een andere kolom dan x), anders de
    verschillende categorieën op de x-as."""
    kolom = color_by if color_by and color_by != x else x
    return len({row.get(kolom) for row in data})


def grafiekkeuze(
    data: list[dict] | None,
    x: str,
    color_by: str | None = None,
    is_share: bool = False,
    stroom: bool = False,
    kaart: bool = False,
) -> Grafiekkeuze:
    """De grafiektypen die bij deze data passen (#996); zonder data (None) weet de regel het aantal punten niet."""
    punten = taartpunten(data, x, color_by) if data is not None else None
    return grafiekregel(x, punten, is_share, stroom, kaart)


def _infer_chart_type(x: str, num_groups: int = 1, is_share: bool = False) -> str:
    """Het grafiektype bij chart_type="auto", met `num_groups` taartpunten: de aanbeveling van `grafiekregel`."""
    return grafiekregel(x, num_groups, is_share).aanbevolen


def resolve_chart_type(
    data: list[dict],
    chart_type: str,
    x: str,
    color_by: str | None = None,
    is_share: bool = False,
) -> str:
    """Het type dat create_plot tekent; de snippet leest het hier ook, zodat ze niet uiteenlopen (#245). Bij "auto" de
    aanbeveling van `grafiekkeuze`, dezelfde als in het rapportvenster (#996)."""
    if chart_type != "auto":
        return chart_type
    return grafiekkeuze(data, x, color_by, is_share).aanbevolen


GEOJSON_URLS = {
    "provincie": "https://cartomap.github.io/nl/wgs84/provincie_2024.geojson",
    "gemeente": "https://cartomap.github.io/nl/wgs84/gemeente_2024.geojson",
    "corop": "https://cartomap.github.io/nl/wgs84/coropgebied_2024.geojson",
}
_GEOJSON_CACHE: dict[str, dict] = {}
# De opmaak van de kaart; het recept (tools/snippet.py) gebruikt dezelfde waarden (#630). Centrum en zoom laten heel
# Nederland zien in een Plotly-figuur van standaardmaat (700 x 450, kleurenbalk en titel eraf); met 52,3 en zoom 6
# viel Limburg onderaan weg (#642). De chat rekent ze zelf uit voor de breedte die de kaart heeft (kaartBeeld.js).
KAART_OPTIES = {
    "center": {"lat": 52.18, "lon": 5.3},
    "zoom": 5.8,
    "map_style": "white-bg",
    "color_continuous_scale": "Blues",
}
# De kolom met de feature-id waartegen de kaart tekent; de locatiekolom van de data houdt de namen (#628).
_KAARTCODE = "kaartcode"
# De naam van het gebied in de GeoJSON, voor het hoverlabel: "Groningen", niet "PV20" (#659).
_KAARTNAAM = "kaartnaam"


def _is_missing(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


# Een categorie zonder naam (#1016): leeg, NaN, of de tekst die pandas of JSON van een lege cel maakt. Alleen deze
# vier; "Onbekend" of "Geen" is een echte naam.
_LEGE_NAMEN = frozenset({"", "nan", "none", "null"})


def _is_lege_naam(waarde) -> bool:
    if isinstance(waarde, str):
        return waarde.strip().casefold() in _LEGE_NAMEN
    return _is_missing(_plain(waarde))


def zonder_naam(aantal: int) -> str:
    """Het aantal niet getekende rijen zonder categorienaam, voor de toolmelding (#1016)."""
    rijen = "1 rij" if aantal == 1 else f"{aantal} rijen"
    return f"{rijen} zonder naam weggelaten"


def _met_naam(data: list[dict], chart_type: str, x: str) -> list[dict]:
    """De rijen met een naam in de categoriekolom; bij scatter en histogram is de x-as een getal en blijft alles."""
    if chart_type not in ("bar", "line", "pie"):
        return data
    return [row for row in data if not _is_lege_naam(row.get(x))]


def _validate_axes(data: list[dict], x: str, y: str) -> str | None:
    """None als x/y bruikbaar zijn; anders een toolmelding in plaats van een lege figuur (#216)."""
    available = {k for row in data for k in row}
    missing = [col for col in (x, y) if col not in available]
    if missing:
        return f"Kolom(men) {missing} niet gevonden. Beschikbaar: {sorted(available)}."

    y_vals = [row.get(y) for row in data]
    aanwezig = [v for v in y_vals if not _is_missing(v)]
    if not aanwezig:
        return f"Kolom '{y}' bevat geen waarden om te tekenen (alleen ontbrekende cellen, mogelijk een DUO-sentinel)."
    if any(isinstance(v, str) for v in aanwezig):
        return f"Kolom '{y}' bevat tekst, geen getallen: gebruik een numerieke kolom voor de y-as."
    return None


def _value_labels(y_vals: list, enabled: bool) -> list[str] | None:
    if not enabled or len(y_vals) > _MAX_LABELED_POINTS:
        return None
    return ["" if _is_missing(v) else nl_getal(v) for v in y_vals]


def _group_by_color(data: list[dict], x: str, y: str, color_by: str) -> dict[str, dict]:
    """Group data rows by the *color_by* column; een lege groep heet "onbekend", niet "nan" (#1016). "rijen" houdt de
    rijen zelf, voor de ondergrens per punt (#1261)."""
    groups: dict[str, dict] = {}
    for row in data:
        groep = row.get(color_by)
        key = "onbekend" if _is_lege_naam(groep) else str(groep)
        groups.setdefault(key, {"x": [], "y": [], "rijen": []})
        groups[key]["x"].append(row.get(x))
        groups[key]["y"].append(row.get(y))
        groups[key]["rijen"].append(row)
    return groups


def _is_naam(waarde) -> bool:
    """Tekst die geen getal is: een instelling of sector, geen leeftijd of cohort."""
    if not isinstance(waarde, str):
        return False
    try:
        float(waarde.replace(",", "."))
    except ValueError:
        return True
    return False


def _liggend(chart_type: str, x: str, categorieen: list) -> bool:
    """Liggende staven voor veel of lange namen; een tijdas en getallen blijven staand."""
    if chart_type != "bar" or _is_time_axis(x):
        return False
    namen = [c for c in dict.fromkeys(categorieen) if not _is_missing(c)]
    if not namen or not all(_is_naam(c) for c in namen):
        return False
    return len(namen) > _MAX_STAANDE_CATEGORIEEN or max(len(c) for c in namen) > _MAX_STAAND_LABEL


def _heeft_eigen_volgorde(x: str, namen: list) -> bool:
    """Hebben deze categorieën een volgorde die de lezer verwacht: getallen, jaren, leeftijdsgroepen?"""
    if _is_time_axis(x) or _EIGEN_VOLGORDE_KOLOM.search(x) or not all(_is_naam(n) for n in namen):
        return True
    if all(_JAARTAL.fullmatch(n.strip()) or periode.startjaar_van_spelling(n) is not None for n in namen):
        return True
    return any(_EIGEN_VOLGORDE_NAAM.search(n) for n in namen)


def is_skdb(data_key: str | None) -> bool:
    """Een tabel van de Studiekeuzedatabase of een selectie daarop (een afgeleide key erft bron skdb). Ook de
    LCSK-melding van run_analysis (tools/analysis.py) gebruikt deze regel."""
    if not data_key:
        return False
    meta = store.meta(data_key)
    return store.canoniek(data_key).startswith("skdb:") or (meta is not None and meta.bron == "skdb")


def _ranglijst(
    data: list[dict], x: str, y: str, chart_type: str, groepkolom: str | None, labels, op_naam: bool = False
) -> tuple[list[dict], list]:
    """(rijen om te tekenen, namen van de weggelaten categorieën) (#894).

    Een staafgrafiek over één meetwaarde staat aflopend op waarde en tekent geen categorie met 0 of zonder waarde:
    die staat in de uitkomst. Gegroepeerde staven, een tijdas en categorieën met een eigen volgorde blijven zoals ze
    zijn. Zijn alle waarden 0, dan blijft alles staan. Met `op_naam` (cijfers van LCSK, #1604) blijft alles zoals het
    is: de volgorde van de tabel en een lege categorie, geen ongevraagde rangorde (art. 5 van de voorwaarden).
    """
    if chart_type != "bar" or groepkolom or op_naam:
        return data, []
    namen = [n for n in dict.fromkeys(row.get(x) for row in data) if not _is_missing(n)]
    if _heeft_eigen_volgorde(x, namen):
        return data, []
    gevuld = [row for row in data if not _is_missing(row.get(y)) and row.get(y) != 0]
    if not gevuld:
        return data, []
    weggelaten = leesbaar([row.get(x) for row in data if _is_missing(row.get(y)) or row.get(y) == 0], labels)
    return sorted(gevuld, key=lambda row: -row[y]), weggelaten


def _kort(naam: str) -> str:
    """De naam tot hoogstens _MAX_NAAM_TEKENS tekens, afgekapt op een woordgrens."""
    kop = naam[:_MAX_NAAM_TEKENS]
    if naam[_MAX_NAAM_TEKENS] not in " ,;" and " " in kop:
        kop = kop.rsplit(" ", 1)[0]
    return kop.rstrip(" ,;-") + "…"


def _korte_namen(namen: list) -> dict[str, str]:
    """Naam → afgekapte naam voor elke naam boven de grens (#895). Een afkapping waardoor twee namen één label
    krijgen, of één naam een andere naam wordt, blijft achterwege: een categorie-as voegt gelijke labels samen."""
    lang = {n: _kort(n) for n in dict.fromkeys(namen) if isinstance(n, str) and len(n) > _MAX_NAAM_TEKENS}
    alle = [lang.get(n, n) for n in dict.fromkeys(namen)]
    return {n: k for n, k in lang.items() if alle.count(k) == 1}


def is_liggend(rows: list[dict], chart_type: str, x: str, data_key: str | None = None) -> bool:
    """Of create_plot deze staven liggend tekent; de snippet leest het hier ook, zodat ze niet uiteenlopen (#245)."""
    known = store.meta(data_key) if data_key else None
    labels = waardelabels(x, known.dataset if known else None)
    return _liggend(chart_type, x, leesbaar([row.get(x) for row in rows], labels))


def _hoogte(categorieen: int, staven_per_rij: int) -> int:
    rij = _RIJ_RUIMTE + _STAAF_HOOGTE * staven_per_rij
    hoogte = categorieen * rij + _HOOGTE_RAND
    return max(_MIN_HOOGTE, min(_MAX_HOOGTE, hoogte))


def kopruimte(reeksen: list[dict]) -> float | None:
    """De waarde tot waar de waardeas moet lopen, zodat het label boven het hoogste punt in het plotvlak
    staat (#579). `reeksen` zijn traces als dict (y, text); alleen reeksen met labels tellen.

    Create_plot gebruikt dit, en het bijsnijden van een rapportgrafiek (#385) opnieuw.
    """
    getallen = [
        y
        for r in reeksen
        if r.get("text") is not None
        for y in r.get("y") or []
        if isinstance(y, int | float) and not isinstance(y, bool) and not _is_missing(y)
    ]
    if not getallen:
        return None
    hoog, laag = max(getallen), min(getallen)
    return hoog + _LABEL_KOPRUIMTE * ((hoog - laag) or abs(hoog) or 1)


def reekskleuren(codes: list[str]) -> dict[str, str]:
    """Per reeks (haar code: BRIN, bron, sector) een vaste kleur uit het palet (#1264).

    De kleur hangt van de code af, niet van de plek in de volgorde: dezelfde instelling is in elk antwoord dezelfde
    kleur, ook als de reeksen anders staan. Twee codes met dezelfde voorkeur krijgen er verschillende: in de volgorde
    van de codes zelf (gesorteerd), zodat ook dat niet van de reeksvolgorde afhangt. Meer reeksen dan kleuren: het palet
    begint opnieuw. De accentkleur blijft voor de eigen instelling (`highlight`) en een grafiek met één reeks."""
    kleuren: dict[str, str] = {}
    bezet: set[int] = set()
    for code in sorted(dict.fromkeys(codes)):
        plek = zlib.crc32(code.encode()) % len(_REEKSPALET)
        if len(bezet) < len(_REEKSPALET):
            while plek in bezet:
                plek = (plek + 1) % len(_REEKSPALET)
        bezet.add(plek)
        kleuren[code] = _REEKSPALET[plek]
    return kleuren


def _accentkleuren(ruw: list, labels: list, highlight: str) -> list[str]:
    """Per staaf: de accentkleur voor de uitgelichte categorie (code of woord), grijs voor de rest."""
    return [
        _ACCENT if highlight in (str(r), str(label)) else _HIGHLIGHT_GREY for r, label in zip(ruw, labels, strict=True)
    ]


def _add_trace(
    fig: go.Figure,
    chart_type: str,
    x_vals: list,
    y_vals: list,
    color: str | list[str],
    name: str | None = None,
    text: list[str] | None = None,
    liggend: bool = False,
    kort: dict[str, str] | None = None,
    onder: list[bool] | None = None,
) -> None:
    """Add a single trace to the figure based on *chart_type*. `kort` zet de volledige naam van een staaf om in
    de afgekapte op de as (#895); de volledige naam staat dan in de hover. `onder` zegt per punt of een onderdrukte cel
    erin valt (#1261): dat punt krijgt een open marker of arcering, "≥" in zijn label en "ten minste" in de hover."""
    common: dict = {"name": name} if name else {}
    onder = onder if onder and any(onder) else None
    if onder and chart_type in ("bar", "line"):
        common |= _hover_volledig(x_vals, y_vals, name, kort or {}, onder)
        if text:
            text = [f"≥ {t}" if t and o else t for t, o in zip(text, onder, strict=True)]
    if chart_type == "bar":
        if kort:
            common.setdefault("hovertext", _hover_volledig(x_vals, y_vals, name, kort)["hovertext"])
            common["hoverinfo"] = "text"
            x_vals = [kort.get(v, v) if isinstance(v, str) else v for v in x_vals]
        if onder:
            # Arcering, geen andere kleur: de vorm zegt het, ook zonder kleur te zien (WCAG 1.4.1).
            common["marker_pattern"] = {"shape": ["/" if o else "" for o in onder], "solidity": 0.45}
        # Liggend staat het getal in de staaf als het past, anders erachter: buiten de staaf viel
        # het getal van de langste staaf op een smal scherm van de figuur af.
        assen = (
            {
                "x": y_vals,
                "y": x_vals,
                "orientation": "h",
                "cliponaxis": False,
                "insidetextanchor": "end",
                # Een korte staaf kantelde het getal in de staaf; horizontaal past het erin of komt erachter (#895).
                "textangle": 0,
            }
            if liggend
            else {"x": x_vals, "y": y_vals}
        )
        plek = ("auto" if liggend else "outside") if text else None
        fig.add_trace(go.Bar(**assen, marker_color=color, text=text, textposition=plek, **common))
    elif chart_type == "line":
        fig.add_trace(
            go.Scatter(
                x=x_vals,
                y=y_vals,
                mode="lines+markers" + ("+text" if text else ""),
                text=text,
                textposition="top center",
                cliponaxis=False if text else None,
                line={"color": color, "width": 2},
                marker=_lijnmarkers(onder, color),
                **common,
            )
        )
    elif chart_type == "scatter":
        fig.add_trace(go.Scatter(x=x_vals, y=y_vals, mode="markers", marker={"color": color, "size": 7}, **common))
    elif chart_type == "histogram":
        fig.add_trace(go.Histogram(x=x_vals, marker_color=color, opacity=0.7 if name else 0.85, **common))
    elif chart_type == "pie" and not name:
        fig.add_trace(go.Pie(labels=x_vals, values=y_vals, marker={"colors": _PALETTE}, hole=0.3))


def _lijnmarkers(onder: list[bool] | None, kleur: str | list[str]) -> dict:
    """Een gewoon punt is een dichte stip; een punt met een onderdrukte cel een open, grotere cirkel (#1261)."""
    if not onder:
        return {"size": 5}
    return {
        "size": [9 if o else 5 for o in onder],
        "symbol": ["circle-open" if o else "circle" for o in onder],
        "line": {"width": 2, "color": kleur},
    }


def _hoverwaarde(v, ondergrens: bool) -> str:
    if _is_missing(v):
        return ""
    if ondergrens:
        return f": {ondergrens_mod.TEN_MINSTE} {nl_getal(v)} {ondergrens_mod.ONDERDRUKT}"
    return f": {nl_getal(v)}"


def _hover_volledig(
    x_vals: list, y_vals: list, reeks: str | None, kort: dict[str, str], onder: list[bool] | None = None
) -> dict:
    """De hover per punt: de volledige naam (ook bij een afgekapte, #895) en de waarde, bij een onderdrukte cel als
    "ten minste 1.234 (onderdrukte cellen)" (#1261)."""
    voor = f"{reeks} – " if reeks else ""
    onder = onder or [False] * len(x_vals)
    regels = [f"{voor}{naam}{_hoverwaarde(v, o)}" for naam, v, o in zip(x_vals, y_vals, onder, strict=True)]
    return {"hovertext": regels, "hoverinfo": "text"}


def _astitel(tekst: str) -> dict:
    """De astitel met de standoff van Plotly's template, zodat de titel boven de tick-labels blijft
    en niet tegen de legenda aan staat (#575)."""
    return {"text": tekst, "standoff": _AS_STANDOFF}


def kolomeenheid(data_key: str | None, kolom: str) -> str | None:
    """De eenheid die de bron voor deze kolom noemt; None als ze er geen noemt (alleen CBS doet dat per kolom)."""
    known = store.meta(data_key) if data_key else None
    if known is None or known.bron != "cbs":
        return None
    return cbs_meta.eenheden(known.dataset).get(kolom)


def waardeas_vanaf_nul(chart_type: str, y: str, data_key: str | None = None, keuze: bool | None = None) -> bool:
    """Begint de waardeas op 0? Een keuze van de gebruiker gaat voor (#741). Anders begint een lijn op 0 bij een
    telling of een kolom zonder eenheid (#871); staven doen dat in Plotly al, en een spreidingsdiagram toont een
    verband, geen niveau."""
    if keuze is not None:
        return keuze
    if chart_type != "line":
        return False
    eenheid = kolomeenheid(data_key, y)
    return eenheid is None or " ".join(eenheid.casefold().split()) in _TELEENHEDEN


def _boven_nul(fig: go.Figure) -> bool:
    """Liggen alle getekende waarden boven 0? Dan begint een vrije as niet bij 0; anders loopt ze er al door."""
    waarden = [
        v
        for t in fig.data
        for v in (t.y if t.y is not None else ())
        if isinstance(v, int | float) and not isinstance(v, bool) and not _is_missing(v)
    ]
    return bool(waarden) and min(waarden) > 0


def _afgekapte_astitel(tekst: str) -> str:
    """De astitel met op een tweede regel dat de as niet bij 0 begint (#871)."""
    return f"{tekst}<br>({AS_NIET_BIJ_NUL})"


GEEN_ASSEN = (
    "Geef x en y mee: de kolom voor de as (of de labels bij pie) en de kolom met de waarden. "
    "Alleen chart_type 'sankey' tekent zonder x en y, met source, target en value."
)


def _diplomasom(data_key: str | None, x: str, y: str) -> tuple[str, ...]:
    """De diplomasoorten die de figuur optelt (#1300); een fout in die toets laat de titel zoals hij was."""
    try:
        return soorten_in_grafiek(data_key, x, y)
    except Exception as e:
        logger.warning("diplomasom niet vast te stellen: %s", foutkenmerk(e))
        logger.debug("diplomasom niet vast te stellen", exc_info=True)
        return ()


def create_plot(
    data: list[dict] | None = None,
    chart_type: str = "auto",
    x: str = "",
    y: str = "",
    title: str = "",
    color_by: str | None = None,
    highlight: str | None = None,
    data_key: str | None = None,
    is_share: bool = False,
    y_vanaf_nul: bool | None = None,
    source: str | None = None,
    target: str | None = None,
    value: str | None = None,
    color: str | None = None,
) -> tuple[str, go.Figure | None]:
    if data_key:
        df = store.get(data_key)
        if df is None:
            return fouten.onbekende_key(data_key), None
        data = df.to_dict(orient="records")
        if duo.is_prognose(store.meta(data_key)):
            # Dezelfde afronding als in de tekst, zodat grafiek en CSV hele personen tonen (#328).
            data = [{k: duo.json_waarde(v, afronden=True) for k, v in row.items()} for row in data]
    elif data:
        # data staat niet meer in het tool-schema: sinds de replay van de dashboardbouwer weg is (#765),
        # komen alleen tests hier nog langs.
        logger.info("create_plot zonder data_key aangeroepen, %d rijen", len(data))
    if not data:
        return "Geen data opgegeven. Geef de data_key van een query_data-resultaat mee.", None
    title = schone_titel(title)
    if chart_type == "sankey":
        # Stromen van herkomst naar bestemming: geen x- en y-as (#995).
        return _sankey(data, title, _Stroomkolommen(source, target, value, color), data_key)
    if not x or not y:
        return GEEN_ASSEN, None
    if err := _validate_axes(data, x, y):
        return err, None
    # Per rij of een onderdrukte cel erin valt (export, #1257) en per punt of de waarde in y er een is (#1261).
    data, onder_van = _met_ondergrens(data, data_key, y)
    getekend_type = resolve_chart_type(data, chart_type, x, color_by, is_share)
    # Een rij zonder categorienaam stond als "nan" op de as (#1016).
    rijen = _met_naam(data, getekend_type, x)
    if not rijen:
        return f"Geen grafiek gemaakt: geen enkele rij heeft een naam in kolom '{x}'.", None
    if len(rijen) == 1 and chart_type != "bar":
        # One point shows nothing a sentence cannot; let the answer state the value.
        # An explicit bar is what the user asked for, so it is drawn (#199).
        value = rijen[0].get(y, "")
        return (
            f"Geen grafiek gemaakt: de data bevat één datapunt ({x}={rijen[0].get(x, '')}, {y}={value}). "
            "Noem de waarde in je antwoord."
        ), None
    chart_type = getekend_type

    # Titels en woorden uit de bron in plaats van kolomnamen en codes (#418); de rijen in
    # meta blijven zoals de bron ze geeft, voor de export.
    known = store.meta(data_key) if data_key else None
    titels = known.kolomtitels if known else None
    dataset = known.dataset if known else None
    x_labels = waardelabels(x, dataset)
    # Welke indeling de categorieën zijn, uit de metadata: "per sector (DUO)" of "per studierichting (CBS)" (#1232).
    indeling = indeling_in_woorden(known, x, titels)
    title = titel_met_indeling(title, known, x, titels)
    # Een som over diplomasoorten is een som van diploma's, geen aantal personen (#1300).
    title = titel_met_som(title, _diplomasom(data_key, x, y))

    fig = go.Figure()
    # color_by op de x-kolom zelf (alleen om één staaf uit te lichten) gaf een reeks per staaf
    # en een legenda die de as herhaalt: dat is één reeks met een kleur per staaf.
    groepkolom = color_by if color_by != x else None
    # De rijen om te tekenen; `data` blijft heel, voor de exportrijen in meta.
    # Cijfers van LCSK staan in de volgorde van de tabel (op naam, of de rangorde waar de gebruiker om vroeg), #1604.
    lcsk = chart_type == "bar" and is_skdb(data_key)
    getekend, weggelaten = _ranglijst(rijen, x, y, chart_type, groepkolom, x_labels, op_naam=lcsk)
    show_labels = chart_type in ("bar", "line") and len(getekend) <= _MAX_LABELED_POINTS
    x_ruw = [row.get(x) for row in getekend]
    x_vals = leesbaar(x_ruw, x_labels)
    liggend = _liggend(chart_type, x, x_vals)
    kort = _korte_namen(x_vals) if chart_type == "bar" else {}

    def onder(rows: list[dict]) -> list[bool] | None:
        return [onder_van.get(id(row), False) for row in rows] if onder_van else None

    if groepkolom:
        groups = _group_by_color(getekend, x, y, groepkolom)
        groep_labels = waardelabels(groepkolom, dataset)
        # Een vaste kleur per code van de reeks, niet per plek in de volgorde (#1264).
        kleuren = reekskleuren(list(groups))
        for name, vals in groups.items():
            color = (_ACCENT if name == highlight else _HIGHLIGHT_GREY) if highlight else kleuren[name]
            _add_trace(
                fig,
                chart_type,
                leesbaar(vals["x"], x_labels),
                vals["y"],
                color,
                name=groep_labels.get(name, name),
                text=_value_labels(vals["y"], show_labels),
                liggend=liggend,
                kort=kort,
                onder=onder(vals["rijen"]),
            )

        if chart_type == "bar":
            fig.update_layout(barmode="group")
        elif chart_type == "histogram":
            fig.update_layout(barmode="overlay")

    else:
        y_vals = [row.get(y) for row in getekend]
        uitlichten = highlight and chart_type == "bar"
        kleur = _accentkleuren(x_ruw, x_vals, highlight) if uitlichten else _ACCENT
        _add_trace(
            fig,
            chart_type,
            x_vals,
            y_vals,
            kleur,
            text=_value_labels(y_vals, show_labels),
            liggend=liggend,
            kort=kort,
            onder=onder(getekend),
        )

    layout = {
        **_LAYOUT_BASE,
        "title": {"text": title, "font": {"size": 16, "color": "#222"}},
        "legend_title": kolomlabel(groepkolom, titels) if groepkolom else "",
        "separators": _NL_SEPARATORS,
    }
    if not groepkolom:
        layout["showlegend"] = False

    if chart_type != "pie":
        categorie_as = {"title": _astitel(kolomlabel(x, titels)), "automargin": _AS_AUTOMARGIN, **_AXIS_STYLE}
        if _is_time_axis(x):
            # Jaartallen als categorie: geen 2.023,5-tussenticks met duizendtalpunt (#240).
            categorie_as.update(type="category", categoryorder="category ascending")
        waarde_as = {
            "title": _astitel(kolomlabel(y, titels)),
            "tickformat": ",",
            "automargin": _AS_AUTOMARGIN,
            **_AXIS_STYLE,
        }
        if waardeas_vanaf_nul(chart_type, y, data_key, y_vanaf_nul):
            waarde_as["rangemode"] = "tozero"
        elif chart_type == "line" and _boven_nul(fig):
            waarde_as["title"] = _astitel(_afgekapte_astitel(kolomlabel(y, titels)))
        if liggend:
            # De eerste rij bovenaan, zoals de agent de rijen sorteerde; de namen duwen de marge opzij.
            # Zonder astitel: de namen spreken voor zich, en op een telefoon viel de titel eroverheen.
            layout["yaxis"] = {**categorie_as, "title": {"text": ""}, "autorange": "reversed"}
            if any(t.text is not None for t in fig.data):
                # Elke staaf draagt zijn getal: een waardeas ernaast herhaalt dat, en kantelt op een telefoon.
                waarde_as.update(showticklabels=False, showgrid=False)
            layout["xaxis"] = waarde_as
            layout["height"] = _hoogte(len(set(x_vals)), max(len(fig.data), 1))
        else:
            layout["xaxis"] = categorie_as
            layout["yaxis"] = waarde_as
            if chart_type == "line":
                kop = kopruimte([{"y": list(t.y or []), "text": t.text} for t in fig.data])
                if kop is not None:
                    waarde_as["autorangeoptions"] = {"include": [kop]}

    fig.update_layout(**layout)
    breuken, breuknoten = (
        _trendbreuken(fig, data_key, x_ruw, x_vals) if chart_type in ("line", "bar") and not liggend else ([], [])
    )
    # Eerlijke grafiekregels voor elke figuur (#1264); create_plot volgt ze al, dit is de waarborg.
    regelnoten = grafiekregels.controleer(fig)
    figuurnoten = [*_ondergrens_noten(data_key, onder_van), *breuknoten, *regelnoten]
    fig.update_layout(
        meta={
            "data": data,
            "x": x,
            "y": y,
            "chart_type": chart_type,
            "color_by": color_by,
            "herkomst": [
                *herkomstregels(data_key),
                *([indelingsregel(indeling)] if indeling else []),
                *([ondergrens_mod.KOLOMREGEL] if any(ondergrens_mod.KOLOM in row for row in data) else []),
                *breuknoten,
            ]
            if data_key
            else [],
            **_dataset_meta(data_key),
            **_noot_meta(data_key),
            **_bronregel_meta(data_key),
            **({"indeling": indeling} if indeling else {}),
            **({"ondergrens_rijen": [i for i, row in enumerate(data) if onder_van.get(id(row))]} if onder_van else {}),
            **({"trendbreuken": breuken} if breuken else {}),
            **({"figuurnoten": figuurnoten} if figuurnoten else {}),
        }
    )

    chart_label = _CHART_TYPE_LABELS.get(chart_type, "Grafiek")
    uitkomst = f"{chart_label} '{title}' aangemaakt ({len(getekend)} datapunten)."
    if weggelaten:
        uitkomst += (
            f" Op waarde gesorteerd, aflopend. Weggelaten (waarde 0 of leeg): {', '.join(map(str, weggelaten))}."
            " Ze staan wel in de data en in de export."
        )
    if lcsk:
        uitkomst += f" {_IN_TABELVOLGORDE}"
        if leeg := leesbaar([row.get(x) for row in getekend if _is_missing(row.get(y))], x_labels):
            uitkomst += f" Zonder waarde (lege staaf, ook leeg in de tabel): {', '.join(map(str, leeg))}."
    if zonder := len(data) - len(rijen):
        uitkomst += f" {zonder_naam(zonder)} (leeg in '{x}'); ze staan wel in de data en in de export."
    return uitkomst, fig


# ── Sankey: stromen van herkomst naar bestemming, zoals doorstroom mbo → hbo (#995) ──

# Boven dit aantal knopen schuiven de namen over elkaar en is een sankey niet meer te lezen.
_MAX_SANKEYKNOPEN = 40
TE_VEEL_KNOPEN = (
    "Geen sankey gemaakt: {knopen} herkomsten en bestemmingen zijn te veel om te lezen (hooguit {grens}). "
    "Filter de data op minder herkomsten of bestemmingen, of groepeer de kleine samen (query_data), "
    "en maak de sankey dan opnieuw."
)
# Zwart valt weg op het donkere thema (#567); de rest van het palet blijft, met een naam voor het toolbericht.
_STROOMKLEUREN = {
    "#0072B2": "blauw",
    "#E69F00": "oranje",
    "#009E73": "groen",
    "#CC79A7": "roze",
    "#56B4E9": "lichtblauw",
    "#D55E00": "rood",
    "#F0E442": "geel",
}
_STROOM_DEKKING = 0.45
_KNOOP_HOOGTE = 28  # px per knoop in de langste kolom


@dataclass(frozen=True)
class _Stroomkolommen:
    source: str | None
    target: str | None
    value: str | None
    color: str | None


@dataclass(frozen=True)
class _Stroom:
    bron: str
    doel: str
    waarde: float
    groep: str | None


def _stroomkleur(i: int) -> str:
    kleuren = list(_STROOMKLEUREN)
    return kleuren[i % len(kleuren)]


def _doorschijnend(kleur: str) -> str:
    rood, groen, blauw = (int(kleur[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({rood},{groen},{blauw},{_STROOM_DEKKING})"


def _valideer_stromen(data: list[dict], kolommen: _Stroomkolommen) -> str | None:
    """None als de kolommen een sankey geven; anders een toolmelding."""
    nodig = {"source": kolommen.source, "target": kolommen.target, "value": kolommen.value}
    if ontbreekt := [naam for naam, kolom in nodig.items() if not kolom]:
        return (
            f"Een sankey heeft {', '.join(ontbreekt)} nodig: de kolom van de herkomst (source), "
            "die van de bestemming (target) en die met de aantallen (value)."
        )
    beschikbaar = {k for row in data for k in row}
    gevraagd = [k for k in (kolommen.source, kolommen.target, kolommen.value, kolommen.color) if k]
    if ontbrekend := [k for k in gevraagd if k not in beschikbaar]:
        return f"Kolom(men) {ontbrekend} niet gevonden. Beschikbaar: {sorted(beschikbaar)}."
    if any(isinstance(row.get(kolommen.value), str) for row in data):
        return f"Kolom '{kolommen.value}' bevat tekst, geen getallen: gebruik een numerieke kolom voor value."
    return None


def _telt(waarde) -> bool:
    """Een stroom met een aantal boven 0; 0, leeg of negatief tekent niets."""
    return isinstance(waarde, int | float) and not isinstance(waarde, bool) and not _is_missing(waarde) and waarde > 0


def _groep(kolom: str | None, waarde) -> str | None:
    """De kleurgroep van een stroom: geen zonder kleurkolom, "onbekend" zonder waarde (zoals bij color_by)."""
    if not kolom:
        return None
    return "onbekend" if _is_missing(waarde) else str(waarde)


def _stromen(data: list[dict], kolommen: _Stroomkolommen, dataset: str | None) -> list[_Stroom]:
    """De rijen als stromen, met de woorden uit de bron in plaats van codes (#418); zonder waarde of eindpunt geen."""

    def woorden(kolom: str | None) -> list:
        if not kolom:
            return [None] * len(data)
        return leesbaar([row.get(kolom) for row in data], waardelabels(kolom, dataset))

    return [
        _Stroom(str(bron), str(doel), row[kolommen.value], _groep(kolommen.color, groep))
        for row, bron, doel, groep in zip(
            data, woorden(kolommen.source), woorden(kolommen.target), woorden(kolommen.color), strict=True
        )
        if _telt(row.get(kolommen.value)) and not _is_missing(bron) and not _is_missing(doel)
    ]


def _op_grootte(stromen: list[_Stroom], kant: str) -> dict[str, float]:
    """Per herkomst (kant "bron") of bestemming ("doel") het totaal, van groot naar klein."""
    totaal: dict[str, float] = {}
    for stroom in stromen:
        naam = getattr(stroom, kant)
        totaal[naam] = totaal.get(naam, 0) + stroom.waarde
    return dict(sorted(totaal.items(), key=lambda kv: -kv[1]))


def _stroomhover(stroom: _Stroom, maat: str, bron: tuple[int, float], groepkop: str | None) -> str:
    """Wat een tik op een stroom toont: van waar naar waar, het aantal, en het aandeel van de herkomst. `bron` is
    (aantal stromen, totaal) van de herkomst; met één stroom is het aandeel 100 % en zegt het niets."""
    regels = [f"{stroom.bron} → {stroom.doel}", f"{maat}: {nl_getal(stroom.waarde)}"]
    stromen_uit_bron, totaal = bron
    if stromen_uit_bron > 1:
        regels.append(f"{nl_getal(100 * stroom.waarde / totaal, 1)} % van de getoonde stromen uit {stroom.bron}")
    if groepkop:
        regels.append(f"{groepkop}: {stroom.groep}")
    return "<br>".join(regels)


def _sankey_trace(stromen: list[_Stroom], maat: str, groepkop: str | None) -> tuple[go.Sankey, list[str]]:
    """(de sankey, de groepen in kleurvolgorde). Knopen: eerst de herkomsten, dan de bestemmingen, elk op grootte.

    Een herkomst en een bestemming met dezelfde naam zijn twee knopen: de stroom gaat van links naar rechts.
    Zonder kleurkolom kleurt elke stroom naar de knoop aan de kant met de meeste knopen; met kleurkolom naar haar groep.
    """
    bronnen, doelen = _op_grootte(stromen, "bron"), _op_grootte(stromen, "doel")
    namen = [*bronnen, *doelen]
    groottes = [*bronnen.values(), *doelen.values()]
    plek_bron = {naam: i for i, naam in enumerate(bronnen)}
    plek_doel = {naam: len(bronnen) + i for i, naam in enumerate(doelen)}
    groepen = list(_op_grootte(stromen, "groep")) if groepkop else []
    knoopkleuren = [_HIGHLIGHT_GREY if groepkop else _stroomkleur(i) for i in range(len(namen))]
    per_bron = Counter(s.bron for s in stromen)

    def stroomkleur(stroom: _Stroom) -> str:
        if groepkop:
            return _doorschijnend(_stroomkleur(groepen.index(stroom.groep or "")))
        knoop = plek_doel[stroom.doel] if len(doelen) >= len(bronnen) else plek_bron[stroom.bron]
        return _doorschijnend(knoopkleuren[knoop])

    kort = _korte_namen(namen)
    trace = go.Sankey(
        node={
            "label": [kort.get(n, n) for n in namen],
            "color": knoopkleuren,
            "pad": 12,
            "thickness": 16,
            "line": {"width": 0},
            "customdata": [f"{n}<br>{maat}: {nl_getal(g)}" for n, g in zip(namen, groottes, strict=True)],
            "hovertemplate": "%{customdata}<extra></extra>",
        },
        link={
            "source": [plek_bron[s.bron] for s in stromen],
            "target": [plek_doel[s.doel] for s in stromen],
            "value": [s.waarde for s in stromen],
            "color": [stroomkleur(s) for s in stromen],
            "customdata": [_stroomhover(s, maat, (per_bron[s.bron], bronnen[s.bron]), groepkop) for s in stromen],
            "hovertemplate": "%{customdata}<extra></extra>",
        },
    )
    return trace, groepen


def _sankey(
    data: list[dict], title: str, kolommen: _Stroomkolommen, data_key: str | None
) -> tuple[str, go.Figure | None]:
    """Create_plot met chart_type "sankey": knopen uit de unieke herkomsten en bestemmingen, stromen uit de rijen."""
    if err := _valideer_stromen(data, kolommen):
        return err, None
    known = store.meta(data_key) if data_key else None
    titels = known.kolomtitels if known else None
    stromen = _stromen(data, kolommen, known.dataset if known else None)
    if not stromen:
        return f"Geen sankey gemaakt: geen rij met een aantal boven 0 in '{kolommen.value}'.", None
    knopen = len(_op_grootte(stromen, "bron")) + len(_op_grootte(stromen, "doel"))
    if knopen > _MAX_SANKEYKNOPEN:
        return TE_VEEL_KNOPEN.format(knopen=knopen, grens=_MAX_SANKEYKNOPEN), None

    groepkop = kolomlabel(kolommen.color, titels) if kolommen.color else None
    trace, groepen = _sankey_trace(stromen, kolomlabel(str(kolommen.value), titels), groepkop)
    kolom = max(len(_op_grootte(stromen, "bron")), len(_op_grootte(stromen, "doel")))
    fig = go.Figure(trace)
    fig.update_layout(
        **_LAYOUT_BASE,
        title={"text": title, "font": {"size": 16, "color": "#222"}},
        separators=_NL_SEPARATORS,
        showlegend=False,
        height=max(_MIN_HOOGTE, min(_MAX_HOOGTE, kolom * _KNOOP_HOOGTE + _HOOGTE_RAND)),
        meta={
            "data": data,
            # De herkomst als as en de aantallen als waarde, voor de bronregel en de export (#569).
            "x": kolommen.source,
            "y": kolommen.value,
            "chart_type": "sankey",
            "source": kolommen.source,
            "target": kolommen.target,
            "value": kolommen.value,
            "color_by": kolommen.color,
            "herkomst": herkomstregels(data_key) if data_key else [],
            **_dataset_meta(data_key),
            **_noot_meta(data_key),
        },
    )
    return _sankey_uitkomst(title, knopen, stromen, len(data), groepkop, groepen), fig


def _sankey_uitkomst(
    title: str, knopen: int, stromen: list[_Stroom], rijen: int, groepkop: str | None, groepen: list[str]
) -> str:
    uitkomst = f"{_CHART_TYPE_LABELS['sankey']} '{title}' aangemaakt ({knopen} knopen, {len(stromen)} stromen)."
    if weggelaten := rijen - len(stromen):
        uitkomst += (
            f" {weggelaten} rij(en) niet getekend (aantal 0 of leeg, of geen herkomst of bestemming);"
            " ze staan wel in de data en in de export."
        )
    if groepkop:
        kleuren = ", ".join(f"{g} {_STROOMKLEUREN[_stroomkleur(i)]}" for i, g in enumerate(groepen))
        uitkomst += f" Stromen gekleurd naar {groepkop}: {kleuren}."
    return uitkomst


def _met_ondergrens(data: list[dict], data_key: str | None, y: str) -> tuple[list[dict], dict[int, bool]]:
    """(de rijen, met `ondergrens` ja/nee als de bron per rij onderdrukte cellen kent; per rij (id) of de waarde in
    `y` een ondergrens is). Zonder cellen per rij de rijen zoals ze waren en een lege vlag (#1257, #1261)."""
    rijvlag = ondergrens_mod.rijvlaggen(data_key)
    if rijvlag is None or len(rijvlag) != len(data) or any(ondergrens_mod.KOLOM in row for row in data):
        return data, {}
    puntvlag = ondergrens_mod.celvlaggen(data_key, y) or [False] * len(data)
    rijen = [
        {**row, ondergrens_mod.KOLOM: ondergrens_mod.JA if vlag else ondergrens_mod.NEE}
        for row, vlag in zip(data, rijvlag, strict=True)
    ]
    return rijen, {id(row): vlag for row, vlag in zip(rijen, puntvlag, strict=True) if vlag}


def _ondergrens_noten(data_key: str | None, onder_van: dict[int, bool]) -> list[str]:
    """De noot als de bron onderdrukte cellen heeft die niet per punt bekend zijn (een eigen berekening, #1261)."""
    return [f"{ondergrens_mod.NIET_PER_PUNT}."] if not onder_van and ondergrens_mod.alleen_totaal(data_key) else []


def _trendbreuken(fig: go.Figure, data_key: str | None, x_ruw: list, x_vals: list) -> tuple[list[dict], list[str]]:
    """Een gestippelde lijn met label per trendbreuk binnen de getekende jaren (#1262), en de noot per breuk.

    (meta per breuk, noten). Alleen op een tijdas: elke x is een jaar of schooljaar. Een breuk buiten de reeks krijgt
    geen lijn en geen noot; een breuk zonder jaar alleen de noot."""
    breuken = trendbreuken.van_key(data_key)
    if not breuken:
        return [], []
    jaren = [trendbreuken.jaar_van(r) for r in x_ruw]
    posities: dict[int, object] = {}
    if jaren and all(j is not None for j in jaren):
        for jaar, waarde in zip(jaren, x_vals, strict=True):
            if jaar is not None:
                posities.setdefault(jaar, waarde)
    meta, noten = [], []
    for breuk in breuken:
        if breuk.jaar is None:
            meta.append(breuk.als_meta())
            noten.append(breuk.noot())
            continue
        if not posities or not trendbreuken.in_bereik(breuk, list(posities)):
            continue
        plek = trendbreuken.plek(breuk, posities)
        fig.add_shape(**trendbreuken.lijn(plek))
        fig.add_annotation(**trendbreuken.label(plek, breuk.label))
        meta.append({**breuk.als_meta(), "x": plek})
        noten.append(breuk.noot())
    return meta, noten


def _bronregel_meta(data_key: str | None) -> dict:
    """De korte bronregel die afdruk en rapport ín de figuur zetten (#1257): de bron, en "ten minste" als een
    onderdrukte cel in de tabel valt. Op het scherm staat hij niet in de figuur (#651); daar staat de herkomst eronder."""
    if not data_key:
        return {}
    bron = next((r for r in herkomstregels(data_key) if r.startswith("bron: ")), None)
    if bron is None:
        return {}
    regel = f"Bron: {bron.removeprefix('bron: ')}"
    if duo.onderdrukt(data_key):
        regel += f"; {ondergrens_mod.TEN_MINSTE}: onderdrukte cellen maken een getal een ondergrens"
    return {"bronregel": regel}


def _dataset_meta(data_key: str | None) -> dict:
    """Het dataset-id voor de CSV-naam van de grafiek, <titel>_<dataset-id>.csv (#533); leeg zonder bron."""
    known = store.meta(data_key) if data_key else None
    return {"dataset": known.dataset} if known else {}


def _noot_meta(data_key: str | None) -> dict:
    """Dezelfde afrondingsnoot als in tekst, KPI en export (#352), als platte tekst naast de figuur: de weergave
    zet hem als tekstregel onder de grafiek (#651). Als ondertitel in de figuur was hij niet te selecteren,
    op een telefoon te klein, en kostte hij bovenmarge (CH-34). Leeg zonder afronding."""
    noot = cbs_afronding.van_key(data_key) if data_key else None
    return {"afrondingsnoot": noot} if noot else {}


def _axis_name(fig: go.Figure, axis: str, default: str) -> str:
    title = fig.layout[axis].title.text
    return title or default


def with_export_rows(fig: go.Figure) -> go.Figure:
    """Zet de getekende punten als rijen in layout.meta.data (#217).

    De CSV-export leest die rijen als de stabiele route; zonder vallen figuren uit
    run_analysis terug op de traces, waar Plotly arrays binair serialiseert.
    Een figuur waarvan x en y niet gelijk zijn, krijgt geen rijen: de export weigert
    hem dan met een reden in plaats van een CSV naast een kapotte grafiek.
    Bij een heatmap staan de waarden in z, niet in y: die krijgt een rij per cel.
    """
    if fig.layout.meta and fig.layout.meta.get("data"):
        return fig
    if any(getattr(t, "z", None) is not None for t in fig.data):
        if len(fig.data) == 1 and fig.data[0].type == "heatmap":
            fig.update_layout(meta={"data": _heatmap_rows(fig, fig.data[0])})
        return fig
    traces = [t for t in fig.data if getattr(t, "x", None) is not None and getattr(t, "y", None) is not None]
    if not traces or any(len(t.x) != len(t.y) or len(t.y) == 0 for t in traces):
        return fig

    x_name = _axis_name(fig, "xaxis", "categorie")
    y_name = _axis_name(fig, "yaxis", "waarde")
    grouped = len(traces) > 1
    rows = []
    for trace in traces:
        for x_val, y_val in zip(trace.x, trace.y, strict=True):
            row = {"reeks": trace.name or ""} if grouped else {}
            rows.append({**row, x_name: _plain(x_val), y_name: _plain(y_val)})
    fig.update_layout(meta={"data": rows, "x": x_name, "y": y_name})
    return fig


# Lijsten met een waarde per punt: wie een punt weghaalt, haalt het overal weg, anders schuift de figuur scheef.
_PER_PUNT = (
    "x",
    "y",
    "text",
    "hovertext",
    "customdata",
    "ids",
    "textposition",
    "marker.color",
    "marker.size",
    "marker.symbol",
    "marker.opacity",
    "error_x.array",
    "error_y.array",
)


def zonder_lege_categorieen(fig: go.Figure) -> tuple[go.Figure, int]:
    """Een eigen figuur (run_analysis) zonder punten en reeksen zonder categorienaam, en hoeveel punten dat waren
    (#1016). Alleen staven en lijnen; een heatmap, taart of sankey blijft zoals hij is."""
    houden, weggelaten = [], 0
    for trace in fig.data:
        if trace.type not in ("bar", "scatter"):
            houden.append(trace)
            continue
        categorieen = trace["y" if trace.type == "bar" and trace.orientation == "h" else "x"]
        if any(isinstance(n, str) and n.strip() and _is_lege_naam(n) for n in (trace.name, trace.legendgroup)):
            weggelaten += len(categorieen) if categorieen is not None else 0
            continue
        if categorieen is not None:
            weggelaten += _zonder_lege_punten(trace, categorieen)
        houden.append(trace)
    fig.data = houden
    return fig, weggelaten


def _zonder_lege_punten(trace, categorieen) -> int:
    """Haalt de punten zonder categorienaam uit elke lijst per punt; geeft terug hoeveel het er waren. Plotly leest
    arrays als tuple of ndarray (ook na bdata); ze gaan terug als gewone lijsten."""
    punten = [i for i, c in enumerate(categorieen) if not _is_lege_naam(c)]
    if len(punten) == len(categorieen):
        return 0
    for pad in (p for p in _PER_PUNT if p in trace):
        waarden = trace[pad]
        if not isinstance(waarden, str) and hasattr(waarden, "__len__") and len(waarden) == len(categorieen):
            trace[pad] = [w.tolist() if hasattr(w, "tolist") else w for w in (waarden[i] for i in punten)]
    return len(categorieen) - len(punten)


def leesbare_titels(fig: go.Figure, known: store.KeyMeta | None) -> go.Figure:
    """Een eigen figuur (run_analysis) zoals create_plot hem tekent: titels uit de bron
    in plaats van kolomnamen, de Nederlandse getalnotatie (#418) en de legenda onder de
    grafiek, tenzij de code hem zelf een plek gaf.

    Na with_export_rows: de exportrijen houden de bronnamen.
    """
    titels = known.kolomtitels if known else None
    for as_ in ("xaxis", "yaxis"):
        as_object = fig.layout[as_]
        if tekst := as_object.title.text:
            as_object.title.text = kolomlabel(tekst, titels)
        # Automargin en standoff komen normaal uit Plotly's template; zonder template overlapt de
        # legenda de astitel (#575). Alleen aanvullen wat de figuur zelf niet zette.
        aanvullen = {}
        if as_object.automargin is None:
            aanvullen["automargin"] = _AS_AUTOMARGIN
        if as_object.title.standoff is None:
            aanvullen["title"] = {"standoff": _AS_STANDOFF}
        if aanvullen:
            fig.update_layout({as_: aanvullen})
    if tekst := fig.layout.legend.title.text:
        fig.layout.legend.title.text = kolomlabel(tekst, titels)
    legenda = fig.layout.legend
    if legenda.x is None and legenda.y is None and legenda.orientation is None:
        fig.update_layout(legend=_LEGENDA_ONDER)
    fig.update_layout(separators=_NL_SEPARATORS)
    return fig


def eigen_figuurregels(fig: go.Figure, bronnen: tuple[str, ...] | list[str]) -> list[str]:
    """De grafiekregels van create_plot op een eigen figuur (run_analysis), na `leesbare_titels` (#1264), en de noten
    die daarbij horen in layout.meta.figuurnoten: wat gecorrigeerd is, en dat de ondergrens niet per punt bekend is als
    de gelezen data onderdrukte cellen heeft (#1261). Een eigen figuur heeft geen cellen per punt.

    Geeft de noten over wat de regels veranderden, voor het toolresultaat. Raises grafiekregels.TweeAssen bij een
    tweede y-as op hetzelfde plotvlak."""
    regelnoten = grafiekregels.controleer(fig)
    noten = [*([f"{ondergrens_mod.NIET_PER_PUNT}."] if any(duo.onderdrukt(k) for k in bronnen) else []), *regelnoten]
    if noten:
        meta = dict(fig.layout.meta) if isinstance(fig.layout.meta, dict) else {}
        fig.update_layout(meta={**meta, "figuurnoten": [*meta.get("figuurnoten", []), *noten]})
    return regelnoten


def _heatmap_rows(fig: go.Figure, trace) -> list[dict]:
    """Eén rij per cel: rij- en kolomlabel plus de waarde uit z. Zonder labels telt de positie."""
    rij_naam = _axis_name(fig, "yaxis", "rij")
    kolom_naam = _axis_name(fig, "xaxis", "kolom")
    rijen = list(trace.y) if trace.y is not None else None
    kolommen = list(trace.x) if trace.x is not None else None
    return [
        {
            rij_naam: _plain(rijen[i]) if rijen is not None else i,
            kolom_naam: _plain(kolommen[j]) if kolommen is not None else j,
            "waarde": _plain(waarde),
        }
        for i, rij in enumerate(trace.z)
        for j, waarde in enumerate(rij)
    ]


def _plain(value):
    """numpy-scalar naar gewone Python-waarde, NaN naar None."""
    if hasattr(value, "item"):
        value = value.item()
    return None if isinstance(value, float) and math.isnan(value) else value


def _load_geojson(level: str) -> dict:
    url = GEOJSON_URLS[level]
    if url not in _GEOJSON_CACHE:
        with urllib.request.urlopen(url, timeout=15) as resp:
            _GEOJSON_CACHE[url] = _json.loads(resp.read())
    return _GEOJSON_CACHE[url]


def kaartlabel(value_col: str, known: store.KeyMeta | None) -> str:
    """De titel van de kleurenbalk: de titel uit de bron, anders de leesbare kolomnaam."""
    return kolomlabel(value_col, known.kolomtitels if known else None)


# De getallen op een kaart zoals op een grafiekas: Nederlandse scheidingstekens, hele getallen op de kleurenbalk
# ("40.000", niet "40k"). Recept en app gebruiken dezelfde opmaak (#655).
KAART_GETALLEN = {"separators": _NL_SEPARATORS, "coloraxis_colorbar_tickformat": ","}


def kaart_hoverlabel(maat: str) -> str:
    """Wat een tik op een gebied toont: de naam vet, daaronder de maat met haar waarde ("Mbo-studenten: 41.500"),
    in plaats van Plotly's "Mbo-studenten=41.5k" (#655)."""
    return f"<b>%{{hovertext}}</b><br>{maat}: %{{z:,}}<extra></extra>"


def _kaartframe(rows: list[dict], location_col: str, code_van: dict[str, str], namen: dict[str, str]):
    """De rijen van de kaart met per rij de feature-id en de gebiedsnaam; zonder naam in de GeoJSON de waarde."""
    import pandas as pd

    df = pd.DataFrame(rows)
    codes = [code_van[row[location_col]] for row in rows]
    df[_KAARTCODE] = codes
    df[_KAARTNAAM] = [namen.get(code, row[location_col]) for code, row in zip(codes, rows, strict=True)]
    return df


def create_choropleth_map(
    data: list[dict] | None = None,
    location_col: str = "",
    value_col: str = "",
    title: str = "",
    level: str = "auto",
    data_key: str | None = None,
) -> tuple[str, go.Figure | None]:
    if data_key:
        df = store.get(data_key)
        if df is None:
            return fouten.onbekende_key(data_key), None
        data = df.to_dict(orient="records")
        if duo.is_prognose(store.meta(data_key)):
            # Dezelfde afronding als in de tekst, zodat grafiek en CSV hele personen tonen (#328).
            data = [{k: duo.json_waarde(v, afronden=True) for k, v in row.items()} for row in data]
    elif data:
        logger.info("create_choropleth_map zonder data_key aangeroepen, %d rijen", len(data))
    if not data:
        return "Geen data om op kaart te tonen. Geef de data_key van een query_data-resultaat mee.", None
    title = schone_titel(title)

    cleaned = [
        {**row, location_col: str(row.get(location_col, "")).strip()}
        for row in data
        if str(row.get(location_col, "")).strip() and row.get(value_col) is not None
    ]
    if not cleaned:
        return f"Kolommen '{location_col}' of '{value_col}' zijn leeg of niet gevonden.", None

    try:
        locaties = kaartlocaties.vertaal([row[location_col] for row in cleaned], level, _load_geojson)
    except kaartlocaties.Geweigerd as weigering:
        return str(weigering), None
    except Exception as exc:
        return f"GeoJSON laden mislukt: {exc}", None
    detected = locaties.niveau

    try:
        for row in cleaned:
            float(row[value_col])
    except (TypeError, ValueError):
        return f"Kolom '{value_col}' bevat geen getal-waarden.", None

    # Alleen wat op de kaart staat gaat mee; de rest staat in de melding. De kaart tekent op de feature-id,
    # de CSV houdt de waarde uit de data (#628) en het hoverlabel de naam van het gebied (#659).
    cleaned = [row for row in cleaned if row[location_col] in locaties.code_van]
    geojson = _load_geojson(detected)
    df = _kaartframe(cleaned, location_col, locaties.code_van, kaartlocaties.namen(geojson))
    known = store.meta(data_key) if data_key else None
    maat = kaartlabel(value_col, known)

    # Use px.choropleth_map (Plotly 6 maplibre renderer) — more reliable than geo projection
    # featureidkey='id' matches against the top-level GeoJSON feature id (e.g. 'PV20')
    fig = px.choropleth_map(
        df,
        geojson=geojson,
        locations=_KAARTCODE,
        hover_name=_KAARTNAAM,
        hover_data={_KAARTCODE: False},
        color=value_col,
        # De kleurenbalk en het hoverlabel heten naar de maat, zoals een grafiekas (#418, #640);
        # meta.value_col houdt de kolomnaam voor de CSV.
        labels={value_col: maat},
        featureidkey="id",
        title=title,
        **KAART_OPTIES,
    )
    fig.update_traces(hovertemplate=kaart_hoverlabel(maat))
    fig.update_layout(
        font={"family": "Inter, Arial, sans-serif", "size": 13},
        paper_bgcolor="white",
        margin={"t": 60, "b": 0, "l": 0, "r": 0},
        **KAART_GETALLEN,
        meta={
            "type": "choropleth",
            "geojson_url": GEOJSON_URLS.get(detected, ""),
            "location_col": location_col,
            "value_col": value_col,
            "data": cleaned,
            "herkomst": herkomstregels(data_key) if data_key else [],
            **_dataset_meta(data_key),
        },
    )

    label = kaartlocaties.NIVEAU_LABELS.get(detected, detected)
    aangemaakt = f"Kaart '{title}' aangemaakt ({len(cleaned)} {label})."
    totaal = len(locaties.code_van) + len(locaties.onbekend)
    return aangemaakt + kaartlocaties.melding_onbekend(locaties, totaal), fig
