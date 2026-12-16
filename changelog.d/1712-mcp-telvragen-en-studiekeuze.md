### MCP-server: telvragen zonder webzoeken en `get_studiekeuze` (#1712, #1713)
- De eerste zin van de instructies en de beschrijvingen van `aantallen_per_jaar` en `vergelijk_instellingen` noemen
  studenten, eerstejaars en inschrijvingen per instelling en studiejaar, en zeggen dat daarvoor geen webzoeken nodig is:
  een MCP-client als SURF AI Chat kiest bij zo'n vraag de MCP-tools (#1712).
- Waar de sleutel van de Studiekeuzedatabase staat (test en playground), biedt de MCP-server ook `get_studiekeuze`: per
  hbo- of wo-opleiding het NSE-oordeel, de numerus fixus, de toelating en de doorstroom van LCSK, met het schema van de
  chat, `bewijs.versie` (versie en exportdatum van de export) en de verplichte bronregel, zonder `data_key`. De sleutel,
  de rate limit en de plaatsen van `/mcp` gelden ook voor deze tool; zonder sleutel staat ze niet in de lijst (#1713).
- `docs/generieke-chat-mcp.md` legt vast welke tools van de chat wel en niet via MCP gaan, met de reden per tool, en
  dat `run_analysis` niet via MCP komt zonder aparte runner (#1704) (#1713).
