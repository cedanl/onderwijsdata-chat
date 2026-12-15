### Docs: verkenning generieke chat met data via MCP (#1705)
- Nieuwe docs-pagina "Generieke chat via MCP" (Architectuur & ontwerp): vraagstelling, methode, de meting en een
  advies. Kort: gedeeltelijk. De catalogustools en de twee sessieloze datatools geven via MCP hetzelfde als de directe
  route en als de chat; het sessiepad van de chat (store, `data_key`, `run_analysis`, rapporten, getalcontrole) gaat
  niet mee over het stateless `/mcp`. Een vo-school heet in `aantallen_per_jaar` nog "onbekende instelling".
- Nieuwe toolevaluatie zonder model of netwerk: `tests/toolevaluatie/vragen.json` (achttien vragen) en
  `scripts/meet_toolevaluatie.py`, met per vraag pass of fail, de vergelijking direct tegen MCP en tegen de chatroute,
  en `tools/list` tegen de toolschema's van de chat. Exit 1 bij een afwijking. Geen wijziging aan de app.
