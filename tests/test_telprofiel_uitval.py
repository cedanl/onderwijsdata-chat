"""Het profiel uitval en voortijdig schoolverlaten (#1308): kaal, half gevuld en volledig."""

import pytest

from agent.telprofielen import profielvragen
from agent.telprofielen import uitval as profielmodule
from agent.telprofielen.uitval import CBS_VSV, DUO_VSV, HEEL_MBO, PER_LEERWEG, PER_NIVEAU, UITVAL
from agent.vaste_vragen import vaste_vragen
from tests.telprofiel_hulp import controleer_profiel, controleer_vaste_regels, profielnaam, sleutels, zet_register


@pytest.fixture(autouse=True)
def register(monkeypatch):
    zet_register(monkeypatch)


# ── Kaal: "Hoeveel vsv'ers zijn er?" ──────────────────────────────────────────


def test_kaal_geeft_definitie_deel_van_het_mbo_en_periode():
    kaarten = vaste_vragen("Hoeveel vsv'ers zijn er?")
    assert [k.slot for k in kaarten] == ["uitval", "deel", "periode"]
    assert [k.alleen_bij and k.alleen_bij["optie"] for k in kaarten] == [None, CBS_VSV, None]


def test_kaal_houdt_de_vaste_regels_aan():
    controleer_vaste_regels("Hoeveel vsv'ers zijn er?")
    controleer_vaste_regels("Hoeveel uitval is er in het mbo?")
    controleer_profiel(UITVAL)


def test_de_opties_noemen_de_bronnen_die_de_app_kent():
    kaarten = {k.slot: k for k in vaste_vragen("Hoeveel vsv'ers zijn er?")}
    assert [o["label"] for o in kaarten["uitval"].opties] == [CBS_VSV, DUO_VSV]
    assert "andere cijfers" in kaarten["uitval"].opties[1]["beschrijving"]
    assert [o["label"] for o in kaarten["deel"].opties] == [HEEL_MBO, PER_NIVEAU, PER_LEERWEG]


# ── Half gevuld ───────────────────────────────────────────────────────────────


def test_landelijk_in_de_vraag_kiest_de_cbs_telling_en_laat_de_voorwaarde_los():
    kaarten = vaste_vragen("Hoeveel vsv'ers zijn er landelijk in 2023/24?")
    assert [k.slot for k in kaarten] == ["deel"] and kaarten[0].alleen_bij is None


def test_een_mbo_instelling_in_de_vraag_kiest_de_duo_telling():
    assert sleutels("Hoeveel nieuwe vsv'ers heeft ROC van Amsterdam?") == ["periode"]


def test_een_niveau_of_leerweg_in_de_vraag_laat_het_deel_weg():
    assert sleutels("Hoeveel vsv'ers zijn er op niveau 2?") == ["uitval", "periode"]
    assert sleutels("Hoeveel vsv'ers zijn er in de bol?") == ["uitval", "periode"]


def test_een_periode_in_de_vraag_valt_weg():
    assert sleutels("Hoeveel vsv'ers waren er in 2023/24?") == ["uitval", "deel"]


# ── Volledig ──────────────────────────────────────────────────────────────────


def test_een_volledig_afgebakende_vraag_krijgt_geen_formulier():
    assert vaste_vragen("Hoeveel vsv'ers had het mbo op niveau 4 in 2023/24 landelijk?") == []


def test_een_vraag_over_uitval_in_het_ho_krijgt_geen_formulier_want_er_is_geen_bron():
    assert vaste_vragen("Hoeveel uitval is er in het hbo?") == []
    assert vaste_vragen("Hoeveel studenten stoppen na het eerste jaar in het wo?") == []
    assert sleutels("Hoeveel uitval is er?", {"domein": "hbo"}) == []


# ── Met een gevuld profiel ────────────────────────────────────────────────────


def test_een_profiel_met_een_mbo_instelling_kiest_de_duo_telling_en_laat_het_deel_vallen():
    kaal = sleutels("Hoeveel vsv'ers zijn er?")
    met = sleutels("Hoeveel vsv'ers zijn er?", {"instelling": "ROC van Amsterdam"})
    assert met == ["periode"]
    assert [s for s in kaal if s not in met] == ["uitval", "deel"]


def test_een_profiel_met_alleen_het_mbo_als_domein_bepaalt_niets():
    assert sleutels("Hoeveel vsv'ers zijn er?", {"domein": "mbo"}) == sleutels("Hoeveel vsv'ers zijn er?")


# ── Herkenning ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel vsv'ers zijn er?",
        "Wat is het percentage voortijdig schoolverlaters?",
        "Hoeveel uitval is er in het mbo?",
        "Hoeveel studenten stoppen met hun opleiding?",
        "Hoeveel studenten switchen van studie?",
    ],
)
def test_het_profiel_herkent_uitval(vraag):
    assert profielnaam(vraag) == "uitval"


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat betekent vsv?",  # een uitleg, geen cijfers
        "Waarom is er uitval?",  # een waarom-vraag
        "Wat doen schoolverlaters nu?",  # schoolverlaters is de SIS van ROA
        "Hoe stop ik met roken?",
        "Hoeveel studenten?",
    ],
)
def test_een_andere_vraag_krijgt_het_uitvalprofiel_niet(vraag):
    assert profielnaam(vraag) != "uitval" or vaste_vragen(vraag) == []


def test_de_moduledocstring_noemt_wat_bewust_ontbreekt():
    assert "Bewust niet als optie" in (profielmodule.__doc__ or "")


# ── #1369: "valt uit", "vallen uit" en "stopt" kiezen uitval, ook met eerstejaars of studiesucces ──


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten vallen uit in het mbo?",
        "Hoeveel procent van de mbo-studenten valt uit?",
        "Hoeveel procent van de mbo-studenten stopt met de opleiding?",
        "Hoeveel procent van de eerstejaars valt uit bij HU?",
        "Hoeveel procent uitval is er bij eerstejaars in het hbo?",
    ],
)
def test_het_werkwoord_kiest_uitval(vraag):
    assert profielnaam(vraag) == "uitval"


def test_studiesucces_met_uitval_vraagt_geen_termijn():
    vraag = (
        "Wat is het studiesucces van hbo-bachelorstudenten bij Hogeschool Utrecht: hoeveel procent valt uit in het "
        "eerste jaar?"
    )
    assert profielnaam(vraag) == "uitval"
    kaarten = profielvragen(vraag, {}) or []
    assert "Na hoeveel jaar tel je het rendement?" not in [k.vraag for k in kaarten]


def test_uitval_in_het_ho_vraagt_niets():
    assert profielvragen("Hoeveel studenten vallen uit in het hbo?", {}) == []


@pytest.mark.parametrize(
    "vraag, profiel",
    [
        ("Hoeveel eerstejaars waren er in 2024/25 bij HU?", "instroom"),
        ("Hoeveel studenten vallen onder de groep uit Utrecht?", "studenten"),
        ("Hoe stop ik met roken?", None),
    ],
)
def test_geen_uitval_zonder_uitvalwoord(vraag, profiel):
    assert profielnaam(vraag) == profiel


# ── Definitie en ho-besluit (#1405, #1406) ────────────────────────────────────


def test_de_cbs_optie_zegt_dat_ocw_duo_een_andere_definitie_en_populatie_telt():
    [kaart] = [k for k in vaste_vragen("Hoeveel vsv'ers zijn er?") if k.slot == "uitval"]
    beschrijving = kaart.opties[0]["beschrijving"]
    assert kaart.opties[0]["label"] == CBS_VSV
    assert "OCW/DUO" in beschrijving and "andere definitie en populatie" in beschrijving


def test_besluit_ho_uitval_is_een_verwijzing_zonder_formulier():
    # Besluit (b): een hbo/wo-uitvalvraag krijgt geen formulier; de systeemprompt verwijst naar de VH.
    assert "Besluit (#1406)" in (profielmodule.__doc__ or "")
    vraag = (
        "Hoeveel procent van de eerstejaars in het hbo valt uit na het eerste jaar? Ik zie bij de Vereniging "
        "Hogescholen een ander cijfer dan vorig jaar."
    )
    assert vaste_vragen(vraag) == []
    assert profielvragen(vraag, {}) == []
