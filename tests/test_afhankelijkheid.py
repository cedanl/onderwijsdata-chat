"""Drie uitkomsten van de afhankelijkheidscontrole, niet twee (CH-27, #456).

Een mislukte verstoringsproef gaf hetzelfde signaal als 'alles hangt van de data af',
en dus bronbewijs. Nu is 'niet vast te stellen' een eigen uitkomst, en fail-closed.
"""

import json

import pandas as pd
import pytest

from tools import sandbox
from tools.afhankelijkheid import AFHANKELIJK, ONAFHANKELIJK, ONBEPAALD, Toets, _waarden, toets

_DF = pd.DataFrame({"N": [1200, 3400]})


def test_een_afleiding_uit_de_data_is_afhankelijk():
    uitkomst = toets("result = int(df['N'].sum())", _DF, {}, 4600)
    assert (uitkomst.soort, uitkomst.constanten) == (AFHANKELIJK, ())


def test_een_getypt_getal_is_onafhankelijk():
    uitkomst = toets(
        "result = {'totaal': int(df['N'].sum()), 'vast': 987654}", _DF, {}, {"totaal": 4600, "vast": 987654}
    )
    assert (uitkomst.soort, uitkomst.constanten) == (ONAFHANKELIJK, (987654,))


def test_een_mislukte_verstoringsproef_is_niet_vast_te_stellen_en_telt_niet():
    code = "rij = df[df['N'] == 1200].iloc[0]\nresult = {'n': int(rij['N']), 'x': int(rij['N']) * 823 + 54}"
    uitkomst = toets(code, _DF, {}, {"n": 1200, "x": 987654})
    assert uitkomst.soort == ONBEPAALD
    assert uitkomst.constanten == (987654,)  # 1200 staat in de invoer en blijft bewijs


def test_een_filter_op_het_schooljaar_laat_de_proef_draaien():
    """C1 (#976): een som per instelling over 2021 en 2025. De proef vermenigvuldigde ook STUDIEJAAR, het filter gaf
    een lege selectie, de proef een fout, en 2.325 gold als constante: elf van de twaalf tabelrijen vielen weg."""
    df = pd.DataFrame({"STUDIEJAAR": [2021, 2021, 2025, 2025], "BRIN": ["01VU"] * 4, "N": [1200, 1125, 1000, 897]})
    code = (
        "d = df[df.STUDIEJAAR.isin([2021, 2025])].groupby(['BRIN', 'STUDIEJAAR'])['N'].sum().unstack()\n"
        "d.columns = ['n2021', 'n2025']\n"
        "result = d.reset_index()"
    )
    uitkomst = toets(code, df, {}, [{"BRIN": "01VU", "n2021": 2325, "n2025": 1897}])
    assert (uitkomst.soort, uitkomst.constanten) == (AFHANKELIJK, ())


def test_wat_alleen_van_het_jaar_afhangt_blijft_onafhankelijk():
    df = pd.DataFrame({"STUDIEJAAR": [2021, 2025], "N": [1200, 1897]})
    uitkomst = toets("result = int(df['STUDIEJAAR'].max()) * 7 + 12345", df, {}, 26520)
    assert uitkomst.constanten == (26520,)


def test_een_geerfde_constante_blijft_onafhankelijk():
    """Een waarde die een eerdere stap afkeurde, staat nu in de invoer; dat maakt haar geen bewijs."""
    df = pd.DataFrame({"T": [987654], "n": [2]})
    uitkomst = toets("result = int(df['T'].iloc[0])", df, {}, 987654, geerfd=(987654,))
    assert uitkomst.constanten == (987654,)


# --- #1475: per plek vergelijken, niet als verzameling over de hele uitkomst -------------------------------------------

# CBS 85519NED, de selectie van de app in persona-audit p1 (2026-12-09): Geslacht, GeboortelandOuders en Herkomstland
# totaal, twee onderwijsposities, sectorkamer zorg en totaal, positie totaal en "niet in onderwijs", 2015 t/m 2024. In
# de volgorde van CBS (ID), want de verstoring geeft elke rij een eigen factor.
_85519 = {
    ("A041867", "T001637", "T001357"): [476280, 483360, 487110, 497110, 503010, 508770, 502270, 482800, 468600, 465820],
    ("A041867", "T001637", "A041806"): [120080, 123430, 122660, 126990, 120340, 126790, 139030, 138160, 134670, 129830],
    ("A041867", "A051783", "T001357"): [143650, 144620, 147760, 153950, 161550, 169370, 172440, 169640, 162050, 158410],
    ("A041867", "A051783", "A041806"): [36190, 36730, 37490, 39050, 39060, 43070, 47570, 49470, 48230, 45450],
    ("A042648", "T001637", "T001357"): [330500, 334750, 344580, 352330, 357630, 361500, 359310, 341390, 329080, 326650],
    ("A042648", "T001637", "A041806"): [37010, 37730, 40440, 42200, 36570, 40050, 49470, 46560, 42950, 40410],
    ("A042648", "A051783", "T001357"): [101260, 102400, 105690, 111560, 117570, 122750, 126020, 121570, 115540, 113430],
    ("A042648", "A051783", "A041806"): [9970, 10240, 10920, 11640, 10560, 11860, 15400, 15000, 13850, 12710],
}
_SECTORKAMERS = {"T001637": "Totaal", "A051783": "Zorg, welzijn en sport"}
_POSITIES = {"T001357": "Totaal", "A041806": "Totaal niet in onderwijs"}


def _cbs_85519() -> pd.DataFrame:
    rijen = []
    for (positie_basis, sectorkamer, positie), waarden in _85519.items():
        for jaar, waarde in zip(range(2015, 2025), waarden, strict=True):
            rijen.append(
                {
                    "ID": len(rijen),
                    "OnderwijspositieBasisjaar": positie_basis,
                    "Sectorkamer": sectorkamer,
                    "PositieInVolgendStudiejaar": positie,
                    "Perioden": f"{jaar}SJ00",
                    "StudentenMbo_1": waarde,
                    "Sectorkamer_label": _SECTORKAMERS[sectorkamer],
                    "PositieInVolgendStudiejaar_label": _POSITIES[positie],
                    "Perioden_label": f"{jaar}/'{(jaar + 1) % 100:02d} naar {jaar + 1}/'{(jaar + 2) % 100:02d}",
                    "Periodestatus": "Voorlopig" if jaar == 2024 else "Definitief",
                }
            )
    return pd.DataFrame(rijen)


# Het pivotscript van het model in gesprek d79cc344 (persona p1, "Wat is de uitval in de zorg?").
_PIVOT = (
    "d = df[df['OnderwijspositieBasisjaar']=='A042648']\n"
    "p = d.pivot_table(index=['Perioden_label','Periodestatus','Sectorkamer_label'], "
    "columns='PositieInVolgendStudiejaar_label', values='StudentenMbo_1', aggfunc='sum', dropna=False).reset_index()\n"
    "p['Aandeel niet in onderwijs (%)'] = (p['Totaal niet in onderwijs']/p['Totaal']*100).round(1)\n"
    "result = p.sort_values(['Sectorkamer_label','Perioden_label'])"
)


def _uitkomst(code: str, df: pd.DataFrame):
    uitkomst = sandbox.voer_uit(code, df, {})
    assert uitkomst.fout is None, uitkomst.fout
    return uitkomst.result


def test_berekende_percentages_die_in_een_andere_rij_terugkomen_blijven_bewijs():
    """#1475: 10,3%, 11,2% en 12,2% kwamen in de verstoorde herhaling terug als percentage van een andere rij. Als
    verzameling over de hele uitkomst leken ze vast; per cel zijn ze dat niet."""
    df = _cbs_85519()
    result = _uitkomst(_PIVOT, df)
    zorg = {
        r["Perioden_label"][:4]: r["Aandeel niet in onderwijs (%)"]
        for r in result
        if r["Sectorkamer_label"].startswith("Zorg") and r["Totaal"] == r["Totaal"]
    }
    assert {zorg[j] for j in ("2017", "2021", "2024")} >= {10.3, 12.2, 11.2}

    uitkomst = toets(_PIVOT, df, {}, result)

    assert not {10.3, 11.2, 12.2} & set(uitkomst.constanten)
    assert (uitkomst.soort, uitkomst.constanten) == (AFHANKELIJK, ())


def test_een_getypte_constante_naast_een_pivot_blijft_onafhankelijk():
    df = _cbs_85519()
    code = _PIVOT + "\nresult['norm'] = 987650 + 4"
    uitkomst = toets(code, df, {}, _uitkomst(code, df))
    assert uitkomst.constanten == (987654,)


def test_een_constante_via_een_variabele_in_elke_rij_blijft_onafhankelijk():
    """Geen literal: de controle ziet haar alleen doordat ze op elke plek van haar kolom gelijk blijft (#432)."""
    df = _cbs_85519()
    code = _PIVOT + "\nnorm = 987650\nresult['norm'] = norm + len(df) * 0 + 4"
    uitkomst = toets(code, df, {}, _uitkomst(code, df))
    assert 987654 in uitkomst.constanten


_TWINTIG = pd.DataFrame(
    {"instelling": [f"Instelling {i:02d}" for i in range(20)], "N": [1000 + 37 * i + (i % 3) * 11 for i in range(20)]}
)


@pytest.mark.parametrize(
    "volgorde",
    [
        "d.sort_values('aandeel', ascending=False)",
        "d.sort_values('aandeel').head(8)",
        "d.nlargest(5, 'aandeel')",
        "d.nsmallest(5, 'aandeel').reset_index(drop=True)",
    ],
)
def test_een_andere_rijvolgorde_maakt_een_berekend_getal_geen_constante(volgorde):
    """#1475: sorteren of een top-n geeft in de herhaling andere rijen op dezelfde plek; dat is geen constante."""
    code = f"d = df.assign(aandeel=(df['N'] / df['N'].sum() * 100).round(1))\nresult = {volgorde}"
    result = _uitkomst(code, _TWINTIG)

    assert toets(code, _TWINTIG, {}, result) == Toets(AFHANKELIJK)


@pytest.mark.parametrize("volgorde", ["d.nlargest(5, 'aandeel')", "d.sort_values('aandeel').head(8)"])
def test_een_andere_rijvolgorde_maakt_een_getypt_getal_niet_afhankelijk(volgorde):
    code = f"d = df.assign(aandeel=(df['N'] / df['N'].sum() * 100).round(1), norm=987650 + 4)\nresult = {volgorde}"
    uitkomst = toets(code, _TWINTIG, {}, _uitkomst(code, _TWINTIG))
    assert uitkomst.constanten == (987654,)


def test_een_constante_in_een_lijst_zonder_rijlabel_blijft_onafhankelijk():
    code = "x = 987650\nresult = [float(v) * 0 + x + 4 for v in df['N']]"
    uitkomst = toets(code, _TWINTIG, {}, _uitkomst(code, _TWINTIG))
    assert uitkomst.constanten == (987654,)


def test_een_constante_in_een_tekst_telt_zoals_voorheen():
    """Een tekst is één plek: zijn getallen tellen als verzameling, zoals de waarden van een figuur (#993)."""
    code = "x = 987650\nresult = f\"som {int(df['N'].sum())}, norm {x + 4}\""
    uitkomst = toets(code, _TWINTIG, {}, _uitkomst(code, _TWINTIG))
    assert uitkomst.constanten == (987654,)


# --- #1477: code- en sleutelkolommen blijven staan ---------------------------------------------------------------------

_P02 = pd.DataFrame(
    {
        "STUDIEJAAR": [2021, 2022, 2023, 2024, 2025] * 2,
        "INSTELLINGSCODE_ACTUEEL": ["25DW"] * 5 + ["21UI"] * 5,
        "OPLEIDINGSCODE_ACTUEEL": [34560] * 10,
        "GEMEENTENUMMER": [344] * 5 + [363] * 5,
        "AANTAL_EERSTEJAARS_INGESCHREVENEN": [533, 498, 470, 431, 404, 512, 505, 489, 470, 466],
    }
)


def test_een_filter_op_een_opleidingscode_laat_de_proef_draaien():
    """#1477: maal een factor werd OPLEIDINGSCODE_ACTUEEL 69120, het filter gaf een lege selectie, de proef een fout
    en elk afgeleid getal een scriptconstante: het hele antwoord werd ingehouden."""
    code = (
        "d = df[df.OPLEIDINGSCODE_ACTUEEL==34560]\n"
        "per_jaar = d.groupby('STUDIEJAAR')['AANTAL_EERSTEJAARS_INGESCHREVENEN'].sum()\n"
        "result = {'per_jaar': {int(j): int(n) for j, n in per_jaar.items()},\n"
        "          'verschil_pct': round(float(per_jaar[2025] / per_jaar[2021] * 100 - 100), 1)}"
    )
    assert toets(code, _P02, {}, _uitkomst(code, _P02)) == Toets(AFHANKELIJK)


def test_een_som_per_jaar_na_een_codefilter_hangt_van_de_data_af():
    code = (
        "d = df[df.OPLEIDINGSCODE_ACTUEEL==34560]\n"
        "result = d.groupby('STUDIEJAAR')['AANTAL_EERSTEJAARS_INGESCHREVENEN'].sum().reset_index()"
    )
    assert toets(code, _P02, {}, _uitkomst(code, _P02)) == Toets(AFHANKELIJK)


@pytest.mark.parametrize("kolom", ["OPLEIDINGSCODE_ACTUEEL", "GEMEENTENUMMER", "croho", "ID", "BRIN_NR"])
def test_code_en_sleutelkolommen_blijven_staan(kolom):
    frame = pd.DataFrame({kolom: [34560, 34561], "AANTAL": [10, 20]})
    verstoord = _waarden(frame)
    assert verstoord[kolom].tolist() == [34560, 34561]
    assert verstoord["AANTAL"].tolist() != [10, 20]


def test_een_som_over_een_gemeentenummer_hangt_van_de_data_af():
    code = "d = df[df.GEMEENTENUMMER==344]\nresult = int(d['AANTAL_EERSTEJAARS_INGESCHREVENEN'].sum())"
    assert toets(code, _P02, {}, _uitkomst(code, _P02)) == Toets(AFHANKELIJK)


def test_alleen_een_getypte_constante_blijft_onafhankelijk_naast_een_codefilter():
    code = "d = df[df.OPLEIDINGSCODE_ACTUEEL==34560]\nresult = {'n': len(d) * 0 + 987654}"
    uitkomst = toets(code, _P02, {}, _uitkomst(code, _P02))
    assert (uitkomst.soort, uitkomst.constanten) == (ONAFHANKELIJK, (987654,))


# --- #1561: een sleutel zonder tegenhanger in een dict per label, een lijst van getallen met een andere lengte ----------

_TOP = pd.DataFrame(
    {
        "instelling": [f"I{i:02d}" for i in range(20)],
        "STUDIEJAAR": [2025] * 20,
        "N": [1900 - 37 * i - (i % 3) * 11 for i in range(20)],
    }
)
_LANDELIJK = "a = 120000\nb = 135000\n"


@pytest.mark.parametrize(
    "script",
    [
        "d = df.nlargest(3, 'N')\n"
        "result = {r.instelling: {'N': int(r.N), 'landelijk': a + b} for r in d.itertuples()}",
        "d = df.sort_values('N', ascending=False).iloc[:3].assign(landelijk=a + b)\n"
        "result = d.set_index('instelling')[['N', 'landelijk']].to_dict('index')",
        "result = [a + b] + [int(v) for v in df.loc[df['N'] > 1500, 'N']]",
        "result = [int(v) for v in df.loc[df['N'] > 1500, 'N']] + [a + b]",
        "result = {str(int(df['N'].max())): a + b}",
    ],
)
def test_een_berekende_scriptconstante_in_een_dict_per_label_of_een_lijst_blijft_onafhankelijk(script):
    """#1561: de sleutels of de lengte verschillen in de herhaling; 255000 staat er wel op de overeenkomende plek."""
    code = _LANDELIJK + script
    uitkomst = toets(code, _TOP, {}, _uitkomst(code, _TOP))
    assert uitkomst.soort == ONAFHANKELIJK
    assert 255000 in uitkomst.constanten


def test_een_berekend_getal_in_een_dict_per_label_uit_de_data_blijft_bewijs():
    """#1475 in een dict per label: een berekend aandeel dat in de herhaling onder een andere sleutel staat, is geen
    constante."""
    code = (
        "d = df.assign(aandeel=(df['N'] / df['N'].sum() * 100).round(1)).nlargest(5, 'aandeel')\n"
        "result = {r.instelling: {'aandeel': r.aandeel, 'N': int(r.N)} for r in d.itertuples()}"
    )
    assert toets(code, _TWINTIG, {}, _uitkomst(code, _TWINTIG)) == Toets(AFHANKELIJK)


def test_een_berekend_getal_in_een_lijst_van_andere_lengte_blijft_bewijs():
    code = "result = [round(float(v) / 7, 3) for v in df.loc[df['N'] > 1500, 'N']]"
    assert toets(code, _TOP, {}, _uitkomst(code, _TOP)) == Toets(AFHANKELIJK)


def test_de_getalcontrole_vindt_de_scriptconstante_in_een_dict_per_label():
    """#1561 crit. 3: met het toolresultaat van script 1 (run_analysis) is 255.000 geen bewijs."""
    from agent.grounding import unverified
    from tools import store
    from tools.analysis import SCRIPTCONSTANTEN, run_analysis

    store.put("test:afh:1561", _TOP, store.KeyMeta(bron="test", dataset="test:afh:1561", volledig=True))
    code = _LANDELIJK + (
        "d = df.nlargest(3, 'N')\n"
        "result = {r.instelling: {'N': int(r.N), 'landelijk': a + b} for r in d.itertuples()}"
    )
    toolresultaat = run_analysis(code=code, data_key="test:afh:1561")
    assert isinstance(toolresultaat, str)
    assert 255000 in json.loads(toolresultaat)[SCRIPTCONSTANTEN]
    assert unverified("Landelijk waren er 255.000 studenten.", [toolresultaat]) == ["255.000"]
