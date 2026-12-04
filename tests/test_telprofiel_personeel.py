"""Het profiel personeel van de universiteiten (#1356): met of zonder het HOOP-gebied Gezondheid.

"Hoeveel medewerkers?" met een universiteit in het profiel gaf het totaal zonder Gezondheid (de standaard van de tool,
besluit #731), en dat stond alleen onderaan. Nu vraagt het formulier het, met "met" aanbevolen zoals het kopcijfer van
UNL, en zet de app de gekozen variant in de Uitgangspunt-regel bovenaan, ook als het model zelf een regel schreef.
De tool geeft bij "zonder" het totaal met Gezondheid ernaast (tests/test_wo_personeel.py).
"""

import json

import pytest
from onderwijsbronnen import unl
from onderwijsbronnen.unl import proefbestand

from agent.telprofielen import PROFIELEN, kies, personeel
from agent.telprofielen.motor import Context
from agent.telprofielen.personeel import MET_GEZO, PERSONEEL, ZONDER_GEZO
from agent.uitgangspunt import KOP, met_uitgangspunt, uitgangspunt
from agent.vaste_vragen import vaste_vragen
from core import config
from data import instellingen
from tests.telprofiel_hulp import controleer_profiel, zet_register
from tools import wo_personeel
from tools.schemas import TOOL_GET_MAAT, TOOL_GET_WO_PERSONEEL

_UNIVERSITEIT = {"instelling": "Universiteit Leiden"}


@pytest.fixture(autouse=True)
def register_en_bron(monkeypatch):
    zet_register(monkeypatch)
    monkeypatch.setattr(config, "WO_PERSONEEL_ENABLED", True)
    monkeypatch.setattr(unl, "haal_op", proefbestand.standaard)
    monkeypatch.setattr(
        instellingen,
        "instellingsprofiel",
        lambda naam: (
            {"naam": "Universiteit Utrecht", "sector": "wo", "instellingscode": "21PD"}
            if " ".join(naam.split()).lower() in {"universiteit utrecht", "uu"}
            else None
        ),
    )
    wo_personeel._wopi.cache_clear()
    yield
    wo_personeel._wopi.cache_clear()


# ── Het formulier ─────────────────────────────────────────────────────────────


def test_hoeveel_medewerkers_met_een_universiteitsprofiel_vraagt_gezondheid():
    [kaart] = vaste_vragen("Hoeveel medewerkers?", _UNIVERSITEIT)
    assert (kaart.slot, kaart.kop) == ("gezo", "Gezondheid")
    labels = [o["label"] for o in kaart.opties]
    assert labels == [MET_GEZO, ZONDER_GEZO]
    assert labels == [
        "Met Gezondheid (zoals het kopcijfer van UNL)",
        "Zonder Gezondheid (onderwijs en onderzoek zonder umc's)",
    ]
    assert [o["label"] for o in kaart.opties if o.get("aanbevolen")] == [MET_GEZO]


def test_het_profiel_staat_na_uitval_en_voor_de_tellingen():
    namen = [p.naam for p in PROFIELEN]
    assert namen.index("personeel") == namen.index("uitval") + 1
    assert namen.index("personeel") < namen.index("studenten")
    controleer_profiel(PERSONEEL)


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel medewerkers heeft de universiteit zonder gezondheid?",
        "Hoeveel personeel werkt er bij de universiteiten, met de umc's?",
        "Hoeveel fte heeft het wo zonder geneeskunde?",
        "Hoeveel medewerkers? Gezondheid: Met Gezondheid (zoals het kopcijfer van UNL)",
    ],
)
def test_een_vraag_die_gezondheid_noemt_krijgt_de_vraag_niet(vraag):
    assert vaste_vragen(vraag, _UNIVERSITEIT) == []
    assert kies(Context(vraag, _UNIVERSITEIT)) is PERSONEEL


@pytest.mark.parametrize(
    ("vraag", "settings"),
    [
        ("Hoeveel medewerkers heeft de universiteit?", {}),
        ("Hoeveel hoogleraren werken er in het wo?", {}),
        ("Hoeveel fte?", {"domein": "wo"}),
    ],
)
def test_herkent_personeel_bij_een_universiteit(vraag, settings):
    assert [k.slot for k in vaste_vragen(vraag, settings)] == ["gezo"]


@pytest.mark.parametrize(
    ("vraag", "settings"),
    [
        ("Hoeveel medewerkers?", {}),  # geen universiteit: geen bron
        ("Hoeveel medewerkers?", {"instelling": "Hogeschool van Amsterdam"}),
        ("Hoeveel medewerkers heeft de HvA?", _UNIVERSITEIT),  # de vraag noemt een hogeschool
        ("Hoeveel studenten heeft de universiteit?", {}),  # geen personeel
    ],
)
def test_geen_personeelsvraag_zonder_universiteit_of_zonder_personeel(vraag, settings):
    assert "gezo" not in [k.slot for k in vaste_vragen(vraag, settings)]


def test_zonder_de_vlag_van_wopi_geen_profiel(monkeypatch):
    monkeypatch.setattr(config, "WO_PERSONEEL_ENABLED", False)
    assert "gezo" not in [k.slot for k in vaste_vragen("Hoeveel medewerkers?", _UNIVERSITEIT)]
    assert personeel.PERSONEEL.herkent is not None


# ── De Uitgangspunt-regel ─────────────────────────────────────────────────────


def _stap(gezo: str) -> tuple[str, str]:
    return TOOL_GET_WO_PERSONEEL, wo_personeel.get_wo_personeel(instelling="Universiteit Utrecht", gezo=gezo)


_ANTWOORD = "De Universiteit Utrecht had op 31-12-2025 6.184,36 fte in dienst."


def test_een_stap_zonder_gezo_zet_zonder_gezondheid_bovenaan():
    tekst = met_uitgangspunt(_ANTWOORD, "Hoeveel medewerkers heeft de UU?", [_stap("excl")])
    eerste = tekst.splitlines()[0]
    assert eerste.startswith(KOP)
    assert "totaal zonder het HOOP-gebied Gezondheid (GEZO)" in eerste


def test_een_stap_met_gezo_zegt_met():
    regel = uitgangspunt("Hoeveel medewerkers heeft de UU?", _ANTWOORD, [_stap("incl")])
    assert regel is not None and "totaal met het HOOP-gebied Gezondheid (GEZO)" in regel
    assert "zonder" not in regel


def test_de_regel_blijft_als_het_model_zelf_een_regel_onderaan_zet():
    eigen = f"{_ANTWOORD}\n\n**Uitgangspunt:** fte zonder GEZO."
    tekst = met_uitgangspunt(eigen, "Hoeveel medewerkers heeft de UU?", [_stap("excl")])
    assert tekst.startswith(f"{KOP} ") and "totaal zonder het HOOP-gebied Gezondheid (GEZO)" in tekst.splitlines()[0]
    assert tekst.count(KOP) == 1


def test_ook_zonder_aanname_van_het_model_staat_het_deel_er():
    regel = uitgangspunt(
        "Hoeveel medewerkers heeft de Universiteit Utrecht in 2025, zonder gezondheid?", _ANTWOORD, [_stap("excl")]
    )
    assert regel == f"{KOP} totaal zonder het HOOP-gebied Gezondheid (GEZO)"


def test_zonder_personeelstool_geen_extra_deel():
    maat = json.dumps({"sector": "wo", "gezo": "excl"})
    regel = uitgangspunt("Hoeveel studenten heeft het wo?", "Er zijn 300.000 studenten.", [(TOOL_GET_MAAT, maat)])
    assert regel is None or "Gezondheid" not in regel
    assert uitgangspunt("Hoeveel medewerkers?", _ANTWOORD, []) is None
