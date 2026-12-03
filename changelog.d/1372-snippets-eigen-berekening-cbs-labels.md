### Snippets van eigen berekeningen en CBS-tabellen draaien buiten de app (#1372, #1373, #1374)
- De code bij een eigen berekening die een tweede tabel leest (`store_get`), of die geen `data_key` heeft, faalde buiten
  de app met een `NameError`. De snippet laadt nu elke tabel die het script leest, met zijn eigen laadstap; een tabel
  zonder bekende laadstap stopt het script met een melding die de key noemt. Dat geldt ook voor een KPI, grafiek of
  selectie op de uitkomst van zo'n berekening (#1372).
- CBS-snippets voegen `<dimensie>_label` en `Periodestatus` toe, zoals de app: een filter of berekening op
  `Geslacht_label` of `Periodestatus` draait nu ook buiten de app. App en snippet gebruiken dezelfde nieuwe functie
  `onderwijsbronnen.cbs.met_labels` (#1373).
- De code bij een eigen berekening print zijn uitkomst (`print(result)`), zoals de code van een selectie of KPI (#1374).
