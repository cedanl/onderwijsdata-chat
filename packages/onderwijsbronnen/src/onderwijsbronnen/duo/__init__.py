"""DUO open data client via onderwijsdata.duo.nl (CKAN API).

onderwijsdata.duo.nl draait CKAN 2.11 — alle 57 datasets zijn beschikbaar
via een REST-API zonder authenticatie.

Gebruik:
    from onderwijsbronnen import duo

    # Catalogus bekijken (live van CKAN)
    datasets = duo.catalog()
    print(datasets[0])

    # Beschikbare bestanden per dataset
    duo.resources("01voins-v1")

    # Data laden als DataFrame
    df = duo.load("01voins-v1")        # eerste resource (index 0)
    df = duo.load("p01hoinges", 1)     # tweede resource
    df = duo.load("p01hoinges", "c454d7e1-b9b1-4460-b9ff-55938c85788e")  # op UUID (stabiel)
    duo.resource_schemas("p01hoinges")  # officiële kolomtypes per resource, offline

    # Financiële kengetallen en rijksbijdragen per bestuur (verantwoording uit XBRL, geen CKAN; #935)
    from onderwijsbronnen.duo import financien
    financien.overzicht(financien.laad(), "40597")

    # Indicatoren van de kwaliteitsafspraken mbo 2024-2027 per instelling (één xlsx per levering, geen CKAN)
    from onderwijsbronnen.duo import kwaliteitsafspraken
    kwaliteitsafspraken.laad().van("25LH")

    # Hoofdinschrijvingen mbo per onderwijslocatie en per aanbieder op een locatie (CSV's per jaar, geen CKAN)
    from onderwijsbronnen.duo import mbo_locaties
    mbo_locaties.laad().rijen(mbo_locaties.LOCATIE, plaats="Doetinchem")

    # Herkomst van de eerstejaars mbo en ho (stromen; één CSV per jaar en bestemming, geen CKAN; vo-scholen niet bij naam)
    from onderwijsbronnen.duo import herkomst
    herkomst.laad(herkomst.HO).rijen_van(instellingscodes=["01VU"], opleidingscodes=["34560"])

    # Studentenprognoses hbo en wo per instelling: tellingen 2018-2025 en prognoses 2026-2039 (één xlsx, geen CKAN)
    from onderwijsbronnen.duo import studentenprognoses_ho
    studentenprognoses_ho.laad().dataframe()   # kolom TELLING_OF_PROGNOSE: Telling of Prognose
"""
from __future__ import annotations
import hashlib
import io
import json
from functools import lru_cache

import httpx

from .._kern import broncontract, sleutels, verrijking
from . import financien, herkomst, kwaliteitsafspraken, mbo_locaties, studentenprognoses_ho
from .notes import details_from_pkg, zoekkaart_tijd

# Algemene definities: alleen wat in elke dataset met deze kolom klopt. Controle tegen de
# volledige domeinen in duo_resource_schemas.json (2026-10-05). Wat per dataset verschilt
# (studiejaar, peildatum, codes) staat in DUO_COLUMN_GLOSSARY_SCOPED, niet hier.
DUO_COLUMN_GLOSSARY: dict[str, str] = {
    "BRIN_NUMMER": "Basisregistratie Instellingen-nummer: unieke code voor elke onderwijsinstelling.",
    "INSTELLINGSCODE_ACTUEEL": "Actuele BRIN-code van de instelling (kan afwijken van historische code bij fusie of naamswijziging).",
    "INSTELLINGSNAAM_ACTUEEL": "Actuele naam van de onderwijsinstelling zoals geregistreerd in de Basisregistratie Instellingen.",
    "UITSTROOM": "Studenten die de opleiding verlaten, onderscheiden in gediplomeerd en niet-gediplomeerd uitstroom.",
    "GEDIPLOMEERDEN": "Studenten die in het studiejaar een diploma of getuigschrift hebben behaald.",
    "GESLACHT": "Geslacht zoals gepubliceerd; de codes verschillen per dataset (bijv. MAN/VROUW/ONBEKEND of M/V/O).",
    "NIVEAU": "Opleidingsniveau zoals gepubliceerd; de codes verschillen per dataset (mbo: 1 t/m 4; ho: bijv. HBO-BA, WO-MA).",
    "GEMEENTENUMMER": "CBS-gemeentecode als tekst. Meestal 4 cijfers met voorloopnullen (0106); "
                      "sommige oudere bestanden publiceren zonder voorloopnullen.",
    "GEMEENTENAAM": "Naam van de gemeente conform CBS-gemeentelijke indeling.",
    "PROVINCIENAAM": "Naam van de provincie.",
    "ONDERDEEL": "Studierichting op hoofdniveau (bijv. TECHNIEK, ECONOMIE, GEZONDHEIDSZORG).",
    "SUBONDERDEEL": "Verfijning van ONDERDEEL op een gedetailleerder niveau.",
    "OPLEIDINGSNAAM_ACTUEEL": "Actuele naam van de opleiding zoals geregistreerd in CROHO (ho) of CREBO (mbo).",
    "CROHO_ONDERDEEL": "Hoofdcluster van de opleiding in het Centraal Register Opleidingen Hoger Onderwijs (CROHO).",
    "CROHO_SUBONDERDEEL": "Subcluster van de opleiding in het CROHO.",
    "CREBO_CODE": "Opleidingscode in het Centraal Register Beroepsopleidingen (CREBO) voor mbo-opleidingen.",
    "CROHO_CODE": "Opleidingscode in het Centraal Register Opleidingen Hoger Onderwijs (CROHO) voor ho-opleidingen.",
    "OPLEIDINGSCODE_ACTUEEL": "Actuele opleidingscode: CREBO-code voor mbo, CROHO-code voor ho.",
    "NATIONALITEIT": "Nationaliteit van de student (bijv. Nederlandse, niet-Nederlandse).",
    "LEEFTIJD": "Leeftijd in jaren; het peilmoment staat in de dataset (zie _tijd), niet hier.",
}

# Vervallen als algemene definitie (2026-10-05), omdat de data ze tegenspreekt:
# STUDIEJAAR ('YYYY/YYYY': alleen p01-p03 hebben de kolom, als startjaar), HERKOMST
# (waarden VZP/VZP_MTGO, niet NL/EU), SOORT_INSTELLING, TYPE_HOGER_ONDERWIJS, DIPLOMAJAAR en
# SOORT_DIPLOMA (in p04 het behaalde ho-diploma, geen vooropleiding) en AANTAL_INGESCHREVENEN
# (peildatum per dataset). Ze staan nu alleen per dataset hieronder.
# INSTROOM vervalt ook: geen DUO-bestand heeft die kolom, en de tekst (inschrijvingen in plaats van
# personen) sprak DUO en CBS tegen: eerstejaars zijn personen die voor het eerst in het hoger
# onderwijs staan ingeschreven.

_HO_1CIJFER = ("p01hoinges", "p02ho1ejrs", "p03hoinschr", "p04hogdipl")
_MBO_1CIJFER = (
    "mbo-studenten-per-instelling",
    "mbo-studenten-per-sectorkamer-en-leerweg",
    "instromende-mbo-studenten",
    "gediplomeerde-mbo-studenten",
)


def _scoped(datasets: tuple[str, ...], defs: dict[str, str]) -> dict[str, dict[str, str]]:
    return {d: dict(defs) for d in datasets}


def _samenvoegen(*delen: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
    uit: dict[str, dict[str, str]] = {}
    for deel in delen:
        for d, defs in deel.items():
            uit.setdefault(d, {}).update(defs)
    return uit


# Definities die alleen gelden voor een bepaalde dataset en die de algemene definitie
# hierboven vervangen. Alleen opnemen wat uit de bron (notes) of uit de data (volledige
# scan, duo_resource_schemas.json) is te onderbouwen; afgeleide betekenissen staan als zodanig.
DUO_COLUMN_GLOSSARY_SCOPED: dict[str, dict[str, str]] = _samenvoegen(
    # STUDIEJAAR is hier numeriek (Datastore-type 'numeric', waarden 2021-2025), geen 'YYYY/YYYY'-tekst.
    _scoped(("p01hoinges", "p02ho1ejrs", "p03hoinschr"), {
        "STUDIEJAAR": (
            "Startjaar van het studiejaar als geheel getal (2023 = studiejaar 2023/2024). "
            "Peildatum 1 oktober."
        ),
    }),
    _scoped(_HO_1CIJFER, {
        "GESLACHT": "Geslacht: MAN, VROUW of ONBEKEND.",
        "SOORT_INSTELLING": "Soort instelling zoals gepubliceerd: 'reguliere inst.' of 'WO kleine univ.'.",
        # VT/DT/DU: domein in de data (volledige scan) én letterlijk in de notes van p01-p04:
        # "De betekenis van de waarden in het attribuut OPLEIDINGSVORM is VT voltijd onderwijs,
        # DT deeltijd onderwijs en DU duaal onderwijs."
        "OPLEIDINGSVORM": (
            "Opleidingsvorm hoger onderwijs: VT = voltijd, DT = deeltijd, DU = duaal "
            "(bron: DUO-datasetbeschrijving)."
        ),
    }),
    _scoped(("p01hoinges", "p03hoinschr"), {
        "TYPE_HOGER_ONDERWIJS": "Opleidingstype: bachelor, master of postmaster.",
    }),
    {"p02ho1ejrs": {"TYPE_HOGER_ONDERWIJS": "Opleidingstype; in deze dataset (eerstejaars) alleen bachelor."}},
    {"p01hoinges": {
        "AANTAL_INGESCHREVENEN": (
            "Aantal ingeschrevenen (natuurlijke personen, hoofdinschrijvingen) op peildatum 1 oktober van het studiejaar."
        ),
    }},
    {"p04hogdipl": {
        "DIPLOMAJAAR": (
            "Jaar van het behaalde ho-diploma zoals gepubliceerd (2020-2024: de laatste vijf diplomajaren). "
            "Of dit een kalender- of studiejaar is, staat niet in de bron."
        ),
        "SOORT_DIPLOMA": (
            "Soort behaald ho-diploma, bijv. 'wo bachelor', 'wo master', 'wo postmaster'. "
            "Geen vooropleidingsdiploma."
        ),
    }},
    # LEERWEG: volledige domeinen 2026-10-05. De codes zelf staan niet in de notes; die noemen wel
    # de groepen "bol en bbl" en "examendeelnemers (niet-bekostigd)". VT/DT en OVO zijn niet gedefinieerd.
    _scoped(_MBO_1CIJFER, {
        "LEERWEG": (
            "Leerwegcode zoals gepubliceerd, o.a. BBL (beroepsbegeleidende leerweg), BOL, BOLVT en BOLDT "
            "(beroepsopleidende leerweg; VT/DT = voltijd/deeltijd, afgeleid uit de code), EX "
            "(examendeelnemers, niet-bekostigd; de notes noemen die groep, de code is afgeleid) en in "
            "gediplomeerde-mbo-studenten ook OVO (betekenis niet in de bron). Niet VOLTIJD/DEELTIJD/DUAAL."
        ),
    }),
    _scoped(("mbo-studenten-per-instelling", "instromende-mbo-studenten"), {
        "JAAR": (
            "Jaar van de peildatum 1 oktober (2025 = 1 oktober 2025, studiejaar 2025/2026). "
            "Cijfers over 2025 zijn voorlopig."
        ),
    }),
    {"studentprognoses-mbo-per-instelling": {
        "Jaar": "Kalenderjaar van de historie of prognose (2021-2040); zie kolom Type.",
        "Type": "Historie (gerealiseerd, 2021-2025) of Prognose (2026-2040). Niet optellen over beide.",
        "Versie": "Publicatieversie: 1 = februari/maart, 2 = april/mei. In het huidige bestand alleen 2.",
        "Leerweg": "Leerweg in kleine letters: bbl of bol.",
    }},
    # OPLEIDINGSVORM in mbo_opleidingsaanbod_cohorten: volledige scan 2026-10-05. Geen VT/DT/DU-codes.
    {"mbo_opleidingsaanbod": {
        "OPLEIDINGSVORM": (
            "Vorm waarin het cohort wordt gegeven, zoals gepubliceerd: KLASSIKAAL, KLASSIKAAL_EN_ONLINE, "
            "ONLINE, COACHING, LEZING of ZELFSTUDIE; kan leeg zijn. Geen VT/DT/DU-codes."
        ),
    }},
)


def column_definitions(columns: list[str], dataset_id: str | None = None) -> dict[str, str]:
    """Geeft bekende definities terug voor kolomnamen uit DUO-datasets.

    Met ``dataset_id`` gaan definities die specifiek voor die dataset gelden voor op de
    algemene definitie. Zonder ``dataset_id`` is het gedrag ongewijzigd.

    Returns dict met alleen de kolommen waarvoor een definitie bekend is.
    """
    scoped = DUO_COLUMN_GLOSSARY_SCOPED.get(dataset_id, {}) if dataset_id else {}
    return {
        col: scoped.get(col, DUO_COLUMN_GLOSSARY.get(col))
        for col in columns
        if col in scoped or col in DUO_COLUMN_GLOSSARY
    }

CKAN_BASE = "https://onderwijsdata.duo.nl/api/3/action"
# Zo lang wacht één CKAN-aanroep; de bronstatus van de chat wacht niet korter.
CKAN_TIMEOUT_S = 30
_PAGINA = 100  # package_search-rijen per vraag; CKAN staat tot 1000 toe
PORTAL_BASE = "https://onderwijsdata.duo.nl"

_GROUP_TO_ONDERWIJSTYPE = {
    "basisonderwijs": "PO",
    "voorgezet-onderwijs": "VO",
    "middelbaarberoepsonderwijs": "MBO",
    "hoger-onderwijs": "HO",
    "speciaal-onderwijs-en-leerproblemen": "SO",
    "inburgering": "Inburgering",
    "arbeidsovereenkomst-en-cao": "Arbeidsmarkt",
}


# ── publieke functies ──────────────────────────────────────────────────────────

def catalog() -> list[dict]:
    """Haal alle DUO datasets op als catalogusrecords (live van CKAN).

    Returns een lijst in hetzelfde formaat als onderwijsbronnen.catalog():
    leverancier, bron, beschrijving, periode, onderwijstype, tags, ...
    plus extra sleutels: _ckan_id, _resources.
    """
    return [_pkg_to_record(p) for p in _alle_pakketten()]


# ── broncontract (#911) ────────────────────────────────────────────────────────

BRON = "duo"
_DATA = "onderwijsbronnen.duo.data"


def catalogusrecords(live: bool = False) -> list[dict]:
    """De DUO-datasets als catalogusrecords: de gepinde snapshot met verrijking, of met `live` van CKAN.

    Beide met de records van de financiële verantwoording uit XBRL (`financien`, #935), de kwaliteitsafspraken mbo
    (`kwaliteitsafspraken`), de mbo-studenten per onderwijslocatie (`mbo-studenten-locatie`), de herkomst van de
    eerstejaars mbo en ho (`herkomst-studenten`) en de studentenprognoses ho (`studentenprognoses-ho`): die staan niet
    in CKAN.
    """
    if live:
        return [_met_sleutels(r) for r in catalog()] + _buiten_ckan()
    records = verrijking.met_verrijking(_DATA, "duo_resources.json", "duo_resources_enriched.json",
                                        verrijking.VERRIJKT_DUO)
    for r in records:
        if r.get("_tijd"):
            r["_zoekkaart"] = {**(r.get("_zoekkaart") or {}), "tijd": zoekkaart_tijd(r["_tijd"])}
    return [_met_sleutels(r) for r in records] + _buiten_ckan()


# De DUO-bronnen met een eigen lader buiten CKAN, met hun vaste sleutelkolom: `financien` per bestuur (#935, zie
# financien._SLEUTELKOLOMMEN), `kwaliteitsafspraken` per instelling (de BRIN in de kolom instellingscode),
# `mbo-studenten-locatie` per instelling en onderwijslocatie (de BRIN in de kolom instellingscode) en
# `herkomst-studenten` per bestemmingsinstelling (de BRIN in de kolom instellingscode) en `studentenprognoses-ho` per
# instelling en jaar (de BRIN in INSTELLINGSCODE, het jaar van 1 oktober in JAAR).
_BUITEN_CKAN = (
    ("duo_financien.json", [{"kolom": "Bevoegd Gezag", "sleutel": "bestuur"}]),
    ("duo_kwaliteitsafspraken.json", [{"kolom": "instellingscode", "sleutel": "brin"}]),
    ("duo_mbo_locaties.json", [{"kolom": "instellingscode", "sleutel": "brin"}]),
    ("duo_herkomst.json", [{"kolom": "instellingscode", "sleutel": "brin"}]),
    ("duo_studentenprognoses_ho.json", [{"kolom": "INSTELLINGSCODE", "sleutel": "brin"},
                                        {"kolom": "JAAR", "sleutel": "schooljaar"}]),
)


def _buiten_ckan() -> list[dict]:
    """De DUO-bronnen met een eigen lader buiten CKAN (`_BUITEN_CKAN`), in die volgorde; met `_tijd` ook de tijdclaims
    op de zoekkaart, zoals bij de CKAN-records."""
    return [
        sleutels.in_record(_met_zoekkaarttijd(r), vast, "")
        for bestand, vast in _BUITEN_CKAN
        for r in verrijking.lees_json(_DATA, bestand)
    ]


def _met_zoekkaarttijd(record: dict) -> dict:
    if not record.get("_tijd"):
        return record
    return {**record, "_zoekkaart": {**(record.get("_zoekkaart") or {}), "tijd": zoekkaart_tijd(record["_tijd"])}}


def _kolomnamen(record: dict) -> list[str]:
    """De kolommen van alle bestanden van een dataset: uit de schemasnapshot, anders uit `_kolommen`."""
    ds = _schema_snapshot()["datasets"].get(record.get("_ckan_id")) or {}
    namen = [k["naam"] for r in ds.get("resources", []) for k in r["kolommen"]]
    if namen:
        return namen
    kolommen = record.get("_kolommen") or {}
    per_bestand = all(isinstance(v, dict) for v in kolommen.values()) if isinstance(kolommen, dict) else False
    return [k for v in kolommen.values() for k in v] if per_bestand else list(kolommen)


def _met_sleutels(record: dict) -> dict:
    """Het record met `_sleutels` (#958): de sleutelkolommen in de bestanden van de dataset."""
    kolommen = _kolomnamen(record)
    reden = (
        "Geen kolom met een sleutel die een andere bron deelt (instelling, opleiding, gemeente, provincie, schooljaar)."
        if kolommen
        else "Geen kolommen bekend in de schemasnapshot of de catalogus."
    )
    return sleutels.uit_kolommen(record, kolommen, reden)


def metadata(record: dict) -> dict:
    tijd = record.get("_tijd")
    voorlopig = (tijd.get("editie") or {}).get("voorlopig") if tijd else None
    return broncontract.metadata(
        BRON,
        record["_ckan_id"],
        record.get("bron"),
        peildatum_of_editie=(record.get("_teldefinitie") or {}).get("peildatum"),
        voorlopig=bool(voorlopig) if tijd else None,
        redenen={
            "peildatum_of_editie": "geen peildatum in de DUO-beschrijving (CKAN notes)",
            "voorlopig": "de DUO-beschrijving is niet op voorlopige jaren gecontroleerd (geen _tijd)",
            "laatste_update": "DUO geeft last_modified per bestand, niet per dataset; de lader zet hem in "
                              "df.attrs['bron']",
        },
    )


def resources(dataset_id: str) -> list[dict]:
    """Geef beschikbare bestanden (resources) voor een dataset.

    Returns lijst van dicts met: naam, url, format, id, last_modified, hash, metadata_modified.
    last_modified en hash zijn de bestandsversie volgens CKAN: wanneer DUO het bestand verving
    (ISO, UTC) en de md5 die DUO ervan opgeeft. Een datastore-dump heeft ze niet (None).
    metadata_modified is van het pakket, niet van het bestand: wanneer DUO de dataset het laatst
    wijzigde. last_modified loopt soms achter op een nieuw bestand (gediplomeerde-mbo-studenten:
    2025-02-05 bij kolommen 2025, pakket 2026-02-02); de chat neemt dan die dag als versie (#1593).
    """
    pkg = _ckan("package_show", id=dataset_id)
    return [
        {
            "naam": r.get("name", ""),
            "url": _public_url(r),
            "format": r.get("format", "").upper(),
            "id": r.get("id", ""),
            "last_modified": r.get("last_modified") or None,
            "hash": r.get("hash") or None,
            "metadata_modified": pkg.get("metadata_modified") or None,
        }
        for r in pkg.get("resources", [])
    ]


def load(
    dataset_id: str,
    resource: int | str = 0,
    skiprows: int | None = None,
    **kwargs,
) -> "pd.DataFrame":
    """Download en laad een DUO dataset als DataFrame.

    Args:
        dataset_id: CKAN package-naam, bijv. "01voins-v1" of "p01hoinges"
        resource:   Index (int), CKAN resource-UUID, exacte naam of unieke naam-substring (str).
                    Een substring die op meerdere resources past geeft ``AmbigueResource``.
        skiprows:   Rijen overslaan boven de echte header (zelden nodig bij CSV)
        **kwargs:   Doorgegeven aan pd.read_csv() of pd.read_excel()

    Vereist pandas (uv add 'onderwijsbronnen[analyse]').
    """
    try:
        import pandas as pd
    except ImportError:
        raise ImportError("Installeer pandas: uv add 'onderwijsbronnen[analyse]'")

    res_list = resources(dataset_id)
    if not res_list:
        raise ValueError(f"Dataset '{dataset_id}' heeft geen downloadbare resources.")

    res = _pick_resource(res_list, resource, dataset_id)
    url = res["url"]
    fmt = res["format"].lower()
    schema = _schema_voor(dataset_id, res["id"])

    r = httpx.get(url, timeout=120, follow_redirects=True)
    r.raise_for_status()
    content = io.BytesIO(r.content)

    if "csv" in fmt:
        if skiprows is not None:
            kwargs["skiprows"] = skiprows
        if schema and "dtype" not in kwargs:
            # Codes als tekst lezen zoals de Datastore ze typeert: '0106' blijft '0106'.
            tekst = {k["naam"]: str for k in schema["kolommen"] if k["type"] == "text"}
            if tekst:
                kwargs["dtype"] = tekst
        # DUO CSV-bestanden gebruiken komma als scheidingsteken en aanhalingstekens
        df = pd.read_csv(content, **kwargs)
    else:
        kw = {"sheet_name": 0, **kwargs}
        if skiprows is not None:
            kw["skiprows"] = skiprows
        df = pd.read_excel(content, **kw)
    df.attrs["bron"] = {
        "dataset_id": dataset_id,
        "resource_id": res["id"],
        "resource_naam": res["naam"],
        "url": url,
        "schema_sha256": schema["schema_sha256"] if schema else None,
        # De versie van wat er geladen is, zonder extra aanroep: last_modified en hash uit de
        # package_show van resources(), de ETag van de download, en de md5 van de bytes zelf.
        # Is md5 gelijk aan hash, dan is dit het bestand dat DUO registreerde. Een datastore-dump
        # heeft geen last_modified, hash of ETag; md5 is er altijd.
        "last_modified": res.get("last_modified"),
        # Wanneer DUO het pakket het laatst wijzigde (package_show), naast de bestandsdatum (#1593).
        "metadata_modified": res.get("metadata_modified"),
        "hash": res.get("hash"),
        "etag": r.headers.get("ETag"),
        "md5": hashlib.md5(r.content, usedforsecurity=False).hexdigest(),
    }
    return df


laad = load  # broncontract (#911)


# ── resource-schema's (offline, RIO-10) ───────────────────────────────────────


def resource_schemas(dataset_id: str) -> list[dict]:
    """Schema's van alle resources van een dataset, uit de meegeleverde snapshot.

    Per resource: ``resource_id`` (CKAN-UUID, stabiel), bronmetadata (formaat, MIME,
    grootte, hash, ``last_modified``), ``kolommen`` met het officiële Datastore-type,
    ``definities`` die voor déze resource gelden, ``waarden`` (``volledige_scan`` met
    ``domein`` óf ``steekproef`` met alleen ``voorbeeldwaarden``) en ``inspectie.status``.
    ``technisch_aantal_rijen`` is alleen een laadcontrole, geen telling van personen.

    Lege lijst als de dataset niet in de snapshot staat. Geen netwerk nodig.
    """
    ds = _schema_snapshot()["datasets"].get(dataset_id)
    if not ds:
        return []
    return [_met_definities(dataset_id, r) for r in ds["resources"]]


def resource_schema(dataset_id: str, resource: int | str) -> dict:
    """Schema van één resource: op UUID, index, exacte naam of unieke naam-substring.

    Een ambigue substring geeft ``AmbigueResource`` met de opties; een onbekende
    dataset of resource geeft ``ResourceNietGevonden``.
    """
    from .._kern.resolutie import ResourceNietGevonden, kies
    schemas = resource_schemas(dataset_id)
    if not schemas:
        raise ResourceNietGevonden(f"Dataset '{dataset_id}' staat niet in de schema-snapshot.", [])
    items = [{**s, "id": s["resource_id"]} for s in schemas]
    gekozen = kies(items, resource, dataset_id, id_key="id")
    gekozen.pop("id")
    return gekozen


def _met_definities(dataset_id: str, res: dict) -> dict:
    uit = json.loads(json.dumps(res))
    uit["definities"] = column_definitions([k["naam"] for k in res["kolommen"]], dataset_id)
    return uit


def _schema_voor(dataset_id: str, resource_id: str) -> dict | None:
    """Snapshot-schema van een resource, alleen als de UUID exact overeenkomt."""
    ds = _schema_snapshot()["datasets"].get(dataset_id) or {}
    for r in ds.get("resources", []):
        if r["resource_id"] == resource_id and r["inspectie"]["status"] == "ok":
            return r
    return None


@lru_cache(maxsize=1)
def _schema_snapshot() -> dict:
    from importlib.resources import files
    try:
        tekst = files("onderwijsbronnen.duo.data").joinpath("duo_resource_schemas.json").read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"datasets": {}}
    return json.loads(tekst)


def search(query: str) -> list[dict]:
    """Zoek DUO datasets op een trefwoord.

    Returns catalogusrecords die matchen (zelfde formaat als catalog()).
    """
    return [_pkg_to_record(p) for p in _alle_pakketten(q=query)]


# ── intern ────────────────────────────────────────────────────────────────────

def _alle_pakketten(**params) -> list[dict]:
    """Alle treffers van package_search, per pagina tot CKAN's ``count`` bereikt is.

    Een vaste ``rows`` zonder lus liet datasets voorbij de eerste pagina stil weg.
    """
    pakketten: list[dict] = []
    while True:
        pagina = _ckan("package_search", rows=_PAGINA, start=len(pakketten), **params)
        pakketten += pagina["results"]
        if not pagina["results"] or len(pakketten) >= pagina["count"]:
            return pakketten


def _ckan(endpoint: str, **params) -> dict:
    r = httpx.get(f"{CKAN_BASE}/{endpoint}", params=params, timeout=CKAN_TIMEOUT_S)
    r.raise_for_status()
    body = r.json()
    if not body.get("success"):
        raise RuntimeError(f"CKAN fout bij {endpoint}: {body.get('error')}")
    return body["result"]


def _public_url(r: dict) -> str:
    url = r.get("url", "")
    if "beheer-ggm-ckan-prd" in url:
        return f"{PORTAL_BASE}/datastore/dump/{r['id']}"
    return url


def _pkg_to_record(pkg: dict) -> dict:
    groups = [g["name"] for g in pkg.get("groups", [])]
    onderwijstypen = [_GROUP_TO_ONDERWIJSTYPE.get(g, g) for g in groups]
    tags = [t["name"].lower() for t in pkg.get("tags", [])]

    notes = pkg.get("notes", "") or ""
    beschrijving = notes.split("\n\n")[0].replace("## ", "").replace("\r", "").strip()
    beschrijving = " ".join(beschrijving.split())[:300]

    res_list = [
        {
            "naam": r.get("name", ""),
            "url": _public_url(r),
            "format": r.get("format", "").upper(),
            "id": r.get("id", ""),
        }
        for r in pkg.get("resources", [])
    ]

    return {
        "leverancier": "DUO",
        "bron": pkg.get("title", pkg["name"]),
        "beschrijving": beschrijving,
        "periode": "Zie dataset (jaarlijks bijgewerkt)",
        "onderwijstype": onderwijstypen or ["Allen"],
        "doel": beschrijving,
        "frequentie": "Jaarlijks",
        "categorie": _groups_to_categorie(groups),
        "sectie": "DUO Open Data (CKAN)",
        "documentatie": {
            "tekst": pkg.get("title", pkg["name"]),
            "url": f"{PORTAL_BASE}/dataset/{pkg['name']}",
        },
        "filters": [],
        "sub_resources": [],
        "voorbeeldvragen": [],
        "tags": tags + ["duo", "open-data"],
        "combineerbaar_met": ["RIO organisatorische-eenheden (via BRIN-code)"],
        "_rio_resource": None,
        "_ckan_id": pkg["name"],
        "_resources": res_list,
        "_thema": _groups_to_categorie(groups),
        **details_from_pkg(pkg),
    }


def _groups_to_categorie(groups: list[str]) -> str:
    mapping = {
        "basisonderwijs": "PO",
        "voorgezet-onderwijs": "VO",
        "middelbaarberoepsonderwijs": "MBO",
        "hoger-onderwijs": "HO",
        "speciaal-onderwijs-en-leerproblemen": "SO",
        "inburgering": "Inburgering",
        "arbeidsovereenkomst-en-cao": "Arbeidsmarkt",
    }
    cats = [mapping.get(g, g) for g in groups]
    return "/".join(cats) if cats else "Overig"


def _pick_resource(res_list: list[dict], resource: int | str, dataset_id: str) -> dict:
    from .._kern.resolutie import kies
    return kies(res_list, resource, dataset_id, id_key="id")
