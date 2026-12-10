"""Checklist en rapportbronnen noemen het DUO-bestand dat het laden koos, ook met `resource` als tekst (#1483).

Het model geeft `resource` vaak als tekst ("1"). Het laden leest dat als index (`cijferresource`, #944); de bronregel
van de checklist en de rapportbronnen las het als naamdeel en noemde zo het hoofdgroep-bestand van 2021 waar het
soorten-instroom-bestand geladen was, en bij "7" en "9" geen bestand. Op de echte catalogus.
"""

import pytest

from agent.datasetcontext import sources_from_recipe
from agent.plankaart import _regel, _selectie
from tools.catalog import resource_titel

_DS = "instromende-mbo-studenten"


def _bronregel(resource) -> str:
    [bron] = sources_from_recipe([{"name": "get_duo_data", "arguments": {"dataset_id": _DS, "resource": resource}}])
    return bron


@pytest.mark.parametrize("resource", ["1", "3", "5", "7", "9"])
def test_de_bronregel_noemt_het_bestand_van_het_laden(resource):
    naam = resource_titel(_DS, int(resource))

    assert naam
    assert _bronregel(resource).endswith(f", {naam}")
    assert _bronregel(resource) == _bronregel(int(resource))


@pytest.mark.parametrize(("resource", "jaar"), [("7", "2024"), ("9", "2025")])
def test_zeven_en_negen_noemen_de_bestanden_van_2024_en_2025(resource, jaar):
    assert _bronregel(resource).rsplit(", ", 1)[-1].startswith(jaar)


def test_de_plankaart_noemt_hetzelfde_bestand():
    regels = _selectie({"tool": "get_duo_data", "args": {"dataset_id": _DS, "resource": "1"}}, {})
    assert _regel("bestand", resource_titel(_DS, 1)) in regels
