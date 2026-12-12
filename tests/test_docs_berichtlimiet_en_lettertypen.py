"""De zin over de berichtlimiet volgt de code, en de docs-site laadt niets van Google."""

import re
from pathlib import Path

from core import config

ROOT = Path(__file__).resolve().parent.parent


def test_berichtlimiet_zin_noemt_wat_telt():
    tekst = (ROOT / "docs/product/problemen-oplossen.md").read_text(encoding="utf-8")
    regel = next(r for r in tekst.splitlines() if r.startswith("- **Berichtlimiet"))
    assert f"{config.CHAT_RATE_LIMIT} per" in regel
    for woord in ("vraag", "formulierkeuze", "plan", "rapport", "Herhaal deze analyse"):
        assert woord in regel
    assert "een dashboard niet" in regel


def test_docs_site_laadt_geen_externe_lettertypen():
    mkdocs = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    assert re.search(r"^\s+font: false\s*$", mkdocs, re.MULTILINE)
    css = (ROOT / "docs/stylesheets/extra.css").read_text(encoding="utf-8")
    assert "fonts.googleapis.com" not in css and "@import" not in css
