"""Word volgt per rapportvorm dezelfde volgorde als de HTML en de Markdown (#997).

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
    "conclusie": "Conclusie",
    "bronnen": "Bronnen",
}


def _in_vorm(vorm: str) -> str:
    assert "</head><body>" in RAPPORT_HTML
    return RAPPORT_HTML.replace("</head><body>", f'</head><body data-vorm="{vorm}" class="vorm-{vorm}">')


def _koppen(html: str) -> list[str]:
    data = render_docx(rapport_uit_html(html), {0: Grafiek(png=png(), breedte_px=4, hoogte_px=3)})
    return [p.text for p in Document(BytesIO(data)).paragraphs if p.style.name == "Heading 2"]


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


@pytest.mark.parametrize("html", [RAPPORT_HTML, _in_vorm("iets anders")])
def test_een_rapport_zonder_vorm_is_uitgebreid(html):
    assert rapport_uit_html(html).vorm == "uitgebreid"
    assert _koppen(html) == _koppen(_in_vorm("uitgebreid"))
