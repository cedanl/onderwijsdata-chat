"""Een getypte constante die geen bronwaarde kan zijn, telt niet als totaal voor een terugrekening (#1589).

De terugrekenwacht (#1265) nam elk getal dat het script typt als mogelijk totaal. De `1` uit `.sum(axis=1)` gaf zo bij
elke onderdrukte DUO-cel een "reconstructie" 1 - 0 = 1, en een niveaucode 1 in de uitkomst liet run_analysis weigeren.

De fixture lijkt op `duo:mbo-studenten-per-instelling:2` (per instelling, niveau en sector de kolommen MAN2025 en
VROUW2025): ROC van Amsterdam (25PZ) telt per niveau 2.018 / 6.959 / 4.116 / 20.402, met -1-cellen in en buiten de
selectie.
"""

import json

import pandas as pd
import pytest

from tools import afhankelijkheid, store, terugrekenen
from tools.analysis import run_analysis
from tools.schemas import TOOL_RUN_ANALYSIS

KEY = "duo:mbo-studenten-per-instelling:2"
TOTAAL = "duo:totaal-per-jaar:0:test"
_KOLOMMEN = ["INSTELLINGSCODE", "INSTELLINGSNAAM", "NIVEAU", "OPLEIDING", "LEERWEG", "MAN2025", "VROUW2025"]
# Logistiek: bol 0 mannen, bbl -1. Met een getypt totaal 1 is dat een "reconstructie" 1 - 0 = 1.
_RIJEN = [
    ("25PZ", "ROC van Amsterdam", 1, "Entree", "BOL", 1000, 1018),
    ("25PZ", "ROC van Amsterdam", 1, "Entree", "BBL", 0, -1),
    ("25PZ", "ROC van Amsterdam", 2, "Logistiek", "BOL", 0, 600),
    ("25PZ", "ROC van Amsterdam", 2, "Logistiek", "BBL", -1, 400),
    ("25PZ", "ROC van Amsterdam", 2, "Zorg", "BOL", 3000, 2959),
    ("25PZ", "ROC van Amsterdam", 3, "Economie", "BOL", 2000, 2116),
    ("25PZ", "ROC van Amsterdam", 4, "Techniek", "BOL", 10000, 10402),
    ("00GT", "Albeda", 2, "Zorg", "BOL", -1, 50),
    ("00GT", "Albeda", 3, "Economie", "BOL", 30, 40),
]
_NIVEAUTOTALEN = [2018, 6959, 4116, 20402]

SCRIPT_A = (
    "d = df[df['INSTELLINGSCODE']=='25PZ'].copy()\n"
    "d['TOT'] = d[['MAN2025','VROUW2025']].sum(axis=1, min_count=0)\n"
    "r = d.groupby('NIVEAU').agg(MAN=('MAN2025','sum'), VROUW=('VROUW2025','sum'), AANTAL=('TOT','sum'), "
    "rijen=('TOT','size')).reset_index()\n"
    "result = r.to_dict('records')"
)
SCRIPT_B = (
    "d = df[df['INSTELLINGSCODE']=='25PZ'].copy()\n"
    "d['TOT'] = d['MAN2025'].fillna(0) + d['VROUW2025'].fillna(0)\n"
    "result = d.groupby('NIVEAU')['TOT'].sum().reset_index().to_dict('records')"
)
SCRIPT_C = (
    "d = df[df['INSTELLINGSCODE']=='25PZ'].copy()\n"
    "d['TOT'] = d[['MAN2025','VROUW2025']].fillna(0).sum(axis=1)\n"
    "r = d.groupby('NIVEAU')['TOT'].sum().reset_index()\n"
    "r['NIVEAU'] = 'niveau ' + r['NIVEAU'].astype(str)\n"
    "result = r.to_dict('records')"
)


@pytest.fixture(autouse=True)
def fixture():
    store.put(
        KEY,
        pd.DataFrame(_RIJEN, columns=_KOLOMMEN),
        store.KeyMeta(bron="duo", dataset="mbo-studenten-per-instelling", resource=2),
    )
    store.put(
        TOTAAL,
        pd.DataFrame([{"JAAR": 2023, "AANTAL": 203}]),
        store.KeyMeta(bron="duo", dataset="totaal-per-jaar", periodekolom="JAAR"),
    )
    store.put(
        "duo:delen-per-sector:0:test",
        pd.DataFrame(
            [
                {"JAAR": 2023, "SECTOR": "Economie", "AANTAL": 120},
                {"JAAR": 2023, "SECTOR": "Techniek", "AANTAL": -1},
                {"JAAR": 2023, "SECTOR": "Zorg", "AANTAL": 80},
            ]
        ),
        store.KeyMeta(bron="duo", dataset="delen-per-sector", periodekolom="JAAR"),
    )
    yield


def _rijen(uitkomst) -> list[dict]:
    assert uitkomst != terugrekenen.MELDING, uitkomst
    tekst = uitkomst[0] if isinstance(uitkomst, tuple) else uitkomst
    uit = json.loads(tekst)
    return uit["resultaat"] if "resultaat" in uit else uit["rijen"]


# --- 1. script A geeft de niveautotalen ---


def test_script_a_met_axis_1_geeft_de_niveautotalen_en_geen_weigering():
    rijen = _rijen(run_analysis(code=SCRIPT_A, data_key=KEY))
    assert [r["NIVEAU"] for r in rijen] == [1, 2, 3, 4]
    assert [r["AANTAL"] for r in rijen] == _NIVEAUTOTALEN


def test_script_b_zonder_axis_geeft_dezelfde_totalen():
    rijen = _rijen(run_analysis(code=SCRIPT_B, data_key=KEY))
    assert [r["TOT"] for r in rijen] == _NIVEAUTOTALEN


# --- 2. getallen die geen bronwaarde kunnen zijn, zijn geen totaal ---


@pytest.mark.parametrize(
    "code",
    [
        "d = df[['MAN2025','VROUW2025']].sum(axis=1, min_count=0)",
        "d = df.sum(1)",
        "d = df.mean(axis=0, ddof=1)",
        "d = df.round(decimals=2)",
        "d = round(df['MAN2025'].mean(), 2)",
        "d = df.iloc[0]",
        "d = df['MAN2025'].values[3]",
        "d = df.head(3)",
        "d = df.nlargest(n=4, columns='MAN2025')",
        "d = df.iloc[1:4]",
    ],
)
def test_een_axis_positie_of_aantal_decimalen_is_geen_getypt_getal(code):
    assert afhankelijkheid.getypte_getallen(code) == ()


def test_een_echt_getypt_totaal_blijft_een_getypt_getal():
    assert afhankelijkheid.getypte_getallen("x = 203 - df.loc[df['JAAR'] == 2023, 'AANTAL'].sum()") == (203, 2023)
    assert afhankelijkheid.getypte_getallen("x = df['AANTAL'].sum(axis=0) - 987650 + 4") == (4, 987650)


def test_een_getypte_1_tot_en_met_4_is_geen_totaal_voor_een_terugrekening():
    """Een totaal met een onderdrukte DUO-cel erin is groter dan 4: zichtbare delen zijn 0 of minstens 5."""
    assert terugrekenen.reconstructies([KEY], [1]) == terugrekenen.reconstructies([KEY])
    assert terugrekenen.reconstructies([KEY], [4]) == terugrekenen.reconstructies([KEY])


def test_een_echte_reconstructie_met_een_getypt_totaal_blijft_geweigerd():
    uitkomst = run_analysis(
        code="result = int(203 - df.loc[df['JAAR'] == 2023, 'AANTAL'].sum())",
        data_key="duo:delen-per-sector:0:test",
    )
    assert uitkomst == terugrekenen.MELDING


# --- 3. een niveaucode of label met 1-4 is op zichzelf geen terugrekening ---


def test_script_c_met_niveau_als_tekst_geeft_geen_weigering():
    rijen = _rijen(run_analysis(code=SCRIPT_C, data_key=KEY))
    assert [r["NIVEAU"] for r in rijen] == ["niveau 1", "niveau 2", "niveau 3", "niveau 4"]
    assert [r["TOT"] for r in rijen] == _NIVEAUTOTALEN


@pytest.mark.parametrize(
    "uitkomst",
    [
        [{"NIVEAU": 3, "AANTAL": 4116}],
        {"niveau": {"0": 3}, "AANTAL": {"0": 4116}},
        "Op niveau 3 stonden 4.116 studenten.",
        [{"label": "mbo niveau 3", "aantal": 4116}],
    ],
)
def test_een_niveaucode_naast_een_reconstructie_met_dezelfde_waarde_is_geen_treffer(uitkomst):
    """De reconstructie van de Techniek-cel is 3 (203 - 120 - 80); niveau 3 is een label, geen aantal."""
    keys = ["duo:delen-per-sector:0:test", TOTAAL]
    assert {r.waarde for r in terugrekenen.reconstructies(keys)} == {3}
    assert not terugrekenen.teruggerekend(uitkomst, keys)
    assert terugrekenen.teruggerekend([{"NIVEAU": 2, "AANTAL": 3}], keys)


# --- 4. na een weigering een uitleg, geen nieuwe pogingen tot de tijdsgrens ---


def test_de_weigering_van_run_analysis_zegt_het_model_hoe_het_verder_moet():
    from agent.terugrekening import VERVOLG, voor_model

    inhoud = voor_model(TOOL_RUN_ANALYSIS, terugrekenen.MELDING)
    assert inhoud.startswith(terugrekenen.MELDING) and VERVOLG in inhoud
    assert "niet opnieuw" in VERVOLG
    # Andere tools en andere uitkomsten blijven zoals ze zijn.
    assert voor_model(TOOL_RUN_ANALYSIS, '{"resultaat": 3}') == '{"resultaat": 3}'
    assert voor_model("compute_kpi", "x") == "x"
    assert voor_model("compute_kpi", json.dumps({"fout": terugrekenen.MELDING}, ensure_ascii=False)).endswith(VERVOLG)


def test_in_de_toolloop_krijgt_het_model_de_weigering_met_de_uitleg(monkeypatch):
    """De weigering gaat met `VERVOLG` naar het model; de stap zelf houdt de melding zoals ze is."""
    import asyncio

    from agent import loop as loop_module
    from agent.stream import StreamResult
    from agent.terugrekening import VERVOLG

    stappen = [
        StreamResult(text="", tool_calls=[{"id": "t1", "name": TOOL_RUN_ANALYSIS, "arguments": '{"code": "x"}'}]),
        StreamResult(text="De bron onderdrukte een cel; de zichtbare delen zijn 120 en 80.", tool_calls=[]),
    ]

    async def fake_completion(*args, **kwargs):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return stappen.pop(0)

    async def fake_execute(call, emit, recept_van=None):
        return terugrekenen.MELDING, None

    async def emit(event):
        pass

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute)
    messages = [{"role": "user", "content": "vraag"}]
    result = asyncio.run(
        loop_module.tool_loop(
            messages, model="openai/gpt-4o", tools=[], emit=emit, max_iterations=6, max_result_chars=2000
        )
    )

    (inhoud,) = [m["content"] for m in messages if m["role"] == "tool"]
    assert inhoud.startswith(terugrekenen.MELDING) and inhoud.endswith(VERVOLG)
    assert result.steps == [(TOOL_RUN_ANALYSIS, terugrekenen.MELDING)]
    assert result.text.startswith("De bron onderdrukte een cel")
