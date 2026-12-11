"""Een beurt waarvan het antwoord stopte vóór de controle, heet in de checklist van het rapport niet gecontroleerd (#1618).

De stopknop en de tijdsgrens sluiten het antwoord af zonder antwoordcontrole (agent/run.py); de geschiedenis houdt dan
wat er stond met de afbreekmarkering (`history.afgebroken_beurt`). De data van die beurt bleef in de checklist staan
als elke andere beurt met data. Nu krijgt zo'n beurt `niet_gecontroleerd`, zodat de app het bij de vraag zegt.
"""

import pytest

from agent.history import afgebroken_beurt
from agent.rapportselectie import beurten_met_data
from tests.test_rapportselectie import _CBS, _LAAD_CBS, _LAAD_UU, _UU, _antwoord, _frame, _laad, _vraag
from tools import store
from tools.store import KeyMeta

_V1 = "Hoeveel studenten heeft de UU?"
_V2 = "En hoeveel heeft het CBS?"


@pytest.fixture
def sessie():
    store.put(_UU, _frame(300), KeyMeta("duo", "p01hoinges", resource=3))
    store.put(_CBS, _frame(500), KeyMeta("cbs", "83285NED"))
    s: dict = {"username": "tester"}
    _vraag(s, _V1)
    _laad(s, _UU, _LAAD_UU)
    _antwoord(s, "Er zijn 27.135 studenten.")
    _vraag(s, _V2)
    _laad(s, _CBS, _LAAD_CBS)
    return s


def test_een_gestopt_antwoord_maakt_de_beurt_niet_gecontroleerd(sessie):
    sessie["messages"].append(afgebroken_beurt("Het CBS telt 12.345"))

    eerste, tweede = beurten_met_data(sessie)

    assert tweede["niet_gecontroleerd"] is True
    assert "niet_gecontroleerd" not in eerste


def test_een_stop_tijdens_de_stappen_zonder_tekst_ook(sessie):
    sessie["messages"].append(afgebroken_beurt())

    assert beurten_met_data(sessie)[1]["niet_gecontroleerd"] is True


def test_een_gewoon_antwoord_is_gecontroleerd(sessie):
    _antwoord(sessie, "Het CBS telt 12.345 studenten.")

    assert all("niet_gecontroleerd" not in item for item in beurten_met_data(sessie))


def test_het_laatste_antwoord_van_de_beurt_telt(sessie):
    sessie["messages"].append(afgebroken_beurt("Het CBS telt"))
    _antwoord(sessie, "Het CBS telt 12.345 studenten.")

    assert "niet_gecontroleerd" not in beurten_met_data(sessie)[1]
