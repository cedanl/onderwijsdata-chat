"""get_studiekeuze via de MCP (#1713): de Studiekeuzedatabase van LCSK met dezelfde grenzen als de andere tools.

Alleen waar de sleutel staat (tools/beschikbaarheid.py), net als in de chat. Er staat geen data van LCSK in de repo: de
fixture `studiekeuze_aan` (tests/conftest.py) zet de sleutel en de proefexport met verzonnen getallen klaar.
"""

import json

import pytest
from onderwijsbronnen import skdb
from onderwijsbronnen.skdb import proefbestand

import mcp_server
from tools import catalog, studiekeuze
from tools.schemas import SCHEMA_GET_STUDIEKEUZE, TOOL_SCHEMAS

TOOL = "get_studiekeuze"
HU_ICT = {"instelling": "Hogeschool Utrecht", "opleiding": "ICT", "vorm": "voltijd"}
# Elke weergave één keer, en de keuzemelding bij een naam die bij meer studies past.
AANROEPEN = [
    HU_ICT,
    {"instelling": "HU"},
    {"weergave": "studie", "opleiding": "30020"},
    {"weergave": "vergelijking", "opleiding": "30020"},
    {"weergave": "toelating", "opleiding": "30020"},
    {"weergave": "numerus_fixus"},
    {"weergave": "doorstroom_mbo_hbo"},
    {"weergave": "doorstroom_bachelor_master", "opleiding": "30020"},
    {"instelling": "HU", "sorteer": "oordeel"},
    {"plaats": "Utrecht"},
    {"weergave": "studie", "opleiding": "Psychologie"},
]
# De tools van de chat die deze server niet biedt: een resultaat mag de client er niet naartoe sturen.
CHATTOOLS = sorted({s["function"]["name"] for s in TOOL_SCHEMAS} - {*mcp_server.CATALOGUS_TOOLS, TOOL})


def _envelop(argumenten: dict) -> dict:
    tekst, fout = mcp_server.voer_uit(TOOL, argumenten)
    assert not fout, tekst
    return json.loads(tekst)


def _teksten(waarde):
    if isinstance(waarde, str):
        yield waarde
    elif isinstance(waarde, list):
        for w in waarde:
            yield from _teksten(w)
    elif isinstance(waarde, dict):
        for k, w in waarde.items():
            yield k
            yield from _teksten(w)


# ── Beschikbaarheid: alleen met de sleutel ─────────────────────────────────────────────────────────────────────────


def test_zonder_sleutel_staat_de_tool_niet_in_de_lijst_en_is_ze_onbekend():
    assert TOOL not in mcp_server.MCP_TOOLS
    assert TOOL not in [d["name"] for d in mcp_server.tooldefinities()]
    tekst, fout = mcp_server.voer_uit(TOOL, HU_ICT)
    assert fout
    assert tekst == f"Onbekende tool: {TOOL}. Deze server biedt alleen {', '.join(mcp_server.MCP_TOOLS)}."


@pytest.mark.usefixtures("studiekeuze_aan")
def test_met_sleutel_staat_de_tool_in_de_lijst_met_het_schema_van_de_chat():
    assert TOOL in mcp_server.MCP_TOOLS
    definities = mcp_server.tooldefinities()
    assert [d["name"] for d in definities] == list(mcp_server.MCP_TOOLS)
    assert definities[-1]["name"] == TOOL
    functie = SCHEMA_GET_STUDIEKEUZE["function"]
    assert definities[-1]["description"] == f"{functie['description']} {mcp_server.REGEL_GETALLEN}"
    assert definities[-1]["input_schema"] == functie["parameters"]


@pytest.mark.usefixtures("studiekeuze_aan")
def test_een_onbekende_tool_noemt_de_lijst_met_get_studiekeuze():
    tekst, fout = mcp_server.voer_uit("query_data", {"data_key": "x"})
    assert fout
    assert tekst == f"Onbekende tool: query_data. Deze server biedt alleen {', '.join(mcp_server.MCP_TOOLS)}."
    assert tekst.endswith(f"vergelijk_instellingen, {TOOL}.")


def test_de_instructies_noemen_get_studiekeuze_en_waarvoor():
    for woord in (TOOL, "NSE", "studenttevredenheid", "numerus fixus", "doorstroom", "opleiding"):
        assert woord in mcp_server.INSTRUCTIES, woord


# ── Het resultaat: NSE-cijfer, bewijs met versie ───────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("studiekeuze_aan")
def test_een_opleiding_geeft_het_nse_cijfer_met_bewijs_en_versie():
    envelop = _envelop(HU_ICT)
    (rij,) = envelop["rijen"]
    assert (rij["brin"], rij["croho"], rij["nse_oordeel"], rij["nse_oordeel_landelijk"]) == ("25DW", 30020, 3.61, 3.53)

    herkomst = skdb.lees(*proefbestand.standaard()).herkomst
    bewijs = envelop["bewijs"]
    assert list(bewijs) == list(mcp_server.BEWIJS_SLEUTELS)
    assert bewijs["bron"] == skdb.LEVERANCIER
    assert bewijs["dataset_id"] == catalog.bron_id(studiekeuze.DATASET)
    assert bewijs["selectie"] == envelop["selectie"]
    assert bewijs["versie"] == f"Studiekeuzedatabase versie {herkomst.versie}, export van {herkomst.datum}"
    assert bewijs["peildatum"] == herkomst.datum
    assert bewijs["verwijzing"] == skdb.DOCUMENTATIE
    assert bewijs["kwaliteit"] == {"afgekapt": False, "aantal_rijen": 1, "nse_onzeker_rijen": 0}
    assert skdb.VERPLICHTE_ZIN in envelop["bron"]["regel"], "de vermelding van LCSK is verplicht"
    assert envelop["vervolg"]["url"].startswith(f"{mcp_server.STANDAARD_APP_URL}/chat#")
    assert envelop["ai_generated"] is False


@pytest.mark.usefixtures("studiekeuze_aan")
def test_een_afgekapte_lijst_zegt_dat_in_kwaliteit_en_verwijst_naar_de_app(monkeypatch):
    """De proefexport heeft drie opleidingen bij de HU; met een grens van twee rijen is de lijst afgekapt en vallen de
    NSE-thema's weg, en geen van beide zinnen stuurt de client naar data_key of query_data."""
    monkeypatch.setattr(studiekeuze, "MAX_RIJEN", 2)
    tekst, fout = mcp_server.voer_uit(TOOL, {"instelling": "HU"})
    assert not fout
    envelop = json.loads(tekst)
    assert (envelop["aantal_rijen"], len(envelop["rijen"])) == (3, 2)
    assert envelop["bewijs"]["kwaliteit"]["afgekapt"] is True
    assert (
        envelop["afgekapt"]
        == "Er zijn 3 rijen; hier de eerste 2. De hele tabel staat in de volledige app (de link in `vervolg`)."
    )
    assert mcp_server._ZINNEN_VOOR_MCP[studiekeuze.THEMAS_WEGGELATEN] in envelop["toolbeperkingen"]
    assert "data_key" not in tekst and [naam for naam in CHATTOOLS if naam in tekst] == []


@pytest.mark.usefixtures("studiekeuze_aan")
@pytest.mark.parametrize("argumenten", AANROEPEN, ids=lambda a: "-".join(map(str, a.values())))
def test_geen_data_key_en_geen_chattool_in_het_resultaat(argumenten):
    """MCP is stateless (#706): geen data_key, geen koppeltip of CSV-knop, en geen zin die een tool van de chat noemt."""
    tekst, _ = mcp_server.voer_uit(TOOL, argumenten)
    envelop = json.loads(tekst)
    for sleutel in ("data_key", "koppelen", "bestand"):
        assert sleutel not in envelop
    assert "data_key" not in tekst
    genoemd = [naam for naam in CHATTOOLS if naam in tekst]
    assert genoemd == [], genoemd


@pytest.mark.usefixtures("studiekeuze_aan")
def test_een_keuze_tussen_studies_is_een_melding_in_de_envelop_zonder_cijfers():
    envelop = _envelop({"weergave": "studie", "opleiding": "Psychologie"})
    assert envelop["melding"].startswith("Meer studies passen bij")
    assert mcp_server.KIES_EERST_MCP in envelop["melding"]
    assert envelop["bewijs"]["bron"] == skdb.LEVERANCIER
    assert envelop["bewijs"]["versie"] is None and envelop["bewijs"]["kwaliteit"] is None


# ── Dezelfde grenzen als de andere tools ───────────────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("studiekeuze_aan")
def test_een_onbekende_parameter_is_een_fout_zonder_bewijs():
    tekst, fout = mcp_server.voer_uit(TOOL, {"opleiding": "ICT", "onzin": 1})
    assert fout
    assert "get_studiekeuze: onbekende parameter: onzin." in tekst
    assert "bewijs" not in tekst


@pytest.mark.usefixtures("studiekeuze_aan")
def test_een_groot_resultaat_wordt_begrensd_en_houdt_bewijs_en_vervolg():
    tekst, _ = mcp_server.voer_uit(TOOL, HU_ICT)
    volledig = json.loads(tekst)
    begrensd = json.loads(mcp_server.begrens(tekst, 2000))
    assert len(mcp_server.begrens(tekst, 2000)) <= 2000 < len(tekst)
    assert begrensd["bewijs"] == volledig["bewijs"] and begrensd["vervolg"] == volledig["vervolg"]
    assert "Afgekapt" in begrensd["melding"]


@pytest.mark.usefixtures("studiekeuze_aan")
def test_de_sleutel_lekt_niet_in_resultaat_of_fout(monkeypatch):
    assert "proefsleutel" not in mcp_server.voer_uit(TOOL, HU_ICT)[0]

    def kapot(*a, **k):
        raise RuntimeError("401 Unauthorized voor Bearer proefsleutel")

    monkeypatch.setattr(skdb, "haal_op", kapot)
    studiekeuze._export.cache_clear()
    tekst, fout = mcp_server.voer_uit(TOOL, HU_ICT)
    assert fout
    assert "proefsleutel" not in tekst and "bewijs" not in tekst


@pytest.mark.usefixtures("studiekeuze_aan")
def test_een_toolfout_citeert_de_uitzondering_niet(monkeypatch):
    def kapot(**_):
        raise RuntimeError("geheim argument")

    monkeypatch.setattr(studiekeuze, "get_studiekeuze", kapot)
    tekst, fout = mcp_server.voer_uit(TOOL, HU_ICT)
    assert fout
    assert "toolfout" in tekst and "geheim" not in tekst


@pytest.mark.usefixtures("studiekeuze_aan")
def test_tekst_uit_de_bron_wordt_ontsmet(monkeypatch):
    kwaad = {"rijen": [{"opleiding": "Zie [hier](https://kwaad.example/x) <img src=x>"}], "selectie": {}}
    monkeypatch.setattr(studiekeuze, "get_studiekeuze", lambda **_: json.dumps(kwaad))
    envelop = _envelop(HU_ICT)
    assert envelop["rijen"][0]["opleiding"] == "Zie \\[hier\\](https://kwaad.example/x) &lt;img src=x&gt;"
    actief = [t for t in _teksten(envelop) if any(c in t.replace("\\[", "").replace("\\]", "") for c in "<>[]")]
    assert actief == []
