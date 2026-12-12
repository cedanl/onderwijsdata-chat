### Chat: na een tokenverversing gaat de eerste vraag niet meer verloren (#1667)
- De chatverbinding hield het token van het moment van verbinden. Na een verversing weigerde de server dat oude token
  vijf minuten later, vóór de eerstvolgende vraag; de app verbond dan wel opnieuw, maar de vraag was weg ("De verbinding
  viel weg voordat er een antwoord kwam").
- Nu zet de chat de verbinding na elke geslaagde verversing stil over op het nieuwe token, zodra er geen antwoord, rapport
  of reset loopt, en geen plan, formulier of rapport openstaat dat bij de oude verbinding hoort. Het open gesprek gaat
  daarbij mee naar de nieuwe verbinding.
