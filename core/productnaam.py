"""De naam van het product, één keer (#1183): /info, de OpenAPI-titel en de titel van de MCP-server lezen hem hier.

Besluit van 26-11-2026: het product heet overal openEDUdata+. De frontend heeft dezelfde naam in
`frontend/src/constants.js` (`PRODUCTNAAM`), en `CITATION.cff` noemt hem als `title`; tests/test_productnaam.py houdt
ze gelijk. De MCP-server houdt zijn technische id `onderwijscatalogus` (`mcp_server.NAAM`).
"""

PRODUCTNAAM = "openEDUdata+"

# De korte naam onder het icoon van de geïnstalleerde app (manifest `short_name`, `apple-mobile-web-app-title`):
# een launcher kapt lange namen af, dus zonder "open" (docs/product/over.md).
PRODUCTNAAM_KORT = "EDUdata+"
