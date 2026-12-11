### Chat: studiekeuze en LCSK, een opleidingsnaam in elke weergave, staven op naam, opleidingen in een plaats (#1600, #1604, #1605)
- Een opleidingsnaam wordt nu in elke weergave van `get_studiekeuze` de landelijke studie, ook bij numerus fixus,
  toelating, studie en doorstroom. "Fysiotherapie" gaf bij numerus fixus 0 rijen ("landelijk geen numerus fixus"),
  omdat de opleiding met loting bij haar instelling anders heet; in de weergave studie koos de tool stil de hbo-master.
  Nu komen de rijen van de studie, of de vraag welke studie je bedoelt. Geeft een naam die bij een studie hoort toch 0
  rijen, dan zegt het resultaat dat de opleiding bestaat. Numerus fixus op een studiecode vindt ook een instelling met
  een eigen CROHO-code. (#1600)
- Een staafgrafiek van cijfers uit de Studiekeuzedatabase stond aflopend op waarde en liet een lege rij weg: een
  ongevraagde ranglijst. Nu houden de staven de volgorde van de tabel (op naam), en een rij zonder waarde is een lege
  staaf die het toolbericht noemt. Andere bronnen sorteren nog op waarde. (#1604)
- Bij een vraag over opleidingen in een plaats met een aantal erin ("Welke hbo-opleidingen in Rotterdam hebben een
  numerus fixus en hoeveel plaatsen hebben ze?") biedt de plaatskaart als eerste optie "Opleidingen met een vestiging
  in Rotterdam (alle instellingen)", het plaatsfilter van de Studiekeuzedatabase, naast de instellingen. Zonder
  aantal in de vraag komt er, zoals eerder, geen plaatskaart. Een telling van studenten houdt de kaart met instelling
  of woonplaats. (#1605)
