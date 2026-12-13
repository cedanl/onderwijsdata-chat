"""De rekenstappen van CBS 83599NED (openstaande vacatures) in het pakket (#1682), op antwoorden zoals de CBS-client ze
geeft, zonder netwerk.

De app (dashboards, get_vacatures) en de snippet roepen dezelfde functies aan; de pariteit met de app bewaakt
tests/test_snippet_pariteit.py in de repo. Hier: duizendtallen naar een aantal, het laatste kwartaal met cijfers, het
gemiddelde van vier kwartalen, voorlopig of definitief, en een lege cel als geen gegevens.
"""

import pandas as pd
import pytest

from onderwijsbronnen.cbs import openstaande_tabel, openstaande_vacatures
from onderwijsbronnen.cbs import vacatures_openstaand as openstaand

_SECTIES = {"T001081": "A-U Alle economische activiteiten", "301000": "C Industrie", "354200": "Q Zorg"}
_REGIOS = {"NL01": "Nederland", "LD01": "Noord-Nederland (LD)", "PV25": "Gelderland (PV)", "PV21": "Fryslân (PV)"}
_KWARTALEN = ["2025KW03", "2025KW04", "2026KW01", "2026KW02", "2026KW03"]


def _perioden(kwartalen=_KWARTALEN) -> list[dict]:
    return [
        {"Key": k, "Title": f"{k[:4]} {int(k[-1])}e kwartaal", "Status": "Voorlopig" if k >= "2026" else "Definitief"}
        for k in kwartalen
    ]


def _cellen(leeg=(), zonder=()) -> list[dict]:
    """Per regio, sectie en kwartaal een cel in duizendtallen, met de sleutels zonder spaties zoals `client.data` ze
    geeft; `leeg` zijn cellen zonder cijfer (None), `zonder` ontbrekende rijen."""
    cellen = []
    for r, regio in enumerate(("NL01", "PV25", "PV21")):
        for s, sbi in enumerate(_SECTIES):
            for p, periode in enumerate(_KWARTALEN):
                if (regio, sbi, periode) in zonder:
                    continue
                waarde = None if (regio, sbi, periode) in leeg else round(10 * (r + 1) + s + p / 10, 1)
                cellen.append({"RegioS": regio, "BedrijfstakkenBranchesSBI2008": sbi, "Perioden": periode,
                               "OpenstaandeVacatures_1": waarde})
    return cellen


def _tabel(**kwargs):
    return openstaande_tabel(_SECTIES, _REGIOS, _perioden(), _cellen(**kwargs))


def test_duizendtallen_worden_een_aantal_met_laatste_kwartaal_en_gemiddelde():
    df = openstaande_vacatures(_tabel(), "Gelderland", sectie="C")
    assert list(df.columns) == openstaand.KOLOMMEN
    assert str(df["VACATURES"].dtype) == "Int64"
    assert df["SECTIE"].tolist() == ["A-U Alle economische activiteiten"] * 2 + ["C Industrie"] * 2
    assert df["MAAT"].tolist() == [openstaand.LAATSTE_KWARTAAL, openstaand.GEMIDDELDE] * 2
    # Gelderland, C: 21,4 in 2026 kw3; het gemiddelde van 21,1 21,2 21,3 21,4 is 21,25.
    assert df["VACATURES"].tolist() == [20_400, 20_250, 21_400, 21_250]
    assert df["Perioden"].tolist()[:2] == ["2026 3e kwartaal", "2025 4e kwartaal t/m 2026 3e kwartaal"]
    assert df["Periodestatus"].tolist() == ["Voorlopig"] * 4  # een gemiddelde met een voorlopig kwartaal is voorlopig
    assert (df["PROVINCIE"] == "Gelderland").all()


def test_zonder_sectie_alle_secties_na_het_totaal_en_het_totaal_als_sectie_alleen():
    alle = openstaande_vacatures(_tabel(), "Fryslân")
    assert alle["SECTIE"].str.split().str[0].unique().tolist() == ["A-U", "C", "Q"]
    totaal = openstaande_vacatures(_tabel(), "Fryslân", sectie="A-U")
    assert totaal["SECTIE"].unique().tolist() == ["A-U Alle economische activiteiten"]


def test_landelijk_is_de_regio_nederland():
    df = openstaande_vacatures(_tabel(), "Nederland")
    assert (df["PROVINCIE"] == "Nederland").all()
    assert df["VACATURES"].iloc[0] == 10_400


def test_een_lege_cel_is_geen_gegevens_ook_in_het_gemiddelde():
    df = openstaande_vacatures(_tabel(leeg={("PV25", "354200", "2026KW01")}), "Gelderland", sectie="Q")
    zorg = df[df["SECTIE"] == "Q Zorg"]
    assert zorg["VACATURES"].iloc[0] == 22_400  # het laatste kwartaal heeft een cijfer
    assert pd.isna(zorg["VACATURES"].iloc[1])  # het gemiddelde niet: nooit over minder kwartalen
    stand = openstaand.stand(_tabel(leeg={("PV25", "354200", "2026KW01")}), "PV25")
    assert stand.secties[1].gemiddelde.status == openstaand.GEEN_GEGEVENS


def test_het_laatste_kwartaal_komt_van_de_provincies():
    zonder = {(regio, sbi, "2026KW03") for regio in ("PV25", "PV21") for sbi in _SECTIES}
    tabel = _tabel(zonder=zonder)  # alleen Nederland heeft 2026 kw3
    assert tabel.perioden[tabel.laatste].code == "2026KW02"
    assert [p.code for p in openstaand.venster(tabel)] == ["2025KW03", "2025KW04", "2026KW01", "2026KW02"]


def test_een_te_kort_venster_geeft_geen_gemiddelde():
    tabel = openstaande_tabel(_SECTIES, _REGIOS, _perioden(_KWARTALEN[-3:]), _cellen())
    df = openstaande_vacatures(tabel, "Gelderland", sectie="C")
    assert df["Perioden"].tolist()[1] == ""
    assert pd.isna(df["VACATURES"].iloc[1]) and pd.isna(df["Periodestatus"].iloc[1])


def test_zonder_cijfers_voor_de_provincies_een_fout():
    zonder = {(regio, sbi, p) for regio in ("PV25", "PV21") for sbi in _SECTIES for p in _KWARTALEN}
    with pytest.raises(ValueError, match="geen cijfers voor de provincies"):
        _tabel(zonder=zonder)


@pytest.mark.parametrize(("regio", "sectie", "fout"), [("Atlantis", None, "geen regio"), ("Gelderland", "Z", "SBI")])
def test_een_onbekende_regio_of_sectie_is_een_fout(regio, sectie, fout):
    with pytest.raises(ValueError, match=fout):
        openstaande_vacatures(_tabel(), regio, sectie=sectie)


def test_de_filters_zijn_die_van_cbs():
    assert openstaand.LAADFILTER == "substringof('PV',RegioS) or substringof('NL01',RegioS)"
    assert openstaand.PROVINCIEFILTER == "substringof('PV',RegioS)"
