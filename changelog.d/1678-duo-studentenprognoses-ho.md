### Chat: studentenprognoses hbo en wo per instelling van DUO (#1678)
- Nieuwe DUO-bron `duo:studentenprognoses-ho`: per hbo- en wo-instelling en jaar het aantal studenten, de instroom,
  tweedejaars en hogerejaars, uit `studentenprognoses-2026.xlsx` van DUO (tellingen 2018-2025 uit het
  1-cijferbestand ho, prognoses 2026-2039; peildatum 1 oktober 2025, gepubliceerd 29 april 2026). De chat beantwoordt
  zo "hoeveel studenten verwacht DUO in 2030 bij de Universiteit Utrecht?". Het bestand staat niet in CKAN;
  `get_duo_data` laadt het met de nieuwe lader `onderwijsbronnen.duo.studentenprognoses_ho`.
- Elke rij zegt `Telling` of `Prognose` (kolom `TELLING_OF_PROGNOSE`). Het resultaat, elke selectie, de CSV-export en
  de bronregel zeggen dat een prognose geen telling is maar een raming op basis van de Referentieramingen van OCW;
  prognosecijfers worden afgerond op hele personen.
- Zoeken op "prognose", "verwachting" of "raming" vindt het bestand; een vraag die alleen het mbo noemt krijgt het niet,
  en zonder een woord als prognose of verwachting staat het niet tussen de tellingen hoger onderwijs. Het staat in het
  overzicht van de bronactualiteit en telt mee in het venster Databronnen (DUO: 16 datasets). De bron-ping
  `duo-studentenprognoses-ho` meldt een nieuwe editie.
