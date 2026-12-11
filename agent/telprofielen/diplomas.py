"""Het profiel diploma's en rendement, ho en mbo (#1308, profiel 4 uit de bijlage van #1304; termijn #1333, #1334;
de mbo-maat van het dashboard #1336).

Herkenning: rendement, diplomarendement, slagingspercentage, slagen, studiesucces, "halen hun diploma", of een telling
(hoeveel, aantal, percentage, aandeel) van diploma's, gediplomeerden of afgestudeerden. "Hoeveel diploma's" vraagt een
aantal: dan valt de definitie weg; "hoeveel studenten halen hun diploma" vraagt een rendement. Voor dit profiel staan
instroom, vacatures, uitval en prognose, dus "gediplomeerden zonder baan" of "afgestudeerden zonder vacature" gaat
daarheen.

Wat de opties betekenen, volgt uit wat de app kan laden. Er is geen vast recept (tools/maten.py) voor diploma's: ze
komen uit de bronnen zelf, en elke optie hieronder is aan een dimensie van die bron gecontroleerd.

- **Onderwijs** (de sector): hoger onderwijs of mbo. Samen kan niet: het rendement verschilt per sector, zie hieronder.
- **Ho, aantal diploma's in dat jaar**: DUO p04hogdipl per instelling (kolom `DIPLOMAJAAR`) of CBS 85424NED landelijk.
- **Ho, rendement na 4, 5 of 7 jaar**: de CBS-cohorten van starters in het ho: 83282NED voor hbo en wo samen,
  83286NED voor het hbo (ook associate degree) en 83285NED voor het wo (met de dimensie `Studiefase startjaar`). Welke
  tabel, en dus welke populatie, volgt uit de sector in de vraag, en pas als de vraag geen hbo of wo noemt uit het
  profiel ("rendement in het wo" is 83285NED, ook met een hogeschool in het profiel); de beschrijving van de optie
  noemt haar. `Peilmoment` loopt van 1 tot en met 9 jaar na de start, `Startjaar` is elk tweede
  jaar (2008 tot en met 2022). Alleen landelijk: DUO volgt geen studenten (docs/dashboards.md), dus er is geen
  rendement per instelling, en een rendementsvraag krijgt geen vraag naar de regio.
- **Termijn**: een rendementsvraag aan het ho krijgt de termijn als eigen vraag (na 4, 5 of 7 jaar; 5 aanbevolen).
  Noemt de vraag hem ("na 5 jaar"), dan ligt hij vast, en dat is geen periode: het jaar wordt nog gevraagd.
- **Mbo, aantal diploma's in dat jaar**: CBS 85356NED landelijk (mbo-niveau, leerweg, regio) of DUO
  gediplomeerde-mbo-studenten per instelling.
- **Mbo, diplomaresultaat**: DUO's indicator per instelling (`get_mbo_indicatoren`): het aandeel met een diploma onder
  de deelnemers die de instelling in het jaar verlieten, naast de vergelijkingsgroep, drie schooljaren; entree telt
  niet mee. Het is geen rendement van starters: de verlaters van het jaar zijn andere deelnemers.
- **Mbo, diploma's na 3 jaar per eerstejaars**: de maat van het dashboard Mijn instelling, per instelling
  (`get_rendement_mbo`): per cohort eerstejaars de mbo-diploma's die de instelling drie jaar later uitreikte, gedeeld
  door de eerstejaars van dat cohort, naast het regiogemiddelde (DUO, instromende en gediplomeerde mbo-studenten). Een
  ruwe verhouding, geen cohortrendement (DUO volgt geen studenten), en niet het diplomaresultaat van verlaters. Bij een
  rendementsvraag aan het mbo is dit de aanbevolen optie, als de vraag of het profiel een mbo-instelling noemt. Zonder
  instelling geeft geen maat per instelling een getal: dan is het diplomaresultaat de aanbeveling (niet het aantal,
  dat is geen rendement), en na een keuze voor een maat per instelling geeft de beurt het landelijke aantal
  mbo-diploma's van CBS 85356NED en zegt ze dat de maat er per instelling is, zonder te vragen welke instelling
  (agent/formulierroute.py).
- **Soort diploma, ho**: de dimensie `Diplomasoort` van CBS 85424NED (associate degree, bachelor, master) en
  `SOORT_DIPLOMA` in DUO.
- **Mbo-niveau**: de dimensie `Niveau` van CBS 85356NED (niveau 2, 3 en 4; ook entree, die staat bij "Anders").
- **Regio**: per instelling bij de DUO-telling en het diplomaresultaat, de woonplaats van de student bij CBS 85702NED
  (ho) of 85356NED (mbo).

Na de keuze van een termijn laadt de beurt de cohorttabel die het formulier noemde (`cohorttabel`; agent/formulierroute.py,
#1569): de andere cohorttabellen laadt ze niet, en `get_rendement_mbo` en `get_mbo_indicatoren` staan niet in de
toolset. Met een instelling in de vraag of het profiel geeft het antwoord het landelijke cijfer en zegt het dat er geen
rendement per instelling is, zonder te vragen of het dat moet ophalen (#1570).

Na de keuze noemt de Uitgangspunt-regel wat het cijfer is (`uitgangspunt_delen`, agent/uitgangspunt.py): bij het ho
landelijk en de populatie van de selectie die de beurt laadde (alleen als ze een cohorttabel laadde; filterde de lading
van 83282NED, of daarna `query_data`, op de onderwijssoort van het startjaar, dan die starters, #1569), bij het mbo dat het diplomaresultaat geen
rendement van starters is, of dat de diploma's na 3 jaar per eerstejaars per instelling zijn en geen cohortrendement
(alleen als de beurt `get_rendement_mbo` laadde).

Een vraag per opleiding (`per_opleiding`: het NSE-oordeel, de doorstroom naar jaar 2, de Studiekeuzedatabase, één
opleiding bij alle aanbieders, of een rendement van een opleiding met naam, "de bachelor Psychologie") krijgt geen
formulier van dit profiel: het diplomarendement per opleiding komt uit de Studiekeuzedatabase (`get_studiekeuze`), en
een CBS-termijn, een sector of een periode hoort daar niet bij.

Bewust niet als optie, uit de bijlage:

- **Diploma binnen nominale tijd**: alleen per opleiding in de Studiekeuzedatabase (diplomarendement binnen de
  nominale duur plus een jaar), en die staat achter een sleutel (`get_studiekeuze`); geen cijfer per instelling of
  landelijk.
- **Een mbo-rendement van starters uit CBS**: de CBS-cohorttabellen voor het mbo zijn gearchiveerd (84319NED en
  andere). De maat van het dashboard (diploma's na 3 jaar per eerstejaars, DUO) is wel een optie, zie hierboven; ze
  volgt geen studenten en is dus geen cohortrendement.
- **De termijn als aparte vraag bij een vraag zonder rendement**: vraagt de gebruiker niet naar een rendement ("het
  aandeel gediplomeerden"), dan zit na hoeveel jaar in de opties van `diploma_ho`, zodat er geen vraag bijkomt die
  afhangt van een vraag die zelf voorwaardelijk is (`alleen_bij` kent één niveau).
"""

from __future__ import annotations

import json
import re

from tools import instelling, store
from tools.canoniek import parse_filter_key
from tools.schemas import TOOL_GET_RENDEMENT_MBO

from ..selectie import bladeren, keten, laadkey, stapkeys
from .bepaald import HO, MBO, instellingtypen, periode, regio, sector, typen, vraagtypen
from .motor import Context, Dimensie, Profiel
from .opties import PERIODE, regio_van_studenten

_TELLING = re.compile(r"\b(hoeveel|aantal(?:len)?|percentage|aandeel)\b", re.IGNORECASE)
# Ook het werkwoord: "studeerden in 2023/24 af", "studeert af", "afstuderen" (#1369).
_DIPLOMA = re.compile(
    r"\b(\w*diploma\w*|gediplomeerd\w*|afgestudeerd\w*|afstuderen|studeer\w*(?:\s+[\w'/-]+){0,5}?\s+af)\b",
    re.IGNORECASE,
)
# "Hoeveel diploma's" vraagt een aantal, geen rendement: dan hoeft de definitie niet gevraagd.
_AANTAL = re.compile(r"\b(hoeveel|aantal(?:len)?)\b", re.IGNORECASE)
# Een rendement: ook slagen, studiesucces en "halen hun diploma" (#1334). "Hoeveel diploma's werden uitgereikt?" blijft
# een aantal.
_RENDEMENT = re.compile(
    r"\b(rendement\w*|diplomarendement\w*|slaging\w*|slagen|slaag\w*|geslaagd\w*|studiesucces\w*|study success|"
    r"(?:be)?ha(?:len|alt) (?:\w+ ){0,2}diploma\w*)\b",
    re.IGNORECASE,
)
# De mbo-maat van het dashboard, door de vraag zelf genoemd (#1465): "diploma's na 3 jaar per eerstejaars", "rendement
# per eerstejaars". Dat is een rendement, geen aantal en geen instroom: de definitie ligt vast op `RENDEMENT_MBO`.
MBO_MAAT = re.compile(
    r"\b(?:diploma(?:['’]?s)?(?: na (?:3|drie) jaar)?|(?:diploma)?rendement) per eerstejaars\b", re.IGNORECASE
)
_DIPLOMARESULTAAT = re.compile(r"\b(diplomaresultaat|jaarresultaat)\b", re.IGNORECASE)
_SOORT = re.compile(r"\b(bachelor\w*|master\w*|associate degree|ad-\w+|doctoraal)\b", re.IGNORECASE)
_NIVEAU = re.compile(r"\b(niveau ?[1-4]|entree\w*|mbo ?[1-4])\b", re.IGNORECASE)
# Een vraag die de Studiekeuzedatabase beantwoordt: haar cijfers per opleiding (NSE-oordeel, doorstroom naar jaar 2), de
# databank zelf, of één opleiding bij alle aanbieders. "Naast elkaar" of "alle universiteiten" alleen niet: "zet het
# rendement van hbo en wo naast elkaar" is de CBS-cohorttabel.
_STUDIEKEUZE = re.compile(
    r"\b(?:nse\b|nse-\w+|nationale studentenenqu[eê]te|doorstroom naar (?:jaar 2|het tweede jaar)|studiekeuze\w*|"
    r"lcsk|alle aanbieders|aan alle (?:universiteiten|hogescholen))",
    re.IGNORECASE,
)
# Een opleiding met haar naam: "de bachelor Psychologie", "master Rechten", "de opleiding Geneeskunde", "B Informatica".
_OPLEIDING = re.compile(r"(?<!\w)(?:B|M|Ad) [A-Z]|\b(?:[Bb]achelor|[Mm]aster|[Oo]pleiding)(?:opleiding)? [A-Z]\w")
# Een termijn die de vraag noemt: "na 5 jaar", "binnen vijf jaar".
_TERMIJN = re.compile(r"\b(?:na|binnen) (\d+|een|twee|drie|vier|vijf|zes|zeven|acht|negen|tien) jaar\b", re.IGNORECASE)

# De catalogusbronnen achter de opties, voor de bewaking dat de trendoptie er niet meer jaren noemt dan ze geven (#1352).
# Het diplomaresultaat (`get_mbo_indicatoren`) staat niet in de catalogus en geeft drie schooljaren: dat zegt de
# trendoptie hieronder zelf.
BRONNEN = ("p04hogdipl", "85424NED", "85356NED", "gediplomeerde-mbo-studenten", "85702NED")
_PERIODE = (
    PERIODE[0],
    {
        **PERIODE[1],
        "beschrijving": "Eén cijfer per studiejaar, de vijf nieuwste; het diplomaresultaat van het mbo heeft er drie.",
    },
)

AANTAL = "Aantal diploma's in dat jaar"
RENDEMENT_4 = "Rendement na 4 jaar"
RENDEMENT_5 = "Rendement na 5 jaar"
RENDEMENT_7 = "Rendement na 7 jaar"
DIPLOMARESULTAAT = "Diplomaresultaat: het deel van de verlaters met een diploma"
RENDEMENT_MBO = "Diploma's na 3 jaar per eerstejaars"
_TERMIJNEN = {
    "4": RENDEMENT_4,
    "vier": RENDEMENT_4,
    "5": RENDEMENT_5,
    "vijf": RENDEMENT_5,
    "7": RENDEMENT_7,
    "zeven": RENDEMENT_7,
}

# Wat het cijfer is, voor de Uitgangspunt-regel na de keuze (agent/uitgangspunt.py): bij het ho gevolgd door de
# populatie van de geladen cohorttabel (#1368).
UITGANGSPUNT_HO = "ho-rendement: landelijk"
UITGANGSPUNT_MBO = "diplomaresultaat: geen rendement van starters"
UITGANGSPUNT_RENDEMENT_MBO = "diploma's na 3 jaar per eerstejaars: per instelling, geen cohortrendement"


# Per CBS-cohorttabel: wie er starten en welk diploma telt (#1368). 83282NED telt hbo en wo samen, 83286NED het hbo
# met de associate degree, 83285NED het wo; de studiefase (bachelor of master) is daar een dimensie.
COHORTEN = {
    "83282NED": ("starters in het ho, hbo en wo samen", "ho-diploma"),
    "83286NED": ("starters in het hbo, ook associate degree", "hbo-diploma"),
    "83285NED": ("starters in het wo", "wo-diploma"),
}
_HBO = re.compile(r"\b(hbo|hbo-\w+|hogescho(?:ol|len)\w*|associate degree)\b", re.IGNORECASE)
_WO = re.compile(r"\b(wo|wo-\w+|universiteit\w*)\b", re.IGNORECASE)


def _herkent(ctx: Context) -> bool:
    return bool(_rendement_gevraagd(ctx) or (_TELLING.search(ctx.vraag) and _DIPLOMA.search(ctx.vraag)))


def _rendement_gevraagd(ctx: Context) -> bool:
    return bool(_RENDEMENT.search(ctx.vraag) or MBO_MAAT.search(ctx.vraag))


def _aantal_gevraagd(ctx: Context) -> bool:
    return bool(_AANTAL.search(ctx.vraag) and _DIPLOMA.search(ctx.vraag)) and not _rendement_gevraagd(ctx)


def _definitie_ho(ctx: Context) -> str | None:
    """Een rendement vraagt de termijn (hieronder), een aantal niets: alleen een kale vraag kiest hier."""
    return "" if _rendement_gevraagd(ctx) or _aantal_gevraagd(ctx) else None


def _termijn(ctx: Context) -> str | None:
    """Alleen een rendement kent een termijn; noemt de vraag hem, dan ligt hij vast (het label, of "" buiten 4, 5, 7)."""
    if not _rendement_gevraagd(ctx):
        return ""
    if m := _TERMIJN.search(ctx.vraag):
        return _TERMIJNEN.get(m.group(1).lower(), "")
    return None


def _definitie_mbo(ctx: Context) -> str | None:
    """Een rendement blijft open: het mbo kent de diploma's na 3 jaar per eerstejaars (aanbevolen) en het
    diplomaresultaat. Noemt de vraag het diplomaresultaat of een aantal, dan ligt de keuze vast; noemt ze de maat zelf
    (#1465), dan ligt die vast."""
    if MBO_MAAT.search(ctx.vraag):
        return RENDEMENT_MBO
    return "" if _DIPLOMARESULTAAT.search(ctx.vraag) or _aantal_gevraagd(ctx) else None


def met_mbo_instelling(ctx: Context) -> bool:
    """Noemt de vraag of het profiel een instelling waarvoor de mbo-maten per instelling een getal geven? Een
    mbo-instelling uit het register, of een instelling die het register niet kent (geen gok over haar sector); een
    hogeschool of universiteit niet."""
    soorten = instellingtypen(ctx)
    if soorten:
        return "mbo" in soorten
    return bool(instelling.genoemde_namen(ctx.vraag) or str(ctx.settings.get("instelling") or "").strip())


def _aanbeveling_mbo(ctx: Context) -> str | None:
    """Een rendementsvraag aan het mbo: de diploma's na 3 jaar per eerstejaars, maar alleen met een mbo-instelling in de
    vraag of het profiel. Zonder instelling geeft geen van de maten per instelling een getal; dan is het
    diplomaresultaat de aanbeveling (geen aantal: dat is geen rendement), en na die keuze geeft de beurt een landelijk
    getal (agent/formulierroute.py) in plaats van een wedervraag."""
    if not _rendement_gevraagd(ctx):
        return None
    return RENDEMENT_MBO if met_mbo_instelling(ctx) else DIPLOMARESULTAAT


def per_opleiding(ctx: Context) -> bool:
    """Vraagt de vraag de cijfers van een opleiding of zet ze opleidingen of aanbieders naast elkaar (NSE-oordeel,
    doorstroom naar jaar 2, "alle universiteiten")? Dat beantwoordt de Studiekeuzedatabase (`get_studiekeuze`), met
    het diplomarendement per opleiding; een CBS-termijn of een sector hoort daar niet bij. Een opleiding met naam
    telt alleen bij een rendement: het aantal diploma's van een opleiding is DUO, met de vragen van dit profiel."""
    return bool(_STUDIEKEUZE.search(ctx.vraag) or (_OPLEIDING.search(ctx.vraag) and _rendement_gevraagd(ctx)))


def _sector(ctx: Context) -> str | None:
    """De mbo-maat in de vraag bestaat alleen voor het mbo: zonder sectorwoord, instelling of profiel ligt het onderwijs
    daarop vast (#1465). Een vraag per opleiding legt het onderwijs vast zonder optie: de vragen die bij één sector
    horen (de termijn, de mbo-definitie) vallen dan weg."""
    if per_opleiding(ctx):
        return ""
    gelezen = sector(ctx)
    return MBO if gelezen is None and MBO_MAAT.search(ctx.vraag) else gelezen


def _periode(ctx: Context) -> str | None:
    """Een vraag per opleiding krijgt geen formulier van dit profiel, dus ook geen periodevraag."""
    return "" if per_opleiding(ctx) else periode(ctx)


def _regio(ctx: Context) -> str | None:
    """Een rendement legt de regio vast: het ho-rendement is landelijk, het diplomaresultaat per instelling, een vraag
    per opleiding per aanbieder."""
    if _rendement_gevraagd(ctx) or _DIPLOMARESULTAAT.search(ctx.vraag) or per_opleiding(ctx):
        return ""
    return regio(ctx)


def _soort(ctx: Context) -> str | None:
    """Een rendement telt geen soort diploma: de keuze hoort alleen bij het aantal."""
    return "" if _SOORT.search(ctx.vraag) or _rendement_gevraagd(ctx) else None


def _niveau(ctx: Context) -> str | None:
    """Het mbo-niveau hoort alleen bij het aantal: een rendement of diplomaresultaat telt alle niveaus."""
    return "" if _NIVEAU.search(ctx.vraag) or _rendement_gevraagd(ctx) or _DIPLOMARESULTAAT.search(ctx.vraag) else None


_DIPLOMA_HO_AANTAL = {
    "label": AANTAL,
    "beschrijving": "Gediplomeerden per studiejaar, per instelling (DUO) of landelijk (CBS).",
    "aanbevolen": True,
}


def ho_sectoren_in_vraag(ctx: Context) -> set[str]:
    """Het hbo en het wo die de vraag zelf noemt: een sectorwoord of een genoemde instelling; zonder het profiel."""
    uit = vraagtypen(ctx) & {"hbo", "wo"}
    if _HBO.search(ctx.vraag):
        uit.add("hbo")
    if _WO.search(ctx.vraag):
        uit.add("wo")
    return uit


def cohorttabel(ctx: Context) -> str:
    """De CBS-cohorttabel die bij de sector past: hbo of wo alleen, anders hbo en wo samen (#1368).

    De sector in de vraag gaat voor die van het profiel: "rendement in het wo" is 83285NED, ook met een hogeschool in
    het profiel. Pas als de vraag geen hbo of wo noemt, beslist het profiel (de instelling of het domein)."""
    soorten = ho_sectoren_in_vraag(ctx) or typen(ctx) & {"hbo", "wo"}
    if soorten == {"hbo"}:
        return "83286NED"
    return "83285NED" if soorten == {"wo"} else "83282NED"


def _rendement(label: str, jaren: int, aanbevolen: bool = False, tabel: str = "83282NED") -> dict:
    populatie, diploma = COHORTEN[tabel]
    optie = {
        "label": label,
        "beschrijving": f"Welk deel van één startjaar ({populatie}) na {jaren} jaar een {diploma} heeft: "
        f"landelijk, uit CBS-cohorttabel {tabel}; niet per instelling.",
    }
    return {**optie, "aanbevolen": True} if aanbevolen else optie


def _definitie_ho_opties(ctx: Context) -> tuple[dict, ...]:
    tabel = cohorttabel(ctx)
    return (
        _DIPLOMA_HO_AANTAL,
        _rendement(RENDEMENT_4, 4, tabel=tabel),
        _rendement(RENDEMENT_5, 5, tabel=tabel),
        _rendement(RENDEMENT_7, 7, tabel=tabel),
    )


def _termijn_opties(ctx: Context) -> tuple[dict, ...]:
    tabel = cohorttabel(ctx)
    return (
        _rendement(RENDEMENT_4, 4, tabel=tabel),
        _rendement(RENDEMENT_5, 5, aanbevolen=True, tabel=tabel),
        _rendement(RENDEMENT_7, 7, tabel=tabel),
    )


# De onderwijssoort van het startjaar in 83282NED (hbo en wo samen): een selectie op één soort telt alleen die starters
# (#1569). Dezelfde codes als de sector in de andere ho-tabellen van CBS (tools/maten.py, SECTORCODES_CBS).
_STARTSOORT = {"A025294": "hbo", "A025297": "wo"}
# De kolom met de codes, niet haar `_label`-kolom (tools/cbs.py).
_STARTSOORT_KOLOM = re.compile(r"\w*onderwijssoort\w*(?<!_label)", re.IGNORECASE)
_STARTSOORT_FILTER = re.compile(r"trim\((\w*onderwijssoort\w*)\)\s+eq\s+'(\w+)'", re.IGNORECASE)


def _soorten_in_data(key: str) -> set[str | None] | None:
    """De soorten van het startjaar in de rijen van `key` (None voor een code die geen soort is, zoals het totaal);
    None als de selectie die kolom niet heeft."""
    df = store.get(key)
    kolom = next(
        (k for k in getattr(df, "columns", ()) if isinstance(k, str) and _STARTSOORT_KOLOM.fullmatch(k)),
        None,
    )
    if kolom is None or df is None:
        return None
    return {_STARTSOORT.get(str(v).strip().upper()) for v in df[kolom].dropna().unique()}


def _soorten_in_filter(known: store.KeyMeta) -> set[str | None] | None:
    """De soorten waarop één stap filterde: de laadaanroep (`laad`, een OData-filter) of een selectie van
    `query_data` (`stap`, haar filters zoals het model ze gaf); None als die stap niet op de soort filterde."""
    if known.laad:
        filters = known.laad[1].get("filters")
        tekst = filters.get("$filter") if isinstance(filters, dict) else filters
        codes = [m.group(2) for m in _STARTSOORT_FILTER.finditer(tekst)] if isinstance(tekst, str) else []
    else:
        codes = []
        for kolom, waarden in _stapfilters(known.stap).items():
            naam, op = parse_filter_key(kolom)
            if _STARTSOORT_KOLOM.fullmatch(naam) and op in ("eq", "in"):
                codes += [str(w) for w in (waarden if isinstance(waarden, list) else [waarden])]
    return {_STARTSOORT.get(c.strip().upper()) for c in codes} or None


def _stapfilters(stap: str | None) -> dict:
    """De filters van een selectie uit haar `stap` ("filters {…}; kolommen […]", tools/query.py)."""
    if not stap or not stap.startswith("filters "):
        return {}
    try:
        filters, _ = json.JSONDecoder().raw_decode(stap.removeprefix("filters "))
    except ValueError:
        return {}
    return filters if isinstance(filters, dict) else {}


def _startsoort(key: str) -> str | None:
    """De onderwijssoort van het startjaar (hbo of wo) van de selectie `key`; None als ze meer dan één soort (of het
    totaal) telt, of als dat niet vast te stellen is. Uit de store, niet uit de modeltekst: de rijen van de selectie
    als die de kolom nog heeft, anders het filter van de dichtstbijzijnde stap in haar keten die op de soort filterde,
    in de lading (`KeyMeta.laad`) of in `query_data` (`KeyMeta.stap`). Een filter in `query_data` geeft zo dezelfde
    populatie als een filter in de lading."""
    soorten = _soorten_in_data(key)
    if soorten is None:
        metas = (store.meta(k) for k in keten(key))
        soorten = next((s for m in metas if m is not None and (s := _soorten_in_filter(m)) is not None), None)
    return soorten.pop() if soorten and len(soorten) == 1 and None not in soorten else None


def _populatie(tabel: str, key: str) -> str:
    """Wie er starten in de selectie `key`: die van de tabel, of de soort waarop 83282NED filterde (#1569)."""
    if tabel == "83282NED" and (soort := _startsoort(key)):
        return f"starters in het {soort}"
    return COHORTEN[tabel][0]


def _geladen_cohorten(steps: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """De CBS-cohorttabellen waarop de toolstappen rusten, met de populatie van hun selectie, in volgorde. Per selectie
    (een key waar in deze beurt geen andere key van is afgeleid) de tabel van haar laadkey "cbs:<tabel>[:…]": laadde de
    beurt 83282NED en filterde `query_data` daarna op de wo-starters, dan telt die selectie, niet de hele lading."""
    keys = [k for _, result in steps for k in stapkeys(result) if laadkey(k).startswith("cbs:")]
    paren = ((laadkey(key).split(":")[1], key) for key in bladeren(keys))
    return list(dict.fromkeys((t, _populatie(t, key)) for t, key in paren if t in COHORTEN))


def uitgangspunt_delen(vraag: str, steps: list[tuple[str, str]]) -> list[str]:
    """Wat een rendement is, voor de Uitgangspunt-regel: `vraag` is de vraag met de gekozen opties, `steps` de
    toolstappen van de beurt.

    Een termijn bij een rendement is het ho-rendement, landelijk, met de populatie van de cohorttabel die de beurt
    laadde (#1368); laadde ze er geen (DUO, de Studiekeuzedatabase), dan zegt de regel er niets over. Filterde de
    lading van 83282NED (hbo en wo samen) op de onderwijssoort van het startjaar, dan noemt de regel die starters, niet
    "hbo en wo samen" (#1569): de populatie komt uit de selectie, niet blind uit de tabel. Het
    diplomaresultaat van het mbo is geen rendement van starters. De diploma's na 3 jaar per eerstejaars (#1336) zijn per
    instelling en geen cohortrendement, als de beurt `get_rendement_mbo` laadde, ook als de vraag de maat zelf noemt
    in een andere vorm of hoofdletter (#1465); "na 3 jaar" in dat label is geen termijn van het ho. Een aantal diploma's
    krijgt niets."""
    ctx = Context(vraag)
    zonder_mbo_maat = MBO_MAAT.sub("", vraag)
    uit = []
    if steps and _rendement_gevraagd(ctx) and _TERMIJN.search(zonder_mbo_maat):
        uit += [f"{UITGANGSPUNT_HO}, {populatie} (CBS {t})" for t, populatie in _geladen_cohorten(steps)]
    if steps and re.search(r"\bdiplomaresultaat\b", vraag, re.IGNORECASE):
        uit.append(UITGANGSPUNT_MBO)
    if MBO_MAAT.search(vraag) and any(naam == TOOL_GET_RENDEMENT_MBO for naam, _ in steps):
        uit.append(UITGANGSPUNT_RENDEMENT_MBO)
    return uit


DIPLOMAS = Profiel(
    "diplomas",
    _herkent,
    (
        Dimensie(
            "sector",
            "Onderwijs",
            "Diploma's in welk onderwijs?",
            (
                {"label": HO, "beschrijving": "Hogescholen en universiteiten.", "aanbevolen": True},
                {"label": MBO, "beschrijving": "Roc's en andere mbo-instellingen."},
            ),
            _sector,
        ),
        Dimensie(
            "diploma_ho",
            "Diploma's",
            "Wat wil je weten?",
            (_DIPLOMA_HO_AANTAL, _rendement(RENDEMENT_4, 4), _rendement(RENDEMENT_5, 5), _rendement(RENDEMENT_7, 7)),
            _definitie_ho,
            alleen_bij=("sector", HO),
            opties_bij=_definitie_ho_opties,
        ),
        Dimensie(
            "termijn",
            "Termijn",
            "Na hoeveel jaar tel je het rendement?",
            (_rendement(RENDEMENT_4, 4), _rendement(RENDEMENT_5, 5, aanbevolen=True), _rendement(RENDEMENT_7, 7)),
            _termijn,
            alleen_bij=("sector", HO),
            opties_bij=_termijn_opties,
        ),
        Dimensie(
            "diploma_mbo",
            "Diploma's",
            "Wat wil je weten?",
            (
                {
                    "label": AANTAL,
                    "beschrijving": "Gediplomeerden per studiejaar, landelijk (CBS) of per instelling (DUO).",
                    "aanbevolen": True,
                },
                {
                    "label": DIPLOMARESULTAAT,
                    "beschrijving": "Per mbo-instelling, naast de vergelijkingsgroep (DUO). Geen rendement van starters; "
                    "entree telt niet mee.",
                },
                {
                    "label": RENDEMENT_MBO,
                    "beschrijving": "Per mbo-instelling, per cohort eerstejaars, naast het regiogemiddelde (DUO), zoals "
                    "op Mijn instelling. Niet het diplomaresultaat van verlaters.",
                },
            ),
            _definitie_mbo,
            alleen_bij=("sector", MBO),
            aanbeveling=_aanbeveling_mbo,
        ),
        Dimensie(
            "soort",
            "Soort diploma",
            "Welk soort diploma telt mee bij het aantal?",
            (
                {"label": "Alle diploma's samen", "aanbevolen": True},
                {"label": "Bachelor"},
                {"label": "Master"},
                {"label": "Associate degree", "beschrijving": "Het hbo-diploma van twee jaar."},
            ),
            _soort,
            alleen_bij=("sector", HO),
        ),
        Dimensie(
            "niveau",
            "Mbo-niveau",
            "Welk mbo-niveau telt mee bij het aantal?",
            (
                {"label": "Alle niveaus samen", "aanbevolen": True},
                {"label": "Niveau 4"},
                {"label": "Niveau 3"},
                {"label": "Niveau 2"},
            ),
            _niveau,
            alleen_bij=("sector", MBO),
        ),
        Dimensie("periode", "Periode", "Welk jaar?", _PERIODE, _periode),
        Dimensie(
            "regio",
            "Regio",
            "Waar tel je de diploma's?",
            regio_van_studenten(
                "Eén cijfer per instelling (DUO), ook voor het diplomaresultaat; het ho-rendement bestaat alleen landelijk."
            ),
            _regio,
        ),
    ),
)
