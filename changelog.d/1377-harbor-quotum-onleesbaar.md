### Harbor-onderhoud faalt niet meer op een onleesbaar quotum (#1377)
- `python scripts/harbor_onderhoud.py status` stopte met `KeyError: 'quota'` als de robot het projectquotum niet mag
  lezen, waardoor de CI-job `harbor:onderhoud` rood werd na een goede dry-run. Nu meldt `status` "quotum niet leesbaar
  voor deze robot" en drukt het de omgevingen, het plan en de immutability-controle gewoon af; een onleesbaar quotum
  alleen geeft exit 0. `opruimen --uitvoeren` meldt het na het verwijderen in plaats van te crashen.
