"""De rapporttitel komt uit code: de vraag van de gebruiker, niet een titel van het model (#416, CH-09).

Vijf keer hetzelfde rapport gaf vijf titels. De vraag staat vast, dus de titel ook.
"""

import json

import pytest

from agent.report import ReportSpec, _parse_spec_from_response
from agent.report_checks import report_problems
from agent.report_titel import is_landelijk, rapporttitel


@pytest.mark.parametrize(
    ("vraag", "titel"),
    [
        ("hoeveel eerstejaars had de HU in 2024/25?", "Hoeveel eerstejaars had de HU in 2024/25"),
        ("  instroom   per\njaar ?! ", "Instroom per jaar"),
        ("Welke opleidingen groeien:", "Welke opleidingen groeien"),
        ("Instroom mbo.", "Instroom mbo"),
    ],
)
def test_de_vraag_zonder_slotteken_met_hoofdletter(vraag, titel):
    assert rapporttitel(vraag, None) == titel


def test_lege_vraag_geeft_rapport():
    assert rapporttitel("", None) == "Rapport"
    assert rapporttitel("  ?\n", "Hogeschool Utrecht") == "Rapport"


def test_lange_vraag_breekt_op_een_woordgrens_af():
    vraag = (
        "Hoe ontwikkelde de instroom van eerstejaars in het hbo zich per sector en per provincie in de afgelopen jaren?"
    )
    titel = rapporttitel(vraag, None)

    assert len(titel) <= 80 and titel.endswith("…")
    assert vraag.startswith(titel.removesuffix("…"))
    assert vraag[len(titel) - 1] == " "  # niet midden in een woord


def test_een_woord_langer_dan_de_grens_wordt_afgekapt():
    titel = rapporttitel("x" * 100, None)
    assert len(titel) == 80 and titel.endswith("…")


_L05 = (
    "Ontwikkeling van het aantal eerstejaars hbo-studenten{} in de afgelopen vijf schooljaren per sector en provincie"
)
_FUNCTIEWOORDEN = set(
    {"de", "het", "een"}  # lidwoorden
    | {"in", "van", "voor", "op", "met", "bij", "naar", "over", "per", "aan"}  # voorzetsels
    | {"om", "te", "tot", "uit", "door", "na", "onder", "tussen"}
    | {"en", "of", "als", "dan", "die", "dat"}  # voegwoorden en aanwijzende woorden
)


@pytest.mark.parametrize("komma", ["", ","])
def test_een_ingekorte_titel_eindigt_niet_op_een_los_functiewoord(komma):
    """De grens viel na "in de": de titel eindigt op het laatste inhoudswoord, zonder komma ervoor (#1023, L-05)."""
    titel = rapporttitel(_L05.format(komma), None, (2020, 2024))

    assert titel == "Ontwikkeling van het aantal eerstejaars hbo-studenten… (2020/21–2024/25)"
    assert len(titel) <= 80


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoe ontwikkelde de instroom van eerstejaars in het hbo zich per sector en per provincie in de afgelopen jaren?",
        _L05.format(""),
        "Instroom en uitval van eerstejaars in het hoger beroepsonderwijs, per en van het afgelopen schooljaar",
        "Instroom en uitval van eerstejaars in het wetenschappelijk onderwijs: tussen de afgelopen jaren",
    ],
)
def test_het_woord_voor_het_beletselteken_is_geen_functiewoord(vraag):
    titel = rapporttitel(vraag, None)

    assert len(titel) <= 80 and titel.endswith("…")
    assert titel.removesuffix("…").split()[-1].casefold() not in _FUNCTIEWOORDEN


def test_een_titel_van_alleen_functiewoorden_houdt_het_eerste_woord():
    assert rapporttitel("In de van het " + "x" * 100, None) == "In…"


def test_een_ingekorte_titel_die_op_een_inhoudswoord_eindigt_blijft_gelijk():
    vraag = "Aantal eerstejaars hbo-studenten per sector en provincie over de afgelopen vijf schooljaren, uitgesplitst"
    assert rapporttitel(vraag, None) == (
        "Aantal eerstejaars hbo-studenten per sector en provincie over de afgelopen vijf…"
    )


def test_instelling_komt_erbij_als_de_vraag_haar_niet_noemt():
    assert rapporttitel("Hoeveel eerstejaars?", "Hogeschool Utrecht") == "Hoeveel eerstejaars – Hogeschool Utrecht"
    assert rapporttitel("Eerstejaars van de hogeschool utrecht", "Hogeschool Utrecht") == (
        "Eerstejaars van de hogeschool utrecht"
    )
    assert rapporttitel("Hoeveel eerstejaars?", "  ") == "Hoeveel eerstejaars"


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoe ontwikkelt het landelijke aantal mbo-instromers zich tussen 2021 en 2025?",
        "Hoeveel eerstejaars had Nederland in 2024?",
        "Instroom bij alle instellingen per sector",
        "Instroom bij alle mbo-instellingen per sector",
        "Landelijk aantal gediplomeerden",
    ],
)
def test_een_landelijke_vraag_krijgt_de_instelling_niet_erachter(vraag):
    """Een landelijk rapport gaat niet over de ingestelde instelling: de titel noemt haar niet (#1380)."""
    titel = rapporttitel(vraag, "Albeda", (2021, 2025))

    assert "Albeda" not in titel


# De onderzoeksvraag van persona p6 (persona-audit 2026-12-09): over de eigen instelling, met landelijk als vergelijking.
_VRAAG_P6 = (
    "Hoe ontwikkelden de eerstejaars ho (wo-bachelor) en het totaal aantal ingeschrevenen van de Radboud Universiteit "
    "zich over de vijf beschikbare studiejaren (2021/22 t/m 2025/26), wat is ons aandeel landelijk en in Gelderland, "
    "en welke signalen zijn er, waaronder de internationale instroom?"
)


def test_landelijk_als_vergelijking_houdt_de_instelling_in_de_titel():
    """ "ons aandeel landelijk" gaat over de eigen instelling: de titel noemt haar (#1520)."""
    assert rapporttitel(_VRAAG_P6, "Radboud Universiteit Nijmegen", (2021, 2025)).endswith(
        "– Radboud Universiteit Nijmegen"
    )


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat is ons aandeel landelijk?",
        "Hoe staat onze uitval tegenover landelijk?",
        "Hoe is onze instroom vergeleken met landelijk?",
        "Hoe verhoudt onze uitval zich tot landelijk?",
        "Hoe ontwikkelt onze instroom zich ten opzichte van landelijk?",
        "Hoe groot is ons aandeel in het landelijke totaal?",
    ],
)
def test_landelijk_als_vergelijking_maakt_een_vraag_niet_landelijk(vraag):
    assert not is_landelijk(vraag)
    assert rapporttitel(vraag, "Albeda").endswith(" – Albeda")


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel mbo-studenten zijn er landelijk?",
        "Landelijk aantal gediplomeerden",
        "Hoe is de verdeling landelijk, en wat is het aandeel per sector?",
    ],
)
def test_een_landelijke_vraag_blijft_landelijk(vraag):
    assert is_landelijk(vraag)


def test_een_nederlandse_vraag_zonder_landelijk_woord_houdt_de_instelling():
    assert rapporttitel("Hoeveel Nederlandse studenten?", "Albeda").endswith(" – Albeda")


def test_landelijk_laat_de_instelling_weg():
    assert rapporttitel("Hoeveel eerstejaars?", "Albeda", landelijk=True) == "Hoeveel eerstejaars"


def _spec_titel(beantwoordt_niet: list) -> str:
    context = {"topic": "Hoeveel eerstejaars?", "instelling": "Hogeschool Utrecht"}
    response = json.dumps({"conclusie": "c", "beantwoordt_niet": beantwoordt_niet})
    return _parse_spec_from_response(response, [], context, met_voorbehoud=False).title


def test_een_scope_zonder_de_instelling_geeft_een_titel_zonder_instelling():
    """Sluit het rapport de instelling uit, dan is het geen rapport over haar (#1380)."""
    assert _spec_titel(["Het aandeel van hogeschool utrecht: dit rapport is landelijk."]) == "Hoeveel eerstejaars"


def test_een_scope_die_de_instelling_niet_noemt_houdt_de_instelling():
    assert _spec_titel(["Uitsplitsing naar provincie", 3]) == "Hoeveel eerstejaars – Hogeschool Utrecht"


def test_vijf_modeltitels_geven_een_titel():
    context = {"topic": "hoeveel eerstejaars had de HU in 2024/25?", "instelling": "Hogeschool Utrecht"}
    titels = {
        _parse_spec_from_response(json.dumps({"title": t, "conclusie": "c"}), [], context).title
        for t in ["Instroom HU", "Eerstejaars HU 2024/25", "Rapport", "Instroom Hogeschool Utrecht", ""]
    }

    assert titels == {"Hoeveel eerstejaars had de HU in 2024/25 – Hogeschool Utrecht"}


def test_getallen_in_de_titel_zijn_geen_bewering():
    """De titel is de vraag van de gebruiker, net als de onderzoeksvraag: geen getal om te toetsen."""
    spec = ReportSpec(
        title="Groeide de instroom de laatste 5 jaar boven de 50.000",
        onderzoeksvraag="Groeide de instroom de laatste 5 jaar boven de 50.000?",
        beantwoordt=["Instroom per jaar"],
        conclusie="De instroom steeg van 41.200 naar 43.900.",
    )
    sources = [json.dumps({"rijen": [{"JAAR": 2020, "AANTAL": 41200}, {"JAAR": 2024, "AANTAL": 43900}]})]

    assert not [p for p in report_problems(spec, [], sources) if "niet in de opgehaalde data" in p]
