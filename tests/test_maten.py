"""get_maat (#188): het model kiest maat en afbakening, de code kiest dataset, bestand en codes.

De bronnen zijn hier fixtures (DUO via `tools.duo._duo.load`, CBS via `tools.cbs.data`); de
catalogus is echt, zodat de bestandskeuze op de gepinde titels staat. Het register is een nep.
"""

import json
from typing import Any
from unittest.mock import patch

import pandas as pd
import pytest

from tools import herlaad, maten, snippet, store
from tools.csv_export import bestandsnaam, export_key
from tools.maten import MATEN, get_maat, plan
from tools.schemas import TOOL_GET_MAAT, TOOL_SCHEMAS

_REGISTER = {
    "hogeschool utrecht": {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"},
    "hu": {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"},
    "universiteit utrecht": {"naam": "Universiteit Utrecht", "sector": "wo", "instellingscode": "21PD"},
    "roc mondriaan": {"naam": "ROC Mondriaan", "sector": "mbo", "instellingscode": "27GZ"},
}


def _ho(dataset: str, kolom: str) -> pd.DataFrame:
    rijen = [
        (2021, "25DW", "Hogeschool Utrecht", "VT", 100),
        (2021, "25DW", "Hogeschool Utrecht", "VT", 200),
        (2021, "25DW", "Hogeschool Utrecht", "DT", 50),
        (2022, "25DW", "Hogeschool Utrecht", "VT", 999),
        (2022, "25DW", "Hogeschool Utrecht", "VT", -1),
        (2021, "99ZZ", "Andere Hogeschool", "VT", 7),
    ]
    kolommen = ["STUDIEJAAR", "INSTELLINGSCODE_ACTUEEL", "INSTELLINGSNAAM_ACTUEEL", "OPLEIDINGSVORM", kolom]
    return pd.DataFrame(rijen, columns=kolommen)


_MBO = pd.DataFrame(
    [
        (2023, "27GZ", "ROC Mondriaan", 1000, 10, 5000, 40),
        (2024, "27GZ", "ROC Mondriaan", 1100, 20, 5100, -1),
        (2024, "25PZ", "Ander ROC", 1, 1, 1, 1),
    ],
    columns=["JAAR", "INSTELLINGSCODE", "INSTELLINGSNAAM", "BBL", "BOLDT", "BOLVT", "EX"],
)
_BESTANDEN = {
    ("p01hoinges", 3): _ho("p01hoinges", "AANTAL_INGESCHREVENEN"),
    ("p03hoinschr", 3): _ho("p03hoinschr", "AANTAL_INSCHRIJVINGEN"),
    ("p02ho1ejrs", 3): _ho("p02ho1ejrs", "AANTAL_EERSTEJAARS_INGESCHREVENEN"),
    ("mbo-studenten-per-instelling", 0): _MBO,
}
_CBS_DEFS = {
    "Onderwijssoort": {"type": "Dimension", "title": "Onderwijssoort"},
    "Opleidingsvorm": {"type": "Dimension", "title": "Opleidingsvorm"},
    "Opleidingsfase": {"type": "Dimension", "title": "Opleidingsfase"},
    "Geslacht": {"type": "Dimension", "title": "Geslacht"},
    "Perioden": {"type": "TimeDimension", "title": "Perioden"},
    "TotaalIngeschrevenen_1": {"type": "Topic", "title": "Totaal ingeschrevenen", "unit": "aantal"},
}
_CBS_RIJ = {
    "Onderwijssoort": "A025294",
    "Opleidingsvorm": "A028666",
    "Opleidingsfase": "A045745",
    "Geslacht": "T001038",
    "Perioden": "2024SJ00",
    "TotaalIngeschrevenen_1": 378490,
}


@pytest.fixture(autouse=True)
def _bronnen():
    def laad(dataset_id, resource):
        return _BESTANDEN[(dataset_id, resource)].copy()

    with (
        patch(
            "tools.maten.instellingen.instellingsprofiel", side_effect=lambda naam: _REGISTER.get(naam.strip().lower())
        ),
        patch("tools.duo._duo.load", side_effect=laad),
        patch("tools.cbs.definitions", return_value=_CBS_DEFS),
        patch("tools.cbs.data", return_value=[_CBS_RIJ]) as cbs_data,
    ):
        yield cbs_data


def _uit(tekst: str) -> dict:
    uit = json.loads(tekst)
    assert "data_key" in uit, uit
    return uit


# --- het plan: geen gok --------------------------------------------------------------------------


def test_tellingen_komen_als_hele_getallen_terug():
    """#631: na het maskeren van -1 is een kolom float en stond 4507.0 in het antwoord van get_maat."""
    mbo = _uit(get_maat("mbo_studenten_instelling", "ROC Mondriaan"))
    for rij in mbo["rijen"]:
        for kolom, waarde in rij.items():
            if kolom != "JAAR" and waarde is not None:
                assert isinstance(waarde, int), (kolom, waarde)
    assert [r["AANTAL"] for r in mbo["rijen"]] == [6050, 6220]


@pytest.mark.parametrize(
    ("args", "tekst"),
    [
        ({"maat": "studenten"}, "Onbekende maat"),
        ({"maat": "ingeschreven_personen_ho"}, "Geef voor ingeschreven_personen_ho de instelling"),
        ({"maat": "ingeschreven_personen_ho", "instelling": "Hogeschool Nergens"}, "Onbekende instelling"),
        ({"maat": "ingeschreven_personen_ho", "instelling": "HU", "vorm": "bol"}, "past niet bij"),
        ({"maat": "ingeschreven_personen_ho", "instelling": "HU", "schooljaren": ["ooit"]}, "niet begrepen"),
        ({"maat": "deelnemers_ho_landelijk"}, "Geef voor deelnemers_ho_landelijk de sector"),
        ({"maat": "ingeschreven_personen_ho", "instelling": "ROC Mondriaan"}, "is een mbo-instelling"),
        ({"maat": "mbo_studenten_instelling", "instelling": "HU"}, "is een hbo-instelling"),
    ],
)
def test_een_fout_in_maat_of_afbakening_is_een_melding_geen_gok(args: dict[str, Any], tekst):
    uitkomst = plan(**args)
    assert isinstance(uitkomst, str) and tekst in uitkomst
    assert tekst in get_maat(**args)


def test_het_plan_kiest_het_opleidingsvormbestand_per_sector_en_vertaalt_vorm_en_schooljaar():
    hbo = plan("ingeschreven_personen_ho", "Hogeschool Utrecht", vorm="voltijd", schooljaren=["2022/23", "2021"])
    assert isinstance(hbo, maten.Plan)
    assert (hbo.bestand, hbo.sector, hbo.jaren) == (3, "hbo", (2021, 2022))
    assert maten.filters(hbo) == {"INSTELLINGSCODE_ACTUEEL": "25DW", "OPLEIDINGSVORM": "VT", "STUDIEJAAR": [2021, 2022]}
    assert maten.aggregate(hbo) == {"AANTAL_INGESCHREVENEN": "sum"}
    wo = plan("eerstejaars_ho", "Universiteit Utrecht")
    assert isinstance(wo, maten.Plan) and (wo.bestand, wo.vorm, wo.jaren) == (4, "alle", ())
    assert maten.filters(wo) == {"INSTELLINGSCODE_ACTUEEL": "21PD"}


def test_eerstejaars_ho_noemt_de_soorten_opleiding_die_meetellen():
    """Het model zag niet welke graden p02ho1ejrs telt en zei dat de telling niet naar bachelor splitst."""
    tekst = MATEN["eerstejaars_ho"].teldefinitie
    assert "wo: alleen bachelor" in tekst
    assert "hbo: bachelor en associate degree" in tekst and "geen hbo-masters" in tekst
    assert _uit(get_maat("eerstejaars_ho", "Hogeschool Utrecht"))["teldefinitie"] == tekst


def test_het_cbs_plan_pint_elke_dimensie_op_een_vaste_code():
    p = plan("deelnemers_ho_landelijk", sector="wo", vorm="deeltijd", schooljaren=["2024/25"])
    assert isinstance(p, maten.Plan)
    assert maten.selectie(p) == {
        "dimensies": {
            "Onderwijssoort": "A025297",
            "Opleidingsvorm": "A028667",
            "Opleidingsfase": "A045745",
            "Geslacht": "T001038",
        },
        "periode": ["2024/25"],
        "onderwerpen": ["TotaalIngeschrevenen_1"],
        "sector": "wo",
    }


def test_schema_en_recepten_zeggen_hetzelfde():
    schema = next(s for s in TOOL_SCHEMAS if s["function"]["name"] == TOOL_GET_MAAT)["function"]["parameters"]
    assert schema["properties"]["maat"]["enum"] == list(MATEN)
    alle_vormen = {v for r in MATEN.values() for v in maten.vormen(r)}
    assert set(schema["properties"]["vorm"]["enum"]) == alle_vormen


# --- de uitvoering: dezelfde tools, één rij per studiejaar ---------------------------------------


def test_personen_hu_voltijd_per_studiejaar_met_de_onderdrukte_cel_als_ondergrens():
    uit = _uit(get_maat("ingeschreven_personen_ho", "Hogeschool Utrecht", vorm="voltijd"))
    assert uit["data_key"].startswith("duo:p01hoinges:3:")
    assert {r["STUDIEJAAR"]: r["AANTAL_INGESCHREVENEN"] for r in uit["rijen"]} == {2021: 300, 2022: 999}
    assert uit["maat"] == "ingeschreven_personen_ho" and uit["teldefinitie"].startswith("personen")
    assert uit["instelling"] == _REGISTER["hogeschool utrecht"] and uit["vorm"] == "voltijd"
    assert (uit["periodekolom"], uit["waardekolom"], uit["totaal_rijen"]) == ("STUDIEJAAR", "AANTAL_INGESCHREVENEN", 2)
    assert uit["recept"]["bestand"] == 3 and uit["recept"]["filters"]["OPLEIDINGSVORM"] == "VT"
    assert any("-1" in regel or "onderdrukt" in regel.lower() for regel in uit["databewerking"])
    known = store.meta(uit["data_key"])
    assert known is not None and known.afgeleid_van == "duo:p01hoinges:3"


def test_de_publicatieregel_status_van_get_duo_data_gaat_mee_naar_get_maat():
    """#1092: het bestand heeft -1-cellen en geen 4-cellen, dus de regel '1-4 als 4' uit de beschrijving botst met de
    data. get_duo_data zegt dat (`publicatieregel_status: conflict`); get_maat gaf de regel door zonder die status."""
    from tools.duo import get_duo_data

    geladen = json.loads(get_duo_data("p01hoinges", 3))
    assert geladen["publicatieregels"] and geladen["publicatieregel_status"] == "conflict"
    assert geladen["publicatieregel_waargenomen"]["cellen_met_4"] == 0
    assert geladen["publicatieregel_waargenomen"]["cellen_min_een"] > 0

    uit = _uit(get_maat("ingeschreven_personen_ho", "Hogeschool Utrecht"))

    assert uit["publicatieregels"] == geladen["publicatieregels"]
    for veld in ("publicatieregel_status", "publicatieregel_melding"):
        assert uit[veld] == geladen[veld], veld
    # Het profiel telt het hele bestand: in get_maat heet het aantal -1-cellen naar die reikwijdte (#1588).
    assert uit["publicatieregel_waargenomen"] == maten.hele_bestand(geladen["publicatieregel_waargenomen"])
    assert "geen 4-cellen maar wel -1-cellen" in uit["publicatieregel_melding"]


def test_het_aantal_min_een_cellen_van_het_hele_bestand_is_geen_getal_van_de_selectie():
    """#1588: het bestand heeft een -1 (HU 2022), de selectie (HU 2021/22) niet. get_maat gaf `cellen_min_een` van het
    hele bestand door, en het model schreef: "het bestand bevat 78 onderdrukte cellen, het totaal is mogelijk te laag".
    """
    uit = _uit(get_maat("ingeschreven_personen_ho", "Hogeschool Utrecht", schooljaren=["2021/22"]))

    waargenomen = uit["publicatieregel_waargenomen"]
    assert "cellen_min_een" not in waargenomen
    assert waargenomen["cellen_min_een_hele_bestand"] == 1
    assert "hele bestand, alle instellingen en jaren, niet deze selectie" in waargenomen["reikwijdte"]
    assert uit["databewerking"] == ["geen ondergrens (0 onderdrukte cellen in de selectie)"]
    # De conflictmelding over de publicatieregel blijft.
    assert uit["publicatieregel_status"] == "conflict" and "-1" in uit["publicatieregel_melding"]


def test_een_selectie_met_een_onderdrukte_cel_houdt_de_ondergrensregel():
    """#1588: valt de -1 wel in de selectie (HU 2022/23), dan blijft de ondergrensregel van `databewerking` staan."""
    uit = _uit(get_maat("ingeschreven_personen_ho", "Hogeschool Utrecht", schooljaren=["2022/23"]))

    assert any("ondergrens" in regel and "geen ondergrens" not in regel for regel in uit["databewerking"])
    assert "cellen_min_een" not in uit["publicatieregel_waargenomen"]


def test_alle_vormen_telt_voltijd_en_deeltijd_samen_en_een_gevraagd_jaar_zonder_data_staat_erbij():
    uit = _uit(get_maat("ingeschreven_personen_ho", "HU", schooljaren=["2021/22", "2030/31"]))
    assert [r["AANTAL_INGESCHREVENEN"] for r in uit["rijen"]] == [350]
    assert uit["ontbrekende_schooljaren"] == ["2030/31"]
    assert "OPLEIDINGSVORM" not in uit["recept"]["filters"]


def test_inschrijvingen_zeggen_dat_het_geen_personen_zijn():
    uit = _uit(get_maat("inschrijvingen_ho", "Hogeschool Utrecht", vorm="voltijd", schooljaren=["2021/22"]))
    assert uit["rijen"] == [{"STUDIEJAAR": 2021, "STUDIEJAAR_LABEL": "2021/2022", "AANTAL_INSCHRIJVINGEN": 300}]
    assert "inschrijvingen" in uit["noot"] and "ingeschreven_personen_ho" in uit["noot"]


def test_mbo_telt_de_leerwegkolommen_van_de_vorm_op_als_aantal():
    bol = _uit(get_maat("mbo_studenten_instelling", "ROC Mondriaan", vorm="bol"))
    assert {r["JAAR"]: r["AANTAL"] for r in bol["rijen"]} == {2023: 5010, 2024: 5120}
    assert bol["data_key"].endswith(":mbo_studenten_instelling") and bol["waardekolom"] == "AANTAL"
    alle = _uit(get_maat("mbo_studenten_instelling", "ROC Mondriaan"))
    assert {r["JAAR"]: r["AANTAL"] for r in alle["rijen"]} == {2023: 6050, 2024: 6220}  # 2024: EX is -1, telt niet
    known = store.meta(alle["data_key"])
    assert known is not None and known.stap is not None and "AANTAL = BBL + BOLDT + BOLVT + EX" in known.stap


def test_een_mbo_instelling_zonder_rij_in_de_selectie_krijgt_geen_rijen_van_het_hele_bestand(monkeypatch):
    """Ander ROC staat alleen in 2024 in het bestand. Bij een lege selectie geeft query_data de key van het hele bestand
    terug; het totaal over de leerwegen kwam daar ook overheen, met de rijen van ROC Mondriaan als reeks (#1248)."""
    monkeypatch.setitem(_REGISTER, "ander roc", {"naam": "Ander ROC", "sector": "mbo", "instellingscode": "25PZ"})

    uit = _uit(get_maat("mbo_studenten_instelling", "Ander ROC", schooljaren=["2023/24"]))

    assert uit["rijen"] == []
    assert uit["ontbrekende_schooljaren"] == ["2023/24"]
    assert [r["AANTAL"] for r in _uit(get_maat("mbo_studenten_instelling", "Ander ROC"))["rijen"]] == [4]


# --- een mbo-instelling met meer codes (#1069) ------------------------------------------------------------------------
# Curio staat in DUO onder 21CY en 25LX. Het register houdt 21CY als instellingscode (adres en regio) en beide onder
# instellingscodes; get_maat telt over beide, zoals het dashboard Mijn instelling (#923).
_CURIO = {"naam": "Curio", "sector": "mbo", "instellingscode": "21CY", "instellingscodes": ["21CY", "25LX"]}
_MBO_CURIO = pd.DataFrame(
    [
        (2023, "21CY", "Curio", 10, 0, 100, 5),
        (2023, "25LX", "Curio", 200, 0, 1000, 20),
        (2024, "21CY", "Curio", 11, 0, 110, 6),
        (2024, "25LX", "Curio", 210, 1, 1100, 30),
    ],
    columns=_MBO.columns,
)


@pytest.fixture
def _curio(monkeypatch):
    for sleutel in ("curio", "21cy", "25lx"):
        monkeypatch.setitem(_REGISTER, sleutel, _CURIO)
    monkeypatch.setitem(_BESTANDEN, ("mbo-studenten-per-instelling", 0), pd.concat([_MBO, _MBO_CURIO]))


@pytest.mark.usefixtures("_curio")
@pytest.mark.parametrize("instelling", ["Curio", "21CY", "25LX"])
def test_een_mbo_instelling_met_twee_codes_telt_over_beide_codes(instelling):
    # 2023: 21CY 10 + 0 + 100 + 5 = 115, 25LX 200 + 0 + 1000 + 20 = 1220; 2024: 21CY 127, 25LX 1341.
    alle = _uit(get_maat("mbo_studenten_instelling", instelling))
    assert {r["JAAR"]: r["AANTAL"] for r in alle["rijen"]} == {2023: 115 + 1220, 2024: 127 + 1341}
    assert alle["recept"]["filters"] == {"INSTELLINGSCODE": ["21CY", "25LX"]}
    assert alle["instelling"]["instellingscode"] == "21CY"
    bbl = _uit(get_maat("mbo_studenten_instelling", instelling, vorm="bbl", schooljaren=["2024/25"]))
    assert [r["AANTAL"] for r in bbl["rijen"]] == [11 + 210]
    assert bbl["recept"]["filters"] == {"INSTELLINGSCODE": ["21CY", "25LX"], "JAAR": [2024]}


@pytest.mark.usefixtures("_curio")
def test_een_instelling_met_een_code_houdt_de_code_als_filter():
    p = plan("mbo_studenten_instelling", "ROC Mondriaan")
    assert isinstance(p, maten.Plan) and maten.filters(p) == {"INSTELLINGSCODE": "27GZ"}
    curio = plan("mbo_studenten_instelling", "Curio")
    assert isinstance(curio, maten.Plan) and maten.filters(curio) == {"INSTELLINGSCODE": ["21CY", "25LX"]}


@pytest.mark.usefixtures("_curio")
def test_de_snippet_van_een_instelling_met_twee_codes_filtert_op_beide():
    script = snippet.generate("get_maat", {"maat": "mbo_studenten_instelling", "instelling": "Curio"})
    assert script is not None and "['21cy', '25lx']" in script


def test_landelijk_cbs_met_vaste_codes(_bronnen):
    uit = _uit(get_maat("deelnemers_ho_landelijk", sector="hbo", vorm="voltijd", schooljaren=["2024/25"]))
    params = _bronnen.call_args.kwargs
    for code in ("A025294", "A028666", "A045745", "T001038", "2024SJ00"):
        assert code in params["$filter"]
    assert uit["rijen"][0]["TotaalIngeschrevenen_1"] == 378490 and uit["rijen"][0]["Perioden"] == "2024SJ00"
    assert uit["sector"] == "hbo" and uit["waardekolom"] == "TotaalIngeschrevenen_1"
    assert uit["recept"]["selectie"]["dimensies"]["Onderwijssoort"] == "A025294"


# --- herladen en snippet: het recept is de herkomst --------------------------------------------


def test_een_key_uit_get_maat_komt_na_een_herstart_terug_door_het_recept():
    args: dict[str, Any] = {"maat": "ingeschreven_personen_ho", "instelling": "HU", "vorm": "voltijd"}
    key = _uit(get_maat(**args))["data_key"]
    recept = herlaad.recept(key, {"name": "get_maat", "arguments": args})
    known = store.meta(key)
    assert known is not None
    assert recept == {"afgeleid_van": "duo:p01hoinges:3", "tool": "get_maat", "args": args, "stap": known.stap}
    store.clear()
    uitkomst = herlaad.herlaad(key, recept)
    assert uitkomst.gelukt and store.get(key) is not None
    mbo = _uit(get_maat("mbo_studenten_instelling", "ROC Mondriaan"))["data_key"]
    store.clear()
    assert herlaad.herlaad(
        mbo, {"tool": "get_maat", "args": {"maat": "mbo_studenten_instelling", "instelling": "ROC Mondriaan"}}
    ).gelukt


def test_de_snippet_is_het_recept_als_script():
    duo_script = snippet.generate(
        "get_maat",
        {"maat": "ingeschreven_personen_ho", "instelling": "HU", "vorm": "voltijd", "schooljaren": ["2021/22"]},
    )
    assert duo_script is not None
    assert 'duo.load("p01hoinges", 3)' in duo_script and "'25dw'" in duo_script and "'vt'" in duo_script
    assert "groupby(group_by" in duo_script and "'STUDIEJAAR'" in duo_script
    mbo_script = snippet.generate(
        "get_maat", {"maat": "mbo_studenten_instelling", "instelling": "ROC Mondriaan", "vorm": "bol"}
    )
    assert mbo_script is not None and "['BOLVT', 'BOLDT']" in mbo_script
    cbs_script = snippet.generate("get_maat", {"maat": "deelnemers_ho_landelijk", "sector": "hbo", "vorm": "voltijd"})
    assert cbs_script is not None and "85423NED" in cbs_script and "A028666" in cbs_script
    assert snippet.generate("get_maat", {"maat": "x"}) == "# Onbekende maat 'x'. Kies uit: " + ", ".join(MATEN) + "."


# --- de tabel achter het antwoord is te downloaden (#538) -----------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        {"maat": "ingeschreven_personen_ho", "instelling": "Hogeschool Utrecht", "vorm": "voltijd"},
        {"maat": "mbo_studenten_instelling", "instelling": "ROC Mondriaan"},  # eigen key met het totaal
    ],
)
def test_de_uitkomst_van_get_maat_is_exporteerbaar_met_recept(args):
    """Zonder export_key geen CSV-knop; zonder recept geeft de route na een herstart 404."""
    uit = _uit(get_maat(**args))
    key = export_key(TOOL_GET_MAAT, json.dumps(uit))
    assert key is not None
    assert key == uit["data_key"]
    dataset = uit["data_key"].split(":")[1]
    # <titel>_<dataset-id>_<wat de maat van haar ouder onderscheidt>.csv (#533, #1120)
    assert f"_{dataset.replace('-', '_')}_" in bestandsnaam(key)
    recept = herlaad.recept(key, {"name": TOOL_GET_MAAT, "arguments": args})
    assert recept is not None and recept["tool"] == TOOL_GET_MAAT
