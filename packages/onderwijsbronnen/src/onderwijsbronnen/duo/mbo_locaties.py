"""Hoofdinschrijvingen mbo per onderwijslocatie en per onderwijsaanbieder op een locatie, uit de CSV's van DUO.

    from onderwijsbronnen.duo import mbo_locaties as ml

    data = ml.laad()                               # alle jaren op de pagina (nu 2021-2025, peildatum 1 oktober)
    data.rijen(ml.LOCATIE, jaar=2025, plaats="Doetinchem")
    data.rijen(ml.AANBIEDER, instellingscode="24ZZ")

DUO publiceert op de pagina "Mbo-studenten per onderwijslocatie en onderwijsaanbieder" (`INDEX`) per jaar twee
CSV's met tellingen uit het Register Onderwijsdeelnemers (ROD), elk met peildatum 1 oktober van dat jaar en een eigen
publicatiedatum. Geen CKAN-dataset. Wat hier staat en waarom, nagemeten aan de vijf jaren 2021-2025:

- **Twee soorten bestand.** `02.-onderwijslocaties-…` heeft één rij per instelling (BRIN) en onderwijslocatie;
  `03.-onderwijsaanbieders-locatie-…` één rij per instelling, onderwijsaanbieder en locatie. In 2021 en 2022 is de
  inhoud onder de twee namen verwisseld (het 02-bestand heeft dan de aanbiederskolommen). De code leest de soort
  daarom uit de kop, niet uit de bestandsnaam, en houdt bij welke bestanden verwisseld zijn (`Bestand.verwisseld`).
- **Vijf schrijfwijzen.** De koppen heten per jaar anders (`Brinnr`/`instellingscode`/`Instellingscode`, `HFD`/
  `aantal hoofdinschrijvingen`/`Aantal_hoofdinschrijvingen`); de codering is cp1252 of utf-8 met BOM; aantallen staan
  soms met voorloopnullen (`000000326`); tekst soms met spaties aangevuld. Elke kop moet in `_KOLOMMEN` staan: een
  onbekende of ontbrekende kolom is een fout (`MboLocatiesAfwijkend`), geen gok.
- **Onderdrukt blijft onderdrukt.** 1 tot en met 4 staat er als `<5`, `minder dan 5` of `< 5`; dat wordt de markering
  `<5` (`ONDERDRUKT`), nooit 0 of een getal. Deze module telt niets op.
- **Arbeidsmarktregio** staat alleen in de locatiebestanden van 2024 en 2025; elders is ze None (geen gok).
- **Niet gelezen:** de GPS-coördinaten (in 2021 en 2022 zonder decimaalteken) en het bestand `01.-onderwijsaanbieders-…`
  (aantallen per aanbieder zonder locatie).
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable
from dataclasses import dataclass

import httpx

BASIS = "https://duo.nl"
INDEX = f"{BASIS}/open_onderwijsdata/middelbaar-beroepsonderwijs/aantal-studenten/studenten-mbo-rio.jsp"
TITEL = "Mbo-studenten per onderwijslocatie en onderwijsaanbieder"
SCOPE = "mbo"
PEILDATUM = "1 oktober"
BRONREGISTER = "Register Onderwijsdeelnemers (ROD) en Registratie Instellingen en Opleidingen (RIO)"

LOCATIE = "locatie"
AANBIEDER = "aanbieder"
# De bestandsnaam per soort volgens DUO; in 2021 en 2022 staat de inhoud van de andere soort onder deze naam.
BESTANDSNAMEN = {
    LOCATIE: "02.-onderwijslocaties-mbo-met-inschrijvingen-en-geografische-gegevens-per-1-oktober-{jaar}.csv",
    AANBIEDER: "03.-onderwijsaanbieders-locatie-mbo-met-inschrijvingen-en-geografische-gegevens-per-1-oktober-{jaar}.csv",
}
# Wat is nagekeken (13-12-2026): de jaren, de publicatiedatum van het laatste jaar en de verwisselde jaren. Een nieuw
# jaar leest de code ook, maar de broncontrole (scripts/bronping.py) meldt het, zodat iemand de kop en de definitie
# naloopt.
BEKENDE_JAREN = (2021, 2022, 2023, 2024, 2025)
BEKENDE_PUBLICATIEDATUM = "21 januari 2026"
BEKEND_VERWISSELD = (2021, 2022)

_HEADERS = {"User-Agent": "onderwijsbronnen (https://github.com/cedanl/onderwijsdata-chat)"}
_TIMEOUT_S = 60
_BESTAND = re.compile(
    r'href="(/open_onderwijsdata/images/(02\.-onderwijslocaties|03\.-onderwijsaanbieders-locatie)'
    r'-mbo-met-inschrijvingen-en-geografische-gegevens-per-1-oktober-(20\d\d)\.csv)"'
)
_NAAMSOORT = {"02.-onderwijslocaties": LOCATIE, "03.-onderwijsaanbieders-locatie": AANBIEDER}
# Na de link volgen in dezelfde tabelrij de cellen peildatum en publicatiedatum ("1 oktober 2025").
_CEL = re.compile(r"<td[^>]*>\s*([^<]*?)\s*</td>")
_DATUM = re.compile(r"(\d{1,2}) ([a-z]+) (20\d{2})")
_MAANDEN = ("januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober",
            "november", "december")  # fmt: skip
_RIJBREEDTE = 400
_BRIN = re.compile(r"\d\d[A-Z]{2}")


class MboLocatiesOnbereikbaar(RuntimeError):
    """De pagina of een bestand is niet op te halen: een HTTP-fout, of een soft 404 (HTML in plaats van CSV)."""


class MboLocatiesAfwijkend(RuntimeError):
    """De pagina of een bestand wijkt af van de bekende opbouw: de code weigert in plaats van te gokken."""


# ── metadata ──────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Markering:
    """Een cel zonder getal: wat erin stond (`code`) en waarom er geen getal staat."""

    code: str
    reden: str
    onderdrukt: bool

    def __str__(self) -> str:
        return self.code


ONDERDRUKT = Markering("<5", "onderdrukt: 1 tot en met 4 hoofdinschrijvingen (statistische beveiliging van DUO)", True)
LEEG = Markering("leeg", "geen cijfer: de cel is leeg in de bron", False)
MARKERINGEN = {m.code: m for m in (ONDERDRUKT, LEEG)}
# Zo staat een onderdrukte cel in de bestanden: 2021 en 2023 '<5', 2022 'minder dan 5', 2024 en 2025 '< 5'.
_ONDERDRUKT_SCHRIJFWIJZEN = frozenset({"<5", "< 5", "minder dan 5"})
Aantal = int | Markering

ONDERDRUKKINGSREGEL = (
    "Aantallen van 1 tot en met 4 hoofdinschrijvingen staan niet als getal in de bestanden maar als '<5' (2021 en "
    "2023), 'minder dan 5' (2022) of '< 5' (2024 en 2025), volgens de statistische beveiliging van DUO; het kleinste "
    "getal in de bestanden is 5. Het locatiebestand en het aanbiedersbestand zijn elk apart beveiligd. Een onderdrukte "
    "cel blijft een markering: nooit 0, nooit teruggerekend uit het andere bestand, en een som met zo'n cel is een "
    "ondergrens."
)

# De definitie van elke grootheid in de bestanden (M1). De bron noemt de eerste twee op de pagina zelf.
DEFINITIES: dict[str, str] = {
    "hoofdinschrijving": (
        "Per instelling wordt per student één inschrijving geteld op peildatum 1 oktober van het studiejaar: de "
        "hoofdinschrijving. Het aantal omvat bol en bbl bekostigd, bol en bbl niet-bekostigd en examendeelnemers "
        "(niet-bekostigd). Tellingen uit het Register Onderwijsdeelnemers (ROD); de gegevens van het laatste jaar zijn "
        "voorlopig."
    ),
    "teleenheid": (
        "Hoofdinschrijvingen, geen unieke personen: een student met een hoofdinschrijving bij twee instellingen telt bij "
        "beide. Er is geen uitsplitsing naar opleiding, niveau, leerweg of sector: die staat niet in deze bestanden."
    ),
    "onderwijslocatie": (
        "Een rij in het locatiebestand is één onderwijslocatie (RIO-code zoals 100X927) van één instelling (BRIN), met "
        "de hoofdinschrijvingen van die instelling op die locatie. Een gebouw dat meer instellingen gebruiken, staat per "
        "instelling op een eigen rij."
    ),
    "onderwijsaanbieder": (
        "Een rij in het aanbiedersbestand is één onderwijsaanbieder (RIO-code zoals 100A352, een eenheid binnen de "
        "instelling) op één onderwijslocatie. De aanbieders op een locatie samen geven het aantal van de locatie, "
        "behalve waar een cel onderdrukt is."
    ),
    "arbeidsmarktregio": (
        "De arbeidsmarktregio van de locatie (de 35 regio's van UWV) staat alleen in de locatiebestanden van 2024 en "
        "2025, in de kolom Arbeidsmarktregio. De andere bestanden hebben geen regio."
    ),
}


def datum(tekst: str | None) -> str | None:
    """`1 oktober 2025` → `01-10-2025`; None als het geen Nederlandse datum is."""
    m = _DATUM.fullmatch(tekst or "")
    if m is None or m[2] not in _MAANDEN:
        return None
    return f"{int(m[1]):02d}-{_MAANDEN.index(m[2]) + 1:02d}-{m[3]}"


# ── de bestanden op de pagina ─────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Bestand:
    """Eén CSV op de pagina: het jaar, de soort volgens de bestandsnaam, de URL en de datums uit de tabelrij."""

    jaar: int
    naamsoort: str  # LOCATIE (02) of AANBIEDER (03), volgens de naam; de inhoud kan de andere soort zijn
    url: str
    peildatum: str | None  # zoals DUO hem schrijft: 1 oktober 2025
    publicatiedatum: str | None  # 21 januari 2026

    @property
    def naam(self) -> str:
        return self.url.rsplit("/", 1)[-1]


def lees_index(pagina: str) -> list[Bestand]:
    """De CSV's van de twee soorten op de pagina, met peil- en publicatiedatum uit dezelfde tabelrij."""
    bestanden: dict[tuple[str, int], Bestand] = {}
    for m in _BESTAND.finditer(pagina):
        cellen = [c for c in _CEL.findall(pagina, m.end(), m.end() + _RIJBREEDTE) if _DATUM.fullmatch(c)]
        bestand = Bestand(
            jaar=int(m[3]),
            naamsoort=_NAAMSOORT[m[2]],
            url=BASIS + m[1],
            peildatum=cellen[0] if cellen else None,
            publicatiedatum=cellen[1] if len(cellen) > 1 else None,
        )
        bestanden.setdefault((bestand.naamsoort, bestand.jaar), bestand)
    if not bestanden:
        raise MboLocatiesOnbereikbaar("de pagina van DUO noemt geen CSV van de mbo-studenten per onderwijslocatie")
    return sorted(bestanden.values(), key=lambda b: (b.jaar, b.naamsoort))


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
        raise MboLocatiesOnbereikbaar(f"DUO antwoordde niet ({type(e).__name__})") from e


def csv_inhoud(inhoud: bytes, soort: str, url: str) -> bytes:
    """De inhoud als het een CSV is; een HTML-pagina met HTTP 200 (soft 404) is onbereikbaar."""
    begin = inhoud.lstrip(b"\xef\xbb\xbf \r\n\t")[:15].lower()
    if soort.startswith("text/html") or begin.startswith((b"<!doctype", b"<html", b"<")):
        raise MboLocatiesOnbereikbaar(
            f"DUO gaf geen CSV maar {soort or 'onbekende inhoud'} voor {url.rsplit('/', 1)[-1]} (soft 404?)"
        )
    return inhoud


# ── de rijen ──────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Rij:
    """Eén rij van een locatie- of aanbiedersbestand."""

    jaar: int
    instellingscode: str
    instelling: str
    onderwijslocatie: str | None  # None: DUO schreef 'onbekend'
    plaats: str | None
    straatnaam: str | None
    huisnummer: str | None
    huisnummertoevoeging: str | None
    postcode: str | None
    aantal: Aantal
    onderwijsaanbieder: str | None = None  # alleen in een aanbiedersbestand
    naam_onderwijsaanbieder: str | None = None
    arbeidsmarktregio: str | None = None  # alleen in de locatiebestanden van 2024 en 2025

    @property
    def adres(self) -> str | None:
        """Straat, huisnummer en toevoeging, dan de postcode; None zonder straat."""
        if not self.straatnaam:
            return None
        straat = " ".join(d for d in (self.straatnaam, self.huisnummer, self.huisnummertoevoeging) if d)
        return f"{straat}, {self.postcode}" if self.postcode else straat


@dataclass(frozen=True)
class Tabel:
    """Eén gelezen bestand: de soort uit de kop, en of die afwijkt van de bestandsnaam."""

    bestand: Bestand
    soort: str
    rijen: tuple[Rij, ...]

    @property
    def verwisseld(self) -> bool:
        return self.soort != self.bestand.naamsoort


@dataclass(frozen=True)
class MboLocaties:
    tabellen: tuple[Tabel, ...]

    def jaren(self) -> list[int]:
        return sorted({t.bestand.jaar for t in self.tabellen})

    def tabel(self, soort: str, jaar: int) -> Tabel:
        """Het bestand van deze soort en dit jaar; `lees` eist er per jaar precies één, dus een KeyError alleen voor
        een jaar dat er niet is."""
        for t in self.tabellen:
            if t.soort == soort and t.bestand.jaar == jaar:
                return t
        raise KeyError(f"geen {soort}bestand voor {jaar}")

    def verwisseld(self) -> list[int]:
        return sorted({t.bestand.jaar for t in self.tabellen if t.verwisseld})

    def rijen(
        self,
        soort: str,
        jaar: int | None = None,
        instellingscode: str | None = None,
        plaats: str | None = None,
    ) -> list[Rij]:
        """De rijen van één soort, per jaar in de volgorde van het bestand; gefilterd op jaar, BRIN en plaats (exact,
        hoofdletters maken niet uit)."""
        code = str(instellingscode or "").strip().upper() or None
        naam = str(plaats or "").strip().casefold() or None
        return [
            r
            for t in sorted(self.tabellen, key=lambda t: t.bestand.jaar)
            if t.soort == soort and (jaar is None or t.bestand.jaar == jaar)
            for r in t.rijen
            if (code is None or r.instellingscode == code) and (naam is None or (r.plaats or "").casefold() == naam)
        ]


# Kop (kleine letters, spaties en underscores als één underscore) → veld. Alle schrijfwijzen van 2021-2025.
_KOLOMMEN = {
    "brinnr": "instellingscode",
    "instellingscode": "instellingscode",
    "naam_instelling": "instelling",
    "owaanbieder": "onderwijsaanbieder",
    "onderwijsaanbieder": "onderwijsaanbieder",
    "naam_owaanbieder": "naam_onderwijsaanbieder",
    "naam_onderwijsaanbieder": "naam_onderwijsaanbieder",
    "owlocatie": "onderwijslocatie",
    "onderwijslocatie": "onderwijslocatie",
    "onderwijslocatiecode": "onderwijslocatie",
    "plaats_owlocatie": "plaats",
    "plaats_onderwijslocatie": "plaats",
    "gps_lattitude": "gps_latitude",
    "gps_latitude_onderwijslocatie": "gps_latitude",
    "gps_longitude": "gps_longitude",
    "gps_longitude_onderwijslocatie": "gps_longitude",
    "straatnaam": "straatnaam",
    "straatnaam_onderwijslocatie": "straatnaam",
    "postcode": "postcode",
    "postcode_onderwijslocatie": "postcode",
    "huisnummer": "huisnummer",
    "huisnummer_onderwijslocatie": "huisnummer",
    "huisnummertoevoeging": "huisnummertoevoeging",
    "huisnummertoevoeging_onderwijslocatie": "huisnummertoevoeging",
    "arbeidsmarktregio": "arbeidsmarktregio",
    "hfd": "aantal",
    "aantal_hoofdinschrijvingen": "aantal",
}
_VERPLICHT = frozenset(
    {"instellingscode", "instelling", "onderwijslocatie", "plaats", "gps_latitude", "gps_longitude", "straatnaam",
     "postcode", "huisnummer", "huisnummertoevoeging", "aantal"}
)  # fmt: skip
_AANBIEDERSKOLOMMEN = frozenset({"onderwijsaanbieder", "naam_onderwijsaanbieder"})
_ONBEKEND = "onbekend"


def _tekst(inhoud: bytes) -> str:
    """utf-8 met BOM (2022), anders utf-8, anders cp1252 (2021, 2023-2025)."""
    if inhoud.startswith(b"\xef\xbb\xbf"):
        return inhoud.decode("utf-8-sig")
    try:
        return inhoud.decode("utf-8")
    except UnicodeDecodeError:
        return inhoud.decode("cp1252")


def _kop(cel: str) -> str:
    return re.sub(r"[\s_]+", "_", cel.strip().strip('"').casefold())


def _waarde(cel: str) -> str | None:
    """De cel zonder aanvulspaties; None voor leeg of 'onbekend'."""
    tekst = " ".join(cel.split())
    return None if not tekst or tekst.casefold() == _ONBEKEND else tekst


def _aantal(cel: str, plek: str) -> Aantal:
    tekst = cel.strip()
    if tekst.isdigit():
        return int(tekst)
    if tekst in _ONDERDRUKT_SCHRIJFWIJZEN:
        return ONDERDRUKT
    if not tekst:
        return LEEG
    raise MboLocatiesAfwijkend(f"{plek}: onbekende tekst {tekst!r} in het aantal hoofdinschrijvingen")


def lees_csv(inhoud: bytes, bestand: Bestand) -> Tabel:
    """Eén bestand: de soort uit de kop, elke rij met haar aantal of markering. Een volledig lege rij (het einde van
    het bestand van 2021) telt niet."""
    regels = [r for r in csv.reader(io.StringIO(_tekst(inhoud)), delimiter=";") if any(c.strip() for c in r)]
    if not regels:
        raise MboLocatiesAfwijkend(f"{bestand.naam}: leeg bestand")
    kop = [_kop(c) for c in regels[0]]
    if onbekend := [k for k in kop if k not in _KOLOMMEN]:
        raise MboLocatiesAfwijkend(f"{bestand.naam}: onbekende kolommen {onbekend}")
    velden = [_KOLOMMEN[k] for k in kop]
    if len(set(velden)) != len(velden):
        raise MboLocatiesAfwijkend(f"{bestand.naam}: een kolom staat er twee keer ({kop})")
    if ontbreekt := sorted(_VERPLICHT - set(velden)):
        raise MboLocatiesAfwijkend(f"{bestand.naam}: de kolommen {ontbreekt} ontbreken")
    aanbieders = _AANBIEDERSKOLOMMEN & set(velden)
    if aanbieders and aanbieders != _AANBIEDERSKOLOMMEN:
        raise MboLocatiesAfwijkend(f"{bestand.naam}: alleen {sorted(aanbieders)} van de aanbiederskolommen")
    soort = AANBIEDER if aanbieders else LOCATIE
    rijen = []
    for nummer, regel in enumerate(regels[1:], 2):
        plek = f"{bestand.naam}, regel {nummer}"
        if len(regel) != len(velden):
            raise MboLocatiesAfwijkend(f"{plek}: {len(regel)} cellen, de kop heeft er {len(velden)}")
        cel = dict(zip(velden, regel, strict=True))
        code = cel["instellingscode"].strip().upper()
        if not _BRIN.fullmatch(code):
            raise MboLocatiesAfwijkend(f"{plek}: {code!r} is geen instellingscode")
        rijen.append(
            Rij(
                jaar=bestand.jaar,
                instellingscode=code,
                instelling=_waarde(cel["instelling"]) or code,
                onderwijslocatie=_waarde(cel["onderwijslocatie"]),
                plaats=_waarde(cel["plaats"]),
                straatnaam=_waarde(cel["straatnaam"]),
                huisnummer=_waarde(cel["huisnummer"]),
                huisnummertoevoeging=_waarde(cel["huisnummertoevoeging"]),
                postcode=_waarde(cel["postcode"]),
                aantal=_aantal(cel["aantal"], plek),
                onderwijsaanbieder=_waarde(cel["onderwijsaanbieder"]) if aanbieders else None,
                naam_onderwijsaanbieder=_waarde(cel["naam_onderwijsaanbieder"]) if aanbieders else None,
                arbeidsmarktregio=_waarde(cel.get("arbeidsmarktregio", "")),
            )
        )
    if not rijen:
        raise MboLocatiesAfwijkend(f"{bestand.naam}: geen rijen")
    return Tabel(bestand, soort, tuple(rijen))


def lees(bestanden: list[tuple[Bestand, bytes]]) -> MboLocaties:
    """De gelezen bestanden. Elk jaar moet precies één locatie- en één aanbiedersbestand hebben (naar de kop)."""
    tabellen = tuple(lees_csv(inhoud, bestand) for bestand, inhoud in bestanden)
    per_jaar: dict[int, list[str]] = {}
    for t in tabellen:
        per_jaar.setdefault(t.bestand.jaar, []).append(t.soort)
    for jaar, soorten in sorted(per_jaar.items()):
        if sorted(soorten) != sorted([AANBIEDER, LOCATIE]):
            raise MboLocatiesAfwijkend(f"jaar {jaar}: verwacht één locatie- en één aanbiedersbestand, kreeg {soorten}")
    return MboLocaties(tabellen)


def laad(haler: Haler | None = None) -> MboLocaties:
    """Alle jaren op de pagina: de indexpagina en per jaar de twee CSV's. `haler` vervangt de HTTP-laag (bijvoorbeeld
    een cache met If-Modified-Since); een HTTP-fout wordt `MboLocatiesOnbereikbaar`."""
    haler = haler or haal
    index, _ = _veilig(haler, INDEX)
    bestanden = lees_index(index.decode("utf-8", errors="replace"))
    return lees([(b, csv_inhoud(*_veilig(haler, b.url), b.url)) for b in bestanden])
