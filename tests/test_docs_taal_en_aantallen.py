"""Docs-claims die de code of de manifests herhalen: verbruik, Ollama, vo-context, routes, sectornamen."""

import contextlib
import re
from pathlib import Path

import httpx
import yaml

from core.tokenbudget import VRAAGKOSTEN
from tools.scopeprofiel import VO_CONTEXT

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
_TELWOORD = dict(
    enumerate(["nul", "een", "twee", "drie", "vier", "vijf", "zes", "zeven", "acht", "negen", "tien", "elf", "twaalf"])
)


def _nl(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _playground(naam: str) -> int:
    values = yaml.safe_load((ROOT / "manifests/playground/values.yaml").read_text())
    for blok in values.values():
        if isinstance(blok, list):
            for e in blok:
                if isinstance(e, dict) and e.get("name") == naam:
                    return int(e["value"])
    raise AssertionError(naam)


def test_vragen_per_dag_en_maand_volgen_het_playgroundbudget():
    tekst = (DOCS / "product/problemen-oplossen.md").read_text()
    dag = _playground("TOKENBUDGET_DAG") // VRAAGKOSTEN
    maand = _playground("TOKENBUDGET_MAAND") // VRAAGKOSTEN
    assert f"**Per dag: ongeveer {_nl(dag)} vragen.**" in tekst
    assert f"**Per maand: ongeveer {_nl(maand)} vragen.**" in tekst
    assert _nl(VRAAGKOSTEN) in tekst


def test_configuratie_gebruikt_dezelfde_kosten_per_vraag():
    tekst = (DOCS / "configuratie/index.md").read_text()
    assert f"rond de {_nl(VRAAGKOSTEN)}" in tekst
    assert f"gedeeld door {_nl(VRAAGKOSTEN)}" in tekst
    assert f"zo'n {_nl(_playground('TOKENBUDGET_DAG') // VRAAGKOSTEN)} vragen per dag" in tekst


def test_ollama_docs_noemen_ollama_api_base():
    for pad in ("docs/configuratie/providers.md", ".env.example"):
        tekst = (ROOT / pad).read_text()
        assert "OLLAMA_API_BASE" in tekst
        assert not re.search(r"OPENAI_API_BASE=\S*11434", tekst), pad


def test_ollama_chat_leest_ollama_api_base(monkeypatch):
    import litellm

    monkeypatch.setenv("OLLAMA_API_BASE", "http://x:1")
    monkeypatch.delenv("OPENAI_API_BASE", raising=False)
    urls = []

    def send(self, request, **kwargs):
        urls.append(str(request.url))
        raise RuntimeError("geen netwerk")

    monkeypatch.setattr(httpx.Client, "send", send)
    with contextlib.suppress(Exception):
        litellm.completion(model="ollama_chat/x", messages=[{"role": "user", "content": "hoi"}], num_retries=0)
    assert "http://x:1/api/chat" in urls, urls


def test_databronnen_vo_aantallen_volgen_vo_context():
    tekst = (DOCS / "product/databronnen.md").read_text()
    cbs = [k for k in VO_CONTEXT if k.endswith("NED")]
    duo = [k for k in VO_CONTEXT if not k.endswith("NED")]
    woord = _TELWOORD.get(len(cbs), str(len(cbs)))
    assert f"{woord} vo-tabellen" in tekst, f"docs/product/databronnen.md: verwacht '{woord} vo-tabellen' (VO_CONTEXT)"
    in_docs = re.findall(r"`(\w+)` over het vo is alleen vo-context", tekst)
    assert sorted(in_docs) == sorted(duo), (
        f"docs/product/databronnen.md noemt {in_docs} als DUO-vo-context, VO_CONTEXT {duo}"
    )


def test_routing_noemt_alleen_bestaande_apppaden():
    alineas = [a for a in (DOCS / "routing.md").read_text().split("\n\n") if "de app kiest dan zelf de pagina" in a]
    assert len(alineas) == 1, "docs/routing.md: de alinea met de voorbeeldpaden van de app is weg"
    app = (ROOT / "frontend/src/App.jsx").read_text()
    routes = set(re.findall(r'<Route path="(/[^"*]*)"', app))
    paden = re.findall(r"`(/[^`?\s]+)", alineas[0])
    assert paden, "docs/routing.md: geen app-paden gevonden in de voorbeeldalinea"
    for pad in paden:
        assert pad in routes, f"docs/routing.md noemt {pad}, maar App.jsx heeft daar geen <Route>"


def test_docs_taal_sectornamen_en_kop():
    for pad in [DOCS / "index.md", DOCS / "aan-de-slag.md", *(DOCS / "product").rglob("*.md")]:
        assert not re.search(r"\b(de|het) (WO|HBO|MBO)\b", pad.read_text()), pad
    assert "## Wat kun je ermee?" in (DOCS / "index.md").read_text()
