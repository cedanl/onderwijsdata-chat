"""De CSV-kop van een vaste maat met een bestandskeuze per jaar noemt elk gebruikt DUO-bestand (#1491).

Tot #1491 rustte de afgeleide key alleen op het bestand van het laatste jaar: de kop noemde één resource en één md5,
terwijl de getallen van de andere jaren uit andere bestanden kwamen. Hier drie nepbestanden van p01hoinges (hbo), elk
met een eigen md5 en versie, waarin per jaar een ander bestand het minst onderdrukte is:

- 2022/23: het geslacht-bestand (0) zonder -1: 4.500 + 4.510 = 9.010.
- 2023/24: het opleidingsvorm-bestand (3) zonder -1: 9.100 + 100 = 9.200.
- 2024/25: het niveau-bestand (2) zonder -1: 5.000 + 4.525 = 9.525.
"""

import json
import re
from unittest.mock import patch

import pandas as pd
import pytest

from tools import exportnoten, store
from tools.maten import get_maat

pytestmark = pytest.mark.usefixtures("zonder_scopegrens")

_HU = {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"}
_KOLOM = "AANTAL_INGESCHREVENEN"
_MD5 = {0: "0" * 31 + "a", 2: "2" * 31 + "b", 3: "3" * 31 + "c"}
_VERSIE = {0: "2026-04-01T10:00:00", 2: "2026-04-02T10:00:00", 3: "2026-04-03T10:00:00"}


def _bestand(uitsplitsing: str, rijen: list[tuple[int, str, int]]) -> pd.DataFrame:
    kolommen = ["STUDIEJAAR", "INSTELLINGSCODE_ACTUEEL", "INSTELLINGSNAAM_ACTUEEL", "ONDERDEEL", uitsplitsing, _KOLOM]
    hu = [(jaar, "25DW", "Hogeschool Utrecht", "ECONOMIE", waarde, aantal) for jaar, waarde, aantal in rijen]
    ander = [(2024, "28DN", "Hogeschool van Amsterdam", "ECONOMIE", rijen[0][1], 40)]
    return pd.DataFrame(hu + ander, columns=kolommen)


def _uu(uitsplitsing: str, waarde: str) -> pd.DataFrame:
    kolommen = ["STUDIEJAAR", "INSTELLINGSCODE_ACTUEEL", "INSTELLINGSNAAM_ACTUEEL", "ONDERDEEL", uitsplitsing, _KOLOM]
    return pd.DataFrame([(2024, "21PD", "Universiteit Utrecht", "ECONOMIE", waarde, 900)], columns=kolommen)


_BESTANDEN = {
    0: _bestand(
        "GESLACHT",
        [
            (2022, "MAN", 4500),
            (2022, "VROUW", 4510),
            (2023, "MAN", 4600),
            (2023, "VROUW", -1),
            (2024, "MAN", 4700),
            (2024, "VROUW", -1),
        ],
    ),
    1: _uu("GESLACHT", "MAN"),
    2: _bestand(
        "OPLEIDINGSCODE_ACTUEEL",
        [
            (2022, "30001", 9000),
            (2022, "30002", -1),
            (2023, "30001", 9200),
            (2023, "30002", -1),
            (2024, "30001", 5000),
            (2024, "30002", 4525),
        ],
    ),
    3: _bestand(
        "OPLEIDINGSVORM",
        [
            (2022, "VT", 8000),
            (2022, "DT", -1),
            (2023, "VT", 9100),
            (2023, "DT", 100),
            (2024, "VT", 9000),
            (2024, "DT", -1),
        ],
    ),
    4: _uu("OPLEIDINGSVORM", "VT"),
    5: _uu("OPLEIDINGSCODE_ACTUEEL", "60001"),
}


@pytest.fixture
def drie_bestanden():
    def laad(dataset_id: str, resource: int = 0, **_) -> pd.DataFrame:
        assert dataset_id == "p01hoinges", dataset_id
        df = _BESTANDEN[resource].copy()
        if resource in _MD5:
            df.attrs["bron"] = {"md5": _MD5[resource], "last_modified": _VERSIE[resource]}
        return df

    store.clear()
    with (
        patch("onderwijsbronnen.duo.load", side_effect=laad),
        patch("tools.maten.instellingen.instellingsprofiel", return_value=_HU),
    ):
        yield
    store.clear()


def _kop() -> tuple[dict, list[str]]:
    uit = json.loads(get_maat("ingeschreven_personen_ho", "Hogeschool Utrecht"))
    assert "data_key" in uit, uit
    return uit, exportnoten.herkomstregels(uit["data_key"])


@pytest.mark.usefixtures("drie_bestanden")
def test_de_kop_noemt_elk_gebruikt_bestand_met_resource_versie_en_md5():
    uit, kop = _kop()
    assert {r["STUDIEJAAR"]: r[_KOLOM] for r in uit["rijen"]} == {2022: 9010, 2023: 9200, 2024: 9525}
    for resource, md5 in _MD5.items():
        bronregels = [r for r in kop if r.startswith("bron: DUO, dataset p01hoinges") and f"resource {resource}," in r]
        assert len(bronregels) == 1, (resource, kop)
        dag = _VERSIE[resource][8:10]
        assert f"versie van {dag}-04-2026" in bronregels[0], bronregels
        hashregels = [r for r in kop if r.startswith("md5 van het DUO-bestand") and md5 in r]
        assert len(hashregels) == 1, (resource, kop)
        assert f"resource {resource}" in hashregels[0], hashregels


@pytest.mark.usefixtures("drie_bestanden")
def test_de_kop_noemt_per_schooljaar_het_bestand_met_resource_en_md5():
    _, kop = _kop()
    per_jaar = [r for r in kop if "2022/23" in r and "2024/25" in r and "bestandskeuze" in r]
    assert len(per_jaar) == 1, kop
    regel = per_jaar[0]
    for jaar, resource in (("2022/23", 0), ("2023/24", 3), ("2024/25", 2)):
        deel = re.search(rf"{jaar} uit [^;]*", regel)
        assert deel is not None, regel
        assert f"resource {resource}" in deel.group(0) and _MD5[resource] in deel.group(0), deel.group(0)


@pytest.mark.usefixtures("drie_bestanden")
def test_de_getallen_zijn_na_te_rekenen_uit_de_bestanden_in_de_kop():
    """Met alleen de kop (bestand per jaar en het filter op de instelling) en de bestanden zelf: 9.010 en 9.525."""
    _, kop = _kop()
    regel = next(r for r in kop if "bestandskeuze" in r and "2022/23" in r)
    assert any("25DW" in r for r in kop), kop
    nagerekend = {}
    for jaar, startjaar in (("2022/23", 2022), ("2024/25", 2024)):
        gevonden = re.search(rf"{jaar} uit [^;]*?resource (\d+)", regel)
        assert gevonden is not None, regel
        resource = int(gevonden.group(1))
        df = _BESTANDEN[resource]
        rijen = df[(df["INSTELLINGSCODE_ACTUEEL"] == "25DW") & (df["STUDIEJAAR"] == startjaar)]
        nagerekend[jaar] = int(rijen[_KOLOM].sum())
    assert nagerekend == {"2022/23": 9010, "2024/25": 9525}


@pytest.mark.usefixtures("drie_bestanden")
def test_een_keuze_op_een_bestand_houdt_de_kop_van_een_bestand():
    """Alleen 2024/25: één bestand, geen afgeleide keuze-key; de kop blijft zoals hij was (één bron, md5 zonder
    resource, geen regel per schooljaar)."""
    uit = json.loads(get_maat("ingeschreven_personen_ho", "Hogeschool Utrecht", schooljaren=["2024/25"]))
    kop = exportnoten.herkomstregels(uit["data_key"])
    assert [r for r in kop if r.startswith("bron: ")] == [
        "bron: DUO, dataset p01hoinges, resource 2, versie van 02-04-2026"
    ]
    assert [r for r in kop if r.startswith("md5 ")] == [
        f"md5 van het DUO-bestand: {_MD5[2]} (zoals DUO het levert, na te rekenen met md5sum; zie docs/reproducibility.md)"
    ]
    assert not any("bestandskeuze" in r for r in kop), kop


@pytest.mark.usefixtures("drie_bestanden")
def test_de_andere_bestanden_erven_geen_onderdrukte_cellen():
    """`ook_van` is herkomst, geen eigen berekening (#414): de keuze-key telt alleen zijn eigen cellen, en dus de
    selectie erop ook."""
    from tools import duo

    uit, _ = _kop()
    known = store.meta(uit["data_key"])
    assert known is not None and known.gelezen is None
    assert duo.onderdrukt(uit["data_key"]) == {}
