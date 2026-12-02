### Het model kan een formulier met meer vragen voorleggen, en code toetst het eerst (#1317)
- Herkent code bij een vage vraag geen vaste vragen, dan kan het model nu zelf één formulier voorleggen met één tot vier
  keuzevragen (`formulier_voorleggen`), in hetzelfde formulier als de vragen uit code: per vraag een aanbevolen keuze en
  altijd een vrij antwoord bij "Anders".
- Code toetst dat formulier streng: te veel of te weinig vragen of opties, geen of meer dan één aanbevolen keuze, lege
  teksten, een eigen optie "Anders" of een vraag naar wat je vraag of je profiel al vastlegt (je sector, je instelling,
  het jaar) laten het formulier niet zien; het model hoort waarom en gaat door.
- Een vraag krijgt nog steeds hoogstens één formulier: na je antwoord stelt het model geen tweede, maar noemt het zijn
  aannames.
