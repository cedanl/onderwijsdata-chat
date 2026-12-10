from __future__ import annotations

import contextvars
import difflib
import functools
import logging
import numbers
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field

import httpx
import pandas as pd
from onderwijsbronnen import duo

from core import actualiteit, brongebruik
from core.logging_util import foutkenmerk, tekst_kenmerk
from core.plaatsnaam import plaatsnaam
from core.sentinels import mask_sentinels
from tools import duo_bestandskeuze, mbo_indicatoren, periode

from . import arbeidsmarkt, bronblok, kaart_regio, sbi_koppeling, vacatures_cbs
from .instellingen import get_adres_lookup, instellingsprofiel, resolve_alias
from .instellingen import get_all as get_all_instellingen

logger = logging.getLogger(__name__)

_INSTROOM_MBO = "INSTROOM MBO"
_BOL_VOLTIJD = "BOL voltijd"
_BOL_DEELTIJD = "BOL deeltijd"

# Welk soort jaar de reeksen van de dashboards hebben, voor hun labels (#904, #847). Ingeschrevenen en eerstejaars (ho
# STUDIEJAAR, mbo JAAR) en de cohorten van het rendement (het jaar van de eerstejaars) zijn schooljaren: 2025 is
# 2025/26. De gediplomeerden (ho DIPLOMAJAAR, mbo de DIP…-kolommen) hebben een diplomajaar: DUO legt niet vast of dat
# een kalender- of studiejaar is, dus het blijft een jaartal (CH-41, tools/periode.GEEN_SCHOOLJAAR).
PERIODEN = {
    "ingeschrevenen": periode.jaarsoort("STUDIEJAAR"),
    "eerstejaars": periode.jaarsoort("STUDIEJAAR"),
    "cohorten": periode.jaarsoort("STUDIEJAAR"),
    "gediplomeerden": periode.jaarsoort("DIPLOMAJAAR"),
}


# ─── Wat er niet laadde (#901) ───────────────────────────────────────────────

BRON_NIET_BESCHIKBAAR = "De DUO-data is nu niet beschikbaar. Probeer het over een paar minuten opnieuw."


@dataclass(frozen=True)
class _Onderdeel:
    """Een onderdeel dat een dashboard kan missen: de naam zoals de gebruiker hem leest, en de bron erachter. Aan de
    bron ziet de frontend welke gaten bij welk dashboard horen: /api/dashboard/regio dient er twee."""

    naam: str
    bron: str


_ONDERDEEL_KAART = _Onderdeel("Kaart", "DUO")
_ONDERDEEL_HOOFDGROEPEN = _Onderdeel("Ingeschrevenen per hoofdgroep", "DUO")
_ONDERDEEL_EERSTEJAARS = _Onderdeel("Eerstejaars", "DUO")
_ONDERDEEL_GEDIPLOMEERDEN = _Onderdeel("Gediplomeerden", "DUO")
_ONDERDEEL_VACATURES = _Onderdeel("Vacatures (CBS)", "CBS")
_ONDERDEEL_ROA_SCHOOLVERLATERS = _Onderdeel("Arbeidsmarktpositie schoolverlaters (ROA)", "ROA")
_ONDERDEEL_ROA_PROGNOSE = _Onderdeel("Arbeidsmarktprognose (ROA)", "ROA")
_ONDERDEEL_JAARDOCUMENT = _Onderdeel("Jaarresultaat, diplomaresultaat en nieuwe vsv'ers (DUO)", "DUO")


class BronNietBeschikbaar(Exception):
    """De instelling is niet te vinden omdat een hoofdbron niet laadde: dat is geen "niet gevonden" (#901)."""

    def __init__(self) -> None:
        super().__init__(BRON_NIET_BESCHIKBAAR)


@dataclass
class _Gaten:
    """Wat er tijdens één dashboardlading niet laadde: onderdeel → reden, en of een hoofdbron uitviel."""

    onderdelen: dict[_Onderdeel, str] = field(default_factory=dict)
    hoofdbron_mislukt: bool = False


# Per lading, in de thread die laadt: de onderdelen hieronder melden hun gat zonder dat elke aanroep een lijst
# doorgeeft. Buiten een dashboardlading (een test die een onderdeel los aanroept) is er geen verzameling.
_gaten: contextvars.ContextVar[_Gaten | None] = contextvars.ContextVar("dashboard_gaten", default=None)


def _reden(e: Exception) -> str:
    """Waarom een onderdeel ontbreekt, in woorden voor de gebruiker; nooit de fouttekst zelf (#502)."""
    if isinstance(e, (TimeoutError, httpx.TimeoutException)):
        return "de bron antwoordde niet op tijd"
    if isinstance(e, httpx.HTTPStatusError):
        return f"de bron antwoordde met HTTP {e.response.status_code}"
    if isinstance(e, (OSError, httpx.TransportError)):
        return "de bron was niet bereikbaar"
    return "de data van de bron kon niet worden verwerkt"


def _niet_beschikbaar(
    e: Exception, bericht: str, *args, onderdeel: _Onderdeel | None = None, instelling: str | None = None
) -> None:
    """Een onderdeel dat niet laadt: op WARNING het type en een kenmerk, de traceback op DEBUG (#819).

    Met `onderdeel` komt het gat ook in de payload (`niet_beschikbaar`), zodat het dashboard het noemt in plaats van
    het onderdeel stil weg te laten (#901). De fouttekst van httpx citeert de request-URL, een traceback de waarden
    in de aanroep (#502): die gaan niet mee. De gevraagde `instelling` is een ongevalideerde queryparameter, dus
    gebruikerstekst: op WARNING alleen haar lengte en hash, de naam zelf op DEBUG (#907).
    """
    if instelling is None:
        logger.warning(bericht + ": %s", *args, foutkenmerk(e))
        logger.debug(bericht, *args, exc_info=e)
    else:
        logger.warning(bericht + " (%s): %s", *args, tekst_kenmerk(instelling, "instelling_"), foutkenmerk(e))
        logger.debug(bericht + " voor %s", *args, instelling, exc_info=e)
    gaten = _gaten.get()
    if gaten is not None and onderdeel is not None:
        gaten.onderdelen.setdefault(onderdeel, _reden(e))


def _hoofdbron_niet_beschikbaar(e: Exception, bericht: str, instelling: str) -> None:
    """De lading die zegt of de instelling bestaat, mislukte: wordt ze nergens gevonden, dan is dat een storing."""
    _niet_beschikbaar(e, bericht, instelling=instelling)
    gaten = _gaten.get()
    if gaten is not None:
        gaten.hoofdbron_mislukt = True


def _dashboardlading(laad: Callable[[str], dict]) -> Callable[[str], dict]:
    """Een dashboard-eindpunt: verzamelt wat er niet laadde en zet het in de payload (#901).

    - Niet gevonden terwijl een hoofdbron uitviel: BronNietBeschikbaar, geen `gevonden: False` met "pas de naam aan".
    - Gevonden met gaten: `niet_beschikbaar` = [{onderdeel, bron, reden}], in de volgorde waarin ze uitvielen.
    - Gevonden: `bronnen`, het bronblok van wat de lading gebruikte (#904, data/bronblok.py), en `perioden`, het
      soort jaar per reeks (PERIODEN).
    """

    @functools.wraps(laad)
    def binnen(instelling: str) -> dict:
        gaten = _Gaten()
        token = _gaten.set(gaten)
        try:
            with brongebruik.verzamel() as gebruikt:
                result = laad(instelling)
        finally:
            _gaten.reset(token)
        if not result.get("gevonden") and gaten.hoofdbron_mislukt:
            raise BronNietBeschikbaar
        if result.get("gevonden"):
            result["bronnen"] = bronblok.blok(gebruikt)
            result["perioden"] = dict(PERIODEN)
        if gaten.onderdelen:
            result["niet_beschikbaar"] = [
                {"onderdeel": o.naam, "bron": o.bron, "reden": r} for o, r in gaten.onderdelen.items()
            ]
        return result

    return binnen


def _poging(laad: Callable[..., dict | None], *args) -> dict | None:
    """Zoek de instelling in één sector. Vindt de poging haar niet, dan tellen de bestanden die ze daarvoor laadde
    niet als gebruikt: een mbo-dashboard rust niet op p01hoinges omdat de ho-poging daar de naam zocht (#904)."""
    with brongebruik.verzamel() as gebruikt:
        uit = laad(*args)
    if uit:
        brongebruik.meld(*gebruikt)
    return uit


_MAX_SUGGESTIONS = 5  # zoveel toont het dashboard
# Een suggestie hoort bij een tikfout (#1102): "ROC Mondrian" lijkt voor 0,96 op "ROC Mondriaan", maar "Horizon College"
# lijkt voor 0,73 op "Deltion College" alleen door het woord "college". Een instelling die niet in het DUO-bestand staat
# krijgt dan geen suggestie, in plaats van namen uit een ander deel van het land.
_TIKFOUT_GRENS = 0.85
# Waarom een onbekende instelling geen suggesties heeft, en waar ze wel op te vinden is (#929).
_GEEN_SUGGESTIES = "Geen instellingsnaam lijkt hierop. Zoek op de naam, een afkorting of de instellingscode (BRIN)."
# De leerwegkolommen van mbo-studenten-per-instelling met hun naam in het dashboard. Samen zijn ze het totaal
# ingeschrevenen; een verdeling die er één weglaat, telt niet op tot dat totaal (Extraneus, #899).
_MBO_LEERWEGEN = {"BBL": "BBL", _BOL_VOLTIJD: "BOLVT", _BOL_DEELTIJD: "BOLDT", "Extraneus": "EX"}
_MBO_LEERWEG_COLS = list(_MBO_LEERWEGEN.values())
# TOTAAL MBO in instromende-mbo-studenten telt de ingeschrevenen, nieuw of niet: geen instroom en geen diploma's
# (domeinregel mbo-instroom-totaal-mbo, #899).
_MBO_INGESCHREVEN_KOLOM = "TOTAAL MBO"
_HOOFDGROEP = "HOOFDGROEP NAAM"
_SOORT = "SOORT"  # het type van de instelling op een rij (hbo, wo of mbo), voor de landelijke ranking per type (#928)
_SECTOR_GEMIDDELD_JAREN = 3  # de aanbodzijde van de arbeidsmarktmatch: gediplomeerden, gemiddeld over 3 jaar
# Schaarste: het vacature-aandeel van een sector is meer dan _MATCH_DREMPEL keer zijn diploma-aandeel; overaanbod:
# omgekeerd; daartussen evenwicht (_match_label). Het dashboard toont de waarde bij de score (#900).
_MATCH_DREMPEL = 1.2
# Onder zoveel gediplomeerden per jaar (het gemiddelde over _SECTOR_GEMIDDELD_JAREN) krijgt een sector geen label en geen
# verhouding (#952): één diploma meer of minder verschoof de verhouding met tientallen procenten (Tilburg University,
# Techniek: 52,15 bij 63; BUas 7,73 bij 13).
_MATCH_MIN_GEDIPLOMEERDEN = 30
# Waarom een sector geen label en geen verhouding heeft (`match_weggelaten`), zoals de redenen van het rendement.
# Een sector die in de koppeltabel (data/sbi_onderwijssector.csv) bij geen bedrijfstak hoort (#1225).
_MATCH_GEEN_KOPPELING = "geen vacaturegegevens per bedrijfstak voor deze sector"
# Een sector met bedrijfstakken waarvoor CBS in deze kwartalen geen cijfer heeft: onbekend, geen 0.
_MATCH_GEEN_GEGEVENS = "geen gegevens: CBS heeft voor de bedrijfstakken van deze sector geen cijfer in deze kwartalen"
_MATCH_GEEN_VACATURES = "geen vacatures of geen gediplomeerden om af te zetten"
_MATCH_TE_WEINIG = f"te weinig gediplomeerden: minder dan {_MATCH_MIN_GEDIPLOMEERDEN} per jaar"
# Een label dat kantelt als elke onderdrukte diplomacel 1 telt in plaats van 0 (_match_kantelend, #1343).
_MATCH_KANTELT = "label hangt af van onderdrukte diplomacellen: DUO publiceert aantallen van 1 tot en met 4 niet"

# Handgemaakte referentielijsten met datum en bron (#316); zie tests/test_referentielijsten.py.
REFERENTIELIJSTEN: dict[str, dict[str, str]] = {
    "_CITY_COORDS": {"bijgewerkt": "2026-11-05", "bron": "handmatig: benaderde coördinaten van onderwijssteden"},
}

# Benaderde coördinaten van de plaatsen van de hoofdvestigingen (PLAATSNAAM in hoofdletters, zoals de DUO-adressen hem
# spellen, ook "HENGELO OV" en "VELP GLD") → lat/lon. Elke plaats uit adressen_ho en adressen_mbo staat erin:
# tests/test_dashboard_kaart.py legt dat vast tegen de bevroren bestanden. Tot #951 ontbrak Etten-Leur, en daarmee
# Curio op haar eigen kaart.
_CITY_COORDS: dict[str, tuple[float, float]] = {
    "AMSTERDAM": (52.374, 4.899),
    "ROTTERDAM": (51.922, 4.480),
    "'S-GRAVENHAGE": (52.081, 4.313),
    "S GRAVENHAGE": (52.081, 4.313),
    "DEN HAAG": (52.081, 4.313),
    "HAAG": (52.081, 4.313),
    "UTRECHT": (52.091, 5.114),
    "EINDHOVEN": (51.438, 5.480),
    "GRONINGEN": (53.222, 6.568),
    "TILBURG": (51.560, 5.090),
    "ALMERE": (52.370, 5.215),
    "BREDA": (51.588, 4.776),
    "NIJMEGEN": (51.842, 5.853),
    "ENSCHEDE": (52.222, 6.897),
    "HAARLEM": (52.381, 4.637),
    "ARNHEM": (51.985, 5.899),
    "AMERSFOORT": (52.157, 5.389),
    "'S-HERTOGENBOSCH": (51.696, 5.304),
    "DEN BOSCH": (51.696, 5.304),
    "MAASTRICHT": (50.852, 5.691),
    "LEIDEN": (52.160, 4.494),
    "DORDRECHT": (51.810, 4.668),
    "ZWOLLE": (52.508, 6.090),
    "LEEUWARDEN": (53.201, 5.799),
    "ALKMAAR": (52.631, 4.750),
    "DELFT": (52.012, 4.357),
    "APELDOORN": (52.217, 5.967),
    "DEVENTER": (52.254, 6.163),
    "VENLO": (51.370, 6.173),
    "EDE": (52.048, 5.665),
    "ZAANDAM": (52.438, 4.819),
    "WAGENINGEN": (51.968, 5.665),
    "MEPPEL": (52.698, 6.196),
    "ROOSENDAAL": (51.530, 4.461),
    "DRACHTEN": (53.107, 6.099),
    "ROERMOND": (51.194, 5.987),
    "SITTARD": (51.001, 5.870),
    "HEERLEN": (50.889, 5.979),
    "MIDDELBURG": (51.499, 3.614),
    "VLISSINGEN": (51.453, 3.573),
    "LELYSTAD": (52.517, 5.469),
    "EMMEN": (52.785, 6.899),
    "ASSEN": (52.992, 6.563),
    "ZUTPHEN": (52.138, 6.197),
    "HELMOND": (51.482, 5.665),
    "DOETINCHEM": (51.963, 6.296),
    "HARDERWIJK": (52.340, 5.619),
    "KAMPEN": (52.554, 5.914),
    "ALMELO": (52.358, 6.664),
    "HENGELO": (52.265, 6.792),
    "ZOETERMEER": (52.059, 4.500),
    "ALPHEN AAN DEN RIJN": (52.132, 4.659),
    "PURMEREND": (52.503, 4.954),
    "SNEAK": (53.033, 5.659),
    "SNEEK": (53.033, 5.659),
    "VENRAY": (51.527, 5.978),
    "SITTARD-GELEEN": (51.001, 5.870),
    "GOES": (51.505, 3.889),
    "TERNEUZEN": (51.335, 3.830),
    "BERGEN OP ZOOM": (51.495, 4.287),
    "WOERDEN": (52.088, 4.887),
    "NIEUWEGEIN": (52.033, 5.083),
    "HOUTEN": (52.031, 5.168),
    "ZEIST": (52.088, 5.229),
    "BUSSUM": (52.274, 5.163),
    "HILVERSUM": (52.224, 5.179),
    "ZAANSTAD": (52.438, 4.819),
    "GOUDA": (52.017, 4.707),
    "SCHIEDAM": (51.916, 4.387),
    "SPIJKENISSE": (51.845, 4.331),
    "HOOFDDORP": (52.302, 4.692),
    "AMSTERDAM-ZUIDOOST": (52.317, 4.966),
    "DIEMEN": (52.336, 4.949),
    "WEESP": (52.308, 5.040),
    "ETTEN-LEUR": (51.571, 4.636),
    "HENGELO OV": (52.265, 6.792),
    "LOCHEM": (52.160, 6.415),
    "TIEL": (51.887, 5.430),
    "VLAARDINGEN": (51.912, 4.342),
    "VELP GLD": (51.995, 5.974),
}


# ─── Regio context ────────────────────────────────────────────────────────────
# De vergelijkingsgroep van Mijn instelling is type-zuiver (#926): een hogeschool naast hogescholen, een universiteit
# naast universiteiten, een mbo-instelling naast mbo-instellingen. De regio verbreedt van arbeidsmarktregio via
# provincie naar landelijk, tot er ten minste _MIN_PEERS andere instellingen van hetzelfde type in zitten; de trede die
# afviel, staat met reden in het label. Instelling en peers krijgen hun regio van dezelfde regel: het DUO-adres.
# Een peer telt alleen vanaf _MIN_PEER_OMVANG van de eigen omvang, in elke trede (#1008). Het regiototaal telt wel elke
# instelling van het type in de trede, ook onder die drempel (`regio_codes`, #1339): "landelijk" is dan het totaal van
# het Landelijk dashboard.

# Een gemiddelde over één andere instelling is die instelling, over twee nog erg smal: daarom ten minste drie (#948).
_MIN_PEERS = 3
# Een peer telt vanaf dit deel van de eigen omvang (ingeschrevenen in het laatste jaar), grens inbegrepen (#1008). Zonder
# deze drempel vergeleek de Universiteit Utrecht (37.090) met drie theologische universiteiten van 118 tot 445
# studenten. Alleen een ondergrens: een veel grotere peer telt wel.
_MIN_PEER_OMVANG = 0.10
# Waarom een kerncijfer geen gemiddelde toont: in het laatste jaar hebben te weinig peers een waarde (#1007).
TE_WEINIG_PEERS = "te weinig vergelijkbare instellingen met cijfers"
_TREDEN = ("arbeidsmarktregio", "provincie")  # van smal naar breed; daarna landelijk
_ONDERWIJSTYPEN = {"ho": ("hbo", "wo"), "mbo": ("mbo",)}
# Het type van een instelling als zelfstandig naamwoord: enkelvoud, meervoud.
_SOORTNAAM = {
    "hbo": ("hogeschool", "hogescholen"),
    "wo": ("universiteit", "universiteiten"),
    "mbo": ("mbo-instelling", "mbo-instellingen"),
}


@dataclass(frozen=True)
class RegioContext:
    """De vergelijkingsgroep van een instelling: de andere instellingen van hetzelfde type in de smalste regio waarin
    er genoeg zijn (#926)."""

    regio_naam: str  # "Midden-Utrecht", "Noord-Brabant"; "Nederland" bij landelijk
    regio_type: str  # "arbeidsmarktregio" | "provincie" | "nationaal"
    provincie: str | None  # Altijd de provincie (voor de CBS-vacatures en display)
    self_code: str  # BRIN-code van de target-instelling
    peer_codes: frozenset  # BRIN-codes van de peers: hetzelfde type, dezelfde regio, excl. zichzelf
    soort: str  # "hbo" | "wo" | "mbo": het type van de instelling en van elke peer
    terugval: str | None  # waarom de vergelijking niet in een smallere regio staat; None als dat niet speelde
    # Elke andere instelling van het type in de trede, ook onder de omvangsdrempel: de codes achter het regiototaal
    # (#1339). None bij een groep zonder trede (de eigen groep van de chat): dan telt het totaal over de peers.
    regio_codes: frozenset | None = None


@dataclass(frozen=True)
class _Afgevallen:
    """Een trede zonder genoeg peers: hoeveel er van vergelijkbare omvang waren, en hoeveel te klein (#1008)."""

    regio_type: str
    regio_naam: str
    n: int  # andere instellingen van het type in de regio die meetellen
    te_klein: int  # andere instellingen van het type in de regio onder de omvangsdrempel (of zonder omvang)


def _terugvalreden(soort: str, afgevallen: list[_Afgevallen], zonder_adres: bool) -> str | None:
    """Waarom de vergelijking niet in een smallere regio staat: de breedste trede die afviel, met haar aantal. Vielen
    daar instellingen af op omvang, dan zegt de reden dat, met het aantal van vergelijkbare omvang (#1008)."""
    if zonder_adres:
        return "regio onbekend: DUO heeft geen adres van de instelling"
    if not afgevallen:
        return None
    trede = afgevallen[-1]
    meer = _SOORTNAAM[soort][1]
    if not trede.te_klein:
        return f"te weinig {meer} in {trede.regio_type} {trede.regio_naam} ({trede.n} andere)"
    return (
        f"te weinig {meer} van vergelijkbare omvang in {trede.regio_type} {trede.regio_naam} "
        f"({trede.n} van {trede.n + trede.te_klein} andere; minder dan {_MIN_PEER_OMVANG:.0%} van de eigen omvang)"
    )


def _ho_omvang(df_inges: pd.DataFrame) -> dict[str, int]:
    """{INSTELLINGSCODE_ACTUEEL: ingeschrevenen} in het laatste STUDIEJAAR, hbo en wo samen."""
    laatste = df_inges[df_inges["STUDIEJAAR"] == df_inges["STUDIEJAAR"].max()]
    som = _som(laatste, "INSTELLINGSCODE_ACTUEEL", "AANTAL_INGESCHREVENEN").dropna()
    return {str(code): int(n) for code, n in som.items()}


def _mbo_omvang(df_mbo: pd.DataFrame) -> dict[str, int]:
    """{instellingscode: ingeschrevenen} in het laatste JAAR: de leerwegen opgeteld per naam, over al haar codes (#923),
    en die som bij elke code van de naam."""
    laatste = df_mbo[df_mbo["JAAR"] == df_mbo["JAAR"].max()]
    per_naam = _som(laatste, "INSTELLINGSNAAM", _MBO_LEERWEG_COLS).dropna()
    return {code: int(per_naam[naam]) for code, naam in _mbo_code_naam(df_mbo).items() if naam in per_naam.index}


def _omvang_per_code(onderwijs_type: str) -> dict[str, int]:
    """De omvang van elke instelling van `onderwijs_type` ("ho" of "mbo"): haar ingeschrevenen in het laatste jaar.
    Een lege cel telt niet mee (een ondergrens); een instelling met alleen lege cellen heeft geen omvang. Laadt de bron
    niet, dan {}: de vergelijkingsgroep komt dan zonder omvangsdrempel, het dashboard breekt er niet op (#1008)."""
    try:
        if onderwijs_type == "ho":
            return _ho_omvang(_load_ho_ingeschrevenen())
        return _mbo_omvang(_load_mbo_studenten())
    except Exception as e:
        _niet_beschikbaar(e, "regio-context: omvang van de instellingen niet beschikbaar")
        return {}


def _groot_genoeg(codes: frozenset, omvang: dict[str, int], eigen: int | None) -> frozenset:
    """De codes met een omvang van ten minste _MIN_PEER_OMVANG van `eigen`. Zonder eigen omvang (onbekend of 0) geen
    drempel; met eigen omvang telt een code zonder omvang niet."""
    if not eigen:
        return codes
    return frozenset(c for c in codes if omvang.get(c, 0) / eigen >= _MIN_PEER_OMVANG)


def _build_regio_context(instelling_naam: str, onderwijs_type: str) -> RegioContext | None:
    """De vergelijkingsgroep van een instelling (#926); None als het register haar niet kent als `onderwijs_type`
    ("ho": hbo of wo; "mbo").

    Per trede (arbeidsmarktregio, provincie) de instellingen van hetzelfde type met hun DUO-adres in die regio en met ten
    minste _MIN_PEER_OMVANG van de eigen omvang (#1008); de eerste trede met ten minste _MIN_PEERS wint. Anders
    landelijk: alle andere instellingen van hetzelfde type, met dezelfde omvangsdrempel.
    """
    adres = get_adres_lookup()
    registry = get_all_instellingen()

    target = next((i for i in registry if i["naam"].lower() == instelling_naam.lower()), None)
    if not target or target.get("type") not in _ONDERWIJSTYPEN[onderwijs_type]:
        return None
    self_code = target.get("instellingscode")
    if not self_code:
        return None

    soort = target["type"]
    zelfde_soort = frozenset(
        i["instellingscode"]
        for i in registry
        if i.get("type") == soort and i.get("instellingscode") and i["instellingscode"] != self_code
    )
    self_info = adres.get(self_code, {})
    provincie = self_info.get("provincie")
    omvang = _omvang_per_code(onderwijs_type)

    def vergelijkbaar(codes: frozenset) -> frozenset:
        return _groot_genoeg(codes, omvang, omvang.get(self_code))

    def context(
        regio_naam: str, regio_type: str, alle: frozenset, peers: frozenset, terugval: str | None
    ) -> RegioContext:
        return RegioContext(regio_naam, regio_type, provincie, self_code, peers, soort, terugval, alle)

    afgevallen: list[_Afgevallen] = []
    for regio_type in _TREDEN:
        regio_naam = self_info.get(regio_type)
        if not regio_naam:
            continue
        in_regio = frozenset(c for c in zelfde_soort if adres.get(c, {}).get(regio_type) == regio_naam)
        peers = vergelijkbaar(in_regio)
        if len(peers) >= _MIN_PEERS:
            return context(
                regio_naam, regio_type, in_regio, peers, _terugvalreden(soort, afgevallen, zonder_adres=False)
            )
        afgevallen.append(_Afgevallen(regio_type, regio_naam, len(peers), len(in_regio) - len(peers)))
    landelijk = vergelijkbaar(zelfde_soort)
    return context("Nederland", "nationaal", zelfde_soort, landelijk, _terugvalreden(soort, afgevallen, not self_info))


# ─── Sommen met onderdrukte en ontbrekende cellen (#902) ─────────────────────
# _duo_load maskeert DUO's -1 tot een lege cel; een cel kan ook in het bestand leeg zijn. Een som telt een lege cel
# niet mee en is dan een ondergrens ("ten minste"): elke lader meldt daarom per reeks hoeveel lege cellen erin vallen
# (`onderdrukt`). Een groep met alleen lege cellen krijgt geen waarde (een gat in de reeks), geen 0. Zo houdt het
# dashboard "ontbreekt" gescheiden van 0, zoals de chat (core/sentinels.py).

Kolommen = str | list[str]


def _als_lijst(kolommen: Kolommen) -> list[str]:
    return [kolommen] if isinstance(kolommen, str) else list(kolommen)


def _som(df: pd.DataFrame, by, kolommen: Kolommen) -> pd.Series:
    """Som per groep over de telkolommen; NaN als elke cel van de groep leeg is."""
    return df.groupby(by)[_als_lijst(kolommen)].sum(min_count=1).sum(axis=1, min_count=1)


def _leeg(df: pd.DataFrame, by, kolommen: Kolommen) -> pd.Series:
    """Per groep het aantal lege cellen in de telkolommen."""
    return df.assign(_leeg=df[_als_lijst(kolommen)].isna().sum(axis=1)).groupby(by)["_leeg"].sum()


def _sleutel(k) -> int | str:
    """Een jaar als int, een sector of instelling als str (pandas geeft numpy-getallen)."""
    return int(k) if isinstance(k, numbers.Number) else str(k)


def _ints(series: pd.Series) -> dict:
    """{sleutel: int} zonder de groepen zonder waarde, op volgorde van de sleutel."""
    return {_sleutel(k): int(v) for k, v in series.dropna().sort_index().items()}


def _alleen_leeg(series: pd.Series) -> dict:
    """Alleen de groepen met minstens één lege cel."""
    return {_sleutel(k): int(v) for k, v in series.items() if v}


def _reeks(df: pd.DataFrame, jaar_col: str, kolommen: Kolommen) -> tuple[dict[int, int], dict[int, int]]:
    """({jaar: som}, {jaar: lege cellen}): een jaar met alleen lege cellen ontbreekt, een jaar met lege cellen is een
    ondergrens."""
    return _ints(_som(df, jaar_col, kolommen)), _alleen_leeg(_leeg(df, jaar_col, kolommen))


def _genest(df: pd.DataFrame, buiten: str, binnen: str, kolommen: Kolommen) -> tuple[dict, dict]:
    """({buiten: {binnen: som}}, {buiten: {binnen: lege cellen}}), zonder lege groepen."""

    def nest(series: pd.Series) -> dict:
        uit: dict = {}
        for sleutel, v in series.items():
            b, j = sleutel  # ty: ignore[not-iterable] — de index is (buiten, binnen)
            uit.setdefault(_sleutel(b), {})[int(j)] = int(v)
        return uit

    leeg = _leeg(df, [buiten, binnen], kolommen)
    return nest(_som(df, [buiten, binnen], kolommen).dropna()), nest(leeg[leeg > 0])


def _met_onderdrukt(result: dict, sleutel: str, leeg: dict) -> None:
    """Zet de lege cellen van een reeks onder result["onderdrukt"][sleutel], alleen als er een is."""
    if leeg:
        result.setdefault("onderdrukt", {})[sleutel] = leeg


# ─── Benchmark helpers ────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _PeerReeks:
    """Eén reeks over de peers van een regio, alleen over de peers met gegevens (#903, #925).

    Een peer met in elk jaar 0 of een lege cel (BBO de Schalm: elk jaar 0 en een onderdrukte cel) heeft geen gegevens.
    Hij telt niet mee in het gemiddelde, het aantal peers, het totaal en de lege cellen; hij staat in `geen_gegevens`,
    zodat de lijst en het aantal niet stil uiteenlopen. Een peer met één echt nuljaar en verder waarden telt wel mee.
    Het regiototaal komt niet uit deze reeks: dat telt elke instelling van de trede (_anderen_in_totaal, #1339).
    """

    gemiddelde: dict[int, float]  # {jaar: gemiddelde over de peers met een waarde in dat jaar}
    n_per_jaar: dict[int, int]  # {jaar: aantal peers achter dat gemiddelde}; niet elke peer heeft elk jaar een waarde
    per_peer: dict[str, dict[int, int]]  # {naam: {jaar: waarde}}; een jaar met alleen lege cellen ontbreekt
    leeg: dict[int, int]  # {jaar: lege cellen}: het gemiddelde en het totaal van zo'n jaar zijn een ondergrens
    totaal: dict[int, int]  # {jaar: som over de peers}
    geen_gegevens: list[str]  # de peers zonder één waarde boven 0, op naam


def _peer_reeks(
    df: pd.DataFrame,
    code_col: str,
    inst_col: str,
    peer_codes: frozenset,
    jaar_col: str,
    kolommen: Kolommen,
) -> _PeerReeks:
    """De reeks van de peers in `peer_codes` (waarden van code_col), met hun naam uit inst_col."""
    subset = df[df[code_col].isin(peer_codes)]
    namen = subset.groupby(code_col)[inst_col].first()
    per_inst = _som(subset, [code_col, jaar_col], kolommen).dropna()
    met_gegevens = per_inst[per_inst > 0].index.unique(level=code_col)
    subset = subset[subset[code_col].isin(met_gegevens)]
    per_inst = per_inst[per_inst.index.get_level_values(code_col).isin(met_gegevens)]
    per_jaar = per_inst.groupby(level=jaar_col)
    return _PeerReeks(
        gemiddelde={int(k): round(float(v), 1) for k, v in per_jaar.mean().items()},
        n_per_jaar=_ints(per_jaar.count()),
        per_peer={str(namen[c]): _ints(r.droplevel(code_col)) for c, r in per_inst.groupby(level=code_col)},
        leeg=_alleen_leeg(_leeg(subset, jaar_col, kolommen)),
        totaal=_ints(_som(subset, jaar_col, kolommen)),
        geen_gegevens=sorted(str(namen[c]) for c in namen.index.difference(met_gegevens)),
    )


def _met_aantal_peers(bm: dict, sleutel: str, n_per_jaar: dict[int, int]) -> None:
    """Zet het aantal peers achter het gemiddelde per jaar onder bm["n_per_jaar"][sleutel]; `n_instellingen` is dat
    aantal in het laatste jaar met ingeschrevenen, niet het aantal instellingen in het register van de regio (#903)."""
    bm.setdefault("n_per_jaar", {})[sleutel] = n_per_jaar
    if sleutel == "ingeschrevenen":
        bm["n_instellingen"] = n_per_jaar[max(n_per_jaar)] if n_per_jaar else 0


def _met_peerdrempel(bm: dict, sleutel: str, n_per_jaar: dict[int, int]) -> None:
    """Hebben in het laatste jaar minder dan _MIN_PEERS peers een waarde, dan staat de reden onder
    bm["te_weinig_peers"][sleutel]: het kerncijfer toont dan geen gemiddelde (#1007). De groep kan groot genoeg zijn
    terwijl maar één peer cijfers heeft; dan is het "gemiddelde" die ene instelling. De reeks zelf blijft staan."""
    if n_per_jaar and n_per_jaar[max(n_per_jaar)] < _MIN_PEERS:
        bm.setdefault("te_weinig_peers", {})[sleutel] = TE_WEINIG_PEERS


def _met_geen_gegevens(bm: dict, sleutel: str, reeks: _PeerReeks) -> None:
    if reeks.geen_gegevens:
        bm.setdefault("geen_gegevens", {})[sleutel] = reeks.geen_gegevens


def _met_gemiddelde(bm: dict, sleutel: str, reeks: _PeerReeks) -> None:
    """Het regiogemiddelde van een reeks in de benchmark: per jaar, met het aantal peers en de lege cellen erachter."""
    bm[sleutel] = reeks.gemiddelde
    _met_aantal_peers(bm, sleutel, reeks.n_per_jaar)
    _met_peerdrempel(bm, sleutel, reeks.n_per_jaar)
    _met_onderdrukt(bm, sleutel, reeks.leeg)
    _met_geen_gegevens(bm, sleutel, reeks)


def _met_peers(bm: dict, sleutel: str, reeks: _PeerReeks) -> None:
    """De peers van een reeks in de benchmark: wie meetelt onder `peers`, wie geen gegevens heeft onder `geen_gegevens`."""
    bm.setdefault("peers", {})[sleutel] = reeks.per_peer
    _met_geen_gegevens(bm, sleutel, reeks)


# ─── Een mbo-instelling over al haar codes (#923) ────────────────────────────
# mbo-studenten-per-instelling kent een instelling met meer codes (Curio: 21CY en 25LX); de instroom- en
# diplomabestanden tellen per code. Elke mbo-telling per instelling loopt daarom over de naam die
# mbo-studenten-per-instelling bij de code geeft, zoals de ingeschrevenen: eigen reeks, peers en rendement.

_INSTELLING = "INSTELLING"


def _mbo_code_naam(df_mbo: pd.DataFrame) -> dict[str, str]:
    """{instellingscode: instellingsnaam} uit mbo-studenten-per-instelling."""
    rijen = df_mbo.drop_duplicates("INSTELLINGSCODE")
    return dict(zip(rijen["INSTELLINGSCODE"].astype(str), rijen["INSTELLINGSNAAM"].astype(str), strict=True))


def _mbo_per_instelling(df: pd.DataFrame, code_naam: dict[str, str]) -> pd.DataFrame:
    """df met de kolom INSTELLING: de naam bij de code. Een code buiten mbo-studenten-per-instelling hoort bij niemand."""
    return df.assign(**{_INSTELLING: df["INSTELLINGSCODE"].astype(str).map(code_naam)})


def _mbo_namen(codes: Iterable[str], code_naam: dict[str, str], eigen: str) -> frozenset[str]:
    """De instellingen bij `codes` op naam. De regiocontext noemt één code per instelling (die van het register); de
    naam brengt de andere codes mee. De eigen instelling valt eruit, ook onder een tweede code."""
    return frozenset(code_naam[c] for c in codes if c in code_naam) - {eigen}


def _mbo_peernamen(ctx: RegioContext, code_naam: dict[str, str], eigen: str) -> frozenset[str]:
    """De peers op naam (_mbo_namen)."""
    return _mbo_namen(ctx.peer_codes, code_naam, eigen)


def _mbo_instroom(df: pd.DataFrame | None, code_naam: dict[str, str]) -> pd.DataFrame:
    """De eerstejaars mbo (INSTROOM MBO = J) uit instromende-mbo-studenten, met hun instelling."""
    if df is None or df.empty:
        df = pd.DataFrame(columns=["INSTELLINGSCODE", "JAAR", "AANTAL", _INSTROOM_MBO])
    return _mbo_per_instelling(df[df[_INSTROOM_MBO] == "J"], code_naam)


def _mbo_eerstejaars(instroom: pd.DataFrame, naam: str) -> tuple[dict[int, int], dict[int, int]]:
    """({jaar: eerstejaars}, {jaar: lege cellen}) van één instelling, over al haar codes."""
    return _reeks(instroom[instroom[_INSTELLING] == naam], "JAAR", "AANTAL")


def _benchmark_kop(ctx: RegioContext, n: int) -> dict:
    """Wie de vergelijkingsgroep is, voor de kop van het dashboard (#926).

    `label` noemt regio, aantal en type van de peers en een eventuele terugval: "Provincie Noord-Brabant, 5 andere
    hogescholen". `populatie` is de groep in een zin, voor ondertitels en legenda: "hogescholen in provincie
    Noord-Brabant". `n` is het aantal peers achter het gemiddelde in het laatste jaar (`n_instellingen`, #903).
    """
    enkel, meer = _SOORTNAAM[ctx.soort]
    landelijk = ctx.regio_type == "nationaal"
    plaats = "Landelijk" if landelijk else f"{ctx.regio_type.capitalize()} {ctx.regio_naam}"
    label = f"{plaats}, {n} andere {enkel if n == 1 else meer}"
    return {
        "label": f"{label} — {ctx.terugval}" if ctx.terugval else label,
        "populatie": f"{meer} in heel Nederland" if landelijk else f"{meer} in {ctx.regio_type} {ctx.regio_naam}",
        "soort": ctx.soort,
        "regio_type": ctx.regio_type,
        "regio_naam": ctx.regio_naam,
        "terugval": ctx.terugval,
    }


# ─── Regiodashboard ──────────────────────────────────────────────────────────


def _build_kaart_figure(ctx: RegioContext, instelling_naam: str) -> str | None:
    """Return Plotly Scattergeo figure JSON for instelling locations in the benchmark regio.

    De punten staan op benaderde stadscoördinaten (_CITY_COORDS), op een ondergrond met provinciegrenzen. Instellingen
    in dezelfde plaats delen één punt met hun aantal (data/kaart_regio.py, #1079). Wie in een plaats buiten die lijst
    zit, valt van de kaart; layout.meta noemt die instellingen (zonder_locatie) en geeft de punten als rijen (data),
    zodat de app ze kan melden en de kaart als tabel kan tonen als ze niet tekent (#906).
    """
    try:
        import plotly.graph_objects as go
        import plotly.io as pio

        adres = get_adres_lookup()
        registry = get_all_instellingen()
        code_to_naam = {inst["instellingscode"]: inst["naam"] for inst in registry if inst.get("instellingscode")}

        def _plaats(code: str) -> str:
            return (adres.get(code, {}).get("plaatsnaam") or "").upper()

        def _coords(code: str) -> tuple[float, float] | None:
            return _CITY_COORDS.get(_plaats(code))

        def _rij(code: str, naam: str, rol: str) -> dict[str, str]:
            return {"Instelling": naam, "Plaats": plaatsnaam(_plaats(code)), "Rol": rol}

        rijen: list[dict[str, str]] = []
        zonder_locatie: list[str] = []
        peers: list[tuple[tuple[float, float], str, str]] = []
        for code in sorted(ctx.peer_codes, key=lambda c: code_to_naam.get(c, c)):
            naam = code_to_naam.get(code, code)
            c = _coords(code)
            if c:
                peers.append((c, plaatsnaam(_plaats(code)), naam))
                rijen.append(_rij(code, naam, "vergelijking"))
            else:
                zonder_locatie.append(naam)

        own = _coords(ctx.self_code)
        if not own:
            zonder_locatie.insert(0, instelling_naam)
        else:
            rijen.insert(0, _rij(ctx.self_code, instelling_naam, "eigen instelling"))

        lat_range, lon_range = kaart_regio.bereik([c for c, _, _ in peers] + ([own] if own else []))

        fig = go.Figure()
        grond = kaart_regio.ondergrond(lat_range, lon_range)
        if grond is not None:
            fig.add_trace(grond)
        if peers:
            fig.add_trace(kaart_regio.vergelijkingsgroep(kaart_regio.groepeer(peers)))
        if own:
            buren = tuple(naam for c, _, naam in peers if c == own)
            fig.add_trace(
                kaart_regio.eigen_instelling(
                    own,
                    instelling_naam,
                    plaatsnaam(_plaats(ctx.self_code)),
                    buren,
                    kaart_regio.labelpositie(own[1], lon_range),
                )
            )

        fig.update_layout(
            meta={"data": rijen, "zonder_locatie": zonder_locatie},
            showlegend=True,
            # Onder de kaart, niet erop: bovenin links viel het label van de eigen instelling onder de legenda (#1079).
            legend={
                "orientation": "h",
                "x": 0,
                "y": 0,
                "yanchor": "top",
                "bgcolor": "rgba(255,255,255,0.9)",
                "bordercolor": "#E2E8F0",
                "borderwidth": 1,
                "font": {"size": 11},
            },
            margin={"t": 10, "b": 56, "l": 10, "r": 10},
            paper_bgcolor="rgba(0,0,0,0)",
            height=340,
            geo={
                "scope": "europe",
                "resolution": 50,
                "showcountries": True,
                "countrycolor": "#CBD5E1",
                "showcoastlines": False,
                "showland": True,
                "landcolor": "#F8FAFC",
                "showocean": True,
                "oceancolor": "#EFF6FF",
                "showlakes": False,
                "lataxis": {"range": lat_range},
                "lonaxis": {"range": lon_range},
                "bgcolor": "rgba(0,0,0,0)",
            },
        )
        return pio.to_json(fig)
    except Exception as e:
        _niet_beschikbaar(e, "kaart-figure: kon Plotly-kaart niet bouwen", onderdeel=_ONDERDEEL_KAART)
        return None


def _duo_bestand(dataset_id: str, resource: int) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Eén DUO-bestand met -1 gemaskeerd, zoals de chat-tools hem zien (#228): (data, onderdrukte cellen, melding).

    Elke DUO-lading van de dashboards loopt hierlangs: anders tellen onderdrukte
    cellen als -1 mee (BBO de Schalm: -1 studenten; Grafisch Lyceum 2377 i.p.v. 2379).
    De melding is het bestand met zijn versie van riodata voor het bronblok (#904, #717); wie het bestand gebruikt,
    meldt haar (`brongebruik.meld`).
    """
    df = duo.load(dataset_id, resource)
    versie = df.attrs.get("bron") or {}
    melding = {
        "bron": "DUO",
        "dataset": dataset_id,
        "resource": resource,
        "resource_id": versie.get("resource_id"),
        "last_modified": versie.get("last_modified"),
        "opgehaald_op": actualiteit.nu().isoformat(),
    }
    gemaskeerd, cellen = mask_sentinels(df)
    return gemaskeerd, cellen, melding


def _duo_load(dataset_id: str, resource: int) -> pd.DataFrame:
    """Een DUO-bestand met -1 gemaskeerd, gemeld voor het bronblok (`_duo_bestand`)."""
    df, _, melding = _duo_bestand(dataset_id, resource)
    brongebruik.meld(melding)
    return df


@actualiteit.Lading
def _load_mbo_studenten() -> pd.DataFrame:
    return _duo_load("mbo-studenten-per-instelling", 0)


@actualiteit.Lading
def _load_mbo_gediplomeerden() -> pd.DataFrame:
    return _duo_load("gediplomeerde-mbo-studenten", 0)


# De resources van instromende-mbo-studenten met JAAR + INSTELLINGSCODE + INSTROOM MBO (J/N) + AANTAL: per jaar het
# bestand "met soorten instroom" (2021 tot en met 2025). Het andere bestand van elk jaar (0, 2, …) is per hoofdgroep,
# zonder JAAR. Vast, net als de fixtures (scripts/duo_testfixtures.py): ze opvragen kost een live CKAN-aanroep per
# lading, en de pytest-job draait zonder netwerk. Publiceert DUO een jaar, dan wordt de ping duo-instroom-mbo van
# scripts/bronping.py rood (instromende_mbo_afwijkingen) tot het jaar hier en in de fixtures staat (#924).
_INSTROMENDE_MBO = "instromende-mbo-studenten"
_INSTROMENDE_MBO_HISTORISCH = (1, 3, 5, 7, 9)
_INSTROMENDE_MBO_SOORT = "met-soorten-instroom"  # in de resourcenaam bij CKAN
# Het bestand per hoofdgroep van het laatste jaar (TOTAAL MBO per HOOFDGROEP NAAM), met dat jaar. Het bestand heeft geen
# JAAR-kolom: het jaar staat alleen vooraan in de resourcenaam ("2025 nieuw-instromende-…-hoofdgroep-…"). Vast om
# dezelfde reden als de lijst hierboven, en dezelfde ping wordt rood zodra CKAN een nieuwer hoofdgroep-bestand heeft.
# Tot #934 laadden de dashboards hier bestand 0, dat van 2021, als "laatste jaar".
_INSTROMENDE_MBO_HOOFDGROEP = 8
_INSTROMENDE_MBO_HOOFDGROEP_JAAR = 2025
_INSTROMENDE_MBO_HOOFDGROEP_SOORT = "-hoofdgroep-"  # in de resourcenaam bij CKAN


def instromende_mbo_afwijkingen() -> list[str]:
    """Waar de CKAN-lijst van instromende-mbo-studenten afwijkt van de vaste bestanden van de dashboards (live).

    Een bestand met soorten instroom dat de dashboards niet laden (DUO publiceerde een jaar), of een index in
    _INSTROMENDE_MBO_HISTORISCH die geen zo'n bestand meer is (DUO verschoof de volgorde) (#924). En een nieuwste
    hoofdgroep-bestand dat niet _INSTROMENDE_MBO_HOOFDGROEP van _INSTROMENDE_MBO_HOOFDGROEP_JAAR is (#934). Leeg als
    ze overeenkomen.
    """
    namen = [r.get("naam", "") for r in duo.resources(_INSTROMENDE_MBO)]
    return _soorten_afwijkingen(namen) + _hoofdgroep_afwijkingen(namen)


def _soorten_afwijkingen(namen: list[str]) -> list[str]:
    soorten = {i for i, naam in enumerate(namen) if _INSTROMENDE_MBO_SOORT in naam}
    nieuw = [
        f"bestand {i} ({namen[i]}) staat niet in _INSTROMENDE_MBO_HISTORISCH (data/dashboard.py)"
        for i in sorted(soorten - set(_INSTROMENDE_MBO_HISTORISCH))
    ]
    weg = [
        f"bestand {i} uit _INSTROMENDE_MBO_HISTORISCH is bij CKAN geen bestand met soorten instroom"
        for i in _INSTROMENDE_MBO_HISTORISCH
        if i not in soorten
    ]
    return nieuw + weg


def _hoofdgroep_afwijkingen(namen: list[str]) -> list[str]:
    """Het nieuwste hoofdgroep-bestand bij CKAN, naar het jaar vooraan in de naam, tegen het bestand dat we laden."""
    jaren = {i: int(naam[:4]) for i, naam in enumerate(namen) if _INSTROMENDE_MBO_HOOFDGROEP_SOORT in naam}
    vast = (_INSTROMENDE_MBO_HOOFDGROEP, _INSTROMENDE_MBO_HOOFDGROEP_JAAR)
    if not jaren:
        return ["CKAN heeft geen hoofdgroep-bestand meer (_INSTROMENDE_MBO_HOOFDGROEP, data/dashboard.py)"]
    nieuwste = max(jaren, key=lambda i: (jaren[i], i))
    if (nieuwste, jaren[nieuwste]) == vast:
        return []
    return [
        f"het nieuwste hoofdgroep-bestand bij CKAN is bestand {nieuwste} ({jaren[nieuwste]}), niet bestand {vast[0]} "
        f"({vast[1]}) uit _INSTROMENDE_MBO_HOOFDGROEP (data/dashboard.py)"
    ]


@actualiteit.Lading
def _load_instromende_mbo_historisch() -> pd.DataFrame:
    """Alle jaren samen, of een fout: een ontbrekende resource gaf eerder stil minder jaren, en dat bleef in de
    cache tot de pod herstartte (#901)."""
    return pd.concat([_duo_load(_INSTROMENDE_MBO, i) for i in _INSTROMENDE_MBO_HISTORISCH], ignore_index=True)


@actualiteit.Lading
def _load_instromende_mbo_hoofdgroep() -> pd.DataFrame:
    """INSTELLINGSNAAM + HOOFDGROEP NAAM + TOTAAL MBO in _INSTROMENDE_MBO_HOOFDGROEP_JAAR (#934)."""
    return _duo_load(_INSTROMENDE_MBO, _INSTROMENDE_MBO_HOOFDGROEP)


def _mbo_leerwegen(rij: pd.Series) -> dict[str, int]:
    """De ingeschrevenen van één jaar per leerweg, Extraneus inbegrepen: samen het totaal ingeschrevenen (#899)."""
    return {naam: int(rij[kolom]) for naam, kolom in _MBO_LEERWEGEN.items() if pd.notna(rij[kolom])}


def _mbo_sectoren(rij: pd.Series) -> dict[str, int]:
    """De leerwegen van het laatste jaar als verdeling, aflopend, zonder lege leerweg. Eén regel voor regio- en
    instellingsdashboard: eerder liet het regiodashboard Extraneus weg en telde het totaal hem wel mee (#899)."""
    return {k: v for k, v in sorted(_mbo_leerwegen(rij).items(), key=lambda x: -x[1]) if v > 0}


def _mbo_ingeschrevenen_per_hoofdgroep(instelling: str) -> tuple[dict[str, int], dict[str, int]]:
    """({hoofdgroep: ingeschrevenen}, {hoofdgroep: lege cellen}) in _INSTROMENDE_MBO_HOOFDGROEP_JAAR, het laatste jaar
    van instromende-mbo-studenten.

    TOTAAL MBO telt wie in het mbo ingeschreven staat, nieuw of niet: geen eerstejaars en geen gediplomeerden
    (domeinregel mbo-instroom-totaal-mbo, #899). Het is een ander DUO-bestand dan mbo-studenten-per-instelling: de
    som per hoofdgroep wijkt af van het totaal ingeschrevenen daaruit.
    """
    try:
        df = _load_instromende_mbo_hoofdgroep()
        rows = df[df["INSTELLINGSNAAM"].str.lower() == instelling.lower()]
        if rows.empty:
            return {}, {}
        counts = _som(rows, _HOOFDGROEP, _MBO_INGESCHREVEN_KOLOM).dropna().sort_values(ascending=False)
        som = {str(k): int(v) for k, v in counts.items() if v > 0}
        return som, _alleen_leeg(_leeg(rows, _HOOFDGROEP, _MBO_INGESCHREVEN_KOLOM))
    except Exception as e:
        _niet_beschikbaar(e, "mbo-hoofdgroepen: niet beschikbaar", onderdeel=_ONDERDEEL_HOOFDGROEPEN)
        return {}, {}


def _mbo_dipl_lang(df_dipl: pd.DataFrame) -> pd.DataFrame:
    """Het brede bestand gediplomeerde-mbo-studenten (DIPMAN2021, DIPVROUW2021, …) als rijen met JAAR en AANTAL."""
    dip_cols = [c for c in df_dipl.columns if c.startswith("DIP")]
    sleutels = [c for c in df_dipl.columns if c not in dip_cols]
    lang = df_dipl.melt(id_vars=sleutels, value_vars=dip_cols, var_name="_KOLOM", value_name="AANTAL")
    lang["JAAR"] = lang["_KOLOM"].str[-4:].astype(int)
    return lang.drop(columns="_KOLOM")


def _gemiddeld_per_sector(
    df: pd.DataFrame, jaar_col: str, sector_col: str, waarde_col: str
) -> tuple[dict[str, int], list[int], dict[str, int]]:
    """Gediplomeerden per sector, gemiddeld over de laatste _SECTOR_GEMIDDELD_JAREN jaren; sectoren zonder weg.

    De noemer is het aantal jaren in `jaren`: een jaar zonder rijen voor een sector telt als 0 (#1073). Eerder deelde
    het gemiddelde alleen door de jaren waarin de sector rijen had, zodat een sector die er twee van de drie jaar was
    (HU, TAAL_EN_CULTUUR: 52 en 76) op 64 per jaar kwam in plaats van 43. Met de jaren waarover gemiddeld is: de
    arbeidsmarktmatch noemt ze bij de score (#900). Als derde de lege (onderdrukte) cellen per sector in die jaren,
    alleen sectoren met minstens één (#1342): de som telt zo'n cel niet mee, dus het gemiddelde is daar een ondergrens."""
    jaren = sorted(df[jaar_col].dropna().unique())[-_SECTOR_GEMIDDELD_JAREN:]
    recent = df[df[jaar_col].isin(jaren)]
    per_jaar = recent.groupby([sector_col, jaar_col])[waarde_col].sum().unstack(jaar_col)
    gem = per_jaar.reindex(columns=jaren).fillna(0).mean(axis=1)
    per_sector = {str(k): int(round(v)) for k, v in gem.items() if v > 0}  # noqa: RUF046 — round(numpy.float64)
    leeg = {str(k): n for k, n in _alleen_leeg(_leeg(recent, sector_col, waarde_col)).items()}
    return per_sector, [int(j) for j in jaren], leeg


@actualiteit.Lading
def _load_ho_dataset(dataset_id: str) -> pd.DataFrame:
    """hbo en wo van één ho-dataset samen, per instelling en jaar uit het bestand dat de chat ook kiest (#1238).

    Per sector laadt dit elk bestand van de groep (geslacht, opleidingsvorm, niveau opleiding) en neemt per instelling
    en jaar de rijen van het bestand met de minste onderdrukte cellen, dan het hoogste totaal, dan het eerste van de
    groep (`duo_bestandskeuze.kies_rijen`, dezelfde functie als `get_maat`). Tot #1238 waren het de twee
    geslacht-bestanden (resource 0 en 1), met de meeste -1: chat en dashboard gaven voor dezelfde instelling en
    hetzelfde jaar een ander getal. De kolommen die alleen één bestand heeft (GESLACHT, OPLEIDINGSVORM, de opleiding)
    zijn leeg in de rijen van een ander bestand: de verdeling naar geslacht komt uit `_load_ho_geslacht`. Het bronblok
    noemt de bestanden die minstens één instelling en jaar leverden. Per dataset een eigen lading: een dashboard dat
    alleen de ingeschrevenen gebruikt, laadt en noemt in zijn bronblok de andere twee niet (#904)."""
    periodekolom, waardekolom = duo_bestandskeuze.TELKOLOMMEN[dataset_id]
    delen = []
    for sector in duo_bestandskeuze.HO_SECTOREN:
        geladen = [
            (index, *_duo_bestand(dataset_id, index)) for index in duo_bestandskeuze.kandidaten(dataset_id, sector)
        ]
        keuze = duo_bestandskeuze.kies_rijen(
            [(i, df, cellen) for i, df, cellen, _ in geladen], periodekolom, waardekolom
        )
        gebruikt = set(keuze.gebruikt())
        brongebruik.meld(*(melding for i, _, _, melding in geladen if i in gebruikt))
        delen.append(keuze.rijen.assign(**{_BESTAND: _bestandkolom(keuze, periodekolom)}))
    return pd.concat(delen, ignore_index=True)


_BESTAND = "DUO_BESTAND"  # de index van het bestand waaruit een rij komt (#1238)
# Per reeks van het ho-dashboard de dataset en de jaarkolom.
_HO_REEKSEN = {
    "ingeschrevenen": ("p01hoinges", "STUDIEJAAR"),
    "eerstejaars": ("p02ho1ejrs", "STUDIEJAAR"),
    "gediplomeerden": ("p04hogdipl", "DIPLOMAJAAR"),
}


def _bestandkolom(keuze: duo_bestandskeuze.Keuze, periodekolom: str) -> list[int]:
    rijen = keuze.rijen
    if rijen.empty:
        return []
    codes = rijen[duo_bestandskeuze.INSTELLINGSKOLOM].astype(str)
    return [keuze.bestand[(code, int(jaar))] for code, jaar in zip(codes, rijen[periodekolom], strict=True)]


def _ho_bestandskeuze(reeksen: dict[str, pd.DataFrame]) -> dict[str, dict[int, str]]:
    """Per reeks en jaar het DUO-bestand waaruit het getal van de instelling komt (#1238), zoals de chat het noemt."""
    uit: dict[str, dict[int, str]] = {}
    for sleutel, df in reeksen.items():
        dataset, jaarkolom = _HO_REEKSEN[sleutel]
        if df.empty or _BESTAND not in df.columns:
            continue
        per_jaar: dict[int, set[int]] = {}
        for jaar, index in zip(df[jaarkolom].astype(int), df[_BESTAND].astype(int), strict=True):
            per_jaar.setdefault(jaar, set()).add(index)
        uit[sleutel] = {
            jaar: " + ".join(duo_bestandskeuze.titel(dataset, i) for i in sorted(indexen))
            for jaar, indexen in sorted(per_jaar.items())
        }
    return uit


@actualiteit.Lading
def _load_ho_geslacht() -> pd.DataFrame:
    """De ingeschrevenen naar geslacht: alleen de geslacht-bestanden van p01hoinges (hbo en wo) hebben GESLACHT.

    Die verdeling komt uit een ander bestand dan het totaal (`_load_ho_dataset`), dus haar som kan een paar studenten
    van het totaal afwijken: elk bestand onderdrukt andere cellen (#1238)."""
    bestanden = duo_bestandskeuze.geslachtbestanden("p01hoinges")
    return pd.concat([_duo_load("p01hoinges", index) for index in bestanden], ignore_index=True)


def _load_ho_ingeschrevenen() -> pd.DataFrame:
    return _load_ho_dataset("p01hoinges")


def _load_ho_gediplomeerden() -> pd.DataFrame:
    return _load_ho_dataset("p04hogdipl")


def _load_ho_full() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    return _load_ho_ingeschrevenen(), _load_ho_dataset("p02ho1ejrs"), _load_ho_gediplomeerden()


def _mode_str(series: pd.Series) -> str | None:
    vals = series.dropna()
    if vals.empty:
        return None
    return str(vals.mode().iloc[0])


def _provincie(ctx: RegioContext | None, self_code: str, in_bestand: pd.Series) -> tuple[str | None, str | None]:
    """De provincie van de instelling en waar ze vandaan komt (#904): (provincie, herkomst).

    - "adres": het adres van de hoofdvestiging in het DUO-adressenbestand (adressen_ho, adressen_mbo), via de
      regiocontext of de instellingscode. Vestigingen elders tellen niet mee (#744).
    - "inschrijvingen": zonder adres de provincie die in het DUO-bestand het vaakst bij de instelling staat; die kan per
      lading anders uitvallen, dus het dashboard zegt het erbij.
    - None: geen van beide; het dashboard toont dan geen provincie.
    """
    adres = ctx.provincie if ctx else get_adres_lookup().get(self_code, {}).get("provincie")
    if adres:
        return adres, "adres"
    if uit_bestand := _mode_str(in_bestand):
        return uit_bestand, "inschrijvingen"
    return None, None


def _vacatures_stand(provincie: str) -> vacatures_cbs.Provinciestand | None:
    """De CBS-vacatures (83599NED) in de provincie; None als CBS niet laadde (het gat staat in `niet_beschikbaar`) of de
    provincie niet kent."""
    try:
        return vacatures_cbs.stand(provincie)
    except Exception as e:
        _niet_beschikbaar(e, "cbs: vacatures voor %s niet beschikbaar", provincie, onderdeel=_ONDERDEEL_VACATURES)
        return None


def _vacatureaanbod(provincie: str) -> dict:
    """Het vacatureaanbod in de provincie (#1225): per SBI-sectie de openstaande vacatures in het laatste kwartaal van
    CBS 83599NED, aflopend, met de periode en of CBS haar voorlopig noemt.

    - `totaal`: alle economische activiteiten (A-U); None als CBS er geen cijfer heeft, nooit 0.
    - `bedrijfstakken`: "C Industrie" → aantal; een sectie zonder cijfer staat in `geen_gegevens`, niet als 0.
    - `peildatum_ouderdom_maanden` en `verouderd`: hoe oud het kwartaal is (de laatste dag ervan), met dezelfde grens als
      tot #1225 de UWV-stand (`arbeidsmarkt.ouderdom`); een kwartaalcijfer is jong, maar een tabel die CBS niet meer
      bijwerkt, krijgt zo dezelfde waarschuwing.
    """
    stand = _vacatures_stand(provincie)
    if not stand:
        return {}
    met_cijfer = sorted(
        (s for s in stand.secties if s.laatste.vacatures is not None), key=lambda s: -(s.laatste.vacatures or 0)
    )
    return {
        "bron": "CBS",
        "dataset": vacatures_cbs.DATASET,
        "provincie": stand.provincie,
        "periode": stand.laatste.titel,
        "voorlopig": stand.laatste.voorlopig,
        "totaal": stand.totaal.laatste.vacatures,
        "bedrijfstakken": {s.label: s.laatste.vacatures for s in met_cijfer},
        "geen_gegevens": [s.label for s in stand.secties if s.laatste.vacatures is None],
        **arbeidsmarkt.ouderdom(vacatures_cbs.kwartaal_einde(stand.laatste.code)),
    }


# Zonder eigen cache: de ROA-tabel zelf staat in arbeidsmarkt._roa (met TTL), dit filtert er alleen uit. Met
# functools.cache bleef de `{}` na één storing voorgoed staan (#901).
def _roa_prognose(onderwijs_type: str) -> dict:
    """ROA arbeidsmarktprognoses tot 2030 per opleidingsniveau, landelijk: per onderwerp de typering ("matig") of, als
    ROA geen typering geeft, het aantal. De baanopeningen en de instroom van schoolverlaters zijn aantallen; tot #951
    las het dashboard alleen typeringen en stonden die twee overal als "—"."""
    try:
        waarden = arbeidsmarkt.roa_prognose(arbeidsmarkt.ROA_NIVEAUS[onderwijs_type])
    except Exception as e:
        _niet_beschikbaar(e, "roa: prognose %s niet beschikbaar", onderwijs_type, onderdeel=_ONDERDEEL_ROA_PROGNOSE)
        return {}
    uit = {
        n: {
            o: w["typering"] if "typering" in w else w["aantal"]
            for o, w in ow.items()
            if "typering" in w or "aantal" in w
        }
        for n, ow in waarden.items()
    }
    return {n: ow for n, ow in uit.items() if ow}


def _roa_schoolverlaters(onderwijs_type: str) -> dict:
    """ROA-schoolverlatersinformatie (het SIS-jaar van het geladen bestand) per opleidingsniveau, in hele procenten,
    landelijk. Een bestand zonder SIS-thema is een fout (RoaThemaOnbekend) en staat in niet_beschikbaar (#1091)."""
    try:
        waarden = arbeidsmarkt.roa_schoolverlaters(arbeidsmarkt.ROA_NIVEAUS[onderwijs_type])
    except Exception as e:
        _niet_beschikbaar(
            e, "roa: schoolverlaters %s niet beschikbaar", onderwijs_type, onderdeel=_ONDERDEEL_ROA_SCHOOLVERLATERS
        )
        return {}
    uit = {n: {o: round(w["perc"]) for o, w in ow.items() if "perc" in w} for n, ow in waarden.items()}
    return {n: ow for n, ow in uit.items() if ow}


def _geslacht(df: pd.DataFrame) -> dict[str, int]:
    """Ingeschrevenen per geslacht: altijd VROUW en MAN, en elke andere waarde die het bestand heeft (ONBEKEND)."""
    per = df.groupby("GESLACHT")["AANTAL_INGESCHREVENEN"].sum()
    return {g: int(per.get(g, 0)) for g in dict.fromkeys(["VROUW", "MAN", *map(str, per.index)])}


def _ho_kern(hu_inges: pd.DataFrame, hu_ej: pd.DataFrame, hu_dipl: pd.DataFrame) -> dict:
    """De reeksen van één ho-instelling op het regiodashboard (#899, #902), ook voor de vergelijkingsgroep (#1267).

    Zonder geslacht: dat staat alleen in het geslacht-bestand, niet in de rijen van de bestandskeuze (#1238); het
    regiodashboard voegt het zelf toe."""
    result: dict = {}
    result["ingeschrevenen"], leeg = _reeks(hu_inges, "STUDIEJAAR", "AANTAL_INGESCHREVENEN")
    _met_onderdrukt(result, "ingeschrevenen", leeg)
    laatste_jaar = max(result["ingeschrevenen"], default=int(hu_inges["STUDIEJAAR"].max()))
    result["laatste_jaar"] = laatste_jaar
    laatste = hu_inges[hu_inges["STUDIEJAAR"] == laatste_jaar]
    sectoren = _som(laatste, "ONDERDEEL", "AANTAL_INGESCHREVENEN").dropna().sort_values(ascending=False)
    result["sectoren"] = {str(k): int(v) for k, v in sectoren.items()}
    _met_onderdrukt(result, "sectoren", _alleen_leeg(_leeg(laatste, "ONDERDEEL", "AANTAL_INGESCHREVENEN")))
    for sleutel, df, jaar_col, kolom in (
        ("eerstejaars", hu_ej, "STUDIEJAAR", "AANTAL_EERSTEJAARS_INGESCHREVENEN"),
        ("gediplomeerden", hu_dipl, "DIPLOMAJAAR", "AANTAL_GEDIPLOMEERDEN"),
    ):
        reeks, leeg = _reeks(df, jaar_col, kolom)
        if reeks:
            result[sleutel] = reeks
            _met_onderdrukt(result, sleutel, leeg)
    return result


def _regiototaal(eigen: dict[int, int], anderen: dict[int, int]) -> dict[int, int]:
    """{jaar: ingeschrevenen van de eigen instelling plus die van de andere instellingen in de trede}: het totaal van de
    regio, met de eigen instelling erin (#951). Het is de noemer van het marktaandeel e / (e + t); alleen jaren met
    beide. Tot #951 stond hier het totaal van de peers alleen, onder "Regio totaal"."""
    return {jaar: eigen[jaar] + anderen[jaar] for jaar in sorted(eigen) if jaar in anderen}


def _totaalcodes(ctx: RegioContext) -> frozenset:
    """De andere instellingen in het regiototaal: elke instelling van het type in de trede, ook onder de omvangsdrempel
    en zonder gegevens (#1339); de drempel geldt alleen voor de vergelijking. Zonder trede (de eigen groep van de chat)
    de peers; zo ook een context zonder het veld (een SimpleNamespace in de tests van de peerreeks)."""
    regio_codes = getattr(ctx, "regio_codes", None)
    return ctx.peer_codes if regio_codes is None else regio_codes


def _anderen_in_totaal(
    df: pd.DataFrame, code_col: str, codes: Iterable, jaar_col: str, kolommen: Kolommen
) -> tuple[dict[int, int], dict[int, int], dict[int, int]]:
    """({jaar: som}, {jaar: instellingen met een waarde}, {jaar: lege cellen}) over de instellingen in `codes` (waarden
    van code_col). Anders dan _peer_reeks valt een instelling zonder gegevens er niet uit: een 0 is een waarde, en
    haar lege cellen maken het totaal een ondergrens, zoals in de ranking van het Landelijk dashboard."""
    subset = df[df[code_col].isin(frozenset(codes))]
    if subset.empty:
        return {}, {}, {}
    per_inst = _som(subset, [code_col, jaar_col], kolommen).dropna()
    totaal, leeg = _reeks(subset, jaar_col, kolommen)
    return totaal, _ints(per_inst.groupby(level=jaar_col).count()), leeg


def _met_regiototaal(
    bm: dict,
    eigen: dict[int, int],
    eigen_leeg: dict[int, int],
    anderen: tuple[dict[int, int], dict[int, int], dict[int, int]],
) -> None:
    """Het regiototaal in de benchmark (#951, #1339): `totaal_regio` (eigen plus elke andere instelling van de trede),
    `n_totaal_regio` (hoeveel andere er in dat jaar een waarde hebben) en onder `onderdrukt.totaal_regio` de lege
    cellen van elke instelling in het totaal, de eigen inbegrepen. Alle drie over dezelfde jaren."""
    som, n, leeg = anderen
    bm["totaal_regio"] = _regiototaal(eigen, som)
    bm["n_totaal_regio"] = {jaar: n.get(jaar, 0) for jaar in bm["totaal_regio"]}
    lege = {jaar: eigen_leeg.get(jaar, 0) + leeg.get(jaar, 0) for jaar in bm["totaal_regio"]}
    _met_onderdrukt(bm, "totaal_regio", {jaar: v for jaar, v in lege.items() if v})


def _eigen_leeg(result: dict) -> dict[int, int]:
    """De lege cellen van de eigen ingeschrevenen per jaar, voor het regiototaal."""
    return result.get("onderdrukt", {}).get("ingeschrevenen", {})


def _ho_regio_benchmark(
    ctx, df_inges, df_ej, df_dipl, code_col, inst_col, eigen_ingeschrevenen, eigen_leeg: dict | None = None
) -> dict:
    """De regiovergelijking van een ho-instelling: het gemiddelde en de peers na de omvangsdrempel, het regiototaal
    over elke instelling van het type in de trede (#1339). `eigen_leeg`: de lege cellen van de eigen ingeschrevenen."""
    reeksen = {
        "ingeschrevenen": (df_inges, "STUDIEJAAR", "AANTAL_INGESCHREVENEN"),
        "eerstejaars": (df_ej, "STUDIEJAAR", "AANTAL_EERSTEJAARS_INGESCHREVENEN"),
        "gediplomeerden": (df_dipl, "DIPLOMAJAAR", "AANTAL_GEDIPLOMEERDEN"),
    }
    bm: dict = {"peers": {}}
    for sleutel, (df, jaar_col, kolom) in reeksen.items():
        reeks = _peer_reeks(df, code_col, inst_col, ctx.peer_codes, jaar_col, kolom)
        _met_gemiddelde(bm, sleutel, reeks)
        if sleutel != "eerstejaars":
            _met_peers(bm, sleutel, reeks)
    anderen = _anderen_in_totaal(df_inges, code_col, _totaalcodes(ctx), "STUDIEJAAR", "AANTAL_INGESCHREVENEN")
    _met_regiototaal(bm, eigen_ingeschrevenen, eigen_leeg or {}, anderen)
    return _benchmark_kop(ctx, bm["n_instellingen"]) | bm


def _load_dashboard_regio_ho(instelling: str) -> dict | None:
    try:
        df_inges, df_ej, df_dipl = _load_ho_full()
        df_geslacht = _load_ho_geslacht()
    except Exception as e:
        _hoofdbron_niet_beschikbaar(e, "regio-ho: data laden mislukt", instelling)
        return None

    inst_col = "INSTELLINGSNAAM_ACTUEEL"
    code_col = "INSTELLINGSCODE_ACTUEEL"

    hu_inges = df_inges[df_inges[inst_col].str.lower() == instelling.lower()]
    if hu_inges.empty:
        return None

    ctx = _build_regio_context(instelling, "ho")
    _self_code_ho = str(hu_inges[code_col].iloc[0])
    provincie, herkomst = _provincie(ctx, _self_code_ho, hu_inges["PROVINCIENAAM"])
    _self_amr = get_adres_lookup().get(_self_code_ho, {}).get("arbeidsmarktregio")

    result: dict = {"type": "ho"}
    result["provincie"] = provincie or "Onbekend"
    result["provincie_herkomst"] = herkomst
    result["arbeidsmarktregio"] = _self_amr

    hu_ej = df_ej[df_ej[inst_col].str.lower() == instelling.lower()]
    hu_dipl = df_dipl[df_dipl[inst_col].str.lower() == instelling.lower()]
    hu_geslacht = df_geslacht[df_geslacht[inst_col].str.lower() == instelling.lower()]
    result.update(_ho_kern(hu_inges, hu_ej, hu_dipl))
    result["bestandskeuze"] = _ho_bestandskeuze(
        {"ingeschrevenen": hu_inges, "eerstejaars": hu_ej, "gediplomeerden": hu_dipl}
    )
    laatste_geslacht = hu_geslacht[hu_geslacht["STUDIEJAAR"] == result["laatste_jaar"]]

    # De verdeling naar geslacht staat alleen in het geslacht-bestand; het totaal komt uit de bestandskeuze (#1238).
    result["geslacht"] = _geslacht(laatste_geslacht)
    result["geslacht_trend"] = {int(jaar): _geslacht(grp) for jaar, grp in hu_geslacht.groupby("STUDIEJAAR")}
    result["geslacht_per_sector"] = {
        str(onderdeel): _geslacht(grp) for onderdeel, grp in laatste_geslacht.groupby("ONDERDEEL")
    }
    # Sector trend: per onderdeel per studiejaar (stacked area frontend). Een jaar zonder waarde blijft een gat.
    result["sectoren_trend"], leeg = _genest(hu_inges, "ONDERDEEL", "STUDIEJAAR", "AANTAL_INGESCHREVENEN")
    _met_onderdrukt(result, "sectoren_trend", leeg)

    if ctx:
        result["benchmark"] = _ho_regio_benchmark(
            ctx, df_inges, df_ej, df_dipl, code_col, inst_col, result["ingeschrevenen"], _eigen_leeg(result)
        )
        result["kaart_figure_json"] = _build_kaart_figure(ctx, instelling)

    result["arbeidsmarkt_roa"] = _roa_schoolverlaters("ho")
    result["arbeidsmarkt_prognose"] = _roa_prognose("ho")
    result["vacatureaanbod"] = _vacatureaanbod(provincie) if provincie else {}
    return result


def _mbo_regio_benchmark(
    ctx, df_mbo, instroom, df_dipl_mbo, code_naam, eigen, eigen_ingeschrevenen, eigen_leeg: dict | None = None
) -> dict:
    """De regiovergelijking van een mbo-instelling: elke peer op naam, over al zijn codes (#923). De gediplomeerden
    krijgen een gemiddelde zoals bij het ho: tot #951 beloofde "Gediplomeerden per jaar" een vergelijking die er bij
    het mbo niet was. Het regiototaal telt elke mbo-instelling van de trede, ook over al haar codes (#1339)."""
    peers = _mbo_peernamen(ctx, code_naam, eigen)

    def reeks(df: pd.DataFrame, kolommen: Kolommen) -> _PeerReeks:
        return _peer_reeks(df, _INSTELLING, _INSTELLING, peers, "JAAR", kolommen)

    bm: dict = {"peers": {}}
    per_instelling = _mbo_per_instelling(df_mbo, code_naam)
    ingeschrevenen = reeks(per_instelling, _MBO_LEERWEG_COLS)
    eerstejaars = reeks(instroom, "AANTAL")
    for sleutel, r in (("ingeschrevenen", ingeschrevenen), ("eerstejaars", eerstejaars)):
        _met_gemiddelde(bm, sleutel, r)
        _met_peers(bm, sleutel, r)
    anderen = _mbo_namen(_totaalcodes(ctx), code_naam, eigen)
    totaal = _anderen_in_totaal(per_instelling, _INSTELLING, anderen, "JAAR", _MBO_LEERWEG_COLS)
    _met_regiototaal(bm, eigen_ingeschrevenen, eigen_leeg or {}, totaal)
    if df_dipl_mbo is not None:
        gediplomeerden = reeks(_mbo_per_instelling(_mbo_dipl_lang(df_dipl_mbo), code_naam), "AANTAL")
        _met_gemiddelde(bm, "gediplomeerden", gediplomeerden)
        _met_peers(bm, "gediplomeerden", gediplomeerden)
    return _benchmark_kop(ctx, bm["n_instellingen"]) | bm


_Reeks = tuple[dict[int, int], dict[int, int]]


def _mbo_load_gediplomeerden(inst_col: str, instelling: str) -> tuple[pd.DataFrame | None, _Reeks]:
    try:
        df = _load_mbo_gediplomeerden()
        return df, _mbo_dipl_reeks(df, inst_col, instelling)
    except Exception as e:
        _niet_beschikbaar(e, "regio-mbo: gediplomeerden niet beschikbaar", onderdeel=_ONDERDEEL_GEDIPLOMEERDEN)
        return None, ({}, {})


def _mbo_load_eerstejaars(code_naam: dict[str, str], eigen: str) -> tuple[pd.DataFrame, _Reeks]:
    """(de eerstejaars van alle instellingen, de reeks van de eigen instelling); leeg als de bron niet laadde."""
    try:
        instroom = _mbo_instroom(_load_instromende_mbo_historisch(), code_naam)
    except Exception as e:
        _niet_beschikbaar(e, "regio-mbo: eerstejaars niet beschikbaar", onderdeel=_ONDERDEEL_EERSTEJAARS)
        instroom = _mbo_instroom(None, code_naam)
    return instroom, _mbo_eerstejaars(instroom, eigen)


def _mbo_kern(rows: pd.DataFrame) -> dict:
    """De ingeschrevenen van één mbo-instelling per jaar en per leerweg, op het regiodashboard (#899, #902)."""
    result: dict = {}
    result["ingeschrevenen"], leeg = _reeks(rows, "JAAR", _MBO_LEERWEG_COLS)
    _met_onderdrukt(result, "ingeschrevenen", leeg)
    per_jaar = rows.groupby("JAAR")[_MBO_LEERWEG_COLS].sum(min_count=1).sort_index()
    laatste_jaar = max(result["ingeschrevenen"], default=int(per_jaar.index.max()))
    result["laatste_jaar"] = laatste_jaar
    result["leerwegen"] = {int(jaar): _mbo_leerwegen(row) for jaar, row in per_jaar.iterrows()}
    result["sectoren"] = _mbo_sectoren(per_jaar.loc[laatste_jaar])
    return result


def _load_dashboard_regio_mbo(instelling: str) -> dict | None:
    try:
        df_mbo = _load_mbo_studenten()
    except Exception as e:
        _hoofdbron_niet_beschikbaar(e, "regio-mbo: data laden mislukt", instelling)
        return None

    inst_col = "INSTELLINGSNAAM"
    code_col = "INSTELLINGSCODE"
    rows = df_mbo[df_mbo[inst_col].str.lower() == instelling.lower()]
    if rows.empty:
        return None

    ctx = _build_regio_context(instelling, "mbo")
    self_code = str(rows[code_col].iloc[0])
    provincie, herkomst = _provincie(ctx, self_code, rows["PROVINCIE INSTELLING"])
    self_amr = get_adres_lookup().get(self_code, {}).get("arbeidsmarktregio")

    result: dict = {
        "type": "mbo",
        "provincie": provincie or "Onbekend",
        "provincie_herkomst": herkomst,
        "arbeidsmarktregio": self_amr,
    }

    result.update(_mbo_kern(rows))

    per_hoofdgroep, leeg = _mbo_ingeschrevenen_per_hoofdgroep(instelling)
    if per_hoofdgroep:
        result["ingeschrevenen_per_hoofdgroep"] = per_hoofdgroep
        result["ingeschrevenen_per_hoofdgroep_jaar"] = _INSTROMENDE_MBO_HOOFDGROEP_JAAR  # niet in het bestand (#934)
        _met_onderdrukt(result, "ingeschrevenen_per_hoofdgroep", leeg)

    df_dipl_mbo, (dipl, leeg_dipl) = _mbo_load_gediplomeerden(inst_col, instelling)
    if dipl:
        result["gediplomeerden"] = dipl
        _met_onderdrukt(result, "gediplomeerden", leeg_dipl)

    code_naam = _mbo_code_naam(df_mbo)
    eigen = str(rows[inst_col].iloc[0])
    instroom, (eerstejaars, leeg_ej) = _mbo_load_eerstejaars(code_naam, eigen)
    if eerstejaars:
        result["eerstejaars"] = eerstejaars
        _met_onderdrukt(result, "eerstejaars", leeg_ej)

    if ctx:
        result["benchmark"] = _mbo_regio_benchmark(
            ctx, df_mbo, instroom, df_dipl_mbo, code_naam, eigen, result["ingeschrevenen"], _eigen_leeg(result)
        )
        result["kaart_figure_json"] = _build_kaart_figure(ctx, instelling)

    result["arbeidsmarkt_roa"] = _roa_schoolverlaters("mbo")
    result["arbeidsmarkt_prognose"] = _roa_prognose("mbo")
    result["vacatureaanbod"] = _vacatureaanbod(provincie) if provincie else {}
    return result


# ─── De vergelijkingsgroep in de chat (#1267) ────────────────────────────────
# De chat gebruikt dezelfde groep als Mijn instelling: dezelfde context (`_build_regio_context`) en dezelfde peerreeks
# (`_ho_regio_benchmark`, `_mbo_regio_benchmark`), zonder kaart, vacatures en ROA. Eén definitie van de groep, hier; de chat
# kopieert haar niet (tools/vergelijkingsgroep.py vraagt alleen deze functie).

EIGEN_GROEP = "eigen"  # regio_type van een groep die de gebruiker zelf koos: niet de dashboardgroep


def _code_in_register(waarde: str, registry: list[dict]) -> dict | None:
    """De instelling uit het register bij een naam, alias of code, hoofdletterongevoelig; None als het register haar niet
    kent. Een deel van een naam telt niet: een gegokte peer is erger dan geen peer."""
    naam = resolve_alias(waarde.strip()).lower()
    return next(
        (i for i in registry if i["naam"].lower() == naam or str(i.get("instellingscode") or "").lower() == naam),
        None,
    )


def _eigen_context(ctx: RegioContext, onderwijs_type: str, eigen_groep: Iterable[str]) -> tuple[RegioContext, dict]:
    """De groep die de gebruiker koos, als context voor dezelfde peerreeks; met wat er niet in kon (onbekend, ander type)."""
    registry = get_all_instellingen()
    codes: set[str] = set()
    onbekend: list[str] = []
    ander_type: list[str] = []
    for waarde in eigen_groep:
        gevonden = _code_in_register(str(waarde), registry)
        if gevonden is None or not gevonden.get("instellingscode"):
            onbekend.append(str(waarde))
        elif gevonden.get("type") not in _ONDERWIJSTYPEN[onderwijs_type]:
            ander_type.append(gevonden["naam"])
        elif gevonden["instellingscode"] != ctx.self_code:
            codes.add(gevonden["instellingscode"])
    eigen = RegioContext("eigen groep", EIGEN_GROEP, ctx.provincie, ctx.self_code, frozenset(codes), ctx.soort, None)
    return eigen, {"onbekend": onbekend, "ander_type": ander_type}


def _peerreden(ctx: RegioContext, omvang: int | None, eigen_omvang: int | None) -> str:
    """Waarom een peer in de groep zit, in de woorden van de peerregels (#926, #948, #1008)."""
    if ctx.regio_type == EIGEN_GROEP:
        return "gekozen door de gebruiker"
    enkel = _SOORTNAAM[ctx.soort][0]
    plaats = "landelijk" if ctx.regio_type == "nationaal" else f"in {ctx.regio_type} {ctx.regio_naam}"
    reden = f"{enkel}, {plaats}"
    if eigen_omvang and omvang is not None:
        reden += f", {omvang} ingeschrevenen: ten minste {_MIN_PEER_OMVANG:.0%} van de eigen omvang ({eigen_omvang})"
    return reden


def _groep(ctx: RegioContext, bm: dict, instelling: str, onderwijs_type: str, buiten: dict | None) -> dict:
    """De groep en haar peergemiddelde zoals de chat ze krijgt, uit de context en de benchmark van het dashboard."""
    omvang = _omvang_per_code(onderwijs_type)
    namen = {i["instellingscode"]: i["naam"] for i in get_all_instellingen() if i.get("instellingscode")}
    eigen_omvang = omvang.get(ctx.self_code)
    peers = [
        {
            "naam": namen.get(code, code),
            "code": code,
            "omvang": omvang.get(code),
            "reden": _peerreden(ctx, omvang.get(code), eigen_omvang),
        }
        for code in sorted(ctx.peer_codes, key=lambda c: namen.get(c, c))
    ]
    uit = {
        "instelling": instelling,
        "instellingscode": ctx.self_code,
        "soort": ctx.soort,
        "groep": EIGEN_GROEP if ctx.regio_type == EIGEN_GROEP else "dashboard",
        "regio_trede": ctx.regio_type,
        "regio": ctx.regio_naam,
        "terugval": ctx.terugval,
        "label": bm.get("label"),
        "n_instellingen": bm.get("n_instellingen", len(peers)),  # de peers met cijfers in het laatste jaar (#903)
        "eigen_omvang": eigen_omvang,
        "min_peers": _MIN_PEERS,
        "min_peer_omvang": _MIN_PEER_OMVANG,
        "peers": peers,
        "geen_gegevens": (bm.get("geen_gegevens") or {}).get("ingeschrevenen", []),
        "n_per_jaar": (bm.get("n_per_jaar") or {}).get("ingeschrevenen", {}),
        "peergemiddelde": bm.get("ingeschrevenen", {}),
        "te_weinig_peers": (bm.get("te_weinig_peers") or {}).get("ingeschrevenen"),
    }
    if buiten:
        uit |= {k: v for k, v in buiten.items() if v}
    return uit


def _vergelijkingsgroep_ho(instelling: str, eigen_groep: tuple[str, ...]) -> dict | None:
    df_inges, df_ej, df_dipl = _load_ho_full()
    inst_col, code_col = "INSTELLINGSNAAM_ACTUEEL", "INSTELLINGSCODE_ACTUEEL"
    eigen = df_inges[df_inges[inst_col].str.lower() == instelling.lower()]
    if eigen.empty or (ctx := _build_regio_context(instelling, "ho")) is None:
        return None
    buiten = None
    if eigen_groep:
        ctx, buiten = _eigen_context(ctx, "ho", eigen_groep)
    ej = df_ej[df_ej[inst_col].str.lower() == instelling.lower()]
    dipl = df_dipl[df_dipl[inst_col].str.lower() == instelling.lower()]
    kern = _ho_kern(eigen, ej, dipl)
    bm = _ho_regio_benchmark(
        ctx, df_inges, df_ej, df_dipl, code_col, inst_col, kern["ingeschrevenen"], _eigen_leeg(kern)
    )
    return _groep(ctx, bm, instelling, "ho", buiten) | {"eigen_ingeschrevenen": kern["ingeschrevenen"]}


def _vergelijkingsgroep_mbo(instelling: str, eigen_groep: tuple[str, ...]) -> dict | None:
    df_mbo = _load_mbo_studenten()
    rows = df_mbo[df_mbo["INSTELLINGSNAAM"].str.lower() == instelling.lower()]
    if rows.empty or (ctx := _build_regio_context(instelling, "mbo")) is None:
        return None
    buiten = None
    if eigen_groep:
        ctx, buiten = _eigen_context(ctx, "mbo", eigen_groep)
    code_naam = _mbo_code_naam(df_mbo)
    eigen = str(rows["INSTELLINGSNAAM"].iloc[0])
    instroom, _ = _mbo_load_eerstejaars(code_naam, eigen)
    kern = _mbo_kern(rows)
    # Zonder gediplomeerden: de chat vergelijkt de ingeschrevenen; hun reeks is dezelfde als op het dashboard.
    bm = _mbo_regio_benchmark(ctx, df_mbo, instroom, None, code_naam, eigen, kern["ingeschrevenen"], _eigen_leeg(kern))
    return _groep(ctx, bm, instelling, "mbo", buiten) | {"eigen_ingeschrevenen": kern["ingeschrevenen"]}


def vergelijkingsgroep(instelling: str, eigen_groep: Iterable[str] = ()) -> dict | None:
    """De vergelijkingsgroep van Mijn instelling voor de chat (#1267): de peers met naam, code, omvang en waarom ze erin
    zitten, de regio-trede, de terugval en het peergemiddelde van de ingeschrevenen per jaar, zoals het dashboard.

    Met `eigen_groep` (namen, aliassen of codes) de groep van de gebruiker, met dezelfde reeksfunctie: `groep` is dan
    "eigen", niet de dashboardgroep. None als de bestanden of het register de instelling niet kennen.
    """
    naam = resolve_alias(instelling)
    eigen = tuple(str(w) for w in eigen_groep if str(w).strip())
    return _vergelijkingsgroep_ho(naam, eigen) or _vergelijkingsgroep_mbo(naam, eigen)


def tikfout_suggesties(instelling: str, namen: Iterable[str]) -> list[str]:
    """De namen die zo veel op de ingetikte naam lijken dat het een tikfout kan zijn, hooguit _MAX_SUGGESTIONS,
    hoofdletterongevoelig. Met difflib, zoals de bronpakketten bij een onbekende waarde; eerder waren het de eerste
    namen van het alfabet (#901), en met een lage grens namen die alleen een woord delen (#1102)."""
    per_kleine_letters = {str(n).lower(): str(n) for n in namen}
    dichtst = difflib.get_close_matches(
        instelling.lower(), list(per_kleine_letters), n=_MAX_SUGGESTIONS, cutoff=_TIKFOUT_GRENS
    )
    return [per_kleine_letters[n] for n in dichtst]


def _beschikbare_instellingen(instelling: str, df_ho: pd.DataFrame, df_mbo: pd.DataFrame) -> list[str]:
    """De suggesties bij een onbekende instelling: de ho- en mbo-namen uit de bestanden die op de naam lijken."""
    return tikfout_suggesties(
        instelling, (*df_ho["INSTELLINGSNAAM_ACTUEEL"].dropna(), *df_mbo["INSTELLINGSNAAM"].dropna())
    )


@_dashboardlading
def load_dashboard_regio(instelling: str) -> dict:
    instelling = resolve_alias(instelling)
    result: dict = {"instelling": instelling, "gevonden": False}

    ho = _poging(_load_dashboard_regio_ho, instelling)
    if ho:
        result["gevonden"] = True
        result.update(ho)
        return result

    mbo = _load_dashboard_regio_mbo(instelling)
    if mbo:
        result["gevonden"] = True
        result.update(mbo)
        return result

    try:
        df_ho = _load_ho_ingeschrevenen()
        result["beschikbare_instellingen"] = _beschikbare_instellingen(instelling, df_ho, _load_mbo_studenten())
        if not result["beschikbare_instellingen"]:
            result["geen_suggesties"] = _GEEN_SUGGESTIES
    except Exception as e:
        _niet_beschikbaar(e, "load_dashboard_regio: beschikbare instellingen niet laden")

    return result


# ─── Nationaal Marktaandeel ───────────────────────────────────────────────────


# Landelijke cijfers (#903). Het landelijke dashboard rangschikt instellingen en rekent aandelen per sector, dus het
# telt het DUO-bestand per instelling op. De chat geeft een landelijk aantal uit een vaste CBS-maat (tools/maten.py,
# #805): een andere telling. Het dashboard neemt die maat niet over (CBS kent geen instellingen en niet dezelfde
# sectoren), maar zegt welke som het is en welke maat de chat gebruikt; tests/test_dashboard_cijfers.py legt de namen
# vast tegen tools/maten.py.
_LANDELIJK = {
    "ho": {
        "dataset": "p01hoinges",
        "chat_maat": "deelnemers_ho_landelijk",
        "chat_dataset": "85423NED",
        "naam": "de DUO-aantallen ingeschrevenen per instelling",
        "chat_naam": "de CBS-cijfers over het hoger onderwijs",
    },
    "mbo": {
        "dataset": "mbo-studenten-per-instelling",
        "chat_maat": "mbo_studenten_landelijk",
        "chat_dataset": "85354NED",
        "naam": "de DUO-aantallen mbo-studenten per instelling",
        "chat_naam": "de CBS-cijfers over mbo-studenten",
    },
}


def _landelijk_definitie(sector: str, soort: str) -> dict[str, str]:
    """Wat "landelijk" in dit dashboard telt, en waarom de chat een ander getal kan geven. De som loopt over de
    instellingen van `soort`, het type van de eigen instelling (#950). De teksten noemen de bronnen in gewone
    woorden, zonder dataset-ID (#1134); `dataset` en `chat_dataset` blijven als velden voor wie ze zoekt."""
    bron = _LANDELIJK[sector]
    return {
        "maat": "duo_som_per_instelling",
        **bron,
        "definitie": (
            f"de som van {bron['naam']} over alle {_SOORTNAAM[soort][1]}; onderdrukte cellen tellen niet mee, "
            "dus een totaal kan een ondergrens zijn"
        ),
        "verschil_met_chat": (
            f"De chat geeft het landelijke aantal uit {bron['chat_naam']}. "
            "Dat is een andere telling, dus het getal in de chat kan van deze som afwijken."
        ),
    }


def _nationaal_cijfers(
    df: pd.DataFrame, eigen: pd.DataFrame, kol: dict[str, str], laatste_jaar: int, soort: str
) -> dict:
    """Landelijke sectortotalen, eigen sectoren, ranking en positie per sector: één berekening voor ho en mbo.

    `kol` noemt de kolommen: instelling, sector, jaar, waarde en soort (hbo, wo of mbo). Sectortotalen, ranking en
    posities lopen alleen over de instellingen van `soort`, het type van de eigen instelling: een universiteit staat
    naast universiteiten (#928), en haar marktaandeel is haar aandeel in alle wo-studenten van de sector (#950).
    `populatie` noemt dat type en het aantal in de ranking, `positie_populatie` per sector het aantal instellingen van
    dat type met ingeschrevenen in die sector.

    Een som over lege cellen is een ondergrens en staat in `onderdrukt`; een positie waarin een onderdrukte cel
    meetelt, staat er ook in, want die kan verschuiven (#902). Een sector waarin de instelling in het laatste jaar geen
    waarde heeft, krijgt geen positie en staat in `positie_weggelaten`.
    """
    inst_col, sector_col, jaar_col, waarde_col = kol["instelling"], kol["sector"], kol["jaar"], kol["waarde"]
    uit: dict = {}
    van_soort = df[df[kol["soort"]] == soort]
    for sleutel, bron in (("sectoren_landelijk", van_soort), ("eigen_sectoren", eigen)):
        uit[sleutel], leeg = _genest(bron, sector_col, jaar_col, waarde_col)
        _met_onderdrukt(uit, sleutel, leeg)

    laatste = van_soort[van_soort[jaar_col] == laatste_jaar]
    per_inst = _som(laatste, inst_col, waarde_col).dropna().sort_values(ascending=False, kind="stable")
    leeg_inst = _leeg(laatste, inst_col, waarde_col)
    uit["alle_instellingen"] = [
        {"naam": str(naam), "ingeschrevenen": int(aant), "type": soort}
        | ({"onderdrukt": int(leeg_inst[naam])} if leeg_inst.get(naam) else {})
        for naam, aant in per_inst.items()
    ]
    uit["populatie"] = {"soort": soort, "n": len(uit["alle_instellingen"])}

    eigen_naam = eigen[inst_col].iloc[0]
    positie: dict[str, int] = {}
    van: dict[str, int] = {}  # per sector: hoeveel instellingen van dat type er ingeschrevenen hebben
    onzeker: dict[str, int] = {}
    weggelaten: list[str] = []
    for sector in eigen[sector_col].drop_duplicates():  # ook een sector met alleen lege cellen
        in_sector = laatste[laatste[sector_col] == sector]
        sommen = _som(in_sector, inst_col, waarde_col).dropna()
        eigen_waarde = sommen.get(eigen_naam)
        if eigen_waarde is None or eigen_waarde <= 0:
            weggelaten.append(str(sector))
            continue
        positie[sector] = 1 + int((sommen > eigen_waarde).sum())
        van[sector] = int((sommen > 0).sum())
        if n := int(_leeg(in_sector, inst_col, waarde_col).sum()):
            onzeker[sector] = n
    uit["eigen_positie"] = positie
    uit["positie_populatie"] = van
    uit["positie_weggelaten"] = weggelaten
    _met_onderdrukt(uit, "eigen_positie", onzeker)
    return uit


def _nationaal_ho(instelling: str, result: dict) -> dict | None:
    try:
        df_inges = _load_ho_ingeschrevenen()
    except Exception as e:
        _hoofdbron_niet_beschikbaar(e, "nationaal-ho: ranking niet beschikbaar", instelling)
        return None

    inst_col = "INSTELLINGSNAAM_ACTUEEL"
    hu = df_inges[df_inges[inst_col].str.lower() == instelling.lower()]
    # Het type van een instelling komt uit het register, zoals bij de regiovergelijking (#926, #928). Niet uit de
    # resource: een hogeschool met een paar wo-studenten (HvA, Hanze, BUas) staat ook in de wo-resource.
    soorten = {i["naam"].lower(): i["type"] for i in get_all_instellingen()}
    soort = soorten.get(instelling.lower())
    if hu.empty or soort not in _ONDERWIJSTYPEN["ho"]:
        return None

    result["gevonden"] = True
    result["type"] = "ho"
    laatste_jaar = int(hu["STUDIEJAAR"].max())
    result["laatste_jaar"] = laatste_jaar
    result["landelijk"] = _landelijk_definitie("ho", soort)

    kol = {
        "instelling": inst_col,
        "sector": "ONDERDEEL",
        "jaar": "STUDIEJAAR",
        "waarde": "AANTAL_INGESCHREVENEN",
        "soort": _SOORT,
    }
    df = df_inges.assign(**{_SOORT: df_inges[inst_col].str.lower().map(soorten)})
    result.update(_nationaal_cijfers(df, hu, kol, laatste_jaar, soort))
    return result


def _mbo_per_leerweg(df: pd.DataFrame) -> pd.DataFrame:
    """mbo-studenten-per-instelling met de leerwegen als rijen (LEERWEG, AANTAL), zoals de ONDERDEEL-rijen van het ho.
    De leerweg heet zoals op Mijn instelling (BOL voltijd, Extraneus), niet naar de kolom (BOLVT, EX; #951)."""
    naam = {kolom: leerweg for leerweg, kolom in _MBO_LEERWEGEN.items()}
    lang = df.melt(
        id_vars=["JAAR", "INSTELLINGSNAAM"], value_vars=_MBO_LEERWEG_COLS, var_name="LEERWEG", value_name="AANTAL"
    )
    return lang.assign(LEERWEG=lang["LEERWEG"].map(naam), **{_SOORT: "mbo"})


def _nationaal_mbo(instelling: str, result: dict) -> dict | None:
    try:
        df_mbo = _load_mbo_studenten()
    except Exception as e:
        _hoofdbron_niet_beschikbaar(e, "nationaal-mbo: ranking niet beschikbaar", instelling)
        return None

    inst_col_mbo = "INSTELLINGSNAAM"
    rows = df_mbo[df_mbo[inst_col_mbo].str.lower() == instelling.lower()]
    if rows.empty:
        return None

    result["gevonden"] = True
    result["type"] = "mbo"
    laatste_jaar = int(df_mbo["JAAR"].max())
    result["laatste_jaar"] = laatste_jaar
    result["landelijk"] = _landelijk_definitie("mbo", "mbo")

    kol = {"instelling": inst_col_mbo, "sector": "LEERWEG", "jaar": "JAAR", "waarde": "AANTAL", "soort": _SOORT}
    result.update(_nationaal_cijfers(_mbo_per_leerweg(df_mbo), _mbo_per_leerweg(rows), kol, laatste_jaar, "mbo"))
    return result


@_dashboardlading
def load_dashboard_nationaal(instelling: str) -> dict:
    instelling = resolve_alias(instelling)
    result: dict = {"instelling": instelling, "gevonden": False}
    return _poging(_nationaal_ho, instelling, result) or _nationaal_mbo(instelling, result) or result


# ─── Diploma's na drie jaar per eerstejaars (mbo, #898) ──────────────────────
# Geen cohortrendement: DUO volgt geen studenten. De tegel deelt de mbo-diploma's van een instelling in diplomajaar
# cohort + 3 door haar eerstejaars van het cohort, voor de instelling en elke peer met dezelfde regel (`_rendement`).
# Bij mbo is dat een bruikbare ruwe verhouding (Curio 2021: 4.037 / 4.459 in de fixtures). Bij hbo en wo niet: de
# diploma's van p04hogdipl tellen ook masters, associate degrees en eerdere cohorten, de eerstejaars van p02ho1ejrs
# geen hbo-masters en niemand die eerder in het ho stond; de verhouding kwam tot 2,45 en elk cohort viel af. Daar
# vervalt de tegel tot er een echte cohortbron is; het dashboard zegt waarom en waar het wel kan.

_RENDEMENT_TERMIJN = 3  # jaren tussen het cohort (het jaar van de eerstejaars) en het diplomajaar in de teller

# Waarom een cohort geen verhouding heeft. Zonder jaartal, zodat het dashboard de cohorten per reden kan noemen.
_GEEN_EERSTEJAARS = "geen eerstejaars bekend"
_GEEN_DIPLOMAS = f"geen diploma's bekend {_RENDEMENT_TERMIJN} jaar later"
_TE_VEEL_DIPLOMAS = "meer diploma's dan eerstejaars, dus geen cohortmaat"

# Wat de tegel telt, zoals het definitieblok (#736) en "Niet meegeteld" (#743) in het rapport. Alleen wat de
# teldefinities van DUO en de domeinregel mbo-instroom-mbo zeggen; tests/test_dashboard_rendement.py leest het na.
_RENDEMENT_MBO = {
    "naam": f"Diploma's na {_RENDEMENT_TERMIJN} jaar per eerstejaars",
    "termijn": _RENDEMENT_TERMIJN,
    "definitie": (
        "Per cohort (het jaar van de eerstejaars, peildatum 1 oktober) de mbo-diploma's die de instelling "
        f"{_RENDEMENT_TERMIJN} jaar later uitreikte, gedeeld door de eerstejaars van dat cohort. Eerstejaars zijn "
        "studenten die nieuw in het mbo zijn (DUO, instromende-mbo-studenten); diploma's de hoofddiploma's van "
        "dat diplomajaar (DUO, gediplomeerde-mbo-studenten). DUO volgt geen studenten: het zijn niet de diploma's "
        "van dit cohort, dus dit is een ruwe verhouding en geen cohortrendement. De instelling en het "
        "regiogemiddelde rekenen met dezelfde regel. Teller en noemer zijn ondergrenzen: DUO laat cellen met 1 tot en "
        "met 4 studenten leeg. De diploma's staan ook per geslacht, in kleinere cellen, dus daar valt meestal meer weg "
        "en is de verhouding eerder te laag dan te hoog."
    ),
    "niet_meegeteld": (
        "in de eerstejaars wie een jaar eerder al in het mbo stond ingeschreven, ook wie binnen het mbo van "
        "opleiding wisselt, en een tweede inschrijving van dezelfde student; in de diploma's een tweede diploma "
        "van dezelfde student; cellen met 1 tot en met 4 studenten, die DUO leeg laat"
    ),
    "wel_meegeteld": (
        "in de diploma's ook die van studenten uit een ander cohort, van wie eerder al in het mbo zat en van "
        "elk niveau, entree inbegrepen"
    ),
}

_GEEN_RENDEMENT_HO = (
    "Voor hbo en wo staat hier geen rendement. DUO publiceert voor het hoger onderwijs geen cohorten: alleen "
    "eerstejaars per jaar en diploma's per diplomajaar, en die zijn niet op elkaar te delen. De diploma's tellen "
    "ook masters, associate degrees en studenten uit eerdere cohorten; de eerstejaars geen hbo-masters en niemand "
    "die eerder in het hoger onderwijs stond. Het rendement per cohort staat landelijk in de CBS-cohorttabellen: "
    "vraag het in de chat of zet het in een rapport."
)


def _pseudo_cohorten(instroom: dict[int, int], dipl: dict[int, int]) -> list[dict]:
    """Per instroomjaar de gediplomeerden 3, 4 en 5 jaar later; None als dat diplomajaar er (nog) niet is, geen 0 (#902)."""
    return [
        {
            "instroom_jaar": int(jaar),
            "instroom": instroom[jaar],
            "gediplomeerden_t3": dipl.get(jaar + 3),
            "gediplomeerden_t4": dipl.get(jaar + 4),
            "gediplomeerden_t5": dipl.get(jaar + 5),
        }
        for jaar in sorted(instroom)
    ]


def _rendement(
    cohorten: list[int], instroom: dict[int, int], dipl: dict[int, int]
) -> tuple[dict[int, float], dict[int, str]]:
    """({cohort: diploma's in cohort + termijn / eerstejaars}, {cohort: waarom er geen verhouding is}).

    De ene regel voor de instelling en elke peer (#898). `cohorten` zijn de cohorten waarvan DUO het diplomajaar al
    publiceert; elk daarvan krijgt een verhouding of een reden, zodat er niets stil uitvalt. Een verhouding boven 1 is
    geen cohortmaat en staat bij de redenen, voor de instelling en de peers gelijk.
    """
    rendement: dict[int, float] = {}
    weggelaten: dict[int, str] = {}
    for cohort in cohorten:
        eerstejaars = instroom.get(cohort)
        diplomas = dipl.get(cohort + _RENDEMENT_TERMIJN)
        if not eerstejaars:
            weggelaten[cohort] = _GEEN_EERSTEJAARS
        elif not diplomas:
            weggelaten[cohort] = _GEEN_DIPLOMAS
        elif diplomas > eerstejaars:
            weggelaten[cohort] = _TE_VEEL_DIPLOMAS
        else:
            rendement[cohort] = round(diplomas / eerstejaars, 4)
    return rendement, weggelaten


def _benchmark_rendement(peers: dict[str, dict[int, float]]) -> tuple[dict[int, float], dict[int, int]]:
    """({cohort: gemiddelde van de peers}, {cohort: aantal peers in dat gemiddelde})."""
    per_cohort: dict[int, list[float]] = {}
    for rendement in peers.values():
        for cohort, waarde in rendement.items():
            per_cohort.setdefault(cohort, []).append(waarde)
    gemiddelde = {c: round(sum(w) / len(w), 4) for c, w in sorted(per_cohort.items())}
    return gemiddelde, {c: len(w) for c, w in sorted(per_cohort.items())}


def _mbo_dipl_reeks(df_dipl: pd.DataFrame, filter_col: str, filter_val: str) -> _Reeks:
    """({diplomajaar: gediplomeerden}, {jaar: lege cellen}) voor de rijen met filter_col == filter_val."""
    rows = df_dipl[df_dipl[filter_col].str.lower() == filter_val.lower()]
    if rows.empty:
        return {}, {}
    return _reeks(_mbo_dipl_lang(rows), "JAAR", "AANTAL")


def _laad_rendement(instelling: str) -> dict:
    instelling = resolve_alias(instelling)
    result: dict = {"instelling": instelling, "gevonden": False}
    return _poging(_rendement_ho, instelling) or _rendement_mbo(instelling) or result


@_dashboardlading
def load_cohortrendement(instelling: str) -> dict:
    """De rendementlading zonder het jaardocument: voor de chattool get_rendement_mbo, die alleen de cohortmaat geeft."""
    return _laad_rendement(instelling)


@_dashboardlading
def load_dashboard_rendement(instelling: str) -> dict:
    """De rendementlading van Mijn instelling: bij het mbo ook het jaardocument van DUO (#1537)."""
    result = _laad_rendement(instelling)
    if result.get("type") == "mbo" and (jaardocument := _jaardocument(result["instelling"])):
        result["jaardocument"] = jaardocument
    return result


def _jaardocument(instelling: str) -> dict | None:
    """Jaarresultaat, diplomaresultaat en nieuwe vsv'ers uit DUO's indicatoren per instelling (#1537), uit dezelfde
    functie als de chattool get_mbo_indicatoren: dezelfde getallen, definities, vergelijkingsgroep en bron.

    De vergelijkingsgroep is de landelijke groep van DUO (alle roc's of alle beroepscolleges), niet de regionale groep
    van het dashboard. De noot van de tool is een aanwijzing aan het taalmodel en gaat niet mee. Staat de instelling niet
    in het bestand, dan None zonder gat; laadt het bestand niet, dan None en een gat in `niet_beschikbaar` (#901), en
    de rest van de rendementlading blijft staan.
    """
    try:
        profiel = instellingsprofiel(instelling)
        if profiel is None or profiel.get("sector") != "mbo":
            return None
        uit = mbo_indicatoren.indicatoren_van(profiel)
    except Exception as e:
        oorzaak = e.__cause__ if isinstance(e.__cause__, Exception) else e
        _niet_beschikbaar(oorzaak, "rendement-mbo: jaardocument niet beschikbaar", onderdeel=_ONDERDEEL_JAARDOCUMENT)
        return None
    if uit is None:
        return None
    bron = uit["bron"]
    brongebruik.meld(
        {
            "bron": mbo_indicatoren.BRONNAAM,
            "dataset": mbo_indicatoren.DATASET,
            "titel": mbo_indicatoren.BRONTITEL,
            "url": bron["url"],
            "editie": bron["editie"],
            "peildatum": bron["peildatum"],
            "opgehaald_op": actualiteit.nu().isoformat(),
        }
    )
    return {k: v for k, v in uit.items() if k not in ("noot", "dataset")}


def _rendement_ho(instelling: str) -> dict | None:
    """Een hbo- of wo-instelling krijgt geen rendement, alleen de reden (#898). Of ze in het ho staat, zegt
    p01hoinges; dat bestand draagt hier geen getal en staat dus niet in het bronblok."""
    try:
        with brongebruik.verzamel():
            df_inges = _load_ho_ingeschrevenen()
    except Exception as e:
        _hoofdbron_niet_beschikbaar(e, "rendement-ho: niet beschikbaar", instelling)
        return None
    if not df_inges["INSTELLINGSNAAM_ACTUEEL"].str.lower().eq(instelling.lower()).any():
        return None
    return {"instelling": instelling, "gevonden": True, "type": "ho", "geen_rendement": _GEEN_RENDEMENT_HO}


def _mbo_cohorten(instroom: pd.DataFrame, df_dipl_mbo: pd.DataFrame) -> list[int]:
    """De cohorten met een gepubliceerd diplomajaar: elk jaar van de eerstejaars tot het laatste diplomajaar min de
    termijn."""
    if instroom.empty:
        return []
    laatste_diplomajaar = max(int(c[-4:]) for c in df_dipl_mbo.columns if c.startswith("DIP"))
    jaren = sorted({int(j) for j in instroom["JAAR"].dropna()})
    return [j for j in jaren if j + _RENDEMENT_TERMIJN <= laatste_diplomajaar]


def _rendement_mbo(instelling: str) -> dict | None:
    try:
        df_mbo = _load_mbo_studenten()
        df_dipl_mbo = _load_mbo_gediplomeerden()
    except Exception as e:
        _hoofdbron_niet_beschikbaar(e, "rendement-mbo: niet beschikbaar", instelling)
        return None

    rows = df_mbo[df_mbo["INSTELLINGSNAAM"].str.lower() == instelling.lower()]
    if rows.empty:
        return None

    code_naam = _mbo_code_naam(df_mbo)
    eigen = str(rows["INSTELLINGSNAAM"].iloc[0])
    try:
        instroom = _mbo_instroom(_load_instromende_mbo_historisch(), code_naam)
    except Exception as e:
        _niet_beschikbaar(e, "rendement-mbo: eerstejaars niet beschikbaar", onderdeel=_ONDERDEEL_EERSTEJAARS)
        instroom = _mbo_instroom(None, code_naam)
    dipl = _mbo_per_instelling(df_dipl_mbo, code_naam)
    cohorten = _mbo_cohorten(instroom, df_dipl_mbo)

    def per_instelling(naam: str) -> tuple[dict[int, int], dict[int, int]]:
        """({cohort: eerstejaars}, {diplomajaar: diploma's}) van één instelling, over al haar codes (#923)."""
        return _mbo_eerstejaars(instroom, naam)[0], _mbo_dipl_reeks(dipl, _INSTELLING, naam)[0]

    eigen_instroom, eigen_dipl = per_instelling(eigen)
    rendement, weggelaten = _rendement(cohorten, eigen_instroom, eigen_dipl)
    result: dict = {
        "instelling": instelling,
        "gevonden": True,
        "type": "mbo",
        "laatste_jaar": int(rows["JAAR"].max()),
        "definitie": dict(_RENDEMENT_MBO),
        "pseudo_cohorten": _pseudo_cohorten(eigen_instroom, eigen_dipl),
        "rendement_per_jaar": rendement,
        "weggelaten": weggelaten,
    }

    ctx = _build_regio_context(instelling, "mbo")
    peers: dict[str, dict[int, float]] = {}
    peers_weggelaten: dict[str, dict[int, str]] = {}
    peernamen = sorted(_mbo_peernamen(ctx, code_naam, eigen)) if ctx else []
    for naam in peernamen:
        peer, peer_weg = _rendement(cohorten, *per_instelling(naam))
        if peer:
            peers[naam] = peer
        if peer_weg:
            peers_weggelaten[naam] = peer_weg
    # Het label telt de peers in het gemiddelde, niet de gevonden peers: een peer zonder één verhouding (BBO de Schalm,
    # geen eerstejaars) staat in peers_weggelaten (#951). `benchmark_populatie` is de groep voor de legenda.
    kop = _benchmark_kop(ctx, len(peers)) if ctx else {}
    result["benchmark_label"] = kop.get("label")
    result["benchmark_populatie"] = kop.get("populatie")
    result["benchmark_rendement"], result["benchmark_n_per_jaar"] = _benchmark_rendement(peers)
    result["peers_rendement"] = peers
    result["peers_weggelaten"] = peers_weggelaten
    return result


# ─── Arbeidsmarktmatch ────────────────────────────────────────────────────────


def _arbeidsmarktmatch_ho(instelling: str) -> dict | None:
    try:
        df_inges, df_dipl = _load_ho_ingeschrevenen(), _load_ho_gediplomeerden()
    except Exception as e:
        _hoofdbron_niet_beschikbaar(e, "arbeidsmarktmatch-ho: niet beschikbaar", instelling)
        return None

    inst_col = "INSTELLINGSNAAM_ACTUEEL"
    hu = df_inges[df_inges[inst_col].str.lower() == instelling.lower()]
    if hu.empty:
        return None

    ctx = _build_regio_context(instelling, "ho")
    self_code = str(hu["INSTELLINGSCODE_ACTUEEL"].iloc[0])
    provincie, herkomst = _provincie(ctx, self_code, hu["PROVINCIENAAM"])

    gps: dict[str, int] = {}
    diplomajaren: list[int] = []
    leeg: dict[str, int] = {}
    hu_dipl = df_dipl[df_dipl[inst_col].str.lower() == instelling.lower()]
    if not hu_dipl.empty and "ONDERDEEL" in hu_dipl.columns:
        gps, diplomajaren, leeg = _gemiddeld_per_sector(hu_dipl, "DIPLOMAJAAR", "ONDERDEEL", "AANTAL_GEDIPLOMEERDEN")

    # Hbo of wo, uit het register zoals bij de landelijke ranking (#928): de kolom van de koppeltabel (#1225).
    soort = next((i["type"] for i in get_all_instellingen() if i["naam"].lower() == instelling.lower()), None)
    uit = {
        "type": "ho",
        "niveau": sbi_koppeling.niveau_van("ho", soort),
        "provincie": provincie or "Onbekend",
        "provincie_herkomst": herkomst,
        "arbeidsmarktregio": get_adres_lookup().get(self_code, {}).get("arbeidsmarktregio"),
        "laatste_jaar": int(hu["STUDIEJAAR"].max()),
        "gediplomeerden_per_sector": gps,
        "diplomajaren": diplomajaren,
    }
    _met_onderdrukt(uit, "gediplomeerden_per_sector", leeg)
    return uit


def _arbeidsmarktmatch_mbo(instelling: str) -> dict | None:
    try:
        df_mbo = _load_mbo_studenten()
    except Exception as e:
        _hoofdbron_niet_beschikbaar(e, "arbeidsmarktmatch-mbo: niet beschikbaar", instelling)
        return None

    rows = df_mbo[df_mbo["INSTELLINGSNAAM"].str.lower() == instelling.lower()]
    if rows.empty:
        return None

    ctx = _build_regio_context(instelling, "mbo")
    self_code = str(rows["INSTELLINGSCODE"].iloc[0])
    provincie, herkomst = _provincie(ctx, self_code, rows["PROVINCIE INSTELLING"])

    # De aanbodzijde: gediplomeerden per hoofdgroep, gemiddeld over 3 jaar zoals bij het ho. Eerder stond hier TOTAAL
    # MBO uit instromende-mbo-studenten: ingeschrevenen, geen gediplomeerden (#899).
    gps: dict[str, int] = {}
    diplomajaren: list[int] = []
    leeg: dict[str, int] = {}
    try:
        df_dipl = _load_mbo_gediplomeerden()
        dipl = df_dipl[df_dipl["INSTELLINGSNAAM"].str.lower() == instelling.lower()]
        if not dipl.empty:
            gps, diplomajaren, leeg = _gemiddeld_per_sector(_mbo_dipl_lang(dipl), "JAAR", _HOOFDGROEP, "AANTAL")
    except Exception as e:
        _niet_beschikbaar(
            e,
            "arbeidsmarktmatch-mbo: gediplomeerden per hoofdgroep niet beschikbaar",
            onderdeel=_ONDERDEEL_GEDIPLOMEERDEN,
        )

    uit = {
        "type": "mbo",
        "niveau": "mbo",
        "provincie": provincie or "Onbekend",
        "provincie_herkomst": herkomst,
        "arbeidsmarktregio": get_adres_lookup().get(self_code, {}).get("arbeidsmarktregio"),
        "laatste_jaar": int(rows["JAAR"].max()),
        "gediplomeerden_per_sector": gps,
        "diplomajaren": diplomajaren,
    }
    # De lege diplomacellen per hoofdgroep (#1342): het aanbod van zo'n hoofdgroep is een ondergrens.
    _met_onderdrukt(uit, "gediplomeerden_per_sector", leeg)
    return uit


@_dashboardlading
def load_dashboard_arbeidsmarktmatch(instelling: str) -> dict:
    instelling = resolve_alias(instelling)
    result: dict = {"instelling": instelling, "gevonden": False}

    detect = _poging(_arbeidsmarktmatch_ho, instelling) or _arbeidsmarktmatch_mbo(instelling)
    if not detect:
        return result

    diplomajaren = detect.pop("diplomajaren", [])
    result["gevonden"] = True
    result.update(detect)
    onderwijs_type = detect["type"]
    provincie = detect["provincie"]
    sectoren_tuple = tuple(sorted(detect["gediplomeerden_per_sector"].keys()))

    # De vacatures van CBS 83599NED per bedrijfstak, gemiddeld over de laatste vier kwartalen, en via de koppeltabel per
    # sector (#1225); een bedrijfstak bij meer sectoren telt naar rato, zodat de som het totaal blijft.
    niveau = detect.get("niveau") or sbi_koppeling.niveau_van(onderwijs_type)
    stand = _vacatures_stand(provincie) if provincie else None
    gemiddeld = {s.code: s.gemiddelde.vacatures for s in stand.secties} if stand else {}
    per_sector = sbi_koppeling.vacatures_per_sector(gemiddeld, niveau)
    secties = sbi_koppeling.secties_per_sector(niveau)
    result["sector_sbi_mapping"] = {s: secties.get(s, []) for s in sectoren_tuple}
    gekoppeld = {c for lijst in result["sector_sbi_mapping"].values() for c in lijst}
    result["vacatures_per_bedrijfstak"] = {
        s.label: s.gemiddelde.vacatures
        for s in sorted(stand.secties if stand else (), key=lambda s: -(s.gemiddelde.vacatures or 0))
        if s.code in gekoppeld and s.gemiddelde.vacatures is not None
    }
    result["vacatures_per_sector"] = {s: per_sector[s] for s in sectoren_tuple if s in per_sector}

    # roa_per_niveau
    roa_raw = _roa_schoolverlaters(onderwijs_type)
    result["roa_per_niveau"] = {
        niveau: {
            "werkloosheid": data.get("werkloosheid"),
            "vast_dienstverband": data.get("vast dienstverband"),
            "buiten_vakrichting": data.get("buiten de vakrichting"),
        }
        for niveau, data in roa_raw.items()
    }

    gps_final = result.get("gediplomeerden_per_sector", {})
    match = (gps_final, result["vacatures_per_sector"], result["sector_sbi_mapping"])
    # De label-toets (#1343): met de onderdrukte diplomacellen per sector en het aantal jaren van het gemiddelde.
    toets = {
        "onderdrukt": result.get("onderdrukt", {}).get("gediplomeerden_per_sector", {}),
        "n_jaren": len(diplomajaren),
    }
    result["match_score"] = _match_scores(*match, **toets)
    result["match_verhouding"] = _match_verhoudingen(*match, **toets)
    result["match_weggelaten"] = _match_weggelaten(*match, **toets)
    result["match_duiding"] = _match_duiding(stand, diplomajaren, roa_geladen=bool(roa_raw))
    return result


# Wat de score wel en niet zegt, in woorden voor de uitleg onder de aansluiting (#1225). Het woord "score" staat
# niet op de dashboards (#1133): daar heet het het label per sector.
_MATCH_UITLEG = (
    "De vacatures tellen per bedrijfstak van de werkgever (SBI), niet per beroep: een verpleegkundige in een fabriek "
    "telt bij de industrie. Welke bedrijfstakken bij een sector horen, staat in een koppeltabel van deze app. Het label "
    "per sector is daarom indicatief. DUO publiceert aantallen van 1 tot en met 4 niet; het label is ook berekend met "
    "elke onderdrukte diplomacel als 1, en een sector waarvan het label dan verandert, krijgt geen label."
)


def _match_duiding(stand: vacatures_cbs.Provinciestand | None, diplomajaren: list[int], *, roa_geladen: bool) -> dict:
    """Waar de match_score op rust, voor wie hem leest (#900, #1225).

    - `drempel`: _MATCH_DREMPEL, de factor tussen vacature-aandeel en diploma-aandeel (_match_label).
    - `min_gediplomeerden`: _MATCH_MIN_GEDIPLOMEERDEN; een kleinere sector heeft geen label en geen verhouding (#952).
    - `vacatures`: de bron van de vacatures (CBS 83599NED, titel, link, licentie) en de kwartalen van het gemiddelde,
      met of CBS één ervan voorlopig noemt; zonder CBS-lading alleen de bron.
    - `peildatum_ouderdom_maanden` en `verouderd`: hoe oud het laatste kwartaal van het gemiddelde is, met de grens van
      `arbeidsmarkt.ouderdom` (#1219); None en False zonder CBS.
    - `diplomajaren`: de jaren waarover de gediplomeerden gemiddeld zijn (DUO).
    - `roa_versie`: de versie van het ROA-bestand achter `roa_per_niveau`; None als ROA niet laadde.
    - `koppeltabel`: herkomst en datum van de koppeling van bedrijfstakken aan sectoren (data/sbi_onderwijssector.csv).
    - `uitleg`: dat het om bedrijfstakken gaat, niet om beroepen, en dat de score indicatief is.

    De stand komt uit de lading die de score al deed: wat niet laadde, staat al in `niet_beschikbaar`.
    """
    perioden = stand.gemiddeld_over if stand else ()
    return {
        "drempel": _MATCH_DREMPEL,
        "min_gediplomeerden": _MATCH_MIN_GEDIPLOMEERDEN,
        "vacatures": {
            "bron": "CBS",
            "dataset": vacatures_cbs.DATASET,
            "titel": vacatures_cbs.TITEL,
            "url": vacatures_cbs.STATLINE_URL,
            "licentie": vacatures_cbs.LICENTIE,
            "periode": vacatures_cbs.periodetekst(perioden) or None,
            "perioden": [p.titel for p in perioden],
            "kwartalen": vacatures_cbs.GEMIDDELD_OVER,
            "voorlopig": any(p.voorlopig for p in perioden),
        },
        **arbeidsmarkt.ouderdom(vacatures_cbs.kwartaal_einde(perioden[-1].code) if perioden else None),
        "diplomajaren": diplomajaren,
        "roa_versie": _roa_versie() if roa_geladen else None,
        "koppeltabel": {"herkomst": sbi_koppeling.HERKOMST, "bijgewerkt": sbi_koppeling.BIJGEWERKT},
        "indicatief": True,
        "uitleg": _MATCH_UITLEG,
    }


def _roa_versie() -> str | None:
    try:
        return arbeidsmarkt.roa_versie()
    except Exception as e:
        _niet_beschikbaar(e, "roa: versie niet beschikbaar")
        return None


def _match_label(dipl_aandeel: float, vac_aandeel: float) -> str:
    if vac_aandeel > dipl_aandeel * _MATCH_DREMPEL:
        return "schaarste"
    if dipl_aandeel > vac_aandeel * _MATCH_DREMPEL:
        return "overaanbod"
    return "evenwicht"


def _match_reden(
    sector: str,
    gps: dict[str, int],
    vacatures_per_sector: dict[str, int],
    scm: dict[str, list[str]],
    kantelend: Collection[str] = frozenset(),
) -> str | None:
    """Waarom een sector geen label en geen verhouding krijgt; None als hij er een krijgt. `scm` is sector → de
    SBI-secties uit de koppeltabel (`sector_sbi_mapping`, #1225); `kantelend` de sectoren uit _match_kantelend."""
    if not sum(gps.values()) or not sum(vacatures_per_sector.values()):
        return _MATCH_GEEN_VACATURES
    if not scm.get(sector):
        return _MATCH_GEEN_KOPPELING
    if sector not in vacatures_per_sector:
        return _MATCH_GEEN_GEGEVENS
    if gps[sector] < _MATCH_MIN_GEDIPLOMEERDEN:
        return _MATCH_TE_WEINIG
    if sector in kantelend:
        return _MATCH_KANTELT
    return None


def _match_kantelend(
    gps: dict[str, int], vacatures_per_sector: dict[str, int], onderdrukt: dict[str, int], n_jaren: int
) -> set[str]:
    """De sectoren waarvan het label verandert als elke onderdrukte diplomacel 1 telt in plaats van 0 (#1343).

    DUO publiceert aantallen van 1 tot en met 4 niet; de som telt zo'n cel als 0 (_gemiddeld_per_sector). De tweede
    berekening telt bij elke sector tegelijk `onderdrukt[s] / n_jaren` op, dus ook in de noemer van het diploma-aandeel.
    Een sector waarvan het label tussen de twee verschilt, hangt af van wat DUO niet publiceert. Zonder onderdrukte cel
    in de sectoren met vacatures (de noemer) verandert er niets."""
    if not n_jaren or not any(onderdrukt.get(sector) for sector in vacatures_per_sector):
        return set()
    hoog = {sector: n + onderdrukt.get(sector, 0) / n_jaren for sector, n in gps.items()}
    laag, met_een = _aandelen(gps, vacatures_per_sector), _aandelen(hoog, vacatures_per_sector)
    return {s for s, a in laag.items() if s in met_een and _match_label(*a) != _match_label(*met_een[s])}


def _match_aandelen(
    gps: dict[str, int],
    vacatures_per_sector: dict[str, int],
    scm: dict[str, list[str]],
    onderdrukt: dict[str, int] | None = None,
    n_jaren: int = 0,
) -> dict[str, tuple[float, float] | None]:
    """Per sector (diploma-aandeel, vacature-aandeel).

    De noemer van beide aandelen is dezelfde verzameling sectoren: de sectoren van de instelling in
    `vacatures_per_sector`. Het diploma-aandeel deelt door de gediplomeerden van die sectoren, het vacature-aandeel door
    hun vacatures. Een sector zonder bedrijfstak in de koppeltabel (Entree) of zonder cijfer van CBS staat niet in
    `vacatures_per_sector` en telt dus in geen van beide noemers mee; tot #1338 telde hij wel in de diploma-noemer, wat
    elke andere sector naar schaarste schoof. De vacatures per sector zijn gewogen (een bedrijfstak bij meer sectoren
    telt naar rato), dus beide aandelen tellen over die sectoren op tot 1.

    Een sector met een reden uit _match_reden krijgt None: zonder bedrijfstak in de koppeltabel, zonder cijfer van
    CBS, zonder vacatures, met minder dan _MATCH_MIN_GEDIPLOMEERDEN gediplomeerden (#952), of met een label dat kantelt
    als elke onderdrukte diplomacel 1 telt (`onderdrukt` per sector over `n_jaren` diplomajaren, _match_kantelend).
    Zo'n sector telt wel mee in beide noemers: de aandelen van de andere veranderen niet.
    """
    kantelend = _match_kantelend(gps, vacatures_per_sector, onderdrukt or {}, n_jaren)
    aandelen = _aandelen(gps, vacatures_per_sector)
    return {
        sector: None if _match_reden(sector, gps, vacatures_per_sector, scm, kantelend) else aandelen[sector]
        for sector in gps
    }


def _aandelen(gps: Mapping[str, float], vacatures_per_sector: dict[str, int]) -> dict[str, tuple[float, float]]:
    """(diploma-aandeel, vacature-aandeel) voor elke sector in `vacatures_per_sector`, beide over die sectoren; leeg
    zonder gediplomeerden of zonder vacatures daarin."""
    totaal_dipl = sum(gps.get(sector, 0) for sector in vacatures_per_sector)
    totaal_vac = sum(vacatures_per_sector.values())
    if not totaal_dipl or not totaal_vac:
        return {}
    return {sector: (gps.get(sector, 0) / totaal_dipl, n / totaal_vac) for sector, n in vacatures_per_sector.items()}


def _match_weggelaten(
    gps: dict[str, int],
    vacatures_per_sector: dict[str, int],
    scm: dict[str, list[str]],
    onderdrukt: dict[str, int] | None = None,
    n_jaren: int = 0,
) -> dict[str, str]:
    """{sector: reden} voor elke sector zonder label en verhouding, zodat het dashboard hem noemt in plaats van hem
    stil weg te laten (#952). `onderdrukt` en `n_jaren` zoals bij _match_aandelen."""
    kantelend = _match_kantelend(gps, vacatures_per_sector, onderdrukt or {}, n_jaren)
    redenen = {sector: _match_reden(sector, gps, vacatures_per_sector, scm, kantelend) for sector in gps}
    return {sector: reden for sector, reden in redenen.items() if reden}


def _match_scores(
    gps: dict[str, int],
    vacatures_per_sector: dict[str, int],
    scm: dict[str, list[str]],
    onderdrukt: dict[str, int] | None = None,
    n_jaren: int = 0,
) -> dict[str, str | None]:
    """Per sector het label van _match_label; None waar _match_aandelen geen aandelen heeft."""
    aandelen = _match_aandelen(gps, vacatures_per_sector, scm, onderdrukt, n_jaren)
    return {sector: _match_label(*a) if a else None for sector, a in aandelen.items()}


def _match_verhoudingen(
    gps: dict[str, int],
    vacatures_per_sector: dict[str, int],
    scm: dict[str, list[str]],
    onderdrukt: dict[str, int] | None = None,
    n_jaren: int = 0,
) -> dict[str, float | None]:
    """Per sector het vacature-aandeel gedeeld door het diploma-aandeel, op twee decimalen: de lengte van de staaf in
    de staafgrafiek van de match (#949). Boven _MATCH_DREMPEL is het schaarste, onder 1 / _MATCH_DREMPEL overaanbod.
    None waar er geen aandelen zijn, of geen gediplomeerden (een deling door 0)."""
    aandelen = _match_aandelen(gps, vacatures_per_sector, scm, onderdrukt, n_jaren)
    return {sector: round(a[1] / a[0], 2) if a and a[0] else None for sector, a in aandelen.items()}
