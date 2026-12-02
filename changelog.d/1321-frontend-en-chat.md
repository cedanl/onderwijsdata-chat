### Wat de chat belooft, werkt ook: CSV bij een controle, eigen cijfer na heropenen, grote tekst, formulier (#1321)
- CSV bij een controlestap (#1275): de tabel van een andere definitie onder het antwoord (zoals CBS 85354NED zonder
  extranei) gaf bij "Download data als CSV" meteen een 404. Code legt er nu een recept van jou voor vast, als controle
  gemarkeerd: de CSV werkt meteen, na heropenen en na een herstart, met dezelfde kop als elke CSV. Het is geen data van
  het gesprek (een rapport rust er niet op), en een ander account krijgt op dezelfde key nog steeds een 404.
- Eigen cijfer na heropenen (#1276): "Wijkt af van je eigen cijfer?" gaf na heropenen, herverbinden of een herstart na
  invoer een foutmelding. De server bewaart het hoofdgetal nu bij het bewijs van het antwoord en zet het bij heropenen
  terug, dus je krijgt dezelfde verschilverklaring als in het levende gesprek. Bij een antwoord van vóór deze versie
  staat de knop uit, met de reden en "Vraag opnieuw stellen". Je eigen getal komt niet in het log en niet in dat bewijs.
- Grote tekst op een telefoon (#1296): met de tekst op 200% op 390 px scrolde de chat horizontaal, omdat de naam in de
  balk de knoppen rechts uit beeld duwde. De naam krimpt of verdwijnt dan uit beeld (het logo blijft, de schermlezer
  noemt hem); het invoerveld en de verstuurknop groeien mee met de tekst. Bij gewone tekst verandert er niets.
- Verduidelijkingsformulier (#1312): onder het formulier staat geen "Anders formuleren" meer; per vraag is er al
  "Anders" met een tekstveld. De laatste tabstop is "Antwoorden bevestigen" (bij Wijzig "Annuleren"), ingeklapt
  "Wijzig". Onder de oude verduidelijkingskaart blijft "Anders formuleren" zoals het was.
