### /bronnen zegt welke datasets buiten de lijst vallen (#1635)
- De pagina **Actualiteit van de bronnen** (`/bronnen`) telde minder datasets dan de startpagina (bijvoorbeeld CBS 81
  tegen 171) zonder uitleg. Onder de lijst van een bron staat nu hoeveel er buiten vallen en waarom: gearchiveerde
  CBS-tabellen (geen nieuwe cijfers meer, de chat kan ze nog wel laden) en datasets die de chat via een eigen tool
  opvraagt (bij DUO onder meer de financiën). Samen met de lijst is dat het aantal op de startpagina.
- `GET /api/bronactualiteit` en de MCP-resource `onderwijscatalogus://bronactualiteit` geven per bron
  `aantal_getoond`, `aantal_gearchiveerd`, `aantal_via_eigen_tool` en `aantal_totaal`.
- ROA toont alleen nog de editie die de chat opvraagt (AIS 2030); de oudere editie 2028 telde de startpagina al niet.
