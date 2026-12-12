"""UWV Open Match Data client via data.overheid.nl (CKAN).

UWV publiceert wekelijkse snapshots van vacatures en werkzoekenden
per beroep, postcodegebied en provincie — inclusief opleidingsniveau-uitsplitsing.

Data loopt t/m 16 mei 2023. Volgens de documentatie van UWV op data.overheid.nl is de
reden een technische storing tijdens de productie: "De databestanden vanaf 31-05-2023 zijn
niet aanwezig en zullen niet alsnog gemaakt worden", en tot nader order verschijnen er geen
nieuwe. Actuele vacatures per kwartaal publiceren UWV (Vacaturemarkt, Spanningsindicator) en
CBS (tabel 83599NED); dit pakket laadt die niet.

Gebruik:
    from onderwijsbronnen import uwv

    # Catalogus (beschikbare snapshots)
    snapshots = uwv.catalog()

    # Meest recente snapshot laden
    df = uwv.load()

    # Specifieke datum laden
    df = uwv.load("2023-05-16")

    # Alleen vacatures
    df = uwv.load(rec_type="Vacature")
"""
from __future__ import annotations

import io
import zipfile

import httpx

from .._kern import broncontract, sleutels, verrijking

CKAN_BASE = "https://data.overheid.nl/data/api/3/action"
DATASET_ID = "uwv-open-match-data"
# Zo lang wacht de CKAN-aanroep (`package_show`); de bronstatus van de chat wacht niet korter (#1668).
CKAN_TIMEOUT_S = 15


def catalog(live: bool = False) -> list[dict]:
    """Geef beschikbare UWV Open Match snapshots als catalogusrecords.

    Args:
        live: Haal actuele lijst op van CKAN (default False, geeft statische info).
    """
    if live:
        snaps = _get_snapshots()
        dates = [s["created"][:10] for s in snaps]
        periode = f"{dates[-1]} t/m {dates[0]}" if dates else "onbekend"
        n = len(snaps)
    else:
        periode = "2019-11-26 t/m 2023-05-16 (wekelijkse momentopnamen)"
        n = 181

    return [{
        "leverancier": "UWV",
        "bron": "UWV Open Match Data",
        "beschrijving": (
            "Wekelijkse momentopnamen van vacatures en werkzoekenden per beroep, "
            "4-cijferig postcodegebied en provincie. Inclusief uitsplitsing naar "
            "opleidingsniveau (AANT_OPLNIV_1 t/m 6), leeftijd, geslacht en werkloosheidsduur."
        ),
        "periode": periode,
        "onderwijstype": ["Allen"],
        "doel": (
            "Koppeling arbeidsmarkt aan opleidingsniveau per regio. "
            "Geschikt voor analyse van vraag/aanbod per beroep en postcode."
        ),
        "frequentie": f"Historisch — {n} wekelijkse momentopnamen, gestopt mei 2023",
        "categorie": "Arbeidsmarkt",
        "sectie": "UWV / data.overheid.nl",
        "documentatie": {
            "tekst": "UWV Open Match Data op data.overheid.nl",
            "url": "https://data.overheid.nl/dataset/uwv-open-match-data",
        },
        "filters": ["beroep", "postcodegebied", "provincie", "rec_type"],
        "sub_resources": [],
        "voorbeeldvragen": [
            "Hoeveel vacatures waren er per beroep in provincie Utrecht in 2022?",
            "Wat is het opleidingsniveau van werkzoekenden in de zorg per regio?",
            "Hoe verhoudt vraag (vacatures) zich tot aanbod (werkzoekenden) per beroep?",
        ],
        "tags": ["uwv", "vacatures", "werkzoekenden", "beroep", "postcode", "opleidingsniveau", "arbeidsmarkt"],
        "combineerbaar_met": [
            "ROA AIS (arbeidsmarktprognoses per beroep)",
            "CBS (beroepsbevolking naar opleiding)",
            "RIO (onderwijslocaties per postcode)",
        ],
        "_rio_resource": None,
        "_ckan_id": DATASET_ID,
        "_roa_id": None,
        "_thema": "Arbeidsmarkt",
    }]


def resources(live: bool = True) -> list[dict]:
    """Geef beschikbare snapshots (resource-lijst van CKAN)."""
    return _get_snapshots()


def load(
    date: str = "latest",
    rec_type: str | None = None,
    **kwargs,
) -> "pd.DataFrame":
    """Download en laad een UWV Open Match snapshot als DataFrame.

    Args:
        date:     "latest" (laatste historische snapshot, niet vandaag), of datum als "YYYY-MM-DD" of "YYYYMMDD"
        rec_type: Filter op "Vacature", "ErvaringsBeroep" of "WensBeroep" (default: alle). Werkzoekenden
                  staan als ErvaringsBeroep/WensBeroep in het bestand; "Werkzoekende" bestaat niet.
                  Alleen die twee hebben opleidingsniveau (AANT_OPLNIV_*); Vacature heeft alleen AANTAL.
        **kwargs: Doorgegeven aan pd.read_csv()

    Kolommen (39 totaal):
        PEILDATUM, BEROEP_CD, REFERENTIEBEROEP, BEROEPENCLUSTER_CD, BEROEPENCLUSTER,
        POSTCODEGEBIED, PROVINCIE, GEMEENTE, REC_TYPE, AANTAL,
        GEM_LEEFTIJD, AANTAL_MAN, AANTAL_VROUW, OPLNIV_GEM,
        AANT_OPLNIV_1..6, AANT_LEEFT_*, AANT_UPW_*, AANT_WE_*

    Vereist pandas (uv add 'onderwijsbronnen[analyse]').
    """
    try:
        import pandas as pd
    except ImportError:
        raise ImportError("Installeer pandas: uv add 'onderwijsbronnen[analyse]'")

    snapshots = _get_snapshots()
    snap = _pick_snapshot(snapshots, date)

    r = httpx.get(snap["url"], timeout=120, follow_redirects=True)
    r.raise_for_status()

    from .._kern.lezen import ParserFout, SchemaFout, controleer_omvang, herkomst, lees_csv

    controleer_omvang(len(r.content), "UWV ZIP")
    try:
        zf = zipfile.ZipFile(io.BytesIO(r.content))
    except zipfile.BadZipFile as e:
        raise ParserFout(f"UWV-download is geen geldige ZIP: {e}") from e
    csvs = [i for i in zf.infolist() if i.filename.lower().endswith(".csv")]
    if not csvs:
        raise ParserFout(f"Geen CSV in UWV ZIP. Bestanden: {zf.namelist()}")
    controleer_omvang(csvs[0].file_size, f"Uitgepakte CSV {csvs[0].filename}")

    with zf.open(csvs[0]) as f:
        raw = f.read()

    df, enc = lees_csv(raw, defaults={"sep": ";", "decimal": ",", "low_memory": False}, **kwargs)

    peildata = sorted({_iso(w) for w in df["PEILDATUM"].dropna().astype(str)}) if "PEILDATUM" in df.columns else []
    df.attrs["snapshot"] = {
        "gevraagd": date,
        "peildatum": peildata[-1] if peildata else None,
        "peildata_in_bestand": peildata,
        "created": snap["created"],
        "status": "historisch_archief",
        "opmerking": "Gearchiveerde UWV-momentopname (publicatie liep t/m mei 2023); geen actuele vacatures.",
        **herkomst(r.content, snap["url"]),
        "encoding": enc,
        "bestand": csvs[0].filename,
    }

    if rec_type:
        if "REC_TYPE" not in df.columns:
            raise SchemaFout(f"Kolom REC_TYPE ontbreekt voor filter rec_type. Aanwezig: {list(df.columns)}")
        bekend = sorted(df["REC_TYPE"].dropna().unique())
        if rec_type.lower() not in {b.lower() for b in bekend}:
            hint = " Werkzoekenden staan als ErvaringsBeroep of WensBeroep." if "zoek" in rec_type.lower() else ""
            raise ValueError(f"Onbekend rec_type '{rec_type}'. In dit bestand: {bekend}.{hint}")
        df = df[df["REC_TYPE"].str.lower() == rec_type.lower()]

    return df


# ── intern ────────────────────────────────────────────────────────────────────

def _iso(datum: str) -> str:
    """PEILDATUM staat als DD-MM-YYYY in het bestand; ISO maakt sorteren en vergelijken veilig."""
    import datetime as _dt
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%Y%m%d"):
        try:
            return _dt.datetime.strptime(datum.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return datum

def _get_snapshots() -> list[dict]:
    r = httpx.get(f"{CKAN_BASE}/package_show", params={"id": DATASET_ID}, timeout=CKAN_TIMEOUT_S)
    r.raise_for_status()
    pkg = r.json()["result"]
    zips = [
        {
            "naam": res.get("name", ""),
            "url": res.get("url", ""),
            "created": res.get("created", ""),
        }
        for res in pkg.get("resources", [])
        if "ZIP" in res.get("format", "").upper()
    ]
    return sorted(zips, key=lambda r: r["created"], reverse=True)


def _pick_snapshot(snapshots: list[dict], date: str) -> dict:
    if not snapshots:
        raise RuntimeError("Geen UWV-momentopnamen gevonden.")
    if date == "latest":
        return snapshots[0]
    # Normaliseer naar YYYYMMDD voor vergelijking met URL-patroon
    d_clean = date.replace("-", "")
    if len(d_clean) != 8:
        raise ValueError(f"Ongeldige datum '{date}'. Gebruik YYYY-MM-DD of YYYYMMDD.")
    # Zoek in URL (bevat datum als YYYYMMDD) of created-veld
    matches = [
        s for s in snapshots
        if d_clean in s["url"] or d_clean in s["created"].replace("-", "")[:8]
    ]
    if not matches:
        beschikbaar = [s["created"][:10] for s in snapshots[:5]]
        raise ValueError(
            f"Geen momentopname voor '{date}'. Meest recent beschikbaar: {beschikbaar}"
        )
    return matches[0]


# ── broncontract (#911) ────────────────────────────────────────────────────────

BRON = "uwv"


def catalogusrecords() -> list[dict]:
    """De UWV-records uit uwv_resources.json (met het gevalideerde schema); `catalog()` geeft de vaste beschrijving.
    Met `_sleutels` uit de kolommen van het schema (#958)."""
    return [
        sleutels.uit_kolommen(r, (r.get("_schema") or {}).get("kolommen") or [], sleutels.GEEN_KOLOMMEN)
        for r in verrijking.lees_json("onderwijsbronnen.uwv.data", "uwv_resources.json")
    ]


laad = load


def metadata(record: dict) -> dict:
    return broncontract.metadata(
        BRON,
        record.get("_uwv_id") or record["_ckan_id"],
        record.get("bron"),
        peildatum_of_editie=(record.get("_schema") or {}).get("laatste_peildatum"),
        redenen={
            "peildatum_of_editie": "geen gevalideerd schema met laatste peildatum in de catalogus",
            "voorlopig": "een momentopname van vacatures kent geen voorlopige cijfers",
            "laatste_update": "bevroren reeks wekelijkse momentopnamen; geen wijzigingsdatum in de catalogus",
        },
    )
