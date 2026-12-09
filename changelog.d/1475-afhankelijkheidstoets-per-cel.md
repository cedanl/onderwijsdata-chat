### Chat: juiste percentages uit een eigen berekening worden niet meer ingetrokken (#1475, #1477)
- De afhankelijkheidstoets van `run_analysis` vergelijkt per cel (dezelfde sleutel, dezelfde rij op haar labels of
  dezelfde index), niet meer als verzameling over de hele uitkomst. Een afgerond percentage dat in de verstoorde
  herhaling toevallig in een andere rij stond, gold als scriptconstante: de getalcontrole trok het antwoord in en
  schrapte juiste zinnen ("11,2% staat niet in de opgehaalde data", CBS 85519NED). Dat gebeurt niet meer.
- Een getal dat het script zelf typt (`987650 + 4`), of dat in elke rij van zijn kolom gelijk blijft, telt nog steeds
  niet als bewijs.
- De verstoring laat naast jaarkolommen ook code- en sleutelkolommen staan (`OPLEIDINGSCODE_ACTUEEL`,
  `GEMEENTENUMMER`, `croho`, `ID`). Een filter op een opleidingscode gaf een lege selectie, de toets "niet vast te
  stellen" en een ingehouden antwoord; nu telt de som of verhouding over die selectie als bewijs.
