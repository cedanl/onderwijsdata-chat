"""Karakterisering van de zinssplitsers in de antwoordcontroles (#1689).

Twee splitsers knippen een antwoord in zinnen: die van de kernzinnen (`kernzinnen.zinnen`, slaat afkortingen over en
laat het leesteken weg) en die van de tellingcontrole en de rekensomcontrole (`(?<=[.!?])\\s+|\\n+`, knipt ook na "ca."
en houdt het leesteken). Deze tabel legt beide vast zoals ze nu zijn.
"""

import pytest

from agent import beweringtelling
from agent.kernzinnen import zinnen


def _controlezinnen(tekst: str) -> list[str]:
    """De zinnen zoals de tellingcontrole ze leest, voor platte tekst zonder tabel of opmaak."""
    return beweringtelling._zinnen(tekst.split("\n"), set())


# (tekst, zinnen zonder leesteken (kernzinnen), zinnen met leesteken (de controles))
_TABEL = [
    pytest.param(
        "Bij ca. 10 van de 12 hogescholen daalde het.",
        ["Bij ca. 10 van de 12 hogescholen daalde het"],
        ["Bij ca.", "10 van de 12 hogescholen daalde het."],
        id="ca",
    ),
    pytest.param(
        "Dat geldt bijv. voor Utrecht.",
        ["Dat geldt bijv. voor Utrecht"],
        ["Dat geldt bijv.", "voor Utrecht."],
        id="bijv",
    ),
    pytest.param(
        "Dat zijn o.a. Utrecht en Delft.",
        ["Dat zijn o.a. Utrecht en Delft"],
        ["Dat zijn o.a.", "Utrecht en Delft."],
        id="o.a.",
    ),
    pytest.param(
        "Het bedrag is n.a.b. op dit moment.",
        ["Het bedrag is n.a.b. op dit moment"],
        ["Het bedrag is n.a.b.", "op dit moment."],
        id="n.a.b.",
    ),
    pytest.param(
        "Op 1 okt. 2025 waren er 12.",
        ["Op 1 okt. 2025 waren er 12"],
        ["Op 1 okt.", "2025 waren er 12."],
        id="okt-cijfer",
    ),
    pytest.param(
        "De baten waren 12,3 mln. euro.",
        ["De baten waren 12,3 mln. euro"],
        ["De baten waren 12,3 mln.", "euro."],
        id="mln-kleine-letter",
    ),
    pytest.param(
        "De baten waren 12,3 mln. Daarna daalde het.",
        ["De baten waren 12,3 mln", "Daarna daalde het"],
        ["De baten waren 12,3 mln.", "Daarna daalde het."],
        id="mln-hoofdletter",
    ),
    pytest.param(
        "Er stonden 1.108 vacatures open.",
        ["Er stonden 1.108 vacatures open"],
        ["Er stonden 1.108 vacatures open."],
        id="duizendtal",
    ),
    pytest.param(
        "Dat is niveau b. Daarna volgt c.",
        ["Dat is niveau b", "Daarna volgt c"],
        ["Dat is niveau b.", "Daarna volgt c."],
        id="losse-letter",
    ),
    pytest.param(
        "Eerste regel\nTweede regel",
        ["Eerste regel", "Tweede regel"],
        ["Eerste regel", "Tweede regel"],
        id="regeleinde",
    ),
    pytest.param(
        "Echt! Ja? Nee.",
        ["Echt", "Ja", "Nee"],
        ["Echt!", "Ja?", "Nee."],
        id="uitroep-vraag",
    ),
    pytest.param(
        "Stap 1. 5 hogescholen daalden.",
        ["Stap 1", "5 hogescholen daalden"],
        ["Stap 1.", "5 hogescholen daalden."],
        id="cijfer-punt",
    ),
    pytest.param(
        "Een zin.   Nog een.\n\n\nDerde\r\nVierde.",
        ["Een zin", "Nog een", "Derde", "Vierde"],
        ["Een zin.", "Nog een.", "Derde", "Vierde."],
        id="wit-en-lege-regels",
    ),
    pytest.param("", [], [], id="leeg"),
    pytest.param("   \n \t \n", [], [], id="alleen-wit"),
]


@pytest.mark.parametrize(("tekst", "zonder", "met"), _TABEL)
def test_kernzinnen_splitst_zonder_leesteken(tekst, zonder, met):
    assert zinnen(tekst) == zonder


@pytest.mark.parametrize(("tekst", "zonder", "met"), _TABEL)
def test_de_controles_splitsen_met_leesteken(tekst, zonder, met):
    assert _controlezinnen(tekst) == met
