### Herleidbaarheid: de CSV-kop van een vaste maat noemt elk gebruikt DUO-bestand (#1491)
- Kiest `get_maat` per jaar een ander DUO-bestand (het minst onderdrukte, #1238), dan noemde de CSV-kop alleen het
  bestand van het laatste jaar, met één resource en één md5, terwijl de getallen van de andere jaren uit andere
  bestanden kwamen. Nu staat elk gebruikt bestand in de kop: een bronregel met resource en versie en een md5-regel
  met dataset en resource per bestand, en in de selectieregel per schooljaar het bestand met resource en md5. Zo is
  elk jaar na te rekenen.
- Kiest elk jaar hetzelfde bestand, dan blijft de kop zoals hij was.
