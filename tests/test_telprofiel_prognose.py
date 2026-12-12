"""Het profiel prognose en aansluiting op de arbeidsmarkt, ROA (#1308): kaal, half gevuld en volledig."""

import pytest

from agent.telprofielen import prognose as profielmodule
from agent.telprofielen.prognose import PROGNOSE, PROGNOSE_2030, SCHOOLVERLATERS
from agent.vaste_vragen import vaste_vragen
from tests.telprofiel_hulp import (
    MBO4_SCHRIJFWIJZEN,
    aanbevolen,
    controleer_profiel,
    controleer_vaste_regels,
    profielnaam,
    sleutels,
    zet_register,
)


@pytest.fixture(autouse=True)
def register(monkeypatch):
    zet_register(monkeypatch)


# ── Kaal: "Wat zegt ROA over de arbeidsmarkt?" ────────────────────────────────

_KAAL = "Wat zegt ROA over de arbeidsmarkt?"


def test_kaal_geeft_onderwerp_indeling_en_regio():
    kaarten = vaste_vragen(_KAAL)
    assert [k.slot for k in kaarten] == ["onderwerp", "indeling", "regio"]
    assert [k.alleen_bij and k.alleen_bij["optie"] for k in kaarten] == [None, None, PROGNOSE_2030]


def test_kaal_houdt_de_vaste_regels_aan():
    controleer_vaste_regels(_KAAL)
    controleer_profiel(PROGNOSE)


# ── Half gevuld ───────────────────────────────────────────────────────────────


def test_een_prognose_in_de_vraag_kiest_het_onderwerp_en_laat_de_regio_los():
    kaarten = vaste_vragen("Wat is het arbeidsmarktperspectief?")
    assert [k.slot for k in kaarten] == ["indeling", "regio"]
    assert kaarten[1].alleen_bij is None


def test_schoolverlaters_in_de_vraag_kiest_de_sis_en_laat_de_regio_vallen():
    assert sleutels("Wat doen schoolverlaters nu?") == ["indeling"]


def test_een_niveau_of_een_sector_in_de_vraag_laat_de_indeling_weg():
    assert sleutels("Wat is de arbeidsmarktprognose voor bachelors?") == ["regio"]
    assert sleutels("Wat zijn de baankansen in de zorg?") == ["regio"]


def test_een_regio_in_de_vraag_laat_de_regio_weg():
    assert sleutels("Wat is de arbeidsmarktprognose tot 2030 per provincie?") == ["indeling"]


# ── Volledig ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat is de arbeidsmarktprognose voor bachelors landelijk?",
        "Wat doen schoolverlaters van de techniek nu?",
    ],
)
def test_een_volledig_afgebakende_vraag_krijgt_geen_formulier(vraag):
    assert vaste_vragen(vraag) == []


# ── Met een gevuld profiel ────────────────────────────────────────────────────


def test_een_instelling_of_sector_in_het_profiel_bepaalt_geen_dimensie_want_roa_kent_geen_instellingen():
    kaal = sleutels(_KAAL)
    assert sleutels(_KAAL, {"instelling": "Hogeschool van Amsterdam"}) == kaal
    assert sleutels(_KAAL, {"domein": "mbo"}) == kaal


# ── Herkenning ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat zegt ROA over de arbeidsmarkt?",
        "Wat is het arbeidsmarktperspectief?",
        "Wat zijn de baankansen voor verpleegkundigen?",
        "Wat is de prognose voor de arbeidsmarkt?",
        "Wat doen schoolverlaters nu?",
        "Wat is de SIS?",
    ],
)
def test_het_profiel_herkent_prognose_en_schoolverlaters(vraag):
    assert profielnaam(vraag) == "prognose"


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat is de studentenprognose voor het mbo?",  # een prognose van DUO, geen arbeidsmarkt
        "Wat is de prognose van het aantal studenten in 2030?",
        "Hoe is de arbeidsmarkt?",
        "Hoeveel vsv'ers zijn er? Het zijn voortijdig schoolverlaters.",
    ],
)
def test_een_andere_vraag_krijgt_het_prognoseprofiel_niet(vraag):
    assert profielnaam(vraag) != "prognose"


def test_de_opties_van_het_onderwerp_zijn_de_twee_onderdelen_van_get_roa_benchmark():
    [kaart] = [k for k in vaste_vragen(_KAAL) if k.slot == "onderwerp"]
    assert [o["label"] for o in kaart.opties] == [PROGNOSE_2030, SCHOOLVERLATERS]


def test_de_moduledocstring_noemt_wat_bewust_ontbreekt():
    assert "Bewust niet als optie" in (profielmodule.__doc__ or "")


# ── Een ROA-vraag krijgt geen formulier van instroom of diploma's (#1608) ──────


@pytest.mark.parametrize(
    "vraag",
    [
        "Vergelijk het arbeidsmarktperspectief tot 2030 van mbo-4 ICT- en mediabeheer, mbo-4 Elektro- en "
        "installatietechniek en mbo-4 Bouw en infra: baanopeningen, instroom van schoolverlaters en het ROA-oordeel.",
        "Hoe is de baankans na mbo 4 verpleegkunde?",
        "En hoeveel van de gediplomeerden werken buiten hun vakrichting?",
        "Hoeveel mbo-4 gediplomeerden Horeca zijn werkloos, hoeveel hebben een vast contract en hoeveel werken buiten "
        "hun vakrichting?",
        "Wat is volgens het ROA de verwachte instroom van schoolverlaters tot 2030 voor mbo 4 verpleegkunde?",
        "Hoeveel baanopeningen en hoeveel instroom verwacht het ROA tot 2030 voor mbo 4 logistiek?",
    ],
)
def test_de_roa_vragen_uit_de_audit_krijgen_het_prognoseprofiel(vraag):
    assert profielnaam(vraag) == "prognose"


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel instroom verwacht het ROA voor mbo 4 zorg?",  # ROA
        "Hoeveel instroom en hoeveel baanopeningen zijn er voor mbo 4 logistiek?",  # baanopeningen
        "Hoe groot is de instroom van schoolverlaters voor mbo 4 zorg?",  # instroom van schoolverlaters
        "Welke ITA hoort bij de instroom in mbo 4 techniek?",  # ITA, de indicator toekomstig arbeidsmarktperspectief
        "Hoeveel gediplomeerden van mbo 4 zorg zijn werkloos?",  # werkloos
        "Hoeveel gediplomeerden van het hbo hebben een vast contract?",  # vast contract
        "Hoeveel schoolverlaters van het mbo hebben een vast dienstverband?",  # vast dienstverband
        "Hoeveel afgestudeerden werken buiten de vakrichting?",  # buiten de vakrichting
    ],
)
def test_een_roa_begrip_wint_van_instroom_en_diplomas(vraag):
    assert profielnaam(vraag) == "prognose"


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel gediplomeerden van mbo 4 zorg zijn werkloos?",
        "En hoeveel van de gediplomeerden werken buiten hun vakrichting?",
    ],
)
def test_wat_schoolverlaters_nu_doen_legt_het_onderwerp_vast(vraag):
    """Werkloosheid, vast dienstverband en werk buiten de vakrichting zijn de SIS: geen vraag naar het onderwerp."""
    assert "onderwerp" not in sleutels(vraag)


def test_de_verwachte_instroom_van_schoolverlaters_is_de_prognose_en_niet_de_sis():
    """ "Instroom van schoolverlaters tot 2030" is een deel van de prognose: de regio blijft daarom een vraag."""
    vraag = "Wat is volgens het ROA de verwachte instroom van schoolverlaters tot 2030 voor mbo 4 verpleegkunde?"
    assert sleutels(vraag) == ["regio"]


@pytest.mark.parametrize(
    ("vraag", "profiel"),
    [
        ("Hoeveel mbo-4 eerstejaars waren er in 2024?", "instroom"),
        ("Hoeveel diploma's mbo 4 in 2024?", "diplomas"),
        # Schoolverlaters uit het vmbo die in het mbo instromen: instroom, geen ROA.
        ("Hoe groot is de instroom van vmbo-schoolverlaters in het mbo in 2024?", "instroom"),
        # Werkloos zonder gediplomeerden of schoolverlaters is geen vraag aan de SIS.
        ("Hoeveel werklozen telt Nederland?", None),
    ],
)
def test_een_gewone_instroom_of_diplomavraag_houdt_haar_profiel(vraag, profiel):
    assert profielnaam(vraag) == profiel


# ── Elke schrijfwijze van een mbo-niveau legt de indeling vast (#1609) ─────────
# Live: "…voor mbo-4 Verzorgende IG…" kreeg "Per opleidingsniveau of per sector?"; "mbo 4" en "mbo4" niet.

_VERZORGENDE = "Wat is het arbeidsmarktperspectief tot 2030 voor {} Verzorgende IG in de regio Rijnmond?"


@pytest.mark.parametrize("niveau", MBO4_SCHRIJFWIJZEN)
def test_elke_schrijfwijze_van_mbo_4_geeft_dezelfde_vragen_als_mbo_4(niveau):
    vraag = _VERZORGENDE.format(niveau)
    assert profielnaam(vraag) == "prognose"
    assert aanbevolen(vraag) == aanbevolen(_VERZORGENDE.format("mbo 4"))
    assert "indeling" not in sleutels(vraag)


@pytest.mark.parametrize("niveau", ["mbo-3", "Mbo3", "mbo-niveau 2"])
def test_een_ander_mbo_niveau_in_elke_schrijfwijze_legt_de_indeling_vast(niveau):
    assert "indeling" not in sleutels(f"Wat is de baankans voor {niveau} Pedagogisch werk?")
