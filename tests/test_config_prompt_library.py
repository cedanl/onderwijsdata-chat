"""PROMPT_LIBRARY_BASE_URL (#1324, #1325): het adres van de Prompt Library voor de verwijzing in de lege chat en de
voettekst. Alleen `https://<host>` (met een poort mag) is geldig; leeg zet de verwijzing uit. Een andere waarde laat de
app niet starten, met een Nederlandse melding. De chat roept de library nooit aan: het adres komt alleen in een link.
"""

import importlib
from pathlib import Path

import pytest
import yaml

from config import Config, ConfigError
from core import config as runtime

_CHART = Path(__file__).resolve().parent.parent / "charts" / "onderwijsdata-chat" / "values.yaml"


@pytest.mark.parametrize(
    ("waarde", "verwacht"),
    [
        ("", ""),
        ("   ", ""),
        ("https://prompts.example.nl", "https://prompts.example.nl"),
        # Een slot-/ is geen pad: hij gaat eraf, zodat de frontend er zelf `/` en `/?tag=…` achter zet.
        ("https://prompts.example.nl/", "https://prompts.example.nl"),
        ("https://prompts.example.nl:8443", "https://prompts.example.nl:8443"),
        (" https://prompts.example.nl ", "https://prompts.example.nl"),
        ("HTTPS://Prompts.Example.NL", "https://prompts.example.nl"),
    ],
)
def test_geldig_adres(waarde, verwacht):
    assert runtime.prompt_library_adres(waarde) == verwacht


@pytest.mark.parametrize(
    "waarde",
    [
        "http://prompts.example.nl",
        "https://prompts.example.nl/library",
        "https://prompts.example.nl//",
        "https://prompts.example.nl/?tag=x",
        "https://prompts.example.nl?",
        "https://prompts.example.nl#boven",
        "https://gebruiker:geheim@prompts.example.nl",
        "https://gebruiker@prompts.example.nl",
        "javascript:alert(1)",
        "prompts.example.nl",
        "//prompts.example.nl",
        "https://",
        "https://:8443",
        "https://prompts.example.nl:poort",
        "https://prompts.example.nl:99999",
        "https://prompts example.nl",
        'https://prompts.example.nl"onmouseover=x',
        "https://[::1]",
    ],
)
def test_ongeldig_adres_wordt_geweigerd(waarde):
    with pytest.raises(runtime.PromptLibraryConfigFout) as exc:
        runtime.prompt_library_adres(waarde)
    melding = str(exc.value)
    assert melding.startswith("PROMPT_LIBRARY_BASE_URL moet leeg zijn of alleen https://<host> bevatten")


def test_melding_noemt_geen_inloggegevens():
    with pytest.raises(runtime.PromptLibraryConfigFout) as exc:
        runtime.prompt_library_adres("https://gebruiker:geheim@prompts.example.nl")
    assert "geheim" not in str(exc.value)
    assert "inloggegevens" in str(exc.value)


@pytest.mark.parametrize(
    ("waarde", "reden"),
    [
        ("http://prompts.example.nl", "geen https"),
        ("https://prompts.example.nl/library", "met een pad"),
        ("https://prompts.example.nl/?tag=x", "met een query"),
        ("https://prompts.example.nl#boven", "met een fragment"),
    ],
)
def test_melding_noemt_de_reden_en_de_waarde(waarde, reden):
    with pytest.raises(runtime.PromptLibraryConfigFout) as exc:
        runtime.prompt_library_adres(waarde)
    assert reden in str(exc.value)
    assert waarde in str(exc.value)


@pytest.mark.parametrize("waarde", ["http://prompts.example.nl", "https://prompts.example.nl/pad"])
def test_ongeldig_adres_stopt_het_opstarten(monkeypatch, waarde):
    monkeypatch.setattr(runtime, "PROMPT_LIBRARY_INSTELLING", waarde)
    with pytest.raises(ConfigError, match="PROMPT_LIBRARY_BASE_URL"):
        Config.validate()


@pytest.mark.parametrize("waarde", ["", "https://prompts.example.nl", "https://prompts.example.nl/"])
def test_leeg_of_geldig_adres_start(monkeypatch, waarde):
    monkeypatch.setattr(runtime, "PROMPT_LIBRARY_INSTELLING", waarde)
    Config.validate()


@pytest.mark.parametrize(
    ("env", "verwacht"),
    [
        (None, ""),
        ("https://prompts.example.nl/", "https://prompts.example.nl"),
        # Ongeldig: de import valt niet om (Config.validate stopt de start met één melding), en er komt geen adres mee.
        ("http://prompts.example.nl", ""),
    ],
)
def test_omgeving_wordt_gelezen_en_genormaliseerd(monkeypatch, env, verwacht):
    if env is None:
        monkeypatch.delenv("PROMPT_LIBRARY_BASE_URL", raising=False)
    else:
        monkeypatch.setenv("PROMPT_LIBRARY_BASE_URL", env)
    try:
        importlib.reload(runtime)
        assert verwacht == runtime.PROMPT_LIBRARY_BASE_URL
    finally:
        monkeypatch.undo()
        importlib.reload(runtime)


def test_chart_zet_het_adres_standaard_leeg():
    """De standaard is leeg: de library heeft een andere doelgroep; een omgeving zet hem pas als de eigenaar dat wil."""
    values = yaml.safe_load(_CHART.read_text(encoding="utf-8"))
    env = {e["name"]: e.get("value") for e in values["env"]}
    assert env["PROMPT_LIBRARY_BASE_URL"] == ""
