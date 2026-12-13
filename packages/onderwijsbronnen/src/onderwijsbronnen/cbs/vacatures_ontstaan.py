"""Ontstane vacatures per jaar en beroep uit CBS 85081NED "Ontstane vacatures; beroepenindeling ROA-CBS 2014 (BRC 2014),
SBI 2008" (#1682), landelijk.

De rekenstappen van onderwijsdata-chat (get_ontstane_vacatures) en van de snippet die een gebruiker zelf draait: één
implementatie. De functies rekenen op de antwoorden van de CBS-client; wie ze aanroept, haalt de tabel zelf op:

    from onderwijsbronnen.cbs import client, ontstane_tabel, ontstane_vacatures

    dataset = "85081NED"
    tabel = ontstane_tabel(
        client.properties(dataset),
        client.dimension(dataset, "Beroepenindeling"),
        client.get(dataset, "Perioden"),
        client.data(dataset, **{"$filter": FILTER}),
    )
    df = ontstane_vacatures(tabel, "segment", beroep="07")

- Een stroom, geen stand: het aantal vacatures dat in het jaar ontstond (de som van de vier kwartalen).
- De eenheid komt uit de metadata van de tabel (`Unit` van de meetwaarde): "x 1 000" is een aantal in duizendtallen
  (64,3 → 64.300), "aantal" een gewoon aantal; een andere eenheid is een fout, geen gok.
- Alleen alle economische activiteiten (A-U, `SBI_TOTAAL`): de bedrijfstak doet hier niet mee.
- De BRC 2014 kent beroepsklassen (twee cijfers, "07 Technische beroepen") en daaronder beroepssegmenten (drie cijfers,
  "072 Vakspecialisten natuur en techniek"); het segment hoort bij de klasse met dezelfde eerste twee cijfers.
- Voorlopig: een jaar dat CBS in de Perioden-dimensie "Voorlopig" (of "Nader voorlopig") noemt.
- Een lege of ontbrekende cel is "geen gegevens" (None), nooit 0.

`ontstane_vacatures` vraagt pandas (`onderwijsbronnen[analyse]`); de rest niet.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

DATASET = "85081NED"
SBI = "BedrijfstakkenBranchesSBI2008"
BEROEP = "Beroepenindeling"
PERIODEN = "Perioden"
MEETWAARDE = "OntstaneVacatures_1"
SBI_TOTAAL = "T001081"  # A-U Alle economische activiteiten
FILTER = f"{SBI} eq '{SBI_TOTAAL}'"
# De eenheden die deze code kent, zonder spaties en in kleine letters, met hun factor naar een aantal.
EENHEDEN = {"x1000": 1000, "aantal": 1}
GEEN_GEGEVENS = "geen gegevens"
VOORLOPIG = "voorlopig"
DEFINITIEF = "definitief"
TOTAAL = "totaal"
KLASSE = "klasse"
SEGMENT = "segment"
_BEROEPSCODE = re.compile(r"^(\d{2,3})\s+(.+)$")
_PERIODESTATUS = {True: "Voorlopig", False: "Definitief"}  # zoals CBS de Periodestatus schrijft
KOLOMMEN = ["BEROEP", "NIVEAU", "KLASSE", "Perioden", "Periodestatus", "ONTSTANE_VACATURES"]


@dataclass(frozen=True)
class Jaar:
    code: str  # "2025JJ00"
    titel: str  # "2025"
    voorlopig: bool

    @property
    def status(self) -> str:
        return VOORLOPIG if self.voorlopig else DEFINITIEF


@dataclass(frozen=True)
class Beroep:
    sleutel: str  # de sleutel van CBS: "A000239"
    code: str  # "07", "072"; leeg voor het totaal
    naam: str  # "Technische beroepen", zoals CBS hem schrijft (ook afgekort)
    niveau: str  # TOTAAL, KLASSE of SEGMENT

    @property
    def label(self) -> str:
        return f"{self.code} {self.naam}" if self.code else self.naam

    @property
    def klasse(self) -> str | None:
        """De code van de beroepsklasse waar een segment onder valt ("07" bij "072"); None voor het totaal."""
        return self.code[:2] if self.code else None


@dataclass(frozen=True)
class Waarde:
    """Het aantal ontstane vacatures in één jaar; None is "geen gegevens", nooit 0."""

    jaar: Jaar
    vacatures: int | None

    @property
    def status(self) -> str:
        return GEEN_GEGEVENS if self.vacatures is None else self.jaar.status


@dataclass(frozen=True)
class Ontstaantabel:
    jaren: tuple[Jaar, ...]  # in de volgorde van CBS, van oud naar nieuw
    beroepen: tuple[Beroep, ...]  # in de volgorde van CBS: het totaal, dan elke klasse met haar segmenten
    waarden: dict[tuple[str, str], float]  # (beroep, jaar) → in de eenheid van CBS; een lege cel staat er niet in
    eenheid: str  # zoals CBS haar noemt: "x 1 000"
    factor: int  # van de eenheid naar een aantal


def eenheidsfactor(eenheid: str) -> int:
    """De factor van de CBS-eenheid naar een aantal: "x 1 000" → 1000, "aantal" → 1; een andere eenheid is een fout."""
    sleutel = re.sub(r"\s+", "", eenheid or "").lower()
    if sleutel not in EENHEDEN:
        raise ValueError(f"{DATASET}: onbekende eenheid {eenheid!r} voor {MEETWAARDE}")
    return EENHEDEN[sleutel]


def _eenheid(properties: Iterable[dict]) -> str:
    eigen = next((p for p in properties if str(p.get("Key") or "").strip() == MEETWAARDE), None)
    if eigen is None:
        raise ValueError(f"{DATASET}: geen meetwaarde {MEETWAARDE} in DataProperties")
    return str(eigen.get("Unit") or "").strip()


def _beroep(sleutel: str, titel: str) -> Beroep:
    if not (gevonden := _BEROEPSCODE.match(titel)):
        return Beroep(sleutel, "", titel, TOTAAL)
    code, naam = gevonden.groups()
    return Beroep(sleutel, code, naam, KLASSE if len(code) == 2 else SEGMENT)


def ontstane_tabel(
    properties: Iterable[dict], beroepen: dict[str, str], perioden: Iterable[dict], cellen: Iterable[dict]
) -> Ontstaantabel:
    """De tabel uit de antwoorden van de CBS-client: `client.properties(dataset)`, `client.dimension(dataset, BEROEP)`,
    `client.get(dataset, PERIODEN)` en `client.data(dataset, **{"$filter": FILTER})`.

    Een ValueError bij een onbekende eenheid, of als er geen cijfers voor alle economische activiteiten zijn.
    """
    eenheid = _eenheid(properties)
    factor = eenheidsfactor(eenheid)
    jaren = tuple(
        Jaar(str(r["Key"]).strip(), str(r["Title"]).strip(), "voorlopig" in str(r.get("Status") or "").lower())
        for r in perioden
    )
    waarden = {
        (str(r[BEROEP]), str(r[PERIODEN])): float(r[MEETWAARDE])
        for r in cellen
        if r.get(MEETWAARDE) is not None and str(r.get(SBI)) == SBI_TOTAAL
    }
    if not waarden:
        raise ValueError(f"{DATASET}: geen cijfers voor alle economische activiteiten")
    return Ontstaantabel(jaren, tuple(_beroep(k, t) for k, t in beroepen.items()), waarden, eenheid, factor)


def beroepen(tabel: Ontstaantabel, niveau: str | None = None) -> list[Beroep]:
    """De beroepen van de BRC 2014 in de volgorde van CBS; met `niveau` alleen de klassen of de segmenten."""
    return [b for b in tabel.beroepen if niveau is None or b.niveau == niveau]


def totaal(tabel: Ontstaantabel) -> Beroep:
    return next(b for b in tabel.beroepen if b.niveau == TOTAAL)


def segmenten(tabel: Ontstaantabel, klasse: Beroep) -> list[Beroep]:
    """De beroepssegmenten onder een beroepsklasse."""
    return [b for b in beroepen(tabel, SEGMENT) if b.klasse == klasse.code]


def klasse_van(tabel: Ontstaantabel, segment: Beroep) -> Beroep | None:
    return next((b for b in beroepen(tabel, KLASSE) if b.code == segment.klasse), None)


def waarden(tabel: Ontstaantabel, beroep: Beroep) -> list[Waarde]:
    """Het aantal ontstane vacatures per jaar, van oud naar nieuw; een jaar zonder cijfer is "geen gegevens"."""

    def aantal(jaar: Jaar) -> int | None:
        cel = tabel.waarden.get((beroep.sleutel, jaar.code))
        return None if cel is None else round(cel * tabel.factor)

    return [Waarde(jaar, aantal(jaar)) for jaar in tabel.jaren]


def selectie(tabel: Ontstaantabel, beroep: Beroep | None, niveau: str = SEGMENT) -> list[Beroep]:
    """Het totaal, en dan het gevraagde beroep (een klasse met haar segmenten, tenzij `niveau` klasse is) of alle
    beroepen op `niveau`."""
    geheel = totaal(tabel)
    if beroep is None:
        return [geheel, *beroepen(tabel, niveau)]
    if beroep.niveau == KLASSE and niveau == SEGMENT:
        return [geheel, beroep, *segmenten(tabel, beroep)]
    return [geheel, beroep]


def klasselabel(tabel: Ontstaantabel, beroep: Beroep) -> str | None:
    """Het label van de klasse boven een segment; None voor het totaal en een klasse."""
    if beroep.niveau != SEGMENT:
        return None
    klasse = klasse_van(tabel, beroep)
    return klasse.label if klasse else None


def ontstaanframe(tabel: Ontstaantabel, gekozen: list[Beroep]):
    """Per beroep en jaar één rij, met de status van het jaar en het aantal (leeg: geen gegevens), als pandas-DataFrame
    met de aantallen als geheel getal met lege cellen (`Int64`)."""
    import pandas as pd

    rijen = [
        {
            "BEROEP": beroep.label,
            "NIVEAU": beroep.niveau,
            "KLASSE": klasselabel(tabel, beroep),
            "Perioden": waarde.jaar.titel,
            "Periodestatus": _PERIODESTATUS[waarde.jaar.voorlopig],
            "ONTSTANE_VACATURES": waarde.vacatures,
        }
        for beroep in gekozen
        for waarde in waarden(tabel, beroep)
    ]
    frame = pd.DataFrame(rijen, columns=KOLOMMEN)
    frame["ONTSTANE_VACATURES"] = frame["ONTSTANE_VACATURES"].astype("Int64")
    return frame


def ontstane_vacatures(tabel: Ontstaantabel, niveau: str = SEGMENT, beroep: str | None = None):
    """De ontstane vacatures per jaar als DataFrame: het totaal en alle beroepen op `niveau` ("segment" of "klasse"), of
    met `beroep` (een BRC-code als "07" of "072") dat beroep, een klasse op niveau segment met haar segmenten."""
    if niveau not in (SEGMENT, KLASSE):
        raise ValueError(f"{DATASET}: niveau {niveau!r} is onbekend; kies {SEGMENT!r} of {KLASSE!r}")
    gevonden = None
    if beroep is not None:
        gevonden = next((b for b in tabel.beroepen if b.niveau != TOTAAL and b.code == beroep), None)
        if gevonden is None:
            raise ValueError(f"{DATASET}: geen beroep met BRC-code {beroep!r}")
    return ontstaanframe(tabel, selectie(tabel, gevonden, niveau))
