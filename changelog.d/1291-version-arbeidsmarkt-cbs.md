### `/version` noemt de CBS-vacaturetabellen onder `arbeidsmarkt` (#1291)
- `arbeidsmarkt` in `/version` noemde alleen UWV en ROA, terwijl de chat de vacatures uit CBS 83599NED
  (`get_vacatures`) en 85081NED (`get_ontstane_vacatures`) haalt. Nu staan die twee tabellen erin met hun laatste
  periode, uit de vastgelegde CBS-catalogus zoals `/api/bronactualiteit` haar leest; zonder download.
- Elke bron heeft een veld `archief`; UWV (Open Match, niet meer bijgewerkt sinds mei 2023) heeft `archief: true`.
- De volgorde is nu CBS, CBS, ROA, UWV. Het venster Databronnen zoekt ROA op naam en blijft werken.
