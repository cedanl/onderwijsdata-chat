"""Gepubliceerde docs-pagina's linken niet naar uitgesloten of ontbrekende pagina's.

De docs-site bouwt met `zensical build --strict`: één link naar een pagina in `exclude_docs` van `mkdocs.yml` laat de
build falen, en dan staat de publieke site stil. Deze test leest `exclude_docs` (gitignore-stijl: een leidende `/`
betekent de root van docs/, zonder schuine streep geldt de naam op elke diepte) en controleert elke relatieve
markdown-link van een gepubliceerde pagina, buiten codeblokken en inline code. De echte strict build draait in de
docs-workflow van CI.
"""

import re
from pathlib import Path, PurePosixPath

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
MKDOCS = ROOT / "mkdocs.yml"
INLINE_CODE = re.compile(r"`[^`\n]*`")
# [tekst](doel) en ![alt](doel); het doel stopt bij een spatie (titel) of het sluithaakje.
LINK = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+[^)]*)?\)")
EXTERN = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.IGNORECASE)


def _exclude_patronen(tekst: str) -> list[str]:
    """De regels onder `exclude_docs: |` in mkdocs.yml (blokscalar, ingesprongen)."""
    patronen: list[str] = []
    in_blok = False
    for regel in tekst.splitlines():
        if not in_blok:
            if re.match(r"^exclude_docs:\s*\|", regel):
                in_blok = True
            continue
        if regel.strip() == "":
            continue
        if not regel.startswith((" ", "\t")):
            break
        patroon = regel.strip()
        if not patroon.startswith("#"):
            patronen.append(patroon)
    return patronen


def _is_uitgesloten(rel: str, patronen: list[str]) -> bool:
    """`rel` is een pad relatief aan docs/ met schuine strepen."""
    pad = PurePosixPath(rel)
    for patroon in patronen:
        if patroon.startswith("/"):
            if pad.full_match(patroon[1:]):
                return True
        elif "/" in patroon.rstrip("/"):
            if pad.full_match(patroon):
                return True
        elif pad.full_match(patroon) or pad.full_match(f"**/{patroon}"):
            return True
    return False


def _links(pad: Path):
    """(regelnummer, doel) van elke markdown-link buiten codeblokken en inline code."""
    in_code = False
    for nr, regel in enumerate(pad.read_text(encoding="utf-8").splitlines(), 1):
        if regel.lstrip().startswith(("```", "~~~")):
            in_code = not in_code
        elif not in_code:
            for m in LINK.finditer(INLINE_CODE.sub("", regel)):
                yield nr, m.group(1)


def _foute_links(pad: Path, docs_dir: Path, patronen: list[str]) -> list[str]:
    fout = []
    for nr, doel in _links(pad):
        if EXTERN.match(doel) or doel.startswith("#"):
            continue
        bestand = doel.split("#", 1)[0].split("?", 1)[0]
        if not bestand:
            continue
        if bestand.startswith("/"):
            # Absoluut pad op de site: niet als bestand te controleren.
            continue
        doelpad = (pad.parent / bestand).resolve()
        try:
            rel = doelpad.relative_to(docs_dir.resolve()).as_posix()
        except ValueError:
            fout.append(f"{nr}: {doel} (buiten docs/)")
            continue
        if doelpad.is_dir():
            if (doelpad / "index.md").is_file():
                rel = f"{rel}/index.md" if rel != "." else "index.md"
                doelpad = doelpad / "index.md"
            else:
                fout.append(f"{nr}: {doel} (map zonder index.md)")
                continue
        if not doelpad.exists():
            fout.append(f"{nr}: {doel} (bestaat niet)")
        elif _is_uitgesloten(rel, patronen):
            fout.append(f"{nr}: {doel} (staat in exclude_docs)")
    return fout


PATRONEN = _exclude_patronen(MKDOCS.read_text(encoding="utf-8"))
GEPUBLICEERD = sorted(
    p for p in DOCS_DIR.rglob("*.md") if not _is_uitgesloten(p.relative_to(DOCS_DIR).as_posix(), PATRONEN)
)


def test_exclude_docs_gelezen():
    assert "/databronnen.md" in PATRONEN
    assert "privacy.md" in PATRONEN
    assert _is_uitgesloten("databronnen.md", PATRONEN)
    assert not _is_uitgesloten("product/databronnen.md", PATRONEN)
    assert _is_uitgesloten("product/privacy.md", PATRONEN)
    assert (DOCS_DIR / "databronnen.md") not in GEPUBLICEERD


@pytest.mark.parametrize("pad", GEPUBLICEERD, ids=lambda p: str(p.relative_to(ROOT)))
def test_geen_link_naar_uitgesloten_of_ontbrekende_pagina(pad):
    fout = _foute_links(pad, DOCS_DIR, PATRONEN)
    assert not fout, f"{pad.relative_to(ROOT)}: link die de strict docs-build breekt: {fout[:5]}"


def test_de_test_ziet_een_foute_link(tmp_path):
    docs = tmp_path / "docs"
    (docs / "product").mkdir(parents=True)
    (docs / "geheim.md").write_text("x\n", encoding="utf-8")
    (docs / "product" / "geheim.md").write_text("x\n", encoding="utf-8")
    (docs / "product" / "plaatje.png").write_bytes(b"")
    pagina = docs / "product" / "over.md"
    pagina.write_text(
        "[a](../geheim.md#kop) [b](geheim.md) [c](weg.md) ![d](plaatje.png)\n"
        "`[e](../geheim.md)` [f](https://example.org) [g](#kop) [h](mailto:x@y.nl)\n"
        "```\n[i](../geheim.md)\n```\n",
        encoding="utf-8",
    )
    fout = _foute_links(pagina, docs, _exclude_patronen("exclude_docs: |\n  /geheim.md\nsite_dir: site\n"))
    assert fout == ["1: ../geheim.md#kop (staat in exclude_docs)", "1: weg.md (bestaat niet)"]
