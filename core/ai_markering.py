"""De machine-leesbare markering van tekst die een AI-model schreef (AI Act art. 50 lid 2), op één plek.

De chat-API, de MCP-server, de CSV-export en het Word-document lezen de naam van het veld en de vaste teksten hier. De
HTML- en de Markdown-export van het rapport maakt de frontend (`frontend/src/reportHtml.js`, `rapportMarkdown.js`); die
gebruikt dezelfde naam. Besluit en reikwijdte: docs/compliance/ai-act-art-50.md.

Alleen modeltekst krijgt `true`. Een tekst die helemaal uit code komt (een vast antwoord), een tabel of getal dat de
server uit de bron haalt of berekent, en de uitvoer van de MCP-tools krijgen `false`: daar schreef geen model aan.
"""

from core.productnaam import PRODUCTNAAM

# De naam van het veld in de JSON van de chat (WebSocket) en de MCP-envelope, en de sleutel in de '#'-kop van de CSV.
AI_VELD = "ai_generated"

# De CSV is een tabel uit de bron, berekend door de server (tools/csv_export.py): geen modeltekst.
CSV_REGEL = f"{AI_VELD}: false (tabel uit de bron, berekend door de server; geen tekst van een AI-model)"

# Het Word-document van een rapport (tools/rapport_docx/render.py): de documenteigenschappen `keywords` en `comments`.
DOCX_TREFWOORDEN = "ai-generated"
DOCX_OPMERKING = (
    f"De tekst van dit rapport is geschreven door een AI-model, met {PRODUCTNAAM} (AI-assistent). "
    "De cijfers komen uit open onderwijsdata."
)
# De zichtbare regel in het document, als het bewaarde rapport hem niet al in zijn metaregel heeft.
AI_REGEL = f"Opgesteld met {PRODUCTNAAM} (AI-assistent)"


def markering(door_ai: bool) -> dict[str, bool]:
    """Het veld voor een bericht of resultaat: `{"ai_generated": True}` voor modeltekst, anders `False`."""
    return {AI_VELD: door_ai}
