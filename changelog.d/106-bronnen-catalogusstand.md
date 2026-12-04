### Bronnen: catalogusstand met controledatum, en geen herstelhint bij uitval (#1420, #1421)
- De pagina **Actualiteit van de bronnen** (`/bronnen`) zegt dat de datums de stand van de catalogus zijn bij de
  laatste controle, niet live bij de bron opgevraagd. Per dataset staat de controledatum erbij ("Gecontroleerd op"), per
  bron de oudste; de uitleg van `/api/bronactualiteit` staat op de pagina (#1420).
- Is CBS, DUO of RIO niet bereikbaar (serverfout, time-out, geen verbinding), dan stuurt de toolmelding het model niet
  meer naar andere argumenten, bestanden of dimensies: ze zegt dat die nu niet helpen en dat het meldt dat de bron niet
  bereikbaar is. `get_cbs_dimension` zegt dan niet meer "niet gevonden", een tool op slot noemt geen alternatieve tool,
  en de systeemprompt heeft er een regel voor. Een weigering (HTTP 4xx, 429) houdt haar herstelhint (#1421).
