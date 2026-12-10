"""Elk groot getal in modeltekst moet uit toolresultaten komen, welk model ook (#48, #175)."""

import json

import pytest

from agent.controles import maak_getalcontrole
from agent.grounding import (
    afgeleide_verschillen,
    bewijs_getallen,
    unsourced_numbers,
    unsourced_percentages,
    unverified,
)

_CBS_RESULT = json.dumps(
    {
        "rijen": [
            {"Perioden": "2024SJ00", "TotaalIngeschrevenen_1": 378490},
            {"Perioden": "2025SJ00", "TotaalIngeschrevenen_1": 367960.0},
        ]
    }
)


def test_getallen_uit_de_data_zijn_gedekt_ook_met_duizendtalpunt():
    tekst = "In 2024/'25 stonden 378.490 studenten ingeschreven, in 2025/'26 367960."
    assert unsourced_numbers(tekst, [_CBS_RESULT]) == set()


def test_verzonnen_getal_wordt_gevonden():
    # Live-audit 6: het Opus-rapport gaf 336.800 / 331.200 waar de data 378.490 / 367.960 had.
    tekst = "Het aantal daalde van 336.800 naar 331.200."
    assert unsourced_numbers(tekst, [_CBS_RESULT]) == {"336800", "331200"}


def test_tabelnummers_en_codes_zijn_geen_getallen():
    # #48: 85423NED in een bronvermelding liet het dashboard omvallen.
    tekst = "Bron: CBS 85423NED, periode 2024SJ00, code T001228."
    assert unsourced_numbers(tekst, []) == set()


def test_jaartallen_en_kleine_getallen_worden_niet_gecontroleerd():
    tekst = "Tussen 2021 en 2025 veranderden 3 van de 12 opleidingen."
    assert unsourced_numbers(tekst, []) == set()


def test_decimale_komma_is_geen_duizendtal():
    # 12,5 is geen 125 en valt onder de drempel; 1.234,5 is 1234.
    assert unsourced_numbers("Een daling van 12,5%.", []) == set()
    assert unsourced_numbers("Gemiddeld 1.234,5 per jaar.", []) == {"1234"}


def test_spatie_als_duizendtalscheiding_is_een_getal():
    # Audit 10 (#236): gpt-oss schrijft 4 287; zonder normalisatie werden dat 4 en 287,
    # allebei onder de drempel, en ging een verzonnen getal ongecontroleerd door.
    for tekst in (
        "Er waren 4 287 eerstejaars.",
        "Er waren 4\u00a0287 eerstejaars.",
        "Er waren 4\u202f287 eerstejaars.",
    ):
        assert unsourced_numbers(tekst, []) == {"4287"}
    assert unsourced_numbers("Landelijk 9\u202f876\u202f543 studenten.", []) == {"9876543"}


def test_spatienotatie_uit_de_data_is_gedekt():
    assert unsourced_numbers("In 2024/'25 stonden 378 490 studenten ingeschreven.", [_CBS_RESULT]) == set()


def test_losse_getallen_met_spatie_worden_niet_samengevoegd():
    # Alleen groepen van precies drie cijfers horen bij hetzelfde getal.
    assert unsourced_numbers("In 2024 12 opleidingen, in 2025 3 1234 keer.", []) == {"1234"}


# ── Chatantwoorden (#185): ook percentages, in de vorm waarin ze in de tekst staan ──

_DUO_RESULT = json.dumps({"rijen": [{"STUDIEJAAR": 2025, "personen": 26370, "inschrijvingen": 28889}]})


def test_unverified_noemt_ongedekte_getallen_zoals_ze_in_de_tekst_staan():
    # Live-audit 7a: GPT-OSS telde 6.340 op waar de toolrijen 5.943 gaven.
    tekst = "In totaal 6.340 eerstejaars, waarvan 26.370 personen."
    assert unverified(tekst, [_DUO_RESULT]) == ["6.340"]


def test_percentage_moet_uit_een_tool_komen():
    # Sonnet: 2.519 / 26.370 = "9,5%"; het toolgetal 9.55 geeft afgerond 9,6.
    assert unverified("Het verschil is 9,5%.", [json.dumps({"value": 9.55})]) == ["9,5%"]
    assert unverified("Het verschil is 9,6%.", [json.dumps({"value": 9.55})]) == []


def test_percentage_mag_als_fractie_in_de_tooluitvoer_staan():
    assert unverified("Een aandeel van 9,6%.", [json.dumps({"aandeel": 0.0955})]) == []


def test_percentage_zonder_toolgetal_wordt_gevonden():
    assert unverified("Een daling van 7 procent.", [_DUO_RESULT]) == ["7 procent"]


def test_nul_en_honderd_procent_zijn_geen_berekening():
    assert unverified("Van 0% naar 100% dekking.", []) == []


def test_unsourced_percentages_volgt_de_percentageregel_van_de_chat():
    """Het rapport toetst percentages met dezelfde regel als de chat, niet met een kopie (#872)."""
    data = [json.dumps({"value": 9.55, "aandeel": 0.124})]
    tekst = "Een stijging van 9,6%, een aandeel van 12,4 % en +8 % groei; 8 % blijft 8 %."

    assert unsourced_percentages(tekst, data) == ["8 %"]
    assert unsourced_percentages(tekst, data) == [p for p in unverified(tekst, data) if "%" in p]


def test_unsourced_percentages_negeert_grote_getallen():
    # Grote getallen zijn de zaak van unsourced_numbers; deze functie gaat alleen over percentages.
    assert unsourced_percentages("Het waren er 336.800.", []) == []


def test_afgerond_getal_telt_als_ongedekt():
    # Sonnet: "circa 10.000 lager" waar het verschil 42.200 was.
    assert unverified("Dat is circa 10.000 minder.", [_DUO_RESULT]) == ["10.000"]


def test_getal_uit_een_eerder_bericht_telt_in_nederlandse_notatie():
    assert unverified("Nog steeds 28.355.", [], ["In 2021/22 waren het 28.355 personen."]) == []
    assert unverified("Een daling van 7,0%.", [], ["De daling was 7,0%."]) == []


def test_toolresultaat_zonder_bron_is_geen_bewijs():
    # #201: run_analysis zonder gelezen key geeft {"bron": null, ...}.
    bronloos = json.dumps({"bron": None, "resultaat": 987654})
    assert unverified("Het totaal is 987654.", [bronloos]) == ["987654"]
    assert unverified("Het totaal is 987654.", [json.dumps({"bron": "duo", "resultaat": 987654})]) == []


def test_getal_dat_alleen_de_gebruiker_noemde_is_niet_gedekt():
    # #211: run.py geeft alleen assistentberichten als bron mee.
    assert unverified("Het totaal is 987654.", [], []) == ["987654"]


def test_verschil_van_twee_genoemde_getallen_uit_de_data_is_afgeleid():
    """CH-01 N23: 478.660 - 475.460 = 3.200 stond niet in de data en werd hard ingetrokken."""
    tekst = "Van 378.490 naar 367.960: 10.530 minder."
    assert afgeleide_verschillen(tekst, [_CBS_RESULT]) == {"10.530"}


def test_verschil_met_een_verzonnen_getal_is_niet_afgeleid():
    # 378.490 - 336.800 = 41.690, maar 336.800 staat niet in de data.
    tekst = "Van 378.490 naar 336.800: 41.690 minder."
    assert afgeleide_verschillen(tekst, [_CBS_RESULT]) == set()


def test_verschil_van_getallen_die_de_tekst_niet_noemt_is_niet_afgeleid():
    # 10.530 is het verschil van twee cellen, maar het antwoord noemt die cellen niet: niet na te rekenen.
    assert afgeleide_verschillen("Het aantal daalde met 10.530.", [_CBS_RESULT]) == set()


def test_schooljaarsuffix_plakt_niet_aan_het_volgende_getal():
    """#1068: "in 2025/'26 475.550" is 475.550, niet "26 475.550" (spatie als duizendtalscheiding, #236)."""
    for tekst, verwacht in (
        ("was in 2025/'26 475.550", "475550"),
        ("was in 2025/’26 475.550", "475550"),
        ("in 2024/25 475.460", "475460"),
        ("in 2024/'25 1.234", "1234"),
        ("in 2024/25 475 460", "475460"),
        ("in 2023/2024 478.660", "478660"),
    ):
        assert unsourced_numbers(tekst, []) == {verwacht}, tekst


def test_antwoord_met_schooljaar_en_getal_uit_de_data_haalt_de_controle():
    data = json.dumps({"rijen": [{"jaar": "2025/26", "aantal": 475550}, {"jaar": "2024/25", "aantal": 475460}]})
    tekst = "Het aantal was in 2025/'26 475.550 (voorlopig). In 2024/25 475.460."
    assert unsourced_numbers(tekst, [data]) == set()


def test_getal_na_een_schuine_streep_zonder_schooljaar_blijft_gecontroleerd():
    assert unsourced_numbers("De verhouding was 3.000/4.000.", []) == {"3000", "4000"}


def test_getalcontrole_van_het_antwoord_vindt_niets_bij_schooljaar_met_getal():
    data = json.dumps({"rijen": [{"jaar": "2025/26", "aantal": 475550}, {"jaar": "2024/25", "aantal": 475460}]})
    tekst = "Het aantal mbo-studenten was in 2025/'26 475.550 (voorlopig). In 2024/25 475.460 en in 2023/2024 478.660."
    assert [str(p) for p in maak_getalcontrole([], [])(tekst, [data])] == ["478.660 staat niet in de opgehaalde data."]


# ── Een heel getal dat de afronding is van een decimaal in de data (#1476) ──


def test_een_afgerond_gemiddelde_is_gedekt():
    """p6, gesprek 2f1e49f8: de data gaf 26.341,5, het antwoord 26.342, en dat werd ingetrokken."""
    assert unverified("gemiddeld 26.342", ['{"x": 26341.5}']) == []
    assert unverified("gemiddeld 26.343", ['{"x": 26341.5}']) == ["26.343"]


def test_afronden_gaat_half_naar_boven_zoals_bij_percentages():
    assert unverified("gemiddeld 1.235", ['{"x": 1234.5}']) == []
    assert unverified("gemiddeld 1.234", ['{"x": 1234.49}']) == []  # de gehele cijfers stonden er al
    assert unverified("gemiddeld 1.235", ['{"x": 1234.49}']) == ["1.235"]
    assert unverified("gemiddeld 1.236", ['{"x": 1235.5}']) == []


def test_een_afgeronde_scriptconstante_is_geen_bewijs():
    resultaat = json.dumps({"gelezen": ["duo:a"], "resultaat": {"x": 26341.5}, "scriptconstanten": [26341.5]})
    assert unverified("gemiddeld 26.342", [resultaat]) == ["26.342"]


def test_een_afgerond_getal_uit_een_bronloos_resultaat_is_geen_bewijs():
    assert unverified("gemiddeld 26.342", [json.dumps({"bron": None, "resultaat": 26341.5})]) == ["26.342"]


# ── Een decimaal is één getal: het afgekapte deel en de cijfers achter de punt dekken niets (#1563) ──


def test_een_afgekapt_gemiddelde_is_niet_gedekt():
    assert unverified("gemiddeld 26.341 studenten", ['{"x": 26341.5}']) == ["26.341"]
    assert unverified("gemiddeld 26.342 studenten", ['{"x": 26341.5}']) == []


@pytest.mark.parametrize(
    ("tekst", "data"),
    [
        ("Er zijn 123.456 studenten.", '{"aandeel": 0.123456}'),
        ("Er zijn 4.567 studenten.", '{"pct": 12.4567}'),
    ],
)
def test_de_cijfers_achter_de_punt_zijn_geen_los_getal(tekst, data):
    assert unverified(tekst, [data]) == [tekst.split()[2]]


@pytest.mark.parametrize("data", ['{"n": 26341}', '{"n": 26341.0}', '{"n": 26341.00}', '{"n": [26341, 12]}'])
def test_een_heel_getal_en_een_decimaal_met_nullen_blijven_gedekt(data):
    assert unverified("Er zijn 26.341 studenten.", [data]) == []


def test_het_bewijs_van_een_decimaal_is_zijn_afronding_niet_zijn_delen():
    """bewijs_getallen (ook voor de telregel en het Uitgangspunt) volgt dezelfde regel als de getalcontrole."""
    assert bewijs_getallen('{"x": 26341.5}') == {"26342"}
    assert bewijs_getallen('{"fte": 6184.36, "pct": 12.4567}') == {"6184", "12"}
    assert bewijs_getallen('{"n": 26341, "m": 26341.0}') == {"26341"}
