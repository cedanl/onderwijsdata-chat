### Export en Citeer: grafiek bij naam, md5 per eigen bestand (#1414, #1415)
- De gespreksexport (Markdown en de markdowncel van het notebook) noemt een grafiek bij haar titel met daaronder de
  beschrijving uit de chat, niet meer "Grafiek aangemaakt"; zonder titel alleen de beschrijving (#1414).
- Het manifest legt per DUO-md5 het bestand vast (`bronbestanden`: md5, resource, bestand; `bronhash` blijft). De knop
  Citeer noemt per bronregel alleen de md5 van haar eigen bestand; een ouder manifest met meer md5's zonder bestand
  noemt ze alleen in laag 2 (#1415).
