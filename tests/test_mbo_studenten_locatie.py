"""get_mbo_studenten_locatie: hoofdinschrijvingen mbo per onderwijslocatie, plaats, gemeente of arbeidsmarktregio.

Zonder netwerk: de bevroren fragmenten van alle tien CSV's van DUO (`tests/fixtures/gouden/duo-mbo-locaties-*`, met URL
in `bronnen.json`; ROC Graafschap College 24ZZ en Zone.college 31JC, de twee instellingen met een locatie in
Doetinchem) gaan door het pakket de tool in. Nagerekend op de volledige bestanden van 13-12-2026, peildatum 1 oktober:
Doetinchem 2025 = 4705 + 1008 + 756 + 237 + 36 + 214 (Graafschap) + 556 (Zone.college) = 7512; in 2021 is één locatie
van het Graafschap College (101X347) onderdrukt (<5), dus 9404 is een ondergrens.
"""

import json
from pathlib import Path

import pytest
from onderwijsbronnen.duo import mbo_locaties as ml

import tools
from agent.bronvermelding import bronlinks_van, bronnen_van
from agent.meetwaarden import meetwaarden
from agent.telling import met_telling, telling_blok
from core import brongebruik
from scripts import bronping
from tests import gouden
from tools import beschikbaarheid, catalog, fouten
from tools import mbo_locaties as tool
from tools.schemas import TOOL_GET_MBO_STUDENTEN_LOCATIE, TOOL_SCHEMAS

ROOT = Path(__file__).resolve().parent.parent
_DATA = gouden.mbo_locaties()
_PROFIELEN = {
    "graafschap college": {"naam": "ROC Graafschap College", "sector": "mbo", "instellingscode": "24ZZ",
                           "instellingscodes": ["24ZZ"]},
    "zone.college": {"naam": "Zone.college", "sector": "mbo", "instellingscode": "31JC"},
    "hogeschool utrecht": {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"},
}  # fmt: skip


@pytest.fixture(autouse=True)
def bron(monkeypatch):
    monkeypatch.setattr(tool.instellingen, "instellingsprofiel", lambda naam: _PROFIELEN.get(naam.strip().lower()))
    monkeypatch.setattr(tool, "_bron", lambda: _DATA)
    monkeypatch.setattr(beschikbaarheid, "LICENTIE_BEVESTIGD", True)


def _uit(**kwargs) -> dict:
    return json.loads(tool.get_mbo_studenten_locatie(**kwargs))


def _locatie(uit: dict, code: str, instelling: str = "24ZZ") -> dict:
    [blok] = [b for b in uit["locaties"] if b["onderwijslocatie"] == code and b["instellingscode"] == instelling]
    return blok


# --- de vraag uit de issue: Doetinchem (AC 1, 2, 4) ------------------------------------------------------------------


def test_doetinchem_per_locatie_en_per_jaar_met_de_som_uit_code():
    uit = _uit(plaats="Doetinchem")
    assert uit["selectie"] == {"plaats": "Doetinchem", "jaren": [2021, 2022, 2023, 2024, 2025], "niveau": "locatie"}
    totaal = uit["totaal_per_jaar"]
    assert totaal["2025"] == {"aantal": 7512, "rijen": 7}
    assert totaal["2021"] == {"aantal": 9404, "rijen": 9, "onderdrukte_cellen": 1, "ondergrens": True}
    # Zone.college (hoofdvestiging Lochem) telt mee met zijn locatie in Doetinchem, apart van het Graafschap College.
    assert uit["per_instelling"]["31JC"]["per_jaar"]["2025"] == {"aantal": 556, "rijen": 1}
    assert uit["per_instelling"]["24ZZ"]["per_jaar"]["2025"] == {"aantal": 6956, "rijen": 6}
    kennedylaan = _locatie(uit, "100X927")
    assert kennedylaan["aantallen"] == {"2021": 5974, "2022": 6073, "2023": 5756, "2024": 5024, "2025": 4705}
    assert kennedylaan["adres"] == "J F Kennedylaan 49, 7001EA" and kennedylaan["gemeente"] == "Doetinchem"
    assert kennedylaan["arbeidsmarktregio"] == "Achterhoek" and "regio_uit" not in kennedylaan
    assert _locatie(uit, "101X347")["aantallen"] == {"2021": "<5"}


def test_elk_antwoord_zegt_hoofdinschrijvingen_zonder_opleiding_bron_en_peildatum():
    uit = _uit(plaats="Doetinchem", jaar=2025)
    assert uit["uitsplitsing_naar_opleiding"] is False
    assert "Hoofdinschrijvingen" in uit["telling"] and "zonder uitsplitsing naar opleiding" in uit["telling"]
    assert uit["bron"]["naam"] == "DUO, Mbo-studenten per onderwijslocatie en onderwijsaanbieder"
    assert (uit["bron"]["peildatum"], uit["bron"]["versie"]) == ("1 oktober 2025", "21 januari 2026")
    assert uit["bron"]["bestanden"] == [
        {"jaar": 2025, "bestand": ml.BESTANDSNAMEN[ml.LOCATIE].format(jaar=2025), "peildatum": "01-10-2025",
         "publicatiedatum": "21-01-2026"}
    ]  # fmt: skip
    assert uit["bron"]["voorlopig"] == [2025] and uit["bron"]["licentie"] == beschikbaarheid.DUO_LICENTIE
    assert "mbo-studenten-per-instelling" in uit["verschil_met_instellingstotalen"]
    assert "voorlopig" in uit["noot"] and "reken niets zelf" in uit["noot"]


def test_het_antwoord_noemt_bron_peildatum_en_telling_onder_de_tekst():
    """De Doetinchem-vraag met een gemockte bron en zonder LLM: wat de app zelf onder het antwoord zet (bronregel en
    Telling-blok) noemt DUO, de peildatum 1 oktober, hoofdinschrijvingen zonder opleiding en het verschil met de
    instellingstotalen."""
    uit, _ = tools.dispatch(TOOL_GET_MBO_STUDENTEN_LOCATIE, {"plaats": "Doetinchem"})
    stap = (TOOL_GET_MBO_STUDENTEN_LOCATIE, uit)
    regel = (
        "DUO · Mbo-studenten per onderwijslocatie en onderwijsaanbieder, editie 2021-2025, peildatum 1 oktober van elk "
        "jaar, 2021 tot en met 2025, versie van 21 januari 2026 (jaar 2025)"
    )
    assert bronnen_van([stap]) == [regel]
    assert bronlinks_van([stap]) == {regel: ml.INDEX}
    antwoord = met_telling("Op de locaties in Doetinchem stonden op 1 oktober 2025 7.512 mbo-studenten.", [uit])
    blok = antwoord.split("**Telling**", 1)[1]
    assert "DUO · Mbo-studenten per onderwijslocatie en onderwijsaanbieder: Hoofdinschrijvingen" in blok
    assert "peildatum 1 oktober" in blok and "zonder uitsplitsing naar opleiding" in blok
    assert "Tel een locatietelling niet op bij een instellingstotaal" in blok
    assert "onderdrukt (<5)" in blok  # 2021 en 2022 hebben een onderdrukte locatie
    assert TOOL_GET_MBO_STUDENTEN_LOCATIE in tools.LABELS


def test_zonder_onderdrukte_cel_geen_onderdrukkingsregel_in_het_telling_blok():
    uit = tool.get_mbo_studenten_locatie(plaats="Doetinchem", jaar=2025)
    assert "markeringen" not in json.loads(uit)
    blok = telling_blok([uit])
    assert "Hoofdinschrijvingen" in blok and "onderdrukt" not in blok


# --- gemeente, arbeidsmarktregio, instelling, jaar en niveau -----------------------------------------------------------


def test_gemeente_en_arbeidsmarktregio_filteren_op_de_locatie():
    gemeente = _uit(gemeente="Doetinchem", jaar=2025)
    assert gemeente["totaal_per_jaar"]["2025"]["aantal"] == 7512 and gemeente["selectie"]["gemeente"] == "Doetinchem"
    regio = _uit(arbeidsmarktregio="achterhoek", jaar=2025)
    assert regio["selectie"]["arbeidsmarktregio"] == "Achterhoek"
    assert regio["per_gemeente"]["Doetinchem"]["2025"]["aantal"] == 7512
    # De fixture heeft alleen het Graafschap College en Zone.college: Groenlo en Terborg liggen in Oost Gelre en Oude
    # IJsselstreek.
    assert set(regio["per_gemeente"]) == {"Doetinchem", "Oost Gelre", "Oude IJsselstreek"}
    assert regio["totaal_per_jaar"]["2025"]["aantal"] == sum(
        g["2025"]["aantal"] for g in regio["per_gemeente"].values()
    )


def test_de_regio_komt_uit_de_bron_en_anders_uit_de_cbs_indeling():
    """2024 en 2025 noemen de regio zelf; dezelfde locatiecode krijgt haar ook in 2021-2023. Een locatie die alleen in
    de oude jaren staat (101X347, 2021) krijgt de regio van haar gemeente uit de CBS-indeling, en dat staat erbij."""
    uit = _uit(arbeidsmarktregio="Achterhoek", jaar=2021)
    ruimzicht = _locatie(uit, "101X347")
    assert ruimzicht["arbeidsmarktregio"] == "Achterhoek" and ruimzicht["regio_uit"] == tool.REGIO_INDELING
    assert "regio_uit" not in _locatie(uit, "100X927")
    assert "86247NED" in tool.REGIO_INDELING


def test_instelling_geeft_haar_locaties_ook_buiten_de_hoofdvestiging():
    uit = _uit(instelling="Zone.college", jaar=2025)
    assert {b["instellingscode"] for b in uit["locaties"]} == {"31JC"}
    assert "Doetinchem" in {b["plaats"] for b in uit["locaties"]} and len(uit["locaties"]) > 1
    assert uit["selectie"]["instelling"] == "Zone.college"


def test_niveau_aanbieder_geeft_de_aanbieders_op_een_locatie_met_eigen_noot():
    uit = _uit(plaats="Doetinchem", jaar=2025, niveau="aanbieder")
    kennedylaan = [b for b in uit["locaties"] if b["onderwijslocatie"] == "100X927"]
    assert {b["onderwijsaanbieder"]: b["aantallen"]["2025"] for b in kennedylaan} == {
        "100A352": 2030, "100A354": 2059, "100A689": 616
    }  # fmt: skip
    assert kennedylaan[0]["naam_onderwijsaanbieder"] == "Graafschap College, Techniek & Informatica"
    assert "per onderwijsaanbieder" in uit["noot"] and "apart onderdrukt" in uit["noot"]
    assert uit["bron"]["bestanden"][0]["bestand"] == ml.BESTANDSNAMEN[ml.AANBIEDER].format(jaar=2025)


def test_2021_en_2022_lezen_het_juiste_bestand_ondanks_de_verwisselde_naam():
    uit = _uit(plaats="Doetinchem", jaar=2022)
    assert uit["totaal_per_jaar"]["2022"]["aantal"] == 8904
    assert uit["bron"]["bestanden"][0]["bestand"] == ml.BESTANDSNAMEN[ml.AANBIEDER].format(jaar=2022)
    assert "voorlopig" not in uit["bron"]


# --- onderdrukking en meetwaarden (M3) ---------------------------------------------------------------------------------


def test_een_onderdrukt_aantal_blijft_onderdrukt_en_maakt_de_som_een_ondergrens():
    uit = _uit(plaats="Doetinchem", jaar=2021)
    assert uit["markeringen"] == {"<5": ml.ONDERDRUKT.reden}
    assert uit["totaal_per_jaar"]["2021"]["ondergrens"] is True
    assert "nooit 0" in uit["noot"] and "ondergrens" in uit["noot"]
    assert uit["onderdrukking"] == ml.ONDERDRUKKINGSREGEL


def test_de_getallen_van_de_tool_zijn_meetwaarden_met_selectie_en_bron():
    uit = tool.get_mbo_studenten_locatie(plaats="Doetinchem", jaar=2025)
    waarden = meetwaarden(uit, TOOL_GET_MBO_STUDENTEN_LOCATIE)
    totaal = [w for w in waarden if "7512" in w.cijfers]
    assert totaal and totaal[0].selectie == ("Plaats: Doetinchem", "Totaal", "Jaar: 2025")
    assert totaal[0].bron == "DUO, Mbo-studenten per onderwijslocatie en onderwijsaanbieder, peildatum 1 oktober 2025"
    assert any("4705" in w.cijfers and "Onderwijslocatie: 100X927" in w.selectie for w in waarden)
    zonder = meetwaarden(tool.get_mbo_studenten_locatie(plaats="Doetinchem", jaar=2021), TOOL_GET_MBO_STUDENTEN_LOCATIE)
    assert not any("Onderwijslocatie: 101X347" in w.selectie for w in zonder)  # <5 is geen meetwaarde


# --- metadata (M1) en toolbeschrijving --------------------------------------------------------------------------------


def test_de_metadata_van_de_bron_is_compleet():
    for veld in ("bron", "url", "bestandsnamen", "licentie", "peildatum", "publicatiedatum", "scope", "onderdrukking"):
        assert str(tool.METADATA[veld]).strip(), veld
    assert tool.METADATA["url"] == ml.INDEX and tool.METADATA["url"].startswith("https://duo.nl/open_onderwijsdata/")
    assert tool.METADATA["scope"] == "mbo" and "1 oktober" in tool.METADATA["peildatum"]
    assert "21-01-2026" in tool.METADATA["publicatiedatum"] and tool.METADATA["licentie"].startswith("CC0")
    assert set(tool.METADATA["definities"]) == {
        "hoofdinschrijving", "teleenheid", "onderwijslocatie", "onderwijsaanbieder", "arbeidsmarktregio"
    }  # fmt: skip
    assert all(v.strip() for v in tool.METADATA["definities"].values())
    assert "86247NED" in tool.METADATA["definities"]["arbeidsmarktregio"]


def test_toolbeschrijving_en_prompt_noemen_de_telling_en_het_verschil_met_instellingen():
    schema = next(s for s in TOOL_SCHEMAS if s["function"]["name"] == TOOL_GET_MBO_STUDENTEN_LOCATIE)
    assert "hoofdinschrijvingen zonder uitsplitsing naar opleiding" in schema["function"]["description"].lower()
    prompt = (ROOT / "prompts" / "system.md").read_text(encoding="utf-8")
    assert "`get_mbo_studenten_locatie`" in prompt
    assert "tel een locatietelling niet op bij zo'n instellingstotaal" in prompt


# --- grenzen, weigeringen en meldingen -------------------------------------------------------------------------------


def test_te_veel_locaties_alleen_de_eerste_maar_de_sommen_over_alle(monkeypatch):
    monkeypatch.setattr(tool, "MAX_LOCATIES", 2)
    uit = _uit(plaats="Doetinchem")
    assert len(uit["locaties"]) == 2 and uit["weggelaten_locaties"] == 9
    assert uit["totaal_per_jaar"]["2025"]["aantal"] == 7512 and "Niet alle locaties passen" in uit["noot"]


def test_het_resultaat_blijft_binnen_de_grens_van_een_toolresultaat(monkeypatch):
    monkeypatch.setattr(tool, "TOOL_RESULT_MAX_CHARS", 6000)
    tekst = tool.get_mbo_studenten_locatie(plaats="Doetinchem")
    uit = json.loads(tekst)
    assert len(tekst) <= 6000 and uit["weggelaten_locaties"] >= 1 and uit["totaal_per_jaar"]["2025"]["aantal"] == 7512


def test_noot_telling_en_bron_staan_voor_de_locaties():
    sleutels = list(_uit(plaats="Doetinchem"))
    assert sleutels.index("noot") < sleutels.index("telling") < sleutels.index("bron") < sleutels.index("locaties")
    assert sleutels.index("totaal_per_jaar") < sleutels.index("locaties") == len(sleutels) - 1


@pytest.mark.parametrize(
    ("kwargs", "tekst"),
    [
        ({}, "Geef een plaats, gemeente, arbeidsmarktregio of instelling"),
        ({"instelling": "Hogeschool Utrecht"}, "hbo-instelling"),
        ({"instelling": "Onbekend College"}, "Onbekende instelling"),
        ({"gemeente": "Nergenshuizen"}, "Onbekende gemeente"),
        ({"arbeidsmarktregio": "Twente-Noord"}, "Onbekende arbeidsmarktregio"),
        ({"plaats": "Doetinchem", "jaar": 2019}, "Geen bestand voor jaar 2019"),
        ({"plaats": "Doetinchem", "niveau": "opleiding"}, "Onbekend niveau"),
    ],
)
def test_een_onbekend_gebied_jaar_of_een_ho_instelling_is_een_weigering(kwargs, tekst):
    uit = tool.get_mbo_studenten_locatie(**kwargs)
    assert fouten.code(uit) == "bron_weigert" and tekst in uit


def test_een_plaats_zonder_locatie_krijgt_een_melding_zonder_cijfers():
    uit = tool.get_mbo_studenten_locatie(plaats="Lochem")
    assert "Geen mbo-onderwijslocatie" in uit and "peildatum 1 oktober" in uit and fouten.code(uit) is None


def test_een_afwijkend_of_onbereikbaar_bestand_is_een_gecodeerde_fout(monkeypatch):
    def afwijkend():
        raise ml.MboLocatiesAfwijkend("02.-onderwijslocaties-…-2026.csv: onbekende kolommen ['sector']")

    monkeypatch.setattr(tool, "_bron", afwijkend)
    uit = tool.get_mbo_studenten_locatie(plaats="Doetinchem")
    assert fouten.code(uit) == "bron_fout" and "onbekende kolommen" in uit

    def onbereikbaar():
        import httpx

        raise ml.MboLocatiesOnbereikbaar("DUO antwoordde niet") from httpx.ConnectTimeout("te laat")

    monkeypatch.setattr(tool, "_bron", onbereikbaar)
    assert fouten.code(tool.get_mbo_studenten_locatie(plaats="Doetinchem")) == "bron_onbereikbaar"


def test_zonder_bevestigde_licentie_alleen_een_melding_op_playground(monkeypatch):
    monkeypatch.setattr(beschikbaarheid, "LICENTIE_BEVESTIGD", False)
    monkeypatch.setattr(beschikbaarheid.Config, "APP_ENV", "playground")
    assert tool.get_mbo_studenten_locatie(plaats="Doetinchem") == tool.NIET_BESCHIKBAAR
    assert beschikbaarheid.tool(TOOL_GET_MBO_STUDENTEN_LOCATIE) is False
    monkeypatch.setattr(beschikbaarheid.Config, "APP_ENV", "test")
    assert beschikbaarheid.tool(TOOL_GET_MBO_STUDENTEN_LOCATIE) is True


# --- catalogus, brongebruik en broncontrole (M4) -----------------------------------------------------------------------


@pytest.mark.parametrize("spelling", ["duo:mbo-studenten-locatie", "mbo-studenten-locatie"])
def test_de_catalogus_wijst_de_tool_aan_onder_het_bron_id(spelling):
    assert catalog.ophaaltool(spelling) == TOOL_GET_MBO_STUDENTEN_LOCATIE
    assert catalog.eigen_tool("mbo-studenten-locatie") == TOOL_GET_MBO_STUDENTEN_LOCATIE
    details = json.loads(catalog.dataset_details(spelling))
    assert (details["status"], details["via_tool"]) == ("via_tool", TOOL_GET_MBO_STUDENTEN_LOCATIE)


def test_de_bron_staat_niet_bij_de_beoordeelde_ckan_ids_maar_in_de_bron_ping():
    """Geen CKAN-record: niet in BEOORDEELDE_DUO_IDS van de broncontrole, wel een eigen bron-ping (M4)."""
    tekst = (ROOT / "packages/onderwijsbronnen/catalogus/rio/broncontrole.py").read_text(encoding="utf-8")
    beoordeeld = tekst.split("BEOORDEELDE_DUO_IDS: dict[str, str] = {", 1)[1].split("\n}", 1)[0]
    assert "mbo-studenten-locatie" not in beoordeeld and "studenten-mbo-rio" not in beoordeeld
    assert "``duo-mbo-locaties``" in tekst
    assert "duo-mbo-locaties" in {p.id for p in bronping.PINGS}


def test_de_lading_meldt_jaren_en_peildatum_bij_het_brongebruik(monkeypatch):
    monkeypatch.undo()  # de echte `_bron`, met een lader zonder netwerk
    monkeypatch.setattr(tool.ml, "laad", lambda haler: _DATA)
    tool._bron.cache_clear()
    try:
        with brongebruik.verzamel() as gemeld:
            assert tool._bron() is _DATA
    finally:
        tool._bron.cache_clear()
    assert gemeld[0]["dataset"] == "mbo-studenten-locatie" and gemeld[0]["peildatum"] == "1 oktober 2025"
    assert gemeld[0]["editie"] == "2021-2025" and gemeld[0]["versie"] == "21 januari 2026"


def _goed() -> dict:
    return {
        "jaren": list(ml.BEKENDE_JAREN),
        "bestanden": sorted(n.format(jaar=j) for j in ml.BEKENDE_JAREN for n in ml.BESTANDSNAMEN.values()),
        "publicatiedatum": ml.BEKENDE_PUBLICATIEDATUM,
        "peildatums": {ml.BESTANDSNAMEN[ml.LOCATIE].format(jaar=2025): "1 oktober 2025"},
        "verwisseld": list(ml.BEKEND_VERWISSELD),
        "locaties": {"2025": 563},
    }


def test_de_bron_ping_meldt_een_nieuw_jaar_of_een_nieuwe_levering():
    ping = next(p for p in bronping.PINGS if p.id == "duo-mbo-locaties")
    assert ping.bron == "duo"
    assert ping.bewijs(_goed()) is None
    nieuw = {**_goed(), "jaren": [*ml.BEKENDE_JAREN, 2026],
             "bestanden": [*_goed()["bestanden"], ml.BESTANDSNAMEN[ml.LOCATIE].format(jaar=2026)]}  # fmt: skip
    bewijs = str(ping.bewijs(nieuw))
    assert "andere jaren" in bewijs and "nieuwe bestandsnaam" in bewijs and "2026.csv" in bewijs
    assert "nieuwe levering" in str(ping.bewijs({**_goed(), "publicatiedatum": "20 januari 2027"}))
    assert "peildatum niet 1 oktober" in str(ping.bewijs({**_goed(), "peildatums": {"x.csv": "1 januari 2026"}}))
    assert "andere verwisselde jaren" in str(ping.bewijs({**_goed(), "verwisseld": [2021]}))
    assert "te weinig locaties" in str(ping.bewijs({**_goed(), "locaties": {"2025": 12}}))
