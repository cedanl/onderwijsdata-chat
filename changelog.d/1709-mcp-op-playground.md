### Beheer: MCP-server aan op playground (#1709)
- Playground leest `MCP_API_KEYS` optioneel uit het eigen secret `onderwijsdata-chat-mcp`, zoals test, en zet `APP_URL`
  expliciet op de playground-app. Het secret staat niet in git en is niet van Flux; zonder het secret blijft `/mcp` 404
  en start de pod zoals nu.
