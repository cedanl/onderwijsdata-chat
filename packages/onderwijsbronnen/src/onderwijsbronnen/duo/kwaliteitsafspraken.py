"""Indicatoren van de Kwaliteitsafspraken mbo 2024-2027 per mbo-instelling, uit één xlsx van DUO.

    from onderwijsbronnen.duo import kwaliteitsafspraken as ka

    k = ka.laad()                  # de nieuwste levering (2026: peildatum 1 oktober 2025, gepubliceerd 4 juni 2026)
    per_indicator = k.van("25LH")  # per indicator de rijen van één instelling (BRIN)

DUO publiceert per levering één bestand (`kwaliteitsafspraken-mbo-2024-2027-2026.xlsx`, 5,3 MB) met negentien
tabbladen. Wat hier staat en waarom:

- **Levering.** De indexpagina noemt de leveringen met hun eigen pagina (`kwaliteitsafspraken-2024-2027-l2026.jsp`);
  de nieuwste wint. Die pagina noemt het bestand met peildatum en publicatiedatum. Een vervallen bestand geeft bij DUO
  HTTP 200 met een HTML-pagina (soft 404): alleen een antwoord dat geen tekst is en met de zip-handtekening begint,
  telt als bestand.
- **Zes tabbladen, elk een eigen parser** (`TABBLADEN`): vsv per leerweg en niveau (5), studiesucces in het hbo van
  mbo-doorstromers (6), werk verwant aan de opleiding (7, CBS), arbeidsmarktrendement (8, CBS), startersresultaat (9)
  en practoraten (11). De koppen staan over meerdere regels; elke parser eist de koppen die hij leest, letterlijk, en
  weigert (`KwaliteitsafsprakenAfwijkend`) in plaats van te gokken. De rest wordt niet gelezen (`NIET_GELEZEN`), ook de
  JOB-monitor niet: dat zijn enquêtecijfers van JOB met eigen voorwaarden, en hergebruik is niet bevestigd.
- **Onderdrukt blijft onderdrukt.** Een cel zonder getal wordt een `Markering` met code en reden (`MARKERINGEN`), nooit
  0 of een kale None. In tabel 8 zet CBS/OCW een percentage op 0 als het op minder dan 10 personen rust: daar is een 0
  geen getal maar een markering. Deze module telt, middelt en verschilt niets.
- **Percentages** staan in procenten (tabel 5 en 9 geven een fractie; die wordt ×100, op één decimaal).

De openpyxl-lezer leest in read-only-modus; `reset_dimensions()` voorkomt dat een te kleine bladdimensie kolommen laat
wegvallen, zoals bij de financiële verantwoording.
"""

from __future__ import annotations

import io
import math
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

import httpx

BASIS = "https://duo.nl"
INDEX = f"{BASIS}/open_onderwijsdata/middelbaar-beroepsonderwijs/kwaliteitsafspraken/index.jsp"
TITEL = "Kwaliteitsafspraken mbo 2024-2027"
SCOPE = "mbo"
# De levering waarvan de kopregels zijn nagekeken; een nieuwere levering leest de code ook, maar de broncontrole
# (scripts/bronping.py) meldt haar, zodat iemand de kopregels en definities naloopt.
BEKENDE_LEVERING = 2026
BEKEND_BESTAND = "kwaliteitsafspraken-mbo-2024-2027-2026.xlsx"
_HEADERS = {"User-Agent": "onderwijsbronnen (https://github.com/cedanl/onderwijsdata-chat)"}
_TIMEOUT_S = 60

_LEVERINGSPAGINA = re.compile(
    r"/open_onderwijsdata/middelbaar-beroepsonderwijs/kwaliteitsafspraken/kwaliteitsafspraken-2024-2027-l(20\d\d)\.jsp"
)
_BESTAND = re.compile(r'href="(/open_onderwijsdata/images/kwaliteitsafspraken-mbo-2024-2027-(20\d\d)\.xlsx)"')
# Na de link volgen in dezelfde tabelrij de cellen peildatum en publicatiedatum ("1 oktober 2025").
_CEL = re.compile(r"<td[^>]*>\s*([^<]*?)\s*</td>")
_DATUM = re.compile(r"(\d{1,2}) ([a-z]+) (20\d{2})")
_MAANDEN = ("januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober",
            "november", "december")  # fmt: skip
_RIJBREEDTE = 400

_BRIN = re.compile(r"\d\d[A-Z]{2}")
_SCHOOLJAAR = re.compile(r"(20\d\d)/'(\d\d)(\*?)")
_LANDELIJK = frozenset({"totaal", "mbo totaal"})


class KwaliteitsafsprakenOnbereikbaar(RuntimeError):
    """De pagina of het bestand is niet op te halen: een HTTP-fout, of een soft 404 (HTML in plaats van xlsx)."""


class KwaliteitsafsprakenAfwijkend(RuntimeError):
    """De pagina of het bestand wijkt af van de bekende opbouw: de code weigert in plaats van te gokken."""


# ── metadata ──────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Markering:
    """Een cel zonder getal: wat DUO of CBS er schreef (`code`) en waarom er geen getal staat."""

    code: str
    reden: str
    onderdrukt: bool  # door de bron onderdrukt (privacy, kleine aantallen) of alleen niet beschikbaar

    def __str__(self) -> str:
        return self.code


MARKERINGEN: dict[str, Markering] = {
    m.code: m
    for m in (
        Markering("<5", "onderdrukt: minder dan 5", True),
        Markering("verborgen", "onderdrukt: verborgen, zodat een cel met minder dan 5 niet terug te rekenen is", True),
        Markering(".", "onderdrukt: het afgeronde aantal met succes is 0, DUO geeft geen percentage", True),
        Markering("op 0 gezet", "onderdrukt: CBS/OCW zet een percentage op 0 als het op minder dan 10 personen rust", True),
        Markering("NA", "geen cijfer: niet beschikbaar in de bron", False),
        Markering("leeg", "geen cijfer: de cel is leeg in de bron", False),
    )
}
_LEEG = MARKERINGEN["leeg"]
Waarde = float | int | Markering

ONDERDRUKKINGSREGEL = (
    'Aantallen onder 5 zijn door DUO onderdrukt ("<5"); een subtotaal waaruit zo\'n cel terug te rekenen is, is '
    'verborgen ("verborgen"). In tabel 6 en 8 zijn aantallen afgerond op tientallen en de percentages berekend op niet '
    "afgeronde aantallen. In tabel 8 zet CBS/OCW een percentage op 0 als het op minder dan 10 personen rust. Een "
    "onderdrukte cel blijft een markering: nooit 0, en ze telt niet mee in een som, gemiddelde of verschil."
)
KANTTEKENING_VSV = (
    "Dit is de vsv-definitie van DUO voor de kwaliteitsafspraken mbo: vsv'ers van 12 tot 23 jaar, als aandeel van de "
    "mbo-studenten die aan het begin van het studiejaar ingeschreven staan, met fusies met terugwerkende kracht "
    "verwerkt. Die wijkt af van het vsv-cijfer van CBS (85368NED) en van de vsv-tabellen van CBS (71291ned-71294ned), "
    "en van de nieuwe vsv'ers van het jaardocument (get_mbo_indicatoren): andere populatie en telling. Vergelijk ze "
    "niet zonder deze kanttekening."
)


@dataclass(frozen=True)
class Indicator:
    """Eén indicator: het tabblad, de herkomst en de definitie met teller, noemer, cohort en peiljaar."""

    sleutel: str
    naam: str
    tabblad: str
    herkomst: str
    definitie: str
    teller: str
    noemer: str
    cohort: str
    peiljaar: str
    hoofdmaat: str
    maten: dict[str, str]  # maat → omschrijving met eenheid
    kanttekening: str | None = None


INDICATOREN: tuple[Indicator, ...] = (
    Indicator(
        "vsv",
        "Voortijdig schoolverlaten per leerweg en niveau",
        "Tabel 5 vsv",
        "DUO",
        "Aandeel vsv'ers: jongeren van 12 tot 23 jaar die zonder startkwalificatie het onderwijs verlaten, als "
        "percentage van de studenten die aan het begin van het studiejaar ingeschreven staan.",
        "vsv'ers die in studiejaar t/t+1 in het mbo ingeschreven stonden",
        "populatie vsv: mbo'ers die in studiejaar t/t+1 ingeschreven stonden en meetellen voor het aandeel vsv",
        "studiejaar t/t+1, per leerweg (bol, bbl, examendeelnemer) en niveau",
        "peildatum 1 oktober van jaar t; het laatste studiejaar is voorlopig",
        "aandeel_procent",
        {"aandeel_procent": "aandeel vsv'ers, procent", "vsv_ers": "aantal vsv'ers", "populatie": "populatie vsv"},
        KANTTEKENING_VSV,
    ),
    Indicator(
        "hbo_studiesucces",
        "Studiesucces in het hbo van mbo-doorstromers",
        "Tabel 6 studiesucces in het hbo",
        "DUO",
        "Aandeel van de mbo-4-gediplomeerden dat doorstroomt naar het hbo en na het eerste hbo-jaar nog in het hoger "
        "onderwijs staat ingeschreven of een bachelordiploma haalde.",
        "doorstromers die in het studiejaar daarna nog in het hoger onderwijs (hbo of wo) staan ingeschreven of een "
        "bachelordiploma haalden",
        "mbo-4-gediplomeerden die in het studiejaar na hun diploma in het hbo staan ingeschreven en niet meer in het mbo "
        "(doorstromers naar het hbo)",
        "mbo-diplomajaar: het jaar is het studiejaar waarin het mbo-diploma is behaald; alleen niveau 4",
        "peildatum 1 oktober; het laatste cohort is voorlopig. Aantallen afgerond op tientallen, het percentage "
        "berekend op niet-afgeronde aantallen",
        "aandeel_procent",
        {
            "aandeel_procent": "percentage van het cohort met succes na het eerste hbo-jaar",
            "doorstromers": "doorstromers naar het hbo, afgerond op tientallen",
            "met_succes": "waarvan met succes na het eerste hbo-jaar, afgerond op tientallen",
        },
    ),
    Indicator(
        "werk_verwant",
        "Werk verwant aan de opleiding (12 uur of meer)",
        "Tabel 7 werk verwant opleiding",
        "CBS/OCW, schoolverlatersonderzoek (SVO)",
        "Aandeel van de werkende mbo-gediplomeerden (12 uur of meer per week) met werk in een richting gelijk of verwant "
        "aan de opleiding; een schatting uit het schoolverlatersonderzoek van CBS, met betrouwbaarheidsinterval.",
        "werkende mbo-gediplomeerden (12 uur of meer per week) met werk in een richting gelijk of verwant aan de "
        "opleiding",
        "werkende mbo-gediplomeerden (12 uur of meer per week) uit het schoolverlatersonderzoek",
        "gediplomeerden van twee studiejaren eerder: meetjaar 2021 is diplomajaar 2019/'20, 2024 is 2022/'23",
        "het meetjaar van het schoolverlatersonderzoek",
        "aandeel_procent",
        {
            "aandeel_procent": "richting gelijk of verwant aan de opleiding, procent",
            "ondergrens": "ondergrens van het betrouwbaarheidsinterval, procent",
            "bovengrens": "bovengrens van het betrouwbaarheidsinterval, procent",
        },
    ),
    Indicator(
        "arbeidsmarktrendement",
        "Arbeidsmarktrendement: werknemer 12 uur of meer een jaar na uitstroom",
        "Tabel 8 arbeidsmarktrendement",
        "CBS, bewerking OCW",
        "Aandeel van de mbo-uitstromers (met of zonder diploma) dat een jaar na uitstroom 12 uur of meer per week werkt "
        "als werknemer.",
        "uitstromers die op het peilmoment 12 uur of meer per week werken als werknemer",
        "uitstromers uit het bekostigd mbo, met of zonder diploma",
        "uitstroomjaar (studiejaar), per opleiding, leerweg en niveau",
        "een jaar na uitstroom. Aantallen afgerond op tientallen, het percentage berekend op niet-afgeronde aantallen; "
        "een percentage op minder dan 10 personen staat op 0 (hier een markering)",
        "aandeel_procent",
        {
            "aandeel_procent": "aandeel werknemer 12 uur of meer per week, procent",
            "uitstromers": "uitstromers, afgerond op tientallen",
            "werknemers": "werknemer 12 uur of meer per week, afgerond op tientallen",
        },
    ),
    Indicator(
        "startersresultaat",
        "Startersresultaat: succes van eerstejaars",
        "Tabel 9 startersresultaat",
        "DUO",
        "Aandeel eerstejaars dat een jaar later nog bij dezelfde instelling studeert of de instelling met een diploma "
        "heeft verlaten.",
        "eerstejaars die een jaar later nog bij dezelfde instelling studeren of er met een diploma vertrokken",
        "eerstejaars (instromers) van de instelling",
        "startjaar van de eerstejaars (studiejaar), per opleiding en niveau",
        "peildatum 1 oktober; het laatste cohort is voorlopig",
        "aandeel_procent",
        {
            "aandeel_procent": "aandeel instromers met studiesucces, procent",
            "instromers": "instromers",
            "met_succes": "waarvan met studiesucces een jaar later",
        },
    ),
    Indicator(
        "practoraten",
        "Practoraten, lopend en in oprichting",
        "Tabel 11 practoraten",
        "Stichting Practoraten, bewerking OCW",
        "Aantal practoraten van de instelling, lopend en in oprichting; een practoraat met meer instellingen telt bij "
        "elk van hen.",
        "practoraten van de instelling (lopend, in oprichting)",
        "geen: een aantal, geen aandeel",
        "stand op één moment",
        "de maand in de tabeltitel (levering 2026: februari 2026)",
        "lopend",
        {"lopend": "lopende practoraten", "in_oprichting": "practoraten in oprichting"},
    ),
)
INDICATOR: dict[str, Indicator] = {i.sleutel: i for i in INDICATOREN}
TABBLADEN: dict[str, str] = {i.tabblad: i.sleutel for i in INDICATOREN}
_VAST = frozenset({"Voorblad", "Inhoudsopgave", "Toelichting"})
# De tabbladen die de code niet leest, met de reden (docs/databronnen.md noemt ze ook).
NIET_GELEZEN: dict[str, str] = {
    "Tabel 1 gediplomeerde studenten": "aantallen gediplomeerden; die staan ook in de DUO-datasets van de chat",
    "Tabel 2 instromers en switchers": "aantallen instromers en switchers; die staan ook in de DUO-datasets van de chat",
    "Tabel 3a exam. niveau rek. oud": "examenniveau rekenen: buiten de scope van deze tool",
    "Tabel 3b exam. niv. Rek. nieuw": "examenniveau rekenen: buiten de scope van deze tool",
    "Tabel 3c examenniveau NL IE": "examenniveau Nederlands: buiten de scope van deze tool",
    "Tabel 3d examenniveau NL CE": "examenniveau Nederlands: buiten de scope van deze tool",
    "Tabel 4a personeel in L-schalen": "personeel: buiten de scope van deze tool",
    "Tabel 4b MBO-instructeurs": "personeel: buiten de scope van deze tool",
    "Tabel 10 JOB-monitor": "enquêtecijfers van JOB met eigen voorwaarden; hergebruik is niet bevestigd",
    "Tabel 10a JOB-monitor": "enquêtecijfers van JOB met eigen voorwaarden; hergebruik is niet bevestigd",
}


# ── de levering ───────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Levering:
    jaar: int
    pagina: str  # de leveringspagina
    url: str  # het xlsx-bestand
    peildatum: str | None  # zoals DUO hem schrijft: 1 oktober 2025
    publicatiedatum: str | None  # 4 juni 2026

    @property
    def bestand(self) -> str:
        return self.url.rsplit("/", 1)[-1]


def datum(tekst: str | None) -> str | None:
    """`1 oktober 2025` → `01-10-2025`; None als het geen Nederlandse datum is."""
    m = _DATUM.fullmatch(tekst or "")
    if m is None or m[2] not in _MAANDEN:
        return None
    return f"{int(m[1]):02d}-{_MAANDEN.index(m[2]) + 1:02d}-{m[3]}"


def lees_index(pagina: str) -> tuple[int, str]:
    """Het jaar en de URL van de nieuwste levering van 2024-2027 op de indexpagina."""
    leveringen = sorted({(int(m[1]), m[0]) for m in _LEVERINGSPAGINA.finditer(pagina)})
    if not leveringen:
        raise KwaliteitsafsprakenOnbereikbaar("de pagina van DUO noemt geen levering van de kwaliteitsafspraken 2024-2027")
    jaar, pad = leveringen[-1]
    return jaar, BASIS + pad


def lees_leveringspagina(pagina: str, jaar: int, url: str) -> Levering:
    """Het bestand van de levering met peil- en publicatiedatum uit dezelfde tabelrij."""
    treffers = [m for m in _BESTAND.finditer(pagina)]
    if not treffers:
        raise KwaliteitsafsprakenOnbereikbaar(f"de leveringspagina {jaar} noemt geen xlsx-bestand")
    if len(treffers) > 1 or int(treffers[0][2]) != jaar:
        namen = sorted(m[1].rsplit("/", 1)[-1] for m in treffers)
        raise KwaliteitsafsprakenAfwijkend(f"de leveringspagina {jaar} noemt onverwachte bestanden: {namen}")
    m = treffers[0]
    cellen = [c for c in _CEL.findall(pagina, m.end(), m.end() + _RIJBREEDTE) if _DATUM.fullmatch(c)]
    return Levering(
        jaar=jaar,
        pagina=url,
        url=BASIS + m[1],
        peildatum=cellen[0] if cellen else None,
        publicatiedatum=cellen[1] if len(cellen) > 1 else None,
    )


Haler = Callable[[str], tuple[bytes, str]]  # URL → (inhoud, content-type)


def haal(url: str) -> tuple[bytes, str]:
    """De standaard-haler: één GET met timeout en herkenbare naam, redirects gevolgd."""
    antwoord = httpx.get(url, headers=_HEADERS, timeout=_TIMEOUT_S, follow_redirects=True)
    antwoord.raise_for_status()
    return antwoord.content, antwoord.headers.get("content-type", "")


def _veilig(haler: Haler, url: str) -> tuple[bytes, str]:
    try:
        return haler(url)
    except httpx.HTTPError as e:
        raise KwaliteitsafsprakenOnbereikbaar(f"DUO antwoordde niet ({type(e).__name__})") from e


def xlsx(inhoud: bytes, soort: str, url: str) -> bytes:
    """De inhoud als het een xlsx-bestand is; een HTML-pagina met HTTP 200 (soft 404) is onbereikbaar."""
    if soort.startswith("text/") or not inhoud.startswith(b"PK"):
        raise KwaliteitsafsprakenOnbereikbaar(
            f"DUO gaf geen xlsx-bestand maar {soort or 'onbekende inhoud'} voor {url.rsplit('/', 1)[-1]} (soft 404?)"
        )
    return inhoud


# ── de rijen ──────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Rij:
    """Eén rij van één instelling in één tabblad."""

    instellingscode: str
    instelling: str  # zoals in het tabblad; een BRIN kan per tabblad of jaar onder een andere naam staan
    indeling: tuple[tuple[str, str], ...]  # (dimensie, waarde), zoals in het tabblad
    soort: str  # instelling (alles totaal), deeltotaal (een deel totaal) of detail
    waarden: dict[str, dict[str, Waarde]]  # maat → periode → waarde of markering
    opmerking: str | None = None


@dataclass(frozen=True)
class Tabel:
    indicator: str
    titel: str  # de titel in het tabblad, met de periode
    perioden: tuple[str, ...]
    voorlopig: tuple[str, ...]
    rijen: tuple[Rij, ...]


@dataclass(frozen=True)
class Kwaliteitsafspraken:
    levering: Levering
    tabellen: dict[str, Tabel]  # indicator → tabel
    onbekende_tabbladen: tuple[str, ...] = field(default=())

    def van(self, instellingscode: str) -> dict[str, list[Rij]]:
        """Per indicator de rijen van één instelling (BRIN), in de volgorde van het tabblad; een indicator zonder rij
        voor deze instelling staat er niet in."""
        code = str(instellingscode or "").strip().upper()
        uit: dict[str, list[Rij]] = {}
        for sleutel, tabel in self.tabellen.items():
            if rijen := [r for r in tabel.rijen if r.instellingscode == code]:
                uit[sleutel] = rijen
        return uit

    def instellingen(self) -> dict[str, set[str]]:
        """Elke BRIN in het bestand met de namen waaronder hij staat."""
        uit: dict[str, set[str]] = {}
        for tabel in self.tabellen.values():
            for r in tabel.rijen:
                uit.setdefault(r.instellingscode, set()).add(r.instelling)
        return uit


def _tekst(waarde) -> str:
    if waarde is None:
        return ""
    if isinstance(waarde, float) and waarde.is_integer():
        waarde = int(waarde)
    return " ".join(str(waarde).split())


def _cel(rijen: list[tuple], rij: int, kolom: int) -> str:
    r = rijen[rij] if rij < len(rijen) else ()
    return _tekst(r[kolom]) if kolom < len(r) else ""


def _eis(rijen: list[tuple], tabblad: str, rij: int, kolom: int, verwacht: str) -> None:
    """Rij en kolom tellen vanaf 0; de melding noemt ze zoals Excel (vanaf 1)."""
    if (gevonden := _cel(rijen, rij, kolom)) != verwacht:
        raise KwaliteitsafsprakenAfwijkend(
            f"{tabblad}: rij {rij + 1}, kolom {kolom + 1} is {gevonden!r}, verwacht {verwacht!r}"
        )


def _eis_begin(rijen: list[tuple], tabblad: str, rij: int, begin: str) -> str:
    if not (tekst := _cel(rijen, rij, 0)).startswith(begin):
        raise KwaliteitsafsprakenAfwijkend(f"{tabblad}: rij {rij + 1} begint niet met {begin!r} maar is {tekst!r}")
    return tekst


def _periode(kop: str) -> tuple[str, bool] | None:
    """`2023/'24*` → (`2023/24`, voorlopig); `2021` → (`2021`, False); None als het geen periode is."""
    if re.fullmatch(r"20\d\d", kop):
        return kop, False
    m = _SCHOOLJAAR.fullmatch(kop)
    if m is None or int(m[2]) != (int(m[1]) + 1) % 100:
        return None
    return f"{m[1]}/{m[2]}", bool(m[3])


def _perioden(rijen: list[tuple], tabblad: str, rij: int, begin: int) -> tuple[list[str], list[str]]:
    """De periodes in de koprij vanaf `begin` tot de eerste lege cel, en welke daarvan voorlopig zijn."""
    perioden: list[str] = []
    voorlopig: list[str] = []
    kolom = begin
    while kop := _cel(rijen, rij, kolom):
        gelezen = _periode(kop)
        if gelezen is None:
            raise KwaliteitsafsprakenAfwijkend(f"{tabblad}: rij {rij + 1}, kolom {kolom + 1} is geen periode: {kop!r}")
        perioden.append(gelezen[0])
        if gelezen[1]:
            voorlopig.append(gelezen[0])
        kolom += 1
    if not perioden:
        raise KwaliteitsafsprakenAfwijkend(f"{tabblad}: geen periodes in rij {rij + 1} vanaf kolom {begin + 1}")
    return perioden, voorlopig


def _blokken(
    rijen: list[tuple], tabblad: str, koppen: dict[int, tuple[str, str]], jaarrij: int
) -> tuple[list[str], list[str], dict[str, list[int]]]:
    """De maten van een tabblad met elk een blok periodes onder een eigen kop: per maat de kolommen, en de periodes
    (in elk blok dezelfde)."""
    gezien: tuple[list[str], list[str]] | None = None
    kolommen: dict[str, list[int]] = {}
    for kolom, (kop, maat) in koppen.items():
        perioden = _perioden(rijen, tabblad, jaarrij, kolom)
        if gezien is not None and perioden != gezien:
            raise KwaliteitsafsprakenAfwijkend(f"{tabblad}: de blokken hebben niet dezelfde periodes")
        gezien = perioden
        kolommen[maat] = list(range(kolom, kolom + len(perioden[0])))
    assert gezien is not None
    return gezien[0], gezien[1], kolommen


def _getal(waarde, tabblad: str, toegestaan: frozenset[str]) -> Waarde:
    """Een cel als getal of markering; een onbekende tekst is een weigering."""
    if waarde is None or (isinstance(waarde, str) and not waarde.strip()):
        return _LEEG
    if isinstance(waarde, str):
        tekst = waarde.strip()
        if tekst in toegestaan:
            return MARKERINGEN[tekst]
        try:
            waarde = float(tekst)
        except ValueError:
            raise KwaliteitsafsprakenAfwijkend(f"{tabblad}: onbekende waarde {tekst!r} in een cijfercel") from None
    if isinstance(waarde, bool) or not isinstance(waarde, int | float) or math.isnan(waarde):
        raise KwaliteitsafsprakenAfwijkend(f"{tabblad}: geen getal maar {waarde!r}")
    return waarde


def _aantal(waarde, tabblad: str, toegestaan: frozenset[str]) -> Waarde:
    getal = _getal(waarde, tabblad, toegestaan)
    if isinstance(getal, Markering):
        return getal
    if getal < 0 or not float(getal).is_integer():
        raise KwaliteitsafsprakenAfwijkend(f"{tabblad}: aantal {getal!r} is geen geheel getal van 0 of meer")
    return int(getal)


def _procent(waarde, tabblad: str, toegestaan: frozenset[str], fractie: bool = False) -> Waarde:
    """Een percentage op één decimaal; een fractie (tabel 5 en 9) eerst ×100. Buiten 0-100 is een weigering."""
    getal = _getal(waarde, tabblad, toegestaan)
    if isinstance(getal, Markering):
        return getal
    if fractie and getal > 1:
        raise KwaliteitsafsprakenAfwijkend(f"{tabblad}: fractie {getal!r} is groter dan 1")
    procent = Decimal(repr(float(getal))) * (100 if fractie else 1)
    if not 0 <= procent <= 100:
        raise KwaliteitsafsprakenAfwijkend(f"{tabblad}: percentage {getal!r} ligt niet tussen 0 en 100")
    return float(procent.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _soort(indeling: Iterable[str]) -> str:
    totaal = [w.casefold() == "totaal" for w in indeling]
    return "instelling" if all(totaal) else "deeltotaal" if any(totaal) else "detail"


def _datarijen(
    rijen: list[tuple], tabblad: str, start: int, cijferkolommen: list[int], geen_instelling: frozenset[str] = frozenset()
) -> Iterable[tuple]:
    """De rijen van instellingen vanaf `start`. Landelijke totalen, lege rijen, voetnoten en rijen met een code uit
    `geen_instelling` vallen af; een andere rij met cijfers is een weigering."""
    for i in range(start, len(rijen)):
        # Een rij kan korter zijn dan de kop (openpyxl laat lege cellen aan het eind weg): aanvullen tot de kop.
        rij = tuple(rijen[i]) + (None,) * (max(len(rijen[start - 1]), *cijferkolommen) + 1 - len(rijen[i]))
        code = _tekst(rij[0]) if rij else ""
        if _BRIN.fullmatch(code):
            yield rij
        elif code.casefold() in _LANDELIJK or code in geen_instelling:
            continue
        elif any(_tekst(rij[k]) for k in cijferkolommen):
            raise KwaliteitsafsprakenAfwijkend(f"{tabblad}: rij {i + 1} heeft cijfers maar geen instellingscode ({code!r})")


def _waarden(rij: tuple, kolommen: dict[str, list[int]], perioden: list[str], lees) -> dict[str, dict[str, Waarde]]:
    return {maat: {p: lees(maat, rij[k]) for p, k in zip(perioden, ks, strict=True)} for maat, ks in kolommen.items()}


def _tabel(indicator: str, titel: str, perioden, voorlopig, rijen: list[Rij]) -> Tabel:
    if not rijen:
        raise KwaliteitsafsprakenAfwijkend(f"{INDICATOR[indicator].tabblad}: geen enkele rij van een instelling")
    return Tabel(indicator, titel, tuple(perioden), tuple(voorlopig), tuple(rijen))


# ── per tabblad een eigen parser ──────────────────────────────────────────────────────────────────────────────────


def _lees_vsv(rijen: list[tuple]) -> Tabel:
    """Tabel 5: drie blokken (populatie, aantal, aandeel als fractie) met elk vijf studiejaren; rij 7 de sleutels."""
    blad = INDICATOR["vsv"].tabblad
    _eis(rijen, blad, 0, 0, "Tabel 5.")
    titel = _eis_begin(rijen, blad, 1, "Voortijdig schoolverlaten per instelling leerweg en niveau")
    for kolom, kop in enumerate(("instellingscode", "instelling", "leerweg", "niveau")):
        _eis(rijen, blad, 6, kolom, kop)
    koppen = {5: ("Populatie VSV", "populatie"), 11: ("Aantal VSV'ers", "vsv_ers"), 17: ("Aandeel VSV'ers", "aandeel_procent")}
    for kolom, (kop, _) in koppen.items():
        _eis(rijen, blad, 3, kolom, kop)
    perioden, voorlopig, kolommen = _blokken(rijen, blad, koppen, 4)
    toegestaan = frozenset({"<5", "verborgen"})

    def lees(maat, waarde):
        if maat == "aandeel_procent":
            return _procent(waarde, blad, toegestaan, fractie=True)
        return _aantal(waarde, blad, toegestaan)

    uit = []
    for rij in _datarijen(rijen, blad, 7, [k for ks in kolommen.values() for k in ks]):
        indeling = (("leerweg", _tekst(rij[2])), ("niveau", _tekst(rij[3])))
        uit.append(
            Rij(_tekst(rij[0]), _tekst(rij[1]), indeling, _soort(w for _, w in indeling),
                _waarden(rij, kolommen, perioden, lees))
        )  # fmt: skip
    return _tabel("vsv", titel, perioden, voorlopig, uit)


def _lees_hbo_studiesucces(rijen: list[tuple]) -> Tabel:
    """Tabel 6: doorstromers, met succes (afgerond op tientallen) en het percentage; rij 8 de sleutels, rij 6 de
    cohorten (mbo-diplomajaar). `NA` is geen cijfer, `.` een percentage dat DUO niet geeft (succes afgerond 0)."""
    blad = INDICATOR["hbo_studiesucces"].tabblad
    _eis(rijen, blad, 0, 0, "Tabel 6.")
    titel = _eis_begin(rijen, blad, 1, "Studiesucces in het hbo van mbo-doorstromers")
    sleutels = ("instellingscode", "instelling", "gemeentecode", "gemeente", "hoofdgroepcode", "hoofdgroep",
                "beroepsopleidingcode", "beroepsopleiding", "niveau")  # fmt: skip
    for kolom, kop in enumerate(sleutels):
        _eis(rijen, blad, 7, kolom, kop)
    koppen = {
        10: ("Doorstromers naar hbo1", "doorstromers"),
        16: ("w.v. succes na eerste jaar hbo", "met_succes"),
        22: ("Percentage van het cohort met succes na eerste jaar hbo", "aandeel_procent"),
    }
    for kolom, (kop, _) in koppen.items():
        _eis(rijen, blad, 3, kolom, kop)
    perioden, voorlopig, kolommen = _blokken(rijen, blad, koppen, 5)

    def lees(maat, waarde):
        if maat == "aandeel_procent":
            return _procent(waarde, blad, frozenset({"NA", "."}))
        return _aantal(waarde, blad, frozenset({"NA"}))

    uit = []
    for rij in _datarijen(rijen, blad, 8, [k for ks in kolommen.values() for k in ks]):
        if _tekst(rij[8]) != "4":
            raise KwaliteitsafsprakenAfwijkend(f"{blad}: niveau {_tekst(rij[8])!r}, alleen niveau 4 verwacht")
        indeling = (("hoofdgroep", _tekst(rij[5])), ("opleidingscode", _tekst(rij[6])), ("opleiding", _tekst(rij[7])),
                    ("niveau", "4"))  # fmt: skip
        uit.append(
            Rij(_tekst(rij[0]), _tekst(rij[1]), indeling, _soort((_tekst(rij[4]), _tekst(rij[6]))),
                _waarden(rij, kolommen, perioden, lees))
        )  # fmt: skip
    return _tabel("hbo_studiesucces", titel, perioden, voorlopig, uit)


def _lees_werk_verwant(rijen: list[tuple]) -> Tabel:
    """Tabel 7 (CBS): per meetjaar een blok van vier kolommen: percentage, ondergrens en bovengrens van het
    betrouwbaarheidsinterval, en een lege kolom. Het meetjaar staat in rij 4 boven de bovengrens."""
    blad = INDICATOR["werk_verwant"].tabblad
    _eis(rijen, blad, 0, 0, "Tabel 7.")
    titel = _eis_begin(rijen, blad, 1, "Aansluiting opleiding en werk (12u) van mbo-gediplomeerden")
    for kolom, kop in enumerate(("Instellingscode", "Instellingsnaam", "Domein", "Beroepsopleiding")):
        _eis(rijen, blad, 7, kolom, kop)
    perioden: list[str] = []
    kolommen: dict[str, list[int]] = {"aandeel_procent": [], "ondergrens": [], "bovengrens": []}
    kolom = 5
    while _cel(rijen, 3, kolom):
        _eis(rijen, blad, 3, kolom, "richting gelijk of verwant aan opleiding")
        _eis(rijen, blad, 4, kolom + 1, "betrouwbaarheidsinterval")
        _eis(rijen, blad, 5, kolom + 1, "ondergrens")
        _eis(rijen, blad, 5, kolom + 2, "bovengrens")
        jaar = _cel(rijen, 3, kolom + 2)
        if not re.fullmatch(r"20\d\d", jaar) or jaar in perioden:
            raise KwaliteitsafsprakenAfwijkend(f"{blad}: rij 4, kolom {kolom + 3} is geen nieuw meetjaar: {jaar!r}")
        perioden.append(jaar)
        for maat, plus in (("aandeel_procent", 0), ("ondergrens", 1), ("bovengrens", 2)):
            kolommen[maat].append(kolom + plus)
        kolom += 4
    if not perioden:
        raise KwaliteitsafsprakenAfwijkend(f"{blad}: geen meetjaren in rij 4")

    def lees(maat, waarde):
        return _procent(waarde, blad, frozenset())

    uit = []
    for rij in _datarijen(rijen, blad, 8, [k for ks in kolommen.values() for k in ks]):
        indeling = (("domein", _tekst(rij[2])), ("opleiding", _tekst(rij[3])))
        uit.append(
            Rij(_tekst(rij[0]), _tekst(rij[1]), indeling, _soort(w for _, w in indeling),
                _waarden(rij, kolommen, perioden, lees))
        )  # fmt: skip
    return _tabel("werk_verwant", titel, perioden, [], uit)


def _lees_arbeidsmarktrendement(rijen: list[tuple]) -> Tabel:
    """Tabel 8 (CBS, bewerking OCW): uitstromers en werknemers (afgerond op tientallen) en het aandeel in hele
    procenten. Een aandeel 0 is hier geen getal: CBS/OCW zet een percentage op 0 als het op minder dan 10 personen
    rust, en een echte 0 is daar niet van te onderscheiden."""
    blad = INDICATOR["arbeidsmarktrendement"].tabblad
    _eis(rijen, blad, 0, 0, "Tabel 8.")
    titel = _eis_begin(rijen, blad, 1, "Het aandeel uitstromers (gediplomeerd en ongediplomeerd)")
    sleutels = ("Instellingscode", "Instelling", "Hoofdgroep", "Subgroep", "Beroepsopleidingsnaam",
                "Beroepsopleidingscode", "Leerweg", "Niveau")  # fmt: skip
    for kolom, kop in enumerate(sleutels):
        _eis(rijen, blad, 6, kolom, kop)
    koppen = {
        9: ("uitstromers", "uitstromers"),
        15: ("werknemer 12 uur of meer per week", "werknemers"),
        21: ("aandeel (in procenten)", "aandeel_procent"),
    }
    for kolom, (kop, _) in koppen.items():
        _eis(rijen, blad, 3, kolom, kop)
    perioden, voorlopig, kolommen = _blokken(rijen, blad, koppen, 4)

    def lees(maat, waarde):
        if maat != "aandeel_procent":
            return _aantal(waarde, blad, frozenset())
        procent = _procent(waarde, blad, frozenset())
        return MARKERINGEN["op 0 gezet"] if procent == 0 else procent

    uit = []
    for rij in _datarijen(rijen, blad, 7, [k for ks in kolommen.values() for k in ks]):
        indeling = (("hoofdgroep", _tekst(rij[2])), ("subgroep", _tekst(rij[3])), ("opleiding", _tekst(rij[4])),
                    ("opleidingscode", _tekst(rij[5])), ("leerweg", _tekst(rij[6])), ("niveau", _tekst(rij[7])))  # fmt: skip
        soort = _soort(w for d, w in indeling if d != "opleidingscode")
        uit.append(Rij(_tekst(rij[0]), _tekst(rij[1]), indeling, soort, _waarden(rij, kolommen, perioden, lees)))
    return _tabel("arbeidsmarktrendement", titel, perioden, voorlopig, uit)


def _lees_startersresultaat(rijen: list[tuple]) -> Tabel:
    """Tabel 9: instromers, waarvan met studiesucces, en het aandeel als fractie; rij 7 de sleutels."""
    blad = INDICATOR["startersresultaat"].tabblad
    _eis(rijen, blad, 0, 0, "Tabel 9.")
    titel = _eis_begin(rijen, blad, 1, "Succes eerstejaars studenten gestart in")
    sleutels = ("Instellingscode", "Instellingsnaam", "Gemeente", "Hoofdgroepcode", "Hoofdgroepnaam",
                "Beroepsopleidingcode", "Beroepsopleidingnaam", "Niveau")  # fmt: skip
    for kolom, kop in enumerate(sleutels):
        _eis(rijen, blad, 6, kolom, kop)
    koppen = {
        9: ("Instromers", "instromers"),
        15: ("w.v. instromers met studiesucces een jaar later", "met_succes"),
        21: ("Aandeel instromers met studiesucces", "aandeel_procent"),
    }
    for kolom, (kop, _) in koppen.items():
        _eis(rijen, blad, 3, kolom, kop)
    perioden, voorlopig, kolommen = _blokken(rijen, blad, koppen, 4)
    toegestaan = frozenset({"<5", "verborgen"})

    def lees(maat, waarde):
        if maat == "aandeel_procent":
            return _procent(waarde, blad, toegestaan, fractie=True)
        return _aantal(waarde, blad, toegestaan)

    uit = []
    for rij in _datarijen(rijen, blad, 7, [k for ks in kolommen.values() for k in ks]):
        hoofdgroep = _tekst(rij[4]) or _tekst(rij[3])
        indeling = (("hoofdgroep", hoofdgroep), ("opleidingscode", _tekst(rij[5])), ("opleiding", _tekst(rij[6])),
                    ("niveau", _tekst(rij[7])))  # fmt: skip
        soort = _soort((_tekst(rij[3]), _tekst(rij[5]), _tekst(rij[7])))
        uit.append(Rij(_tekst(rij[0]), _tekst(rij[1]), indeling, soort, _waarden(rij, kolommen, perioden, lees)))
    return _tabel("startersresultaat", titel, perioden, voorlopig, uit)


def _lees_practoraten(rijen: list[tuple]) -> Tabel:
    """Tabel 11 (Stichting Practoraten): per instelling het aantal lopende practoraten en in oprichting, op één
    moment (de maand in de titel), met een opmerking over gedeelde practoraten."""
    blad = INDICATOR["practoraten"].tabblad
    _eis(rijen, blad, 0, 0, "Tabel 11.")
    titel = _eis_begin(rijen, blad, 1, "Aantal practoraten, lopend en in oprichting per instelling")
    m = re.search(r"per ([a-z]+ 20\d\d)$", titel)
    if m is None:
        raise KwaliteitsafsprakenAfwijkend(f"{blad}: de titel noemt geen peilmaand: {titel!r}")
    for kolom, kop in enumerate(("Instellingscode", "Naam instelling", "lopend", "in oprichting", "opmerking")):
        _eis(rijen, blad, 3, kolom, kop)
    periode = m[1]
    uit = []
    # `nvt`: een organisatie die geen mbo-instelling is (Federatie Christelijk MBO, CIOSNL).
    for rij in _datarijen(rijen, blad, 4, [2, 3], frozenset({"nvt"})):
        waarden = {
            "lopend": {periode: _aantal(rij[2], blad, frozenset())},
            "in_oprichting": {periode: _aantal(rij[3], blad, frozenset())},
        }
        uit.append(Rij(_tekst(rij[0]), _tekst(rij[1]), (), "instelling", waarden, _tekst(rij[4]) or None))
    return _tabel("practoraten", titel, [periode], [], uit)


_PARSERS: dict[str, Callable[[list[tuple]], Tabel]] = {
    "vsv": _lees_vsv,
    "hbo_studiesucces": _lees_hbo_studiesucces,
    "werk_verwant": _lees_werk_verwant,
    "arbeidsmarktrendement": _lees_arbeidsmarktrendement,
    "startersresultaat": _lees_startersresultaat,
    "practoraten": _lees_practoraten,
}


def lees(inhoud: bytes, levering: Levering) -> Kwaliteitsafspraken:
    """De zes gelezen tabbladen van één levering. Een ontbrekend tabblad is een weigering; een onbekend extra
    tabblad niet (`onbekende_tabbladen`, voor de broncontrole)."""
    try:
        import openpyxl
    except ImportError as e:  # pragma: no cover - afhankelijk van de installatie
        raise ImportError("Installeer openpyxl: uv add 'onderwijsbronnen[duo]'") from e
    from zipfile import BadZipFile

    from openpyxl.utils.exceptions import InvalidFileException

    try:
        boek = openpyxl.load_workbook(io.BytesIO(inhoud), read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError, ValueError, OSError) as e:
        raise KwaliteitsafsprakenAfwijkend(f"geen leesbaar xlsx-bestand ({type(e).__name__})") from e
    try:
        namen = set(boek.sheetnames)
        if ontbreekt := sorted(set(TABBLADEN) - namen):
            raise KwaliteitsafsprakenAfwijkend(f"de tabbladen {ontbreekt} ontbreken")
        tabellen = {}
        for tabblad, indicator in TABBLADEN.items():
            blad = boek[tabblad]
            blad.reset_dimensions()  # de opgegeven dimensie kan te klein zijn: anders vallen kolommen weg
            tabellen[indicator] = _PARSERS[indicator](list(blad.iter_rows(values_only=True)))
    finally:
        boek.close()
    onbekend = tuple(sorted(namen - set(TABBLADEN) - set(NIET_GELEZEN) - _VAST))
    return Kwaliteitsafspraken(levering, tabellen, onbekend)


def laad(haler: Haler | None = None) -> Kwaliteitsafspraken:
    """De nieuwste levering: de indexpagina, de leveringspagina en het bestand. `haler` vervangt de HTTP-laag
    (bijvoorbeeld een cache met If-Modified-Since); een HTTP-fout wordt `KwaliteitsafsprakenOnbereikbaar`."""
    haler = haler or haal
    index, _ = _veilig(haler, INDEX)
    jaar, pagina_url = lees_index(index.decode("utf-8", errors="replace"))
    pagina, _ = _veilig(haler, pagina_url)
    levering = lees_leveringspagina(pagina.decode("utf-8", errors="replace"), jaar, pagina_url)
    inhoud = xlsx(*_veilig(haler, levering.url), levering.url)
    return lees(inhoud, levering)
