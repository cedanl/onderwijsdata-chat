"""Het antwoord van get_maat noemt een ondergrens alleen op grond van de onderdrukte cellen van de selectie (#1279).

Audit 26-11 (A5-1): "Hoeveel eerstejaars hbo had Hogeschool Utrecht in 2024/25?" gaf 6.551, "het totaal is daardoor
een ondergrens", terwijl de selectie (25DW, 2024) geen onderdrukte cel had. get_maat gaf het model de melding van
get_duo_data over de hele resource ("… in de hele resource", 214 cellen) als `databewerking` mee, omdat query_data
voor een selectie zonder cellen geen noot heeft. Nu komt de regel uit één bron (`ondergrens.selectieregels`): het
antwoord (via `databewerking` en het Telling-blok), de tabel-CSV en de CSV bij een grafiek zeggen hetzelfde: geen
ondergrens met 0 cellen, anders het aantal.

De bestanden zijn nepbestanden van p02ho1ejrs (zoals tests/test_bestandskeuze_chat_dashboard.py): de HU (25DW) heeft
in 2024 geen -1 maar wel in 2023, Zuyd (20BJ) heeft in 2024 een -1, en het bestand als geheel heeft er meer.
"""

import json
from unittest.mock import patch

import pandas as pd
import pytest

import data.dashboard as dashboard
from agent.telling import telling_blok
from tools import duo, exportnoten, ondergrens, store
from tools.csv_export import naar_csv
from tools.maten import get_maat
from tools.query import query_data

_KOLOM = "AANTAL_EERSTEJAARS_INGESCHREVENEN"
_HU = {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"}
_ZUYD = {"naam": "Zuyd Hogeschool", "sector": "hbo", "instellingscode": "20BJ"}
_KOLOMMEN = ["STUDIEJAAR", "INSTELLINGSCODE_ACTUEEL", "INSTELLINGSNAAM_ACTUEEL", "ONDERDEEL", "OPLEIDINGSVORM", _KOLOM]


def _rij(jaar: int, code: str, vorm: str, aantal: int) -> tuple:
    naam = {"25DW": "Hogeschool Utrecht", "20BJ": "Zuyd Hogeschool"}[code]
    return (jaar, code, naam, "ECONOMIE", vorm, aantal)


# Eén bestand voor elke kandidaat: de keuze per jaar valt dan altijd op hetzelfde bestand.
_BESTAND = pd.DataFrame(
    [
        _rij(2023, "25DW", "VT", 5000),
        _rij(2023, "25DW", "DT", -1),
        _rij(2024, "25DW", "VT", 6000),
        _rij(2024, "25DW", "DT", 551),
        _rij(2023, "20BJ", "VT", 2000),
        _rij(2024, "20BJ", "VT", 2100),
        _rij(2024, "20BJ", "DT", -1),
        _rij(2024, "20BJ", "DU", -1),
    ],
    columns=_KOLOMMEN,
)


def _bronnen(profiel: dict):
    for functie in vars(dashboard).values():
        if hasattr(functie, "cache_clear"):
            functie.cache_clear()
    return (
        patch("onderwijsbronnen.duo.load", side_effect=lambda *_a, **_k: _BESTAND.copy()),
        patch("tools.maten.instellingen.instellingsprofiel", return_value=profiel),
    )


def _maat(profiel: dict, jaar: int) -> dict:
    laden, instelling = _bronnen(profiel)
    with laden, instelling:
        uit = json.loads(get_maat("eerstejaars_ho", profiel["naam"], schooljaren=[jaar]))
    assert "data_key" in uit, uit
    return uit


def test_hu_2024_zonder_onderdrukte_cellen_noemt_geen_ondergrens():
    uit = _maat(_HU, 2024)

    assert [r[_KOLOM] for r in uit["rijen"]] == [6551]
    bewerking = uit.get("databewerking") or []
    assert not any("hele resource" in regel for regel in bewerking)  # de -1 van 2023 en van Zuyd tellen niet
    assert not any("is daardoor een ondergrens" in regel for regel in bewerking)
    assert ondergrens.GEEN in bewerking


def test_hu_2024_de_csv_zegt_expliciet_geen_ondergrens():
    key = _maat(_HU, 2024)["data_key"]
    csv = naar_csv(key) or ""

    assert f"# {ondergrens.GEEN}\n" in csv
    assert "ondergrens\n" not in csv.splitlines()[0]  # geen kolom: geen rij met een onderdrukte cel


def test_zuyd_2024_met_onderdrukte_cellen_noemt_aantal_en_ondergrens_overal():
    uit = _maat(_ZUYD, 2024)
    key = uit["data_key"]

    assert [r[_KOLOM] for r in uit["rijen"]] == [2100]
    assert any("2 cellen met DUO-sentinel -1" in r and "ondergrens" in r for r in uit["databewerking"])
    assert ondergrens.GEEN not in uit["databewerking"]
    csv = naar_csv(key) or ""
    assert "# 2 cellen met DUO-sentinel -1" in csv and ondergrens.KOLOMREGEL in csv
    assert "ondergrens" in csv.split("\n# ")[-1].splitlines()[1]  # de kolom ondergrens in de kop
    # Dezelfde regel boven de CSV bij een grafiek: één bron (exportnoten.herkomstregels).
    assert exportnoten.herkomstregels(key)[-1] == ondergrens.selectieregels(key)[-1]
    # In het antwoord: het Telling-blok (en daarmee bewijs-JSON en Word, die de antwoordtekst bevatten).
    blok = telling_blok([json.dumps(uit)], "Zuyd had 2.100 eerstejaars.")
    assert "Ondergrens" in blok


def test_hu_2024_het_telling_blok_zegt_geen_ondergrens():
    uit = _maat(_HU, 2024)
    blok = telling_blok([json.dumps(uit)], "De HU had 6.551 eerstejaars.")

    assert "geen ondergrens (0 onderdrukte cellen in de selectie)" in blok
    assert "Ondergrens:" not in blok


def test_een_selectie_met_gemengde_lege_en_volledig_onderdrukte_cellen():
    """Per groep: gemengd (een -1 naast een getal), leeg (geen gegevens, geen onderdrukking) en volledig onderdrukt.
    Alleen de -1 telt als onderdrukte cel; de lege cel niet."""
    df = pd.DataFrame(
        {
            "STUDIEJAAR": [2024, 2024, 2024, 2024, 2024],
            "ONDERDEEL": ["GEMENGD", "GEMENGD", "LEEG", "ONDERDRUKT", "ONDERDRUKT"],
            "AANTAL": [10, -1, None, -1, -1],
        }
    )
    store.put("duo:p01hoinges:9", df, store.KeyMeta(bron="duo", dataset="p01hoinges", resource=9))
    uit = json.loads(query_data("duo:p01hoinges:9", group_by=["ONDERDEEL"], aggregate={"AANTAL": "sum"}))
    key = uit["data_key"]

    assert duo.onderdrukt(key) == {"AANTAL": 3}
    assert ondergrens.selectieregels(key) == duo.sentinel_notes({"AANTAL": 3}, "duo")
    assert ondergrens.rijvlaggen(key) == [True, False, True]  # GEMENGD, LEEG, ONDERDRUKT
    csv = naar_csv(key) or ""
    assert "# 3 cellen met DUO-sentinel -1 in 'AANTAL'" in csv
    assert ondergrens.GEEN not in csv

    leeg = json.loads(query_data("duo:p01hoinges:9", filters={"ONDERDEEL": "LEEG"}))
    assert ondergrens.selectieregels(leeg["data_key"]) == [ondergrens.GEEN]


@pytest.mark.parametrize("bron", ["cbs", "rio"])
def test_een_bron_zonder_min_een_krijgt_geen_regel_zonder_cellen(bron):
    store.put(f"{bron}:x:1", pd.DataFrame({"A": [1]}), store.KeyMeta(bron=bron, dataset="x"))
    assert ondergrens.selectieregels(f"{bron}:x:1") == []
