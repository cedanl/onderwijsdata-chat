### Eval: een modelvergelijking meet alleen het model dat de server gebruikte (#1436)
- `real-questions`, `deep-comparison` en `model-comparison` stoppen vóór de eerste vraag als een model uit `TEST_MODELS`
  niet in het aanbod van de server staat (`/api/settings/config`); de server zou het stil vervangen door zijn
  standaardmodel. De standaard `TEST_MODELS` is nu `azure_ai/claude-sonnet-5-5`.
- Elke beurt vergelijkt het gevraagde model met `manifest.model` uit `message_end`: wijkt het af, dan faalt de beurt
  ("model X niet beschikbaar, Y gebruikt"). Het slagingsverslag noemt per model de gebruikte modellen (`gebruikt`).
- `scripts/betrouwbaarheid.py` weigert een verslag met een afwijkend gebruikt model, en ook een oud verslag zonder
  `gebruikt` (bewuste breuk: draai die eval opnieuw).
