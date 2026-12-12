### Chat: mbo-diplomakolommen zijn diplomajaar met peildatum, geen studiejaar (#1591, #1593)
- Besluit van 12 december 2026: de mbo-diplomakolommen `DIPMAN<j>` en `DIPVROUW<j>` van Gediplomeerde mbo-studenten
  heten overal "diplomajaar j (peildatum 1 oktober j)". De eerdere omrekening naar een studiejaar (kolom 2025 als het
  studiejaar dat eraan voorafging, met voorlopige cijfers) is teruggedraaid: DUO definieert alleen de peildatum, zoals
  bij het ho-diplomajaar.
  Vraagt iemand naar een studiejaar, dan zegt het antwoord dat DUO alleen het diplomajaar met de peildatum geeft en
  kiest het model niet zelf een kolom. (#1591)
- Het Telling-blok toont per geladen jaar één zin, bijvoorbeeld "Kolom 2025 telt de mbo-diploma's van diplomajaar 2025
  (peildatum 1 oktober 2025)."; `get_duo_data` en `dataset_details` geven het model de betekenis als `jaarkolommen`.
  (#1591)
- De bronregel van Gediplomeerde mbo-studenten noemt de peildatum van het nieuwste geladen diplomajaar in plaats van
  de bestandsversie: "DUO · Gediplomeerde mbo-studenten, peildatum 1 oktober 2025". Dat geldt ook voor het manifest,
  de bronregel van het mbo-rendement en het bronblok van de dashboards. Zonder diplomakolom, en voor andere
  DUO-bestanden, blijft de versie ("versie van dd-mm-jjjj"). (#1593)
