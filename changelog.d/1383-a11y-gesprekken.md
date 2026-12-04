### Toegankelijker gesprek: lade, namen van regio's en statusregels (#1383, #1384, #1386)
- Escape sluit de gesprekkenlade op een telefoon en zet de focus terug op de knop "Gesprekken en suggesties", als die
  in de lade of op de knop stond. De knop wijst met `aria-controls` naar de lade.
- Een verduidelijkingsformulier heet nu "Verduidelijking bij: <vraag>", en een tabel in een antwoord "Tabel: <eerste
  kolomkop>" (een dubbele naam in één antwoord krijgt een volgnummer). Twee formulieren of tabellen in een gesprek
  hebben zo elk een eigen naam in de lijst met regio's van een schermlezer.
- "Genereren gestopt", een afgebroken en een leeg antwoord zijn een statusregel, en de schermlezer leest ze voor: na
  een stop klinkt niet meer alleen de halve tekst alsof het antwoord klaar is.
