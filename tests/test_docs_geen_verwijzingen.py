"""De publieke docs noemen geen interne issue-, MR- of GitLab-verwijzingen (audit 30-11-2026, D01).

Een lezer buiten het team kan `#1234` of een link naar het interne GitLab niet openen en leest er projectgeschiedenis
waar een actuele uitleg hoort. Deze test leest elke pagina onder docs/ en laat een verwijzing falen, behalve in een
codeblok of in inline code: het veld `vastgelegd_in` van een vaste maat noemt `#188` als voorbeeld van een waarde.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = sorted((ROOT / "docs").rglob("*.md"))
VERWIJZING = re.compile(r"(?<![\w&/])[#!]\d{2,4}\b")
INLINE_CODE = re.compile(r"`[^`\n]*`")
INTERN = re.compile(r"git\.sdp\.surf\.nl|git\.ia\.surf\.nl|/-/issues/|/-/merge_requests/")


def _tekstregels(pad: Path):
    """(regelnummer, regel) buiten codeblokken en zonder inline code."""
    in_code = False
    for nr, regel in enumerate(pad.read_text(encoding="utf-8").splitlines(), 1):
        if regel.lstrip().startswith("```"):
            in_code = not in_code
        elif not in_code:
            yield nr, INLINE_CODE.sub("", regel)


@pytest.mark.parametrize("pad", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_geen_issue_of_mr_nummers(pad):
    treffers = [f"{nr}: {m.group()}" for nr, regel in _tekstregels(pad) for m in VERWIJZING.finditer(regel)]
    assert not treffers, (
        f"{pad.name}: verwijzing naar een intern issue of MR, schrijf de uitleg zelf uit: {treffers[:5]}"
    )


@pytest.mark.parametrize("pad", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_geen_interne_gitlabverwijzing(pad):
    treffers = [f"{nr}" for nr, regel in _tekstregels(pad) if INTERN.search(regel)]
    assert not treffers, f"{pad.name}: interne GitLab-verwijzing op regel {treffers[:5]}"


def test_de_test_ziet_een_verwijzing(tmp_path):
    pad = tmp_path / "x.md"
    pad.write_text("Zie (#1234) en `#188`.\n```\n#999\n```\nEn !747.\n", encoding="utf-8")
    gevonden = [m.group() for _, regel in _tekstregels(pad) for m in VERWIJZING.finditer(regel)]
    assert gevonden == ["#1234", "!747"]


PRODUCT = sorted((ROOT / "docs" / "product").glob("*.md"))
# Wat een gebruiker niet hoeft te kennen: pakketten, codepaden en interne bestanden.
TECHNISCH = re.compile(r"onderwijsbronnen|\b(?:tools|agent|core|data|routes)/\w+\.py|`[a-z_]+\.py`|\bmanifests?/")


@pytest.mark.parametrize("pad", PRODUCT, ids=lambda p: p.name)
def test_gebruikerspagina_zonder_pakketnamen_of_codepaden(pad):
    """docs/product/ is voor gebruikers: geen pakketnamen of codepaden (audit 26-11, P1-1)."""
    treffers = [f"{nr}: {m.group()}" for nr, regel in _tekstregels(pad) for m in TECHNISCH.finditer(regel)]
    assert not treffers, f"{pad.name}: technisch detail op een gebruikerspagina: {treffers[:5]}"
