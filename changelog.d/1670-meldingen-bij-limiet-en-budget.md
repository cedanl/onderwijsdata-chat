### Chat: meldingen bij de berichtlimiet, het budget en afgebroken antwoorden kloppen (#1670, #1673, #1624, #1625, #1626)
- De berichtlimiet noemt de wachttijd boven een minuut in minuten, naar boven afgerond ("Probeer het over 10 minuten
  opnieuw."), niet meer "over 547 seconden". "Opnieuw" onder die melding is uitgeschakeld tot de wachttijd voorbij is;
  het `error`-event draagt daarvoor `retry_after` (seconden). Ook `/herhaal` geeft de nieuwe tekst.
- De melding bij een vol dagbudget noemt het moment in Nederlandse tijd: "Morgen om 01:00" (zomer 02:00), of "Vandaag
  om 01:00" na middernacht. `reset` in de stand (`usage`, `GET /api/usage`) is voor de dag nu die tekst, niet "morgen".
- Is het budget op, dan legt een klik op verstuur geen tweede melding meer over de budgetmelding heen.
- Herladen of het tabblad sluiten tijdens een antwoord geeft bij terugkeer "Gestopt omdat je wegging" met "Probeer
  opnieuw", niet "Verbinding verbroken". Een echte verbindingsbreuk houdt die regel.
- Een afgebroken antwoord dat daarna alsnog volledig beantwoord is, biedt geen "Probeer opnieuw" meer.
