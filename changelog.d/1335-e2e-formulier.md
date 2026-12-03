### Het e2e-harnas beantwoordt het verduidelijkingsformulier (#1335)
- `tests/e2e/gesprek.js` las nog het oude verduidelijkingsevent (`opties`, antwoord via `clarification_choice`), waardoor elke
  e2e-eval die door een formulier moest meteen eindigde. Bij een `clarification`-event met `vragen` stuurt het harnas nu
  één `clarification_form`-frame met per zichtbare vraag de aanbevolen optie (een vraag met `alleen_bij` die niet vervuld
  is, krijgt geen antwoord) en loopt de beurt door tot `message_end`.
- `vraag(tekst, timeoutMs, { formulier: { <sleutel>: <label> } })` (ook via `losseVraag`) overschrijft de aanbeveling voor
  die vraag; het resultaat heeft `formulieren: [{ id, vragen }]` met alle formulieren van de beurt.
- Een lege of ongeldige `vragen`-lijst eindigt de beurt met een regel in het log; het oude formaat blijft werken.
