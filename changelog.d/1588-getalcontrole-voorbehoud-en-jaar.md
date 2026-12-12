### Chat: geen onterecht voorbehoud, geen onterechte weigering en het juiste diplomajaar (#1588: #1589, #1590, #1591)
- Een DUO-getal zonder onderdrukte cel in de selectie kreeg soms toch het voorbehoud "het bestand bevat 78 onderdrukte
  cellen, het totaal is mogelijk te laag". Dat aantal ging over het hele bestand, alle instellingen en jaren. `get_maat`
  en de MCP-tools noemen het nu `cellen_min_een_hele_bestand`, met de uitleg dat het niet over de selectie gaat; of een
  getal een ondergrens is, blijft `databewerking` zeggen. (#1588)
- Een gewone som per niveau in `run_analysis` (bijvoorbeeld met `.sum(axis=1)`) werd geweigerd als terugrekening van een
  onderdrukte cel, en daarna kwam er na 5 minuten een leeg antwoord. Een as, een positie, een aantal rijen of decimalen
  en een getypt getal van 1 tot en met 4 tellen niet meer als totaal, en een mbo-niveau in de uitkomst is een label.
  Na een echte weigering antwoordt het model met de zichtbare cellen en het totaal in plaats van opnieuw te rekenen.
  (#1589)
- "Ter controle" bij mbo-studenten landelijk vergelijkt nu dezelfde leerwegen: bij "bol en bbl" telt DUO zonder
  examendeelnemers, zoals CBS Totaal mbo (excl. extranei). Het verschil van 2,2% was alleen de extranei; nu valt het
  binnen de drempel. De gewone vraag houdt de regel met 475.460. (#1590)
- Mbo-diplomakolommen heten "diplomajaar j (peildatum 1 oktober j)": kolom 2025 (`DIPMAN2025`, `DIPVROUW2025`) is
  diplomajaar 2025, peildatum 1 oktober 2025. DUO definieert alleen de peildatum, dus de app rekent een kolom niet om
  naar een studiejaar. Een domeinregel legt dat vast; `get_duo_data`, `dataset_details`, het Telling-blok en de prompt
  noemen het. (#1591)
