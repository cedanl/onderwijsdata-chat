### AI Act art. 50: AI-melding en machine-leesbare markering (#1703)
- In een lege chat staat vóór de eerste vraag, ook op een telefoon: "Je praat met een AI-assistent. Een AI-model
  schrijft de antwoorden: controleer ze aan de bronnen."
- Tekst van het model is machine-leesbaar gemarkeerd met `ai_generated`: op `message_start`, `message_end` en
  `report_ready` in de chat (`true` voor modeltekst, `false` voor een tekst uit code), als `<meta name="ai-generated">`
  en `<meta name="generator">` in het HTML-rapport, als eerste regel van de Markdown-export en in de
  documenteigenschappen van het Word-document.
- De CSV-export en de MCP-server zeggen met `ai_generated: false` dat er geen modeltekst in staat: een tabel uit de bron
  en de uitvoer van de tools. Dashboards hebben geen modeltekst en geen markering.
- Het besluit, de reikwijdte (alleen modeltekst, niet de getallen van de server) en de bronnen staan in
  `docs/compliance/ai-act-art-50.md`.
