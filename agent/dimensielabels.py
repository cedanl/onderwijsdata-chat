"""Welke CBS-dimensiewaarden een antwoord gekozen heeft, uit code (#401, audit 14 §3.2).

De getalcontrole ziet 118.160 in de tooluitvoer en is tevreden; dat het A025279 'Totaal
(speciaal) basisonderwijs' is en geen 'studenten, alle onderwijssoorten', ziet alleen een
mens. De selectie staat in de data achter de keys van de beurt: een dimensie die daar
op één waarde vastligt, is gekozen. Die labels komen onder het antwoord, en de tekst mag
er niet iets ruimers van maken.
"""

import re

from tools import cbs, store
from tools.catalog import bron_naam

from .probleem import Probleem
from .selectie import bladeren, data_keys

# CBS-totaalcodes beginnen met T00 (T001038 'Totaal'), maar niet elk totaal heeft zo'n code: 'Opleidingsfase totaal'
# is A045745 en 'Totaal mbo (incl extranei)' A025290 (#998). Alleen is_totaal gebruikt deze twee patronen.
_TOTAALCODE = re.compile(r"^T00")
_TOTAALWOORD = re.compile(r"\btotaal\b", re.IGNORECASE)
_LABEL = "_label"
# Onderwijssoorten met leerlingen, niet studenten: po, so en vo. "Leerjaar 1" en "Vso ..." zijn vo-posities in de
# doorstroomtabel 85566NED (#558); geen ho-term als "wo" of "hoger onderwijs" erbij.
_LEERLINGEN = re.compile(
    r"basisonderwijs|speciaal onderwijs|voortgezet|vmbo|havo|vwo|praktijkonderwijs|\bleerjaar\b|\bvso\b", re.IGNORECASE
)
# Een 'Totaal ...' over een groep onderwijssoorten is een deeltotaal: 'Totaal (speciaal) basisonderwijs' (A025279),
# 'Totaal voortgezet onderwijs (vo)', 'Totaal hoger onderwijs'. Net zo een totaal dat iets uitsluit: 'Totaal mbo
# (excl. extranei)' (A041867) naast het totaal inclusief extranei (#653). Mbo staat er bewust niet in: zie is_totaal.
_DEELTOTAAL = re.compile(
    rf"{_LEERLINGEN.pattern}|\b[pv]o\b|hoger\s+(?:beroeps)?onderwijs|wetenschappelijk|\bhbo\b|\bwo\b"
    r"|\bexcl\b|\bexclusief\b|\bzonder\b",
    re.IGNORECASE,
)
_STUDENTEN = re.compile(r"\bstudenten\b", re.IGNORECASE)
_LEERLINGWOORD = re.compile(r"\bleerlingen\b", re.IGNORECASE)


# Het CBS-label van een sector die get_maat ook kort noemt (85423NED Onderwijssoort, #1451): naast "hbo" is
# "Hoger beroepsonderwijs" een herhaling.
_SECTORLABELS = {
    "hbo": "hoger beroepsonderwijs",
    "wo": "wetenschappelijk onderwijs",
    "mbo": "middelbaar beroepsonderwijs",
}


def herhaalt_sector(label: str, sectoren: list[str]) -> bool:
    """Is `label` het voluit geschreven CBS-label van een van deze sectoren ("hbo", "wo", "mbo")?"""
    return label.strip().casefold() in {_SECTORLABELS.get(s.strip().casefold()) for s in sectoren}


def _bladeren(tool_results: list[str]) -> list[str]:
    """De CBS-keys van de beurt waar geen andere key van de beurt van is afgeleid: de selectie."""
    return bladeren([k for k in data_keys(tool_results) if k.startswith("cbs:")])


def _gekozen(key: str) -> dict[str, tuple[str | None, str]]:
    """Dimensie → (code, label) voor elke niet-tijddimensie die in de data op één waarde ligt."""
    df = store.get(key)
    known = store.meta(key)
    if df is None or known is None:
        return {}
    gekozen = {}
    for dim in cbs.dimension_columns(key):
        if dim == known.periodekolom or dim + _LABEL not in df.columns:
            continue
        labels = df[dim + _LABEL].dropna().unique()
        if len(labels) != 1:
            continue
        codes = df[dim].dropna().unique() if dim in df.columns else []
        gekozen[dim] = (str(codes[0]) if len(codes) == 1 else None, str(labels[0]))
    return gekozen


def is_totaal(code: str | None, label: str) -> bool:
    """Is deze dimensiewaarde het totaal van haar dimensie: een T00-code, of een label met het woord 'totaal' (#998).

    'Opleidingsfase totaal' (A045745) en 'Totaal mbo (incl extranei)' (A025290) zijn totalen zonder T00-code. Een
    'totaal' over een groep onderwijssoorten is een deeltotaal en telt niet: 'Totaal (speciaal) basisonderwijs'
    (A025279), 'Totaal voortgezet onderwijs (vo)', 'Totaal hoger onderwijs', 'Totaal hbo'; een totaal dat iets
    uitsluit ook niet: 'Totaal mbo (excl. extranei)'.

    Grens: het label alleen zegt niet in welke dimensie het staat. 'Totaal mbo' is in de dimensie Leerweg van een
    mbo-tabel het totaal, maar in een dimensie Onderwijssoort een deeltotaal; deze regel telt het altijd als totaal.
    """
    if code and _TOTAALCODE.match(code):
        return True
    return bool(_TOTAALWOORD.search(label)) and not _DEELTOTAAL.search(label)


def vaste_waarden(key: str) -> list[str]:
    """De labels van de dimensies die in de data achter `key` op één waarde liggen, zonder totaal (is_totaal).

    Een totaal legt niets vast; zonder eenduidige code is niet te zeggen of het er een is, dus dan ook niet (#620).
    """
    return [label for code, label in _gekozen(key).values() if code and not is_totaal(code, label)]


def _selecties(tool_results: list[str]) -> dict[str, dict[str, tuple[str | None, str]]]:
    """Per CBS-dataset de selectie waarop de getallen rusten: die van de laatste volledige blad-key (#1490).

    Een afgekapte eerste pagina (alleen startjaar 2008, `volledig: false`) is geen keuze van het antwoord; een
    gerichte selectie die later in de beurt komt, wel.
    """
    selecties: dict[str, dict[str, tuple[str | None, str]]] = {}
    for key in _bladeren(tool_results):
        known = store.meta(key)
        if known and store.volledig(key) and (gekozen := _gekozen(key)):
            selecties[known.dataset] = gekozen
    return selecties


def selectie_regels(tool_results: list[str]) -> list[str]:
    """Regels voor het telling-blok: per CBS-dataset de gekozen dimensielabels."""
    regels = []
    for dataset, gekozen in _selecties(tool_results).items():
        keuzes = "; ".join(f"{dim}: {label}" for dim, (_, label) in gekozen.items())
        regels.append(f"- {bron_naam(dataset)}: selectie {keuzes}")
    return regels


def _ruimer_dan_gekozen(tekst: str, dataset: str, dim: str, code: str | None, label: str) -> Probleem | None:
    """'Alle onderwijssoorten' terwijl de selectie één deelwaarde is."""
    if not code or is_totaal(code, label):
        return None
    m = re.search(rf"\balle\s+{re.escape(dim.lower().rstrip('s'))}\w*", tekst, re.IGNORECASE)
    if not m:
        return None
    return Probleem(
        f"De tekst zegt '{m.group(0)}', maar de selectie uit {dataset} is {dim} = '{label}' ({code}).",
        f"Noem de gekozen waarde '{label}' en maak er geen totaal van.",
    )


def _studenten_bij_leerlingen(tekst: str, dataset: str, dim: str, label: str) -> Probleem | None:
    """'Studenten' terwijl de gekozen onderwijssoort of -positie po, so of vo is.

    Elke dimensie die met 'onderwijs' begint: Onderwijssoort(InDetail), en OnderwijsPositieBasisjaar/-VolgendSchooljaar
    van 85566NED (#558).
    """
    if not dim.lower().startswith("onderwijs") or not _LEERLINGEN.search(label):
        return None
    if not _STUDENTEN.search(tekst) or _LEERLINGWOORD.search(tekst):
        return None
    return Probleem(
        f"De tekst noemt studenten, maar de selectie uit {dataset} is '{label}': dat zijn leerlingen.",
        f"Noem het getal bij zijn label '{label}' en spreek van leerlingen.",
    )


def verkeerde_dimensielabels(tekst: str, tool_results: list[str]) -> list[str]:
    """Een tekst die van de gekozen CBS-dimensiewaarde iets ruimers of iets anders maakt."""
    problemen = []
    for dataset, gekozen in _selecties(tool_results).items():
        for dim, (code, label) in gekozen.items():
            problemen += [
                p
                for p in (
                    _ruimer_dan_gekozen(tekst, dataset, dim, code, label),
                    _studenten_bij_leerlingen(tekst, dataset, dim, label),
                )
                if p
            ]
    return problemen
