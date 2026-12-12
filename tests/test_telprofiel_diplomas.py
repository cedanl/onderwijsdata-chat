"""Het profiel diploma's en rendement (#1308): kaal, half gevuld en volledig."""

import re
from pathlib import Path

import pytest

from agent.telprofielen import diplomas as profielmodule
from agent.telprofielen import profielvragen
from agent.telprofielen.bepaald import HO, MBO
from agent.telprofielen.diplomas import (
    AANTAL,
    DIPLOMARESULTAAT,
    DIPLOMAS,
    RENDEMENT_4,
    RENDEMENT_5,
    RENDEMENT_7,
    RENDEMENT_MBO,
)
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


# ── Kaal: "Wat is het aandeel gediplomeerden?" ────────────────────────────────

_KAAL = "Wat is het aandeel gediplomeerden?"


def test_kaal_geeft_onderwijs_definitie_soort_of_niveau_en_periode():
    kaarten = vaste_vragen(_KAAL)
    assert [k.slot for k in kaarten] == ["sector", "diploma_ho", "diploma_mbo", "soort", "niveau", "periode"]
    assert [k.alleen_bij and k.alleen_bij["optie"] for k in kaarten] == [None, HO, MBO, HO, MBO, None]


def test_kaal_houdt_de_vaste_regels_aan():
    controleer_vaste_regels(_KAAL)
    controleer_vaste_regels("Hoeveel diploma's?")
    controleer_profiel(DIPLOMAS)


def test_de_regio_valt_af_en_een_rendement_telt_geen_soort():
    assert "regio" not in sleutels(_KAAL)
    assert sleutels("Wat is het rendement?") == ["sector", "termijn", "diploma_mbo", "periode"]


def test_hoeveel_vraagt_een_aantal_en_laat_de_definitie_weg():
    kaarten = vaste_vragen("Hoeveel diploma's?")
    assert [k.slot for k in kaarten] == ["sector", "soort", "niveau", "periode", "regio"]


def test_de_ho_definitie_kent_het_aantal_en_drie_termijnen_voor_het_rendement():
    [kaart] = [k for k in vaste_vragen(_KAAL) if k.slot == "diploma_ho"]
    assert [o["label"] for o in kaart.opties] == [AANTAL, RENDEMENT_4, RENDEMENT_5, RENDEMENT_7]
    assert kaart.opties[0]["aanbevolen"] is True


def test_de_mbo_definitie_kent_het_diplomaresultaat_en_de_diplomas_na_3_jaar_per_eerstejaars():
    """#1336: de maat van het dashboard Mijn instelling is een derde optie, naast het diplomaresultaat van verlaters."""
    [kaart] = [k for k in vaste_vragen(_KAAL) if k.slot == "diploma_mbo"]
    assert [o["label"] for o in kaart.opties] == [AANTAL, DIPLOMARESULTAAT, RENDEMENT_MBO]
    assert RENDEMENT_MBO == "Diploma's na 3 jaar per eerstejaars"
    [optie] = [o for o in kaart.opties if o["label"] == RENDEMENT_MBO]
    beschrijving = optie["beschrijving"]
    assert "per mbo-instelling" in beschrijving.lower() and "eerstejaars" in beschrijving and "DUO" in beschrijving
    assert "niet het diplomaresultaat" in beschrijving.lower()


# ── Half gevuld ───────────────────────────────────────────────────────────────


def test_met_het_hbo_in_de_vraag_valt_de_onderwijsvraag_weg_en_de_voorwaarde_ook():
    kaarten = vaste_vragen("Wat is het aandeel gediplomeerden in het hbo?")
    assert [k.slot for k in kaarten] == ["diploma_ho", "soort", "periode", "regio"]
    assert all(k.alleen_bij is None for k in kaarten)
    assert sleutels("Hoeveel diploma's in het hbo?") == ["soort", "periode", "regio"]


def test_met_het_mbo_in_de_vraag_komen_de_mbo_vragen():
    assert sleutels("Wat is het aandeel gediplomeerden in het mbo?") == ["diploma_mbo", "niveau", "periode", "regio"]


def test_een_rendement_vraagt_de_termijn_of_het_diplomaresultaat_en_legt_soort_mbo_niveau_en_regio_vast():
    assert sleutels("Wat is het rendement van het hbo?") == ["termijn", "periode"]
    assert sleutels("Wat is het rendement van het mbo?") == ["diploma_mbo", "periode"]


def test_een_soort_diploma_of_niveau_in_de_vraag_valt_weg():
    assert sleutels("Wat is het aandeel bachelordiploma's van het hbo in 2023?") == ["diploma_ho", "regio"]
    assert sleutels("Hoeveel diploma's gaf het mbo op niveau 4 in 2023?") == ["regio"]


# ── Volledig ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel bachelordiploma's gaf het hbo in 2023 landelijk?",
        "Wat is het diplomaresultaat van ROC van Amsterdam in 2023?",
        "Wat is het rendement na 5 jaar van het wo landelijk in 2023?",
    ],
)
def test_een_volledig_afgebakende_vraag_krijgt_geen_formulier(vraag):
    assert vaste_vragen(vraag) == []


# ── Met een gevuld profiel ────────────────────────────────────────────────────


def test_een_profiel_met_een_mbo_instelling_laat_precies_onderwijs_en_ho_vragen_vallen():
    kaal = sleutels(_KAAL)
    met = sleutels(_KAAL, {"instelling": "ROC van Amsterdam"})
    assert met == ["diploma_mbo", "niveau", "periode"]
    assert [s for s in kaal if s not in met] == ["sector", "diploma_ho", "soort"]


def test_een_profiel_met_een_ho_instelling_laat_de_mbo_vragen_en_de_regio_vallen():
    met = sleutels(_KAAL, {"instelling": "Hogeschool van Amsterdam"})
    assert met == ["diploma_ho", "soort", "periode"]


# ── Herkenning ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel diploma's?",
        "Hoeveel gediplomeerden had het hbo?",
        "Wat is het aantal afgestudeerden?",
        "Wat is het rendement?",
        "Wat is het slagingspercentage van het mbo?",
    ],
)
def test_het_profiel_herkent_diplomas_en_rendement(vraag):
    assert profielnaam(vraag) == "diplomas"


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat is een mbo-diploma?",  # geen telling
        "Welk diploma heb ik nodig voor de politie?",
        "Hoeveel studenten?",
        "Hoeveel vacatures zijn er voor afgestudeerden?",
        "Wat is het arbeidsmarktperspectief van afgestudeerden?",
        "Hoeveel studenten stoppen zonder diploma?",
    ],
)
def test_een_andere_vraag_krijgt_het_diplomaprofiel_niet(vraag):
    assert profielnaam(vraag) != "diplomas"


def test_de_moduledocstring_noemt_wat_bewust_ontbreekt():
    assert "Bewust niet als optie" in (profielmodule.__doc__ or "")


def test_de_moduledocstring_noemt_de_mbo_optie_en_haar_tool():
    """#1336: de CBS-cohorten van het mbo blijven gearchiveerd, maar de maat van het dashboard is nu een optie."""
    doc = profielmodule.__doc__ or ""
    assert "`get_rendement_mbo`" in doc and RENDEMENT_MBO.lower() in doc.lower()
    bewust_niet = doc.split("Bewust niet als optie")[1]
    assert "gearchiveerd" in bewust_niet and "wel een optie" in bewust_niet
    assert "diplomaresultaat is wat de app kent" not in " ".join(doc.split())


# ── #1368: de rendementsoptie volgt de sector; #1369: "studeerden af" is een telling van diploma's ──


def _beschrijvingen(vraag: str) -> list[str]:
    return [o.get("beschrijving", "") for k in vaste_vragen(vraag) for o in k.opties]


def test_een_rendement_in_het_hbo_noemt_niet_hbo_en_wo_samen():
    beschrijvingen = _beschrijvingen("Wat is het rendement in het hbo?")
    rendement = [b for b in beschrijvingen if "CBS-cohorttabel" in b]
    assert rendement and all("83286NED" in b and "associate degree" in b for b in rendement)
    assert not any("hbo en wo samen" in b for b in beschrijvingen)
    assert not any("bachelorstarters" in b for b in beschrijvingen)


def test_een_rendement_in_het_wo_noemt_de_wo_cohorten():
    rendement = [b for b in _beschrijvingen("Wat is het rendement in het wo?") if "CBS-cohorttabel" in b]
    assert rendement and all("83285NED" in b for b in rendement)


def test_een_rendement_zonder_sector_noemt_hbo_en_wo_samen():
    rendement = [b for b in _beschrijvingen("Wat is het rendement?") if "CBS-cohorttabel" in b]
    assert rendement and all("hbo en wo samen" in b and "83282NED" in b for b in rendement)


@pytest.mark.parametrize(
    "vraag",
    ["Hoeveel studenten studeerden in 2023/24 af aan de RUG?", "Hoeveel studenten studeerden af in het hbo?"],
)
def test_studeerden_af_is_het_diplomaprofiel(vraag):
    assert profielnaam(vraag) == "diplomas"


def test_studeerden_af_vraagt_geen_personen_of_inschrijvingen():
    kaarten = profielvragen("Hoeveel studenten studeerden in 2023/24 af aan de RUG?", {}) or []
    assert "Tel je personen of inschrijvingen?" not in [k.vraag for k in kaarten]


@pytest.mark.parametrize("vraag", ["Wat is het studiesucces van onze instelling?", "Hoeveel studenten slagen bij ons?"])
def test_studiesucces_en_slagen_blijven_diplomas(vraag):
    assert profielnaam(vraag) == "diplomas"


# ── Elke schrijfwijze van een mbo-niveau is het mbo en legt het niveau vast (#1609) ──
# Live: "Hoeveel mbo-4 gediplomeerden Horeca…" kreeg "Welk mbo-niveau? Alle niveaus samen*", "Hoeveel mbo4
# gediplomeerden Horeca…" kreeg "Diploma's in welk onderwijs? Hoger onderwijs (hbo en wo)*".

_HORECA = "Hoeveel {} gediplomeerden Horeca waren er?"


@pytest.mark.parametrize("niveau", MBO4_SCHRIJFWIJZEN)
def test_elke_schrijfwijze_van_mbo_4_geeft_dezelfde_vragen_als_mbo_4(niveau):
    vraag = _HORECA.format(niveau)
    assert profielnaam(vraag) == "diplomas"
    assert aanbevolen(vraag) == aanbevolen(_HORECA.format("mbo 4"))
    assert not {"sector", "niveau"} & set(sleutels(vraag))


@pytest.mark.parametrize("niveau", ["mbo-4", "mbo4"])
def test_geen_aanbeveling_voor_hoger_onderwijs_of_alle_niveaus_bij_mbo4(niveau):
    gekozen = {label for _, labels in aanbevolen(_HORECA.format(niveau)) for label in labels}
    assert not gekozen & {HO, "Alle niveaus samen"}


def test_mbo4_is_een_mbo_woord_voor_de_sector():
    """`_WOORD_MBO` (bepaald.py) telt "mbo4" mee: zonder dat werd het hoger onderwijs aanbevolen."""
    kaarten = profielvragen("Wat is het rendement van mbo4 Horeca?", {}) or []
    assert "sector" not in [k.slot for k in kaarten]
    assert "diploma_mbo" in [k.slot for k in kaarten]


def test_een_procent_achter_niveau_is_geen_mbo_niveau():
    assert "niveau" in sleutels("Hoeveel gediplomeerden in het mbo? Ligt het niveau 4% hoger?")


def test_er_is_een_gedeelde_regex_voor_het_mbo_niveau():
    """Prognose, diploma's en uitval lezen het mbo-niveau uit `bepaald.MBO_NIVEAU`, niet uit een eigen variant."""
    map_ = Path(profielmodule.__file__).parent
    for naam in ("prognose.py", "diplomas.py", "uitval.py"):
        bron = (map_ / naam).read_text(encoding="utf-8")
        assert not re.search(r"mbo \?\[", bron), naam
        assert "MBO_NIVEAU" in bron, naam
