"""Jaarresultaat, diplomaresultaat en nieuwe vsv'ers op Mijn instelling (#1537).

De rendementlading van een mbo-instelling krijgt het veld `jaardocument`: de uitkomst van DUO's indicatoren per
instelling uit dezelfde functie als de chattool (`tools.mbo_indicatoren.indicatoren_van`), dus dezelfde getallen,
definities, vergelijkingsgroep en bron. Het bestand is de nagebouwde editie 2026 van tests/test_mbo_indicatoren.py; de
DUO-bestanden van het dashboard komen uit de bevroren fixtures. Hbo en wo krijgen geen veld; een onbereikbare
DUO-pagina is een gat in `niet_beschikbaar`, en de rest van de lading blijft gelijk.
"""

import httpx
import pytest

from data import instellingen
from data.dashboards import rendement
from tests.test_mbo_indicatoren import _URL, _editie
from tools import mbo_indicatoren
from tools.rendement_mbo import get_rendement_mbo

pytestmark = pytest.mark.usefixtures("duo_fixtures", "arbeidsmarkt_fixtures")

_ROC_MN = "ROC Midden Nederland"
_ONDERDEEL = "Jaarresultaat, diplomaresultaat en nieuwe vsv'ers (DUO)"


@pytest.fixture
def editie_2026(monkeypatch):
    gelezen = _editie()
    monkeypatch.setattr(mbo_indicatoren, "editie", lambda: gelezen)
    return gelezen


def _laatste(reeks: list[dict]) -> dict:
    return reeks[-1]


def test_roc_midden_nederland_krijgt_de_acceptatiewaarden_van_727(editie_2026):
    uit = rendement.load_dashboard_rendement(_ROC_MN)

    jd = uit["jaardocument"]
    assert jd["instelling"] == {"naam": _ROC_MN, "instellingscode": "25LH"}
    assert _laatste(jd["jaarresultaat"]) == {
        "schooljaar": "2024/25",
        "instelling": 70.1,
        "vergelijkingsgroep": 71.8,
        "verschil_procentpunt": -1.7,
    }
    assert _laatste(jd["diplomaresultaat"]) == {
        "schooljaar": "2024/25",
        "instelling": 70.6,
        "vergelijkingsgroep": 72.4,
        "verschil_procentpunt": -1.8,
    }
    assert _laatste(jd["nieuwe_vsv"])["voorlopig"] is True
    # De landelijke groep van DUO, niet de regionale vergelijkingsgroep van het dashboard.
    assert jd["vergelijkingsgroep"] == {"code": "ROC", "omschrijving": "roc's (ROC en ROCV)"}
    assert jd["bron"] == {
        "naam": "DUO, Indicatoren per instelling (jaardocument mbo)",
        "url": _URL,
        "editie": 2026,
        "peildatum": "1 oktober 2025",
    }
    assert jd["definities"] == mbo_indicatoren.DEFINITIES
    # De noot van de chattool is een instructie aan het taalmodel: die hoort niet in het dashboard.
    assert "noot" not in jd
    assert "niet_beschikbaar" not in uit


def test_dezelfde_getallen_als_de_chattool(editie_2026):
    profiel = instellingen.instellingsprofiel(_ROC_MN)
    assert profiel is not None
    uit = rendement.load_dashboard_rendement(_ROC_MN)["jaardocument"]

    chat = mbo_indicatoren.indicatoren_van(profiel)
    assert chat is not None
    for indicator in mbo_indicatoren.DEFINITIES:
        assert uit[indicator] == chat[indicator]


def test_het_bronblok_noemt_de_indicatoren_met_editie(editie_2026):
    bronnen = rendement.load_dashboard_rendement(_ROC_MN)["bronnen"]

    regel = next(b for b in bronnen if b["dataset"] == mbo_indicatoren.DATASET)
    assert regel["bron"] == "DUO"
    assert regel["titel"] == mbo_indicatoren.BRONTITEL
    assert regel["url"] == _URL
    assert regel["editie"] == 2026 and regel["peilmoment"] == "editie 2026"
    assert regel["peildatum"] == "1 oktober 2025"


@pytest.mark.parametrize("naam", ["Hogeschool Utrecht", "Universiteit Utrecht"])
def test_hbo_en_wo_hebben_geen_jaardocument(editie_2026, naam):
    uit = rendement.load_dashboard_rendement(naam)

    assert uit["gevonden"] is True and uit["type"] == "ho"
    assert "jaardocument" not in uit


def test_een_onbereikbare_duo_pagina_is_een_gat_en_de_rest_blijft(editie_2026, monkeypatch):
    met = rendement.load_dashboard_rendement(_ROC_MN)

    def onbereikbaar():
        raise mbo_indicatoren.IndicatorenOnbereikbaar("DUO antwoordde niet") from httpx.ConnectError("weg")

    monkeypatch.setattr(mbo_indicatoren, "editie", onbereikbaar)
    zonder = rendement.load_dashboard_rendement(_ROC_MN)

    assert "jaardocument" not in zonder
    assert zonder["niet_beschikbaar"] == [
        {"onderdeel": _ONDERDEEL, "bron": "DUO", "reden": "de bron was niet bereikbaar"}
    ]
    # Geen geschat getal: de rest van de lading is gelijk aan die met het jaardocument.
    weg = {"jaardocument", "niet_beschikbaar", "bronnen"}
    assert {k: v for k, v in zonder.items() if k not in weg} == {k: v for k, v in met.items() if k not in weg}
    assert mbo_indicatoren.DATASET not in {b["dataset"] for b in zonder["bronnen"]}


def test_een_afwijkend_bestand_is_ook_een_gat(editie_2026, monkeypatch):
    def afwijkend():
        raise mbo_indicatoren.IndicatorenAfwijkend("onbekende kop")

    monkeypatch.setattr(mbo_indicatoren, "editie", afwijkend)
    uit = rendement.load_dashboard_rendement(_ROC_MN)

    assert "jaardocument" not in uit
    assert [g["onderdeel"] for g in uit["niet_beschikbaar"]] == [_ONDERDEEL]
    assert uit["gevonden"] is True and uit["type"] == "mbo" and "definitie" in uit


def test_een_instelling_die_niet_in_het_bestand_staat_heeft_geen_veld_en_geen_gat(editie_2026):
    uit = rendement.load_dashboard_rendement("ROC Mondriaan")

    assert uit["gevonden"] is True and uit["type"] == "mbo"
    assert "jaardocument" not in uit
    assert "niet_beschikbaar" not in uit


def test_de_chattool_voor_het_rendement_haalt_het_jaardocument_niet(monkeypatch):
    # Buiten scope van #1537: de uitvoer van get_rendement_mbo blijft gelijk, en zij vraagt DUO's indicatoren niet op.
    monkeypatch.setattr(mbo_indicatoren, "editie", lambda: pytest.fail("de chattool haalt het jaardocument niet"))

    uit = get_rendement_mbo(_ROC_MN)

    assert "jaardocument" not in uit and mbo_indicatoren.BRONTITEL not in uit
