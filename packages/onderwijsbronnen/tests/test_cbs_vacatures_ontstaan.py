"""De rekenstappen van CBS 85081NED (ontstane vacatures per beroep) in het pakket (#1682), op antwoorden zoals de
CBS-client ze geeft, zonder netwerk.

De app (get_ontstane_vacatures) en de snippet roepen dezelfde functies aan; de pariteit met de app bewaakt
tests/test_snippet_pariteit.py in de repo. Hier: de eenheid uit de metadata, de BRC-code en het niveau van een beroep,
de klasse boven een segment, de selectie, en een lege cel als geen gegevens.
"""

import pandas as pd
import pytest

from onderwijsbronnen.cbs import ontstane_tabel, ontstane_vacatures
from onderwijsbronnen.cbs import vacatures_ontstaan as ontstaan

_BEROEPEN = {
    "T001": "Totaal",
    "A07": "07 Technische beroepen",
    "A072": "072 Vakspecialisten natuur en techniek",
    "A073": "073 Ingenieurs (geen elektrotechniek)",
    "A08": "08 ICT beroepen",
    "A081": "081 Gespecialiseerde ICT-beroepen",
}
_JAREN = [{"Key": "2024JJ00", "Title": "2024", "Status": "Definitief"},
          {"Key": "2025JJ00", "Title": "2025", "Status": "Nader voorlopig"}]


def _properties(eenheid="x 1 000") -> list[dict]:
    return [{"Key": "BedrijfstakkenBranchesSBI2008"}, {"Key": "OntstaneVacatures_1", "Unit": eenheid}]


def _cellen(leeg=()) -> list[dict]:
    cellen = []
    for i, sleutel in enumerate(_BEROEPEN):
        for j, jaar in enumerate(("2024JJ00", "2025JJ00")):
            waarde = None if (sleutel, jaar) in leeg else round(100 - 10 * i + j / 10, 1)
            cellen.append({"BedrijfstakkenBranchesSBI2008": "T001081", "Beroepenindeling": sleutel, "Perioden": jaar,
                           "OntstaneVacatures_1": waarde})
    # Een andere bedrijfstak telt niet mee.
    cellen.append({"BedrijfstakkenBranchesSBI2008": "301000", "Beroepenindeling": "A08", "Perioden": "2025JJ00",
                   "OntstaneVacatures_1": 1.0})
    return cellen


def _tabel(eenheid="x 1 000", leeg=()):
    return ontstane_tabel(_properties(eenheid), _BEROEPEN, _JAREN, _cellen(leeg))


def test_per_segment_het_totaal_en_alle_segmenten_als_aantal():
    df = ontstane_vacatures(_tabel())
    assert list(df.columns) == ontstaan.KOLOMMEN
    assert str(df["ONTSTANE_VACATURES"].dtype) == "Int64"
    assert df["BEROEP"].unique().tolist() == [
        "Totaal",
        "072 Vakspecialisten natuur en techniek",
        "073 Ingenieurs (geen elektrotechniek)",
        "081 Gespecialiseerde ICT-beroepen",
    ]
    assert df["NIVEAU"].unique().tolist() == ["totaal", "segment"]
    assert df["KLASSE"].tolist()[2:4] == ["07 Technische beroepen"] * 2
    assert pd.isna(df["KLASSE"].iloc[0])
    assert df["ONTSTANE_VACATURES"].tolist()[:2] == [100_000, 100_100]  # x 1 000: 100,0 en 100,1
    assert df["Periodestatus"].tolist()[:2] == ["Definitief", "Voorlopig"]  # "Nader voorlopig" is voorlopig


def test_per_klasse_en_een_klasse_met_haar_segmenten():
    assert ontstane_vacatures(_tabel(), "klasse")["BEROEP"].unique().tolist() == [
        "Totaal",
        "07 Technische beroepen",
        "08 ICT beroepen",
    ]
    met_segmenten = ontstane_vacatures(_tabel(), "segment", beroep="07")["BEROEP"].unique().tolist()
    assert met_segmenten == [
        "Totaal",
        "07 Technische beroepen",
        "072 Vakspecialisten natuur en techniek",
        "073 Ingenieurs (geen elektrotechniek)",
    ]
    assert ontstane_vacatures(_tabel(), "klasse", beroep="07")["BEROEP"].unique().tolist() == [
        "Totaal",
        "07 Technische beroepen",
    ]
    assert ontstane_vacatures(_tabel(), beroep="081")["BEROEP"].unique().tolist() == [
        "Totaal",
        "081 Gespecialiseerde ICT-beroepen",
    ]


@pytest.mark.parametrize(("eenheid", "factor"), [("x 1 000", 1000), ("x 1000", 1000), ("aantal", 1)])
def test_de_eenheid_uit_de_metadata_bepaalt_de_factor(eenheid, factor):
    df = ontstane_vacatures(_tabel(eenheid), "klasse")
    assert df["ONTSTANE_VACATURES"].iloc[0] == round(100.0 * factor)


def test_een_onbekende_eenheid_is_een_fout_geen_gok():
    with pytest.raises(ValueError, match="onbekende eenheid"):
        _tabel("procent")


def test_een_lege_cel_is_geen_gegevens_geen_nul():
    tabel = _tabel(leeg={("A072", "2025JJ00")})
    df = ontstane_vacatures(tabel, beroep="072")
    assert df["ONTSTANE_VACATURES"].iloc[2] == 80_000 and pd.isna(df["ONTSTANE_VACATURES"].iloc[3])
    segment = next(b for b in ontstaan.beroepen(tabel, "segment") if b.code == "072")
    assert ontstaan.waarden(tabel, segment)[1].status == ontstaan.GEEN_GEGEVENS


def test_alleen_alle_economische_activiteiten():
    tabel = _tabel()
    ict = next(b for b in tabel.beroepen if b.code == "08")
    assert ontstaan.waarden(tabel, ict)[1].vacatures == 60_100


def test_zonder_cijfers_een_fout():
    with pytest.raises(ValueError, match="geen cijfers"):
        ontstane_tabel(_properties(), _BEROEPEN, _JAREN, [])


@pytest.mark.parametrize(("args", "fout"), [({"niveau": "totaal"}, "niveau"), ({"beroep": "99"}, "BRC-code")])
def test_een_onbekend_niveau_of_beroep_is_een_fout(args, fout):
    with pytest.raises(ValueError, match=fout):
        ontstane_vacatures(_tabel(), **args)


def test_het_filter_is_alle_economische_activiteiten():
    assert ontstaan.FILTER == "BedrijfstakkenBranchesSBI2008 eq 'T001081'"
