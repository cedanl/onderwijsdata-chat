"""De prompt behandelt `bron_onbereikbaar` van de datatools zoals `source_unavailable` van de catalogus (#1421).

Bij uitval helpen andere argumenten, bestanden of dimensies niet: het model meldt dat de bron niet bereikbaar is.
"""

from pathlib import Path

_PROMPT = (Path(__file__).resolve().parent.parent / "prompts" / "system.md").read_text(encoding="utf-8")


def _regel(code: str) -> str:
    return next((r for r in _PROMPT.splitlines() if r.startswith("- ") and f"`{code}`" in r), "")


def test_de_prompt_heeft_een_regel_voor_bron_onbereikbaar():
    regel = _regel("bron_onbereikbaar")
    assert regel, "geen regel voor bron_onbereikbaar in de prompt"
    assert "niet opnieuw" in regel and "andere argumenten" in regel
    assert "niet bereikbaar" in regel


def test_de_regel_noemt_de_datatools():
    regel = _regel("bron_onbereikbaar")
    for tool in ("get_cbs_data", "get_duo_data", "get_rio_data"):
        assert f"`{tool}`" in regel, tool
