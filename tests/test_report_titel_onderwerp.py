"""Een ingekorte rapporttitel houdt haar onderwerp (#1633).

Weekend-audit 2026-12-11: de onderzoeksvraag begon met de telwijze ("het aantal eerstejaarsingeschrevenen (personen,
hoofdinschrijvingen, peildatum 1 oktober) van de bachelor Verpleegkunde ..."). De tussenzin met "1 oktober" bleef
staan omdat ze een getal bevat, en de grens van 80 tekens kapte "Verpleegkunde" weg. Het rapport was op zijn
onderwerp niet te vinden.
"""

import pytest

from agent.report_titel import rapporttitel

_HVA = "Hogeschool van Amsterdam"
_INSTELLING = f" – {_HVA}"
_VRAAG_P2 = (
    "Hoe verhoudt het aantal eerstejaarsingeschrevenen (personen, hoofdinschrijvingen, peildatum 1 oktober) van de "
    "bachelor Verpleegkunde aan de Hogeschool van Amsterdam zich in de studiejaren 2021/22 tot en met 2025/26 tot het "
    "landelijke beeld voor de bachelor Verpleegkunde?"
)


def _zonder_instelling(titel: str) -> str:
    return titel.removesuffix(_INSTELLING)


def test_de_vraag_uit_de_audit_houdt_verpleegkunde_in_de_titel():
    titel = rapporttitel(_VRAAG_P2, _HVA, (2021, 2025))

    assert "Verpleegkunde" in titel
    assert len(_zonder_instelling(titel)) <= 80
    assert "2021/22" in titel  # de periode blijft (#1003)


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoe ontwikkelde het aantal eerstejaars (personen, 1 oktober) van de bachelor Verpleegkunde aan de Hogeschool "
        "van Amsterdam zich in de afgelopen vijf studiejaren?",
        "Hoe verhoudt het aantal eerstejaarsingeschrevenen (personen, hoofdinschrijvingen, peildatum 1 oktober) van de "
        "bachelor Verpleegkunde zich tot het landelijke beeld?",
        "Het aantal eerstejaarsingeschrevenen (personen, hoofdinschrijvingen, peildatum 1 oktober) van de bachelor "
        "Verpleegkunde aan de Hogeschool van Amsterdam per studiejaar",
    ],
)
def test_een_telwijze_tussenzin_met_een_datum_valt_weg_als_de_titel_te_lang_is(vraag):
    titel = rapporttitel(vraag, _HVA, (2021, 2025))

    assert "Verpleegkunde" in titel and "1 oktober" not in titel
    assert len(_zonder_instelling(titel)) <= 80


def test_een_korte_titel_houdt_haar_telwijze():
    """Past de titel, dan blijft alles staan: de tussenzin valt alleen weg als de titel te lang is."""
    assert rapporttitel("Eerstejaars (personen, 1 oktober) Verpleegkunde", None, (2025, 2025)) == (
        "Eerstejaars (personen, 1 oktober) Verpleegkunde (2025/26)"
    )


def test_een_tussenzin_met_een_jaar_blijft_staan():
    """Een jaar in de tussenzin is de periode van de vraag: die valt niet weg (#1003)."""
    vraag = (
        "Hoeveel eerstejaars (studiejaar 2024/25) had de bachelor Verpleegkunde aan de Hogeschool van Amsterdam "
        "per vooropleiding?"
    )
    assert "2024/25" in rapporttitel(vraag, _HVA, (2021, 2025))


def test_hoe_verhoudt_zich_tot_wordt_tegenover_als_de_titel_te_lang_is():
    vraag = "Hoe verhoudt het aantal eerstejaars Verpleegkunde aan de HvA zich tot het landelijke beeld?"

    assert rapporttitel(vraag, None, (2021, 2025)) == (
        "Eerstejaars Verpleegkunde aan de HvA tegenover het landelijke… (2021/22–2025/26)"
    )


def test_een_andere_opening_blijft_staan():
    """Alleen "Hoe ... het aantal" valt weg: bij "Hoe ontwikkelde de instroom" overleeft het onderwerp (#1003)."""
    vraag = "Hoe ontwikkelde de instroom van eerstejaars in het hbo zich per sector en per provincie in de regio?"

    assert rapporttitel(vraag, None, (2025, 2025)).startswith("Hoe ontwikkelde de instroom")


def test_een_vraag_die_past_houdt_haar_vraagwoorden():
    assert rapporttitel("Hoe verhoudt het aantal eerstejaars zich tot landelijk?", None, (2025, 2025)) == (
        "Hoe verhoudt het aantal eerstejaars zich tot landelijk (2025/26)"
    )
