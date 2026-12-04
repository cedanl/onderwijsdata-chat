### Bronlinks van dashboards en MCP openen de dataset (#1432)
- Het bronblok van een dashboard en `bewijs.verwijzing` in de MCP-server (`dataset_details`, `aantallen_per_jaar`,
  `vergelijk_instellingen`) gaven de ruwe link uit de catalogus: bij DUO het datasetsoverzicht, bij CBS de OData-JSON.
  Ze geven nu dezelfde link als de bronregel in de chat en het rapport: de DUO-datasetpagina
  (`onderwijsdata.duo.nl/datasets/<id>`) en de StatLine-tabelpagina van CBS.
