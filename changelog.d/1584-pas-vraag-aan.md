### Chat: "Pas vraag aan" en een bewaard concept per gesprek (#1584, #1623)
- Naast "Vraag opnieuw sturen" staat bij elke eigen vraag de knop "Pas vraag aan" (#1584). Hij zet de vraag in het
  invoerveld, met de cursor aan het eind, en verstuurt niets: zo pas je een vraag aan zonder hem opnieuw te typen
  (gevraagd in #286). Staat er al een andere vraag in het veld, dan vraagt de app eerst of die weg mag; "Annuleren"
  laat haar staan. Tijdens een antwoord of rapport en in een vol gesprek staat de knop uit, op zijn plek in de rij.
  Zonder hover en op een telefoon is hij altijd zichtbaar, met een tikvlak van 44 px.
- Een vraag die je typt maar nog niet verstuurt, blijft per gesprek in de browser staan (#1623): na herladen of na
  Rapporten en terug staat hij weer in het invoerveld van hetzelfde gesprek, met de tekenlimiet en de waarschuwing
  voor persoonsgegevens. Een ander of nieuw gesprek toont zijn eigen concept of een leeg veld. Versturen, een
  verwijderd gesprek, uitloggen, inloggen en het einde van de sessie wissen het concept (nieuwe sleutel
  `openEDUdata_concepten` in `SESSION_DATA_KEYS`); het gaat nooit naar de server. Kapotte of volle opslag laat de chat
  gewoon werken, met een leeg veld.
