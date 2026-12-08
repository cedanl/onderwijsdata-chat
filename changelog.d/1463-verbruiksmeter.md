### Chat: een verbruiksmeter voor het tokenbudget (#1463)
- Met een account met een budget staat er op een computer onder het invoerveld, links van de tekenteller, een balk met
  het percentage van het dag- of maandbudget (welke het eerst op is). Een klik op het percentage toont het dag- en
  maandpercentage, ongeveer hoeveel vragen er nog in passen, de vragen van dit gesprek (n/20) en wanneer het budget
  vernieuwt. Op een telefoon staat dat in het menu ⋯ onder "Verbruik", zonder extra regel in het invoerveld.
- Vanaf 80% en weer vanaf 95% een amber waarschuwing boven het invoerveld ("Bijna op: nog ongeveer N vragen vandaag.
  Zware vragen kosten meer."), die een schermlezer één keer per drempel voorleest. Op 100% een rode melding met de
  tekst van de server; de verstuurknop staat dan op `aria-disabled` en wijst naar die melding.
- De stand komt uit de chatverbinding en, na een herverbinding of als het tabblad weer zichtbaar wordt, uit
  `GET /api/usage`. Zonder login of zonder budget is er geen meter.
