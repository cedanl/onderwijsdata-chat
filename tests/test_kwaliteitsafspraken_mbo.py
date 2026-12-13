"""get_kwaliteitsafspraken_mbo: de indicatoren van de kwaliteitsafspraken mbo 2024-2027 van één mbo-instelling.

Zonder netwerk: het proefbestand van het pakket (`onderwijsbronnen.duo.kwaliteitsafspraken_proef`, de koppen en een
fragment van de levering 2026) gaat gelezen de tool in. ROC Midden Nederland (25LH) heeft daar in de echte levering:
succes na het eerste hbo-jaar 80% voor mbo-diplomajaar 2023/'24 (voorlopig), vsv 6% in 2024/'25 (voorlopig), en op
niveau 4 een verborgen vsv-cel in 2024/'25.
"""

import json
from pathlib import Path

import pytest
from onderwijsbronnen.duo import kwaliteitsafspraken as ka
from onderwijsbronnen.duo import kwaliteitsafspraken_proef as proef

import tools
from agent.bronvermelding import bronlinks_van, bronnen_van
from agent.meetwaarden import meetwaarden
from core import brongebruik
from scripts import bronping
from tools import beschikbaarheid, catalog, fouten
from tools import kwaliteitsafspraken as tool
from tools.schemas import TOOL_GET_KWALITEITSAFSPRAKEN_MBO, TOOL_SCHEMAS

ROOT = Path(__file__).resolve().parent.parent
_DATA = ka.lees(proef.bestand(), proef.LEVERING)
_PROFIELEN = {
    "roc midden nederland": {"naam": "ROC Midden Nederland", "sector": "mbo", "instellingscode": "25LH",
                             "instellingscodes": ["25LH"]},
    "zone.college": {"naam": "Zone.college", "sector": "mbo", "instellingscode": "31JC"},
    "ter aa": {"naam": "Ter AA", "sector": "mbo", "instellingscode": "25LJ"},
    "los mbo": {"naam": "Los MBO", "sector": "mbo", "instellingscode": "99ZZ"},
    "hogeschool utrecht": {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"},
}  # fmt: skip


@pytest.fixture(autouse=True)
def bron(monkeypatch):
    monkeypatch.setattr(tool.instellingen, "instellingsprofiel", lambda naam: _PROFIELEN.get(naam.strip().lower()))
    monkeypatch.setattr(tool, "_bron", lambda: _DATA)
    monkeypatch.setattr(beschikbaarheid, "LICENTIE_BEVESTIGD", True)


def _uit(instelling="ROC Midden Nederland", **kwargs) -> dict:
    return json.loads(tool.get_kwaliteitsafspraken_mbo(instelling, **kwargs))


def _rij(blok: dict, soort: str = "instelling", **indeling) -> dict:
    rijen = [
        r for r in blok["rijen"] if r["soort"] == soort and all(r["indeling"].get(k) == v for k, v in indeling.items())
    ]
    assert len(rijen) == 1, rijen
    return rijen[0]


# --- de vraag uit de issue -----------------------------------------------------------------------------------------


def test_succes_in_het_eerste_hbo_jaar_van_mbo_4_gediplomeerden():
    """ "Succes in het eerste hbo-jaar van mbo-4-gediplomeerden van ROC Midden Nederland": de indicator op niveau 4,
    met definitie, bron, peildatum en het voorlopige laatste cohort."""
    uit = _uit(indicator="hbo_studiesucces")
    blok = uit["indicatoren"]["hbo_studiesucces"]
    totaal = _rij(blok)
    assert totaal["indeling"]["niveau"] == "4"
    assert totaal["aandeel_procent"]["2023/24"] == 80.0 and totaal["met_succes"]["2023/24"] == 520
    assert totaal["verschil_procentpunt"] == {"van": "2022/23", "naar": "2023/24", "waarde": 0.0}
    assert blok["voorlopig"] == ["2023/24"]
    assert "mbo-4-gediplomeerden" in blok["noemer"] and "eerste hbo-jaar" in blok["definitie"]
    assert uit["bron"]["naam"] == "DUO, Kwaliteitsafspraken mbo 2024-2027"
    assert (uit["bron"]["peildatum"], uit["bron"]["peildatum_dd_mm_jjjj"]) == ("1 oktober 2025", "01-10-2025")
    assert uit["bron"]["leveringsdatum"] == "04-06-2026" and uit["bron"]["licentie"] == beschikbaarheid.DUO_LICENTIE
    # Een detailrij met onderdrukte cellen: de markering staat erbij, met haar reden.
    meubels = _rij(blok, "detail", opleidingscode="bc508")
    assert meubels["aandeel_procent"]["2019/20"] == "." and meubels["aandeel_procent"]["2023/24"] == "NA"
    assert "verschil_procentpunt" not in meubels
    assert set(uit["markeringen"]) == {".", "NA"} and "onderdrukt" in uit["markeringen"]["."]


def test_de_bronregel_noemt_bron_levering_en_peildatum():
    uit, _ = tools.dispatch(TOOL_GET_KWALITEITSAFSPRAKEN_MBO, {"instelling": "ROC Midden Nederland"})
    stap = (TOOL_GET_KWALITEITSAFSPRAKEN_MBO, uit)
    regel = "DUO · Kwaliteitsafspraken mbo 2024-2027, editie levering 2026, peildatum 1 oktober 2025, versie van 4 juni 2026"
    assert bronnen_van([stap]) == [regel]
    assert bronlinks_van([stap]) == {regel: proef.URL}
    assert TOOL_GET_KWALITEITSAFSPRAKEN_MBO in tools.LABELS


def test_zonder_indicator_per_indicator_alleen_de_totaalrij():
    uit = _uit()
    assert list(uit["indicatoren"]) == [i.sleutel for i in ka.INDICATOREN]
    assert all([r["soort"] for r in b["rijen"]] == ["instelling"] for b in uit["indicatoren"].values())
    assert "vraag met `indicator`" in uit["noot"]
    assert uit["indicatoren"]["practoraten"]["rijen"][0]["lopend"] == {"februari 2026": 2}
    assert uit["indicatoren"]["startersresultaat"]["rijen"][0]["aandeel_procent"]["2024/25"] == 81.5


# --- onderdrukking (AC 3) ------------------------------------------------------------------------------------------


def test_een_onderdrukte_cel_blijft_onderdrukt_en_de_afgeleide_waarde_ontbreekt():
    uit = _uit(indicator="vsv")
    blok = uit["indicatoren"]["vsv"]
    niveau4 = _rij(blok, "deeltotaal", leerweg="totaal", niveau="4")
    assert niveau4["aandeel_procent"]["2024/25"] == "verborgen" and niveau4["vsv_ers"]["2024/25"] == "verborgen"
    assert "verschil_procentpunt" not in niveau4  # 2024/25 is onderdrukt: geen verschil met 2023/24
    assert _rij(blok, "deeltotaal", leerweg="BOL")["verschil_procentpunt"]["waarde"] == 1.0
    assert uit["markeringen"] == {"verborgen": ka.MARKERINGEN["verborgen"].reden}
    assert "cellen onderdrukt" in uit["noot"]
    assert "0" not in str(niveau4["aandeel_procent"]["2024/25"])


def test_een_percentage_dat_cbs_op_0_zette_is_geen_nul():
    blok = _uit(indicator="arbeidsmarktrendement")["indicatoren"]["arbeidsmarktrendement"]
    hout = _rij(blok, "deeltotaal", subgroep="022 hout en meubel")
    assert hout["aandeel_procent"]["2023/24"] == "op 0 gezet"
    assert "verschil_procentpunt" not in hout


def test_een_markering_is_geen_meetwaarde():
    uit = tool.get_kwaliteitsafspraken_mbo("Zone.college", "vsv")
    waarden = meetwaarden(uit, TOOL_GET_KWALITEITSAFSPRAKEN_MBO)
    assert waarden and all(w.selectie[0] == "Instelling: Zone.college" for w in waarden)
    # Zone.college examendeelnemers: alleen de populatie en de echte nullen zijn getallen, de rest is onderdrukt.
    assert {next(iter(sorted(w.cijfers))) for w in waarden} <= {"34", "29", "37", "0"}


def test_de_getallen_van_de_tool_zijn_meetwaarden_met_eenheid_en_selectie():
    uit = tool.get_kwaliteitsafspraken_mbo("ROC Midden Nederland", "hbo_studiesucces")
    waarden = meetwaarden(uit, TOOL_GET_KWALITEITSAFSPRAKEN_MBO)
    tachtig = [w for w in waarden if "80" in w.cijfers and w.eenheid == "%" and "Jaar: 2023/24" in w.selectie]
    assert tachtig and tachtig[0].bron == "DUO, Kwaliteitsafspraken mbo 2024-2027, levering 2026"


# --- definitie van de vsv (AC 4) en metadata (M1) ------------------------------------------------------------------


def test_de_vsv_draagt_definitie_en_kanttekening_in_uitkomst_toolbeschrijving_en_prompt():
    blok = _uit(indicator="vsv")["indicatoren"]["vsv"]
    assert blok["definitie"] == ka.INDICATOR["vsv"].definitie
    assert blok["kanttekening"] == ka.KANTTEKENING_VSV and "85368NED" in blok["kanttekening"]
    schema = next(s for s in TOOL_SCHEMAS if s["function"]["name"] == TOOL_GET_KWALITEITSAFSPRAKEN_MBO)
    assert "wijkt af van het vsv-cijfer van CBS (85368NED)" in schema["function"]["description"]
    prompt = (ROOT / "prompts" / "system.md").read_text(encoding="utf-8")
    assert "`get_kwaliteitsafspraken_mbo`" in prompt
    assert "De vsv-definitie van DUO wijkt af van het vsv-cijfer van CBS (85368NED)" in prompt
    assert "wijkt af van het vsv-cijfer van CBS (85368NED)" in ka.KANTTEKENING_VSV


def test_zonder_vsv_geen_vsv_noot_met_vsv_wel():
    assert "kanttekening" not in _uit(indicator="practoraten")["noot"]
    assert "kanttekening" in _uit(indicator="vsv")["noot"]


def test_de_metadata_van_de_bron_is_compleet():
    for veld in ("bron", "url", "licentie", "peildatum", "leveringsdatum", "scope", "onderdrukking"):
        assert str(tool.METADATA[veld]).strip(), veld
    assert (tool.METADATA["peildatum"], tool.METADATA["leveringsdatum"]) == ("01-10-2025", "04-06-2026")
    assert tool.METADATA["scope"] == "mbo" and tool.METADATA["url"].startswith("https://duo.nl/open_onderwijsdata/")
    assert set(tool.METADATA["definities"]) == set(ka.INDICATOR) and all(tool.METADATA["definities"].values())
    assert "Tabel 10 JOB-monitor" in tool.METADATA["niet_gelezen"]


def test_de_job_monitor_staat_niet_in_de_uitkomst():
    tekst = tool.get_kwaliteitsafspraken_mbo("ROC Midden Nederland")
    assert "JOB" not in tekst and "job" not in json.loads(tekst)["indicatoren"]


# --- uitsplitsing en grenzen ---------------------------------------------------------------------------------------


def test_opleiding_filtert_de_uitsplitsing():
    blok = _uit(indicator="startersresultaat", opleiding="av-productie")["indicatoren"]["startersresultaat"]
    assert [r["soort"] for r in blok["rijen"]] == ["instelling", "detail", "detail"]
    geen = _uit(indicator="startersresultaat", opleiding="bestaat niet")
    assert [r["soort"] for r in geen["indicatoren"]["startersresultaat"]["rijen"]] == ["instelling"]
    assert "Geen rij past op opleiding 'bestaat niet'" in geen["noot"]


def test_te_veel_rijen_eerst_de_opleidingsrijen_weg(monkeypatch):
    monkeypatch.setattr(tool, "MAX_RIJEN", 2)
    blok = _uit(indicator="vsv")["indicatoren"]["vsv"]
    assert [r["soort"] for r in blok["rijen"]] == ["instelling", "deeltotaal"]
    assert blok["weggelaten_rijen"] == 2


def test_het_resultaat_blijft_binnen_de_grens_van_een_toolresultaat(monkeypatch):
    monkeypatch.setattr(tool, "TOOL_RESULT_MAX_CHARS", 4000)
    tekst = tool.get_kwaliteitsafspraken_mbo("ROC Midden Nederland", "vsv")
    blok = json.loads(tekst)["indicatoren"]["vsv"]
    assert len(tekst) <= 4000 and blok["rijen"][0]["soort"] == "instelling" and blok["weggelaten_rijen"] >= 1
    assert "Niet alle rijen passen" in json.loads(tekst)["noot"]


def test_noot_bron_en_markeringen_staan_voor_de_rijen():
    """agent/loop.py kapt een te lang resultaat aan het eind af: dan vallen rijen weg, niet de bron of de noot."""
    sleutels = list(_uit(indicator="vsv"))
    assert sleutels.index("noot") < sleutels.index("bron") < sleutels.index("indicatoren") == len(sleutels) - 1
    assert sleutels.index("markeringen") < sleutels.index("indicatoren")


def test_een_brin_onder_twee_namen_krijgt_een_noot():
    uit = _uit("Ter AA", indicator="werk_verwant")
    assert len(uit["indicatoren"]["werk_verwant"]["rijen"]) == 2
    assert uit["instelling"]["namen_in_bron"] == ["ROC Ter AA", "Ter AA"] and "meer namen" in uit["noot"]
    assert "Voor deze instelling staat in de levering geen rij" not in uit["noot"]


# --- weigeringen en meldingen (AC 2) -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("instelling", "kwargs", "tekst"),
    [
        ("Hogeschool Utrecht", {}, "alleen voor mbo-instellingen"),
        ("Onbekend College", {}, "Onbekende instelling"),
        ("ROC Midden Nederland", {"indicator": "jaarresultaat"}, "Onbekende indicator"),
    ],
)
def test_een_niet_mbo_onbekende_instelling_of_indicator_is_een_weigering(instelling, kwargs, tekst):
    uit = tool.get_kwaliteitsafspraken_mbo(instelling, **kwargs)
    assert fouten.code(uit) == "bron_weigert" and tekst in uit


def test_een_mbo_instelling_zonder_rij_krijgt_een_melding_zonder_cijfers():
    uit = tool.get_kwaliteitsafspraken_mbo("Los MBO")
    assert "staat niet in de kwaliteitsafspraken mbo" in uit and "levering 2026" in uit and fouten.code(uit) is None


def test_een_afwijkend_of_onbereikbaar_bestand_is_een_gecodeerde_fout(monkeypatch):
    def afwijkend():
        raise ka.KwaliteitsafsprakenAfwijkend("Tabel 5 vsv: rij 4, kolom 18 is 'x'")

    monkeypatch.setattr(tool, "_bron", afwijkend)
    uit = tool.get_kwaliteitsafspraken_mbo("ROC Midden Nederland")
    assert fouten.code(uit) == "bron_fout" and "rij 4, kolom 18" in uit

    def onbereikbaar():
        import httpx

        raise ka.KwaliteitsafsprakenOnbereikbaar("DUO antwoordde niet") from httpx.ConnectTimeout("te laat")

    monkeypatch.setattr(tool, "_bron", onbereikbaar)
    assert fouten.code(tool.get_kwaliteitsafspraken_mbo("ROC Midden Nederland")) == "bron_onbereikbaar"


def test_zonder_bevestigde_licentie_alleen_een_melding_op_playground(monkeypatch):
    monkeypatch.setattr(beschikbaarheid, "LICENTIE_BEVESTIGD", False)
    monkeypatch.setattr(beschikbaarheid.Config, "APP_ENV", "playground")
    assert tool.get_kwaliteitsafspraken_mbo("ROC Midden Nederland") == tool.NIET_BESCHIKBAAR
    assert beschikbaarheid.tool(TOOL_GET_KWALITEITSAFSPRAKEN_MBO) is False
    monkeypatch.setattr(beschikbaarheid.Config, "APP_ENV", "test")
    assert beschikbaarheid.tool(TOOL_GET_KWALITEITSAFSPRAKEN_MBO) is True


# --- catalogus, brongebruik en broncontrole ------------------------------------------------------------------------


@pytest.mark.parametrize("spelling", ["duo:kwaliteitsafspraken", "kwaliteitsafspraken"])
def test_de_catalogus_wijst_de_tool_aan_onder_het_bron_id(spelling):
    assert catalog.ophaaltool(spelling) == TOOL_GET_KWALITEITSAFSPRAKEN_MBO
    assert catalog.eigen_tool("kwaliteitsafspraken") == TOOL_GET_KWALITEITSAFSPRAKEN_MBO
    details = json.loads(catalog.dataset_details(spelling))
    assert (details["status"], details["via_tool"]) == ("via_tool", TOOL_GET_KWALITEITSAFSPRAKEN_MBO)


def test_de_lading_meldt_levering_en_peildatum_bij_het_brongebruik(monkeypatch):
    monkeypatch.undo()  # de echte `_bron`, met een lader zonder netwerk
    monkeypatch.setattr(tool.ka, "laad", lambda haler: _DATA)
    tool._bron.cache_clear()
    try:
        with brongebruik.verzamel() as gemeld:
            assert tool._bron() is _DATA
    finally:
        tool._bron.cache_clear()
    assert gemeld[0]["dataset"] == "kwaliteitsafspraken" and gemeld[0]["peildatum"] == "1 oktober 2025"
    assert gemeld[0]["editie"] == "levering 2026" and gemeld[0]["versie"] == "4 juni 2026"


def test_de_bron_ping_meldt_een_nieuwe_levering_of_bestandsnaam():
    ping = next(p for p in bronping.PINGS if p.id == "duo-kwaliteitsafspraken")
    assert ping.bron == "duo"
    goed = {"levering": 2026, "bestand": ka.BEKEND_BESTAND, "instellingen": dict.fromkeys(ka.INDICATOR, 54),
            "onbekende_tabbladen": []}  # fmt: skip
    assert ping.bewijs(goed) is None
    nieuw = {**goed, "levering": 2027, "bestand": "kwaliteitsafspraken-mbo-2024-2027-2027.xlsx"}
    assert "nieuwe levering of bestandsnaam" in str(ping.bewijs(nieuw))
    assert "kwaliteitsafspraken-mbo-2024-2027-2027.xlsx" in str(ping.bewijs(nieuw))
    assert "onbekende tabbladen: Tabel 12" in str(ping.bewijs({**goed, "onbekende_tabbladen": ["Tabel 12"]}))
    assert "te weinig instellingen" in str(ping.bewijs({**goed, "instellingen": {"vsv": 3}}))
