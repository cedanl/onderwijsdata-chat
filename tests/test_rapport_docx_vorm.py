"""Word volgt per rapportvorm dezelfde volgorde als de HTML en de Markdown (#997), met de tabellen uit het gesprek (#1535).

De volgorde staat in frontend/src/rapportvorm.js (HTML en Markdown) en in tools/rapport_docx/render.py (Word);
tests/fixtures/rapport_docx/volgorde.json houdt de twee gelijk (frontend/src/__tests__/rapportVorm.test.js toetst de
JS-kant tegen hetzelfde bestand). De vorm staat op <body data-vorm>; een rapport van vóór de keuze is Uitgebreid.
"""

import json
from io import BytesIO

import pytest
from docx import Document

from tests.rapport_docx_hulp import FIXTURES, RAPPORT_HTML, png
from tools.rapport_docx.afbeeldingen import Grafiek
from tools.rapport_docx.render import VOLGORDE, render_docx
from tools.rapport_docx.uit_html import rapport_uit_html

VERWACHT = json.loads((FIXTURES / "volgorde.json").read_text(encoding="utf-8"))
KOPJE = {
    "reikwijdte": "Reikwijdte",
    "definities": "Gekozen definities",
    "visualisaties": "Visualisaties",
    "tabellen": "Tabellen",
    "conclusie": "Conclusie",
    "bronnen": "Bronnen",
}
# Een kort rapport met elke sectie, ook een tabel uit het gesprek (gemaakt met buildReportHtml).
KORT_HTML = (FIXTURES / "rapport-kort.html").read_text(encoding="utf-8")
_KORT_BODY = '<body data-vorm="kort" class="vorm-kort">'


def _in_vorm(vorm: str) -> str:
    assert _KORT_BODY in KORT_HTML
    return KORT_HTML.replace(_KORT_BODY, f'<body data-vorm="{vorm}" class="vorm-{vorm}">')


def _document(html: str):
    return Document(BytesIO(render_docx(rapport_uit_html(html), {0: Grafiek(png=png(), breedte_px=4, hoogte_px=3)})))


def _koppen(html: str) -> list[str]:
    return [p.text for p in _document(html).paragraphs if p.style.name == "Heading 2"]


def test_de_volgorde_is_die_van_de_html():
    assert {vorm: list(secties) for vorm, secties in VOLGORDE.items()} == VERWACHT


@pytest.mark.parametrize("vorm", ["kort", "uitgebreid"])
def test_word_volgt_de_volgorde_van_de_vorm(vorm):
    assert rapport_uit_html(_in_vorm(vorm)).vorm == vorm
    assert _koppen(_in_vorm(vorm)) == [
        "Afwijking van je vraag",
        "Onderzoeksvraag",
        *(KOPJE[sectie] for sectie in VERWACHT[vorm]),
        "Herkomst",
    ]


def test_kort_zet_de_conclusie_voor_de_figuren_en_houdt_alles():
    kort, lang = _koppen(_in_vorm("kort")), _koppen(_in_vorm("uitgebreid"))

    assert kort.index("Conclusie") < kort.index("Visualisaties")
    assert sorted(kort) == sorted(lang)


def test_een_rapport_zonder_vorm_is_uitgebreid():
    assert rapport_uit_html(RAPPORT_HTML).vorm == "uitgebreid"
    assert rapport_uit_html(_in_vorm("iets anders")).vorm == "uitgebreid"
    assert _koppen(_in_vorm("iets anders")) == _koppen(_in_vorm("uitgebreid"))


@pytest.mark.parametrize("vorm", ["kort", "uitgebreid"])
def test_de_tabel_uit_het_gesprek_staat_in_word_met_dezelfde_cellen(vorm):
    """#1535: titel, kop en rijen zoals in het rapport, ook "≥" en "ten minste" (#1482); daarna bron en toelichting."""
    doc = _document(_in_vorm(vorm))
    [tabel] = doc.tables
    rijen = [[c.text for c in rij.cells] for rij in tabel.rows]

    assert rijen[0] == ["Studiejaar", "Eerstejaars", "Ingeschreven", "Landelijk"]
    assert rijen[3] == ["2023/24", "≥ 3.410", "23.800", "338.700"]
    assert rijen[4] == ["2024/25", "ten minste 3.147", "23.450", "336.900"]
    assert rijen[5][2] == "23.091 | <i>x</i>" and len(rijen) == 6
    alineas = [(p.style.name, p.text) for p in doc.paragraphs]
    assert ("Heading 3", "Ontwikkeling") in alineas
    assert ("Grafiekregel", "Bron: DUO — Ingeschrevenen hoger onderwijs (p01hoinges)") in alineas
    assert ("Toelichting", "Het totaal daalde met 4,3%.") in alineas
