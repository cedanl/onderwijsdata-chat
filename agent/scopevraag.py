"""Verduidelijking als slots-controle in code (#348): dezelfde vage vraag, altijd dezelfde eerste stap.

Of de scopevraag in de eerste ronde komt, lag bij het model: "Hoeveel studenten heeft Utrecht?" gaf
de ene run negentien toolaanroepen zonder antwoord en de andere een goede verduidelijking (audit 12).
Hier leest code de vraag vóór het model haar ziet, op twee slots:

- **scope**: een plaatsnaam die in meer dan één instellingsnaam uit het register zit (Utrecht,
  Groningen, Amsterdam, Twente), terwijl de vraag geen instelling noemt: de kaart vraagt instelling
  of woonplaats, met de instellingen uit het register als opties. Niet als de vraag de plaats al een gebied
  noemt ("provincie Utrecht") of over de arbeidsmarkt gaat (UWV-vacatures): dan dekt geen optie haar (#953).
  Ook niet als ze een soort instelling in het meervoud noemt ("de hogescholen in Utrecht", #1106): dat is een
  vergelijking van alle instellingen van die soort, en die vraag gaat zelf naar het model.
- **maat**: een kort thema zonder maat ("studentenwelzijn", `interpretatie.is_vaag`): de kaart vraagt
  welke maat, met de catalogusrecords die `search_catalog` bovenaan zet als opties.
De vaste vragen over wat er geteld wordt (de fase van de instroom #743, de afbakening van een telling #1049) staan in
de telvraagprofielen (agent/telprofielen): `Kaart` hieronder is ook hun vorm.

Een vraag die zelf een dataset noemt (het woord dataset of catalogus, of een ID als `85421NED` of
`studentenwelzijn_2025`) krijgt geen kaart (#1021): de gebruiker koos de data al.

De opties komen uit het register en de catalogus, dus ze zijn altijd geldig; het model formuleert na
de keuze het antwoord en beslist niet óf de vraag komt. Alle open slots komen samen in één formulier (#1306,
agent/formulier.py), en een vraag krijgt er hoogstens één; een slot dat het profiel al bepaalt (de instelling, de sector)
komt niet. De vaste plannen voor de aanbevolen
startvragen, het tweede deel van #348, wachten op het besluit in #349.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from data.instellingen import get_all
from tools import catalog, instelling, scopeprofiel

from .interpretatie import is_vaag

# Een vraag naar een aantal of een telling: dan maakt het uit of een plaats een instelling of een gebied is.
_MAAT = re.compile(
    r"\b(hoeveel|aantal(?:len)?|studenten|leerlingen|deelnemers|ingeschreven\w*|inschrijving\w*|instroom|"
    r"uitstroom|uitval|eerstejaars|gediplomeerd\w*|diploma\w*)\b",
    re.IGNORECASE,
)
# Woorden uit instellingsnamen die geen plaats zijn: soort, richting, rechtsvorm, land.
_GENERIEK = frozenset(
    {
        "hogeschool",
        "hogescholen",
        "universiteit",
        "universiteiten",
        "roc",
        "aoc",
        "college",
        "academie",
        "instituut",
        "school",
        "scholen",
        "stichting",
        "nederland",
        "nederlandse",
        "holland",
        "midden",
        "noord",
        "zuid",
        "oost",
        "west",
        "christelijke",
        "katholieke",
        "gereformeerde",
        "protestants",
        "vrije",
        "rijks",
        "open",
        "technische",
        "internationale",
        "kunsten",
        "arts",
        "university",
        "applied",
        "sciences",
    }
)
# Een vraag over de arbeidsmarkt telt vacatures of beroepen, geen studenten of instellingen: de plaats is dan een
# gebied voor UWV of ROA (#953). Geen "beroeps\w*": hoger beroepsonderwijs is een sector, geen arbeidsmarkt.
_ARBEIDSMARKT = re.compile(r"\b(vacature\w*|uwv|arbeidsmarkt\w*|beroep(?:en|encluster\w*)?)\b", re.IGNORECASE)
# Een soort instelling in het meervoud ("de hogescholen in Utrecht", "roc's in Twente") vraagt naar alle instellingen
# van die soort in de plaats (#1106): een kaart met één instelling of de woonplaats liet die vergelijking weg.
_MEERVOUD = re.compile(r"\b(?:hogescholen|universiteiten|roc(?:['’]?s))\b", re.IGNORECASE)
# Een vraag over opleidingen in een plaats (numerus fixus, toelating, tevredenheid; #1605): de Studiekeuzedatabase
# filtert op de plaats van de vestiging (`get_studiekeuze` met `plaats`), over alle instellingen. Een telling van
# personen ("hoeveel studenten volgen een opleiding in Utrecht") blijft de vraag naar instelling of woonplaats.
_OPLEIDINGSVRAAG = re.compile(
    r"\b(opleiding\w*|numerus\s+fixus|toelating\w*|toelaatbaar|tevreden\w*|nse|studiekeuze\w*|loting|"
    r"decentrale\s+selectie|studeren)\b",
    re.IGNORECASE,
)
_TELLING_VAN_PERSONEN = re.compile(
    r"\b(?:hoeveel|aantal(?:len)?)\s+(?:\w+[\s-]+){0,2}?(?:studenten|leerlingen|deelnemers|eerstejaars|mensen)\b|"
    r"\b(?:studentenaantal\w*|ingeschreven\w*|inschrijving\w*|instroom|uitstroom|uitval|gediplomeerd\w*|diploma\w*)\b",
    re.IGNORECASE,
)
MIN_LETTERS = 4
_MAX_INSTELLINGEN = 2
_MAX_MATEN = 3
_SECTOREN = ("wo", "hbo", "mbo")
_MAX_BESCHRIJVING = 140
# Zoveel records haalt de maatkaart op, zodat er na het weglaten van een andere sector nog `_MAX_MATEN` over kunnen zijn.
_MAX_KANDIDATEN = 10
# De zin achter de beschrijving van een record dat alleen landelijk antwoordt (#1352).
ALLEEN_LANDELIJK = "Landelijk, niet per instelling."


@dataclass(frozen=True)
class Kaart:
    """Een verduidelijkingskaart uit code, als vraag in het verduidelijkingsformulier (agent/formulier.py)."""

    slot: str  # scope | maat, of de sleutel van een dimensie van een telvraagprofiel (#1307)
    vraag: str
    opties: list[dict] = field(default_factory=list)
    kop: str | None = None  # de korte naam in het formulier; zonder: die van het slot
    meerdere: bool = False  # vinkjes in plaats van radiobuttons
    alleen_bij: dict | None = None  # {"vraag": sleutel, "optie": label}: alleen te tonen bij die keuze


def instellingsregister() -> list[dict]:
    """De instellingen uit het register; leeg zonder register (offline), dan geen scopevraag."""
    try:
        return [i for i in get_all() if isinstance(i.get("naam"), str)]
    except Exception:
        return []


def _kaal(woord: str) -> str:
    return woord.strip("'’(),.;:-")


def _is_plaatswoord(woord: str) -> bool:
    return len(woord) >= MIN_LETTERS and woord[0].isupper() and woord.isalpha() and woord.lower() not in _GENERIEK


def _plaatsen(register: list[dict]) -> dict[str, list[dict]]:
    """Plaats → instellingen die haar in hun naam dragen, voor plaatsen in meer dan één naam.

    Een plaats staat in een Nederlandse instellingsnaam achteraan ("Hogeschool Utrecht", "ROC van
    Twente", "Grafisch Lyceum Rotterdam"); een merknaam of soortaanduiding vooraan ("Aeres
    Hogeschool", "Theologische Universiteit") is geen plaats, ook als ze in meer namen staat.
    """
    plaatsen = {_kaal(inst["naam"].split()[-1]) for inst in register if inst["naam"].split()}
    uit: dict[str, list[dict]] = {}
    for plaats in sorted(p for p in plaatsen if _is_plaatswoord(p)):
        patroon = re.compile(rf"(?<!\w){re.escape(plaats)}(?!\w)")
        dragers = [inst for inst in register if patroon.search(inst["naam"])]
        if len(dragers) > 1:
            uit[plaats] = dragers
    return uit


# De sector die de vraag zelf noemt: dan komen alleen instellingen van die sector in aanmerking.
_SECTORWOORDEN = {
    "wo": re.compile(r"\b(wo|universiteit\w*|wo-\w+)\b", re.IGNORECASE),
    "hbo": re.compile(r"\b(hbo|hogescho(?:ol|len)|hbo-\w+)\b", re.IGNORECASE),
    "mbo": re.compile(r"\b(mbo|roc(?:'s)?|mbo-\w+)\b", re.IGNORECASE),
}


# "Hoger onderwijs" of "ho" in de vraag noemt hbo en wo samen.
_HO_IN_VRAAG = re.compile(r"\b(ho|hoger onderwijs)\b", re.IGNORECASE)


def _sector_in_vraag(vraag: str) -> str | None:
    genoemd = [sector for sector, patroon in _SECTORWOORDEN.items() if patroon.search(vraag)]
    return genoemd[0] if len(genoemd) == 1 else None


def profielinstelling(settings: dict, register: list[dict]) -> str | None:
    """De naam uit het register die het profiel noemt (naam of afkorting); None zonder of onbekend."""
    opgave = " ".join((settings.get("instelling") or "").split()).lower()
    if not opgave:
        return None
    for inst in register:
        if opgave == inst["naam"].lower() or opgave in {a.lower() for a in inst.get("aliassen") or []}:
            return inst["naam"]
    return None


def soorten_in_vraag(vraag: str, register: list[dict]) -> set[str]:
    """De soorten onderwijs (hbo, wo, mbo) van de instellingen uit het register die de vraag noemt."""
    namen = set(instelling.genoemde_namen(vraag))
    return {t for i in register if i["naam"] in namen and (t := i.get("type")) in _SECTOREN}


def soorten_van_profiel(settings: dict, register: list[dict]) -> set[str]:
    """De soort onderwijs (hbo, wo, mbo) van de instelling in het profiel van de gebruiker; zonder het domein."""
    if not (eigen := profielinstelling(settings, register)):
        return set()
    return {t for i in register if i["naam"] == eigen and (t := i.get("type")) in _SECTOREN}


def profieldomein(settings: dict) -> str | None:
    """Het domein in het profiel van de gebruiker als dat hbo, wo of mbo is; anders None."""
    domein = str(settings.get("domein") or "").strip().lower()
    return domein if domein in _SECTOREN else None


def _volgorde(settings: dict) -> list[str]:
    """De eigen sector van het profiel eerst, dan wo, hbo, mbo."""
    eigen = str(settings.get("domein") or "").strip().lower()
    return [eigen, *(s for s in _SECTOREN if s != eigen)] if eigen in _SECTOREN else list(_SECTOREN)


def _hoofdinstellingen(kandidaten: list[dict], volgorde: list[str]) -> list[dict]:
    """Per sector de instelling met de kortste naam (de hoofdinstelling: "Universiteit Utrecht" vóór
    "Theologische Universiteit Utrecht"), de eigen sector eerst; hooguit twee."""
    rang = {sector: i for i, sector in enumerate(volgorde)}
    gekozen: list[dict] = []
    for sector in volgorde:
        per_sector = sorted(
            (i for i in kandidaten if i.get("type") == sector), key=lambda i: (len(i["naam"]), i["naam"])
        )
        gekozen += per_sector[:1]
    rest = sorted(
        (i for i in kandidaten if i not in gekozen),
        key=lambda i: (rang.get(i.get("type"), 9), len(i["naam"]), i["naam"]),
    )
    return (gekozen + rest)[:_MAX_INSTELLINGEN]


def plaatsvraag(vraag: str, settings: dict | None = None) -> Kaart | None:
    """De scopekaart voor een telling bij een plaats die ook een instellingsnaam kan zijn; anders None."""
    settings = settings or {}
    if not _MAAT.search(vraag) or _ARBEIDSMARKT.search(vraag) or _MEERVOUD.search(vraag):
        return None
    register = instellingsregister()
    if not register or instelling.genoemde_namen(vraag):
        return None
    plaatsen = _plaatsen(register)
    genoemd = [p for p in plaatsen if re.search(rf"(?<!\w){re.escape(p)}(?!\w)", vraag, re.IGNORECASE)]
    if len(genoemd) != 1:  # geen plaats, of twee: dan is het een vergelijking tussen gebieden
        return None
    plaats = genoemd[0]
    if re.search(rf"\b(?:provincie|gemeente)\s+{re.escape(plaats)}(?!\w)", vraag, re.IGNORECASE):
        return None  # "provincie Utrecht": de vraag noemt het gebied al
    kandidaten = plaatsen[plaats]
    if profielinstelling(settings, register) in {i["naam"] for i in kandidaten}:
        return None  # het profiel bepaalt de instelling; de prompt laat de scopevraag dan ook weg
    if sector := _sector_in_vraag(vraag):
        kandidaten = [i for i in kandidaten if i.get("type") == sector]
        if not kandidaten:
            return None  # "mbo-studenten in Groningen": geen mbo-instelling draagt de naam, dus een gebied
    opties = [{"label": i["naam"]} for i in _hoofdinstellingen(kandidaten, _volgorde(settings))]
    if _OPLEIDINGSVRAAG.search(vraag) and not _TELLING_VAN_PERSONEN.search(vraag):
        # #1605: de opleidingen in de plaats, van alle instellingen, als eerste (aanbevolen) optie; de woonplaats van
        # studenten zegt bij een vraag over opleidingen niets.
        return Kaart(
            "scope",
            f"Over welke opleidingen in {plaats} gaat je vraag: die van alle instellingen met een vestiging in "
            f"{plaats}, of die van één instelling?",
            [{"label": opleidingen_in(plaats), "beschrijving": OPLEIDINGEN_IN_UITLEG.format(plaats=plaats)}, *opties],
            kop=KOP_OPLEIDINGEN,
        )
    opties.append({"label": f"Studenten die in {plaats} wonen (gemeente of provincie)"})
    return Kaart(
        "scope", f"Over welke '{plaats}' gaat je vraag: een instelling of de woonplaats van studenten?", opties
    )


# De optie van de plaatskaart bij een vraag over opleidingen (#1605). Het label gaat als antwoord naar het model
# ("Instelling of plaats: Opleidingen met een vestiging in Rotterdam (alle instellingen)"); get_studiekeuze noemt het
# in de beschrijving van `plaats`, zodat het model daar het plaatsfilter van maakt.
KOP_OPLEIDINGEN = "Instelling of plaats"
OPLEIDINGEN_IN_UITLEG = "Ook van instellingen zonder '{plaats}' in hun naam."


def opleidingen_in(plaats: str) -> str:
    return f"Opleidingen met een vestiging in {plaats} (alle instellingen)"


def _beschrijving(record: dict) -> str | None:
    """De samenvatting uit de catalogus als ze kort is; anders niets (de kaart is geen catalogus). Een record dat alleen
    landelijk antwoordt, zegt dat erachter (#1352): `_MAX_BESCHRIJVING` geldt voor de catalogustekst, niet daarvoor."""
    tekst = " ".join(str(record.get("samenvatting") or "").split())
    tekst = tekst if tekst and len(tekst) <= _MAX_BESCHRIJVING else ""
    if catalog.alleen_landelijk(str(record.get("id") or "")):
        tekst = f"{tekst} {ALLEEN_LANDELIJK}" if tekst else ALLEEN_LANDELIJK
    return tekst or None


def _sectoren_van(vraag: str, settings: dict) -> set[str]:
    """De sectoren (mbo, hbo, wo) die het profiel van de gebruiker vastlegt, plus die de vraag zelf noemt; leeg als het
    profiel geen sector heeft: dan filtert de maatkaart niet (#1352)."""
    register = instellingsregister()
    profiel = soorten_van_profiel(settings, register)
    if domein := profieldomein(settings):
        profiel.add(domein)
    if not profiel:
        return set()
    genoemd = {sector for sector, patroon in _SECTORWOORDEN.items() if patroon.search(vraag)}
    if _HO_IN_VRAAG.search(vraag):
        genoemd |= {"hbo", "wo"}
    return profiel | genoemd | soorten_in_vraag(vraag, register)


def _past(record: dict, sectoren: set[str]) -> bool:
    """Gaat het record over een van deze sectoren? Ja zonder sectoren, of als de catalogus het record geen sector geeft."""
    eigen = set(catalog.sectoren(str(record.get("id") or ""))) if sectoren else set()
    return not eigen or bool(eigen & sectoren)


def maatvraag(vraag: str, settings: dict | None = None) -> Kaart | None:
    """De maatkaart voor een kort thema zonder maat; None als de catalogus er geen twee records bij vindt.

    Een record over een andere sector dan die van het profiel valt weg (#1352): een wo-profiel krijgt geen mbo-maat,
    tenzij de vraag die sector zelf noemt. Een record zonder sector in de catalogus blijft; een profiel zonder sector
    filtert niet."""
    if not is_vaag(vraag):
        return None
    sectoren = _sectoren_van(vraag, settings or {})
    records = [r for r in catalog.kandidaten(vraag, _MAX_KANDIDATEN) if _past(r, sectoren)][:_MAX_MATEN]
    if len(records) < 2:
        return None
    opties = []
    for record in records:
        # Een vo-contextbron noemt het deel, zoals in een bronregel en een suggestie (#557, #597).
        label = f"{record['titel']}, {scopeprofiel.VO_CONTEXT_DEEL}" if "context" in record else record["titel"]
        optie: dict = {"label": label}
        if beschrijving := _beschrijving(record):
            optie["beschrijving"] = beschrijving
        opties.append(optie)
    thema = " ".join(vraag.split()).strip(" ?!.,:")
    return Kaart("maat", f"Welke maat bedoel je bij '{thema}'?", opties)


# Een waarom-vraag zoekt een verklaring, geen aantal: de dimensies van een telling bakenen haar niet af (#1049).
# TODO(#1036): vervang door tools.verklaring_markers.vraagt_verklaring zodra !938 op main staat.
VERKLARING = re.compile(
    r"\b(waarom|hoe komt het|hoe kan het dat|oorza(?:ak|ken)|verklaring\w*)\b",
    re.IGNORECASE,
)

# Een vraag die zelf een dataset noemt (#1021): de gebruiker koos de data al, dus geen kaart.
_DATASET_WOORD = re.compile(r"\b(datasets?|catalogus)\b", re.IGNORECASE)
# Een token in de vorm van een ID, ook als de catalogus het niet kent: letters met een cijfer of liggend streepje,
# minstens vijf tekens, eventueel met bronvoorvoegsel (`studentenwelzijn_2025`, `85421NED`, `cbs:85423NED`).
_ID_VORM = re.compile(r"(?:[a-z]+:)?(?=[a-z0-9_]*[a-z])(?=[a-z0-9_]*[\d_])[a-z0-9_]{5,}", re.IGNORECASE)
_ID_RAND = "'’‘\"“”`(),.;:!?"


def _id_kandidaten(tekst: str) -> list[str]:
    """De woorden met een letter en een cijfer of liggend streepje: een jaartal of "2023/24" is geen ID."""
    woorden = (w.strip(_ID_RAND) for w in tekst.split())
    return [w for w in woorden if re.search(r"[^\W\d_]", w) and re.search(r"[\d_]", w)]


def noemt_dataset(vraag: str) -> bool:
    """Noemt de vraag zelf een dataset: het woord dataset of catalogus, een ID uit de catalogus (in elke spelling,
    ook `wi-2021`) of een woord in de vorm van een ID? Een gewoon woord als "erkenningen" telt niet."""
    if _DATASET_WOORD.search(vraag):
        return True
    return any(_ID_VORM.fullmatch(w) or catalog.kent_dataset_id(w) for w in _id_kandidaten(vraag))


def eigennaam(vraag: str) -> bool:
    """Staat er midden in de zin een woord met een hoofdletter (een plaats, opleiding of afkorting)?

    Ook een naam met koppelteken of schuine streep, zoals de ROA-regio's Groot-Amsterdam, Midden-Utrecht en
    Zaanstreek/Waterland (#1610): elk deel is dan letters. "Mbo-4" is daarom geen eigennaam."""
    woorden = [_kaal(d).strip("?!") for w in vraag.split()[1:] for d in w.split("/")]
    return any(len(w) >= 2 and w[0].isupper() and all(deel.isalpha() for deel in w.split("-")) for w in woorden)
