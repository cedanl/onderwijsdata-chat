"""
Tests voor CBS-02: sectorclassificatie en discovery-diff (offline, met fixtures).
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "catalogus", "cbs"))

import pytest
from sector import classificeer_sector, is_toegelaten
import discovery_diff as dd

# Triage van 19-11-2026 op #1056: 9 toevoegen, 12 besluit nodig, 47 niet toevoegen.
TOEGEVOEGD_1056 = {"70943ned", "70961ned", "71037ned", "71055ned", "83539NED", "83540NED",
                   "71892ned", "71893ned", "71894ned"}
BESLUIT_NODIG_1056 = {"70784ned", "70790ned", "80450ned", "80451ned", "80452ned", "80459ned", "80460ned",
                      "80461ned", "71291ned", "71292ned", "71293ned", "71294ned"}
AFGEWEZEN_1056 = {
    # actief
    "83861NED", "85163NED", "85539NED", "85900NED", "86092NED", "86296NED",
    # ho, vervangen door een catalogustabel
    "83538NED", "83811NED", "83812NED", "83813NED", "83814NED", "83090NED", "83091NED",
    # vsv
    "71303ned", "71304ned", "71305ned", "71306ned", "71307ned", "71308ned",
    "71295ned", "71296ned", "71297ned", "71298ned", "71299ned",
    "84781NED", "84782NED", "84555NED", "83729NED", "80604ned", "80605ned",
    # leven lang leren, bedrijfsopleidingen en cursussen
    "03736ned", "37931NED", "37945gld", "71254ned", "71514ned", "70676ned", "70987ned", "70988ned",
    "84277NED", "84279NED", "80463ned", "82107NED", "82108NED", "82116NED", "83143NED", "83144NED",
    # Caribisch Nederland
    "81869NED",
}
# Besluit van 12-12-2026 op de 12 tabellen met "besluit nodig" (#1474): de vier vsv-tabellen erbij, voor historische
# trends in het mbo; de acht over arbeidsmarktpositie, werk, loon en bijbanen na het ho bewust afgewezen.
TOEGEVOEGD_1474 = {"71291ned", "71292ned", "71293ned", "71294ned"}
AFGEWEZEN_1474 = {"70784ned", "70790ned", "80450ned", "80451ned", "80452ned", "80459ned", "80460ned", "80461ned"}
# CBS DataDerden, catalogus AZW (#1675): de stopgezette reeks naar studierichting, elk met een lopende opvolger.
AFGEWEZEN_AZW = {f"{i}NED" for i in range(24026, 24041)}


class TestClassificatie:
    @pytest.mark.parametrize("titel, klasse", [
        ("Mbo; studenten, niveau en leerweg", "mbo"),
        ("Hbo; ingeschrevenen per opleiding", "hbo"),
        ("Wetenschappelijk onderwijs; gediplomeerden", "wo"),
        ("Primair onderwijs; leerlingen per gemeente", "buiten_scope"),
        ("Vo; examenkandidaten, examenresultaten", "buiten_scope"),
    ])
    def test_zuivere_sectoren(self, titel, klasse):
        assert classificeer_sector(titel)["classificatie"] == klasse

    def test_ho_zonder_sectordimensie_is_onbekend(self):
        r = classificeer_sector("Hoger onderwijs; ingeschrevenen", dimensies=["Geslacht", "Perioden"])
        assert r["classificatie"] == "onbekend" and "geen aparte hbo/wo" in r["motivatie"]

    def test_ho_met_sectordimensie(self):
        r = classificeer_sector("Hoger onderwijs; ingeschrevenen", dimensies=["Onderwijssoort", "Perioden"])
        assert r["classificatie"] == "ho" and is_toegelaten(r["classificatie"])

    def test_gemengd_onscheidbaar_wordt_niet_toegelaten(self):
        r = classificeer_sector("Vo en mbo; leerlingen", dimensies=["Geslacht"])
        assert r["classificatie"] == "gemengd_onscheidbaar" and not is_toegelaten(r["classificatie"])

    def test_gemengd_met_uitsplitsing_moet_nog_geverifieerd(self):
        r = classificeer_sector("Vo en mbo; leerlingen", dimensies=["Onderwijssoort"])
        assert r["classificatie"] == "gemengd_met_uitsplitsing" and "te verifiëren" in r["motivatie"]

    def test_arbeidsmarkt_only_is_buiten_scope(self):
        r = classificeer_sector("Werkzame beroepsbevolking; regio", thema="Arbeidsmarkt")
        assert r["classificatie"] == "buiten_scope" and r["arbeidsmarkt_only"] is True

    def test_geen_sector_is_onbekend_niet_toegelaten(self):
        r = classificeer_sector("Kerkelijke gezindte per corop")
        assert r["classificatie"] == "onbekend" and not is_toegelaten("onbekend")

    def test_beslissing_is_gemotiveerd(self):
        assert classificeer_sector("Mbo; studenten")["motivatie"]


def _rec(cbs_id, bron, onderwijstype=("MBO",), archief=False, thema="Mbo studenten"):
    return {"_cbs_id": cbs_id, "bron": bron, "_thema": thema, "onderwijstype": list(onderwijstype),
            "_archief": archief, "_dimensies": []}


SWEEP = {"11111NED": 912, "22222NED": 912, "33333NED": 912, "44444NED": 480, "BEST1NED": 912}
THEMA = {912: "Mbo studenten", 480: "Onderwijs en arbeidsmarkt"}
DETAILS = {
    "11111NED": {"titel": "Mbo; nieuwe tabel studenten", "frequentie": "Jaarlijks", "periode": "2024", "modified": "2026-01-01", "dimensies": []},
    "22222NED": {"titel": "Primair onderwijs; leerlingen", "frequentie": "Jaarlijks", "periode": "2024", "modified": "2026-01-01", "dimensies": []},
    "33333NED": {"titel": "Hoger onderwijs; oude reeks", "frequentie": "Stopgezet", "periode": "1990-2000", "modified": "2005-01-01", "dimensies": ["Onderwijssoort"]},
    "44444NED": {"titel": "Werkzame beroepsbevolking", "frequentie": "Jaarlijks", "periode": "2024", "modified": "2026-01-01", "dimensies": []},
}


@pytest.fixture
def rapport():
    return dd.bouw_rapport([_rec("BEST1NED", "Mbo; bestaand"), _rec("OUD1NED", "Mbo; oud", archief=True)], SWEEP, THEMA, DETAILS)


class TestDiff:
    def test_nieuwe_relevante_tabel_geeft_reviewmelding(self, rapport):
        ids = {n["dataset_id"] for n in rapport["nieuw_voor_review"]}
        assert "cbs:11111NED" in ids
        assert all(n["advies"] == "review" for n in rapport["nieuw_voor_review"])

    def test_buiten_scope_en_arbeidsmarkt_niet_automatisch_toegevoegd(self, rapport):
        uit = {u["dataset_id"]: u for u in rapport["uitgesloten"]}
        assert uit["cbs:22222NED"]["advies"] == "niet_toevoegen"
        assert uit["cbs:44444NED"]["arbeidsmarkt_only"] is True
        assert rapport["samenvatting"]["uitgesloten_arbeidsmarkt_only"] == 1

    def test_historisch_onderscheiden_van_actief(self, rapport):
        s = rapport["samenvatting"]
        assert s["nieuw_voor_review_historisch"] == 1 and s["nieuw_voor_review_actief"] == 1
        assert set(s["bestaand_per_classificatie"]["mbo"]) == {"actief", "historisch"}

    def test_bestaande_items_verdwijnen_niet_stilzwijgend(self, rapport):
        assert "cbs:OUD1NED" in rapport["bestaand_niet_gevonden"]
        assert {b["dataset_id"] for b in rapport["bestaand"]} == {"cbs:BEST1NED", "cbs:OUD1NED"}

    def test_id_vergelijking_hoofdletterongevoelig(self):
        r = dd.bouw_rapport([_rec("11111ned", "Mbo; x")], {"11111NED": 912}, THEMA, {})
        assert r["samenvatting"]["nieuw_voor_review"] == 0 and r["samenvatting"]["al_in_catalogus"] == 1

    def test_ontbrekende_details_geven_review_geen_inname(self):
        r = dd.bouw_rapport([], {"99999NED": 912}, THEMA, {})
        assert r["nieuw_voor_review"][0]["classificatie"] == "onbekend"

    def test_geen_hardcoded_totaal_alleen_afgeleide_aantallen(self, rapport):
        s = rapport["samenvatting"]
        assert s["gevonden_in_sweep"] == s["al_in_catalogus"] + s["nieuw_voor_review"] + s["uitgesloten"]

    def test_rapport_is_json_serialiseerbaar(self, rapport):
        import json
        assert json.loads(json.dumps(rapport)) == rapport

    def test_beoordeelde_tabel_is_uitgesloten_met_reden(self, monkeypatch):
        """Een al afgewezen tabel komt niet elke week terug als nieuw (#1059), ook niet met andere hoofdletters."""
        monkeypatch.setattr(dd, "BEOORDEELDE_TABEL_IDS", {"11111ned": "geen onderwijsdata (#1056)"})
        r = dd.bouw_rapport([], {"11111NED": 912}, THEMA, DETAILS)
        assert r["nieuw_voor_review"] == []
        assert r["samenvatting"]["nieuw_voor_review_actief"] == 0
        (uit,) = r["uitgesloten"]
        assert uit["dataset_id"] == "cbs:11111NED" and uit["advies"] == "niet_toevoegen"
        assert "geen onderwijsdata (#1056)" in uit["motivatie"]
        assert uit["titel"] == DETAILS["11111NED"]["titel"]

    def test_beoordeelde_tabel_zonder_details_blijft_uitgesloten(self, monkeypatch):
        monkeypatch.setattr(dd, "BEOORDEELDE_TABEL_IDS", {"99999NED": "afgewezen"})
        r = dd.bouw_rapport([], {"99999NED": 912}, THEMA, {})
        assert r["nieuw_voor_review"] == [] and r["uitgesloten"][0]["advies"] == "niet_toevoegen"
        assert r["mislukte_details"] == ["cbs:99999NED"], "een mislukte ophaling blijft zichtbaar"

    def test_de_catalogus_wint_van_de_lijst(self, monkeypatch):
        monkeypatch.setattr(dd, "BEOORDEELDE_TABEL_IDS", {"11111NED": "afgewezen"})
        r = dd.bouw_rapport([_rec("11111NED", "Mbo; x")], {"11111NED": 912}, THEMA, DETAILS)
        s = r["samenvatting"]
        assert s["al_in_catalogus"] == 1 and s["uitgesloten"] == 0 and s["nieuw_voor_review"] == 0

    def test_de_zes_actieve_tabellen_van_1056_staan_in_de_lijst(self):
        ids = {k.upper() for k in dd.BEOORDEELDE_TABEL_IDS}
        assert {"83861NED", "85163NED", "85539NED", "85900NED", "86092NED", "86296NED"} <= ids
        assert all(dd.BEOORDEELDE_TABEL_IDS.values()), "elke afwijzing heeft een reden"

    def test_de_47_afgewezen_tabellen_van_de_triage_staan_in_de_lijst(self):
        """De triage van 19-11 (#1056) wees 47 tabellen af: de zes actieve en 41 historische, elk met een reden."""
        ids = {k.upper() for k in dd.BEOORDEELDE_TABEL_IDS}
        assert {t.upper() for t in AFGEWEZEN_1056} <= ids
        assert len(AFGEWEZEN_1056) == 47 and len(ids) == 47 + len(AFGEWEZEN_1474) + len(AFGEWEZEN_AZW)
        assert all(reden.strip() for reden in dd.BEOORDEELDE_TABEL_IDS.values())

    def test_de_acht_afgewezen_tabellen_van_het_besluit_staan_in_de_lijst_met_reden(self):
        """Het besluit van 12-12 (#1474) wees acht tabellen af; cbs:discovery meldt ze dan niet elke week opnieuw."""
        per_id = {k.upper(): reden for k, reden in dd.BEOORDEELDE_TABEL_IDS.items()}
        assert len(AFGEWEZEN_1474) == 8 and {t.upper() for t in AFGEWEZEN_1474} <= set(per_id)
        for tabel in AFGEWEZEN_1474:
            reden = per_id[tabel.upper()]
            assert reden.strip(), tabel
            assert any(w in reden for w in ("arbeidsmarkt", "bijba")), f"{tabel}: {reden}"
            assert "te oud" in reden and "buiten de gewenste scope" in reden, f"{tabel}: {reden}"

    def test_besluit_nodig_is_nu_beslist(self):
        """De 12 tabellen die op een besluit wachtten: acht afgewezen, vier toegevoegd (#1474)."""
        assert BESLUIT_NODIG_1056 == AFGEWEZEN_1474 | TOEGEVOEGD_1474

    def test_toegevoegd_staat_niet_in_de_lijst(self):
        """De 9 toegevoegde van #1056 en de 4 vsv-tabellen van #1474 staan in de catalogus, niet in de lijst."""
        ids = {k.upper() for k in dd.BEOORDEELDE_TABEL_IDS}
        assert not ids & {t.upper() for t in TOEGEVOEGD_1056 | TOEGEVOEGD_1474}

    def test_afgewezen_staat_niet_en_toegevoegd_wel_in_de_catalogus(self):
        from onderwijsbronnen import cbs
        catalogus = {r["_cbs_id"].upper() for r in cbs.catalog()}
        assert not catalogus & {t.upper() for t in AFGEWEZEN_1474}
        assert {t.upper() for t in TOEGEVOEGD_1056 | TOEGEVOEGD_1474} <= catalogus

    def test_een_afgewezen_tabel_van_het_besluit_wordt_niet_als_nieuw_gemeld(self):
        r = dd.bouw_rapport([], {"80450ned": 912}, THEMA, {})
        assert r["nieuw_voor_review"] == [] and r["uitgesloten"][0]["advies"] == "niet_toevoegen"

    def test_afwijking_van_curatie_gemeld(self):
        rec = _rec("A1NED", "Primair onderwijs; leerlingen", onderwijstype=("MBO",), thema="")
        r = dd.bouw_rapport([rec], {}, {}, {})
        assert r["bestaand"][0]["afwijkend_van_curatie"] is True
        assert r["samenvatting"]["bestaand_afwijkend_van_curatie"] == 1


@pytest.fixture(scope="module")
def regressie():
    import json
    from pathlib import Path
    pad = Path(__file__).parent / "fixtures" / "discovery" / "regressie_kandidaten.json"
    return json.loads(pad.read_text(encoding="utf-8"))


class TestThemaselectie:
    """Review F7: de sweep volgt de themahiërarchie, geen vaste ID-lijst."""

    def test_caribisch_onderwijsthema_wordt_gesweept(self, regressie):
        gekozen = dd.selecteer_themas(regressie["themas"])
        assert 118 in gekozen and 362 in gekozen and 482 in gekozen

    def test_niet_onderwijsthema_en_miscategorisatie_niet(self, regressie):
        gekozen = dd.selecteer_themas(regressie["themas"])
        assert not {109, 351, 352, 353, 455} & set(gekozen)

    def test_bekende_kandidaten_komen_ter_review(self, regressie):
        sweep = {k["dataset_id"]: k["thema_id"] for k in regressie["kandidaten"]}
        details = {k["dataset_id"]: k["details"] for k in regressie["kandidaten"]}
        namen = {t["ID"]: t["Title"] for t in regressie["themas"]}
        r = dd.bouw_rapport([], sweep, namen, details, sorted(dd.selecteer_themas(regressie["themas"])))
        per_id = {n["dataset_id"]: n for n in r["nieuw_voor_review"]}
        for k in regressie["kandidaten"]:
            item = per_id[f"cbs:{k['dataset_id']}"]
            assert item["classificatie"] == k["verwachte_classificatie"] and item["advies"] == "review"

    def test_rapport_meldt_aangevraagde_themas_en_mislukte_details(self):
        r = dd.bouw_rapport([], {"11111NED": 912, "99999NED": 912}, THEMA, {"11111NED": DETAILS["11111NED"]}, [912, 480])
        assert r["thema_ids_aangevraagd"] == [480, 912]
        assert r["mislukte_details"] == ["cbs:99999NED"]


class TestDataDerden:
    """CBS DataDerden (#1675): de sweep leest ook catalogus AZW, zonder themasweep."""

    TABELLEN = [
        {"Identifier": "24142NED", "Title": "Mbo; studieuitval, leerweg, opleiding, regio", "Catalog": "AZW"},
        {"Identifier": "24999NED", "Title": "Hbo; nieuwe AZW-tabel, opleiding", "Catalog": "AZW"},
        {"Identifier": "24026NED", "Title": "Mbo; instroom, leerweg, studierichting, regio 2010/'11-2019/'20",
         "Catalog": "AZW"},
        {"Identifier": "24062NED", "Title": "Werknemers met een baan in de zorg en welzijn", "Catalog": "AZW"},
    ]

    @pytest.fixture
    def cbs_api(self, monkeypatch):
        """De twee catalogi zonder netwerk: StatLine zonder onderwijstabellen, DataDerden met TABELLEN."""
        gevraagd: list[tuple[str, dict]] = []

        def nep_get(url, **params):
            gevraagd.append((url, params))
            if url == f"{dd.CATALOG}/Themes":
                return [{"ID": 912, "Title": "Mbo studenten", "ParentID": None}]
            if url == f"{dd.CATALOG}/Tables_Themes":
                return []
            if url == f"{dd.DATADERDEN.catalogus}/Tables":
                assert params["$filter"] == "Catalog eq 'AZW'"
                return self.TABELLEN
            tabel, endpoint = url.removeprefix(f"{dd.DATADERDEN.api}/").split("/")
            titel = next(t["Title"] for t in self.TABELLEN if t["Identifier"] == tabel)
            if endpoint == "TableInfos":
                return [{"Title": titel, "Frequency": "Perjaar", "Period": "2010/'11 - 2024/'25",
                         "Modified": "2026-08-18T06:30:00"}]
            return [{"Type": "Dimension", "Title": "Opleidingsvorm"}, {"Type": "TimeDimension", "Title": "Perioden"}]

        monkeypatch.setattr(dd, "_get", nep_get)
        return gevraagd

    def test_fetch_dataderden_neemt_alleen_tabellen_met_een_onderwijstitel(self, cbs_api):
        ids, namen = dd.fetch_dataderden()
        assert ids == {"24142NED": dd.DATADERDEN_THEMA, "24999NED": dd.DATADERDEN_THEMA,
                       "24026NED": dd.DATADERDEN_THEMA}
        assert namen == {dd.DATADERDEN_THEMA: "CBS DataDerden, catalogus AZW"}
        assert cbs_api[0][0] == "https://dataderden.cbs.nl/ODataCatalog/Tables"

    def test_een_nieuwe_dataderden_tabel_komt_in_het_rapport_en_een_beoordeelde_niet(self, cbs_api, tmp_path,
                                                                                         monkeypatch):
        uit = tmp_path / "rapport.json"
        monkeypatch.setattr(sys, "argv", ["discovery_diff.py", "--output", str(uit)])
        dd.main()

        import json
        rapport = json.loads(uit.read_text(encoding="utf-8"))
        nieuw = {n["dataset_id"]: n for n in rapport["nieuw_voor_review"]}
        assert set(nieuw) == {"cbs:24999NED"}
        assert nieuw["cbs:24999NED"]["thema"] == "CBS DataDerden, catalogus AZW"
        assert nieuw["cbs:24999NED"]["classificatie"] == "hbo" and nieuw["cbs:24999NED"]["advies"] == "review"
        uitgesloten = {u["dataset_id"]: u for u in rapport["uitgesloten"]}
        assert uitgesloten["cbs:24026NED"]["advies"] == "niet_toevoegen"
        assert "24102NED" in uitgesloten["cbs:24026NED"]["motivatie"]
        # 24142NED staat al in de catalogus; de details komen van de DataDerden-API, niet van StatLine.
        assert rapport["samenvatting"]["al_in_catalogus"] == 1
        assert "cbs:24142NED" not in rapport["bestaand_niet_gevonden"]
        detailurls = {url for url, _ in cbs_api if url.endswith(("TableInfos", "DataProperties"))}
        assert detailurls == {f"https://dataderden.cbs.nl/ODataApi/OData/{t}/{e}"
                              for t in ("24999NED", "24026NED") for e in ("TableInfos", "DataProperties")}

    def test_de_stopgezette_azw_reeks_staat_in_de_lijst_met_haar_opvolger(self):
        from onderwijsbronnen import cbs
        catalogus = {r["_cbs_id"] for r in cbs.catalog()}
        per_id = {k.upper(): reden for k, reden in dd.BEOORDEELDE_TABEL_IDS.items()}
        for tabel in AFGEWEZEN_AZW:
            reden = per_id[tabel.upper()]
            opvolger = f"{int(tabel[:5]) + 76}NED"
            assert opvolger in reden and opvolger in catalogus, (tabel, reden)
            assert tabel not in catalogus

    def test_geen_azw_tabel_uit_de_catalogus_staat_in_de_lijst(self):
        from onderwijsbronnen.cbs import dataderden
        assert not {t.upper() for t in dataderden.AZW_TABELLEN} & {k.upper() for k in dd.BEOORDEELDE_TABEL_IDS}
