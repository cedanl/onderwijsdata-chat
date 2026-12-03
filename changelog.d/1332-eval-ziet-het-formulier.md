### Evaluatie: een beurt die op het formulier eindigt, telt mee (#1332)
- De live evaluatie telt een formulier (het `clarification`-event met vragen) nu als aanroep van `formulier_voorleggen`,
  zodat een eval met `must_call` op die tool het formulier van het model ziet. De zoeklimiet en het aantal tools
  veranderen er niet door.
- Verwacht een eval het formulier (`expected.formulier` of `must_call` op `formulier_voorleggen`), dan faalt een beurt
  die op het formulier eindigt niet meer op "geldig einde" en "tekst". Bij andere evals en bij een afgebroken einde
  blijven die poorten streng.
- Het harnas maakt het antwoord op een formulier in één functie (`antwoordFrame`), die zonder app wordt getoetst; het
  oude formaat blijft werken.
