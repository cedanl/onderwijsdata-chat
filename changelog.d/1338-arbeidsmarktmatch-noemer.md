### Arbeidsmarktmatch: beide aandelen over dezelfde sectoren (#1338)
- Het diploma-aandeel en het vacature-aandeel delen nu door dezelfde sectoren: die van de instelling met
  vacaturegegevens per bedrijfstak. Een sector zonder koppeling (Entree) of zonder CBS-cijfer telde eerder wel mee in
  de diploma-noemer en niet in de vacature-noemer; dat schoof elke andere sector richting schaarste. Bij gelijke
  verdelingen is de verhouding nu 1,00 en het label evenwicht. Een sector onder de minimumgrens telt in beide noemers
  mee. De noot onder de aansluiting zegt welke sectoren meetellen.

### Arbeidsmarktmatch: onderdrukte diplomacellen als ondergrens (#1342)
- DUO publiceert aantallen van 1 tot en met 4 niet; zo'n diplomacel telde stil als 0 in het aanbod per sector. De
  payload geeft nu per sector het aantal lege cellen in de diplomajaren (`onderdrukt.gediplomeerden_per_sector`), en
  de grafiek "Gediplomeerden en vacatures per sector" zegt bij die sectoren "ten minste" in de tooltip en de
  waardentabel, met een noot eronder.

### Arbeidsmarktmatch: geen label dat van onderdrukte diplomacellen afhangt (#1343)
- Het label per sector wordt ook berekend met elke onderdrukte diplomacel als 1 (voor alle sectoren tegelijk, ook in
  de noemer). Kantelt het label daardoor, dan krijgt de sector geen label en geen verhouding; `match_weggelaten` en
  het dashboard noemen de reden: "label hangt af van onderdrukte diplomacellen: DUO publiceert aantallen van 1 tot en
  met 4 niet". Een sector met in beide berekeningen hetzelfde label houdt label en verhouding. De uitleg onder de
  aansluiting noemt de toets.
