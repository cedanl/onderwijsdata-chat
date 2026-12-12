### Telling: de jaarnoot bij de mbo-diplomakolommen is een zin met het jaar, geen modelinstructie (#1591)
- Onder een antwoord over `gediplomeerde-mbo-studenten` stond in het Telling-blok de ruwe domeinregel, met `DIPMAN<j>`
  en een aanwijzing aan het model ("Vraagt iemand naar studiejaar 2024/25, neem dan kolom 2025"). Nu staat er per jaar
  van de geladen kolommen één zin met dat jaar ingevuld, bijvoorbeeld "Kolom 2025 telt de diploma's op 1 oktober 2025:
  studiejaar 2024/25 (voorlopige cijfers)." Alleen het jaar met voorlopige cijfers (2025) heet voorlopig.
- De zin staat als `gebruikerszin` (met `voorlopig`) in `data/domeinregels.toml`. `get_duo_data` en `dataset_details`
  geven het model nog steeds de volledige betekenis als `jaarkolommen`.
