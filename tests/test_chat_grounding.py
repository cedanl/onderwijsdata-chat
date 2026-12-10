"""Getallen in een chatantwoord komen uit de data van het gesprek (#185).

Live-audit 7a: de chat gaf 6.340 waar de toolrijen 5.943 optelden, en "9,5%"
waar het 9,6% was. Rapport en dashboard werden gecontroleerd, de chat niet.
"""

import asyncio
import importlib
import json

import pandas as pd
import pytest

from agent import controles
from agent.niet_meegeteld import KOP as NIET_KOP
from agent.niet_meegeteld import NIET_MEEGETELD
from agent.probleem import INGEHOUDEN
from agent.stream import StreamResult
from tools import store
from tools.store import KeyMeta

# Deze tests gaan over wat het model daarna doet; een kale testvraag als "Hoeveel eerstejaars?" krijgt anders de
# afbakeningskaart uit code (#932). De kaart zelf staat in test_afbakeningsvraag.py.
pytestmark = pytest.mark.usefixtures("zonder_scopekaart")


def _niet_meegeteld(dataset: str) -> str:
    """De regel die een DUO-telling krijgt (#743), als eigen alinea direct onder de kernzin (#1536)."""
    return f"\n\n{NIET_KOP} {NIET_MEEGETELD[dataset]}."


run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")

_QUERY = {"id": "q", "name": "query_data", "arguments": '{"data_key": "duo:p02"}'}
_ROWS = json.dumps({"data_key": "duo:p02:a", "rijen": [{"AANTAL": 5943}]})


def _chat(monkeypatch, steps: list[StreamResult], messages=None, tool_result: str = _ROWS):
    async def fake_completion(*args, **kwargs):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return steps.pop(0)

    async def fake_execute_tool(call, emit, recept_van=None):
        return tool_result, None

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute_tool)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    text = asyncio.run(
        run_module.run(
            messages or [{"role": "user", "content": "Hoeveel eerstejaars?"}],
            {},
            emit,
            asyncio.Event(),
            model="openai/gpt-4o",
        )
    )
    return text, events


def test_unsourced_number_gets_one_correction_and_the_unchecked_text_is_withdrawn(monkeypatch):
    text, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_QUERY]),
            StreamResult(text="In totaal 6.340 eerstejaars.", tool_calls=[]),
            StreamResult(text="In totaal 5.943 eerstejaars.", tool_calls=[]),
        ],
    )

    assert text == "In totaal 5.943 eerstejaars."
    types = [e["type"] for e in events]
    cancel = types.index("message_cancel")
    assert types[cancel + 1 :].count("message_start") == 1
    end = events[-1]
    assert end["type"] == "message_end" and "controle" not in end


def test_number_that_stays_unsourced_withholds_the_answer(monkeypatch):
    """Besluit #207 (optie C): een getal zonder bron is hard; het antwoord wordt ingehouden."""
    text, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_QUERY]),
            StreamResult(text="In totaal 6.340 eerstejaars.", tool_calls=[]),
            StreamResult(text="Toch 6.340.", tool_calls=[]),
        ],
    )

    assert text == INGEHOUDEN
    assert events[-1]["type"] == "message_end"
    assert events[-1]["content"] == INGEHOUDEN
    assert events[-1]["controle"] == ["6.340 staat niet in de opgehaalde data."]


def test_alleen_de_zin_met_het_ongedekte_getal_vervalt_na_de_herkansing(monkeypatch):
    """#619: een lang antwoord met één eigen berekening dat ook na de herkansing blijft, werd ingehouden."""
    antwoord = "In 2024 waren er 5.943 eerstejaars.\n\nDat is 11.111 meer dan in 2023. Het verschil zit bij het hbo."
    text, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_QUERY]),
            StreamResult(text=antwoord, tool_calls=[]),
            StreamResult(text=antwoord, tool_calls=[]),
        ],
    )

    assert text == "In 2024 waren er 5.943 eerstejaars.\n\nHet verschil zit bij het hbo."
    end = events[-1]
    assert end["content"] == text
    assert end["controle"] == [
        "Zinnen met een getal dat niet in de opgehaalde data staat, zijn weggelaten. "
        "Stel de vraag opnieuw, of preciezer, voor die cijfers."
    ]


def test_de_herkansing_vraagt_ook_verschillen_en_percentages_uit_de_data():
    instructie = controles.correctie(["70,8% staat niet in de opgehaalde data."])

    assert "verschillen, percentages en aandelen" in instructie
    assert "compute_kpi" in instructie


def test_soft_problem_keeps_the_answer_with_a_warning(monkeypatch):
    """Een getal dat alleen de gebruiker noemde is zacht: een weerlegging citeert het ook (#207, #214)."""
    earlier = [{"role": "user", "content": "Het waren toch 987654 studenten?"}]
    text, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_QUERY]),
            StreamResult(text="Nee, niet 987654 maar 5.943.", tool_calls=[]),
            StreamResult(text="Nee: niet 987654, het waren er 5.943.", tool_calls=[]),
        ],
        earlier,
    )

    # Het antwoord en de waarschuwing eronder in dezelfde notatie als de grafiek (CH-11r, #445).
    assert text == "Nee: niet 987.654, het waren er 5.943."
    assert events[-1]["content"] == text
    assert events[-1]["controle"] == [
        "987.654 staat alleen in een eerder bericht van de gebruiker, niet in de opgehaalde data."
    ]


def test_number_from_an_earlier_turn_is_sourced(monkeypatch):
    earlier = [
        {"role": "user", "content": "Hoeveel voltijdstudenten had de HU in 2021?"},
        {"role": "assistant", "content": "In 2021/22 waren het 28.355 personen."},
        {"role": "user", "content": "Herhaal dat getal."},
    ]
    text, events = _chat(monkeypatch, [StreamResult(text="Het waren 28.355 personen.", tool_calls=[])], earlier)

    assert text == "Het waren 28.355 personen."
    assert "message_cancel" not in [e["type"] for e in events]
    assert "controle" not in events[-1]


def test_wrong_schooljaar_gets_a_correction_with_the_right_code(monkeypatch):
    """Live-audit 7a: gevraagd 2025/26, geselecteerd 2024, antwoord 7.418 (#187)."""
    import pandas as pd

    from tools import store
    from tools.store import KeyMeta

    store.clear()
    store.put(
        "duo:p01hoinges:3",
        pd.DataFrame({"STUDIEJAAR": [2024, 2025], "AANTAL": [7418, 7408]}),
        KeyMeta(bron="duo", dataset="p01hoinges", resource=3, periodekolom="STUDIEJAAR", schooljaren=(2024, 2025)),
    )

    def query(jaar, cid):
        return {
            "id": cid,
            "name": "query_data",
            "arguments": json.dumps({"data_key": "duo:p01hoinges:3", "filters": {"STUDIEJAAR": jaar}}),
        }

    steps = [
        StreamResult(text="", tool_calls=[query(2024, "a")]),
        StreamResult(text="In 2025/26 waren het 7.418 deeltijdstudenten.", tool_calls=[]),
        StreamResult(text="", tool_calls=[query(2025, "b")]),
        StreamResult(text="In 2025/26 waren het 7.408 deeltijdstudenten.", tool_calls=[]),
    ]
    seen: list = []

    async def fake_completion(*args, **kwargs):
        seen.append(list(kwargs["messages"]))
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return steps.pop(0)

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    text = asyncio.run(
        run_module.run(
            [{"role": "user", "content": "Hoeveel deeltijdstudenten had de HU in 2025/26?"}],
            {},
            emit,
            asyncio.Event(),
            model="openai/gpt-4o",
        )
    )
    store.clear()

    assert text == "In 2025/26 waren het 7.408 deeltijdstudenten." + _niet_meegeteld("p01hoinges")
    correctie = seen[2][-1]["content"]
    assert "2025/26" in correctie and "STUDIEJAAR=2025" in correctie
    assert "controle" not in events[-1]


def test_card_shows_the_finding_and_the_model_gets_the_instruction(monkeypatch):
    """#215: onder de kaart stond "Selecteer STUDIEJAAR=2025." — een opdracht aan het model."""
    import pandas as pd

    from tools import store
    from tools.store import KeyMeta

    store.clear()
    store.put(
        "duo:p01hoinges:3",
        pd.DataFrame({"STUDIEJAAR": [2024, 2025], "AANTAL": [7418, 7408]}),
        KeyMeta(bron="duo", dataset="p01hoinges", resource=3, periodekolom="STUDIEJAAR", schooljaren=(2024, 2025)),
    )
    query = {
        "id": "a",
        "name": "query_data",
        "arguments": json.dumps({"data_key": "duo:p01hoinges:3", "filters": {"STUDIEJAAR": 2024}}),
    }
    from tools.query import query_data

    rows = query_data("duo:p01hoinges:3", filters={"STUDIEJAAR": 2024})
    _, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[query]),
            StreamResult(text="In 2025/26 waren het 7.418.", tool_calls=[]),
            StreamResult(text="De correctie is terecht: in 2025/26 waren het 7.418.", tool_calls=[]),
        ],
        [{"role": "user", "content": "Hoeveel deeltijdstudenten had de HU in 2025/26?"}],
        tool_result=rows,
    )
    store.clear()

    controle = events[-1]["controle"]
    assert any("2025/26" in m for m in controle)
    assert any("eerdere versie" in m for m in controle)
    assert not any("Selecteer" in m or "Schrijf" in m for m in controle)


def test_other_institution_gets_a_correction_with_the_right_code(monkeypatch):
    """Live-audit 2: gevraagd de HU, gefilterd op 30TX (Aeres), reeks van Aeres getoond (#143)."""
    import pandas as pd

    from tools import store
    from tools.store import KeyMeta

    store.clear()
    store.put(
        "duo:p01hoinges:3",
        pd.DataFrame(
            {
                "INSTELLINGSCODE_ACTUEEL": ["25DW", "30TX"],
                "INSTELLINGSNAAM_ACTUEEL": ["Hogeschool Utrecht", "Aeres Hogeschool"],
                "AANTAL": [26370, 2880],
            }
        ),
        KeyMeta(
            bron="duo",
            dataset="p01hoinges",
            resource=3,
            instellingskolom="INSTELLINGSCODE_ACTUEEL",
            instellingen=("25DW", "30TX"),
        ),
    )

    def query(code, cid):
        return {
            "id": cid,
            "name": "query_data",
            "arguments": json.dumps({"data_key": "duo:p01hoinges:3", "filters": {"INSTELLINGSCODE_ACTUEEL": code}}),
        }

    steps = [
        StreamResult(text="", tool_calls=[query("30TX", "a")]),
        StreamResult(text="De HU had 2.880 voltijdstudenten.", tool_calls=[]),
        StreamResult(text="", tool_calls=[query("25DW", "b")]),
        StreamResult(text="De HU had 26.370 voltijdstudenten.", tool_calls=[]),
    ]
    seen: list = []

    async def fake_completion(*args, **kwargs):
        seen.append(list(kwargs["messages"]))
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return steps.pop(0)

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    text = asyncio.run(
        run_module.run(
            [{"role": "user", "content": "Hoeveel voltijdstudenten had de HU?"}],
            {},
            emit,
            asyncio.Event(),
            model="openai/gpt-4o",
        )
    )
    store.clear()

    # "De HU" is de afkorting: de Uitgangspunt-regel noemt de instelling volledig, en alleen de selectie waarop het
    # antwoord rust, niet de vervangen Aeres-selectie (#620).
    assert text == (
        "De HU had 26.370 voltijdstudenten.\n\n**Uitgangspunt:** Hogeschool Utrecht (25DW)"
        + _niet_meegeteld("p01hoinges")
    )
    correctie = seen[2][-1]["content"]
    assert "Hogeschool Utrecht (25DW)" in correctie and "INSTELLINGSCODE_ACTUEEL=25DW" in correctie
    assert "controle" not in events[-1]


def test_count_on_a_truncated_rio_page_gets_a_correction(monkeypatch):
    # Live-audit 8 (#195): de tool meldde meer_beschikbaar, het antwoord zei toch "landelijk 50".
    store.clear()
    store.put(
        "rio:erkenningen", pd.DataFrame({"code": range(50)}), KeyMeta(bron="rio", dataset="erkenningen", volledig=False)
    )
    page = json.dumps({"data_key": "rio:erkenningen", "opgehaalde_rijen": 50, "meer_beschikbaar": True})
    text, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[{"id": "r", "name": "get_rio_data", "arguments": "{}"}]),
            StreamResult(text="Er zijn landelijk 50 erkenningen.", tool_calls=[]),
            StreamResult(text="Het landelijke totaal is met deze data niet vast te stellen.", tool_calls=[]),
        ],
        tool_result=page,
    )
    store.clear()

    assert text == "Het landelijke totaal is met deze data niet vast te stellen."
    assert "message_cancel" in [e["type"] for e in events]


def test_wrong_label_next_to_a_correct_number_gets_a_correction(monkeypatch):
    # Live-audit 8 (#196): het getal klopte, de opleidingsvorm erbij niet.
    store.put("duo:p02:a", pd.DataFrame({"AANTAL": [5943]}), KeyMeta(bron="duo", dataset="p02ho1ejrs"))
    text, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_QUERY]),
            StreamResult(text="Deeltijd (DU): 5.943 eerstejaars.", tool_calls=[]),
            StreamResult(text="Deeltijd (DT): 5.943 eerstejaars.", tool_calls=[]),
        ],
    )

    assert text == "Deeltijd (DT): 5.943 eerstejaars." + _niet_meegeteld("p02ho1ejrs")
    assert "message_cancel" in [e["type"] for e in events]


def test_number_from_another_selected_year_gets_a_correction(monkeypatch):
    # Live-audit 8 (#197): beide jaren en beide getallen in de selectie, maar verwisseld.
    store.clear()
    store.put(
        "duo:p01hoinges:3:s",
        pd.DataFrame({"STUDIEJAAR": [2024, 2025], "AANTAL": [27135, 26370]}),
        KeyMeta(bron="duo", dataset="p01hoinges", periodekolom="STUDIEJAAR", afgeleid_van="duo:p01hoinges:3"),
    )
    rows = json.dumps(
        {
            "data_key": "duo:p01hoinges:3:s",
            "rijen": [
                {"STUDIEJAAR": 2024, "AANTAL": 27135},
                {"STUDIEJAAR": 2025, "AANTAL": 26370},
            ],
        }
    )
    text, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_QUERY]),
            StreamResult(text="In 2025/26 waren het 27.135 studenten.", tool_calls=[]),
            StreamResult(text="In 2025/26 waren het 26.370 studenten.", tool_calls=[]),
        ],
        tool_result=rows,
    )
    store.clear()

    assert text == "In 2025/26 waren het 26.370 studenten."
    assert "message_cancel" in [e["type"] for e in events]
    assert "controle" not in events[-1]


def test_duo_answer_gets_the_telling_block_from_code(monkeypatch):
    """Definitie en ondergrens komen uit de metadata, niet uit de formulering van het model (#321)."""
    import pandas as pd

    from tools import store
    from tools.store import KeyMeta

    store.clear()
    store.put(
        "duo:p01",
        pd.DataFrame({"AANTAL": [5943]}),
        KeyMeta(bron="duo", dataset="p01hoinges", teldefinitie="Ingeschrevenen: hoofdinschrijvingen op de peildatum."),
    )
    rows = json.dumps({"data_key": "duo:p01", "rijen": [{"AANTAL": 5943}]})

    text, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_QUERY]),
            StreamResult(text="In totaal 5.943 eerstejaars, geteld op peildatum.", tool_calls=[]),
        ],
        tool_result=rows,
    )

    assert text.startswith("In totaal 5.943 eerstejaars, geteld op peildatum." + _niet_meegeteld("p01hoinges"))
    assert text.endswith("Ingeschrevenen: hoofdinschrijvingen op de peildatum.")
    assert "**Telling**" in text
    assert events[-1]["type"] == "message_end" and events[-1]["content"] == text
    assert "controle" not in events[-1]


def test_number_only_from_the_user_is_a_claim_to_verify(monkeypatch):
    # #211: een getal dat de gebruiker noemde is geen bewijs.
    earlier = [{"role": "user", "content": "Het waren toch 987654 studenten?"}]
    _, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_QUERY]),
            StreamResult(text="Ja, 987654 studenten.", tool_calls=[]),
            StreamResult(text="Toch 987654.", tool_calls=[]),
        ],
        earlier,
    )

    assert events[-1]["controle"] == [
        "987.654 staat alleen in een eerder bericht van de gebruiker, niet in de opgehaalde data."
    ]


def test_de_intrekking_noemt_de_reden_en_de_controle_wordt_gelogd(monkeypatch, caplog):
    """CH-01: elke controle vuurde dezelfde toast af, 'klopte niet met de opgehaalde data', ook bij een
    stijlcontrole. De reden gaat nu mee in gewone taal, en het log noemt welke controle afging."""
    with caplog.at_level("INFO", logger="agent.run"):
        _, events = _chat(
            monkeypatch,
            [
                StreamResult(text="", tool_calls=[_QUERY]),
                StreamResult(text="In totaal 6.340 eerstejaars.", tool_calls=[]),
                StreamResult(text="In totaal 5.943 eerstejaars.", tool_calls=[]),
            ],
        )

    [cancel] = [e for e in events if e["type"] == "message_cancel"]
    assert cancel["reden"] and "6.340" in cancel["reden"][0]
    [toast] = [e for e in events if e["type"] == "toast"]
    assert "klopte niet met de opgehaalde data" not in toast["message"]
    assert "HERKANSING" in caplog.text and "ongedekte_getallen" in caplog.text


def test_ch01_verschil_van_twee_genoemde_getallen_wordt_niet_ingetrokken(monkeypatch, caplog):
    """N23: 478.660 - 475.460 = 3.200 → '3.200 staat niet in de opgehaalde data' → harde intrekking."""
    rijen = json.dumps({"data_key": "duo:p02:a", "rijen": [{"AANTAL": 15943}, {"AANTAL": 12120}]})
    antwoord = "Het aantal daalde van 15.943 naar 12.120, dat is 3.823 minder."
    with caplog.at_level("INFO", logger="agent.run"):
        text, events = _chat(
            monkeypatch,
            [StreamResult(text="", tool_calls=[_QUERY]), StreamResult(text=antwoord, tool_calls=[])],
            tool_result=rijen,
        )

    assert text == antwoord
    assert not [e for e in events if e["type"] == "message_cancel"]
    assert "controle" not in events[-1]
    assert "CONTROLES" in caplog.text and "ongedekte_getallen=ok" in caplog.text


def test_het_log_noemt_per_antwoord_de_uitkomst_van_elke_controle(monkeypatch, caplog):
    with caplog.at_level("INFO", logger="agent.run"):
        _chat(
            monkeypatch,
            [
                StreamResult(text="", tool_calls=[_QUERY]),
                StreamResult(text="In totaal 6.340 eerstejaars.", tool_calls=[]),
                StreamResult(text="In totaal 5.943 eerstejaars.", tool_calls=[]),
            ],
        )

    controles = [r.getMessage() for r in caplog.records if r.getMessage().startswith("CONTROLES")]
    assert len(controles) == 2  # vóór en na de herkansing
    assert "ongedekte_getallen=hard" in controles[0] and "metatekst=ok" in controles[0]
    assert "ongedekte_getallen=ok" in controles[1]


def test_toolnaam_in_de_bronnen_kost_geen_herschrijving(monkeypatch):
    """N25: het bronnenblok noemde get_rio_instelling; dat werd een extra modelronde."""
    antwoord = "In totaal 5.943 eerstejaars.\n\n**Bronnen**\n- DUO (via `query_data`)"
    text, events = _chat(
        monkeypatch,
        [StreamResult(text="", tool_calls=[_QUERY]), StreamResult(text=antwoord, tool_calls=[])],
    )

    assert not [e for e in events if e["type"] == "message_cancel"]
    assert text == "In totaal 5.943 eerstejaars.\n\n**Bronnen**\n- DUO"


def test_toolnaam_in_de_lopende_tekst_kost_geen_herschrijving(monkeypatch, caplog):
    """#1028 (audit L-09): "berekend met `query_data`" gaf een herkansing, de gebruiker zag het antwoord verdwijnen."""
    stappen = [
        StreamResult(text="", tool_calls=[_QUERY]),
        StreamResult(text="In totaal 5.943 eerstejaars, berekend met `query_data`.", tool_calls=[]),
        StreamResult(text="In totaal 5.943 eerstejaars.", tool_calls=[]),  # een herkansing; mag niet nodig zijn
    ]
    with caplog.at_level("INFO", logger="agent.run"):
        text, events = _chat(monkeypatch, stappen)

    assert len(stappen) == 1  # twee modelaanroepen: tool-aanroep en antwoord, geen derde
    assert not [e for e in events if e["type"] == "message_cancel"]
    assert "HERKANSING" not in caplog.text and "metatekst=ok" in caplog.text
    assert text == "In totaal 5.943 eerstejaars."
    assert events[-1]["content"] == "In totaal 5.943 eerstejaars."


_ENGELSE_VRAAG = [{"role": "user", "content": "How many first-year students were there in 2023?"}]


def test_engelse_vraag_met_nederlands_antwoord_krijgt_een_herkansing_in_het_engels(monkeypatch, caplog):
    """Besluit #326: de taal van de vraag; een Nederlands antwoord op een Engelse vraag is een zacht probleem."""
    with caplog.at_level("INFO", logger="agent.run"):
        text, events = _chat(
            monkeypatch,
            [
                StreamResult(text="", tool_calls=[_QUERY]),
                StreamResult(text="In 2023 waren er in totaal 5.943 eerstejaars aan de instelling.", tool_calls=[]),
                StreamResult(text="In 2023 there were 5,943 first-year students at the institution.", tool_calls=[]),
            ],
            messages=_ENGELSE_VRAAG,
        )

    controles = [r.getMessage() for r in caplog.records if r.getMessage().startswith("CONTROLES")]
    assert "verkeerde_antwoordtaal=zacht" in controles[0] and "ongedekte_getallen=ok" in controles[0]
    assert "verkeerde_antwoordtaal=ok" in controles[1]
    [cancel] = [e for e in events if e["type"] == "message_cancel"]
    assert "in het Engels gesteld" in cancel["reden"][0]
    assert text == "In 2023 there were 5,943 first-year students at the institution."


def test_schoon_engels_antwoord_op_een_engelse_vraag_blijft_zoals_het_is(monkeypatch, caplog):
    """Geen codepad maakt van een Engels antwoord een Nederlands: geen herkansing, geen andere notatie."""
    antwoord = "In 2023 there were 5,943 first-year students at the institution, a share of 100%."
    with caplog.at_level("INFO", logger="agent.run"):
        text, events = _chat(
            monkeypatch,
            [StreamResult(text="", tool_calls=[_QUERY]), StreamResult(text=antwoord, tool_calls=[])],
            messages=_ENGELSE_VRAAG,
        )

    assert text == antwoord
    assert not [e for e in events if e["type"] == "message_cancel"]
    assert events[-1]["content"] == antwoord and "controle" not in events[-1]
    assert "verkeerde_antwoordtaal=ok" in caplog.text and "ongedekte_getallen=ok" in caplog.text


def test_engels_getal_zonder_bron_valt_op(monkeypatch, caplog):
    """12,345 las de controle als twaalf met decimalen; in een Engels antwoord is het twaalfduizend (#326)."""
    with caplog.at_level("INFO", logger="agent.run"):
        _, events = _chat(
            monkeypatch,
            [
                StreamResult(text="", tool_calls=[_QUERY]),
                StreamResult(text="In 2023 there were 6,340 first-year students at the institution.", tool_calls=[]),
                StreamResult(text="In 2023 there were 5,943 first-year students at the institution.", tool_calls=[]),
            ],
            messages=_ENGELSE_VRAAG,
        )

    controles = [r.getMessage() for r in caplog.records if r.getMessage().startswith("CONTROLES")]
    assert "ongedekte_getallen=hard" in controles[0] and "ongedekte_getallen=ok" in controles[1]
    [cancel] = [e for e in events if e["type"] == "message_cancel"]
    assert "6.340" in cancel["reden"][0]


def test_percentage_met_decimale_punt_wordt_gecontroleerd_zoals_het_getoond_wordt(monkeypatch):
    """Getoond als 9,5%: dan toetst de controle het ook als percentage, niet als 9 en 5."""
    _, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_QUERY]),
            StreamResult(text="Er waren 5.943 eerstejaars, 9.5% meer dan het jaar ervoor.", tool_calls=[]),
            StreamResult(text="Er waren 5.943 eerstejaars.", tool_calls=[]),
        ],
    )

    [cancel] = [e for e in events if e["type"] == "message_cancel"]
    assert "9,5%" in cancel["reden"][0]


_EIGEN_BRONNEN = (
    "\n\n**Bronnen:**\n- Aantal eerstejaars van de opleidingen in het hoger onderwijs naar opleiding en geslacht (DUO)"
)


@pytest.mark.parametrize(
    "verzonnen",
    [
        # De eigen Bronnen van het model zijn Nederlands; de gebruiker leest een Engels antwoord.
        "There were 12,345 first-year students at Avans in 2023." + _EIGEN_BRONNEN,
        # Te kort voor een taal: 12,345 is dan twaalf met decimalen of twaalfduizend, en beide worden getoetst.
        "Avans had 12,345 enrolments in 2023.",
        "Total enrolment at Avans in 2023: 12,345.",
    ],
)
def test_engels_getal_zonder_bron_valt_op_ook_als_de_taal_niet_duidelijk_is(monkeypatch, caplog, verzonnen):
    """Controle en weergave beslissen de taal op dezelfde tekst; bij twijfel telt elke lezing (#326)."""
    with caplog.at_level("INFO", logger="agent.run"):
        text, events = _chat(
            monkeypatch,
            [
                StreamResult(text="", tool_calls=[_QUERY]),
                StreamResult(text=verzonnen, tool_calls=[]),
                StreamResult(text="In 2023 there were 5,943 first-year students at the institution.", tool_calls=[]),
            ],
            messages=_ENGELSE_VRAAG,
        )

    controles = [r.getMessage() for r in caplog.records if r.getMessage().startswith("CONTROLES")]
    assert "ongedekte_getallen=hard" in controles[0] and "ongedekte_getallen=ok" in controles[1]
    [cancel] = [e for e in events if e["type"] == "message_cancel"]
    assert "12.345" in cancel["reden"][0]
    assert text == "In 2023 there were 5,943 first-year students at the institution."


def test_getal_uit_de_data_in_een_kort_antwoord_valt_niet_op(monkeypatch, caplog):
    """Bij een onduidelijke taal toetst de controle beide lezingen, maar een getal uit de data blijft gedekt."""
    with caplog.at_level("INFO", logger="agent.run"):
        text, events = _chat(
            monkeypatch,
            [StreamResult(text="", tool_calls=[_QUERY]), StreamResult(text="Avans: 5,943 in 2023.", tool_calls=[])],
            messages=_ENGELSE_VRAAG,
        )

    assert "ongedekte_getallen=ok" in caplog.text
    assert not [e for e in events if e["type"] == "message_cancel"]
    assert text == "Avans: 5,943 in 2023."


_JE_VORM_MELDING = "Een zin spreekt je aan met u of jullie in plaats van met je."


def test_nederlands_antwoord_spreekt_je_aan_met_je(monkeypatch, caplog):
    """Testronde 13 okt (F-11): "het getal dat u noemt" naast "je". De code zet het om, zonder herkansing (#536)."""
    rijen = json.dumps({"data_key": "duo:p02:a", "rijen": [{"AANTAL": 3303}]})
    with caplog.at_level("INFO", logger="agent.run"):
        text, events = _chat(
            monkeypatch,
            [
                StreamResult(text="", tool_calls=[_QUERY]),
                StreamResult(text="Het getal dat u noemt, 3303, staat in de data.", tool_calls=[]),
            ],
            tool_result=rijen,
        )

    assert text == "Het getal dat je noemt, 3.303, staat in de data."
    assert events[-1]["content"] == text and "controle" not in events[-1]
    assert not [e for e in events if e["type"] == "message_cancel"]
    assert "overgebleven_u_vorm=ok" in caplog.text


def test_u_vorm_die_de_code_niet_kan_omzetten_krijgt_een_herkansing(monkeypatch, caplog):
    with caplog.at_level("INFO", logger="agent.run"):
        text, events = _chat(
            monkeypatch,
            [
                StreamResult(text="", tool_calls=[_QUERY]),
                StreamResult(text="Zoals u ziet, waren er in totaal 5.943 eerstejaars.", tool_calls=[]),
                StreamResult(text="In totaal waren er 5.943 eerstejaars.", tool_calls=[]),
            ],
        )

    controles = [r.getMessage() for r in caplog.records if r.getMessage().startswith("CONTROLES")]
    assert "overgebleven_u_vorm=zacht" in controles[0] and "ongedekte_getallen=ok" in controles[0]
    assert "overgebleven_u_vorm=ok" in controles[1]
    [cancel] = [e for e in events if e["type"] == "message_cancel"]
    assert cancel["reden"] == [_JE_VORM_MELDING]
    assert text == "In totaal waren er 5.943 eerstejaars."
    assert "controle" not in events[-1]


def test_u_vorm_die_blijft_is_een_waarschuwing_nooit_hard(monkeypatch):
    antwoord = "Zoals u ziet, waren er in totaal 5.943 eerstejaars."
    text, events = _chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[_QUERY]),
            StreamResult(text=antwoord, tool_calls=[]),
            StreamResult(text=antwoord, tool_calls=[]),
        ],
    )

    assert text == antwoord != INGEHOUDEN
    assert events[-1]["content"] == antwoord
    assert events[-1]["controle"] == [_JE_VORM_MELDING]


def test_u_vorm_in_de_eigen_bronnen_blijft_staan_en_kost_geen_herkansing(monkeypatch, caplog):
    """Een brontitel is een citaat: de code zet hem niet om en de controle telt hem niet."""
    antwoord = "In totaal 5.943 eerstejaars.\n\n**Bronnen**\n- DUO, Wat u moet weten over de instroom"
    with caplog.at_level("INFO", logger="agent.run"):
        text, events = _chat(
            monkeypatch,
            [StreamResult(text="", tool_calls=[_QUERY]), StreamResult(text=antwoord, tool_calls=[])],
        )

    assert text == antwoord
    assert not [e for e in events if e["type"] == "message_cancel"]
    assert "overgebleven_u_vorm=ok" in caplog.text


def test_engels_antwoord_kent_geen_u_vorm(monkeypatch, caplog):
    antwoord = "In 2023 there were 5,943 first-year students at the institution, as in the U.S. data."
    with caplog.at_level("INFO", logger="agent.run"):
        text, events = _chat(
            monkeypatch,
            [StreamResult(text="", tool_calls=[_QUERY]), StreamResult(text=antwoord, tool_calls=[])],
            messages=_ENGELSE_VRAAG,
        )

    assert text == antwoord
    assert not [e for e in events if e["type"] == "message_cancel"]
    assert "overgebleven_u_vorm=ok" in caplog.text
