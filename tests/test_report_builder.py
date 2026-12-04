import json
from datetime import UTC, date, datetime
from unittest.mock import patch

from agent.report import ReportSpec, _build_system_prompt, _extract_json_object, _nl_datum, _parse_spec_from_response
from core.tijd import vandaag_nl


class TestNlDatum:
    def test_formats_dutch_date(self):
        assert _nl_datum(date(2026, 9, 1)) == "1 september 2026"

    def test_defaults_to_today(self):
        assert _nl_datum() == _nl_datum(vandaag_nl())

    def test_vandaag_in_nederlandse_tijd_niet_utc(self):
        """Om 23:30 UTC op 3 december is het in Nederland al 4 december (#1416)."""
        nu = datetime(2026, 12, 3, 23, 30, tzinfo=UTC)
        assert _nl_datum(nu=nu) == "4 december 2026"

    def test_vaste_klok_via_de_helper(self, monkeypatch):
        monkeypatch.setattr("core.tijd._nu", lambda: datetime(2026, 12, 3, 23, 30, tzinfo=UTC))
        assert _nl_datum() == "4 december 2026"
        # Zomertijd: 22:30 UTC op 30 juni is 00:30 op 1 juli.
        assert vandaag_nl(datetime(2026, 6, 30, 22, 30, tzinfo=UTC)) == date(2026, 7, 1)


class TestParseSpecFromResponse:
    def test_parses_full_report(self):
        response = """```json
{
  "title": "Instroom ROC van Flevoland 2018-2024",
  "onderzoeksvraag": "Hoe ontwikkelt de eerstejaars instroom zich?",
  "definities": [
    {"begrip": "Eerstejaars", "definitie": "Student die voor het eerst staat ingeschreven"}
  ],
  "beantwoordt": ["De jaarlijkse ontwikkeling van de instroom"],
  "beantwoordt_niet": ["Arbeidsmarktuitstroom van gediplomeerden"],
  "visualisaties": [
    {"titel": "Instroom per jaar", "toelichting": "De instroom stijgt gestaag."}
  ],
  "conclusie": "De instroom is met 18% gestegen.",
  "bronnen": ["DUO — Instroom in het mbo"]
}
```"""
        spec = _parse_spec_from_response(
            response,
            figures_json=['{"data":[],"layout":{}}'],
            context={
                "topic": "Hoe ontwikkelt de eerstejaars instroom zich?",
                "instelling": "ROC van Flevoland",
            },
            author="jansen",
        )

        # De titel is de vraag met de instelling, niet de titel van het model (#416).
        assert spec.title == "Hoe ontwikkelt de eerstejaars instroom zich – ROC van Flevoland"
        assert spec.auteur == "jansen"
        assert spec.datum == _nl_datum()
        # Definities komen uit de bron, niet uit het model (#422); hier geen datasets.
        assert spec.definities == []
        assert spec.beantwoordt == ["De jaarlijkse ontwikkeling van de instroom"]
        assert spec.beantwoordt_niet == ["Arbeidsmarktuitstroom van gediplomeerden"]
        assert spec.conclusie == "De instroom is met 18% gestegen."
        assert "18%" in spec.conclusie
        # Bronnen komen uit het recept, niet uit het model (#196); hier geen datasets.
        assert spec.bronnen == []

        assert len(spec.visualisaties) == 1
        vis = spec.visualisaties[0]
        assert vis["titel"] == "Instroom per jaar"
        assert "stijgt gestaag" in vis["toelichting"]
        assert vis["figure_json"] == '{"data":[],"layout":{}}'

    def test_visualisaties_pair_with_figures_in_order(self):
        spec = _parse_spec_from_response(
            '{"title": "T", "onderzoeksvraag": "Vraag", "visualisaties": [{"titel": "Eerste"}, {"titel": "Tweede"}]}',
            figures_json=["fig1", "fig2"],
            context={"topic": "Vraag"},
        )

        assert [v["titel"] for v in spec.visualisaties] == ["Eerste", "Tweede"]
        assert spec.visualisaties[0]["figure_json"] == "fig1"
        assert spec.visualisaties[1]["figure_json"] == "fig2"

    def test_falls_back_when_response_has_no_json(self):
        spec = _parse_spec_from_response(
            "Geen bruikbare output",
            figures_json=[],
            context={"topic": "Mijn onderzoeksvraag"},
            author="jan",
        )

        assert spec.title == "Mijn onderzoeksvraag"
        assert spec.onderzoeksvraag == "Mijn onderzoeksvraag"
        assert spec.auteur == "jan"
        assert spec.visualisaties == []
        assert spec.bronnen == []

    def test_sources_come_from_the_recipe_with_the_catalog_title(self):
        # Live-audit 8: het model schreef "Inschrijvingen in het hoger onderwijs; instellingen,
        # opleidingen (85423NED)". Het ID klopte, de titel was verzonnen (#196).
        titels = {"p01hoinges": "Ingeschrevenen hoger onderwijs", "85423NED": "Hoger onderwijs; ingeschrevenen"}
        with (
            patch("agent.datasetcontext.bron_titel", side_effect=lambda d, **_: titels.get(d, d)),
            patch("agent.datasetcontext.resource_titel", return_value="Ingeschrevenen hbo"),
        ):
            spec = _parse_spec_from_response(
                '{"title": "T", "onderzoeksvraag": "V", "bronnen": ["CBS — Inschrijvingen; instellingen (85423NED)"]}',
                figures_json=[],
                context={"topic": "V", "datasets": [{"data_key": "duo:p01hoinges:0"}, {"data_key": "cbs:85423NED"}]},
            )

        assert spec.bronnen == [
            "DUO — Ingeschrevenen hoger onderwijs (p01hoinges), Ingeschrevenen hbo",
            "CBS — Hoger onderwijs; ingeschrevenen (85423NED)",
        ]

    def test_source_without_catalog_title_keeps_its_id(self):
        with (
            patch("agent.datasetcontext.bron_titel", side_effect=lambda d, **_: d),
            patch("agent.datasetcontext.resource_titel", return_value=None),
        ):
            spec = _parse_spec_from_response(
                '{"title": "T"}',
                figures_json=[],
                context={"topic": "V", "datasets": [{"data_key": "cbs:99999NED"}]},
            )

        assert spec.bronnen == ["CBS — 99999NED"]

    def test_model_text_addresses_the_reader_with_je(self):
        """Besluit #326, #536: je/jij. De vraag en de titel citeren de gebruiker, definities en bronnen de bron."""
        antwoord = json.dumps(
            {
                "onderzoeksvraag": "Hoeveel studenten heeft uw instelling?",
                "beantwoordt": ["Uw instelling per jaar", 42, {"tekst": "u"}],
                "beantwoordt_niet": ["Wat u niet in de data vindt"],
                "visualisaties": [{"titel": "Uw instroom", "toelichting": "U ziet dat de instroom daalt."}],
                "conclusie": "Het getal dat u noemt, 3.303, klopt. Jullie instelling groeit.",
            }
        )
        definitie = {"begrip": "Telling", "definitie": "Telt u mee als u ingeschreven staat?"}
        with (
            patch("agent.report.definities_uit_bron", return_value=[definitie]),
            patch("agent.report.sources_from_recipe", return_value=["DUO — Wat u moet weten (p01hoinges)"]),
        ):
            spec = _parse_spec_from_response(
                antwoord, figures_json=["fig"], context={"topic": "Hoeveel studenten heeft uw instelling?"}
            )

        assert spec.conclusie == "Het getal dat je noemt, 3.303, klopt. Je instelling groeit."
        assert spec.beantwoordt == ["Je instelling per jaar", 42, {"tekst": "u"}]
        assert spec.beantwoordt_niet == ["Wat je niet in de data vindt"]
        assert spec.visualisaties[0]["titel"] == "Je instroom"
        assert spec.visualisaties[0]["toelichting"] == "Je ziet dat de instroom daalt."
        assert spec.onderzoeksvraag == "Hoeveel studenten heeft uw instelling?"
        assert spec.title == "Hoeveel studenten heeft uw instelling"
        assert spec.definities == [definitie]
        assert spec.bronnen == ["DUO — Wat u moet weten (p01hoinges)"]

    def test_a_list_field_that_is_not_a_list_is_left_alone(self):
        spec = _parse_spec_from_response(
            json.dumps({"beantwoordt": "Uw instelling", "conclusie": "c"}), figures_json=[], context={"topic": "V"}
        )
        assert spec.beantwoordt == "Uw instelling"


class TestReportSpec:
    def test_serialization(self):
        spec = ReportSpec(
            title="Test",
            onderzoeksvraag="Vraag",
            visualisaties=[{"titel": "V1", "toelichting": "x", "figure_json": "{}"}],
            auteur="jan",
            datum="1 september 2026",
        )
        data = spec.to_dict()
        assert data["title"] == "Test"
        assert len(data["visualisaties"]) == 1
        assert data["auteur"] == "jan"
        assert data["datum"] == "1 september 2026"


class TestSystemPromptHerkomst:
    def test_names_the_selection_the_conversation_made(self):
        # #174 regressie: GPT vond in de chat de HU/VT-reeks, het rapport meldde daarna
        # "geen rijen voor 25DW" omdat het de selectie opnieuw moest raden.
        load = {"name": "get_duo_data", "arguments": {"dataset_id": "p01hoinges", "resource": 3}}
        query = {
            "name": "query_data",
            "arguments": {
                "data_key": "duo:p01hoinges:3",
                "filters": {"INSTELLINGSCODE_ACTUEEL": "25DW", "OPLEIDINGSVORM": "VT"},
                "group_by": ["STUDIEJAAR"],
                "aggregate": {"AANTAL": "sum"},
            },
        }
        context = {
            "datasets": [
                {
                    "data_key": "duo:p01hoinges:3:74a5c5e2",
                    "row_count": 5,
                    "columns": [{"naam": "STUDIEJAAR", "type": "int64", "voorbeelden": ["2021"]}],
                    "herkomst": [load, query],
                }
            ]
        }

        prompt = _build_system_prompt(context)

        assert '"INSTELLINGSCODE_ACTUEEL": "25DW"' in prompt
        assert '"OPLEIDINGSVORM": "VT"' in prompt
        assert "get_duo_data" in prompt

    def test_dataset_without_herkomst_is_marked_as_such(self):
        context = {"datasets": [{"data_key": "cbs:85423NED", "row_count": 1, "columns": [], "herkomst": []}]}
        assert "Herkomst: onbekend" in _build_system_prompt(context)


class TestExtractJsonObject:
    def test_fenced_json(self):
        text = '```json\n{"title": "Test", "kpis": [{"label": "X"}]}\n```'
        result = _extract_json_object(text)
        assert result["title"] == "Test"
        assert len(result["kpis"]) == 1

    def test_raw_json(self):
        result = _extract_json_object('{"title": "Raw"}')
        assert result["title"] == "Raw"

    def test_no_json(self):
        assert _extract_json_object("geen json") == {}

    def test_raw_newline_in_a_string_value_is_read(self):
        # #166: "Invalid control character" — the content is intact, only the escape is missing.
        result = _extract_json_object('{"title": "T", "conclusie": "regel een\nregel twee"}')
        assert result["conclusie"] == "regel een\nregel twee"
        fenced = _extract_json_object('```json\n{"title": "T", "conclusie": "a\tb"}\n```')
        assert fenced["conclusie"] == "a\tb"
