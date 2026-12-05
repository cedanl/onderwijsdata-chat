### Negen oudere CBS-tabellen over hbo/wo en mbo-instroom in de catalogus (#1457, #1456, #1056, #1193)
- De CBS-catalogus heeft negen gearchiveerde tabellen erbij (triage van #1056): ingeschrevenen en eerstejaars in hbo
  en wo vóór 2011/'12, waar de lopende tabellen beginnen (`70943ned`, `70961ned`, `71037ned`, `71055ned`, `83539NED`,
  `83540NED`), en de mbo-instroom vanuit het vo 2004/'05-2010/'11 naar persoons-, huishoud- en regiokenmerken
  (`71892ned`, `71893ned`, `71894ned`). De chat kan nu 141 CBS-tabellen opvragen (was 132); als archief toont de
  zoekfunctie ze pas als geen lopende tabel past.
- `cbs:discovery` meldt de 47 tabellen die de triage afwees niet meer elke week: ze staan met hun reden in
  `BEOORDEELDE_TABEL_IDS`. De 12 tabellen die nog op een besluit wachten, blijven gemeld.
- `rio:broncontrole` meldt de DUO-dataset `mbo-erkende-opleidingscodes` niet meer als nieuw (#1193): afgewezen, want
  het is een codelijst van erkende mbo-opleidingen zonder meetwaarden en de opleidingen staan al in
  `mbo_opleidingsaanbod`. Afgewezen DUO-datasets staan voortaan met reden in `BEOORDEELDE_DUO_IDS`.
