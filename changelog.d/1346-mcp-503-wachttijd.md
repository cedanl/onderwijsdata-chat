### /mcp noemt bij drukte dezelfde wachttijd als Retry-After (#1346, #1347)
- De 503 van `/mcp` bij een volle gelijktijdigheidsgrens zegt nu "Probeer het over 5 seconden opnieuw.", gelijk aan de
  kop `Retry-After`; eerder stond er "een minuut". De chat en de dashboards houden hun eigen melding.
- De waarschuwing bij een lege `MCP_API_KEYS` met `APP_URL` verwijst naar `docs/configuratie/index.md` in plaats van een
  verwijderde pagina; een test bewaakt dat de docs-paden in de code bestaan.
