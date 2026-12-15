"""Studentenprognoses hoger onderwijs (hbo en wo) per instelling, uit het xlsx-bestand van DUO (#1678).

    from onderwijsbronnen.duo import studentenprognoses_ho as sp

    prognoses = sp.laad()                     # de nieuwste editie op de pagina (nu 2026)
    prognoses.van("21PD")                     # de rijen van de Universiteit Utrecht, 2018-2039
    df = prognoses.dataframe()                # één tabel, met de kolom TELLING_OF_PROGNOSE

DUO publiceert op de pagina "Aantallen en prognoses ho" (`INDEX`) één bestand per editie,
`studentenprognoses-{jaar}.xlsx`, met een peildatum (de laatste telling, 1 oktober) en een publicatiedatum. Geen
CKAN-dataset. Wat hier staat en waarom, nagemeten aan `studentenprognoses-2026.xlsx` (14-12-2026):

- **Telling en prognose in één tabel.** Elke rij heeft een kolom `status`: `realisatie` (een telling uit het
  1-cijferbestand ho, 2018-2025) of `prognose` (2026-2039). De lezer neemt die aanduiding over als `Telling` of
  `Prognose` (`TELLING`, `PROGNOSE`), en weigert een bestand waarin een teljaar na een prognosejaar komt.
- **Een prognose is een raming, geen telling.** DUO verdeelt de Referentieraming van OCW (in 2026: RR2026) over de
  instellingen, met de bevolkingsprognose Primos en het 1-cijferbestand ho (tabblad "Gebruik van dit bestand").
  Prognosecijfers hebben decimalen; de lezer laat ze onafgerond, de chat rondt ze af op hele personen.
- **Alleen het tabblad `i`** (per instelling): DUO raadt het grootste aggregatieniveau aan, omdat kleine aantallen op
  de fijnere tabbladen vaker gemaskeerd zijn. De andere tabbladen (vestiging, herkomst, soort en type ho,
  opleidingsvorm) staan in `NIET_GELEZEN`.
- **Beveiliging.** Een kleine telling staat er als `<5` (de toelichting noemt 1 tot en met 5 studenten); `Rij`
  houdt die als None, `dataframe()` als -1, zoals de CKAN-bestanden van DUO hun onderdrukte cellen schrijven. Een
  prognose is nooit gemaskeerd. Een andere tekst in een getalcel is een fout (`StudentenprognosesAfwijkend`).
- **Bekende kop.** De kop van het tabblad moet precies `KOLOMMEN` zijn: een hernoemde of nieuwe kolom is een fout,
  geen gok.
- **Instellingen bij code.** De instellingscode is de BRIN zoals DUO hem na fusies omrekent naar de actuele instelling;
  de naam is de huidige naam in RIO. Koppelen aan andere bronnen gaat op die code: een naam kan afwijken.
"""

from __future__ import annotations

import hashlib
import io
import re
from collections.abc import Callable
from dataclasses import dataclass

import httpx

BASIS = "https://duo.nl"
INDEX = f"{BASIS}/open_onderwijsdata/hoger-onderwijs/aantal-studenten/prognose-studenten-ho.jsp"
DATASET = "studentenprognoses-ho"
TITEL = "Studentenprognoses hoger onderwijs per instelling (hbo en wo)"
BRONREGISTER = "1-cijferbestand ho, Referentieraming OCW en de bevolkingsprognose Primos"
REFERENTIERAMING_URL = "https://www.rijksoverheid.nl/documenten/rapporten/2026/04/02/referentieraming-ocw-2026"
# De CC0-verklaring van DUO voor de open onderwijsdata, voor elke DUO-bron dezelfde; de pagina noemt zelf geen licentie.
LICENTIE = "CC0 1.0 (DUO, hergebruik open onderwijsdata)"
LICENTIE_URL = "https://duo.nl/open_onderwijsdata/veelgestelde-vragen/hergebruik.jsp"
SCOPE = "hbo en wo (hoofdinschrijvingen in het hoger onderwijs, per instelling)"

TABBLAD = "i"
TOELICHTING = "Gebruik van dit bestand"
NIET_GELEZEN = ("i v", "i h", "i v h", "i s t", "i v s t", "i s t h", "i v s t h", "i o s t", "i v o s t", "i o s t h",
                "i v o s t h")  # fmt: skip
_VAST = frozenset({TOELICHTING, "Versiebeheer"})

# Wat is nagekeken (14-12-2026). Een nieuwe editie leest de code ook, maar de bron-ping (scripts/bronping.py) meldt
# haar, zodat iemand de kop, de jaren en de definities naast het nieuwe bestand legt.
BEKEND_BESTAND = "studentenprognoses-2026.xlsx"
BEKENDE_EDITIE = 2026
BEKENDE_PEILDATUM = "1 oktober 2025"
BEKENDE_PUBLICATIEDATUM = "29 april 2026"
BEKENDE_PROGNOSEVERSIE = "2026.1"
BEKENDE_TELJAREN = tuple(range(2018, 2026))
BEKENDE_PROGNOSEJAREN = tuple(range(2026, 2040))
VERVERSING = (
    "Jaarlijks (de pagina: 'Update: Elk jaar'): de nieuwe editie vervangt het bestand, met het editiejaar in de naam "
    "(studentenprognoses-<jaar>.xlsx); prognoses uit eerdere jaren alleen op aanvraag bij DUO"
)

TELLING = "Telling"
PROGNOSE = "Prognose"
_STATUS = {"realisatie": TELLING, "prognose": PROGNOSE}
ONDERDRUKT_IN_BESTAND = "<5"
ONDERDRUKT = -1  # in dataframe(): zoals de CKAN-bestanden van DUO een onderdrukte cel schrijven

ONDERDRUKKINGSREGEL = (
    "Een telling van 1 tot en met 4 studenten staat er als '<5' (de toelichting in het bestand noemt kleine aantallen "
    "van 1 tot en met 5 gemaskeerd); 0 staat er als 0. Op het tabblad per instelling gaat het om een handvol cellen "
    "van kleine instellingen. Prognosecijfers zijn niet gemaskeerd: het zijn ramingen met decimalen. Een som over "
    "een gemaskeerde cel is een ondergrens."
)
NOOT = (
    "Een prognose is geen telling: de cijfers vanaf het eerste prognosejaar zijn de instellingsprognose van DUO, een "
    "verdeling van de Referentieramingen van OCW over de instellingen (beleidsarm: zonder toekomstig beleid dat nog "
    "niet vaststaat). Alleen de jaren met Telling zijn geteld (1-cijferbestand ho, peildatum 1 oktober)."
)
ETIKET = "tellingen en prognoses; een prognose is een raming op basis van de Referentieramingen van OCW, geen telling"

# Kolom in het bestand → kolom in de tabel van `dataframe()`, met de definitie uit de toelichting (M1).
KOLOMMEN: dict[str, str] = {
    "instellingscode": "INSTELLINGSCODE",
    "instellingsnaam": "INSTELLINGSNAAM",
    "jaar": "JAAR",
    "status": "TELLING_OF_PROGNOSE",
    "ingeschrevenen_HO": "INGESCHREVENEN_HO",
    "instroom_RR": "INSTROOM_RR",
    "instroom_HO": "INSTROOM_HO",
    "tweedejaars_HO": "TWEEDEJAARS_HO",
    "hogerejaars_HO": "HOGEREJAARS_HO",
    "instroom_THO_NW": "INSTROOM_THO_NW",
    "tweedejaars_THO_NW": "TWEEDEJAARS_THO_NW",
    "hogerejaars_THO_NW": "HOGEREJAARS_THO_NW",
}
_SLEUTEL = ("instellingscode", "instellingsnaam", "jaar", "status")
INDICATOREN = tuple(k for k in KOLOMMEN if k not in _SLEUTEL)

_GEPROGNOSTICEERD = " In een prognosejaar het geprognosticeerde aantal (een raming met decimalen)."
DEFINITIES: dict[str, str] = {
    "INSTELLINGSCODE": (
        "Instellingscode (BRIN) van de hbo- of wo-instelling; bij een fusie omgerekend naar de actuele instelling."
    ),
    "INSTELLINGSNAAM": "Huidige naam van de instelling, zoals bekend bij RIO.",
    "JAAR": (
        "Jaar van de peildatum 1 oktober (2025 = 1 oktober 2025, studiejaar 2025/2026). Tellingen 2018-2025, "
        "prognoses 2026-2039 (editie 2026)."
    ),
    "TELLING_OF_PROGNOSE": (
        "Telling (realisatie volgens het 1-cijferbestand ho) of Prognose (instellingsprognose van DUO op basis van de "
        "Referentieraming OCW). Niet optellen over beide; een prognose is geen telling."
    ),
    "INGESCHREVENEN_HO": (
        "Aantal hoofdinschrijvingen in het domein ho: ieder natuurlijk persoon telt één keer." + _GEPROGNOSTICEERD
    ),
    "INSTROOM_RR": (
        "Instromers volgens de telling van de Referentieraming: studenten die van onderwijscategorie wisselen (onder "
        "meer opleidingsvorm of type ho); ieder natuurlijk persoon één keer. Niet de gewone eerstejaars."
        + _GEPROGNOSTICEERD
    ),
    "INSTROOM_HO": (
        "Instromers in het domein ho: studenten die voor het eerst een inschrijving in het hoger onderwijs hebben; "
        "ieder natuurlijk persoon één keer." + _GEPROGNOSTICEERD
    ),
    "TWEEDEJAARS_HO": "Tweedejaars in het domein ho; ieder natuurlijk persoon één keer." + _GEPROGNOSTICEERD,
    "HOGEREJAARS_HO": "Hogerejaars in het domein ho; ieder natuurlijk persoon één keer." + _GEPROGNOSTICEERD,
    "INSTROOM_THO_NW": (
        "Instromers in het domein type-binnen-soort: voor het eerst ingeschreven in deze combinatie van type ho (ad, "
        "ba, ma) en soort ho (hbo, wo); ieder natuurlijk persoon één keer." + _GEPROGNOSTICEERD
    ),
    "TWEEDEJAARS_THO_NW": (
        "Tweedejaars in het domein type-binnen-soort: het tweede jaar ingeschreven in deze combinatie van type ho en "
        "soort ho." + _GEPROGNOSTICEERD
    ),
    "HOGEREJAARS_THO_NW": (
        "Hogerejaars in het domein type-binnen-soort: het derde jaar of later ingeschreven in deze combinatie van type "
        "ho en soort ho." + _GEPROGNOSTICEERD
    ),
}

_HEADERS = {"User-Agent": "onderwijsbronnen (https://github.com/cedanl/onderwijsdata-chat)"}
_TIMEOUT_S = 120
# De editie 2026 is 9 MB; de download stopt hierboven (een kapotte of vreemde server, geen prognosebestand meer).
MAX_BYTES = 50 * 1024 * 1024
HOSTS = frozenset({"duo.nl", "www.duo.nl"})  # ook na een redirect: alleen https op deze hosts
_BESTAND =re.compile(r'href="(/open_onderwijsdata/images/studentenprognoses-(20\d\d)\.xlsx)"')
# Na de link volgen in dezelfde tabelrij de cellen peildatum en publicatiedatum ("1 oktober 2025").
_CEL = re.compile(r"<td[^>]*>\s*([^<]*?)\s*</td>")
_DATUM = re.compile(r"(\d{1,2}) ([a-z]+) (20\d{2})")
_MAANDEN = ("januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober",
            "november", "december")  # fmt: skip
_RIJBREEDTE = 600
_GETAL = re.compile(r"\d+(?:\.\d+)?")


class StudentenprognosesOnbereikbaar(RuntimeError):
    """De pagina of het bestand is niet op te halen: een HTTP-fout, of een soft 404 (HTML in plaats van xlsx)."""


class StudentenprognosesAfwijkend(RuntimeError):
    """De pagina of het bestand wijkt af van de bekende opbouw: de code weigert in plaats van te gokken."""


def datum(tekst: str | None) -> str | None:
    """`29 april 2026` → `29-04-2026`; None als het geen Nederlandse datum is."""
    m = _DATUM.fullmatch(tekst or "")
    if m is None or m[2] not in _MAANDEN:
        return None
    return f"{int(m[1]):02d}-{_MAANDEN.index(m[2]) + 1:02d}-{m[3]}"


def iso(tekst: str | None) -> str | None:
    """`29 april 2026` → `2026-04-29`; None als het geen Nederlandse datum is."""
    dag = datum(tekst)
    return f"{dag[6:]}-{dag[3:5]}-{dag[:2]}" if dag else None


# ── het bestand op de pagina ──────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Bestand:
    """De editie op de pagina: jaar, URL en de datums uit de tabelrij."""

    editie: int
    url: str
    peildatum: str | None  # zoals DUO hem schrijft: 1 oktober 2025 (de laatste telling)
    publicatiedatum: str | None  # 29 april 2026

    @property
    def naam(self) -> str:
        return self.url.rsplit("/", 1)[-1]


def lees_index(pagina: str) -> Bestand:
    """De nieuwste editie op de pagina, met peil- en publicatiedatum uit dezelfde tabelrij."""
    bestanden = []
    for m in _BESTAND.finditer(pagina):
        cellen = [c for c in _CEL.findall(pagina, m.end(), m.end() + _RIJBREEDTE) if _DATUM.fullmatch(c)]
        bestanden.append(
            Bestand(
                editie=int(m[2]),
                url=BASIS + m[1],
                peildatum=cellen[0] if cellen else None,
                publicatiedatum=cellen[1] if len(cellen) > 1 else None,
            )
        )
    if not bestanden:
        raise StudentenprognosesOnbereikbaar("de pagina van DUO noemt geen bestand studentenprognoses-<jaar>.xlsx")
    return max(bestanden, key=lambda b: b.editie)


Haler = Callable[[str], tuple[bytes, str]]  # URL → (inhoud, content-type)


def _alleen_duo(request: httpx.Request) -> None:
    """Elk verzoek, ook dat van een redirect, gaat over https naar `HOSTS`; anders vertrekt het niet."""
    if request.url.scheme != "https" or request.url.host not in HOSTS:
        raise StudentenprognosesOnbereikbaar(
            f"DUO verwees naar {request.url.scheme}://{request.url.host}, niet naar https://duo.nl"
        )


def haal(url: str, *, transport: httpx.BaseTransport | None = None) -> tuple[bytes, str]:
    """De standaard-haler: één GET met timeout en herkenbare naam, redirects alleen binnen duo.nl (`HOSTS`, https),
    en hooguit `MAX_BYTES`: de download stopt zodra het meer wordt.

    `transport` alleen voor tests (`httpx.MockTransport`).
    """
    with (
        httpx.Client(
            headers=_HEADERS,
            timeout=_TIMEOUT_S,
            follow_redirects=True,
            transport=transport,
            event_hooks={"request": [_alleen_duo]},
        ) as client,
        client.stream("GET", url) as antwoord,
    ):
        antwoord.raise_for_status()
        delen: list[bytes] = []
        n = 0
        for deel in antwoord.iter_bytes():
            n += len(deel)
            if n > MAX_BYTES:
                raise StudentenprognosesOnbereikbaar(
                    f"{url.rsplit('/', 1)[-1]} is groter dan {MAX_BYTES} bytes; geen prognosebestand"
                )
            delen.append(deel)
        return b"".join(delen), antwoord.headers.get("content-type", "")


def _veilig(haler: Haler, url: str) -> tuple[bytes, str]:
    try:
        return haler(url)
    except httpx.HTTPError as e:
        raise StudentenprognosesOnbereikbaar(f"DUO antwoordde niet ({type(e).__name__})") from e


def xlsx(inhoud: bytes, soort: str, url: str) -> bytes:
    """De inhoud als het een xlsx-bestand is; een HTML-pagina met HTTP 200 (soft 404) is onbereikbaar."""
    if soort.startswith("text/") or not inhoud.startswith(b"PK"):
        raise StudentenprognosesOnbereikbaar(
            f"DUO gaf geen xlsx-bestand maar {soort or 'onbekende inhoud'} voor {url.rsplit('/', 1)[-1]} (soft 404?)"
        )
    return inhoud


# ── de rijen ──────────────────────────────────────────────────────────────────────────────────────────────────────

Waarde = int | float | None  # None: '<5' in het bestand


@dataclass(frozen=True, slots=True)
class Rij:
    """Eén instelling in één jaar: telling of prognose, met per indicator (`INDICATOREN`) de waarde."""

    instellingscode: str
    instellingsnaam: str
    jaar: int
    soort: str  # TELLING of PROGNOSE
    waarden: tuple[Waarde, ...]

    def waarde(self, indicator: str) -> Waarde:
        return self.waarden[INDICATOREN.index(indicator)]


@dataclass(frozen=True)
class Studentenprognoses:
    """Het gelezen tabblad per instelling van één editie, met wat het tabblad "Gebruik van dit bestand" vastlegt."""

    bestand: Bestand
    rijen: tuple[Rij, ...]
    prognoseversie: str | None
    referentieraming: str | None
    eencijferbestand: str | None
    md5: str
    onbekende_tabbladen: tuple[str, ...] = ()

    @property
    def teljaren(self) -> tuple[int, ...]:
        return tuple(sorted({r.jaar for r in self.rijen if r.soort == TELLING}))

    @property
    def prognosejaren(self) -> tuple[int, ...]:
        return tuple(sorted({r.jaar for r in self.rijen if r.soort == PROGNOSE}))

    def van(self, instellingscode: str) -> tuple[Rij, ...]:
        code = instellingscode.strip().upper()
        return tuple(r for r in self.rijen if r.instellingscode == code)

    def bron(self) -> dict:
        """Waar de tabel vandaan komt, zoals `duo.load` het in `df.attrs['bron']` zet, plus de editie en de raming."""
        b = self.bestand
        return {
            "dataset_id": DATASET,
            "resource_id": TABBLAD,
            "resource_naam": f"{b.naam}, tabblad {TABBLAD} (per instelling)",
            "url": b.url,
            "last_modified": iso(b.publicatiedatum),
            "metadata_modified": None,
            "hash": None,
            "etag": None,
            "md5": self.md5,
            "peilmoment": peilmoment(b),
            "editie": b.editie,
            "prognoseversie": self.prognoseversie,
            "referentieraming": self.referentieraming,
            "teljaren": list(self.teljaren),
            "prognosejaren": list(self.prognosejaren),
        }

    def dataframe(self):
        """De rijen als één pandas-tabel met de kolommen van `KOLOMMEN`; '<5' als -1 (`ONDERDRUKT`)."""
        try:
            import pandas as pd
        except ImportError as e:  # pragma: no cover - afhankelijk van de installatie
            raise ImportError("Installeer pandas: uv add 'onderwijsbronnen[analyse]'") from e
        kolommen = list(KOLOMMEN.values())
        data = [
            (r.instellingscode, r.instellingsnaam, r.jaar, r.soort,
             *(ONDERDRUKT if w is None else float(w) for w in r.waarden))
            for r in self.rijen
        ]  # fmt: skip
        df = pd.DataFrame(data, columns=kolommen)
        df["JAAR"] = df["JAAR"].astype("int64")
        df.attrs["bron"] = self.bron()
        return df


def peilmoment(bestand: Bestand) -> str:
    """'peildatum 1 oktober 2025, gepubliceerd 29-04-2026': de laatste telling en de publicatie van de prognose."""
    delen = [f"peildatum {bestand.peildatum}" if bestand.peildatum else None]
    if gepubliceerd := datum(bestand.publicatiedatum):
        delen.append(f"gepubliceerd {gepubliceerd}")
    return ", ".join(d for d in delen if d) or f"editie {bestand.editie}"


def _tekst(waarde) -> str:
    if waarde is None:
        return ""
    if isinstance(waarde, float) and waarde.is_integer():
        return str(int(waarde))
    return str(waarde).strip()


def _getal(waarde, plek: str) -> Waarde:
    if isinstance(waarde, (int, float)) and not isinstance(waarde, bool):
        if waarde < 0:
            raise StudentenprognosesAfwijkend(f"{plek}: negatief getal {waarde}")
        return waarde
    tekst = _tekst(waarde)
    if tekst == ONDERDRUKT_IN_BESTAND:
        return None
    if not _GETAL.fullmatch(tekst):
        raise StudentenprognosesAfwijkend(f"{plek}: geen getal maar {tekst!r}")
    getal = float(tekst)
    return int(getal) if "." not in tekst else getal


def _toelichting(rijen: list[tuple]) -> dict[str, str]:
    """De paren 'label → waarde' van het tabblad "Gebruik van dit bestand" (prognoseversie, referentieraming)."""
    paren: dict[str, str] = {}
    for rij in rijen:
        cellen = [_tekst(c) for c in rij if _tekst(c)]
        if len(cellen) == 2:
            paren.setdefault(cellen[0].lower(), cellen[1])
    return paren


def _lees_tabblad(rijen: list[tuple]) -> tuple[Rij, ...]:
    if not rijen:
        raise StudentenprognosesAfwijkend(f"tabblad {TABBLAD} is leeg")
    kop = [_tekst(c) for c in rijen[0]]
    while kop and not kop[-1]:
        kop.pop()
    if kop != list(KOLOMMEN):
        raise StudentenprognosesAfwijkend(f"tabblad {TABBLAD}: kop {kop}, verwacht {list(KOLOMMEN)}")
    uit = []
    for n, rij in enumerate(rijen[1:], start=2):
        cellen = list(rij[: len(KOLOMMEN)])
        if not any(_tekst(c) for c in cellen):
            continue
        code, naam, jaar, status = (_tekst(c) for c in cellen[:4])
        if not re.fullmatch(r"\d\d[A-Z]{2}", code):
            raise StudentenprognosesAfwijkend(f"tabblad {TABBLAD}, rij {n}: instellingscode {code!r}")
        if not re.fullmatch(r"20\d\d", jaar):
            raise StudentenprognosesAfwijkend(f"tabblad {TABBLAD}, rij {n}: jaar {jaar!r}")
        if status.lower() not in _STATUS:
            raise StudentenprognosesAfwijkend(f"tabblad {TABBLAD}, rij {n}: status {status!r}")
        waarden = tuple(
            _getal(c, f"tabblad {TABBLAD}, rij {n}, {k}") for k, c in zip(INDICATOREN, cellen[4:], strict=True)
        )
        uit.append(Rij(code, naam, int(jaar), _STATUS[status.lower()], waarden))
    if not uit:
        raise StudentenprognosesAfwijkend(f"tabblad {TABBLAD}: geen rijen")
    teljaren = [r.jaar for r in uit if r.soort == TELLING]
    prognosejaren = [r.jaar for r in uit if r.soort == PROGNOSE]
    if teljaren and prognosejaren and max(teljaren) >= min(prognosejaren):
        raise StudentenprognosesAfwijkend(
            f"tabblad {TABBLAD}: telling tot {max(teljaren)} en prognose vanaf {min(prognosejaren)} lopen door elkaar"
        )
    return tuple(uit)


def lees(inhoud: bytes, bestand: Bestand) -> Studentenprognoses:
    """Het tabblad per instelling van één editie, met de toelichting. Een ontbrekend tabblad of een andere kop is een
    weigering; een onbekend extra tabblad niet (`onbekende_tabbladen`, voor de bron-ping)."""
    try:
        import openpyxl
    except ImportError as e:  # pragma: no cover - afhankelijk van de installatie
        raise ImportError("Installeer openpyxl: uv add 'onderwijsbronnen[duo]'") from e
    from zipfile import BadZipFile

    from openpyxl.utils.exceptions import InvalidFileException

    try:
        boek = openpyxl.load_workbook(io.BytesIO(inhoud), read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError, ValueError, OSError) as e:
        raise StudentenprognosesAfwijkend(f"geen leesbaar xlsx-bestand ({type(e).__name__})") from e
    try:
        namen = list(boek.sheetnames)
        if TABBLAD not in namen:
            raise StudentenprognosesAfwijkend(f"het tabblad {TABBLAD!r} ontbreekt (tabbladen: {namen})")
        blad = boek[TABBLAD]
        blad.reset_dimensions()  # de opgegeven dimensie kan te klein zijn: anders vallen rijen of kolommen weg
        rijen = _lees_tabblad(list(blad.iter_rows(values_only=True)))
        toelichting = _toelichting(list(boek[TOELICHTING].iter_rows(values_only=True))) if TOELICHTING in namen else {}
    finally:
        boek.close()
    onbekend = tuple(n for n in namen if n != TABBLAD and n not in NIET_GELEZEN and n not in _VAST)
    return Studentenprognoses(
        bestand=bestand,
        rijen=rijen,
        prognoseversie=toelichting.get("prognoseversie"),
        referentieraming=toelichting.get("gebruikte referentieraming"),
        eencijferbestand=toelichting.get("gebruikte eencijferbestand"),
        md5=hashlib.md5(inhoud, usedforsecurity=False).hexdigest(),
        onbekende_tabbladen=onbekend,
    )


def index(haler: Haler | None = None) -> Bestand:
    """De nieuwste editie op de pagina van DUO; een HTTP-fout wordt `StudentenprognosesOnbereikbaar`."""
    pagina, _ = _veilig(haler or haal, INDEX)
    return lees_index(pagina.decode("utf-8", errors="replace"))


def laad(haler: Haler | None = None) -> Studentenprognoses:
    """De nieuwste editie: de pagina en het xlsx-bestand (9 MB, alleen tabblad `i` gelezen). `haler` vervangt de
    HTTP-laag; een HTTP-fout of soft 404 wordt `StudentenprognosesOnbereikbaar`."""
    haler = haler or haal
    bestand = index(haler)
    return lees(xlsx(*_veilig(haler, bestand.url), bestand.url), bestand)
