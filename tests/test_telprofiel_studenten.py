"""Het profiel studenten (#1308): de afbakeningsvraag van "Hoeveel studenten?" als profiel, in kaal, half gevuld en volledig.

De gevallen van de afbakeningsvraag (#932, #1021, #1049) staan in tests/test_afbakeningsvraag.py.
"""

import re

import pytest

from agent.telprofielen import PROFIELEN, diplomas, instroom, profielvragen
from agent.telprofielen import studenten as profielmodule
from agent.telprofielen.bepaald import HO, MBO
from agent.telprofielen.opties import PERIODE, TREND_JAREN
from agent.telprofielen.studenten import LANDELIJK, PER_SECTOR, STUDENTEN
from agent.vaste_vragen import vaste_vragen
from tests.telprofiel_hulp import controleer_profiel, controleer_vaste_regels, profielnaam, sleutels, zet_register
from tools import catalog


@pytest.fixture(autouse=True)
def register(monkeypatch):
    zet_register(monkeypatch)


# ── Kaal: "Hoeveel studenten?" ────────────────────────────────────────────────


def test_kaal_geeft_onderwijs_telling_vorm_leerweg_en_periode():
    kaarten = vaste_vragen("Hoeveel studenten?")
    assert [k.slot for k in kaarten] == ["sector", "telling", "vorm", "leerweg", "periode"]
    assert [k.alleen_bij and k.alleen_bij["optie"] for k in kaarten] == [None, HO, HO, MBO, None]


def test_kaal_houdt_de_vaste_regels_aan():
    controleer_vaste_regels("Hoeveel studenten?")
    controleer_profiel(STUDENTEN)


def test_de_regio_valt_af_omdat_er_hoogstens_vier_passen():
    assert "regio" not in sleutels("Hoeveel studenten?")


def test_de_onderwijsvraag_is_de_oude_afbakeningsvraag():
    [kaart] = [k for k in vaste_vragen("Hoeveel studenten?") if k.slot == "sector"]
    assert [o["label"] for o in kaart.opties] == [LANDELIJK, PER_SECTOR, HO, MBO]
    assert kaart.opties[0]["aanbevolen"] is True and "'Anders'" in kaart.vraag


# ── Half gevuld ───────────────────────────────────────────────────────────────


def test_met_een_periode_in_de_vraag_komt_de_regio_erbij():
    assert sleutels("Hoeveel studenten dit jaar?") == ["sector", "telling", "vorm", "leerweg", "regio"]
    assert "periode" not in sleutels("Hoeveel studenten had het hoger onderwijs in 2023/24?")


def test_een_ho_instelling_in_de_vraag_legt_sector_en_regio_vast_en_laat_de_voorwaarde_los():
    kaarten = vaste_vragen("Hoeveel studenten heeft de HvA?")
    assert [k.slot for k in kaarten] == ["telling", "vorm", "periode"]
    assert all(k.alleen_bij is None for k in kaarten)


def test_een_mbo_instelling_in_de_vraag_toont_alleen_de_leerweg_en_de_periode():
    assert sleutels("Hoeveel studenten heeft ROC van Amsterdam?") == ["leerweg", "periode"]


def test_het_mbo_in_de_vraag_toont_de_mbo_vragen():
    assert sleutels("Hoeveel studenten volgen een mbo-opleiding?") == ["leerweg", "periode", "regio"]


def test_een_vorm_of_telling_in_de_vraag_valt_weg():
    assert sleutels("Hoeveel hbo-studenten volgen deeltijd in 2023?") == ["telling", "regio"]
    assert sleutels("Hoeveel inschrijvingen had het hbo in 2023?") == ["vorm", "regio"]


def test_een_studierichting_of_eigennaam_legt_de_onderwijsvraag_vast_en_laat_ho_en_mbo_vragen_los():
    assert sleutels("Hoeveel studenten volgen techniek?") == ["periode", "regio"]


# ── Volledig ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten had het hbo in 2023/24 landelijk in deeltijd, als inschrijvingen?",
        "Hoeveel studenten had het mbo in 2023/24 landelijk in de bol?",
    ],
)
def test_een_volledig_afgebakende_vraag_krijgt_geen_formulier(vraag):
    assert vaste_vragen(vraag) == []


# ── Met een gevuld profiel ────────────────────────────────────────────────────


def test_een_profiel_met_een_ho_instelling_laat_precies_onderwijs_leerweg_en_regio_vallen():
    kaal = sleutels("Hoeveel studenten?")
    met = sleutels("Hoeveel studenten?", {"instelling": "Hogeschool van Amsterdam"})
    assert met == ["telling", "vorm", "periode"]
    assert [s for s in kaal if s not in met] == ["sector", "leerweg"]


def test_een_profiel_met_een_mbo_instelling_geeft_leerweg_en_periode():
    assert sleutels("Hoeveel studenten?", {"instelling": "ROC van Amsterdam"}) == ["leerweg", "periode"]


def test_een_profiel_met_alleen_een_sector_laat_precies_de_onderwijsvraag_en_de_andere_sector_vallen():
    kaal = sleutels("Hoeveel studenten?")
    met_mbo = sleutels("Hoeveel studenten?", {"domein": "mbo"})
    assert met_mbo == ["leerweg", "periode", "regio"]
    assert [s for s in kaal if s not in met_mbo] == ["sector", "telling", "vorm"]
    assert sleutels("Hoeveel studenten?", {"domein": "hbo"}) == ["telling", "vorm", "periode", "regio"]


def test_een_onbekend_domein_in_het_profiel_bepaalt_niets():
    assert sleutels("Hoeveel studenten?", {"domein": "iets anders"}) == sleutels("Hoeveel studenten?")


# ── Herkenning ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten?",
        "Wat is het aantal ingeschrevenen?",
        "Hoeveel leerlingen volgen informatica?",
        "Hoeveel inschrijvingen zijn er?",
        "Hoeveel lerenden?",
    ],
)
def test_het_profiel_herkent_een_telling_van_personen(vraag):
    assert profielnaam(vraag) == "studenten"


@pytest.mark.parametrize(
    ("vraag", "profiel"),
    [
        ("Hoeveel eerstejaars studenten zijn er?", "instroom"),
        ("Hoeveel studenten zijn er ingestroomd?", "instroom"),
        ("Hoeveel lerenden zijn er ingestroomd?", "instroom"),
        ("Hoeveel studenten stoppen na het eerste jaar?", "uitval"),
        ("Hoeveel studenten behalen een diploma?", "diplomas"),
        ("Hoeveel vacatures zijn er voor studenten?", "vacatures"),
        ("Wat is het perspectief op de arbeidsmarkt voor studenten?", "prognose"),
    ],
)
def test_een_telling_met_een_eigen_woord_gaat_naar_het_eigenprofielnaam(vraag, profiel):
    assert profielnaam(vraag) == profiel


@pytest.mark.parametrize(
    "vraag",
    [
        "Welke datasets zijn er over studenten?",  # geen telling
        "Wat kost het collegegeld?",
        "Hoeveel kost een opleiding?",
        "Wat is de studentenprognose voor het mbo?",
    ],
)
def test_een_andere_vraag_krijgt_het_studentenprofiel_niet(vraag):
    assert profielnaam(vraag) != "studenten"


def test_lerenden_geeft_dezelfde_vragen_als_studenten():
    """#1450: "Hoeveel lerenden?" kreeg geen formulier en "Hoeveel studenten?" wel; nu dezelfde code-vorm."""
    lerenden = vaste_vragen("Hoeveel lerenden?", {})
    assert lerenden and lerenden == vaste_vragen("Hoeveel studenten?", {})


def test_de_moduledocstring_noemt_wat_bewust_ontbreekt():
    assert "Bewust niet als optie" in (profielmodule.__doc__ or "")


def test_de_vraag_van_de_nepmodel_e2e_krijgt_geen_formulier():
    """tests/e2e/mock-llm.spec.js stelt deze vraag aan het nepmodel; een formulier ervoor laat de e2e-job falen (#1308)."""
    assert vaste_vragen("Hoeveel mbo-studenten waren er in 2023/24 landelijk in de bol?") == []
    # Zonder de afbakening wel: dat is het gedrag waarvoor de vraag is aangepast.
    assert vaste_vragen("Hoeveel mbo-studenten zijn er landelijk?") != []


# ── #1352: de trendoptie noemt niet meer jaren dan de bronnen geven ───────────


def _schooljaren(dataset_id: str) -> int | None:
    """Hoeveel schooljaren de catalogus van een bron kent: CBS uit `_periode_waarden` (eerste en laatste), DUO uit de
    periode van `_tijd` ("2021-2025") of het aantal waarden van de jaarkolom; None als de catalogus het niet zegt."""
    record = catalog._ruw_record(dataset_id) or {}
    if waarden := record.get("_periode_waarden"):
        return int(str(waarden[-1])[:4]) - int(str(waarden[0])[:4]) + 1
    periode = ((record.get("_tijd") or {}).get("periode") or {}).get("waarde") or ""
    if m := re.fullmatch(r"(\d{4})-(\d{4})", str(periode)):
        return int(m.group(2)) - int(m.group(1)) + 1
    aantallen = [
        int(m.group(1))
        for kolommen in (record.get("_kolomtypes") or {}).values()
        if isinstance(kolommen, dict)
        for kolom, soort in kolommen.items()
        if kolom in ("STUDIEJAAR", "JAAR", "DIPLOMAJAAR") and (m := re.search(r"\((\d+) waarden\)", str(soort)))
    ]
    return max(aantallen) if aantallen else None


@pytest.mark.parametrize(
    ("profiel", "bronnen"),
    [("studenten", profielmodule.BRONNEN), ("instroom", instroom.BRONNEN), ("diplomas", diplomas.BRONNEN)],
)
def test_de_trendoptie_noemt_niet_meer_jaren_dan_de_kleinste_bron(profiel, bronnen):
    gevonden = {bron: _schooljaren(bron) for bron in bronnen}
    jaren = {bron: n for bron, n in gevonden.items() if n is not None}
    assert jaren == gevonden, gevonden
    trend = f"Laatste {TREND_JAREN} jaar als trend"
    [dimensie] = [d for p in PROFIELEN if p.naam == profiel for d in p.dimensies if d.sleutel == "periode"]
    # Faalt dit, dan geeft een bron minder jaren dan de trendoptie noemt: noem minder jaren of haal de optie weg.
    assert min(jaren.values()) >= TREND_JAREN, jaren
    assert trend in [o["label"] for o in dimensie.opties] and trend == PERIODE[1]["label"]


# ── Tevredenheid en doorstroom naar jaar 2: de Studiekeuzedatabase, geen studentenformulier (#1603) ──
# Live: de vraag hieronder kreeg "Welk studiejaar?" met "Laatste 5 jaar als trend"; de Studiekeuzedatabase heeft één
# NSE-jaar en één doorstroomjaar.

_FYSIOTHERAPIE = (
    "Hoe tevreden zijn studenten in Nederland over de opleiding Fysiotherapie, en hoeveel gaan er door naar het tweede "
    "jaar?"
)


def test_een_tevredenheids_en_doorstroomvraag_krijgt_geen_formulier():
    assert profielvragen(_FYSIOTHERAPIE, {}) in (None, [])


def test_een_telling_van_studenten_bij_een_instelling_houdt_het_studentenprofiel():
    assert profielnaam("Hoeveel studenten heeft de HvA?") == "studenten"
    assert profielvragen("Hoeveel studenten heeft de HvA?", {})


@pytest.mark.parametrize(
    "vraag",
    [
        _FYSIOTHERAPIE,
        "Hoeveel studenten Fysiotherapie maken de doorstroom naar het tweede jaar?",
        "Hoeveel studenten stromen door naar jaar 2 bij Fysiotherapie?",
        "Hoeveel eerstejaars Fysiotherapie gaan door naar het tweede jaar?",
        "Hoeveel studenten geven Fysiotherapie een voldoende in de NSE?",
        "Hoeveel studenten zijn ontevreden over hun opleiding?",
    ],
)
def test_geen_vast_formulier_biedt_een_trend_bij_nse_of_doorstroom(vraag):
    trend = f"Laatste {TREND_JAREN} jaar als trend"
    labels = [o["label"] for k in profielvragen(vraag, {}) or [] for o in k.opties]
    assert trend not in labels, vraag
