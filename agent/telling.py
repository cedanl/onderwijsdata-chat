"""Wat de getallen tellen, wanneer ze een ondergrens zijn en hoe ze afgerond zijn, uit code (#321, #352).

DUO-bestanden tellen personen of inschrijvingen en onderdrukken kleine aantallen
als -1; CBS laat zulke cellen leeg ('.', #862). Beide staan in de metadata van de selectie, dus de app zet ze zelf onder
het antwoord. Het model formuleerde ze eerder zelf en kreeg er vals alarm van een
regex achteraf (#239): elke parafrase van de DUO-tekst gold als een fout.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from core.sentinels import BETEKENIS, CBS_BETEKENIS
from tools import cbs_afronding, duo, duo_bestandskeuze, herkomst_studenten, mbo_locaties, periode, regiolocaties, store
from tools import ondergrens as ondergrens_mod
from tools.catalog import bron_naam
from tools.rio_instelling import FUSIEMELDING

from .binding import zin_op
from .claimbinding import betekenis, kenmerken, kies
from .dimensielabels import selectie_regels
from .grounding import bewijs_getallen, getallen_met_positie
from .meetwaarden import Meetwaarde, meetwaarden
from .selectie import SCHEIDING, data_keys, laadkey, stapkeys

_KOP = "**Telling**"
# De eigen Definities-paragraaf van het model, tot de volgende vetgedrukte kop of het einde.
_EIGEN_DEFINITIES = re.compile(r"\n*\*\*Definities\*\*\n.*?(?=\n\n\*\*[^*\n]+\*\*|\Z)", re.DOTALL)
# Een Telling-blok in de tekst, van de app of van het model zelf (#1083): de kop met de regels die direct volgen, en een
# opsomming na een lege regel. Een volgende alinea of vetgedrukte kop hoort er niet meer bij.
_EIGEN_TELLING = re.compile(
    r"^[ \t]*\*\*Telling(?::\*\*|\*\*:?)[^\n]*"
    r"(?:\n(?![ \t]*(?:\n|\Z))[^\n]*|\n(?:[ \t]*\n)+(?=[ \t]*[-*+][ \t])[^\n]*)*\n*",
    re.MULTILINE,
)


def _ondergrens(key: str) -> bool:
    """Valt er een onderdrukte cel in de selectie achter deze key? Een hele resource is geen selectie (#179)."""
    known = store.meta(key)
    return bool(known and known.afgeleid_van and duo.onderdrukt(key))


def _groepstotaal_exact(waarde: Meetwaarde | None) -> bool:
    """Is dit getal een groepstotaal zonder onderdrukte cel (CH-07)?

    De selectie per geslacht heeft een -1 bij MAN; het totaal voor VROUW is dan toch exact.
    Alleen bij groepstotalen van query_data: bij losse rijen kan een getal in de tekst ook
    een eigen som zijn die toevallig gelijk is aan één cel, en dan geldt de selectie.
    """
    if waarde is None or waarde.rij is None or waarde.data_key is None:
        return False
    return duo.onderdrukt_in_groep(waarde.data_key, waarde.rij, waarde.maat) == 0


def _bovengrens(key: str) -> bool:
    known = store.meta(key)
    return bool(known and known.afgeleid_van and known.vier_cellen)


# (bron, dataset, resource): het bestand bepaalt welke cellen onderdrukt zijn (#325), de bron hoe (#862).
_Bestand = tuple[str, str, str | int | None]

# Per bron hoe de Ondergrens-regel de uitgesloten cellen noemt.
_UITGESLOTEN = {
    "duo": f"cellen met -1 uitgesloten ({BETEKENIS})",
    "cbs": f"lege cellen ('.') uitgesloten ({CBS_BETEKENIS})",
}


def _grenzen(keys: list[str]) -> tuple[set[_Bestand], set[_Bestand]]:
    """De bestanden waarvan de selectie hier een ondergrens, en die waarvan ze een bovengrens geeft."""
    onder, boven = set(), set()
    for key in keys:
        known = store.meta(key)
        if known is None or known.bron not in _UITGESLOTEN:
            continue
        if _ondergrens(key):
            onder.add((known.bron, known.dataset, known.resource))
        if known.bron == "duo" and _bovengrens(key):
            boven.add((known.bron, known.dataset, known.resource))
    return onder, boven


@dataclass(frozen=True)
class Getalgrens:
    """De grenzen van één getal in de tekst, uit zijn binding aan de toolstappen."""

    positie: int
    onder: set[_Bestand]
    boven: set[_Bestand]
    # De meetwaarde waaraan de binding het getal koppelt: één selectie of rij. None als de binding twijfelt, of als het
    # getal in de gekozen stap niet als meetwaarde staat (een code, een stuk van een key).
    waarde: Meetwaarde | None


def getalgrenzen(
    tool_results: list[str],
    tekst: str,
    getallen: Callable[[str], list[tuple[str, str, int]]] = getallen_met_positie,
) -> list[Getalgrens]:
    """Per getal in `tekst` dat op een selectie rust, de grenzen van die selectie (#414).

    `getallen` zijn de getallen die meedoen: standaard die van de getalcontrole (vier of meer cijfers); het rapport
    geeft ook de kleine mee (#1482), de binding zelf is dezelfde.

    Een getal rust op de toolstappen waarin het staat, net als bij de citaties (#365).
    Wijst de zin één selectie aan (instelling, jaar, maat), dan gelden haar grenzen: een
    exacte andere selectie met hetzelfde getal maakt de claim niet exact (CH-07). Een groepstotaal zonder onderdrukte
    cel is exact. Wijst de zin niets aan en staat het getal ook in een selectie zonder grens, dan is het daar
    exact: een bredere verkenning met onderdrukte cellen maakt het geen ondergrens.
    """
    stappen = [(keys, bewijs_getallen(r), meetwaarden(r)) for r in tool_results if (keys := stapkeys(r))]
    uit: list[Getalgrens] = []
    for _, cijfers, positie in getallen(tekst):
        kandidaten = [
            (tuple(keys), w)
            for keys, getallen, ws in stappen
            if cijfers in getallen
            for w in [w for w in ws if cijfers in w.cijfers] or [None]
        ]
        if not kandidaten:
            continue
        gekozen = kies(
            kandidaten,
            lambda k: (k[0], betekenis(k[1]) if k[1] else None),
            lambda k: kenmerken(k[1]) if k[1] else (),
            zin_op(tekst, positie),
        )
        if gekozen:
            o, b = _grenzen(list(gekozen[0]))
            uit.append(Getalgrens(positie, set() if _groepstotaal_exact(gekozen[1]) else o, b, gekozen[1]))
            continue
        dragers = [_grenzen(list(keys)) for keys in dict.fromkeys(k for k, _ in kandidaten)]
        onder = set().union(*(o for o, _ in dragers)) if all(o for o, _ in dragers) else set()
        boven = set().union(*(b for _, b in dragers)) if all(b for _, b in dragers) else set()
        uit.append(Getalgrens(positie, onder, boven, None))
    return uit


def _antwoordgrenzen(tool_results: list[str], tekst: str) -> tuple[set[_Bestand], set[_Bestand]] | None:
    """De grenzen van de selecties waarop de getallen in `tekst` rusten: die van elk getal samen (`getalgrenzen`).

    None als geen getal in de tekst op een selectie rust.
    """
    per_getal = getalgrenzen(tool_results, tekst)
    if not per_getal:
        return None
    return set().union(*(g.onder for g in per_getal)), set().union(*(g.boven for g in per_getal))


def _jaarnoten(tool_results: list[str]) -> dict[str, list[str]]:
    """Per dataset de jaarkolommen die geen schooljaar zijn, uit de geladen data (CH-41).

    Uit de laadkey: een selectie die de jaarkolom wegliet, gaat nog steeds over die jaren."""
    noten: dict[str, list[str]] = {}
    for key in data_keys(tool_results):
        bron = laadkey(key)
        known, df = store.meta(bron), store.get(bron)
        if known is not None and df is not None and (gevonden := periode.jaarnoten(df.columns)):
            noten.setdefault(known.dataset, gevonden)
    return noten


def _historienoten(tool_results: list[str]) -> dict[str, str]:
    """Per prognosebestand de noot over Historie-jaren, als een selectie ze bevat (#325, #442)."""
    noten: dict[str, str] = {}
    for key in data_keys(tool_results):
        known, df = store.meta(key), store.get(key)
        if (
            known
            and known.afgeleid_van
            and df is not None
            and (noot := duo_bestandskeuze.historienoot(known.dataset, df))
        ):
            noten.setdefault(known.dataset, noot)
    return noten


def _fusiemelding(result: str) -> str | None:
    """De vaste zin van get_rio_instelling bij een opgeheven instelling: waarin ze opging."""
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return None
    melding = parsed.get(FUSIEMELDING) if isinstance(parsed, dict) else None
    return melding if isinstance(melding, str) and melding.strip() else None


def _fusieregels(tool_results: list[str]) -> list[str]:
    """De vaste fusieregels van de beurt, elk één keer (#728): uit code, het model kiest niets.

    Waarin een opgeheven instelling opging (get_rio_instelling), en per selectie de fusies binnen haar DUO-reeks; die
    staan al op de selectie (`KeyMeta.fusies`)."""
    regels: dict[str, None] = dict.fromkeys(m for r in tool_results if (m := _fusiemelding(r)))
    for key in data_keys(tool_results):
        if (known := store.meta(key)) is not None:
            regels.update(dict.fromkeys(known.fusies))
    return [f"- {regel}" for regel in regels]


def _dragers(tool_results: list[str], tekst: str) -> set[str] | None:
    """De keys van de stappen waarin een getal van `tekst` staat (#1493): elke stap met dat getal, ook als de binding
    er één kiest, zodat een regel bij twijfel blijft staan. None als geen getal op een stap rust: dan gelden alle
    stappen van de beurt, zoals voor #1493."""
    stappen = [(keys, bewijs_getallen(r)) for r in tool_results if (keys := stapkeys(r))]
    dragers = {
        k for _, cijfers, _ in getallen_met_positie(tekst) for keys, ge in stappen if cijfers in ge for k in keys
    }
    return dragers or None


def _telregels(tool_results: list[str], dragers: set[str] | None = None) -> list[str]:
    """Wat de getallen van een bron met een eigen tool tellen (#956), elk één keer; staat op de selectie. Met `dragers`
    alleen van de stappen waarop een getal van het antwoord rust (#1493): de bestandskeuze per jaar van een vaste maat
    hoort niet onder een antwoord met alleen getallen uit één bestand."""
    keys = [k for k in data_keys(tool_results) if dragers is None or k in dragers]
    regels = {r: None for key in keys if (known := store.meta(key)) for r in known.telregels}
    return [f"- {regel}" for regel in regels]


# Tools met een eigen resultaatvorm zonder tabel in de store, met hun bron in woorden en de maker van hun vaste regels
# voor het Telling-blok. De regels komen uit de module van de tool; het resultaat zegt alleen welke gelden.
_TOOLREGELS = {
    mbo_locaties.DATASET: (f"{mbo_locaties.BRONNAAM}{SCHEIDING}{mbo_locaties.BRONTITEL}", mbo_locaties.telregels),
    herkomst_studenten.DATASET: (
        f"{herkomst_studenten.BRONNAAM}{SCHEIDING}{herkomst_studenten.BRONTITEL}",
        herkomst_studenten.telregels,
    ),
}


def _toolregels(tool_results: list[str]) -> list[str]:
    """Wat de getallen van een tool zonder tabel in de store tellen, elk één keer: de mbo-studenten per onderwijslocatie
    zijn hoofdinschrijvingen zonder uitsplitsing naar opleiding, en geen instellingstotaal; de herkomst telt eerstejaars,
    met voorlopig jaar, niet-onderscheiden instellingen en vo zonder school."""
    regels: dict[str, None] = {}
    for result in tool_results:
        try:
            parsed = json.loads(result)
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, dict) and (eigen := _TOOLREGELS.get(parsed.get("dataset"))):
            naam, maak = eigen
            regels.update(dict.fromkeys(f"- {naam}: {regel}" for regel in maak(parsed)))
    return list(regels)


def _nevenlocatieregels(tool_results: list[str]) -> list[str]:
    """Wie alleen via een onderwijslocatie in het gefilterde gebied meedoet, uit code (#744); staat op de selectie."""
    locaties = {n: None for key in data_keys(tool_results) if (known := store.meta(key)) for n in known.nevenlocaties}
    return [f"- {regel}" for regel in regiolocaties.regels(locaties)]


def _datasets(bestanden: set[_Bestand]) -> str:
    return ", ".join(sorted({dataset for _, dataset, _ in bestanden}))


def _ondergrensregels(ondergrens: set[_Bestand]) -> list[str]:
    """Per bron één Ondergrens-regel, met de woorden van die bron; bij DUO de noot over het gekozen bestand."""
    regels = [
        f"- Ondergrens: in de gekozen selectie van {_datasets(bestanden)} zijn {uitgesloten}; "
        "de totalen zijn daardoor een ondergrens."
        for bron, uitgesloten in _UITGESLOTEN.items()
        if (bestanden := {b for b in ondergrens if b[0] == bron})
    ]
    # Een ander bestand van dezelfde dataset onderdrukt andere cellen en telt anders (#325).
    return regels + [
        f"- {bron_naam(dataset)}: {noot}"
        for bron, dataset, resource in sorted(ondergrens, key=str)
        if bron == "duo" and (noot := duo_bestandskeuze.noot(dataset, resource))
    ]


def _geen_ondergrensregels(tool_results: list[str], ondergrens: set[_Bestand]) -> list[str]:
    """Een vaste maat op DUO zonder onderdrukte cel in haar selectie zegt expliciet: geen ondergrens (#1279).

    De regel komt uit het resultaat zelf (`databewerking`, `ondergrens.selectieregels`), dezelfde als boven de CSV;
    zo staat hij ook in de antwoordtekst, en daarmee in de gespreksexport, het bewijs-JSON en het Word-document. Niet
    voor een dataset die het antwoord elders als ondergrens noemt."""
    genoemd = {dataset for _, dataset, _ in ondergrens}
    regels: dict[str, None] = {}
    for result in tool_results:
        try:
            parsed = json.loads(result)
        except (TypeError, ValueError):
            continue
        if not isinstance(parsed, dict) or ondergrens_mod.GEEN not in (parsed.get("databewerking") or []):
            continue
        known = store.meta(str(parsed.get("data_key")))
        if known is not None and known.dataset not in genoemd:
            regels.setdefault(f"- {bron_naam(known.dataset)}: {ondergrens_mod.GEEN}", None)
    return list(regels)


def _teldefinities(tool_results: list[str]) -> dict[str, str]:
    definities: dict[str, str] = {}
    for key in data_keys(tool_results):
        known = store.meta(key)
        if known is not None and known.bron == "duo" and known.teldefinitie:
            definities.setdefault(known.dataset, known.teldefinitie)
    return definities


def telling_blok(tool_results: list[str], tekst: str = "") -> str:
    """Het blok onder het antwoord; leeg als de beurt geen teldefinitie, ondergrens, afronding, CBS-selectie,
    jaarkolom zonder schooljaar, Historie-jaren uit een prognosebestand, telregel van een eigen tool (#956, ook zonder
    tabel in de store: `_toolregels`), fusie (#728) of instelling via een onderwijslocatie (#744) raakte.

    Onder- en bovengrens horen bij de selecties waarop de getallen in `tekst` rusten, niet
    bij elke verkenning van de beurt (#414). Rust er geen getal op een selectie, dan gelden
    alle selecties van de beurt: een grens verzwijgen is erger dan er een te veel noemen.
    """
    definities = _teldefinities(tool_results)
    afgerond: dict[str, str] = {}
    for key in data_keys(tool_results):
        known = store.meta(key)
        if known is not None and (noot := cbs_afronding.van_key(key)):
            afgerond.setdefault(known.dataset, noot)
    grenzen = _antwoordgrenzen(tool_results, tekst)
    if grenzen is None:
        grenzen = _grenzen([k for r in tool_results for k in stapkeys(r)])
    ondergrens, bovengrens = grenzen
    regels = [f"- {bron_naam(dataset)}: {definitie}" for dataset, definitie in definities.items()]
    regels += [f"- {bron_naam(dataset)}: {noot}" for dataset, noot in afgerond.items()]
    regels += [
        f"- {bron_naam(dataset)}: {noot}" for dataset, noten in _jaarnoten(tool_results).items() for noot in noten
    ]
    regels += [f"- {bron_naam(dataset)}: {noot}" for dataset, noot in _historienoten(tool_results).items()]
    regels += selectie_regels(tool_results)
    regels += _telregels(tool_results, _dragers(tool_results, tekst))
    regels += _toolregels(tool_results)
    regels += _fusieregels(tool_results)
    regels += _nevenlocatieregels(tool_results)
    regels += _ondergrensregels(ondergrens)
    regels += _geen_ondergrensregels(tool_results, ondergrens)
    if bovengrens:
        regels.append(
            f"- Bovengrens: in de gekozen selectie van {_datasets(bovengrens)} zijn kleine aantallen (1 t/m 4) als 4 "
            "gepubliceerd; de totalen zijn daardoor een bovengrens."
        )
    return f"{_KOP}\n" + "\n".join(regels) if regels else ""


def zonder_telling(tekst: str) -> str:
    """De tekst zonder Telling-blok, van de app of van het model (#1083).

    Voor een eigen blok van het model dat het blok uit code vervangt, en voor de historie naar het model: daar is het
    blok van de app een herhaling die het model overnam en die ruimte kost.
    """
    uit, aantal = _EIGEN_TELLING.subn("", tekst)
    return uit.rstrip() if aantal else tekst


def met_telling(tekst: str, tool_results: list[str]) -> str:
    """Het antwoord met het telling-blok eronder.

    Met een teldefinitie uit de bron vervalt de eigen Definities-paragraaf van het model:
    één definitieblok, uit de bron. Bij TU Delft spraken ze elkaar tegen (#402). Een eigen Telling-blok van het model
    vervalt voor het blok uit code, zodat er één staat (#1083); geeft de code geen blok, dan blijft dat van het model.
    """
    eigen = zonder_telling(tekst)
    blok = telling_blok(tool_results, eigen)
    if not blok or not eigen.strip():
        return tekst
    if _teldefinities(tool_results):
        eigen = _EIGEN_DEFINITIES.sub("", eigen)
    return f"{eigen.rstrip()}\n\n{blok}"
