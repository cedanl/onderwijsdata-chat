"""De Kwaliteitsafspraken mbo 2024-2027 van DUO: per tabblad een eigen parser, zonder netwerk.

Het proefbestand (`onderwijsbronnen.duo.kwaliteitsafspraken_proef`) heeft de koppen van de levering 2026 letterlijk en
een fragment van haar rijen: ROC Midden Nederland (25LH), onderdrukte cellen, een BRIN onder twee namen, landelijke
totalen en voetnoten. De verwachte waarden staan zo in het echte bestand
(https://duo.nl/open_onderwijsdata/images/kwaliteitsafspraken-mbo-2024-2027-2026.xlsx).
"""

import io
import re
import zipfile

import httpx
import pytest

import onderwijsbronnen
from onderwijsbronnen.duo import kwaliteitsafspraken as ka
from onderwijsbronnen.duo import kwaliteitsafspraken_proef as proef
from onderwijsbronnen.duo.kwaliteitsafspraken import KwaliteitsafsprakenAfwijkend, KwaliteitsafsprakenOnbereikbaar

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture(scope="module")
def data() -> ka.Kwaliteitsafspraken:
    return ka.lees(proef.bestand(), proef.LEVERING)


def _rij(data, indicator: str, code: str = "25LH", soort: str = "instelling", **indeling) -> ka.Rij:
    rijen = [
        r
        for r in data.tabellen[indicator].rijen
        if r.instellingscode == code and r.soort == soort and all(dict(r.indeling).get(k) == v for k, v in indeling.items())
    ]
    assert len(rijen) == 1, rijen
    return rijen[0]


def _gewijzigd(tabblad: str, rij: int, kolom: int, waarde) -> bytes:
    def wijzig(bladen):
        rijen = bladen[tabblad]
        rijen[rij] = list(rijen[rij]) + [None] * (kolom + 1 - len(rijen[rij]))
        rijen[rij][kolom] = waarde

    return proef.bestand(wijzig)


# --- per tabblad ---------------------------------------------------------------------------------------------------


def test_vsv_per_leerweg_en_niveau_als_percentage_met_voorlopig_laatste_jaar(data):
    tabel = data.tabellen["vsv"]
    assert tabel.perioden == ("2020/21", "2021/22", "2022/23", "2023/24", "2024/25")
    assert tabel.voorlopig == ("2024/25",)
    totaal = _rij(data, "vsv")
    assert dict(totaal.indeling) == {"leerweg": "totaal", "niveau": "totaal"}
    assert totaal.waarden["aandeel_procent"]["2024/25"] == 6.0  # 0.06 in het bestand
    assert totaal.waarden["vsv_ers"]["2024/25"] == 781 and totaal.waarden["populatie"]["2024/25"] == 13032
    bbl1 = _rij(data, "vsv", soort="detail", leerweg="BBL", niveau="1")
    assert bbl1.waarden["aandeel_procent"]["2021/22"] == 32.0
    assert _rij(data, "vsv", soort="deeltotaal", leerweg="BOL").waarden["aandeel_procent"]["2022/23"] == 5.0


def test_hbo_studiesucces_van_mbo_4_doorstromers(data):
    tabel = data.tabellen["hbo_studiesucces"]
    assert tabel.perioden[-1] == "2023/24" and tabel.voorlopig == ("2023/24",)
    totaal = _rij(data, "hbo_studiesucces")
    assert dict(totaal.indeling)["niveau"] == "4"
    assert totaal.waarden["aandeel_procent"] == {
        "2019/20": 86.0, "2020/21": 83.0, "2021/22": 76.0, "2022/23": 80.0, "2023/24": 80.0
    }  # fmt: skip
    assert totaal.waarden["doorstromers"]["2023/24"] == 640 and totaal.waarden["met_succes"]["2023/24"] == 520
    analisten = _rij(data, "hbo_studiesucces", soort="detail", opleidingscode="bc281")
    assert analisten.waarden["aandeel_procent"]["2020/21"] == 93.0


def test_werk_verwant_met_betrouwbaarheidsinterval_per_meetjaar(data):
    tabel = data.tabellen["werk_verwant"]
    assert tabel.perioden == ("2021", "2022", "2023", "2024") and tabel.voorlopig == ()
    totaal = _rij(data, "werk_verwant")
    assert totaal.waarden["aandeel_procent"]["2024"] == 62.9
    assert (totaal.waarden["ondergrens"]["2024"], totaal.waarden["bovengrens"]["2024"]) == (60.7, 65.0)
    zorg = _rij(data, "werk_verwant", soort="deeltotaal", domein="Zorg en welzijn")
    assert zorg.waarden["aandeel_procent"]["2021"] == 78.9


def test_een_brin_onder_twee_namen_blijft_twee_rijen(data):
    """Ter AA (25LJ) staat in tabel 7 tot 2023 als ROC Ter AA en in 2024 als Ter AA: geen samenvoeging."""
    rijen = [r for r in data.tabellen["werk_verwant"].rijen if r.instellingscode == "25LJ"]
    assert {r.instelling for r in rijen} == {"ROC Ter AA", "Ter AA"}
    assert data.instellingen()["25LJ"] == {"ROC Ter AA", "Ter AA"}


def test_arbeidsmarktrendement_per_leerweg_en_niveau(data):
    totaal = _rij(data, "arbeidsmarktrendement")
    assert totaal.waarden["aandeel_procent"]["2023/24"] == 75.0
    assert totaal.waarden["uitstromers"]["2023/24"] == 5210 and totaal.waarden["werknemers"]["2023/24"] == 3920
    entree = _rij(data, "arbeidsmarktrendement", soort="deeltotaal", leerweg="Bbl", niveau="Entreeopleiding")
    assert entree.waarden["aandeel_procent"]["2022/23"] == 42.0


def test_startersresultaat_als_percentage(data):
    totaal = _rij(data, "startersresultaat")
    assert totaal.waarden["aandeel_procent"]["2024/25"] == 81.5  # 0.815
    assert totaal.waarden["instromers"]["2024/25"] == 5613
    assert _rij(data, "startersresultaat", soort="deeltotaal", niveau="niveau 2").waarden["aandeel_procent"][
        "2022/23"
    ] == 79.5
    assert data.tabellen["startersresultaat"].voorlopig == ("2024/25",)


def test_practoraten_op_een_peilmaand_zonder_organisaties_die_geen_instelling_zijn(data):
    tabel = data.tabellen["practoraten"]
    assert tabel.perioden == ("februari 2026",)
    rmn = _rij(data, "practoraten")
    assert rmn.waarden["lopend"]["februari 2026"] == 2
    assert rmn.waarden["in_oprichting"]["februari 2026"] is ka.MARKERINGEN["leeg"]
    assert "Zadkine" in str(rmn.opmerking)
    assert {r.instellingscode for r in tabel.rijen} == {"00GT", "25LH", "30RM"}  # geen nvt


def test_landelijke_totalen_en_voetnoten_zijn_geen_instelling(data):
    codes = {r.instellingscode for t in data.tabellen.values() for r in t.rijen}
    assert all(re.fullmatch(r"\d\d[A-Z]{2}", c) for c in codes)


# --- onderdrukking ---------------------------------------------------------------------------------------------------


def test_een_onderdrukte_cel_blijft_een_markering_geen_nul_of_none(data):
    zone = _rij(data, "vsv", code="31JC", soort="deeltotaal", leerweg="examendeelnemer")
    assert zone.waarden["vsv_ers"]["2020/21"] is ka.MARKERINGEN["<5"]
    assert zone.waarden["aandeel_procent"]["2020/21"] is ka.MARKERINGEN["verborgen"]
    assert zone.waarden["vsv_ers"]["2023/24"] == 0  # "0 = is echt 0" volgens de legenda
    assert ka.MARKERINGEN["<5"].onderdrukt and ka.MARKERINGEN["verborgen"].onderdrukt
    av = _rij(data, "startersresultaat", soort="detail", opleidingscode="bc031", niveau="niveau 3")
    assert av.waarden["met_succes"]["2024/25"] is ka.MARKERINGEN["<5"]
    assert av.waarden["aandeel_procent"]["2024/25"] is ka.MARKERINGEN["verborgen"]


def test_punt_en_na_in_het_hbo_studiesucces(data):
    meubels = _rij(data, "hbo_studiesucces", soort="detail", opleidingscode="bc508")
    assert meubels.waarden["aandeel_procent"]["2019/20"] is ka.MARKERINGEN["."]
    assert meubels.waarden["aandeel_procent"]["2021/22"] is ka.MARKERINGEN["NA"]
    assert meubels.waarden["doorstromers"]["2019/20"] == 0


def test_een_percentage_op_0_in_tabel_8_is_onderdrukt(data):
    """CBS/OCW zet een percentage op 0 als het op minder dan 10 personen rust: geen getal 0."""
    hout = _rij(data, "arbeidsmarktrendement", soort="deeltotaal", subgroep="022 hout en meubel")
    assert hout.waarden["aandeel_procent"]["2023/24"] is ka.MARKERINGEN["op 0 gezet"]
    assert hout.waarden["werknemers"]["2023/24"] == 10  # het aantal blijft een getal


def test_een_lege_cel_is_een_markering_met_reden(data):
    dekvloeren = _rij(data, "werk_verwant", soort="detail", opleiding="Dekvloeren leggen")
    assert set(dekvloeren.waarden["aandeel_procent"].values()) == {ka.MARKERINGEN["leeg"]}
    assert all(m.reden for m in ka.MARKERINGEN.values())


# --- koppen die afwijken: een duidelijke fout ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tabblad", "rij", "kolom", "waarde", "melding"),
    [
        ("Tabel 5 vsv", 3, 17, "Aandeel vsv", r"Tabel 5 vsv: rij 4, kolom 18 is 'Aandeel vsv', verwacht"),
        ("Tabel 5 vsv", 6, 2, "leerwijze", r"Tabel 5 vsv: rij 7, kolom 3"),
        ("Tabel 6 studiesucces in het hbo", 3, 16, "succes", r"Tabel 6 studiesucces in het hbo: rij 4, kolom 17"),
        ("Tabel 6 studiesucces in het hbo", 5, 12, "2021-2022", r"rij 6, kolom 13 is geen periode"),
        ("Tabel 7 werk verwant opleiding", 5, 6, "min", r"Tabel 7 werk verwant opleiding: rij 6, kolom 7"),
        ("Tabel 7 werk verwant opleiding", 3, 11, 2021, r"geen nieuw meetjaar"),
        ("Tabel 8 arbeidsmarktrendement", 6, 6, "Leerwijze", r"Tabel 8 arbeidsmarktrendement: rij 7, kolom 7"),
        ("Tabel 9 startersresultaat", 3, 21, "Aandeel", r"Tabel 9 startersresultaat: rij 4, kolom 22"),
        ("Tabel 9 startersresultaat", 4, 19, "2025/'26", r"niet dezelfde periodes"),
        ("Tabel 11 practoraten", 1, 0, "Aantal practoraten, lopend en in oprichting per instelling", r"peilmaand"),
        ("Tabel 11 practoraten", 3, 2, "actief", r"Tabel 11 practoraten: rij 4, kolom 3"),
    ],
)
def test_een_onverwachte_kop_geeft_een_duidelijke_fout(tabblad, rij, kolom, waarde, melding):
    with pytest.raises(KwaliteitsafsprakenAfwijkend, match=melding):
        ka.lees(_gewijzigd(tabblad, rij, kolom, waarde), proef.LEVERING)


def test_een_onbekende_tekst_in_een_cijfercel_is_een_fout():
    rij = len(proef.KOPPEN["Tabel 5 vsv"])  # de eerste datarij
    with pytest.raises(KwaliteitsafsprakenAfwijkend, match="onbekende waarde 'x'"):
        ka.lees(_gewijzigd("Tabel 5 vsv", rij, 5, "x"), proef.LEVERING)


def test_een_markering_die_het_tabblad_niet_kent_is_een_fout():
    """`NA` hoort bij tabel 6, niet bij tabel 9: een nieuwe markering valt op in plaats van stil mee te gaan."""
    rij = len(proef.KOPPEN["Tabel 9 startersresultaat"])
    with pytest.raises(KwaliteitsafsprakenAfwijkend, match="onbekende waarde 'NA'"):
        ka.lees(_gewijzigd("Tabel 9 startersresultaat", rij, 9, "NA"), proef.LEVERING)


def test_een_fractie_boven_1_is_een_fout():
    rij = len(proef.KOPPEN["Tabel 5 vsv"])
    with pytest.raises(KwaliteitsafsprakenAfwijkend, match="fractie"):
        ka.lees(_gewijzigd("Tabel 5 vsv", rij, 17, "35"), proef.LEVERING)


def test_een_rij_met_cijfers_zonder_instellingscode_is_een_fout():
    rij = len(proef.KOPPEN["Tabel 6 studiesucces in het hbo"])
    with pytest.raises(KwaliteitsafsprakenAfwijkend, match="geen instellingscode"):
        ka.lees(_gewijzigd("Tabel 6 studiesucces in het hbo", rij, 0, "ROC X"), proef.LEVERING)


def test_een_tabblad_zonder_instellingen_is_geen_stille_lege_uitkomst():
    def leeg(bladen):
        bladen["Tabel 11 practoraten"] = bladen["Tabel 11 practoraten"][:4]

    with pytest.raises(KwaliteitsafsprakenAfwijkend, match="geen enkele rij"):
        ka.lees(proef.bestand(leeg), proef.LEVERING)


def test_een_ontbrekend_tabblad_is_een_fout_een_nieuw_tabblad_wordt_gemeld():
    def zonder(bladen):
        del bladen["Tabel 6 studiesucces in het hbo"]

    with pytest.raises(KwaliteitsafsprakenAfwijkend, match="Tabel 6 studiesucces in het hbo"):
        ka.lees(proef.bestand(zonder), proef.LEVERING)

    def extra(bladen):
        bladen["Tabel 12 nieuw"] = [["Tabel 12."]]

    assert ka.lees(proef.bestand(extra), proef.LEVERING).onbekende_tabbladen == ("Tabel 12 nieuw",)


def test_een_te_kleine_bladdimensie_laat_geen_kolom_vallen():
    """openpyxl read-only vertrouwt de opgegeven dimensie; `reset_dimensions` leest toch alle kolommen."""
    uit = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(proef.bestand())) as bron, zipfile.ZipFile(uit, "w") as doel:
        for item in bron.infolist():
            inhoud = bron.read(item.filename)
            if item.filename.startswith("xl/worksheets/sheet"):
                inhoud = re.sub(rb'<dimension ref="[^"]+"', b'<dimension ref="A1:D4"', inhoud)
            doel.writestr(item, inhoud)
    gelezen = ka.lees(uit.getvalue(), proef.LEVERING)
    assert _rij(gelezen, "vsv").waarden["aandeel_procent"]["2024/25"] == 6.0


# --- JOB-monitor ---------------------------------------------------------------------------------------------------


def test_de_job_monitor_wordt_niet_gelezen(data):
    assert not any("JOB" in tabblad for tabblad in ka.TABBLADEN)
    assert {"Tabel 10 JOB-monitor", "Tabel 10a JOB-monitor"} <= set(ka.NIET_GELEZEN)
    assert "hergebruik" in ka.NIET_GELEZEN["Tabel 10 JOB-monitor"]
    assert set(data.van("25LH")) == set(ka.INDICATOR)  # de JOB-rij van 25LH staat in het proefbestand, niet hier
    assert data.onbekende_tabbladen == ()


# --- definities en metadata ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("indicator", ka.INDICATOREN, ids=lambda i: i.sleutel)
def test_elke_indicator_heeft_een_definitie_met_teller_noemer_cohort_en_peiljaar(indicator):
    for veld in ("naam", "tabblad", "herkomst", "definitie", "teller", "noemer", "cohort", "peiljaar"):
        assert str(getattr(indicator, veld)).strip(), veld
    assert indicator.hoofdmaat in indicator.maten


def test_de_vsv_draagt_de_kanttekening_over_de_definitie_van_cbs():
    vsv = ka.INDICATOR["vsv"]
    assert vsv.kanttekening == ka.KANTTEKENING_VSV
    assert "85368NED" in vsv.kanttekening and "71291ned-71294ned" in vsv.kanttekening
    assert "wijkt af" in vsv.kanttekening
    assert "<5" in ka.ONDERDRUKKINGSREGEL and "op 0" in ka.ONDERDRUKKINGSREGEL


def test_de_catalogus_kent_de_kwaliteitsafspraken_als_duo_record_buiten_ckan():
    rec = next(r for r in onderwijsbronnen.catalog(source="duo") if r.get("_ckan_id") == "kwaliteitsafspraken")
    assert rec["_buiten_ckan"] is True and rec["onderwijstype"] == ["MBO"]
    assert rec["_sleutels"] == [{"kolom": "instellingscode", "sleutel": "brin"}]
    assert "1 oktober 2025" in rec["_teldefinitie"]["peildatum"] and "4 juni 2026" in rec["_teldefinitie"]["peildatum"]
    assert any("85368NED" in r for r in rec["niet_geschikt_voor"])
    assert rec["documentatie"]["url"].startswith("https://duo.nl/open_onderwijsdata/")


# --- de pagina's en het bestand ------------------------------------------------------------------------------------

_INDEX = (
    '{"items":[{"link":"/open_onderwijsdata/middelbaar-beroepsonderwijs/kwaliteitsafspraken/'
    'kwaliteitsafspraken-2024-2027-l2026.jsp"},{"link":"/open_onderwijsdata/middelbaar-beroepsonderwijs/'
    'kwaliteitsafspraken/kwaliteitsafspraken-2024-2027-l2025.jsp"}]}'
)
_LEVERINGSPAGINA = (
    '<tbody><tr><td scope="row"><span class="file__title break-all"><a href="/open_onderwijsdata/images/'
    'kwaliteitsafspraken-mbo-2024-2027-2026.xlsx" target="new" class="">2024-2027 levering 2026</a></span> (xlsx '
    "5325kb)</td>\n<td >1 oktober 2025</td>\n<td >4 juni 2026</td></tr></tbody>"
)


def _haler(soort=_XLSX, inhoud=None):
    def haal(url):
        if url == ka.INDEX:
            return _INDEX.encode(), "text/html;charset=UTF-8"
        if url == proef.PAGINA:
            return _LEVERINGSPAGINA.encode(), "text/html;charset=UTF-8"
        assert url == proef.URL, url
        return (inhoud if inhoud is not None else proef.bestand()), soort

    return haal


def test_de_nieuwste_levering_met_peil_en_publicatiedatum():
    assert ka.lees_index(_INDEX) == (2026, proef.PAGINA)
    levering = ka.lees_leveringspagina(_LEVERINGSPAGINA, 2026, proef.PAGINA)
    assert levering == proef.LEVERING
    assert levering.bestand == ka.BEKEND_BESTAND
    assert (ka.datum(levering.peildatum), ka.datum(levering.publicatiedatum)) == ("01-10-2025", "04-06-2026")


def test_laad_leest_index_leveringspagina_en_bestand():
    gelezen = ka.laad(_haler())
    assert gelezen.levering == proef.LEVERING
    assert _rij(gelezen, "hbo_studiesucces").waarden["aandeel_procent"]["2023/24"] == 80.0


def test_een_andere_bestandsnaam_op_de_leveringspagina_is_een_fout():
    pagina = _LEVERINGSPAGINA.replace("2024-2027-2026.xlsx", "2024-2027-2025.xlsx")
    with pytest.raises(KwaliteitsafsprakenAfwijkend, match="onverwachte bestanden"):
        ka.lees_leveringspagina(pagina, 2026, proef.PAGINA)


def test_zonder_levering_op_de_indexpagina_onbereikbaar():
    with pytest.raises(KwaliteitsafsprakenOnbereikbaar, match="geen levering"):
        ka.lees_index("<html></html>")


@pytest.mark.parametrize(("inhoud", "soort"), [(b"<html>404</html>", "text/html"), (b"PK..", "text/html")])
def test_een_soft_404_is_geen_bestand(inhoud, soort):
    with pytest.raises(KwaliteitsafsprakenOnbereikbaar, match="soft 404"):
        ka.laad(_haler(soort=soort, inhoud=inhoud))


def test_een_http_fout_wordt_onbereikbaar():
    def kapot(url):
        raise httpx.ConnectTimeout("te laat")

    with pytest.raises(KwaliteitsafsprakenOnbereikbaar, match="ConnectTimeout"):
        ka.laad(kapot)
