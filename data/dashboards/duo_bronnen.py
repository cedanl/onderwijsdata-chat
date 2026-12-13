"""De DUO-bestanden van de dashboards, elk met een cache per bron (`core/actualiteit.Lading`), en de bestandskeuze per
instelling en jaar voor de ho-datasets (#1238)."""

from __future__ import annotations

import pandas as pd
from onderwijsbronnen import duo

import tools.duo_bestandskeuze as duo_bestandskeuze
import tools.periode as periode
from core import actualiteit, brongebruik
from core.sentinels import mask_sentinels


def _duo_bestand(dataset_id: str, resource: int) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Eén DUO-bestand met -1 gemaskeerd, zoals de chat-tools hem zien (#228): (data, onderdrukte cellen, melding).

    Elke DUO-lading van de dashboards loopt hierlangs: anders tellen onderdrukte
    cellen als -1 mee (BBO de Schalm: -1 studenten; Grafisch Lyceum 2377 i.p.v. 2379).
    De melding is het bestand met zijn versie van riodata voor het bronblok (#904, #717); wie het bestand gebruikt,
    meldt haar (`brongebruik.meld`).
    """
    df = duo.load(dataset_id, resource)
    versie = df.attrs.get("bron") or {}
    melding = {
        "bron": "DUO",
        "dataset": dataset_id,
        "resource": resource,
        "resource_id": versie.get("resource_id"),
        "last_modified": versie.get("last_modified"),
        # Voor het peilmoment van het bronblok: dezelfde versieregel als de bronregel in de chat (#1593).
        "metadata_modified": versie.get("metadata_modified"),
        # Het nieuwste jaar in de kolomnamen (DIPMAN2025): dan noemt het bronblok de peildatum (`periode.kolomjaar`).
        "kolomjaar": periode.kolomjaar(dataset_id, df.columns),
        "opgehaald_op": actualiteit.nu().isoformat(),
    }
    gemaskeerd, cellen = mask_sentinels(df)
    return gemaskeerd, cellen, melding


def _duo_load(dataset_id: str, resource: int) -> pd.DataFrame:
    """Een DUO-bestand met -1 gemaskeerd, gemeld voor het bronblok (`_duo_bestand`)."""
    df, _, melding = _duo_bestand(dataset_id, resource)
    brongebruik.meld(melding)
    return df


@actualiteit.Lading
def load_mbo_studenten() -> pd.DataFrame:
    return _duo_load("mbo-studenten-per-instelling", 0)


@actualiteit.Lading
def load_mbo_gediplomeerden() -> pd.DataFrame:
    return _duo_load("gediplomeerde-mbo-studenten", 0)


# De resources van instromende-mbo-studenten met JAAR + INSTELLINGSCODE + INSTROOM MBO (J/N) + AANTAL: per jaar het
# bestand "met soorten instroom" (2021 tot en met 2025). Het andere bestand van elk jaar (0, 2, …) is per hoofdgroep,
# zonder JAAR. Vast, net als de fixtures (scripts/duo_testfixtures.py): ze opvragen kost een live CKAN-aanroep per
# lading, en de pytest-job draait zonder netwerk. Publiceert DUO een jaar, dan wordt de ping duo-instroom-mbo van
# scripts/bronping.py rood (instromende_mbo_afwijkingen) tot het jaar hier en in de fixtures staat (#924).
_INSTROMENDE_MBO = "instromende-mbo-studenten"
_INSTROMENDE_MBO_HISTORISCH = (1, 3, 5, 7, 9)
_INSTROMENDE_MBO_SOORT = "met-soorten-instroom"  # in de resourcenaam bij CKAN
# Het bestand per hoofdgroep van het laatste jaar (TOTAAL MBO per HOOFDGROEP NAAM), met dat jaar. Het bestand heeft geen
# JAAR-kolom: het jaar staat alleen vooraan in de resourcenaam ("2025 nieuw-instromende-…-hoofdgroep-…"). Vast om
# dezelfde reden als de lijst hierboven, en dezelfde ping wordt rood zodra CKAN een nieuwer hoofdgroep-bestand heeft.
# Tot #934 laadden de dashboards hier bestand 0, dat van 2021, als "laatste jaar".
_INSTROMENDE_MBO_HOOFDGROEP = 8
INSTROMENDE_MBO_HOOFDGROEP_JAAR = 2025
_INSTROMENDE_MBO_HOOFDGROEP_SOORT = "-hoofdgroep-"  # in de resourcenaam bij CKAN


def instromende_mbo_afwijkingen() -> list[str]:
    """Waar de CKAN-lijst van instromende-mbo-studenten afwijkt van de vaste bestanden van de dashboards (live).

    Een bestand met soorten instroom dat de dashboards niet laden (DUO publiceerde een jaar), of een index in
    _INSTROMENDE_MBO_HISTORISCH die geen zo'n bestand meer is (DUO verschoof de volgorde) (#924). En een nieuwste
    hoofdgroep-bestand dat niet _INSTROMENDE_MBO_HOOFDGROEP van _INSTROMENDE_MBO_HOOFDGROEP_JAAR is (#934). Leeg als
    ze overeenkomen.
    """
    namen = [r.get("naam", "") for r in duo.resources(_INSTROMENDE_MBO)]
    return _soorten_afwijkingen(namen) + _hoofdgroep_afwijkingen(namen)


def _soorten_afwijkingen(namen: list[str]) -> list[str]:
    soorten = {i for i, naam in enumerate(namen) if _INSTROMENDE_MBO_SOORT in naam}
    nieuw = [
        f"bestand {i} ({namen[i]}) staat niet in _INSTROMENDE_MBO_HISTORISCH (data/dashboards/duo_bronnen.py)"
        for i in sorted(soorten - set(_INSTROMENDE_MBO_HISTORISCH))
    ]
    weg = [
        f"bestand {i} uit _INSTROMENDE_MBO_HISTORISCH is bij CKAN geen bestand met soorten instroom"
        for i in _INSTROMENDE_MBO_HISTORISCH
        if i not in soorten
    ]
    return nieuw + weg


def _hoofdgroep_afwijkingen(namen: list[str]) -> list[str]:
    """Het nieuwste hoofdgroep-bestand bij CKAN, naar het jaar vooraan in de naam, tegen het bestand dat we laden."""
    jaren = {i: int(naam[:4]) for i, naam in enumerate(namen) if _INSTROMENDE_MBO_HOOFDGROEP_SOORT in naam}
    vast = (_INSTROMENDE_MBO_HOOFDGROEP, INSTROMENDE_MBO_HOOFDGROEP_JAAR)
    if not jaren:
        return ["CKAN heeft geen hoofdgroep-bestand meer (_INSTROMENDE_MBO_HOOFDGROEP, data/dashboards/duo_bronnen.py)"]
    nieuwste = max(jaren, key=lambda i: (jaren[i], i))
    if (nieuwste, jaren[nieuwste]) == vast:
        return []
    return [
        f"het nieuwste hoofdgroep-bestand bij CKAN is bestand {nieuwste} ({jaren[nieuwste]}), niet bestand {vast[0]} "
        f"({vast[1]}) uit _INSTROMENDE_MBO_HOOFDGROEP (data/dashboards/duo_bronnen.py)"
    ]


@actualiteit.Lading
def load_instromende_mbo_historisch() -> pd.DataFrame:
    """Alle jaren samen, of een fout: een ontbrekende resource gaf eerder stil minder jaren, en dat bleef in de
    cache tot de pod herstartte (#901)."""
    return pd.concat([_duo_load(_INSTROMENDE_MBO, i) for i in _INSTROMENDE_MBO_HISTORISCH], ignore_index=True)


@actualiteit.Lading
def load_instromende_mbo_hoofdgroep() -> pd.DataFrame:
    """INSTELLINGSNAAM + HOOFDGROEP NAAM + TOTAAL MBO in _INSTROMENDE_MBO_HOOFDGROEP_JAAR (#934)."""
    return _duo_load(_INSTROMENDE_MBO, _INSTROMENDE_MBO_HOOFDGROEP)


@actualiteit.Lading
def _load_ho_dataset(dataset_id: str) -> pd.DataFrame:
    """hbo en wo van één ho-dataset samen, per instelling en jaar uit het bestand dat de chat ook kiest (#1238).

    Per sector laadt dit elk bestand van de groep (geslacht, opleidingsvorm, niveau opleiding) en neemt per instelling
    en jaar de rijen van het bestand met de minste onderdrukte cellen, dan het hoogste totaal, dan het eerste van de
    groep (`duo_bestandskeuze.kies_rijen`, dezelfde functie als `get_maat`). Tot #1238 waren het de twee
    geslacht-bestanden (resource 0 en 1), met de meeste -1: chat en dashboard gaven voor dezelfde instelling en
    hetzelfde jaar een ander getal. De kolommen die alleen één bestand heeft (GESLACHT, OPLEIDINGSVORM, de opleiding)
    zijn leeg in de rijen van een ander bestand: de verdeling naar geslacht komt uit `_load_ho_geslacht`. Het bronblok
    noemt de bestanden die minstens één instelling en jaar leverden. Per dataset een eigen lading: een dashboard dat
    alleen de ingeschrevenen gebruikt, laadt en noemt in zijn bronblok de andere twee niet (#904)."""
    periodekolom, waardekolom = duo_bestandskeuze.TELKOLOMMEN[dataset_id]
    delen = []
    for sector in duo_bestandskeuze.HO_SECTOREN:
        geladen = [
            (index, *_duo_bestand(dataset_id, index)) for index in duo_bestandskeuze.kandidaten(dataset_id, sector)
        ]
        keuze = duo_bestandskeuze.kies_rijen(
            [(i, df, cellen) for i, df, cellen, _ in geladen], periodekolom, waardekolom
        )
        gebruikt = set(keuze.gebruikt())
        brongebruik.meld(*(melding for i, _, _, melding in geladen if i in gebruikt))
        delen.append(keuze.rijen.assign(**{_BESTAND: _bestandkolom(keuze, periodekolom)}))
    return pd.concat(delen, ignore_index=True)


_BESTAND = "DUO_BESTAND"  # de index van het bestand waaruit een rij komt (#1238)
# Per reeks van het ho-dashboard de dataset en de jaarkolom.
_HO_REEKSEN = {
    "ingeschrevenen": ("p01hoinges", "STUDIEJAAR"),
    "eerstejaars": ("p02ho1ejrs", "STUDIEJAAR"),
    "gediplomeerden": ("p04hogdipl", "DIPLOMAJAAR"),
}


def _bestandkolom(keuze: duo_bestandskeuze.Keuze, periodekolom: str) -> list[int]:
    rijen = keuze.rijen
    if rijen.empty:
        return []
    codes = rijen[duo_bestandskeuze.INSTELLINGSKOLOM].astype(str)
    return [keuze.bestand[(code, int(jaar))] for code, jaar in zip(codes, rijen[periodekolom], strict=True)]


def ho_bestandskeuze(reeksen: dict[str, pd.DataFrame]) -> dict[str, dict[int, str]]:
    """Per reeks en jaar het DUO-bestand waaruit het getal van de instelling komt (#1238), zoals de chat het noemt."""
    uit: dict[str, dict[int, str]] = {}
    for sleutel, df in reeksen.items():
        dataset, jaarkolom = _HO_REEKSEN[sleutel]
        if df.empty or _BESTAND not in df.columns:
            continue
        per_jaar: dict[int, set[int]] = {}
        for jaar, index in zip(df[jaarkolom].astype(int), df[_BESTAND].astype(int), strict=True):
            per_jaar.setdefault(jaar, set()).add(index)
        uit[sleutel] = {
            jaar: " + ".join(duo_bestandskeuze.titel(dataset, i) for i in sorted(indexen))
            for jaar, indexen in sorted(per_jaar.items())
        }
    return uit


@actualiteit.Lading
def load_ho_geslacht() -> pd.DataFrame:
    """De ingeschrevenen naar geslacht: alleen de geslacht-bestanden van p01hoinges (hbo en wo) hebben GESLACHT.

    Die verdeling komt uit een ander bestand dan het totaal (`_load_ho_dataset`), dus haar som kan een paar studenten
    van het totaal afwijken: elk bestand onderdrukt andere cellen (#1238)."""
    bestanden = duo_bestandskeuze.geslachtbestanden("p01hoinges")
    return pd.concat([_duo_load("p01hoinges", index) for index in bestanden], ignore_index=True)


def load_ho_ingeschrevenen() -> pd.DataFrame:
    return _load_ho_dataset("p01hoinges")


def load_ho_gediplomeerden() -> pd.DataFrame:
    return _load_ho_dataset("p04hogdipl")


def load_ho_full() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    return load_ho_ingeschrevenen(), _load_ho_dataset("p02ho1ejrs"), load_ho_gediplomeerden()


# De caches van deze module, met naam (register.wis_caches); tests/test_dashboard_register.py houdt de lijst compleet.
CACHES = (
    load_mbo_studenten,
    load_mbo_gediplomeerden,
    load_instromende_mbo_historisch,
    load_instromende_mbo_hoofdgroep,
    _load_ho_dataset,
    load_ho_geslacht,
)
