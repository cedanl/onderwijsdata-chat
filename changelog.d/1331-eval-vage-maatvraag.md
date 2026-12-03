### Een eval voor een vage maatvraag: "Wat is het rendement van onze instelling?" (#1331)
- Nieuwe eval `scope-rendement-formulier`: bij een vraag naar rendement zonder onderwijsniveau, definitie, termijn of
  periode moet het formulier de termijn vragen en mag het bij geen vraag "Aantal" aanbevelen.
- Nieuw veld `expected.formulier` (`sleutels`, `niet_aanbevolen`) in `tests/e2e/evaluations.json`: het toetst de vragen
  van het formulier zelf, uit code of van het model. Een formulier uit code is geen toolaanroep, dus `must_call` met
  `formulier_voorleggen` zag het niet. Zonder formulier, of met een ongeldige assertie, faalt de case.
- Geen kritieke eval: de kritieke set blijft gelijk.
