### Bronstatus: een trage bron die wel antwoordt, heet niet meer "niet bereikbaar" (#1668)
- De bronstatus wacht per bron zo lang als de tool van die bron op één aanroep wacht: 15 seconden voor UWV, 30 voor
  CBS, DUO en RIO, en hooguit 30 voor de andere bronnen. Tot nu toe gold 5 seconden voor elke bron; data.overheid.nl
  antwoordde op 11-12 in 5-9 seconden, en dan stond UWV bovenaan elke pagina en op `/bronnen` als "niet bereikbaar",
  terwijl de UWV-tool de data gewoon ophaalde.
- Een bron die echt niet antwoordt (een fout, een time-out of een antwoord vanaf 400, ook bij de herpoging) blijft
  "niet bereikbaar".
