"""Openstaande vacatures per regio en SBI-sectie uit CBS 83599NED "Openstaande vacatures; SBI 2008, regio" (#1682).

De rekenstappen van onderwijsdata-chat (de arbeidsmarktdashboards en get_vacatures) en van de snippet die een
gebruiker zelf draait: één implementatie. De functies rekenen op de antwoorden van de CBS-client; wie ze aanroept,
haalt de tabel zelf op:

    from onderwijsbronnen.cbs import client, openstaande_tabel, openstaande_vacatures

    dataset = "83599NED"
    tabel = openstaande_tabel(
        client.dimension(dataset, "BedrijfstakkenBranchesSBI2008"),
        client.dimension(dataset, "RegioS"),
        client.get(dataset, "Perioden"),
        client.data(dataset, **{"$filter": LAADFILTER}),
    )
    df = openstaande_vacatures(tabel, "Gelderland", sectie="Q")

- CBS geeft de vacatures in duizendtallen met één decimaal; hier staan ze als aantal (34,4 → 34.400).
- Per regio en sectie het laatste kwartaal en het gemiddelde van de laatste `GEMIDDELD_OVER` kwartalen, elk met zijn
  perioden. Het laatste kwartaal is het jongste kwartaal waarin de provincies cijfers hebben, voor elke regio hetzelfde
  (Nederland, NL01, volgt dezelfde publicatie).
- Voorlopig: een periode die CBS in de Perioden-dimensie "Voorlopig" noemt. Een gemiddelde is voorlopig als één van
  zijn kwartalen dat is.
- Een lege of ontbrekende cel is "geen gegevens" (None), nooit 0; een gemiddelde over een kwartaal zonder cijfer ook,
  want een gemiddelde over minder kwartalen is een ander getal.

`openstaande_vacatures` vraagt pandas (`onderwijsbronnen[analyse]`); de rest niet.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

DATASET = "83599NED"
SBI = "BedrijfstakkenBranchesSBI2008"
REGIO = "RegioS"
PERIODEN = "Perioden"
MEETWAARDE = "OpenstaandeVacatures_1"
_PER = 1000  # de eenheid van de meetwaarde: x 1000
# De regiocodes van de provincies beginnen met PV, de landsdelen met LD.
PROVINCIEFILTER = "substringof('PV',RegioS)"
# De provincies en Nederland. CBS vult de regiocode op tot 'NL01  ': daarom substringof, geen eq.
LAADFILTER = f"{PROVINCIEFILTER} or substringof('NL01',RegioS)"
LANDELIJK_CODE = "NL01"
LANDELIJK = "Nederland"  # de naam van de landelijke regio als CBS NL01 geen titel geeft
_PROVINCIE_ACHTER = " (PV)"
TOTAAL = "A-U"  # alle economische activiteiten
_STATUS_VOORLOPIG = "Voorlopig"
GEMIDDELD_OVER = 4  # kwartalen in het gemiddelde
GEEN_GEGEVENS = "geen gegevens"
VOORLOPIG = "voorlopig"
DEFINITIEF = "definitief"
# De maten in de tabel en de Periodestatus zoals CBS haar schrijft.
LAATSTE_KWARTAAL = "laatste kwartaal"
GEMIDDELDE = f"gemiddelde van {GEMIDDELD_OVER} kwartalen"
_PERIODESTATUS = {True: "Voorlopig", False: "Definitief"}
KOLOMMEN = ["PROVINCIE", "SECTIE", "MAAT", "Perioden", "Periodestatus", "VACATURES"]


@dataclass(frozen=True)
class Periode:
    code: str  # "2026KW03"
    titel: str  # "2026 3e kwartaal"
    voorlopig: bool


@dataclass(frozen=True)
class Waarde:
    """Het aantal openstaande vacatures over één of meer kwartalen; None is "geen gegevens", nooit 0."""

    perioden: tuple[Periode, ...]
    vacatures: int | None

    @property
    def voorlopig(self) -> bool:
        return any(p.voorlopig for p in self.perioden)

    @property
    def status(self) -> str:
        if self.vacatures is None:
            return GEEN_GEGEVENS
        return VOORLOPIG if self.voorlopig else DEFINITIEF

    def als_dict(self) -> dict:
        return {
            "periode": periodetekst(self.perioden),
            "perioden": [p.titel for p in self.perioden],
            "vacatures": self.vacatures,
            "voorlopig": self.voorlopig,
            "status": self.status,
        }


@dataclass(frozen=True)
class Sectie:
    """Eén SBI-sectie (of het totaal A-U) in een regio: het laatste kwartaal en het gemiddelde."""

    code: str  # "C", of "A-U" voor het totaal
    naam: str  # "Industrie"
    laatste: Waarde
    gemiddelde: Waarde

    @property
    def label(self) -> str:
        return f"{self.code} {self.naam}"


@dataclass(frozen=True)
class Provinciestand:
    provincie: str  # zoals CBS haar spelt, zonder "(PV)"; of de naam van NL01
    laatste: Periode
    gemiddeld_over: tuple[Periode, ...]
    totaal: Sectie
    secties: tuple[Sectie, ...]  # A t/m S, in de volgorde van CBS


@dataclass(frozen=True)
class Vacaturetabel:
    perioden: tuple[Periode, ...]  # in de volgorde van CBS, van oud naar nieuw
    secties: dict[str, tuple[str, str]]  # sleutel → (code, naam)
    provincies: dict[str, str]  # sleutel → naam
    landelijk: str | None  # de naam van NL01 ("Nederland"); None als de tabel hem niet heeft
    waarden: dict[tuple[str, str, str], float]  # (regio, sbi, periode) → duizendtallen; een lege cel staat er niet in
    laatste: int  # index in `perioden` van het jongste kwartaal met cijfers


def _sectie(titel: str) -> tuple[str, str]:
    """ "C Industrie" → ("C", "Industrie"); "A-U Alle economische activiteiten" → ("A-U", …)."""
    code, _, naam = titel.partition(" ")
    return code, naam


def periodetekst(perioden: tuple[Periode, ...] | list[Periode]) -> str:
    """ "2026 3e kwartaal", of voor een gemiddelde "2025 4e kwartaal t/m 2026 3e kwartaal"."""
    if not perioden:
        return ""
    if len(perioden) == 1:
        return perioden[0].titel
    return f"{perioden[0].titel} t/m {perioden[-1].titel}"


def openstaande_tabel(
    secties: dict[str, str], regios: dict[str, str], perioden: Iterable[dict], cellen: Iterable[dict]
) -> Vacaturetabel:
    """De tabel uit de antwoorden van de CBS-client: `client.dimension(dataset, SBI)`, `client.dimension(dataset, REGIO)`,
    `client.get(dataset, PERIODEN)` en `client.data(dataset, **{"$filter": LAADFILTER})`.

    Een ValueError als de provincies in geen enkel kwartaal cijfers hebben.
    """
    provincies = {k: t.removesuffix(_PROVINCIE_ACHTER) for k, t in regios.items() if t.endswith("(PV)")}
    landelijk = (regios[LANDELIJK_CODE] or LANDELIJK) if LANDELIJK_CODE in regios else None
    reeks = tuple(
        Periode(str(r["Key"]).strip(), str(r["Title"]).strip(), str(r.get("Status") or "").strip() == _STATUS_VOORLOPIG)
        for r in perioden
    )
    waarden = {
        (str(r[REGIO]), str(r[SBI]), str(r[PERIODEN])): float(r[MEETWAARDE])
        for r in cellen
        if r.get(MEETWAARDE) is not None
    }
    # Het laatste kwartaal komt van de provincies: de dashboards tonen het, en Nederland volgt dezelfde publicatie.
    met_cijfers = {periode for (regio, _, periode) in waarden if regio in provincies}
    laatste = max((i for i, p in enumerate(reeks) if p.code in met_cijfers), default=-1)
    if laatste < 0:
        raise ValueError(f"{DATASET}: geen cijfers voor de provincies")
    return Vacaturetabel(reeks, {k: _sectie(t) for k, t in secties.items()}, provincies, landelijk, waarden, laatste)


def venster(tabel: Vacaturetabel) -> tuple[Periode, ...]:
    """De laatste GEMIDDELD_OVER kwartalen, tot en met het laatste kwartaal met cijfers."""
    return tabel.perioden[max(tabel.laatste - GEMIDDELD_OVER + 1, 0) : tabel.laatste + 1]


def _aantal(tabel: Vacaturetabel, regio: str, sbi: str, perioden: tuple[Periode, ...]) -> int | None:
    """Het gemiddelde aantal over `perioden`; None als één kwartaal geen cijfer heeft of het venster te kort is."""
    cellen = [tabel.waarden.get((regio, sbi, p.code)) for p in perioden]
    if not cellen or any(c is None for c in cellen):
        return None
    return round(sum(c for c in cellen if c is not None) / len(cellen) * _PER)


def regio(tabel: Vacaturetabel, naam: str) -> str | None:
    """De regiosleutel bij een naam zoals de tabel hem spelt (een provincie zonder "(PV)", of de naam van NL01); None
    als de tabel hem niet heeft."""
    if tabel.landelijk is not None and naam == tabel.landelijk:
        return LANDELIJK_CODE
    return next((k for k, n in tabel.provincies.items() if n == naam), None)


def stand(tabel: Vacaturetabel, regio: str) -> Provinciestand:
    """De vacatures in één regio (een provinciesleutel, of NL01), per SBI-sectie en in totaal."""
    naam = tabel.landelijk if regio == LANDELIJK_CODE else tabel.provincies.get(regio)
    if naam is None:
        raise ValueError(f"{DATASET}: geen regio {regio!r} in {REGIO}")
    laatste = (tabel.perioden[tabel.laatste],)
    gemiddeld_over = venster(tabel)
    if len(gemiddeld_over) < GEMIDDELD_OVER:
        gemiddeld_over = ()  # minder kwartalen dan het gemiddelde vraagt: geen gemiddelde

    def sectie(sleutel: str) -> Sectie:
        code, sectienaam = tabel.secties[sleutel]
        return Sectie(
            code=code,
            naam=sectienaam,
            laatste=Waarde(laatste, _aantal(tabel, regio, sleutel, laatste)),
            gemiddelde=Waarde(gemiddeld_over, _aantal(tabel, regio, sleutel, gemiddeld_over)),
        )

    totaal = next((k for k, (code, _) in tabel.secties.items() if code == TOTAAL), None)
    if totaal is None:
        raise ValueError(f"{DATASET}: geen totaal {TOTAAL} in {SBI}")
    return Provinciestand(
        provincie=naam,
        laatste=laatste[0],
        gemiddeld_over=gemiddeld_over,
        totaal=sectie(totaal),
        secties=tuple(sectie(k) for k, (code, _) in tabel.secties.items() if len(code) == 1),
    )


def secties(stand: Provinciestand, gekozen: Sectie | None = None) -> list[Sectie]:
    """Het totaal staat er altijd bij, zodat een sectie een deel van iets is; zonder gekozen sectie alle secties."""
    if gekozen is None:
        return [stand.totaal, *stand.secties]
    return [stand.totaal] if gekozen == stand.totaal else [stand.totaal, gekozen]


def vacaturerijen(stand: Provinciestand, secties: list[Sectie]) -> list[dict]:
    """Per sectie twee rijen: het laatste kwartaal en het gemiddelde, met periode, status en aantal (None: geen
    gegevens)."""
    rijen = []
    for sectie in secties:
        for maat, waarde in ((LAATSTE_KWARTAAL, sectie.laatste), (GEMIDDELDE, sectie.gemiddelde)):
            rijen.append(
                {
                    "PROVINCIE": stand.provincie,
                    "SECTIE": sectie.label,
                    "MAAT": maat,
                    "Perioden": periodetekst(waarde.perioden),
                    "Periodestatus": _PERIODESTATUS[waarde.voorlopig] if waarde.perioden else None,
                    "VACATURES": waarde.vacatures,
                }
            )
    return rijen


def vacatureframe(rijen: list[dict]):
    """De rijen als pandas-DataFrame, met de aantallen als geheel getal met lege cellen (`Int64`)."""
    import pandas as pd

    tabel = pd.DataFrame(rijen, columns=KOLOMMEN)
    tabel["VACATURES"] = tabel["VACATURES"].astype("Int64")
    return tabel


def openstaande_vacatures(tabel: Vacaturetabel, regio_naam: str, sectie: str | None = None):
    """De openstaande vacatures van één regio als DataFrame: het totaal en de gekozen SBI-sectie (een code als "Q", of
    "A-U"), of zonder sectie alle secties; per sectie het laatste kwartaal en het gemiddelde.

    `regio_naam` zoals de tabel hem spelt: een provincie zonder "(PV)" ("Fryslân"), of de naam van NL01 ("Nederland").
    """
    sleutel = regio(tabel, regio_naam)
    if sleutel is None:
        raise ValueError(f"{DATASET}: geen regio {regio_naam!r}; kies uit {sorted(tabel.provincies.values())}")
    uitslag = stand(tabel, sleutel)
    gekozen = None
    if sectie is not None:
        gekozen = next((s for s in (uitslag.totaal, *uitslag.secties) if s.code == sectie), None)
        if gekozen is None:
            raise ValueError(f"{DATASET}: geen SBI-sectie {sectie!r}; kies uit {[s.code for s in uitslag.secties]}")
    return vacatureframe(vacaturerijen(uitslag, secties(uitslag, gekozen)))
