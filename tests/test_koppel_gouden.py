"""koppel_data bij SKDB naast DUO, vastgelegd als gouden JSON (#1688).

Een karakterisering vóór het opsplitsen van tools/koppel.py: de verrijkingen na de koppeling (de opvolgers uit RIO en
de SKDB-signalen: `onzeker`, per graad, alleen DUO, de toelichtingen) worden stappen in een register en de SKDB-code
verhuist. Dat verandert geen uitvoer. Per geval staan de tekst van koppel_data (als JSON, in de volgorde van de tool)
en de bewaarde tabel (kolommen, dtypes, rijen) in `tests/fixtures/koppel_gouden/`.

Een wijziging hier is rood. Is ze bedoeld (een feat of fix, nooit een refactor), schrijf de bestanden dan opnieuw met
`GOUDEN_BIJWERKEN=1 pytest tests/test_koppel_gouden.py` en laat de diff in de MR zien.

Daarnaast de celtelling vooraf bij een koppeling met een RIO-opvolger: ze legt het huidige gedrag vast, ook een
mogelijke fout (de kolom `koppelreden` telt niet mee), zonder die te herstellen.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import pytest
from onderwijsbronnen.rio import Licentie

from data import instellingen
from tools import koppel, opvolger, store
from tools.koppel import koppel_data
from tools.store import KeyMeta

MAP = Path(__file__).resolve().parent / "fixtures" / "koppel_gouden"
BIJWERKEN = os.environ.get("GOUDEN_BIJWERKEN") == "1"

SKDB = "skdb:opleidingen:gouden1688"
DUO = "duo:p01hoinges:0"
DUO2 = "duo:p02ho1ejrs:0"
SKDB_META = KeyMeta(bron="skdb", dataset="skdb:studiekeuzedatabase")
DUO_META = KeyMeta(bron="duo", dataset="p01hoinges", resource=0, periodekolom="STUDIEJAAR")
DUO2_META = KeyMeta(bron="duo", dataset="p02ho1ejrs", resource=0, periodekolom="STUDIEJAAR")

# Met een DUO-rij: CROHO -> (graad, nse_respondenten, nse_oordeel). Verzonnen aantallen in de vorm van HU (25DW).
MET_DUO = {
    "30020": ("Bachelor", 16, 3.4),
    "80166": ("Bachelor", 28, 3.9),
    "34479": ("Bachelor", 29, 3.7),
    "39280": ("Bachelor", 30, 3.8),
    "30010": ("Bachelor", None, 3.6),
    "34410": ("Bachelor", None, None),
    "80001": ("Associate degree", 12, 3.1),
    "80002": ("Associate degree", 45, 3.5),
}
# Zonder DUO-rij: masters met en zonder NSE-cijfer, een bachelor, een ad, een lege en een onbekende graad.
ZONDER_DUO = [
    *((f"6{i:04d}", "Master", 50, 3.8) for i in range(4)),
    ("60010", "Master", None, None),
    ("31000", "Bachelor", None, None),
    ("80999", "ad", 12, 3.1),
    ("60020", None, None, None),
    ("60021", "", None, None),
    ("60030", "Doctoraal", 31, 3.2),
]
# Alleen in DUO: twee opleidingen, één met twee jaren.
ALLEEN_DUO = [("80065", 2025), ("80066", 2024), ("80066", 2025)]


@pytest.fixture(autouse=True)
def geen_netwerk(monkeypatch):
    """Geen register en een RIO zonder licenties: de opvolgers alleen in het geval dat zijn eigen RIO zet."""
    monkeypatch.setattr(instellingen, "get_all", lambda: [])
    monkeypatch.setattr(opvolger, "onderwijslicenties", lambda brin, peildatum=None: ())
    opvolger.wis_caches()


def _hu(*, nse: bool = True, eigen_onzeker: bool = False) -> None:
    rijen = [
        {"brin": "25DW", "croho": c, "graad": g, "nse_oordeel": o, "nse_respondenten": n}
        for c, (g, n, o) in MET_DUO.items()
    ] + [{"brin": "25DW", "croho": c, "graad": g, "nse_oordeel": o, "nse_respondenten": n} for c, g, n, o in ZONDER_DUO]
    skdb = pd.DataFrame(rijen)
    if not nse:
        skdb = skdb.drop(columns=["nse_oordeel", "nse_respondenten"])
    if eigen_onzeker:
        skdb = skdb.assign(onzeker="eigen")
    store.put(SKDB, skdb, SKDB_META)
    codes = [(float(c), 2025) for c in MET_DUO] + [(float(c), j) for c, j in ALLEEN_DUO]
    duo = pd.DataFrame(
        {
            "STUDIEJAAR": [j for _, j in codes],
            "INSTELLINGSCODE_ACTUEEL": "25DW",
            "OPLEIDINGSCODE_ACTUEEL": [c for c, _ in codes],
            "AANTAL_INGESCHREVENEN": range(100, 100 + len(codes)),
        }
    )
    store.put(DUO, duo, DUO_META)


def _veel_alleen_duo() -> None:
    """Meer opleidingen alleen in DUO dan het resultaat noemt: een DUO-tabel van één instelling met 60 extra."""
    _hu()
    extra = pd.DataFrame(
        {
            "STUDIEJAAR": 2025,
            "INSTELLINGSCODE_ACTUEEL": "25DW",
            "OPLEIDINGSCODE_ACTUEEL": [float(50000 + i) for i in range(60)],
            "AANTAL_INGESCHREVENEN": 7,
        }
    )
    store.put(DUO, pd.concat([store.get(DUO), extra], ignore_index=True), DUO_META)


# --- RIO voor Avans (07GR): HBO-ICT (30020) begint op 1-9-2026 als opvolger van Informatica (34479) -----------------

_PEIL = "2025-10-01"


def _lic(id_, croho, onderdeel, begin, eind=None) -> Licentie:
    return Licentie(id_, begin, eind, f"https://rio/{id_}/opleidingserkenning", croho, onderdeel, eind)


_TI = _lic("ti", "34475", "TECHNIEK", "2002-09-01")
_INFORMATICA = _lic("inf", "34479", "TECHNIEK", "2003-09-01", "2026-09-01")
_ICT = _lic("ict", "30020", "TECHNIEK", "2026-09-01")
_TOEN = (_TI, _INFORMATICA)
_NU = (_TI, _ICT)


@pytest.fixture
def rio(monkeypatch):
    volledig = {lic.id: lic for lic in (*_TOEN, *_NU)}

    def lijst(brin, peildatum=None):
        if brin != "07GR":
            return ()
        kaal = _TOEN if peildatum == _PEIL else _NU
        return tuple(Licentie(lic.id, lic.begindatum, lic.einddatum, lic.erkenning) for lic in kaal)

    monkeypatch.setattr(opvolger, "onderwijslicenties", lijst)
    monkeypatch.setattr(opvolger, "met_erkenning", lambda lic: volledig[lic.id])
    opvolger.wis_caches()


def _avans() -> None:
    """SKDB: Avans ICT (zonder DUO-rij, een opvolger), Avans TI, HU ICT (met DUO-rij), een Avans-opleiding zonder
    licentie; met NSE-cijfers en graad, dus naast `koppelreden` ook `onzeker` en de tellingen per graad."""
    skdb = pd.DataFrame(
        {
            "brin": ["07GR", "07GR", "25DW", "07GR"],
            "croho": [30020, 34475, 30020, 80000],
            "graad": ["Bachelor", "Bachelor", "Bachelor", "Master"],
            "nse_oordeel": [3.4, 3.6, None, 3.9],
            "nse_respondenten": [None, 40, None, 12],
        }
    )
    store.put(SKDB, skdb, SKDB_META)
    duo = pd.DataFrame(
        {
            "STUDIEJAAR": 2025,
            "INSTELLINGSCODE_ACTUEEL": ["07GR", "07GR", "25DW"],
            "OPLEIDINGSCODE_ACTUEEL": [34479.0, 34475.0, 30020.0],
            "OPLEIDINGSNAAM_ACTUEEL": ["B Informatica", "B Technische Informatica", "B HBO-ICT"],
            "AANTAL_INGESCHREVENEN": [928, 206, 512],
        }
    )
    store.put(DUO, duo, DUO_META)


def _duo_duo() -> None:
    """Geen SKDB-kant: geen van de verrijkingen."""
    _hu()
    tweede = pd.DataFrame(
        {
            "STUDIEJAAR": 2025,
            "INSTELLINGSCODE_ACTUEEL": ["25DW", "25DW"],
            "OPLEIDINGSCODE_ACTUEEL": [30020, 1],
            "AANTAL": 1,
        }
    )
    store.put(DUO2, tweede, DUO2_META)


# --- Vastleggen --------------------------------------------------------------------------------------------------------


def _vorm(waarde):
    """JSON-klaar met het type erin: een waarde die geen JSON-type is, wordt haar repr."""
    if isinstance(waarde, dict):
        return {str(k): _vorm(v) for k, v in waarde.items()}
    if isinstance(waarde, list | tuple):
        return [_vorm(v) for v in waarde]
    if waarde is None or isinstance(waarde, bool | str) or type(waarde) in (int, float):
        return waarde
    return repr(waarde)


def _tabel(df: pd.DataFrame) -> dict:
    return {
        "kolommen": list(df.columns),
        "dtypes": [str(t) for t in df.dtypes],
        "rijen": df.astype(object).where(df.notna(), None).to_numpy().tolist(),
    }


def _vergelijk(naam: str, tekst: str) -> None:
    uit = json.loads(tekst)
    vastgelegd = {"uitvoer": uit}
    if "data_key" in uit:
        vastgelegd["tabel"] = _tabel(store.get(uit["data_key"]))
    inhoud = json.dumps(_vorm(vastgelegd), indent=1, ensure_ascii=False) + "\n"
    pad = MAP / f"{naam}.json"
    if BIJWERKEN:
        MAP.mkdir(parents=True, exist_ok=True)
        pad.write_text(inhoud, encoding="utf-8")
    assert pad.is_file(), f"geen gouden bestand {pad.name}: maak het met GOUDEN_BIJWERKEN=1"
    assert inhoud == pad.read_text(encoding="utf-8"), f"koppel_data wijkt af van {pad.name}"


GEVALLEN = {
    # SKDB naast DUO op brin + croho, met NSE-cijfers: onzeker, per graad, gekoppeld per graad, alleen DUO.
    "skdb_duo_brin_croho": (_hu, (SKDB, DUO, ["brin", "croho"])),
    # Dezelfde koppeling vanaf de DUO-kant.
    "duo_skdb_brin_croho": (_hu, (DUO, SKDB, ["brin", "croho"])),
    # Alleen croho bij één instelling (beide kanten één BRIN).
    "skdb_duo_alleen_croho": (_hu, (SKDB, DUO, ["croho"])),
    # Zonder NSE-cijfers: geen kolom onzeker, per graad alleen rijen.
    "skdb_duo_zonder_nse": (lambda: _hu(nse=False), (SKDB, DUO, ["brin", "croho"])),
    # Alleen croho, zonder NSE-cijfers.
    "skdb_duo_alleen_croho_zonder_nse": (lambda: _hu(nse=False), (SKDB, DUO, ["croho"])),
    # Een eigen kolom onzeker blijft staan; de tellingen per graad lezen de vlag.
    "skdb_duo_eigen_onzeker": (lambda: _hu(eigen_onzeker=True), (SKDB, DUO, ["brin", "croho"])),
    # Meer dan MAX_ALLEEN_DUO opleidingen alleen in DUO: niet_getoond.
    "skdb_duo_veel_alleen_duo": (_veel_alleen_duo, (SKDB, DUO, ["brin", "croho"])),
    # Geen SKDB-kant: geen verrijking.
    "duo_duo": (_duo_duo, (DUO2, DUO, ["brin", "croho"])),
}


@pytest.mark.parametrize("naam", list(GEVALLEN))
def test_koppel_data_is_gelijk_aan_het_gouden_bestand(naam):
    vul, (links, rechts, sleutels) = GEVALLEN[naam]
    vul()
    _vergelijk(naam, koppel_data(links, rechts, sleutels))


@pytest.mark.parametrize(("naam", "omgekeerd"), [("skdb_duo_opvolger", False), ("duo_skdb_opvolger", True)])
def test_koppel_data_met_een_opvolger_is_gelijk_aan_het_gouden_bestand(rio, naam, omgekeerd):
    """SKDB naast DUO met een RIO-opvolger: koppelreden, opvolgers en daarna onzeker, per graad en alleen DUO."""
    _avans()
    links, rechts = (DUO, SKDB) if omgekeerd else (SKDB, DUO)
    _vergelijk(naam, koppel_data(links, rechts, ["brin", "croho"]))


# --- De celtelling vooraf met een RIO-opvolger ---------------------------------------------------------------------


def test_de_celtelling_vooraf_met_een_rio_opvolger(monkeypatch, rio):
    """Legt het huidige gedrag vast. De celtelling vooraf rekent `onzeker` mee, maar niet `koppelreden` van een
    RIO-opvolger: ze schat één kolom per rij te weinig.

    MOGELIJKE FOUT (bug 5 van de koppel-refactor, hier niet hersteld): bij MAX_CELLEN = df.size - 1 gaat de koppeling
    nog door, terwijl de bewaarde tabel df.size cellen heeft. Een fix hoort in een eigen MR en past deze test aan.
    """
    _avans()
    df = store.get(json.loads(koppel_data(SKDB, DUO, ["brin", "croho"]))["data_key"])
    assert {opvolger.KOPPELREDEN, koppel.ONZEKER} <= set(df.columns)
    rijen, cellen = len(df), df.size
    monkeypatch.setattr(koppel, "MAX_CELLEN", cellen)
    assert "data_key" in json.loads(koppel_data(SKDB, DUO, ["brin", "croho"]))
    monkeypatch.setattr(koppel, "MAX_CELLEN", cellen - 1)
    # De mogelijke fout: geen melding, de koppeling gaat door.
    assert "data_key" in json.loads(koppel_data(SKDB, DUO, ["brin", "croho"]))
    # De schatting is de tabel zonder koppelreden: cellen - rijen. Eén cel daaronder weigert de koppeling.
    monkeypatch.setattr(koppel, "MAX_CELLEN", cellen - rijen)
    assert "data_key" in json.loads(koppel_data(SKDB, DUO, ["brin", "croho"]))
    monkeypatch.setattr(koppel, "MAX_CELLEN", cellen - rijen - 1)
    melding = json.loads(koppel_data(SKDB, DUO, ["brin", "croho"]))
    assert "data_key" not in melding and melding["verwachte_cellen"] == cellen - rijen
