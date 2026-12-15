"""De Hulp-links in de app wijzen naar een pagina die de docs-site echt publiceert (#1697).

De frontend linkt in de voet, de telefoonmenu's en de lege chat naar de veelgestelde vragen (`FAQ_URL` in
`frontend/src/hulp.js`). Die link breekt stil als `product/faq.md` uit de navigatie van `mkdocs.yml` verdwijnt of
verhuist, of als het adres in de frontend niet meer bij die pagina hoort. Deze test leest beide als tekst: mkdocs.yml
bevat `!!python/name`-tags die een gewone YAML-lezer weigert.
"""

import re
from pathlib import Path, PurePosixPath

import pytest

ROOT = Path(__file__).resolve().parent.parent
MKDOCS = ROOT / "mkdocs.yml"
HULP_JS = ROOT / "frontend" / "src" / "hulp.js"
DOCS_DIR = ROOT / "docs"
FAQ_BRON = "product/faq.md"

# Een item in nav: `- Titel: pad.md` of `- pad.md`; externe adressen tellen niet.
NAV_ITEM = re.compile(r"^\s*-\s+(?:[^:\n]+:\s+)?([^\s:]+\.md)\s*$")


def _nav_paginas(tekst: str) -> set[str]:
    """De markdownpagina's in het blok `nav:` van mkdocs.yml (tot de volgende sleutel zonder inspringing)."""
    paginas: set[str] = set()
    in_nav = False
    for regel in tekst.splitlines():
        if not in_nav:
            in_nav = regel.rstrip() == "nav:"
            continue
        if regel.strip() and not regel.startswith((" ", "\t", "-")):
            break
        if m := NAV_ITEM.match(regel):
            paginas.add(m.group(1))
    return paginas


def _js_string(tekst: str, naam: str) -> str:
    m = re.search(rf"export const {naam} = '([^']*)'", tekst)
    assert m, f"{naam} staat niet als letterlijke string in {HULP_JS.relative_to(ROOT)}"
    return m.group(1)


def _site_url(tekst: str) -> str:
    m = re.search(r"^site_url:\s*(\S+)\s*$", tekst, re.MULTILINE)
    assert m, "mkdocs.yml heeft geen site_url"
    return m.group(1)


def _pagina_van_pad(pad: str) -> str:
    """Het bronbestand achter een gepubliceerd pad met use_directory_urls: `product/faq/` -> `product/faq.md`."""
    assert pad.endswith("/") and not pad.startswith("/"), f"{pad!r} is geen relatief mappad als product/faq/"
    return f"{PurePosixPath(pad.rstrip('/'))}.md"


def test_faq_staat_in_de_navigatie_van_de_docs_site():
    assert FAQ_BRON in _nav_paginas(MKDOCS.read_text(encoding="utf-8"))
    assert (DOCS_DIR / FAQ_BRON).is_file()


def test_frontendadres_hoort_bij_de_faq_pagina():
    js = HULP_JS.read_text(encoding="utf-8")
    mkdocs = MKDOCS.read_text(encoding="utf-8")
    assert _js_string(js, "DOCS_SITE_URL") == _site_url(mkdocs)
    pad = _js_string(js, "FAQ_PAD")
    assert _pagina_van_pad(pad) == FAQ_BRON
    assert _pagina_van_pad(pad) in _nav_paginas(mkdocs)
    # FAQ_URL is de som van beide, zodat er geen tweede, los adres kan ontstaan.
    assert "export const FAQ_URL = `${DOCS_SITE_URL}${FAQ_PAD}`" in js


def test_faq_niet_uitgesloten_van_de_build():
    mkdocs = MKDOCS.read_text(encoding="utf-8")
    blok = re.search(r"^exclude_docs:\s*\|\n((?:[ \t]+.*\n|\n)*)", mkdocs, re.MULTILINE)
    patronen = {r.strip() for r in blok.group(1).splitlines()} if blok else set()
    assert not ({FAQ_BRON, f"/{FAQ_BRON}", "faq.md"} & patronen)


# De lezer zelf: een nav zonder faq, of een ander pad in de frontend, moet de controle laten falen.
NAV_ZONDER_FAQ = """site_url: https://voorbeeld.nl/
nav:
  - Home: index.md
  - Product:
    - Problemen oplossen: product/problemen-oplossen.md
    - Catalogus (nieuw tabblad): https://voorbeeld.nl/catalogus/
extra:
  - product/faq.md
"""


def test_lezer_mist_faq_buiten_nav():
    paginas = _nav_paginas(NAV_ZONDER_FAQ)
    assert paginas == {"index.md", "product/problemen-oplossen.md"}
    assert FAQ_BRON not in paginas


@pytest.mark.parametrize(("pad", "goed"), [("product/faq/", True), ("faq/", False), ("product/veelgesteld/", False)])
def test_pad_wijst_naar_de_juiste_pagina(pad, goed):
    assert (_pagina_van_pad(pad) == FAQ_BRON) is goed
