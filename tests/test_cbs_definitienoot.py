"""Het landelijke vsv-cijfer van CBS draagt een vaste definitienoot (#1405).

85368NED telt jongeren zonder startkwalificatie anders dan het cijfer nieuwe vsv'ers dat OCW/DUO publiceert; het model
gaf het CBS-cijfer uit als het OCW-cijfer. Een andere tabel draagt de noot niet.
"""

import json
from unittest.mock import patch

import pytest

from tools.cbs import get_cbs_data

_NOOT = (
    "Niet het cijfer nieuwe vsv'ers van OCW/DUO: andere definitie en populatie "
    "(bekostigd, DUO-registratie, leeftijdsgrens); dat ligt lager."
)


def _laad(dataset: str, rij: dict) -> dict:
    defs = {"Perioden": {"type": "TimeDimension"}, "Totaal_1": {"type": "Topic"}}
    with (
        patch("tools.cbs.data", return_value=[{"Perioden": "2023SJ00", "Totaal_1": 1, **rij}]),
        patch("tools.cbs.definitions", return_value=defs),
    ):
        return json.loads(get_cbs_data(dataset))


@pytest.mark.usefixtures("zonder_scopegrens")
def test_85368ned_draagt_de_definitienoot():
    resultaat = _laad("85368NED", {"Onderwijssoort": "A025290"})
    assert "error" not in resultaat, resultaat
    assert resultaat["definitienoot"] == _NOOT


@pytest.mark.usefixtures("zonder_scopegrens")
def test_een_andere_tabel_draagt_haar_niet():
    resultaat = _laad("83286NED", {})
    assert "error" not in resultaat, resultaat
    assert "definitienoot" not in resultaat
