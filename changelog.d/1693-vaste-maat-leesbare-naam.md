### Chat: "Vaste maat" noemt een leesbare naam (#1693)
- Het label onder een antwoord op een vaste maat noemt nu een leesbare naam, bijvoorbeeld "Vaste maat: ingeschrevenen
  hbo of wo landelijk", niet meer de technische sleutel (`deelnemers_ho_landelijk`). De uitklap toont voor iedereen
  wat het label zegt en de teldefinitie.
- De sleutel en de vastlegging ("Vastgelegd in … op …") staan in de uitklap alleen met Geavanceerd aan, zoals het
  besluit over Geavanceerd (#1269) zegt. De gespreksexport en "Bewijs (JSON)" noemen ze altijd.
- Het veld `vaste_maat` in `message_end` heeft er `titel` bij. Een bewaard antwoord van daarvoor heeft geen titel: dan
  staat er met Geavanceerd uit "Vaste maat", zonder sleutel.
