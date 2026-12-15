"""AI Act art. 50 lid 2: tekst die het model schrijft, is machine-leesbaar gemarkeerd (core/ai_markering.py).

Per kanaal: de chat (message_start, message_end, report_ready), de CSV-export, het Word-document en de MCP-envelope.
Alleen modeltekst krijgt `ai_generated: true`; een tekst uit code en de cijfers van de server krijgen `false`.
"""

import asyncio
import importlib
import json
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document

import mcp_server
from agent.probleem import INGEHOUDEN
from agent.stream import StreamResult
from agent.vaste_antwoorden import SCOPE_UITLEG
from core.ai_markering import AI_REGEL, AI_VELD, CSV_REGEL, DOCX_OPMERKING, DOCX_TREFWOORDEN
from tests import test_chat_grounding, test_csv_export, test_po_vraag
from tests.rapport_docx_hulp import RAPPORT_HTML
from tools import store
from tools.csv_export import naar_csv
from tools.rapport_docx.render import render_docx
from tools.rapport_docx.uit_html import rapport_uit_html

chat = importlib.import_module("routes.chat")
DOCS = Path(__file__).resolve().parents[1] / "docs"


def test_de_naam_van_het_veld():
    assert AI_VELD == "ai_generated"


# ── Chat ─────────────────────────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("zonder_scopekaart")
def test_een_modelantwoord_is_gemarkeerd_in_start_en_einde(monkeypatch):
    tekst, events = test_chat_grounding._chat(
        monkeypatch, [StreamResult(text="Dat staat niet in de open onderwijsdata.", tool_calls=[])]
    )

    starts = [e for e in events if e["type"] == "message_start"]
    assert starts and all(e[AI_VELD] is True for e in starts)
    assert events[-1]["type"] == "message_end" and events[-1]["content"] == tekst
    assert events[-1][AI_VELD] is True


@pytest.mark.usefixtures("zonder_scopekaart")
def test_een_ingehouden_antwoord_is_tekst_uit_code(monkeypatch):
    """De harde controle houdt het antwoord in: de gebruiker leest dan de vaste tekst, geen modeltekst."""
    tekst, events = test_chat_grounding._chat(
        monkeypatch,
        [
            StreamResult(text="", tool_calls=[test_chat_grounding._QUERY]),
            StreamResult(text="In totaal 6.340 eerstejaars.", tool_calls=[]),
            StreamResult(text="Toch 6.340.", tool_calls=[]),
        ],
    )

    assert tekst == INGEHOUDEN
    assert events[-1]["type"] == "message_end" and events[-1][AI_VELD] is False


def test_een_vast_antwoord_uit_code_is_niet_gemarkeerd(monkeypatch):
    aanroepen: list[str] = []
    test_po_vraag._modeldubbel(monkeypatch, aanroepen)

    tekst, events = test_po_vraag._beurt([{"role": "user", "content": test_po_vraag.C2}])

    assert aanroepen == [] and tekst == SCOPE_UITLEG
    assert [(e["type"], e[AI_VELD]) for e in events] == [("message_start", False), ("message_end", False)]


def test_het_rapport_is_gemarkeerd(monkeypatch):
    class Spec:
        def to_dict(self) -> dict:
            return {"title": "Rapport"}

    async def maak_spec(*args, **kwargs):
        return Spec()

    monkeypatch.setattr(chat, "generate_report_spec", maak_spec)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    asyncio.run(chat._generate_report({}, emit, model="openai/gpt-4o"))

    (klaar,) = [e for e in events if e["type"] == "report_ready"]
    assert klaar[AI_VELD] is True and klaar["spec"] == {"title": "Rapport"}


# ── CSV ──────────────────────────────────────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def _lege_store():
    store.clear()
    yield
    store.clear()


@pytest.mark.usefixtures("_lege_store")
def test_de_csv_zegt_in_de_kop_dat_de_tabel_geen_modeltekst_is():
    test_csv_export._bron()
    regels = (naar_csv("duo:p01hoinges:0") or "").splitlines()

    kop = [r for r in regels if r.startswith("#")]
    assert kop[-1] == f"# {CSV_REGEL}"
    assert kop[-1].startswith("# ai_generated: false")
    # De kop staat boven de tabel: daarna geen '#'-regel meer.
    assert regels.index(kop[-1]) == len(kop) - 1


# ── Word ─────────────────────────────────────────────────────────────────────────────────────────────────────────────


def _docx(html: str = RAPPORT_HTML):
    return Document(BytesIO(render_docx(rapport_uit_html(html), {})))


def test_het_worddocument_draagt_de_markering_in_zijn_eigenschappen():
    props = _docx().core_properties

    assert props.keywords == DOCX_TREFWOORDEN == "ai-generated"
    assert props.comments == DOCX_OPMERKING and "AI-model" in props.comments


def test_het_worddocument_noemt_de_ai_assistent_zichtbaar_een_keer():
    tekst = "\n".join(p.text for p in _docx().paragraphs)
    assert tekst.count("(AI-assistent)") == 1


def test_een_rapport_zonder_auteursregel_krijgt_de_zichtbare_regel_toch():
    zonder = RAPPORT_HTML.replace("Opgesteld door <b>jansen</b> met openEDUdata+ (AI-assistent)", "")
    assert zonder != RAPPORT_HTML

    tekst = "\n".join(p.text for p in _docx(zonder).paragraphs)
    assert AI_REGEL in tekst


# ── MCP ──────────────────────────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("naam", "argumenten"),
    [("search_catalog", {"query": "ingeschrevenen hbo", "top_n": 3}), ("dataset_counts", None)],
)
def test_de_mcp_envelope_zegt_dat_er_geen_modeltekst_in_staat(naam, argumenten):
    tekst, fout = mcp_server.voer_uit(naam, argumenten)
    assert not fout
    assert json.loads(tekst)[AI_VELD] is False


def test_de_mcp_datatool_zegt_dat_er_geen_modeltekst_in_staat():
    from tools import kernvragen

    uitkomst = kernvragen.Uitkomst(resultaat={"status": "ok"}, bewijs={}, vraag="Hoeveel?")
    assert json.loads(mcp_server._data_envelop(uitkomst))[AI_VELD] is False


# ── Docs ─────────────────────────────────────────────────────────────────────────────────────────────────────────────


def test_de_keuze_staat_in_de_docs():
    besluit = (DOCS / "compliance" / "ai-act-art-50.md").read_text(encoding="utf-8")
    for begrip in ("ai_generated", "MCP", "dashboard", "CSV", "Word", "HTML", "Markdown"):
        assert begrip in besluit, begrip
    assert "compliance/ai-act-art-50.md" in (DOCS.parent / "mkdocs.yml").read_text(encoding="utf-8")
    assert "ai_generated" in (DOCS / "api.md").read_text(encoding="utf-8")
