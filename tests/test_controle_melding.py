"""Wat de gebruiker van een controle ziet, is een melding, geen instructie aan het model (#215).

Live-audit 9: onder een definitieve antwoordkaart stond "Let op: p01hoinges telt
personen ..., maar de tekst spreekt van inschrijvingen. Noem de teleenheid zoals de
bron hem telt." De eerste zin is voor de gebruiker, de tweede voor het model.
Audit 10 en 11: na een correctieronde opende het antwoord zelf met "ik schreef ...",
"De correctie is terecht" of "Volledig antwoord op basis van opgehaalde data:".
"""

import re

import pandas as pd
import pytest

from agent.aanspreekcontrole import overgebleven_u_vorm
from agent.beweringen import ongedekte_oorzaak
from agent.keuze import genegeerde_keuze
from agent.labels import onbekende_datasets, ongebruikte_bronnen, verkeerde_opleidingsvormen
from agent.metatekst import metatekst, zonder_toolnamen
from agent.probleem import Probleem, meldingen
from agent.selectie import ontbrekende_instellingen, ontbrekende_schooljaren
from tests.lineair import assert_lineair
from tools import store
from tools.query import query_data
from tools.schemas import TOOL_SCHEMAS
from tools.store import KeyMeta

_INSTRUCTIE = re.compile(r"(?:^|[.;]\s+)(?:Noem|Neem|Gebruik|Lees|Selecteer|Filter|Zoek|Geef)\b")
_TOOLS = [t["function"]["name"] for t in TOOL_SCHEMAS]


def _zonder_modeltaal(melding: str) -> bool:
    return not _INSTRUCTIE.search(melding) and not any(tool in melding for tool in _TOOLS)


@pytest.fixture(autouse=True)
def _data():
    store.clear()
    df = pd.DataFrame(
        {
            "STUDIEJAAR": [2024, 2025, 2024, 2025],
            "INSTELLINGSCODE_ACTUEEL": ["25DW", "25DW", "30TX", "30TX"],
            "INSTELLINGSNAAM_ACTUEEL": [
                "Hogeschool Utrecht",
                "Hogeschool Utrecht",
                "Aeres Hogeschool",
                "Aeres Hogeschool",
            ],
            "AANTAL": [7418, 7408, 880, 900],
        }
    )
    store.put(
        "duo:p01hoinges:3",
        df,
        KeyMeta(
            bron="duo",
            dataset="p01hoinges",
            resource=3,
            periodekolom="STUDIEJAAR",
            schooljaren=(2024, 2025),
            instellingskolom="INSTELLINGSCODE_ACTUEEL",
            instellingen=("25DW", "30TX"),
            teldefinitie="Ingeschrevenen: de hoofdinschrijvingen als personen.",
        ),
    )
    yield
    store.clear()


def test_een_probleem_is_als_tekst_de_volledige_correctie_en_heeft_een_losse_melding():
    p = Probleem("p01hoinges telt personen.", "Noem de teleenheid.")
    assert p == "p01hoinges telt personen. Noem de teleenheid."
    assert p.melding == "p01hoinges telt personen."


def test_meldingen_neemt_een_kale_tekst_over_en_dubbelt_niet():
    assert meldingen([Probleem("A.", "Doe B."), "C.", Probleem("A.", "Doe D.")]) == ["A.", "C."]


def test_een_melding_die_een_u_vorm_citeert_spreekt_je_aan_met_je():
    """De reden bij een intrekking, de waarschuwing onder het antwoord en de rapporttoast citeren soms
    modeltekst; ook daar staat de je-vorm (#536). Het model krijgt de tekst zoals hij was."""
    citaat = Probleem(
        "3.303 hoort bij Avans 2023, niet bij Avans 2024 ('Het getal dat u noemt, 3.303, geldt voor 2024').",
        "Neem het getal uit de rij van Avans 2024.",
    )
    assert meldingen([citaat, "Wilt u de trend? Verlangt u een uitsplitsing?"]) == [
        "3.303 hoort bij Avans 2023, niet bij Avans 2024 ('Het getal dat je noemt, 3.303, geldt voor 2024').",
        "Wil je de trend? Verlangt u een uitsplitsing?",
    ]
    assert "dat u noemt" in citaat


def _beurt_problemen() -> list[str]:
    sel_2024 = query_data("duo:p01hoinges:3", filters={"STUDIEJAAR": 2024, "INSTELLINGSCODE_ACTUEEL": "30TX"})
    beurt = [sel_2024]
    return [
        *ontbrekende_schooljaren("Hoeveel studenten in 2025/26?", beurt),
        *ontbrekende_instellingen("Hoeveel studenten had Hogeschool Utrecht?", beurt),
        *verkeerde_opleidingsvormen("Reikwijdte: Deeltijd (DU).", beurt),
        *onbekende_datasets("Bron: p01hoenges."),
        *ongebruikte_bronnen("**Bronnen**\n- p03hoinschr", beurt),
        *genegeerde_keuze(["2023"], "In 2018 waren het er 900."),
        *ongedekte_oorzaak("Het verschil komt doordat studenten verhuizen.", beurt),
        *metatekst("Ik schreef eerder 3.400; compute_kpi bevestigt 900."),
        *overgebleven_u_vorm("Zoals u ziet, waren het er 900."),
    ]


def test_elke_controle_heeft_een_melding_zonder_modelinstructie():
    problemen = _beurt_problemen()
    assert len(problemen) >= 8
    for p in problemen:
        assert isinstance(p, Probleem), p
        assert _zonder_modeltaal(p.melding), p.melding


def test_de_volledige_tekst_houdt_de_instructie_voor_de_herkansing():
    [onbekend] = onbekende_datasets("Bron: p01hoenges.")
    assert "Noem de dataset-ID" in onbekend
    assert "Noem" not in onbekend.melding


@pytest.mark.parametrize(
    "tekst",
    [
        "Ik schreef eerder 'ruim 3.400', maar het zijn er 3.380.",
        "De correctie is terecht: het zijn er 900.",
        "Volledig antwoord op basis van opgehaalde data: 900 studenten.",
        "Het verschil is bevestigd door compute_kpi.",
        "Met query_data heb ik gefilterd op 2025.",
        "[System: Empty message content sanitised to satisfy protocol]\n\nHU had 7.408 deeltijdstudenten.",
    ],
)
def test_metatekst_over_de_controle_of_de_tools_wordt_gemeld(tekst):
    assert metatekst(tekst)


@pytest.mark.parametrize(
    "tekst",
    [
        "**Volledig antwoord:** 900 studenten.",
        "Hogeschool Utrecht had 900 studenten.\n\n- Volledig antwoord op basis van opgehaalde data.",
    ],
)
def test_volledig_antwoord_aan_het_begin_van_een_regel_wordt_gemeld(tekst):
    [probleem] = metatekst(tekst)
    assert "volledig antwoord" in probleem


_VIJANDIG = {
    "lege regels": lambda n: "\n" * n + "x",
    "spaties": lambda n: " " * n,
    "spaties en lege regels": lambda n: " \n" * (n // 2) + "x",
    # Een regel spaties in de Bronnen-sectie: daar haalt _TOOL_LOS de toolnamen weg.
    "spaties in de bronnen": lambda n: "**Bronnen**\n" + " " * n,
    "spaties voor een haakje": lambda n: "a" + " " * n + "(",
    "tabs": lambda n: "\t" * n,
}


@pytest.mark.parametrize("maak", list(_VIJANDIG.values()), ids=list(_VIJANDIG))
def test_vijandige_invoer_kost_metatekst_lineaire_tijd(maak):
    """metatekst draait synchroon bij elk antwoord: traag zoeken bevriest elke sessie op de worker (#1048)."""
    assert metatekst(maak(100)) == []
    assert_lineair(metatekst, maak)


@pytest.mark.parametrize(
    "tekst",
    [
        "Hogeschool Utrecht had in 2025/26 7.408 deeltijdstudenten.",
        "Na correctie voor inflatie stijgt het budget.",
        "**Bronnen**\n- DUO p01hoinges",
    ],
)
def test_gewone_antwoordtekst_is_geen_metatekst(tekst):
    assert metatekst(tekst) == []


@pytest.mark.parametrize(
    ("bron", "schoon"),
    [
        ("- RIO — instellingsregister (via `get_rio_instelling`)", "- RIO — instellingsregister"),
        ("- RIO — instellingsregister, opgehaald via get_rio_instelling", "- RIO — instellingsregister"),
        ("- CBS 85423NED (`get_cbs_data`, `query_data`)", "- CBS 85423NED"),
    ],
)
def test_toolnaam_in_de_bronnen_wordt_gefilterd_niet_herschreven(bron, schoon):
    """CH-01 N25: een correct RIO-antwoord werd herschreven omdat de Bronnen-sectie get_rio_instelling noemde."""
    tekst = f"ROC Mondriaan staat in RIO.\n\n**Bronnen**\n{bron}"
    assert metatekst(tekst) == []
    assert zonder_toolnamen(tekst) == f"ROC Mondriaan staat in RIO.\n\n**Bronnen**\n{schoon}"


def test_toolnaam_buiten_de_bronnen_blijft_metatekst():
    tekst = "Met query_data heb ik gefilterd op 2025.\n\n**Bronnen**\n- DUO p01hoinges"
    assert metatekst(tekst)
    assert zonder_toolnamen(tekst) == tekst


@pytest.mark.parametrize(
    ("tekst", "schoon"),
    [
        ("Het totaal is 2.724, berekend met `query_data`.", "Het totaal is 2.724."),
        ("Het totaal is 2.724 (via `get_rio_instelling`).", "Het totaal is 2.724."),
        ("De cijfers zijn opgehaald via get_cbs_data.", "De cijfers zijn opgehaald."),
        ("Er zijn 12 instellingen (`get_cbs_data`, `query_data`).", "Er zijn 12 instellingen."),
        ("Dit is gefilterd met `query_data`, en het totaal is 2.724.", "Dit is gefilterd, en het totaal is 2.724."),
        ("Het aandeel is 9,5% via query_data en compute_kpi.", "Het aandeel is 9,5%."),
        (
            "Het totaal is 2.724, berekend met `query_data`\n\nVolgende alinea.",
            "Het totaal is 2.724\n\nVolgende alinea.",
        ),
    ],
)
def test_toolnaam_in_de_lopende_tekst_wordt_gefilterd_niet_herschreven(tekst, schoon):
    """#1028 (audit L-09): "berekend met `query_data`" kostte een modelronde; code haalt het vaste patroon weg."""
    assert metatekst(tekst) == []
    assert zonder_toolnamen(tekst) == schoon


@pytest.mark.parametrize(
    "tekst",
    [
        "Met query_data heb ik gefilterd op 2025.",
        "Het verschil is bevestigd door compute_kpi.",
        "compute_kpi bevestigt 900.",
        "Het totaal is 2.724. Met query_data.",
        "Ik heb gefilterd met query_data op 2025.",
        "```\nresultaat = 2.724, berekend met query_data.\n```",
        "| HU | 2.724, berekend met query_data. |",
    ],
)
def test_toolnaam_die_code_niet_veilig_weghaalt_blijft_een_herkansing(tekst):
    """Zonder de toolnaam bleef er een kapotte zin over: die publiceert code niet, het model schrijft opnieuw."""
    assert metatekst(tekst)
    assert zonder_toolnamen(tekst) == tekst


@pytest.mark.parametrize(
    "tekst",
    [
        "Ik schreef eerder 3.400.",
        "De correctie is terecht: het zijn er 900.",
        "De controle vond geen fouten.",
        "Volledig antwoord op basis van opgehaalde data: 900 studenten.",
        "[System: Empty message content sanitised to satisfy protocol]",
    ],
)
def test_andere_metatekst_blijft_gemeld_ook_naast_een_weggehaalde_toolnaam(tekst):
    assert metatekst(tekst)
    assert metatekst(f"{tekst} Het totaal is 2.724, berekend met `query_data`.")


def test_toolnaam_in_lopende_tekst_en_bronnen_gaat_allebei_weg():
    tekst = "Het totaal is 2.724 (via `query_data`).\n\n**Bronnen**\n- DUO (via `query_data`)"
    assert metatekst(tekst) == []
    assert zonder_toolnamen(tekst) == "Het totaal is 2.724.\n\n**Bronnen**\n- DUO"


# ── #1627: twee tools heten gewoon Nederlands ───────────────────────────────────
# `vergelijkingsgroep` en `relatie` zijn toolnamen zonder underscore. Als heel woord gezocht trok de controle elk antwoord
# met "de vergelijkingsgroep" of "een causale relatie" in; "Wat kan ik hier allemaal vragen?" eindigde zo op de weigering.
# Die twee tellen nu alleen als code: in backticks of met een haakje erachter. Elke toolnaam met een underscore blijft
# een treffer, ook als gewoon woord.
_ZONDER_UNDERSCORE = [t for t in _TOOLS if "_" not in t]

# De ingetrokken versie van "Wat kan ik hier allemaal vragen?" (weekendaudit, test), met de twee zinnen letterlijk.
_OVERZICHT = """Je kunt hier vragen stellen over open Nederlandse onderwijsdata van CBS, DUO en RIO. Een paar voorbeelden per thema:

**Studenten en instroom**
- Hoeveel studenten volgen een opleiding in het mbo, hbo of wo, per jaar of per regio?
- Hoe ontwikkelt de instroom zich bij jouw instelling? Telkens naast de vergelijkingsgroep.

**Rendement en diploma's**
- Hoeveel studenten halen hun diploma, en hoe snel?
- Vergelijking met 'peers': de vergelijkingsgroep van het dashboard Mijn instelling.

**Arbeidsmarkt**
- Welke beroepen hebben veel vacatures, en hoe kansrijk is een opleiding?

**Instellingen en opleidingen**
- Welke opleidingen biedt een instelling aan, en waar?

Stel je vraag zo concreet mogelijk: noem het onderwijsniveau, het jaar en de instelling of regio."""


def test_er_zijn_toolnamen_zonder_underscore():
    assert set(_ZONDER_UNDERSCORE) == {"vergelijkingsgroep", "relatie"}


@pytest.mark.parametrize(
    "tekst",
    [
        "Het jaarresultaat ligt boven de vergelijkingsgroep.",
        "Er is geen causale relatie aan te tonen tussen beide cijfers.",
        "De Vergelijkingsgroep telt 12 roc's; de relatie met de instroom is zwak.",
        _OVERZICHT,
    ],
)
def test_een_gewoon_woord_dat_een_toolnaam_is_is_geen_metatekst(tekst):
    assert metatekst(tekst) == []
    assert zonder_toolnamen(tekst) == tekst


@pytest.mark.parametrize("naam", ["vergelijkingsgroep", "relatie"])
@pytest.mark.parametrize(
    "vorm", ["Ik riep `{}` aan.", "Ik riep {}( aan.", "Met {}(instelling) berekend.", "Via `{}()` opgehaald."]
)
def test_een_toolnaam_zonder_underscore_als_code_blijft_metatekst(naam, vorm):
    assert metatekst(vorm.format(naam))


@pytest.mark.parametrize("naam", [t for t in _TOOLS if "_" in t])
def test_elke_toolnaam_met_een_underscore_blijft_een_treffer(naam):
    assert metatekst(f"Dit heb ik nagekeken, {naam} zegt hetzelfde.")


@pytest.mark.parametrize(
    ("tekst", "schoon"),
    [
        ("Het totaal is 2.724 (via `vergelijkingsgroep`).", "Het totaal is 2.724."),
        ("Het totaal is 2.724, berekend met `relatie`.", "Het totaal is 2.724."),
        ("Het totaal is 2.724, berekend met relatie().", "Het totaal is 2.724."),
        (
            "Ligt boven het gemiddelde, vergeleken met vergelijkingsgroep.",
            "Ligt boven het gemiddelde, vergeleken met vergelijkingsgroep.",
        ),
    ],
)
def test_het_wegfilteren_volgt_dezelfde_regel(tekst, schoon):
    assert zonder_toolnamen(tekst) == schoon
