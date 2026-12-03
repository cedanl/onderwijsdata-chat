### Een leeg recent cohort heet nog niet gepubliceerd, niet onderdrukt (#1367)
- In de cohorttabellen van CBS (zoals de hbo- en wo-cohorten 83282NED, 83285NED en 83286NED) is een recent startjaar
  op een later peilmoment leeg, omdat startjaar plus peilmoment na de laatste publicatie valt. De app noemde die cellen
  "onderdrukt" ("Samen 18 onderdrukte cellen") en maakte een totaal erover een ondergrens. Nu zegt de selectie
  "Startjaar 2020, 2022: nog niet gepubliceerd door CBS", ook bij een lege groep in een som, en is er geen ondergrens.
- Een lege cel midden in de reeks, of een reeks zonder één cijfer, blijft onderdrukt: bij twijfel blijft de ondergrens.
