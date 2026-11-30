### `/mcp` op test: de sleutel staat in een eigen secret buiten Flux (#941)
- `MCP_API_KEYS` komt op test uit het secret `onderwijsdata-chat-mcp` in plaats van `onderwijsdata-chat-secrets`. Dat laatste
  beheert Flux uit git en zette een met kubectl toegevoegde sleutel binnen een minuut terug, waarna `/mcp` na elke uitrol
  weer 404 gaf. Het nieuwe secret staat niet in git; het aanmaken staat bij de env in `manifests/test/values.yaml`.
- Zonder dat secret blijft `/mcp` uit (`optional`), zoals voorheen. De chat en `/health` veranderen niet.
