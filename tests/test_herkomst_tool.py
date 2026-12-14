"""get_studenten_herkomst: de herkomst van de eerstejaars van een mbo- of ho-opleiding (stromen van DUO, #1677).

Zonder netwerk: de bevroren fragmenten van alle tien herkomstbestanden (`tests/fixtures/gouden/duo-herkomst-*`, met URL
in `bronnen.json`) gaan door het pakket de tool in. Ho: Christelijke Hogeschool Windesheim (01VU), B Opleiding tot
Verpleegkundige (34560), Zwolle en Almere; mbo: ROC Graafschap College (24ZZ), Mbo-Verpleegkundige (25655), met de rijen
waarin DUO bij die opleiding de bestemming niet onderscheidt. Nagerekend met de csv-module op de volledige bestanden van
14-12-2026:

- ho 2025: 375 eerstejaars, waarvan herkomst mbo 149, vo 216, overig 10; mbo-d (indirect) 89, mbo-d regulier (direct)
  59, mbo-d overig (direct) 1; Deltion College 12, ROC van Flevoland, Stichting Landstede en Alfa-college elk 9;
- ho 2021: één herkomstrij 'Niet onderscheiden' (mbo-d regulier (direct), 1, bij Zwolle);
- mbo 2025: 76 eerstejaars (vmbo-gt-d 48, vmbo-kb-d 16, havo 9, brugjaar vo 1, vavo-mavo-d 1, hbo 1), en 36 rijen met
  dezelfde opleiding bij een niet-onderscheiden instelling.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from onderwijsbronnen.duo import herkomst as hk

import tools
from agent.bronvermelding import bronlinks_van, bronnen_van
from agent.meetwaarden import meetwaarden
from agent.telling import met_telling, telling_blok
from core import brongebruik
from scripts import bronping
from tests import gouden
from tools import beschikbaarheid, catalog, fouten
from tools import herkomst_studenten as tool
from tools.schemas import TOOL_GET_DUO_DATA, TOOL_GET_STUDENTEN_HERKOMST, TOOL_SCHEMAS

ROOT = Path(__file__).resolve().parent.parent
_DATA = {(b, j): gouden.herkomst(b, j) for b in hk.BESTEMMINGEN for j in hk.BEKENDE_JAREN}
_PROFIELEN = {
    "windesheim": {"naam": "Christelijke Hogeschool Windesheim", "sector": "hbo", "instellingscode": "01VU",
                   "instellingscodes": ["01VU"]},
    "graafschap college": {"naam": "ROC Graafschap College", "sector": "mbo", "instellingscode": "24ZZ"},
    "universiteit utrecht": {"naam": "Universiteit Utrecht", "sector": "wo", "instellingscode": "21PD"},
    "erfgooiers college": {"naam": "Erfgooiers College", "sector": "vo", "instellingscode": "00UM"},
}  # fmt: skip
# De vo-scholen in de herkomst van deze selecties (uit de volledige bestanden): geen van deze mag in een resultaat staan.
_VO_SCHOLEN_HO = (
    "Erfgooiers College",
    "Het Baken Almere",
    "CCNV",
    "Echnaton",
    "De Meergronden",
    "00UM",
    "01FP",
    "16AW",
    "17DN",
    "Scholen aan Zee",
    "ISG Arcus",
    "Griftland",
    "De Noordgouw",
)
_VO_SCHOLEN_MBO = ("Almende College", "Candea College", "Schaersvoorde", "Eligant Lyceum", "Gerrit Komrij",
                   "Het Assink", "Houtkamp College", "Liemers College", "Panora Lyceum", "Marianum", "Staring College",
                   "Zone.college")  # fmt: skip


def _bron(bestemming: str, jaar: int | None) -> hk.Herkomst:
    if jaar is None:
        jaar = max(hk.BEKENDE_JAREN)
    if (bestemming, jaar) not in _DATA:
        raise KeyError(jaar)
    return _DATA[(bestemming, jaar)]


@pytest.fixture(autouse=True)
def bron(monkeypatch):
    monkeypatch.setattr(tool.instellingen, "instellingsprofiel", lambda naam: _PROFIELEN.get(naam.strip().lower()))
    monkeypatch.setattr(tool, "_bron", _bron)
    monkeypatch.setattr(beschikbaarheid, "LICENTIE_BEVESTIGD", True)


def _uit(**kwargs) -> dict:
    return json.loads(tool.get_studenten_herkomst(**kwargs))


def _instelling(uit: dict, naam: str) -> dict:
    [blok] = [b for b in uit["herkomstinstellingen"] if b["instelling"] == naam]
    return blok


# --- AC1: van welke mbo-instellingen komen de eerstejaars van hbo-bachelor X van instelling Y --------------------------


def test_mbo_instellingen_van_de_eerstejaars_van_een_hbo_bachelor():
    uit = _uit(instelling="Windesheim", opleiding="hbo-bachelor Verpleegkunde", herkomst="mbo")
    assert uit["selectie"] == {
        "bestemming": "ho", "instelling": "Christelijke Hogeschool Windesheim", "opleiding": "hbo-bachelor Verpleegkunde",
        "jaar": 2025, "herkomst": "mbo",
    }  # fmt: skip
    assert [o["opleiding"] for o in uit["opleidingen"]] == ["B Opleiding tot Verpleegkundige"]
    assert uit["opleidingen"][0]["gemeenten"] == ["Almere", "Zwolle"] and uit["opleidingen"][0]["eerstejaars"] == 375
    assert uit["per_herkomstsoort"] == {
        "mbo-d (indirect)": {"herkomstgroep": "mbo", "aantal": 89, "rijen": 2},
        "mbo-d regulier (direct)": {"herkomstgroep": "mbo", "aantal": 59, "rijen": 24},
        "mbo-d overig (direct)": {"herkomstgroep": "mbo", "aantal": 1, "rijen": 1},
    }
    eerste = uit["herkomstinstellingen"][0]
    assert (eerste["instellingscode"], eerste["instelling"], eerste["aantal"]) == ("25PJ", "Deltion College", 12)
    assert eerste["onderwijssoorten"] == ["mbo-d regulier (direct)"] and eerste["herkomstgroep"] == "mbo"
    assert eerste["gemeenten"] == {"Zwolle": 12}
    assert {b["instelling"]: b["aantal"] for b in uit["herkomstinstellingen"][1:4]} == {
        "Alfa-college": 9, "ROC van Flevoland": 9, "Stichting Landstede": 9
    }  # fmt: skip
    assert all(b["herkomstgroep"] == "mbo" for b in uit["herkomstinstellingen"])
    # De groepssommen en het totaal gaan over alle herkomst, ook met het filter op mbo.
    assert uit["totaal"] == {"aantal": 375, "rijen": 109, "herkomst": "alle"}
    assert uit["per_herkomstgroep"] == {
        "mbo": {"aantal": 149, "rijen": 27}, "vo (zonder school)": {"aantal": 216, "rijen": 78},
        "overig of onbekend": {"aantal": 10, "rijen": 4},
    }  # fmt: skip


def test_opleidingscode_en_naam_geven_dezelfde_selectie():
    met_code = _uit(instelling="Windesheim", opleiding="34560", herkomst="mbo")
    met_naam = _uit(instelling="Windesheim", opleiding="Verpleegkunde", herkomst="mbo")
    assert met_code["herkomstinstellingen"] == met_naam["herkomstinstellingen"]
    assert tool.past_bij("B Opleiding tot Verpleegkundige", "verpleegkunde")
    assert not tool.past_bij("B HBO-ICT", "verpleegkunde") and not tool.past_bij("B Verpleegkunde", "hbo bachelor")


def test_een_onbekende_opleiding_noemt_de_opleidingen_van_de_instelling():
    uit = tool.get_studenten_herkomst(instelling="Windesheim", opleiding="Sterrenkunde")
    assert "Geen eerstejaars in deze selectie" in uit and "B Opleiding tot Verpleegkundige (34560)" in uit
    assert fouten.code(uit) is None and "Noem geen cijfers" in uit


# --- AC2: beide richtingen, het bestand uit de vraag of de parameters -------------------------------------------------


def test_de_mbo_kant_leest_het_mbo_bestand_met_de_sector_van_de_instelling():
    uit = _uit(instelling="Graafschap College", opleiding="Mbo-Verpleegkundige")
    assert uit["selectie"]["bestemming"] == "mbo"
    assert uit["bron"]["bestanden"][0]["bestand"] == "herkomst-middelbaar-beroepsonderwijs-2025.csv"
    assert uit["opleidingen"] == [
        {"opleidingscode": "25655", "opleiding": "Mbo-Verpleegkundige", "soort": "mbo", "gemeenten":
         ["Doetinchem", "Oost Gelre"], "niveau": "4", "eerstejaars": 76}
    ]  # fmt: skip
    assert {s: v["aantal"] for s, v in uit["per_herkomstsoort"].items()} == {
        "vmbo-gt-d": 48, "vmbo-kb-d": 16, "havo": 9, "brugjaar vo": 1, "hbo": 1, "vavo-mavo-d": 1
    }  # fmt: skip
    assert uit["per_herkomstsoort"]["vmbo-gt-d"]["zonder_school"] is True
    assert "zonder_school" not in uit["per_herkomstsoort"]["hbo"]
    assert uit["herkomstinstellingen"] == []  # in het mbo noemt DUO alleen vo-scholen bij naam


def test_bestemming_kiest_het_bestand_zonder_instelling():
    uit = _uit(opleiding="25655", bestemming="mbo", jaar=2025)
    # Zonder instelling telt de opleiding overal, ook bij de niet-onderscheiden instellingen: geen ondergrens.
    assert uit["selectie"]["bestemming"] == "mbo" and "ondergrens" not in uit["totaal"]
    assert uit["totaal"]["aantal"] > 76
    ho = _uit(opleiding="Verpleegkunde", bestemming="hbo")
    assert ho["selectie"] == {"bestemming": "ho", "opleiding": "Verpleegkunde", "soort": "hbo", "jaar": 2025}


@pytest.mark.parametrize(
    ("kwargs", "tekst"),
    [
        ({}, "Geef een instelling (de bestemming) of een opleiding"),
        ({"opleiding": "Verpleegkunde"}, "Geef de bestemming"),
        ({"instelling": "Graafschap College", "bestemming": "ho"}, "geen ho-instelling"),
        ({"instelling": "Erfgooiers College"}, "vo-instelling"),
        ({"instelling": "Onbekende Academie"}, "Onbekende instelling"),
        ({"instelling": "Windesheim", "jaar": 2019}, "Geen herkomstbestand voor jaar 2019"),
        ({"instelling": "Windesheim", "jaar": "vorig jaar"}, "Onbekend jaar"),
        ({"instelling": "Windesheim", "bestemming": "vo"}, "Onbekende bestemming"),
        ({"instelling": "Windesheim", "herkomst": "basisonderwijs"}, "Onbekende herkomst"),
    ],
)
def test_een_onbekende_keuze_of_een_vo_instelling_is_een_weigering(kwargs, tekst):
    uit = tool.get_studenten_herkomst(**kwargs)
    assert fouten.code(uit) == "bron_weigert" and tekst in uit


# --- AC3: geen vo-school bij naam, ook niet via een directe datasetaanroep --------------------------------------------


@pytest.mark.parametrize("herkomst", [None, "vo", "mbo", "overig"])
def test_geen_vo_school_bij_naam_in_een_resultaat(herkomst):
    gevallen: tuple[tuple[dict[str, Any], tuple[str, ...]], ...] = (
        ({"instelling": "Windesheim", "opleiding": "34560"}, _VO_SCHOLEN_HO),
        (
            {"instelling": "Windesheim", "opleiding": "34560", "jaar": 2021},
            ("Scholen aan Zee", "ISG Arcus", "Griftland"),
        ),
        ({"instelling": "Graafschap College"}, _VO_SCHOLEN_MBO),
        ({"opleiding": "25655", "bestemming": "mbo"}, _VO_SCHOLEN_MBO),
    )
    for kwargs, scholen in gevallen:
        tekst = tool.get_studenten_herkomst(**kwargs, herkomst=herkomst)
        assert not [s for s in scholen if s in tekst], kwargs


def test_vo_telt_alleen_per_onderwijssoort_met_een_noot():
    uit = _uit(instelling="Windesheim", opleiding="34560", herkomst="vo")
    assert uit["per_herkomstsoort"]["havo-d regulier (direct)"] == {
        "herkomstgroep": "vo (zonder school)", "aantal": 154, "rijen": 57, "zonder_school": True
    }  # fmt: skip
    assert uit["herkomstinstellingen"] == []
    assert uit["vo_scholen_weggelaten"] == {"rijen_van_duo": 78, "regel": hk.VO_REGEL}
    assert "zonder vo-school" in uit["noot"] and "Noem geen vo-school" in uit["noot"]
    assert any("vo-scholen zijn weggelaten" in b for b in uit["beperkingen"])


def test_een_directe_datasetaanroep_geeft_geen_data_maar_de_tool():
    for spelling in ("duo:herkomst-studenten", "herkomst-studenten"):
        tekst, _ = tools.dispatch(TOOL_GET_DUO_DATA, {"dataset_id": spelling})
        assert TOOL_GET_STUDENTEN_HERKOMST in tekst
        assert not [s for s in (*_VO_SCHOLEN_HO, *_VO_SCHOLEN_MBO) if s in tekst]


# --- AC4: niet onderscheiden en voorlopig ------------------------------------------------------------------------------


def test_niet_onderscheiden_blijft_zichtbaar_zonder_code_en_maakt_ondergrenzen():
    uit = _uit(instelling="Windesheim", opleiding="34560", jaar=2021, herkomst="mbo")
    verborgen = _instelling(uit, "niet onderscheiden")
    assert "instellingscode" not in verborgen and "gemeenten" not in verborgen
    assert verborgen["markering"] == hk.NIET_ONDERSCHEIDEN.reden and verborgen["aantal"] == 1
    assert verborgen == uit["herkomstinstellingen"][-1]  # achteraan, na de genoemde instellingen
    assert _instelling(uit, "Deltion College")["ondergrens"] is True
    assert all(b.get("ondergrens") for b in uit["herkomstinstellingen"][:-1])
    assert "niet onderscheiden" in uit["noot"] and "ondergrens" in uit["noot"]
    blok = telling_blok([json.dumps(uit)])
    assert "niet onderscheiden (stromenregel)" in blok and "ondergrens" in blok


def test_zonder_niet_onderscheiden_rij_geen_ondergrens():
    uit = _uit(instelling="Windesheim", opleiding="34560", herkomst="mbo")
    assert not any("ondergrens" in b or "markering" in b for b in uit["herkomstinstellingen"])
    assert "niet onderscheiden" not in uit["noot"] and "ondergrens" not in uit["totaal"]


def test_niet_onderscheiden_bestemmingen_maken_het_totaal_een_ondergrens():
    uit = _uit(instelling="Graafschap College", opleiding="25655")
    assert uit["totaal"] == {"aantal": 76, "rijen": 31, "herkomst": "alle", "ondergrens": True,
                             "niet_onderscheiden_bestemmingen": 36}  # fmt: skip
    assert "36 bestemmingsrij(en) niet" in uit["noot"]
    assert "het totaal is een ondergrens" in telling_blok([json.dumps(uit)])


def test_het_nieuwste_jaar_heet_voorlopig_in_bron_noot_en_telling():
    uit = _uit(instelling="Windesheim", opleiding="34560")
    assert uit["bron"]["voorlopig"] == [2025] and uit["bron"]["editie"] == "2025 (voorlopig)"
    assert "Het jaar 2025 is voorlopig" in uit["noot"] and "Het jaar 2025 is voorlopig." in uit["beperkingen"]
    assert "Het jaar 2025 is voorlopig." in telling_blok([json.dumps(uit)])
    oud = _uit(instelling="Windesheim", opleiding="34560", jaar=2024)
    assert "voorlopig" not in oud["bron"] and "voorlopig" not in oud["noot"] and oud["bron"]["editie"] == "2024"


# --- AC5: de bestemming van vo-gediplomeerden wordt niet geladen ------------------------------------------------------


def test_de_bestanden_bestemming_vo_gediplomeerden_worden_nergens_gelezen():
    bronnen = [
        ROOT / "tools/herkomst_studenten.py",
        ROOT / "packages/onderwijsbronnen/src/onderwijsbronnen/duo/herkomst.py",
        ROOT / "scripts/bronping.py",
        ROOT / "scripts/gouden_testfixtures.py",
    ]
    for pad in bronnen:
        assert "bestemming-voortgezet-onderwijs" not in pad.read_text(encoding="utf-8"), pad
    pagina = (
        '<a href="/open_onderwijsdata/images/bestemming-voortgezet-onderwijs-gediplomeerden-2025.csv">2025</a>'
        '<a href="/open_onderwijsdata/images/herkomst-hoger-onderwijs-2025.csv">2025</a>'
    )
    assert [b.naam for b in hk.lees_index(pagina)] == ["herkomst-hoger-onderwijs-2025.csv"]
    assert not [n for n in gouden.bronnen() if "bestemming" in n]


# --- M1: metadata ------------------------------------------------------------------------------------------------------


def test_de_metadata_van_de_bron_is_compleet():
    for veld in ("bron", "url", "bestandsnamen", "licentie", "peildatum", "verversing", "publicatiedatum", "scope",
                 "onderdrukking", "vo", "definities"):  # fmt: skip
        assert str(tool.METADATA[veld]).strip(), veld
    assert tool.METADATA["url"] == hk.INDEX and tool.METADATA["url"].startswith("https://duo.nl/open_onderwijsdata/")
    assert tool.METADATA["licentie"].startswith("CC0") and tool.METADATA["licentie"] == beschikbaarheid.DUO_LICENTIE
    assert "mbo, hbo en wo" in tool.METADATA["scope"] and "1 oktober" in tool.METADATA["peildatum"]
    assert "XXXX" in tool.METADATA["onderdrukking"] and "voorlopig" in tool.METADATA["publicatiedatum"]
    assert set(tool.METADATA["definities"]) == {"cohort_mbo", "cohort_ho", "herkomst", "aantal", "jaar"}
    assert all(v.strip() for v in tool.METADATA["definities"].values())
    assert set(tool.METADATA["bestandsnamen"]) == {"mbo", "ho"}


# --- M3: bron, peildatum en beperking in het antwoord ------------------------------------------------------------------


def test_het_antwoord_noemt_bron_peildatum_en_beperking_onder_de_tekst():
    uit, _ = tools.dispatch(
        TOOL_GET_STUDENTEN_HERKOMST, {"instelling": "Windesheim", "opleiding": "34560", "herkomst": "mbo"}
    )
    stap = (TOOL_GET_STUDENTEN_HERKOMST, uit)
    regel = (
        "DUO · Herkomst mbo- en ho-studenten (leerlingen- en studentenstromen), editie 2025 (voorlopig), peildatum 1 "
        "oktober 2025, versie van 26 maart 2026"
    )
    assert bronnen_van([stap]) == [regel]
    assert bronlinks_van([stap]) == {regel: hk.INDEX}
    antwoord = met_telling("Van de eerstejaars kwamen er 12 van Deltion College.", [uit])
    blok = antwoord.split("**Telling**", 1)[1]
    assert "DUO · Herkomst mbo- en ho-studenten (leerlingen- en studentenstromen): Eerstejaars ho" in blok
    assert "Het jaar 2025 is voorlopig." in blok and "vo-scholen staan er niet bij naam" in blok
    assert TOOL_GET_STUDENTEN_HERKOMST in tools.LABELS


def test_de_getallen_van_de_tool_zijn_meetwaarden_met_selectie_en_bron():
    uit = tool.get_studenten_herkomst(instelling="Windesheim", opleiding="34560", herkomst="mbo")
    waarden = meetwaarden(uit, TOOL_GET_STUDENTEN_HERKOMST)
    bron = "DUO, Herkomst mbo- en ho-studenten (leerlingen- en studentenstromen), peildatum 1 oktober 2025"
    deltion = [w for w in waarden if w.selectie[-1] == "Herkomstinstelling: Deltion College"]
    assert deltion and "12" in deltion[0].cijfers and deltion[0].bron == bron
    assert deltion[0].selectie[:3] == (
        "Instelling: Christelijke Hogeschool Windesheim", "Opleiding: 34560", "Jaar: 2025"
    )  # fmt: skip
    assert any("375" in w.cijfers and w.selectie[-1] == "Totaal" for w in waarden)
    assert any("149" in w.cijfers and w.selectie[-1] == "Herkomstgroep: mbo" for w in waarden)
    assert any("89" in w.cijfers and w.selectie[-1] == "Herkomst: mbo-d (indirect)" for w in waarden)


def test_noot_telling_en_bron_staan_voor_de_lijsten():
    sleutels = list(_uit(instelling="Windesheim", opleiding="34560"))
    assert sleutels.index("noot") < sleutels.index("telling") < sleutels.index("bron") < sleutels.index("totaal")
    assert sleutels.index("totaal") < sleutels.index("herkomstinstellingen") == len(sleutels) - 1


def test_het_resultaat_blijft_binnen_de_grens_van_een_toolresultaat(monkeypatch):
    monkeypatch.setattr(tool, "TOOL_RESULT_MAX_CHARS", 4500)
    tekst = tool.get_studenten_herkomst(instelling="Windesheim", opleiding="34560", herkomst="mbo")
    uit = json.loads(tekst)
    assert len(tekst) <= 4500 and uit["weggelaten_instellingen"] >= 1 and uit["totaal"]["aantal"] == 375
    assert "Niet alle herkomstinstellingen passen" in uit["noot"]


def test_toolbeschrijving_en_prompt_noemen_eerstejaars_en_vo():
    schema = next(s for s in TOOL_SCHEMAS if s["function"]["name"] == TOOL_GET_STUDENTEN_HERKOMST)
    beschrijving = schema["function"]["description"]
    assert "eerstejaars" in beschrijving and "Vo-scholen staan er niet bij naam in" in beschrijving
    assert set(schema["function"]["parameters"]["properties"]) == {"instelling", "opleiding", "bestemming", "jaar",
                                                                   "herkomst"}  # fmt: skip
    prompt = (ROOT / "prompts" / "system.md").read_text(encoding="utf-8")
    assert "`get_studenten_herkomst`" in prompt and "je noemt geen vo-school" in prompt


# --- fouten en beschikbaarheid -----------------------------------------------------------------------------------------


def test_een_afwijkend_of_onbereikbaar_bestand_is_een_gecodeerde_fout(monkeypatch):
    def afwijkend(bestemming, jaar):
        raise hk.HerkomstAfwijkend("herkomst-hoger-onderwijs-2026.csv: onbekende herkomst 'mbo-d (ander)'")

    monkeypatch.setattr(tool, "_bron", afwijkend)
    uit = tool.get_studenten_herkomst(instelling="Windesheim")
    assert fouten.code(uit) == "bron_fout" and "onbekende herkomst" in uit

    def onbereikbaar(bestemming, jaar):
        import httpx

        raise hk.HerkomstOnbereikbaar("DUO antwoordde niet") from httpx.ConnectTimeout("te laat")

    monkeypatch.setattr(tool, "_bron", onbereikbaar)
    assert fouten.code(tool.get_studenten_herkomst(instelling="Windesheim")) == "bron_onbereikbaar"


def test_zonder_bevestigde_licentie_alleen_een_melding_op_playground(monkeypatch):
    monkeypatch.setattr(beschikbaarheid, "LICENTIE_BEVESTIGD", False)
    monkeypatch.setattr(beschikbaarheid.Config, "APP_ENV", "playground")
    assert tool.get_studenten_herkomst(instelling="Windesheim") == tool.NIET_BESCHIKBAAR
    assert beschikbaarheid.tool(TOOL_GET_STUDENTEN_HERKOMST) is False
    monkeypatch.setattr(beschikbaarheid.Config, "APP_ENV", "test")
    assert beschikbaarheid.tool(TOOL_GET_STUDENTEN_HERKOMST) is True


# --- M4: catalogus, brongebruik en broncontrole ------------------------------------------------------------------------


@pytest.mark.parametrize("spelling", ["duo:herkomst-studenten", "herkomst-studenten"])
def test_de_catalogus_wijst_de_tool_aan_onder_het_bron_id(spelling):
    assert catalog.ophaaltool(spelling) == TOOL_GET_STUDENTEN_HERKOMST
    assert catalog.eigen_tool("herkomst-studenten") == TOOL_GET_STUDENTEN_HERKOMST
    details = json.loads(catalog.dataset_details(spelling))
    assert (details["status"], details["via_tool"]) == ("via_tool", TOOL_GET_STUDENTEN_HERKOMST)


def test_de_bron_staat_niet_bij_de_beoordeelde_ckan_ids_maar_in_de_bron_ping():
    """Geen CKAN-record: niet in BEOORDEELDE_DUO_IDS van de broncontrole, wel een eigen bron-ping (M4)."""
    tekst = (ROOT / "packages/onderwijsbronnen/catalogus/rio/broncontrole.py").read_text(encoding="utf-8")
    beoordeeld = tekst.split("BEOORDEELDE_DUO_IDS: dict[str, str] = {", 1)[1].split("\n}", 1)[0]
    assert "herkomst-studenten" not in beoordeeld and "``duo-herkomst``" in tekst
    assert "duo-herkomst" in {p.id for p in bronping.PINGS}


def test_de_lading_meldt_jaar_en_peildatum_bij_het_brongebruik(monkeypatch):
    monkeypatch.undo()  # de echte `_bron`, met een lader zonder netwerk
    monkeypatch.setattr(tool.hk, "laad", lambda bestemming, jaar: _DATA[(bestemming, 2025)])
    tool._bron.cache_clear()
    try:
        with brongebruik.verzamel() as gemeld:
            assert tool._bron("ho", None) is _DATA[("ho", 2025)]
    finally:
        tool._bron.cache_clear()
    assert gemeld[0]["dataset"] == "herkomst-studenten" and gemeld[0]["peildatum"] == "1 oktober 2025"
    assert gemeld[0]["editie"] == "ho 2025" and gemeld[0]["versie"] == "26 maart 2026"


def _goed() -> dict:
    return {
        "jaren": {b: list(hk.BEKENDE_JAREN) for b in hk.BESTEMMINGEN},
        "bestanden": sorted(n.format(jaar=j) for j in hk.BEKENDE_JAREN for n in hk.BESTANDSNAMEN.values()),
        "publicatiedatum": dict.fromkeys(hk.BESTEMMINGEN, hk.BEKENDE_PUBLICATIEDATUM),
        "peildatums": {"herkomst-hoger-onderwijs-2025.csv": "1 oktober 2025"},
        "voorlopig": list(hk.BEKEND_VOORLOPIG),
        "rijen": {"ho": 16_676, "mbo": 24_644},
    }


def test_de_bron_ping_meldt_een_nieuw_jaar_of_een_nieuwe_levering():
    ping = next(p for p in bronping.PINGS if p.id == "duo-herkomst")
    assert ping.bron == "duo" and ping.bewijs(_goed()) is None
    nieuw = {**_goed(), "jaren": {"ho": [*hk.BEKENDE_JAREN, 2026], "mbo": list(hk.BEKENDE_JAREN)},
             "bestanden": [*_goed()["bestanden"], "herkomst-hoger-onderwijs-2026.csv"]}  # fmt: skip
    bewijs = str(ping.bewijs(nieuw))
    assert "andere jaren ho" in bewijs and "nieuwe bestandsnaam" in bewijs and "2026.csv" in bewijs
    assert "nieuwe levering ho" in str(ping.bewijs({**_goed(), "publicatiedatum": {"ho": "25 maart 2027"}}))
    assert "peildatum niet 1 oktober" in str(ping.bewijs({**_goed(), "peildatums": {"x.csv": "1 januari 2026"}}))
    assert "ander voorlopig jaar" in str(ping.bewijs({**_goed(), "voorlopig": [2026]}))
    assert "te weinig rijen" in str(ping.bewijs({**_goed(), "rijen": {"mbo": 12}}))
