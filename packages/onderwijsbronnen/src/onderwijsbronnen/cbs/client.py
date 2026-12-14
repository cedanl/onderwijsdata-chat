from functools import lru_cache

import httpx

from . import dataderden

# StatLine, de standaard. Een AZW-tabel gaat naar DataDerden (`dataderden.basis_voor`); `basis` per aanroep wint.
BASE_API  = dataderden.BASISSEN[dataderden.STATLINE].api
BASE_FEED = dataderden.BASISSEN[dataderden.STATLINE].feed
# Zo lang wacht een gewone API-aanroep (`get`); de bronstatus van de chat wacht niet korter.
TIMEOUT_S = 30


def _ingangen(dataset_id: str, basis: str | None) -> tuple[str, str]:
    """API en feed voor deze tabel. StatLine leest `BASE_API` en `BASE_FEED` bij elke aanroep, zodat een test de client
    met monkeypatch op een nepserver zet (tests/nepserver.py in de app)."""
    gekozen = dataderden.basis(dataset_id, basis)
    if gekozen is dataderden.BASISSEN[dataderden.STATLINE]:
        return BASE_API, BASE_FEED
    return gekozen.api, gekozen.feed


def get(dataset_id: str, endpoint: str, *, basis: str | None = None, **params):
    """Een endpoint van de API (TableInfos, DataProperties, een dimensie). `basis` (statline of dataderden) kiest de
    catalogus; zonder kiest de tabel zelf (`dataderden.basis_voor`)."""
    params.setdefault("$format", "json")
    api, _ = _ingangen(dataset_id, basis)
    url = f"{api}/{dataset_id}/{endpoint}"
    r = httpx.get(url, params=params, timeout=TIMEOUT_S)
    r.raise_for_status()
    return r.json()["value"]


def _strip(rows):
    return [
        {k: v.strip() if isinstance(v, str) else v for k, v in row.items()}
        for row in rows
    ]


def data(dataset_id: str, *, basis: str | None = None, **params):
    """Fetch TypedDataSet via ODataFeed (supports $filter + pagination); `basis` zoals bij `get`."""
    rows = []
    skip = params.pop("$skip", 0)
    page = params.pop("$top", None)
    single_page = page is not None
    _, feed = _ingangen(dataset_id, basis)

    while True:
        r = httpx.get(
            f"{feed}/{dataset_id}/TypedDataSet",
            params={"$format": "json", "$top": page or 10000, "$skip": skip, **params},
            timeout=60,
        )
        r.raise_for_status()
        batch = r.json()["value"]
        rows.extend(batch)
        if single_page or len(batch) < (page or 10000):
            break
        skip += (page or 10000)
    return _strip(rows)


def properties(dataset_id: str, basis: str | None = None):
    return get(dataset_id, "DataProperties", basis=basis)


def dimension(dataset_id: str, dim: str, basis: str | None = None):
    """Returns a Key→Title dict for a dimension."""
    rows = get(dataset_id, dim, basis=basis)
    return {r["Key"].strip(): r["Title"].strip() for r in rows}


@lru_cache(maxsize=128)
def definitions(dataset_id: str, basis: str | None = None) -> dict[str, dict]:
    """Geeft kolomdefinities terug voor een CBS dataset.

    Returns dict van kolomsleutel → {title, description, unit, type, datatype, decimals}.
    Kolommen zonder Key (TopicGroups zonder sleutel) worden overgeslagen.
    """
    props = properties(dataset_id, basis)
    result = {}
    for p in props:
        key = (p.get("Key") or "").strip()
        if not key:
            continue
        result[key] = {
            "title": (p.get("Title") or "").strip(),
            "description": (p.get("Description") or "").strip(),
            "unit": (p.get("Unit") or "").strip(),
            "type": (p.get("Type") or "").strip(),
            "datatype": (p.get("Datatype") or "").strip(),
            "decimals": p.get("Decimals"),
        }
    return result
