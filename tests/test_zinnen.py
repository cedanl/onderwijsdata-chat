"""De zinssplitser van de antwoordcontroles (agent/zinnen.py, #1689).

Karakterisering, geschreven vóór de verhuizing: de kernzinnen (`zinnen`, zonder leesteken) gedragen zich als voorheen.
De tellingcontrole en de rekensomcontrole (`zinnen_met_leesteken`) splitsten eerst met `(?<=[.!?])\\s+|\\n+`; hun zinnen
houden hun leesteken zoals toen, maar een punt achter een afkorting is geen zinseinde meer. De rijen met "bewust
anders" waren vroeger twee zinnen; alle andere rijen zijn gelijk gebleven.
"""

import pytest

from agent import beweringtelling, kernzinnen
from agent.zinnen import _is_afkorting, zinnen, zinnen_met_leesteken
from tests.lineair import assert_lineair


def _controlezinnen(tekst: str) -> list[str]:
    """De zinnen zoals de tellingcontrole ze leest, voor platte tekst zonder tabel of opmaak."""
    return beweringtelling._zinnen(tekst.split("\n"), set())


# (tekst, zinnen zonder leesteken (kernzinnen), zinnen met leesteken (de controles))
_TABEL = [
    pytest.param(
        "Bij ca. 10 van de 12 hogescholen daalde het.",
        ["Bij ca. 10 van de 12 hogescholen daalde het"],
        # bewust anders, was ["Bij ca.", "10 van de 12 hogescholen daalde het."]
        ["Bij ca. 10 van de 12 hogescholen daalde het."],
        id="ca",
    ),
    pytest.param(
        "Dat geldt bijv. voor Utrecht.",
        ["Dat geldt bijv. voor Utrecht"],
        # bewust anders, was ["Dat geldt bijv.", "voor Utrecht."]
        ["Dat geldt bijv. voor Utrecht."],
        id="bijv",
    ),
    pytest.param(
        "Dat zijn o.a. Utrecht en Delft.",
        ["Dat zijn o.a. Utrecht en Delft"],
        # bewust anders, was ["Dat zijn o.a.", "Utrecht en Delft."]
        ["Dat zijn o.a. Utrecht en Delft."],
        id="o.a.",
    ),
    pytest.param(
        "Het bedrag is n.a.b. op dit moment.",
        ["Het bedrag is n.a.b. op dit moment"],
        # bewust anders, was ["Het bedrag is n.a.b.", "op dit moment."]
        ["Het bedrag is n.a.b. op dit moment."],
        id="n.a.b.",
    ),
    pytest.param(
        "Op 1 okt. 2025 waren er 12.",
        ["Op 1 okt. 2025 waren er 12"],
        # bewust anders, was ["Op 1 okt.", "2025 waren er 12."]
        ["Op 1 okt. 2025 waren er 12."],
        id="okt-cijfer",
    ),
    pytest.param(
        "De baten waren 12,3 mln. euro.",
        ["De baten waren 12,3 mln. euro"],
        # bewust anders, was ["De baten waren 12,3 mln.", "euro."]
        ["De baten waren 12,3 mln. euro."],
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
def test_zinnen_zonder_leesteken(tekst, zonder, met):
    assert zinnen(tekst) == zonder
    assert kernzinnen.zinnen(tekst) == zonder  # kernzinnen biedt dezelfde functie nog aan


@pytest.mark.parametrize(("tekst", "zonder", "met"), _TABEL)
def test_zinnen_met_leesteken(tekst, zonder, met):
    assert zinnen_met_leesteken(tekst) == met


@pytest.mark.parametrize(("tekst", "zonder", "met"), _TABEL)
def test_de_tellingcontrole_leest_dezelfde_zinnen(tekst, zonder, met):
    assert _controlezinnen(tekst) == met


@pytest.mark.parametrize(
    ("voor", "na", "afkorting"),
    [
        ("Bij ca", " 10", True),
        ("Zie (bijv", " hier", True),
        ("Dat zijn o.a", " deze", True),
        ("Op 1 okt", " 2025", True),
        ("Op 1 okt", "  euro", True),
        ("Op 1 okt", " Daarna", False),
        ("Op 1 okt", "", False),
        ("Dat is niveau b", " Daarna", False),
        ("Er zijn 12", " Daarna", False),
        ("", "", False),
    ],
)
def test_is_afkorting(voor, na, afkorting):
    assert _is_afkorting(voor, na) is afkorting


@pytest.mark.parametrize("zin", ["Er zijn 12 hogescholen. ", "Op 1 okt. 2025 bijv. ca. 12 mln. euro. "])
def test_veel_zinnen_op_een_regel_kosten_lineair_werk(zin):
    """Voorheen las elke punt de hele regel ervoor opnieuw: 2000 zinnen op één regel kostten 8 s, 8000 ruim 2 min."""
    assert_lineair(zinnen_met_leesteken, lambda n: zin * n, n=2_000)
    assert_lineair(zinnen, lambda n: zin * n, n=2_000)
