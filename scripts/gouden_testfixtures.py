"""Ververs de bevroren bronbestanden onder de gouden tests van de rekenende tools (#870).

De rekenende tools (get_mbo_indicatoren, get_accreditatie, get_inspectieoordeel(_vo), de recepten van get_maat, de
UWV/ROA-tools en compute_kpi) werden alleen op vorm getest: een verschoven kolom of een verkeerde noemer viel pas op in
een handmatige eval. Dit script haalt hun bronnen één keer live op, houdt alleen de rijen over die de gouden tests
gebruiken en schrijft ze naar `tests/fixtures/gouden/`, met per bestand de bron-URL en de ophaaldatum in
`bronnen.json`. `tests/gouden.py` leest ze in plaats van het netwerk; de tests staan in `tests/test_gouden_*.py`.

    .venv/bin/python scripts/gouden_testfixtures.py

Zelfde aanpak als `scripts/duo_testfixtures.py`, met een eigen map: wie de DUO-fixtures van de dashboards ververst,
verschuift hiermee niet ongemerkt de gouden getallen. Na verversen veranderen die getallen meestal wel; reken ze dan
opnieuw na met pandas op de nieuwe bestanden (de berekening staat bij elke test) en commit bestanden en tests samen.
"""

from __future__ import annotations

import gzip
import io
import json
import sys
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import duo_testfixtures

MAP = ROOT / "tests" / "fixtures" / "gouden"
BRONNEN = MAP / "bronnen.json"
TEKSTKOLOMMEN = MAP / "tekstkolommen.json"

# De instellingen van de gouden tests. Bewust niet de Hogeschool Utrecht: die heeft de live ijkwaarden van #190.
UU = "21PD"  # Universiteit Utrecht: de ho-recepten, accreditatie en de KPI-reeks
MONDRIAAN = "27GZ"  # ROC Mondriaan: mbo-studenten per instelling en de mbo-indicatoren
INSPECTIE_INSTELLINGEN = {
    "25LH": 40597,  # ROC Midden Nederland: alleen mbo, onderzoekskader 2021 (BST2021)
    "23JA": 67237,  # Grafisch Lyceum Rotterdam: bestuur met vo en mbo (gemengd), BST2021
    # Niet in het register van de gouden tests (alleen in DUO's adressenbestand): getest op bestuursniveau (#874).
    "25PV": 40870,  # Scalda: onderzoekskader 2017 (BST2017), kwaliteitsgebieden en KA/FB-standaarden
    "23KG": 31121,  # Grafisch Lyceum Utrecht: kader 2021 in de versie van 2025 (BST21_V25), eindoordeel Onvoldoende
}
# get_inspectieoordeel_vo (#881): de gemeente van de testvraag, en zo veel po- en so-rijen die blijven staan om te tonen
# dat de tool ze weglaat.
INSPECTIE_VO_GEMEENTE = "UTRECHT"
INSPECTIE_PO_SO_RIJEN = 3
UWV_PROVINCIE = "Flevoland"  # de kleinste provincie in rijen, zodat het bestand klein blijft
UWV_KOLOMMEN = ["PEILDATUM", "PROVINCIE", "GEMEENTE", "BEROEPENCLUSTER", "AANTAL"]
# `totaal6jrperc` en `gemjaarlijksperc`: de prognose als percentage van de werkgelegenheid, tot 2030 en per jaar (#1613).
ROA_KOLOMMEN = ["regionaam", "thema", "aggregatieniveau", "waarde", "detailniveau", "onderwerp", "perc", "aantal",
                "typering", "totaal6jrperc", "gemjaarlijksperc", "versie"]  # fmt: skip
# De ho-verfijning van get_roa_benchmark (#745): de RUG-vraag, wo in de regio Groningen. ROA kent Groningen als
# arbeidsmarktregio en als provincie; `waarde` is de ONR2019-code waaruit de opleidingstypen per subsector volgen.
ROA_HO_REGIOS = ("Groningen", "provincie Groningen")
# De mbo-categorieën van get_roa_benchmark(sector=...) (#1500): elke Mbo2-4-sector, -subsector en -type, landelijk en in
# de regio van de logistiekvraag (Rijnmond); opleidingstypen heeft ROA alleen landelijk.
ROA_MBO_REGIO = "Rijnmond"

# DUO: (dataset, resource) → (kolom met de instellingscode, de codes die blijven). Het register van de app leest zijn
# mbo-instellingen uit mbo-studenten-per-instelling: dat bestand houdt de mbo-instellingen van de DUO-fixtures, anders
# kent het register in de gouden tests alleen ROC Mondriaan.
DUO: dict[tuple[str, int | str], tuple[str, set[str]]] = {
    ("p01hoinges", 4): ("INSTELLINGSCODE_ACTUEEL", {UU}),
    ("p02ho1ejrs", 4): ("INSTELLINGSCODE_ACTUEEL", {UU}),
    ("p03hoinschr", 4): ("INSTELLINGSCODE_ACTUEEL", {UU}),
    ("mbo-studenten-per-instelling", 0): ("INSTELLINGSCODE", {MONDRIAAN, *duo_testfixtures.MBO}),
    ("overzicht-erkenningen-ho", 0): ("INSTELLINGSCODE", {UU}),
    ("adressen_vo", "vestigingen"): ("GEMEENTENAAM", {INSPECTIE_VO_GEMEENTE}),  # get_inspectieoordeel_vo (#881)
}

# CBS: de landelijke recepten van get_maat, met de afbakeningen die de tests vragen.
CBS_AANROEPEN: dict[str, list[dict[str, Any]]] = {
    "85423NED": [{"maat": "deelnemers_ho_landelijk", "sector": s, "vorm": v} for s in ("hbo", "wo") for v in
                 ("alle", "voltijd")],
    "85354NED": [{"maat": "mbo_studenten_landelijk", "vorm": v} for v in ("alle", "bol", "bbl")],
    "85569NED": [{"maat": "doorstroom_vmbo_mbo"}],
}  # fmt: skip

MBO_INDICATOREN = "mbo-indicatoren.xlsx"
INSPECTIE = "inspectie-bg.ods"
INSPECTIE_VO = "inspectie-po-so-vo.ods"
UWV = "uwv-vacatures.csv.gz"
ROA = "roa-ais2030.csv.gz"
# De mbo-studenten per onderwijslocatie en onderwijsaanbieder: de instellingen met een locatie in Doetinchem (ROC
# Graafschap College en Zone.college), in elk bestand van elk jaar, met de bytes van DUO (codering, BOM, aanhalingstekens
# en regeleinden zoals in het origineel: die horen bij wat getest wordt).
MBO_LOCATIES_INSTELLINGEN = ("24ZZ", "31JC")


def mbo_locaties_bestand(naam: str) -> str:
    """De fixture van één CSV van DUO: `duo-mbo-locaties-<bestandsnaam>.gz`."""
    return f"duo-mbo-locaties-{naam}.gz"


# De herkomst van de eerstejaars (stromen): per bestemming één instelling en één opleiding, in elk jaar, met de rijen
# waarin DUO bij die opleiding de bestemmingsinstelling niet onderscheidt (XXXX), met de bytes van DUO (cp1252, CRLF).
# Ho: Windesheim (01VU), B Opleiding tot Verpleegkundige (34560); mbo: ROC Graafschap College (24ZZ),
# Mbo-Verpleegkundige (25655).
HERKOMST_SELECTIE = {"ho": ("01VU", "34560"), "mbo": ("24ZZ", "25655")}


def herkomst_bestand(naam: str) -> str:
    """De fixture van één herkomst-CSV van DUO: `duo-herkomst-<bestandsnaam>.gz`."""
    return f"duo-herkomst-{naam}.gz"


# De studentenprognoses ho (#1678): het tabblad per instelling met de Universiteit Utrecht (de evalvraag), Hogeschool
# Utrecht en de Protestantse Theologische Universiteit (00DV: tellingen '<5'), en het tabblad met de toelichting
# (prognoseversie, referentieraming); de andere tabbladen leest de lader niet.
STUDENTENPROGNOSES_HO = "duo-studentenprognoses-ho-2026.xlsx"
STUDENTENPROGNOSES_HO_INSTELLINGEN = (UU, "25DW", "00DV")


def duo_bestand(dataset_id: str, resource: int | str) -> str:
    return f"duo-{dataset_id}_{resource}.csv.gz"


def cbs_bestand(dataset_id: str) -> str:
    return f"cbs-{dataset_id}.json.gz"


def _csv(df, naam: str) -> None:
    # mtime 0: dezelfde bron geeft hetzelfde bestand, dus geen lege diff bij verversen.
    df.to_csv(MAP / naam, index=False, compression={"method": "gzip", "mtime": 0})


def _json_gz(waarde, naam: str) -> None:
    tekst = json.dumps(waarde, ensure_ascii=False, sort_keys=True, indent=0, default=str)
    (MAP / naam).write_bytes(gzip.compress(tekst.encode(), mtime=0))


def lees_json_gz(naam: str):
    return json.loads(gzip.decompress((MAP / naam).read_bytes()))


def _duo(bronnen: dict, tekst: dict) -> None:
    import pandas as pd
    from onderwijsbronnen import duo

    for (dataset_id, resource), (kolom, codes) in DUO.items():
        df = duo.load(dataset_id, resource)
        bron = df.attrs.get("bron") or {}
        df = df[df[kolom].astype(str).str.strip().isin(codes)]
        naam = duo_bestand(dataset_id, resource)
        _csv(df, naam)
        tekst[naam] = [k for k in df.columns if not pd.api.types.is_numeric_dtype(df[k])]
        bronnen[naam] = {"url": bron.get("url"), "bijgewerkt": bron.get("last_modified"), "filter": f"{kolom} in {sorted(codes)}",
                         "rijen": len(df)}  # fmt: skip


def _mbo_indicatoren(bronnen: dict) -> None:
    import httpx

    from tools import mbo_indicatoren as m

    with httpx.Client(headers=m._HEADERS, timeout=m._TIMEOUT_S, follow_redirects=True) as client:
        jaar, url, peildatum = m.nieuwste_editie(client.get(m.PAGINA).text)
        inhoud = m._xlsx(client.get(url))
    m.lees_xlsx(inhoud)  # leest het bestand niet, dan geen fixture
    # Het hele bestand (48 kB): de koprijen en de swap-controle per groep horen bij wat getest wordt.
    (MAP / MBO_INDICATOREN).write_bytes(inhoud)
    bronnen[MBO_INDICATOREN] = {"url": url, "editie": jaar, "peildatum": peildatum, "filter": "geen"}


def _ods_met_rijen(inhoud: bytes, houden) -> tuple[bytes, int]:
    """Het ODS-bestand met alleen de kop en de rijen waarvoor `houden(rij)` waar is, verder byte voor byte gelijk."""
    from tools import inspectie as i

    tabel = i._ODS_TABEL
    with zipfile.ZipFile(io.BytesIO(inhoud)) as z:
        bestanden = {n: z.read(n) for n in z.namelist()}
    for prefix, uri in (("office", i._ODS_OFFICE), ("table", tabel), ("text", i._ODS_TEKST.removesuffix("p"))):
        ElementTree.register_namespace(prefix, uri.strip("{}"))
    wortel = ElementTree.fromstring(bestanden["content.xml"])
    blad = next(wortel.iter(tabel + "table"))
    rijen = [r for r in blad if r.tag == tabel + "table-row"]
    # Met herhaalde cellen uitgeschreven, zoals de tool leest: lege cellen midden in een rij zijn één herhaalde cel.
    kop = i.rijwaarden(rijen[0])
    gehouden = 0
    for rij in rijen[1:]:
        waarden = i.rijwaarden(rij)
        if houden(dict(zip(kop, waarden, strict=False))):
            gehouden += 1
        else:
            blad.remove(rij)
    bestanden["content.xml"] = ElementTree.tostring(wortel, xml_declaration=True, encoding="UTF-8")
    uit = io.BytesIO()
    with zipfile.ZipFile(uit, "w") as z:
        # Het mimetype eerst en ongecomprimeerd, zoals ODF het wil; de rest gecomprimeerd, met een vaste datum.
        for naam, data in sorted(bestanden.items(), key=lambda kv: kv[0] != "mimetype"):
            info = zipfile.ZipInfo(naam, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED if naam == "mimetype" else zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return uit.getvalue(), gehouden


def _inspectie(bronnen: dict) -> None:
    import httpx

    from tools import inspectie as i

    with httpx.Client(headers=i._HEADERS, timeout=i._TIMEOUT_S, follow_redirects=True) as client:
        url = i._bg_url(client)
        inhoud = i._haal(client, url).content
    besturen = set(INSPECTIE_INSTELLINGEN.values())
    klein, gehouden = _ods_met_rijen(inhoud, lambda rij: i.bestuursnummer(rij.get("Bestuursnummer")) in besturen)
    (MAP / INSPECTIE).write_bytes(klein)
    bronnen[INSPECTIE] = {"url": url, "filter": f"Bestuursnummer in {sorted(besturen)}", "rijen": gehouden}


def _inspectie_vo(bronnen: dict) -> None:
    """Het po-so-vo-bestand met de rijen van de vo-vestigingen in INSPECTIE_VO_GEMEENTE (volgens DUO) en een paar po- en
    so-rijen erbij."""
    import httpx
    from onderwijsbronnen import duo

    from tools import inspectie as i
    from tools import inspectie_vo as v

    vestigingen = duo.load(*v._VESTIGINGEN)
    in_gemeente = vestigingen["GEMEENTENAAM"].astype(str).str.strip() == INSPECTIE_VO_GEMEENTE
    codes = set(vestigingen.loc[in_gemeente, "VESTIGINGSCODE"].astype(str).str.strip())
    with httpx.Client(headers=i._HEADERS, timeout=i._TIMEOUT_S, follow_redirects=True) as client:
        url = v._po_so_vo_url(client)
        inhoud = i._haal(client, url).content
    po_so: Counter[str] = Counter()

    def houden(rij: dict) -> bool:
        if (sector := rij.get("Sector")) in ("PO", "SO"):
            po_so[sector] += 1
            return po_so[sector] <= INSPECTIE_PO_SO_RIJEN
        return f"{rij.get('BRIN', '')}{rij.get('Vestiging', '')}" in codes

    klein, gehouden = _ods_met_rijen(inhoud, houden)
    (MAP / INSPECTIE_VO).write_bytes(klein)
    filter_ = (f"vo: BRIN + Vestiging van de vo-vestigingen in gemeente {INSPECTIE_VO_GEMEENTE} (DUO adressen_vo); "
               f"plus de eerste {INSPECTIE_PO_SO_RIJEN} po- en so-rijen")  # fmt: skip
    bronnen[INSPECTIE_VO] = {"url": url, "filter": filter_, "rijen": gehouden}


def _cbs(bronnen: dict) -> None:
    from unittest.mock import patch

    import tools.cbs
    from tools import maten

    for dataset_id, aanroepen in CBS_AANROEPEN.items():
        opname: dict = {"definitions": None, "get": {}, "rijen": []}
        echt = (tools.cbs.definitions, tools.cbs.get, tools.cbs.data)

        def definitions(ds, _echt=echt[0], _opname=opname):
            _opname["definitions"] = _echt(ds)
            return _opname["definitions"]

        def get(ds, endpoint, _echt=echt[1], _opname=opname, **params):
            assert not params, params  # labels en TableInfos: hele endpoints, geen selectie
            _opname["get"][endpoint] = _echt(ds, endpoint)
            return _opname["get"][endpoint]

        def data(ds, _echt=echt[2], _opname=opname, **params):
            rijen = _echt(ds, **params)
            _opname["rijen"] += [r for r in rijen if r not in _opname["rijen"]]
            return rijen

        tools.cbs._dimension_rows.cache_clear()
        tools.cbs._tabelbeschrijving.cache_clear()
        with (
            patch("tools.cbs.definitions", definitions),
            patch("tools.cbs.get", get),
            patch("tools.cbs.data", data),
        ):
            for aanroep in aanroepen:
                uit = json.loads(maten.get_maat(**aanroep))
                assert "data_key" in uit, uit
        _json_gz(opname, cbs_bestand(dataset_id))
        bronnen[cbs_bestand(dataset_id)] = {
            "url": f"https://opendata.cbs.nl/ODataApi/odata/{dataset_id}",
            "filter": "de rijen die get_maat opvraagt bij " + "; ".join(json.dumps(a) for a in aanroepen),
            "rijen": len(opname["rijen"]),
        }


def _uwv(bronnen: dict) -> None:
    from onderwijsbronnen import uwv

    df = uwv.load("latest", rec_type="Vacature")
    df = df.loc[df["PROVINCIE"] == UWV_PROVINCIE, UWV_KOLOMMEN]
    _csv(df, UWV)
    bronnen[UWV] = {"url": "riodata uwv.load('latest', rec_type='Vacature') (UWV Open Match)",
                    "filter": f"PROVINCIE = {UWV_PROVINCIE}; kolommen {', '.join(UWV_KOLOMMEN)}", "rijen": len(df)}  # fmt: skip


def _roa(bronnen: dict) -> None:
    from onderwijsbronnen import roa

    from data import arbeidsmarkt as a

    bestand = a.roa_bestand()  # dezelfde editie als de app (#1091)
    df = roa.load("ais2030", bestand.resource)
    themas = [a.roa_sis_thema(df), a.roa_prognose_thema(df)]
    niveaus = [n for ns in a.ROA_NIVEAUS.values() for n in ns]
    landelijk = (
        (df["regionaam"] == a.ROA_LANDELIJK)
        & (df["aggregatieniveau"] == a._ROA_NIVEAU)
        & df["detailniveau"].isin(niveaus)
    )
    # Elke ho-categorie (niveau, sector, subsector, type), landelijk en in de regio's van de RUG-vraag (#745).
    ho = (
        df["regionaam"].isin([a.ROA_LANDELIJK, *ROA_HO_REGIOS])
        & df["aggregatieniveau"].isin(list(a.ROA_AGGREGATIE.values()))
        & df["detailniveau"].astype(str).str.startswith(("Bachelor", "Master"))
    )
    mbo = (
        df["regionaam"].isin([a.ROA_LANDELIJK, ROA_MBO_REGIO])
        & df["aggregatieniveau"].isin([a.ROA_AGGREGATIE[laag] for laag in ("sector", "subsector", "type")])
        & df["detailniveau"].astype(str).str.startswith(tuple(f"{n} - " for n in a.ROA_NIVEAUS["mbo"]))
    )
    df = df.loc[
        (landelijk | ho | mbo)
        & df["thema"].isin(themas)
        & df["onderwerp"].isin([*a.ROA_SIS_INDICATOREN, *a.ROA_PROGNOSE_TOOL_INDICATOREN]),
        ROA_KOLOMMEN,
    ]
    _csv(df, ROA)
    bronnen[ROA] = {"url": f"onderwijsbronnen roa.load('ais2030', '{bestand.resource}') (ROA AIS 2030, editie "
                           f"{bestand.editie}, {bestand.bestandsnaam})", "editie": bestand.editie,
                    "filter": "de indicatoren van get_roa_benchmark (met de uitbreidings- en vervangingsvraag en "
                              "de kolommen totaal6jrperc en gemjaarlijksperc): Nederland per opleidingsniveau, en elke "
                              "ho-categorie (niveau, sector, subsector, type) in Nederland, Groningen en provincie "
                              f"Groningen, en elke Mbo2-4-categorie (sector, subsector, type) in Nederland en "
                              f"{ROA_MBO_REGIO}", "rijen": len(df)}  # fmt: skip


def _mbo_locaties(bronnen: dict) -> None:
    from onderwijsbronnen.duo import mbo_locaties as ml

    index, _ = ml.haal(ml.INDEX)
    for bestand in ml.lees_index(index.decode("utf-8", errors="replace")):
        inhoud = ml.csv_inhoud(*ml.haal(bestand.url), bestand.url)
        regels = inhoud.splitlines(keepends=True)
        houden = [regels[0]] + [
            r for r in regels[1:] if r.split(b";", 1)[0].strip(b'" ').decode("ascii") in MBO_LOCATIES_INSTELLINGEN
        ]
        fragment = b"".join(houden)
        ml.lees_csv(fragment, bestand)  # leest het fragment niet, dan geen fixture
        naam = mbo_locaties_bestand(bestand.naam)
        (MAP / naam).write_bytes(gzip.compress(fragment, mtime=0))
        bronnen[naam] = {"url": bestand.url, "jaar": bestand.jaar, "peildatum": bestand.peildatum,
                         "publicatiedatum": bestand.publicatiedatum,
                         "filter": f"eerste kolom (instellingscode) in {list(MBO_LOCATIES_INSTELLINGEN)}",
                         "rijen": len(houden) - 1}  # fmt: skip


def _herkomst(bronnen: dict) -> None:
    from onderwijsbronnen.duo import herkomst as hk

    for bestand in hk.index():
        instelling, opleiding = HERKOMST_SELECTIE[bestand.bestemming]
        inhoud = hk.csv_inhoud(*hk.haal(bestand.url), bestand.url)
        regels = inhoud.splitlines(keepends=True)
        houden = [regels[0]] + [
            r for r in regels[1:] if r.split(b";")[1] in (instelling.encode(), b"XXXX") and r.split(b";")[6] == opleiding.encode()
        ]  # fmt: skip
        fragment = b"".join(houden)
        hk.lees_csv(fragment, bestand)  # leest het fragment niet, dan geen fixture
        naam = herkomst_bestand(bestand.naam)
        (MAP / naam).write_bytes(gzip.compress(fragment, mtime=0))
        bronnen[naam] = {"url": bestand.url, "jaar": bestand.jaar, "bestemming": bestand.bestemming,
                         "peildatum": bestand.peildatum, "publicatiedatum": bestand.publicatiedatum,
                         "voorlopig": bestand.voorlopig,
                         "filter": f"instellingscode {instelling} of XXXX, opleidingscode {opleiding}",
                         "rijen": len(houden) - 1}  # fmt: skip


def studentenprognoses_ho_fragment(inhoud: bytes) -> tuple[bytes, int]:
    """Een klein xlsx-bestand uit het bestand van DUO: de toelichting en van tabblad `i` de kop en de rijen van
    `STUDENTENPROGNOSES_HO_INSTELLINGEN`, met de celwaarden zoals DUO ze schrijft (tekst, ook de getallen)."""
    import openpyxl

    from onderwijsbronnen.duo import studentenprognoses_ho as sp

    bron = openpyxl.load_workbook(io.BytesIO(inhoud), read_only=True, data_only=True)
    uit = openpyxl.Workbook()
    toelichting = uit.active
    toelichting.title = sp.TOELICHTING
    for rij in bron[sp.TOELICHTING].iter_rows(values_only=True):
        toelichting.append(list(rij))
    blad = uit.create_sheet(sp.TABBLAD)
    bronblad = bron[sp.TABBLAD]
    bronblad.reset_dimensions()
    rijen = list(bronblad.iter_rows(values_only=True))
    bron.close()
    houden = [r for r in rijen[1:] if r[0] in STUDENTENPROGNOSES_HO_INSTELLINGEN]
    for rij in [rijen[0], *houden]:
        blad.append(list(rij))
    buffer = io.BytesIO()
    uit.save(buffer)
    return buffer.getvalue(), len(houden)


def _studentenprognoses_ho(bronnen: dict) -> None:
    from onderwijsbronnen.duo import studentenprognoses_ho as sp

    bestand = sp.index()
    fragment, rijen = studentenprognoses_ho_fragment(sp.xlsx(*sp.haal(bestand.url), bestand.url))
    sp.lees(fragment, bestand)  # leest het fragment niet, dan geen fixture
    (MAP / STUDENTENPROGNOSES_HO).write_bytes(fragment)
    bronnen[STUDENTENPROGNOSES_HO] = {"url": bestand.url, "pagina": sp.INDEX, "editie": bestand.editie,
                                      "peildatum": bestand.peildatum, "publicatiedatum": bestand.publicatiedatum,
                                      "filter": f"tabblad {sp.TABBLAD}, instellingscode in "
                                                f"{list(STUDENTENPROGNOSES_HO_INSTELLINGEN)}; plus de toelichting",
                                      "rijen": rijen}  # fmt: skip


def main() -> None:
    MAP.mkdir(parents=True, exist_ok=True)
    bronnen: dict = {}
    tekst: dict = {}
    _duo(bronnen, tekst)
    _mbo_indicatoren(bronnen)
    _inspectie(bronnen)
    _inspectie_vo(bronnen)
    _cbs(bronnen)
    _uwv(bronnen)
    _roa(bronnen)
    _mbo_locaties(bronnen)
    _herkomst(bronnen)
    _studentenprognoses_ho(bronnen)
    for info in bronnen.values():
        info["opgehaald"] = date.today().isoformat()
    BRONNEN.write_text(json.dumps(bronnen, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    TEKSTKOLOMMEN.write_text(json.dumps(tekst, indent=1, ensure_ascii=False) + "\n")
    for naam, info in sorted(bronnen.items()):
        print(f"{naam}: {(MAP / naam).stat().st_size} bytes, {info.get('rijen', '-')} rijen")


if __name__ == "__main__":
    main()
