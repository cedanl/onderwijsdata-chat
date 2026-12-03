"""Een nagebootste CBS-feed voor tests: `tools.cbs.data` in het klein (#841).

De feed filtert vaste rijen zoals de echte bron de `$filter` toepast die `tools/cbs_selectie.py` bouwt: elke
`and`-clausule moet kloppen, een `(… or …)`-groep op één van haar delen, en elke vergelijking heeft de vorm
`trim(Dimensie) eq 'code'` (ADR-006).
"""

from collections.abc import Callable
from typing import Any


def _klopt_een(rij: dict, clausule: str) -> bool:
    kolom, _, waarde = clausule.strip("() ").partition(" eq ")
    return str(rij[kolom.removeprefix("trim(").removesuffix(")")]) == waarde.strip("'")


def _klopt(rij: dict, clausule: str) -> bool:
    return any(_klopt_een(rij, deel) for deel in clausule.split(" or "))


def maak_feed(rijen: list[dict]) -> Callable[..., list[dict]]:
    """Een vervanger voor `tools.cbs.data` die uit `rijen` de rijen teruggeeft die bij de `$filter` passen."""

    def feed(dataset_id, **params):
        clausules = [c for c in str(params.get("$filter") or "").split(" and ") if c]
        return [dict(r) for r in rijen if all(_klopt(r, c) for c in clausules)]

    return feed


def maak_get(tabellen: dict[str, dict]) -> Callable[..., list[dict]]:
    """Een vervanger voor `client.get` (en `tools.cbs.get`): DataProperties, de dimensies en TableInfos van vaste tabellen.

    `tabellen` is per dataset-ID een dict met `eigenschappen` (DataProperties) en `dimensies` (per dimensie de rijen met
    Key, Title en waar de bron hem heeft Status), zoals `COHORT` hieronder."""

    def get(dataset_id, endpoint, **params):
        tabel = tabellen[dataset_id]
        if endpoint == "DataProperties":
            return [dict(p) for p in tabel["eigenschappen"]]
        if endpoint == "TableInfos":
            return [{"Description": "", "Modified": "2025-06-01T02:00:00"}]
        return [dict(r) for r in tabel["dimensies"].get(endpoint, [])]

    return get


# Een vaste CBS-tabel in de vorm van 83282NED (cohort hbo/wo): TypedDataSet plus DataProperties en dimensietabellen met
# Title en Status. De Keys van de dimensies hebben spaties zoals bij CBS; de rijen zijn al gestript, zoals `data()` ze
# geeft. Startjaar is de tijddimensie: zijn Status wordt Periodestatus.
COHORT_ID = "83282NED"
_GESLACHT = [("T001038", "Totaal mannen en vrouwen"), ("3000", "Mannen"), ("4000", "Vrouwen")]
_STARTJAAR = [("2018SJ00", "2018/'19", "Definitief"), ("2019SJ00", "2019/'20", "Voorlopig")]
_PEILMOMENT = [("A025291", "1 jaar na startjaar"), ("A025292", "2 jaar na startjaar")]
COHORT: dict[str, Any] = {
    "eigenschappen": [
        {"Key": "Geslacht", "Title": "Geslacht", "Type": "Dimension"},
        {"Key": "Startjaar", "Title": "Startjaar", "Type": "TimeDimension"},
        {"Key": "Peilmoment", "Title": "Peilmoment", "Type": "Dimension"},
        {"Key": "Studenten_1", "Title": "Studenten", "Type": "Topic", "Datatype": "Double", "Unit": "aantal"},
    ],
    "dimensies": {
        "Geslacht": [{"Key": f"{k}   ", "Title": t, "Description": None} for k, t in _GESLACHT],
        "Startjaar": [{"Key": k, "Title": t, "Description": None, "Status": s} for k, t, s in _STARTJAAR],
        "Peilmoment": [{"Key": f"{k} ", "Title": t, "Description": None} for k, t in _PEILMOMENT],
    },
    "rijen": [
        {"ID": i, "Geslacht": g, "Startjaar": s, "Peilmoment": p, "Studenten_1": float(100 * (i + 1))}
        for i, (g, s, p) in enumerate((g, s, p) for g, _ in _GESLACHT for s, _, _ in _STARTJAAR for p, _ in _PEILMOMENT)
    ],
}
