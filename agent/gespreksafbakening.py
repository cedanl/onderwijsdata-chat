"""De afbakening van het gesprek: waarop het laatste antwoord met data rustte (#1351, #1353).

Na een antwoord over één wo-instelling boden de vervolgknoppen "per instelling" en "per type ho" aan, en onder
"Rendement na 5 jaar in het hbo" een vraag over "binnen 4 jaar": de knoppen kwamen uit de voorbeeldvragen van de
catalogus, los van het antwoord. Een vervolgvraag kreeg een nieuw formulier dat de sector opnieuw vroeg, en kon zo
uitkomen bij een mbo-definitie uit het vmbo terwijl het gesprek over het hbo ging.

Na elk antwoord met data legt code hier vast waarop het rustte: het onderwijs (hbo, wo, mbo), de instelling(en), de
schooljaren, de termijn van een rendement, de fase (bachelor, master) en de keuzes op het formulier. Alles uit de vraag
met haar keuzes en uit de toolstappen (agent/uitgangspunt.py), nooit uit modeltekst. De vervolgknoppen
(agent/vervolgvragen.py) en de formulieren (agent/telprofielen, agent/modelformulier.py) lezen haar als vast gegeven;
de woorden van een nieuwe vraag gaan altijd voor. De sessie houdt haar tot het volgende antwoord met data; een nieuw of
heropend gesprek begint zonder.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from tools import catalog, instelling, periode

from .scopevraag import instellingsregister
from .uitgangspunt import afbakeningen

# De sleutel in de sessie.
SESSIE = "gespreksafbakening"

# Waar iemand vandaan komt, is de vooropleiding, niet het onderwijs van de vraag: "uit het mbo", "vanuit het vo", "met
# een havo-diploma", "eerder een andere HO-opleiding".
_HERKOMST = re.compile(
    r"\b(?:uit|vanuit|via|na)\s+(?:het\s+|de\s+)?(?:mbo|hbo|wo|ho|vo|havo|vwo|vmbo)\b(?:-\w+)?"
    r"|\b(?:mbo|hbo|wo|ho|havo|vwo|vmbo)-?(?:diploma|vooropleiding)\w*"
    r"|\beerder\s+(?:een\s+)?(?:andere\s+)?(?:mbo|hbo|wo|ho)\b(?:-\w+)?",
    re.IGNORECASE,
)
_NIVEAUS = (
    (
        "hbo",
        re.compile(r"\bhbo\b|\bhoger\s+beroepsonderwijs\b|\bhogescho(?:ol|len)\b|\bassociate\s+degree", re.IGNORECASE),
    ),
    ("wo", re.compile(r"\bwo\b|\bwetenschappelijk\s+onderwijs\b|\buniversiteit(?:en)?\b", re.IGNORECASE)),
    ("mbo", re.compile(r"\bmbo\b|\bmiddelbaar\s+beroepsonderwijs\b|\broc(?:['’]?s)?\b", re.IGNORECASE)),
)
_HO = re.compile(r"\bho\b|\bhoger\s+onderwijs\b", re.IGNORECASE)
_FASEN = (
    ("bachelor", re.compile(r"\bbachelor\w*|\b(?:hbo|wo)-?ba\b|\bpropedeuse\b", re.IGNORECASE)),
    ("master", re.compile(r"\bmaster\w*|\b(?:hbo|wo)-?ma\b", re.IGNORECASE)),
)
_TELWOORDEN = {"een": 1, "twee": 2, "drie": 3, "vier": 4, "vijf": 5, "zes": 6, "zeven": 7, "acht": 8, "negen": 9}
# De termijn van een rendement: "na 5 jaar", "binnen vier jaar", of een CBS-peilmoment "5 jaar na start".
_TERMIJN = re.compile(
    rf"\b(?:na|binnen)\s+(\d+|{'|'.join(_TELWOORDEN)}|tien)\s+jaar\b|\b(\d+)\s+jaar\s+na\s+(?:de\s+)?start\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Gespreksafbakening:
    """Waarop het laatste antwoord met data rustte; leeg (de standaard) als er nog geen was."""

    vraag: str = ""  # de beantwoorde vraag met haar keuzes
    keuzes: tuple[str, ...] = ()  # de opties die de gebruiker op het formulier koos
    sectoren: frozenset[str] = frozenset()  # hbo, wo, mbo
    instellingen: tuple[str, ...] = ()  # de namen (een code als de bron geen naam gaf)
    perioden: tuple[int, ...] = ()  # de startjaren van de schooljaren van de selecties
    termijnen: frozenset[int] = frozenset()  # de termijn van een rendement, in jaren
    fasen: frozenset[str] = frozenset()  # bachelor, master
    waarden: tuple[str, ...] = ()  # wat de selecties verder vastleggen (CBS-labels als "Techniek")

    @property
    def tekst(self) -> str:
        """De vraag met haar keuzes, het onderwijs, de instellingen en de schooljaren als tekst: zo leest een
        telvraagprofiel (`bepaald`) wat het vorige antwoord vastlegde, met dezelfde regels als voor de vraag zelf."""
        jaren = [periode.label(j) for j in (self.perioden[:1] + self.perioden[-1:] if self.perioden else ())]
        return " ".join([self.vraag, *sorted(self.sectoren), *self.instellingen, *dict.fromkeys(jaren)]).strip()


def niveaus(tekst: str) -> frozenset[str]:
    """Het onderwijs dat de tekst noemt (hbo, wo, mbo; "ho" en "hoger onderwijs" zijn hbo en wo), zonder de
    vooropleiding ("uit het mbo", "met een havo-diploma")."""
    kaal = _HERKOMST.sub(" ", tekst)
    uit = {naam for naam, patroon in _NIVEAUS if patroon.search(kaal)}
    if _HO.search(kaal):
        uit |= {"hbo", "wo"}
    return frozenset(uit)


def fasen(tekst: str) -> frozenset[str]:
    """De opleidingsfasen die de tekst noemt: bachelor, master."""
    return frozenset(naam for naam, patroon in _FASEN if patroon.search(tekst))


def termijnen(tekst: str) -> frozenset[int]:
    """De termijnen van een rendement die de tekst noemt, in jaren ("na 5 jaar", "binnen vier jaar")."""
    uit: set[int] = set()
    for m in _TERMIJN.finditer(tekst):
        woord = (m.group(1) or m.group(2)).lower()
        uit.add(int(woord) if woord.isdigit() else _TELWOORDEN.get(woord, 10))
    return frozenset(uit)


def _instellingen(codes: dict[str, str], vraag: str) -> tuple[tuple[str, ...], frozenset[str]]:
    """De instellingen van het antwoord en hun soort onderwijs uit het register.

    De selecties gaan voor; zonder instelling daarin de instellingen die de vraag bij naam noemt. Het register laadt
    alleen als er een instelling is."""
    if codes:
        register = instellingsregister()
        soorten = {
            str(i["type"]) for i in register if i.get("type") and set(i.get("instellingscodes") or ()) & set(codes)
        }
        return tuple(naam or code for code, naam in codes.items()), frozenset(soorten)
    genoemd = instelling.genoemde_namen(vraag) if vraag else set()
    if not genoemd:
        return (), frozenset()
    register = [i for i in instellingsregister() if i["naam"] in genoemd]
    return tuple(str(i["naam"]) for i in register), frozenset(str(i["type"]) for i in register if i.get("type"))


def uit_beurt(vraag: str, keuzes: list[str], tekst: str, steps: list[tuple[str, str]]) -> Gespreksafbakening:
    """De afbakening van een beantwoorde beurt: uit de vraag met haar keuzes en de toolstappen waarop `tekst` rust.

    Het onderwijs komt uit de instelling als er een is, anders uit wat de selecties vastleggen, dan uit de vraag, en
    pas daarna uit de titel van de geladen dataset: het eerste dat iets noemt, wint."""
    per = afbakeningen(tekst, steps)
    codes = {code: naam for a in per.values() for code, naam in a.instellingen.items()}
    waarden = tuple(dict.fromkeys(w for a in per.values() for w in [*a.waarden, *a.niveaus]))
    jaren = tuple(sorted({j for a in per.values() for known in a.perioden for j in known.schooljaren or ()}))
    gekozen = tuple(k for k in keuzes if k)
    met_keuzes = " ".join([vraag, *(k for k in gekozen if k not in vraag)])
    namen, soorten = _instellingen(codes, met_keuzes)
    titels = " ".join(catalog.bron_titel(dataset) for dataset in per if dataset)
    sectoren = soorten or niveaus(" ".join(waarden)) or niveaus(met_keuzes) or niveaus(titels)
    alles = " ".join([met_keuzes, *waarden])
    return Gespreksafbakening(
        vraag=met_keuzes,
        keuzes=gekozen,
        sectoren=sectoren & {"hbo", "wo", "mbo"},
        instellingen=namen,
        perioden=jaren,
        termijnen=termijnen(alles),
        fasen=fasen(alles),
        waarden=waarden,
    )
