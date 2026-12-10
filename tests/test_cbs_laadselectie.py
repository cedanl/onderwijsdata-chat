"""De CSV-kop van een CBS-tabel noemt de selectie waarmee ze geladen is (#1499).

Tot #1499 noemde de kop alleen "bron: CBS, dataset …": wie de CSV narekende, wist niet dat de tabel alleen het wo en
het totaal over de studierichtingen bevatte. Nu staat onder de bronregel één regel met elke vastgezette dimensie (label
en code) en de perioden.
"""

import json
from unittest.mock import MagicMock

import pandas as pd
import pytest

from tools import exportnoten, store
from tools.cbs import laad_cbs_data

_DEFINITIES = {
    "Geslacht": {"type": "Dimension", "title": "Geslacht"},
    "Onderwijssoort": {"type": "Dimension", "title": "Onderwijssoort"},
    "Studierichting": {"type": "Dimension", "title": "Studierichting"},
    "Perioden": {"type": "TimeDimension", "title": "Perioden"},
    "Ingeschrevenen_1": {"type": "Topic", "title": "Ingeschrevenen"},
}
_TITELS = {
    "Geslacht": {"T001038": "Totaal mannen en vrouwen", "3000": "Mannen", "4000": "Vrouwen"},
    "Onderwijssoort": {"A025297": "Wetenschappelijk onderwijs", "A025296": "Hoger beroepsonderwijs"},
    "Studierichting": {"T001072": "Totaal"},
    "Perioden": {f"{j}SJ00": f"{j}/'{(j + 1) % 100:02d}" for j in range(2015, 2026)},
}
_JAREN = range(2015, 2026)


def _rijen(dataset_id, **params):
    filter_ = params.get("$filter", "")
    soorten = ["A025297"] if "A025297" in filter_ else ["A025297", "A025296"]
    geslachten = ["3000", "4000"] if "'3000'" in filter_ else ["T001038"]
    return [
        {"Geslacht": g, "Onderwijssoort": s, "Studierichting": "T001072", "Perioden": f"{j}SJ00", "Ingeschrevenen_1": 1}
        for g in geslachten
        for s in soorten
        for j in _JAREN
    ]


@pytest.fixture(autouse=True)
def nep_cbs(monkeypatch):
    store.clear()
    monkeypatch.setattr("tools.cbs.scope_blokkade", lambda dataset_id: None)
    monkeypatch.setattr("tools.cbs.data", MagicMock(side_effect=_rijen))
    monkeypatch.setattr("tools.cbs.definitions", MagicMock(return_value=_DEFINITIES))
    rijen = MagicMock(side_effect=lambda d, dim: tuple({"Key": k, "Title": t} for k, t in _TITELS.get(dim, {}).items()))
    monkeypatch.setattr("tools.cbs._dimension_rows", rijen)
    yield
    store.clear()


def _laad(filter_: str | None) -> str:
    uit = json.loads(laad_cbs_data("85525NED", {"$filter": filter_} if filter_ else None))
    assert "data_key" in uit, uit
    return uit["data_key"]


_SELECTIE = "trim(Onderwijssoort) eq 'A025297' and trim(Studierichting) eq 'T001072'"


def test_de_kop_noemt_elke_vastgezette_dimensie_met_label_en_code_en_de_perioden():
    kop = exportnoten.herkomstregels(_laad(_SELECTIE))
    assert kop[0].startswith("bron: CBS, dataset 85525NED")
    assert kop[1] == (
        "selectie bij het laden: Onderwijssoort = Wetenschappelijk onderwijs (A025297); "
        "Studierichting = Totaal (T001072); perioden 2015/16-2025/26"
    )


def test_meer_codes_in_een_dimensie_staan_samen():
    kop = exportnoten.herkomstregels(_laad("(trim(Geslacht) eq '3000' or trim(Geslacht) eq '4000')"))
    regel = next(r for r in kop if r.startswith("selectie bij het laden: "))
    assert regel == "selectie bij het laden: Geslacht = Mannen (3000), Vrouwen (4000); perioden 2015/16-2025/26"


def test_een_tabel_zonder_selectie_krijgt_geen_lege_regel():
    kop = exportnoten.herkomstregels(_laad(None))
    assert not any("selectie bij het laden" in r for r in kop), kop


def test_alleen_een_periode_is_geen_dimensieselectie():
    kop = exportnoten.herkomstregels(_laad("trim(Perioden) eq '2024SJ00'"))
    assert not any("selectie bij het laden" in r for r in kop), kop


def test_een_afgeleide_key_houdt_de_regel_uit_de_keten():
    bron = _laad(_SELECTIE)
    df = store.get(bron)
    assert isinstance(df, pd.DataFrame)
    store.derive(bron, f"{bron}:som", df.head(1), stap="som per jaar")
    kop = exportnoten.herkomstregels(f"{bron}:som")
    assert kop[:3] == [
        kop[0],
        "selectie bij het laden: Onderwijssoort = Wetenschappelijk onderwijs (A025297); "
        "Studierichting = Totaal (T001072); perioden 2015/16-2025/26",
        "selectie: som per jaar",
    ]
