### Chat: weergave van het gesprek (#1381, #1382, #1385)
- De knoppen Kopieer en Citeer staan op desktop in een goot rechts van de antwoordtekst en dekken bij hover of focus
  geen tekst meer af; op touch blijft de bredere goot van 44 px (#1381).
- Een lijngrafiek op een smal scherm (tot 480 px) houdt bij één lijn alleen de waardelabels van het eerste en het
  laatste punt, bij meer lijnen geen: de labels overlapten. De waarden blijven in de tik en in "Toon de waarden";
  CSV-export en rapport zijn ongewijzigd (#1382).
- De getallen van een afgebroken antwoord heten "getal niet gecontroleerd" (niet meer "wordt gecontroleerd", geen
  `aria-busy`), en de melding eronder zegt "Getallen niet getoond: dit antwoord is niet gecontroleerd." vóór
  **Probeer opnieuw** (#1385).
