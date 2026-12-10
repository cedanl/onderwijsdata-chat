"""Een getal dat in het gesprek een ondergrens was, krijgt ook in het rapport "ten minste" of "≥" (#1482).

K19a, persona p7: de chat toonde de instroom van Management transport en logistiek (ROC van Twente) als "≥ 46" en
"≥ 20" (onderdrukte DUO-cellen, #1438); het rapport schreef "daalde van 46 in 2021 naar 20 in 2025" als exacte
aantallen. Fixture: de instroom per jaar uit DUO-rijen met een -1 in 2021 en 2025; 2023 heeft er geen.
"""

import asyncio
import json

import pandas as pd
import pytest

from agent import report
from agent.loop import LoopResult
from agent.ondergrenstekst import met_ondergrens
from agent.report import ReportSpec
from agent.report_ondergrens import met_ondergrenzen
from tests.rapportfiguren import vaste_figuren
from tools import store
from tools.query import query_data
from tools.schemas import TOOL_GET_DUO_DATA, TOOL_QUERY_DATA
from tools.store import KeyMeta

_BRON = "duo:instromende-mbo-studenten:0"
_ZIN = "De instroom daalde van 46 in 2021 naar 20 in 2025; in 2023 waren het 39."


@pytest.fixture(autouse=True)
def _store():
    store.clear()
    yield
    store.clear()


def _per_jaar(aantallen: list[int] | None = None) -> str:
    """query_data(group_by=STUDIEJAAR, aggregate=sum) op de instroom van één opleiding; -1 is een onderdrukte cel."""
    df = pd.DataFrame(
        {
            "STUDIEJAAR": ["2021"] * 3 + ["2023"] * 2 + ["2025"] * 3,
            "AANTAL": aantallen or [40, 6, -1, 30, 9, 15, 5, -1],
        }
    )
    store.put(_BRON, df, KeyMeta(bron="duo", dataset="instromende-mbo-studenten", resource=0))
    return query_data(_BRON, group_by=["STUDIEJAAR"], aggregate={"AANTAL": "sum"})


def _spec(conclusie: str = _ZIN, **velden) -> ReportSpec:
    return ReportSpec(
        title="Instroom 46 en 20 bij ROC van Twente",
        onderzoeksvraag="Daalde de instroom van 46 naar 20?",
        conclusie=conclusie,
        definities=[{"begrip": "Telling (instromende-mbo-studenten)", "definitie": "Telt 46 en 20 personen."}],
        bronnen=["DUO, instromende-mbo-studenten 46 20"],
        beantwoordt_niet=["Cellen met -1 uitgesloten: 46 en 20 zijn kleiner dan de werkelijkheid."],
        **velden,
    )


def test_46_en_20_krijgen_ten_minste_en_39_zonder_onderdrukte_cel_niet():
    spec = met_ondergrenzen(_spec(), [_per_jaar()])

    assert (
        spec.conclusie
        == "De instroom daalde van ten minste 46 in 2021 naar ten minste 20 in 2025; in 2023 waren het 39."
    )


def test_een_tabelcel_in_de_toelichting_krijgt_het_teken_en_een_opsomming_een_hoofdletter():
    tabel = "| Jaar | Instroom |\n|---|---:|\n| 2021 | 46 |\n| 2023 | 39 |\n| 2025 | 20 |"
    spec = _spec(
        beantwoordt=["46 in 2021 tegen 20 in 2025"],
        visualisaties=[{"titel": "Instroom 46 naar 20", "toelichting": tabel, "figure_json": "{}"}],
    )

    spec = met_ondergrenzen(spec, [_per_jaar()])

    assert spec.visualisaties[0]["toelichting"] == tabel.replace("| 46 |", "| ≥ 46 |").replace("| 20 |", "| ≥ 20 |")
    assert spec.beantwoordt == ["Ten minste 46 in 2021 tegen ten minste 20 in 2025"]
    assert spec.visualisaties[0]["titel"] == "Instroom 46 naar 20"


def test_titel_onderzoeksvraag_definities_bronnen_en_voorbehoud_blijven():
    voor = _spec()

    na = met_ondergrenzen(_spec(), [_per_jaar()])

    for veld in ("title", "onderzoeksvraag", "definities", "bronnen", "beantwoordt_niet"):
        assert getattr(na, veld) == getattr(voor, veld)
    assert na.conclusie.replace("ten minste ", "") == voor.conclusie


def test_een_selectie_zonder_onderdrukte_cellen_krijgt_geen_ten_minste():
    resultaat = _per_jaar([40, 6, 1, 30, 9, 15, 4, 1])

    assert met_ondergrenzen(_spec("Van 47 in 2021 naar 20 in 2025."), [resultaat]).conclusie == (
        "Van 47 in 2021 naar 20 in 2025."
    )


@pytest.mark.parametrize("voorbehoud", ["ten minste 46", "minstens 46", "≥ 46", "ruim 46", "Ten minste **46**"])
def test_een_getal_met_een_voorbehoud_krijgt_geen_tweede(voorbehoud):
    zin = f"In 2021 waren het {voorbehoud} instromers."

    assert met_ondergrenzen(_spec(zin), [_per_jaar()]).conclusie == zin


def test_een_engelse_conclusie_krijgt_geen_teken():
    engels = "Intake fell from 46 in 2021 to 20 in 2025, which is a decline for the programme."

    assert met_ondergrenzen(_spec(engels), [_per_jaar()]).conclusie == engels


def test_de_chat_houdt_de_getallen_van_de_getalcontrole():
    """Alleen het rapport neemt ook getallen onder 1.000 mee; het chatantwoord verandert niet (#1438)."""
    resultaat = _per_jaar()

    assert met_ondergrens(_ZIN, [resultaat]) == _ZIN
    assert "ten minste 46" in met_ondergrens(_ZIN, [resultaat], ook_klein=True)


def test_het_rapport_zet_ten_minste_bij_een_ondergrens_uit_het_rekenbewijs(monkeypatch):
    """Via `generate`: de berekening uit het gesprek levert de binding; de controles zien de tekst van het model."""
    resultaat = _per_jaar()
    sessie = {
        "data_keys": [_BRON],
        "data_provenance": {
            _BRON: {"name": TOOL_GET_DUO_DATA, "arguments": {"dataset_id": "instromende-mbo-studenten", "resource": 0}}
        },
        "turns": [{"question": "Hoe ontwikkelt de instroom zich?"}],
        "rekenbewijs": [
            {
                "tool": TOOL_QUERY_DATA,
                "argumenten": {"data_key": _BRON, "group_by": ["STUDIEJAAR"], "aggregate": {"AANTAL": "sum"}},
                "resultaat": resultaat,
            }
        ],
    }
    antwoord = json.dumps(
        {
            "onderzoeksvraag": "Hoe ontwikkelt de instroom van 46 zich?",
            "beantwoordt": ["De instroom per jaar"],
            "beantwoordt_niet": ["De oorzaken"],
            "conclusie": _ZIN,
        }
    )
    gezien: list[str] = []
    vaste_figuren(monkeypatch)

    async def loop(messages, *, check, **_):
        gezien.extend(check(antwoord, []))
        return LoopResult(text=antwoord)

    async def stil(_event):
        pass

    monkeypatch.setattr(report, "tool_loop", loop)
    spec = asyncio.run(report.generate(sessie, stil))

    assert "ten minste 46 in 2021" in spec.conclusie and "ten minste 20 in 2025" in spec.conclusie
    assert "ten minste 39" not in spec.conclusie
    assert "ten minste" not in spec.onderzoeksvraag
    assert gezien == []
