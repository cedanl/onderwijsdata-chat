### Chat: ROA-cijfers voor het mbo ook per subsector en opleidingstype (#1500)
- `get_roa_benchmark(sector=…)` neemt voor Mbo2-4 naast de sector ook elke ROA-subsector en elk opleidingstype, zoals
  `Mbo4 - verpleegkunde en medische ondersteuning` of `Mbo4 - handel, ondernemerschap, transport en logistiek`. Eerder
  weigerde de tool die namen, en zei de chat ten onrechte dat ROA ze niet had.
- Een subsector heeft de prognose ook per arbeidsmarktregio en provincie. Een opleidingstype is alleen landelijk: met een
  regio geeft de tool de landelijke cijfers en zegt ze dat ("Opleidingstype alleen landelijk"), ook in de regel
  "**Regio:**" onder het antwoord.
- Een onbekende naam noemt per mbo-niveau de sectoren, subsectoren en typen; hbo/wo-sectoren werken als voorheen.
