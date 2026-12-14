"""
Discovery-diff: meldt CBS-tabellen onder onderwijsthema's die nog niet in de
catalogus staan, geclassificeerd op productscope (mbo/hbo/wo). De uitkomst is een
JSON-rapport voor review; er wordt niets automatisch aan de catalogus toegevoegd.

Twee catalogi: StatLine (opendata.cbs.nl) met de themasweep, en CBS DataDerden
(dataderden.cbs.nl) zonder themasweep: daar de tabellen met een onderwijstitel uit
de catalogi in DATADERDEN_CATALOGI (AZW, Arbeidsmarkt Zorg en Welzijn). DataDerden
heeft 848 tabellen (Jeugdmonitor, MVstat, InterReg, …); alleen AZW hoort bij de chat.

Het rapport scheidt:
  - nieuw_voor_review:   mogelijk mbo/hbo/wo-relevant (inclusief onbekend)
  - uitgesloten:         buiten scope, arbeidsmarkt-only of al beoordeeld en afgewezen
                         (BEOORDEELDE_TABEL_IDS), met motivatie
  - bestaand:            sectorclassificatie van de bestaande records, actief vs. archief
  - bestaand_niet_gevonden: catalogusitems die de themasweep niet meer vindt
                            (informatief; verdwijnen nooit stilzwijgend)

Gebruik:
  uv run python catalogus/cbs/discovery_diff.py
  uv run python catalogus/cbs/discovery_diff.py --output pad.json
"""
import argparse
import json
import re
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from sector import classificeer_sector, is_toegelaten, ONBEKEND
from onderwijsbronnen.cbs import dataderden

ROOT = Path(__file__).parent.parent.parent
CATALOG = "https://opendata.cbs.nl/ODataCatalog"
API = "https://opendata.cbs.nl/ODataApi/OData"
CATALOGUS = ROOT / "data/02-prepared/cbs_datasets_ai.json"
DEFAULT_OUTPUT = ROOT / "data/03-output/cbs_discovery.json"
SCHEMA_VERSIE = 1
# CBS DataDerden: dezelfde OData, een andere basis-URL (onderwijsbronnen.cbs.dataderden).
DATADERDEN = dataderden.BASISSEN[dataderden.DATADERDEN]
# De catalogi binnen DataDerden (veld Catalog) die de sweep leest, en het thema-ID waaronder hun tabellen in het
# rapport staan (geen echt CBS-thema: DataDerden heeft geen themahiërarchie voor deze tabellen).
DATADERDEN_CATALOGI = (dataderden.AZW_CATALOGUS,)
DATADERDEN_THEMA = -2

# Themasweep: onderwijsthema's worden uit de live themahiërarchie afgeleid (eigen titel
# of die van een bovenliggend thema), niet uit een vaste ID-lijst. Zo vallen hernummerde
# of nieuwe thema's niet buiten de sweep, zoals 118 'Onderwijs' onder 'Caribisch Nederland'
# (84312NED, Caribisch NL; studenten mbo). De classificatie beslist daarna over scope.
_ONDERWIJS_THEMA = re.compile(
    r"onderwijs|\bmbo\b|\bhbo\b|\bwo\b|\bho\b|student|gediplomeerd|schoolverlat|\bvsv\b|leven ?lang", re.I)
# Gemotiveerde uitzonderingen die de titelregel mist: {id: reden}.
EXTRA_THEMA_IDS: dict[int, str] = {}
EXTRA_TABEL_IDS: dict[str, str] = {}
# CBS-miscategorisaties onder onderwijsthema's
UITGESLOTEN_THEMA_NAMEN = {"Toerisme", "Bouwen en wonen", "Hypotheken", "Prijzen"}
# Tabellen die een discovery-issue al beoordeeld en afgewezen heeft: {id: reden met issue}. Ze gaan naar `uitgesloten`,
# zodat het issue niet elke week dezelfde tabellen meldt en een echt nieuwe ertussen opvalt (#1059). Per tabel, niet per
# thema: het thema van de SES-tabellen kan ook onderwijstabellen bevatten. Wie een discovery-issue afhandelt, zet de
# afgewezen tabellen hier (docs/operatie.md). Een tabel die toch in de catalogus komt, telt als al_in_catalogus.
BEOORDEELDE_TABEL_IDS: dict[str, str] = {
    "83861NED": "bevolking van Caribisch Nederland naar opleidingsniveau, geen studenten; mbo in CN staat als "
                "84312NED (cbs-onderwijsdata#35, #1056)",
    **{tid: "SES-scores van huishoudens per wijk en buurt, geen onderwijsdata (cbs-onderwijsdata#35, #1056)"
       for tid in ("85163NED", "85539NED", "85900NED", "86092NED", "86296NED")},
    # Triage van 19-11-2026 op #1056: de 41 historische tabellen die niet in de catalogus komen.
    **{tid: f"ho-tabel vervangen door een lopende catalogustabel ({opvolger}) (#1056)" for tid, opvolger in (
        ("83538NED", "85421NED"), ("83811NED", "85776NED"), ("83812NED", "85777NED"), ("83813NED", "85778NED"),
        ("83814NED", "85779NED"), ("83090NED", "85776NED"), ("83091NED", "85778NED"))},
    **{tid: "vsv naar verdacht van een misdrijf: gevoelige uitsplitsing, en gemengd vo/mbo (#1056)"
       for tid in ("71303ned", "71304ned", "71305ned", "71306ned", "71307ned", "71308ned")},
    **{tid: "vsv 2004-2009 naar huishouden of verblijfsduur: gemengd vo/mbo, zonder opvolger; elke tabel zou een "
            "eigen sectorfilter in code vragen (#1056)"
       for tid in ("71295ned", "71296ned", "71297ned", "71298ned", "71299ned")},
    **{tid: f"vsv-tabel vervangen door een lopende catalogustabel ({opvolger}) (#1056)" for tid, opvolger in (
        ("84781NED", "85367NED"), ("84782NED", "85368NED"), ("84555NED", "85948NED"), ("83729NED", "85948NED"))},
    **{tid: "studieterugkeer van vsv'ers 2004-2007: vo of mbo staat alleen in de meetkolommen, geen sectorfilter "
            "mogelijk; gearchiveerde vo-context komt er niet bij (#877, #1056)"
       for tid in ("80604ned", "80605ned")},
    **{tid: "bedrijfsopleidingen, geen selectie op mbo/hbo/wo; vervangen door 81848NED/81850NED (#1056)"
       for tid in ("03736ned", "37931NED", "37945gld", "71254ned", "71514ned")},
    **{tid: "bevolkingsenquête over post-initieel of niet-bekostigd onderwijs, geen selectie op mbo/hbo/wo (#1056)"
       for tid in ("70676ned", "70987ned", "70988ned")},
    **{tid: f"leven lang leren, geen selectie op mbo/hbo/wo; opvolger {opvolger} staat in de catalogus (#1056)"
       for tid, opvolger in (("84277NED", "85315NED"), ("84279NED", "85624NED"))},
    **{tid: "cursusdeelnemers (niet-formeel leren), geen selectie op mbo/hbo/wo (#1056)"
       for tid in ("80463ned", "82107NED", "82108NED", "82116NED", "83143NED", "83144NED")},
    "81869NED": "Caribisch Nederland, basisonderwijs en mbo samen, onderwijs alleen in de meetkolommen; mbo in CN "
                "staat als 84312NED (#1056)",
    # Besluit van 12-12-2026 op de 12 tabellen die op een besluit wachtten (#1474): de vier vsv-tabellen
    # 71291ned-71294ned komen in de catalogus, deze acht niet.
    **{tid: f"{onderwerp} van afgestudeerden uit het ho {jaren}: arbeidsmarkt na het onderwijs, te oud en buiten "
            "de gewenste scope (#1474)"
       for tid, onderwerp, jaren in (
           ("70784ned", "arbeidsmarktpositie", "1998-2000"),
           ("80450ned", "arbeidsmarktpositie", "2000-2004"), ("80451ned", "kenmerken van werk", "2000-2004"),
           ("80452ned", "loon", "2000-2004"), ("80459ned", "arbeidsmarktpositie", "2005-2009"),
           ("80460ned", "kenmerken van werk", "2005-2009"), ("80461ned", "loon", "2005-2009"))},
    "70790ned": "bijbanen van ingeschrevenen in het ho 1998/'99-2000/'01: een bijbaan naast de studie is "
                "arbeidsmarkt, geen onderwijsdata; te oud en buiten de gewenste scope (#1474)",
    # CBS DataDerden, catalogus AZW (#1675): de stopgezette reeks naar studierichting 2010/'11-2019/'20; elke tabel
    # heeft een lopende opvolger naar opleiding in de catalogus (24026NED → 24102NED, …, 24040NED → 24116NED).
    **{f"{oud}NED": f"AZW-tabel (DataDerden) naar studierichting, stopgezet; vervangen door de lopende catalogustabel "
                    f"{oud + 76}NED naar opleiding (#1675)"
       for oud in range(24026, 24041)},
}


def selecteer_themas(themas: list[dict]) -> dict[int, str]:
    """Thema-ID → motivatie, voor elk thema dat zelf of via een voorouder over onderwijs gaat."""
    per_id = {t["ID"]: t for t in themas}

    def onderwijs_voorouder(t: dict) -> str | None:
        gezien = set()
        while t and t["ID"] not in gezien:
            gezien.add(t["ID"])
            if _ONDERWIJS_THEMA.search(t.get("Title") or ""):
                return t["Title"]
            t = per_id.get(t.get("ParentID"))
        return None

    gekozen = {}
    for t in themas:
        if t.get("Title") in UITGESLOTEN_THEMA_NAMEN:
            continue
        bron = onderwijs_voorouder(t)
        if bron:
            gekozen[t["ID"]] = f"onderwijsthema ({bron})"
    for tid, reden in EXTRA_THEMA_IDS.items():
        gekozen.setdefault(tid, f"uitzondering: {reden}")
    return gekozen


def _get(url: str, **params) -> list[dict]:
    params.setdefault("$format", "json")
    r = httpx.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()["value"]


def fetch_sweep(thema_ids: list[int] | None = None) -> tuple[dict[str, int], dict[int, str], list[int]]:
    """Tables_Themes per thema → ({tabel-ID: thema-ID}, themanamen, aangevraagde thema-ID's).

    Zonder ``thema_ids`` worden de onderwijsthema's uit de live hiërarchie gekozen.
    """
    themas = _get(f"{CATALOG}/Themes")
    namen = {r["ID"]: r["Title"] for r in themas}
    if thema_ids is None:
        thema_ids = sorted(selecteer_themas(themas))
    ids: dict[str, int] = {}
    for tid in thema_ids:
        rows = _get(f"{CATALOG}/Tables_Themes", **{"$filter": f"ThemeID eq {tid}", "$select": "TableIdentifier,ThemeID"})
        for r in rows:
            ids.setdefault(r["TableIdentifier"], tid)
    for tabel in EXTRA_TABEL_IDS:
        ids.setdefault(tabel, -1)
    namen[-1] = "uitzondering (EXTRA_TABEL_IDS)"
    return ids, namen, list(thema_ids)


def fetch_dataderden(catalogi: tuple[str, ...] = DATADERDEN_CATALOGI) -> tuple[dict[str, int], dict[int, str]]:
    """De tabellen uit CBS DataDerden → ({tabel-ID: DATADERDEN_THEMA}, {DATADERDEN_THEMA: naam}).

    Geen themasweep: per catalogus in `catalogi` de tabellen waarvan de titel over onderwijs gaat (dezelfde regel als
    de onderwijsthema's van StatLine). De classificatie beslist daarna over scope, zoals bij StatLine.
    """
    ids: dict[str, int] = {}
    for catalogus in catalogi:
        rows = _get(f"{DATADERDEN.catalogus}/Tables",
                    **{"$filter": f"Catalog eq '{catalogus}'", "$select": "Identifier,Title,Catalog"})
        for r in rows:
            if _ONDERWIJS_THEMA.search(r.get("Title") or ""):
                ids.setdefault(r["Identifier"], DATADERDEN_THEMA)
    return ids, {DATADERDEN_THEMA: f"CBS DataDerden, catalogus {', '.join(catalogi)}"}


def fetch_details(dataset_id: str, api: str = API) -> dict:
    """Titel, frequentie, periode, wijzigingsdatum en dimensietitels van één tabel; `api` is StatLine of DataDerden."""
    info = (_get(f"{api}/{dataset_id}/TableInfos") or [{}])[0]
    props = _get(f"{api}/{dataset_id}/DataProperties")
    return {
        "titel": (info.get("Title") or "").strip(),
        "frequentie": (info.get("Frequency") or "").strip(),
        "periode": (info.get("Period") or "").strip(),
        "modified": str(info.get("Modified") or "")[:10] or None,
        "dimensies": [p["Title"].strip() for p in props if p.get("Type") in ("Dimension", "GeoDimension")],
    }


def _archief(details: dict) -> bool:
    return "stopgezet" in details["frequentie"].lower() or bool(details["modified"] and details["modified"] < "2021-01-01")


def bouw_rapport(catalogus: list[dict], sweep: dict[str, int], themanamen: dict[int, str], details: dict[str, dict],
                 aangevraagde_themas: list[int] | None = None) -> dict:
    """Pure functie: combineert catalogus, themasweep en tabeldetails tot het rapport."""
    in_catalogus = {r["_cbs_id"].upper(): r for r in catalogus}
    beoordeeld = {k.upper(): reden for k, reden in BEOORDEELDE_TABEL_IDS.items()}
    nieuw, uitgesloten = [], []
    for tid in sorted(i for i in sweep if i.upper() not in in_catalogus):
        d = details.get(tid)
        thema = themanamen.get(sweep[tid], "")
        if tid.upper() in beoordeeld:
            d = d or {"titel": "", "frequentie": "", "periode": "", "modified": None, "dimensies": []}
            uitgesloten.append({
                "dataset_id": f"cbs:{tid}", "titel": d["titel"], "thema": thema, "periode": d["periode"],
                "gearchiveerd": _archief(d), "classificatie": "beoordeeld", "sectoren": [],
                "motivatie": f"al beoordeeld en afgewezen: {beoordeeld[tid.upper()]}", "arbeidsmarkt_only": False,
                "advies": "niet_toevoegen"})
            continue
        if d is None:  # details niet op te halen: een thema alleen is geen bewijs
            d = {"titel": "", "frequentie": "", "periode": "", "modified": None, "dimensies": []}
            kl = {"classificatie": ONBEKEND, "sectoren": [], "arbeidsmarkt_only": False,
                  "motivatie": "tabeldetails niet op te halen; review nodig"}
        else:
            kl = classificeer_sector(d["titel"], thema, d["dimensies"])
        item = {"dataset_id": f"cbs:{tid}", "titel": d["titel"], "thema": thema, "periode": d["periode"],
                "gearchiveerd": _archief(d), "classificatie": kl["classificatie"], "sectoren": kl["sectoren"],
                "motivatie": kl["motivatie"], "arbeidsmarkt_only": kl["arbeidsmarkt_only"]}
        if is_toegelaten(kl["classificatie"]) or kl["classificatie"] == ONBEKEND:
            item["advies"] = "review"
            nieuw.append(item)
        else:
            item["advies"] = "niet_toevoegen"
            uitgesloten.append(item)

    bestaand, per_klasse = [], {}
    for r in catalogus:
        kl = classificeer_sector(r.get("bron", ""), r.get("_thema", ""), r.get("_dimensies", []))
        gecureerd = r.get("onderwijstype", [])
        # Regels en curatie spreken elkaar tegen: curatie zegt zuiver mbo/hbo/wo, regels zeggen buiten scope.
        afwijkend = (kl["classificatie"] == "buiten_scope"
                     and bool(gecureerd) and {t.upper() for t in gecureerd} <= {"MBO", "HBO", "WO"})
        bestaand.append({"dataset_id": f"cbs:{r['_cbs_id']}", "classificatie": kl["classificatie"],
                         "gecureerd_onderwijstype": gecureerd, "gearchiveerd": bool(r.get("_archief")),
                         "motivatie": kl["motivatie"], "afwijkend_van_curatie": afwijkend})
        sleutel = "historisch" if r.get("_archief") else "actief"
        per_klasse.setdefault(kl["classificatie"], {"actief": 0, "historisch": 0})[sleutel] += 1

    return {
        "schema_version": SCHEMA_VERSIE,
        "thema_ids": sorted(set(sweep.values())),
        "thema_ids_aangevraagd": sorted(aangevraagde_themas) if aangevraagde_themas is not None else None,
        "mislukte_details": sorted(f"cbs:{i}" for i in sweep if i.upper() not in in_catalogus and i not in details),
        "samenvatting": {
            "gevonden_in_sweep": len(sweep),
            "al_in_catalogus": len(sweep) - len(nieuw) - len(uitgesloten),
            "nieuw_voor_review": len(nieuw),
            "uitgesloten": len(uitgesloten),
            "uitgesloten_arbeidsmarkt_only": sum(1 for u in uitgesloten if u["arbeidsmarkt_only"]),
            "nieuw_voor_review_actief": sum(1 for n in nieuw if not n["gearchiveerd"]),
            "nieuw_voor_review_historisch": sum(1 for n in nieuw if n["gearchiveerd"]),
            "bestaand_per_classificatie": per_klasse,
            "bestaand_afwijkend_van_curatie": sum(1 for b in bestaand if b["afwijkend_van_curatie"]),
        },
        "nieuw_voor_review": nieuw,
        "uitgesloten": uitgesloten,
        "bestaand": bestaand,
        "bestaand_niet_gevonden": sorted(f"cbs:{i}" for i in (r["_cbs_id"] for r in catalogus) if i.upper() not in {s.upper() for s in sweep}),
    }


def main():
    p = argparse.ArgumentParser(
        description="Meld nieuwe CBS-tabellen onder onderwijsthema's en in CBS DataDerden (AZW) ter review.")
    p.add_argument("--output", default=str(DEFAULT_OUTPUT))
    p.add_argument("--fail-on-new", action="store_true", help="exit 3 als er nieuwe tabellen voor review zijn")
    args = p.parse_args()

    catalogus = json.loads(CATALOGUS.read_text(encoding="utf-8"))
    bekend = {r["_cbs_id"].upper() for r in catalogus}
    print("Themasweep via Tables_Themes...")
    sweep, namen, themas = fetch_sweep()
    print(f"{len(themas)} onderwijsthema's uit de themahiërarchie")
    print(f"CBS DataDerden, catalogus {', '.join(DATADERDEN_CATALOGI)}...")
    derden, derden_namen = fetch_dataderden()
    print(f"{len(derden)} DataDerden-tabellen met een onderwijstitel")
    namen.update(derden_namen)
    for tid, thema in derden.items():
        sweep.setdefault(tid, thema)
    nieuw_ids = [i for i in sweep if i.upper() not in bekend]
    print(f"{len(sweep)} tabellen in sweep, {len(nieuw_ids)} niet in catalogus; details ophalen...")
    details = {}
    for n, tid in enumerate(nieuw_ids, 1):
        try:
            details[tid] = fetch_details(tid, DATADERDEN.api if tid in derden else API)
        except Exception as e:
            print(f"  [{n}/{len(nieuw_ids)}] {tid} FOUT: {type(e).__name__}")
    rapport = bouw_rapport(catalogus, sweep, namen, details, themas)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    s = rapport["samenvatting"]
    print(f"Review: {s['nieuw_voor_review']} (actief {s['nieuw_voor_review_actief']}), "
          f"uitgesloten: {s['uitgesloten']} → {out}")
    if args.fail_on_new and s["nieuw_voor_review"]:
        sys.exit(3)


if __name__ == "__main__":
    main()
