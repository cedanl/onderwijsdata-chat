### Chat: mbo-studenten per onderwijslocatie van DUO (#1676)
- Nieuwe tool `get_mbo_studenten_locatie`: het aantal hoofdinschrijvingen per mbo-onderwijslocatie uit de bestanden
  van DUO "Mbo-studenten per onderwijslocatie en onderwijsaanbieder", per jaar 2021-2025 (peildatum 1 oktober; 2025
  gepubliceerd 21 januari 2026, voorlopig). Filter op plaats, gemeente, arbeidsmarktregio, instelling (naam of BRIN) en
  jaar; de sommen per jaar, instelling en gemeente komen uit code. Ook instellingen met hun hoofdvestiging elders
  tellen nu mee met hun locatie (Zone.college in Doetinchem); met `niveau: aanbieder` per onderwijsaanbieder.
- Elk antwoord zegt dat het hoofdinschrijvingen zijn, zonder uitsplitsing naar opleiding, en dat een locatietelling
  een andere telling is dan het aantal per instelling: in het resultaat en in het Telling-blok onder het antwoord.
- Onderdrukte aantallen (1 tot en met 4, in de bestanden `<5`, `minder dan 5` of `< 5`) blijven onderdrukt: geen 0, en
  een som met zo'n cel heet een ondergrens. In 2021 en 2022 staat de inhoud onder de verwisselde bestandsnaam; de app
  herkent de soort aan de kop. De bron-ping `duo-mbo-locaties` meldt een nieuw jaar of een nieuwe levering.
