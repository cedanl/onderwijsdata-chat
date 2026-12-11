### Chat: na Stop of de tijdsgrens geen ongecontroleerde getallen in beeld (#1618)
- Een antwoord dat je met **Stop** afbreekt, of dat de tijdsgrens stopt, kreeg de getalcontrole nooit. Zijn getallen
  stonden toch als gewone cijfers in beeld. Nu blijven ze "…", met de naam "getal niet gecontroleerd", net als na een
  weggevallen verbinding. Onder het antwoord staat "Getallen niet getoond: dit antwoord is niet gecontroleerd.", met
  de knop **Probeer opnieuw**. Ook een heropend gesprek en de aankondiging voor een schermlezer tonen ze zo.
- In de lijst bij **Maak rapport** staat bij zo'n vraag "Antwoord gestopt, niet gecontroleerd"; de server geeft die
  beurt `niet_gecontroleerd` mee.
- Nieuw nepscenario `mock/traag`: een traag antwoord met getallen vooraan, voor de Playwright-test die op Stop drukt.
