"""Het definitieblok van een rapport komt uitsluitend uit de bron (#329, #402, #422)."""

import json

import pandas as pd
import pytest

from agent.report import _parse_spec_from_response
from agent.report_definities import definities_uit_bron, mbo_definities
from agent.report_vergelijken import vergelijken
from tools import store
from tools.mbo_indicatoren import DEFINITIES, MATEN
from tools.schemas import TOOL_COMPUTE_KPI, TOOL_GET_MBO_INDICATOREN
from tools.store import KeyMeta

_TELLING = "Ingeschrevenen: personen, één keer geteld in het hele domein hoger onderwijs."
_KEY = "duo:p01hoinges:3:sel"
_VORMEN = {"begrip": "Opleidingsvorm", "definitie": "VT = voltijd, DT = deeltijd, DU = duaal"}


@pytest.fixture(autouse=True)
def _selectie():
    store.clear()
    store.put(
        _KEY,
        pd.DataFrame({"STUDIEJAAR": [2024], "AANTAL": [27135]}),
        KeyMeta(bron="duo", dataset="p01hoinges", teldefinitie=_TELLING),
    )
    yield
    store.clear()


def _datasets() -> list[dict]:
    return [{"data_key": _KEY}]


def _spec(**velden):
    antwoord = json.dumps({"title": "Ingeschrevenen Universiteit Twente", "conclusie": "c", **velden})
    return _parse_spec_from_response(antwoord, [], {"datasets": _datasets(), "topic": "Twente"})


def test_teldefinitie_en_opleidingsvormen_komen_letterlijk_uit_de_bron():
    definities = definities_uit_bron(_datasets(), "Voltijd en deeltijd per jaar")

    assert definities == [{"begrip": "Telling (p01hoinges)", "definitie": _TELLING}, _VORMEN]


@pytest.mark.parametrize("tekst", ["per OPLEIDINGSVORM", "het aandeel DU", "Deeltijdstudenten", "duaal"])
def test_opleidingsvorm_als_het_rapport_erover_gaat(tekst):
    assert _VORMEN in definities_uit_bron(_datasets(), tekst)


@pytest.mark.parametrize("tekst", ["Ingeschrevenen per jaar", '{"dtick": 1, "dus": 2}'])
def test_geen_opleidingsvorm_als_het_rapport_er_niet_over_gaat(tekst):
    assert _VORMEN not in definities_uit_bron(_datasets(), tekst)


def test_twente_rapport_zonder_opleidingsvorm_toont_alleen_de_telling():
    """CH-15: naast de brondefinitie een modelbegrip 'Ingeschrevene' en een irrelevante opleidingsvorm."""
    spec = _spec(
        definities=[{"begrip": "Ingeschrevene", "definitie": "Student met een inschrijving"}],
        conclusie="Het aantal ingeschrevenen bij de Universiteit Twente daalde.",
    )

    # Na de telling volgt het vaste blok over vergelijken met eigen cijfers (#736), ook uit code.
    assert spec.definities == [{"begrip": "Telling (p01hoinges)", "definitie": _TELLING}, *vergelijken(_datasets())]


def test_het_model_schrijft_geen_definities_meer():
    kwaad = {"begrip": "Voltijd", "definitie": "per opleidingsvorm geteld"}
    eerstejaars = {"begrip": "Eerstejaars", "definitie": "Student die voor het eerst staat ingeschreven"}

    assert _spec(definities=[kwaad, eerstejaars]).definities == _spec().definities


def test_opleidingsvorm_in_een_grafiek_telt_mee():
    figuur = json.dumps({"data": [{"x": ["VT", "DT"], "y": [1, 2]}], "layout": {}})
    antwoord = json.dumps({"title": "Ingeschrevenen", "conclusie": "c"})
    spec = _parse_spec_from_response(antwoord, [figuur], {"datasets": _datasets(), "topic": "Twente"})

    assert _VORMEN in spec.definities


def test_zonder_metadata_geen_definities():
    store.clear()
    assert definities_uit_bron(_datasets(), "voltijd") == []


# #1518: de definities van de mbo-indicatoren staan in de uitvoer van get_mbo_indicatoren, niet in de store.
def _reeks(waarde: float) -> list[dict]:
    return [{"schooljaar": "2024/25", "instelling": waarde, "vergelijkingsgroep": 72.4, "verschil_procentpunt": -1.8}]


def _mbo_bewijs(**velden) -> dict:
    uitvoer = {
        "dataset": "duo:mbo_indicatoren",
        "instelling": {"naam": "ROC Midden Nederland", "instellingscode": "25LH"},
        "jaarresultaat": _reeks(70.1),
        "diplomaresultaat": _reeks(70.6),
        "nieuwe_vsv": _reeks(5.2),
        "definities": DEFINITIES,
        **velden,
    }
    return {
        "tool": TOOL_GET_MBO_INDICATOREN,
        "argumenten": {"instelling": "ROC Midden Nederland"},
        "resultaat": json.dumps(uitvoer),
    }


_MBO_TEKST = "Het diplomaresultaat is 70,6% en het aandeel vsv 5,2%."
_DIPLOMA = {"begrip": MATEN["diplomaresultaat"], "definitie": DEFINITIES["diplomaresultaat"]}
_VSV = {"begrip": MATEN["nieuwe_vsv"], "definitie": DEFINITIES["nieuwe_vsv"]}


def test_de_mbo_indicatoren_die_het_rapport_noemt_krijgen_hun_definitie_uit_de_tooluitvoer():
    definities = mbo_definities([_mbo_bewijs()], _MBO_TEKST)

    assert definities == [_DIPLOMA, _VSV]
    assert not any(d["begrip"] == MATEN["jaarresultaat"] for d in definities)


@pytest.mark.parametrize("tekst", ["Nieuwe vsv'ers: 5,2%", "het aandeel nieuwe_vsv", "voortijdige schoolverlaters"])
def test_vsv_als_label_sleutel_of_in_woorden(tekst):
    assert mbo_definities([_mbo_bewijs()], tekst) == [_VSV]


def test_de_definitie_komt_uit_het_bewijs_en_zonder_bewijs_is_er_geen():
    eigen = {"diplomaresultaat": "Tekst zoals de tool hem gaf."}

    assert mbo_definities([_mbo_bewijs(definities=eigen)], "diplomaresultaat") == [
        {"begrip": MATEN["diplomaresultaat"], "definitie": "Tekst zoals de tool hem gaf."}
    ]
    assert mbo_definities([], _MBO_TEKST) == []
    kpi = {"tool": TOOL_COMPUTE_KPI, "argumenten": {}, "resultaat": json.dumps({"definities": DEFINITIES})}
    assert mbo_definities([kpi], _MBO_TEKST) == []


def test_een_tweede_instelling_geeft_geen_dubbele_definitie():
    assert mbo_definities([_mbo_bewijs(), _mbo_bewijs()], "diplomaresultaat") == [_DIPLOMA]


def test_het_definitieblok_van_het_rapport_noemt_de_mbo_indicatoren_uit_het_gesprek():
    """Het model schrijft geen definitie; de rapportbouw zet ze uit het rekenbewijs (`context["berekeningen"]`)."""
    model = {"begrip": "Jaarresultaat", "definitie": "Door het model bedacht."}
    antwoord = json.dumps({"conclusie": _MBO_TEKST, "definities": [model]})
    context = {"datasets": _datasets(), "topic": "ROC Midden Nederland", "berekeningen": [_mbo_bewijs()]}

    spec = _parse_spec_from_response(antwoord, [], context)

    assert _DIPLOMA in spec.definities and _VSV in spec.definities
    assert not any(d["begrip"] == MATEN["jaarresultaat"] for d in spec.definities)
    assert _DIPLOMA not in _parse_spec_from_response(antwoord, [], {**context, "berekeningen": []}).definities
