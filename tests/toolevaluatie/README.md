# Toolevaluatie

Een vaste vragenset tegen de tools van de MCP-server, zonder model, netwerk of sleutels. Uitleg, resultaten en advies:
`docs/generieke-chat-mcp.md`.

| Bestand | Inhoud |
|---|---|
| `vragen.json` | per vraag de tool, argumenten, dimensies en de verwachte uitkomst (soort, foutklasse, bron, waarden) |
| `harnas.py` | uitvoeren (direct, via `/mcp` met JSON-RPC, via de chatroute), toetsen, vergelijken, rapport |
| `bronnen.py` | het niveaubestand wo naast de gouden bronnen; ook gebruikt door `tests/test_mcp_datatools.py` |
| `tests/test_toolevaluatie.py` | de meting als test, en tests die bewijzen dat een foute verwachting faalt |
| `scripts/meet_toolevaluatie.py` | draait de meting en print pass/fail per vraag en een totaal; exit 1 bij een afwijking |

Een nieuwe vraag: voeg hem toe aan `vragen.json`, draai `uv run --frozen --no-sync python scripts/meet_toolevaluatie.py`
en neem de uitkomst die je met de bron nagerekend hebt op als verwachting. Een verwachting pas je nooit aan om een
meting groen te krijgen zonder te weten waarom de uitkomst veranderde.
