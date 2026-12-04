---
icon: lucide/info
---

# Over openEDUdata+

openEDUdata+ is een AI-assistent voor open Nederlandse onderwijsdata. Je stelt een vraag in gewone taal. De assistent haalt de data op uit open bronnen, een taalmodel formuleert het antwoord en code controleert de getallen tegen de opgehaalde data. Je hoeft niet te programmeren en je hoeft niets te downloaden.

## Wat je krijgt

- Antwoorden over mbo, hbo en wo, met de bronnen eronder.
- Grafieken en kaarten op basis van je vraag.
- Vaste dashboards per onderwijsinstelling, waar de omgeving ze aanzet.
- Een rapport van een analyse, op verzoek.
- Op verzoek de Python-code achter een antwoord, zodat je de analyse zelf kunt herhalen ([Aan de slag als gebruiker](aan-de-slag.md), "Geavanceerd").

Zie [Wat kun je ermee](mogelijkheden.md) en [Voorbeeldvragen](voorbeelden.md).

## Wat het niet is

- Het gebruikt in beginsel open, geaggregeerde overheidsdata. Waar de omgeving het aanzet, komen daar gelicentieerde bronnen bij, zoals de Studiekeuzedatabase. Er zitten geen gegevens over individuele studenten in.
- De chat werkt voor mbo, hbo en wo. Po, so en vo vallen buiten het profiel. Een kleine groep vo-tabellen geeft alleen context bij een vraag over vervolgonderwijs ([Databronnen begrijpen](databronnen.md)).
- Het is een demoversie.

## Voor wie

De assistent is bedoeld voor iedereen die vragen heeft over het Nederlandse onderwijs en daarvoor niet zelf data wil downloaden en verwerken. Wie de analyse achter een antwoord wil zien en bijsturen, zet **Geavanceerd** aan. Techniek, API en beheer staan onder [Techniek & beheer](../aan-de-slag.md).

## Naam en licentie

Het product heet **openEDUdata+** (besluit 26-11-2026): in de app, in rapporten, in `/info`, de API-documentatie,
de MCP-server en `CITATION.cff`. Onder het icoon van een geïnstalleerde app staat de korte naam **EDUdata+**
(`short_name` in het manifest en `apple-mobile-web-app-title`): een telefoon kapt een naam van meer dan 12 tekens af,
en "EDUdata+" is de herkenbare kern van de naam. De MCP-server heet technisch `onderwijscatalogus`, met openEDUdata+
als titel.

De code valt onder de EUPL-1.2 (`LICENSE`). De data en teksten die de app toont, volgen de licentie van hun bron,
bijvoorbeeld CC BY 4.0 bij CBS en UWV; [Databronnen begrijpen](databronnen.md) beschrijft per bron wat erin zit. De app bundelt
open-sourcepakketten van derden (React, Plotly, Chart.js en meer); hun namen, versies, licenties en licentieteksten
staan in het licentieoverzicht dat de build maakt (`/licenties.md` in de app). De voet van de homepage zegt hetzelfde,
linkt naar dat overzicht en geeft de referentie om de app te citeren; een antwoord cite je met de knop **Citeer**
([Een antwoord citeren](../reproducibility.md#een-antwoord-citeren)).

## Wie zit erachter

Het project is van CEDA (Centrum Educatieve Data Analyse), onderdeel van [Npuls](https://npuls.nl/). De deelnemende instelling is de verwerkingsverantwoordelijke.

--8<-- "docs/.versie.md"
