"""Herkomst van de eerstejaars in het mbo en het ho (leerlingen- en studentenstromen), uit de CSV's van DUO.

    from onderwijsbronnen.duo import herkomst as hk

    data = hk.laad(hk.HO)                          # het nieuwste jaar (nu 2025, voorlopig)
    data.rijen(instellingscodes=["01VU"], opleidingscodes=["34560"])
    hk.laad(hk.MBO, 2023).rijen(instellingscodes=["24ZZ"])

DUO publiceert op de pagina "Leerlingen- en studentenstromen" (`INDEX`) per jaar twee herkomstbestanden: de herkomst
van de mbo-studenten (`herkomst-middelbaar-beroepsonderwijs-{jaar}.csv`) en die van de ho-studenten
(`herkomst-hoger-onderwijs-{jaar}.csv`), elk met peildatum 1 oktober van dat jaar en een eigen publicatiedatum. Geen
CKAN-dataset. Wat hier staat en waarom, nagemeten aan de tien bestanden van 2021-2025 (14-12-2026):

- **De bestemming is het cohort.** Een rij is één groep eerstejaars: op 1 oktober van het jaar voor het eerst een
  hoofdinschrijving in het mbo (of in het ho, in een bachelor of associate degree), bij een instelling, op een locatie
  (gemeente), in een opleiding; in het mbo ook met niveau en leerweg. De herkomst is waar die groep een jaar eerder stond
  ingeschreven en/of welk diploma ze het schooljaar ervoor haalde: een onderwijssoort, en waar DUO dat mag ook de
  instelling met de gemeente van haar locatie.
- **Beveiliging volgens de stromenregel.** Een aantal staat er altijd als getal, ook 1 tot en met 4 (het kleinste is
  1): DUO beveiligt hier niet het aantal maar de instelling. Waar een groep te klein is, staat de instelling als `XXXX`
  met de naam "Niet onderscheiden" en zonder gemeente, aan de bestemmingskant of aan de herkomstkant. Dat wordt de
  markering `NIET_ONDERSCHEIDEN`, nooit een code of een gok; een aantal per instelling naast zo'n rij is een ondergrens.
- **Geen vo-school bij naam.** De herkomstkant noemt bij een herkomst uit het vo (vmbo, havo, vwo, pro, vso, vavo,
  brugjaar) de vo-school. Die vallen buiten de scope (mbo, hbo, wo): de lezer houdt van zo'n rij alleen de
  onderwijssoort en het aantal, en voegt de rijen per bestemming en onderwijssoort samen tot één rij zonder school
  (`Rij.vo`, `Rij.bronrijen`). Een vo-schoolnaam of -code komt dus nooit uit deze module.
- **Bekende onderwijssoorten.** Elke herkomst moet in `HERKOMSTGROEPEN` staan, elke kop in `_KOLOMMEN`: een onbekende
  soort of kolom is een fout (`HerkomstAfwijkend`), geen gok; zo komt een nieuwe vo-soort nooit met school en al door.
- **Voorlopig.** Het nieuwste jaar heet op de pagina "Voorlopig - 2025": dat staat in `Bestand.voorlopig`.
- **Niet gelezen:** de bestanden "Bestemming vo-gediplomeerden" op dezelfde pagina (een vo-cohort; de reguliere
  expressie `_BESTAND` kent alleen de twee herkomstnamen).
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import httpx

BASIS = "https://duo.nl"
INDEX = (
    f"{BASIS}/open_onderwijsdata/onderwijs-algemeen/leerlingen-en-studentenstromen/leerlingen-en-studentenstromen.jsp"
)
TITEL = "Herkomst mbo- en ho-studenten (leerlingen- en studentenstromen)"
PEILDATUM = "1 oktober"
BRONREGISTER = "Register Onderwijsdeelnemers (ROD) en Register Instellingen en Opleidingen (RIO)"

MBO = "mbo"
HO = "ho"
BESTEMMINGEN = (MBO, HO)
SCOPE = {MBO: "mbo", HO: "hbo en wo (bachelor en associate degree)"}
BESTANDSNAMEN = {
    MBO: "herkomst-middelbaar-beroepsonderwijs-{jaar}.csv",
    HO: "herkomst-hoger-onderwijs-{jaar}.csv",
}
# Wat is nagekeken (14-12-2026): de jaren, de publicatiedatum van het nieuwste jaar en het voorlopige jaar. Een nieuw
# jaar leest de code ook, maar de broncontrole (scripts/bronping.py) meldt het, zodat iemand de kop, de onderwijssoorten
# en de definitie naloopt.
BEKENDE_JAREN = (2021, 2022, 2023, 2024, 2025)
BEKENDE_PUBLICATIEDATUM = "26 maart 2026"
BEKEND_VOORLOPIG = (2025,)
VERVERSING = (
    "Jaarlijks: per jaar een bestand met peildatum 1 oktober; het nieuwste jaar is voorlopig en wordt bij de volgende "
    "publicatie definitief (2024 en 2025 gepubliceerd 26 maart 2026, 2021-2023 op 27 juni 2025)"
)

_HEADERS = {"User-Agent": "onderwijsbronnen (https://github.com/cedanl/onderwijsdata-chat)"}
_TIMEOUT_S = 120
_BESTAND = re.compile(
    r'href="(/open_onderwijsdata/images/herkomst-(middelbaar-beroepsonderwijs|hoger-onderwijs)-(20\d\d)\.csv)"'
    r"[^>]*>([^<]*)</a>"
)
_NAAMSOORT = {"middelbaar-beroepsonderwijs": MBO, "hoger-onderwijs": HO}
# Na de link volgen in dezelfde tabelrij de cellen peildatum en publicatiedatum ("1 oktober 2025").
_CEL = re.compile(r"<td[^>]*>\s*([^<]*?)\s*</td>")
_DATUM = re.compile(r"(\d{1,2}) ([a-z]+) (20\d{2})")
_MAANDEN = ("januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober",
            "november", "december")  # fmt: skip
_RIJBREEDTE = 400
_BRIN = re.compile(r"\d\d[A-Z]{2}")
_GEMEENTECODE = re.compile(r"\d{4}")
_NIET_ONDERSCHEIDEN_CODE = "XXXX"


class HerkomstOnbereikbaar(RuntimeError):
    """De pagina of een bestand is niet op te halen: een HTTP-fout, of een soft 404 (HTML in plaats van CSV)."""


class HerkomstAfwijkend(RuntimeError):
    """De pagina of een bestand wijkt af van de bekende opbouw: de code weigert in plaats van te gokken."""


# ── metadata ──────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Markering:
    """Een cel zonder instelling: wat erin stond (`code`) en waarom er geen instelling staat."""

    code: str
    reden: str

    def __str__(self) -> str:
        return self.code


NIET_ONDERSCHEIDEN = Markering(
    "niet onderscheiden",
    "DUO noemt de instelling niet (XXXX, 'Niet onderscheiden'): statistische beveiliging volgens de stromenregel",
)

ONDERDRUKKINGSREGEL = (
    "De bestanden zijn beveiligd volgens de stromenregel van DUO: een aantal onder 5 staat er als getal wanneer zowel de "
    "herkomstgroep als de bestemmingsgroep 5 of meer personen telt. Is een groep te klein, dan noemt DUO de instelling "
    "niet: instellingscode XXXX met de naam 'Niet onderscheiden' en zonder gemeente, aan de herkomstkant of aan de "
    "bestemmingskant. Zo'n instelling blijft 'niet onderscheiden': nooit een gok of een code, en een aantal per "
    "instelling naast zulke rijen is een ondergrens (een deel van de niet-onderscheiden rijen kan bij die instelling "
    "horen)."
)
VO_REGEL = (
    "De herkomstkant noemt bij een herkomst uit het vo (vmbo, havo, vwo, pro, vso, vavo, brugjaar) de vo-school. "
    "Vo-scholen vallen buiten de scope van mbo, hbo en wo: van zo'n rij blijven alleen de onderwijssoort en het aantal, "
    "per bestemming en onderwijssoort samengevoegd tot één rij zonder school."
)

# De definitie van elke grootheid in de bestanden (M1), uit de toelichting op de pagina en de bestandsbeschrijvingen
# (herkomst-mbo.pdf en herkomst-ho.pdf).
DEFINITIES: dict[str, str] = {
    "cohort_mbo": (
        "Bestemming mbo: alle mbo-studenten die op 1 oktober van het jaar voor het eerst een hoofdinschrijving in het mbo "
        "hebben (onderwijsbreed gezien), per instelling, gemeente van de onderwijslocatie, opleiding (RIO-code), niveau "
        "(1 entree tot en met 4 middenkader/specialist) en leerweg (bol of bbl)."
    ),
    "cohort_ho": (
        "Bestemming ho: alle ho-studenten die op 1 oktober van het jaar voor het eerst een hoofdinschrijving in het ho "
        "hebben en zijn ingestroomd in een bachelor of associate degree, per instelling, gemeente van de "
        "onderwijslocatie, soort (hbo of wo) en opleiding (RIO-code)."
    ),
    "herkomst": (
        "Op welk onderwijs de student op 1 oktober van het jaar ervoor stond ingeschreven en/of welk diploma hij in het "
        "voorgaande schooljaar haalde: een onderwijssoort (zoals 'mbo-d regulier (direct)': direct na een mbo-diploma "
        "van een bekostigde mbo-instelling) en, zolang de AVG-regels het toelaten, de instelling (instellingscode en "
        "korte naam) met de gemeente van haar locatie. Zonder instelling bij een onbekende of niet-bekostigde instelling."
    ),
    "aantal": (
        "Het aantal eerstejaars in de groep: personen, geen inschrijvingen, voor de combinatie van bestemming en "
        "herkomst in de rij. Ook 1 tot en met 4 staat als getal (stromenregel)."
    ),
    "jaar": (
        "Het stroomjaar JJJJ: de stroom van schooljaar JJJJ-1/JJJJ naar schooljaar JJJJ/JJJJ+1, met peildatum 1 oktober "
        "JJJJ. Gemeenten volgens de indeling van 1 januari JJJJ+1."
    ),
}

VO, OVERIG = "vo", "overig"
HERKOMSTGROEP_NAMEN = {MBO: "mbo", HO: "hbo of wo", VO: "vo (zonder school)", OVERIG: "overig of onbekend"}

_HO_HERKOMST = {
    "havo-d (indirect)": VO,
    "havo-d overig (direct)": VO,
    "havo-d regulier (direct)": VO,
    "vwo-d (indirect)": VO,
    "vwo-d overig (direct)": VO,
    "vwo-d regulier (direct)": VO,
    "mbo-d (indirect)": MBO,
    "mbo-d overig (direct)": MBO,
    "mbo-d regulier (direct)": MBO,
    "internationaal": OVERIG,
    "onbekend": OVERIG,
    "overig direct en indirect": OVERIG,
}
_VO_IN_MBO = (
    "brugjaar vo", "havo", "havo-d", "internat. georiënteerd vo", "pro", "pro + mbo1-d", "pro + mbo2-d",
    "vavo-havo", "vavo-havo-d", "vavo-mavo", "vavo-mavo-d", "vavo-vwo", "vavo-vwo-d",
    "vmbo-bb", "vmbo-bb + mbo1-d", "vmbo-bb + mbo2-d", "vmbo-bb-d", "vmbo-gt", "vmbo-gt + mbo1-d", "vmbo-gt + mbo2-d",
    "vmbo-gt-d", "vmbo-kb", "vmbo-kb + mbo1-d", "vmbo-kb + mbo2-d", "vmbo-kb-d",
    "vso", "vso + havo-d", "vso + mbo1-d", "vso + mbo2-d", "vso + vavo-havo-d", "vso + vavo-mavo-d", "vso + vavo-vwo-d",
    "vso + vmbo-bb-d", "vso + vmbo-gt-d", "vso + vmbo-kb-d", "vso + vwo-d", "vwo", "vwo-d",
)  # fmt: skip
_MBO_HERKOMST = {
    **dict.fromkeys(_VO_IN_MBO, VO),
    "hbo": HO,
    "wo": HO,
    "indirect of onbekend": OVERIG,
}
# Per bestemming elke onderwijssoort aan de herkomstkant (kleine letters) en haar groep: mbo, ho, vo of overig. Uit de
# bestandsbeschrijvingen, nagemeten aan de bestanden van 2021-2025.
HERKOMSTGROEPEN: dict[str, dict[str, str]] = {MBO: _MBO_HERKOMST, HO: _HO_HERKOMST}


def datum(tekst: str | None) -> str | None:
    """`26 maart 2026` → `26-03-2026`; None als het geen Nederlandse datum is."""
    m = _DATUM.fullmatch(tekst or "")
    if m is None or m[2] not in _MAANDEN:
        return None
    return f"{int(m[1]):02d}-{_MAANDEN.index(m[2]) + 1:02d}-{m[3]}"


# ── de bestanden op de pagina ─────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Bestand:
    """Eén herkomstbestand op de pagina: bestemming, jaar, URL, de datums uit de tabelrij en of DUO het voorlopig noemt."""

    bestemming: str  # MBO of HO
    jaar: int
    url: str
    peildatum: str | None  # zoals DUO hem schrijft: 1 oktober 2025
    publicatiedatum: str | None  # 26 maart 2026
    voorlopig: bool = False

    @property
    def naam(self) -> str:
        return self.url.rsplit("/", 1)[-1]


def lees_index(pagina: str) -> list[Bestand]:
    """De herkomstbestanden op de pagina, met peil- en publicatiedatum uit dezelfde tabelrij. De bestanden van de
    bestemming vo-gediplomeerden op dezelfde pagina tellen niet mee."""
    bestanden: dict[tuple[str, int], Bestand] = {}
    for m in _BESTAND.finditer(pagina):
        cellen = [c for c in _CEL.findall(pagina, m.end(), m.end() + _RIJBREEDTE) if _DATUM.fullmatch(c)]
        bestand = Bestand(
            bestemming=_NAAMSOORT[m[2]],
            jaar=int(m[3]),
            url=BASIS + m[1],
            peildatum=cellen[0] if cellen else None,
            publicatiedatum=cellen[1] if len(cellen) > 1 else None,
            voorlopig="voorlopig" in m[4].casefold(),
        )
        bestanden.setdefault((bestand.bestemming, bestand.jaar), bestand)
    if not bestanden:
        raise HerkomstOnbereikbaar("de pagina van DUO noemt geen herkomstbestand van mbo- of ho-studenten")
    return sorted(bestanden.values(), key=lambda b: (b.bestemming, b.jaar))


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
        raise HerkomstOnbereikbaar(f"DUO antwoordde niet ({type(e).__name__})") from e


def csv_inhoud(inhoud: bytes, soort: str, url: str) -> bytes:
    """De inhoud als het een CSV is; een HTML-pagina met HTTP 200 (soft 404) is onbereikbaar."""
    begin = inhoud.lstrip(b"\xef\xbb\xbf \r\n\t")[:15].lower()
    if soort.startswith("text/html") or begin.startswith((b"<!doctype", b"<html", b"<")):
        raise HerkomstOnbereikbaar(
            f"DUO gaf geen CSV maar {soort or 'onbekende inhoud'} voor {url.rsplit('/', 1)[-1]} (soft 404?)"
        )
    return inhoud


# ── de rijen ──────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Instelling:
    """Een instelling met de gemeente van haar locatie; zonder code als DUO haar niet noemt of niet kent."""

    code: str | None
    naam: str | None
    gemeentecode: str | None = None
    gemeente: str | None = None
    niet_onderscheiden: bool = False  # XXXX: DUO beveiligt haar (stromenregel)

    @property
    def label(self) -> str | None:
        return NIET_ONDERSCHEIDEN.code if self.niet_onderscheiden else self.naam


ZONDER = Instelling(None, None)


@dataclass(frozen=True, slots=True)
class Rij:
    """Eén groep eerstejaars: bestemming (instelling, opleiding) en herkomst (onderwijssoort, instelling) met aantal."""

    jaar: int
    bestemming: Instelling
    soort: str  # hbo of wo; in het mbo: mbo
    opleidingscode: str
    opleiding: str
    herkomst: str  # de onderwijssoort zoals DUO hem schrijft, bijvoorbeeld 'mbo-d regulier (direct)'
    groep: str  # MBO, HO, VO of OVERIG
    herkomstinstelling: Instelling
    aantal: int
    niveau: str | None = None  # alleen mbo: 1 tot en met 4
    leerweg: str | None = None  # alleen mbo: bol of bbl
    bronrijen: int = 1  # een vo-rij: zoveel rijen van DUO samengevoegd, zonder school

    @property
    def vo(self) -> bool:
        return self.groep == VO


@dataclass(frozen=True)
class Herkomst:
    """Eén gelezen herkomstbestand."""

    bestand: Bestand
    rijen: tuple[Rij, ...]
    _per_instelling: dict[str, tuple[Rij, ...]] = field(default_factory=dict, repr=False, compare=False)

    @property
    def jaar(self) -> int:
        return self.bestand.jaar

    @property
    def bestemming(self) -> str:
        return self.bestand.bestemming

    def rijen_van(
        self,
        instellingscodes: Iterable[str] | None = None,
        opleidingscodes: Iterable[str] | None = None,
    ) -> list[Rij]:
        """De rijen van deze bestemmingsinstellingen (BRIN) en/of opleidingen (RIO-code), in de volgorde van het
        bestand. Zonder filter alle rijen."""
        codes = {str(c).strip().upper() for c in instellingscodes or ()}
        opleidingen = {str(c).strip() for c in opleidingscodes or ()}
        if codes:
            if not self._per_instelling:
                per: dict[str, list[Rij]] = {}
                for r in self.rijen:
                    if r.bestemming.code:
                        per.setdefault(r.bestemming.code, []).append(r)
                self._per_instelling.update({c: tuple(rs) for c, rs in per.items()})
            kandidaten: Iterable[Rij] = [r for c in sorted(codes) for r in self._per_instelling.get(c, ())]
        else:
            kandidaten = self.rijen
        return [r for r in kandidaten if not opleidingen or r.opleidingscode in opleidingen]

    def niet_onderscheiden_bestemming(self, opleidingscodes: Iterable[str]) -> list[Rij]:
        """De rijen met deze opleidingen bij een instelling die DUO niet noemt (XXXX aan de bestemmingskant)."""
        opleidingen = {str(c).strip() for c in opleidingscodes}
        return [r for r in self.rijen if r.bestemming.niet_onderscheiden and r.opleidingscode in opleidingen]


# Kop (kleine letters, spaties en underscores als één underscore) → veld, per bestemming.
_GEDEELD = {
    "jaar": "jaar",
    "herkomst_onderwijssoort": "herkomst",
    "herkomst_instellingscode": "h_code",
    "herkomst_naam_instelling": "h_naam",
    "herkomst_gemeentecode_onderwijslocatie": "h_gemeentecode",
    "herkomst_gemeentenaam_onderwijslocatie": "h_gemeente",
    "aantal": "aantal",
}
_KOLOMMEN: dict[str, dict[str, str]] = {
    MBO: {
        **_GEDEELD,
        "mbo_instellingscode": "code",
        "mbo_naam_instelling": "naam",
        "mbo_gemeentecode_onderwijslocatie": "gemeentecode",
        "mbo_gemeentenaam_onderwijslocatie": "gemeente",
        "mbo_niveau": "niveau",
        "mbo_opleidingscode": "opleidingscode",
        "mbo_naam_opleiding": "opleiding",
        "mbo_leerweg": "leerweg",
    },
    HO: {
        **_GEDEELD,
        "ho_instellingscode": "code",
        "ho_naam_instelling": "naam",
        "ho_gemeentecode_onderwijslocatie": "gemeentecode",
        "ho_gemeentenaam_onderwijslocatie": "gemeente",
        "soort_ho": "soort",
        "ho_opleidingscode": "opleidingscode",
        "ho_naam_opleiding": "opleiding",
    },
}
_SOORTEN_HO = frozenset({"hbo", "wo"})
_NIVEAUS = frozenset({"1", "2", "3", "4"})
_LEERWEGEN = frozenset({"bol", "bbl"})


def _tekst(inhoud: bytes) -> str:
    """utf-8 (met of zonder BOM), anders cp1252 ('ANSI' volgens de bestandsbeschrijving; alle bestanden 2021-2025)."""
    if inhoud.startswith(b"\xef\xbb\xbf"):
        return inhoud.decode("utf-8-sig")
    try:
        return inhoud.decode("utf-8")
    except UnicodeDecodeError:
        return inhoud.decode("cp1252")


def _kop(cel: str) -> str:
    return re.sub(r"[\s_]+", "_", cel.strip().strip('"').casefold())


def _waarde(cel: str) -> str | None:
    tekst = " ".join(cel.split())
    return tekst or None


def _instelling(code: str, naam: str, gemeentecode: str, gemeente: str, plek: str, leeg_mag: bool) -> Instelling:
    """Een instelling uit vier cellen: een BRIN, XXXX (niet onderscheiden) of, waar `leeg_mag`, leeg (onbekend)."""
    code = code.strip().upper()
    if code == _NIET_ONDERSCHEIDEN_CODE:
        return Instelling(None, None, niet_onderscheiden=True)
    if not code and leeg_mag:
        return ZONDER
    if not _BRIN.fullmatch(code):
        raise HerkomstAfwijkend(f"{plek}: {code!r} is geen instellingscode")
    gcode = _waarde(gemeentecode)
    if gcode is not None and not _GEMEENTECODE.fullmatch(gcode):
        raise HerkomstAfwijkend(f"{plek}: {gcode!r} is geen gemeentecode")
    return Instelling(code, _waarde(naam) or code, gcode, _waarde(gemeente))


def lees_csv(inhoud: bytes, bestand: Bestand) -> Herkomst:
    """Eén herkomstbestand. Een rij met herkomst uit het vo verliest haar school en gaat op in één rij per bestemming en
    onderwijssoort; elke andere rij blijft zoals DUO haar geeft."""
    # Regel voor regel: een bestand is 7-9 MB en 50.000-75.000 regels, waarvan in het mbo driekwart een vo-herkomst.
    regels = (r for r in csv.reader(io.StringIO(_tekst(inhoud)), delimiter=";") if any(c.strip() for c in r))
    eerste = next(regels, None)
    if eerste is None:
        raise HerkomstAfwijkend(f"{bestand.naam}: leeg bestand")
    kolommen = _KOLOMMEN[bestand.bestemming]
    kop = [_kop(c) for c in eerste]
    if onbekend := [k for k in kop if k not in kolommen]:
        raise HerkomstAfwijkend(f"{bestand.naam}: onbekende kolommen {onbekend}")
    velden = [kolommen[k] for k in kop]
    if len(set(velden)) != len(velden):
        raise HerkomstAfwijkend(f"{bestand.naam}: een kolom staat er twee keer ({kop})")
    if ontbreekt := sorted(set(kolommen.values()) - set(velden)):
        raise HerkomstAfwijkend(f"{bestand.naam}: de kolommen {ontbreekt} ontbreken")
    groepen = HERKOMSTGROEPEN[bestand.bestemming]
    rijen: list[Rij] = []
    vo: dict[tuple, list[int]] = {}  # (bestemming, opleiding, …, herkomst) → [aantal, rijen]
    voorbeeld: dict[tuple, Rij] = {}
    for nummer, regel in enumerate(regels, 2):
        plek = f"{bestand.naam}, regel {nummer}"
        if len(regel) != len(velden):
            raise HerkomstAfwijkend(f"{plek}: {len(regel)} cellen, de kop heeft er {len(velden)}")
        cel = dict(zip(velden, regel, strict=True))
        if cel["jaar"].strip() != str(bestand.jaar):
            raise HerkomstAfwijkend(f"{plek}: jaar {cel['jaar']!r} in het bestand van {bestand.jaar}")
        herkomst = " ".join(cel["herkomst"].split())
        groep = groepen.get(herkomst.casefold())
        if groep is None:
            raise HerkomstAfwijkend(f"{plek}: onbekende herkomst {herkomst!r} (niet in HERKOMSTGROEPEN)")
        aantal = cel["aantal"].strip()
        if not aantal.isdigit() or int(aantal) == 0:
            raise HerkomstAfwijkend(f"{plek}: {aantal!r} is geen aantal")
        if bestand.bestemming == HO:
            soort, niveau, leerweg = cel["soort"].strip().lower(), None, None
            if soort not in _SOORTEN_HO:
                raise HerkomstAfwijkend(f"{plek}: soort ho {soort!r}")
        else:
            soort, niveau, leerweg = MBO, cel["niveau"].strip(), cel["leerweg"].strip().lower()
            if niveau not in _NIVEAUS or leerweg not in _LEERWEGEN:
                raise HerkomstAfwijkend(f"{plek}: niveau {niveau!r} of leerweg {leerweg!r}")
        opleidingscode = cel["opleidingscode"].strip()
        if not opleidingscode.isdigit():
            raise HerkomstAfwijkend(f"{plek}: {opleidingscode!r} is geen opleidingscode")
        bestemming = _instelling(cel["code"], cel["naam"], cel["gemeentecode"], cel["gemeente"], plek, leeg_mag=False)
        # Bij een herkomst uit het vo wordt de school (code, naam, gemeente) niet eens gelezen.
        herkomstinstelling = (
            ZONDER
            if groep == VO
            else _instelling(cel["h_code"], cel["h_naam"], cel["h_gemeentecode"], cel["h_gemeente"], plek, True)
        )
        rij = Rij(
            jaar=bestand.jaar,
            bestemming=bestemming,
            soort=soort,
            opleidingscode=opleidingscode,
            opleiding=_waarde(cel["opleiding"]) or opleidingscode,
            herkomst=herkomst,
            groep=groep,
            herkomstinstelling=herkomstinstelling,
            aantal=int(aantal),
            niveau=niveau,
            leerweg=leerweg,
        )
        if groep != VO:
            rijen.append(rij)
            continue
        sleutel = (bestemming, soort, opleidingscode, niveau, leerweg, herkomst)
        som = vo.setdefault(sleutel, [0, 0])
        som[0] += rij.aantal
        som[1] += 1
        voorbeeld.setdefault(sleutel, rij)
    for sleutel, (aantal, n) in vo.items():
        r = voorbeeld[sleutel]
        rijen.append(
            Rij(r.jaar, r.bestemming, r.soort, r.opleidingscode, r.opleiding, r.herkomst, VO, ZONDER, aantal,
                r.niveau, r.leerweg, n)
        )  # fmt: skip
    if not rijen:
        raise HerkomstAfwijkend(f"{bestand.naam}: geen rijen")
    return Herkomst(bestand, tuple(rijen))


def kies(bestanden: list[Bestand], bestemming: str, jaar: int | None = None) -> Bestand:
    """Het bestand van deze bestemming en dit jaar (zonder jaar: het nieuwste); KeyError voor een jaar dat er niet is."""
    if bestemming not in BESTEMMINGEN:
        raise ValueError(f"bestemming {bestemming!r}; kies uit {', '.join(BESTEMMINGEN)}")
    eigen = [b for b in bestanden if b.bestemming == bestemming]
    if not eigen:
        raise HerkomstAfwijkend(f"de pagina van DUO noemt geen herkomstbestand voor {bestemming}")
    if jaar is None:
        return max(eigen, key=lambda b: b.jaar)
    for b in eigen:
        if b.jaar == jaar:
            return b
    raise KeyError(f"geen herkomstbestand {bestemming} voor {jaar}")


def index(haler: Haler | None = None) -> list[Bestand]:
    """De herkomstbestanden op de pagina van DUO; een HTTP-fout wordt `HerkomstOnbereikbaar`."""
    pagina, _ = _veilig(haler or haal, INDEX)
    return lees_index(pagina.decode("utf-8", errors="replace"))


def laad(bestemming: str, jaar: int | None = None, haler: Haler | None = None) -> Herkomst:
    """Eén jaar van één bestemming (zonder jaar: het nieuwste op de pagina): de indexpagina en dat ene CSV (7-9 MB).
    `haler` vervangt de HTTP-laag; een HTTP-fout wordt `HerkomstOnbereikbaar`, een onbekend jaar een KeyError."""
    haler = haler or haal
    bestand = kies(index(haler), bestemming, jaar)
    return lees_csv(csv_inhoud(*_veilig(haler, bestand.url), bestand.url), bestand)
