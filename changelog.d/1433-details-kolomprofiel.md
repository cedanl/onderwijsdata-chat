### Details van een DUO-dataset worden niet meer afgekapt na het laden van bestanden (#1433)
- `dataset_details` van een DUO-dataset zoals p01hoinges, p02ho1ejrs of p03hoinschr bleef groeien met elk geladen
  bestand (het `kolomprofiel`, ongeveer 1.500 tekens per bestand) en kwam vanaf vier of vijf geladen bestanden
  afgekapt terug, in de chat en via `/mcp`. Past het niet meer, dan valt het kolomprofiel nu weg vóór de
  voorbeeldwaarden en kolomtypes, en `kolomdetail_weggelaten` zegt dat en verwijst naar `get_duo_data` met de index
  van het bestand. Het detailbudget laat ook ruimte voor de MCP-envelop.
