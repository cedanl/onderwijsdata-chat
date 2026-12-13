### Chat: de ROA-prognose per regio met de percentages van de bron (#1613)
- `get_roa_benchmark` geeft bij de prognose tot 2030 nu ook de uitbreidingsvraag en de vervangingsvraag, en bij elk
  onderwerp de percentages van de werkgelegenheid uit de bron: tot 2030 (`totaal6jrperc`) en per jaar
  (`gemjaarlijksperc`), met hun eenheid in `eenheden`. Per regio had de tool alleen de ITA-typering, en schreef het
  antwoord dat ROA "geen aantallen of percentages" geeft. Voor mbo-4 logistiek in Rijnmond staan er nu een
  uitbreidingsvraag van 1%, een vervangingsvraag van 14% en een instroom van schoolverlaters van 34% van de
  werkgelegenheid tot 2030.
- De tabel achter de `data_key` heeft twee kolommen erbij: `PERC_WERKGELEGENHEID_TOT_2030` en
  `PERC_WERKGELEGENHEID_PER_JAAR`; de snippet neemt de bronkolommen mee. De dashboards blijven zoals ze waren.
