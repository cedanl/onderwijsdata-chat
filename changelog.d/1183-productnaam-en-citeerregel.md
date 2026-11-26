### Eén productnaam, de juiste licentie en een knop "Citeer" (#1183: #1094, #1122, #1132, #1245)
- Het product heet overal openEDUdata+ (besluit 26-11-2026). De kop van de rapport-PDF en van een afgedrukt dashboard
  zei "EDUdata"; nu staat daar dezelfde naam als in de metaregel en de voet, en in de Word- en Markdown-export (#1122).
  `/info`, de titel van de API-documentatie (OpenAPI), de titel van de MCP-server en `CITATION.cff` noemen ook
  openEDUdata+ (#1132). De MCP-server houdt zijn technische naam `onderwijscatalogus`, zodat clientconfiguraties
  blijven werken. Onder het icoon van een geïnstalleerde app blijft de korte naam EDUdata+, omdat een telefoon een
  langere naam afkapt.
- De voet van de homepage zegt dat de code onder de EUPL-1.2 valt en dat de getoonde data en teksten de licentie van
  hun bron volgen, bijvoorbeeld CC BY 4.0 bij CBS en UWV. Hij noemde een Creative Commons-licentie voor de hele app,
  wat `LICENSE` en `CITATION.cff` tegensprak. De referentie om de app te citeren heeft nu het jaar, de versie en het
  adres van de app (#1094).
- Naast de kopieerknop van een antwoord met bronnen staat de knop "Citeer". Die kopieert een bronvermelding: per bron
  één regel met dataset, versie en opgehaald op (bij DUO de bestandsversie en md5, bij CBS de inhoudshash en
  "voorlopig" bij voorlopige cijfers), en daaronder "Bewerkt met openEDUdata+ v… (commit …), CEDA/Npuls" met de datum
  (#1245).
