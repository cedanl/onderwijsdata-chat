### Rendement per mbo-instelling als keuze, een kortere koppelroute en een meting van de wachttijd (#1336, #1452, #1453)
- Een rendementsvraag aan het mbo ("Wat is het rendement van onze instelling?" met een mbo-profiel) krijgt in het
  formulier nu drie keuzes: het aantal diploma's, het diplomaresultaat van verlaters en "Diploma's na 3 jaar per
  eerstejaars", de maat van het dashboard Mijn instelling. Die laatste is aanbevolen; de chat laadt dan
  `get_rendement_mbo`, en het Uitgangspunt zegt dat het cijfer per instelling is en geen cohortrendement (#1336).
- Bij een vraag over twee bronnen met een gedeelde sleutel koppelt de assistent direct met `koppel_data`, zonder eerst
  `relatie` te vragen: dat scheelt een modelronde per koppelvraag. `relatie` blijft de volgende stap als de koppeling
  mislukt (geen sleutelkolom, geen enkele rij die matcht, veel-op-veel); de melding van `koppel_data` noemt hem dan.
  Elke rij blijft staan, met `koppelstatus`, zonder 0 en zonder inner join (#1452).
- Per chatbeurt staan de tijd tot de eerste antwoordtekst en het aantal modelrondes in het log (`BEURT`) en in de
  metrics (`edudata_beurt_eerste_tekst_seconden`, `edudata_beurt_modelrondes`), zonder vraagtekst of gebruiker (#1453).
