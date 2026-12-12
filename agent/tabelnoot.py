"""Een vaste voetnoot onder een tabel met "niet beschikbaar"-cellen, uit code (#811).

`query_data` geeft een onderdrukte cel als null, en het model zet die in een tabel als "niet beschikbaar", een streepje
of een lege cel. De Ondergrens-regel in het Telling-blok verschijnt alleen als een getal in de tekst op zo'n selectie
rust (#414): toonde het antwoord alleen een tabel zonder totaal, dan stond nergens waarom die cellen leeg waren
(mobiel N39). Nu staat direct onder zo'n tabel wat de cel is, in de woorden van de bron (`BETEKENIS`): de uitleg staat
waar de lege cellen staan, ook zonder totaal in de tekst.

Een lege cel in de tabel is pas een onderdrukte cel als ze een rij van de selectie met een lege waarde (null) aanwijst
(#1599): een -1 in de bron, of een groep waarvan elke cel -1 is. De kolomkop noemt een waarde van die rij of haar lege
kolom, en elke labelcel van de tabelrij (de provincie, de sector, het jaar) noemt een waarde ervan. Een streepje voor
een combinatie die niet in de data staat (Flevoland heeft geen wo-rij: geen universiteit) wijst zo'n rij niet aan, ook
niet als de selectie elders een -1 heeft, en krijgt geen noot. De -1-cellen in een groepstotaal maken een totaal een
ondergrens; dat zegt het Telling-blok. Bij twijfel geen noot.

Grens: een draaitabel van run_analysis zet een ontbrekende combinatie ook als null neer; daar is een streepje van een
ontbrekende rij niet te onderscheiden van een onderdrukte cel, en krijgt het de noot als de selectie -1-cellen heeft.
"""

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from core.sentinels import BETEKENIS, CBS_BETEKENIS
from tools import bron_ids, duo

from .mdtabel import Tabel, tabellen
from .selectie import stapkeys

# Per bron de voetnoot, in de woorden van de Ondergrens-regel (agent/telling.py).
NOTEN = {
    "duo": f"*Niet beschikbaar: in het DUO-bestand staat hier -1 ({BETEKENIS}).*",
    "cbs": f"*Niet beschikbaar: in de CBS-tabel is deze cel leeg ('.'; {CBS_BETEKENIS}).*",
}

# Hoe het model een onderdrukte cel in een tabel schrijft: leeg, een streepje, -1, "niet beschikbaar" of iets ervan.
_LEGE_CEL = re.compile(
    r"(?:|[-–—−]|[-–—−]\s?1|n\.?\s?b\.?|niet\s+beschikbaar\b.*|onderdrukt\b.*|geen\s+cijfer\b.*|<\s?5|null|nan)",
    re.IGNORECASE,
)

# De woorden waarmee een cel en een waarde van de selectie elkaar noemen: een woord, of een getal van vier cijfers of
# meer (een jaar, een code). De "00" van 2023SJ00 en de "1" van Studenten_1 tellen niet.
_WOORD = re.compile(r"[^\W\d_]+|\d{4,}")

# Een (school)jaar in een cel: 2023, 2023/24, 2022-2023.
_JAAR = re.compile(r"(?<!\d)(?:19|20)\d\d(?:\s?[/–-]\s?(?:(?:19|20)\d\d|\d\d))?(?!\d)")


@dataclass(frozen=True)
class _LegeRij:
    """Een rij van een toolstap met een lege waarde, uit een selectie met onderdrukte cellen van `bron`."""

    bron: str
    waarden: tuple[frozenset[str], ...]  # de woorden van elke gevulde waarde: Groningen, HBO, 2023
    leeg: tuple[frozenset[str], ...]  # de woorden van elke kolom met de lege waarde: AANTAL


def _woorden(tekst: object) -> frozenset[str]:
    return frozenset(_WOORD.findall(str(tekst).casefold()))


def _noemt(cel: str, kenmerken: Iterable[frozenset[str]]) -> bool:
    """Noemt de cel een van de kenmerken? Alle woorden van het een staan in het ander: "Utrecht" noemt "Hogeschool
    Utrecht", "2023/2024" noemt 2023 en "Studenten" de kolom Studenten_1; "Noord-Holland" noemt "Zuid-Holland" niet."""
    woorden = _woorden(cel)
    return bool(woorden) and any(k and (k <= woorden or woorden <= k) for k in kenmerken)


def _label(cel: str) -> bool:
    """Wijst de cel de rij aan, met een naam of een jaar? Een getal ("1.316", "ten minste 5.200") of een lege cel niet."""
    if _LEGE_CEL.fullmatch(cel) or re.search(r"\d", rest := _JAAR.sub("", cel)):
        return False
    return rest != cel or re.search(r"[^\W\d_]", rest) is not None


def _rijen(waarde: object) -> Iterator[dict]:
    """Elke rij (een dict in een lijst) van een toolresultaat, ook dieper genest."""
    if isinstance(waarde, dict):
        for v in waarde.values():
            yield from _rijen(v)
    elif isinstance(waarde, list):
        for v in waarde:
            if isinstance(v, dict):
                yield v
            yield from _rijen(v)


def _lege_rijen(tool_results: list[str]) -> list[_LegeRij]:
    """De rijen met een lege waarde uit de stappen van de beurt die op een selectie met onderdrukte cellen rusten."""
    gevonden: list[_LegeRij] = []
    for result in tool_results:
        bronnen = {bron_ids.bron_van(key) for key in stapkeys(result) if duo.onderdrukt(key)} & NOTEN.keys()
        if not bronnen:
            continue
        for rij in _rijen(json.loads(result)):  # stapkeys vond keys: het resultaat is JSON
            if leeg := tuple(_woorden(kolom) for kolom, v in rij.items() if v is None):
                waarden = tuple(_woorden(v) for v in rij.values() if isinstance(v, str | int | float))
                gevonden += [_LegeRij(bron, waarden, leeg) for bron in sorted(bronnen)]
    return gevonden


def _wijst_aan(kop: str, rij: tuple[str, ...], k: int, lege: _LegeRij) -> bool:
    """Is cel k van de tabelrij de lege waarde van deze rij? De kolomkop noemt een waarde of de lege kolom ervan, en elke
    labelcel van de tabelrij noemt een waarde ervan. Zonder labelcel is de rij niet aan te wijzen: geen noot."""
    labels = [cel for i, cel in enumerate(rij) if i != k and _label(cel)]
    return bool(labels) and _noemt(kop, lege.waarden + lege.leeg) and all(_noemt(cel, lege.waarden) for cel in labels)


def _bronnen(tabel: Tabel, lege_rijen: list[_LegeRij]) -> list[str]:
    """De bronnen waarvan een lege waarde als lege cel in de tabel staat (#1599), in de volgorde van NOTEN."""
    gevonden = {
        lege.bron
        for rij in tabel.rijen
        for k, cel in enumerate(rij)
        if _LEGE_CEL.fullmatch(cel)
        for lege in lege_rijen
        if _wijst_aan(tabel.kop[k] if k < len(tabel.kop) else "", rij, k, lege)
    }
    return [bron for bron in NOTEN if bron in gevonden]


def met_tabelnoot(tekst: str, tool_results: list[str]) -> str:
    """Het antwoord met onder elke tabel met een onderdrukte cel de voetnoot van de bron van die cel.

    Alleen als de beurt een selectie met onderdrukte cellen las en een lege cel van de tabel een rij met een lege waarde
    daarvan aanwijst: een lege cel in een tabel zonder zulke data is iets anders, en dan zegt de app er niets over. Staat
    de noot er al (een tweede keer verwerkt), dan komt er geen bij.
    """
    if not (lege_rijen := _lege_rijen(tool_results)):
        return tekst
    regels = tekst.split("\n")
    for tabel in reversed(tabellen(regels)):
        if not (bronnen := _bronnen(tabel, lege_rijen)):
            continue
        noten = [NOTEN[bron] for bron in bronnen]
        na = regels[tabel.einde + 1 :]
        if na[:2] == ["", noten[0]]:
            continue
        # Een eigen alinea: een lege regel erboven, en eronder als er direct tekst volgt.
        regels[tabel.einde + 1 : tabel.einde + 1] = ["", *noten, *([""] if na and na[0].strip() else [])]
    return "\n".join(regels)
