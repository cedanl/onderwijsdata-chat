### API: de stand van het tokenbudget als event `usage` en via `GET /api/usage` (#1462)
- Een ingelogd account met een tokenbudget krijgt bij het openen van de chatverbinding en na elke run (vraag,
  verduidelijking, plan, rapport) het event `usage`: de periode die het eerst op is (`dag` of `maand`), het percentage
  (gekapt op 100), ongeveer hoeveel vragen er nog in passen (de ruimte gedeeld door 20.000) en wanneer het budget
  vernieuwt (`morgen` of `1 <maand>`), plus de percentages per periode en de melding als het op is. Geen sleutel en
  geen accountnaam.
- `GET /api/usage` geeft dezelfde stand; 204 zonder body voor een gast, een vrijgesteld account of zonder budget, 401
  zonder inlog. Is de database even weg, dan is er geen stand (WARNING in het log) en gaat de chat door.
