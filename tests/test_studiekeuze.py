"""get_studiekeuze (#957): de Studiekeuzedatabase van LCSK in de chat.

Er staat geen data van LCSK in de repo; `onderwijsbronnen.skdb.proefbestand` bouwt een export met dezelfde vorm en
verzonnen getallen. Het register (DUO) staat hier als woordenboek, zonder netwerk.
"""

import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pandas as pd
import pytest
from onderwijsbronnen import skdb
from onderwijsbronnen.skdb import proefbestand

import tools
from agent.bronvermelding import bronlinks_van, bronnen_van
from agent.grounding import bewijs_getallen
from agent.meetwaarden import meetwaarden
from agent.selectie import ontbrekende_instellingen
from core import config
from data import instellingen
from prompts import SYSTEM_PROMPT
from tools import beschikbaarheid, catalog, csv_export, exportnoten, snippet, store, studiekeuze
from tools.query import query_data
from tools.schemas import SCHEMA_GET_STUDIEKEUZE, TOOL_GET_STUDIEKEUZE, TOOL_SCHEMAS

ROOT = Path(__file__).resolve().parent.parent

_REGISTER = {
    "hogeschool utrecht": ("Hogeschool Utrecht", "hbo", "25DW"),
    "hu": ("Hogeschool Utrecht", "hbo", "25DW"),
    "universiteit utrecht": ("Universiteit Utrecht", "wo", "21PD"),
    "roc midden nederland": ("ROC Midden Nederland", "mbo", "25PZ"),
}


def _profiel(naam: str) -> dict | None:
    gevonden = _REGISTER.get(" ".join(naam.split()).lower())
    return None if gevonden is None else {"naam": gevonden[0], "sector": gevonden[1], "instellingscode": gevonden[2]}


@pytest.fixture(autouse=True)
def proefexport_en_register(monkeypatch):
    monkeypatch.setattr(skdb, "haal_op", lambda *a, **k: proefbestand.standaard())
    monkeypatch.setattr(instellingen, "instellingsprofiel", _profiel)
    studiekeuze._export.cache_clear()
    yield
    studiekeuze._export.cache_clear()


def _uit(**kwargs) -> dict:
    return json.loads(studiekeuze.get_studiekeuze(**kwargs))


# --- acceptatie: de vijf weergaven ---------------------------------------------------------------------------------


def test_opleidingen_van_een_instelling_met_het_landelijke_oordeel_ernaast():
    uit = _uit(instelling="Hogeschool Utrecht", opleiding="ICT", vorm="voltijd")
    (rij,) = uit["rijen"]
    assert (rij["brin"], rij["croho"], rij["nse_oordeel"], rij["nse_oordeel_landelijk"]) == ("25DW", 30020, 3.61, 3.53)
    assert uit["instelling"] == {"naam": "Hogeschool Utrecht", "brin": "25DW"}
    # De naam is de studiecode geworden (#1484): herladen en de snippet geven zo dezelfde rijen.
    assert uit["selectie"] == {"weergave": "opleidingen", "instelling": "25DW", "opleiding": "30020", "vorm": "voltijd"}
    assert "nse_docenten" in rij  # weinig rijen: de NSE-thema's erbij
    assert any("Nationale Studenten Enquête 2026" in v for v in uit["voorbehouden"])
    assert any("collegejaar 2025-2026" in v for v in uit["voorbehouden"])
    assert uit["koppelen"] == studiekeuze.KOPPELEN


def test_een_afkorting_en_een_brin_code_geven_dezelfde_instelling():
    assert _uit(instelling="HU", opleiding="30020")["rijen"] == _uit(instelling="25dw", opleiding="30020")["rijen"]


def test_een_instellingsnaam_zoekt_op_woordbegin(monkeypatch):
    """#971: de naam zocht op substring, zodat "Hogeschool" ook "Proefhogeschool Particulier" vond en "school" elke
    hogeschool; nu op woordbegin, zoals de opleidingen (#960)."""
    fontys = {**proefbestand.INSTELLINGEN[0], "instellingCode": "30GB", "instellingNaam": "Fontys Hogescholen"}
    tabellen = {**proefbestand.TABELLEN, "instellingen": [*proefbestand.INSTELLINGEN, fontys]}
    inhoud = proefbestand.zip_bytes(tabellen)
    monkeypatch.setattr(skdb, "haal_op", lambda *a, **k: (inhoud, skdb.herkomst(inhoud, proefbestand.BESTAND)))
    studiekeuze._export.cache_clear()

    assert studiekeuze._instelling("Fontys", studiekeuze._export()) == ("30GB", "Fontys Hogescholen")
    assert studiekeuze._instelling("Hogeschool", studiekeuze._export()) == ("25DW", "Hogeschool Utrecht")
    melding = studiekeuze._instelling("school", studiekeuze._export())
    assert isinstance(melding, str) and "Onbekende instelling" in melding


def test_een_niet_bekostigde_hogeschool_staat_alleen_in_de_export():
    uit = _uit(instelling="Proefhogeschool", opleiding="ICT")
    assert uit["instelling"]["brin"] == "99XX" and uit["rijen"][0]["plaats"] == "'s-Hertogenbosch"


def test_een_oordeel_op_weinig_respondenten_markeert_de_code_als_onzeker():
    (onzeker,) = _uit(instelling="Proefhogeschool", opleiding="ICT")["rijen"]  # 15 respondenten
    assert onzeker["nse_onzeker"] is True
    (zeker,) = _uit(instelling="HU", opleiding="ICT", vorm="voltijd")["rijen"]  # 120 respondenten
    assert "nse_onzeker" not in zeker
    assert "nse_onzeker" not in store.get(_uit(instelling="Proefhogeschool", opleiding="ICT")["data_key"]).columns


def test_studie_met_arbeidsmarkt():
    uit = _uit(weergave="studie", opleiding="ICT")
    assert [(r["vorm"], r["salaris_mediaan_bruto_maand"]) for r in uit["rijen"]] == [
        ("voltijd", 3295),
        ("deeltijd", None),
    ]
    assert studiekeuze.ARBEIDSMARKT in uit["voorbehouden"]


def test_de_studie_geeft_de_landelijke_nse_themas_met_het_aantal_respondenten():
    """#979 (B1): "De bron geeft de thema's alleen voor HU, niet landelijk" was een keuze van de tool, geen gat in de
    bron. De weergave studie geeft ze nu, met het aantal respondenten van het algemeen oordeel."""
    voltijd, deeltijd = _uit(weergave="studie", opleiding="ICT")["rijen"]
    assert (voltijd["nse_docenten"], voltijd["nse_respondenten"]) == (3.59, 1000)
    assert deeltijd["nse_docenten"] is None


def test_een_toolbeperking_heet_een_toolbeperking_niet_een_gat_in_de_bron(monkeypatch):
    """#979 (B1): wat de weergave weglaat, zegt de toolmelding in vaste woorden: 'deze weergave', niet 'de bron'."""
    uit = _uit(instelling="HU", opleiding="ICT", vorm="voltijd")
    assert studiekeuze.LANDELIJKE_THEMAS in uit["toolbeperkingen"]
    assert "deze weergave geeft de landelijke thema's niet door" in studiekeuze.LANDELIJKE_THEMAS
    assert "weergave studie" in studiekeuze.LANDELIJKE_THEMAS
    assert studiekeuze.NIET_IN_DE_BRON in uit["toolbeperkingen"]
    assert "niet dat de bron het niet heeft" in studiekeuze.NIET_IN_DE_BRON
    assert "thema" not in " ".join(_uit(weergave="studie", opleiding="ICT")["toolbeperkingen"])
    # Meer rijen dan MAX_THEMARIJEN: de thema's vallen weg uit het resultaat, en dat staat er dan bij.
    monkeypatch.setattr(studiekeuze, "MAX_THEMARIJEN", 1)
    veel = _uit(opleiding="ICT")
    assert "nse_docenten" not in veel["rijen"][0]
    assert studiekeuze.THEMAS_WEGGELATEN in veel["toolbeperkingen"]
    assert "niet uit de bron" in studiekeuze.THEMAS_WEGGELATEN


def test_de_toolmelding_wijst_naar_de_csv_knop_in_plaats_van_geen_bestand():
    """#979 (S1): het antwoord zei geen bestand te kunnen klaarzetten; de app zet de tabel als CSV onder het antwoord."""
    uit = _uit(instelling="HU", opleiding="ICT")
    assert uit["bestand"] == studiekeuze.BESTAND.format(n=uit["aantal_rijen"])
    assert csv_export.KNOP in uit["bestand"] and "niet dat je geen bestand kunt geven" in uit["bestand"]
    assert "bestand" not in _uit(instelling="21PB", opleiding="ICT")  # geen rijen, geen tabel, geen knop
    # Het label is dat van de knop in de frontend, en de prompt noemt dezelfde knop. De knopnamen staan sinds #1543
    # in dataExport.js (exportLabels), niet meer in DataExport.jsx.
    assert f"'{csv_export.KNOP}'" in (ROOT / "frontend/src/dataExport.js").read_text()
    assert csv_export.KNOP in SYSTEM_PROMPT and "geen bestand" in SYSTEM_PROMPT


def test_de_kleine_n_bewaking_geldt_ook_voor_de_themas():
    """#979: een thema zonder algemeen oordeel heeft geen bekend aantal respondenten: onzeker, net als n < 30."""

    def onzeker(**rij) -> bool:
        return studiekeuze.met_onzekerheid(rij).get("nse_onzeker", False)

    assert onzeker(nse_oordeel=None, nse_docenten=3.5, nse_respondenten=None)
    assert onzeker(nse_oordeel=None, nse_docenten=3.5, nse_respondenten=12)
    assert not onzeker(nse_docenten=3.5, nse_respondenten=300)
    assert not onzeker(nse_oordeel=None, nse_respondenten=None)  # geen NSE-cijfer, niets om onzeker te noemen


def test_toelating_per_opleiding_met_vaste_zin():
    uit = _uit(weergave="toelating", opleiding="Psychologie")
    (rij,) = uit["rijen"]
    assert (rij["havo"], rij["vwo"]) == ("Niet toelaatbaar", "Vwo met profiel EM, CM, NG, NT.")
    assert uit["voorbehouden"] == [studiekeuze.TOELATING]
    assert "vraagt een opleiding" in studiekeuze.get_studiekeuze(weergave="toelating")


def test_wat_een_andere_bron_leidend_heeft_staat_er_niet_in():
    """Afspraken #878: aantallen studenten (DUO), collegegeld, accreditatie en de aansluiting studie-baan (ROA)."""
    uit = _uit(instelling="HU", opleiding="ICT", vorm="voltijd")
    assert not {"studenten", "eerstejaars", "collegegeld_wettelijk", "accreditatiebesluit"} & set(uit["rijen"][0])
    assert studiekeuze.ANDERE_BRON in uit["voorbehouden"]
    studie = _uit(weergave="studie", opleiding="ICT")["rijen"][0]
    assert "aansluiting_studie_baan" not in studie and studie["roa_opleidingstype"] == "hbo - ict"
    assert "kan niet" in studiekeuze.get_studiekeuze(opleiding="ICT", sorteer="studenten")


def test_numerus_fixus_en_doorstroom():
    nf = _uit(weergave="numerus_fixus", instelling="21PB")
    assert [(r["studiejaar"], r["capaciteit"]) for r in nf["rijen"]] == [(2026, 60), (2027, 71)]
    mbo = _uit(weergave="doorstroom_mbo_hbo", mbo_opleiding="verpleeg")
    assert [r["hbo_studie"] for r in mbo["rijen"]] == ["Opleiding tot Verpleegkundige", "ICT"]
    assert studiekeuze.DOORSTROOM_MBO in mbo["voorbehouden"]
    bm = _uit(weergave="doorstroom_bachelor_master", opleiding="Psychologie")  # alleen bachelors
    assert [r["master"] for r in bm["rijen"]] == ["Psychology", "Psychologie"]


def test_het_voorbehoud_van_numerus_fixus_definieert_keren_meedoen():
    """#1392: zonder uitleg las het model `keren_meedoen` als "doet drie keer mee" of "staat niet in de bron"."""
    tekst = studiekeuze.NUMERUS_FIXUS
    assert "keren_meedoen is het maximale aantal keren" in tekst
    assert "dat een kandidaat over de jaren aan de selectie voor deze opleiding mag meedoen" in tekst
    assert "landelijk hoogstens 3" in tekst and "de instelling kan minder kiezen" in tekst
    assert "Studiekeuze123" in tekst and "https://www.studiekeuze123.nl/numerus-fixus/selectiepogingen" in tekst


# De velden van een numerus-fixusrij die zeggen welke opleiding het is; de rest is een gegeven dat uitleg nodig heeft.
_NF_SELECTIEVELDEN = {"instelling", "brin", "opleiding", "croho", "vorm", "url"}


def test_elk_gegeven_van_een_numerus_fixusrij_staat_in_het_voorbehoud():
    """#1392: een nieuw veld in de rij zonder uitleg in het voorbehoud laat deze test falen."""
    uit = _uit(weergave="numerus_fixus", instelling="21PB")
    velden = set().union(*(rij.keys() for rij in uit["rijen"])) - _NF_SELECTIEVELDEN
    assert velden >= {"capaciteit", "studiejaar", "keren_meedoen"}
    (voorbehoud,) = uit["voorbehouden"]
    assert voorbehoud == studiekeuze.NUMERUS_FIXUS
    assert [veld for veld in sorted(velden) if veld not in voorbehoud] == []


def test_een_rangorde_krijgt_haar_voorbehoud():
    uit = _uit(opleiding="ICT", vorm="voltijd", sorteer="oordeel")
    assert [r["instelling"] for r in uit["rijen"]] == ["Proefhogeschool Particulier", "Hogeschool Utrecht"]
    assert studiekeuze.RANGORDE in uit["voorbehouden"]
    assert studiekeuze.RANGORDE not in _uit(opleiding="ICT")["voorbehouden"]


def test_alleen_een_rangorde_op_het_nse_oordeel_vraagt_om_het_aantal_respondenten():
    """#1487: bij een rangorde op doorstroom vroeg het voorbehoud om het aantal respondenten, dat alleen bij de NSE
    hoort; het antwoord koppelde zo NSE-respondenten aan de zekerheid van de doorstroom."""
    doorstroom = _uit(opleiding="ICT", vorm="voltijd", sorteer="doorstroom_jaar2")["voorbehouden"]
    assert studiekeuze.RANGORDE in doorstroom and studiekeuze.RANGORDE_NSE not in doorstroom
    assert not any("noem het aantal respondenten" in v.lower() for v in doorstroom)
    assert "respondenten" not in studiekeuze.RANGORDE
    oordeel = _uit(opleiding="ICT", vorm="voltijd", sorteer="oordeel")["voorbehouden"]
    assert studiekeuze.RANGORDE in oordeel and studiekeuze.RANGORDE_NSE in oordeel
    assert "nse_respondenten" in studiekeuze.RANGORDE_NSE


def test_het_voorbehoud_zegt_dat_respondenten_alleen_bij_het_nse_oordeel_horen():
    """#1487: nse_respondenten zegt niets over de omvang van het cohort of de zekerheid van doorstroom en rendement."""
    tekst = studiekeuze.RESPONDENTEN
    assert "nse_respondenten hoort alleen bij het NSE-oordeel" in tekst
    assert "niets over de omvang van het cohort" in tekst
    assert "doorstroom_jaar2_pct" in tekst and "diploma_opleiding_pct" in tekst
    assert tekst in _uit(instelling="HU", opleiding="ICT")["voorbehouden"]
    assert tekst in _uit(weergave="studie", opleiding="ICT")["voorbehouden"]


# --- #1484: een naam wordt de landelijke studie --------------------------------------------------------------------


def _met_tabellen(monkeypatch, **extra: list[dict]) -> None:
    """De proefexport met extra rijen in een of meer tabellen."""
    tabellen = {**proefbestand.TABELLEN, **{t: [*proefbestand.TABELLEN[t], *rijen] for t, rijen in extra.items()}}
    inhoud = proefbestand.zip_bytes(tabellen)
    monkeypatch.setattr(skdb, "haal_op", lambda *a, **k: (inhoud, skdb.herkomst(inhoud, proefbestand.BESTAND)))
    studiekeuze._export.cache_clear()


def _opleiding(basis: int, naam: str | None = None, **velden) -> dict:
    """Een extra opleiding: een kopie van `proefbestand.OPLEIDINGEN[basis]` met andere velden (alleen de publieke
    delen van het pakket, `tests/test_importgrens.py`); `naam` zet de drie naamvelden van de export."""
    namen = {} if naam is None else {"opleidingNaam": naam, "rioNaam": naam, "hoviOpleidingNaam": naam}
    return {**proefbestand.OPLEIDINGEN[basis], **namen, **velden}


def _vorm(basis: int, **velden) -> dict:
    """Een extra opleidingsvorm: een kopie van `proefbestand.OPLEIDINGVORMEN[basis]` met andere velden."""
    return {**proefbestand.OPLEIDINGVORMEN[basis], **velden}


def _cijfers(oordeel, respondenten, studenten, eerstejaars, jaar2, diploma) -> dict:
    return {
        "algemeenOordeelGewogenGemiddelde": oordeel,
        "algemeenOordeelAantal": respondenten,
        "studentenAantal": studenten,
        "eersteJaarAantal": eerstejaars,
        "doorstroomJaar2Perc": jaar2,
        "opleidingDiplomasPerc": diploma,
    }


def _tweede_verpleegkunde(monkeypatch) -> None:
    """De proefexport met een tweede aanbieder van studie 34560: de HU noemt haar opleiding "Verpleegkunde", de
    Proefhogeschool "Opleiding tot Verpleegkundige" (#1484)."""
    plaats = {"opleidingSkdb": 32, "instellingCode": "99XX"}
    _met_tabellen(
        monkeypatch,
        # Kopie van HU Verpleegkunde (studie 34560), bij de Proefhogeschool en onder een andere naam.
        opleidingen=[
            _opleiding(
                1, "Opleiding tot Verpleegkundige", **plaats, instellingSkdb=3, bezoekAdresStad="'S-HERTOGENBOSCH"
            )
        ],
        opleidingvormen=[_vorm(2, **plaats, **_cijfers(3.7, 45, 300, 80, 72.5, 55.0))],
    )


def test_een_opleidingsnaam_geeft_alle_aanbieders_van_dezelfde_landelijke_studie(monkeypatch):
    """#1484: "Verpleegkunde" vond alleen de opleidingen die zo heten; de HU noemt haar opleiding zo, een andere
    hogeschool "Opleiding tot Verpleegkundige". Beide horen bij studiecode 34560."""
    _tweede_verpleegkunde(monkeypatch)
    uit = _uit(opleiding="Verpleegkunde", soort_ho="hbo", graad="bachelor")
    assert sorted((r["instelling"], r["opleiding"]) for r in uit["rijen"]) == [
        ("Hogeschool Utrecht", "Verpleegkunde"),
        ("Proefhogeschool Particulier", "Opleiding tot Verpleegkundige"),
    ]
    assert {r["studiecode"] for r in uit["rijen"]} == {34560}
    assert uit["opleiding_opgelost"] == {
        "zoekterm": "Verpleegkunde",
        "studie": "Opleiding tot Verpleegkundige",
        "studiecode": 34560,
        "op_naam": 1,
        "totaal": 2,
    }
    assert "1 van de 2" in uit["opleiding_opgelost_toelichting"]
    assert uit["selectie"]["opleiding"] == "34560"


def test_een_naam_bij_meer_landelijke_studies_geeft_de_keuzemelding_van_de_weergave_studie(monkeypatch):
    """#1484: past een naam bij twee studies met opleidingen, dan kiest de gebruiker, met dezelfde melding als bij de
    weergave studie; de tool gokt niet."""
    # Kopie van Psychologie (bachelor, Leiden) als master met een eigen studiecode.
    master = _opleiding(2, opleidingSkdb=23, opleidingCode=60260, studieOpleidingCodeSkdb=60260, graad="Master")
    _met_tabellen(monkeypatch, opleidingen=[master])
    melding = studiekeuze.get_studiekeuze(opleiding="Psychologie")
    assert melding.startswith("Meer studies passen bij 'Psychologie'")
    assert studiekeuze.KIES_EERST in melding
    assert melding == studiekeuze.get_studiekeuze(weergave="studie", opleiding="Psychologie")
    # Met de graad erbij is het één studie.
    assert {r["studiecode"] for r in _uit(opleiding="Psychologie", graad="bachelor")["rijen"]} == {56604}


def test_een_naam_zonder_landelijke_studie_valt_terug_op_het_naamfilter(monkeypatch):
    """#1484: een opleiding zonder studiecode in de export blijft vindbaar op haar eigen naam."""
    # Kopie van de Proefuniversiteit-opleiding (98ZZ), zonder studiecode.
    sleutels = {"opleidingSkdb": 42, "opleidingCode": 61111, "studieOpleidingCodeSkdb": None}
    zonder = _opleiding(5, "Zeevaartkunde", **sleutels, graad="Bachelor")
    vorm = _vorm(0, **sleutels, instellingCode="98ZZ", **_cijfers(3.5, 40, 100, 20, 66.0, 50.0))
    _met_tabellen(monkeypatch, opleidingen=[zonder], opleidingvormen=[vorm])
    uit = _uit(opleiding="Zeevaartkunde")
    assert [r["opleiding"] for r in uit["rijen"]] == ["Zeevaartkunde"]
    assert uit["selectie"]["opleiding"] == "Zeevaartkunde"
    assert "opleiding_opgelost" not in uit


def test_met_een_instelling_blijft_de_naam_bij_die_instelling(monkeypatch):
    _tweede_verpleegkunde(monkeypatch)
    uit = _uit(instelling="HU", opleiding="Verpleegkunde")
    assert [r["instelling"] for r in uit["rijen"]] == ["Hogeschool Utrecht"]
    assert uit["opleiding_opgelost"]["studiecode"] == 34560


# --- #1600: een opleidingsnaam wordt in elke weergave de landelijke studie -------------------------------------------

_FYSIO_STUDIES = [
    {
        "studieOpleidingCodeSkdb": 34570,
        "studieNaam": "Opleiding tot Fysiotherapeut",
        "graad": "Bachelor",
        "soortHo": "HBO",
    },
    {
        "studieOpleidingCodeSkdb": 56946,
        "studieNaam": "Bachelor of Science in Physiotherapy",
        "graad": "Bachelor",
        "soortHo": "WO",
    },
    {"studieOpleidingCodeSkdb": 70175, "studieNaam": "Fysiotherapie", "graad": "Master", "soortHo": "HBO"},
]


def _fysio_opleiding(skdb_id: int, brin: str, inst: int, code: int, naam: str, graad: str, soort: str) -> dict:
    return _opleiding(
        1,
        naam,
        opleidingSkdb=skdb_id,
        instellingCode=brin,
        instellingSkdb=inst,
        opleidingCode=code,
        studieOpleidingCodeSkdb=code,
        graad=graad,
        soortHo=soort,
    )


def _fysio_vorm(skdb_id: int, brin: str, code: int) -> dict:
    return _vorm(2, opleidingSkdb=skdb_id, instellingCode=brin, opleidingCode=code, studieOpleidingCodeSkdb=code)


def _fysiotherapie(monkeypatch, *, met_andere_studies: bool) -> None:
    """Studie 34570 ("Opleiding tot Fysiotherapeut"): de HU noemt haar opleiding "Fysiotherapie", de Proefhogeschool
    "Physiotherapy", en alleen de Proefhogeschool heeft een numerus fixus. Met `met_andere_studies` ook een wo-bachelor
    (56946) en een hbo-master die precies "Fysiotherapie" heet (70175), zoals in de echte export (#1600)."""
    opleidingen = [
        _fysio_opleiding(51, "25DW", 1, 34570, "Fysiotherapie", "Bachelor", "HBO"),
        _fysio_opleiding(52, "99XX", 3, 34570, "Physiotherapy", "Bachelor", "HBO"),
    ]
    studies = _FYSIO_STUDIES[:1]
    if met_andere_studies:
        opleidingen += [
            _fysio_opleiding(53, "21PB", 2, 56946, "Fysiotherapiewetenschap", "Bachelor", "WO"),
            _fysio_opleiding(54, "99XX", 3, 70175, "Master Fysiotherapie", "Master", "HBO"),
        ]
        studies = _FYSIO_STUDIES
    loting = {
        **proefbestand.LOTING[0],
        "instellingCode": "99XX",
        "opleidingCode": 34570,
        "opleidingNaam": "Physiotherapy",
        "capaciteit": 75,
        "voerTaal": "Engels",
    }
    _met_tabellen(
        monkeypatch,
        opleidingen=opleidingen,
        opleidingvormen=[_fysio_vorm(o["opleidingSkdb"], o["instellingCode"], o["opleidingCode"]) for o in opleidingen],
        studies=studies,
        lotingopleidingendecentralesele=[loting],
    )


def test_numerus_fixus_op_een_naam_geeft_de_rijen_van_de_landelijke_studie(monkeypatch):
    """#1600: "Fysiotherapie" gaf 0 rijen ("landelijk geen numerus fixus"): de opleiding met de numerus fixus heet bij
    haar instelling "Physiotherapy". De naam wordt studie 34570, zoals in de weergave opleidingen."""
    _fysiotherapie(monkeypatch, met_andere_studies=False)
    uit = _uit(weergave="numerus_fixus", opleiding="Fysiotherapie")
    assert [(r["instelling"], r["opleiding"], r["capaciteit"]) for r in uit["rijen"]] == [
        ("Proefhogeschool Particulier", "Physiotherapy", 75)
    ]
    assert uit["selectie"] == {"weergave": "numerus_fixus", "opleiding": "34570"}
    assert uit["opleiding_opgelost"] == {
        "zoekterm": "Fysiotherapie",
        "studie": "Opleiding tot Fysiotherapeut",
        "studiecode": 34570,
        "op_naam": 0,
        "totaal": 1,
    }


def test_numerus_fixus_en_studie_op_een_naam_bij_meer_studies_geven_de_keuzemelding(monkeypatch):
    """#1600: de weergave studie koos stil de hbo-master 70175, omdat alleen die studie precies "Fysiotherapie" heet.
    De HU noemt haar bachelor ook zo: elke weergave geeft dan de keuzemelding met alle studies bij de naam."""
    _fysiotherapie(monkeypatch, met_andere_studies=True)
    melding = studiekeuze.get_studiekeuze(opleiding="Fysiotherapie")
    assert melding.startswith("Meer studies passen bij 'Fysiotherapie'")
    for code in (34570, 56946, 70175):
        assert f"studiecode {code}" in melding
    for weergave in ("studie", "numerus_fixus", "toelating", "vergelijking"):
        assert studiekeuze.get_studiekeuze(weergave=weergave, opleiding="Fysiotherapie") == melding, weergave
    # Met graad en soort is het één studie, in elke weergave.
    assert _uit(weergave="studie", opleiding="Fysiotherapie", graad="master")["selectie"]["opleiding"] == "70175"
    nf = _uit(weergave="numerus_fixus", opleiding="Fysiotherapie", soort_ho="hbo", graad="bachelor")
    assert [r["capaciteit"] for r in nf["rijen"]] == [75]


def test_een_studie_zonder_opleiding_in_de_export_blijft_vindbaar_in_de_weergave_studie(monkeypatch):
    """De weergave studie geeft de landelijke cijfers, ook van een studie zonder opleiding in de selectie: zo'n studie
    telt mee op haar eigen naam, naast de studies van `studies_bij_naam`."""
    # De master Psychologie (60260) heeft in de proefexport geen opleiding; hier wel landelijke cijfers.
    master = {**proefbestand.STUDIEVORMEN[3], "studieOpleidingCodeSkdb": 60260, "graad": "Master"}
    _met_tabellen(monkeypatch, studievormen=[master])
    assert not skdb.studies_bij_naam(skdb.lees(*skdb.haal_op()), "Psychologie", graad="master")
    assert {r["studiecode"] for r in _uit(weergave="studie", opleiding="Psychologie", graad="master")["rijen"]} == {
        60260
    }
    melding = studiekeuze.get_studiekeuze(weergave="studie", opleiding="Psychologie")
    assert "studiecode 56604" in melding and "studiecode 60260" in melding


def test_nul_rijen_op_een_bekende_naam_zegt_dat_de_opleiding_bestaat(monkeypatch):
    """#1600: bij 0 rijen op een naam die `studies_bij_naam` kent, zegt het resultaat dat, zodat het model niet
    concludeert dat de opleiding niet bestaat."""
    _fysiotherapie(monkeypatch, met_andere_studies=False)
    uit = _uit(weergave="numerus_fixus", instelling="HU", opleiding="Fysiotherapie")
    assert uit["rijen"] == [] and "data_key" not in uit
    assert uit["studies_bij_naam"] == ["Opleiding tot Fysiotherapeut (HBO Bachelor, studiecode 34570)"]
    assert "Noem geen getal" in uit["melding"]
    assert studiekeuze.NAAM_BEKEND.format(naam="Fysiotherapie") in uit["melding"]
    assert "niet bestaat" in studiekeuze.NAAM_BEKEND
    # Ook als de naam bij de instelling geen studie werd (het naamfilter) en in een andere weergave.
    leeg = _uit(weergave="toelating", instelling="21PB", opleiding="Fysiotherapie")
    assert leeg["rijen"] == [] and leeg["studies_bij_naam"]
    # Een naam zonder studie, of een code: geen verwijzing.
    assert "studies_bij_naam" not in _uit(weergave="numerus_fixus", opleiding="Sterrenkunde")
    assert "studies_bij_naam" not in _uit(weergave="numerus_fixus", opleiding="34560")


# --- #1486: een vergelijking zonder rangorde -----------------------------------------------------------------------


def test_de_vergelijking_zet_per_opleiding_de_eigen_naast_de_landelijke_waarde(monkeypatch):
    """#1486: per opleiding de eigen waarde, de landelijke waarde van LCSK en het aantal aanbieders per vorm, op naam;
    geen rang, top-n of gemiddelde. De selectie noemt de studiecode en het aantal aanbieders."""
    _tweede_verpleegkunde(monkeypatch)
    uit = _uit(weergave="vergelijking", instelling="HU", opleiding="Verpleegkunde", vorm="voltijd")
    assert uit["weergave"] == "vergelijking"
    rijen = uit["rijen"]
    assert [r["instelling"] for r in rijen] == ["Hogeschool Utrecht", "Proefhogeschool Particulier"]  # op naam
    hu = rijen[0]
    assert (hu["doorstroom_jaar2_pct"], hu["doorstroom_jaar2_landelijk_pct"]) == (80.0, 75.5)
    assert (hu["diploma_opleiding_pct"], hu["diploma_opleiding_landelijk_pct"]) == (60.0, 50.0)
    assert (hu["nse_oordeel"], hu["nse_oordeel_landelijk"]) == (3.9, 3.8)
    assert {r["aantal_aanbieders"] for r in rijen} == {2}
    assert not {k for r in rijen for k in r} & {"rang", "gemiddelde", "top"}
    assert uit["vergelijking"]["studiecode"] == 34560
    assert uit["vergelijking"]["studie"] == "Opleiding tot Verpleegkundige"
    assert uit["vergelijking"]["per_vorm"] == {
        "voltijd": {"aanbieders": 2, "met_nse_oordeel": 2, "met_doorstroom_jaar2": 2, "met_diplomarendement": 2}
    }
    assert uit["selectie"] == {
        "weergave": "vergelijking",
        "instelling": "25DW",
        "opleiding": "34560",
        "vorm": "voltijd",
    }
    assert uit["instelling"] == {"naam": "Hogeschool Utrecht", "brin": "25DW"}
    assert studiekeuze.VERGELIJKING in uit["voorbehouden"]
    assert studiekeuze.RANGORDE not in uit["voorbehouden"]
    assert "geen rangorde" in studiekeuze.VERGELIJKING.lower()


def test_de_vergelijking_telt_de_aanbieders_zonder_cijfer():
    uit = _uit(weergave="vergelijking", opleiding="ICT", vorm="voltijd")
    assert uit["vergelijking"]["per_vorm"]["voltijd"] == {
        "aanbieders": 2,
        "met_nse_oordeel": 2,
        "met_doorstroom_jaar2": 1,
        "met_diplomarendement": 1,
    }


def test_de_vergelijking_vraagt_een_opleiding_en_sorteert_niet():
    assert "vraagt een opleiding" in studiekeuze.get_studiekeuze(weergave="vergelijking", instelling="HU")
    uit = _uit(weergave="vergelijking", opleiding="30020", sorteer="oordeel")
    assert "sorteer" not in uit["selectie"] and studiekeuze.RANGORDE not in uit["voorbehouden"]
    assert "Geen studie" in studiekeuze.get_studiekeuze(weergave="vergelijking", opleiding="Sterrenkunde")


def test_de_vergelijking_staat_in_het_schema_en_de_pakketaanroep():
    assert "vergelijking" in studiekeuze.WEERGAVEN
    assert studiekeuze.pakketaanroep({"weergave": "vergelijking", "instelling": "25DW", "opleiding": "34560"}) == (
        "vergelijking",
        {"studiecode": 34560},
    )


# --- #1517: leesbare kolomtitels -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        {"instelling": "HU", "opleiding": "ICT", "vorm": "voltijd"},
        {"weergave": "studie", "opleiding": "ICT"},
        {"weergave": "toelating", "opleiding": "ICT"},
        {"weergave": "numerus_fixus", "instelling": "21PB"},
        {"weergave": "doorstroom_mbo_hbo", "mbo_opleiding": "verpleeg"},
        {"weergave": "doorstroom_bachelor_master", "opleiding": "56604"},
        {"weergave": "vergelijking", "opleiding": "Verpleegkunde"},
    ],
)
def test_elke_kolom_van_elke_weergave_heeft_een_titel_zonder_underscore(args):
    """#1517: de kolomtitels staan in de store bij de tabel, zodat een grafiek leesbare astitels krijgt."""
    key = _uit(**args)["data_key"]
    meta, df = store.meta(key), store.get(key)
    assert meta is not None and meta.kolomtitels is not None and df is not None
    titels = meta.kolomtitels
    kolommen = list(df.columns)
    assert [k for k in kolommen if k not in titels] == []
    assert [titels[k] for k in kolommen if "_" in titels[k]] == []


def test_veel_rijen_worden_afgekapt_met_de_hele_tabel_in_de_store(monkeypatch):
    monkeypatch.setattr(studiekeuze, "MAX_RIJEN", 1)
    uit = _uit(opleiding="ICT")
    assert uit["aantal_rijen"] == 3 and len(uit["rijen"]) == 1 and "afgekapt" in uit
    assert "nse_docenten" not in uit["rijen"][0]
    assert len(store.get(uit["data_key"])) == 3


# --- weigeringen en meldingen ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("args", "verwacht"),
    [
        ({"instelling": "ROC Midden Nederland"}, "is een mbo-instelling"),
        ({"instelling": "mbo"}, "alleen opleidingen van hogescholen en universiteiten"),
        ({"soort_ho": "mbo", "opleiding": "ICT"}, "alleen opleidingen van hogescholen en universiteiten"),
        ({"instelling": "Universiteit Utrecht"}, "staat niet in de Studiekeuzedatabase"),
        ({"instelling": "12AB"}, "staat niet in de Studiekeuzedatabase"),
        ({"instelling": "Proef"}, "Meer instellingen passen"),
        ({"instelling": "school"}, "Onbekende instelling"),
        ({"instelling": "Nergenshogeschool"}, "Onbekende instelling"),
        ({}, "Geef een instelling, een opleiding of een plaats"),
        ({"weergave": "ranglijst"}, "bestaat niet"),
        ({"opleiding": "ICT", "sorteer": "prijs"}, "kan niet"),
        ({"opleiding": "ICT", "vorm": "avond"}, "vorm is"),
        ({"weergave": "studie"}, "vraagt een opleiding"),
        ({"weergave": "studie", "opleiding": "Psychologie"}, "Meer studies passen"),
        ({"weergave": "studie", "opleiding": "Sterrenkunde"}, "Geen studie"),
        ({"weergave": "doorstroom_mbo_hbo"}, "vraagt een mbo_opleiding"),
    ],
)
def test_een_vraag_die_niet_kan_geeft_een_vaste_melding_zonder_cijfers(args, verwacht):
    melding = studiekeuze.get_studiekeuze(**args)
    assert verwacht in melding
    with pytest.raises(ValueError):
        json.loads(melding)


def test_geen_rijen_is_een_melding_zonder_data_key():
    uit = _uit(instelling="21PB", opleiding="ICT")
    assert uit["rijen"] == [] and "data_key" not in uit and "Noem geen getal" in uit["melding"]


def test_zonder_sleutel_een_melding(monkeypatch):
    monkeypatch.undo()  # de echte haal_op: zonder sleutel geen request
    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", None)
    monkeypatch.delenv(skdb.SLEUTEL_ENV, raising=False)
    studiekeuze._export.cache_clear()
    assert "niet beschikbaar (geen sleutel)" in studiekeuze.get_studiekeuze(opleiding="ICT")


def test_een_geweigerde_sleutel_is_een_bronfout_zonder_de_sleutel(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", "geheime-sleutel")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(401, text="Token is invalid"))
    studiekeuze._export.cache_clear()
    melding = studiekeuze.get_studiekeuze(opleiding="ICT")
    assert "weigert de sleutel (HTTP 401)" in melding and "geheime-sleutel" not in melding


# --- naden: bronregel, citaties, store, snippet ---------------------------------------------------------------------


def _herkomst() -> skdb.Herkomst:
    return studiekeuze._export().herkomst


def test_de_bronregel_noemt_versie_en_de_verplichte_zin_van_lcsk():
    stap = (TOOL_GET_STUDIEKEUZE, studiekeuze.get_studiekeuze(instelling="HU", opleiding="ICT"))
    herkomst = _herkomst()
    # Versie en NSE-jaar (art. 4.2), de herkomst van het studieverloop (#878), de hash en laaddatum van de lading (#981)
    # en de verplichte zin met de link (art. 4.1).
    regel = (
        "Studiekeuzedatabase 26.6 (NSE 2026; studieverloop uit 1cijferHO 2025, bewerkt door LCSK), Landelijk Centrum "
        f"Studiekeuze, export van 2026-11-06, opgehaald op {herkomst.laaddatum}, sha256 {herkomst.sha256[:12]}. Er is "
        "gebruik gemaakt van de data van Landelijk Centrum Studiekeuze."
    )
    assert bronnen_van([stap]) == [regel]
    assert bronlinks_van([stap]) == {regel: "https://lcsk.nl/over-ons/studiekeuzedata-raadplegen/"}


def _bronregels_skdb(regels: list[str]) -> list[str]:
    return [r for r in regels if skdb.VERPLICHTE_ZIN in r]


def test_een_leeg_en_een_gevuld_resultaat_geven_een_bronregel_met_sha256():
    """#1393: een lege zoekslag (0 rijen, geen data_key) gaf een tweede SKDB-regel, zonder sha256."""
    leeg = studiekeuze.get_studiekeuze(weergave="numerus_fixus", instelling="HU")
    assert json.loads(leeg)["aantal_rijen"] == 0 and "data_key" not in json.loads(leeg)
    gevuld = studiekeuze.get_studiekeuze(weergave="numerus_fixus", instelling="21PB")
    sha256 = _herkomst().sha256[:12]
    for stappen in ([leeg, gevuld], [gevuld, leeg]):
        (regel,) = _bronregels_skdb(bronnen_van([(TOOL_GET_STUDIEKEUZE, r) for r in stappen]))
        assert f"sha256 {sha256}" in regel


def test_alleen_een_leeg_resultaat_geeft_geen_bronregel_zonder_sha256():
    """#1393: wat de beurt niet las, staat niet als bron onder het antwoord, en een SKDB-regel heeft altijd de hash."""
    leeg = studiekeuze.get_studiekeuze(weergave="numerus_fixus", instelling="HU")
    regels = _bronregels_skdb(bronnen_van([(TOOL_GET_STUDIEKEUZE, leeg)]))
    assert all("sha256 " in r for r in regels)
    assert bronlinks_van([(TOOL_GET_STUDIEKEUZE, leeg)]) == {}


def test_het_toolresultaat_noemt_editie_en_laaddatum_maar_niet_de_hash():
    """#981: versie, exportdatum en laaddatum staan in het toolresultaat; de sha256 niet. Het model heeft hem niet
    nodig, en de cijferreeksen in een hash zouden als bewijsgetal gelden (agent/grounding.py). De bronvermelding
    haalt hem uit de store."""
    resultaat = studiekeuze.get_studiekeuze(instelling="HU", opleiding="ICT")
    bron = json.loads(resultaat)["bron"]
    herkomst = _herkomst()
    assert (bron["versie"], bron["exportdatum"], bron["opgehaald"]) == ("26.6", "2026-11-06", herkomst.laaddatum)
    assert f"opgehaald op {herkomst.laaddatum}" in bron["regel"]
    assert herkomst.sha256[:12] not in resultaat


@pytest.mark.parametrize(
    ("args", "herkomst"),
    [
        ({"weergave": "studie", "opleiding": "ICT"}, "arbeidsmarkt uit CBS-microdata en de NAE/HBO-monitor"),
        ({"weergave": "toelating", "opleiding": "ICT"}, "vooropleidingseisen uit de regeling (RATHO)"),
        ({"weergave": "doorstroom_mbo_hbo", "mbo_opleiding": "verpleeg"}, "doorstroombestand mbo-hbo"),
    ],
)
def test_de_bronregel_noemt_de_oorspronkelijke_bron_van_de_weergave(args, herkomst):
    regel = _uit(**args)["bron"]["regel"]
    assert herkomst in regel and regel.endswith(skdb.VERPLICHTE_ZIN)


def test_elk_getal_is_een_citatie_met_instelling_opleiding_en_vorm():
    resultaat = studiekeuze.get_studiekeuze(instelling="HU", opleiding="ICT", vorm="voltijd")
    # Doorstroom jaar 2 (70.0) en diplomarendement (45.5, half naar boven 46; het afgekapte 45 niet, #1563).
    assert {"70", "46"} <= bewijs_getallen(resultaat)
    waarden = {w.maat: w for w in meetwaarden(resultaat, TOOL_GET_STUDIEKEUZE)}
    oordeel = waarden["nse_oordeel"]
    assert oordeel.selectie == ("Instelling: Hogeschool Utrecht", "Opleiding: ICT", "Vorm: voltijd", "Plaats: Utrecht")
    assert oordeel.data_key == json.loads(resultaat)["data_key"]
    assert oordeel.bron is not None and oordeel.bron.endswith(skdb.VERPLICHTE_ZIN)
    assert waarden["doorstroom_jaar2_pct"].eenheid == "%"
    assert "croho" not in waarden and "studiecode" not in waarden  # een code is geen maat


def test_een_selectie_op_een_hogeschool_noemt_haar_naam_naast_de_brin():
    """query_data zet bij een paar instellingen de naam naast de code; op een SKDB-tabel viel dat om op 'brin' (#976)."""
    key = _uit(opleiding="ICT", soort_ho="HBO")["data_key"]
    uit = json.loads(query_data(key, filters={"brin": "25DW"}))
    assert uit["totaal_rijen"] == 2
    assert "Hogeschool Utrecht" in json.dumps(uit, ensure_ascii=False)


def test_de_instellingencontrole_draait_op_een_studiekeuzeselectie():
    """C1 van de her-audit (#976): 'een controle kon niet draaien' was ontbrekende_instellingen met KeyError 'brin'."""
    key = _uit(opleiding="ICT", soort_ho="HBO")["data_key"]
    andere = query_data(key, filters={"brin": "99XX"})

    assert ontbrekende_instellingen("Vergelijk per hogeschool het oordeel over ICT.", [andere]) == []
    (probleem,) = ontbrekende_instellingen("Hoe oordelen studenten ICT bij Hogeschool Utrecht?", [andere])
    assert "Hogeschool Utrecht (25DW)" in probleem and "Filter op brin=25DW" in probleem


def test_de_tabel_staat_met_haar_laadaanroep_in_de_store():
    uit = _uit(instelling="Hogeschool Utrecht", opleiding="ICT")
    meta = store.meta(uit["data_key"])
    assert meta is not None
    assert (meta.bron, meta.dataset) == ("skdb", studiekeuze.DATASET)
    assert meta.laad == (TOOL_GET_STUDIEKEUZE, uit["selectie"])
    herkomst = _herkomst()
    # Editie en laaddatum als peilmoment, de sha256 van de export als bronhash: het patroon van DUO-md5 en WOPI (#981).
    assert meta.peilmoment == (
        f"versie 26.6, export van 2026-11-06, opgehaald op {herkomst.laaddatum}; {skdb.VERPLICHTE_ZIN} "
        f"({skdb.DOCUMENTATIE})"
    )
    assert meta.bronhash == herkomst.sha256
    assert meta.instellingen == ("25DW",)
    # De kop van een CSV-export noemt de bron met editie, laaddatum en de verplichte zin, en de sha256 van de export.
    kop = exportnoten.herkomstregels(uit["data_key"])
    assert skdb.VERPLICHTE_ZIN in kop[0] and "export van 2026-11-06" in kop[0]
    assert any(r.startswith(f"sha256 van de export van de Studiekeuzedatabase: {herkomst.sha256}") for r in kop)
    assert not any("md5" in r for r in kop)
    # Herladen met de laadaanroep geeft dezelfde rijen.
    assert _uit(**uit["selectie"])["rijen"] == uit["rijen"]


def _snippet_df(args: dict, monkeypatch):
    resultaat = studiekeuze.get_studiekeuze(**args)
    uit = json.loads(resultaat)
    code = snippet.generate(TOOL_GET_STUDIEKEUZE, uit["selectie"], resultaat)
    assert code is not None
    ruimte: dict = {}
    exec(compile(code, "<snippet>", "exec"), ruimte)  # skdb.haal_op staat op de proefexport (fixture)
    return code, ruimte["df"], uit


@pytest.mark.parametrize(
    "args",
    [
        {"instelling": "Hogeschool Utrecht", "opleiding": "ICT"},
        {"opleiding": "30020", "vorm": "voltijd", "sorteer": "oordeel"},
        {"instelling": "21PB", "alleen_numerus_fixus": True},
        {"weergave": "studie", "opleiding": "ICT"},
        {"weergave": "numerus_fixus", "instelling": "Universiteit Leiden"},
        {"weergave": "doorstroom_mbo_hbo", "mbo_opleiding": "verpleeg"},
        {"weergave": "doorstroom_bachelor_master", "opleiding": "56604"},
        {"weergave": "vergelijking", "opleiding": "ICT"},
    ],
)
def test_de_snippet_geeft_dezelfde_tabel_als_de_app(args, monkeypatch):
    """Equivalentie (#945): de snippet roept dezelfde pakketfunctie aan met de keuze van de app (BRIN, code)."""
    code, df, uit = _snippet_df(args, monkeypatch)
    pd.testing.assert_frame_equal(df, store.get(uit["data_key"]))
    assert "STUDIEKEUZEDATABASE_API_KEY" in code and skdb.VERPLICHTE_ZIN in code
    assert "geheim" not in code
    if uit["selectie"].get("instelling"):
        assert f'brin="{uit["selectie"]["instelling"]}"' in code  # de BRIN van de app, niet de naam uit de vraag


@pytest.mark.parametrize(
    "args",
    [
        {"opleiding": "Verpleegkunde", "soort_ho": "hbo", "graad": "bachelor"},
        {"weergave": "vergelijking", "instelling": "HU", "opleiding": "Verpleegkunde"},
    ],
)
def test_de_snippet_lost_een_naam_op_zoals_de_tool(args, monkeypatch):
    """#1484: de app maakt van de naam de studiecode; de snippet krijgt die code en geeft dezelfde rijen, ook van de
    aanbieder die de opleiding anders noemt."""
    _tweede_verpleegkunde(monkeypatch)
    code, df, uit = _snippet_df(args, monkeypatch)
    pd.testing.assert_frame_equal(df, store.get(uit["data_key"]))
    assert len(df) == 2 and set(df["opleiding"]) == {"Verpleegkunde", "Opleiding tot Verpleegkundige"}
    assert uit["selectie"]["opleiding"] == "34560" and "34560" in code
    assert studiekeuze.pakketaanroep(uit["selectie"]) == (
        ("vergelijking", {"studiecode": 34560})
        if uit["weergave"] == "vergelijking"
        else ("opleidingen", {"croho": 34560, "soort_ho": "HBO", "graad": "bachelor"})
    )


def test_de_snippet_noemt_de_export_van_de_app_en_waarschuwt_bij_een_andere(monkeypatch, capsys):
    """#981: de snippet leest de export van vandaag; de kop noemt wat de app las (exportdatum, versie, sha256 en
    laaddatum), en bij een andere export (een andere hash) waarschuwt de snippet dat de cijfers kunnen afwijken."""
    herkomst = _herkomst()
    code, _, _ = _snippet_df({"weergave": "studie", "opleiding": "ICT"}, monkeypatch)
    assert f"export van 2026-11-06, opgehaald op {herkomst.laaddatum}" in code and "versie 26.6" in code
    assert f'"{herkomst.sha256}"' in code
    assert "Let op" not in capsys.readouterr().out  # dezelfde export: geen waarschuwing

    nieuw = proefbestand.zip_bytes({**proefbestand.TABELLEN, "instellingen": proefbestand.INSTELLINGEN[:3]})
    andere = "export-skdb-26.7-api-v1-all-2026-11-10-json.zip"
    monkeypatch.setattr(skdb, "haal_op", lambda *a, **k: (nieuw, skdb.herkomst(nieuw, andere)))
    exec(compile(code, "<snippet>", "exec"), {})
    uit = capsys.readouterr().out
    assert "Let op: een andere export dan de app las (versie 26.7 van 2026-11-10)" in uit


def test_een_weigering_geeft_geen_snippet():
    melding = studiekeuze.get_studiekeuze(instelling="ROC Midden Nederland")
    assert snippet.generate(TOOL_GET_STUDIEKEUZE, {"instelling": "ROC Midden Nederland"}, melding) is None


# --- toolset, catalogus en omgeving ----------------------------------------------------------------------------------


def test_zonder_sleutel_staat_de_tool_niet_in_de_toolset():
    assert config.STUDIEKEUZEDATABASE_API_KEY is None
    assert SCHEMA_GET_STUDIEKEUZE not in TOOL_SCHEMAS
    assert tools.dispatch(TOOL_GET_STUDIEKEUZE, {})[0] == f"Onbekende tool: {TOOL_GET_STUDIEKEUZE}"
    assert not any(r.get("_skdb_id") for r in catalog._rio_duo_alles())


def test_met_sleutel_staat_de_tool_in_de_toolset_en_de_dispatch():
    """In een eigen proces: de sleutel wordt bij import gelezen."""
    code = (
        "import tools; from tools.schemas import TOOL_SCHEMAS, SCHEMA_GET_STUDIEKEUZE;"
        "assert SCHEMA_GET_STUDIEKEUZE in TOOL_SCHEMAS; assert 'get_studiekeuze' in tools._HANDLERS;"
        "assert 'get_studiekeuze' in tools.LABELS; print('ok')"
    )
    omgeving = {**os.environ, "STUDIEKEUZEDATABASE_API_KEY": "proefsleutel"}
    uit = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=omgeving, capture_output=True, text=True, timeout=120
    )
    assert uit.returncode == 0, uit.stderr[-2000:]
    assert uit.stdout.strip().endswith("ok")


def test_met_sleutel_vindt_de_catalogus_de_bron_als_via_tool(monkeypatch):
    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", "proefsleutel")
    for gecached in (catalog._rio_duo_alles, catalog._rio_duo, catalog.catalogus_digest):
        gecached.cache_clear()
    try:
        assert beschikbaarheid.bronnen()["studiekeuze"] is True
        assert beschikbaarheid.tool(TOOL_GET_STUDIEKEUZE) is True
        kandidaten = json.loads(catalog.search_catalog("tevredenheid studenten nse opleiding numerus fixus"))[
            "kandidaten"
        ]
        assert ("studiekeuzedatabase", "via_tool") in [(k["dataset_id"], k.get("status")) for k in kandidaten]
        details = json.loads(catalog.dataset_details("skdb:studiekeuzedatabase"))
        assert (details["status"], details["via_tool"]) == ("via_tool", TOOL_GET_STUDIEKEUZE)
        assert catalog.via_tool_aantallen()["LCSK"] == 1
    finally:
        monkeypatch.undo()
        for gecached in (catalog._rio_duo_alles, catalog._rio_duo, catalog.catalogus_digest):
            gecached.cache_clear()


def test_het_schema_past_op_de_handler():
    params = SCHEMA_GET_STUDIEKEUZE["function"]["parameters"]["properties"]
    assert set(params) <= set(inspect.signature(studiekeuze.get_studiekeuze).parameters)
    assert params["weergave"]["enum"] == list(studiekeuze.WEERGAVEN)
    assert params["sorteer"]["enum"] == list(skdb.SORTERINGEN)
    assert params["vorm"]["enum"] == list(skdb.VORMEN.values())


def test_de_sleutel_staat_op_test_en_playground_en_nergens_anders():
    def sleutel(omgeving: str) -> str | None:
        regels = (ROOT / "manifests" / omgeving / "values.yaml").read_text(encoding="utf-8").splitlines()
        for i, regel in enumerate(regels):
            if regel.strip() == "- name: STUDIEKEUZEDATABASE_API_KEY":
                return "\n".join(regels[i : i + 6])
        return None

    for omgeving in ("test", "playground"):
        blok = sleutel(omgeving)
        assert blok and "key: STUDIEKEUZEDATABASE_API_KEY" in blok and "optional: true" in blok
    assert sleutel("production") is None and sleutel("development") is None


def test_de_prompt_verbiedt_een_eigen_rangorde_op_lcsk_cijfers():
    """#1486: over LCSK-cijfers geen rangorde, geen top-lijst en geen eigen gemiddelde; de weergave vergelijking wel."""
    assert "geen rangorde, geen top-lijst en geen eigen gemiddelde" in SYSTEM_PROMPT
    regel = next(r for r in SYSTEM_PROMPT.splitlines() if "geen top-lijst en geen eigen gemiddelde" in r)
    assert "get_studiekeuze" in regel and "vergelijking" in regel
