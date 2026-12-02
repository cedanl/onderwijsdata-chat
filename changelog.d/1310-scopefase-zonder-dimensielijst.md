### Het model kiest zelf wat het terugvraagt, zonder vaste lijst met dimensies (#1310)
- De systeemprompt schreef het model vijf vaste dimensies voor om naar te vragen (periode, regionaal niveau,
  opleidingsniveau, uitsplitsing en doel), met voorbeeldopties, en liet het een vraag overslaan als "een redelijke
  default volstaat". Die lijst en die regel zijn weg: het model vraagt alleen met het formulier
  (`formulier_voorleggen`) naar de punten waar het antwoord het meest van afhangt, en noemt wat daarna nog openstaat
  als aanname onder het Uitgangspunt.
- De vaste regels blijven: hoogstens vier vragen in één formulier, één formulier per vraag, 2 tot 4 klikbare opties,
  geen scopevraag meer na het antwoord op het formulier, en geen vraag naar wat de gebruiker of het profiel al vastlegt.
