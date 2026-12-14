"""DUO-bestanden buiten CKAN die get_duo_data laadt zoals een CKAN-dataset (#1678): nu de studentenprognoses ho.

De andere DUO-bestanden buiten CKAN (financiën, kwaliteitsafspraken, mbo-locaties, herkomst) hebben een eigen tool,
omdat ze geen tabel zijn die query_data kan lezen. `studentenprognoses-2026.xlsx` is dat wel: één tabblad per
instelling en jaar, met telling en prognose in een kolom. Daarom laadt get_duo_data het, met de lader van
onderwijsbronnen in plaats van CKAN, en lopen scopegrens, -1-maskering, store, query_data, grafiek, CSV en snippet mee.

Wat hier per bestand staat:

- de lader en het ene bestand (`INDEX`, resource 0: tabblad `i`); een ander bestand weigert de lader;
- het etiket achter de titel in elke bronregel (`etiket`): een prognose is geen telling en volgt de Referentieramingen
  van OCW;
- de noot bij elke selectie en CSV-export (`noten`), naast `duo.PROGNOSE_NOOT` (afgerond op hele personen);
- het blok `prognose` in het resultaat van get_duo_data (`lading`): bron, peildatum, de jaren met telling en met
  prognose, de referentieraming, de beperking, de onderdrukking en de licentie;
- de sector (`alleen_ho`): de zoekfunctie laat het ho-bestand weg bij een vraag die alleen het mbo noemt, en zet het
  alleen vooraan bij een vraag naar een prognose of verwachting (`achter_prognosepoort`, `ho_markers.prognosepoort`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import httpx
import pandas as pd
from onderwijsbronnen.duo import studentenprognoses_ho as _sp


@dataclass(frozen=True)
class Bestand:
    module: str  # de module in onderwijsbronnen.duo, voor de snippet
    lader: Callable[[], pd.DataFrame]
    etiket: str
    noot: str
    onderdrukking: str
    licentie: str
    sector: str  # HO: alleen hbo en wo


def _studentenprognoses_ho() -> pd.DataFrame:
    gelezen = _sp.laad()
    _edities[gelezen.md5] = {"prognoseversie": gelezen.prognoseversie, "referentieraming": gelezen.referentieraming}
    return gelezen.dataframe()


_BESTANDEN: dict[str, Bestand] = {
    _sp.DATASET: Bestand(
        module="studentenprognoses_ho",
        lader=_studentenprognoses_ho,
        etiket=_sp.ETIKET,
        noot=_sp.NOOT,
        onderdrukking=_sp.ONDERDRUKKINGSREGEL,
        licentie=_sp.LICENTIE,
        sector="HO",
    ),
}
# Het tabblad dat de lader leest, zoals het model het ook mag noemen: index 0 of de naam.
_ENIGE_BESTAND = frozenset({0, "0", _sp.TABBLAD})
# Per md5 van een geladen bestand de prognoseversie en de referentieraming uit het tabblad met de toelichting: de store
# houdt alleen de tabel, en zo noemt ook een tweede get_duo_data op dezelfde lading ze (zoals duo_laden de kolomdrift).
_edities: dict[str, dict[str, str | None]] = {}


def kent(dataset_id: str) -> bool:
    return dataset_id in _BESTANDEN


def index(resource: int | str | None) -> int | str:
    """Het ene bestand als index 0, hoe het model het ook noemt; een ander blijft zoals het was (`laad` weigert)."""
    if resource is None:
        return 0
    sleutel = resource.strip().lower() if isinstance(resource, str) else resource
    return 0 if sleutel in _ENIGE_BESTAND else resource


def laad(dataset_id: str, resource: int | str) -> pd.DataFrame:
    """Het bestand van `dataset_id` met de lader van onderwijsbronnen; een ValueError voor een ander bestand dan 0.

    Een HTTP-fout komt als de httpx-fout zelf naar buiten, zodat bronretry hem herhaalt en fouten.bronfout uitval van
    een weigering onderscheidt."""
    bestand = _BESTANDEN[dataset_id]
    if index(resource) != 0:
        raise ValueError(f"'{dataset_id}' heeft één bestand: 0 = {_sp.TABBLAD} (per instelling); kies resource 0.")
    try:
        return bestand.lader()
    except _sp.StudentenprognosesOnbereikbaar as e:
        if isinstance(e.__cause__, httpx.HTTPError):
            raise e.__cause__ from e
        raise


def etiket(dataset_id: str) -> str | None:
    """Wat de bronregel achter de titel zet; None voor een ander bestand."""
    return bestand.etiket if (bestand := _BESTANDEN.get(dataset_id)) else None


def noten(dataset_id: str) -> list[str]:
    """De noot van het bestand bij elke selectie en export; leeg voor een ander bestand."""
    return [bestand.noot] if (bestand := _BESTANDEN.get(dataset_id)) else []


def alleen_ho(dataset_id: str | None) -> bool:
    bestand = _BESTANDEN.get(dataset_id or "")
    return bestand is not None and bestand.sector == "HO"


def achter_prognosepoort(dataset_id: str | None) -> bool:
    """Een prognosebestand dat de zoekfunctie alleen bij een vraag naar een prognose of verwachting vooraan zet."""
    return (dataset_id or "") in _BESTANDEN


def details(dataset_id: str) -> dict:
    """Voor dataset_details: de beperking voluit, de onderdrukking en de licentie; leeg voor een ander bestand."""
    if not (bestand := _BESTANDEN.get(dataset_id)):
        return {}
    return {"beperking": bestand.noot, "onderdrukking": bestand.onderdrukking, "licentie": bestand.licentie}


def _jaren(jaren: pd.Series) -> str | None:
    if jaren.empty:
        return None
    van, tot = int(jaren.min()), int(jaren.max())
    return str(van) if van == tot else f"{van}-{tot}"


def lading(dataset_id: str, df: pd.DataFrame, peilmoment: str | None, bronhash: str | None) -> dict | None:
    """Het blok `prognose` voor get_duo_data: wat het antwoord over dit bestand moet zeggen; None voor een ander."""
    if not (bestand := _BESTANDEN.get(dataset_id)):
        return None
    soort = df["TELLING_OF_PROGNOSE"] if "TELLING_OF_PROGNOSE" in df.columns else pd.Series(dtype=str)
    jaren = df["JAAR"] if "JAAR" in df.columns else pd.Series(dtype=int)
    editie = _edities.get(bronhash or "", {})
    blok = {
        "bron": f"DUO, {_sp.TITEL}",
        "url": _sp.INDEX,
        "peilmoment": peilmoment,
        "teljaren": _jaren(jaren[soort == _sp.TELLING]),
        "prognosejaren": _jaren(jaren[soort == _sp.PROGNOSE]),
        "referentieraming": editie.get("referentieraming"),
        "prognoseversie": editie.get("prognoseversie"),
        "beperking": bestand.etiket,
        "noot": bestand.noot,
        "onderdrukking": bestand.onderdrukking,
        "licentie": bestand.licentie,
        "antwoord": (
            "Noem bij elk getal of het een telling of een prognose is (kolom TELLING_OF_PROGNOSE), en bij een prognose "
            "dat het een raming van DUO op basis van de Referentieramingen van OCW is, geen telling."
        ),
    }
    return {k: v for k, v in blok.items() if v is not None}


def snippetregels(dataset_id: str) -> list[str] | None:
    """De laadregels van de snippet: de lader van het pakket in plaats van duo.load; None voor een ander bestand."""
    if not (bestand := _BESTANDEN.get(dataset_id)):
        return None
    return [
        f"from onderwijsbronnen.duo import {bestand.module}",
        "",
        f"# Geen CKAN-dataset: de lader leest de pagina van DUO en het bestand ({_sp.TABBLAD}: per instelling).",
        f"df = {bestand.module}.laad().dataframe()",
    ]
