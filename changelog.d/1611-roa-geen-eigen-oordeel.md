### Chat: een ROA-antwoord noemt de typering van ROA, geen eigen oordeel (#1611)
- Bij een vraag naar het arbeidsmarktperspectief of de baankans ("Hoe is de baankans na mbo 4 verpleegkunde?")
  noemt de chat alleen de ITA-typering van ROA (zoals "redelijk"), met ROA en de editie. Eerder opende het antwoord
  soms met een eigen oordeel ("De baankansen zijn goed") naast die typering.
- "Gemiddeld", "hoog" en "laag" gebruikt de chat alleen bij het aantal baanopeningen of de instroom van
  schoolverlaters, niet als oordeel over de prognose.
- Dit is een regel in de systeemprompt; een nieuwe eval-case (`roa-baankans-geen-eigen-oordeel`) meet het.
