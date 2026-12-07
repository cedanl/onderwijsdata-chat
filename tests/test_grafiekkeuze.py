"""Eén regel voor het grafiektype (#996): `chart_type="auto"` in create_plot en het rapportvenster lezen dezelfde.

`grafiekkeuze` geeft de passende typen, het aanbevolen type en de reden; `resolve_chart_type(..., "auto", ...)` geeft
precies dat aanbevolen type. Er is geen tweede lijst regels.
"""

import pandas as pd
import pytest

from tools import store
from tools.plot import (
    GRAFIEKLABELS,
    MAX_TAARTPUNTEN,
    Grafiekkeuze,
    _infer_chart_type,
    create_plot,
    grafiekkeuze,
    grafiekregel,
    resolve_chart_type,
)


def _rijen(x: str, waarden: list, color_by: str | None = None, groepen: list | None = None) -> list[dict]:
    rijen = []
    for i, waarde in enumerate(waarden):
        rij = {x: waarde, "AANTAL": 100 + i}
        if color_by:
            rij[color_by] = (groepen or ["a"])[i % len(groepen or ["a"])]
        rijen.append(rij)
    return rijen


# (naam, data, x, color_by, is_share, opties, aanbevolen)
_TABEL = [
    ("tijd-as", _rijen("JAAR", [2021, 2022, 2023]), "JAAR", None, False, ("line", "bar"), "line"),
    ("tijd-as-aandeel", _rijen("STUDIEJAAR", [2021, 2022, 2023]), "STUDIEJAAR", None, True, ("line", "bar"), "line"),
    ("tijd-as-groepen", _rijen("JAAR", [2021, 2022] * 3, "SECTOR", ["ho", "mbo"]), "JAAR", "SECTOR", True,
     ("line", "bar"), "line"),
    ("aandeel-vijf", _rijen("NIVEAU", list("abcde")), "NIVEAU", None, True, ("bar", "pie"), "pie"),
    ("aandeel-zes", _rijen("NIVEAU", list("abcdef")), "NIVEAU", None, True, ("bar",), "bar"),
    ("categorieen", _rijen("SECTOR", list("abc")), "SECTOR", None, False, ("bar",), "bar"),
    ("groepen-aandeel-drie", _rijen("SECTOR", list("abcdefgh"), "GESLACHT", ["m", "v", "x"]), "SECTOR", "GESLACHT",
     True, ("bar", "pie"), "pie"),
    ("groepen-aandeel-zes", _rijen("SECTOR", list("abcdef"), "REGIO", list("uvwxyz")), "SECTOR", "REGIO", True,
     ("bar",), "bar"),
    ("groepen", _rijen("SECTOR", list("abcd"), "GESLACHT", ["m", "v"]), "SECTOR", "GESLACHT", False, ("bar",), "bar"),
]  # fmt: skip


@pytest.mark.parametrize(
    ("data", "x", "color_by", "is_share", "opties", "aanbevolen"),
    [t[1:] for t in _TABEL],
    ids=[t[0] for t in _TABEL],
)
def test_de_regel_geeft_opties_en_aanbeveling(data, x, color_by, is_share, opties, aanbevolen):
    keuze = grafiekkeuze(data, x, color_by, is_share)

    assert keuze.opties == opties
    assert keuze.aanbevolen == aanbevolen
    assert keuze.aanbevolen in keuze.opties
    assert keuze.reden.startswith("omdat ")


@pytest.mark.parametrize(
    ("data", "x", "color_by", "is_share"), [(t[1], t[2], t[3], t[4]) for t in _TABEL], ids=[t[0] for t in _TABEL]
)
def test_auto_tekent_het_aanbevolen_type(data, x, color_by, is_share):
    assert (
        resolve_chart_type(data, "auto", x, color_by, is_share) == grafiekkeuze(data, x, color_by, is_share).aanbevolen
    )


def test_auto_en_het_venster_delen_een_functie(monkeypatch):
    """Geen tweede lijst regels: verandert de regel, dan verandert auto mee."""
    import tools.plot as plot

    monkeypatch.setattr(plot, "grafiekregel", lambda *a, **k: Grafiekkeuze(("line", "bar"), "line", "omdat test"))

    assert resolve_chart_type(_rijen("SECTOR", list("abc")), "auto", "SECTOR") == "line"
    assert _infer_chart_type("SECTOR") == "line"


def test_een_aandeel_met_meer_dan_vijf_categorieen_wordt_onder_auto_een_staafgrafiek():
    """Was een taart van zes of meer punten: auto telde de groepen van color_by, zonder color_by altijd één."""
    data = _rijen("INSTELLING", [f"inst{i}" for i in range(MAX_TAARTPUNTEN + 1)])

    assert resolve_chart_type(data, "auto", "INSTELLING", None, True) == "bar"
    assert resolve_chart_type(data[:MAX_TAARTPUNTEN], "auto", "INSTELLING", None, True) == "pie"


@pytest.mark.parametrize("x", ["JAAR", "STUDIEJAAR", "PERIODEN", "STUDIEJAAR_LABEL"])
@pytest.mark.parametrize("is_share", [False, True])
def test_een_tijdreeks_heeft_nooit_een_taart(x, is_share):
    keuze = grafiekkeuze(_rijen(x, [2022, 2023]), x, None, is_share)

    assert "pie" not in keuze.opties
    assert keuze.reden == "omdat de as schooljaren/jaren is"


def test_stromen_en_kaart():
    stroom = grafiekregel("", None, stroom=True)
    kaart = grafiekregel("", None, kaart=True)

    assert (stroom.opties, stroom.aanbevolen) == (("sankey", "bar"), "sankey")
    assert stroom.reden == "omdat de data stromen van herkomst naar bestemming zijn"
    assert (kaart.opties, kaart.aanbevolen) == (("kaart", "bar"), "kaart")


def test_zonder_data_geen_taart():
    """Zonder data is het aantal punten niet bekend: dan is een taart niet te verantwoorden."""
    keuze = grafiekkeuze(None, "NIVEAU", None, True)

    assert keuze.opties == ("bar",)


def test_elk_type_heeft_een_nederlandse_naam():
    typen = {s for t in _TABEL for s in t[5]} | {"sankey", "kaart"}

    assert {GRAFIEKLABELS[s] for s in typen} == {
        "Lijngrafiek",
        "Staafgrafiek",
        "Taartdiagram",
        "Sankey-diagram",
        "Kaart",
    }


def test_create_plot_tekent_een_aandeel_van_zes_als_staven():
    key = "test:grafiekkeuze996"
    store.put(key, pd.DataFrame({"SECTOR": list("abcdef"), "AANDEEL": [30, 20, 15, 15, 10, 10]}))
    try:
        _, figuur = create_plot(data_key=key, x="SECTOR", y="AANDEEL", title="Aandeel", is_share=True)
    finally:
        store.clear()

    assert figuur is not None
    assert figuur.data[0].type == "bar"
    assert figuur.layout.meta["chart_type"] == "bar"
